"""FRED 보드(bot.fred_boards) 순수 로직 회귀 — 지표계산·신호룰·순유동성·점수·렌더.
fetch(FRED I/O)는 graceful 의존이라 제외, 명시 히스토리로 순수 검증."""
import unittest

from bot import fred_boards as fb
from bot.fred_boards_catalog import CPI_SERIES, LIQ_SERIES, PPI_SERIES


def _mk_hist(vals, start_y=2023):
    """[v0, v1, …] → 월간 [(YYYY-MM-01, v)] 오름차순."""
    out = []
    y, m = start_y, 1
    for v in vals:
        out.append((f"{y:04d}-{m:02d}-01", float(v)))
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


class CatalogTests(unittest.TestCase):
    """카탈로그 무결성 — id 유일 + 필수 필드(렌더가 기대하는 계약)."""

    def test_ppi_unique_and_fields(self):
        ids = [s["id"] for s in PPI_SERIES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 72)          # 원본 32 + 확장 15+24 + 페인트·제지
        for s in PPI_SERIES:
            for k in ("id", "name", "cat", "stocks"):
                self.assertTrue(s.get(k), f"{s.get('id')} missing {k}")

    def test_liq_unique_and_fields(self):
        ids = [s["id"] for s in LIQ_SERIES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 37)          # 원본 31 + 확장 8
        for s in LIQ_SERIES:
            self.assertTrue(s.get("id") and s.get("name"))
        # 확장 8종 배선 확인(사용자 2026-07-02 요청분)
        for want in ("WRESBAL", "ECBASSETSW", "VIXCLS", "T10YIE", "TOTBKCR",
                     "BUSLOANS", "IORB", "DEXKOUS"):
            self.assertIn(want, ids)

    def test_ppi_multimarket_stocks(self):
        # 관련주 멀티마켓 확장(사용자: '한국말고 다른 나라도') — US/JP 표기 존재.
        joined = " ".join(s["stocks"] for s in PPI_SERIES)
        for market in ("US:", "JP:", "TW:"):
            self.assertIn(market, joined)


class MetricsTests(unittest.TestCase):
    def test_series_metrics_basic(self):
        # 24개월 단조 증가 100→146(월 +2): YoY=+(24)/122*... 정확값 검증.
        hist = _mk_hist([100 + 2 * i for i in range(24)])
        m = fb.series_metrics(hist)
        self.assertEqual(m["latest"], 146.0)
        self.assertAlmostEqual(m["mom"], (146 - 144) / 144 * 100, places=6)
        self.assertAlmostEqual(m["yoy"], (146 - 122) / 122 * 100, places=6)
        self.assertEqual(m["peak"], 146.0)              # 단조증가 → 고점=최신
        self.assertAlmostEqual(m["from_peak"], 0.0)
        self.assertIsNone(m["recovery"])                # 고점 후 저점 없음

    def test_series_metrics_peak_trough_recovery(self):
        # 상승→고점(120)→급락(90)→반등(100): from_peak<0, recovery>0.
        hist = _mk_hist([100, 105, 110, 115, 120, 110, 100, 90, 92, 95, 98, 100])
        m = fb.series_metrics(hist)
        self.assertEqual(m["peak"], 120.0)
        self.assertLess(m["from_peak"], 0)
        self.assertEqual(m["trough_after_peak"], 90.0)
        self.assertAlmostEqual(m["recovery"], (100 - 90) / 90 * 100, places=6)

    def test_series_metrics_short_none(self):
        self.assertIsNone(fb.series_metrics(_mk_hist([1, 2, 3])))

    def test_momentum_sign_crossing_none(self):
        # 금리커브류(T10Y3M 등) 음수↔양수 교차 시 분수 거듭제곱 = 복소수 →
        # JSON 직렬화 크래시(리뷰 finding). 음수 구간 관여 시 momentum=None.
        # 6개월 전(-0.2, 음수) → 최신(+0.4) 부호 교차: 기하 변화율 불능.
        hist = _mk_hist([-0.5, -0.4, -0.3, -0.2, -0.3, -0.2, -0.1, 0.05,
                         0.1, 0.2, 0.3, 0.4])
        m = fb.series_metrics(hist)
        self.assertIsNone(m["momentum"])
        import json
        json.dumps(m)                                   # 직렬화 가능해야 함

    def test_value_at_eom_anchor(self):
        # 앵커 06-30(월말) → 1개월 전 = 05-31 포함해야(리뷰 finding: day 그대로
        # 쓰면 05-30 컷 → 05-31 누락 → 2개월 변화로 부풀려짐).
        hist = [("2026-0%d-30" % 4, 95.0), ("2026-05-31", 100.0),
                ("2026-06-30", 110.0)] + [
            (f"2025-{m:02d}-28", 80.0) for m in range(6, 13)]
        hist = sorted(hist)
        self.assertEqual(fb._value_at(hist, 1), 100.0)   # 05-31 (95 아님)


class SignalTests(unittest.TestCase):
    def _sig(self, **kw):
        base = {"yoy": 0.0, "m3": 0.0, "from_peak": 0.0, "recovery": None}
        base.update(kw)
        return fb._signal(base)[0]

    def test_thresholds(self):
        self.assertEqual(self._sig(yoy=6, m3=2), "strong")
        self.assertEqual(self._sig(yoy=6, m3=1.0), "moderate")   # 3M 미달 → 중간
        self.assertEqual(self._sig(yoy=-3, m3=-1), "decline")
        self.assertEqual(self._sig(yoy=1, m3=0.3), "mild")
        self.assertEqual(
            self._sig(yoy=-2, m3=0.5, from_peak=-10, recovery=3), "reversal")
        # 반등이지만 고점 근처(-3%)면 reversal 아님
        self.assertNotEqual(
            self._sig(yoy=-2, m3=0.5, from_peak=-3, recovery=3), "reversal")


class LiquidityTests(unittest.TestCase):
    def test_net_liquidity_units(self):
        # FRED 원시 단위: WALCL=M$, **TGA(WTREGEN)=M$**, RRP=B$.
        # ⚠️ 옛 fixture 는 TGA 를 손으로 십억$ 로 바꿔 넣어(800.0) 실제
        # 원시값(800,000)과 달랐다 — 그래서 파이프라인이 1000배 틀린 채로
        # 테스트만 통과했다(실수 #19: 가공한 입력은 버그를 축복한다).
        # 7,000,000M(=7000B) − 800,000M(=800B) − 200B = 6000B.
        walcl = [("2026-01-01", 7_000_000.0)]
        tga = [("2026-01-01", 800_000.0)]
        rrp = [("2026-01-01", 200.0)]
        nl = fb.net_liquidity(walcl, tga, rrp)
        self.assertEqual(nl, [("2026-01-01", 6000.0)])

    def test_net_liquidity_real_values_lock(self):
        # 2026-03 실측 잠금: WALCL 6,628,894M · TGA **832,053M** · RRP 0.332B
        # → ≈5,796.5B (외부 실측 Fed Net Liquidity ~5.8T 와 일치).
        # TGA 를 백만$ 원시값으로 넣는다 — 화면 실측(2026-08-19)에서 표기가
        # `$963.95T` 로 뜬 것이 원시가 백만 단위임을 확정했다(963,950 × 1e9).
        nl = fb.net_liquidity([("2026-03-01", 6_628_894.0)],
                              [("2026-03-01", 832_053.0)],
                              [("2026-03-01", 0.332)])
        self.assertAlmostEqual(nl[0][1], 5796.509, places=2)

    def test_net_liquidity_skips_unmatched(self):
        # TGA/RRP 해당일 이전 값 없으면 그 날짜 skip(부분 시계열 graceful).
        walcl = [("2026-01-01", 7_000_000.0), ("2026-01-08", 7_100_000.0)]
        tga = [("2026-01-05", 800_000.0)]
        rrp = [("2026-01-05", 100.0)]
        nl = fb.net_liquidity(walcl, tga, rrp)
        self.assertEqual([d for d, _ in nl], ["2026-01-08"])

    def test_pct_rank_and_score(self):
        vals = [float(i) for i in range(1, 101)]
        self.assertAlmostEqual(fb._pct_rank(vals, 100.0), 100.0)
        self.assertAlmostEqual(fb._pct_rank(vals, 50.0), 50.0)
        # invert 반영: (80, False)+(80, True→20) 평균 = 50
        s = fb.compute_score({"a": (80.0, False), "b": (80.0, True)})
        self.assertAlmostEqual(s, 50.0)
        self.assertIsNone(fb.compute_score({}))

    def test_window_5y_by_date_not_count(self):
        # '5년 백분위' 는 날짜 기준(리뷰 finding: 관측수 260 고정이면 일간=1년·
        # 월간=전체가 돼 페이지 공식 문구와 어긋남). 일간 8년치 → 창은 최근 5년만.
        pts = []
        for y in range(2018, 2026):
            for m in range(1, 13):
                pts.append((f"{y:04d}-{m:02d}-15", float(y)))
        win = fb._window_5y(pts)
        self.assertEqual(len(win), 12 * 5 + 1)          # 5년치(경계일 포함 61)
        self.assertTrue(all(v >= 2020 for v in win))    # 2020-12-15 이후만
        self.assertEqual(fb._window_5y([]), [])

    def test_verdict_bands(self):
        self.assertIn("풍부", fb.score_verdict(75)[0])
        self.assertIn("완화", fb.score_verdict(55)[0])
        self.assertIn("긴축", fb.score_verdict(35)[0])
        self.assertIn("긴축", fb.score_verdict(10)[0])
        self.assertEqual(fb.score_verdict(None)[0], "—")


class MarginSpreadTests(unittest.TestCase):
    """마진 스프레드(판가 YoY − 원가 YoY, 사용자 2026-07-02 Phase2) — 수학·
    graceful·렌더 계약."""

    def _hist(self, start, monthly_step, n=30, y0=2023):
        vals = [start + monthly_step * i for i in range(n)]
        return _mk_hist(vals, y0)

    def test_spread_math(self):
        # 판가 YoY +12%대 vs 원가 YoY ~0% → 스프레드 양수(개선).
        H = {"PCU324110324110": self._hist(100, 1.0),   # 판가 상승
             "WPU0561": self._hist(100, 0.0)}           # 원가 횡보
        # 나머지 쌍 데이터 없음 → 정유만 나와야(graceful).
        out = fb.margin_spreads(H)
        self.assertEqual(len(out), 1)
        m = out[0]
        self.assertIn("정유", m["label"])
        self.assertGreater(m["spread"], 5)
        self.assertAlmostEqual(m["in_yoy"], 0.0, places=6)

    def test_spread_skips_short_data(self):
        H = {"PCU324110324110": self._hist(100, 1.0, n=10),
             "WPU0561": self._hist(100, 0.0, n=10)}
        self.assertEqual(fb.margin_spreads(H), [])

    def test_spread_aligns_to_common_month(self):
        # 발표 lag: 원가 시리즈만 한 달 더(급등 200) — 공통월로 잘라야 5월판가−
        # 6월원가 왜곡이 없다(리뷰 finding). 정렬 후 양쪽 flat → 스프레드 0.
        ho = self._hist(100, 0.0, n=24)                  # 판가 flat, ~2024-12
        hi = self._hist(100, 0.0, n=25)                  # 원가 flat + 1달 더
        hi[-1] = (hi[-1][0], 200.0)                      # 마지막 달 급등
        out = fb.margin_spreads({"PCU324110324110": ho, "WPU0561": hi})
        self.assertEqual(len(out), 1)
        self.assertAlmostEqual(out[0]["spread"], 0.0, places=6)   # 급등월 제외됨

    def test_trend_zero_renders_neutral(self):
        # 변화 0 을 '▲ 개선'으로 오표기 금지(리뷰 finding) — '→ 유지'.
        panel = fb._margin_panel([{"label": "x", "out_yoy": 1.0, "in_yoy": 1.0,
                                   "spread": 0.0, "trend3m": 0.0, "stocks": "s"}])
        self.assertIn("→ 유지", panel)
        self.assertNotIn("▲ 개선", panel)   # 설명문 '마진 개선'과 구분(셀 표기만)

    def test_margin_panel_render(self):
        panel = fb._margin_panel([{"label": "정유 (제품−원유)", "out_yoy": 10.0,
                                   "in_yoy": 2.0, "spread": 8.0, "trend3m": 1.5,
                                   "stocks": "S-Oil"}])
        self.assertIn("마진 스프레드", panel)
        self.assertIn("+8.0pp", panel)
        self.assertIn("▲ 개선", panel)
        self.assertEqual(fb._margin_panel([]), "")      # 빈 → 섹션 생략
        # 페이지 통합: margins 전달 시 패널 포함, 미전달 시 미포함.
        self.assertIn("마진 스프레드",
                      fb.render_ppi_page([], [{"label": "x", "out_yoy": 1.0,
                                               "in_yoy": 0.0, "spread": 1.0,
                                               "trend3m": None, "stocks": "s"}]))

    def test_asof_label_shown(self):
        # 데이터 위젯 = 적용시각 라벨 의무(CLAUDE.md 전역 규칙) — 마진 스프레드
        # 도 시리즈개요 표와 동일하게 행마다 '기준 YYYY-MM' 노출(사용자 2026-07-11).
        H = {"PCU324110324110": self._hist(100, 1.0),
             "WPU0561": self._hist(100, 0.0)}
        out = fb.margin_spreads(H)
        self.assertEqual(len(out), 1)
        self.assertRegex(out[0]["asof"], r"^\d{4}-\d{2}$")
        panel = fb._margin_panel(out)
        self.assertIn(f"기준 {out[0]['asof']}", panel)

    def test_asof_missing_graceful(self):
        # 구 호출부(캐시된 dict 등)에 asof 키가 없어도 크래시 없이 em-dash.
        panel = fb._margin_panel([{"label": "x", "out_yoy": 1.0, "in_yoy": 1.0,
                                   "spread": 0.0, "trend3m": 0.0, "stocks": "s"}])
        self.assertIn("기준 —", panel)


class KrPpiTests(unittest.TestCase):
    """한국 PPI(ECOS 404Y014) — 아이템 이름매칭·행 변환·graceful."""

    def test_match_items_exact_then_shortest_code(self):
        from bot import bok_ecos_client as ec
        # 부분일치는 ITEM_CODE 최단(= ECOS 상위 집계) 우선 — 이름이 짧은 세부
        # 품목('반도체제조용기계')이 집계('반도체및전자표시장치', 코드 짧음)를
        # 이기던 최단이름 휴리스틱 오매칭 회귀(리뷰 finding).
        rows = [{"ITEM_NAME": "총지수", "ITEM_CODE": "*AA"},
                {"ITEM_NAME": "반도체및전자표시장치", "ITEM_CODE": "335"},
                {"ITEM_NAME": "반도체제조용기계", "ITEM_CODE": "33512"},
                {"ITEM_NAME": " 화학제품 ", "ITEM_CODE": "C1"}]
        got = ec._match_items(rows, ["총지수", "반도체", "화학", "없는것"])
        self.assertEqual(got["총지수"], "*AA")           # 정확일치
        self.assertEqual(got["반도체"], "335")           # 코드 최단=상위 집계
        self.assertEqual(got["화학"], "C1")              # strip 후 부분일치
        self.assertNotIn("없는것", got)                  # 무매칭 생략

    def test_transient_failure_not_cached_as_missing(self):
        # 일시 fetch 실패는 '_missing'에 박제 금지 → 캐시 subset 불충족으로
        # 다음 실행이 재시도(리뷰 finding: 자정 blip = 하루종일 행 실종).
        import tempfile
        from pathlib import Path
        from unittest import mock
        from bot import bok_ecos_client as ec
        tmp = Path(tempfile.mkdtemp())
        items = {"StatisticItemList": {"row": [
            {"ITEM_NAME": "총지수", "ITEM_CODE": "*AA"}]}}

        def fake_get(url, timeout=0):
            r = mock.Mock()
            if "StatisticItemList" in url:
                r.json.return_value = items
                return r
            raise RuntimeError("blip")                   # StatisticSearch 실패
        with mock.patch.object(ec, "_CACHE_DIR", tmp), \
             mock.patch.dict("os.environ", {"BOK_ECOS_API_KEY": "k"}), \
             mock.patch.object(ec.requests, "get", side_effect=fake_get):
            out = ec.fetch_kr_ppi_history(["총지수"])
        self.assertEqual(out, {})
        import json as _j
        cached = _j.loads(next(tmp.glob("kr_ppi_*.json")).read_text())
        self.assertEqual(cached.get("_missing"), [])     # failed ≠ missing

    def test_load_kr_ppi_rows(self):
        from unittest import mock
        hist = [(f"{y:04d}-{m:02d}-01", 100.0 + (y - 2023) * 12 + m)
                for y in (2023, 2024, 2025) for m in range(1, 13)]
        with mock.patch("bot.bok_ecos_client.fetch_kr_ppi_history",
                        return_value={"총지수": hist}):
            rows = fb._load_kr_ppi()
        self.assertEqual(len(rows), 1)                   # 매칭된 항목만
        self.assertEqual(rows[0]["cat"], "한국 PPI(ECOS)")
        self.assertTrue(rows[0]["id"].startswith("ECOS:"))
        self.assertIn("sig", rows[0])                    # 동일 신호 파이프라인

    def test_load_kr_ppi_graceful(self):
        from unittest import mock
        with mock.patch("bot.bok_ecos_client.fetch_kr_ppi_history",
                        side_effect=RuntimeError("down")):
            self.assertEqual(fb._load_kr_ppi(), [])


class RenderTests(unittest.TestCase):
    def _ppi_row(self):
        hist = _mk_hist([100 + i for i in range(24)])
        m = fb.series_metrics(hist)
        key, label, note = fb._signal(m)
        return {**PPI_SERIES[0], **m, "sig": key, "sig_label": label,
                "note": note, "hist": [(d[:7], v) for d, v in hist]}

    def test_ppi_render_smoke(self):
        html = fb.render_ppi_page([self._ppi_row()])
        self.assertIn("ppi-data", html)
        self.assertIn("PPI", html)
        self.assertIn("KST", html)                     # 적용시각 라벨(규칙 #10b)
        self.assertIn("FRED API", html)                # 소스 라벨
        self.assertNotIn("FRED 데이터 없음", html)

    def test_ppi_render_empty_banner(self):
        # 키 부재/0건 → silent drop 금지: 페이지는 생성 + 원인 배너.
        html = fb.render_ppi_page([])
        self.assertIn("FRED 데이터 없음", html)
        self.assertIn("FRED_API_KEY", html)

    def test_liquidity_render_smoke(self):
        hist = _mk_hist([100 + i for i in range(24)])
        m = fb.series_metrics(hist)
        row = {**LIQ_SERIES[0], **m, "hist": hist}
        html = fb.render_liquidity_page(
            [row], {"net_liq": [("2026-01-01", 6000.0)],
                    "components": {"m2_yoy": 80.0}}, 62.5)
        self.assertIn("liq-data", html)
        self.assertIn("62", html)                      # 점수 표기
        self.assertIn("순유동성", html)
        self.assertIn("5년 트레일링 백분위", html)     # 공식 문서화(투명성)
        self.assertIn("KST", html)
        self.assertIn("M2 YoY", html)                  # 구성요소 한글 라벨(영문키 노출 금지)
        self.assertIn("ℹ️ 사용법", html)               # 첫사용자 가이드(같은 commit 룰)

    def test_chart_resilience_contract(self):
        # (a) Chart.js = 로컬 벤더 파일 참조(CDN 아님 — 오프라인 내성),
        # (b) typeof Chart 가드, (c) 유동성: 표 렌더가 순유동성 차트보다 먼저
        # (CDN/파일 차단 시 표까지 백지 되던 IIFE abort — 리뷰 finding).
        hist = _mk_hist([100 + i for i in range(24)])
        m = fb.series_metrics(hist)
        row = {**LIQ_SERIES[0], **m, "hist": hist}
        html = fb.render_liquidity_page([row], {"net_liq": [("2026-01-01", 1.0)],
                                                "components": {}}, 50.0)
        self.assertIn('src="chart.umd.min.js"', html)
        self.assertNotIn("cdnjs.cloudflare.com", html)
        self.assertIn("typeof Chart==='undefined'", html)
        self.assertLess(html.index("pills();table();"), html.index("nl-chart'),"))
        # PPI 도 로컬 참조 + 가드 + 가이드.
        p = fb.render_ppi_page([])
        self.assertIn('src="chart.umd.min.js"', p)
        self.assertIn("typeof Chart==='undefined'", p)
        self.assertIn("ℹ️ 사용법", p)

    def test_liquidity_unit_map_contract(self):
        # fv() 단위 스케일링 계약 — 원시 FRED 단위 맵 + 카탈로그 교정(리뷰:
        # WALCL 'M USD' 6,628,894 를 '6.62M' 으로 내던 버그 / WTREGEN 은 B USD).
        hist = _mk_hist([100 + i for i in range(24)])
        m = fb.series_metrics(hist)
        row = {**LIQ_SERIES[0], **m, "hist": hist}
        html = fb.render_liquidity_page([row], {"net_liq": [], "components": {}}, None)
        self.assertIn("'M USD':[1e6,'$']", html)
        self.assertIn("'B USD':[1e9,'$']", html)
        self.assertIn("'100M JPY':[1e8,'¥']", html)
        wt = next(s for s in LIQ_SERIES if s["id"] == "WTREGEN")
        bm = next(s for s in LIQ_SERIES if s["id"] == "BOGMBASE")
        wr = next(s for s in LIQ_SERIES if s["id"] == "WRESBAL")
        # ⚠️ WTREGEN 은 **백만$** 다(2026-08-19 교정). 십억$ 로 잡아 화면에
        # `$963.95T`(실제 $963.95B)가 떴고 순유동성도 1000배 어긋났다.
        self.assertEqual(wt["unit"], "M USD")           # FRED 원시(표시변환 아님)
        # ⚠️ BOGMBASE(십억$)·WRESBAL(백만$)는 내가 기억으로 반대로 적었고
        # VM 프로브의 **상식범위 검사**가 잡아냈다(2026-08-19: 본원통화가
        # `$5.49B`, 지준잔고가 `$2,944T` 로 표시). 기준은 기억이 아니라 실측.
        self.assertEqual(bm["unit"], "B USD")
        self.assertEqual(wr["unit"], "M USD")

    def test_time_theme_wired(self):
        # 시간 테마(19~07 KST 다크) — dashboard._THEME_JS 재사용 + 라이트 기본
        # /다크 오버라이드 CSS 변수(사용자 2026-07-02 '우리하는것처럼').
        for html in (fb.render_ppi_page([]),
                     fb.render_liquidity_page([], {}, None)):
            self.assertIn("Asia/Seoul", html)              # 테마 JS(KST 시간판정)
            self.assertIn('data-theme="dark"', html)       # 다크 오버라이드 셀렉터
            self.assertIn("--bg:#f7f8f9", html)            # 라이트 기본 팔레트
            # 테마 스크립트가 <style> 앞(head) — 로드 플래시 방지 계약.
            self.assertLess(html.index("Asia/Seoul"), html.index("<style>"))

    def test_periodic_regen_and_pairs_wired(self):
        # 주기 재생성 태스크 배선(사용자 2026-07-02, 2026-08-20 6h→3h) +
        # 마진쌍 확장 계약. 주기는 **상수**로 옮겼다 — 숫자를 여기 박으면
        # 주기를 바꿀 때마다 테스트가 계약이 아니라 상수를 검사하게 된다.
        src = open("bot/telegram_bot.py", encoding="utf-8").read()
        self.assertIn("_periodic_fred_boards", src)
        self.assertIn("asyncio.sleep(_BOARD_REGEN_HOURS * 3600)", src)
        self.assertIn("to_thread(regenerate_fred_boards)", src)   # 이벤트루프 보호
        self.assertGreaterEqual(len(fb._MARGIN_PAIRS), 17)        # 7 + 2차 10쌍
        keys = {p["key"] for p in fb._MARGIN_PAIRS}
        self.assertEqual(len(keys), len(fb._MARGIN_PAIRS))        # key 유일

    def test_live_fx_overlay_wired(self):
        # 환율 실시간 오버레이(사용자 2026-07-02, 2026-07-14 엔/위안 1차 +
        # 유로·파운드·스위스프랑 2차 확장 — 대만달러는 FRED 미수록 히스토리
        # 없이 추가했다가 사용자 요청으로 제외) — 유동성 페이지가 api/usd<pair>
        # 를 로드 시+5분 주기로 fetch, 대응 FRED 시리즈 최신값만 덮는 계약.
        html = fb.render_liquidity_page([], {}, None)
        self.assertIn("fetch('api/'+p[0])", html)          # 공통 fetch 경로
        pairs = [("usdkrw", "DEXKOUS"), ("usdjpy", "DEXJPUS"),
                 ("usdcny", "DEXCHUS"), ("usdeur", "DEXUSEU"),
                 ("usdgbp", "DEXUSUK"), ("usdchf", "DEXSZUS")]
        for pair, series_id in pairs:
            self.assertIn(f"'{pair}','{series_id}'", html)
            self.assertIn(series_id, html)
        self.assertIn("setInterval(liveFx,300000)", html)
        self.assertNotIn("usdtwd", html)     # 대만달러 제외(사용자 2026-07-14)
        # 서버 라우트·핸들러 배선(E2E grep — 헬퍼만 만들고 미배선 방지).
        srv = open("bot/dashboard_server.py", encoding="utf-8").read()
        self.assertIn("_handle_fx_api", srv)
        self.assertIn("fetch_kr_fx", srv)
        self.assertIn("fetch_world_fx", srv)
        for pair, _ in pairs:
            self.assertIn(f'"{pair}"', srv)
        self.assertNotIn('"usdtwd"', srv)

    def test_payload_script_safe(self):
        # '<' escape(</script> 조기 종료 차단) — valuechain 패턴 동일 계약.
        row = self._ppi_row()
        row["stocks"] = "위험한 <script> 문자열"
        html = fb.render_ppi_page([row])
        import re
        m = re.search(r'<script id="ppi-data"[^>]*>(.*?)</script>', html, re.S)
        self.assertNotIn("<script>", m.group(1))


class DiscontinuedSweepTests(unittest.TestCase):
    """FRED 중단 시리즈 전수 검토(사용자 2026-07-04): 대체/삭제 + stale 가드
    + 금리 %p + 월간 다운샘플. 삭제 근거: OECD MEI 중단(2023-11, M3 대체계열
    MABMM301 도 동일 중단) — BOJ/ECB 총자산이 해당국 유동성 현행 커버."""

    def test_catalog_dead_series_removed(self):
        ids = {s["id"] for s in LIQ_SERIES}
        for dead in ("MANMM101JPM189S", "MANMM101EZM189S", "MANMM101KRM189S",
                     "INTDSRKRM193N", "INTDSRCNM193N"):
            self.assertNotIn(dead, ids)
        # 39 −CNM2 +플래그십 8(2026-07-05) +환율 3(유로·파운드·스위스프랑, 2026-07-14
        # — 대만달러는 FRED 미수록 히스토리 없이 추가했다가 사용자 요청으로 제외)
        # +5(리서치 에이전트 4차 확장, 2026-07-24 — China M2 는 AK:CNM2 재발
        # 리스크로 제외)
        # 2026-08-20: FDHBFIN 제거(원천 공표 ~170일 지연 → 화면에 늘
        # 반년+ 옛값). 54 → 53.
        # 2026-08-20 +CBETHUSD(이더리움 — 사용자 'BTC 밑에 같은 형식으로')
        # 2026-10-23 +9(OECD CLI 3 · OECD 장기금리 2 · PortWatch 해협 4 —
        # 외부 레포 OpenBB 검토 ④, `bot/global_sources.py`). 54 → 63.
        self.assertEqual(len(LIQ_SERIES), 62)   # 2026-11-12 TRESEGCNM052N 제거 63 → 62

    def test_catalog_alt_sources_wired(self):
        srcs = {s["id"]: s.get("src") for s in LIQ_SERIES if s.get("src")}
        self.assertEqual(srcs, {"ECOS:M2": "ecos:m2",
                                "ECOS:BASE": "ecos:base_rate",
                                "AK:LPR1Y": "ak:lpr1y",
                                # AK:CNM2 는 라이브에서 12개월+ stale 판정
                                # (라벨/소스 원인 미상) → 삭제(2026-07-04).
                                # 2026-07-24 재검토에서도 재발 리스크 미해소로
                                # 재등재 보류(LiqExpansion20260724Tests 참조)
                                "ECOS:KR10Y": "ecos:kr10y",
                                "ECOS:FXRESERVE": "ecos:fx_reserve",
                                # 2026-10-23 OECD 직접·IMF PortWatch(④)
                                "OECD:CLI:G20": "oecd:cli:G20",
                                "OECD:CLI:KOR": "oecd:cli:KOR",
                                "OECD:CLI:USA": "oecd:cli:USA",
                                "OECD:LTR:JPN": "oecd:lt_rate:JPN",
                                "OECD:LTR:DEU": "oecd:lt_rate:DEU",
                                "PW:HORMUZ": "pw:chokepoint6",
                                "PW:MALACCA": "pw:chokepoint5",
                                "PW:KOREA": "pw:chokepoint12",
                                "PW:BABELMANDEB": "pw:chokepoint4"})
        # 대체 소스 함수 실재(배선 E2E)
        from bot import bok_ecos_client, akshare_client
        self.assertIn("m2", bok_ecos_client._SERIES)
        self.assertTrue(callable(akshare_client.lpr_1y_history))

    def test_monthly_downsample(self):
        # 월별 마지막 관측 + 날짜는 day-01 정규화(리뷰 2026-07-04 Major #1 —
        # 월말 날짜를 그대로 두면 _value_at 날짜컷이 매달 한 달씩 건너뜀).
        daily = [("2026-05-01", 1.0), ("2026-05-30", 1.1),
                 ("2026-06-15", 1.2), ("2026-06-30", 1.3)]
        self.assertEqual(fb._monthly(daily),
                         [("2026-05-01", 1.1), ("2026-06-01", 1.3)])
        monthly = [(f"2026-0{m}-01", float(m)) for m in range(1, 8)]
        self.assertEqual(fb._monthly(monthly), monthly)  # 월간 무변화

    def test_monthly_no_month_skip_on_eom_dates(self):
        # 월말 관측(주간 수요일 패턴 포함)에서 1M 이 두 달 전으로 밀리지
        # 않는지 — 정규화 전엔 06-24 앵커의 1M 이 04-29 를 집던 회귀.
        weekly = []
        import datetime as dt
        d = dt.date(2025, 1, 1)
        while d <= dt.date(2026, 6, 24):
            if d.weekday() == 2:                      # 수요일
                weekly.append((d.isoformat(), float(d.month)))
            d += dt.timedelta(days=1)
        m = fb.series_metrics(fb._monthly(weekly))
        # 앵커 2026-06 → 1M 전 = 2026-05 관측(값 5.0). mom = (6-5)/5 = +20%
        self.assertAlmostEqual(m["mom"], 20.0, places=1)

    def test_rate_deltas_unit_gate(self):
        # is_rate 라도 unit != '%' (DXY·M2V·NFCI 등 지수/비율)면 %p 미적용
        # (리뷰 2026-07-04 Major #2) — _load_liq 게이트 계약(소스 검사).
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        self.assertIn("s.get(\"is_rate\") and s.get(\"unit\") == \"%\"", src)

    def test_rate_deltas_pp(self):
        mh = [(f"2025-{m:02d}-01", 2.15) for m in range(1, 13)] + [("2026-01-01", 2.40)]
        m = fb.series_metrics(mh)
        fb._rate_deltas(m, mh)
        self.assertEqual(m["mom"], 0.25)
        self.assertEqual(m["yoy"], 0.25)   # 11.6% 가 아니라 +0.25%p
        self.assertTrue(m["rate_delta"])

    def test_mark_stale(self):
        r = {"latest_date": "2023-10"}
        fb._mark_stale(r)
        self.assertTrue(r.get("stale"))
        # ⚠️ 최근 달은 **시계에서 파생** — 리터럴 "2026-06" 은 2026-12 에 6개월이
        # 되어 낡음으로 뒤집혔다(시한폭탄, #249·#425).
        import datetime as _dt
        _prev = _dt.date.today().replace(day=1) - _dt.timedelta(days=1)
        r2 = {"latest_date": _prev.strftime("%Y-%m")}
        fb._mark_stale(r2)
        self.assertNotIn("stale", r2)
        r3 = {"latest_date": "실시간"}
        fb._mark_stale(r3)          # 파싱 불가 graceful
        self.assertNotIn("stale", r3)

    def test_mark_stale_quarterly_freq_doubles_threshold(self):
        # 사용자 2026-07-24 '⚠️지연 왜 뜨는지' — M2V/M1V(GDP 기반)·FDHBFIN
        # (재무부 TIC)처럼 분기 공표+보고지연이 정상인 시리즈에 월간 6개월
        # 임계값을 그대로 적용하면 매 분기 절반가량 오탐 지연배지가 뜨던 버그.
        # freq='Q' 는 임계값 2배(경고 12개월/제외 24개월).
        # ⚠️ 나이를 **일수**로 만들면 안 된다(2026-08-30 실측 red): 182일은
        # 오늘이 며칠이냐에 따라 5개월도 6개월도 된다 — 2026-08-30 에는
        # 2026-03(5개월)이 나와 '월간 6개월 임계값' 단언이 무너졌다. 계약이
        # **개월**이므로 픽스처도 개월로 되짚는다(#249 날짜 의존 테스트).
        import datetime as _dt
        from zoneinfo import ZoneInfo

        def _ago(n: int) -> str:
            t = _dt.datetime.now(ZoneInfo("Asia/Seoul"))
            y, m = t.year, t.month - n
            while m <= 0:
                y, m = y - 1, m + 12
            return f"{y:04d}-{m:02d}"

        age6, age9, age13 = _ago(6), _ago(9), _ago(13)
        r6 = {"latest_date": age6, "freq": "Q"}
        fb._mark_stale(r6)
        self.assertNotIn("stale", r6)          # 정상 분기 지연(6개월) — 오탐 아님
        r9 = {"latest_date": age9, "freq": "Q"}
        fb._mark_stale(r9)
        self.assertNotIn("stale", r9)          # FDHBFIN 실측 수준(9개월)도 정상
        r13 = {"latest_date": age13, "freq": "Q"}
        fb._mark_stale(r13)
        self.assertTrue(r13.get("stale"))      # 진짜 지연(13개월)은 여전히 감지
        # 월간(freq 없음)은 기존 6개월 임계값 그대로 — 회귀 없음.
        r6_monthly = {"latest_date": age6}
        fb._mark_stale(r6_monthly)
        self.assertTrue(r6_monthly.get("stale"))

    def test_drop_after_months_quarterly_doubled(self):
        self.assertEqual(fb._drop_after_months({"freq": "Q"}), 24)
        self.assertEqual(fb._drop_after_months({}), 12)

    def test_liq_quarterly_series_tagged(self):
        # M2V·M1V(GDP/M2·M1, 분기) — 카탈로그 freq 태깅 실재 확인(위 임계값
        # 배가 로직이 실제로 적용될 대상). FDHBFIN 은 2026-08-20 제거
        # (원천 공표 ~170일 지연 → 화면에 늘 반년+ 옛값, 사용자 요청).
        for want in ("M2V", "M1V"):
            s = next(x for x in LIQ_SERIES if x["id"] == want)
            self.assertEqual(s.get("freq"), "Q", f"{want} missing freq='Q'")

    def test_alt_history_normalizes(self):
        from bot import bok_ecos_client as bec
        orig = bec.fetch_series_points
        bec.fetch_series_points = lambda key, lookback_days=None: [("202605", 3000.0)]
        try:
            self.assertEqual(fb._alt_history("ecos:m2"), [("2026-05-01", 3000.0)])
        finally:
            bec.fetch_series_points = orig
        self.assertEqual(fb._alt_history("unknown:x"), [])

    def test_render_stale_badge_and_pp(self):
        row = {"id": "X", "name": "t", "category": "기준금리", "unit": "%",
               "is_rate": True, "latest": 2.4, "latest_date": "2023-10",
               "mom": 0.25, "m3": 0.25, "m6": 0.25, "yoy": 0.25, "total": 1.0,
               "peak": 2.4, "peak_date": "2026-01", "from_peak": 0.0,
               "trough_after_peak": None, "recovery": None, "momentum": None,
               "rate_delta": True, "stale": True, "hist": [["2023-10-01", 2.4]]}
        html = fb.render_liquidity_page([row], {}, None)
        self.assertIn("function pcd(r,v,dg)", html)
        self.assertIn("%p", html)
        self.assertIn("⚠️지연", html)
        self.assertIn(".stale{", html)
        self.assertIn("한국은행 ECOS", html)   # 소스 라벨(가이드·헤더)
        # 행→페이로드 배선(리뷰 Minor #4 — 위 리터럴은 정적 JS 라 항상 존재,
        # 서버가 플래그를 실제로 싣는지는 JSON 에서 확인).
        import re
        mjs = re.search(r'<script id="liq-data"[^>]*>(.*?)</script>', html, re.S)
        self.assertIn('"stale": true', mjs.group(1))
        self.assertIn('"rate_delta": true', mjs.group(1))


if __name__ == "__main__":
    unittest.main()


class EcosM2NameResolutionTests(unittest.TestCase):
    """한국 M2 아이템 이름해석(2026-07-04 라이브 fix) — 하드코딩 BBHA00 이
    INFO-200(데이터 없음)이라 KR PPI 와 같은 StatisticItemList 런타임 매칭 +
    말잔(101Y003) 표 폴백으로 전환. 코드 하드코딩 재발 방지 계약."""

    def test_m2_config_uses_name_resolution(self):
        from bot import bok_ecos_client as bec
        cfg = bec._SERIES["m2"]
        self.assertEqual(cfg.get("item_name"), "M2")
        self.assertNotIn("item", cfg)              # 코드 하드코딩 금지
        # 현행 신계열(1.1장) 표 — 구계열 101Y00x(1.7장, ~2004 종료) 금지
        # (VM TableList 확인 2026-07-04).
        self.assertEqual(cfg["table"], "161Y006")
        self.assertIn("161Y005", cfg.get("alt_tables", []))
        self.assertFalse(any(t.startswith("101Y") for t in
                             [cfg["table"]] + cfg.get("alt_tables", [])))

    def test_item_list_table_param(self):
        # _fetch_item_list 가 table 인자화(KR PPI 기본값 유지) — 소스 계약.
        import inspect
        from bot import bok_ecos_client as bec
        sig = inspect.signature(bec._fetch_item_list)
        self.assertEqual(sig.parameters["table"].default, bec._KR_PPI_TABLE)

    def test_match_items_exact_over_variant(self):
        from bot import bok_ecos_client as bec
        rows = [{"ITEM_NAME": "M2(계절조정)", "ITEM_CODE": "XZZ999"},
                {"ITEM_NAME": "M2", "ITEM_CODE": "ABC100"}]
        self.assertEqual(bec._match_items(rows, ["M2"]), {"M2": "ABC100"})

    def test_filter_series_items_blocks_legacy(self):
        # 실사례(2026-07-04): 101Y004 'M2' 가 A/M/Q 로 존재하나 전부 END 2004
        # (구계열) — 주기 일치 + 신선 END_TIME 만 통과.
        from bot.bok_ecos_client import _filter_series_items
        rows = [
            {"ITEM_CODE": "BBHA00", "CYCLE": "A", "END_TIME": "2003"},
            {"ITEM_CODE": "BBHA00", "CYCLE": "M", "END_TIME": "200409"},
            {"ITEM_CODE": "NEW100", "CYCLE": "M", "END_TIME": "202605"},
            {"ITEM_CODE": "QQQ", "CYCLE": "Q", "END_TIME": "2026Q1"},
            {"ITEM_CODE": "BAD", "CYCLE": "M", "END_TIME": ""},
        ]
        out = _filter_series_items(rows, "M", "202506")
        self.assertEqual([r["ITEM_CODE"] for r in out], ["NEW100"])

    def test_dead_missile_ppi_removed(self):
        # PCU336414336414 — FRED 400(미존재), BLS 미발행 확인(2026-07-04) →
        # 삭제(항공우주 상위그룹 PCU3364133641 이 커버). 사용자 '없는건 삭제'.
        self.assertFalse(any(s["id"] == "PCU336414336414" for s in PPI_SERIES))
        # +발굴 3차 14(2026-07-05) +4차 10(2026-07-24) +5차 29(2026-12-06 전자·식품·서비스·소매 마진)
        self.assertEqual(len(PPI_SERIES), 134)

    def test_stale_drop_and_note(self):
        # 12개월+ 미갱신 = 목록 자동 제외 + 하단 제외 안내(사용자 2026-07-04
        # '중단된거는 삭제'). 6~12개월 = ⚠️지연 배지(조기경고).
        self.assertEqual(fb._DROP_AFTER_MONTHS, 12)
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        self.assertIn("_dropped_note", src)
        self.assertEqual(src.count("age is not None and age >= _drop_after_months("), 3)  # PPI+CPI+LIQ
        # 화면 코멘트는 제거(사용자 2026-07-04) — journal 경고가 가시성 담당.
        html = fb.render_ppi_page([], [], dropped=["Small Arms Ammunition Mfg (PCU332992332992)"])
        self.assertNotIn("소스 중단(12개월+ 미갱신)", html)
        self.assertNotIn("PCU332992332992", html)
        # 지연 배지 경계: 6개월+ True / 미만 없음
        import datetime as _dt
        from zoneinfo import ZoneInfo
        now = _dt.datetime.now(ZoneInfo("Asia/Seoul"))
        old = (now - _dt.timedelta(days=200)).strftime("%Y-%m")
        fresh = (now - _dt.timedelta(days=60)).strftime("%Y-%m")
        r1, r2 = {"latest_date": old}, {"latest_date": fresh}
        fb._mark_stale(r1); fb._mark_stale(r2)
        self.assertTrue(r1.get("stale"))
        self.assertNotIn("stale", r2)

    def test_verified_additions_20260704(self):
        # 검증 에이전트 통과 신규 4종(방산전자·농기계 P-variant·원료의약품·
        # 창고물류) + 중복 카테고리('Construction & Infra') 통합 계약.
        ids = {s["id"] for s in PPI_SERIES}
        for want in ("PCU334511334511", "PCU333111333111P",
                     "PCU325411325411", "PCU493110493110"):
            self.assertIn(want, ids)
        self.assertNotIn("PCU336992336992", ids)   # FRED 미존재 — 미등재
        # 탄약 2종 = BLS 2025-06 중단 확정 → 물리 삭제(런타임 제외와 별개)
        self.assertNotIn("PCU332992332992", ids)
        self.assertNotIn("PCU332993332993", ids)
        # PCU334220334220(통신장비)은 중단 '미확정' — 카탈로그 유지, 런타임
        # 자동제외 가드가 판정(죽었으면 제외 목록 표기)
        cats = {s["cat"] for s in PPI_SERIES}
        self.assertNotIn("Construction & Infra", cats)   # 중복 필 통합
        from collections import Counter
        dup = [k for k, v in Counter(s["id"] for s in PPI_SERIES).items() if v > 1]
        self.assertEqual(dup, [])

    def test_review_fixes_20260704b(self):
        # 리뷰 fix 고정: ① KR PPI 포함 통합 drop 패스 ② FRED 삭제(빈 hist)도
        # 제외 목록 표기 ③ Q 포맷 END_TIME 정규화 ④ CN M2 발표일 시프트.
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        assert "rows += _load_kr_ppi()" in src
        # 통합 패스가 병합 '뒤'에 있는지 — KR 행 우회 갭 재발 방지
        assert src.index("rows += _load_kr_ppi()") < src.index(
            "age is not None and age >= _drop_after_months(")
        assert src.count("— 데이터 없음") >= 2          # PPI+LIQ 양쪽
        from bot.bok_ecos_client import _filter_series_items
        rows = [{"ITEM_CODE": "Q1", "CYCLE": "Q", "END_TIME": "2026Q2"},
                {"ITEM_CODE": "Q2", "CYCLE": "Q", "END_TIME": "2004Q3"}]
        self.assertEqual(
            [r["ITEM_CODE"] for r in _filter_series_items(rows, "Q", "202506")],
            ["Q1"])
        # (구 CN M2 발표월 보정 계약은 AK:CNM2 삭제와 함께 제거, 2026-07-04)


class LiqExpansion20260705Tests(unittest.TestCase):
    """유동성 확장 2차(사용자 '더 추가') — Fed 원천 플래그십 8종 + CNM2 삭제
    + 제외 코멘트 배너 제거(journal 로그만)."""

    def test_flagship_additions(self):
        ids = {s["id"] for s in LIQ_SERIES}
        for w in ("DGS30", "DEXJPUS", "DEXCHUS", "CBBTCUSD",
                  "WLCFLPCL", "COMPOUT", "DPSACBW027SBOG", "RMFSL"):
            self.assertIn(w, ids)
        self.assertNotIn("AK:CNM2", ids)     # stale 판정 → 삭제(2026-07-04)
        dgs30 = next(s for s in LIQ_SERIES if s["id"] == "DGS30")
        self.assertTrue(dgs30["is_rate"])    # %p 표기 대상
        fx = next(s for s in LIQ_SERIES if s["id"] == "DEXJPUS")
        self.assertFalse(fx["is_rate"])      # 환율 레벨은 %변화 유지

    def test_dropped_note_removed(self):
        self.assertEqual(fb._dropped_note(["X (Y)"]), "")   # 화면 코멘트 없음
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        self.assertIn("소스 중단 제외", src)                # journal 경고는 유지

    def test_second_batch_verified_additions(self):
        # 2차 확장(2026-07-05) — 웹 교차검증 'current' 확정분만. 탈락:
        # 광케이블 335921(2025-06 중단)·아연(시리즈 없음)·택배 492110(중단
        # 의심)·무선 517312(FRED 미존재 — WPU3721 상품지수로 대체).
        ids = {s["id"] for s in PPI_SERIES}
        for w in ("PCU336411336411", "PCU481112481112", "PCU482111482111",
                  "WPU0543", "WPU1012", "PCU5182105182105", "WPU3721"):
            self.assertIn(w, ids)
        for dead in ("PCU335921335921", "PCU492110492110", "PCU517312517312"):
            self.assertNotIn(dead, ids)

    def test_third_batch_discovered_additions(self):
        # 발굴 3차(2026-07-05) — 4렌즈 스캔, 2026 관측 증거 있는 것만 14종.
        # 탄약(PCU332992332992)은 에이전트가 '현행'이라 봤으나 **우리 라이브
        # 실측(2025-06 stale)이 반대 증거 → 실측 우선 재등재 금지**.
        ids = {s["id"] for s in PPI_SERIES}
        for w in ("PCU3339233339233", "PCU33323332", "PCU325212325212",
                  "PCU326199326199A", "PCU3352233522", "WPU1178", "WPU102406",
                  "WPU057203", "WPU057303", "PCU22121022121012",
                  "PCU622110622110", "PCU541330541330", "PCU541810541810",
                  "PCU523110523110201"):
            self.assertIn(w, ids)
        self.assertNotIn("PCU332992332992", ids)
        self.assertNotIn("PCU5221105221101", ids)   # 은행 sub — Medium 보류


class FxExpansion20260714Tests(unittest.TestCase):
    """환율 2차 확장(사용자 '대만달러, 유로, 파운드, 스위스프랑도 추가... 네이버
    실시간으로') — FRED 3종(DEXUSEU/DEXUSUK/DEXSZUS). 대만은 FRED 미수록이라
    naver_fx_latest 전용 최소 row 로 추가했으나, 사용자 '대만달러없으면 이건
    그냥 없애줘' 요청으로 제외(naver_fx_latest 메커니즘 자체도 함께 제거 —
    다른 통화가 재사용할 때까지 죽은 코드 유지 안 함)."""

    def test_new_currencies_present(self):
        ids = {s["id"] for s in LIQ_SERIES}
        for w in ("DEXUSEU", "DEXUSUK", "DEXSZUS"):
            self.assertIn(w, ids)
            s = next(x for x in LIQ_SERIES if x["id"] == w)
            self.assertEqual(s["category"], "환율")
            self.assertFalse(s["is_rate"])
        self.assertNotIn("USDTWD", ids)

    def test_naver_fx_latest_mechanism_removed(self):
        # 대만달러 제외와 함께 naver_fx_latest 라우팅 자체도 제거(미사용 코드
        # 방치 금지) — _load_liq 는 원래의 단순 FRED/_alt_history 경로만.
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        self.assertNotIn("naver_fx_latest", src)
        self.assertNotIn("_naver_fx_latest_row", src)


class MarginPpiLiqExpansion20260724Tests(unittest.TestCase):
    """4차 확장(사용자 2026-07-24 '마진스프레드/PPI/유동성 다 업데이트지속되는거면
    모두 적용') — 3개 리서치 에이전트 검증분: 마진쌍 10 + PPI 10 + 유동성 5.
    China M2(AKShare)는 후보였으나 동일 접근(AK:CNM2)이 2026-07-04 라이브에서
    이미 한 번 원인불명 stale 로 삭제된 이력이 있어 재검증 없이 재등재하지
    않음(⛔ 과거 실수 반복 금지)."""

    def test_margin_pairs_third_batch(self):
        from bot.fred_boards import _MARGIN_PAIRS
        # 17 + 3차 10쌍 = 27, 이후 확장(2026-12-21 4차 20쌍)은 아래 테스트가 따로 고정한다 —
        # 정확한 개수를 박으면 확장마다 무관한 빨간불이다(#67).
        self.assertGreaterEqual(len(_MARGIN_PAIRS), 27)
        keys = {p["key"] for p in _MARGIN_PAIRS}
        self.assertEqual(len(keys), len(_MARGIN_PAIRS))   # key 유일
        for want in ("semis", "aluminum", "aerospace", "gasutil", "cosmetics",
                     "pharma", "apparel", "dairy", "telecom_eq", "glass"):
            self.assertIn(want, keys)

    def test_ppi_fourth_batch_ids(self):
        ids = {s["id"] for s in PPI_SERIES}
        for want in ("PCU3344133344131", "PCU313313", "PCU21222122",
                     "PCU21212121", "PCU339920339920", "PCU312230312230",
                     "PCU311615311615", "PCU311511311511",
                     "PCU312140312140P", "PCU3372133721"):
            self.assertIn(want, ids)
        cats = {s["cat"] for s in PPI_SERIES}
        for want in ("Textile & Apparel", "Mining & Resources",
                     "Tobacco & Beverage", "Furniture & Home"):
            self.assertIn(want, cats)

    def test_liq_fourth_batch_ids_and_wiring(self):
        ids = {s["id"] for s in LIQ_SERIES}
        for want in ("EFFR", "ECOS:FXRESERVE", "ANFCI"):
            self.assertIn(want, ids)
        # 2026-11-12 제거 — FRED 사본이 5개월 뒤처짐(카탈로그 주석).
        self.assertNotIn("TRESEGCNM052N", ids)
        # 2026-08-20 제거 — 되살리려면 카탈로그 주석의 사유를 먼저 볼 것.
        self.assertNotIn("FDHBFIN", ids)
        self.assertNotIn("AK:CNM2", ids)   # 재검증 없이 재등재 금지(위 독스트링)
        fxr = next(s for s in LIQ_SERIES if s["id"] == "ECOS:FXRESERVE")
        self.assertEqual(fxr["src"], "ecos:fx_reserve")
        # fx_reserve 는 bok_ecos_client 에 2026-06-23 부터 정의돼 있었으나
        # 미배선 상태였던 소스 — _SERIES 실재 + _alt_history 배선 둘 다 확인.
        from bot import bok_ecos_client
        self.assertIn("fx_reserve", bok_ecos_client._SERIES)

    def test_alt_history_fx_reserve_wired(self):
        from bot import fred_boards as fb
        from bot import bok_ecos_client as bec
        orig = bec.fetch_series_points
        bec.fetch_series_points = lambda key, lookback_days=None: (
            [("202606", 4321.0)] if key == "fx_reserve" else [])
        try:
            self.assertEqual(fb._alt_history("ecos:fx_reserve"),
                             [("2026-06-01", 4321.0)])
        finally:
            bec.fetch_series_points = orig


class CpiBoardTests(unittest.TestCase):
    """CPI 보드(cpi.html, 사용자 2026-07-24 'PPI 처럼 CPI 도') — PPI 와 동일
    인프라(신호·staleness·차트) 재사용 계약. 마진 스프레드 패널은 CPI 에
    대응 개념 없어 render_cpi_page 에 없음(의도적, 누락 아님)."""

    def test_catalog_fields(self):
        ids = [s["id"] for s in CPI_SERIES]
        self.assertEqual(len(ids), len(set(ids)))
        # 1차 40(2026-07-24) + 2차 감사 12종 − CUSR0000SETE
        # (자동차보험 CPI — FRED 가 400 을 주는 죽은 시리즈, 2026-08-20 제거)
        # + 3차 23종(2026-12-06 "CPI 에 전자제품 … 더 추가할 수 있는 건 더" — 전부 fredgraph 실측)
        self.assertEqual(len(ids), 74)
        for s in CPI_SERIES:
            for k in ("id", "name", "cat", "stocks"):
                self.assertTrue(s.get(k), f"{s.get('id')} missing {k}")
        for want in ("CPIAUCSL", "CPILFESL", "STICKCPIM157SFRBATL",
                     "CUSR0000SAH1", "CPIMEDSL", "CUSR0000SETG01"):
            self.assertIn(want, ids)
        # 2차 감사(2026-07-24, 사용자 'PPI 처럼 최대한 반영') 추가분 — 신발·
        # 아동복·자동차부품·상하수도·영상음향·케이블·IT·완구·교육보육·펫푸드.
        for want in ("CUSR0000SEAE", "CUSR0000SEAF", "CUSR0000SAA1",
                     "CUSR0000SAA2", "CUSR0000SETC", "CUSR0000SEHG",
                     "CUSR0000SERA", "CUSR0000SERA02", "CUSR0000SEEE",
                     "CUSR0000SERE01", "CUSR0000SEEB", "CUSR0000SS61031"):
            self.assertIn(want, ids)
        # 분기 실질임금 시리즈는 월간 파이프라인과 주기 안 맞아 이번 배치엔
        # 의도적으로 제외(에이전트 권고 — 별도 콜아웃 카드 후보).
        self.assertNotIn("LES1252881600Q", ids)
        # 감사에서 확인 불가로 스킵된 후보들(추측 등재 금지 계약).
        for skipped in ("CUSR0000SEAG", "CUSR0000SEHD"):
            self.assertNotIn(skipped, ids)

    def test_load_kr_cpi_rows(self):
        from unittest import mock
        hist = [(f"{y:04d}-{m:02d}-01", 100.0 + (y - 2023) * 12 + m)
                for y in (2023, 2024, 2025) for m in range(1, 13)]
        with mock.patch("bot.bok_ecos_client.fetch_kr_cpi_history",
                        return_value={"총지수": hist}):
            rows = fb._load_kr_cpi()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cat"], "한국 CPI(ECOS)")
        self.assertTrue(rows[0]["id"].startswith("ECOS:"))
        self.assertIn("sig", rows[0])

    def test_load_kr_cpi_graceful(self):
        from unittest import mock
        with mock.patch("bot.bok_ecos_client.fetch_kr_cpi_history",
                        side_effect=RuntimeError("down")):
            self.assertEqual(fb._load_kr_cpi(), [])

    def test_kr_cpi_uses_dedicated_table_not_ppi(self):
        # KR CPI 는 901Y009(cpi_idx 총지수와 같은 표), KR PPI 는 404Y014 —
        # 공용 fetch_kr_price_index_history 로 리팩터링 후에도 두 물가종류가
        # 서로 다른 표/캐시파일을 쓰는지 고정(캐시 충돌 방지 계약).
        from bot import bok_ecos_client as bec
        self.assertEqual(bec._KR_CPI_TABLE, "901Y009")
        self.assertEqual(bec._KR_PPI_TABLE, "404Y014")
        self.assertNotEqual(bec._KR_CPI_TABLE, bec._KR_PPI_TABLE)

    def _cpi_row(self):
        hist = _mk_hist([100 + i for i in range(24)])
        m = fb.series_metrics(hist)
        key, label, note = fb._signal(m)
        return {**CPI_SERIES[0], **m, "sig": key, "sig_label": label,
                "note": note, "hist": [(d[:7], v) for d, v in hist]}

    def test_render_smoke(self):
        html = fb.render_cpi_page([self._cpi_row()])
        self.assertIn("cpi-data", html)
        self.assertIn("CPI", html)
        self.assertIn("KST", html)
        self.assertIn("FRED API", html)
        self.assertNotIn("FRED 데이터 없음", html)
        self.assertNotIn("마진 스프레드", html)   # CPI 대응 개념 없음(의도적)

    def test_render_empty_banner(self):
        html = fb.render_cpi_page([])
        self.assertIn("FRED 데이터 없음", html)
        self.assertIn("FRED_API_KEY", html)

    def test_nav_and_regen_wired(self):
        self.assertIn('href="cpi.html">🛒 CPI</a>', fb._NAV)
        src = open("bot/fred_boards.py", encoding="utf-8").read()
        assert '_publish_page(ARCHIVE_ROOT / "cpi.html"' in src
        assert "_load_cpi()" in src and "render_cpi_page(" in src


class DailyStalenessPrecisionTests20260820(unittest.TestCase):
    """일별 시리즈 지연 배지 무력화 버그(2026-08-20 사용자 질문 중 발각).

    series_metrics 가 월간 다운샘플(_monthly, 01일 정규화) 위에서 돌아
    latest_date 가 'YYYY-MM' 뿐이었고, judge 는 그걸 월말(미래)로 해석 —
    일별 27종은 그 달 안에서 아무리 멈춰도 stale=False 였다."""

    def test_effective_latest_date_by_cadence(self):
        # D/W = raw 관측일, M = 월 표기 유지, 규약 미등록 = 월 표기 유지
        self.assertEqual(
            fb.effective_latest_date("CBBTCUSD", [("2026-08-19", 1.0)], "2026-08"),
            "2026-08-19")
        self.assertEqual(
            fb.effective_latest_date("STLFSI4", [("2026-08-15", 1.0)], "2026-08"),
            "2026-08-15")
        self.assertEqual(
            fb.effective_latest_date("M2SL", [("2026-07-01", 1.0)], "2026-07"),
            "2026-07")
        self.assertEqual(
            fb.effective_latest_date("NOPE", [("2026-08-19", 1.0)], "2026-08"),
            "2026-08")

    def test_load_liq_wires_full_date_for_daily_rows(self):
        """헬퍼 단위테스트는 **배선 제거를 못 잡는다**(#20 — 이 클래스의 첫
        판에서 실측: effective_latest_date 호출을 지워도 전부 green 이었다).
        _load_liq 를 통째로 태워 D 시리즈 행의 latest_date 가 full date 인지
        본다."""
        import re
        import unittest.mock as mock
        from datetime import date, timedelta
        from bot import fred_client

        def fake(series_id, start, ttl_hours=None):
            d0 = date(2024, 6, 1)
            return [((d0 + timedelta(days=i)).isoformat(), 100.0 + i)
                    for i in range(800)]

        with mock.patch.object(fred_client, "fetch_history", side_effect=fake), \
             mock.patch.object(fb, "_alt_history", return_value=[]):
            rows, _, _ = fb._load_liq()
        by_id = {r["id"]: r for r in rows}
        self.assertRegex(by_id["CBBTCUSD"]["latest_date"],
                         r"^\d{4}-\d{2}-\d{2}$",
                         "일별 시리즈 기준일이 월 절삭 — 지연판정 무력화 재발")
        self.assertRegex(by_id["VIXCLS"]["latest_date"], r"^\d{4}-\d{2}-\d{2}$")
        # 월간은 월 표기 유지(물가 보드 표기 규약 보존)
        self.assertRegex(by_id["M2SL"]["latest_date"], r"^\d{4}-\d{2}$")

    def test_daily_freeze_now_flags_stale(self):
        """버그의 재현 시나리오 — BTC 가 그 달 초에 얼면 배지가 떠야 한다."""
        from datetime import date
        from bot.macro_cadence import judge
        today = date(2026, 8, 20)
        fixed = judge("CBBTCUSD", "2026-08-03", today)      # 절삭 전(수정 후)
        self.assertTrue(fixed["stale"], fixed)
        # 문서화: 절삭된 입력('2026-08')이 왜 판정을 무력화했는가 — 월말 해석
        broken = judge("CBBTCUSD", "2026-08", today)
        self.assertFalse(broken["stale"],
                         "월 절삭 입력은 월말로 해석돼 통과한다(버그의 기전)")


class LiveOverlayTests20260820(unittest.TestCase):
    """실시간 오버레이 확장(사용자 2026-08-20 'VIX 나 코인도 환율처럼')."""

    def test_live_source_map_and_currency_guard(self):
        from bot import dashboard_server as ds
        self.assertEqual(set(ds._LIVE_SOURCE),
                         {"vix", "btcusd", "ethusd", "dgs10", "dgs30"})
        # 금리 확장(사용자 2026-08-20 '금리, 코인, 환율 등등 실시간으로') —
        # 야후 국채수익률 지수. 스케일(수익률 vs ×10)은 클라 게이트가 판정.
        self.assertEqual(ds._LIVE_SOURCE["dgs10"], ("yf", "^TNX"))
        self.assertEqual(ds._LIVE_SOURCE["dgs30"], ("yf", "^TYX"))
        # ⚠️ 코인은 yfinance(USD)여야 한다 — 네이버 코인은 업비트 **원화**라
        # FRED CBBTCUSD(USD) 옆에 두면 통화 충돌(#34).
        self.assertEqual(ds._LIVE_SOURCE["btcusd"][0], "yf")
        self.assertEqual(ds._LIVE_SOURCE["ethusd"][0], "yf")
        self.assertEqual(ds._LIVE_SOURCE["vix"], ("nvidx", ".VIX"))

    def test_live_quote_behavior(self):
        import sys as _sys
        import types
        import unittest.mock as mock
        from bot import dashboard_server as ds
        with mock.patch("bot.naver_marketindex.fetch_world_indices",
                        return_value={".VIX": {"close": 16.2, "change": 0.4,
                                               "pct": 2.53}}):
            ds._live_cache.clear()
            q = ds.live_quote("vix")
        self.assertEqual(q["rate"], 16.2)
        self.assertEqual(q["src"], "네이버 실시간")

        class _FI:
            last_price = 69712.5
            previous_close = 69487.6
        fake_yf = types.SimpleNamespace(
            Ticker=lambda code: types.SimpleNamespace(fast_info=_FI()))
        with mock.patch.dict(_sys.modules, {"yfinance": fake_yf}):
            ds._live_cache.clear()
            q = ds.live_quote("btcusd")
        self.assertEqual(q["rate"], 69712.5)
        self.assertEqual(q["src"], "yfinance 실시간")
        # 실패 = {} (클라가 FRED 값 유지)
        with mock.patch("bot.naver_marketindex.fetch_world_indices",
                        side_effect=RuntimeError("down")):
            ds._live_cache.clear()
            self.assertEqual(ds.live_quote("vix"), {})

    def test_every_js_pair_has_a_server_endpoint(self):
        """JS 페어에 endpoint 없는 키가 들어가면 fetch 가 조용히 404 —
        칩이 영원히 안 뜬다(silent 404 는 아무도 못 본다). 렌더된 페이지의
        FXPAIRS 를 파싱해 서버 소스맵과 대조한다(크로스파일 계약)."""
        import re
        from bot import dashboard_server as ds
        html = fb.render_liquidity_page([], {}, None)
        m = re.search(r"var FXPAIRS=\[(.*?)\];", html, re.S)
        self.assertIsNotNone(m, "FXPAIRS 미발견")
        # (?:,1)? — 수익률 행은 3원소(['dgs10','DGS10',1]). 2원소 패턴만 쓰면
        # dgs 페어가 계약 검사에서 조용히 빠진다(첫 판에서 실측 — 테스트는
        # green 인데 검사 대상에 없었다, #47 0건 매칭 함정의 부분판).
        pairs = re.findall(r"\['(\w+)','(\w+)'(?:,1)?\]", m.group(1))
        self.assertGreaterEqual(len(pairs), 11)
        handler_keys = set(ds.DashboardHandler._FX_SOURCE) | set(ds._LIVE_SOURCE)
        for key, sid in pairs:
            self.assertIn(key, handler_keys, f"{key}: 서버 endpoint 없음")
        # 확장 3종이 실제로 들어 있는가
        self.assertIn(("vix", "VIXCLS"), pairs)
        self.assertIn(("btcusd", "CBBTCUSD"), pairs)
        self.assertIn(("ethusd", "CBETHUSD"), pairs)
        # 수익률 행은 y 플래그(3번째 원소)까지 페이지에 실려야 게이트가 돈다
        self.assertIn("['dgs10','DGS10',1]", html)
        self.assertIn("['dgs30','DGS30',1]", html)
        # 안내문도 같은 커밋 규약 — 카드가 아니라 가이드라 페이지 grep 허용
        self.assertIn("5분마다 실시간", html)


class CpiPpiPassthrough20261206Tests(unittest.TestCase):
    """CPI↔PPI 전가 스프레드 + CPI 전자제품(사용자 2026-12-06 "CPI 에 전자제품 … CPI 랑 PPI 랑 같이 비교하기도").
    ID 는 전부 같은 날 fredgraph CSV 로 실측했다 — 회귀는 쌍의 **구조**(어느 쪽이 CPI·PPI 인가)와 배선을 잰다."""

    def _hist(self, start, step, n=30):
        return _mk_hist([start + step * i for i in range(n)], 2023)

    def test_pairs_put_cpi_on_out_and_ppi_on_inp(self):
        cpi = {s["id"] for s in CPI_SERIES}
        keys = [p["key"] for p in fb._CPI_PPI_PAIRS]
        self.assertEqual(len(keys), len(set(keys)))
        for p in fb._CPI_PPI_PAIRS:
            self.assertIn(p["out"], cpi, p["key"])                       # 소비자가 = CPI 보드에 있는 시리즈
            self.assertTrue(p["inp"].startswith(("PCU", "WPU")), p["key"])  # 생산자가 = PPI 계열
            self.assertTrue(p["label"] and p["stocks"])

    def test_electronics_category_on_cpi_board(self):
        elec = {s["id"] for s in CPI_SERIES if s["cat"] == "Electronics & Communication"}
        for want in ("CUSR0000SERAC", "CUSR0000SEEE01", "CUSR0000SERA", "CUSR0000SEEE", "CUUR0000SEED"):
            self.assertIn(want, elec)
        # FRED 에 없는(같은 날 404) BLS 단품은 추측 등재하지 않는다(#151)
        ids = {s["id"] for s in CPI_SERIES}
        for absent in ("CUSR0000SERA01", "CUSR0000SEEE04", "CUSR0000SEHK01"):
            self.assertNotIn(absent, ids)
        # NSA 시리즈는 이름이 그 사실을 말한다(MoM 계절성)
        for s in CPI_SERIES:
            if s["id"].startswith("CUUR"):
                self.assertIn("NSA", s["name"], s["id"])

    def test_spreads_use_the_given_pairs(self):
        H = {"CUSR0000SERAC": self._hist(100, 1.0), "PCU334310334310": self._hist(100, 0.0),
             "PCU324110324110": self._hist(100, 1.0), "WPU0561": self._hist(100, 0.0)}
        out = fb.margin_spreads(H, fb._CPI_PPI_PAIRS)
        self.assertEqual([m["key"] for m in out], ["tv"])        # 정유 마진 쌍은 섞이지 않는다
        self.assertGreater(out[0]["spread"], 5)
        self.assertEqual([m["key"] for m in fb.margin_spreads(H)], ["refining"])   # 기본은 기존 마진 쌍

    def test_panel_wording_and_both_pages(self):
        m = [{"key": "tv", "label": "TV·오디오 기기", "out_yoy": 3.0, "in_yoy": -1.0, "spread": 4.0,
              "trend3m": 1.0, "stocks": "삼성전자", "asof": "2026-10"}]
        panel = fb._margin_panel(m, kind="passthrough")
        self.assertIn("CPI↔PPI 전가 스프레드", panel)
        self.assertIn("▲ CPI 쪽 +1.0pp", panel)
        self.assertNotIn("▲ 개선", panel)
        # 음수 스프레드가 0 쪽으로 좁혀져도(−5→−3, 추세 +2) '확대' 라고 적지 않는다(독립 리뷰)
        narrow = fb._margin_panel([{**m[0], "spread": -3.0, "trend3m": 2.0}], kind="passthrough")
        self.assertIn("▲ CPI 쪽 +2.0pp", narrow)
        self.assertNotIn("확대 +", narrow)
        self.assertNotIn("💹 마진 스프레드", panel)
        self.assertIn("▲ 개선", fb._margin_panel(m))            # 기존 마진 패널 낱말은 그대로
        html = fb.render_cpi_page([], passthrough=m)
        self.assertIn("id=\"passthrough\"", html)
        self.assertIn("기준 2026-10", html)
        self.assertNotIn("id=\"passthrough\"", fb.render_cpi_page([]))
        # CPI 보드에만(사용자 2026-12-07 "굳이 중복할 필요는 없어") — PPI 보드는 표 대신 CPI 보드로 안내
        ppi = fb.render_ppi_page([])
        self.assertNotIn("id=\"passthrough\"", ppi)
        self.assertIn('href="cpi.html">CPI 보드</a>', ppi)

    def test_regenerate_passes_passthrough_and_survives_its_failure(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        seen = {}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("bot.dashboard.ARCHIVE_ROOT", Path(d)), \
                mock.patch.object(fb, "_ensure_chartjs", lambda: False), \
                mock.patch.object(fb, "_load_ppi", lambda: ([], [], [])), \
                mock.patch.object(fb, "_load_cpi", lambda: ([], [])), \
                mock.patch.object(fb, "_load_liq", side_effect=RuntimeError("x")), \
                mock.patch.object(fb, "render_ppi_page",
                                  lambda *a, **k: (seen.setdefault("ppi", "passthrough" in k), "p")[1]), \
                mock.patch.object(fb, "render_cpi_page",
                                  lambda *a, **k: (seen.setdefault("cpi", k.get("passthrough")), "c")[1]):
            sentinel = [{"key": "tv"}]
            with mock.patch.object(fb, "_load_passthrough", lambda: sentinel):
                fb.regenerate_fred_boards()
            self.assertIs(seen["ppi"], False)                   # PPI 보드엔 싣지 않는다
            self.assertIs(seen["cpi"], sentinel)
            self.assertEqual((Path(d) / "cpi.html").read_text(encoding="utf-8")[:1], "c")
            seen.clear()
            with mock.patch.object(fb, "_load_passthrough", side_effect=RuntimeError("down")):
                fb.regenerate_fred_boards()                       # 곁들이 실패가 보드를 지우지 않는다(#315)
            self.assertEqual(seen, {"ppi": False, "cpi": []})
            self.assertTrue((Path(d) / "cpi.html").exists())


class FredPacing20261206Tests(unittest.TestCase):
    """FRED 한도 분당 120건 — 재생성이 ~270건으로 늘어(2026-12-06) 네트워크 요청 사이 최소 간격을 둔다."""

    def test_pace_waits_out_the_gap_and_cache_hits_do_not_wait(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from bot import fred_client as fc
        clock = [1000.0]
        slept = []

        def sleep(x):
            slept.append(round(x, 3))
            clock[0] += x

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return {"observations": [{"date": "2026-01-01", "value": "1"}]}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(fc, "_CACHE_DIR", Path(d)), \
                mock.patch.object(fc, "_env_key", lambda k: "k"), \
                mock.patch.object(fc.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(fc.time, "sleep", sleep), \
                mock.patch.object(fc, "_last_req", [0.0]), \
                mock.patch.object(fc.requests, "get", lambda *a, **k: R()) as _g:
            fc.fetch_history("AAA", ttl_hours=1)
            fc.fetch_history("BBB", ttl_hours=1)          # 바로 이어진 요청 → 간격만큼 기다린다
            fc.fetch_history("AAA", ttl_hours=1)          # 캐시 적중 → 기다리지 않는다
        self.assertEqual(slept, [fc._MIN_GAP_S])
        self.assertLessEqual(60.0 / fc._MIN_GAP_S, 120)            # 분당 120건 이하(여유 포함)

    def test_every_fred_request_goes_through_pace(self):
        """한 함수만 늦추면 같은 키의 다른 호출이 그 분에 얹혀 한도를 넘는다(독립 리뷰) — 모듈의 모든
        `requests.get` 바로 앞 문장이 `_pace()` 인지 AST 로 잰다(새 호출부도 자동으로 걸린다, #24)."""
        import ast
        tree = ast.parse(open("bot/fred_client.py", encoding="utf-8").read())
        gets = 0
        for node in ast.walk(tree):
            for field in ("body", "orelse", "finalbody"):
                stmts = getattr(node, field, None)
                if not isinstance(stmts, list):
                    continue
                for i, st in enumerate(stmts):
                    calls = [c for c in ast.walk(st) if isinstance(c, ast.Call)
                             and isinstance(c.func, ast.Attribute) and c.func.attr == "get"
                             and isinstance(c.func.value, ast.Name) and c.func.value.id == "requests"]
                    if not calls or isinstance(st, (ast.Try, ast.If, ast.For, ast.With, ast.FunctionDef)):
                        continue
                    gets += 1
                    prev = stmts[i - 1] if i else None
                    self.assertTrue(isinstance(prev, ast.Expr) and isinstance(prev.value, ast.Call)
                                    and getattr(prev.value.func, "id", "") == "_pace",
                                    f"line {st.lineno}: requests.get 앞에 _pace() 가 없다")
        self.assertGreaterEqual(gets, 7)


class PairExpansion20261221Tests(unittest.TestCase):
    """PPI 마진 4차 20쌍 + CPI↔PPI 5쌍(사용자 2026-12-21 "최대한 유효한 이내에서 더").
    ID 는 VM `fred_client --meta` 실측분만 — 실측에서 빠진 ID 가 다시 들어오면 잡는다."""

    _NEW_MARGIN = ("flour", "feed", "poultry", "film", "fiber", "basechem", "tire_rubber",
                   "shipping", "trucking", "rail", "can", "pipe", "copper_mill", "detergent",
                   "tissue", "lumber", "asphalt", "lube", "remicon", "power_dist")
    _NEW_CPI = ("autoparts", "utility_water", "fueloil", "liquor", "telecom")
    # 실측 ❌/❓ — 갱신 끊김(331315·339930) 또는 FRED 에 없음(400)
    _REJECTED = {"PCU331315331315", "PCU339930339930", "WPU0153", "PCU336300336300",
                 "CUUR0000SETC01", "CUSR0000SETE", "CUSR0000SEHJ", "PCU221310221310"}

    def test_new_pairs_present_and_keys_unique(self):
        mk = [p["key"] for p in fb._MARGIN_PAIRS]
        ck = [p["key"] for p in fb._CPI_PPI_PAIRS]
        self.assertEqual(len(mk), len(set(mk)))
        self.assertEqual(len(ck), len(set(ck)))
        for k in self._NEW_MARGIN:
            self.assertIn(k, mk)
        for k in self._NEW_CPI:
            self.assertIn(k, ck)

    def test_rejected_ids_not_wired(self):
        ids = {p[s] for L in (fb._MARGIN_PAIRS, fb._CPI_PPI_PAIRS) for p in L for s in ("out", "inp")}
        self.assertFalse(ids & self._REJECTED, ids & self._REJECTED)

    def test_new_pairs_compute_through_board_math(self):
        """새 쌍이 보드 계산(margin_spreads)을 실제로 통과한다 — 데이터가 있으면 행이 나온다."""
        new = [p for p in fb._MARGIN_PAIRS if p["key"] in self._NEW_MARGIN]
        H = {}
        for p in new:
            H[p["out"]] = _mk_hist([100 + i for i in range(30)], 2023)
            H[p["inp"]] = _mk_hist([100 + 0.5 * i for i in range(30)], 2023)
        out = fb.margin_spreads(H, new)
        self.assertEqual({m["key"] for m in out}, set(self._NEW_MARGIN))
