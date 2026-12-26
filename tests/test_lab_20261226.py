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


@pytest.mark.parametrize("f", lab.SCENES)
def test_every_object_is_a_part_and_every_part_can_be_seen(f):
    s = f()
    assert {o["k"] for o in s["obj"]} == set(s["parts"]) and {o["g"] for o in s["obj"]} <= {"box", "cyl", "ball"}
    for i, st in enumerate(s.get("steps") or [], 1):
        assert any(o["k"] == st[2] and seen(o, i) for o in s["obj"]), st[0]
    for o in s["obj"]:
        assert all(1 <= k <= len(s["steps"]) for k in o.get("a") or {}) if "a" in o else True


def test_parts_point_at_fields_that_exist():
    out = lab.payload()
    assert [s["id"] for s in out] == ["chip", "hbm", "bond", "rack", "robot"]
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
        go = lambda *y: lab.payload({"2": (data(*y), str)})[0]["parts"][0]                  # noqa: E731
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
