"""🧪 실험실 — 새 분야를 화면에서 3D 모형으로 넣기(사용자 2026-12-31)."""
import copy
import json
import shutil
import subprocess
from datetime import timedelta
from types import SimpleNamespace

import pytest

from bot import lab, lab_custom as lc
from bot import lab_page as page

KEY = "new:마이크로LED"
GOOD = {"grp": "전자·통신", "lead": "빨강·초록·파랑의 아주 작은 LED 칩을 유리판에 옮겨 붙여 스스로 빛을 냅니다.", "parts": {
    "chip": {"n": "마이크로LED 칩", "w": "머리카락보다 작은 LED 칩. 하나하나가 화면의 점이 된다.", "t": "칩을 옮겨 붙이는 속도가 빨라지는지.", "r": ["m:" + KEY]},
    "glass": {"n": "유리 기판", "w": "칩을 받치고 전기 신호를 나르는 판.", "t": "큰 화면을 이어 붙일 때 이음매가 보이는지.", "r": ["m:a=가,없는회사", "m:zz", "z:a"]},
    "cover": {"n": "덮개 유리", "w": "칩을 덮어 먼지와 물기를 막는다.", "t": "두께가 얇아지는지.", "r": []}},
    "obj": [{"k": "glass", "g": "box", "p": [0, 0, 0], "s": [14, .6, 9], "c": "GLASS"}]
    + [{"k": "chip", "g": "box", "p": [dx, .6, 0], "s": [.3, .25, .3], "c": c, "rep": [8, 12, 1.6, .7], "e": [0, 2.4, 0]} for dx, c in ((-.5, "HOT"), (0, "GREEN"), (.5, "DIE"))]
    + [{"k": "cover", "g": "box", "p": [0, 1.4, 0], "s": [14, .4, 9], "c": "#dfe3e8", "o": .3, "e": [0, 5, 0]}, {"k": "glass", "g": "cyl", "p": [6.6, .5, 4], "s": [.3, .4, .3], "c": "CU", "o": 1}],
    "src": [["ams 설명", "https://e.x/a"], ["열리지 않음", "https://e.x/b"], ["나쁜 주소", "javascript:alert(1)"]]}


def _maps(new=True):
    co = lambda t, *ps: {"t": t, "n": t, "m": "KR", "p": list(ps), "s": "", "num": None, "c": []}      # noqa: E731
    d = {"parts": [{"k": "a", "n": "에이", "w": "일", "t": "볼 것"}], "new": [{"k": KEY, "n": "마이크로LED", "w": "초소형 칩"}] if new else [], "cos": [co("가", "a"), co("나", KEY)]}
    return {"m": (d, str, "ind.html", SimpleNamespace(short="산업", cos=()))}


X = {"mk": "m", "k": KEY, "n": "마이크로LED", "w": "초소형 칩", "cos": ["나"]}


def _get(u):
    if u.endswith("/b"):
        raise ValueError("닫힘")
    return "x" * 500


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "path", lambda: tmp_path / "lab.json")
    monkeypatch.setattr(lc, "_redraw", lambda: None)
    monkeypatch.setattr(lab, "sources", lambda: {"m": 1})
    monkeypatch.setattr(lab, "maps_of", lambda src: _maps())
    return tmp_path


def test_from_the_button_to_the_page(home, monkeypatch):
    monkeypatch.setattr(lc, "draw", lambda x, maps, real=lc.draw: real(x, maps, ai=lambda p, s: ("설명입니다 " + json.dumps(GOOD, ensure_ascii=False), "", "Claude"), get=_get))
    r = lc.make("m", KEY, start=False)
    assert r["ok"] and lc.api_list()["jobs"][0]["st"] == "running" and "만드는 중" in lc.make("m", KEY, start=False)["error"]
    lc.work(r["id"], X)
    row = lc.load()[0]
    assert (row["status"], row["engine"]) == ("done", "Claude") and row["scene"]["src"] == [["ams 설명", "https://e.x/a"]]        # 못 연 문서·이상한 주소는 근거로 싣지 않는다
    assert row["scene"]["parts"]["glass"][2] == ["m:a=가"]                                                                    # 자료에 없는 회사·분야는 뺀다
    monkeypatch.setattr(lab, "SCENES", ())
    s = lab.payload(_maps())[0]
    ps = {p["k"]: p for p in s["parts"]}
    assert [c["n"] for c in ps["chip"]["cos"]] == ["나"] and [c["n"] for c in ps["glass"]["cos"]] == ["가"] and ps["cover"]["of"] == 0 and ps["cover"]["watch"] and s["ai"].endswith("Claude")
    assert lab.unseen(_maps()) == [] and lab.find_new("m", KEY)["n"] == "마이크로LED"                                           # 넣은 것은 새 분야 목록에서 빠지고, 다시 그리기는 된다
    assert lab.payload(_maps(new=False))[0]["parts"][0]["of"] == 0                                                            # 조사 자료에서 사라져도 화면은 그린다
    assert lc.remove(r["id"])["ok"] and not lc.load() and not lc.remove(r["id"])["ok"] and lab.unseen(_maps())


def test_a_failed_redraw_keeps_the_model_and_says_why(home, monkeypatch):
    lc._save([{"id": lc.ident("m", KEY), "mk": "m", "k": KEY, "n": "마이크로LED", "status": "done", "at": lc.now_kst().isoformat(), "done": "2026-12-31T10:00:00+09:00", "engine": "Claude", "scene": {"id": "c1", "parts": {}}}])
    monkeypatch.setattr(lc, "ask", lambda p, s: ("", "한도", ""))
    monkeypatch.setattr(lc.draw, "__defaults__", (lc.ask, None))
    r = lc.make("m", KEY, start=False)
    lc.work(r["id"], X)
    j = lc.api_list()["jobs"][0]
    assert j["st"] == "fail" and "한도" in j["why"] and j["has"] and lc.scenes()
    rows = lc.load()
    rows[0] |= {"status": "running", "at": (lc.now_kst() - lc.STALE - timedelta(minutes=1)).isoformat()}
    lc._save(rows)
    assert lc.api_list()["jobs"][0]["st"] == "stop" and lc.make("m", KEY, start=False)["ok"]                                  # 서버가 다시 시작돼 멈춘 것은 다시 누를 수 있다
    assert not lc.make("m", "new:없음", start=False)["ok"] and not lc.make("없음", KEY, start=False)["ok"]


def test_a_broken_answer_is_fixed_once_with_the_reason():
    bad, seen = copy.deepcopy(GOOD), []
    bad["obj"][1]["g"] = "torus"

    def ai(p, search):
        seen.append((p, search))
        return json.dumps(bad if len(seen) == 1 else GOOD), "", "Claude"
    s, _who = lc.draw(X, _maps(), ai=ai, get=_get)
    assert s["id"] == lc.ident("m", KEY) and [q[1] for q in seen] == [True, False] and "torus" in seen[1][0].split("앞서 낸 답")[1] and "모르는 모양" in seen[1][0]
    assert f"m:{KEY}" in seen[0][0] and "m:a 산업 에이 — 가" in seen[0][0]


@pytest.mark.parametrize("cut,why", [
    (lambda d: d["obj"][0].update(p=[0, float("inf"), 0]), "숫자"), (lambda d: d["obj"][0].update(c="red;}</style>"), "모르는 색"), (lambda d: d["obj"][0].update(k="x"), "parts 에"),
    (lambda d: d["obj"][1].update(rep=[60, 60, 1, 1]), "400"), (lambda d: d["obj"][4].update(k="glass"), "물체가 없는 부품: cover"), (lambda d: d["parts"]["chip"].update(r=[]), "가 있어야"),
    (lambda d: d.update(lead=""), "lead"), (lambda d: d["parts"].pop("chip"), "3~14"), (lambda d: [o.pop("e", 0) for o in d["obj"]], "펼치기")])
def test_what_the_page_cannot_draw_is_refused(cut, why):
    d = copy.deepcopy(GOOD)
    cut(d)
    with pytest.raises(ValueError, match=why):
        lc.check(d, X, _maps())


def test_the_example_in_the_question_passes_our_own_check():
    d = lc.read(lc._example())
    next(iter(d["parts"].values()))["r"].append("m:" + KEY)
    assert lc.check(d, X, _maps())["obj"] and lc._example().count('"g"') > 10


def test_the_server_answers_the_three_calls(home, monkeypatch):
    import io
    from bot.dashboard_server import DashboardHandler as H
    monkeypatch.setattr(lc, "make", lambda mk, k: {"ok": True, "id": f"{mk}|{k}"})

    def call(cmd, path, body=b""):
        out = []
        h = SimpleNamespace(command=cmd, path=path, headers={"Content-Length": str(len(body))}, rfile=io.BytesIO(body), _reply_json=lambda c, d: out.append((c, d)))
        H._handle_lab(h)
        return out[0]
    assert call("GET", "/api/lab_jobs") == (200, {"ok": True, "jobs": []})
    assert call("POST", "/api/lab_make", json.dumps({"mk": "m", "k": KEY}).encode()) == (200, {"ok": True, "id": "m|" + KEY})
    assert call("POST", "/api/lab_remove", b'{"id":"q"}')[0] == 400 and call("POST", "/api/lab_make", b"[]")[0] == 400 and call("POST", "/api/lab_make")[0] == 400


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_page_script_parses_and_offers_the_button(tmp_path):
    (tmp_path / "p.mjs").write_text(page.JS)
    subprocess.run(["node", "--check", str(tmp_path / "p.mjs")], check=True)
    h = page.render([], [{**X, "in": "산업", "u": "ind.html", "k": 'new:"><b>'}])
    assert "data-make='1'" in h and "data-f='new:&quot;&gt;&lt;b&gt;'" in h and "말씀해 주십시오" not in h
