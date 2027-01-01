"""🎂 AI 5단 — 층 목록, 층별 공시 분류, 층 비교, 설비투자, 이어 하기, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import ai_stack as st
from bot import ai_stack_page as page
from bot import chain_map as cm
from bot import chain_page as cp
from bot import consumer_growth as cg
from bot.ai_layers import BY_NO, LAYERS
from bot.humanoid_catalog import RANK

NOW = datetime(2026, 12, 28, 7, 30, tzinfo=cm.KST)


@pytest.fixture
def box(tmp_path, monkeypatch):
    for no, c in st.CHAINS.items():
        monkeypatch.setattr(c, "db_path", lambda no=no: tmp_path / f"{no}.db")
        monkeypatch.setattr(c, "num_path", lambda: tmp_path / "num.db")
        monkeypatch.setattr(c, "taiwan", lambda: {})
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "none.db")
    return tmp_path


def _dead(u):
    raise cm.Unreadable("HTTP 403")


def _run(box, **k):
    got = []
    a = {"ask": lambda p, **kw: ("[]", "", ""), "get": _dead, "num": lambda t: ("2026-09", 1.0, "USD", 10.0, "Yahoo"), "items": [], "cap": lambda t: [["2025-09-30", 1.0], ["2026-09-30", 2.0]], "now": NOW, "out": got.append}
    st.sync(**{**a, **k})
    return got


def _nums(vals: dict[str, float]):
    con = st.CHAINS[1].num_connect()
    with con:
        con.executemany("INSERT OR REPLACE INTO num VALUES(?,?,?,?,?,?,'','x')", [(t, "26.3Q", 1.0, "KRW", v, "DART") for t, v in vals.items()])
    con.close()


def test_every_layer_is_complete():
    assert [y.no for y in LAYERS] == [1, 2, 3, 4, 5] and len({y.topic.db for y in LAYERS}) == len({y.topic.key for y in LAYERS}) == 5
    for y in LAYERS:
        t = y.topic
        keys = [p.key for p in t.parts]
        by = {c.tk: c for c in t.cos}
        assert len(by) == len(t.cos) and len(set(keys)) == len(keys)
        assert sorted(k for _n, ks in y.bands for k in ks.split()) == sorted(keys)                     # 그림이 분야를 빠짐없이 한 번씩
        assert all(c.parts and set(c.parts) <= set(keys) and c.what for c in t.cos) and {p for c in t.cos for p in c.parts} == set(keys)
        for c in t.claims:
            assert c.part in by[c.tk].parts and RANK[c.stage] and c.url.startswith("https://") and re.fullmatch(r"202[56]-\d\d", c.ym) and c.text.endswith("."), c
        assert len({cm.cid(c) for c in t.claims}) == len(t.claims)
        assert {k for k, _p in t.kinds} <= set(keys)
        assert sum(c.tk.endswith((".KS", ".KQ")) for c in t.cos) >= 10 and sum("." not in c.tk for c in t.cos) >= 10
    assert any(k == "agw" for p in BY_NO[5].topic.parts for k in [p.key]) and BY_NO[5].bands[0][0] == "AI 에이전트"


def test_the_same_company_has_one_name():
    seen: dict[str, str] = {}
    for y in LAYERS:
        for c in y.topic.cos:
            assert seen.setdefault(c.tk, c.name) == c.name, c.tk


def test_the_prompt_has_no_unfilled_slot():
    for c in st.CHAINS.values():
        s = c.scan_prompt(list(c.CLAIMS), "2026-12-28")
        assert "self." not in s and not re.search(r"\{[A-Za-z_.]+\}", s) and c.T.skip in s and c.T.what in s
        assert all(cm.cid(x) in s for x in c.CLAIMS) and c.T.short in c.SYSTEM


def _doc(name, code, who="미국 회사"):
    return {"rcept_no": "20261227000001", "report_nm": "단일판매ㆍ공급계약체결", "stock_code": code, "corp_name": "회사", "date": "20261227", "detail": [f"계약: {name}", f"계약상대: {who}", "계약금액: 100억원"]}


def test_a_contract_lands_on_the_right_layer():
    kind = lambda no, *a: (st.CHAINS[no].contract(_doc(*a)) or {}).get("kind")           # noqa: E731
    part = lambda no, *a: st.CHAINS[no].contract(_doc(*a))["part"]                       # noqa: E731
    trafo = ("북미 데이터센터용 초고압 변압기 공급", "298040")
    assert [kind(n, *trafo) for n in (1, 3)] == ["order", None] and part(1, *trafo) == "trafo"
    assert kind(1, "초고압 변압기 공급", "298040") == "rb" and kind(1, "초고압 변압기 공급", "000001") is None      # 용도 미상은 목록 회사만
    cool = ("AI 데이터센터 냉각 칠러 공급", "066570")
    assert [kind(n, *cool) for n in (1, 3)] == [None, "order"] and part(3, *cool) == "cool"
    assert kind(2, "HBM 제조용 열압착 본더", "042700") == "order" and part(2, "HBM 제조용 열압착 본더", "042700") == "bond" and kind(2, "반도체 제조장비", "084370") == "rb"
    assert kind(5, "AI 에이전트 기반 구매 시스템 구축", "058970") == "order" and kind(4, "초거대 언어모델 구축", "304100") == "order"


def test_a_vague_contract_does_not_raise_the_stage(box):
    c = st.CHAINS[1]
    con = c.connect()
    c.pull_dart(con, now=NOW, items=[_doc("초고압 변압기 공급", "033100")])
    r = next(x for x in c.payload(NOW)["cos"] if x["t"] == "033100.KQ")
    assert r["s"] == "" and r["c"][0]["s"] == "rb"
    assert c.contracts(con)[0]["at"] and c.digest(con, "0")[0] == ""                                                   # 용도 미상은 알리지 않는다
    con.close()


def test_the_middle_needs_five_companies():
    row = lambda y, m="US": {"m": m, "num": ["", 0, "", y, ""] if y != "x" else None}    # noqa: E731
    assert st.pulse([row(v) for v in (1, 2, 30, 40)]) == {"n": 4, "when": "", "med": None, "hot": None}
    d = st.pulse([row(v) for v in (1, 2, 30, 40, 20, None, "x")] + [row(-50, "KR")])
    assert d == {"n": 6, "when": "", "med": 11.0, "hot": 50}
    assert st.pulse([row(v) for v in (1, 2, 30, 40, 20)] + [row(-50, "KR")], "US")["med"] == 20


def test_flow_compares_only_the_same_crowd(box):
    kr = [c.tk for c in BY_NO[2].topic.cos][:20]
    _nums({t: 10.0 for t in kr})
    st.overview(NOW - timedelta(days=35), save=True)
    st.overview(NOW - timedelta(days=7), save=True)
    _nums({t: 30.0 for t in kr})
    r = {x["no"]: x for x in st.overview(NOW)[0]["rows"]}[2]
    assert r["was"] == [(NOW - timedelta(days=35)).strftime("%Y-%m-%d"), 10.0] and r["all"]["med"] == 30.0      # 한 주 전 값과 견주지 않는다
    assert "4주 새 가장 빨라진 층" not in page._verdict([r])                              # 층이 셋은 돼야 말한다
    _nums({c.tk: 30.0 for c in BY_NO[2].topic.cos})
    assert {x["no"]: x for x in st.overview(NOW)[0]["rows"]}[2]["was"] is None            # 회사 수가 크게 달라졌다


def test_capex_compares_the_same_quarter_and_companies(box):
    con = st.CHAINS[1].num_connect()
    data = {"MSFT": [["2025-09-30", 10.0], ["2025-12-31", 99.0], ["2026-09-30", 15.0]], "META": [["2025-12-31", 40.0], ["2026-09-30", 100.0]]}

    def get(t):
        if t not in data:
            raise LookupError("없음")
        return data[t]
    assert st.pull_capex(con, now=NOW, get=get) == 2 and st.pull_capex(con, now=NOW + timedelta(hours=6), get=get) == 0
    c = st.capex(con)
    con.close()
    assert [(r["t"], r["v"], r["y"]) for r in c["rows"]] == [("META", 100.0, None), ("MSFT", 15.0, 50.0)]
    assert (c["sum"], c["y"], c["n"]) == (15.0, 50.0, 1)                                  # 1년 전이 없는 회사는 합계에서 뺀다


def test_one_broken_layer_does_not_stop_the_rest(box, monkeypatch):
    monkeypatch.setattr(st.CHAINS[2], "sync", lambda **k: 1 / 0)
    asked, drawn = [], []
    got = _run(box, ask=lambda p, **k: (asked.append(k["label"]), ("[]", "", ""))[1], redraw=lambda: drawn.append(1))
    assert asked == ["ai1_scan", "ai3_scan", "ai4_scan", "ai5_scan"] and len(drawn) == 5
    assert "2층 — 실패(로그 참고)" in got and got[-1].startswith("설비투자 20곳")


def test_shared_companies_are_asked_once(box):
    asked = []
    _run(box, num=lambda t: (asked.append(t), ("2026-09", 1.0, "USD", 10.0, "Yahoo"))[1])
    assert len(asked) == len(set(asked)) and {"NVDA", "MSFT", "035420.KS"} <= set(asked)
    assert not [t for t in asked if t.endswith((".TW", ".TWO"))]                          # 대만은 월매출을 쓴다


def test_the_afternoon_only_finishes_what_failed(box):
    asked = []

    def ask(p, **k):
        asked.append(k["label"])
        return ("[]", "", "") if len(asked) <= 2 else ("", "구독 한도가 찼습니다", "")
    _run(box, ask=ask)
    assert len(asked) == 5
    nums = []
    _run(box, now=NOW + timedelta(hours=6), ask=lambda p, **k: (asked.append(k["label"]), ("[]", "", ""))[1], num=lambda t: nums.append(t) or 1 / 0)
    assert asked[5:] == ["ai3_scan", "ai4_scan", "ai5_scan"] and nums == []
    _run(box, now=NOW + timedelta(days=7), ask=lambda p, **k: (asked.append(k["label"]), ("[]", "", ""))[1])
    assert len(asked) == 13


def test_gemini_steps_in_only_in_the_afternoon(box):
    seen = []
    _run(box, ask=lambda p, **k: seen.append(k["backup"]) or ("", "구독 한도가 찼습니다", ""))
    assert seen == [False] * 5 and "다음 자동 실행에서 다시" in st.CHAINS[1].payload(NOW)["scan"]
    _run(box, now=NOW + timedelta(hours=6), ask=lambda p, **k: seen.append(k["backup"]) or ("[]", "", "Gemini"))
    assert seen[5:] == [True] * 5 and "Gemini 가 대신" in st.CHAINS[1].payload(NOW)["scan"]


def test_the_backup_order_and_cost_tag(monkeypatch, tmp_path):
    from pathlib import Path

    from bot import claude_sub, expert_view, usage_tracker
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    got = {"c": [], "g": []}
    claude = {"r": ("[]", "", "sonnet")}
    monkeypatch.setattr(claude_sub, "ready", lambda: True)
    monkeypatch.setattr(claude_sub, "ask", lambda p, **k: got["c"].append(k) or claude["r"])
    monkeypatch.setattr(expert_view, "call_ai", lambda p, **k: got["g"].append(k) or ("```json\n[]\n```", ""))
    ask = lambda b: cm.ask_ai("p", system="s", label="x", backup=b)                       # noqa: E731
    assert ask(True) == ("[]", "", "Claude") and got["g"] == [] and got["c"][0]["models"] == ("sonnet",) and got["c"][0]["search"] is True
    claude["r"] = ("", "한도", "")
    assert ask(False) == ("", "한도", "") and got["g"] == []
    assert ask(True)[2] == "Gemini" and got["g"][0]["search"] is True and got["g"][0]["subsystem"] in usage_tracker.AUX_COST_SUBSYSTEMS
    claude["r"] = ("표로 정리했습니다", "", "sonnet")                                       # 답이 깨져도 백업
    assert ask(True)[2] == "Gemini"
    monkeypatch.setattr(expert_view, "call_ai", lambda p, **k: ("", "AI 거절"))
    t, why, by = ask(True)
    assert (t, by) == ("", "") and "Claude:" in why and "AI 거절" in why
    monkeypatch.setattr(claude_sub, "ready", lambda: False)
    assert "연결이 없음" in ask(False)[1]


def test_a_temporary_search_address_is_resolved(monkeypatch):
    import requests

    class R:
        headers = {"location": "https://news.example/1"}

        def close(self):
            pass
    monkeypatch.setattr(cm, "_public", lambda u: None)
    monkeypatch.setattr(requests, "get", lambda u, **k: R())
    tmp = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"
    assert cm.landing(tmp) == "https://news.example/1" and cm.landing("https://a.example/2") == "https://a.example/2"
    q = "효성중공업은 AI 데이터센터 변압기 공급 계약을 맺었다고 밝혔다."
    x = {"tk": "298040.KS", "part": "trafo", "who": "고객", "stage": "order", "ym": "2026-12", "text": "AI 데이터센터 변압기 계약.", "quote": q, "url": tmp}
    asked = []
    c, _q, _co = st.CHAINS[1].accept(x, get=lambda u: asked.append(u) or q + " 본문을 채우는 문장입니다." * 40, now=NOW)
    assert c.url == "https://news.example/1" and asked == [c.url]                          # 끊길 주소를 근거로 남기지 않는다
    monkeypatch.setattr(R, "headers", {})
    with pytest.raises(cm.Unreadable):
        cm.landing(tmp)


def test_numbers_are_checked_against_korean_pages(box, capsys):
    pad = "본문을 채우는 문장입니다. " * 40
    assert cm.lost_numbers("3,865억원 계약. 2028년 8월까지.", pad + "3865억원 규모, 2028년") == []
    assert cm.lost_numbers("3,865억원 계약.", pad + "3,685억원") == ["3865"] and cm.lost_numbers("293억 달러", "orders of $29.3 billion " * 40) == []
    c = st.CHAINS[1]
    con = c.connect()
    c.verify(con, now=NOW, get=lambda u: pad + "효성중공업 AI 데이터센터 변압기 3,685억원 2028년 2029년", until=9e18)
    con.close()
    r = next(x for x in c.payload(NOW)["cos"] if x["t"] == "298040.KS")
    assert r["c"] and r["c"][0]["ok"] == 1                                                 # 화면에서 빼지는 않는다
    c.check(out=print)
    assert "숫자 확인 필요 — 효성중공업 · 원문에 없는 숫자: 3865" in capsys.readouterr().out


def test_a_code_pointing_at_another_company_is_reported(monkeypatch):
    import bot.dart_client as dc
    from types import SimpleNamespace
    monkeypatch.setattr(dc, "get_dart", lambda: SimpleNamespace(stock_code_to_name=lambda c: {"298040": "효성중공업", "267260": "에이치디현대일렉트릭", "010120": "다른회사"}.get(c)))
    w = st.CHAINS[1].wrong_names()
    assert len(w) == 1 and "LS일렉트릭 ↔ DART 다른회사" in w[0]


def test_the_archive_is_read_once_for_all_layers(box, monkeypatch):
    import bot.dart_feed as df
    days = []
    monkeypatch.setattr(df, "load_all_archives", lambda n: days.append(n) or {"d": [_doc("데이터센터용 변압기 공급", "298040")]})
    _run(box, items=None)
    _run(box, items=None, now=NOW + timedelta(days=7))
    assert days == [400, 30]
    c = st.CHAINS[1]
    con = c.connect()
    assert len(c.contracts(con)) == 1
    con.close()


def test_the_digest_is_one_message_and_remembers_each_layer(box):
    assert st.digest("")[0] == ""                                                        # 첫 실행은 알리지 않는다
    _t, mark = st.digest("")
    assert set(json.loads(mark)) == {"1", "2", "3", "4", "5"}
    for no, tk in ((1, "298040.KS"), (5, "CRM")):
        c = st.CHAINS[no]
        con = c.connect()
        with con:
            for i in range(6):
                con.execute("INSERT INTO claim VALUES(?,?,?,?)", (f"{no}{i}", json.dumps({"c": [tk, c.BY_TK[tk].parts[0], "고객", "order", "2026-12", f"새 계약 {i}.", f"https://a.example/{no}{i}", ""], "co": [tk, "이름", "", [c.BY_TK[tk].parts[0]], ""]}), "q", "2026-12-28T07:40"))
        con.close()
    text, m2 = st.digest(mark)
    assert text.count("\n• ") == 8 and text.count("그 밖에 2건") == 2 and "1층" in text and "5층" in text and "2층" not in text and len(text) < 4096
    assert st.digest(m2) == ("", m2) and st.digest("깨진 표시")[0] == ""


def test_a_long_digest_fits_one_message(box):
    mark = st.digest("")[1]
    for c in st.CHAINS.values():
        con, co = c.connect(), c.COS[0]
        with con:
            for i in range(4):
                con.execute("INSERT INTO claim VALUES(?,?,?,?)", (str(i), json.dumps({"c": [co.tk, co.parts[0], "고객", "order", "2026-12", "가" * 220, f"https://a.example/{i}", ""], "co": [co.tk, co.name, "", list(co.parts), ""]}), "q", "2026-12-28T07:40"))
        con.close()
    t = st.digest(mark)[0]
    assert len(t) < 4096 and t.endswith("나머지는 화면에 있습니다.</i>")


def test_the_overview_says_what_it_has(box):
    d, _p = st.overview(NOW)
    h = page.render(d)
    assert "첫 자동 갱신은 월요일 07:30" in h and "5층 — 아직 조사하지 않았습니다" in h
    assert "아직 모으는 중" in h and "아직 받지 못했습니다" in h and "None" not in h
    for i, y in enumerate(LAYERS):
        _nums({c.tk: 10.0 * (i + 1) for c in y.topic.cos})
    h = page.render(st.overview(NOW)[0])
    assert "가장 빨리 느는 층은" in h and all(f"href='ai_layer{n}.html'" in h for n in range(1, 6)) and "href='humanoid.html'" in h
    assert h.index("class='no'>5<") < h.index("class='no'>1<")                            # 5층이 위
    news = {r["no"]: r["news"] for r in st.overview(NOW)[0]["rows"]}
    assert all(1 <= len(v) <= 4 and all(cm.market(x["t"]) in ("KR", "US") for x in v) for v in news.values())


def test_the_front_page_news_is_korea_and_us_only(box):
    c = st.CHAINS[2]
    con = c.connect()
    with con:
        con.execute("INSERT INTO claim VALUES('x',?,'q','2026-12-28T07:40')", (json.dumps({"c": ["2330.TW", "fab", "고객", "sales", "2026-12", "새 소식.", "https://a.example/1", ""], "co": ["2330.TW", "TSMC", "", ["fab"], ""]}),))
    con.close()
    d, pay = st.overview(NOW)
    assert any(x["x"] == "새 소식." for r in pay[2]["cos"] for x in r["c"]) and "새 소식." not in page.render(d)


def test_revenue_is_kept_in_one_place():
    from bot.humanoid import MAP
    assert len({c.num_path() for c in (MAP, *st.CHAINS.values())}) == 1 and len({c.db_path() for c in (MAP, *st.CHAINS.values())}) == 6


def test_the_layer_page_works(box, tmp_path):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    y = BY_NO[5]
    h = cp.render(st.CHAINS[5].payload(NOW), y.topic, sub="s", market=y.market, hint="h", nav=page.nav(5), lead=y.lead, bands=y.bands)
    assert "휴머노이드 계약은" not in h and "{" not in cp.GUIDE.format(short="a", unit="b", rb="c", n=1, word="d") and "class=on>5층" in h
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    (tmp_path / "t.js").write_text("""
var L={},E={},document={getElementById:function(){return {textContent:%s}},addEventListener:function(k,f){L[k]=f},querySelector:function(s){return E[s]||(E[s]={innerHTML:'',value:'',addEventListener:function(k,f){L[s+k]=f}})}};
var window={addEventListener:function(){},scrollTo:function(){}},location={hash:''};
%s
function hit(a,v){L.click({target:{closest:function(){return {tagName:'BUTTON',hasAttribute:function(x){return x===a},getAttribute:function(x){return x==='data-v'?v:v}}}}});return E['#main'].innerHTML}
var o={home:E['#main'].innerHTML,agw:hit('data-p','agw'),co:hit('data-t','co')};
location.hash='#c=058970.KQ';route();o.one=E['#main'].innerHTML;console.log(JSON.stringify(o));""" % (json.dumps(data), cp.JS), encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["home"].count('<g class="h') == len(y.topic.parts) and all(n in o["home"] for n, _k in y.bands) and "분야별" in o["home"]
    assert "엠로" in o["agw"] and "모든 분야" in o["agw"] and "유럽" in o["co"] and "GS칼텍스" in o["one"] and "맡는 분야" in o["one"]


def test_the_pages_exist_before_the_first_monday(box, tmp_path, monkeypatch):
    from bot import dashboard as db
    from bot.humanoid import MAP
    monkeypatch.setattr(MAP, "db_path", lambda: tmp_path / "h.db")
    monkeypatch.setattr(MAP, "num_path", lambda: tmp_path / "num.db")
    from bot import memory_cycle as mc
    monkeypatch.setattr(db, "ARCHIVE_ROOT", tmp_path / "a")
    monkeypatch.setattr(mc, "db_path", lambda: tmp_path / "m.db")
    from bot.industry import IndustryChain
    from bot.industry_catalog import industries
    monkeypatch.setattr(IndustryChain, "db_path", lambda s: tmp_path / (s.T.key + ".db"))
    monkeypatch.setattr(IndustryChain, "num_path", lambda s: tmp_path / "ind_num.db")
    d = mc.payload(NOW)
    monkeypatch.setattr(mc, "payload", lambda now=None: d)
    assert page.regenerate_all() == 12 + len(industries()) and page.regenerate_all() == 0
    assert {p.name for p in (tmp_path / "a").glob("*.html")} == {"industry.html", *(y.page for y in industries()), "humanoid.html", "memory_cycle.html", "agents.html", "lab.html", "ask.html", "ai_stack.html", *(f"ai_layer{n}.html" for n in range(1, 6))}
    s = open("bot/telegram_bot.py", encoding="utf-8").read()
    assert s.index("startup: watchlist.html regenerated") < s.index("regenerate_chain_pages())") < s.index("startup: reddit_insider.html regenerated")


def test_the_weekly_run_covers_both():
    s = open("deploy/humanoid.service", encoding="utf-8").read()
    assert re.findall(r"^ExecStart=(-?)\S+ -m (\S+) --sync$", s, re.M) == [("-", "bot.humanoid"), ("-", "bot.ai_stack"), ("", "bot.agents")]     # 휴머노이드가 실패해도 5단은 돈다
    from bot import data_digest as dg
    assert "ai" in dg.KINDS


def test_part_codes_are_collected_but_stay_out_of_the_consumer_average(tmp_path, monkeypatch):
    from bot import consumer_trends as ct
    from bot.trend_catalog import BY_HS
    monkeypatch.setattr(ct, "db_path", lambda: tmp_path / "t.db")
    con = ct.connect()
    hs = {h for y in LAYERS for p in y.topic.parts for h in p.hs}
    assert hs <= set(ct.codes(con)) and not hs & set(BY_HS)
    con.close()


def test_every_page_in_the_group_shows_the_same_tabs(tmp_path, monkeypatch):
    """메인에는 AI 5단 하나 — 어느 화면에 있든 나머지로 바로 갈 수 있다."""
    import re
    from bot import ai_stack_page as sp
    from bot import chain_page as cp
    got = {}
    monkeypatch.setattr(cp, "save", lambda p, t: got.__setitem__(p, t) or True)
    sp.regenerate_all()
    got = {p: h for p, h in got.items() if not p.startswith("ind") and p not in ("ask.html", "lab.html")}      # 🏭 산업분석·🧪 실험실·💬 자료 질문은 메인에 따로 있다
    assert set(got) == {p for p, _n in cp.TABS}
    for p, h in got.items():
        bar = re.search(r"<div class='lay'>(.*?)</div>", h, re.S)[1]
        assert re.findall(r"href='([^']+)'", bar) == [q for q, _n in cp.TABS] and f"<a href='{p}' class=on>" in bar and bar.count("class=on") == 1, p


def test_the_bar_compares_speed_and_a_shrinking_layer_is_empty(box):
    """막대 뜻을 화면이 말하고, 매출이 준 층은 는 층처럼 차 있지 않다(사용자 2026-12-27 "게이지는 뭘 말하는거야")."""
    d = st.overview(NOW)[0]
    for r, v in zip(d["rows"], (17.4, 45.4, -45.4, None, 22.7)):
        r["all"] = {**r["all"], "med": v}
    h = page.render(d)
    assert re.findall(r"<i style='width:(\d+)%'>", h) == ["50", "0", "0", "100", "38"]      # 5층이 위
    assert "막대 = 매출이 느는 속도 비교" in h
