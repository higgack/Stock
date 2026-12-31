"""🌏 한국 수출 — 품목마다 '얼마나·어느 나라로·어느 지역 공장에서' (사용자 2026-12-25).

관세청 공공데이터 셋을 품목(HS 접두어) 하나로 묶는다. 전부 무료, AI 0.
  · item     품목별 수출입실적(15101609)            2015년부터 월별 금액·중량
  · country  품목별 국가별 수출입실적(15100475)     국가코드를 빼면 **전 국가**가 한 번에 온다(VM 실측 2026-12-25)
  · region   시군구별 품목별 수출입실적(15134343)   HS 6자리·시도별로 물어야 한다. 수출 지역 = **제조장소 우편번호**

⚠️ 실측으로 정한 것(문서와 다르다):
  · region 금액은 문서에 '달러' 지만 **천 달러**다(면류 밀양시 2026-10 = 63,771, 같은 달 라면 전국 1.73억 달러).
    수집 때 지역 합을 품목 총액과 대조하고(`COVER_OK`), 벗어나면 화면이 지역 칸을 내지 않는다.
  · item·country 응답엔 '총계' 행이 있다 — 더하지 않고 **검산**에 쓴다(행이 잘려 오면 합이 어긋난다).
  · 광주·전남은 2026-07 부터 시도코드 12(전남광주통합특별시), 그 전은 29·46.
관세청은 매월 15일 무렵 전월치를 내고 지난 달도 고친다 → 새 달이 나온 날 최근 12개월을 다시 받는다.

  cd ~/stock-trade && .venv/bin/python -m trade.export_flow --check          # 읽기 전용: 저장된 것과 원천의 최신 달
  cd ~/stock-trade && .venv/bin/python -m trade.export_flow --sync           # 모자란 것만 받는다(타이머가 매일)
"""
from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.env_keys import env_key
from trade import customs
from trade.export_catalog import BY_KEY, ITEMS, Item, refresh
from trade.export_regions import region_id

log = logging.getLogger("trade.export_flow")
KST = timezone(timedelta(hours=9))
BASE = "https://apis.data.go.kr/1220000"
URLS = {"item": f"{BASE}/Itemtrade/getItemtradeList",
        "country": f"{BASE}/nitemtrade/getNitemtradeList",
        "region": f"{BASE}/sigunguperprlstperacrs/getSigunguPerPrlstPerAcrs"}
FIRST_YM = "2015-01"
BACK = 24                          # 국가·지역은 최신 달부터 24개월(최근 12개월과 그 전 12개월)
REFRESH = 12                       # 새 달이 나오면 다시 받는 최근 개월(관세청이 지난 달을 고친다)
MAX_HS6 = 6                        # 지역은 HS6 마다 시도 17번씩 물어야 한다 → 금액이 큰 HS6 부터 이만큼
HS6_SHARE = 0.95                   # 품목 금액의 이만큼을 덮으면 멈춘다
COVER_OK = (0.6, 1.15)             # 지역 합 ÷ 같은 HS6 총액. 벗어나면 단위·집계가 달라진 것으로 보고 싣지 않는다
DAILY_CAP = {"item": 5000, "country": 8000, "region": 9000}     # 서비스마다 하루 1만 건
WORKERS = 6                        # 초당 30건 한도 안(한 건 0.6~2초)
SENTINEL = "854232"                # 새 달이 나왔는지 묻는 품목(메모리 — 매달 반드시 수출이 있다)
SIDO_ALL = ("11", "26", "27", "28", "30", "31", "36", "41", "43", "44", "47", "48", "50", "51", "52")
SIDO_OLD, SIDO_NEW, SIDO_CUT = ("29", "46"), ("12",), "2026-07"


class QuotaError(RuntimeError):
    """오늘 부를 수 있는 횟수를 다 썼다 — 내일 이어서 받는다."""


def db_path() -> Path:
    return Path(os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade") / "export_flow.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS item(hs TEXT, ym TEXT, usd INTEGER, kg INTEGER, PRIMARY KEY(hs, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hs6(hs TEXT, hs6 TEXT, usd INTEGER, name TEXT, PRIMARY KEY(hs, hs6)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS six(hs6 TEXT, ym TEXT, usd INTEGER, PRIMARY KEY(hs6, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS country(hs TEXT, ym TEXT, cc TEXT, usd INTEGER, kg INTEGER, PRIMARY KEY(hs, ym, cc)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS country_name(cc TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS region(hs6 TEXT, ym TEXT, rid TEXT, usd INTEGER, cnt INTEGER, PRIMARY KEY(hs6, ym, rid)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pull(kind TEXT, hs TEXT, ym TEXT, at TEXT, ok INTEGER, why TEXT, PRIMARY KEY(kind, hs)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS quota(day TEXT, kind TEXT, n INTEGER, PRIMARY KEY(day, kind)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS release(ym TEXT PRIMARY KEY, posted_at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE INDEX IF NOT EXISTS country_cc ON country(cc, ym);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    return con


# ── 달 계산 ──────────────────────────────────────────────────────────
def add_months(ym: str, n: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    t = y * 12 + m - 1 + n
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def months(a: str, b: str) -> list[str]:
    out = []
    while a <= b:
        out.append(a)
        a = add_months(a, 1)
    return out


def windows(a: str, b: str, span: int = 12) -> list[tuple[str, str]]:
    """조회 기간은 1년 이내 — [a, b] 를 12개월씩 자른다."""
    out = []
    while a <= b:
        e = min(add_months(a, span - 1), b)
        out.append((a, e))
        a = add_months(e, 1)
    return out


# ── 원천 호출 ────────────────────────────────────────────────────────
_quota_lock = threading.Lock()


def _spend(kind: str, path: Path | None) -> None:
    day = datetime.now(KST).strftime("%Y-%m-%d")
    with _quota_lock:
        con = connect(path)
        try:
            with con:
                n = con.execute("SELECT n FROM quota WHERE day=? AND kind=?", (day, kind)).fetchone()
                if n and n[0] >= DAILY_CAP[kind]:
                    raise QuotaError(f"오늘 {kind} 조회 {n[0]:,}건을 다 썼습니다 — 내일 이어서 받습니다")
                con.execute("INSERT INTO quota VALUES(?,?,1) ON CONFLICT(day, kind) DO UPDATE SET n=n+1", (day, kind))
                con.execute("DELETE FROM quota WHERE day<?", (day,))
        finally:
            con.close()


def _num(s: str | None) -> int:
    """'63,771' · '-0' · '' → 정수. 숫자가 아니면 예외(조용히 0 으로 읽지 않는다)."""
    t = (s or "").replace(",", "").strip()
    return int(float(t)) if t else 0


def call(kind: str, params: dict, *, path: Path | None = None) -> list[dict]:
    """한 번 묻고 행(dict)을 돌려준다. 원천 오류는 `CustomsAPIError`(사유 원문, 키는 가린다)."""
    key = env_key("TRADE_DATA_GO_KR_KEY").strip()              # 손으로 돌리면 환경변수가 비어 있다 → .env 까지 본다(로그에서도 가린다)
    if not key:
        raise customs.CustomsAPIError("TRADE_DATA_GO_KR_KEY 가 없습니다")
    url = URLS[kind] + "?" + urllib.parse.urlencode({"serviceKey": key, **params})
    last: Exception | None = None
    for n in range(3):
        _spend(kind, path)
        try:
            text = customs._http_get(url)
            root = ET.fromstring(text)
        except customs.CustomsAPIError as exc:                 # HTTP 상태 — 4xx 는 다시 물어도 같다
            last = exc
            if "HTTP 5" not in str(exc) and "HTTP 429" not in str(exc):
                raise
        except (OSError, ET.ParseError) as exc:
            last = customs.CustomsAPIError(f"{type(exc).__name__}: {str(exc).replace(key, '***')[:120]}")
        else:
            code = (root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or "").strip()
            if code not in ("", "00"):
                msg = (root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or "").strip()
                raise customs.CustomsAPIError(f"원천 오류 {code} · {msg[:80]}")
            if root.find(".//body") is None:
                raise customs.CustomsAPIError(f"응답에 본문이 없습니다 · {text.replace(key, '***')[:80]!r}")
            return [{c.tag: (c.text or "").strip() for c in i} for i in root.iter("item")]
        time.sleep(1.5 * (n + 1))
    raise last or customs.CustomsAPIError("응답 없음")


def _ym(s: str) -> str:
    return s.strip().replace(".", "-")


def _checked(kind: str, hs: str, a: str, b: str, path: Path | None, col: str = "expDlr") -> list[dict]:
    """item·country — '총계' 행과 합(`col` — 수출은 expDlr, 수입은 impDlr)이 맞을 때만 돌려준다. 어긋나면(행이 잘려 온 것) 기간을 반으로 나눠 다시 묻는다."""
    rows = call(kind, {"strtYymm": a.replace("-", ""), "endYymm": b.replace("-", ""), "hsSgn": hs}, path=path)
    total = next((r for r in rows if r.get("year") == "총계"), None)
    body = [r for r in rows if r.get("year") != "총계"]
    if not body:
        return []
    got = sum(_num(r.get(col)) for r in body)
    if total is not None and abs(got - _num(total.get(col))) > max(1000, got * 1e-4):
        if a == b:
            raise customs.CustomsAPIError(f"{a} 행 합 {got:,} 이 총계 {_num(total.get(col)):,} 와 다릅니다(행이 잘려 옴)")
        mid = add_months(a, len(months(a, b)) // 2 - 1)
        return _checked(kind, hs, a, mid, path, col) + _checked(kind, hs, add_months(mid, 1), b, path, col)
    return body


def _region_rows(hs6: str, sido: str, a: str, b: str, path: Path | None) -> list[tuple]:
    rows = call("region", {"strtYymm": a.replace("-", ""), "endYymm": b.replace("-", ""), "HsSgn": hs6, "sidoCd": sido},
                path=path)
    acc: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        ym, name = _ym(r.get("priodTitle", "")), r.get("sggNm") or r.get("sidoSggNm") or ""
        if len(ym) != 7 or not ym[:4].isdigit() or not name:      # 합계 행이 생겨도 더하지 않는다
            continue
        c = acc[(ym, region_id(name))]
        c[0] += _num(r.get("expUsdAmt")) * 1000                    # 천 달러 → 달러
        c[1] += _num(r.get("expCnt"))
    return [(ym, rid, u, n) for (ym, rid), (u, n) in acc.items() if u > 0]


def sido_windows(a: str, b: str) -> list[tuple[str, str, str]]:
    """(시도코드, 시작, 끝) — 광주·전남은 2026-07 을 경계로 코드가 갈린다."""
    out = [(s, x, y) for s in SIDO_ALL for x, y in windows(a, b)]
    before = add_months(SIDO_CUT, -1)
    if a <= before:
        out += [(s, x, y) for s in SIDO_OLD for x, y in windows(a, min(b, before))]
    if b >= SIDO_CUT:
        out += [(s, x, y) for s in SIDO_NEW for x, y in windows(max(a, SIDO_CUT), b)]
    return out


# ── 저장 ─────────────────────────────────────────────────────────────
def _mark(con: sqlite3.Connection, kind: str, hs: str, ym: str, ok: bool, why: str = "") -> None:
    con.execute("INSERT OR REPLACE INTO pull VALUES(?,?,?,?,?,?)",
                (kind, hs, ym, datetime.now(KST).isoformat(timespec="seconds"), int(ok), why[:200]))


def pulled(con: sqlite3.Connection, kind: str, hs: str) -> dict:
    r = con.execute("SELECT ym, at, ok, why FROM pull WHERE kind=? AND hs=?", (kind, hs)).fetchone()
    return dict(zip(("ym", "at", "ok", "why"), r)) if r else {}


def last_ym(path: Path | None = None) -> str:
    """원천에 확정치가 실린 가장 최근 달. 아직 안 나온 달은 0 이나 없는 행으로 온다."""
    now = datetime.now(KST)
    this = f"{now.year:04d}-{now.month:02d}"
    rows = _checked("item", SENTINEL, add_months(this, -4), this, path)
    by: dict[str, int] = defaultdict(int)
    for r in rows:
        by[_ym(r["year"])] += _num(r.get("expDlr"))
    got = [ym for ym, v in by.items() if v > 0 and ym < this]
    if not got:
        raise customs.CustomsAPIError("최근 넉 달 확정치를 받지 못했습니다")
    return max(got)


def pull_item(hs: str, ym: str, *, path: Path | None = None) -> None:
    con = connect(path)
    try:
        had = pulled(con, "item", hs)
        a = add_months(ym, 1 - REFRESH) if had.get("ok") and had.get("ym", "") >= add_months(ym, -2) else FIRST_YM
        by: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        six: dict[str, list] = defaultdict(lambda: [0, ""])
        cut = add_months(ym, -11)
        for x, y in windows(a, ym):
            for r in _checked("item", hs, x, y, path):
                m = _ym(r["year"])
                by[m][0] += _num(r.get("expDlr"))
                by[m][1] += _num(r.get("expWgt"))
                if m >= cut:
                    s = six[r.get("hsCode", "")[:6]]
                    s[0] += _num(r.get("expDlr"))
                    s[1] = r.get("statKor", "") or s[1]
        with con:
            con.execute("DELETE FROM item WHERE hs=? AND ym>=?", (hs, a))
            con.executemany("INSERT INTO item VALUES(?,?,?,?)", [(hs, m, u, k) for m, (u, k) in by.items() if m <= ym and u > 0])
            con.execute("DELETE FROM hs6 WHERE hs=?", (hs,))
            con.executemany("INSERT INTO hs6 VALUES(?,?,?,?)", [(hs, h, u, n) for h, (u, n) in six.items() if len(h) == 6 and u > 0])
            _mark(con, "item", hs, ym, True)
    finally:
        con.close()


def pull_country(hs: str, ym: str, *, path: Path | None = None) -> None:
    con = connect(path)
    try:
        had = pulled(con, "country", hs)
        n = REFRESH if had.get("ok") and had.get("ym", "") >= add_months(ym, -2) else BACK
        a = add_months(ym, 1 - n)
        acc: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
        names: dict[str, str] = {}
        for x, y in windows(a, ym):
            for r in _checked("country", hs, x, y, path):
                cc = r.get("statCd", "")
                c = acc[(_ym(r["year"]), cc)]
                c[0] += _num(r.get("expDlr"))
                c[1] += _num(r.get("expWgt"))
                names[cc] = r.get("statCdCntnKor1", "") or cc
        with con:
            con.execute("DELETE FROM country WHERE hs=? AND (ym>=? OR ym<?)", (hs, a, add_months(ym, 1 - BACK)))
            con.executemany("INSERT INTO country VALUES(?,?,?,?,?)",
                            [(hs, m, cc, u, k) for (m, cc), (u, k) in acc.items() if u > 0 and m <= ym])
            con.executemany("INSERT OR REPLACE INTO country_name VALUES(?,?)", list(names.items()))
            _mark(con, "country", hs, ym, True)
    finally:
        con.close()


def pull_six(hs6: str, ym: str, *, path: Path | None = None) -> None:
    """지역 합과 견줄 HS6 전국 총액(최근 24개월) — 지역 자료의 단위·누락을 잡는 대조군."""
    by: dict[str, int] = defaultdict(int)
    for x, y in windows(add_months(ym, 1 - BACK), ym):
        for r in _checked("item", hs6, x, y, path):
            by[_ym(r["year"])] += _num(r.get("expDlr"))
    con = connect(path)
    try:
        with con:
            con.execute("DELETE FROM six WHERE hs6=?", (hs6,))
            con.executemany("INSERT INTO six VALUES(?,?,?)", [(hs6, m, u) for m, u in by.items() if m <= ym])
            _mark(con, "six", hs6, ym, True)
    finally:
        con.close()


def pull_region(hs6: str, ym: str, *, path: Path | None = None, pool: ThreadPoolExecutor | None = None) -> None:
    """한 HS6 의 전국 시군구. 시도 하나라도 못 받으면 저장하지 않는다(부분을 완전본으로 굽지 않는다)."""
    con = connect(path)
    try:
        had = pulled(con, "region", hs6)
        n = REFRESH if had.get("ok") and had.get("ym", "") >= add_months(ym, -2) else BACK
        a = add_months(ym, 1 - n)
        jobs = sido_windows(a, ym)
        run = pool.map if pool else map
        got = list(run(lambda j: _region_rows(hs6, j[0], j[1], j[2], path), jobs))
        acc: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
        for rows in got:
            for m, rid, u, c in rows:
                acc[(m, rid)][0] += u
                acc[(m, rid)][1] += c
        with con:
            con.execute("DELETE FROM region WHERE hs6=? AND (ym>=? OR ym<?)", (hs6, a, add_months(ym, 1 - BACK)))
            con.executemany("INSERT INTO region VALUES(?,?,?,?,?)", [(hs6, m, r, u, c) for (m, r), (u, c) in acc.items() if m <= ym])
            _mark(con, "region", hs6, ym, True)
    finally:
        con.close()


def region_hs6(con: sqlite3.Connection, prefixes) -> tuple[list[str], float]:
    """지역을 물을 HS6 들과 그것이 품목 금액에서 덮는 비율. 금액이 큰 것부터 95% 또는 여섯 개까지."""
    q = ",".join("?" * len(prefixes))
    rows = con.execute(f"SELECT hs6, SUM(usd) u FROM hs6 WHERE hs IN ({q}) GROUP BY hs6 ORDER BY u DESC", tuple(prefixes)).fetchall()
    tot = sum(u for _h, u in rows)
    out, acc = [], 0
    for h, u in rows[:MAX_HS6]:
        out.append(h)
        acc += u
        if acc >= tot * HS6_SHARE:
            break
    return out, (acc / tot if tot else 0.0)


def fresh(con: sqlite3.Connection, kind: str, hs: str, ym: str) -> bool:
    p = pulled(con, kind, hs)
    return bool(p.get("ok")) and p["ym"] >= ym


# ── 동기화 ───────────────────────────────────────────────────────────
def _try(kind: str, hs: str, ym: str, path: Path | None, pool=None) -> str:
    """받고, 실패면 사유를 남긴다. 돌려주는 값은 사유(성공이면 '')."""
    try:
        if kind == "region":
            pull_region(hs, ym, path=path, pool=pool)
        else:
            {"item": pull_item, "country": pull_country, "six": pull_six}[kind](hs, ym, path=path)
        return ""
    except QuotaError:
        raise
    except Exception as exc:                                    # noqa: BLE001 — 한 품목이 전체를 막지 않게
        why = f"{type(exc).__name__}: {exc}" if not isinstance(exc, customs.CustomsAPIError) else str(exc)
        log.warning("한국 수출: %s %s 실패 — %s", kind, hs, why)
        con = connect(path)
        try:
            with con:
                old = pulled(con, kind, hs)
                _mark(con, kind, hs, old.get("ym", ""), False, why)
        finally:
            con.close()
        return why


def sync(items: tuple[Item, ...] = ITEMS, *, path: Path | None = None, out=print, budget_sec: float = 2400) -> dict:
    """모자란 것만 받는다: 품목 → 국가 → 지역. 끊겨도 다음 실행이 이어서 받는다."""
    t0 = time.time()
    ym = last_ym(path)
    con = connect(path)
    with con:
        con.execute("INSERT OR REPLACE INTO meta VALUES('latest', ?)", (ym,))
        now = datetime.now(KST).isoformat(timespec="seconds")
        con.execute("INSERT OR REPLACE INTO meta VALUES('checked', ?)", (now,))
        con.execute("INSERT OR IGNORE INTO release VALUES(?, ?)", (ym, now))     # 새 달을 처음 본 때 — 대시보드 링크의 NEW 가 읽는다
    out(f"한국 수출 동기화 · 원천 최신 달 {ym} · 품목 {len(items)}개")
    prefixes = list(dict.fromkeys(h for i in items for h in i.hs))
    done = {"latest": ym, "ok": 0, "fail": 0, "left": 0, "why": []}

    def run(kind: str, keys: list[str], one_by_one: bool = False) -> bool:
        todo = [k for k in keys if not fresh(con, kind, k, ym)]
        out(f"  {kind}: 받을 것 {len(todo)}/{len(keys)}")
        with ThreadPoolExecutor(WORKERS) as pool:
            try:
                it = ((k, _try(kind, k, ym, path, pool)) for k in todo) if one_by_one else \
                    zip(todo, pool.map(lambda k: _try(kind, k, ym, path), todo))
                for n, (k, why) in enumerate(it, 1):
                    done["fail" if why else "ok"] += 1
                    if why:
                        done["why"].append(f"{kind} {k}: {why}")
                    if n % 20 == 0:
                        out(f"    {n}/{len(todo)} · {time.time() - t0:.0f}초")
                    if time.time() - t0 > budget_sec:
                        done["left"] += len(todo) - n
                        out(f"  시간 예산 {budget_sec:.0f}초를 다 써 {len(todo) - n}개는 다음 실행이 이어서 받습니다")
                        pool.shutdown(wait=False, cancel_futures=True)
                        return False
            except QuotaError as exc:
                done["left"] += 1
                done["why"].append(str(exc))
                out(f"  {exc}")
                pool.shutdown(wait=False, cancel_futures=True)
                return False
        return True

    try:
        if run("item", prefixes) and run("country", prefixes):
            six = list(dict.fromkeys(h for i in items for h in region_hs6(con, i.hs)[0]))
            if run("six", six):
                run("region", six, one_by_one=True)
    finally:
        con.close()
    out(f"끝 · 성공 {done['ok']} · 실패 {done['fail']} · 남음 {done['left']} · {time.time() - t0:.0f}초")
    return done


# ── 읽기(화면·API 가 쓰는 값) ─────────────────────────────────────────
def pct(new, old) -> float | None:
    return round((new - old) / old * 100, 1) if new is not None and old else None


def latest(con: sqlite3.Connection) -> str:
    r = con.execute("SELECT v FROM meta WHERE k='latest'").fetchone()
    return r[0] if r else ""


def item_of(key: str) -> Item:
    """목록의 품목, 없으면 HS 코드 하나짜리 즉석 품목(이름은 공식 HS 표)."""
    if key not in BY_KEY:                                        # 화면에서 방금 넣은 품목 — 이 서버는 켜질 때의 목록을 들고 있다
        refresh()
    if key in BY_KEY:
        return BY_KEY[key]
    from trade.hs_names import load_hs_names
    names = load_hs_names()
    leaf = [n for k, n in names.items() if len(k) == 10 and k.startswith(key)]
    if not key.isdigit() or len(key) not in (4, 6, 10) or not leaf:
        raise KeyError(key)
    return Item(key, "직접 검색", hs_label(key) or leaf[0], (key,), ())


def hs_label(h: str) -> str:
    """공식 품명. '기타' 처럼 혼자서는 무엇인지 모를 짧은 이름이면 윗단계 이름을 앞에 붙인다."""
    from trade.hs_names import load_hs_names
    names = load_hs_names()
    n, up = names.get(h, ""), names.get(h[:{10: 6, 6: 4}.get(len(h), 4)], "")
    return f"{up[:40]} › {n}" if up and up != n and len(n) < 14 else n


def series(con: sqlite3.Connection, it: Item) -> dict[str, tuple[int, int]]:
    q = ",".join("?" * len(it.hs))
    return {m: (u, k) for m, u, k in con.execute(f"SELECT ym, SUM(usd), SUM(kg) FROM item WHERE hs IN ({q}) GROUP BY ym ORDER BY ym", it.hs)}


def summary(con: sqlite3.Connection, it: Item, ym: str) -> dict | None:
    """품목 한 줄 — 최신 달 금액과 비교들. 값이 없으면 None."""
    s = series(con, it)
    if not s:
        return None
    usd = {m: v[0] for m, v in s.items()}
    cur = usd.get(ym)
    t3 = [usd.get(add_months(ym, -k)) for k in range(3)]
    p3 = [usd.get(add_months(ym, -12 - k)) for k in range(3)]
    past = {m: v for m, v in usd.items() if m <= ym}
    peak = max(past, key=past.get)
    kg = s.get(ym, (0, 0))[1]
    return {"key": it.key, "name": it.name, "sector": it.sector, "usd": cur, "yoy": pct(cur, usd.get(add_months(ym, -12))),
            "mom": pct(cur, usd.get(add_months(ym, -1))),
            "m3": pct(sum(t3), sum(p3)) if None not in t3 and None not in p3 else None,
            "add": (cur - usd[add_months(ym, -12)]) if cur is not None and add_months(ym, -12) in usd else None,
            "peak": peak, "peak_gap": pct(cur, usd[peak]) if cur is not None else None,
            "price": round(cur / kg, 2) if cur and kg else None, "last": max(past),
            "spark": [usd.get(m) or 0 for m in months(add_months(ym, -23), ym)]}


def detail(con: sqlite3.Connection, it: Item, ym: str) -> dict:
    s = series(con, it)
    q = ",".join("?" * len(it.hs))
    py = add_months(ym, -12)
    ctry: dict[str, dict] = defaultdict(dict)
    for m, cc, u in con.execute(f"SELECT ym, cc, SUM(usd) FROM country WHERE hs IN ({q}) GROUP BY ym, cc", it.hs):
        ctry[cc][m] = u
    names = dict(con.execute("SELECT cc, name FROM country_name"))
    last12, prev12 = months(add_months(ym, -11), ym), months(add_months(ym, -23), py)
    rows = [{"cc": cc, "name": names.get(cc, cc), "usd": v.get(ym, 0), "py": v.get(py, 0),
             "y12": sum(v.get(m, 0) for m in last12), "py12": sum(v.get(m, 0) for m in prev12),
             "spark": [v.get(m, 0) for m in last12]} for cc, v in ctry.items()]
    rows.sort(key=lambda r: -r["y12"])
    return {"key": it.key, "name": it.name, "sector": it.sector, "hs": list(it.hs), "companies": list(it.companies), "ym": ym,
            "series": [[m, u, k] for m, (u, k) in s.items() if m <= ym], "sum": summary(con, it, ym),
            "countries": rows, "country_state": _state(con, "country", it.hs, ym), "region": regions(con, it, ym)}


def _state(con: sqlite3.Connection, kind: str, keys, ym: str) -> dict:
    """그 품목의 받은 상태 — ok(최신) / old(앞 달까지) / none(아직) 와 실패 사유."""
    ps = [pulled(con, kind, k) for k in keys]
    if ps and all(p.get("ok") and p["ym"] >= ym for p in ps):
        return {"s": "ok", "at": min(p["at"] for p in ps)}
    why = next((p["why"] for p in ps if p.get("why")), "")
    return {"s": "old" if ps and all(p.get("ym") for p in ps) else "none", "why": why}


def regions(con: sqlite3.Connection, it: Item, ym: str) -> dict:
    six, share = region_hs6(con, it.hs)
    if not six:
        return {"state": {"s": "none", "why": ""}, "rows": [], "hs6": []}
    st = _state(con, "region", six, ym)
    q = ",".join("?" * len(six))
    last12, prev12 = months(add_months(ym, -11), ym), months(add_months(ym, -23), add_months(ym, -12))
    by: dict[str, dict] = defaultdict(dict)
    for m, rid, u in con.execute(f"SELECT ym, rid, SUM(usd) FROM region WHERE hs6 IN ({q}) GROUP BY ym, rid", six):
        by[rid][m] = u
    rows = [{"id": rid, "usd": v.get(ym, 0), "py": v.get(add_months(ym, -12), 0),
             "y12": sum(v.get(m, 0) for m in last12), "py12": sum(v.get(m, 0) for m in prev12),
             "spark": [v.get(m, 0) for m in last12]} for rid, v in by.items()]
    rows = sorted((r for r in rows if r["y12"] or r["py12"]), key=lambda r: -r["y12"])
    names = dict(con.execute(f"SELECT hs6, name FROM hs6 WHERE hs6 IN ({q})", six))
    out = {"state": st, "hs6": [[h, _hs6_name(h) or names.get(h, "")] for h in six], "share": round(share, 3),
           "exact": all(len(h) <= 6 for h in it.hs), "rows": rows}
    tot = _hs6_total(con, six, last12)
    if tot and rows:
        out["cover"] = round(sum(r["y12"] for r in rows) / tot, 3)
        if not COVER_OK[0] <= out["cover"] <= COVER_OK[1]:
            out.update(rows=[], bad=True)
    return out


def _hs6_name(h: str) -> str:
    from trade.hs_names import load_hs_names
    return load_hs_names().get(h, "")


def _hs6_total(con: sqlite3.Connection, six: list[str], ms: list[str]) -> int:
    """지역 합과 견줄 그 HS6 들의 전국 총액. 하나라도 못 받았으면 0(판정하지 않는다)."""
    q, qm = ",".join("?" * len(six)), ",".join("?" * len(ms))
    got = con.execute(f"SELECT hs6, SUM(usd) FROM six WHERE hs6 IN ({q}) AND ym IN ({qm}) GROUP BY hs6", (*six, *ms)).fetchall()
    return sum(u for _h, u in got) if len(got) == len(six) else 0


def by_country(con: sqlite3.Connection, cc: str, ym: str) -> dict:
    """그 나라로 나간 목록 품목들 — 최신 달 금액과 전년 같은 달."""
    py = add_months(ym, -12)
    got: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    for hs, m, u in con.execute("SELECT hs, ym, usd FROM country WHERE cc=? AND ym IN (?, ?)", (cc, ym, py)):
        got[hs][m] += u
    rows = []
    for it in ITEMS:
        cur, old = (sum(got[h][m] for h in it.hs if h in got) for m in (ym, py))
        if cur or old:
            rows.append({"key": it.key, "name": it.name, "sector": it.sector, "usd": cur, "py": old})
    rows.sort(key=lambda r: -(r["usd"] - r["py"]))
    name = con.execute("SELECT name FROM country_name WHERE cc=?", (cc,)).fetchone()
    return {"cc": cc, "name": name[0] if name else cc, "ym": ym, "rows": rows}


def countries(con: sqlite3.Connection, ym: str) -> list[dict]:
    """목록 품목 합으로 본 나라 순위(검색·선택용)."""
    keys = {h for i in ITEMS for h in i.hs}
    names = dict(con.execute("SELECT cc, name FROM country_name"))
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    py = add_months(ym, -12)
    for hs, cc, m, u in con.execute("SELECT hs, cc, ym, usd FROM country WHERE ym IN (?, ?)", (ym, py)):
        if hs in keys:
            acc[cc][0 if m == ym else 1] += u
    return sorted(({"cc": c, "name": names.get(c, c), "usd": a, "py": b} for c, (a, b) in acc.items()), key=lambda r: -r["usd"])


# ── 즉석 조회(목록에 없는 HS 코드) ────────────────────────────────────
_busy: set[str] = set()
_busy_lock = threading.Lock()


def ensure(key: str, *, path: Path | None = None, start=None) -> dict:
    """화면이 고른 '목록 밖' 품목을 뒤에서 받는다(월 추이·국가 10~20초, 지역 20초쯤 더). 목록 품목은 동기화가 받으므로 여기서
    치지 않는다. 화면은 곧바로 열리고 `pending` 동안 다시 물어 온다 — 프록시(25초)를 붙잡지 않는다.
    돌려주는 값: {'pending': 받는 중인가, 'why': 못 받은 사유}."""
    it = item_of(key)
    con = connect(path)
    try:
        ym = latest(con)
        if not ym:
            return {"pending": False, "why": "아직 한 번도 동기화하지 않았습니다"}
        if it.key in BY_KEY:
            return {"pending": False, "why": ""}
        todo = [(k, h) for k in ("item", "country") for h in it.hs] + [("region", h) for h in region_hs6(con, it.hs)[0]]
        todo = [j for j in todo if not fresh(con, j[0], j[1], ym)]
        if not todo:
            return {"pending": False, "why": ""}
        failed = next((p["why"] for j in todo if (p := pulled(con, *j)).get("why")
                       and datetime.now(KST) - datetime.fromisoformat(p["at"]) < timedelta(minutes=10)), "")
    finally:
        con.close()
    with _busy_lock:
        if it.key in _busy:
            return {"pending": True, "why": ""}
        if failed:                                              # 방금 실패한 것을 화면 새로고침마다 다시 치지 않는다
            return {"pending": False, "why": failed}
        _busy.add(it.key)

    def work():
        now: tuple[str, str] = todo[0]
        try:
            with ThreadPoolExecutor(WORKERS) as pool:
                first = [j for j in todo if j[0] != "region"]
                for f in [(j, pool.submit(_try, *j, ym, path)) for j in first]:
                    now = f[0]
                    f[1].result()
                c = connect(path)
                try:
                    six = [h for h in region_hs6(c, it.hs)[0] if not fresh(c, "region", h, ym)]
                finally:
                    c.close()
                for h in six:
                    now = ("region", h)
                    _try("six", h, ym, path)
                    _try("region", h, ym, path, pool)
        except QuotaError as exc:
            log.warning("한국 수출: 즉석 조회 중단 — %s", exc)
            c = connect(path)
            try:
                with c:
                    _mark(c, *now, pulled(c, *now).get("ym", ""), False, str(exc))
            finally:
                c.close()
        finally:
            with _busy_lock:
                _busy.discard(it.key)

    try:
        (start or (lambda f: threading.Thread(target=f, daemon=True).start()))(work)
    except RuntimeError as exc:                                 # 스레드를 못 띄우면 표식을 풀어야 다음에 다시 된다
        with _busy_lock:
            _busy.discard(it.key)
        return {"pending": False, "why": str(exc)}
    with _busy_lock:
        return {"pending": it.key in _busy, "why": ""}


# ── CLI ──────────────────────────────────────────────────────────────
def check(out=print, *, path: Path | None = None) -> int:
    """읽기 전용 — 저장분이 어디까지 찼는지, 지역 합이 전국 총액과 맞는지. 원천은 최신 달만 한 번 묻는다."""
    p = path or db_path()
    if not p.exists():
        out(f"❌ 저장된 자료가 없습니다({p}) — 첫 동기화가 아직 안 끝났습니다")
        return 1
    con = connect(path)
    try:
        ym = latest(con)
        try:
            src = last_ym(path)
            out(f"원천 최신 달 {src} · 저장 최신 달 {ym or '없음'} {'✅' if src == ym else '⚠️ 다음 동기화가 받습니다'}")
        except Exception as exc:                                # noqa: BLE001
            out(f"⚠️ 원천을 못 물었습니다 — {exc}")
        bad = 0
        pre = list(dict.fromkeys(h for i in ITEMS for h in i.hs))
        six = list(dict.fromkeys(h for i in ITEMS for h in region_hs6(con, i.hs)[0]))
        for kind, keys in (("item", pre), ("country", pre), ("six", six), ("region", six)):
            n = sum(fresh(con, kind, k, ym) for k in keys)
            miss = [k for k in keys if not fresh(con, kind, k, ym)]
            bad += len(miss)
            out(f"  {kind:8} {n}/{len(keys)} {'✅' if keys and not miss else '⚠️ 없는 것 ' + ', '.join(miss[:8])}")
            for k in miss[:3]:
                w = pulled(con, kind, k).get("why")
                if w:
                    out(f"      {k}: {w}")
        cov = []
        for it in ITEMS:
            r = regions(con, it, ym)
            if r.get("cover") is not None:
                cov.append((r["cover"], it.name, bool(r.get("bad"))))
        if cov:
            cov.sort()
            out(f"  지역 합 ÷ 전국 총액: 가운데값 {cov[len(cov) // 2][0]:.0%} · 가장 낮은 {', '.join(f'{n} {c:.0%}' for c, n, _b in cov[:4])}"
                f" · 가장 높은 {', '.join(f'{n} {c:.0%}' for c, n, _b in cov[-2:])}")
            out(f"  범위를 벗어나 지역 칸을 비운 품목 {sum(b for *_x, b in cov)}개")
        else:
            out("  지역 검산 ❓ 대조할 품목이 아직 없습니다")
        out("오늘 조회 " + (" · ".join(f"{k} {n:,}/{DAILY_CAP[k]:,}" for k, n in con.execute(
            "SELECT kind, n FROM quota WHERE day=?", (datetime.now(KST).strftime("%Y-%m-%d"),))) or "0건"))
        return 1 if bad else 0
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="한국 수출(품목·국가·지역) 수집")
    ap.add_argument("--sync", action="store_true", help="모자란 것만 받는다")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if a.check or not a.sync:
        return check()
    try:
        d = sync(out=lambda s: print(s, flush=True))
    except Exception as exc:                                    # noqa: BLE001
        print(f"❌ 동기화 실패 — {type(exc).__name__}: {exc}", flush=True)
        return 1
    for w in d["why"][:10]:
        print("  ⚠️", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
