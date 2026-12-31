"""🆕 넣을까요? — 새 업종·새 분야·설명 바꾸기를 묻고 화면에서 넣고 뺀다(사용자 2026-12-31). 네트워크·AI 0."""
import copy
import json
import re
from datetime import timedelta

import pytest

from bot import chain_map as cm
from bot import ideas, industry as ind, industry_page, lab
from bot import lab_custom as lc

NOW = ideas.now_kst().replace(hour=8)
QUOTE = "Data center liquid cooling revenue tripled in 2026, the company said."
PAGE = ("본문입니다. " * 60) + QUOTE + " 우리 회사는 2026년 매출이 늘었습니다."
CAT = {"emoji": "🧊", "title": "액체냉각", "lead": "냉각수 분배 장치를 만드는 곳이 돈을 벌고 있습니다.", "fact": "누가 먼저 양산하나", "what": "냉각 장치 수주, 새 공장", "words": ["액체냉각", "액침", "liquid cooling", "CDU", "cold plate"],
       "parts": [{"k": k, "n": n, "w": "열을 옮기는 장치를 만든다.", "t": "수주가 늘어나는지 볼 것.", "words": ["냉각"]} for k, n in (("cdu", "분배 장치"), ("plate", "냉각판"), ("pump", "펌프"), ("fluid", "냉각액"))],
       "bands": [["장치", ["cdu", "plate", "pump"]]], "cos": [{"tk": f"AB{c}", "n": f"회사{c}", "en": f"Alpha{c} Cooling", "p": ["cdu", "zz"], "w": "장치"} for c in "CDEFGHIJ"] + [{"tk": "WRONG", "n": "틀린회사", "en": "Beta Motors", "p": ["pump"], "w": ""}, {"tk": "000660.KS", "n": "없는회사", "en": "Nope", "p": ["pump"], "w": ""}]}


def universe(mk):
    return {**{f"AB{c}": (f"Alpha{c} Cooling Inc", "", None, "") for c in "CDEFGHIJ"}, "WRONG": ("Gamma Foods Inc", "", None, "")} if mk == "US" else {}


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(ideas, "path", lambda: tmp_path / "ideas.json")
    monkeypatch.setattr(lc, "path", lambda: tmp_path / "lab.json")
    monkeypatch.setattr(cm.Chain, "db_path", lambda s: tmp_path / (s.T.key + ".db"))
    monkeypatch.setattr(cm.Chain, "num_path", lambda s: tmp_path / "num.db")
    monkeypatch.setattr(ind.IndustryChain, "num_path", lambda s: tmp_path / "num.db")
    monkeypatch.setattr(cm.Chain, "taiwan", lambda s: {})
    from bot import ideas_more
    monkeypatch.setattr(ideas_more, "jobs", lambda st, now, get: [])        # 목록 화면들의 질문은 test_ideas_more 가 본다
    yield tmp_path
    monkeypatch.undo()
    ind.refresh()


def _put(**r):
    with ideas.edit() as d:
        d["rows"].append({"st": "open", "at": "2026-12-31T08:00", "w": "까닭입니다", "q": QUOTE, "url": "https://e.x/a", **r})


def test_a_new_industry_goes_from_question_to_page_and_back(home):
    _put(id="i1", k="industry", n="액체냉각", cos=[{"tk": "ABC", "n": "회사C"}])
    drew = []
    assert ideas.decide({"id": "i1", "do": "yes"}, start=False)["wait"] == "i1" and ideas.jobs()["run"] == ["i1"]
    with pytest.raises(ValueError, match="만드는 중"):
        ideas.decide({"id": "i1", "do": "no"}, start=False)
    n0 = len(ind.ALL)
    ideas.build(ideas.rows()[0], ai=lambda p, s: ("답 " + json.dumps(CAT, ensure_ascii=False), "", "Claude"), universe=universe, draw=lambda k: drew.append(k), num=lambda tk: ("26.3Q", 1.0, "USD", 10.0, "x"))
    r = ideas.rows()[0]
    assert r["st"] == "yes" and "틀린회사" in r["say"] and "없는회사" in r["say"] and len(r["cat"]["cos"]) == 8 and drew == [("industry",)] * 2      # 이름과 코드가 함께 맞은 곳만
    key = r["cat"]["key"]
    c = ind.ALL[key]
    assert len(ind.ALL) == n0 + 1 and [ind.scan_day(ind.ALL[k]) for k in ind.ORDER] == [d for d in range(1, 7) for _ in range(4)] and ind.scan_day(c) == 1
    d = c.payload()
    assert d["cos"][0]["num"][3] == 10.0 and d["cos"][0]["p"] == ["cdu"] and ind.due(c, NOW)
    h = industry_page.render_one(c, d, None, None)
    assert "액체냉각" in h and '"그 밖에",["fluid"]' in h and c.T.about.search("new CDU line") and not c.T.about.search("acdux")
    assert c.contract is not None and any(y.key == key for y in __import__("bot.industry_catalog", fromlist=["x"]).industries())
    assert ideas.decide({"id": "i1", "do": "undo"}, draw=lambda k: None)["ok"]
    ind.refresh()
    assert key not in ind.ALL and ideas.rows()[0]["st"] == "open"


def test_a_catalog_that_does_not_check_out_is_not_added(home):
    _put(id="i1", k="industry", n="액체냉각", cos=[])
    ideas.decide({"id": "i1", "do": "yes"}, start=False)
    asked = []
    bad = copy.deepcopy(CAT)
    bad["cos"] = bad["cos"][5:]
    ideas.build(ideas.rows()[0], ai=lambda p, s: asked.append(p) or (json.dumps(bad), "", "Claude"), universe=universe, draw=lambda k: None)
    r = ideas.rows()[0]
    assert r["st"] == "open" and "3곳뿐" in r["why"] and "cat" not in r and len(asked) == 2 and "검사에서 걸렸습니다" in asked[1]
    assert "넣지 못했습니다" in ideas.panel("industry")


def test_a_field_found_by_the_weekly_scan_can_be_kept_or_dropped(home):
    c = ind.ALL["parts"]
    con = c.connect()
    co = c.COS[0]
    for i, k in enumerate(("new:마이크로LED", "new:이상한것")):
        cl = cm.Claim(co.tk, k, "고객", "plan", NOW.strftime("%Y-%m"), "글", f"https://e.x/{i}")
        con.execute("INSERT INTO claim VALUES(?,?,?,?)", (cm.cid(cl), json.dumps({"c": list(cl), "co": [co.tk, co.name, co.en, list(co.parts), co.what], "pw": "초소형 LED"}), "q", NOW.isoformat()))
    con.commit()
    con.close()
    assert [x["n"] for x in c.payload()["new"]] == ["마이크로LED", "이상한것"] or [x["n"] for x in c.payload()["new"]] == ["이상한것", "마이크로LED"]
    drew = []
    for key, do in (("new:마이크로LED", "yes"), ("new:이상한것", "no")):
        assert ideas.decide({"kind": "part", "uid": "ind_parts", "key": key, "do": do}, draw=drew.append)["ok"]
    assert drew == [("industry", "lab")] * 2
    d = c.payload()
    assert d["new"] == [] and d["parts"][-1]["n"] == "마이크로LED" and not any("new:이상한것" in x["p"] for x in d["cos"])
    assert '"새로 넣은 분야",["new:마이크로LED"]' in industry_page.render_one(c, d, None, None)
    p = c.scan_prompt([], "2026-12-31")
    assert "다시 내지 마십시오): 이상한것" in p
    maps = {"parts": (d, c.stage, "ind_parts.html", c.T)}
    assert [x["n"] for x in lab.unseen(maps)] == ["마이크로LED"]                             # 정식 분야가 되어도 모형은 아직 없다
    assert ideas.decide({"kind": "lab", "uid": "parts", "key": "new:마이크로LED", "do": "no"}, draw=drew.append)["ok"] and lab.unseen(maps) == []
    with pytest.raises(ValueError, match="찾지 못했습니다"):
        ideas.decide({"kind": "part", "uid": "ind_parts", "key": "new:없음", "do": "yes"})
    h = ideas.panel("industry")
    assert "지난 결정 2건" in h and "되돌리기" in h and "지난 결정 1건" in ideas.panel("lab")


def test_a_changed_sentence_replaces_only_what_it_was_written_against(home):
    us = ideas.units()
    uid = "lab:hbm"
    old = us[uid][1]["joint.w"]
    _put(id="t1", k="text", uid=uid, slot="joint.w", n="실험실 HBM", old=old, new="층 사이를 하이브리드 본딩으로 붙이는 제품이 나왔다.")
    _put(id="t2", k="text", uid=uid, slot="step0", n="실험실 HBM", old="옛 글", new="적용되면 안 되는 글")
    _put(id="t3", k="text", uid="ind_logi", slot="par.t", n="물류", old=us["ind_logi"][1]["par.t"], new="새 지켜볼 것 문장입니다.")
    joint = lambda: next(p for p in next(s for s in lab.payload() if s["id"] == "hbm")["parts"] if p["k"] == "joint")["w"]      # noqa: E731
    assert joint() == old
    drew = []
    for i in ("t1", "t2", "t3"):
        ideas.decide({"id": i, "do": "yes"}, draw=drew.append)
    assert drew == [("lab",), ("lab",), ("industry",)] and joint().startswith("층 사이를 하이브리드")
    assert "적용되면" not in json.dumps(lab.payload(), ensure_ascii=False)                       # 코드의 글이 그 사이 바뀌었으면 코드가 이긴다
    assert ind.ALL["logi"].payload()["parts"][0]["t"] == "새 지켜볼 것 문장입니다."
    ideas.decide({"id": "t1", "do": "undo"}, draw=drew.append)
    assert joint() == old


def test_finding_keeps_only_what_the_source_says(home):
    seen = []

    def ask(p, label):
        seen.append(label)
        if label == "ideas_new":
            ok = {"kind": "industry", "name": "액체냉각", "why": "데이터센터 열 때문에 급히 커졌습니다.", "cos": [{"tk": "VRT", "name": "버티브"}, {"tk": "ABC", "name": "가"}, {"tk": "3324.TWO", "name": "나"}], "quote": QUOTE, "url": "https://e.x/a"}
            return json.dumps([ok, ok | {"name": "물류·철도"}, ok | {"name": "지어낸것", "quote": "이 문장은 원문 어디에도 없는 문장입니다 정말로"}, ok | {"kind": "model", "name": "냉각판"}, ok | {"name": "회사없음", "cos": []}]), "", "Claude"
        uid = re.search(r"\[(lab:\w+|ind_\w+|\w+)\]", p)[1]
        slot, old = next(iter(ideas.units()[uid][1].items()))
        base = {"uid": uid, "slot": slot, "new": "2026년 매출이 늘었다는 새 설명 글입니다.", "why": "세대가 바뀌었습니다", "quote": QUOTE, "url": "https://e.x/a"}
        return json.dumps([base, base | {"slot": "없는자리"}, base | {"new": "매출이 7777억원으로 늘었다는 설명입니다."}, base | {"new": old}]), "", "Claude"
    out = []
    assert ideas.find(now=NOW, ask=ask, get=lambda u: PAGE, draw=lambda ks: None, out=out.append) == 3
    assert sorted((r["k"], r["n"]) for r in ideas.rows() if r["k"] != "text") == [("industry", "액체냉각"), ("model", "냉각판")] and seen == ["ideas_text", "ideas_new"]
    assert ideas.find(now=NOW + timedelta(days=1), ask=ask, get=lambda u: PAGE, draw=lambda ks: None, out=out.append) == 0 and len(seen) == 2       # 주 한 번
    text, mark = ideas.digest("")
    assert "3건" in text and "산업분석" in text and "실험실" in text and ideas.digest(mark)[0] == ""
    assert len(ideas.load()["seen"]) == ideas.UNITS and [x["n"] for x in lab._ideas()] == ["냉각판"]
    first = set(ideas.load()["seen"])
    ideas.find(now=NOW + timedelta(days=7), ask=ask, get=lambda u: PAGE, draw=lambda ks: None, out=out.append)
    assert len(set(ideas.load()["seen"]) - first) == ideas.UNITS                                                              # 다음 주에는 안 본 화면부터


def test_a_blocked_question_is_asked_again_alone(home):
    n = []

    def ask(p, label):
        n.append(label)
        return ("[]", "", "Claude") if label == "ideas_new" else ("", "한도", "")
    ideas.find(now=NOW, ask=ask, draw=lambda ks: None, out=lambda s: None)
    ideas.find(now=NOW + timedelta(hours=6), ask=ask, draw=lambda ks: None, out=lambda s: None)
    assert n == ["ideas_text", "ideas_new", "ideas_text"] and "한도" in ideas.load()["said"]


def test_a_model_idea_is_drawn_without_a_field_of_its_own(home):
    _put(id="m1", k="model", n="냉각판", cos=[{"tk": "VRT", "n": "버티브"}])
    x = lab.find_new("idea", "m1")
    from tests.test_lab_custom_20261231 import GOOD, _maps
    d = copy.deepcopy(GOOD)
    d["parts"]["chip"]["r"] = []
    s = lc.check(d, x, _maps())
    assert s["n"] == "냉각판" and "꼭 넣습니다" not in lc.prompt_of(x, _maps())
    assert lab.unseen({}) == [x]
    lc._save([{"id": s["id"], "mk": "idea", "k": "m1", "n": "냉각판", "status": "done", "at": "2026-12-31T08:00:00+09:00", "done": "2026-12-31", "engine": "Claude", "scene": s}])
    assert lab.unseen({}) == [] and lab.find_new("idea", "m1")


def test_a_broken_record_does_not_blank_the_pages_or_get_overwritten(home):
    ideas.path().write_text("{", encoding="utf-8")
    assert ideas.rows() == [] and ideas.fixes() == {} and "읽지 못했습니다" in ideas.panel("industry") and ideas.industries() == []
    with pytest.raises(ValueError):
        ideas.decide({"id": "x", "do": "yes"})
    assert ideas.path().read_text() == "{"


def test_the_box_escapes_and_the_server_answers(home):
    import io
    from types import SimpleNamespace
    from bot.dashboard_server import DashboardHandler as H
    h = ideas.panel("ai", [{"uid": "ai1", "key": "new:<b>", "n": "<b>x", "w": "'><i>"}])
    assert "<b>x" not in h and "넣을까요? 1건" in h and "data-key='new:&lt;b&gt;'" in h

    def call(cmd, body=b""):
        out = []
        H._handle_idea(SimpleNamespace(command=cmd, headers={"Content-Length": str(len(body))}, rfile=io.BytesIO(body), _reply_json=lambda c, d: out.append((c, d))))
        return out[0]
    assert call("GET") == (200, {"ok": True, "run": []}) and call("POST", b'{"id":"zz","do":"yes"}')[0] == 400 and call("POST", b'{"id":"zz","do":"rm"}')[0] == 400 and call("POST", b"[]")[0] == 400
