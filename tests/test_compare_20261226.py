"""종목 비교(TenQ 5단계) — 같은 식의 배수·환율·한 부분 실패·화면."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess

import pytest

from bot import compare as c
from bot import compare_page as page

ENDS = [f"{y}-{m}" for y in range(2024, 2027) for m in ("03-31", "06-30", "09-30", "12-31")][:11]


def v(r, op=20., **k):
    return {"rev": r, "gp": r * .5, "op": op, "ni": op / 2, "ocf": 15., "capex": 5., "fcf": 10., "rd": 5., "inv": 30., "eq": 200., "assets": 500., "liab": 300., "ca": 90., "cl": 60., **k}


def fin(cur="USD", n=11, q=None, a=None):
    return {"cur": cur, "src": "SEC EDGAR", "note": [], "q": [{"p": f"Q{i}", "end": e, "v": v(100. + i), "c": []} for i, e in enumerate(ENDS[:n])] if q is None else q,
            "a": [{"p": f"FY{y}", "end": f"{y}-12-31", "v": v(400. * 1.1 ** (y - 2019)), "c": []} for y in range(2019, 2026)] if a is None else a}


RAW = {"price": 50., "mcap": 4000., "currency": "USD", "name": "Acme, Inc.", "forwardPE": 12., "dy": 1.5, "w52h": 60., "w52l": 40., "target": 60., "ts": "12-26 10:00"}


@pytest.fixture(autouse=True)
def _alone(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "_QUOTES", {})
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "e.db"))
    monkeypatch.setattr("bot.market_favorites.get_favorites", lambda **k: [])


def one(raw=RAW, t=None, tk="ACME", fx=lambda x: {"USD": 1400., "KRW": 1., "TWD": 45.}[x]):
    return c.one(tk, live=lambda _t: {"raw": raw}, fin=lambda _t: t or fin(), fx=fx)


def test_every_multiple_is_cap_over_the_last_four_quarters():
    d = one()
    rev = 107 + 108 + 109 + 110
    assert d["ok"] and d["basis"] == "Q10까지 네 분기" and not d["note"]
    m = d["m"]
    assert m["per"] == pytest.approx(4000 / 40) and m["psr"] == pytest.approx(4000 / rev) and m["pbr"] == pytest.approx(20) and m["fcfy"] == pytest.approx(1)
    assert m["om"] == pytest.approx(80 / rev * 100) and m["roe"] == pytest.approx(20) and m["debt"] == pytest.approx(150) and m["cur"] == pytest.approx(150)
    assert m["g_rev"] == pytest.approx((rev / (103 + 104 + 105 + 106) - 1) * 100) and m["q_rev"] == pytest.approx((110 / 106 - 1) * 100)
    assert m["c3"] == pytest.approx(10) and m["c5"] == pytest.approx(10)
    assert (m["fper"], m["dy"], m["w52"]) == (12., 1.5, 50.) and d["cap"] == 4000 * 1400
    json.dumps(d)


def test_adr_multiples_cross_the_currency_through_won():
    d = one(t=fin("TWD"))
    assert d["m"]["per"] == pytest.approx(4000 * 1400 / 45 / 40) and d["fcur"] == "TWD" and d["krw"] == 45


def test_missing_rate_blanks_cap_multiples_but_keeps_margins():
    def fx(x):
        if x == "TWD":
            raise RuntimeError("x")
        return 1400.
    d = one(t=fin("TWD"), fx=fx)
    assert "per" not in d["m"] and "fcfy" not in d["m"] and d["m"]["om"] and any("환율(USD→TWD)" in n for n in d["note"])
    assert "per" not in one(t=fin("TWD"), fx=lambda x: None)["m"]


def test_same_currency_needs_no_rate_for_multiples():
    d = one(fx=lambda x: None)
    assert d["m"]["per"] == pytest.approx(100) and d["cap"] is None


def test_loss_has_no_per_and_says_so():
    q = [{"p": f"Q{i}", "end": e, "v": v(100., -20. if i > 6 else 20., eq=-5. if i == 10 else 200.), "c": []} for i, e in enumerate(ENDS)]
    d = one(t=fin(q=q))
    assert "per" not in d["m"] and d["why"]["per"] == "적자" and d["why"]["pbr"] == "마이너스" and "roe" not in d["m"] and "debt" not in d["m"]
    assert d["m"]["g_op"] == pytest.approx(-200)
    q = [{"p": f"Q{i}", "end": e, "v": v(100., 20. if i > 6 else -20.), "c": []} for i, e in enumerate(ENDS)]
    d = one(t=fin(q=q))
    assert d["why"]["g_op"] == "흑자전환" and "g_op" not in d["m"]


def test_falls_back_to_the_fiscal_year_when_quarters_have_a_hole():
    q = [x for x in fin()["q"] if x["end"] != "2026-03-31"]
    d = one(t=fin(q=q))
    assert d["basis"] == "FY2025" and d["m"]["psr"] == pytest.approx(4000 / (400 * 1.1 ** 6)) and d["m"]["g_rev"] == pytest.approx(10)
    assert one(t=fin(n=3))["basis"] == "FY2025" and one(t=fin(n=4, a=[]))["basis"] == "Q3까지 네 분기"
    old = fin(n=4)                                              # 분기가 연간보다 한참 낡았으면 연간
    assert one(t=old)["basis"] == "FY2025"
    e = one(t=fin(q=[], a=[]))
    assert e["ok"] and e["basis"] == "" and set(e["m"]) == {"fper", "dy", "w52"}


def test_roe_averages_equity_a_year_apart_and_doubled_quarters_are_refused():
    q = [{"p": f"Q{i}", "end": e, "v": v(100., eq=100. + 20 * i), "c": []} for i, e in enumerate(ENDS)]
    assert one(t=fin(q=q))["m"]["roe"] == pytest.approx(40 / ((300 + 220) / 2) * 100)
    dup = q[:-3] + [dict(q[-3]), dict(q[-3]), q[-3]]
    assert one(t=fin(q=dup, a=[]))["basis"] == ""


def test_a_failed_rate_is_reported_once():
    def fx(x):
        raise RuntimeError("x")
    assert len(one(fx=fx)["note"]) == 1


def test_a_line_missing_in_one_quarter_is_not_summed():
    q = fin()["q"]
    del q[-2]["v"]["ni"]
    d = one(t=fin(q=q))
    assert "per" not in d["m"] and "per" not in d["why"] and d["m"]["psr"]


def test_one_broken_part_leaves_the_rest():
    def no(_t):
        raise LookupError("DART 에 정기보고서 재무가 없습니다")
    d = c.one("ACME", live=lambda t: {"raw": RAW}, fin=no, fx=lambda x: 1400.)
    assert d["ok"] and d["price"] == 50 and d["note"] == ["재무: DART 에 정기보고서 재무가 없습니다"]
    d = c.one("NEW", live=lambda t: 1 / 0, fin=lambda t: fin(), fx=lambda x: 1400.)
    assert d["ok"] and d["m"]["om"] and "ZeroDivisionError" in d["note"][0] and "per" not in d["m"] and d["t"] == d["name"] == "NEW"
    d = c.one("NEW", live=lambda t: None, fin=no, fx=lambda x: 1400.)
    assert not d["ok"] and d["note"][0].startswith("현재가")


def test_quote_is_remembered_five_minutes_but_a_failure_is_not():
    n = []

    def live(t):
        n.append(t)
        return {"raw": RAW} if len(n) > 1 else None
    assert c.quote("A", live=live, now=1000.) == {}
    assert c.quote("A", live=live, now=1001.)["price"] == 50 and c.quote("A", live=live, now=1200.) and len(n) == 2
    c.quote("A", live=live, now=1400.)
    assert len(n) == 3


def test_yen_rate_does_not_use_the_hundred_unit_quote():
    kr = lambda: {"FX_USDKRW": {"close": 1400.}, "FX_JPYKRW": {"close": 900.}}                # noqa: E731
    assert c.krw_per("JPY", kr=kr, world=lambda: {"USDJPY": {"close": 155.}}) == pytest.approx(1400 / 155)
    assert c.krw_per("EUR", kr=kr, world=lambda: {"EURUSD": {"close": 1.1}}) == pytest.approx(1540)
    assert c.krw_per("USD", kr=kr) == 1400 and c.krw_per("KRW") == 1 and c.krw_per("CHF", kr=kr, world=dict) is None and c.krw_per("USD", kr=dict) is None


def test_target_prefers_our_brokers_then_the_consensus(monkeypatch):
    assert one()["goal"] == {"avg": 60., "n": 0, "u": pytest.approx(20)}
    monkeypatch.setattr("bot.targets.card", lambda t: {"s": {"avg": 55., "n": 3, "up": 2, "dn": 1, "x30": 1., "u": 99.}})
    g = one()["goal"]
    assert g["n"] == 3 and g["u"] == pytest.approx(10)
    monkeypatch.setattr("bot.targets.card", lambda t: 1 / 0)
    d = one()
    assert d["goal"] == {} and d["m"]["per"] and d["note"][0].startswith("목표가")


def test_latest_report_comes_without_fetching_financials_again(monkeypatch):
    def card(t, d="", *, fin=None):
        with pytest.raises(LookupError):
            fin(t)
        return {"r": {"d": "2026-10-30", "v": "상회", "g": 3., "x": -1., "name": "x"}}
    monkeypatch.setattr("bot.earn_results.card", card)
    assert one()["er"] == {"d": "2026-10-30", "v": "상회", "g": 3., "x": -1.}


def test_names(monkeypatch):
    monkeypatch.setattr("bot.market_favorites.get_favorites", lambda **k: [{"ticker": "acme", "name_kr": "애크미"}])
    assert c.name_of("ACME", RAW) == "애크미" and c.name_of("ZZ", RAW) == "Acme, Inc." and c.name_of("ZZ", {}) == "ZZ"
    monkeypatch.setattr("bot.dart_client.get_dart", lambda: type("D", (), {"stock_code_to_name": staticmethod(lambda x: {"005930": "삼성전자"}.get(x))}))
    assert c.name_of("005930.KS", {"name": "SamsungElec"}) == "삼성전자" and c.name_of("999999.KQ", {"name": "New"}) == "New"


def test_live_quote_hands_over_the_numbers_behind_the_ticker_page(monkeypatch):
    import yfinance as yf
    from bot import dashboard

    class T:
        info = {"currentPrice": 100., "marketCap": 1e9, "currency": "USD", "shortName": "Acme", "forwardEps": 5., "trailingEps": 4., "fiftyTwoWeekHigh": 120., "fiftyTwoWeekLow": 80., "targetMeanPrice": 130.}

        def __init__(self, t):
            pass
    monkeypatch.setattr(yf, "Ticker", T)
    monkeypatch.setattr("bot.world_quote.fetch_world_quote", lambda t: {"price": 110., "source": "x"})
    monkeypatch.setattr(dashboard, "_load_stored_stock_info", lambda t: None)
    q = dashboard.build_live_quote("ACME")
    r = q["raw"]
    assert (r["price"], r["name"], r["currency"], r["w52h"], r["target"]) == (110., "Acme", "USD", 120., 130.)
    assert r["mcap"] == pytest.approx(1.1e9) and f"{r['forwardPE']:.2f}x" == q["fmt"]["forwardPE"] == "22.00x"
    json.dumps(q)


def test_route(monkeypatch):
    from bot import dashboard_server as ds
    got = []
    monkeypatch.setattr(c, "one", lambda t: {"ok": True, "t": t})

    class H:
        path = "/api/compare?ticker=acme"
        _reply_json = staticmethod(lambda code, b: got.append((code, b)))
    ds.DashboardHandler._handle_compare(H)
    H.path = "/api/compare?ticker=%3Cx"
    ds.DashboardHandler._handle_compare(H)
    monkeypatch.setattr(c, "one", lambda t: 1 / 0)
    H.path = "/api/compare?ticker=B"
    ds.DashboardHandler._handle_compare(H)
    assert got[0] == (200, {"ok": True, "t": "ACME"}) and [x[0] for x in got] == [200, 400, 500]
    t = ast.parse(open(ds.__file__, encoding="utf-8").read())
    hit = [n for n in ast.walk(t) if isinstance(n, ast.If) and "'/api/compare'" in ast.unparse(n.test)]
    assert len(hit) == 1 and "self._handle_compare()" in ast.unparse(hit[0].body[0])


HARNESS = r"""
const fs=require('fs'),els={},h={},LS={cmp:process.argv[5]||''};
function el(id){return els[id]||(els[id]={id,innerHTML:'',textContent:'',value:'',hidden:false,addEventListener(t,f){h[id+t]=f},setAttribute(){},getBoundingClientRect(){return {left:0,width:600}}})}
global.document={getElementById:el,querySelectorAll(){return []},addEventListener(t,f){h[t]=f}};global.window=global;global.innerWidth=1200;global.addEventListener=()=>{};global.location={hash:process.argv[4],pathname:'/c'};
global.history={replaceState(a,b,u){out.url=u}};global.localStorage={getItem:k=>LS[k],setItem(k,v){LS[k]=v}};
const D=JSON.parse(process.argv[3]),out={urls:[]};
global.fetch=u=>{out.urls.push(u);const t=(u.match(/ticker=([\w.]+)/)||[])[1];let r;if(u.startsWith('api/compare'))r=D.o[t]||{ok:false,error:'없는 <종목>'};else if(u.startsWith('api/chart'))r=D.p[t]?{ok:true,chart:D.p[t]}:{ok:false};else if(u.startsWith('api/search'))r={ticker:u.includes('none')?null:'CC'};else r={favorites:[{ticker:'FAV',name_kr:'관심회사'}]};return Promise.resolve({json:()=>Promise.resolve(r)})};
eval([...fs.readFileSync(process.argv[2],'utf8').matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).filter(s=>s.includes('MAX='))[0]);
function click(k,v){h.click({target:{closest(s){return s==='['+k+']'?{getAttribute:n=>n==='data-set'?v[0]:n==='data-val'?v[1]:v}:s==='.find'?1:null}}})}
const wait=()=>new Promise(r=>setTimeout(r,20)),snap=()=>({tbl:els.tbl.innerHTML,cos:els.cos.innerHTML,px:els.px.innerHTML,pxr:els.pxr.innerHTML,pxn:els.pxn.textContent,tr:els.tr.innerHTML,trr:els.trr.innerHTML,note:els.note.innerHTML,msg:els.msg.textContent,url:out.url});
(async()=>{await wait();out.first=snap();h.change({target:{hasAttribute:()=>true,value:'op'}});out.op=els.trr.innerHTML;h.trpointermove({clientX:70});out.thover=els.trr.innerHTML;h.change({target:{hasAttribute:()=>true,value:'g'}});out.g=els.trr.innerHTML;h.change({target:{hasAttribute:()=>true,value:'inv'}});out.inv=els.trr.innerHTML;
h.pxpointermove({clientX:50});out.hover=els.pxr.innerHTML;h.pxpointerleave();click('data-x','AA');await wait();out.gone=snap();
els.q.value='관심';h.qinput();await wait();out.hits=els.hits.innerHTML;els.q.value='이름';h.qkeydown({key:'Enter'});await wait();out.added=snap();els.q.value='none';h.qkeydown({key:'Enter'});await wait();out.miss=els.msg.textContent;
click('data-set',['r','5y']);await wait();click('data-sets',String(SETS_AT));await wait();out.five=snap();click('data-add','ZZ');out.full=els.msg.textContent;console.log(JSON.stringify(out))})();
"""


def run(tmp_path, d, hash_, saved=""):
    (tmp_path / "p.html").write_text(page.render(), encoding="utf-8")
    (tmp_path / "h.js").write_text(HARNESS.replace("SETS_AT", str([n for n, _t in page.SETS].index("빅테크"))), encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "p.html"), json.dumps(d), hash_, saved], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page(tmp_path):
    q = [{"p": f"Q{i}", "end": e, "v": v(100., -20.), "c": []} for i, e in enumerate(ENDS)]
    o = {"AA": one(tk="AA"), "BB": one(raw={**RAW, "name": "<b>B</b>", "currency": "KRW", "mcap": 900.}, t=fin("KRW", q=q), tk="BB"), "CC": one(tk="CC")}
    days = [f"2026-{m:02d}-{x:02d}" for m in range(1, 7) for x in range(1, 28)]
    d = {"o": o, "p": {"AA": {"times": days, "close": [100. + i for i in range(len(days))]}, "BB": {"times": days[60:], "close": [None] + [50.] * (len(days) - 61)}}}
    r = run(tmp_path, d, "#t=AA,BB,NO")
    f = r["first"]
    assert f["url"] == "#t=AA,BB,NO" and "560만원" in f["tbl"] and "적자" in f["tbl"] and "없는 &lt;종목&gt;" in f["note"] and "못 받음" in f["tbl"] and "<b>B</b>" not in f["tbl"].replace("&lt;b&gt;", "")
    assert f["tbl"].count('class="best"') > 3 and "까지 네 분기" in f["tbl"] and "20.0배" in f["tbl"]
    row = f["tbl"].split(">PBR<small>")[1].split("</tr>")[0]
    assert row.index("20.0배") < row.index('class="best"') < row.index("4.5배")               # 더 싼 쪽에만 표시
    assert 'class="best"' not in f["tbl"].split(">선행 PER<small>")[1].split("</tr>")[0]              # 같은 값이면 표시하지 않는다
    # 주가: 늦게 시작한 BB 의 첫 값부터 — AA 도 그날부터 다시 견준다
    assert f["px"].count("<path") == 2 and f">+{round((100 + len(days) - 1) / 161 * 100) - 100}%<" in f["pxr"] and ">0%<" in f["pxr"] and "2026-03부터" in f["pxn"] and "NO" in f["pxn"]
    assert ">3만<" in r["op"] and ">-20<" in r["op"] and "2026-0" in r["hover"]
    assert f"{(110 / 106 - 1) * 100:.1f}%" in r["g"] and f"{30 / 440 * 100:.1f}%" in r["inv"]
    assert "AA" not in r["gone"]["cos"] and r["gone"]["url"] == "#t=BB,NO" and "var(--c1)" in r["gone"]["cos"] and "var(--c0)" not in r["gone"]["cos"]
    assert 'data-add="FAV"' in r["hits"] and "CC" in r["added"]["cos"] and "var(--c0)" in r["added"]["cos"] and "찾지 못했습니다" in r["miss"]
    assert "GOOGL" in r["five"]["cos"] and r["five"]["cos"].count('class="co"') == 5 and "5곳까지" in r["full"]
    assert any("ticker=BB&interval=1wk&range=5y" in u for u in r["urls"])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_hover_says_nothing_where_a_company_has_no_point(tmp_path):
    a, b = one(tk="AA"), one(raw={**RAW, "name": "Late"}, tk="BB")
    b["q"] = b["q"][-3:]
    a["q"] = a["q"][-10:]
    r = run(tmp_path, {"o": {"AA": a, "BB": b}, "p": {}}, "#t=AA,BB")
    assert "Late <b>—</b>" in r["thover"] and "Acme <b>—</b>" not in r["thover"]


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page_start_list(tmp_path):
    d = {"o": {}, "p": {}}
    assert run(tmp_path, d, "", "AA,BB")["first"]["url"] == "#t=AA,BB"
    assert run(tmp_path, d, "")["first"]["url"] == "#t=005930.KS,000660.KS,MU,SNDK"
    assert run(tmp_path, d, "#add=nvda", "AA,BB")["first"]["url"] == "#t=AA,BB,NVDA"
    assert run(tmp_path, d, "#add=NVDA", "A,B,C,D,E")["first"]["url"] == "#t=A,B,C,D,NVDA"


def test_every_table_row_has_a_source_and_links_exist():
    made = {"per", "fper", "pbr", "psr", "fcfy", "dy", "q_rev", "g_rev", "g_op", "c3", "c5", "gm", "om", "nm", "fm", "roe", "rdm", "debt", "cur", "w52", "price", "cap", "goal", "move", "er"}
    assert {r[0] for _n, rs in page.ROWS for r in rs} == made
    assert made - {"price", "cap", "goal", "move", "er"} <= set(one()["m"])
    from bot import agents, ai_stack, consumer_trends, humanoid, industry
    known = {co.tk for c_ in [*industry.ALL.values(), *ai_stack.CHAINS.values(), humanoid.MAP, agents.MAP] for co in c_.COS} | {tk for t in consumer_trends.TRENDS for _n, tk, _d in t.cos}
    known |= {"0522.HK", "GFS", "UMC", "TXN", "ADI", "STM", "NNE", "SO", "DUK", "086520.KQ", "SHEL", "COP", "VLO", "MPC", "1211.HK", "MT", "VKTX", "MSTR"}      # 명부 밖 — 하나씩 확인한 것
    assert not {t for _n, ts in page.SETS for t in ts.split()} - known
    assert all(2 < len(set(t.split())) == len(t.split()) <= c.MAX for _n, t in page.SETS) and len({n for n, _t in page.SETS}) == len(page.SETS)
    from bot.earn_results_page import bar
    from bot.longfin_page import pane
    assert "compare.html" in bar(page.PAGE) and "compare.html#add=" in pane() and 'id="si-lf-cmp"' in pane()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert 'href="compare.html"' in open(os.path.join(root, "bot/dashboard.py"), encoding="utf-8").read() and "regenerate_compare()" in open(os.path.join(root, "bot/telegram_bot.py"), encoding="utf-8").read()


def test_cli(monkeypatch, capsys):
    real = c.one
    monkeypatch.setattr(c, "one", lambda t: real(t, live=lambda _t: {"raw": RAW} if t == "A" else None, fin=lambda _t: fin() if t == "A" else (_ for _ in ()).throw(LookupError("없음")), fx=lambda x: 1400.))
    assert c.main(["a"]) == 0 and "PER 100.0배" in capsys.readouterr().out
    assert c.main(["b"]) == 1 and "재무: 없음" in capsys.readouterr().out


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_growth_is_drawn_by_ratio_so_one_giant_does_not_flatten_the_rest(tmp_path):
    """스무 배 오른 회사가 있어도 두 배는 어디서나 같은 높이다(사용자 2026-12-26 "비율기준으로 해야하지 않아")."""
    days = [f"2026-{m:02d}-{x:02d}" for m in range(1, 7) for x in range(1, 28)]
    n = len(days)
    big = [100. * 32 ** (i / (n - 1)) for i in range(n)]                     # 32배
    two = [50. * 2 ** (i / (n - 1)) for i in range(n)]                       # 2배
    d = {"o": {"AA": one(tk="AA"), "BB": one(tk="BB")}, "p": {"AA": {"times": days, "close": big}, "BB": {"times": days, "close": two}}}
    f = run(tmp_path, d, "#t=AA,BB")["first"]
    ys = [[float(y) for y in re.findall(r"[ML][\d.]+ ([\d.]+)", p)] for p in re.findall(r'<path[^>]* d="([^"]+)"', f["px"])]
    a, b = ys
    assert a[0] == pytest.approx(b[0], abs=.2) and (a[0] - a[-1]) / (b[0] - b[-1]) == pytest.approx(5, abs=.05)      # 32 = 2^5
    assert a[0] - a[n // 2] == pytest.approx(a[n // 2] - a[-1], abs=2)       # 꾸준히 오르면 곧은 선
    assert "+3,100%" in f["pxr"] and "+100%" in f["pxr"] and ">+900%<" in f["px"] and "비율" in f["pxn"]
