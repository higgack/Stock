"""trade.reference_book — 품목↔HS↔산업↔관련기업 레퍼런스북 (사용자 2026-06-18).

파일·store.db·연계표 없이 build_rows(조립)·render_page(HTML) 가드 — mti_map/
mti_companies monkeypatch."""

import contextlib
import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trade import reference_book as R


class BuildRowsTests(unittest.TestCase):
    def test_build_rows_joins_hs_and_companies(self):
        from trade import mti_companies, mti_map
        with mock.patch.object(mti_map, "mti_names", return_value={
                    "831110": ("디램", "반도체"), "021130": ("말", "농수산식품")}), \
                mock.patch.object(mti_map, "load_mti", return_value={
                    "8542321000": ("831110", "반도체", "디램"),
                    "8542329000": ("831110", "반도체", "디램"),
                    "0101211000": ("021130", "농수산식품", "말")}), \
                mock.patch.object(mti_companies, "load_channel_pairs", return_value=[]), \
                mock.patch.object(mti_companies, "theme_rows", return_value=[]), \
                mock.patch.object(mti_companies, "companies_for",
                                  side_effect=lambda n: ["삼성전자", "SK하이닉스"]
                                  if "디램" in n else []), \
                mock.patch.object(mti_companies, "channel_companies_for", return_value=[]):
            rows = R.build_rows()
        by = {r["mti6"]: r for r in rows}
        self.assertEqual(sorted(by["831110"]["hs"]), ["8542321000", "8542329000"])
        self.assertEqual(by["831110"]["companies"], ["삼성전자", "SK하이닉스"])
        self.assertEqual(by["831110"]["industry"], "반도체")
        self.assertEqual(by["021130"]["companies"], [])     # 미매핑 품목 빈 리스트

    def test_build_rows_graceful_no_table(self):
        from trade import mti_map
        with mock.patch.object(mti_map, "mti_names", side_effect=Exception("no file")):
            self.assertEqual(R.build_rows(), [])


class RenderTests(unittest.TestCase):
    _ROWS = [
        {"mti6": "831110", "name": "디램", "industry": "반도체",
         "hs": ["8542321000", "8542329000"], "companies": ["삼성전자", "SK하이닉스"]},
        {"mti6": "021130", "name": "말", "industry": "농수산식품",
         "hs": ["0101211000"], "companies": []},
    ]

    def test_render_structure(self):
        h = R.render_page(self._ROWS)
        for must in ("품목 레퍼런스북", "디램", "831110", "8542321000", "삼성전자",
                     "반도체", "농수산식품", "관련 상장사", "id='q'",
                     "id='csv'", "📥 CSV"):            # CSV 다운로드 버튼(사용자 2026-06-18)
            self.assertIn(must, h)
        self.assertIn('data-s=', h)               # 검색 인덱스 속성
        self.assertIn('data-i="반도체"', h)        # 산업 필터 칩 키
        self.assertIn("총 2품목", h)
        # 라이트모드 칩 글씨 진하게(흰색→#1f2328) — 관련상장사 가독성(사용자 2026-06-18)
        self.assertIn("color:#1f2328", h)

    def test_render_time_based_theme(self):
        # 테마 = 대시보드와 동일 시간기반(body.dark, KST 19-07), OS prefers 폐기
        # (사용자 2026-06-18 'light/black 시간에 맞게 안 변해').
        h = R.render_page(self._ROWS)
        self.assertIn("body.dark{", h)                    # 다크 오버라이드
        self.assertIn("applyDark", h)                     # 시간기반 토글 JS
        self.assertIn("classList.toggle('dark'", h)
        self.assertNotIn("@media(prefers-color-scheme", h)   # OS기반 미디어쿼리 제거

    def test_render_embeds_scroll_restore(self):
        # 뒤로가기 시 보던 위치 복원 (사용자 2026-06-18 '모든 대시보드')
        h = R.render_page(self._ROWS)
        self.assertIn("scrollRestoration", h)
        self.assertIn("sessionStorage", h)

    def test_csv_search_scope_to_main_table(self):
        # CSV·검색 JS가 미매칭 패널의 tbody tr 까지 잡으면 카운트 부풀고 CSV 크래시
        # (사용자 2026-06-19 'CSV 또 안 됨' — 패널 80행 오염). 메인 표 한정 가드.
        h = R.render_page(self._ROWS, unmatched=[("미매칭X", ["듣보종목"], 3)])
        self.assertIn("<table id='tbl'>", h)
        self.assertIn("#tbl tbody tr", h)
        self.assertNotIn("querySelectorAll('tbody tr')", h)   # 비한정 선택자 금지

    def test_render_search_index_lowercase(self):
        h = R.render_page([{"mti6": "831110", "name": "DRAM디램", "industry": "반도체",
                            "hs": ["8542321000"], "companies": ["삼성전자"]}])
        self.assertIn('data-s="dram디램 831110 반도체 8542321000 삼성전자"', h)

    def test_regenerate_writes_file(self):
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(R, "build_rows", return_value=self._ROWS):
            out = R.regenerate(out_path=d / "reference.html")
        self.assertTrue(out.exists())
        self.assertIn("디램", out.read_text(encoding="utf-8"))


class UnmatchedCandidatesTests(unittest.TestCase):
    """미매칭 후보 자동 발굴 — 레퍼런스북 어디에도 없는 알림 회사 노출
    (사용자 2026-06-19 '새 언어격차 생겼는지 어떻게 알아?')."""

    _ROWS = [{"mti6": "831110", "name": "디램", "industry": "반도체",
              "hs": [], "companies": ["삼성전자", "SK하이닉스"]}]   # surfaced = {삼성전자,SK하이닉스}

    def _db(self, td, alerts):
        import json
        import sqlite3
        db = Path(td) / "store.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE alerts (item TEXT, stocks TEXT, stocks_meta TEXT)")
        for item, stocks in alerts:
            conn.execute("INSERT INTO alerts VALUES (?,?,?)",
                         (item, json.dumps(stocks), "{}"))
        conn.commit(); conn.close()
        return db

    def test_only_truly_missing_companies(self):
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td, [
                ("디램 수출", ["삼성전자"]),          # 이미 surfaced → 제외
                ("신소재 XYZ", ["듣보종목"]),         # 어디에도 없음 → 후보
                ("신소재 XYZ", ["듣보종목"]),         # 빈도 2
                ("(도치행)", ["소주"]),               # 품목어 누수 → 제외
            ])
            cands = R.unmatched_candidates(self._ROWS, db_path=db)
        self.assertEqual(len(cands), 1)
        item, cos, n = cands[0]
        self.assertEqual(item, "신소재 XYZ")
        self.assertEqual(cos, ["듣보종목"])
        self.assertEqual(n, 2)                      # 빈도 집계
        # 누수·기노출 회사는 어떤 후보에도 없음
        allco = {c for _, c, _ in cands for c in cos}
        self.assertNotIn("소주", allco)
        self.assertNotIn("삼성전자", allco)

    def test_graceful_no_db(self):
        self.assertEqual(R.unmatched_candidates(self._ROWS,
                                                db_path=Path("/no/such.db")), [])

    def test_reinforce_approved_company_drops_from_unmatched_regardless_of_key(self):
        """반영 버튼 크리티컬 버그(독립 리뷰 2026-07-15) 회귀 — 버튼이 적재하는
        reinforce 항목의 '품목' 키는 원문 알림 캡션('ECAC/FGC 압축기')이라 카탈로그
        canonical MTI 품목명('압축기')과 거의 항상 다름. surfaced 를 rows(캐탈로그
        행)만으로 구하면 reinforce_approved_for(canonical_name) 경유로는 절대 안
        붙어 반영해도 미매칭이 계속 재등장(버튼은 '등재됨' 표시하지만 실제 무효).
        surfaced 가 reinforce 전체(품목키 무관)도 포함해야 함."""
        from trade import mti_companies
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td, [
                ("ECAC/FGC 압축기", ["현대중공업터보기계"]),
                ("진짜미매칭", ["듣보종목"]),
            ])
            # 반영 버튼이 쓰는 실제 키 형태(원문 캡션, canonical 품목명 아님) 모사.
            fake_reinforce = {"ecac/fgc압축기": ["현대중공업터보기계"]}
            with mock.patch.object(mti_companies, "load_reinforce_approved",
                                   return_value=fake_reinforce):
                cands = R.unmatched_candidates(self._ROWS, db_path=db)
        items = [c[0] for c in cands]
        self.assertNotIn("ECAC/FGC 압축기", items)   # 반영됨 → 더는 미매칭 아님
        self.assertIn("진짜미매칭", items)            # 반영 안 된 건 그대로 유지

    def test_space_joined_companies_split(self):
        """BeOn 1-space 결합 토큰('나노신소재 제이오')을 split_names 로 쪼개 surfaced
        대조 — _clean_stocks 가 쉼표만 쪼개 결합 토큰이 영구 미매칭으로 남던 것 해소
        (사용자 2026-06-20 '미매칭 왜 계속 안없어져')."""
        rows = [{"mti6": "1", "name": "탄소", "industry": "화학", "hs": [],
                 "companies": ["나노신소재", "제이오"]}]   # 둘 다 surfaced(개별)
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td, [
                ("CNT 도전재", ["나노신소재 제이오"]),     # 결합 → split → 둘 다 surfaced
                ("진짜미매칭", ["듣보종목 또다른듣보"]),    # 결합이나 둘 다 미surfaced → 유지
            ])
            cands = R.unmatched_candidates(rows, db_path=db)
        items = [c[0] for c in cands]
        self.assertNotIn("CNT 도전재", items)            # 결합 토큰 분리로 해소
        self.assertIn("진짜미매칭", items)               # 진짜 미등록은 유지
        real = next(c for c in cands if c[0] == "진짜미매칭")
        self.assertEqual(real[1], ["듣보종목", "또다른듣보"])   # 분리 표시

    def test_typo_company_not_flagged_unmatched(self):
        """알림 원문 회사명 오타는 canon 교정 후 surfaced 대조 → 미매칭 오노출
        안 됨 (사용자 2026-06-19 '업데이트했는데 숫자가 안 준다'). surfaced 의
        정확표기(에스티아이)와 원문 타이포(에스테아이)가 canon 으로 수렴."""
        rows = [{"mti6": "1", "name": "x", "industry": "y", "hs": [],
                 "companies": ["에스티아이"]}]   # surfaced = canon 표기
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td, [
                ("CCSS", ["에스테아이"]),         # 타이포 → canon 에스티아이(surfaced) → 제외
                ("진짜품목", ["듣보종목"]),        # 진짜 미매칭 → 유지
            ])
            cands = R.unmatched_candidates(rows, db_path=db)
        items = [c[0] for c in cands]
        self.assertNotIn("CCSS", items)            # 타이포 교정으로 매칭됨
        self.assertIn("진짜품목", items)

    def test_unmatched_electric_and_display_corrections(self):
        """운영자 미매칭 회사명수정(2026-06-20) — BeOn split 고아 'ELECTRIC' → LS
        ELECTRIC(canon), '삼성디플레이' → 삼성디스플레이(typo). 둘 다 surfaced 표기로
        수렴 → 전력기기·평판디스플레이 미매칭 드롭. surfaced 는 전역 집합이라 변압기
        행 1개만 있어도 전 전력기기 알림이 드롭. (운영 surfaced 엔 LS·LS ELECTRIC
        둘 다 존재 — 'LS ELECTRIC' 가 split_names 로 'LS'+'ELECTRIC' 로 쪼개져도 둘 다
        매칭되게 mock 에 LS 지주 포함.)"""
        rows = [{"mti6": "841110", "name": "초고압 변압기", "industry": "전력",
                 "hs": [], "companies": ["LS ELECTRIC", "HD현대일렉트릭"]},
                {"mti6": "000001", "name": "지주", "industry": "지주",
                 "hs": [], "companies": ["LS"]},   # 운영 surfaced 반영(LS Corp)
                {"mti6": "853710", "name": "OLED", "industry": "디스플레이",
                 "hs": [], "companies": ["삼성디스플레이"]}]
        with tempfile.TemporaryDirectory() as td:
            db = self._db(td, [
                ("고압배전반", ["ELECTRIC"]),               # 고아 → LS ELECTRIC(surfaced) → 제외
                ("계전기 (전압 60V ~ 1000V)", ["ELECTRIC"]),
                ("평판디스플레이 텔레비전용", ["삼성디플레이"]),  # 오타 → 삼성디스플레이 → 제외
                ("진짜품목", ["듣보종목"]),                  # 진짜 미매칭 유지
            ])
            items = [c[0] for c in R.unmatched_candidates(rows, db_path=db)]
        self.assertNotIn("고압배전반", items)
        self.assertNotIn("계전기 (전압 60V ~ 1000V)", items)
        self.assertNotIn("평판디스플레이 텔레비전용", items)
        self.assertIn("진짜품목", items)

    def test_rename_and_delisted(self):
        # 사명변경(라온테크→라온로보틱스 232680) + 상장폐지(아라온테크) 처리
        # (사용자 2026-06-20 '잘못매치중'). 표시·매칭은 신명, 폐지는 surfaced 금지.
        from trade import mti_companies as mc
        self.assertEqual(mc.canon_company("라온테크"), "라온로보틱스")
        self.assertIn("아라온테크", mc._NON_COMPANY)
        self.assertEqual(mc.dedup_companies(["라온테크", "아라온테크", "삼성전자"]),
                         ["라온로보틱스", "삼성전자"])   # 신명 수렴 + 폐지 드롭

    def test_theme_merged_into_mti_rows(self):
        """테마 회사가 HS→MTI 로 **기존 MTI 품목 행에 병합** (사용자 2026-06-19
        '별도 집계 말고 기존에 붙여'). 별도 테마 행 없음 + 테마명 검색 인덱스."""
        rows = R.build_rows()                                # 실 mti_map(HS6→MTI6 해석)
        self.assertTrue(rows)
        self.assertFalse(any(r.get("theme") for r in rows))  # 별도 테마 행 없음
        # 피부과 테마(클래시스) → HS 9018.90 → '미용및조직수복용' MTI 행에 병합
        derm = next((r for r in rows if r["name"] == "미용및조직수복용"), None)
        self.assertIsNotNone(derm)
        self.assertIn("클래시스", derm["companies"])
        # 테마명이 그 행 검색 인덱스에(피부과·SiC 등으로 검색 가능)
        self.assertIn("피부과", " ".join(derm.get("theme_kw", [])))
        html = R.render_page(rows)
        self.assertIn("클래시스", html)
        self.assertNotIn("🏷️ 테마", html)                   # 별도 테마 배지 없음

    def test_panel_renders_in_page(self):
        um = [("신소재 XYZ", ["듣보종목"], 2)]
        h = R.render_page(self._ROWS, unmatched=um)
        self.assertIn("미매칭 알림 후보", h)
        self.assertIn("신소재 XYZ", h)
        self.assertIn("듣보종목", h)
        # 비면 패널 자체가 안 나옴
        self.assertNotIn("미매칭 알림 후보", R.render_page(self._ROWS))

    def test_unmatched_panel_has_approve_buttons(self):
        # 회사 칩마다 반영 버튼(사용자 2026-07-15 '블로그대쉬보드처럼 버튼
        # 추가') — GET api/kg_approve 로 fetch(NOAH 프록시 GET-only, 커밋
        # 불요 런타임 반영). 두 회사 → 버튼 2개, 각자 data-co/data-tgt.
        um = [("신소재 XYZ", ["듣보종목A", "듣보종목B"], 3)]
        h = R.render_page(self._ROWS, unmatched=um)
        self.assertEqual(h.count('class="umbtn"'), 2)
        self.assertIn('data-co="%EB%93%A3%EB%B3%B4%EC%A2%85%EB%AA%A9A"', h)  # quote(듣보종목A)
        self.assertIn("api/kg_approve?co=", h)
        self.assertIn("취급품목", h)
        # 응답 실패(401/404 등, 빈/비-JSON body) 시 r.json() 이 혼란스러운
        # SyntaxError 만 던지던 문제(사용자 2026-07-16 리포트) — 상태코드부터
        # 확인해 실패 원문을 노출하는지 배선 확인.
        self.assertIn("if (!r.ok)", h)
        self.assertIn("'HTTP ' + r.status", h)

    def test_reinforce_telegram_summary(self):
        # 18일 dart-revenue 갱신이 보내는 보강 DM 요약(후보수순·0이면 무음).
        note = R.reinforce_telegram({"디램": ["A", "B"], "낸드": ["X"]})
        self.assertIn("DART 보강 후보", note)
        self.assertTrue(note.index("디램") < note.index("낸드"))   # 후보 많은 것 먼저
        self.assertIsNone(R.reinforce_telegram({}))

    def test_samsung_display_dedup(self):
        # _MAP '삼성디스플레이(삼성전자)' + 테마 '삼성디스플레이' 중복 통합(2026-06-19).
        rows = R.build_rows()
        oled = next((r for r in rows if r["name"] == "OLED"), None)
        if oled:                                       # 연계표 있을 때만(graceful)
            self.assertNotIn("삼성디스플레이(삼성전자)", oled["companies"])
            self.assertLessEqual(oled["companies"].count("삼성디스플레이"), 1)

    def test_reinforce_approved_loader_and_merge(self):
        # 운영자 승인 보강후보 CSV(품목→추가상장사) — 로더 + build_rows 병합
        # (사용자 2026-06-20 '보강후보 업데이트분 이름 정리했으니 반영').
        from trade import mti_companies as mc
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "approved.csv"
            # 쉼표 포함 품목명('메이크업, 기초화장품')은 인용으로 단일 품목 보존,
            # 회사 필드는 쉼표 분리. 같은 키 정규화(공백 차이) 병합.
            p.write_text(
                "품목,DART추가후보상장사\n"
                '"메이크업, 기초화장품","졸스, 콜마홀딩스, 졸스"\n'
                "아몬드,매일유업\n"
                "기타 화장품,에이\n"
                "기타화장품,비\n",
                encoding="utf-8-sig")
            d = mc.load_reinforce_approved(p)
            # 쉼표 품목명 보존(분리 금지) + 회사 dedup
            self.assertEqual(d["메이크업,기초화장품"], ["졸스", "콜마홀딩스"])
            self.assertEqual(d["아몬드"], ["매일유업"])
            # 공백 차이 같은 키 병합
            self.assertEqual(d["기타화장품"], ["에이", "비"])
            # path 지정은 캐시 우회 → 부재 파일은 {}
            self.assertEqual(mc.load_reinforce_approved(Path("/no/x.csv")), {})

    def test_reinforce_approved_item_alias_normalizes_key(self):
        # DART 자유서술형 표기(DDR5 등) → 카탈로그 품목명(D램) 정규화
        # (catalog_guard 고아키 축소, 사용자 2026-07-18 '최대한 매치').
        from trade import mti_companies as mc
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "approved.csv"
            p.write_text(
                "품목,DART추가후보상장사\n"
                "DDR5,SK하이닉스\n"
                "d램모듈,삼성전자\n"
                "낯선품목,이상한회사\n",
                encoding="utf-8-sig")
            d = mc.load_reinforce_approved(p)
            # 두 변형 모두 canonical 'D램' 키로 병합(회사 합쳐짐)
            self.assertEqual(sorted(d["d램"]), ["SK하이닉스", "삼성전자"])
            self.assertNotIn("ddr5", d)
            # 별칭 미등재 품목은 원본 정규화 키 그대로(그대로 고아로 남음)
            self.assertIn("낯선품목", d)
            # 조회측(reinforce_approved_for)도 같은 별칭 적용 — 적재는
            # 'DDR5'로 했는데 조회도 'DDR5'로 하면 못 찾던 비대칭 회귀 방지
            # (독립리뷰 지적, load_reinforce_approved(path=...) 캐시 우회라
            # 전역 캐시에 안 실려 reinforce_approved_for() 직접 검증은 별도
            # 스텁으로). _item_key 단위 검증으로 대체:
            self.assertEqual(mc._item_key("DDR5"), "d램")
            self.assertEqual(mc._item_key("D램"), "d램")

    def test_reinforce_approved_item_alias_covers_catalog_guard_categories(self):
        # 189개 고아키 실사(2026-07-18 사용자 제공 전체 목록) 중 카테고리
        # 모호성 없는 항목들 — HBM(=D램 다이 적층)·백신/항체치료제(=바이오
        # 의약품)·전투함(=군함)·식품 브랜드제품(=카탈로그 하위분류)도
        # canonical 로 정규화되는지 대표 1개씩 확인.
        from trade import mti_companies as mc
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "approved.csv"
            p.write_text(
                "품목,DART추가후보상장사\n"
                "HBM3E,SK하이닉스\n"
                "인플루엔자백신,SK바이오사이언스\n"
                "호위함,HD현대중공업\n"
                "특란,가나\n",
                encoding="utf-8-sig")
            d = mc.load_reinforce_approved(p)
            self.assertEqual(d["d램"], ["SK하이닉스"])
            self.assertEqual(d["바이오의약품"], ["SK바이오사이언스"])
            self.assertEqual(d["군함"], ["HD현대중공업"])
            self.assertEqual(d["난류"], ["가나"])

    def test_reinforce_approved_in_repo_csv(self):
        # repo 체크인 CSV 가 실제 로드되고 build_rows 관련상장사에 병합되는지(배선 E2E).
        from trade import mti_companies as mc
        approved = mc.load_reinforce_approved()
        if not approved:                       # CSV 부재 환경(graceful)
            self.skipTest("approved csv 부재")
        rows = R.build_rows()
        if not rows:                           # 연계표 부재(graceful)
            self.skipTest("연계표 부재")
        idx = {r["name"]: r for r in rows}
        # 승인 품목 중 MTI 품목명으로 존재하는 것은 그 회사가 관련상장사에 떠야
        for key, cos in approved.items():
            row = next((r for r in rows
                        if r["name"].replace(" ", "").lower() == key), None)
            if row and cos:
                self.assertIn(cos[0], row["companies"])
                break
        else:
            self.skipTest("승인 품목이 MTI 품목명과 매칭되지 않음")

    def test_rejected_roundtrip(self):
        # 보강 거절 메모리(사용자 2026-06-20 '아니다고 한건 기억') — 저장/로드.
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rej.json"
            R.save_rejected({"변압기": ["거절사"], "빈것": []}, p)
            loaded = R.load_rejected(p)
            self.assertEqual(loaded, {"변압기": ["거절사"]})   # 빈 값 제외
            self.assertEqual(R.load_rejected(Path("/no/x.json")), {})

    def test_reinforce_roundtrip_and_panel(self):
        # DART 보강 후보 — 캐시 JSON 저장/로드(후보수순) + 패널 렌더(2026-06-19).
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "rf.json"
            R.save_reinforce({"디램": ["A"], "낸드": ["B", "C", "D"]}, p)
            loaded = R.load_reinforce(p)
            self.assertEqual(loaded[0][0], "낸드")           # 후보 많은 것 먼저
            h = R.render_page(self._ROWS, reinforce=loaded)
            self.assertIn("DART 보강 후보", h)
            self.assertIn("낸드", h)
            # 전수 검토 컨트롤(검색 + CSV) — 사용자 2026-06-19 '전체 확인'
            for must in ("rftbl", "rfq", "rfcsv", "DART_보강후보.csv", 'data-s="'):
                self.assertIn(must, h)
            # 비면 패널 없음
            self.assertNotIn("DART 보강 후보", R.render_page(self._ROWS))
            self.assertEqual(R.load_reinforce(Path("/no/such.json")), [])


if __name__ == "__main__":
    unittest.main()


class ReportMappingReflectedTests(unittest.TestCase):
    """보고서(5월 수출 스크리닝) 품목↔기업 매핑이 실존 MTI품목명 기준으로
    reinforce_approved.csv(=customs MTI카드 보강) + _MAP(품목검색)에 반영됐는지
    회귀 가드(사용자 2026-06-20). 새 freeform 품목명 없이 기존 MTI에 부착."""

    def test_reinforce_has_report_companies(self):
        from trade import mti_companies as mc
        mc._REINFORCE_APPROVED_CACHE = None
        d = mc.load_reinforce_approved()
        # MTI품목명 키로 등재 (node["name"]=mti_names()[mti6] 와 동일 키)
        def has(mtinm, co):
            k = mtinm.replace(" ", "").lower()
            return any(co.replace(" ", "").lower() == c.replace(" ", "").lower()
                       for c in d.get(k, []))
        assert has("반도체제조용장비", "이오테크닉스")        # 레이저그루빙→반도체장비
        assert has("양극재", "코스모신소재")                   # NCM→양극재
        assert has("치과용기기및재료", "오스템임플란트")
        assert has("기타정밀화학원료", "한국유미코아")          # 수산화리튬→228900
        assert has("기타선박", "한화오션")                     # 유조선/LNG선

    def test_map_returns_report_companies(self):
        from trade import mti_companies as mc
        # companies_for(MTI품목명) 가 신규 품목에서 보고서 기업 반환(첫매치)
        assert "오스템임플란트" in mc.companies_for("치과용기기및재료")
        assert "토모큐브" in mc.companies_for("생물현미경")     # 신규 품목(선점 없음)
        assert mc.companies_for("전혀무관한품목xyz") == []      # 글자순회 버그 가드


class CatalogGuardTests(unittest.TestCase):
    """연계표↔큐레이션 정합 가드(사용자 2026-06-20). 현재 reinforce/핀/테마 키가
    카탈로그(hsk_mti.tsv)에 모두 존재 = silent-drop 위험 0. 신규 추가가 카탈로그에
    없는 키를 들이면 이 테스트가 잡는다(회귀 가드)."""

    def test_curation_keys_in_catalog(self):
        """⚠️ 운영 HOME(`~/.trade/reinforce_runtime.csv`)을 **격리**한다 — 대시보드
        '반영' 버튼이 들인 자유서술 키는 repo 가 통제하는 모집단이 아니라, 안 막으면
        운영자 VM 에서 이 게이트가 남의 데이터로 빨간불이 된다(#30·#294·#344)."""
        import os
        from trade import mti_companies as mc
        from trade.scripts import catalog_guard
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.dict(os.environ, {"TRADE_DATA_DIR": td}):
            mc._REINFORCE_APPROVED_CACHE = None
            try:
                r = catalog_guard.scan()
            finally:
                mc._REINFORCE_APPROVED_CACHE = None
        if not r:
            self.skipTest("카탈로그 미존재(테스트 환경)")
        self.assertEqual(r["reinforce_orphan"], [],
                         f"reinforce 키가 카탈로그에 없음: {r['reinforce_orphan']}")
        self.assertEqual(r["reinforce_orphan_repo"], [],   # repo 모집단만(#45)
                         f"큐레이션 CSV 키가 카탈로그에 없음: {r['reinforce_orphan_repo']}")
        self.assertEqual(r["pin_orphan"], [],
                         f"_THEME_MTI_PIN MTI6 가 카탈로그에 없음: {r['pin_orphan']}")
        self.assertEqual(r["theme_orphan"], [],
                         f"_THEME_ROWS HS 미해석 테마: {r['theme_orphan']}")

    # ── 고아 출처 갈래(2026-09-18 월례 점검) ──
    # 실측: repo 큐레이션 CSV 159키 고아 0 · 월례 DM 이 보고한 고아 290개는
    # 전부 대시보드 '반영' 오버레이(KG 후보의 자유서술 품목명: `2nm공정`·
    # `bts(방탄소년단)`·`cctv` …)였는데, 메시지는 "연계표가 바뀐 거면 키를
    # 교정" 한 줄만 적어 운영자를 엉뚱한 fix 로 보냈다(#82·#45·#292).

    @contextlib.contextmanager
    def _overlay(self, td, rows: str):
        """런타임 오버레이 CSV 를 심고 경로를 가리킨다(운영 HOME 격리).
        ⚠️ 전역 캐시는 **finally 로** 되돌린다 — 본문이 던지면 스텁이 채운 캐시가
        다음 테스트로 새어 단독 green·전체 red 가 된다(#30·#130)."""
        from trade import mti_companies as mc
        p = Path(td) / "reinforce_runtime.csv"
        p.write_text("품목,DART추가후보상장사\n" + rows, encoding="utf-8-sig")
        mc._REINFORCE_APPROVED_CACHE = None
        try:
            with mock.patch.object(mc, "_runtime_reinforce_path", lambda: p):
                yield p
        finally:
            mc._REINFORCE_APPROVED_CACHE = None

    def _bullets(self, msg: str) -> list[str]:
        return [ln for ln in msg.split("\n") if ln.startswith("• ")]

    def _bullet(self, msg: str, needle: str) -> str:
        """그 **불릿 한 줄**만 잘라 낸다 — 페이지 전체에서 재면 머리줄
        (`큐레이션 CSV 166 + …`)·처방줄이 불릿 단언을 대신 만족시킨다(#55·#75)."""
        hits = [ln for ln in self._bullets(msg) if needle in ln]
        self.assertEqual(len(hits), 1, f"'{needle}' 불릿 {len(hits)}개:\n{msg}")
        return hits[0]

    def test_scan_splits_orphans_by_source(self):
        """오버레이가 들인 고아는 '반영 적재분' 으로 분류되고, 갈래 둘은
        배타·전수(합 = 전체)여야 한다(#45). 수집기를 통째로 태운다(#20)."""
        from trade.scripts import catalog_guard
        with tempfile.TemporaryDirectory() as td, \
                self._overlay(td, "2nm공정,삼성전자\n"):
            r = catalog_guard.scan()
        if not r:
            self.skipTest("카탈로그 미존재(테스트 환경)")
        self.assertTrue(r["reinforce_src_known"])
        self.assertIn("2nm공정", r["reinforce_orphan_overlay"])
        self.assertEqual(r["reinforce_orphan_repo"], [],
                         f"큐레이션 CSV 고아: {r['reinforce_orphan_repo']}")
        self.assertEqual(sorted(r["reinforce_orphan_repo"]
                                + r["reinforce_orphan_overlay"]),
                         sorted(r["reinforce_orphan"]))
        self.assertEqual(r["n_reinforce_repo"] + 1, r["n_reinforce"])

    def test_message_overlay_orphans_do_not_blame_the_linkage_table(self):
        """'반영' 적재분만 고아면 **연계표 rename 처방을 적지 않는다** —
        그게 이 라운드에 고친 거짓 안내다(#292)."""
        from trade.scripts import catalog_guard
        msg = catalog_guard._build_message({
            "version": "v", "n_mti": 1294, "n_reinforce": 456,
            "n_reinforce_repo": 166, "reinforce_src_known": True,
            "reinforce_orphan": ["2nm공정"], "reinforce_orphan_repo": [],
            "reinforce_orphan_overlay": ["2nm공정"],
            "pin_orphan": [], "theme_orphan": [],
            "hs_names_effective": f"{datetime.date.today().year}0101", "hs_names_rows": "17072"})
        b = self._bullet(msg, "2nm공정")               # 머리줄 말고 그 불릿만(#55)
        self.assertIn("'반영' 적재분", b)
        self.assertNotIn("큐레이션 CSV", b)
        self.assertNotIn("출처 판정 불가", b)
        self.assertIn("_ITEM_ALIAS", msg)
        self.assertNotIn("연계표 rename 의심", msg)
        # 머리줄이 총계를 두 모집단으로 분해한다(#45·#202 — 값으로 보여야 납득된다)
        self.assertIn("reinforce 456품목(큐레이션 CSV 166 + '반영'이 더한 290)", msg)

    def test_message_repo_orphans_ask_for_key_correction(self):
        """큐레이션 CSV 고아면 종전 처방(연계표 rename → 키 교정)을 적고,
        오버레이 처방은 안 적는다(#82 갈래마다 처방이 다르다)."""
        from trade.scripts import catalog_guard
        msg = catalog_guard._build_message({
            "version": "v", "n_mti": 1294, "n_reinforce": 160,
            "n_reinforce_repo": 160, "reinforce_src_known": True,
            "reinforce_orphan": ["옛품목명"], "reinforce_orphan_repo": ["옛품목명"],
            "reinforce_orphan_overlay": [],
            "pin_orphan": [], "theme_orphan": [],
            "hs_names_effective": f"{datetime.date.today().year}0101", "hs_names_rows": "17072"})
        b = self._bullet(msg, "옛품목명")
        self.assertIn("큐레이션 CSV", b)
        self.assertNotIn("반영", b)
        self.assertIn("연계표 rename 의심", msg)
        self.assertNotIn("_ITEM_ALIAS", msg)

    def test_message_marks_unknown_source_instead_of_guessing(self):
        """큐레이션 CSV 를 못 읽으면 '출처 판정 불가' 로 적는다 — 조용히 한쪽
        갈래로 분류하면 처방이 틀린다(#54·#165). 발화 경로 확인(#291)."""
        from trade.scripts import catalog_guard
        msg = catalog_guard._build_message({
            "version": "v", "n_mti": 1294, "n_reinforce": 456,
            "n_reinforce_repo": 0, "reinforce_src_known": False,
            "reinforce_orphan": ["2nm공정"], "reinforce_orphan_repo": [],
            "reinforce_orphan_overlay": [],
            "pin_orphan": [], "theme_orphan": [],
            "hs_names_effective": f"{datetime.date.today().year}0101", "hs_names_rows": "17072"})
        b = self._bullet(msg, "2nm공정")
        self.assertIn("출처 판정 불가", b)
        self.assertNotIn("'반영' 적재분", b)
        self.assertIn("연계표 rename 의심", msg)       # 보수적으로 교정 안내
        self.assertNotIn("(큐레이션 CSV", msg)         # 모르는 수를 머리에 적지 않는다

    def _msg(self, repo, overlay, known=True):
        from trade.scripts import catalog_guard
        return catalog_guard._build_message({
            "version": "v", "n_mti": 1294, "n_reinforce": 642,
            "n_reinforce_repo": 159, "reinforce_src_known": known,
            "reinforce_orphan": repo + overlay, "reinforce_orphan_repo": repo if known else [],
            "reinforce_orphan_overlay": overlay if known else [],
            "pin_orphan": [], "theme_orphan": [],
            "hs_names_effective": f"{datetime.date.today().year}0101", "hs_names_rows": "17072"})

    def test_overlay_only_orphans_are_not_counted_as_drop_risk(self):
        """2026-11-18 월례 DM: 476개 전부 '반영' 적재분인데 머리줄이 'silent drop
        위험' 이라 적었다 — 그 위험은 큐레이션 키에만 참이다(#45·#260)."""
        msg = self._msg([], ["2nm공정", "abf"])
        self.assertNotIn("silent drop", msg)
        self.assertNotIn("⚠️", msg)
        self.assertIn("✅ 카탈로그에 없는 큐레이션 키 0", msg)
        self.assertIn("'반영' 적재분 품목키 2개", msg)
        self.assertIn("abf", self._bullet(msg, "abf"))     # 목록은 그대로 싣는다

    def test_drop_risk_counts_only_curation_keys(self):
        msg = self._msg(["옛품목명"], ["2nm공정", "abf"])
        self.assertIn("카탈로그에 없는 큐레이션 키 1개</b> (연계표 갱신 시 silent drop 위험)", msg)
        self.assertNotIn("✅", msg)
        # 출처를 모르면 보수적으로 전부 위험으로 센다(#54·#165)
        unk = self._msg(["옛품목명"], ["2nm공정"], known=False)
        self.assertIn("큐레이션 키 2개", unk)

    def test_scan_marks_source_unknown_when_curation_csv_is_unreadable(self):
        """큐레이션 CSV 를 못 읽으면 조용히 '반영 적재분'으로 분류하지 않고
        **판정 불가**로 남긴다 — `_merge` 가 예외를 삼켜(#12) 읽기 실패가 예외로
        안 오므로 **빈 결과 자체가 실패 신호**다. 발화 경로 확인(#291·#20)."""
        from trade import mti_companies as mc
        from trade.scripts import catalog_guard
        with tempfile.TemporaryDirectory() as td, \
                self._overlay(td, "2nm공정,삼성전자\n"), \
                mock.patch.object(mc, "_approved_csv_path",
                                  lambda: Path(td) / "없는파일.csv"):
            r = catalog_guard.scan()
        if not r:
            self.skipTest("카탈로그 미존재(테스트 환경)")
        self.assertFalse(r["reinforce_src_known"])
        self.assertEqual(r["reinforce_orphan_repo"], [])
        self.assertEqual(r["reinforce_orphan_overlay"], [])
        self.assertIn("2nm공정", r["reinforce_orphan"])
        self.assertIn("출처 판정 불가", catalog_guard._build_message(r))

    def test_message_truncates_long_lists_and_says_how_many_it_cut(self):
        """목록은 30개에서 자르고 **자른 사실**을 적는다 — 침묵하면 그게 전부인
        줄 안다(#45). 그리고 키는 자유서술이라 escape 를 거친다(규칙 7)."""
        from trade.scripts import catalog_guard
        # ⚠️ 미닫힘 태그를 **잘리는 꼬리**에 두면 escape 를 지워도 단언이 통과한다
        # — 실리는 30개 안에 둬야 그 가드가 실제로 발화한다(#75·#91c).
        keys = ["<b>미닫힘"] + [f"품목{i:02d}" for i in range(35)]
        msg = catalog_guard._build_message({
            "version": "v", "n_mti": 1294, "n_reinforce": 200,
            "n_reinforce_repo": 164, "reinforce_src_known": True,
            "reinforce_orphan": keys, "reinforce_orphan_repo": [],
            "reinforce_orphan_overlay": keys,
            "pin_orphan": [], "theme_orphan": [],
            "hs_names_effective": f"{datetime.date.today().year}0101", "hs_names_rows": "17072"})
        b = self._bullet(msg, "품목00")
        self.assertIn("외 6", b)                       # 36개 중 30개만 실었다
        self.assertNotIn("품목34", b)
        self.assertNotIn("<b>미닫힘", msg)             # escape 안 하면 DM 이 400
