"""나라마다 고를 수 있는 거래소·지수(사용자 2026-12-31 "다른나라들도 할수 있는만큼"). 네트워크 0."""
from __future__ import annotations

import io
import json
from datetime import datetime

import pytest

from bot import index_members as im
from bot import intl_universe as iu
from bot import quarter_report as qr
from tests.test_quarter_insight_20261230 import _run, node
from tests.test_quarter_report_20261231 import ROW


@pytest.fixture(autouse=True)
def _file(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_IDX_FILE", str(tmp_path / "i.json"))


def test_every_country_has_indices_and_the_bundled_lists_have_the_right_size():
    d = im.load()
    want = {(mk, n): r for mk, n, *_x, r in im.WIKI} | {(mk, n): r for mk, n, _k, r, _t in im.TV} | {("CN", n): r for n, _k, r in im.EM}
    for (mk, n), (lo, hi) in want.items():
        assert lo <= len(d[mk][n]["t"]) <= hi, (mk, n, len(d[mk][n]["t"]))
    assert set(d) == set(qr.MKS) and len(d["JP"]["TOPIX 500"]["ex"]) > 3000
    has = lambda mk, t, *ns: set(ns) <= set(im.of(mk)[t])                                # noqa: E731
    assert has("TW", "2330.TW", "대만 50") and has("HK", "3750.HK", "항셍 테크") and has("JP", "7203.T", "닛케이 225", "TOPIX 코어 30", "TOPIX 100", "TOPIX 500")
    assert has("US", "NVDA", "필라델피아 반도체", "S&P 100", "러셀 1000") and has("EU", "SAN.MC", "IBEX 35") and has("EU", "ASML.AS", "AEX", "스톡스 600") and has("EU", "AZN.L", "스톡홀름 30", "FTSE 100")
    assert set(d["JP"]["TOPIX 코어 30"]["t"]) < set(d["JP"]["TOPIX 100"]["t"]) < set(d["JP"]["TOPIX 500"]["t"])


def test_exchanges_are_named_in_every_country():
    ex = im.jp_ex()
    got = [im.exchange("JP", t, ex.get(t, "")) for t in ("7203.T", "9999.T")] + [im.exchange("HK", t) for t in ("0700.HK", "8083.HK", "80700.HK")] + [im.exchange("TW", "2330.TW"), im.exchange("EU", "ALR.WA")]
    assert got == ["도쿄 프라임", "도쿄 증시", "홍콩 메인보드", "홍콩 GEM", "홍콩 메인보드", "상장(TWSE)", "바르샤바 증시"]


class _R:
    def __init__(self, xs, code=200):
        self.status_code, self.text, self.xs = code, "no such set", xs

    def json(self):
        return {"data": [{"s": s, "d": d} for s, *d in self.xs]}


def test_tradingview_names_become_ours(monkeypatch):
    import requests
    xs = [("XETR:SAP", "SAP SE", "Packaged Software", "stock"), ("LSE:BT.A", "BT Group", "Major Telecommunications", "stock"), ("OMXSTO:ATCO_A", "Atlas Copco A", "Steel", "stock"), ("LSE:CTY", "City Trust", "Investment Trusts/Mutual Funds", "fund"),
          ("EURONEXT:UNA", "Unilever", "Household/Personal Care", "stock"), ("XXX:ZZ", "?", None, "stock")]
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R(xs))
    nm = {}
    assert im._tv("EU", "X;Y", "AS", nm) == ["ATCO-A.ST", "BT-A.L", "CTY.L", "SAP.DE", "ULVR.L", "ZZ.AS"]
    assert nm["SAP.DE"][1] == "소프트웨어" and nm["ATCO-A.ST"] == ["Atlas Copco A", "광업·금속"] and "CTY.L" not in nm
    assert im._tv("EU", "X;Y") == ["ATCO-A.ST", "BT-A.L", "CTY.L", "SAP.DE"], "나라를 모르는 거래소는 지어내지 않는다"
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R([("HKEX:700", "T"), ("HKEX:9988", "A")]))
    assert im._tv("HK", "HSI;HSI") == ["0700.HK", "9988.HK"]
    monkeypatch.setattr(requests, "post", lambda *a, **k: _R([], 400))
    with pytest.raises(LookupError, match="400"):
        im._tv("HK", "HSI;HSI")


def test_industry_names_stay_in_one_vocabulary():
    from bot.eu_sectors import MAP
    assert set(im._IND.values()) <= set(MAP)


def test_a_list_of_the_wrong_size_does_not_replace_the_good_one():
    bad = im.pull(only=("HK",), now=datetime(2027, 2, 1, tzinfo=qr.KST), tv=lambda mk, k, t, nm: ["0001.HK"] * 30 if "TECH" in k else [f"{i:04d}.HK" for i in range(50)])
    assert set(bad) == {"항셍", "항셍 테크"} and len(im.load()["HK"]["항셍 테크"]["t"]) == 50 and im.load()["HK"]["항셍 중국기업"]["t"][1] == "0001.HK"


def test_the_bundled_list_wins_on_the_same_day():
    d = json.loads(im.SEED.read_text(encoding="utf-8"))["HK"]["항셍"]["d"]
    im.path().write_text(json.dumps({"HK": {"항셍": {"d": d, "t": ["0001.HK"]}}}), encoding="utf-8")
    assert len(im.load()["HK"]["항셍"]["t"]) == 95


def test_companies_that_only_an_index_knows_join_the_european_list(monkeypatch):
    from bot import world_sectors as ws
    from bot.eu_universe import ALL
    monkeypatch.setattr(ws, "stored_dates", lambda m: [])
    u = qr.universe("EU")
    more = set(u) - set(ALL)
    assert {"EVT.DE", "HFD.L", "LOG.MC"} <= more and "CTY.L" not in u and "SAP.DE" in u
    from bot.eu_sectors import MAP
    assert {u[t][1] for t in more} <= set(MAP) | set(im.SECTOR.values()) | {""}, "업종이 영문으로 남으면 안 된다"


def test_the_tokyo_listing_gives_segment_and_size():
    import pandas as pd
    b = io.BytesIO()
    pd.DataFrame([["20261130", 7203, "トヨタ", "プライム（内国株式）", 1, "TOPIX Core30"], ["20261130", "285A", "キオクシア", "プライム（内国株式）", 2, "TOPIX Large70"], ["20261130", 1301, "極洋", "スタンダード（内国株式）", 7, "TOPIX Small 2"],
                  ["20261130", 1305, "ETF", "ETF・ETN", "-", "-"], ["20261130", "130A", "V", "グロース（内国株式）", "-", "-"]], columns=["日付", "コード", "銘柄名", "市場・商品区分", "規模コード", "規模区分"]).to_excel(b, index=False)
    assert iu._parse_jp_seg(b.getvalue()) == {"7203.T": ["도쿄 프라임", 0], "285A.T": ["도쿄 프라임", 1], "1301.T": ["도쿄 스탠더드", None], "130A.T": ["도쿄 그로스", None]}


@node
def test_the_picker_keeps_our_order_and_long_lists_are_shortened(tmp_path):
    r = [{**ROW, "tk": str(i), "name": f"회사{i}", "idx": (["S&P 500", "나스닥 100", "S&P 100", "러셀 1000", "러셀 2000"] if i == 0 else ["러셀 2000"])} for i in range(6)]
    o = _run(tmp_path, r, "F.t='num';draw()")
    c = o["#ctl"]
    assert c.index("S&amp;P 500") < c.index("나스닥 100") < c.index("러셀 1000") < c.index("러셀 2000 6곳")
    assert "러셀 1000 외 1</small>" in o["#tbl"]
