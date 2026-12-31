"""해가 바뀔 때 깨지는 것들 + 연도 접기 (사용자 2027-01-01 "쌓이는건 연도별로도 접히게 해주고 … 이제 2027년도니까")."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone

import pytest

KST = timezone(timedelta(hours=9))


# ── 연도 접기 ────────────────────────────────────────────────────────────
def test_every_dated_board_carries_the_year_fold():
    import bot.dashboard as d
    from bot.year_fold import YEAR_FOLD
    from trade.archive_template import render_archive_page
    pages = {
        "종목분석": d._render_index([])[0], "DART": d._render_dart_feed_page({})[0],
        "스크리너": d._render_screener_page([], {}),
        "Daily Byte": d._render_daily_byte_page([{"_date": "2026-12-30", "_file": "a"}]),
        "trade 아카이브": render_archive_page([{"date": "2026-12-30", "title": "t"}], title="t", subtitle="s"),
    }
    for name, html in pages.items():
        html = html[0] if isinstance(html, tuple) else html
        assert html.count(YEAR_FOLD) == 1, name
    for p in ("bot/daily_inst.py", "bot/holdings_news.py", "trade/kr_cardnews.py", "trade/dashboard.py"):
        assert "YEAR_FOLD" in open(p, encoding="utf-8").read().split("import YEAR_FOLD", 1)[1], p


def test_every_month_group_class_is_known_to_the_fold():
    """새 화면이 월 묶음을 다른 이름으로 만들면 연도로 안 묶인다 — 이름을 늘릴 때 여기서 걸린다."""
    import re
    from pathlib import Path
    from bot.year_fold import _JS
    seen = set()
    for f in [*Path("bot").glob("*.py"), *Path("trade").glob("*.py")]:
        for m in re.finditer(r"<(?:details|div) class=['\"]([a-z-]*month)[ '\"]", f.read_text("utf-8")):
            seen.add(m.group(1))
    assert {"month", "df-month", "di-month", "hn-month", "cn-month", "archive-month"} <= seen
    for c in seen:
        assert f".{c}" in _JS, c


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_fold_script_parses():
    from bot.year_fold import _JS
    r = subprocess.run(["node", "-e", f"new Function({json.dumps(_JS)})"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


# ── 알람: 월·일만 견주면 해를 넘길 때 멈춘다 ────────────────────────────
@pytest.fixture
def rem(tmp_path, monkeypatch):
    import bot.reminders as r
    monkeypatch.setattr(r, "_FILE", tmp_path / "reminders.json")
    return r


def _at(*a):
    return datetime(*a, tzinfo=KST)


def _due(r, now):
    return [x["id"] for x in r.due(now, now.date().isoformat())]


def test_reminder_survives_new_year_and_waits_for_january(rem, monkeypatch):
    monkeypatch.setattr(rem, "_now_kst", lambda: _at(2026, 12, 29, 9, 0))
    rem.set_reminder("blog", "old", "12.30.09:00", True)
    rem.set_reminder("blog", "jan", "01.05.09:00", True)
    assert _due(rem, _at(2026, 12, 30, 9, 0)) == ["old"]          # 1월 알람이 12월에 울리지 않는다
    assert _due(rem, _at(2027, 1, 1, 9, 0)) == ["old"]            # 확인 전 알람은 해가 바뀌어도 다시 온다
    assert _due(rem, _at(2027, 1, 5, 9, 0)) == ["old", "jan"]


def test_reminder_recent_past_date_fires_now_and_old_records_keep_working(rem, monkeypatch):
    monkeypatch.setattr(rem, "_now_kst", lambda: _at(2026, 6, 27, 9, 0))
    rem.set_reminder("blog", "b", "06.26.09:00", True)
    assert _due(rem, _at(2026, 6, 27, 9, 0)) == ["b"]
    # 옛 기록(from 없음) — 만든 날로 연도를 정한다
    rem._save({"blog": {"o": {"time": "12.30.09:00", "active": True, "last_sent": "2026-12-31",
                              "created": int(_at(2026, 12, 28, 9, 0).timestamp())}}})
    assert _due(rem, _at(2027, 1, 1, 9, 0)) == ["o"]
    assert rem._start_date((2, 29, 9, 0), date(2027, 1, 1)) == "2027-03-01"


# ── 거래소 달력 ──────────────────────────────────────────────────────────
def test_china_calendar_knows_2027():
    pytest.importorskip("exchange_calendars")
    from bot import market_calendar as mc, market_holiday as mh
    assert mc.last_session_on_or_before("CN_A", "2027-02-10") == "2027-02-04"      # 춘절 2/5~2/13
    assert mc.last_session_on_or_before("KR", "2027-07-19") == "2027-07-16"        # 제헌절 대체공휴일
    h = mh.holiday("XSHG", datetime(2027, 1, 1, 3, tzinfo=timezone.utc))
    assert h and h["prev"] == date(2026, 12, 31)


# ── DART: 1~4월엔 작년 사업보고서가 없다 ─────────────────────────────────
class _D(date):
    @classmethod
    def today(cls):
        return cls(2027, 1, 4)


def test_share_totals_reach_last_year_in_january(monkeypatch):
    import bot.dart_client as dc
    monkeypatch.setattr(dc, "date", _D)
    c = dc.DartClient.__new__(dc.DartClient)
    c.api_key, asked = "k", []
    monkeypatch.setattr(dc.DartClient, "stock_code_to_corp_code", lambda s, x: "C")
    monkeypatch.setattr(dc.DartClient, "_fetch_share_totals",
                        lambda s, corp, y, rc: asked.append((y, rc)) or ([{"y": y}] if (y, rc) <= ("2026", "11014")
                                                                         and rc != "11011" else None))
    monkeypatch.setattr(dc, "_pick_share_totals", lambda rows: {"issued": 1} if rows else {})
    got = dc.DartClient.get_share_totals.__wrapped__(c, "000001")
    assert got["basis"] == "2026 11014" and len(asked) <= 4
    asked.clear()
    ser = dc.DartClient.get_share_totals_series.__wrapped__(c, "000001")
    assert ser[0]["period"] == "2026.09" and len(ser) == 5 and len(asked) <= 8


def test_annual_figures_step_back_a_year_until_the_report_is_out(monkeypatch):
    import datetime as real
    import bot.dart_client as dc
    import bot.dart_quarterly as dq
    import bot.stock_snapshot as ss

    class Dart:
        def get_normalized_financials(self, tk, year=None, fs_div="CFS", reprt_code="11011", why=None):
            y = year or 2026
            if y >= 2026:
                if why is not None:
                    why.append("status=013")
                return None
            return {"year": y, "fs_div": "CFS", "financials": {"매출액": y}, "ratios": {}}

    class DT(real.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 1, 4, tzinfo=tz)
    monkeypatch.setattr(real, "datetime", DT)
    monkeypatch.setattr(dc, "get_dart", lambda: Dart())
    monkeypatch.setattr(dc, "dart_ready", lambda d: True)
    monkeypatch.setattr(dq, "get_quarterly_series", lambda *a, **k: [])
    why: list = []
    kr = ss.collect_kr_financials("005930.KS", why=why)["kr"]
    assert kr["financials"]["year"] == 2025 and why == []
    assert [r["year"] for r in kr["financials_ts"]] == [2021, 2022, 2023, 2024, 2025]
