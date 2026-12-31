"""재무부 미국채 곡선 사다리 (2026-12-02 일일 감사 ❌ 4건 — `202612:http404 ·
202611:http404`). 같은 날 VM 실측: 옛 XML·연 CSV 둘 다 404, 재무부 표 화면
스크립트가 정적 파일(current-month · 연도 아카이브)을 부른다 → 실측으로 동작하는
CSV 사다리가 1순위, 옛 XML 은 맨 뒤 단(죽은 주소에 달마다 404 를 헛돌리지 않게).
사다리 순서·'그 달 행이 있나' 판정·단별 사유·일시 실패에서 멈춤을 잰다."""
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


def _stub(monkeypatch, xml_code, csv=None, csv_code=200, exc=None,
          by_tag=None):
    calls = []

    def get(url, **kw):
        calls.append(url)
        if exc:
            raise exc
        if "pages/xml" in url:
            return _R(xml_code, "")
        if by_tag:
            for key, (code, body) in by_tag.items():
                if key in url:
                    return _R(code, body)
            return _R(404, "")
        return _R(csv_code, csv or "")
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(ty, "_CACHE", {})
    monkeypatch.setattr(ty, "_FAIL", {})
    monkeypatch.setattr(ty, "_RETRY_GAP_SEC", 0.0)
    return calls


def test_csv_first_rung_answers_and_dead_xml_is_never_asked(monkeypatch):
    calls = _stub(monkeypatch, 404, _CSV)
    out = ty.fetch_daily_curve("202611")
    assert set(out) == {"2026-11-28", "2026-11-26"}      # 12월 행은 다른 달
    assert out["2026-11-28"] == {"DGS2": 3.5, "DGS10": 4.01, "DGS30": 4.6,
                                 "T10Y2Y": round(4.01 - 3.5, 2)}
    assert "DGS10" not in out["2026-11-26"]               # 빈 칸은 값이 아니다
    assert "T10Y2Y" not in out["2026-11-26"]
    assert ty.last_fail("202611") is None
    # 첫 단(current-month)이 그 달 행을 줬으면 뒤 단도, 죽은 XML 도 안 묻는다
    assert len(calls) == 1
    assert "current-month/par-yield-curve/csv" in calls[0]


def test_ladder_moves_on_when_current_month_lacks_the_month(monkeypatch):
    cur = 'Date,"2 Yr","10 Yr","30 Yr"\n12/01/2026,3.51,4.02,4.61\n'
    arc = 'Date,"2 Yr","10 Yr","30 Yr"\n11/28/2026,3.50,4.01,4.60\n'
    calls = _stub(monkeypatch, 404, by_tag={
        "current-month": (200, cur),
        "par-yield-curve-rates-2026.csv": (200, arc)})
    assert ty.fetch_daily_curve("202612")["2026-12-01"]["DGS10"] == 4.02
    calls.clear()
    out = ty.fetch_daily_curve("202611")
    assert out == {"2026-11-28": {"DGS2": 3.5, "DGS10": 4.01, "DGS30": 4.6,
                                  "T10Y2Y": 0.51}}
    assert calls[-1].endswith(
        "daily-treasury-rate-archives/par-yield-curve-rates-2026.csv")
    assert not any("pages/xml" in u for u in calls)


def test_both_fail_record_both_reasons(monkeypatch):
    _stub(monkeypatch, 404, csv_code=404)
    assert ty.fetch_daily_curve("202612") == {}
    assert ty.last_fail("202612") == (
        "cur:http404·arc:http404·old:http404·xml:http404")


def test_csv_without_month_rows_says_zero_rows(monkeypatch):
    _stub(monkeypatch, 404, _CSV)
    assert ty.fetch_daily_curve("202610") == {}
    assert ty.last_fail("202610") == "cur:0행·arc:0행·old:0행·xml:http404"


def test_timeout_stops_the_ladder_instead_of_waiting_on_every_rung(monkeypatch):
    """일시 실패는 같은 호스트의 다음 단에서도 같다 — 렌더 경로 대기가 단 수만큼
    늘지 않게 첫 단에서 멈춘다(#116)."""
    calls = _stub(monkeypatch, 200, _CSV, exc=requests.Timeout("slow"))
    assert ty.fetch_daily_curve("202611") == {}
    assert ty.last_fail("202611") == "cur:timeout"
    assert len(calls) == 1


def test_legacy_xml_is_the_last_rung_and_still_parses(monkeypatch):
    """원천이 옛 XML 을 되살리면 맨 뒤 단이 받는다 — CSV 단이 전부 4xx 일 때만."""
    xml = ("<feed><entry><content><m:properties>"
           "<d:NEW_DATE>2026-11-28T00:00:00</d:NEW_DATE>"
           "<d:BC_2YEAR>3.50</d:BC_2YEAR><d:BC_10YEAR>4.01</d:BC_10YEAR>"
           "</m:properties></content></entry></feed>")
    calls = []

    def get(url, **kw):
        calls.append(url)
        return _R(200, xml) if "pages/xml" in url else _R(404, "")
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(ty, "_CACHE", {})
    monkeypatch.setattr(ty, "_FAIL", {})
    assert ty.fetch_daily_curve("202611")["2026-11-28"]["DGS10"] == 4.01
    assert len(calls) == len(ty._CSV_URLS) + 1
    assert "pages/xml" in calls[-1]
    assert ty.last_fail("202611") is None


def test_csv_header_without_date_column_is_empty():
    assert ty.parse_csv("foo,bar\n1,2\n", "202611") == {}
    assert ty.parse_csv("", "202611") == {}


# 2026-12-02 VM 실측 원문(머리행·행 그대로, #155 픽스처는 원천이 실제로 보내는
# 모양대로). 11/30 값은 같은 날 FRED 화면값(2Y 4.74 · 10Y 4.93 · 30Y 5.31)과 같았다.
_REAL = ('Date,"1 Mo","1.5 Month","2 Mo","3 Mo","4 Mo","6 Mo","1 Yr","2 Yr",'
         '"3 Yr","5 Yr","7 Yr","10 Yr","20 Yr","30 Yr"\n'
         "12/01/2026,4.30,4.32,4.30,4.32,4.41,4.52,4.69,4.84,4.85,4.89,4.96,"
         "5.06,5.46,5.41\n"
         "11/30/2026,4.28,4.29,4.31,4.32,4.40,4.50,4.64,4.74,4.74,4.76,4.83,"
         "4.93,5.35,5.31\n")


def test_real_archive_csv_parses_to_fred_matching_values():
    nov = ty.parse_csv(_REAL, "202611")
    assert nov == {"2026-11-30": {"DGS2": 4.74, "DGS10": 4.93, "DGS30": 5.31,
                                  "T10Y2Y": 0.19}}
    dec = ty.parse_csv(_REAL, "202612")
    assert dec["2026-12-01"]["DGS10"] == 5.06
    assert dec["2026-12-01"]["DGS2"] == 4.84


def test_real_shape_pulls_one_day_ahead_of_fred(monkeypatch):
    """화면 경로 판정: FRED 11-30 → 재무부 12-01 로 당긴다(ok)."""
    from datetime import date

    class Day(date):                                             # 표가 2026-12 것이다(#425)
        @classmethod
        def today(cls):
            return cls(2026, 12, 2)
    monkeypatch.setattr(ty, "date", Day)
    _stub(monkeypatch, 404, by_tag={
        "current-month": (200, _REAL.split("11/30")[0]),
        "par-yield-curve-rates-2026.csv": (200, _REAL)})
    code, d = ty.fresher_diag("2026-11-30", 4.93, "DGS10")
    assert code == "ok", (code, d)
    assert d["newer"][0] == "2026-12-01"
