"""🏭 산업분석의 목록 형식과 등록부 — 산업 하나를 더하려면 `bot/industry_<이름>.py` 를 만들고 `industries()` 에 한 줄 넣는다."""
from __future__ import annotations

from typing import NamedTuple

from bot.humanoid_catalog import Topic


class Price(NamedTuple):
    key: str
    group: str
    name: str
    codes: tuple[str, ...]         # 관세청 10자리 — 수출단가
    part: str


class Margin(NamedTuple):
    base: str                      # 뺄 원료 이름
    code: tuple[str, str]          # ("imp"|"exp", 품목)
    note: str
    items: tuple[Price, ...]


class Plant(NamedTuple):
    site: str
    name: str
    tk: str
    delta: int | None              # 늘고 주는 양. 정해지지 않았으면 None
    state: str
    note: str


class Industry(NamedTuple):
    key: str
    topic: Topic
    bands: tuple[tuple[str, str], ...]
    page: str
    hint: str
    lead: str
    market: tuple[str, str]
    says: dict[str, str]           # 단계마다 인용문에 있어야 할 말(없으면 한 단계 낮춘다)
    labels: dict[str, str]
    steps: str                     # AI 에게 알려 줄 단계의 뜻
    margin: Margin | None = None
    plants: tuple[Plant, ...] = ()
    plant_note: str = ""


def _prices(s: str) -> tuple[Price, ...]:
    return tuple(Price(k, g, n, tuple(c.split()), p) for k, g, n, c, p in (ln.split("|") for ln in s.strip().splitlines()))


def industries() -> tuple[Industry, ...]:
    from bot.industry_petro import PETRO
    return (PETRO,)


SOON = ("🚗 자동차·전기차", "💊 제약·바이오", "🩺 의료기기", "💄 화장품")     # 차례로 만든다(사용자 2026-12-26)


def price_codes() -> list[tuple[str, str]]:
    """받을 단가 — (수출|수입, 품목). `trade.unit_price` 가 읽는다."""
    out = []
    for y in industries():
        if y.margin:
            out += [y.margin.code, *(("exp", c) for p in y.margin.items for c in p.codes)]
    return list(dict.fromkeys(out))
