"""자동 요약 다섯 가지(2026-12-30) — 처음엔 표시만, 새 것은 한 번만. 네트워크 0."""
from __future__ import annotations

import json
from contextlib import closing
from datetime import date, datetime

import pytest

from bot import data_digest as dd
from bot import data_digest_more as more
from bot import earn_results as er
from bot import targets as tg

DAY = date(2026, 12, 30)


@pytest.fixture
def er_con(tmp_path, monkeypatch):
    monkeypatch.setattr(er, "db_path", lambda: tmp_path / "er.db")
    with closing(er.connect()) as con:
        yield con


def _rep(con, **k):
    ks = list(k)
    with con:
        con.execute(f"INSERT OR REPLACE INTO rep({','.join(ks)}) VALUES({','.join('?' * len(ks))})", list(k.values()))


def test_earnings_only_mine_and_only_once(er_con):
    own = {"005930", "NVDA"}
    _rep(er_con, m="kr", tk="005930", d="2026-12-28", name="삼성전자", op_e=1000.0, op_a=1200.0)
    text, mark = more.earnings(er_con, "", own, DAY)
    assert text == "" and "005930" in mark                                       # 처음 켠 날 있던 것은 표시만
    _rep(er_con, m="kr", tk="000660", d="2026-12-29", name="남의 종목", op_e=1.0, op_a=2.0)
    _rep(er_con, m="us", tk="NVDA", d="2026-12-29", name="엔비디아")                 # 값이 아직 없다
    assert more.earnings(er_con, mark, own, DAY)[0] == ""
    _rep(er_con, m="us", tk="NVDA", d="2026-12-29", name="엔비디아 & 친구", eps_e=1.0, eps_a=1.2)
    text, mark = more.earnings(er_con, mark, own, DAY)
    assert "엔비디아 &amp; 친구" in text and "예상 1.00" in text and "삼성전자" not in text and "남의 종목" not in text
    assert more.earnings(er_con, mark, own, DAY)[0] == ""                        # 두 번 알리지 않는다


def test_goals_need_a_big_change_and_use_the_previous_report(tmp_path, monkeypatch):
    monkeypatch.setattr(tg, "db_path", lambda: tmp_path / "tg.db")
    monkeypatch.setattr("bot.us_symbol_names.us_symbol_names", lambda: {})
    with closing(tg.connect()) as con:
        def rep(tk, d, t, t0=None, m="kr"):
            with con:
                con.execute("INSERT INTO rep(m, tk, d, fk, firm, name, t, t0) VALUES(?,?,?,?,?,?,?,?)", (m, tk, d, "a", "가증권", tk + "회사", t, t0))
        rep("111111", "2026-10-01", 100.0)
        _t, mark = more.goals(con, "", {"111111"}, DAY)
        rep("111111", "2026-12-29", 115.0)                                       # 내 종목 +15% — 직전 값은 앞 리포트에서
        rep("222222", "2026-12-29", 115.0, 100.0)                                # 남의 종목 +15% 는 작다
        rep("333333", "2026-12-29", 60.0, 100.0)                                 # 남의 종목 −40%
        text, mark = more.goals(con, mark, {"111111"}, DAY)
        assert text.index("111111회사") < text.index("333333회사") and "100 → 115 (+15%)" in text and "(-40%)" in text and "222222" not in text
        assert more.goals(con, mark, {"111111"}, DAY)[0] == ""


def test_spending_tells_a_new_quarter(tmp_path):
    import sqlite3
    from bot.ai_stack import CAPEX
    con = sqlite3.connect(tmp_path / "n.db")
    con.execute("CREATE TABLE capex(tk TEXT PRIMARY KEY, js TEXT, at TEXT)")
    tk, name = CAPEX[0]
    s = [["2025-09-30", 1e10], ["2026-06-30", 2e10]]
    con.execute("INSERT INTO capex VALUES(?,?,'')", (tk, json.dumps(s)))
    text, mark = more.spending(con, "")
    assert text == ""
    con.execute("UPDATE capex SET js=?", (json.dumps([*s, ["2026-09-30", 3e10]]),))
    text, mark = more.spending(con, mark)
    assert name in text and "26년 9월" in text and "300억 달러" in text and "+200.0%" in text
    assert more.spending(con, mark)[0] == ""
    con.execute("INSERT INTO capex VALUES(?,?,'')", (CAPEX[1][0], json.dumps([["2026-09-30", 3e10]])))      # 목록에 막 들어온 회사는 새 분기가 아니다
    text, mark = more.spending(con, mark)
    assert text == "" and CAPEX[1][0] in mark
    con.close()


def test_cliffs_tell_a_week_and_a_day_before():
    st = {"cliffs": [{"date": "2027-01-06", "title": "흑연 허가제 <시행>", "url": "https://a.b/c"}, {"date": "2027-02-01", "title": "먼 일"}, {"date": "없음", "title": "깨진 줄"}]}
    text, mark = more.cliffs(st, "", DAY)                                        # 다가오는 날짜라 첫날에도 알린다
    assert "7일 뒤" in text and "흑연 허가제 &lt;시행&gt;" in text and "먼 일" not in text and "깨진" not in text
    assert more.cliffs(st, mark, date(2027, 1, 2))[0] == ""
    text, mark = more.cliffs(st, mark, date(2027, 1, 5))
    assert "1일 뒤" in text and more.cliffs(st, mark, date(2027, 1, 6))[0] == ""


def test_trends_tell_new_candidates(tmp_path):
    from bot import consumer_trends as ct
    with closing(ct.connect(tmp_path / "c.db")) as con:
        add = lambda n: con.execute("INSERT INTO cand VALUES(?,?,?)", (n, json.dumps({"trait": "차가운 디저트"}, ensure_ascii=False), n))      # noqa: E731
        add("옛것")
        mark = more.trends(con, "")[1]
        add("새것")
        text, mark = more.trends(con, mark)
        assert "새것" in text and "옛것" not in text and "차가운 디저트" in text and more.trends(con, mark)[0] == ""


def test_run_wires_the_new_ones_and_rests_at_night(tmp_path, monkeypatch, er_con):
    from bot import supply_chain_tracker as sc
    monkeypatch.setattr(dd, "STATE", tmp_path / "digest.json")
    monkeypatch.setattr(dd, "chat", lambda: "77")
    monkeypatch.setattr(sc, "STORE", tmp_path / "supply.json")
    monkeypatch.setattr(er, "mine", lambda: {"005930"})
    sc.STORE.write_text(json.dumps({"cliffs": [{"date": "2026-12-31", "title": "내일 시행"}]}), encoding="utf-8")
    _rep(er_con, m="kr", tk="005930", d="2026-12-28", name="삼성전자", op_e=1000.0, op_a=1200.0)
    out = []
    push = lambda to, t: out.append(t) or True      # noqa: E731
    at = lambda d, h: datetime(2026, 12, d, h, 0, tzinfo=dd.KST)      # noqa: E731
    assert dd.run(now=at(30, 3), push=push, watches=[]) == [] and "er" not in dd.load_state()
    assert dd.run(now=at(30, 9), push=push, watches=[]) == ["cl"] and "내일 시행" in out[0] and dd.load_state()["er"]
    _rep(er_con, m="kr", tk="005930", d="2026-12-30", name="삼성전자", op_e=1000.0, op_a=900.0)
    assert dd.run(now=at(30, 10), push=push, watches=[]) == ["er"] and "하회" in out[-1]
    assert dd.run(now=at(30, 11), push=push, watches=[]) == []
    assert set(dd.KINDS) >= {"er", "tg", "cx", "cl", "ct"}
