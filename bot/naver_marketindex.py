"""네이버 시장지표(marketindex) 시세 — 원자재(energy/metals/agricultural).

yfinance fast_info(quote API, 데이터센터 IP rate-limit) 대체 (사용자 2026-06-14
'다 네이버로'). VM probe 2026-06-14 구조 확정: GET
stock.naver.com/api/securityService/marketindex/{energy|metals|agricultural}
→ [{symbolCode, name, closePrice(콤마), fluctuations(절대변동), fluctuationsRatio,
fluctuationsType:{code:'2'상승|'5'하락}}]. 두바이유(DCB)·니켈(NI) 등 yfinance
무티커 항목 포함. 무료·무키·30초 캐시·graceful.
"""
from __future__ import annotations

import logging
import time

log = logging.getLogger("bot.naver_marketindex")

_BASE = "https://stock.naver.com/api/securityService/marketindex"
_INDEX_URL = "https://stock.naver.com/api/polling/worldstock/index"
# transport = 운임지수(CCFI/SCFI/BADI 등, 사용자 2026-06-14). energy/metals/agri 와
# 동일 구조라 fetch_commodities 로 함께 수집(nv:CCFI·nv:BADI 등으로 CARD 참조).
_CATEGORIES = ("energy", "metals", "agricultural", "transport")
_CACHE = "naver_marketindex.json"
_TTL = 30       # 30초 (네이버 라이브값 — 지수·환율·원자재·코인·KR 개별종목,
#                 사용자 2026-06-15 '네이버는 다 실시간'). 12개월 차트 history 는
#                 별도 1h(_cached ttl=3600) — 실시간 불요.
_HDRS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json", "Referer": "https://stock.naver.com/",
}


def _num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except Exception:
        return None


def _parse_item(it: dict) -> dict | None:
    """marketindex item → {name, close, prev, change, pct}. 순수."""
    close = _num(it.get("closePrice"))
    if close is None:
        return None
    chg = _num(it.get("fluctuations"))
    pct = _num(it.get("fluctuationsRatio"))
    typ = (it.get("fluctuationsType") or {}).get("code")
    sign = -1.0 if typ == "5" else 1.0    # 5=하락, 2=상승
    prev = (close - sign * abs(chg)) if chg is not None else close
    return {"name": str(it.get("name") or ""), "close": close,
            "prev": prev, "change": (sign * abs(chg)) if chg is not None else 0.0,
            "pct": (sign * abs(pct)) if pct is not None else 0.0,
            "reutersCode": str(it.get("reutersCode") or ""),     # 차트 history 코드(금 GCcv1·니켈 CMNI0)
            "category": str(it.get("categoryType") or "")}       # energy|metals|agricultural


def fetch_commodities() -> dict:
    """{symbolCode: {name, close, prev, change, pct}} — energy+metals+agri 합산.
    30초 디스크 캐시. NAVER_PAUSE·실패 시 직전 캐시(블랭크 방지) 또는 {}."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    for cat in _CATEGORIES:
        try:
            r = requests.get(f"{_BASE}/{cat}", headers=_HDRS, timeout=12)
            rows = r.json() if r.status_code == 200 else []
        except Exception as exc:
            log.warning("naver marketindex %s fetch error: %s", cat, exc)
            continue
        for it in rows if isinstance(rows, list) else []:
            sc = str(it.get("symbolCode") or "").strip()
            rec = _parse_item(it) if sc else None
            if sc and rec:
                out.setdefault(sc, rec)    # 중복 symbolCode 첫 값
    if out:
        from bot.cme_quotes import patch    # 네이버가 갱신을 멈춘 CME 상품(금·WTI·구리…)
        patch(out)
        _cache_write(_CACHE, out)
    else:                                  # 전 카테고리 실패 → 스테일 캐시
        return _cached(_CACHE, ttl=86400) or {}
    return out


def _parse_history_closes(rows: list) -> list[float]:
    """네이버 marketindex prices 응답(최신순) → close 시계열(오래된→최신). 순수(단위테스트)."""
    out: list[float] = []
    for it in rows if isinstance(rows, list) else []:
        v = _num((it or {}).get("closePrice"))
        if v is not None:
            out.append(v)
    out.reverse()                          # 최신순 응답 → chronological(차트용)
    return out


_COMHIST_BASE = "https://api.stock.naver.com/marketindex"


def fetch_naver_commodity_history(category: str, reuters_code: str,
                                  count: int = 30) -> list[float]:
    """{category}/{reutersCode}/prices → 최근 close 시계열(오래된→최신). category ∈
    energy|metals|agricultural. reutersCode = 리스트 item 의 reutersCode (금 GCcv1·
    니켈 CMNI0, symbolCode 아님). yfinance 무티커(LME 금속·철광석)·throttle 무관.
    ⚠️ 네이버 pageSize 캡 — ps260 은 빈 응답·ps30 은 정상(VM 진단 2026-06-14) →
    **pageSize=30 고정 + count 만큼 페이지네이션**. 1h 디스크 캐시·naver_paused·graceful []."""
    if not (category and reuters_code):
        return []
    from bot.finviz_client import _cache_write, _cached, naver_paused
    ck = f"naver_comhist_{category}_{reuters_code}_{count}.json"
    c = _cached(ck, ttl=3600)
    if isinstance(c, list) and c:
        return c
    if naver_paused():
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    if _hist_cooling(f"com:{reuters_code}"):
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    import requests
    _PS = 30                               # 네이버 캡 — 30씩 페이지(ps260 빈 응답)
    rows: list = []
    why = ""
    for _pg in range(1, (count + _PS - 1) // _PS + 1):
        try:
            r = requests.get(f"{_COMHIST_BASE}/{category}/{reuters_code}/prices",
                             headers=_HDRS, params={"page": _pg, "pageSize": _PS},
                             timeout=10)
            if r.status_code != 200:
                why = f"HTTP {r.status_code}"
            batch = r.json() if r.status_code == 200 else []
        except Exception as exc:
            log.warning("naver comhist %s/%s p%s: %s", category, reuters_code, _pg, exc)
            why = f"요청 실패 {type(exc).__name__}"
            break
        if not (isinstance(batch, list) and batch):
            why = why or "빈 응답"
            break
        rows.extend(batch)
        if len(batch) < _PS:               # 마지막 페이지
            break
    series = _parse_history_closes(rows[:count] if count else rows)
    return _hist_settle(f"com:{reuters_code}", ck, series, why)


# 이력(차트) 조회가 왜 비었나 — `kind:code` → 사람 문장. 성공하면 지운다.
# 2026-12-21 매크로 카드 13장(지수 4·선물 원자재 9)이 '1개월' 비교·차트 없이 값만
# 떴는데, 이력 조회의 실패는 예외일 때만 로그가 남고 HTTP 4xx·빈 응답은 아무 흔적
# 없이 [] 였다 — 화면도 결산도 "왜" 를 못 말했다(#43·#82).
_HIST_WHY: dict[str, str] = {}

# 실패한 이력은 한동안 다시 묻지 않는다(사용자 2026-12-24 "재시도 줄이고"). 매크로 갱신은
# 최소 30초 간격인데 실패는 캐시에 안 굽혀, 거절된 13종(지수 404·선물 401)을 갱신마다 다시
# 두드렸다(#303·#346). 거절(4xx)·빈 응답은 다시 물어도 같은 답이라 1시간, 타임아웃·5xx 는
# 곧 풀릴 수 있어 10분. 프로세스 메모리라 재시작하면 곧바로 다시 묻고, 별도 프로세스인
# `--hist` 는 늘 지금 답을 잰다.
_HIST_RETRY_REFUSED = 3600.0
_HIST_RETRY_TRANSIENT = 600.0
_HIST_FAIL: dict[str, tuple[float, float]] = {}      # tag → (실패 시각, 냉각 초)


def _hist_cooling(tag: str, asked_after=None) -> bool:
    """이 이력이 방금 실패해 아직 다시 물을 때가 아닌가. `asked_after` = 새 주소 탐색이
    끝난 시각 — 실패 뒤에 탐색이 끝났으면 냉각을 기다리지 않고 바로 다시 묻는다."""
    at, hold = _HIST_FAIL.get(tag, (0.0, 0.0))
    if asked_after and float(asked_after) > at:
        return False
    return 0 <= time.time() - at < hold


def _hist_settle(tag: str, ck: str, series: list, why: str) -> list:
    """방금 받은 이력을 굽거나(성공) 사유를 남기고 24시간 사본으로 물러선다."""
    from bot.finviz_client import _cache_write, _cached
    if series:
        _HIST_WHY.pop(tag, None)
        _HIST_FAIL.pop(tag, None)
        _cache_write(ck, series)
        return series
    transient = "요청 실패" in why or "HTTP 5" in why   # 새 주소 쪽 사유는 뒤에 붙는다
    _HIST_FAIL[tag] = (time.time(), _HIST_RETRY_TRANSIENT if transient
                       else _HIST_RETRY_REFUSED)
    s = _cached(ck, ttl=86400)
    _HIST_WHY[tag] = (why or "빈 응답") + (" · 24시간 안 사본으로 대체" if s else "")
    if not s:
        log.warning("naver history %s: %s", tag, why or "빈 응답")
    return s if isinstance(s, list) else []


def hist_why(tag: str) -> str:
    """마지막 이력 조회 실패 사유(`com:GCcv1`·`idx:.INX`), 없으면 ""."""
    return _HIST_WHY.get(tag, "")


def commodity_hist_why(symbol_code: str) -> str:
    """원자재 symbolCode(GC·CL…) 기준 이력 실패 사유 — 목록에 코드가 없으면 그것을,
    있으면 그 reutersCode 의 마지막 조회 사유를 돌려준다."""
    w = _HIST_WHY.get(f"sym:{symbol_code}")
    if w:
        return w
    rec = (fetch_commodities() or {}).get(symbol_code) or {}
    rc = rec.get("reutersCode") or ""
    return _HIST_WHY.get(f"com:{rc}", "") if rc else ""


def fetch_commodity_spark(symbol_code: str, count: int = 30) -> list[float]:
    """네이버 원자재 symbolCode(NI·GC·CL 등) → close 시계열(차트용). 리스트에서
    reutersCode·category 를 조회한 뒤 history fetch (symbolCode≠reutersCode 라 매핑
    필요). 전 원자재 universal — 코드 하드코딩 0. graceful []."""
    rec = (fetch_commodities() or {}).get(symbol_code) or {}
    if not (rec.get("category") and rec.get("reutersCode")):
        _HIST_WHY[f"sym:{symbol_code}"] = "원자재 목록에 이력 코드(reutersCode)가 없음"
        return []
    _HIST_WHY.pop(f"sym:{symbol_code}", None)
    return fetch_naver_commodity_history(rec.get("category", ""),
                                         rec.get("reutersCode", ""), count)


_IDXHIST_BASE = "https://stock.naver.com/api/securityService/index"


def fetch_naver_index_history(reuters_code: str, count: int = 30) -> list[float]:
    """securityService/index/{reutersCode}/price → 지수 일별 close 시계열(오래된→최신).
    reutersCode = .INX(S&P)·.IXIC(나스닥)·.VIX 등 (사용자 VM Network 탭 확인 2026-06-14).
    원자재와 동일 securityService 패밀리 → closePrice schema·pageSize 캡(ps30) 동일.
    응답 bare list 또는 {datas:[]} 양형 수용. 1h 캐시·naver_paused·graceful []."""
    if not reuters_code:
        return []
    from bot.finviz_client import _cache_write, _cached, naver_paused
    ck = f"naver_idxhist_{reuters_code}_{count}.json"
    c = _cached(ck, ttl=3600)
    if isinstance(c, list) and c:
        return c
    if naver_paused():
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    if _hist_cooling(f"idx:{reuters_code}", asked_after=_idx_route_memo().get("at")):
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    # 1순위 = 탐색이 실호출로 검증해 메모한 새 주소(옛 주소는 2026-12 부터 404).
    ser_new, why_new = _fetch_idx_via_memo(reuters_code, count)
    if len(ser_new) >= 2:
        return _hist_settle(f"idx:{reuters_code}", ck, ser_new, "")
    import requests
    _PS = 30                               # 네이버 캡 — 30씩 페이지(원자재와 동일)
    rows: list = []
    why = ""
    for _pg in range(1, (count + _PS - 1) // _PS + 1):
        try:
            r = requests.get(f"{_IDXHIST_BASE}/{reuters_code}/price",
                             headers=_HDRS, params={"page": _pg, "pageSize": _PS},
                             timeout=10)
            if r.status_code != 200:
                why = f"HTTP {r.status_code}"
            raw = r.json() if r.status_code == 200 else []
        except Exception as exc:
            log.warning("naver idxhist %s p%s: %s", reuters_code, _pg, exc)
            why = f"요청 실패 {type(exc).__name__}"
            break
        batch = raw.get("datas") if isinstance(raw, dict) else raw
        if not (isinstance(batch, list) and batch):
            why = why or "빈 응답"
            break
        rows.extend(batch)
        if len(batch) < _PS:
            break
    series = _parse_history_closes(rows[:count] if count else rows)
    if not series and why == "HTTP 404":
        _maybe_discover_index_route()          # 주소가 옮겨졌다 — 원천에게 묻는다(배경)
        m = _idx_route_memo()
        if why_new:
            why = f"{why} · 새 주소도 실패({why_new})"
        elif m and not m.get("tmpl"):
            why = f"{why} · 새 주소 자동 탐색에서도 못 찾음(6시간 뒤 다시)"
        else:
            why = f"{why} · 새 주소 탐색 중"
    return _hist_settle(f"idx:{reuters_code}", ck, series, why)


# ── 지수 이력 새 주소 탐색(2026-12-21 사용자 "새 주소 탐색 추가") ─────────────────
# VM `--hist` 실측: `securityService/index/{rc}/price` 가 4종 모두 **HTTP 404** — 주소가
# 옮겨졌다(11월 업종 #460 과 같은 모양). 주소를 지어내지 않는다(#151·#345): 지수 화면의
# Next.js 청크에서 API 경로 리터럴을 읽고(`naver_spa_discover`), **실호출해 종가가 10점 이상
# 오는 것만** 메모한다. 메모가 있으면 그 주소를 1순위로 쓰고, 옛 주소는 그 뒤에 둔다.
_IDX_ROUTE_MEMO = "naver_idxhist_route.json"
_IDX_ROUTE_RETRY_SEC = 6 * 3600          # 못 찾았으면 6시간 뒤 다시 탐색(#178 식으면 다시)
_IDX_PAGE_URLS = ("https://stock.naver.com/worldstock/index/{rc}/price",
                  "https://m.stock.naver.com/worldstock/index/{rc}/total")
_IDX_HOSTS = ("https://stock.naver.com", "https://m.stock.naver.com",
              "https://api.stock.naver.com")
_IDX_TRIES = 16
_IDX_MIN_POINTS = 10
_CLOSE_KEYS = ("closePrice", "closePriceRaw", "close", "lastPrice", "tradePrice", "clpr")
_DATE_KEYS = ("localTradedAt", "localDate", "tradeDate", "bizdate", "date", "dt", "localDateTime")
_IDX_DISCOVERING = False


def closes_from_any(raw) -> list[float]:
    """응답(모양 미상) → 종가 시계열(오래된→최신). 순수.

    dict 면 흔한 목록 키(datas·items·result·data·prices·priceInfos)를, 그래도 없으면 값 중
    **첫 dict 목록**을 본다. 행마다 종가 키 후보 중 첫 숫자를 읽고, 날짜 키가 있으면 그것으로
    정렬한다(없으면 원천 관례대로 최신순이라 보고 뒤집는다 — 옛 경로와 같은 가정)."""
    rows = raw
    if isinstance(raw, dict):
        rows = None
        for k in ("datas", "items", "result", "data", "prices", "priceInfos", "list"):
            v = raw.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                rows = v
                break
            if isinstance(v, dict):
                inner = closes_from_any(v)
                if inner:
                    return inner
        if rows is None:
            rows = next((v for v in raw.values()
                         if isinstance(v, list) and v and isinstance(v[0], dict)), [])
    if not isinstance(rows, list):
        return []
    pts: list = []
    for it in rows:
        if not isinstance(it, dict):
            continue
        v = next((_num(it[k]) for k in _CLOSE_KEYS if k in it and _num(it[k]) is not None), None)
        if v is None:
            continue
        d = next((str(it[k]) for k in _DATE_KEYS if it.get(k)), "")
        pts.append((d, v))
    if not pts:
        return []
    if all(d for d, _ in pts):
        return [v for _, v in sorted(pts, key=lambda x: x[0])]
    return [v for _, v in reversed(pts)]


def idx_hist_candidates(paths: list, rc: str) -> list[str]:
    """청크에서 찾은 경로 → 시도할 주소 템플릿(`{rc}` 자리 포함, 순수).

    지수를 말하는 경로만(`index`·`worldstock`). `${…}` 구멍은 첫 구멍을 `{rc}` 로, 나머지는
    지운다. `/` 로 끝나는 접두 리터럴은 흔한 꼬리(`{rc}/price`·`{rc}/prices`·`{rc}`)를 붙여
    본다 — 무엇이든 **실호출로 검증**하므로 넓혀도 틀린 주소가 메모되지는 않는다(#25).
    가격·차트·이력을 말하는 경로를 앞에 둔다."""
    import re as _re
    out: list = []
    for p in paths or []:
        low = str(p).lower()
        if "index" not in low and "worldstock" not in low:
            continue
        if "${" in p:
            c = _re.sub(r"\$\{[^}]*\}", "{rc}", p, count=1)
            out.append(_re.sub(r"\$\{[^}]*\}", "", c))
        elif p.endswith("/"):
            out += [p + "{rc}/price", p + "{rc}/prices", p + "{rc}"]
        elif rc.lower() in low:
            out.append(p.replace(rc, "{rc}"))
    words = ("price", "chart", "histor", "daily", "day")
    seen: set = set()
    uniq = [c for c in out if not (c in seen or seen.add(c))]
    uniq.sort(key=lambda c: 0 if any(w in c.lower() for w in words) else 1)
    dead = f"{_IDXHIST_BASE}/{{rc}}/price"
    return [c for c in uniq if not c.endswith("securityService/index/{rc}/price")
            and c != dead]


def _idx_route_memo() -> dict:
    from bot.finviz_client import _cached
    m = _cached(_IDX_ROUTE_MEMO, ttl=10 * 365 * 86400)
    return m if isinstance(m, dict) else {}


def _get_json(url: str, params: dict | None) -> tuple:
    """(json|None, 사유) — 사유는 'HTTP 404' 같은 사람 문장."""
    import requests
    try:
        r = requests.get(url, headers=_HDRS, params=params or None, timeout=10)
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}"
        return r.json(), ""
    except Exception as exc:                                   # noqa: BLE001
        return None, f"요청 실패 {type(exc).__name__}"


def discover_index_route(rc: str = ".INX") -> dict:
    """지수 화면 청크에서 이력 주소를 찾아 **실호출로 검증**한 것만 메모한다.

    돌려주는 것 = 메모(dict). 못 찾아도 메모를 쓴다(시도 목록·사유 — 사람이 보고 판정한다,
    #82). 읽기만 하는 진단과 달리 이 함수는 메모를 **쓴다**(운영 경로가 쓰는 그 메모)."""
    import time as _t
    from bot import naver_spa_discover as _disc
    from bot.finviz_client import _cache_write

    def _fetch(u: str) -> tuple:
        import requests
        try:
            r = requests.get(u, headers=_HDRS | {"Accept": "*/*"}, timeout=8)
            if r.status_code != 200:
                return None, f"HTTP {r.status_code}"
            return r.text, ""
        except Exception as exc:                               # noqa: BLE001
            return None, f"요청 실패 {type(exc).__name__}"

    paths: list = []
    whys: list = []
    for page in _IDX_PAGE_URLS:
        found, why = _disc.discover(page.format(rc=rc), must_contain="", fetch=_fetch,
                                    prefer="page", chunk_cap=24, byte_cap=6_000_000)
        paths += [p for p in found if p not in paths]
        if why:
            whys.append(f"{page.split('/')[2]}: {why}")
    cands = idx_hist_candidates(paths, rc)
    tried: list = []
    hit = None
    for tmpl in cands:
        if len(tried) >= _IDX_TRIES:
            break
        for host in (_IDX_HOSTS if not tmpl.startswith("http") else ("",)):
            url = (host + "/" + tmpl.lstrip("/")) if host else tmpl
            u = url.format(rc=rc) if "{rc}" in url else url
            for params in ({"page": 1, "pageSize": 30}, {}):
                raw, why = _get_json(u, params)
                n = len(closes_from_any(raw)) if raw is not None else 0
                tried.append(f"{u} {params or ''} — {('✅ %d점' % n) if n >= _IDX_MIN_POINTS else (why or f'{n}점')}")
                if n >= _IDX_MIN_POINTS:
                    hit = {"tmpl": url, "params": params}
                    break
                if why == "HTTP 404":
                    break
            if hit or len(tried) >= _IDX_TRIES:
                break
        if hit:
            break
    memo = {"tmpl": (hit or {}).get("tmpl", ""), "params": (hit or {}).get("params"),
            "at": _t.time(), "found": paths[:40], "tried": tried[:_IDX_TRIES * 2],
            "why": " · ".join(whys) or ("" if hit else
                                        f"후보 {len(cands)}개 중 종가 {_IDX_MIN_POINTS}점 이상 "
                                        "주는 주소가 없음")}
    _cache_write(_IDX_ROUTE_MEMO, memo)
    log.warning("naver idxhist 탐색 — 검증됨=%s · 경로 %d · 후보 %d · %s",
                memo["tmpl"] or "없음", len(paths), len(cands), memo["why"])
    return memo


def _maybe_discover_index_route() -> None:
    """옛 주소가 404 일 때 배경에서 한 번 — 6시간 냉각·단일 실행·일시정지 중엔 안 함."""
    global _IDX_DISCOVERING
    import threading
    import time as _t
    from bot.finviz_client import naver_paused
    if _IDX_DISCOVERING or naver_paused():
        return
    # 냉각은 메모 결과와 무관하게 건다 — 찾아 둔 주소가 나중에 죽으면(메모엔 tmpl 이 있다)
    # 조회마다(30초) 탐색이 다시 떠 네이버를 두드리게 된다(리뷰 지적).
    m = _idx_route_memo()
    if m and _t.time() - float(m.get("at") or 0) < _IDX_ROUTE_RETRY_SEC:
        return
    _IDX_DISCOVERING = True

    def _run():
        global _IDX_DISCOVERING
        try:
            discover_index_route()
        except Exception as exc:                               # noqa: BLE001
            log.warning("naver idxhist 탐색 실패: %s", exc)
        finally:
            _IDX_DISCOVERING = False
    try:
        threading.Thread(target=_run, daemon=True, name="idxhist-discover").start()
    except Exception:                                          # noqa: BLE001
        _IDX_DISCOVERING = False


def _fetch_idx_via_memo(rc: str, count: int) -> tuple:
    """메모된 새 주소로 이력 — (시계열, 사유). 메모가 없으면 ([], "")."""
    m = _idx_route_memo()
    tmpl = m.get("tmpl") or ""
    if not tmpl:
        return [], ""
    raw, why = _get_json(tmpl.format(rc=rc), m.get("params"))
    ser = closes_from_any(raw) if raw is not None else []
    return ser[-count:] if count else ser, (why or ("" if ser else "빈 응답"))


_CRYPTO_HIST_URL = "https://m.stock.naver.com/front-api/chart/cryptoChartData"


def fetch_naver_crypto_history(nf_ticker: str, count: int = 30,
                               market: str = "KRW") -> list[float]:
    """front-api/chart/cryptoChartData → 코인 일봉 close 시계열(오래된→최신). nfTicker=
    BTC/ETH/SOL (fetch_naver_coins 동일). UPBIT KRW(카드 값과 통화 일치). 응답
    {result:[{closePrice(숫자), tradeBaseAt}]} **오래된순**(VM 확인 2026-06-14) →
    역순 안 함, 최근 count 점. 1h 캐시·naver_paused·graceful []."""
    if not nf_ticker:
        return []
    from bot.finviz_client import _cache_write, _cached, naver_paused
    ck = f"naver_cryptohist_{market}_{nf_ticker}_{count}.json"
    c = _cached(ck, ttl=3600)
    if isinstance(c, list) and c:
        return c
    if naver_paused():
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    import requests
    from datetime import datetime, timedelta
    kst = datetime.utcnow() + timedelta(hours=9)          # KST(UPBIT) 기준
    frm = kst - timedelta(days=max(count * 2, 45))
    to = kst + timedelta(days=1)
    params = {"exchangeType": "UPBIT", "nfTicker": nf_ticker, "marketType": market,
              "type": "days", "interval": 1,
              "from": frm.strftime("%Y-%m-%dT00:00:00"),
              "to": to.strftime("%Y-%m-%dT23:59:59")}
    try:
        r = requests.get(_CRYPTO_HIST_URL, headers=_HDRS, params=params, timeout=10)
        raw = r.json() if r.status_code == 200 else {}
    except Exception as exc:
        log.warning("naver cryptohist %s: %s", nf_ticker, exc)
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    rows = raw.get("result") if isinstance(raw, dict) else raw
    series: list[float] = []
    for it in rows if isinstance(rows, list) else []:
        v = _num((it or {}).get("closePrice"))            # 오래된→최신 순 그대로
        if v is not None:
            series.append(v)
    series = series[-count:] if count else series
    if series:
        _cache_write(ck, series)
        return series
    s = _cached(ck, ttl=86400)
    return s if isinstance(s, list) else []


_FXHIST_BASE = "https://api.stock.naver.com/marketindex/exchange"


def fetch_naver_fx_history(reuters_code: str, count: int = 30) -> list[float]:
    """marketindex/exchange/{reutersCode}/prices → 환율 일별 close 시계열(오래된→최신).
    reutersCode = FX_USDKRW 등 (사용자 VM 확인 2026-06-14). 원자재와 동일 schema
    (closePrice 콤마문자열·최신순) → _parse_history_closes 재사용·pageSize 30 캡
    페이지네이션. 응답 bare list/{datas:[]} 수용. 1h 캐시·naver_paused·graceful []."""
    if not reuters_code:
        return []
    from bot.finviz_client import _cache_write, _cached, naver_paused
    ck = f"naver_fxhist_{reuters_code}_{count}.json"
    c = _cached(ck, ttl=3600)
    if isinstance(c, list) and c:
        return c
    if naver_paused():
        s = _cached(ck, ttl=86400)
        return s if isinstance(s, list) else []
    import requests
    _PS = 30
    rows: list = []
    for _pg in range(1, (count + _PS - 1) // _PS + 1):
        try:
            r = requests.get(f"{_FXHIST_BASE}/{reuters_code}/prices",
                             headers=_HDRS, params={"page": _pg, "pageSize": _PS},
                             timeout=10)
            raw = r.json() if r.status_code == 200 else []
        except Exception as exc:
            log.warning("naver fxhist %s p%s: %s", reuters_code, _pg, exc)
            break
        batch = raw.get("datas") if isinstance(raw, dict) else raw
        if not (isinstance(batch, list) and batch):
            break
        rows.extend(batch)
        if len(batch) < _PS:
            break
    series = _parse_history_closes(rows[:count] if count else rows)
    if series:
        _cache_write(ck, series)
        return series
    s = _cached(ck, ttl=86400)
    return s if isinstance(s, list) else []


_IDX_CACHE = "naver_worldindex.json"


def _codeset_plan(fresh: dict, codes: tuple) -> bool:
    """신선 캐시가 요청 코드를 **모두** 커버하면 True(재fetch 불요). 부분만 있으면
    False → 호출부가 union refetch. 공유 코드셋 캐시(아래 fetch_world_indices)용."""
    if not codes:
        return bool(fresh)
    return bool(fresh) and all(x in fresh for x in codes)


def _codeset_finalize(known: dict, fetched: dict, codes: tuple) -> tuple:
    """(write, ret) — known=기존(임의 age) 캐시, fetched=이번 fetch 결과. 병합으로
    **캐시 축소 방지**(부분집합 호출이 전체 카드를 블랭크로 만들던 회귀 차단) +
    요청 코드 부분집합 반환."""
    import time as _t
    known = known if isinstance(known, dict) else {}
    fetched = fetched if isinstance(fetched, dict) else {}
    # ⚠️ 캐리오버는 **파일 mtime 을 거짓말로 만든다** — 병합본을 다시 쓰면
    # 원천이 빠뜨린 코드까지 '방금 받은 것'이 된다(독립 리뷰 실측). 값의
    # 나이는 값이 알아야 하므로 이번에 **실제로 받은 것에만** 도장을 찍고
    # 캐리오버는 옛 도장을 그대로 들고 간다(#64 상태는 아는 쪽이 말하게).
    _now = _t.time()
    fetched = {c: ({**r, "_at": _now} if isinstance(r, dict) else r)
               for c, r in fetched.items()}
    merged = {**known, **fetched}
    ret = {c: merged[c] for c in codes if c in merged} if codes else merged
    return merged, ret


def fetch_world_indices(codes: tuple) -> dict:
    """{reutersCode: {close, prev, change, pct}} — polling/worldstock/index
    (사용자 2026-06-14 '다 네이버로', VM probe 구조 확정: datas[].reutersCode·
    indexName·closePrice·compareToPreviousClosePrice·compareToPreviousPrice.code
    2상승/5하락). 니케이(.N225)·대만(.TWII)·VIX(.VIX)·필반(.SOX) 등. 30초 캐시·
    naver_paused·graceful.

    ⚠️ 공유 캐시(naver_worldindex.json) **코드셋 병합** 정책 — 여러 호출부가 같은
    파일을 쓴다(market_overview 24종 카드 / macro_snapshot 3종 값). 부분집합 fetch
    가 캐시를 통째로 덮어쓰면 다른 호출부가 자기 코드를 못 찾아 블랭크가 되는 회귀
    (2026-06-14: macro 가 .INX/.IXIC/.VIX 3종만 써 세계지수 카드 전부 — 표시). 방지:
    캐시가 요청 코드를 모두 커버하면 그 부분집합 반환, 아니면 **요청 ∪ 기존코드**를
    한 번에 refetch 후 병합(축소 0)."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    codes = tuple(c for c in codes if c)
    fresh = _cached(_IDX_CACHE, ttl=_TTL)
    fresh = fresh if isinstance(fresh, dict) else {}
    if _codeset_plan(fresh, codes):
        return {c: fresh[c] for c in codes} if codes else fresh
    known = _cached(_IDX_CACHE, ttl=86400) or {}
    known = known if isinstance(known, dict) else {}
    if naver_paused():
        return {c: known[c] for c in codes if c in known} if codes else known
    want = tuple(dict.fromkeys([*codes, *known.keys()])) or codes
    import requests
    out: dict = {}
    try:
        r = requests.get(_INDEX_URL, headers=_HDRS, timeout=12,
                         params={"reutersCodes": ",".join(want)})
        datas = (r.json() or {}).get("datas") or [] if r.status_code == 200 else []
    except Exception as exc:
        log.warning("naver worldindex fetch error: %s", exc)
        return {c: known[c] for c in codes if c in known} if codes else known
    for it in datas if isinstance(datas, list) else []:
        rc = str(it.get("reutersCode") or "").strip()
        close = _num(it.get("closePrice"))
        if not rc or close is None:
            continue
        chg = _num(it.get("compareToPreviousClosePrice"))
        code = (it.get("compareToPreviousPrice") or {}).get("code")
        sign = -1.0 if code == "5" else 1.0
        prev = (close - sign * abs(chg)) if chg is not None else close
        pct = (sign * abs(chg) / prev * 100.0) if (chg is not None and prev) else 0.0
        out[rc] = {"close": close, "prev": prev,
                   "change": (sign * abs(chg)) if chg is not None else 0.0,
                   "pct": pct}
    if out:
        merged, ret = _codeset_finalize(known, out, codes)
        _cache_write(_IDX_CACHE, merged)
        return ret
    return {c: known[c] for c in codes if c in known} if codes else known


_DOM_URL = "https://stock.naver.com/api/polling/domestic/index"
_DOM_CACHE = "naver_domesticindex.json"


def fetch_domestic_indices(codes: tuple) -> dict:
    """{itemCode: {close, prev, change, pct}} — polling/domestic/index
    (코스피/코스닥 등 국내지수, 사용자 2026-06-14 '다 네이버로'. VM probe 구조 확정:
    itemCode·closePriceRaw·compareToPreviousClosePriceRaw·compareToPreviousPrice.code
    (2상승/5하락)·fluctuationsRatioRaw). *Raw 필드 = 콤마 없는 숫자. 30초 캐시·
    naver_paused·graceful. 응답이 bare list 또는 {datas:[...]} 양형 모두 수용."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_DOM_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_DOM_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    try:
        r = requests.get(_DOM_URL, headers=_HDRS, timeout=12,
                         params={"itemCodes": ",".join(codes)})
        raw = r.json() if r.status_code == 200 else []
    except Exception as exc:
        log.warning("naver domesticindex fetch error: %s", exc)
        return _cached(_DOM_CACHE, ttl=86400) or {}
    rows = raw.get("datas") if isinstance(raw, dict) else raw
    for it in rows if isinstance(rows, list) else []:
        ic = str(it.get("itemCode") or "").strip()
        close = _num(it.get("closePriceRaw") or it.get("closePrice"))
        if not ic or close is None:
            continue
        chg = _num(it.get("compareToPreviousClosePriceRaw")
                   or it.get("compareToPreviousClosePrice"))
        code = (it.get("compareToPreviousPrice") or {}).get("code")
        pctv = _num(it.get("fluctuationsRatioRaw") or it.get("fluctuationsRatio"))
        sign = -1.0 if code == "5" else 1.0      # 5=하락, 2=상승
        prev = (close - sign * abs(chg)) if chg is not None else close
        out[ic] = {"close": close, "prev": prev,
                   "change": (sign * abs(chg)) if chg is not None else 0.0,
                   "pct": (sign * abs(pctv)) if pctv is not None else 0.0}
    if out:
        _cache_write(_DOM_CACHE, out)
    else:
        return _cached(_DOM_CACHE, ttl=86400) or {}
    return out


_FX_URL = "https://api.stock.naver.com/marketindex/exchangeWorld"
_FX_CACHE = "naver_worldfx.json"


def fetch_world_fx() -> dict:
    """{reutersCode: {close, prev, change, pct}} — marketindex/exchangeWorld
    (세계 환율 cross-rate, 사용자 2026-06-14 '다 네이버로'. VM probe: reutersCode·
    closePrice·fluctuations·fluctuationsRatio·fluctuationsType.code 2상승/5하락).
    전체 113쌍 반환(인자 무시) → 호출부가 필요한 코드만 사용(EURUSD/GBPUSD/USDCNY
    등). ⚠️ 원/달러·엔/원 같은 KRW-base 는 미포함(세계 cross-rate 만, KRW 부재).
    30초 캐시·naver_paused·graceful. 응답 bare list/{datas:[]} 양형 수용."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_FX_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_FX_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    try:
        r = requests.get(_FX_URL, headers=_HDRS, timeout=12)
        raw = r.json() if r.status_code == 200 else []
    except Exception as exc:
        log.warning("naver worldfx fetch error: %s", exc)
        return _cached(_FX_CACHE, ttl=86400) or {}
    rows = raw.get("datas") if isinstance(raw, dict) else raw
    for it in rows if isinstance(rows, list) else []:
        rc = str(it.get("reutersCode") or "").strip()
        close = _num(it.get("closePrice"))
        if not rc or close is None:
            continue
        chg = _num(it.get("fluctuations"))
        pct = _num(it.get("fluctuationsRatio"))
        code = (it.get("fluctuationsType") or {}).get("code")
        sign = -1.0 if code == "5" else 1.0      # 5=하락, 2=상승
        prev = (close - sign * abs(chg)) if chg is not None else close
        out[rc] = {"close": close, "prev": prev,
                   "change": (sign * abs(chg)) if chg is not None else 0.0,
                   "pct": (sign * abs(pct)) if pct is not None else 0.0}
    if out:
        _cache_write(_FX_CACHE, out)
    else:
        return _cached(_FX_CACHE, ttl=86400) or {}
    return out


_KRFX_URL = "https://api.stock.naver.com/marketindex/exchange"
_KRFX_CACHE = "naver_krfx.json"


def fetch_kr_fx() -> dict:
    """{reutersCode: {name, close, prev, change, pct}} — marketindex/exchange
    normalList (원/달러·원/엔 등 KRW-base 환율, 사용자 2026-06-14. VM probe: 엔드포인트
    200, reutersCode=FX_USDKRW 형식). exchangeWorld 와 동일 marketindex 패밀리라
    item 구조(closePrice·fluctuations·fluctuationsRatio·fluctuationsType.code) 재사용.
    전체 반환(인자 무시). 30초 캐시·naver_paused·graceful. normalList/datas/bare 수용."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_KRFX_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_KRFX_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    try:
        r = requests.get(_KRFX_URL, headers=_HDRS, timeout=12)
        raw = r.json() if r.status_code == 200 else {}
    except Exception as exc:
        log.warning("naver kr fx fetch error: %s", exc)
        return _cached(_KRFX_CACHE, ttl=86400) or {}
    if isinstance(raw, dict):
        rows = raw.get("normalList") or raw.get("datas") or []
    else:
        rows = raw
    for it in rows if isinstance(rows, list) else []:
        rc = str(it.get("reutersCode") or it.get("symbolCode") or "").strip()
        rec = _parse_item(it) if rc else None
        if rc and rec and rec.get("close") is not None:
            out[rc] = rec
    if out:
        _cache_write(_KRFX_CACHE, out)
    else:
        return _cached(_KRFX_CACHE, ttl=86400) or {}
    return out


_FUT_URL = "https://stock.naver.com/api/polling/worldstock/futures"
_FUT_CACHE = "naver_worldfut.json"


def fetch_world_futures(codes: tuple) -> dict:
    """{reutersCode: {close, prev, change, pct}} — polling/worldstock/futures
    (미국 지수선물, 사용자 2026-06-14 'EScv1' 등). worldstock/index 와 동일 datas[]
    구조(reutersCode·closePrice·compareToPreviousClosePrice·compareToPreviousPrice.
    code 2상승/5하락). 30초 캐시·naver_paused·graceful."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_FUT_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_FUT_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    try:
        r = requests.get(_FUT_URL, headers=_HDRS, timeout=12,
                         params={"reutersCodes": ",".join(codes)})
        raw = r.json() if r.status_code == 200 else {}
    except Exception as exc:
        log.warning("naver worldfutures fetch error: %s", exc)
        raw = {}
    datas = raw.get("datas") if isinstance(raw, dict) else raw
    for it in datas if isinstance(datas, list) else []:
        rc = str(it.get("reutersCode") or "").strip()
        close = _num(it.get("closePrice"))
        if not rc or close is None:
            continue
        chg = _num(it.get("compareToPreviousClosePrice"))
        code = (it.get("compareToPreviousPrice") or {}).get("code")
        sign = -1.0 if code == "5" else 1.0
        prev = (close - sign * abs(chg)) if chg is not None else close
        pct = (sign * abs(chg) / prev * 100.0) if (chg is not None and prev) else 0.0
        out[rc] = {"close": close, "prev": prev,
                   "change": (sign * abs(chg)) if chg is not None else 0.0, "pct": pct}
    from bot.cme_quotes import patch
    patch(out, codes)                      # 네이버는 2026-12 중순부터 CME 지수선물을 주지 않는다
    if out:
        _cache_write(_FUT_CACHE, out)
    else:
        return _cached(_FUT_CACHE, ttl=86400) or {}
    return out


_ETF_URL = "https://stock.naver.com/api/polling/worldstock/etf"
_ETF_CACHE = "naver_worldetf.json"


def fetch_world_etf(codes: tuple) -> dict:
    """{reutersCode: {close, prev, change, pct}} — polling/worldstock/etf
    (미국 섹터 ETF XLF/XLV/XLP/XLE 등, 사용자 2026-06-14 '다 네이버로'). worldstock/
    index·futures 와 동일 datas[] 구조(reutersCode·closePrice·compareToPreviousClose
    Price·compareToPreviousPrice.code 2상승/5하락). ⚠️ reutersCode 형식 verify 필요
    (XLF / XLF.K / XLF.P 등). 30초 캐시·naver_paused·graceful."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_ETF_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_ETF_CACHE, ttl=86400) or {}
    import requests
    out: dict = {}
    try:
        r = requests.get(_ETF_URL, headers=_HDRS, timeout=12,
                         params={"reutersCodes": ",".join(codes)})
        raw = r.json() if r.status_code == 200 else {}
    except Exception as exc:
        log.warning("naver worldetf fetch error: %s", exc)
        return _cached(_ETF_CACHE, ttl=86400) or {}
    datas = raw.get("datas") if isinstance(raw, dict) else raw
    for it in datas if isinstance(datas, list) else []:
        rc = str(it.get("reutersCode") or "").strip()
        close = _num(it.get("closePrice"))
        if not rc or close is None:
            continue
        chg = _num(it.get("compareToPreviousClosePrice"))
        code = (it.get("compareToPreviousPrice") or {}).get("code")
        sign = -1.0 if code == "5" else 1.0
        prev = (close - sign * abs(chg)) if chg is not None else close
        pct = (sign * abs(chg) / prev * 100.0) if (chg is not None and prev) else 0.0
        out[rc] = {"close": close, "prev": prev,
                   "change": (sign * abs(chg)) if chg is not None else 0.0, "pct": pct}
    if out:
        _cache_write(_ETF_CACHE, out)
    else:
        return _cached(_ETF_CACHE, ttl=86400) or {}
    return out


# /majors = VM probe 확정(bare list). 옛 ?sortType=top 은 구조 미확정→블랭크였음.
_COIN_URL = "https://stock.naver.com/api/coin/rank/UPBIT/majors"
_COIN_FULL_URL = "https://stock.naver.com/api/coin/rank/UPBIT"
_COIN_CACHE = "naver_coins.json"


def fetch_naver_coins() -> dict:
    """{SYMBOL: {close(₩), prev, change, pct}} — coin/rank/UPBIT (업비트 원화시세,
    사용자 2026-06-14). VM probe 구조 확정(bare list): nfTicker(심볼)·tradePrice(원화
    숫자)·changeRate(%, 부호포함)·changeValue(원화 변동)·change(RISING/FALLING).
    ⚠️ Upbit=KRW 라 값이 원화(₩). 응답 bare list / {result|datas|coins:[...]} 수용.
    BNB 등 업비트 미상장은 자연 누락(graceful). 30초 캐시·naver_paused."""
    from bot.finviz_client import _cache_write, _cached, naver_paused
    c = _cached(_COIN_CACHE, ttl=_TTL)
    if isinstance(c, dict) and c:
        return c
    if naver_paused():
        return _cached(_COIN_CACHE, ttl=86400) or {}
    import requests

    def _grab(url, params=None):
        try:
            r = requests.get(url, headers=_HDRS, timeout=12, params=params or {})
            raw = r.json() if r.status_code == 200 else None
        except Exception as exc:
            log.warning("naver coins fetch error (%s): %s", url, exc)
            return {}
        if isinstance(raw, list):
            rows = raw
        elif isinstance(raw, dict):
            # VM probe 2026-06-14: 풀 랭킹은 {contents:[...]} 래퍼 (DOGE/TRX 등 100종).
            rows = (raw.get("contents") or raw.get("result") or raw.get("datas")
                    or raw.get("coins") or [])
        else:
            rows = []
        return _parse_coins(rows)

    out = _grab(_COIN_URL)                       # /majors (VM probe 확정 bare list)
    # 풀 랭킹으로 보강(USDT/USDC 등 majors 미포함분). 구조 동일 가정, 실패 무해.
    try:
        for k, v in _grab(_COIN_FULL_URL,
                          {"sortType": "top", "page": 1, "pageSize": 100}).items():
            out.setdefault(k, v)
    except Exception:
        pass
    if out:
        _cache_write(_COIN_CACHE, out)
    else:
        return _cached(_COIN_CACHE, ttl=86400) or {}
    return out


def _parse_coins(rows) -> dict:
    """coin/rank item 리스트 → {SYMBOL: {close, prev, change, pct}}. 순수(단위테스트).
    nfTicker·tradePrice·changeValue·changeRate·change(RISING/FALLING)."""
    out: dict = {}
    for it in rows if isinstance(rows, list) else []:
        if not isinstance(it, dict):
            continue
        sym = str(it.get("nfTicker") or it.get("exchangeTicker")
                  or it.get("symbolCode") or "").upper().strip()
        close = _num(it.get("tradePrice") or it.get("closePrice")
                     or it.get("currentPrice"))
        if not sym or close is None:
            continue
        chg = _num(it.get("changeValue"))
        pct = _num(it.get("changeRate"))
        ctype = str(it.get("change") or "").upper()
        if ctype.startswith("FALL"):           # FALLING → 음수
            chg = -abs(chg) if chg is not None else chg
            pct = -abs(pct) if pct is not None else pct
        elif ctype.startswith("RIS"):          # RISING → 양수
            chg = abs(chg) if chg is not None else chg
            pct = abs(pct) if pct is not None else pct
        if chg is not None:
            prev = close - chg
        elif pct:
            prev = close / (1 + pct / 100.0)
        else:
            prev = close
        out[sym] = {"close": close, "prev": prev,
                    "change": chg if chg is not None else (close - prev),
                    "pct": pct if pct is not None else 0.0}
    return out


# ── 값의 나이 ───────────────────────────────────────────────────────
# ⚠️ 네 값 풀(idx/com/coin/fx)은 **실패하면 전부** `_cached(..., ttl=86400)` 로
# 떨어져 최대 24시간 낡은 값을 그대로 돌려준다. 호출부가 그 나이를 모르면
# 화면이 그걸 '현재'로 그리고, 사용자는 원천이 죽은 걸 영영 모른다
# (#43 침묵이 최악 · #52 조용한 것과 죽은 것 · #163 되살린 값엔 기준시각).
# 파일명을 호출부가 다시 적으면 갈라지므로(#38) 매핑은 여기 하나만 둔다.
_VALUE_CACHE = {"idx": _IDX_CACHE, "com": _CACHE,
                "coin": _COIN_CACHE, "fx": _KRFX_CACHE}


def value_age_sec(kind: str, rec: dict | None = None) -> float | None:
    """그 값이 마지막으로 원천에서 온 뒤 흐른 초(모르면 None).

    kind ∈ idx|com|coin|fx (`macro_snapshot._MACRO_NAVER` 의 첫 원소).
    `rec` 는 그 코드의 값 레코드 — 코드별 도장(`_at`)이 있으면 **그게 먼저**다.
    지수 풀은 병합 캐리오버라 파일 mtime 이 원천이 빠뜨린 코드까지 새것으로
    보이게 만든다(`_codeset_finalize`). 도장이 없으면(단일 fetch 로 통째
    갱신되는 com·coin·fx) 파일 mtime 이 곧 그 값의 나이다.
    """
    import time as _t
    at = (rec or {}).get("_at") if isinstance(rec, dict) else None
    if isinstance(at, (int, float)):
        return max(0.0, _t.time() - float(at))
    name = _VALUE_CACHE.get(kind)
    if not name:
        return None
    from bot.finviz_client import cache_age_sec
    return cache_age_sec(name)


def _hist_check() -> int:
    """`--hist`: 매크로 카드가 쓰는 이력(1개월 차트) 경로를 지금 그대로 묻는다.

    화면이 받는 것과 같은 함수를 부른다 — 그래서 1시간 캐시가 살아 있으면 원천에 다시
    묻지 않고 캐시를 보고한다(그 경우 사유 칸은 비고 ✅). 비었으면 사유를 찍는다.
    이상 없을 때의 출력: 모든 줄이 `✅ N점`, 마지막 줄 `결과: ✅ 전부 이력 수신`.
    """
    import sys
    from bot.macro_snapshot import _MACRO_NAVER
    bad = 0
    print(f"naver_marketindex --hist v1 · 인터프리터 {sys.executable}")
    for sid, (kind, code) in _MACRO_NAVER.items():
        if kind == "com":
            ser, why = fetch_commodity_spark(code, 30), commodity_hist_why(code)
        elif kind == "idx":
            ser, why = fetch_naver_index_history(code, 30), hist_why(f"idx:{code}")
        else:
            continue
        ok = len(ser) >= 2
        bad += 0 if ok else 1
        print(f"  {'✅' if ok else '❌'} {sid:<8s} {kind}:{code:<6s} {len(ser)}점"
              + (f" — {why}" if why else ""))
    print(f"결과: ❌ {bad}건" if bad else "결과: ✅ 전부 이력 수신")
    return 1 if bad else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    import sys as _sys
    if "--discover" in _sys.argv:        # cd ~/stock && .venv/bin/python -m bot.naver_marketindex --discover
        _m = discover_index_route()
        print(f"검증된 새 주소: {_m['tmpl'] or '없음'}  params={_m.get('params')}")
        print(f"청크에서 찾은 경로 {len(_m['found'])}개:")
        for _p in _m["found"]:
            print("   ", _p)
        print("시도:")
        for _t in _m["tried"]:
            print("   ", _t)
        if _m["why"]:
            print("사유:", _m["why"])
        raise SystemExit(0 if _m["tmpl"] else 1)
    if "--hist" in _sys.argv:            # cd ~/stock && .venv/bin/python -m bot.naver_marketindex --hist
        raise SystemExit(_hist_check())
    print("국내지수:", fetch_domestic_indices(("KOSPI", "KOSDAQ")))
    print("선물:", fetch_world_futures(("EScv1", "YMcv1", "NQcv1", "RTYcv1")))
    _co = fetch_naver_coins()
    print("코인:", {k: _co.get(k) for k in ("BTC", "ETH", "XRP", "SOL", "DOGE")})
    _kf = fetch_kr_fx()
    print("KR환율:", {k: _kf.get(k) for k in ("FX_USDKRW", "FX_JPYKRW")})
    _fx = fetch_world_fx()
    # ⚠️ 손으로 고른 세 쌍만 찍으면 **목록 밖은 영영 안 보인다**(#24 — 바로 아래
    # 원자재에서 겪은 그 함정). 카드가 `해당통화/달러` 로 통일되며(2026-09-11)
    # `USD<CCY>` 가 원천에 있는지가 곧 '직접값이냐 역수냐' 를 가르므로, 달러
    # 기준 쌍을 **전수** 찍고 통화별로 어느 방향이 오는지 표로 본다.
    print(f"세계환율 {len(_fx)}쌍")
    _ccys = sorted({k[3:] for k in _fx if k.startswith("USD") and len(k) == 6}
                   | {k[:3] for k in _fx if k.endswith("USD") and len(k) == 6})
    for _c in _ccys:
        _d, _i = _fx.get(f"USD{_c}"), _fx.get(f"{_c}USD")
        _how = "직접(USD%s)" % _c if _d else ("역수(%sUSD)" % _c if _i else "없음")
        _v = (_d or _i or {}).get("close")
        print(f"    {_c}  {_how:<14s} 원천값 {_v if _v is not None else '—'}")
    if not _fx:
        print("  ❌ 0쌍 — 대조 0건은 '이상 없음' 이 아니다(#54)")
    d = fetch_commodities()
    print(f"원자재 {len(d)}종")
    # ⚠️ 손으로 고른 목록을 찍으면 **목록 밖은 영영 안 보인다**(#24) — 카드에
    # 무엇을 올릴 수 있는지 고르려면 원천이 주는 전수를 봐야 한다. 2026-09-11
    # 알루미늄 합금(AA)을 교체할 금속을 고르면서 이 목록 때문에 후보를 못 셌다.
    # 카테고리별로 **전부** 찍는다(코드·이름·값) — 그게 곧 선택지다.
    by_cat: dict = {}
    for sc, r in sorted(d.items()):
        by_cat.setdefault(r.get("category") or "(미분류)", []).append((sc, r))
    for cat in sorted(by_cat):
        rows = by_cat[cat]
        print(f"  [{cat}] {len(rows)}종")
        for sc, r in rows:
            print(f"    {sc:6s} {r['name']:<16s} {r['close']:>12,.2f} "
                  f"({r['pct']:+.2f}%)  reuters={r.get('reutersCode') or '—'}")
    if not d:
        print("  ❌ 0종 — 대조 0건은 '이상 없음' 이 아니다(#54)")
