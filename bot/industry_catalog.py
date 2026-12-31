"""🏭 산업분석의 목록 형식과 등록부 — 산업 하나를 더하려면 `bot/industry_<이름>.py` 를 만들고 `industries()` 에 한 줄 넣는다."""
from __future__ import annotations

from typing import NamedTuple

from bot.humanoid_catalog import Topic


class Price(NamedTuple):
    key: str
    group: str
    name: str
    codes: tuple[str, ...]         # 관세청 6~10자리. 수출이고, 앞에 < 를 붙이면 수입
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
    delta: int | str | None        # 늘고 주는 양(또는 시기). 정해지지 않았으면 None
    state: str
    note: str
    u: str = ""                    # 출처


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
    plant_head: tuple[str, str, str, str] = ("설비 변화", "국내 설비 변화", "설비", "만톤/년")     # 탭·제목·이름 칸·숫자 칸
    exports: tuple[Price, ...] = ()
    export_note: str = ""
    net: bool = False              # 은행·보험·증권 — 매출에 파생·외환 거래가 섞여 순이익으로 견준다
    no_export: str = ""            # 수출 통계가 없는 산업이면 왜 없는지
    fact: str = "마진이 넓은가, 설비가 늘고 주는가, 누가 버티나"


def _prices(s: str) -> tuple[Price, ...]:
    return tuple(Price(k, g, n, tuple(c.split()), p) for k, g, n, c, p in (ln.split("|") for ln in s.strip().splitlines()))


def side(code: str) -> tuple[str, str]:
    return ("imp", code[1:]) if code.startswith("<") else ("exp", code)


def industries() -> tuple[Industry, ...]:
    from bot.ideas import industries as ideas
    from bot.industry_agri import AGRI
    from bot.industry_auto import AUTO
    from bot.industry_bio import BIO
    from bot.industry_build import BUILD
    from bot.industry_cell import CELL
    from bot.industry_chip import CHIP
    from bot.industry_cos import COSM
    from bot.industry_def import DEF
    from bot.industry_energy import ENERGY
    from bot.industry_env import ENV
    from bot.industry_fin import FIN
    from bot.industry_food import FOOD
    from bot.industry_logi import LOGI
    from bot.industry_med import MED
    from bot.industry_metal import METAL
    from bot.industry_net import NETCO
    from bot.industry_parts import PARTSCO
    from bot.industry_petro import PETRO
    from bot.industry_play import PLAY
    from bot.industry_power import POWER
    from bot.industry_semi import SEMI
    from bot.industry_ship import SHIP
    from bot.industry_shop import SHOP
    from bot.industry_wear import WEAR
    return (SEMI, CHIP, PARTSCO, NETCO, AUTO, CELL, SHIP, LOGI, DEF, POWER, ENERGY, BIO, MED, FIN, BUILD, METAL, PETRO, ENV, COSM, FOOD, AGRI, WEAR, SHOP, PLAY, *ideas())      # 뒤의 것은 화면에서 넣은 업종


# 미국에 상장했지만 다른 나라 회사 — 코드에 나라 표시가 없어 화면이 '미국' 으로 적는다
HOME = {"CPNG": "한국", "SPOT": "스웨덴", "CRH": "아일랜드", "ONON": "스위스", "SHOP": "캐나다", "AS": "핀란드", "MELI": "우루과이", "CCJ": "캐나다", "ASML": "네덜란드", "CAMT": "이스라엘", "NVMI": "이스라엘", "ZIM": "이스라엘", "FRO": "노르웨이", "FLNG": "노르웨이", "NVO": "덴마크", "AZN": "영국", "GSK": "영국", "NVS": "스위스", "SNY": "프랑스", "ONC": "스위스", "TEVA": "이스라엘", "INMD": "이스라엘", "MBLY": "이스라엘",
        "PHG": "네덜란드", "NXPI": "네덜란드", "ALC": "스위스", "UL": "영국", "STLA": "네덜란드",
        "SHEL": "영국", "BP": "영국", "TTE": "프랑스", "SQM": "칠레", "LAC": "캐나다", "ARM": "영국", "TSEM": "이스라엘", "NTR": "캐나다", "ICL": "이스라엘", "CNI": "캐나다", "CP": "캐나다", "WCN": "캐나다"}
SOON: tuple[str, ...] = ()     # 차례로 만든다(사용자 2026-12-26)


def price_codes() -> list[tuple[str, str]]:
    """받을 단가 — (수출|수입, 품목). `trade.unit_price` 가 읽는다."""
    out = []
    for y in industries():
        if y.margin:
            out += [y.margin.code, *(side(c) for p in y.margin.items for c in p.codes)]
        out += [side(c) for p in y.exports for c in p.codes]
    return list(dict.fromkeys(out))
