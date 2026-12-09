"""미국 수입(종목별) 파서 회귀 — 나쁜양파.

사용자 2026-12-09 Cisco 26년 10월 스크린샷: "미국수입종목 이렇게 업데이트되었는데
우리쪽 제대로 업데이트되는거야?" — 재현(§Pre-commit 9): 이 캡션이 `is_relevant`
False 였다(받는 파서 없음 → 조용한 드랍, #441 계열). 여기서 (a) 스크린샷 캡션이
파싱되고 (b) 레지스트리가 이 소스로만 라우팅하며 (c) 형제 미국 소스(품목 수입·
종목 수출)와 다른 나라 지표판이 서로를 먹지 않고 (d) 화면이 미국 수입이라고
말하는지 못박는다(#55).
"""

import tempfile
import unittest
from pathlib import Path

from trade import badonion_sources as srcs
from trade import tw_stock_exports as tws
from trade import us_stock_imports as usi

# 사용자 2026-12-09 캡처(렌더 화면 재구성 — 첫 실물로 대조, #155·#334).
_CSCO = (
    "Cisco Systems, Inc. (CSCO)\n미국 수입\n26년 10월 Update\n\n"
    "단가 YoY: +37.7%\n수입액 YoY: +146.9%\n\n"
    "동시상관: 0.87\n방향 일치율: 92%\n\n"
    "https://badonion.co.kr/trade/mapping")


class UsStockImportTests(unittest.TestCase):
    def test_screenshot_csco_parses(self):
        d = usi.parse_us_stock_import(_CSCO)
        self.assertEqual(d["ticker"], "CSCO")
        self.assertEqual(d["stock_name"], "Cisco Systems, Inc.")
        self.assertEqual(d["month"], "2026-10")
        self.assertEqual(d["amount_yoy"], 146.9)
        self.assertEqual(d["price_yoy"], 37.7)
        self.assertEqual(d["corr"], 0.87)
        self.assertEqual(d["dir_hit"], 92.0)
        self.assertIsNone(d["lead_corr"], "안 온 선행 계열을 지어내면 안 된다")

    def test_registry_routes_only_here(self):
        self.assertTrue(srcs.is_relevant(_CSCO))
        self.assertEqual(srcs.matching_keys(_CSCO), ("usi",))

    def test_siblings_do_not_cross(self):
        # 다른 나라 지표판은 이 소스가 먹지 않고, 이 캡션은 대만 소스가 먹지 않는다
        tw = _CSCO.replace("미국 수입", "대만 수출").replace("수입액", "수출액")
        self.assertIsNone(usi.parse_us_stock_import(tw))
        self.assertIsNone(tws.parse_tw_stock_export(_CSCO))
        # 같은 나라 반대 방향(미국 수출 지표판)도 먹지 않는다
        ex = _CSCO.replace("미국 수입", "미국 수출").replace("수입액", "수출액")
        self.assertIsNone(usi.parse_us_stock_import(ex))

    def test_ingest_and_render_says_us_import(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "us_stock_import.db"
            conn = usi.open_us_stock_import_db(db)
            self.assertTrue(usi.ingest(conn, _CSCO, source_message_id=1,
                                       posted_at="2026-12-09T00:54:00+00:00"))
            rows = usi.list_us_stock_import(conn)
            self.assertEqual([r["ticker"] for r in rows], ["CSCO"])
            conn.close()
            out = Path(td) / "us_stock_import.html"
            usi.regenerate(db, out)
            html = out.read_text(encoding="utf-8")
            self.assertIn("미국 수입", html)
            self.assertIn("CSCO", html)
            self.assertNotIn("대만 수출", html)
            self.assertNotIn("중국 수입", html)


if __name__ == "__main__":
    unittest.main()
