"""Alpha-lab KRX 보강 — 과거 시점 시총(규모 구간)과 상장폐지 종목 시세(사용자 2026-12-23 "이어서 구현해줘").

이벤트 스터디(`bot.alpha_events`)의 두 한계를 메운다.
  ① 규모 맞춤 기준선: '전체 대비' 가 지수 대비 +3~7% 치우침(소형주 쏠림)을 같은 날 사건끼리 빼지만, 묶음마다
     규모 구성이 다르면 그 차이가 남는다. 그날 **전 상장 종목** 시총으로 5분위(1=소형 … 5=대형)를 매겨
     같은 날·같은 분위 사건끼리 비교한다. 사건일 당일 시총이 아니라 **사건일 이전 마지막 거래일** 값만 쓴다(E1).
  ② 상장폐지: 야후는 상장폐지 종목 시세를 대개 안 준다 — 그 사건이 빠지면 악재 묶음이 덜 나빠 보인다(생존 편향).
     KRX 일별 전 종목 시세(그날 상장돼 있던 종목 전부)로 그 종목의 시가를 채운다.

원천 = pykrx `get_market_cap_by_ticker(D, market="ALL")` · `get_market_ohlcv_by_ticker(D, market="ALL")` — 날짜당 1콜
(스크리너·kr_bulk_rank 가 이미 쓰는 검증된 호출, #150). 과거 날짜의 값은 바뀌지 않으므로 디스크에 영구 캐시하고,
한 실행이 새로 묻는 날짜 수는 `CALL_BUDGET` 까지만(나머지는 다음 실행이 잇는다). 거래일에 빈 응답은 '휴장' 이 아니라
'못 받음' 이므로 캐시하지 않는다(호출부는 벤치 지수 달력의 거래일만 묻는다). 국내 전용 — 미국은 과거 시점 시총·
상장폐지 시세 원천이 없어 지금 방식 그대로다(시장 특정 사유: KRX/pykrx).
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

KST = timezone(timedelta(hours=9))
CALL_BUDGET = 300          # 한 실행(run_all)이 KRX 에 새로 묻는 날짜 수 상한
SIZE_BUCKETS = 5
NET_INVESTOR = {"fnet": "외국인", "inet": "기관합계"}   # kind → pykrx 투자자 이름(daily_inst 가 쓰는 '기관합계' 와 같은 표기)
PAUSE_SEC = 0.5            # 실호출 사이 간격(테스트는 _pykrx_fetch 를 갈아 끼워 안 탄다)


class Budget:
    """한 실행의 KRX 호출 예산 + 같은 실행 안 메모리 캐시(캠페인끼리 같은 날짜 표를 다시 읽지 않게)."""

    def __init__(self, n: int = CALL_BUDGET):
        self.left = n
        self.calls = 0
        self.failed = 0
        self.skipped = 0          # 예산 밖이라 못 물은 날짜
        self.mem: dict = {}
        self.reason = ""          # 원천을 아예 못 쓰는 사유(로그인 없음 등) — 보고서에 싣는다


def _dir(root: Path) -> Path:
    return root / "_krx"


def _today() -> date:
    return datetime.now(KST).date()


def _pykrx_fetch(d: date, kind: str, budget: Budget) -> dict | None:
    """kind='size' → {코드: 분위(1~5)} · 'cap' → {코드: 시총(원)} · 'ohlcv' → {코드: [시가, 종가]} ·
    'fnet'/'inet' → {티커(.KS/.KQ): 외국인/기관 순매수대금(원)}. 못 받으면 None(캐시하지 않는다)."""
    try:
        from bot.pykrx_client import krx_login_ready
        if not krx_login_ready():
            budget.reason = "KRX 로그인 정보 없음(KRX_ID/KRX_PW)"
            return None
        from pykrx import stock

        from bot.daily_inst import _ensure_krx_timeout
        from bot.kr_bulk_rank import _frame
    except Exception as exc:                                   # noqa: BLE001
        budget.reason = f"pykrx 사용 불가({type(exc).__name__})"
        return None
    ds = d.strftime("%Y%m%d")
    # pykrx 요청엔 기본 timeout 이 없다 — KRX 가 응답 없이 멈추면 정기 실행 스레드가 영영 안 돌아온다(독립 리뷰 2026-12-23,
    # daily_inst 가 같은 이유로 붙이는 어댑터). 재로그인이 세션을 바꿀 수 있어 조회마다(순매수는 시장마다) 다시 붙인다.
    _ensure_krx_timeout()
    if budget.calls > 1:
        import time
        time.sleep(PAUSE_SEC)                     # 하루 최대 CALL_BUDGET 번 — 연달아 두드리지 않는다
    if kind == "size":
        df, note = _frame(stock, "get_market_cap_by_ticker", ds, market="ALL")
        if df is None or "시가총액" not in df.columns:
            return None
        caps = {}
        for i in df.index:
            try:
                v = float(df.loc[i, "시가총액"])
            except (TypeError, ValueError):
                continue
            if v > 0:
                caps[str(i).zfill(6)] = v
        return size_buckets(caps) or None
    if kind == "cap":
        df, note = _frame(stock, "get_market_cap_by_ticker", ds, market="ALL")
        if df is None or "시가총액" not in df.columns:
            return None
        caps = {}
        for i in df.index:
            try:
                v = float(df.loc[i, "시가총액"])
            except (TypeError, ValueError):
                continue
            if v > 0:
                caps[str(i).zfill(6)] = v
        return caps or None
    if kind in NET_INVESTOR:
        # 외국인·기관 순매수대금(원) — KOSPI·KOSDAQ 각 1콜(Daily 기관매수 `daily_inst.fetch_nets` 와 같은 호출, #38).
        # 한 시장이라도 비거나 전 종목 0 이면 **통째로** 못 받은 것이다(#280 반쪽을 완전본으로 굽지 않는다).
        out = {}
        for mkt, sfx in (("KOSPI", ".KS"), ("KOSDAQ", ".KQ")):
            _ensure_krx_timeout()
            df, note = _frame(stock, "get_market_net_purchases_of_equities", ds, ds, mkt, NET_INVESTOR[kind])
            col = next((c for c in (df.columns if df is not None else [])
                        if "순매수" in str(c) and "대금" in str(c)), None)
            if df is None or col is None:
                return None
            nonzero = 0
            for i in df.index:
                try:
                    v = float(df.loc[i, col])
                except (TypeError, ValueError):
                    continue
                if v == v:
                    out[f"{str(i).zfill(6)}{sfx}"] = v
                    nonzero += bool(v)
            if not nonzero:
                return None
        return out or None
    df, note = _frame(stock, "get_market_ohlcv_by_ticker", ds, market="ALL")
    if df is None or "시가" not in df.columns or "종가" not in df.columns:
        return None
    out = {}
    for i in df.index:
        try:
            o, c = float(df.loc[i, "시가"]), float(df.loc[i, "종가"])
        except (TypeError, ValueError):
            continue
        if o > 0 and c > 0:                       # 0 = 거래 없음(정지) · 장전 placeholder — 값으로 쓰지 않는다
            out[str(i).zfill(6)] = [o, c]
    return out or None


def size_buckets(caps: dict[str, float], n: int = SIZE_BUCKETS) -> dict[str, int]:
    """{코드: 시총} → {코드: 분위 1..n}(1 = 가장 작음). 같은 시총은 같은 분위. 순수."""
    if not caps:
        return {}
    order = sorted(caps.values())
    m = len(order)
    out = {}
    import bisect
    for k, v in caps.items():
        rank = bisect.bisect_left(order, v)       # 같은 값은 가장 낮은 순위로(동률 같은 분위)
        out[k] = min(n, rank * n // m + 1)
    return out


def day_table(root: Path, d: date, kind: str, budget: Budget, *, fetch=None) -> dict | None:
    """그날의 KRX 표(디스크 → 없으면 예산 안에서 원천). 오늘 이후 날짜는 묻지 않는다(아직 완결이 아니다)."""
    key = (kind, d)
    if key in budget.mem:
        return budget.mem[key]
    p = _dir(root) / f"{kind}_{d:%Y%m%d}.json"
    try:
        tbl = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(tbl, dict) and tbl:
            budget.mem[key] = tbl
            return tbl
    except Exception:                                          # noqa: BLE001
        pass
    if d >= _today() or budget.reason:
        budget.mem[key] = None
        return None
    if budget.left <= 0:
        budget.skipped += 1
        return None
    budget.left -= 1
    budget.calls += 1
    tbl = (fetch or _pykrx_fetch)(d, kind, budget)
    if not tbl:
        budget.failed += 1
        budget.mem[key] = None
        return None
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(tbl, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, p)
    except OSError as exc:
        log.warning("alpha_krx: %s 저장 실패 — %s", p.name, exc)
    budget.mem[key] = tbl
    return tbl


def kr_code(yf: str) -> str | None:
    """'005930.KS' → '005930'. 국내 6자리(영문 혼합 포함, #459)가 아니면 None."""
    from bot.krx_code import is_krx_code
    base, _, suf = (yf or "").partition(".")
    return base if suf in ("KS", "KQ") and is_krx_code(base) else None
