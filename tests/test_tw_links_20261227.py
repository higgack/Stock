"""대만 월매출 › 한국·미국 연결 — 표의 짜임, 상관 재기, 화면. 네트워크 0."""
from __future__ import annotations

import math
import re

import pytest

from bot import tw_links as tl
from bot import tw_revenue as tr
from bot import tw_revenue_page as page
from bot.tw_supply import KO, OF, STAGES
from tests.test_tw_revenue_20261225 import _filled, _run, src  # noqa: F401 — 같은 자료·같은 화면 틀


def test_the_table_is_well_formed():
    keys = {s.key for s in STAGES}
    for x in tl.LINKS:
        assert x.src[1:] in keys if x.src[0] == "@" else x.src in OF or x.src in KO, x
        assert x.rel in tl.REL and x.name and x.what and (x.url.startswith("https://") or not x.url)
        assert x.url or x.rel == "r", f"거래 관계는 근거가 있어야 한다: {x}"
        assert re.fullmatch(r"\d{6}\.K[SQ]|[A-Z]{1,5}", x.tk)
    assert len({(x.src, x.rel, x.tk, x.what) for x in tl.LINKS}) == len(tl.LINKS) >= 150
    assert len({(x.tk, x.name) for x in tl.LINKS}) == len({x.tk for x in tl.LINKS})             # 한 종목에 이름 하나
    from bot.memory_cycle import item
    assert set(tl.PAIRS) <= keys and all(item(n) for v in tl.PAIRS.values() for n in v)
    assert OF["5274"].key == "fabless"


def _wave(shift: int, n: int = 80, amp: float = 30.0) -> dict[str, float]:
    return {tr.add_months("2020-01", i): amp * math.sin((i - shift) / 6) for i in range(n)}


@pytest.mark.parametrize("shift,lag", [(0, 0), (2, 2), (-1, -1)])
def test_the_lag_is_found(shift, lag):
    t = tl.together(_wave(0), _wave(shift), tr.add_months)
    assert t["lag"] == lag and t["r"] > .99 and t["n"] == tl.MONTHS and (t["r0"] < t["r"] or not lag)


def test_every_lag_uses_the_same_months():
    a, b = _wave(0, 45), _wave(0, 45)
    assert tl.together(a, b, tr.add_months)["n"] == 39                     # 앞뒤 석 달은 어긋남을 못 재므로 뺀다
    assert tl.together(_wave(0, 41), _wave(0, 41), tr.add_months) is None
    assert tl.together(a, {m: 5.0 for m in b}, tr.add_months) is None      # 움직이지 않는 계열은 잴 수 없다
    del b["2022-01"]
    assert tl.together(a, b, tr.add_months) is None


def _korea(monkeypatch):
    from trade import export_flow as ef
    con = ef.connect()
    from bot.memory_cycle import item
    with con:
        con.executemany("INSERT INTO item VALUES(?,?,?,?)", [(item("D램").hs[0], tr.add_months("2015-01", i), 1000 + int(300 * math.sin(i / 7)), 1) for i in range(143)])
    con.close()


def test_the_tab_lists_and_links(src, monkeypatch):  # noqa: F811
    _korea(monkeypatch)
    d = _filled(src)
    p = next(x for x in d["pr"] if x["k"] == "D램" and x["s"] == "mem")
    assert p["n"] == 60 and p["km"] == "2026-11" and -1 <= p["r0"] <= p["r"] <= 1
    o = _run(d, tail="tap('tab','link')")["#pane"]
    assert "한국 종목" in o and 'href="lookup/000660.KS"' in o and "근거 ↗" in o and "엔비디아" not in o
    row = re.search(r'<tr id="t-000660.KS">.*?</tr>', o)[0]
    assert "TSMC" in row and "난야" in row and "고객" in row and "지분·장기계약" in row
    y = {r[0]: r[8] for r in d["rows"]}
    assert f"+{y['2330']:.1f}%" in row and f"−{-y['2408']:.1f}%" in row
    assert "export_flow.html#item=8542321010" in o and "달로 쟀습니다" in o
    us = _run(d, tail="tap('tab','link');document.onclick({target:{closest:s=>s==='[data-seg] button'?{dataset:{v:'US'},parentNode:{dataset:{seg:'lk'}}}:null}})")["#pane"]
    assert "미국 종목" in us and "엔비디아" in us and "SK하이닉스" not in us
    used = {c for m in re.findall(r"""class=["']([a-zA-Z][\w \-]*)["']""", o) for c in m.split()}
    assert not {c for c in used if not re.search(rf"\.{re.escape(c)}(?![\w-])", page.CSS)}


def test_a_company_and_a_stage_name_the_stocks_to_look_at(src):  # noqa: F811
    d = _filled(src)
    assert d["pr"] == []                                                   # 한국 수출 자료가 없으면 비우고, 화면은 이유를 말한다
    assert "세 해를 넘으면" in _run(d, tail="tap('tab','link')")["#pane"]
    o = _run(d, page.api({"c": "2330"}), "#c=2330")["#main"]
    assert "이 매출로 볼 한국·미국 종목" in o and "엔비디아" in o and "삼성전자" in o and "삼성전기" not in o and "<!--near-->" not in o
    s = _run(d, page.api({"s": "mem"}), "#s=mem")["#main"]
    assert "샌디스크" in s and "(난야)" in s
    assert "이 매출로 볼" not in _run(d, page.api({"c": "1101"}), "#c=1101")["#main"]


def test_a_korean_name_can_be_searched(src):  # noqa: F811
    d = _filled(src)
    find = "const q=document.querySelector('#q');q.value='%s';q.L.input.call(q)"
    assert 'data-link="000660.KS"' in _run(d, tail=find % "하이닉스")["#hits"] and 'data-link="NVDA"' in _run(d, tail=find % "nvda")["#hits"]
    go = "global.history.replaceState=()=>{};document.getElementById=()=>null;document.onclick({target:{closest:s=>s==='[data-link]'?{dataset:{link:'NVDA'}}:null}})"
    assert "미국 종목" in _run(d, tail=go)["#pane"]


def test_a_broken_side_table_does_not_stop_the_page(src, monkeypatch):  # noqa: F811
    monkeypatch.setattr(tl, "pairs", lambda *_: 1 / 0)
    assert _filled(src)["pr"] == []


def test_check_judges_only_what_it_read(monkeypatch):
    from bot import chain_map, dart_client, tw_links_check
    monkeypatch.setattr(dart_client, "get_dart", lambda: None)

    def get(u):
        if "digitimes" in u:
            raise OSError("막힘")
        return "Nvidia Micron AWS Google SK hynix Nike SanDisk" + ("" if "taipeitimes" in u else " lululemon")
    monkeypatch.setattr(chain_map, "fetch", get)
    out = []
    assert tw_links_check.check(out.append) == 1
    assert sum(x.startswith("❌") for x in out) == 1 and "룰루레몬" in next(x for x in out if x.startswith("❌")) and any(x.startswith("❓") for x in out)


def test_a_company_written_two_ways_is_one_company(monkeypatch):
    """서버 점검이 LS ELECTRIC 을 '엘에스일렉트릭' 과 다른 회사로 적었다(2026-12-26)."""
    from bot import chain_map as cg
    from bot import dart_client, tw_links_check
    assert cg.same_co("LS ELECTRIC", "엘에스일렉트릭") and cg.same_co("SK하이닉스", "에스케이하이닉스") and cg.same_co("삼성SDI", "삼성에스디아이")
    assert not cg.same_co("LS ELECTRIC", "HD현대일렉트릭") and not cg.same_co("SK하이닉스", "삼성전자") and not cg.same_co("", "삼성전자")
    monkeypatch.setattr(cg, "fetch", lambda u: (_ for _ in ()).throw(OSError("막힘")))
    out = []

    class D:
        stock_code_to_name = staticmethod(lambda c: {"010120": "엘에스일렉트릭", "009150": "삼성전자"}.get(c))
    monkeypatch.setattr(dart_client, "get_dart", D)
    assert tw_links_check.check(out.append) == 1 and [x for x in out if x.startswith("❌")] == ["❌ 009150.KS 목록 삼성전기 ↔ DART 삼성전자"]
