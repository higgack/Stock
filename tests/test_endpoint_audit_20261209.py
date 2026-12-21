"""2026-12-09 감사: 버전 후보가 '호출 한도' 로 답하면 그 주소는 있다 — '새 주소 확인' 을 시키지 않는다."""
import importlib

ea = importlib.import_module("bot.scripts.endpoint_audit")


class _R:
    def __init__(self, code, text):
        self.status_code, self.text = code, text


def _spec(**kw):
    base = {"group": "g", "label": "금융위원회_주식시세정보",
            "url": "https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo",
            "params": {}, "keys": ("DATA_GO_KR_API_KEY",), "family": "datagokr",
            "key_param": "serviceKey", "owner": "bot/fsc_client.py", "auto": True, "headers": {}}
    base.update(kw)
    return base


def _stub(monkeypatch, v2_text):
    import httpx

    def get(url, params=None, **k):
        if url.endswith("_V2") and "/service/" not in url:
            return _R(429, v2_text)
        return _R(404, "API not found")
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(ea, "_key", lambda names: ("k", names[0]))


def test_version_candidate_rate_limited_is_not_missing_address(monkeypatch):
    _stub(monkeypatch, "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR")
    sp = _spec()
    res = ea.probe(sp)
    assert ("limit" in [k for _p, k in res["tried"]]) and not res["new_url"]
    mark, line = ea.verdict(sp, res)
    assert mark == "⚠️", line
    assert "주소는 있다" in line and "getStockPriceInfo_V2" in line and "새 주소 확인" not in line
    assert "자동 전환" in line
    # 코드가 자동 전환하지 않는 클라이언트면 고칠 자리를 댄다
    line2 = ea.verdict(_spec(auto=False, owner="trade/price_provider.py"), res)[1]
    assert "trade/price_provider.py" in line2 and "바꿀 것" in line2


def test_all_candidates_missing_stays_red(monkeypatch):
    # 반대 증거: 버전 후보가 전부 없으면 여전히 ❌(한도 갈래가 새지 않는다)
    _stub(monkeypatch, "API not found")
    sp = _spec()
    mark, line = ea.verdict(sp, ea.probe(sp))
    assert mark == "❌" and "End Point" in line


def test_gics_fixed_explanation_is_static_region():
    # 고정 설명의 ⚠️ 가 4일째 '그대로' 로 결산 ❌ 가 됐다(#470) — 생성부가 고정 구역이라 밝힌다.
    from bot.dashboard import _render_gics_candidates_page
    from bot.page_health import visible_chunks
    html = _render_gics_candidates_page([])
    # 2026-12-21 문구 교체(채택 = 자동 반영) — 고정 구역 계약은 그대로다.
    assert "채택을 누르면 봇이" in html                       # 화면엔 그대로 보인다
    assert not any("채택을 누르면 봇이" in c for c in visible_chunks(html))
