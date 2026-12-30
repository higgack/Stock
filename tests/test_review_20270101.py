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
def test_hong_kong_counts_every_listed_company_and_others_only_the_primary_listing():
    p = {"left": "is_primary", "operation": "equal", "right": True}
    assert all((p in tv.build_query(m, ["name"], 0, 10)["filter"]) is (m != "HK") for m in tv.MARKETS)


def test_the_probe_names_what_the_filter_left_out(monkeypatch):
    sent = []

    class R:
        status_code = 200

        def json(self):
            return {"data": [{"s": "NYSE:TSM", "d": ["TSM", "Taiwan Semi"]}]}
    monkeypatch.setattr(tv, "_post", lambda m, body, s: sent.append(body) or R())
    assert tv.left_out("US") == ["TSM Taiwan Semi"] and [f["right"] for f in sent[0]["filter"] if f["left"] == "is_primary"] == [False]
    assert tv.left_out("HK") == [] and len(sent) == 1, "거르지 않는 나라는 묻지 않는다"


@pytest.mark.parametrize("sym,keep", [("HKEX:9988", True), ("HKEX:939", True), ("HKEX:8083", True), ("HKEX:89988", False), ("HKEX:4338", False)])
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
