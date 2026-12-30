"""분기실적분석 실시간 — DART 에 올라오면 숫자 먼저, 원문은 이어서(사용자 2026-12-30 "빠른 Update 가 중요한거야")."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bot import quarter_report as qr
from tests import test_quarter_report_20261231 as base

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 11, 13, 14, 0, tzinfo=qr.KST)
PX = lambda d: {"000010": ("가나전기", "코스피", "전기·전자", 2e12), "000030": ("큰회사", "코스피", "화학", 9e12)}      # noqa: E731


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_QREP_DB", str(tmp_path / "q.db"))
    from bot import dart_feed
    monkeypatch.setattr(dart_feed, "_budget_today", lambda: 0)
    monkeypatch.setattr(dart_feed, "_budget_add", lambda n=1: 0)
    c = qr.connect()
    yield c
    c.close()


def item(name, code, no, per="분기보고서 (2026.09)", cls="Y"):
    return {"corp_code": "C" + code, "corp_name": name, "stock_code": code, "report_nm": per, "rcept_no": no, "rcept_dt": "20261113", "corp_cls": cls}


def dart(calls, lists, *, nofin=(), pages=None, **kw):
    inner = base.fake(calls)

    def get(url, params, timeout):
        p = url.rsplit("/", 1)[1]
        if p == "list.json":
            calls.append((p, params))
            assert params["bgn_de"] == params["end_de"] == "20261113" and params["sort_mth"] == "desc"
            pg = (pages or [lists])
            return base.R({"status": "000", "total_page": len(pg), "list": list(pg[params["page_no"] - 1])}) if pg[0] else base.R({"status": "013"})
        if p == "fnlttSinglAcntAll.json" and params["corp_code"] in nofin:
            calls.append((p, params))
            return base.R({"status": "013"})
        if p == "document.xml":
            params = {**params, "rcept_no": "N3b"}                     # 새 내용이 든 원문
        return inner(url, params, timeout)
    return qr.Dart("k", get=get, sleep=lambda s: None, **kw)


def names(calls):
    return [c[0] for c in calls]


def test_nothing_new_costs_one_call(con):
    calls: list = []
    assert qr.live_kr(con, dart=dart(calls, []), day=lambda d: 1 / 0, now=NOW) == "" and names(calls) == ["list.json"]


def test_numbers_of_everyone_come_before_any_text(con, monkeypatch):
    calls: list = []
    seen: list = []
    real = qr.build
    monkeypatch.setattr(qr, "build", lambda c, mks=qr.MKS: (seen.append((len(calls), [r["why"] for r in qr.rows(c, "KR")])), real(c, mks))[1])
    ls = [item("가나전기", "000010", "A1"), item("큰회사", "000030", "A2"), item("다른결산", "000040", "A3", "분기보고서 (2026.08)"), item("비상장", "", "A4"), item("코넥스", "000050", "A5", cls="N")]
    s = qr.live_kr(con, dart=dart(calls, ls), day=PX, now=NOW)
    assert s.startswith("숫자 2곳 · 원문 2곳 · 남은 회사 0곳"), s
    n = names(calls)
    assert max(i for i, x in enumerate(n) if x.startswith("fnltt")) < min(i for i, x in enumerate(n) if x in ("empSttus.json", "document.xml"))
    assert [c[1]["corp_code"] for c in calls if c[0].startswith("fnltt")][0] == "C000030", "큰 회사부터"
    first = seen[0]
    assert "document.xml" not in n[:first[0]] and first[1] == [qr.WAIT_TXT] * 2, "숫자만으로 한 번 먼저 굽는다"
    r = {x["tk"]: x for x in qr.rows(con, "KR")}
    a = r["000010"]
    assert a["rev"][0] == 300e9 and a["emp"][0] == 1200 and a["fin"][0] == 13e9 and a["cap"] == 2e12 and "직전 보고서가 없어" in a["why"]
    m = len(calls)
    assert qr.live_kr(con, dart=dart(calls, ls), day=PX, now=NOW) == "" and len(calls) == m + 1


def test_text_goes_up_first_when_dart_has_no_numbers_yet(con):
    calls: list = []
    ls, t = [item("가나전기", "000010", "A1")], [1000.0]
    s = qr.live_kr(con, dart=dart(calls, ls, nofin=("C000010",)), day=PX, now=NOW, clock=lambda: t[0])
    assert s.startswith("숫자 0곳 · 원문 1곳 · 남은 회사 1곳")
    a = qr.rows(con, "KR")[0]
    assert a["rev"][0] is None and a["emp"][0] == 1200 and qr.NO_FIN in a["why"]
    m = len(calls)
    t[0] += 300
    assert qr.live_kr(con, dart=dart(calls, ls), day=PX, now=NOW, clock=lambda: t[0]) == "" and len(calls) == m + 1, "10분 안에는 다시 묻지 않는다"
    t[0] += 301
    assert qr.live_kr(con, dart=dart(calls, ls), day=PX, now=NOW, clock=lambda: t[0]).startswith("숫자 1곳 · 원문 0곳 · 남은 회사 0곳")
    a = qr.rows(con, "KR")[0]
    assert a["rev"][0] == 300e9 and a["why"] == "" and a["cap"] == 2e12


def test_a_correction_is_read_again_and_keeps_the_first_day(con):
    calls: list = []
    qr.live_kr(con, dart=dart(calls, [item("가나전기", "000010", "A1")]), day=PX, now=NOW)
    con.execute("UPDATE co SET filed='2026-11-10'")
    n = len(calls)
    s = qr.live_kr(con, dart=dart(calls, [item("가나전기", "000010", "A9", "[기재정정]분기보고서 (2026.09)"), item("가나전기", "000010", "A1")]), day=PX, now=NOW)
    assert s.startswith("숫자 1곳 · 원문 1곳") and len(calls) > n + 2
    a = qr.rows(con, "KR")[0]
    assert a["url"].endswith("A9") and a["filed"] == "2026-11-10"


def test_a_burst_over_one_page_is_read_to_the_known_one(con):
    calls: list = []
    p1, p2 = [item(f"회사{i}", f"1{i:05d}", f"B{900 - i}") for i in range(100)], [item("가나전기", "000010", "A1")]
    assert qr._new(con, dart(calls, [], pages=[p1, p2]), NOW.date()) == 101 and names(calls) == ["list.json"] * 2
    top = [item("새회사", "000077", "C1"), *p1[:99]]
    assert qr._new(con, dart(calls, [], pages=[top, [p1[99]], p2]), NOW.date()) == 1 and len(calls) == 3, "아는 접수가 나오면 멈춘다"


def test_a_broken_second_page_is_asked_again_from_the_start(con):
    p1 = [item("큰회사", "000030", "B1")]
    d = dart([], [], pages=[p1, [item("가나전기", "000010", "A1")]], cap=1)
    with pytest.raises(qr.Stop):
        qr._new(con, d, NOW.date())
    assert con.execute("SELECT count(*) FROM live").fetchone()[0] == 0


def test_the_daily_cap_is_shared_by_all_runs_of_the_day(con):
    qr.meta(con, "live:2026-11-13", str(qr.LIVE_DAY - 3))
    calls: list = []
    s = qr.live_kr(con, dart=dart(calls, [item("가나전기", "000010", "A1")], cap=3), day=PX, now=NOW)
    assert "오늘 몫을 다 썼습니다" in s and qr.meta(con, "live:2026-11-13") == str(qr.LIVE_DAY)


def test_what_the_daily_run_finished_is_not_read_twice(con):
    calls: list = []
    qr._new(con, dart(calls, [item("가나전기", "000010", "A1")]), NOW.date())
    qr.put(con, "000010", {"name": "가나전기", "seg": "코스피", "filed": "2026-11-13", "rcept": "A1"}, "2026-09-30", None, "", "", 1, NOW)
    assert qr.live_kr(con, dart=dart(calls, []), day=PX, now=NOW) == "" and names(calls) == ["list.json"] * 2


def test_only_one_collector_runs_and_the_page_learns_of_new_data(con, monkeypatch):
    held = qr._alone()
    said: list = []
    assert held and qr.live(said.append) == 0 and "건너뜁니다" in said[0]
    held.close()
    assert not qr.api({"at": "KR"})["ok"]
    qr.build(con, ("KR",))
    a = qr.api({"at": "KR"})["at"]
    assert isinstance(a, str) and qr.api({"m": "KR"})["at"] == a


def test_a_failure_never_prints_the_address_with_the_key(con, monkeypatch):
    def boom(c):
        raise ConnectionError("https://opendart.fss.or.kr/api/list.json?crtfc_key=SECRET")
    monkeypatch.setattr(qr, "live_kr", boom)
    said: list = []
    assert qr.live(said.append) == 1 and "SECRET" not in said[0] and "ConnectionError" in said[0]


def test_market_values_are_asked_once_in_six_hours(con, monkeypatch):
    n: list = []
    monkeypatch.setattr(qr, "krx_day", lambda d: (n.append(d), PX(d))[1])
    assert qr.px_kept("2026-11-13")["000010"][3] == 2e12 and qr.px_kept("2026-11-13")["000010"][2] == "전기·전자" and len(n) == 1
    qr.px_kept("2026-11-14")
    assert len(n) == 2


def test_timer_page_and_audit_are_wired(con):
    t = (ROOT / "deploy/quarter-live.timer").read_text(encoding="utf-8")
    assert "Mon..Fri *-*-* 07..19:00/2:00 Asia/Seoul" in t and "quarter-live.timer" in (ROOT / "deploy/install.sh").read_text(encoding="utf-8")
    assert "--live" in (ROOT / "deploy/quarter-live.service").read_text(encoding="utf-8")
    from bot.scripts import new_boards_audit as nb
    with pytest.raises(FileNotFoundError):
        nb.quarters_live(NOW)
    qr.meta(con, "live_at", NOW.isoformat())
    con.executemany("INSERT INTO live(id, e, rcept, f, got) VALUES(?,?,?,?,?)", [(f"KR:{i}", "2026-09-30", "x", json.dumps({}), (NOW - timedelta(days=2)).isoformat()) for i in range(25)])
    con.commit()
    assert "25건" in nb.quarters_live(NOW)[2][0]
