"""메인 시세 점검(사용자 2027-01-01) — 원천 순서, 멈춘 값, 출처 줄."""
import re

from bot import cme_quotes as cq
from bot import dashboard as d


def q(**k):
    return {c: {"close": v, "prev": v - 1, "change": 1.0, "pct": 1.0, "src": "트레이딩뷰, 10분 지연"} for c, v in k.items()}


def test_the_alloy_never_stands_in_for_aluminium(monkeypatch):
    monkeypatch.setattr(cq, "quotes", lambda: q(AA=2514.6))
    assert cq.patch({"AA": {"close": 2820, "change": 0}})["AA"]["close"] == 2514.6
    assert cq.patch({"AA": {"close": 2825, "change": 5}})["AA"]["close"] == 2514.6              # 합금이 드물게 움직인 날도
    monkeypatch.setattr(cq, "quotes", lambda: {})
    assert "AA" not in cq.patch({"AA": {"close": 2820, "change": 0}})                            # 못 받으면 비운다


def test_naver_stays_first_while_it_moves(monkeypatch):
    monkeypatch.setattr(cq, "quotes", lambda: q(CL=81, DCB=83.8))
    r = cq.patch({"CL": {"close": 80, "change": 1}, "DCB": {"close": 82.9, "change": 0}, "NI": {"close": 1, "change": 0}}, ["CL", "DCB", "NI"])
    assert (r["CL"]["close"], r["DCB"]["close"], r["NI"]["close"]) == (80, 83.8, 1)


def test_the_sources_are_tried_in_order_and_yahoo_only_fills_the_gaps(monkeypatch, tmp_path):
    from bot import finviz_client as fc
    monkeypatch.setattr(fc, "_cached", lambda *a, **k: None)
    monkeypatch.setattr(fc, "_cache_write", lambda *a, **k: None)
    monkeypatch.setattr(cq, "_FAIL", {})
    r = cq.quotes(clock=lambda: 1e9, steps=(("가", lambda: q(CL=1)), ("나", lambda: q(CL=2, NG=3))))
    assert (r["CL"]["close"], r["NG"]["close"]) == (1, 3)


def test_the_request_names_a_live_dubai_contract_and_each_delay_is_told(monkeypatch):
    import requests
    seen = {}

    class R:
        def raise_for_status(self): pass
        def json(self): return {"data": [{"s": "LME:AH1!", "d": [2514.6, -0.4, -10.4, "delayed_streaming_1800"]}, {"s": "TVC:DXY", "d": [107.4, .4, .44, "streaming"]}]}
    monkeypatch.setattr(requests, "post", lambda u, **k: seen.update(k["json"]["symbols"]) or R())
    r = cq._tv()
    assert r["AA"]["src"] == "트레이딩뷰, 30분 지연" and r["DXY"]["src"] == "트레이딩뷰" and "CL" not in r
    assert [t for t in seen["tickers"] if re.fullmatch(r"ICEEUR:DBI[FGHJKMNQUVXZ]20\d\d", t)]


def test_the_source_sits_on_its_own_line_and_a_still_price_has_no_arrow():
    h = d._render_market_card("선물", [("us S&P 500 선물", "nvf:EScv1"), ("두바이유", "nv:DCB")], {"nvf:EScv1": {"close": 7301.75, "change": -89, "pct": -1.21, "src": "트레이딩뷰, 10분 지연"}, "nv:DCB": {"close": 82.94, "change": 0, "pct": 0.0}})
    assert '선물<span class="mk-src" title="트레이딩뷰, 10분 지연">트레이딩뷰, 10분 지연</span>' in h and "(트레이딩뷰" not in h
    assert '<td class="neu">0.00%</td>' in h and "▲0.00" not in h


def test_weekly_claims_say_the_week_and_whole_numbers():
    h = d._render_fred_card([{"label": "실업수당 청구 (신규)", "unit": "", "series_id": "ICSA", "data": {"value": 188000, "change": 6000, "time": "2026-12-26"}}], None)
    assert "▲6,000<" in h and "2026-12-26" in h


def test_palladium_and_the_dollar_index_come_from_the_same_pool(monkeypatch):
    from bot import macro_snapshot as ms
    monkeypatch.setattr(cq, "quotes", lambda: q(PA=953.5, DXY=107.4))
    r = ms._fetch_macro_naver_values(["PA=F", "DX-Y.NYB"])
    assert r["PA=F"]["value"] == 953.5 and r["DX-Y.NYB"]["value"] == 107.4 and "트레이딩뷰" in r["PA=F"]["src"]
    monkeypatch.setattr(cq, "quotes", lambda: 1 / 0)
    assert ms._fetch_macro_naver_values(["PA=F"]) == {}                      # 막히면 야후 일봉으로 간다


def _snap(monkeypatch, tmp_path, nv, hist, daily):
    from bot import macro_snapshot as ms
    monkeypatch.setattr(ms, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(ms, "DOMESTIC", [])
    monkeypatch.setattr(ms, "GLOBAL", [g for g in ms.GLOBAL if g[0] in ("btc", "corn", "palladium")])
    monkeypatch.setattr(ms, "_yf_monthly_batch", lambda t: {})
    monkeypatch.setattr(ms, "_yf_daily_1mo_batch", lambda t: daily)
    monkeypatch.setattr(ms, "_fetch_macro_naver_values", lambda s: nv)
    monkeypatch.setattr(ms, "_fred_daily_fallback", lambda s: [])
    from bot import naver_marketindex as nm
    for f in ("fetch_commodity_spark", "fetch_coin_spark", "fetch_index_spark", "fetch_fx_spark"):
        monkeypatch.setattr(nm, f, lambda *a, _f=f, **k: hist if _f == "fetch_coin_spark" else [], raising=False)
    return {c["key"]: c for c in ms.fetch_macro_snapshot()["global"]}


def test_won_coins_and_cent_grains_carry_their_own_unit(monkeypatch, tmp_path):
    v = lambda x: {"value": x, "change": 1.0, "_at": None, "src": "트레이딩뷰, 10분 지연"}
    c = _snap(monkeypatch, tmp_path, {"BTC-USD": v(66374000.), "ZC=F": v(443.), "PA=F": v(953.5)}, [], {"BTC-USD": [50000., 51000.], "ZC=F": [440., 441.], "PA=F": [876., 973.]})
    assert c["btc"]["unit"] == "₩" and 50000. not in c["btc"]["spark"]                         # 달러 이력에 원화 값을 붙이지 않는다
    assert c["corn"]["unit"] == "¢" and c["palladium"]["spark"][-1] == 953.5                    # 그래프 끝 = 카드 값
    assert "₩66,374,000" in d._render_macro_card(c["btc"]) and "443¢" in d._render_macro_card(c["corn"])


def test_a_coin_priced_by_yahoo_stays_in_dollars(monkeypatch, tmp_path):
    c = _snap(monkeypatch, tmp_path, {}, [], {"BTC-USD": [50000., 51000.]})
    assert c["btc"]["unit"] == "$" and c["btc"]["value"] == 51000


def test_the_market_card_marks_won_coins():
    h = d._render_market_card("코인", [("비트코인", "nvc:BTC"), ("VIX", "nvi:.VIX")], {"nvc:BTC": {"close": 66374000, "change": 1, "pct": .1}, "nvi:.VIX": {"close": 18.5, "change": 1, "pct": .1}})
    assert "₩66,374,000" in h and ">18.50<" in h
