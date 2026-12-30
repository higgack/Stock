"""유럽 추가(사용자 2026-12-30 "유럽도 추가할수 있는건 해줘") — 목록·시세 한 번으로 두 화면 · 유로 거래대금 · 시장 구분."""
import re

import pandas as pd
import pytest

from bot import eu_universe as eu

RATE = {"EUR": 1.0, "GBp": 0.0115, "DKK": 0.134, "CHF": None}


def bars(closes, *, end="2026-12-30", vol=1_000_000):
    i = pd.date_range(end=end, periods=len(closes), freq="B")
    return pd.DataFrame({"High": [c * 1.01 for c in closes], "Low": [c * 0.99 for c in closes], "Close": closes, "Volume": vol}, index=i)


def test_the_list_is_clean():
    assert len(eu.ALL) == len(eu._parse(eu._BIG)) + len(eu._parse(eu._MORE)), "같은 종목을 두 번 적었다"
    assert len(eu.BIG) > 300 and all(eu.is_eu(t) for t in eu.ALL)
    assert all(re.search("[가-힣A-Z0-9]", n) and i for n, i in eu.ALL.values())
    names = [n for n, _i in eu.ALL.values()]
    assert len(names) == len(set(names)), "한 회사가 두 거래소로 들어왔다"


def test_market_of_a_ticker():
    assert eu.is_eu("sap.de") and eu.is_eu("BT-A.L") and eu.is_eu("NOVO-B.CO")
    assert not any(eu.is_eu(t) for t in ("AAPL", "BRK.B", "005930.KS", "7203.T", "0700.HK", "", None, ".DE"))


def test_one_download_makes_both_boards():
    b = eu.build({"SAP.DE": bars([100 + i for i in range(30)]), "SHEL.L": bars([3000 - 10 * i for i in range(30)]), "NOVO-B.CO": bars([400] * 29 + [430]),
                  "NESN.SW": bars([90] * 29 + [80]), "MC.PA": bars([500] * 30, end="2026-12-29"), "ENI.MI": bars([15] * 29 + [60])}, rate=RATE.get)
    assert b["day"] == "2026-12-30" and b["n"] == 4, "그날 쉰 거래소의 옛 값과 분할이 덜 반영된 봉은 뺀다"
    assert [r["ticker"] for r in b["up"]] == ["NOVO-B.CO", "SAP.DE"] and [r["ticker"] for r in b["down"]] == ["NESN.SW", "SHEL.L"]
    assert {r["ticker"] for r in b["high"]} == {"SAP.DE", "NOVO-B.CO"} and {r["ticker"] for r in b["low"]} == {"SHEL.L", "NESN.SW"}
    v = {r["ticker"]: r for r in b["up"] + b["down"]}
    assert v["SHEL.L"]["value"] == pytest.approx(2710 * 1e6 * 0.0115 / 1e8, abs=1e-3), "런던은 펜스라 유로로 바꿀 때 100으로 나눈 환율을 쓴다"
    assert v["NESN.SW"]["value"] is None and b["no_fx"] == ["CHF"], "환율을 못 받으면 지어내지 않는다"
    assert v["SHEL.L"]["name"] == "🇬🇧 쉘 · 펜스" and v["SHEL.L"]["ind"] == "석유·가스"


def test_pence_and_euro_rate():
    pool = {"EURUSD": {"close": 1.10}, "GBPUSD": {"close": 1.32}, "USDSEK": {"close": 10.0}}
    assert eu.eur_rate("EUR", {}) == 1.0 and eu.eur_rate("GBp", pool) == pytest.approx(0.012) and eu.eur_rate("SEK", pool) == pytest.approx(1 / 11)
    assert eu.eur_rate("CHF", pool) is None


def test_compute_writes_two_boards_and_keeps_the_old_one_on_a_bad_day(monkeypatch):
    import bot.finviz_client as f
    box = {}
    monkeypatch.setattr(f, "_cached", lambda n, ttl=0: None)
    monkeypatch.setattr(f, "_cache_write", lambda n, o: box.update({n: o}))
    monkeypatch.setattr(f, "yf_paused", lambda: False)
    monkeypatch.setattr(eu, "eur_rate", lambda c, pool=None: 1.0)
    monkeypatch.setattr(eu, "_download", lambda tks: ({t: bars([10] * 29 + [11]) for t in tks[:300]}, 0))
    eu.compute()
    assert len(box[eu.MV_CACHE]["up"]) == eu.TOP and len(box[eu.HL_CACHE]["high"]) == 300 and "12-30 장" in box[eu.HL_CACHE]["source"]
    assert len(box[eu.PX_CACHE]["px"]) == 300
    box.clear()
    monkeypatch.setattr(eu, "_download", lambda tks: ({t: bars([10] * 30) for t in tks[:100]}, 3))
    with pytest.raises(RuntimeError, match="100종목만 받음"):
        eu.compute()
    assert not box, "절반도 못 받은 날이 저장분을 덮었다"


def test_the_pages_say_the_price_is_in_local_money(monkeypatch):
    from bot import intl_highlow, intl_movers, intl_pages
    b = eu.build({"SAP.DE": bars([100 + i for i in range(30)]), "SHEL.L": bars([3000 - 10 * i for i in range(30)])}, rate=RATE.get)
    monkeypatch.setattr(intl_movers, "fetch_intl_movers", lambda m: {"up": b["up"], "down": b["down"], "ts": "12-30 22:45 KST", "source": "유럽 주요 2종목(야후 일봉) · 12-30 장"})
    monkeypatch.setattr(intl_highlow, "fetch_intl_highlow", lambda m: {"high": b["high"], "low": b["low"], "ts": "12-30 22:45 KST", "source": "유럽 주요 2종목(야후 일봉) · 12-30 장"})
    for html, other in ((intl_pages.render_intl_movers_page("EU"), "eu52"), (intl_pages.render_intl_highlow52_page("EU"), "eumovers")):
        assert "🇪🇺 유럽" in html and "🇬🇧 쉘 · 펜스" in html and "거래대금(백만€)" in html and "그 나라 통화" in html
        assert ">시총" not in html and "네이버" not in html.split('id="live-sub"')[1][:600] and f'href="{other}"' in html and 'href="market.html"' in html


def test_routes_and_live_refresh_know_europe():
    import inspect

    from bot import dashboard_server
    from bot.live_refresh import LIVE_REFRESH_JS
    s = inspect.getsource(dashboard_server)
    assert s.count('"/eu52"') >= 3 and s.count('"/eumovers"') >= 3
    assert "'/eu52':'EU'" in LIVE_REFRESH_JS and "market==='EU'" in LIVE_REFRESH_JS


def test_names_beside_companies_get_a_stored_change(monkeypatch):
    import bot.finviz_client as f
    from bot import live_pct
    monkeypatch.setattr(f, "_cached", lambda n, ttl=0: {"day": "2026-12-30", "px": {"SAP.DE": [129.0, 0.78]}} if n == eu.PX_CACHE else None)
    assert live_pct.fetch_one("SAP.DE") == {"pct": 0.78, "ts": "2026-12-30", "src": "야후", "d": "2026-12-30", "price": 129.0}
    assert live_pct.fetch_one("BNP.PA") is None


def test_other_boards_take_europe(monkeypatch):
    from bot import bollinger_board as bb, earn_results as er, market_timing as mt
    from bot.dashboard import _ticker_market
    from bot.market import detect_market
    from bot.market_favorites import _detect_country
    from bot.market_overview import _intl_earnings_universe, fetch_recent_research_intl
    uni, meta = bb._universe("EU")
    assert len(uni) == len(eu.BIG) and uni["SAP.DE"]["name"] == "SAP" and meta["label"] == "유럽 대형주" and bb.exchange_tag("SHEL.L") == "영국"
    assert dict(_intl_earnings_universe("EU"))["MC.PA"] == "LVMH" and fetch_recent_research_intl("EU") == []
    assert er.asia_names()["SHEL.L"] == "쉘" and er.ASIA["EU"] == "eu"
    assert mt._market_of("EXSA.DE") == "EU" and not mt._quote_tail_supported("EXSA.DE") and mt._market_closed_today("EU") is not None
    assert _ticker_market("ASML.AS") == "EU" and _detect_country("ASML.AS") == "NL" and _detect_country("AAPL") == "US"
    assert detect_market("SAP.DE") == "US", "여기에 기대는 곳이 많아 그대로 둔다"


def test_past_reports_of_european_companies_are_filed_as_europe(monkeypatch, tmp_path):
    from datetime import date

    from bot import earn_results as er
    monkeypatch.setattr(er, "db_path", lambda: tmp_path / "r.db")
    con, seen = er.connect(), []
    er.sync_asia_back(con, date(2026, 12, 30), table=lambda t: seen.append(t) or [{"d": "2026-12-20", "e": 1.0, "a": 1.2}], paused=lambda: False, names=lambda t: {}, now=1e9)
    got = {r["tk"]: r["m"] for r in con.execute("SELECT m, tk FROM rep")}
    assert got and all((m == "eu") == eu.is_eu(t) for t, m in got.items())


def test_screener_caps_are_in_euro(monkeypatch):
    from bot import stock_screener as ss
    hits = [{"ticker": "SHEL.L", "name": "x", "mcap": 100_000.0}, {"ticker": "NESN.SW", "name": "x", "mcap": 200_000.0}, {"ticker": "SAP.DE", "name": "x", "mcap": 150_000.0}]
    monkeypatch.setattr(ss, "_screen_yf", lambda c, u, m, **k: ss.ScreenResult(conditions=c, hits=[dict(h) for h in hits], total_universe=len(u), elapsed_sec=0, market=m))
    monkeypatch.setattr(eu, "eur_rate", lambda c, pool=None: {"GBP": 1.2, "EUR": 1.0}.get(c))
    r = ss._screen_eu([])
    assert [(h["name"], h["mcap"]) for h in r.hits] == [("SAP", 150_000.0), ("쉘", 120_000.0), ("네슬레", None)] and r.total_universe == len(eu.BIG)


def test_every_industry_row_uses_the_same_name():
    """같은 유럽 회사가 산업 목록과 유럽 목록에서 다른 이름이면 화면마다 갈린다."""
    from bot.industry_catalog import industries
    bad = {c.tk: (c.name, eu.ALL[c.tk][0]) for y in industries() for c in y.topic.cos if c.tk in eu.ALL and re.sub(r"\W", "", c.name) != re.sub(r"\W", "", eu.ALL[c.tk][0])}
    assert not bad, bad
