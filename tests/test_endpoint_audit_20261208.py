"""외부 API 주소·키 상태 감사(사용자 2026-12-08) — 갈래 판정 · 주소 이전 탐색 · 한 줄 판정."""
import pytest

from bot.scripts import endpoint_audit as ea
from bot import datagokr_routes as dr


def test_candidates_versions_only_old_datagokr_routes():
    old = "https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo"
    c = dr.candidates(old)
    assert c[0] == "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2"
    assert len(c) == 4 and all("_V" in u for u in c)
    assert dr.candidates("https://apis.data.go.kr/1160100/GetStocRighScheService_V2/getRighExerReasSche_V2") == []
    assert dr.candidates("https://opendart.fss.or.kr/api/company.json") == []


@pytest.mark.parametrize("fam,status,text,want", [
    ("datagokr", 403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR", "unreg"),
    ("datagokr", 200, "<returnAuthMsg>DEADLINE_HAS_EXPIRED_ERROR</returnAuthMsg>", "expired"),
    ("datagokr", 200, "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR", "limit"),
    ("datagokr", 404, "API not found", "not_found"),
    ("datagokr", 200, '{"response":{"header":{"resultCode":"00"}}}', "ok"),
    ("datagokr", 200, "<header><resultCode>03</resultCode></header>", "nodata"),
    ("datagokr", 500, "x", "outage"),
    ("odcloud", 401, '{"code":-4,"msg":"등록되지 않은 인증키 입니다."}', "unreg"),
    ("odcloud", 200, '{"currentCount":1,"data":[{}]}', "ok"),
    ("dart", 200, '{"status":"000"}', "ok"),
    ("dart", 200, '{"status":"010","message":"등록되지 않은 키"}', "unreg"),
    ("dart", 200, '{"status":"020"}', "limit"),
    ("ecos", 200, '{"RESULT":{"CODE":"INFO-100","MESSAGE":"인증키가 유효하지 않습니다"}}', "unreg"),
    ("ecos", 200, '{"StatisticTableList":{"row":[{}]}}', "ok"),
    ("fred", 400, '{"error_message":"Bad Request.  The value for variable api_key is not registered."}', "unreg"),
    ("fred", 200, '{"seriess":[{}]}', "ok"),
    ("edinet", 200, '{"metadata":{"status":"200"}}', "ok"),
    ("edinet", 200, '{"metadata":{"status":"401"}}', "unreg"),
    ("alphav", 200, '{"Information":"rate limit"}', "limit"),
    ("alphav", 200, '{"Global Quote":{}}', "ok"),
    ("finnhub", 401, "", "unreg"),
    ("naver", 200, "{}", "ok"),
    ("rone", 200, '{"RESULT":{"CODE":"ERROR-290"}}', "unreg"),
    ("rone", 200, '{"SttsApiTbl":[{"head":[{"RESULT":{"CODE":"INFO-000"}}]}]}', "ok"),
])
def test_classify(fam, status, text, want):
    assert ea.classify(fam, status, text) == want


class _R:
    def __init__(self, code, text):
        self.status_code, self.text = code, text


def _spec(**kw):
    base = {"group": "g", "label": "금융위원회_주식시세정보",
            "url": "https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo",
            "params": {}, "keys": ("DATA_GO_KR_API_KEY",), "family": "datagokr",
            "key_param": "serviceKey", "owner": "trade/price_provider.py", "auto": False, "headers": {}}
    base.update(kw)
    return base


def test_moved_route_found_and_named(monkeypatch):
    import httpx
    seen = []

    def fake(url, params=None, **k):
        seen.append(url)
        if "_V2/getStockPriceInfo_V2" in url and "/service/" not in url:
            return _R(200, '{"response":{"header":{"resultCode":"00"}}}')
        return _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
    monkeypatch.setattr(httpx, "get", fake)
    monkeypatch.setattr(ea, "_key", lambda names: ("SeCrEtKeY", names[0]))
    sp = _spec()
    res = ea.probe(sp)
    assert res["kind"] == "unreg" and res["new_url"].endswith("_V2/getStockPriceInfo_V2")
    mark, line = ea.verdict(sp, res)
    assert mark == "❌" and "주소 이전" in line and "코드 반영 필요(trade/price_provider.py" in line
    assert "SeCrEtKeY" not in line
    # 수집이 자동 전환하는 클라이언트면 고칠 게 없다 — 참고
    mark2, line2 = ea.verdict(_spec(auto=True, owner="bot/fsc_client.py"), res)
    assert mark2 == "(참고)" and "자동 전환" in line2


def test_unregistered_everywhere_points_to_portal(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"))
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))
    sp = _spec()
    res = ea.probe(sp)
    assert res["new_url"] == "" and len(res["tried"]) == 4
    mark, line = ea.verdict(sp, res)
    assert mark == "❌" and "후보도 실패" in line and "개발계정" in line


def test_nokey_is_reference_not_red(monkeypatch):
    monkeypatch.setattr(ea, "_key", lambda names: ("", names[0]))
    sp = _spec()
    mark, line = ea.verdict(sp, ea.probe(sp))
    assert mark == "(참고)" and "키 미설정" in line


def test_specs_read_client_constants():
    """주소는 클라이언트 상수에서 — 감사가 깨진 상수를 조용히 넘기지 않는다(#35·#38)."""
    specs = ea._specs()
    assert not [s for s in specs if s["family"] == "broken"], [s["label"] for s in specs if s["family"] == "broken"]
    from bot import fsc_client as f
    assert any(s["url"] == "/".join(f._PRICE) for s in specs)
    from trade import price_provider as pp
    assert any(s["url"] == pp.DATAPORTAL_ENDPOINT and s["keys"] == ("TRADE_DATA_GO_KR_KEY",) for s in specs)


def test_main_summary_has_no_verdict_glyph(monkeypatch, capsys):
    monkeypatch.setattr(ea, "_key", lambda names: ("", names[0] if names else ""))
    import httpx
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _R(200, "{}"))
    ea.main()
    out = capsys.readouterr().out
    summary = [ln for ln in out.splitlines() if ln.startswith("요약:")]
    assert summary and "❌" not in summary[0] and "✅" not in summary[0]


def test_registered_in_sweep():
    from bot import audit_sweep
    assert any(m == "bot.scripts.endpoint_audit" for _n, m, _c in audit_sweep.AUDITS)


def test_client_ladder_alt_counts_as_ok(monkeypatch):
    """실거래는 클라이언트가 경로 목록을 차례로 시도 — 2번째가 정상이면 ✅(첫 주소만 재면 거짓 ❌)."""
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: (
        _R(200, "<resultCode>000</resultCode>") if url.endswith("Dev") else _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR")))
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))
    sp = _spec(url="https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
               alts=("https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",))
    res = ea.probe(sp)
    mark, line = ea.verdict(sp, res)
    assert mark == "✅" and "사다리" in line and "Dev" in line
    real = [s for s in ea._specs() if "실거래" in s["label"]]
    assert real and all(s["alts"] for s in real)


# ── 배포 전 리뷰 반영 ────────────────────────────────────────────────────
def test_sec_probe_uses_product_user_agent():
    from bot.edgar_client import _UA
    sec = next(s for s in ea._specs() if s["family"] == "sec")
    assert sec["headers"]["User-Agent"] == _UA


def test_naver_missing_secret_is_nokey_not_unregistered(monkeypatch):
    monkeypatch.setattr(ea, "_key", lambda names: ("id", names[0]) if names[0] == "NAVER_CLIENT_ID" else ("", names[0]))
    sp = next(s for s in ea._specs() if s["family"] == "naver")
    res = ea.probe(sp)
    mark, line = ea.verdict(sp, res)
    assert res["kind"] == "nokey" and mark == "(참고)" and "NAVER_CLIENT_SECRET" in line


def test_encoded_key_keeps_minimal_params(monkeypatch):
    import httpx
    seen = []
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: seen.append(url) or _R(200, "<resultCode>00</resultCode>"))
    ea._request(_spec(), _spec()["url"], "Ab%2Bc")
    assert "numOfRows=1" in seen[0] and "resultType=json" in seen[0] and "serviceKey=Ab%2Bc" in seen[0]


def test_fred_probe_matches_product_path():
    fred = next(s for s in ea._specs() if s["family"] == "fred")
    assert fred["url"].endswith("/fred/series/observations")


def test_ladder_and_version_tries_are_named_apart(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"))
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))
    sp = _spec(url="https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
               alts=("https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",))
    _m, line = ea.verdict(sp, ea.probe(sp))
    assert "클라이언트 사다리 getRTMSDataSvcAptTradeDev" in line and "/ 버전 후보 " in line


# ── 2026-12-08 VM 실측 반영 ─────────────────────────────────────────────
def test_fred_observations_is_ok():
    assert ea.classify("fred", 200, '{"realtime_start":"2026-11-26","observations":[{}]}') == "ok"


def test_all_versions_missing_says_service_renamed(monkeypatch):
    """주식발행: 옛 주소 미등록 · _V2/_V3 전부 not_found — '승인 확인' 이 아니라 '이름 개편·별도 데이터셋'."""
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: (
        _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR") if "_V" not in url else _R(400, "API not found")))
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))
    sp = _spec(url="https://apis.data.go.kr/1160100/GetStkIssuInfoService/getStkIssuInfo")
    _m, line = ea.verdict(sp, ea.probe(sp))
    assert "버전 주소가 없다" in line and "End Point" in line and "승인·활용기간 확인" not in line


def test_trade_price_endpoint_is_v2():
    from trade import price_provider as pp
    assert pp.DATAPORTAL_ENDPOINT.endswith("/GetStockSecuritiesInfoService_V2/getStockPriceInfo_V2")
    from bot import datagokr_routes as dr
    assert dr.candidates(pp.DATAPORTAL_ENDPOINT) == []      # 이미 버전 주소 — 감사가 후보를 또 찾지 않는다


# ── 사용자 2026-12-08 결정: 폴백 가운데 단은 주소가 없어도 (참고) ─────────
def test_fallback_step_missing_route_is_reference(monkeypatch):
    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, params=None, **k: (
        _R(403, "SERVICE_KEY_IS_NOT_REGISTERED_ERROR") if "_V" not in url else _R(404, "API not found")))
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))
    sb = next(s for s in ea._specs() if s["owner"] == "bot/seibro_client.py")
    assert sb["fallback"] and "pykrx" in sb["fallback"]
    mark, line = ea.verdict(sb, ea.probe(sb))
    assert mark == "(참고)" and "원천 오퍼레이션 없음" in line and "네이버" in line
    # 폴백이 없는 서비스는 그대로 ❌ — 면제가 새지 않는다
    sp = _spec(url="https://apis.data.go.kr/1160100/GetStkIssuInfoService/getStkIssuInfo")
    assert ea.verdict(sp, ea.probe(sp))[0] == "❌"
    # 원천은 답하는데 키가 만료면 폴백이 있어도 ❌(고칠 수 있다)
    assert ea.verdict(sb, {"kind": "expired", "status": 200, "tried": [], "new_url": "", "sample": "", "secs": 0})[0] == "❌"
