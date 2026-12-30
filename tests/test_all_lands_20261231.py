"""빠져 있던 나라 채우기(사용자 2026-12-30 "빠진 곳들 다 채워져")."""
from __future__ import annotations

from datetime import date

import pytest

from bot import world_sector_pages as wp
from bot import world_sectors as ws


def row(sym, cur="HKD", fcur="CNY", **k):
    return {"symbol": sym, "description": "x", "sector": "Finance", "industry": "Major Banks", "close": 5.0, "change": 1.0, "Value.Traded": 1e8, "market_cap_basic": 1e12,
            "currency": cur, "fundamental_currency_code": fcur, **k}


def test_hong_kong_rows():
    assert ws.normalize(row("HKEX:939"))[9] == 0, "위안으로 재무를 적는 본토 회사도 등락 계산에 든다"
    assert ws.normalize(row("HKEX:5", fcur="USD"))[9] == 0 and ws.normalize(row("NYSE:TSM", "USD", "TWD"))[9] == 1
    assert ws.normalize(row("HKEX:80700", "CNY")) is None and ws.normalize(row("HKEX:8069"))[0] == "HKEX:8069", "위안 창구만 뺀다(창업판 네 자리는 남긴다)"
    assert wp.lookup_ticker("HKEX:700") == "0700.HK" and wp.lookup_ticker("HKEX:9988") == "9988.HK" and wp.lookup_ticker("HKEX:X1") == ""
    assert set(wp.CURRENCY) == set(ws.MARKETS) and ws.session_times("HK", "2026-12-30") and not ws.session_times("HK", "2026-12-25")


def test_the_yuan_counter_does_not_push_out_the_real_stock(monkeypatch):
    """2026-12-31 VM 실측 — 차이나모바일·알리바바·CNOOC 가 등락 가중에서 빠져 있었다. 위안 창구(80941)가 같은 회사의 대표로 뽑힌 뒤 버려졌다."""
    from bot import tv_scanner as tv
    x = lambda s, d, p=False: {**row(s), "description": d, "is_primary": p}                                      # noqa: E731
    raw = [x("HKEX:89988", "Alibaba Group Holding Limited", True), x("HKEX:9988", "Alibaba Group Holding Limited"), x("HKEX:80941", "China Mobile Limited"),
           x("HKEX:941", "China Mobile Limited"), x("HKEX:700", "Tencent Holdings Ltd", True), x("HKEX:80700", "Tencent Holdings Ltd")]
    assert {r[0]: r[9] for r in ws._rows(tv, "HK", raw)} == {"HKEX:9988": 0, "HKEX:941": 0, "HKEX:700": 0}
    b = [x("SSE:900901", "Shanghai INESA Class B", True), x("SSE:600602", "Shanghai INESA Class A")]
    assert {r[0]: r[9] for r in ws._rows(tv, "CN_A", b)} == {"SSE:600602": 0}
    # 잘못 표시된 날이 주 앞에 있어도 그 주 지도는 마지막으로 받은 날의 표시를 쓴다
    day = lambda fx: {"rows": [["HKEX:941", "CM", "T", "I", 1.0, 1e9, 1e12, 1e9, 80.0, fx]], "labels": {}}      # noqa: E731
    got = {"2026-12-28": day(1), "2026-12-29": day(0)}
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: got.get(d))
    assert ws.week_stocks("HK", date(2026, 12, 28))["stocks"]["941"]["fx"] == 0


def test_europe_is_not_america(monkeypatch):
    from bot import eu_universe as eu, live_pct, stock_snapshot as ss, world_quote as wq
    monkeypatch.setattr(eu, "quote", lambda t: {"price": 250.0, "pct": 1.2, "ts": "2026-12-30"} if t == "SAP.DE" else None)
    monkeypatch.setattr("requests.get", lambda *a, **k: pytest.fail("네이버 해외에 유럽을 묻지 않는다"))
    assert wq.fetch_world_quote("SAP.DE") is None and live_pct.market_of("SAP.DE") == "EU" and live_pct.market_of("BRK-B") == "US"
    assert live_pct.fetch_one("SAP.DE")["pct"] == 1.2 and live_pct.fetch_one("SAP.DE")["src"] == "야후"
    i = ss.naver_info_fallback("SAP.DE")
    assert i["currentPrice"] == 250.0 and i["currency"] == "EUR" and i["_live_src"] == "야후 저장 시세"
    assert ss.naver_info_fallback("ZZZ.DE") is None and ss._live_market("AAA.XX") == ""


def test_alpha_lab_counts_europe_apart():
    from bot import alpha_playbook as ap
    e = [{"date": "2026-12-01", "ticker": t, "rating": "Buy", "alpha": "+5.0%", "pending": False} for t in ("SAP.DE", "AAPL")]
    assert {r["ticker"]: r["market"] for r in ap.graded(e)} == {"SAP.DE": "EU", "AAPL": "US"}
    h = ap.render_page(e, date(2026, 12, 30), "g")
    assert "<td>유럽</td>" in h and "<td>미국</td>" in h


def test_the_timing_page_draws_seven_breadth_cards(monkeypatch):
    from bot import breadth_sectors as sec, market_timing as mt
    up = [{"date": f"d{i:03}", "close": 100.0 + i} for i in range(250)]
    dn = [{"date": f"d{i:03}", "close": 900.0 - i} for i in range(250)]
    monkeypatch.setattr(sec, "fetch", lambda m, s, **k: (up, {"은행": up, "화학": dn}, ["보험"]))
    b = {m: mt.fetch_market_breadth(m) for m in ("JP", "TW", "CN_A", "HK", "EU")}
    assert all(x["pct_above_50dma"] == 50.0 and x["as_of"] == "d249" and x["sectors_missing"] == ["보험"] for x in b.values())
    h = mt.render_market_timing_page({"markets": {}, "breadth": b})
    for m in sec.MARKETS:
        assert f"breadth, {sec.NAME[m]})" in h
    assert "우리가 만들어 씁니다" in h and h.count("일봉을 하나도") == 2, "한국·미국은 이번에 못 받았다"


def test_every_board_list_has_all_seven():
    from bot import alpha_playbook as ap, bollinger_board as bb, breadth_sectors as sec, quarter_report as q, research_archive as ra
    want = {"KR", "US", "JP", "TW", "CN_A", "HK", "EU"}
    for got in (ws.MARKETS, wp.STOCK_MARKETS, ap._MARKETS, bb.MARKETS, sec.MARKETS, ra.WS_MARKETS, {"CN_A" if m == "CN" else m for m in q.MKS}):
        assert set(got) == want


def test_a_limited_yahoo_is_not_a_reason_to_swap_the_etf(monkeypatch, capsys):
    from bot.scripts import breadth_etf_probe as p
    monkeypatch.setattr(p, "fetch_index_history", lambda t, days=280: [{"date": "2026-12-30", "close": 1, "volume": 9999}] * 243)
    monkeypatch.setattr(p, "_name", lambda t: "")
    monkeypatch.setattr("sys.argv", ["x", "--market", "JP"])
    assert p.main() == 2
    o = capsys.readouterr().out
    assert "교체 필요" not in o and "판정 불가 17(일봉은 정상)" in o and '"1617.T": "식품",\n' in o
