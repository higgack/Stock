"""상장이 끝난 회사 찾기(`bot.listing`) — 현대홈쇼핑·신세계푸드가 상장이 끝난 뒤에도 목록에 남아 있던 일(2026-12-26)."""
from __future__ import annotations

import sqlite3

import pytest

from bot import listing as L

WHO = {"000001.KS": ("살아있음", {"가"}), "000002.KQ": ("사라짐", {"가", "나"}), "000003.KS": ("멈춤", {"가"}), "0126Z0.KS": ("새 코드", {"가"}),
       "AAA": ("미국", {"나"}), "BF.B": ("클래스", {"나"}), "ZZZ": ("미국 끝", {"나"}), "ABCDY": ("장외", {"나"}), "7203.T": ("일본", {"나"})}


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE px(m TEXT, tk TEXT, d TEXT, c REAL, PRIMARY KEY(m, tk))")
    c.executemany("INSERT INTO px VALUES('kr',?,'2026-12-24',1)", [(f"9{i:05d}",) for i in range(2500)] + [("000001",), ("0126Z0",)])
    c.executemany("INSERT INTO px VALUES('us',?,'2026-12-24',1)", [(f"Q{i}",) for i in range(5000)] + [("AAA",), ("BF-B",)])
    c.execute("INSERT INTO px VALUES('kr','000003','2026-12-01',1)")
    return c


def test_missing_and_frozen_companies_are_named(con):
    bad, skip, n = L.gone(con, WHO)
    assert bad == ["사라짐(000002.KQ, 가·나)", "멈춤(000003.KS, 가, 마지막 시세 2026-12-01)", "미국 끝(ZZZ, 나)"] and skip == [] and n == 7


def test_a_short_table_is_not_judged(con):
    con.execute("DELETE FROM px WHERE m='us' AND tk<>'AAA'")
    bad, skip, n = L.gone(con, WHO)
    assert skip == ["미국(1종목뿐)"] and n == 4 and not any("ZZZ" in b for b in bad)


def test_every_new_board_is_covered():
    r = L.rosters()
    where = set().union(*(w for _n, w in r.values()))
    from bot import industry
    assert {m.T.title for m in industry.ALL.values()} | {"소비 트렌드", "대만 연결", "종목 비교", "소비재 부문"} <= where and len(r) > 1400
    assert not {"057050.KS", "031440.KS"} & set(r)
    assert L._split("BRK.B") == ("us", "BRK-B") and L._split("0126Z0.KS") == ("kr", "0126Z0") and L._split("7203.T") is None


def test_the_audit_says_it(tmp_path, monkeypatch, con):
    from bot import targets
    from bot.scripts import new_boards_audit as A
    p = tmp_path / "t.db"
    monkeypatch.setattr(targets, "db_path", lambda: p)
    assert A.listed_line()[0] == "❓"
    f = sqlite3.connect(p)
    con.commit()
    con.backup(f)
    f.close()
    monkeypatch.setattr(L, "rosters", lambda: WHO)
    g, s = A.listed_line()
    assert g == "❌" and "3곳" in s and "사라짐" in s
    monkeypatch.setattr(L, "rosters", lambda: {k: WHO[k] for k in ("000001.KS", "AAA")})
    assert A.listed_line()[0] == "✅"
