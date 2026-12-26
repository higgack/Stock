"""🇹🇼 대만 월매출 — 상장·장외·예비시장·비상장 공개회사 약 2,660곳의 매달 매출을 모은다(무료 · AI 0).

원천 셋:
- **거래소 공개 API**(TWSE·TPEx) — 네 시장의 '매월 영업수입 요약표'. 한 번에 전 회사, 회사마다 그 달·전월·작년 같은 달·누적과 변동 사유.
  최신 달만 준다. **한 달에 한 번 모아서** 나온다(2026-11월치 네 장 모두 작성일 12-17) — 회사별 속보가 아니다. 회사가 지난 숫자를 고치면 다음 달 표의 전월·작년 칸에 고친 값이 오므로 **거래소 값이 늘 이긴다**.
- **회사 명부**(같은 API) — 공식 영문 약칭.
- **FinMind** — 회사별 과거 매출(원 단위). 한 번 물으면 전 기간이 온다. 무료 한도(시간당 300번쯤)를 나눠 써 매시간 조금씩 채운다.
  회사마다 **발표한 날 무렵** 올라온다(실측 11월치: 폭스콘 12-05 · VIS 12-09 · TSMC·ASE 12-10) — 새 달의 속보는 여기서 받는다.
  저장 전에 거래소 값과 겹치는 달을 견줘 단위가 맞는지 본다.

금액은 전부 천 대만달러(千元)로 저장한다. 공시 시스템(MOPS) 화면은 자동 조회를 막고 있어 쓰지 않는다.

    python -m bot.tw_revenue --sync      # 새 발표 + 과거 채우기 + 화면
    python -m bot.tw_revenue --check     # 읽기 전용 점검
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from bot.tw_supply import IND, KO, OF, STAGES

log = logging.getLogger("bot.tw_revenue")
KST = timezone(timedelta(hours=9))
FIRST_YM = "2015-01"
_TWSE, _TPEX = "https://openapi.twse.com.tw/v1/opendata", "https://www.tpex.org.tw/openapi/v1"
MARKETS = {"L": "상장", "O": "장외", "R": "예비시장", "P": "비상장 공개"}
REV_URL = {"L": f"{_TWSE}/t187ap05_L", "O": f"{_TPEX}/mopsfin_t187ap05_O", "R": f"{_TPEX}/t187ap05_R", "P": f"{_TWSE}/t187ap05_P"}
CO_URL = {"L": f"{_TWSE}/t187ap03_L", "O": f"{_TPEX}/mopsfin_t187ap03_O", "R": f"{_TPEX}/mopsfin_t187ap03_R", "P": f"{_TWSE}/t187ap03_P"}
MIN_ROWS = {"L": 800, "O": 650, "R": 200, "P": 100}      # 이보다 적으면 잘린 응답으로 본다
FINMIND = "https://api.finmindtrade.com/api/v4/data"
HIST_PER_RUN = 240                  # 시간당 한도 300 중 종목 상세가 쓸 몫을 남긴다
FAST_PER_RUN = 160                  # 그 가운데 공급망·큰 회사 몫(나머지는 그 밖의 회사)
FAST_TOP = 300                      # 단계표에 없어도 매출이 이 순위 안이면 자주 묻는다
RETRY_DAYS = 30                     # FinMind 에 없던 회사는 이만큼 뒤에 다시
CONSTRUCTION = "建材營造"             # 준공 때 매출이 한꺼번에 잡힌다 — 급증·급감 순위에서 뺀다


def db_path() -> Path:
    return Path.home() / ".tradingagents" / "tw_revenue" / "tw_revenue.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS co(code TEXT PRIMARY KEY, name TEXT, en TEXT, mk TEXT, ind TEXT);
CREATE TABLE IF NOT EXISTS rev(code TEXT, ym TEXT, v INTEGER, src TEXT, PRIMARY KEY(code, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cum(code TEXT, ym TEXT, v INTEGER, py INTEGER, PRIMARY KEY(code, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS note(code TEXT, ym TEXT, text TEXT, PRIMARY KEY(code, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS seen(code TEXT, ym TEXT, at TEXT, PRIMARY KEY(code, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hist(code TEXT PRIMARY KEY, at TEXT, ok INTEGER, why TEXT);
CREATE TABLE IF NOT EXISTS ask(code TEXT PRIMARY KEY, at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    return con


# ── 값 읽기 ──────────────────────────────────────────────────────────
def num(s) -> int | None:
    """'13,955,298' → 13955298. 빈칸·'-' 는 0 이 아니라 '없음'."""
    t = str(s if s is not None else "").replace(",", "").strip()
    if t in ("", "-", "－", "N/A"):
        return None
    try:
        return int(round(float(t)))
    except ValueError:
        return None


def roc_ym(s) -> str:
    """민국 '11511' → '2026-11'. 모양이 다르면 빈 문자열."""
    t = str(s or "").strip()
    if not t.isdigit() or len(t) != 5 or not 1 <= int(t[3:]) <= 12:
        return ""
    return f"{int(t[:3]) + 1911}-{t[3:]}"


def add_months(ym: str, n: int) -> str:
    i = int(ym[:4]) * 12 + int(ym[5:7]) - 1 + n
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def pct(a, b) -> float | None:
    return round((a - b) / b * 100, 1) if a is not None and b and b > 0 else None


def get_json(url: str, params: dict | None = None, *, tries: int = 2):
    """JSON 으로 받는다. 잘린 응답은 파싱에서 걸려 한 번 더 묻는다. 끝까지 안 되면 사유를 던진다."""
    err: Exception | None = None
    for i in range(tries):
        if i:
            time.sleep(3)
        try:
            r = requests.get(url, params=params, timeout=60, headers={"Accept": "application/json"})
            if r.status_code == 402:
                raise QuotaError("FinMind 시간당 한도를 다 썼습니다")
            r.raise_for_status()
            return r.json()
        except QuotaError:
            raise
        except Exception as exc:                                # noqa: BLE001
            err = exc
    raise RuntimeError(f"{type(err).__name__}: {str(err)[:120]}")


class QuotaError(RuntimeError):
    pass


# ── 수집 ─────────────────────────────────────────────────────────────
def save_month(con: sqlite3.Connection, mk: str, rows: list[dict], now: datetime) -> int:
    """한 시장의 요약표를 넣는다. 돌려주는 값은 새로 처음 본 (회사, 달) 수."""
    first = not con.execute("SELECT 1 FROM rev WHERE src='o' AND code IN (SELECT code FROM co WHERE mk=?) LIMIT 1", (mk,)).fetchone()
    n = 0
    with con:
        for x in rows:
            code, ym = str(x.get("公司代號") or "").strip(), roc_ym(x.get("資料年月"))
            if not code or not ym:
                continue
            con.execute("INSERT INTO co VALUES(?,?,'',?,?) ON CONFLICT(code) DO UPDATE SET name=excluded.name, mk=excluded.mk, ind=excluded.ind",
                        (code, str(x.get("公司名稱") or code).strip(), mk, str(x.get("產業別") or "").strip()))
            cur = num(x.get("營業收入-當月營收"))
            for m, v in ((ym, cur), (add_months(ym, -1), num(x.get("營業收入-上月營收"))), (add_months(ym, -12), num(x.get("營業收入-去年當月營收")))):
                if v is not None:
                    con.execute("INSERT OR REPLACE INTO rev VALUES(?,?,?,'o')", (code, m, v))
            if cur is None:
                continue
            con.execute("INSERT OR REPLACE INTO cum VALUES(?,?,?,?)", (code, ym, num(x.get("累計營業收入-當月累計營收")), num(x.get("累計營業收入-去年累計營收"))))
            t = str(x.get("備註") or "").strip()
            if t and t not in ("-", "－", "無"):
                con.execute("INSERT OR REPLACE INTO note VALUES(?,?,?)", (code, ym, t[:600]))
            # 처음 켠 날 받은 것은 언제 발표됐는지 모른다 — 빈칸으로 남긴다
            n += con.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?)", (code, ym, "" if first else now.isoformat(timespec="minutes"))).rowcount
    return n


def pull_official(con: sqlite3.Connection, *, get=get_json, now: datetime | None = None) -> dict[str, str]:
    """네 시장. 돌려주는 값은 {시장: 사유(성공이면 '')} — 한 시장의 실패가 나머지를 막지 않는다."""
    now = now or datetime.now(KST)
    out = {}
    for mk, url in REV_URL.items():
        try:
            rows = get(url)
            if not isinstance(rows, list) or len(rows) < MIN_ROWS[mk]:
                raise RuntimeError(f"행이 {len(rows) if isinstance(rows, list) else 0}개뿐입니다(보통 {MIN_ROWS[mk]}개 이상)")
            save_month(con, mk, rows, now)
            out[mk] = ""
        except Exception as exc:                                # noqa: BLE001
            out[mk] = str(exc)[:160]
            log.warning("대만 월매출: %s 요약표 실패 — %s", MARKETS[mk], exc)
        with con:
            _meta(con, f"why_{mk}", out[mk])
            if not out[mk]:
                _meta(con, f"at_{mk}", now.isoformat(timespec="minutes"))
    return out


def pull_names(con: sqlite3.Connection, *, get=get_json) -> int:
    """공식 영문 약칭. 실패해도 화면은 한자 이름으로 나온다."""
    n = 0
    for mk, url in CO_URL.items():
        try:
            rows = get(url)
            with con:
                for x in rows:
                    code = str(x.get("公司代號") or x.get("SecuritiesCompanyCode") or "").strip()
                    en = " ".join(str(x.get("英文簡稱") or x.get("Symbol") or "").replace("\u3000", " ").split())
                    if code and en:
                        n += con.execute("UPDATE co SET en=? WHERE code=?", (en[:40], code)).rowcount
        except Exception as exc:                                # noqa: BLE001
            log.warning("대만 월매출: %s 명부 실패 — %s", MARKETS[mk], exc)
    return n


def pull_history(con: sqlite3.Connection, code: str, *, get=get_json, now: datetime | None = None) -> str:
    """한 회사의 과거 매출. 돌려주는 값은 사유(성공이면 '')."""
    now = now or datetime.now(KST)
    d = get(FINMIND, {"dataset": "TaiwanStockMonthRevenue", "data_id": code, "start_date": f"{FIRST_YM}-01"})
    got: dict[str, int] = {}
    for r in (d or {}).get("data") or []:
        try:
            got[f"{int(r['revenue_year']):04d}-{int(r['revenue_month']):02d}"] = int(round(float(r["revenue"]) / 1000))
        except (KeyError, TypeError, ValueError):
            continue
    why = "" if got else "FinMind 에 없는 회사입니다"
    if got:
        off = dict(con.execute("SELECT ym, v FROM rev WHERE code=? AND src='o'", (code,)))
        both = [(got[m], v) for m, v in off.items() if m in got and v and got[m]]
        # 작년 값은 회사가 고쳤을 수 있어 하나만 어긋나는 것은 정상 — 겹치는 달이 전부 크게 다르면 단위나 회사가 다른 것이다
        if both and not any(.5 < a / b < 2 for a, b in both):
            why = f"거래소 값과 맞지 않습니다(겹치는 {len(both)}개월)"
    with con:
        if not why:
            con.executemany("INSERT OR IGNORE INTO rev VALUES(?,?,?,'f')", [(code, m, v) for m, v in got.items() if m >= FIRST_YM])
        con.execute("INSERT OR REPLACE INTO hist VALUES(?,?,?,?)", (code, now.isoformat(timespec="minutes"), int(not why), why))
    return why


def expected(now: datetime) -> str:
    """지금 발표되고 있는 달 — 지난달."""
    return add_months(f"{now:%Y-%m}", -1)


def pending(con: sqlite3.Connection, now: datetime) -> tuple[list[str], list[str]]:
    """새 달을 아직 안 낸 회사 — (공급망·큰 회사, 그 밖). 각각 물어본 지 오래된 순, 같으면 단계표 회사·큰 순."""
    ym = expected(now)
    size = dict(con.execute("SELECT code, v FROM rev WHERE ym=?", (add_months(ym, -1),)))
    top = set(sorted(size, key=lambda c: -(size[c] or 0))[:FAST_TOP])
    rows = con.execute("""SELECT c.code, COALESCE(a.at, '') FROM co c LEFT JOIN ask a ON a.code=c.code LEFT JOIN hist h ON h.code=c.code
        WHERE c.mk<>'P' AND COALESCE(h.ok, 1)=1 AND NOT EXISTS (SELECT 1 FROM rev r WHERE r.code=c.code AND r.ym=?)""", (ym,)).fetchall()
    rows.sort(key=lambda r: (r[1], r[0] not in OF, -(size.get(r[0]) or 0)))
    fast = [c for c, _a in rows if c in OF or c in top]
    return fast, [c for c, _a in rows if not (c in OF or c in top)]


def pull_fresh(con: sqlite3.Connection, code: str, *, get=get_json, now: datetime) -> bool:
    """한 회사의 새 달 매출이 나왔나. 나왔으면 넣고 True. 거래소 표가 나오면 그 값이 덮는다."""
    ym = expected(now)
    d = get(FINMIND, {"dataset": "TaiwanStockMonthRevenue", "data_id": code, "start_date": f"{now:%Y-%m}-01"})
    v = next((r.get("revenue") for r in (d or {}).get("data") or []
              if f"{r.get('revenue_year')}-{int(r.get('revenue_month') or 0):02d}" == ym), None)
    at = now.isoformat(timespec="minutes")
    with con:
        con.execute("INSERT OR REPLACE INTO ask VALUES(?,?)", (code, at))
        if v is None:
            return False
        con.execute("INSERT OR IGNORE INTO rev VALUES(?,?,?,'f')", (code, ym, int(round(float(v) / 1000))))
        con.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?)", (code, ym, at))
    return True


def _meta(con: sqlite3.Connection, k: str, v: str) -> None:
    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))


def meta(con: sqlite3.Connection, k: str) -> str:
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


def history_queue(con: sqlite3.Connection, now: datetime) -> list[str]:
    """아직 과거를 안 받은 회사 — 공급망 단계 회사 먼저, 그다음 매출이 큰 순. 비상장은 맨 뒤.
    받은 뒤 최근 1년에 빈 달이 생긴 회사(서버가 한 달 넘게 멈췄던 경우)도 다시 받는다."""
    old = (now - timedelta(days=RETRY_DAYS)).isoformat(timespec="minutes")
    ym = table_month(con)                                       # 거래소 표의 달 — 발표가 덜 된 새 달을 '빈 달' 로 보지 않게
    if not ym:
        return []
    back = add_months(ym, -11)
    rows = con.execute("""SELECT c.code, c.mk, h.ok, h.at,
          (SELECT MAX(v) FROM rev r WHERE r.code=c.code AND r.src='o'), (SELECT COUNT(*) FROM rev r WHERE r.code=c.code AND r.ym BETWEEN ? AND ?)
        FROM co c LEFT JOIN hist h ON h.code=c.code""", (back, ym)).fetchall()
    need = [(c not in OF, mk == "P", -(v or 0), c) for c, mk, ok, at, v, n in rows
            if ok is None or (at < old and (not ok or n < 12))]
    return [c for *_x, c in sorted(need)]


def sync(*, out=print, get=get_json, redraw=lambda: None, now: datetime | None = None, limit: int = HIST_PER_RUN, pause: float = .3, budget_sec: float = 1500) -> dict:
    now = now or datetime.now(KST)
    con = connect()
    t0 = time.time()
    try:
        last = min((meta(con, f"at_{m}") for m in MARKETS), default="")
        # 거래소 표는 한 달에 한 번 나온다. 새 표가 나올 때가 됐는데(10일부터) 아직이면 시간마다, 그 밖은 하루 한 번.
        if (now.day >= 10 and table_month(con) < expected(now)) or not last or datetime.fromisoformat(last) < now - timedelta(hours=20):
            why = pull_official(con, get=get, now=now)
            redraw()                                            # 뒤의 회사별 조회가 길다 — 전 회사 숫자는 먼저 보여 준다
            out("요약표: " + " · ".join(f"{MARKETS[m]} {'✅' if not w else '⚠️ ' + w}" for m, w in why.items()))
        if not meta(con, "names") or datetime.fromisoformat(meta(con, "names")) < now - timedelta(days=7):
            n = pull_names(con, get=get)
            if n:
                with con:
                    _meta(con, "names", now.isoformat(timespec="minutes"))
            out(f"영문 약칭 {n}곳")
        fast, rest = pending(con, now)
        fast_n = min(limit * FAST_PER_RUN // HIST_PER_RUN, len(fast))
        ask, came, stop = fast[:fast_n] + rest[:max(limit - fast_n, 0)], 0, ""
        ask += fast[fast_n:fast_n + limit - len(ask)]
        for n, code in enumerate(ask):
            try:
                came += pull_fresh(con, code, get=get, now=now)
            except QuotaError as exc:
                stop, ask = str(exc), ask[:n]
                break
            except Exception as exc:                            # noqa: BLE001 — 다음 시간에 다시 묻는다
                log.warning("대만 월매출: %s 새 달 확인 실패 — %s", code, exc)
            if time.time() - t0 > budget_sec:
                stop, ask = "시간 예산", ask[:n + 1]
                break
            time.sleep(pause)
        if ask:
            out(f"{expected(now)} 새 발표: {len(ask)}곳에 물어 {came}곳 나옴 · 아직 {len(fast) + len(rest) - came:,}곳")
        limit -= len(ask)
        q, done, bad = history_queue(con, now), 0, 0
        for code in [] if stop else q[:max(limit, 0)]:
            if time.time() - t0 > budget_sec:
                stop = "시간 예산"
                break
            try:
                done += 1
                bad += bool(pull_history(con, code, get=get, now=now))
            except QuotaError as exc:
                done -= 1
                stop = str(exc)
                break
            except Exception as exc:                            # noqa: BLE001 — 잠깐 끊긴 것은 기록하지 않고 다음 실행이 다시
                log.warning("대만 월매출: %s 과거 실패 — %s", code, exc)
                bad += 1
                if bad >= 10 and bad == done:
                    stop = f"연속 실패({exc})"
                    break
            time.sleep(pause)
        out(f"과거 매출: 받을 것 {len(q)}곳 중 {done}곳 · 없거나 실패 {bad}곳{' · 멈춤: ' + stop if stop else ''} · {time.time() - t0:.0f}초")
        return {"queue": len(q), "done": done, "bad": bad, "stop": stop, "asked": len(ask), "came": came}
    finally:
        con.close()


# ── 읽기 ─────────────────────────────────────────────────────────────
def table_month(con: sqlite3.Connection) -> str:
    """거래소 표의 가장 최근 달."""
    return con.execute("SELECT MAX(ym) FROM cum").fetchone()[0] or ""


def newest(con: sqlite3.Connection) -> str:
    """한 회사라도 발표한 가장 최근 달."""
    return con.execute("SELECT MAX(ym) FROM seen").fetchone()[0] or ""


def load(con: sqlite3.Connection) -> tuple[dict[str, dict], dict[str, dict[str, int]]]:
    cos = {c: {"code": c, "name": n, "en": e, "mk": m, "ind": i} for c, n, e, m, i in con.execute("SELECT code, name, en, mk, ind FROM co")}
    rev: dict[str, dict[str, int]] = defaultdict(dict)
    for c, m, v in con.execute("SELECT code, ym, v FROM rev"):
        rev[c][m] = v
    return cos, rev


def progress(cos: dict, rev: dict, ym: str) -> dict:
    """그 달을 발표한 회사 수와, 전월 매출로 잰 비중(큰 회사가 아직이면 낮다). 비상장은 뺀다."""
    pm = add_months(ym, -1)
    base = [c for c, d in cos.items() if d["mk"] != "P" and (rev[c].get(pm) is not None or rev[c].get(ym) is not None)]
    got = [c for c in base if rev[c].get(ym) is not None]
    tot = sum(max(rev[c].get(pm) or 0, 0) for c in base)
    return {"n": len(got), "of": len(base), "w": round(sum(max(rev[c].get(pm) or 0, 0) for c in got) / tot, 3) if tot else 0}


def streak(s: dict[str, int], ym: str) -> int:
    """전년비가 몇 달째 같은 방향인가(+늘어남 / −줄어듦). 견줄 수 없는 달에서 멈춘다."""
    n, sign = 0, 0
    while True:
        a, b = s.get(ym), s.get(add_months(ym, -12))
        if a is None or not b or b <= 0 or a == b or (sign and (a > b) != (sign > 0)):
            return n * sign
        sign = 1 if a > b else -1
        n += 1
        ym = add_months(ym, -1)


def record(s: dict[str, int], ym: str) -> str:
    """그 달이 저장된 이력에서 최고면 이력 시작 연도('2015'). 이력이 3년이 안 되면 말하지 않는다."""
    v, past = s.get(ym), [m for m in s if m < ym]
    if v is None or len(past) < 36 or v <= max(s[m] for m in past) or v <= 0:
        return ""
    return min(past)[:4]


def agg(codes, rev: dict, ym: str) -> dict:
    """여러 회사 합 — 증감은 **두 달 모두 있는 회사만** 견준다(발표가 덜 끝난 달·신규 상장이 증감을 만들지 않게)."""
    have = [c for c in codes if rev[c].get(ym) is not None]

    def g(back: int) -> float | None:
        p = add_months(ym, -back)
        both = [c for c in have if rev[c].get(p) is not None]
        return pct(sum(rev[c][ym] for c in both), sum(rev[c][p] for c in both)) if both else None
    return {"v": sum(rev[c][ym] for c in have), "n": len(have), "of": sum(1 for c in codes if rev[c]), "yoy": g(12), "mom": g(1)}


def series(codes, rev: dict, ym: str, *, need: float = .7, start: str = FIRST_YM) -> list[list]:
    """[달, 합계, 전년비]. 지금 매출 기준으로 70% 넘게 갖춘 달만 — 이력이 덜 찬 달을 작은 매출로 그리지 않는다."""
    codes = [c for c in codes if rev[c]]
    size = {c: max(next((rev[c][m] for m in sorted(rev[c], reverse=True)), 0), 0) for c in codes}
    tot = sum(size.values())
    out, m = [], start
    while tot and m <= ym:
        if sum(size[c] for c in codes if m in rev[c]) / tot >= need:
            a = agg(codes, rev, m)
            out.append([m, a["v"], a["yoy"]])
        m = add_months(m, 1)
    return out


def label(c: dict) -> str:
    """화면 이름 — 널리 쓰는 한글, 없으면 공식 영문 약칭, 그것도 없으면 한자."""
    return KO.get(c["code"]) or c["en"] or c["name"]


def ticker(c: dict) -> str:
    """종목 조회 주소. 예비시장·비상장은 시세 원천이 없어 비운다."""
    return c["code"] + {"L": ".TW", "O": ".TWO"}[c["mk"]] if c["mk"] in "LO" and len(c["code"]) == 4 else ""


def check(out=print) -> int:
    """읽기 전용 점검. 0 정상 · 1 문제 · 2 판정 불가."""
    if not db_path().exists():
        out("❓ 아직 한 번도 받지 않았습니다(매달 1~12일은 매시, 그 밖은 하루 한 번 받습니다)")
        return 2
    con = sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True)
    try:
        cos, rev = load(con)
        ym = newest(con)
        if not ym:
            out("❓ 요약표를 아직 못 받았습니다")
            return 2
        bad = 0
        p = progress(cos, rev, ym)
        ask = con.execute("SELECT MAX(at) FROM ask").fetchone()[0]
        out(f"거래소 표 {table_month(con)} · 새 발표 마지막 확인 {ask or '아직 없음'}")
        out(f"최신 달 {ym} · 발표 {p['n']:,}/{p['of']:,}곳(매출 비중 {p['w'] * 100:.0f}%) · 회사 {len(cos):,}곳")
        for m, nm in MARKETS.items():
            w = meta(con, f"why_{m}")
            bad += bool(w)
            out(f"  {'⚠️' if w else '✅'} {nm:<7} {sum(d['mk'] == m for d in cos.values()):>5,}곳 · 확인 {meta(con, f'at_{m}')[:16] or '없음'}{' · ' + w if w else ''}")
        ok, no = (con.execute("SELECT COUNT(*) FROM hist WHERE ok=?", (k,)).fetchone()[0] for k in (1, 0))
        left = len(cos) - ok - no
        out(f"  {'✅' if not left else '⏳'} 과거 매출 {ok:,}곳 · FinMind 에 없음 {no:,}곳 · 남음 {left:,}곳(한 번에 {HIST_PER_RUN}곳씩)")
        miss = [c for s in STAGES for c in s.codes if c not in cos]
        bad += bool(miss)
        out(f"  {'⚠️ 명부에 없는 공급망 회사 ' + ', '.join(miss) if miss else '✅ 공급망 단계 회사 모두 명부에 있음'}")
        unk = sorted({d["ind"] for d in cos.values()} - set(IND) - {""})
        if unk:
            out("  ℹ️ 한글 이름이 없는 업종(원문으로 표시): " + ", ".join(unk))
        # 대조군 — 회사 합과 거래소가 준 누적이 맞는가(이력이 찬 회사만)
        tm = table_month(con)
        yr, okn, diff = [f"{tm[:5]}{i:02d}" for i in range(1, int(tm[5:] or 0) + 1)], 0, []
        for c, v in con.execute("SELECT code, v FROM cum WHERE ym=? AND v>0", (tm,)):
            if all(m in rev[c] for m in yr):
                s = sum(rev[c][m] for m in yr)
                if abs(s - v) <= max(abs(v) * .02, 50):
                    okn += 1
                else:
                    diff.append((abs(s - v), c, s, v))
        n = okn + len(diff)
        if not n:
            out("  ❓ 누적 대조 — 이력이 찬 회사가 아직 없어 판정할 수 없습니다")
        else:
            wrong = okn / n < .9
            bad += wrong
            out(f"  {'❌' if wrong else '✅'} 월별 합 = 거래소 누적: {okn:,}/{n:,}곳 일치(2% 안) · 어긋난 큰 곳 "
                + (", ".join(f"{c} {cos[c]['name']} {s / v * 100 - 100:+.0f}%" for _d, c, s, v in sorted(diff, reverse=True)[:5]) or "없음"))
        return 1 if bad else 0
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="대만 월매출")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if a.check or not a.sync:
        return check()
    from bot.tw_revenue_page import regenerate

    def draw() -> None:
        try:
            regenerate()
        except Exception as exc:                                # noqa: BLE001 — 중간 그리기 실패가 수집을 막지 않게
            log.warning("대만 월매출: 중간 화면 실패 — %s", exc)
    draw()                                                      # 첫 실행이 끝나기 전에 눌러도 404 가 아니라 '기다리는 중' 이 나오게
    sync(out=lambda s: print(s, flush=True), redraw=draw)
    print("화면:", "다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
