"""🧪 실험실 — 모형과 설명이 같은 말을 하는지, 부품이 진짜 회사 자료로 이어지는지(사용자 2026-12-26)."""
import json
import re
import shutil
import subprocess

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
    assert [s["id"] for s in out][:7] == ["chip", "hbm", "bond", "fab", "rack", "robot", "phone"] and len({s["id"] for s in out}) == len(out) == 24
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
        go = lambda *y: lab.payload({"2": (data(*y), str, "ai_layer2.html")})[0]["parts"][0]                  # noqa: E731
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
