"""🆕 넣을까요? — 사람이 적어 둔 목록으로 도는 나머지 화면(사용자 2026-12-31 "나머지 대시보드들도 같은거 최대한 적용하고").

PPI·CPI·유동성 지표, 경제 캘린더, 섹터 ETF, 유럽 대형주는 `bot.ideas_data` 에 있다. 종목 비교 묶음 · 소비 트렌드 회사 · 대만 연결표와 공급망 단계 · 전문가 · 공급망 트래커 묶음과 검색어 · 한국 수출 품목 · 메모리 사이클 회사.
화면마다 두 주에 한 번 한 질문으로 **새로 넣을 것**과 **이제 틀린 것**을 함께 찾는다. 인용문이 원문에 있고 이름과 종목코드(또는 HS 코드·대만 회사코드)가
함께 맞은 것만 묻고, 누르기 전에는 화면이 바뀌지 않는다. 저장·버튼·되돌리기는 `bot.ideas` 그대로다.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import NamedTuple

from bot import ideas_data as dt
from bot.ideas import _TK, listed

log = logging.getLogger("bot.ideas_more")
EVERY = timedelta(days=13.5)
PER_RUN = 2                            # 한 실행에 묻는 화면 수 — 열 화면이 닷새에 나뉜다
AUTO = timedelta(days=6.5)             # AI 없이 우리가 재는 점검의 간격


class Board(NamedTuple):
    key: str
    name: str
    page: str
    have: Callable[[], dict[str, str]]          # {지금 있는 것의 이름표: 설명}
    rule: str                                   # 무엇을 찾나 + 더할 때의 형식
    make: Callable[[dict], tuple[str, str, dict, list]]       # 답 한 줄 → (이름표, 화면 이름, 저장할 것, 회사들). 어긋나면 ValueError
    draw: Callable[[], object]
    drop: bool = True                           # 지금 있는 것을 빼자고 물을 수 있나
    note: str = ""                              # 누르기 전에 알 것
    after: Callable[[], object] | None = None   # 넣은 뒤 뒤에서 숫자를 받는 일
    auto: Callable[[datetime], list[dict]] | None = None      # AI 없이 우리가 재서 찾는 것({op, key, n, w, data})
    fixed: Callable[[str], bool] = lambda k: k.startswith("단계 ")          # 빼자고 물을 수 없는 이름표
    word: Callable[[dict], str] | None = None   # 원문에 함께 있어야 하는 글자(종목코드)
    sub: Callable[[str, dict], str] | None = None              # 한 목록을 여러 화면이 나눠 쓸 때 어느 화면 것인가
    how: str = ""                               # 상자 첫 줄 — 비우면 기본 문장


def _s(x: dict, k: str, lo: int, hi: int) -> str:
    v = " ".join(str(x.get(k) or "").split())
    if not lo <= len(v) <= hi or re.search(r"[<>]", v):
        raise ValueError(f"{k} 형식")
    return v


def _words(x: dict, k: str, lo: int, hi: int, n: int = 40) -> list[str]:
    ws = list(dict.fromkeys(w for w in (" ".join(str(v).split()) for v in x.get(k) or () if isinstance(v, str)) if 1 < len(w) <= n and not re.search(r"[<>]", w)))
    if len(ws) < lo:
        raise ValueError(f"{k} 가 {lo}개보다 적음")
    return ws[:hi]


def _firms(x: dict, universe=None) -> tuple[list[dict], list[str]]:
    """답의 cos → (이름과 코드가 함께 맞은 회사, 뺀 회사)."""
    xs = [{"tk": str(c.get("tk") or "").strip().upper(), "n": str(c.get("name") or "").strip()[:24], "en": str(c.get("en") or "").strip()[:80], "w": str(c.get("w") or "").strip()[:40]}
          for c in x.get("cos") or () if isinstance(c, dict)]
    return listed([c for c in xs if _TK.fullmatch(c["tk"]) and c["n"]], universe)


def _show(cos: list[dict]) -> list[dict]:
    return [{"tk": c["tk"], "n": c["n"]} for c in cos]


CO = '"cos":[{"tk":"야후 티커","name":"한국어 이름","en":"영문 이름","w":"하는 일 15자"}]'


# ── 종목 비교 ────────────────────────────────────────────────────────
def _sets() -> dict[str, str]:
    from bot.compare_sets import groups
    return {n: s for _g, xs in groups() for n, s in xs}


def _set(x: dict) -> tuple:
    from bot.compare import MAX
    from bot.compare_sets import groups
    n, g = _s(x, "name", 2, 16), _s(x, "group", 2, 20)
    gs = [a for a, _xs in groups()]
    cos, bad = _firms(x)
    tks = list(dict.fromkeys(c["tk"] for c in cos))
    if g not in gs or bad or not 3 <= len(tks) <= MAX:
        raise ValueError(f"분류나 회사가 안 맞음({len(tks)}곳, 어긋남 {', '.join(bad) or '없음'})")
    if _sets().get(n) and set(_sets()[n].split()) == set(tks):
        raise ValueError("지금과 같은 묶음")
    return n, f"묶음 › {n}", {"g": g, "n": n, "t": " ".join(tks)}, _show(cos)


def _compare() -> None:
    from bot.compare_page import regenerate
    regenerate()


# ── 소비 트렌드 ──────────────────────────────────────────────────────
def _trend_have() -> dict[str, str]:
    from bot.trend_catalog import TRENDS
    return {f"{t.key}/{c[1]}": f"{t.name} · {c[0]}" for t in TRENDS for c in t.cos}


def _trend(x: dict) -> tuple:
    from bot.trend_catalog import BY_KEY
    t = BY_KEY.get(str(x.get("trend")))
    cos, bad = _firms(x)
    new = [c for c in cos if t and c["tk"] not in {v[1] for v in t.cos}]
    if len(new) != 1:
        raise ValueError(f"유행이나 회사가 안 맞음({', '.join(bad) or '이미 있는 회사'})")
    c = new[0]
    return f"{t.key}/{c['tk']}", f"{t.name} › {c['n']}", {"key": t.key, "co": [c["n"], c["tk"], c["w"] or t.name]}, _show(new)


def trend_of(name: str) -> dict | None:
    """금요일 조사가 찾은 새 유행 하나 → 물어볼 줄. 회사는 이름과 코드가 함께 맞는 곳만 싣는다."""
    import json

    from bot import consumer_trends as ct
    from bot.chain_map import same_co
    from bot.listing import rosters
    con = ct.connect()
    try:
        r = con.execute("SELECT js FROM cand WHERE name=?", (name,)).fetchone()
    finally:
        con.close()
    if not r:
        return None
    x, know = json.loads(r[0]), rosters()
    cs = [{"tk": c[1], "n": c[0], "en": c[3] if len(c) > 3 else "", "w": c[2]} for c in x["cos"]]
    here = [c for c in cs if c["tk"] in know and same_co(c["n"], know[c["tk"]][0])]          # 이미 화면에 있는 회사면 그 이름으로 맞춘다
    ok, bad = listed([c for c in cs if c not in here])
    cos = here + ok
    return {"key": x["name"], "n": x["name"], "w": x["trait"], "url": x["url"][0], "cos": _show(cos),
            "data": {"k": "x" + hashlib.sha1(x["name"].encode()).hexdigest()[:7], "n": x["name"], "hs": x["hs"], "trait": x["trait"], "risk": x["risk"], "cos": [[c["n"], c["tk"], c["w"]] for c in cos]},
            "say": f"회사 {len(cos)}곳" + (f" · 이름과 코드를 확인하지 못해 뺀 곳: {', '.join(bad)}" if bad else "")}


def _consumer() -> None:
    from bot.consumer_growth_page import regenerate
    from bot.trend_catalog import refresh
    refresh()
    regenerate()


# ── 대만 연결표·단계 ─────────────────────────────────────────────────
def _tw_have() -> dict[str, str]:
    from bot import tw_links as tl
    from bot.tw_supply import KO, STAGES
    return {tl.key_of(x): f"{KO.get(x.src, x.src)} → {x.name} · {tl.REL[x.rel]} · {x.what}" for x in tl.LINKS} | {f"단계 {s.key}": f"{s.name}({s.desc})" for s in STAGES}


def _tw(x: dict) -> tuple:
    from bot import tw_links as tl
    from bot import tw_revenue as tr
    from bot.chain_map import market
    from bot.tw_supply import KO, OF, STAGES
    code, what = str(x.get("code") or "").strip(), str(x.get("what") or "").strip()
    con = tr.connect()
    try:
        cos, _rev = tr.load(con)
    finally:
        con.close()
    if code not in cos:
        raise ValueError(f"월매출을 내는 대만 회사가 아님({code})")
    who = KO.get(code) or _s(x, "tw", 2, 24)
    if x.get("stage"):
        st = next((s for s in STAGES if s.key == x["stage"]), None)
        if st is None or code in OF:
            raise ValueError("모르는 단계이거나 이미 들어 있는 회사")
        return f"{st.key}/{code}", f"{st.name} › {who}({code})", {"stage": st.key, "code": code}, []
    ok, bad = _firms(x)
    if x.get("rel") not in tl.REL or len(ok) != 1 or market(ok[0]["tk"]) not in ("KR", "US") or not 2 <= len(what) <= 40:
        raise ValueError(f"관계나 회사가 안 맞음({', '.join(bad) or ok})")
    c = ok[0]
    name = next((v.name for v in tl.LINKS if v.tk == c["tk"]), c["n"])         # 한 종목에 이름 하나
    k = f"{code}|{x['rel']}|{c['tk']}"
    if k in {tl.key_of(v) for v in tl.LINKS}:
        raise ValueError("이미 있는 연결")
    return k, f"{who}({code}) → {name}", {"link": [code, x["rel"], c["tk"], name, what], "tw": who}, _show(ok)


def _taiwan() -> None:
    from bot import tw_links, tw_supply
    from bot.tw_revenue_page import regenerate
    tw_supply.refresh()
    tw_links.refresh()
    regenerate()


# ── 전문가 ───────────────────────────────────────────────────────────
def _ex_have() -> dict[str, str]:
    from bot.expert_view import EXPERTS
    return {x["key"]: f"{x['name']} · {x['role']}" for x in EXPERTS}


def _ex(x: dict) -> tuple:
    from bot.chain_map import squash
    from bot.expert_view import EXPERTS
    n, kr = _s(x, "name", 2, 20), x.get("region") == "KR"
    al = _words(x, "aliases", 1, 6)
    if not re.search("[가-힣]", "".join(al)) or not kr and not re.search("[A-Za-z]{3}", "".join(al)):
        raise ValueError("한글·영문 이름이 다 있어야 함")
    if squash(n) in {squash(a) for e in EXPERTS for a in (e["name"], *e["aliases"])}:
        raise ValueError("이미 있는 전문가")
    key = "x" + hashlib.sha1(squash(n).encode()).hexdigest()[:7]
    d = {"key": key, "region": "KR" if kr else "GL", "name": n, "aliases": al, "role": _s(x, "role", 6, 80), "identity": _s(x, "identity", 20, 400), "yt": _words(x, "yt", 2, 6, 60), "yt_lang": "ko" if kr else "en",
         "news": _words(x, "news", 1, 4, 60), "news_market": "KR" if kr else "US", "web": _words(x, "web", 2, 4, 90), "seeds": [], "cik": None, "official": None, "sparse": True}
    return key, n, d, []


def _expert() -> None:
    from bot.expert_view import refresh, regenerate
    refresh()
    regenerate()


# ── 공급망 트래커 ────────────────────────────────────────────────────
def _sc_have() -> dict[str, str]:
    from bot.supply_chain_tracker import BUCKETS
    return {b["key"]: f"{b['name']} — {', '.join((*b['ko'], *b['en']))}" for b in BUCKETS}


def _sc(x: dict) -> tuple:
    from bot.supply_chain_tracker import BUCKETS
    b = next((b for b in BUCKETS if b["key"] == x.get("bucket")), None)
    if b:
        have = {w.lower() for w in (*b["ko"], *b["en"])}
        d = {k: [w for w in _words(x, k, 0, 6) if w.lower() not in have] for k in ("ko", "en")}
        if not d["ko"] + d["en"]:
            raise ValueError("새 검색어가 없음")
        ws = d["ko"] + d["en"]
        return f"{b['key']}:{'/'.join(sorted(ws))[:80]}", f"{b['name']} 검색어 › {', '.join(ws)[:60]}", {"key": b["key"], **d}, []
    n = _s(x, "name", 3, 16)
    if n in {b["name"] for b in BUCKETS}:
        raise ValueError("이미 있는 묶음")
    k = "x" + hashlib.sha1(n.encode()).hexdigest()[:7]
    return k, f"새 묶음 › {n}", {"key": k, "name": n, "ko": _words(x, "ko", 6, 18), "en": _words(x, "en", 6, 18), "codes": _words(x, "codes", 1, 6, 60), "watch": _words(x, "watch", 2, 6, 60)}, []


def _supply() -> None:
    from bot.supply_chain_tracker import refresh, regenerate_page
    refresh()
    regenerate_page()


# ── 한국 수출 ────────────────────────────────────────────────────────
def _hs_have() -> dict[str, str]:
    from trade.export_catalog import ITEMS
    return {i.key: f"{i.sector} · {i.name}" for i in ITEMS}


def _hs(x: dict) -> tuple:
    from bot.chain_map import squash
    from trade.export_catalog import ITEMS, SECTORS
    from trade.export_flow import hs_label
    from trade.hs_names import load_hs_names
    n, sec, hs = _s(x, "name", 2, 20), str(x.get("sector")), [re.sub(r"\D", "", str(h)) for h in x.get("hs") or ()][:3]
    book = [k for k in load_hs_names() if len(k) == 10]
    if sec not in SECTORS or not hs or squash(n) in {squash(i.name) for i in ITEMS}:
        raise ValueError("업종이 다르거나 이미 있는 품목")
    for h in hs:
        if len(h) not in (4, 6, 10) or not any(k.startswith(h) for k in book):
            raise ValueError(f"공식 HS 표에 없는 코드 {h}")
        if any(h.startswith(p) or p.startswith(h) for i in ITEMS for p in i.hs):
            raise ValueError(f"이미 다른 품목이 세는 코드 {h}")
    if any(a != b and a.startswith(b) for a in hs for b in hs) or len(set(hs)) < len(hs):
        raise ValueError("코드가 서로 겹침")
    cos = []
    if x.get("cos"):
        ok, _bad = _firms(x)
        cos = [c for c in ok if c["tk"].endswith((".KS", ".KQ"))]
    return "+".join(hs), f"{sec} › {n} — HS {', '.join(f'{h} {hs_label(h)[:30]}' for h in hs)}", {"sector": sec, "name": n, "hs": hs, "companies": [c["n"] for c in cos]}, _show(cos)


def _export() -> None:
    from trade.export_catalog import refresh
    from trade.export_flow_page import regenerate
    refresh()
    regenerate()


# ── 메모리 사이클 ────────────────────────────────────────────────────
def _mem_have() -> dict[str, str]:
    from bot.memory_cycle import FIRMS
    return {f[0]: " · ".join(v for v in f[1:] if v) for f in FIRMS}


def _mem(x: dict) -> tuple:
    from bot.memory_cycle import FIRMS, quarters
    ok, bad = _firms(x)
    if len(ok) != 1 or ok[0]["tk"] in {f[0] for f in FIRMS}:
        raise ValueError(f"회사가 안 맞음({', '.join(bad) or '이미 있음'})")
    c = ok[0]
    try:
        n = len(quarters(c["tk"]))
    except Exception as exc:                                    # noqa: BLE001 — 원천마다 다른 예외가 온다. 숫자를 못 받는 회사는 묻지 않는다
        raise ValueError(f"분기 숫자를 받을 수 없음({type(exc).__name__})") from None
    if n < 5:
        raise ValueError(f"분기 숫자가 {n}개뿐이라 전년비를 낼 수 없음")
    return c["tk"], c["n"], {"t": c["tk"], "n": c["n"], "w": c["w"]}, _show(ok)


def _memory() -> None:
    from bot.memory_cycle import refresh
    from bot.memory_cycle_page import regenerate
    refresh()
    regenerate()


def _memory_pull() -> None:
    from bot import memory_cycle as mc
    con = mc.connect()
    try:
        mc.pull(con, now=datetime.now(mc.KST))
    finally:
        con.close()
    _memory()


BOARDS: dict[str, Board] = {b.key: b for b in (
    Board("compare", "종목 비교", "compare.html", _sets, "새 경쟁 구도가 생겨 나란히 견줄 만한 회사 묶음(3~5곳), 또는 구성이 낡은 묶음의 새 구성(같은 name 으로 내면 바꿔 끼웁니다). "
          f'빼기는 합병·상장폐지·사업 철수로 견줄 까닭이 없어진 묶음. 형식 {{"name":"묶음 이름","group":"지금 있는 분류 이름 가운데 하나: {{groups}}",{CO}}}', _set, _compare),
    Board("trend", "소비 트렌드", "consumer_growth.html", _trend_have, "지금 있는 유행에 새로 들어온 상장사(신규 상장·새 히트 상품). 새 유행 자체는 내지 마십시오(따로 조사합니다). 이름표는 '유행/티커' 입니다. "
          f'빼기는 그 사업을 팔았거나 접은 회사. 형식 {{"trend":"이름표의 / 앞부분",{CO}}} (회사는 하나)', _trend, _consumer),
    Board("tw", "대만 월매출", "tw_revenue.html", _tw_have, "① 대만 상장사와 한국·미국 상장사 사이의 새 관계(rel: c=고객 p=지분·장기계약 r=같은 제품). ② 새로 상장했거나 사업이 바뀌어 공급망 단계에 넣을 대만 회사. "
          f'빼기는 거래가 끊겼거나 지분을 판 연결("단계 …" 는 뺄 수 없습니다). 형식 ① {{"code":"대만 회사코드","tw":"대만 회사 한국어 이름","rel":"c","what":"무엇을 15자",{CO}}} (회사는 하나, 한국·미국만) ② {{"code":"대만 회사코드","tw":"이름","stage":"단계 이름표의 뒷부분"}}', _tw, _taiwan),
    Board("expert", "전문가뷰", "expert_view.html", _ex_have, "최근 석 달 안에 직접 인터뷰·방송·기고로 시장 견해를 여러 번 말했고 지금 있는 사람과 관점이 다른 투자자·전략가·정책 책임자. 목표가 방송인·종목 추천인은 제외. 정책 책임자가 교체됐으면 후임을 내십시오. "
          '형식 {"name":"한국어 이름","region":"KR 또는 GL","aliases":["한국어 이름","영문 이름"],"role":"직함","identity":"누구이고 무엇을 본인 말로 볼지·동명이인 주의 2문장","yt":["유튜브 검색어 3~5개"],"news":["뉴스 검색어 2~3개"],"web":["웹 검색어 2~3개"]}', _ex, _expert, False,
          "넣으면 매주 월요일 정리 대상이 한 명 늘어 Claude 구독 한도와 영상 읽기에 쓰는 유료 Gemini 비용이 그만큼 늘어납니다. 첫 정리는 다음 월요일 07:00입니다."),
    Board("supply", "공급망 트래커", "supply_chain.html", _sc_have, "① 이미 있는 묶음에서 찾아야 하는데 검색어가 빠진 새 법안·물질·장비·규제 이름. ② 어느 묶음에도 들지 않는 새 통제 분야. "
          '형식 ① {"bucket":"묶음 이름표","ko":["국문 검색어"],"en":["영문 검색어"]} ② {"name":"묶음 이름(16자 안)","ko":["국문 검색어 10개 안팎"],"en":["영문 검색어 10개 안팎"],"codes":["법안·규정"],"watch":["감시 기관·기업"]}', _sc, _supply, False,
          "넣으면 다음 수집(화·금 08:30)부터 찾습니다. 수집 횟수와 비용은 그대로입니다."),
    Board("export", "한국 수출", "trade/export_flow.html", _hs_have, "최근 한국 수출이 빠르게 늘었거나 새로 주목받는데 목록에 없는 품목. HS 코드는 한국 관세청 기준으로 확인된 것만. "
          f'형식 {{"name":"품목 이름","sector":"{{sectors}} 가운데 하나","hs":["숫자만 4·6·10자리, 최대 3개"],{CO}}} (만드는 한국 상장사, 모르면 빈 배열)', _hs, _export, False,
          "숫자는 다음 관세청 수집(하루 세 번)에 채워집니다."),
    Board("memory", "메모리 사이클", "memory_cycle.html", _mem_have, "D램·낸드를 만드는 상장사 가운데 빠진 곳(신규 상장 포함). 장비·소재·모듈 회사는 제외. "
          f'빼기는 메모리 사업을 접었거나 합병된 회사. 형식 {{{CO}}} (회사는 하나)', _mem, _memory, after=_memory_pull),
    Board("fred", "PPI·CPI·유동성", "ppi.html", dt.fred_have, "미국 물가(PPI·CPI)와 세계 유동성을 볼 때 새로 중요해졌는데 목록에 없는 지표. **세인트루이스 연은(FRED)에 번호가 있고 지금도 발표되는 것만**, PPI·CPI 는 달마다 나오는 것만. 이미 있는 지표의 다른 표기(계절조정 전후·하위 품목 중복)는 내지 마십시오. "
          '빼기는 산업이 사라졌거나 정의가 바뀌어 이제 쓸모가 없는 지표. 형식 {"board":"ppi·cpi·liq 가운데 하나","id":"FRED 번호","name":"이름(30자 안)","cat":"그 보드의 분류 가운데 하나 — {cats}","stocks":"PPI·CPI 만: 이 값이 움직이는 업종과 대표 회사(한국·미국·일본)","desc":"liq 만: 무엇인지","interpret":"liq 만: 왜 보나","read":"liq 만: 오르고 내리면 어떤 뜻인지","kr":"liq 만: 한국 시장에 주는 영향"}',
          dt.fred_make, lambda: dt.repaint("fred"), note="넣거나 빼면 표는 몇 분 안에(원천이 느리면 다음 3시간 갱신에) 바뀝니다.", after=dt.fred_full, auto=dt.fred_auto, fixed=dt.KEEP_FRED.__contains__, sub=dt.fred_sub),
    Board("econ", "경제 캘린더", "econ_calendar.html", dt.econ_have, "① 시장이 새로 주목하는데 목록에 없는 **정해진 날 발표되는 지표**. 세인트루이스 연은(FRED)에 번호가 있는 것만, 날마다 나오는 것과 이미 있는 지표의 하위 품목은 제외. ② AI·반도체·빅테크 가운데 실적 발표가 시장 전체를 움직이게 된 **미국 상장사**. "
          f'빼기는 발표가 끝났거나 이제 시장이 보지 않는 지표, 합병·상장폐지된 회사. 형식 ① {{"id":"FRED 번호","name":"한국어 이름(20자 안)","groups":["{" · ".join(dt.ECON_GROUPS)} 가운데 1~3개"]}} ② {{{CO}}} (회사는 하나, 미국 티커)',
          dt.econ_make, lambda: dt.repaint("econ"), note="넣거나 빼면 화면은 몇 분 안에(원천이 느리면 다음 6시간 갱신에) 바뀝니다. 한국·일본 지표는 연은이 발표 날짜를 주지 않아 넣지 못합니다.", after=dt.econ_full, auto=dt.econ_auto),
    Board("etf", "섹터 ETF(Breadth·시장타이밍·섹터종목)", "breadth_strategy.html", dt.etf_have, "① 최근 2~3년에 새로 커진 업종을 담아 거래가 활발한데 목록에 없는 **섹터 ETF**(레버리지·인버스·배당·테마 혼합·시장 전체 제외, 상장한 지 여섯 달 넘은 것). 한국은 KODEX·TIGER 등(…KS), 중국 본토는 상하이·선전(…SS·…SZ), 유럽은 스톡스 유럽 600 업종 ETF(Xetra, …DE), 미국은 SPDR 업종 ETF(XL…)만. 이미 있는 업종과 담은 회사가 겹치면 두 번 세게 되니 내지 마십시오. ② 홍콩 섹터 묶음에 빠진 큰 회사. 일본·대만은 저절로 바뀌어 묻지 않습니다. "
          f'빼기는 상장이 끝났거나 다른 지수로 바뀐 ETF. 형식 ① {{"land":"KR·US·CN_A·EU","tk":"야후 티커","name":"업종 이름(한국어 8자 안)"}} ② {{"land":"HK","group":"묶음 이름",{CO}}} (회사는 하나). 원문에는 종목코드가 함께 적혀 있어야 합니다', dt.etf_make, dt.etf_draw,
          note="넣거나 빼면 Breadth 비율의 분모가 바뀌어 다음 갱신부터 값이 조금 달라집니다. 이미 굳은 지난 기록은 그대로입니다.", auto=dt.etf_auto, fixed=lambda k: k.startswith("HK:"), word=dt.etf_code),
    Board("eu", "유럽 대형주(볼린저·심리지도·섹터혼합)", "bollinger.html", dt.eu_have, "", lambda x: ("", "", {}, []), dt.eu_draw, auto=dt.eu_auto,
          how="유럽은 정해 둔 대형주 목록으로 도는데, 한 주에 한 번 트레이딩뷰의 유럽 전 종목과 견줘 새로 커진 회사와 사라진 회사를 여기에 묻습니다(AI 조사 없이 숫자로 찾습니다). 누르기 전에는 화면이 바뀌지 않고, 나중에 되돌릴 수 있습니다. 다른 나라는 지수 구성종목과 거래소 상장 목록을 주기적으로 다시 받아 저절로 바뀝니다. 넣은 회사는 다음 수집부터 들어갑니다."),
)}

ASK = """오늘은 {today} 입니다. 아래는 투자자용 화면 '{name}' 이 지금 쓰는 목록입니다.
{have}

이 목록에 **새로 넣을 것**과 **이제 사실이 아니어서 빼거나 바꿀 것**을 웹에서 확인해 합쳐서 최대 4건 내십시오. 없으면 빈 배열이 맞는 답입니다. 억지로 채우지 마십시오.
{rule}
이미 묻고 있거나 사람이 정한 것(다시 내지 마십시오): {no}

모든 줄에 "op":"add"{drop}, "why":"무엇이고 왜 지금인가 1~2문장(한국어)", "quote":"그 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)", "url":"https://원문" 을 함께 적으십시오. JSON 배열만 출력합니다."""


def prompt(b: Board, today: str, no: list[str]) -> str:
    rule = b.rule
    if b.key == "compare":
        from bot.compare_sets import groups
        rule = rule.replace("{groups}", ", ".join(g for g, _xs in groups()))
    if b.key == "fred":
        rule = rule.replace("{cats}", dt.cats())
    if b.key == "export":
        from trade.export_catalog import SECTORS
        rule = rule.replace("{sectors}", ", ".join(SECTORS))
    return ASK.format(today=today, name=b.name, have="\n".join(f"- [{k}] {v}" for k, v in b.have().items()), rule=rule, no=", ".join(no) or "없음",
                      drop=' 또는 {"op":"drop","key":"대괄호 안의 이름표"}' if b.drop else "")


def row(b: Board, x: dict, get) -> dict:
    from bot.ideas import _proof, rid
    why = _s(x, "why", 10, 260)
    if x.get("op") == "drop":
        have, k = b.have(), str(x.get("key") or "")
        if not b.drop or k not in have or b.fixed(k):
            raise ValueError("뺄 수 없는 이름표")
        n, data, cos = have[k][:60], {}, []
    else:
        k, n, data, cos = b.make(x)
    q, url, page = _proof(x, get)
    if op_add := b.word and x.get("op") != "drop" and b.word(x):
        if op_add not in page:
            raise ValueError(f"원문에 종목코드 {op_add} 가 없음")
    op = "drop" if x.get("op") == "drop" else "add"
    sig = data.get("t", "") if b.key == "compare" else ""       # 같은 묶음을 다른 구성으로 다시 낼 수 있다
    return {"id": rid("add", b.key, op, k, sig), "k": "add", "op": op, "b": b.key, "key": k, "n": n, "w": why, "data": data, "cos": cos, "q": q, "url": url} | ({"sub": b.sub(k, data)} if b.sub else {})


def autos(st: dict, now: datetime) -> list[tuple]:
    """AI 없이 재는 점검 가운데 때가 된 것 — [(이름, 표, 줄을 내는 법)]."""
    from bot.ideas import rid
    last = st.get("at") if isinstance(st.get("at"), dict) else {}

    def go(b: Board) -> list[dict]:
        return [{"id": rid("add", b.key, r["op"], r["key"], ""), "k": "add", "b": b.key, "data": {}, "cos": [], "q": "", "url": "", **r} for r in b.auto(now)]
    return [(b.name, f"auto_{k}", lambda b=b: go(b)) for k, b in BOARDS.items() if b.auto and (not last.get(f"auto_{k}") or now - datetime.fromisoformat(last[f"auto_{k}"]) >= AUTO)]


def jobs(st: dict, now: datetime, get) -> list[tuple]:
    """이번에 물을 것 — `bot.ideas.find` 의 꼴 [(이름, 표, 질문, 만드는 법)]."""
    last = st.get("at") if isinstance(st.get("at"), dict) else {}
    due = sorted((k for k, b in BOARDS.items() if b.rule and (not last.get(f"ideas_{k}") or now - datetime.fromisoformat(last[f"ideas_{k}"]) >= EVERY)), key=lambda k: last.get(f"ideas_{k}", ""))
    tried = st.get("miss") if isinstance(st.get("miss"), dict) else {}
    due.sort(key=lambda k: tried.get(f"ideas_{k}", ""))          # 막힌 질문이 나머지 화면을 굶기지 않게 뒤로 보낸다
    out = []
    for k in due[:PER_RUN]:
        b = BOARDS[k]
        no = [f"{'빼기 ' if r.get('op') == 'drop' else ''}{r['n']}" for r in st["rows"] if r["k"] == "add" and r["b"] == k]
        out.append((b.name, f"ideas_{k}", prompt(b, now.strftime("%Y-%m-%d"), no[-60:]), lambda x, b=b: row(b, x, get)))
    return out


def later(key: str) -> None:
    """넣은 뒤 숫자를 받는 일은 뒤에서 — 화면은 먼저 그려졌다."""
    f = BOARDS[key].after
    if not f:
        return

    def go():
        try:
            f()
        except Exception:                                       # noqa: BLE001 — 못 받으면 정기 수집이 채운다
            log.exception("ideas: %s 숫자 받기 실패", key)
    threading.Thread(target=go, daemon=True, name=f"idea-{key}").start()

