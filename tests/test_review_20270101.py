"""2026-12-30 하루에 만든 것들을 실제 원천으로 다시 돌려 보고 찾은 결함들."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from bot import breadth_sectors as sec
from bot import quarter_report as qr
from bot import tv_scanner as tv
from bot import world_sectors as ws

NOW = datetime(2026, 12, 30, 21, 0, tzinfo=timezone(timedelta(hours=9)))


# ── 홍콩: 주 상장이 상하이·런던·뉴욕인 큰 회사 ────────────────────────────
def test_where_big_companies_are_primary_elsewhere_every_listing_counts():
    p = {"left": "is_primary", "operation": "equal", "right": True}
    assert all((p in tv.build_query(m, ["name"], 0, 10)["filter"]) is (m not in ("US", "CN_A", "HK")) for m in tv.MARKETS)


def test_the_probe_names_what_the_filter_left_out(monkeypatch):
    sent = []

    class R:
        status_code = 200

        def json(self):
            return {"data": [{"s": "NYSE:TSM", "d": ["TSM", "Taiwan Semi"]}]}
    monkeypatch.setattr(tv, "_post", lambda m, body, s: sent.append(body) or R())
    assert tv.left_out("JP") == ["TSM Taiwan Semi"] and [f["right"] for f in sent[0]["filter"] if f["left"] == "is_primary"] == [False]
    assert tv.left_out("HK") == [] and len(sent) == 1, "거르지 않는 나라는 묻지 않는다"


@pytest.mark.parametrize("sym,keep", [("HKEX:9988", True), ("HKEX:939", True), ("HKEX:8083", True), ("HKEX:89988", False), ("HKEX:4338", False), ("SSE:900901", False), ("SZSE:200002", False), ("SSE:601398", True)])
def test_second_counters_and_the_pilot_programme_are_not_hong_kong_companies(sym, keep):
    r = {"symbol": sym, "name": sym[5:], "description": "x", "sector": "Finance", "industry": "Major Banks", "close": 10.0, "change": 1.0, "volume": 5e6, "Value.Traded": 5e7,
         "market_cap_basic": 1e11, "average_volume_30d_calc": 4e6, "currency": "HKD", "fundamental_currency_code": "HKD"}
    assert bool(ws.normalize(r)) is keep


# ── 미국 분기 숫자 ─────────────────────────────────────────────────
def concept(rows):
    return {"units": {"USD": [{"start": s, "end": e, "val": v, "filed": f} for s, e, v, f in rows]}}


COST = {"Revenues": [], "RevenueFromContractWithCustomerExcludingAssessedTax": [
            ("2025-09-01", "2025-11-23", 67.3, "2025-12-17"), ("2025-11-24", "2026-02-15", 69.6, "2026-03-10"), ("2025-09-01", "2026-02-15", 136.9, "2026-03-10"), ("2026-02-16", "2026-05-10", 70.5, "2026-06-04"),
            ("2025-09-01", "2026-05-10", 207.4, "2026-06-04"), ("2025-09-01", "2026-08-30", 303.1, "2026-10-08"), ("2026-08-31", "2026-11-22", 75.8, "2026-12-17")],
        "NetIncomeLoss": [("2025-09-01", "2025-11-23", 2.0, "2025-12-17"), ("2025-09-01", "2026-05-10", 6.2, "2026-06-04"), ("2025-09-01", "2026-08-30", 9.2, "2026-10-08"), ("2026-08-31", "2026-11-22", 2.5, "2026-12-17")],
        "NetCashProvidedByUsedInOperatingActivities": [("2025-09-01", "2025-11-23", 4.7, "2025-12-17"), ("2025-09-01", "2026-05-10", 11.1, "2026-06-04"), ("2025-09-01", "2026-08-30", 15.8, "2026-10-08"), ("2026-08-31", "2026-11-22", 5.4, "2026-12-17")],
        "PaymentsToAcquirePropertyPlantAndEquipment": [("2023-09-04", "2024-09-01", 4.7, "2024-10-09")],
        "PaymentsToAcquireOtherPropertyPlantAndEquipment": [("2025-09-01", "2025-11-23", 1.5, "2025-12-17"), ("2025-09-01", "2026-05-10", 4.2, "2026-06-04"), ("2025-09-01", "2026-08-30", 6.4, "2026-10-08"), ("2026-08-31", "2026-11-22", 2.2, "2026-12-17")]}


def test_a_company_whose_quarters_do_not_match_the_calendar(tmp_path, monkeypatch):
    """코스트코 실측 모양 — 묶음표에는 분기가 달력마다 하나뿐이고, 넷째 분기는 16주이며, 설비투자 이름을 바꿨다."""
    monkeypatch.setenv("TRADINGAGENTS_QREP_DB", str(tmp_path / "q.db"))
    asked = []

    def get(u):
        asked.append(u)
        if "companyconcept" in u:
            return concept(COST.get(u.rsplit("/", 1)[1][:-5], []))
        tag, _u, per = u.split("us-gaap/")[1][:-5].split("/")
        q4 = {"RevenueFromContractWithCustomerExcludingAssessedTax": 75.8, "NetIncomeLoss": 2.5}
        return {"data": [{"cik": 7, "start": "2026-08-31", "end": "2026-11-22", "val": q4[tag], "accn": "0-1-2"}]} if tag in q4 and per == "CY2026Q4" else {}
    con = qr.connect()
    uni = {"COST": ("Costco", "Retail", 4e11, "2026-12-30")}
    qr.sync_us(con, now=NOW, get=get, uni=uni, cik={"COST": "7"})
    r = qr.rows(con, "US")[0]
    assert r["e"] == "2026-11-22" and r["es"] == ["2026-11-22", "2026-08-30", "2025-11-23"]
    assert r["rev"] == pytest.approx([75.8, 95.7, 67.3]) and r["ni"] == pytest.approx([2.5, 3.0, 2.0]) and r["fcf"] == pytest.approx([3.2, 2.5, 3.2])
    n = len([u for u in asked if "Revenue" in u and "companyconcept" in u])
    qr.sync_us(con, now=NOW, get=get, uni=uni, cik={"COST": "7"})
    assert len([u for u in asked if "Revenue" in u and "companyconcept" in u]) == n, "같은 분기에는 한 번만 채운다"
    con.close()


# ── Breadth: 지수를 못 받은 날 ──────────────────────────────────────
def bars(n=250, step=.001):
    return [{"date": f"{2025 + i // 336}-{i // 28 % 12 + 1:02d}-{i % 28 + 1:02d}", "close": 100 * (1 + step) ** i} for i in range(n)]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sec, "_path", lambda m: tmp_path / f"{m}.json", raising=False)
    return tmp_path


def test_a_failed_index_keeps_the_last_series_instead_of_an_empty_country(home, monkeypatch):
    full = bars()
    b, r, miss = sec.fetch("JP", lambda t, days=400: full, exp=full[-1]["date"])
    assert b and len(r) == len(sec.sectors("JP")) and not miss
    asked = []
    later = sec.time.time() + 4000
    monkeypatch.setattr(sec.time, "time", lambda: later)
    b2, r2, _m = sec.fetch("JP", lambda t, days=400: asked.append(t) or [], exp="2099-01-01")
    assert b2 == b and r2 == r and len(asked) == 1, "지수가 없으면 섹터는 묻지 않는다"


def test_taiwan_falls_back_to_the_index_on_yahoo(home):
    full, asked = bars(), []
    b, r, _m = sec.fetch("TW", lambda t, days=400: asked.append(t) or full, tw=lambda n, a: [] if n == "TAIEX" else full, exp=full[-1]["date"])
    assert b[-1] == full[-1] and asked == ["^TWII"] and len(r) == len(sec.sectors("TW"))


# ── 2026-12-31: 미국 ADR · 한글 이름 · 일본 업종 묶음 ─────────────────────────
def test_adrs_count_and_a_second_share_class_does_not_count_twice():
    raw = [{"symbol": s, "description": d, "sector": "T", "industry": "I", "close": 10.0, "change": c, "Value.Traded": 5e7, "market_cap_basic": cap, "average_volume_30d_calc": 1e6,
            "currency": "USD", "fundamental_currency_code": "USD", "is_primary": p} for s, d, c, cap, p in (
        ("NASDAQ:GOOG", "Alphabet Inc. Class C", 1.0, 4e12, False), ("NASDAQ:GOOGL", "Alphabet Inc. Class A", 1.0, 4e12, True), ("NYSE:TSM", "Taiwan Semiconductor Manufacturing Co., Ltd. Sponsored ADR", -1.0, 1e12, False),
        ("NYSE:BRK.B", "Berkshire Hathaway Inc. Class B", 2.0, 1e12, False), ("NYSE:BRK.A", "Berkshire Hathaway Inc. Class A", 2.0, 1e12, True), ("NASDAQ:AAPL", "Apple Inc.", 0.0, 5e12, True))]
    assert tv.twins(raw) == {"NASDAQ:GOOG", "NYSE:BRK.B"}
    rows = ws._rows(tv, "US", raw)
    assert {r[0]: r[9] for r in rows} == {"NASDAQ:GOOG": 1, "NASDAQ:GOOGL": 0, "NYSE:TSM": 1, "NYSE:BRK.B": 1, "NYSE:BRK.A": 0, "NASDAQ:AAPL": 0}
    m = ws.aggregate(rows)["mkt"]
    assert m["cap"] == 10e12 and m["val"] == 3e8, "등락 가중은 미국이 주 상장인 회사마다 한 번, 거래대금은 전부"
    assert not any(r[9] for r in ws._rows(tv, "JP", raw)), "주 상장만 받는 나라는 이름이 같아도 그대로"


def test_big_asian_companies_get_korean_names_and_the_rest_are_asked_for_later(monkeypatch):
    from bot import chart_translate, earn_results, world_sector_pages as wp
    monkeypatch.setattr(earn_results, "asia_names", lambda: {"0700.HK": "텐센트"})
    asked = []
    monkeypatch.setattr(chart_translate, "translate_names_kr", lambda p, cache_only=False: asked.append(cache_only) or {"0005.HK": "HSBC", "9988.HK": "알리바바"})
    it = lambda s, n, cap: {"sym": f"HKEX:{s}", "name": n, "cap": cap, "sector": "F", "industry": "B", "chg": [1.0] + [None] * 4, "val": [1e9] + [None] * 4, "fx": 0}      # noqa: E731
    st = {"stocks": {"700": it("700", "TENCENT", 5e12), "9988": it("9988", "BABA", 3e12), "5": it("5", "HSBC HOLDINGS PLC", 2e12), "1299": it("1299", "AIA", 1e12)}, "mval": [4e9] + [None] * 4, "labels": {"sec": {}, "ind": {}}}
    ko, need = wp.ko_names("HK", st)
    assert ko == {"700": "텐센트", "9988": "알리바바", "5": "HSBC"} and need == [("1299.HK", "AIA")] and asked == [True]
    monkeypatch.setattr(wp.ws, "MIN_N", 1)
    assert [r["nm"] for r in wp.top_by_cap(st, ko)[0]["rows"]] == ["텐센트", "알리바바", "HSBC HOLDINGS PLC", "AIA"]
    assert wp.ko_names("US", st) == ({}, [])


def test_missing_names_are_filled_in_the_background_forty_at_a_time(monkeypatch):
    import threading
    from bot import chart_translate, world_sector_pages as wp
    got, done = [], threading.Event()
    monkeypatch.setattr(chart_translate, "translate_names_kr", lambda p, cache_only=False: got.append(len(p)) or (done.set() if len(got) == 3 else None))
    wp._ko_warm([(f"{i}.HK", "x") for i in range(90)])
    assert done.wait(5) and got == [40, 40, 10]


def test_japanese_sectors_come_from_the_exchange_list(monkeypatch):
    import io

    import pandas as pd

    from bot import intl_universe as iu
    f = io.BytesIO()
    pd.DataFrame({"日付": 1, "コード": ["7203", "8306", "1306", "9999"], "銘柄名": "x", "市場・商品区分": ["プライム（内国株式）", "プライム（内国株式）", "ETF・ETN", "プライム（内国株式）"], "33業種コード": "3700", "33業種区分": "x",
                  "17業種コード": [6, 15, "-", 6], "17業種区分": "x", "規模コード": 1, "規模区分": ["TOPIX Core30", "TOPIX Large70", "-", "TOPIX Small 1"]}).to_excel(f, index=False)
    assert iu._parse_jp17(f.getvalue()) == {"7203.T": [6, 0], "8306.T": [15, 1]}
    monkeypatch.setattr(iu, "jp_topix17", lambda: {"7203.T": [6, 0], "7267.T": [6, 1], "8306.T": [15, 0]})
    monkeypatch.setattr(ws, "stored_dates", lambda m: [])
    assert sec.japan() == {"자동차·수송기기": ["7203.T", "7267.T"], "은행": ["8306.T"]}


def test_a_japanese_sector_is_a_basket_and_falls_back_to_its_etf(home):
    full, asked = bars(), []
    px = {t: {r["date"]: r["close"] for r in bars(step=.003)} for t in ("a", "b", "c")}
    _b, r, miss = sec.fetch("JP", lambda t, days=400: asked.append(t) or full, closes=lambda ts: px, jp=lambda: {"은행": ["a", "b", "c"], "식품": ["a"]}, exp=full[-1]["date"])
    assert not miss and len(r) == 17 and "1631.T" not in asked and "1617.T" in asked and r["은행"][-1]["close"] / r["은행"][0]["close"] > 2
