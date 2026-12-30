"""JP/CN/HK 52주 신고가·신저가 페이지 (사용자 2026-06-13 '다른 나라도 모두').
TW 52w 페이지 일반화 — bot.intl_highlow 백그라운드 스캔 소비. CSS/shell 재사용.
"""
from __future__ import annotations

import html as _html
import logging

from bot.tw_pages import _asia_back, _market_nav, _tw_shell

log = logging.getLogger("bot.intl_pages")

_FLAG = {"JP": "🇯🇵 일본", "CN_A": "🇨🇳 중국 A주", "HK": "🇭🇰 홍콩",
         "KR": "🇰🇷 한국", "EU": "🇪🇺 유럽"}


def render_intl_highlow52_page(market: str) -> str:
    """JP/CN_A/HK/KR 52주 신고가·신저가 — 진입점. 실제 렌더는 _render_intl_highlow52
    (아래)에 위임하고, 여기서는 무슨 예외가 나든(신규 버그 포함) 500 으로 새지
    않고 최소 의존성(외부 헬퍼 호출 없음 — _tw_shell 등도 잠재 원인일 수 있어
    제외) 안내 페이지로 대체 + 전체 traceback 로그(2026-08-16, 사용자 반복 500
    재발 대응 최종 안전망)."""
    try:
        return _render_intl_highlow52(market)
    except Exception as exc:
        import traceback
        log.error("intl 52w page CRASH (%s): %s\n%s", market, exc,
                  traceback.format_exc())
        flag = _FLAG.get(market, market)
        return (f'<!doctype html><meta charset="utf-8">'
                f'<title>{flag} 52주 신고가·신저가</title>'
                '<body style="font-family:sans-serif;padding:24px">'
                f'<h2>{flag} 52주 신고가·신저가</h2>'
                '<p>일시적 오류로 표시할 수 없습니다. 잠시 후 다시 시도해 '
                '주세요.</p><p><a href="/">← 홈으로</a></p></body>')


def _render_intl_highlow52(market: str) -> str:
    """JP/CN_A/HK/KR 52주 신고가·신저가 — 미국 포맷 통일(사용자 2026-06-13):
    종목(+이름)·현재가·등락률·거래량·시총·업종 + 시총정렬 + 헤더정렬 + 업종분포."""
    try:
        from bot.intl_highlow import fetch_intl_highlow
        data = fetch_intl_highlow(market)
    except Exception as exc:
        log.warning("intl 52w page fetch failed (%s): %s", market, exc)
        data = {"high": [], "low": [], "ts": "", "building": False, "status": {}}
    flag = _FLAG.get(market, market)
    ts = _html.escape(data.get("ts", ""))
    high, low = data.get("high", []), data.get("low", [])
    if not high and not low:
        # body 미할당(UnboundLocalError->500) 재발 방지: building 여부만으로
        # 2분기 고정(사용자 반복 500 에러, 2026-08-15). stale 캐시 서빙 시
        # data["status"]가 없어({} 로 빠짐) 예전 3-way 분기(state/source 문자열
        # 검사)가 어느 쪽도 안 걸려 body 가 끝까지 비는 경우가 실제 원인이었음.
        st = data.get("status") or {}
        tot = st.get("total")
        prog = f" (주요종목 {tot})" if tot else ""
        if data.get("building"):
            body = ('<div class="empty">⏳ 52주 신고가·신저가 산출 중'
                    f'{_html.escape(prog)}…<br>주요종목 1년 주봉 스캔. '
                    '잠시 후 새로고침해 주세요.</div>')
        else:
            # "진짜 0건" vs "스캔 전멸" 구분 — 전 시장 공용 헬퍼(같은 스캐너를
            # 쓰는 US/KR/JP/TW/CN_A/HK 가 동일 문구, 실수 #12 가시성).
            from bot.highlow_render import empty_highlow_body
            body = empty_highlow_body(data, prog)
    else:
        from bot.highlow_render import (HL_SORT_JS, ind_dist_line, sort_by_mcap,
                                        stock_panel)
        hi, lo = sort_by_mcap(high), sort_by_mcap(low)
        # KR: 종목명만(한글)·거래량 O(네이버). JP/CN/HK(yfinance): 티커+한글명·
        # 거래량 X(yfinance vol 미populate, 사용자 2026-06-13). 업종은 전 시장 표시.
        _kr = market == "KR"
        if _kr:
            # KR 업종(한글) 백필 — 네이버 업종 그룹 멤버맵 (사용자 2026-06-14
            # 'KR 신고가에 업종 추가, 그냥 한글로'). SWR·graceful(빌드 중이면 —).
            try:
                from bot.naver_sector_client import apply_kr_industry
                apply_kr_industry(hi)
                apply_kr_industry(lo)
            except Exception:
                pass
        # KR(네이버)=거래량+거래대금 항상. JP/CN/HK=yfinance 스캔이 거래량 주면
        # 표시(거래대금≈종가×거래량, 사용자 2026-06-14 '모두 거래량/거래대금').
        # vol 부재 시 숨김(빈 컬럼 방지) — 네이버는 52주 정렬 미지원이라 야후 검출.
        _has_vol = any(r.get("vol") for r in hi + lo)
        _show = _kr or _has_vol
        # 업종은 KR 포함 전 시장 표시(KR=네이버 업종맵, 나머지=yfinance).
        _opt = dict(name_only=_kr, show_ind=True, show_vol=_show, show_value=_show)
        if market == "EU":          # 값은 그 나라 통화라 거래대금(유로) 순으로 놓고, 시총은 원천이 싸게 주지 않아 뺐다
            hi, lo = high, low
            _opt.update(show_mcap=False, value_label="거래대금(백만€)")
        _dist = ind_dist_line
        # 당일 52주 고가/저가 '갱신'한 진짜 신고가/신저가 (사용자 2026-06-13).
        body = ('<div class="grid">'
                + stock_panel("📈 52주 신고가", hi, "hl-high", market, _dist(hi), **_opt)
                + stock_panel("📉 52주 신저가", lo, "hl-low", market, _dist(lo), **_opt)
                + '</div>' + HL_SORT_JS)
    from bot.highlow_render import clean_source as _clean_src, market_hours_label
    src = _html.escape(_clean_src(data.get("source") or "전종목 1년 일봉"))
    # CN_A 라벨 인코딩 손상 복구 (2026-08-11).
    if market == "CN_A" and "주요종목" not in src:
        src = "중국 A주 주요종목 — 네이버 현재가 × 52주 baseline(live)"
    # JP/HK 52w 커버리지 = env HIGHLOW_UNIVERSE_CAP(기본 5000=사실상 전종목, 사용자
    # 2026-06-16 '전시장 다'). 기본값이면 full 이라 '전종목' 정확(옛 ~900 캡 라벨
    # 제거). env 로 캡 낮추면 시총 상위만 — 그 땐 라벨이 약간 낙관적.
    # KR=네이버(업종 그룹 멤버맵 백필), JP/CN/HK=yfinance baseline × 네이버 현재가.
    # 신선도: KR 장중 30초 · JP/CN_A/HK 장중 10분(네이버 실시간 baseline 비교, #661)
    # + **장 마감 후 EOD 자동 재산출**(페이지 무관). 이 함수는 KR/JP/CN_A/HK 만 받음
    # (TW 는 tw_pages 별도 — 1h 스캔). 옛 '장중 1h' 라벨은 #661 이후 stale 였음.
    _fresh_lbl = ("장중 30초" if market == "KR"
                  else "장중 10분(네이버 실시간)·마감후 EOD 자동")
    if market == "KR":
        _ind_lbl = "업종=네이버 · "
    elif market in ("HK", "JP", "CN_A"):
        _ind_lbl = "거래량·거래대금·시총·종목명=네이버 · 업종=네이버+yfinance · "
    elif market == "EU":
        _ind_lbl, _fresh_lbl = "현재가는 그 나라 통화(표시 없으면 유로) · ", "장중 30분마다"
    else:
        _ind_lbl = "업종=yfinance · "
    _hrs = market_hours_label(market)
    # 2026-08-15 에 CN_A 유니버스가 CSI300+500 → AKShare A주 전종목(시총 상위
    # HIGHLOW_UNIVERSE_CAP 캡)으로 바뀌었는데 이 라벨만 옛 소스를 그대로
    # 표기하고 있었다(설명 out-of-sync = 버그, CLAUDE.md). src 라벨이 이미
    # 실제 종목수를 담고 있으므로 중복 scope 는 제거.
    _scope = ""
    # 국가명 중복 제거: 페이지 제목이 이미 flag(예 '🇯🇵 일본')를 보여주고 src 도
    # 유니버스 라벨('일본 주요종목'…)에 국가명을 포함 → 부제에 flag 를 또 붙이면
    # '🇯🇵 일본 일본 주요종목' 처럼 중복. 부제는 src 부터 시작(제목이 flag 담당).
    sub = (f"{src}{_scope} · {(_hrs + ' · ') if _hrs else ''}"
           f"{_ind_lbl}{_fresh_lbl}{(' · 마지막 갱신 ' + ts) if ts else ''}")
    _active = {"KR": "kr52", "JP": "jp52", "HK": "hk52",
               "CN_A": "cn52", "EU": "eu52"}.get(market, "")
    return _tw_shell(f"{flag} 52주 신고가·신저가", sub, body,
                     nav=_market_nav(market, _active), back=_asia_back(market))


def render_intl_movers_page(market: str) -> str:
    """JP/CN/HK 급등·급락 TOP — 미국 급등급락 미러(사용자 2026-06-13 '중국·홍콩·
    일본은 미국따라'). 네이버 worldstock(한글명·현재가·거래량·거래대금·시총) +
    yfinance 업종/업종분포(야후방식). 상한가/하한가 있는 시장도 상승/하락 TOP 로."""
    try:
        from bot.intl_movers import fetch_intl_movers
        data = fetch_intl_movers(market)
    except Exception as exc:
        log.warning("intl movers page (%s): %s", market, exc)
        data = {"up": [], "down": [], "ts": "", "building": False, "status": {}}
    flag = _FLAG.get(market, market)
    ts = _html.escape(data.get("ts", ""))
    up, down = data.get("up", []), data.get("down", [])
    if not up and not down:
        if data.get("building"):
            body = ('<div class="empty">⏳ 급등·급락 산출 중…<br>'
                    f'{"주요 종목 일봉" if market == "EU" else "네이버 등락 랭킹"} 수집 중. 잠시 후 새로고침해 주세요.</div>')
        else:
            body = ('<div class="empty">급등·급락 데이터를 불러올 수 없습니다.<br>'
                    '(잠시 후 다시 시도해 주세요.)</div>')
    else:
        from bot.highlow_render import (HL_SORT_JS, ind_dist_line, sort_by_pct,
                                        stock_panel)
        # 네이버 무버: 거래량·거래대금·시총 native + yfinance 업종(야후방식).
        # 기본 등락률순(사용자 2026-06-15, 헤더로 시총 재정렬).
        _o = dict(show_vol=True, show_value=True, show_ind=True)
        if market == "EU":
            _o.update(show_mcap=False, value_label="거래대금(백만€)")
        up, down = sort_by_pct(up, gainers=True), sort_by_pct(down, gainers=False)
        body = ('<div class="grid">'
                + stock_panel("🚀 가장 많이 오른 TOP 30", up, "mv-up", market,
                              ind_dist_line(up), **_o)
                + stock_panel("📉 가장 많이 내린 TOP 30", down, "mv-down", market,
                              ind_dist_line(down), **_o)
                + '</div>' + HL_SORT_JS)
    from bot.highlow_render import clean_source as _clean_src
    src = _html.escape(_clean_src(data.get("source") or f"{flag} 당일 등락"))
    # 부제 간결화 (사용자 2026-06-14 '쓸데없는건 빼고').
    # 업종 소스 정직 표기 — CN/JP=네이버 우선+야후 폴백, HK=야후 우선+네이버 폴백.
    _ind_src = ("업종=네이버+yfinance" if market in ("CN_A", "JP")
                else "업종=yfinance+네이버" if market == "HK" else "현재가는 그 나라 통화(표시 없으면 유로)" if market == "EU" else "업종=네이버")
    from bot.highlow_render import market_hours_label as _mhl
    from bot.highlow_render import movers_freshness as _mf
    _hrs = _mhl(market)
    sub = (f"{flag} 당일 등락 상·하위 30 · {src} · {(_hrs + ' · ') if _hrs else ''}"
           f"{_ind_src} · {_mf(market)}"
           + (f" · 마지막 갱신 {ts}" if ts else ""))
    _active = {"JP": "jpmovers", "CN_A": "cnmovers", "HK": "hkmovers", "EU": "eumovers"}.get(market, "hkmovers")
    return _tw_shell(f"{flag} 급등·급락", sub, body,
                     nav=_market_nav(market, _active), back=_asia_back(market))


def render_jp_stop_page() -> str:
    """일본 상한가·하한가(ストップ高/安) — TSE 制限値幅 도달 종목(전종목 스캔).
    KR/TW 상한가 미러: 티커(한글명)·현재가·등락률·시총·업종(거래량은 yfinance
    미populate라 생략). 결정적(공개 제한폭 표)."""
    try:
        from bot.jp_stop import fetch_jp_stop
        data = fetch_jp_stop()
    except Exception as exc:
        log.warning("jp_stop page: %s", exc)
        data = {"upper": [], "lower": [], "ts": "", "building": False, "status": {}}
    ts = _html.escape(data.get("ts", ""))
    up, low = data.get("upper", []), data.get("lower", [])
    if not up and not low:
        if data.get("building"):
            st = data.get("status") or {}
            tot = st.get("total")
            prog = f" (전종목 {tot})" if tot else ""
            body = ('<div class="empty">⏳ 상한가·하한가 산출 중'
                    f'{_html.escape(prog)}…<br>전종목 일봉 vs 制限値幅 스캔(수 분). '
                    '잠시 후 새로고침해 주세요.</div>')
        else:
            body = ('<div class="empty">상한가·하한가 데이터를 불러올 수 없습니다.<br>'
                    '(가격제한 도달 종목이 없거나 잠시 후 재시도.)</div>')
    else:
        from bot.highlow_render import (HL_SORT_JS, ind_dist_line, sort_by_mcap,
                                        stock_panel)
        up, low = sort_by_mcap(up), sort_by_mcap(low)
        body = ('<div class="grid">'
                + stock_panel("🔺 상한가 (ストップ高)", up, "ul-up", "JP",
                              ind_dist_line(up), show_vol=False)
                + stock_panel("🔻 하한가 (ストップ安)", low, "ul-low", "JP",
                              ind_dist_line(low), show_vol=False)
                + '</div>' + HL_SORT_JS)
    sc = data.get("scanned")
    sub = ("🇯🇵 일본 상한가·하한가(ストップ高/安) — 전일종가별 TSE 制限値幅 도달 · "
           + (f"{sc}종목 스캔 · " if sc else "")
           + "종목명=티커(한글) · 장중 1h 갱신·장 마감 후 고정(재스캔 0). "
           + (f"· 갱신 {ts}" if ts else ""))
    return _tw_shell("🇯🇵 일본 상한가·하한가", sub, body,
                     nav=_market_nav("JP", "jphighlow"), back=_asia_back("JP"))


def render_kr_prepost_page() -> str:
    """🌙 KR 장전·장후 시간외 급등·급락 TOP30 — 미국 `usprepost` 의 KR 버전.

    네이버 domestic `overMarketPriceInfo`(시간외단일가) 가격이 **정규장 종가
    대비** 얼마나 움직였나. NXT 수급 보드(외국인·기관 흐름)와 별개 — 이건 가격.
    유니버스 = 정규장 무버, 종목별 네이버 실시간으로 스캔.

    ⚠️ **거래소를 고르지 않는다**(사용자 2026-09-17 "합치기로 하자 … 미국처럼
    장후로"). 2026-09-16~17 에 잠깐 `/krafter`(KRX)·`/krprepost`(NXT) 두 장으로
    나눠 뒀는데, 네이버 응답의 시간외 블록이 하나뿐이고(#373b) KRX 창이 NXT 창의
    **진부분집합**이라 두 보드가 정의상 같은 목록을 냈다 — 화면에선 그게 "두
    시장의 시간외가 같다"는 시장 주장으로 읽혔다(#375). 한 장으로 합치고 창은
    `kr_session` **합집합**에서 받으며, 무엇을 재고 무엇을 안 쟀는지는
    `prepost_client.venue_attribution_note` 단일 출처가 보이는 줄로 말한다
    (#38·#43·#165).
    """
    try:
        from bot.prepost_client import (fetch_kr_prepost_movers,
                                        freshness_label, kr_prepost_status,
                                        retry_clause, scan_state,
                                        stored_missing_note, stored_note,
                                        venue_attribution_note)
        data = fetch_kr_prepost_movers()
        st = kr_prepost_status()
        note = venue_attribution_note()
    except Exception as exc:
        log.warning("kr prepost page: %s", exc)
        data = {"up": [], "down": [], "ts": "", "building": False,
                "status": {}, "session": "", "stale": False,
                "stale_min": None, "in_window": None,
                "stored_unreadable": False}
        st = {}
        note = ""
        # import 실패 폴백 — 단일출처 함수들이 없으니 **아무 주장도 하지 않는다**
        # (#165: 못 재면 단정 금지 · #54: 없는 것을 ✅ 로 찍지 않는다).
        stored_note = lambda *a, **k: ""            # noqa: E731
        stored_missing_note = lambda *a, **k: ""    # noqa: E731
        scan_state = lambda *a, **k: ""             # noqa: E731
        freshness_label = lambda *a, **k: ""        # noqa: E731
        retry_clause = lambda *a, **k: ""           # noqa: E731
    ts = _html.escape(data.get("ts", ""))
    up, down = data.get("up", []), data.get("down", [])
    sess = data.get("session") or ""
    # 패널 제목의 세션 라벨 — 원천이 말한 세션을 따른다. 고정 문자열로 두면
    # 장전에 '장후' 라고 적는다(#34). N4 뮤테이션이 통과해 회귀를 붙였다(#291).
    sess_kr = ("장전" if sess == "pre" else
               "장후" if sess == "post" else "장전·장후")
    from bot.kr_session import union_window_label
    win = union_window_label()
    if not up and not down:
        if data.get("building"):
            body = ('<div class="empty">⏳ 장전·장후 급등·급락 산출 중…<br>'
                    '네이버 시간외 스캔 중. 잠시 후 새로고침해 주세요.</div>')
        else:
            # 여기 오는 유일한 경로 = **저장분조차 없음**(있으면 위에서 서빙).
            # 그 사실을 적어야 '창 밖이라 안 보이는 것'과 안 갈린다(#82·#43).
            # '없음' 과 '못 읽음' 은 처방이 다르다 — 문구는 단일출처가 가른다
            # (#82·#379, 형제 US 와 같은 함수 #38).
            body = ('<div class="empty">장전·장후 급등·급락 데이터가 없습니다.<br>'
                    + _html.escape(stored_missing_note(data)) + '<br>'
                    f'{win} 에 확인해 주세요.</div>')
    else:
        from bot.highlow_render import HL_SORT_JS, sort_by_pct, stock_panel
        _o = dict(show_vol=True, show_value=True, show_ind=False)  # 가격·거래량·거래대금·시총
        up, down = sort_by_pct(up, gainers=True), sort_by_pct(down, gainers=False)
        body = ('<div class="grid">'
                + stock_panel(f"🚀 {sess_kr} 가장 많이 오른 TOP 30", up,
                              "kpp-up", "KR", "", **_o)
                + stock_panel(f"📉 {sess_kr} 가장 많이 내린 TOP 30", down,
                              "kpp-down", "KR", "", **_o)
                + '</div>' + HL_SORT_JS)
    # 이 보드가 무엇을 재고 있는지 — **보이는 줄**로(#43·#228 툴팁 금지).
    if note:
        body = f'<div class="sm-note">ℹ️ {_html.escape(note)}</div>' + body
    # 저장분이면 나이를 **숫자로** 같이(#202) — 판정은 payload 가 한다(#136).
    # 문구는 형제(US)와 `prepost_client.stored_note` 단일 출처(#38).
    _sn = stored_note(data, win) if (up or down) else ""
    if _sn:
        body = f'<div class="sm-note">{_html.escape(_sn)}</div>' + body
    # 스캔 상태 배너 — 직전 성공 스냅샷을 서빙 중인데 최근 집계가 실패/진행이면
    # 사용자가 화면에서 '왜 오늘 장전이 안 보이는지' 즉시 인지(silent-fail 제거,
    # 실수 #12). state=done(최신 반영)이면 배너 없음 — 스냅샷이 곧 최신.
    # `running` 도장은 **나이로 만료**시킨다 — 스캔이 죽으면 그 도장이 남는데
    # 상태 파일이 이제 영구 보존이라 '진행 중'이 영원한 거짓말이 된다(#25·#38).
    _state = scan_state(st)
    _stl = _html.escape(str((st or {}).get("ts_label") or ""))
    _retry = retry_clause(data.get("in_window"), win)
    if _state == "failed":
        _detail = _html.escape(str((st or {}).get("detail") or ""))
        _scanned = (st or {}).get("scanned")
        _scan_txt = f" · 스캔 {_scanned}종목" if _scanned is not None else ""
        body = (
            '<div style="margin:10px 0;padding:10px 14px;border-radius:8px;'
            'background:rgba(248,81,73,.12);border:1px solid rgba(248,81,73,.45);'
            'font-size:13px;line-height:1.55">'
            f'⚠️ <b>최근 시간외 집계 실패</b> — {_stl}{_scan_txt} · 사유: {_detail}<br>'
            # ⚠️ 스냅샷이 **없을 때** '아래는 직전 성공 스냅샷' 이라고 적으면
            # 바로 아래 '데이터가 없습니다' 와 한 화면이 두 말을 한다(#55·#43).
            + ('아래는 직전 성공 스냅샷입니다.' if (up or down)
               else '직전 성공 스냅샷도 없습니다.')
            # ⚠️ 옛 문구는 `{win} 창에서 **자동 재집계됩니다**` 였다 — 바로 아래
            # 저장분 줄이 #380 을 근거로 금지한 그 지킬 수 없는 약속의 동의어라
            # 한 화면이 두 말을 했다(독립 리뷰 M1). 두 줄이 **같은 함수**에서
            # 나오게 한다(#38·#147 — 형제를 즉시 grep).
            + (f' {_html.escape(_retry)}' if _retry else '')
            + '</div>') + body
    elif _state == "running":
        body = (
            '<div style="margin:10px 0;padding:10px 14px;border-radius:8px;'
            'background:rgba(56,139,253,.12);border:1px solid rgba(56,139,253,.45);'
            'font-size:13px;line-height:1.55">'
            f'⏳ <b>시간외 집계 진행 중</b> — {_stl} · 잠시 후 새로고침하면 최신으로 '
            '갱신됩니다. 아래는 직전 스냅샷.</div>') + body
    sub = (f"🇰🇷 {sess_kr} 시간외 급등·급락 상·하위 30 · 등락률=시간외가 vs 정규장 "
           "종가(시간외-정규장 격차) · 거래량·거래대금=시간외 세션 누적(정규장 별개) · "
           "실제 시간외 체결 종목만(미체결=전일가 placeholder 제외) · "
           # 저장분을 '실시간' 이라고 적으면 본문(💾 저장분 27시간 전)과 한 화면이
           # 두 말을 한다(#34·#55) — 부제도 payload 판정을 따른다(#136).
           + (freshness_label(data) or "네이버 실시간") + " · "
           f"{win} · 창에서 2분"
           + (f" · {ts} 기준" if ts else ""))
    return _tw_shell("🇰🇷 한국 장전·장후 급등·급락", sub, body,
                     nav=_market_nav("KR", "krprepost"), back=_asia_back("KR"))
