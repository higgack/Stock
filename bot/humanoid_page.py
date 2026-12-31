"""🤖 휴머노이드 공급망 화면 — `humanoid.html`(틀은 `bot.chain_page`, 자료는 `bot.humanoid`)."""
from __future__ import annotations

from bot import chain_page as cp
from bot.humanoid import MAP
from bot.humanoid_catalog import MARKET

PAGE = "humanoid.html"
JS = cp.JS


def box(d: dict, t, up: str = "") -> str:
    """이 지도 것만 담은 '넣을까요?' — 같은 제안이 🎂 AI 5단 화면에도 있고 어느 쪽에서 눌러도 셋이 함께 바뀐다."""
    from bot.ideas import panel
    return panel("ai", [{"uid": t.key, "key": p["k"], "n": f"{t.title} › {p['n']}", "w": p["w"]} for p in d["new"]], up, only=lambda r: r.get("uid") == t.key)


def render(d: dict) -> str:
    nav = cp.tabs(PAGE)
    return cp.render(d, MAP.T, sub="어느 부위를 누가 맡고, 납품이 어디까지 왔나", market=MARKET, hint="삼현, 테슬라, 2049", nav=nav, box=box(d, MAP.T))


def regenerate() -> bool:
    return cp.save(PAGE, render(MAP.payload()))
