"""2026-11-23 일일 감사 ❌ 7건 — 감사 쪽 오보와 `/earnings` 느림.

- FCF ① 4건(BDX·0162D0.KQ·2914.T·3443.TW): `.info` 빈 응답으로 스냅샷이 None.
  한 번 더 묻고, 그래도 비면 판정 불가(❓) · 다수가 비는 날만 원천 차단 ❌ (#21·#260).
- FCF ② 0162D0.KQ: yfinance 표가 없어 생긴 같은 결측을 '기간 키' ❌ 로 또 셈(#289).
- PER 밴드 KLAC: 화면에 남은 급변을 "그 이전 구간은 뺐습니다" 라고 적음(#169·#55).
- `/earnings`: 한국 화면이 미국 Finnhub 한 달치를 동기로 받았다 버림 + 단계 계측(#69).
감사·화면 함수를 통째로 태운다(#20).
"""


def _fa_run(monkeypatch, snaps, tk="AAPL"):
    import bot.scripts.fcf_audit as fa
    import bot.stock_snapshot as ss
    seq, sleeps = list(snaps), []
    monkeypatch.setattr(ss, "collect_stock_snapshot", lambda *a, **k: seq.pop(0))
    monkeypatch.setattr(fa._time, "sleep", lambda s: sleeps.append(s))
    return fa, fa.audit_one(tk, None, years=1), sleeps


def test_empty_snapshot_retries_once_then_unknown(monkeypatch):
    fa, r, sleeps = _fa_run(monkeypatch, [None, None])
    assert sleeps == [fa._SNAP_RETRY_SEC]
    assert r["snap_empty"] is True
    assert "①재계산(yf)" in r["unknown_axes"] and "①재계산(yf)" not in r["bad_axes"]
    line = next(l for l in r["lines"] if "① 재계산" in l)
    assert "❓" in line and "빈 응답" in line, line


def test_retry_that_answers_is_used(monkeypatch):
    _fa, r, sleeps = _fa_run(monkeypatch, [None, {"current_price": 5.0}])
    assert len(sleeps) == 1 and r["snap_empty"] is False
    line = next(l for l in r["lines"] if "① 재계산" in l)
    assert "재무제표를 아직 주지 않음" in line, line


def test_answered_snapshot_is_not_retried(monkeypatch):
    _fa, r, sleeps = _fa_run(monkeypatch, [{"current_price": 5.0}])
    assert sleeps == [] and r["snap_empty"] is False


def test_dict_without_price_or_tables_stays_bad_and_names_keys(monkeypatch):
    _fa, r, _s = _fa_run(monkeypatch, [{"name": "X"}])
    assert "①재계산(yf)" in r["bad_axes"], r["lines"]
    line = next(l for l in r["lines"] if "① 재계산" in l)
    assert "받은 칸: name" in line, line


def test_block_line_only_when_most_tickers_empty():
    from bot.scripts.fcf_audit import snapshot_block_line as f
    assert f(["A"], 1) == ""                       # 한 종목은 판정 불가로 충분
    assert f(["A", "B"], 4) == ""                  # 절반은 아직 아니다
    line = f(["A", "B", "C"], 4)
    assert line.startswith("[yfinance] ❌") and "3/4종목" in line and "A, B, C" in line


def test_main_counts_block_line(monkeypatch, capsys):
    import bot.scripts.fcf_audit as fa
    monkeypatch.setattr(fa, "audit_one", lambda tk, d, years=3: {
        "lines": [f"── {tk}"], "bad": 0, "unknown": 1, "bad_axes": [],
        "unknown_axes": ["①재계산(yf)"], "snap_empty": True})
    monkeypatch.setattr(fa, "yf_info_probe", lambda tk: "직접 확인 스텁")
    monkeypatch.setattr(fa.sys, "argv", ["fcf_audit", "AAA", "BBB", "CCC"])
    rc = fa.main()
    out = capsys.readouterr().out
    assert "[yfinance] ❌ 스냅샷 빈 응답 3/3종목" in out and rc == 2


def test_cross_source_without_yf_quarters_is_unknown(monkeypatch):
    import bot.dart_client as dc
    import bot.dart_quarterly as dq
    monkeypatch.setattr(dc, "dart_ready", lambda d: True)
    monkeypatch.setattr(dq, "get_quarterly_series", lambda *a, **k: [
        {"label": "26.3Q", "year": 2026, "quarter": 3, "financials": {"FCF": 1e9}}])

    class _D:
        def get_normalized_financials(self, *a, **k):
            return {}
    import bot.scripts.fcf_audit as fa
    import bot.stock_snapshot as ss
    monkeypatch.setattr(ss, "collect_stock_snapshot",
                        lambda *a, **k: {"current_price": 9.0})
    r = fa.audit_one("0162D0.KQ", _D(), years=1)
    assert "②교차출처(분기)" in r["unknown_axes"], r["lines"]
    assert "②교차출처(분기)" not in r["bad_axes"], r["lines"]
    assert any("대조 상대 없음" in l and "DART 분기 1개" in l for l in r["lines"])


def test_klac_line_reports_what_screen_kept():
    from bot.scripts.per_band_audit import screen_eps_jump
    rows = [{"period": "2022-06-30", "eps": 20.0}, {"period": "2023-06-30", "eps": 25.41},
            {"period": "2024-06-30", "eps": 2.13}, {"period": "2025-06-30", "eps": 2.4}]
    why = screen_eps_jump(rows, "EPS", "edgar-a")
    assert "25.41 → 2024-06-30 2.13(11.9배)" in why and "edgar-a" in why, why
    assert "뺐습니다" not in why                      # 화면은 아무것도 안 뺐다
    assert screen_eps_jump(rows[:2], "EPS") is None


def test_kr_earnings_page_does_not_fetch_us(monkeypatch):
    import bot.earnings_calendar as ec
    called = []
    monkeypatch.setattr(ec, "us_month", lambda *a: called.append(a) or ([], ""))
    monkeypatch.setattr(ec, "kr_month", lambda y, m, **kw: [
        {"symbol": "005930.KS", "name": "삼성", "date": f"{y:04d}-{m:02d}-10",
         "hour": "", "market": "kr", "url": "#", "ir_type": "IR"}])
    html = ec.render_page(2026, 11, "kr")
    assert called == [], "한국 화면이 미국 원천을 불렀다"
    assert "<!-- render-timing " in html and "events:kr=" in html and "total=" in html
    # 형제: 두 시장을 같이 원하는 호출부는 여전히 둘 다 받는다
    ec.fetch_month(2026, 11)
    assert called == [(2026, 11)]


def test_timing_comment_cannot_break_html_comment():
    from bot.earnings_calendar import render_timing_comment as f
    c = f([("a--b", 1.25), ("c", 0.5)])
    assert c.count("--") == 2 and "a__b=1.2s" in c and "total=1.8s" in c, c


def test_slow_warning_carries_timing():
    from bot.scripts.page_health_audit import live_pages
    calls = []

    def get(url, auth, timeout=25):
        calls.append(timeout)
        if len(calls) == 1:
            return None, "ReadTimeout"
        return 200, "<html><!-- render-timing names=0.1s events:kr=0.2s total=0.3s --></html>"
    pages, probs, why = live_pages(["earnings"], get=get, base_auth=("http://x/", None))
    assert why == "" and len(pages) == 1
    t = probs[0][1]["text"]
    assert "25초 안에 안 열림" in t and "events:kr=0.2s" in t and "첫 요청" in t, t


def test_klac_wiring_through_audit_rows():
    from bot.scripts.per_band_audit import audit_rows
    rows = [{"period": p, "eps": e, "price": e * 20, "per": 20.0}
            for p, e in (("2022-06-30", 20.0), ("2023-06-30", 25.41),
                         ("2024-06-30", 2.13), ("2025-06-30", 2.4))]
    ax = {a: (m, d) for m, a, d in audit_rows({"rows": rows, "basis": "edgar-a"})}
    m, d = ax["분할"]
    assert m == "❌" and "그대로 실렸다" in d and "edgar-a" in d, d


def test_lookup_detail_failure_says_reason(monkeypatch):
    """기본 정보 실패 문구가 사유와 '서버가 물은 결과' 를 말한다(2026-11-23 499790.KS)."""
    import bot.stock_snapshot as ss
    import bot.dashboard as d

    def _fail(t, **k):
        ss._LAST_FAIL[t] = "야후 종목 정보(.info)가 비어 왔습니다 — 시험"
        return None

    monkeypatch.setattr(ss, "collect_stock_snapshot", _fail)
    monkeypatch.setattr(d, "_load_stored_stock_info", lambda t: None)
    h = d.render_lookup_detail("0162D0.KQ")
    assert "사유: 야후 종목 정보(.info)가 비어 왔습니다" in h
    assert "인터넷과 무관" in h
    monkeypatch.setattr(ss, "collect_stock_snapshot", lambda t, **k: None)
    ss._LAST_FAIL.pop("ZZZ.KS", None)
    assert "사유:" not in d.render_lookup_detail("ZZZ.KS")


class _EmptyYfTicker:
    """야후가 .info 를 빈 dict 로 주는 종목(신규 상장 0162D0.KQ 류)."""
    def __init__(self, t):
        self.ticker = t
        self.info = {}

    def __getattr__(self, name):          # 나머지 속성은 전부 실패 — 수집기가 견뎌야 한다
        raise RuntimeError(f"yfinance {name} unavailable")

    def history(self, *a, **k):
        import pandas as pd
        return pd.DataFrame()


def _stub_empty_yahoo(monkeypatch, quote):
    import yfinance
    import bot.stock_snapshot as ss
    import bot.naver_quote as nq
    import bot.naver_finance_client as nf
    monkeypatch.setattr(yfinance, "Ticker", _EmptyYfTicker)
    monkeypatch.setattr(nq, "fetch_kr_quote", lambda t: quote)
    monkeypatch.setattr(nf, "get_naver_valuation", lambda t: {"shares": 12_345_678})
    ss._LAST_FAIL.clear()
    ss._SNAP_CACHE.clear()
    return ss


def test_kr_empty_yahoo_info_falls_back_to_naver(monkeypatch):
    """야후 .info 가 비어도 국내 종목은 네이버로 헤더를 채운다(사용자 2026-11-23)."""
    ss = _stub_empty_yahoo(monkeypatch, {"price": 20000.0, "mcap": 2.5e11,
                                         "name": "동원파츠", "pct": 1.0})
    snap = ss.collect_stock_snapshot("0162D0.KQ", use_cache=False)
    assert snap is not None
    assert snap["long_name"] == "동원파츠"
    assert snap["current_price"] == 20000.0
    # 시총은 등록 주식수 × 화면 현재가로 다시 맞춰진다(#205 — 기존 규칙)
    assert snap["market_cap"] == 20000.0 * 12_345_678
    assert snap["currency"] == "KRW"
    assert snap["quote_type"] == ""           # 주식/ETF 를 추측하지 않는다
    assert "네이버" in snap["info_source_note"]
    assert snap.get("shares_source", "").startswith("네이버"), snap.get("shares_source")


def test_naver_fallback_note_reaches_header(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, {"price": 20000.0, "mcap": 2.5e11,
                                         "name": "동원파츠"})
    import bot.dashboard as d
    snap = ss.collect_stock_snapshot("0162D0.KQ", use_cache=False)
    parts = d._render_stock_info_html({"ticker": "0162D0.KQ", "stock_info": snap})
    assert "네이버 시세로 채웠습니다" in parts["header"]


def test_naver_fallback_failure_keeps_reason(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    assert ss.collect_stock_snapshot("0162D0.KQ", use_cache=False) is None
    assert "네이버 시세도 받지 못했습니다" in ss.last_failure("0162D0.KQ")


def test_non_kr_empty_info_does_not_ask_naver(monkeypatch):
    """2026-12-21 다시 씀(#222): 옛 계약은 '해외는 네이버에 묻지 않는다' 였다. 사용자 "야후는
    다른 방법이 없을까?" 로 해외도 실시간 원천(네이버 해외)에 묻는다 — 남는 보장은 둘:
    해외 종목에 **국내** 시세를 묻지 않는다 · 해외 원천도 못 받으면 사유가 그 원천을 댄다."""
    calls = []
    ss = _stub_empty_yahoo(monkeypatch, {"price": 1.0})
    import bot.naver_quote as nq
    import bot.world_quote as wq
    monkeypatch.setattr(nq, "fetch_kr_quote", lambda t: calls.append(t) or {"price": 1.0})
    monkeypatch.setattr(wq, "fetch_world_quote", lambda t: None)
    assert ss.collect_stock_snapshot("BDX", use_cache=False) is None
    assert calls == []
    assert "네이버 해외 시세도 받지 못했습니다" in ss.last_failure("BDX")


def test_unknown_suffix_asks_no_live_source(monkeypatch):
    """`.NZ` 처럼 실시간 원천을 재 본 적 없는 접미사는 묻지 않는다 — 네이버 해외에 물으면
    남의 종목이 올 수 있다(#46). 사유에도 원천을 대지 않는다."""
    ss = _stub_empty_yahoo(monkeypatch, {"price": 1.0})
    import bot.world_quote as wq
    asked = []
    monkeypatch.setattr(wq, "fetch_world_quote", lambda t: asked.append(t) or {"price": 9.0})
    assert ss.collect_stock_snapshot("AIR.NZ", use_cache=False) is None
    assert "받지 못했습니다" not in ss.last_failure("AIR.NZ")
    # 유럽은 2026-12-31 부터 야후 저장 시세를 본다 — 네이버 해외엔 여전히 묻지 않는다
    assert ss.collect_stock_snapshot("SIE.DE", use_cache=False) is None
    assert asked == []


def test_fallback_note_carries_trade_time(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, {"price": 20000.0, "name": "동원파츠",
                                         "ts": "2026-11-23T15:30:00+09:00"})
    snap = ss.collect_stock_snapshot("0162D0.KQ", use_cache=False)
    assert "체결시각 2026-11-23T15:30:00+09:00" in snap["info_source_note"]
    assert "_naver_ts" not in snap


def test_stored_full_snapshot_beats_naver_fallback(tmp_path, monkeypatch):
    """얇은 네이버 스냅샷이 온전한 저장분을 밀어내지 않는다(리뷰 2026-11-23)."""
    import json
    import bot.dashboard as d
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    for day, si in (("2026-11-01", {"long_name": "풀", "sector": "IT"}),
                    ("2026-11-20", {"long_name": "얇음", "info_source_note": "네이버"})):
        (tmp_path / day).mkdir()
        (tmp_path / day / "005930.KS.json").write_text(
            json.dumps({"stock_info": si}), encoding="utf-8")
    si, day = d._load_stored_stock_info_dated("005930.KS")
    assert si["long_name"] == "풀" and day == "2026-11-01"
    thin = {"long_name": "새얇음", "info_source_note": "네이버"}
    assert d._prefer_stored_over_naver_fallback(thin, "005930.KS")["long_name"] == "풀"
    full = {"long_name": "새풀"}
    assert d._prefer_stored_over_naver_fallback(full, "005930.KS") is full
    assert d._prefer_stored_over_naver_fallback(thin, "000660.KS") is thin
    assert d._prefer_stored_over_naver_fallback(None, "000660.KS") is None


def test_only_thin_stored_is_still_used(tmp_path, monkeypatch):
    import json
    import bot.dashboard as d
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    (tmp_path / "2026-11-20").mkdir()
    (tmp_path / "2026-11-20" / "0162D0.KQ.json").write_text(
        json.dumps({"stock_info": {"long_name": "얇음", "info_source_note": "n"}}),
        encoding="utf-8")
    assert d._load_stored_stock_info_dated("0162D0.KQ")[0]["long_name"] == "얇음"


def test_fcf_audit_counts_naver_fallback_as_empty_snapshot(monkeypatch):
    """네이버 폴백 스냅샷도 야후 빈 응답으로 센다 — 원천 차단 계수에서 빠지지 않게."""
    thin = {"current_price": 1.0, "info_source_note": "네이버"}
    fa, r, sleeps = _fa_run(monkeypatch, [dict(thin), dict(thin)])
    assert sleeps == [fa._SNAP_RETRY_SEC]
    assert r["snap_empty"] is True
    assert "①재계산(yf)" in r["unknown_axes"]


def test_fallback_shares_not_labelled_yfinance(monkeypatch):
    """등록 주식수 사다리가 비어도 네이버에서 온 주식수를 'yfinance' 라 적지 않는다."""
    ss = _stub_empty_yahoo(monkeypatch, {"price": 20000.0, "name": "동원파츠"})
    monkeypatch.setattr(ss, "kr_registry_shares", lambda t: {})
    snap = ss.collect_stock_snapshot("0162D0.KQ", use_cache=False)
    assert snap["shares_outstanding"] == 12_345_678
    assert "yfinance" not in str(snap.get("shares_source")), snap.get("shares_source")


def _stored_vs_thin(tmp_path, monkeypatch):
    import json
    import bot.dashboard as d
    import bot.stock_snapshot as ss
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    (tmp_path / "2026-11-01").mkdir()
    (tmp_path / "2026-11-01" / "005930.KS.json").write_text(
        json.dumps({"stock_info": {"long_name": "STORED-FULL"}}), encoding="utf-8")
    monkeypatch.setattr(ss, "collect_stock_snapshot", lambda t, **k: {
        "long_name": "THIN", "info_source_note": "네이버"})
    monkeypatch.setattr(d, "_ensure_detail_enrichment", lambda t, si: None)
    seen = []
    monkeypatch.setattr(d, "_render_stock_info_html",
                        lambda rec: seen.append(rec["stock_info"].get("long_name")) or {})
    return d, seen


def test_lookup_detail_prefers_stored_full_over_thin(tmp_path, monkeypatch):
    d, seen = _stored_vs_thin(tmp_path, monkeypatch)
    d.render_lookup_detail("005930.KS", enrich=False)
    assert seen == ["STORED-FULL"]


def test_live_quote_full_prefers_stored_full_over_thin(tmp_path, monkeypatch):
    d, seen = _stored_vs_thin(tmp_path, monkeypatch)
    d.build_live_quote("005930.KS", full=True)
    assert "STORED-FULL" in seen and "THIN" not in seen, seen


# ── 2026-12-07 결산 ❌ 3건 ────────────────────────────────────────────────

def test_moves_zero_on_us_weekend_snapshot_is_not_red():
    """12-07 08:26 KST = 미국 일요일 저녁 — 전날 휴장 + 오늘 장 없음이면 순위 0 이 정상일 수 있다."""
    from bot.scripts.dart_mcap_audit import moves_zero_expected as f
    assert f("2026-12-07 08:26:44")[0] is True
    assert f("2026-12-05 08:26:44")[0] is False      # 금요일 장 뒤 → 움직였어야 한다
    assert f("2026-12-08 07:00:00")[0] is False      # 월요일 장 끝난 뒤
    assert f("2026-12-01 23:30:00")[0] is False      # 화요일 장중, 전날(월) 거래
    assert f("엉뚱함")[0] is None


def test_mcap_audit_moves_line_marks(monkeypatch):
    """배선: 주말 스냅샷은 ⚠️, 평일 스냅샷은 여전히 ❌(파서 회귀 탐지는 유지)."""
    import bot.scripts.dart_mcap_audit as a
    src = open(a.__file__, encoding="utf-8").read()
    assert "moves_zero_expected(dd.get(\"fetched_at\"))" in src


def test_fcf_block_line_carries_direct_probe(monkeypatch, capsys):
    import bot.scripts.fcf_audit as fa
    monkeypatch.setattr(fa, "audit_one", lambda tk, d, years=3: {
        "lines": [f"── {tk}"], "bad": 0, "unknown": 1, "bad_axes": [],
        "unknown_axes": [], "snap_empty": True})
    monkeypatch.setattr(fa, "yf_info_probe", lambda tk: f"직접 확인({tk}): 가짜")
    monkeypatch.setattr(fa.sys, "argv", ["fcf_audit", "AAA", "BBB"])
    fa.main()
    line = [l for l in capsys.readouterr().out.splitlines() if "스냅샷 빈 응답" in l][0]
    assert line.endswith("직접 확인(AAA): 가짜")


def test_yf_info_probe_branches(monkeypatch):
    import sys, types
    import bot.scripts.fcf_audit as fa

    class _T:
        def __init__(self, tk): pass
        info = {}
        def history(self, period): return [1, 2, 3]
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=_T, __version__="9.9"))
    s = fa.yf_info_probe("BDX")
    assert "9.9" in s and ".info 빈 응답" in s and "일봉 3행" in s and ".info 만 비었다" in s
    _T.history = lambda self, period: []
    assert "야후 전체가 막혔을 수" in fa.yf_info_probe("BDX")


def test_dump_edgar_shows_filed_and_split_factor(monkeypatch):
    """KLAC 류 — 행별 제출일과 화면 환산 배수를 찍어 원인을 가른다."""
    import bot.edgar_eps as ee
    import bot.per_band as pb
    from bot.scripts.per_band_audit import dump_edgar
    monkeypatch.setattr(ee, "eps_history", lambda tk, years=10: {
        "tag": "EPSD", "quarterly": [],
        "annual": [("2023-06-30", 24.15), ("2024-06-30", 2.03)],
        "a_filed": {"2023-06-30": "2025-08-01", "2024-06-30": "2026-08-01"}, "q_filed": {}})
    monkeypatch.setattr(pb, "_price_history", lambda tk, y: ([], [("2026-01-15", 10.0)], True))
    out = "\n".join(dump_edgar("KLAC"))
    assert "2026-01-15 ×10" in out
    assert "2023-06-30  24.15  제출 2025-08-01  ÷10" in out
    assert "2024-06-30  2.03  제출 2026-08-01  ÷1" in out


class _RaisingYfTicker(_EmptyYfTicker):
    """야후 요청 제한 — `.info` 가 crumb 단계에서 던진다(2026-12-21 VM 실측)."""
    def __init__(self, sym):
        pass

    @property
    def info(self):
        from yfinance.exceptions import YFRateLimitError
        raise YFRateLimitError()


def test_kr_info_exception_falls_back_to_naver(monkeypatch):
    """`.info` 가 던져도 국내 종목은 네이버로 상세를 채운다 — 옛 판은 바깥
    except 로 나가 전 종목 '수집 중 예외' 였다(2026-12-21 미창석유 003650)."""
    ss = _stub_empty_yahoo(monkeypatch, {"price": 106900.0, "mcap": 1.86e11,
                                         "name": "미창석유"})
    import yfinance
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    snap = ss.collect_stock_snapshot("003650.KS", use_cache=False)
    assert snap is not None
    assert snap["long_name"] == "미창석유"
    assert "요청이 실패해" in snap["info_source_note"]


def test_info_exception_reason_names_rate_limit(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    assert ss.collect_stock_snapshot("003650.KS", use_cache=False) is None
    why = ss.last_failure("003650.KS")
    assert "YFRateLimitError" in why and "요청 제한" in why
    assert "네이버 시세도 받지 못했습니다" in why
    import bot.world_quote as wq
    monkeypatch.setattr(wq, "fetch_world_quote", lambda t: None)
    assert ss.collect_stock_snapshot("BDX", use_cache=False) is None
    assert "YFRateLimitError" in ss.last_failure("BDX")


# ── 2026-12-21 B: 해외도 실시간 원천 폴백 · A: .info 저장분 ─────────────────────────
class _FullYfTicker(_EmptyYfTicker):
    """야후가 정상 답하는 종목 — 첫 호출만 세고 값을 준다."""
    calls = 0

    def __init__(self, t):
        self.ticker = t

    @property
    def info(self):
        type(self).calls += 1
        return {"quoteType": "EQUITY", "longName": "Apple Inc.", "sector": "Technology",
                "currency": "USD", "currentPrice": 100.0, "marketCap": 1000.0,
                "fiftyTwoWeekLow": 50.0, "fiftyTwoWeekHigh": 200.0}


def _world(monkeypatch, q):
    import bot.world_quote as wq
    monkeypatch.setattr(wq, "fetch_world_quote", lambda t: q)


def test_us_info_failure_falls_back_to_naver_world(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    _world(monkeypatch, {"price": 123.0, "mcap": 5.0e9, "name": "애플", "pct": 1.0})
    snap = ss.collect_stock_snapshot("AAPL", use_cache=False)
    assert snap is not None
    assert snap["current_price"] == 123.0 and snap["currency"] == "USD"
    assert "네이버 해외 시세로 채웠습니다" in snap["info_source_note"]
    assert "상장주식수" not in snap["info_source_note"]      # 해외는 주식수를 안 받는다 — 말하지 않는다


def test_fresh_info_cache_skips_yahoo_and_takes_live_price(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    _FullYfTicker.calls = 0
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    _world(monkeypatch, {"price": 110.0, "pct": 10.0})
    first = ss.collect_stock_snapshot("AAPL", use_cache=False)     # 강제 → 야후에 묻고 저장
    assert _FullYfTicker.calls == 1 and first["sector"] == "Technology"
    ss._SNAP_CACHE.clear()
    snap = ss.collect_stock_snapshot("AAPL")                        # 평소 → 저장분 + 실시간
    assert _FullYfTicker.calls == 1, "신선한 저장분이 있는데 야후를 또 불렀다"
    assert snap["sector"] == "Technology"
    assert snap["current_price"] == 110.0
    assert abs(snap["market_cap"] - 1100.0) < 1e-6                  # 저장분 시총 × 가격 비율(#256)
    assert "info_source_note" not in snap                           # 정상 경로 — 배지 없음


def test_force_refresh_always_asks_yahoo(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    _FullYfTicker.calls = 0
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    _world(monkeypatch, {"price": 110.0})
    ss.collect_stock_snapshot("AAPL", use_cache=False)
    ss.collect_stock_snapshot("AAPL", use_cache=False)
    assert _FullYfTicker.calls == 2


def test_stale_cache_used_when_yahoo_fails_with_age_note(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    _world(monkeypatch, {"price": 110.0})
    ss.collect_stock_snapshot("AAPL", use_cache=False)              # 저장
    import json
    p = ss._info_cache_path("AAPL")
    d = json.loads(p.read_text()); d["ts"] -= 2 * 86400; p.write_text(json.dumps(d))
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    snap = ss.collect_stock_snapshot("AAPL", use_cache=False)
    assert snap["sector"] == "Technology" and snap["current_price"] == 110.0
    assert "info_source_note" not in snap      # '얇은 폴백' 표식이 아니다 — 옛 아카이브에 밀리면 안 된다
    note = snap["info_cache_note"]
    assert "요청이 실패해" in note and "2.0일 전 야후 응답(저장분)" in note
    assert "현재가는 네이버 해외 시세" in note and "현재가 비율로 옮긴 값" in note


def test_cache_never_serves_stale_price_without_live_quote(monkeypatch):
    """실시간 현재가를 못 받으면 저장분을 쓰지 않는다 — 옛 현재가를 '현재'로 내지 않는다(#163)."""
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    _world(monkeypatch, {"price": 110.0})
    ss.collect_stock_snapshot("AAPL", use_cache=False)
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    _world(monkeypatch, None)
    assert ss.collect_stock_snapshot("AAPL", use_cache=False) is None
    ss._SNAP_CACHE.clear()
    _FullYfTicker.calls = 0
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    snap = ss.collect_stock_snapshot("AAPL")                         # 신선 저장분이 있어도
    assert _FullYfTicker.calls == 1 and snap["current_price"] == 100.0   # 실시간 없으면 야후에 묻는다


def test_info_cache_reader_survives_garbage(monkeypatch):
    ss = _stub_empty_yahoo(monkeypatch, None)
    p = ss._info_cache_path("AAPL")
    p.parent.mkdir(parents=True, exist_ok=True)
    for junk in (b"\xff\xfe", b"[]", b'{"v": 1, "ts": "x", "info": {}}', b'{"v": 0}'):
        p.write_bytes(junk)
        assert ss._load_info_cache("AAPL") is None


def test_overlay_drops_prev_close_without_pct():
    import bot.stock_snapshot as ss
    out = ss.overlay_live_price({"currentPrice": 10.0, "previousClose": 9.0, "marketCap": 100.0},
                                {"price": 20.0})
    assert "previousClose" not in out and out["marketCap"] == 200.0


def test_overlay_moves_price_multiples_with_price():
    """현재가만 바꾸면 PER 칸과 '현재가 ÷ EPS' 가 갈린다(#33) — 배수도 같은 비율로."""
    import bot.stock_snapshot as ss
    info = {"currentPrice": 100.0, "marketCap": 1000.0, "trailingPE": 20.0, "trailingEps": 5.0,
            "forwardPE": 10.0, "priceToBook": 2.0, "priceToSalesTrailing12Months": 4.0,
            "dividendYield": 2.0, "enterpriseValue": 1500.0, "enterpriseToEbitda": 15.0}
    out = ss.overlay_live_price(info, {"price": 110.0})
    assert abs(out["trailingPE"] - 110.0 / 5.0) < 1e-9          # 화면 현재가 ÷ 화면 EPS
    assert abs(out["forwardPE"] - 11.0) < 1e-9 and abs(out["priceToBook"] - 2.2) < 1e-9
    assert abs(out["priceToSalesTrailing12Months"] - 4.4) < 1e-9
    assert abs(out["dividendYield"] - 2.0 / 1.1) < 1e-9
    assert abs(out["enterpriseValue"] - 1600.0) < 1e-9          # 시총 +100 만큼
    assert abs(out["enterpriseToEbitda"] - 16.0) < 1e-9
    assert out["trailingEps"] == 5.0                              # 가격과 무관한 칸은 그대로


def test_overlay_drops_multiples_without_old_price():
    import bot.stock_snapshot as ss
    out = ss.overlay_live_price({"trailingPE": 20.0, "dividendYield": 2.0, "enterpriseToEbitda": 9.0},
                                {"price": 110.0})
    assert not {"trailingPE", "dividendYield", "enterpriseToEbitda"} & set(out)


def test_cache_snapshot_is_not_replaced_by_old_archive(monkeypatch):
    """저장분 스냅샷은 칸이 다 있다 — 대시보드가 옛 분석 아카이브로 갈아 끼우면 안 되고,
    헤더는 그 사유를 밝힌다(독립 리뷰 2026-12-21)."""
    ss = _stub_empty_yahoo(monkeypatch, None)
    import yfinance
    import bot.dashboard as d
    monkeypatch.setattr(yfinance, "Ticker", _FullYfTicker)
    _world(monkeypatch, {"price": 110.0})
    ss.collect_stock_snapshot("AAPL", use_cache=False)
    monkeypatch.setattr(yfinance, "Ticker", _RaisingYfTicker)
    snap = ss.collect_stock_snapshot("AAPL", use_cache=False)
    monkeypatch.setattr(d, "_load_stored_stock_info", lambda t: {"long_name": "OLD ARCHIVE"})
    assert d._prefer_stored_over_naver_fallback(snap, "AAPL") is snap
    parts = d._render_stock_info_html({"ticker": "AAPL", "stock_info": snap})
    assert "야후 응답(저장분)" in parts["header"]


def test_live_quote_rejects_swr_stale_value(monkeypatch):
    """원천 모듈의 SWR 이 몇 분 넘은 옛 성공값을 돌려주면 실시간으로 쓰지 않는다."""
    import time
    import bot.stock_snapshot as ss
    _world(monkeypatch, {"price": 1.0, "_fetched_at": time.time() - 3600})
    assert ss.live_quote("AAPL") is None
    _world(monkeypatch, {"price": 1.0, "_fetched_at": time.time() - 10})
    assert ss.live_quote("AAPL")["price"] == 1.0


def test_world_quote_stamps_fresh_parse_and_swr_keeps_old_stamp(monkeypatch):
    """스탬프는 **새로 받은** 값에만 찍힌다 — 실패 뒤 SWR 이 돌려준 값은 옛 스탬프 그대로."""
    import bot.world_quote as wq
    wq._cache.clear(); wq._rc_cache.clear()

    class _R:
        status_code = 200
        def json(self):
            return {"datas": [{"closePriceRaw": "10"}]}
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _R())
    q1 = wq.fetch_world_quote("ZZTEST")
    assert isinstance(q1.get("_fetched_at"), float)
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    wq._cache["ZZTEST"] = (0.0, q1)                     # TTL 만료 → 다시 묻고 실패
    q2 = wq.fetch_world_quote("ZZTEST")
    assert q2 is q1 and q2["_fetched_at"] == q1["_fetched_at"]
    wq._cache.clear(); wq._rc_cache.clear()
