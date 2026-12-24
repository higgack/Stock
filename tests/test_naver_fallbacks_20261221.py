"""2026-12-21 사용자 "며칠전부터 이런게 안나오는데 왜 그러는거야? … 오류알람은 안오는거지?
… 대체로 할 수 있는 백업방식 … 스크리너를 돌렸는데 2시간이 지나도 결과물이 안나와".

1. 매크로 카드 13장 — 네이버 이력이 비면 야후 일봉으로 내려가고, 둘 다 비면 ⚠️ 사유 줄.
2. 미국 지수선물 4종 — 네이버 선물이 비면 야후 일봉, 그래도 비면 ⚠️ 줄.
3. 한국 실적 예정일 — 야후 차단이면 조기 중단 + KIND IR 일정으로 대체(+ 사실을 말한다).
4. 스크리너 — google-genai 요청 상한(기본 무한) + 전체 대기 상한 + 멈춘 단계 보고.
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta

import pytest


@pytest.fixture(autouse=True)
def _no_hist_cooldown(monkeypatch):
    from bot import naver_marketindex as nm
    monkeypatch.setattr(nm, "_HIST_FAIL", {})


class _R:
    def __init__(self, status, body):
        self.status_code, self._b = status, body

    def json(self):
        return self._b


# ── 1. 네이버 이력 사유 ────────────────────────────────────────────────
def test_index_history_records_http_reason_and_clears_on_success(tmp_path, monkeypatch):
    import requests
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R(404, {}))
    monkeypatch.setattr(nm, "_maybe_discover_index_route", lambda: None)   # 배경 탐색 없이
    assert nm.fetch_naver_index_history(".INX", 30) == []
    assert nm.hist_why("idx:.INX").startswith("HTTP 404")
    rows = [{"closePrice": f"{100 + i}"} for i in range(5)]
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R(200, rows))
    nm._HIST_FAIL.clear()                 # 냉각이 지난 뒤(재시도 간격은 아래 별도 테스트)
    assert nm.fetch_naver_index_history(".INX", 30) == [104.0, 103.0, 102.0, 101.0, 100.0]
    assert nm.hist_why("idx:.INX") == ""


def test_commodity_history_empty_reason(tmp_path, monkeypatch):
    import requests
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    monkeypatch.setattr(nm, "fetch_commodities", lambda: {
        "GC": {"category": "metals", "reutersCode": "GCcv1"}, "XX": {}})
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R(200, []))
    assert nm.fetch_commodity_spark("GC") == []
    assert nm.commodity_hist_why("GC") == "빈 응답"
    assert nm.fetch_commodity_spark("XX") == []
    assert "reutersCode" in nm.commodity_hist_why("XX")


# ── 1b. 매크로 카드 폴백 ──────────────────────────────────────────────
def _macro_env(tmp_path, monkeypatch, *, daily: dict):
    import bot.macro_snapshot as ms
    import bot.naver_marketindex as nm
    monkeypatch.setattr(ms, "_CACHE_DIR", tmp_path / "snap")
    (tmp_path / "snap").mkdir()
    monkeypatch.setattr(ms, "_fetch_macro_naver_values", lambda sids: {
        s: {"value": 200.0, "change": 1.0, "_at": None} for s in ("^GSPC", "^IXIC")})
    monkeypatch.setattr(ms, "_yf_monthly_batch", lambda tk: {})
    asked: list = []

    def _daily(tk):
        asked.extend(tk)
        return {k: v for k, v in daily.items() if k in tk}
    monkeypatch.setattr(ms, "_yf_daily_1mo_batch", _daily)
    for fn in ("fetch_commodity_spark", "fetch_naver_index_history",
               "fetch_naver_crypto_history", "fetch_naver_fx_history"):
        monkeypatch.setattr(nm, fn, lambda *a, **k: [])
    monkeypatch.setattr(nm, "_HIST_WHY", {"idx:.IXIC": "HTTP 404"})
    monkeypatch.setattr(ms, "_customs_series", lambda key: {"points": [], "src": ""})
    monkeypatch.setattr(ms, "_ecos_series", lambda key: [])
    import bot.market_overview as mo
    monkeypatch.setattr(mo, "_fred_fetch_series", lambda sid, lb: None)
    return ms, asked


def test_macro_card_falls_back_to_yahoo_daily_when_naver_history_empty(tmp_path, monkeypatch):
    ms, asked = _macro_env(tmp_path, monkeypatch, daily={"^GSPC": [180.0, 190.0, 195.0]})
    out = ms.fetch_macro_snapshot()
    assert "^GSPC" in asked and "^IXIC" in asked              # 폴백 배선(#20)
    card = next(c for c in out["global"] + out["domestic"] if c["key"] in ("sp500", "spx")
                or c["label"].startswith("S&P"))
    assert card["spark"] == [180.0, 190.0, 200.0]             # 끝점 = 네이버 실시간 값
    assert card["period_change_pct"] == pytest.approx(11.11, abs=0.01)
    assert card["spark_src"].startswith("야후 일봉")
    # 둘 다 빈 카드는 사유와 함께 남는다
    labels = [m["label"] for m in out["spark_missing"]]
    assert any("NASDAQ" in lb or "나스닥" in lb for lb in labels), labels
    assert "HTTP 404" in out["spark_missing_note"]
    assert "^GSPC" not in str(out["spark_missing"])

    import bot.dashboard as db
    html = db._render_macro_snapshot(out)
    assert "⚠️ 1개월 차트·비교를 못 그린 카드" in html
    assert "차트 야후 일봉(네이버 이력 못 받음)" in html


def test_spark_missing_note_groups_reasons():
    import bot.macro_snapshot as ms
    assert ms.spark_missing_note([]) == ""
    n = ms.spark_missing_note([{"label": "A", "why": "HTTP 404"}, {"label": "B", "why": "HTTP 404"}])
    assert n == ("1개월 차트·비교를 못 그린 카드 2장: A, B — 네이버 이력 HTTP 404, "
                 "야후 일봉도 비어 있음")
    n2 = ms.spark_missing_note([{"label": "A", "why": "x"}, {"label": "B", "why": "y"}])
    assert "x(1장) · y(1장)" in n2


# ── 2. 지수선물 ────────────────────────────────────────────────────────
def test_futures_fall_back_to_yahoo_and_card_says_so(tmp_path, monkeypatch):
    import bot.market_overview as mo
    import bot.naver_marketindex as nm
    import bot.finviz_client as fv
    monkeypatch.setattr(mo, "_all_yf_tickers", lambda: [])
    monkeypatch.setattr(mo, "ALL_CARDS", [("선물", mo.CARD_FUTURES)])
    monkeypatch.setattr(nm, "fetch_world_futures", lambda codes: {})
    monkeypatch.setattr(nm, "fetch_commodities", lambda: {})
    monkeypatch.setattr(fv, "yf_paused", lambda: False)
    seen: list = []

    def _yq(syms):
        seen.extend(syms)
        return {"nve:ES=F": {"close": 6000.0, "prev_close": 5990.0, "change": 10.0, "pct": 0.17}}
    monkeypatch.setattr(mo, "_yf_etf_quotes", _yq)
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    res = mo._fetch_yf_batch()
    assert sorted(seen) == ["ES=F", "NQ=F", "RTY=F", "YM=F"]
    assert res["nvf:EScv1"]["close"] == 6000.0 and res["nvf:EScv1"]["src"]
    import bot.dashboard as db
    html = db._render_market_card("선물", mo.CARD_FUTURES, res)
    assert "(야후 일봉)" in html
    assert "⚠️ 값을 못 받은 행" in html and "다우" in html
    ok = db._render_market_card("선물", mo.CARD_FUTURES[:1], res)
    assert "못 받은 행" not in ok                             # 다 받은 카드는 조용하다(#25)


# ── 3. 한국 실적 예정일 ────────────────────────────────────────────────
def test_kr_earnings_aborts_on_yahoo_block_and_uses_kind(tmp_path, monkeypatch):
    import bot.market_overview as mo
    import bot.finviz_client as fv
    import bot.earnings_calendar as ec
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fv, "yf_paused", lambda: False)
    uni = [(f"{i:06d}.KS", f"N{i}") for i in range(200)]
    monkeypatch.setattr(mo, "_kr_earnings_universe", lambda: uni)
    calls = []

    class _T:
        def __init__(self, tk):
            calls.append(tk)

        @property
        def calendar(self):
            raise RuntimeError("429")
    monkeypatch.setattr(mo.yf, "Ticker", _T)
    soon = (date.today() + timedelta(days=5)).isoformat()
    monkeypatch.setattr(ec, "kr_month", lambda y, m, **k: [
        {"symbol": "005930.KS", "name": "삼성전자", "date": soon},
        {"symbol": "005930.KS", "name": "삼성전자", "date": soon},        # 중복은 한 번
        {"symbol": "000660.KS", "name": "SK하이닉스", "date": "2000-01-01"}])
    rows = mo.fetch_earnings_calendar_kr(90)
    assert len(calls) == mo._KR_EARN_PROBE                   # 첫 묶음에서 멈춘다
    assert [r["symbol"] for r in rows] == ["005930.KS"] and rows[0]["src"] == "kind"
    note = mo.earnings_src_note("kr")
    assert "KIND IR 일정 1건으로 대체" in note and "중단 152종목" in note


def test_kr_earnings_scan_not_blocked_by_partial_failures():
    import bot.market_overview as mo
    assert mo._earn_scan_blocked({"error": 48}, 48) is True
    assert mo._earn_scan_blocked({"error": 30}, 48) is False
    assert mo._earn_scan_blocked({"error": 10}, 10) is False   # 묶음 전엔 판정 안 함


# ── 4. 스크리너 ────────────────────────────────────────────────────────
def test_genai_client_has_request_timeout(monkeypatch):
    pytest.importorskip("google.genai")
    import bot.genai_factory as gf
    monkeypatch.setenv("GOOGLE_API_KEY", "k" * 10)
    monkeypatch.setattr(gf, "use_vertex", lambda: False)
    c = gf.make_client("k" * 10)
    assert c._api_client._http_options.timeout == gf.GENAI_HTTP_TIMEOUT_MS
    assert 60_000 <= gf.GENAI_HTTP_TIMEOUT_MS <= 15 * 60_000


def test_screener_progress_text():
    import bot.screener as sc
    sc._stage("Phase 4·5 Pro 종합")
    assert sc.progress_text(now=sc.PROGRESS["at"] + 125).startswith("Phase 4·5 Pro 종합(2분째)")


def test_screener_deadline_reports_stage(monkeypatch):
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
    import bot.telegram_bot as tb
    import bot.screener as sc
    import time as _time

    def _hang(theme, **k):
        sc._stage("Phase 1·2 Pro 후보 발굴")
        _time.sleep(1.0)
        return None
    monkeypatch.setattr(sc, "run_screener_with_theme", _hang)
    monkeypatch.setattr(tb, "SCREENER_DEADLINE_SEC", 0.2)

    async def _noop():
        return None
    monkeypatch.setattr(tb, "_busy_acquire", _noop)
    monkeypatch.setattr(tb, "_busy_release", _noop)

    class _K:
        def start(self):
            return self

        def stop(self):
            pass
    monkeypatch.setattr(tb, "_BusyKeepalive", _K)
    sent: list = []

    async def _send(t):
        sent.append(t)
    asyncio.run(tb._run_screener_and_send(_send, theme={"domain": "x"}))
    assert sent and "끝나지 않아" in sent[0] and "Phase 1·2 Pro 후보 발굴" in sent[0]


def test_market_page_says_kr_rows_came_from_kind(tmp_path, monkeypatch):
    """KIND 로 받친 행은 표 위에 그 사실을 말한다 — 헬퍼만 재면 배선을 못 본다(#20)."""
    import bot.market_overview as mo
    import bot.dashboard as d
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    (tmp_path / "finnhub").mkdir()
    rows = [{"symbol": "005930.KS", "date": "2026-12-26", "name": "삼성전자", "src": "kind"}]
    assert "KIND IR" not in d._render_market_page({"earnings": rows})    # 기록 없으면 침묵
    mo._write_earn_note("kr", 450, {"error": 48, "skipped": 402, "kind": 1}, 90)
    html = d._render_market_page({"earnings": rows})
    assert "⚠️ yfinance 조회 실패 48종목·중단 402종목 — KIND IR 일정 1건으로 대체" in html


def test_screener_deadline_does_not_report_previous_runs_stage(monkeypatch):
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
    import bot.telegram_bot as tb
    import bot.screener as sc
    import time as _time
    sc._stage("옛 실행의 Phase 4·5")
    monkeypatch.setattr(sc, "run_screener_with_theme", lambda theme, **k: _time.sleep(1.0))
    monkeypatch.setattr(tb, "SCREENER_DEADLINE_SEC", 0.2)

    async def _noop():
        return None
    monkeypatch.setattr(tb, "_busy_acquire", _noop)
    monkeypatch.setattr(tb, "_busy_release", _noop)

    class _K:
        def start(self):
            return self

        def stop(self):
            pass
    monkeypatch.setattr(tb, "_BusyKeepalive", _K)
    sent: list = []

    async def _send(t):
        sent.append(t)
    asyncio.run(tb._run_screener_and_send(_send, theme={"domain": "x"}))
    assert sent and "옛 실행" not in sent[0] and "단계 미기록" in sent[0]


# ── 5. 지수 이력 새 주소 탐색(사용자 "새 주소 탐색 추가") ─────────────────────
def test_index_route_discovery_verifies_by_real_call(tmp_path, monkeypatch):
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    import bot.naver_spa_discover as sd
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(sd, "discover", lambda page, **k: (
        ["/api/news/${n}/chart", "/api/stockSecurity/worldstock/index/${e}/chart",
         "/api/other/thing"], ""))
    good = {"priceInfos": [{"localDate": f"2026-12-{d:02d}", "closePrice": f"{6000 + d}"}
                           for d in range(1, 16)]}
    asked: list = []

    def _gj(url, params):
        asked.append(url)
        if url == "https://stock.naver.com/api/stockSecurity/worldstock/index/.INX/chart":
            return good, ""
        return None, "HTTP 404"
    monkeypatch.setattr(nm, "_get_json", _gj)
    memo = nm.discover_index_route(".INX")
    assert memo["tmpl"] == "https://stock.naver.com/api/stockSecurity/worldstock/index/{rc}/chart"
    assert all("news" not in u and "other/thing" not in u for u in asked)   # 지수 아닌 경로는 안 묻는다
    # 메모가 생기면 이력 조회가 그 주소를 1순위로 쓴다(옛 404 주소는 안 친다)
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    ser = nm.fetch_naver_index_history(".INX", 30)
    assert ser[0] == 6001.0 and ser[-1] == 6015.0 and len(ser) == 15
    assert nm.hist_why("idx:.INX") == ""


def test_index_route_failure_memo_says_why_and_cools_down(tmp_path, monkeypatch):
    import time
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    import bot.naver_spa_discover as sd
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(sd, "discover", lambda page, **k: ([], "청크 0개"))
    memo = nm.discover_index_route(".INX")
    assert memo["tmpl"] == "" and "청크 0개" in memo["why"]
    started = []
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    import threading

    class _T:
        def __init__(self, **k):
            started.append(k)

        def start(self):
            pass
    monkeypatch.setattr(threading, "Thread", _T)
    nm._maybe_discover_index_route()
    assert started == []                                        # 6시간 냉각 안 — 다시 안 판다
    import json
    p = tmp_path / nm._IDX_ROUTE_MEMO
    d = json.loads(p.read_text()); d["at"] = time.time() - 7 * 3600
    p.write_text(json.dumps(d))
    nm._maybe_discover_index_route()
    assert len(started) == 1


def test_legacy_404_kicks_discovery_and_says_so(tmp_path, monkeypatch):
    import requests
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R(404, {}))
    kicked = []
    monkeypatch.setattr(nm, "_maybe_discover_index_route", lambda: kicked.append(1))
    assert nm.fetch_naver_index_history(".VIX", 30) == []
    assert kicked == [1] and nm.hist_why("idx:.VIX").startswith("HTTP 404 · 새 주소 탐색 중")


def test_dead_memo_route_does_not_rediscover_every_call(tmp_path, monkeypatch):
    """찾아 둔 주소가 나중에 죽어도 탐색은 6시간에 한 번 — 조회마다 다시 파지 않는다."""
    import json
    import threading
    import time
    import bot.finviz_client as fv
    import bot.naver_marketindex as nm
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fv, "naver_paused", lambda: False)
    (tmp_path / nm._IDX_ROUTE_MEMO).write_text(json.dumps(
        {"tmpl": "https://x/{rc}", "at": time.time()}))
    started = []

    class _T:
        def __init__(self, **k):
            started.append(k)

        def start(self):
            pass
    monkeypatch.setattr(threading, "Thread", _T)
    nm._maybe_discover_index_route()
    assert started == []


def test_macro_card_falls_back_to_fred_when_naver_and_yahoo_empty(tmp_path, monkeypatch):
    """사용자 2026-12-21 'FRED 예비 원천으로' — 네이버 이력(404)·야후 일봉이 다 비면
    FRED 일별(SP500·NASDAQCOM·VIXCLS)로 1개월 차트를 그리고 그 사실을 라벨이 말한다."""
    ms, _asked = _macro_env(tmp_path, monkeypatch, daily={})
    import bot.fred_client as fc
    called = []

    def _hist(sid, *a, **k):
        called.append((sid, a, k))
        return [("2026-12-17", 150.0), ("2026-12-18", 160.0), ("2026-12-19", 180.0)] \
            if sid == "NASDAQCOM" else []
    monkeypatch.setattr(fc, "fetch_history", _hist)
    out = ms.fetch_macro_snapshot()
    card = next(c for c in out["global"] + out["domestic"]
                if "NASDAQ" in c["label"] or "나스닥" in c["label"])
    assert card["spark"] == [150.0, 160.0, 180.0, 200.0]       # FRED + 끝점 = 현재값
    assert "FRED NASDAQCOM 일별 ~2026-12-19" in card["spark_src"]
    assert ("NASDAQCOM", (), {}) in called                    # 기본 시작일 — 보드 캐시를 자르지 않는다
    # S&P500·VIX 는 FRED 도 비어 사유와 함께 남는다 — 그 사실을 말한다
    assert "S&P 500" in [m["label"] for m in out["spark_missing"]]
    assert "FRED 예비가 있는 2장은 FRED 도 비어 있음" in out["spark_missing_note"]


def test_spark_missing_note_says_fred_too():
    import bot.macro_snapshot as ms
    n = ms.spark_missing_note([{"label": "A", "why": "HTTP 404", "fred": True},
                               {"label": "SOX", "why": "HTTP 404", "fred": False}])
    assert "야후 일봉도 비어 있음(FRED 예비가 있는 1장은 FRED 도 비어 있음)" in n
    assert ms._fred_daily_fallback("^SOX") == []               # FRED 에 없는 지수는 묻지 않는다


def _hist_env(tmp_path, monkeypatch, reply):
    """이력 조회를 태우고 요청 수를 센다 — `reply()` 가 매 요청의 답."""
    import requests
    from bot import finviz_client as fc, naver_marketindex as nm
    monkeypatch.setattr(fc, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(fc, "naver_paused", lambda: False)
    monkeypatch.setattr(nm, "_maybe_discover_index_route", lambda: None)
    monkeypatch.setattr(nm, "_HIST_WHY", {})
    clock, calls = [1_800_000_000.0], []
    monkeypatch.setattr(nm, "time", type("T", (), {"time": staticmethod(lambda: clock[0])}))

    def _get(url, **k):
        calls.append(url)
        r = reply()
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(requests, "get", _get)
    return nm, clock, calls


@pytest.mark.parametrize("what", ["com", "idx"])
def test_refused_history_is_asked_once_an_hour(tmp_path, monkeypatch, what):
    ans = [_R(401 if what == "com" else 404, {})]
    nm, clock, calls = _hist_env(tmp_path, monkeypatch, lambda: ans[0])
    ask = ((lambda: nm.fetch_naver_commodity_history("metals", "GCcv1", 30)) if what == "com"
           else (lambda: nm.fetch_naver_index_history(".INX", 30)))
    tag = "com:GCcv1" if what == "com" else "idx:.INX"
    for _ in range(5):
        assert ask() == []
        clock[0] += 30
    assert len(calls) == 1
    assert "HTTP 40" in nm.hist_why(tag)          # 안 묻는 동안에도 화면은 사유를 말한다
    ans[0] = _R(200, [{"closePrice": "2"}, {"closePrice": "1"}])
    clock[0] += 3300
    assert ask() == []                            # 3450초 — 아직 1시간 전
    clock[0] += 200
    assert ask() == [1.0, 2.0]                    # 풀리면 저절로 네이버로 돌아온다
    assert nm.hist_why(tag) == "" and nm._HIST_FAIL == {}


def test_transient_history_failure_retries_after_ten_minutes(tmp_path, monkeypatch):
    import requests
    nm, clock, calls = _hist_env(tmp_path, monkeypatch, lambda: _R(404, {}))
    monkeypatch.setattr(nm, "_fetch_idx_via_memo", lambda rc, n: ([], "요청 실패 ReadTimeout"))
    nm.fetch_naver_index_history(".INX", 30)      # 옛 주소 404 + 새 주소 타임아웃
    assert nm._HIST_FAIL["idx:.INX"][1] == 600
    for i, bad in enumerate((requests.Timeout("t"), _R(503, {}))):
        nm, clock, calls = _hist_env(tmp_path, monkeypatch, lambda: bad)
        rc = f"SI{i}"
        nm.fetch_naver_commodity_history("metals", rc, 30)
        clock[0] += 590
        nm.fetch_naver_commodity_history("metals", rc, 30)
        assert len(calls) == 1
        clock[0] += 20
        nm.fetch_naver_commodity_history("metals", rc, 30)
        assert len(calls) == 2


def test_cooling_history_still_serves_the_day_old_copy(tmp_path, monkeypatch):
    import json
    import os
    nm, clock, calls = _hist_env(tmp_path, monkeypatch, lambda: _R(401, {}))
    for ck in ("naver_comhist_metals_GCcv1_30.json", "naver_idxhist_.INX_30.json"):
        f = tmp_path / ck
        f.write_text(json.dumps([1.0, 2.0]))
        old = f.stat().st_mtime - 7200
        os.utime(f, (old, old))
    for _ in range(2):
        assert nm.fetch_naver_commodity_history("metals", "GCcv1", 30) == [1.0, 2.0]
        assert nm.fetch_naver_index_history(".INX", 30) == [1.0, 2.0]
    assert len(calls) == 2


def test_found_index_route_is_used_without_waiting_for_the_cooldown(tmp_path, monkeypatch):
    nm, clock, calls = _hist_env(tmp_path, monkeypatch, lambda: _R(404, {}))
    nm.fetch_naver_index_history(".INX", 30)
    monkeypatch.setattr(nm, "_idx_route_memo", lambda: {"tmpl": "https://x/{rc}", "at": clock[0] + 5})
    monkeypatch.setattr(nm, "_get_json", lambda u, p: ([{"closePrice": 2}, {"closePrice": 1}], ""))
    clock[0] += 30
    assert nm.fetch_naver_index_history(".INX", 30) == [1.0, 2.0]
