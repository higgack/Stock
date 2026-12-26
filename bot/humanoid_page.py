"""🤖 휴머노이드 공급망 화면 — `humanoid.html`(틀은 `bot.chain_page`, 자료는 `bot.humanoid`)."""
from __future__ import annotations

from bot import chain_page as cp
from bot.humanoid import MAP
from bot.humanoid_catalog import MARKET

PAGE = "humanoid.html"
JS = cp.JS


def render(d: dict) -> str:
    nav = cp.tabs(PAGE)
    return cp.render(d, MAP.T, sub="어느 부위를 누가 맡고, 납품이 어디까지 왔나", market=MARKET, hint="삼현, 테슬라, 2049", nav=nav)


def regenerate() -> bool:
    return cp.save(PAGE, render(MAP.payload()))
