"""관세청 '시군구명' → 화면 지역 이름. 수집·지도·공장 위치가 같은 이름을 쓰는 단일 출처.

- 특별·광역시는 구·군, 도는 시·군까지(수원시 영통구 → 수원시).
- 2026-07-01 행정 개편: 광주·전남은 '전남광주통합특별시' 로 합쳐졌고(옛 이름으로 되돌려 전년과 잇는다), 인천 중구·동구 →
  제물포구·영종구 · 서구 → 서구·검단구로 경계가 갈려 1:1 로 이을 수 없다 → 전후가 같은 큰 덩어리로 묶는다.
"""
from __future__ import annotations

import re

SIDO_FULL = {"서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "광주": "광주광역시",
             "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
             "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
             "경남": "경상남도", "제주": "제주특별자치도"}
_LONG = {v: k for k, v in SIDO_FULL.items()} | {"강원도": "강원", "전라북도": "전북", "제주도": "제주", "서울시": "서울",
                                                "부산시": "부산", "대구시": "대구", "인천시": "인천", "대전시": "대전",
                                                "울산시": "울산", "세종시": "세종"}
METRO = {"서울", "부산", "대구", "인천", "광주", "대전", "울산"}
MERGED = "전남광주통합특별시"
_GWANGJU = {"동구", "서구", "남구", "북구", "광산구"}
_INCHEON = {"중구": "중·동구", "동구": "중·동구", "제물포구": "중·동구", "영종구": "중·동구",
            "서구": "서구·검단", "서해구": "서구·검단", "검단구": "서구·검단"}


def region_id(name: str) -> str:
    """'경상남도 밀양시' → '경남 밀양시' · '전남광주통합특별시 광산구' → '광주 광산구'. 못 읽으면 원문."""
    s = re.sub(r"\s+", " ", (name or "").strip())
    head, _, rest = s.partition(" ")
    rest = rest.strip()
    if head == MERGED:
        gu = rest.split(" ")[0]
        return f"광주 {gu}" if gu in _GWANGJU else (f"전남 {gu}" if gu else s)
    sido = _LONG.get(head) or (head if head in SIDO_FULL else "")
    if not sido:
        return s
    if sido == "세종":
        return "세종"
    if not rest:
        return sido
    first = rest.split(" ")[0]
    if sido == "인천":
        first = _INCHEON.get(first, first)
    if sido not in METRO:
        m = re.match(r"^(.+?시)(?:.+구)$", first)              # '수원시영통구' 처럼 붙여 적은 것
        first = m.group(1) if m else first
    if sido == "경북" and first == "군위군":
        sido = "대구"
    return f"{sido} {first}"
