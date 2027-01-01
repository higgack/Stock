"""🎂 AI 5단 — 다섯 층(`bot.ai_layers`)을 같은 규칙(`bot.chain_map`)으로 돌리고, 층끼리 견준다.

매주 월요일 07:30 한 번(`deploy/humanoid.timer`, 휴머노이드 다음 차례). AI 는 층마다 한 번, Claude 구독 한도로 한다.
한도가 차서 못 한 층은 같은 날 13:30 실행이 이어서 하고, 그때도 막히면 Gemini 가 대신한다 — 이미 끝난 층은 다시 부르지 않는다.

  cd ~/stock && .venv/bin/python -m bot.ai_stack --check
"""
from __future__ import annotations

import argparse
import html
import json
import logging
import sqlite3
import statistics
import time
from datetime import datetime, timedelta

from bot.ai_layers import BY_NO, CAPEX, CAPEX_ABROAD, CAPEX_US, LAYERS
from bot.chain_map import GAP, KST, RANK, STAGES, Chain, _meta, digest_all          # noqa: F401 — STAGES 는 화면이 쓴다
from bot.period import mostly

log = logging.getLogger("bot.ai_stack")
CHAINS: dict[int, Chain] = {y.no: Chain(y.topic) for y in LAYERS}
MIN_N = 5                                # 이보다 적으면 가운데값을 말하지 않는다


# ── 빅테크 설비투자 ───────────────────────────────────────────────────
def capex_of(tk: str) -> list[list]:
    """[분기 끝, 설비투자(달러)] 최근 것까지. SEC 현금흐름표(누적은 빼서 분기로 — `longfin`)."""
    from bot.longfin import get
    s = [[x["end"], x["v"]["capex"]] for x in get(tk)["q"] if x["v"].get("capex")]
    if not s:
        raise LookupError("설비투자 없음")
    return s


TV_COLS = ("capital_expenditures_fq", "capital_expenditures_yoy_growth_fq", "fiscal_period_end_fq", "capital_expenditures_fy", "capital_expenditures_yoy_growth_fy", "fiscal_period_end_fy")


def scan_tv(post=None) -> dict[str, dict]:
    """{종목: {"q": [끝난 달, 달러, 전년비], "a": 한 해 것}} — 트레이딩뷰에 한 번 물어 세계 회사를 다 받는다. 2026년 3분기 마이크로소프트·아마존·알파벳·오라클이 SEC 값과 같았다.

    원천은 나간 돈을 음수로 준다. 0 은 '분기를 공개하지 않음' 이라 비운다(킹소프트클라우드 실측)."""
    from bot.tv_scanner import _HEADERS, _TIMEOUT
    if post is None:
        import requests
        post = requests.post
    sym = {s: t for _g, xs in (*CAPEX_US, *CAPEX_ABROAD) for t, _n, s in xs}
    r = post("https://scanner.tradingview.com/global/scan", headers=_HEADERS, timeout=_TIMEOUT, json={"symbols": {"tickers": list(sym)}, "columns": list(TV_COLS)})
    r.raise_for_status()
    out = {}
    for x in r.json().get("data") or []:
        d, one = x.get("d") or [], {}
        for k, i in (("q", 0), ("a", 3)):
            v, y, e = (d + [None] * 6)[i:i + 3]
            if v and v < 0 and e:
                one[k] = [datetime.fromtimestamp(e, KST).strftime("%Y-%m"), -v, y]
        if one and x.get("s") in sym:
            out[sym[x["s"]]] = one
    if len(out) < len(sym) / 2:
        raise LookupError(f"{len(sym)}곳 가운데 {len(out)}곳만 왔습니다")
    return out


def pull_tv(con: sqlite3.Connection, *, now: datetime, scan=scan_tv) -> int:
    """같은 날 두 번째 실행(13:30)은 첫 실행이 못 받았을 때만 묻는다. 못 받은 회사는 앞의 값을 그대로 둔다."""
    con.execute("CREATE TABLE IF NOT EXISTS capex_tv(tk TEXT PRIMARY KEY, js TEXT, at TEXT)")
    last = con.execute("SELECT max(at) FROM capex_tv").fetchone()[0]
    if last and last > (now - GAP * .8).isoformat():
        return 0
    got = scan()
    with con:
        con.executemany("INSERT OR REPLACE INTO capex_tv VALUES(?,?,?)", [(t, json.dumps(x), now.isoformat(timespec="minutes")) for t, x in got.items()])
    return len(got)


def refresh_capex(now: datetime | None = None, scan=scan_tv, *, first: bool = False) -> int:
    """세계 설비투자를 새로 받는다 — 이 화면의 정기 수집(월요일) 때. `first` 는 한 번도 안 받았을 때만(배포 직후). 막혀도 부르는 쪽을 멈추지 않는다."""
    con = CHAINS[1].num_connect()
    try:
        if first and capex(con)["at"]:
            return 0
        return pull_tv(con, now=now or datetime.now(KST), scan=scan)
    except Exception as exc:                                     # noqa: BLE001 — 곁들이 숫자다
        log.warning("ai_stack: 세계 설비투자 못 받음 — %s: %s", type(exc).__name__, str(exc)[:120])
        return 0
    finally:
        con.close()


def pull_capex(con: sqlite3.Connection, *, now: datetime, get=capex_of) -> int:
    n = 0
    for tk, _n in CAPEX:
        r = con.execute("SELECT at FROM capex WHERE tk=?", (tk,)).fetchone()
        if r and r[0] > (now - GAP).isoformat():
            continue
        try:
            js = json.dumps(get(tk))
        except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않게
            log.info("ai_stack: %s 설비투자 못 받음 — %s", tk, exc)
            continue
        with con:
            con.execute("INSERT OR REPLACE INTO capex VALUES(?,?,?)", (tk, js, now.isoformat(timespec="minutes")))
        n += 1
    return n


def _sum(rows: list[dict]) -> dict:
    """분기 전년비를 낼 수 있는 회사끼리의 합. 전년비가 나온 회사는 1년 전 값을 되짚을 수 있다."""
    xs = [r for r in rows if r["y"] is not None and r["k"] == "q" and r["y"] > -100]
    a, b = sum(r["v"] for r in xs), sum(r["v"] / (1 + r["y"] / 100) for r in xs)
    return {"sum": a or None, "y": (a / b - 1) * 100 if b else None, "n": len(xs)}


def _row(tk: str, name: str, sec: list, tv: dict) -> dict | None:
    """회사 한 줄 — 미국은 SEC 값, 그보다 새 분기가 트레이딩뷰에 있으면 그것. 분기가 없으면 한 해 값."""
    from datetime import date
    from bot.consumer_growth import pct
    q, a = tv.get("q"), tv.get("a")
    if sec and (not q or sec[-1][0][:7] >= q[0]):
        e, v = sec[-1]
        old = next((x for d, x in sec if 350 <= (date.fromisoformat(e) - date.fromisoformat(d)).days <= 380), None)
        return {"t": tk, "n": name, "e": e[:7], "v": v, "y": pct(v, old), "k": "q"}
    if q or a:
        e, v, y = q or a
        return {"t": tk, "n": name, "e": e, "v": v, "y": y, "k": "q" if q else "a"} | ({"ay": a[2], "ae": a[0]} if q and y is None and a and a[2] is not None else {})
    return None


def capex(con: sqlite3.Connection) -> dict:
    """회사별 최근 분기와 전년비, 그리고 전년비를 낼 수 있는 회사끼리의 합 — 미국은 묶음별, 그 밖은 지역별."""
    have = dict(con.execute("SELECT tk, js FROM capex"))
    con.execute("CREATE TABLE IF NOT EXISTS capex_tv(tk TEXT PRIMARY KEY, js TEXT, at TEXT)")
    tv = dict(con.execute("SELECT tk, js FROM capex_tv"))

    def groups(gs) -> list[dict]:
        out = []
        for g, xs in gs:
            us = gs is CAPEX_US
            rs = [(n, _row(t, n, json.loads(have.get(t) or "[]") if us else [], json.loads(tv.get(t) or "{}"))) for t, n, _s in xs]
            rows = sorted((r for _n, r in rs if r), key=lambda r: -r["v"] * (1 if r["k"] == "q" else .25))      # 한 해 값은 분기 크기로 고쳐 줄 세운다
            out.append({"g": g, "rows": rows, "miss": [n for n, r in rs if not r]} | _sum(rows))
        return out
    us = groups(CAPEX_US)
    rows = [r for g in us for r in g["rows"]]
    return {"rows": rows, **_sum(rows), "us": us, "abroad": groups(CAPEX_ABROAD), "at": con.execute("SELECT max(at) FROM capex_tv").fetchone()[0] or ""}


# ── 층 비교 ──────────────────────────────────────────────────────────
def pulse(cos: list[dict], mk: str = "") -> dict:
    """그 층 회사들의 매출 전년비 가운데값과 +20% 넘는 비중. 5곳이 안 되면 비운다."""
    cs = [c["num"] for c in cos if c["num"] and c["num"][3] is not None and (not mk or c["m"] == mk) and not str(c["num"][0]).endswith("Y")]      # 한 해 매출만 있는 회사는 뺀다
    ys = [x[3] for x in cs]
    return {"n": len(ys), "when": mostly([x[0] for x in cs]), "med": round(statistics.median(ys), 1) if len(ys) >= MIN_N else None, "hot": round(sum(y >= 20 for y in ys) / len(ys) * 100) if len(ys) >= MIN_N else None}


def flow(con: sqlite3.Connection, now: datetime, rows: list[dict], *, save: bool) -> None:
    """층별 가운데값을 날마다 하나 적어 두고, 4주 넘게 지난 기록과 견준다."""
    con.execute("CREATE TABLE IF NOT EXISTS flow(day TEXT, no INTEGER, med REAL, n INTEGER, PRIMARY KEY(day, no))")
    day = now.strftime("%Y-%m-%d")
    for r in rows:
        p = r["all"]
        if save and p["med"] is not None:
            with con:
                con.execute("INSERT OR REPLACE INTO flow VALUES(?,?,?,?)", (day, r["no"], p["med"], p["n"]))
        o = con.execute("SELECT day, med, n FROM flow WHERE no=? AND day<=? ORDER BY day DESC LIMIT 1", (r["no"], (now - timedelta(days=28)).strftime("%Y-%m-%d"))).fetchone()
        # 받은 회사 수가 크게 다르면 견주지 않는다 — 모집단이 바뀐 것을 흐름으로 읽게 된다
        r["was"] = [o[0], o[1]] if o and p["med"] is not None and abs(o[2] - p["n"]) <= max(3, p["n"] * .15) else None


def overview(now: datetime | None = None, *, save: bool = False) -> tuple[dict, dict[int, dict]]:
    now = now or datetime.now(KST)
    pay = {no: c.payload(now) for no, c in CHAINS.items()}
    rows = []
    for y in LAYERS:
        d = pay[y.no]
        news = sorted(((x, c) for c in d["cos"] for x in c["c"] if x["s"] in ("sales", "order", "test", "end", "cut")), key=lambda t: (t[0]["ym"], RANK[t[0]["s"]]), reverse=True)
        news = [t for t in news if t[1]["m"] in ("KR", "US")][:4]
        rows.append({"no": y.no, "name": y.topic.title.split("· ", 1)[1], "emoji": y.topic.emoji, "lead": y.lead, "cos": len(d["cos"]), "ev": sum(c["s"] in ("sales", "order") for c in d["cos"]),
                     "all": pulse(d["cos"]), "kr": pulse(d["cos"], "KR"), "us": pulse(d["cos"], "US"), "scan": d["scan"], "new": len(d["new"]),
                     "news": [{"t": c["t"], "n": c["n"], "s": x["s"], "ym": x["ym"], "x": x["x"], "u": x["u"]} for x, c in news]})
    con = CHAINS[1].num_connect()
    try:
        flow(con, now, rows, save=save)
        cx = capex(con)
    finally:
        con.close()
    return {"rows": rows, "capex": cx, "at": max((p["at"] for p in pay.values()), default="")}, pay


def dart_seen(c: Chain) -> str:
    con = c.connect()
    try:
        return _meta(con, "dart_at")
    finally:
        con.close()


# ── 실행 ─────────────────────────────────────────────────────────────
def sync(*, out=print, now: datetime | None = None, redraw=lambda: None, ask=None, get=None, num=None, items=None, cap=capex_of) -> None:
    now, t0 = now or datetime.now(KST), time.time()
    if items is None:                                            # 공시 보관함은 한 번만 읽어 다섯 층이 나눠 쓴다
        from bot.dart_feed import load_all_archives
        first = any(not dart_seen(c) for c in CHAINS.values())
        try:
            items = [x for v in load_all_archives(400 if first else 30).values() for x in v]
        except Exception:                                        # noqa: BLE001 — 공시를 못 읽어도 나머지는 한다
            log.exception("ai_stack: 공시 보관함을 못 읽었습니다")
    kw = {k: v for k, v in (("ask", ask), ("get", get), ("num", num), ("items", items)) if v is not None}
    for no, c in CHAINS.items():
        try:
            c.sync(out=lambda s, no=no: out(f"{no}층 — {s}"), now=now, **kw)
        except Exception:                                        # noqa: BLE001 — 한 층의 오류가 다른 층을 막지 않게
            log.exception("ai_stack: %d층 실패", no)
            out(f"{no}층 — 실패(로그 참고)")
        redraw()
    con = CHAINS[1].num_connect()
    try:
        out(f"설비투자 {pull_capex(con, now=now, get=cap)}곳 · 전체 {time.time() - t0:.0f}초")
    finally:
        con.close()
    if cap is capex_of:
        out(f"세계 설비투자 {refresh_capex(now)}곳")


def digest(done: str) -> tuple[str, str]:
    """다섯 층의 새 근거를 한 번에. (글, 층별로 어디까지 알렸나)."""
    return digest_all({str(no): c for no, c in CHAINS.items()}, "🎂 <b>AI 5단 — 이번 주 새 소식</b>\n\n", done)


def check(out=print) -> int:
    from bot.feed_health import note
    out(note("ai_stack"))
    bad = 0
    for y in LAYERS:
        out(f"\n━━ {y.no}층 {html.unescape(y.topic.title)}")
        bad += CHAINS[y.no].check(out=out) == 1
    con = CHAINS[1].num_connect()
    try:
        c = capex(con)
    finally:
        con.close()
    out(f"\n{'✅' if len(c['rows']) >= 5 else '❌'} 빅테크 설비투자 {len(c['rows'])}/{len(CAPEX)}곳 · 전년비 {c['n']}곳")
    far, miss = sum(len(g["rows"]) for g in c["abroad"]), [n for g in (*c["us"], *c["abroad"]) for n in g["miss"]]
    out(f"{'✅' if far >= 20 else '❌'} 미국 밖 설비투자 {far}/{sum(len(xs) for _g, xs in CAPEX_ABROAD)}곳 · 마지막으로 받은 때 {c['at'] or '없음'}" + (f" · 값이 없는 곳: {', '.join(miss)}" if miss else ""))
    return 1 if bad or len(c["rows"]) < 5 or far < 20 else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI 5단")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return check()
    from bot.ai_stack_page import regenerate
    from bot.env_keys import env_key
    env_key("DART_API_KEY")
    regenerate()
    sync(out=lambda s: print(s, flush=True), redraw=regenerate)
    from bot.feed_health import mark
    mark("ai_stack")
    try:
        from bot.data_digest import deliver
        deliver("ai", digest)
    except Exception:                                            # noqa: BLE001 — 알림이 막혀도 화면은 그린다
        log.exception("ai_stack: 알림 실패")
    from bot.lab_page import regenerate as lab
    lab()
    print(f"화면 {regenerate(save=True)}장을 다시 그렸습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
