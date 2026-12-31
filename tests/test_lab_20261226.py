"""🧪 실험실 — 모형과 설명이 같은 말을 하는지, 부품이 진짜 회사 자료로 이어지는지(사용자 2026-12-26)."""
import json
import re
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from bot import lab
from bot import lab_page as page


def at(o, n):
    r = {"p": o["p"], "s": o["s"]}
    for k in sorted(o.get("a") or {}):
        if k <= n:
            r |= o["a"][k]
    return r["p"][1] - r["s"][1] / 2, r["p"][1] + r["s"][1] / 2


def seen(o, n):
    return not o.get("st") or o["st"][0] <= n <= o["st"][1]


SHAPES = {"box", "cyl", "ball", *re.findall(r"(cone|frus|ring|hoop|wedge|trap):", page.JS)}


@pytest.mark.parametrize("f", lab.SCENES)
def test_every_object_is_a_part_and_every_part_can_be_seen(f):
    s = f()
    assert {o["k"] for o in s["obj"]} == set(s["parts"]) and {o["g"] for o in s["obj"]} <= SHAPES
    for i, st in enumerate(s.get("steps") or [], 1):
        assert any(o["k"] == st[2] and seen(o, i) for o in s["obj"]), st[0]
    for o in s["obj"]:
        assert all(1 <= k <= len(s["steps"]) for k in o.get("a") or {}) if "a" in o else True


def test_parts_point_at_fields_that_exist():
    out = lab.payload()
    assert [s["id"] for s in out][:6] == ["chip", "hbm", "bond", "fab", "rack", "robot"] and len({s["id"] for s in out}) == len(out) == 6 - 1 + len(lab.MODELS) + len(lab.MORE)
    grp = [s["grp"] for s in out]
    assert len({g for i, g in enumerate(grp) if not i or grp[i - 1] != g}) == sum(not i or grp[i - 1] != g for i, g in enumerate(grp)) == 8      # 같은 묶음끼리 붙어 있다
    for s in out:
        for p in s["parts"]:
            assert p["w"] and p["watch"] and p["of"] >= 1 and p["of"] >= len(p["cos"]), (s["id"], p["k"])
            assert all(c["u"].split("#c=")[1] == c["t"] for c in p["cos"])


def test_the_bonding_model_does_what_the_words_say():
    """'절연막끼리 먼저 붙고 구리 사이엔 틈' → '열로 구리를 잇는다'. 첫 판은 5단계에서 절연막이 떠 있었다."""
    obj = lab.bond()["obj"]

    def gap(k, n):
        xs = [at(o, n) for o in obj if o["k"] == k and seen(o, n)]
        return min(a for a, _b in xs if a >= 0.1) - max(b for a, b in xs if a < 0.1)
    assert gap("oxide", 4) > 1 and abs(gap("oxide", 5)) < 1e-6 and gap("cu", 5) > .3 and abs(gap("cu", 6)) < 1e-6 and abs(gap("oxide", 6)) < 1e-6
    lo = [at(o, 2) for o in obj if seen(o, 2) and o["k"] in ("cu", "oxide")]
    assert max(b for (a, b), o in zip(lo, [o for o in obj if seen(o, 2) and o["k"] in ("cu", "oxide")]) if o["k"] == "cu") < .5      # 구리는 절연막보다 낮다


def test_the_bonding_model_names_the_makers_of_each_step():
    """전공정 장비 전체를 이어 두어 구리 패드에 ASML 이 나오고 베시·한미반도체는 빠졌다(사용자 2026-12-31 "회사목록 고쳐줘")."""
    parts = {p["k"]: p for p in next(s for s in lab.payload() if s["id"] == "bond")["parts"]}
    who = {k: {c["n"] for c in p["cos"]} for k, p in parts.items()}
    assert {"베시", "한미반도체", "한화비전"} <= who["cu"] and "케이씨텍" in who["cmp"] and "HPSP" in who["heat"]
    assert not {"ASML", "주성엔지니어링", "유진테크"} & set().union(*who.values())
    tsv = next(p for s in lab.payload() if s["id"] == "hbm" for p in s["parts"] if p["k"] == "tsv")
    assert {c["n"] for c in tsv["cos"]} == {"램리서치", "어플라이드 머티리얼즈", "피에스케이홀딩스"}      # 구멍을 파고 채우고 씻는 곳만
    assert len({parts[k]["watch"] for k in ("oxide", "cu", "cmp", "plasma", "heat")}) == 5


def test_every_named_firm_is_in_its_field():
    """부품에 적은 회사 이름이 자료와 다르면 조용히 사라진다."""
    maps = lab.load()
    for s in (f() for f in lab.SCENES):
        for k, p in s["parts"].items():
            for mk, pk, only in map(lab.split, p[2]):
                assert set(only) <= {c["n"] for c in maps[mk][0]["cos"] if pk in c["p"]}, (s["id"], k)


@pytest.mark.parametrize("scene, part, no", [
    ("chip", "hbm", "샌디스크 난야테크"), ("hbm", "base", "샌디스크 난야테크 SMIC"), ("rack", "cable", "대한광통신 킹슬라이드"), ("rack", "bus", "바이코 크레도"),
    ("nand", None, "TSMC 베시"), ("phone", None, "CATL 삼화전기"), ("cell", None, "인지컨트롤스"), ("plane", None, "스피어"), ("jet", None, "스피어"), ("steel", None, "뉴몬트 서던코퍼 프리포트맥모란"),
    ("nuke", None, "제룡전기"), ("grid", None, "지엔씨에너지"), ("wind", None, "퍼스트솔라"), ("apt", None, "유니드 진성티이씨"), ("bio", None, "에스티팜 우시앱텍"), ("mri", None, "인바디 레즈메드"), ("glu", None, "올릭스 화이자"), ("ramen", None, "팜스코 하림지주")])
def test_firms_that_do_not_make_the_part_stay_out(scene, part, no):
    """분야를 통째로 이어 두어 그 부품을 만들지 않는 회사가 나왔다(사용자 2026-12-31 "틀린것들 꼼꼼히 검토해서 고쳐줘"). 나중에 조사로 새로 들어온 회사는 따로 보이므로 보지 않는다."""
    s = next(x for x in (f() for f in lab.SCENES) if x["id"] == scene)
    maps = lab.load()
    got = {c["n"] for k, p in s["parts"].items() if part in (None, k) for mk, pk, only in map(lab.split, p[2]) for c in maps[mk][0]["cos"] if pk in c["p"] and (not only or c["n"] in only)}
    assert not got & set(no.split())


def test_the_rack_has_the_published_number_of_trays():
    n = {}
    for o in lab.rack()["obj"]:
        n[o["k"]] = n.get(o["k"], 0) + 1
    assert (n["cpu"], n["sw"], n["psu"], n["acc"]) == (18, 9, 8, 4) and len([o for o in lab.hbm()["obj"] if o["k"] == "die"]) == 12


def test_the_median_needs_two_companies():
    def data(*ys):
        return {"parts": [{"k": "a", "n": "가", "w": "일", "t": "볼 것"}], "cos": [{"t": f"T{i}", "n": f"회사{i}", "m": "KR", "p": ["a"], "s": "", "num": ["26Q3", 1, "KRW", y, "x"]} for i, y in enumerate(ys)]}
    one = {"id": "z", "n": "z", "lead": "", "obj": [], "src": [], "parts": {"k": ("부품", "", ("2:a",))}}
    old = lab.SCENES
    try:
        lab.SCENES = (lambda: one,)
        go = lambda *y: lab.payload({"2": (data(*y), str, "ai_layer2.html", SimpleNamespace(cos=(), short="칩"))})[0]["parts"][0]                  # noqa: E731
        assert go(10.0)["med"] is None and go(10.0, 30.0, None)["med"] == 20.0 and go(10.0)["w"] == "일" and [c["n"] for c in go(1.0, 9.0)["cos"]] == ["회사0", "회사1"]
    finally:
        lab.SCENES = old


def test_the_page_carries_its_own_library_once(tmp_path, monkeypatch):
    from bot import dashboard
    monkeypatch.setattr(dashboard, "ARCHIVE_ROOT", tmp_path)
    assert page.regenerate()
    f = tmp_path / "vendor" / page.LIB
    t0 = f.stat().st_mtime_ns
    assert f.stat().st_size > 500_000 and not page.regenerate() and f.stat().st_mtime_ns == t0
    h = (tmp_path / page.PAGE).read_text(encoding="utf-8")
    assert f"./vendor/{page.LIB}" in h and "실제 비율이 아닙니다" in h and not re.search(r"https?://[^\"' ]*\.js", h) and "None" not in re.sub(r"<script.*?</script>", "", h, flags=re.S)
    assert json.loads(re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1])[0]["id"] == "chip"
    if shutil.which("node"):
        (tmp_path / "m.mjs").write_text(page.JS)
        r = subprocess.run(["node", "--check", str(tmp_path / "m.mjs")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:400]
    used = {x for x in re.findall(r"class=\"(lb-[\w-]+)", page.JS)} | {x for x in re.findall(r"class='(lb-[\w-]+)", h)}
    assert used and not [x for x in used if f".{x}" not in page.CSS]


def test_every_named_company_makes_that_part():
    """이름을 잘못 적으면 그 회사는 말없이 빠진다 — 분야도 이름도 명부에 있어야 한다."""
    src, bad, used = lab.sources(), [], set()
    for f in lab.SCENES:
        s = f()
        for k, p in s["parts"].items():
            for ref in p[2]:
                mk, pk, only = lab.split(ref)
                used.add(mk)
                T = src[mk][0].T
                assert pk in {x.key for x in T.parts}, (s["id"], k, ref)
                bad += [(s["id"], k, n) for n in only if n not in {c.name for c in T.cos if pk in c.parts}]
    assert not bad and {"auto", "ship", "parts", "net", "semi", "power", "def", "med", "bio", "build", "metal", "petro", "wear", "cos", "food", "shop"} <= used


def test_a_named_list_narrows_the_field():
    d = {"cos": [{"t": x, "n": x, "m": "KR", "p": ["a"], "s": "", "num": None} for x in ("가", "나")] + [{"t": "다", "n": "다", "m": "KR", "p": ["b"], "s": "", "num": None}]}
    assert lab.split("m:a=나,가") == ("m", "a", ("나", "가")) and [c["n"] for c in lab.firms(d, "a", str)] == ["가", "나"] and [c["n"] for c in lab.firms(d, "a", str, ("나", "다"))] == ["나"]


def test_the_lab_left_the_ai_page_for_the_main_menu():
    """사용자 2026-12-26 "실험실을 메인의 산업분석 오른쪽으로 빼주고, 2번째 항목들은 지워도 될 것 같고"."""
    from pathlib import Path
    from bot import chain_page
    src = Path("bot/dashboard.py").read_text(encoding="utf-8")
    assert len(re.findall(r'<a href="industry.html">🏭 산업분석</a>[^<]*<a href="lab.html">🧪 실험실</a>', src)) == 2 and "lab.html" not in chain_page.tabs("ai_stack.html")
    h = page.render(lab.payload())
    assert "class='lay'" not in h and "ai_stack.html" not in re.sub(r"<script.*?</script>", "", h, flags=re.S)


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_camera_measures_the_model(tmp_path):
    """누운 원통은 길이가 옆으로 간다 — 첫 판은 가장 긴 변을 세 방향에 다 써서 모형이 작게 보였다."""
    body = page.JS[page.JS.index("function fit("):page.JS.index("const focus=")]
    m = {"obj": [{"g": "cyl", "p": [0, 0, 0], "s": [1, 20, 1], "r": [0, 0, 90], "e": [0, 5, 0]}, {"g": "box", "p": [3, 0, 0], "s": [1, 1, 1], "rep": [2, 1, 30, 1]}]}
    (tmp_path / "f.mjs").write_text(body + f"\nconst m={json.dumps(m)};console.log(JSON.stringify([fit(m,0),fit(m,1),fit({{...m,flow:true}},0)]))")
    a, b, c = json.loads(subprocess.run(["node", str(tmp_path / "f.mjs")], capture_output=True, text=True, check=True).stdout)
    assert a["c"] == [3, 0, 0] and b["c"] == [3, 2.5, 0] and b["H"] > a["H"] and abs(c["W"] * 2 * 0.28674538 - 31) < 1e-3 and abs(a["d"] - .5) < 1e-9


def _ev(p, ym, s="sales", at="2026-12-20", old=False, **k):
    return {"p": p, "ym": ym, "s": s, "at": at, "old": old, "x": f"{ym} 소식", "u": f"https://e.x/{p}{ym}{s}", "ok": 1, **k}


def _fresh():
    """a 분야: '가'(명부) · '새'(조사로 들어옴) · '옛'(오래된 근거만) · '끝'(취소됨) · '모'(용도 미상 계약만). b 분야 명부의 '나' 는 a 에 새로 들어왔다."""
    co = lambda t, ps, *c: {"t": t, "n": t, "m": "KR", "p": ps, "s": "sales", "num": ["", 1, "KRW", 10.0, ""], "c": list(c)}                  # noqa: E731
    d = {"parts": [{"k": "a", "n": "에이", "w": "일", "t": "볼 것"}, {"k": "b", "n": "비", "w": "일", "t": "볼 것"}], "new": [{"k": "new:광", "n": "광", "w": "빛으로 잇는다"}],
         "cos": [co("가", ["a"], _ev("a", "2026-11", at=""), _ev("a", "2026-12", "order", ok=None), _ev("a", "2026-10", ok=2, gone=["cut", "2026-12", "줄었다", "https://e.x/g"])), co("새", ["a", "new:광"], _ev("a", "2026-09")), co("옛", ["a"], _ev("a", "2024-01", old=True)),
                 co("끝", ["a"], _ev("a", "2026-08", gone=["end", "2026-09", "취소됐다", "https://e.x/end"])), co("모", ["a"], _ev("a", "2026-07", "rb")), co("나", ["b", "a"], _ev("a", "2026-06"))]}
    T = SimpleNamespace(short="산업", cos=(SimpleNamespace(tk="가", parts=("a",)), SimpleNamespace(tk="나", parts=("b",))))
    return {"m": (d, lambda s: {"sales": "매출", "order": "수주", "rb": "미상"}[s], "ind.html", T)}


def _one(monkeypatch, *refs):
    monkeypatch.setattr(lab, "SCENES", (lambda: {"id": "z", "n": "z", "lead": "", "obj": [], "src": [], "parts": {"k": ("부품", "", refs)}},))
    return lab.payload(_fresh())[0]["parts"][0]


def test_a_company_that_joined_later_is_shown_even_when_the_part_names_its_makers(monkeypatch):
    """사용자 2026-12-26 "기업이 늘어나거나 … 하면 업그레이드되는건가?" — 이름을 지정한 부품에는 새 회사가 영영 안 나왔다."""
    p = _one(monkeypatch, "m:a=가")
    assert [c["n"] for c in p["cos"]] == ["가"] and p["of"] == 1 and p["ny"] == 1
    assert [(c["n"], c["ym"], c["in"]) for c in p["add"]] == [("새", "2026-09", "에이"), ("나", "2026-06", "에이")]
    w = _one(monkeypatch, "m:a")                                       # 분야 전체를 보이는 부품 — 새 회사는 따로, 가운데값에는 그대로 든다
    assert [c["n"] for c in w["cos"]] == ["가", "옛", "끝", "모"] and [(c["n"], c["in"]) for c in w["add"]] == [("새", ""), ("나", "")] and w["of"] == w["ny"] == 6
    both = _one(monkeypatch, "m:b", "m:a=가")                            # 다른 분야의 원래 회사는 새 회사가 아니다
    assert [c["n"] for c in both["add"]] == ["새"] and [c["n"] for c in both["cos"]] == ["나", "가"]


def test_the_news_is_recent_and_says_what_is_not_checked(monkeypatch):
    p = _one(monkeypatch, "m:a=가")
    assert [(x["ym"], x["s"], x["ok"], x["u"]) for x in p["news"]] == [("2026-12", "수주", 0, "https://e.x/a2026-12order"), ("2026-12", "축소·지연", 2, "https://e.x/g"), ("2026-11", "매출", 1, "https://e.x/a2026-11sales")]
    assert "취소" in [x["s"] for x in lab.news(_fresh()["m"][0], "a", _fresh()["m"][1], "p", {"끝"})] and not lab.news(_fresh()["m"][0], "a", str, "p", {"옛"})
    assert len({x["u"] for x in _one(monkeypatch, "m:a", "m:a=가")["news"]}) == 3
    monkeypatch.setattr(lab, "NEWS", 99)
    assert [x["n"] for x in _one(monkeypatch, "m:a=가")["news"]] == ["가", "가", "가", "새", "나"]      # 새로 들어온 회사의 소식도 든다


def test_a_field_no_model_has_is_announced_on_top():
    new = lab.unseen(_fresh())
    assert new == [{"mk": "m", "k": "new:광", "n": "광", "w": "빛으로 잇는다", "in": "산업", "u": "ind.html#c=새", "cos": ["새"]}]
    h = page.render([], [{**new[0], "n": "광<b>"}])
    assert "아직 모형에 없는 새 분야 1개 — 광&lt;b&gt;" in h and h.index("새 분야 1개") < h.index("id='seg'") and "🆕" not in page.render([])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_panel_draws_new_companies_and_news(tmp_path, monkeypatch):
    """화면 코드가 실제로 그리는 글 — 이름을 지정한 부품에는 '이 부품을 만드는지 확인하라' 가 붙는다."""
    js = page.JS
    cut = lambda a, b: js[js.index(a):js.index(b)]                                                                                   # noqa: E731
    body = cut("const esc=", "const calm") + "const M0={KR:'한국'};" + cut("const yoy=", "function ctl(")
    d = {"n": "z", "lead": "", "src": [], "obj": [{"k": "k", "c": "#fff"}], "parts": [_one(monkeypatch, "m:a=가")]}
    (tmp_path / "p.mjs").write_text("const el={};const $=i=>el[i]=el[i]||{};let heat=false,sel='k';const cur=" + json.dumps(d) + ";const part=k=>cur.parts.find(p=>p.k===k);" + body + ";info();console.log(el.info.innerHTML)")
    h = subprocess.run(["node", str(tmp_path / "p.mjs")], capture_output=True, text=True, check=True).stdout
    assert h.index("새로 들어온 회사") < h.index("최근 소식") and "26년 9월 근거 · 에이" in h and "원문에서 확인하십시오" in h and "원문 확인 전" in h and "원문을 서버가 못 읽음" in h and "26년 12월 · 축소·지연" in h
    assert "undefined" not in h and "null" not in h


def test_a_part_can_carry_its_own_watch_line():
    """분야의 '볼 것' 을 그대로 물려받으면 풍력 베어링에 휴머노이드 문장이 붙는다(2026-12-26 화면 확인)."""
    out = {s["id"]: {p["k"]: p for p in s["parts"]} for s in lab.payload()}
    assert out["wind"]["brg"]["watch"].startswith("큰 풍력 주문") and out["wind"]["cab"]["watch"] == next(p.watch for p in lab.sources()["power"][0].T.parts if p.key == "cab")
    assert not [(s, k) for s, ps in out.items() if s != "robot" for k, p in ps.items() if "휴머노이드" in p["watch"]]


def test_new_models_say_where_the_words_came_from():
    assert all(f()["src"] and all(u.startswith("https://") for _n, u in f()["src"]) for f in lab.MORE)
    a, b, c = (lambda g: lambda: {"grp": g})("가"), (lambda g: lambda: {"grp": g})("나"), (lambda g: lambda: {"grp": g})("가")
    assert lab.grouped((a, b, c)) == (a, c, b)


def test_the_companies_found_in_the_search_are_on_the_list():
    """부품마다 회사가 한두 곳뿐이던 자리(사용자 2026-12-26 "밸류체인(기업) 을 더 추가할수 있는게 있는지 조사해서")."""
    out = {s["id"]: {p["k"]: p["of"] for p in s["parts"]} for s in lab.payload()}
    assert min(out["cell"].values()) >= 2 and out["cell"]["sep"] >= 4 and out["plane"]["gear"] >= 2 and out["lng"]["house"] >= 2 and out["bio"]["vir"] >= 4 and out["apt"]["elv"] >= 6


def test_both_boards_label_the_note_the_same():
    """분야 화면은 '볼 점', 실험실은 '볼 것' 이었다 — 말이 어색하다는 지적(2026-12-27)으로 한 낱말로 맞췄다."""
    from bot import chain_page, lab_page
    for m in (chain_page, lab_page):
        s = open(m.__file__, encoding="utf-8").read()
        assert "<b>체크포인트</b>" in s and "<b>볼 " not in s
