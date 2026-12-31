"""거래소 달력 보충 — 설치된 `exchange_calendars` 가 아직 모르는 휴장일을 더한다.

2026-12-31 실측: 4.13.4 의 상해(XSHG)·뭄바이(XBOM) 달력은 **2026-12-31 에서 끝난다**. 해가 바뀌는
순간 `is_session('2027-…')` 이 범위 밖 예외를 던져 중국 휴장 표시·목표가·업종 등락의 '직전 거래일'
판정이 전부 폴백으로 떨어진다. 새 판(4.13.5)에는 있지만 운영 venv 는 배포가 pip 를 돌리지 않으므로
코드가 채운다. 새 판이 깔려도 같은 날짜라 겹쳐도 무해하다.

출처 — XSHG: 상해거래소 「2027年休市安排」(2026-12-23 공지, exchange_calendars 4.13.5 와 일치) ·
XBOM·XTAI: exchange_calendars 4.13.5 · XKRX: 제헌절(7/17 토) 대체공휴일 7/19 — 언론 정리 기준이고
거래소 공고는 미확인. **2028년 것은 2027년 12월에 각 거래소 공지로 더한다.**
"""
from __future__ import annotations

EXTRA = {
    "XSHG": ["2027-01-01", "2027-02-05", "2027-02-08", "2027-02-09", "2027-02-10", "2027-02-11",
             "2027-02-12", "2027-04-05", "2027-05-03", "2027-05-04", "2027-05-05", "2027-06-09",
             "2027-09-15", "2027-10-01", "2027-10-04", "2027-10-05", "2027-10-06", "2027-10-07"],
    "XBOM": ["2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-14", "2027-04-15",
             "2027-04-19", "2027-05-17", "2027-06-16", "2027-10-29"],
    "XTAI": ["2027-02-02", "2027-02-03", "2027-04-06", "2027-12-24"],
    "XKRX": ["2026-07-17", "2027-07-19"],
}


def get_calendar(code: str):
    """`exchange_calendars.get_calendar` + 보충 휴장일. 예외는 그대로 올린다(부르는 쪽이 폴백)."""
    import exchange_calendars as xcals
    cal = xcals.get_calendar(code)
    extra = EXTRA.get(code)
    if not extra:
        return cal
    import pandas as pd
    days = [pd.Timestamp(d) for d in extra]
    end = pd.Timestamp(f"{max(days).year}-12-31")
    if cal.last_session >= end - pd.Timedelta(days=7) and not any(cal.is_session(d) for d in days):
        return cal                                             # 이미 다 안다
    base = type(cal)

    class _Extended(base):                                     # type: ignore[misc, valid-type]
        @property
        def adhoc_holidays(self):
            return sorted({pd.Timestamp(d) for d in super().adhoc_holidays} | set(days))

        @classmethod
        def bound_max(cls):
            top = base.bound_max()
            return top if top is None or top >= end else end

    return _Extended(start=cal.first_session, end=max(end, cal.last_session))
