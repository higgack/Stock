"""쌓이는 화면을 연도별로 접기(사용자 2027-01-01) · 해가 바뀌어도 아는 거래일 달력."""
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from bot import market_calendar as mc

K = timezone(timedelta(hours=9))
NOW = datetime(2027, 2, 3, 12, 0, tzinfo=K)


D2 = ("2027-02-02", "2027-01-05", "2026-12-28", "2026-11-03")


def pages():
    """달 묶음을 쓰는 화면을 실제로 그린다 — 이름: (html, 달 묶음의 클래스)."""
    from bot import dashboard as d, supply_chain_tracker as sc
    from trade import archive_template as at
    run = lambda x, i: {"_date": x, "date": x, "ts": f"{x}T09:0{i}:00+09:00", "_filename": f"{i}.json", "body": "본문", "text": "본문", "title": "제목", "kind": "daily", "blog": "b", "blog_id": "b", "domain": "x", "_kind": "realestate", "ymd": x[:7].replace("-", "")}      # noqa: E731
    runs = [run(x, i) for i, x in enumerate(D2)]
    out = {"daily_byte": d._render_daily_byte_page(runs), "realestate": d._render_realestate_page(runs), "reddit": d._render_reddit_insider_page(runs)[0], "blog": d._render_blog_page(runs)[0], "daju": d._render_daju_section(runs),
           "screener": d._render_screener_page(runs, {}, None)}
    recs = [{"trade_date": x, "date": x, "ticker": "AAPL", "rating": "HOLD", "ts": f"{x}T09:00:00", "summary": "s", "full_report": "r"} for x in D2]
    out["index"] = d._render_index(recs)[0]
    out["dart"] = d._render_dart_feed_page({x: [{"rcept_no": x.replace("-", "") + "000001", "corp_name": "회사", "report_nm": "보고서", "stock_code": "005930", "detail": []}] for x in D2})
    out["dart"] = out["dart"][0] if isinstance(out["dart"], tuple) else out["dart"]
    out["trade"] = at.render_archive_page(runs, title="t", subtitle="s")
    ev = [{"date": x, "bucket": sc.BUCKETS[0]["key"], "type": sc.TYPES[0], "title": f"소식{x}", "source": "s", "summary": "요약"} for x in D2]
    out["supply"] = sc.render_page({"events": ev, "cliffs": [], "watching": ""}, date(2027, 2, 3))
    return out


def test_every_piling_page_carries_the_fold_script():
    for k, h in pages().items():
        if k != "daju":                                          # 부동산 화면 안의 한 칸 — 그 화면이 싣는다
            assert "window.__yrFold=scan" in h, k


def test_the_monthly_signal_table_folds_too(monkeypatch):
    from bot import breadth_strategy as bs
    monkeypatch.setattr(bs, "load_signals", lambda m, limit=0: [{"month": m, "asof": f"{m}-28", "regime": "TREND", "state": "CASH", "breadth_pct": 50.0} for m in ("2025-12", "2026-11", "2026-12")])
    h = bs.render_page({"KR": {"market": "KR", "regime": "TREND", "state": "CASH", "targets": [], "breadth": {}, "asof": "2027-01-04"}})
    assert re.findall(r"class='yr-fold'( open)?><summary><span>🗂 (\d{4})년</span><span class='yr-n'>(\d+)개월", h) == [(" open", "2026", "2"), ("", "2025", "1")]


# ── 거래일 달력 ──
def test_the_calendar_knows_2027_closures_the_library_misses():
    pytest.importorskip("exchange_calendars")
    assert mc.is_trading_day("CN_A", "2027-02-10") is False and mc.is_trading_day("CN_A", "2027-02-15") is True and mc.is_trading_day("CN_A", "2027-01-04") is True
    assert mc.is_trading_day("KR", "2027-07-19") is False and mc.is_trading_day("KR", "2026-07-17") is False and mc.last_session_on_or_before("KR", "2027-07-19") == "2027-07-16"
    assert mc.sessions_between("CN_A", "2026-12-30", "2027-01-05") == ["2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"]


def test_the_audit_warns_before_a_calendar_runs_out():
    pytest.importorskip("exchange_calendars")
    from bot.scripts import new_boards_audit as nb
    assert nb.calendars(datetime(2027, 1, 4, tzinfo=K))[2] == []
    assert any(b.startswith("CN_A") for b in nb.calendars(datetime(2027, 12, 28, tzinfo=K))[2])


def test_searches_for_people_use_this_year():
    from bot import expert_view as ev
    assert not [q for x in ev.EXPERTS for q in (*x["yt"], *x["web"], *x["news"]) if re.search(r"20[23]\d", q)] and any("{year}" in q for x in ev.EXPERTS for q in x["yt"])


def test_the_screener_and_the_quarterly_check_start_folded():
    """사용자 2027-01-01 "이렇게 접혀있게" — 스크리너는 접힌 채 시작하고, 분기 GICS 점검도 연도로 묶는다."""
    from bot import dashboard as d
    h = d._render_screener_page([], {}, [])
    assert 'data-yr-fold="closed"' in h
    runs = [{"ts": t, "cost_krw": 1, "report": {"window_start": "a", "window_end": "b"}} for t in ("2027-03-05T09:00", "2026-12-05T09:00", "2026-09-05T09:00")]
    h = d._render_gics_candidates_page(runs)
    assert [h.count(x) for x in ('<details class="yr-fold">', "🗂 2026년", "🗂 2027년", ">2회<", ">1회<")] == [2, 1, 1, 1, 1] and h.count("<details") == h.count("</details>")
    assert h.index("2027-03-05") < h.index("🗂 2026년") < h.index("2026-12-05") and ".yr-fold>summary" in h and "연도" not in d._render_gics_candidates_page([])
