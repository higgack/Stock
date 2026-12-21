"""DART 카드 표시 형식(사용자 2026-12-21 "카드 안 코멘트 형식이 이게 더 보기 좋다").

저장 detail 은 그대로, 렌더에서만: 시총 맨 위 `시총: X` · 라벨·단위 정리 · 주주환원·자금조달
금액에 시총 대비. 분류·🔥판정은 건드리지 않는다."""
import bot.dart_feed as d


def test_mcap_first_with_price_beside_it():
    """2026-12-21 다시 씀(#222): 첫 판은 참고 형식대로 현재가를 뺐다. 사용자가 "현재가도
    시총옆에 넣어줘" 해서 같은 첫 줄 시총 옆에 둔다(한 줄 — 시총이 여전히 맨 위)."""
    out = d.card_display_lines(["계약: X", "시가총액: 1,329억원 / 현재가: 12,000원"], category="계약")
    assert out[0] == "시총: 1,329억 · 현재가: 12,000원" and out[1] == "계약내용: X"
    assert sum("현재가" in s for s in out) == 1


def test_price_only_enrichment_kept_on_top():
    assert d.card_display_lines(["구분: A"], extra_mcap_lines=["현재가: 1,000원"])[0] == "현재가: 1,000원"


def test_extra_mcap_used_only_when_detail_has_none():
    out = d.card_display_lines(["시가총액: 1조원", "신주수: 10주"], extra_mcap_lines=["시가총액: 9조원"])
    assert out[0] == "시총: 1조" and out.count("시총: 1조") == 1


def test_renames_are_category_scoped():
    assert d.card_display_lines(["기간: 2026-01-01 ~ 2027-01-01"], category="계약") == [
        "계약기간: 2026-01-01 ~ 2027-01-01"]
    assert d.card_display_lines(["기간: 2026-01-01 ~ 2027-01-01"], category="리스크") == [
        "기간: 2026-01-01 ~ 2027-01-01"]


def test_unit_tidy_keeps_plain_won_prices():
    out = d.card_display_lines(["권면총액: 1,500억원", "전환가격: 17,370원", "증자: 1.2조원"])
    assert out == ["권면총액: 1,500억", "전환가격: 17,370원", "증자: 1.2조"]


def test_mcap_ratio_only_for_return_and_funding_and_not_when_source_ratio():
    out = d.card_display_lines(["권면총액: 1,500억원", "전환가격: 17,370원"],
                               category="자금조달", market_cap=8.768e11)
    assert out[0] == "권면총액: 1,500억 (시총대비 17.11%)" and out[1] == "전환가격: 17,370원"
    # 원문이 비율을 밝힌 줄은 그대로(원천 값 우선)
    assert d.card_display_lines(["처분금액: 24억원 (시총대비 0.01%)"], category="주주환원",
                                market_cap=1e12) == ["처분금액: 24억 (시총대비 0.01%)"]
    # 다른 카테고리·시총 없음엔 안 붙인다
    assert "시총대비" not in d.card_display_lines(["계약금액: 7억원"], category="계약", market_cap=1e11)[0]
    assert "시총대비" not in d.card_display_lines(["권면총액: 1,500억원"], category="자금조달")[0]


def test_ratio_sits_right_after_amount():
    out = d.card_display_lines(["처분금액: 24억원 · 처분목적: RSU"], category="주주환원", market_cap=1.59e13)
    assert out == ["처분금액: 24억 (시총대비 0.02%) · 처분목적: RSU"]


def test_business_line_and_title_kept_apart():
    out = d.card_display_lines(["주요사업: 반도체", "제목: 시가총액요건 미달로 인한 상장폐지 우려 예고"])
    assert out == ["제목: 시가총액요건 미달로 인한 상장폐지 우려 예고"]   # 시총 줄로 오인하지 않는다(#385)


def test_render_wires_display_lines_and_mcap_ratio(monkeypatch):
    import bot.dashboard as db
    monkeypatch.setattr(d, "_market_cap_won", lambda code: 8.768e11)
    monkeypatch.setattr(d, "_market_cap_price_lines", lambda code: ["시가총액: 8,768억원 / 현재가: 1,000원"])
    monkeypatch.setattr(d, "_shares_outstanding", lambda code: None, raising=False)
    item = {"rcept_no": "R9", "corp_name": "코미코", "stock_code": "183300", "corp_code": "C",
            "report_nm": "주요사항보고서(전환사채권발행결정)", "category": "자금조달",
            "date": "20261221", "url": "#", "detail": ["권면총액: 1,500억원", "전환가격: 17,370원"]}
    html = db._render_dart_feed_page({"2026-12-21": [item]})[0]
    seg = html[html.index('data-imp-id="R9"'):]
    i_mc = seg.index('<div class="df-detail-ln df-mcap">시총: 8,768억 · 현재가: 1,000원</div>')
    i_amt = seg.index('<div class="df-detail-ln">권면총액: 1,500억 (시총대비 17.11%)</div>')
    assert i_mc < i_amt                                         # 시총이 맨 위
