"""종목이 어느 거래소·지수에 드나 — 분기실적분석이 회사 이름 옆에 적고 골라 본다(사용자 2026-12-31).

지수 구성종목: 미국·일본·홍콩·유럽 = 영문 위키백과의 구성종목 표, 중국 = 동방재부, 한국 = `bollinger_board.kr_universe`(KIS 마스터 등).
일주일에 한 번 다시 받고, 개수가 그 지수답지 않으면(표 모양이 바뀐 날) 앞의 것을 그대로 쓴다. 처음엔 repo 에 넣어 둔 것(2026-12-31)으로 시작한다.
대만 50 은 공개 구성종목 표를 찾지 못해 거래소(상장·상궤)만 적는다.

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


def _hk(t: str, _r) -> str:
    n = re.sub(r"\D", "", t)
    return f"{int(n):04d}.HK" if n else ""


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
    ("HK", "항셍", "Hang Seng Index", _hk, (70, 100)), ("HK", "항셍 중국기업", "Hang Seng China Enterprises Index", _hk, (48, 52)),
    ("EU", "유로스톡스 50", "EURO STOXX 50", lambda t, _r: t, (48, 51)), ("EU", "스톡스 600", "STOXX Europe 600", _eu, (590, 605)), ("EU", "DAX", "DAX", lambda t, _r: t, (39, 41)), ("EU", "CAC 40", "CAC 40", lambda t, _r: t, (39, 41)),
    ("EU", "FTSE 100", "FTSE 100 Index", _dot("L"), (98, 102)), ("EU", "SMI", "Swiss Market Index", _dot("SW"), (19, 21)),
)
# 지수는 다른 주식(무의결권주·다른 거래소)을 담았지만 우리 목록엔 대표 주식으로 있는 회사
ALIAS = {"ROP.SW": "ROG.SW", "LISP.SW": "LISN.SW", "MT.PA": "MT.AS", "STMMI.MI": "STMPA.PA", "STLAP.PA": "STLAM.MI"}
SECTOR = {"Automobiles and Parts": "자동차", "Banks": "은행", "Basic Resources": "광업·금속", "Chemicals": "화학", "Construction and Materials": "건설·엔지니어링", "Consumer Products and Services": "의류·명품", "Energy": "석유·가스",
          "Financial Services": "증권·자산운용", "Food, Beverage and Tobacco": "식품", "Health Care": "제약", "Healthcare": "제약", "Industrial Goods and Services": "기계", "Insurance": "보험", "Media": "미디어", "Personal Care, Drug and Grocery Stores": "식료품 유통",
          "Real Estate": "부동산", "Retail": "유통", "Technology": "소프트웨어", "Telecommunications": "통신", "Travel and Leisure": "호텔·레저", "Utilities": "전력·유틸리티"}
EM = (("CSI 300", "1", (295, 305)), ("상하이 50", "2", (48, 52)), ("CSI 500", "3", (490, 510)), ("과창 50", "4", (48, 52)))


def path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_IDX_FILE") or Path.home() / ".tradingagents" / "index_members.json")


def _wiki(title: str, raw: bool = False) -> str:
    import requests
    for wait in (1, 5, 20):                                      # 문서 열 몇 장을 한꺼번에 물으면 429 를 준다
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
            t = re.sub(r"\[.*?\]|\s*\(.*?\)", "", str(r[c])).replace("\xa0", " ").strip()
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
    for page in range(1, 4):
        r = requests.get("https://datacenter.eastmoney.com/securities/api/data/v1/get", timeout=25, params={
            "reportName": "RPT_INDEX_TS_COMPONENT", "columns": "SECURITY_CODE", "pageSize": 500, "pageNumber": page, "sortColumns": "SECURITY_CODE", "sortTypes": 1, "filter": f'(TYPE="{kind}")'})
        r.raise_for_status()
        rs = ((r.json() or {}).get("result") or {}).get("data") or []
        out += [f"{c}.{'SS' if c[0] in '69' else 'SZ'}" for c in (str(x["SECURITY_CODE"]) for x in rs)]
        if len(rs) < 500:
            break
    return sorted(set(out))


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
                    if x["d"] >= out.get(mk, {}).get(n, {}).get("d", ""):
                        out.setdefault(mk, {})[n] = x
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            if p == SEED:
                log.warning("index_members: 기본 목록을 못 읽었습니다(%s)", type(exc).__name__)
    return out


def pull(*, now: datetime | None = None, wiki=_wiki, em=_em, kr=_kr, only: tuple = (), force: bool = False) -> dict[str, str]:
    """낡은 것만 다시 받는다. {지수: 사유} — 못 받았거나 개수가 이상한 것."""
    day = (now or datetime.now(KST)).date()
    have, bad = load(), {}
    old = lambda mk, n: force or (x := have.get(mk, {}).get(n)) is None or (day - datetime.fromisoformat(x["d"]).date()).days >= DAYS      # noqa: E731

    named: dict = {}

    def put(mk, n, ts, lo, hi):
        if lo <= len(ts) <= hi:
            have.setdefault(mk, {})[n] = {"d": day.isoformat(), "t": ts} | ({"nm": named} if n == "스톡스 600" else {})
        else:
            bad[n] = f"{len(ts)}개(기대 {lo}~{hi})"
    jobs = [(mk, n, lambda n=n, t=t, c=c, r=r: from_table(wiki(t), c, *r, named if n == "스톡스 600" else None), r) for mk, n, t, c, r in WIKI]
    jobs.append(("JP", "닛케이 225", lambda: sorted({x + ".T" for x in re.findall(r"\{\{[Tt]yo2?\|\s*(\w{4})\s*[|}]", wiki("Nikkei 225", True))}), (218, 230)))
    jobs += [("CN", n, lambda k=k: em(k), r) for n, k, r in EM]
    for mk, n, fn, r in jobs:
        if only and mk not in only or not old(mk, n):
            continue
        try:
            put(mk, n, fn(), *r)
        except Exception as exc:                                 # noqa: BLE001 — 한 지수가 나머지를 막지 않는다
            bad[n] = type(exc).__name__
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


def exchange(mk: str, tk: str, us: str = "") -> str:
    """상장한 곳. 미국은 종목 표가 준 거래소 이름을 넘긴다."""
    if mk == "US":
        return {"NASDAQ": "나스닥", "NYSE": "뉴욕증권거래소", "AMEX": "NYSE 아메리칸"}.get(us, "")
    if mk == "CN":
        return "과창판" if tk[:3] in ("688", "689") else "창업판" if tk[:2] == "30" else "상하이" if tk.endswith(".SS") else "선전" if tk.endswith(".SZ") else ""
    if mk == "TW":
        return "상궤(TPEx)" if tk.endswith(".TWO") else "상장(TWSE)"
    return {"JP": "도쿄 증시", "HK": "홍콩거래소"}.get(mk, "") or (_EU_EX.get(tk.rpartition(".")[2], "") if mk == "EU" else "")


def main(argv: list[str]) -> int:
    if "--pull" in argv:
        for n, w in pull(force=True).items():
            print(f"❌ {n}: {w}")
    for mk, xs in load().items():
        print(f"{mk}: " + " · ".join(f"{n} {len(x['t'])}({x['d']})" for n, x in xs.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
