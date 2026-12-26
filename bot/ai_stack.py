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

from bot.ai_layers import BY_NO, CAPEX, LAYERS
from bot.chain_map import GAP, KST, RANK, STAGES, Chain, _meta          # noqa: F401 — STAGES 는 화면이 쓴다

log = logging.getLogger("bot.ai_stack")
CHAINS: dict[int, Chain] = {y.no: Chain(y.topic) for y in LAYERS}
MIN_N = 5                                # 이보다 적으면 가운데값을 말하지 않는다


# ── 빅테크 설비투자 ───────────────────────────────────────────────────
def capex_of(tk: str) -> list[list]:
    """[분기 끝, 설비투자(달러)] 최근 것까지. Yahoo 현금흐름표."""
    import yfinance as yf
    df = yf.Ticker(tk).quarterly_cashflow
    if df is None or df.empty or "Capital Expenditure" not in df.index:
        raise LookupError("설비투자 없음")
    s = sorted((d.date().isoformat(), abs(float(v))) for d, v in df.loc["Capital Expenditure"].items() if v == v)
    if not s:
        raise LookupError("설비투자 없음")
    return [list(x) for x in s]


def pull_capex(con: sqlite3.Connection, *, now: datetime, get=capex_of) -> int:
    n = 0
    for tk, _name in CAPEX:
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


def capex(con: sqlite3.Connection) -> dict:
    """회사별 최근 분기와 전년비, 그리고 전년비를 낼 수 있는 회사끼리의 합."""
    from datetime import date
    from bot.consumer_growth import pct
    rows, a, b = [], 0.0, 0.0
    have = dict(con.execute("SELECT tk, js FROM capex"))
    for tk, name in CAPEX:
        s = json.loads(have.get(tk) or "[]")
        if not s:
            continue
        e, v = s[-1]
        old = next((x for d, x in s if 350 <= (date.fromisoformat(e) - date.fromisoformat(d)).days <= 380), None)
        rows.append({"t": tk, "n": name, "e": e[:7], "v": v, "y": pct(v, old)})
        if old:
            a, b = a + v, b + old
    return {"rows": rows, "sum": a or None, "y": pct(a, b) if b else None, "n": sum(r["y"] is not None for r in rows)}


# ── 층 비교 ──────────────────────────────────────────────────────────
def pulse(cos: list[dict], mk: str = "") -> dict:
    """그 층 회사들의 매출 전년비 가운데값과 +20% 넘는 비중. 5곳이 안 되면 비운다."""
    ys = [c["num"][3] for c in cos if c["num"] and c["num"][3] is not None and (not mk or c["m"] == mk)]
    return {"n": len(ys), "med": round(statistics.median(ys), 1) if len(ys) >= MIN_N else None, "hot": round(sum(y >= 20 for y in ys) / len(ys) * 100) if len(ys) >= MIN_N else None}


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


def digest(done: str) -> tuple[str, str]:
    """다섯 층의 새 근거를 한 번에. (글, 층별로 어디까지 알렸나)."""
    try:
        was = json.loads(done) if done else {}
    except ValueError:
        was = {}
    marks, out = {}, []
    for y in LAYERS:
        c = CHAINS[y.no]
        con = c.connect()
        try:
            text, marks[str(y.no)] = c.digest(con, was.get(str(y.no), ""), limit=4)
        finally:
            con.close()
        if text:
            out.append(text)
    head = "🎂 <b>AI 5단 — 이번 주 새 소식</b>\n\n"
    body = ""
    for t in out:                                                # 텔레그램 한 통(4096자)을 넘기지 않는다
        if len(head + body + t) > 3900:
            body += "<i>나머지는 화면에 있습니다.</i>"
            break
        body += t + "\n\n"
    return (head + body.rstrip() if out else ""), json.dumps(marks)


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
    return 1 if bad or len(c["rows"]) < 5 else 0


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
