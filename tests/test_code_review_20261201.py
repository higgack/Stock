"""2026-12-01 전체 코드 리뷰에서 나온 결함들 — 고치기 전에 먼저 재현한다(§Pre-commit 9).

① 유동성 감사가 보드와 다른 TTL(5h vs 2.5h)로 FRED 히스토리 캐시를 읽어, 원천이 방금
   갱신된 날 화면이라면 이미 버렸을 낡은 캐시를 새로 물은 `observation_end` 와 비교했다
   — 2026-12-01 08:41 결산 `❌ BAA10Y … 원천엔 2026-11-27 까지 있다`(#35·#160).
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest


# ── ① 유동성 감사 ─────────────────────────────────────────────────────────

def _fake_fred_cache(old_end: str, fresh_end: str, cache_age_h: float, calls: list):
    """fetch_history 스텁 — 실물 캐시 규칙 그대로: 캐시 나이 < ttl 이면 캐시(옛 값)."""
    def _fetch(series_id, start="2018-01-01", ttl_hours=5.0):
        calls.append(ttl_hours)
        end = old_end if cache_age_h < ttl_hours else fresh_end
        return [("2026-01-02", 1.5), (end, 1.6)]
    return _fetch


def _run_liq_audit(monkeypatch, capsys, *, old_end, fresh_end, source_end, cache_age_h,
                   last_updated=None):
    import bot.fred_boards_catalog as cat
    from bot import fred_client
    from bot.scripts import liquidity_audit as la
    monkeypatch.setattr(cat, "LIQ_SERIES", [
        {"id": "BAA10Y", "name": "Baa-10Y Spread", "category": "신용스프레드",
         "unit": "%"}])
    calls: list = []
    monkeypatch.setattr(fred_client, "fetch_history",
                        _fake_fred_cache(old_end, fresh_end, cache_age_h, calls))
    monkeypatch.setattr(la, "_series_meta",
                        lambda sid, src="": {"observation_end": source_end,
                                             "last_updated": last_updated or source_end})
    la.main()
    return capsys.readouterr().out, calls


class TestLiquidityAuditReadsTheBoardsCache:
    def test_cache_the_board_would_refetch_is_not_reported_as_our_lag(self, monkeypatch, capsys):
        """캐시가 4시간 묵었다 — 보드(TTL 2.5h)는 이미 새로 받는다. 감사가 그 캐시를
        믿고 '우리 수집이 뒤처졌다' ❌ 를 내면 안 된다."""
        today = date.today().isoformat()
        old = (date.today() - timedelta(days=21)).isoformat()
        out, _calls = _run_liq_audit(monkeypatch, capsys, old_end=old, fresh_end=today,
                                     source_end=today, cache_age_h=4.0)
        row = [ln for ln in out.splitlines() if "BAA10Y" in ln][0]
        assert "❌" not in row, row
        assert "지연 0" in out, out

    def test_fresh_reask_still_behind_source_stays_red(self, monkeypatch, capsys):
        """다시 받아도 원천보다 뒤면 그건 진짜 우리 수집 문제 — ❌ 는 남는다(반대 증거)."""
        today = date.today().isoformat()
        old = (date.today() - timedelta(days=21)).isoformat()
        out, calls = _run_liq_audit(monkeypatch, capsys, old_end=old, fresh_end=old,
                                    source_end=today, cache_age_h=0.5)
        row = [ln for ln in out.splitlines() if "BAA10Y" in ln][0]
        assert "❌ 우리 수집이 뒤처졌다" in row, row
        assert "지연 1" in out, out
        # 진단은 보드가 읽는 캐시를 덮어쓰지 않는다 — 캐시 우회(ttl 0) 재요청 없음(#264)
        assert all(t > 0 for t in calls), calls

    def test_source_updated_after_our_cache_is_not_red(self, monkeypatch, capsys):
        """원천 `last_updated` 가 우리 캐시 저장 시각보다 뒤 = 보드 갱신 주기 안의 시차 —
        ❌ 가 아니라 ⚠️ 로, 사실(원천 끝·캐시 시각)은 그대로 말한다(#41)."""
        from datetime import datetime, timezone
        from bot.scripts import liquidity_audit as la
        today = date.today().isoformat()
        old = (date.today() - timedelta(days=21)).isoformat()
        monkeypatch.setattr(la, "_hist_cache_mtime",
                            lambda sid: datetime(2000, 1, 1, tzinfo=timezone.utc))
        out, _ = _run_liq_audit(monkeypatch, capsys, old_end=old, fresh_end=old,
                                source_end=today, cache_age_h=0.5,
                                last_updated="2001-01-01 10:00:00-06")
        row = [ln for ln in out.splitlines() if "BAA10Y" in ln][0]
        assert "❌" not in row and "⚠️ 원천이 우리 캐시 뒤에 갱신" in row, row
        assert "지연 0" in out, out

    def test_last_updated_parser(self):
        from bot.scripts import liquidity_audit as la
        d = la._parse_last_updated("2026-11-30 15:16:02-06")
        assert d is not None and d.utcoffset().total_seconds() == -6 * 3600
        assert la._parse_last_updated("2026-11-30") is None     # 시간대 없음 = 못 읽음

    def test_source_has_nothing_newer_is_not_red(self, monkeypatch, capsys):
        old = (date.today() - timedelta(days=21)).isoformat()
        out, _ = _run_liq_audit(monkeypatch, capsys, old_end=old, fresh_end=old,
                                source_end=old, cache_age_h=0.5)
        row = [ln for ln in out.splitlines() if "BAA10Y" in ln][0]
        assert row.split(old, 1)[1].strip().startswith("⚠️ 원천 공표 지연"), row

    def test_audit_and_board_share_one_loader(self, monkeypatch):
        """보드와 감사가 **같은 함수**로 읽는다 — TTL 을 각자 적으면 다시 갈라진다(#38)."""
        import bot.fred_boards as fb
        from bot import fred_client
        seen = []
        monkeypatch.setattr(fred_client, "fetch_history",
                            lambda sid, start, ttl_hours=5.0: seen.append(ttl_hours) or [])
        fb._liq_history({"id": "BAA10Y"})
        assert seen == [fb._HIST_TTL_H], seen


# ── ② JP/TW/CN 공시 폴백 ────────────────────────────────────────────────
# `_ensure_detail_enrichment` 가 edinet/mops/akshare 의 **모듈 함수**
# `get_recent_disclosures` 를 import 했는데 그런 함수는 없다(클래스 메서드뿐) —
# ImportError 가 debug 로그에 묻혀 폴백이 한 번도 안 돌았다(#151). 게다가 MOPS·
# AKShare 는 결과를 조회 기간을 뺀 캐시 키로 저장해, import 를 고쳐도 같은 날 스냅샷이
# 구운 60일 결과를 365일 폴백이 그대로 읽는다(#61·#343 캐시 키는 결과를 바꾸는 인자 전부).

def _roc(d: date) -> str:
    return f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"


class _Resp:
    def __init__(self, text):
        self.text, self.encoding = text, "utf-8"

    def raise_for_status(self):
        return None


class TestMopsCacheKeyCarriesTheWindow:
    def test_longer_window_is_not_served_from_shorter_cache(self, monkeypatch, tmp_path):
        from bot import mops_client as mc
        monkeypatch.setattr(mc, "_CACHE_DIR", tmp_path)
        recent, old = date.today() - timedelta(days=10), date.today() - timedelta(days=200)
        html = "".join(
            f"<tr><td>2330</td><td>台積電</td><td>{_roc(d)}</td><td>10:00:00</td>"
            f"<td>{subj}</td></tr>" for d, subj in ((recent, "法說會"), (old, "董事會")))
        posts = []
        monkeypatch.setattr(mc.requests, "post",
                            lambda *a, **k: posts.append(1) or _Resp(html))
        cli = mc.MopsClient()
        short = cli.get_recent_disclosures("2330.TW", days_back=60, limit=50)
        long_ = cli.get_recent_disclosures("2330.TW", days_back=365, limit=50)
        assert [r["subject"] for r in short] == ["法說會"], short
        assert [r["subject"] for r in long_] == ["法說會", "董事會"], long_
        # 같은 창은 캐시를 쓴다(반대 증거 — 캐시를 통째로 끈 게 아니다)
        cli.get_recent_disclosures("2330.TW", days_back=365, limit=50)
        assert len(posts) == 2, posts


class TestAkshareCacheKeyCarriesTheWindow:
    def test_longer_window_reasks_the_source(self, monkeypatch, tmp_path):
        import pandas as pd
        from bot import akshare_client as ac
        monkeypatch.setattr(ac, "_CACHE_DIR", tmp_path)
        recent, old = date.today() - timedelta(days=10), date.today() - timedelta(days=200)

        class _AK:
            def stock_zh_a_disclosure_report_cninfo(self, symbol, market, start_date, end_date):
                rows = [(d.isoformat(), t) for d, t in ((recent, "业绩预告"), (old, "股权激励"))
                        if d.strftime("%Y%m%d") >= start_date]
                return pd.DataFrame(rows, columns=["公告时间", "公告标题"])

        monkeypatch.setattr(ac, "_import_akshare", lambda: _AK())
        cli = ac.AkshareClient()
        short = cli.get_recent_disclosures("600519.SS", days_back=60, limit=50)
        long_ = cli.get_recent_disclosures("600519.SS", days_back=365, limit=50)
        assert len(short) == 1 and len(long_) == 2, (short, long_)


class TestDisclosureFallbackActuallyRuns:
    @pytest.mark.parametrize("ticker,key,mod,getter", [
        ("2330.TW", "tw", "bot.mops_client", "get_mops"),
        ("600519.SS", "cn", "bot.akshare_client", "get_akshare"),
    ])
    def test_empty_tab_is_filled_through_the_client(self, monkeypatch, ticker, key, mod, getter):
        import importlib

        import bot.dashboard as d
        seen = []

        class _Cli:
            def get_recent_disclosures(self, t, days_back=30, limit=8):
                seen.append((t, days_back, limit))
                return [{"date": "2026-01-02", "subject": "x"}]

        monkeypatch.setattr(importlib.import_module(mod), getter, lambda: _Cli())
        si = {key: {}}
        d._fill_disclosures_fallback(ticker, si)
        assert si[key]["disclosures"] == [{"date": "2026-01-02", "subject": "x"}], si
        assert seen and seen[0][1] == 365, seen

    def test_jp_does_not_scan_edinet_in_the_response_path(self, monkeypatch):
        """EDINET 은 회사별 검색이 없어 날짜마다 전체 목록을 훑는다 — 응답 경로에서
        180일을 훑지 않는다(#152). 스냅샷 수집(`_enrich_jp`)이 채운다."""
        import bot.dashboard as d
        import bot.edinet_client as ec
        monkeypatch.setattr(ec, "get_edinet",
                            lambda: (_ for _ in ()).throw(AssertionError("EDINET 스캔")))
        si = {"jp": {}}
        d._fill_disclosures_fallback("7203.T", si)
        assert "disclosures" not in si["jp"], si

    def test_enrichment_calls_the_fallback(self, monkeypatch):
        """배선 — 헬퍼만 재면 호출을 떼는 변형을 못 잡는다(#20)."""
        import ast
        import inspect

        import bot.dashboard as d
        tree = ast.parse(inspect.getsource(d._ensure_detail_enrichment))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and getattr(n.func, "id", "") == "_fill_disclosures_fallback"]
        assert len(calls) == 1, "공시 폴백이 상세 보강에서 빠졌다"


# ── ③ 조건부 스크리너 Phase 2 캡 ────────────────────────────────────────
# 사전필터 통과가 200개를 넘으면 **dict 순서(=코드 순)** 앞 200개만 yfinance 로
# 확인하고 나머지는 말없이 버렸다 — 결과 머리는 `N종목 / 전체` 라 빠진 사실이 안
# 보였다(#66 비용 최적화가 조용히 커버리지를 깎는다 · #45). 기술지표 단계(Phase 3)는
# 이미 '시총 상위 캡' 을 쓰고 고지하므로 같은 규약으로 맞춘다(#38).

class TestScreenerPhase2Cap:
    def _run(self, monkeypatch, n):
        from bot import stock_screener as ss
        # 코드 순으로 앞쪽일수록 시총이 **작다** — 옛 판은 큰 회사를 버린다
        bulk = {f"{i:06d}": {"종가": 1000, "시가총액": float(i), "종목명": f"c{i}"}
                for i in range(1, n + 1)}
        monkeypatch.setattr(ss, "_fetch_kr_bulk", lambda: bulk)
        monkeypatch.setattr(ss, "_get_kosdaq_codes", lambda: set())
        monkeypatch.setattr(ss, "_resolve_kr_names", lambda codes: {})
        asked = []

        def _batch(tickers, fields, **kw):
            asked.extend(tickers)
            return {tk: {"returnOnEquity": 0.2} for tk in tickers}

        monkeypatch.setattr(ss, "_fetch_yfinance_batch", _batch)
        res = ss._screen_kr(ss.parse_conditions("ROE>10"))
        return res, asked

    def test_cap_keeps_the_largest_and_says_so(self, monkeypatch):
        res, asked = self._run(monkeypatch, 250)
        cap = 200
        assert len(asked) == cap, len(asked)
        assert f"{250:06d}.KS" in asked and f"{1:06d}.KS" not in asked, asked[:3]
        assert "250" in res.note and str(cap) in res.note, res.note
        assert len(res.hits) == cap

    def test_no_note_when_nothing_was_cut(self, monkeypatch):
        res, asked = self._run(monkeypatch, 30)
        assert len(asked) == 30 and res.note == "", res.note


# ── ④ 최대주주 표 머리 'N명' ───────────────────────────────────────────
# 머리가 `len(shareholders)` 라 DART 원문의 '계' 합계행(당기·전기 둘)까지 사람으로
# 셌고, 본문은 `[:20]` 에서 잘렸는데 그 사실을 말하지 않았다 — 표에 18명이 보이는데
# 머리는 '20명' 이었다(#45 총계와 소계가 다른 모집단 · #43).

class TestMajorHoldersHeaderCount:
    def _rows(self, n_people):
        rows = [{"name": f"주주{i}", "relation": "특수관계인", "shares": 100 + i,
                 "pct": 1.0} for i in range(n_people)]
        rows += [{"name": "계", "relation": "", "shares": 9999, "pct": 30.0},
                 {"name": "계", "relation": "", "shares": 0, "pct": 0.0}]
        return rows

    def test_total_rows_are_not_counted_as_people(self):
        import bot.dashboard as d
        html = d._major_holders_table(self._rows(3))
        head = html.split("</div>", 1)[0]
        assert "3명" in head and "5명" not in head, head
        # 값 있는 '계' 행은 그대로 보이고, 값 없는 전기 '계' 는 빠진다(옛 규칙 유지)
        assert html.count("<td>계</td>") == 1, html

    def test_truncation_is_said(self):
        import bot.dashboard as d
        html = d._major_holders_table(self._rows(25))
        head = html.split("</div>", 1)[0]
        assert "25명" in head and "상위 20명" in head, head
        assert html.count("<tr><td>주주") == 20, html

    def test_render_uses_the_helper(self):
        import inspect

        import bot.dashboard as d
        src = inspect.getsource(d._render_stock_info_html)
        assert "_major_holders_table(shareholders)" in src


# ── ⑤ trade 봇 백그라운드 태스크 ───────────────────────────────────────
# `asyncio.create_task(...)` 반환값을 버리면 루프는 약한 참조만 들고 있어 실행 도중
# 태스크가 GC 될 수 있다(파이썬 문서 'Important') — 사진 다운로드·워치 DM 이 조용히
# 빠지는 길이었다(ruff RUF006).

class TestTradeBotKeepsBackgroundTasks:
    def test_spawned_task_is_held_until_done(self, monkeypatch):
        import asyncio

        pytest.importorskip("telegram")
        monkeypatch.setenv("TRADE_BOT_TOKEN", "stub")      # import 시점 필수값(형제 테스트와 같다)
        import trade.bot as tb

        async def _main():
            gate = asyncio.Event()

            async def _job():
                await gate.wait()

            t = tb._spawn_bg(_job())
            held = t in tb._BG_TASKS
            gate.set()
            await t
            await asyncio.sleep(0)
            return held, t in tb._BG_TASKS

        held, after = asyncio.run(_main())
        assert held and not after, (held, after)

    def test_no_bare_create_task_in_handlers(self):
        """반환값을 버리는 `create_task` 가 다시 생기지 않게 — 식 문장(Expr)으로 버려진
        호출만 잡는다(대입·`_spawn_bg` 안의 호출은 정상)."""
        import ast
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        bad = []
        for f in ("trade/bot.py", "bot/telegram_bot.py"):
            for n in ast.walk(ast.parse((root / f).read_text(encoding="utf-8"))):
                if (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                        and getattr(n.value.func, "attr", "") == "create_task"):
                    bad.append(f"{f}:{n.lineno}")
        assert not bad, bad


# ── ⑥ COT 게이트 — 도입(2026-07-26) 이후 한 번도 값을 못 냈다 ────────────
# `fetch_cot_net_positions` 가 자기 모듈 `_load_cache(key, ttl_hours=12)` 를 불렀는데
# 그 인자는 `max_age_h` 다 — 데이터셋 id 를 받은 뒤 매번 TypeError 가 나 market_timing
# 의 `except` 가 debug 로 삼켰다(#12·#151). 게다가 `$order ASC` + `$limit 200` 이라 고쳐도
# **가장 오래된** 200주(1990년대)를 받게 돼 있었다 — 현재 포지셔닝이 아니다.

class TestCotGateActuallyFetches:
    def test_signal_uses_the_latest_weeks(self, monkeypatch, tmp_path):
        from bot import cot_gate as cg
        monkeypatch.setattr(cg, "_CACHE_DIR", tmp_path)
        start = date(1990, 1, 2)
        weeks = [(start + timedelta(weeks=i)).isoformat() for i in range(1800)]
        calls = []

        class _R:
            def __init__(self, data):
                self._d = data

            def raise_for_status(self):
                return None

            def json(self):
                return self._d

        def _get(url, params=None, timeout=None):
            calls.append(params)
            if "catalog" in url:
                return _R({"results": [{"resource": {"id": "abcd-1234"}}]})
            rows = [{"report_date_as_yyyy_mm_dd": d + "T00:00:00.000",
                     "noncomm_positions_long_all": str(1000 + i),
                     "noncomm_positions_short_all": "500"}
                    for i, d in enumerate(weeks)]
            desc = params["$order"].endswith("DESC")
            rows = sorted(rows, key=lambda r: r["report_date_as_yyyy_mm_dd"], reverse=desc)
            return _R(rows[: int(params["$limit"])])

        monkeypatch.setattr(cg.requests, "get", _get)
        sig = cg.get_cot_signal("SP500")
        assert sig["as_of"] == weeks[-1], sig          # 가장 최근 주
        assert sig["index"] == 100.0, sig              # 단조 증가 → 최신이 구간 최대
        # 두 번째 호출은 캐시(12h)를 쓴다 — `_load_cache` 가 실제로 돈다
        n = len(calls)
        assert cg.get_cot_signal("SP500")["as_of"] == weeks[-1]
        assert len(calls) == n, calls[n:]


# ── ⑦ DART 구조화 상세 조회 기간 ───────────────────────────────────────
# `_extract_detail_specific` 의 주요사항 엔드포인트 조회가 `date.today()`(서버=UTC)
# 기준 7일 창이었다 — 이 파일에서 유일하게 KST 가 아닌 날짜다(규칙 10a). KST 07~09시
# 접수분은 그날이 창 밖이고, 재추출 백필(#267)이 다시 도는 7일 넘은 카드는 구조화
# 조회가 늘 빈다. 접수번호 앞 8자리가 접수일(DART 규약)이므로 그 날을 묻는다.

class TestDartSpecWindowFollowsReceiptDate:
    def _params(self, monkeypatch, rcept_no):
        import bot.dart_feed as df
        calls = []

        class _R:
            status_code, content, text, headers = 200, b"", "", {}

            def json(self):
                return {"status": "013"}

            def raise_for_status(self):
                return None

        def _get(url, params=None, **k):
            calls.append((url, dict(params or {})))
            return _R()

        monkeypatch.setattr(df.requests, "get", _get)
        df._extract_detail_specific("주요사항보고서(영업양수결정)", rcept_no, "00123456", "k")
        return [p for u, p in calls if u.endswith("bsnInhDecsn.json")][0]

    def test_old_receipt_is_inside_the_window(self, monkeypatch):
        rd = (date.today() - timedelta(days=30)).strftime("%Y%m%d")
        p = self._params(monkeypatch, rd + "000123")
        assert p["bgn_de"] <= rd <= p["end_de"], p

    def test_receipt_date_unknown_falls_back_to_kst_week(self, monkeypatch):
        from datetime import datetime, timezone
        kst = datetime.now(timezone(timedelta(hours=9))).date()
        p = self._params(monkeypatch, "bad")
        assert p["end_de"] == kst.strftime("%Y%m%d"), p
        assert p["bgn_de"] == (kst - timedelta(days=7)).strftime("%Y%m%d"), p


class TestDisclosureFallbackRemembersEmpty:
    def test_empty_answer_is_not_reasked_on_every_view(self, monkeypatch):
        """응답 경로 폴백 — 빈손·실패를 6시간 기억한다(원천이 막히면 화면마다 타임아웃, #303)."""
        import bot.dashboard as d
        import bot.mops_client as mc
        monkeypatch.setattr(d, "_DISC_FALLBACK_EMPTY", {})
        n = []

        class _Cli:
            def get_recent_disclosures(self, *a, **k):
                n.append(1)
                return []

        monkeypatch.setattr(mc, "get_mops", lambda: _Cli())
        for _ in range(3):
            d._fill_disclosures_fallback("2330.TW", {"tw": {}})
        assert len(n) == 1, n
        # 다른 종목은 따로 묻는다(기억이 종목 단위)
        d._fill_disclosures_fallback("2317.TW", {"tw": {}})
        assert len(n) == 2, n
