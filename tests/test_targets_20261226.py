"""증권사 목표가(TenQ 4단계) — 저장·판정·평균·화면."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from contextlib import closing
from datetime import date, datetime

import pandas as pd
import pytest

from bot import targets as tg
from bot import targets_page as page

NOW = datetime(2026, 12, 26, 12, 10, tzinfo=tg.KST)
DAY = "2026-12-26"


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr("bot.us_symbol_names.us_symbol_names", lambda: {"NVDA": "NVIDIA"})
    for n in ("sync_hk", "sync_cn"):                         # 다른 나라는 test_targets_lands 가 따로 본다
        monkeypatch.setattr(tg, n, lambda con, today: 0)
    monkeypatch.setattr(tg, "sync_avg", lambda con, today: (0, 0, ""))
    with closing(tg.connect()) as c:
        yield c


def kr(d, broker, t, code="005930", **k):
    return {"code": code, "name": "삼성전자", "broker": broker, "rating": "매수", "target": t, "title": f"{broker} {d}", "date": d, "link": "https://n.example/1", **k}


def add(con, *rows, m="kr"):
    for r in rows:
        tg.put(con, m, r["code"], tg.of_naver(r))
    con.commit()


def rows(con, tk="005930", m="kr"):
    return tg.chain([dict(r) for r in con.execute("SELECT * FROM rep WHERE m=? AND tk=? ORDER BY d", (m, tk))])


# ── 저장 ──
def test_firm_names_that_differ_only_in_suffix_are_one_firm():
    assert tg.firm_key("미래에셋증권") == tg.firm_key("미래에셋") and tg.firm_key("JP Morgan") == tg.firm_key("JPMorgan")
    assert tg.firm_key("한국투자증권") != tg.firm_key("신한투자증권")
    assert tg.firm_key("증권") == "증권"


def test_same_day_same_firm_is_one_row_and_a_blank_never_erases_a_target(con):
    add(con, kr("2026.12.20", "KB증권", 90000), kr("2026-12-20", "KB증권", None, rating=""))
    r, = rows(con)
    assert r["t"] == 90000 and r["d"] == "2026-12-20" and r["grade"] == "매수"
    add(con, kr("2026-12-20", "", 1000), kr("엉뚱", "NH", 1000))
    assert len(rows(con)) == 1


def test_a_stock_code_or_tiny_number_in_the_target_slot_is_not_a_target():
    assert tg.of_naver(kr(DAY, "KB", 294570, code="294570"))["t"] is None
    assert tg.of_naver(kr(DAY, "KB", 5930))["t"] is None
    assert tg.of_naver(kr(DAY, "KB", 50))["t"] is None and tg.of_naver(kr(DAY, "KB", "90,000"))["t"] == 90000


def frame(**k):
    d = {"Firm": ["UBS", "Citi"], "ToGrade": ["Buy", "Neutral"], "FromGrade": ["Buy", ""], "Action": ["main", "init"], **k}
    return pd.DataFrame(d, index=pd.to_datetime(["2026-12-20 13:00", "2026-12-01 00:00"]))


def test_yahoo_targets_are_used_when_present_and_zero_means_none():
    a, b = tg.of_yahoo(frame(currentPriceTarget=[220., 0.], priorPriceTarget=[200., float("nan")]))
    assert (a["t"], a["t0"], a["d"], a["g0"]) == (220, 200, "2026-12-20", "Buy") and (b["t"], b["t0"], b["g0"]) == (None, None, "")
    assert [x["t"] for x in tg.of_yahoo(frame())] == [None, None]


def test_market_names():
    assert tg.market("005930.KS") == tg.market("005930") == ("kr", "005930") and tg.market("0162D0.KQ") == ("kr", "0162D0")
    assert tg.market("BRK.B") == ("us", "BRK-B") and tg.market("7203.T") == ("jp", "7203.T") and tg.market("2330.TW") == ("tw", "2330.TW")


def test_keep_stores_and_never_raises(con, monkeypatch):
    monkeypatch.setattr(tg, "KEEP", 3000)
    assert tg.keep("NVDA", yahoo=frame(currentPriceTarget=[220., 0.])) == 2 and tg.keep("NVDA", yahoo=frame()) == 0
    assert rows(con, "NVDA", "us")[-1]["t"] == 220
    assert tg.keep("005930.KS", naver=[{k: v for k, v in kr("2026-12-20", "KB", 5930).items() if k != "code"}]) == 1
    assert rows(con)[0]["t"] is None
    assert con.execute("SELECT count(*) FROM seen").fetchone()[0] == 2
    monkeypatch.setattr(tg, "connect", lambda: 1 / 0)
    assert tg.keep("NVDA", yahoo=frame()) == 0


def test_keep_drops_rows_past_the_window(con):
    old = pd.DataFrame({"Firm": ["UBS"], "ToGrade": ["Buy"], "FromGrade": [""], "Action": ["x"]}, index=pd.to_datetime(["2012-01-01"]))
    assert tg.keep("NVDA", yahoo=old) == 0 and not rows(con, "NVDA", "us")


def test_daily_files_are_read_once_and_only_company_reports(con, tmp_path):
    f = tmp_path / "r"
    f.mkdir()
    (f / "kr_2026-12-20.json").write_text(json.dumps([kr("2026-12-20", "KB증권", 90000)]), encoding="utf-8")
    (f / "kr_2026-12-21.json").write_text(json.dumps({"rows": [kr("2026-12-21", "NH투자증권", 95000), kr("2026-12-21", "NH", 1, code="")]}), encoding="utf-8")
    (f / "kr_industry_2026-12-21.json").write_text(json.dumps([kr("2026-12-21", "산업", 1000)]), encoding="utf-8")
    (f / "kr_2026-12-22.json").write_text("{깨짐", encoding="utf-8")
    assert tg.sync_kr(con, f) == 2 and tg.sync_kr(con, f) == 0
    p = f / "kr_2026-12-23.json"
    p.write_text(json.dumps([kr("2026-12-23", "KB증권", 99000)]), encoding="utf-8")
    t = max(x.stat().st_mtime for x in f.iterdir()) + 5
    os.utime(p, (t, t))
    con.execute("DELETE FROM rep WHERE firm='NH투자증권'")
    assert tg.sync_kr(con, f) == 1 and [r["t"] for r in rows(con)] == [90000, 99000]          # 바뀌지 않은 파일은 다시 읽지 않는다


def test_own_names_skip_korea_and_recently_seen_and_stop_on_limit(con):
    seen = []

    def table(t):
        seen.append(t)
        if t == "LIM":
            raise RuntimeError("Too Many Requests")
        if t == "NONE":
            raise RuntimeError("No upgrade/downgrade history found for NONE")
        if t == "ERR":
            raise RuntimeError("boom")
        return frame()
    kw = dict(table=table, sleep=lambda s: None, paused=lambda: False)
    assert tg.sync_own(con, ["005930.KS", "BRK.B", "NONE", "ERR", "LIM", "AMD"], **kw) == (1, 1, "야후가 요청을 제한함 — 다음 실행에서 잇습니다")
    assert seen == ["BRK-B", "NONE", "ERR", "LIM"]
    seen.clear()
    tg.sync_own(con, ["BRK.B", "NONE", "AMD"], **kw)
    assert seen == ["AMD"]
    assert tg.sync_own(con, ["AMD"], **{**kw, "paused": lambda: True}) == (0, 0, "야후 일시정지")


# ── 셈 ──
def test_move_calls_a_split_sized_jump_a_basis_change():
    assert tg.move(110, 100) == ("상향", pytest.approx(10)) and tg.move(90, 100)[0] == "하향"
    assert tg.move(100.05, 100)[0] == "유지"
    assert tg.move(20, 100) == tg.move(500, 100) == ("기준 바뀜", None)
    assert tg.move(None, 100) == tg.move(100, None) == ("", None)


def test_chain_compares_with_the_same_firm_and_trusts_the_sources_prior(con):
    add(con, kr("2026-11-01", "KB증권", 80000), kr("2026-11-05", "NH투자증권", 100000), kr("2026-12-01", "KB증권", None), kr("2026-12-10", "KB증권", 88000))
    assert [(r["v"], r["p"]) for r in rows(con)] == [("첫 목표가", None), ("첫 목표가", None), ("", 80000), ("상향", 80000)]
    tg.put(con, "us", "NVDA", {"d": "2026-12-01", "firm": "UBS", "t": 220., "t0": 240.})
    assert rows(con, "NVDA", "us")[0]["v"] == "하향"


def test_average_uses_one_latest_target_per_firm_inside_180_days(con):
    add(con, kr("2026-05-01", "옛증권", 10000), kr("2026-10-01", "KB증권", 80000), kr("2026-12-20", "KB증권", 100000), kr("2026-12-01", "NH투자증권", 120000), kr("2026-12-24", "NH투자증권", None))
    s = tg.company(rows(con), DAY, 88000)
    assert (s["avg"], s["n"], s["hi"], s["lo"]) == (110000, 2, 120000, 100000) and s["u"] == pytest.approx(25)
    assert (s["up"], s["dn"], s["last"]) == (1, 0, "2026-12-24")
    assert tg.standing(rows(con), "2026-11-30")["kb"]["t"] == 80000


def test_month_change_ignores_firms_that_only_joined(con):
    add(con, kr("2026-10-01", "KB증권", 100000), kr("2026-12-20", "KB증권", 110000), kr("2026-12-20", "새증권", 300000))
    s = tg.company(rows(con), DAY, None)
    assert s["x30"] == pytest.approx(10) and s["n30"] == 1 and s["u"] is None
    add(con, kr("2026-10-01", "분할증권", 500000), kr("2026-12-21", "분할증권", 100000))
    assert tg.company(rows(con), DAY, None)["x30"] == pytest.approx(10)
    assert tg.drift(rows(con)[-1:], DAY, 30) == (None, 0)


def test_upside_is_blank_when_the_two_prices_cannot_share_a_basis():
    assert tg.upside(120, 100) == pytest.approx(20) and tg.upside(500, 100) is None and tg.upside(20, 100) is None and tg.upside(1, None) is None


# ── 현재가·실행 ──
def test_prices_come_from_three_places_and_one_failure_does_not_block_the_rest(con):
    tg.put(con, "jp", "7203.T", {"d": "2026-12-01", "firm": "野村", "t": 3000.})
    boom = lambda *a: 1 / 0                                      # noqa: E731
    assert tg.sync_px(con, date(2026, 12, 26), kr=lambda: ("2026-12-24", {"005930": 88000}), us=boom, asia=lambda t: {"7203.T": {"2026-12-23": 1., "2026-12-25": 2800.}}) == ""          # 견줄 미국 목표가가 없으면 못 받아도 잃는 것이 없다
    assert {(r["m"], r["tk"]): (r["d"], r["c"]) for r in con.execute("SELECT * FROM px")} == {("kr", "005930"): ("2026-12-24", 88000), ("jp", "7203.T"): ("2026-12-25", 2800)}
    assert tg.sync_px(con, date(2026, 12, 26), kr=boom, us=lambda: {"NVDA": 188.}, asia=boom) == "한국·아시아"


def test_us_prices_fall_back_to_daily_bars_of_names_with_a_target(con):
    import httpx
    tg.put(con, "us", "NVDA", {"d": "2026-12-01", "firm": "UBS", "t": 220.})
    tg.put(con, "us", "AMD", {"d": "2026-12-01", "firm": "UBS"})                                # 목표가가 없으면 견줄 것이 없다
    con.execute("INSERT INTO px VALUES('us','NVDA','2026-12-20',1)")
    asked = []

    def blocked():
        raise httpx.HTTPStatusError("x", request=httpx.Request("GET", "https://x"), response=httpx.Response(403))

    def bars(t):
        asked.append(t)
        return {"NVDA": {"2026-12-23": 180., "2026-12-24": 188., "2026-12-26": 999.}}
    kw = dict(now=datetime(2026, 12, 26, 7, 40, tzinfo=tg.KST), kr=lambda: ("2026-12-24", {"005930": 1}))
    assert tg.sync_px(con, date(2026, 12, 26), us=blocked, asia=bars, **kw) == "" and asked == [["NVDA"]]
    assert tuple(con.execute("SELECT d, c FROM px WHERE m='us'").fetchone()) == ("2026-12-24", 188.)      # 마감이 확정되지 않은 날의 봉은 쓰지 않는다
    assert tg.sync_px(con, date(2026, 12, 26), us=blocked, asia=lambda t: {}, **kw) == "미국(나스닥 HTTP 403)"
    assert tg.sync_px(con, date(2026, 12, 26), us=dict, asia=lambda t: 1 / 0, **kw) == "미국(나스닥 빈 응답)"
    asked.clear()
    assert tg.sync_px(con, date(2026, 12, 26), us=lambda: {"NVDA": 190.}, asia=bars, **kw) == "" and not asked


def test_audit_calls_a_yahoo_limit_a_fault_only_when_it_lasts(con):
    from bot.scripts import new_boards_audit as a
    add(con, *[kr("2026-12-25", f"증권{i}", 1000) for i in range(3)])
    for k, v in (("at", NOW.isoformat()), ("notes", json.dumps({"us": f"{tg.LIMITED} — 다음 실행에서 잇습니다"}))):
        con.execute("INSERT INTO kv VALUES(?,?)", (k, v))
    con.execute("INSERT INTO seen VALUES('kr','005930',?,5)", (NOW.timestamp(),))
    con.execute("INSERT INTO seen VALUES('us','AMD',?,0)", (NOW.timestamp(),))                  # 빈 답은 받은 것이 아니다
    con.commit()
    assert "아직 한 번도 못 받음" in a.targets(NOW)[2][0]
    for days, fault in ((2, False), (4, True)):
        con.execute("INSERT OR REPLACE INTO seen VALUES('us','NVDA',?,5)", (NOW.timestamp() - days * 86400,))
        con.commit()
        _at, line, bad = a.targets(NOW)
        assert bool(bad) is fault and ("야후 제한으로" in line) is not fault and (not fault or "마지막으로 받은 때" in bad[0])


def test_nasdaq_table_parses_money_and_class_shares():
    assert tg.of_nasdaq({"data": {"rows": [{"symbol": "BRK/B", "lastsale": "$1,488.10"}, {"symbol": "X", "lastsale": "NA"}]}}) == {"BRK-B": 1488.1}


def test_sync_reports_each_part_and_marks_the_run(con, monkeypatch):
    from bot import feed_health
    marks, out = [], []
    monkeypatch.setattr(feed_health, "mark", marks.append)
    monkeypatch.setattr(tg, "sync_kr", lambda c: 1 / 0)
    monkeypatch.setattr(tg, "sync_own", lambda c: (3, 0, "야후 일시정지"))
    monkeypatch.setattr(tg, "sync_px", lambda c, d, **k: "미국")
    assert tg.sync(NOW, out.append) == 0 and marks == ["targets"]
    n = json.loads(tg.meta(con, "notes"))
    assert "ZeroDivisionError" in n["kr"] and n["us"] == "야후 일시정지" and n["px"].startswith("미국 현재가")
    monkeypatch.setattr(tg, "sync_own", lambda c: 1 / 0)
    monkeypatch.setattr(tg, "sync_px", lambda c, d, **k: 1 / 0)
    assert tg.sync(NOW, out.append) == 1 and len(marks) == 1


# ── 카드·화면 ──
def today():
    return datetime.now(tg.KST).date()


def ago(n):
    from datetime import timedelta
    return (today() - timedelta(days=n)).isoformat()


def seed(con):
    add(con, kr(ago(200), "KB증권", 70000), kr(ago(80), "KB증권", 80000), kr(ago(60), "NH투자증권", 100000), kr(ago(5), "KB증권", 100000, title="<b>반등</b>"),
        kr(ago(3), "NH투자증권", 90000), kr(ago(2), "하나증권", None, code="000660", name="SK하이닉스"))
    tg.put(con, "us", "NVDA", {"d": ago(4), "firm": "UBS", "t": 220., "t0": 200., "grade": "Buy", "g0": "Neutral"})
    con.execute("INSERT INTO px VALUES('kr','005930',?,80000)", (ago(1),))
    con.commit()


def test_card_marks_the_standing_targets_and_draws_the_average(con):
    seed(con)
    j = tg.card("005930.KS")
    assert [(r["firm"], r["now"], r["v"]) for r in j["rows"]] == [("NH투자증권", True, "하향"), ("KB증권", True, "상향"), ("NH투자증권", False, "첫 목표가"), ("KB증권", False, "상향"), ("KB증권", False, "첫 목표가")]
    assert j["s"]["avg"] == 95000 and j["s"]["u"] == pytest.approx(18.75) and j["pd"] == ago(1)
    assert j["line"] and all(n >= 2 for _d, _v, n in j["line"]) and j["line"][0][1] == pytest.approx(90000)
    json.dumps(j)
    con.execute("UPDATE px SET d=?", (ago(40),))
    con.commit()
    assert tg.card("005930")["s"]["u"] is None and tg.card("005930")["pd"] == ""
    assert tg.card("AAPL")["rows"] == []


def test_card_does_not_create_a_database(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "no.db"))
    assert tg.card("NVDA")["ok"] and page.payload()["c"] == [] and not (tmp_path / "no.db").exists()


def test_payload_has_every_recent_company_and_only_recent_reports(con):
    seed(con)
    d = page.payload(own={("us", "NVDA")})
    c = {r[1]: dict(zip(page.CK, r)) for r in d["c"]}
    assert set(c) == {"005930", "000660", "NVDA"} and c["NVDA"]["name"] == "NVIDIA" and c["NVDA"]["own"] == 1 and c["005930"]["u"] == 18.75 and c["000660"]["avg"] is None
    assert [r[1] for r in d["r"]] == ["000660", "005930", "NVDA", "005930"] and d["us_t"]
    con.execute("UPDATE rep SET t=NULL WHERE m='us'")
    con.commit()
    assert "의견 변화만" in page.render(page.payload(own=set()))


HARNESS = r"""
const fs=require('fs'),els={},h={};
function el(id){return els[id]||(els[id]={id,innerHTML:'',textContent:'',hidden:false,addEventListener(t,f){h[id+t]=f},scrollIntoView(){},querySelector(){return null}})}
const src=fs.readFileSync(process.argv[2],'utf8'),D=src.match(/id='data' type='application\/json'>([\s\S]*?)<\/script>/)[1];el('data').textContent=D;
global.document={getElementById:el,addEventListener(t,f){h.doc=f}};global.location={hash:''};global.window=global;global.innerWidth=1200;
const urls=[],card=JSON.parse(process.argv[3]);global.fetch=u=>{urls.push(u);return Promise.resolve({json:()=>Promise.resolve(u.startsWith('api/targets')?card:{ok:true,chart:{times:card.line.map(x=>x[0]),close:card.line.map(()=>81000)}})})};
const js=[...src.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).filter(s=>s.includes('tgCard'));js.forEach(s=>eval(s));
function click(a){h.doc({target:{id:a.id||'',closest(s){if(s==='[data-set]'&&a.set)return {getAttribute:n=>n==='data-set'?a.set:a.val};if(s==='[data-sort]'&&a.sort)return {getAttribute:()=>a.sort};if(s==='[data-id]'&&a.open)return {getAttribute:()=>a.open};return null}}})}
const out={co:els.tbl.innerHTML,stat:els.stat.innerHTML};click({set:'m',val:'us'});out.us=els.tbl.innerHTML;click({set:'m',val:'all'});click({set:'w',val:'rep'});out.rep=els.tbl.innerHTML;
click({set:'v',val:'dn'});out.dn=els.tbl.innerHTML;click({set:'v',val:'all'});h.qinput({target:{value:'하이닉스'}});out.q=els.tbl.innerHTML;h.qinput({target:{value:''}});
click({open:'kr|005930'});setTimeout(()=>{out.card=els.cbody.innerHTML;out.urls=urls;console.log(JSON.stringify(out))},50);
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page_lists_filters_and_opens_a_card(con, tmp_path):
    seed(con)
    (tmp_path / "p.html").write_text(page.render(page.payload(own=set())), encoding="utf-8")
    (tmp_path / "h.js").write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "h.js"), str(tmp_path / "p.html"), json.dumps(tg.card("005930"))], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert "95,000원" in o["co"] and "NVDA" not in o["co"] and o["us"].count("<tr class") == 1 and "$220" in o["us"]
    assert o["rep"].count("<tr class") == 4 and "&lt;b&gt;반등" in o["rep"] and "이전 100,000원" in o["rep"]
    assert o["dn"].count("<tr class") == 1 and "하향" in o["dn"] and o["q"].count("<tr class") == 1 and "SK하이닉스" in o["q"]
    assert o["urls"] == ["api/targets?ticker=005930", "api/chart?ticker=005930&interval=1d&range=1y"]
    assert 'class="tg-px"' in o["card"] and 'class="tg-avg"' in o["card"] and "지난 리포트 3건" in o["card"] and "<b>반등" not in o["card"]


def test_ticker_page_has_the_card_and_the_route_answers(con, monkeypatch):
    from bot import dashboard, dashboard_server
    seed(con)
    html = dashboard._render_stock_info_card({"stock_info": {"ticker": "005930.KS", "name": "삼성전자", "current_price": 80000}, "ticker": "005930.KS"}) if hasattr(dashboard, "_render_stock_info_card") else page.pane()
    assert 'id="si-tg"' in html
    src = open(dashboard.__file__, encoding="utf-8").read()
    assert "{_target_card()}" in src
    got = []

    class H:
        path = "/api/targets?ticker=005930.KS"
        _reply_json = staticmethod(lambda c, b: got.append((c, b)))
    dashboard_server.DashboardHandler._handle_targets(H)
    H.path = "/api/targets?ticker=%3Cx"
    dashboard_server.DashboardHandler._handle_targets(H)
    assert got[0][0] == 200 and got[0][1]["s"]["n"] == 2 and got[1][0] == 400


def test_other_screens_hand_over_the_table_they_already_fetched(con, monkeypatch, tmp_path):
    import yfinance as yf
    from bot import market_overview as mo
    calls = []

    class T:
        def __init__(self, t):
            self.t = t

        @property
        def upgrades_downgrades(self):
            calls.append(self.t)
            f = frame(currentPriceTarget=[220., 210.])
            f.index = pd.to_datetime([ago(1), ago(3)])
            return f
    monkeypatch.setattr(yf, "Ticker", T)
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(mo, "_intl_earnings_universe", lambda m: [("7203.T", "")])
    monkeypatch.setattr("bot.finviz_client.yf_paused", lambda: False)
    monkeypatch.setattr("bot.finviz_client.fast_info_ok", lambda: True)
    monkeypatch.setattr("bot.finviz_client._fetch_sp500_csv", lambda: (["NVDA"] * 1 + [f"A{i}" for i in range(100)], {}, {}))
    monkeypatch.setattr(mo, "_us_consensus_str", lambda t: "")
    mo.fetch_recent_research_intl("JP")
    us = next(f for n, f in vars(mo).items() if n.startswith("fetch_recent_research_us"))
    us()
    assert [r["t"] for r in rows(con, "7203.T", "jp")] == [210, 220] and [r["t"] for r in rows(con, "NVDA", "us")] == [210, 220]
    assert calls.count("NVDA") == 1


def test_audit_line_flags_missing_targets_and_a_stalled_feed(con):
    from bot.scripts import new_boards_audit as a
    for i in range(30):
        add(con, kr("2026-12-10", f"증권{i}", None))
    con.execute("INSERT INTO kv VALUES('at', ?)", (NOW.isoformat(),))
    con.commit()
    at, line, bad = a.targets(NOW)
    assert at == NOW and "한국 30건(목표가 0)" in line and len(bad) == 2 and "0건뿐" in bad[0] and "멈췄" in bad[1]
    con.execute("DELETE FROM rep")
    for i in range(30):
        tg.put(con, "us", "NVDA", {"d": "2026-12-10", "firm": f"F{i}"})
    con.execute("INSERT INTO kv VALUES('notes', ?)", (json.dumps({"us": "야후 일시정지", "px": ""}),))
    con.commit()
    assert a.targets(NOW)[2] == ["한국 리포트가 30일 동안 한 건도 없습니다"]
    assert any(b.timer == "targets" and b.page == page.PAGE for b in a.BOARDS)


def test_check_is_read_only_and_says_when_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "n.db"))
    monkeypatch.setattr("bot.us_symbol_names.us_symbol_names", dict)
    out = []
    assert tg.check(out.append) == 2 and "--sync" in out[-1] and not (tmp_path / "n.db").exists()
    with closing(tg.connect()) as c:
        seed(c)
    out.clear()
    assert tg.check(out.append) == 0 and re.search(r"삼성전자\(005930\) 증권사 2곳 평균 95,000", "\n".join(out))


def test_timer_is_installed_and_links_exist():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    read = lambda p: open(os.path.join(root, p), encoding="utf-8").read()   # noqa: E731
    assert "enable --now targets.timer" in read("deploy/install.sh") and "-m bot.targets --sync" in read("deploy/targets.service")
    assert read("deploy/targets.timer").count("OnCalendar=") == 3 and 'href="targets.html"' in read("bot/dashboard.py")
    from bot.earn_results_page import bar
    assert "targets.html" in bar(page.PAGE)


def test_a_part_that_breaks_midway_leaves_nothing_half_written(con, monkeypatch):
    def half(c):
        tg.put(c, "kr", "005930", tg.of_naver(kr("2026-12-20", "KB증권", 90000)))
        raise RuntimeError("중간")
    monkeypatch.setattr(tg, "sync_kr", half)
    monkeypatch.setattr(tg, "sync_own", lambda c: (0, 0, ""))
    monkeypatch.setattr(tg, "sync_px", lambda c, d, **k: "")
    monkeypatch.setattr("bot.feed_health.mark", lambda *a: None)
    assert tg.sync(NOW, lambda *a: None) == 0 and rows(con) == []


def test_snapshot_and_route_wiring():
    """종목 스냅샷은 통째로 태우기 무거워 구문으로 본다 — 받은 표를 두 원천 모두 넘기는가, 주소가 처리기로 이어지는가."""
    import ast
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    t = ast.parse(open(os.path.join(root, "bot/stock_snapshot.py"), encoding="utf-8").read())
    calls = [n for n in ast.walk(t) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_keep_targets"]
    assert {k.arg for n in calls for k in n.keywords} == {"yahoo", "naver"}
    t = ast.parse(open(os.path.join(root, "bot/dashboard_server.py"), encoding="utf-8").read())
    hit = [n for n in ast.walk(t) if isinstance(n, ast.If) and "'/api/targets'" in ast.unparse(n.test)]
    assert len(hit) == 1 and "self._handle_targets()" in ast.unparse(hit[0].body[0])


# ── 2026-12-26 전체 검토 ───────────────────────────────────────────────
def test_european_tickers_are_not_filed_as_american():
    assert [tg.market(x) for x in ("ASML.AS", "SIE.DE", "VOD.L", "BRK.B", "NVDA")] == [("etc", "ASML.AS"), ("etc", "SIE.DE"), ("etc", "VOD.L"), ("us", "BRK-B"), ("us", "NVDA")]
    assert set(page.FLAG) >= {"etc", "us", "kr"}


def test_us_price_carries_the_last_closed_session():
    with closing(tg.connect()) as con:                              # 12/26(토) 아침 — 성탄절 휴장이라 마지막 장은 12/24
        tg.sync_px(con, date(2026, 12, 26), now=datetime(2026, 12, 26, 7, 40, tzinfo=tg.KST), kr=lambda: ("", {}), us=lambda: {"NVDA": 188.}, asia=lambda t: {})
        assert con.execute("SELECT d FROM px WHERE m='us'").fetchone()[0] == "2026-12-24"


def test_page_says_what_is_missing_in_plain_words(con):
    seed(con)
    con.execute("INSERT INTO kv VALUES('notes', ?)", (json.dumps({"us": f"{tg.LIMITED} — 다음 실행에서 잇습니다", "px": "미국(나스닥 HTTP 403)·아시아 현재가를 못 받아 이전 값으로 견줍니다"}),))
    con.commit()
    a, b = page.warnings(page.payload(own=set()))
    assert "막고 있어 아직 없습니다. 하루 세 번" in a and "한국 종목은 정상" in a and b.startswith("미국·아시아 주가를 새로 못 받아") and "HTTP" not in b
    con.execute("INSERT INTO seen VALUES('us','NVDA',?,5)", (NOW.timestamp(),))
    con.commit()
    d = page.payload(own=set())
    assert f"{NOW:%m월 %d일 %H:%M}까지 받은 것입니다" in page.render(d)
    d["notes"] = {"kr": "처리 중 오류(X)", "us": "야후 일시정지", "px": "처리 중 오류(Y)"}
    k, u, p = page.warnings(d)
    assert k == "한국: 처리 중 오류(X)" and "정상" not in u and "잠시 멈춰" in u and "막고" not in u and p == "현재가: 처리 중 오류(Y)"
    assert page.warnings({"notes": {}, "us_t": True}) == []


def test_home_section_links_share_one_visible_style():
    """제목 옆 바로가기 넷이 같은 모양이다 — 리서치 쪽 둘만 회색이라 안 보였다(사용자 2027-01-01)."""
    import re
    from bot import dashboard
    page = dashboard._render_market_page({})
    links = re.findall(r'<a class="hd-link" href="([^"]+)"', page)
    assert links == ["targets.html", "compare.html", "earnings", "earnings_week"]
    rule = re.search(r"\.hd-link\{([^}]*)\}", page).group(1)
    assert "color:var(--accent)" in rule and "text-decoration:none" in rule
