"""🛍️ 소비재 성장 — XBRL 원본 해석 · 4분기 계산 · 순위 · 화면. 네트워크 0(원본은 표준 규격대로 만든 것)."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import zipfile
from datetime import date, datetime, timedelta

import pytest

from bot import consumer_growth as cg
from bot import consumer_growth_page as page
from bot import xbrl_segments as xs

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=cg.KST)
CON = "RevenueFromContractWithCustomerExcludingAssessedTax"


def inst(rows, prefix="us-gaap", con=CON) -> bytes:
    """rows: (차원 {축: 항목}, 시작, 끝, 값[, 계정])."""
    ctx, fx = [], []
    for i, r in enumerate(rows):
        dims, s, e, v = r[:4]
        seg = "".join(f'<xbrldi:explicitMember dimension="{prefix}:{a}">co:{m}</xbrldi:explicitMember>' for a, m in dims.items())
        ctx.append(f'<context id="c{i}"><entity><identifier scheme="x">1</identifier>{"<segment>" + seg + "</segment>" if seg else ""}</entity>'
                   f"<period><startDate>{s}</startDate><endDate>{e}</endDate></period></context>")
        c = r[4] if len(r) > 4 else con
        fx.append(f'<{prefix}:{c} contextRef="c{i}" unitRef="usd" decimals="-3">{v}</{prefix}:{c}>')
    return ('<?xml version="1.0"?><xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" '
            f'xmlns:{prefix}="http://x/{prefix}" xmlns:co="http://co">' + "".join(ctx) + "".join(fx) + "</xbrl>").encode()


SEG, PRD, GEO = "StatementBusinessSegmentsAxis", "ProductOrServiceAxis", "StatementGeographicalAxis"
# 52주 회사(10월 말 분기) — 회계연도 2025-02-02 ~ 2026-01-31, 분기 셋과 연간
FQ = [("2025-02-02", "2025-05-03"), ("2025-05-04", "2025-08-02"), ("2025-08-03", "2025-11-01"), ("2025-11-02", "2026-01-31")]


def ago(d: str, n=364) -> str:
    return (date.fromisoformat(d) - timedelta(days=n)).isoformat()


def quarter(i, vals, grow, acc_extra=()):
    s, e = FQ[i]
    out = []
    for m, v in vals.items():
        dims = {PRD: m} if m else {}
        out += [(dims, s, e, v), (dims, ago(s), ago(e), round(v / (1 + grow[m] / 100)))]
    return inst(out + list(acc_extra))


# ── 해석 ─────────────────────────────────────────────────────────────
def test_only_one_dimension_revenue_is_read():
    s, e = FQ[2]
    x = inst([({}, s, e, 1000), ({PRD: "LeisureMember"}, s, e, 600), ({SEG: "AMember", PRD: "LeisureMember"}, s, e, 77),
              ({SEG: "AMember", "ConsolidationItemsAxis": "OperatingSegmentsMember"}, s, e, 400), ({SEG: "BMember", "ConsolidationItemsAxis": "IntersegmentEliminationMember"}, s, e, 5),
              ({GEO: "US"}, s, e, 900), ({"StatementScenarioAxis": "ForecastMember"}, s, e, 3)])
    assert sorted((f.axis, f.member, f.v) for f in xs.facts(x)) == [("all", "", 1000), ("geo", "US", 900), ("prod", "LeisureMember", 600), ("seg", "AMember", 400)]


def test_the_account_is_chosen_per_axis():
    s, e = FQ[2]
    x = inst([({}, s, e, 1000, "Revenues"), ({}, s, e, 950), ({PRD: "AMember"}, s, e, 500), ({PRD: "BMember"}, s, e, 450), ({SEG: "ZMember"}, s, e, 1000, "Revenues")])
    got = {(f.axis, f.member): f.v for f in xs.facts(x)}
    assert got == {("all", ""): 950, ("prod", "AMember"): 500, ("prod", "BMember"): 450, ("seg", "ZMember"): 1000}


def test_a_quarter_is_paired_with_the_same_quarter_a_year_before():
    f = xs.facts(quarter(2, {"AMember": 150}, {"AMember": 50}, [({PRD: "AMember"}, FQ[0][0], FQ[2][1], 400)]))
    ps = {x[0].end.isoformat(): x[1] for x in xs.pairs(f, xs.QUARTER)}
    assert ps == {"2025-11-01": 100.0, ago("2025-11-01"): None}                   # 누적(9개월)은 분기가 아니다
    assert xs.ym(date(2025, 11, 1)) == xs.ym(date(2026, 10, 31))[:0] + "2025-10" and xs.ym(date(2026, 6, 27)) == "2026-06" and xs.ym(date(2026, 7, 4)) == "2026-06"


def test_korean_original_comes_with_korean_names():
    s, e = "2026-07-01", "2026-09-30"
    k = {"ConsolidatedAndSeparateFinancialStatementsAxis": "ConsolidatedMember"}
    x = inst([(k, s, e, 100), ({"ConsolidatedAndSeparateFinancialStatementsAxis": "SeparateMember"}, s, e, 80), (k | {"GeographicalAreasAxis": "EuropeMember"}, s, e, 30),
              (k | {"SegmentsAxis": "BeautyMember"}, s, e, 90)], prefix="ifrs-full", con="Revenue")
    lab = ('<link:linkbase xmlns:link="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink"><link:labelLink>'
           '<link:loc xlink:label="l1" xlink:href="a.xsd#entity00126380_BeautyMember"/><link:label xlink:label="t1" xlink:role="http://www.xbrl.org/2003/role/label">화장품 사업부 [구성요소]</link:label>'
           '<link:label xlink:label="t1" xlink:role="http://www.xbrl.org/2003/role/verboseLabel">긴 이름</link:label>'
           '<link:labelArc xlink:from="l1" xlink:to="t1"/></link:labelLink></link:linkbase>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("entity.xbrl", x)
        z.writestr("entity_lab-ko.xml", lab)
        z.writestr("entity_lab-en.xml", "<broken")
    xml, names = xs.dart_zip(b.getvalue())
    assert sorted((f.axis, f.v) for f in xs.facts(xml)) == [("all", 100), ("geo", 30), ("seg", 90)]
    assert xs.member_name("BeautyMember", names) == "화장품 사업부" and xs.member_name("EuropeMember", names) == "유럽"


def test_names_without_labels_are_readable():
    assert [xs.member_name(m) for m in ("SnackAndSeasonalMember", "GreaterChinaSegmentMember", "US", "PetFoodProductsMember", "EMEAMember")] == \
        ["간식·시즌", "중화권", "미국", "Pet Food Products", "유럽·중동·아프리카"]


# ── 수집 ─────────────────────────────────────────────────────────────
class Src:
    """두 해치 보고서를 내는 가짜 원천."""

    def __init__(self, docs, ids=None):
        self.d, self.ids, self.reads, self.fail = docs, ids, [], {}

    def ident(self, k):
        if self.ids is not None and k not in self.ids:
            raise LookupError("SEC 티커 목록에서 못 찾았습니다")
        return k, k

    def docs(self, oid):
        return [{"acc": a, "form": "10-Q", "filed": a} for a in sorted(self.d, reverse=True)]

    def read(self, oid, d):
        self.reads.append(d["acc"])
        if d["acc"] in self.fail:
            raise self.fail[d["acc"]]
        return self.d[d["acc"]], {}

    def total(self, oid):
        return []


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    monkeypatch.setattr(cg, "universe", lambda: [("US", "FIVE", "유통")])
    return tmp_path


def _docs(m=1_000_000):
    v = {"": 1000 * m, "LeisureMember": 500 * m, "SnackAndSeasonalMember": 400 * m}
    g = [{"": 10, "LeisureMember": 10, "SnackAndSeasonalMember": 30}, {"": 12, "LeisureMember": 15, "SnackAndSeasonalMember": 20}, {"": 20, "LeisureMember": 45, "SnackAndSeasonalMember": 5}]
    out = {f"a{i}": quarter(i, v, g[i]) for i in range(3)}
    s, e = FQ[0][0], FQ[3][1]
    fy = {"": (4500, 3700), "LeisureMember": (2300, 1600), "SnackAndSeasonalMember": (1500, 1400)}
    out["a3"] = inst([r for k, (a, b) in fy.items() for r in (({PRD: k} if k else {}, s, e, a * m), ({PRD: k} if k else {}, ago(s), ago(e), b * m))])
    return out


def _rows():
    con = cg.connect()
    try:
        return {(r["axis"], r["n"]): r for r in cg.rows(con)}
    finally:
        con.close()


def test_growth_turns_are_ranked_by_how_much_they_moved(db):
    docs = _docs()
    del docs["a3"]
    cg.sync(out=lambda *_: None, src={"US": lambda: s}, now=NOW) if (s := Src(docs)) else None
    r = _rows()
    le, sn, al = r[("prod", "레저용품")], r[("prod", "간식·시즌")], r[("all", "")]
    assert (le["ym"], le["y"], le["yp"], le["turn"], le["ty"], le["rank"]) == ("2025-10", 45.0, 15.0, 30.0, 20.0, True)
    assert sn["turn"] == -15.0 and al["y"] == 20.0 and not al["rank"]
    assert [x[0] for x in le["ser"]] == ["2024-04", "2024-07", "2024-10", "2025-04", "2025-07", "2025-10"] and le["ser"][0][2] is None


def test_the_fourth_quarter_is_the_year_minus_three(db):
    cg.sync(out=lambda *_: None, src={"US": lambda: Src(_docs())}, now=NOW)
    le = _rows()[("prod", "레저용품")]
    py = 1600 - sum(500 / (1 + g / 100) for g in (10, 15, 45))
    assert le["ym"] == "2026-01" and le["how"] == "y" and le["v"] == 800e6 and le["s"] == "2025-11-02" and le["y"] == pytest.approx((800 / py - 1) * 100, abs=.1)
    # 앞 분기가 하나라도 없으면 만들지 않는다
    con = cg.connect()
    con.execute("DELETE FROM q")
    con.commit()
    d = _docs()
    cg.save(con, "US:FIVE", "a0", xs.facts(d["a0"]), {})
    cg.save(con, "US:FIVE", "a3", xs.facts(d["a3"]), {})
    assert not con.execute("SELECT 1 FROM q WHERE how='y'").fetchall()
    con.close()


def test_uneven_quarters_still_find_the_three_before(db):
    """펩시코처럼 12·12·12·16주 — 석 달 간격이 아니어도 날짜로 찾는다."""
    con = cg.connect()
    cut = ["2024-12-29", "2025-03-22", "2025-06-14", "2025-09-06", "2025-12-27"]
    span = [((date.fromisoformat(a) + timedelta(days=1)).isoformat() if i else a, b) for i, (a, b) in enumerate(zip(cut, cut[1:]))]
    for i, (s, e) in enumerate(span[:3]):
        cg.save(con, "US:PEP", f"p{i}", xs.facts(inst([({SEG: "AMember"}, s, e, 100e6 + i), ({SEG: "AMember"}, ago(s), ago(e), 80e6)])), {})
    cg.save(con, "US:PEP", "fy", xs.facts(inst([({SEG: "AMember"}, cut[0], cut[4], 450e6), ({SEG: "AMember"}, ago(cut[0]), ago(cut[4]), 360e6)])), {})
    got = con.execute("SELECT v, py, ym FROM q WHERE how='y' ORDER BY ym").fetchall()
    con.close()
    assert got == [(120e6, None, "2024-12"), (450e6 - 300e6 - 3, 120e6, "2025-12")]


def test_a_reshuffled_year_does_not_make_a_fourth_quarter(db):
    con = cg.connect()
    d = _docs()
    for a in ("a0", "a1", "a2"):
        cg.save(con, "US:FIVE", a, xs.facts(d[a]), {})
    s, e = FQ[0][0], FQ[3][1]
    cg.save(con, "US:FIVE", "a3", xs.facts(inst([({PRD: "LeisureMember"}, s, e, 1200e6), ({PRD: "LeisureMember"}, ago(s), ago(e), 1100e6)])), {})
    assert not con.execute("SELECT 1 FROM q WHERE how='y'").fetchall()
    con.close()


def test_a_report_is_read_once_and_a_failed_one_again(db):
    s = Src(_docs())
    s.fail["a2"] = OSError("끊김")
    cg.sync(out=lambda *_: None, src={"US": lambda: s}, now=NOW)
    assert s.reads == ["a0", "a1", "a2", "a3"]                       # 오래된 것부터
    s.fail, s.reads = {}, []
    cg.sync(out=lambda *_: None, src={"US": lambda: s}, now=NOW)
    assert s.reads == ["a2"]


def test_a_blocked_source_stops_and_the_other_country_goes_on(db, monkeypatch):
    monkeypatch.setattr(cg, "universe", lambda: [("US", "FIVE", "유통"), ("US", "NKE", "의류"), ("KR", "농심", "식음료")])
    us, kr, out = Src(_docs()), Src(_docs()), []
    us.fail = {f"a{i}": cg.Blocked("403") for i in range(4)}
    got = cg.sync(out=out.append, src={"US": lambda: us, "KR": lambda: kr}, now=NOW)
    assert got["dead"] == {"US": "403"} and got["left"] == 2 and us.reads == ["a0"] and len(kr.reads) == 4
    assert "US 403" in page.payload()["dead"] and "⚠️ US 403" in page.render(page.payload())


def test_repeated_errors_are_treated_as_blocked(db, monkeypatch):
    monkeypatch.setattr(cg, "universe", lambda: [("US", f"T{i}", "유통") for i in range(9)])
    s = Src(_docs())
    s.fail = {f"a{i}": OSError("403 Forbidden") for i in range(4)}
    got = cg.sync(out=lambda *_: None, src={"US": lambda: s}, now=NOW)
    assert len(s.reads) == 8 and "US" in got["dead"]


def test_small_old_and_subtotal_rows_stay_out_of_the_ranking(db):
    con = cg.connect()
    with con:
        con.execute("INSERT INTO co VALUES('US:FIVE','US','FIVE','FIVE','유통','','')")
    v = {"": 1000e6, "TinyMember": 5e6, "WholeMember": 990e6, "IntersegmentSalesMember": 300e6, "GoneMember": 400e6}
    g = dict.fromkeys(v, 10)
    cg.save(con, "US:FIVE", "a1", xs.facts(quarter(1, v, g)), {})
    del v["GoneMember"]
    cg.save(con, "US:FIVE", "a2", xs.facts(quarter(2, v, dict.fromkeys(v, 50))), {})
    con.close()
    r = {k[1]: x for k, x in _rows().items()}
    assert set(r) == {"", "Tiny", "Gone"} and not r["Tiny"]["rank"] and r["Gone"]["old"] and not r["Gone"]["rank"]


def test_check_says_what_is_missing(db, monkeypatch):
    out = []
    assert cg.check(out.append) == 2
    monkeypatch.setattr(cg, "universe", lambda: [("US", "FIVE", "유통"), ("US", "ZZZ", "유통")])
    cg.sync(out=lambda *_: None, src={"US": lambda: Src(_docs(), ids={"FIVE"})}, now=NOW)
    assert cg.check(out.append) == 1                                 # 한국 부문이 하나도 없다
    t = "\n".join(out)
    assert "✅ 미국 2곳 · 회사 매출 1곳 · 부문까지 1곳" in t and "못 찾았습니다: ZZZ" in t and "❌ 한국" in t
    out.clear()
    cg.why("FIVE", out.append, src={"US": lambda: Src(_docs())})
    assert any("레저용품" in x and "전년비" in x for x in out)


def test_a_known_code_wins_over_the_name():
    d = cg.DART.__new__(cg.DART)

    class X:
        def stock_code_to_corp_code(self, c):
            return {"003380": "00100"}.get(c)

        def find_by_name(self, n):
            return []
    d.dart = X()
    assert d.ident("하림지주") == ("00100", "003380")
    with pytest.raises(LookupError):
        d.ident("오에스피")


def test_the_dart_key_never_reaches_an_error(monkeypatch):
    import requests
    d = cg.DART.__new__(cg.DART)
    d.key = "SECRETKEY"

    def boom(url, params=None, timeout=0):
        raise requests.ConnectionError(f"{url}?crtfc_key={params['crtfc_key']}")
    monkeypatch.setattr(requests, "get", boom)
    with pytest.raises(RuntimeError) as e:
        d.read("x", {"acc": "1", "form": "11013"})
    assert "SECRETKEY" not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__

    class R:
        status_code, content = 200, "<result><status>020</status></result>".encode()
    monkeypatch.setattr(requests, "get", lambda *a, **k: R)
    with pytest.raises(cg.Blocked):
        d.read("x", {"acc": "1", "form": "11013"})
    R.content = b"<result><status>014</status></result>"
    assert d.read("x", {"acc": "1", "form": "11013"}) == (b"", {})


def test_dart_reports_map_to_their_codes(monkeypatch):
    d = cg.DART.__new__(cg.DART)
    d.key = "k"
    names = ["분기보고서 (2026.09)", "반기보고서 (2026.06)", "[기재정정]분기보고서 (2026.03)", "사업보고서 (2025.12)", "감사보고서제출", "[첨부추가]사업보고서 (2025.12)"]
    monkeypatch.setattr("trade.scripts.probe_dart_revenue._fetch_report_list", lambda k, c, days=0: [{"report_nm": n, "rcept_no": i, "rcept_dt": "x"} for i, n in enumerate(names)])
    assert [x["form"] for x in d.docs("c")] == ["11014", "11012", "11013", "11011"]


def test_the_list_is_clean():
    u = cg.universe()
    assert len({(a, k) for a, k, _c in u}) == len(u) and sum(a == "US" for a, _k, _c in u) > 100 and ("KR", "JYP Ent.", "레저·내구재") in u


# ── 화면 ─────────────────────────────────────────────────────────────
@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_browser_draws_ranking_and_detail(db, tmp_path):
    docs = _docs()
    del docs["a3"]
    cg.sync(out=lambda *_: None, src={"US": lambda: Src(docs)}, now=NOW)
    d = page.payload()
    i = next(n for n, r in enumerate(d["rows"]) if r["n"] == "레저용품")
    html = page.render(d)
    js = html[html.rindex("<script>") + 8:html.rindex("</script>")]

    def run(hash_, extra="", rows=None):
        h = tmp_path / "h.js"
        h.write_text("""
const els={},L={};function el(s){return els[s]||(els[s]={innerHTML:'',value:'',hidden:true,textContent:'',addEventListener(t,f){L[s+t]=f}})}
el('data').textContent=%s;global.location={hash:%s};global.window={addEventListener(t,f){L[t]=f},scrollTo(){}};
global.document={getElementById:el,querySelector:el,addEventListener(t,f){L[t]=f}};
%s
%s
console.log(JSON.stringify({main:el('#main').innerHTML,hits:el('#hits').innerHTML}));
""" % (json.dumps(json.dumps(d if rows is None else {"rows": rows})), json.dumps(hash_), js, "if(!location.hash){F.t='up';home()}" + extra), encoding="utf-8")
        p = subprocess.run(["node", str(h)], capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr[-800:]
        return json.loads(p.stdout)
    m = run("")["main"]
    a, b = m.index("<h2>성장 가속"), m.index("<h2>성장 둔화")
    assert a < m.index("<b>레저용품</b>") < b < m.index("<b>간식·시즌</b>") and "+30.0%p" in m and "-15.0%p" in m and "25년 8~10월" in m and "$500M" in m
    det = run(f"#i={i}")["main"]
    assert "회사 전체와 차이" in det and "+25.0%p" in det and "간식·시즌" in det and det.count("<rect") == 6 and det.count("<line") == 2
    more = [dict(d["rows"][i], c=f"가{n}", turn=float(n)) for n in (5, 9, 7)]
    assert re.findall("가[0-9]", run("", rows=more)["main"]) == ["가9", "가7", "가5"]
    allv = run("", "L.click({target:{closest:()=>({hasAttribute:k=>k==='data-t',getAttribute:()=>'co'})}});")["main"]
    assert "회사 전체 매출 성장" in allv and "레저용품" not in allv
    assert "<small>FIVE</small>" in run("", "el('#q').value='레저';L['#qinput'].call(el('#q'));")["hits"]
    assert "첫 수집을 기다리는 중" in run("", rows=[])["main"]
    evil = [dict(d["rows"][i], n="<img src=x>", c="<b>")]
    assert "<img" not in run("", rows=evil)["main"] and "<img" not in run("#i=0", rows=evil)["main"]
    used = {c for x in re.findall(r"class=[\"']([^\"']+)", html[html.index("<body>"):html.index("<script id=")] + m + det + allv) for c in x.split()}
    css = html[:html.index("</style>")]
    assert not [c for c in used if f".{c}" not in css]


def test_a_later_report_does_not_wipe_an_older_growth_rate(db):
    """새 보고서의 '1년 전' 칸이, 그 분기 보고서가 적어 둔 전년비를 지우면 추이가 끊긴다."""
    con = cg.connect()
    s, e = FQ[2]
    for a, k in (("a", 0), ("b", 1)):
        f = lambda d: (date.fromisoformat(d) + timedelta(days=364 * k)).isoformat()              # noqa: B023, E731
        cg.save(con, "US:FIVE", a, xs.facts(inst([({PRD: "AMember"}, f(s), f(e), 200 + k), ({PRD: "AMember"}, f(ago(s)), f(ago(e)), 100)])), {})
    got = con.execute("SELECT ym, v, py FROM q ORDER BY ym").fetchall()
    con.close()
    assert got == [("2024-10", 100, None), ("2025-10", 200, 100), ("2026-10", 201, 100)]


def test_a_nearby_period_is_not_a_year_ago():
    s, e = FQ[2]
    f = xs.facts(inst([({}, s, e, 10), ({}, ago(s, 330), ago(e, 330), 5)]))
    assert all(p is None for _f, p in xs.pairs(f, xs.QUARTER))


def test_the_previous_quarter_is_three_months_back_when_it_exists(db):
    con = cg.connect()
    with con:
        con.execute("INSERT INTO co VALUES('US:X','US','X','X','유통','','')")
        for ym, v in (("2026-06", 110), ("2026-07", 130), ("2026-08", 150), ("2026-10", 120)):
            con.execute("INSERT INTO q VALUES('US:X','geo','US',?,'2026-08-01','2026-10-31',?,100,'','a')", (ym, v))
    con.close()
    assert next(iter(_rows().values()))["yp"] == 30.0


def test_every_us_company_has_a_name():
    us = {k for a, k, _c in cg.universe() if a == "US"}
    assert set(cg.KO) == us and not us & cg.NO_10Q and {"삼양식품", "하림지주", "JYP Ent."} <= {k for a, k, _c in cg.universe() if a == "KR"}


def test_it_is_scheduled_and_linked():
    ins = open("deploy/install.sh", encoding="utf-8").read()
    assert ins.count("consumer-growth.timer") == 3 and "consumer-growth.service" in ins
    assert open("bot/dashboard.py", encoding="utf-8").read().count('href="consumer_growth.html"') == 2
