"""네이버 모바일 front-api 랭킹 클라이언트 — KR 52주 신고가/신저가 (전종목·한글명
native·1콜). 사용자 2026-06-13: pykrx+yfinance 전종목 스캔(수 분·느림)을 네이버
ready 데이터로 교체 — "신고가 신저가는 네이버에 있어".

VM 실측으로 엔드포인트·필드·파라미터 전부 확인(2026-06-13, 샌드박스는 네이버
도달 불가). graceful — 실패/빈 응답 시 빈 결과 → 호출부가 pykrx 스캔으로 폴백.

국내(domestic):
  GET front-api/domestic/stock/list?sortType={high52week|low52week|up|down|...}
      &category={all|KOSPI|KOSDAQ}&page=1&pageSize=N
  → {isSuccess, result:{stocks:[{itemCode, name(한글), stockExchangeType,
     currentPrice, fluctuationsType, fluctuationsRatio, accumulatedTradingVolume,
     marketValue, stockEndType, ...}], totalCount}}
무료·무키. 해외(worldstock) 무버는 후속(별도 함수)."""
from __future__ import annotations

import logging
import re
import threading
import time

from bot import naver_diag as _nd
from bot.pool import map_bounded

log = logging.getLogger("bot.naver_ranking")

_BASE = "https://m.stock.naver.com/front-api"

# ── `sortType` 단일 출처 ──────────────────────────────────────────────
# 이 주소의 `sortType` 은 **값마다 살고 죽는다** — 2026-09-18 부터 `up`·`down`
# 과 거래량계는 400 인데 52주 계열은 그대로 행을 준다. 그래서 "지금 동작이
# 증명된 값" 과 "죽은 값" 을 여기 한 곳에 두고 도달성 점검·프로브가 그걸
# 쓴다. 리터럴을 각자 적으면 52주 보드가 값을 바꿀 때 점검만 남아 갈린다
# (#38·#392 대조군이 시험 대상과 같았던 그 사고).
KR_HIGHLOW_SORT = "high52week"          # /kr52 — 화면이 네이버라고 적고 있다
KR_HIGHLOW_LOW_SORT = "low52week"
KR_MOVERS_SORT = "up"                   # 급등·급락 — 2026-09-18~ 400
KR_MOVERS_DOWN_SORT = "down"

_H = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json, text/plain, */*",
}
# stockExchangeType → 우리 티커 접미사 (KIS/yfinance/대시보드 lookup 일관)
_SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}


def _get_stocks2(url: str) -> tuple[list | None, str]:
    """(result.stocks, 실패 사유) — 갈래를 **이름으로** 돌려준다(#82).

    ⚠️ 봉투가 두 종류 (VM 실측 2026-06-13):
      worldstock(해외): {isSuccess, detailCode, message, result:{stocks}}
      domestic(국내):   {result:{stocks}}  ← **isSuccess 없음**
    그래서 isSuccess 는 **명시적 False 일 때만** 거부(없으면 통과) — 옛 `not
    isSuccess` 가드는 국내(isSuccess 부재)를 전부 거부해 52주/상한가가 0 이었음.

    ⚠️ 옛 판은 일시정지·403·429·타임아웃·구조변경을 **`None` 하나로 뭉갰다** —
    그래서 급등·급락 페이지가 "(잠시 후 다시 시도해 주세요)" 만 적었고, 원천
    장애와 우리 파서 문제가 같은 화면이 됐다(#82·#43·#52·#335 형제 위젯이 이미
    겪은 그 병). 공용 `get_json` 을 쓰므로 갈래 어휘·마스킹·euc-kr 폴백이
    형제와 같다(#38 복제하면 한쪽만 고쳐진다).
    """
    d, why = _nd.get_json(url, headers=_H, log=log, tag="naver_ranking", timeout=12)
    if why:
        return None, why
    if not isinstance(d, dict):
        return None, _nd.shape_reason("응답", d)
    if d.get("isSuccess") is False:
        # 원천이 **스스로 거절 사유를 적어 보낸다** — 버리면 상태코드조차 없다.
        import json as _json

        return None, (_nd.error_brief(_json.dumps(d, ensure_ascii=False))
                      or "원천이 isSuccess=false 로 거절했습니다")
    res = d.get("result")
    if isinstance(res, dict) and isinstance(res.get("stocks"), list):
        return res["stocks"], ""
    if isinstance(d.get("stocks"), list):       # 최상위 stocks 폴백
        return d["stocks"], ""
    return None, _nd.shape_reason("stocks", res if res is not None else d)


def _get_stocks(url: str) -> list | None:
    """`_get_stocks2` 의 값만 — 사유가 필요 없는 옛 호출부용(#38 단일 출처)."""
    return _get_stocks2(url)[0]


def _signed_pct(s: dict):
    """fluctuationsRatio(절대값 문자열) + fluctuationsType 으로 부호 결정.
    RISING/UPPER_LIMIT=+, FALLING/LOWER_LIMIT=-, 그 외(보합)=0."""
    try:
        v = abs(float(s.get("fluctuationsRatio") or 0))
    except (TypeError, ValueError):
        return None
    ft = str(s.get("fluctuationsType") or "")
    if "FALL" in ft or "LOWER" in ft:
        return round(-v, 2)
    return round(v, 2)


def _kr_row(s: dict) -> dict:
    """네이버 domestic stock → highlow_render 스키마 {ticker,name,price,pct,vol,mcap,ind}.
    mcap = marketValue(원) / 1e8 = 억 단위 (fmt_mcap 규약). 업종(ind) 네이버 미제공."""
    code = str(s.get("itemCode") or "")
    suf = _SUFFIX.get(str(s.get("stockExchangeType") or ""), "")
    mv = s.get("marketValue")
    try:
        mcap = round(float(mv) / 1e8, 2) if mv else None
    except (TypeError, ValueError):
        mcap = None
    tv = s.get("accumulatedTradingValue")
    try:
        value = round(float(tv) / 1e8, 2) if tv else None   # 거래대금 억(원)
    except (TypeError, ValueError):
        value = None
    return {
        "ticker": f"{code}{suf}" if code else code,
        "name": s.get("name") or code,
        "price": s.get("currentPrice"),
        "pct": _signed_pct(s),
        "vol": s.get("accumulatedTradingVolume"),
        "value": value,
        "mcap": mcap,
        "ind": None,
    }


# 해외(worldstock) stockExchangeType — VM 실측 enum (2026-06-13).
_WORLD_EXCHANGES = ("NASDAQ", "NYSE", "AMEX", "SHANGHAI", "SHENZHEN",
                    "HONG_KONG", "TOKYO", "HOCHIMINH", "HANOI")
# worldstock sortType enum: marketValue|up|down|top|priceTop|dividend (52주 없음).


def _world_row(s: dict) -> dict:
    """네이버 worldstock → highlow_render 스키마. ticker=symbolCode(미국 'AAPL'·
    중국 '601288'), name=한글 native. mcap/value = 현지통화/1e8 억 (fmt_mcap 규약:
    US=억$→$T/$B, 그 외=억→억/조). 업종 미제공."""
    sym = str(s.get("symbolCode") or s.get("reutersCode") or "")

    def _eok(x):
        try:
            return round(float(x) / 1e8, 2) if x else None
        except (TypeError, ValueError):
            return None
    return {
        "ticker": sym,
        "name": s.get("name") or sym,
        "price": s.get("currentPrice"),
        "pct": _signed_pct(s),
        "vol": s.get("accumulatedTradingVolume"),
        "value": _eok(s.get("accumulatedTradingValue")),   # 거래대금 억(현지통화)
        "mcap": _eok(s.get("marketValue")),                # 시총 억(현지통화)
        "currency": s.get("currencyType"),
        "ind": None,
    }


# ⚠️ 네이버 front-api pageSize 상한 (VM 실측 2026-06-13): pageSize>~50 이면 빈
# 배열 반환(0). KR 52주/상한가가 pageSize=200 으로 전부 0 이던 진짜 원인. 50 이하
# + 페이지네이션으로 전종목 수집.
_PAGE_SIZE = 50


# ── 새 국내 종목 목록(2026-12-23 VM 실측 — 옛 `front-api/domestic/stock/list` 가 404 `Route … not found`) ──
# 주소는 새 사이트 랭킹 화면(`stock.naver.com/market/stock/kr/stocklist/{upper|lower|…}`)의 스크립트에서 읽었고
# (`/api/domestic/market/stock/default?tradeType=…&marketType=…&orderType=…&startIdx=…&pageSize=…`), `orderType` 허용값은
# 원천이 400 에 적어 보낸 목록이다(`up|down|quantTop|high52week|low52week|upperLimit|lowerLimit|…`). 응답은 **맨 목록**이고
# 칸 이름이 옛 응답과 다르다(itemname·itemcode·nowPrice·prevChangeRate·upDownGb·marketSum·tradeAmount…) — 옛 칸 이름으로
# 옮겨 담아 `_kr_row`·`_is_real_stock`·거래량 보드의 고가/저가 읽기가 그대로 쓰게 한다(#38 변환을 한 곳에).
DEFAULT_URL = "https://stock.naver.com/api/domestic/market/stock/default"
_DEFAULT_H = {**_H, "Referer": "https://stock.naver.com/market/stock/kr/stocklist/upper?exchange=krx"}
# 같은 화면 스크립트의 표(`{upperLimit:"1",rising:"2",unchanged:"3",lowerLimit:"4",falling:"5"}` ·
# `{KOSPI:"0",KOSDAQ:"1",KONEX:"2"}`) — 우리가 지은 값이 아니다.
_UPDOWN = {"1": "UPPER_LIMIT", "2": "RISING", "3": "UNCHANGED", "4": "LOWER_LIMIT", "5": "FALLING"}
_SOSOK = {"0": "KOSPI", "1": "KOSDAQ", "2": "KONEX"}
# 옛 `sortType` → 새 `orderType`. 거래량은 `quantTop`.
ORDER_OF = {"up": "up", "down": "down", "high52week": "high52week", "low52week": "low52week",
            "quantTop": "quantTop"}


def from_default(s: dict) -> dict:
    """새 목록 행 → 옛 목록 칸 이름(순수). 고가·저가 원본 칸(highPrice·lowPrice)은 그대로 둔다."""
    if not isinstance(s, dict):
        return {}
    t = str(s.get("type") or "")
    return {**s,
            "itemCode": s.get("itemcode"), "name": s.get("itemname"),
            "stockExchangeType": _SOSOK.get(str(s.get("sosok") or ""), ""),
            "currentPrice": s.get("nowPrice"),
            "fluctuationsRatio": s.get("prevChangeRate"),
            "fluctuationsType": _UPDOWN.get(str(s.get("upDownGb") or ""), ""),
            "accumulatedTradingVolume": s.get("tradeVolume"),
            "accumulatedTradingValue": s.get("tradeAmount"),
            "marketValue": s.get("marketSum"),
            # 'ST' = 주식(실측 표본). 그 밖(ETF·ETN 등)은 _is_real_stock 이 거른다.
            "stockEndType": "stock" if t == "ST" else (t.lower() or "")}


def _f(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def at_52w_extreme(s: dict, order: str) -> bool:
    """52주 신고/신저 목록의 행이 정의를 만족하나(순수) — 오늘 고가 ≥ 52주 최고(신고) · 저가 ≤ 52주 최저(신저).
    새 주소의 `high52week` 가 '신고가 종목만' 인지 '52주 고가 기준 정렬' 인지는 **재지 않았다**(#165) — 그래서 행마다
    정의로 거른다. 칸이 없으면 거르지 않는다(못 재는 것을 탈락으로 세지 않는다, #54)."""
    if order == "high52week":
        a, b = _f(s.get("highPrice")), _f(s.get("week52HighPrice"))
        return a is None or b is None or a >= b
    if order == "low52week":
        a, b = _f(s.get("lowPrice")), _f(s.get("week52LowPrice"))
        return a is None or b is None or a <= b
    return True


def default_paged2(order: str, max_items: int = 200, *, trade_type: str = "KRX") -> tuple[list, str]:
    """(옛 칸 이름으로 옮긴 행, 사유) — 새 목록을 `startIdx` 로 넘겨 받는다. 사유는 한 행도 못 받았을 때만."""
    out: list = []
    why = ""
    start = 0
    while len(out) < max_items:
        d, w = _nd.get_json(DEFAULT_URL, headers=_DEFAULT_H, log=log, tag="naver_ranking", timeout=12,
                            params={"tradeType": trade_type, "marketType": "ALL", "orderType": order,
                                    "startIdx": start, "pageSize": _PAGE_SIZE})
        if w or not isinstance(d, list):
            if not out:
                why = w or _nd.shape_reason("목록", d)
            break
        rows = [from_default(x) for x in d if isinstance(x, dict)]
        out += [r for r in rows if at_52w_extreme(r, order)]
        if len(d) < _PAGE_SIZE:
            break
        start += len(d)
    return out[:max_items], why


def _domestic_paged2(sort_type: str, category: str = "all",
                     max_items: int = 200) -> tuple[list, str]:
    """(행, 사유) — domestic 랭킹. pageSize 상한(50) 때문에 여러 페이지 합산.

    ⚠️ 사유는 **한 행도 못 받았을 때만** 낸다 — 2쪽에서 끊긴 것은 부분 수신이지
    실패가 아니고, 그걸 실패로 적으면 정상 화면에 경고가 상시로 뜬다(#25·#260).
    부분이라는 사실은 호출부가 행 수로 안다.
    """
    # 새 주소 먼저(2026-12-23 옛 주소 404) — 행이 오면 그걸 쓰고, 못 받으면 옛 주소로 내려간다(#136 폴백은 지우지 않는다).
    order = ORDER_OF.get(sort_type)
    new_why = ""
    if order and category == "all":
        rows, new_why = default_paged2(order, max_items)
        if rows:
            return rows, ""
    out: list = []
    why = ""
    for page in range(1, max_items // _PAGE_SIZE + 2):
        st, w = _get_stocks2(f"{_BASE}/domestic/stock/list?sortType={sort_type}"
                             f"&category={category}&page={page}&pageSize={_PAGE_SIZE}")
        if not st:
            if not out:
                why = w
            break
        out += st
        if len(st) < _PAGE_SIZE or len(out) >= max_items:
            break
    if not out and new_why:
        if _nd.PAUSED in (new_why, why):
            # 일시정지는 **우리가 끈 것**이다 — 그대로 둬야 폴백·감사가 물러난다(`_kr_bulk_fallback` 이 정확히 이 값을 본다,
            # #279·#345). 다른 사유와 이어 붙이면 그 대조가 깨진다.
            why = _nd.PAUSED
        else:
            # 둘 다 못 받았으면 **새 주소의 사유**가 앞이다 — 옛 주소 404 는 '이전했다' 는 이미 아는 사실이다(#275)
            why = _nd.join_notes([f"새 목록: {new_why}", f"옛 목록: {why}" if why else ""])
    return out, why


def _domestic_paged(sort_type: str, category: str = "all", max_items: int = 200) -> list:
    """`_domestic_paged2` 의 행만 — 사유가 필요 없는 옛 호출부용(#38)."""
    return _domestic_paged2(sort_type, category, max_items)[0]


def fetch_world_ranking(exchange: str, sort_type: str, limit: int = 30) -> list:
    """네이버 worldstock 랭킹 → rows (한글명·거래대금·시총). sort_type ∈
    {marketValue|up|down|top|priceTop|dividend}. pageSize 상한(50) 페이지네이션.
    graceful []."""
    rows: list = []
    for page in range(1, limit // _PAGE_SIZE + 2):
        st = _get_stocks(f"{_BASE}/worldstock/exchange/stock/list"
                         f"?stockExchangeType={exchange}&stockPriceSortType={sort_type}"
                         f"&page={page}&pageSize={min(limit, _PAGE_SIZE)}")
        if not st:
            break
        rows += [_world_row(s) for s in st]
        if len(st) < _PAGE_SIZE or len(rows) >= limit:
            break
    return rows[:limit]


def fetch_us_movers(top_n: int = 30) -> dict:
    """미국 급등/급락 — 네이버 worldstock NASDAQ+NYSE up/down 병합·정렬 (사용자
    2026-06-13 '미국등급급락은 네이버·한글명'; 2026-06-17 'AMEX 제외'). {up,down,ts,
    source,scanned}. 한글명 native·거래대금/시총 포함. graceful — 전 거래소 실패 시
    빈(호출부 폴백)."""
    from bot.finviz_client import _now_label
    ups: list = []
    downs: list = []
    ok = False
    for ex in ("NASDAQ", "NYSE"):          # AMEX 제외 (사용자 2026-06-17)
        u = fetch_world_ranking(ex, "up", limit=top_n)
        d = fetch_world_ranking(ex, "down", limit=top_n)
        if u or d:
            ok = True
        ups += u
        downs += d
    if not ok:
        return {"up": [], "down": [], "ts": _now_label(), "source": "", "scanned": 0}
    # 등락률 우선 + 동률(상·하한가 다수)이면 시총 큰 순 — cap(top_n)이 시총 큰
    # 종목을 자르지 않게 (사용자 2026-06-22 '동률은 시총순').
    ups.sort(key=lambda r: (-(r.get("pct") if r.get("pct") is not None else -1e9),
                            -(r.get("mcap") or 0)))
    downs.sort(key=lambda r: ((r.get("pct") if r.get("pct") is not None else 1e9),
                              -(r.get("mcap") or 0)))
    return {"up": ups[:top_n], "down": downs[:top_n], "ts": _now_label(),
            "source": "네이버 증권 미국 등락(NASDAQ+NYSE·한글명)",
            "scanned": len(ups) + len(downs)}


# 해외 무버 시장 → [(네이버 exchangeType, yfinance 접미사)] (사용자 2026-06-13
# '중국·홍콩·일본은 미국따라'). 상한가/하한가 있는 시장(JP 制限値幅·CN ±10/20%)도
# 그냥 상승/하락 TOP 로 표시. CN_A 는 상하이+선전 2거래소 병합.
_INTL_MOVER_EX = {
    "JP": [("TOKYO", ".T")],
    "HK": [("HONG_KONG", ".HK")],
    "CN_A": [("SHANGHAI", ".SS"), ("SHENZHEN", ".SZ")],
    # US — 52주 시총/한글명 overlay 용(접미사 없음). AMEX 제외 (사용자 2026-06-17
    # '모든 미국 대시보드에서 AMEX') → NASDAQ+NYSE 만. VM probe 2026-06-14:
    # 두 거래소 marketValue 채워짐 → fast_info 대신 네이버 시총(rate-limit 면역).
    "US": [("NASDAQ", ""), ("NYSE", "")],
}
_INTL_MOVER_LABEL = {"JP": "도쿄(TSE)", "HK": "홍콩(HKEX)", "CN_A": "상하이+선전"}


def _suffix_ticker(sym: str, suf: str) -> str:
    """네이버 worldstock symbolCode → yfinance 접미사 티커. HK 는 4자리 zero-pad
    (700→0700.HK, yfinance 규약). JP '7203'→7203.T, CN '601288'→601288.SS.

    ⚠️ HK: 네이버 symbolCode 는 **5자리 zero-pad**(00700) 혼재 → 옛 zfill(4) 는
    이미 5자리인 걸 안 줄여 '00700.HK' 가 됐고, baseline/yfinance 규약 '0700.HK'
    (4자리)과 불일치 → 52주 live 비교가 ≥10000(주로 RMB 이중카운터)만 매칭(2272 중
    20)되고 주요종목 전부 누락(사용자 2026-06-29). int 재포맷으로 선행0 정규화 →
    700·00700 모두 '0700.HK', ≥10000(82333)은 그대로(=intl_universe._hk_pick 동일)."""
    sym = str(sym or "").strip()
    if not sym:
        return sym
    if suf == ".HK" and sym.isdigit():
        return f"{int(sym):04d}{suf}"
    return f"{sym}{suf}"


def fetch_intl_movers_naver(market: str, top_n: int = 30) -> dict:
    """JP/CN/HK 급등·급락 — 네이버 worldstock up/down 병합·정렬 (미국 무버 미러,
    사용자 2026-06-13). 한글명·거래대금·시총 native. 업종(ind)은 호출부가 yfinance
    로 enrich. CN_A 는 상하이+선전 병합. graceful — 전 거래소 실패 시 빈(폴백)."""
    cfg = _INTL_MOVER_EX.get(market)
    if not cfg:
        return {"up": [], "down": [], "ts": "", "source": "", "scanned": 0}
    from bot.finviz_client import _now_label
    ups: list = []
    downs: list = []
    ok = False
    for ex, suf in cfg:
        u = fetch_world_ranking(ex, "up", limit=top_n)
        d = fetch_world_ranking(ex, "down", limit=top_n)
        if u or d:
            ok = True
        for r in u:
            r["ticker"] = _suffix_ticker(r.get("ticker"), suf)
        for r in d:
            r["ticker"] = _suffix_ticker(r.get("ticker"), suf)
        ups += u
        downs += d
    if not ok:
        return {"up": [], "down": [], "ts": _now_label(), "source": "", "scanned": 0}
    # 등락률 우선 + 동률(상·하한가 다수)이면 시총 큰 순 — cap(top_n)이 시총 큰
    # 종목을 자르지 않게 (사용자 2026-06-22 '동률은 시총순').
    ups.sort(key=lambda r: (-(r.get("pct") if r.get("pct") is not None else -1e9),
                            -(r.get("mcap") or 0)))
    downs.sort(key=lambda r: ((r.get("pct") if r.get("pct") is not None else 1e9),
                              -(r.get("mcap") or 0)))
    lbl = _INTL_MOVER_LABEL.get(market, market)
    return {"up": ups[:top_n], "down": downs[:top_n], "ts": _now_label(),
            "source": f"네이버 증권 {lbl} 등락(한글명·거래대금/시총)",
            "scanned": len(ups) + len(downs)}


def world_name_map(market: str, max_pages: int = 40) -> dict:
    """{yfinance-접미사 ticker → 한글명} — JP/CN/HK 네이버 worldstock(marketValue
    정렬 페이지네이션, 사용자 2026-06-14 '네이버에서 한글종목명'). 종목명은
    안정적이라 7d 디스크 캐시. 실적/캘린더가 티커→한글명 조회에 사용. TW 는
    네이버 worldstock 미지원 → 빈 dict(호출부가 chart_translate 폴백). graceful·
    429 면역. 대형주부터(실적 종목은 대부분 상위) 채우므로 max_pages 로 bound."""
    cfg = _INTL_MOVER_EX.get(market)
    if not cfg:
        return {}
    try:
        from bot.finviz_client import _CACHE_DIR, _cache_write, _cached  # noqa: F401
    except Exception:
        return {}
    cache = f"naver_world_names_{market}.json"
    cached = _cached(cache, ttl=7 * 86400)
    if isinstance(cached, dict) and cached:
        return cached
    out: dict = {}
    for ex, suf in cfg:
        for page in range(1, max_pages + 1):
            st = _get_stocks(f"{_BASE}/worldstock/exchange/stock/list"
                             f"?stockExchangeType={ex}&stockPriceSortType=marketValue"
                             f"&page={page}&pageSize={_PAGE_SIZE}")
            if not st:
                break
            for s in st:
                sym = _suffix_ticker(s.get("symbolCode") or s.get("reutersCode"), suf)
                nm = s.get("name")
                if sym and nm and nm != sym:
                    out[sym] = nm
            if len(st) < _PAGE_SIZE:
                break
    if out:
        _cache_write(cache, out)
    return out


def world_stock_map(market: str, max_pages: int = 60) -> dict:
    """{yfinance-접미사 ticker → {name, vol, value(억), mcap(억)}} — 네이버 worldstock
    (marketValue 정렬 페이지네이션). JP/HK 52주 신고저에 거래량·거래대금·시총·종목명을
    **네이버 기준**으로 채움. intraday vol/value → 30분 캐시. 백그라운드 산출 경로
    (_compute_highlow_from)에서 호출이라 동기 빌드(렌더 아님). graceful·429 면역.
    ⚠️ 시총 내림차순이라 소형주(신저가에 많음)는 깊은 페이지 — max_pages 40→60(3000
    종목)으로 커버 확대(사용자 2026-06-14 '일본 신저가 소형주 시총 —'). 그래도 최소형
    주는 네이버 worldstock 미수록이라 한계."""
    cfg = _INTL_MOVER_EX.get(market)
    if not cfg:
        return {}
    from bot.finviz_client import _cache_write, _cached
    cache = f"naver_world_stock_{market}.json"
    c = _cached(cache, ttl=1800)
    if isinstance(c, dict) and c:
        return c
    out: dict = {}
    for ex, suf in cfg:
        for page in range(1, max_pages + 1):
            st = _get_stocks(f"{_BASE}/worldstock/exchange/stock/list"
                             f"?stockExchangeType={ex}&stockPriceSortType=marketValue"
                             f"&page={page}&pageSize={_PAGE_SIZE}")
            if not st:
                break
            for s in st:
                tk = _suffix_ticker(s.get("symbolCode") or s.get("reutersCode"), suf)
                if not tk:
                    continue
                row = _world_row(s)
                out[tk] = {"name": row.get("name"), "vol": row.get("vol"),
                           "value": row.get("value"), "mcap": row.get("mcap")}
            if len(st) < _PAGE_SIZE:
                break
    if out:
        _cache_write(cache, out)
    return out


def world_live_map(market: str, max_pages: int = 60) -> dict:
    """{yfinance 티커 → {price, pct, name, vol, mcap}} — 네이버 worldstock 현재가 등
    **live 스냅샷**(marketValue 페이지네이션). JP/CN_A/HK 52주 신고저 live 비교용
    (intl_highlow): EOD yfinance baseline(오늘 제외 52주 고저)과 현재가 비교 → 장중
    저부하 실시간 신고가. 10분 디스크 캐시(_cached ttl=600). graceful·429 면역.
    네이버 worldstock 미수록 시장(TW)은 빈 {} (호출부가 기존 스캔으로 폴백)."""
    cfg = _INTL_MOVER_EX.get(market)
    if not cfg:
        return {}
    from bot.finviz_client import _cache_write, _cached
    cache = f"naver_world_live_{market}.json"
    c = _cached(cache, ttl=600)
    if isinstance(c, dict) and c:
        return c
    out: dict = {}
    for ex, suf in cfg:
        for page in range(1, max_pages + 1):
            st = _get_stocks(f"{_BASE}/worldstock/exchange/stock/list"
                             f"?stockExchangeType={ex}&stockPriceSortType=marketValue"
                             f"&page={page}&pageSize={_PAGE_SIZE}")
            if not st:
                break
            for s in st:
                tk = _suffix_ticker(s.get("symbolCode") or s.get("reutersCode"), suf)
                if not tk:
                    continue
                row = _world_row(s)
                pr = row.get("price")
                if pr is None:
                    continue
                out[tk] = {"price": pr, "pct": row.get("pct"),
                           "name": row.get("name"), "vol": row.get("vol"),
                           "mcap": row.get("mcap")}
            if len(st) < _PAGE_SIZE:
                break
    if out:
        _cache_write(cache, out)
    return out


# 네이버 데스크탑 업종(industry) API — nationType 별 (사용자 2026-06-14 'CN/HK/JP
# 업종 네이버'). US/KR=이미 처리, TW=네이버 미지원이라 제외. enum: USA|CHN|HKG|JPN|VNM
# (VM probe 확인). 종목 객체에 reutersIndustryName(업종 한글)·koreanCodeName 보유.
# US 도 업종 endpoint 의 koreanCodeName(한글명) 수집용으로 포함 (사용자 2026-06-14
# 'US 52주 종목명 네이버 한글로'). ⚠️ US 업종 enrich 는 여전히 yfinance(사용자 스코프
# 'US 업종 아니야') — _industries_for 가 CN_A/HK/JP 만 네이버 라우팅, US 는 NAME 만.
_UPJONG_NATION = {"CN_A": "CHN", "HK": "HKG", "JP": "JPN", "US": "USA"}
_UPJONG_BASE = "https://stock.naver.com/api/foreign/market"


def _upjong_ticker(sym: str, market: str) -> str:
    """네이버 업종 symbolCode → yfinance 티커. JP +.T · HK 4자리+.HK · CN 6xx=.SS
    그외=.SZ(상하이 600/601/603/688 / 선전 000/002/300 코드대역 휴리스틱)."""
    sym = str(sym or "").strip()
    if not sym:
        return ""
    if market == "JP":
        return f"{sym}.T"
    if market == "HK":
        return f"{sym.zfill(4)}.HK"
    if market == "CN_A":
        return f"{sym}.SS" if sym[:1] == "6" else f"{sym}.SZ"
    return sym


# ── 해외 업종 → 종목 구성(2026-11-11 — 옛 `foreign/market/{nat}/upjong/{code}/list` 404) ──
# VM 4차 실측 청크: 업종 목록 = `rankings/v2/foreign/{nat}/sectors`(✅ 114~136개), 종목 =
# `"/api/stockSecurity/sectors/v2/foreign/".concat(nationType,"/").concat(sectorCode,"/items?")`
# + sortType·sortDirection·cursor·size·includeOverMarket. **행의 칸 이름은 아직 못 쟀다** —
# 그래서 후보 칸 이름으로 읽고, 못 읽으면 표본을 사유에 실어 `--check` 가 찍는다(#165·#82).
# 업종맵·거래량맵·한글명맵 셋이 같은 재료를 쓰므로 한 곳에서 받는다(#38).
_SECTORS_ITEMS = "https://stock.naver.com/api/stockSecurity/sectors/v2/foreign/{nat}/{code}/items"
_SECTOR_CODE_KEYS = ("sectorCode", "industryCode", "code", "sectorId", "industryId", "id", "no")
_ITEM_SYMBOL_KEYS = ("symbolCode", "reutersCode", "itemCode", "stockCode", "code", "ticker")
_ITEM_KNAME_KEYS = ("koreanCodeName", "stockName", "itemName", "name", "koreanName")
_ITEM_PAGES = 3                  # 업종당 최대 3쪽(100×3) — 옛 판 pageSize 300 과 같은 폭
_ITEMS_MIN = 50                  # 시장 전체 종목 하한 — 몇 개만 읽힌 것을 맵으로 굽지 않는다
# 2026-11-11 VM 실측: 이 가족의 허용값은 changeRate|tradingVolume|tradingValue|marketCap
# (worldstock 의 marketValue 는 400). 원천이 바꾸면 400 이 적어 보낸 허용값으로 다시 묻는다.
_ITEM_SORT = "marketCap"


def _num(v):
    try:
        return float(str(v).replace(",", "")) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _sort_retry(sent: str, allowed: list, current: str) -> tuple:
    """(다시 물을지, 쓸 정렬값) — 판정은 **이 요청이 보낸 값**으로(순수).

    업종들은 병렬로 묻는다 — 다른 업종이 이미 허용값을 배워 공유값을 바꿨어도 이 업종은
    옛 값으로 거절당했으므로 다시 물어야 한다. 공유값으로 재면 그 업종만 빈손이 된다."""
    if not allowed or sent in allowed:
        return False, current
    if current not in allowed:
        current = next((a for a in allowed if "market" in a.lower()), allowed[0])
    return True, current


def world_sector_items(market: str) -> tuple:
    """([(업종명, 종목행)], 사유) — 새 랭킹·업종 가족으로 해외 시장의 업종 구성을 받는다."""
    from bot import naver_sector_client as _nsc
    nat = _UPJONG_NATION.get(market)
    if not nat:
        return [], ""
    sec_url = _nsc._RANK_V2 + "foreign/" + nat + _INTL_SECTORS_TAIL
    raw, why = _nsc.rank_v2_rows(sec_url)
    if not raw:
        return [], f"업종 목록을 못 받았습니다 — {why or '빈 응답'}"
    secs = []
    for r in raw:
        if not isinstance(r, dict):
            continue
        name = _nsc._first_of(r, _nsc._UPJONG_NAME_KEYS)
        code = _nsc._first_of(r, _SECTOR_CODE_KEYS)
        if name and code not in (None, ""):
            secs.append((str(name), str(code)))
    if not secs:
        return [], ("업종 행에서 이름·코드 칸을 못 읽었습니다 — 표본 "
                    + _nd.body_sample(raw[:1], 300))
    sort_box = {"v": _ITEM_SORT}

    def _items(sec):
        name, code = sec
        url = _SECTORS_ITEMS.format(nat=nat, code=code)
        got, cur, w = [], None, ""
        for _ in range(_ITEM_PAGES):
            params = {"sortType": sort_box["v"], "size": 100}
            if cur:
                params["cursor"] = cur
            body, w = _nsc._get2_json(url, params=params)
            if body is None and _nd.status_from(w or "") == 400:
                retry, sort_box["v"] = _sort_retry(params["sortType"],
                                                   _nsc.enum_values(w), sort_box["v"])
                if retry:
                    continue                       # 원천이 적어 보낸 허용값으로 다시
            if not isinstance(body, dict) or not isinstance(body.get("items"), list):
                if isinstance(body, list):
                    got.extend(body)
                break
            got.extend(body["items"])
            cur = body.get("cursor")
            if not body.get("hasNext") or not cur:
                break
        return [(name, it) for it in got if isinstance(it, dict)], w

    pairs, fails = [], 0
    for res in map_bounded(_items, secs):
        if not res:
            fails += 1
            continue
        rows, _w = res
        pairs.extend(rows)
    mapped = sum(1 for _n, it in pairs
                 if _upjong_ticker(_nsc._first_of(it, _ITEM_SYMBOL_KEYS), market))
    if mapped < _ITEMS_MIN:
        smp = _nd.body_sample([it for _n, it in pairs[:1]], 300) if pairs else "종목 0행"
        return [], (f"업종 {len(secs)}개 · 종목 {len(pairs)}행 중 티커로 읽힌 것 {mapped}개"
                    f"(하한 {_ITEMS_MIN}) · 표본 {smp}")
    return pairs, (f"업종 {len(secs)}개 중 {fails}개 실패" if fails else "")


def world_sector_probe(market: str) -> list:
    """`--check --fetch` 용 — 업종 하나만 물어 종목 행의 칸 이름을 찍는다(읽기만, 2요청)."""
    from bot import naver_sector_client as _nsc
    nat = _UPJONG_NATION.get(market)
    raw, why = _nsc.rank_v2_rows(_nsc._RANK_V2 + "foreign/" + nat + _INTL_SECTORS_TAIL)
    if not raw:
        return [f"업종 목록 못 받음 — {why}"]
    r0 = raw[0] if isinstance(raw[0], dict) else {}
    name, code = _nsc._first_of(r0, _nsc._UPJONG_NAME_KEYS), _nsc._first_of(r0, _SECTOR_CODE_KEYS)
    out = [f"업종 {len(raw)}개 · 첫 행 이름={name!r} · 코드={code!r} · 칸 {sorted(r0)[:20]}"]
    if code in (None, ""):
        return out + ["업종 코드 칸을 못 찾았습니다 — 위 칸 목록에서 코드 칸 이름을 알려 주십시오"]
    url = _SECTORS_ITEMS.format(nat=nat, code=code)
    body, w = _nsc._get2_json(url, params={"sortType": _ITEM_SORT, "size": 5})
    if body is None and _nd.status_from(w or "") == 400:      # 제품과 같은 재시도(#35)
        retry, srt = _sort_retry(_ITEM_SORT, _nsc.enum_values(w), _ITEM_SORT)
        if retry:
            out.append(f"정렬 {_ITEM_SORT!r} 거절 → 원천이 적은 허용값 {srt!r} 로 다시 묻습니다")
            body, w = _nsc._get2_json(url, params={"sortType": srt, "size": 5})
    items = (body.get("items") if isinstance(body, dict) else body) or []
    if not items:
        return out + [f"종목 0행 — {w or _nd.body_sample(body, 300)}"]
    it = items[0] if isinstance(items[0], dict) else {}
    sym = _nsc._first_of(it, _ITEM_SYMBOL_KEYS)
    out.append(f"종목 {len(items)}행 · 첫 행 심볼={sym!r} → 티커 {_upjong_ticker(sym, market)!r}"
               f" · 한글명={_nsc._first_of(it, _ITEM_KNAME_KEYS)!r} · 칸 {sorted(it)[:25]}")
    return out


def world_industry_map(market: str, per_industry: int = 300) -> dict:   # 300: 소형주 무버
    """{yfinance 티커 → 업종명(한글)} — 네이버 해외 업종 구성(사용자 2026-06-14). 업종은
    안정적 → 7d 디스크 캐시. graceful·429 면역. yfinance _fetch_industries 의 비-US 대체
    — yfinance .info 가 CN A주/소형주 업종을 자주 비워 '업종 —' 이던 것 해소.
    2026-11-11: 옛 `foreign/market/{nat}/upjong` 이 404 → `world_sector_items`(새 가족)."""
    nat = _UPJONG_NATION.get(market)
    if not nat:
        return {}
    from bot.finviz_client import _cache_write, _cached, naver_paused
    cache = f"naver_industry_kr_{market}.json"   # _kr: 2026-06-15 한글 전환(옛 영문 캐시 폐기)
    cached = _cached(cache, ttl=7 * 86400)
    if isinstance(cached, dict) and cached:
        return cached
    if naver_paused():           # NAVER_PAUSE → 캐시만(fetch skip)
        return cached if isinstance(cached, dict) else {}
    pairs, why = world_sector_items(market)
    if why:
        log.warning("naver 해외 업종맵(%s): %s", market, why)
    from bot import naver_sector_client as _nsc
    out: dict = {}
    names: dict = {}      # {티커→한글명} 동반 캐시 (US 52주 한글명 등)
    counts: dict = {}
    for ind, s in pairs:
        tk = _upjong_ticker(_nsc._first_of(s, _ITEM_SYMBOL_KEYS), market)
        if not tk:
            continue
        if counts.get(ind, 0) >= per_industry:
            continue
        counts[ind] = counts.get(ind, 0) + 1
        out.setdefault(tk, ind)
        nm = _nsc._first_of(s, _ITEM_KNAME_KEYS)
        if nm and _HANGUL_RE.search(str(nm)):
            names.setdefault(tk, str(nm))
    # 업종명 한글 유지 (사용자 2026-06-15 '일본·중국·홍콩도 대만처럼 한글로')
    # — 네이버 reutersIndustryName 이 이미 한글. 2026-06-14 '모두 영문' 번역
    # 단계 폐기 (대만 _SECTOR_KR 한글 표기와 일관).
    if out:
        _cache_write(cache, out)
    if names:
        _cache_write(f"naver_upjong_name_{market}.json", names)
    return out


_UPJONG_NAME_BUILDING: set = set()
_UPJONG_NAME_LOCK = threading.Lock()


def world_upjong_name(market: str) -> dict:
    """{yfinance 티커 → koreanCodeName(한글명)} — 업종 endpoint 빌드 시 동반 캐시(7d).
    US 52주 한글 종목명 등(사용자 2026-06-14 'US 52주 네이버 한글로'). **렌더 블로킹
    안 함** — 캐시 없으면 백그라운드 빌드(60 업종 fetch ~12s) 1회 kick 후 이번엔 빈
    {} 반환(호출부 영문 폴백), 다음 방문부터 한글. graceful·429 면역."""
    if market not in _UPJONG_NATION:
        return {}
    from bot.finviz_client import _cached
    c = _cached(f"naver_upjong_name_{market}.json", ttl=7 * 86400)
    if isinstance(c, dict) and c:
        return c
    with _UPJONG_NAME_LOCK:
        if market in _UPJONG_NAME_BUILDING:
            return {}
        _UPJONG_NAME_BUILDING.add(market)

    def _build() -> None:
        try:
            world_industry_map(market)        # name 캐시도 함께 기록
        except Exception:
            pass
        finally:
            with _UPJONG_NAME_LOCK:
                _UPJONG_NAME_BUILDING.discard(market)
    threading.Thread(target=_build, daemon=True,
                     name=f"upjong-name-{market}").start()
    return {}


def _build_quote_map(market: str) -> None:
    """네이버 해외 업종 구성 → {티커→{vol,value,mcap}} 거래량·거래대금·시총(억) 캐시."""
    if not _UPJONG_NATION.get(market):
        return
    from bot.finviz_client import _cache_write, naver_paused
    if naver_paused():           # NAVER_PAUSE → fetch skip(기존 캐시 유지)
        return
    from bot import naver_sector_client as _nsc
    pairs, why = world_sector_items(market)
    if why:
        log.warning("naver 해외 시세맵(%s): %s", market, why)
    out: dict = {}
    for _ind, s in pairs:
        tk = _upjong_ticker(_nsc._first_of(s, _ITEM_SYMBOL_KEYS), market)
        if not tk or tk in out:
            continue
        vol = _num(_nsc._first_of(s, ("accumulatedTradingVolume", "tradingVolume", "volume")))
        tv = _num(_nsc._first_of(s, ("accumulatedTradingValue", "tradingValue")))
        mv = _num(_nsc._first_of(s, ("marketValue", "marketCap")))
        rec = {"vol": int(vol) if vol else None,
               "value": round(tv / 1e8, 2) if tv else None,
               "mcap": round(mv / 1e8, 2) if mv else None}
        if any(v is not None for v in rec.values()):
            out[tk] = rec
    if out:
        _cache_write(f"naver_quote_{market}.json", out)


_KOR_NAME_BUILDING: set = set()
_KOR_NAME_LOCK = threading.Lock()
_HANGUL_RE = re.compile(r"[가-힣]")


def korean_name_map(market: str) -> dict:
    """{yfinance 티커 → 한글 종목명} — **두 원천 병합**(사용자 2026-08-18
    "다가오는 실적 미국종목, 한글화 안된것들 최대한").

    업종 endpoint(`world_upjong_name`)는 업종별 상위 300종목까지라 소형주가
    빠진다(ABHBY·ACRG·ARMP 처럼 티커만 뜨던 행). worldstock 목록
    (`world_name_map`, 시장당 ~2000종목)을 얹어 커버리지를 넓힌다.

    ⚠️ **한글이 든 이름만 받는다.** worldstock 이 시장에 따라 영문명을 줄 수
    있는데, 그걸 그대로 쓰면 '한글명' 자리에 영문이 들어가 되레 헷갈린다 —
    필터가 있으니 원천이 영문이면 조용히 아무것도 안 바뀐다(추측 배선 금지).

    렌더 블로킹 안 함: 캐시가 없으면 지금 있는 것(업종 맵)만 주고 병합은
    백그라운드 1회. 다음 방문부터 넓어진 맵. 7d 캐시·graceful."""
    from bot.finviz_client import _cache_write, _cached
    cache = f"naver_kor_names_{market}.json"
    c = _cached(cache, ttl=7 * 86400)
    if isinstance(c, dict) and c:
        return c
    base = {k: v for k, v in (world_upjong_name(market) or {}).items()
            if _HANGUL_RE.search(str(v))}
    with _KOR_NAME_LOCK:
        if market in _KOR_NAME_BUILDING:
            return base
        _KOR_NAME_BUILDING.add(market)

    def _build() -> None:
        try:
            merged = {k: v for k, v in (world_name_map(market) or {}).items()
                      if _HANGUL_RE.search(str(v))}
            # 업종 맵 우선(koreanCodeName 이 정식 한글명) — worldstock 은 보충.
            merged.update({k: v for k, v in (world_upjong_name(market) or {}).items()
                           if _HANGUL_RE.search(str(v))})
            if merged:
                _cache_write(cache, merged)
                log.info("naver: %s 한글명 %d개(업종+worldstock 병합)",
                         market, len(merged))
        except Exception as exc:                       # noqa: BLE001
            log.info("naver: %s 한글명 병합 실패: %s", market, exc)
        finally:
            with _KOR_NAME_LOCK:
                _KOR_NAME_BUILDING.discard(market)
    threading.Thread(target=_build, daemon=True,
                     name=f"kor-name-{market}").start()
    return base


def world_quote_map(market: str) -> dict:
    """{yfinance 티커 → {vol, value(억), mcap(억)}} — 네이버 업종 endpoint 의
    거래량·거래대금·시총. US 52주 거래량/거래대금/시총을 네이버로(사용자
    2026-06-14 '미국 거래량 다 네이버' + 2026-06-16 시총도 네이버 무료로).
    intraday → 30분 캐시·SWR(렌더 블로킹 안 함, 캐시 없으면 백그라운드 빌드 후 빈
    {} → Finviz 폴백, 다음 방문부터 네이버)."""
    if market not in _UPJONG_NATION:
        return {}
    from bot.finviz_client import _cached
    c = _cached(f"naver_quote_{market}.json", ttl=1800)
    if isinstance(c, dict) and c:
        return c
    key = f"quote:{market}"
    with _UPJONG_NAME_LOCK:
        if key in _UPJONG_NAME_BUILDING:
            return {}
        _UPJONG_NAME_BUILDING.add(key)

    def _build() -> None:
        try:
            _build_quote_map(market)
        except Exception:
            pass
        finally:
            with _UPJONG_NAME_LOCK:
                _UPJONG_NAME_BUILDING.discard(key)
    threading.Thread(target=_build, daemon=True, name=f"upjong-quote-{market}").start()
    return {}


# ── 해외 업종: 랭킹 v2 가족(2026-11-11 — 옛 `foreign/market/{nat}/upjong/list` 가 404) ──
# 국내는 `rankings/v2/domestic/industries` 로 옮겨 갔다(VM 실측). 해외의 지역 조각은
# **아직 재지 못했다** — 그래서 그 나라만 가리키는 후보만 실호출로 묻고(여러 나라를
# 뭉친 `foreign` 류는 묻지 않는다 — 200 이 와도 어느 나라인지 못 가른다, #165),
# 원천이 400 에 허용값을 적어 보내면 그중 이 나라의 것으로 다시 묻는다. 채택은
# 업종이 하한만큼 숫자로 읽힐 때만이고, 시도 기록을 메모에 남겨 `--check` 가 찍는다.
_INTL_RANK_ALIASES = {
    "US": ("USA", "usa", "us", "america"),
    "JP": ("JPN", "jpn", "jp", "japan"),
    "HK": ("HKG", "hkg", "hk", "hongkong"),
    "CN_A": ("CHN", "chn", "cn", "china"),
}
_INTL_RANK_MIN = 20              # 업종 수 하한 — 첫 쪽만 온 것을 전 업종으로 쓰지 않는다
_INTL_RANK_COOLDOWN = 6 * 3600   # 못 찾았으면 6시간 뒤 다시(30초마다 두드리지 않는다)
_INTL_RANK_TRIES = 8


# 해외 업종 화면이 실제로 부르는 주소는 아직 재지 못했다(VM 2026-11-11: 랭킹 v2 의
# `USA`·`usa`·`us` 와 옛 `foreign/market/{nat}/upjong/list` 가 전부 404). 추측을 늘리지
# 않고 **원천에 묻는다**(#338·#340). 같은 날 2차 실측: 해외 **홈** 청크엔 실시간 시세
# 경로만 있었다 — 업종 화면의 주소는 그 화면의 라우트 청크에 있다. 그래서 홈의 코드에서
# '업종' 화면 경로(링크 리터럴)를 찾아 **그 화면을 한 단계 따라가** 읽는다.
# 페이지 목록은 청크를 얻을 입구일 뿐이라 틀려도 '못 받음' 으로 찍힐 뿐이다.
_INTL_PROBE_PAGES = ("https://finance.naver.com/world/",
                     "https://m.stock.naver.com/worldstock/",
                     "https://stock.naver.com/")
_INTL_HOSTS = ("https://stock.naver.com", "https://m.stock.naver.com")
_INTL_WORDS = ("industr", "upjong", "sector")
_ROUTE_LIT = re.compile(
    r'["\'`](/(?!api/|_next/)[A-Za-z0-9_\-\[\]{}$/]*(?:industr|upjong|sector)'
    r'[A-Za-z0-9_\-\[\]{}$/]*)["\'`]', re.I)
_PROBE_CHUNKS = 40
_PROBE_BYTES = 6_000_000
_PROBE_FOLLOW = 8
_NATION_SEG = re.compile(r"/(usa|chn|hkg|jpn|vnm)(?:/|$)", re.I)


def _route_rank(route: str) -> int:
    """따라갈 순서 — 나라 + 업종 화면이 먼저(VM 2026-11-11 3차: 이름순으로 따라가
    `/briefing/sector/…` 를 먼저 읽고 상한에 걸려 정작 업종 화면을 못 읽었다)."""
    low = route.lower()
    if "industr" in low and _NATION_SEG.search(route):
        return 0
    if "industr" in low:
        return 1
    return 2


def _scan_page(page: str, fetch) -> tuple:
    """(API 경로 set, 라우트 리터럴 set, '업종' 낱말 주변 원문 list, 사유)."""
    from bot import naver_spa_discover as _disc
    html, why = fetch(page)
    if not html:
        return set(), set(), [], {}, (why or "페이지를 받지 못했습니다")
    apis = set(_disc.api_paths(html))
    routes = set(_ROUTE_LIT.findall(html))
    ctx: list = []
    cctx: dict = {}
    used = 0
    urls = _disc.chunk_urls(html, page, prefer="page")
    for u in urls[:_PROBE_CHUNKS]:
        js, _jw = fetch(u)
        if not js:
            continue
        used += len(js)
        apis.update(_disc.api_paths(js))
        for lit, snips in _disc.literal_contexts(js, before=160).items():
            have = cctx.setdefault(lit, [])
            have.extend(snips[:max(0, 2 - len(have))])
        routes.update(_ROUTE_LIT.findall(js))
        low = js.lower()
        for w in _INTL_WORDS:
            i = low.find(w)
            while i >= 0 and len(ctx) < 8:
                if "api" in low[max(0, i - 200): i + 200]:
                    ctx.append(js[max(0, i - 160): i + 160].replace("\n", " "))
                    break
                i = low.find(w, i + 1)
        if used >= _PROBE_BYTES:
            break
    return apis, routes, ctx, cctx, (f"청크 {len(urls)}개 중 일부" if urls else "청크 0개")


def intl_route_probe_lines(fetch) -> list:
    """`--check --fetch` 용 진단 줄 — `fetch(url) -> (본문|None, 사유)` 주입(#336).

    ① 옛 `foreign/market/{nat}/upjong/list` 의 지금 답(나라별) ② 입구 페이지와 그
    코드가 가리키는 '업종' 화면(한 단계)의 API 경로·라우트·주변 원문. 읽기만 한다
    (메모를 쓰지 않는다, #264)."""
    out = []
    for mk, nat in _UPJONG_NATION.items():
        u = f"{_UPJONG_BASE}/{nat}/upjong/list"
        body, why = fetch(u)
        out.append(f"   옛 주소 [{mk}] {u} — "
                   + (f"응답 {len(body):,}B · 앞: {body[:120]!r}" if body
                      else (why or "응답 없음")))
    routes_all: set = set()
    seen_pages: set = set()

    def _report(page, apis, routes, ctx, cctx, why, tag):
        hit = sorted(p for p in apis if any(w in p.lower() for w in _INTL_WORDS))
        out.append(f"   {tag} [{page}] — API 경로 {len(apis)}개 · 업종 낱말 {len(hit)}개 · "
                   f"업종 화면 경로 {len(routes)}개" + ("" if apis or routes else f" · {why}"))
        # 따라간 업종 화면은 API 이름에 '업종' 낱말이 없을 수 있다 — 전부 보이고,
        # 접두만 리터럴인 경로는 이어 붙이는 원문까지 싣는다(#165 우리가 채우지 않는다).
        show = sorted(apis) if tag == "따라감" else hit
        for p in show[:40]:
            out.append(f"     · API {p}")
        if tag == "따라감":
            for lit in sorted(cctx)[:10]:
                for sn in cctx[lit][:2]:
                    out.append(f"     · 접두 {lit} 원문 {sn!r}")
        else:
            for r in sorted(routes, key=lambda r: (_route_rank(r), r))[:20]:
                out.append(f"     · 화면 {r}")
        for c in ctx[:6]:
            out.append(f"     · 원문 {c!r}")

    for page in _INTL_PROBE_PAGES:
        seen_pages.add(page)
        apis, routes, ctx, cctx, why = _scan_page(page, fetch)
        routes_all |= routes
        _report(page, apis, routes, ctx, cctx, why, "입구")
    follow = []
    for r in sorted(routes_all, key=lambda r: (_route_rank(r), r)):
        if any(ch in r for ch in "[{$"):
            continue                       # 구멍 있는 템플릿은 못 따라간다(사람이 본다)
        for h in _INTL_HOSTS:
            u = h + r
            if u not in seen_pages:
                follow.append(u)
    if not follow:
        out.append("   업종 화면 경로를 입구 코드에서 찾지 못해 따라가지 않았습니다")
    for u in follow[:_PROBE_FOLLOW]:
        seen_pages.add(u)
        apis, routes, ctx, cctx, why = _scan_page(u, fetch)
        _report(u, apis, routes, ctx, cctx, why, "따라감")
    if len(follow) > _PROBE_FOLLOW:
        out.append(f"   (따라갈 화면 {len(follow)}개 중 {_PROBE_FOLLOW}개만 읽었습니다)")
    return out


# VM 4차 실측(2026-11-11): 해외 업종 화면(`/market/stock/global/industry/{chn…}`)의 청크가
# `"/api/stockSecurity/rankings/v2/foreign/".concat(t,"/sectors?")` + `sortType`(기본
# "changeRate")·`size`·`period`·`cursor` 로 묻는다. `t` 는 nationType — 같은 청크가
# `"CHN"===t||"HKG"===t` 로 비교한다(대문자 3자). 옛 추측(`v2/{나라}/industries`)은 전부 404.
_INTL_SECTORS_TAIL = "/sectors?sortType=changeRate"


def intl_rank_memo(market: str) -> str:
    # 이름에 판을 싣는다 — 옛 판(추측 주소 3개가 404)이 남긴 6시간 냉각 메모가 새 주소를
    # 막지 않게(#21b 캐시가 fix 를 가린다).
    return f"naver_intl_rank_v2_{market}.json"


def _intl_rank_v2(market: str) -> tuple:
    """(업종 행 [{name, pct}], 사유) — 검증된 주소 메모 우선, 없으면 후보를 실호출."""
    from bot import naver_sector_client as _nsc
    from bot import naver_diag as _nd
    from bot.finviz_client import _CACHE_DIR, _cache_write, _cached
    aliases = _INTL_RANK_ALIASES.get(market) or ()
    if not aliases:
        return [], ""
    key = intl_rank_memo(market)
    memo = _cached(key, ttl=30 * 86400)
    memo = memo if isinstance(memo, dict) else {}

    def _read(url: str) -> tuple:
        raw, why = _nsc.rank_v2_rows(url)
        if raw is None:
            return [], why
        rows = _nsc.parse_upjong_json(raw)
        if len(rows) < _INTL_RANK_MIN:
            return [], (f"{len(raw)}행 중 {len(rows)}개만 업종으로 읽힘(하한 {_INTL_RANK_MIN})"
                        f" · 표본 {_nd.body_sample(raw[:1], 200)}")
        return rows, ""

    if memo.get("url"):
        rows, why = _read(memo["url"])
        if rows:
            return rows, ""
    else:
        try:
            age = time.time() - (_CACHE_DIR / key).stat().st_mtime
        except OSError:
            age = None
        if age is not None and age < _INTL_RANK_COOLDOWN and memo.get("tried"):
            return [], "랭킹 v2 해외 주소를 아직 못 찾았습니다(6시간마다 다시 탐색)"
    try:
        from bot.finviz_client import naver_paused
        if naver_paused():
            return [], ""                 # 안 물어본 것을 '못 찾음' 으로 굳히지 않는다(#79)
    except Exception:                                          # noqa: BLE001
        pass
    low = {a.lower() for a in aliases}
    queue = [_nsc._RANK_V2 + "foreign/" + aliases[0] + _INTL_SECTORS_TAIL]
    seen, tried, url, got = set(queue), [], "", []
    while queue and len(tried) < _INTL_RANK_TRIES:
        cand = queue.pop(0)
        rows, why = _read(cand)
        tried.append(f"{cand} — {'✅ %d개' % len(rows) if rows else (why or '0건')}")
        if rows:
            url, got = cand, rows
            break
        for c in _nsc.enum_swap(cand, why, lambda v: v.lower() in low):
            if c not in seen:
                seen.add(c)
                queue.insert(0, c)
    _cache_write(key, {"url": url, "tried": tried, "at": time.time()})
    log.warning("naver 해외 업종 랭킹 v2 탐색(%s) — 검증됨=%s · 시도=%s",
                market, url or "없음", tried[:3])
    return got, ("" if got else "랭킹 v2 해외 주소를 아직 못 찾았습니다(6시간마다 다시 탐색)")


def fetch_intl_sector_movers_naver(market: str, top_n: int = 10) -> dict:
    """{up:[{name,pct}], down:[...], ts, source} — 네이버 업종별 등락(시총가중 평균)
    Top/Bottom (CN/HK/JP, 사용자 2026-06-14 '업종등락 네이버'). 전 업종 순회·각
    업종 상위 종목(시총순 20) 시총가중 등락 → 랭킹. ETF 업종 제외. **장중 30초 디스크
    캐시**(사용자 2026-06-15 '네이버 다 실시간'·session-aware 라 장 밖 0). graceful·
    429 면역 — 실패 시 빈(호출부 ETF 합성 폴백)."""
    nat = _UPJONG_NATION.get(market)
    if not nat:
        return {"up": [], "down": [], "ts": "", "source": ""}
    from bot.finviz_client import (_CACHE_DIR, _cache_write, _cached,
                                   _now_label, _session_fresh)
    cache = f"naver_sector_movers_kr_{market}.json"   # _kr: 2026-06-15 한글 전환(옛 영문 캐시 폐기)
    # 세션-인지(사용자 2026-06-15 '업종 30초'): 장중 30초 / 장 밖엔 마지막 산출본이면
    # 재fetch 0(평면 5분이 장 밖·주말에도 재fetch 하던 낭비 제거). 무버·신고저와 통일.
    stale = _cached(cache, ttl=86400)
    if isinstance(stale, dict) and (stale.get("up") or stale.get("down")):
        try:
            _mt = (_CACHE_DIR / cache).stat().st_mtime
        except OSError:
            _mt = 0.0
        if _session_fresh(market, _mt, 30):   # 30초(사용자 2026-06-15 '업종 30초')
            return stale
    import requests
    from bot import naver_diag as _nd
    # 랭킹 v2 가 답하면 그걸 쓴다 — 원천이 업종 등락률을 직접 준다(시총가중을 우리가
    # 다시 만들지 않는다). 못 받으면 옛 경로로 내려가고 사유를 같이 싣는다(#136).
    v2_rows, v2_why = [], ""
    try:
        v2_rows, v2_why = _intl_rank_v2(market)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("naver 해외 업종 랭킹 v2 (%s): %s", market, exc)
    if v2_rows:
        rows2 = sorted(v2_rows, key=lambda r: r["pct"], reverse=True)
        out = {"up": [{"name": r["name"], "pct": round(r["pct"], 2)}
                      for r in rows2 if r["pct"] > 0][:top_n],
               "down": [{"name": r["name"], "pct": round(r["pct"], 2)}
                        for r in reversed(rows2) if r["pct"] < 0][:top_n],
               "ts": _now_label(), "source": "네이버 업종(랭킹)"}
        _cache_write(cache, out)
        return out
    # 실패 갈래를 **사유로 싣는다** — 옛 판은 404·차단·모양 변경이 전부 같은 빈
    # dict 라 호출부가 "왜 폴백했나" 를 말할 수 없었다(#82·#43).
    try:
        resp = requests.get(f"{_UPJONG_BASE}/{nat}/upjong/list", headers=_H, timeout=12)
        if resp.status_code != 200:
            try:
                body = resp.json()
            except Exception:                                  # noqa: BLE001
                body = None
            return {"up": [], "down": [], "ts": "", "source": "",
                    "reason": _nd.http_reason(resp.status_code,
                                              len(resp.content or b""), body=body)}
        codes = resp.json()
    except Exception as exc:
        log.warning("naver 업종등락 list (%s): %s", market, exc)
        return {"up": [], "down": [], "ts": "", "source": "",
                "reason": _nd.http_reason(None, exc=exc)}
    if not isinstance(codes, list):
        return {"up": [], "down": [], "ts": "", "source": "",
                "reason": _nd.shape_reason("업종 목록", codes)}
    rows: list = []
    for ic in codes:
        if not isinstance(ic, dict):
            continue
        code, name = ic.get("code"), ic.get("industryGroupKor")
        if not code or not name or "ETF" in name:
            continue
        try:
            r = requests.get(f"{_UPJONG_BASE}/{nat}/upjong/{code}/list"
                             f"?orderType=marketValue&startIdx=0&pageSize=20",
                             headers=_H, timeout=8)
            st = r.json() if r.status_code == 200 else None
        except Exception:
            st = None
        if not isinstance(st, list) or not st:
            continue
        num = den = 0.0
        for s in st:
            if not isinstance(s, dict):
                continue
            try:
                mc = float(s.get("marketValue") or 0)
                pct = abs(float(s.get("fluctuationsRatio") or 0))
            except (TypeError, ValueError):
                continue
            # 부호 = fluctuationsType 우선(_signed_pct·랭킹과 동일 표준), 폴백
            # compareToPreviousPrice (사용자 2026-06-16 T3 방어). 옛 코드는 후자
            # 단독이라, upjong 객체가 fluctuationsType 만 주면 ft="" → 전 업종 +부호
            # → '하락 업종' 칸이 비는 버그 위험. 두 필드 다 검사해 무위험.
            ft = str(s.get("fluctuationsType") or s.get("compareToPreviousPrice") or "")
            if "FALL" in ft or "LOWER" in ft:
                pct = -pct
            if mc > 0:
                num += mc * pct
                den += mc
        if den > 0:
            rows.append({"name": name, "pct": round(num / den, 2)})
    if not rows:
        return {"up": [], "down": [], "ts": "", "source": "",
                "reason": f"업종 {len(codes)}개를 받았지만 업종별 종목 등락을 한 건도 못 읽었습니다"}
    # 업종명 한글 유지 (사용자 2026-06-15 '일본·중국·홍콩도 대만처럼 한글로')
    # — name 은 industryGroupKor(네이버 한글). 2026-06-14 영문 번역 폐기.
    rows.sort(key=lambda r: r["pct"], reverse=True)
    up = [r for r in rows if r["pct"] > 0][:top_n]
    down = sorted([r for r in rows if r["pct"] < 0], key=lambda r: r["pct"])[:top_n]
    out = {"up": up, "down": down, "ts": _now_label(),
           "source": "네이버 업종(시총가중 등락)"}
    _cache_write(cache, out)
    return out


def _is_real_stock(s: dict) -> bool:
    """실종목만 — ETF/ETN/스팩 제외 (사용자 신고저 정책). stockEndType=='stock'
    + 이름에 '스팩' 없음. (52주 최고엔 ETN/레버리지 상품이 섞여 들어옴)."""
    if str(s.get("stockEndType") or "") != "stock":
        return False
    nm = str(s.get("name") or "")
    return "스팩" not in nm


def fetch_kr_highlow(limit: int = 200) -> dict:
    """KR 52주 신고가/신저가 — 네이버 전종목(한글명 native, sortType 2콜). ETF/ETN/
    스팩 제외. {high, low, ts, source}. graceful — 두 콜 모두 실패 시 high/low 빈
    (호출부가 pykrx 스캔 폴백). 시총순 정렬은 호출부(sort_by_mcap)."""
    from bot.finviz_client import _now_label
    out = {"high": [], "low": [], "ts": _now_label(),
           "source": "네이버 증권 52주 최고/최저(전종목·한글명)"}
    hi = _domestic_paged(KR_HIGHLOW_SORT, max_items=limit)
    lo = _domestic_paged(KR_HIGHLOW_LOW_SORT, max_items=limit)
    if hi:
        out["high"] = [_kr_row(s) for s in hi if _is_real_stock(s)]
    if lo:
        out["low"] = [_kr_row(s) for s in lo if _is_real_stock(s)]
    return out


def _paused_now() -> bool:
    """네이버 호출이 **우리 스위치로** 꺼져 있나 — 사유 문자열이 아니라 **상태**를
    본다(#19 소스 문자열에 기대면 문구 한 줄에 무너진다). 형제 보드와 같은
    술어를 쓴다(#38)."""
    try:
        from bot.finviz_client import naver_paused
        return bool(naver_paused())
    except Exception:                                          # noqa: BLE001
        return False


def _kr_bulk_fallback(out: dict, limit: int) -> None:
    """네이버 목록이 **한 행도** 안 오면 KRX 벌크로 채운다.

    폴백 조건은 '실패했나' 가 아니라 '요구를 충족했나' 다(#136) — 여기서는
    "급등·급락 표를 만들 행이 있나". 형제(52주 신고저)는 같은 죽은 엔드포인트를
    쓰면서도 pykrx 폴백이 있어 살아 있었고, 폴백이 없는 이 보드만 빈 화면이
    됐다(#51 비대칭이 단서 · §작업 원칙 "외부 원천 폴백은 fix 였다").

    ⚠️ 값을 채우되 **어디서 왔는지 화면이 말한다**(#43·#136·#34) — 장중에 전일
    종가 랭킹을 '네이버 급등/급락' 이라 적으면 화면이 거짓말한다. 그래서
    `source`·`asof`·`fallback` 을 싣고 렌더가 그걸 따른다.
    ⚠️ 네이버 사유를 **덮지 않는다** — 둘 다 남겨야 운영자가 어느 원천을
    고칠지 안다(#82·#292 틀린 라벨은 라벨이 없는 것보다 나쁘다).
    """
    from bot import kr_bulk_rank as _kb
    prev = out.get("reason") or ""
    if _paused_now() or prev == _nd.PAUSED:
        # ⚠️ **우리가 끈 것**은 장애가 아니다 — 안 물어본 원천을 대신해 KRX 를
        # 두드리면 일시정지의 뜻(바깥 호출을 멈춘다)이 깨지고, 화면은 이미
        # 정확한 사유를 적고 있다(#279·#345 일시정지는 실패가 아니라 판정 보류).
        return
    try:
        rows, asof, memo = _kb.kr_bulk_rows()
    except Exception as exc:                                   # noqa: BLE001
        log.warning("KR movers KRX 폴백 예외: %s", exc)
        out["reason"] = _nd.compose_reason(
            [f"KRX 폴백 예외({type(exc).__name__})"], prev)
        return
    if not rows:
        out["reason"] = _nd.compose_reason(
            [f"KRX 폴백도 비었습니다 — {memo}"], prev)
        return
    out["up"] = _kb.sort_rows(rows, "pct", desc=True, limit=limit)
    out["down"] = _kb.sort_rows(rows, "pct", desc=False, limit=limit)
    out["fallback"] = True
    out["asof"] = asof
    out["source"] = f"{_kb.SOURCE_LABEL} · {asof} 종가 기준"
    # ⚠️ 기계 상세(네이버 사유)는 **꼬리**에 둔다 — 화면이 사람 문장만 적으려면
    # 잘라 낼 자리가 하나여야 하고(`public_reason`), 감사 줄도 가장 행동 가능한
    # 것이 머리에 와야 한다(#275·#391).
    out["reason"] = _nd.compose_reason(
        ["네이버 목록을 못 받아 KRX 벌크로 대체했습니다", memo], prev)


def fetch_kr_movers(limit: int = 30) -> dict:
    """KR 급등/급락 — 네이버 domestic 상승/하락 랭킹 top (상한가 한도 필터 없이,
    사용자 2026-06-14 'KR 상한가/하한가 → 급등/급락'). JP/CN/HK 무버 형태. 한글명·
    시총·거래대금 native. ETF/ETN/스팩 제외. graceful.
    {up,down,ts,source,reason,fallback,asof}.

    `reason` 은 네이버가 **한 행도 안 줬을 때만** 실린다(부분 수신은 실패가
    아니다). 그때 KRX 벌크 폴백이 돌고, **성공해도 사유는 남는다** — 값이 보여도
    원천이 막힌 사실은 말해야 한다(#43·#41 여유로 사실을 덮지 말 것). 폴백이면
    `fallback=True` · `source`·`asof` 가 갈리므로 렌더는 그걸 따라야 한다(#136).
    """
    from bot.finviz_client import _now_label
    out = {"up": [], "down": [], "ts": _now_label(), "reason": "",
           "fallback": False, "asof": "",
           "source": "네이버 증권 급등/급락(전종목·한글명·시총·거래대금)"}
    up, why_u = _domestic_paged2(KR_MOVERS_SORT, max_items=max(limit, 50))
    dn, why_d = _domestic_paged2(KR_MOVERS_DOWN_SORT, max_items=max(limit, 50))
    if up:
        out["up"] = [_kr_row(s) for s in up if _is_real_stock(s)][:limit]
    if dn:
        out["down"] = [_kr_row(s) for s in dn if _is_real_stock(s)][:limit]
    # 화면이 빌 때만 사유를 싣고, **가장 행동 가능한** 것을 머리에 둔다
    # (#275 '먼저 찾은 것'이 아니라 · #82 처방이 갈래마다 다르다).
    # ⚠️ 갈래가 셋이다 — 못 받음(사유 있음) / 원천이 0건 / 원천은 줬는데
    # **우리 필터**가 다 걸렀다. 옛 판은 뒤 둘을 사유 `""` 로 뭉개 화면이
    # "사유 미기록 — 로그를 볼 것" 을 적었는데, 그 자리엔 로그도 안 남는다
    # (독립 리뷰 2026-09-18 M3·L6 · #82·#54 · `naver_diag` 가 `empty` 를
    # 네 갈래의 하나로 이미 이름 지어 뒀다).
    # ⚠️ 판정은 **필터 뒤**에 한다 — 앞에서 하면 원천이 준 행이 전부 걸러진
    # 날에도 사유가 비어 같은 침묵이 된다(#45 두 모집단).
    if not out["up"] and not out["down"]:
        fails = [w for w in (why_u, why_d) if w]
        if fails:
            out["reason"] = min(fails, key=_nd.reason_rank)
        elif up or dn:
            out["reason"] = (
                f"원천이 {len(up) + len(dn)}행을 줬지만 전부 ETF·ETN·스팩 등"
                "으로 걸러졌습니다 — 우리 필터(`_is_real_stock`)를 볼 것")
        else:
            out["reason"] = ("원천이 0건을 줬습니다 — 고칠 것이 없을 수 "
                             "있습니다(원천 점검 대상)")
        # 사유를 적었으면 끝이 아니다 — 사용자가 보고 싶은 것은 표다(#325
        # "사유를 갈라 적는 것으로 끝냈다 — 원한 건 표였다"). 재료가 다른
        # 저장소에 있으면 사유가 아니라 **값**을 보여 줘야 한다.
        _kr_bulk_fallback(out, limit)
    return out


def fetch_kr_upper_lower(limit: int = 200) -> dict:
    """KR 상한가/하한가 — 네이버 domestic 상승/하락 랭킹에서 fluctuationsType
    UPPER_LIMIT/LOWER_LIMIT 필터 (사용자 2026-06-13 'KR 모두 네이버'). 시총·거래대금
    ·한글명 전부 native(yfinance enrich 제거 → 429 면역). ETF/ETN/스팩 제외.
    {upper, lower, ts, source}. graceful — 실패 시 빈(호출부 폴백)."""
    from bot.finviz_client import _now_label
    out = {"upper": [], "lower": [], "ts": _now_label(),
           "source": "네이버 증권 상한가/하한가(전종목·한글명·시총·거래대금)"}
    up = _domestic_paged("up", max_items=limit)
    dn = _domestic_paged("down", max_items=limit)
    if up:
        out["upper"] = [_kr_row(s) for s in up if _is_real_stock(s)
                        and "UPPER" in str(s.get("fluctuationsType") or "")]
    if dn:
        out["lower"] = [_kr_row(s) for s in dn if _is_real_stock(s)
                        and "LOWER" in str(s.get("fluctuationsType") or "")]
    return out


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    d = fetch_kr_highlow()
    print(f"high {len(d['high'])} / low {len(d['low'])} ({d['source']})")
    for r in d["high"][:5]:
        print(" ", json.dumps(r, ensure_ascii=False))
    u = fetch_kr_upper_lower()
    print(f"upper {len(u['upper'])} / lower {len(u['lower'])}")
