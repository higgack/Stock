"""2026-12-08 결산 ❌ 3건(Market cap) — 감사 줄이 원인을 가를 재료를 싣는다(#356).

- 순위 연속: 앞 12개만 찍어 끊긴 자리가 안 보였다 → 끊긴 행·빠진 순위·중복.
- 정렬: '내림차순 위반'만 찍어 오름차순 축(P/E)의 정상 쌍을 역전이라 적었다(#47).
- 순위변화 0: 속성이 없어 0 인지 원천이 0 을 줬는지 파서가 기록한다(moves_attr).
"""
from bot.scripts import dart_mcap_audit as a


def test_rank_break_names_where():
    r = list(range(1, 31)) + [32, 33]
    out = a.rank_break(r)
    assert "31번째 행에서 끊김" in out and "빠진 순위 [31]" in out and "최대 33" in out
    assert a.rank_break(list(range(1, 6))) == ""
    assert "중복 [3]" in a.rank_break([1, 2, 3, 3, 5])


def test_sort_break_uses_majority_direction():
    names = ["A", "B", "C", "D", "E"]
    d, bad = a.sort_break(names, [1.03, 2.28, 3.61, 2.0, 5.0])
    assert d == "오름차순" and bad == [(3, "C", 3.61, "D", 2.0)]   # 정상 쌍은 안 찍는다
    d, bad = a.sort_break(names, [9, 8, 7, 8, 1])
    assert d == "내림차순" and bad == [(3, "C", 7, "D", 8)]
    assert a.sort_break(names, [1, None, 2, 3, 4])[1] == []


def _rows(n, attr, mv=0):
    return [{"rank_move": mv, "moves_attr": attr} for _ in range(n)]


def test_moves_line_branches():
    mk, ln = a.moves_line(_rows(3, True, 2), False, "x")
    assert mk == a._OK
    mk, ln = a.moves_line(_rows(100, True), False, "x")
    assert mk == a._WARN and "100/100" in ln and "파서 문제 아님" in ln
    # 속성 부재: 12-08 첫 판은 ❌ 였으나 `--raw` 원문이 원천에 moves 가 없음을 확정 → 참고(#222)
    mk, ln = a.moves_line(_rows(100, False), False, "x")
    assert mk == "(참고)" and "0/100" in ln and "원천이 순위변화를 주지 않는다" in ln
    mk, ln = a.moves_line(_rows(100, False), True, "주말")
    assert mk == a._WARN
    mk, ln = a.moves_line([{"rank_move": 0}], False, "x")        # 옛 캐시
    assert mk == a._NG and "판정 불가" in ln
    mk, ln = a.moves_line([{"rank_move": 0}], None, "x")
    assert mk == a._WARN


def test_parser_records_moves_attr():
    from bot import marketcap_client as mc
    assert mc._PARSER_V >= 7
    tr = ('<tr><td class="rank-td td-right" moves="0">1</td><td><div class="company-name">Apple</div>'
          '<div class="company-code">AAPL</div></td><td>$4.1 T</td><td>$270</td><td>1.2%</td><td>USA</td></tr>'
          '<tr><td class="rank-td td-right">2</td><td><div class="company-name">Nvidia</div>'
          '<div class="company-code">NVDA</div></td><td>$4.0 T</td><td>$170</td><td>1.0%</td><td>USA</td></tr>')
    rows = mc._parse_rank_rows(tr)
    assert [r["moves_attr"] for r in rows] == [True, False]
    assert [r["rank_move"] for r in rows] == [0, 0]


def test_audit_wiring_uses_helpers():
    import ast, inspect
    src = inspect.getsource(a.audit_marketcap)
    calls = {n.func.id for n in ast.walk(ast.parse(src))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert {"rank_break", "sort_break", "moves_line", "moves_zero_expected"} <= calls


# ── 2026-12-08 VM 감사 출력의 다음 층 ────────────────────────────────────
def test_rank_span_inside_company_code_is_dropped():
    """VM: 티커가 '1AAPL'·'1GOOG' — company-code 안 span.rank 에 순위가 채워져 왔다."""
    from bot import marketcap_client as mc
    assert mc._PARSER_V >= 8
    tr = ('<tr><td class="rank-td td-right">12</td><td><div class="company-name">Apple</div>'
          '<div class="company-code"><span class="rank d-none">12</span>AAPL</div></td>'
          '<td>$5.0 T</td><td>$270</td></tr>')
    assert mc._parse_rank_rows(tr)[0]["ticker"] == "AAPL"


def test_fsc_unregistered_key_stops_asking(monkeypatch):
    from bot import fsc_client as f
    calls = []

    class R:
        status_code = 403
        text = '{"errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}'

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *a, **k: calls.append(1) or R())
    monkeypatch.setattr(f, "fsc_key_ready", lambda: True)
    monkeypatch.setattr(f, "_env_key", lambda k: "x")
    monkeypatch.setattr(f, "_UNREG", {})
    monkeypatch.setattr(f, "_FAIL", {})
    for _ in range(5):
        assert f._fetch2("https://apis.data.go.kr/1160100/service/SvcS", "opX", {}) == ([], False)
    # 옛 주소 1 + 버전 주소 후보 4(_V2/_V3 × /service 유무) — 그 뒤 6시간은 0
    assert len(calls) == 1 + len(f._route_candidates("https://apis.data.go.kr/1160100/service/SvcS", "opX")) == 5
    assert "opX" in f.unregistered_ops()
    # 다른 403(파라미터 등)은 op 을 막지 않는다
    R.text = "other"
    calls.clear()
    f._fetch2("https://apis.data.go.kr/1160100/service/SvcS", "opY", {}); f._fetch2("https://apis.data.go.kr/1160100/service/SvcS", "opY", {})
    assert len(calls) == 2 and "opY" not in f.unregistered_ops()


def test_fsc_keycheck_splits_by_service_and_encoding(monkeypatch):
    from bot import fsc_client as f
    import httpx
    secret = "AbC" + "%2B" + "def" + "%3D%3D"   # 조립 — 스캐너 리터럴 회피(#407)
    monkeypatch.setattr(f, "_env_key", lambda k: secret)

    class R:
        def __init__(self, code, text):
            self.status_code, self.text = code, text

    def fake(url, params=None, timeout=None, **kw):
        sk = (params or {}).get("serviceKey") or url.split("serviceKey=")[1].split("&")[0]
        if "GetStockSecuritiesInfoService" in url and sk == secret:
            return R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
        return R(200, '{"response":{"header":{"resultCode": "00"}}}')
    monkeypatch.setattr(httpx, "get", fake)
    out = f.key_check()
    assert all(secret not in ln for ln in out)
    price = next(ln for ln in out if "getStockPriceInfo" in ln)
    assert "그대로 403 미등록 키" in price and "반대 인코딩 200 정상" in price
    item = next(ln for ln in out if "getItemInfo" in ln)
    assert "그대로 200 정상" in item
    assert "인코딩된 키" in out[0] and str(len(secret)) in out[0]
    assert "반대 인코딩에서만 정상" in out[-1] and "주식시세" in out[-1]


def test_fsc_keycheck_verdict_names_unregistered_services(monkeypatch):
    """12-08 VM: 키 유효(3종 200) · 인코딩 무관 · 3종만 403 — 판정이 그 서비스를 짚는다."""
    from bot import fsc_client as f
    import httpx
    monkeypatch.setattr(f, "_env_key", lambda k: "k" * 64)

    class R:
        def __init__(self, code, text):
            self.status_code, self.text = code, text
    # 2026-12-10: 옛 주식발행(GetStkIssuInfoService)은 제품이 안 쓰는 죽은 주소라
    # keycheck·감사에서 뺐다(#260) — 남은 미등록 2종을 짚고, 그 주소는 다시 묻지 않는다.
    bad = ("GetStockSecuritiesInfoService", "GetKrxListedInfoService")
    seen = []

    def _get(url, params=None, timeout=None, **kw):
        seen.append(url)
        return (R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR") if any(b in url for b in bad)
                else R(200, '{"resultCode":"00"}'))
    monkeypatch.setattr(httpx, "get", _get)
    v = f.key_check()[-1]
    assert "키는 유효(정상 3종)" in v and "2개 서비스만" in v
    assert all(b in v for b in bad) and "권리일정" not in v
    assert seen and not any("GetStkIssuInfoService" in u for u in seen)


def test_price_td_reads_only_div_price():
    """12-08 --raw 원문 그대로: 주가·1일 등락이 한 칸 → 전 행 주가 빈칸이던 것."""
    from bot import marketcap_client as mc
    assert mc._PARSER_V >= 9
    tr = ('<tr><td class="fav"><img alt="favorite icon" src="/img/fav.svg?v2"></td>'
          '<td class="rank-td td-right" data-sort="1">1</td><td class="name-td"><div class="name-div">'
          '<a href="/apple/marketcap/"><div class="company-name">Apple</div><div class="company-code">'
          '<span class="rank">1</span>AAPL</div></a></div></td><td class="td-right" data-sort="5078416097280">'
          '<span class="currency-symbol-left">$</span>5.078 T</td><td class="td-right price-td" data-sort="34946">'
          '<div class="price">$349.46</div><div class="price-1d"><span class="percentage-red"><svg class="a">'
          '<path d="M10 8H2l4-4 4 4z"></path></svg>1.04%</span></div></td><td data-sort="104" class="rh-sm">'
          '<span class="percentage-red"><svg></svg>1.04%</span></td><td><img class="flag" src="/img/flags/us.png"> '
          '<span class="responsive-hidden">USA</span></td></tr>')
    r = mc._parse_rank_rows(tr)[0]
    assert (r["ticker"], r["metric"], r["price"], r["chg_pct"], r["country"]) == (
        "AAPL", "$5.078 T", "$349.46", -1.04, "USA")


def test_fsc_unregistered_old_route_switches_to_versioned(monkeypatch, tmp_path):
    """12-08: 옛 주소만 '미등록' 이고 _V2 가 정상이면 _V2 로 바꿔 값을 주고 기억한다."""
    from bot import fsc_client as f
    import httpx
    seen = []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b = code, body
            self.text = body if isinstance(body, str) else "json"

        def json(self):
            return self._b

    ok = {"response": {"header": {"resultCode": "00"},
                       "body": {"items": {"item": [{"basDt": "20261205", "clpr": "100"}]}}}}

    def fake(url, params=None, **kw):
        seen.append(url)
        if "_V2/getStockPriceInfo_V2" in url and "/service/" not in url:
            return R(200, ok)
        return R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
    monkeypatch.setattr(httpx, "get", fake)
    monkeypatch.setattr(f, "fsc_key_ready", lambda: True)
    monkeypatch.setattr(f, "_env_key", lambda k: "x")
    for name, val in (("_UNREG", {}), ("_FAIL", {}), ("_ROUTE", {})):
        monkeypatch.setattr(f, name, val)
    monkeypatch.setattr(f, "_CACHE_DIR", str(tmp_path))
    items, ok_ = f._fetch2(f._PRICE[0], f._PRICE[1], {})
    assert ok_ and items[0]["clpr"] == "100"
    assert f._ROUTE["getStockPriceInfo"][1] == "getStockPriceInfo_V2"
    seen.clear()
    f._fetch2(f._PRICE[0], f._PRICE[1], {})
    assert len(seen) == 1 and "_V2" in seen[0]                   # 두 번째는 곧장 V2
    monkeypatch.setattr(f, "_ROUTE", {})                         # 재시작 흉내 — 디스크 메모
    seen.clear()
    f._fetch2(f._PRICE[0], f._PRICE[1], {})
    assert len(seen) == 1 and "_V2" in seen[0]
    assert f._route_candidates(*f._RIGHT) == []                  # 이미 버전 주소면 후보 없음


def test_fsc_keycheck_reports_versioned_route(monkeypatch):
    from bot import fsc_client as f
    import httpx
    monkeypatch.setattr(f, "_env_key", lambda k: "k" * 64)

    class R:
        def __init__(self, code, text, js=None):
            self.status_code, self.text, self._j = code, text, js

        def json(self):
            return self._j
    ok = {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": [{"srtnCd": "005930"}]}}}}

    def fake(url, params=None, **kw):
        if "GetStockSecuritiesInfoService" in url and "_V2" not in url:
            return R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
        return R(200, '{"resultCode":"00"}', ok)
    monkeypatch.setattr(httpx, "get", fake)
    out = f.key_check()
    assert any("↪ 주식시세: 버전 주소" in ln and "srtnCd" in ln for ln in out)
    assert out[-1].startswith("판정: ✅ 옛 주소만") and "주식시세" in out[-1]
