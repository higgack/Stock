"""Collect a company info snapshot from yfinance for archive storage.

Called by ``archive.save_analysis`` — one extra yfinance ``.info`` call
per analysis (~0.5s, non-fatal). The snapshot powers the detail-page
header cards, company info section, and consensus card. All fields are
optional — missing data renders gracefully as "—".

KR tickers (.KS/.KQ) get additional data from DART + FSC (법인등록번호,
DART 대표자, CEO, 결산월, 공시, 임원지분, 소액주주, K-IFRS 재무).
"""

from __future__ import annotations

import contextvars
import copy
import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from bot.price_sanity import within_52w_range

log = logging.getLogger(__name__)

# ── 단기 스냅샷 캐시 (cold 상세 1장의 중복 수집 제거, 사용자 2026-06-29) ──────
# 측정: 한 종목 cold 페이지가 collect_stock_snapshot 을 2~3회 호출(core 렌더 →
# full 렌더 → /api/quote?full=1) — 각 호출이 yfinance .info + peers 8 + 시장
# enrich 를 통째로 다시 함(AAPL 14.7s, 삼성 8.2s). filing/일간 느린 데이터라 짧은
# 신선창이면 중복만 제거하고 정확성은 유지(라이브 가격/등락은 _QUOTE_JS 별도 갱신).
#
# ⚠️ 과거 실수(2026-06-15 '새 종목 아예 안됨')는 **공유 스냅샷을 여러 렌더가 동시
# in-place 변경**한 race 였다. 그래서 캐시는 **copy-on-read/write** — 저장도 사본,
# 읽기도 deepcopy 사본을 줘 호출부(_ensure_detail_enrichment 가 si 를 in-place
# 변경)가 절대 캐시 원본을 못 건드린다. 순차 core→full 모델은 그대로(병렬 안 함).
_SNAP_CACHE_TTL = 120.0
_SNAP_CACHE: dict[str, tuple[float, dict]] = {}
_SNAP_CACHE_LOCK = threading.Lock()

# 마지막 수집 실패 사유(티커별). `None` 하나로는 '야후가 빈 답' 과 '수집 중
# 예외' 가 갈리지 않아 화면이 "받지 못했습니다" 만 말했다(2026-10-29 가치평가
# 랩, #82). 성공하면 지운다.
_LAST_FAIL: dict[str, str] = {}


def last_failure(ticker: str) -> str:
    """그 티커의 마지막 수집 실패 사유(사람 말). 없으면 ""."""
    return _LAST_FAIL.get(ticker, "")


def _kr_arbiter(ticker: str) -> dict | None:
    """KR 종목의 네이버 실시간 시세 {price, mcap} — 실패하면 None(graceful).

    야후 .info 와 조정 히스토리가 크게 갈릴 때 **어느 쪽이 옳은지** 판정하는
    제3의 원천이다. 크기만으론 못 가른다 — 액면분할이면 낮은 쪽(수신가)이,
    감자·병합이면 높은 쪽(조정종가)이 맞기 때문이다."""
    if not (ticker or "").upper().endswith((".KS", ".KQ")):
        return None
    try:
        from bot.naver_quote import fetch_kr_quote
        return fetch_kr_quote(ticker)
    except Exception as exc:
        log.debug("_kr_arbiter %s: %s", ticker, exc)
        return None


# ── 실시간 시세(시장별) — 야후 .info 가 막혔을 때의 현재가·시총 원천 ─────────────
# 화면 라이브 오버레이(`dashboard.build_live_quote`)와 같은 원천을 쓴다(#38): KR=네이버
# 국내 · TW=대만거래소 · US/JP/HK/CN_A=네이버 해외. 그 밖의 접미사(.DE 등)는 `detect_market`
# 이 'US' 로 보지만 네이버 해외에 물으면 남의 종목이 올 수 있어 **묻지 않는다**(#46).
_LIVE_SRC = {"KR": "네이버 시세", "TW": "대만거래소 시세", "US": "네이버 해외 시세",
             "JP": "네이버 해외 시세", "HK": "네이버 해외 시세", "CN_A": "네이버 해외 시세", "EU": "야후 저장 시세"}
_CCY = {"KR": "KRW", "TW": "TWD", "US": "USD", "JP": "JPY", "HK": "HKD", "CN_A": "CNY"}
_KNOWN_SFX = (".KS", ".KQ", ".T", ".TW", ".TWO", ".SS", ".SZ", ".HK")
_LIVE_MAX_AGE_SEC = 300


def _live_market(ticker: str) -> str:
    """실시간 시세를 물을 수 있는 시장이면 그 코드, 아니면 ""(순수)."""
    t = (ticker or "").strip().upper()
    from bot.eu_universe import is_eu
    if is_eu(t):
        return "EU"               # 대형주는 30분마다 받아 둔 야후 일봉이 있다(목록 밖이면 못 받은 것으로 끝난다)
    if "." in t and not t.endswith(_KNOWN_SFX):
        return ""
    if t.endswith(".BJ"):
        return ""                 # 베이징 거래소는 네이버 해외 코드를 재 본 적이 없다(live_pct 와 같은 판단)
    from bot.market import detect_market
    return detect_market(t)


def live_quote(ticker: str) -> dict | None:
    """시장별 실시간 시세 {price, pct, mcap, name, ts, src}. 못 받으면 None(graceful)."""
    mkt = _live_market(ticker)
    if not mkt:
        return None
    try:
        if mkt == "KR":
            q = _kr_arbiter(ticker)
        elif mkt == "TW":
            from bot.tw_quote import fetch_tw_quote
            q = fetch_tw_quote(ticker)
        elif mkt == "EU":
            from bot.eu_universe import quote
            q = quote(ticker)
        else:
            from bot.world_quote import fetch_world_quote
            q = fetch_world_quote(ticker)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("live_quote %s: %s", ticker, exc)
        return None
    if not q or not q.get("price"):
        return None
    # 원천 모듈은 SWR 이라 새 조회가 실패하면 **옛 성공값**을 그대로 돌려준다 — 그 값을
    # '실시간 현재가' 로 저장분 위에 얹으면 몇 시간 전 가격이 현재가가 된다(#163). 받은
    # 시각이 찍혀 있으면 나이를 재서 오래된 것은 버린다(스탬프가 없는 원천은 잴 수 없어 받는다).
    fa = q.get("_fetched_at")
    if isinstance(fa, (int, float)) and time.time() - fa > _LIVE_MAX_AGE_SEC:
        log.info("live_quote %s: 원천이 %.0f초 전 값을 돌려줌 — 실시간으로 쓰지 않음",
                 ticker, time.time() - fa)
        return None
    return dict(q, src=_LIVE_SRC[mkt], market=mkt)


def _eu_cur(ticker: str) -> str:
    from bot.eu_universe import cur_of
    return cur_of(ticker)


def naver_info_fallback(ticker: str) -> dict | None:
    """야후 .info 가 비거나 실패한 종목의 대체 info — 시장별 실시간 시세(+KR 상장주식수).

    야후 .info 와 **같은 키**로 돌려줘 스냅샷 본 경로가 그대로 읽는다. 원천이
    주지 않는 것은 지어내지 않는다 — quoteType 은 원천이 안 주므로 ""(주식/
    ETF 를 추측하지 않는다, #165). 시세를 못 받으면 None.
    2026-12-21 해외까지 넓혔다(사용자 "야후는 다른 방법이 없을까? 자주 이런것 같아")."""
    q = live_quote(ticker)
    if not q:
        return None
    mkt = q["market"]
    info: dict = {"quoteType": "", "currency": _eu_cur(ticker) if mkt == "EU" else _CCY.get(mkt, ""),
                  "currentPrice": float(q["price"]), "_live_src": q["src"]}
    if q.get("name"):
        info["longName"] = q["name"]
    if q.get("mcap"):
        info["marketCap"] = float(q["mcap"])
    if q.get("ts"):
        info["_naver_ts"] = str(q["ts"])
    if mkt == "KR":
        try:
            from bot.naver_finance_client import get_naver_valuation
            nv = get_naver_valuation(ticker) or {}
        except Exception as exc:
            log.debug("naver_info_fallback %s valuation: %s", ticker, exc)
            nv = {}
        if nv.get("shares"):
            info["sharesOutstanding"] = int(nv["shares"])
    return info


# ── 야후 .info 디스크 캐시 (사용자 2026-12-21 — 야후 요청 제한이 잦다) ─────────────────
# 업종·52주·컨센서스처럼 천천히 바뀌는 칸은 마지막으로 받은 야후 응답을 다시 쓰고, 현재가·
# 시총만 실시간 원천으로 바꾼다. 신선(6시간 안)하면 야후를 아예 부르지 않는다 — 단 강제
# 새로고침·아카이브 저장(`use_cache=False`)은 늘 야후에 묻는다. 야후가 실패하면 7일 안의
# 저장분을 쓰고 몇 시간 전 것인지 헤더가 밝힌다(#43). 실시간 현재가를 못 받으면 저장분을
# 쓰지 않는다 — 옛 현재가를 '현재'로 내보내지 않는다(#163).
_INFO_CACHE_VER = 1
# 저장분을 실시간 가격으로 옮길 때 같은 비율로 움직이는 배수(분자가 가격·시총)
_PRICE_MULTIPLES = ("trailingPE", "forwardPE", "priceToBook", "priceToSalesTrailing12Months")
_INFO_FRESH_SEC = 6 * 3600
_INFO_STALE_MAX_SEC = 7 * 86400
_FORCE_FRESH_INFO = contextvars.ContextVar("noah_force_fresh_info", default=False)


def _info_cache_dir() -> Path:
    """테스트는 `TRADINGAGENTS_YF_INFO_CACHE_DIR` 로 테스트마다 갈아 끼운다(루트 conftest) —
    세션 홈은 테스트끼리 공유라 한 테스트의 야후 응답이 다음 테스트로 새면 안 된다."""
    d = os.environ.get("TRADINGAGENTS_YF_INFO_CACHE_DIR")
    return Path(d) if d else Path.home() / ".tradingagents" / "cache" / "yf_info"


def _info_cache_path(ticker: str) -> Path:
    return _info_cache_dir() / (re.sub(r"[^A-Z0-9._-]", "_", (ticker or "").upper()) + ".json")


def _save_info_cache(ticker: str, info: dict) -> None:
    try:
        p = _info_cache_path(ticker)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"v": _INFO_CACHE_VER, "ts": time.time(), "info": info},
                                  ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, p)                 # 읽는 쪽이 찢어진 JSON 을 보지 않게(#280)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("stock_snapshot: info cache write %s: %s", ticker, exc)


def _load_info_cache(ticker: str, now: float | None = None) -> tuple[dict, float] | None:
    """(info, 나이 초) 또는 None. 어떤 바이트가 와도 던지지 않는다(#331)."""
    try:
        d = json.loads(_info_cache_path(ticker).read_text(encoding="utf-8"))
        if not isinstance(d, dict) or d.get("v") != _INFO_CACHE_VER:
            return None
        info, ts = d.get("info"), float(d.get("ts"))
        if not isinstance(info, dict) or not info.get("quoteType"):
            return None
        return info, max(0.0, (now if now is not None else time.time()) - ts)
    except Exception:                                          # noqa: BLE001
        return None


def overlay_live_price(info: dict, q: dict) -> dict:
    """저장된 야후 info + 실시간 시세 → 현재가·직전 종가·시총만 바꾼 사본(순수).

    시총은 **저장분 시총 × 가격 비율** 로 옮긴다 — 같은 응답의 시총÷가격이 곧 그
    모집단이라(#256 전 클래스) 원천을 섞지 않는다. 저장분에 시총이 없을 때만 실시간
    원천 시총을 쓴다. 직전 종가는 실시간 등락률로 되짚고, 못 하면 지운다(옛 직전
    종가가 글리치 가드에 남의 기준을 주지 않게)."""
    out = dict(info)
    p = float(q["price"])
    old = info.get("currentPrice") or info.get("regularMarketPrice")
    out["currentPrice"] = out["regularMarketPrice"] = p
    try:
        r = p / float(old) if old and float(old) > 0 else None
    except (TypeError, ValueError):
        r = None
    try:
        if info.get("marketCap") and r is not None:
            out["marketCap"] = float(info["marketCap"]) * r
        elif q.get("mcap"):
            out["marketCap"] = float(q["mcap"])
        else:
            out.pop("marketCap", None)
    except (TypeError, ValueError):
        out.pop("marketCap", None)
    # 가격으로 만든 배수도 **같은 비율로** 옮긴다 — 현재가만 바꾸면 화면의 '현재가 ÷ EPS' 와
    # PER 칸이 갈린다(#33). 옛 가격을 모르면 옮길 수 없으니 비운다(틀린 값보다 빈칸, #29).
    for k in _PRICE_MULTIPLES:
        if k in out:
            try:
                if r is None:
                    raise ValueError
                out[k] = float(out[k]) * r
            except (TypeError, ValueError):
                out.pop(k, None)
    if "dividendYield" in out:
        try:
            if r is None:
                raise ValueError
            out["dividendYield"] = float(out["dividendYield"]) / r
        except (TypeError, ValueError, ZeroDivisionError):
            out.pop("dividendYield", None)
    try:                                   # EV = 시총 + 순부채 — 시총 변화분만큼 옮기고 EV 배수를 그 비율로
        ev = float(info["enterpriseValue"])
        dmc = float(out["marketCap"]) - float(info["marketCap"])
        out["enterpriseValue"] = ev + dmc
        for k in ("enterpriseToEbitda", "enterpriseToRevenue"):
            if k in out:
                out[k] = float(out[k]) * (ev + dmc) / ev
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        for k in ("enterpriseValue", "enterpriseToEbitda", "enterpriseToRevenue"):
            out.pop(k, None)
    pct = q.get("pct")
    if isinstance(pct, (int, float)) and pct > -100:
        out["previousClose"] = out["regularMarketPreviousClose"] = p / (1 + pct / 100)
    else:
        out.pop("previousClose", None)
        out.pop("regularMarketPreviousClose", None)
    return out


def _age_label(sec: float) -> str:
    return f"{int(sec // 60)}분" if sec < 3600 else (
        f"{sec / 3600:.0f}시간" if sec < 86400 else f"{sec / 86400:.1f}일")


def _consistent_mcap(price, shares, orig_price, orig_mcap):
    """표시가와 **같은 기준**의 시총. 못 만들면 None(그럼 시총을 비운다).

    ⚠️ 주식수가 없어도 포기하지 않는다 — 야후 marketCap 은 야후 자신의
    가격과 정합하므로 `주식수 = 시총 ÷ 수신가` 로 역산하면 보정가 기준
    시총을 만들 수 있다. 이걸 안 하면 현재가와 시총이 서로 다른 가격
    기준으로 나란히 표시된다(제닉 실측)."""
    try:
        price = float(price or 0)
        if price <= 0:
            return None
        if shares:
            return price * float(shares)
        if orig_price and orig_mcap and float(orig_price) > 0:
            return price * (float(orig_mcap) / float(orig_price))
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    return None


def collect_stock_snapshot(ticker: str, *, use_cache: bool = True) -> dict | None:
    """Company/market facts dict, or *None* on failure.

    use_cache=True(기본): 120초 copy-on-read 캐시 — cold 상세 1장의 중복 수집 제거.
    use_cache=False: 캐시 '읽기'만 건너뛰고 신선 수집(수동 🔄 force / 아카이브 저장
    시점). 단 그 신선 결과는 캐시에 '갱신' — 강제 새로고침 직후 같은-창 렌더도 신선."""
    if use_cache:
        now = time.time()
        with _SNAP_CACHE_LOCK:
            ent = _SNAP_CACHE.get(ticker)
            if ent and now - ent[0] < _SNAP_CACHE_TTL:
                return copy.deepcopy(ent[1])      # 사본 — 호출부 in-place 변경 격리
    _tok = _FORCE_FRESH_INFO.set(not use_cache)     # 강제 새로고침이면 .info 저장분도 안 쓴다
    try:
        snap = _collect_stock_snapshot_uncached(ticker)
    finally:
        _FORCE_FRESH_INFO.reset(_tok)
    # 쓰기는 항상(use_cache 무관) — force/archive 의 신선 결과도 캐시 갱신해 이후
    # 읽기가 stale 을 안 보게(리뷰 finding #1). 읽기만 use_cache 로 우회.
    if snap is not None:
        now = time.time()
        with _SNAP_CACHE_LOCK:
            # 만료 항목 정리 — 장수 대시보드 프로세스에서 티커마다 누적되는 무한
            # 증가 방지(TTL 창 내 활성 티커 수로 한정). 쓰기 때만(저비용).
            for k in [k for k, (ts, _) in _SNAP_CACHE.items()
                      if now - ts >= _SNAP_CACHE_TTL]:
                del _SNAP_CACHE[k]
            _SNAP_CACHE[ticker] = (now, copy.deepcopy(snap))
    return snap


# 수집의 단계별 소요시간(초). 어느 블록을 클릭 로딩으로 뗄지 정하려면
# **추측이 아니라 실측**이 있어야 한다(사용자 2026-08-21 '로딩이 오래 걸려서').
# ⚠️ **티커별**로 가른다 — 전역 dict 하나면 탭 세 개를 열었을 때 세 종목의
# 단계가 섞여 어느 것인지 알 수 없다(2026-08-22 실측, bot/timing.py 참조).
# 스레드로컬은 못 쓴다: `kr:*`·보조 6종은 **풀 워커 스레드**가 기록한다.
from bot.timing import Stages as _Stages

_TIMING = _Stages()


def last_timing(ticker: str = "") -> dict[str, float]:
    """그 티커 수집의 단계별 초. 캐시 히트·미측정이면 빈 dict."""
    return _TIMING.snapshot(ticker)


def relay_anomaly_fields(src: dict, dst: dict) -> dict:
    """이상치 사이드채널(`_anomaly*` · `_mismatched*`)을 **전량** 릴레이.

    ⚠️ 하나라도 안 넘기면 대시보드 배지·각주가 dead code 가 되고 '—' 의
    이유가 사라진다(2026-08-16 독립 리뷰). 그래서 이름을 **열거하지 않고**
    접두어로 훑는다 — 새 플래그를 더할 때마다 목록을 고쳐야 하면 언젠가
    빠진다(#24 '목록형 가드는 새 파일을 못 잡는다' 의 필드판).
    """
    for k, v in (src or {}).items():
        if v and (k.startswith("_anomaly") or k.startswith("_mismatched")):
            dst[k] = v
    return dst


def _collect_stock_snapshot_uncached(ticker: str) -> dict | None:
    """Return a dict of company/market facts, or *None* on failure."""
    _TIMING.start(ticker)
    _t_all = time.time()
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
        _t0 = time.time()
        # ⚠️ `.info` 는 **던질 수 있다** — 야후 요청 제한이면 yfinance 가 crumb
        # 단계에서 YFRateLimitError(판에 따라 TypeError)를 낸다. 여기서 그대로
        # 바깥 except 로 나가면 국내 종목의 네이버 폴백까지 못 가 상세가 통째로
        # 빈다(2026-12-21 VM 실측 — 전 종목 '수집 중 예외'). 빈 응답과 같은
        # 갈래로 보내되, 사유는 예외 이름을 대서 말한다(#82).
        _info_exc = ""
        _info_note = ""
        _cache_note = ""
        _cached = _load_info_cache(ticker)
        _live = None
        info = None
        if _cached and _cached[1] < _INFO_FRESH_SEC and not _FORCE_FRESH_INFO.get():
            # 신선한 저장분 — 야후를 부르지 않고 현재가·시총만 실시간으로(요청 제한 회피).
            _live = live_quote(ticker)
            if _live:
                info = overlay_live_price(_cached[0], _live)
        if info is None:
            try:
                info = t.info or {}
            except Exception as exc:                           # noqa: BLE001
                info = {}
                _info_exc = (f"{type(exc).__name__}: {str(exc)[:80]}"
                             if str(exc) else type(exc).__name__)
                log.warning("stock_snapshot: %s — yfinance .info 예외 %s", ticker, _info_exc)
            if info and info.get("quoteType") is not None:
                _save_info_cache(ticker, info)
        # ⚠️ `.info` 는 **직렬**이다 — 보조 6종 병렬 수집보다 앞이라 이게
        # 느리면 나머지를 아무리 떼어내도 첫 화면이 안 빨라진다.
        _TIMING.set(ticker, "yf.info", time.time() - _t0)
        if ((not info or info.get("quoteType") is None)
                and _cached and _cached[1] < _INFO_STALE_MAX_SEC):
            # 야후가 비거나 실패 — 저장분(7일 안) + 실시간 현재가. 저장분이 네이버
            # 폴백보다 칸이 많다(업종·52주·컨센서스). 현재가를 못 받으면 쓰지 않는다.
            _live = _live or live_quote(ticker)
            if _live:
                info = overlay_live_price(_cached[0], _live)
                # ⚠️ `info_source_note` 가 아니라 `info_cache_note` — 대시보드는 앞의 것을
                # '네이버로만 채운 얇은 스냅샷' 표식으로 읽어 옛 아카이브로 갈아 끼운다
                # (`_prefer_stored_over_naver_fallback`). 이건 칸이 다 있는 스냅샷이다.
                _cache_note = (("야후 종목 정보(.info) 요청이 실패해" if _info_exc
                               else "야후 종목 정보(.info)가 비어 와")
                              + f" 업종·52주 범위·컨센서스 등은 {_age_label(_cached[1])} 전"
                              f" 야후 응답(저장분)이고, 현재가는 {_live['src']}이며"
                              " 시총·배수는 그 현재가 비율로 옮긴 값입니다")
                log.warning("stock_snapshot: %s — 야후 .info 실패 → 저장분(%s 전) + %s",
                            ticker, _age_label(_cached[1]), _live["src"])
        if not info or info.get("quoteType") is None:
            # 국내 종목은 네이버가 이름·현재가·시총·상장주식수를 준다 — 야후가
            # 신규 상장(0162D0.KQ)·일시 빈 응답이어도 상세가 통째로 비지 않게
            # (사용자 2026-11-23 "네이버 폴백도 넣어줘"). 나머지 칸은 원래 경로
            # 그대로 채워지고, 어느 칸이 네이버 것인지 헤더가 밝힌다(#43).
            _fb = naver_info_fallback(ticker)
            if _fb:
                info = _fb
                _ts = str(_fb.get("_naver_ts") or "")
                _src = str(_fb.pop("_live_src", "") or "네이버 시세")
                _info_note = (("야후 종목 정보(.info) 요청이 실패해" if _info_exc
                               else "야후 종목 정보(.info)가 비어 와")
                              + (" 이름·현재가·시총·상장주식수는" if _fb.get("sharesOutstanding")
                                 else " 이름·현재가·시총은")
                              + f" {_src}로 채웠습니다"
                              + (f"(네이버 체결시각 {_ts})" if _ts else "")
                              + " · 업종·52주 범위·컨센서스는 야후 몫이라 비어 있습니다")
                log.warning("stock_snapshot: %s — yfinance .info 빈 응답 → 네이버 폴백",
                            ticker)
            else:
                # 야후 .info 차단/실패 → None. 호출부(render_lookup_detail)가 직전 분석
                # 스냅샷으로 폴백(_load_stored_stock_info) — 야후 차단 중 상세 표시 유지.
                _why = ((f"야후 종목 정보(.info) 요청이 실패했습니다({_info_exc})"
                         + (" — 야후 요청 제한(429)입니다" if "RateLimit" in _info_exc
                            else ""))
                        if _info_exc else
                        ("야후 종목 정보(.info)가 비어 왔습니다"
                         " — 야후 차단·요청 제한이거나 야후에 없는 심볼"))
                _LAST_FAIL[ticker] = (_why
                                      + (f" · {_LIVE_SRC[_live_market(ticker)]}도 받지 못했습니다"
                                         if _live_market(ticker) else ""))
                log.warning("stock_snapshot: %s — yfinance .info 빈 응답", ticker)
                return None

        def _g(k, default=None):
            v = info.get(k)
            return v if v is not None else default

        snap: dict = {}
        if _info_note:
            snap["info_source_note"] = _info_note
        if _cache_note:
            snap["info_cache_note"] = _cache_note

        # ── identity ────────────────────────────────────────────────
        snap["long_name"] = _g("longName") or _g("shortName") or ""
        snap["sector"] = _g("sector", "")
        snap["industry"] = _g("industry", "")
        snap["exchange"] = _g("exchange", "")
        snap["quote_type"] = _g("quoteType", "")
        snap["currency"] = _g("currency", "")
        snap["financial_currency"] = _g("financialCurrency", "")
        snap["country"] = _g("country", "")
        snap["city"] = _g("city", "")
        snap["state"] = _g("state", "")
        snap["website"] = _g("website", "")
        snap["description"] = _g("longBusinessSummary", "")
        snap["employees"] = _g("fullTimeEmployees")

        # fiscal year end — derive from lastFiscalYearEnd epoch
        fy_epoch = _g("lastFiscalYearEnd")
        if fy_epoch and isinstance(fy_epoch, (int, float)):
            try:
                dt = datetime.fromtimestamp(fy_epoch, tz=timezone.utc)
                snap["fiscal_year_end"] = f"{dt.month:02d}-{dt.day:02d}"
            except Exception:
                pass

        # listing date — from firstTradeDateEpochUtc
        ftd = _g("firstTradeDateEpochUtc")
        if ftd and isinstance(ftd, (int, float)):
            try:
                dt = datetime.fromtimestamp(ftd, tz=timezone.utc)
                snap["first_trade_date"] = dt.strftime("%Y-%m-%d")
            except Exception:
                pass

        # ── market data ─────────────────────────────────────────────
        price = _g("currentPrice") or _g("regularMarketPrice")
        # 현재가 글리치 가드 (KLAC $2,411/$3.15T 2026-06-12 — yfinance 분할
        # 미조정 아티팩트가 검색 카드에 그대로 노출). 신고저 페이지의 75%
        # 드랍 가드와 동일 클래스 — CLAUDE.md price-glitch 정책: **교체
        # (직전 종가) 우선**. |1일 변동|>75% 면 직전 종가로 교체 + 시총도
        # 직전 종가×주식수로 재계산 + 보정 주석 필드.
        prev = _g("regularMarketPreviousClose") or _g("previousClose")
        shares = _g("sharesOutstanding")
        # 52주 범위 게이트 (CAST +126% / RGNT +752% 2026-06-15) — 무한도
        # 시장(US/EU/HK)의 진짜 급등은 1일 변동이 ±75%를 넘어도 52주 범위
        # 안이면 글리치가 아니다. magnitude 만으론 진짜 뉴스 무브와 분할
        # 글리치를 구분 못 하므로(CLAUDE.md in-range 신뢰 원칙), 현재가가
        # 52주 범위 안이면 글리치 가드를 통째로 건너뛴다. 52주 밖(KLAC
        # $2,411 = 52주 고가의 수배) 또는 52주 미상일 때만 magnitude·조정
        # 종가 가드를 적용 → KLAC 보호는 유지(.info 52주는 조정 기준).
        in_52w = within_52w_range(price, _g("fiftyTwoWeekLow"),
                                  _g("fiftyTwoWeekHigh"))
        # 보정 전 수신가 — 시총 역산에 쓴다(야후 marketCap 은 이 가격 기준).
        _orig_price = price
        if price and not in_52w:
            try:
                if (prev and float(prev) > 0
                        and abs(float(price) / float(prev) - 1) > 0.75):
                    snap["price_glitch_note"] = (
                        f"소스 이상치 보정 — 수신가 {float(price):,.2f} 가 직전 "
                        f"종가 대비 ±75% 초과(분할 미조정 의심) → 직전 종가로 표시")
                    price = float(prev)
                    if shares:
                        snap["market_cap"] = float(prev) * float(shares)
            except (TypeError, ValueError):
                pass
            # 2차 가드 (KLAC 잔존 2026-06-12) — info 의 price 와 previousClose
            # 가 **둘 다 같은 미조정 기준**이면 1차(상대비교)가 장님 (2,411 vs
            # 직전 2,398 → 통과). 조정 일봉 히스토리(차트와 동일 소스) 마지막
            # 종가와 교차: ±75% 초과면 조정 종가로 교체 + 시총 재산출. 차트는
            # $241 인데 헤더만 $2,411 이던 불일치의 근본 차단.
            try:
                hist = t.history(period="5d")
                if hist is not None and len(hist) and "Close" in hist:
                    hc = float(hist["Close"].dropna().iloc[-1])
                    if hc > 0 and abs(float(price) / hc - 1) > 0.75:
                        # ⚠️ KR 은 **네이버가 중재한다.** 야후 .info 와 조정
                        # 히스토리 중 어느 쪽이 옳은지 크기만으론 못 가른다 —
                        # 액면분할이면 수신가가, 감자·병합이면 조정종가가 맞다.
                        # 한국 종목은 네이버 실시간 시세가 원천이라 그쪽에
                        # 가까운 값을 채택하면 추측이 사라진다(제닉 123330:
                        # 수신 3,060 vs 조정 27,300 으로 화면에 경고가 떴다,
                        # 사용자 2026-08-17). 네이버 실패 시 기존대로 조정종가.
                        _kr = _kr_arbiter(ticker)
                        if _kr and _kr.get("price"):
                            _ref = float(_kr["price"])
                            _pick_hist = (abs(hc - _ref)
                                          <= abs(float(price) - _ref))
                            if _kr.get("mcap"):
                                snap["market_cap"] = float(_kr["mcap"])
                            price = hc if _pick_hist else float(price)
                            snap["price_glitch_note"] = (
                                f"소스 교차검증 — 야후 {float(price):,.2f} vs "
                                f"조정 종가 {hc:,.2f} 가 ±75% 초과로 갈려 "
                                f"네이버 실시간 {_ref:,.0f} 에 가까운 값 채택")
                        else:
                            snap["price_glitch_note"] = (
                                f"소스 이상치 보정 — 수신가 {float(price):,.2f} 가 "
                                f"조정 종가 {hc:,.2f} 대비 ±75% 초과(분할 미조정) "
                                f"→ 조정 종가로 표시")
                            price = hc
                        # ⚠️ 시총은 **반드시 표시가와 같은 기준**이어야 한다.
                        # 옛 코드는 `shares` 가 없으면 시총을 손대지 않아,
                        # 야후 marketCap(수신가 기준)과 화면 현재가(조정종가)가
                        # 다른 가격 기준으로 나란히 떴다 — 제닉이 현재가
                        # ₩27,300 인데 시총 ₩2,175억(≈3,060 기준)이던 원인.
                        # 주식수가 없으면 (원래 시총 ÷ 원래 가격)으로 역산한다.
                        _mc_fix = _consistent_mcap(price, shares,
                                                   float(_orig_price or 0),
                                                   _g("marketCap"))
                        if _mc_fix is not None:
                            snap["market_cap"] = _mc_fix
                            if not shares and _orig_price:
                                shares = _mc_fix / price
            except Exception:
                pass
        if price:
            snap["current_price"] = price
        if "market_cap" not in snap:
            snap["market_cap"] = _g("marketCap")
        snap["shares_outstanding"] = shares

        # ── valuation multiples ─────────────────────────────────────
        for k in ("trailingPE", "forwardPE", "priceToBook",
                  "priceToSalesTrailing12Months", "enterpriseToEbitda",
                  "trailingEps", "forwardEps", "bookValue",
                  "dividendYield", "dividendRate", "beta",
                  "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
                  "fiftyDayAverage", "twoHundredDayAverage"):
            v = _g(k)
            if v is not None:
                snap[k] = v

        # ── consensus ───────────────────────────────────────────────
        snap["target_mean"] = _g("targetMeanPrice")
        snap["target_high"] = _g("targetHighPrice")
        snap["target_low"] = _g("targetLowPrice")
        snap["recommendation_key"] = _g("recommendationKey", "")
        snap["recommendation_mean"] = _g("recommendationMean")
        snap["num_analysts"] = _g("numberOfAnalystOpinions")

        # ── holdings ────────────────────────────────────────────────
        snap["held_pct_insiders"] = _g("heldPercentInsiders")
        snap["held_pct_institutions"] = _g("heldPercentInstitutions")
        snap["shares_short"] = _g("sharesShort")
        snap["short_ratio"] = _g("shortRatio")

        # ── next earnings ───────────────────────────────────────────
        for ek in ("earningsTimestampStart", "earningsTimestampEnd",
                   "earningsTimestamp"):
            ev = _g(ek)
            if ev and isinstance(ev, (int, float)) and ev > 0:
                try:
                    dt = datetime.fromtimestamp(ev, tz=timezone.utc)
                    if dt > datetime.now(tz=timezone.utc):
                        snap["next_earnings"] = dt.strftime("%Y-%m-%d")
                        snap["next_earnings_key"] = ek
                        break
                except Exception:
                    pass

        # ── 보조 블록 6종 병렬 수집 (2026-06-10 '종목검색 느린거' 사용자
        # 리스크-승인 수정) — 실적이력/투자의견변경/기관보유/뉴스/재무제표/
        # 동종비교는 서로 독립인데 직렬이라 합산 ~10-20초가 걸리던 cold-path
        # 병목. 스레드마다 **자기 전용 yf.Ticker** 를 만들고(생성은 lazy·
        # HTTP 0 — 공유 세션/인스턴스 없음) 결과를 로컬 dict 로 반환 →
        # 메인 스레드에서 병합: 스레드 간 공유 가변상태 0. 각 task 60초
        # bound(직렬일 때도 hang 리스크는 같았고, 이제 한 task 가 전체를
        # 못 끌고 감). 풀 실패 시 직렬 폴백. market_overview /
        # market_favorites 의 ThreadPool-8 yfinance 패턴과 동일 클래스.
        def _aux_earnings() -> dict:
            out: dict = {}
            ed = yf.Ticker(ticker).earnings_dates
            if ed is not None and not ed.empty:
                rows = []
                for idx, row in ed.head(8).iterrows():
                    entry: dict = {}
                    if hasattr(idx, "strftime"):
                        entry["date"] = idx.strftime("%Y-%m-%d")
                    else:
                        entry["date"] = str(idx)[:10]
                    for col in ed.columns:
                        v = row.get(col)
                        if v is not None and str(v) != "nan":
                            entry[col] = round(float(v), 4) if isinstance(v, float) else v
                    rows.append(entry)
                if rows:
                    out["earnings_history"] = rows
            return out

        def _aux_upgrades() -> dict:
            out: dict = {}
            ud = yf.Ticker(ticker).upgrades_downgrades
            if ud is not None and not ud.empty:
                from bot.targets import keep as _keep_targets
                _keep_targets(ticker, yahoo=ud)
                rows = []
                for idx, row in ud.head(15).iterrows():
                    entry: dict = {}
                    if hasattr(idx, "strftime"):
                        entry["date"] = idx.strftime("%Y-%m-%d")
                    else:
                        entry["date"] = str(idx)[:10]
                    for col in ud.columns:
                        v = row.get(col)
                        if v is not None and str(v) != "nan":
                            entry[col] = str(v) if not isinstance(v, (int, float)) else v
                    rows.append(entry)
                if rows:
                    out["upgrades_downgrades"] = rows
            return out

        def _aux_holders() -> dict:
            out: dict = {}
            ih = yf.Ticker(ticker).institutional_holders
            if ih is not None and not ih.empty:
                rows = []
                for _, row in ih.head(10).iterrows():
                    entry: dict = {}
                    for col in ih.columns:
                        v = row.get(col)
                        if v is None or str(v) == "nan":
                            continue
                        if hasattr(v, "strftime"):
                            entry[col] = v.strftime("%Y-%m-%d")
                        elif isinstance(v, float):
                            entry[col] = round(v, 6) if abs(v) < 1 else round(v, 2)
                        else:
                            entry[col] = str(v) if not isinstance(v, (int, float)) else v
                    rows.append(entry)
                if rows:
                    out["institutional_holders"] = rows
            return out

        def _aux_news() -> dict:
            out: dict = {}
            news = yf.Ticker(ticker).news
            if news:
                rows = []
                for item in news[:10]:
                    entry = {}
                    for k in ("title", "publisher", "link",
                              "providerPublishTime"):
                        v = item.get(k)
                        if v is not None:
                            if k == "providerPublishTime" and isinstance(v, (int, float)):
                                entry["date"] = datetime.fromtimestamp(
                                    v, tz=timezone.utc
                                ).strftime("%Y-%m-%d")
                            else:
                                entry[k] = v
                    if entry.get("title"):
                        rows.append(entry)
                if rows:
                    out["news"] = rows
            return out

        def _aux_financials() -> dict:
            out: dict = {}
            _collect_financials(yf.Ticker(ticker), out)
            return out

        def _aux_peers() -> dict:
            out: dict = {}
            _collect_peer_multiples(ticker, info, out)
            return out

        # 이름을 붙여 둔다 — 어느 수집이 느린지 재려면 이름이 필요하고,
        # 프로브가 이 목록을 **복제하면** 제품과 다른 걸 재게 된다(#35).
        _aux_tasks = (("실적이력", _aux_earnings), ("투자의견", _aux_upgrades),
                      ("기관보유", _aux_holders), ("뉴스", _aux_news),
                      ("재무제표", _aux_financials), ("동종비교", _aux_peers))

        def _timed(name, fn):
            """수집 1건 + 소요시간 기록. 계측이 실패를 삼키면 안 되므로
            예외는 그대로 올려보내고 시간만 남긴다."""
            _t0 = time.time()
            try:
                return fn() or {}
            finally:
                _TIMING.set(ticker, name, time.time() - _t0)

        # ⚠️ 시장 enrichment 를 **먼저 띄운다**. 보조 6종 뒤에 직렬로 돌던
        # 것인데(아래 옛 주석이 그 사실을 적어 두고 있었다), `_enrich_*` 는
        # AST 로 확인한 결과 **snap 에서 아무것도 읽지 않고 자기 시장 키만
        # 쓴다** — 별도 dict 에 받아 뒤에서 합치면 서로 기다릴 이유가 없다.
        # (2026-08-22 `/api/lookup_detail` 60~192초 대응. 직렬 합이 최대값
        # 하나가 된다 — #127 표↔수주잔고와 같은 처방.)
        # 시장별 분기를 이름으로 열거하지 않고 접미사 표에서 고른다(#24).
        _ENRICH = ((".KS", ".KQ"), _enrich_kr, "KR"), \
                  ((".T",), _enrich_jp, "JP"), \
                  ((".TW", ".TWO"), _enrich_tw, "TW"), \
                  ((".SS", ".SZ", ".BJ", ".HK"), _enrich_cn, "CN")
        _fn, _mkt = _enrich_us, "US"
        for _sfx, _f, _m in _ENRICH:
            if ticker.endswith(_sfx):
                _fn, _mkt = _f, _m
                break
        _overlay: dict = {}

        def _run_enrich() -> None:
            _t0 = time.time()
            try:
                _fn(ticker, _overlay)
            except Exception as exc:                           # noqa: BLE001
                log.warning("stock_snapshot: %s enrich skipped for %s: %s",
                            _mkt, ticker, exc)
            finally:
                _TIMING.set(ticker, f"enrich:{_mkt}", time.time() - _t0)

        from concurrent.futures import ThreadPoolExecutor
        _enr_pool = _enr_fut = None
        try:
            # ⚠️ 공용 풀(`bot.pool`)을 쓰지 않는다 — 그건 **말단 팬아웃 전용**
            # 이고, 여기서 제출한 작업이 다시 공용 풀에 제출하면 교착한다(#110).
            _enr_pool = ThreadPoolExecutor(max_workers=1,
                                           thread_name_prefix="enrich")
            _enr_fut = _enr_pool.submit(_run_enrich)
            # ⚠️ 바로 shutdown(wait=False) — 제출한 작업은 그대로 돌고
            # 리소스는 끝나면 정리된다. 아래 어느 경로로 빠져나가도(예외 포함)
            # 풀이 남지 않는다(정리를 뒤에 두면 예외 경로에서 샌다).
            _enr_pool.shutdown(wait=False)
        except Exception as exc:                               # noqa: BLE001
            log.debug("stock_snapshot: enrich 병렬 실패, 직렬로: %s", exc)

        try:
            with ThreadPoolExecutor(max_workers=6) as pool:
                futs = [pool.submit(_timed, nm, fn) for nm, fn in _aux_tasks]
                for fut in futs:
                    try:
                        snap.update(fut.result(timeout=60) or {})
                    except Exception:
                        pass
        except Exception:
            # 풀 생성 실패 등 — 직렬 폴백 (동작 동일, 속도만 원래대로)
            for nm, fn in _aux_tasks:
                try:
                    snap.update(_timed(nm, fn) or {})
                except Exception:
                    pass

        # strip None values to keep JSON compact
        snap = {k: v for k, v in snap.items() if v is not None}

        # ── 위에서 띄운 시장 enrichment 를 여기서 합친다 ──────────────
        # ⚠️ `snap` 재바인딩(None strip) **뒤에** 합쳐야 한다 — 앞에서
        # 합치면 strip 이 만든 새 dict 에 안 실린다.
        _t_w = time.time()
        if _enr_fut is not None:
            try:
                _enr_fut.result(timeout=180)
            except Exception as exc:                           # noqa: BLE001
                log.warning("stock_snapshot: %s enrich 대기 실패 %s: %s",
                            _mkt, ticker, exc)
        else:
            _run_enrich()                  # 풀 생성 실패 → 직렬 폴백
        # 대기 시간을 따로 남긴다 — 0 에 가까우면 겹치기가 실제로 먹은 것이고,
        # 크면 enrich 가 보조 6종보다 훨씬 길다는 뜻이다(#69 재는 것부터).
        _TIMING.set(ticker, "enrich.wait", time.time() - _t_w)
        snap.update(_overlay)
        _apply_share_count(ticker, snap)

        _TIMING.set(ticker, "total", time.time() - _t_all)
        _LAST_FAIL.pop(ticker, None)
        return snap

    except Exception as exc:
        _TIMING.set(ticker, "total", time.time() - _t_all)
        log.warning("stock_snapshot: failed for %s: %s", ticker, exc, exc_info=True)
        # 어디서 터졌는지 화면이 말하게 — 문장만 남기면 원인을 다시 재야 한다(#82).
        _loc = ""
        try:
            import traceback as _tb
            _fr = _tb.extract_tb(exc.__traceback__)[-1]
            _loc = f" · 위치 {_fr.filename.rsplit('/', 1)[-1]}:{_fr.lineno}"
        except Exception:                                      # noqa: BLE001
            pass
        _LAST_FAIL[ticker] = f"수집 중 예외({type(exc).__name__}: {str(exc)[:120]}{_loc})"
        return None


def kr_registry_shares(ticker: str) -> dict:
    """KR 상장주식수 사다리 — KRX(pykrx) → 금융위 FSC → **네이버**.

    ⚠️ 2026-08-23 VM 실측: KRX 는 로그인 전(=`.env` 로드 순서)이라 막히고
    FSC 는 **일일 요청 한도 429** 로 죽어 둘 다 못 받았다 — 그런데 같은
    실행에서 네이버는 상장주식수 207,588,536 을 멀쩡히 줬다. 폴백이 둘뿐
    이면 둘 다 죽는 날 주당지표가 통째로 낡은 주식수 위에 남는다.

    폴백 조건은 '실패'가 아니라 **'요구를 충족했나'**다(#136) — 앞 단계가
    dict 를 돌려줘도 `shares` 가 없으면 다음으로 간다. 실패는 로그로
    알린다(#42a 조용한 폴백은 영영 안 보인다).
    """
    q: dict = {}
    try:
        from bot.pykrx_client import get_kr_market_cap
        q = get_kr_market_cap(ticker) or {}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("stock_snapshot %s: KRX/FSC 상장주식수 실패: %s", ticker, exc)
    if q.get("shares"):
        return q
    try:
        from bot.naver_finance_client import get_naver_valuation
        nv = get_naver_valuation(ticker) or {}
        if nv.get("shares"):
            log.info("stock_snapshot %s: 상장주식수 네이버 폴백", ticker)
            return {"shares": int(nv["shares"]), "date": "", "_source": "naver"}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("stock_snapshot %s: 네이버 상장주식수 폴백 실패: %s",
                    ticker, exc)
    return q


def apply_class_market_cap(entry: dict) -> dict:
    """동종비교 한 행의 시총 모집단을 정한다(in-place).

    · 이중상장(HK/CN_A): **거래되는 클래스 기준**으로 재계산 — 사용자
      2026-08-24 (BYD 1211.HK) "H주로." yfinance 는 A주+H주 전체 시총과
      H주만의 발행주식수를 같이 줘서, 헤더(네이버 H주 3,431억)와 이 표
      (전 클래스 8,493억)가 같은 회사를 2.5배 다르게 적었다(#34).
    · 그 외(미국 포함): **원천(전 클래스) 시총 유지** — 사용자 2026-08-27
      "야후나 구글도 전 클래스로 보여주지? 맞으면 미국도 전 클래스로 해줘"
      (#256). 야후의 EPS·순이익·배수가 전 클래스 기준이라 급도 이쪽이 맞다.
    · 시총이 아예 없으면 시장 무관 현재가 × 발행주식수로 채운다.
    단일 클래스에서는 어느 규칙이든 값이 같아 **아무것도 안 바뀐다**(no-op).
    """
    from bot.share_count import listed_market_cap
    try:
        from bot.market import detect_market
        _tkr = (entry or {}).get("ticker") or ""
        _mkt = detect_market(_tkr) if _tkr else ""
    except Exception:                                          # noqa: BLE001
        _mkt = ""
    if (entry or {}).get("market_cap") and _mkt not in ("HK", "CN_A"):
        return entry
    mc, why = listed_market_cap((entry or {}).get("currentPrice"),
                                (entry or {}).get("market_cap"),
                                (entry or {}).get("shares"))
    if why:
        entry["market_cap"] = mc
        entry["market_cap_note"] = why
    return entry


def _apply_share_count(ticker: str, snap: dict) -> None:
    """발행주식수를 **등록 주식수**와 대조해 고른다 — 전 시장 공통 단계.

    ⚠️ 2026-08-23 VM 실측이 첫 판을 뒤집었다: yfinance 가 서희건설 시총
    3,967억 · 주식수 185,368,615 로 **자기들끼리는 정확히 맞았다**(항등식
    통과). 둘 다 같은 낡은 주식수 위에 있었을 뿐이고 진짜 시총은 4,442억
    이다 — `시가총액 ÷ 현재가` 만 보는 가드는 이 상태를 그냥 통과시킨다.
    그래서 거래소가 아는 사실(상장주식수)을 **대조군**으로 둔다(#143).

    주식수는 EPS·BPS 의 분모라 한 번 틀리면 주당지표가 통째로 밀린다 —
    실측: BPS 6,680.92(낡은 수) → 5,965.80(등록 수), FnGuide 5,856 과
    1.9% 차이(남는 건 비지배지분).

    ⚠️ 여기 있어야 하는 이유: `_enrich_*` 는 **snap 에서 아무것도 읽지
    않는다**는 전제로 보조 6종과 겹쳐 돈다(#128). 이 판정은 시총·현재가를
    읽어야 하므로 enrich 안에 두면 그 전제가 깨진다 — 실제로 회귀가 잡았다.
    등록 주식수 **원천**은 시장별이지만(KR = KRX/FSC) 판정은 공통이고,
    원천이 없는 시장은 값을 그대로 두고 화면이 어긋남을 밝힌다(#43).
    """
    try:
        from bot.share_count import resolve as _resolve_shares
        q = (snap.get("kr") or {}).get("krx_quote") or {}
        _src = q.get("_source") or "pykrx"
        _name = "네이버 상장주식수" if _src == "naver" else "KRX 상장주식수"
        reg_label = _name + (f"({q.get('date')})" if q.get("date") else "")
        # 시총 모집단 규칙(#256): 이중상장(HK/CN_A)만 **거래 클래스 기준**
        # 으로 재계산(사용자 2026-08-24 BYD "H주로"). 그 외(미국 포함)는
        # **원천(전 클래스) 시총 유지** — 사용자 2026-08-27 "야후나 구글도
        # 전 클래스로 보여주지? 맞으면 미국도 전 클래스로 해줘". 값은 두되
        # 모집단이 다름을 밝힌다(#43) — 복수 클래스인지 재지 않았으므로
        # 단정하지 않는다(#165). 시총이 아예 없으면 시장 무관 채움.
        from bot.market import detect_market as _dm
        from bot.share_count import listed_market_cap as _lmc
        _mc, _why = _lmc(snap.get("current_price"), snap.get("market_cap"),
                         snap.get("shares_outstanding"))
        if _why and not q.get("shares"):
            _m2 = _dm(ticker)
            if not snap.get("market_cap") or _m2 in ("HK", "CN_A"):
                snap["market_cap"] = _mc
                snap["market_cap_note"] = _why
            elif _mc and _m2 != "KR":
                # KR 은 이 각주를 달지 않는다 — 시총 원천이 야후가 아니고
                # (네이버) 복수 클래스도 없다. 어긋남은 발행주식수 카드의
                # 경고(#219, 비교한 시총을 카드와 같은 문자열로)가 말한다.
                _r = float(snap["market_cap"]) / _mc
                snap["market_cap_note"] = (
                    f"원천 시총 기준(야후·구글과 동일) — 현재가 × 발행주식수"
                    f"({_mc:,.0f})의 {_r:.2f}배 · 복수 클래스 합산일 수 "
                    f"있습니다")
        r = _resolve_shares(snap.get("current_price"), snap.get("market_cap"),
                            snap.get("shares_outstanding"),
                            "네이버" if snap.get("info_source_note") else "yfinance",
                            q.get("shares"), reg_label)
        if r["shares"]:
            snap["shares_outstanding"] = r["shares"]
            snap["shares_source"] = r["source"]
        if r["market_cap"]:
            snap["market_cap"] = r["market_cap"]
        if r["note"]:
            snap["shares_note"] = r["note"]
            log.info("stock_snapshot %s 주식수: %s", ticker, r["note"])
    except Exception as exc:                                   # noqa: BLE001
        log.warning("stock_snapshot %s: 주식수 검산 실패: %s", ticker, exc)


# DART 회사 정보(company.json) 중 스냅샷 `kr` 에 옮기는 칸 — (원천 키, 스냅샷 키).
_KR_COMPANY_FIELDS = (
    ("jurir_no", "corp_reg_no"),    # 법인등록번호
    ("bizr_no", "biz_reg_no"),      # 사업자등록번호
    ("ceo_nm", "ceo"),              # 대표자
    ("corp_name", "corp_name"),      # 법인명
    ("corp_name_eng", "corp_name_eng"),
    ("induty_code", "ksic_code"),    # 한국표준산업분류
    ("est_dt", "established"),       # 설립일
    ("acc_mt", "fiscal_month"),      # 결산월
    ("adres", "address"),            # 주소
)


def collect_kr_company(stock_code: str) -> dict:
    """DART 법인 정보(대표자·설립일·주소·결산월·산업분류 …) → {"kr": {...}}.

    ⚠️ 원래 `_enrich_kr` 안의 중첩 함수였다 — 키 없이 만든 스냅샷의 이 칸을 키가
    생긴 뒤 **다시 받으려면** 밖에서도 불러야 한다(`dashboard._ensure_detail_
    enrichment`, 실수 #18·#430 — 옛 판은 재무·공시만 다시 받아 법인 칸은 재수집
    전까지 '수집 당시 키 없음' 이 남았다). 키 없이 빈손이면 그 칸에 적는다
    (`_note_dart_keyless`)."""
    out: dict = {}
    from bot.dart_client import get_dart
    dart = get_dart()
    ci = dart.get_company_info(stock_code) if dart else None
    _note_dart_keyless(out, dart, ci, "company")
    if ci and ci.get("status") == "000":
        kr = out.setdefault("kr", {})
        for src_key, dst_key in _KR_COMPANY_FIELDS:
            v = ci.get(src_key)
            if v and str(v).strip():
                kr[dst_key] = str(v).strip()
    return out


def collect_kr_insiders(stock_code: str) -> dict:
    """DART 임원·주요주주 지분 → {"kr": {"insider_holdings": [...]}} (상위 15).

    `collect_kr_company` 와 같은 이유로 밖에서도 부른다(실수 #430)."""
    out: dict = {}
    from bot.dart_client import get_dart
    dart = get_dart()
    if dart:
        holders = dart.get_insider_holdings(stock_code)
        _note_dart_keyless(out, dart, holders, "insiders")
        if holders:
            out.setdefault("kr", {})["insider_holdings"] = holders[:15]
    return out


def _enrich_kr(ticker: str, snap: dict) -> None:
    """Add KR-specific data from DART + FSC to an existing snapshot dict.

    Non-fatal: each block is independent try/except. Missing API keys or
    network errors just skip that block — the detail page degrades.

    병렬화 (2026-06-10 사용자 '여전히 오래걸려' → 커밋 승인): 13개 직렬
    블록(블록당 0.3~2초, 합산 8~20초 — KR 종목이 특히 느리던 핵심)을
    ThreadPool 로 동시 실행. #186 과 동일 규율 — 각 task 는 자기 로컬
    dict 에만 쓰고(공유 가변상태 0) 메인 스레드가 **원래 블록 순서대로
    setdefault 병합**(DART 우선 corp_reg_no, FnGuide 우선 consensus 등
    기존 우선순위 보존). 진짜 의존성(Naver→한경 폴백, KIS→pykrx flow,
    DART 재무 현년+3개년)은 한 task 안에서 순차 유지. DART 동시 호출은
    엔드포인트가 다르고 12h 디스크 캐시(F3)라 rate-limit 안전. 풀 실패
    시 직렬 폴백(동작 동일)."""
    stock_code = ticker.split(".")[0]

    def _t_dart_company() -> dict:
        return collect_kr_company(stock_code)

    def _t_fsc_item() -> dict:
        # corp_reg_no 는 DART 가 우선 — 병합이 setdefault 라 DART(앞 순서)
        # 가 이미 채웠으면 자동으로 안 덮음 (기존 if-missing 의미 보존).
        out: dict = {}
        from bot.fsc_client import item_info as fsc_item_info, fsc_key_ready
        if fsc_key_ready():
            fi = fsc_item_info(ticker)
            if fi:
                kr = out.setdefault("kr", {})
                crno = fi.get("crno")
                if crno:
                    kr["corp_reg_no"] = crno
                mrkt = fi.get("mrktCtg")
                if mrkt:
                    kr["market_category"] = mrkt
        return out

    def _t_dart_insider() -> dict:
        return collect_kr_insiders(stock_code)

    def _t_dart_disclosures() -> dict:
        out: dict = {}
        from bot.dart_client import get_dart
        dart = get_dart()
        if dart:
            disclosures = dart.get_recent_disclosures(stock_code, days_back=365, limit=30)
            _note_dart_keyless(out, dart, disclosures, "disclosures")
            if disclosures:
                # B5(2026-06-16): dart_detail 구조화 요약(증자금액·자기주식
                # 취득금액·CB 전환가·배당 주당/시가배당률)을 rcept_no 매칭으로
                # 부착 → 공시 탭이 제목만이 아니라 핵심 숫자 한 줄을 함께 표시.
                # 실패해도 무해(제목만 표시). chart_events 가 이미 쓰는 데이터.
                try:
                    import re as _re
                    from bot.dart_detail import get_disclosure_summaries
                    summaries = get_disclosure_summaries(stock_code) or {}
                    if summaries:
                        for d in disclosures:
                            m = _re.search(r"rcpNo=(\d+)", d.get("url", "") or "")
                            if m and summaries.get(m.group(1)):
                                d["summary"] = summaries[m.group(1)]
                except Exception as exc:
                    log.debug("stock_snapshot: DART detail summaries skipped: %s", exc)
                out.setdefault("kr", {})["disclosures"] = disclosures
        return out

    def _t_dart_financials() -> dict:
        return collect_kr_financials(ticker)

    def _t_fsc_minority() -> dict:
        out: dict = {}
        from bot.fsc_client import minority_holders, fsc_key_ready
        if fsc_key_ready():
            mh = minority_holders(ticker)
            if mh:
                out.setdefault("kr", {})["minority"] = mh
        return out

    def _t_flow() -> dict:
        # KIS 4종 + pykrx 2콜 — 둘 다 kr["flow"] 에 쓰므로 한 task 에서
        # 순차(KIS 먼저, pykrx 가 trends 를 update — 기존 의미 동일).
        # KIS 블록은 종목 페이지(dashboard)와 **같은 함수**를 쓴다 — 복제돼 있던
        # 두 사본이 둘 다 없는 메서드(`_ready`)를 불러 한 번도 안 돌았다(실수 #433).
        out: dict = {}
        flow_data: dict = {}
        try:
            from bot.kis_client import collect_kis_flow
            flow_data.update(collect_kis_flow(ticker))
        except Exception as exc:
            log.warning("stock_snapshot: KIS flow 실패: %s", exc)
        try:
            from bot.pykrx_client import (
                get_kr_foreign_ownership_trend,
                get_kr_short_balance_trend,
            )
            fo = get_kr_foreign_ownership_trend(ticker, days_back=30)
            if fo:
                flow_data["foreign_ownership"] = fo
            sb = get_kr_short_balance_trend(ticker, days_back=30)
            if sb:
                flow_data["short_trend"] = sb
        except Exception as exc:
            log.debug("stock_snapshot: pykrx trends skipped: %s", exc)
        if flow_data:
            out.setdefault("kr", {})["flow"] = flow_data
        return out

    # ⚠️ lockup·dilution 을 한 task 에 **순차로** 묶어 뒀더니 2026-08-21 VM
    # 계측에서 `kr:fsc.risk` 가 중앙값 21.26초로 `enrich:KR`(22.24초) 전체를
    # 지배했다 — 둘은 서로 독립인데 합이 벽시계에 실렸다(#92 '병렬이면 합이
    # 아니라 최대값'). 나누면 max() 가 되고, 어느 쪽이 느린지도 계측에
    # 따로 찍힌다(한 이름 아래 묶으면 다음 라운드에 또 못 짚는다, #69).
    def _t_fsc_lockup() -> dict:
        from bot.fsc_client import fsc_key_ready
        if not fsc_key_ready():
            return {}
        try:
            from bot.fsc_client import lockup_releases as fsc_lockup
            lr = fsc_lockup(ticker, lookback_days=7)
            return {"kr": {"lockup_releases": lr}} if lr else {}
        except Exception as exc:
            log.debug("stock_snapshot: FSC lockup skipped: %s", exc)
            return {}

    def _t_fsc_dilution() -> dict:
        from bot.fsc_client import fsc_key_ready
        if not fsc_key_ready():
            return {}
        try:
            from bot.fsc_client import dilution_events as fsc_dilution
            de = fsc_dilution(ticker, lookback_days=10)
            return {"kr": {"dilution_events": de}} if de else {}
        except Exception as exc:
            log.debug("stock_snapshot: FSC dilution skipped: %s", exc)
            return {}

    def _t_krx_shares() -> dict:
        """거래소 **등록 주식수** — 주당지표의 분모다(사다리는 모듈 함수)."""
        q = kr_registry_shares(ticker)
        return {"kr": {"krx_quote": q}} if q.get("shares") else {}

    def _t_share_totals() -> dict:
        """주식의 총수 현황(DART) — **BPS 분모**용 유통주식수(자사주 차감).

        FnGuide 산식(사용자 2026-08-23): BPS = (지배주주지분)자본총계 /
        수정기말발행주식수(보통주+우선주, **자사주차감**). 상장주식수로
        나누면 자사주가 많은 회사에서 BPS 가 과대계상된다.
        """
        from bot.dart_client import DartClient
        d = DartClient()
        code = ticker.split(".")[0]
        st = d.get_share_totals(code)
        # 분기별 이력 — **EPS 분모(수정평균 발행주식수)** 의 재료다.
        # 주식수가 기중에 변한 회사에서만 기말과 갈린다.
        ser = d.get_share_totals_series(code)
        out: dict = {}
        if st:
            out["share_totals"] = st
        if ser:
            out["share_totals_series"] = ser
        return {"kr": out} if out else {}

    def _t_naver_val() -> dict:
        """네이버(FnGuide) 투자지표 — **선행 PER 의 원천**(사용자 2026-08-23).

        yfinance 는 국내 종목의 `forwardEps` 를 안 줘서 화면이 `PER (선행)
        5.50x` 옆에 `EPS (선행) —` 을 띄웠다 — 눈으로 나눠 볼 수 없는 행이다
        (#33). 네이버는 추정PER·추정EPS 를 **둘 다** 준다.
        """
        from bot.naver_finance_client import get_naver_valuation
        nv = get_naver_valuation(ticker)
        return {"kr": {"naver_val": nv}} if nv else {}

    def _t_krx_alert() -> dict:
        out: dict = {}
        from bot.krx_alert_client import get_krx_alert
        alert = get_krx_alert()
        status = alert.get_status(ticker)
        if status and (status.get("suspended") or status.get("admin")
                       or status.get("overheating") or status.get("warning_level")):
            out.setdefault("kr", {})["market_alert"] = status
        return out

    def _t_fnguide() -> dict:
        # A3(2026-06-16): yfinance 컨센서스 유무와 무관하게 항상 수집 →
        # 대시보드가 월가(yfinance)와 현지(FnGuide) 컨센서스를 병기. 12h
        # 디스크 캐시라 라이브 오버레이 재조회 비용 ~0.
        out: dict = {}
        from bot.fnguide_consensus import fetch_consensus as fnguide_fetch
        fg = fnguide_fetch(ticker)
        if fg and fg.get("target_mean"):
            out.setdefault("kr", {})["consensus"] = {
                "source": "FnGuide",
                "target_mean": fg["target_mean"],
                "rating": fg.get("rating"),
                "n_analysts": fg.get("n_analysts"),
            }
        # 어닝서프라이즈(영업이익·당기순이익 × 컨센서스/잠정치/Surprise/전년동기)
        # — 네이버 임베드(WISEreport) 기업현황의 서버사이드 res 객체. 12h 캐시라
        # 라이브 오버레이 재조회 비용 ~0. graceful(무커버리지/실패 시 미저장).
        try:
            from bot.wisereport_earnings import fetch_earnings_surprise
            es = fetch_earnings_surprise(ticker)
            if es and es.get("periods"):
                out.setdefault("kr", {})["earnings_surprise"] = es
        except Exception as exc:
            log.debug("stock_snapshot: wisereport earnings skipped: %s", exc)
        return out

    def _t_research() -> dict:
        # Naver 1차 → 한경 폴백/머지 — 진짜 의존성이라 task 내부 순차.
        out: dict = {}
        _kr_research = None
        try:
            from bot.naver_research_client import fetch_research
            _kr_research = fetch_research(ticker)
        except Exception as exc:
            log.debug("stock_snapshot: Naver research skipped: %s", exc)
        _naver_hollow = (_kr_research and _kr_research.get("reports")
                         and not any(r.get("target") or r.get("rating")
                                     for r in _kr_research["reports"]))
        if not (_kr_research and _kr_research.get("reports")) or _naver_hollow:
            try:
                from bot.hk_consensus_client import fetch_consensus as hk_fetch
                _hk = hk_fetch(ticker)
            except Exception as exc:
                log.debug("stock_snapshot: HanKyung consensus skipped: %s", exc)
                _hk = None
            if _hk and _hk.get("reports"):
                if _naver_hollow:
                    _hk_map = {(r.get("date"), r.get("broker")): r
                               for r in _hk["reports"]}
                    for r in _kr_research["reports"]:
                        match = _hk_map.get((r.get("date"), r.get("broker")))
                        if match:
                            if not r.get("target") and match.get("target"):
                                r["target"] = match["target"]
                            if not r.get("rating") and match.get("rating"):
                                r["rating"] = match["rating"]
                    if not any(r.get("target") or r.get("rating")
                               for r in _kr_research["reports"]):
                        _kr_research = _hk
                else:
                    _kr_research = _hk
        if _kr_research:
            if _kr_research.get("reports"):
                out.setdefault("kr", {})["research_reports"] = _kr_research["reports"]
                from bot.targets import keep as _keep_targets
                _keep_targets(ticker, naver=_kr_research["reports"])
            if _kr_research.get("target_price"):
                # A3: yfinance 유무 무관 항상. consensus 는 FnGuide 우선 —
                # 병합 순서(setdefault)가 보장(FnGuide 먼저 set 되면 유지).
                out.setdefault("kr", {})["consensus"] = {
                    "source": "Naver Finance",
                    "target_mean": _kr_research["target_price"],
                    "rating": _kr_research.get("rating"),
                    "n_analysts": _kr_research.get("analyst_count"),
                    "last_report_date": _kr_research.get("last_report_date"),
                }
        return out

    def _t_dividends() -> dict:
        out: dict = {}
        _collect_dividends(ticker, out)
        return out

    # 병합 순서 = 원래 직렬 블록 순서 (corp_reg_no DART 우선, consensus
    # FnGuide 우선 등 기존 우선순위가 setdefault 병합으로 그대로 재현).
    # ⚠️ 이름을 붙인다. `enrich:KR` 이 19.1초인데(2026-08-21 실측) **어느
    # task 가 그 시간을 먹는지** 알 방법이 없었다 — 이미 병렬이라 합이
    # 아니라 **최대값 하나**가 지배하는데, 이름이 없으면 그걸 못 짚는다
    # (실수 #69: 느린 곳을 고치려면 재는 것부터).
    # ⚠️ 풀 크기(8) < task 수(12) 라 **두 물결**로 돈다 — 벽시계는
    # `max(1차 물결) + max(2차 물결)` 이다. 이것도 계측이 있어야 보인다.
    tasks = [("dart.company", _t_dart_company), ("fsc.item", _t_fsc_item),
             ("dart.insider", _t_dart_insider),
             ("dart.disclosures", _t_dart_disclosures),
             ("dart.financials", _t_dart_financials),
             ("fsc.minority", _t_fsc_minority), ("flow(KIS+pykrx)", _t_flow),
             ("fsc.lockup", _t_fsc_lockup),
             ("fsc.dilution", _t_fsc_dilution), ("krx.alert", _t_krx_alert),
             ("krx.shares", _t_krx_shares), ("naver.val", _t_naver_val),
             ("dart.share_totals", _t_share_totals),
             ("fnguide", _t_fnguide), ("research", _t_research),
             ("dividends", _t_dividends)]

    def _run(name, fn):
        _t0 = time.time()
        try:
            return fn()
        finally:
            _TIMING.set(ticker, f"kr:{name}", time.time() - _t0)

    results: list[dict | None] = []
    try:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            futs = [pool.submit(_run, nm, fn) for nm, fn in tasks]
            for fut in futs:
                try:
                    results.append(fut.result(timeout=60))
                except Exception as exc:
                    log.debug("stock_snapshot: KR task skipped: %s", exc)
                    results.append(None)
    except Exception:
        results = []
        for nm, fn in tasks:   # 풀 실패 — 직렬 폴백 (동작 동일)
            try:
                results.append(_run(nm, fn))
            except Exception as exc:
                log.debug("stock_snapshot: KR task skipped: %s", exc)
                results.append(None)

    for out in results:
        if not out:
            continue
        for k, v in out.items():
            if k == "kr":
                kr = snap.setdefault("kr", {})
                for sk, sv in v.items():
                    kr.setdefault(sk, sv)
            else:
                snap.setdefault(k, v)

    # ── Naver 뉴스 폴백 — 풀 **종료 후** 직렬 (의도된 의존성: 한국어
    # 검색어를 위해 위 _t_dart_company 가 병합해 둔 kr.corp_name 을 읽음.
    # 풀 안에 넣으면 corp_name 없이 검색해 품질 저하). ~1-2초 추가일 뿐
    # 전체는 여전히 직렬 8-20초 → 병렬 max+뉴스 ~4-7초.
    _collect_news_fallback(ticker, snap)


# ⚠️ 릴레이할 XBRL 팩트 필드 — **화면이 쓰는 건 여기 실린 것뿐**이다.
# `start` 를 빠뜨려 '최근 분기' 열이 기간을 못 찍고 있었다(NVDA 실측
# 2026-08-24: `10-Q · 2026-04-26` — 시작일 없음). 계산은 원본 배열로 하지만
# **표시는 릴레이된 값만** 본다(#20 배선은 태워야 보인다 · #43 화면이 말해야).
_XBRL_ANNUAL_KEYS = ("val", "fy", "start", "end", "form")
_XBRL_LATEST_KEYS = ("val", "fy", "start", "end", "fp", "form", "restored")


def slim_xbrl(metrics: dict | None) -> dict:
    """EDGAR `get_key_financials` 결과 → 스냅샷에 실을 **얇은** dict.

    순수 함수 — 어떤 필드가 화면까지 가는지 값으로 검증할 수 있게 뺐다(#41).
    """
    out: dict = {}
    for key, m in (metrics or {}).items():
        entry: dict = {}
        for slot, keys in (("annual", _XBRL_ANNUAL_KEYS),
                           ("latest", _XBRL_LATEST_KEYS)):
            src = (m or {}).get(slot)
            if src:
                entry[slot] = {k: src.get(k) for k in keys}
        entry["unit"] = (m or {}).get("unit", "USD")
        if entry.get("annual") or entry.get("latest"):
            out[key] = entry
    return out


def _enrich_us(ticker: str, snap: dict) -> None:
    """Add US-specific data from SEC EDGAR to an existing snapshot dict."""
    # ── SEC XBRL multi-year financials ────────────────────────────
    try:
        from bot.edgar_client import get_key_financials
        kf = get_key_financials(ticker)
        if kf and kf.get("metrics"):
            financials = slim_xbrl(kf["metrics"])
            if financials:
                snap.setdefault("us", {})["xbrl"] = financials
    except Exception as exc:
        log.debug("stock_snapshot: EDGAR financials skipped: %s", exc)

    # ── SEC 8-K disclosures (공시) ───────────────────────────────
    try:
        from bot.edgar_client import get_recent_8k
        filings = get_recent_8k(ticker, days=60, top_n=20)
        if filings:
            disc_rows = []
            for f in filings:
                labels = f.get("items_labels", [])
                title = " / ".join(labels) if labels else f.get("items_raw", "8-K")
                disc_rows.append({
                    "date": f.get("date", ""),
                    "title": title,
                    "url": f.get("url", ""),
                    "reporter": "SEC 8-K",
                })
            snap.setdefault("us", {})["disclosures"] = disc_rows
    except Exception as exc:
        log.debug("stock_snapshot: EDGAR 8-K skipped: %s", exc)

    # ── SEC Form 4 insider trades ─────────────────────────────────
    try:
        from bot.edgar_client import get_recent_form4
        f4 = get_recent_form4(ticker, days=60, top_n=10)
        if f4:
            snap.setdefault("us", {})["insider_trades"] = f4
    except Exception as exc:
        log.debug("stock_snapshot: EDGAR Form 4 skipped: %s", exc)

    # ── SEC 13F 기관플로우 (2026-07-26, 미국전용 — bot/edgar_13f.py 독스트링
    # 참조) — 대표 기관투자자(현재 버크셔 해서웨이)의 최근 2개 분기 13F 대비
    # 이 종목 보유변화. 회사명 substring 매칭(CUSIP 매핑 소스 없음, 문서화된
    # 한계) — SEC company_tickers.json 의 공식 title 을 매칭명으로 사용.
    try:
        from bot.edgar_13f import get_13f_flow
        from bot.edgar_client import sec_ticker_names
        name = sec_ticker_names().get(ticker.upper())
        if name:
            flow = get_13f_flow(name)
            if flow and flow.get("action") != "NOT_HELD":
                snap.setdefault("us", {})["institutional_13f"] = flow
    except Exception as exc:
        log.debug("stock_snapshot: 13F flow skipped: %s", exc)


def _enrich_jp(ticker: str, snap: dict) -> None:
    """Add JP-specific data from EDINET to an existing snapshot dict."""
    # ── EDINET disclosures (公示) ─────────────────────────────────
    try:
        from bot.edinet_client import get_edinet
        ed = get_edinet()
        if ed:
            disclosures = ed.get_recent_disclosures(ticker, days_back=60, limit=20)
            if disclosures:
                snap.setdefault("jp", {})["disclosures"] = disclosures
    except Exception as exc:
        log.debug("stock_snapshot: EDINET disclosures skipped: %s", exc)

    # ── EDINET 大量保有 (major holders / 5%+ ownership) ───────────
    try:
        from bot.edinet_client import get_edinet
        ed = get_edinet()
        if ed:
            holders = ed.get_major_holders(ticker, days_back=180)
            if holders:
                snap.setdefault("jp", {})["major_holders"] = holders[:15]
    except Exception as exc:
        log.debug("stock_snapshot: EDINET major holders skipped: %s", exc)

    # ── Kabutan consensus (yfinance 와 병기, A3 2026-06-16 무게이트) ──
    try:
        from bot.kabutan_consensus import fetch_consensus as kabutan_fetch
        kb = kabutan_fetch(ticker)
        if kb and kb.get("target_mean"):
            snap.setdefault("jp", {})["consensus"] = {
                "source": "Kabutan",
                "target_mean": kb["target_mean"],
                "rating": kb.get("rating"),
                "n_analysts": kb.get("n_analysts"),
                "last_report_date": kb.get("last_report_date"),
            }
    except Exception as exc:
        log.debug("stock_snapshot: Kabutan consensus skipped: %s", exc)

    # ── Kabutan 뉴스 폴백 (yfinance JP 뉴스 미커버) ───────────────
    _collect_news_fallback(ticker, snap)

    # ── yfinance dividends (universal) ────────────────────────────
    _collect_dividends(ticker, snap)


def _enrich_tw(ticker: str, snap: dict) -> None:
    """Add TW-specific data from MOPS to an existing snapshot dict."""
    # ── MOPS 重大訊息 (material disclosures) ──────────────────────
    try:
        from bot.mops_client import get_mops
        mops = get_mops()
        if mops:
            disclosures = mops.get_recent_disclosures(ticker, days_back=60, limit=20)
            if disclosures:
                snap.setdefault("tw", {})["disclosures"] = disclosures
    except Exception as exc:
        log.debug("stock_snapshot: MOPS disclosures skipped: %s", exc)

    # ── MOPS 內部人持股 (insider holdings) ─────────────────────────
    try:
        from bot.mops_client import get_mops
        mops = get_mops()
        if mops:
            insiders = mops.get_insider_holdings(ticker)
            if insiders:
                snap.setdefault("tw", {})["insider_holdings"] = insiders[:15]
    except Exception as exc:
        log.debug("stock_snapshot: MOPS insider holdings skipped: %s", exc)

    # ── FinMind 월매출 (TW 의무 공시, 원 단위) ─────────────────────
    try:
        from bot.finmind_client import fetch_monthly_revenue
        rev = fetch_monthly_revenue(ticker)
        if rev:
            snap.setdefault("tw", {})["monthly_revenue"] = rev
    except Exception as exc:
        log.debug("stock_snapshot: FinMind monthly revenue skipped: %s", exc)

    # ── FinMind PER/PBR (TWSE 원본) ──────────────────────────────
    try:
        from bot.finmind_client import fetch_per_pbr
        ppb = fetch_per_pbr(ticker)
        if ppb:
            snap.setdefault("tw", {})["per_pbr"] = ppb
    except Exception as exc:
        log.debug("stock_snapshot: FinMind PER/PBR skipped: %s", exc)

    # ── FinMind 분기 재무 요약 (B4 2026-06-16) — 손익/재무상태/현금흐름.
    # US SEC XBRL·KR DART 박스의 TW 등가물(밸류에이션 탭). 12h 캐시.
    try:
        from bot.finmind_client import fetch_tw_financials
        fin = fetch_tw_financials(ticker)
        if fin:
            snap.setdefault("tw", {})["financials"] = fin
    except Exception as exc:
        log.debug("stock_snapshot: FinMind financials skipped: %s", exc)

    # ── FinMind 외국인 보유 현황 (2026-06-16 정정) — VM probe 로 확인: FinMind
    # TaiwanStockShareholding 은 TDCC 보유구간 분산이 아니라 **외국인 투자 현황 +
    # 발행주식수**다(옛 'TDCC 분산' 가정은 오류 → 빈 표였음). 외국인 보유비율은
    # TW 핵심 수급 신호라 그대로 유용. 최신 1행만 보관.
    try:
        from bot.finmind_client import fetch_shareholding
        sh = fetch_shareholding(ticker)
        if sh and isinstance(sh, list):
            latest = max((r for r in sh if isinstance(r, dict)),
                         key=lambda r: r.get("date", ""), default=None)
            if latest and latest.get("ForeignInvestmentSharesRatio") is not None:
                snap.setdefault("tw", {})["foreign"] = {
                    "date": latest.get("date"),
                    "foreign_ratio": latest.get("ForeignInvestmentSharesRatio"),
                    "remain_ratio": latest.get("ForeignInvestmentRemainRatio"),
                    "shares_issued": latest.get("NumberOfSharesIssued"),
                }
    except Exception as exc:
        log.debug("stock_snapshot: FinMind foreign holding skipped: %s", exc)

    # ── cnyes 컨센서스 (yfinance 와 병기, A3 2026-06-16 무게이트) ──
    try:
        from bot.cnyes_consensus import fetch_consensus as cnyes_fetch
        cn = cnyes_fetch(ticker)
        if cn and cn.get("target_mean"):
            snap.setdefault("tw", {})["consensus"] = {
                "source": "鉅亨網",
                "target_mean": cn["target_mean"],
                "rating": cn.get("rating"),
                "n_analysts": cn.get("n_analysts"),
                "last_report_date": cn.get("last_report_date"),
            }
    except Exception as exc:
        log.debug("stock_snapshot: cnyes consensus skipped: %s", exc)

    # ── 鉅亨網 뉴스 폴백 (yfinance TW 뉴스 미커버) ────────────────
    _collect_news_fallback(ticker, snap)

    # ── yfinance dividends (universal) ────────────────────────────
    _collect_dividends(ticker, snap)


def _enrich_cn(ticker: str, snap: dict) -> None:
    """Add CN/HK-specific data from AKShare to an existing snapshot dict."""
    # ── AKShare 公告 (disclosures) ────────────────────────────────
    try:
        from bot.akshare_client import get_akshare
        ak = get_akshare()
        if ak:
            disclosures = ak.get_recent_disclosures(ticker, days_back=60, limit=20)
            if disclosures:
                snap.setdefault("cn", {})["disclosures"] = disclosures
    except Exception as exc:
        log.debug("stock_snapshot: AKShare disclosures skipped: %s", exc)

    # ── AKShare 主要流通股东 (major holders, A-share only) ─────────
    try:
        from bot.akshare_client import get_akshare
        ak = get_akshare()
        if ak:
            holders = ak.get_major_holders(ticker)
            if holders:
                snap.setdefault("cn", {})["major_holders"] = holders[:15]
    except Exception as exc:
        log.debug("stock_snapshot: AKShare major holders skipped: %s", exc)

    # ── AKShare ST/停牌 status ────────────────────────────────────
    try:
        from bot.akshare_client import get_akshare
        ak = get_akshare()
        if ak:
            risk: dict = {}
            if ak.is_st(ticker):
                risk["is_st"] = True
            if ak.is_suspended(ticker):
                risk["is_suspended"] = True
            if risk:
                snap.setdefault("cn", {})["risk_status"] = risk
    except Exception as exc:
        log.debug("stock_snapshot: AKShare ST/停牌 skipped: %s", exc)

    # ── AKShare 港股通 flow (market-wide) ─────────────────────────
    try:
        from bot.akshare_client import get_akshare
        ak = get_akshare()
        if ak:
            flow = ak.get_hsgt_flow_summary(days_back=5)
            if flow:
                snap.setdefault("cn", {})["hsgt_flow"] = flow
    except Exception as exc:
        log.debug("stock_snapshot: AKShare HSGT flow skipped: %s", exc)

    # ── AKShare 밸류에이션 (PER/PBR/PSR — yfinance CN/HK 미커버 보완, B3) ──
    try:
        from bot.akshare_client import get_akshare
        ak = get_akshare()
        if ak:
            val = ak.get_valuation(ticker)
            if val and (val.get("per") or val.get("pbr") or val.get("psr")):
                snap.setdefault("cn", {})["valuation"] = val
    except Exception as exc:
        log.debug("stock_snapshot: AKShare valuation skipped: %s", exc)

    # ── 东方财富 뉴스 폴백 (yfinance CN/HK 뉴스 미커버) ───────────
    _collect_news_fallback(ticker, snap)

    # ── yfinance dividends (universal) ────────────────────────────
    _collect_dividends(ticker, snap)


def _collect_news_fallback(ticker: str, snap: dict) -> None:
    """When yfinance .news is empty, route to the market's news client.

    yfinance covers US news well but barely touches KR/JP/TW/CN. Each
    market already has a news client used by the main analysis pipeline
    (Naver / Kabutan / cnyes / AKShare Eastmoney); all return the same
    {date, title, source, link, summary} schema. We map it to the
    snapshot news schema {title, publisher, link, date}. KR (Naver)
    titles are already Korean — tagged ``kr_native`` so the detail-page
    render skips the Gemini translation pass. Non-fatal: any failure
    leaves the (empty) news block untouched.
    """
    if snap.get("news"):
        return  # yfinance already populated it — nothing to backfill
    items = None
    kr_native = False
    g_query = ""   # query for the keyless Google News RSS fallback
    g_market = "US"
    try:
        if ticker.endswith((".KS", ".KQ")):
            from bot.naver_news_client import fetch_news
            from bot.market import kr_news_query_name, has_hangul
            # Korean news search needs the bare Korean brand ('네이버'),
            # not the legal suffix ('네이버(주)') or the DART English
            # registration ('NAVER' → 0 hits). Strip the corporate form;
            # prefer a Hangul name; ask DART for the Korean corp_name when
            # the snapshot only has the English one. (NAVER 0-news 2026-06-08)
            cand = kr_news_query_name(snap.get("kr", {}).get("corp_name"))
            if not has_hangul(cand):
                try:
                    from bot.dart_client import get_dart
                    dart = get_dart()
                    ko = dart.news_search_name(ticker) if dart else None
                    if ko and has_hangul(ko):
                        cand = ko
                except Exception:
                    pass
            query = (cand or kr_news_query_name(snap.get("long_name")) or "").strip()
            g_query, g_market, kr_native = query, "KR", True
            if query:
                items = fetch_news(query, days_back=28, max_items=10)
        elif ticker.endswith(".T"):
            from bot.kabutan_news import fetch_news
            items = fetch_news(ticker.split(".")[0], days_back=28, max_items=10)
            g_query, g_market = (snap.get("long_name") or ticker.split(".")[0]), "JP"
        elif ticker.endswith((".TW", ".TWO")):
            from bot.cnyes_client import fetch_news
            items = fetch_news(ticker.split(".")[0], days_back=28, max_items=10)
            g_query, g_market = (snap.get("long_name") or ticker.split(".")[0]), "TW"
        elif ticker.endswith((".SS", ".SZ", ".BJ", ".HK")):
            from bot.akshare_client import get_akshare
            ak = get_akshare()
            if ak:
                items = ak.fetch_news(ticker, days_back=28, max_items=10)
            g_query = snap.get("long_name") or ""
            g_market = "HK" if ticker.endswith(".HK") else "CN"
        else:
            g_query, g_market = (snap.get("long_name") or ticker), "US"
    except Exception as exc:
        log.debug("stock_snapshot: news fallback skipped for %s: %s", ticker, exc)
    # Keyless Google News RSS fallback — fires whenever the market-specific
    # source returned nothing (invalid Naver key / moved scrape / rate
    # limit). Surfaced 2026-06-08: NAVER's Naver-API key was auth-failing
    # (errorCode 024), so KR news was empty everywhere; this restores it
    # without depending on the broken key. Universal — every market.
    if not items and g_query:
        try:
            from bot.google_news_client import fetch_news as g_fetch, locale_for_market
            hl, gl, ceid = locale_for_market(g_market)
            items = g_fetch(g_query, days_back=28, max_items=10,
                            lang=hl, country=gl, ceid=ceid)
            # KR/JP/TW/CN Google News titles are in the local language →
            # tag kr_native only for KR so the renderer skips translation
            # for already-Korean titles (other markets still translate).
            kr_native = kr_native and g_market == "KR"
        except Exception as exc:
            log.debug("stock_snapshot: google news fallback skipped for %s: %s", ticker, exc)
    if not items:
        return
    rows: list[dict] = []
    for it in items:
        title = (it.get("title") or "").strip()
        if not title:
            continue
        entry = {
            "title": title,
            "publisher": it.get("source", ""),
            "link": it.get("link", ""),
            "date": it.get("date", ""),
        }
        if kr_native:
            entry["kr_native"] = True
        rows.append(entry)
    if rows:
        snap["news"] = rows


def _collect_dividends(ticker: str, snap: dict) -> None:
    """Collect yfinance dividends — shared helper for all markets."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
        divs = t.dividends
        if divs is not None and not divs.empty:
            rows = []
            for idx, val in divs.tail(12).items():
                if hasattr(idx, "strftime"):
                    rows.append({"date": idx.strftime("%Y-%m-%d"),
                                 "amount": round(float(val), 4)})
            if rows:
                snap["dividends"] = rows
    except Exception as exc:
        log.debug("stock_snapshot: dividends skipped for %s: %s", ticker, exc)


def _df_to_rows(df, max_periods: int = 5) -> list[dict]:
    """Convert a yfinance financial DataFrame to compact row dicts.

    Columns are fiscal period dates, index is line-item names.
    Returns [{period, item1, item2, ...}, ...] newest-first.
    """
    if df is None or df.empty:
        return []
    rows: list[dict] = []
    for col in list(df.columns)[:max_periods]:
        entry: dict = {}
        if hasattr(col, "strftime"):
            entry["period"] = col.strftime("%Y-%m-%d")
        else:
            entry["period"] = str(col)[:10]
        for item in df.index:
            v = df.at[item, col]
            if v is not None and str(v) != "nan":
                entry[item] = round(float(v), 2) if isinstance(v, float) else int(v)
        rows.append(entry)
    return rows


# ⚠️ **KR DART 재무 스키마 버전.** 아카이브에 저장된 kr.financials* 는
# 수집 당시 로직의 산물이다 — 계정 우선순위나 비율 규칙을 고쳐도 이미
# 분석한 종목 화면은 영원히 옛 값이다(실수 #18, peer_comps 와 같은
# 실패모드). 대시보드가 이 버전을 대조해 낡은 것만 다시 받는다.
#   v1 (2026-08-19) 구성요소 매출 = 비율 억제 + 계정 랭킹(표준 태그·이름 정규화)
#   v2 (2026-08-19) 총액 미공시사(증권·은행·보험) 매출을 FnGuide 총액으로 보강
#   v3 (2026-08-19) FnGuide 컬럼 매핑 수정 — v2 는 파서가 못 읽어 보강이 0건이었다
#   v9 (2026-08-21) FCF(= 영업활동현금흐름 − |CAPEX|) 추가 — 밸류에이션 표·분기 차트
#   v11 (2026-08-24) 분기 표 4→5칸 · 연간 표 3→5칸(사용자 요청) — 아카이브에
#       구워진 payload 는 옛 길이라 다시 받아야 화면이 5칸이 된다(#18)
# 사용자 2026-08-24: "분기별 재무추이를 최근 5분기, 재무 추이(연도별) 을
# 똑같이 5년으로" — 재무제표 탭이 이미 분기 5개를 그리므로 두 탭의 열 수가
# 맞는다.
_Q_TABLE = 5          # 분기 표에 보여줄 분기 수
_TTM_LEAD = 3         # TTM(4분기 합)을 첫 칸부터 채우려면 앞서 필요한 분기 수
_Y_TABLE = 5          # 연간 표에 보여줄 연도 수
_Y_LEAD = 1           # ROE 평균분모의 '전기' 를 위해 한 해 더 받는다(#44a
                      # 경계값 요청 금지 — 정확히 5년만 받으면 가장 오래된
                      # 해가 늘 기말 분모로 떨어진다)
_KR_FIN_SCHEMA_VER = 11


def kr_fin_signature() -> str:
    """이 payload 를 만드는 **모듈의 소스 지문** — 손으로 올리는 버전 상수를
    대신한다.

    ⚠️ 이 레포에서 같은 실패가 **다섯 번째**다(#18 아카이브 · #21b 파싱 캐시 ·
    #95 재무 캐시 v4·v5 · #124 렌더 캐시 · 그리고 2026-08-23 여기: ROE 산식을
    평균 분모로 고치고 `_KR_FIN_SCHEMA_VER` 를 안 올려 기아 화면이 12.3% 그대로
    였다). 규율로 기억할 일을 **구조로** 옮긴다(#119 와 같은 처방).

    지문이 바뀌면 아카이브에 구워진 값이 다음 조회에서 다시 수집된다. 비용은
    유계다 — DART 조회는 7일 디스크 캐시(`_FIN_CACHE_VER`)라 대부분 캐시 히트다.
    """
    import hashlib
    from pathlib import Path
    h = hashlib.sha1()
    for mod in ("stock_snapshot.py", "dart_client.py"):
        try:
            h.update(Path(__file__).with_name(mod).read_bytes())
        except Exception:                                      # noqa: BLE001
            return ""              # 못 읽으면 지문을 주장하지 않는다(#54)
    return h.hexdigest()[:12]


# DART 재무에서 스냅샷으로 **릴레이할 계정** — 세 곳(연간 compact·연간
# 시계열·분기)이 같은 목록을 따로 적고 있었다. 한 곳만 고치면 나머지가
# 조용히 빠진다(#24 열거형) — 상수 하나에서 도출한다.
_KR_FIN_RELAY_KEYS = ("매출", "영업이익", "당기순이익", "자산총계",
                      "부채총계", "자본총계", "재고자산", "FCF",
                      "지배주주순이익", "지배주주자본", "비지배지분",
                      "비지배순이익")


def _yr(e) -> int | None:
    """항목의 회계연도(정수) — 못 읽으면 None."""
    v = (e or {}).get("year")
    if isinstance(v, int):
        return v
    try:
        return int(str(v)[:4])
    except (TypeError, ValueError):
        return None


def consecutive_tail(ts: list, n: int) -> list:
    """오래된→최신 목록에서 **최신부터 연속한** 최대 n 개.

    ⚠️ 왜(2026-08-24 현대이지웰 090850.KQ, 사용자 "왜 2021 이 아니라 2020 가
    나온거지?"): 원천이 FY2021 을 안 줘 `ts[-5:]` 가 `FY2020 · FY2022 …` 를
    실었고, 그 FY2022 의 '전기'가 2년 전인 FY2020 이 됐다(#29·#168 인접
    판정은 간격을 재야 한다). 빠진 해를 메우지 않고 **창을 짧게** 잡는다 —
    화면은 개수를 제목에서 파생하므로 '최근 4년'이라고 정직하게 적는다.
    """
    if not ts:
        return []
    run = [ts[-1]]
    for e in reversed(ts[:-1]):
        if len(run) >= n:
            break
        y, y0 = _yr(e), _yr(run[0])
        if y is None or y0 is None or y != y0 - 1:
            break
        run.insert(0, e)
    return run


def _note_dart_keyless(out: dict, dart, got, section: str) -> None:
    """DART 에서 아무것도 못 받았고 **그 이유가 키 부재**면 스냅샷의 **그 칸**에
    적는다(`kr.dart_keyless_<칸>` — `dart_client.mark_keyless`) — 화면이 그 칸에
    사유를 말한다(#43·#82). 칸마다 따로다: 한 칸의 키 부재가 키로 받아 정말 빈
    다른 칸의 사유가 되면 거짓이다(실수 #429 리뷰 F7). 받은 게 있으면 적지
    않는다: 메서드가 키 없이도 디스크 캐시로 답할 수 있다(실수 #428 — 그 답을
    막지 않고, 빈손일 때만 키를 묻는다)."""
    if got:
        return
    from bot.dart_client import dart_ready, mark_keyless
    if not dart_ready(dart):
        mark_keyless(out.setdefault("kr", {}), section)


def collect_kr_financials(ticker: str, *, why: list | None = None) -> dict:
    """DART 재무(연간·시계열·분기) 수집 → {"kr": {...}}.

    ⚠️ 원래 스냅샷 빌더 안의 중첩 함수였다. **아카이브에 구워진 값을
    다시 받으려면** 밖에서도 부를 수 있어야 한다(실수 #18) — 이미
    분석한 종목은 재분석 전까지 옛 계정·옛 비율을 그대로 보여준다.

    `why` 리스트를 넘기면 현년 재무(`kr.financials`)가 비었을 때 그 사유를
    덧붙인다(`dart_client.get_normalized_financials(why=)` — 원천이 '없다' 고
    답했나 · 답을 못 들었나, 실수 #430). 호출부가 다시 물을 간격을 그걸로 정한다.
    """
    # 현년 + 3개년 시계열 — 같은 DART 재무 API 라 한 task 에서 순차.
    out: dict = {}
    from bot.dart_client import dart_ready, get_dart, mark_keyless
    from datetime import datetime as _dt
    dart = get_dart()
    if not dart_ready(dart):
        # 화면이 K-IFRS 칸에 사유를 말하고, 키가 생기면 다시 받는다(#43·#18 —
        # `dashboard._e_kr_financials` 가 이 표식을 본다).
        mark_keyless(out.setdefault("kr", {}), "financials")
        if why is not None:
            why.append("키 없음")
        return out
    # 사유를 바라는 호출부만 `why=` 를 넘긴다 — 옛 모양(인자 없는 호출)은 그대로
    # 두어, 그 모양만 아는 대역·래퍼가 깨지지 않는다.
    fin = (dart.get_normalized_financials(ticker, why=why) if why is not None
           else dart.get_normalized_financials(ticker))
    # 1~4월엔 작년 사업보고서가 아직 없는 회사가 대부분이다(2027-01-01 — 해가 바뀐 날
    # 모든 국내 종목의 연간 재무 칸이 빈다). 그 앞 해로 물러선다 · 연도는 `year` 로 표시된다.
    from bot.dart_client import annual_pending
    from datetime import timedelta as _td, timezone as _tz
    _today = _dt.now(_tz(_td(hours=9))).date()
    _late = annual_pending(_today)
    if _late and not (fin and fin.get("financials")):
        fin = dart.get_normalized_financials(ticker, year=_today.year - 2)
        if fin and fin.get("financials") and why is not None:
            why.clear()
    if fin and fin.get("financials"):
        compact = {"year": fin.get("year"), "fs_div": fin.get("fs_div")}
        for k in _KR_FIN_RELAY_KEYS:
            v = fin["financials"].get(k)
            if v is not None:
                compact[k] = v
        ratios = fin.get("ratios", {})
        for k in ("영업이익률", "순이익률", "ROE", "ROA", "ROIC",
                  "부채비율", "유동비율"):
            v = ratios.get(k)
            if v is not None:
                compact[k] = v
        # 구성요소 계정('이자수익' 등)이 매출 승자였으면 그 사실을 실어
        # 보낸다 — 총매출이 아닌 값이 '매출'로 표기되는 것을 막는다
        # (사용자 2026-08-16 B안, VM probe 로 메리츠금융지주 확인).
        _comp = fin["financials"].get("_component_accounts")
        if _comp:
            compact["_component_accounts"] = dict(_comp)
        out.setdefault("kr", {})["financials"] = compact
    current_year = _dt.now().year
    _years = list(range(current_year - 1,
                        current_year - 1 - (_Y_TABLE + _Y_LEAD + (1 if _late else 0)), -1))
    # 연간 조회는 해마다 서로 독립인데 **직렬**이었다 — 병렬로 미리 받아
    # 디스크 캐시에 넣어 둔다(아래 루프는 그대로, 두 번째 호출은 0초).
    # 2026-08-21 계측: `kr:dart.financials` 가 enrich:KR 을 지배했다.
    try:
        from bot.pool import map_bounded
        map_bounded(lambda y: dart.get_normalized_financials(ticker, year=y),
                    _years)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("stock_snapshot: 연간 재무 미리받기 건너뜀: %s", exc)
    ts = []
    for yr in _years:
        fin = dart.get_normalized_financials(ticker, year=yr)
        if fin and fin.get("financials"):
            entry = {"year": fin.get("year"), "fs_div": fin.get("fs_div")}
            for k in _KR_FIN_RELAY_KEYS:
                v = fin["financials"].get(k)
                if v is not None:
                    entry[k] = v
            _comp = fin["financials"].get("_component_accounts")
            if _comp:
                entry["_component_accounts"] = dict(_comp)
            ratios = fin.get("ratios", {})
            for k in ("영업이익률", "순이익률", "ROE", "ROA",
                      "부채비율", "유동비율"):
                v = ratios.get(k)
                if v is not None:
                    entry[k] = v
            ts.append(entry)
    if ts:
        # ⚠️ ROE·ROA 를 **평균 분모**로 다시 만든다(FnGuide 산식, 사용자
        # 2026-08-23). 연도별 표만 고치고 기업 탭을 두면 같은 지표가 두
        # 화면에서 갈린다(#38·#147) — 그래서 최신 연도 값을 `financials`
        # 로도 옮긴다. 오래된→최신으로 정렬해야 '전기' 가 맞는다.
        ts.sort(key=lambda it: it.get("year") or 0)
        try:
            from bot.dart_client import apply_annual_returns
            apply_annual_returns(ts)
            _cur = out.get("kr", {}).get("financials") or {}
            for it in ts:
                if _cur and it.get("year") == _cur.get("year"):
                    for k in ("ROE", "ROA", "_returns_basis"):
                        if it.get(k) is not None:
                            _cur[k] = it[k]
                    break
        except Exception as exc:                               # noqa: BLE001
            log.warning("collect_kr_financials %s: 평균분모 ROE 실패: %s",
                        ticker, exc)
        # 기준으로만 받은 여분 연도는 잘라낸다(표는 _Y_TABLE 개).
        # ⚠️ **연속한 해만** 싣는다. 원천이 한 해를 안 주면 `ts[-N:]` 이
        # 두 해 건너뛴 연도를 끌어와, 표가 `FY2020 · FY2022 · …` 로 뜨고
        # 그 FY2022 의 '전기'가 FY2020 이 된다(2026-08-24 현대이지웰
        # 090850.KQ 실측 — 사용자 "왜 2021 이 아니라 2020 가 나온거지?").
        # 빠진 해를 조용히 메우지 않고 **창을 짧게** 잡는다(#29 빈칸이 낫다).
        out.setdefault("kr", {})["financials_ts"] = consecutive_tail(
            ts, _Y_TABLE)
    # 분기별 시계열(_Q_TABLE 개) — 밸류에이션 탭 "분기별 재무추이"용
    # (bot.dart_quarterly, 사용자 2026-08-16). 연도별 시계열과 동일
    # 항목만 저장(렌더 쪽 표 구성을 그대로 재사용하기 위함).
    try:
        from bot.dart_quarterly import get_quarterly_series
        # ⚠️ 표에 보여줄 분기보다 **더 받는다**(사용자 2026-08-19):
        # ROE(TTM)는 앞선 3분기가 있어야 계산되므로 표시분만 받으면
        # **맨 오른쪽 한 칸만** 값이 있고 나머지는 빈칸이 된다(실제로 그랬다).
        # 저장은 마지막 _Q_TABLE 개만 — 다른 화면(분기 추이 차트 등)의 길이를
        # 바꾸지 않으면서 표시 구간 전부에 TTM 을 채운다.
        q_series = get_quarterly_series(dart, ticker, n=_Q_TABLE + _TTM_LEAD)
        if q_series:
            q_ts = []
            for q in q_series[-_Q_TABLE:]:
                qentry = {"label": q["label"], "year": q["year"],
                         "quarter": q["quarter"], "fs_div": q["fs_div"]}
                for k in _KR_FIN_RELAY_KEYS:
                    v = q["financials"].get(k)
                    if v is not None:
                        qentry[k] = v
                for k in ("영업이익률", "순이익률", "ROE", "ROA",
                          "부채비율", "유동비율", "_returns_basis"):
                    v = q["ratios"].get(k)
                    if v is not None:
                        qentry[k] = v
                # 이상치 플래그 전량 릴레이 — 하나라도 빠뜨리면 대시보드
                # 배지·각주가 dead code 가 되고 '—' 의 이유가 사라진다
                # (2026-08-16 독립 리뷰: 계정 불일치 플래그가 누락돼 있었음).
                relay_anomaly_fields(q["financials"], qentry)
                _c = q["financials"].get("_component_accounts")
                if _c:
                    qentry["_component_accounts"] = dict(_c)
                q_ts.append(qentry)
            if q_ts:
                out.setdefault("kr", {})["financials_q"] = q_ts
    except Exception as exc:
        log.debug("stock_snapshot: DART quarterly financials skipped: %s", exc)
    _apply_revenue_fallback(ticker, out.get("kr") or {})
    _attach_kr_ev_ebitda(ticker, out)
    if out.get("kr"):
        out["kr"]["financials_ver"] = _KR_FIN_SCHEMA_VER
        _sig = kr_fin_signature()
        if _sig:
            out["kr"]["financials_sig"] = _sig
    return out


def _attach_kr_ev_ebitda(ticker: str, out: dict) -> None:
    """국내 EV/EBITDA — yfinance 가 안 주면 네이버(FnGuide) 값을 실어 둔다.

    사용자 2026-08-27 "A로. 중요한 지표 아니니까" — EBITDA 를 화면에 싣는
    ⓑ(현재가 연동 재계산) 대신 벤더값 + 출처 표기. 값은 FnGuide 산정 시점
    기준이라 '조회 시점 주가' 규칙 **밖**이고, 그래서 렌더가 기준 라벨을
    반드시 붙인다(#34). fetch 는 12h 디스크 캐시 — 매출 총액 보강이 이미
    데워 둔 경우 HTTP 0회다. yfinance 가 값을 주면 그걸 존중한다."""
    if out.get("enterpriseToEbitda") is not None:
        return
    kr = out.get("kr")
    if not isinstance(kr, dict):
        return                            # KR 스냅샷이 아니다
    try:
        # ⚠️ 원천 교체(2026-08-27 프로브 v2 실측): cF1001 요약표엔 EV/EBITDA
        # 행 자체가 없다 — c1010001 '주요지표' 표가 원천이고 (E) 칸이
        # 네이버가 최신 주가·컨센서스로 갱신하는 값이다.
        from bot.wisereport_financials import fetch_ev_ebitda
        got = fetch_ev_ebitda(ticker)
    except Exception as exc:                            # noqa: BLE001
        log.debug("stock_snapshot: EV/EBITDA(FnGuide) 건너뜀 %s: %s",
                  ticker, exc)
        return
    if got:
        kr["ev_ebitda_naver"] = {"value": got[0], "period": got[1]}


def _apply_revenue_fallback(ticker: str, kr: dict) -> None:
    """총액 계정을 안 주는 회사(증권·은행·보험)의 매출을 FnGuide 총액으로.

    ⚠️ **한 표 안에서 기준을 섞지 않는다**(사용자 2026-08-19 NH투자증권):
    옛 코드는 기간마다 독립적으로 채워, 분기 표가 `26,840억 · 48,641억 ·
    81,720억 · 5,787억` 이 됐다 — 앞 세 칸은 총액인데 마지막만 이자수익이라
    한 행에 두 기준이 섞였고, 행 이름은 '이자수익' 하나였다. 그래서 연간
    묶음과 분기 묶음을 **각각 전부-아니면-전무**로 채운다(`fill_series`).
    연간이 되고 분기가 안 되는 건 정상 — 서로 다른 표라 섞이지 않는다.

    검산은 `kr_revenue_fallback` 안에 있다 — 기간 일치·영업이익 교차 확인·
    총액>구성요소. 페이지는 묶음당 1회만 받는다(헬퍼 내부 캐시 재사용)."""
    if not kr:
        return
    groups = {
        # 연간 표는 `financials`(최신) + `financials_ts`(추이)를 함께 그린다.
        "연간": [e for e in ([kr.get("financials")]
                            + list(kr.get("financials_ts") or []))
               if isinstance(e, dict)],
        "분기": [e for e in (kr.get("financials_q") or []) if isinstance(e, dict)],
    }
    try:
        from bot.kr_revenue_fallback import fill_series
    except Exception as exc:                            # noqa: BLE001
        log.info("stock_snapshot: 매출 총액 보강 건너뜀(%s): %s", ticker, exc)
        return
    for label, entries in groups.items():
        if not entries:
            continue
        try:
            n = fill_series(ticker, [(e.get("year"), e.get("quarter"), e)
                                     for e in entries])
        except Exception as exc:                        # noqa: BLE001
            log.info("stock_snapshot: %s %s 매출 보강 실패: %s",
                     ticker, label, exc)
            continue
        if n:
            log.info("stock_snapshot: %s %s 매출 총액 %d개 기간 보강(FnGuide)",
                     ticker, label, n)


def _collect_financials(t, snap: dict) -> None:
    """Collect IS / BS / CF (annual + quarterly) from yfinance Ticker."""
    fins: dict = {}
    for label, attr_a, attr_q in (
        ("income_statement", "financials", "quarterly_financials"),
        ("balance_sheet", "balance_sheet", "quarterly_balance_sheet"),
        ("cash_flow", "cashflow", "quarterly_cashflow"),
    ):
        annual_df = getattr(t, attr_a, None)
        quarterly_df = getattr(t, attr_q, None)
        # ⚠️ 야후가 주는 **연간 5개년을 다 담는다**(예전엔 4개로 잘랐다).
        # 2026-08-22 JP 프로브 실측: 6758.T 는 원시 연간이 5열인데 스냅샷이
        # 4개만 담아 **양수 EPS 가 3개**뿐이라 PER 밴드 최소치(4점)를 못 넘었다
        # — 원천이 준 걸 우리가 버려서 화면이 빈 것이다. `_df_to_rows` 의 기본값
        # 도 5라 이게 원래 의도였던 것으로 보인다(4는 근거 주석이 없었다).
        # ⚠️ 연간은 **한 해 더** 받는다(사용자 2026-08-24 "연간도 분기처럼
        # 하나 더 가져와야지 제대로 그려질것 같지 않아?"). 야후가 주는 가장
        # 오래된 열은 라인아이템이 통째로 비는 경우가 흔해, 정확히 5개만
        # 받으면 차트에 실제로 그려지는 해가 4개뿐이 된다(#44a 경계값 요청
        # 금지). 렌더가 빈 열을 걷어내고 5개를 그린다.
        a_rows = _df_to_rows(annual_df, max_periods=6)
        q_rows = _df_to_rows(quarterly_df, max_periods=8)
        if a_rows or q_rows:
            fins[label] = {}
            if a_rows:
                fins[label]["annual"] = a_rows
            if q_rows:
                fins[label]["quarterly"] = q_rows
    if fins:
        snap["financials"] = fins
        # ⚠️ 수집시각을 남긴다. 이 표는 스냅샷에 구워진 뒤 게으르게 갱신되는데
        # 라벨이 없어서 **몇 분기 묵은 표를 최신으로 오인**했다(사용자
        # 2026-08-18 삼양식품: 2026년 1·2분기가 나왔는데 화면은 2025-12 까지).
        # CLAUDE.md 실수기록 10-b: 데이터 위젯은 적용시각·소스 라벨 의무.
        import datetime as _dt
        snap["financials_asof"] = _dt.datetime.now(
            _dt.timezone(_dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")


# 동종비교 수집기의 **스키마 버전**. 수집 로직이 달라질 때마다 올린다.
# ⚠️ 이게 없으면 옛 아카이브가 영원히 옛 결과로 굳는다: 대시보드는
# `peer_comps` 가 있으면 재수집을 건너뛰므로, 접미사 폴백·이름 정화·
# 자체계산 PER/PBR 을 넣어도(2026-08-18 #885) 이미 분석한 종목 화면은
# 그대로였다(사용자 스크린샷 — 머지 뒤에도 `240810.KS` 행이 통째로 비어
# 있었다). 필드 유무를 하나씩 냄새맡는 옛 방식은 새 필드를 넣을 때마다
# 조건을 같이 고쳐야 해서 매번 잊는다 → 버전 하나로 강제한다.
_PEER_SCHEMA_VER = 8


# 같은 시장의 **자매 보드**. 목록이 한쪽으로 쏠려 있어(실측: `.KS` 114 :
# `.KQ` 4 · `.TW` 145 : `.TWO` 10) 반대 보드 종목이 통째로 빈 행이 된다.
# ⚠️ 이 4개 시장은 종목코드가 두 보드에 **겹치지 않는다** — KRX 는 단일
# 번호체계, TWSE/TPEx 도 유일, 상하이는 6·68 로 선전은 0·3 으로 시작한다.
# 그래서 "반대쪽에서 조회되면 그게 맞다"가 성립한다(겹치는 시장이라면
# 다른 회사를 끌어올 수 있으니 이 표에 넣으면 안 된다).
# JP(.T)·HK(.HK)·US 는 단일 보드라 폴백 대상이 아니다.
_BOARD_ALT = {"KS": "KQ", "KQ": "KS", "TW": "TWO", "TWO": "TW",
              "SS": "SZ", "SZ": "SS"}


def norm_cur(c: str | None) -> str:
    """통화코드 정규화. GBp(펜스)는 GBP 와 같은 통화다.

    ⚠️ 대시보드 렌더도 이걸 쓴다(단일 출처). 복제하면 "만들지 않는 조건"과
    "⚠ 를 붙이는 조건"이 갈라져, 화면은 경고 없는데 값은 환산 오차인 상태가
    생긴다(시장타이밍 VKOSPI 복제 교훈과 같은 실패모드)."""
    return (c or "").strip().upper().replace("GBX", "GBP")


# ⚠️ 2026-08-20 제거: `_derive_peer_multiples` / `_dart_peer_multiples`
# (동종비교표용 PER·PBR·PSR 자체계산). 사용자 "억지로 없는거 계산해서 넣지마.
# ＊표시된거. 더 이상해져." — 재료를 맞춰 같은 정의로 계산해도, 비교표는 한
# 열에서 **세로로** 읽는 자리라 소스값과 나란히 놓이는 순간 기준이 섞인다
# (실측: SK하이닉스 6.6＊·삼성전자 10.8＊ 자체계산 vs TSMC 27.5·AMD 119.0
# 소스값이 같은 PER 열). ＊ 로 구분해도 눈은 세로로 비교한다 — 빈칸이 낫다.
# 되살리지 말 것. 단일 회사 화면(종합·밸류에이션 탭)의 `_derive_missing_
# multiples` 는 나란히 놓이지 않으므로 **그대로 유지**한다.


def _peer_name(pi: dict, pt: str) -> str:
    """피어 표시명. 쓸 수 없는 이름이면 티커로 떨어진다.

    ⚠️ yfinance 는 조회가 빗나가면 `shortName` 에 **식별자 나열**을 돌려준다
    — `240810.KS,0P00017YB3,330568` 이 화면에 회사명으로 찍혔다(사용자
    2026-08-18). 콤마로 이어진 토큰 뭉치는 회사명이 아니다."""
    nm = (pi.get("shortName") or pi.get("longName") or "").strip()
    code = pt.split(".")[0]
    if not nm or (("," in nm) and (code in nm or nm.count(",") >= 2)):
        return pt
    return nm[:30]


def _collect_peer_multiples(ticker: str, info: dict, snap: dict) -> None:
    """Collect peer company multiples for the comps tab.

    동종 8종 .info 를 병렬 fetch (2026-06-10 사용자 리스크-승인 속도 수정) —
    직렬 ~8-16초가 cold-path 최대 단일 병목이었음. 스레드마다 자기 전용
    yf.Ticker(공유 상태 0), 결과는 제출 순서대로 병합해 행 순서 보존
    (subject 첫 행 유지). 실패 종목은 직렬 때와 동일하게 그냥 빠짐."""
    try:
        from bot.market import resolve_peer_set
    except ImportError:
        return
    industry = info.get("industry", "")
    if not industry:
        return
    peers = resolve_peer_set(ticker, industry)
    if not peers:
        return
    import yfinance as yf

    def _fetch_one(pt: str) -> dict | None:
        try:
            pi = yf.Ticker(pt).info or {}
            # ⚠️ **보드 접미사 자동 폴백.** 피어 목록의 접미사가 틀리면 그 행이
            # 통째로 빈다 — `240810.KS`(원익IPS)·`319660.KS`(피에스케이)는
            # 실제로 코스닥이라 전 컬럼이 `—` 였다(사용자 2026-08-18 스크린샷).
            # 목록의 접미사를 손으로 고치면 또 틀린다(이번 세션에만 종목코드를
            # 두 번 잘못 적었다 — 실수 #12). 조회 결과로 판정해 반대쪽을
            # 한 번 더 시도한다: 시총조차 없으면 그 보드가 아니라는 뜻이다.
            _alt_sfx = (_BOARD_ALT.get(pt.rsplit(".", 1)[-1].upper())
                        if "." in pt else None)
            if not pi.get("marketCap") and _alt_sfx:
                alt = pt.rsplit(".", 1)[0] + "." + _alt_sfx
                alt_pi = yf.Ticker(alt).info or {}
                if alt_pi.get("marketCap"):
                    pi, pt = alt_pi, alt
            name = _peer_name(pi, pt)
            entry = {
                "ticker": pt,
                "name": name[:30],
                "currency": pi.get("currency", ""),
                # ⚠️ 재무통화 — PBR·PSR·EV/EBITDA 는 **재무제표에서 나온 분모**를
                # 거래통화 가격으로 나눈 값이라, 둘이 다르면 배수가 통째로
                # 틀린다. ASML NY ADR 이 실측 사례다(가격 USD · 재무 EUR →
                # PBR 1563.2 · EV/EBITDA 2917.0, 사용자 2026-08-16 스크린샷).
                # HK/CN 은 이 불일치가 가장 흔한 시장이라 같은 파손이 재발한다.
                # 이 필드가 없어 지금까지 가드를 걸 수조차 없었다.
                "financial_currency": pi.get("financialCurrency", ""),
                "market_cap": pi.get("marketCap"),
                "trailingPE": pi.get("trailingPE"),
                "forwardPE": pi.get("forwardPE"),
                "priceToBook": pi.get("priceToBook"),
                "priceToSalesTrailing12Months": pi.get("priceToSalesTrailing12Months"),
                "enterpriseToEbitda": pi.get("enterpriseToEbitda"),
                "dividendYield": pi.get("dividendYield"),
                "dividendRate": pi.get("dividendRate"),
                "currentPrice": pi.get("currentPrice") or pi.get("regularMarketPrice"),
                "shares": pi.get("sharesOutstanding"),
            }
            # ⚠️ **시총과 발행주식수의 모집단을 맞춘다**(사용자 2026-08-24
            # BYD 1211.HK "H주로"). yfinance 는 A주+H주 전체 시총과 H주만의
            # 발행주식수를 같이 줘서, 헤더(네이버 H주 3,431억)와 이 표
            # (전 클래스 8,493억)가 같은 회사를 2.5배 다르게 적었다(#34).
            # 단일 클래스에서는 둘이 같아 **아무것도 안 바뀐다**(no-op).
            apply_class_market_cap(entry)
            # yfinance 는 KR 종목의 `trailingPE`·`priceToBook` 을 자주 안 준다
            # (2026-08-16 프로브로 확정 — 5개 키 전부 None). 그러면 동종비교
            # 표의 PER·PBR 열이 통째로 비어 비교가 불가능하다. 소스가 주는
            # 재료로 **같은 정의대로** 계산해 채우고, 자체계산분은 표시한다
            # (종합·밸류에이션 탭의 `_derive_missing_multiples` 와 동일 규약).
            # ⚠️ **DART 를 먼저** 태운다(KR 만 실제 동작). yfinance 는 KR
            # 재무를 몇 분기씩 늦게 준다 — 프로브 실측(2026-08-18 삼양식품):
            # 소스 분기가 2025-12 까지뿐이고 2026년 1·2분기가 아예 없다.
            # 늦은 재료로 만든 배수를 최신 소스값 옆에 나란히 놓으면 표 자체가
            # 거짓말이 된다. 최신(DART)이 이기고 `.info` 는 남은 칸만 채운다.
            # ⚠️ 주체 행은 제외 — 렌더가 종합·밸류에이션 탭과 같은 값으로
            # 채운다(검증 7축 ①'전섹션 일치').
            # ⚠️ 2026-08-20 사용자: "억지로 없는거 계산해서 넣지마.
            # ＊표시된거. 더 이상해져." — **비교표에는 소스값만** 싣는다.
            # 위 설명대로 재료를 맞춰 계산해도, 한 열에서 세로로 비교되는
            # 자리라 소스값과 나란히 놓이는 순간 기준이 섞여 비교가 어긋난다
            # (실측: SK하이닉스 6.6＊ vs TSMC 27.5 소스값이 같은 PER 열에).
            # 렌더도 옛 아카이브의 `derived` 칸을 빈칸으로 내리므로 이미 쌓인
            # 분석까지 함께 정리된다 — 재수집 불필요(실수 #18 의 반대 방향).
            entry = {k: v for k, v in entry.items() if v is not None}
            if pt == ticker:
                entry["is_subject"] = True
            return entry
        except Exception:
            return None

    targets = [ticker] + peers[:7]
    # ⚠️ corp_code 맵(zip 다운로드)을 **풀 밖에서** 한 번 데운다. 스레드마다
    # 처음 만나면 6개가 동시에 같은 zip 을 받으러 가고, 그게 아래 30초
    # future timeout 을 먹어 행이 통째로 빠진다.
    if any(t.upper().endswith((".KS", ".KQ")) for t in targets):
        try:
            from bot.dart_client import get_dart
            _d = get_dart()
            if _d:
                _d._load_corp_code_map()
        except Exception:
            pass
    results: list[dict | None]
    try:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(len(targets), 8)) as pool:
            futs = [pool.submit(_fetch_one, pt) for pt in targets]
            results = []
            for fut in futs:
                try:
                    # DART 분기 시계열은 콜이 늘어 30초로는 모자란다
                    # — 타임아웃이 나면 그 행이 통째로 빠진다.
                    results.append(fut.result(timeout=60))
                except Exception:
                    results.append(None)
    except Exception:
        results = [_fetch_one(pt) for pt in targets]  # 직렬 폴백

    comps = [e for e in results if e]
    subject_added = any(e.get("is_subject") for e in comps)
    if comps and subject_added:
        snap["peer_comps"] = comps
        # 기준시각 — 이 표는 분석 시점 스냅샷에 구워진 뒤 FULL 오버레이가
        # 게으르게 갱신한다. 화면에 '언제 기준'이 없으면 며칠 전 값을 현재값
        # 으로 오인한다(사용자 2026-08-16 "언제 기준인거야?").
        # CLAUDE.md 실수기록 10-b: 데이터 위젯은 적용시각·소스 라벨 의무.
        import datetime as _dt
        snap["peer_comps_asof"] = _dt.datetime.now(
            _dt.timezone(_dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
        snap["peer_comps_ver"] = _PEER_SCHEMA_VER
