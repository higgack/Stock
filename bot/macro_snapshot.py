"""Macro snapshot data — domestic (BoK ECOS) + global (FRED + yfinance).

Ports the Standard View "Macro Snapshot" panel to the NOAH market.html
page: a grid of macro indicator cards (각 카드에 현재값 + 변동 + 12개월
스파크라인) plus three derived charts (금리·환율 추이 / 물가·경기 모멘텀 /
시장 센티먼트 게이지).

All sources free, LLM 0, ₩0:
  - 국내: 한국은행 ECOS (기준금리·국고채·CPI·경상수지) — BOK_ECOS_API_KEY
  - 글로벌: FRED (FFR·10Y·CPI·실업률·GDP) — FRED_API_KEY
           yfinance (달러인덱스·S&P·NASDAQ·VIX·원자재·USD/KRW)

Graceful: a missing key or a failed series just drops that card. Cards
render only when data is present, so the panel always looks clean.
12h disk cache (macro series move slowly).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import requests

log = logging.getLogger("bot.macro_snapshot")

_CACHE_DIR = Path.home() / ".tradingagents" / "cache" / "macro_snapshot"
# 30초 — 글로벌 스냅샷과 값 일치(사용자 2026-06-15 '네이버 다 실시간'). 라이브
# 값은 전부 네이버(_MACRO_NAVER: idx/com/coin/fx) → 야후 무관. FRED/ECOS 자체
# 12h, 12개월 차트(yf monthly/daily)는 1h(_cached ttl=3600) — 실시간 불요.
_CACHE_TTL_SEC = 30  # 30초 (사용자 2026-06-15 — 글로벌 스냅샷과 동일 30초)

# ── Indicator definitions ───────────────────────────────────────────
# (key, label, unit, source, source_id, decimals)
#   source: "ecos" | "customs" | "fred" | "fred_yoy" | "yf"
#   ("customs" = 관세청 수출입총괄 · ECOS 는 계열 통째 폴백 — bot/customs_trade_client, 실수 #413)
DOMESTIC = [
    ("kr_rate", "한국 기준금리", "%", "ecos", "base_rate", 2),
    ("kr_3y", "국고채 3년", "%", "ecos", "kr3y", 2),
    ("kr_10y", "국고채 10년", "%", "ecos", "kr10y", 2),
    ("kr_cpi", "한국 CPI", "", "ecos", "cpi_idx", 2),
    ("usdkrw", "USD/KRW", "", "yf", "USDKRW=X", 1),
    # 무역 흐름 순서(사용자 2026-06-23): 수출·수입 → 경상수지(요약) → 외환·성장.
    # 원천 = 관세청 수출입총괄(사용자 2026-09-25) — ECOS 는 확정치를 +34일에야 재게시해
    # 공표 규약('관세청 확정 익월 15일')보다 매달 열흘 뒤처졌다(실수 #413).
    ("kr_export", "한국 수출", "억$", "customs", "export_amt", 0),
    ("kr_import", "한국 수입", "억$", "customs", "import_amt", 0),
    ("kr_ca", "경상수지", "억$", "ecos", "current_account", 0),
    ("kr_reserve", "외환보유액", "억$", "ecos", "fx_reserve", 0),
    ("kr_gdp", "한국 GDP", "%", "ecos", "kr_gdp", 1),   # 분기 전기대비 성장률
]

# 사용자 2026-06-14 재정렬: FFR·달러인덱스 삭제 / 원자재 = WTI·브렌트·천연가스·
# 금·은·구리·팔라듐(2026-09-11 알루미늄합금 교체)·[니켈]·옥수수·대두·소맥·돈육·면화 / 코인은
# 비트·이더·솔만(BNB·도지·리플 삭제). 니켈은 yfinance 무티커(네이버 metals 전용)
# 라 이름 확정 후 추가. 백금 제거 + VIX 뒤 CCFI(중국 컨테이너 운임) 추가(2026-06-18).
# 달러인덱스(DXY) 복원 + 미국 경기활동(CFNAI) 제거(사용자 2026-07-31). DXY 는
# _MACRO_NAVER 미매핑(네이버 reutersCode 미검증) — 기존 yf 폴백 경로(_yf_monthly_batch/
# _yf_daily_1mo_batch, 1h 캐시)로 값 채움. DX-Y.NYB 는 bot/us_market_daily.py·
# market_overview.py 에 이미 쓰이던 확인된 yfinance 티커.
GLOBAL = [
    ("dxy", "달러인덱스(DXY)", "", "yf", "DX-Y.NYB", 2),
    # 미국 FFR 제거(사용자 2026-06-23) — 정책금리는 2Y/10Y 로 대체.
    ("us_2y", "미국 2Y", "%", "fred", "DGS2", 2),
    ("us_10y", "미국 10Y", "%", "fred", "DGS10", 2),
    # 금리/신용 리스크 2종(사용자 2026-06-23): 장단기 금리차(역전=침체 선행) +
    # 하이일드 스프레드(신용위험). 둘 다 FRED 일별 series(DGS2/DGS10 과 동일 경로).
    ("us_10y2y", "미국 장단기금리차", "%", "fred", "T10Y2Y", 2),
    ("us_hy", "미국 하이일드", "%", "fred", "BAMLH0A0HYM2", 2),
    ("us_cpi", "미국 CPI", "", "fred", "CPIAUCSL", 2),
    # CPI 오른쪽 PPI(생산자물가, 헤드라인=최종수요 PPIFIS, 지수레벨, 사용자 2026-06-23).
    ("us_ppi", "미국 PPI (최종수요)", "", "fred", "PPIFIS", 2),
    # PPI 옆 근원 PCE(Fed 타깃 물가 지표, 지수레벨, 사용자 2026-06-26). 헤드라인 대신
    # 근원(PCEPILFE) — Fed 2% 타깃이 Core PCE.
    ("us_pce", "미국 근원PCE", "", "fred", "PCEPILFE", 2),
    ("us_unemploy", "미국 실업률", "%", "fred", "UNRATE", 1),
    # 미국 경기활동(CFNAI) 카드 제거(사용자 2026-07-31 — 달러인덱스로 교체).
    # GDP 는 분기 series → _FRED_QUARTERLY.
    ("us_gdp", "미국 GDP", "%", "fred", "A191RL1Q225SBEA", 1),
    ("sp500", "S&P 500", "", "yf", "^GSPC", 2),
    ("nasdaq", "NASDAQ", "", "yf", "^IXIC", 2),
    ("vix", "VIX", "", "yf", "^VIX", 2),
    # VIX 뒤 카드 = 필라델피아 반도체(SOX) (사용자 2026-06-22, 옛 CCFI 대체). 값·1개월
    # 스파크라인 모두 네이버 worldstock/index (.SOX) — S&P/나스닥/VIX 와 동일 idx 경로
    # (_MACRO_NAVER 아래 매핑). '^SOX' 는 yf 티커 형식이지만 idx 매핑이라 야후 미호출
    # (값=fetch_world_indices·차트=fetch_naver_index_history). 한달단위(1개월) 동일.
    ("sox", "필라델피아 반도체", "", "yf", "^SOX", 2),
    ("wti", "WTI", "$", "yf", "CL=F", 1),
    ("brent", "브렌트유", "$", "yf", "BZ=F", 1),
    ("natgas", "천연가스", "$", "yf", "NG=F", 2),
    ("gold", "금", "$", "yf", "GC=F", 0),
    ("silver", "은", "$", "yf", "SI=F", 2),
    ("copper", "구리", "$", "yf", "HG=F", 2),
    # 팔라듐 — 알루미늄 합금(ALI=F) 교체(사용자 2026-09-11 "거의 변화가 없어서
    # 별로 효용이 없어"). LME 알루미늄**합금**은 거의 거래가 없어 3,200.00 에
    # 고정돼 있었다(2026-09-08 실측: 스파크 22점이 전부 같은 값 — #82 를 만든
    # 바로 그 카드다). PA=F 를 고른 이유:
    #   · 데이터 — NYMEX 선물이라 이미 쓰는 GC=F·SI=F·HG=F 와 같은 계열이다
    #     (검증 안 된 LME/철광석 티커를 쓰면 또 죽은 카드를 배포한다, #151).
    #   · 의미 — 자동차 촉매 금속(현대차·기아)이고, 금·은(귀금속)과 구리·니켈
    #     (산업)의 사이를 메운다.
    #   · 백금(PL)은 **다시 넣지 않는다** — 사용자가 2026-06-18 에 CCFI 로
    #     교체해 뺀 카드다(우선순위 결정이므로 되돌리지 않는다, #222).
    # 네이버 metals 에 팔라듐 코드가 있는지는 **재지 않았다** — 그래서 매핑을
    # 달지 않고 yf 폴백으로 둔다(DXY 와 같은 경로. 추측 매핑을 달면 조용히
    # 빈칸이 된다, #165). 네이버 코드가 확인되면 그때 _MACRO_NAVER 에 더한다.
    ("palladium", "팔라듐", "$", "yf", "PA=F", 0),
    ("nickel", "니켈", "$", "yf", "NI=F", 0),  # 사용자 2026-06-14 (네이버 NI, yf 무차트)
    # 곡물·돈육·면화 선물은 **센트**로 부른다(옥수수 443 = 부셸당 4.43달러) — 2027-01-01 까지 $ 를 붙여 백 배로 읽혔다.
    ("corn", "옥수수", "¢", "yf", "ZC=F", 0),
    ("soybean", "대두", "¢", "yf", "ZS=F", 0),
    ("wheat", "소맥", "¢", "yf", "ZW=F", 0),
    ("hogs", "돈육", "¢", "yf", "HE=F", 2),
    ("cotton", "면화", "¢", "yf", "CT=F", 2),
    ("btc", "비트코인", "$", "yf", "BTC-USD", 0),
    ("eth", "이더리움", "$", "yf", "ETH-USD", 0),
    # 솔라나 — 코멘트 의도(2026-06-14 '코인은 비트·이더·솔만')대로 복원. _MACRO_NAVER
    # 에 SOL-USD→업비트 SOL 매핑은 이미 존재했으나 카드 목록에서 누락돼 있던 것
    # (사용자 2026-06-23 '카드 3개 빠짐'). 값=업비트, 스파크=네이버/yf.
    ("sol", "솔라나", "$", "yf", "SOL-USD", 0),
]

# 지표 정의가 바뀌면(예: 은·알루미늄 추가) 디스크 캐시를 즉시 무효화하기
# 위한 버전 해시. 키/심볼 목록이 달라지면 2h TTL 과 무관하게 재빌드 →
# 새 지표가 stale 캐시에 묻혀 안 보이던 문제 방지.
import hashlib as _hashlib  # noqa: E402
# salt 'spark1mo' = 카드 스파크라인을 1개월 일봉 + spark_dir 구조로 변경
# (2026-06-10). 옛 12개월 spark 캐시를 즉시 무효화.
# 1개월 카드 중 변화를 % 가 아닌 절대값으로 표시할 sid (사용자 2026-06-10):
# 환율(USD/KRW)만 절대값이 직관적(₩2.11). 달러인덱스는 % 로 표시(사용자 2026-06-10).
_ABS_CHANGE_SIDS = {"USDKRW=X"}

_DEFS_VERSION = _hashlib.md5(
    (repr([(k, sid) for k, _, _, _, sid, _ in (DOMESTIC + GLOBAL)])
     + "|spark1mo_span_pct_absfx_dxypct_periodchg_dailylag_liveasof_dropnote_valsrc367_customs413_qtr415_unit504").encode()
).hexdigest()[:12]

_SPARK_N = 12  # months in sparkline


# 분기 계열 — 공표 규약(`macro_cadence.CADENCE` 의 freq "Q")이 단일 출처다(#38). 옛 판은
# FRED 요청 주기용 목록을 손으로 따로 들고 있었고(#24), 기준 라벨·스파크 칩은 분기인지 아예
# 안 물었다 — 그래서 미국 GDP 카드가 '기준 2026-04 (5개월 전)' · '2023-07 대비' · '12개월'
# 을 적었다(실수 #415 — 같은 화면의 한국 GDP 는 '2026 Q2 (3개월 전)').
# FRED 분기 series 는 monthly aggregation(frequency=m) 요청 시 400(upsample 불가, 사용자
# 2026-06-23 GDP 400) — 네이티브 분기로 요청한다. 표에 ECOS 키(kr_gdp)가 섞여도 FRED 에
# 그 이름을 묻는 일은 없어 무해하다.
def _quarterly_ids() -> frozenset[str]:
    from bot.macro_cadence import CADENCE
    return frozenset(sid for sid, spec in CADENCE.items() if spec[0] == "Q")


_FRED_QUARTERLY = _quarterly_ids()


def _as_quarter(raw: str) -> str:
    """관측일 'YYYY-MM-DD'(·'YYYY-MM') → 기간 라벨 원문 'YYYYQn'(순수).

    FRED 는 분기 관측을 **분기 첫날**로 찍어 온다(2026-04-01 = 2026년 2분기). 그대로 월로
    자르면 '2026-04' 가 되고 경과는 분기 말(6월)이 아니라 4월부터 세어 두 달 부풀려진다.
    못 읽으면 원문 그대로 돌려준다(판독 불가를 지어내지 않는다)."""
    s = (raw or "").strip()
    if len(s) < 7 or s[4] != "-":
        return s
    try:
        y, m = int(s[:4]), int(s[5:7])
    except ValueError:
        return s
    if not 1 <= m <= 12:
        return s
    return f"{y}Q{(m - 1) // 3 + 1}"


# ── FRED monthly fetch ──────────────────────────────────────────────
# 스파크 디스크 캐시 판(#18·#21b) — 저장 모양(`vals`·`dates`)이나 관측을 고르는 규칙이
# 바뀌면 올린다. 안 올리면 코드를 고쳐도 같은 날 사본이 옛 모양으로 서빙된다.
_FRED_SPARK_CACHE_VER = 1


class _SparkVals(list):
    """스파크 값(오래된→최신)에 **그 창의 관측일**(`dates`)을 붙여 다닌다.

    옛 판은 창 첫 관측을 모듈 전역(`_FRED_SPARK_START`)에 옆으로 남겨, 대시보드 요청 스레드
    둘이 겹치면 한쪽의 빈 결과가 다른 쪽의 라벨을 지웠다(독립 리뷰 L7 · #160 값과 그 기준은
    같은 응답에서). list 라 호출부·JSON 직렬화·테스트 스텁(`lambda …: []`)이 그대로 산다."""

    def __init__(self, vals=(), dates=()):
        super().__init__(vals)
        self.dates = list(dates)

    @property
    def start(self) -> str:
        return self.dates[0] if self.dates else ""

    @property
    def end(self) -> str:
        return self.dates[-1] if self.dates else ""


def _fred_spark_cache_file(series_id: str, freq: str, months: int) -> Path:
    """스파크 캐시 파일 — **이 모듈 캐시 디렉터리**(`snapshot.json` 옆)에 둔다.

    스냅샷을 짓는 회귀는 30초 스냅샷 캐시를 피하려고 이미 이 디렉터리를 테스트마다 갈아
    끼운다 — 그래서 스파크 사본도 저절로 테스트마다 격리된다(#30 · 헤드라인 캐시 옆에 두면
    같은 세션의 회귀가 서로의 사본을 물려받는다). 요청 주기·길이를 이름에 넣는다: 분기
    판정(`_FRED_QUARTERLY`)이 바뀌거나 다른 길이를 물으면 옛 모양 사본을 주면 안 된다
    (#61 결과를 바꾸는 인자는 전부 키). 헤드라인 캐시(`market_overview` 의 `fred/`)와 다른
    디렉터리라 `macro_staleness_audit --history`(헤드라인 파일로 '처음 본 날'을 잰다)에 안 섞인다."""
    return (_CACHE_DIR / "fred_spark"
            / f"{series_id}_{freq}{months}_{date.today().isoformat()}.json")


def _fred_spark_cache_read(f: Path, ttl_h: float) -> tuple[Optional[dict], Optional[dict]]:
    """→ (TTL 안 사본, TTL 이 지난 **같은 날** 사본) — 헤드라인과 같은 규약이다. 판이 다르거나
    모양이 틀리면 둘 다 None(못 읽은 사본을 값으로 쓰지 않는다, #18·#331)."""
    try:
        age_h = (time.time() - f.stat().st_mtime) / 3600
        c = json.loads(f.read_text(encoding="utf-8"))
    except Exception:                       # 없음·못 읽음·깨진 바이트 = 사본 없음
        return None, None
    if not isinstance(c, dict):
        return None, None
    vals, dates = c.get("vals"), c.get("dates")
    if not (c.get("cv") == _FRED_SPARK_CACHE_VER and isinstance(vals, list) and vals
            and all(isinstance(v, (int, float)) for v in vals)
            and isinstance(dates, list) and len(dates) == len(vals)
            and all(isinstance(d, str) and d for d in dates)):
        return None, None
    return (c, None) if age_h < ttl_h else (None, c)


def _spark_until(series_id: str, headline_time: str) -> str:
    """헤드라인 관측일 — 스파크와 **같은 주기로 비교할 수 있을 때만**(아니면 "").

    월간·분기 원천 계열은 스파크를 같은 주기로 묻고(`frequency=m`/`q`) FRED 는 두 요청 모두
    관측일을 **기간 첫날**로 준다 — 날짜 문자열을 그대로 대조할 수 있다. 일별·주간 계열은
    헤드라인이 일별 스팟이고 스파크는 월평균이라 **설계상** 다른 기간을 말한다(아래 FRED 분기
    주석) — 대조하지 않는다. 주기는 공표 규약(`macro_cadence.CADENCE`)이 단일 출처다(#38);
    표에 없으면 모르는 것이니 대조하지 않는다(#165)."""
    from bot.macro_cadence import CADENCE
    spec = CADENCE.get(series_id)
    if not spec or spec[0] not in ("M", "Q"):
        return ""
    t = (headline_time or "").strip()[:10]
    return t if len(t) == 10 and t[4] == "-" and t[7] == "-" else ""


def _spark_reaches(doc: Optional[dict], until: str) -> bool:
    """사본이 헤드라인 기간까지 닿나 — `until` 이 없으면(대조 불가) 닿는 것으로 본다."""
    return bool(doc) and (not until or doc["dates"][-1] >= until)


def _fred_spark_use(doc: Optional[dict], until: str = "") -> _SparkVals:
    """사본 → 스파크. `until`(같은 주기의 헤드라인 관측일)이 있으면 **그 기간까지만** 쓴다.

    - 헤드라인보다 **낡은** 사본(창 끝 < `until`)은 비운다 — 헤드라인은 새 달을 말하는데 차트·
      기간 변동은 옛 창에서 나와 한 카드가 두 기간을 말한다(#33, 독립 리뷰 M2). 옛 판(캐시
      도입 전)도 스파크가 실패하면 빈 차트였다 — 그 동작으로 돌아간다.
    - 헤드라인보다 **앞선** 점은 자른다 — 헤드라인 사본이 아직 옛 기간이다(두 캐시의 수명은
      따로 돈다). TTL(1시간) 안에 헤드라인이 따라오면 다시 전체 창이 된다."""
    if not doc:
        return _SparkVals()
    pairs = list(zip(doc["dates"], doc["vals"]))
    if until:
        if pairs[-1][0] < until:
            return _SparkVals()
        pairs = [(d, v) for d, v in pairs if d <= until]
    return _SparkVals([float(v) for _d, v in pairs], [d for d, _v in pairs])


def _splice_spot(spark, spot: Optional[dict], series_id: str):
    """일별 계열의 월말값 스파크 끝을 **카드의 현재값**으로 맞춘다(순수에 가깝다 — 규칙만 읽는다).

    스파크는 월말값(`aggregation_method=eop`)이라 진행 중인 달의 점은 '지금까지의 마지막
    관측' 이다 — 카드 값(FRED 최신 · 재무부가 하루 앞서면 그 값)과 같은 정의다. 같은 달이면
    끝점을 갈아 끼우고, 카드가 새 달이면 한 점 더하고 앞을 잘라 창 길이를 지킨다. 그래야
    차트 끝 = 카드 값이다(2026-11-11 미 10Y 차트 끝 5.16 vs 카드 4.98, #33). 월간·분기
    계열은 건드리지 않는다(그쪽 헤드라인은 이미 스파크와 같은 기간이다, `_spark_until`)."""
    rules = _fred_cache_rules()
    if (not spot or spot.get("value") is None or not spark
            or series_id not in getattr(rules, "_FRED_DAILY_SIDS", ())):
        return spark
    dates = list(getattr(spark, "dates", []) or [])
    t = str(spot.get("time") or "")
    if len(dates) != len(spark) or len(t) < 7:
        return spark
    vals = list(spark)
    if dates[-1][:7] == t[:7]:
        vals[-1], dates[-1] = float(spot["value"]), t
    elif dates[-1][:7] < t[:7]:
        vals.append(float(spot["value"]))
        dates.append(t)
        vals, dates = vals[-len(spark):], dates[-len(spark):]
    return _SparkVals(vals, dates)


def _stale_note(stale: Optional[dict], until: str) -> str:
    """실패 로그 꼬리 — 옛 사본을 **줬는지, 헤드라인보다 낡아 비웠는지** 사실대로(#82)."""
    if not stale:
        return ""
    if not _spark_reaches(stale, until):
        return (f" — 같은 날 옛 사본(창 끝 {stale['dates'][-1]})이 헤드라인 {until} 보다 "
                "낡아 비운다")
    return " — 같은 날 옛 사본을 준다"


_FRED_RULES_FALLBACK = None      # market_overview 를 못 올렸을 때의 대체(아래)


def _fred_cache_rules():
    """헤드라인과 **같은** TTL·실패 기억(`market_overview` 의 `_fred_ttl_h`·`_fred_fail`·
    `_fred_recently_failed`).

    그 모듈을 못 올리면(yfinance 없는 인터프리터로 진단을 돌린 날 — #132) 스냅샷이 통째로
    죽지 않게 같은 TTL(1시간)·실패 기억 없음으로 대신한다(독립 리뷰 L2 — 옛 판 af57db1 은
    그때도 스냅샷을 지었다. 헤드라인도 그때는 없으니 두 절반이 갈릴 일도 없다). 조용하지
    않다 — 처음 한 번 경고한다(#12)."""
    global _FRED_RULES_FALLBACK
    try:
        from bot import market_overview as _mo
        return _mo
    except Exception as exc:                                  # noqa: BLE001
        if _FRED_RULES_FALLBACK is None:
            import types as _types
            log.warning("macro: market_overview 를 못 불러 스파크를 캐시 1시간·실패 기억 "
                        "없이 묻는다: %s: %s", type(exc).__name__, exc)
            _FRED_RULES_FALLBACK = _types.SimpleNamespace(
                _fred_ttl_h=lambda _sid: 1.0, _fred_fail={},
                _fred_recently_failed=lambda _key: False)
        return _FRED_RULES_FALLBACK


def _fred_spark_write(cache_file: Path, doc: dict, series_id: str) -> None:
    """사본을 통째로 갈아 끼운다 — 다른 프로세스(봇·대시보드)가 쓰다 만 파일을 읽지 않게(#379).

    이름에 pid·스레드를 싣는다 — 대시보드는 요청마다 스레드라 같은 프로세스의 두 재생성이
    같은 사본을 동시에 쓸 수 있고(스레드만이면 다른 **프로세스**의 같은 id 와 겹친다 — 주
    스레드 id 는 프로세스가 달라도 같을 수 있다). 쓰기 전에 **어제 이전 사본**을 지운다 —
    날짜 키라 다시 안 읽히는데 계열마다 하루 한 벌씩 쌓였다(독립 리뷰 L6 · `fred_client` 의
    hist 캐시와 같은 처방). 다른 프로세스의 쓰다 만 임시파일(`.tmp`)은 안 건드린다."""
    tmp = cache_file.with_name(
        f"{cache_file.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        stem = cache_file.name.rsplit("_", 1)[0]              # {sid}_{freq}{N}
        for old in cache_file.parent.glob(f"{stem}_*.json"):
            if old != cache_file:
                try:
                    old.unlink()
                except OSError:
                    pass
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        os.replace(tmp, cache_file)
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        log.warning("macro: FRED %s 스파크 캐시를 못 썼다: %s", series_id, exc)


def _fred_monthly(series_id: str, months: int = _SPARK_N, *,
                  until: str = "", eop: bool = False) -> _SparkVals:
    """FRED observations, oldest→newest, last `months` values(+ 그 관측일). 분기 series 는
    frequency=q(monthly 요청 시 FRED 400).

    헤드라인(`market_overview._fred_fetch_series`)과 **같은 캐시 규약**이다(2차 리뷰 L6):
    TTL(`market_overview._fred_ttl_h` — 같은 함수) 안이면 사본을 주고, 지났으면 다시 묻고,
    실패·빈 답이면 **같은 날 옛 사본**을 주며 그 계열을 10분 동안 다시 묻지 않는다(같은
    `_fred_fail`, 키 = 캐시 파일 경로). 옛 판은 캐시가 없어 30초 재생성마다 FRED 카드 9장을
    전부 새로 물었고(정상일 때 시리즈당 시간 120회), FRED 가 막히면 재생성마다 12초 × 9 를
    줄지어 기다렸다.

    ⚠️ TTL 이 같아도 두 절반이 **같은 재생성에서 함께 넘어가지는 않는다**(독립 리뷰 M2 — 옛
    독스트링이 그렇게 적었다). 두 사본의 나이는 따로 돈다(다른 프로세스가 헤드라인 파일만 새로
    받는다) — 그리고 한쪽만 계속 실패하면 같은 날 사본이 날짜가 바뀔 때까지 산다. 그래서
    `until`(같은 주기의 헤드라인 관측일, `_spark_until`)을 받으면 그 기간과 **맞춘다**: 사본이
    헤드라인보다 낡았으면 TTL 안이어도 다시 묻고, 그래도 못 닿으면 비운다(`_fred_spark_use`).
    못 보는 축(#274): 일별·주간 계열은 대조하지 않는다(헤드라인=일별 스팟·스파크=월평균)."""
    # ⚠️ `os.getenv` 로 직접 읽으면 `load_dotenv()` 를 부르는 봇 엔트리포인트
    # 밖(진단 스크립트·크론)에서 **키가 있는데도 빈 리스트**를 준다 —
    # 스파크라인만 조용히 사라진다(실수 #23). 공용 헬퍼로 통일.
    from bot.env_keys import env_key as _env_key
    api_key = _env_key("FRED_API_KEY")
    if not api_key:
        return _SparkVals()
    rules = _fred_cache_rules()
    freq = "q" if series_id in _FRED_QUARTERLY else "m"
    # `eop=True` = **월말값**(`aggregation_method=eop`) — 한·미 금리 차트 전용이다. 같은 차트의
    # ECOS 계열(`_monthly_buckets` = 그 달 마지막 값)과 정의를 맞춰야 금리차가 한 정의의 차가
    # 된다(2026-11-11 "그래프 스케일이 좀 이상한데" — 차트 끝 미 5.16 vs 카드 4.98, #33·#34).
    # 카드의 12개월 스파크는 **월평균**(FRED 기본)이다 — 사용자 2026-11-12 "예전방식으로
    # 월평균으로 되돌려줘". 두 정의는 사본 이름이 달라 섞이지 않는다(#61).
    eop = bool(eop) and freq == "m"
    cache_file = _fred_spark_cache_file(series_id, freq + ("e" if eop else ""), months)
    fresh, stale = _fred_spark_cache_read(cache_file, rules._fred_ttl_h(series_id))
    if fresh is not None and not _spark_reaches(fresh, until):
        # TTL 안이지만 헤드라인이 **더 새 기간**을 말한다 — 다시 묻고, 못 받으면 이 사본을
        # '같은 날 옛 사본' 으로 다룬다(독립 리뷰 M2).
        fresh, stale = None, fresh
    if fresh is not None:
        return _fred_spark_use(fresh, until)
    fail_key = str(cache_file)
    if rules._fred_recently_failed(fail_key):
        return _fred_spark_use(stale, until)    # 10분 안에 실패했다 — 다시 묻지 않는다
    try:
        r = requests.get(
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "series_id": series_id,
                "api_key": api_key,
                "file_type": "json",
                "sort_order": "desc",
                "limit": months * 2,
                "frequency": freq,
                **({"aggregation_method": "eop"} if eop else {}),
            },
            timeout=12,
        )
        r.raise_for_status()
        obs = r.json().get("observations") or []
    except Exception as exc:
        rules._fred_fail[fail_key] = time.monotonic()
        # 예외 문구의 `api_key=` 는 `bot.env_keys` 레코드 팩토리가 가린다(#416)
        log.warning("macro: FRED %s monthly failed: %s%s", series_id, exc,
                    _stale_note(stale, until))
        return _fred_spark_use(stale, until)
    vals: list[float] = []
    dates: list[str] = []
    for o in obs:
        v = o.get("value", "")
        d = str(o.get("date") or "")
        if not v or v == "." or not d:
            continue
        try:
            vals.append(float(v))
        except ValueError:
            continue
        dates.append(d)
        if len(vals) >= months:
            break
    if not vals:
        # 빈 답은 굽지 않고(#280) 30초마다 다시 묻지도 않는다 — 옛 판은 여기서 한 줄도 안
        # 남기고 빈 스파크를 줬다(#12).
        rules._fred_fail[fail_key] = time.monotonic()
        log.warning("macro: FRED %s monthly 빈 답(관측 %d행 중 값 0)%s", series_id, len(obs),
                    _stale_note(stale, until))
        return _fred_spark_use(stale, until)
    # ⚠️ 창의 **관측일**을 함께 남긴다. 카드가 "12개월 전" 이라고
    # 적어 왔는데 이 창은 **최근 N개 관측**이라 실제로는 N−1개월 전이다
    # (2026-08-20 실측: 근원PCE 카드 '12개월 전 126.43' 은 11개월 전 값이라
    # 글로벌 스냅샷의 YoY 3.29% 와 계산이 안 맞았다). 라벨을 날짜로 바꿔
    # 검산 가능하게 한다 — vol_history 와 같은 처방(#29). 창 끝은 헤드라인과 맞추는 데 쓴다.
    doc = {"cv": _FRED_SPARK_CACHE_VER, "vals": list(reversed(vals)),
           "dates": list(reversed(dates))}
    if (len(vals) < months and stale and len(stale["vals"]) > len(vals)
            and stale["dates"][-1] >= doc["dates"][-1]):
        # **짧은 답**(원천이 창을 다 못 줬다) — 같은 날 더 긴 사본이 같은 기간까지 닿으면 그걸
        # 지키고 덮지 않는다(#280 부분을 완전본으로 굽지 않는다 · 독립 리뷰 L1). 30초마다 다시
        # 묻지도 않는다. 더 긴 사본이 없거나 낡았으면 짧은 답이 가장 새 사실이라 그대로 쓴다
        # (칩은 그린 점 수에서 센다 — `_build`).
        rules._fred_fail[fail_key] = time.monotonic()
        log.warning("macro: FRED %s monthly 짧은 답(%d/%d점) — 같은 날 더 긴 사본을 준다",
                    series_id, len(vals), months)
        return _fred_spark_use(stale, until)
    rules._fred_fail.pop(fail_key, None)
    _fred_spark_write(cache_file, doc, series_id)
    if not _spark_reaches(doc, until):
        # 방금 받은 스파크도 헤드라인보다 한 기간 뒤다(같은 원천이라 드물다) — 두 기간을 섞지
        # 않으려 비우고, 10분 동안 다시 묻지 않는다(30초마다 묻지 않게, #303).
        rules._fred_fail[fail_key] = time.monotonic()
        log.warning("macro: FRED %s 스파크 창 끝 %s 가 헤드라인 %s 보다 이르다 — 두 기간을 "
                    "섞지 않으려 스파크를 비운다", series_id, doc["dates"][-1], until)
    return _fred_spark_use(doc, until)


def _fred_start_label(start: str, quarterly: bool = False) -> str:
    """FRED 스파크 창의 첫 관측(`_SparkVals.start`) → 카드의 '… 대비' 라벨(순수). 분기 계열은
    'YYYY Qn'(첫날 날짜를 월로 자르면 '2023-07' 이 된다, 실수 #415)."""
    start = start or ""
    return _fmt_asof(_as_quarter(start)) if quarterly else start[:7]


# ── yfinance monthly batch ──────────────────────────────────────────
def drop_reason(src: str, sid: str, *, naver_mapped: bool, fred_why: str = "") -> str:
    """값이 없어 카드가 빠질 때의 **갈래**(순수).

    '없음' 만 말하는 진단은 추측을 부른다(#82) — 처방이 갈래마다 다르다.
    네이버 미매핑 카드는 yf 배치 하나에 전적으로 의존하므로 **달러인덱스가
    대조군**이다(#143): 둘 다 빠졌으면 배치 전체가 빈 것이고, 이 카드만
    빠졌으면 그 심볼의 응답이 없는 것이다.
    """
    if src == "fred":
        # 갈래(키 없음·키 거부·한도·서버 오류·연결 실패)를 같이 — 처방이 다르다(#82, 2026-10-22)
        return "FRED 관측을 못 받았습니다" + (f": {fred_why}" if fred_why else "")
    if src == "ecos":
        return "ECOS 관측을 못 받았습니다"
    if src == "customs":
        return "관세청·ECOS 관측을 둘 다 못 받았습니다"
    if naver_mapped:
        return "네이버 값·히스토리를 둘 다 못 받았습니다"
    return (f"네이버 매핑이 없어 yfinance 월간 배치에만 의존하는데 그 배치가 "
            f"{sid} 를 안 줬습니다 — 같은 경로인 달러인덱스(DX-Y.NYB)도 함께 "
            f"빠졌으면 배치 전체 실패, 이 카드만 빠졌으면 심볼 응답 문제입니다")


def _naver_hist_why(sid: str) -> str:
    """매크로 sid 의 네이버 이력이 왜 비었나(사람 문장, 모르면 "")."""
    kind, code = _MACRO_NAVER.get(sid, ("", ""))
    try:
        from bot import naver_marketindex as _nm
        if kind == "com":
            return _nm.commodity_hist_why(code)
        if kind == "idx":
            return _nm.hist_why(f"idx:{code}")
    except Exception:                                          # noqa: BLE001
        return ""
    return ""


# 네이버 이력·야후 일봉이 둘 다 빌 때의 마지막 예비 원천(사용자 2026-12-21). FRED 가
# 같은 지수를 일별로 공식 제공하는 것만 — 필라델피아 반도체(SOX)는 FRED 에 없다.
_FRED_DAILY_FALLBACK = {"^GSPC": "SP500", "^IXIC": "NASDAQCOM", "^VIX": "VIXCLS"}


def _fred_daily_fallback(sid: str) -> list:
    """[(date, value)] 오름차순 일별 — 매핑이 없거나 못 받으면 [].

    `fred_client.fetch_history` 를 **기본 시작일 그대로** 부른다 — 그 캐시는 시리즈·날짜
    단위라 유동성 보드(VIXCLS, 2018~)와 같은 파일을 쓴다. 짧은 시작일로 먼저 구우면
    보드가 그날 잘린 이력을 받는다."""
    fid = _FRED_DAILY_FALLBACK.get(sid)
    if not fid:
        return []
    try:
        from bot import fred_client
        return list(fred_client.fetch_history(fid) or [])
    except Exception as exc:                                   # noqa: BLE001
        log.warning("macro: FRED %s 예비 이력 실패: %s", fid, exc)
        return []


def spark_missing_note(missing: list) -> str:
    """값은 그렸지만 1개월 차트·비교를 못 그린 카드 — 화면이 사유와 함께 말한다.

    네이버 이력과 야후 일봉이 **둘 다** 빈 카드만 온다(하나라도 오면 그린다).
    같은 사유는 묶는다(13장이 같은 HTTP 404 면 한 번만 적는다).
    """
    if not missing:
        return ""
    names = ", ".join(str(m.get("label") or m.get("key") or "?") for m in missing)
    whys: dict[str, int] = {}
    for m in missing:
        w = str(m.get("why") or "사유 미상")
        whys[w] = whys.get(w, 0) + 1
    why = " · ".join(f"{w}({n}장)" if len(whys) > 1 else w for w, n in whys.items())
    n_fred = sum(1 for m in missing if m.get("fred"))
    tail = ("야후 일봉·FRED 일별도 비어 있음" if n_fred == len(missing)
            else "야후 일봉도 비어 있음" + (f"(FRED 예비가 있는 {n_fred}장은 FRED 도 비어 있음)"
                                          if n_fred else ""))
    return (f"1개월 차트·비교를 못 그린 카드 {len(missing)}장: {names} — "
            f"네이버 이력 {why}, {tail}")


def dropped_note(dropped: list) -> str:
    """빠진 카드를 화면이 말할 한 줄(순수). 없으면 빈 문자열.

    2026-09-11 팔라듐이 `if value is None: continue` 에서 **조용히** 사라져
    사용자가 "카드가 하나 빠진걸 보니" 라고 물어야 했다. 카드를 안 그리는 것은
    그대로 두되(장애 때 깨진 카드로 화면을 채우지 않는다) **빠졌다는 사실과
    사유는 말한다**(#43 침묵이 최악 · #52 조용한 것과 죽은 것).
    """
    if not dropped:
        return ""
    _all = [str(d.get("label") or d.get("key") or "?") for d in dropped]
    # ⚠️ 장애 때는 40장이 한꺼번에 빠진다 — 전부 나열하면 카드보다 각주가 길다.
    # 자르되 **잘랐다고 말한다**(#45 나열 합 ≠ 총계).
    _SHOW = 6
    names = " · ".join(_all[:_SHOW]) + (f" 외 {len(_all) - _SHOW}장"
                                        if len(_all) > _SHOW else "")
    why = ""
    whys = [str(d.get("why") or "") for d in dropped if d.get("why")]
    if whys and len(set(whys)) == 1:
        why = f" — {whys[0]}"
    elif whys:
        # 갈래가 여럿이면 가장 많은 갈래를 장 수와 함께 — 옛 판은 아무 사유도 안 적었다
        # (2026-10-22: FRED 키·장애 사유가 다른 원천의 빈 카드 하나에 묻혔다, #82·#45).
        from collections import Counter
        (top, n), = Counter(whys).most_common(1)
        rest = len(set(whys)) - 1
        why = f" — {n}장: {top} (그 밖 사유 {rest}갈래)"
    return f"값을 못 받아 {len(dropped)}장을 뺐습니다: {names}{why}"


def _batch_cache_hit(_cached, name: str, tickers: list[str], ttl: int):
    """캐시가 **요청한 티커를 다 갖고 있을 때만** 히트로 본다(순수-ish).

    파일명만으로 키를 잡으면 카드 목록에 티커를 더해도 TTL 이 끝날 때까지 옛
    dict 가 그대로 반환돼 **새 카드가 조용히 사라진다** — 2026-09-11 팔라듐
    (PA=F)을 더한 배포가 정확히 그랬다(`macro_yf_monthly.json` 에 DX-Y.NYB 만
    있었고 `if isinstance(c, dict) and c: return c` 가 조기 반환했다).
    #18·#21b·#95·#124·#198·#216·#233 에 이은 같은 병이고, 손으로 버전을 올리는
    방식은 이 레포에서 다섯 번 졌다 — 규율이 아니라 **요청 집합으로 판정**한다
    (#119 규율로 기억할 일을 구조로).
    """
    if not _cached:
        return None
    c = _cached(name, ttl=ttl)
    if isinstance(c, dict) and c and all(t in c for t in tickers):
        return c
    return None


def _batch_cache_fill(out: dict, tickers: list[str]) -> dict:
    """요청했는데 **안 온 티커도 빈 값으로** 기록한다(순수).

    ⚠️ `_batch_cache_hit` 이 '요청한 티커가 다 있나' 로 판정하는데, 저장은
    **값이 온 것만** 했다. 그러면 영구히 안 오는 심볼 하나(= 팔라듐이 딱 그
    경우일 수 있다)가 캐시를 **영원한 미스**로 만들어, 30초 스냅샷 재생성마다
    `yf.download` 가 나간다 — 이 캐시가 막으려던 그 60배 트래픽이다(독립 리뷰
    2026-09-12). '물어봤는데 안 왔다' 도 TTL 동안 기억할 사실이다.
    """
    return {t: list(out.get(t) or []) for t in tickers}


def _yf_close(df, tk):
    """yfinance 프레임에서 티커 종가 Series — 컬럼 모양 무관(순수·graceful).

    ⚠️ `yf.download` 는 **단일 티커여도** MultiIndex 컬럼(Price, Ticker)을 준다
    (`multi_level_index=True` 가 기본). 옛 코드는 `len(tickers) > 1` 로 모양을
    판단해 단일 티커일 때 `df["Close"]`(DataFrame)를 Series 로 착각했고,
    `.tolist()` 가 없어 AttributeError → except 로 빨려 들어가 **빈 결과**가 됐다.
    네이버로 안 가는 yf 티커가 달러인덱스(DX-Y.NYB) 하나뿐이라 이 분기가 정확히
    단일 티커로 돌았고, 그래서 DXY 카드가 계속 안 떴다(사용자 2026-08-01)."""
    try:
        if getattr(df.columns, "nlevels", 1) > 1:
            lv0 = df.columns.get_level_values(0)
            if "Close" in lv0:                 # (Price, Ticker) — download 기본
                sub = df["Close"]
                if tk in getattr(sub, "columns", []):
                    return sub[tk].dropna()
                # ⚠️ 옛 폴백은 `sub.iloc[:, 0]` 로 **첫 컬럼**을 돌려줬다. yf 전용
                # 티커가 달러인덱스 하나뿐일 때만 우연히 안전했고, 팔라듐(PA=F)이
                # 더해져 둘이 되자 PA=F 컬럼이 빠진 응답에서 **달러인덱스 종가가
                # 팔라듐 카드에 앉는다** — 사라지는 것보다 나쁜 '조용히 틀린 카드'
                # 다(#46 원본 식별자를 자체 추정으로 대체 금지 · #33).
                # 요청한 티커가 없으면 **없는 것**이다.
                if getattr(sub, "ndim", 1) > 1:
                    return None
                return sub.dropna()
            if tk in lv0:                      # (Ticker, Price) — group_by="ticker"
                return df[tk]["Close"].dropna()
            return None
        return df["Close"].dropna()            # flat 컬럼
    except Exception:
        return None


def _yf_monthly_batch(tickers: list[str]) -> dict[str, list[float]]:
    """Batch monthly close (13mo) for all tickers → {ticker: [floats]}.

    ⚠️ 차트 전용 1h 캐시 (사용자 2026-06-14 '매크로 차트 또 날아감'): 값은
    네이버(30초)인데 차트 download 를 매 30초 snapshot 재생성마다 돌리면 22종목
    yf.download 가 yahoo IP rate-limit 을 유발 → 차트가 throttle 로 빔. 12개월
    월간 라인은 1h 묵어도 무해 → download 트래픽 60배↓. 실패 시 스테일 폴백."""
    out: dict[str, list[float]] = {}
    if not tickers:
        return out
    try:
        from bot.finviz_client import _cache_write, _cached
    except Exception:
        _cache_write = _cached = None
    _hit = _batch_cache_hit(_cached, "macro_yf_monthly.json", tickers, 3600)
    if _hit is not None:
        return _hit
    try:
        import yfinance as yf
        df = yf.download(
            " ".join(tickers),
            period="14mo",
            interval="1mo",
            progress=False,
            threads=True,
            timeout=20,
        )
        if df is None or df.empty:
            return _cached("macro_yf_monthly.json", ttl=86400) or out if _cached else out
        for tk in tickers:
            try:
                closes = _yf_close(df, tk)     # 컬럼 모양 무관(단일 티커 MultiIndex 포함)
                if closes is None or not len(closes):
                    continue
                vals = [round(float(c), 4) for c in closes.tolist()][-_SPARK_N:]
                if vals:
                    out[tk] = vals
            except Exception:
                continue
    except Exception as exc:
        log.warning("macro: yf monthly batch failed: %s", exc)
        return _cached("macro_yf_monthly.json", ttl=86400) or out if _cached else out
    if out and _cache_write:
        try:
            _cache_write("macro_yf_monthly.json", _batch_cache_fill(out, tickers))
        except Exception:
            pass
    return out


def _yf_daily_1mo_batch(tickers: list[str]) -> dict[str, list[float]]:
    """Batch ~1개월 일봉 종가 → {ticker: [floats]} (카드 스파크라인 라인용).

    사용자 2026-06-10: 카드 미니 차트의 '라인'도 12개월이 아니라 최근 1개월
    이어야 색(1개월 방향)과 일치. 큰 차트(spark_cache)는 월간 그대로 유지."""
    out: dict[str, list[float]] = {}
    if not tickers:
        return out
    # 차트 전용 1h 캐시 (위 _yf_monthly_batch 와 동일 사유 — 1분 download 폭주 차단).
    try:
        from bot.finviz_client import _cache_write, _cached
    except Exception:
        _cache_write = _cached = None
    _hit = _batch_cache_hit(_cached, "macro_yf_daily1mo.json", tickers, 3600)
    if _hit is not None:
        return _hit
    import yfinance as yf
    try:
        df = yf.download(
            " ".join(tickers), period="1mo", interval="1d",
            progress=False, threads=True, timeout=20,
        )
        if df is not None and not df.empty:
            for tk in tickers:
                try:
                    closes = _yf_close(df, tk)   # 위 _yf_monthly_batch 와 동일 사유
                    if closes is None or not len(closes):
                        continue
                    vals = [round(float(c), 4) for c in closes.tolist()]
                    if vals:
                        out[tk] = vals
                except Exception:
                    continue
    except Exception as exc:
        log.warning("macro: yf daily 1mo batch failed: %s", exc)
        return _cached("macro_yf_daily1mo.json", ttl=86400) or out if _cached else out
    if out and _cache_write:
        try:
            _cache_write("macro_yf_daily1mo.json", _batch_cache_fill(out, tickers))
        except Exception:
            pass
    return out


def _spark_dir(series: list, baseline_idx: int) -> int:
    """1개월 방향 +1/-1/0 — series[-1] vs series[baseline_idx], 1% 데드밴드."""
    s = [v for v in (series or []) if v is not None]
    if len(s) < 2:
        return 0
    try:
        delta = s[-1] - s[baseline_idx]
    except IndexError:
        return 0
    rng = (max(s) - min(s)) or 1.0
    if abs(delta) < rng * 0.01:
        return 0
    return 1 if delta > 0 else -1


def _yf_daily_change(tickers: list[str]) -> dict[str, dict]:
    """{ticker: {value, change}} — '오늘' 값 기준.

    ⚠️ 일봉 iloc[-1]은 확정된 마지막 일봉이라 아시아 지수가 하루 늦게 나옴
    (Yahoo 일봉 갱신 지연). → fast_info(last_price+previous_close, 견적 기반)
    를 1차로 써 오늘 값+오늘 등락을 잡고, 실패 종목만 일봉 폴백."""
    out: dict[str, dict] = {}
    if not tickers:
        return out
    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor

    # 1) 일봉 폴백
    daily: dict[str, dict] = {}
    try:
        df = yf.download(" ".join(tickers), period="5d", progress=False,
                         threads=True, timeout=20)
        if df is not None and not df.empty:
            for tk in tickers:
                try:
                    closes = _yf_close(df, tk)   # 위 두 배치와 동일 사유(컬럼 모양)
                    if closes is not None and len(closes) >= 1:
                        cur = float(closes.iloc[-1])
                        prev = float(closes.iloc[-2]) if len(closes) >= 2 else cur
                        daily[tk] = {"value": cur, "change": cur - prev}
                except Exception:
                    continue
    except Exception as exc:
        log.warning("macro: yf daily batch failed: %s", exc)

    # 2) fast_info live — 오늘 값 + 오늘 등락
    def _live(tk: str):
        try:
            fi = yf.Ticker(tk).fast_info
            lp = getattr(fi, "last_price", None)
            pc = getattr(fi, "previous_close", None)
            if lp is not None and pc is not None:
                return tk, {"value": float(lp), "change": float(lp) - float(pc)}
        except Exception:
            pass
        return tk, None

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for tk, v in pool.map(_live, tickers):
                if v:
                    out[tk] = v
    except Exception as exc:
        log.warning("macro: fast_info live failed: %s", exc)

    # 3) 폴백 채우기 (fast_info 없는 종목)
    for tk in tickers:
        if tk not in out and tk in daily:
            out[tk] = daily[tk]
    return out


# 실시간 가격 카드가 얼마나 안 갱신되면 '지연'인가 — **그 값을 채우는 캐시의
# 갱신 주기에서** 정한다. 네이버 값 풀은 TTL 30초(페이지도 30초 주기)라 정상
# 나이가 1분 이내지만, yf 월간 배치는 TTL 1시간이라 같은 문턱을 쓰면 한 시간 중
# 45분이 '지연'으로 뜬다(독립 리뷰 실측 DXY 40분 → stale). 늘 뜨는 배지는
# 아무것도 안 재는 것과 같다(#25·#260) — 문턱은 주기의 배수로 잡는다.
_LIVE_STALE_SEC = 900.0            # 네이버 값 풀(TTL 30초 · 재생성 5분) — 세 사이클
_LIVE_STALE_YFBATCH_SEC = 10800.0  # yf 배치(월간·일봉 둘 다 TTL 1시간) — 3주기
_LIVE_STALE_YFM_SEC = _LIVE_STALE_YFBATCH_SEC   # 옛 이름(호출부 보존)


def live_asof(age_sec: float | None, now: Optional[datetime] = None,
              stale_after: float = _LIVE_STALE_SEC) -> tuple[str, bool, Optional[int]]:
    """(라벨, 지연인가, 경과 분) — 실시간 가격 카드의 **값 수집 시각**. 순수.

    ⚠️ 우리가 잰 것은 **우리가 원천에서 값을 받아온 시각**이지 거래소가 그
    가격을 찍은 시각이 아니다 — 라벨도 '수집'이라고만 말한다(#165 재지 않은
    귀속을 단정하지 말 것). 그래서 화면 접두사도 '기준' 이 아니라 '값 수집'.

    모르면 ("", False, None) — 판정 불가는 정상이 아니라 판정 불가다(#54).
    """
    if age_sec is None or age_sec < 0:
        return "", False, None
    t = (now or (datetime.utcnow() + timedelta(hours=9)))    # KST
    got = t - timedelta(seconds=age_sec)
    label = (got.strftime("%H:%M") if got.date() == t.date()
             else got.strftime("%m-%d %H:%M"))
    return label, age_sec > stale_after, int(age_sec // 60)


# 값 출처 태그 → (화면 라벨, 나이를 잴 캐시 파일). **한 표에서** 파생시킨다 —
# 두 곳에 나눠 적으면 새 태그가 한쪽에만 실려 라벨은 있는데 나이는 못 재는
# (또는 그 반대) 카드가 조용히 생긴다(#24 열거가 갈라진다 · #38).
# ⚠️ 월간과 일봉은 **다른 파일**이다. 섞으면 `live_age_why` 가 '히스토리
# 폴백' 이라는 틀린 사유를 지어낸다(#292 틀린 라벨은 없느니만 못하다).
_VAL_TAG_INFO: dict[str, tuple[str, str]] = {
    "yfm": ("yf 월간", "macro_yf_monthly.json"),
    "yfd": ("yf 일봉", "macro_yf_daily1mo.json"),
}


def _value_age_sec(tag: str, rec: dict | None = None) -> tuple[float | None, float]:
    """(나이 초, 지연 문턱) — 값이 실제로 온 그 캐시를 잰다. tag 는 값을
    **채운 그 경로**다(분기 이름이 아니라 값의 출처로 정한다, #35).

    나이를 못 재면 (None, 문턱) — 판정 불가는 통과가 아니다(#54).
    """
    try:
        if tag.startswith("nv:"):
            from bot.naver_marketindex import value_age_sec
            return value_age_sec(tag[3:], rec), _LIVE_STALE_SEC
        _info = _VAL_TAG_INFO.get(tag)
        if _info:
            from bot.finviz_client import cache_age_sec
            return cache_age_sec(_info[1]), _LIVE_STALE_YFBATCH_SEC
    except Exception as exc:                                 # noqa: BLE001
        # silent-fail 금지(#12) — 조용히 None 을 내면 감사가 '히스토리
        # 폴백' 이라는 **틀린 사유**를 지어낸다(#292 틀린 라벨은 없느니만 못하다).
        log.warning("macro: 값 나이 측정 실패(tag=%s): %s", tag, exc)
    return None, _LIVE_STALE_SEC


def value_src_label(tag: str) -> str:
    """값이 **어느 원천**에서 왔나 — 카드가 수집 시각 옆에 밝힌다(규칙 10b).

    같은 줄에 나란히 놓인 형제 카드들의 '값 수집' 시각이 서로 다른 이유는
    원천이 다르기 때문이다(네이버 값 풀 TTL 30초 vs yf 배치 TTL 1시간).
    라벨이 없으면 사용자는 그걸 고장으로 읽는다 — 실제로 팔라듐을 두고
    "리프레시되는 시간도 다르고" 라는 질문을 받았다(실수 #367 · #34·#43).
    """
    if tag.startswith("nv:"):
        return "네이버"
    if tag == "hist":
        return "네이버 히스토리"
    return (_VAL_TAG_INFO.get(tag) or ("",))[0]


def live_age_why(tag: str) -> str:
    """나이를 못 잰 이유 — 갈래를 이름으로(#82). 잰 경우엔 빈 문자열."""
    if tag == "hist":
        return "값이 네이버 히스토리 폴백에서 왔다(그 경로는 나이 미측정)"
    if not tag:
        return "값 출처가 기록되지 않았다"
    return "캐시 나이 측정 실패 — 로그 확인"


def _fmt_asof(raw: str, full: bool = False) -> str:
    """헤드라인 값의 기준 기간 라벨(사용자 2026-06-24). ECOS/FRED 관측 기간을
    사람이 읽는 '기준월' 로: YYYYMM→'YYYY-MM', YYYYQn→'YYYY Qn'(분기 GDP),
    YYYY-MM-DD(FRED)→'YYYY-MM'. 실시간 가격 카드(raw='')는 '' → 라벨 미표시.

    full=True(일별 갱신 카드 전용, 사용자 2026-08-02) — 월로 자르지 않고
    정확한 날짜를 보여준다. 국채금리 같은 일별 series는 '2026-07' 보다
    '2026-07-31' 이 더 정확하고, 월 잘림이 없어야 _asof_lag_days 의 날짜
    표시와도 짝이 맞는다."""
    s = (raw or "").strip()
    if not s:
        return ""
    if len(s) == 6 and s[4] in ("Q", "q"):      # ECOS 분기 (2026Q1)
        return f"{s[:4]} {s[4:].upper()}"
    if len(s) == 6 and s.isdigit():             # ECOS 월 (202604)
        return f"{s[:4]}-{s[4:]}"
    if full and len(s) == 8 and s.isdigit():    # ECOS 일별 (20260731) → 그대로
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if len(s) >= 7 and s[4] == "-":             # FRED 관측일 (2026-04-01)
        return s if full else s[:7]
    return s


def _asof_lag_months(raw: str, today: Optional[date] = None) -> Optional[int]:
    """기준월이 **오늘 기준 몇 개월 전**인지 (KST 기준 date 주입 가능·순수).

    "8월인데 왜 6월 숫자냐"(사용자 2026-08-01) — 원천 통계 공표 지연이라 정상인데
    화면만 봐선 정상 지연인지 갱신이 막힌 건지 알 수 없었다. 경과 개월을 함께
    찍어 평소 지연폭을 벗어나면 바로 눈에 띄게 한다. 분기(YYYYQn)는 분기 말월
    기준. 판별 불가/실시간 카드는 None."""
    s = (raw or "").strip()
    if not s:
        return None
    try:
        if len(s) == 6 and s[4] in ("Q", "q"):          # 2026Q1 → 분기 말월(3월)
            y, q = int(s[:4]), int(s[5])
            m = q * 3
        elif len(s) == 6 and s.isdigit():               # 202604
            y, m = int(s[:4]), int(s[4:])
        elif len(s) >= 7 and s[4] == "-":               # 2026-04(-01)
            y, m = int(s[:4]), int(s[5:7])
        else:
            return None
        if not (1 <= m <= 12):
            return None
    except (ValueError, IndexError):
        return None
    t = today or (datetime.utcnow() + timedelta(hours=9)).date()   # KST
    lag = (t.year - y) * 12 + (t.month - m)
    return lag if lag >= 0 else 0


# 일별(영업일) 갱신 카드 — 캘린더월 경계로 lag 를 재면 금요일 관측치를 주말
# 지나 월요일에 봐도 '1개월 전'으로 잘못 뜬다(실측 2026-08-02, 사용자 스크린샷:
# 08-02 에 07-31 국채금리를 보고 "1개월 전"). 한국 국고채(kr_3y/kr_10y/kr_rate)
# 가 이 misleading 배지 없이 '기준 20260731'만 보인 건 의도된 설계가 아니라
# ECOS 8자리(YYYYMMDD) 포맷을 _asof_lag_months 가 못 읽어 조용히 None 을
# 반환한 우연이었다(진짜로 지연되면 아무 경고도 못 냄 — 이것도 버그).
# 두 문제를 여기서 함께 고친다: 이 키들은 날짜 단위로 재서, 정상 지연폭
# (주말·짧은 공휴일) 이내면 배지를 아예 안 띄우고(="현재 기준" — 사용자
# 2026-08-02), 정말 갱신이 막힌 경우만 'N일 전'으로 경고한다.
_DAILY_CADENCE_KEYS = {"us_2y", "us_10y", "us_10y2y", "us_hy",
                        "kr_rate", "kr_3y", "kr_10y"}
_DAILY_STALE_DAYS = 5   # 주말(2) + 짧은 공휴일 정도는 정상, 그 이상만 경고


def _asof_lag_days(raw: str, today: Optional[date] = None) -> Optional[int]:
    """일 단위 경과일 — 'YYYY-MM-DD'(FRED) 또는 'YYYYMMDD'(ECOS 일별)만
    대상. 월간/분기 포맷(YYYYMM/YYYYQn)은 None(그쪽은 _asof_lag_months 소관)."""
    s = (raw or "").strip()
    try:
        if len(s) >= 10 and s[4] == "-":            # 2026-07-31
            y, m, d = int(s[:4]), int(s[5:7]), int(s[8:10])
        elif len(s) == 8 and s.isdigit():            # 20260731
            y, m, d = int(s[:4]), int(s[4:6]), int(s[6:8])
        else:
            return None
        obs = date(y, m, d)
    except (ValueError, IndexError):
        return None
    t = today or (datetime.utcnow() + timedelta(hours=9)).date()   # KST
    lag = (t - obs).days
    return lag if lag >= 0 else 0


# ── ECOS monthly downsample ─────────────────────────────────────────
def _ecos_series(key: str) -> list[tuple[str, float]]:
    try:
        from bot.bok_ecos_client import fetch_series_points
        return fetch_series_points(key)
    except Exception as exc:
        log.info("macro: ECOS series %s failed: %s", key, exc)
        return []


def _customs_series(key: str) -> dict:
    """한국 수출·수입 카드 계열 — 관세청 → (ECOS 대조) → 실패면 ECOS **통째** 폴백.
    화면과 감사(`macro_staleness_audit`)가 같은 함수를 부른다(#35·#176).
    → `customs_trade_client.card_series` 의 dict(points·src·why·detail)."""
    try:
        from bot.customs_trade_client import card_series
        # ECOS 는 **다른 ECOS 카드와 같은 경로**(`_ecos_series`)로 — 대조·폴백이 따로
        # 받으면 한 화면에서 ECOS 값이 두 벌이 된다(#38). 늦게 묶어 갈아끼울 수 있게.
        return card_series(key, ecos=lambda k: _ecos_series(k))
    except Exception as exc:                       # noqa: BLE001
        log.warning("macro: 관세청 계열 %s 실패: %s", key, exc)
        pts = _ecos_series(key)
        # ECOS 도 비었으면 'ECOS 로 그렸다' 가 거짓이다 — 원천 칸을 비운다(card_series 와 같은 규약)
        # ⚠️ 원천 조회의 실패는 `card_series` 안에서 이미 갈래가 붙는다 — 여기까지 올라온 예외는
        # **우리 코드의 결함**이다. '조회 실패'(기다리면 풀림 ⚠️)로 적으면 감사가 고칠 것을
        # 기다리라고 한다(리뷰 L6 · #82·#260 을 거꾸로).
        return {"points": pts, "src": "ECOS" if pts else "", "why": "내부 오류",
                "detail": f"{type(exc).__name__}: {exc}"}


def _customs_note(cs: dict, today: Optional[date] = None) -> str:
    """카드 기준 줄 뒤에 붙일 원천 표기(순수) — 관세청이면 그렇다고, ECOS 로 폴백했으면
    **그 사실과 갈래**를(#43·#136 조용한 원천 교체 금지 · 규칙 10b).

    ⚠️ 관세청은 지난달분을 **익월 1일부터** 준다(2026-09-25 실측 — 진행 중인 달까지 누계로
    준다). 확정치는 익월 15일 전후라 그 전의 최신 값은 **잠정**이다 — 그걸 말하지 않으면 한
    달 빨리 보여 주는 대가로 잠정치를 확정치처럼 내건다(#34·#375). ECOS 는 확정치만 싣는다."""
    if cs.get("src") == "관세청":
        pts = cs.get("points") or []
        from bot.customs_trade_client import provisional
        # ⚠️ ECOS 와 겹치는 달이 없어 **단위를 못 잰 채** 그린 날은 그렇다고 적는다(리뷰 M1 —
        # 조용하면 단위가 바뀐 날 1000배 틀린 값이 '관세청' 딱지를 달고 뜬다, #54·#139).
        return (" · 관세청" + (" 잠정" if pts and provisional(pts[-1][0], today) else "")
                + (" · ECOS 대조 못 함" if "verified" in cs and cs.get("verified") is None
                   else ""))
    if cs.get("src") == "ECOS":
        return f" · ECOS(관세청 {cs.get('why') or '못 받음'})"
    return ""


def _cadence_stale(src: str, sid: str, raw: str) -> bool:
    """이 관측이 **통상 공표 일정보다 뒤처졌는지**(bot/macro_cadence 규약).

    경과 개월만 찍던 배지는 "경상수지 2개월 전"(정상)과 "수출 2개월 전"
    (지연)을 구분 못 했다 — 사용자 2026-08-18 "제때제때 잘 가져오는지".
    판정 불가는 False(배지 없음) — 감사 프로브가 '규약 없음'으로 따로 본다."""
    if src not in ("fred", "fred_yoy", "ecos", "customs") or not raw:
        return False
    try:
        from bot.macro_cadence import judge
        j = judge(sid, raw)
    except Exception as exc:                       # noqa: BLE001
        log.info("macro: cadence 판정 실패 %s: %s", sid, exc)
        return False
    return bool(j and j.get("stale"))


def _monthly_buckets(points: list[tuple[str, float]],
                     n: int = _SPARK_N) -> list[tuple[str, float]]:
    """점들 → [(기간, 그 기간의 마지막 값)] 최근 n개(오름차순). 기간 = TIME 앞 6자
    (YYYYMMDD·YYYYMM → YYYYMM, 분기 YYYYQn 은 그대로).

    ⚠️ 스파크라인과 카드의 **시작 기간 라벨**이 이 한 벌의 버킷을 써야 한다 — 따로 세면
    '2025-09 대비' 라고 적어 놓고 다른 달 값을 그린다(#38·#33)."""
    if not points:
        return []
    by_month: dict[str, float] = {}
    for t, v in points:
        # TIME like YYYYMMDD / YYYYMM / YYYYQn
        m = t[:6] if len(t) >= 6 else t
        by_month[m] = v  # points are sorted asc → last wins
    return [(m, by_month[m]) for m in sorted(by_month.keys())[-n:]]


# ── 네이버 현재값 매핑 (사용자 2026-06-14 '값 네이버 + 차트 유지') ──────────
# Macro 가격 카드의 '현재값'을 네이버에서(=카드 안 사라짐, 야후 멈춤 영향 0).
# 차트(스파크라인)는 네이버가 시계열 미제공 → yfinance history 그대로 유지.
# 미매핑 항목(곡물·돈육·커피·면화)은 네이버 코드 미확정 → yf 값 유지(폴백).
# kind: idx=worldstock/index · com=marketindex · coin=업비트 · fx=marketindex/exchange
_MACRO_NAVER = {
    "^GSPC": ("idx", ".INX"), "^IXIC": ("idx", ".IXIC"), "^VIX": ("idx", ".VIX"),
    "^SOX": ("idx", ".SOX"),     # 필라델피아 반도체 (사용자 2026-06-22, 옛 CCFI 대체)
    "CL=F": ("com", "CL"), "BZ=F": ("com", "BRN"), "NG=F": ("com", "NG"),
    "GC=F": ("com", "GC"), "SI=F": ("com", "SI"), "HG=F": ("com", "HG"),
    # VM probe 2026-06-14 확정 — 곡물·돈육·커피·면화·니켈 (marketindex metals/agri).
    # CCFI(중국 컨테이너 운임)=marketindex/transport — fetch_commodities 가 transport
    # 카테고리 포함(naver_marketindex _CATEGORIES), CARD_FUTURES nv:CCFI 와 동일 소스.
    # 백금 com 매핑 제거(사용자 2026-06-18). 스파크라인은 fetch_commodity_spark 가 transport
    # 히스토리 조회(없으면 값만, graceful) — 배포 후 화면 확인 권장.
    "ZC=F": ("com", "ZC"), "ZS=F": ("com", "ZS"),
    "ZW=F": ("com", "ZW"), "HE=F": ("com", "HE"),
    "CT=F": ("com", "CT"), "NI=F": ("com", "NI"),
    "BTC-USD": ("coin", "BTC"), "ETH-USD": ("coin", "ETH"), "SOL-USD": ("coin", "SOL"),
    "USDKRW=X": ("fx", "FX_USDKRW"),
}


# 네이버에 없는 둘 — 야후 일봉은 한 시간 묵으므로 트레이딩뷰 값을 먼저 쓴다(사용자 2027-01-01 "우선순위대로").
_MACRO_CME = {"PA=F": "PA", "DX-Y.NYB": "DXY"}


def _fetch_macro_naver_values(sids: list) -> dict:
    """{sid: {value, change}} — 매핑된 sid 의 현재값만 네이버에서. 소스별 1회 fetch,
    실패/미반환 sid 는 제외(호출부가 yf 값으로 폴백). 순수-ish(네트워크는 네이버 모듈)."""
    need = [(s, _MACRO_NAVER[s]) for s in sids if s in _MACRO_NAVER]
    out: dict = {}
    if any(s in _MACRO_CME for s in sids):
        try:
            from bot.cme_quotes import quotes
            got = quotes()
            out.update({s: {"value": r["close"], "change": r["change"], "_at": r.get("_at"), "src": r["src"]}
                        for s in sids if (r := got.get(_MACRO_CME.get(s, "")))})
        except Exception as exc:                                     # noqa: BLE001 — 못 받으면 야후 일봉으로 간다
            log.warning("macro: 팔라듐·달러지수 시세 실패(%s: %s)", type(exc).__name__, exc)
    if not need:
        return out
    try:
        from bot import naver_marketindex as _nm
    except Exception:
        return out
    idx_codes = tuple(c for _, (k, c) in need if k == "idx")
    pools = {
        "idx": (_nm.fetch_world_indices(idx_codes) if idx_codes else {}),
        "com": (_nm.fetch_commodities() if any(k == "com" for _, (k, _) in need) else {}),
        "coin": (_nm.fetch_naver_coins() if any(k == "coin" for _, (k, _) in need) else {}),
        "fx": (_nm.fetch_kr_fx() if any(k == "fx" for _, (k, _) in need) else {}),
    }
    for sid, (k, code) in need:
        rec = (pools.get(k) or {}).get(code)
        if rec and rec.get("close") is not None:
            # `_at` = 그 코드를 **실제로 받은** 시각(병합 캐리오버는 옛 도장을
            # 그대로 들고 온다) — 파일 mtime 만 보면 원천이 빠뜨린 코드까지
            # '방금 받은 것'이 된다(독립 리뷰 실측).
            out[sid] = {"value": rec["close"], "change": rec.get("change", 0.0),
                        "_at": rec.get("_at"), "src": rec.get("src") or ""}
    return out


# ── Main ────────────────────────────────────────────────────────────
def fetch_macro_snapshot() -> dict[str, Any]:
    """Assemble the full macro snapshot. 30초 disk cache (글로벌 스냅샷과
    동일 주기) — 하위 시계열은 각자 캐시한다: FRED 는 헤드라인·스파크 둘 다 1시간
    (`market_overview._fred_ttl_h`, 실패하면 같은 날 사본 + 10분 실패 기억), ECOS 는
    `bok_ecos_client` 의 날짜별 캐시. (옛 문구 '각자 12h' 는 사실이 아니었다 — 스파크는
    캐시가 없었고 월간·분기 헤드라인은 24시간이었다, #55.) _periodic_market_refresh 가 5분마다
    market.html 재생성.

    Returns {"domestic": [...], "global": [...], "charts": {...}, "ts": str}
    where each indicator is {key,label,unit,value,change,decimals,spark}.
    """
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = _CACHE_DIR / "snapshot.json"
    if cache_file.exists():
        try:
            if time.time() - cache_file.stat().st_mtime < _CACHE_TTL_SEC:
                _cached = json.loads(cache_file.read_text())
                # 지표 정의가 그대로일 때만 캐시 사용 — 은/알루미늄 등 추가 시
                # 버전 불일치로 즉시 재빌드(stale 캐시에 새 지표 묻힘 방지).
                if _cached.get("version") == _DEFS_VERSION:
                    return _cached
        except Exception:
            pass

    log.info("macro_snapshot: fetching fresh macro data")

    # Collect yf tickers once. 값은 전체 yf sid(원자재 포함, macro_nv 네이버),
    # 차트는 **원자재 제외**(원자재 차트는 네이버 history 로 — 아래 com_spark).
    all_yf_sids = [sid for _, _, _, src, sid, _ in (DOMESTIC + GLOBAL) if src == "yf"]
    _kind = lambda s: _MACRO_NAVER.get(s, (None,))[0]
    # 원자재(com)·지수(idx) 차트 = 네이버 history (yfinance 무티커 LME 금속·throttle
    # 무관, 사용자 2026-06-14 '차트 다 네이버'). com=marketindex/{cat}/{reuters}/prices,
    # idx=securityService/index/{reuters}/price (둘 다 사용자 VM 확인). pageSize=30
    # 페이지네이션. 야후 chart 배치에서 제외 → 야후 부하 경감(코인/fx 만 yf 차트 잔존).
    nv_spark: dict[str, list[float]] = {}
    _NV_KINDS = ("com", "idx", "coin", "fx")
    _nv_sids = [s for s in all_yf_sids if _kind(s) in _NV_KINDS]
    yf_tickers = [s for s in all_yf_sids if _kind(s) not in _NV_KINDS]
    if _nv_sids:
        try:
            from concurrent.futures import ThreadPoolExecutor
            from bot import naver_marketindex as _nmh

            def _cs(s):
                k, code = _MACRO_NAVER[s]    # 카드 1개월=30점(1p). com=marketindex·idx=
                if k == "com":               # securityService·coin=front-api·fx=exchange.
                    return s, _nmh.fetch_commodity_spark(code, 30)
                if k == "idx":
                    return s, _nmh.fetch_naver_index_history(code, 30)
                if k == "coin":
                    return s, _nmh.fetch_naver_crypto_history(code, 30)
                return s, _nmh.fetch_naver_fx_history(code, 30)       # fx (USD/KRW)
            with ThreadPoolExecutor(max_workers=8) as _pool:
                for _s, _ser in _pool.map(_cs, _nv_sids):
                    nv_spark[_s] = _ser
        except Exception as _exc:
            log.warning("macro: naver chart spark batch failed: %s", _exc)
    # 네이버 이력이 빈 카드는 **야후 일봉으로 내려간다**(2026-12-21 사용자 "며칠전부터
    # 이런게 안나오는데" — 지수 4·선물 원자재 9장이 값만 있고 1개월 비교·차트가
    # 없었다). 옛 판은 `sid in nv_spark` 만 봐서 빈 리스트도 '네이버 경로' 로 남아
    # 폴백 사다리가 없었다(#136 조건은 '실패했나' 가 아니라 '요구를 충족했나').
    _nv_hist_why: dict[str, str] = {}
    for _s in _nv_sids:
        if len(nv_spark.get(_s) or []) < 2:
            nv_spark.pop(_s, None)
            _nv_hist_why[_s] = _naver_hist_why(_s)
            yf_tickers.append(_s)
    # 잔존 yf 차트(코인·fx)는 history(download) — fast_info 아님, rate-limit 무관.
    yf_monthly = _yf_monthly_batch(yf_tickers)
    yf_daily_1mo = _yf_daily_1mo_batch(yf_tickers)
    # ⛔ _yf_daily_change(fast_info ~24콜/갱신) 제거 (사용자 2026-06-14 '매크로카드
    # 맨날 없어져·뭐가 fast_info 트리거하냐'). 이게 매 갱신마다 야후 quote 를 24회 때려
    # YFRateLimitError 유발 → 회로차단 → Macro value None → 카드 소실의 주범이었음.
    # 값은 네이버 우선(fast_info 호출 0). ⚠️ "모든 yf 가격 sid 가 매핑돼 있다" 는
    # 예전부터 거짓이었다 — DX-Y.NYB·PA=F 는 매핑이 없다(#367). 그 둘의 폴백은
    # **일봉(_yf_daily_1mo_batch) → 월간 꼬리** 순이다(값·차트·직전을 한 계열에서,
    # #33). 아래 "chart_spark[-1] 하나뿐" 주석도 같은 이유로 갱신했다.
    # ⚠️ 옛 `yf_daily` dict 는 2026-06-14 에 fast_info 를 걷어내며 **채우는 쪽이
    # 사라졌는데 읽는 쪽만 남아** 있었다 — `elif d:` 는 도달 불가한 죽은 분기였고
    # 바로 위 주석이 '미매핑/실패는 yf 폴백' 이라고 말해 다음 사람을 오도했다
    # (§작업 원칙 '죽은 경로는 삭제' · #55). 실제 폴백은 아래 **둘**이다 —
    # `one_mo[-1]`(일봉 1개월 배치) 우선, 결측이면 `chart_spark[-1]`(월간 꼬리).
    macro_nv = _fetch_macro_naver_values(all_yf_sids)   # 값=전체(원자재 포함)

    spark_cache: dict[str, list[float]] = {}  # 큰 차트용(월간 12개월)

    # 값이 없어 빠진 카드 — 화면이 **말해야** 한다(#43). DOMESTIC·GLOBAL 두 번
    # 도는 `_build` 가 같은 리스트에 모은다(두 번 세면 갈라진다, #45).
    dropped: list[dict] = []
    # 값은 있는데 1개월 차트·비교를 못 그린 카드(네이버 이력·야후 일봉 둘 다 빔).
    _spark_missing: list[dict] = []

    def _build(defs: list) -> list[dict]:
        rows: list[dict] = []
        for key, label, unit, src, sid, dec in defs:
            value: Optional[float] = None
            change: Optional[float] = None
            change_pct: Optional[float] = None  # yf(1개월) 카드 — 일일 % 변화
            chart_spark: list[float] = []   # 큰 차트(월간)
            card_spark: list[float] = []    # 카드 미니(1개월)
            spark_dir = 0
            spark_span = "12개월"           # 라인 기간 라벨(작게 표기)
            asof_raw = ""                   # 헤드라인 값의 기준 기간(ECOS/FRED 관측월)
            _src_note = ""                  # 소스가 FRED 아닌 것으로 대체됐을 때 표기
            _ps_period = ""                 # 스파크라인 **첫 기간**(ECOS·관세청, "12개월 전" 어림 대신)
            # 값이 **실제로 어느 캐시에서 왔나** — 분기 이름이 아니라 값으로
            # 정한다(같은 분기 안에서도 네이버 값/히스토리 폴백이 갈린다).
            _val_tag = ""
            _qtr = sid in _FRED_QUARTERLY   # 분기 계열 — 라벨·칩을 분기로(실수 #415)
            _spark_src = ""                 # 차트가 1순위 원천이 아니면 그 원천
            if src == "yf":
                # 현재값 = 네이버 우선(카드 안 사라짐). 네이버 매핑이 없거나
                # 실패한 sid 는 아래에서 **일봉 1개월 배치 → 월간 꼬리** 순으로
                # 채워진다(#367 — 옛 주석은 '월간으로만' 이라 적어 다음 사람이
                # DXY·팔라듐 값의 출처를 오진하게 했다, #55).
                nv = macro_nv.get(sid)
                if nv:
                    value, change = nv["value"], nv["change"]
                    _val_tag = "nv:" + _MACRO_NAVER.get(sid, ("com",))[0]      # 팔라듐·달러지수는 트레이딩뷰(`_MACRO_CME`), 나이는 받은 시각으로
                # (2026-07-26 회고: VIX 를 CNN "값"으로 덮어쓰려 했었으나 —
                # 사용자가 말한 "CNN 값"은 VIX 가 아니라 CNN Fear & Greed
                # 지수 자체였음(사용자 스크린샷으로 확인). CNN 은 원시 VIX
                # 가격을 공개적으로 노출하지 않아 그 시도는 잘못된 전제였고
                # 되돌림 — VIX 는 계속 네이버/yfinance 가 정확한 소스,
                # bot/fear_greed_client.py 독스트링 참조. F&G 지수 자체는
                # 아래 sentiment 섹션에서 이미 별도로 다룸.)
                _won = sid.endswith("-USD") and bool(nv_spark.get(sid) or macro_nv.get(sid))      # 코인은 업비트 원화 시세
                if nv_spark.get(sid):
                    # 원자재·지수·코인·환율 — 네이버 history(yfinance 무티커/throttle
                    # 무관, 매크로 야후 차트 0). 카드=최근 1개월(뒤 22점). **라인 끝점을
                    # 현재값(macro_nv)으로 교체** → 값과 차트 끝점이 실시간 싱크(사용자
                    # 2026-06-15 '네이버 다 실시간'). 일봉 history 는 1h 캐시(일 1회
                    # 갱신이라 충분), 끝점만 매 regen(5분) 시 현재값 반영.
                    _ser = list(nv_spark.get(sid) or [])
                    if value is None and _ser:
                        value = _ser[-1]
                        _val_tag = "hist"      # 히스토리 폴백 — 나이 미측정
                    if value is not None and _ser:
                        _ser[-1] = value
                    chart_spark = _ser
                    card_spark = _ser[-22:] if len(_ser) >= 22 else _ser
                    spark_span = "1개월"
                    spark_dir = _spark_dir(card_spark, 0)
                else:
                    chart_spark = yf_monthly.get(sid, [])
                    # 카드 그래프 = 항상 최근 1개월 일봉 (사용자 2026-06-14 '캡쳐한
                    # 가격카드는 전부 1개월기준'). 색 = 1개월 시작 대비 현재(첫↔끝):
                    # 하락 빨강 / 상승 녹색. 일봉 결측 시에만 월간 꼬리로 폴백(드묾,
                    # _yf_daily_1mo_batch 개별 재시도로 결측 최소화). FRED/ECOS(월간)는
                    # 이 분기 밖이라 12개월 유지(사용자 '모든게 아니고 캡쳐한 것만').
                    one_mo = yf_daily_1mo.get(sid) or []
                    if _won and value is not None:
                        one_mo, chart_spark = [], []      # 값은 원화인데 야후 이력은 달러 — 한 그림에 섞지 않는다
                    card_spark = one_mo or (chart_spark[-2:] if len(chart_spark) >= 2
                                            else chart_spark)
                    spark_span = "1개월"
                    # ⚠️ 값·차트·직전은 **한 계열**에서 나와야 한다(#33 나란히
                    # 놓인 칸은 산수가 맞아야). 옛 판은 값만 **월간** 배치
                    # 끝점으로 채우고 차트·'1개월 전'은 **일봉**에서 뽑아, 한
                    # 카드가 두 계열을 섞었다. 그리고 `change` 는 네이버 분기
                    # 에서만 설정돼 네이버 매핑이 없는 카드(팔라듐·DXY)는
                    # **'직전' 이 영영 안 떴다** — 형제 카드는 전부 뜨는데
                    # 하나만 빠지면 사용자는 고장으로 읽는다(실수 #367).
                    if value is None and one_mo:
                        value = one_mo[-1]
                        _val_tag = "yfd"       # yf 일봉 1개월 배치(1h 캐시)
                        if change is None and len(one_mo) >= 2:
                            change = one_mo[-1] - one_mo[-2]
                    elif value is None and chart_spark:
                        value = chart_spark[-1]
                        _val_tag = "yfm"       # yf 월간 배치(1h 캐시·실패 시 24h)
                    if sid in _MACRO_CME and _val_tag[:3] == "nv:" and one_mo and value is not None:
                        card_spark = [*one_mo[:-1], value]      # 값은 트레이딩뷰, 이력은 야후(한 시간 묵음) — 끝점을 값으로
                        _spark_src = "야후 일봉"
                    if sid in _nv_hist_why:
                        # 네이버 이력 → 야후 일봉 폴백. 값은 네이버(실시간)라 끝점을
                        # 값으로 맞춘다 — 네이버 경로와 같은 규칙(값·차트 끝 싱크).
                        # 값이 없으면 카드가 빠지므로 FRED 를 묻지 않는다(쓸 데 없는 호출).
                        _fred_d = ([] if (one_mo or value is None)
                                   else _fred_daily_fallback(sid))
                        if one_mo and value is not None:
                            card_spark = list(one_mo)
                            card_spark[-1] = value
                            _spark_src = "야후 일봉"
                        elif len(_fred_d) >= 2 and value is not None:
                            # 야후까지 비면 FRED 일별(공식·무료, 하루 늦게 올라온다) — 사용자
                            # 2026-12-21 "FRED 예비 원천으로". 끝점은 현재값(네이버)이라 FRED
                            # 의 지연은 끝 한 칸에만 남는다 — 그 사실을 라벨이 말한다.
                            card_spark = [v for _d, v in _fred_d[-22:]]
                            if card_spark[-1] != value:
                                card_spark.append(value)
                            _spark_src = (f"FRED {_FRED_DAILY_FALLBACK[sid]} 일별 ~{_fred_d[-1][0]}"
                                          " + 현재값(네이버 이력·야후 일봉 못 받음)")
                        else:
                            card_spark = []
                            _spark_missing.append({
                                "key": key, "label": label,
                                "why": _nv_hist_why.get(sid) or "빈 응답",
                                "fred": sid in _FRED_DAILY_FALLBACK})
                    spark_dir = _spark_dir(card_spark, 0)
                # 일일 % 변화 — 한달단위(1개월) 카드는 절대값 대신 %로
                # 표시(사용자 2026-06-10). 단 환율(USD/KRW)는 절대값. prev=value-change.
                # ⚠️ 이 파생은 **값·직전이 다 정해진 뒤**여야 한다 — 옛 판은
                # 네이버 분기 바로 뒤에 있어, yf 폴백이 채운 `change` 는 한 번도
                # 안 걸렸다. 렌더는 1개월 카드에서 `change_pct` 만 읽으므로
                # (`pct_style`) 그 카드들은 '직전' 이 영영 안 떴다(#123 계열 —
                # 계산해 둔 값을 표시까지 배선하지 않으면 없는 것과 같다).
                if (value is not None and change is not None
                        and sid not in _ABS_CHANGE_SIDS):
                    _prev = value - change
                    if _prev not in (None, 0):
                        change_pct = change / _prev * 100
            elif src == "fred":
                # 헤드라인 값/변동 = 최신 관측치(spot) — 글로벌 핵심지표와 **동일 소스**
                # (_fred_fetch_series 캐시 공유 — 월간·분기 1시간, 실수 #415)로 통일(사용자 2026-06-23 '두 표면
                # 일치'). 일별 series(2Y/10Y/금리차/하이일드)는 macro 월평균(freq=m)이
                # 글로벌 spot 과 달라 불일치했음(2Y 4.00 vs 4.20). 월간 series(CPI/실업률/
                # PPI)는 최신 관측 = 월말값이라 무변. 차트(추세)는 월간 그대로.
                # ⚠️ 헤드라인을 **먼저** 받는다 — 스파크가 그 기간과 맞춰야 한다(월간·분기
                # 계열만, `_spark_until`). 두 사본의 나이는 따로 돌아 한 카드가 두 기간을 말할 수
                # 있었다(독립 리뷰 M2 · #33).
                _spot = None
                try:
                    from bot.market_overview import _fred_fetch_series
                    _spot = _fred_fetch_series(sid, 400)
                except Exception:
                    _spot = None
                _has_spot = bool(_spot and _spot.get("value") is not None)
                try:
                    chart_spark = _fred_monthly(
                        sid, until=_spark_until(sid, _spot.get("time", "") if _has_spot else ""))
                except Exception as exc:                          # noqa: BLE001
                    # 스파크 하나가 스냅샷 전체를 죽이지 않는다 — 헤드라인 조회와 같은 처방
                    # (독립 리뷰 L2 — 옛 판은 이 호출만 맨몸이었다). 조용하지 않다(#12).
                    log.warning("macro: FRED %s 스파크 실패 — 차트 없이 그린다: %s: %s",
                                sid, type(exc).__name__, exc)
                    chart_spark = []
                card_spark = chart_spark      # 월간 시계열(스파크라인, 월평균)
                if key == "us_10y":
                    # 한·미 금리 차트 전용 월말값 계열 — 끝점 = 카드 값(#33). 카드 스파크는 월평균.
                    try:
                        spark_cache["us_10y_eop"] = _splice_spot(
                            _fred_monthly(sid, eop=True), _spot if _has_spot else None, sid)
                    except Exception as exc:                      # noqa: BLE001
                        log.warning("macro: FRED %s 월말값 실패 — 금리 차트는 월평균으로 그린다:"
                                    " %s: %s", sid, type(exc).__name__, exc)
                # 칩은 **그린 점 수**에서 센다 — 원천이 짧게 준 날에도 '12개월' 이라 적으면 창을
                # 부풀려 말한다(독립 리뷰 L1 · ECOS 칩과 같은 규칙, #29). 안 그렸으면 칩도 없다.
                spark_span = f"{len(card_spark)}개월" if card_spark else ""
                if _has_spot:
                    value = _spot["value"]
                    change = _spot.get("change")
                    asof_raw = _spot.get("time", "")   # FRED 관측일(YYYY-MM-DD)
                    # 국채금리는 FRED 보다 하루 빠른 **미 재무부** 값으로
                    # 대체될 수 있다 — 조용한 소스 교체 금지(규칙 #10b).
                    if _spot.get("src") == "UST":
                        _src_note = " · 미 재무부"
                elif chart_spark:
                    value = chart_spark[-1]
                    if len(chart_spark) >= 2:
                        change = chart_spark[-1] - chart_spark[-2]
                if _qtr:
                    # FRED 분기 관측일은 분기 **첫날**이다 — 기간 라벨로 바꿔야 ECOS 분기
                    # (YYYYQn)와 같은 규약으로 표기·경과·지연 판정을 받는다(실수 #415)
                    asof_raw = _as_quarter(asof_raw)
                spark_dir = _spark_dir(card_spark, -2)  # 직전 월 대비(추세 색)
            elif src in ("ecos", "customs"):
                if src == "customs":
                    _cs = _customs_series(sid)
                    pts = _cs.get("points") or []
                    _src_note = _customs_note(_cs)
                else:
                    pts = _ecos_series(sid)
                if pts:
                    value = pts[-1][1]
                    asof_raw = pts[-1][0]              # 관측 기간(YYYYMM/YYYYQn)
                    if len(pts) >= 2:
                        change = pts[-1][1] - pts[-2][1]
                    _mb = _monthly_buckets(pts)
                    chart_spark = _SparkVals([v for _m, v in _mb], [m for m, _v in _mb])
                    card_spark = chart_spark
                    _ps_period = _fmt_asof(_mb[0][0]) if _mb else ""
                    # 칩은 **그린 점 수**에서 센다 — 원천이 12달보다 적게 준 날도 '12개월' 이라
                    # 적으면 창을 부풀려 말한다(리뷰 L9 · #29 요청이 아니라 데이터 폭으로).
                    spark_span = f"{len(chart_spark)}개월"
                spark_dir = _spark_dir(card_spark, -2)
            if _qtr and card_spark:
                # 12점이 12**분기**(3년)다 — '12개월' 칩은 창을 네 배 짧게 말했다(실수 #415).
                # 개수는 실제로 그린 점에서 센다(#29 요청이 아니라 데이터 폭으로).
                spark_span = f"{len(card_spark)}분기"
            if value is None:
                # 카드는 그리지 않되(옛 동작) **왜 빠졌는지 남긴다** — 그냥
                # `continue` 하면 사용자 눈에 '기능이 삭제된 것' 으로 보인다.
                _fwhy = ""
                if src == "fred":
                    try:
                        from bot.market_overview import _fred_why
                        _fwhy = _fred_why.get(sid, "")
                    except Exception:                             # noqa: BLE001
                        _fwhy = ""
                _why = drop_reason(src, sid, naver_mapped=(sid in _MACRO_NAVER),
                                   fred_why=_fwhy)
                dropped.append({"key": key, "label": label, "why": _why})
                log.warning("macro: card dropped — %s(%s): %s", label, sid, _why)
                continue
            spark_cache[key] = chart_spark   # 큰 차트는 월간 유지
            # 기간 변동 — 카드가 **실제로 그리는 구간**(spark_span: 1개월/12개월)의
            # 시작값 대비 현재값. 옛 카드는 '직전 관측 대비'(yf=전일·FRED/ECOS=전월)
            # 만 보여줘 라인이 보여주는 기간과 어긋났고, 그래서 그래프로 방향은
            # 보이는데 "얼마나" 움직였는지는 읽을 수 없었다(사용자 2026-08-01).
            # 시작값도 함께 실어 카드에 "1개월 전 101.95" 로 표기.
            p_start = next((v for v in card_spark if v is not None), None)
            period_start = period_change = period_change_pct = None
            if p_start is not None and value is not None:
                period_start = round(float(p_start), dec)
                period_change = round(float(value) - float(p_start), dec)
                if p_start:
                    period_change_pct = round(
                        (float(value) / float(p_start) - 1) * 100, 2)
            # 일별 갱신 카드(국채금리 등)는 월 단위로 자르면 '2026-07' 처럼
            # 부정확해지고, 월 경계 lag 는 주말 넘겼다고 '1개월 전' 오탐이
            # 난다(사용자 2026-08-02) — 정확한 날짜 + 일 단위 lag(정상 지연폭
            # 이내면 배지 자체를 안 띄워 "현재 기준" 으로 취급)로 대체한다.
            _is_daily_card = key in _DAILY_CADENCE_KEYS
            _lag_d = _asof_lag_days(asof_raw) if _is_daily_card else None
            # 실시간 가격 카드(ECOS/FRED 관측 기간이 없는 카드)는 '기준일'이
            # 아니라 **값 수집 시각**을 싣는다. 2026-09-08 까지 이 22장은
            # 아무 기준도 안 실어 감사가 "❓ 규약없음 = 판정 자체를 못 한다"
            # 라고 매일 적고 있었고, 네이버·yf 값 풀은 실패하면 최대 24시간
            # 낡은 값을 조용히 돌려준다(규칙 10b · #43 · #52).
            _live_label, _live_stale, _live_min, _live_why = ("", False, None, "")
            if src == "yf":
                _age, _cap = _value_age_sec(_val_tag, nv if _val_tag[:3] == "nv:" else None)
                _live_label, _live_stale, _live_min = live_asof(
                    _age, stale_after=_cap)
                if _age is None:
                    _live_why = live_age_why(_val_tag)
            rows.append({
                "key": key, "label": label, "unit": "₩" if src == "yf" and _won else unit,
                "value": value, "change": change, "change_pct": change_pct,
                "decimals": dec,
                "spark": card_spark, "spark_dir": spark_dir,
                "spark_span": spark_span,
                "period_start": period_start,
                # 기간 시작점의 **실제 관측 기간** — "12개월 전" 같은 어림
                # 라벨 대신 이 값으로 표기해 사용자가 검산할 수 있게 한다.
                # ⚠️ ECOS·관세청 카드도 날짜를 싣는다 — 2026-09-25 까지 FRED 만 실어
                # 한국 수출 카드가 '12개월 전 583억$' 라고 적었는데 그건 11개월 전
                # (2025-08) 값이라 ▲407 이 전년동월 대비로 읽혔다(실수 #413).
                "period_start_asof": (_fred_start_label(getattr(chart_spark, "start", ""), _qtr)
                                      if src == "fred" else _ps_period),
                "period_change": period_change,
                "period_change_pct": period_change_pct,
                # 변동 표기 단위를 **서버가 명시** — 프론트가 change_pct 유무로
                # 추측하면 값이 없는 카드만 절대값으로 튀어 표기가 들쭉날쭉해진다.
                # (2026-09-13: 네이버 미매핑 카드(DXY·팔라듐)의 change 부재는
                # **일봉이 2점 이상일 때** 해소된다 — 월간 꼬리로 떨어지면 '직전'
                # 의 뜻이 월 간격이 되므로 일부러 안 만든다, #367·#34.)
                # 규칙은 2026-06-10 그대로:
                # 1개월(가격) 카드 = % · 12개월(FRED/ECOS) = 절대값,
                # 단 환율(_ABS_CHANGE_SIDS)은 ₩ 절대값이 직관적이라 예외.
                # ⚠️ 판정은 **카드 종류**(가격 = src yf)로 한다 — 칩 문자열("1개월")로 가르면
                # 점 수에서 센 칩(FRED·ECOS, 리뷰 L1·L9)이 1점인 날 '1개월' 이 되어 발표지표
                # 카드가 %로 뒤집힌다(#34 한 라벨이 두 뜻을 대표하면 한쪽은 거짓말).
                "pct_style": bool(src == "yf"
                                  and sid not in _ABS_CHANGE_SIDS),
                "asof": (_live_label if src == "yf" else
                         _fmt_asof(asof_raw, full=_is_daily_card)
                         + (_src_note if asof_raw else "")),
                # 라벨의 **뜻**이 카드마다 다르다 — 발표지표는 관측 기간,
                # 실시간 카드는 우리가 값을 받아온 시각이다. 한 이름으로
                # 뭉뚱그리면 한쪽은 반드시 거짓말이 된다(#34·#245).
                "asof_kind": "live" if src == "yf" else "obs",
                "value_age_min": _live_min,
                # 못 잰 이유를 같이 싣는다 — 침묵이 최악이고(#43), 사유를
                # 버리면 감사가 지어낸다(#82·#292).
                "value_age_why": _live_why,
                # 원천 라벨 — 형제 카드끼리 수집 시각이 다른 이유를 화면이
                # 스스로 말한다(규칙 10b · #34 · 실수 #367).
                "value_src": ((_val_tag[:3] == "nv:" and (nv or {}).get("src")) or value_src_label(_val_tag)) if src == "yf" else "",
                "spark_src": _spark_src,
                "asof_lag": None if _is_daily_card else _asof_lag_months(asof_raw),
                # 통상 공표 일정 대비 뒤처졌는지 — 경과 개월만으론 정상 지연과
                # 갱신 중단을 구분 못 한다(사용자 2026-08-18).
                "asof_stale": (_live_stale if src == "yf"
                               else _cadence_stale(src, sid, asof_raw)),
                "asof_lag_days": (_lag_d if _lag_d is not None
                                   and _lag_d > _DAILY_STALE_DAYS else None),
            })
        return rows

    domestic = _build(DOMESTIC)
    glob = _build(GLOBAL)

    # ── Derived charts (reuse the sparklines we already fetched) ──
    charts = _build_charts(spark_cache, (macro_nv.get("^VIX") or {}).get("value"))

    kst = datetime.utcnow() + timedelta(hours=9)
    result = {
        "domestic": domestic,
        "global": glob,
        "charts": charts,
        "ts": kst.strftime("%m.%d. %H:%M KST"),
        "version": _DEFS_VERSION,
        # 정의엔 있는데 값이 없어 안 그린 카드 — 화면·진단이 같은 것을 읽는다(#35).
        "dropped": dropped,
        "dropped_note": dropped_note(dropped),
        "spark_missing": _spark_missing,
        "spark_missing_note": spark_missing_note(_spark_missing),
    }
    try:
        cache_file.write_text(json.dumps(result, ensure_ascii=False))
    except Exception:
        pass
    return result


def _month_labels(n: int) -> list[str]:
    """Last n month labels (YYYY-MM), oldest→newest, anchored to today."""
    today = date.today()
    out: list[str] = []
    y, m = today.year, today.month
    seq = []
    for _ in range(n):
        seq.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return list(reversed(seq))


def _pair_by_month(a, b) -> tuple:
    """(a', b', ['YYYY-MM'…]|None) — 두 월간 계열을 **관측 달**로 짝짓는다(순수).

    둘 다 관측 기간(`dates`)을 들고 있을 때만 공통 달로 자르고, 아니면 그대로 돌려준다
    (호출부가 옛 위치 규칙으로 폴백한다). 날짜 표기는 FRED 'YYYY-MM-DD'·ECOS 'YYYYMM'."""
    da, db = getattr(a, "dates", None), getattr(b, "dates", None)
    if not (da and db and len(da) == len(a) and len(db) == len(b)):
        return list(a or []), list(b or []), None

    def _mk(d):
        return str(d).replace("-", "")[:6]       # 'YYYY-MM-DD' · 'YYYYMM(DD)' → YYYYMM
    ma = {_mk(d): v for d, v in zip(da, a)}
    mb = {_mk(d): v for d, v in zip(db, b)}
    common = sorted(set(ma) & set(mb))[-_SPARK_N:]
    return ([ma[m] for m in common], [mb[m] for m in common],
            [f"{m[:4]}-{m[4:6]}" for m in common])


def _build_charts(spark: dict[str, list[float]],
                  vix_value: Optional[float] = None) -> dict[str, Any]:
    """Build the 3 chart payloads from cached sparklines.

    rates_fx: 미국 10Y + 한국 국고채 10Y (좌, %) + 美-韓 10Y 금리차 (우, %p)
    inflation: 미국 CPI + 한국 CPI (지수)
    sentiment: VIX 최신값 → 0-100 점수
    """
    def _align(series: list[list[float]]) -> int:
        lens = [len(s) for s in series if s]
        return min(lens) if lens else 0

    charts: dict[str, Any] = {}

    # rates_fx — 한·미 금리 '비교'가 목적이라 환율 대신 **국채 조합**(사용자
    # 2026-06-15 '환율말고 국채를 어떻게 조합하는게 목적에 부합'). 두 시장 10Y
    # (시장금리, like-for-like) 절대수준 + **美-韓 10Y 금리차(spread)**. 금리차가
    # 캐리·자본흐름·원화 압력을 설명하는 단일 핵심 지표 — 환율은 그 '결과'라 제외.
    # ECOS kr10y 부재 시 기준금리 폴백(라벨 동기).
    # 월말값 계열이 있으면 그것을(ECOS 와 같은 정의 — 끝점 = 카드 값), 없으면 월평균 폴백.
    us10 = spark.get("us_10y_eop") or spark.get("us_10y", [])
    kr10 = spark.get("kr_10y", [])
    krr = kr10 if kr10 else spark.get("kr_rate", [])
    kr_label = "한국 국고채 10년" if kr10 else "한국 기준금리"
    # ⚠️ **달로 맞춘다** — 옛 판은 두 배열의 뒤 n개를 위치로 짝지었다. 미국 창이
    # '2025-11~2026-10', 한국 창이 '2025-12~2026-11' 이면 미 10월과 한 11월을 같은 칸에
    # 놓고 오늘 기준 달 라벨을 붙였다(2026-11-11 카드 '2025-11 대비' vs '2025-12 대비' 가
    # 그 증거, #29·#46). 두 배열이 관측 기간을 갖고 있으면 공통 달만 쓴다.
    us10, krr, _lab = _pair_by_month(us10, krr)
    n = _align([us10, krr])
    if n >= 2:
        _u, _k = us10[-n:], krr[-n:]
        spread = [round(u - k, 2) for u, k in zip(_u, _k)]   # 美 − 韓 (%p)
        charts["rates_fx"] = {
            "labels": _lab[-n:] if _lab else _month_labels(n),
            "us_10y": _u,
            "kr_10y": _k,
            "kr_label": kr_label,
            "spread": spread,
        }

    # inflation
    # 같은 달끼리 짝짓고(#46) **첫 달 = 100 으로 환산**해 한 축에 그린다 — 옛 판은 두 지수
    # 수준(미 ~330 · 한 ~120)을 좌·우 축에 따로 그려, 축 범위가 우연히 맞으면 두 선이 겹쳐
    # '같이 오른다' 로 읽혔다(사용자 2026-11-12 "그래프에서도 수정이나 개선사항"). 환산하면
    # 같은 눈금에서 누적 상승률을 바로 비교한다(값 = 첫 달 대비 지수, 마지막 − 100 = 누적 %).
    uscpi, krcpi, _lab2 = _pair_by_month(spark.get("us_cpi", []), spark.get("kr_cpi", []))
    n2 = min(len(uscpi), len(krcpi))      # 한쪽이 비면 그리지 않는다(_align 은 빈 쪽을 건너뛴다)
    if n2 >= 2:
        _u2, _k2 = uscpi[-n2:], krcpi[-n2:]
        if _u2[0] and _k2[0]:
            charts["inflation"] = {
                "labels": _lab2[-n2:] if _lab2 else _month_labels(n2),
                "us_cpi": [round(v / _u2[0] * 100, 2) for v in _u2],
                "kr_cpi": [round(v / _k2[0] * 100, 2) for v in _k2],
                "rebased": True,
            }

    # sentiment — 1차 실 CNN Fear & Greed(사용자 2026-07-08 '실제 F&G 로'),
    # 실패 시 기존 VIX 역산 폴백(출처 라벨로 구분 — 조용한 대체 금지).
    try:
        from bot.fear_greed_client import fetch_fear_greed
        fg = fetch_fear_greed()
    except Exception:
        fg = {}
    if fg.get("score") is not None:
        charts["sentiment"] = dict(fg, source="cnn")
    else:
        # VIX 값 = 네이버 우선(macro_nv, 야후 throttle 무관, 사용자
        # 2026-06-14), 없으면 yf 스파크 마지막값 폴백.
        vix_spark = spark.get("vix", [])
        vix = (vix_value if isinstance(vix_value, (int, float))
               else (vix_spark[-1] if vix_spark else None))
        if isinstance(vix, (int, float)):
            charts["sentiment"] = {"score": _vix_to_score(vix), "vix": vix,
                                   "source": "vix"}

    return charts


def _vix_to_score(vix: float) -> int:
    """Map VIX level → 0-100 sentiment score (greed high, fear low).
    Mirrors the Standard View piecewise mapping."""
    if vix <= 12:
        return 90
    if vix <= 18:
        return int(round(75 - (vix - 12) / 6 * 15))   # 75→60
    if vix <= 25:
        return int(round(60 - (vix - 18) / 7 * 20))   # 60→40
    if vix <= 35:
        return int(round(40 - (vix - 25) / 10 * 20))  # 40→20
    return 12


def sentiment_label(score: int) -> str:
    if score >= 75:
        return "탐욕"
    if score >= 55:
        return "낙관"
    if score >= 45:
        return "중립"
    if score >= 25:
        return "불안"
    return "공포"


# ── 진단 ────────────────────────────────────────────────────────────────────
# "이 값이 왜 안 움직여?" — 원천이 평평한 것과 우리 캐시가 언 것을 가른다.
# 실측 2026-09-08: '알루미늄 합금 3200.0' 이 스파크 22점 전부 같은 값이라
# 원천 고정인지 캐시 고정인지 화면으로도 로그로도 알 수 없었다(#82·#21b).
# 판정 규칙: **라인 캐시가 방금 새로 왔는데도 평평하면 원천이 평평한 것**이다
# (캐시가 얼었다면 나이가 TTL 을 넘겨 있다). 잴 수 없으면 단정하지 않는다(#12).
_SPARK_CACHE_TTL_SEC = 3600      # naver_comhist_*.json (naver_marketindex)


def flatness_verdict(distinct: int, points: int,
                     line_age_sec: float | None,
                     ttl_sec: float = _SPARK_CACHE_TTL_SEC) -> tuple[str, str]:
    """(판정, 사유) — 순수 함수라 값으로 고정된다(#41·#176).

    판정 ∈ "source"(원천이 평평) · "cache"(우리 캐시가 얼었을 수 있다)
          · "moving"(움직인다) · "unknown"(판정 불가 — 통과가 아니다, #54)
    `ttl_sec` = 그 라인을 채우는 캐시의 TTL(원자재 1시간 · FRED 스파크는 헤드라인과 같은 TTL).
    """
    if points <= 1:
        return "unknown", f"점이 {points}개라 평평한지 판정할 수 없다"
    if distinct > 1:
        return "moving", f"서로 다른 값 {distinct}개 — 움직인다"
    if line_age_sec is None:
        return "unknown", "라인 캐시 나이를 못 재 원천/캐시를 가를 수 없다"
    if line_age_sec <= ttl_sec:
        return "source", (f"라인이 {line_age_sec / 60:.0f}분 전에 새로 왔는데도 "
                          f"{points}점이 전부 같다 — 원천이 평평한 것")
    return "cache", (f"라인 캐시가 {line_age_sec / 3600:.1f}시간째라 "
                     f"TTL({ttl_sec / 3600:g}h)을 넘겼다 "
                     "— 캐시가 얼었을 수 있다")


def _sid_for(key: str) -> str:
    """카드 key → 정의의 source_id. 정의를 단일 출처로 되짚는다(#38)."""
    for d in (DOMESTIC, GLOBAL):
        for row in d:
            if row[0] == key:
                return row[4]
    return ""


def _src_for(key: str) -> str:
    """카드 key → 정의의 원천(`fred`·`ecos`·`yf` …) — `_sid_for` 와 같은 출처(#38)."""
    for d in (DOMESTIC, GLOBAL):
        for row in d:
            if row[0] == key:
                return row[3]
    return ""


def _fred_line_age(sid: str) -> tuple[float | None, float]:
    """FRED 스파크 사본의 (나이 초, 그 캐시 TTL 초) — 사본이 없으면 나이 None(판정 불가).

    2026-09-25 부터 FRED 스파크도 날짜별 사본을 둔다(`_fred_spark_cache_file`) — 그 mtime 이 곧
    라인 나이다. 옛 `--why` 는 "FRED 는 라인 캐시가 없다" 고 적어 FRED 카드를 늘 판정 불가로
    냈다(독립 리뷰 L3 · #55 설명이 코드와 어긋나면 버그)."""
    ttl = _fred_cache_rules()._fred_ttl_h(sid) * 3600
    f = _fred_spark_cache_file(sid, "q" if sid in _FRED_QUARTERLY else "m", _SPARK_N)
    try:
        return time.time() - f.stat().st_mtime, ttl
    except OSError:
        return None, ttl


def _why(keys: tuple[str, ...] = ()) -> int:
    import sys as _s
    print(f"macro_snapshot --why v2 · 지표정의 {_DEFS_VERSION[:12]}…")
    print(f"  인터프리터 {_s.executable}")                    # #132
    snap = fetch_macro_snapshot()
    rows = list(snap.get("domestic") or []) + list(snap.get("global") or [])
    _drop = list(snap.get("dropped") or [])
    # 정의엔 있는데 **값이 없어 안 그린** 카드를 먼저 말한다 — 이게 '카드가
    # 사라졌다'의 답이고, 없으면 그 다음 갈래로 넘어간다.
    if _drop:
        print(f"  ⚠️ 값이 없어 뺀 카드 {len(_drop)}장"
              + (f" (아래는 앞 12장)" if len(_drop) > 12 else "") + ":")
        for d in _drop[:12]:
            print(f"      · {d.get('label')} ({d.get('key')}) — {d.get('why')}")
    if keys:
        _match = lambda r: (r.get("key") in keys
                            or any(k in (r.get("label") or "") for k in keys))
        _hit_drop = [d for d in _drop if _match(d)]
        rows = [r for r in rows if _match(r)]
        if not rows:
            # ⚠️ 옛 판은 갈래를 뭉개 **"키를 확인하라"** 하나만 말했다 — 팔라듐처럼
            # 키가 정확한데 값이 없어 빠진 경우에도 운영자를 오탈자 확인으로
            # 보낸다(#82 갈래는 이름으로 · #292 틀린 라벨은 라벨이 없는 것보다
            # 나쁘다). 정의를 되짚어 셋으로 가른다.
            _defined = [(k, lb, sid) for k, lb, _u, _sr, sid, _d in (DOMESTIC + GLOBAL)
                        if k in keys or any(x in lb for x in keys)]
            if _hit_drop:
                for d in _hit_drop:
                    print(f"  ❌ '{d.get('label')}' 는 **정의엔 있는데 값이 없어 "
                          f"빠졌다** — {d.get('why')}")
            elif _defined:
                print(f"  ❌ 정의엔 있으나({_defined}) 카드에도 드롭 목록에도 "
                      f"없다 — 수집 경로를 확인하라")
            else:
                print("  ❌ 그 키는 **정의에 없다**(DOMESTIC·GLOBAL) — 오탈자 확인")
            return 1
    if not rows:
        print("  ❌ 대조할 카드가 하나도 없다 — 수집이 통째로 비었다"
              "(대조 0건은 통과가 아니다, #54)")
        return 1
    from bot.finviz_client import cache_age_sec
    from bot.naver_marketindex import fetch_commodities
    bad = unjudged = 0
    for r in rows:
        spark = list(r.get("spark") or [])
        distinct = len({round(float(v), 10) for v in spark if v is not None})
        age_min = r.get("value_age_min")
        print(f"  {r.get('label','')} = {r.get('value')} "
              f"[{r.get('asof_kind','')}] "
              f"값수집 {r.get('asof') or '미기록'}"
              + (f" ({age_min}분 전)" if isinstance(age_min, int) else ""))
        line_age = None
        line_ttl = _SPARK_CACHE_TTL_SEC
        try:                 # 라인(스파크)이 어느 캐시에서 왔나 — 원자재·FRED 를 잰다
            # payload 엔 sid 가 없다 — **정의에서** 되짚는다(새 필드를 더하면
            # 캐시 salt 를 같이 올려야 한다, #304).
            sid = _sid_for(r.get("key") or "")
            kind, code = _MACRO_NAVER.get(sid or "", ("", ""))
            rec = ((fetch_commodities() or {}).get(code) or {}) if kind == "com" else {}
            if rec.get("category") and rec.get("reutersCode"):
                line_age = cache_age_sec(
                    f"naver_comhist_{rec['category']}_{rec['reutersCode']}_30.json")
            elif sid and _src_for(r.get("key") or "") == "fred":
                line_age, line_ttl = _fred_line_age(sid)
        except Exception as exc:                              # noqa: BLE001
            print(f"      라인 캐시 나이 측정 실패: {type(exc).__name__}: {exc}")
        verdict, why = flatness_verdict(distinct, len(spark), line_age, line_ttl)
        mark = {"source": "✅", "moving": "✅", "cache": "⚠️",
                "unknown": "❓"}[verdict]
        print(f"      스파크 {len(spark)}점 · 서로 다른 값 {distinct}개 "
              f"{mark} {why}")
        # ⚠️ rc 는 **고칠 수 있는 것**만 센다. 라인 캐시 나이를 잴 길이 없는 카드
        # (ECOS·관세청 등 — FRED 는 2026-09-25 부터 스파크 사본으로 잰다)는 늘 '판정
        # 불가' 다 — 그걸 실패로 세면 정상적으로 평평한 정책금리 하나 때문에 도구가
        # 항상 rc=1 이 되고, 그러면 아무도 rc 를 안 본다(#25·#260).
        # 판정 불가는 **출력에는 남기고**(#54) 종료코드에서만 뺀다.
        if verdict == "cache":
            bad += 1
        elif verdict == "unknown":
            unjudged += 1
    if unjudged:
        print(f"  ❓ 판정 불가 {unjudged}건 — 라인 캐시 나이를 못 잰 카드(ECOS·관세청 등,"
              " 사본이 아직 없는 FRED)는 원천/캐시를 가를 재료가 없다")
    return 1 if bad else 0


if __name__ == "__main__":       # cd ~/stock && .venv/bin/python -m bot.macro_snapshot --why 팔라듐
    import sys
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if "--why" in sys.argv[1:]:
        raise SystemExit(_why(tuple(a for a in sys.argv[1:]
                                    if not a.startswith("--"))))
    print(fetch_macro_snapshot().get("ts"))
