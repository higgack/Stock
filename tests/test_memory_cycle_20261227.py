"""🔁 메모리 사이클 — 국면 판정, 지난 구간, 회사 숫자, 원천 결측, 알림, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bot import memory_cycle as mc
from bot import memory_cycle_page as page

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=mc.KST)


@pytest.fixture
def box(tmp_path, monkeypatch):
    from bot import tw_revenue as tr
    from trade import customs
    from trade import export_flow as ef
    monkeypatch.setattr(customs, "DEFAULT_DB", tmp_path / "none" / "customs.db")
    monkeypatch.setattr(mc, "db_path", lambda: tmp_path / "m.db")
    monkeypatch.setattr(tr, "db_path", lambda: tmp_path / "none" / "tw.db")                  # 앞 테스트가 만든 DB 를 읽지 않게
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "none" / "ef.db")
    return tmp_path


def _s(growth: dict[str, float], end="2026-11", n=30) -> dict[str, float]:
    """전년비를 정해 만든 월별 계열(기본 0%)."""
    out = {}
    for i in range(n, -1, -1):
        m = mc.back(end, i)
        out[m] = out.get(mc.back(m, 12), 100.0) * (1 + growth.get(m, 0) / 100)
    return out


def _g(late: float, early: float) -> dict[str, float]:
    return {mc.back("2026-11", i): late if i < 3 else early for i in range(6)}


@pytest.mark.parametrize("late,early,want", [(50, 20, "확장"), (21, 20, "확장"), (18, 20, "확장"), (10, 30, "둔화"), (-10, 5, "위축"), (-10, -11, "위축"), (-10, -30, "회복"), (0, -30, "회복"), (0, 0, "위축")])
def test_the_phase_is_height_and_direction(late, early, want):
    s = mc.signal(_s(_g(late, early)))
    assert s["p"] == want and s["ym"] == "2026-11" and s["y3"] == pytest.approx(late, abs=.1) and s["was"] == pytest.approx(early, abs=.1)


def test_a_missing_month_is_not_judged():
    s = _s(_g(50, 20))
    del s["2026-10"]
    assert mc.signal(s)["p"] == "" and mc.signal(s)["y3"] is None and mc.signal({}) is None


def test_past_upturns_are_counted_once():
    up = [f"2024-{m:02d}" for m in range(1, 13)]
    h = [[m, {"2024-05": 90, "2024-08": -1, "2024-09": -2}.get(m, 30), ""] for m in up] + [[f"2025-{m:02d}", -20, ""] for m in range(1, 7)] + [["2025-07", 10, ""], ["2025-08", -5, ""], ["2025-09", -5, ""], ["2025-10", -5, ""]] + [["2025-11", 12, ""], ["2025-12", 40, ""]]
    c = mc.cycles(h)
    assert [(x["start"], x["peak"], x["end"]) for x in c] == [("2024-01", "2024-05", "2024-12"), ("2025-11", "2025-12", "")]      # 두 달 끊김은 잇고, 한 달짜리는 뺀다
    assert c[0]["cut"] and not c[1]["cut"] and (c[0]["to_peak"], c[0]["after"], c[1]["after"]) == (4, 7, 0)


def test_the_verdict_needs_two_thirds():
    v = lambda **k: mc.verdict({p: k.get(p, 0) for p in mc.PHASES}, sum(k.values()))      # noqa: E731
    assert v(확장=6, 둔화=2) == "확장" and v(확장=5, 둔화=3) == "엇갈림" and v(둔화=4, 확장=2) == "둔화" and v(확장=3) == ""
    assert set(mc.MEAN) == {*mc.PHASES, "엇갈림", ""}


def _q(tk):
    if tk == "SNDK":
        raise LookupError("분기 실적 없음")
    margin = {"MU": (40, 50)}.get(tk, (50, 40))
    ends = ["2025-08", "2025-11", "2026-02", "2026-05", "2026-08"] if tk == "MU" else ["2025-09", "2025-12", "2026-03", "2026-06", "2026-09"]
    return [(e, e, 100.0 * (i + 1), (i + 1) * float(margin[0] if i == 4 else margin[1]), 80.0) for i, e in enumerate(ends)]


def test_company_phase_is_growth_and_margin(box):
    con = mc.connect()
    assert mc.pull(con, now=NOW, get=_q) == 5
    f = {x["t"]: x for x in mc.firms(con)}
    assert (f["000660.KS"]["y"], f["000660.KS"]["m"], f["000660.KS"]["pm"], f["000660.KS"]["p"]) == (400.0, 50.0, 40.0, "확장")
    assert f["MU"]["p"] == "둔화" and f["MU"]["y"] == 400.0                                 # 결산월이 달라도 1년 전 분기를 찾는다
    assert (f["000660.KS"]["inv"], f["000660.KS"]["pinv"], f["000660.KS"]["yinv"]) == (.16, .2, .8)
    assert "분기 실적 없음" in f["SNDK"]["why"] and "m" not in f["SNDK"]
    asked = []
    mc.pull(con, now=NOW + timedelta(days=2), get=lambda t: asked.append(t) or _q(t))
    assert asked == ["SNDK"]                                                                # 못 받은 회사만 이튿날 다시
    con.execute("DELETE FROM q WHERE tk='MU' AND e='2025-08'")
    assert next(x for x in mc.firms(con) if x["t"] == "MU")["p"] == ""
    con.close()


def _feed(monkeypatch, late=50, early=20):
    s = _s(_g(late, early), n=60)
    monkeypatch.setattr(mc, "exports", lambda: {n: {"usd": {k: v * 1e8 for k, v in s.items()}, "price": s} for _k, n in mc.EXPORTS})
    monkeypatch.setattr(mc, "taiwan", lambda: {"대만 메모리": s, "대만 후공정·테스트": s, "난야": s})
    monkeypatch.setattr(mc, "places", lambda: [{"n": "대만", "ym": "2026-11", "v": 7.9e9, "y": 182.1, "sh": 27.1, "was": 14.9}])
    monkeypatch.setattr(mc, "early", lambda: {"ym": "2026-12", "d": "1~20일", "v": 2.6e10, "y": 41.2})


def test_one_source_down_does_not_hide_the_rest(box, monkeypatch):
    _feed(monkeypatch)

    def dead():
        raise ValueError("깨짐")
    monkeypatch.setattr(mc, "taiwan", dead)
    monkeypatch.setattr(mc, "early", lambda: mc._ro(Path("/없는/파일")))
    d = mc.payload(NOW)
    assert d["n"] == 5 and d["of"] == mc.VOTES and d["verdict"] == "확장"
    assert any("대만 월매출: 읽지 못했습니다" in w for w in d["why"]) and any("잠정치: 아직 받아 둔" in w for w in d["why"])
    h = page.render(d)
    assert "대만 월매출: 읽지 못했습니다" in h and "8개 가운데 읽은 것 5개" in h


def test_every_vote_is_counted_when_all_sources_are_in(box, monkeypatch):
    _feed(monkeypatch)
    con = mc.connect()
    mc.pull(con, now=NOW, get=_q)
    con.close()
    d = mc.payload(NOW)
    assert d["n"] == d["of"] == sum(s["vote"] for s in d["sig"]) == 8 and d["cnt"]["확장"] == 7 and d["cnt"]["둔화"] == 1
    assert "삼성전자" not in [s["n"] for s in d["sig"]]


def test_an_alert_only_when_something_turns(box, monkeypatch):
    _feed(monkeypatch)
    a = mc.payload(NOW)
    t, m = mc.digest(a, "")
    assert t == "" and mc.digest(a, m) == ("", m)
    _feed(monkeypatch, 10, 40)
    b = mc.payload(NOW)
    t, m2 = mc.digest(b, m)
    assert "메모리 사이클 — 둔화" in t and "(전에는 확장)" in t and "D램 수출 단가: 확장 → <b>둔화</b>" in t and "후공정" not in t
    b2 = {**b, "sig": [s for s in b["sig"] if s["g"] != "대만"]}
    t, m3 = mc.digest(b2, m2)
    assert t == "" and json.loads(m3)["대만 메모리"] == "둔화"                                # 한 번 못 읽은 신호는 앞 값을 지킨다


def test_every_item_name_exists():
    assert all(mc.item(k).hs for k, _n in mc.EXPORTS)


def test_the_real_stores_are_read(box, monkeypatch, tmp_path):
    from bot import tw_revenue as tr
    from bot.tw_supply import STAGES
    from trade import customs
    from trade import customs_provisional as cp
    from trade import export_flow as ef
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "ef.db")
    monkeypatch.setattr(tr, "db_path", lambda: tmp_path / "tw.db")
    con = ef.connect()
    hs = mc.item("D램").hs[0]
    with con:
        for i in range(16):
            m = ef.add_months("2026-11", -i)
            con.execute("INSERT INTO item VALUES(?,?,?,?)", (hs, m, 2000 if i < 12 else 1000, 10))
            con.executemany("INSERT INTO country VALUES(?,?,?,?,?)", [(hs, m, "TW", 1500 if i < 12 else 250, 1), (hs, m, "CN", 500 if i < 12 else 750, 1)])
        con.execute("INSERT INTO country_name VALUES('TW','대만')")
    monkeypatch.setattr(ef, "latest", lambda c: "2026-11")
    con.close()
    x = mc.exports()["D램"]
    assert x["usd"]["2026-11"] == 2000 and x["price"]["2026-11"] == 200.0 and mc.exports()["SSD"] == {"usd": {}, "price": {}}
    p = mc.places()
    assert (p[0]["n"], p[0]["y"], p[0]["sh"], p[0]["was"]) == ("대만", 500.0, 75.0, 25.0)
    con = tr.connect()
    codes = next(s.codes for s in STAGES if s.key == "mem")
    with con:
        for c in codes:
            for m in ("2025-11", "2026-10", "2026-11"):
                if not (m == "2026-11" and c == codes[0]):
                    con.execute("INSERT INTO rev VALUES(?,?,100,'o')", (c, m))
            con.execute("INSERT INTO seen VALUES(?,?,'')", (c, "2026-11"))
    con.close()
    t = mc.taiwan()
    assert "2026-11" in t["대만 메모리"] and "2026-11" not in t["난야"] and t["난야"]["2026-10"] == 100
    monkeypatch.setattr(customs, "DEFAULT_DB", tmp_path / "customs.db")
    with pytest.raises(FileNotFoundError):
        mc.early()
    (tmp_path / "customs.db").touch()
    row = lambda ym, d, v: {"ym": ym, "decile": d, "amt": [9e9, v, *[0] * 9]}               # noqa: E731
    monkeypatch.setattr(cp, "load_rows", lambda c: {"exp_item": [row("2026-11", "FULL", 300), row("2025-11", "FULL", 100), row("2026-12", "D1", 80), row("2026-12", "D2", 200), row("2025-12", "D2", 100)]})
    assert mc.early() == {"ym": "2026-12", "d": "1~20일", "v": 200, "y": 100.0}              # 작년 같은 날까지와 견준다
    monkeypatch.setattr(cp, "load_rows", lambda c: {"exp_item": [row("2026-12", "D2", 200), row("2025-12", "FULL", 100)]})
    assert mc.early() is None


def test_the_page_works(box, monkeypatch, tmp_path):
    empty = page.render(mc.payload(NOW))
    assert "판정 보류" in empty and "None" not in empty and len(re.findall(r"<p class=.warn.>[^<]*아직 받아 둔 자료가 없습니다", empty)) == 4
    _feed(monkeypatch)
    con = mc.connect()
    mc.pull(con, now=NOW, get=_q)
    con.close()
    h = page.render(mc.payload(NOW))
    assert "None" not in h and "26년 12월 1~20일" in h and "지난 사이클과 견주기" in h and "D램이 가는 나라" in h and "href='lookup/000660.KS'" in h
    if not shutil.which("node"):
        pytest.skip("node 없음")
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    (tmp_path / "t.js").write_text("""
var L={},ch={clientWidth:800,firstChild:{},getBoundingClientRect:function(){return {left:0,width:800}}},rd={},document={getElementById:function(i){return {data:{textContent:%s},ch:ch,rd:rd}[i]},addEventListener:function(k,f){L[k]=f},querySelectorAll:function(){return []}},window={addEventListener:function(){}};
%s
var a=rd.innerHTML;L.click({target:{closest:function(){return {getAttribute:function(){return '2'}}}}});var b=rd.innerHTML;ch.firstChild.onpointermove({clientX:44});console.log(JSON.stringify([a,b,rd.innerHTML,ch.innerHTML]));""" % (json.dumps(data), page.JS), encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    a, b, c, svg = json.loads(r.stdout)
    assert "D램 수출 단가" in a and "+50.0%" in a and "확장" in a and "낸드 수출 단가" in b and "2026년 11월" in b and "2026년 11월" not in c and 'class="b-확장"' in svg


def test_it_has_its_own_service():
    s = open("deploy/memory-cycle.service", encoding="utf-8").read()
    assert re.findall(r"^ExecStart=(-?)\S+ -m (\S+) --sync$", s, re.M) == [("", "bot.memory_cycle")]
    assert "memory_cycle" not in open("deploy/consumer-growth.service", encoding="utf-8").read()
    from bot import data_digest as dg
    assert "mc" in dg.KINDS
