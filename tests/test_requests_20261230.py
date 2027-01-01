"""2026-12-28~30 요청 묶음 — 화면이 아니라 결과로 잰다."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

KST = timezone(timedelta(hours=9))


# ── 네이버 검색 API 축소(2027-01-25) ─────────────────────────────────
class R:
    def __init__(self, items, code=200):
        self.items, self.status_code = items, code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return {"items": self.items}


def it(i, days):
    return {"title": f"t{i}", "link": f"https://n/{i}", "pubDate": (datetime.now(KST) - timedelta(days=days)).strftime("%a, %d %b %Y %H:%M:%S +0900")}


def test_after_the_cut_only_allowed_values_are_sent(monkeypatch, tmp_path):
    from bot import naver_news_client as nn
    asked = []

    def get(url, params=None, **k):
        asked.append(params)
        n = (params["start"] - 1) // 20
        return R([it(n * 20 + j, 40 - (n * 20 + j) / 2) for j in range(20)])
    monkeypatch.setattr(nn, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(nn.requests, "get", get)
    monkeypatch.setattr(nn, "SIM_FROM", datetime(2020, 1, 1, tzinfo=KST))
    monkeypatch.setenv("NAVER_CLIENT_ID", "a")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "b")
    got = nn.fetch_news("회사", days_back=28, max_items=10)
    assert len(asked) == 3 and all(p["sort"] == "sim" and p["display"] <= 20 and p["start"] <= 181 for p in asked)
    assert [x["date"] for x in got] == sorted((x["date"] for x in got), reverse=True) and got[0]["title"] == "t59" and len(got) == 10


def test_a_refused_date_sort_falls_to_relevance(monkeypatch):
    from bot import naver_news_client as nn
    seen = []

    def get(url, params=None, **k):
        seen.append(params["sort"])
        return R([], 400) if params["sort"] == "date" else R([it(1, 1)])
    monkeypatch.setattr(nn.requests, "get", get)
    before = nn.SIM_FROM - timedelta(minutes=1)
    assert len(nn.search("q", 20, client_id="a", client_secret="b", now=before)) == 1 and seen == ["date", "sim"]
    assert nn.by_date(before) and not nn.by_date(nn.SIM_FROM)


def test_a_failed_first_page_is_an_error_and_a_later_one_is_not(monkeypatch):
    from bot import naver_news_client as nn
    monkeypatch.setattr(nn.requests, "get", lambda url, params=None, **k: R([it(i, 1) for i in range(20)]) if params["start"] == 1 else R([], 429))
    assert len(nn.search("q", 20, client_id="a", client_secret="b", now=nn.SIM_FROM)) == 20
    monkeypatch.setattr(nn.requests, "get", lambda *a, **k: R([], 429))
    with pytest.raises(RuntimeError):
        nn.search("q", 20, client_id="a", client_secret="b", now=nn.SIM_FROM)


# ── Claude 한도 ───────────────────────────────────────────────────────
def test_the_limit_is_told_apart_from_a_failure():
    from bot.claude_sub import limited
    assert limited("sonnet: You've hit your weekly limit · resets Dec 30, 5pm (Asia/Seoul) (HTTP 429)") == "Dec 30, 5pm (Asia/Seoul)"
    assert limited("You've hit your session limit") == "알 수 없음" and limited("sonnet: 7분 안에 답이 없음") == "" and limited("") == ""


# ── 산업분석 매출 ─────────────────────────────────────────────────────
def test_companies_that_came_from_filings_get_numbers_too(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from bot.industry import ALL
    c = ALL["build"]
    monkeypatch.setattr(type(c), "db_path", lambda self: tmp_path / "x.db")
    monkeypatch.setattr(type(c), "num_path", lambda self: tmp_path / "n.db")
    monkeypatch.setattr(type(c), "contracts", lambda self, con: [{"tk": "999990.KQ"}])
    asked, now = [], datetime(2026, 12, 30, 8, tzinfo=KST)
    c.fill_numbers(now=now, num=lambda tk: asked.append(tk) or ("26.3Q", 1.0, "KRW", 1.0, "DART"), until=9e18)
    assert "999990.KQ" in asked and asked.index("999990.KQ") > asked.index(c.COS[0].tk) and len(asked) == len(set(asked))
    n = len(asked)
    c.fill_numbers(now=now + timedelta(days=1), num=lambda tk: asked.append(tk), until=9e18)
    assert len(asked) == n                                       # 엿새 안에는 다시 묻지 않는다
    c.fill_numbers(now=now + timedelta(days=7), num=lambda tk: asked.append(tk) or ("26.3Q", 1.0, "KRW", 1.0, "DART"), until=0)
    assert len(asked) == n                                       # 시간이 다 됐으면 멈춘다


# ── 설비투자 ─────────────────────────────────────────────────────────
def test_spending_abroad_comes_in_one_call_and_keeps_its_period():
    """2027-01-01 부터 회사마다 묻지 않고 트레이딩뷰에 한 번 묻는다(분기가 없는 회사는 한 해 값)."""
    from bot import ai_stack as st, ai_stack_page as page
    from bot.ai_layers import CAPEX_ABROAD, CAPEX_US
    sep, dec = 1790726400, 1767139200
    rows = {s: [-1e9, 25.0, sep, -4e9, 5.0, dec] for _g, xs in (*CAPEX_US, *CAPEX_ABROAD) for _t, _n, s in xs}
    rows |= {"HKEX:9988": [-7.5e9, 50.0, sep, -17e9, 50.3, dec], "HKEX:700": [-10e9, None, sep, -15e9, 17.6, dec], "NASDAQ:KC": [0, None, sep, -6e8, 28.9, dec], "HKEX:762": [None, None, None, -9e9, -10.7, dec], "HKEX:9888": [None] * 6}
    asked = []

    def post(url, json, **k):
        asked.append(json["symbols"]["tickers"])
        return type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"data": [{"s": a, "d": d} for a, d in rows.items()]}})()
    now = datetime(2027, 1, 1, tzinfo=KST)
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE capex(tk TEXT PRIMARY KEY, js TEXT, at TEXT)")
    n = st.pull_tv(con, now=now, scan=lambda: st.scan_tv(post))
    assert n == len(rows) - 1 and len(asked) == 1 and set(asked[0]) == set(rows)
    assert st.pull_tv(con, now=now + timedelta(hours=6), scan=lambda: 1 / 0) == 0 and st.pull_tv(con, now=now + timedelta(days=1), scan=lambda: {}) == 0      # 하루 한 번
    c = st.capex(con)
    cn = c["abroad"][0]
    by = {r["n"]: r for r in cn["rows"]}
    assert (by["알리바바"]["v"], by["알리바바"]["y"], by["알리바바"]["e"]) == (7.5e9, 50.0, "2026-09") and by["킹소프트클라우드"]["k"] == by["차이나유니콤"]["k"] == "a"      # 0 은 '분기를 안 낸다'
    assert by["텐센트"]["y"] is None and by["텐센트"]["ay"] == 17.6 and cn["miss"] == ["바이두"]
    xs = [r for r in cn["rows"] if r["k"] == "q" and r["y"] is not None]
    assert cn["n"] == len(xs) and "텐센트" not in {r["n"] for r in xs} and abs(cn["sum"] - sum(r["v"] for r in xs)) < 1
    assert abs(st._sum([{"v": 150., "y": 50., "k": "q"}, {"v": 110., "y": 10., "k": "q"}, {"v": 9e9, "y": 1., "k": "a"}])["y"] - 30.0) < 1e-9
    h = page._far(c["abroad"], c["at"])
    assert all(f"<b>{g}</b>" in h for g in ("중국", "한국", "일본", "중동·튀르키예", "중남미", "아프리카")) and " open" not in h
    assert "25년 12월 끝난 한 해" in h and "26년 7~9월" in h and "값을 받지 못한 곳: 바이두" in h and "2027-01-01 확인" in h
    assert "아직 받지 못했습니다" in page._far([{"g": "중국", "rows": [], "miss": ["알리바바"], "sum": None, "y": None, "n": 0}])
    con.execute("INSERT INTO capex VALUES('MSFT', ?, '')", (json.dumps([["2025-09-30", 10.], ["2026-09-30", 15.]]),))
    con.execute("INSERT INTO capex VALUES('EQIX', ?, '')", (json.dumps([["2025-03-31", 10.], ["2026-03-31", 15.]]),))
    us = {r["t"]: r for r in st.capex(con)["rows"]}
    assert (us["MSFT"]["v"], us["MSFT"]["y"]) == (15., 50.) and (us["EQIX"]["v"], us["EQIX"]["e"]) == (1e9, "2026-09")      # SEC 값이 먼저, 분기가 늦으면 새 것


def test_the_start_fills_it_only_once(tmp_path, monkeypatch):
    """받는 때는 이 화면의 월요일 수집 — 봇이 다시 시작할 때는 한 번도 안 받았을 때만."""
    from bot import ai_stack as st
    monkeypatch.setattr(type(st.CHAINS[1]), "num_connect", lambda s: _capex_db(tmp_path / "n.db"))
    now, got = datetime(2027, 1, 1, tzinfo=KST), {"MSFT": {"q": ["2026-09", 1e10, 5.0]}}
    assert [st.refresh_capex(now, lambda: got, first=True), st.refresh_capex(now + timedelta(days=5), lambda: 1 / 0, first=True), st.refresh_capex(now + timedelta(days=3), lambda: got)] == [1, 0, 1]


def _capex_db(p):
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE IF NOT EXISTS capex(tk TEXT PRIMARY KEY, js TEXT, at TEXT)")
    return con


def test_a_thin_answer_does_not_replace_what_we_have():
    import pytest
    from bot import ai_stack as st
    post = lambda *a, **k: type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"data": [{"s": "HKEX:9988", "d": [-1, 1, 1790726400, -1, 1, 1790726400]}]}})()      # noqa: E731
    with pytest.raises(LookupError):
        st.scan_tv(post)


def test_every_spender_has_its_own_symbol():
    from bot.ai_layers import CAPEX_ABROAD, CAPEX_US
    xs = [x for _g, r in (*CAPEX_US, *CAPEX_ABROAD) for x in r]
    assert len({t for t, _n, _s in xs}) == len({s for _t, _n, s in xs}) == len({n for _t, n, _s in xs}) == len(xs) and all(":" in s for _t, _n, s in xs)


# ── 실적 발표 결과: 아시아 ───────────────────────────────────────────
def test_past_asian_results_are_filled_once_a_month(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "e.db"))
    from bot import earn_results as er
    con, today, asked, named = er.connect(), date(2026, 12, 30), [], []
    tb = {"7203.T": [{"d": "2026-11-06", "e": 1.0, "a": 1.2}, {"d": "2026-05-08", "e": 1.0, "a": 1.0}, {"d": "2027-02-05", "e": 1.0, "a": None}], "0700.HK": []}

    def table(t):
        asked.append(t)
        return tb[t]
    kw = dict(universe={"7203.T": "jp", "0700.HK": "hk"}, table=table, paused=lambda: False, names=named.extend)
    assert er.sync_asia_back(con, today, now=1e9, **kw) == (1, 0) and named == ["7203.T"]
    assert [tuple(r) for r in con.execute("SELECT m, tk, d, eps_a FROM rep")] == [("jp", "7203.T", "2026-11-06", 1.2)]
    er.sync_asia_back(con, today, now=1e9 + 86400, **kw)
    assert len(asked) == 2
    er.sync_asia_back(con, today, now=1e9 + 31 * 86400, **kw)
    assert len(asked) == 4
    r = er.rows(con, "2026-11-01")[0]
    from bot.industry import ALL
    want = next(c.name for x in ALL.values() for c in x.COS if c.tk == "7203.T")
    assert r["v"] == "상회" and r["name"] == want


# ── 유럽 업종 ─────────────────────────────────────────────────────────
def test_europe_ranks_one_day_and_says_why_when_empty(monkeypatch, tmp_path):
    from bot import dashboard, etf_sector_client as ec
    monkeypatch.setattr(ec, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(ec, "_fetch_etf_pcts", lambda e: [{"name": "은행", "pct": 1.0, "day": "2026-12-30"}, {"name": "기술", "pct": -.5, "day": "2026-12-30"}, {"name": "미디어", "pct": 9.0, "day": "2026-12-23"}])
    m = ec.fetch_sector_movers_etf("EU")
    assert [x["name"] for x in m["up"]] == ["은행"] and m["n"] == 2 and m["of"] == 19
    h = dashboard._render_eu_sector_movers(m)
    assert "2026-12-30 장" in h and "17개는 뺐습니다" in h and "미디어" not in h
    assert "받지 못했습니다" in dashboard._render_eu_sector_movers({"up": [], "down": [], "reason": "야후 시세를 받지 못했습니다(X)"}) and dashboard._render_eu_sector_movers({}) == ""


# ── 화면 조각 ─────────────────────────────────────────────────────────
def test_tracker_tiles_carry_the_records_they_open():
    from bot import supply_chain_tracker as sc
    evs = [{"date": "2026-12-01", "bucket": b["key"], "type": sc.TYPES[0], "title": b["name"], "source": "s", "summary": ""} for b in sc.BUCKETS]
    h = sc.render_page({"events": evs, "cliffs": []}, date(2026, 12, 30), runs=[])
    assert set(re.findall(r'data-scb="(\w+)"', h)) == set(re.findall(r'<div class="sc-ev" data-b="(\w+)"', h)) == {b["key"] for b in sc.BUCKETS}


def test_every_answer_is_folded_with_its_cost_on_the_line():
    from bot import data_qa as qa
    r = {"id": "1", "at": "2026-12-26T00:00:00", "q": "q", "status": "done", "cost_usd": .02, "a": {"answer": [], "missing": "", "next": [], "odd": [], "srcs": {}}}
    head = lambda x: qa.row_html(x).split("</summary>")[0]       # noqa: E731
    assert " open" not in head(r) and "약 29원" in head(r) and "0원(구독)" in head(r | {"cost_usd": 0}) and "원" not in head({"id": "1", "at": r["at"], "q": "q", "status": "running"})


def test_closed_sites_are_gone_from_both_places():
    from bot.external_sites import nav_html
    src = open("bot/telegram_bot.py", encoding="utf-8").read()
    assert not re.search("모소밤부|camelresearch", nav_html() + src)


# ── 컨콜 날짜 ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,ok", [
    ("Acme will host a conference call at 5:00 p.m. ET to discuss results.", True),
    ("Acme will host a conference call tomorrow at 8:30 a.m. ET.", False),
    ("Acme will host a conference call on December 3 at 5:00 p.m. ET.", False),
    ("A replay of the conference call is available until 9 p.m.", False)])
def test_a_clock_without_a_date_means_the_release_day(text, ok):
    from bot.call_day import clocked
    assert clocked(text) is ok


def test_a_release_with_only_a_clock_gives_that_day_and_says_so():
    from bot import call_day
    d = call_day.find("CRM", [], "2026-10-31", filings=lambda *a: ("1", [("a", date(2026, 12, 2), "d", True)]), texts=lambda *a: ["We will host a conference call at 5:00 p.m. ET."])
    assert d["day"] == "2026-12-02" and "같은 날로 봄" in d["how"] and d["why"] == ""


# ── 한국 수출 유닛 ────────────────────────────────────────────────────
def test_a_failed_step_does_not_stop_the_factory_reading():
    s = open("deploy/trade-bot-export-flow.service", encoding="utf-8").read()
    steps = re.findall(r"^ExecStart=(-?)\S+ -m trade\.(\S+)", s, re.M)
    assert [x for _d, x in steps] == ["factory_sites", "export_flow", "factory_sites", "unit_price", "export_flow_page"] and all(d == "-" for d, _x in steps[:-1])


def test_companies_never_read_come_first(tmp_path, monkeypatch):
    from trade import factory_sites as fs
    monkeypatch.setattr(fs, "path", lambda: tmp_path / "f.json")
    monkeypatch.setattr("trade.dart_revenue.dart_key", lambda: "k")
    monkeypatch.setattr(fs, "companies", lambda: {"가": "1", "나": "2"})
    monkeypatch.setattr(fs, "all_peers", lambda: {})
    (tmp_path / "f.json").write_text(json.dumps({"가": {"at": "2020-01-01T00:00:00+09:00", "sig": fs.sig(), "why": "x"}}, ensure_ascii=False), "utf-8")
    seen = []
    fs.sync(out=lambda s: None, get=lambda n, c, k: seen.append(n) or {"code": c, "at": "2026-12-30T00:00:00+09:00", "sig": fs.sig(), "sites": {}, "hq": "", "why": ""})
    assert seen == ["나", "가"]


def test_new_unit_prices_stop_at_the_budget(tmp_path, monkeypatch):
    from trade import export_flow as ef, unit_price as up
    p = tmp_path / "e.db"
    con = up.connect(p)
    con.execute("INSERT INTO item VALUES('854232','2026-11',1,1)")
    con.commit()
    con.close()
    monkeypatch.setattr(ef, "latest", lambda con: "2026-11")
    monkeypatch.setattr(up, "pull", lambda *a, **k: pytest.fail("시간이 다 됐는데 받았다"))
    out = []
    up.sync([("exp", "8481")], path=p, out=out.append, budget_sec=-1)
    assert any("이어서" in x for x in out)
