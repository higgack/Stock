"""자동 요약 다섯 가지 — 내 종목 실적 결과 · 큰 목표가 변경 · 빅테크 설비투자 · 정책 시행일 임박 · 소비 트렌드 새 후보(사용자 2026-12-30).

각 함수는 (읽은 자료, 어디까지 알렸나) → (글, 새 표시). 새로 받는 것 없음, AI 0. 처음 켠 날 있던 것은 표시만 하고 보내지 않는다.
표시는 알린 것의 이름 목록(JSON)이다 — 늦게 들어온 옛 날짜의 자료도 한 번은 알리고, 두 번 알리지는 않는다.
"""
from __future__ import annotations

import html
import json
import sqlite3
from datetime import date, datetime, timedelta

e = html.escape
BIG_OWN, BIG_ALL = 10.0, 25.0       # 목표가 변경 폭(%) — 내 종목 / 그 밖
DAYS = 5                            # 이보다 오래된 발표·리포트는 늦게 들어와도 알리지 않는다
SOON = (7, 1)                       # 시행일 며칠 전에 알리나


def _new(keys: list[str], done: str) -> tuple[set[str] | None, str]:
    """(새 것, 새 표시). 처음이면 None — 표시만 남긴다. 표시에는 지금 있는 것과 옛 표시를 함께 둔다(600개까지)."""
    try:
        old = json.loads(done) if done else None
    except ValueError:
        old = None
    mark = json.dumps(list(dict.fromkeys([*keys, *(old or [])]))[:600], ensure_ascii=False)
    return (None if old is None else set(keys) - set(old)), mark


def _p(v: float | None) -> str:
    return "" if v is None else f"{v:+.1f}%"


def _eok(v: float) -> str:
    return f"{v / 1e4:,.2f}조원" if abs(v) >= 1e4 else f"{v:,.0f}억원"


def earnings(con: sqlite3.Connection, done: str, own: set[str], today: date) -> tuple[str, str]:
    """관심·보유 종목의 발표 결과 — 예상과 견준 것."""
    from bot import earn_results as er
    con.row_factory = sqlite3.Row
    rs = [r for r in er.rows(con, (today - timedelta(days=DAYS)).isoformat()) if r["tk"] in own and any(r[k] is not None for k in ("op_a", "ni_a", "eps_a", "rev_a"))]
    new, mark = _new([f"{r['m']}|{r['tk']}|{r['d']}" for r in rs], done)
    got = [r for r in rs if new and f"{r['m']}|{r['tk']}|{r['d']}" in new]
    if not got:
        return "", mark
    out = []
    for r in got[:15]:
        if r["m"] == "kr":
            k = "op" if r["op_a"] is not None or r["op_e"] is not None else "ni"
            a, est, nm, f = r[k + "_a"], r[k + "_e"], {"op": "영업이익", "ni": "순이익"}[k], _eok
        elif r["eps_a"] is not None:
            a, est, nm, f = r["eps_a"], r["eps_e"], "주당순이익", lambda v: f"{v:,.2f}"
        else:
            a, est, nm, f = r["rev_a"], r["rev_e"], "매출", lambda v: f"{v / 1e8:,.1f}억"
        s = f"• <b>{e(r['name'] or r['tk'])}</b> {r['d'][5:].replace('-', '/')} · {nm} {f(a) if a is not None else '—'}"
        s += f" · 예상 {f(est)} → <b>{r['v']}</b> {_p(r['g'])}" if est is not None and r["v"] else f" · 작년보다 {_p(r['op_y'])}" if r["op_y"] is not None else f" · {e(r['turn'])}" if r["turn"] else ""
        out.append(s + (f" · 주가 {_p(r['x'])}" if r["x"] is not None else ""))
    return "📊 <b>내 종목 실적 발표</b>\n" + "\n".join(out) + (f"\n… 그 밖에 {len(got) - 15}곳" if len(got) > 15 else ""), mark


def goals(con: sqlite3.Connection, done: str, own: set[str], today: date) -> tuple[str, str]:
    """목표가를 크게 바꾼 리포트 — 내 종목은 10%, 그 밖은 25% 넘게."""
    from bot import targets as tg
    con.row_factory = sqlite3.Row
    rs = []
    for (m, tk), chain in tg.groups(con, (today - timedelta(days=DAYS)).isoformat()).items():
        for r in chain:
            kind, x = r["v"], r["x"]                              # 원천이 직전 값을 안 주면 같은 증권사의 앞 리포트와 견준 것
            mine = tk in own or tk.split(".")[0] in own
            if r["d"] >= (today - timedelta(days=DAYS)).isoformat() and kind in ("상향", "하향") and x is not None and abs(x) >= (BIG_OWN if mine else BIG_ALL):
                rs.append((mine, abs(x), x, r, f"{m}|{tk}|{r['d']}|{r['fk']}"))
    new, mark = _new([x[-1] for x in rs], done)
    got = sorted((x for x in rs if new and x[-1] in new), key=lambda x: (not x[0], -x[1]))
    if not got:
        return "", mark
    nm = tg.names(con)

    def line(x) -> str:
        r = x[3]
        return f"• {'⭐ ' if x[0] else ''}<b>{e(nm.get((r['m'], r['tk'])) or r['tk'])}</b> {e(r['firm'] or '')} {r['p']:,.10g} → {r['t']:,.10g} ({x[2]:+.0f}%)"
    return "🎯 <b>목표가를 크게 바꾼 리포트</b>\n" + "\n".join(map(line, got[:12])) + (f"\n… 그 밖에 {len(got) - 12}건" if len(got) > 12 else "") + "\n<i>내 종목은 10%, 그 밖은 25% 넘게 바뀐 것만 보냅니다.</i>", mark


def spending(con: sqlite3.Connection, done: str) -> tuple[str, str]:
    """빅테크 설비투자 — 새 분기가 나온 회사."""
    from bot.ai_stack import capex
    c = capex(con)
    rs = [*c["rows"], *(r for g in c["abroad"] for r in g["rows"])]
    new, mark = _new([f"{r['t']}|{r['e']}" for r in rs], done)
    seen = {k.partition('|')[0] for k in json.loads(done)} if new else set()                  # 목록에 막 들어온 회사는 새 분기가 아니다
    got = [r for r in rs if new and r["t"] in seen and f"{r['t']}|{r['e']}" in new]
    if not got:
        return "", mark
    body = "\n".join(f"• <b>{e(r['n'])}</b> {r['e'][2:4]}년 {int(r['e'][5:])}월 끝난 {'한 해' if r.get('k') == 'a' else '분기'} {r['v'] / 1e8:,.0f}억 달러" + (f" · 1년 전보다 {_p(r['y'])}" if r["y"] is not None else "") for r in got)
    tail = f"\n미국 {c['n']}곳 합계 {c['sum'] / 1e8:,.0f}억 달러 · 1년 전보다 {_p(c['y'])}" if c["y"] is not None else ""
    return f"🏗 <b>빅테크 설비투자 — 새 분기</b>\n{body}{tail}", mark


def cliffs(store: dict, done: str, today: date) -> tuple[str, str]:
    """정책 시행일이 이레·하루 앞으로 다가온 것. 처음 켠 날에도 보낸다 — 다가오는 날짜라 옛 소식이 아니다."""
    rs = []
    for c in store.get("cliffs") or []:
        try:
            n = (date.fromisoformat(c["date"]) - today).days
        except (KeyError, TypeError, ValueError):
            continue
        near = [s for s in SOON if 0 <= n <= s]
        if near:
            rs.append((n, c, f"{c['date']}|{c['title']}|{min(near)}"))
    new, mark = _new([x[-1] for x in rs], done or "[]")
    got = sorted((x for x in rs if x[-1] in (new or set())), key=lambda x: x[0])
    if not got:
        return "", mark
    return "⏰ <b>다가오는 정책 시행일</b>\n" + "\n".join(
        f"• <b>{'오늘' if not n else f'{n}일 뒤'}</b>({c['date'][5:].replace('-', '/')}) {e(c['title'])}" + (f" <a href=\"{e(c['url'])}\">원문</a>" if c.get("url") else "") for n, c, _k in got[:10]), mark


def trends(con: sqlite3.Connection, done: str) -> tuple[str, str]:
    """소비 트렌드에서 새로 찾은 후보."""
    rs = [(n, json.loads(js)) for n, js in con.execute("SELECT name, js FROM cand ORDER BY at DESC")]
    new, mark = _new([n for n, _j in rs], done)
    got = [(n, j) for n, j in rs if new and n in new]
    if not got:
        return "", mark
    return "🛍 <b>소비 트렌드 새 후보</b>\n" + "\n".join(
        f"• <b>{e(n)}</b> {e(str(j.get('trait') or '')[:120])}" for n, j in got[:8]) + "\n<i>아직 수입 통계로 확인되지 않은 후보입니다.</i>", mark


def steps(st: dict, now: datetime) -> list[tuple]:
    """[(종류, DB 파일, 만드는 함수)] — `data_digest.run` 이 돌린다."""
    from bot import consumer_trends as ct
    from bot import earn_results as er
    from bot import targets as tg
    from bot.ai_stack import CHAINS
    today = now.date()
    own = er.mine()
    return [("er", er.db_path(), lambda c: earnings(c, st.get("er", ""), own, today)),
            ("tg", tg.db_path(), lambda c: goals(c, st.get("tg", ""), own, today)),
            ("cx", CHAINS[1].num_path(), lambda c: spending(c, st.get("cx", ""))),
            ("ct", ct.db_path(), lambda c: trends(c, st.get("ct", "")))]
