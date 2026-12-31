"""쌓이는 화면을 연도별로 접기(사용자 2027-01-01) · 해가 바뀌어도 아는 거래일 달력."""
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from bot import market_calendar as mc
from bot import year_fold as yf

K = timezone(timedelta(hours=9))
NOW = datetime(2027, 2, 3, 12, 0, tzinfo=K)


def fold(counts, now=NOW):
    y = yf.Years(counts, now=now)
    return "".join(y.at(m) + f"<details class='month'>{m}</details>" for m in counts) + y.end()


def test_only_this_year_is_left_alone():
    assert fold({"2027-02": 3, "2027-01": 1}) == "<details class='month'>2027-02</details><details class='month'>2027-01</details>"


def test_each_year_is_wrapped_once_and_only_the_latest_is_open():
    h = fold({"2027-01": 2, "2026-12": 1200, "2026-11": 5, "2025-12": 1})
    assert re.findall(r"<details class='yr'( open)?><summary>🗂️ (\d{4})년 <span class='yr-n'>([\d,]+)건", h) == [(" open", "2027", "2"), ("", "2026", "1,205"), ("", "2025", "1")]
    assert h.count("<details") == h.count("</details>") == 7 and h.count("<style>") == h.count("<script>") == 1


def test_a_new_year_with_nothing_yet_keeps_last_year_open():
    h = fold({"2026-12": 4}, now=datetime(2027, 1, 1, 0, 5, tzinfo=K))
    assert "<details class='yr' open><summary>🗂️ 2026년" in h
    assert "class='yr'" not in fold({"2026-12": 4}, now=datetime(2026, 12, 31, 23, 0, tzinfo=K))      # 한국 시각으로 가른다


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


def test_every_piling_page_folds_by_year():
    for k, h in pages().items():
        ys = re.findall(r"<details class='yr'( open)?><summary>🗂️ (\d{4})년 <span class='yr-n'>(\d+)건", h)
        assert ys == [(" open", "2027", "2"), ("", "2026", "2")], (k, ys)
        body = re.sub(r"<(script|style)\b.*?</\1>", "", h, flags=re.S)
        assert body.count("<details") == body.count("</details>"), k


def test_the_monthly_signal_table_folds_too(monkeypatch):
    from bot import breadth_strategy as bs
    monkeypatch.setattr(bs, "load_signals", lambda m, limit=0: [{"month": m, "asof": f"{m}-28", "regime": "TREND", "state": "CASH", "breadth_pct": 50.0} for m in ("2025-12", "2026-11", "2026-12")])
    h = bs.render_page({"KR": {"market": "KR", "regime": "TREND", "state": "CASH", "targets": [], "breadth": {}, "asof": "2027-01-04"}})
    assert re.findall(r"class='yr'( open)?><summary>🗂️ (\d{4})년 <span class='yr-n'>(\d+)개월", h) == [(" open", "2026", "2"), ("", "2025", "1")]


def test_every_month_group_in_the_code_goes_through_the_year_fold():
    """새 화면이 달 묶음을 만들며 해 접기를 빠뜨리면 여기서 걸린다."""
    from pathlib import Path
    root, bad, seen = Path(__file__).resolve().parents[1], [], 0
    for f in [*root.glob("bot/*.py"), *root.glob("trade/*.py")]:
        s = f.read_text(encoding="utf-8")
        if re.search(r"<(?:details|div) class=[\\'\"]+(?:[a-z]+-)?(?:archive-)?month?(?:[ \\'\"])", s):
            seen += 1
            if "year_fold" not in s:
                bad.append(f.name)
    assert not bad and seen >= 6, (bad, seen)


# ── 거래일 달력 ──
def test_the_calendar_knows_2027_closures_the_library_misses():
    pytest.importorskip("exchange_calendars")
    assert mc.is_trading_day("CN_A", "2027-02-10") is False and mc.is_trading_day("CN_A", "2027-02-15") is True and mc.is_trading_day("CN_A", "2027-01-04") is True
    assert mc.is_trading_day("KR", "2027-07-19") is False and mc.is_trading_day("KR", "2026-07-17") is False and mc.last_session_on_or_before("KR", "2027-07-19") == "2027-07-16"
    assert mc.sessions_between("CN_A", "2026-12-30", "2027-01-05") == ["2026-12-30", "2026-12-31", "2027-01-04", "2027-01-05"]
    assert all(date.fromisoformat(d).weekday() < 5 for ds in mc.CLOSED.values() for d in ds)


def test_a_library_that_changed_shape_still_gives_its_own_calendar(monkeypatch):
    xc = pytest.importorskip("exchange_calendars")
    monkeypatch.setattr(mc, "CLOSED", {"XSHG": ("이상한 날",)})
    assert type(mc.open_calendar("XSHG")) is type(xc.get_calendar("XSHG"))


def test_the_audit_warns_before_a_calendar_runs_out():
    pytest.importorskip("exchange_calendars")
    from bot.scripts import new_boards_audit as nb
    assert nb.calendars(datetime(2027, 1, 4, tzinfo=K))[2] == []
    assert any(b.startswith("CN_A") for b in nb.calendars(datetime(2027, 12, 28, tzinfo=K))[2])


def test_searches_for_people_use_this_year():
    from bot import expert_view as ev
    assert not [q for x in ev.EXPERTS for q in (*x["yt"], *x["web"], *x["news"]) if re.search(r"20[23]\d", q)] and any("{year}" in q for x in ev.EXPERTS for q in x["yt"])
