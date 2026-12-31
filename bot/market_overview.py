"""Market overview data collection — yfinance batch + FRED + Finnhub.

Provides data for the market.html landing page:
  - Global market snapshot (indices, FX, commodities, crypto, FRED indicators)
  - Upcoming earnings calendar (Finnhub)
  - Recent KR research actions (한경 컨센서스 list page)

All free, LLM 0, ₩0.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import requests
import yfinance as yf

log = logging.getLogger("bot.market_overview")

_CACHE_DIR = Path.home() / ".tradingagents" / "cache" / "market_overview"
# 스냅샷 — ALL_CARDS 는 지수·환율·원자재·코인·VIX 뿐(개별 종목 카드 없음) +
# 전부 네이버(nv*) → _all_yf_tickers 보통 0, yf 경로 무동작(홈 스냅샷 야후 0).
# 라이브 fast_info throttle(_LIVE_TTL)·YF_PAUSE 는 야후 잔존 시 대비로만 유지.
# Finviz 업종 TTL 은 각 클라이언트 별도(안티봇 경계 — 건드리지 말 것).
_CACHE_TTL_SEC = 30  # 30초 (사용자 2026-06-15 '네이버 다 실시간')

# fast_info(라이브 quote API) throttle — 야후가 fast_info 만 쉽게 rate-limit.
# 홈 스냅샷(ALL_CARDS)은 지수·환율·원자재·코인·VIX 뿐이고 전부 네이버 → fast_info
# 호출 사실상 0(_all_yf_tickers 보통 빈 리스트). _LIVE_TTL 은 야후 잔존(미래 추가
# 종목 등) 대비 방어적 throttle 로만 유지 — 야후 rate-limit 시 daily 폴백.
_LIVE_TTL = 60      # fast_info 라이브 throttle (잔존 야후 대비 방어 — 홈은 보통 미사용)
_LAST_LIVE: dict = {}
_LAST_LIVE_TS = 0.0

# 배포-인지 캐시 솔트 (사용자 2026-06-12 '대시보드 반영 너무 느려') —
# git reset --hard 배포가 이 모듈을 갱신하면 mtime 이 바뀜 → 솔트 포함
# 캐시 키가 즉시 무효화 → 위젯 로직/universe 변경이 같은 날 day-key
# 캐시(12h TTL)에 막혀 수 시간 안 보이던 클래스(#281 실적 450 확장이
# 12:01 옛 캐시에 가려진 케이스) 영구 차단. 코드 무변경 배포면 mtime
# 그대로 = 캐시 보존(불필요 refetch 0).
try:
    _CODE_SALT = str(int(os.path.getmtime(__file__)))[-6:]
except OSError:
    _CODE_SALT = "0"

# ── Market Snapshot Ticker Groups ────────────────────────────────────

# 사용자 2026-06-17 재구성: KR→JP→CN(상해·심천)→HK→TW→MY→ID→IN 순. VN(VN-Index·하노이
# HNX) 제거, 말레이시아·인도네시아를 옛 이머징 카드에서 여기로 이동(JCI→IDX종합 개명).
# 전부 네이버(nvd:domestic / nvi:worldstock index reutersCode, VM probe 확정).
CARD_ASIA = [
    ("KR 코스피", "nvd:KOSPI"),    # 네이버 polling/domestic
    ("KR 코스닥", "nvd:KOSDAQ"),
    ("JP 니케이 225", "nvi:.N225"),
    ("CN 상해 종합", "nvi:.SSEC"),
    ("CN 심천 종합", "nvi:.SZSC"),  # VM probe 확정 .SZSC
    ("HK 홍콩 항셍", "nvi:.HSI"),
    ("TW 대만 가권", "nvi:.TWII"),
    ("MY 말레이시아 KLCI", "nvi:.KLSE"),     # 옛 이머징 카드에서 이동
    ("ID 인도네시아 IDX종합", "nvi:.JKSE"),  # 옛 'JCI' → 'IDX종합' (사용자 2026-06-17)
    ("IN 인도 Sensex", "nvi:.BSESN"),
]

# 사용자 2026-06-14 '다 네이버로' — 세계 cross-rate 는 네이버 exchangeWorld(nvx:).
# 원/달러·엔/원은 KRW-base 라 exchangeWorld 미포함(KRW 부재) → 네이버 marketindex/
# exchange(nvk:FX_*)로 가져온다. **야후 아님** (옛 'yfinance 유지' 주석 정정 2026-06-15).
# ── FX: 전 통화를 **해당통화/달러**(1달러당 그 통화 단위)로 통일 ──────────
# 사용자 2026-09-11 "환율을 모든게 해당통화/달러 기준으로 해줘. 지금은 일부는
# 아닌것 같은데". 실제로 세 벌이 섞여 있었다(캡처 실측):
#   · KR 원/달러 1,343 · CN·HK·TW·IN·CH = USD 가 분자 → **이미 맞다**
#   · EU 1.16 · GB 1.35 · AU 0.72 = 시장 관례가 `EURUSD`(달러가 **분자**)라
#     "유로/달러" 라고 적어 놓고 **1유로당 달러**를 보여 주고 있었다(#34 라벨과
#     기준이 어긋난 것) — 세로로 읽으면 1,343 옆에 1.16 이 놓여 같은 열의
#     뜻이 갈린다(#32).
#   · JP 는 아예 달러 기준이 아니었다(엔/원 100엔).
#
# ⚠️ 역수를 취할 땐 **퍼센트를 되계산**해야 한다. 부호만 뒤집으면 크기가 틀린다:
#   X 가 a→b 로 r 만큼 변하면 1/X 는 -r/(1+r) 만큼 변한다(r=10% 면 -9.09%).
#   그래서 close·prev 를 각각 뒤집고 **거기서** pct 를 다시 만든다(#33 화면의
#   두 칸으로 눈으로 검산해도 맞아야 한다).
# ⚠️ 그리고 **원천이 직접 주는 쌍을 먼저** 쓴다 — 113쌍을 주므로 `USDJPY` 가
#   있으면 역수를 만들 이유가 없다(#32 자체계산은 원천이 없을 때만 · #141).
def fx_per_dollar(pool: dict, ccy: str) -> Optional[dict]:
    """{close, prev, pct, basis} — 1달러당 `ccy` 단위. 없으면 None(순수).

    `basis`: 'direct'(원천이 USD{ccy} 를 줌) | 'inverted'({ccy}USD 를 뒤집음).
    화면이 그 사실을 말할 수 있게 남긴다(#43·#136) — 지금은 라벨이 같아
    표시하진 않지만, 갈리면 진단이 가른다.
    """
    ccy = (ccy or "").upper()
    if not ccy:
        return None
    rec = pool.get(f"USD{ccy}")
    if rec and rec.get("close"):
        return {"close": rec["close"], "prev": rec.get("prev"),
                "pct": rec.get("pct"), "basis": "direct"}
    rec = pool.get(f"{ccy}USD")
    if not rec:
        return None
    close, prev = rec.get("close"), rec.get("prev")
    if not close:                      # 0·None 은 뒤집을 수 없다(#242 or 0 금지)
        return None
    inv_close = 1.0 / close
    inv_prev = (1.0 / prev) if prev else None
    # pct 는 뒤집은 값에서 **다시** 만든다 — 원천 pct 를 음수로 만들면 틀린다
    pct = ((inv_close - inv_prev) / inv_prev * 100.0) if inv_prev else None
    return {"close": inv_close, "prev": inv_prev, "pct": pct, "basis": "inverted"}


# `nvxp:` = 해당통화/달러(1달러당 그 통화). 원천이 직접 주면 그것, 아니면 역수.
# 라벨도 전부 `<통화>/달러` 로 통일한다 — 라벨과 기준이 어긋나면 그 자체가
# 거짓말이고, 세로로 읽는 자리에선 특히 그렇다(#34·#32).
CARD_FX = [
    ("KR 원/달러", "nvk:FX_USDKRW"),       # 네이버 marketindex/exchange (KRW 는 cross-rate 풀에 없다)
    ("JP 엔/달러", "nvxp:JPY"),            # 2026-09-11: 옛 '엔/원(100엔)' 은 달러 기준이 아니었다
    ("EU 유로/달러", "nvxp:EUR"),          # 옛 nvx:EURUSD 는 **1유로당 달러**였다
    ("GB 파운드/달러", "nvxp:GBP"),        # 옛 nvx:GBPUSD 동일
    ("CN 위안/달러", "nvxp:CNY"),          # 라벨이 '달러/위안' 으로 뒤집혀 있었다
    ("HK 홍콩달러/달러", "nvxp:HKD"),
    ("TW 대만달러/달러", "nvxp:TWD"),
    ("IN 루피/달러", "nvxp:INR"),
    ("AU 호주달러/달러", "nvxp:AUD"),      # 옛 nvx:AUDUSD 는 **1호주달러당 달러**였다
    ("CH 스위스프랑/달러", "nvxp:CHF"),
]

# 사용자 2026-06-14 '다 네이버로' — 원자재를 네이버 marketindex(nv:symbolCode)로
# 전환(fast_info 무관, 1분). 두바이유(DCB)·알루미늄합금(AA) 포함. 대두는 매크로로.
CARD_COMMODITIES = [
    ("WTI 유가", "nv:CL"),
    ("브렌트유", "nv:BRN"),
    ("두바이유", "nv:DCB"),
    ("천연가스", "nv:NG"),
    ("국제 금", "nv:GC"),
    ("국제 은", "nv:SI"),
    ("구리", "nv:HG"),
    ("알루미늄", "nv:AA"),
    ("니켈", "nv:NI"),               # 사용자 2026-06-14 (네이버 metals)
]

# 사용자 2026-06-14: 이더리움 다음 테더 추가. VIX 는 네이버 worldstock(.VIX).
CARD_SENTIMENT = [
    ("VIX (공포지수)", "nvi:.VIX"),
    # 코인 = 네이버 업비트 시세(nvc:, 원화). 사용자 2026-06-14 '코인도 다 네이버'.
    # ⚠️ 업비트 원화시장이라 값 ₩. 업비트 미상장(BNB 등)은 graceful 블랭크.
    ("비트코인", "nvc:BTC"),
    ("이더리움", "nvc:ETH"),
    ("테더", "nvc:USDT"),
    ("USD코인", "nvc:USDC"),
    ("리플", "nvc:XRP"),
    ("솔라나", "nvc:SOL"),
    ("트론", "nvc:TRX"),  # 사용자 2026-06-14 BNB(업비트 미상장) 대신 트론
    ("도지코인", "nvc:DOGE"),
]

# 사용자 2026-06-14: 러셀 다음 다우운송·필라델피아반도체·나스닥바이오·KBW은행.
# 사용자 2026-06-14 '다 네이버로' — yfinance(^) → 네이버 worldstock(nvi:reutersCode).
# 확인된 ^XXX→.XXX 패턴(.N225/.TWII/.HSI/.VIX/.SOX/.BSESN). S&P 는 네이버 .INX.
# 사용자 2026-08-01: 다우운송 제거 → XLK(기술) 추가 — GICS 11개 섹터 중 유일하게
# 미보유였던 섹터(당시 SOX 반도체가 대신 커버한다고 봤으나 SOX 는 반도체 한정이라
# 소프트웨어 포함 기술 섹터 전체 대표성이 약함 + 비중(~30%) 최대 섹터가 무대표).
CARD_US = [
    ("us S&P 500", "nvi:.INX"),
    ("us 나스닥 종합", "nvi:.IXIC"),
    ("us 다우 존스", "nvi:.DJI"),
    ("필라델피아 반도체", "nvi:.SOX"),
    ("XLK 기술", "nve:XLK"),   # 사용자 2026-08-01: 반도체(SOX) 바로 아래로 이동
    # 섹터 ETF (네이버 worldstock/etf, nve: bare 티커). 사용자 2026-06-17 재구성:
    # XLE 는 '미국 지수-2'로 이동, XLC(커뮤니케이션) 추가, 순서 XLF→XLV→XLC→XLP.
    ("XLF 금융", "nve:XLF"),
    ("XLV 헬스케어", "nve:XLV"),
    ("XLC 커뮤니케이션", "nve:XLC"),
    ("XLP 필수소비", "nve:XLP"),
]

# 사용자 2026-06-14: 선물에 운송(운임지수) 추가 — 중국컨테이너(CCFI)·BDI 건화물.
# 네이버 marketindex/transport(nv:) — energy/metals 와 동일 구조, 주간 갱신.
CARD_FUTURES = [
    ("us S&P 500 선물", "nvf:EScv1"),     # 네이버 worldstock/futures (사용자 2026-06-14)
    ("us 다우 존스 선물", "nvf:YMcv1"),
    ("us 나스닥 100 선물", "nvf:NQcv1"),
    ("us 러셀 2000 선물", "nvf:RTYcv1"),
    ("BDI 건화물 운임", "nv:BADI"),
    ("중국컨테이너 운임 (CCFI)", "nv:CCFI"),
]

# 네이버 지수선물 reutersCode → 야후 연속 선물 티커(폴백 전용, 2026-12-21).
NVF_YF = {"EScv1": "ES=F", "YMcv1": "YM=F", "NQcv1": "NQ=F", "RTYcv1": "RTY=F"}

CARD_EU = [
    ("EU 유로 스톡스 50", "nvi:.STOXX50E"),
    ("DE 독일 DAX", "nvi:.GDAXI"),
    ("GB 영국 FTSE 100", "nvi:.FTSE"),
    ("FR 프랑스 CAC 40", "nvi:.FCHI"),
    ("IT 이탈리아 FTSE MIB", "nvi:.FTMIB"),
    ("NL 네덜란드 AEX", "nvi:.AEX"),   # 사용자 2026-06-14 스위스 SMI 대신 네덜란드 AEX
]

# 사용자 2026-06-17: 옛 '아메리카 & 이머징'(호주·브라질·멕시코·아르헨티나·인니·말련)
# 폐기 → '미국 지수-2'(미국 섹터 ETF). nve: bare 티커 — XLY/XLI/XLE/XLU/XLRE(표준
# SPDR 섹터) 네이버 etf 커버, AIQ(테마) 등 네이버 미커버는 _fetch_etf_quotes 의
# yfinance 폴백으로 채움(YF_PAUSE 시 미커버만 블랭크). 인니·말련은 아시아 카드로 이동.
CARD_US2 = [
    ("XLY 임의소비", "nve:XLY"),   # 사용자 2026-06-17 TSLL→XLY (XLP 필수소비 대응)
    ("XLI 산업재", "nve:XLI"),
    ("XLE 에너지", "nve:XLE"),
    ("XLU 유틸리티", "nve:XLU"),
    ("XLRE 부동산", "nve:XLRE"),   # 사용자 2026-08-01: IYR(iShares) → 표준 SPDR XLRE
    # 사용자 2026-06-17: AIQ(테마 ETF·네이버 etf 미커버 → '—' 빈칸)를 XLB(소재)로
    # 대체(표준 SPDR이라 네이버 커버, 빈칸 해소). 보유 섹터: XLF·XLV·XLC·XLP(지수1) +
    # XLY·XLI·XLE·XLU·XLRE(지수2) + XLB(소재) + XLK(지수1, 2026-08-01 추가) —
    # GICS 11개 섹터 전부 표준 SPDR ETF 로 보유.
    ("XLB 소재", "nve:XLB"),
]

ALL_CARDS = [
    ("한국 & 아시아", CARD_ASIA),
    ("주요 환율 (FX)", CARD_FX),
    ("핵심 지표 (금리/경제)", None),  # FRED — handled separately
    ("원자재 & 귀금속", CARD_COMMODITIES),
    ("시장 심리 & 코인", CARD_SENTIMENT),
    ("미국 지수", CARD_US),
    ("미국 지수-2", CARD_US2),   # 사용자 2026-06-17 (옛 '아메리카 & 이머징' 대체)
    ("미국 지수 선물 & 운송 (Futures)", CARD_FUTURES),
    ("유럽 지수", CARD_EU),
]

# ── FRED Economic Indicators ────────────────────────────────────────

# 사용자 2026-06-14: 달러인덱스·FFR 제거, 2년·GDP성장률 추가. 순서 = 사용자 지정.
# ⚠️ 라벨은 **짧게**. 핵심 지표 카드는 300px 그리드라 라벨이 길면 두 줄로
# 접히고 옆 카드와 행 높이가 어긋난다(사용자 2026-08-18 "(금리) 같은 글자
# 빼서 옆과 높이를 맞춰줘"). 카드 제목이 이미 "금리/경제" 라 중복이었다.
FRED_INDICATORS = [
    ("US 미국채 2년", "DGS2", "%", 90),
    ("US 미국채 10년", "DGS10", "%", 90),
    ("US 미국채 30년", "DGS30", "%", 90),
    ("JOLTS (비농업 구인)", "JTSJOL", "M", 365),
    ("실업수당 청구 (신규)", "ICSA", "", 90),
    ("GDP 성장률 (QoQ)", "A191RL1Q225SBEA", "%", 400),
    ("근원 PCE (YoY)", "PCEPILFE", "%", 730),  # 사용자 2026-06-14 GDP 다음
    ("소매판매 (YoY)", "RSAFS", "%", 400),
    ("CPI (YoY)", "CPIAUCSL", "%", 730),
    # ⚠️ 라벨에 **어느 PPI 인지** 박는다. 매크로 스냅샷은 최종수요
    # (PPIFIS)를 "미국 PPI" 로 부르는데 여기는 원자재 전체(PPIACO)라
    # YoY 가 크게 갈린다(2026-08-20 실측: 8.27% vs 4.84%). 이름이 같으면
    # 두 화면 중 하나가 틀린 것처럼 보인다 — 실제론 다른 지표다.
    ("PPI 원자재 (YoY)", "PPIACO", "%", 730),
]

_DOLLAR_INDEX_TICKER = "DX-Y.NYB"



# ── yfinance batch fetch ────────────────────────────────────────────

# 네이버 경유 접두 — 여기 없는 접두는 야후 티커로 샌다(홈 스냅샷 '야후 0' 계약이
# 깨진다). 두 곳에 열거하면 한쪽만 고쳐지므로 **단일 출처**로 둔다(#24·#38).
NAVER_PREFIXES = ("nv:", "nvi:", "nvd:", "nvx:", "nvxp:", "nvk:",
                  "nvf:", "nvc:", "nve:")


def _all_yf_tickers() -> list[str]:
    """Collect all yfinance tickers needed."""
    tickers = []
    for _, items in ALL_CARDS:
        if items is None:
            continue
        for _, tk in items:
            if tk.startswith(NAVER_PREFIXES):
                continue  # 네이버 (marketindex/worldstock/domestic/exchange/futures/coin/etf)
            tickers.append(tk)
    # ALL_CARDS = 지수·환율·원자재·코인·VIX 뿐(개별 종목 카드 없음) + 전부 네이버
    # (nv*) → 이 함수는 보통 **빈 리스트**(홈 스냅샷 야후 0). 실적/리서치 유니버스는
    # ALL_CARDS 와 별개(다가오는 실적은 yfinance .calendar, 스냅샷 무관).
    return tickers


def _fetch_yf_batch() -> dict[str, dict]:
    """{ticker: {close, prev_close, change, pct}} — '오늘' 값 기준.

    ⚠️ 일봉(yf.download period=5d, interval=1d)의 iloc[-1]은 '확정된 마지막
    일봉'이라, 아시아 지수(코스피/대만/니케이 등)는 Yahoo 일봉 갱신 지연으로
    하루 늦게(어제 종가) 나오는 버그가 있었다. → fast_info(last_price +
    previous_close, 견적 기반 near-real-time)를 1차로 써 '오늘 값 + 오늘 등락'
    을 정확히 잡고, 실패 종목만 일봉으로 폴백(회귀 0)."""
    tickers = _all_yf_tickers()
    result: dict[str, dict] = {}
    # YF_PAUSE(사용자 2026-06-14 '정지게이트 모두 추가') → yfinance skip, 직전 성공
    # 배치를 디스크에서 반환(홈 지수 stale 유지·블랭크 방지). 네이버·FRED 는 무관.
    _bc = _CACHE_DIR / "yf_batch_snapshot.json"
    try:
        from bot.finviz_client import yf_paused
        if yf_paused():
            try:
                return json.loads(_bc.read_text())
            except Exception:
                return {}
    except Exception:
        pass

    # 1) 일봉 batch — 폴백용 (fast_info 없는 종목)
    daily: dict[str, tuple[float, float]] = {}
    try:
        # 야후 티커 0(전부 네이버, 사용자 2026-06-15) → download 생략(빈 문자열 호출
        # → 로그 스팸 차단). 아래 네이버 병합이 result 를 채운다.
        df = (yf.download(" ".join(tickers), period="5d", progress=False,
                          threads=True, timeout=20) if tickers else None)
        if df is not None and not df.empty:
            for tk in tickers:
                try:
                    closes = (df["Close"][tk] if len(tickers) > 1
                              else df["Close"]).dropna()
                    if len(closes) >= 1:
                        cur = float(closes.iloc[-1])
                        prev = float(closes.iloc[-2]) if len(closes) >= 2 else cur
                        daily[tk] = (cur, prev)
                except Exception:
                    continue
    except Exception as exc:
        log.warning("market_overview: yf daily batch error: %s", exc)

    # 2) fast_info live — 오늘 값(last_price) + 어제 종가(previous_close)
    def _live(tk: str):
        try:
            fi = yf.Ticker(tk).fast_info
            lp = getattr(fi, "last_price", None)
            pc = getattr(fi, "previous_close", None)
            if lp is not None and pc is not None and float(pc) != 0:
                return tk, (float(lp), float(pc))
        except Exception as exc:
            try:
                from bot.finviz_client import fast_info_trip, is_rate_limit_error
                if is_rate_limit_error(exc):
                    fast_info_trip("snapshot")
            except Exception:
                pass
        return tk, None

    live: dict[str, tuple[float, float]] = {}
    global _LAST_LIVE, _LAST_LIVE_TS
    try:
        from bot.finviz_client import fast_info_ok
        _fi_ok = fast_info_ok()
    except Exception:
        _fi_ok = True
    # throttle(10분) + 회로차단(쿨다운 중이면 download 만 사용)
    if tickers and _fi_ok and time.time() - _LAST_LIVE_TS >= _LIVE_TTL:
        try:
            # fast_info 라이브 — 전 종목(사용자 2026-06-14 '전부 1분으로'; (A) 축소
            # 원복). 회로차단(_fi_ok)·throttle(1분)·daily 폴백이 가드.
            with ThreadPoolExecutor(max_workers=8) as pool:
                for tk, v in pool.map(_live, tickers):
                    if v:
                        live[tk] = v
            if live:
                _LAST_LIVE = dict(live)
                _LAST_LIVE_TS = time.time()
        except Exception as exc:
            log.warning("market_overview: fast_info live error: %s", exc)
    else:
        live = dict(_LAST_LIVE)        # throttle 중 — 직전 라이브가 재사용(download 보완)

    # 3) merge — live(오늘) 우선, 없으면 daily 폴백. live 가 글리치(KLAC
    # 클래스: fast_info 분할 미조정 → ±75% 초과 phantom 등락)면 daily 봉
    # 폴백, 그것도 없으면 직전 종가 교체 (교체 우선 정책 2026-06-04).
    try:
        from bot.price_sanity import quote_glitch_gap as _qgg
    except Exception:
        _qgg = None
    for tk in tickers:
        if tk in live:
            cur, prev = live[tk]
            if _qgg and _qgg(cur, prev):
                cur, prev = daily.get(tk, (prev, prev))
            elif _qgg and tk in daily and _qgg(cur, daily[tk][0]):
                # 2차 (KLAC 클래스): live 의 last·prev 가 둘 다 같은 미조정
                # 기준이면 1차가 장님 — 조정 batch 일봉 종가와 교차해
                # ±75% 초과면 batch 쌍으로 교체 (추가 호출 0).
                cur, prev = daily[tk]
        elif tk in daily:
            cur, prev = daily[tk]
        else:
            continue
        chg = cur - prev
        pct = (chg / prev * 100) if prev != 0 else 0.0
        result[tk] = {"close": cur, "prev_close": prev,
                      "change": chg, "pct": pct}
    # 네이버 병합 (사용자 2026-06-14 '다 네이버로'). fast_info 무관.
    #   nv:  = marketindex(energy/metals/agri/transport) — 원자재·귀금속·운임지수
    #   nvi: = worldstock/index(reutersCode) — 세계지수(니케이/VIX/필반/이탈리아 등)
    #   nvd: = polling/domestic/index(itemCode) — 국내지수(코스피/코스닥)
    #   nvx: = marketindex/exchangeWorld(reutersCode) — 세계 환율 cross-rate
    #   nvk: = marketindex/exchange(reutersCode) — KR-base 환율(원/달러·원/엔)
    # yfinance 무티커(두바이유/니켈/CCFI/BDI) 포함. 코드별 graceful —
    # 네이버 미반환 코드는 result 미주입(블랭크, 크래시 없음).
    _nv_codes, _nvi_codes, _nvd_codes = [], [], []
    _nvx_codes, _nvk_codes, _nvf_codes, _nvc_codes, _nve_codes = [], [], [], [], []
    _nvxp_codes: list = []
    for _grp, _items in ALL_CARDS:
        if not _items:
            continue
        for _nm, _tk in _items:
            if _tk.startswith("nv:"):
                _nv_codes.append(_tk)
            elif _tk.startswith("nvi:"):
                _nvi_codes.append(_tk)
            elif _tk.startswith("nvd:"):
                _nvd_codes.append(_tk)
            elif _tk.startswith("nvxp:"):       # 해당통화/달러 — 역수 허용
                _nvxp_codes.append(_tk)
            elif _tk.startswith("nvx:"):
                _nvx_codes.append(_tk)
            elif _tk.startswith("nvk:"):
                _nvk_codes.append(_tk)
            elif _tk.startswith("nvf:"):
                _nvf_codes.append(_tk)
            elif _tk.startswith("nvc:"):
                _nvc_codes.append(_tk)
            elif _tk.startswith("nve:"):
                _nve_codes.append(_tk)
    if _nv_codes:
        try:
            from bot.naver_marketindex import fetch_commodities
            _nvc = fetch_commodities()
            for _tk in _nv_codes:
                _rec = _nvc.get(_tk[3:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"], **({"src": _rec["src"]} if _rec.get("src") else {})}
        except Exception as exc:
            log.warning("market_overview: naver 원자재/운임 병합 실패: %s", exc)
    if _nvi_codes:
        try:
            from bot.naver_marketindex import fetch_world_indices
            _nvi = fetch_world_indices(tuple(_t[4:] for _t in _nvi_codes))
            for _tk in _nvi_codes:
                _rec = _nvi.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"]}
        except Exception as exc:
            log.warning("market_overview: naver 세계지수 병합 실패: %s", exc)
    if _nvd_codes:
        try:
            from bot.naver_marketindex import fetch_domestic_indices
            _nvd = fetch_domestic_indices(tuple(_t[4:] for _t in _nvd_codes))
            for _tk in _nvd_codes:
                _rec = _nvd.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"]}
        except Exception as exc:
            log.warning("market_overview: naver 국내지수 병합 실패: %s", exc)
    if _nvx_codes or _nvxp_codes:              # fetch_world_fx 는 전체 반환(인자 무시)
        try:
            from bot.naver_marketindex import fetch_world_fx
            # ⚠️ **한 번만** 받는다 — 두 번 물으면 그 사이 갱신된 값의 나이를 옛
            # 값에 붙이고, 같은 카드의 두 줄이 다른 스냅샷이 된다(#51·#160).
            _nvx = fetch_world_fx()
            for _tk in _nvx_codes:
                _rec = _nvx.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"]}
            for _tk in _nvxp_codes:
                _rec = fx_per_dollar(_nvx, _tk[5:])
                if _rec:
                    _c, _p = _rec["close"], _rec["prev"]
                    result[_tk] = {"close": _c, "prev_close": _p,
                                   "change": (_c - _p) if _p else None,
                                   "pct": _rec["pct"], "fx_basis": _rec["basis"]}
        except Exception as exc:
            log.warning("market_overview: naver 세계환율 병합 실패: %s", exc)
    if _nvk_codes:                             # fetch_kr_fx 는 전체 반환(인자 무시)
        try:
            from bot.naver_marketindex import fetch_kr_fx
            _nvk = fetch_kr_fx()
            for _tk in _nvk_codes:
                _rec = _nvk.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"]}
        except Exception as exc:
            log.warning("market_overview: naver KR환율 병합 실패: %s", exc)
    if _nvf_codes:                             # 미국 지수선물 (worldstock/futures)
        try:
            from bot.naver_marketindex import fetch_world_futures
            _nvf = fetch_world_futures(tuple(_t[4:] for _t in _nvf_codes))
            for _tk in _nvf_codes:
                _rec = _nvf.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"], **({"src": _rec["src"]} if _rec.get("src") else {})}
        except Exception as exc:
            log.warning("market_overview: naver 선물 병합 실패: %s", exc)
        # 네이버 선물이 빈 코드는 야후 일봉으로 받친다(2026-12-21 4종 전부 '—').
        # 야후 지수선물은 차트(일봉) 경로라 crumb·quote 한도와 무관하다. 값은 마지막
        # 일봉 종가라 실시간이 아니므로 그 사실을 레코드에 싣는다(#43).
        _nvf_miss = [t for t in _nvf_codes if t not in result and t[4:] in NVF_YF]
        if _nvf_miss:
            try:
                from bot.finviz_client import yf_paused
                if not yf_paused():
                    _yq = _yf_etf_quotes([NVF_YF[t[4:]] for t in _nvf_miss])
                    for _tk in _nvf_miss:
                        _rec = _yq.get(f"nve:{NVF_YF[_tk[4:]]}")
                        if _rec:
                            result[_tk] = dict(_rec, src="야후 일봉(네이버 선물 못 받음)")
            except Exception as exc:
                log.warning("market_overview: 선물 yfinance 폴백 실패: %s", exc)
    if _nvc_codes:                             # 코인 (업비트, fetch_naver_coins 전체 반환)
        try:
            from bot.naver_marketindex import fetch_naver_coins
            _nvc = fetch_naver_coins()
            for _tk in _nvc_codes:
                _rec = _nvc.get(_tk[4:])
                if _rec and _rec.get("close") is not None:
                    result[_tk] = {"close": _rec["close"], "prev_close": _rec["prev"],
                                   "change": _rec["change"], "pct": _rec["pct"]}
        except Exception as exc:
            log.warning("market_overview: naver 코인 병합 실패: %s", exc)
    if _nve_codes:                             # 미국 ETF — 네이버 etf 1차 + yfinance 폴백
        result.update(_fetch_etf_quotes(list(_nve_codes)))
    if result:                       # YF_PAUSE 시 폴백용 직전 배치 디스크 캐시
        try:
            _CACHE_DIR.mkdir(parents=True, exist_ok=True)
            _bc.write_text(json.dumps(result, ensure_ascii=False))
        except Exception:
            pass
    return result


def _yf_etf_quotes(syms: list) -> dict:
    """yfinance 로 ETF close/prev (네이버 etf 미커버 폴백) → {nve:SYM: rec}. 5일 일봉
    마지막 2종가로 close·prev·change·pct. 종목별 실패 격리(graceful).

    2026-08-03 fix(XLRE '—' 실측 — VM `fetch_world_etf` 확인 결과 네이버 미커버 +
    yf_paused=False 인데도 빈칸): yf.download 는 **list** 인자 + group_by="ticker"
    면 원소가 1개여도 MultiIndex 컬럼을 돌려준다(sandbox 에서도 실측 확인 —
    네트워크 실패로 빈 프레임이 와도 columns 는 MultiIndex(['Ticker','Price'])).
    옛 코드는 '요청 심볼 수 1개'(len(syms)>1) 로 flat/MultiIndex 를 판단해 미커버
    ETF 가 폴백에서 **정확히 1개만 missing**일 때(XLRE 처럼 흔한 케이스) sub=df
    가 여전히 MultiIndex 라 sub["Close"] 가 KeyError → 조용히 스킵돼 빈칸이
    됐다. 실제 컬럼 형태(df.columns 가 MultiIndex 인지)로 판단하도록 수정."""
    out: dict = {}
    if not syms:
        return out
    import pandas as pd
    import yfinance as yf
    df = yf.download(list(syms), period="5d", interval="1d", group_by="ticker",
                     threads=True, progress=False, auto_adjust=False)
    is_multi = isinstance(df.columns, pd.MultiIndex)
    for sym in syms:
        try:
            if is_multi:
                if sym not in df.columns.get_level_values(0):
                    continue
                sub = df[sym]
            else:
                sub = df
            closes = sub["Close"].dropna()
            if len(closes) >= 2:
                c0, c1 = float(closes.iloc[-1]), float(closes.iloc[-2])
                if c1:
                    out[f"nve:{sym}"] = {
                        "close": round(c0, 2), "prev_close": round(c1, 2),
                        "change": round(c0 - c1, 2),
                        "pct": round((c0 / c1 - 1) * 100, 2)}
        except Exception:
            continue
    return out


def _fetch_etf_quotes(nve_codes: list) -> dict:
    """nve: 미국 ETF 시세 — 네이버 worldstock/etf 1차, **네이버 미커버는 yfinance
    폴백**(사용자 2026-06-17: AIQ·TSLL 등 일부 테마/레버리지 ETF 가 네이버 etf API
    미수록 — VM probe 로 XLC/XLI/XLE/XLU/IYR 커버·AIQ/TSLL None 확인). '다 네이버로'
    정책의 문서화된 예외(네이버가 못 주는 것만 yf). {nve_code: {close,prev_close,
    change,pct}}. YF_PAUSE 시 yf 폴백 skip(네이버분만). graceful."""
    out: dict = {}
    if not nve_codes:
        return out
    try:
        from bot.naver_marketindex import fetch_world_etf
        nv = fetch_world_etf(tuple(t[4:] for t in nve_codes))
        for t in nve_codes:
            rec = nv.get(t[4:])
            if rec and rec.get("close") is not None:
                out[t] = {"close": rec["close"], "prev_close": rec["prev"],
                          "change": rec["change"], "pct": rec["pct"]}
    except Exception as exc:
        log.warning("market_overview: naver ETF 병합 실패: %s", exc)
    missing = [t for t in nve_codes if t not in out]
    if missing:                                # 네이버 미커버 → yfinance 폴백
        try:
            from bot.finviz_client import yf_paused
            if not yf_paused():
                out.update(_yf_etf_quotes([t[4:] for t in missing]))
        except Exception as exc:
            log.warning("market_overview: ETF yfinance 폴백 실패: %s", exc)
    return out


# ── FRED fetch ──────────────────────────────────────────────────────

# **일별** 시리즈 — 국채금리·크레딧 스프레드. 월간/분기 지표와 달리 하루에
# 한 번 새 관측이 붙으므로 캐시를 길게 잡으면 **최신 관측을 통째로 놓친다**.
# 실측(2026-08-18 22:51 KST): FRED 에 8-14 가 있는데 화면은 8-13 이었다 —
# 24시간 캐시가 전날 받은 사본을 들고 있었기 때문이다. 사용자가 "금리가
# 매우 중요, 가장 최신을 빠르게" 라고 한 지점이다.
# ⚠️ 손으로 열거하지 않는다. 옛 판은 다섯을 이름으로 적었는데 `T10Y2Y`
# (장단기금리차)가 빠져 있어, **일별 시리즈가 24시간 캐시**에 앉아 있었다 —
# 그리고 그 사실은 아무 감사도 못 잡았다(값이 다 '있었다', #96). 공표 주기는
# `macro_cadence.CADENCE` 가 이미 단일 출처로 들고 있으므로 거기서 파생시킨다
# — 새 일별 시리즈를 더해도 저절로 따라온다(#24 열거형 가드는 새 항목을 못
# 잡는다 · #38 두 곳에 적으면 갈라진다). 이 함수를 타지 않는 시리즈(SOFR·
# EFFR 등 유동성 보드 전용)가 집합에 섞여도 비용은 0 이다 — 요청된 시리즈만
# 캐시 TTL 을 본다.
def _daily_cadence_sids() -> set[str]:
    """`CADENCE` 에서 freq=="D" 인 FRED series_id — 판정은 그 표가 한다."""
    try:
        from bot.macro_cadence import CADENCE
    except Exception as exc:                                   # noqa: BLE001
        log.warning("market_overview: cadence 표를 못 읽어 일별 판정 폴백: %s", exc)
        return {"DGS2", "DGS10", "DGS30", "T10Y2Y",
                "BAMLH0A0HYM2", "BAMLC0A0CM"}
    return {sid for sid, spec in CADENCE.items() if spec[0] == "D"}


_FRED_DAILY_SIDS = _daily_cadence_sids()
# 미 재무부가 같은 값을 **하루 먼저** 내는 시리즈. 수익률 3종 + 거기서 파생되는
def _treasury_augmentable() -> frozenset[str]:
    """재무부 보강 대상 — 단일 출처는 `treasury_yield_client` 다."""
    from bot.treasury_yield_client import augmentable_sids
    return augmentable_sids()


# 장단기금리차(`treasury_yield_client.derive_spreads` — 재무부는 금리차를 직접
# 주지 않는다). 스프레드를 빼 두면 2Y·10Y 만 하루 당겨져 **같은 화면에서
# 10Y − 2Y 가 스프레드 카드와 안 맞는다**(#33, 사용자 2026-09-14).
# ⚠️ 손으로 적지 않는다 — 2026-09-16 독립 리뷰가 잡았듯 한쪽만 늘어나면
# `--why` 가 T10Y2Y 를 "미지원" 이라 답한다(#24·#38). 재무부 클라이언트가
# 무엇을 당길 수 있는지는 그쪽이 안다(#86 상태는 아는 쪽에 묻는다).
_TREASURY_SIDS = set(_treasury_augmentable())
_FRED_TTL_DAILY_H = 1.0
# 월간·분기 헤드라인도 1시간이다(실수 #415 — 옛 판 24시간). 옛 근거는 "짧게 하면 FRED
# 호출만 늘고 얻는 게 없다" 였는데 **틀렸다**: 같은 카드의 스파크(`macro_snapshot.
# _fred_monthly`)는 그때 캐시 없이 30초마다 FRED 를 불러, 공표일(근원PCE·GDP·CPI…)엔
# 그래프가 새 달을 그리는데 헤드라인·기준 라벨은 날짜 롤까지 최대 하루 옛 달을 말했다(#33
# 한 카드가 두 기간을 말한다). 이제 스파크도 **이 TTL 을 `_fred_ttl_h` 로 같이 쓴다**(2026-09-25
# 2차 리뷰 L6). ⚠️ 같은 TTL 이어도 두 사본의 나이는 **따로 돈다**(다른 프로세스가 이 파일만
# 새로 받는다 · 한쪽만 실패하면 같은 날 사본이 날짜가 바뀔 때까지 산다) — 그래서 두 절반을
# 맞추는 건 TTL 이 아니라 스파크 쪽 기간 대조(`macro_snapshot._spark_until`)다(독립 리뷰 M2 —
# 옛 주석은 "같은 재생성에서 함께 넘어간다" 고 과대진술했다). 일별 집합(`_FRED_DAILY_SIDS`)은
# 남긴다 — 이 값을 다시 늘리는 날 그 집합이 일별 시리즈를 짧게 지키는 유일한 선이다.
_FRED_TTL_OTHER_H = 1.0


def _fred_ttl_h(series_id: str) -> float:
    """FRED 디스크 캐시 TTL(시간) — 헤드라인·YoY·스파크(`macro_snapshot._fred_monthly`)가
    **이 한 곳**에서 읽는다(#38). 셋이 각자 식을 들고 있으면 한쪽만 바뀌어 한 카드가 두
    기간을 말한다(#33·#415)."""
    return _FRED_TTL_DAILY_H if series_id in _FRED_DAILY_SIDS else _FRED_TTL_OTHER_H


# ⚠️ **캐시는 코드 배포로 안 바뀐다**(실수 #18 의 캐시판). #909 로 국채금리를
# 재무부 원천으로 당겼는데, VM 감사(2026-08-18)에서 여전히 08-14 가 나왔다 —
# 39분 전 배포 전 코드가 쓴 사본이 TTL 안이라 그대로 서빙됐다. TTL 이 지나면
# 자연 해소되지만 24h 캐시였다면 하루를 묵었을 것이다. 결과에 버전을 찍고
# 읽을 때 대조해, **수집 로직이 바뀌면 캐시가 즉시 무효**가 되게 한다.
#   v1 = 재무부 보강 이전 · v2 = DGS* 재무부 보강 포함
#   v3 = T10Y2Y(장단기금리차)도 재무부 파생으로 보강 + 일별 TTL 대상 포함
#        (2026-09-14 — 안 올리면 오늘 이미 구운 24h 사본이 그대로 서빙된다)
_FRED_CACHE_VER = 3


# FRED 실패는 **짧게만** 믿는다(리뷰 M6 · #303·#161). 헤드라인 TTL 을 1시간으로 줄이자
# (#415) 원천이 막힌 동안엔 30초 재생성마다 시리즈별 10초 타임아웃을 줄지어 기다리게 됐다
# (매크로 5 + 글로벌 3 ≈ 80초 — 옛 24시간 캐시에선 0). 실패한 계열은 10분 동안 다시 묻지
# 않고 같은 날 사본(없으면 None)을 준다. 메모리 전용이라 재시작하면 다시 묻는다.
# 같은 카드의 스파크(`macro_snapshot._fred_monthly`)도 **이 기억·이 창**을 쓴다(2차 리뷰 L6
# — 그 전엔 캐시·실패 기억 없이 12초 상한으로 매번 물어, 장애 중 재생성마다 시리즈당
# 12초를 줄지어 기다렸다). 키는 **그 캐시 파일 경로**다 — 캐시와 같은 단위(디렉터리·계열·
# 날짜)로 기억해야, 캐시 디렉터리를 갈아 끼운 다른 실행(테스트 포함)이 남의 실패를 물려받지
# 않는다(#30).
_FRED_FAIL_TTL_S = 600
_fred_fail: dict[str, float] = {}
# 계열별 마지막 실패 **갈래**(`fred_client.failure_reason`) — 카드가 빠질 때 화면이 '못 받았다'
# 대신 왜 못 받았는지를 말한다(#82). 성공하면 지운다. 같은 프로세스의 렌더만 읽는다.
_fred_why: dict[str, str] = {}


def _yoy_key(series_id: str) -> str:
    """YoY 경로의 사유 키 — 같은 계열(CPIAUCSL 등)의 수준 경로 성공이 YoY 의 사유를 지우지
    않게 경로별로 가른다(실패 기억 `_fred_fail` 이 캐시 파일 단위인 것과 같은 이유)."""
    return f"{series_id}:yoy"


def _fred_note_fail(series_id: str, fail_key: str, why: str) -> None:
    _fred_fail[fail_key] = time.monotonic()
    _fred_why[series_id] = why


def _fred_recently_failed(key: str) -> bool:
    t = _fred_fail.get(key)
    return t is not None and time.monotonic() - t < _FRED_FAIL_TTL_S


def _fred_fetch_series(series_id: str, lookback_days: int) -> Optional[dict]:
    """Minimal FRED series fetch (reuses fred_client pattern)."""
    from bot.env_keys import env_key as _env_key
    from bot.fred_client import failure_reason
    api_key = _env_key("FRED_API_KEY")
    if not api_key:
        _fred_why[series_id] = failure_reason(no_key=True)
        return None
    cache_dir = _CACHE_DIR / "fred"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today_str = date.today().isoformat()
    cache_file = cache_dir / f"{series_id}_{today_str}.json"
    _ttl = _fred_ttl_h(series_id)
    # TTL 이 지난 **같은 날** 사본 — FRED 가 막히면 빈 값 대신 이걸 준다(#394 낡은 값이 빈
    # 값보다 낫다). TTL 을 1시간으로 줄이며(#415) 원천 장애 한 시간에 카드가 통째로
    # 빠지지 않게 하는 짝이다. 관측일(`time`)을 그대로 싣고 가므로 화면의 기준 라벨은 사실이다.
    _stale: Optional[dict] = None
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            _c = json.loads(cache_file.read_text())
            if _c.get("cv") == _FRED_CACHE_VER:
                if age_h < _ttl:
                    return _c
                _stale = _c
        except Exception:
            pass
    _fail_key = str(cache_file)
    if _fred_recently_failed(_fail_key):
        return _stale                    # 10분 안에 실패했다 — 다시 묻지 않는다(M6)

    start = (date.today() - timedelta(days=lookback_days)).isoformat()
    url = (
        f"https://api.stlouisfed.org/fred/series/observations"
        f"?series_id={series_id}&api_key={api_key}&file_type=json"
        f"&observation_start={start}&sort_order=desc&limit=15"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        obs = resp.json().get("observations", [])
    except Exception as exc:
        _why = failure_reason(exc)      # 지역 변수로 — 다른 스레드의 성공이 dict 에서 지울 수 있다
        _fred_note_fail(series_id, _fail_key, _why)
        # 예외 문구엔 `api_key=` 가 든 URL 이 실린다 — `bot.env_keys` 레코드 팩토리가 가린다(#416)
        log.warning("fred: fetch %s failed: %s — %s%s", series_id, exc, _why,
                    " — 같은 날 옛 사본을 준다" if _stale else "")
        return _stale

    clean = []
    for row in obs:
        v, d = row.get("value", ""), row.get("date", "")
        if not v or v == "." or not d:
            continue
        try:
            clean.append((d, float(v)))
        except ValueError:
            continue
    if not clean:
        # 빈 답도 30초마다 다시 묻지 않는다
        _fred_note_fail(series_id, _fail_key, failure_reason(empty=True))
        return _stale
    _fred_fail.pop(_fail_key, None)
    _fred_why.pop(series_id, None)

    latest_date, latest_val = clean[0]
    prev_val = clean[1][1] if len(clean) >= 2 else None
    change = (latest_val - prev_val) if prev_val is not None else None

    result = {"value": latest_val, "time": latest_date, "prev_value": prev_val,
              "change": change, "cv": _FRED_CACHE_VER}

    # ⚠️ **미 재무부 원천으로 하루 당긴다.** FRED `DGS*` 는 D일 값을 D+1 에
    # 올린다 — 화요일에 최신이 금요일이었다(2026-08-18 실측). 재무부는 같은
    # 값을 당일 15:30 ET 에 공표한다.
    # 안전장치: `fresher_than` 은 **FRED 와 겹치는 날 값이 0.10%p 이내로
    # 일치할 때만** 새 값을 준다(태그 오집이면 만기가 달라 못 맞는다).
    # 실측 확인(2026-08-18 프로브 v3): 2Y·10Y·30Y 모두 8-14 값이 정확히
    # 일치하고 8-17 이 추가로 있었다 — 그 확인 뒤에 배선했다.
    if series_id in _TREASURY_SIDS:
        try:
            from bot.treasury_yield_client import fresher_than
            nf = fresher_than(latest_date, latest_val, series_id)
            if nf:
                result = {"value": nf[1], "time": nf[0],
                          "prev_value": latest_val,
                          "change": nf[1] - latest_val, "src": "UST",
                          "cv": _FRED_CACHE_VER}
        except Exception as exc:
            log.info("treasury: %s 보강 건너뜀: %s", series_id, exc)
    try:
        cache_file.write_text(json.dumps(result))
    except Exception:
        pass
    return result


def _fetch_fred_yoy(series_id: str) -> Optional[dict]:
    """Fetch index-level FRED series and compute YoY %."""
    from bot.env_keys import env_key as _env_key
    from bot.fred_client import failure_reason
    api_key = _env_key("FRED_API_KEY")
    if not api_key:
        _fred_why[_yoy_key(series_id)] = failure_reason(no_key=True)
        return None
    cache_dir = _CACHE_DIR / "fred"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today_str = date.today().isoformat()
    cache_file = cache_dir / f"{series_id}_yoy_{today_str}.json"
    # 헤드라인(`_fred_fetch_series`)과 **같은 TTL·같은 날 사본 규약**이다(리뷰 M3 · #38) — 이
    # 경로만 24시간으로 남아, 공표일에 매크로 CPI·근원PCE 카드는 한 시간 안에 새 달로 넘어가는데
    # 같은 화면의 글로벌 '(YoY)' 행은 날짜가 바뀔 때까지 옛 달을 말했다(#33).
    _ttl = _fred_ttl_h(series_id)
    _fail_key = str(cache_file)
    _stale: Optional[dict] = None
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            _c = json.loads(cache_file.read_text())
            if _c.get("cv") == _FRED_CACHE_VER:
                if age_h < _ttl:
                    return _c
                _stale = _c
        except Exception:
            pass
    if _fred_recently_failed(_fail_key):
        return _stale

    start = (date.today() - timedelta(days=_FRED_YOY_WINDOW_DAYS)).isoformat()
    url = (
        f"https://api.stlouisfed.org/fred/series/observations"
        f"?series_id={series_id}&api_key={api_key}&file_type=json"
        f"&observation_start={start}&sort_order=desc&limit=30"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        obs = resp.json().get("observations", [])
    except Exception as exc:
        _why = failure_reason(exc)
        _fred_note_fail(_yoy_key(series_id), _fail_key, _why)
        # 옛 판은 여기서 한 줄도 안 남기고 None 을 줬다(#12) — 예외 문구의 `api_key=` 는
        # `bot.env_keys` 레코드 팩토리가 가린다(#416)
        log.warning("fred: YoY fetch %s failed: %s — %s%s", series_id, exc,
                    _why, " — 같은 날 옛 사본을 준다" if _stale else "")
        return _stale

    clean = []
    for row in obs:
        v, d = row.get("value", ""), row.get("date", "")
        if not v or v == "." or not d:
            continue
        try:
            clean.append((d, float(v)))
        except ValueError:
            continue
    if len(clean) < 2:
        _fred_note_fail(_yoy_key(series_id), _fail_key, failure_reason(empty=True))
        return _stale
    _fred_fail.pop(_fail_key, None)
    _fred_why.pop(_yoy_key(series_id), None)

    latest_date, latest_val = clean[0]
    # Find value ~12 months ago
    try:
        latest_dt = datetime.strptime(latest_date, "%Y-%m-%d")
        target_dt = latest_dt - timedelta(days=365)
        yoy_base = None
        for d, v in clean:
            dt = datetime.strptime(d, "%Y-%m-%d")
            if dt <= target_dt:
                yoy_base = v
                break
        if yoy_base and yoy_base != 0:
            yoy = (latest_val - yoy_base) / yoy_base * 100
        else:
            yoy = None
    except Exception:
        yoy = None

    prev_val = clean[1][1] if len(clean) >= 2 else None
    prev_change = None
    if prev_val is not None:
        # Find prev's YoY base
        try:
            prev_date = clean[1][0]
            prev_dt = datetime.strptime(prev_date, "%Y-%m-%d")
            prev_target = prev_dt - timedelta(days=365)
            for d, v in clean:
                dt = datetime.strptime(d, "%Y-%m-%d")
                if dt <= prev_target:
                    if v != 0:
                        prev_change = (prev_val - v) / v * 100
                    break
        except Exception:
            pass

    change = (yoy - prev_change) if yoy is not None and prev_change is not None else None
    result = {"value": round(yoy, 2) if yoy is not None else None,
              "time": latest_date, "prev_value": round(prev_change, 2) if prev_change else None,
              "change": round(change, 2) if change is not None else None,
              "cv": _FRED_CACHE_VER}
    try:
        cache_file.write_text(json.dumps(result))
    except Exception:
        pass
    return result


# 지수 레벨을 **YoY %** 로 바꿔 싣는 카드들 — 창(730일)·limit(30)이 달라
# 일반 경로와 **다른 함수**를 탄다. 목록을 두 곳에 적으면 감사가 화면과
# 다른 경로를 보게 되므로(#35·#38) 여기 하나에 두고 `fred_indicator_fetch`
# 가 갈라 준다.
_FRED_YOY_SIDS = ("CPIAUCSL", "PPIACO", "PCEPILFE", "RSAFS")
_FRED_YOY_WINDOW_DAYS = 730      # `_fetch_fred_yoy` 가 실제로 요청하는 창


def fred_indicator_window(series_id: str, lookback_days: int) -> int:
    """`fred_indicator_fetch` 가 **실제로 요청하는 창**(일).

    감사가 "원천에 그 창의 관측이 있나" 를 물으려면 화면이 쓴 창과 같아야
    한다 — 창을 감사 쪽에 따로 적으면 두 수가 갈린다(#35·#38).
    """
    return (_FRED_YOY_WINDOW_DAYS if series_id in _FRED_YOY_SIDS
            else lookback_days)


def fred_indicator_fetch(series_id: str, lookback_days: int) -> Optional[dict]:
    """글로벌 스냅샷 카드가 쓰는 **그 선택기**(#35).

    ⚠️ 왜 함수인가(2026-09-17 일일 감사 `❌ PPI 원자재 (YoY) fred:PPIACO
    관측 없음`): 이 분기가 `_fetch_all_fred` 안에 인라인으로 있어서
    `macro_staleness_audit` 은 **전 행을 `_fred_fetch_series(sid, 400)`**
    로 물었다 — YoY 카드는 화면이 730일 창으로 받는데 감사만 400일로 물은
    것이라, 두 창 사이에 관측이 없으면 **멀쩡한 카드가 매일 ❌** 가 된다.
    감사는 화면이 쓰는 그 경로를 태워야 한다(#35·#169·#176).
    """
    if series_id in _FRED_YOY_SIDS:
        return _fetch_fred_yoy(series_id)
    return _fred_fetch_series(series_id, lookback_days)


def _fetch_all_fred() -> list[dict]:
    """Fetch all FRED indicators. Returns list of dicts."""
    results = []
    for label, series_id, unit, lookback in FRED_INDICATORS:
        if series_id is None:
            continue
        data = fred_indicator_fetch(series_id, lookback)
        if data:
            data["label"] = label
            data["unit"] = unit
        row = {"label": label, "unit": unit, "series_id": series_id, "data": data}
        if not data:
            row["why"] = _fred_why.get(                    # 빈 행이 사유를 말한다(#82)
                _yoy_key(series_id) if series_id in _FRED_YOY_SIDS else series_id, "")
        results.append(row)
    return results


# ── Finnhub Earnings Calendar ───────────────────────────────────────

def fetch_earnings_calendar(days_ahead: int = 14) -> list[dict]:
    """Fetch upcoming earnings from Finnhub. Returns list of earnings events."""
    from bot.env_keys import env_key as _env_key
    api_key = _env_key("FINNHUB_API_KEY")
    if not api_key:
        return []

    cache_dir = _CACHE_DIR / "finnhub"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"earnings_{today.isoformat()}_{_CODE_SALT}_v2.json"  # v2: 월별 분할(cap fix)
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < 6:
                return json.loads(cache_file.read_text())
        except Exception:
            pass

    # 월 단위 분할 질의 — Finnhub 무료티어 ~1500건 cap 회피 (사용자 2026-06-16
    # '위젯 US만 8월 쏠림'). 넓은 단일 범위(60일)는 먼 달의 추정일 군집이 cap 을
    # 채워 가까운 실제 일정을 통째로 잘라냄 (probe 확정: 60일=1500 전부 8월 /
    # 30일=445 6·7월 실제). 이번달(오늘부터)~다음달을 월별로 끊어 질의(각 한 달
    # <cap) 후 합침 — 캘린더 페이지(_fetch_us_month, 월별)와 동일 접근이라 일치.
    events: list = []
    cursor = today
    end = today + timedelta(days=days_ahead)
    while cursor <= end:
        if cursor.month == 12:
            m_end = date(cursor.year, 12, 31)
        else:
            m_end = date(cursor.year, cursor.month + 1, 1) - timedelta(days=1)
        to_d = min(m_end, end)
        url = (f"https://finnhub.io/api/v1/calendar/earnings"
               f"?from={cursor.isoformat()}&to={to_d.isoformat()}&token={api_key}")
        try:
            resp = requests.get(url, timeout=15)
            resp.raise_for_status()
            events += resp.json().get("earningsCalendar", [])
        except Exception as exc:
            log.warning("finnhub: earnings %s~%s fetch error: %s", cursor, to_d, exc)
        cursor = m_end + timedelta(days=1)

    result = []
    _seen: set = set()
    for e in events:
        symbol = e.get("symbol", "")
        if not symbol:
            continue
        _k = (symbol, e.get("date", ""))    # 월 경계 중복 방어
        if _k in _seen:
            continue
        _seen.add(_k)
        result.append({
            "symbol": symbol,
            "date": e.get("date", ""),
            "hour": e.get("hour", ""),
            "eps_estimate": e.get("epsEstimate"),
            "revenue_estimate": e.get("revenueEstimate"),
            "quarter": e.get("quarter"),
            "year": e.get("year"),
            "name": "",
        })

    # Batch-resolve company names from yfinance (best-effort). ⛔ 회로차단/정지 중이면
    # skip — .info(검색과 동일 quote API) 30콜이 야후 차단 가중(사용자 2026-06-14).
    try:
        from bot.finviz_client import fast_info_ok, yf_paused
        if fast_info_ok() and not yf_paused():
            import yfinance as yf
            syms = list({r["symbol"] for r in result})[:30]
            tickers = yf.Tickers(" ".join(syms))
            name_map: dict[str, str] = {}
            for s in syms:
                try:
                    info = tickers.tickers[s].info or {}
                    name_map[s] = info.get("shortName") or info.get("longName") or ""
                except Exception:
                    pass
            for r in result:
                r["name"] = name_map.get(r["symbol"], "")
    except Exception:
        pass

    try:
        cache_file.write_text(json.dumps(result, ensure_ascii=False))
    except Exception:
        pass
    return result


# 한국 주요 종목(KOSPI/KOSDAQ 대형주) — yfinance .calendar 로 예정 실적일.
# Finnhub 무료 티어가 KR 미커버 → 종목별 .calendar(무료)로 직접 산출.
_KR_EARNINGS_UNIVERSE = [
    ("005930.KS", "삼성전자"), ("000660.KS", "SK하이닉스"),
    ("373220.KS", "LG에너지솔루션"), ("207940.KS", "삼성바이오로직스"),
    ("005380.KS", "현대차"), ("000270.KS", "기아"),
    ("005490.KS", "POSCO홀딩스"), ("035420.KS", "NAVER"),
    ("035720.KS", "카카오"), ("051910.KS", "LG화학"),
    ("006400.KS", "삼성SDI"), ("068270.KS", "셀트리온"),
    ("105560.KS", "KB금융"), ("055550.KS", "신한지주"),
    ("012330.KS", "현대모비스"), ("028260.KS", "삼성물산"),
    ("066570.KS", "LG전자"), ("015760.KS", "한국전력"),
    ("034730.KS", "SK"), ("096770.KS", "SK이노베이션"),
    ("017670.KS", "SK텔레콤"), ("030200.KS", "KT"),
    ("086790.KS", "하나금융지주"), ("010130.KS", "고려아연"),
    ("009150.KS", "삼성전기"), ("011070.KS", "LG이노텍"),
    ("003670.KS", "포스코퓨처엠"), ("247540.KQ", "에코프로비엠"),
    ("086520.KQ", "에코프로"), ("196170.KQ", "알테오젠"),
    ("058470.KQ", "리노공업"), ("042700.KQ", "한미반도체"),
    ("091990.KQ", "셀트리온헬스케어"),
]


def _kr_earnings_universe() -> list[tuple[str, str]]:
    """KR 실적 캘린더 universe — pykrx 시총 상위(KOSPI 300 + KOSDAQ 150)
    동적 산출, 실패 시 하드코딩 33 폴백 (사용자 2026-06-12 '한국 21개가
    최선인가' — 옛 고정 33종목이 병목이었음). 7일 디스크 캐시(KRX 4콜).

    이름은 get_market_price_change(1콜/시장, 종목명 컬럼 포함) — per-ticker
    이름 조회 450콜 회피. KRX creds 부재/pykrx 미설치면 graceful 폴백.
    ⚠️ 커버리지 한계(정직): yfinance .calendar 는 KR 중소형주 대부분 빈값 —
    universe 를 늘려도 '확정 실적일'이 있는 종목만 표에 추가된다."""
    cache_file = _CACHE_DIR / "finnhub" / f"kr_earnings_universe_{_CODE_SALT}.json"
    try:
        if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < 7 * 86400:
            cached = json.loads(cache_file.read_text())
            if isinstance(cached, list) and len(cached) > 50:
                return [tuple(x) for x in cached]
    except Exception:
        pass
    out: list[tuple[str, str]] = []
    try:
        from bot.pykrx_client import krx_login_ready, _quiet_pykrx_logging
        if krx_login_ready():
            _quiet_pykrx_logging()
            from pykrx import stock as _pk
            from datetime import datetime as _dt2, timedelta as _td2
            d = _dt2.now()
            ds = d.strftime("%Y%m%d")
            ds_prev = (d - _td2(days=7)).strftime("%Y%m%d")
            for mkt, suffix, cap in (("KOSPI", ".KS", 300),
                                     ("KOSDAQ", ".KQ", 150)):
                mc = _pk.get_market_cap(ds, market=mkt)
                names_df = _pk.get_market_price_change(ds_prev, ds, market=mkt)
                names = (names_df["종목명"].to_dict()
                         if names_df is not None and "종목명" in names_df else {})
                top = mc.sort_values("시가총액", ascending=False).head(cap)
                for code in top.index:
                    nm = str(names.get(code) or code)
                    out.append((f"{code}{suffix}", nm))
    except Exception as exc:
        log.warning("kr earnings universe via pykrx failed: %s", exc)
        out = []
    if len(out) > 50:
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(out, ensure_ascii=False))
        except Exception:
            pass
        return out
    return list(_KR_EARNINGS_UNIVERSE)


def _earning_row_from_cal(cal, tk: str, name: str, today: date,
                          cutoff: date, tally: Optional[dict] = None) -> Optional[dict]:
    """yfinance .calendar dict → 예정 실적 행 또는 None. 순수(테스트 가능).

    KR + JP/TW/CN/HK 가 공유하는 파싱·윈도 필터. 추정치(EPS/매출)는
    yfinance 가 비미국 종목에 종종 None → 그대로 둠('—' 표시는 렌더층).

    ⚠️ `Earnings Date` 는 **추정 범위(시작·끝)** 로 오기도 한다. 옛 판은 첫 원소만
    보고 그게 지났으면 버려, 범위가 오늘을 걸치는 종목이 통째로 빠졌다(사용자
    2026-11-11 "한국은 안나오네"). 창 [오늘, cutoff] 안의 **첫 날짜**를 쓴다.

    `tally` 를 주면 갈래(무일정·지난 날짜만·창 밖·형식 오류·채택)를 센다 —
    0건일 때 화면이 '왜' 를 말하는 재료다(#43·#82)."""
    def _t(k: str) -> None:
        if tally is not None:
            tally[k] = tally.get(k, 0) + 1
    if not isinstance(cal, dict):
        _t("no_cal")
        return None
    eds = cal.get("Earnings Date") or []
    if not isinstance(eds, (list, tuple)):
        eds = [eds]
    if not eds:
        _t("no_cal")
        return None
    days = []
    for d0 in eds:
        ds = d0.strftime("%Y-%m-%d") if hasattr(d0, "strftime") else str(d0)[:10]
        try:
            days.append(datetime.strptime(ds, "%Y-%m-%d").date())
        except (ValueError, TypeError):
            continue
    if not days:
        _t("bad")
        return None
    inwin = sorted(d for d in days if today <= d <= cutoff)
    if not inwin:
        _t("past" if max(days) < today else "beyond")
        return None
    _t("ok")
    return {
        "symbol": tk, "name": name, "date": inwin[0].strftime("%Y-%m-%d"), "hour": "",
        "eps_estimate": cal.get("Earnings Average"),
        "revenue_estimate": cal.get("Revenue Average"),
        "quarter": None, "year": None,
    }


# 시장별 실적 스캔 갈래 — 0건이 '원천에 일정이 없다' 인지 '못 받았다' 인지 화면이
# 가르게 한다. 파일 하나(시장 키)에 마지막 스캔만 남긴다(가격 캐시와 별개).
_EARN_TALLY_LABELS = (("ok", "채택"), ("past", "지난 날짜만"), ("beyond", "창 밖"),
                      ("no_cal", "일정 없음"), ("bad", "형식 오류"), ("error", "조회 실패"),
                      ("skipped", "야후 차단으로 조회 중단"),
                      ("kind", "KIND IR 일정으로 대체"))


def _earn_note_path(key: str) -> Path:
    return _CACHE_DIR / "finnhub" / f"earnings_note_{key}.json"


def _write_earn_note(key: str, scanned: int, tally: dict, window_days: int,
                     *, empty: bool = False) -> None:
    try:
        _earn_note_path(key).write_text(json.dumps(
            {"scanned": scanned, "tally": tally, "window_days": window_days,
             "at": time.time(), "empty": bool(empty)}, ensure_ascii=False))
    except Exception:                                          # noqa: BLE001
        pass


def earnings_scan_note(key: str) -> str:
    """마지막 스캔이 왜 0건이었나 — 사람 문장(없으면 ""). 키 = kr/JP/TW/CN_A/HK."""
    try:
        n = json.loads(_earn_note_path(key).read_text())
    except Exception:                                          # noqa: BLE001
        return ""
    sc = int(n.get("scanned") or 0)
    t = n.get("tally") or {}
    if sc <= 0:
        return "조회할 종목 목록을 만들지 못했습니다"
    parts = [f"{lbl} {t[k]}" for k, lbl in _EARN_TALLY_LABELS if t.get(k)]
    at = datetime.fromtimestamp(float(n.get("at") or 0),
                                timezone(timedelta(hours=9))).strftime("%m-%d %H:%M")
    return (f"yfinance 에서 {sc}종목을 조회했지만 앞으로 {n.get('window_days', 90)}일 안의 "
            f"실적 예정일이 없습니다({' · '.join(parts) or '응답 없음'} · {at} KST 조회)")


# 결과가 빈 해외 실적 스캔을 다시 묻기까지의 간격(2026-12-21 yf_meter: `_one@1463` 이 밤낮
# 없이 시간당 ~5,500건 — 빈 결과는 캐시에 안 남아 화면 갱신마다 4개 시장 전 종목을 다시
# 물었다, #303·#161). 조회 실패가 절반 이상이면 야후 장애로 보고 30분, 답은 왔는데
# 예정일이 없으면 6시간(채운 결과의 캐시 수명과 같다).
_EARN_EMPTY_RETRY_ERR_SEC = 30 * 60
_EARN_EMPTY_RETRY_OK_SEC = 6 * 3600


def _earn_empty_cooldown(key: str, now: float | None = None) -> float:
    """직전 스캔이 빈 결과였고 아직 다시 물을 때가 아니면 남은 초, 아니면 0."""
    try:
        n = json.loads(_earn_note_path(key).read_text())
    except Exception:                                          # noqa: BLE001
        return 0.0
    if not n.get("empty"):
        return 0.0
    t = n.get("tally") or {}
    sc = max(int(n.get("scanned") or 0), 1)
    wait = (_EARN_EMPTY_RETRY_ERR_SEC if int(t.get("error") or 0) * 2 >= sc
            else _EARN_EMPTY_RETRY_OK_SEC)
    left = float(n.get("at") or 0) + wait - (time.time() if now is None else now)
    return max(left, 0.0)


_KR_EARN_PROBE = 48      # 야후 차단 판정 묶음 크기(12 워커 × 4)


def _earn_scan_blocked(tally: dict, done: int) -> bool:
    """지금까지 조회한 `done` 종목 중 90% 이상이 '조회 실패' 면 참(야후 차단)."""
    return done >= _KR_EARN_PROBE and tally.get("error", 0) >= 0.9 * done


def _kr_earnings_kind_fallback(today: date, cutoff: date, have: set) -> list[dict]:
    """KIND IR 일정(실적 캘린더 한국 화면과 같은 원천) → 위젯 행. 창 안·미래만.

    ⚠️ IR 일정은 기업설명회 개최일이라 실적 발표일과 다를 수 있다 — 행에
    `src="kind"` 를 싣고 화면이 그렇게 말한다(#34). 실패하면 [](graceful).
    """
    try:
        from bot.earnings_calendar import kr_month
    except Exception:                                          # noqa: BLE001
        return []
    out: list[dict] = []
    seen: set = set()
    y, m = today.year, today.month
    while (y, m) <= (cutoff.year, cutoff.month):
        try:
            evs = kr_month(y, m, stale_ok=True)
        except Exception as exc:                               # noqa: BLE001
            log.warning("kr earnings: KIND 폴백 %04d-%02d 실패: %s", y, m, exc)
            evs = []
        for e in evs:
            ds = str(e.get("date") or "")[:10]
            sym = str(e.get("symbol") or "")
            if not (sym[:6].isalnum() and sym.endswith(".KS")):
                continue
            try:
                d = datetime.strptime(ds, "%Y-%m-%d").date()
            except ValueError:
                continue
            if not (today <= d <= cutoff) or sym[:6] in have or (sym, ds) in seen:
                continue
            seen.add((sym, ds))
            out.append({"symbol": sym, "name": e.get("name", ""), "date": ds,
                        "hour": "", "eps_estimate": None, "revenue_estimate": None,
                        "quarter": None, "year": None, "src": "kind"})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def earnings_src_note(key: str) -> str:
    """행은 있지만 1순위(yfinance)가 아닌 원천이 섞였을 때의 사람 문장(없으면 "")."""
    try:
        n = json.loads(_earn_note_path(key).read_text())
    except Exception:                                          # noqa: BLE001
        return ""
    t = n.get("tally") or {}
    if not t.get("kind"):
        return ""
    return (f"yfinance 조회 실패 {t.get('error', 0)}종목"
            + (f"·중단 {t['skipped']}종목" if t.get("skipped") else "")
            + f" — KIND IR 일정 {t['kind']}건으로 대체했습니다(IR 개최일이라 "
              f"실적 발표일과 다를 수 있습니다)")


def fetch_earnings_calendar_kr(days_ahead: int = 90) -> list[dict]:
    """KR 종목 예정 실적일 (yfinance .calendar, 무료). 12h 캐시.

    KR 실적일은 미국보다 드물게 분포 → 윈도 90일로 넓게. universe 는
    pykrx 시총 상위 450(_kr_earnings_universe, 폴백 33). 추정치(EPS/매출)는
    yfinance 가 KR 에 대해 종종 None → 그대로 '—' 표시(정직)."""
    cache_dir = _CACHE_DIR / "finnhub"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"earnings_kr_{today.isoformat()}_{_CODE_SALT}.json"
    if cache_file.exists():
        try:
            # 12h→6h (사용자 2026-06-12 '느려') — US 와 동일, 일 4회 갱신.
            # 450 yf .calendar threadpool ~1분, 무료.
            if (time.time() - cache_file.stat().st_mtime) / 3600 < 6:
                return json.loads(cache_file.read_text())
        except Exception:
            pass

    cutoff = today + timedelta(days=days_ahead)

    tally: dict = {}
    _tl = threading.Lock()

    def _one(item):
        tk, name = item
        loc: dict = {}
        try:
            r = _earning_row_from_cal(yf.Ticker(tk).calendar, tk, name,
                                      today, cutoff, tally=loc)
        except Exception:
            loc = {"error": 1}
            r = None
        with _tl:
            for k, v in loc.items():
                tally[k] = tally.get(k, 0) + v
        return r

    results: list[dict] = []
    try:
        from bot.finviz_client import yf_paused
        _paused = yf_paused()
    except Exception:
        _paused = False
    if _paused:                         # YF_PAUSE → .calendar 스캔 skip, 직전 캐시
        try:
            for p in sorted(cache_dir.glob("earnings_kr_*.json"),
                            key=lambda q: q.stat().st_mtime, reverse=True):
                if p == cache_file:
                    continue
                prior = json.loads(p.read_text())
                if prior:
                    return prior
        except Exception:
            pass
        return []
    universe = _kr_earnings_universe()
    # 첫 묶음이 거의 다 '조회 실패' 면 야후가 막힌 것이다 — 나머지 400여 종목을
    # 더 두드려 봐야 같은 답이고, 그 호출이 야후 한도를 더 태워 다른 화면(종목
    # 상세 .info)까지 막는다(2026-12-21 '조회 실패 349'). 묶음마다 재고 멈춘다.
    done = 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        for i in range(0, len(universe), _KR_EARN_PROBE):
            chunk = universe[i:i + _KR_EARN_PROBE]
            for r in pool.map(_one, chunk):
                if r:
                    results.append(r)
            done += len(chunk)
            if _earn_scan_blocked(tally, done):
                tally["skipped"] = len(universe) - done
                break
    # 야후가 대부분 실패했으면 KIND IR 일정(실적 캘린더 페이지와 같은 원천)으로 받친다.
    if tally.get("error", 0) * 2 >= max(done, 1):
        _have = {str(r.get("symbol", ""))[:6] for r in results}
        _kind = _kr_earnings_kind_fallback(today, cutoff, _have)
        if _kind:
            results.extend(_kind)
            tally["kind"] = len(_kind)
    results.sort(key=lambda x: x.get("date", ""))
    _write_earn_note("kr", len(universe), tally, days_ahead)
    if not results:
        log.warning("kr earnings: %d종목 조회 · 0건 — %s", len(universe), tally)
    try:
        cache_file.write_text(json.dumps(results, ensure_ascii=False))
    except Exception:
        pass
    return results


# JP/TW/CN/HK 실적 캘린더 — KR 패턴 일반화 (사용자 2026-06-13 '실적빌드 다국가').
# 유니버스 = bot.market 의 산업 peer 맵(검증된 주요종목 ~50-100/시장,
# 신고저 스캔과 동일 소스). yfinance .calendar(무료·무키)로 확정 실적일만.
_INTL_EARN_PEERS = {
    "JP": "_JP_INDUSTRY_PEERS",
    "TW": "_TW_INDUSTRY_PEERS",
    "CN_A": "_CN_A_INDUSTRY_PEERS",
    "HK": "_HK_INDUSTRY_PEERS",
    "EU": "",                    # 목록은 bot.eu_universe
}


def _intl_earnings_universe(market: str) -> list[tuple[str, str]]:
    """peer 맵의 unique 티커(주요종목). 이름은 ticker 기본(맵에 명칭 없음)."""
    if market == "EU":
        from bot.eu_universe import BIG
        return [(t, n) for t, (n, _i) in BIG.items()]
    attr = _INTL_EARN_PEERS.get(market)
    if not attr:
        return []
    try:
        from bot import market as _mkt
        peers = getattr(_mkt, attr, {}) or {}
    except Exception as exc:
        log.warning("intl earnings universe error (%s): %s", market, exc)
        return []
    seen: set = set()
    out: list[tuple[str, str]] = []
    for vals in peers.values():
        for x in (vals if isinstance(vals, (list, tuple)) else [vals]):
            t = str(x[0] if isinstance(x, (list, tuple)) else x).strip()
            if t and t not in seen:
                seen.add(t)
                out.append((t, t))
    return out


def _intl_earn_prior(cache_dir, market: str, cache_file) -> list[dict]:
    """가장 최근에 **채워진** 해외 실적 캐시(오늘 파일 제외) — 없으면 []."""
    try:
        for p in sorted(cache_dir.glob(f"earnings_{market}_*.json"),
                        key=lambda q: q.stat().st_mtime, reverse=True):
            if p == cache_file:
                continue
            prior = json.loads(p.read_text())
            if prior:
                return prior
    except Exception:                                          # noqa: BLE001
        pass
    return []


def fetch_earnings_calendar_intl(market: str, days_ahead: int = 90,
                                 cache_only: bool = False) -> list[dict]:
    """JP/TW/CN/HK 예정 실적일 (yfinance .calendar, 무료·무키). 6h 캐시.

    KR(fetch_earnings_calendar_kr) 패턴 일반화 — 산업 peer 맵 주요종목
    universe(시장당 ~50-100). 추정치(EPS/매출)는 yfinance 가 비미국에
    종종 None → '—'(정직). 미지원 시장/유니버스 부재면 빈 리스트.
    ⚠️ 커버리지 한계: yfinance .calendar 는 비미국 종목 상당수 빈값 —
    '확정 실적일' 있는 종목만 표에 추가된다(universe 크기와 무관).

    cache_only=True (실적 캘린더 페이지 on-request 경로) — **동기 스캔 금지**:
    캐시 있으면(나이 무관) 반환, 없으면 [] (페이지 hang 방지). 캐시는
    market.html 백그라운드 갱신 + 아침 pre-warm 이 데움."""
    if market not in _INTL_EARN_PEERS:
        return []
    cache_dir = _CACHE_DIR / "finnhub"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"earnings_{market}_{today.isoformat()}_{_CODE_SALT}.json"
    if cache_file.exists():
        try:
            if cache_only or (time.time() - cache_file.stat().st_mtime) / 3600 < 6:
                return json.loads(cache_file.read_text())
        except Exception:
            pass
    if cache_only:
        return []                       # on-request 경로 — 스캔 안 함
    try:
        from bot.finviz_client import yf_paused
    except Exception:
        yf_paused = lambda: False
    if yf_paused():                     # YF_PAUSE → .calendar 스캔 skip, 직전 캐시
        try:
            for p in sorted(cache_dir.glob(f"earnings_{market}_*.json"),
                            key=lambda q: q.stat().st_mtime, reverse=True):
                prior = json.loads(p.read_text())
                if prior:
                    return prior
        except Exception:
            pass
        return []
    if _earn_empty_cooldown(market) > 0:
        # 직전 스캔이 비었다 — 간격 안엔 다시 묻지 않고 마지막 채운 결과를 준다
        return _intl_earn_prior(cache_dir, market, cache_file)
    universe = _intl_earnings_universe(market)
    if not universe:
        return []

    cutoff = today + timedelta(days=days_ahead)

    tally: dict = {}
    _tl = threading.Lock()

    def _one(item):
        tk, name = item
        loc: dict = {}
        try:
            r = _earning_row_from_cal(yf.Ticker(tk).calendar, tk, name,
                                      today, cutoff, tally=loc)
        except Exception:
            loc = {"error": 1}
            r = None
        with _tl:
            for k, v in loc.items():
                tally[k] = tally.get(k, 0) + v
        return r

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for r in pool.map(_one, universe):
            if r:
                results.append(r)
    results.sort(key=lambda x: x.get("date", ""))
    _write_earn_note(market, len(universe), tally, days_ahead, empty=not results)
    # 한글 종목명 (사용자 2026-06-13 '일본부터 티커말고 번역 한국종목명') — peer
    # 맵엔 이름 없어 name==ticker. 확정 실적일 있는 결과(희소)만 yfinance
    # longName → chart_translate(Flash·영구캐시) 번역. 6h 캐시에 이름까지 저장.
    # graceful — 실패 시 ticker 유지(렌더가 '회사명 없으면 티커' 폴백).
    if results:
        # 한글명 3-레이어 (사용자 2026-06-14 'TW·HK 실적도 한국어'):
        # (1) 네이버 worldstock 이름맵(JP/CN/HK — HK 는 5↔4자리 zfill 정규화)
        # (2) TW = TWSE 中文명 → 한국어 번역(네이버 worldstock 미지원)
        # (3) 잔여 미스 = yfinance longName → 번역. 전부 영구/7d 캐시라 ₩~0.
        try:
            from bot.naver_ranking_client import world_name_map
            nmap = world_name_map(market)
            if nmap:
                norm = {}
                if market == "HK":     # 5자리↔4자리 zfill 정수 정규화
                    for k, v in nmap.items():
                        c = str(k).split(".")[0]
                        if c.isdigit():
                            norm.setdefault(str(int(c)), v)
                for r in results:
                    sym = r["symbol"]
                    nm = nmap.get(sym)
                    if not nm and market == "HK":
                        c = str(sym).split(".")[0]
                        if c.isdigit():
                            nm = norm.get(str(int(c)))
                    if nm:
                        r["name"] = nm
        except Exception as exc:
            log.warning("intl earnings 네이버 이름 (%s): %s", market, exc)
        if market == "TW":             # TWSE 中文명 → 한국어 번역(네이버 미지원)
            try:
                from bot.chart_translate import translate_titles_kr
                from bot.twse_client import fetch_stock_day_all
                tw_names = {f"{s.get('code')}.TW": s.get("name")
                            for s in fetch_stock_day_all().get("rows", [])
                            if s.get("code") and s.get("name")}
                nat = {r["symbol"]: tw_names[r["symbol"]] for r in results
                       if tw_names.get(r["symbol"])
                       and (not r.get("name") or r["name"] == r["symbol"])}
                uniq = sorted({v for v in nat.values() if v})
                kr = translate_titles_kr(uniq) if uniq else {}
                for r in results:
                    nm = nat.get(r["symbol"])
                    if nm and kr.get(nm):
                        r["name"] = kr[nm]
            except Exception as exc:
                log.warning("TW earnings 中文→한글: %s", exc)
        miss = [r for r in results
                if not r.get("name") or r["name"] == r["symbol"]]
        if miss:
            try:
                from bot.chart_translate import translate_titles_kr
                from bot.finviz_client import _fetch_display_names
                en = _fetch_display_names([r["symbol"] for r in miss])
                uniq = sorted({n for n in en.values() if n})
                kr = translate_titles_kr(uniq) if uniq else {}
                for r in miss:
                    e = en.get(r["symbol"], "")
                    if e:
                        r["name"] = kr.get(e) or e
            except Exception as exc:
                log.warning("intl earnings 한글명 폴백 (%s): %s", market, exc)
    # 결과 빈 경우(yfinance .calendar 일시 장애·배포 _CODE_SALT 리셋) — 최근
    # 비어있지 않은 캐시로 폴백(사용자 2026-06-14 '다가오는 실적 미국만 나옴' —
    # intl 휘발 방지). 빈 결과는 캐시에 안 써 prior 를 가리지 않음.
    if not results:
        return _intl_earn_prior(cache_dir, market, cache_file)
    try:
        cache_file.write_text(json.dumps(results, ensure_ascii=False))
    except Exception:
        pass
    return results


# ── Recent KR Research (Naver Finance 리서치 목록) ──────────────────
# 한경 컨센서스는 2026 초 JS 렌더링 전환으로 정적 scrape 불가 →
# Naver Finance 전체 시장 리서치 목록(naver_research_client)으로 대체.

# 리서치 수집이 **왜** 비었나 / 저장분으로 되돌아갔나 — 화면이 읽는다.
# 종류별 키라 세 수집기가 한 풀에서 동시에 돌아도 서로를 덮지 않는다(#117).
_RESEARCH_NOTE: dict = {}


def research_note(kind: str = "kr") -> dict:
    """{reason, stale, stale_min} — 수집이 비었거나 저장분으로 되돌아간 사유."""
    return dict(_RESEARCH_NOTE.get(kind) or {})


# 저장분을 믿는 상한 — 이보다 오래되면 안 쓴다. 리서치 목록은 30일 창이라 며칠은
# 쓸모가 있지만, 무제한이면 원천이 한 달 막힌 날 한 달 전 목록을 '저장분' 으로
# 내보낸다(#163 낡은 값을 '현재' 로 내보내지 말 것 — 그쪽은 6시간, 여기는 목록의
# 성격상 7일). 상한을 넘으면 빈 화면 + 사유다(그게 정직하다).
_RESEARCH_STALE_MAX_SEC = 7 * 24 * 3600


def _newest_cached_rows(cache_dir, prefix: str,
                        max_age_sec: float = _RESEARCH_STALE_MAX_SEC
                        ) -> tuple[list | None, float | None]:
    """`prefix` **날짜** 캐시 중 가장 최근 것의 행과 나이(초). 상한 밖이면 (None, None).

    옛 판은 오늘 캐시가 10분을 넘기면 재수집만 시도하고, 실패하면 **멀쩡한
    파일을 두고 빈 화면**을 냈다(사용자 2026-09-11 "최근 리서치 액션이 없습니다").

    ⚠️ 글롭은 **날짜 모양까지** 고정한다 — `kr_*.json` 은 형제 캐시
    `kr_industry_*.json`·`kr_strategy_*.json` 까지 물어, 종목 탭에 산업·전략 행이
    실렸다(빈 티커 링크·빈 투자의견이 '저장분' 라벨로 나갔다 — 독립 리뷰 2026-09-11
    실측 · #45 총계와 소계가 다른 모집단을 세면 갈라진다).
    """
    try:
        files = sorted(Path(cache_dir).glob(f"{prefix}20??-??-??.json"),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files:
            age = max(0.0, time.time() - f.stat().st_mtime)
            if age > max_age_sec:
                break                      # 정렬돼 있으므로 뒤는 더 오래됐다
            # ⚠️ 2026-09-12 부터 저장 형식이 **봉투**({rows, note, meta})다 —
            # 그대로 돌려주면 호출부의 `(prev or [])[:limit]` 이 dict 슬라이스로
            # 터진다. 옛 리스트 형식도 같이 읽는다(형식 전환 내구).
            from bot.naver_research_client import cache_rows as _crows
            rows, _ = _crows(json.loads(f.read_text()))
            if rows:
                return rows, age
    except Exception as exc:                                  # noqa: BLE001
        log.warning("research cache fallback failed (%s): %s", prefix, exc)
    return None, None


def _research_cache_note(key: str, note: str) -> None:
    """바깥 10분 캐시에 걸린 요청도 **창 절단 사실은 말해야** 한다.

    안쪽(1h)만 고쳤더니 배포·watchdog 재시작이 마지막 수집 10분 안에 나면
    세 탭이 20행을 30일치인 양 **아무 표시 없이** 그렸다(독립 리뷰 2026-09-11
    H1 실측 — `_RESEARCH_NOTE[kind]` 가 `{}` 로 남는다). 규칙이 바뀌면 **형제
    캐시 층**을 즉시 grep 할 것(#38·#147).

    ⚠️ 2026-09-12: 옛 판은 **행 수에서 파생**했다. 쪽 이어받기가 들어가면 행
    수로는 '몇 쪽에서 왜 멈췄나' 를 복원할 수 없으므로 저장할 때 문구를 같이
    굽고 여기서 **읽는다**(단일 출처는 `naver_research_client.window_note`).
    """
    _RESEARCH_NOTE[key] = {"reason": "", "stale": False, "window": note or ""}


def fetch_recent_research_kr(limit: int = 150) -> list[dict]:
    """Fetch latest KR 종목(기업) 리서치 리포트 — 한 달치(Naver Finance).

    개별 종목 분석이 Naver 리서치를 쓰는 것과 동일 소스. 사용자 2026-06-15:
    7→30일 윈도(상세 호출은 limit 으로 상한이라 윈도 확대 비용 ~0). Returns
    [{code, name, broker, rating, target, title, date}]."""
    cache_dir = _CACHE_DIR / "research"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"kr_{today.isoformat()}.json"
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < (10 / 60):  # 10분 — naver 1h 갱신을 빠르게 반영
                from bot.naver_research_client import cache_rows as _crows
                _rows, _note = _crows(json.loads(cache_file.read_text()))
                _research_cache_note("kr", _note)
                return _rows
        except Exception:
            pass

    results: list[dict] = []
    why, window = "", ""
    try:
        from bot.naver_research_client import (fetch_recent_research_market,
                                               last_market_fail_reason,
                                               last_window_note)
        results = fetch_recent_research_market(limit=limit, days_back=30)
        if not results:
            why = last_market_fail_reason()
        window = last_window_note("market")
        # 상세 수율 0 은 **행이 있어도** 말해야 하는 사실이다 — 목표가·투자의견
        # 열이 통째로 '—' 인 이유가 그거다(독립 리뷰 M6: 읽는 곳이 로그뿐이었다).
        from bot.naver_research_client import last_fail_reason as _lfr
        _d = _lfr("detail")
        window = " · ".join(x for x in (window, _d) if x)
    except Exception as exc:
        log.warning("naver research market fetch error: %s", exc)
        why = f"수집 예외 — {type(exc).__name__}: {str(exc)[:80]}"

    if results:  # truthy-only — 빈 결과(일시 실패) 캐시 안 함('또 갑자기 없음' 방지)
        try:
            from bot.naver_research_client import cache_envelope as _cenv
            cache_file.write_text(json.dumps(
                _cenv(results, window, {}), ensure_ascii=False))
        except Exception:
            pass
        _RESEARCH_NOTE["kr"] = {"reason": "", "window": window, "stale": False}
        return results[:limit]
    # 실패·0건 — 마지막 산출본이 있으면 그걸 주고 **저장분이라고 말한다**
    # (#136 폴백 조건은 '실패' 가 아니라 '요구를 충족했나' · #43 침묵이 최악).
    prev, age = _newest_cached_rows(cache_dir, "kr_")
    _RESEARCH_NOTE["kr"] = {"reason": why, "window": window, "stale": bool(prev),
                            "stale_min": int((age or 0) // 60) if prev else None}
    return (prev or [])[:limit]


def fetch_recent_research_kr_industry(limit: int = 80) -> list[dict]:
    """Fetch latest KR 산업(업종) 리서치 리포트 — 한 달치(Naver Finance).

    종목 리포트와 동일 30일 윈도(사용자 2026-06-15). Returns [{category, broker, title, date, link}]."""
    cache_dir = _CACHE_DIR / "research"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"kr_industry_{today.isoformat()}.json"
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < (10 / 60):  # 10분 — naver 1h 갱신을 빠르게 반영
                from bot.naver_research_client import cache_rows as _crows
                _rows, _note = _crows(json.loads(cache_file.read_text()))
                _research_cache_note("kr_industry", _note)
                return _rows
        except Exception:
            pass

    results: list[dict] = []
    why, window = "", ""
    try:
        from bot.naver_research_client import (fetch_recent_research_industry,
                                               last_fail_reason, last_window_note)
        results = fetch_recent_research_industry(limit=limit, days_back=30)
        why = last_fail_reason("industry")
        window = last_window_note("industry")
    except Exception as exc:
        log.warning("naver research industry fetch error: %s", exc)
        why = f"수집 중 예외 — {type(exc).__name__}: {str(exc)[:80]}"
    # 사유를 화면까지 배선한다 — 종목 탭만 고치면 산업 탭은 원천이 막힌 날에도
    # "최근 산업 리포트가 없습니다" 라고 거짓말한다(#38·#147·#43, 리뷰 M2).
    _RESEARCH_NOTE["kr_industry"] = {"reason": why, "window": window, "stale": False}

    if results:  # truthy-only — 빈 결과 캐시 안 함
        try:
            from bot.naver_research_client import cache_envelope as _cenv
            cache_file.write_text(json.dumps(
                _cenv(results, window, {}), ensure_ascii=False))
        except Exception:
            pass
    return results[:limit]


def fetch_recent_research_kr_strategy(limit: int = 80) -> list[dict]:
    """Fetch latest KR 투자전략(투자정보) 리서치 리포트 — 한 달치(Naver).

    종목·산업 리포트와 동일 30일 윈도(사용자 2026-06-15). Returns [{broker, title,
    date, link}] (분류·목표가 없음). 사용자 2026-06-12 '네이버 투자전략 → 한국 전략 탭'."""
    cache_dir = _CACHE_DIR / "research"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"kr_strategy_{today.isoformat()}.json"
    if cache_file.exists():
        try:
            age_h = (time.time() - cache_file.stat().st_mtime) / 3600
            if age_h < (10 / 60):  # 10분 — naver 1h 갱신을 빠르게 반영
                from bot.naver_research_client import cache_rows as _crows
                _rows, _note = _crows(json.loads(cache_file.read_text()))
                _research_cache_note("kr_strategy", _note)
                return _rows
        except Exception:
            pass

    results: list[dict] = []
    why, window = "", ""
    try:
        from bot.naver_research_client import (fetch_recent_research_strategy,
                                               last_fail_reason, last_window_note)
        results = fetch_recent_research_strategy(limit=limit, days_back=30)
        why = last_fail_reason("strategy")
        window = last_window_note("strategy")
    except Exception as exc:
        log.warning("naver research strategy fetch error: %s", exc)
        why = f"수집 중 예외 — {type(exc).__name__}: {str(exc)[:80]}"
    _RESEARCH_NOTE["kr_strategy"] = {"reason": why, "window": window, "stale": False}

    if results:  # truthy-only — 빈 결과 캐시 안 함
        try:
            from bot.naver_research_client import cache_envelope as _cenv
            cache_file.write_text(json.dumps(
                _cenv(results, window, {}), ensure_ascii=False))
        except Exception:
            pass
    return results[:limit]


# ── US Research (yfinance upgrades aggregated) ──────────────────────

def _rotation_slice(items: list, ordinal: int, window_days: int = 7) -> list:
    """list 를 window_days 회전 슬라이스로 — ordinal(날짜 toordinal) 기반 '오늘 몫'.
    슬라이스 크기 = ceil(N/window_days) (최소 50) → window_days 일이면 전체 1회전.
    순수 함수(단위테스트). 리서치 야후 burst 방지용 day-slice 로테이션."""
    if not items:
        return []
    size = max(50, (len(items) + window_days - 1) // window_days)
    nsl = max(1, (len(items) + size - 1) // size)
    idx = ordinal % nsl
    return items[idx * size:(idx + 1) * size] or items[:size]


def _us_consensus_str(ticker: str) -> str | None:
    """Finnhub 최신월 애널리스트 추천분포 → '매수 N·보유 N·매도 N' (사용자 2026-06-18
    A2 — US 리서치 'TP(컨센서스)' 빈칸 채움). 야후와 별도 API(차단 무관)·12h 캐시·
    graceful(키 부재/데이터 없음 → None → 렌더가 '—'). strongBuy+buy=매수, hold=보유,
    sell+strongSell=매도. period 최신월 선택(정렬 비의존)."""
    try:
        from bot.finnhub_client import fetch_recommendation_trends
        rec = fetch_recommendation_trends(ticker)
        if not rec or not isinstance(rec, list):
            return None
        m = max(rec, key=lambda x: str(x.get("period", "")))   # 최신월
        buy = int(m.get("strongBuy", 0) or 0) + int(m.get("buy", 0) or 0)
        hold = int(m.get("hold", 0) or 0)
        sell = int(m.get("sell", 0) or 0) + int(m.get("strongSell", 0) or 0)
        if buy + hold + sell <= 0:
            return None
        return f"매수 {buy}·보유 {hold}·매도 {sell}"
    except Exception:
        return None


def fetch_recent_research_us(limit: int = 25) -> list[dict]:
    """최근 US 등급변경 — S&P 500 **로테이션**(하루 ~72종목 day-slice, 7일 1회전)
    + 7일 롤링 누적 store 로 전체 커버 유지. 옛 구조(매 refresh 500종목 일괄
    fetch)는 upgrades_downgrades + .info = 회당 ~1,000 야후 quote-API 콜 burst →
    cloud IP 하드차단 → 검색·상세 탭(.info) 동반 사망(2026-06-14 회귀). 로테이션
    으로 회당 ~144콜(72×2)로 bound — 야후가 회복돼 .info 탭이 정상 채워짐."""
    cache_dir = _CACHE_DIR / "research"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    # 30일 롤링 윈도 (사용자 2026-06-15 '한 달치') — store 보관만 7→30일, 로테이션
    # fetch 증가 0(이미 4일 1회전으로 전 S&P500 커버). 미국 리서치 표시량 ↑.
    cutoff = (today - timedelta(days=30)).isoformat()
    rolling_f = cache_dir / "us_rolling.json"
    store: dict = {}
    last_fetch = 0.0
    if rolling_f.exists():
        try:
            _d = json.loads(rolling_f.read_text())
            _it = _d.get("items")
            store = _it if isinstance(_it, dict) else {}
            last_fetch = float(_d.get("last_fetch_ts") or 0)
        except Exception:
            store, last_fetch = {}, 0.0

    def _emit() -> list[dict]:
        rows = [v for v in store.values()
                if isinstance(v, dict) and v.get("date", "") >= cutoff]
        rows.sort(key=lambda x: x.get("date", ""), reverse=True)
        # 종목당 최대 3건(사용자 2026-06-11 룰 → 집계 목록에도 강제 2026-06-23):
        # fetch-time items[:3] 는 슬라이스당이라, 30일 롤링 store 가 여러 로테이션
        # 회차를 누적하면 종목당 3건 초과 노출됨(MU 4건). 최신순 유지하며 종목당 3건 cap.
        # (intl 은 롤링 store 없이 매 fetch 전체 재빌드라 구조적으로 이미 ≤3.)
        per: dict[str, int] = {}
        capped: list[dict] = []
        for r in rows:
            sym = r.get("symbol", "")
            if per.get(sym, 0) >= 3:
                continue
            per[sym] = per.get(sym, 0) + 1
            capped.append(r)
        return capped[:limit]

    # cold-start = store 가 한 번도 시드된 적 없음(빈 누적). 빈 store 는 가치 0인데
    # 회로차단 게이트가 영구 미시드 deadlock 을 만들 수 있다: 다른 탭이 야후를 계속
    # 호출해 회로가 거의 항상 trip → 빈 store 가 시드 race 를 못 이겨 last_fetch=0 인
    # 채 영원히 빈 채로 남음(2026-06-17 발견 — us_rolling.json last_fetch=0 =
    # write 경로 1회도 미실행). cold-start 는 회로차단을 1회 우회해 전수 시드 허용
    # (사용자 2026-06-17 '야후 잠깐 멈춰도 됨, 끝까지 뽑는건 일회성'). 6h 가드는
    # store 유무 무관 적용 → 시드 실패해도 매 refresh 재시도(버스트) 없이 6h 1회 bound.
    cold_start = not store
    if last_fetch > 0 and (time.time() - last_fetch) < 6 * 3600:
        return _emit()
    from bot.finviz_client import (fast_info_ok, fast_info_trip,
                                   is_rate_limit_error, yf_paused)
    # ⛔ 야후 quote-API 회로차단/정지 중이면 fetch 보류(누적 store 유지, 차단 회복
    # 보호, 사용자 2026-06-14) — 단 cold-start(시드 전무)는 위 사유로 1회 우회.
    if not cold_start and (yf_paused() or not fast_info_ok()):
        return _emit()

    # universe = S&P 500 의 **오늘 슬라이스**만 (로테이션 — 전체 커버는 위 7일 누적
    # store 가 유지). CSV 실패 시 메가캡 30 폴백. 회당 ~72종목 → burst 0.
    _FALLBACK_30 = ["AAPL", "NVDA", "MSFT", "GOOGL", "AMZN", "META", "TSLA",
                    "AVGO", "JPM", "V", "MA", "UNH", "HD", "PG", "JNJ",
                    "NFLX", "CRM", "AMD", "INTC", "BA", "LLY", "BRK-B",
                    "WMT", "COST", "ORCL", "ADBE", "MRK", "ABBV", "PEP", "KO"]
    try:
        from bot.finviz_client import _fetch_sp500_csv
        _sp_tks, _sp_names, _sp_inds = _fetch_sp500_csv()
        _sp = _sp_tks if (_sp_tks and len(_sp_tks) > 100) else _FALLBACK_30
    except Exception:
        _sp = _FALLBACK_30
    # 4일 1회전(~125종목/일) — 야후 안정화 후 일일 fetch 상향(사용자 2026-06-15
    # '안정화 됐으니 일일개수 늘려'). 6h 캐시 게이트라 회당 ~125콜(여전히 안전),
    # 전 S&P500 커버를 7→4일로 단축해 등급변경을 더 빠르게 노출.
    # cold-start 는 전수 시드(일회성, 사용자 2026-06-17 '끝까지'). .info 미호출이라
    # 콜=종목수(~500, 옛 ~1000 의 절반). 시드 후엔 누적 store 가 생겨 4일 로테이션
    # 슬라이스(~125)로 복귀 → 정상 증분.
    top_us = _sp if cold_start else _rotation_slice(
        _sp, today.toordinal(), window_days=4)
    results = []

    def _fetch_one(tk):
        try:
            t = yf.Ticker(tk)
            ud = t.upgrades_downgrades
            if ud is None or ud.empty:
                return []
            from bot.targets import keep as _keep_targets
            _keep_targets(tk, yahoo=ud)                 # 증권사별 목표가 화면이 같은 응답을 쓴다(새 호출 0)
            # 목표가(.info targetMeanPrice) 생략 — 검색·상세탭과 **동일 quote API**라
            # 슬라이스당 72 .info 콜이 야후 차단 가중(사용자 2026-06-14 '계속 블락').
            # 'TP(컨센서스)' 칸은 대신 Finnhub 추천분포(별도 API·야후 무관)로 채움(A2 아래).
            # KR 탭과 동일 7일 윈도(사용자 2026-06-11) — 과거분 제외.
            cutoff = (date.today() - timedelta(days=7)).isoformat()
            items = []
            for idx, row in ud.head(15).iterrows():
                d = str(idx.date()) if hasattr(idx, "date") else str(idx)[:10]
                if d < cutoff:
                    continue
                items.append({
                    "symbol": tk,
                    "firm": row.get("Firm", ""),
                    "to_grade": row.get("ToGrade", ""),
                    "from_grade": row.get("FromGrade", ""),
                    # A1(사용자 2026-06-18): yfinance Action 보존 → 상향/하향/신규/유지
                    # 배지·필터. 없으면 렌더가 from/to 비교로 유지↔변경 판정.
                    "action": (row.get("Action") or ""),
                    "target": None,
                    "date": d,
                })
            # 종목당 최대 3건 — 일주일치 전체에서 최신순 3건, 초과분은
            # 기록하지 않음(사용자 2026-06-11 룰 확정). yfinance 정렬에
            # 기대지 않고 명시 정렬.
            items.sort(key=lambda x: x.get("date", ""), reverse=True)
            items = items[:3]
            # A2(사용자 2026-06-18): 빈 'TP(컨센서스)' 칸을 Finnhub 최신월 추천분포로
            # 채움 — **표시될 종목만**(items 있을 때) 호출해 콜 최소화. 야후와 별도 API라
            # 차단 무관, 12h 캐시, graceful(키/데이터 없으면 None → 기존대로 '—').
            if items:
                tp = _us_consensus_str(tk)
                if tp:
                    for _it in items:
                        _it["target"] = tp
            return items
        except Exception as exc:
            if is_rate_limit_error(exc):       # 차단 감지 → 회로차단 발동(전 소비처 backoff)
                fast_info_trip("research_us")
            return []

    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(_fetch_one, tk): tk for tk in top_us}
        for fut in as_completed(futs):
            results.extend(fut.result())

    # 이번 슬라이스 결과를 롤링 store 에 병합 + 7일 지난 항목 prune → 전체 커버 유지
    for _it in results:
        _k = f"{_it.get('symbol')}|{_it.get('date')}|{_it.get('firm')}"
        store[_k] = _it
    store = {k: v for k, v in store.items()
             if isinstance(v, dict) and v.get("date", "") >= cutoff}
    try:
        rolling_f.write_text(json.dumps(
            {"items": store, "last_fetch_ts": time.time()}, ensure_ascii=False))
    except Exception:
        pass
    return _emit()


def fetch_recent_research_intl(market: str, limit: int = 25) -> list[dict]:
    """JP/TW/CN/HK 최근 등급변경 — US 패턴(yfinance upgrades_downgrades) 일반화
    (사용자 2026-06-13 '다른나라들도 같은 조건 리서치액션, 보고 판단'). 산업
    peer 주요종목 universe(부하 bound 60). 한글명 번역(결과만). 6h 캐시.

    ⚠️ 커버리지 한계: yfinance 해외 애널리스트 등급변경 데이터가 얇아 결과가
    희소(빈 시장 가능)할 수 있음 — 이 trial 의 '판단' 대상. 그래서 윈도는 US
    7일 대신 30일로 넓힘. graceful — 실패/없음 시 빈 리스트."""
    if market not in _INTL_EARN_PEERS or market == "EU":        # 유럽 의견 변경은 목표가 화면이 맡는다
        return []
    cache_dir = _CACHE_DIR / "research"
    cache_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    cache_file = cache_dir / f"intl_{market}_{today.isoformat()}.json"
    if cache_file.exists():
        try:
            if (time.time() - cache_file.stat().st_mtime) / 3600 < 6:
                return json.loads(cache_file.read_text())
        except Exception:
            pass
    # ⛔ 야후 quote-API 회로차단/정지 중이면 fetch 안 함 — **빈 캐시 기록(6h)** 으로
    # 재시도 폭주 차단(사용자 2026-06-14 '계속 블락' 근본원인: 빈 결과 미캐시 →
    # 매 regen 5분마다 240콜 재poke → 차단 영구화). 회복 후 다음 사이클에 정상 fetch.
    from bot.finviz_client import (fast_info_ok, fast_info_trip,
                                   is_rate_limit_error, yf_paused)
    if yf_paused() or not fast_info_ok():
        try:
            cache_file.write_text(json.dumps([], ensure_ascii=False))
        except Exception:
            pass
        return []
    universe = _intl_earnings_universe(market)[:60]   # 부하 bound
    if not universe:
        return []
    cutoff = (today - timedelta(days=30)).isoformat()

    def _one(item):
        tk = item[0]
        try:
            ud = yf.Ticker(tk).upgrades_downgrades
            if ud is None or ud.empty:
                return []
            from bot.targets import keep as _keep_targets
            _keep_targets(tk, yahoo=ud)
            items = []
            for idx, row in ud.head(10).iterrows():
                d = str(idx.date()) if hasattr(idx, "date") else str(idx)[:10]
                if d < cutoff:
                    continue
                items.append({"symbol": tk, "firm": row.get("Firm", ""),
                              "to_grade": row.get("ToGrade", ""),
                              "from_grade": row.get("FromGrade", ""),
                              "target": None, "date": d})
            items.sort(key=lambda x: x["date"], reverse=True)
            return items[:3]
        except Exception as exc:
            if is_rate_limit_error(exc):       # 차단 감지 → 회로차단 발동(전 소비처 backoff)
                fast_info_trip("research_intl")
            return []

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for r in pool.map(_one, universe):
            results.extend(r)
    results.sort(key=lambda x: x.get("date", ""), reverse=True)
    results = results[:limit]
    # 한글명 — 결과만(희소) yfinance longName → chart_translate(Flash·영구캐시).
    if results:
        try:
            from bot.chart_translate import translate_titles_kr
            from bot.finviz_client import _fetch_display_names
            en = _fetch_display_names([r["symbol"] for r in results])
            uniq = sorted({n for n in en.values() if n})
            kr = translate_titles_kr(uniq) if uniq else {}
            for r in results:
                e = en.get(r["symbol"], "")
                r["name"] = (kr.get(e) or e) if e else r["symbol"]
        except Exception as exc:
            log.warning("intl research 한글명 (%s): %s", market, exc)
    # ⚠️ **빈 결과도 항상 캐시(6h)** — 미캐시 시 매 regen(5분) 재시도 폭주 = 야후
    # 차단 지속의 근본원인(사용자 2026-06-14). 결과 유무와 무관하게 기록.
    try:
        cache_file.write_text(json.dumps(results, ensure_ascii=False))
    except Exception:
        pass
    return results


# ── Main assembly ───────────────────────────────────────────────────

def fetch_market_snapshot() -> dict[str, Any]:
    """Fetch complete market snapshot for the landing page.
    Returns dict with keys: yf_data, fred_data, dollar_index, timestamp."""
    cache_dir = _CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "snapshot.json"
    if cache_file.exists():
        try:
            age = time.time() - cache_file.stat().st_mtime
            if age < _CACHE_TTL_SEC:
                return json.loads(cache_file.read_text())
        except Exception:
            pass

    log.info("market_overview: fetching fresh market snapshot")

    with ThreadPoolExecutor(max_workers=3) as pool:
        yf_fut = pool.submit(_fetch_yf_batch)
        fred_fut = pool.submit(_fetch_all_fred)
        yf_data = yf_fut.result()
        fred_data = fred_fut.result()

    # 달러인덱스 = 핵심지표 카드에서 제거(사용자 2026-06-14). 렌더 생략.
    dollar_idx = None

    from datetime import timezone
    now_utc = datetime.now(timezone.utc)
    kst = now_utc + timedelta(hours=9)
    ts = kst.strftime("%m.%d. %H:%M KST")

    result = {
        "yf": {k: v for k, v in yf_data.items()},
        "fred": fred_data,
        "dollar_index": dollar_idx,
        "ts": ts,
    }

    try:
        cache_file.write_text(json.dumps(result, ensure_ascii=False))
    except Exception:
        pass
    return result


def _fetch_macro_safe() -> dict:
    """Macro snapshot wrapper — never raises (page must render without it)."""
    try:
        from bot.macro_snapshot import fetch_macro_snapshot
        return fetch_macro_snapshot()
    except Exception as exc:
        log.warning("market_overview: macro snapshot failed: %s", exc)
        return {}


def _cache_ts(p: Path) -> str:
    """캐시 파일 mtime → 'YYYY-MM-DD HH:MM' **명시적 KST** (서버 로컬타임
    의존 제거 — 사용자 정책: 모든 표기 한국시간). 부재 시 ''."""
    try:
        if p.exists():
            from datetime import timezone as _tz
            kst = _tz(timedelta(hours=9))
            return datetime.fromtimestamp(p.stat().st_mtime, tz=kst).strftime(
                "%Y-%m-%d %H:%M")
    except Exception:
        pass
    return ""


# 위젯 ts 를 재는 글롭은 **그 값을 쓰는 fetch 함수의 파일명에서 파생**시킨다.
# 손으로 적으면 생산부와 갈린다 — 2026-09-11 독립 리뷰 실측: 네 칸 중 **셋**이
# 영원히 빈칸이었다(`earnings_{date}.json` 을 찾는데 생산부는
# `earnings_{date}_{salt}_v2.json` 을 쓰고, US 리서치는 날짜 파일 자체가 없다).
# 옛 코드부터 그랬고 내 fix 도 그대로 물려받았다 — 화면은 `미국 Finnhub` 처럼
# 소스명만 남아 "이거 최신이야?" 에 답하지 못했다(#43·#35 화면이 쓰는 그 경로).
_WIDGET_CACHE_GLOB = {
    # key: (하위 디렉터리, 글롭) — 옆 주석이 그 파일을 쓰는 함수다
    "earn_us": ("finnhub", "earnings_20??-??-??_*.json"),      # fetch_earnings_calendar
    "earn_kr": ("finnhub", "earnings_kr_20??-??-??_*.json"),   # fetch_earnings_calendar_kr
    "res_kr": ("research", "kr_20??-??-??.json"),              # fetch_recent_research_kr
    "res_us": ("research", "us_rolling.json"),                 # fetch_recent_research_us(롤링 1파일)
}


def _cache_ts_family(d: Path, pattern: str) -> tuple[str, float | None]:
    """(그 글롭에 걸린 **가장 최근** 캐시의 KST 시각, 나이 초).

    오늘 파일만 보면 수집이 실패한 날 ts 가 **통째로 사라져** 화면이 "언제 것인지"
    를 못 말한다(2026-09-11 리서치 헤더가 `한국 Naver` 로만 떴다 — #43·#52).
    글롭은 날짜 모양까지 고정한다 — `kr_*` 는 형제 `kr_industry_*` 까지 물고,
    `earnings_*` 는 `earnings_kr_*` 까지 문다(#45 총계와 소계가 다른 모집단).
    """
    try:
        files = sorted(d.glob(pattern),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        if files:
            mt = files[0].stat().st_mtime
            return _cache_ts(files[0]), max(0.0, time.time() - mt)
    except Exception as exc:                                  # noqa: BLE001
        log.warning("cache ts family failed (%s): %s", pattern, exc)
    return "", None


def _widget_data_ts() -> dict:
    """위젯별 '실제 적용' 데이터 시각 — 각 fetch 의 캐시 파일 mtime
    (사용자 2026-06-11: 업종등락처럼 'ts · 소스' 를 실적/리서치에도).
    fetch_all_market_data 의 futures 가 resolve 된 '뒤' 호출 — refetch 가
    일어났으면 mtime 이 방금 시각으로 갱신돼 있음.

    `*_age` 는 그 파일의 나이(초) — 화면이 '저장분' 여부를 판정한다(#304)."""
    out: dict = {}
    for key, (sub, pattern) in _WIDGET_CACHE_GLOB.items():
        ts, age = _cache_ts_family(_CACHE_DIR / sub, pattern)
        out[key] = ts
        out[f"{key}_age"] = age
    return out


def fetch_all_market_data() -> dict[str, Any]:
    """Fetch everything needed for market.html."""
    with ThreadPoolExecutor(max_workers=8) as pool:
        snap_fut = pool.submit(fetch_market_snapshot)
        # 다가오는 실적 윈도 최대화 (사용자 2026-06-10 '최대한 가져오기'):
        # 미국 14→60일(Finnhub 가 확정 발표일 ~4-8주 채움, 표는 100행 cap),
        # 한국 90일(DART IR + yfinance) 유지.
        earn_fut = pool.submit(fetch_earnings_calendar, 45)   # 이번달~다음달(월별 분할)
        earn_kr_fut = pool.submit(fetch_earnings_calendar_kr, 90)
        # JP/TW/CN/HK 실적 — KR 패턴 일반화(사용자 2026-06-13 '실적빌드 다국가').
        # 산업 peer 맵 주요종목 universe, yfinance .calendar 6h 캐시(소스 TTL).
        earn_jp_fut = pool.submit(fetch_earnings_calendar_intl, "JP", 90)
        earn_tw_fut = pool.submit(fetch_earnings_calendar_intl, "TW", 90)
        earn_cn_fut = pool.submit(fetch_earnings_calendar_intl, "CN_A", 90)
        earn_hk_fut = pool.submit(fetch_earnings_calendar_intl, "HK", 90)
        earn_eu_fut = pool.submit(fetch_earnings_calendar_intl, "EU", 90)
        # limit 은 7일치 전부 커버용 상한(사용자 2026-06-11 "limit 80?" —
        # 한국 종목 리포트는 주당 200+ 가능 → 넉넉히).
        kr_fut = pool.submit(fetch_recent_research_kr, 300)
        kr_ind_fut = pool.submit(fetch_recent_research_kr_industry, 150)
        kr_strat_fut = pool.submit(fetch_recent_research_kr_strategy, 150)
        us_fut = pool.submit(fetch_recent_research_us, 80)
        # JP/TW/CN/HK 리서치 액션 — yfinance 등급변경(사용자 2026-06-13 '보고
        # 판단'). 6h 캐시·peer 60 bound. 커버리지 얇으면 빈 결과(trial 판단용).
        res_jp_fut = pool.submit(fetch_recent_research_intl, "JP", 25)
        res_tw_fut = pool.submit(fetch_recent_research_intl, "TW", 25)
        res_cn_fut = pool.submit(fetch_recent_research_intl, "CN_A", 25)
        res_hk_fut = pool.submit(fetch_recent_research_intl, "HK", 25)
        macro_fut = pool.submit(_fetch_macro_safe)
        sector_fut = pool.submit(_fetch_sector_movers_safe)
        us_sector_fut = pool.submit(_fetch_us_sector_movers_safe)
        # JP/TW/CN/HK 업종 등락 — 섹터 ETF 합성(사용자 2026-06-13 Phase 1)
        jp_sector_fut = pool.submit(_fetch_etf_sector_safe, "JP")
        tw_sector_fut = pool.submit(_fetch_tw_sector_safe)   # TWSE 類股 우선
        cn_sector_fut = pool.submit(_fetch_etf_sector_safe, "CN_A")
        hk_sector_fut = pool.submit(_fetch_etf_sector_safe, "HK")
        eu_sector_fut = pool.submit(_fetch_eu_sector_safe)
        deposit_fut = pool.submit(_fetch_deposit_safe)

        # 실적 병합 — 한국(yfinance) 먼저, 미국(Finnhub) 다음, JP/TW/CN/HK.
        # 각 그룹 날짜순. 대시보드가 접미사로 재필터해 탭 분리(병합 순서는
        # cosmetic). 사용자 정책: 한국이 되면 한국을 앞으로.
        _key = lambda e: e.get("date", "")
        _kr_e = sorted(earn_kr_fut.result() or [], key=_key)
        _us_e = sorted(earn_fut.result() or [], key=_key)
        _jp_e = sorted(earn_jp_fut.result() or [], key=_key)
        _tw_e = sorted(earn_tw_fut.result() or [], key=_key)
        _cn_e = sorted(earn_cn_fut.result() or [], key=_key)
        _hk_e = sorted(earn_hk_fut.result() or [], key=_key)
        _eu_e = sorted(earn_eu_fut.result() or [], key=_key)
        earnings = _kr_e + _us_e + _jp_e + _tw_e + _cn_e + _hk_e + _eu_e

        # note 는 수집이 끝난 **뒤에** 읽어야 사유가 들어 있다. dict 리터럴의
        # 평가 순서에 기대면 키 하나만 옮겨도 조용히 빈 note 가 된다 —
        # 순서에 기댄 안전은 언제든 깨진다(#102a) → 지역 변수로 못박는다.
        _res_kr = kr_fut.result()
        _res_kr_note = research_note("kr")
        # ⚠️ note 는 **결과를 받은 뒤** 읽는다 — 수집이 note 를 쓰므로 순서가
        # 뒤바뀌면 직전 렌더의 사유가 실린다(#102a 순서에 기댄 안전 금지).
        _res_ind, _res_strat = kr_ind_fut.result(), kr_strat_fut.result()
        _res_ind_note = research_note("kr_industry")
        _res_strat_note = research_note("kr_strategy")
        return {
            "snapshot": snap_fut.result(),
            "earnings": earnings,
            "research_kr": _res_kr,
            "research_kr_note": _res_kr_note,
            "research_kr_industry": _res_ind,
            "research_kr_industry_note": _res_ind_note,
            "research_kr_strategy": _res_strat,
            "research_kr_strategy_note": _res_strat_note,
            "research_us": us_fut.result(),
            "research_jp": res_jp_fut.result(),
            "research_tw": res_tw_fut.result(),
            "research_cn": res_cn_fut.result(),
            "research_hk": res_hk_fut.result(),
            "macro": macro_fut.result(),
            "sector_movers": sector_fut.result(),
            "us_sector_movers": us_sector_fut.result(),
            "jp_sector_movers": jp_sector_fut.result(),
            "tw_sector_movers": tw_sector_fut.result(),
            "cn_sector_movers": cn_sector_fut.result(),
            "hk_sector_movers": hk_sector_fut.result(),
            "eu_sector_movers": eu_sector_fut.result(),
            "deposit": deposit_fut.result(),
            # futures resolve 후 → refetch 분 mtime 반영된 '실제 적용' 시각
            "widget_ts": _widget_data_ts(),
        }


def _fetch_sector_movers_safe() -> dict:
    try:
        from bot.naver_sector_client import fetch_sector_movers
        return fetch_sector_movers(top_n=10)
    except Exception as exc:
        log.warning("sector movers fetch error: %s", exc)
        return {"up": [], "down": [], "ts": "",
                "reason": f"수집 예외 — {type(exc).__name__}: {str(exc)[:80]}"}


def _fetch_us_sector_movers_safe() -> dict:
    """미국 업종 등락 TOP 10 — **네이버 업종(USA) 우선**(사용자 2026-06-14 개선점 A:
    데이터센터 IP Finviz 403 잦음 + 섹터ETF 폴백이 fast_info 트리거 → 네이버로).
    네이버 USA 업종맵(시총가중 등락, JP/CN/HK 와 동일 경로). 빈/실패 시 Finviz L3
    폴백(top_l3_movers), 그것도 비면 11 GICS 섹터 ETF(yfinance). 셋 다
    {up:[{name,pct}],down} 동형이라 렌더 동일.

    ⚠️ 사다리를 **끝까지** 내려간다(사용자 2026-11-11 "미국은 아예 안보여" —
    옛 판은 둘째 단에서 멈춰 빈 dict 를 주고 위젯이 통째로 사라졌다, #136·#335).
    단마다 왜 못 받았는지 모아 `reason` 에 싣는다 — 셋 다 비면 화면이 그걸
    적고, 폴백으로 받았으면 무엇을 건너뛰었는지 적는다(#43·#82)."""
    from bot import naver_diag as _nd
    failed: list = []       # 사람 문장 — 어느 단을 못 받았나
    details: list = []      # 기계 상세 — 화면에선 잘리고 로그·감사가 읽는다(#391)
    try:
        from bot.naver_ranking_client import fetch_intl_sector_movers_naver
        nv = fetch_intl_sector_movers_naver("US", top_n=10)
        if nv.get("up") or nv.get("down"):
            return nv
        failed.append("네이버 업종(미국)")
        if nv.get("reason"):
            details.append(str(nv["reason"]))
    except Exception as exc:
        log.warning("naver US 업종등락 → Finviz 폴백: %s", exc)
        failed.append("네이버 업종(미국)")
        details.append(f"원천에 닿지 못함 — {type(exc).__name__}: {str(exc)[:80]}")
    for label, fn_name in (("Finviz 업종", "top_l3_movers"),
                           ("섹터 ETF(yfinance)", "top_sector_movers")):
        try:
            from bot import finviz_client as _fv
            r = getattr(_fv, fn_name)(top_n=10)
        except Exception as exc:
            log.warning("us sector movers (%s) error: %s", label, exc)
            failed.append(label)
            details.append(f"원천에 닿지 못함 — {type(exc).__name__}: {str(exc)[:80]}")
            continue
        if r.get("up") or r.get("down"):
            out = dict(r)
            if failed:
                out["reason"] = _nd.join_notes(
                    [f"{'·'.join(failed)}을(를) 못 받아 {label}로 대체했습니다"] + details)
            return out
        failed.append(label)
    why = _nd.join_notes([f"{'·'.join(failed)} 모두 못 받았습니다"] + details)
    log.warning("us sector movers: 전 원천 실패 — %s", why)
    return {"up": [], "down": [], "ts": "", "reason": why}


def _fetch_etf_sector_safe(market: str) -> dict:
    """JP/CN_A/HK 업종 등락 — **네이버 업종 우선**(시총가중 등락, 사용자 2026-06-14
    '업종등락 네이버'), 빈/실패 시 섹터 ETF 합성(yfinance) 폴백. graceful."""
    if market in ("JP", "CN_A", "HK"):
        try:
            from bot.naver_ranking_client import fetch_intl_sector_movers_naver
            nv = fetch_intl_sector_movers_naver(market, top_n=10)
            if nv.get("up") or nv.get("down"):
                return nv
        except Exception as exc:
            log.warning("naver sector movers (%s) → ETF 폴백: %s", market, exc)
    try:
        from bot.etf_sector_client import fetch_sector_movers_etf
        return fetch_sector_movers_etf(market, top_n=10)
    except Exception as exc:
        log.warning("etf sector movers fetch error (%s): %s", market, exc)
        return {"up": [], "down": [], "ts": "", "source": ""}


def _fetch_eu_sector_safe() -> dict:
    """유럽 전체(스톡스 유럽 600) 업종 등락. 못 받으면 사유를 남긴다 — 위젯이 말없이 사라지지 않게(#335)."""
    try:
        from bot.finviz_client import yf_paused
        if yf_paused():
            return {"up": [], "down": [], "reason": "야후 시세 요청을 잠시 멈춘 상태입니다"}
        from bot.etf_sector_client import fetch_sector_movers_etf
        r = fetch_sector_movers_etf("EU", top_n=10)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("eu sector movers error: %s", exc)
        return {"up": [], "down": [], "reason": f"야후 시세를 받지 못했습니다({type(exc).__name__})"}
    return r if r.get("n") else dict(r, reason="야후가 유럽 업종 ETF 시세를 주지 않았습니다")


def _fetch_tw_sector_safe() -> dict:
    """TW 업종 등락 — TWSE 類股 지수(~30 업종, 풍부) 우선, 실패 시 ETF 합성
    폴백(사용자 2026-06-13 Phase 2, TWSE 200 검증)."""
    try:
        from bot.twse_client import fetch_tw_sector_movers
        r = fetch_tw_sector_movers(top_n=10)
        if r.get("up") or r.get("down"):
            return r
    except Exception as exc:
        log.warning("twse sector fetch error: %s", exc)
    return _fetch_etf_sector_safe("TW")


def _fetch_deposit_safe() -> dict:
    try:
        from bot.naver_sector_client import fetch_deposit
        return fetch_deposit()
    except Exception as exc:
        log.warning("deposit fetch error: %s", exc)
        return {}
