"""2027-01-01 사용자가 붙인 `ai_stack --check` 에서 나온 것 — 공급계약 금액 오독, SEC 403, 버린 까닭."""
from __future__ import annotations
import json
from datetime import datetime, timedelta

from bot import chain_map as cm
from bot import dart_feed as df
from bot.dart_detail import _won

HEAD = "단일판매ㆍ공급계약 체결 1. 판매ㆍ공급계약 내용 산단 기반시설 강화사업 2. 계약내역 조건부 계약여부 미해당 "
TAIL = " 3. 계약상대방 어떤회사 - 최근 매출액(원) - 5. 계약기간 시작일 2026-08-24 종료일 2026-11-30"


def _line(monkeypatch, mid, tail=TAIL):
    monkeypatch.setattr(df, "_fetch_doc_text", lambda *a, **k: HEAD + mid + tail)
    return next((x for x in df._extract_contract_document("X", "K")["lines"] if x.startswith("계약금액")), "")


def test_a_year_or_an_item_number_is_not_money(monkeypatch):
    assert _line(monkeypatch, "계약금액 총액(원) - 계약일 2026 최근 매출액(원) 10,000,000,000 매출액 대비(%) 11.20") == "계약금액: 약 11.2억원 (매출액과 비율로 계산 · 매출액대비 11.20%)"
    assert _line(monkeypatch, "계약금액 총액(원) 13,100,000,000 최근 매출액(원) 10,000,000,000 매출액 대비(%) -") == "계약금액: 131억원"
    assert _line(monkeypatch, "계약금액 총액(원) - 매출액 대비(%) 11.20") == "계약금액: 유보 (매출액대비 11.20%)"
    assert _line(monkeypatch, "계약금액 총액(원) - 매출액 대비(%) -") == ""


def test_foreign_money_is_not_read_as_won(monkeypatch):
    got = _line(monkeypatch, "확정 계약금액 19,500,000 계약금액 총액(원) 28,525,200,000 최근 매출액(원) 66,000,000,000 매출액 대비(%) 43.22")
    assert got == f"계약금액: {_won(28525200000)} (매출액대비 43.22%)"
    assert _line(monkeypatch, "계약금액 총액(원) 1,892,300,000 최근 매출액(원) 49,666,000,000 매출액 대비(%) 3.81") == "계약금액: 18.9억원 (매출액대비 3.81%)"      # 맞는 것은 그대로


def test_cards_already_wrong_are_read_again_once(monkeypatch, tmp_path):
    bad = ["계약금액: 2,026원 (매출액대비 11.20%)", "계약금액: 1,950만원 (매출액대비 43.22%)", "계약금액: 131억원 (매출액대비 3.%)"]
    good = ["계약금액: 131억원", "계약금액: 420억원 (매출액대비 9.41%)", "계약금액: 1.1조원 (매출액대비 13.21% · 대규모법인)", "계약금액: 유보 (매출액대비 11.20%)"]
    assert all(df._wrong_contract([x]) for x in bad) and not any(df._wrong_contract([x]) for x in good)
    today = datetime.now(df._KST).date()
    mk = lambda no, line: {"report_nm": "단일판매ㆍ공급계약체결", "rcept_no": no, "corp_code": "1", "category": "계약", "detail": [line, "기간: x"]}      # noqa: E731
    store = {today - timedelta(days=5): [mk("a", bad[0]), mk("b", good[1])], today - timedelta(days=141): [mk("c", bad[2]), {**mk("d", ""), "detail": []}]}
    asked = []
    monkeypatch.setattr(df, "_backfill_unparsed_due", lambda: True)
    monkeypatch.setattr(df, "_backfill_unparsed_stamp", lambda s: None)
    monkeypatch.setattr(df, "_dart_api_key", lambda: "K")
    monkeypatch.setattr(df, "clear_doc_fail_cache", lambda: 0)
    monkeypatch.setattr(df, "load_archive", lambda d: store.get(d))
    monkeypatch.setattr(df, "save_archive", lambda d, x: None)
    monkeypatch.setattr(df, "_budget_today", lambda: 0)
    monkeypatch.setattr(df, "_budget_add", lambda n: None)
    monkeypatch.setattr(df.time, "sleep", lambda s: None)
    monkeypatch.setattr(df, "_extract_detail", lambda nm, no, *a: asked.append(no) or {"lines": ["계약금액: 11.2억원 (매출액대비 11.20%)", "기간: x"]})
    assert df.backfill_unparsed_once_if_needed()["fixed"] == 2 and asked == ["a", "c"]
    assert store[today - timedelta(days=141)][0]["detail"][0].startswith("계약금액: 11.2억")


def test_sec_gets_the_name_it_asks_for():
    from bot.edgar_client import _UA
    assert cm._agent("https://www.sec.gov/Archives/x.htm") == _UA
    assert all("source-checker" in cm._agent(u) for u in ("https://notsec.gov/x", "https://sec.gov.evil.com/x", "https://www.hankyung.com/x"))


def test_the_check_says_why_answers_were_dropped(monkeypatch, tmp_path):
    from bot.ai_stack import CHAINS
    c = CHAINS[2]
    monkeypatch.setattr(type(c), "db_path", lambda s: tmp_path / "x.db")
    con = c.connect()
    row = {"tk": "NVDA", "part": c.PARTS[0].key, "stage": "plan", "ym": "2020-01"}
    c.scan(con, now=datetime(2027, 1, 4, 14, tzinfo=cm.KST), ask=lambda *a, **k: (json.dumps([row, row]), "", "Gemini"))
    assert json.loads(cm._meta(con, "scan_drop")) == [["최근 소식이 아님", 2]]
    con.close()
    out = []
    c.check(out.append)
    assert "   버린 까닭 2건 — 최근 소식이 아님" in out

