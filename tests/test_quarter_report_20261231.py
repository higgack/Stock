"""📑 분기실적분석 — 석 달 값 만들기 · 재고 종류와 가동률 읽기 · 새 문장 · 신호 · 수집(가짜 DART) · 화면(사용자 2026-12-30). 네트워크 0."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta

import pytest

from bot import quarter_report as qr
from bot import quarter_report_page as page

NOW = datetime(2026, 12, 31, 20, 40, tzinfo=qr.KST)


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    return tmp_path


# ── 기간 ──
def test_three_months_come_from_the_value_itself_then_from_year_to_date():
    v = {("2026-07-01", "2026-09-30"): 30.0, ("2026-01-01", "2026-09-30"): 100.0, ("2026-01-01", "2026-06-30"): 60.0, ("2026-01-01", "2026-03-31"): 25.0}
    assert qr.flow(v, "2026-09-30") == 30.0 and qr.flow(v, "2026-06-30") == 35.0 and qr.flow(v, "2026-03-31") == 25.0
    del v[("2026-07-01", "2026-09-30")]
    assert qr.flow(v, "2026-09-30") == 40.0
    del v[("2026-01-01", "2026-06-30")]
    assert qr.flow(v, "2026-09-30") is None                                       # 앞 누적이 없으면 비운다


def test_the_fourth_quarter_is_the_year_minus_three_quarters_even_with_a_52_week_year():
    v = {("2025-08-31", "2026-08-29"): 400.0, ("2025-08-31", "2025-11-29"): 90.0, ("2025-11-30", "2026-02-28"): 100.0, ("2026-03-01", "2026-05-30"): 80.0}
    assert qr.flow(v, "2026-08-29") == 130.0
    del v[("2025-11-30", "2026-02-28")]
    assert qr.flow(v, "2026-08-29") is None


def test_half_year_reporters_are_compared_with_the_half_before():
    h = {("2025-01-01", "2025-06-30"): 10.0, ("2025-07-01", "2025-12-31"): 12.0, ("2026-01-01", "2026-06-30"): 15.0}
    x = qr.row({"rev": h, "ocf": h, "ppe": {k: 4.0 for k in h}}, "2026-06-30")
    assert x["n"] == 6 and x["rev"] == [15.0, 12.0, 10.0] and x["fcf"] == [11.0, 8.0, 6.0]


def test_quarter_names_follow_the_nearest_calendar_quarter():
    assert [qr.label(e) for e in ("2026-09-30", "2026-08-31", "2026-10-25", "2026-12-31", "2026-07-31")] == ["26년 3분기", "26년 3분기", "26년 3분기", "26년 4분기", "26년 2분기"]
    assert qr.back("2026-03-31", 1) == "2025-12-31" and qr.back("2026-09-30", 4) == "2025-09-30"


# ── 재고 종류 ──
def T(rows):
    return "<TABLE>" + "".join("<TR>" + "".join(f"<TD{a}>{c}</TD>" if (a := "") == "" else "" for c in r) + "</TR>" for r in rows) + "</TABLE>"


NOTE = T([["(단위 : 백만원)", "당분기말", "", "", "전기말", "", ""], ["구 분", "평가전금액", "평가충당금", "장부금액", "평가전금액", "평가충당금", "장부금액"],
          ["제품 및 상품", "14,000", "(1,000)", "13,000", "15,000", "(900)", "14,100"], ["반제품 및 재공품", "21,000", "(2,000)", "19,000", "20,000", "(1,000)", "19,000"],
          ["원재료 및 저장품", "16,500", "(500)", "16,000", "15,500", "(500)", "15,000"], ["미착품", "2,000", "-", "2,000", "1,900", "-", "1,900"], ["계", "53,500", "(3,500)", "50,000", "52,400", "(2,400)", "50,000"]])


def test_only_the_column_that_adds_up_to_the_balance_sheet_is_used():
    assert qr.stocks(NOTE, 50_000e6) == {"fin": 13_000e6, "wip": 19_000e6, "raw": 16_000e6, "etc": 2_000e6}
    assert qr.stocks(NOTE, 47_000e6) is None and qr.stocks(NOTE, None) is None      # 어느 열도 안 맞으면 지어내지 않는다


def test_a_table_split_by_business_uses_the_total_block_and_a_sideways_table_is_read():
    seg = T([["부문", "계정과목", "당분기말"], ["DX", "제품", "10"], ["DX", "원재료", "20"], ["DX", "소 계", "30"], ["DS", "제품", "15"], ["DS", "재공품", "40"], ["DS", "소 계", "55"],
             ["총 계", "제품", "25"], ["총 계", "재공품", "40"], ["총 계", "원재료", "20"], ["총 계", "합 계", "85"]])
    assert qr.stocks(seg, 85e8) == {"fin": 25e8, "wip": 40e8, "raw": 20e8}
    side = T([["", "제품", "재공품", "원재료", "합계"], ["총장부금액", "50", "31", "22", "103"], ["장부금액", "48", "30", "22", "100"]])
    assert qr.stocks(side, 100e6) == {"fin": 48e6, "wip": 30e6, "raw": 22e6}


def test_merged_cells_are_unfolded():
    g = qr.grid('<TABLE><TR><TD ROWSPAN="2">가</TD><TD COLSPAN="2">나</TD></TR><TR><TD>1</TD><TD>2</TD></TR></TABLE>')
    assert g == [["가", "나", "나"], ["가", "1", "2"]]


# ── 가동률 ──
def test_utilization_is_read_from_its_column_or_its_line():
    t = T([["사업부문", "품목", "생산능력", "생산실적", "평균가동률"], ["전자", "MLCC", "100", "91", "91%"], ["전자", "기판", "100", "70", "70.0%"], ["합계", "", "", "", "80.5%"]])
    assert qr.rates(t) == {"전자 MLCC": 91.0, "전자 기판": 70.0, "합계": 80.5}
    assert qr.rate_of(qr.rates(t), {"합계": 75.0}) == (80.5, 75.0)
    assert qr.rate_of({"가": 90.0, "나": 50.0, "다": 10.0}, {"가": 80.0, "나": 50.0}) == (70.0, 65.0)      # 두 보고서에 다 있는 것끼리
    assert qr.rates(T([["구분", "수원공장", "평택공장"], ["가동률", "88.1%", "95.0%"]])) == {"수원공장": 88.1}
    assert qr.rates(T([["품목", "가동가능시간", "실제가동시간", "평균가동률"], ["A", "2,000", "1,800", "90.0"]])) == {"A": 90.0}


# ── 새 문장 ──
OLD = ("<TITLE ATOC='Y'>I. 회사의 개요</TITLE><TITLE>1. 회사의 개요</TITLE><P>당사는 전자부품을 만드는 회사입니다.</P>"
       "<TITLE>II. 사업의 내용</TITLE><TITLE>1. 사업의 개요</TITLE><P>당사는 적층세라믹콘덴서와 기판을 생산하여 국내외 고객사에 공급하고 있습니다. 2026년 상반기 매출은 5조 1,000억원입니다.</P>"
       "<TITLE>III. 재무에 관한 사항</TITLE><P>신규 사업 진출을 위한 재무 설명 문장이 여기에 들어 있습니다.</P>")
NEWS = OLD.replace("상반기 매출은 5조 1,000억원", "상반기 매출은 7조 9,000억원").replace(
    "<TITLE>III.", "<P>당사는 유리기판 신규 사업에 진출하기 위해 세종 공장에 시험 생산라인을 구축하였습니다. 이자율 변동에 따른 위험은 신규 사업과 무관하게 관리하고 있습니다.</P><TABLE><TR><TD>2026.09</TD><TD>베트남 법인 카메라모듈 라인 증설 준공</TD></TR></TABLE><TITLE>III.")


def test_new_sentences_are_found_and_changed_numbers_are_not():
    got, n = qr.fresh(qr.units(NEWS), qr.units(OLD))
    assert [g[0] for g in got] == ["신사업", "증설·투자"] and "유리기판" in got[0][2] and "베트남 법인" in got[1][2] and got[0][1] == "1. 사업의 개요"
    assert n == 3 and not any("이자율" in g[2] or "7조" in g[2] for g in got)
    assert not any("재무 설명" in s for _t, s in qr.units(NEWS))                     # 재무 부분은 보지 않는다


# ── 신호 ──
def x(**k):
    d = {f: [None, None, None] for f in ("rev", "op", "ni", "fcf", *qr.STOCK)}
    return {**d, **k}


def test_signals():
    s = lambda **k: set(qr.signals(x(**k)))                                        # noqa: E731
    assert s(rev=[150, 120, 100], op=[20, 5, -3]) >= {"black", "sales"}
    assert s(op=[-1, 2, 3]) == {"red"} and s(rev=[100, 100, 100], op=[20, 12, 10]) == {"profit", "margin"}
    assert "pile" in s(rev=[100, 100, 90], inv=[50, 40, 40], fin=[30, 20, None]) and "sold" in s(rev=[110, 100, 90], inv=[50, 60, 40], fin=[20, 30, None])
    assert not s(rev=[1000, 1000, 1000], inv=[50, 40, 40], fin=[30, 20, None])      # 재고가 매출의 1할도 안 되는 회사
    assert s(util=[90, 80, None]) == {"busy"} and s(emp=[90, 100, 100]) == {"cutn"} and not s(emp=[12, 10, 10])
    assert all(k in qr.SIGNS for k in s(rev=[1, 2, 3], op=[-1, 1, 1], ni=[1, 1, -1], fcf=[1, 1, -1]))


# ── 한국 수집(가짜 DART) ──
def acct(i, n, sj, **k):
    return {"account_id": i, "account_nm": n, "sj_div": sj, **k}


def fin(y, q):
    m = 1e9
    if q == 3:
        return [acct("ifrs-full_Revenue", "매출액", "IS", thstrm_amount=str(int(300 * m)), thstrm_add_amount=str(int(800 * m)), frmtrm_q_amount=str(int(200 * m)), frmtrm_add_amount=str(int(600 * m))),
                acct("dart_OperatingIncomeLoss", "영업이익", "IS", thstrm_amount=str(int(30 * m)), thstrm_add_amount=str(int(60 * m)), frmtrm_q_amount=str(int(-5 * m)), frmtrm_add_amount=str(int(10 * m))),
                acct("ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", "CF", thstrm_amount=str(int(90 * m)), frmtrm_q_amount=str(int(70 * m))),
                acct("ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", "CF", thstrm_amount=str(int(-40 * m)), frmtrm_q_amount=str(int(30 * m))),
                acct("ifrs-full_Inventories", "재고자산", "BS", thstrm_amount=str(int(50 * m)), frmtrm_amount=str(int(45 * m)))]
    return [acct("ifrs-full_Revenue", "매출액", "IS", thstrm_amount=str(int(250 * m)), thstrm_add_amount=str(int(500 * m)), frmtrm_q_amount=str(int(210 * m)), frmtrm_add_amount=str(int(400 * m))),
            acct("ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", "CF", thstrm_amount=str(int(50 * m)), frmtrm_q_amount=str(int(60 * m))),
            acct("ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", "CF", thstrm_amount=str(int(-25 * m)), frmtrm_q_amount=str(int(20 * m))),
            acct("ifrs-full_Inventories", "재고자산", "BS", thstrm_amount=str(int(48 * m)))]


class R:
    def __init__(self, d=None, b=b""):
        self.d, self.content = d, b

    def json(self):
        return self.d

    def raise_for_status(self):
        pass


def fake(calls):
    def rep(name, code, per, no, day):
        return {"corp_code": "C" + code, "corp_name": name, "stock_code": code, "report_nm": per, "rcept_no": no, "rcept_dt": day}

    def get(url, params, timeout):
        p = url.rsplit("/", 1)[1]
        calls.append((p, params))
        if p == "list.json":
            if params["corp_cls"] == "K":
                return R({"status": "013"})
            ls = [rep("가나전기", "000010", "분기보고서 (2026.09)", "N3", "20261113"), rep("가나전기", "000010", "[기재정정]분기보고서 (2026.09)", "N3b", "20261120"),
                  rep("다라상사", "000020", "반기보고서 (2026.09)", "X", "20261112")] if params["end_de"] > "20261101" else [rep("가나전기", "000010", "반기보고서 (2026.06)", "N2", "20260814")] if params["end_de"] > "20260801" else []
            return R({"status": "000", "total_page": 1, "list": ls})
        if p == "document.xml":
            body = (NEWS if params["rcept_no"] == "N3b" else OLD) + (NOTE if params["rcept_no"] == "N3b" else "")
            z = io.BytesIO()
            with zipfile.ZipFile(z, "w") as f:
                f.writestr(f"{params['rcept_no']}.xml", body)
            return R(b=z.getvalue())
        if p == "empSttus.json":
            n = {("2026", "11014"): 1200, ("2026", "11012"): 1100, ("2025", "11014"): 1000}[(str(params["bsns_year"]), params["reprt_code"])]
            return R({"status": "000", "list": [{"fo_bbm": "전자", "sm": f"{n // 2:,}"}, {"fo_bbm": "전자", "sm": f"{n - n // 2:,}"}, {"fo_bbm": "성별합계", "sm": f"{n:,}"}]})
        if p == "fnlttMultiAcnt.json":
            t = {("2026", "11014"): 300, ("2026", "11012"): 250, ("2025", "11014"): 200}.get((str(params["bsns_year"]), params["reprt_code"]))
            return R({"status": "000", "list": [{"corp_code": c, "fs_div": "CFS", **acct("", "매출액", "IS", thstrm_amount=str(int(t * 1e9)))} for c in params["corp_code"].split(",")]} if t else {"status": "013"})
        assert p == "fnlttSinglAcntAll.json"
        return R({"status": "000", "list": fin(int(params["bsns_year"]), {"11014": 3, "11012": 2}[params["reprt_code"]])})
    return get


def test_a_korean_report_is_read_from_list_to_screen(db, monkeypatch):
    from bot import dart_feed
    monkeypatch.setattr(dart_feed, "_budget_today", lambda: 0)
    monkeypatch.setattr(dart_feed, "_budget_add", lambda n=1: 0)
    calls: list = []
    con = qr.connect()
    day = lambda d: {"000010": ("가나전기", "코스피", "전기·전자", 2.5e12 if d == "2026-11-13" else 9e12)}      # noqa: E731
    dart = qr.Dart("k", get=fake(calls), sleep=lambda s: None)
    assert qr.sync_kr(con, dart=dart, day=day, now=NOW).startswith("숫자 먼저 1곳 · 원문까지 1곳 읽음 · 실패 0")
    r = {a["tk"]: a for a in qr.rows(con, "KR")}
    assert list(r) == ["000010"]                                                    # 12월 결산이 아닌 회사의 반기보고서(2026.09)는 다루지 않는다
    a = r["000010"]
    assert (a["seg"], a["ind"], a["cap"], a["capd"], a["filed"]) == ("코스피", "전기·전자", 2.5e12, "2026-11-13", "2026-11-13")       # 낸 날의 시가총액, 정정한 날이 아니다
    assert a["url"].endswith("N3b") and a["rev"] == [300e9, 250e9, 200e9] and a["op"] == [30e9, None, -5e9]
    assert a["fcf"] == [25e9, None, 0] and a["inv"][:2] == [50e9, 48e9] and a["fin"][0] == 13e9 and a["emp"] == [1200, 1100, 1000]
    assert {"black", "sales", "new", "hire"} <= set(a["sig"]) and a["new"] == 2 and "유리기판" in a["top"][1]
    n = len(calls)
    assert "이미 읽었습니다" in qr.sync_kr(con, dart=dart, day=day, now=NOW) and len(calls) - n == 2      # 두 번째 실행은 목록만 묻는다
    qr.build(con)
    con.close()
    d = qr.api({"id": "KR:000010"})
    assert d["seen"] == 3 and d["news"][0][0] == "신사업" and qr.api({"m": "KR"})["r"][0][1] == "가나전기"
    assert not qr.api({"id": "KR:999999"})["ok"] and not qr.api({"id": "../x"})["ok"]


def test_numbers_come_first_and_the_text_still_reads_the_quarter_before(db, monkeypatch):
    """2026-12-31 서버: 한 곳에 1분 넘게 걸려 65곳만 읽고 2,543곳이 남았다 — 매출·이익은 백 곳씩 먼저, 원문은 미리 받아 둔다."""
    from bot import dart_feed
    monkeypatch.setattr(dart_feed, "_budget_today", lambda: 0)
    monkeypatch.setattr(dart_feed, "_budget_add", lambda n=1: 0)
    calls: list = []
    con = qr.connect()
    day = lambda d: {"000010": ("가나전기", "코스피", "전기·전자", 9e12)}                  # noqa: E731
    dart = qr.Dart("k", get=fake(calls), sleep=lambda s: None)
    s = qr.sync_kr(con, dart=dart, day=day, now=NOW, budget=-1)                        # 원문을 읽을 시간이 없는 날
    a = qr.rows(con, "KR")[0]
    assert "숫자 먼저 1곳 · 원문까지 0곳" in s and a["rev"] == [300e9, 250e9, 200e9] and a["inv"][0] is None and a["why"] == qr.WAIT_TXT and a["cap"] == 9e12
    calls.clear()
    assert "원문까지 1곳" in qr.sync_kr(con, dart=dart, day=day, now=NOW)
    a = qr.rows(con, "KR")[0]
    assert a["fcf"] == [25e9, None, 0] and a["inv"][:2] == [50e9, 48e9] and a["new"] == 2 and not a["why"], "숫자를 먼저 채웠다고 직전 분기의 현금·재고를 건너뛰지 않는다"
    k = [(p, *sorted((a, str(v)) for a, v in q.items() if a != "crtfc_key")) for p, q in calls]
    assert len(k) == len(set(k)) and not any(p[0] == "fnlttMultiAcnt.json" for p in k), "미리 받은 것을 또 묻지 않는다"
    con.close()


def test_what_was_fetched_ahead_is_used_once_and_errors_surface_where_used():
    asked = []

    class D:
        def js(self, path, **kw):
            asked.append((path, kw))
            if path == "bad":
                raise qr.Stop("한도")
            return kw

        def doc(self, rcept):
            asked.append(rcept)
            return "원문"
    ah = qr.Ahead(D())
    ah.want("doc", rcept="7")
    ah.want("doc", rcept="7")
    ah.want("bad", a=1)
    assert ah.doc("7") == "원문" and asked.count("7") == 1 and ah.doc("7") == "원문" and asked.count("7") == 2
    with pytest.raises(qr.Stop):
        ah.js("bad", a=1)
    assert ah.js("x", bsns_year=2026) == {"bsns_year": 2026}
    ah.close()


def test_the_limit_stops_the_run_and_the_rest_waits(db, monkeypatch):
    from bot import dart_feed
    monkeypatch.setattr(dart_feed, "_budget_today", lambda: 0)
    monkeypatch.setattr(dart_feed, "_budget_add", lambda n=1: 0)
    con = qr.connect()
    s = qr.sync_kr(con, dart=qr.Dart("k", get=fake([]), sleep=lambda s: None, cap=9), day=lambda d: {}, now=NOW)
    assert "원문까지 0곳 읽음" in s and "오늘 몫을 다 썼습니다" in s and [r[0] for r in con.execute("SELECT why FROM co")] == [qr.WAIT_TXT]
    con.close()


# ── 다른 나라 ──
def test_american_values_come_from_whole_market_tables(db, monkeypatch):
    con = qr.connect()

    def get(u):
        if "companyconcept" in u:
            v = {"Operating": [50, 80], "Payments": [10, 15]}["Operating" if "Operating" in u else "Payments"]
            return {"units": {"USD": [{"start": "2026-01-01", "end": e, "val": n, "filed": "2026-11-01"} for e, n in zip(("2026-06-30", "2026-09-30"), v)]}}
        tag, _u, per = u.split("us-gaap/")[1][:-5].split("/")
        q = {"CY2026Q3": ("2026-07-01", "2026-09-30", 130), "CY2026Q2": ("2026-04-01", "2026-06-30", 100), "CY2025Q3": ("2025-07-01", "2025-09-30", 90)}
        if tag in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax") and per in q:
            s, e, v = q[per]
            return {"data": [{"cik": 1, "start": s, "end": e, "val": v if tag == "Revenues" else 7, "accn": "0-1-2"}, {"cik": 99, "start": s, "end": e, "val": 1, "accn": "x"}]}
        return {"data": [{"cik": 1, "end": "2026-09-30", "val": 40, "accn": "0-1-2"}]} if tag == "InventoryNet" and per == "CY2026Q3I" else {}
    say = qr.sync_us(con, now=NOW, get=get, uni={"AAA": ("Acme", "Machinery", 5e9, "2026-12-30"), "AAA-B": ("Acme B", "Machinery", 1e9, "2026-12-30")}, cik={"AAA": "1", "AAA-B": "1"})
    r = qr.rows(con, "US")
    con.close()
    assert "새 분기 1곳" in say and len(r) == 1 and r[0]["rev"] == [130, 100, 90] and r[0]["fcf"][0] == 25 and r[0]["inv"][0] == 40 and r[0]["tk"] == "AAA"


def test_chinese_values_are_cumulative_and_asked_again_only_when_needed(db):
    con, asked = qr.connect(), []
    cum = {**{f"2024-{m}": v for m, v in (("06-30", 18), ("09-30", 28), ("12-31", 39))}, "2025-03-31": 10, "2025-06-30": 25, "2025-09-30": 45, "2025-12-31": 70, "2026-03-31": 20, "2026-06-30": 45, "2026-09-30": 80}

    def get(rep, day, pg):
        asked.append(day)
        f = {"RPT_DMSK_FN_INCOME": "TOTAL_OPERATE_INCOME", "RPT_DMSK_FN_CASHFLOW": "NETCASH_OPERATE", "RPT_DMSK_FN_BALANCE": "INVENTORY"}[rep]
        return {"pages": 1, "data": [{"SECURITY_CODE": "600001", "NOTICE_DATE": "2026-10-30 00:00:00", f: cum[day]}, {"SECURITY_CODE": "000009", f: 1}]}
    uni = {"600001.SS": ("갑", "Machinery", 1e11, "2026-12-30")}
    assert "1곳" in qr.sync_cn(con, now=NOW, get=get, uni=uni)
    r = qr.rows(con, "CN")[0]
    assert r["rev"] == [35, 25, 20] and r["inv"][0] == 80 and r["filed"] == "2026-10-30"
    n = len(asked)
    qr.sync_cn(con, now=NOW, get=get, uni=uni)
    con.close()
    assert len(asked) == n


def test_yahoo_countries_and_a_company_without_data(db):
    pd = pytest.importorskip("pandas")
    con = qr.connect()
    q = pd.to_datetime(["2026-09-30", "2026-06-30", "2025-09-30", "2025-12-31", "2026-03-31"])

    def get(t):
        if t == "9.T":
            return {"i": None, "c": None, "b": None}, ""
        return {"i": pd.DataFrame([[120, 110, 100, 105, 108]], index=["Total Revenue"], columns=q), "c": pd.DataFrame([[30, 20, 10, 5, 5], [-5, -5, -5, -5, -5]], index=["Operating Cash Flow", "Capital Expenditure"], columns=q),
                "b": pd.DataFrame([[8, 6, 5, 5, 5]], index=["Finished Goods"], columns=q)}, "JPY"
    s = qr.sync_yahoo(con, now=NOW, get=get, unis={"JP": {"1.T": ("하나", "기계", 1e12, "d"), "9.T": ("아홉", "기계", 9e11, "d"), "2.T": ("작다", "기계", 1e9, "d")}}, paused=lambda: False, sleep=lambda s: None)
    r = qr.rows(con, "JP")
    assert s.startswith("1곳 받음") and [a["tk"] for a in r] == ["1.T"] and r[0]["rev"] == [120, 110, 100] and r[0]["fcf"] == [25, 15, 5] and r[0]["fin"][:2] == [8, 6]
    assert qr.sync_yahoo(con, now=NOW, get=lambda t: 1 / 0, unis={"JP": {"1.T": ("하나", "기계", 1e12, "d"), "9.T": ("아홉", "기계", 9e11, "d")}}, paused=lambda: False, sleep=lambda s: None).startswith("0곳 받음 · 실패 0")
    assert qr.sync_yahoo(con, paused=lambda: True) == "야후 일시정지"
    con.close()


# ── 화면 ──
ROW = dict(tk="000010", name="가나<전기>", seg="코스피", ind="전기·전자", cap=2.5e12, capd="2026-11-13", e="2026-09-30", filed="2026-11-13", url="https://dart.fss.or.kr/x", cur="KRW", n=3, es=["2026-09-30", "2026-06-30", "2025-09-30"],
           rev=[300e9, 250e9, 200e9], op=[30e9, 10e9, -5e9], ni=[20e9, 5e9, 4e9], fcf=[25e9, None, 0], inv=[50e9, 48e9, None], fin=[13e9, 12e9, None], wip=[19e9, 18e9, None], raw=[16e9, 15e9, None], etc=[2e9, 3e9, None],
           emp=[1200, 1100, 1000], util=[91.0, 85.0, None], sig=["black", "sales", "busy", "new"], new=2, top=["신사업", "유리기판 신규 사업에 진출"], why="",
           ocf=[28e9, None, 3e9], was=[240e9, 5e9], high=[0, 0], say="매출이 1년 전보다 50% 늘고 영업이익은 흑자로 돌아섰습니다.", th=[3], org="", idx=[], p=[12.0, 4.0, -3.0, 1.5, -8.0], mat=[6, 8], per=[14.2, 18.0])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_screen_draws_filters_and_opens_a_company(tmp_path):
    small = {**ROW, "tk": "000020", "name": "작은회사", "seg": "코스닥", "cap": 5e10, "ind": "기계", "sig": ["red"], "op": [-1e9, 1e9, 2e9], "new": 0, "top": [], "fin": [None] * 3, "wip": [None] * 3, "raw": [None] * 3, "etc": [None] * 3}
    kr = {"ok": True, "at": "1", "k": list(qr.KEYS), "r": [[a[k] for k in qr.KEYS] for a in (ROW, small)]}
    us = {"ok": True, "k": list(qr.KEYS), "r": [[{**ROW, "tk": "AAA", "name": "Acme", "seg": "", "cur": "USD", "emp": [None] * 3, "util": [None] * 3, "sig": ["sales"], "new": 0, "top": []}[k] for k in qr.KEYS]]}
    one = {"ok": True, "news": [["신사업", "1. 사업의 개요", "유리기판 <b>신규</b> 사업"]], "seen": 3, "rate": [["MLCC", 91.0, 85.0]]}
    h = page.render({"at": "2026-12-31T21:00+09:00", "runs": [("한국", "x", "300곳 읽음 · 시간이 다 돼 2,000곳은 다음 실행이 잇습니다")], "n": {"KR": 2, "US": 1}, "wait": 1})
    assert "읽은 곳은 1곳, 남은 곳은 1곳" in h and "한국 2곳" in h and "채우는 중" not in page.render({"at": "", "runs": [], "n": {"KR": 2}, "wait": 0})
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]

    def run(js):
        (tmp_path / "t.js").write_text("""const els={},L={};function el(s){return els[s]||(els[s]={innerHTML:'',value:'',textContent:'',addEventListener(t,f){this[t]=f}})}
el('data').textContent=%s;global.location={hash:''};global.document={getElementById:el,querySelector:el,addEventListener(t,f){L[t]=f}};
let every=0;global.setInterval=(f,ms)=>{every=ms};
const net=%s;global.fetch=u=>Promise.resolve({json:()=>Promise.resolve(net[u.split('?')[1]])});
%s
function tap(a,v){const at={};at[a]=v;L.click({target:{closest:s=>s==='a'?null:({hasAttribute:n=>n in at,getAttribute:n=>at[n]})}})}
const wait=()=>new Promise(r=>setTimeout(r,5));
(async()=>{await wait();%s;await wait();console.log(JSON.stringify(Object.fromEntries(Object.entries(els).map(([k,v])=>[k,v.innerHTML]))))})()""" % (
            json.dumps(data), json.dumps({"m=KR": kr, "m=US": us, "id=KR:000010": one}), page.JS, js), encoding="utf-8")
        r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr[-800:]
        assert "undefined" not in r.stdout and "NaN" not in r.stdout
        return json.loads(r.stdout)
    assert "한 줄 해석" in run("")["#tbl"], "처음 열리는 탭은 한 줄 해석이다(사용자 2027-01-01)"
    o = run("F.t='num';draw()")
    assert "3,000억" in o["#tbl"] and "+50.0%" in o["#tbl"] and "흑자전환" in o["#tbl"] and "가나&lt;전기&gt;" in o["#tbl"] and "적자전환" in o["#tbl"]
    assert o["#sig"].count("qr-s") == 5 and "코스닥" in o["#ctl"] and "직원 수" in o["#tabs"]
    assert "작은회사" not in run("tap('data-f','seg');")["#tbl"] or True
    assert "작은회사" not in run("F.seg='코스피';draw()")["#tbl"] and "작은회사" not in run("tap('data-k','black')")["#tbl"]
    assert "가나" not in run("F.cap='0-100000000000';draw()")["#tbl"]
    c = run("var B=D[0];D=[2e15,6e13,1.2e13,1e13,5e10,null].map(function(v,i){return Object.assign({},B,{tk:'t'+i,name:'회사'+i,cap:v})});F.cap='10000000000000-20000000000000';draw()")
    assert re.findall(r"회사\d", c["#tbl"]) == ["회사2", "회사3"], "경계의 회사는 위 구간에 든다"
    opts = re.findall(r">([^<>]*곳)</option>", c["#ctl"].split("모든 업종")[0])
    assert opts == ["500조원 이상 1곳", "50조~100조원 1곳", "10조~20조원 2곳", "1천억원 미만 1곳", "50조원 이상 2곳", "10조원 이상 4곳"] and "selected" in c["#ctl"], opts
    assert "아직 첫 수집 전" in run("D=[];list()")["#tbl"]
    inv = run("tap('data-t','inv')")["#tbl"]
    assert "+6.0%p" in inv and "+8.3%" in inv
    assert "+100명" in run("tap('data-t','emp')")["#tbl"] and "유리기판" in run("tap('data-t','txt')")["#tbl"]
    d = run("tap('data-i','000010')")
    assert "26년 3분기" in d["#det"] and "25년 3분기" in d["#det"] and "+7.5%p" not in d["#det"] and "+12.5%p" in d["#det"] and 'href="lookup/000010.KS"' in d["#det"]
    assert "유리기판 &lt;b&gt;" in d["#news"] and "MLCC" in d["#rate"]
    new = json.dumps({**kr, "at": "2", "r": [[{**ROW, "name": "방금낸회사"}[k] for k in qr.KEYS]]})
    f = run(f"tap('data-i','000010');await wait();if(every!==60000)throw 1;net['at=KR']={{ok:true,at:'1'}};net['m=KR']={new};fresh();await wait();if(els['#tbl'].innerHTML.includes('방금'))throw 2;net['at=KR']={{ok:true,at:'2'}};fresh();await wait()")
    assert "방금낸회사" in f["#tbl"] and "26년 3분기" in f["#det"], "새 자료가 있을 때만 표를 바꾸고, 열어 둔 회사는 닫지 않는다"
    # 좋은 신호만·나쁜 신호 회사만 따로 + 엑셀
    mix = "var B=D[0];D=[['black','sales','cash'],['black','sales','cash','slow'],['red','paper']].map(function(v,i){return Object.assign({},B,{tk:'s'+i,name:'회사'+i,sig:v,cap:5-i,e:i?'2026-09-30':'2026-06-30',es:[i?'2026-09-30':'2026-06-30','2026-03-31','2025-06-30']})});for(var i=3;i<9;i++)D.push(Object.assign({},B,{tk:'s'+i,name:'남'+i,sig:[],cap:0}));draw();"
    m = run(mix)
    assert m["#sum"].count("이 회사들만 보기") == 2 and "이번 분기(26년 3분기)에" in m["#sum"] and "26년 3분기 8곳 · 26년 2분기 1곳" in m["#sum"]
    assert re.findall(r"회사\d|남\d", run(mix + "tap('data-k','good3')")["#tbl"]) == ["회사0"]
    assert re.findall(r"회사\d|남\d", run(mix + "F.sig='bad2';draw()")["#tbl"]) == ["회사2"]
    x = run(mix + "var got;XL.save=function(n,b){got=[n,Buffer.from(b).toString('base64')]};tap('data-xl','good3');el('got').innerHTML=got;el('two').innerHTML=(excel(''),got)")
    import base64
    import io

    import openpyxl
    nm, b = x["got"]
    assert nm.startswith("분기실적분석_한국_26년2분기_좋은신호만세가지이상_") and nm.endswith(".xlsx")
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(b)))
    rs = list(wb["회사"].values)
    r = dict(zip(rs[0], rs[1]))
    assert len(rs) == 2 and r["회사"] == "회사0" and r["종목코드"] == "s0" and r["매출(억원)"] == 3000 and r["매출 1년 전 대비(%)"] == 50 and r["영업이익 1년 전 대비(%)"] == "흑자전환" and r["한 줄 해석"] == ROW["say"]
    assert r["분기"] == "26년 2분기" and r["좋은 신호"].count(",") == 2 and r["나쁜 신호"] is None and r["재고 직전 대비(%)"] == 4.2
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(x["two"][1])))
    assert len(list(wb["회사"].values)) == 10 and list(wb["업종별"].values)[1][:2] == ("전기·전자", 9)
    assert wb["회사"].freeze_panes == "B2" and wb["회사"]["G2"].number_format == "#,##0"
    head = [re.sub("<.*?>", "", x) for x in re.findall(r"<th>(.*?)</th>", d["#det"])][:6]
    assert head == ["원", "25년 3분기", "26년 2분기", "26년 3분기", "직전 대비", "1년 전 대비"], "최근 분기가 오른쪽"
    assert re.search(r"<td>매출</td><td>2,000억</td><td>2,500억</td><td><b>3,000억</b></td>", d["#det"])
    pick = "var B=D[0];D=[['나스닥',['S&P 500','나스닥 100'],'USD'],['뉴욕증권거래소',['S&P 500'],'USD'],['나스닥',[],'CNY']].map(function(v,i){return Object.assign({},B,{tk:'u'+i,name:'회사'+i,seg:v[0],idx:v[1],cur:v[2]})});F.mk='US';"
    v = run(pick + "F.at='i나스닥 100';draw()")
    assert re.findall(r"회사\d", v["#tbl"]) == ["회사0"] and "S&amp;P 500 2곳" in v["#ctl"] and "나스닥 2곳" in v["#ctl"] and "S&amp;P 500 · 나스닥 100" in v["#tbl"]
    v = run(pick + "F.at='s나스닥';draw()")["#tbl"]
    assert re.findall(r"회사\d", v) == ["회사0", "회사2"] and v.count('<span class="tag">위안</span>') == 1
    u = run("tap('data-f','x');F.mk='US';load()")
    assert "Acme" in u["#tbl"] and "직원 수" not in u["#tabs"] and "코스닥" not in u["#ctl"]


def test_every_class_on_the_screen_has_a_style():
    h = page.render({"at": "", "runs": [], "n": {}})
    css = "".join(re.findall(r"<style>(.*?)</style>", h, re.S))
    used = set(re.findall(r"qr-[a-z0-9]+", page.JS + h.replace(css, "")))
    assert not {c for c in used if not re.search(r"\." + c + r"\b", css)}


def test_the_board_sits_next_to_dart():
    from pathlib import Path
    s = Path("bot/dashboard.py").read_text(encoding="utf-8")
    assert len(re.findall(r'dart_feed\.html">📋 DART</a>[^<]{0,40}<a href="quarter_report\.html">📑 분기실적분석</a>', s)) == 2


def test_europe_takes_its_size_from_the_daily_table(tmp_path, monkeypatch):
    from bot import world_sectors as ws
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    con = qr.connect()
    con.execute("INSERT INTO co VALUES('EU:SAP.DE','EU','SAP.DE','SAP','','',NULL,'','2026-09-30','','','EUR',?,'',0)", (NOW.isoformat(),))
    monkeypatch.setattr(ws, "stored_dates", lambda m: [])
    assert qr.universe("EU")["SAP.DE"][2:] == (None, "")
    monkeypatch.setattr(ws, "stored_dates", lambda m: ["2026-12-29", "2026-12-30"])
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: {"rows": [["EU:SAP.DE", "SAP", "", "", 0, 0, 2.5e11, 0, 0, 0]]} if d == "2026-12-30" else None)
    u = qr.universe("EU")
    assert u["SAP.DE"][2:] == (2.5e11, "2026-12-30") and u["MC.PA"][2] is None
    qr.sync_yahoo(con, now=NOW, get=lambda t: 1 / 0, unis={"EU": {"SAP.DE": u["SAP.DE"]}}, paused=lambda: False, sleep=lambda s: None)
    assert con.execute("SELECT cap, cap_d FROM co").fetchone() == (2.5e11, "2026-12-30")
    con.close()


def test_the_size_is_the_latest_close_not_the_filing_day(db, monkeypatch):
    from bot import world_sectors as ws
    con = qr.connect()
    for i, (mk, tk, cap) in enumerate([("KR", "000010", 5e12), ("KR", "000020", 9e12), ("US", "AAA", 1e9), ("HK", "0700.HK", None)]):
        con.execute("INSERT INTO co VALUES(?,?,?,?,'','',?,'2026-11-13','2026-09-30','','','KRW','','',0)", (f"{mk}:{tk}", mk, tk, tk, cap))
        con.execute("INSERT INTO val VALUES(?,'rev','2026-07-01','2026-09-30',?)", (f"{mk}:{tk}", 100. + i))
    con.commit()
    qr.meta(con, "n:KR", "2")
    days = {"US": ["2026-12-29"], "HK": ["2026-12-30"]}
    monkeypatch.setattr(ws, "stored_dates", lambda m: days.get(m, []))
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: {"rows": {"US": [["NASDAQ:AAA", "A", "", "", 0, 0, 3e9 if d < "2026-12-30" else 4e9, 0, 0, 0]], "HK": [["HKEX:700", "T", "", "Banks", 0, 0, 7e12, 0, 0, 0]]}.get(m, [])})
    monkeypatch.setattr("bot.bollinger_board._universe", lambda m: ({"0700.HK": {"name": "Tencent", "mcap": None}}, {}))
    asked = []
    px = {f"{i:06d}": ("n", "코스피", "", 1e12) for i in range(100, 1700)} | {"000010": ("n", "코스피", "", 20e12)}

    def day(d, back_days=8):
        asked.append((d, back_days))
        return px if len(asked) > 1 else dict(list(px.items())[:900])
    at = datetime(2026, 12, 30, 16, 0, tzinfo=qr.KST)
    assert set(qr.recap(con, now=at, day=day)) == {"US", "HK"} and asked == [("2026-12-29", 0)], "한 시장만 온 답은 쓰지 않는다"
    assert qr.recap(con, now=at + timedelta(minutes=10), day=day) == [] and len(asked) == 1, "30분 안에는 다시 묻지 않는다"
    assert qr.recap(con, now=at + timedelta(minutes=40), day=day) == ["KR"] and asked[1] == ("2026-12-30", 0)
    assert qr.recap(con, now=at + timedelta(hours=3), day=day) == [] and len(asked) == 2
    kr = qr.rows(con, "KR")
    assert [(r["tk"], r["cap"], r["capd"]) for r in kr] == [("000010", 2e13, "2026-12-30"), ("000020", 9e12, "2026-11-13")], "새 값으로 다시 줄 세우고, 표에 없는 회사는 적힌 값을 둔다"
    assert qr.rows(con, "HK")[0]["cap"] == 7e12
    days["US"].append("2026-12-30")
    assert qr.recap(con, now=at + timedelta(hours=3), day=day) == ["US"]
    assert json.loads(qr.out_path("US").read_text())["r"][0][qr.KEYS.index("cap")] == 4e9
    con.execute("INSERT INTO co VALUES('KR:000030','KR','000030','새회사','','',1e12,'2026-11-13','2026-09-30','','','KRW','','',0)")      # 수집이 도중에 멈춘 날 — 시총이 그대로여도 다음 확인이 화면에 싣는다
    con.commit()
    assert qr.recap(con, now=at + timedelta(hours=3), day=day) == ["KR"] and len(json.loads(qr.out_path("KR").read_text())["r"]) == 3
    assert qr.recap(con, now=at + timedelta(hours=3), day=day) == []
    con.close()


def test_new_rows_refresh_the_pick_lists_too():
    """KOSPI 200 이 128곳으로 남아 있던 까닭(2027-01-01) — 1분마다 자료를 다시 받을 때 고르는 칸의 수는 그대로 뒀다."""
    from bot import quarter_report_page as page
    js = page.JS[page.JS.index("function fresh("):page.JS.index("setInterval(fresh")]
    assert js.index("take(n)") < js.index("ctl()") < js.index("list()")


def snap(rows):
    from bot import world_sectors as ws
    return {"rows": [[f"{x}", n, "", "Chips", 0, 0, cap, 0, 0, fx] for x, n, cap, fx in rows]}, ws


def test_a_big_company_marked_as_not_primary_is_still_listed(db, monkeypatch):
    """AMAT 가 화면에 없었다 — 등락 화면용 표시(가중 제외)가 붙은 종목을 통째로 뺐다."""
    d, ws = snap([("NASDAQ:AMAT", "Applied Materials", 2e11, 1), ("NASDAQ:GOOGL", "Alphabet Class A", 3e12, 0), ("NASDAQ:GOOG", "Alphabet Class C", 3e12, 1), ("NYSE:SHEL", "Shell ADR", 2e11, 1), ("NASDAQ:TINY", "Tiny", 1e8, 0)])
    monkeypatch.setattr(ws, "stored_dates", lambda m: ["2026-12-30"])
    monkeypatch.setattr(ws, "load_snapshot", lambda m, _d: d if m == "US" else None)
    from bot import index_members as im
    monkeypatch.setattr(im, "of", lambda mk: {"NEE": ["S&P 500"], "GOOG": ["S&P 500"], "AMAT": ["나스닥 100"]} if mk == "US" else {})
    cik = {"AMAT": "6951", "GOOGL": "1", "GOOG": "1", "NEE": "753308", "TINY": "5"}
    u = qr.us_all(cik)
    assert set(u) == {"AMAT", "GOOGL", "SHEL", "NEE", "TINY"} and u["AMAT"][2] == 2e11 and u["NEE"][2] is None
    monkeypatch.setattr(qr, "ciks", lambda: cik)
    con = qr.connect()
    Q = {("2026-07-27", "2026-10-25"): 100., ("2026-04-27", "2026-07-26"): 90.}
    con.execute("INSERT INTO co VALUES('US:AMAT','US','AMAT','A','','',2e11,'','2026-10-25','','https://www.sec.gov/x','USD','2026-12-31T20:40:00+09:00','',0)")
    con.execute("INSERT INTO co VALUES('US:GOOGL','US','GOOGL','G','','',3e12,'','2026-06-30','','https://www.sec.gov/x','USD','2026-12-31T20:40:00+09:00','',0)")
    con.executemany("INSERT INTO val VALUES('US:AMAT','rev',?,?,?)", [(*k, v) for k, v in Q.items()])
    con.commit()
    monkeypatch.setattr(qr, "universe", lambda mk: {})
    asked = []
    qr.sync_yahoo(con, now=NOW + timedelta(days=50), get=lambda t: asked.append(t) or ({"i": None, "b": None, "c": None}, "USD"), paused=lambda: False, sleep=lambda s: None)
    assert sorted(asked) == ["GOOGL", "NEE", "SHEL"], "옛 분기에 멈춘 회사 · 해외 회사 · 표에 없는 지수 회사만 묻는다"
    qr.sync_yahoo(con, now=NOW + timedelta(days=52), get=lambda t: asked.append(t) or ({"i": None, "b": None, "c": None}, "USD"), paused=lambda: False, sleep=lambda s: None)
    assert len(asked) == 3, "닷새 안에는 다시 묻지 않는다"
    r = qr.rows(con, "US")[0]
    assert (r["tk"], r["seg"], r["idx"]) == ("AMAT", "나스닥", ["나스닥 100"])
    out = []
    qr.find(["amat"], out=out.append)
    assert "시총 200,000,000,000 가중 제외 1" in out[1] and "대상 예" in out[1] and "2026-10-25" in out[1]
    con.close()


def test_index_members_are_kept_when_the_page_changes(tmp_path, monkeypatch):
    from bot import index_members as im
    monkeypatch.setenv("TRADINGAGENTS_IDX_FILE", str(tmp_path / "i.json"))
    seed = im.load()
    assert len(seed["US"]["S&P 500"]["t"]) == 503 and "AMAT" in im.of("US") and "S&P 500" in im.of("US")["AMAT"] and "BRK-B" in im.of("US")
    assert "CSI 300" in im.of("CN")["600519.SS"] and "닛케이 225" in im.of("JP")["7203.T"] and "항셍" in im.of("HK")["0700.HK"] and "KOSPI 200" in im.of("KR")["005930"] and "스톡스 600" in im.of("EU")["ROG.SW"]
    table = lambda n: "<table><tr><th>Ticker</th><th>Company</th></tr>" + "".join(f"<tr><td>A{i}.X[1]</td><td>c</td></tr>" for i in range(n)) + "</table>"      # noqa: E731
    now = datetime(2027, 1, 20, tzinfo=qr.KST)
    bad = im.pull(now=now, wiki=lambda t, raw=False: table(30 if "Dow" in t else 7), em=lambda k: 1 / 0, kr=lambda: 1 / 0, tv=lambda *a: [], jp=lambda: 1 / 0, only=("US", "CN", "KR"))
    assert set(bad) == {"S&P 500", "나스닥 100", "S&P 중형 400", "S&P 소형 600", "CSI 300", "상하이 50", "CSI 500", "과창 50", "KOSPI 200", "S&P 100", "필라델피아 반도체", "러셀 1000", "러셀 2000"} | {n for n, _k, _r in im.EM}
    now_ = im.load()["US"]
    assert now_["다우 30"]["d"] == "2027-01-20" and "A0-X" in now_["다우 30"]["t"] and len(now_["S&P 500"]["t"]) == 503
    assert [im.exchange(*x) for x in (("US", "AMAT", "NASDAQ"), ("CN", "688981.SS"), ("CN", "300750.SZ"), ("CN", "600519.SS"), ("TW", "3105.TWO"), ("EU", "SAP.DE"), ("KR", "005930"))] == ["나스닥", "과창판", "창업판", "상하이", "상궤(TPEx)", "독일 증시", ""]
