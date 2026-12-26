"""🔢 긴 재무 — 공시 원본 읽기, 4분기 계산, 분할, 회계연도, 검산, 시장별 원천, 저장, 화면. 네트워크 0."""
from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from bot import longfin as lf
from bot import longfin_page as page


def F(start, end, val, filed, form="10-Q", accn=None, fy=None):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": accn or filed, "fy": fy} if start else {"end": end, "val": val, "filed": filed, "form": form, "accn": accn or filed, "fy": fy}


QE = {y: [f"{y - 1}-10-31", f"{y}-01-31", f"{y}-04-30", f"{y}-07-31"] for y in range(2023, 2027)}


def firm(**extra):
    """7월 결산 회사 — 손익은 분기 단독과 누적, 현금흐름은 누적만. 분기 매출 = 100·110·120·130 × (해 − 2022)."""
    rev, ni, ocf, eps, assets = [], [], [], [], []
    for y in (2023, 2024, 2025, 2026):
        s, m = f"{y - 1}-08-01", y - 2022
        starts = [s, f"{y - 1}-11-01", f"{y}-02-01", f"{y}-05-01"]
        cum = 0
        for i, e in enumerate(QE[y]):
            v = (100 + 10 * i) * m * 1e6
            cum += v
            form, filed = ("10-K", f"{y}-09-15") if i == 3 else ("10-Q", (f"{y - 1}-12-05", f"{y}-03-05", f"{y}-06-05")[i])
            fy = y
            if i < 3:
                rev.append(F(starts[i], e, v, filed, form, fy=fy))
                ni.append(F(starts[i], e, v / 10, filed, form, fy=fy))
                eps.append(F(starts[i], e, v / 10 / 1e6, filed, form, fy=fy))
            if i:
                rev.append(F(s, e, cum, filed, form, fy=fy))
                ni.append(F(s, e, cum / 10, filed, form, fy=fy))
            if i == 3:
                eps.append(F(s, e, cum / 10 / 1e6, filed, form, fy=fy))
            ocf.append(F(s, e, cum / 5, filed, form, fy=fy))
            assets.append(F(None, e, 1000e6 * m + i, filed, form, fy=fy))
    u = lambda xs, n="USD": {"units": {n: xs}}                                              # noqa: E731
    g = {"Revenues": u(rev), "NetIncomeLoss": u(ni), "NetCashProvidedByUsedInOperatingActivities": u(ocf), "EarningsPerShareDiluted": u(eps, "USD/shares"), "Assets": u(assets)}
    return {"entityName": "시험", "facts": {"us-gaap": g | extra}}


def test_quarters_are_made_from_what_the_company_filed():
    t = lf.from_sec(firm(), [])
    assert [x["p"] for x in t["a"]] == ["FY2023", "FY2024", "FY2025", "FY2026"] and t["a"][-1]["v"]["rev"] == 460 * 4e6
    q = t["q"][-4:]
    assert [x["p"] for x in q] == ["FY2026 1분기", "FY2026 2분기", "FY2026 3분기", "FY2026 4분기"]
    assert [x["v"]["rev"] / 4e6 for x in q] == [100, 110, 120, 130] and [x["v"]["ocf"] / 0.8e6 for x in q] == [100, 110, 120, 130]
    assert "rev" in q[3]["c"] and "rev" not in q[2]["c"] and "ocf" in q[1]["c"]              # 우리가 뺀 값만 표시
    assert round(q[3]["v"]["eps"], 6) == 52 and "eps" in q[3]["c"]
    assert t["chk"][0]["ok"] == t["chk"][0]["of"] > 0


def test_twelve_month_totals_are_not_fiscal_years():
    """아마존은 분기마다 최근 열두 달 합도 낸다 — 회계연도로 읽으면 해가 넷이 된다(2026-12-26 실측)."""
    d = firm()
    d["facts"]["us-gaap"]["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"] += [F("2025-02-01", "2026-01-31", 9e9, "2026-03-05", fy=2026)]
    d["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"] += [F("2025-02-01", "2026-01-31", 9e9, "2026-03-05", fy=2026)]
    assert [x["p"] for x in lf.from_sec(d, [])["a"]] == ["FY2023", "FY2024", "FY2025", "FY2026"]


def test_years_reported_by_a_former_company_still_count():
    """브로드컴은 법인을 바꿔 옛 해가 비교 숫자로만 남아 있다 — 그 해를 버리지 않는다."""
    d = firm()
    for k in d["facts"]["us-gaap"].values():
        for fs in k["units"].values():
            fs[:] = [dict(f, filed="2024-09-15", form="10-K", accn="2024-09-15", fy=2024) if f["filed"] == "2023-09-15" else f for f in fs if f["filed"] == "2023-09-15" or f["filed"] > "2023-09-15"]
    assert [x["p"] for x in lf.from_sec(d, [])["a"]][0] == "FY2023"


def test_splits_reach_only_reports_filed_before_them():
    """분할 뒤에 낸 보고서는 이미 소급돼 있다 — 앞에 낸 것만 나눈다."""
    base, t = lf.from_sec(firm(), []), lf.from_sec(firm(), [("2025-12-01", 10.0)])
    e = lambda x: {a["p"]: a["v"]["eps"] for a in x["a"]}                                   # noqa: E731
    assert e(t)["FY2025"] == e(base)["FY2025"] / 10 and e(t)["FY2026"] == e(base)["FY2026"] and "10:1" in t["note"][0]
    assert t["a"][-2]["v"]["rev"] == base["a"][-2]["v"]["rev"]
    n = lf.from_sec(firm(), None)
    assert "eps" not in n["a"][-1]["v"] and "비웠습니다" in n["note"][0]


def test_a_renamed_line_and_a_corrected_year():
    d = firm()
    g = d["facts"]["us-gaap"]
    old = [f for f in g["Revenues"]["units"]["USD"] if f["end"] < "2025"]
    g["Revenues"]["units"]["USD"] = [f for f in g["Revenues"]["units"]["USD"] if f["end"] > "2025"]
    g["SalesRevenueNet"] = {"units": {"USD": old + [dict(f, val=f["val"] / 9) for f in g["Revenues"]["units"]["USD"]]}}
    a = lf.from_sec(d, [])["a"]
    assert a[0]["v"]["rev"] == 460e6 and a[-1]["v"]["rev"] == 460 * 4e6                      # 이름이 바뀐 해도 이어지고 일부만 담은 이름은 지지 않는다
    d = firm()                                                                              # 앞선 이름이 매출의 일부만 담은 회사
    g = d["facts"]["us-gaap"]
    g["SalesRevenueNet"] = {"units": {"USD": [dict(f) for f in g["Revenues"]["units"]["USD"]]}}
    g["Revenues"]["units"]["USD"] = [dict(f, val=f["val"] / 9) for f in g["Revenues"]["units"]["USD"]]
    assert lf.from_sec(d, [])["a"][-1]["v"]["rev"] == 460 * 4e6
    d = firm()
    d["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(F("2024-08-01", "2025-07-31", 2000e6, "2026-09-15", "10-K", "2026-09-15", 2026))
    t = lf.from_sec(d, [])
    assert t["a"][2]["v"]["rev"] == 2000e6 and next(x for x in t["q"] if x["p"] == "FY2025 4분기")["v"]["rev"] == 390e6   # 고쳐 낸 연간에서 고치기 전 분기를 빼지 않는다
    assert any("FY2025" in b for b in t["chk"][0]["bad"])


def test_our_lines_are_marked_and_filed_lines_are_kept():
    t = lf.finish({"a": [{"p": "FY1", "end": "2025-12-31", "v": {"rev": 100, "cogs": 40, "op": 20, "da": -5, "ocf": 30, "capex": -10, "assets": 90, "eq": 50, "mkt": 3, "gna": 4}, "c": []}], "q": []})
    v = t["a"][0]["v"]
    assert (v["gp"], v["ebitda"], v["fcf"], v["liab"], v["sga"], v["capex"]) == (60, 25, 20, 40, 7, 10) and set(t["a"][0]["c"]) == {"gp", "ebitda", "fcf", "liab", "sga"} and "mkt" not in v
    k = lf.finish({"a": [{"p": "FY1", "end": "2025-12-31", "v": {"rev": 100, "cogs": 40, "gp": 55, "ebitda": 99, "op": 1, "da": 1}, "c": []}], "q": []})
    assert k["a"][0]["v"]["ebitda"] == 99 and k["chk"][1] == {"n": "매출 − 원가 = 총이익", "ok": 0, "of": 1, "bad": ["FY1(+9.1%)"]} and k["chk"][0]["of"] == 0


def test_quarter_names_follow_the_fiscal_year():
    f = {"2026-01-25": "FY2026"}
    assert [lf.qname(e, f) for e in ("2025-04-27", "2025-10-26", "2026-01-25", "2026-04-26", "2027-01-31")] == ["FY2026 1분기", "FY2026 3분기", "FY2026 4분기", "FY2027 1분기", "FY2027 4분기"]


def test_korea_uses_one_kind_of_profit_and_says_which():
    fin = lambda n, own=True: {"매출": 100 * n, "영업이익": 10 * n, "당기순이익": 8 * n, "EPS": 50.0 * n, "자산총계": 9, "자본총계": 5, "부채총계": 4} | ({"지배주주순이익": 7 * n} if own else {})   # noqa: E731
    a = [{"year": y, "fs_div": "CFS", "financials": fin(4)} for y in (2024, 2025)]
    q = [{"year": 2025, "quarter": n, "fs_div": "CFS", "financials": fin(1)} for n in (1, 2, 3, 4)]
    t = lf.from_dart(a, q, [("2025-09-01", 5.0)])
    assert t["a"][-1]["v"]["ni"] == 28 and "지배주주" in t["note"][0] and t["src"] == "DART 정기보고서(연결)" and t["chk"][0]["ok"] == 2
    assert t["a"][0]["v"]["eps"] == 40 and t["a"][1]["v"]["eps"] == 200 and [x["v"]["eps"] for x in t["q"]] == [10, 10, 50, 50]
    assert "rev" in t["q"][3]["c"] and "rev" not in t["q"][0]["c"]
    a[0]["financials"] = fin(4, own=False) | {"_component_accounts": {"매출": "이자수익"}}
    t = lf.from_dart(a, q, None)
    assert t["a"][-1]["v"]["ni"] == 32 and "총액" in t["note"][0] and any("이자수익" in n for n in t["note"]) and "eps" not in t["a"][-1]["v"]


def test_taiwan_flows_are_cumulative_and_profit_is_not():
    ds = ["2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31"]
    r = lambda d, t, v: {"date": d, "type": t, "value": v}                                  # noqa: E731
    t = lf.from_finmind([r(d, "Revenue", 10) for d in ds] + [r(d, "EPS", 2.0) for d in ds], [r(d, "TotalAssets", 100 + i) for i, d in enumerate(ds)], [r(d, "CashFlowsFromOperatingActivities", 5 * (i + 1)) for i, d in enumerate(ds)])
    assert [x["v"]["ocf"] for x in t["q"]] == [5, 5, 5, 5] and t["a"][0]["v"] == {"rev": 40, "eps": 8.0, "assets": 103, "ocf": 20} and "ocf" in t["q"][1]["c"] and "ocf" not in t["q"][0]["c"]


def test_yahoo_is_said_to_be_short():
    fin = {"income_statement": {"annual": [{"period": "2025-03-31", "Total Revenue": 5, "Net Income": 1}], "quarterly": [{"period": "2025-06-30", "Total Revenue": 2}]}, "cash_flow": {"annual": [{"period": "2025-03-31", "Capital Expenditure": -3, "Operating Cash Flow": 4}]}}
    t = lf.from_yahoo(fin, "JPY")
    assert t["a"][0]["v"]["fcf"] == 1 and t["q"][0]["p"] == "FY2026 1분기" and "연간 1년, 분기 1개" in t["note"][0]
    with pytest.raises(LookupError):
        lf.from_yahoo({}, "JPY")


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_LONGFIN", str(tmp_path / "lf"))
    monkeypatch.setattr(lf, "_splits", lambda tk: [])
    return tmp_path


def test_saved_tables_are_reused_and_survive_a_dead_source(box, monkeypatch):
    calls = []

    def us(tk, sp):
        calls.append(tk)
        if len(calls) > 1:
            raise OSError("막힘")
        return lf.from_sec(firm(), sp)
    monkeypatch.setattr(lf, "_us", us)
    monkeypatch.setattr(lf, "_yahoo", lambda *_: pytest.fail("옛 저장분이 있으면 그것을 준다"))
    a = lf.get("NVDA", now=1000.0)
    assert lf.get("NVDA", now=1000.0 + lf.TTL - 1) == a and calls == ["NVDA"]
    b = lf.get("NVDA", now=1000.0 + lf.TTL + 1)
    assert "OSError" in b["stale"] and b["a"] == a["a"]


def test_a_blocked_filing_source_falls_back_and_says_so(box, monkeypatch):
    monkeypatch.setattr(lf, "_us", lambda *_: (_ for _ in ()).throw(LookupError("SEC 에 없는 종목입니다")))
    monkeypatch.setattr(lf, "_yahoo", lambda tk, sp: lf.from_yahoo({"income_statement": {"annual": [{"period": "2025-12-31", "Total Revenue": 5}]}}, "USD"))
    t = lf.get("ABC", now=0.0)
    assert "SEC 에 없는 종목" in t["note"][0] and t["part"] is True
    monkeypatch.setattr(lf, "_yahoo", lambda *_: (_ for _ in ()).throw(LookupError("야후에 재무 자료가 없습니다")))
    with pytest.raises(LookupError, match="야후"):
        lf.get("ABCD", now=0.0)
    assert page.api("ABCD")["error"] == "야후에 재무 자료가 없습니다"


def test_the_tab_draws_and_switches(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    t = lf.from_sec(firm(), []) | {"t": "X", "when": "지금"}
    t["note"].append("<b>")
    (tmp_path / "t.js").write_text("""var E={},D={};function el(i){return E[i]=E[i]||{innerHTML:'',textContent:'',style:{},scrollLeft:0,scrollWidth:9,classList:{contains:function(){return false}},querySelector:function(){return this}}}
var window={},NOAH_TICKER='X',NOAH_BASE='/',document={getElementById:el,addEventListener:function(k,f){D[k]=f}},url='',fetch=function(u){url=u;return Promise.resolve({json:function(){return Promise.resolve({ok:true,t:""" + json.dumps(t) + """})}})};
function hit(sel,attr,v){D.click({target:{closest:function(s){return s===sel?{getAttribute:function(){return v}}:null}}})}
""" + page.js() + """
hit('.si-tab[data-pane="si-longfin"]');setTimeout(function(){var out=[url,E['si-lf-body'].innerHTML];hit('[data-lfset]','','k:q');out.push(E['si-lf-body'].innerHTML);hit('[data-lfset]','','st:cf');out.push(E['si-lf-body'].innerHTML);hit('tr[data-lf]','','ocf');out.push(E['si-lf-body'].innerHTML);console.log(JSON.stringify(out))},80);""", encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    url, a, q, cf, one = json.loads(r.stdout)
    assert url == "/api/longfin?ticker=X" and "1,840" in a and "+33.3%" in a and "<b>" not in a.replace("<b>", "", 0).split("출처")[0][-40:] and "&lt;b&gt;" in a
    assert "FY2026 4분기" in q and 'title="공시된 값이 아니라' in q and "영업활동현금흐름" in cf and "매출액</td>" not in cf
    assert cf.count("<figure>") == 1 and one.count("<figure>") == 0


def test_the_tab_is_wired_and_styled():
    import re
    from bot import dashboard as d
    from bot import dashboard_server as ds
    s = open(d.__file__, encoding="utf-8").read()
    assert 'data-pane="si-longfin"' in s and "_longfin_pane()" in s and '"/api/longfin"' in open(ds.__file__, encoding="utf-8").read()
    p = page.pane()
    used = set(re.findall(r"\blf-[a-z]+", re.sub(r"<style>.*?</style>", "", p, flags=re.S))) - {"lf-set"}
    assert not {c for c in used if f".{c}" not in page.CSS and f"si-{c}" not in p and f"data-{c}" not in p}
