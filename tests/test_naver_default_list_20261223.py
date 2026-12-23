"""새 국내 종목 목록(stock.naver.com /api/domestic/market/stock/default) — 옛 front-api 404 대체(2026-12-23 VM 실측)."""
import bot.naver_diag as nd
import bot.naver_ranking_client as nr

# VM 실측 행(2026-12-23 orderType=up 첫 행)에서 필요한 칸만
ROW = {"itemname": "엠디에스코리아", "itemcode": "0159M0", "sosok": "1", "upDownGb": "2", "type": "ST",
       "tradeVolume": "11669127", "nowPrice": "22900", "highPrice": "26500", "lowPrice": "21600",
       "prevChangeRate": "99.13", "tradeAmount": "283189493000", "marketSum": "162361000000.0",
       "week52HighPrice": "26500", "week52LowPrice": "21600"}


def _row(**kw):
    return {**ROW, **kw}


def test_from_default_maps_to_old_schema():
    r = nr._kr_row(nr.from_default(ROW))
    assert r["ticker"] == "0159M0.KQ" and r["name"] == "엠디에스코리아" and r["price"] == "22900"
    assert r["pct"] == 99.13 and r["mcap"] == 1623.61 and r["value"] == 2831.89 and r["vol"] == "11669127"
    assert nr._kr_row(nr.from_default(_row(sosok="0")))["ticker"] == "0159M0.KS"
    assert nr._kr_row(nr.from_default(_row(upDownGb="5", prevChangeRate="3.2")))["pct"] == -3.2
    assert nr._kr_row(nr.from_default(_row(upDownGb="4", prevChangeRate="-30")))["pct"] == -30.0
    assert nr._is_real_stock(nr.from_default(ROW)) and not nr._is_real_stock(nr.from_default(_row(type="EF")))


def test_52w_rows_are_checked_against_the_definition():
    f = lambda **kw: nr.from_default(_row(**kw))                  # noqa: E731
    assert nr.at_52w_extreme(f(), "high52week")
    assert not nr.at_52w_extreme(f(highPrice="25000"), "high52week")
    assert nr.at_52w_extreme(f(), "low52week") and not nr.at_52w_extreme(f(lowPrice="22000"), "low52week")
    assert nr.at_52w_extreme(f(week52HighPrice=None), "high52week")   # 못 재면 탈락시키지 않는다
    assert nr.at_52w_extreme(f(highPrice="1"), "up")


def test_default_paged_walks_start_index(monkeypatch):
    asked = []

    def fake(url, *a, params=None, **k):
        asked.append(params["startIdx"])
        n = nr._PAGE_SIZE if params["startIdx"] == 0 else 7
        return [_row(itemcode=f"{params['startIdx'] + i:06d}") for i in range(n)], ""
    monkeypatch.setattr(nd, "get_json", fake)
    rows, why = nr.default_paged2("up", 500)
    assert why == "" and len(rows) == nr._PAGE_SIZE + 7 and asked == [0, nr._PAGE_SIZE]
    monkeypatch.setattr(nd, "get_json", lambda *a, **k: (None, nd.http_reason(400, 5)))
    rows, why = nr.default_paged2("up", 50)
    assert rows == [] and "400" in why


def test_old_route_is_not_asked_when_new_list_answers(monkeypatch):
    urls = []

    def fake(url, *a, params=None, **k):
        urls.append(url)
        return ([_row()], "") if url == nr.DEFAULT_URL else (None, nd.http_reason(404, 3))
    monkeypatch.setattr(nd, "get_json", fake)
    d = nr.fetch_kr_movers(limit=5)
    assert d["up"][0]["ticker"] == "0159M0.KQ" and d["reason"] == "" and not d["fallback"]
    assert all(u == nr.DEFAULT_URL for u in urls)


def test_highlow_uses_new_list_and_filters_definition(monkeypatch):
    def fake(url, *a, params=None, **k):
        if url != nr.DEFAULT_URL:
            return None, nd.http_reason(404, 3)
        if params["orderType"] == "high52week":
            return [_row(), _row(itemcode="000001", highPrice="20000")], ""
        return [_row(itemcode="000002", lowPrice="21000")], ""
    monkeypatch.setattr(nd, "get_json", fake)
    d = nr.fetch_kr_highlow(limit=50)
    assert [r["ticker"] for r in d["high"]] == ["0159M0.KQ"] and [r["ticker"] for r in d["low"]] == ["000002.KQ"]


def test_volume_board_uses_new_list_only_when_sorted(tmp_path, monkeypatch):
    import bot.finviz_client as fv
    import bot.kr_volume_client as kv
    monkeypatch.setattr(fv, "_CACHE_DIR", tmp_path)
    desc = [_row(itemcode=f"{i:06d}", tradeVolume=str(1000 - i)) for i in range(12)]
    monkeypatch.setattr(nd, "get_json", lambda url, *a, **k: (desc, "") if url == nr.DEFAULT_URL else (None, "x"))
    out = kv.fetch_kr_volume_top(limit=5)
    assert out["sort"] == "quantTop" and out["rows"][0]["ticker"] == "000000.KQ" and out["has_hl"]
    (tmp_path / kv._CACHE).unlink()
    asc = list(reversed(desc))
    called = []
    monkeypatch.setattr(nd, "get_json", lambda url, *a, **k: (asc, "") if url == nr.DEFAULT_URL else (None, "x"))
    monkeypatch.setattr(kv, "learn_sort_type", lambda force=False: (called.append(1), ("", "막힘", []))[1])
    monkeypatch.setattr(kv, "_bulk_fallback", lambda out, notes, det: (out.update(reason=" · ".join(det)), out)[1])
    out = kv.fetch_kr_volume_top(limit=5)
    assert called and "거래량 내림차순이 아니라" in out["reason"]
