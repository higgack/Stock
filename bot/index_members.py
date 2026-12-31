"""종목이 어느 거래소·지수에 드나 — 분기실적분석이 회사 이름 옆에 적고 골라 본다(사용자 2026-12-31).

지수 구성종목: S&P·나스닥·다우·유럽 큰 지수 = 영문 위키백과의 구성종목 표, 토픽스와 일본 시장 구분 = 일본거래소 상장 목록(JPX), 중국 = 동방재부,
닛케이·항셍·대만 50·러셀·유럽 나라별 지수 = 트레이딩뷰의 지수 구성 목록, 한국 = `bollinger_board.kr_universe`(KIS 마스터 등).
일주일에 한 번 다시 받고, 개수가 그 지수답지 않으면(표 모양이 바뀐 날) 앞의 것을 그대로 쓴다. 처음엔 repo 에 넣어 둔 것(2026-12-31)으로 시작한다.
넣지 않은 것: 대만 중형 100·창업판지수(구성종목을 주는 곳을 찾지 못했다).

  cd ~/stock && .venv/bin/python -m bot.index_members            # 저장분의 개수와 받은 날(읽기 전용)
  cd ~/stock && .venv/bin/python -m bot.index_members --pull     # 지금 다시 받는다
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.index_members")
KST = timezone(timedelta(hours=9))
SEED = Path(__file__).with_name("index_members.json")
DAYS = 7
_SUFFIX = {"London": "L", "Paris": "PA", "Amsterdam": "AS", "Brussels": "BR", "Lisbon": "LS", "Dublin": "IR", "Oslo": "OL", "Xetra": "DE", "Frankfurt": "DE", "Italiana": "MI", "Madrid": "MC", "Bolsa": "MC", "SIX": "SW", "Swiss": "SW",
           "Stockholm": "ST", "Copenhagen": "CO", "Helsinki": "HE", "Vienna": "VI", "Wiener": "VI", "Warsaw": "WA", "Athens": "AT"}
_EURONEXT = {"France": "PA", "Netherlands": "AS", "Belgium": "BR", "Portugal": "LS", "Ireland": "IR", "Norway": "OL", "Italy": "MI", "Luxembourg": "AS", "Switzerland": "PA"}


def _us(t: str, _r) -> str:
    return t.replace(".", "-")


def _dot(suffix: str):
    return lambda t, _r: t if t.endswith("." + suffix) else f"{t.rstrip('.').replace('.', '-').replace(' ', '-')}.{suffix}"


def _eu(t: str, r) -> str:
    where = str(r.get("Main listing") or "")
    s = next((v for k, v in _SUFFIX.items() if k.lower() in where.lower()), "") or (_EURONEXT.get(str(r.get("Country") or ""), "") if "Euronext" in where else "")
    return _dot(s)(t, r) if s else ""


# 나라, 이름, 위키 문서, 종목 열을 야후 표기로 바꾸는 법, 개수 범위
WIKI = (
    ("US", "S&P 500", "List of S&P 500 companies", _us, (495, 510)), ("US", "나스닥 100", "List of NASDAQ-100 companies", _us, (98, 105)), ("US", "다우 30", "List of Dow Jones Industrial Average companies", _us, (30, 30)),
    ("US", "S&P 중형 400", "List of S&P 400 companies", _us, (395, 405)), ("US", "S&P 소형 600", "List of S&P 600 companies", _us, (595, 610)),
    ("US", "S&P 100", "S&P 100", _us, (99, 103)),
    ("EU", "유로스톡스 50", "EURO STOXX 50", lambda t, _r: t, (48, 51)), ("EU", "스톡스 600", "STOXX Europe 600", _eu, (590, 605)), ("EU", "DAX", "DAX", lambda t, _r: t, (39, 41)), ("EU", "CAC 40", "CAC 40", lambda t, _r: t, (39, 41)),
    ("EU", "FTSE 100", "FTSE 100 Index", _dot("L"), (98, 102)), ("EU", "SMI", "Swiss Market Index", _dot("SW"), (19, 21)),
)
# 지수는 다른 주식(무의결권주·다른 거래소)을 담았지만 우리 목록엔 대표 주식으로 있는 회사
ALIAS = {"ROP.SW": "ROG.SW", "LISP.SW": "LISN.SW", "MT.PA": "MT.AS", "STMMI.MI": "STMPA.PA", "STLAP.PA": "STLAM.MI", "ABB.ST": "ABBN.SW", "AZN.ST": "AZN.L", "NDA-SE.ST": "NDA-FI.HE", "REN.AS": "REL.L", "SHELL.AS": "SHEL.L", "UNA.AS": "ULVR.L",
         "WDP.AS": "WDP.BR", "APAM.PA": "APAM.AS", "APAM.BR": "APAM.AS", "MTS.MC": "MT.AS", "MAERSK-A.CO": "MAERSK-B.CO"}
SECTOR = {"Automobiles and Parts": "자동차", "Banks": "은행", "Basic Resources": "광업·금속", "Chemicals": "화학", "Construction and Materials": "건설·엔지니어링", "Consumer Products and Services": "의류·명품", "Energy": "석유·가스",
          "Financial Services": "증권·자산운용", "Food, Beverage and Tobacco": "식품", "Health Care": "제약", "Healthcare": "제약", "Industrial Goods and Services": "기계", "Insurance": "보험", "Media": "미디어", "Personal Care, Drug and Grocery Stores": "식료품 유통",
          "Real Estate": "부동산", "Retail": "유통", "Technology": "소프트웨어", "Telecommunications": "통신", "Travel and Leisure": "호텔·레저", "Utilities": "전력·유틸리티"}
# 트레이딩뷰 업종 → 유럽 화면의 업종 이름(`eu_sectors.MAP` 에 없거나 여럿인 것)
_IND = {"Packaged Software": "소프트웨어", "Electric Utilities": "전력", "Advertising/Marketing Services": "미디어", "Media Conglomerates": "미디어", "Publishing: Books/Magazines": "미디어", "Movies/Entertainment": "엔터·게임", "Data Processing Services": "IT 서비스", "Trucks/Construction/Farm Machinery": "기계",
        "Tools & Hardware": "기계", "Industrial Specialties": "기계", "Miscellaneous Manufacturing": "기계", "Chemicals: Major Diversified": "화학", "Steel": "광업·금속", "Precious Metals": "광업·금속", "Environmental Services": "기업 서비스",
        "Personnel Services": "기업 서비스", "Commercial Printing/Forms": "기업 서비스", "Medical Distributors": "의료 서비스", "Medical/Nursing Services": "의료 서비스", "Electronic Components": "전자부품·계측", "Financial Conglomerates": "증권·자산운용",
        "Investment Banks/Brokers": "증권·자산운용", "Investment Trusts/Mutual Funds": "증권·자산운용", "Food: Specialty/Candy": "식품", "Food: Meat/Fish/Dairy": "식품", "Agricultural Commodities/Milling": "식품", "Home Improvement Chains": "전문 유통",
        "Electronics/Appliances": "가정용 내구재", "Recreational Products": "가정용 내구재", "Apparel/Footwear Retail": "전문 유통", "Discount Stores": "종합·온라인 유통", "Specialty Telecommunications": "통신", "Electronic Production Equipment": "반도체·장비",
        "Computer Peripherals": "컴퓨터·하드웨어", "Oil & Gas Pipelines": "석유·가스", "Oil & Gas Production": "석유·가스", "Specialty Insurance": "보험", "Property/Casualty Insurance": "보험", "Savings Banks": "은행", "Regional Banks": "은행",
        "Beverages: Non-Alcoholic": "음료", "Restaurants": "호텔·레저", "Pharmaceuticals: Other": "제약", "Textiles": "의류·명품", "Automotive Aftermarket": "자동차 부품", "Forest Products": "제지·목재",
        "Life/Health Insurance": "보험", "Casinos/Gaming": "호텔·레저", "Wireless Telecommunications": "통신", "Oil Refining/Marketing": "석유·가스", "Aluminum": "광업·금속", "Consumer Sundries": "생활용품", "Pharmaceuticals: Generic": "제약", "Department Stores": "종합·온라인 유통", "Metal Fabrication": "기계", "Insurance Brokers/Services": "보험", "Other Consumer Specialties": "가정용 내구재", "Chemicals: Agricultural": "화학"}
EM = (("CSI 300", "1", (295, 305)), ("상하이 50", "2", (48, 52)), ("CSI 500", "3", (490, 510)), ("과창 50", "4", (48, 52)),
      ("CSI A500", "6", (490, 510)), ("CSI 1000", "7", (980, 1010)), ("CSI 2000", "13", (1950, 2020)), ("CSI A50", "5", (48, 52)), ("CSI 100", "12", (98, 102)), ("상하이 180", "11", (175, 185)), ("선전 50", "8", (48, 52)))
# 트레이딩뷰의 지수 기호(2026-12-31 실측) — 개수가 맞을 때만 쓴다. 끝 칸은 유로넥스트처럼 거래소 이름만으로 나라를 모를 때 붙일 야후 꼬리.
# 항셍 테크는 12월 7일 50종목으로 늘었는데 여기는 아직 30종목이라, 맞는 날까지 repo 에 넣어 둔 50종목을 쓴다.
TV = (("JP", "닛케이 225", "TVC;NI225", (223, 227), ""), ("HK", "항셍", "HSI;HSI", (90, 102), ""), ("HK", "항셍 중국기업", "HSI;HSCEI", (48, 52), ""), ("US", "필라델피아 반도체", "NASDAQ;SOX", (29, 31), ""),
      ("US", "러셀 1000", "TVC;RUI", (975, 1025), ""), ("US", "러셀 2000", "TVC;RUT", (1800, 2050), ""), ("TW", "대만 50", "FTSE;TW50", (48, 52), ""), ("HK", "항셍 테크", "HSI;HSTECH", (48, 52), ""),
      ("EU", "MDAX", "XETR;MDAX", (48, 52), ""), ("EU", "SDAX", "XETR;SDXP", (67, 72), ""), ("EU", "TecDAX", "XETR;TDXP", (29, 31), ""), ("EU", "SBF 120", "EURONEXT;PX4", (112, 122), "PA"), ("EU", "FTSE 250", "FTSE;MCX", (240, 255), ""),
      ("EU", "IBEX 35", "BME;IBC", (34, 36), ""), ("EU", "AEX", "EURONEXT;AEX", (24, 31), "AS"), ("EU", "FTSE MIB", "INDEX;FTSEMIB", (37, 41), ""), ("EU", "BEL 20", "EURONEXT;BEL20", (18, 21), "BR"),
      ("EU", "스톡홀름 30", "OMXSTO;OMXS30", (29, 31), ""), ("EU", "코펜하겐 25", "OMXCOP;OMXC25", (24, 26), ""), ("EU", "헬싱키 25", "OMXHEX;OMXH25", (24, 27), ""), ("EU", "오슬로 OBX", "EURONEXT;OBX", (24, 26), "OL"),
      ("EU", "포르투갈 PSI", "EURONEXT;PSI20", (14, 21), "LS"), ("EU", "오스트리아 ATX", "VIE;ATX", (19, 21), ""), ("EU", "폴란드 WIG20", "GPW;WIG20", (19, 21), ""))
_TV_EX = {"XETR": "DE", "FWB": "DE", "LSE": "L", "BME": "MC", "MIL": "MI", "OMXSTO": "ST", "OMXCOP": "CO", "OMXHEX": "HE", "OSL": "OL", "VIE": "VI", "GPW": "WA", "SIX": "SW"}


def path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_IDX_FILE") or Path.home() / ".tradingagents" / "index_members.json")


def _wiki(title: str, raw: bool = False) -> str:
    import requests
    for wait in (2, 10, 30):                                     # 문서 열 몇 장을 한꺼번에 물으면 429 를 준다
        time.sleep(wait)
        r = requests.get("https://en.wikipedia.org/w/index.php", params={"title": title} | ({"action": "raw"} if raw else {}), headers={"User-Agent": "stock-dashboard/1.0 (python-requests)"}, timeout=30)
        if r.status_code != 429:
            break
    r.raise_for_status()
    return r.text


def from_table(html: str, conv, lo: int, hi: int, names: dict | None = None) -> list[str]:
    """'Ticker'·'Symbol' 열이 있고 줄 수가 그 지수다운 표. `names` 를 주면 {종목: [이름, 업종]} 을 채운다."""
    import pandas as pd
    for d in pd.read_html(io.StringIO(html)):
        cols = [str(c) for c in d.columns]
        c = next((x for x in cols if x.strip().lower() in ("ticker", "symbol", "ticker symbol")), None)
        if c is None or not lo * .95 <= len(d) <= hi * 1.05:
            continue
        d.columns = cols
        out = []
        for r in d.to_dict("records"):
            t = re.sub(r"\[.*?\]|\s*\(.*?\)", "", str(r[c])).replace("\xa0", " ").rpartition(":")[2].strip()
            if t and t != "nan" and (y := conv(t, r)):
                out.append(y := ALIAS.get(y, y))
                if names is not None:
                    sec = str(r.get("Supersector") or "")
                    names[y] = [str(r.get("Company") or y), SECTOR.get(sec, sec)]
        return sorted(set(out))
    return []


def _em(kind: str) -> list[str]:
    import requests
    out: list[str] = []
    for page in range(1, 6):
        r = requests.get("https://datacenter.eastmoney.com/securities/api/data/v1/get", timeout=25, params={
            "reportName": "RPT_INDEX_TS_COMPONENT", "columns": "SECURITY_CODE", "pageSize": 500, "pageNumber": page, "sortColumns": "SECURITY_CODE", "sortTypes": 1, "filter": f'(TYPE="{kind}")'})
        r.raise_for_status()
        rs = ((r.json() or {}).get("result") or {}).get("data") or []
        out += [f"{c}.{'SS' if c[0] in '69' else 'SZ'}" for c in (str(x["SECURITY_CODE"]) for x in rs)]
        if len(rs) < 500:
            break
    return sorted(set(out))


def _tv(mk: str, sym: str, tail: str = "", names: dict | None = None) -> list[str]:
    """지수의 종목. `names` 를 주면 회사 이름과 업종도 채운다(펀드·투자신탁은 빼고) — 우리 목록에 없던 회사를 실적 화면에 넣을 때 쓴다."""
    import requests
    from bot import tv_scanner as tv
    from bot.eu_sectors import MAP
    from bot.quarter_price import ticker
    ind = {**{i: k for k, (_s, i) in reversed(MAP.items())}, **_IND}
    r = requests.post(tv.URL.format(market="global"), headers=tv._HEADERS, timeout=30,
                      json={"columns": ["description", "industry", "type"], "symbols": {"symbolset": [f"SYML:{sym}"]}, "range": [0, 2500]})
    if r.status_code != 200:
        raise LookupError(f"HTTP {r.status_code} {r.text[:80]}")
    out = set()
    for x in r.json().get("data") or []:
        ex, _, t = str(x["s"]).partition(":")
        y = ticker(mk, x["s"]) if mk != "EU" else _dot(k)(t.replace("_", "-"), None) if (k := _TV_EX.get(ex) or tail) else ""
        if y:
            out.add(y := ALIAS.get(y, y))
            nm, i, kind = [*(x.get("d") or []), None, None, None][:3]
            if names is not None and nm and kind == "stock":
                names[y] = [str(nm), ind.get(i, i or "")]
    return sorted(out)


def _jp() -> tuple[dict[str, list[str]], dict[str, str]]:
    """({토픽스 지수: [종목]}, {종목: 시장 구분}) — 일본거래소가 달마다 새로 올리는 상장 목록에서."""
    from bot.intl_universe import jp_segments
    seg, size = {}, {}
    for t, (m, k) in jp_segments().items():
        if m:
            seg[t] = m
        if k is not None:
            size[t] = k
    return {n: sorted(t for t, k in size.items() if k <= i) for n, i in (("TOPIX 코어 30", 0), ("TOPIX 100", 1), ("TOPIX 500", 2))}, seg


def _kr() -> dict[str, list[str]]:
    from bot.bollinger_board import kr_universe, kr_universe_ok
    u, _m = kr_universe()
    if not kr_universe_ok(u)[0]:
        raise LookupError("KOSPI200·KOSDAQ150 개수가 맞지 않습니다")
    return {"KOSPI 200": sorted(t[:6] for t in u if t.endswith(".KS")), "KOSDAQ 150": sorted(t[:6] for t in u if t.endswith(".KQ"))}


def load() -> dict:
    """{나라: {지수: {"d": 받은 날, "t": [종목]}}}"""
    out: dict = {}
    for p in (SEED, path()):
        try:
            for mk, xs in json.loads(p.read_text(encoding="utf-8")).items():
                for n, x in xs.items():
                    if x["d"] > out.get(mk, {}).get(n, {}).get("d", ""):      # 같은 날이면 repo 것 — 받는 곳을 바꾼 날의 옛 목록을 이긴다
                        out.setdefault(mk, {})[n] = x
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            if p == SEED:
                log.warning("index_members: 기본 목록을 못 읽었습니다(%s)", type(exc).__name__)
    return out


def pull(*, now: datetime | None = None, wiki=_wiki, em=_em, kr=_kr, tv=_tv, jp=_jp, only: tuple = (), force: bool = False) -> dict[str, str]:
    """낡은 것만 다시 받는다. {지수: 사유} — 못 받았거나 개수가 이상한 것."""
    day = (now or datetime.now(KST)).date()
    have, bad = load(), {}
    old = lambda mk, n: force or (x := have.get(mk, {}).get(n)) is None or (day - datetime.fromisoformat(x["d"]).date()).days >= DAYS      # noqa: E731

    named: dict = {}                                             # {지수: {종목: [이름, 업종]}}

    def put(mk, n, ts, lo, hi):
        if lo <= len(ts) <= hi:
            have.setdefault(mk, {})[n] = {"d": day.isoformat(), "t": ts} | ({"nm": named[n]} if named.get(n) else {})
        else:
            bad[n] = f"{len(ts)}개(기대 {lo}~{hi})"
    jobs = [(mk, n, lambda n=n, t=t, c=c, r=r: from_table(wiki(t), c, *r, named.setdefault(n, {}) if n == "스톡스 600" else None), r) for mk, n, t, c, r in WIKI]
    jobs += [(mk, n, lambda mk=mk, n=n, k=k, t=t: tv(mk, k, t, named.setdefault(n, {}) if mk == "EU" else None), r) for mk, n, k, r, t in TV]
    jobs += [("CN", n, lambda k=k: em(k), r) for n, k, r in EM]
    for mk, n, fn, r in jobs:
        if only and mk not in only or not old(mk, n):
            continue
        try:
            put(mk, n, fn(), *r)
        except Exception as exc:                                 # noqa: BLE001 — 한 지수가 나머지를 막지 않는다
            bad[n] = f"{type(exc).__name__}: {str(exc)[:80]}" if isinstance(exc, LookupError) else type(exc).__name__
    if (not only or "JP" in only) and old("JP", "TOPIX 500"):
        try:
            tops, seg = jp()
            for n, r in (("TOPIX 코어 30", (28, 32)), ("TOPIX 100", (95, 102)), ("TOPIX 500", (485, 505))):
                put("JP", n, tops[n], *r)
            if len(seg) > 3000 and "TOPIX 500" in have.get("JP", {}):
                have["JP"]["TOPIX 500"]["ex"] = seg
        except Exception as exc:                                 # noqa: BLE001
            bad["TOPIX 500"] = type(exc).__name__
    if (not only or "KR" in only) and old("KR", "KOSPI 200"):
        try:
            for n, ts in kr().items():
                put("KR", n, ts, *((190, 210) if n == "KOSPI 200" else (140, 160)))
        except Exception as exc:                                 # noqa: BLE001
            bad["KOSPI 200"] = type(exc).__name__
    if bad:
        log.warning("index_members: 못 바꾼 지수 %s — 앞의 목록을 그대로 씁니다", bad)
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}")
    tmp.write_text(json.dumps(have, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, p)
    return bad


def of(mk: str) -> dict[str, list[str]]:
    """{종목: [지수 이름]}"""
    out: dict[str, list[str]] = {}
    for n, x in load().get(mk, {}).items():
        for t in x["t"]:
            out.setdefault(t, []).append(n)
    return out


_EU_EX = {"DE": "독일 증시", "PA": "파리 증시", "AS": "암스테르담 증시", "L": "런던 증시", "SW": "스위스 증시", "MI": "밀라노 증시", "MC": "마드리드 증시", "ST": "스톡홀름 증시", "CO": "코펜하겐 증시", "OL": "오슬로 증시", "HE": "헬싱키 증시",
          "BR": "브뤼셀 증시", "LS": "리스본 증시", "VI": "빈 증시", "IR": "더블린 증시", "AT": "아테네 증시", "WA": "바르샤바 증시"}


def jp_ex() -> dict[str, str]:
    """{7203.T: 도쿄 프라임}"""
    return load().get("JP", {}).get("TOPIX 500", {}).get("ex") or {}


def order() -> list[str]:
    """고르는 칸에 지수를 늘어놓는 순서 — 많이 쓰는 것부터."""
    return [n for xs in load().values() for n in xs]


def eu_names() -> dict[str, tuple[str, str]]:
    """유럽 지수에 드는 회사의 {종목: (이름, 업종)} — 스톡스 600 이 먼저."""
    out: dict = {}
    for n, x in sorted(load().get("EU", {}).items(), key=lambda kv: kv[0] != "스톡스 600"):
        for t, v in (x.get("nm") or {}).items():
            out.setdefault(t, tuple(v))
    return out


def exchange(mk: str, tk: str, us: str = "") -> str:
    """상장한 곳. 미국은 종목 표가 준 거래소 이름을, 일본은 상장 목록의 시장 구분을 넘긴다."""
    if mk == "JP":
        return us or "도쿄 증시"
    if mk == "HK":
        return "홍콩 GEM" if re.match(r"8\d{3}\.", tk) else "홍콩 메인보드"
    if mk == "US":
        return {"NASDAQ": "나스닥", "NYSE": "뉴욕증권거래소", "AMEX": "NYSE 아메리칸"}.get(us, "")
    if mk == "CN":
        return "과창판" if tk[:3] in ("688", "689") else "창업판" if tk[:2] == "30" else "상하이" if tk.endswith(".SS") else "선전" if tk.endswith(".SZ") else ""
    if mk == "TW":
        return "상궤(TPEx)" if tk.endswith(".TWO") else "상장(TWSE)"
    return _EU_EX.get(tk.rpartition(".")[2], "") if mk == "EU" else ""


def main(argv: list[str]) -> int:
    if "--pull" in argv:
        for n, w in pull(force=True).items():
            print(f"❌ {n}: {w}")
    for mk, xs in load().items():
        print(f"{mk}: " + " · ".join(f"{n} {len(x['t'])}({x['d']})" for n, x in xs.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
