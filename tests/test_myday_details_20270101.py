"""홈 '오늘 챙길 것'에 예상치·목표가 변화율·컨콜 요약(사용자 2027-01-01)."""
import json
import sqlite3
from datetime import date, datetime

import pytest

from bot import calls, earn_results as er, notes as n, targets as tg, ticker_flow as tf

NOW = datetime(2027, 1, 1, 9, tzinfo=n.KST)


@pytest.fixture(autouse=True)
def dbs(tmp_path, monkeypatch):
    for k in ("EARN", "TARGETS", "CALLS", "NOTES"):
        monkeypatch.setenv(f"TRADINGAGENTS_{k}_DB", str(tmp_path / f"{k}.db"))
    monkeypatch.setattr(er, "db_path", lambda: tmp_path / "e.db")
    monkeypatch.setattr(tg, "db_path", lambda: tmp_path / "t.db")
    monkeypatch.setattr(calls, "db_path", lambda: tmp_path / "c.db")
    monkeypatch.setattr(n, "listing", lambda *a, **k: [])
    monkeypatch.setattr(tf, "_my_names", dict)


def test_soon_carries_the_consensus_and_how_the_last_one_went():
    ev = {"symbol": "PENG", "date": "2027-01-05", "name": "Penguin", "eps_estimate": 0.48, "revenue_estimate": 3.6e8, "eps_actual": None, "revenue_actual": None}
    kr = {"symbol": "005930.KS", "date": "2027-01-07", "name": "삼성전자", "eps_estimate": 9500, "revenue_estimate": 1.2345e14}
    with er.connect() as con:
        er.sync_due(con, date(2027, 1, 1), month=lambda y, m: ([ev] if m == 1 else [], ""), kr=lambda: [kr, {"symbol": "035420.KS", "date": "2027-01-07"}])
        er.put(con, {"m": "us", "tk": "PENG", "d": "2026-10-06", "name": "Penguin", "hour": "", "per": "", "eps_e": .4, "eps_a": .5, "src": "x"})
    s = {x["tk"]: x["s"] for x in tf.my_day(NOW, {"PENG", "005930", "035420"})["soon"]}
    assert s["PENG"] == ["예상 EPS $0.48 · 매출 $360M", "지난번(10/6) 상회 +25.0%"]
    assert s["005930"] == ["예상 EPS 9,500원 · 매출 123.45조원"] and s["035420"] == ["증권사 예상을 받지 못했습니다"]


def test_an_old_database_gets_the_new_columns(tmp_path):
    con = sqlite3.connect(tmp_path / "e.db")
    con.execute("CREATE TABLE due(m TEXT, tk TEXT, d TEXT, name TEXT, n INT DEFAULT 0, PRIMARY KEY(m, tk, d))")
    con.execute("INSERT INTO due(m, tk, d, name) VALUES('us','MU','2027-01-03','Micron')")
    con.commit()
    con.close()
    er.connect().close()
    er.connect().close()
    assert tf.my_day(NOW, {"MU"})["soon"][0]["s"] == ["증권사 예상을 받지 못했습니다"]


def test_target_changes_say_from_what_to_what():
    with tg.connect() as con:
        for f, t, t0 in (("NH", 100000, 90000), ("KB", 85000, 100000)):
            tg.put(con, "kr", "028050", {"d": "2026-12-31", "fk": f, "firm": f, "name": "삼성E&A", "t": t, "t0": t0, "grade": "", "g0": "", "title": "", "url": ""})
    g = tf.my_day(NOW, {"028050"})["goal"][0]
    assert g["t"] == "목표가 상향 1곳 · 하향 1곳" and sorted(g["s"]) == ["KB 100,000원 → 85,000원 (-15.0%)", "NH 90,000원 → 100,000원 (+11.1%)"]


def test_a_new_call_carries_its_conclusion_or_says_there_is_none_yet():
    with calls.connect() as con:
        for tk in ("JBL", "MU"):
            con.execute("INSERT INTO call VALUES(?,?,'av',?,?,9,'')", (tk, "2027Q1", "2026-11-30", NOW.timestamp()))
        con.execute("INSERT INTO brief VALUES('JBL','2027Q1','av',0,?,'x')", (json.dumps({"lead": "AI 서버 매출이 두 배로 늘었습니다.", "guide": [{"t": "연간 매출 전망을 올렸습니다."}], "mood": {"k": "자신감"}}, ensure_ascii=False),))
    s = {x["tk"]: x["s"] for x in tf.my_day(NOW, {"JBL", "MU"})["call"]}
    assert s["JBL"] == ["AI 서버 매출이 두 배로 늘었습니다.", "전망: 연간 매출 전망을 올렸습니다.", "말투: 자신감"] and "아직 없습니다" in s["MU"][0]


def test_the_home_script_draws_the_lines():
    from bot import notes_page as p
    assert "(x.s||[]).map" in p.HOME_JS and ".md-c small" in p.HOME_CSS
