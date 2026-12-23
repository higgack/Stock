"""야후/네이버 데이터 소스 헬스체크 — `python -m bot.source_health`.

각 소스를 직접 1콜씩 테스트해 OK/FAIL + 샘플을 출력(사용자 2026-06-14 '잘 받아
오는지 검토하는 코드'). 정지 상태(YF_PAUSE/NAVER_PAUSE)도 표기. 정지 게이트를
**우회**해 소스 자체의 건강을 진단(정지와 무관하게 raw fetch 가 되는지 확인).

읽기 전용·진단 전용. 무료. 텔레그램 /health 도 이 함수들을 호출."""
from __future__ import annotations

import json
import time


def _yf_check() -> tuple[bool, str]:
    """yfinance fast_info 직접 1콜(정지 게이트 우회) — AAPL last_price."""
    try:
        import yfinance as yf
        t0 = time.time()
        fi = yf.Ticker("AAPL").fast_info
        lp = getattr(fi, "last_price", None) or (fi.get("last_price") if hasattr(fi, "get") else None)
        dt = (time.time() - t0) * 1000
        if lp:
            return True, f"AAPL last_price={float(lp):,.2f} ({dt:.0f}ms)"
        return False, f"last_price 빈값 ({dt:.0f}ms) — rate-limit/차단 의심"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _yf_batch_check() -> tuple[bool, str]:
    """yfinance 배치 다운로드(홈 스냅샷 경로) — ^GSPC 1콜."""
    try:
        import yfinance as yf
        t0 = time.time()
        df = yf.download("^GSPC", period="5d", progress=False, threads=False, timeout=20)
        dt = (time.time() - t0) * 1000
        if df is not None and not df.empty:
            return True, f"^GSPC {len(df)}봉 ({dt:.0f}ms)"
        return False, f"빈 df ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_get(url: str, headers: dict | None = None, want: str = "json") -> tuple[bool, object, float]:
    import requests
    h = headers or {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept": "application/json", "Referer": "https://m.stock.naver.com/",
    }
    t0 = time.time()
    r = requests.get(url, headers=h, timeout=12)
    dt = (time.time() - t0) * 1000
    if r.status_code != 200:
        return False, f"HTTP {r.status_code}", dt
    if want == "json":
        return True, r.json(), dt
    return True, r.text, dt


def _naver_domestic() -> tuple[bool, str]:
    """네이버 국내 front-api 도달성 — 1페이지.

    ⚠️ 이 점검이 재는 것은 **도달성**이다. 옛 판은 `sortType=up` 을 찔렀는데
    그건 2026-09-18 부터 400 인 **죽은 값**이라, 무인 일일 감사가 매일 "주소가
    거절한다" 를 냈다 — 정작 같은 주소가 52주 값으로는 행을 주고 있었다.
    못 고칠 ❌ 가 매일 오면 진짜 ❌ 를 가린다(#260·#392). 값은 `sortType` 단일
    출처에서 가져온다 — 리터럴을 여기 또 적으면 52주 보드가 값을 바꿀 때 이
    점검만 남아 갈린다(#38).
    ⚠️ 급등·급락이 쓰는 값이 거절당하는 **사실**은 이 줄이 아니라
    `kr_boards_audit` 의 보드 판정이 말한다(#45 두 모집단).
    ⚠️ 2026-12-23: 옛 `front-api/domestic/stock/list` 가 404(`Route … not found`)가 되어 보드들이 새 목록
    (`naver_ranking_client.DEFAULT_URL`)으로 옮겼다 — 점검도 **보드가 쓰는 그 주소**를 찌른다(#35). 옛 주소를 계속
    찌르면 매일 못 고칠 ⚠️ 가 쌓인다(#260).
    """
    try:
        # ⚠️ import 도 `try` 안에 둔다 — 이 함수의 계약은 "graceful, 튜플을
        # 돌려준다" 이고, 호출부(`/health` 의 dict 리터럴)는 예외를 안 받는다.
        from bot.naver_ranking_client import DEFAULT_URL, _DEFAULT_H
        ok, data, dt = _naver_get(
            f"{DEFAULT_URL}?tradeType=KRX&marketType=ALL&orderType=up&startIdx=0&pageSize=5",
            headers=_DEFAULT_H)
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        rows = data if isinstance(data, list) else (
            (data or {}).get("result") or (data or {}).get("stocks") or [])
        n = len(rows) if isinstance(rows, list) else 0
        return (n > 0), f"국내 랭킹(새 목록 up) {n}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_world() -> tuple[bool, str]:
    """네이버 해외 worldstock(나스닥 등락) — 1페이지."""
    try:
        ok, data, dt = _naver_get(
            "https://m.stock.naver.com/front-api/worldstock/exchange/stock/list"
            "?stockExchangeType=NASDAQ&stockPriceSortType=up&page=1&pageSize=5")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        rows = (data or {}).get("result") or (data or {}).get("stocks") or data
        n = len(rows) if isinstance(rows, list) else (
            len(rows.get("stocks", [])) if isinstance(rows, dict) else 0)
        return (n > 0), f"NASDAQ 랭킹 {n}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_upjong() -> tuple[bool, str]:
    """네이버 데스크탑 업종 API(USA 업종 목록)."""
    try:
        ok, data, dt = _naver_get(
            "https://stock.naver.com/api/foreign/market/USA/upjong/list",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json",
                     "Referer": "https://stock.naver.com/"})
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        n = len(data) if isinstance(data, list) else 0
        return (n > 0), f"USA 업종 {n}개 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_sector() -> tuple[bool, str]:
    """국내 업종 등락 위젯이 **실제로 쓰는** 경로 — stock.naver.com JSON.

    ⚠️ 2026-09-11 까지 이 점검은 `finance.naver.com/sise/sise_group.naver` 의
    `sise_group_detail` 마커를 봤는데, 그건 SPA 전환으로 **사라진 마커**다.
    그대로 뒀으면 배포 다음 날부터 매일 고칠 수 없는 ❌ 가 뜨고(#260 진짜
    ❌ 를 가린다) 아래 영향 문구가 "한국 업종 등락 위젯 영향" 이라는 **거짓**
    을 말했을 것이다 — 위젯은 이미 JSON 을 읽는다. 감사는 화면이 쓰는 그
    경로를 태운다(#35·#38·#147, 독립 리뷰 H2).
    """
    from bot.naver_sector_client import _UPJONG_API, _UPJONG_PAGE_SIZE
    try:
        ok, data, dt = _nv_api(f"{_UPJONG_API}?pageSize={_UPJONG_PAGE_SIZE}")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        n = len(data) if isinstance(data, list) else 0
        return n > 0, f"업종 {n}개 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_research() -> tuple[bool, str]:
    """‘최근 리서치 액션’ KR 탭이 쓰는 경로 — m.stock.naver.com JSON.

    업종 위젯과 짝이라 점검이 없으면 둘이 같이 비어도 하나만 말한다(#24) —
    2026-09-11 에 실제로 그랬다. 경로는 위젯과 **같은 것**이어야 한다(#35).
    """
    from bot.naver_research_client import (_RESEARCH_API,
                                            _RESEARCH_JSON_HEADERS)
    try:
        ok, data, dt = _nv_api(f"{_RESEARCH_API}/company",
                               headers=dict(_RESEARCH_JSON_HEADERS))
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        n = len(data) if isinstance(data, list) else 0
        return n > 0, f"리포트 {n}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_upjong_map_html() -> tuple[bool, str]:
    """업종맵(`sise_group.naver`) — `/kr52`·`/highlow` 의 **업종 칸** 원천.

    ⚠️ 옛 판은 이걸 **재지 않으면서** 경로별 요약에 영향으로도 안 적었다 —
    그래서 HTML 경로가 막힌 날 운영자는 존재하지도 않는 '상한가' 를 고치러
    가고(#292 틀린 라벨), 실제로 비는 업종 칸은 아무도 몰랐다. 안 재는 기능을
    영향으로 적는 대신 **재서 적는다**(#55·#165).

    제품 정규식을 그대로 태운다 — 부분문자열은 셸이 그 글자를 담기만 해도
    ✅ 를 준다(#35·#75).
    """
    try:
        from bot.naver_sector_client import _UPJONG_NO_RE
        ok, text, dt = _naver_get(
            f"{_nsc_base()}/sise_group.naver?type=upjong",
            headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko-KR",
                     "Referer": f"{_nsc_base()}/"}, want="text")
        if not ok:
            return False, f"{text} ({dt:.0f}ms)"
        n = len(set(_UPJONG_NO_RE.findall(text))) if isinstance(text, str) else 0
        size = len(text) if isinstance(text, str) else 0
        return bool(n), (f"업종 그룹 {n}개 ({size:,}B, {dt:.0f}ms)"
                         + ("" if n else " — 응답은 왔는데 파서가 0건 = "
                                        "표가 사라진 것(SPA 전환)"))
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_nxt() -> tuple[bool, str]:
    """`/nxt` 의 **유일 원천** — 제품 상수를 그대로 쓴다(#35·#38)."""
    try:
        from bot.nxt_client import _BASE as _NXT_URL
    except Exception as exc:                                   # noqa: BLE001
        return False, f"상수 import 실패: {type(exc).__name__}: {exc}"
    try:
        ok, obj, dt = _nv_api(str(_NXT_URL))
        if not ok:
            return False, f"{obj} ({dt:.0f}ms)"
        n = len(obj) if isinstance(obj, (list, dict)) else 0
        return bool(n), (f"{'행' if isinstance(obj, list) else '키'} {n}개 "
                         f"({dt:.0f}ms)")
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_polling() -> tuple[bool, str]:
    """`/krprepost` 가치의 원천(실시간 단가). 임의 코드 1건으로 도달만 잰다."""
    try:
        from bot.naver_quote import _URL as _Q_URL
    except Exception as exc:                                   # noqa: BLE001
        return False, f"상수 import 실패: {type(exc).__name__}: {exc}"
    try:
        ok, obj, dt = _nv_api(str(_Q_URL).format(code="005930"))
        if not ok:
            return False, f"{obj} ({dt:.0f}ms)"
        # 응답 모양이 dict/list 로 갈릴 수 있다 — **비었으면 통과가 아니다**(#54).
        n = len(obj) if isinstance(obj, (list, dict)) else 0
        return bool(n), f"응답 {type(obj).__name__} {n}개 ({dt:.0f}ms)"
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_kr_volume() -> tuple[bool, str]:
    """`/krvolume` 의 **정렬 키**가 아직 유효한가 — `Naver 국내(front-api)` 가
    ✅ 인데 이 줄이 ❌ 면 원천이 sortType enum 을 바꾼 것이고, 처방이 다르다
    (도달 문제가 아니라 다시 배워야 한다, #82). 읽기 전용 — 배운 키를
    캐시에서 읽기만 하고 여기서 재학습하지 않는다(#264 진단이 운영 신호를
    바꾸면 안 된다)."""
    try:
        from bot.finviz_client import _cached
        from bot.kr_volume_client import _SORT_CACHE, _fetch
    except Exception as exc:                                   # noqa: BLE001
        return False, f"import 실패: {type(exc).__name__}: {exc}"
    c = _cached(_SORT_CACHE, ttl=30 * 86400)
    sort = str((c or {}).get("sort") or "") if isinstance(c, dict) else ""
    if not sort:
        # 아직 한 번도 안 배운 것은 실패가 아니다 — 첫 렌더가 배운다.
        return True, "아직 학습 전(첫 렌더가 원천에게 묻는다) — 판정 보류"
    try:
        rows, why = _fetch(sort, 1)
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"
    if not rows:
        # ⚠️ 일시정지는 **안 물어본 것**이지 실패가 아니다 — 형제 점검들은
        # `requests` 를 직접 쳐서 정지와 무관한데 이 줄만 ❌ 를 내면
        # `/naverpause` 가 매일 못 고칠 ❌ 를 만든다(#260·#279·#346,
        # 독립 리뷰 2026-09-16 M7).
        from bot.naver_diag import PAUSED
        if PAUSED in (why or ""):
            return True, "⏸ 네이버 일시정지 중 — 판정 보류"
        return False, f"sortType={sort} 0행 — {why or '사유 없음'}"
    return True, f"sortType={sort} {len(rows)}행"


def _nsc_base() -> str:
    """테마 URL 은 **제품 상수에서 파생**한다 — 손으로 적으면 옮겨갈 때 갈린다(#38)."""
    try:
        from bot.naver_sector_client import _BASE
        return str(_BASE)
    except Exception:                                          # noqa: BLE001
        return "https://finance.naver.com/sise"


def _naver_theme_raw() -> tuple[bool, str]:
    """테마 원천이 **지금 답하나** — 사다리 1단을 raw 로 직접 친다.

    ⚠️ 2026-09-12 자기검토판은 이 줄을 `fetch_themes()` 로 바꿨다가 독립 리뷰에
    뒤집혔다. 이 섹션의 계약은 `(정지·회로차단과 무관하게 소스 raw fetch 직접
    점검)` 인데 `fetch_themes` 는 (a) **캐시를 먼저 읽고** (b) `naver_paused()`
    를 존중하며 (c) 콜드 캐시면 운영 캐시에 **쓰기**까지 한다. 그래서 34시간
    낡은 스냅샷 위에서 ✅ 가 떴다 — 사용자가 신고한 바로 그 상태를 '건강' 으로
    보고한 것이다(#35 감사는 제 계약대로 · #41 뒤처진 사실을 덮지 말 것 ·
    #264·#283·#321 진단이 운영 상태를 바꾸면 안 된다).

    화면이 실제로 뭘 들고 있는지는 **아래 스냅샷 줄**이 따로 말한다(#45 두
    모집단을 한 줄에 섞지 말 것).
    """
    try:
        from bot.naver_sector_client import (_THEME_API_RUNGS, _THEME_PAGE_SIZE,
                                             parse_theme_json, wrong_resource)
        label, url = _THEME_API_RUNGS[0]
        ok, body, dt = _naver_get(f"{url}?pageSize={_THEME_PAGE_SIZE}")
        if not ok:
            return False, f"{label} — {body} ({dt:.0f}ms)"
        rows = body if isinstance(body, list) else (
            next((body[k] for k in ("result", "datas", "list", "items")
                  if isinstance(body, dict) and isinstance(body.get(k), list)),
                 []))
        bad = wrong_resource(rows)
        if bad:
            return False, f"{label} — {bad} ({dt:.0f}ms)"
        n = len(parse_theme_json(rows) or [])
        # 0건은 통과가 아니다 — 응답은 왔는데 파서가 못 읽은 것이다(#54).
        return bool(n), (f"{label} 테마 {n}개 ({dt:.0f}ms)"
                         + ("" if n else " — 응답은 왔는데 테마 행 0건"))
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _naver_theme_snapshot() -> tuple[bool, str]:
    """화면이 지금 들고 있는 테마 스냅샷 — **읽기 전용**(수집하지 않는다).

    나이를 반드시 적는다: '조용한 것' 과 '죽은 것' 을 구별하려면 언제 것인지
    말해야 한다(#52·#43·#202). 판정(원천이 사나)은 위 raw 줄이 하고, 이 줄은
    **무엇이 화면에 있나**를 말한다 — 둘을 나란히 놓으면 '원천은 사는데 수집이
    멈췄다' 가 눈에 보인다(#51).
    """
    try:
        from bot.naver_diag import stale_label
        from bot.naver_sector_client import _cache_read_any
        obj, age = _cache_read_any("theme.json")
        if not obj:
            return False, "저장된 스냅샷이 없습니다"
        n = len(obj.get("themes") or [])
        bits = [f"테마 {n}개"]
        if obj.get("via"):
            bits.append(str(obj["via"]))
        bits.append(stale_label(age) or "나이 미상")
        if obj.get("partial"):
            bits.append("⚠️ partial")
        return bool(n), " · ".join(bits)
    except Exception as exc:                                   # noqa: BLE001
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _nv_api(url: str, headers: dict | None = None) -> tuple[bool, object, float]:
    """네이버 JSON API 점검 GET. `headers` 를 주면 그것으로 보낸다.

    ⚠️ **경로가 같은 것과 요청이 같은 것은 다르다**(독립 리뷰 2026-09-11 M6):
    m.stock 리서치 API 는 제품이 모바일 Referer·크롬 UA 로 부르는데 점검만
    데스크톱 기본값으로 물으면, Referer 를 보는 원천에서 매일 거짓 ❌(또는
    반대로 거짓 ✅)가 난다. 감사는 화면이 쓰는 **그 요청**을 태운다(#35).
    """
    return _naver_get(url, headers=headers or {
        "User-Agent": "Mozilla/5.0", "Accept": "application/json",
        "Referer": "https://stock.naver.com/"})


def _snap_index() -> tuple[bool, str]:
    """홈 스냅샷 지수 — worldstock/index (나스닥·S&P)."""
    try:
        ok, data, dt = _nv_api("https://stock.naver.com/api/polling/worldstock/"
                               "index?reutersCodes=.IXIC,.INX")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        rows = (data or {}).get("datas") or []
        return (len(rows) > 0), f"지수 {len(rows)}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _snap_commodity() -> tuple[bool, str]:
    """홈 스냅샷 원자재 — marketindex/metals."""
    try:
        ok, data, dt = _nv_api("https://stock.naver.com/api/securityService/"
                               "marketindex/metals")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        n = len(data) if isinstance(data, list) else 0
        return (n > 0), f"원자재(metals) {n}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _snap_coin() -> tuple[bool, str]:
    """홈 스냅샷 코인 — coin/rank/UPBIT/majors (+ 티커 목록으로 DOGE/TRX 진단)."""
    try:
        ok, data, dt = _nv_api("https://stock.naver.com/api/coin/rank/UPBIT/majors")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        rows = data if isinstance(data, list) else []
        tickers = [x.get("nfTicker") for x in rows]
        return (len(rows) > 0), f"코인 {len(rows)}건 {tickers[:12]} ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def _snap_fx() -> tuple[bool, str]:
    """홈 스냅샷 환율·달러인덱스 — marketindex/exchange."""
    try:
        ok, data, dt = _nv_api("https://api.stock.naver.com/marketindex/exchange")
        if not ok:
            return False, f"{data} ({dt:.0f}ms)"
        rows = (data or {}).get("normalList") if isinstance(data, dict) else data
        n = len(rows) if isinstance(rows, list) else 0
        return (n > 0), f"환율 {n}건 ({dt:.0f}ms)"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:120]}"


def run() -> dict:
    """전 소스 점검 → {name: (ok, detail)} + 정지 상태."""
    try:
        from bot.finviz_client import fast_info_ok, naver_paused, yf_paused
        yfp, nvp = yf_paused(), naver_paused()
        fi_breaker = not fast_info_ok()
    except Exception:
        yfp = nvp = fi_breaker = False
    checks = {
        # 홈 스냅샷 실제 소스 (사용자 2026-06-14 '다 네이버로' 전환 경로 점검)
        "스냅샷 지수(worldstock)": _snap_index(),
        "스냅샷 원자재(marketindex)": _snap_commodity(),
        "스냅샷 코인(coin/rank)": _snap_coin(),
        "스냅샷 환율(exchange)": _snap_fx(),
        # 기존 경로 (업종 등락·movers·yf 폴백). fast_info 프로브는 제거 — 앱이
        # fast_info 를 안 쓰는데(전부 네이버·download) 진단 1콜이 오히려 yahoo
        # rate-limit 압력에 기여 + 항상 ❌ 로 불안 유발(사용자 2026-06-14).
        "yfinance batch(history)": _yf_batch_check(),
        "Naver 국내(front-api)": _naver_domestic(),
        "Naver 해외(worldstock)": _naver_world(),
        "Naver 업종(desktop API)": _naver_upjong(),
        "Naver 업종(stock API)": _naver_sector(),
        "Naver 리서치(m.stock API)": _naver_research(),
        "Naver 테마(stock API raw)": _naver_theme_raw(),
        "Naver 테마 스냅샷(화면값)": _naver_theme_snapshot(),
        "Naver 업종맵(finance HTML)": _naver_upjong_map_html(),
        # ⚠️ KR 탭 중 `/nxt`(NXT 수급)·`/krprepost`(시간외 급등·급락)의 원천은
        # 이 목록에 **한 줄도 없었다** — 죽으면 화면이 '없습니다' 만 띄우고
        # /health 도 일일 결산도 아무 말을 안 한다(#24 열거형 가드 · #52).
        "Naver NXT 수급(trendForeignOrg)": _naver_nxt(),
        "Naver 실시간 시세(polling)": _naver_polling(),
        "Naver 거래량 상위 정렬키": _naver_kr_volume(),
    }
    return {"yf_paused": yfp, "naver_paused": nvp,
            "fast_info_breaker": fi_breaker, "checks": checks}


def format_report(res: dict) -> str:
    """헬스체크 결과 → 사람이 읽는 텍스트 (CLI·텔레그램 공용)."""
    lines = [
        f"정지 상태: yfinance={'⏸정지' if res['yf_paused'] else '▶️정상'} · "
        f"Naver={'⏸정지' if res['naver_paused'] else '▶️정상'}",
        ("fast_info 회로차단: "
         + ("⏸발동 — 우리 코드가 fast_info 자동 skip 중(쿨다운, download/Naver 사용)"
            if res.get("fast_info_breaker") else "▶️정상")),
        "(아래는 정지·회로차단과 무관하게 소스 raw fetch 직접 점검):",
    ]
    for name, (ok, detail) in res["checks"].items():
        lines.append(f"  {'✅' if ok else '❌'} {name} — {detail}")
    # fast_info ❌ 인데 download+Naver 정상이면 = 구조적·무해 (사용자 2026-06-14
    # '왜 계속 이런거지?'). Yahoo 가 데이터센터 IP 의 시세(quote) 엔드포인트만
    # 제한 — 우리는 download(history)+Naver 로 우회하므로 앱 영향 0. /health 의
    # fast_info 점검은 진단용 '직접' 호출이라 제한 시 항상 ❌ (앱 traffic 아님).
    ck = res.get("checks", {})
    # finance.naver.com(HTML 스크래핑)과 stock.naver.com(JSON API)은 **다른
    # 경로**다 — 한쪽만 죽으면 "네이버 장애"가 아니라 그 경로 문제이고, 어느
    # 위젯이 영향받는지가 다르다(2026-09-11 한국 업종·리서치만 빈 날 미국 업종은
    # 정상이었다). 그 대조를 사람이 눈으로 하지 않게 한 줄로 적는다(#51·#143).
    _fin = {k: v for k, v in ck.items() if "finance HTML" in k}
    _api = {k: v for k, v in ck.items()
            if k.startswith(("Naver", "스냅샷")) and "finance HTML" not in k}
    if _fin and _api:
        f_ok = sum(1 for v in _fin.values() if v[0])
        a_ok = sum(1 for v in _api.values() if v[0])
        lines.append("")
        lines.append(
            f"ℹ️ 네이버 경로별: finance.naver.com(HTML) {f_ok}/{len(_fin)} · "
            f"stock.naver.com(API) {a_ok}/{len(_api)}"
            # ⚠️ 옛 문구는 '상한가' 를 영향으로 적었는데 **어느 페이지도 그걸
            # 서빙하지 않는다**(`fetch_upper_lower` 호출자는 자기 모듈 스모크
            # 하나뿐) — 틀린 라벨은 라벨이 없는 것보다 나쁘다(#292). 반대로
            # 실제로 영향받는 업종맵은 그 줄에 없었다. 업종맵은 이 점검이
            # 직접 재지는 않지만 **같은 호스트·같은 전환**이라 영향은 사실이고,
            # 상태는 `naver_sector_client --check ②-c` 가 잰다(#55·#165).
            # ⚠️ 2026-09-12: 테마가 JSON 사다리로 옮겨가 **더는 HTML 의존이
            # 아니다** — 영향 목록에 남겨 두면 화면이 거짓말한다(#55·#292).
            # 지금 finance HTML 에 남은 것은 업종맵뿐이다(테마 엔드포인트
            # **탐색**은 그 호스트를 쓰지만 폴백이라 상시 영향이 아니다).
            + (" — HTML 경로만 막힘(영향: 업종맵[/kr52·/highlow 의 업종 칸] · "
               "테마·업종 등락·리서치 액션은 JSON 이라 무관)"
               if f_ok == 0 and a_ok > 0 else ""))
    fi_ok = ck.get("yfinance fast_info", (True,))[0]
    batch_ok = ck.get("yfinance batch", (False,))[0]
    naver_ok = any(v[0] for k, v in ck.items() if k.startswith("Naver"))
    if (not fi_ok) and batch_ok and naver_ok:
        lines.append("")
        lines.append(
            "ℹ️ fast_info ❌ 는 정상입니다 — Yahoo 가 데이터센터 IP 의 시세"
            "(quote·fast_info) 엔드포인트를 구조적으로 제한. 우리 앱은 "
            "download(history)+네이버로 우회(회로차단 자동)하며 시총·업종·52주·"
            "차트·장전장후 전부 그 경로라 영향 0. 미국 장전장후(prepost)도 "
            "history API 라 무관. 이 fast_info 점검은 진단용 직접 1콜이라 "
            "Yahoo 제한 중엔 항상 ❌ 로 뜸(앱 트래픽 아님)."
        )
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(run()))
