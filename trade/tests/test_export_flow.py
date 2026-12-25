"""🌏 한국 수출 — 수집·검산·지역 묶기·공장 위치·화면. 네트워크 없이 실측 모양의 가짜 원천으로 돈다."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime

import pytest

from trade import customs
from trade import export_catalog as cat
from trade import export_flow as ef
from trade import export_flow_page as page
from trade import factory_sites as fs
from trade.export_regions import region_id
from trade.tests.fake_customs import Fake, leaves, value

RAMEN = "1902301010"


@pytest.fixture
def src(tmp_path, monkeypatch):
    f = Fake()
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TRADE_DATA_GO_KR_KEY", "K")
    monkeypatch.setattr(customs, "_http_get", f)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(*f.today, 10, tzinfo=tz)
    f.today = (2026, 12, 25)
    monkeypatch.setattr(ef, "datetime", Clock)
    ef._busy.clear()
    return f


def _server():
    """쓸 때 부른다 — 이 모듈을 갈아 끼우는 형제 테스트가 있어 수집 때 미리 올려 두면 그쪽이 깨진다."""
    from trade import dashboard_server
    return dashboard_server


def _sync(*keys, **kw):
    return ef.sync(tuple(cat.BY_KEY[k] for k in keys), out=lambda *_: None, **kw)


# ── 목록·지역 이름 ───────────────────────────────────────────────────
def test_every_catalog_prefix_exists_and_nothing_is_counted_twice():
    owner: dict[str, str] = {}
    for it in cat.ITEMS:
        assert it.sector in cat.SECTORS and it.key == "+".join(it.hs)
        for h in it.hs:
            ls = leaves(h)
            assert ls, (it.name, h)
            for leaf in ls:
                assert owner.setdefault(leaf, it.name) == it.name, (leaf, owner[leaf], it.name)


@pytest.mark.parametrize("raw,want", [
    ("경상남도 밀양시", "경남 밀양시"), ("강원특별자치도 원주시", "강원 원주시"), ("경기도 수원시 영통구", "경기 수원시"),
    ("전북특별자치도 익산시 석암로", "전북 익산시"), ("부산광역시 사상구", "부산 사상구"), ("전남광주통합특별시 광산구", "광주 광산구"),
    ("전남광주통합특별시 여수시", "전남 여수시"), ("인천광역시 제물포구", "인천 중·동구"), ("인천광역시 중구", "인천 중·동구"),
    ("인천광역시 검단구", "인천 서구·검단"), ("경상북도 군위군", "대구 군위군"), ("세종특별자치시", "세종"), ("모르는 곳", "모르는 곳")])    # 못 옮긴 이름은 버리지 않고 표에 그대로
def test_region_names_land_on_one_id_across_reorganisations(raw, want):
    assert (region_id(raw) or "") == want


def test_every_region_the_source_can_name_is_on_the_map():
    regions = json.loads(page._MAP_SRC.read_text("utf-8"))["regions"]
    assert len(regions) >= 220
    for name in ("경남 밀양시", "강원 원주시", "광주 광산구", "인천 중·동구", "인천 서구·검단", "세종", "대구 군위군", "제주 제주시"):
        assert name in regions, name


# ── 수집 ─────────────────────────────────────────────────────────────
def test_sync_stores_what_the_source_said(src):
    r = _sync(RAMEN)
    assert (r["latest"], r["fail"], r["left"]) == ("2026-11", 0, 0)
    con = ef.connect()
    s = ef.summary(con, cat.BY_KEY[RAMEN], "2026-11")
    new, old = value(RAMEN, "2026-11"), value(RAMEN, "2025-11")
    assert s["usd"] == new and s["yoy"] == pytest.approx((new - old) / old * 100, abs=.06)
    d = ef.detail(con, cat.BY_KEY[RAMEN], "2026-11")
    assert d["series"][0][0] == "2015-01" and len(d["series"]) == 143
    us = next(c for c in d["countries"] if c["cc"] == "US")
    assert us["usd"] == int(new * .3 * 1.6) and us["py"] == int(old * .3)
    con.close()


def test_region_amounts_are_thousand_dollars_and_checked_against_the_nation(src):
    _sync(RAMEN)
    con = ef.connect()
    g = ef.regions(con, cat.BY_KEY[RAMEN], "2026-11")
    top = g["rows"][0]
    six = sum(value(h, "2026-11") for h in leaves("190230"))
    assert top["id"] == "경남 밀양시" and top["usd"] == pytest.approx(six * .3 * 1.4, rel=1e-3)
    assert .9 < g["cover"] < 1.1 and g["exact"] is False          # 10자리 품목인데 지역은 6자리 묶음이라고 말한다
    # 광주는 6월까지 옛 코드, 7월부터 통합특별시 — 한 이름으로 이어져 12개월이 다 찬다
    gj = next(r for r in g["rows"] if r["id"] == "광주 광산구")
    assert all(gj["spark"]) and len(gj["spark"]) == 12
    # 수원은 구 둘이 시 하나로 합쳐진다
    assert next(r for r in g["rows"] if r["id"] == "경기 수원시")["usd"] == pytest.approx(six * .03, rel=1e-3)
    con.close()


def test_regions_are_hidden_when_they_do_not_add_up(src):
    _sync(RAMEN)
    con = ef.connect()
    with con:
        con.execute("UPDATE region SET usd = usd * 1000")
    g = ef.regions(con, cat.BY_KEY[RAMEN], "2026-11")
    assert g["bad"] and g["rows"] == []
    con.close()


def test_a_truncated_answer_is_split_until_it_adds_up(src):
    src.truncate = 40
    r = _sync("870380")
    con = ef.connect()
    got = ef.series(con, cat.BY_KEY["870380"])["2026-11"][0]
    con.close()
    assert r["fail"] == 0 and got == sum(value(h, "2026-11") for h in leaves("870380"))


def test_one_failing_item_keeps_the_others_and_says_why(src):
    src.fail = lambda kind, q: kind == "country" and q["hsSgn"] == RAMEN
    r = _sync(RAMEN, "870380")
    assert r["fail"] == 1 and any("서비스 시스템" in w for w in r["why"])
    con = ef.connect()
    d = ef.detail(con, cat.BY_KEY[RAMEN], "2026-11")
    assert d["sum"]["usd"] and d["country_state"]["s"] == "none" and "서비스 시스템" in d["country_state"]["why"]
    con.close()
    src.fail = None
    n = len(src.calls)
    assert _sync(RAMEN, "870380")["fail"] == 0
    assert {k for k, _ in src.calls[n:]} == {"item", "country"}      # item = 새 달을 묻는 것, 나머지는 실패한 것만


def test_nothing_is_asked_again_until_a_new_month_then_only_the_recent_year(src):
    _sync(RAMEN)
    n = len(src.calls)
    _sync(RAMEN)
    assert len(src.calls) - n <= 2                                   # 새 달이 나왔는지만 묻는다
    n = len(src.calls)
    src.latest, src.today = "2026-12", (2027, 1, 16)
    r = _sync(RAMEN)
    assert r["latest"] == "2026-12"
    asked = [q for k, q in src.calls[n:] if k == "item" and q["hsSgn"] == RAMEN]
    assert asked and min(q["strtYymm"] for q in asked) >= "202512"
    con = ef.connect()
    assert con.execute("SELECT COUNT(*) FROM release").fetchone()[0] == 2
    con.close()


def test_the_daily_cap_stops_and_the_next_run_goes_on(src, monkeypatch):
    monkeypatch.setitem(ef.DAILY_CAP, "region", 10)
    assert _sync(RAMEN)["left"] > 0
    monkeypatch.setitem(ef.DAILY_CAP, "region", 9000)
    assert _sync(RAMEN)["left"] == 0


# ── 즉석 조회 ────────────────────────────────────────────────────────
def test_an_item_outside_the_catalog_is_fetched_on_demand(src):
    _sync(RAMEN)
    hs = next(h for h in ("190410", "190420", "220300", "340130") if h not in cat.BY_KEY and leaves(h)
              and not any(h.startswith(p) or p.startswith(h) for i in cat.ITEMS for p in i.hs))
    jobs = []
    st = ef.ensure(hs, start=jobs.append)
    assert st == {"pending": True, "why": ""} and len(jobs) == 1
    assert ef.ensure(hs, start=jobs.append)["pending"] and len(jobs) == 1      # 두 번 띄우지 않는다
    jobs[0]()
    assert ef.ensure(hs, start=jobs.append) == {"pending": False, "why": ""} and len(jobs) == 1
    d = page.api_item(hs)
    assert d["ok"] and d["sum"]["usd"] and d["region"]["rows"] and not d["pending"]


@pytest.mark.parametrize("key", ["", "9999", "abc", "19", "1902301010x", "../etc"])
def test_an_unknown_code_is_a_sentence_not_a_crash(src, key):
    _sync(RAMEN)
    d = _server()._api_export("item", {"key": key})
    assert d["ok"] is False and "HS" in d["why"]


def test_before_the_first_sync_every_api_says_so(src):
    for what, qs in (("item", {"key": RAMEN}), ("country", {"cc": "US"}), ("company", {"name": "삼양식품"})):
        assert "첫 수집" in _server()._api_export(what, qs)["why"]
    assert _server()._api_export("nope", {}) is None
    assert "첫 수집" in page.regenerate().read_text("utf-8")


def test_short_official_names_carry_their_parent(src):
    assert ef.hs_label(RAMEN).endswith("› 라면")
    assert ef.item_of("330499").name != "기타"
    rows = page.api_search("라면")["rows"]
    assert {"hs": RAMEN, "name": ef.hs_label(RAMEN)} in rows
    assert page.api_search("8504.23")["rows"][0]["hs"] == "850423"


# ── 공장 위치 ────────────────────────────────────────────────────────
DOC = ("1. 회사의 개요 본사 : 서울특별시 성북구 오패산로3길 104 전화 02-940. 생산설비 현황 원주공장 강원특별자치도 원주시 우산공단길 문막 "
       "익산공장 전북특별자치도 익산시 석암로 밀양공장 경상남도 밀양시 부북면 산업단지 토지 건물 밀양2공장 증설. "
       "연구소 경기도 성남시 분당구 판교. 울산조선소 울산광역시 동구 방어진순환도로. 포항제철소 견학")


def test_factories_are_read_and_offices_are_not():
    assert set(fs.extract(DOC)) == {"경남 밀양시", "강원 원주시", "전북 익산시", "울산 동구"}


def test_headquarters_with_a_factory_is_a_factory():
    assert set(fs.extract("본사 및 공장 : 경기도 화성시 동탄로 1. 화성공장 생산능력")) == {"경기 화성시"}


def test_a_region_says_factory_or_headquarters():
    sites = {"가": {"sites": {"경남 밀양시": {}}, "hq": "서울 성북구"}, "나": {"sites": {"경남 밀양시": {}}, "hq": "경남 밀양시"}}
    got = fs.link(["가", "나", "없는회사"], sites)
    assert got["경남 밀양시"] == {"f": ["가", "나"], "h": [], "s": []} and got["서울 성북구"] == {"f": [], "h": ["가"], "s": []}


def test_a_brief_failure_does_not_erase_known_factories(src, monkeypatch):
    monkeypatch.setenv("DART_API_KEY", "SECRET")
    monkeypatch.setattr("trade.dart_revenue.dart_key", lambda: "SECRET")
    monkeypatch.setattr(fs, "companies", lambda: {"가": "000001"})
    old = {"code": "000001", "at": "2026-01-01T00:00:00+09:00", "sig": "옛것", "sites": {"경남 밀양시": {"n": 2, "why": ""}}, "hq": "", "why": ""}
    fs._save({"가": old})

    def boom(*_a):
        raise OSError("https://x?key=SECRET 실패")
    assert fs.sync(out=lambda *_: None, get=boom) == 1
    e = fs.load()["가"]
    assert e["sites"] == old["sites"] and "OSError" in e["why"] and "SECRET" not in e["why"]
    assert fs.sync(out=lambda *_: None, get=boom) == 0               # 바로 또 두드리지 않는다


# ── 화면 ─────────────────────────────────────────────────────────────
def test_page_ships_data_map_and_every_class_it_uses(src, tmp_path):
    _sync(RAMEN, "870380")
    out = page.regenerate(tmp_path / "d").read_text("utf-8")
    data = json.loads(re.search(r"id='data' type='application/json'>(.*?)</script>", out, re.S).group(1))
    assert [i["name"] for i in data["items"]] and data["ym"] == "2026-11" and data["total"] == len(cat.ITEMS)
    assert (tmp_path / "d" / page.MAP).read_bytes() == page._MAP_SRC.read_bytes()
    used = {c for m in re.findall(r"""class=["']([a-zA-Z][\w \-]*)["']""", out) for c in m.split()}
    from trade.archive_template import back_nav_html
    assert back_nav_html() in out
    missing = {c for c in used if not re.search(rf"\.{re.escape(c)}(?![\w-])", page.CSS)}
    assert not missing, missing


_DOM = r"""
const els={};function el(id){return els[id]=els[id]||{innerHTML:'',value:'',hidden:false,listeners:{},clientWidth:900,firstChild:{getBoundingClientRect(){return {left:0,width:900}}},
 addEventListener(k,f){this.listeners[k]=f},classList:{toggle(){},remove(){},add(){}}}}
global.document={getElementById:id=>id==='data'?{textContent:process.env.DATA}:el('#'+id),querySelector:s=>el(s),querySelectorAll:()=>[],addEventListener(k,f){this['on'+k]=f},body:{classList:{toggle(){}}}};
global.window={addEventListener(k,f){this['on'+k]=f}};global.location={hash:process.env.HASH};
const A=JSON.parse(process.env.API),asked=[];
global.fetch=(u)=>{asked.push(u);const k=Object.keys(A).find(k=>decodeURIComponent(u).startsWith(k));return Promise.resolve(k?{ok:true,json:()=>Promise.resolve(A[k])}:{ok:false,status:404})};
"""


def _run(html: str, api: dict, hash_: str, tail: str = "") -> dict:
    if not shutil.which("node"):
        pytest.skip("node 없음")
    data = re.search(r"id='data' type='application/json'>(.*?)</script>", html, re.S).group(1)
    js = _DOM + page.JS + ";setTimeout(()=>{" + tail + ";process.stdout.write(JSON.stringify({asked,main:el('#main').innerHTML,side:el('#side').innerHTML,regs:el('#regs').innerHTML,ctry:el('#ctry').innerHTML,map:el('#mapc').innerHTML,hits:el('#hits').innerHTML}));process.exit(0)},400)"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30,
                       env={"PATH": __import__("os").environ["PATH"], "DATA": data, "API": json.dumps(api), "HASH": hash_})
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def _small_map() -> dict:
    m = json.loads(page._MAP_SRC.read_text("utf-8"))
    keep = ("경남 밀양시", "강원 원주시", "서울 성북구")
    return m | {"regions": {k: {"d": "M0 0Z", "x": m["regions"][k]["x"], "y": m["regions"][k]["y"]} for k in keep}}


def test_the_browser_draws_an_item_with_countries_regions_and_companies(src, tmp_path):
    _sync(RAMEN)
    fs._save({"삼양식품": {"sites": {"경남 밀양시": {"n": 3, "why": "밀양공장"}}, "hq": "서울 성북구"}})
    html = page.regenerate(tmp_path / "d").read_text("utf-8")
    d = page.api_item(RAMEN)
    got = _run(html, {"api/export_item": d, "kr_regions.json": _small_map()}, "#item=" + RAMEN)
    assert "라면" in got["main"] and "2026년 11월" in got["main"]
    assert "미국" in got["ctry"] and 'data-cc="US"' in got["ctry"]
    assert "🏭 삼양식품" in got["regs"] and "🏢 삼양식품 본사" in got["regs"] and "넓은 묶음" in got["regs"]
    assert "밀양시" in got["map"] and got["map"].count("<path") == 3
    assert "라면" in got["side"] and "undefined" not in json.dumps(got) and "NaN" not in json.dumps(got)


def test_the_browser_says_why_a_part_is_empty(src, tmp_path):
    _sync(RAMEN)
    html = page.regenerate(tmp_path / "d").read_text("utf-8")
    d = page.api_item(RAMEN)
    bad = d | {"region": {"rows": [], "hs6": [], "bad": True, "cover": 12.3, "state": {"s": "ok", "why": ""}, "share": 1},
               "countries": [], "country_state": {"s": "none", "why": "서비스 <b>오류</b>"}}
    got = _run(html, {"api/export_item": bad}, "#item=" + RAMEN)
    assert "맞지 않아(1230%)" in got["regs"] and "서비스 &lt;b&gt;오류" in got["ctry"]
    got = _run(html, {"api/export_item": d | {"pending": True}}, "#item=" + RAMEN)
    assert "받는 중" in got["regs"]


def test_the_browser_draws_country_company_and_search(src, tmp_path):
    _sync(RAMEN)
    fs._save({"삼양식품": {"sites": {"경남 밀양시": {"n": 3, "why": "밀양공장"}}, "hq": "서울 성북구", "why": "", "report": "사업보고서", "rcept": "1"}})
    html = page.regenerate(tmp_path / "d").read_text("utf-8")
    api = {"api/export_country": page.api_country("US"), "api/export_company": page.api_company("삼양식품"), "api/export_search": page.api_search("라면")}
    got = _run(html, api, "#cc=US")
    assert "미국" in got["main"] and "라면" in got["main"] and "전체 수출이 아닙니다" in got["main"]
    got = _run(html, api, "#co=" + "삼양식품")
    assert "경남 밀양시" in got["main"] and "다른 회사 물량" in got["main"]
    tail = "el('#q').value='라면';el('#q').listeners.input.call(el('#q'))"
    assert "라면" in _run(html, api, "#cc=US", tail)["hits"]


def test_page_script_parses():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    r = subprocess.run(["node", "--check", "-"], input=page.JS, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-500:]


def test_the_browser_waits_while_the_first_fetch_runs(src, tmp_path):
    _sync(RAMEN)
    html = page.regenerate(tmp_path / "d").read_text("utf-8")
    d = page.api_item(RAMEN) | {"sum": None, "pending": True}
    assert "받는 중" in _run(html, {"api/export_item": d}, "#item=190410")["main"]


def test_the_api_answers_on_both_addresses(src, monkeypatch):
    """NOAH 프록시는 /api/…, 8765 로 직접 열면 /dashboard/api/… — 둘 다 같은 답이어야 한다."""
    import threading
    import urllib.parse
    import urllib.request
    _sync(RAMEN)
    dashboard_server = _server()
    monkeypatch.setattr(dashboard_server.GatedHandler, "_gates_pass", lambda self: True)
    srv = dashboard_server._ThreadingHTTPServer(("127.0.0.1", 0), dashboard_server.GatedHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        got = [json.loads(urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{p}/export_search?q=" + urllib.parse.quote("라면"), timeout=10).read())
               for p in ("/api", "/dashboard/api")]
    finally:
        srv.shutdown()
        srv.server_close()
    assert got[0] == got[1] and got[0]["rows"][0]["hs"] == RAMEN


# ── 회사 이름 넓히기(사용자 2026-12-25 "어떤 회사인지도 추가할수 있지 않아?") ──
LISTED = {"000001": {"name": "가전기", "ind": "28112", "hq": "경기 성남시", "at": "2099"}, "000002": {"name": "나중공업", "ind": "2811", "hq": "서울 마포구", "at": "2099"},
          "000003": {"name": "다일렉", "ind": "28119", "hq": "경기 안산시", "at": "2099"}, "000004": {"name": "라식품", "ind": "10730", "hq": "경기 안산시", "at": "2099"},
          "000005": {"name": "마투자", "ind": "64201", "hq": "부산 강서구", "at": "2099"}}


def _codes(monkeypatch, table):
    monkeypatch.setattr("trade.stock_link.kr_codes", lambda names: {n: table[n] for n in names if n in table})


def test_companies_in_the_same_trade_are_named_separately(monkeypatch):
    _codes(monkeypatch, {"가전기": "000001", "나중공업": "000002", "마투자": "000005"})
    sites = {"나중공업": {"sites": {"경남 창원시": {}}, "hq": "서울 마포구"}, "다일렉": {"sites": {"충북 음성군": {}}, "hq": "경기 안산시"}}
    got = fs.link(["가전기", "나중공업", "마투자"], sites, LISTED)
    assert got["경남 창원시"]["f"] == ["나중공업"] and got["서울 마포구"]["h"] == ["나중공업"]
    assert got["경기 성남시"]["h"] == ["가전기"]                          # 보고서를 읽기 전에도 본사는 안다
    assert got["경기 안산시"]["s"] == ["다일렉"] and got["충북 음성군"]["s"] == ["다일렉"]      # 업종이 다른 라식품은 없다
    assert fs.unread(["가전기", "나중공업", "상장 목록에 없는 곳"], sites) == 1


def test_headquarters_are_fetched_once_candidates_first(src, monkeypatch):
    monkeypatch.setattr("trade.dart_revenue.dart_key", lambda: "K")
    monkeypatch.setattr(fs, "companies", lambda: {"가전기": "000009"})
    asked = []

    def info(code):
        asked.append(code)
        return None if code == "000003" else {} if code == "000002" else {"stock_name": "가전기 ", "induty_code": "28112", "adres": "경기도 성남시 분당구 1"}
    codes = {"a": "000001", "b": "000002", "c": "000003", "d": "000009"}
    assert fs.sync_listed(lambda *_: None, info=info, codes=codes) == 3 and asked[0] == "000009"
    assert fs.listed()["000009"] | {"at": ""} == {"name": "가전기", "ind": "28112", "hq": "경기 성남시", "at": ""}
    asked.clear()
    fs.sync_listed(lambda *_: None, info=info, codes=codes)
    assert asked == ["000003"]                                      # 잠깐 실패한 곳만 다시


def test_a_blocked_source_stops_early(src, monkeypatch):
    monkeypatch.setattr("trade.dart_revenue.dart_key", lambda: "K")
    monkeypatch.setattr(fs, "companies", lambda: {})
    n = []
    fs.sync_listed(lambda *_: None, info=lambda c: n.append(c), codes={str(i): f"{i:06d}" for i in range(50)})
    assert len(n) == 10 and fs.listed() == {}


def test_the_browser_names_companies_and_says_when_it_is_still_reading(src, tmp_path, monkeypatch):
    _sync(RAMEN)
    html = page.regenerate(tmp_path / "d").read_text("utf-8")
    fs._save({"삼양식품": {"sites": {"경남 밀양시": {"n": 3, "why": ""}}, "hq": "서울 성북구"}})
    _codes(monkeypatch, {"삼양식품": "000001"})
    monkeypatch.setattr(fs, "listed", lambda: {"000001": {"name": "삼양식품", "ind": "10730", "hq": "서울 성북구"}, "000007": {"name": "바푸드", "ind": "10730", "hq": "강원 원주시"}})
    d = page.api_item(RAMEN)
    got = _run(html, {"api/export_item": d, "kr_regions.json": _small_map()}, "#item=" + RAMEN)
    assert "🔎 같은 업종: 바푸드" in got["regs"] and "🏢 삼양식품 본사" in got["regs"] and "아직 읽는 중" not in got["regs"]
    got2 = _run(html, {"api/export_item": d | {"unread": 2}, "kr_regions.json": _small_map()}, "#item=" + RAMEN)
    assert "아직 읽는 중입니다" in got2["regs"] and "2곳 남음" in got2["regs"]
    assert '<tspan class="co"' in got["map"] and "삼양식품" in got["map"]


def test_the_check_names_items_without_any_company(monkeypatch):
    table = {c: f"{n:06d}" for n, c in enumerate(dict.fromkeys(c for i in fs.ITEMS for c in i.companies), 1)}
    lost = next(iter(table))
    del table[lost]
    _codes(monkeypatch, table)
    got = fs.coverage({n: {"sites": {"경남 밀양시": {}}, "hq": ""} for n in table}, {})
    assert "⏳ 아직" in got[0] and f"{len(table)}곳 가운데 사업보고서를 읽은 곳 {len(table)}곳 ✅" in got[1]
    empty = [i.name for i in fs.ITEMS if not set(i.companies) & set(table)]
    assert empty and all(n in got[2] for n in empty) and f"{len(fs.ITEMS) - len(empty)}/{len(fs.ITEMS)}개" in got[2]
    assert lost in got[3]
