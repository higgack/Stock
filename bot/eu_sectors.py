"""🇪🇺 유럽 대형주의 하루치 — 국가별 심리지도·섹터혼합·섹터종목이 다른 나라와 같은 모양으로 쓴다(사용자 2026-12-30).

전 종목이 아니라 정해 둔 대형주 512곳(`eu_universe.ALL`)이다. 시세는 야후 일봉, 업종은 우리가 붙인 분류를 다른 나라와 같은 이름으로 옮긴 것이다.
금액은 모두 유로로 바꿔 더한다. 시가총액 = 종가 × 주식 수(주식 수는 석 달에 한 번 받아 저장)."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from bot.tv_scanner import ScanError

log = logging.getLogger("bot.eu_sectors")
FILL, NEED = 300, .8                 # 한 번에 새로 받는 주식 수 · 이만큼 알아야 굽는다
KEEP = 90 * 86400

# 우리 업종 → (섹터, 업종) — 다른 나라 표와 같은 영문 이름이라야 나라 사이에서 짝이 맞는다
F, P, H, C, N, D, V, T, E, U, M, R, G, S, I, O = (
    "Finance", "Producer Manufacturing", "Health Technology", "Commercial Services", "Non-Energy Minerals", "Consumer Durables", "Consumer Services", "Technology Services",
    "Energy Minerals", "Utilities", "Process Industries", "Retail Trade", "Electronic Technology", "Transportation", "Industrial Services", "Consumer Non-Durables")
MAP = {
    "은행": (F, "Major Banks"), "보험": (F, "Multi-Line Insurance"), "증권·자산운용": (F, "Investment Managers"), "부동산": (F, "Real Estate Development"), "리츠": (F, "Real Estate Investment Trusts"),
    "결제·특수금융": (F, "Finance/Rental/Leasing"), "기계": (P, "Industrial Machinery"), "전기장비": (P, "Electrical Products"), "건축 제품": (P, "Building Products"), "자동차 부품": (P, "Auto Parts: OEM"),
    "복합기업": (P, "Industrial Conglomerates"), "화학": (M, "Chemicals: Specialty"), "제지·목재": (M, "Pulp & Paper"), "포장재": (M, "Containers/Packaging"), "제약": (H, "Pharmaceuticals: Major"),
    "바이오": (H, "Biotechnology"), "의료기기": (H, "Medical Specialties"), "생명과학 장비": (H, "Medical Specialties"), "의료 서비스": ("Health Services", "Hospital/Nursing Management"),
    "반도체·장비": (G, "Semiconductors"), "항공우주·방산": (G, "Aerospace & Defense"), "전자부품·계측": (G, "Electronic Equipment/Instruments"), "통신장비": (G, "Telecommunications Equipment"),
    "컴퓨터·하드웨어": (G, "Computer Processing Hardware"), "광업·금속": (N, "Other Metals/Minerals"), "건자재": (N, "Construction Materials"), "통신": ("Communications", "Major Telecommunications"),
    "의류·명품": (O, "Apparel/Footwear"), "식품": (O, "Food: Major Diversified"), "음료": (O, "Beverages: Alcoholic"), "담배": (O, "Tobacco"), "생활용품": (O, "Household/Personal Care"), "화장품·개인용품": (O, "Household/Personal Care"),
    "석유·가스": (E, "Integrated Oil"), "유전 서비스": (I, "Oilfield Services/Equipment"), "건설·엔지니어링": (I, "Engineering & Construction"), "전문 서비스": (C, "Miscellaneous Commercial Services"),
    "기업 서비스": (C, "Miscellaneous Commercial Services"), "종합 유틸리티": (U, "Electric Utilities"), "전력": (U, "Electric Utilities"), "발전·재생에너지": (U, "Alternative Power Generation"), "가스": (U, "Gas Distributors"), "수도": (U, "Water Utilities"),
    "식료품 유통": (R, "Food Retail"), "전문 유통": (R, "Specialty Stores"), "종합·온라인 유통": (R, "Internet Retail"), "산업재 유통·임대": ("Distribution Services", "Wholesale Distributors"),
    "자동차": (D, "Motor Vehicles"), "가정용 내구재": (D, "Homebuilding"), "엔터·게임": (T, "Packaged Software"), "소프트웨어": (T, "Packaged Software"), "IT 서비스": (T, "Information Technology Services"),
    "인터넷 서비스": (T, "Internet Software/Services"), "호텔·레저": (V, "Hotels/Resorts/Cruise lines"), "미디어": (V, "Broadcasting"), "소비자 서비스": (V, "Other Consumer Services"),
    "항공사": (S, "Airlines"), "물류": (S, "Air Freight/Couriers"), "교통 인프라": (S, "Other Transportation"), "해운": (S, "Marine Shipping"), "철도·육상운송": (S, "Railroads"),
}
SEC_KO = {F: "금융", P: "산업재 제조", H: "의료 기술", "Health Services": "의료 서비스", C: "상업 서비스", N: "금속·광물", D: "내구 소비재", V: "소비자 서비스", T: "소프트웨어·IT 서비스", E: "에너지", U: "유틸리티",
          M: "화학·소재", R: "소매", G: "전자·반도체", S: "운송", I: "산업 서비스", O: "필수 소비재", "Communications": "통신", "Distribution Services": "유통"}


def _path() -> Path:
    return Path(os.environ.get("HOME") or str(Path.home())) / ".tradingagents" / "eu_shares.json"


def _shares_of(tk: str) -> float | None:
    import yfinance as yf
    js = yf.Ticker(tk)._analysis._fetch(["defaultKeyStatistics"])
    d = (((js or {}).get("quoteSummary") or {}).get("result") or [{}])[0].get("defaultKeyStatistics") or {}
    v = d.get("impliedSharesOutstanding") or d.get("sharesOutstanding")
    return float(v) if v else None


EX = {"L": "LSE", "DE": "XETR", "SW": "SIX", "ST": "OMXSTO", "MI": "MIL", "MC": "BME", "CO": "OMXCOP", "OL": "OSL", "HE": "OMXHEX", "WA": "GPW", "VI": "VIE"} | dict.fromkeys(("PA", "AS", "BR", "LS", "IR"), "EURONEXT")
ODD = {"ROG.SW": "SIX:ROP", "BT-A.L": "LSE:BT.A", "KAP.L": "LSIN:KAP"}


def tv_symbol(tk: str) -> str:
    """야후 표기 → 트레이딩뷰 기호. 런던의 두 글자 종목은 끝에 점이 붙는다(LSE:BP.)."""
    a, _, s = tk.rpartition(".")
    return ODD.get(tk) or f"{EX[s]}:{a.replace('-', '_')}" + ("." if s == "L" and len(a) == 2 else "")


def _shares_tv(tks: list[str], *, post=None) -> dict[str, float]:
    """한 번에 묻는 주식 수(트레이딩뷰). 회사 전체 시가총액(달러) ÷ 종가라 상장하지 않은 주식(폭스바겐 보통주 같은 것)도 들어간다.
    환율은 같은 응답에서 낸다 — 통화마다 '시가총액 ÷ 주식 수 ÷ 종가' 의 가운데 값이 곧 그 통화의 달러 값이다."""
    import statistics

    from bot import tv_scanner as tv
    if post is None:
        import requests

        def post(body):
            r = requests.post("https://scanner.tradingview.com/global/scan", json=body, headers=tv._HEADERS, timeout=tv._TIMEOUT)
            r.raise_for_status()
            return r.json()
    sym = {tv_symbol(t): t for t in tks if t.rpartition(".")[2] in EX}
    rows = {sym[x["s"]]: x["d"] for x in post({"symbols": {"tickers": list(sym)}, "columns": ["close", "market_cap_basic", "total_shares_outstanding", "currency"]}).get("data") or [] if x.get("s") in sym}
    by: dict[str, list[float]] = {}
    for c, cap, n, cur in rows.values():
        if c and cap and n:
            by.setdefault(cur, []).append(cap / n / c)
    fx = {k: statistics.median(v) for k, v in by.items() if len(v) >= 5}
    out = {}
    for t, (c, cap, n, cur) in rows.items():
        v = cap / c / fx[cur] if c and cap and cur in fx else n
        if v and n and v < n:                                    # 자사주를 뺀 몇 % 차이는 전체 주식 수로 맞춘다
            v = n
        if v:
            out[t] = float(v)
    return out


def shares(tks: list[str], *, get=None, bulk=None, sleep=time.sleep, now: float | None = None, say: list | None = None) -> dict[str, float]:
    """{종목: 주식 수}. 모르거나 석 달이 지난 것만 새로 받고, 받은 만큼 저장한다. 먼저 한 번에 묻고(트레이딩뷰) 빠진 것만 야후에 하나씩 묻는다.
    실패해도 옛 값을 쓴다. `say` 에 (이번에 받은 수, 사유)를 적는다."""
    if get is None:
        get, bulk = _shares_of, bulk or _shares_tv
    now, p = now or time.time(), _path()
    try:
        have = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        have = {}
    todo = sorted((t for t in tks if now - (have.get(t) or [0, 0])[1] > KEEP), key=lambda t: (have.get(t) or [0, 0])[1])
    bad = new = none = 0
    why = ""
    if todo and bulk:
        try:
            for t, v in bulk(todo).items():
                have[t] = [v, now]
                new += 1
        except Exception as exc:                                 # noqa: BLE001 — 한 번에 묻기가 막혀도 하나씩 받는 길이 남는다
            log.warning("eu_sectors: 주식 수를 한 번에 받지 못했습니다(%s: %s)", type(exc).__name__, str(exc)[:80])
        todo = [t for t in todo if (have.get(t) or [0, 0])[1] < now]
    for i, t in enumerate(todo[:FILL]):
        if i:
            sleep(.4)
        try:
            v = get(t)
        except Exception as exc:                                 # noqa: BLE001 — 한 종목이 나머지를 막지 않는다
            bad += 1
            why = f"못 받음 {bad}곳, 마지막 사유 {type(exc).__name__}: {str(exc)[:60]}"
            if bad >= 8 and bad > i / 2:
                log.warning("eu_sectors: 주식 수 받기를 멈춥니다(%s)", type(exc).__name__)
                break
            continue
        if v:
            have[t] = [v, now]
            new += 1
        else:
            none += 1
    if todo or new:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}")
        tmp.write_text(json.dumps(have), encoding="utf-8")
        os.replace(tmp, p)
    if say is not None:
        say += [new, " · ".join(x for x in (why, f"야후에 주식 수가 없는 곳 {none}" if none else "") if x)]
    return {t: have[t][0] for t in tks if t in have}


def scan(day: str, *, px=None, sh=None, rate=None) -> dict:
    """그 세션(`day`)의 하루치 — `tv_scanner.scan` 과 같은 모양. 그날 봉이 아직 덜 실렸으면 ScanError('stale')."""
    from bot import eu_universe as eu
    if px is None:
        eu.refresh()
        from bot.finviz_client import yf_paused
        if yf_paused():
            raise ScanError("야후 일시정지", "network")
        px, _fail = eu._download(list(eu.ALL))
    if len(px) < len(eu.ALL) * .7:
        raise ScanError(f"유럽 {len(eu.ALL)}종목 중 {len(px)}종목만 받음", "partial")
    # 그날까지만 자른다 — 독일이 쉬는 12-31 에 런던·파리는 열려 마지막 봉이 하루 앞서고, 그러면 12-30 을 영영 못 싣는다(2026-12-31)
    today = {t: b for t, x in px.items() if len(b := x.loc[:day]) >= 2 and str(b.index[-1])[:10] == day}
    if len(today) < len(px) * .7:
        raise ScanError(f"{day} 봉이 있는 종목이 {len(today)}/{len(px)} — 야후가 아직 그날을 싣지 않음", "stale")
    got: list = []
    n = shares(list(today), say=got) if sh is None else sh
    if len(n) < len(today) * NEED:
        new, why = got or (0, "")
        raise ScanError(f"주식 수 {len(n)}/{len(today)}곳 — 이번에 {new}곳을 새로 받았고 {len(today) * NEED:.0f}곳이 차면 싣습니다" + (f"({why})" if why else ""), "fill" if new else "partial")
    rates: dict[str, float | None] = {}

    def fx(cur: str) -> float | None:
        if cur not in rates:
            rates[cur] = (rate or eu.eur_rate)(cur)
        return rates[cur]
    rows = []
    for t, x in today.items():
        c, p, r = float(x["Close"].iloc[-1]), float(x["Close"].iloc[-2]), fx(eu.cur_of(t))
        v = float(x["Volume"].iloc[-1] or 0)
        if not r or p <= 0 or abs(c / p - 1) > .75:              # 환율을 못 받은 통화 · 분할이 덜 반영된 봉
            continue
        nm, ko = eu.ALL[t]
        sec, ind = MAP[ko]
        e = c * r
        rows.append({"symbol": f"EU:{t}", "name": t, "description": nm, "sector": sec, "industry": ind, "sector.tr": SEC_KO[sec], "industry.tr": ko, "close": e, "change": (c / p - 1) * 100,
                     "Value.Traded": e * v, "market_cap_basic": e * n[t] if t in n else None, "average_volume_30d_calc": float(x["Volume"].iloc[-31:-1].mean()), "currency": "EUR", "fundamental_currency_code": "EUR"})
    return {"rows": rows, "total": len(eu.ALL), "pages": 1, "dropped": [], "bad_rows": len(px) - len(rows), "dup_rows": 0, "px": px, "sh": n, "rate": fx}
