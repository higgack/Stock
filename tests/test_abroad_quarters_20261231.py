"""일일 감사 2026-12-31 ❌ 6건 — 해외 회사의 매출 전년비 · 유럽 주식 수 · 공장 위치 · Claude 구독 줄."""
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from bot import abroad_quarters as aq
from bot import chain_map, eu_sectors, industry, period
from bot import world_sectors as ws
from bot.scripts import new_boards_audit as A
from bot.tv_scanner import ScanError

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 31, 8, 49, tzinfo=KST)


def hk(rows, cur="CNY"):
    return [{"REPORT_DATE": f"{e} 00:00:00", "START_DATE": f"{s} 00:00:00", "ITEM_NAME": n, "AMOUNT": v, "CURRENCY_CODE": cur} for s, e, n, v in rows]


def test_hong_kong_quarter_is_the_cumulative_minus_the_one_before():
    R, O = "营运收入", "经营溢利"
    rows = hk([("2026-04-01", "2026-09-30", R, 540.), ("2026-04-01", "2026-09-30", O, 44.), ("2026-04-01", "2026-06-30", R, 270.), ("2026-04-01", "2026-06-30", O, 15.),
               ("2025-04-01", "2025-09-30", R, 495.), ("2025-04-01", "2025-09-30", O, 40.), ("2025-04-01", "2025-06-30", R, 247.), ("2025-04-01", "2025-06-30", O, 35.)])
    asked = []
    a, b = aq.filed("9988.HK", get=lambda *x: asked.append(x) or rows)
    assert a[:4] == ("2026-09", 270., 29., "CNY") and b[:3] == ("2025-09", 248., 5.) and aq.growth(a, b) == pytest.approx(8.9, abs=.05)
    assert '"09988.HK"' in asked[0][1] and asked[0][0] == "RPT_HKF10_FN_INCOME"


def test_half_year_reporter_keeps_six_months_and_says_so():
    rows = hk([("2026-01-01", "2026-06-30", "营运收入", 3879.), ("2025-01-01", "2025-12-31", "营运收入", 7100.), ("2025-01-01", "2025-06-30", "营运收入", 3492.)], "USD")
    a, b = aq.filed("1928.HK", get=lambda *_a: rows)
    assert (a[0], b[0], a[3]) == ("2026-06H", "2025-06H", "USD") and aq.growth(a, b) == 11.1
    assert period.quarter("2026-06H") == "26년 1~6월" and period.quarter("2026-03H", 1) == "24년 10월~25년 3월"
    js = period.JS + ";console.log(JSON.stringify([ql('2026-06H'),ql('2026-03H',1),ql('2026-09'),ql('26.3Q',1)]))"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["26년 1~6월", "24년 10월~25년 3월", "26년 7~9월", "25.3Q"]


def test_a_company_that_changed_its_currency_is_not_compared_across_currencies():
    rows = hk([("2026-01-01", "2026-06-30", "营运收入", 100.)], "USD") + hk([("2025-01-01", "2025-06-30", "营运收入", 700.)], "CNY")
    a, b = aq.filed("1.HK", get=lambda *_a: rows)
    assert a[3] == "USD" and b is None and aq.growth(a, b) is None


def test_a_different_length_a_year_ago_is_not_paired():
    """한 해 전엔 반기만 낸 회사의 여섯 달 값을 이번 석 달 옆에 놓지 않는다."""
    rows = hk([("2026-01-01", "2026-06-30", "营运收入", 210.), ("2026-01-01", "2026-03-31", "营运收入", 100.), ("2025-01-01", "2025-06-30", "营运收入", 190.)])
    a, b = aq.filed("2.HK", get=lambda *_a: rows)
    assert a[:2] == ("2026-06", 110.) and b is None


def test_mainland_china_and_net_income():
    rows = [{"REPORT_DATE": f"{e} 00:00:00", "TOTAL_OPERATE_INCOME": r, "OPERATE_PROFIT": None, "PARENT_NETPROFIT": n} for e, r, n in (
        ("2026-09-30", 300., -5.), ("2026-06-30", 190., 2.), ("2025-09-30", 250., 9.), ("2025-06-30", 150., 4.))]
    seen = []
    a, b = aq.filed("600519.SS", get=lambda *x: seen.append(x[1]) or rows)
    assert a[:4] == ("2026-09", 110., None, "CNY") and b[1] == 100. and '"600519.SH"' in seen[0]
    a, b = aq.filed("600519.SS", net=True, get=lambda *_a: rows)
    assert a[1] == -7. and b[1] == 5.


def frame(rev, op=None):
    ds = [pd.Timestamp(d) for d in rev]
    return pd.DataFrame([list(rev.values())] + ([op] if op else []), index=["Total Revenue"] + (["Operating Income"] if op else []), columns=ds)


def ts(d):
    return int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp())


def test_yahoo_growth_fills_a_missing_year_ago_column_only_for_the_same_quarter():
    df = frame({"2026-09-30": 120., "2026-06-30": 110., "2026-03-31": 100.}, [12., 11., 10.])
    info = {"financialCurrency": "GBP", "revenueGrowth": .083, "mostRecentQuarter": ts("2026-09-30")}
    a, b = aq.yahoo("X.L", get=lambda _t: (df, info))
    assert a[:5] == ("2026-09", 120., 12., "GBP", "Yahoo") and b is None and aq.growth(a, b) == 8.3
    a, b = aq.yahoo("X.L", get=lambda _t: (df, info | {"mostRecentQuarter": ts("2026-06-30")}))
    assert aq.growth(a, b) is None
    a, b = aq.yahoo("X.L", get=lambda _t: (frame({"2026-09-30": 120., "2026-06-30": 1., "2025-09-30": 100.}), info))
    assert aq.growth(a, b) == 20., "한 해 전 칸이 있으면 그것으로 센다"
    a, _b = aq.yahoo("MC.PA", get=lambda _t: (frame({"2026-06-30": 120., "2025-12-31": 1., "2025-06-30": 100.}), {}))
    assert a[0] == "2026-06H"


def test_blocked_source_falls_back_to_yahoo(monkeypatch):
    monkeypatch.setattr(aq, "filed", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(aq, "yahoo", lambda tk, net=False: (("2026-09", 1., None, "HKD", "Yahoo", 3.), None))
    assert aq.latest("0700.HK")[0][4] == "Yahoo"
    assert chain_map.revenue("0700.HK") == ("2026-09", 1., "HKD", 3., "Yahoo")


def test_industry_numbers_use_the_same_path(monkeypatch, tmp_path):
    monkeypatch.setattr(industry.IndustryChain, "num_path", lambda self: tmp_path / "num.db")
    monkeypatch.setattr(aq, "latest", lambda tk, net=False: (("2026-06H", 9., 2., "EUR", "Yahoo", 4.5), None))
    c = next(c for c in industry.ALL.values() if not c.Y.net)
    assert c.numbers("MC.PA") == ("2026-06H", 9., "EUR", 4.5, "Yahoo")
    fin = next(c for c in industry.ALL.values() if c.Y.net)
    got = []
    monkeypatch.setattr(aq, "latest", lambda tk, net=False: got.append(net) or (("2026-09", 9., None, "CNY", "x", None), ("2025-09", 6., None, "CNY", "x", None)))
    assert fin.numbers("2318.HK")[3] == 50. and got == [True]


def test_an_empty_growth_is_asked_again_the_next_day(monkeypatch, tmp_path):
    c = industry.others()[-1]
    monkeypatch.setattr(type(c), "num_path", lambda self: tmp_path / "n.db")
    monkeypatch.setattr(type(c), "claims", lambda self, _c: [])
    monkeypatch.setattr(type(c), "contracts", lambda self, _c: [])
    old = (NOW - timedelta(days=2)).isoformat(timespec="minutes")
    con = c.num_connect()
    for tk in c.BY_TK:
        con.execute("INSERT INTO num VALUES(?,?,?,?,?,?,?,?)", (tk, "2026-09", 1., "", None if tk == "ZAL.DE" else 1., "Yahoo", "", old))
    asked = []
    c.pull_numbers(con, None, now=NOW, get=lambda t: asked.append(t) or ("2026-09", 1., "", None, "Yahoo"), until=9e12, gap=timedelta(days=6))
    assert asked == ["ZAL.DE"]
    c.pull_numbers(con, None, now=NOW, get=lambda t: 1 / 0 if t != "x" else None, until=9e12, gap=timedelta(days=6))
    assert con.execute("SELECT why FROM num WHERE tk='ZAL.DE'").fetchone()[0] == "", "오늘 물은 것은 오늘 다시 묻지 않는다"
    con.close()


def test_revenue_is_filled_before_the_long_ai_scan_and_covers_the_monday_boards(monkeypatch):
    order = []
    monkeypatch.setattr(industry, "fill", lambda **k: order.append("fill"))
    monkeypatch.setattr(industry, "due", lambda c, now: True)
    monkeypatch.setattr(industry, "_last", lambda c: "")
    monkeypatch.setattr(industry.IndustryChain, "sync", lambda self, **k: order.append("scan"))
    industry.sync(out=lambda s: None, now=NOW, items=[])
    assert order[0] == "fill" and order.count("scan") == industry.MAX_RUN and order.count("fill") == 1
    assert {c.T.key for c in industry.others()} >= {"humanoid", "agents"} and len(industry.others()) == 7


# ── 유럽 주식 수 ───────────────────────────────────────────────────────
def test_filling_share_counts_is_progress_not_failure(monkeypatch):
    from tests.test_eu_sectors_20261231 import bars
    px = bars("2026-12-29")
    for new, kind in ((40, "fill"), (0, "partial")):
        def shares(tks, say=None, new=new):
            say += [new, "못 받음 8곳, 마지막 사유 YFRateLimitError: Too Many Requests"]
            return {t: 1. for t in tks[:100]}
        monkeypatch.setattr(eu_sectors, "shares", shares)
        with pytest.raises(ScanError) as e:
            eu_sectors.scan("2026-12-29", px=px, rate=lambda c: 1.)
        assert e.value.kind == kind and f"이번에 {new}곳" in e.value.reason and "YFRateLimitError" in e.value.reason


def test_filling_does_not_stretch_the_retry_and_reads_as_waiting(monkeypatch):
    now = datetime(2026, 12, 31, 8, 47, tzinfo=KST)
    ms: dict = {}
    ws._fail_market("EU", ms, "2026-12-30", 5, now, "주식 수 289/492곳", "fill")
    assert ws._parse(ms["next_try"]) - now == timedelta(minutes=ws.RETRY_MIN[0])
    monkeypatch.setattr(ws, "due_session", lambda m, n: "2026-12-30")
    monkeypatch.setattr(ws, "window_end", lambda m, d: None)
    kind, line = ws._market_verdict("EU", {"markets": {"EU": ms}}, now)
    assert kind == "wait" and "채우는 중" in line and "289/492" in line
    ws._fail_market("EU", ms, "2026-12-30", 5, now, "x", "partial")
    assert ws._parse(ms["next_try"]) - now == timedelta(minutes=ws.RETRY_MIN[-1])
    assert ws._market_verdict("EU", {"markets": {"EU": ms}}, now)[0] == "fail"


def test_shares_says_how_many_and_why(tmp_path, monkeypatch):
    monkeypatch.setattr(eu_sectors, "_path", lambda: tmp_path / "s.json")
    say: list = []
    eu_sectors.shares(["A", "B", "C"], get=lambda t: {"A": 5., "B": None}.get(t) if t != "C" else 1 / 0, sleep=lambda s: None, say=say)
    assert say[0] == 1 and "ZeroDivisionError" in say[1] and "없는 곳 1" in say[1]


# ── 매일 점검의 판정 ────────────────────────────────────────────────────
def _chain(tmp_path, asked_at, n_new):
    class C:
        BY_TK = {f"T{i}": 1 for i in range(10)}

        def db_path(self):
            return tmp_path / "c.db"

        def num_path(self):
            return tmp_path / "n.db"

        def payload(self, now):
            return {"cos": [{"t": f"T{i}", "m": "US", "num": None if i < n_new else ["2026-09", 1., "", 2., ""]} for i in range(10)]}
    c = C()
    a, b = sqlite3.connect(c.db_path()), sqlite3.connect(c.num_path())
    with a, b:
        a.executescript(chain_map._SCHEMA)
        b.executescript(chain_map._NUM)
        b.execute("DELETE FROM num")
        for i in range(n_new, 10):
            b.execute("INSERT INTO num(tk, at) VALUES(?,?)", (f"T{i}", asked_at))
    a.close(), b.close()
    return c


def test_companies_not_asked_yet_wait_only_while_the_fill_is_moving(tmp_path, monkeypatch):
    from bot import feed_health
    monkeypatch.setattr(feed_health, "last", lambda k: "2026-12-31 08:00")
    for hours, ok in ((2, True), (50, False)):
        d = tmp_path / str(hours)
        d.mkdir()
        c = _chain(d, (NOW - timedelta(hours=hours)).isoformat(timespec="minutes"), 6)
        _at, info, bad = A._chain("x", lambda: [("환경 ", c)])(NOW)
        assert (not bad) == ok and ("첫 수집 전 6곳" in info) == ok


def test_claude_line_separates_a_cap_that_has_lifted(tmp_path, monkeypatch):
    from bot import claude_sub as cs
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "l.jsonl")
    monkeypatch.setattr(cs, "ready", lambda: True)
    cap = {"ok": False, "why": "You've hit your weekly limit · resets Dec 30, 5pm (Asia/Seoul)"}
    t = 1_000_000

    def line(rows):
        (tmp_path / "l.jsonl").write_text("\n".join(json.dumps({"ts": t} | r) for r in rows), encoding="utf-8")
        return A.claude_line(t)
    g, s = line([cap] * 42 + [{"ok": True}] * 34)
    assert g == "✅" and "42번" in s and "풀렸습니다" in s
    g, s = line([{"ok": False, "why": "API Error 500"}] * 42 + [{"ok": True}] * 34)
    assert g == "❌" and "API Error 500 42번" in s
    assert line([{"ok": True}, cap])[0] == "❌", "지금 막혀 있으면 그대로 알린다"


def test_factory_sites_still_being_read(monkeypatch, tmp_path):
    from trade import export_flow as ef
    from trade import factory_sites as fs
    con = sqlite3.connect(tmp_path / "e.db")
    con.executescript("CREATE TABLE meta(k, v); CREATE TABLE pull(kind, hs)")
    con.close()
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "e.db")
    monkeypatch.setattr(ef, "latest", lambda c: "2026-11")
    monkeypatch.setattr(ef, "region_hs6", lambda c, h: ([], ""))
    monkeypatch.setattr(ef, "ITEMS", ())
    monkeypatch.setattr(fs, "companies", lambda: {f"회사{i}": str(i) for i in range(10)})
    for h, stuck in ((3, False), (40, True)):
        monkeypatch.setattr(fs, "load", lambda h=h: {f"회사{i}": {"at": (NOW - timedelta(hours=h)).isoformat()} for i in range(4)})
        _a, info, bad = A.exports(NOW)
        assert any("공장 위치" in x for x in bad) == stuck and ("이어서 읽는 중" in info) != stuck


def test_the_delisted_fertiliser_company_is_gone():
    assert all("290380.KQ" not in c.BY_TK for c in industry.ALL.values())


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))


@pytest.mark.parametrize("who", ["abroad", "report", "consumer"])
def test_a_blocked_yahoo_is_not_an_empty_company(monkeypatch, who):
    """2026-12-31 — 요청 제한이 빈 표로 와 도요타가 '분기 매출 없음' 이었다. 분기보고서 수집이면 그 회사를 30일 동안 다시 묻지 않는다."""
    from yfinance.config import YfConfig
    from yfinance.exceptions import YFRateLimitError
    from yfinance.scrapers.fundamentals import Financials

    def blocked(*_a, **_k):
        raise YFRateLimitError()
    monkeypatch.setattr(Financials, "_get_financials_time_series", blocked)
    was = YfConfig.debug.hide_exceptions
    from bot import consumer_growth, quarter_report
    with pytest.raises(YFRateLimitError):
        {"abroad": aq._yh, "report": quarter_report._yahoo, "consumer": consumer_growth.pull}[who]("7203.T")
    assert YfConfig.debug.hide_exceptions is was


def test_an_old_yfinance_is_named_as_the_cause(monkeypatch):
    """2026-12-31 — 야후가 총매출의 옛 이름을 비웠고 1.9.0 미만은 오류 없이 그 줄만 비운다."""
    for v, old in (("1.8.0", True), ("0.2.66", True), ("1.9.0", False), ("1.10.1", False), ("2.0", False)):
        monkeypatch.setattr("importlib.metadata.version", lambda _n, v=v: v)
        assert bool(aq.yf_old()) is old and A.yahoo_line()[0] == ("❌" if old else "✅")
        with pytest.raises(LookupError) as e:
            aq.yahoo("7203.T", get=lambda _t: (frame({"2026-09-30": 1.}).rename(index={"Total Revenue": "Operating Revenue"}), {}))
        assert "이 줄이 비어" in str(e.value) and (v in str(e.value)) is old


def test_a_company_without_revenue_is_asked_again_in_five_days(tmp_path, monkeypatch):
    from bot import quarter_report as qr
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    now, asked = datetime(2026, 12, 31, 21, tzinfo=timezone(timedelta(hours=9))), []
    full = [False]

    def get(tk):
        asked.append(tk)
        rows = {"Net Income Common Stockholders": 1.} | ({"Total Revenue": 9.} if full[0] else {})
        return {"i": pd.DataFrame({pd.Timestamp(d): rows for d in ("2026-07-31", "2026-10-31")}), "c": None, "b": None}, "JPY"
    con = qr.connect()
    for days, n in ((0, 1), (4, 1), (6, 2), (12, 3), (18, 3)):
        full[0] = days >= 12
        qr.sync_yahoo(con, now=now + timedelta(days=days), get=get, unis={"JP": {"1.T": ("하나", "기계", 1e13, "d")}}, paused=lambda: False, sleep=lambda s: None)
        assert len(asked) == n, days
    con.close()


class _T:
    """야후 시계열의 실제 모양 — 요약이 막힌 회사."""
    ticker = "7203.T"

    def __init__(self, rs=None):
        import types
        self.asked = []
        self._data = types.SimpleNamespace(get=lambda url, params: self.asked.append(params) or types.SimpleNamespace(json=lambda: {"timeseries": {"result": rs}} if rs is not None else 1 / 0))


def test_currency_comes_with_the_numbers_when_the_summary_is_blocked(monkeypatch, capsys):
    """2026-12-31 실측 — 요약은 401 인데 매출은 왔고, 통화가 빈칸이었다."""
    rs = [{"meta": {"type": ["annualNetIncome"]}, "timestamp": [1], "annualNetIncome": [None, {"asOfDate": "2025-03-31", "currencyCode": "USD"}, {"asOfDate": "2026-03-31", "currencyCode": "JPY", "reportedValue": {"raw": 5}}]}, {"meta": {"type": ["quarterlyNetIncome"]}}]
    t = _T(rs)
    assert aq.money(t, {}) == "JPY" and aq.money(t, {"financialCurrency": "EUR"}) == "EUR" and len(t.asked) == 1
    assert aq.money(_T([]), {}) == "" and aq.money(_T(None), None) == ""
    monkeypatch.setattr("yfinance.Ticker", lambda _tk: t)
    assert aq.main(["--raw", "7203.T"]) == 0
    out = capsys.readouterr().out
    assert "annualNetIncome: 2025-03-31 None USD · 2026-03-31 5 JPY" in out and "EQ2CG_6M: 없음" in out


def test_a_blocked_summary_does_not_lose_the_numbers(monkeypatch):
    import types

    from bot import consumer_growth, quarter_report
    df = pd.DataFrame({pd.Timestamp("2026-09-30"): {"Total Revenue": 7.}})

    class Blocked(_T):
        quarterly_income_stmt = quarterly_cashflow = quarterly_balance_sheet = df
        _analysis = types.SimpleNamespace(_fetch=lambda _m: 1 / 0)

        @property
        def info(self):
            raise RuntimeError("401")
    t = Blocked([{"annualNetIncome": [{"asOfDate": "2026-03-31", "currencyCode": "JPY"}]}])
    monkeypatch.setattr("yfinance.Ticker", lambda _tk: t)
    assert aq.yahoo("7203.T")[0][3] == quarter_report._yahoo("7203.T")[1] == "JPY" and consumer_growth.pull("7203.T") == ("JPY", [("2026-09-30", 7.)])


def test_a_company_with_only_yearly_sales_is_shown_as_a_year(monkeypatch):
    """LVMH 실측: 분기·반기 칸이 없고 연간만 있다."""
    df = frame({"2025-12-31": 80807., "2024-12-31": 84683., "2023-12-31": 86153.}, [17., 19., 22.])
    monkeypatch.setattr(aq, "_yr", None)
    monkeypatch.setattr(aq.yearly, "__kwdefaults__", {"get": lambda _t: (df, "EUR")})
    monkeypatch.setattr(aq.yahoo, "__kwdefaults__", {"net": False, "get": lambda _t: (None, {})})
    a, b = aq.latest("MC.PA")
    assert a == ("2025-12Y", 80807., 17., "EUR", "Yahoo 연간", None) and b[0] == "2024-12Y" and aq.growth(a, b) == -4.6
    with pytest.raises(LookupError):
        aq.latest("MC.PA", net=True)
    monkeypatch.setattr(aq.yearly, "__kwdefaults__", {"get": lambda _t: (None, "")})
    with pytest.raises(LookupError, match="분기·연간 매출 없음"):
        aq.latest("MC.PA")
    monkeypatch.setattr(aq.yahoo, "__kwdefaults__", {"net": False, "get": lambda _t: 1 / 0})
    with pytest.raises(ZeroDivisionError):
        aq.latest("MC.PA")
    monkeypatch.setattr(aq.yearly, "__kwdefaults__", {"get": lambda _t: (df, "EUR")})
    monkeypatch.setattr(aq.yahoo, "__kwdefaults__", {"net": False, "get": lambda _t: (df.rename(index={"Total Revenue": "Cost"}), {})})
    with pytest.raises(LookupError, match="비어 있음"):
        aq.latest("SAP.DE")                                      # 분기를 내는 회사가 고장 난 날 옛 한 해 숫자로 바뀌지 않는다


def test_yearly_sales_have_their_own_name_and_stay_out_of_the_middle_value():
    from bot import ai_stack
    js = period.JS + ";console.log(JSON.stringify([ql('2025-12Y'),ql('2025-12Y',1),ql('2026-03Y')]))"
    want = ["25년 한 해", "24년 한 해", "25년 4월~26년 3월"]
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout) == want
    assert [period.quarter("2025-12Y"), period.quarter("2025-12Y", 1), period.quarter("2026-03Y")] == want
    cos = [{"num": ["2026-09", 1., "EUR", y, ""], "op": None, "m": "EU"} for y in (1., 2., 3., 4., 5.)] + [{"num": ["2025-12Y", 1., "EUR", -90., ""], "op": None, "m": "EU"}]
    assert ai_stack.pulse(cos)["med"] == 3. and industry.pulse({"cos": cos})["rev"] == 3. and industry.pulse({"cos": cos})["when"] == "26년 7~9월"
