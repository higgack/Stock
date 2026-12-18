"""한국 수주 공시(나쁜양파 (Korea) 포워드) — 사용자 2026-12-18 산일전기 카드.

(a) 캡션의 모든 줄이 칸으로 들어가거나(아는 라벨) 그대로 남는다(모르는 줄) ·
(b) 레지스트리가 `kro` 로만 라우팅한다(형제 파서가 가져가지 않는다) ·
(c) 같은 공시의 되포워드는 한 행이고 첫 게시 시각을 지킨다 · (d) 페이지가 카드·이력을 그린다.
⚠️ 픽스처는 스크린샷 재구성이다 — 첫 실물이 오면 원문으로 갈아끼울 것(#155)."""
from __future__ import annotations

import sqlite3

from trade import badonion_sources as srcs
from trade import kr_orders as ko

CAP = """📝 산일전기 A062040 수주 공시(신규)

계약금액 : 395억 (최근 매출의 7.9%)
내용 : BESS, 신재생용 변압기 공급
상대 : -
기간 : ~2032.03

추정 수주잔고 : 7,800억 → 8,189억 (+5.0%)
* 26.3Q 공식 잔고 + 그 뒤 공시 수주 − 소진 추정

단일판매・공급계약체결
BadOnion(나쁜양파)에서 확인하기 🧅"""


def test_parse_every_line_lands_somewhere():
    d = ko.parse_kr_order(CAP)
    assert (d["stock_code"], d["stock_name"], d["kind"]) == ("062040", "산일전기", "신규")
    assert d["amount_text"] == "395억 (최근 매출의 7.9%)" and d["amount_eok"] == 395 and d["sales_pct"] == 7.9
    assert d["content"] == "BESS, 신재생용 변압기 공급" and d["counterparty"] is None
    assert d["period"] == "~2032.03"
    assert (d["backlog_prev_eok"], d["backlog_eok"], d["backlog_chg"]) == (7800, 8189, 5.0)
    assert d["note"] == "26.3Q 공식 잔고 + 그 뒤 공시 수주 − 소진 추정"
    assert d["report_type"] == "단일판매・공급계약체결" and d["extra"] is None   # 링크 문구는 버린다


def test_unknown_lines_are_kept_and_negative_pct_and_alnum_code():
    cap = CAP.replace("A062040", "A0015G0").replace("(+5.0%)", "(-2.5%)").replace(
        "상대 : -", "상대 : 한국전력\n비고 : 장기공급계약")
    d = ko.parse_kr_order(cap)
    assert d["stock_code"] == "0015G0" and d["counterparty"] == "한국전력"
    assert d["backlog_chg"] == -2.5 and d["extra"] == "비고 : 장기공급계약"
    assert ko.amount_eok("1조 2,000억") == 12000 and ko.amount_eok("N/A") is None


def test_only_kro_takes_it_and_it_takes_nothing_else():
    assert srcs.matching_keys(CAP) == ("kro",)
    assert ko.parse_kr_order("산일전기 수주 소식\n계약금액: 395억") is None      # 헤더 없음
    assert ko.parse_kr_order("📝 산일전기 A062040 수주 공시(신규)\n") is None    # 내용 없음
    for s in srcs.SOURCES:
        if s.key != "kro":
            assert s.parse(CAP) is None, s.key
    assert "kro" in srcs.NAV_ORDER


def test_reforward_is_one_row_and_keeps_first_post_time(tmp_path):
    c = ko.open_kr_orders_db(tmp_path / "kr_orders.db")
    assert ko.ingest(c, CAP, source_message_id=1, posted_at="2026-12-18T04:40:00+00:00",
                     media_paths=["media/a.jpg"])
    assert ko.ingest(c, CAP, source_message_id=9, posted_at="2026-12-19T01:00:00+00:00")
    rows = c.execute("SELECT posted_at, chart_media FROM kr_orders").fetchall()
    assert len(rows) == 1 and rows[0][0].startswith("2026-12-18") and rows[0][1] == "media/a.jpg"
    other = CAP.replace("395억 (최근 매출의 7.9%)", "120억 (최근 매출의 2.4%)")
    ko.ingest(c, other, source_message_id=2, posted_at="2026-12-20T01:00:00+00:00")
    html = ko.render_html(c)
    assert html.count('class="kr-hd"') == 1                       # 회사별 카드 하나
    assert "120억" in html and "<th>계약금액</th>" in html and "395억" in html   # 최신 + 이력
    assert "BESS, 신재생용 변압기 공급" in html and "소진 추정" in html and "단일판매" in html


def test_empty_page_says_so(tmp_path):
    c = ko.open_kr_orders_db(tmp_path / "x.db")
    assert "아직 수집된 한국 수주 공시" in ko.render_html(c)


# 텔레손(백필)이 보는 마크다운 본문 — 굵게·끝의 DART 링크·나쁜양파 링크가 붙는다(VM --find 실측).
MD = ("**📝 인텍플러스 A064290 수주 공시(신규)**\n\n계약금액 : 146억 (최근 매출의 16.2%)\n"
      "상대 : takewin International Ltd\n기간 : ~2028.05\n\n"
      "추정 수주잔고 : 2,453억 → 2,599억 (+5.9%)\n* 26.3Q 공식 잔고 + 그 뒤 공시 수주 − 소진 추정\n\n"
      "[[기재정정]단일판매・공급계약체결](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261120000123)\n"
      "[BadOnion(나쁜양파)에서 확인하기 🧅](https://badonion.co.kr/x)")


def test_markdown_body_with_dart_link_is_data_not_ignored():
    """`dart.fss.or.kr` 무시 표식(BeOn DART 릴레이용)이 수주 카드를 삼켰다 — 2026-12-18 9건."""
    from trade import ignored
    d = ko.parse_kr_order(MD)
    assert d and d["stock_code"] == "064290" and d["counterparty"] == "takewin International Ltd"
    assert not ignored.matches_contains(MD)
    assert ignored.matches_contains("2026.10.19 10:40:17\n기업명: 가온전선 A000500\n"
                                    "보고서명: https://dart.fss.or.kr/x")      # 릴레이는 여전히 무시
