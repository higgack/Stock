"""🆕 넣을까요? — 목록으로 도는 일곱 화면(사용자 2026-12-31 "나머지 대시보드들도 같은거 최대한 적용하고"). 네트워크·AI 0."""
import json
import re
from datetime import timedelta

import pytest

from bot import compare_page, compare_sets, consumer_trends as ct, ideas, ideas_more as im, memory_cycle as mc, supply_chain_tracker as sc
from bot import expert_view as ev, trend_catalog as cat, tw_links as tl, tw_revenue as tr, tw_supply as ts
from trade import export_catalog as ec

NOW = ideas.now_kst().replace(hour=8)
QUOTE = "Kioxia started trading on the Tokyo Stock Exchange and doubled its output."
PAGE = "본문입니다. " * 60 + QUOTE
BOOK = {"JP": {"285A.T": "Kioxia Holdings Corp", "6857.T": "Advantest Corp"}, "US": {"NVDA": "NVIDIA Corp", "AMD": "Advanced Micro Devices", "MU": "Micron Technology", "CELH": "Celsius Holdings", "BRCB": "Black Rifle Coffee"},
        "KR": {"005930": "삼성전자", "000660": "SK하이닉스", "003230": "삼양식품"}}
CO = {"NVDA": ("엔비디아", "NVIDIA"), "AMD": ("AMD", "Advanced Micro Devices"), "MU": ("마이크론", "Micron"), "285A.T": ("키옥시아", "Kioxia"), "BRCB": ("블랙라이플커피", "Black Rifle Coffee"),
      "000660.KS": ("SK하이닉스", "SK hynix"), "003230.KS": ("삼양식품", "Samyang Foods")}


def cos(*tks):
    return [{"tk": t, "name": CO[t][0], "en": CO[t][1], "w": "하는 일"} for t in tks]


def _refresh():
    for m in (cat, ts, tl, ev, sc, ec, mc):
        m.refresh()


@pytest.fixture
def home(tmp_path, monkeypatch):
    import bot.quarter_report as qr
    monkeypatch.setattr(ideas, "path", lambda: tmp_path / "ideas.json")
    monkeypatch.setattr(ct, "db_path", lambda: tmp_path / "ct.db")
    monkeypatch.setattr(qr, "universe", lambda mk: {t: (n, "", None, "") for t, n in BOOK.get(mk, {}).items()})
    monkeypatch.setattr(tr, "connect", lambda *a: type("C", (), {"close": lambda s: None})())
    monkeypatch.setattr(tr, "load", lambda con: ({"2330": {}, "9999": {}, "3324": {}}, {}))
    monkeypatch.setattr(mc, "quarters", lambda tk: [("2026-09", "26.3Q", 1.0, 1.0, 1.0)] * 6)
    yield tmp_path
    monkeypatch.undo()
    _refresh()


ADD = {
    "compare": {"name": "메모리 새판", "group": "반도체", "cos": cos("000660.KS", "MU", "285A.T")},
    "trend": {"trend": "energy", "cos": cos("BRCB")},
    "tw": {"code": "2330", "tw": "TSMC", "rel": "c", "what": "AI 칩 위탁생산", "cos": cos("AMD")},
    "expert": {"name": "레이 달리오", "region": "GL", "aliases": ["레이 달리오", "Ray Dalio"], "role": "브리지워터 창업자", "identity": "Ray Dalio — founder of Bridgewater. 본인이 쓴 글만 본인 말이다.", "yt": ["Ray Dalio interview", "레이 달리오 인터뷰"], "news": ["Ray Dalio"], "web": ["Ray Dalio latest", "레이 달리오 최근 발언"]},
    "supply": {"bucket": "semis", "ko": ["유리기판"], "en": ["glass substrate", "HBM"]},
    "export": {"name": "문어", "sector": "식품", "hs": ["0307.51"], "cos": cos("003230.KS", "NVDA")},
    "memory": {"cos": cos("285A.T")}}


def _has(b):
    return {"compare": lambda: any(n == "메모리 새판" and t == "000660.KS MU 285A.T" for g, xs in compare_sets.groups() if g == "반도체" for n, t in xs), "trend": lambda: "BRCB" in {c[1] for c in cat.BY_KEY["energy"].cos},
            "tw": lambda: any(x.src == "2330" and x.tk == "AMD" for x in tl.LINKS), "expert": lambda: any(x["name"] == "레이 달리오" for x in ev.EXPERTS), "supply": lambda: "유리기판" in next(x for x in sc.BUCKETS if x["key"] == "semis")["ko"],
            "export": lambda: "문어" in ec.BY_NAME and ec.BY_NAME["문어"].companies == ("삼양식품",), "memory": lambda: ("285A.T", "키옥시아", "하는 일") in mc.FIRMS}[b]()


@pytest.mark.parametrize("b", list(ADD))
def test_each_board_adds_and_takes_back(home, b):
    r = im.row(im.BOARDS[b], {"op": "add", "why": "최근 크게 커져 넣을 만합니다.", "quote": QUOTE, "url": "https://e.x/a", **ADD[b]}, lambda u: PAGE)
    with ideas.edit() as d:
        d["rows"].append(r | {"st": "open", "at": "2027-01-01T08:00"})
    _refresh()
    assert not _has(b) and "넣을까요? 1건" in ideas.panel(b)
    drew = []

    def draw(ks):
        drew.append(ks)
        _refresh()
    im_later, im.later = im.later, lambda k: drew.append(k)
    try:
        ideas.decide({"id": r["id"], "do": "yes"}, draw=draw)
    finally:
        im.later = im_later
    assert _has(b) and drew == [(b,), b] and "지난 결정 1건" in ideas.panel(b)
    ideas.decide({"id": r["id"], "do": "undo"}, draw=draw)
    assert not _has(b)
    with pytest.raises(ValueError):                                                          # 원문에 없는 문장은 묻지 않는다
        im.row(im.BOARDS[b], {"op": "add", "why": "최근 크게 커져 넣을 만합니다.", "quote": "이 문장은 원문 어디에도 없는 문장입니다", "url": "https://e.x/a", **ADD[b]}, lambda u: PAGE)


@pytest.mark.parametrize("b,bad", [
    ("compare", {"group": "없는 분류"}), ("compare", {"cos": cos("MU", "AMD")}), ("compare", {"cos": [*cos("MU", "AMD", "NVDA")[:2], {"tk": "NVDA", "name": "인텔", "en": "Intel"}]}),
    ("trend", {"trend": "없는유행"}), ("trend", {"cos": cos("MU", "AMD")}), ("tw", {"code": "1234"}), ("tw", {"rel": "z"}), ("tw", {"cos": cos("285A.T")}), ("tw", {"cos": cos("NVDA")}), ("tw", {"stage": "fab"}),
    ("expert", {"aliases": ["Ray Dalio"]}), ("expert", {"aliases": ["레이 달리오"]}), ("expert", {"name": "하워드 막스"}), ("supply", {"ko": ["HBM"], "en": []}), ("supply", {"bucket": "", "name": "우주", "ko": ["위성"]}),
    ("export", {"hs": ["9999999999"]}), ("export", {"hs": ["8542"]}), ("export", {"hs": ["030751", "03075110"]}), ("export", {"name": "D램"}), ("memory", {"cos": cos("MU")}), ("memory", {"cos": []})])
def test_what_does_not_check_out_is_never_asked(home, b, bad):
    with pytest.raises(ValueError):
        im.BOARDS[b].make({**ADD[b], **bad})


def test_a_memory_firm_without_numbers_is_not_asked(home, monkeypatch):
    def no(tk):
        raise LookupError("없음")
    monkeypatch.setattr(mc, "quarters", no)
    with pytest.raises(ValueError, match="분기 숫자"):
        im.BOARDS["memory"].make(ADD["memory"])


def test_dropping_what_is_no_longer_true(home):
    for b, k in (("compare", "극장"), ("tw", "2330|c|NVDA"), ("memory", "2344.TW"), ("trend", "energy/CELH")):
        r = im.row(im.BOARDS[b], {"op": "drop", "key": k, "why": "사업을 접어 더는 맞지 않습니다.", "quote": QUOTE, "url": "https://e.x/a"}, lambda u: PAGE)
        with ideas.edit() as d:
            d["rows"].append(r | {"st": "open", "at": "2027-01-01T08:00"})
        assert "빼기</button>" in ideas.panel(b) and "그대로 두기" in ideas.panel(b)
        ideas.decide({"id": r["id"], "do": "yes"}, draw=lambda ks: None)
        assert "· 뺌" in ideas.panel(b)
    _refresh()
    assert "극장" not in {n for _g, xs in compare_sets.groups() for n, _t in xs} and not any(tl.key_of(x) == "2330|c|NVDA" for x in tl.LINKS)
    assert "2344.TW" not in {f[0] for f in mc.FIRMS} and "CELH" not in {c[1] for c in cat.BY_KEY["energy"].cos}
    for b, k in (("supply", "semis"), ("tw", "단계 fab"), ("memory", "없음")):
        with pytest.raises(ValueError, match="뺄 수 없는"):
            im.row(im.BOARDS[b], {"op": "drop", "key": k, "why": "사업을 접어 더는 맞지 않습니다.", "quote": QUOTE, "url": "https://e.x/a"}, lambda u: PAGE)


def test_a_set_with_the_same_name_is_rebuilt_in_place(home):
    before = [n for _g, xs in compare_sets.groups() for n, _t in xs]
    k, _n, d, _c = im.BOARDS["compare"].make({**ADD["compare"], "name": "메모리"})
    with ideas.edit() as f:
        f["rows"].append({"id": "a", "k": "add", "op": "add", "b": "compare", "key": k, "n": "묶음", "w": "", "data": d, "st": "yes", "at": "2027-01-01T08:00"})
    assert [n for _g, xs in compare_sets.groups() for n, _t in xs] == before and dict(compare_sets.groups()[0][1])["메모리"] == "000660.KS MU 285A.T"
    h = compare_page.render()
    assert '["메모리", "000660.KS MU 285A.T"]' in h
    sets = json.loads(re.search(r"SETS=(\[\[.*?\]\]),ROWS", h)[1])
    assert all(sets[int(i)][0] == n for i, n in re.findall(r"data-sets='(\d+)'>([^<]+)</button>", h))


def test_a_taiwan_company_joins_a_stage(home):
    k, n, d, _c = im.BOARDS["tw"].make({"code": "9999", "tw": "새회사", "stage": "cooling"})
    with ideas.edit() as f:
        f["rows"].append({"id": "a", "k": "add", "op": "add", "b": "tw", "key": k, "n": n, "w": "", "data": d, "st": "yes", "at": "2027-01-01T08:00", "url": ""})
    _refresh()
    assert ts.OF["9999"].key == "cooling" and "냉각" in n


def test_a_new_supply_bucket_shows_and_its_records_hide_when_taken_back(home):
    k, _n, d, _c = im.BOARDS["supply"].make({"name": "우주·위성", "ko": [f"낱말{i}" for i in range(7)], "en": [f"word{i}" for i in range(7)], "codes": ["ITAR"], "watch": ["FCC", "NASA"]})
    row = {"id": "a", "k": "add", "op": "add", "b": "supply", "key": k, "n": "x", "w": "", "data": d, "st": "yes", "at": "2027-01-01T08:00"}
    with ideas.edit() as f:
        f["rows"].append(row)
    _refresh()
    today = sc.today_kst()
    st = {"events": [{"date": today.isoformat(), "bucket": k, "type": sc.TYPES[0], "title": "위성소식", "source": "s", "summary": ""}], "cliffs": [], "watching": ""}
    assert "위성소식" in sc.render_page(st, today) and "우주·위성" in sc.build_prompt(st, today)[0] and k in sc.empty_buckets({"events": []})
    with ideas.edit() as f:
        f["rows"][0]["st"] = "open"
    _refresh()
    assert "위성소식" not in sc.render_page(st, today)


def test_a_found_trend_is_kept_or_dropped_from_the_page(home):
    con = ct.connect()
    for n, url in (("퍼퓸 레이어링", "https://a.x/1"), ("이상한 유행", "https://a.x/2")):
        con.execute("INSERT INTO cand VALUES(?,?,?)", (n, json.dumps({"name": n, "trait": "특징입니다", "risk": "주의입니다", "hs": ["330300"], "cos": [["셀시어스", "CELH", "음료"], ["모르는곳", "ZZZZ", "x"]], "url": [url, "https://b.x/1"]}, ensure_ascii=False), "2026-12-30"))
    con.commit()
    con.close()
    for n, do in (("퍼퓸 레이어링", "yes"), ("이상한 유행", "no")):
        ideas.decide({"kind": "trend", "uid": "trend", "key": n, "do": do}, draw=lambda ks: _refresh())
    d = ct.payload()
    t = next(t for t in d["tr"] if t["n"] == "퍼퓸 레이어링")
    assert d["cand"] == [] and t["g"] == "새로 넣은 유행" and [c[1] for c in t["cos"]] == ["CELH"]
    p = ct.scan_prompt([], "2027-01-01")
    assert "퍼퓸 레이어링" in p and "이상한 유행" in p
    assert "모르는곳(ZZZZ)" in next(r for r in ideas.rows() if r["n"] == "퍼퓸 레이어링")["say"]
    from bot.consumer_growth_page import _box
    assert "넣을까요? 0건" in _box({"T": {"cand": []}})


def test_two_boards_a_run_and_a_blocked_one_does_not_starve_the_rest(home, monkeypatch):
    monkeypatch.setattr(ideas, "units", lambda: {})
    asked, drew = [], []

    def ask(p, label):
        asked.append(label)
        return ("", "한도", "") if label == "ideas_compare" else ("[]", "", "Claude")
    monkeypatch.setattr(im, "autos", lambda st, now: [])          # AI 없이 재는 점검은 test_ideas_data 가 본다
    for i in range(6):
        ideas.find(now=NOW + timedelta(days=i), ask=ask, draw=drew.append, out=lambda s: None)
    more = [a for a in asked if a not in ("ideas_text", "ideas_new")]
    ai = {k for k, b in im.BOARDS.items() if b.rule}
    assert set(more) == {f"ideas_{k}" for k in ai} and "eu" not in ai and more[:2] == ["ideas_compare", "ideas_trend"] and more.count("ideas_trend") == 1 and 2 <= more.count("ideas_compare") <= 4
    assert {k for ks in drew for k in ks} == ai and "다시 합니다" not in ideas.panel("tw") and NOW.strftime("%Y-%m-%d") in ideas.panel("trend")
    n = len(asked)
    ideas.find(now=NOW + timedelta(days=15), ask=ask, draw=lambda ks: None, out=lambda s: None)
    assert "ideas_trend" in asked[n:]


def test_an_adopted_sentence_becomes_the_text_the_next_question_shows(home):
    t = cat._BASE[0]
    us = {f"trend:{t.key}": ("소비 트렌드", {"risk": t.risk})}
    fx = {(f"trend:{t.key}", "risk"): (t.risk, "바꿔 끼운 글입니다.")}
    x = {"uid": f"trend:{t.key}", "slot": "risk", "new": "한 번 더 바꾼 글입니다.", "why": "사실이 다시 바뀌었습니다", "quote": QUOTE, "url": "https://e.x/a"}
    r = ideas.text_row(x, us, lambda u: PAGE, fx)
    assert r["old"] == t.risk and r["was"] == "바꿔 끼운 글입니다." and ideas._board(r) == "trend" and "지금: 바꿔 끼운 글입니다." in ideas._row(r | {"st": "open", "at": "2027-01-01T08:00"})
    with pytest.raises(ValueError):
        ideas.text_row(x | {"new": "바꿔 끼운 글입니다."}, us, lambda u: PAGE, fx)
    with ideas.edit() as d:
        d["rows"].append(r | {"st": "yes", "at": "2027-01-01T08:00"})
    _refresh()
    assert cat.TRENDS[0].risk == "한 번 더 바꾼 글입니다."


def test_the_export_page_calls_the_api_one_folder_up():
    assert "fetch('../api/'+u" in ideas.panel("export", up="../") and "fetch('api/'+u" in ideas.panel("tw")


def test_every_board_page_carries_the_box(home, monkeypatch):
    from bot import consumer_growth_page as cg, expert_view_page as xp, memory_cycle_page as mp, tw_revenue_page as tp
    from trade import export_flow as ef, export_flow_page as ep
    monkeypatch.setattr(ef, "db_path", lambda: home / "ef.db")
    from bot import consumer_growth
    monkeypatch.setattr(consumer_growth, "db_path", lambda: home / "cg.db")
    con = ef.connect()
    pages = {"compare": compare_page.render(), "expert": xp.render_page({x["key"]: {"evidence": [], "videos": {}, "filing": None, "views": [], "runs": []} for x in ev.EXPERTS}, NOW), "supply": sc.render_page({"events": [], "cliffs": []}, sc.today_kst()),
             "memory": mp.render(mc.payload()), "trend": cg.render({"rows": [], "T": {"cand": []}, "lands": {}}), "export": ep.render(con),
             "tw": tp.render({"ym": "", "at": "", "ln": [], "bad": []})}
    con.close()
    from bot import ideas_data
    assert set(pages) | set(ideas_data.PAGES) == set(im.BOARDS)     # 나머지 아홉 화면은 test_ideas_data 가 본다
    for k, h in pages.items():
        assert h.count("id='ideas'") == 1 and ".idea button" in h and im.BOARDS[k].note in h, k
