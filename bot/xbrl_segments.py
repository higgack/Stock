"""공시 XBRL 원본에서 부문·제품·지역별 매출을 읽는다 — 미국 SEC(10-Q·10-K)와 한국 DART(정기보고서) 공용.

요약 API(companyfacts · 단일회사 주요계정)는 회사 전체 숫자만 준다. 부문별 숫자는 원본의 context 에 붙은 차원(axis=member)에만 있다.
매출 한 축으로만 쪼갠 숫자만 받는다 — 두 축이 겹친 칸(부문 × 제품)은 다른 표의 조각이라 섞으면 합계가 겹친다.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from typing import NamedTuple

# 축 — 우리 이름: 두 나라 표준 축의 이름
AXES = {"StatementBusinessSegmentsAxis": "seg", "SegmentsAxis": "seg", "ProductOrServiceAxis": "prod", "ProductsAndServicesAxis": "prod",
        "StatementGeographicalAxis": "geo", "GeographicalAreasAxis": "geo"}
# 있어도 뜻이 안 바뀌는 차원(연결 기준 · 영업부문 합계 전 단계). 값이 이 목록 밖이면 별도·조정·내부거래라 버린다.
NEUTRAL = {"ConsolidationItemsAxis": {"OperatingSegmentsMember"}, "SegmentConsolidationItemsAxis": {"OperatingSegmentsMember", "ReportableSegmentsMember"},
           "ConsolidatedAndSeparateFinancialStatementsAxis": {"ConsolidatedMember"}, "LegalEntityAxis": set()}
# 매출 계정 — 앞이 먼저. 한 보고서 안에서도 축마다 쓰는 계정이 다를 수 있어 축별로 고른다.
REVENUE = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
           "Revenue", "RevenueFromContractsWithCustomers", "RevenueFromExternalCustomers")
QUARTER, YEAR = (75, 125), (345, 385)          # 12·13·14·16·17주 분기를 쓰는 회사가 있다


class Fact(NamedTuple):
    axis: str           # seg · prod · geo · all(회사 전체)
    member: str
    start: date
    end: date
    v: float


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def _d(s: str | None) -> date | None:
    try:
        return date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None


def facts(xml: bytes) -> list[Fact]:
    """원본 한 건의 매출 — 축별로 계정 하나를 골라 (축, 항목, 기간, 값)."""
    ctx: dict[str, tuple] = {}
    raw: list[tuple[str, str, float]] = []
    for _ev, el in ET.iterparse(io.BytesIO(xml)):
        name = _local(el.tag)
        if name == "context":
            s = next((_d(x.text) for x in el.iter() if _local(x.tag) == "startDate"), None)
            e = next((_d(x.text) for x in el.iter() if _local(x.tag) == "endDate"), None)
            dims = {_local(x.get("dimension") or ""): _local((x.text or "").strip()) for x in el.iter() if _local(x.tag) == "explicitMember"}
            typed = any(_local(x.tag) == "typedMember" for x in el.iter())
            if s and e and not typed:
                ctx[el.get("id") or ""] = (s, e, dims)
            el.clear()
        elif name in REVENUE and el.get("contextRef"):
            t = (el.text or "").strip()
            if re.fullmatch(r"-?\d+(?:\.\d+)?", t):
                raw.append((name, el.get("contextRef") or "", float(t)))
            el.clear()
    got: dict[str, dict[str, dict[tuple, float]]] = {}
    for con, ref, v in raw:
        if ref not in ctx:
            continue
        s, e, dims = ctx[ref]
        rest = {k: m for k, m in dims.items() if m not in NEUTRAL.get(k, ())}
        if not rest:
            axis, member = "all", ""
        elif len(rest) == 1 and next(iter(rest)) in AXES:
            k, member = next(iter(rest.items()))
            axis = AXES[k]
        else:
            continue
        got.setdefault(axis, {}).setdefault(con, {})[(member, s, e)] = v
    out: list[Fact] = []
    for axis, by in got.items():
        best = max(by, key=lambda c: (len({k[0] for k in by[c]}), len(by[c]), -REVENUE.index(c)))
        out += [Fact(axis, m, s, e, v) for (m, s, e), v in by[best].items()]
    return out


def _span(f: Fact) -> int:
    return (f.end - f.start).days + 1


def ym(end: date) -> str:
    """분기의 끝 달 — 52·53주 회사는 끝나는 날이 해마다 며칠 밀려(10/31 · 11/1) 보름 앞 날짜의 달로 센다."""
    return (end - timedelta(days=15)).strftime("%Y-%m")


def pairs(fs: list[Fact], span: tuple[int, int]) -> list[tuple[Fact, float | None]]:
    """(최근 기간, 같은 보고서가 적은 1년 전 값). 같은 보고서끼리 견줘야 부문 개편으로 바뀐 기준이 섞이지 않는다."""
    xs = [f for f in fs if span[0] <= _span(f) <= span[1]]
    out = []
    for f in xs:
        old = [p for p in xs if (p.axis, p.member) == (f.axis, f.member) and 350 <= (f.end - p.end).days <= 378 and abs(_span(p) - _span(f)) <= 10]
        out.append((f, min(old, key=lambda p: abs((f.end - p.end).days - 364)).v if old else None))
    return out


# ── 이름 ─────────────────────────────────────────────────────────────
WORDS = {"NorthAmerica": "북미", "UnitedStates": "미국", "US": "미국", "UNITEDSTATES": "미국", "NonUs": "미국 외", "International": "해외", "GreaterChina": "중화권", "ChinaMainland": "중국 본토",
         "CN": "중국", "KR": "한국", "JP": "일본", "CA": "캐나다", "GB": "영국", "MX": "멕시코", "AU": "호주", "DE": "독일", "FR": "프랑스", "IN": "인도", "HK": "홍콩", "TW": "대만",
         "Europe": "유럽", "EMEA": "유럽·중동·아프리카", "EuropeMiddleEastAndAfrica": "유럽·중동·아프리카", "AsiaPacific": "아시아·태평양", "LatinAmerica": "중남미",
         "Americas": "미주", "RestOfWorld": "기타 지역", "RestofWorld": "기타 지역", "OtherInternational": "기타 해외", "Footwear": "신발", "Apparel": "의류", "Accessories": "액세서리", "Equipment": "장비",
         "DirectToConsumer": "직접 판매", "Wholesale": "도매", "Retail": "소매", "Leisure": "레저용품", "FashionAndHome": "패션·홈", "SnackAndSeasonal": "간식·시즌", "SkinCare": "스킨케어",
         "Makeup": "메이크업", "Fragrance": "향수", "HairCare": "헤어케어", "Beauty": "뷰티", "Grocery": "식료품", "Beverages": "음료", "Food": "식품", "Snacks": "간식", "Beer": "맥주", "Wine": "와인",
         "Womens": "여성", "Mens": "남성", "Home": "홈", "Electronics": "전자제품", "Other": "기타", "Service": "서비스", "Product": "제품", "Licensing": "라이선스", "License": "라이선스", "Franchise": "가맹",
         "CompanyRestaurants": "직영점", "Pet": "반려동물", "Boats": "보트", "Marine": "보트·해양", "OnRoad": "온로드", "OffRoad": "오프로드", "RecordedMusic": "음반", "MusicPublishing": "음악 출판",
         "Toys": "장난감", "Games": "게임", "Energy": "에너지", "Domestic": "내수", "Foreign": "해외", "EntityWide": "", "Segment": ""}


def member_name(member: str, labels: dict[str, str] | None = None) -> str:
    """항목 이름 — 보고서의 이름표(한국), 없으면 코드 이름을 풀어 쓴다('SnackAndSeasonalMember' → 간식·시즌)."""
    if labels and labels.get(member):
        return re.sub(r"\s*\[(?:구성요소|member)\]\s*$", "", labels[member], flags=re.I).strip()
    m = re.sub(r"(?:Segment|Region)?(?:Member|Domain)$", "", member) or member
    if m in WORDS:
        return WORDS[m] or m
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", m).replace(" And ", " & ").strip()


def labels(xml: bytes) -> dict[str, str]:
    """label linkbase → {항목 코드: 이름}. 표준 이름표(짧은 이름)만."""
    X = "{http://www.w3.org/1999/xlink}"
    loc, res, arc = {}, {}, []
    for el in ET.fromstring(xml).iter():
        n = _local(el.tag)
        if n == "loc":
            loc[el.get(X + "label")] = (el.get(X + "href") or "").rsplit("#", 1)[-1]
        elif n == "label" and (el.get(X + "role") or "").endswith("/label"):
            res[el.get(X + "label")] = (el.text or "").strip()
        elif n == "labelArc":
            arc.append((el.get(X + "from"), el.get(X + "to")))
    # href 의 끝은 'ifrs-full_AsiaMember' · 'entity00126380_BeautyMember' — 앞의 이름공간을 뗀다
    return {re.sub(r"^[^_]*_", "", loc[a], count=1): res[b] for a, b in arc if a in loc and res.get(b)}


def dart_zip(blob: bytes) -> tuple[bytes, dict[str, str]]:
    """DART 재무제표 원본(ZIP) → (instance, 한글 이름표). 이름표가 없거나 깨져도 숫자는 살린다."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        inst = next((n for n in names if n.lower().endswith(".xbrl")), None)
        if not inst:
            raise ValueError("ZIP 안에 XBRL 원본이 없습니다: " + ", ".join(names[:5]))
        lab: dict[str, str] = {}
        for n in names:
            if re.search(r"lab[-_]ko\.xml$", n, re.I):
                try:
                    lab |= labels(z.read(n))
                except ET.ParseError:
                    pass
        return z.read(inst), lab
