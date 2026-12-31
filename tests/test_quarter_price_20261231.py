"""분기실적분석의 주가·채점·돌아가기와 CME 시세 대체(사용자 2026-12-31). 네트워크 0."""
from __future__ import annotations

import re
from datetime import datetime

import pytest

from bot import cme_quotes as cq
from bot import quarter_price as qp
from bot import quarter_report as qr
from tests.test_quarter_insight_20261230 import _run, node
from tests.test_quarter_report_20261231 import ROW, x

NOW = datetime(2026, 12, 31, 20, 40, tzinfo=qr.KST)


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    c = qr.connect()
    qp.tables(c)
    yield c
    c.close()


class R:
    def __init__(self, code, js, text=""):
        self.status_code, self.js, self.text = code, js, text

    def json(self):
        return self.js

    def raise_for_status(self):
        assert self.status_code == 200


def test_the_yearly_moves_come_in_pages_and_an_unknown_column_is_dropped():
    asked = []

    def post(key, body):
        asked.append((key, body["columns"], body["range"][0]))
        if "price_52_week_high" in body["columns"]:
            return R(400, {}, 'Unknown field "price_52_week_high"')
        s = body["range"][0]
        return R(200, {"totalCount": 2, "data": [{"s": ["TWSE:2330", "TPEX:8299"][s], "d": ["n", 10, 50.04, 20, None, -3]}]})
    assert qp.scan("TW", post=post, sleep=lambda s: None) == {"2330.TW": [50.0, 20.0, None, -3.0, None], "8299.TWO": [50.0, 20.0, None, -3.0, None]}
    assert [a[2] for a in asked] == [0, 0, 1]
    assert [qp.ticker(*a) for a in (("US", "NYSE:BRK.B"), ("HK", "HKEX:700"), ("KR", "KRX:005930"), ("CN", "SSE:600519"), ("JP", "TSE:7203"))] == ["BRK-B", "0700.HK", "005930", "600519.SS", "7203.T"]


def test_a_failed_country_keeps_yesterdays_moves(con):
    full = {f"{i:06d}": [1.0, 2.0, 3.0, 4.0, -5.0] for i in range(120)}
    qp.pull_perf(con, ("KR",), now=NOW, get=lambda mk: full)
    assert "오늘 받음" == qp.pull_perf(con, ("KR",), now=NOW, get=lambda mk: 1 / 0)
    later = NOW.replace(year=2027, month=1, day=2)
    assert "실패" in qp.pull_perf(con, ("KR",), now=later, get=lambda mk: 1 / 0) and "쓰지 않음" in qp.pull_perf(con, ("KR",), now=later, get=lambda mk: {"a": [1] * 5})
    assert qp.recent(con, "KR", {}, now=later)["000001"] == [1.0, 2.0, 3.0, 4.0, -5.0]
    assert qp.recent(con, "KR", {}, now=NOW.replace(year=2027, month=1, day=20)) == {}, "일주일 넘은 등락은 지금 값이라 부르지 않는다"


def test_a_split_is_not_a_crash_but_a_rights_issue_is_left_alone():
    s = qp.adjust([("2026-05", 100.0, 10.0), ("2026-06", 21.0, 50.0), ("2026-07", 22.0, 50.0)])
    assert s == {"2026-05": 20.0, "2026-06": 21.0, "2026-07": 22.0}
    assert qp.adjust([("2026-05", 100.0, 10.0), ("2026-06", 98.0, 14.0)])["2026-05"] == 100.0
    assert qp.adjust([("2026-05", 100.0, None), ("2026-06", 21.0, None)])["2026-05"] == 100.0


def test_moves_without_a_table_come_from_month_ends(con):
    p = {qp.month(NOW.date(), i): 100.0 + 10 * (12 - i) for i in range(0, 13)}
    r = qp.recent(con, "EU", {"SAP.DE": p, "OLD.DE": {"2026-01": 5.0}}, now=NOW)
    assert r == {"SAP.DE": [120.0, 37.5, 15.8, 4.8, 0.0]}


def _vals(op, rev=None):
    vs = {"op": {}, "rev": {}, "ni": {}}
    for i, v in enumerate(reversed(op)):
        e = qr.back("2026-09-30", i)
        s = (qr._d(qr.back(e, 1)) + qr.timedelta(days=1)).isoformat()
        vs["op"][(s, e)], vs["ni"][(s, e)], vs["rev"][(s, e)] = float(v), v * .8, float(rev or 100)
    return vs


def test_same_direction_counts_need_four_quarters():
    vs = _vals([10] * 4 + [12] * 4 + [9] * 3)
    up = {qp.month(NOW.date(), i): 200.0 - i for i in range(37)}                       # 주가는 늘 1년 전보다 높다
    assert qp.match(vs, "2026-09-30", up) == [4, 7]
    assert qp.match(_vals([10] * 4 + [12] * 3), "2026-09-30", up) is None and qp.match(vs, "2026-09-30", {}) is None
    assert qp.read_month("2026-09-30") == "2026-11" and qp.read_month("2025-12-31") == "2026-03" and qp.read_month("2026-10-25") == "2026-12"


def test_per_now_and_a_year_ago():
    vs = _vals([10] * 4 + [20] * 4)
    assert qp.price_tag(vs, "2026-09-30", 1280.0, 25.0) == [20.0, 32.0]                 # 1280/64, (1280/1.25)/32
    assert qp.price_tag(_vals([-5] * 8), "2026-09-30", 1280.0, 25.0) is None and qp.price_tag(vs, "2026-09-30", None, 1) is None


def test_the_line_says_last_quarter_and_price():
    y = {**x(rev=[110, 105, 100], op=[15, 12, 10]), "n": 3, "p": [2.0, -8.0, 0, 0, 0], "mat": [6, 8]}
    s = qp.talk(y, [10.0, 6.0, 1, 1, 0])
    assert s == ("직전 분기보다는 매출이 5% 늘었고 영업이익은 25% 늘었습니다. 주가는 여섯 달 새 8% 내렸고 같은 나라 가운데 회사(+6%)에 뒤져, 좋아진 실적이 아직 주가에 덜 비쳤을 수 있습니다. "
                 "지난 8개 분기 가운데 6번 이익과 주가가 같은 방향이었습니다 (실적을 따라가는 편).")
    s = qp.talk({**x(rev=[90, 105, 100], op=[-5, 12, 10]), "n": 3, "p": [40.0, 30.0, 0, 0, 0], "mat": [2, 8]}, [10.0, 6.0, 1, 1, 0])
    assert "적자로 돌아섰습니다" in s and "기대가 먼저" in s and "따로 노는 편" in s
    assert qp.talk({**x(), "n": 3, "p": [None] * 5, "mat": None}, [None] * 5) == ""
    assert "제자리였습니다." in qp.talk({**x(), "n": 3, "p": [1.0, None, 0, 0, 0], "mat": None}, [1.0, None, 0, 0, 0])


def _market(con, n=150):
    """앞 절반은 매출이 늘고 그 뒤 석 달 주가가 오른다."""
    con.execute("INSERT INTO co(id, mk, tk, name, ind, e) VALUES('US:Z','US','Z','z','',?)", ("2026-09-30",))
    for c in range(n):
        g = c < n // 2
        for i in range(9):
            e = qr.back("2026-09-30", i)
            s = (qr._d(qr.back(e, 1)) + qr.timedelta(days=1)).isoformat()
            con.execute("INSERT INTO val VALUES(?,'rev',?,?,?)", (f"US:T{c}", s, e, 100 * (1.12 if g else .97) ** (9 - i) + c / 1000))
        for i in range(30):
            con.execute("INSERT INTO px VALUES(?,?,?,NULL)", (f"US:T{c}", qp.month(NOW.date(), i), 100 * (1.03 if g else .99) ** (30 - i)))


def test_the_score_finds_what_was_followed_by_a_rise(con):
    _market(con)
    r = qp.score(con, "US")
    assert r["q"] == ["26년 2분기", "26년 1분기", "25년 4분기", "25년 3분기"], "석 달 뒤 주가가 아직 없는 26년 3분기는 재지 않는다"
    f = {k[0]: k for k in r["f"]}["매출 증가율"]
    assert f[1] > f[2] and f[3:5] == [4, 4]
    assert r["s"]["sales"][3] == 4 and r["s"]["sales"][1] >= 0
    con.execute("DELETE FROM px")
    assert qp.score(con, "US") == {"s": {}, "f": [], "q": []}


def test_yahoo_months_stop_on_a_block_and_are_not_marked_missing(con, monkeypatch):
    import bot.index_members as im
    monkeypatch.setattr(im, "of", lambda mk: {"T9": []} if mk == "US" else {})
    con.executemany("INSERT INTO co(id, mk, tk, name, cap, e) VALUES(?,'US',?,'n',?,'2026-09-30')", [(f"US:T{i}", f"T{i}", 100 - i) for i in range(10)])
    assert "멈춤" in qp.pull_yahoo(con, now=NOW, get=lambda t: {}, paused=lambda: False, sleep=lambda s: None)
    assert con.execute("SELECT count(*) FROM pxat").fetchone()[0] == 0
    seen = []
    qp.pull_yahoo(con, now=NOW, get=lambda t: seen.extend(t) or {k: {"2026-12": 5.0} for k in t}, paused=lambda: False, sleep=lambda s: None)
    assert seen[0] == "T9" and len(seen) == 10
    assert qp.pull_yahoo(con, now=NOW, get=lambda t: 1 / 0, paused=lambda: False) == "0곳 받음"


def test_korean_month_ends_use_the_last_trading_day(con):
    days = []

    def day(d):
        days.append(d)
        return {} if d == "20261130" else {f"{i:06d}": (100.0, 10.0) for i in range(1600)}
    assert "36달" in qp.pull_kr(con, now=NOW, day=day, sleep=lambda s: None)
    assert days[:2] == ["20261130", "20261127"] and qp.pull_kr(con, now=NOW, day=lambda d: 1 / 0) == "빠진 달 없음"


# ── 재고·직원은 매출·이익과 같이 본다 ──
def test_more_staff_or_stock_is_good_only_when_sales_and_profit_follow():
    s = lambda **k: set(qr.signals(x(**k)))                                               # noqa: E731
    e = dict(emp=[120, 110, 100])
    assert "hire" in s(**e, rev=[130, 120, 100], op=[15, 12, 10]) and "hirex" in s(**e, rev=[102, 101, 100], op=[8, 9, 10])
    assert "hiren" in s(**e, rev=[130, 120, 100], op=[8, 9, 10]) and "hiren" in s(**e)
    c = dict(emp=[85, 90, 100])
    assert "lean" in s(**c, rev=[105, 101, 100], op=[15, 12, 10]) and "cut" in s(**c, rev=[90, 95, 100], op=[8, 9, 10]) and "cutn" in s(**c, rev=[90, 95, 100], op=[15, 9, 10])
    st = dict(inv=[60, 50, 55], raw=[30, 20, None])
    assert "raw" in s(**st, rev=[110, 104, 100]) and "rawx" in s(**st, rev=[90, 95, 100]) and "rawn" in s(**st, rev=[101, 100, 100])
    assert "pilen" in s(fin=[60, 45, None], inv=[60, 45, 50], rev=[130, 128, 100]) and "pile" in s(fin=[60, 45, None], inv=[60, 45, 40], rev=[130, 128, 100])
    assert {k for k, v in qr.SIGNS.items() if v[1] == 0} == {"pilen", "rawn", "hiren", "cutn"}


def test_two_past_years_of_korea_come_a_hundred_companies_at_a_time(con):
    con.executemany("INSERT INTO co(id, mk, tk, name, cap, e) VALUES(?,'KR',?,'n',1,'2026-09-30')", [(f"KR:{i:06d}", f"{i:06d}") for i in range(130)])
    con.execute("INSERT INTO val VALUES('KR:000001','rev','2026-04-01','2026-06-30',7)")
    asked = []

    class D:
        n = 0

        def js(self, path, **k):
            asked.append((path, len(k["corp_code"].split(",")), k["bsns_year"], k["reprt_code"]))
            return {"list": [{"corp_code": c, "fs_div": f, "sj_div": "IS", "account_nm": "매출액", "thstrm_amount": v, "thstrm_add_amount": "250", "frmtrm_add_amount": "200"}
                             for c in k["corp_code"].split(",") for f, v in (("OFS", "1"), ("CFS", "120"))]}
    qr.fill_kr(con, dart=D(), corp=lambda c: "9" + c, now=NOW)
    assert asked[:2] == [("fnlttMultiAcnt.json", 100, 2026, "11014"), ("fnlttMultiAcnt.json", 30, 2026, "11014")] and len(asked) == 14
    v = lambda t: con.execute("SELECT v FROM val WHERE id=? AND item='rev' AND s='2026-04-01' AND e='2026-06-30'", (t,)).fetchone()[0]      # noqa: E731
    assert v("KR:000001") == 7 and v("KR:000002") == 120
    n = len(asked)
    qr.fill_kr(con, dart=D(), corp=lambda c: "9" + c, now=NOW)
    assert len(asked) == n


# ── 화면 ──
def _rows():
    out = []
    for i in range(41):
        good, late = i % 2 == 0, i % 4 < 2
        out.append({**ROW, "tk": f"{i:06d}", "name": f"회사{i}", "ind": f"업종{i // 6}", "cap": 1e12 - i, "sig": ["sales"] if i < 5 else ["hiren"], "rev": [120, 110, 100], "op": [20 if good else 5, 9, 10],
                    "p": [30.0 + i, 10.0 if i == 40 else -20.0 if late else 40.0, 1.0, 1.0, -1.0], "per": [10.0, 20.0] if i == 0 else None})
    return out


@node
def test_price_groups_and_the_way_back(tmp_path):
    o = _run(tmp_path, _rows(), "F.t='px';draw()")
    t = o["#tbl"]
    n = {k: int(v) for k, v in re.findall(r'data-k="(late|both|ahead|down|cheap)"[^>]*><b><span>[^<]*</span><i class="\w+">(\d+)', t)}
    assert n == {"late": 10, "both": 10, "ahead": 10, "down": 10, "cheap": 1}
    assert "따져 볼 것" in o["#sig"] and "직원 증가" in o["#sig"] and "주가를 모으는 중" in t
    assert o["#on"] == ""
    o = _run(tmp_path, _rows(), "F.t='ind';draw();tap('data-g','업종2')")
    assert "전체 보기" in o["#on"] and "업종: 업종2" in o["#on"] and "업종2 1년 주가" in o["#tbl"]
    back = _run(tmp_path, _rows(), "F.t='ind';draw();tap('data-g','업종2');tap('data-all','1')")
    assert back["#on"] == "" and "업종 지도" in back["#tbl"], "전체 보기는 떠나온 탭으로 돌아간다"
    late = _run(tmp_path, _rows(), "tap('data-k','late')")
    assert "실적은 좋아졌는데 주가는 덜 오름" in late["#on"] and "10곳만" in late["#on"]
    assert "신호" not in _run(tmp_path, _rows(), "tap('data-k','late');tap('data-off','sig')")["#on"]


@node
def test_the_industry_map_can_replay_the_year(tmp_path):
    t = _run(tmp_path, _rows(), "F.t='ind';F.my='p';draw()")["#tbl"]
    assert "1년 움직임 보기" in t and t.count("data-w=") >= 5
    w = [len(a.split(",")) for a in re.findall(r'data-w="([^"]+)"', t)]
    assert set(w) == {5}
    none = _run(tmp_path, [{**r, "p": [None] * 5} for r in _rows()], "F.t='ind';F.my='p';draw()")["#tbl"]
    assert "아직 모자랍니다" in none


# ── CME ──
def _cme(monkeypatch):
    import bot.finviz_client as fv
    box = {}
    monkeypatch.setattr(fv, "_cached", lambda n, ttl=0: box.get(n))
    monkeypatch.setattr(fv, "_cache_write", lambda n, v: box.__setitem__(n, v))
    monkeypatch.setattr(cq, "_FAIL", {})
    return box


def test_cme_falls_from_one_source_to_the_next_and_then_to_the_last_value(monkeypatch):
    _cme(monkeypatch)
    one = lambda src, cs: {c: {"close": 5.0, "prev": 4.0, "change": 1.0, "pct": 25.0, "src": src} for c in cs}      # noqa: E731
    calls = []
    q = cq.quotes(clock=lambda: 1e9, steps=[("a", lambda: calls.append("a") or 1 / 0), ("b", lambda: one("야후 일봉", ["GC", "EScv1"]))])
    assert set(q) == {"GC", "EScv1"} and q["GC"]["src"] == "야후 일봉"
    q = cq.quotes(clock=lambda: 1e9 + 100, steps=[("a", lambda: calls.append("a") or {}), ("b", lambda: {})])
    assert calls == ["a"], "막힌 원천은 5분 쉬었다 묻는다"
    assert q["GC"]["close"] == 5.0
    q = cq.quotes(clock=lambda: 1e9 + 7200, steps=[("b", lambda: {})])
    assert q["GC"]["src"].startswith("마지막으로 받은 값")
    assert cq.quotes(clock=lambda: 1e9 + 4 * 86400, steps=[("b", lambda: {})]) == {}


def test_only_frozen_cme_values_are_replaced(monkeypatch):
    monkeypatch.setattr(cq, "quotes", lambda: {"HG": {"close": 5.5, "change": .1, "src": "x"}, "GC": {"close": 1, "change": 1, "src": "x"}})
    r = cq.patch({"HG": {"close": 6.31, "change": 0.0, "name": "구리"}, "GC": {"close": 3600, "change": 5.0}, "BRN": {"close": 87, "change": 0.0}})
    assert r["HG"] == {"close": 5.5, "change": .1, "src": "x", "name": "구리"} and r["GC"]["close"] == 3600 and r["BRN"]["close"] == 87
    assert set(cq.patch({}, ("HG", "EScv1"))) == {"HG"}
