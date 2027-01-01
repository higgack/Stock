"""🆕 넣을까요? — PPI·CPI·유동성 지표, 섹터 ETF, 유럽 대형주(사용자 2027-01-01). 네트워크·AI 0."""
import math
import re
from datetime import date, timedelta

import pandas as pd
import pytest

from bot import breadth_sectors as bs, eu_sectors as es, eu_universe as eu, fred_boards as fb, fred_boards_catalog as fc
from bot import ideas, ideas_data as dt, ideas_more as im

NOW = ideas.now_kst().replace(year=2027, month=1, day=2, hour=8)
DAY = NOW.date()
QUOTE = "The fund tracks the Korean robotics industry and trades under the code 445290 on the exchange."
PAGE = "본문입니다. " * 60 + QUOTE


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(ideas, "path", lambda: tmp_path / "ideas.json")
    yield tmp_path
    monkeypatch.undo()
    fc.refresh()
    eu.refresh()


def put(b, op, key, data=None, st="yes", **kw):
    with ideas.edit() as d:
        d["rows"].append({"id": ideas.rid("add", b, op, key, ""), "k": "add", "op": op, "b": b, "key": key, "n": key, "w": "까닭", "data": data or {}, "cos": [], "q": "", "url": "", "st": st, "at": "2027-01-02T08:00", **kw})


def bars(seed: float, n: int = 160, last: date = DAY):
    out, c = [], 100.0
    for i in range(n):
        c *= 1 + math.sin(i * seed) / 50
        out.append({"date": (last - timedelta(days=n - 1 - i)).isoformat(), "close": c})
    return out


def test_a_new_indicator_must_exist_at_the_fed_and_still_be_published(home):
    x = {"board": "cpi", "id": "CUSR0000SEXX99", "name": "CPI: 컴퓨터", "cat": fc.CPI_SERIES[0]["cat"], "stocks": "삼성전자, 델, HP"}
    ok = {"title": "Computers", "frequency_short": "M", "observation_start": "2005-01-01", "observation_end": "2026-11-01", "units_short": "Index"}
    k, n, d, _c = dt.fred_make(x, meta=lambda s: ok, today=DAY)
    assert k == "CUSR0000SEXX99" and d["b"] == "cpi" and "마지막 2026-11" in n and dt.fred_sub(k, d) == "cpi"
    for bad, m in ((x, None), (x, {**ok, "observation_end": "2026-06-01"}), (x, {**ok, "frequency_short": "Q"}), (x, {**ok, "observation_start": "2025-06-01"}), ({**x, "cat": "없는 분류"}, ok), ({**x, "id": "CPIAUCSL"}, ok), ({**x, "board": "gdp"}, ok)):
        with pytest.raises(ValueError):
            dt.fred_make(bad, meta=lambda s, m=m: m, today=DAY)
    liq = {"board": "liq", "id": "NEWLIQ", "name": "새 유동성", "cat": fc.LIQ_SERIES[0]["category"], "desc": "무엇인지 설명", "interpret": "왜 보는지 길게 적습니다", "read": "오르면 유동성이 늘어납니다", "kr": "한국에 영향을 줍니다"}
    s = dt.fred_make(liq, meta=lambda s: {**ok, "frequency_short": "Q", "observation_end": "2026-07-01", "units_short": "%"}, today=DAY)[2]["s"]
    assert set(s) >= set(fc.LIQ_SERIES[0]) - {"src"} and s["freq"] == "Q" and s["is_rate"] and s["unit"] == "%"


def test_adopted_and_dropped_indicators_change_the_list_the_boards_read(home):
    s = {"id": "CUSR0000SEXX99", "name": "CPI: 컴퓨터", "cat": fc.CPI_SERIES[0]["cat"], "stocks": "삼성전자"}
    old = fc.CPI_SERIES[3]["id"]
    put("fred", "add", s["id"], {"b": "cpi", "s": s}, sub="cpi")
    put("fred", "drop", old, sub="cpi")
    fc.refresh()
    ids = [x["id"] for x in fb.CPI_SERIES]
    assert s["id"] in ids and old not in ids and fb.CPI_SERIES is fc.CPI_SERIES
    with ideas.edit() as d:
        for r in d["rows"]:
            r["st"] = "no"
    fc.refresh()
    assert [x["id"] for x in fb.CPI_SERIES] == [x["id"] for x in fc._BASE["cpi"][1]]


def test_a_dead_indicator_is_proposed_but_never_one_the_score_needs(home):
    dead, need = "CPIUFDSL", "WALCL"

    def hist(s):
        return [("2026-03-01" if s["id"] in (dead, need) else "2026-05-01" if s.get("freq") == "Q" else "2026-12-01", 1.0)]
    xs = dt.fred_auto(NOW, hist=hist)
    assert [r["key"] for r in xs] == [dead] and xs[0]["sub"] == "cpi" and "10개월째" in xs[0]["w"]
    with pytest.raises(LookupError):
        dt.fred_auto(NOW, hist=lambda s: [])
    assert im.BOARDS["fred"].fixed(need) and all(k in dt.fred_have() for k in dt.KEEP_FRED)


def test_each_price_board_shows_only_its_own_questions(home):
    put("fred", "drop", "CPIUFDSL", st="open", sub="cpi")
    put("fred", "drop", "RMFSL", st="open", sub="liq")
    assert "CPIUFDSL" in dt.box("fred", "cpi.html") and "RMFSL" not in dt.box("fred", "cpi.html")
    assert "넣을까요? 0건" in dt.box("fred", "ppi.html") and "넣을까요? 1건" in dt.box("fred", "liquidity.html")


def test_a_sector_etf_needs_prices_and_must_not_repeat_what_we_count(home):
    have = list(bs.sectors("KR"))
    px = {t: bars(1 + i / 10) for i, t in enumerate(have)} | {"445290.KS": bars(9.1), "111111.KS": bars(1.0), "222222.KS": bars(8.0, 80), "333333.KS": bars(8.0, last=DAY - timedelta(days=40))}
    x = {"land": "KR", "tk": "445290.KS", "name": "로봇"}
    assert dt.etf_make(x, series=px.__getitem__, today=DAY)[0] == "KR:445290.KS"
    first = next(iter(bs.sectors("KR").values()))
    for bad in ({**x, "tk": "111111.KS"}, {**x, "tk": "222222.KS"}, {**x, "tk": "333333.KS"}, {**x, "tk": have[0]}, {**x, "land": "US"}, {**x, "land": "JP"}, {**x, "name": first}):
        with pytest.raises(ValueError):
            dt.etf_make(bad, series=px.__getitem__, today=DAY)


def test_the_code_must_be_written_in_the_quoted_page(home, monkeypatch):
    monkeypatch.setattr(dt, "_series", lambda t: bars(9.1 if t.startswith("445290") else hash(t) % 97 + 1.3))
    monkeypatch.setattr(dt, "SAME", 2)
    x = {"op": "add", "land": "KR", "tk": "445290.KS", "name": "로봇", "why": "로봇 업종이 커져 넣을 만합니다.", "quote": QUOTE, "url": "https://e.x/a"}
    monkeypatch.setattr(ideas, "now_kst", lambda: NOW)
    assert im.row(im.BOARDS["etf"], x, lambda u: PAGE)["key"] == "KR:445290.KS"
    with pytest.raises(ValueError, match="종목코드"):
        im.row(im.BOARDS["etf"], {**x, "tk": "445291.KS"}, lambda u: PAGE)


def test_etf_choices_reach_every_reader(home):
    from bot.etf_holdings import etf_label, etfs
    from bot.market_timing import _BREADTH_SECTORS
    gone = next(iter(_BREADTH_SECTORS["KR"]))
    put("etf", "add", "KR:445290.KS", {"land": "KR", "tk": "445290.KS", "name": "로봇"})
    put("etf", "drop", f"KR:{gone}")
    put("etf", "add", "HK:은행/0011", {"land": "HK", "group": "은행", "code": "0011"})
    assert etfs("KR") == bs.sectors("KR") and etfs("KR")["445290.KS"] == "로봇" and gone not in etfs("KR") and gone in _BREADTH_SECTORS["KR"]
    assert etf_label("KR") == "국내 섹터 ETF" and "0011" in bs.hongkong()["은행"].split() and "0011" not in bs.HK["은행"].split()
    assert etfs("US") == _BREADTH_SECTORS["US"] and etfs("EU") == {}
    assert im.BOARDS["etf"].fixed("HK:은행") and not im.BOARDS["etf"].fixed("KR:445290.KS")


def test_an_etf_without_new_prices_is_proposed_for_removal(home):
    t = next(iter(bs.EXTRA["EU"]))
    xs = dt.etf_auto(NOW, series=lambda x: bars(2.0, last=DAY - timedelta(days=60 if x == t else 1)))
    assert [r["key"] for r in xs] == [f"EU:{t}"] and "60일째" in xs[0]["w"]
    with pytest.raises(LookupError):
        dt.etf_auto(NOW, series=lambda x: [])


def _eu(extra=()):
    rows = [{"s": s, "n": n, "i": i, "cap": 3e10} for s, n, i in extra]
    return rows + [{"s": es.tv_symbol(t), "n": n, "i": "Major Banks", "cap": 1e10} for t, (n, _i) in eu.ALL.items()]


def test_europe_finds_the_big_ones_we_miss_and_the_ones_that_left(home):
    gone = list(eu.ALL)[5]
    xs = dt.eu_auto(NOW, rows=lambda: _eu([("LSE:ZZQ", "Zzq PLC", "Miscellaneous Commercial Services"), ("OMXSTO:VOLV_A", "Volvo AB Class A", "Major Banks"), ("EURONEXT:HQQ", "Hqq Holding N.V.", "Financial Conglomerates"), ("LSE:ODD", "Odd PLC", "모르는 업종")]),
                    alive=lambda ts: {t: ("Volvo AB Class B" if t == "VOLV-B.ST" else eu.ALL[t][0]) for t in ts if t != gone}, tail=lambda s: f"{s}.AS", names=lambda p: {"ZZQ.L": "제트"})
    assert [(r["op"], r["key"]) for r in xs] == [("drop", gone), ("add", "ZZQ.L"), ("add", "HQQ.AS")]
    assert xs[1]["data"] == {"tk": "ZZQ.L", "n": "제트", "i": "전문 서비스"} and "300억 달러" in xs[1]["w"]
    with pytest.raises(LookupError):
        dt.eu_auto(NOW, rows=_eu, alive=lambda ts: {})
    put("eu", "add", "ZZQ.L", xs[1]["data"])
    put("eu", "drop", gone)
    eu.refresh()
    assert eu.BIG["ZZQ.L"] == eu.ALL["ZZQ.L"] == ("제트", "전문 서비스") and gone not in eu.ALL and gone not in eu.BIG
    assert all(i in es.MAP for _n, i in eu.ALL.values())


def test_the_weekly_checks_run_without_the_ai_and_a_blocked_one_is_retried(home, monkeypatch):
    monkeypatch.setattr(ideas, "units", lambda: {})
    ran, bad = [], [1]

    def auto(k, xs):
        def f(now):
            ran.append(k)
            if k == "eu" and bad:
                bad.clear()
                raise LookupError("트레이딩뷰가 일부만 줌")
            return xs
        return f
    row = {"op": "drop", "key": "BEZ.L", "n": "비즐리", "w": "사라졌습니다"}
    for k in ("fred", "etf", "eu"):
        monkeypatch.setitem(im.BOARDS, k, im.BOARDS[k]._replace(auto=auto(k, [row] if k == "eu" else [])))
    go = lambda n: ideas.find(now=NOW + timedelta(days=n), ask=lambda p, label: ("", "한도", ""), draw=lambda ks: None, out=lambda s: None)      # noqa: E731
    go(0)
    assert ran == ["fred", "etf", "eu"] and "답을 받지 못해" in ideas.panel("eu")
    go(1)
    assert ran[3:] == ["eu"] and [r["key"] for r in ideas.rows() if r["b"] == "eu"] == ["BEZ.L"] and "답을 받지 못해" not in ideas.panel("eu")
    go(2)
    assert len(ran) == 4
    go(8)
    assert set(ran[4:]) == {"fred", "etf", "eu"} and len([r for r in ideas.rows() if r["b"] == "eu"]) == 1


def test_a_click_replaces_only_the_box_in_the_saved_page(home, monkeypatch):
    import bot.archive as ar
    monkeypatch.setattr(ar, "ARCHIVE_ROOT", home)
    put("eu", "drop", "BEZ.L", st="open")
    for p in dt.PAGES["eu"]:
        (home / p).write_text(f"앞{dt.box('eu', p)}뒤", encoding="utf-8")
    (home / "sector_mix.html").write_text("상자 없는 옛 화면", encoding="utf-8")
    ideas.decide({"id": ideas.rid("add", "eu", "drop", "BEZ.L", ""), "do": "yes"})
    h = (home / "bollinger.html").read_text(encoding="utf-8")
    assert h.startswith("앞<!--ideas-->") and h.endswith("<!--/ideas-->뒤") and "넣을까요? 0건" in h and h.count("id='ideas'") == 1
    assert (home / "sector_mix.html").read_text(encoding="utf-8") == "상자 없는 옛 화면" and "BEZ.L" not in eu.ALL


def test_every_page_carries_the_box_once(home):
    from bot import bollinger_board as bb, breadth_strategy as st, market_timing as mt, world_sector_pages as wp
    pages = {"ppi.html": fb.render_ppi_page([]), "cpi.html": fb.render_cpi_page([]), "liquidity.html": fb.render_liquidity_page([], {}, None), "breadth_strategy.html": st.render_page({}), "market_timing.html": mt.render_market_timing_page({}),
             "bollinger.html": bb.render_page({}), "sector_mix.html": wp.render_mix([], {}, NOW), "sentiment_map.html": wp.render_map({}, {}, NOW), "sector_stocks.html": wp.render_stocks({}, {}, NOW)}
    from bot import econ_calendar as ec
    pages["econ_calendar.html"] = ec.render_econ_calendar_page({"events": []})
    assert set(pages) == {p for ps in dt.PAGES.values() for p in ps}
    for k, h in pages.items():
        assert h.count("id='ideas'") == 1 and h.count(dt._MARK[0]) == 1 and ".idea button" in h and "color:var(--text)" not in re.search(r"<!--ideas--><style>.*?</style>", h, re.S)[0], k


def test_the_humanoid_and_agent_pages_ask_about_themselves(home):
    from bot import agents, agents_page, humanoid, humanoid_page
    for mod, page in ((humanoid, humanoid_page), (agents, agents_page)):
        d = mod.MAP.payload()
        d["new"] = [{"k": "x1", "n": "새분야", "w": "설명"}]
        with ideas.edit() as f:
            f["rows"] = [{"id": "z", "k": "part", "uid": "ai_power", "key": "남의것", "n": "다른 층 것", "w": "", "st": "no", "at": "2027-01-01T08:00", "on": "2027-01-01T09:00"}]
        h = page.render(d)
        assert h.count("id='ideas'") == 1 and "새분야" in h and "넣을까요? 1건" in h and "다른 층 것" not in h and ".idea button" in h


def test_one_request_fills_the_share_counts_of_europe(tmp_path, monkeypatch):
    assert es.tv_symbol("SHEL.L").startswith("LSE:") and es.tv_symbol("VOLV-B.ST") == "OMXSTO:VOLV_B"
    asked, tks = [], [t for t in eu.ALL if t.endswith(".DE")][:12]

    def post(body):
        asked.append(body)
        # 유로 1 = 1.2달러. 첫 회사는 상장하지 않은 주식이 있어 회사 전체가 두 배다
        return {"data": [{"s": x, "d": [50.0, 50.0 * 1.2 * 1000 * (2 if i == 0 else 1), 1000.0, "EUR"]} for i, x in enumerate(body["symbols"]["tickers"])]}
    got = es._shares_tv(tks, post=post)
    assert len(asked) == 1 and got[tks[0]] == pytest.approx(2000) and got[tks[1]] == pytest.approx(1000) and len(got) == 12


def test_what_the_one_request_misses_is_asked_one_by_one(tmp_path, monkeypatch):
    monkeypatch.setattr(es, "_path", lambda: tmp_path / "sh.json")
    one = []
    got = es.shares(["A.DE", "B.DE"], get=lambda t: one.append(t) or 7.0, bulk=lambda ts: {"A.DE": 3.0}, sleep=lambda s: None, now=1e9)
    assert got == {"A.DE": 3.0, "B.DE": 7.0} and one == ["B.DE"]

    def boom(ts):
        raise OSError("막힘")
    assert es.shares(["C.DE"], get=lambda t: 5.0, bulk=boom, sleep=lambda s: None, now=1e9)["C.DE"] == 5.0


def test_a_day_is_kept_even_after_other_exchanges_traded_the_next_one():
    idx = pd.bdate_range(end="2026-12-31", periods=60)
    px = {t: pd.DataFrame({"Close": [100 + j for j in range(60)], "High": 1.0, "Low": 1.0, "Volume": 1000}, index=idx) for t in eu.ALL}
    got = es.scan("2026-12-30", px=px, sh=dict.fromkeys(eu.ALL, 1e6), rate=lambda c: 1.0)
    assert len(got["rows"]) == len(eu.ALL) and got["rows"][0]["close"] == 158


def test_an_empty_country_says_why_not_that_the_list_is_missing():
    from bot import world_sector_pages as wp
    h = wp.render_stocks({"EU": {"head": "", "etfs": []}}, {}, NOW)
    assert "섹터 ETF 목록이 없습니다" not in h and "아직 이 나라의 하루치를 받지 못해 표가 비어 있습니다 — " in h


def test_bollinger_names_what_it_could_not_count():
    from bot import bollinger_board as bb
    assert bb.left_note({"A.L": {"name": "가"}}, {"left": ["A.L", "B.L"]}) == "세지 못한 종목 2곳(시세 없음·거래정지·상장 20거래일 미만): 가(A), B.L(B)" and bb.left_note({}, {"left": []}) == ""
    assert "가(A)" in bb._market_section({"market": "EU", "asof": "2026-12-30", "left_note": bb.left_note({"A.L": {"name": "가"}}, {"left": ["A.L"]})})


# ── 경제 캘린더 ──────────────────────────────────────────────────────
DAYS_ = ["2026-12-18", "2027-01-20", "2027-02-18"]
META_ = {"frequency_short": "M", "title": "New Privately-Owned Housing Units Started", "units_short": "Thous. of Units"}


def _econ(x, **k):
    from datetime import date
    return dt.econ_make(x, **{"meta": lambda s: META_, "release": lambda s: {"id": 27, "name": "New Residential Construction"}, "dates": lambda *a: DAYS_, "today": date(2027, 1, 1), **k})


def test_a_calendar_indicator_is_checked_at_the_source(home):
    x = {"id": "HOUST", "name": "주택착공", "groups": ["경기침체 조기경보", "아무말"]}
    k, n, data, _c = _econ(x)
    assert k == "x_houst" and "다음 발표 2027-01-20" in n and data["r"]["rid"] == 27 and data["r"]["series"] == "HOUST" and data["r"]["groups"] == ["경기침체 조기경보"] and not data["r"]["is_rate"]
    for bad, kw in (({**x, "id": "CPIAUCSL"}, {}), ({**x, "groups": []}, {}), (x, {"meta": lambda s: None}), (x, {"release": lambda s: None}), (x, {"meta": lambda s: {**META_, "frequency_short": "D"}}),
                    (x, {"dates": lambda *a: DAYS_[:1]}), (x, {"dates": lambda *a: ["2026-11-18", "2026-12-18"]}), (x, {"dates": lambda *a: [f"2027-01-{d:02d}" for d in range(1, 20)]})):
        with pytest.raises(ValueError):
            _econ(bad, **kw)


def test_what_is_put_in_or_taken_out_reaches_the_calendar(home, monkeypatch):
    from bot import earnings_calendar, econ_calendar as ec, fred_client as fc
    base = {r["key"] for r in ec.releases()}
    _k, n, data, _c = _econ({"id": "HOUST", "name": "주택착공", "groups": ["경기침체 조기경보"]})
    row = {"k": "add", "b": "econ", "n": n, "w": "", "st": "yes", "at": "2027-01-01T08:00", "on": "2027-01-01T09:00", "cos": [], "q": "", "url": ""}
    with ideas.edit() as d:
        d["rows"] = [{**row, "id": "1", "op": "add", "key": "x_houst", "data": data}, {**row, "id": "2", "op": "drop", "key": "ppi", "data": {}}, {**row, "id": "3", "op": "add", "key": "실적 PLTR", "data": {"tk": "PLTR"}}, {**row, "id": "4", "op": "drop", "key": "실적 TXN", "data": {}}]
    assert {r["key"] for r in ec.releases()} == base - {"ppi"} | {"x_houst"} and "PLTR" in ec.watchlist() and "TXN" not in ec.watchlist()
    asked = []
    monkeypatch.setattr(fc, "find_release_id", lambda s: asked.append(s) or 10)
    monkeypatch.setattr(fc, "fetch_release_dates", lambda rid, a, z: DAYS_)
    monkeypatch.setattr(fc, "fetch_history", lambda sid, **k: [("2026-11-01", 1300.0)])
    monkeypatch.setattr(fc, "fetch_observation_asof", lambda sid, d: ("2026-11-01", 1300.0))
    monkeypatch.setattr(earnings_calendar, "_fetch_us_month", lambda y, m: [{"symbol": "PLTR", "date": "2027-02-02"}, {"symbol": "TXN", "date": "2027-01-26"}])
    got = ec._load_econ_calendar("2027-01-01")
    e = next(x for x in got["events"] if x["key"] == "x_houst")
    assert e["release_id"] == 27 and e["next"] == "2027-01-20" and e["actuals"][0]["value"] == 1300.0 and "New Residential Construction" not in asked
    h = ec.render_econ_calendar_page(got)
    assert "주택착공" in h and "PPI" not in h.split("</h1>")[1].split("</p>")[0] and "PLTR" in h and "TXN" not in h


def test_a_schedule_that_stopped_is_asked_about(home):
    from bot import econ_calendar as ec
    find = {r["search"]: i for i, r in enumerate(ec.releases(), 1)}
    gone = find["Surveys of Consumers"]
    got = dt.econ_auto(NOW, find=find.get, dates=lambda rid, a, z: [] if rid == gone else DAYS_)
    assert [r["key"] for r in got] == ["umich"] and got[0]["op"] == "drop"
    with pytest.raises(LookupError):
        dt.econ_auto(NOW, find=lambda s: None, dates=lambda *a: [])
