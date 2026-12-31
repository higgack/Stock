"""거래일(trading-day) 캘린더 — 휴장일까지 반영한 만기 계산.

`auto_resolve` 의 5거래일/N캘린더일 outcome 만기 계산은 지금 "yfinance 가
영업일만 반환 → target 이 weekend/holiday 면 다음 영업일 close" 휴리스틱에
의존한다. 대부분 맞지만 **readiness gate**(언제 outcome 을 시도할지)는
`holding_days + 3` 같은 캘린더-일 근사라, 윈도 안에 공휴일이 끼면 너무 일찍
발동해 부분(4일) 결과를 최종으로 기록하거나, 없으면 하루 늦는다.

이 모듈은 `exchange_calendars`(무료·무키·전 시장: XNYS/XKRX/XTKS/XTAI/
XSHG/XHKG)로 **거래일 N일 뒤**를 정확히 계산해 그 gate 를 정밀화한다.

graceful: 라이브러리 부재(샌드박스)·미지원 시장·어떤 예외든 **None** 반환 →
호출부가 기존 캘린더-일 휴리스틱으로 폴백(회귀 0). universal — 전 시장 동일.
실측 검증은 VM(exchange_calendars + pandas 설치)에서.
"""
from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)

# 우리 detect_market() 코드 → exchange_calendars 코드.
_MARKET_TO_XCAL = {
    "US": "XNYS",
    "KR": "XKRX",
    "JP": "XTKS",
    "TW": "XTAI",
    "CN_A": "XSHG",
    "HK": "XHKG",
    "EU": "XETR",          # 나라마다 쉬는 날이 조금씩 다르다 — 독일 달력을 대표로 쓴다
}

# get_calendar() 는 비싸므로(수년치 세션 생성) 모듈 캐시.
_CAL_CACHE: dict = {}
_FAILED: set = set()   # 한 번 실패한 코드는 재시도 안 함(로그 도배 방지)


# 설치된 라이브러리가 아직 모르는 휴장일(평일만). 서버는 판을 저절로 올리지 않아 목록을 여기 둔다 — 라이브러리가 이미 알면 겹쳐도 같다.
# 한국: 2026년부터 제헌절이 다시 쉬는 날(2027 은 토요일이라 월요일 대체) · 중국: 상하이·선전거래소 2026-12-23 공지(라이브러리 4.13.4 는 2026년까지만 안다).
CLOSED = {
    "XKRX": ("2026-07-17", "2027-07-19"),
    "XSHG": ("2027-01-01", "2027-02-05", "2027-02-08", "2027-02-09", "2027-02-10", "2027-02-11", "2027-02-12", "2027-04-05", "2027-05-03", "2027-05-04", "2027-05-05",
             "2027-06-09", "2027-09-15", "2027-10-01", "2027-10-04", "2027-10-05", "2027-10-06", "2027-10-07"),
}


def open_calendar(code: str):
    """거래소 달력 하나 — 우리가 아는 휴장일을 보태서 연다. 라이브러리가 없거나 코드를 모르면 예외."""
    import exchange_calendars as xcals
    cal = xcals.get_calendar(code)
    try:
        import pandas as pd
        days = [pd.Timestamp(d) for d in CLOSED.get(code, ())]
        far = pd.Timestamp(f"{max(d.year for d in days)}-12-31") if days else None
        if not days or cal.last_session.year >= far.year and not any(cal.is_session(d) for d in days if cal.first_session <= d <= cal.last_session):
            return cal
        base = type(cal)

        class Known(base):                                      # 휴장일과 끝 날짜만 넓힌다 — 여닫는 시각·점심시간은 그대로
            @property
            def adhoc_holidays(self):
                return sorted({pd.Timestamp(d) for d in (*super().adhoc_holidays, *days)})

            @classmethod
            def bound_max(cls):
                old = base.bound_max()
                return None if old is None else max(old, far)
        return Known(end=max(far, cal.last_session))
    except Exception as exc:                                   # noqa: BLE001 — 보태지 못해도 라이브러리 달력은 쓴다
        log.warning("market_calendar: %s 달력에 휴장일을 보태지 못했습니다(%s: %s)", code, type(exc).__name__, exc)
        return cal


def _calendar(market: str):
    """market → ExchangeCalendar 또는 None(graceful)."""
    code = _MARKET_TO_XCAL.get(market)
    if not code or code in _FAILED:
        return None
    if code in _CAL_CACHE:
        return _CAL_CACHE[code]
    try:
        cal = open_calendar(code)
        _CAL_CACHE[code] = cal
        return cal
    except Exception as exc:
        _FAILED.add(code)
        log.info("market_calendar: %s unavailable (%s) — falling back to heuristic", code, exc)
        return None


def _back_trading_days(cal, date_str: str, k: int) -> Optional[str]:
    """`date_str` 이하 마지막 세션에서 **k 거래일 앞(과거)**. k=0 이면 그 세션."""
    try:
        import pandas as pd
        end = pd.Timestamp(date_str)
        start = end - pd.Timedelta(days=k * 2 + 20)
        sessions = cal.sessions_in_range(start.strftime("%Y-%m-%d"),
                                         end.strftime("%Y-%m-%d"))
        if sessions is None or len(sessions) == 0:
            return None
        idx = len(sessions) - 1 - k
        if idx < 0:
            return None       # 윈도가 짧음 → 폴백
        return sessions[idx].strftime("%Y-%m-%d")
    except Exception as exc:
        log.debug("market_calendar._back_trading_days(%s,%d) failed: %s",
                  date_str, k, exc)
        return None


def last_session_on_or_before(market: str, date_str: str) -> Optional[str]:
    """`date_str` **이하** 마지막 거래일. 휴장일/주말이면 그 직전 세션.

    '마지막 완결 세션' 계산의 기본 벽돌이다. `add_trading_days(.., 0)` 은
    **앞방향** 의미(그 날 또는 그 이후 첫 세션)라 휴일에 부르면 **미래**를
    돌려준다 — 그걸 과거 의미로 쓰다 신선도 판정이 뒤집혔다(2026-08-20)."""
    cal = _calendar(market)
    if cal is None:
        return None
    return _back_trading_days(cal, date_str, 0)


def sessions_behind(market: str, have: str, expected: str) -> Optional[int]:
    """`have` 가 `expected` 보다 **몇 세션** 뒤인가(같으면 0). 못 재면 None.

    달력 없이 날짜 차이로 세면 연휴가 그대로 오차가 된다(#29 위치·달력일로
    되짚은 기간 라벨은 시계열이 성기면 거짓말한다). 판정 불가는 0 이 아니라
    None 이다 — 0 으로 두면 '한 봉으로 이을 수 있다'로 잘못 읽힌다(#54).
    """
    cal = _calendar(market)
    if cal is None or not have or not expected:
        return None
    try:
        import pandas as pd
        if pd.Timestamp(have) > pd.Timestamp(expected):
            return 0
        sessions = cal.sessions_in_range(have, expected)
        if sessions is None or len(sessions) == 0:
            return None
        # `have` 가 **세션일 때만** 자기 자신이 포함되므로 1을 뺀다. 휴일
        # 봉(원천이 준 비거래일 날짜)이면 포함되지 않으므로 빼면 하나 모자란다
        # — 그러면 '2세션 뒤짐'을 1로 보고 못 잇는 보강을 시도한다(독립 리뷰
        # 2026-09-08). `is_session` 으로 갈라야 옳다.
        try:
            self_is_session = bool(cal.is_session(pd.Timestamp(have)))
        except Exception:                                      # noqa: BLE001
            self_is_session = True
        return max(0, len(sessions) - (1 if self_is_session else 0))
    except Exception as exc:                                   # noqa: BLE001
        log.debug("market_calendar.sessions_behind(%s,%s,%s) failed: %s",
                  market, have, expected, exc)
        return None


def sessions_between(market: str, start: str, end: str) -> Optional[list]:
    """``[start, end]`` 안의 거래일(YYYY-MM-DD 오름차순). 못 재면 None — 빈 리스트와
    다르다(빈 리스트 = 그 구간에 거래일이 정말 없음). 원천 일별 행이 그 구간의 거래일을
    빠짐없이 주었는지 대조하는 데 쓴다(KIS 수급 'N거래일 누적' — 실수 #433, 원천이 거래
    0 인 날을 빼고 주면 5개 행이 5거래일이 아니다). graceful — 라이브러리/시장 미지원·예외."""
    cal = _calendar(market)
    if cal is None or not start or not end:
        return None
    try:
        import pandas as pd
        if pd.Timestamp(start) > pd.Timestamp(end):
            return []
        sessions = cal.sessions_in_range(start, end)
        return [s.strftime("%Y-%m-%d") for s in sessions]
    except Exception as exc:                                   # noqa: BLE001
        log.debug("market_calendar.sessions_between(%s,%s,%s) failed: %s",
                  market, start, end, exc)
        return None


def add_trading_days(market: str, date_str: str, n: int) -> Optional[str]:
    """`date_str`(YYYY-MM-DD, 거래일 가정)의 세션 기준 **거래일 n일 뒤** 날짜.

    예: 금요일 + 5거래일 = 다음 주 금요일(공휴일 없으면), 윈도에 공휴일이
    끼면 그만큼 뒤로. n=0 이면 date_str 자신(또는 그 이후 첫 세션). graceful
    None — 라이브러리/시장 미지원·예외 시.

    ⚠️ **음수 n**(과거 방향)도 지원한다. 예전엔 앞방향 범위를 `sessions[n]`
    으로 인덱싱해 n=-1 이 창의 **마지막**(=미래) 세션을 집었다 — 2026-08-20
    실측에서 `add_trading_days("KR","2026-08-20",-1)` 이 **2026-09-07**(18일
    뒤)을 돌려줬다. 캘린더 미설치 환경에선 폴백이라 드러나지 않다가, 설치
    직후 신선도 판정이 통째로 미래를 기대하게 되는 함정이었다."""
    cal = _calendar(market)
    if cal is None:
        return None
    if n < 0:
        return _back_trading_days(cal, date_str, -n)
    try:
        import pandas as pd
        start = pd.Timestamp(date_str)
        # 거래일 n 개를 담기 충분한 캘린더-일 윈도(공휴일 다발 가정 여유).
        end = start + pd.Timedelta(days=n * 2 + 20)
        sessions = cal.sessions_in_range(
            start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
        )
        if sessions is None or len(sessions) == 0:
            return None
        # sessions_in_range 는 start 이상 세션을 오름차순 반환 → [0] 이 day0
        # (date_str 이 세션이면 자기 자신). [n] 이 거래일 n일 뒤.
        if n >= len(sessions):
            return None   # 윈도가 짧음(버퍼상 거의 없음) → 폴백
        return sessions[n].strftime("%Y-%m-%d")
    except Exception as exc:
        log.debug("market_calendar.add_trading_days(%s,%s,%d) failed: %s",
                  market, date_str, n, exc)
        return None


def future_sessions(market: str, date_str: str, n: int) -> Optional[list]:
    """`date_str` **다음** 거래일부터 n개 세션(YYYY-MM-DD 오름차순) — 한 번의
    `sessions_in_range` 로 뽑는다(add_trading_days 를 n 번 호출하면 같은 윈도를
    n 번 계산).

    용도: 일목균형표 선행스팬은 26봉 **앞**에 그리는데 그 자리엔 아직 캔들이
    없어 시간축 값을 만들어 줘야 한다(bot/chart_data.py). graceful None —
    라이브러리/시장 미지원 시 호출부가 주5일 근사로 폴백."""
    cal = _calendar(market)
    if cal is None or n <= 0:
        return None
    try:
        import pandas as pd
        start = pd.Timestamp(date_str) + pd.Timedelta(days=1)
        # 거래일 n 개를 담기 충분한 캘린더-일 윈도(연휴 다발 가정 여유).
        end = start + pd.Timedelta(days=n * 2 + 20)
        sessions = cal.sessions_in_range(
            start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
        )
        if sessions is None or len(sessions) < n:
            return None      # 윈도 부족(버퍼상 거의 없음) → 폴백
        return [s.strftime("%Y-%m-%d") for s in sessions[:n]]
    except Exception as exc:
        log.debug("market_calendar.future_sessions(%s,%s,%d) failed: %s",
                  market, date_str, n, exc)
        return None


def next_trading_day(market: str, date_str: str) -> Optional[str]:
    """`date_str` **이상** 첫 거래일(YYYY-MM-DD). date_str 이 세션이면 자기
    자신. graceful None."""
    cal = _calendar(market)
    if cal is None:
        return None
    try:
        import pandas as pd
        start = pd.Timestamp(date_str)
        end = start + pd.Timedelta(days=25)   # 다음 세션 찾기 충분
        sessions = cal.sessions_in_range(
            start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")
        )
        if sessions is None or len(sessions) == 0:
            return None
        return sessions[0].strftime("%Y-%m-%d")
    except Exception as exc:
        log.debug("market_calendar.next_trading_day(%s,%s) failed: %s",
                  market, date_str, exc)
        return None


def is_trading_day(market: str, date_str: str) -> Optional[bool]:
    """date_str 이 그 시장의 거래일인가. graceful None(판단 불가)."""
    cal = _calendar(market)
    if cal is None:
        return None
    try:
        import pandas as pd
        return bool(cal.is_session(pd.Timestamp(date_str)))
    except Exception:
        return None
