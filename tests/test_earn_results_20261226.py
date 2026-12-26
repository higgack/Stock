"""실적 발표 결과(TenQ 3단계) — 판정·수집·반응 창·화면."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from contextlib import closing
from datetime import date, datetime

import pytest

from bot import earn_results as er
from bot import earn_results_page as page

TODAY = date(2026, 11, 20)
NOW = datetime(2026, 11, 20, 7, 20, tzinfo=er.KST)


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "e.db"))
    with closing(er.connect()) as c:
        yield c


def us(**k):
    return {"symbol": "NVDA", "name": "NVIDIA", "date": "2026-11-18", "hour": "amc", "eps_estimate": 1.25, "eps_actual": 1.3, "revenue_estimate": 5.4e10,
            "revenue_actual": 5.7e10, "quarter": 3, "year": 2027, **k}


def get(con, tk):
    return [dict(r) for r in con.execute("SELECT * FROM rep WHERE tk=? ORDER BY d", (tk,))]


# ── 판정 ──
def test_verdict_uses_the_digits_the_screen_shows():
    assert er.verdict(1.3, 1.25) == "상회" and er.verdict(1.2, 1.25) == "하회"
    assert er.verdict(1.2549, 1.251) == "부합"
    assert er.verdict(None, 1) == er.verdict(1, None) == er.verdict(float("nan"), 1) == ""


def test_gap_is_blank_when_the_estimate_is_a_loss_or_near_zero():
    assert er.gap(1.3, 1.25) == pytest.approx(4)
    assert er.gap(1, -1) is None and er.gap(1, 0) is None and er.gap(.05, .01, .05) is None


def test_korea_judges_operating_profit_then_net_income():
    r = dict.fromkeys(er.COLS) | {"m": "kr", "op_e": 100., "op_a": 120., "ni_e": 50., "ni_a": 10.}
    assert er.judge(r) == ("상회", pytest.approx(20))
    assert er.judge(r | {"op_e": None})[0] == "하회"
    assert er.judge(r | {"op_e": None, "ni_e": None}) == ("", None)
    assert er.judge(r | {"op_e": -30., "op_a": 5.}) == ("상회", None)


# ── 미국 ──
def test_us_keeps_reported_rows_only_and_counts_those_without_estimates(con):
    rows = [us(), us(symbol="WAIT", eps_actual=None, revenue_actual=None), us(symbol="TINY", eps_estimate=None, revenue_estimate=0),
            us(symbol="LATE", date="2026-11-25"), us(symbol="REV", eps_estimate=None, eps_actual=None)]
    n, none, why = er.sync_us(con, TODAY, month=lambda y, m: (rows if m == 11 else [], ""))
    assert (n, none, why) == (2, 1, "")
    assert {r["tk"] for r in er.rows(con, "2026-01-01")} == {"NVDA", "REV"}
    x = next(r for r in er.rows(con, "2026-01-01") if r["tk"] == "REV")
    assert x["v"] == "상회" and x["g"] == pytest.approx(5.7 / 5.4 * 100 - 100)


def test_us_moved_date_replaces_the_old_row_and_failure_is_reported(con):
    er.sync_us(con, TODAY, month=lambda y, m: ([us(date="2026-11-17")] if m == 11 else [], ""))
    er.sync_us(con, TODAY, month=lambda y, m: ([us()] if m == 11 else [], ""))
    assert [r["d"] for r in get(con, "NVDA")] == ["2026-11-18"]
    assert er.sync_us(con, TODAY, month=lambda y, m: ([], "http"))[2] == "http" and get(con, "NVDA")


def test_changed_report_time_clears_the_measured_reaction(con):
    er.put(con, {"m": "us", "tk": "A", "d": "2026-11-18", "hour": ""})
    con.execute("UPDATE rep SET p0=1, p1=2, d0='x', d1='y'")
    er.put(con, {"m": "us", "tk": "A", "d": "2026-11-18", "hour": "", "eps_a": 1})
    assert get(con, "A")[0]["p1"] == 2
    er.put(con, {"m": "us", "tk": "A", "d": "2026-11-18", "hour": "amc"})
    assert get(con, "A")[0]["p1"] is None


# ── 한국 ──
Q = ["구분: 분기 잠정실적 (26년9월)", "매출액: 1.2조원 (전년동기 1.1조원 · 전년동기대비 +11.1%)", "영업이익: 1,234.5억원 (전년동기 -50억원 · 흑자전환)", "당기순이익: 900억원"]


def item(tk="005930", d="20261105", nm="연결재무제표기준영업(잠정)실적(공정공시)", detail=Q, name="삼성전자"):
    return {"stock_code": tk, "corp_name": name, "report_nm": nm, "date": d, "detail": detail, "url": "https://dart.fss.or.kr/x"}


def arch(*its):
    return lambda days_back: {"2026-11-05": list(its)}


def wise(d="2026/11/05(연결)", cons=(1000., 1100.), act=(900., 1234.)):
    return {"periods": ["2026/06", "2026/09"], "op": {"consensus": list(cons), "actual": list(act), "surprise": [0, 0], "yoy": [1., 25.]},
            "ni": {"consensus": [700., 800.], "actual": [650., 900.], "surprise": [0, 0], "yoy": [0, 0]}, "announce": ["2026/08/05(연결)", d], "unit": "억원"}


def test_card_lines_become_numbers():
    c = er.of_card(item())
    assert (c["kind"], c["mon"], c["rev_a"], c["rev_y"], c["op_a"], c["op_y"], c["turn"], c["ni_a"]) == ("q", 9, 12000, 11.1, 1234.5, None, "흑자전환", 900)
    m = er.of_card(item(detail=["구분: 월별 잠정실적 (26.09)", "매출액(당월): 1,000억원 (전월 +3.0% · 전년동월 -4.0%)", "매출액(누계): 9,000억원", "영업이익(당월): 50억원 (전월 +1.0% · 전년동월 +9.0%)",
                                "영업이익(전년동기): 50억원 (전년동기 40억원 · 전년동기대비 +25.0%)"]))
    assert (m["kind"], m["rev_a"], m["rev_y"], m["op_a"], m["op_y"]) == ("m", 1000, -4.0, 50, 25.0)
    y = er.of_card(item(nm="매출액또는손익구조30%(대규모법인은15%)이상변동", detail=["구분: 연간 결산 (연결)", "매출액: 5,000억원 (전기 4,000억원 · +25.0%)", "영업이익: -30억원 (전기 20억원 · 적자전환)"]))
    assert (y["kind"], y["rev_y"], y["op_a"], y["turn"]) == ("y", 25.0, -30, "적자전환")
    assert er.of_card(item(nm="영업실적등에대한전망(공정공시)")) is None and er.of_card(item(detail=[])) is None


def test_card_reads_what_the_real_parser_writes():
    """공시 파서의 실제 출력으로 — 줄 모양이 바뀌면 여기서 깨진다."""
    from bot.dart_feed import _provisional_lines
    txt = ("당기실적 (26년 9월) 매출액 당해실적 12,000 11,000 9.1 - 10,800 11.1 - 영업이익 당해실적 1,234 1,000 23.4 - 980 25.9 - 당기순이익 당해실적 900 800 12.5 - 700 28.6 -")
    c = er.of_card(item(detail=_provisional_lines(txt, 1e8)))
    assert c and (c["mon"], c["rev_a"], c["op_a"], c["op_y"], c["ni_a"]) == (9, 12000, 1234, 25.9, 900), _provisional_lines(txt, 1e8)


def test_korea_joins_filing_and_estimate(con):
    n, full, late = er.sync_kr(con, TODAY, load=arch(item()), wise=lambda tk, max_age: wise(), sleep=lambda s: 0)
    assert (n, full, late) == (2, 2, 0)
    old, new = get(con, "005930")
    assert (new["d"], new["op_e"], new["op_a"], new["op_y"], new["rev_a"], new["src"]) == ("2026-11-05", 1100, 1234, 25, 12000, "FnGuide·DART") and new["url"]
    assert old["d"] == "2026-08-05" and old["rev_a"] is None and old["url"] == ""


def test_korea_without_estimate_keeps_the_filing_and_later_upgrades_it(con):
    er.sync_kr(con, TODAY, load=arch(item()), wise=lambda tk, max_age: None, sleep=lambda s: 0, now=1e9)
    (r,) = get(con, "005930")
    assert r["src"] == "DART" and r["op_a"] == 1234.5 and r["op_e"] is None and er.judge(r)[0] == ""
    asked = []
    er.sync_kr(con, TODAY, load=arch(item()), wise=lambda tk, max_age: asked.append(tk), sleep=lambda s: 0, now=1e9 + 60)
    for i in range(1, 4):                                       # 네 번까지는 바로 다시 본다
        er.sync_kr(con, TODAY, load=arch(item()), wise=lambda tk, max_age: asked.append(tk), sleep=lambda s: 0, now=1e9 + 60 * i)
    assert len(asked) == 3
    er.sync_kr(con, TODAY, load=arch(item()), wise=lambda tk, max_age: wise("2026/11/06(연결)"), sleep=lambda s: 0, now=1e9 + 4e6)
    assert len(get(con, "005930")) == 1                         # 보름 지난 공시는 네 번에서 멈춘다
    er.sync_kr(con, date(2026, 11, 8), load=arch(item()), wise=lambda tk, max_age: wise("2026/11/06(연결)"), sleep=lambda s: 0, now=1e9 + 8e6)
    assert [r["d"] for r in get(con, "005930")] == ["2026-08-05", "2026-11-06"]   # 하루 다른 발표일은 한 건으로


def test_monthly_reporters_and_corrections_are_left_out():
    m = lambda mon: [f"구분: 월별 잠정실적 (26.{mon})", "매출액(당월): 100억원", "영업이익(당월): 5억원"]  # noqa: E731
    fs = lambda *its: [(x["d"], bool(x.get("monthly"))) for x in er.filings(TODAY, load=arch(*its))]    # noqa: E731
    assert fs(item(detail=m("10"))) == [("2026-11-05", True)]
    assert fs(item(detail=m("09"))) == [("2026-11-05", False)]
    assert fs(item(detail=m("09"), d="20261012"), item(detail=m("10"), d="20261110")) == [("2026-11-10", True), ("2026-10-12", True)]
    assert fs(item(nm="[기재정정]영업(잠정)실적(공정공시)"), item(nm="영업(잠정)실적(공정공시)(자회사의 주요경영사항)"), item(nm="주요사항보고서", tk="000001")) == []


def test_kr_limit_defers_instead_of_dropping(con, monkeypatch):
    monkeypatch.setattr(er, "WISE_MAX", 1)
    its = [item(tk=f"00000{i}") for i in range(3)]
    n, _f, late = er.sync_kr(con, TODAY, load=arch(*its), wise=lambda tk, max_age: None, sleep=lambda s: 0)
    assert (n, late) == (3, 2)


# ── 아시아 ──
def test_asia_waits_for_the_date_then_reads_the_result(con):
    cal = lambda mk: [{"symbol": "7203.T", "date": "2026-11-18", "name": "도요타"}, {"symbol": "6758.T", "date": "2026-11-30", "name": "소니"}] if mk == "JP" else []  # noqa: E731
    asked = []

    def table(tk):
        asked.append(tk)
        return [{"d": "2027-02-10", "e": 90., "a": None}, {"d": "2026-11-18", "e": 80., "a": 85.}, {"d": "2026-08-07", "e": 70., "a": 60.}]
    assert er.sync_asia(con, TODAY, cal=cal, table=table, paused=lambda: False) == (1, 0) and asked == ["7203.T"]
    (r,) = get(con, "7203.T")
    assert (r["d"], r["eps_e"], r["eps_a"], r["name"], er.judge(r)[0]) == ("2026-11-18", 80, 85, "도요타", "상회")
    assert er.sync_asia(con, TODAY, cal=lambda mk: [], table=table, paused=lambda: True) == (0, 0)
    late = lambda tk: [{"d": "2026-11-19", "e": 5., "a": None}]    # noqa: E731 — 발표일은 지났는데 원천이 아직 실제 값을 안 채웠다
    cal2 = lambda mk: [{"symbol": "0700.HK", "date": "2026-11-19", "name": "텐센트"}] if mk == "HK" else []  # noqa: E731
    assert er.sync_asia(con, TODAY, cal=cal2, table=late, paused=lambda: False) == (0, 1) and not get(con, "0700.HK")


# ── 주가 반응 ──
BARS = {"2026-11-13": 100., "2026-11-16": 110., "2026-11-17": 121., "2026-11-18": 90.}


@pytest.mark.parametrize("hour,want", [("bmo", (100, 110)), ("amc", (110, 121)), ("", (100, 121)), ("dmh", (100, 121))])
def test_reaction_window_follows_the_report_time(hour, want):
    p = er.pick(BARS, "2026-11-16", hour, "2026-11-30")
    assert (p["p0"], p["p1"]) == want


def test_reaction_needs_confirmed_and_near_closes():
    assert er.pick(BARS, "2026-11-17", "amc", "2026-11-17") is None      # 다음 날 봉은 아직 장중
    assert er.pick(BARS, "2026-11-18", "amc", "2026-11-30") is None
    assert er.pick({"2026-10-01": 1., "2026-11-17": 2.}, "2026-11-16", "", "2026-11-30") is None
    p = er.pick(BARS, "2026-11-14", "amc", "2026-11-30")                 # 토요일 발표
    assert (p["d0"], p["d1"]) == ("2026-11-13", "2026-11-16")


def test_prices_korea_from_daily_tables_us_from_yahoo(con):
    for r in ({"m": "kr", "tk": "005930", "d": "2026-11-05", "hour": ""}, {"m": "kr", "tk": "000660", "d": "2026-11-19", "hour": ""},
              {"m": "us", "tk": "BRK.B", "d": "2026-11-16", "hour": "bmo", "rev_e": 9e10}, {"m": "us", "tk": "SMALL", "d": "2026-11-16", "hour": "bmo", "rev_e": 1e7},
              {"m": "us", "tk": "MINE", "d": "2026-11-16", "hour": "amc", "rev_e": 1e7}):
        er.put(con, r)
    days, packs = [], []

    def table(d):
        days.append(d.isoformat())
        return {"005930": [1, 100. + d.day], "000660": [1, 5.]}

    def dl(syms, lo, hi):
        packs.append(syms)
        return {s: BARS for s in syms}, ""
    done, left, why = er.sync_px(con, NOW, table=table, download=dl, own={"MINE"}, sleep=lambda s: 0, paused=lambda: False)
    assert (done, why) == (3, "") and sorted(days) == ["2026-11-04", "2026-11-05", "2026-11-06"]
    assert packs == [["MINE", "BRK-B"]]
    s = get(con, "005930")[0]
    assert (s["d0"], s["p0"], s["d1"], s["p1"]) == ("2026-11-04", 104, "2026-11-06", 106)
    assert get(con, "BRK.B")[0]["p1"] == 110 and get(con, "MINE")[0]["p1"] == 121 and get(con, "SMALL")[0]["p1"] is None
    assert left == 1                                             # 다음 거래일을 기다리는 하이닉스


def test_missing_krx_day_is_not_counted_against_the_company(con):
    er.put(con, {"m": "kr", "tk": "005930", "d": "2026-11-05", "hour": ""})
    done, left, why = er.sync_px(con, NOW, table=lambda d: None, download=None, own=set(), paused=lambda: True)
    assert done == 0 and left == 1 and "3일" in why and get(con, "005930")[0]["tries"] == 0


def test_blocked_yahoo_stops_after_one_pack(con, monkeypatch):
    monkeypatch.setattr(er, "PX_PACK", 1)
    for t in "AB":
        er.put(con, {"m": "us", "tk": t, "d": "2026-11-16", "hour": "bmo", "rev_e": 9e10})
    n = []
    _d, left, why = er.sync_px(con, NOW, download=lambda *a: n.append(a) or ({}, "막힘"), own=set(), sleep=lambda s: 0, paused=lambda: False)
    assert len(n) == 1 and left == 2 and why == "막힘" and get(con, "A")[0]["tries"] == 0


# ── 전체 실행 ──
def test_one_broken_market_does_not_stop_the_rest(con, monkeypatch):
    said = []
    monkeypatch.setattr(er, "sync_kr", lambda *a: 1 / 0)
    monkeypatch.setattr(er, "sync_us", lambda *a: (3, 1, ""))
    monkeypatch.setattr(er, "sync_asia", lambda *a: (0, 0))
    monkeypatch.setattr(er, "sync_px", lambda *a: (0, 0, ""))
    assert er.sync(NOW, out=said.append) == 0
    assert "ZeroDivisionError" in json.loads(er.meta(con, "notes"))["kr"] and any("미국 3건" in s for s in said)


# ── 화면 ──
def seed(con):
    er.put(con, {"m": "kr", "tk": "005930", "d": "2026-11-05", "name": "삼성<b>전자", "hour": "", "per": "2026/09", "op_e": 100., "op_a": 120., "op_y": 5., "rev_a": 900., "src": "FnGuide"})
    for i in range(4):
        er.put(con, {"m": "us", "tk": f"U{i}", "d": "2026-11-18", "name": f"회사{i}", "hour": "amc", "per": "2026Q3", "eps_e": 1., "eps_a": 1 + (i - 1) / 10, "rev_e": 1e9, "rev_a": 1.1e9, "src": "Finnhub"})
    con.execute("UPDATE rep SET p0=100, p1=100 + 3 * (eps_a - 1) * 10, d0='2026-11-18', d1='2026-11-19' WHERE m='us'")
    con.commit()


HARNESS = r"""
const els={};function E(id){return {id,hidden:false,_h:'',value:'',checked:false,L:{},set innerHTML(v){this._h=v},get innerHTML(){return this._h},textContent:'',scrollIntoView(){},addEventListener(k,f){this.L[k]=f}}}
global.window=global;global.innerWidth=1200;global.location={hash:process.argv[3]||''};const dl={};let fetched=[];
global.document={getElementById:i=>els[i]||(els[i]=E(i)),addEventListener:(k,f)=>{dl[k]=f}};
global.fetch=u=>{fetched.push(u);return Promise.resolve({json:()=>Promise.resolve({ok:true,m:'kr',tk:'005930',full:'005930.KS',r:{m:'kr',tk:'005930',name:'삼성<b>전자',d:'2026-11-05',hour:'',per:'2026/09',op_a:120,op_e:100,op_y:5,ni_a:null,ni_e:null,rev_a:12000,rev_y:null,v:'상회',g:20,x:-3.2,p0:100,p1:96.8,d0:'2026-11-04',d1:'2026-11-06',url:'https://dart.fss.or.kr/x'},hist:[{d:'2026-08-05',v:'하회',g:-10,x:null}],q:[{p:'FY2026 3분기',end:'2026-09-30',rev:9e13,op:1e13,ni:null,eps:1,y:{rev:10,op:null,ni:null}}],cur:'KRW',fsrc:'DART',why:''})})};
const fs=require('fs');const h=fs.readFileSync(process.argv[2],'utf8');
document.getElementById('data').textContent=h.match(/<script id='data'[^>]*>([\s\S]*?)<\/script>/)[1];
const ss=[...h.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).filter(s=>s.includes('erCard')||s.includes('erFmt'));ss.forEach(s=>(0,eval)(s));
const click=(a,v)=>dl.click({target:{id:v&&a==='id'?v:'',closest:q=>q==='['+a+']'?{getAttribute:k=>v[k]}:null}});
(async()=>{const o={first:els.tbl._h,stat:els.stat._h,map:els.map._h,seg:els.seg._h};
click('data-set',{'data-set':'m','data-val':'us'});o.us=els.tbl._h;o.usmap=els.map._h;o.usstat=els.stat._h;
click('data-set',{'data-set':'v','data-val':'하회'});o.miss=els.tbl._h;
click('data-id',{'data-id':'kr|005930|2026-11-05'});await new Promise(r=>setTimeout(r,20));o.card=els.cbody?els.cbody._h:'';o.fetched=fetched;console.log(JSON.stringify(o))})();
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page_runs_and_shows_results(con, tmp_path):
    seed(con)
    (tmp_path / "p.html").write_text(page.render(page.payload(NOW, own={"U3"})), encoding="utf-8")
    (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")

    def run(h=""):
        r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "p.html"), h], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr[-800:]
        return json.loads(r.stdout)
    o = run()
    assert "삼성&lt;b&gt;전자" in o["first"] and "<b>전자" not in o["first"] and "120억원" in o["first"] and "상회" in o["first"] and "+20.0%" in o["first"]
    assert "지도를 그리지 않습니다" in o["map"]                    # 한국은 한 건뿐
    assert o["usmap"].count("<circle") == 4 and "★" in o["us"] and o["us"].count('class="pick') == 4
    assert re.search(r"2건</small>|· 2건", o["usstat"]) and "50%" in o["usstat"]
    assert o["miss"].count('class="pick') == 1 and "회사0" in o["miss"]
    assert o["fetched"] == ["api/earn_card?ticker=005930&m=kr&d=2026-11-05"]
    c = o["card"]
    assert "예상 100억원" in c and "1.2조원" in c and "-3.2%" in c and "발표 전날 종가 → 다음 거래일 종가" in c and "lookup/005930.KS#calls" in c and "90조원" in c and "2026-08-05" in c
    day = run("#m=us&d=2026-11-18")
    assert "2026-11-18 하루만" in day["seg"] and day["first"].count('class="pick') == 4
    assert "조건에 맞는 발표가 없습니다" in run("#m=kr&d=2026-11-01")["first"]


def test_card_picks_the_asked_report_and_survives_missing_financials(con):
    seed(con)

    def none(tk):
        raise LookupError("재무 없음")
    c = er.card("U1", fin=none)
    assert c["r"]["tk"] == "U1" and c["why"] == "재무 없음" and c["m"] == "us"
    fin = lambda tk: {"cur": "KRW", "src": "DART", "q": [{"p": f"q{i}", "end": f"{2025 + i // 4}-{(3, 6, 9, 12)[i % 4]:02d}-30", "v": {"rev": 100. + i, "op": -1. if i < 4 else 5., "ni": None}} for i in range(8)]}  # noqa: E731
    k = er.card("005930.KS", "2026-11-05", fin=fin)
    assert k["r"]["d"] == "2026-11-05" and k["hist"] == [] and len(k["q"]) == 5 and k["q"][-1]["y"] == {"rev": pytest.approx((107 / 103 - 1) * 100), "op": None, "ni": None}
    assert er.card("ZZZZ", fin=none)["r"] is None


def test_calendars_show_the_result_and_link_to_the_day(con, monkeypatch):
    from bot import earnings_calendar as ec
    from bot import earnings_weekly as ew
    seed(con)
    monkeypatch.setattr("bot.us_symbol_names.us_symbol_names", lambda: {"NVDA": "NVIDIA"})
    monkeypatch.setattr(ec, "us_month", lambda y, m: ([us(date="2026-11-18"), us(symbol="U0", eps_actual=.9, eps_estimate=1.), us(symbol="U9", eps_actual=None, revenue_actual=None)], ""))
    h = ec.render_page(2026, 11, "us")
    assert 'href="earnings_results.html#m=us&amp;d=2026-11-18"' in h and '상회 2</span>' in h and '하회 1</span>' in h
    assert "▲상회" in h and "▼하회" in h
    assert ec._mark({**us(), "market": "us", "eps_actual": None, "revenue_actual": None}) == "" == ec._mark({**us(), "market": "kr"})
    for p, h2 in (("earnings", h), ("earnings_week", ew.render_page(date(2026, 11, 16), date(2026, 11, 18)))):
        assert f"href='{p}' aria-current=page" in h2 and "href='earnings_results.html'" in h2
    assert ew._vs(1.2549, 1.251) == "" and "▲" in ew._vs(1.3, 1.25)


def test_calendar_without_a_database_does_not_create_one(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "no" / "x.db"))
    (tmp_path / "no").mkdir()
    assert er.month_tally("us", "2026-11") == {} and not list((tmp_path / "no").iterdir())
    assert page.payload(NOW, own=set())["r"] == [] and "아직 첫 갱신 전" in page.render(page.payload(NOW, own=set()))


def test_wired_everywhere():
    src = lambda p: open(p, encoding="utf-8").read()             # noqa: E731
    assert "_earn_card()" in src("bot/dashboard.py") and '"/api/earn_card"' in src("bot/dashboard_server.py")
    assert src("deploy/install.sh").count("earn-results.timer") == 2 and "bot.earn_results --sync" in src("deploy/earn-results.service")
    from bot.scripts.new_boards_audit import BOARDS
    assert any(b.timer == "earn-results" and b.page == page.PAGE for b in BOARDS)


def test_audit_reads_the_saved_results(con):
    from bot.scripts import new_boards_audit as nb
    seed(con)
    with pytest.raises(FileNotFoundError):
        nb.results(NOW)
    con.execute("INSERT INTO kv VALUES('at', ?)", (NOW.isoformat(),))
    con.execute("INSERT INTO kv VALUES('notes', '{\"px\": \"막힘\"}')")
    con.commit()
    at, info, bad = nb.results(NOW)
    assert at == NOW and "미국 4건(예상 4 · 반응 4)" in info and "예정 한국 0 미국 0" in info
    assert [b[:9] for b in bad] == ["한국 발표 예정일", "미국 발표 예정일", "주가 반응: 막힘"]
    con.executemany("INSERT INTO due(m, tk, d) VALUES(?,?,?)", [("us", "NVDA", "2026-12-01"), ("kr", "005930", "2026-11-01")])
    con.commit()
    _at, info, bad = nb.results(NOW)                                 # 지난 날짜는 예정이 아니다
    assert "예정 한국 0 미국 1" in info and len(bad) == 2 and bad[0].startswith("한국")


# ── 2026-12-26 전체 검토 — 종목 화면 '일정'·홈 '곧 발표' 가 읽는 표 ─────────────────
def test_upcoming_dates_cover_korea_and_the_us(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "due.db"))
    us = {(2026, 12): [{"symbol": "MU", "date": "2026-12-17", "eps_actual": 3.}, {"symbol": "NKE", "date": "2026-12-28"}, {"symbol": "EPS", "date": "2026-12-26", "eps_actual": 1.}, {"symbol": "REV", "date": "2026-12-26", "revenue_actual": 5.}, {"symbol": "OLD", "date": "2026-12-01"}], (2027, 1): [{"symbol": "nvda", "date": "2027-01-20", "name": "엔비디아"}]}
    kr = [{"symbol": "000660.KS", "date": "2027-01-28", "name": "SK하이닉스"}]
    with closing(er.connect()) as con:
        assert er.sync_due(con, date(2026, 12, 26), month=lambda y, m: (us[(y, m)], ""), kr=lambda: kr) == (2, 1)
        got = sorted(tuple(r) for r in con.execute("SELECT m, tk, d FROM due"))
        assert got == [("kr", "000660", "2027-01-28"), ("us", "NKE", "2026-12-28"), ("us", "NVDA", "2027-01-20")]
        assert er.sync_due(con, date(2026, 12, 26), month=lambda y, m: ([], "http"), kr=lambda: []) == (0, 0)
        assert con.execute("SELECT count(*) FROM due").fetchone()[0] == 3                       # 못 받은 날 지우지 않는다
        kr[0]["date"] = "2027-02-02"
        er.sync_due(con, date(2027, 1, 5), month=lambda y, m: ([], ""), kr=lambda: kr)
        assert [r[0] for r in con.execute("SELECT d FROM due WHERE m='kr'")] == ["2027-02-02"]
        asked = []
        con.execute("UPDATE due SET d='2026-12-28' WHERE tk='NKE'")
        er.sync_asia(con, date(2027, 1, 5), cal=lambda mk: [], table=lambda t: asked.append(t) or [], paused=lambda: False)
        assert not asked                                                                          # 미국·한국 예정일을 야후에 되묻지 않는다


def test_korean_dates_come_from_the_file_the_main_page_writes(tmp_path, monkeypatch):
    import json as _j
    from bot import market_overview as mo
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    d = tmp_path / "finnhub"
    d.mkdir()
    (d / f"earnings_kr_2026-12-26_{mo._CODE_SALT}.json").write_text(_j.dumps([{"symbol": "005930.KS", "date": "2027-01-07"}]))
    (d / "earnings_JP_2026-12-26_x.json").write_text(_j.dumps([{"symbol": "7203.T", "date": "2027-01-07"}]))
    assert [x["symbol"] for x in er._kr_soon()] == ["005930.KS"]


def test_sync_runs_the_upcoming_step(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "s.db"))
    for f, v in (("sync_us", (0, 0, "")), ("sync_kr", (0, 0, 0)), ("sync_asia", (0, 0)), ("sync_px", (0, 0, "")), ("sync_due", (5, 0))):
        monkeypatch.setattr(er, f, lambda *a, _v=v, **k: _v)
    out = []
    er.sync(NOW, out.append)
    assert any("앞으로 발표 미국 5건" in x for x in out)
    with closing(er.connect()) as con:
        assert "한국 예정일을 못 받아" in er.meta(con, "notes")
