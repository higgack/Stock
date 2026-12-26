"""상장이 끝난 회사 찾기 — 새 화면들의 회사 목록을 하루치 전 종목 시세와 대조한다(사용자 2026-12-26 최종 점검).

현대홈쇼핑·신세계푸드가 2026년 7월 전후 모회사의 주식교환으로 상장이 끝났는데 목록에 그대로 남아 있었다. 회사 이름과 코드는 DART 에 계속
남으므로 이름 대조(`chain_map.wrong_names`)로는 못 잡는다. 증권사 목표가가 날마다 저장하는 전 종목 종가(한국 KRX · 미국 나스닥 표)에
없거나 열흘 넘게 멈춘 종목을 고른다. 새로 받는 것은 없다. 일본·유럽 등 다른 시장은 그런 표가 없어 보지 못한다.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta

FULL = {"kr": 2000, "us": 4000}      # 이보다 적게 온 날은 표가 덜 온 것이라 판정하지 않는다
DAYS = 10
_OTC = re.compile(r"[A-Z]{4}[FY]")   # 미국 장외(다섯 글자, F·Y 끝)는 나스닥 표에 없는 것이 정상이다


def rosters() -> dict[str, tuple[str, set[str]]]:
    """{티커: (이름, 실린 화면들)}."""
    from bot import agents, ai_stack, compare_sets, consumer_growth, consumer_trends, humanoid, industry, tw_links
    out: dict[str, tuple[str, set[str]]] = {}

    def put(tk: str, name: str, where: str) -> None:
        n, w = out.setdefault(tk, (name, set()))
        w.add(where)
        if n == tk and name != tk:
            out[tk] = (name, w)
    for m in (*industry.ALL.values(), *ai_stack.CHAINS.values(), humanoid.MAP, agents.MAP):
        for c in m.COS:
            put(c.tk, c.name, m.T.title)
    for t in consumer_trends.TRENDS:
        for n, tk, _d in t.cos:
            put(tk, n, "소비 트렌드")
    for s in consumer_growth.US.values():
        for tk in s.split():
            put(tk, consumer_growth.KO.get(tk, tk), "소비재 부문")
    for x in tw_links.LINKS:
        put(x.tk, x.name, "대만 연결")
    for n, s in compare_sets.SETS:
        for tk in s.split():
            put(tk, tk, "종목 비교")
    return out


def _split(tk: str) -> tuple[str, str] | None:
    if tk.endswith((".KS", ".KQ")):
        return "kr", tk[:-3]
    return ("us", tk.replace(".", "-")) if re.fullmatch(r"[A-Z]{1,5}([.-][A-Z])?", tk) and not _OTC.fullmatch(tk) else None


def gone(con: sqlite3.Connection, who=None) -> tuple[list[str], list[str], int]:
    """(상장이 끝난 것으로 보이는 회사, 판정하지 못한 시장, 대조한 회사 수)."""
    px = {m: dict(con.execute("SELECT tk, d FROM px WHERE m=?", (m,))) for m in FULL}
    lo, skip = {}, []
    for m, t in (("kr", "한국"), ("us", "미국")):
        top = max((d for d in px[m].values() if d), default="")
        n = sum(d == top for d in px[m].values())
        if n < FULL[m]:
            skip.append(f"{t}({n:,}종목뿐)")
        else:
            lo[m] = (date.fromisoformat(top) - timedelta(days=DAYS)).isoformat()
    bad, n = [], 0
    for tk, (name, where) in sorted((who or rosters()).items()):
        if not (at := _split(tk)) or at[0] not in lo:
            continue
        n += 1
        d = px[at[0]].get(at[1])
        if not d or d < lo[at[0]]:
            bad.append(f"{name}({tk}, {'·'.join(sorted(where))}{', 마지막 시세 ' + d if d else ''})")
    return bad, skip, n
