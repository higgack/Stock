"""외부 API 엔드포인트 전수 점검 — 주소 이전·미등록·만료·한도·장애를 갈래로 가르고, 주소가
옮겨 갔으면 새 주소를 실호출로 찾아 알린다.

사용자 2026-12-08: "이런식으로 주소가 바뀌어서 안되면 이런거 검증하고 찾아내서 알려줘서 이번처럼
다시 등록할 수 있는 검증 — 우리가 가진 거 전체적으로 다 볼 수 있게". 금융위 주식시세·종목정보·
주식발행 3종이 '미등록 서비스키'(403)였는데 원인은 신청이 아니라 **주소 버전 이전**(`_V2`)이었다
(`bot.datagokr_routes`). 원천별 오류 모양은 다 다르고(#82), 같은 '403' 이 미신청·만료·주소 이전을
다 뜻할 수 있어 '키 문제' 로 뭉뚱그리면 사람을 엉뚱한 데로 보낸다(#410).

  cd ~/stock && .venv/bin/python -m bot.scripts.endpoint_audit

⚠️ 주소는 **각 클라이언트의 상수에서 읽는다** — 여기 따로 적으면 클라이언트가 바뀐 뒤 감사가 옛
주소를 잰다(#35·#38). 클라이언트에 상수가 없는 원천(DART·FRED 등 고정 공개 주소)만 여기 둔다.
⚠️ 원천마다 한 번만, 최소 크기로 묻는다(하루 30여 콜). 읽기 전용 — 캐시·차단기를 안 쓴다.
⚠️ 키 값·키가 든 URL 은 찍지 않는다(§Secrets) — 경로만 찍는다.
⚠️ 못 보는 축(#274): KIS(토큰 발급이 분당 1회 — `kis_flow_audit` 가 매일 잰다)·KRX 로그인
  (data.krx.co.kr)·Gemini·텔레그램은 여기서 재지 않는다. 응답 **필드 이름**의 변화도 못 본다 —
  주소가 살아 있고 필드만 바뀌면 화면별 감사가 잡는다.
"""
from __future__ import annotations

import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

_VER = 3
_KST = timezone(timedelta(hours=9))
_TIMEOUT = 15
_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# 갈래 → (표식, 사람 문장). 처방이 다른 것은 다른 갈래다(#82).
_KIND = {
    "ok": ("✅", "정상"),
    "nodata": ("✅", "정상(조회 창에 자료 없음 — 주소·키는 살아 있다)"),
    "unreg": ("❌", "미등록 서비스키"),
    "expired": ("❌", "활용기간 만료"),
    "denied": ("❌", "접근 거부(키·IP 권한)"),
    "not_found": ("❌", "주소 없음(404·서비스 없음)"),
    "limit": ("⚠️", "호출 한도 초과 — 내일 다시 잰다"),
    "outage": ("⚠️", "원천 장애·시간 초과 — 내일 다시 잰다"),
    "param": ("⚠️", "요청 형식 거절 — 이 점검의 질의 파라미터가 맞지 않을 수 있다"),
    "nokey": ("(참고)", "키 미설정 — 이 원천을 쓰는 기능이 꺼져 있다"),
    "unknown": ("⚠️", "판정 불가 응답"),
}


def _now() -> datetime:
    return datetime.now(_KST)


def _key(names: tuple[str, ...]) -> tuple[str, str]:
    """(값, 이름) — `bot.env_keys` 로 읽고(.env 폴백), trade 키는 `~/stock-trade/.env` 도 본다."""
    from bot.env_keys import env_key, remember_secret
    for n in names:
        v = env_key(n)
        if not v and n.startswith("TRADE_"):
            try:
                from dotenv import dotenv_values
                v = (dotenv_values(os.path.expanduser("~/stock-trade/.env")).get(n) or "").strip()
            except Exception:                                  # noqa: BLE001
                v = ""
        if v:
            remember_secret(v)
            return v, n
    return "", names[0] if names else ""


def _ym(months_back: int = 2) -> str:
    d = _now().date().replace(day=1)
    for _ in range(months_back):
        d = (d - timedelta(days=1)).replace(day=1)
    return d.strftime("%Y%m")


def _specs() -> list[dict]:
    """점검 대상 — 주소는 클라이언트 상수에서. 하나를 못 읽으면 그 줄만 '판정 불가' 로 남는다."""
    S: list[dict] = []
    begin = (_now().date() - timedelta(days=10)).strftime("%Y%m%d")
    dg = ("DATA_GO_KR_API_KEY",)

    def add(group, label, url, params=None, *, keys=dg, family="datagokr", key_param="serviceKey",
            owner="", auto=False, headers=None, alts=(), need=(), fallback=""):
        S.append({"group": group, "label": label, "url": url, "params": params or {},
                  "keys": keys, "family": family, "key_param": key_param,
                  "owner": owner, "auto": auto, "headers": headers or {}, "alts": tuple(alts),
                  "need": tuple(need), "fallback": fallback})

    try:
        from bot import fsc_client as f
        g = "금융위원회 (data.go.kr · DATA_GO_KR_API_KEY)"
        own = "bot/fsc_client.py"
        add(g, "금융위원회_주식시세정보", "/".join(f._PRICE), {"beginBasDt": begin, "likeSrtnCd": "005930"}, owner=own, auto=True)
        add(g, "금융위원회_KRX상장종목정보", "/".join(f._ITEM), {"likeSrtnCd": "005930"}, owner=own, auto=True)
        add(g, "금융위원회_주식발행정보", "/".join(f._STKISSU), {}, owner=own, auto=True)
        add(g, "금융위원회_주식권리일정", "/".join(f._RIGHT), {}, owner=own, auto=True)
        add(g, "금융위원회_기업지배구조(소액주주)", "/".join(f._CGDISC), {}, owner=own, auto=True)
        add(g, "금융위원회_주식발행(의무보호예수)", "/".join(f._LOCKUP), {}, owner=own, auto=True)
        add(g, "금융위원회_증권상품시세(ETF)", f"{f._SECPROD}/getETFPriceInfo", {"beginBasDt": begin}, owner=own, auto=True)
        add(g, "금융투자협회_종합통계(증시자금)", f"{f._KOFIA_BASE}/{f._OP_DEPOSIT}", {}, owner=own, auto=True)
        add(g, "금융투자협회_종합통계(신용공여)", f"{f._KOFIA_BASE}/{f._OP_CREDIT}", {}, owner=own, auto=True)
        _cb = next(op for op, *_ in f._DILUTION_OPS)
        add(g, "금융위원회_주식발행공시(CB)", f"{f._DISC_BASE}/{_cb}", {}, owner=own, auto=True)
    except Exception as exc:                                   # noqa: BLE001
        add("금융위원회 (data.go.kr)", f"주소 상수 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot import seibro_client as sb
        add("금융위원회 (data.go.kr · DATA_GO_KR_API_KEY)", "금융위원회_주식시세(외국인 보유)",
            f"{sb._SERVICE_NEW}/{sb._OP}", {"beginBasDt": begin, "likeSrtnCd": "005930"},
            owner="bot/seibro_client.py",
            # 이 주소는 폴백 가운데 단 — 주소가 사라지면 고칠 게 없으므로 매일 ❌ 대신 (참고)(사용자 2026-12-08 결정).
            # 대체 경로는 호출부 그대로(dashboard 보유 상세 · pykrx_client.get_kr_flow_trend) — 추이는 pykrx 만이다.
            fallback="보유 상세는 pykrx·네이버가 대체 · 보유 추이는 pykrx(KRX 로그인)만 남음")
    except Exception as exc:                                   # noqa: BLE001
        add("금융위원회 (data.go.kr)", f"seibro 주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot import customs_trade_client as ct
        add("관세청 (data.go.kr · DATA_GO_KR_API_KEY)", "관세청_수출입총괄(신고기준)",
            f"{ct._BASE}/{ct.PATH}", {"strtYymm": _ym(3), "endYymm": _ym(2)}, owner="bot/customs_trade_client.py")
    except Exception as exc:                                   # noqa: BLE001
        add("관세청 (data.go.kr)", f"주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot import realestate_client as re_c
        g = "국토교통부 (data.go.kr · DATA_GO_KR_API_KEY)"
        # 클라이언트는 경로 목록을 **차례로** 시도한다 — 감사도 같은 사다리를 탄다(첫 주소만 재면
        # 사다리 2번째로 멀쩡히 도는 것을 ❌ 로 찍는다, #35).
        for name, paths in (("아파트 매매", re_c._TRADE_PATHS), ("아파트 전월세", re_c._RENT_PATHS),
                            ("오피스텔 매매", re_c._OFFI_PATHS), ("연립다세대 매매", re_c._RH_PATHS)):
            add(g, f"국토교통부_실거래 {name}", f"{re_c._BASE}/{paths[0]}",
                {"LAWD_CD": "11110", "DEAL_YMD": _ym(1)}, owner="bot/realestate_client.py",
                alts=[f"{re_c._BASE}/{p}" for p in paths[1:]])
    except Exception as exc:                                   # noqa: BLE001
        add("국토교통부 (data.go.kr)", f"실거래 주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot import buildperm_client as bp
        add("국토교통부 (data.go.kr · DATA_GO_KR_API_KEY)", "국토교통부_건축HUB 건축인허가",
            f"{bp._AUTH_BASE}/{bp._AUTH_OPS[0]}", {"sigunguCd": "11110", "bjdongCd": "10100", "_type": "json"},
            owner="bot/buildperm_client.py")
    except Exception as exc:                                   # noqa: BLE001
        add("국토교통부 (data.go.kr)", f"건축HUB 주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot import cheongyak_client as cy
        add("한국부동산원 청약홈 (odcloud · DATA_GO_KR_API_KEY)", "청약홈_분양정보",
            f"{cy._BASE}/{cy._DETAIL_ENDPOINTS[0]}", {"page": 1, "perPage": 1, "returnType": "JSON"},
            family="odcloud", owner="bot/cheongyak_client.py")
    except Exception as exc:                                   # noqa: BLE001
        add("청약홈 (odcloud)", f"주소 읽기 실패({type(exc).__name__})", "", family="broken")
    tk = ("TRADE_DATA_GO_KR_KEY",)   # trade 코드는 이 키만 읽는다 — 다른 키로 재면 다른 걸 잰다(#35)
    try:
        from trade import customs as tc
        add("trade 수출입 (data.go.kr · TRADE_DATA_GO_KR_KEY)", "관세청_품목별 수출입실적(HS)",
            tc.ENDPOINT, {"strtYymm": _ym(3), "endYymm": _ym(2), "hsSgn": "8542"}, keys=tk, owner="trade/customs.py")
    except Exception as exc:                                   # noqa: BLE001
        add("trade 수출입 (data.go.kr)", f"주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from trade import customs_provisional as cp
        for kind, (svc, op) in cp.ENDPOINTS.items():
            add("trade 수출입 (data.go.kr · TRADE_DATA_GO_KR_KEY)", f"관세청_잠정 {kind}",
                f"{cp.BASE}/{svc}/{op}", {"strtYymm": _ym(2), "endYymm": _ym(1)}, keys=tk,
                owner="trade/customs_provisional.py")
    except Exception as exc:                                   # noqa: BLE001
        add("trade 수출입 (data.go.kr)", f"잠정 주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from trade import price_provider as pp
        add("trade 수출입 (data.go.kr · TRADE_DATA_GO_KR_KEY)", "금융위원회_주식시세정보(trade 종가)",
            pp.DATAPORTAL_ENDPOINT, {"beginBasDt": begin, "likeSrtnCd": "005930"}, keys=tk,
            owner="trade/price_provider.py")
    except Exception as exc:                                   # noqa: BLE001
        add("trade 수출입 (data.go.kr)", f"종가 주소 읽기 실패({type(exc).__name__})", "", family="broken")
    # ── data.go.kr 밖 — 클라이언트가 고정 공개 주소를 쓰는 원천 ─────────────
    add("DART (opendart · DART_API_KEY)", "기업개황(company.json)",
        "https://opendart.fss.or.kr/api/company.json", {"corp_code": "00126380"},
        keys=("DART_API_KEY",), family="dart", key_param="crtfc_key", owner="bot/dart_client.py")
    add("한국은행 ECOS (BOK_ECOS_API_KEY)", "통계표 목록(StatisticTableList)",
        "https://ecos.bok.or.kr/api/StatisticTableList/{KEY}/json/kr/1/1/", {},
        keys=("BOK_ECOS_API_KEY",), family="ecos", key_param="", owner="bot/bok_ecos_client.py")
    add("FRED (FRED_API_KEY)", "series/observations(GNP)", "https://api.stlouisfed.org/fred/series/observations",
        {"series_id": "GNP", "file_type": "json", "limit": 1, "sort_order": "desc"}, keys=("FRED_API_KEY",), family="fred",
        key_param="api_key", owner="bot/market_overview.py")
    try:
        # 주소는 클라이언트 상수에서(#35). 문자열을 나눈 건 캐시 이름 드리프트 회귀가 경로의
        # "documents.json" 을 캐시 파일 이름으로 읽는 오탐을 피하려는 것이다.
        from bot import edinet_client as _ed
        add("EDINET (EDINET_API_KEY)", "제출 서류 목록", f"{_ed._BASE}/documents" + ".json",
            {"date": (_now().date() - timedelta(days=3)).isoformat(), "type": 1},
            keys=("EDINET_API_KEY",), family="edinet", key_param="Subscription-Key", owner="bot/edinet_client.py")
    except Exception as exc:                                   # noqa: BLE001
        add("EDINET", f"주소 읽기 실패({type(exc).__name__})", "", family="broken")
    add("Finnhub (FINNHUB_API_KEY)", "quote(AAPL)", "https://finnhub.io/api/v1/quote", {"symbol": "AAPL"},
        keys=("FINNHUB_API_KEY",), family="finnhub", key_param="token", owner="bot/finnhub_client.py")
    add("Alpha Vantage (ALPHA_VANTAGE_API_KEY)", "GLOBAL_QUOTE(IBM)", "https://www.alphavantage.co/query",
        {"function": "GLOBAL_QUOTE", "symbol": "IBM"}, keys=("ALPHA_VANTAGE_API_KEY",), family="alphav",
        key_param="apikey")
    add("네이버 오픈API (NAVER_CLIENT_ID/SECRET)", "뉴스 검색", "https://openapi.naver.com/v1/search/news.json",
        {"query": "삼성전자", "display": 1}, keys=("NAVER_CLIENT_ID",), need=("NAVER_CLIENT_SECRET",), family="naver", key_param="",
        owner="bot/naver_news_client.py")
    try:
        from bot import rone_client as ro
        add("한국부동산원 R-ONE (REB_RONE_API_KEY)", "통계표 목록(SttsApiTbl)", f"{ro._BASE}/SttsApiTbl.do",
            {"Type": "json", "pIndex": 1, "pSize": 1}, keys=("REB_RONE_API_KEY",), family="rone",
            key_param="KEY", owner="bot/rone_client.py")
    except Exception as exc:                                   # noqa: BLE001
        add("R-ONE", f"주소 읽기 실패({type(exc).__name__})", "", family="broken")
    try:
        from bot.edgar_client import _UA as _sec_ua      # 제품과 같은 User-Agent(SEC 는 UA 로 거른다, #35)
    except Exception:                                    # noqa: BLE001
        _sec_ua = _UA
    add("SEC EDGAR (키 없음)", "submissions(AAPL)", "https://data.sec.gov/submissions/CIK0000320193.json", {},
        keys=(), family="sec", key_param="", headers={"User-Agent": _sec_ua}, owner="bot/edgar_client.py")
    return S


def _path(url: str) -> str:
    """찍어도 되는 모양 — 호스트·경로만(쿼리·키 자리 제거)."""
    u = url.split("?", 1)[0].replace("/{KEY}", "/…")
    return re.sub(r"^https?://", "", u)


def _request(spec: dict, url: str, key: str):
    import httpx
    params = dict(spec["params"])
    headers = {"User-Agent": _UA, "Accept": "application/json, */*", **spec["headers"]}
    fam, kp = spec["family"], spec["key_param"]
    if fam == "ecos":
        url = url.replace("{KEY}", key)
    elif fam == "naver":
        headers["X-Naver-Client-Id"] = key
        headers["X-Naver-Client-Secret"] = _key(("NAVER_CLIENT_SECRET",))[0]
    elif fam == "edinet":
        params[kp] = key
    if fam == "datagokr":
        params.setdefault("numOfRows", 1)
        params.setdefault("pageNo", 1)
        params.setdefault("resultType", "json")
    if fam not in ("ecos", "naver", "edinet") and kp:
        if "%" in key:          # data.go.kr '인코딩 키' — 다시 인코딩하지 않는다
            from urllib.parse import urlencode
            return httpx.get(f"{url}?{kp}={key}&{urlencode(params)}", headers=headers,
                             timeout=_TIMEOUT, follow_redirects=True)
        params[kp] = key
    return httpx.get(url, params=params, headers=headers, timeout=_TIMEOUT, follow_redirects=True)


def classify(family: str, status: int, text: str) -> str:
    """(원천 가족, HTTP 상태, 본문) → 갈래. 순수 함수 — 원천마다 오류 모양이 다르다(#82)."""
    t = text or ""
    if family in ("datagokr", "odcloud"):
        if "SERVICE_KEY_IS_NOT_REGISTERED" in t or "등록되지 않은 인증키" in t or "<returnReasonCode>30<" in t:
            return "unreg"
        if "DEADLINE_HAS_EXPIRED" in t or "<returnReasonCode>31<" in t:
            return "expired"
        if "LIMITED_NUMBER_OF_SERVICE_REQUESTS" in t or "<returnReasonCode>22<" in t:
            return "limit"
        if "SERVICE_ACCESS_DENIED" in t or "<returnReasonCode>20<" in t:
            return "denied"
        if "NO_OPENAPI_SERVICE" in t or "API not found" in t or status == 404:
            return "not_found"
        if "INVALID_REQUEST_PARAMETER" in t or "<returnReasonCode>10<" in t or "<returnReasonCode>11<" in t:
            return "param"
        rc = re.search(r'"?resultCode"?\s*[:>]\s*"?(\w+)', t)
        if rc:
            c = rc.group(1)
            if c in ("00", "0", "000"):
                return "ok"
            if c in ("03", "NODATA", "NODATA_ERROR"):
                return "nodata"
        if family == "odcloud" and status == 200 and '"data"' in t:
            return "ok"
        if family == "odcloud" and status == 401:
            return "unreg"
    elif family == "dart":
        m = re.search(r'"status"\s*:\s*"(\d+)"', t)
        if m:
            c = m.group(1)
            return {"000": "ok", "013": "nodata", "010": "unreg", "011": "unreg", "012": "denied",
                    "020": "limit", "800": "outage"}.get(c, "unknown")
    elif family == "ecos":
        m = re.search(r'"CODE"\s*:\s*"([A-Z]+-\d+)"', t)
        if m:
            c = m.group(1)
            if c in ("INFO-100", "ERROR-100"):
                return "unreg"
            if c == "INFO-200":
                return "nodata"
            if c.startswith("ERROR-6") or c.startswith("ERROR-3"):
                return "outage"
            return "unknown"
        if status == 200 and "StatisticTableList" in t:
            return "ok"
    elif family == "rone":
        m = re.search(r'"CODE"\s*:\s*"([A-Z]+-\d+)"', t)
        if m:
            c = m.group(1)
            if c == "INFO-000":
                return "ok"
            if c == "INFO-200":
                return "nodata"
            if c in ("ERROR-290", "ERROR-300", "INFO-100"):
                return "unreg"
            return "unknown"
    elif family == "fred":
        if status == 400 and "api_key" in t:
            return "unreg"
        # series → "seriess", series/observations → "observations"(제품 경로, 2026-12-08 VM 이 ⚠️ 로 오판)
        if status == 200 and ('"seriess"' in t or '"observations"' in t):
            return "ok"
    elif family == "edinet":
        if status == 401 or '"statusCode": 401' in t or '"statusCode":401' in t:
            return "unreg"
        if status == 200 and '"metadata"' in t:
            m = re.search(r'"status"\s*:\s*"(\d+)"', t)
            return "ok" if (not m or m.group(1) == "200") else ("unreg" if m.group(1) == "401" else "unknown")
    elif family == "alphav":
        if "Invalid API" in t or "apikey is invalid" in t:
            return "unreg"
        if '"Information"' in t or '"Note"' in t:
            return "limit"
        if '"Global Quote"' in t:
            return "ok"
    elif family in ("finnhub", "naver", "sec"):
        if status in (401, 403):
            return "unreg" if family != "sec" else "denied"
        if status == 200:
            return "ok"
    if status == 429:
        return "limit"
    if status == 404:
        return "not_found"
    if status >= 500:
        return "outage"
    if status in (401, 403):
        return "denied"
    return "unknown"


def probe(spec: dict) -> dict:
    """한 원천을 재서 {kind, status, secs, sample, moved:[(경로, 갈래)], new_url}."""
    out = {"kind": "unknown", "status": 0, "secs": 0.0, "sample": "", "tried": [], "new_url": "",
           "ladder_ok": "", "first_kind": "", "ladder": []}
    if spec["family"] == "broken" or not spec["url"]:
        return out
    key, _kn = _key(spec["keys"]) if spec["keys"] else ("", "")
    # 둘이 한 쌍인 키(네이버 ID·SECRET)는 하나만 없어도 '키 미설정' — 401 을 '미등록' 으로 읽지 않는다.
    if (spec["keys"] and not key) or any(not _key((n,))[0] for n in spec.get("need", ())):
        out["kind"] = "nokey"
        return out
    t0 = time.time()
    try:
        r = _request(spec, spec["url"], key)
        out["status"], text = r.status_code, r.text or ""
        out["kind"] = classify(spec["family"], r.status_code, text)
        if out["kind"] == "unknown":
            from bot.env_keys import redact
            out["sample"] = redact(re.sub(r"\s+", " ", text))[:140]
    except Exception as exc:                                   # noqa: BLE001
        out["kind"] = "outage"
        out["sample"] = type(exc).__name__
    out["secs"] = round(time.time() - t0, 1)
    # 클라이언트 자체 사다리(같은 데이터의 다른 주소)가 있으면 그것부터 — 하나라도 정상이면 정상.
    if out["kind"] not in ("ok", "nodata") and spec.get("alts"):
        for au in spec["alts"]:
            try:
                ra = _request(spec, au, key)
                ka = classify(spec["family"], ra.status_code, ra.text or "")
            except Exception as exc:                           # noqa: BLE001
                ka = f"실패 {type(exc).__name__}"
            out["ladder"].append((_path(au), ka))
            if ka in ("ok", "nodata"):
                out["ladder_ok"] = au
                out["first_kind"], out["kind"] = out["kind"], ka
                return out
    # 주소가 옮겨 갔을 수 있는 갈래 — data.go.kr 버전 후보를 실호출(#151 지어내지 않는다)
    if spec["family"] == "datagokr" and out["kind"] in ("unreg", "not_found"):
        from bot.datagokr_routes import candidates
        for cu in candidates(spec["url"]):
            try:
                r2 = _request(spec, cu, key)
                k2 = classify("datagokr", r2.status_code, r2.text or "")
            except Exception as exc:                           # noqa: BLE001
                k2 = f"실패 {type(exc).__name__}"
            out["tried"].append((_path(cu), k2))
            if k2 in ("ok", "nodata"):
                out["new_url"] = cu
                break
    return out


def verdict(spec: dict, res: dict) -> tuple[str, str]:
    """(표식, 문장) — 혼자 읽혀도 다음 수가 정해지는 한 줄(#356)."""
    kind = res["kind"]
    mark, words = _KIND.get(kind, ("⚠️", kind))
    head = f"{spec['label']} · {_path(spec['url'])}" if spec["url"] else spec["label"]
    if spec["family"] == "broken":
        return "❌", f"{head} — 감사가 클라이언트 주소 상수를 못 읽었다(이름이 바뀌었나 — 감사를 고칠 것)"
    if res.get("ladder_ok"):
        first = _KIND.get(res["first_kind"], ("", res["first_kind"]))[1]
        return "✅", (f"{head} — 첫 주소는 '{first}' · 클라이언트 사다리의 {_path(res['ladder_ok'])} 로 정상"
                     " (클라이언트가 이미 그 순서로 시도한다)")
    if res["new_url"]:
        where = (f"수집은 자동 전환한다({spec['owner']})" if spec["auto"]
                 else f"코드 반영 필요({spec['owner'] or '?'} — 새 주소로 바꿀 것)")
        mark = "(참고)" if spec["auto"] else "❌"
        return mark, (f"{head} — 주소 이전: 옛 주소 '{words}' · 새 주소 {_path(res['new_url'])} 정상 → {where}")
    if spec.get("fallback") and kind in ("unreg", "not_found"):
        # 폴백 사다리의 한 단 — 주소가 없어도 화면은 다른 단이 채운다. 못 고칠 ❌ 가 매일 쌓이면 진짜 ❌ 를 가린다(#260).
        return "(참고)", f"{head} — {words} (HTTP {res['status']}) · 원천 오퍼레이션 없음 → 고칠 것 없음({spec['fallback']})"
    if kind in ("unreg", "not_found") and res["tried"]:
        tried = " · ".join(f"{p.split('/')[-1]} {k}" for p, k in res["tried"])
        if res.get("ladder"):
            tried = ("클라이언트 사다리 " + " · ".join(f"{p.split('/')[-1]} {k}" for p, k in res["ladder"])
                     + " / 버전 후보 " + tried)
        vers = [k for p, k in res["tried"]]
        lim = [p.split("/")[-1] for p, k in res["tried"] if k == "limit"]
        if lim:
            # 한도 초과는 '그 주소가 있다' 는 답이다(없는 오퍼레이션은 404) — '새 주소 확인' 을 시키면 이미 아는
            # 주소를 찾으러 간다(2026-12-09 getStockPriceInfo_V2 limit). 한도는 하루면 풀린다 → ⚠️(#260).
            return "⚠️", (f"{head} — 옛 주소 {words} (HTTP {res['status']}) · 버전 주소 {', '.join(dict.fromkeys(lim))} 는 "
                         f"답했으나 호출 한도 초과[{tried}] → 주소는 있다 · 내일 다시 잰다"
                         + (f"(수집은 자동 전환한다 — {spec['owner']})" if spec["auto"] else
                            f"(코드는 아직 옛 주소 — {spec['owner'] or '?'} 를 새 주소로 바꿀 것)"))
        if vers and all(k == "not_found" for k in vers):
            # 버전 주소가 '없다' 면 그 서비스는 버전이 아니라 **이름**이 바뀌었거나 다른 데이터셋이다 — '승인 확인'
            # 만 적으면 사용자는 이미 승인된 걸 또 확인하러 간다(2026-12-08: 사용자 "이미 신청·승인됐다").
            act = ("버전 주소가 없다 — 서비스가 다른 이름으로 개편됐거나 별도 데이터셋이다: data.go.kr 에서 이 데이터셋 "
                   "상세의 'End Point'(서비스 URL)를 확인해 코드 주소를 바꾸거나, 그 데이터셋을 이 키로 활용신청")
        else:
            act = ("data.go.kr 마이페이지 > 개발계정에서 이 서비스의 승인·활용기간 확인"
                   if kind == "unreg" else "원천 공식 문서에서 새 주소 확인")
        return "❌", f"{head} — {words} (HTTP {res['status']}) · 버전 주소 후보도 실패[{tried}] → {act}"
    if kind == "unreg":
        return "❌", f"{head} — {words} (HTTP {res['status']}) → 원천 사이트에서 키 등록·승인 상태 확인"
    if kind == "expired":
        return "❌", f"{head} — {words} → 원천 사이트에서 활용기간 연장"
    if kind in ("denied", "not_found"):
        return "❌", f"{head} — {words} (HTTP {res['status']})"
    if kind == "nokey":
        names = "/".join(spec["keys"] + spec.get("need", ()))
        return mark, f"{head} — {words} ({names})"
    tail = f" (HTTP {res['status']} · {res['secs']}s)" if res["status"] else ""
    sample = f" · 응답 머리 {res['sample']!r}" if res["sample"] else ""
    return mark, f"{head} — {words}{tail}{sample}"


def main() -> int:
    print(f"=== endpoint_audit v{_VER} · {_now():%Y-%m-%d %H:%M:%S} KST · python "
          f"{sys.version.split()[0]} · {sys.executable} ===")
    specs = _specs()
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(probe, specs))
    counts: dict[str, int] = {}
    group = None
    for spec, res in zip(specs, results):
        if spec["group"] != group:
            group = spec["group"]
            print(f"\n── {group}")
        mark, line = verdict(spec, res)
        counts[mark] = counts.get(mark, 0) + 1
        print(f"  {mark} {line}")
    # ⚠️ 요약은 판정 글자를 쓰지 않는다 — sweep 이 같은 결함을 두 번 센다(#250·#268).
    print(f"\n요약: 원천 {len(specs)}곳 · 정상 {counts.get('✅', 0)} · 고칠 것 {counts.get('❌', 0)} · "
          f"사람 확인 {counts.get('⚠️', 0)} · 참고 {counts.get('(참고)', 0)}")
    print("못 보는 축: KIS(kis_flow_audit 가 잰다) · KRX 로그인 · Gemini · 텔레그램 · 응답 필드 이름 변화")
    return 0


if __name__ == "__main__":
    # .env 는 `env_key` 가 키마다 읽는다(#23) — 통째로 주입하지 않는다.
    raise SystemExit(main())
