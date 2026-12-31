"""종목 한 곳의 일곱 걸음(일정 → 발표 → 컨콜 → 숫자 → 비교 → 흐름 → 기록)과 홈의 '오늘 챙길 것' — TenQ 방식 개편 6단계(2026-12-26).

이미 저장된 자료만 읽는다(원천을 부르지 않는다). 한 걸음을 못 읽어도 나머지는 나온다."""
from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from bot import earn_results as er
from bot import notes
from bot import targets as tg

log = logging.getLogger("bot.ticker_flow")
_BOARD: dict[str, tuple[float, dict]] = {}
STAGE = {"sales": "매출 발생", "order": "수주·계약", "test": "시제품·협의", "plan": "개발·계획"}


def _ro(p: Path) -> sqlite3.Connection:
    if not p.exists():
        raise FileNotFoundError(p.name)
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def pct(v, n: int = 1) -> str:
    return "" if v is None else f"{v:+.{n}f}%"


def md(d: str) -> str:
    return f"{int(d[5:7])}/{int(d[8:10])}"


def boards(tk: str) -> list[dict]:
    """이 회사가 실린 업황 화면들. 화면 파일이 바뀔 때만 다시 읽는다."""
    from bot import data_qa as q
    out = []
    for name, page in q.PAGES.items():
        if name in ("한국 수출", "소비 트렌드", "에이전트 겹침"):
            continue
        f = q.root() / page
        try:
            at = f.stat().st_mtime
            if _BOARD.get(page, (0, {}))[0] != at:
                d = q.blob(page)
                if name == "메모리 사이클":
                    d = d.get("d") or {}
                    ix = {x["t"]: (d.get("verdict") or "판정 보류", f"lookup/{x['t']}") for x in d.get("firms", []) if x.get("t")}
                elif name == "대만 월매출":
                    ix = {x["t"]: ("관련 대만 회사 매출", "") for x in d.get("ln", [])}
                else:
                    ix = {c["t"]: (STAGE.get(c["s"], "후보"), f"{page}#c={c['t']}") for c in d.get("cos", [])}
                _BOARD[page] = (at, ix)
        except FileNotFoundError:
            continue
        except Exception as exc:                                 # noqa: BLE001 — 화면 하나가 나머지를 막지 않게
            log.warning("ticker_flow: %s 를 못 읽음(%s: %s)", page, type(exc).__name__, exc)
            continue
        if hit := _BOARD[page][1].get(tk):
            out.append({"n": name, "t": hit[0], "u": hit[1] if "#" in hit[1] else page})
    return out


def steps(tk: str, today: date | None = None) -> list[dict]:
    """[{k, n 이름, t 한 줄, c up|down|'', pane 탭 또는 u 주소}]"""
    from bot.calls import db_path as calls_db
    from bot.calls import is_us, label
    from bot.longfin import _path
    today = today or datetime.now(notes.KST).date()
    code = notes.code(tk)
    out = []

    def step(k, n, f, **go):
        try:
            t, c = f()
        except FileNotFoundError:
            t, c = "", ""
        except Exception as exc:                                 # noqa: BLE001
            log.warning("ticker_flow: %s %s 실패(%s: %s)", tk, n, type(exc).__name__, exc)
            t, c = "읽지 못함", ""
        out.append({"k": k, "n": n, "t": t, "c": c, **go})

    def when():
        with closing(_ro(er.db_path())) as con:
            r = con.execute("SELECT min(d) FROM due WHERE tk IN (?,?) AND d>=?", (code, code.replace("-", "."), today.isoformat())).fetchone()[0]
        n = (date.fromisoformat(r) - today).days if r else 0
        return (f"{md(r)} " + ("오늘" if not n else f"{n}일 뒤") if r else "예정일 모름"), ""

    def said():
        def no(_t):
            raise LookupError
        r = er.card(tk, fin=no)["r"]
        if not r:
            return "모아 둔 발표 없음", ""
        return f"{md(r['d'])} {r['v'] or '예상치 없음'}" + (f" · 주가 {pct(r['x'])}" if r["x"] is not None else ""), {"상회": "up", "하회": "down"}.get(r["v"], "")

    def call():
        with closing(_ro(calls_db())) as con:
            r = con.execute("SELECT c.q, c.src, b.j FROM call c LEFT JOIN brief b USING(tk, q, src) WHERE c.tk=? AND c.n>0 ORDER BY c.q DESC LIMIT 1", (tk,)).fetchone()
        if not r:
            return "열면 찾음", ""
        m = (json.loads(r["j"]) if r["j"] else {}).get("mood") or {}
        return label(r["q"], is_us(tk) and r["src"] == "av") + (f" · {m['k']}" if m.get("k") else ""), ""

    def fin():
        from bot.compare import ratios
        f = _path(tk)
        if not f.exists():
            return "열면 받음", ""
        m = ratios(json.loads(f.read_text(encoding="utf-8")), None)[0]
        t = [f"매출 {pct(m['q_rev'], 0)}"] if "q_rev" in m else []
        return " · ".join(t + ([f"영업이익률 {m['om']:.0f}%"] if "om" in m else [])) or "자료 있음", "up" if m.get("q_rev", 0) > 0 else "down" if m.get("q_rev", 0) < 0 else ""

    def goal():
        s = tg.card(tk)["s"]
        if not s.get("avg"):
            return "모아 둔 목표가 없음", ""
        s = {**s, "up": s["up"] or 0, "dn": s["dn"] or 0}          # 평균만 있는 나라는 상향·하향 수가 없다
        return (f"평균까지 {pct(s['u'], 0)}" if s["u"] is not None else f"{s['n']}곳") + (f" · 상향 {s['up']} 하향 {s['dn']}" if s["up"] or s["dn"] else ""), "up" if s["up"] > s["dn"] else "down" if s["dn"] > s["up"] else ""

    def memo():
        xs = notes.listing(tk)
        fx = sum(bool({"due", "new"} & set(x["fix"])) for x in xs)
        return (f"{len(xs)}개 · 최근 {md(xs[0]['up'])}" + (f" · 손볼 것 {fx}" if fx else "") if xs else "아직 없음"), ""
    bs: list = []

    def flow():
        bs.extend(boards(tk))
        return " · ".join(f"{b['n']} {b['t']}" for b in bs[:2]) + (f" 외 {len(bs) - 2}" if len(bs) > 2 else "") or "실린 업황 화면 없음", ""
    step("when", "일정", when, u="earnings")
    step("said", "발표", said, pane="si-earnings")
    step("call", "컨콜", call, pane="si-calls")
    step("fin", "숫자", fin, pane="si-longfin")
    step("goal", "목표가", goal, pane="si-research")
    step("cmp", "비교", lambda: ("다른 회사와 나란히", ""), u=f"compare.html#add={tk}")
    step("flow", "흐름", flow, bs=bs)
    step("note", "기록", memo, pane="si-notes")
    return out


def _my_names() -> dict[str, str]:
    """관심종목에 저장된 이름 — 발표·목표가 자료에 아직 없는 회사가 코드로만 보이지 않게."""
    from bot.market_favorites import get_favorites
    return {notes.code(str(f.get("ticker") or "")): str(f.get("name_kr") or f.get("name") or "") for f in get_favorites()}


# ── 홈 ───────────────────────────────────────────────────────────────
def cash(v: float, m: str) -> str:
    """돈 — 한국은 조·억원, 그 밖은 달러."""
    if m == "kr":
        return f"{v / 1e12:,.2f}조원" if abs(v) >= 1e12 else f"{v / 1e8:,.0f}억원" if abs(v) >= 1e8 else f"{v:,.0f}원"
    return f"${v / 1e9:,.2f}B" if abs(v) >= 1e9 else f"${v / 1e6:,.0f}M" if abs(v) >= 1e6 else f"${v:,.2f}"


def _expect(con, r) -> list[str]:
    """곧 발표하는 회사의 증권사 예상과 지난번 결과."""
    m, out = r["m"], []
    e = [f"{n} {cash(r[k], m)}" for n, k in (("EPS", "eps_e"), ("매출", "rev_e")) if r[k] is not None]
    out.append("예상 " + " · ".join(e) if e else "증권사 예상을 받지 못했습니다")
    if p := con.execute("SELECT * FROM rep WHERE tk=? AND d<? ORDER BY d DESC LIMIT 1", (r["tk"], r["d"])).fetchone():
        v, g = er.judge(p)
        if v:
            out.append(f"지난번({md(p['d'])}) {v}" + (f" {pct(g)}" if g is not None else "") + (f" · 주가 {pct(x)}" if (x := er.react(p)) is not None else ""))
    return out


def _gist(j: str | None) -> list[str]:
    """컨콜 정리에서 결론과 회사가 말한 전망 하나."""
    if not j:
        return ["정리는 아직 없습니다. 종목 화면의 컨콜 탭에서 만들 수 있습니다"]
    d = json.loads(j)
    cut = lambda s, n: s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"      # noqa: E731
    out = [cut(str(d.get("lead") or ""), 160)]
    if g := (d.get("guide") or []):
        out.append("전망: " + cut(str(g[0].get("t") or ""), 110))
    if k := (d.get("mood") or {}).get("k"):
        out.append(f"말투: {k}")
    return [x for x in out if x]


def _moves(new: list[dict], m: str) -> list[str]:
    """증권사마다 '얼마에서 얼마로(몇 %)'. 가장 최근 셋."""
    won = lambda v: f"{v:,.0f}원" if m == "kr" else f"${v:,.0f}" if m == "us" else f"{v:,.0f}"      # noqa: E731
    xs = sorted((r for r in new if r["t"] and r["p"]), key=lambda r: r["d"], reverse=True)
    return [f"{r['firm']} {won(r['p'])} → {won(r['t'])} ({(r['t'] / r['p'] - 1) * 100:+.1f}%)" for r in xs[:3]] + ([f"외 {len(xs) - 3}곳"] if len(xs) > 3 else [])


def my_day(now: datetime | None = None, own: set[str] | None = None) -> dict:
    """관심·보유 종목에 생긴 일 — 곧 발표 · 나온 발표 · 목표가 변화 · 새 컨콜 · 손볼 노트."""
    from bot.calls import db_path as calls_db
    from bot.calls import is_us, label
    today = (now or datetime.now(notes.KST)).astimezone(notes.KST).date()
    own = er.mine() if own is None else own
    lo, hi = (today - timedelta(days=4)).isoformat(), (today + timedelta(days=7)).isoformat()
    names: dict[str, str] = {}
    fresh: set[str] = set()                                      # 최근 2주에 발표한 회사
    out, bad = {"soon": [], "said": [], "goal": [], "call": [], "note": []}, []

    def part(label_, f):
        try:
            f()
        except FileNotFoundError:
            pass
        except Exception as exc:                                 # noqa: BLE001
            log.warning("ticker_flow: 오늘 챙길 것 %s 실패(%s: %s)", label_, type(exc).__name__, exc)
            bad.append(label_)

    def earn():
        if er.db_path().exists():
            er.connect().close()                                 # 옛 DB 에 예상치 칸이 없으면 더한다
        with closing(_ro(er.db_path())) as con:
            names.update((r["tk"], r["name"]) for r in con.execute("SELECT tk, name FROM rep WHERE name<>'' ORDER BY d"))
            fresh.update(r["tk"] for r in con.execute("SELECT tk FROM rep WHERE d>=?", ((today - timedelta(days=14)).isoformat(),)))
            for r in con.execute("SELECT m, tk, d, name, eps_e, rev_e FROM due WHERE d BETWEEN ? AND ? ORDER BY d", (today.isoformat(), hi)):
                if r["tk"] in own:
                    n = (date.fromisoformat(r["d"]) - today).days
                    out["soon"].append({"tk": r["tk"], "name": r["name"], "t": "오늘 발표" if not n else f"{md(r['d'])} 발표({n}일 뒤)", "h": "earnings", "s": _expect(con, r)})
            for r in con.execute("SELECT * FROM rep WHERE d>=? ORDER BY d DESC", (lo,)):
                if r["tk"] in own:
                    v, g = er.judge(r)
                    x = er.react(r)
                    out["said"].append({"tk": r["tk"], "name": r["name"], "t": f"{md(r['d'])} {v or '발표'}" + (f" {pct(g)}" if g is not None else "") + (f" · 주가 {pct(x)}" if x is not None else ""), "c": {"상회": "up", "하회": "down"}.get(v, ""), "h": "#earnings"})

    def goals():
        with closing(_ro(tg.db_path())) as con:
            names.update((r["tk"], r["name"]) for r in con.execute("SELECT DISTINCT tk, name FROM rep WHERE name<>''"))
            for (mk, tk), rs in tg.groups(con, lo).items():
                if tk in own or tk.replace("-", ".") in own:
                    new = [r for r in rs if r["d"] >= lo and r["v"] in ("상향", "하향")]
                    up, dn = sum(r["v"] == "상향" for r in new), sum(r["v"] == "하향" for r in new)
                    if new:
                        out["goal"].append({"tk": tk, "t": "목표가 " + " · ".join([f"상향 {up}곳"] * bool(up) + [f"하향 {dn}곳"] * bool(dn)), "c": "up" if up > dn else "down" if dn > up else "", "h": "#research", "s": _moves(new, mk)})

    def calls():
        with closing(_ro(calls_db())) as con:
            t0 = (now or datetime.now(notes.KST)).timestamp() - 4 * 86400
            for r in con.execute("SELECT tk, q, src, fin, (SELECT j FROM brief b WHERE b.tk=c.tk AND b.q=c.q AND b.src=c.src) j FROM call c WHERE n>0 AND src='av' AND at>=? AND fin>=? AND q=(SELECT max(q) FROM call WHERE tk=c.tk AND src='av' AND n>0)",
                                 (t0, (today - timedelta(days=110)).isoformat())):
                # 원문에 날짜가 없다 — 분기가 끝난 지 50일 안이거나 최근 2주에 발표한 회사만. 나머지는 지난 컨콜을 이제 채워 넣은 것이다
                if notes.code(r["tk"]) in own and (r["fin"] >= (today - timedelta(days=50)).isoformat() or notes.code(r["tk"]) in fresh):
                    out["call"].append({"tk": r["tk"], "t": f"새 컨콜 {label(r['q'], is_us(r['tk']))}", "h": "#calls", "s": _gist(r["j"])})

    def mine():
        for x in notes.listing(today=today.isoformat()):
            if "due" in x["fix"]:
                out["note"].append({"tk": x["tk"], "name": x["name"], "t": f"확인할 것({md(x['due'])}까지): {x['body'].replace('[[', '').replace(']]', '')[:40]}", "c": "down" if x["due"] < today.isoformat() else "", "h": "#notes" if x["tk"] else "notes.html"})
            elif "new" in x["fix"]:
                out["note"].append({"tk": x["tk"], "name": x["name"], "t": f"마지막 노트 뒤 새 실적({md(x['rep'])})", "h": "#notes"})
    for lab, f in (("발표", earn), ("목표가", goals), ("컨콜", calls), ("노트", mine)):
        part(lab, f)
    if any(x["tk"] and not names.get(notes.code(x["tk"])) and not x.get("name") for xs in out.values() for x in xs):
        part("이름", lambda: names.update({k: v for k, v in _my_names().items() if k not in names}))
    for xs in out.values():
        for x in xs:
            x["name"] = names.get(notes.code(x["tk"])) or x.get("name") or x["tk"]
    return {"ok": True, "day": today.isoformat(), "own": len(own), "bad": bad, **{k: v[:12] for k, v in out.items()}, "more": {k: len(v) - 12 for k, v in out.items() if len(v) > 12}}
