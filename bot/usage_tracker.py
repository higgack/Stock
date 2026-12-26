"""Tracks Gemini API usage by hooking LangChain's callback system.

Each analysis writes two record types to ``~/.tradingagents/usage.jsonl``:
  - ``llm_call`` per Gemini call: model, prompt + completion tokens, cost
  - ``analysis`` per /TICKER request: ticker, elapsed time, cache_hit flag
  - ``failure``  per timeout / exception in the main bot (cost-aware
    failure visibility — written from ``bot.telegram_bot``)

The ``/usage`` command reads the JSONL, aggregates over today / 7d / 30d,
and renders a digest with model breakdown, a 7-day bar chart, and the
most-analyzed tickers. Records older than ``ROTATION_DAYS`` are evicted
from the file on the next read so it stays bounded.

Pricing is the public Google AI rate sheet for Gemini 2.5 (USD per 1M
tokens), converted at the constant ``KRW_PER_USD`` defined below. Edit
that constant if the FX rate drifts materially.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

try:
    from langchain_core.callbacks import BaseCallbackHandler
except ImportError:  # pragma: no cover - langchain absent (lightweight env)
    # Only UsageCallback needs the real base class; the cost/aggregation
    # helpers (sum_analysis_cost_krw, load_records, estimate_cost_usd, …) are
    # pure and must stay importable where langchain isn't installed.
    BaseCallbackHandler = object  # type: ignore[assignment,misc]

log = logging.getLogger(__name__)

USAGE_LOG = Path.home() / ".tradingagents" / "usage.jsonl"
ROTATION_DAYS = 30
# 로테이션으로 파일에서 빠지는 llm_call 비용을 영구 적산하는 롤업 —
# '누적(전체)' 비용 표기(대시보드·/usage)가 30일 로테이션에도 참이 되게
# (사용자 2026-07-05 '비용카드는 오늘/이번달/누적'). 누적 = 롤업 + 현재 파일.
ROLLUP_PATH = USAGE_LOG.with_name("usage_rollup.json")

# Gemini 2.5 public pricing — USD per 1,000,000 tokens.
# Source: https://ai.google.dev/gemini-api/docs/pricing  (≤200K input tier).
_PRICING: dict[str, dict[str, float]] = {
    "gemini-2.5-flash":      {"in": 0.30,  "out": 2.50},
    "gemini-2.5-flash-lite": {"in": 0.10,  "out": 0.40},
    "gemini-2.5-pro":        {"in": 1.25,  "out": 10.00},
}

# What each model tier does in our pipeline. Surfaced by /usage so the
# user can see WHAT the dollars are buying, not just how many calls.
MODEL_PURPOSE: dict[str, str] = {
    "gemini-2.5-flash":      "4명 분석가 (시장 / 감정 / 뉴스 / 펀더멘털)",
    "gemini-2.5-flash-lite": "Bull/Bear 토론 + Risk 3인 토론",
    "gemini-2.5-pro":        "결정 3노드 (Research Mgr / Trader / Portfolio Mgr)",
}

# Static FX. Edit when the rate drifts materially; we don't fetch live
# rates here because /usage should stay fast and offline-tolerant.
KRW_PER_USD = 1380

# `_extract_token_usage` 가 모델을 못 읽었을 때 적는 이름.
# 분류기와 기록부가 같은 상수를 봐야 갈리지 않는다(#38).
UNRECORDED_MODEL = "unknown"


# 단가표에 없는 모델을 **모델당 한 번만** 알리기 위한 기억(#25 늘 뜨는 경고
# 금지). 테스트는 이걸 monkeypatch 로 갈아끼워 격리한다(#30).
_UNPRICED_SEEN: set[str] = set()


def is_priced(model: str) -> bool:
    """단가표에 있는 모델인가 — 원장이 ₩0 을 사실인 척 적지 않게(#43)."""
    return model in _PRICING


def is_unpriced_record(rec: dict) -> bool:
    """이 레코드의 비용이 **단가 미등재 때문에** 0 인가.

    ⚠️ 저장된 표식만 믿으면 안 된다(독립 리뷰 2026-09-08 실측): 이 원장에 쓰는
    곳이 13곳인데 표식을 붙이는 곳은 둘뿐이고(#24 열거형), 이 커밋 **이전**
    레코드엔 아예 없다. 그래서 **모델 이름을 단가표에 대조**하는 쪽을 같이 둔다
    — 읽는 쪽이 원천(단가표)에 직접 물으면 쓰는 쪽이 몇 곳이든 안 샌다(#86).
    저장된 표식도 그대로 존중한다: 나중에 그 모델이 `_PRICING` 에 추가되면
    이름 대조는 '있음'이 되지만 **그때 저장된 cost_usd 는 여전히 0** 이므로,
    표식이 있는 옛 레코드는 계속 미등재로 세야 사실이다.
    """
    if rec.get("unpriced"):
        return True
    m = rec.get("model")
    return bool(m) and not is_priced(m)


def is_unrecorded_model(rec: dict) -> bool:
    """모델 이름을 **못 읽어서** ₩0 인가 — 단가표 문제가 아니다.

    `_extract_token_usage` 는 모델을 못 찾으면 `"unknown"` 으로 적는다. 그
    이름은 `_PRICING` 에 넣을 수 있는 것이 아니므로, '단가 미등재' 와 같은
    라벨로 묶으면 화면이 **이행 불가능한 처방**을 준다(#82·#260).
    """
    return (rec.get("model") or UNRECORDED_MODEL) == UNRECORDED_MODEL


def counts_as_unpriced(rec: dict) -> bool:
    """₩0 으로 적힌 llm_call 인가 — 화면·CLI 가 **같은 술어**로 세게(#38).

    ⚠️ `is_unpriced_record` 만 쓰면 `model` 이 **빈** 레코드가 어느 버킷에도
    안 들어간다(그 함수는 모델 이름이 있어야 True). 그런데 `--check` 의 원장
    스캔은 그걸 `unrecorded` 로 세므로 CLI 와 화면이 다른 수를 말한다
    (독립 리뷰 2026-09-09 실측).
    """
    return is_unpriced_record(rec) or is_unrecorded_model(rec)


def split_unpriced(records) -> dict:
    """₩0 으로 적힌 호출을 **처방이 다른 두 갈래**로 가른다(#82).

    - `missing_rate` — 단가표에 없는 모델. `_PRICING` 에 공식 요율로 추가하면
      고쳐진다(그때 공표 요율 핀 회귀도 같이 갱신, `_RATE_PIN`).
    - `no_model` — 모델을 못 읽어 `"unknown"`(또는 빈 값)으로 적힌 것.
      기록 경로(`_extract_token_usage`) 문제라 요율표로는 고칠 수 없다.
      규모를 알 수 있게 토큰 합도 같이 센다(#202 숫자로 말하라).

    ⚠️ `trade/llm_usage` 는 호출부가 모델 이름을 **명시해** 넘기므로 거기선
    `no_model` 이 구조적으로 생기지 않는다 — 그쪽 라벨은 지금도 참이라
    건드리지 않는다(잊은 게 아니다, #55).
    """
    out = {"missing_rate": 0, "no_model": 0, "total": 0, "no_model_tokens": 0,
           "no_model_first": 0.0, "no_model_last": 0.0}
    for rec in records or []:
        if rec.get("type") != "llm_call" or not counts_as_unpriced(rec):
            continue
        out["total"] += 1
        if is_unrecorded_model(rec):
            out["no_model"] += 1
            out["no_model_tokens"] += int(_num(rec.get("prompt_tokens"))
                                          + _num(rec.get("completion_tokens")))
            # ⚠️ ts 가 없으면 **아무 시각도 지어내지 않는다** — 'now' 를 붙이면
            #    82일 전 일회성이 오늘 일이 된다(#165).
            ts = _num(rec.get("ts"))
            if ts:
                out["no_model_first"] = min(out["no_model_first"] or ts, ts)
                out["no_model_last"] = max(out["no_model_last"], ts)
        else:
            out["missing_rate"] += 1
    return out


def kst_span(first: float, last: float) -> str:
    """[first, last] 를 KST 한 줄로. 화면·CLI 가 **같은 포맷터**를 쓴다(#38).

    시각을 못 재면 단정하지 않는다(#165) — 침묵도 빈칸도 아니고 '미기록'
    이라고 말한다(#43).
    """
    a, b = first or 0.0, last or 0.0
    if not a or not b:
        return "시각 미기록"
    kst = timezone(timedelta(hours=9))
    fmt = "%Y-%m-%d %H:%M"
    lo = datetime.fromtimestamp(a, kst).strftime(fmt)
    hi = datetime.fromtimestamp(b, kst).strftime(fmt)
    return f"{lo} KST" if lo == hi else f"{lo} ~ {hi} KST"


def unpriced_notes(sp: dict, window: str, *, now: float | None = None) -> list[str]:
    """₩0 집계 경고를 **한 곳에서** 만든다 — 비용카드·`/usage` 공용(#38).

    문구를 두 화면에 각각 적어 두면 한쪽만 고쳐진다. 이 세션에서 실제로
    그랬다(#147 — `unknown` 라벨을 카드에서 고치고 `/usage` 를 안 봤다).

    ⚠️ 두 갈래 **모두** ₩0 으로 집계되므로 '실제 비용은 더 큼' 은 양쪽에
    적는다(#43·#284). 갈리는 건 **처방**이다(#82).
    ⚠️ 구간은 모델 미기록 갈래가 **실제로 잰 것**이라 그 줄에만 붙인다 —
    옆 갈래에 붙이면 라벨이 거짓말한다(#34).
    """
    out: list[str] = []
    if sp.get("missing_rate"):
        out.append(f"⚠️ 단가 미등재 {sp['missing_rate']}콜({window}) — "
                   "실제 비용은 더 큼")
    if sp.get("no_model"):
        # ⚠️ 마지막 미기록이 `--check` ⑥ 의 '최근' 창(_RECENT_DAYS) 밖이면 지금 나는
        #    일이 아니라 원장에 남은 **과거분**이다 — 원장이 굴러갈 때까지 매일 ⚠️ 로
        #    그대로 떠 화면 감사가 '며칠째 그대로' ❌ 로 올렸다(2026-11-15, 고칠 것
        #    없는 ❌ 는 진짜 ❌ 를 가린다 #260). 사실(콜 수·구간·과소 집계)은 그대로
        #    적고 등급만 ℹ️ 로 — 판정은 ⑥ 과 같은 창(#38). 시각이 없으면 최근인지
        #    못 재므로 ⚠️ 를 둔다(#54).
        _last = _num(sp.get("no_model_last"))
        _now = time.time() if now is None else now
        _past = bool(_last) and _last < _now - _RECENT_DAYS * 86400
        out.append(
            ("ℹ️" if _past else "⚠️")
            + f" 모델 미기록 {sp['no_model']}콜({window}) · "
            f"{kst_span(sp.get('no_model_first'), sp.get('no_model_last'))}"
            " — 실제 비용은 더 큼 · 기록 경로 문제(요율표 아님)"
            + (f" · 최근 {_RECENT_DAYS}일엔 없음(과거분)" if _past else ""))
    return out


def genai_tokens(resp) -> tuple[int, int]:
    """google-genai 응답 → (입력 토큰, 청구되는 출력 토큰).

    Gemini 2.5 는 내부 추론(thinking) 토큰을 **출력 요금**으로 청구하지만
    `candidates_token_count` 에는 넣지 않고 `thoughts_token_count` 로 따로 준다.
    출력에 그걸 빼고 적으면 원장이 청구보다 작게 나온다 — Daily Byte·청약·
    부동산(Pro, thinking 상한 없음)과 번역(Flash 기본 thinking)이 그랬다
    (2026-12-05 GCP 11월 청구서 대조, 사용자 "우리쪽에서 줄일수 있는 방안").
    직접 호출하는 경로가 같은 계산을 하도록 한 곳에 둔다(#38). 메타가 없거나
    이상하면 0 — 비용 기록이 호출을 깨면 안 된다."""
    um = getattr(resp, "usage_metadata", None)
    if not um:
        return 0, 0

    def _n(name: str) -> int:
        try:
            return int(getattr(um, name, 0) or 0)
        except (TypeError, ValueError):
            return 0

    return (_n("prompt_token_count"),
            _n("candidates_token_count") + _n("thoughts_token_count"))


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cached_tokens: int = 0,
) -> float:
    """USD cost of a single LLM call. Returns 0 for unrecognised models.

    `cached_tokens` (BUG3, 2026-05-29 audit): the portion of `prompt_tokens`
    served from a Gemini explicit context cache. Gemini bills cached input
    at ~25% of the normal input rate, so the cached tokens are discounted
    75%. `prompt_tokens` from usage_metadata is the TOTAL input (cached +
    fresh), so we subtract 0.75×cached to get the effective billable input.
    Defaults to 0 → identical to the previous behaviour when no cache hit."""
    rate = _PRICING.get(model)
    if not rate:
        # ⚠️ 조용한 ₩0 금지. 모델 id 가 바뀌면(2.5→3.0 류) 모든 호출이 0 으로
        # 적히고 **비용카드가 '공짜'라고 말한다** — 값이 다 '있어서' 어떤
        # 감사도 안 걸린다(#284·#43·#82). 단가를 지어낼 수는 없으므로(#32)
        # 0 은 그대로 두되 **모델 이름을 대서** 알린다.
        # 모델당 한 번만 — 늘 뜨는 경고는 아무것도 안 재는 것과 같다(#25·#260).
        if model not in _UNPRICED_SEEN:
            _UNPRICED_SEEN.add(model)
            log.warning("usage_tracker: 단가 미등재 모델 %r — 이 호출들의 비용이 "
                        "0 으로 집계된다. _PRICING 에 추가할 것", model)
        return 0.0
    cached_tokens = max(0, min(cached_tokens, prompt_tokens))
    effective_input = prompt_tokens - 0.75 * cached_tokens
    return (
        effective_input * rate["in"] + completion_tokens * rate["out"]
    ) / 1_000_000


_write_lock = Lock()


def _append(record: dict) -> None:
    """Atomic append to the JSONL log. Process-safe at the OS level
    (POSIX append() is atomic for ≤PIPE_BUF), thread-safe via the lock."""
    USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    try:
        with _write_lock:
            with open(USAGE_LOG, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception as exc:
        log.warning("usage_tracker: write failed: %s", exc)


def _extract_token_usage(response) -> tuple[str, int, int]:
    """Pull (model, prompt_tokens, completion_tokens) out of an LLMResult.

    Different LangChain provider integrations (and different versions of
    the Google one) put these in slightly different places. Try the
    documented locations in order and fall through to zeros if none
    match — wrong numbers are worse than missing numbers in a cost log.
    """
    output = getattr(response, "llm_output", None) or {}
    model = output.get("model_name") or output.get("model") or ""

    usage = output.get("token_usage") or {}
    if not usage:
        # google_genai surfaces it on each generation as usage_metadata
        for batch in getattr(response, "generations", []) or []:
            for gen in batch:
                gen_info = getattr(gen, "generation_info", None) or {}
                usage = gen_info.get("usage_metadata") or {}
                if usage:
                    break
                # newer langchain versions: directly on the message
                msg = getattr(gen, "message", None)
                msg_usage = getattr(msg, "usage_metadata", None) if msg else None
                if msg_usage:
                    usage = dict(msg_usage)
                    break
            if usage:
                break

    prompt_tokens = (
        usage.get("prompt_tokens")
        or usage.get("input_tokens")
        or usage.get("prompt_token_count")
        or 0
    )
    completion_tokens = (
        usage.get("completion_tokens")
        or usage.get("output_tokens")
        # 원시 genai 키만 왔으면 thinking 도 청구 출력이다(genai_tokens 와 같은 규칙, #38).
        or ((usage.get("candidates_token_count") or 0)
            + (usage.get("thoughts_token_count") or 0))
        or 0
    )
    # BUG3 (2026-05-29 audit): cached input tokens (Gemini explicit cache
    # hit) are reported separately and billed at ~25%. langchain surfaces
    # them under input_token_details.cache_read on the message usage, or
    # cached_content_token_count in the raw genai usage_metadata. Capture
    # for cost discounting + cache-effectiveness visibility.
    details = usage.get("input_token_details") or {}
    cached_tokens = (
        (details.get("cache_read") if isinstance(details, dict) else 0)
        or usage.get("cached_content_token_count")
        or usage.get("cache_read_input_tokens")
        or 0
    )

    if not model:
        # Last-resort: scan generation kwargs for a model field.
        for batch in getattr(response, "generations", []) or []:
            for gen in batch:
                info = getattr(gen, "generation_info", None) or {}
                model = info.get("model") or info.get("model_name") or ""
                if model:
                    break
                # 토큰은 `message.usage_metadata` 까지 찾아가면서 모델은 거기
                # 옆(`response_metadata`)을 안 봤다 — 토큰은 있는데 모델만
                # 'unknown' 인 레코드의 원인 후보다(VM `--check` 2026-11-08:
                # 17콜, 마지막 06:43 — 과거분이 아니었다. 원인은 아직 안
                # 쟀다 — 다음 `--check` 의 `model_src` 가 가른다, #165).
                msg = getattr(gen, "message", None)
                meta = getattr(msg, "response_metadata", None) if msg else None
                if isinstance(meta, dict):
                    model = meta.get("model_name") or meta.get("model") or ""
                if model:
                    break
            if model:
                break

    return (
        model or UNRECORDED_MODEL,
        int(prompt_tokens or 0),
        int(completion_tokens or 0),
        int(cached_tokens or 0),
    )


def _requested_model(serialized, kwargs: dict) -> str:
    """호출 **시작** 때 요청한 모델 이름 — 응답이 모델을 안 실어 올 때의 폴백.

    langchain-google-genai 는 응답의 모델 이름(`model_version`)을 **종료
    사유(finish_reason)가 있는 마지막 조각에만** 싣는다 — 잘리거나 비정상
    종료된 응답은 토큰은 있어도 모델이 없을 수 있다(SDK 소스 확인 — 17콜이
    그 경로였는지는 안 쟀다). 요청한 이름은 시작 콜백이 늘 안다
    (`metadata.ls_model_name` · `invocation_params.model`)."""
    meta = kwargs.get("metadata") or {}
    inv = kwargs.get("invocation_params") or {}
    ser = ((serialized.get("kwargs") or {}) if isinstance(serialized, dict)
           else {})
    for src in (meta.get("ls_model_name"), inv.get("model"),
                inv.get("model_name"), ser.get("model"), ser.get("model_name")):
        if isinstance(src, str) and src.strip():
            # 요청 이름은 `models/gemini-2.5-flash` 꼴로 올 수 있다 — 단가표
            # 키와 맞추려면 접두를 벗긴다(원천 SDK 의 정규화와 같은 규칙).
            return src.strip().rsplit("/", 1)[-1]
    return ""


# 시작 콜백이 본 요청 모델 — 종료 콜백이 run_id 로 꺼낸다. 끝·에러에서 지우고,
# 그래도 남는 것(콜백이 끝을 못 받은 실행)이 쌓이지 않게 상한을 둔다.
_REQ_MODEL_CAP = 512


class UsageCallback(BaseCallbackHandler):
    """LangChain callback that writes one ``llm_call`` record per
    Gemini invocation. Wire it into the LLM client via
    ``llm_kwargs['callbacks'] = [UsageCallback()]``.
    """

    def __init__(self) -> None:
        super().__init__()
        self._req_model: dict = {}
        self._req_lock = Lock()

    def _remember_request(self, serialized, kwargs: dict) -> None:
        try:
            rid = kwargs.get("run_id")
            name = _requested_model(serialized, kwargs)
            if rid is None or not name:
                return
            with self._req_lock:
                if len(self._req_model) >= _REQ_MODEL_CAP:
                    self._req_model.pop(next(iter(self._req_model)))
                self._req_model[rid] = name
        except Exception as exc:
            log.warning("usage_tracker: start capture failed: %s", exc)

    def _pop_request(self, run_id) -> str:
        if run_id is None:
            return ""
        with self._req_lock:
            return self._req_model.pop(run_id, "")

    def on_chat_model_start(self, serialized, messages, **kwargs):  # type: ignore[override]
        # 정의하지 않으면 langchain 이 NotImplementedError 를 받고
        # on_llm_start 로 떨어진다 — 그 경로도 아래에서 같이 받는다.
        self._remember_request(serialized, kwargs)

    def on_llm_start(self, serialized, prompts, **kwargs):  # type: ignore[override]
        self._remember_request(serialized, kwargs)

    def on_llm_error(self, error, **kwargs):  # type: ignore[override]
        self._pop_request(kwargs.get("run_id"))

    def on_llm_end(self, response, **kwargs) -> None:  # type: ignore[override]
        try:
            req = self._pop_request(kwargs.get("run_id"))
            model, p_tokens, c_tokens, cached_tokens = _extract_token_usage(response)
            model_src = ""
            if model == UNRECORDED_MODEL and req:
                # 응답이 모델을 안 실었다 — 요청한 이름을 쓰되 **그렇다고
                # 밝힌다**(#43): 응답 모델과 요청 모델은 다른 사실이다.
                model, model_src = req, "request"
            cost = estimate_cost_usd(model, p_tokens, c_tokens, cached_tokens)
            record = {
                "ts": time.time(),
                "type": "llm_call",
                "model": model,
                "prompt_tokens": p_tokens,
                "completion_tokens": c_tokens,
                "cost_usd": cost,
            }
            if model_src:
                record["model_src"] = model_src
            if not is_priced(model):
                # ₩0 을 사실인 척 남기지 않는다 — 원장이 스스로 밝힌다(#43).
                record["unpriced"] = True
            # Only emit cached_tokens when non-zero — keeps legacy log lines
            # unchanged + makes cache hits greppable for effectiveness checks.
            if cached_tokens:
                record["cached_tokens"] = cached_tokens
            _append(record)
        except Exception as exc:
            log.warning("usage_tracker: on_llm_end failed: %s", exc)

    # `on_chat_model_end` exists separately in newer LangChain; route
    # both through the same recording logic.
    on_chat_model_end = on_llm_end  # type: ignore[assignment]


def log_analysis(ticker: str, elapsed_sec: float, cache_hit: bool) -> None:
    """Record a single completed analysis (cache hit or fresh run)."""
    _append({
        "ts": time.time(),
        "type": "analysis",
        "ticker": ticker,
        "elapsed_sec": round(elapsed_sec, 2),
        "cache_hit": cache_hit,
    })


# Subsystems whose cost belongs to a single /TICKER analysis run: the
# analysis's own Gemini calls land with NO subsystem tag (UsageCallback
# above omits the field), and chart_translate writes its own llm_call with
# subsystem='chart_translate' for THIS run's chart disclosure-title
# translation. Everything else (screener / daily_byte / realestate /
# cheongyak / blog) is an independent surface that may run concurrently in
# a separate timer process and must NOT be attributed to the ticker.
_ANALYSIS_COST_SUBSYSTEMS = (None, "", "chart_translate")

# 종목분석 밖의 보조 AI 호출 — 종목조회 화면의 지배구조·기술지표·화면 번역과 자산 종목 매칭.
# 옛 판의 비용 카드·/usage 는 모르는 subsystem 을 전부 '분석' 에 접어, 이 몫이 종목분석
# 비용처럼 보였다(#45 한 칸이 두 모집단을 센다). 두 화면이 이 한 목록을 쓴다(#38).
AUX_COST_SUBSYSTEMS = ("gov", "technical", "dashboard_translate", "portfolio", "chain_scan", "data_qa", "calls")     # chain_scan = 휴머노이드·AI 5단 조사를 Gemini 가 대신했을 때
AUX_COST_LABEL = "보조(지배구조·기술지표·번역·자산매칭·AI 5단·자료 질문 백업)"


def sum_analysis_cost_krw(since_ts: float, until_ts: float | None = None) -> int:
    """KRW cost of one analysis run, summed from the usage log over
    ``[since_ts, until_ts]``.

    Reads ``usage.jsonl`` directly (not the in-process UsageCallback)
    because that file is the single sink BOTH the analysis Gemini calls and
    chart_translate land in — an in-memory accumulator would miss the
    translation cost the user wants counted. Restricts to the analysis's own
    subsystems so a concurrent Daily Byte / screener run can't leak in. The
    bot serialises /TICKER runs behind the .busy marker, so the previous
    run's calls (ts < since_ts) never overlap this window. Best-effort —
    returns 0 on any read error so a cost-stamp failure can't break the
    archive write."""
    return sum_subsystem_cost_krw(_ANALYSIS_COST_SUBSYSTEMS, since_ts, until_ts)


def sum_subsystem_cost_krw(subsystems, since_ts: float,
                           until_ts: float | None = None) -> int:
    """KRW cost of one run of ``subsystems`` over ``[since_ts, until_ts]``.

    `sum_analysis_cost_krw` 의 일반화 — 종목분석 외 surface(실적분석 등)도
    "이번 실행 얼마" 를 같은 방식·같은 sink(usage.jsonl)로 보고하기 위해
    subsystem 태그만 갈아끼워 재사용한다(사용자 2026-08-16 '실적분석도
    비용 종목분석처럼 보고루트 따라서'). 전 surface 공용 — 시장/기능
    특정 로직 없음. Best-effort: 읽기 실패 시 0."""
    if isinstance(subsystems, (str, type(None))):
        subsystems = (subsystems,)
    wanted = set(subsystems)
    if until_ts is None:
        until_ts = time.time()
    if not USAGE_LOG.exists():
        return 0
    total_usd = 0.0
    try:
        with open(USAGE_LOG, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") != "llm_call":
                    continue
                ts = rec.get("ts", 0)
                if ts < since_ts or ts > until_ts:
                    continue
                if rec.get("subsystem") not in wanted:
                    continue
                total_usd += rec.get("cost_usd", 0) or 0
    except Exception as exc:
        log.warning("usage_tracker: sum_subsystem_cost_krw failed: %s", exc)
        return 0
    return int(round(total_usd * KRW_PER_USD))


COST_ALERT_RATIO = 3.0          # 오늘 비용이 최근 7일 평균의 이 배수 이상이면 알린다(사용자 2026-12-23)
COST_ALERT_MIN_KRW = 3000       # 평균이 거의 0 인 날의 소액 급증은 알리지 않는다(늘 뜨는 경보 금지, #260)
COST_ALERT_STATE = Path.home() / ".tradingagents" / "cost_alert_state.json"


def daily_cost_krw(days: int = 8, *, now: float | None = None) -> dict:
    """KST 날짜별 LLM 비용(원) — {"YYYY-MM-DD": {"total": 원, "by_sub": {subsystem: 원}}}. 읽기 전용(로테이션 안 함).

    `load_records` 는 읽으면서 원장을 다시 쓰므로(로테이션) 주기 점검이 쓰기엔 무겁다 — 한 줄씩 훑기만 한다."""
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    kst = _tz(_td(hours=9))
    now = time.time() if now is None else now
    since = now - days * 86400
    out: dict = {}
    if not USAGE_LOG.exists():
        return out
    try:
        with open(USAGE_LOG, encoding="utf-8") as f:
            for raw in f:
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(rec, dict) or rec.get("type") != "llm_call":
                    continue
                ts = _num(rec.get("ts"))
                if ts < since or ts > now:
                    continue
                d = _dt.fromtimestamp(ts, kst).date().isoformat()
                krw = _num(rec.get("cost_usd")) * KRW_PER_USD
                b = out.setdefault(d, {"total": 0.0, "by_sub": {}})
                b["total"] += krw
                sub = str(rec.get("subsystem") or "analysis")
                b["by_sub"][sub] = b["by_sub"].get(sub, 0.0) + krw
    except OSError as exc:
        log.warning("usage_tracker: daily_cost_krw read failed: %s", exc)
    return out


def cost_anomaly(*, now: float | None = None, ratio: float = COST_ALERT_RATIO,
                 min_krw: float = COST_ALERT_MIN_KRW) -> dict | None:
    """오늘(KST) 비용이 직전 7일 평균의 `ratio` 배 이상이고 `min_krw` 이상이면 근거 dict, 아니면 None. 순수에 가깝다(원장 읽기만).

    평균은 **비용이 있던 날만이 아니라 7일 전부**로 나눈다 — 안 돈 날을 빼면 평균이 부풀어 급증을 놓친다.
    직전 7일 기록이 하나도 없으면 판정하지 않는다(새 원장에서 첫날이 늘 '급증' 이 된다)."""
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    kst = _tz(_td(hours=9))
    now = time.time() if now is None else now
    days = daily_cost_krw(8, now=now)
    today = _dt.fromtimestamp(now, kst).date()
    prev = [(today - _td(days=i)).isoformat() for i in range(1, 8)]
    if not any(d in days for d in prev):
        return None
    avg = sum(days.get(d, {}).get("total", 0.0) for d in prev) / 7
    cur = days.get(today.isoformat(), {"total": 0.0, "by_sub": {}})
    if cur["total"] < min_krw or cur["total"] < ratio * max(avg, 1.0):
        return None
    top = sorted(cur["by_sub"].items(), key=lambda kv: kv[1], reverse=True)[:5]
    return {"date": today.isoformat(), "today_krw": round(cur["total"]), "avg_krw": round(avg),
            "ratio": cur["total"] / max(avg, 1.0), "top": [(k, round(v)) for k, v in top]}


def cost_anomaly_text(a: dict) -> str:
    """텔레그램 본문(HTML) — 무엇이 얼마나 늘었는지 구성요소까지(#356 이 줄만 보고 다음 수가 정해지게)."""
    import html as _h
    lines = [f"💸 <b>AI 비용 급증</b> — 오늘({a['date']}) ₩{a['today_krw']:,} · 최근 7일 평균 ₩{a['avg_krw']:,}"
             f"의 {a['ratio']:.1f}배",
             "오늘 비용 상위: " + " · ".join(f"{_h.escape(k)} ₩{v:,}" for k, v in a["top"]),
             f"NOAH 원장(usage.jsonl) 기준 · 환산 ₩{KRW_PER_USD}/$ · 하루 한 번만 알립니다. /usage 로 자세히."]
    return "\n".join(lines)


def log_failure(ticker: str, reason: str) -> None:
    """Record an analysis that didn't complete — timeout, exception, etc."""
    _append({
        "ts": time.time(),
        "type": "failure",
        "ticker": ticker,
        "reason": reason[:200],
    })


def log_tool_failure(tool: str, reason: str) -> None:
    """Record a single tool-level failure (yfinance fetch dead, alpha
    vantage rate-limited, etc). Aggregated by the dashboard so persistent
    upstream issues become visible before they cause a wave of analyst
    failures. Cheap append-only — call freely from inside tool wrappers."""
    _append({
        "ts": time.time(),
        "type": "tool_failure",
        "tool": tool,
        "reason": reason[:200],
    })


def load_records(window_days: int = ROTATION_DAYS) -> list[dict]:
    """Read all records within the window. Auto-rotates older records out
    of the file on each read so the JSONL never grows unbounded."""
    if not USAGE_LOG.exists():
        return []

    cutoff = time.time() - ROTATION_DAYS * 86400
    window_cutoff = time.time() - window_days * 86400

    keep_in_file: list[str] = []
    in_window: list[dict] = []
    rotated = 0
    rotated_cost_usd = 0.0
    rotated_by_sub: dict[str, float] = {}
    try:
        with open(USAGE_LOG, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ts = rec.get("ts", 0)
                if ts >= cutoff:
                    keep_in_file.append(line)
                    if ts >= window_cutoff:
                        in_window.append(rec)
                else:
                    rotated += 1
                    if rec.get("type") == "llm_call":
                        c = rec.get("cost_usd", 0) or 0
                        rotated_cost_usd += c
                        if rec.get("subsystem") and c:
                            k = str(rec["subsystem"])
                            rotated_by_sub[k] = rotated_by_sub.get(k, 0.0) + c
    except Exception as exc:
        log.warning("usage_tracker: read failed: %s", exc)
        return []

    if rotated > 0:
        # Rewrite atomically. Any concurrent appends after the read are
        # lost from the rotation pass but still present in any future read
        # because the file we're replacing is the snapshot we just read.
        tmp = USAGE_LOG.with_suffix(".jsonl.tmp")
        try:
            with _write_lock:
                with open(tmp, "w", encoding="utf-8") as f:
                    for line in keep_in_file:
                        f.write(line + "\n")
                os.replace(tmp, USAGE_LOG)
                # 롤업 적산은 replace 성공 후 같은 lock 안. 순서 근거:
                # replace 실패 → 레코드 잔존, 다음 로테이션 재시도(이중적산 없음).
                # 롤업쓰기 실패(희귀) → 그 회차 비용만 1회 미적산(과대계상 없음).
                if rotated_cost_usd > 0:
                    _add_rollup_cost_usd(rotated_cost_usd, rotated_by_sub)
        except Exception as exc:
            log.warning("usage_tracker: rotation failed: %s", exc)

    return in_window


def _read_rollup() -> dict:
    try:
        with open(ROLLUP_PATH, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as exc:
        log.warning("usage_tracker: rollup read failed: %s", exc)
        return {}


def rollup_cost_usd() -> float:
    """로테이션으로 usage.jsonl 에서 빠진 과거 llm_call 비용 총액(USD).
    '누적(전체)' = rollup_cost_usd() + 현재 파일 합. graceful(0.0)."""
    try:
        return float(_read_rollup().get("cost_usd", 0.0) or 0.0)
    except (TypeError, ValueError) as exc:
        log.warning("usage_tracker: rollup read failed: %s", exc)
        return 0.0


def rollup_cost_by_subsystem() -> dict:
    """로테이션으로 빠진 비용의 subsystem 별 적산(USD) — 보드 하나의 '누적' 이 30일 로테이션에도 참이
    되게(2026-10-12 보유종목 News 리뷰: 파일 합만 읽으면 '누적' 이 조용히 '최근 30일' 이 된다). ⚠️ 이 칸이
    생기기 전에 빠진 비용은 총액(`rollup_cost_usd`)에만 있다. graceful({})."""
    subs = _read_rollup().get("by_subsystem")
    out: dict[str, float] = {}
    for k, v in (subs.items() if isinstance(subs, dict) else ()):
        try:
            out[str(k)] = float(v or 0)
        except (TypeError, ValueError):
            continue
    return out


def _add_rollup_cost_usd(delta: float, by_sub: dict | None = None) -> None:
    """롤업 파일에 delta 적산(원자적 replace) — subsystem 별 몫도 같이. 호출부가 _write_lock 보유."""
    total = rollup_cost_usd() + delta
    subs = rollup_cost_by_subsystem()
    for k, v in (by_sub or {}).items():
        subs[k] = round(subs.get(k, 0.0) + v, 6)
    tmp = ROLLUP_PATH.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"cost_usd": round(total, 6), "by_subsystem": subs,
                   "note": "usage.jsonl 30일 로테이션으로 빠진 비용 적산분"}, f, ensure_ascii=False)
    os.replace(tmp, ROLLUP_PATH)


# ── 진단 CLI ──────────────────────────────────────────────────────────────
# `cd ~/stock && .venv/bin/python -m bot.usage_tracker --check`
_CHECK_VER = 4

# ④ 자기검증 표본. ⚠️ **실제 모델 id 를 쓰면 안 된다** — ⑥ 이 시키는 대로
# 그 모델을 `_PRICING` 에 넣는 순간 이 검증이 빨간불이 되어 §Pre-commit 6 이
# 무관한 커밋까지 전부 막는다(독립 리뷰 2026-09-09 실측 · #294 성공 조건이
# 뇌관인 시한폭탄 · #67 리터럴을 박으면 bump 마다 무관한 빨간불).
_UNPRICED_SAMPLE = "__단가미등재_표본__"

# 공표 요율을 그대로 못박아 둔 회귀. 단가표를 고치면 여기도 같이 고쳐야
# 한다 — 요율 변경을 **의도적으로** 만들려고 둔 마찰이다(#317).
_RATE_PIN = ("tests/test_regression.py::TestPricingSingleSource"
             "::test_canonical_rates_are_the_published_ones")

# 분석(종목분석)의 Gemini 호출은 subsystem 태그 **없이** 적힌다 — 대시보드가
# 무태그를 '분석' 으로 집계하는 것도 그래서다. 진단은 우리가 **잰 것**(태그가
# 없다)을 말하고, 그 뒤에 우리 코드가 그걸 어떻게 읽는지 덧붙인다(#165).
_NO_SUBSYSTEM = "태그 없음"

# 이웃 호출을 볼 창 = 미기록 **묶음마다** [첫 호출, 마지막] ±이만큼. 한 번의
# 실행은 몇 분이 걸리므로 구간을 조금 넓혀야 앞뒤 호출이 잡힌다. **넓힌 사실을
# 화면이 말한다** — 안 밝히면 창이 거짓말한다(#34).
# ⚠️ v3 은 창을 [전체 첫 미기록, 전체 마지막] 한 덩어리로 잡아, 6월과 11월에
#    미기록이 있으면 그 사이 150일 전 호출(10,123건)을 '이웃' 으로 셌다 —
#    어느 파이프라인인지 아무것도 가르지 못했다(VM 2026-11-08 실측, #91b).
_NEIGHBOR_PAD_SEC = 600
# 미기록 호출 사이가 이보다 벌어지면 다른 실행(묶음)으로 본다 — 창(±pad)이
# 서로 겹치지 않는 간격이라 한 이웃이 두 묶음에 이중으로 세어지지 않는다.
_CLUSTER_GAP_SEC = 2 * _NEIGHBOR_PAD_SEC
# 묶음을 몇 개까지 적나 — 넘으면 자른 사실을 말한다(#45).
_CLUSTER_SHOW = 5
# 마지막 미기록이 이 안이면 '과거분' 이 아니라 **지금도 나는** 결함이다.
# v3 은 마지막 시각을 찍어 놓고 판정에 안 썼다 — 그날 아침 06:43 건을
# '과거분' 이라 불렀다(#123 계산해 둔 사실을 판정에 안 씀 · #165).
_RECENT_DAYS = 7


def _num(v) -> float:
    """숫자로 못 읽으면 0 — 레코드 하나가 스캔 전체를 죽이면 안 된다(#315)."""
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _scan_ledger_readonly() -> dict:
    """원장의 llm_call 을 **읽기만** 해서 갈래별로 센다.

    ⚠️ `load_records()` 를 부르면 안 된다 — 그 함수는 읽으면서 파일을 다시
    쓰고 로테이션분을 롤업에 적산한다. 진단이 자기가 읽을 신호를 오염시키면
    안 된다(#264·#283 — dry-run 이 `generate()` 로 실제 과금·기록을 남긴 그것).

    ⚠️ 판정은 **화면이 쓰는 그 술어**(`is_unpriced_record`)로 한다 — `not
    is_priced(m)` 로 재면 저장된 표식이 붙은 레코드를 통째로 놓쳐, 대시보드
    비용카드가 과소집계 중인데 CLI 가 초록불을 준다(#35, 리뷰 실측).
    """
    out = {"exists": USAGE_LOG.exists(), "total": 0, "missing": {},
           "flagged": {}, "unknown": 0, "unrecorded": 0,
           "no_model_tokens": 0, "no_model_first": 0.0, "no_model_last": 0.0,
           "no_model_subs": {}, "first_ts": 0.0, "last_ts": 0.0,
           # 미기록 호출 (ts, 토큰) — 묶음·최근성 판정의 재료. ts 없는 것은
           # 묶을 수 없으므로 따로 센다(#54).
           "no_model_events": [], "no_model_untimed": 0,
           "err": ""}
    if not out["exists"]:
        return out
    try:
        with open(USAGE_LOG, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") != "llm_call":
                    continue
                out["total"] += 1
                ts = _num(rec.get("ts"))
                if ts:
                    # 원장 자체의 구간 — '현재 원장' 이 며칠치인지 재지 않으면
                    # 그 라벨이 공허하다(로테이션은 `/usage` 를 칠 때만 도는
                    # 유일한 경로라 파일은 30일보다 길 수 있다, #165).
                    out["first_ts"] = min(out["first_ts"] or ts, ts)
                    out["last_ts"] = max(out["last_ts"], ts)
                m = rec.get("model")
                if not m or m == UNRECORDED_MODEL:
                    out["unrecorded" if not m else "unknown"] += 1
                    out["no_model_tokens"] += int(
                        _num(rec.get("prompt_tokens"))
                        + _num(rec.get("completion_tokens")))
                    # 언제 그랬는지를 알아야 어느 배포·어느 경로인지 좁힌다 —
                    # 안 실으면 다음 라운드에 또 손으로 명령을 조립하게 된다
                    # (#319 가 바로 그 사고다).
                    _tok = int(_num(rec.get("prompt_tokens"))
                               + _num(rec.get("completion_tokens")))
                    if ts:
                        out["no_model_first"] = min(
                            out["no_model_first"] or ts, ts)
                        out["no_model_last"] = max(out["no_model_last"], ts)
                        out["no_model_events"].append((ts, _tok))
                    else:
                        out["no_model_untimed"] += 1
                    # '왜 그랬나' 는 재서 답한다(#12) — 레코드가 이미 태그를
                    # 들고 있다. 분석 경로는 **무태그**로 적히므로(UsageCallback)
                    # 그것도 사실대로 부른다(#82·#165).
                    sub = rec.get("subsystem") or _NO_SUBSYSTEM
                    out["no_model_subs"][sub] = out["no_model_subs"].get(sub, 0) + 1
                elif is_unpriced_record(rec):
                    # 단가표에 없어서 0 인가(고칠 수 있다), 아니면 옛 표식인가
                    # (그때 0 으로 적혔다 — 이제 와서 고칠 수 없다, #260).
                    key = "flagged" if is_priced(m) else "missing"
                    out[key][m] = out[key].get(m, 0) + 1
    except Exception as exc:
        # ⚠️ 읽다 끊긴 통계를 완결인 척 판정하면 안 된다(#41·#54) — 사유를
        # 싣고 호출부가 ❓ 로 찍는다.
        out["err"] = f"{type(exc).__name__}: {exc}"
        log.warning("usage_tracker --check: 원장 읽기 실패(%s)", out["err"])
    return out


def _clusters(events: list) -> list[dict]:
    """미기록 (ts, 토큰) 을 실행 단위 묶음으로 — 간격이 `_CLUSTER_GAP_SEC`
    를 넘으면 다른 묶음이다. 시간순."""
    out: list[dict] = []
    for ts, tok in sorted(events):
        if out and ts - out[-1]["last"] <= _CLUSTER_GAP_SEC:
            c = out[-1]
            c["last"] = ts
            c["n"] += 1
            c["tokens"] += tok
        else:
            out.append({"first": ts, "last": ts, "n": 1, "tokens": tok})
    return out


def _scan_neighbors(windows: list) -> tuple[list, int, str]:
    """미기록 묶음마다 **그 창 안의 이웃 호출**을 모델별로 센다 — 읽기 전용
    2회차. `windows` = [(lo, hi), …] 시간순·서로 겹치지 않음. 돌려주는 것은
    창마다 ({모델: 콜}, 합) 목록 · 전체 합 · 실패 사유.

    "12콜/3분/182,714토큰이면 종목분석 한 번처럼 보인다" 는 **추론**이지
    측정이 아니다(#12). 같은 구간에 어떤 모델이 돌았는지는 원장이 이미
    알고 있으므로 짐작하지 말고 물어본다(#86).

    ⚠️ 미기록 레코드 자신은 이웃이 아니다 — 세면 자기를 근거로 삼는다.
    ⚠️ 실패를 0건으로 돌려주면 호출부가 '이웃이 없다'는 **거짓**을 찍는다 —
    갈래를 같이 돌려준다(#54 대조 0건은 통과가 아니다 · #82).
    """
    import bisect
    per = [({}, 0) for _ in windows]
    los = [w[0] for w in windows]
    total = 0
    err = ""
    if not windows:
        return per, 0, ""
    try:
        with open(USAGE_LOG, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("type") != "llm_call":
                    continue
                m = rec.get("model")
                if not m or m == UNRECORDED_MODEL:
                    continue
                ts = _num(rec.get("ts"))
                if not ts:
                    continue
                i = bisect.bisect_right(los, ts) - 1
                if i < 0 or ts > windows[i][1]:
                    continue
                got, n = per[i]
                got[m] = got.get(m, 0) + 1
                per[i] = (got, n + 1)
                total += 1
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        log.warning("usage_tracker --check: 이웃 스캔 실패(%s)", err)
    return per, total, err


def _check(now: float | None = None) -> int:
    """단가표·환율·미등재 판정을 사실대로 찍는다. 읽기 전용·무과금.

    ⚠️ **이상이 없을 때도 말한다** — 빈 출력이 정답인 진단은 없다(#274).
    그리고 대조할 게 없으면 ✅ 가 아니라 ❓ 다(#54).
    """
    print(f"usage_tracker --check v{_CHECK_VER}")
    # ① 인터프리터 — venv 밖에서 돌면 결과가 통째로 거짓일 수 있다(#132).
    print(f"① 인터프리터: {sys.executable}")

    print("② 단가표(USD / 1M tokens) — 이게 원천이다:")
    for m in sorted(_PRICING):
        r = _PRICING[m]
        print(f"   {m:24} in {r['in']:>6}  out {r['out']:>6}")

    # ③ 두 환율은 **다른 일**을 한다. 숫자만 나란히 두면 또 '중복'이라고
    #    통일된다 — 실제로 그렇게 통일했다가 과거 합계가 3.6% 틀어질 뻔했다
    #    (#317 리뷰 오수용). 그래서 이름을 갈라 적는다.
    print("③ 환율 — 두 상수는 서로 다른 일을 한다:")
    print(f"   표시 환산            KRW_PER_USD = {KRW_PER_USD}")
    try:
        from bot.dashboard import _LEGACY_KRW_WRITE_FX as _legacy
        print(f"   레거시 cost_krw 기록  = {_legacy}"
              "  (그때 기록에 쓰인 환율 — 되읽을 땐 이걸로 나눠야 왕복이 맞다)")
    except Exception as exc:
        print(f"   레거시 기록 환율     ❓ 판정 불가({type(exc).__name__}: {exc})")

    # ④ 판정을 **표본으로 태워** 보인다 — 손으로 따옴표를 조립하다 키가
    #    `"model"` 이 되어 멀쩡한 가드가 False 를 낸 그 사고(#319·#252).
    print("④ 미등재 판정 자체 검증:")
    for m in (sorted(_PRICING)[0], _UNPRICED_SAMPLE):
        tag = "등재" if is_priced(m) else "미등재"
        print(f"   {m:24} {tag} · is_unpriced_record 판정="
              f"{is_unpriced_record({'model': m})}")
    print("   표식 {'unpriced': True} 인 옛 레코드 → "
          f"{is_unpriced_record({'model': sorted(_PRICING)[0], 'unpriced': True})}"
          "  (그때 저장된 cost_usd 는 여전히 0 이라 계속 미등재로 센다)")

    # ⑤ 원장 대조 — 읽기 전용(로테이션 안 함).
    sc = _scan_ledger_readonly()
    print(f"⑤ 원장 대조(읽기 전용): {USAGE_LOG}")
    if not sc["exists"]:
        # '없음'과 '비어 있음'은 처방이 다르다(#82) — 같은 문구로 적으면
        # 잘못된 사용자·인터프리터로 돈 것을 '원장이 비었다'로 읽는다.
        print("   ❓ 원장 파일이 없다 — 경로·실행 사용자를 확인할 것"
              "(판정 불가, #54)")
        print("⑥ 판정: ❓ 단가표·판정은 정상이나 원장 대조는 못 했다")
        return 0
    if sc["err"]:
        print(f"   ❓ 원장을 끝까지 못 읽었다({sc['err']}) — "
              f"{sc['total']:,}건까지만 봤다(부분 통계, 판정 불가)")
        print("⑥ 판정: ❓ 원장 대조 실패 — 위 사유를 먼저 볼 것")
        return 1
    if sc["total"] == 0:
        print("   ❓ llm_call 0건 — 대조할 게 없다(판정 불가, #54)")
        print("⑥ 판정: ❓ 단가표·판정은 정상이나 원장 대조는 못 했다")
        return 0

    # '현재 원장' 이 며칠치인지 **재서** 적는다 — 로테이션은 `/usage` 를 칠
    # 때만 도는 유일한 경로라 파일은 30일보다 길 수 있다(#165 재지 않은 창을
    # 주장하지 말 것). 못 재면 그렇게 말한다(#43).
    _days = ""
    if sc["first_ts"] and sc["last_ts"]:
        _days = f" ({int((sc['last_ts'] - sc['first_ts']) // 86400)}일치)"
    print(f"   llm_call {sc['total']:,}건 · "
          f"{kst_span(sc['first_ts'], sc['last_ts'])}{_days}")
    for m, n in sorted(sc["flagged"].items(), key=lambda kv: -kv[1]):
        # 고칠 수 없는 과거분이므로 ❌ 로 찍지 않는다 — 매일 오는 ❌ 는
        # 진짜 ❌ 를 가린다(#260).
        print(f"   ⓘ 표식 {m} — {n:,}콜이 단가 미등재로 기록됐다"
              "(그때 0 으로 적힘 · 지금은 단가표에 있다 · 과거분이라 고칠 수 없음)")
    if sc["unknown"] or sc["unrecorded"]:
        # 규모를 모르면 고칠지 말지 못 정한다 — 토큰 합을 같이 적는다(#202).
        print(f"   ⚠️ 모델 미기록('{UNRECORDED_MODEL}') "
              f"{sc['unknown'] + sc['unrecorded']:,}콜 · "
              f"토큰 {sc['no_model_tokens']:,} · "
              f"{kst_span(sc['no_model_first'], sc['no_model_last'])} — "
              "단가표가 아니라 **기록 경로**(_extract_token_usage) 문제다. "
              "이 이름은 _PRICING 에 넣을 수 없다")
        # 어느 경로였나 — 짐작 대신 레코드가 든 태그를 그대로 센다(#12).
        _subs = ", ".join(
            f"{k} {v:,}콜" for k, v in
            sorted(sc["no_model_subs"].items(), key=lambda kv: -kv[1]))
        # ⚠️ 폴백을 두지 않는다 — 이 블록은 미기록 레코드가 있을 때만 도는데
        #    그 레코드는 전부 `no_model_subs` 에 들어가므로 빈 경우가 없다.
        #    도달 불가한 가드는 지키는 척만 한다(#291).
        print(f"      · subsystem: {_subs}"
              + (f"  ('{_NO_SUBSYSTEM}' = 대시보드가 '분석' 으로 집계하는 그것)"
                 if _NO_SUBSYSTEM in sc["no_model_subs"] else ""))
        # 그리고 같은 구간의 이웃 — 어느 파이프라인이었는지는 옆에서 같이
        # 돈 모델이 말해 준다. 창은 **미기록 묶음마다** 따로 잡고, 넓혔으면
        # **넓혔다고 밝힌다**(#34).
        _pad_min = _NEIGHBOR_PAD_SEC // 60
        cl = _clusters(sc["no_model_events"])
        if cl:
            shown = cl[-_CLUSTER_SHOW:]
            per, _nb_total, nb_err = _scan_neighbors(
                [(c["first"] - _NEIGHBOR_PAD_SEC, c["last"] + _NEIGHBOR_PAD_SEC)
                 for c in shown])
            _skip = (f" — 오래된 {len(cl) - len(shown)}묶음은 생략"
                     if len(cl) > len(shown) else "")
            print(f"      · 실행 묶음 {len(cl)}개(호출 간격 "
                  f"{_CLUSTER_GAP_SEC // 60}분 초과면 다른 묶음){_skip}, 최근순:")
            for c, (nb, nb_n) in reversed(list(zip(shown, per))):
                head = (f"        - {kst_span(c['first'], c['last'])} · "
                        f"{c['n']:,}콜 · 토큰 {c['tokens']:,}")
                if nb_err:
                    # 못 읽은 것을 '없다' 로 적으면 거짓이다(#54·#82).
                    print(f"{head} · 같은 구간(±{_pad_min}분) 이웃 판정 불가"
                          f"({nb_err})")
                elif nb_n:
                    _rank = sorted(nb.items(), key=lambda kv: -kv[1])
                    _top = ", ".join(f"{k} {v:,}콜" for k, v in _rank[:5])
                    # 잘랐으면 말한다 — 안 그러면 나열된 콜 수 합이 총계와 안
                    # 맞아 사용자가 그 차이를 결함으로 읽는다(#45).
                    _more = f" 외 {len(_rank) - 5}종" if len(_rank) > 5 else ""
                    print(f"{head} · 같은 구간(±{_pad_min}분) 이웃 호출 "
                          f"{nb_n:,}건: {_top}{_more}")
                else:
                    # 대조 0건은 침묵이 아니다 — '없다' 도 사실이다(#54·#274).
                    # ⚠️ 다만 잰 것은 **이 창 안**뿐이다(#165).
                    print(f"{head} · 같은 구간(±{_pad_min}분) 안에는 다른 "
                          "llm_call 이 없다(창 밖은 안 봤다)")
        if sc["no_model_untimed"]:
            print(f"      · 시각 없는 미기록 {sc['no_model_untimed']:,}콜 — "
                  "묶음·이웃을 못 본다(판정 불가, #54)")
    if sc["missing"]:
        for m, n in sorted(sc["missing"].items(), key=lambda kv: -kv[1]):
            print(f"   ❌ 단가 미등재 {m} — {n:,}콜의 비용이 0 으로 집계된다")
        # ⚠️ 처방은 **끝까지** 적는다 — 1단계만 하면 공표 요율 핀 회귀가
        #    빨간불이 되어 §Pre-commit 6 으로 커밋이 막히고, 운영자는 이유를
        #    모른다(#82·#274). 그 핀은 요율 변경을 의도적으로 만들려고 둔
        #    것이므로 약화시키지 않고 처방에 싣는다.
        print("⑥ 판정: ❌ ① _PRICING 에 위 모델을 공식 요율로 추가"
              f"(지어내지 말 것) ② 같은 커밋에서 {_RATE_PIN} 도 갱신")
        return 1
    if sc["unknown"] or sc["unrecorded"]:
        _now = time.time() if now is None else now
        _cut = _now - _RECENT_DAYS * 86400
        _recent = [t for t, _ in sc["no_model_events"] if t >= _cut]
        if _recent:
            # 마지막 시각을 찍어 놓고 '과거분' 이라 부르면 거짓이다(v3 의 오보).
            print(f"⑥ 판정: ⚠️ 모델 미기록이 **지금도 발생** — 최근 "
                  f"{_RECENT_DAYS}일 {len(_recent):,}콜(마지막 "
                  f"{kst_span(max(_recent), max(_recent))}). 단가표가 아니라 "
                  "기록 경로(UsageCallback·_extract_token_usage)를 볼 것")
            return 0
        if not sc["no_model_events"]:
            # 시각이 하나도 없으면 최근인지 못 잰다 — '과거분' 이라 단정하지
            # 않는다(#54·#165).
            print("⑥ 판정: ❓ 단가표엔 빠진 모델이 없다 — 모델 미기록은 시각이 "
                  "없어 지금도 나는지 판정 불가")
            return 0
        print(f"⑥ 판정: ⚠️ 단가표엔 빠진 모델이 없다 — 모델 미기록은 최근 "
              f"{_RECENT_DAYS}일 안엔 없다(과거분 · 기록 경로)")
        return 0
    if sc["flagged"]:
        print("⑥ 판정: ⚠️ 단가표엔 빠진 모델이 없다 — 위 항목은 과거분")
        return 0
    print("   ✅ 원장의 모든 모델이 단가표에 있다")
    print("⑥ 판정: ✅ 이상 없음")
    return 0


def main() -> int:
    if "--check" in sys.argv[1:]:
        return _check()
    print("사용법: cd ~/stock && .venv/bin/python -m bot.usage_tracker --check")
    return 0


if __name__ == "__main__":  # pragma: no cover - 진입점
    raise SystemExit(main())
