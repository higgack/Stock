"""Daily Byte 시황판(사용자 2026-12-23 — 첨부 KR·US 시황판처럼) 회귀.

원천(pykrx·yfinance·스냅샷)은 가짜로 갈아 끼우고 **수집기를 통째로** 태운다(#20) —
헬퍼만 재면 배선을 떼는 변형을 못 잡는다. 렌더는 실제 HTML 을 만들어 값으로 본다."""
from __future__ import annotations

import json
import re
import sys
import types

import pandas as pd
import pytest

from bot import daily_byte_board as B

D = "20261222"


def _fake_pykrx(monkeypatch):
    st = types.SimpleNamespace()

    def get_index_price_change(a, b, mk):
        assert a == b == D
        if mk == "KOSPI":
            idx = ["코스피", "코스피 200", "코스피 대형주", "코스피 중형주", "코스피 소형주",
                   "음식료·담배", "전기·전자", "증권", "코스피 200 TOP 10"]
            data = [(4105.86, 4117.75, 0.29, 5e8, 1.55e13), (560.0, 563.0, 0.54, 1e8, 1e13),
                    (1, 1, 0.31, 1, 1), (1, 1, -0.2, 1, 1), (1, 1, -0.5, 1, 1),
                    (1, 1, 1.84, 1, 1), (1, 1, 0.9, 1, 1), (1, 1, -1.86, 1, 1), (1, 1, 0.6, 1, 1)]
        else:
            idx = ["코스닥", "제약", "IT 서비스"]
            data = [(1212.79, 1210.07, -0.22, 1e9, 9.9e12), (1, 1, -0.53, 1, 1), (1, 1, 1.2, 1, 1)]
        return pd.DataFrame(data, index=idx, columns=["시가", "종가", "등락률", "거래량", "거래대금"])

    def get_index_ohlcv(a, b, code):
        return pd.DataFrame([(4120.0, 4135.0, 4091.0, 4117.75)], columns=["시가", "고가", "저가", "종가"])

    def get_market_price_change(a, b, market):
        if market == "KOSPI":
            rows = {"005930": ("삼성전자", 100000, 1.2, 5e12), "000660": ("SK하이닉스", 200000, -0.5, 3e12),
                    "111111": ("상한가A", 1300, 29.9, 1e10), "222222": ("정지B", 500, 0.0, 0)}
        else:
            rows = {"333333": ("코스닥C", 7000, -3.0, 2e11)}
        return pd.DataFrame([(n, c, p, v) for n, c, p, v in rows.values()], index=list(rows),
                            columns=["종목명", "종가", "등락률", "거래대금"])

    def get_market_trading_value_by_investor(a, b, mk):
        return pd.DataFrame({"순매수": [-3.1e11, 2.3e11, 7.4e10, 1.3e11, 5e9]},
                            index=["개인", "외국인합계", "기관합계", "연기금", "기타법인"])

    st.get_index_price_change = get_index_price_change
    st.get_index_ohlcv = get_index_ohlcv
    st.get_market_price_change = get_market_price_change
    st.get_market_trading_value_by_investor = get_market_trading_value_by_investor
    mod = types.ModuleType("pykrx")
    mod.stock = st
    monkeypatch.setitem(sys.modules, "pykrx", mod)


def _fake_side(monkeypatch):
    import bot.macro_snapshot as ms
    monkeypatch.setattr(ms, "fetch_macro_snapshot", lambda *a, **k: {
        "domestic": [{"key": "usdkrw", "label": "원/달러", "unit": "", "value": 1478.1,
                      "change": -5.2, "decimals": 1, "asof": "12-22 15:30"}],
        "global": [{"key": "wti", "label": "WTI", "unit": "$", "value": 69.2, "change": 1.1,
                    "change_pct": 1.6, "decimals": 2, "pct_style": True, "asof": "12-22"}]})
    import bot.econ_calendar as ec
    monkeypatch.setattr(ec, "_load_econ_calendar", lambda today: {
        "events": [{"key": "cpi", "label": "미국 CPI", "next": "2026-12-24"},
                   {"key": "old", "label": "지난 일정", "next": "2026-01-01"}],
        "megatech_earnings": []})
    import bot.naver_sector_client as nc
    monkeypatch.setattr(nc, "fetch_themes", lambda *a, **k: {"themes": [
        {"name": "반도체", "pct": 2.1, "leaders": [{"name": "삼성전자", "code": "005930"}]}]})


FLOW = {"date": D, "mcap_eok": {"005930": 6000000, "000660": 1500000},
        "today": {"외국인": {"top_buy": [("005930", "삼성전자", 1200.0)], "top_sell": [("000660", "SK하이닉스", -800.0)],
                           "_raw": {"005930": {"name": "삼성전자", "net": 1200.0}}},
                  "기관합계": {"top_buy": [], "top_sell": [], "_raw": {}}}}


def test_collect_kr_board_end_to_end(monkeypatch):
    _fake_pykrx(monkeypatch)
    _fake_side(monkeypatch)
    b = B.collect_kr_board(FLOW, D)
    ix = {i["key"]: i for i in b["indices"]}
    assert ix["kospi"]["close"] == 4117.75 and ix["kospi"]["prev"] == 4105.86
    assert ix["kospi"]["chg"] == pytest.approx(11.89) and ix["kospi"]["high"] == 4135.0
    assert ix["kospi"]["value_eok"] == pytest.approx(155000)
    # 업종: 묶음 지수(대표·규모·200·TOP) 제외, 규모별은 따로
    names = [r["name"] for r in b["sectors"]["KOSPI"]]
    assert names == ["음식료·담배", "전기·전자", "증권"]
    assert [s["name"] for s in b["size"]["KOSPI"]] == ["대형주", "중형주", "소형주"]
    br = b["breadth"]["KOSPI"]
    assert (br["up"], br["flat"], br["down"], br["upper"]) == (2, 1, 1, 1)
    # 거래정지(대금 0)는 등락 순위에서 빠진다
    assert "222222" not in [r["code"] for r in b["gainers"] + b["losers"]]
    assert b["investors"]["KOSPI"]["외국인"] == pytest.approx(2300)
    assert b["investors"]["KOSPI"]["기관합계"] == pytest.approx(740)
    assert b["mcap_top"][0]["code"] == "005930" and b["mcap_top"][0]["fgn"] == 1200.0
    assert b["flows"]["외국인"]["buy"][0]["pct"] == 1.2      # 시세가 붙는다
    assert b["themes"][0]["leaders"][0]["pct"] == 1.2
    assert [c["label"] for c in b["calendar"]] == ["미국 CPI"]   # 지난 일정 제외
    assert b["macro"][0]["key"] == "usdkrw"
    # JSON 왕복(아카이브)에서 깨지지 않는다
    json.loads(json.dumps(b, ensure_ascii=False))


def test_failed_sections_leave_reasons(monkeypatch):
    mod = types.ModuleType("pykrx")
    mod.stock = types.SimpleNamespace()        # 함수 없음 → 전부 실패
    monkeypatch.setitem(sys.modules, "pykrx", mod)
    _fake_side(monkeypatch)
    b = B.collect_kr_board({"date": D}, D)
    assert b["indices"] == [] and "지수·업종" in b["notes"]
    html = B.render_kr(b, None)
    assert "지수표 조회 실패" in html           # 빈 칸에 사유(#43)
    assert "AI 한 줄 정리를 받지 못했습니다" in html


def test_parse_ai_filters_unknown_codes_and_future_dates():
    raw = "```json\n" + json.dumps({
        "headline": "**코스피 소폭 상승**", "summary": "외국인 순매수.",
        "drivers": [{"title": "반도체 강세", "body": "근거"}, {"title": "", "body": "x"}],
        "stock_notes": {"005930": "HBM 기대", "999999": "지어낸 종목"}}, ensure_ascii=False) + "\n```"
    ai = B.parse_ai(raw, {"005930": "삼성전자"}, session_date="2026-12-22")
    assert ai["headline"] == "코스피 소폭 상승"          # 마크다운 제거
    assert list(ai["stock_notes"]) == ["005930"]         # 모르는 코드 버림
    assert len(ai["drivers"]) == 1
    assert B.parse_ai("그냥 글", {}) is None
    assert B.parse_ai('{"headline": "x"}', {}) is None   # 요약·드라이버 둘 다 없으면 실패


def test_render_kr_shows_values_and_notes(monkeypatch):
    _fake_pykrx(monkeypatch)
    _fake_side(monkeypatch)
    b = B.collect_kr_board(FLOW, D)
    ai = {"headline": "리드", "summary": "정리", "drivers": [{"title": "D1", "body": "B1"}],
          "stock_notes": {"005930": "HBM 기대"}}
    html = B.render_kr(b, ai)
    assert "4,117.75" in html and "+11.89" in html and "+0.29%" in html
    assert "HBM 기대" in html and "<b>D1</b>" in html
    assert "음식료·담배" in html and "대형주 +0.31%" in html
    assert "투자 권유가 아닙니다" in html
    used = set(c for m in re.findall(r'class="([^"]+)"', html) for c in m.split())
    css = html[: html.index("</style>", html.index("db-wrap"))]
    missing = sorted(c for c in used if c.startswith("db-") and f".{c}" not in css)
    assert not missing, missing


def test_us_board_and_session_date(monkeypatch):
    _fake_side(monkeypatch)
    data = {"indices": {"S&P 500": {"price": 6878.49, "prev": 6834.50, "chg": 0.64},
                        "PHLX Semiconductor": {"price": 5000.0, "prev": 4900.0, "chg": 2.04}},
            "sectors": {"Technology": {"chg": 1.2}, "Energy": {"chg": -0.4}},
            "mag7": {"NVDA": {"price": 183.69, "chg": 1.5}},
            "movers": {"n": 503, "breadth_pct": 55.1, "avg_chg": 0.3,
                       "gainers": [{"ticker": "MU", "name": "Micron", "chg": 6.0, "dollar_m": 900}]}}
    b = B.collect_us_board(data, "2026-12-22")
    assert b["indices"][0]["name"] == "S&P 500" and b["indices"][0]["chg"] == pytest.approx(43.99)
    assert b["sectors"][0]["name"] == "기술"
    html = B.render_us(b, {"stock_notes": {"MU": "실적 상향"}})
    assert "6,878.49" in html and "실적 상향" in html and "필라델피아 반도체" in html
    assert "2026-12-22" in html


def test_us_session_date_falls_back_to_previous_weekday(monkeypatch):
    fake = types.ModuleType("yfinance")
    fake.Ticker = lambda s: (_ for _ in ()).throw(RuntimeError("blocked"))
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    from datetime import date
    assert B.us_session_date(date(2026, 12, 22)) == "2026-12-21"   # 화 → 월
    assert B.us_session_date(date(2026, 12, 21)) == "2026-12-18"   # 월 → 금


def test_write_boards_skips_unchanged(tmp_path):
    rec = {"board": {"market": "kr", "session_date": "2026-12-22", "indices": [], "notes": {}},
           "ai": {}}
    assert B.write_boards([rec], tmp_path) == 1
    p = tmp_path / "daily_byte_board" / "kr_2026-12-22.html"
    m = p.stat().st_mtime_ns
    assert B.write_boards([rec], tmp_path) == 0 and p.stat().st_mtime_ns == m
    assert B.write_boards([{"body": "옛 기록"}], tmp_path) == 0    # 시황판 없는 옛 기록


def test_board_rel_rejects_path_tricks():
    assert B.board_rel("kr", "../../x") == "daily_byte_board/kr_unknown.html"
    assert B.board_rel("us", "2026-12-22") == "daily_byte_board/us_2026-12-22.html"


def test_telegram_text_links_board():
    t = B.telegram_text("kr", {"session_date": "2026-12-22"},
                        {"headline": "<리드>", "summary": "s", "drivers": [{"title": "a", "body": "b"}]})
    assert "&lt;리드&gt;" in t and "daily_byte_board/kr_2026-12-22.html" in t and "1. <b>a</b>" in t


def test_list_and_home_link_to_board(monkeypatch, tmp_path):
    from bot import dashboard as dash
    rec = {"ts": "2026-12-23T08:00:00+09:00", "date": "2026-12-23", "kind": "us_daily",
           "body": "<b>리드</b>\n\n정리", "session_date": "2026-12-22",
           "board": {"market": "us", "session_date": "2026-12-22"},
           "ai": {"headline": "리드H", "summary": "요약S"},
           "_date": "2026-12-23", "_filename": "080000_us_daily_byte.json"}
    page = dash._render_daily_byte_page([rec])
    assert 'href="daily_byte_board/us_2026-12-22.html"' in page
    assert "2026-12-22 장 (생성 2026-12-23)" in page
    monkeypatch.setattr(dash, "_load_latest_market_daily",
                        lambda a, k: rec if k == "us_daily" else None)
    home = dash._render_market_daily_cards()
    assert "2026년 12월 22일 미국 증시" in home
    assert 'href="daily_byte_board/us_2026-12-22.html"' in home and "요약S" in home


def _stub_pro(monkeypatch, answer):
    import bot.screener as scr
    seen = {}

    def fake(key, prompt, enable_grounding=False):
        seen["prompt"] = prompt
        return answer, 1000, 500
    monkeypatch.setattr(scr, "_call_pro", fake)
    return seen


def test_kr_generate_stores_board_and_ai(monkeypatch, tmp_path):
    """수집 → 프롬프트 → JSON 해석 → 아카이브까지 통째로(#20). 본문은 시황판 링크를 단다."""
    from bot import daily_kr_flow as k
    _fake_pykrx(monkeypatch)
    _fake_side(monkeypatch)
    monkeypatch.setattr(k, "_effective_key", lambda: "x")
    import bot.pykrx_client as pc
    monkeypatch.setattr(pc, "krx_login_ready", lambda: True)
    monkeypatch.setattr(k, "_resolve_trading_date", lambda: D)
    monkeypatch.setattr(k, "collect_flow_data", lambda d: dict(FLOW, totals={"외국인": 1}))
    monkeypatch.setattr(k, "build_data_summary", lambda d: "SUMMARY")
    monkeypatch.setattr(k, "_log_daily_byte_usage", lambda *a: None)
    saved = {}
    monkeypatch.setattr(k, "_save_daily_byte_archive", lambda *a, **kw: saved.update(kw))
    import bot.daily_byte_infographic as inf
    monkeypatch.setattr(inf, "render_infographic", lambda *a, **k2: None)
    seen = _stub_pro(monkeypatch, json.dumps({
        "headline": "코스피 강보합", "summary": "요약", "drivers": [{"title": "T", "body": "B"}],
        "stock_notes": {"005930": "사유"}}, ensure_ascii=False))
    full, cost, _png = k.generate(archive=True)
    assert "[사유를 붙일 수 있는 종목 코드]" in seen["prompt"] and "005930=삼성전자" in seen["prompt"]
    assert saved["board"]["indices"][0]["close"] == 4117.75
    assert saved["ai"]["stock_notes"] == {"005930": "사유"}
    assert "daily_byte_board/kr_2026-12-22.html" in full and "코스피 강보합" in full


def test_kr_generate_falls_back_to_text_when_ai_not_json(monkeypatch):
    from bot import daily_kr_flow as k
    _fake_pykrx(monkeypatch)
    _fake_side(monkeypatch)
    monkeypatch.setattr(k, "_effective_key", lambda: "x")
    import bot.pykrx_client as pc
    monkeypatch.setattr(pc, "krx_login_ready", lambda: True)
    monkeypatch.setattr(k, "_resolve_trading_date", lambda: D)
    monkeypatch.setattr(k, "collect_flow_data", lambda d: dict(FLOW, totals={"외국인": 1}))
    monkeypatch.setattr(k, "build_data_summary", lambda d: "SUMMARY")
    monkeypatch.setattr(k, "_log_daily_byte_usage", lambda *a: None)
    saved = {}
    monkeypatch.setattr(k, "_save_daily_byte_archive", lambda *a, **kw: saved.update(kw))
    import bot.daily_byte_infographic as inf
    monkeypatch.setattr(inf, "render_infographic", lambda *a, **k2: None)
    _stub_pro(monkeypatch, "📊 시장 총평\n그냥 글")
    full, _c, _p = k.generate(archive=True)
    assert saved["ai"] is None and saved["board"]          # 숫자 칸은 그대로 저장
    assert "그냥 글" in full


def test_us_generate_uses_session_date(monkeypatch):
    from bot import us_market_daily as u
    _fake_side(monkeypatch)
    monkeypatch.setattr(u, "_effective_key", lambda: "x")
    monkeypatch.setattr(u, "collect_us_data", lambda: {
        "indices": {"S&P 500": {"price": 1.0, "prev": 1.0, "chg": 0.0}}, "sectors": {}, "mag7": {}})
    monkeypatch.setattr(B, "us_session_date", lambda *a: "2026-12-22")
    monkeypatch.setattr(u, "_log_usage", lambda *a: None)
    saved = {}
    monkeypatch.setattr(u, "_save_archive", lambda *a, **kw: saved.update(kw))
    import bot.dashboard as dash
    monkeypatch.setattr(dash, "regenerate_daily_byte_index", lambda: None)
    monkeypatch.setattr(dash, "regenerate_market_index", lambda: None)
    _stub_pro(monkeypatch, json.dumps({"headline": "H", "summary": "S", "drivers": []}))
    full, _c = u.generate()
    assert saved["board"]["session_date"] == "2026-12-22"
    assert "2026.12.22 장 마감" in full and "daily_byte_board/us_2026-12-22.html" in full


def test_sector_heat_text_is_readable_in_both_themes():
    """2026-12-24 실측: 글씨가 `#111` 고정이라 어두운 테마에서 업종 이름이 안 보였다. 실제 렌더의 글씨색·칸 배경·카드색으로 명암비를 잰다."""
    import re

    from bot.css_contrast import contrast_ratio, palette_blocks
    html = B.render_kr({"market": "kr", "session_date": "2026-12-24", "sectors": {"KOSPI": [
        {"name": f"업종{p}", "pct": p} for p in (9.0, 3.04, 0.07, 0.0, -0.04, -2.92, -9.0)]}}, {})
    col = re.search(r"\.db-heat-cell\{[^}]*?[;{]color:([^;}]+)", html)[1]
    cells = re.findall(r'class="db-heat-cell" style="background:rgba\((\d+),(\d+),(\d+),([\d.]+)\)"', html)
    pals = [v for _, v in palette_blocks(html) if "--text" in v and "--card" in v]
    assert len(cells) == 7 and len(pals) >= 2                      # 밝은·어두운 테마
    for pal in pals:
        fg = pal[col[4:-1]].strip() if col.startswith("var(") else col
        card = pal["--card"].strip()
        base = [int(card.lstrip("#").ljust(6, card[-1])[i:i + 2], 16) for i in (0, 2, 4)]
        for *rgb, a in cells:
            bg = "#" + "".join(f"{round(int(c) * float(a) + b * (1 - float(a))):02x}" for c, b in zip(rgb, base))
            assert contrast_ratio(fg, bg) >= 4.5, (fg, bg)


def test_us_brief_is_not_sent_twice_for_one_session(tmp_path):
    """미국 휴장 다음 날 — 원천의 마지막 장이 이미 보낸 장이면 건너뛴다."""
    import json as _j
    from bot import us_market_daily as u
    d = tmp_path / "2026-12-25"
    d.mkdir()
    f = d / "080000_us_daily_byte.json"
    f.write_text(_j.dumps({"session_date": "2026-12-24", "ai": {"summary": "x"}}))
    assert u.already("2026-12-24", str(tmp_path)) and not u.already("2026-12-28", str(tmp_path))
    f.write_text(_j.dumps({"session_date": "2026-12-24"}))
    assert not u.already("2026-12-24", str(tmp_path))                  # AI 글이 빠진 판은 다시 쓴다


def test_us_brief_failure_is_a_failure(tmp_path):
    """키도 자료도 없으면 종료 코드가 1 이어야 타이머 점검이 안다."""
    import os as _o
    import subprocess as _s
    import sys as _y
    (tmp_path / "yfinance.py").write_text("raise ImportError('시험')")       # curl_cffi 는 소켓 그물 밖이다
    env = {**_o.environ, "PYTHONPATH": f"{tmp_path}{_o.pathsep}{_o.environ.get('PYTHONPATH', '')}", "HOME": str(tmp_path), "GOOGLE_API_KEY": "", "GEMINI_API_KEY": ""}
    r = _s.run([_y.executable, "-m", "bot.us_market_daily"], env=env, capture_output=True, text=True, timeout=100)
    assert r.returncode == 1, r.stdout + r.stderr[-800:]
