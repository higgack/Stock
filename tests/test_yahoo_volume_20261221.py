"""2026-12-21 사용자 "야후에서 받는 데이터가 계속 문제가 있는데 원인이 뭐야?" — yf_meter 실측:
이틀 102만 요청 · 429 9.1만. 관심종목 5분 갱신이 시간당 ~9,000건(종목마다 `.info`·`.calendar`·
`.earnings_dates`)이었다. 느리게 바뀌는 필드는 6시간 사본으로 — 가격은 그대로 5분."""
from __future__ import annotations

import json
import time

import bot.market_favorites as mf


class _Tk:
    def __init__(self, calls, *, info=None, fail=False):
        self.calls, self._info, self._fail = calls, info, fail

    @property
    def info(self):
        self.calls.append("info")
        if self._fail:
            raise RuntimeError("429")
        return self._info

    @property
    def calendar(self):
        self.calls.append("cal")
        return {"Earnings Date": []}

    @property
    def earnings_dates(self):
        self.calls.append("ed")
        return None


def test_slow_fields_cached_six_hours():
    calls: list = []
    tk = _Tk(calls, info={"trailingEps": 1.0})
    a = mf._slow_fields("AAA", tk, now=1000.0)
    b = mf._slow_fields("AAA", tk, now=1000.0 + 5 * 3600)
    assert a is b and calls == ["info", "cal"]                  # 5시간 뒤엔 다시 안 묻는다
    mf._slow_fields("AAA", tk, now=1000.0 + 6 * 3600 + 1)
    assert calls == ["info", "cal", "info", "cal"]              # 6시간 넘으면 다시


def test_failure_remembered_only_thirty_minutes():
    calls: list = []
    tk = _Tk(calls, fail=True)
    r = mf._slow_fields("BBB", tk, now=0.0)
    assert r["ok"] is False and r["info"] == {}
    mf._slow_fields("BBB", tk, now=20 * 60)
    assert calls.count("info") == 1                            # 429 중엔 다시 두드리지 않는다
    mf._slow_fields("BBB", tk, now=31 * 60)
    assert calls.count("info") == 2                            # 30분 뒤엔 다시 묻는다


def test_fresh_info_reused_without_asking_again():
    calls: list = []
    tk = _Tk(calls, info={"x": 1})
    mf._slow_fields("CCC", tk, now=0.0)
    r = mf._slow_fields("CCC", tk, fresh_info={"x": 2}, now=60.0)
    assert r["info"] == {"x": 2} and calls == ["info", "cal"]


def test_earnings_dates_asked_once_per_copy():
    calls: list = []
    tk = _Tk(calls, info={"x": 1})
    s = mf._slow_fields("DDD", tk, now=0.0)
    mf._slow_earn_dates("DDD", tk, s)
    mf._slow_earn_dates("DDD", tk, s)
    assert calls.count("ed") == 1


def test_refresh_uses_the_copy(monkeypatch, tmp_path):
    """배선(#20) — 갱신 두 번에 느린 필드는 한 번만 묻는다."""
    import yfinance as yf
    calls: list = []
    monkeypatch.setattr(yf, "Ticker", lambda s: _Tk(calls, info={"trailingEps": 2.0}))
    monkeypatch.setattr(mf, "_load", lambda strict=False: [{"ticker": "AAPL", "name": "Apple"}])
    monkeypatch.setattr(mf, "_naver_quote_for", lambda t: {"price": 100.0, "name": "애플"})
    monkeypatch.setattr(mf, "_snapshot_save", lambda *a, **k: None)
    monkeypatch.setattr(mf, "_save", lambda *a, **k: None)
    mf._compute_favorites_with_prices()
    mf._compute_favorites_with_prices()
    assert calls.count("info") == 1 and calls.count("cal") == 1, calls


# ── 해외 실적 스캔: 빈 결과를 기억한다(2026-12-21 yf_meter `_one@1463` 시간당 ~5,500건) ──
def _intl_env(tmp_path, monkeypatch, cal):
    import bot.market_overview as mo
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(mo, "_intl_earnings_universe",
                        lambda m: [(f"{i}.T", f"N{i}") for i in range(10)])
    import bot.finviz_client as fc
    monkeypatch.setattr(fc, "yf_paused", lambda: False)
    asked = []

    class _T:
        def __init__(self, tk):
            asked.append(tk)

        @property
        def calendar(self):
            return cal(asked[-1])
    monkeypatch.setattr(mo.yf, "Ticker", _T)
    return mo, asked


def test_empty_answered_scan_is_not_repeated_within_6h(tmp_path, monkeypatch):
    mo, asked = _intl_env(tmp_path, monkeypatch, lambda tk: {})
    assert mo.fetch_earnings_calendar_intl("JP") == []
    assert len(asked) == 10
    assert mo.fetch_earnings_calendar_intl("JP") == []
    assert len(asked) == 10                                     # 다시 묻지 않는다
    left = mo._earn_empty_cooldown("JP")
    assert 6 * 3600 - 60 < left <= 6 * 3600                     # 답은 왔다 → 6시간
    assert mo._earn_empty_cooldown("JP", now=time.time() + 6 * 3600 + 1) == 0.0
    assert mo._earn_empty_cooldown("TW") == 0.0                 # 시장마다 따로


def test_error_heavy_empty_scan_retries_after_30min(tmp_path, monkeypatch):
    def boom(tk):
        raise RuntimeError("429")
    mo, asked = _intl_env(tmp_path, monkeypatch, boom)
    assert mo.fetch_earnings_calendar_intl("JP") == []
    left = mo._earn_empty_cooldown("JP")
    assert 30 * 60 - 60 < left <= 30 * 60                       # 야후 장애 → 30분


def test_cooldown_returns_last_filled_cache(tmp_path, monkeypatch):
    mo, asked = _intl_env(tmp_path, monkeypatch, lambda tk: {})
    d = tmp_path / "finnhub"
    d.mkdir()
    (d / "earnings_JP_2026-12-20_x.json").write_text(
        json.dumps([{"symbol": "1.T", "date": "2027-01-10"}]), encoding="utf-8")
    assert mo.fetch_earnings_calendar_intl("JP")[0]["symbol"] == "1.T"   # 첫 스캔은 빔 → 이전 결과
    n = len(asked)
    assert mo.fetch_earnings_calendar_intl("JP")[0]["symbol"] == "1.T"   # 간격 안 — 묻지 않고 이전 결과
    assert len(asked) == n
