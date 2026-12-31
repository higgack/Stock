"""📊 실적 발표 결과 — 예상과 얼마나 달랐고 주가가 어떻게 움직였나(TenQ 방식 개편 3단계, 사용자 2026-12-26 "일정·발표 시작해줘").

원천(전부 이미 쓰던 것, 추가 비용 0)
  · 미국: Finnhub 실적 일정의 예상·실제 EPS 와 매출(`earnings_calendar.us_month` — 달력과 같은 캐시).
  · 한국: DART 잠정실적 공시(`dart_feed` 저장분)로 누가 냈는지 알고, 예상·실제 영업이익은 WISEreport(FnGuide)에서 받는다. 예상이 없는 회사는 공시의 전년 대비만.
  · 일본·홍콩·대만·중국: 야후 달력에 있던 주요 종목의 예정일이 지나면 예상·실제 EPS.
  · 종가: 한국 = KRX 하루치 표(날짜당 한 번), 그 밖 = 야후 일봉.

주가 반응을 재는 창
  · 미국 장전 발표 = 전날 종가 → 그날 종가, 장후 발표 = 그날 종가 → 다음 거래일 종가.
  · 발표 시각을 모르면(한국·아시아·미국 일부) 전날 종가 → 다음 거래일 종가. 이틀이라 시장 전체의 움직임이 더 섞인다.

  python -m bot.earn_results --sync     받고 화면을 다시 만든다(타이머: 매일 07:20·18:40 KST)
  python -m bot.earn_results --check    저장분 상태(원천을 부르지 않는다)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.earn_results")
KST = timezone(timedelta(hours=9))
BACK = 60                        # 화면에 싣는 날 수
KEEP = 500                       # 저장하는 날 수
WISE_MAX, WISE_GAP = 260, .4     # 한 번에 묻는 회사 수 · 사이 간격(초)
ASIA_MAX = 60
PX_MAX, PX_PACK = 480, 80        # 한 번에 종가를 묻는 종목 수 · 묶음
PX_TRIES = 6
BIG = 5e8                        # 주가 반응까지 재는 미국 회사의 예상 매출(달러) — 관심·보유는 크기와 무관
ASIA = {"JP": "jp", "HK": "hk", "TW": "tw", "CN_A": "cn", "EU": "eu"}
COLS = ("m", "tk", "d", "name", "hour", "per", "eps_e", "eps_a", "rev_e", "rev_a", "op_e", "op_a", "op_y", "ni_e", "ni_a", "rev_y", "turn", "url", "src")


def db_path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_EARN_DB") or Path.home() / ".tradingagents" / "earn_results.db")


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript("""
CREATE TABLE IF NOT EXISTS rep(m TEXT, tk TEXT, d TEXT, name TEXT, hour TEXT, per TEXT, eps_e REAL, eps_a REAL, rev_e REAL, rev_a REAL, op_e REAL, op_a REAL, op_y REAL,
 ni_e REAL, ni_a REAL, rev_y REAL, turn TEXT, url TEXT, src TEXT, p0 REAL, p1 REAL, d0 TEXT, d1 TEXT, tries INT DEFAULT 0, PRIMARY KEY(m, tk, d));
CREATE TABLE IF NOT EXISTS due(m TEXT, tk TEXT, d TEXT, name TEXT, n INT DEFAULT 0, PRIMARY KEY(m, tk, d));
CREATE TABLE IF NOT EXISTS asked(tk TEXT, d TEXT, at REAL, n INT, PRIMARY KEY(tk, d));
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);""")
    have = {r["name"] for r in con.execute("PRAGMA table_info(due)")}
    for c in ("eps_e", "rev_e"):                                 # 발표 전 증권사 예상(2027-01-01) — 옛 DB 에 칸을 더한다
        if c not in have:
            try:
                con.execute(f"ALTER TABLE due ADD COLUMN {c} REAL")
            except sqlite3.OperationalError:                     # 다른 프로세스가 방금 더했다
                pass
    return con


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


# ── 판정 ─────────────────────────────────────────────────────────────
def verdict(act, est, nd: int = 2) -> str:
    """'상회' · '하회' · '부합' · ''(비교할 수 없음). 화면에 적는 자릿수로 반올림해 견준다."""
    a, e = num(act), num(est)
    if a is None or e is None:
        return ""
    a, e = round(a, nd), round(e, nd)
    return "상회" if a > e else "하회" if a < e else "부합"


def gap(act, est, floor: float = 0.0) -> float | None:
    """예상과의 차이(%). 예상이 0 이거나 적자거나 너무 작으면 비율이 뜻을 잃으므로 만들지 않는다."""
    a, e = num(act), num(est)
    if a is None or e is None or e <= floor:
        return None
    return (a / e - 1) * 100


def judge(r) -> tuple[str, float | None]:
    """(판정, 차이%) — 한국은 영업이익(억원), 그 밖은 EPS. 그것이 없으면 한국은 순이익, 그 밖은 매출."""
    r = dict(r)
    if r["m"] == "kr":
        for a, e in (("op_a", "op_e"), ("ni_a", "ni_e")):
            if v := verdict(r[a], r[e], 0):
                return v, gap(r[a], r[e], 5)
        return "", None
    if v := verdict(r["eps_a"], r["eps_e"]):
        return v, gap(r["eps_a"], r["eps_e"], .05 if r["m"] == "us" else 0)
    return verdict(r["rev_a"], r["rev_e"], 0), gap(r["rev_a"], r["rev_e"])


def react(r) -> float | None:
    a, b = num(r["p0"]), num(r["p1"])
    return (b / a - 1) * 100 if a and b else None


# ── 미국 ─────────────────────────────────────────────────────────────
def _back(y: int, m: int) -> tuple[int, int]:
    return (y - 1, 12) if m == 1 else (y, m - 1)


def put(con, r: dict) -> None:
    """한 건 저장. 같은 날의 종가는 지키되, 발표 시각이 바뀌면 재는 창이 달라지므로 비운다."""
    old = con.execute("SELECT hour FROM rep WHERE m=? AND tk=? AND d=?", (r["m"], r["tk"], r["d"])).fetchone()
    con.execute(f"INSERT INTO rep({','.join(COLS)}) VALUES({','.join('?' * len(COLS))}) ON CONFLICT(m, tk, d) DO UPDATE SET "
                + ",".join(f"{c}=excluded.{c}" for c in COLS[3:]), [r.get(c) for c in COLS])
    if old and (old["hour"] or "") != (r.get("hour") or ""):
        con.execute("UPDATE rep SET p0=NULL, p1=NULL, d0=NULL, d1=NULL, tries=0 WHERE m=? AND tk=? AND d=?", (r["m"], r["tk"], r["d"]))


def sync_us(con, today: date, *, month=None) -> tuple[int, int, str]:
    """(담은 수, 예상이 없어 뺀 수, 못 받은 사유)."""
    if month is None:
        from bot.earnings_calendar import us_month as month
    y, m, n, none, why = today.year, today.month, 0, 0, ""
    for _ in range(3):
        rows, w = month(y, m)
        why = why or (w if w in ("key", "http") else "")
        for e in rows:
            a = (num(e.get("eps_actual")), num(e.get("revenue_actual")))
            d, tk = str(e.get("date") or ""), str(e.get("symbol") or "").upper()
            if a == (None, None) or not tk or not d or d > today.isoformat():
                continue
            est = (num(e.get("eps_estimate")), num(e.get("revenue_estimate")) or None)
            if est == (None, None):
                none += 1
                continue
            per = f"{e['year']}Q{e['quarter']}" if e.get("year") and e.get("quarter") else ""
            if per:                                       # 원천이 발표일을 고쳐 보내면 옛 날짜의 같은 분기를 지운다
                con.execute("DELETE FROM rep WHERE m='us' AND tk=? AND per=? AND d<>?", (tk, per, d))
            put(con, {"m": "us", "tk": tk, "d": d, "name": e.get("name") or "", "hour": e.get("hour") or "", "per": per, "eps_e": est[0], "eps_a": a[0],
                      "rev_e": est[1], "rev_a": a[1], "src": "Finnhub"})
            n += 1
        y, m = _back(y, m)
    con.commit()
    return n, none, why


# ── 한국 ─────────────────────────────────────────────────────────────
_WON = re.compile(r"(-?[\d,]+(?:\.\d+)?)(조|억|만)?원")


def won(s: str) -> float | None:
    """'1.2조원' → 12000(억원)."""
    m = _WON.search(s or "")
    return None if not m else float(m[1].replace(",", "")) * {"조": 1e4, "억": 1, "만": 1e-4, None: 1e-8}[m[2]]


def _yoy(rest: str) -> tuple[float | None, str]:
    t = re.search(r"흑자전환|적자전환|적자지속", rest)
    p = re.search(r"전년(?:동기대비|동월|동기)\s*([-+][\d.]+)%", rest)
    return (float(p[1]) if p and not t else None), (t[0] if t else "")


def of_card(it: dict) -> dict | None:
    """DART 잠정실적 카드 한 장 → {kind: 'q'|'m'|'y', mon, op_a, rev_a, ni_a, op_y, rev_y, turn}. 숫자가 없으면 None."""
    nm = str(it.get("report_nm") or "")
    if "자회사" in nm or "전망" in nm or not ("잠정" in nm or "손익구조" in nm):
        return None
    ls = [str(x) for x in it.get("detail") or []]
    head = next((x for x in ls if x.startswith("구분:")), "")
    kind = "y" if "연간" in head else "m" if "월별" in head else "q"
    mon = re.search(r"\((\d\d)(?:\.|년)\s*(\d{1,2})", head)
    out: dict = {"kind": kind, "mon": int(mon[2]) if mon else 0}
    for key, lab in (("rev", "매출액"), ("op", "영업이익"), ("ni", "당기순이익")):
        x = next((x for x in ls if re.match(lab + r"(?:\(당월\)|\(순매출\))?:", x)), "")
        body = x.split(":", 1)[1] if x else ""
        out[key + "_a"] = won(body.split("(")[0])
        if key != "ni":
            out[key + "_y"], t = _yoy(body)
            if kind == "y" and (p := re.search(r"·\s*([-+][\d.]+)%", body)):
                out[key + "_y"] = float(p[1])
            if key == "op":
                out["turn"] = t
    if x := next((x for x in ls if x.startswith("영업이익(전년동기):")), ""):
        out["op_y"], out["turn"] = _yoy(x)
    return out if any(out[k] is not None for k in ("op_a", "rev_a", "ni_a")) else None


def filings(today: date, days: int = BACK, load=None) -> list[dict]:
    """최근 잠정실적 공시 [{tk, d, name, url, card}] — 정정 공시와 매달 내는 회사의 월 실적은 뺀다."""
    if load is None:
        from bot.dart_feed import load_all_archives as load
    seen: dict[str, list] = {}
    for ds, its in load(days_back=days).items():
        for it in its:
            nm, tk = str(it.get("report_nm") or ""), str(it.get("stock_code") or "")
            if not tk or "정정" in nm or "자회사" in nm or "전망" in nm or not ("잠정" in nm or "손익구조" in nm):
                continue
            raw = str(it.get("date") or "")
            d = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}" if len(raw) == 8 else ds
            seen.setdefault(tk, []).append({"tk": tk, "d": d, "name": it.get("corp_name") or "", "url": it.get("url") or "", "card": of_card(it), "month": "잠정" in nm})
    out = []
    for xs in seen.values():
        for x in xs:
            c = x["card"]
            if c and c["kind"] == "m":
                near = any(15 <= abs((date.fromisoformat(x["d"]) - date.fromisoformat(z["d"])).days) <= 50 for z in xs if z["month"])
                if c["mon"] % 3 or near:                 # 9월분이라도 8월분·10월분을 따로 낸 회사면 한 달 치다
                    x["monthly"] = True
            out.append(x)
    return sorted(out, key=lambda x: (x["d"], x["tk"]), reverse=True)


def of_wise(w: dict | None) -> list[dict]:
    """WISEreport 표 → 발표가 끝난 분기 [{d, per, op_e, op_a, op_y, ni_e, ni_a}]."""
    out = []
    for i, p in enumerate((w or {}).get("periods") or []):
        g = lambda a, b: num((w[a].get(b) or [None] * 9)[i]) if i < len(w[a].get(b) or []) else None  # noqa: E731
        ann = (w.get("announce") or [""] * 9)
        m = re.search(r"(\d{4})/(\d\d)/(\d\d)", str(ann[i] if i < len(ann) else ""))
        r = {"op_e": g("op", "consensus"), "op_a": g("op", "actual"), "op_y": g("op", "yoy"), "ni_e": g("ni", "consensus"), "ni_a": g("ni", "actual")}
        if m and (r["op_a"] is not None or r["ni_a"] is not None):
            out.append({"d": f"{m[1]}-{m[2]}-{m[3]}", "per": p, **r})
    return out


def sync_kr(con, today: date, *, load=None, wise=None, sleep=time.sleep, now: float | None = None) -> tuple[int, int, int]:
    """(담은 수, 예상까지 있는 수, 다음 실행으로 미룬 수)."""
    if wise is None:
        from bot.wisereport_earnings import fetch_earnings_surprise as wise
    now, n, full, ask = now or time.time(), 0, 0, 0
    late = 0
    for f in filings(today, load=load):
        c, tk, d = f["card"], f["tk"], f["d"]
        have = con.execute("SELECT op_e, ni_e FROM rep WHERE m='kr' AND tk=? AND abs(julianday(d)-julianday(?))<=5 AND src LIKE '%FnGuide%'", (tk, d)).fetchone()
        if have:
            continue
        old = con.execute("SELECT at, n FROM asked WHERE tk=? AND d=?", (tk, d)).fetchone()
        age = (today - date.fromisoformat(d)).days
        # 표에 올라오는 데 며칠 걸린다 — 발표 뒤 열흘 동안 실행마다 다시 보고, 그 뒤엔 네 번에서 멈춘다
        if not old or old["n"] < 4 or age <= 10 and now - old["at"] > 9 * 3600 and old["n"] < 16:
            if ask >= WISE_MAX:
                late += 1
            else:
                if ask:
                    sleep(WISE_GAP)
                ask += 1
                got = of_wise(wise(tk, max_age=8 * 3600))
                con.execute("INSERT INTO asked VALUES(?,?,?,1) ON CONFLICT(tk, d) DO UPDATE SET at=excluded.at, n=n+1", (tk, d, now))
                hit = next((x for x in got if abs((date.fromisoformat(x["d"]) - date.fromisoformat(d)).days) <= 5), None)
                for x in got:
                    if x["d"] > today.isoformat():
                        continue
                    mine = x is hit and c and not f.get("monthly") and c["kind"] != "y"
                    con.execute("DELETE FROM rep WHERE m='kr' AND tk=? AND abs(julianday(d)-julianday(?))<=5 AND d<>?", (tk, x["d"], x["d"]))
                    put(con, {"m": "kr", "tk": tk, "name": f["name"], **x, "url": f["url"] if x is hit else "", "src": "FnGuide·DART" if x is hit else "FnGuide",
                              "rev_a": c["rev_a"] if mine else None, "rev_y": c["rev_y"] if mine else None, "turn": c["turn"] if mine else ""})
                    n, full = n + 1, full + ((x["op_e"] if x["op_e"] is not None else x["ni_e"]) is not None)
                if hit:
                    continue
        if c and not f.get("monthly"):
            put(con, {"m": "kr", "tk": tk, "d": d, "name": f["name"], "per": "연간" if c["kind"] == "y" else "", "url": f["url"], "src": "DART",
                      **{k: c.get(k) for k in ("op_a", "op_y", "ni_a", "rev_a", "rev_y", "turn")}})
            n += 1
    con.commit()
    return n, full, late


# ── 한국·미국 예정일 ───────────────────────────────────────────────────
def _kr_soon() -> list[dict]:
    """메인 화면이 6시간마다 받는 국내 예정일(저장분만 — 여기서 450종목을 다시 묻지 않는다)."""
    from bot.market_overview import _CACHE_DIR, _intl_earn_prior
    return _intl_earn_prior(_CACHE_DIR / "finnhub", "kr", None)


def sync_due(con, today: date, *, month=None, kr=_kr_soon) -> tuple[int, int]:
    """앞으로 발표할 날(종목 화면 '일정'·홈 '곧 발표' 가 읽는다). (미국, 한국) 수. 못 받은 시장은 지난번 것을 둔다."""
    if month is None:
        from bot.earnings_calendar import us_month as month
    nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    est = lambda e: (num(e.get("eps_estimate")), num(e.get("revenue_estimate")) or None)      # noqa: E731
    us = [(str(e.get("symbol") or "").upper(), str(e.get("date") or ""), e.get("name") or "", *est(e)) for y, m in ((today.year, today.month), (nxt.year, nxt.month))
          for e in month(y, m)[0] if num(e.get("eps_actual")) is None and num(e.get("revenue_actual")) is None]
    ko = [(re.sub(r"\.K[SQ]$", "", str(e.get("symbol") or "").upper()), str(e.get("date") or ""), e.get("name") or "", *est(e)) for e in kr() or []]
    n = []
    for m, xs in (("us", us), ("kr", ko)):
        xs = sorted({x for x in xs if x[0] and x[1] >= today.isoformat()}, key=lambda x: x[1])
        n.append(len(xs))
        if xs:
            con.execute("DELETE FROM due WHERE m=?", (m,))
            con.executemany("INSERT OR IGNORE INTO due(m, tk, d, name, eps_e, rev_e) VALUES(?,?,?,?,?,?)", [(m, *x) for x in xs])
    con.commit()
    return n[0], n[1]


# ── 일본·홍콩·대만·중국 ───────────────────────────────────────────────
def asia_names() -> dict[str, str]:
    """일본·대만·중국·홍콩·유럽 회사의 한글 이름 — 우리 산업·AI·휴머노이드 목록과 유럽 목록에서."""
    from bot.ai_layers import LAYERS
    from bot.eu_universe import names as eu_names
    from bot.humanoid_catalog import COS
    from bot.industry_catalog import industries
    return {co.tk: co.name for cos in (COS, *(y.topic.cos for y in (*LAYERS, *industries()))) for co in cos if co.tk.rpartition(".")[2] in ("T", "TW", "TWO", "SS", "SZ", "HK")} | eu_names()


def asia_label(rs: list[dict]) -> None:
    """이름 칸이 종목코드 그대로인 아시아 행에 이름을 붙인다 — 우리 목록의 한글, 다른 보드가 저장해 둔 한글, 영문 순. 외부 호출 없음."""
    left = [r for r in rs if r["m"] in ASIA.values() and (not r["name"] or r["name"] == r["tk"])]
    if not left:
        return
    try:
        from bot.chart_translate import translate_names_kr
        from bot.finviz_client import _fetch_display_names
        own, tks = asia_names(), [r["tk"] for r in left]
        en = _fetch_display_names(tks, allow_slow=False)
        ko = translate_names_kr([(t, en.get(t) or t) for t in tks], cache_only=True) or {}
        for r in left:
            r["name"] = own.get(r["tk"]) or ko.get(r["tk"]) or en.get(r["tk"]) or r["tk"]
    except Exception as exc:                                     # noqa: BLE001 — 이름을 못 붙여도 결과는 보인다
        log.warning("earn_results: 아시아 이름을 못 붙임 — %s", exc)


def sync_asia_back(con, today: date, *, universe=None, table=None, paused=None, names=None, now: float | None = None) -> tuple[int, int]:
    """이미 지나간 발표 채우기 — 달력은 앞으로의 날만 줘서 처음 켠 때 비어 있다. 회사마다 한 달에 한 번 실적표를 본다. (담은 수, 아직 안 본 회사)."""
    now, table = now or time.time(), table or _asia_table
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if universe is None:
        from bot.market_overview import _intl_earnings_universe as uni
        universe = {t: m for mk, m in ASIA.items() for t, _n in uni(mk)}
        from bot.eu_universe import is_eu
        universe |= {t: "eu" if is_eu(t) else {"T": "jp", "HK": "hk", "TW": "tw", "TWO": "tw"}.get(t.rpartition(".")[2], "cn") for t in asia_names()}
    seen = {r["tk"]: r["at"] for r in con.execute("SELECT tk, at FROM asked WHERE d='back'")}
    todo, n = [t for t in universe if now - seen.get(t, 0) > 30 * 86400], 0
    lo, got = (today - timedelta(days=BACK)).isoformat(), []
    for t in [] if paused() else todo[:ASIA_MAX]:
        try:
            xs = table(t)
        except Exception as exc:                                 # noqa: BLE001 — 한 종목이 나머지를 막지 않게
            log.info("earn_results: %s 야후 실적표 실패(%s)", t, type(exc).__name__)
            continue
        con.execute("INSERT OR REPLACE INTO asked VALUES(?,?,?,?)", (t, "back", now, len(xs)))
        for x in xs:
            if x["a"] is not None and lo <= x["d"] <= today.isoformat():
                put(con, {"m": universe[t], "tk": t, "d": x["d"], "name": "", "hour": "", "per": "", "eps_e": x["e"], "eps_a": x["a"], "src": "야후"})
                got.append(t)
                n += 1
    con.commit()
    if got:
        if names is None:
            from bot.finviz_client import _fetch_display_names as names
        names(sorted(set(got)))                                  # 영문 이름을 저장해 둔다(화면은 저장분만 읽는다)
    return n, max(0, len(todo) - ASIA_MAX)


def _asia_table(tk: str) -> list[dict]:
    import yfinance as yf
    ed = yf.Ticker(tk).earnings_dates
    return [] if ed is None or ed.empty else [{"d": i.strftime("%Y-%m-%d"), "e": num(r.get("EPS Estimate")), "a": num(r.get("Reported EPS"))} for i, r in ed.iterrows()]


def sync_asia(con, today: date, *, cal=None, table=_asia_table, paused=None) -> tuple[int, int]:
    """예정일이 지난 종목의 예상·실제. (담은 수, 기다리는 수)."""
    if cal is None:
        from bot.market_overview import fetch_earnings_calendar_intl
        cal = lambda mk: fetch_earnings_calendar_intl(mk, cache_only=True)  # noqa: E731
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    for mk, m in ASIA.items():
        for e in cal(mk) or []:
            if e.get("symbol") and e.get("date"):         # 예정일이 바뀌면 옛 예정을 지운다
                con.execute("DELETE FROM due WHERE m=? AND tk=? AND d>=? AND d<>?", (m, e["symbol"], today.isoformat(), e["date"]))
                con.execute("INSERT INTO due(m, tk, d, name) VALUES(?,?,?,?) ON CONFLICT DO UPDATE SET name=excluded.name", (m, e["symbol"], e["date"], e.get("name") or ""))
    n = 0
    todo = con.execute("SELECT * FROM due WHERE m NOT IN ('us','kr') AND d<? AND d>=? AND n<12 ORDER BY n, d DESC", (today.isoformat(), (today - timedelta(days=21)).isoformat())).fetchall()
    for r in [] if paused() else todo[:ASIA_MAX]:
        try:
            xs = table(r["tk"])
        except Exception as exc:                                 # noqa: BLE001 — 한 종목이 나머지를 막지 않게
            log.info("earn_results: %s 야후 실적표 실패(%s)", r["tk"], type(exc).__name__)
            xs = []
        hit = next((x for x in xs if x["a"] is not None and x["d"] <= today.isoformat() and abs((date.fromisoformat(x["d"]) - date.fromisoformat(r["d"])).days) <= 6), None)
        if hit:
            put(con, {"m": r["m"], "tk": r["tk"], "d": hit["d"], "name": r["name"], "hour": "", "per": "", "eps_e": hit["e"], "eps_a": hit["a"], "src": "야후"})
            con.execute("DELETE FROM due WHERE m=? AND tk=? AND d=?", (r["m"], r["tk"], r["d"]))
            n += 1
        else:
            con.execute("UPDATE due SET n=n+1 WHERE m=? AND tk=? AND d=?", (r["m"], r["tk"], r["d"]))
    con.execute("DELETE FROM due WHERE d<?", ((today - timedelta(days=30)).isoformat(),))
    con.commit()
    return n, len(todo) - n


# ── 종가 ─────────────────────────────────────────────────────────────
def span(hour: str) -> tuple[int, int]:
    """(시작, 끝) — 발표일 0 기준 거래일. 장전 (-1, 0) · 장후 (0, 1) · 모름 (-1, 1)."""
    return {"bmo": (-1, 0), "amc": (0, 1)}.get(hour or "", (-1, 1))


def pick(bars: dict, d: str, hour: str, last: str) -> dict | None:
    """그 창의 두 종가. `last` = 종가가 확정된 마지막 날(그 뒤의 봉은 쓰지 않는다). 봉이 비어 멀리 건너뛰면 None."""
    ds = sorted(k for k in bars if k <= last)
    before, on, after = [x for x in ds if x < d], d if d in ds else "", [x for x in ds if x > d]
    a, b = span(hour)
    lo = before[-1] if a < 0 and before else on if a == 0 else ""
    hi = on if b == 0 else after[0] if after else ""
    if not on and hour in ("bmo", "amc"):                       # 휴일에 낸 발표 — 앞뒤 거래일로 잰다
        lo, hi = before[-1] if before else "", after[0] if after else ""
    if not lo or not hi or (date.fromisoformat(hi) - date.fromisoformat(lo)).days > 12:
        return None
    return {"p0": bars[lo], "p1": bars[hi], "d0": lo, "d1": hi}


def _kr_bars(days: set[str], today: date, table=None) -> dict[str, dict]:
    """{날짜: {코드: 종가}} — KRX 하루치 표. 못 받은 날은 빠진다."""
    if table is None:
        from bot import alpha_events, alpha_krx
        bud = alpha_krx.Budget(40)
        table = lambda d: alpha_krx.day_table(alpha_events.root(), d, "ohlcv", bud)  # noqa: E731
    out = {}
    for d in sorted(days, reverse=True):
        if d < today.isoformat() and (t := table(date.fromisoformat(d))):
            out[d] = {k: (v[1] if isinstance(v, (list, tuple)) else v) for k, v in t.items()}
    return out


def _sessions(d: str) -> list[str]:
    """발표일 앞뒤 거래일 [전, (그날), 후] — 거래소 달력. 달력이 모르면 평일로."""
    from bot.market_calendar import sessions_between
    x = date.fromisoformat(d)
    lo, hi = x - timedelta(days=12), x + timedelta(days=12)
    try:
        ds = [str(s)[:10] for s in sessions_between("KR", lo.isoformat(), hi.isoformat()) or []]
    except Exception:                                            # noqa: BLE001
        ds = []
    ds = ds or [(lo + timedelta(days=i)).isoformat() for i in range(25) if (lo + timedelta(days=i)).weekday() < 5]
    return [s for s in ds if s < d][-1:] + [s for s in ds if s == d] + [s for s in ds if s > d][:1]


def mine() -> set[str]:
    """관심·보유 종목(국내는 6자리 코드). 읽지 못하면 빈 집합."""
    out = set()
    try:
        from bot.market_favorites import get_favorites
        out |= {str(f.get("ticker") or "").upper() for f in get_favorites()}
    except Exception as exc:                                     # noqa: BLE001
        log.warning("earn_results: 관심종목을 못 읽음 — %s", exc)
    try:
        from bot import portfolio
        out |= {str(h.get("ticker") or "").upper() for h in (portfolio.load() or {}).get("holdings") or [] if h.get("matched")}
    except Exception as exc:                                     # noqa: BLE001
        log.warning("earn_results: 보유 종목을 못 읽음 — %s", exc)
    out = {re.sub(r"\.K[SQ]$", "", x) for x in out if x}
    return out | {x.replace("-", ".") for x in out}               # 야후 BRK-B 와 Finnhub BRK.B


def confirmed(m: str, now: datetime) -> str:
    """그 시장에서 종가가 확정된 마지막 날."""
    if m == "us":
        from bot.earnings_weekly import _confirmed, _et_now
        et = _et_now() if now is None else now.astimezone(_et_now().tzinfo)
        d = et.date()
        return d.isoformat() if _confirmed(d.isoformat(), et) else (d - timedelta(days=1)).isoformat()
    return (now.astimezone(KST).date() - timedelta(days=1)).isoformat()


def sync_px(con, now: datetime, *, table=None, download=None, own=None, sleep=time.sleep, paused=None) -> tuple[int, int, str]:
    """아직 반응을 못 잰 발표의 종가. (채운 수, 남은 수, 사유)."""
    today = now.astimezone(KST).date()
    own = mine() if own is None else own
    rows = [r for r in con.execute("SELECT * FROM rep WHERE p1 IS NULL AND d>=? AND tries<? ORDER BY d DESC", ((today - timedelta(days=BACK)).isoformat(), PX_TRIES))
            if r["m"] != "us" or (r["rev_e"] or 0) >= BIG or r["tk"] in own]
    done, why = 0, ""

    def put_px(r, p):
        nonlocal done
        con.execute("UPDATE rep SET p0=?, p1=?, d0=?, d1=? WHERE m=? AND tk=? AND d=?", (p["p0"], p["p1"], p["d0"], p["d1"], r["m"], r["tk"], r["d"]))
        done += 1

    kr, last = [r for r in rows if r["m"] == "kr"], confirmed("kr", now)
    need = {r["d"]: _sessions(r["d"]) for r in kr}
    ripe = [r for r in kr if need[r["d"]] and need[r["d"]][-1] <= last and need[r["d"]][-1] > r["d"]]
    days = _kr_bars({x for r in ripe for x in need[r["d"]]}, today, table)
    lost = {x for r in ripe for x in need[r["d"]]} - set(days)
    for r in ripe:
        ds = need[r["d"]]
        if set(ds) & lost:
            continue                                             # 그날 표를 못 받은 것 — 종목 탓이 아니므로 횟수를 세지 않는다
        p = pick({x: days[x][r["tk"]] for x in ds if r["tk"] in days[x]}, r["d"], "", last)
        if p and p["d0"] == ds[0] and p["d1"] == ds[-1]:
            put_px(r, p)
        else:
            con.execute("UPDATE rep SET tries=tries+1 WHERE m='kr' AND tk=? AND d=?", (r["tk"], r["d"]))
    if lost:
        why = f"KRX 하루치 표 {len(lost)}일을 못 받음"
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if paused():
        return done, len(rows) - done, (why + " · " if why else "") + "야후 일시정지"
    if download is None:
        from bot.holdings_news import _yf_daily as download
    lasts = {m: confirmed(m, now) for m in ("us", *ASIA.values())}

    def ready(r):
        n = date.fromisoformat(r["d"]) + timedelta(days=0 if r["hour"] == "bmo" else 1)
        while n.weekday() >= 5:
            n += timedelta(days=1)
        return n.isoformat() <= lasts[r["m"]]

    rest = [r for r in rows if r["m"] != "kr" and ready(r)]
    by: dict[str, list] = {}
    for r in sorted(rest, key=lambda r: (r["tk"] not in own, r["tries"], -(r["rev_e"] or 0))):
        by.setdefault(r["tk"].replace(".", "-") if r["m"] == "us" else r["tk"], []).append(r)
    syms = list(by)[:PX_MAX]
    for i in range(0, len(syms), PX_PACK):
        pack = syms[i:i + PX_PACK]
        lo = date.fromisoformat(min(r["d"] for s in pack for r in by[s])) - timedelta(days=12)
        if i:
            sleep(3)
        got, w = download(pack, lo.isoformat(), (today + timedelta(days=1)).isoformat())
        if not got:                                              # 묶음 전체가 비면 원천이 막힌 것
            why = (why + " · " if why else "") + (w or "야후 일봉이 비어 있음")
            break
        for s in pack:
            for r in by[s]:
                if p := pick(got.get(s) or {}, r["d"], r["hour"], lasts[r["m"]]):
                    put_px(r, p)
                else:
                    con.execute("UPDATE rep SET tries=tries+1 WHERE m=? AND tk=? AND d=?", (r["m"], r["tk"], r["d"]))
    con.commit()
    left = con.execute("SELECT COUNT(*) FROM rep WHERE p1 IS NULL AND d>=? AND tries<? AND (m<>'us' OR rev_e>=?)", ((today - timedelta(days=BACK)).isoformat(), PX_TRIES, BIG)).fetchone()[0]
    return done, left, why


# ── 화면 자료 ─────────────────────────────────────────────────────────
def rows(con, since: str) -> list[dict]:
    out = []
    for r in con.execute("SELECT * FROM rep WHERE d>=? ORDER BY d DESC, coalesce(rev_e, 0) DESC, tk", (since,)):
        v, g = judge(r)
        out.append({**{k: r[k] for k in r.keys() if k != "tries"}, "v": v, "g": g, "x": react(r)})
    asia_label(out)
    return out


def tally(con, m: str, ym: str) -> dict[str, dict[str, int]]:
    """{날짜: {'n': 발표 수, '상회': …, '하회': …, '부합': …}} — 달력이 쓴다."""
    out: dict = {}
    for r in con.execute("SELECT * FROM rep WHERE m=? AND d LIKE ?", (m, ym + "%")):
        t = out.setdefault(r["d"], {"n": 0, "상회": 0, "하회": 0, "부합": 0})
        t["n"] += 1
        if v := judge(r)[0]:
            t[v] += 1
    return out


def month_tally(m: str, ym: str) -> dict:
    """달력용 — 저장분이 없거나 못 읽으면 빈 dict(곁들이가 달력을 막지 않게). 파일을 만들지 않는다."""
    try:
        with closing(sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True, timeout=5)) as con:
            con.row_factory = sqlite3.Row
            return tally(con, m, ym)
    except sqlite3.Error:
        return {}


def names_kr(con) -> dict[str, str]:
    return {r["tk"]: r["name"] for r in con.execute("SELECT DISTINCT tk, name FROM rep WHERE m='kr' AND name<>''")}


def card(tk: str, d: str = "", *, fin=None) -> dict:
    """발표 카드 한 장 — 그 발표, 지난 발표들의 반응, 최근 분기 흐름."""
    from bot.eu_universe import is_eu
    from bot.market import detect_market
    tk = tk.upper()
    m = "eu" if is_eu(tk) else {"US": "us", "KR": "kr", **ASIA}.get(detect_market(tk) if "." in tk else "KR" if re.fullmatch(r"\d[0-9A-Z]{5}", tk) else "US", "")
    code = re.sub(r"\.K[SQ]$", "", tk) if m == "kr" else tk
    hist: list = []
    if db_path().exists():
        with closing(connect()) as con:
            keys = (code, code.replace("-", ".")) if m == "us" else (code, code)
            for r in con.execute("SELECT * FROM rep WHERE m=? AND tk IN (?,?) ORDER BY d DESC LIMIT 8", (m, *keys)):
                v, g = judge(r)
                hist.append({**{k: r[k] for k in r.keys() if k != "tries"}, "v": v, "g": g, "x": react(r)})
    asia_label(hist)
    top = next((h for h in hist if h["d"] == d), hist[0] if hist else None)
    out = {"ok": True, "m": m, "tk": tk, "r": top, "hist": [h for h in hist if h is not top], "q": [], "cur": "", "why": ""}
    full = tk
    if m == "kr" and "." not in tk:
        from bot.kr_resolver import stock_code_to_ticker
        full = stock_code_to_ticker(tk) or tk + ".KS"
    out["full"] = full
    try:
        if fin is None:
            from bot.longfin import get as fin
        t = fin(full)
        qs = t["q"][-9:]
        for i, x in enumerate(qs):
            old = next((y for y in qs[:i] if 350 <= (date.fromisoformat(x["end"]) - date.fromisoformat(y["end"])).days <= 380), None)
            yoy = {k: (x["v"][k] / old["v"][k] - 1) * 100 if old and x["v"].get(k) is not None and (old["v"].get(k) or 0) > 0 else None for k in ("rev", "op", "ni")}
            out["q"].append({"p": x["p"], "end": x["end"], **{k: x["v"].get(k) for k in ("rev", "op", "ni", "eps")}, "y": yoy})
        out["q"], out["cur"], out["fsrc"] = out["q"][-5:], t.get("cur") or "", t.get("src") or ""
    except LookupError as exc:
        out["why"] = str(exc).strip("'")
    return out


# ── 실행 ─────────────────────────────────────────────────────────────
def sync(now: datetime | None = None, out=print) -> int:
    from bot.earnings_calendar import _US_REASON
    from bot.feed_health import mark
    now = now or datetime.now(KST)
    today, notes, bad = now.astimezone(KST).date(), {}, 0
    with closing(connect()) as con:
        for name, f in (("us", lambda: sync_us(con, today)), ("due", lambda: sync_due(con, today)), ("kr", lambda: sync_kr(con, today)), ("asia", lambda: sync_asia(con, today)), ("back", lambda: sync_asia_back(con, today)), ("px", lambda: sync_px(con, now))):
            try:
                got = f()
            except Exception as exc:                             # noqa: BLE001 — 한 시장의 고장이 나머지를 막지 않게
                log.exception("earn_results: %s 실패", name)
                con.rollback()
                notes[name], bad = f"처리 중 오류({type(exc).__name__})", bad + 1
                continue
            if name == "us":
                out(f"🇺🇸 미국 {got[0]:,}건(예상이 없어 뺀 것 {got[1]:,}건){' — ' + _US_REASON[got[2]] if got[2] else ''}")
                notes["us"], notes["us_none"] = _US_REASON[got[2]] if got[2] else "", got[1]
                bad += bool(got[2])
            elif name == "due":
                out(f"📅 앞으로 발표 미국 {got[0]:,}건 · 한국 {got[1]:,}건")
                notes["due"] = " · ".join(f"{t} 예정일을 못 받아 지난번 것을 씁니다" for t, k in zip(("미국", "한국"), got, strict=True) if not k)
            elif name == "kr":
                out(f"🇰🇷 한국 새로 {got[0]:,}건(예상까지 {got[1]:,}건) · 다음 실행으로 {got[2]:,}건")
                notes["kr"] = f"공시 {got[2]:,}건은 다음 실행에서 받습니다" if got[2] else ""
            elif name == "asia":
                out(f"🌏 아시아 {got[0]}건 · 결과를 기다리는 것 {got[1]}건")
            elif name == "back":
                out(f"🌏 아시아 지난 발표 {got[0]}건 채움 · 아직 안 본 회사 {got[1]}곳")
                notes["asia"] = f"지난 발표를 처음 모으는 중입니다 — 아직 안 본 회사 {got[1]}곳" if got[1] else ""
            else:
                out(f"📈 주가 반응 {got[0]:,}건 채움 · 남은 것 {got[1]:,}건{' — ' + got[2] if got[2] else ''}")
                notes["px"] = got[2]
        con.execute("DELETE FROM rep WHERE d<?", ((today - timedelta(days=KEEP)).isoformat(),))
        con.execute("DELETE FROM asked WHERE d<?", ((today - timedelta(days=BACK + 30)).isoformat(),))
        con.execute("INSERT OR REPLACE INTO kv VALUES('notes', ?)", (json.dumps(notes, ensure_ascii=False),))
        con.execute("INSERT OR REPLACE INTO kv VALUES('at', ?)", (now.isoformat(timespec="seconds"),))
        con.commit()
    if bad < 3:
        mark("earn_results")
    return int(bad >= 3)


def meta(con, k: str) -> str:
    r = con.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


def check(out=print) -> int:
    out(f"# earn_results --check · {sys.executable} · 원천을 부르지 않습니다")
    if not db_path().exists():
        out("❓ 아직 받은 자료가 없습니다 — cd ~/stock && .venv/bin/python -m bot.earn_results --sync")
        return 2
    since = (datetime.now(KST).date() - timedelta(days=BACK)).isoformat()
    with closing(connect()) as con:
        xs = rows(con, since)
        out(f"마지막 실행 {meta(con, 'at')[:16] or '없음'} · 최근 {BACK}일 {len(xs):,}건")
        for m, nm in (("kr", "🇰🇷 한국"), ("us", "🇺🇸 미국"), ("jp", "🇯🇵 일본"), ("hk", "🇭🇰 홍콩"), ("tw", "🇹🇼 대만"), ("cn", "🇨🇳 중국"), ("eu", "🇪🇺 유럽")):
            r = [x for x in xs if x["m"] == m]
            if r:
                out(f"  {nm} {len(r):,}건 · 예상 있음 {sum(bool(x['v']) for x in r):,} · 상회 {sum(x['v'] == '상회' for x in r):,} · 하회 {sum(x['v'] == '하회' for x in r):,}"
                    f" · 주가 반응 {sum(x['x'] is not None for x in r):,} · 가장 최근 {r[0]['d']}")
                for x in [x for x in r if x["v"] and x["x"] is not None][:3]:
                    a, e = ("op_a", "op_e") if m == "kr" and x["op_e"] is not None else ("ni_a", "ni_e") if m == "kr" else ("eps_a", "eps_e") if x["eps_e"] is not None else ("rev_a", "rev_e")
                    out(f"     {x['d']} {x['name'] or x['tk']}({x['tk']}) 실제 {x[a]:,} · 예상 {x[e]:,} → {x['v']}{'' if x['g'] is None else format(x['g'], '+.1f') + '%'} · {x['d0'][5:]} {x['p0']:,} → {x['d1'][5:]} {x['p1']:,} ({x['x']:+.1f}%)")
        for k, v in json.loads(meta(con, "notes") or "{}").items():
            if isinstance(v, str) and v:
                out(f"  ⚠️ {k}: {v}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="실적 발표 결과")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if a.sync:
        from bot.earn_results_page import regenerate
        rc = sync()
        regenerate()
        return rc
    return check()


if __name__ == "__main__":
    sys.exit(main())
