"""브리프 한 편 받기 — Claude 구독 먼저, 못 받으면 Gemini Pro(사용자 2026-12-24 "Gemini 줄이고 클로드를 사용하고 싶어").

공급망 트래커 · 한국/미국 시황판 · 주간 시황 · 부동산(주간·월간) · 청약이 같이 쓴다. 청약(`search=False`)만 빼고 둘 다 웹 검색을 켠다. Claude 답은 `ok`(형식 판정)를 통과해야 쓴다 —
형식이 깨진 글을 그대로 보내느니 쓰던 Gemini 로 다시 받는다. Claude 로 쓴 편은 요금이 없어 토큰·비용이 0 이고 원장에도 적지 않는다.
"""
from __future__ import annotations

import fcntl
import logging
import re
import time
from contextlib import contextmanager
from pathlib import Path

log = logging.getLogger("bot.brief_ai")

CLAUDE_SEC = 420          # Claude 한 번의 상한
WAIT_SEC = 420            # 다른 브리프가 Claude 를 쓰는 중이면 기다리는 상한(일요일 22:00 한국·미국 주간이 겹친다)
PREFACE = 100             # 첫 머리 앞에 올 수 있는 글자 수 — 제목 한 줄이면 충분하다
GEMINI = "Gemini Pro"
MODELS = ("sonnet",)      # 요약·시황은 Sonnet(사용자 2026-12-24). 못 쓰면 Opus 가 아니라 바로 Gemini — 아끼려던 Pro 한도를 Opus 가 다시 쓴다
SYSTEM = ("당신은 요청받은 글만 출력하는 작성자입니다. 필요하면 WebSearch 로 확인하고, 확인하지 못한 사실·수치·주소는 쓰지 않습니다. "
          "검색 과정·인사말·설명 없이 요청이 정한 형식의 결과만 한국어로 출력합니다. 'Sources' 목록을 따로 붙이지 않습니다. "
          "받은 글이 그대로 독자에게 발송되므로 요청한 사람에게 남기는 확인 요청·주의 메모를 본문 앞뒤에 쓰지 않습니다.")


@contextmanager
def _turn(wait: float):
    """Claude 프로세스는 한 번에 하나(작은 서버의 메모리). `wait` 초 안에 차례가 안 오면 False."""
    p = Path.home() / ".tradingagents" / "brief_ai.lock"
    p.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + wait
    with p.open("a+") as fh:
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    yield False
                    return
                time.sleep(2)
        yield True                                             # 닫힐 때 풀린다


BUSY = "다른 작업이 Claude 를 쓰는 중"
ASK_WAIT = 60             # 사람이 화면에서 기다리는 질문 — 이만큼 기다려도 차례가 안 오면 Gemini 가 답한다


def ask_in_turn(prompt: str, *, wait: float | None = None, **kw) -> tuple[str, str, str]:
    """차례를 기다려 `claude_sub.ask` 한 번 → (글, 실패 사유, 모델). 대시보드·타이머가 서로 다른 프로세스라 파일 잠금으로만 한 줄이 된다."""
    from bot import claude_sub
    try:
        with _turn(WAIT_SEC if wait is None else wait) as mine:
            return claude_sub.ask(prompt, **kw) if mine else ("", BUSY, "")
    except Exception as exc:                                    # noqa: BLE001 — Claude 쪽 문제로 백업까지 막히면 안 된다
        return "", f"{type(exc).__name__}: {str(exc)[:100]}", ""


def trim(raw: str) -> str:
    """검색 도구가 붙이라고 시키는 'Sources:' 꼬리를 뗀다 — 브리프 형식에 없는 칸이다."""
    return re.split(r"\n+\s*(?:#+\s*|\*\*)?(?:Sources|출처 목록)\s*:?\s*(?:\*\*)?\s*:?\s*\n\s*[-*•\[]", raw or "", maxsplit=1)[0].strip()


def has_heads(*heads: str, least: int = 400):
    """글 형식 판정 — 정해진 머리 이모지가 다 있고 너무 짧지 않다. 첫 머리 앞에는 제목 한 줄까지만(발송 전 메모가 붙은 글은 안 쓴다)."""
    return lambda t: len(t) >= least and all(h in t for h in heads) and t.find(heads[0]) <= PREFACE


def write(prompt: str, *, api_key: str, ok, label: str, thinking_budget: int | None = None, search: bool = True) -> tuple[str, int, int, str]:
    """(글, 입력 토큰, 출력 토큰, 쓴 AI). 토큰은 **요금이 나간 것만** — Claude 면 0 이다. Gemini 의 예외는 그대로 올린다."""
    from bot import claude_sub
    miss = ""
    if claude_sub.ready():
        try:
            with _turn(WAIT_SEC) as mine:
                if mine:
                    txt, miss, model = claude_sub.ask(prompt, system=SYSTEM, timeout=CLAUDE_SEC, search=search, models=MODELS, label=label)
                else:
                    txt, miss, model = "", "다른 브리프가 Claude 를 쓰는 중", ""
            if txt:
                txt = trim(txt)
                if ok(txt):
                    log.info("%s: Claude %s 로 작성(구독 — 요금 없음)", label, model)
                    return txt, 0, 0, f"Claude {model.capitalize()}"
                miss = f"{model}: 답이 정해진 형식이 아님({len(txt)}자, 머리: {txt[:80]!r})"
        except Exception as exc:                                # noqa: BLE001 — Claude 쪽 문제로 브리프가 빠지면 안 된다
            miss = f"{type(exc).__name__}: {exc}"
        log.warning("%s: Claude 대신 Gemini 로 씁니다: %s", label, miss)
    from bot.screener import _call_pro
    kw = {} if thinking_budget is None else {"thinking_budget": thinking_budget}
    raw, pt, ot = _call_pro(api_key, prompt, enable_grounding=search, **kw)
    return raw, pt, ot, GEMINI
