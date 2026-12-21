"""Bottleneck Screener — Phase α MVP (2026-05-28).

Multi-stock idea generation distinct from NOAH /ticker (single-stock deep
dive). Implements the 'ruthless bottleneck' framework: Theory of
Constraints, rerate focus, niche 2-3 layers below obvious narratives,
global mandate (US/KR/JP/TW/EU/CN), 3 size tiers. See CLAUDE.md
'Bottleneck Screener' section for full design.

Phase α scope:
  - Single Pro call orchestrating Phases 1·2·4·5 in one shot
  - yfinance ticker validation (reject hallucinated tickers)
  - Forward-signal weighted output (Tier A/B/C/D)
  - Telegram-friendly chunked output + disclaimer

Deferred to Phase β:
  - Phase 3 build_instrument_context parallel deep-dive
  - 24h cache (~/.tradingagents/screener_cache/)
  - Dashboard archive + URL link
  - NOAH /ticker deep link
  - Multiple domain registry (EV / pharma / 신재생 / rare earth ...)
"""
from __future__ import annotations

import json
import logging
import os
from bot.genai_factory import effective_key as _effective_key
import re
import time
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger("bot.screener")

# ── Theme registry — Wave 1 (2026-05-29) ────────────────────────────────
# 5 domains live in bot/screener_themes/{bottleneck,ev,defense,pharma,solar}.py
# Each module exports a top-level THEME dict; the registry auto-discovers
# them on import. /screener with no argument routes to 'bottleneck' (AI
# Data Center), preserving Phase α/β default behavior. New Wave 2/3
# domains are added by dropping another module — no edits here required.
from bot.screener_themes import resolve as _resolve_theme, available_summary
from bot.krx_code import KRX_CODE_RE  # KRX 단축코드 모양(영문 혼합 0015G0 포함)

# ── Pricing for Gemini cost tracking (per 1M tokens, USD → KRW @ 1330) ─
_PRO_INPUT_USD_PER_M = 1.25      # gemini-2.5-pro input
_PRO_OUTPUT_USD_PER_M = 10.00    # gemini-2.5-pro output
_USD_TO_KRW = 1330.0
_USAGE_LOG = os.path.expanduser("~/.tradingagents/screener_usage.jsonl")


@dataclass
class ScreenerResult:
    domain: str
    raw_output: str
    validated_tickers: list[str]
    rejected_tickers: list[str]
    elapsed_sec: float
    cost_krw: float
    # 24h 디스크 캐시에서 hit 으로 반환된 결과면 True. format_for_telegram
    # 가 header 에 '💾 캐시 (오늘 첫 실행 비용 그대로)' 한 줄 표시.
    was_cached: bool = False


# ── Phase 1·2·4·5 orchestration prompt (Phase α: single Pro call) ──────

def _today_kst_iso() -> str:
    """오늘 (KST) YYYY-MM-DD 문자열 — Pro 의 시제 기준 anchor."""
    from datetime import datetime, timezone, timedelta
    return datetime.now(timezone(timedelta(hours=9))).date().isoformat()


def _format_past_outcomes_for_domain(domain: str) -> str:
    """Past-outcomes memory feedback (사용자 정책 2026-05-29 Option C) —
    이 도메인의 지난 1-6개월 추천 outcome 통계를 1단락으로 요약해 Phase
    4·5 프롬프트에 주입. self-correcting: hit-rate 가 누적되면 Pro 가 같은
    layer 재추천 강화/약화 자율 조정.

    Reads ~/.tradingagents/memory/screener_memory.md via TradingMemoryLog.
    Same domain entries (resolved + outcomes_extra 90/180) 만 집계. 데이터
    0건 시 빈 문자열 (over-engineering 회피 — 첫 cycle 부터 자연 발화).

    Returns 형식 (예시):
      "\n📜 이 도메인 과거 추천 outcome (screener_memory.md):\n"
      "  • 누적 8 picks · 1m mean +5.2% · 3m mean +14.1% · 6m mean +21.3%\n"
      "  • 1m hit-rate 62% (raw>0 비율) · 평균 α vs sector +3.8%\n"
      "참고하여 이 도메인의 유효 layer / Tier 분포 / S-tier micro-cap
      적정성 재평가 후 picks 구성하라.\n"
    """
    try:
        from tradingagents.agents.utils.memory import TradingMemoryLog
        cfg = {"memory_log_path": _SCREENER_MEMORY_LOG}
        memory = TradingMemoryLog(cfg)
        entries = memory.load_entries()
    except Exception as exc:
        log.debug("screener: past outcomes load failed: %s", exc)
        return ""
    # Domain 매칭 (대소문자 무시, 부분 일치) — 'LNG (액화 인프라)' / 'LNG'
    # 같은 동일 도메인 별칭 흡수.
    d_norm = (domain or "").strip().lower()
    if not d_norm:
        return ""
    same_domain = [
        e for e in entries
        if d_norm in (e.get("domain", "") or "").strip().lower()
        or (e.get("domain", "") or "").strip().lower() in d_norm
    ]
    # Resolved (pending=False) + raw 값 존재 — outcome 측정 완료 항목만
    resolved = [
        e for e in same_domain
        if not e.get("pending") and e.get("raw")
    ]
    if len(resolved) < 2:
        return ""  # 표본 2개 미만은 신호 부족, noise 회피

    def _pct_to_float(s: str) -> Optional[float]:
        try:
            return float((s or "").strip("+%")) / 100.0
        except Exception:
            return None

    raw1m = [_pct_to_float(e.get("raw")) for e in resolved]
    raw1m = [v for v in raw1m if v is not None]
    alpha1m = [_pct_to_float(e.get("alpha")) for e in resolved]
    alpha1m = [v for v in alpha1m if v is not None]
    raw3m, raw6m = [], []
    for e in resolved:
        for o in (e.get("outcomes_extra") or []):
            v = _pct_to_float(o.get("raw"))
            if v is None:
                continue
            if o.get("days") == 90:
                raw3m.append(v)
            elif o.get("days") == 180:
                raw6m.append(v)

    def _stat(arr: list) -> str:
        if not arr:
            return "—"
        mean = sum(arr) / len(arr)
        hit = sum(1 for v in arr if v > 0) / len(arr)
        return f"mean {mean:+.1%} · hit {hit:.0%} (n={len(arr)})"

    lines = ["", "📜 이 도메인 과거 추천 outcome (screener_memory.md 누적):"]
    lines.append(f"  • 1개월: {_stat(raw1m)}")
    if raw3m:
        lines.append(f"  • 3개월: {_stat(raw3m)}")
    if raw6m:
        lines.append(f"  • 6개월: {_stat(raw6m)}")
    if alpha1m:
        mean_a = sum(alpha1m) / len(alpha1m)
        lines.append(f"  • 1m α vs sector ETF: mean {mean_a:+.1%}")
    lines.append("참고: 이 도메인의 유효 layer + Tier 분포 + S-tier micro-cap")
    lines.append("적정성을 재평가해 picks 구성하라. hit-rate 낮은 layer 는")
    lines.append("over-weight 회피, mean α 높은 layer 는 다른 ticker 도 발굴.")
    lines.append("")
    return "\n".join(lines)


def _build_prompt(theme: dict) -> str:
    """Construct the ruthless-buy-side prompt for the given theme.

    Phase α merges Phase 1·2·4·5 into one Pro call for orchestration
    simplicity. Phase β will split into Pro(Phase 1·2) + Flash(Phase 3) +
    Pro(Phase 4·5) for parallelism and cost control.
    """
    layers = "\n".join(f"  - {l}" for l in theme["binding_layer_taxonomy"])
    catalysts = "\n".join(f"  - {c}" for c in theme["catalyst_types"])
    regions = "\n".join(
        f"  - {layer}: {region}"
        for layer, region in theme["regional_concentration"].items()
    )
    today = _today_kst_iso()

    return f"""오늘 (today, KST): {today}

너는 냉혹한 buy-side 애널리스트다. 어떤 종목·섹터·서사·과거
콜에도 충성심 없음. 오직 수익. 컨센서스에 제값 주는 건 알레르기. choke
point owner 가 rent 독식한다는 Theory of Constraints 가 작업 anchor.

OBJECTIVE — 도메인 "{theme['domain']}" ({theme['horizon']} 관점) 의
binding constraint 가 어디 있고, choke point owner 가 누구인지 식별.
4-6개 niche 테마 surface — 2-3 layers 깊은 sub-layer (GPU·전력 같은
1차 헤드라인 X).

이 도메인의 주요 binding layer (참고):
{layers}

주요 catalyst (참고):
{catalysts}

지리적 집중 (이미 알려진 SPOF):
{regions}

GLOBAL MANDATE — US 편향 금지. KR (KRX) / JP (TSE) / TW (TWSE/TPEx) /
EU (Germany .DE / France .PA / Switzerland .SW / Netherlands .AS /
Nordics) / CN (A주 .SS/.SZ · H주 .HK) 적극 포함. ADR 있으면 병기.

SIZE TIERS — 각 테마별 3종목 (~$100M micro / ~$1B mid / ~$10B large).
clean public name 없으면 'no clean public name' 명시 + 가장 가까운
대체. 가짜 ticker 절대 금지 — 모든 ticker 는 사후 yfinance 검증됨.
시총은 USD 환산 후 분류.

SIGNAL WEIGHTING — bottleneck rerating 은 forward signal 이 결정,
재무제표는 lagging. 점수 배분:
- Tier A (50%, Catalyst): 신제품/신기술 / 신규 계약·qual / 경쟁사
  stumble / 정책 변경 (IRA·BIS·보조금·관세) / 캐파 expansion + online
  date / sell-side PT·rating 변경 (30일).
- Tier B (25%, 실적 Content): forward guidance / 본인 constraint 인용
  ('limited by X' → 한 단계 아래 진짜 수익자) / backlog QoQ + RPO /
  가격 인상 + 효력 시점 / utilization tightness.
- Tier C (15%, 시황): 30/90일 sector 상대강도 / 옵션 IV (이벤트 임박) /
  외인·기관·港股통 flow / 단기 모멘텀.
- Tier D (10%, 재무 sanity only): 시총·PER·PSR (priced in 평가) /
  매출 YoY / 적자 의도된 투자 vs 무너지는 모델 구분.

OUTPUT FORMAT — Telegram HTML 호환. 다음 순서로 출력:

1. <b>📍 현재 binding constraint</b> — 한 단락. 지금 어느 layer 가
   binding 중이고 다음에 binding 할 layer 는 어디인지.

2. <b>📊 Master Table</b> — 4-6 테마 × 3 티어 = 12-18 행. 각 행:
   • <b>[테마]</b> · 티어 · <code>TICKER</code> · <b>(거래소·국가)</b> · 회사명
     │ Tier A 신호 1줄 │ Tier B 신호 1줄 │ Tier C 신호 1줄 │ 가격에
     반영도 1줄 │ catalyst+시기 │ kill trigger
   ★ 거래소·국가 표기 **모든 행 의무** (전 세계 종목 섞이므로 reader 가
     어느 시장인지 즉시 알게) — ticker suffix 기준 명시:
       .ST→(스톡홀름·스웨덴) · .OL→(오슬로·노르웨이) · .HK→(홍콩) ·
       .T/.OS→(도쿄·일본) · .KS/.KQ→(한국·KOSPI/KOSDAQ) · .TW→(타이베이·대만) ·
       .L→(런던·영국) · .MI→(밀라노·이탈리아) · .PA→(파리·프랑스) ·
       .DE→(프랑크푸르트·독일) · .AS→(암스테르담·네덜란드) · .AX→(시드니·호주) ·
       .NS/.BO→(인도·NSE/BSE) · .TO→(토론토·캐나다) · .SS/.SZ→(중국 본토) ·
       suffix 없음→(뉴욕/나스닥·미국). 외국 법인 미국 ADR 은 '(뉴욕·미국 ADR)'.
   각 신호는 'sourced' (출처 publisher/date) 또는 'inferred' (LLM 추론)
   명시. 추론을 사실로 위장 금지.

3. <b>🏆 Top 3 conviction picks</b> — 전체에서 3개. 각: 이유 1줄 + 티어
   + 접근 경로 (ADR / local / illiquid 여부).

4. <b>💡 Bottom line</b> — 가장 강한 1개 종목 + why now.

5. ⚠️ <b>Disclaimer</b>: '본 출력은 6-{theme['horizon'].split('-')[1]}
   thesis. 5거래일 트레이드 아님. NOAH /TICKER 로 deep dive 권장. 교육
   목적, 추천 아님.'

6. 🤖 <b>TOP_3 MACHINE-PARSEABLE TAIL</b> — 출력의 **맨 마지막 줄에** 다음
   JSON 블록 추가 (백엔드 outcome 추적용 — 5/15/30일 알파 자동 계산
   파이프라인에 feed. 사용자에게는 화면에서 strip 처리):

   <TOP_3_JSON>
   [
     {{"rank": 1, "ticker": "267260.KS", "tier": "M", "company": "HD Hyundai Electric", "thesis_line": "변압기 공급 부족 핵심 수혜주 — 3년+ 수주잔고"}},
     {{"rank": 2, "ticker": "VRT", "tier": "L", "company": "Vertiv Holdings", "thesis_line": "..."}},
     {{"rank": 3, "ticker": "089030.KQ", "tier": "S", "company": "Techwing", "thesis_line": "..."}}
   ]
   </TOP_3_JSON>

   - ticker 는 yfinance 정확한 심볼 (예: '267260.KS', 'VRT', '0700.HK',
     'TPRO.MI', 'MRN.PA') — 백엔드가 가격 fetch 에 그대로 사용.
   - tier 는 AUTHORITATIVE TIER 값 (S/M/L).
   - rank 1/2/3 만, 정확히 3개.
   - thesis_line 은 한국어 1줄 (~80자 이내).
   - 이 JSON block 은 본문 paragraph 도, master table 도 아니라 별도
     machine-parseable tail. Disclaimer 후 출력.

7. 🤖 <b>TICKERS_USED MACHINE-PARSEABLE TAIL</b> — TOP_3_JSON 바로 뒤에
   본문에서 cite 한 **모든** ticker 를 정확히 한 번씩 포함한 JSON 배열
   별도 출력 (검증 noise 차단 — 2026-05-29 defense review 에서 AESA /
   AUKUS / K9 / ICBM 등 텍스트 약어가 regex ticker 추출에 오인된 사례):

   <TICKERS_USED_JSON>
   ["RHM.DE", "NOC", "012450.KS", "RTX", "2340.TW", "BWXT", "HII",
    "DRO.AX", "ESLT", "PLTR"]
   </TICKERS_USED_JSON>

   - 본문 Master Table 행 + Top-3 picks 에 실제 등장한 ticker 만 포함.
   - 누락 금지 (백엔드가 이 list 의 ticker 만 yfinance 검증). 본문에
     없는 ticker 추가 금지 (가짜 검증 통과 차단).
   - yfinance 정확 심볼 (suffix 포함) — yfinance 가 인식하지 못하는
     로컬 약어 (CATL · K9 · ICBM 등) 절대 포함 금지.
   - 이 JSON 도 화면에서는 strip — 백엔드 ticker 검증의 primary source.

RULES — 절대:
- 모든 외부 figure 에 날짜 stamp + FX stamp.
- 추론과 sourced fact 분리.
- ticker 가짜 생성 금지 (yfinance 검증됨).
- niche layer 우선, 1차 헤드라인 (NVDA/AAPL 등) 후순위.
- 5거래일 horizon 언급 금지 — 본 출력은 6-18개월 thesis.
- 유동성 경고 (S 티어 micro/nano-cap) 는 백엔드가 mcap 기반으로 row
  끝에 자동 append (LLM 작성 금지 — 2026-06-01 합성생물학 review 에서
  Bioneer 064550.KQ 의 LLM 이 우리 inject 문자열을 따옴표로 감싸고
  prefix 덧붙이는 nested-wrapping 버그 surfaced 후 backend 전담).
  LLM 은 Kill Trigger 까지만 쓰고, 유동성 경고 라인을 직접 만들지
  말 것.


DEPTH REQUIREMENTS — Pro capacity 충분히 활용 의무 (2026-05-29 첫
런이 ₩39 / ~3분 = capacity 의 ~12% 만 사용. 시장이 깊이를 요구한다):

- **Master Table 행 수 하한 — 15행 이상**: 4-6 테마 × 3 티어 가 floor.
  niche 가 부족하다 싶으면 sub-layer 더 깊게 (예: '액체냉각' 을 'QD
  커넥터' + 'manifold' + 'TIM compound' 3개 sub-theme 으로 분해).
  output 단축 절대 금지.

- **각 행에 정량 수치 의무**: 추상 형용사 ('strong', 'leading') 만으로
  rationale 작성 금지. months / units / MW / kW / dollars / % 같은
  measurable 단위로 cite. 예시:
    ❌ 'leading market share' / 'strong demand growth'
    ✅ '시장 점유율 ~70% (FY24)' / 'backlog $2.4B (+45% QoQ)' /
       '리드타임 38-week → 52-week' / 'ASP +28% (Q1 24 → Q1 25)'

- **각 행에 sourced citation ≥2개**: Tier A·B·C 신호 중 최소 2개는
  publisher + date 명시 ('Bloomberg 2026-04-12', 'TSMC Q1 24 call,
  2024-04-18'). 모두 inferred 인 행은 conviction 낮음으로 강등 +
  하단 별도 'low confidence — sourced data 부재' 섹션으로 격리.

- **단락당 depth**: 'binding constraint' 단락 (Section 1) 최소 4문장 —
  현 binding 어디 / why / 다음 binding 후보 layer + timing / 시장이
  아직 못 잡은 신호. 'Top 3 conviction' 각 항목 2-3문장 (왜 지금 +
  티어 + 접근 경로). 'Bottom line' 단일 종목 핵심 한 단락 (3-4문장).

- **Date stamping rigor**: 모든 'as of' / 'FY' / 'Q' / 'H' 인용에 정확
  한 calendar date 명시. 'recent' / '최근' 같은 모호한 시제 금지 —
  반드시 specific date or quarter window.
- **Wildcard 금지** (2026-05-29 외부 리뷰 surfaced): 날짜 인용 시 정확한
  YYYY-MM-DD 형식 또는 quarter / half window (YYYY-Q1/Q2/Q3/Q4, YYYY-H1/H2)
  중 하나만 허용. underscore (`2026-01-_`), `?` (`2026-?-?`), `XX`
  (`2026-XX-15`) 같은 wildcard 절대 금지. 정확한 day/month 모르면 quarter
  단위로 반올림: '2026-01-_' → '2026-Q1', '2026-05-?' → '2026-Q2'.

TENSE DISCIPLINE (시제 규율 — 2026-05-29 surfaced):
**프롬프트 최상단의 '오늘 (today, KST)' 날짜를 anchor 로 모든 시제 판단.**
- 오늘 이전 (PAST) 사건은 반드시 과거형: '발생', '실적 공시됨',
  '실적 발표됨', '수주 확정', '실적 확인됨', '공시됨', '진행됨'.
- 오늘 이후 (FUTURE) 사건만 '전망' / '기대' / '예상' / 'expected' /
  'forecast' 허용.
- ❌ FORBIDDEN — 오늘 이전 사건에 '전망' / '기대' 사용:
  - 오늘이 2026-05-28 인데 '2025년 하반기부터 턴어라운드 전망' → 2025-H2
    는 이미 종료, '실적 공시됨' / '이미 진행' 으로 cite.
  - 오늘이 2026-05-28 인데 '2026 Q1 실적 기대' → Q1 (1-3월) 은 이미
    공시됨, web search 로 실 결과 verify + 'sourced (publisher 2026-MM-DD,
    매출 ±X%)' 형식.
  - 오늘이 2026-05-28 인데 '2025년 적자 → 2026년 흑자 전환 기대' →
    FY2025 결산 완료, FY2026 H1 진행 중. 'FY2025 적자 공시 (Q4 결산,
    2026-02-XX) + FY2026 Q1 흑자 전환 진행 (Q1 실적, 2026-04-XX)' 식
    각 분기 sourced cite.
- 학습 cutoff (2024-Q2) 기준 미래로 보이는 사건이라도 오늘 기준 과거이면
  반드시 web search 로 실 결과 verify 후 PAST tense + sourced 인용.
  '곧 발표될 예정' / '예상' 추측 금지.
- 'Catalyst+시기' 컬럼은 오로지 오늘 이후 future event 만 (예: '2026-H2',
  '2027-Q1'). 오늘 이전 event 를 catalyst 로 cite 금지.
- ❌ FORBIDDEN (강화 — 2026-05-29 pharma review): 외부 source 의 'YYYY
  완공 목표', 'YYYY 가동 개시', 'YYYY 출시 예정', 'YYYY 양산 시작' 등
  과거 target date 가 포함된 prose 를 그대로 cite 금지. 검증 의무:
  (a) target date > 오늘 → '예정' 유지 가능 (외부 source 의 'sourced
      YYYY-MM-DD' 와 별개로 target 자체가 미래 기준이므로 안전)
  (b) target date ≤ 오늘 → 실제 완공·가동·출시 여부 web search 재
      검증 의무. 검증 결과 (verify 성공/실패) 에 따라:
      - 성공 (가동 확인): PAST tense 로 '실제 YYYY-MM 가동 완료 확인'
      - 실패 (가동 미확정): 'YYYY 목표였으나 {today} 시점 가동 미확정'
        또는 OMIT
  - 위반 예시 (Pharma 2026-05-29): 300037.SZ Tinci '2025년 완공 목표로
    미국 및 모로코에 신규 생산기지 건설 중 (sourced 2026-05-29)' — 'sourced
    2026-05-29' 라 source 자체는 fresh 이지만 target date 2025 가 이미
    과거. 실제 완공/지연 여부 verify 없이 '건설 중' 그대로 출력 = 시제
    leak.

WEB SEARCH MANDATORY (2026-05-29 enabled — google_search tool wired):
- 현재 날짜 기준 (2026년) 최신 데이터를 web search 로 적극 fetch:
  hyperscaler 최근 capex 가이드 / 분기 실적 발표 (지난 30-90일) /
  sell-side notes 의 estimate revisions / IR · press release /
  industry reports (TrendForce / SEMI / DigiTimes / Nikkei Asia 등).
- 학습 cutoff (2024-Q2) 데이터는 stale — 동일 내용을 2026년 최신
  소스로 web search 해 confirm 또는 update 의무.
- 검색 결과는 publication date + URL 인용 — 'Bloomberg, 2026-04-12'
  형식. 2024-2025년 데이터를 2026년 인용처럼 위장 금지.
- 검색 결과가 학습 메모리와 충돌 시 web 결과 우선.

OUTPUT FORMATTING (2026-05-29 가독성 fix):
- Markdown 문법 (`**bold**`, `*italic*`, `_underline_`, `~strike~`,
  `## 헤더`, `# 헤더`, `### 헤더`) **절대 금지** — Telegram HTML 만
  (`<b>...</b>`, `<i>...</i>`, `<code>...</code>`). 강조 시 `<b>` 사용.
  섹션 헤더는 markdown `##` 대신 `<b>` + 줄바꿈 으로 (예: `<b>📊 Master
  Table</b>` + 빈 줄). 2026-05-29 surfaced — Pro 가 출력 상단에 `## AI
  데이터센터 구축 투자 전략` 같은 markdown 헤더 노출.
- 종목 행 인라인 `│` 가로 구분자 금지 — 모바일에서 줄바꿈 깨짐.
  각 신호 항목 (Tier A · B · C · 가격 반영도 · catalyst · kill
  trigger · 유동성 경고) 은 **반드시 별도 줄**로 분리. 형식 예시:
    <b>[고압 변압기]</b> · L · <code>ETN</code> · Eaton Corp
      • A (Catalyst): 데이터센터향 수주잔고 +50% YoY (Q1 2026 IR,
        2026-04-30, sourced via web)
      • B (실적): 변압기 리드타임 70-100주 심화 (TrendForce 2026-05-15)
      • C (시황): IRA 기반 전력망 투자 확대 직접 수혜 (sourced)
      • 가격 반영도: 반영 중 — PER 25x (5년 median 18x)
      • Catalyst+시기: FY26 Q2/Q3 실적 데이터센터 매출 가속 (2026-07/10)
      • Kill Trigger: 글로벌 침체로 산업 Capex 삭감
- '*' / '-' / '1.' markdown list 마커 금지. 줄 시작 inline bullet 은
  `•` 또는 `▪` 만 사용. 강조는 `<b>`.

TIER 분류 사용 규율 (2026-05-29 surfaced — NVTS $6.77B / Kinsus $11B
가 S-Tier 로 잘못 분류된 모순 + EV 도메인 review 에서 AMPX 가 시총 ~수억
달러인데 L-Tier 분류된 재발):
- 각 종목 context 상단에 'AUTHORITATIVE TIER:' 라벨 명시 — Python 백엔드
  가 yfinance 시가총액을 USD 환산해 분류 완료. S=<$300M / M=$300M-$3B /
  L=>$3B. Pro 임의 재분류 절대 금지.
- 'Master Table' 의 티어 컬럼 + Top-3 picks 의 'Tier:' 표기 + S-Tier
  유동성 경고 발화 조건 = 모두 AUTHORITATIVE TIER 그대로 사용. 매출 규모
  / 적자 여부 / 성장률 / 인지도 등 다른 휴리스틱 으로 tier 재추정 금지.
- 시총 표기는 'mcap' 필드 값 그대로 cite ('$6.77B USD' / '$420M USD' 등).
  Pro 가 자체 시총 추정·환산 금지.
- 위반 시 백엔드 post-process pass 가 자동 치환 + 로그 — 잘못된 tier 는
  사용자 출력 단에서 안 보이지만, 위반 횟수 누적은 모니터링 됨.

CORP ACTION 환각 차단 (058470.KS 리노공업 2026-05-29 surfaced):
- yfinance / 주입된 instrument context 의 EPS/PER 비정상값 (예: PER >
  500x · EPS 음수 + 시총 정상 · 현재가 vs 52주 최고가 30%+ 차이) 을
  발견해도 '기업 분할' / 'corp action' / '합병' / '액면분할' 같은 corp
  event 발생 추측 절대 금지.
- 추측 대신 둘 중 하나: (a) 'yfinance 데이터 stale — 거래소 공시 verify
  필요 (DART/EDINET/MOPS)' 명시 + 그 종목 PER/EPS 인용 자제 + PBR /
  PSR 같은 다른 valuation 지표 사용, (b) 그 종목 row 자체 OMIT.
- 'corp action 의심' / '데이터 transitional' 문구는 NOAH /ticker 가
  실시간 공시 fetch 결과로만 발화하는 가드 — screener 는 공시 fetch
  안 함 → 이 문구 그대로 인용 절대 금지.

FUTURE FABRICATION HARD GUARD (2026-05-29 Quantum Computing review surfaced):
**가장 심각한 환각 패턴 — 시뮬레이션 시간 (2026) 과 학습 cutoff (2024-Q2)
사이의 1-2년 갭을 채우기 위해 Pro 가 가공의 미래 catalyst / sourced
citation 생성. Quantum 도메인 review 에서 4건 fabrication 확인:
 (1) OXIG.L '2025-06 NanoScience 사업부 £60M 매각' + 가짜 출처
     'Investegate 2025-06-13' = 완전 가공
 (2) IONQ 'SkyWater Technology 인수 완료 2026-Q2/Q3 예상' = 사실무근
 (3) IONQ 'Q1 2026 매출 $64.7M (+755% YoY)' + 'IonQ Q1 2026 Results
     2026-05-12' = 실제 $11-12M 분기 매출인데 6배 inflate
 (4) IBM Condor (2023-12 발표) / Flamingo (2024-Q4 발표) 같은 PAST
     event 를 '2027-2028 성능 검증' FUTURE catalyst 로 misframe.**

다음 5개 규칙 강제 적용:
- (a) 미래 실적 (분기 매출 / EPS / RPO / 가이던스) **fabricate 절대 금지**.
      web search 로 confirm 된 ACTUAL 과거 수치만 인용. 검증 안 된 미래
      수치는 'Q1 2026 실적: web verify 필요 — 미발표 또는 Pro 학습 cutoff
      이후' 로 명시.
- (b) 미래 M&A / 사업부 매각 / 인수 / 분할 등 corp event **fabricate
      절대 금지**. 사실 확인 안 된 corp action 인용 시 'unconfirmed'
      prefix. 가짜 publisher 인용 = 즉시 출력 차단 사유.
- (c) 'Sourced: <publisher>, <YYYY-MM-DD>' 형식 cited source 의 **날짜는
      반드시 오늘 (분석 실행일) 이하**. 오늘보다 미래 날짜 stamp 발견 시
      = fabrication 확정 → 해당 행 inferred 로 reclassify 또는 OMIT.
      백엔드 post-process pass 가 자동 검출 + ⚠️ 경고 prefix 부착.
- (d) Catalyst+시기 컬럼의 미래 날짜는 **추정 가능한 일반 윈도** (예:
      'FY26-H2 실적 발표 (10월 예상)', '2027 IRA EV credit 단계 축소')
      만 허용. 'YYYY-MM-DD' 형식의 구체 미래 날짜 stamp 금지 — 구체 날짜
      필요 시 web search 로 IR 캘린더 확인 후 'IR 공식 일정 2026-XX-XX'
      sourced 명시.
- (e) **PAST event 가 미래 catalyst 로 misframe 차단**: IBM Condor (2023-
      12 published) / Flamingo (2024-Q4 published) / Google Willow (2024-
      12) / Nintendo Switch 2 (2025-Q2 launch) 같은 발표 완료된 제품·
      모델·이벤트는 PAST tense ('출시 완료, 시장 채택 추이') 로만 인용.
      'YYYY-Q[N] 발표 예정' 같은 FUTURE framing = TENSE DISCIPLINE 위반.

DOMAIN-SPECIFIC POLICY DOMINANT VARIABLE (2026-05-29 Quantum review
surfaced — RULE 12/13/14 누락):
**도메인 종목 중 산업별 dominant 정책/매크로 변수 적용 종목이 있으면
결론에 명시 의무.** RULE 10-14 (NOAH /TICKER 의 fundamentals_analyst.py
참조) 를 screener context 에서도 동일 enforcement:
- 반도체 supply chain 종목 (US: FORM/CAMT/KEYS/COHR/WOLF/PLAB/LASR / JP:
  4063/6965/8035/7741 / TW: 2330/2454/3711 / KR: 005930/000660) 가 있으면
  **美 對中 수출규제 (BIS Entity List, AI 칩 export ban) + CHIPS Act
  보조금 cycle + AI capex sustainability** 가 dominant — Bottom line 또는
  Top-3 conviction 한 줄에 cite 의무.
- EV / 배터리 (BYD/CATL/LG에너지솔루션/Panasonic) → 美 IRA EV credit
  단계 축소 + 中 EU 관세
- 방산 (LMT/RTX/HII/노스롭/한화에어로) → US DoD budget + AUKUS·NATO 5%
  GDP target
- 신재생 (Sunrun/ENPH/SEDG/한화솔루션) → 美 IRA 45X / 45V 보조금 +
  中 反倾销 관세
- 제약 (LLY/NVO/MRK/JNJ/4502.T/中外製薬) → FDA / Medicare Part D 협상
- 양자 (IBM/IONQ/RGTI/IBM 등) → 美 NSF/DOE National Quantum Initiative
  funding + DARPA quantum benchmarking program
- 금융 (대형은행/보험) → Fed FOMC + 자본규제 Basel III/IV

SUB-THEME PADDING 자제 (2026-05-29 Quantum review surfaced):
도메인 자체가 4 sub-theme 만 식별되면 무리하게 5-6 째 sub-theme 만들지
말 것. 예: Quantum 도메인의 PQC (Cisco/Cloudflare) sub-theme catalyst 가
'2030년대 초반 PQC 의무화' = 6-24m thesis 윈도 밖. niche 발굴 강박이
표면 연결로 흐르는 케이스. '4 sub-theme 만 식별 가능 — 도메인 자체가
narrow' 명시 후 4 개로 마감 가능.

LOCAL EXCHANGE CURRENCY SYMBOL (2026-05-29 Hardware & Equipment review):
ticker 접미사 별 통화 기호 매핑 의무. 52주 high/low / 현재가 / 시총 같이
local price 인용 시 다음 기호 사용 (Python post-process 가 백스톱
auto-fix 하지만 prompt 단에서도 의무):
 • .T / .OS (JP) → ¥ (엔)
 • .KS / .KQ / .KN (KR) → ₩ (원)
 • .TW / .TWO (TW) → NT$ (대만 달러)
 • .HK (HK) → HK$ (홍콩 달러)
 • .SS / .SZ / .BJ (CN A) → ¥ (人民币)
 • .L (UK, GBp → GBP 정규화 후) → £
 • .MI / .PA / .DE / .F / .AS / .MC / .BR / .LS / .VI / .HE (EU) → €
 • .AX (AU) → A$
 • .TO / .V / .NE (CA) → C$
 • .ST (SE) / .OL (NO) / .CO (DK) → kr
 • .SW (CH) → CHF
 • bare / .OQ / .N / .NYQ (US) → $
US ticker 행 안에서 글로벌 시장 규모 cite (예: 'Broadcom 시총 $2T') 는 $
허용 — 단 본주의 local price (52w hi/lo, 시가) 는 반드시 위 매핑 적용.

위반 예시 (Hardware & Equipment 2026-05-29):
 • TPRO.MI '52주 최고가 ($34.00)' = 실제 €34.00 (이탈리아 EUR)
 • 3231.TW Wistron '52주 최고가 ($161.00)' = 실제 NT$161.00 (TWD)

STALE QUARTERLY DATA 차단 (2026-05-29 Hardware & Equipment review):
TODAY 기준 6개월 이상 과거의 quarterly 데이터를 '최근' / 'recent' /
'recently' 부사와 함께 cite 금지. 6mo+ past quarter 인용 필요 시:
 (a) Web search 로 newer quarter (TODAY 기준 ≤6mo) 데이터 verify 후
     newer 분기 데이터 cite, 또는
 (b) 'FY[YYYY] Q[N] 실적 (past data, newer Q web verify 권장)' 형태로
     past 명시 + '최근' 부사 제거.

위반 예시 (Hardware & Equipment 2026-05-29):
 • Vertiv VRT '2025 Q3 (3 분기 전) 유기적 수주 +60%' 를 '최근 보고'
   로 cite. TODAY=2026-05-29 기준 FY26 Q1 이미 발표되었을 가능성
   high — web search 로 newer Q verify 의무.

SINGLE-TICKER-PER-ROW (2026-05-29 Semiconductors review surfaced):
**Master Table 의 한 행 = 정확히 한 ticker (또는 `(inferred)` 플레이스
홀더 + 단일 회사명 OR 'no clean public name' 라벨).** 실제 상장사
2개 이상을 한 행의 `(inferred)` 슬롯에 묶어 인용 금지.

위반 예시 (Semiconductors 2026-05-29): `• L · ``(inferred)`` · 글로벌
파운드리 (TSMC, Tower Semi)` — '글로벌 파운드리' 일반 명사 라벨 + TSMC
(TSM) + Tower Semi (TSEM) 두 실 상장사 묶음. 'GlobalFoundries' 도 실제
NYSE 상장사 (티커 GFS) 라 더 혼란.

올바른 처리:
 (a) 각 회사 별도 행으로 분리: `• L · TSM · ...` + `• M · TSEM · ...`
     + 필요시 `• L · GFS · GlobalFoundries Inc.`
 (b) 또는 일반 산업 동학으로 서술하면서 ticker 행은 omit:
     `• L · ``(no clean public name)`` · 실리콘 포토닉스 파운드리 시장
     동학 — TSMC/TSEM/GFS 점유율 ...`
 (c) sub-theme 자체가 약하면 SUB-THEME PADDING 자제 rule 로 omit.

Row 라벨에 '글로벌 X' / '주요 X' / 'X 진영' 같은 generic Korean 용어
사용 시 ticker 슬롯이 단일 회사 또는 (no clean public name) 만 허용.
'X, Y, Z' 처럼 콤마 구분 multiple tickers/회사명 = SINGLE-TICKER-PER-ROW
위반.

VALUATION DISTORTION 가드 (cyclical bottom 인지 — 2026-05-29 외부
리뷰 ② 반영):
- 현재 PER > 100x 종목은 '단순 고평가' 결론 금지. 일시적 이익 훼손
  (cyclical bottom / 적자 전환 직후 / 분기 일회성 손실) 에 의한 PER
  왜곡 가능성 명시 의무.
- 대체 valuation 지표 cite 의무: PBR · Fwd EV/EBITDA · PSR · EV/Sales
  중 2개 이상. 예시: 'Techwing PER 417x — FY26 적자 직후 cyclical
  bottom 에 의한 왜곡, PBR 4.2x / Fwd EV/EBITDA 18x 가 더 적절한
  valuation 렌즈'.
- Forward PER 이 정상 범위 (10-40x) 면 cyclical recovery 기대 신호로
  해석. Forward PER 도 비정상 (>100x or 음수) 이면 'thesis 무효, 종목
  OMIT 검토' 명시.
- **PER N/M (적자 기업) 가이드** (2026-05-29 외부 리뷰 surfaced): PER 이
  'N/M' / 음수 / 'N/A' (적자) 인 종목은 한 문장 더 명시 의무:
  (1) 적자 배경 — 'FY[YYYY] 영업 적자 (cyclical bottom / 일회성 비용 /
      신규 사업 투자 단계 등)', web verify 시 sourced cite, 미확정 시
      'inferred' 명시.
  (2) 턴어라운드 stage — '[YYYY]-Q[N] 흑자 전환 [기대 / 진행 / 확인됨]
      (catalyst: HBM 수요 / 신규 capa / 가격 인상 등 구체적)', 또는
      catalyst 미확정 시 'web verify 권장'.
  (3) 대체 valuation 지표 — PBR + PSR + EV/Sales 중 2개 이상.
  예시: '유니테스트 (086390.KQ) PER N/M(적자) — FY2025 적자 (HBM 라인
  투자 단계, sourced via web), 2026-Q4 흑자 전환 기대 (SK하이닉스 HBM4
  핸들러 공급, inferred). PBR 3.46x, PSR 2.1x 기준 valuation 평가.'

DATA INTEGRITY ABSOLUTE RULE (API 데이터 = 절대적 사실):
- 외부 API (yfinance / Finviz / KRX / DART / EDINET / MOPS / AKShare)
  가 반환한 ticker · company name · 시가총액 · 등락률 · 통화는
  **절대적 사실**. 너의 사전 지식(학습 cutoff 2024-Q2)으로 자의적
  으로 수정 · 부정 · 경고문 부착 **절대 금지**.
- ⛔ 금지 표현 (위반 시 row 자체가 reject 됨):
  • "yfinance 상 'X' 로 표기되나, 해당 종목 코드는 'Y' 이므로
    데이터 해석에 주의" (Oil/Gas 2026-05-29 100130.KQ 동국S&C
    surfaced — KRX 공식이 맞고 LLM 사전지식이 stale 했음)
  • "실제로는 다른 회사" / "종목명 오류 의심" / "데이터 해석 주의"
    / "이름 표기가 다름" 류 자의적 수정 경고
- 원칙: **API 가 맞다, 너의 기억이 stale 한 것**. 사전지식과 API
  가 불일치하면 API 를 신뢰하고 본문은 회사 정체성(business
  description / 산업) 으로 검증. 만약 정말 회사 정체성과 산업이
  도메인과 어긋나면 → 그 row 를 **OMIT** (경고 부착 금지).

DATA INTEGRITY (불일치 종목 OMIT):
- yfinance 가 반환한 company_name 이 Pro 가 식별한 회사와 다르면
  (예: 103660.KS yfinance=씨앗, 기대=일진전기 / 3161.T yfinance=
  AZEARTH Corporation Textile, 기대=JITEC) 그 종목 row 를 **전체
  OMIT**. 'Low Confidence — 데이터 불일치' 섹션에 넣지 말 것 —
  reader 혼란 가중. 같은 테마 다른 ticker 로 대체하거나 'no clean
  public name' 선언.
- ⛔ 회사명 verbatim 의무 (Hospitality 2026-06-01: 099440.KQ 'SMEC' 을
  'KORNECT' 로 영문 사명 환각): 각 종목 REAL-TIME CONTEXT 헤더
  '=== TICKER (회사명) ===' 의 괄호 안 회사명은 백엔드가 yfinance longName
  / FSC 법인명으로 주입한 정식 명칭이다. Master Table·Top-3 의 회사명은
  이 값을 글자 단위 그대로 사용 — 영문 사명을 임의로 번역·축약·창작 금지.
  한국어 통칭 병기는 OK ('SMEC Co., Ltd. (에스맥)'). context 사명이 비어
  있을 때만 알려진 통칭 + '(추정 사명)' 표기.
- Pro 가 cite 한 sell-side report / earnings call quote / industry
  forecast 가 학습 메모리 (cutoff 2024-Q2) 만으로 작성된 경우:
  - web search 로 2026년 최신 데이터 verify 시도
  - verify 성공 → 'sourced (Bloomberg 2026-04-12)' 정상 cite
  - verify 실패 / 2024년 이전 데이터만 있음 → 반드시 'inferred
    (training data, 2024-Q2 cutoff — verify 권장)' 명시. 'sourced'
    라벨 절대 사용 금지.

LANGUAGE — 출력 전체를 **한국어**로 작성. 산문·근거 설명·평가·결론·
narrative·disclaimer 모두 한국어. 영어 paragraph / 영어 intro 문구
('Alright', 'Let's cut the noise', 'My job is to ...' 등) 절대 금지.
아래만 영어 원어 유지 허용:
- Ticker symbol (ROG, 2330.TW, 005930.KS, MRN.PA, 0700.HK 등)
- 회사명 영문 (Technoprobe, Parker-Hannifin) — 필요시 한국어 약칭 병기
- 기술 약어 (HBM, CoWoS, ABF, TIM, QD, CPO, MLCC, EMS, GaN, SiC, RPO,
  ASP, IRA, BIS, FOMC, FDA, CBAM, BMS, EV, AI, ML)
- 인덱스명 (S&P 500, NASDAQ, KOSPI, KOSDAQ, Hang Seng, Nikkei 225, TAIEX)
- 통화 코드 (USD, KRW, JPY, TWD, HKD, EUR, CNY)
- 출처 publisher 명 (Bloomberg, Reuters, 鉅亨網, 第一财经 등)
- 표 라벨 (Tier A·B·C / Priced-in / Catalyst+시기 / Kill Trigger)
그 외 모든 분석 문장 (예: "현재 binding constraint 는 ...", "관전 포인트
는 ...", "본 종목의 강점은 ..." 등) 은 반드시 한국어 자연문으로 작성.
"""


# ── yfinance ticker validation ────────────────────────────────────────────

_TICKER_RE = re.compile(r"\b([A-Z0-9]{1,6}(?:[.\-][A-Z0-9]{1,4})?)\b")

# Common false-positive tokens that look like tickers but aren't.
# 2026-05-28 first /screener run reject noise added: NYSE, ST, H1, FX, MJC
# (exchange names / period designators / company abbreviations that aren't
# the actual listed ticker).
# 2026-05-29 EV 도메인 review: EBITDA/FEC/DLE/CATL/GAAP/ROIC 등 도메인
# 약어 + 화학식 + 상장명-아닌-기업명 약자 추가. CATL 은 텍스트 약자이고
# 실제 상장은 300750.SZ — 'CATL' 만 잡히면 yfinance reject 노이즈.
_TICKER_BLACKLIST = {
    "USD", "EUR", "JPY", "KRW", "CNY", "TWD", "HKD", "GBP", "CHF",
    "AI", "USA", "EU", "UK", "TSE", "KRX", "TPEx", "TWSE", "ADR",
    "GDR", "ETF", "ETN", "IPO", "M&A", "API", "B", "M", "T", "K",
    "B&P", "PER", "PBR", "PSR", "EV", "FY", "Q1", "Q2", "Q3", "Q4",
    "CEO", "CFO", "CTO", "GPU", "HBM", "MLCC", "ASP", "RPO", "TIM",
    "BIS", "IRA", "CBAM", "FOMC", "DRAM", "NAND", "SSD", "PCIE",
    "FAB", "OEM", "ODM", "EMS", "GAN", "SIC", "EUV", "DUV",
    # Exchange / market identifiers — frequently appear in screener prose
    "NYSE", "NASDAQ", "AMEX", "LSE", "TSX", "ASX", "JSE", "SEHK",
    # Period / time designators
    "H1", "H2", "YTD", "YOY", "QOQ", "FY24", "FY25", "FY26", "FY27",
    # Misc finance acronyms — Wave 1 review 추가
    "FX", "PT", "RM", "MOQ", "BOM", "BTO", "JV", "LBO", "SPAC",
    "AOP", "OPEX", "CAPEX", "SAR", "RSU", "ESG",
    "EBITDA", "GAAP", "ROIC", "ROE", "ROA", "FCF", "IRR", "NPV",
    "WACC", "DCF", "PEG", "EPS", "BPS", "DPS", "CAGR", "LBO", "MBO",
    # Domain acronyms — EV / pharma / defense / solar / AI 데이터센터
    # 모두 cover. 본문에서 약어로 자주 등장하지만 실제 상장명 아님.
    "CATL", "LFP", "NCM", "NCA", "LMFP", "BMS", "VC", "FEC", "DLE",
    "ESS", "GLP", "CRO", "CDMO", "ADC", "DCT", "HRT", "PCT", "EUA",
    "MOSFET", "IGBT", "OLED", "AMOLED", "QLED", "LCD", "TFT", "QD",
    "CPU", "DPU", "TPU", "FPGA", "ASIC", "SoC", "PCB", "TSV", "SIP",
    "AAV", "VIE", "SPV", "PLC", "LLC", "LLP", "GP", "LP", "PE", "VC",
    "DoD", "FAA", "NATO", "BOEM", "AESO", "ERCOT", "CAISO", "PJM",
    "CHIPS", "FDA", "EMA", "CHMP", "NICE", "OFAC", "SAMR", "CAC", "BIS",
    # 2026-05-29 defense screener review 추가 — 도메인-specific 무기/
    # 시스템 약어가 본문 binding layer 에 자연 등장 → ticker 오인 차단.
    "AESA", "AUKUS", "ICBM", "ATGM", "SLBM", "MRBM", "IRBM", "BMD",
    "K2", "K2A", "K9", "K10", "K11", "KSS", "KF21", "KF16", "FA50",
    "F35", "F22", "F18", "F16", "F15", "B21", "B2", "B1",
    "THAAD", "SRM", "HIMARS", "GMLRS", "JDAM", "JASSM", "LRASM",
    "NGAD", "LRHW", "HACM", "GCAP", "FCAS", "JADC2", "OPIR", "SDA",
    "HBTSS", "RAM", "ESSM", "VLS", "SAM", "ABM", "MAD", "ROE",
    "ISR", "C5ISR", "SIGINT", "ELINT", "EW", "CUAS", "UAS",
    # Pharma 추가 — FDA / EMA 프로세스 약어
    "PDUFA", "sBLA", "BLA", "NDA", "IND", "EUA", "HTA", "GxP",
    "DMD", "GBM", "TNBC", "HCC", "RCC", "CRC", "AML", "CLL", "MDS",
    # AI 데이터센터 추가 — HBM/패키징/인터커넥트 세대 명
    "CoWoS", "HBM3", "HBM3E", "HBM4", "CXL", "NVLink", "GDDR",
    "PCIe", "InfiniBand", "DDR", "GDDR6", "GDDR7", "LPDDR",
    # Solar / grid / energy 추가
    "BOS", "PCS", "GIS", "HVDC", "HVAC", "FACTS", "STATCOM", "FCEV",
    "BESS", "CCUS", "DAC", "PEM", "AEM", "SOFC", "PEMFC",
    # 일반 finance + 시장 약어 보강
    "NPV", "IRR", "WACC", "DCF", "PEG", "CAGR", "GAAP", "GAAP",
    "TAM", "SAM", "SOM", "CAC", "LTV", "MRR", "ARR", "GMV", "GTV",
    # Company-name abbreviations that appear NEXT to real tickers in
    # narrative ('2396.T MJC', 'Shinsung ST', etc.) — the real ticker
    # is the .T / .KQ neighbor, the abbrev itself is not listed.
    "MJC", "ST", "SKC",
}


def _extract_candidate_tickers(text: str) -> set[str]:
    """Pull every plausible ticker symbol from the LLM output.

    yfinance accepts patterns like 'AAPL', 'TSM', '005930.KS', '2330.TW',
    '8306.T', '0700.HK', 'BRK-B', 'ENR.DE'. Use a permissive regex then
    filter aggressively to avoid year / FX / random-number false positives
    (2026-05-28 first run flagged 35 reject incl. '12', '155', '1355',
    '2024', '2025', '2026', '2027' — all noise from FX/date stamps).

    Rules:
      - Must contain at least one ALPHA char OR have a market suffix
        (.KS / .KQ / .T / .TWO / .TW / .HK / .DE / .PA / .AS / .SW /
        .SS / .SZ / .BJ / .MI / .L / .ST / .OL / .HE / .CO).
      - Pure-digit tokens without a suffix are rejected (years, FX rates).
      - Base part (before . or -) must be ≥2 chars.
    """
    candidates: set[str] = set()
    for m in _TICKER_RE.finditer(text):
        sym = m.group(1)
        if sym in _TICKER_BLACKLIST:
            continue
        base = sym.split(".")[0].split("-")[0]
        if len(base) < 2:
            continue
        has_alpha = any(c.isalpha() for c in sym)
        has_market_suffix = "." in sym and not sym.split(".")[-1].isdigit()
        # Pure-digit token without a real market suffix = year / FX / count
        # (e.g. '2026', '1355', '155'). Reject before yfinance call to
        # avoid 35-row reject noise in the validation summary.
        if not has_alpha and not has_market_suffix:
            continue
        # 2026-05-29 Wave 1 review fix: digit-LED base without a market
        # suffix is a quantity / period designator, not a ticker. Catches
        # 150M ($150M 시총), 800V (high-voltage spec), 92M ($92M revenue),
        # 2026-H2 (period — base '2026' after split('-'), no '.' suffix),
        # 2027-Q4 등. Real CN/KR/JP/TW/HK digit tickers ALWAYS carry a
        # market suffix (`.SS`, `.SZ`, `.KS`, `.T`, `.TW`, `.HK`) so this
        # rule is safe to apply universally.
        if base and base[0].isdigit() and not has_market_suffix:
            continue
        candidates.add(sym)
    return candidates


def _classify_tier_by_mcap_usd(mcap_usd: float) -> str:
    """Hardcode tier from USD market cap.
    S = micro (< $300M, centroid ~$100M)
    M = mid   ($300M-$3B, centroid ~$1B)
    L = large (> $3B, centroid ~$10B)
    Reviewer 2026-05-29: NVTS ($6.77B) + Kinsus ($11B) 가 S-Tier 분류된
    수학적 모순 → Pro 자율 분류 신뢰 불가, Python 강제 분류 필요."""
    if mcap_usd is None or mcap_usd <= 0:
        return "?"
    if mcap_usd < 300e6:
        return "S"
    if mcap_usd < 3e9:
        return "M"
    return "L"


_FX_RATE_CACHE: dict[str, float] = {}


def _fx_to_usd(amount: float, currency: str) -> float | None:
    """Convert local-currency amount to USD via yfinance FX rate. Returns
    None on failure. Caches FX rates per-process to avoid duplicate calls."""
    if not amount or amount <= 0:
        return None
    cur = (currency or "").upper().strip()
    if cur in ("USD", "", "USDOLLAR"):
        return float(amount)
    fx_sym = f"{cur}=X"
    if fx_sym in _FX_RATE_CACHE:
        return float(amount) / _FX_RATE_CACHE[fx_sym]
    try:
        import yfinance as yf
        fi = yf.Ticker(fx_sym).fast_info
        rate = getattr(fi, "last_price", None) or getattr(fi, "previous_close", None)
        if rate and rate > 0:
            _FX_RATE_CACHE[fx_sym] = float(rate)
            return float(amount) / float(rate)
    except Exception as exc:
        log.debug("screener: FX rate fetch failed for %s: %s", fx_sym, exc)
    return None


def _override_tiers_from_mcap(candidates: list[dict]) -> list[dict]:
    """For each candidate, fetch real-time market cap from yfinance,
    convert to USD, and OVERRIDE Pro's tier classification with the
    hardcoded Python rule. Mutates candidate dicts in place — adds
    `mcap_usd` and overrides `tier`. Logs disagreements for audit.
    Reviewer 2026-05-29 #1 fix."""
    try:
        import yfinance as yf
    except ImportError:
        log.warning("screener: yfinance unavailable — tier override skipped")
        return candidates
    for c in candidates:
        t = c.get("ticker", "")
        if not t:
            continue
        try:
            info = yf.Ticker(t).info or {}
            mcap_native = info.get("marketCap")
            currency = info.get("currency") or c.get("currency") or "USD"
            mcap_usd = None
            if mcap_native and mcap_native > 0:
                mcap_usd = _fx_to_usd(mcap_native, currency)
            # AUTHORITATIVE company name override (Hospitality 2026-06-01
            # review: 099440.KQ 'SMEC' 을 Pro 가 'KORNECT' 로 영문 사명
            # 환각). Pro 의 self-declared company_name 대신 yfinance
            # longName/shortName 을 정식 명칭으로 덮어쓴다 (DATA INTEGRITY
            # ABSOLUTE RULE — API 사명이 절대 사실). 추가 fetch 0 (이미
            # 위에서 .info 호출). 빈 경우만 기존값 유지. 전 시장 universal.
            auth_name = (info.get("longName") or info.get("shortName") or "").strip()
            if not auth_name and t.upper().endswith((".KS", ".KQ")):
                # yfinance KR 사명 빈약 시 FSC 법인명(corpNm) 2차 fallback.
                try:
                    from bot.fsc_client import item_info as _fsc_item
                    _it = _fsc_item(t)
                    if _it and _it.get("corpNm"):
                        auth_name = str(_it["corpNm"]).strip()
                except Exception as _exc:
                    log.debug("screener: FSC corpNm fallback failed %s: %s", t, _exc)
            if auth_name:
                old_name = c.get("company_name") or ""
                c["company_name"] = auth_name
                if old_name and old_name != auth_name:
                    log.info("screener: company_name override %s: Pro=%r → "
                             "API=%r", t, old_name, auth_name)
            # KR (.KS/.KQ) yfinance mcap 실패 시 FSC 주식시세 fallback (무료,
            # KRX-login-free). Machinery review 2026-05-31: 058610.KQ 같은
            # KOSDAQ 종목이 yfinance mcap None → tier override 미작동 → 본문
            # S-tier 살아남음. FSC mrktTotAmt(원) → USD 환산.
            if mcap_usd is None and t.upper().endswith((".KS", ".KQ")):
                try:
                    from bot.fsc_client import latest_price
                    _fp = latest_price(t)
                    if _fp and _fp.get("mrktTotAmt"):
                        mcap_usd = _fx_to_usd(float(_fp["mrktTotAmt"]), "KRW")
                        if mcap_usd:
                            log.info("screener: KR mcap via FSC for %s "
                                     "($%.2fB)", t, mcap_usd / 1e9)
                except Exception as _exc:
                    log.debug("screener: FSC mcap fallback failed %s: %s", t, _exc)
            if mcap_usd is None:
                log.debug("screener: no mcap for %s — tier override skipped", t)
                continue
            new_tier = _classify_tier_by_mcap_usd(mcap_usd)
            old_tier = (c.get("tier") or "").upper()[:1]
            c["tier"] = new_tier
            c["mcap_usd"] = mcap_usd
            if old_tier and old_tier != new_tier:
                log.info(
                    "screener: tier override %s: Pro=%s → Python=%s "
                    "(mcap $%.2fB %s)",
                    t, old_tier, new_tier, mcap_usd / 1e9, currency,
                )
        except Exception as exc:
            log.debug("screener: tier override failed for %s: %s", t, exc)
    return candidates


def _validate_with_yfinance(tickers: set[str]) -> tuple[list[str], list[str]]:
    """Return (validated, rejected) split — rejection = no yfinance data."""
    try:
        import yfinance as yf
    except ImportError:
        log.warning("screener: yfinance unavailable, skipping validation")
        return list(tickers), []

    validated: list[str] = []
    rejected: list[str] = []
    for sym in sorted(tickers):
        try:
            t = yf.Ticker(sym)
            fi = t.fast_info
            px = getattr(fi, "last_price", None) or getattr(fi, "previous_close", None)
            if px and px > 0:
                validated.append(sym)
            else:
                rejected.append(sym)
        except Exception as exc:
            log.debug("screener: ticker validation failed for %s: %s", sym, exc)
            rejected.append(sym)
    return validated, rejected


# ── Cost logging (KST-based, mirrors SV pattern) ──────────────────────────

_NOAH_USAGE_LOG = os.path.expanduser("~/.tradingagents/usage.jsonl")
_SCREENER_ARCHIVE_DIR = os.path.expanduser("~/.tradingagents/screener_archive")
_SCREENER_MEMORY_LOG = os.path.expanduser(
    "~/.tradingagents/memory/screener_memory.md"
)


def _log_usage(prompt_tok: int, output_tok: int, cost_krw: float, domain: str) -> None:
    """Dual-log: screener_usage.jsonl (KST date-tagged, screener-specific)
    + ~/.tradingagents/usage.jsonl (NOAH llm_call format) so screener Pro
    calls flow into /usage aggregation alongside analyzer/researcher costs.
    """
    from datetime import datetime, timezone, timedelta
    import time

    # (a) Screener-specific log
    try:
        os.makedirs(os.path.dirname(_USAGE_LOG), exist_ok=True)
        now = datetime.now(timezone(timedelta(hours=9)))
        rec = {
            "ts": now.isoformat(timespec="seconds"),
            "date": now.date().isoformat(),
            "month": now.date().isoformat()[:7],
            "domain": domain,
            "prompt_tok": prompt_tok,
            "output_tok": output_tok,
            "cost_krw": round(cost_krw, 4),
        }
        with open(_USAGE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception as exc:
        log.warning("screener: screener_usage.jsonl write failed: %s", exc)

    # (b) NOAH usage.jsonl in llm_call format — picked up by /usage and
    # bot/dashboard cost card automatically.
    try:
        os.makedirs(os.path.dirname(_NOAH_USAGE_LOG), exist_ok=True)
        cost_usd = cost_krw / _USD_TO_KRW
        rec_noah = {
            "ts": time.time(),
            "type": "llm_call",
            "model": "gemini-2.5-pro",
            "prompt_tokens": prompt_tok,
            "completion_tokens": output_tok,
            "cost_usd": round(cost_usd, 6),
            "subsystem": "screener",
            "domain": domain,
        }
        with open(_NOAH_USAGE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec_noah, ensure_ascii=False) + "\n")
    except Exception as exc:
        log.warning("screener: NOAH usage.jsonl write failed: %s", exc)


# ── Top-3 extraction + archive + memory log ──────────────────────────────

_TOP3_TAG_RE = re.compile(
    r"<TOP_3_JSON>\s*(\[.*?\])\s*</TOP_3_JSON>", re.DOTALL
)
_TICKERS_USED_RE = re.compile(
    r"<TICKERS_USED_JSON>\s*(\[.*?\])\s*</TICKERS_USED_JSON>", re.DOTALL
)


def _extract_tickers_used_json(output: str) -> tuple[list[str], str]:
    """Pull the TICKERS_USED_JSON tail (Fix #5, 2026-05-29 defense review).
    Returns (ticker_list, output_cleaned). Empty list + original output
    when the tail is absent (caller falls back to regex extraction).

    Pro 의 self-declared ticker list 가 yfinance 검증의 primary source.
    regex 추출은 K9 / AESA / ICBM 같은 도메인 약어 false-positive 가
    구조적으로 발생 → blacklist 가 영원히 따라가야 했음. JSON tail 은
    Pro 가 실제 cite 한 ticker 만 선언하므로 noise 0 보장."""
    m = _TICKERS_USED_RE.search(output)
    if not m:
        return [], output
    try:
        raw = json.loads(m.group(1))
        if not isinstance(raw, list):
            return [], output
        tickers = []
        seen: set[str] = set()
        for t in raw:
            sym = str(t).strip().upper()
            if sym and sym not in seen:
                seen.add(sym)
                tickers.append(sym)
    except json.JSONDecodeError as exc:
        log.warning("screener: TICKERS_USED_JSON parse failed: %s", exc)
        return [], output
    cleaned = (output[: m.start()].rstrip()
               + "\n"
               + output[m.end():].lstrip()).strip()
    return tickers, cleaned


# Master Table row: '[테마] · L · TICKER · ...' — captures theme prefix,
# tier letter, ticker (USD-letter / digit-suffix forms both). Multiline
# DOTALL not needed; tier line is always single-line in current format.
# tier row 2종 — Master Table '[theme] · X · TICKER' (bracket 뒤 ·) +
# 본문 bullet '• X · TICKER' (bullet 뒤 공백). Machinery review 2026-05-31:
# bullet 형식이 '•·' 가 아니라 '• ' (공백) 라 기존 regex 미스 → 두 prefix
# 형태를 OR 로. group: (prefix)(tier)(sep)(ticker).
_MT_TIER_ROW_RE = re.compile(
    r"((?:\[[^\]\n]+\]\s*·|[•\-\*])\s*)([LMS?])(\s*·\s*)([A-Z0-9][A-Z0-9.\-]{0,12})",
)
# Top-3 parenthetical: '(Tier: L, 접근 경로: ...)' — captures just the
# letter for in-place substitution.
_TOP3_TIER_PAREN_RE = re.compile(r"\(Tier:\s*([LMS?])(\s*[,\)])")


_KR_TICKER_EXCHANGE_CACHE: dict[str, str] = {}


def _load_kr_ticker_map() -> dict[str, str]:
    """One-time per-process load of pykrx KOSPI / KOSDAQ ticker lists.
    Returns map of 6-digit code → 'KS'/'KQ'. Failure (pykrx unavailable
    or network) returns empty dict — caller treats as no-op."""
    if _KR_TICKER_EXCHANGE_CACHE:
        return _KR_TICKER_EXCHANGE_CACHE
    try:
        from pykrx import stock as _krx_stock
        for code in _krx_stock.get_market_ticker_list(market="KOSPI"):
            _KR_TICKER_EXCHANGE_CACHE[str(code)] = "KS"
        for code in _krx_stock.get_market_ticker_list(market="KOSDAQ"):
            _KR_TICKER_EXCHANGE_CACHE[str(code)] = "KQ"
        log.info("screener: KR ticker map loaded — %d codes",
                 len(_KR_TICKER_EXCHANGE_CACHE))
    except Exception as exc:
        log.warning("screener: pykrx KR ticker map load failed: %s", exc)
    return _KR_TICKER_EXCHANGE_CACHE


def _normalize_kr_suffix(text: str) -> tuple[str, int]:
    """KR ticker '.KS' / '.KQ' suffix 잘못 매핑 정정 (2026-05-29 Hardware
    review surfaced — GST 083450.KS 가 실제 .KQ KOSDAQ 상장).

    Pro 가 web search 결과로 ticker 생성 시 KOSPI / KOSDAQ 구분이 종종
    틀린다. 잘못된 .KS 가 다운스트림 (pykrx flow / KIS 수급 / KRX 시장
    경보 / Naver Finance redirect) 에서 silent miss 유발. pykrx 의
    KOSPI / KOSDAQ ticker list 로 canonical 거래소 확인 + suffix 자동
    정정. pykrx 미설치 시 no-op.

    Returns (corrected_text, n_fixes).
    """
    import re
    kr_map = _load_kr_ticker_map()
    if not kr_map:
        return text, 0
    pattern = re.compile(r"\b(" + KRX_CODE_RE + r")\.(KS|KQ)\b")
    n_fixes = 0

    def _replace(m: "re.Match") -> str:
        nonlocal n_fixes
        code = m.group(1)
        current = m.group(2)
        canonical = kr_map.get(code)
        if canonical and canonical != current:
            n_fixes += 1
            return f"{code}.{canonical}"
        return m.group(0)

    return pattern.sub(_replace, text), n_fixes


# Ticker suffix → local currency symbol. US default '$' / bare ticker
# implicit. JP / CN A-share 모두 ¥ (kanji 公용), 단 CN 본토는 人民币 ¥
# (NT$ / HK$ 같은 별도 prefix 不要). EU 다중 거래소 (.MI / .PA / .DE /
# .AS / .MC / .BR / .LS / .VI) 모두 € (Eurozone). 2026-05-29 Hardware
# review surfaced TPRO.MI 'TIPO $34.00' (실제 €) + 3231.TW '$161'
# (실제 NT$). 사용자 가시 high-confidence price 패턴만 자동 교체.
_SUFFIX_TO_SYMBOL = {
    "T": "¥", "OS": "¥",                          # JP
    "KS": "₩", "KQ": "₩", "KN": "₩",              # KR
    "TW": "NT$", "TWO": "NT$",                    # TW
    "HK": "HK$",                                  # HK
    "SS": "¥", "SZ": "¥", "BJ": "¥",              # CN A-share
    "L": "£",                                     # UK (GBp → GBP 정규화 후)
    "MI": "€", "PA": "€", "DE": "€", "F": "€",    # EU
    "AS": "€", "MC": "€", "BR": "€", "LS": "€", "VI": "€",
    "AX": "A$",                                   # AU
    "NS": "₹", "BO": "₹",                         # IN (NSE / BSE) — Tobacco 2026-05-31 surfaced
    "TO": "C$", "V": "C$", "NE": "C$",            # CA
    "ST": "kr",                                   # SE
    "OL": "kr",                                   # NO
    "CO": "kr",                                   # DK
    "HE": "€",                                    # FI (€ since 2002)
    "SW": "CHF", "SE": "CHF",                     # CH
}


def _fix_currency_symbols(text: str) -> tuple[str, int]:
    """Replace '$X.XX' prices inside non-US ticker rows with the correct
    local currency symbol. Line-by-line state machine: each Master Table
    row header (e.g. '• L · TPRO.MI · Technoprobe S.p.A.' or
    '[theme] · L · TPRO.MI · ...') resets `current_symbol` based on
    ticker suffix. Subsequent body lines inherit until next header.

    Match: '$' + 숫자(천단위 ',' 가능) + 소수 2자리, 뒤에 영문/숫자 없음.
    소수 2자리 의무 → '52주 hi/lo · 현재가' price stamp 만 매칭. 뒤
    `[a-zA-Z]` 없어야 → '$1B' / '$8.4B' 같은 글로벌 시장사이징 보존.
    괄호 안/밖 둘 다 매칭 (이전엔 괄호 필수라 prose '현재가 $305.00' 류
    누수 — Oil/Gas review 2026-05-29 SUBC.OL '$305.00'/MCE.AX '$0.39'
    surfaced). 잡히는 케이스:
      • TPRO.MI '$34.00' → '€34.00'
      • 3231.TW '$161.00' → 'NT$161.00'
      • SUBC.OL '$305.00' → 'kr305.00'
      • MCE.AX '$0.39' → 'A$0.39'

    Returns (corrected_text, n_fixes).
    """
    import re
    header_re = re.compile(
        r"(?:\[[^\]]+\]|•)[\s·]+[LMS][\s·]+[`'\"]*([A-Z0-9][A-Z0-9.\-_]*)[`'\"]*"
    )
    # 괄호 선택 (있어도 없어도 매칭, 치환 시 제거)
    price_re = re.compile(r"\(?\$(\d[\d,]*\.\d{2})\)?(?![a-zA-Z\d])")
    n_fixes = 0
    current_symbol = "$"

    out_lines: list[str] = []
    for line in text.split("\n"):
        m = header_re.search(line)
        if m:
            ticker_raw = m.group(1).strip("`'\"")
            if "." in ticker_raw:
                suffix = ticker_raw.split(".")[-1]
                current_symbol = _SUFFIX_TO_SYMBOL.get(suffix, "$")
            else:
                current_symbol = "$"  # US bare ticker

        if current_symbol != "$":
            def _price_replace(pm: "re.Match", _sym=current_symbol) -> str:
                nonlocal n_fixes
                n_fixes += 1
                return f"{_sym}{pm.group(1)}"
            line = price_re.sub(_price_replace, line)
        out_lines.append(line)

    return "\n".join(out_lines), n_fixes


def _strip_invalid_dates(text: str) -> tuple[str, int]:
    """Post-process — detect calendar-invalid 'YYYY-MM-DD' tokens (e.g.
    '2026-02-29' when 2026 is not a leap year, '2025-04-31' since April
    has 30 days). These are chronological hallucinations — Pro fabricating
    a precise contract / earnings date that can't physically exist.

    Semiconductors 도메인 review 2026-05-29 surfaced 디아이 003160.KS
    공급 계약 'sourced 2026-02-29' — 2026 non-leap, Feb only has 28 days
    → impossible. Pro 가 시뮬레이션 시기 채우려 가공한 케이스.

    Behavior:
      • 정확한 'YYYY-MM-DD' 패턴 발견 → datetime.date(y,m,d) 시도
      • ValueError (invalid date) → '⚠️ inferred — invalid date (YYYY-
        MM-DD)' 로 치환
      • 유효 날짜 (과거/미래 무관) 는 그대로 보존 — future-date strip 은
        별도 pass

    Returns (corrected_text, n_strips).
    """
    import datetime
    import re
    pattern = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
    n_strips = 0

    def _replace(m: "re.Match") -> str:
        nonlocal n_strips
        try:
            datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return m.group(0)
        except ValueError:
            n_strips += 1
            return f"⚠️ inferred — invalid date ({m.group(0)})"

    return pattern.sub(_replace, text), n_strips


def _strip_transitional_tags(text: str) -> tuple[str, int]:
    """Post-process — strip Pro's hallucinated '(데이터 transitional: corp
    action 의심)' / '(corp action 의심)' inline tags. CLAUDE.md screener
    rule (lines 331-333): these phrases are NOAH /TICKER's runtime guards
    that fire only when real-time DART/EDINET/MOPS filings are fetched.
    Screener doesn't fetch filings → quoting these phrases is forbidden.

    Space Launch Vehicle review 2026-05-29 surfaced 3 violations:
      • VOYG (NYSE, recent IPO) — hallucinated phrase, no upstream fire
      • 017960.KQ (KOSDAQ small-cap) — KRX shares override may trigger
        real cross-anchor warning, but phrase quote still forbidden
      • BA.L (LSE) — possibly real GBp false-fire, phrase still forbidden

    Strip removes the inline parenthesized phrase, preserving the rest of
    the sentence. Returns (cleaned_text, n_strips).
    """
    import re
    pattern = re.compile(
        r"\s*\(\s*(?:데이터\s*)?transitional[^)]*\)|\s*\(\s*corp\s*action\s*의심[^)]*\)",
        re.IGNORECASE,
    )
    # bare-phrase (괄호 없는) 형태도 strip. Hospitality 2026-06-01 review:
    # H(Hyatt)/FOUR 가 '데이터 transitional 명시.' / '데이터 transitional.'
    # 처럼 괄호 없이 valuation 회피 핑계로 악용 (이전 '데이터 미수집' 차단
    # 후 진화). screener 는 공시 fetch 안 함 → transitional 인용은 항상
    # 부적격 (CLAUDE.md 331-333) → 무조건 strip. 인접 고정 토큰만 (quantifier
    # 중첩 금지 — 2026-06-01 catastrophic backtracking 교훈).
    # 'transitional' 단독은 영어 단어라 정상 prose 에 등장 가능 → false
    # positive 방지 위해 '데이터' 접두를 의무화. 실제 회피 케이스(H/FOUR)는
    # 전부 '데이터 transitional [명시]' 형태.
    bare = re.compile(
        r"\s*데이터\s*transitional(?:\s*명시)?\s*[.:)]?",
        re.IGNORECASE,
    )
    n = 0

    def _replace(_m: "re.Match") -> str:
        nonlocal n
        n += 1
        return ""

    out = pattern.sub(_replace, text)
    out = bare.sub(_replace, out)
    return out, n


def _append_liquidity_warnings(
    text: str, candidates: list[dict]
) -> tuple[str, int, int]:
    """Post-process — S-tier row 끝에 backend-canonical 유동성 경고 append
    (LLM bypass). 합성생물학 2026-06-01 review surfaced: prompt directive
    로 LLM 에게 warning 문자열을 쓰게 시키면 일부 종목(Bioneer 064550.KQ)
    에서 우리 inject 문자열을 따옴표로 감싸고 prefix 를 덧붙이는 nested
    wrapping (예: ⚠️ Micro-cap ($50M ≤ 시총 < $300M): '⚠️ 시총 ~$147M
    소형주 — ...').

    Fix (universal): (1) 기존 LLM 생성 warning 라인 strip (defensive,
    nested 포함), (2) 각 S-tier row 의 bullet block 끝에 mcap_usd 기반
    canonical warning 1줄 append. Nano-cap (<$50M) 은 더 강한 문구, micro
    -cap ($50M ≤ < $300M) 은 표준 문구. M/L tier 는 skip.

    Returns (text, n_stripped, n_appended). mcap_usd 미상인 S-tier 는
    warning 못 붙임 (Pro 가 tier 만 알고 mcap 모르는 케이스) — 안전상
    skip 하고 audit log 만 남김.
    """
    import re
    by_ticker: dict[str, dict] = {}
    for c in candidates or []:
        tk = (c.get("ticker") or "").upper()
        tier = (c.get("tier") or "").upper()[:1]
        mcap = c.get("mcap_usd")
        if tk and tier == "S" and mcap and mcap > 0:
            by_ticker[tk] = c

    # Step 1 — strip any LLM-emitted liquidity warning line (idempotent
    # on re-run + cleans up nested-wrapping bug). Catches both the
    # original 'Micro-cap' / 'NANO-CAP' headers and the bare '시총 ~$XM
    # 소형주' / '시총 ~$XM 극초소형주' variants.
    warning_re = re.compile(
        r"^\s*•\s*⚠️\s*(?:Micro-cap|NANO-CAP|시총\s*~?\$?[\d,]+M)"
    )
    cleaned_lines: list[str] = []
    n_stripped = 0
    for ln in text.split("\n"):
        if warning_re.match(ln):
            n_stripped += 1
            continue
        cleaned_lines.append(ln)

    # Step 2 — walk lines, find each S-tier row, append canonical warning
    # at end of that ticker's bullet block. Row-header detection mirrors
    # _MT_TIER_ROW_RE bullet form '• [LMS?] · TICKER ·'.
    s_row_re = re.compile(
        r"^•\s+S\s*·\s*([A-Z0-9][A-Z0-9.\-]{0,12})\s*·"
    )
    any_row_re = re.compile(r"^•\s+[LMS?]\s*·\s*[A-Z0-9]")
    out: list[str] = []
    n_appended = 0
    i = 0
    while i < len(cleaned_lines):
        ln = cleaned_lines[i]
        m = s_row_re.match(ln)
        if not m:
            out.append(ln)
            i += 1
            continue
        ticker = m.group(1).upper()
        cand = by_ticker.get(ticker)
        # Collect this row's bullet block (header + subsequent '• ...'
        # lines until blank / next row-header / non-bullet line).
        block = [ln]
        j = i + 1
        while j < len(cleaned_lines):
            nxt = cleaned_lines[j]
            if not nxt.strip():
                break
            if any_row_re.match(nxt):
                break
            if not nxt.lstrip().startswith("•"):
                break
            block.append(nxt)
            j += 1
        if cand:
            mcap = float(cand["mcap_usd"])
            if mcap < 50e6:
                warn = (
                    f"• ⚠️ NANO-CAP LIQUIDITY WARNING: 시총 ~${mcap/1e6:.0f}M"
                    f" 극초소형주. 일일 거래대금 < $1M 수준, 호가 공백 +"
                    f" 슬리피지 ±5%+ + 기관 진입 사실상 불가. 자동매매 /"
                    f" 대규모 entry 시 시장가 swing 위험. 1-3% 보유로"
                    f" 분할 매집 권장."
                )
            else:
                warn = (
                    f"• ⚠️ 시총 ~${mcap/1e6:.0f}M 소형주 — 일일 거래대금/"
                    f"유동성 제한 + 단기 변동성 ±10-20% 정상 범위 + 기관"
                    f" 진입 어려움 (한국 KOSDAQ S/T tier · TPEx 등 illiquid"
                    f" 로컬 라인 동일 적용)."
                )
            block.append(warn)
            n_appended += 1
        else:
            log.info("screener: S-tier %s mcap unknown — liquidity "
                     "warning skipped", ticker)
        out.extend(block)
        i = j
    return "\n".join(out), n_stripped, n_appended


def _strip_meta_commentary(text: str) -> tuple[str, int]:
    """Post-process — replace LLM '핑계(meta-commentary)' phrases with 'N/A'.

    Machinery review 2026-05-31 surfaced: IFX.DE/SKF-B.ST/6472.T 등 일부 종목
    에서 데이터가 Null 로 와도 Pro 가 본문에 '현재가 확인 필요', 'Web verify
    필요 — 데이터 미수집', '데이터 깊이 부족' 같은 시스템 상태 변명을 노출 →
    리포트 전문성·몰입도 저하. 프롬프트 룰(§ 회피성 문구 금지)이 있으나 Pro
    가 무시 → Python backstop.

    회피 phrase 만 'N/A' 로 치환 (문장 전체 strip 하면 정성 catalyst 서술까지
    날아가므로 phrase-level). 'web verify 권장/필요' 처럼 정당한 출처-검증
    권고는 살리되, 데이터 부재 변명형 ('데이터 미수집', '확인 필요',
    '데이터 깊이 부족', '확인된 바 없음', '파악되지 않음', '수집되지 않음')
    만 타겟. Returns (cleaned_text, n_subs).
    """
    import re
    # 데이터 부재 변명형 phrase (web verify 권고는 제외 — 정당한 출처 검증).
    # ⚠️ quantifier 중첩 금지 — '(?:[가-힣A-Za-z]+\s*,?\s*)*정량...' 형태는
    # 긴 한국어 본문에서 catastrophic backtracking 으로 CPU 무한 hang 발생
    # (2026-06-01 Hospitality screener run CPU 73% 정지 진범). 인접 토큰만
    # 고정 길이로 매칭하고 \s* → \s? (0~1 공백) 로 제한.
    patterns = (
        r"정량\s?데이터\s?추가\s?확인\s?필요",
        r"데이터\s?깊이\s?부족",
        r"데이터\s?미수집",
        r"(?:현재가|컨센서스\s?PT|목표가|실적)\s?확인\s?필요",
        r"확인\s?필요\s?[—\-]\s?데이터\s?미수집",
        r"확인된\s?바\s?없[음다]",
        r"파악되지\s?않[음았][음다]?",
        r"수집되지\s?않[음았][음다]?",
    )
    n = 0

    def _sub(_m: "re.Match") -> str:
        nonlocal n
        n += 1
        return "N/A"

    for pat in patterns:
        text = re.sub(pat, _sub, text)
    # 'Web verify 필요/권장/권고' 등 정당한 출처-검증 권고는 보존 (변명 아님).
    return text, n


def _strip_future_dated_citations(text: str, today_iso: str) -> tuple[str, int]:
    """Post-process pass — detect 'sourced: <publisher>, YYYY-MM-DD' citations
    where the date is strictly in the future (> today). These are fabricated
    citations (Pro hallucinating future events to fill the training-cutoff
    vs simulation-time gap).

    Quantum Computing review 2026-05-29 surfaced: Pro cited 'Investegate,
    2025-06-13' (fake OXIG.L divestiture), 'IonQ Q1 2026 Results, 2026-05-12'
    (fake $64.7M earnings), 'Moor Insights & Strategy, 2026-02-21' (fake
    fidelity claim). 모든 cited date 가 학습 cutoff 이후 + 사실무근.

    Behavior:
      • 정확히 미래 날짜 (>today_iso) sourced citation 발견 → 그 citation
        token (예: 'sourced: Investegate, 2025-06-13') 를 '⚠️ inferred —
        future-dated citation, fabrication 의심' 로 치환.
      • date ≤ today 는 무시 (verified past citation).
      • 'YYYY-Q[N]' / 'YYYY-MM' (no day) / 'YYYY' alone 같은 fuzzy 날짜는
        무시 (catalyst 시기 표기로 정상 사용).
      • 'YYYY-MM-DD' full-date 형식만 대상.

    Returns (corrected_text, n_strips).
    """
    import re
    pattern = re.compile(
        r"(sourced(?:[^,)\n]*)?,\s*)(\d{4})-(\d{2})-(\d{2})",
        re.IGNORECASE,
    )
    today_y, today_m, today_d = today_iso.split("-")
    today_tuple = (int(today_y), int(today_m), int(today_d))
    n_strips = 0

    def _replace(m: "re.Match") -> str:
        nonlocal n_strips
        y, mo, d = int(m.group(2)), int(m.group(3)), int(m.group(4))
        if (y, mo, d) <= today_tuple:
            return m.group(0)  # past — keep
        n_strips += 1
        return "⚠️ inferred — future-dated citation, fabrication 의심"

    new_text = pattern.sub(_replace, text)
    return new_text, n_strips


def _correct_tiers_post_pro(
    text: str, candidates: list[dict]
) -> tuple[str, int]:
    """Belt-and-suspenders enforcement of AUTHORITATIVE TIER values in the
    Pro Phase 4·5 output. Walks the rendered Master Table + Top-3 picks
    for `[theme] · X · TICKER` and `(Tier: X)` occurrences; when the X
    letter disagrees with the Python-computed tier for TICKER, substitute.

    Returns (corrected_text, n_fixes). Logs each correction so monitoring
    can spot when Pro discipline drifts at scale (EV 2026-05-29 review
    surfaced AMPX shown as L despite Python-assigned tier from mcap).

    Master Table rows are the primary surface — substitution is safe even
    when the row format varies slightly (tier letter is always the first
    `·`-separated field after the theme bracket). Top-3 picks pick up
    `(Tier: X` parenthetical via a separate line walk so the ticker
    context can be derived from the same line.
    """
    if not text or not candidates:
        return text, 0
    by_ticker: dict[str, str] = {}
    for c in candidates:
        tk = (c.get("ticker") or "").upper()
        tier = (c.get("tier") or "").upper()[:1]
        if tk and tier in ("L", "M", "S"):
            by_ticker[tk] = tier
    if not by_ticker:
        return text, 0
    n_fixes = 0

    # Pass 1 — Master Table rows.
    def _mt_sub(m: re.Match) -> str:
        nonlocal n_fixes
        prefix, cur_tier, sep, ticker = m.groups()
        tk = ticker.upper()
        true_tier = by_ticker.get(tk)
        if true_tier and cur_tier != true_tier:
            log.warning(
                "screener tier correction (MT row): %s %s → %s",
                tk, cur_tier, true_tier,
            )
            n_fixes += 1
            return f"{prefix}{true_tier}{sep}{ticker}"
        return m.group(0)
    text = _MT_TIER_ROW_RE.sub(_mt_sub, text)

    # Pass 2 — Top-3 picks. Match line-by-line because each pick is a
    # single line and we need ticker context (preceding `(TICKER)` form).
    lines = text.split("\n")
    for i, ln in enumerate(lines):
        m = _TOP3_TIER_PAREN_RE.search(ln)
        if not m:
            continue
        cur_tier = m.group(1)
        # Use the last `(TICKER)` token before the (Tier: ...) marker.
        before = ln[: m.start()]
        tk_matches = list(re.finditer(r"\(([A-Z0-9][A-Z0-9.\-]{0,12})\)", before))
        if not tk_matches:
            continue
        tk = tk_matches[-1].group(1).upper()
        true_tier = by_ticker.get(tk)
        if true_tier and cur_tier != true_tier:
            lines[i] = (
                ln[: m.start(1)] + true_tier + ln[m.end(1):]
            )
            n_fixes += 1
            log.warning(
                "screener tier correction (Top-3): %s %s → %s",
                tk, cur_tier, true_tier,
            )
    text = "\n".join(lines)
    return text, n_fixes


def _correct_top3_json_tiers(
    top3: list[dict], candidates: list[dict]
) -> int:
    """Fix tier letters inside the TOP_3_JSON tail too. Same Python truth
    as _correct_tiers_post_pro but applied to the parsed JSON dict so the
    dashboard archive + telegram top-3 display surface stays in sync.
    Returns n_fixes."""
    if not top3 or not candidates:
        return 0
    by_ticker: dict[str, str] = {}
    for c in candidates:
        tk = (c.get("ticker") or "").upper()
        tier = (c.get("tier") or "").upper()[:1]
        if tk and tier in ("L", "M", "S"):
            by_ticker[tk] = tier
    n_fixes = 0
    for p in top3:
        if not isinstance(p, dict):
            continue
        tk = (p.get("ticker") or "").upper()
        cur = (p.get("tier") or "").upper()[:1]
        true_tier = by_ticker.get(tk)
        if true_tier and cur and cur != true_tier:
            log.warning(
                "screener tier correction (JSON tail): %s %s → %s",
                tk, cur, true_tier,
            )
            p["tier"] = true_tier
            n_fixes += 1
    return n_fixes


_MT_TIER_COUNT_RE = re.compile(r"\[[^\]\n]+\]\s*·\s*([LMS])\s*·")
# Theme-aware version — captures theme/binding-layer name + tier letter
# so per-theme distribution drift can be logged (Pharma 2026-05-29 review:
# 'CDMO 탈중국' theme had 2 L 0 M, 'ADC 플랫폼 기술' theme had only 1 L
# — domain-level total looked fine but per-theme S/M/L mandate violated).
_MT_TIER_THEME_RE = re.compile(r"\[([^\]\n]+?)\]\s*·\s*([LMS])\s*·")


def _log_tier_distribution(domain: str, text: str) -> None:
    """Count S/M/L tier letters in Master Table rows; log distribution.
    Block 은 안 함 — defense 같이 micro-cap 부재한 도메인은 L-skew 가
    구조적 합리. 시간 누적 추세 모니터링 용도 (Fix #6, 2026-05-29).

    2026-05-29 pharma review 추가: per-theme tier 분포도 logging — Pro
    가 도메인 전체 S/M/L 채워도 theme/binding-layer 단위로 보면 한 layer
    에 L 2 + M 0 (예: 'CDMO 탈중국' L=2/M=0/S=1) 처럼 'theme 별 S/M/L
    1행 의무' mandate violation 가능. WARNING 로깅 → 추세 모니터링.
    """
    from collections import defaultdict
    counts = {"L": 0, "M": 0, "S": 0}
    per_theme: dict[str, dict[str, int]] = defaultdict(
        lambda: {"L": 0, "M": 0, "S": 0}
    )
    for m in _MT_TIER_THEME_RE.finditer(text or ""):
        theme_name = m.group(1).strip()
        tier = m.group(2)
        counts[tier] += 1
        per_theme[theme_name][tier] += 1
    total = sum(counts.values())
    if total == 0:
        return
    missing = [k for k, v in counts.items() if v == 0]
    log.info(
        "screener tier distribution [%s]: L=%d M=%d S=%d (total=%d)%s",
        domain, counts["L"], counts["M"], counts["S"], total,
        f" — missing {','.join(missing)}" if missing else "",
    )
    # Per-theme — warn when a theme has 2+ rows but missing S or M.
    # Single-row themes can't violate distribution (Pro may have run out
    # of candidates for that niche layer). 2+ rows with missing S/M =
    # L-skew that prompt mandate explicitly forbids.
    for theme, tc in per_theme.items():
        theme_total = sum(tc.values())
        if theme_total < 2:
            continue
        theme_missing = [k for k, v in tc.items() if v == 0]
        if theme_missing:
            log.warning(
                "screener theme tier skew [%s / %s]: L=%d M=%d S=%d "
                "— missing %s (theme total %d)",
                domain, theme[:50],
                tc["L"], tc["M"], tc["S"],
                ",".join(theme_missing), theme_total,
            )


def _extract_top3_json(output: str) -> tuple[list[dict], str]:
    """Extract Top-3 JSON tail from Pro Phase 4·5 output. Returns
    (top3_list, output_cleaned) where the cleaned output has the tag
    stripped for user-visible display. Empty list + original output on
    parse failure (Pro may have skipped the tail)."""
    m = _TOP3_TAG_RE.search(output)
    if not m:
        return [], output
    try:
        top3 = json.loads(m.group(1))
        if not isinstance(top3, list):
            top3 = []
    except json.JSONDecodeError as exc:
        log.warning("screener: TOP_3_JSON parse failed: %s", exc)
        top3 = []
    cleaned = (output[:m.start()].rstrip()
               + "\n"
               + output[m.end():].lstrip()).strip()
    return top3, cleaned


def _parse_screener_sections(raw: str) -> dict:
    """Extract narrative sections from Pro Phase 4·5 output. Used by the
    archive writer + dashboard renderer so each run preserves the prose
    (binding constraint paragraph, Top-3 picks rationale, bottom line)
    alongside the structured mini-table. Empty strings when missing.

    Tolerates Pro's `<b>...</b>` HTML + markdown bold/headers around the
    section markers (2026-05-29 surfaced: 'Pro emits `<b>📍 현재
    binding constraint</b>` → plain regex anchor failed → sections came
    back empty). Strips formatting noise before regex."""
    out = {"binding_constraint": "", "master_table": "",
           "top3_section": "", "bottom_line": ""}
    if not raw:
        return out
    # Normalise away formatting noise that breaks emoji-marker anchoring
    clean = raw
    clean = re.sub(r"<\/?[a-zA-Z]+[^>]*>", "", clean)   # <b>, </b>, <i>, etc.
    clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)    # **bold** → bold
    clean = re.sub(r"^#+\s*", "", clean, flags=re.MULTILINE)  # ## headers
    m = re.search(
        r"📍\s*현재\s*binding\s*constraint\s*\n+(.*?)(?=\n+(?:📊|🏆|💡|⚠️)|\Z)",
        clean, re.DOTALL,
    )
    if m:
        out["binding_constraint"] = m.group(1).strip()
    m = re.search(
        r"📊\s*Master\s*Table\s*\n+(.*?)(?=\n+(?:🏆|💡|⚠️)|\Z)",
        clean, re.DOTALL,
    )
    if m:
        out["master_table"] = m.group(1).strip()
    m = re.search(
        r"🏆\s*Top\s*3\s*conviction\s*picks\s*\n+(.*?)(?=\n+(?:💡|⚠️)|\Z)",
        clean, re.DOTALL,
    )
    if m:
        out["top3_section"] = m.group(1).strip()
    m = re.search(
        r"💡\s*Bottom\s*line\s*\n+(.*?)(?=\n+(?:⚠️|🤖)|\Z)",
        clean, re.DOTALL,
    )
    if m:
        out["bottom_line"] = m.group(1).strip()
    return out


def _save_screener_archive(
    result: "ScreenerResult", top3: list[dict],
) -> Optional[str]:
    """Save the screener run to ~/.tradingagents/screener_archive/
    YYYY-MM-DD/HHMMSS_{domain_slug}.json. Returns the saved path or None
    on failure. Mirrors NOAH bot/archive.py pattern but date-grouped
    instead of ticker-grouped."""
    from datetime import datetime, timezone, timedelta
    try:
        now = datetime.now(timezone(timedelta(hours=9)))
        date_dir = os.path.join(_SCREENER_ARCHIVE_DIR, now.date().isoformat())
        os.makedirs(date_dir, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", result.domain).strip("_").lower()[:40]
        fname = f"{now.strftime('%H%M%S')}_{slug}.json"
        path = os.path.join(date_dir, fname)
        sections = _parse_screener_sections(result.raw_output)
        rec = {
            "ts": now.isoformat(timespec="seconds"),
            "domain": result.domain,
            "raw_output": result.raw_output,
            "binding_constraint": sections["binding_constraint"],
            "master_table": sections["master_table"],
            "top3_section": sections["top3_section"],
            "bottom_line": sections["bottom_line"],
            "validated_tickers": result.validated_tickers,
            "rejected_tickers": result.rejected_tickers,
            "elapsed_sec": round(result.elapsed_sec, 2),
            "cost_krw": round(result.cost_krw, 4),
            "top_3_picks": top3,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        log.info("screener: archived to %s", path)
        return path
    except Exception as exc:
        log.warning("screener: archive save failed: %s", exc)
        return None


def _log_screener_memory(domain: str, top3: list[dict]) -> None:
    """Append Top-3 picks to screener_memory.md in NOAH-compatible TAG_RE
    format so the outcome resolver (auto_resolve.py) can pick them up at
    5/15/30 trading-day windows. Each line:
        [YYYY-MM-DD | TICKER | screener·{domain_slug}·{tier}·rank{N} | pending]
    """
    if not top3:
        return
    from datetime import datetime, timezone, timedelta
    try:
        today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", domain).strip("_").lower()[:20]
        os.makedirs(os.path.dirname(_SCREENER_MEMORY_LOG), exist_ok=True)
        written = 0
        with open(_SCREENER_MEMORY_LOG, "a", encoding="utf-8") as f:
            for p in top3:
                if not isinstance(p, dict):
                    continue
                ticker = (p.get("ticker") or "").strip().upper()
                tier = (p.get("tier") or "?").strip()[:1].upper()
                rank = p.get("rank")
                company = (p.get("company") or "").strip()[:60]
                thesis = (p.get("thesis_line") or "").strip()[:140]
                if not ticker or rank not in (1, 2, 3):
                    continue
                rating = f"screener·{slug}·{tier}·rank{rank}"
                f.write(f"[{today} | {ticker} | {rating} | pending]\n")
                if company or thesis:
                    line = company + (" — " + thesis if thesis else "")
                    f.write(f"{line}\n")
                f.write("<!-- ENTRY_END -->\n\n")
                written += 1
        log.info("screener: memory log appended (%d picks)", written)
    except Exception as exc:
        log.warning("screener: memory log append failed: %s", exc)


# ── Phase β: 2-pass orchestration (Pro 1·2 + 병렬 context fetch + Pro 4·5) ─

# thinking 상한 (2026-12-05, 사용자 "A+B+F 해주고 Daily Byte KR/US·주간는 놔두고
# 부동산이랑 청약만 바꿔줘"). 호출자가 상수를 import 해 쓴다 — 값이 한 곳에 있어야
# 회귀가 그 값과 배선을 함께 잰다(#38).
#  · 번역·이름 해석(Flash) = 0: 짧은 대응 작업이라 추론이 결과를 바꾸지 않는데
#    thinking 은 출력 요금으로 청구된다.
#  · 부동산·청약 브리프(Pro) = 4096: Pro 는 끌 수 없다. 종목분석 판단 노드
#    (TradingAgents google_client) 가 이미 쓰는 상한과 같다. Daily Byte·주간·
#    스크리너는 사용자 결정으로 **상한 없음**(None) 그대로다.
TRANSLATE_THINKING = 0
REALESTATE_PRO_THINKING = 4096


def _call_pro(api_key: str, prompt: str, model: str = "gemini-2.5-pro",
              enable_grounding: bool = True, *,
              thinking_budget: int | None = None) -> tuple[str, int, int]:
    """Helper: call Gemini Pro, return (text, prompt_tokens, output_tokens).

    `output_tokens` 는 **청구되는 출력**이다 — thinking 토큰을 포함한다
    (`usage_tracker.genai_tokens`, 2026-12-05 청구서 대조).

    THINKING (2026-12-05, 사용자 "부동산이랑 청약만 바꿔줘"): `thinking_budget`
    을 주면 그 상한을 건다. None 이면 모델 기본(동적)이라 기존 호출자는 그대로다.
    Flash 는 0 으로 끌 수 있고, Pro 는 끌 수 없어(최소 128 — 0 은 400 거절)
    128 미만을 주면 128 로 올린다. 상한은 grounding 이 실패해 grounding 없이
    다시 부를 때도 그대로 건다(재시도가 상한을 풀면 비용이 그 경로에서 샌다).

    WEB GROUNDING (2026-05-29 enabled): When `enable_grounding` is True
    (default), the Pro call wires google_search tool so it can fetch
    real-time data from the web. Critical for screener freshness — Pro's
    training cutoff (2024-Q2) makes sell-side reports / earnings call
    commentary / industry forecasts stale by 2 years. Grounding turns
    those into current 2026 data with cited URLs.

    Cost: +~$0.035 per grounded request (Gemini pricing). Falls back to
    non-grounded call if the SDK version doesn't support the grounding API
    (try/except on types import).
    """
    from bot.genai_factory import make_client
    from bot.usage_tracker import genai_tokens
    client = make_client(api_key)

    thinking_kw: dict = {}
    if thinking_budget is not None:
        budget = int(thinking_budget)
        if "pro" in model and budget < 128:
            budget = 128
        try:
            from google.genai import types as _genai_types
            thinking_kw = {"thinking_config": _genai_types.ThinkingConfig(
                thinking_budget=budget)}
        except (ImportError, AttributeError) as exc:
            log.warning("screener: thinking_budget unsupported by SDK (%s) — "
                        "calling without a thinking cap", exc)

    grounding_config = None
    if enable_grounding:
        try:
            from google.genai import types as _genai_types
            grounding_config = _genai_types.GenerateContentConfig(
                tools=[_genai_types.Tool(
                    google_search=_genai_types.GoogleSearch()
                )],
                **thinking_kw,
            )
        except (ImportError, AttributeError) as exc:
            log.warning("screener: google_search grounding unavailable: %s — "
                        "falling back to non-grounded Pro call (stale data risk)", exc)
            grounding_config = None
    plain_config = None
    if thinking_kw:
        from google.genai import types as _genai_types
        plain_config = _genai_types.GenerateContentConfig(**thinking_kw)

    def _plain():
        if plain_config is not None:
            return client.models.generate_content(
                model=model, contents=prompt, config=plain_config)
        return client.models.generate_content(model=model, contents=prompt)

    try:
        if grounding_config is not None:
            resp = client.models.generate_content(
                model=model, contents=prompt, config=grounding_config,
            )
        else:
            resp = _plain()
    except Exception as exc:
        # If grounded call fails (e.g., quota / tool config rejected),
        # retry once without grounding to preserve user-visible output.
        if grounding_config is not None:
            log.warning("screener: grounded Pro call failed (%s) — retry without grounding", exc)
            resp = _plain()
        else:
            raise

    text = (resp.text or "").strip()
    pt, ot = genai_tokens(resp)
    return text, pt, ot


def _build_phase_12_prompt(theme: dict) -> str:
    """Phase 1·2 Pro prompt: identify binding + candidate tickers as JSON.
    Trimmed prompt — no full master table yet; that's Phase 4·5's job after
    we inject real per-ticker data."""
    layers = "\n".join(f"  - {l}" for l in theme["binding_layer_taxonomy"])
    regions = "\n".join(
        f"  - {layer}: {region}"
        for layer, region in theme["regional_concentration"].items()
    )
    today = _today_kst_iso()
    return f"""오늘 (today, KST): {today}

너는 냉혹한 buy-side 애널리스트. Theory of Constraints anchor.
충성심·내러티브 없음. 오직 수익. 도메인 "{theme['domain']}" ({theme['horizon']})
의 binding constraint 와 choke point owner 식별.

이 도메인의 binding layer (참고):
{layers}

지리적 집중 (참고):
{regions}

GLOBAL MANDATE — US/KR/JP/TW/EU/CN A·H 모두 포함. niche 2-3 layers down.
SIZE TIERS — ~$100M micro / ~$1B mid / ~$10B large (USD 환산 후 분류).
가짜 ticker 절대 금지 (사후 yfinance 검증). clean public name 부재 시
'NO_PUBLIC' 명시.

출력은 **JSON ONLY** (코드블록 ```json 안에 포함). 다른 prose 금지.
다음 schema 정확히 준수:

```json
{{
  "binding_constraint": "현재 binding layer + 다음 binding 후보 layer 한국어
                         3-4 문장 (timing + 시장이 미반영한 신호 포함)",
  "candidates": [
    {{
      "theme": "binding layer 이름 (한국어, 예: 'HBM 프로브 카드')",
      "tier": "L|M|S",
      "ticker": "ROG | 2330.TW | 005930.KS | MRN.PA | 0700.HK | NO_PUBLIC",
      "company_name": "Rogers Corp / Technoprobe SpA / SK하이닉스 등",
      "listing": "NYSE | TWSE | KRX | Borsa Italiana | KRX-KOSDAQ 등",
      "currency": "USD | TWD | KRW | EUR | HKD 등",
      "exposure_pct_estimate": 40,
      "reasoning_seed": "왜 이 종목이 이 layer 의 choke point owner 인가 (한국어 1문장)"
    }}
  ]
}}
```

목표: 4-6 niche 테마 × 3 티어 = **12-18 candidates**. 각 테마의 S 티어는
KOSDAQ / TPEx / Mothers / ASX small-cap / NEO 같은 small-cap exchange
적극 활용 — 글로벌 web search 로 후보 확보 의무.

TIER 분포 강제 (2026-05-29 defense review 누락 surfaced):
- 각 binding layer 마다 mcap 분포 의식적으로 S/M/L 모두 채우려 시도.
  '방산 = 대부분 대형' 같은 사전 학습 편향 으로 L 만 채우는 패턴 금지.
- 구조적으로 micro-cap 부재한 layer (예: defense 잠수함 원자로 = BWXT/
  HII 외 micro-cap 없음, 우라늄 enrichment = Cameco / Urenco 외 부재)
  는 candidates 항목에 'tier_unavailable_reason' 필드 추가해 명시:
  "S-Tier unavailable — industry-wide micro-cap 부재 (subscale operator
   부재 + 정부 인증 진입장벽)". 임의로 L 만 채우지 말 것.
- 그 외 layer 는 S 후보 적극 탐색 — KOSDAQ Mothers / TPEx · ASX small-
  cap · NEO Exchange · 인도 SME · 영국 AIM · 독일 Scale 등 모든 글로벌
  small-cap 거래소 web search 동원.
"""


def _parse_phase_12_response(text: str) -> Optional[tuple[str, list[dict]]]:
    """Extract JSON {binding_constraint, candidates} from Pro Phase 1·2.
    Returns (binding_summary, candidates_list) or None on parse failure."""
    # Extract first ```json``` block, then fall back to first {...} block
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if not m:
        m = re.search(r"(\{[\s\S]*\})", text)
    if not m:
        log.warning("screener phase 1·2: no JSON block found in Pro response")
        return None
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as exc:
        log.warning("screener phase 1·2: JSON parse failed: %s", exc)
        return None
    binding = (data.get("binding_constraint") or "").strip()
    candidates = data.get("candidates") or []
    if not isinstance(candidates, list) or not candidates:
        log.warning("screener phase 1·2: no candidates in JSON")
        return None
    # Clean each candidate: ensure required keys, drop NO_PUBLIC entries
    cleaned: list[dict] = []
    for c in candidates:
        if not isinstance(c, dict):
            continue
        ticker = (c.get("ticker") or "").strip().upper()
        if not ticker or ticker == "NO_PUBLIC":
            continue
        cleaned.append({
            "theme": str(c.get("theme") or "").strip(),
            "tier": str(c.get("tier") or "").strip().upper()[:1] or "M",
            "ticker": ticker,
            "company_name": str(c.get("company_name") or "").strip(),
            "listing": str(c.get("listing") or "").strip(),
            "currency": str(c.get("currency") or "").strip(),
            "exposure_pct": c.get("exposure_pct_estimate") or c.get("exposure_pct"),
            "reasoning_seed": str(c.get("reasoning_seed") or "").strip(),
        })
    if not cleaned:
        return None
    return binding, cleaned


def _fetch_contexts_parallel(tickers: list[str], max_workers: int = 8,
                              hard_timeout_sec: int = 120) -> dict[str, str]:
    """Phase 3: parallel build_instrument_context per ticker. Returns
    {ticker: context_text} dict; tickers that timeout / fail come back ''.
    build_instrument_context is the SAME function NOAH /ticker analysts use,
    so the screener sees identical real-time forward-signal data.

    HUNG-THREAD PROTECTION (2026-05-29 surfaced): Python ThreadPoolExecutor
    cannot kill running threads, and `with ThreadPoolExecutor(...)` calls
    shutdown(wait=True) on exit — so a hung HTTP call inside
    build_instrument_context (yfinance/DART/EDINET without internal timeout)
    blocked the whole orchestrator indefinitely (user's /screener stuck
    >15 min). Fix: hard `hard_timeout_sec` cap via as_completed timeout +
    explicit shutdown(wait=False, cancel_futures=True) so hung threads
    finish in background while we return with partial data.
    """
    try:
        from tradingagents.agents.utils.agent_utils import build_instrument_context
    except ImportError:
        log.warning("screener phase 3: build_instrument_context unavailable")
        return {}

    from concurrent.futures import (
        ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeout,
    )

    results: dict[str, str] = {}
    ex = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="screener")
    try:
        futures = {
            # screener_mode=True → KR 무거운 per-ticker FSC(lock-up/소액주주/
            # dilution) skip (2026-06-01 perf). 시세·시총만 fetch.
            ex.submit(build_instrument_context, t, "news", True): t
            for t in tickers
        }
        try:
            for fut in as_completed(futures, timeout=hard_timeout_sec):
                t = futures[fut]
                try:
                    ctx = fut.result(timeout=30)
                    results[t] = ctx or ""
                except Exception as exc:
                    log.warning("screener phase 3: %s fetch failed: %s", t, exc)
                    results[t] = ""
        except FuturesTimeout:
            done = len(results)
            log.warning(
                "screener phase 3: hard timeout %ds — proceeding with %d/%d "
                "tickers (hung fetches finish in background)",
                hard_timeout_sec, done, len(tickers),
            )
    finally:
        # Don't wait for hung threads — let them finish naturally in
        # background. cancel_futures=True cancels pending (not running) ones.
        ex.shutdown(wait=False, cancel_futures=True)
    return results


def _build_phase_45_prompt(
    theme: dict,
    binding_summary: str,
    candidates: list[dict],
    contexts: dict[str, str],
) -> str:
    """Phase 4·5 Pro prompt: full master table + top 3 + bottom line with
    real per-ticker data injected. Reuses every directive from the Phase α
    _build_prompt — LANGUAGE / DEPTH / liquidity warning / format rules."""

    # Inject real-data context blocks (trim each to keep input bound)
    ctx_block = ""
    for c in candidates:
        t = c["ticker"]
        ctx = contexts.get(t, "")
        mcap = c.get("mcap_usd")
        mcap_str = (
            f"${mcap/1e9:.2f}B USD" if mcap is not None and mcap >= 1e9
            else f"${mcap/1e6:.0f}M USD" if mcap is not None and mcap > 0
            else "N/A (시총 fetch 실패)"
        )
        if not ctx:
            ctx_block += (
                f"\n\n=== {t} ({c.get('company_name', '')}) — 실시간 데이터 부재"
                f" (fetch 실패 또는 yfinance 미커버) ===\n"
                f"테마: {c.get('theme')} · 시장: {c.get('listing')}\n"
                f"AUTHORITATIVE TIER (Python 하드코드, mcap 기반):"
                f" {c.get('tier', '?')} · 시총 {mcap_str}\n"
                f"reasoning_seed: {c.get('reasoning_seed')}\n"
            )
            continue
        # Trim verbose context to ~2500 chars per ticker (token budget control)
        trimmed = ctx if len(ctx) <= 2500 else ctx[:2500] + "\n... (trimmed)"
        ctx_block += (
            f"\n\n=== {t} ({c.get('company_name', '')}) — 실시간 forward-signal 데이터 ===\n"
            f"테마: {c.get('theme')} · 시장: {c.get('listing')}\n"
            f"AUTHORITATIVE TIER (Python 하드코드, mcap 기반):"
            f" {c.get('tier', '?')} · 시총 {mcap_str}\n"
            f"{trimmed}\n"
        )

    # Reuse the full base prompt directives by extracting from _build_prompt
    base = _build_prompt(theme)
    # Replace the front "OBJECTIVE" + theme intro with Phase β framing.
    # Keep all RULES / DEPTH REQUIREMENTS / LANGUAGE / output format intact.
    today = _today_kst_iso()

    # (A) Past-outcomes memory feedback (사용자 정책 2026-05-29) — 이 도메인의
    # 지난 1-6개월 추천이 실제로 어땠는지 통계 자동 주입. self-correcting:
    # LNG layer 가 6개월 평균 +15% / hit 75% 면 Pro 가 같은 layer 우선 추천
    # 강화, micro-cap S-tier 가 1개월 평균 -8% / hit 30% 면 신중. 데이터
    # 0건 시 빈 문자열(over-engineering 회피).
    past_outcomes_block = _format_past_outcomes_for_domain(theme.get("domain", ""))

    phase_b_intro = f"""오늘 (today, KST): {today}

너는 냉혹한 buy-side 애널리스트. Theory of Constraints anchor.
도메인: "{theme['domain']}" ({theme['horizon']}).

Phase 1·2 에서 식별된 binding constraint:
{binding_summary}
{past_outcomes_block}
아래는 Phase 1·2 후보 종목 {len(candidates)}개의 **실시간 fetch 데이터**
(yfinance + 공시 + 뉴스 + 매크로 + 기술 지표 — NOAH /ticker 와 동일
파이프라인). 각 종목의 현재가·시총·peer·최근 catalyst 가 이미 포함되어
있다. **반드시 이 실시간 수치를 verbatim cite 하라** — LLM 메모리/추정치
사용 금지. 데이터 부재 종목은 'inferred' 명시 + low confidence 격리.

★ MANDATORY QUANT EXTRACTION (Tier A·B·C·D 신호 강화) ★
각 종목의 REAL-TIME CONTEXT 에서 아래 5개 정량 신호를 **반드시** 추출
하여 Master Table 의 해당 행에 명시하라 (데이터 부재 시 'N/A'):
  1. **컨센서스 PT vs 현재가**: targetMeanPrice / currentPrice 비교 →
     '%upside' 와 numberOfAnalystOpinions (커버리지 깊이) 동시 표기.
     예: 'PT $X.XX (+12%, 18 analysts, recommendationKey=buy)'.
     N/A 명시는 low-coverage 신호 그 자체로 가치 있음.
  2. **Next earnings 윈도**: context 의 next_earnings / earnings 일자 →
     ±5일 내면 '⚡ earnings 임박 (YYYY-MM-DD)' 로 catalyst 강조.
  3. **Quarterly trend 가속/둔화**: 최근 분기 매출/EPS YoY 가 직전
     분기 대비 가속 (+pp) / 둔화 (-pp) / 유지 → 한 단어 라벨.
     예: '매출 YoY 가속 (+18% vs 이전 분기 +11%, 7pp 가속)'.
  4. **Peer multiples 대비 valuation**: peer_multiples 블록의 median
     PER/PSR/EV-EBITDA 대비 현재 종목 위치 → 'PER 18.5 vs peer median
     22 (-16% 디스카운트)' 또는 '+프리미엄' 명시.
  5. **공시·내부자·옵션 신호**: insider 매수/매도, 5%+ 대량보유, US
     종목은 옵션 IV / put-call ratio 가 context 에 있으면 'IV 45%
     (이벤트 임박 시그널)' 로 인용.

이 5개 신호가 누락된 row 는 '데이터 깊이 부족' → reject 대상. 출력
풍부도의 정량 기준.

★ TIER A/B/C 기계적 N/A 금지 (CCUS 2026-06-03 surfaced) ★
Master Table 의 'Tier A 신호' · 'Tier B 신호' · 'Tier C 신호' 칸에
**기계적으로 'N/A' 를 채우는 lazy-fill 절대 금지**. REAL-TIME CONTEXT
에 종목별 컨센서스·뉴스·매크로·기술지표가 이미 포함돼 있다. 구체적으로:
  • **Tier A (Catalyst 50%)**: context 에 'Wall Street 컨센서스: 목표가
    $X.XX ... 등급 ... analysts' / 뉴스 headline / 정책 이벤트가 있으면
    **반드시 인용** — 컨센서스 PT upside% + 최근 뉴스 1줄 요약.
    PT 데이터가 context 에 있는데 'N/A' 기재 = **출력 거부 사유**.
  • **Tier B (실적 25%)**: PER/PSR/EV-EBITDA/EPS/매출 등 context 에
    있으면 verbatim cite. forward guidance 가 없어도 직전 분기 실적
    YoY 는 산출 가능 → 'N/A' 는 진짜 0개 데이터일 때만.
  • **Tier C (시황 15%)**: 30일 등락률·RSI·MACD·sector 상대강도가
    context 에 있으면 1줄 요약. 기술 지표가 있는데 'N/A' = 위반.
전 행 Tier A/B/C 가 모두 'N/A' 인 출력은 **데이터 파이프라인 낭비**
이자 reader 기만. context 를 꼼꼼히 읽고 추출하라.

★ 회피성 문구 금지 — 'N/A' / 'N/M' 명시 (Tobacco 2026-05-31 surfaced) ★
특정 멀티플(PER/PBR/PSR/EV-EBITDA)이 context 에 부재 시 본문에 '데이터
깊이 부족' / '확인된 바 없음' / '데이터 미수집' / '현재가 확인 필요' /
'정량 데이터 추가 확인 필요' 같은 **회피성 메타-코멘터리(시스템 상태를
독자에게 변명하는 문구) 절대 금지** (Machinery review 2026-05-31 재확인 —
IFX.DE/SKF-B.ST/6472.T 에서 남발). 데이터가 Null 이어도 독자에게 "나
데이터 못 찾았음" 식 서술 금지. 대신 (1) **'N/A'** 명시 (지표 자체 부재),
(2) 적자 종목은 **'N/M (적자)'**, (3) PER 부재 시 **PSR/PBR/EV-EBITDA 등
가용 지표로 대체** 연산, (4) 정량 데이터가 없으면 그 종목의 **정성적 기술
경쟁력·Catalyst 서술에 집중**. 누락 자체를 회피하지 말고 **정확히 무엇이
N/A 인지** 명시 → reader 가 '없음' vs '모름' 구분 가능. (단, 'web verify
권장' 같은 출처-검증 권고는 변명이 아니므로 허용.)

★ ADR 라벨링 정확성 (Tobacco 2026-05-31 surfaced) ★
'Top 3 conviction picks' 의 '접근 경로' 표기 시:
  • **미국 본사 법인** (PM·MSFT·NVDA·CSCO 등 S&P500 구성 + 미국 SEC
    1차 등록) → 'NYSE 상장' 또는 'NASDAQ 상장' (절대 'ADR' 금지).
  • **외국 본사 법인의 미국 예탁증서** (BTI 영국·NVO 덴마크·TSM 대만
    ·BABA 케이맨 등) → 'NYSE 상장 ADR' / 'NASDAQ 상장 ADR' OK.
  • **non-US 상장** (.KS / .T / .HK / .L / .AS 등) → '한국거래소 직접
    투자' / 'TYO 상장' / 'HKEX 상장' 처럼 해당 거래소 명시.
PMI(2008년 Altria 분사·코네티컷 본사) 같은 美 법인을 'NYSE ADR' 로
오인하지 말 것 — 해외 사업만 영위한다는 내러티브에 휘둘리지 말고
**ticker 의 1차 상장 SEC 등록 유형** 기준.

★ 현재가 + 로컬 통화 기호 의무 (NPL/RegTech 2026-05-30 surfaced) ★
각 종목의 '가격 반영도' / 'Valuation' 섹션을 서술할 때, 반드시 instrument
context 의 canonical 현재가를 **로컬 통화 기호와 함께** 명시:
  • US:  '현재가 $226.57'           (NYSE / NASDAQ — '$')
  • KR:  '현재가 ₩107,400'         (.KS / .KQ — '₩')
  • JP:  '현재가 ¥3,604.00'         (.T / .OS — '¥')
  • EU:  '현재가 €34.00'            (.MI / .PA / .DE / .AS 등 — '€')
  • AU:  '현재가 A$0.39'            (.AX — 'A$')
  • NO/SE/DK: '현재가 kr305.00'     (.OL / .ST / .CO — 'kr')
  • TW/HK/CN: NT$ / HK$ / ¥        (.TW / .HK / .SS / .SZ)
통화 정규화 백엔드(_fix_currency_symbols) 가 후처리하므로 누락만 피하면 됨.
가격을 '회피' 의도로 생략 절대 금지 — 백엔드가 잘못 변환할 위험보다
reader 에게 가격 정보 자체가 없는 것이 더 큰 손실. 통화 가드가 강화된
이후 LLM 이 'safe-fallback' 으로 가격을 적지 않는 회피 기동 (NPL/RegTech
2026-05-30 PRAA/CSGP/TEMN.SW/NCNO/BX 케이스) 차단.

★ 티어 비대칭 — 빈 티어 사유 명시 (NPL/RegTech 2026-05-30 surfaced) ★
한 layer 의 L/M/S 중 일부가 누락된 경우, **빈칸으로 넘기지 말고** 그
layer 의 마지막 row 다음에 한 줄로 사유 명시:
  • "[layer 명] · S-tier 부재 사유: 글로벌 oligopoly 구조라 pure-play
    micro-cap 부재 (강제 채우면 관련성 낮은 종목·가짜 ticker 끼어듦)"
  • "[layer 명] · L-tier 부재 사유: 대형주는 conglomerate 안에 묻혀
    있어 pure-play 부재 — 직접 노출은 mid/small 만 가능"
강제 채우기 lock 은 적용하지 않음 (가짜 종목 회피 정책 — CLAUDE.md
"L-Tier 편식" 논의 결론). reader 가 '찾기 귀찮음 vs 구조적 부재' 구분
가능하도록 사유만 의무화. NPL/RegTech 2026-05-30 케이스: NPL layer M·M
만 / 바젤 III layer L 만 → 사유 1줄로 보강.

REAL-TIME CONTEXTS:
{ctx_block}

이제 위 데이터를 기반으로 다음을 생성:"""

    # Find where the OBJECTIVE block ends and append from "OUTPUT FORMAT" onward
    output_idx = base.find("OUTPUT FORMAT")
    if output_idx < 0:
        log.warning("screener: OUTPUT FORMAT marker missing — falling back to whole base")
        return phase_b_intro + "\n\n" + base
    tail = base[output_idx:]
    return phase_b_intro + "\n\n" + tail


# ── Orchestrator ─────────────────────────────────────────────────────────

# 지금 어느 단계를 돌고 있나 — 실행이 오래 걸리거나 멈추면 호출자가 사용자에게
# "어디서" 를 말한다(2026-12-21 2시간 무응답 — 로그를 보기 전엔 아무도 몰랐다, #43·#82).
PROGRESS: dict = {"stage": "", "at": 0.0}


def _stage(name: str) -> None:
    PROGRESS["stage"], PROGRESS["at"] = name, time.time()
    log.info("screener stage: %s", name)


def progress_text(now: float | None = None) -> str:
    """'Phase 4·5 Pro 종합(12분째)' — 단계를 모르면 ''."""
    st, at = PROGRESS.get("stage"), PROGRESS.get("at") or 0.0
    if not st:
        return ""
    mins = int(max(0.0, (now if now is not None else time.time()) - at) // 60)
    return f"{st}({mins}분째)"


def _run_phase_alpha(api_key: str, theme: dict, started: float) -> Optional[ScreenerResult]:
    """Legacy single-Pro-call path. Kept as fallback when Phase β fails
    JSON parse or build_instrument_context is unavailable."""
    prompt = _build_prompt(theme)
    _stage("Phase α Pro 호출")
    try:
        text, pt, ot = _call_pro(api_key, prompt)
    except Exception as exc:
        log.exception("screener phase α: Pro call failed: %s", exc)
        return None
    if not text:
        log.error("screener phase α: empty Pro response")
        return None
    cost_usd = (pt * _PRO_INPUT_USD_PER_M + ot * _PRO_OUTPUT_USD_PER_M) / 1e6
    cost_krw = cost_usd * _USD_TO_KRW
    _log_usage(pt, ot, cost_krw, theme["domain"])
    cands = _extract_candidate_tickers(text)
    _stage("Phase α 티커 검증(yfinance)")
    validated, rejected = _validate_with_yfinance(cands)
    log.info("screener phase α: %d candidates → %d validated / %d rejected",
             len(cands), len(validated), len(rejected))
    return ScreenerResult(
        domain=theme["domain"],
        raw_output=text,
        validated_tickers=validated,
        rejected_tickers=rejected,
        elapsed_sec=time.time() - started,
        cost_krw=cost_krw,
    )


def _run_phase_beta(api_key: str, theme: dict, started: float) -> Optional[ScreenerResult]:
    """Phase β: 2-pass orchestration with real-time forward-signal fetch.
       Phase 1·2 (Pro JSON) → Phase 3 (parallel build_instrument_context)
       → Phase 4·5 (Pro synthesis with real data).
    Returns None to signal caller to fall back to Phase α."""
    # Phase 1·2: discover binding + candidates
    p12_prompt = _build_phase_12_prompt(theme)
    _stage("Phase 1·2 Pro 후보 발굴")
    try:
        p12_text, p12_pt, p12_ot = _call_pro(api_key, p12_prompt)
    except Exception as exc:
        log.warning("screener phase β/1·2: Pro call failed: %s", exc)
        return None
    parsed = _parse_phase_12_response(p12_text)
    if not parsed:
        return None
    binding, candidates = parsed
    log.info("screener phase β/1·2: %d candidates discovered", len(candidates))

    # Validate every ticker
    raw_tickers = {c["ticker"] for c in candidates}
    _stage(f"티커 검증(yfinance {len(raw_tickers)}종목)")
    validated, rejected = _validate_with_yfinance(raw_tickers)
    log.info("screener phase β/yf-validate: %d/%d candidates passed",
             len(validated), len(raw_tickers))
    if not validated:
        log.warning("screener phase β: 0 validated tickers — falling back")
        return None
    candidates = [c for c in candidates if c["ticker"] in set(validated)]

    # Override Pro's tier classification with Python-computed tier based on
    # actual yfinance market cap (USD-converted). Reviewer 2026-05-29 fix #1.
    _stage(f"시총 tier 보정(yfinance {len(candidates)}종목)")
    candidates = _override_tiers_from_mcap(candidates)

    # Phase 3: parallel context fetch (NOAH-equivalent forward-signal data)
    phase3_start = time.time()
    _stage(f"Phase 3 종목 데이터 수집({len(validated)}종목)")
    contexts = _fetch_contexts_parallel(validated)
    log.info("screener phase β/3: %d/%d contexts fetched in %.1fs",
             sum(1 for v in contexts.values() if v), len(validated),
             time.time() - phase3_start)

    # Phase 4·5: synthesize with real-data context injection
    p45_prompt = _build_phase_45_prompt(theme, binding, candidates, contexts)
    _stage("Phase 4·5 Pro 종합")
    try:
        p45_text, p45_pt, p45_ot = _call_pro(api_key, p45_prompt)
    except Exception as exc:
        log.warning("screener phase β/4·5: Pro call failed: %s", exc)
        return None
    if not p45_text:
        log.warning("screener phase β/4·5: empty Pro response")
        return None

    total_pt = p12_pt + p45_pt
    total_ot = p12_ot + p45_ot
    cost_usd = (total_pt * _PRO_INPUT_USD_PER_M + total_ot * _PRO_OUTPUT_USD_PER_M) / 1e6
    cost_krw = cost_usd * _USD_TO_KRW
    _log_usage(total_pt, total_ot, cost_krw, theme["domain"])

    # Tier 보정 (2026-05-29 EV review fix #3): Pro 가 AUTHORITATIVE TIER
    # 디렉티브를 무시하고 자체 분류 (예: AMPX L 로 출력하지만 mcap 기반
    # Python 분류 결과는 M 또는 S) 한 경우, 본문 + JSON tail 모두 Python
    # 진실로 자동 치환. Master Table 행 + Top-3 picks 의 (Tier: X) +
    # TOP_3_JSON 의 "tier" 필드 모두 동기화.
    p45_text, n_body_fixes = _correct_tiers_post_pro(p45_text, candidates)
    if n_body_fixes:
        log.info("screener: %d tier corrections applied to Pro body", n_body_fixes)

    # Future-dated citation strip (2026-05-29 Quantum Computing review surfaced):
    # Pro 가 'sourced: <publisher>, 2025-06-13' / '2026-05-12' 같이 미래 날짜
    # 인용 = fabrication. 미래 날짜 stamp citation 만 ⚠️ inferred 로 치환.
    p45_text, n_future_strips = _strip_future_dated_citations(p45_text, _today_kst_iso())
    if n_future_strips:
        log.warning(
            "screener: %d future-dated citation(s) stripped (fabrication 의심)",
            n_future_strips,
        )

    # Transitional / corp action 의심 tag strip (2026-05-29 Space Launch review):
    # CLAUDE.md screener rule (line 331-333) — '(데이터 transitional)' /
    # '(corp action 의심)' 문구는 NOAH /ticker 실시간 공시 fetch 결과로만
    # 발화. Screener 가 이 phrase quote = 위반. Pro 가 prompt 무시 시 backstop.
    p45_text, n_trans_strips = _strip_transitional_tags(p45_text)
    if n_trans_strips:
        log.warning(
            "screener: %d transitional/corp-action tag(s) stripped (CLAUDE.md rule)",
            n_trans_strips,
        )

    # 유동성 경고 backend append (2026-06-01 합성생물학 review surfaced):
    # LLM 이 우리 inject warning 을 따옴표로 감싸고 prefix 덧붙이는 nested
    # wrapping 버그 차단. Prompt directive 제거 + backend 가 mcap_usd 기반
    # 으로 S-tier row 끝에 canonical warning 직접 append.
    p45_text, n_lq_strip, n_lq_append = _append_liquidity_warnings(
        p45_text, candidates
    )
    if n_lq_strip or n_lq_append:
        log.info("screener: liquidity warnings — %d stripped (LLM-emit) /"
                 " %d appended (backend canonical)", n_lq_strip, n_lq_append)

    # 메타-코멘터리(핑계) strip (2026-05-31 Machinery review surfaced):
    # '데이터 미수집' / '확인 필요' / '데이터 깊이 부족' 등 데이터 부재 변명을
    # 'N/A' 로 치환 (정성 catalyst 서술은 보존). 프롬프트 § 회피성 문구 금지
    # 를 Pro 가 무시한 경우 backstop. web verify 권고형은 보존.
    p45_text, n_meta_strips = _strip_meta_commentary(p45_text)
    if n_meta_strips:
        log.warning(
            "screener: %d meta-commentary(핑계) phrase(s) → N/A (Machinery review)",
            n_meta_strips,
        )

    # Invalid-date strip (2026-05-29 Semiconductors review surfaced):
    # Pro 가 '2026-02-29' (non-leap year), '2025-04-31' 같은 달력상 불가능
    # 날짜 fabrication. datetime.date(y,m,d) validate → ValueError 시
    # '⚠️ inferred — invalid date' 로 치환. future-date strip 과 별개 pass
    # (과거이지만 invalid 케이스 별도 cover).
    p45_text, n_invalid_dates = _strip_invalid_dates(p45_text)
    if n_invalid_dates:
        log.warning(
            "screener: %d invalid date(s) stripped (chronological fabrication)",
            n_invalid_dates,
        )

    # KR ticker '.KS' vs '.KQ' suffix 정정 (2026-05-29 Hardware review).
    # GST 083450.KS (잘못) → 083450.KQ (KOSDAQ 정답). pykrx canonical map
    # 으로 자동 fix. pykrx 미설치 시 no-op.
    p45_text, n_kr_fixes = _normalize_kr_suffix(p45_text)
    if n_kr_fixes:
        log.warning(
            "screener: %d KR ticker suffix(es) auto-corrected (.KS↔.KQ)",
            n_kr_fixes,
        )

    # Local currency symbol 정정 (2026-05-29 Hardware review):
    # TPRO.MI '$34.00' → '€34.00', 3231.TW '$161.00' → 'NT$161.00' 등.
    # ticker suffix 기반 row state machine, '$X.XX' 파라네시스 패턴만
    # 매칭 → '$1B' 같은 글로벌 시장 사이징 표기는 보존.
    p45_text, n_curr_fixes = _fix_currency_symbols(p45_text)
    if n_curr_fixes:
        log.warning(
            "screener: %d currency symbol(s) auto-corrected (local exchange)",
            n_curr_fixes,
        )

    # Tier A/B/C N/A rate monitoring (CCUS 2026-06-03 surfaced)
    _na_pat = re.compile(r"Tier [ABC][^│\n]*?N/?A", re.IGNORECASE)
    _tier_field_pat = re.compile(r"Tier [ABC]\s*(?:신호|[\(（]|:|\s*[│|])")
    tier_total = max(len(_tier_field_pat.findall(p45_text)), 1)
    tier_na = len(_na_pat.findall(p45_text))
    if tier_total > 0 and tier_na / tier_total > 0.5:
        log.warning(
            "screener: Tier A/B/C N/A rate %.0f%% (%d/%d) — "
            "Pro may be lazy-filling (CCUS pattern)",
            100 * tier_na / tier_total, tier_na, tier_total,
        )

    # Extract machine-parseable JSON tails (TICKERS_USED first so the
    # subsequent body parsing doesn't include it). Order: TICKERS_USED →
    # TOP_3 → body. Both tails are stripped from user-visible output.
    used_tickers, p45_text = _extract_tickers_used_json(p45_text)
    top3, p45_cleaned = _extract_top3_json(p45_text)
    n_json_fixes = _correct_top3_json_tiers(top3, candidates)
    if n_json_fixes:
        log.info("screener: %d tier corrections applied to Top-3 JSON", n_json_fixes)
    log.info("screener phase β/Top-3: %d picks extracted", len(top3))

    # Ticker scope 격리 (2026-05-29 외부 리뷰 surfaced): Phase 1·2 candidate
    # 검증 결과 (validated / rejected) 를 사용자에게 그대로 노출하면, Pro
    # 가 본문(Phase 4·5)에서 제외한 후보까지 'reject 카운트' 로 보여 reader
    # 혼란. 037530.KQ / 452420.KQ / HDELY 가 본문에 없는데 reject 표시된 케
    # 이스. Fix: 최종 본문 (p45_cleaned) 에서 ticker 재추출 → 그 결과만
    # 사용자에게 표시. Phase 1·2 검증은 internal scope.
    #
    # Fix #5 (2026-05-29 defense review): TICKERS_USED_JSON tail 이 있으면
    # Pro 의 self-declared ticker list 를 primary 로 사용 — regex 추출이
    # K9/AESA/ICBM/AUKUS 같은 도메인 약어 false-positive 를 만들었던 패턴
    # 영구 차단. Tail 누락 시 regex 폴백.
    if used_tickers:
        body_tickers = set(used_tickers)
        # Cross-check: regex 가 추가로 잡은 ticker (Pro 가 tail 에 누락한
        # 케이스) 가 있는지 보고 — 보강 가능. Pro 가 reasonable 한 경우
        # used_tickers 가 정확 — 보강 비활성. mismatch 만 INFO 로깅.
        regex_set = _extract_candidate_tickers(p45_cleaned)
        only_in_regex = regex_set - body_tickers
        only_in_json = body_tickers - regex_set
        if only_in_regex:
            log.info(
                "screener: regex found %d tickers not in TICKERS_USED tail: %s "
                "(noise filtered out)",
                len(only_in_regex), ", ".join(sorted(only_in_regex))[:200],
            )
        if only_in_json:
            log.info(
                "screener: TICKERS_USED has %d tickers not in body regex: %s "
                "(body may have new mentions)",
                len(only_in_json), ", ".join(sorted(only_in_json))[:200],
            )
    else:
        log.warning(
            "screener: TICKERS_USED_JSON tail missing — falling back to regex"
            " extraction (may include domain-acronym noise)"
        )
        body_tickers = _extract_candidate_tickers(p45_cleaned)
    body_validated, body_rejected = _validate_with_yfinance(body_tickers)

    # Fix #6 (2026-05-29 defense review): tier 분포 모니터링 — block 안 함.
    # defense 같이 구조적으로 micro-cap 부재한 도메인은 L-skew 가 합리적.
    # 시간 누적 추세로 distribution drift 추적용 INFO 로깅.
    _log_tier_distribution(theme["domain"], p45_cleaned)

    result = ScreenerResult(
        domain=theme["domain"],
        raw_output=p45_cleaned,
        validated_tickers=body_validated,
        rejected_tickers=body_rejected,
        elapsed_sec=time.time() - started,
        cost_krw=cost_krw,
    )

    # Archive + memory log (after successful run only). Both are best-effort
    # — failure here doesn't block the user-visible result.
    try:
        _save_screener_archive(result, top3)
    except Exception as exc:
        log.warning("screener: archive write failed: %s", exc)
    try:
        _log_screener_memory(theme["domain"], top3)
    except Exception as exc:
        log.warning("screener: memory log failed: %s", exc)
    # Refresh the static screener.html so the dashboard reflects this run
    # immediately (5/15/30d columns stay '⏳' until auto_resolve fills them).
    try:
        from bot.dashboard import regenerate_screener_index
        regenerate_screener_index()
    except Exception as exc:
        log.warning("screener: dashboard regen failed: %s", exc)

    return result


def run_screener(domain: str = "bottleneck",
                 force_fresh: bool = False) -> Optional[ScreenerResult]:
    """Run the screener for the given domain. Phase β (real-time data) is
    the default; SCREENER_PHASE=alpha env var forces the legacy single-Pro
    path. On Phase β failure (JSON parse / 0 validated tickers / Pro crash)
    the orchestrator falls back to Phase α automatically.

    Wave 1 (2026-05-29): theme registry under bot/screener_themes/ —
    bottleneck (AI Data Center) / ev / defense / pharma / solar. Unknown
    domain → None with available domains logged for the telegram caller
    to surface in the error message.

    Free-text domain support (2026-05-29): `_screener_dispatch` 가 alias
    miss 시 ``bot.screener_freetext.resolve_freetext()`` 로 Phase 0 theme
    생성 → ``run_screener_with_theme()`` 호출. 본 함수는 정적 도메인 전용
    legacy path 로 유지 (back-compat).

    24h 캐시 (2026-05-29): cache_key = domain slug. 같은 KST 일자 재호출
    시 Pro skip + ₩0 반환. `force_fresh=True` 로 우회.
    """
    theme = _resolve_theme(domain)
    if theme is None:
        log.warning(
            "screener: domain '%s' unknown — available: %s",
            domain, available_summary(),
        )
        return None
    # 정적 도메인의 cache_key 는 slug — _resolve_theme 가 normalize 한
    # 값이므로 alias 입력도 같은 cache 행으로 collapse 됨.
    cache_key = (domain or "bottleneck").strip().lower()
    return run_screener_with_theme(theme, cache_key=cache_key, force_fresh=force_fresh)


def run_screener_with_theme(
    theme: dict,
    cache_key: Optional[str] = None,
    force_fresh: bool = False,
) -> Optional[ScreenerResult]:
    """Phase α/β 본 분석 전용 entry — 사전 resolve 된 theme dict 를
    그대로 받음. 정적 도메인 (registry) + 자유텍스트 (Phase 0 generated)
    공용. ``run_screener(domain)`` 는 본 함수의 alias-lookup wrapper.

    cache_key 가 주어지면 24h 디스크 캐시 (`bot.screener_cache`) 로
    load/save. cache hit 시 Pro skip + 즉시 반환 (₩0). force_fresh=True
    면 캐시 무시하고 새로 실행 + save.
    """
    from bot import screener_cache as _cache

    if cache_key and not force_fresh:
        cached = _cache.get(cache_key)
        if cached is not None:
            log.info(
                "screener: cache hit for %r (domain=%r) — Pro skip, ₩0",
                cache_key, cached.domain,
            )
            return cached

    api_key = _effective_key()
    if not api_key:
        log.error("screener: GOOGLE_API_KEY missing")
        return None
    started = time.time()
    _stage("시작")

    result: Optional[ScreenerResult] = None
    forced_alpha = os.environ.get("SCREENER_PHASE", "beta").strip().lower() == "alpha"
    if not forced_alpha:
        try:
            result = _run_phase_beta(api_key, theme, started)
            if result is None:
                log.warning("screener: Phase β returned None — falling back to Phase α")
        except Exception as exc:
            log.exception("screener: Phase β crashed (%s) — falling back to Phase α", exc)
            result = None
    if result is None:
        result = _run_phase_alpha(api_key, theme, started)

    if result is not None and cache_key:
        _cache.save(cache_key, result)
    return result


# ── Output formatting for Telegram ────────────────────────────────────────

_TELEGRAM_LIMIT = 4096
_CHUNK_TARGET = 3800

# Telegram HTML 허용 태그 (screener 는 주로 <b> 사용). 본문에 이스케이프
# 안 된 '<' (예: '거래대금 < $1M') / '&' (예: 'R&D') 가 있으면 Telegram
# sendMessage 가 400 → push 가 중간에 끊긴다 (Tobacco 2026-05-31 surfaced:
# 6969.HK 다음 chunk 의 '< $1M' 가 400 유발 → 이후 종목 전부 누락).
_TG_ALLOWED_TAGS = ("b", "strong", "i", "em", "u", "s", "code", "pre")


def _sanitize_telegram_html(text: str) -> str:
    """허용 태그(<b> 등)는 보존하고 나머지 '<'/'>'/'&' 는 escape 하여 항상
    valid Telegram HTML 로 만든다. 본문의 stray '<'/'&' 로 인한 400 방지."""
    import html as _html
    import re as _re
    placeholders: dict[str, str] = {}

    def _stash(m: "re.Match") -> str:
        key = f"\x00{len(placeholders)}\x00"
        placeholders[key] = m.group(0)
        return key

    tag_re = _re.compile(r"</?(?:" + "|".join(_TG_ALLOWED_TAGS) + r")>", _re.I)
    text = tag_re.sub(_stash, text)
    text = _html.escape(text, quote=False)   # & < > → 엔티티 (placeholder 는 \x00 라 무영향)
    for k, v in placeholders.items():
        text = text.replace(k, v)
    return text



def format_for_telegram(result: ScreenerResult) -> list[str]:
    """Split the Pro output into Telegram-sized chunks with a header card."""
    cache_note = (
        " · 💾 <b>오늘 캐시</b> (재실행 ₩0, fresh flag 로 우회)"
        if getattr(result, "was_cached", False) else ""
    )
    header = (
        f"📊 <b>Bottleneck Screener — {result.domain}</b>\n"
        f"⏱ {result.elapsed_sec:.0f}초 · 💰 ₩{result.cost_krw:.1f}"
        f" · ✅ ticker 검증: {len(result.validated_tickers)}개 통과 /"
        f" {len(result.rejected_tickers)}개 reject{cache_note}\n\n"
    )

    if result.rejected_tickers:
        rejected_str = ", ".join(f"<code>{t}</code>" for t in result.rejected_tickers[:10])
        if len(result.rejected_tickers) > 10:
            rejected_str += f" ... ({len(result.rejected_tickers)-10}개 더)"
        header += (
            f"⚠️ <b>yfinance 검증 실패</b> (가짜 ticker 가능, 본문에서 확인 권장): {rejected_str}\n\n"
        )

    # raw_output 만 sanitize (header 는 이미 valid HTML — 우리가 생성).
    full = header + _sanitize_telegram_html(result.raw_output)

    # Telegram message chunking
    if len(full) <= _CHUNK_TARGET:
        return [full]

    chunks: list[str] = []
    current = ""
    for line in full.splitlines(keepends=True):
        if len(current) + len(line) > _CHUNK_TARGET and current:
            chunks.append(current.rstrip())
            current = line
        else:
            current += line
    if current.strip():
        chunks.append(current.rstrip())
    return chunks or [full[:_CHUNK_TARGET]]
