"""재무부 월 XML 이 4xx 면 CSV 단으로 내려간다 (2026-12-02 일일 감사 ❌ 4건 —
`202612:http404 · 202611:http404`). 주소가 실제로 옮겨 갔는지는 재지 못했다
(샌드박스가 home.treasury.gov 를 막는다) — 이 테스트는 사다리와 사유 배선만 잰다."""
import requests

import bot.treasury_yield_client as ty

_CSV = ('﻿Date,"1 Mo","2 Yr","3 Yr","10 Yr","20 Yr","30 Yr"\n'
        "12/01/2026,4.10,3.51,3.55,4.02,4.50,4.61\n"
        "11/28/2026,4.11,3.50,3.54,4.01,4.49,4.60\n"
        "11/26/2026,4.12,3.49,3.53,,4.48,4.59\n")


class _R:
    def __init__(self, code, text=""):
        self.status_code, self.text = code, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


def _stub(monkeypatch, xml_code, csv=None, csv_code=200, exc=None):
    calls = []

    def get(url, **kw):
        calls.append(url)
        if "pages/xml" in url:
            if exc:
                raise exc
            return _R(xml_code, "")
        return _R(csv_code, csv or "")
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(ty, "_CACHE", {})
    monkeypatch.setattr(ty, "_FAIL", {})
    monkeypatch.setattr(ty, "_RETRY_GAP_SEC", 0.0)
    return calls


def test_xml_404_falls_back_to_csv_month_rows(monkeypatch):
    calls = _stub(monkeypatch, 404, _CSV)
    out = ty.fetch_daily_curve("202611")
    assert set(out) == {"2026-11-28", "2026-11-26"}      # 12월 행은 다른 달
    assert out["2026-11-28"] == {"DGS2": 3.5, "DGS10": 4.01, "DGS30": 4.6,
                                 "T10Y2Y": round(4.01 - 3.5, 2)}
    assert "DGS10" not in out["2026-11-26"]               # 빈 칸은 값이 아니다
    assert "T10Y2Y" not in out["2026-11-26"]
    assert ty.last_fail("202611") is None
    assert any("_format=csv" in u and "/2026/" in u for u in calls)


def test_both_fail_record_both_reasons(monkeypatch):
    _stub(monkeypatch, 404, csv_code=404)
    assert ty.fetch_daily_curve("202612") == {}
    assert ty.last_fail("202612") == "http404·csv:http404"


def test_csv_without_month_rows_says_zero_rows(monkeypatch):
    _stub(monkeypatch, 404, _CSV)
    assert ty.fetch_daily_curve("202610") == {}
    assert ty.last_fail("202610") == "http404·csv:0행"


def test_timeout_does_not_double_wait_on_csv(monkeypatch):
    calls = _stub(monkeypatch, 200, _CSV, exc=requests.Timeout("slow"))
    assert ty.fetch_daily_curve("202611") == {}
    assert ty.last_fail("202611") == "timeout"
    assert not any("_format=csv" in u for u in calls)


def test_xml_success_never_touches_csv(monkeypatch):
    xml = ("<feed><entry><content><m:properties>"
           "<d:NEW_DATE>2026-11-28T00:00:00</d:NEW_DATE>"
           "<d:BC_2YEAR>3.50</d:BC_2YEAR><d:BC_10YEAR>4.01</d:BC_10YEAR>"
           "</m:properties></content></entry></feed>")
    calls = []

    def get(url, **kw):
        calls.append(url)
        return _R(200, xml)
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(ty, "_CACHE", {})
    monkeypatch.setattr(ty, "_FAIL", {})
    assert ty.fetch_daily_curve("202611")["2026-11-28"]["DGS10"] == 4.01
    assert len(calls) == 1


def test_csv_header_without_date_column_is_empty():
    assert ty.parse_csv("foo,bar\n1,2\n", "202611") == {}
    assert ty.parse_csv("", "202611") == {}
