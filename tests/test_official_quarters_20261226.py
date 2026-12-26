"""서버 점검에서 나온 것(2026-12-26) — 야후가 빈칸인 회사 분기, 점검이 다른 폴더·다른 칸을 본 것, 두 달 전 컨콜이 '새 컨콜' 로 뜬 것."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from bot import calls, chain_map, industry, longfin, memory_cycle, notes, notes_page, ticker_flow
from bot.scripts import new_boards_audit as audit

NOW = datetime(2026, 12, 26, 9, tzinfo=notes.KST)


@pytest.fixture(autouse=True)
def _alone(monkeypatch, tmp_path):
    for k in ("NOTES", "TARGETS", "EARN", "CALLS"):
        monkeypatch.setenv(f"TRADINGAGENTS_{k}_DB", str(tmp_path / f"{k}.db"))
    monkeypatch.setattr(memory_cycle, "db_path", lambda: tmp_path / "memory_cycle.db")


def table(src="SEC EDGAR 공시 원본(10-K·10-Q)", cur="USD", q=None):
    return {"src": src, "cur": cur, "q": q if q is not None else [
        {"end": "2025-08-28", "p": "FY2025 4분기", "v": {"rev": 100., "op": 20., "inv": 50.}},
        {"end": "2026-05-28", "p": "FY2026 3분기", "v": {"rev": 180., "op": 60., "inv": 55.}},
        {"end": "2026-09-03", "p": "FY2026 4분기", "v": {"rev": 200., "op": 80., "inv": 60.}, "s": ""}]}


@pytest.fixture
def no_yahoo(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "yfinance", None)           # 불러오면 ImportError


def test_us_and_taiwan_companies_come_from_filings(monkeypatch, no_yahoo):
    seen = []
    monkeypatch.setattr(longfin, "get", lambda tk: seen.append(tk) or table(*(() if tk == "MU" else ("대만 거래소 공시(FinMind)", "TWD"))))
    assert industry.quarters("MU") == (("2026-09", 200., 80., "USD", "SEC"), ("2025-08", 100., 20., "USD", "SEC"))
    assert chain_map.revenue("MU") == ("2026-09", 200., "USD", 100.0, "SEC")
    assert industry.quarters("2408.TW")[0][3:] == ("TWD", "FinMind") and chain_map.revenue("6488.TWO")[4] == "FinMind"
    assert memory_cycle.quarters("MU")[-1] == ("2026-09", "26년 9월", 200., 80., 60.) and seen.count("MU") == 3


def test_a_missing_year_ago_quarter_is_not_filled_with_another(monkeypatch, no_yahoo):
    t = table()
    t["q"].pop(0)
    monkeypatch.setattr(longfin, "get", lambda tk: t)
    assert industry.quarters("MU")[1] is None and chain_map.revenue("MU")[3] is None
    t["q"][-1]["s"] = "야후"                                      # SEC 표에 야후로 이어 붙인 칸은 그 칸의 출처로
    assert industry.quarters("MU")[0][4] == "Yahoo"
    t["q"] = [{"end": "2026-09-03", "p": "", "v": {"ni": 3.}}]
    with pytest.raises(LookupError):
        industry.quarters("MU")


def test_a_failed_company_is_asked_again_at_the_next_run():
    con, asked = memory_cycle.connect(), []

    def get(tk):
        asked.append(tk)
        raise LookupError("분기 실적 없음")
    for h, want in ((0, 6), (1, 6), (6, 12)):
        memory_cycle.pull(con, now=NOW + timedelta(hours=h), get=get)
        assert len(asked) == want, h
    con.close()


def test_the_audit_looks_where_the_pages_are(monkeypatch, tmp_path):
    from bot import chain_page as cp
    from bot import memory_cycle_page as mp
    from trade import export_flow as ef
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "export_flow.db")
    assert not audit._there("trade/export_flow.html")
    (tmp_path / "dashboard").mkdir()
    (tmp_path / "dashboard" / "export_flow.html").write_text("x")
    assert audit._there("trade/export_flow.html")
    monkeypatch.setattr(audit, "_root", lambda: tmp_path)
    assert not audit._there("memory_cycle.html")
    monkeypatch.setattr(cp, "save", lambda p, t: (tmp_path / p).write_text(t, encoding="utf-8"))
    mp.regenerate(memory_cycle.payload(NOW))
    assert audit._there("memory_cycle.html")
    memory_cycle.connect().close()
    assert audit.memory(NOW)[0] == NOW


def test_home_opens_folded():
    h = notes_page.home()
    assert '<details id="myday">' in h and "localStorage" not in h and "api/my_day" in h


def test_old_calls_filled_in_today_are_not_new(monkeypatch):
    from bot import market_favorites
    from bot.earn_results import connect as reps
    monkeypatch.setattr(market_favorites, "get_favorites", lambda: [{"ticker": "NKE", "name": "NIKE, Inc.", "name_kr": "나이키"}, {"ticker": "EMR", "name": "Emerson"}, {"ticker": "AKAM", "name": "Akamai"}])
    reps().close()
    with calls.connect() as con:
        for tk, q, fin in (("NKE", "2027Q2", "2026-11-30"), ("EMR", "2026Q4", "2026-09-30"), ("AKAM", "2026Q3", "2026-09-30")):
            con.execute("INSERT INTO call VALUES(?,?,'av',?,?,9,'')", (tk, q, fin, NOW.timestamp()))
    with reps() as con:
        con.execute("INSERT INTO rep(m, tk, d, name) VALUES('us','AKAM','2026-12-15','')")      # 늦게 발표한 회사
    d = ticker_flow.my_day(NOW, {"NKE", "EMR", "AKAM"})
    assert {(x["tk"], x["name"]) for x in d["call"]} == {("NKE", "나이키"), ("AKAM", "Akamai")} and not d["bad"]


def test_capex_comes_from_the_filing(monkeypatch, no_yahoo):
    from bot import ai_stack
    t = table()
    t["q"][1]["v"]["capex"], t["q"][2]["v"]["capex"] = 7., 9.
    monkeypatch.setattr(longfin, "get", lambda tk: t)
    assert ai_stack.capex_of("MSFT") == [["2026-05-28", 7.], ["2026-09-03", 9.]]
    t["q"] = t["q"][:1]
    with pytest.raises(LookupError):
        ai_stack.capex_of("MSFT")
