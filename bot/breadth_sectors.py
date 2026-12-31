"""Breadth 전략의 나라별 섹터 표본 — 한국·미국은 `market_timing._BREADTH_SECTORS`, 나머지 다섯은 여기(사용자 2026-12-30 "다른 나라도 다 포함해서").

  · 일본: TOPIX-17 업종마다 큰 회사 10곳까지의 묶음(업종 ETF 는 거래가 적어 종가가 늦는다 — 못 묶은 업종만 ETF) · 유럽: iShares 스톡스 유럽 600 섹터 ETF 19개(Xetra) · 중국 본토: 업종 ETF 16개(상하이·선전) — 야후 일봉.
  · 대만: 거래소가 매일 내는 업종지수 27개(FinMind, 무료) — 섹터 ETF 묶음이 없다.
  · 홍콩: 섹터 ETF 도 받을 수 있는 업종지수도 없어, 항셍지수 구성 종목 등 큰 회사를 섹터로 묶어 하루 등락을 똑같은 비중으로 평균한 지수를 우리가 만든다.

이 다섯은 마지막으로 **끝난** 거래일까지만 쓰고, 그날 것을 이미 받았으면 다시 묻지 않는다."""
from __future__ import annotations

import json
import logging
import os
import time

log = logging.getLogger("bot.breadth_sectors")

MARKETS = ("KR", "US", "JP", "TW", "CN_A", "HK", "EU")
NAME = {"KR": "🇰🇷 한국", "US": "🇺🇸 미국", "JP": "🇯🇵 일본", "TW": "🇹🇼 대만", "CN_A": "🇨🇳 중국", "HK": "🇭🇰 홍콩", "EU": "🇪🇺 유럽"}
BENCH = {"KR": ("^KS11", "KOSPI"), "US": ("^GSPC", "S&P 500"), "JP": ("1306.T", "TOPIX(1306 ETF)"), "TW": ("TWI:TAIEX", "가권지수"),
         "CN_A": ("510300.SS", "CSI 300(510300 ETF)"), "HK": ("2800.HK", "항셍지수(2800 ETF)"), "EU": ("EXSA.DE", "스톡스 유럽 600(EXSA ETF)")}
LABEL = {"JP": "TOPIX-17 업종별 큰 회사 묶음", "TW": "대만거래소 업종지수", "CN_A": "중국 업종 ETF", "HK": "섹터별 대표 종목 묶음(우리가 만든 지수)", "EU": "스톡스 유럽 600 섹터 ETF"}
EXTRA: dict[str, dict[str, str]] = {
    "JP": {f"{1617 + i}.T": n for i, n in enumerate((
        "식품", "에너지자원", "건설·자재", "소재·화학", "의약품", "자동차·수송기기", "철강·비철", "기계", "전기·정밀", "정보통신·서비스", "전력·가스", "운수·물류", "상사·도매", "소매", "은행", "금융(은행 제외)", "부동산"))},
    "EU": {"EXV1.DE": "은행", "EXV2.DE": "통신", "EXV3.DE": "기술", "EXV4.DE": "헬스케어", "EXV5.DE": "자동차", "EXV6.DE": "기초자원", "EXV7.DE": "화학", "EXV8.DE": "건설·자재", "EXV9.DE": "여행·레저",
           "EXH1.DE": "석유·가스", "EXH2.DE": "금융서비스", "EXH3.DE": "식음료", "EXH4.DE": "산업재", "EXH5.DE": "보험", "EXH6.DE": "미디어", "EXH7.DE": "생활용품·명품", "EXH8.DE": "소매", "EXH9.DE": "유틸리티", "EXI5.DE": "부동산"},
    "CN_A": {"512800.SS": "은행", "512880.SS": "증권", "512480.SS": "반도체", "512660.SS": "방산", "512170.SS": "의료", "512400.SS": "비철금속", "515220.SS": "석탄", "515210.SS": "철강", "512200.SS": "부동산",
             "159996.SZ": "가전", "512980.SS": "미디어", "515880.SS": "통신", "512720.SS": "컴퓨터", "159928.SZ": "필수소비재", "159870.SZ": "화학", "515790.SS": "태양광"},
    # 전자 전체·화학생기의료처럼 다른 지수를 합친 것과 '기타'는 뺀다(두 번 세지 않게)
    "TW": {f"TWI:{k}": n for k, n in {
        "Semiconductor": "반도체", "ComputerPeripheralEquipment": "컴퓨터·주변기기", "ElectronicPartsComponents": "전자부품", "Optoelectronic": "광전", "CommunicationsInternet": "통신네트워크", "OtherElectronic": "기타전자",
        "ElectronicProductsDistribution": "전자유통", "InformationService": "정보서비스", "FinancialInsurance": "금융보험", "ShippingTransportation": "해운·운송", "IronSteel": "철강", "Plastics": "플라스틱", "Chemical": "화학",
        "BiotechnologyMedicalCare": "바이오·의료", "ElectricMachinery": "전기기계", "ElectricalCable": "전선·케이블", "Cement": "시멘트", "Food": "식품", "Textiles": "섬유", "Automobile": "자동차", "BuildingMaterialConstruction": "건설",
        "Tourism": "관광", "TradingConsumersGoods": "유통", "OilGasElectricity": "석유·가스·전력", "PaperPulp": "제지", "Rubber": "고무", "GlassCeramic": "유리·도자"}.items()},
}
HK = {"은행": "0005 0939 1398 2388 3968 3988 1288 3328", "보험": "1299 2318 2628 1336 1339", "인터넷": "0700 9988 9618 3690 9888 9999 1024", "부동산": "0012 0016 0101 0688 0823 0960 1109 1113 1209 1997",
      "유틸리티": "0002 0003 0006 0836 1038 2688", "통신": "0941 0762 0728", "에너지": "0857 0386 0883 1088", "자동차": "0175 1211 2015 9866 9868", "제약·바이오": "1093 1177 2269 2359 3692 1099",
      "식음료": "0291 0322 1876 2319 9633 0288", "의류·소비재": "2020 2331 2313 1929 9992", "카지노·여행·외식": "0027 1928 6862 9961", "반도체·IT 기기": "0981 1347 0992 1810 2382 0285",
      "소재": "2899 1378 0868", "가전·공구": "0300 6690 0669", "운송": "0066 0316 2057 2618 0753 0293 0670 1055"}
EXTRA["HK"] = {f"HKB:{k}": k for k in HK}


def sectors(market: str) -> dict[str, str]:
    """{티커: 섹터} — 기본 표본에 화면의 '넣을까요?' 에서 넣고 뺀 것을 겹친다."""
    from bot import market_timing as mt
    from bot.ideas import more
    m, (adds, no) = market.upper(), more("etf")
    base = mt._BREADTH_SECTORS.get(m) or EXTRA.get(m) or {}
    return {t: n for t, n in {**base, **{d["tk"]: d["name"] for d in adds if d["land"] == m and base}}.items() if f"{m}:{t}" not in no}


def hongkong() -> dict[str, str]:
    """{섹터: '종목코드 …'} — 화면에서 넣은 회사까지."""
    from bot.ideas import more
    adds, _no = more("etf")
    return {g: " ".join([cs, *(d["code"] for d in adds if d["land"] == "HK" and d["group"] == g)]) for g, cs in HK.items()}


def source_label(market: str) -> str:
    from bot import market_timing as mt
    m = market.upper()
    s = mt._BREADTH_SOURCE_LABEL.get(m) or LABEL.get(m, "섹터 ETF")
    return s.replace("KODEX", "국내") if m == "KR" and set(sectors(m)) - set(mt._BREADTH_SECTORS.get(m) or {}) else s          # 다른 운용사 것이 섞이면


def taiwan(name: str, start: str) -> list[dict]:
    """대만 업종지수 일봉."""
    from bot.finmind_client import _fetch
    rows = _fetch("TaiwanStockPrice", name, start) or []
    return [{"date": r["date"], "close": float(r["close"]), "high": float(r["max"]), "low": float(r["min"]), "volume": r.get("Trading_Volume")} for r in rows if r.get("close")]


def japan(n: int = 10) -> dict[str, list[str]]:
    """{업종 이름: 큰 회사 티커} — 업종과 규모 구분은 일본거래소 상장 목록, 순서는 저장된 전 종목 표의 시가총액. 못 읽으면 빈 dict."""
    from bot import world_sectors as ws
    from bot.intl_universe import jp_topix17
    ds = ws.stored_dates("JP")
    rs = (ws.load_snapshot("JP", max(ds)) or {}).get("rows") if ds else []
    i, j = ws.ROW.index("sym"), ws.ROW.index("cap")
    cap = {str(r[i]).split(":")[-1] + ".T": r[j] or 0 for r in rs or []}
    out: dict[str, list] = {}
    names = list(EXTRA["JP"].values())
    for t, (k, size) in jp_topix17().items():
        out.setdefault(names[k - 1], []).append((size, -cap.get(t, 0), t))
    return {k: [t for _s, _c, t in sorted(v, key=lambda x: (x[1], x[0], x[2]) if cap else x)[:n]] for k, v in out.items()}


def basket(px: dict[str, dict[str, float]], days: list[str]) -> list[dict]:
    """종목별 {날짜: 종가} → 같은 비중 지수(첫날 100). 그날과 그 앞 거래일 값이 다 있는 종목이 절반을 넘는 날만 센다."""
    out, v, last = [], 100.0, None
    for d in days:
        if last is None:
            if sum(d in p for p in px.values()) * 2 <= len(px):
                continue
        else:
            rs = [p[d] / p[last] - 1 for p in px.values() if d in p and p.get(last)]
            if len(rs) * 2 <= len(px):
                continue
            v *= 1 + sum(rs) / len(rs)
        last = d
        out.append({"date": d, "close": v, "high": v, "low": v, "volume": None})
    return out


def _closes(tks: list[str]) -> dict[str, dict[str, float]]:
    """여러 종목의 2년 종가(분할만 반영) — 야후 묶음 조회."""
    import yfinance as yf
    df = yf.download(tks, period="2y", interval="1d", group_by="ticker", threads=True, progress=False, auto_adjust=False)
    out = {}
    for t in tks if df is not None and len(df) else []:
        try:
            s = df[t]["Close"].dropna()
        except KeyError:
            continue
        if len(s) >= 150:
            out[t] = {str(i)[:10]: float(x) for i, x in s.items()}
    return out


def _path(market: str):
    from bot.breadth_strategy import _SIGNAL_DIR
    return _SIGNAL_DIR / f"series_{market}.json"


def fetch(market: str, series, *, closes=_closes, tw=taiwan, jp=japan, exp: str | None = None) -> tuple[list, dict[str, list], list[str]]:
    """(지수 일봉, {섹터: 일봉}, 못 받은 섹터) — 한국·미국 밖. `exp` = 마지막으로 끝난 거래일."""
    from datetime import timedelta
    from bot.market_timing import _expected_session, _market_today
    if exp is None:
        exp = _expected_session(market)[0]
    p = _path(market)
    try:
        old = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    names = sectors(market)
    old = old if old.get("names") == names and old.get("bench") else {}
    keep = bool(exp and old.get("exp") == exp and old["bench"][-1]["date"] >= exp)
    if keep and not old["miss"] or old.get("exp") == exp and time.time() - old.get("at", 0) < 3000:     # 시장타이밍·이 보드·점검이 잇따라 부른다
        return old["bench"], old["rows"], old["miss"]
    start = (_market_today(market) - timedelta(days=640)).isoformat()

    def one(t: str) -> list:
        if t.startswith("TWI:"):
            return tw(t[4:], start)
        return series(t)

    def cut(rs: list) -> list:                                       # 장중 봉은 종가가 아니다
        return [r for r in rs if not exp or str(r["date"]) <= exp]
    bench = old["bench"] if keep else cut(one(BENCH[market][0]))
    if not bench and market == "TW":                                 # 무료 한도에 걸린 날 — 지수는 야후에도 있다
        bench = cut(series("^TWII"))
    if not bench:                                                    # 지수가 없으면 섹터를 물어도 못 쓴다. 지난번 것을 그 날짜 그대로 보인다
        log.warning("breadth_sectors: %s 지수를 못 받아 저장분을 씁니다(%s)", market, old["bench"][-1]["date"] if old else "없음")
        return (old["bench"], old["rows"], old["miss"]) if old else ([], {}, list(names.values()))
    # 같은 날 이미 받은 섹터는 두고 못 받은 것만 다시 묻는다(대만은 무료 한도에 걸릴 때가 있다)
    rows: dict[str, list] = {k: v for k, v in old["rows"].items() if v[-1]["date"] >= exp} if keep else {}
    group = {k: [f"{c}.HK" for c in v.split()] for k, v in hongkong().items()} if market == "HK" else {}
    if market == "JP":
        try:
            group = jp()
        except Exception as exc:                                     # noqa: BLE001 — 못 묶으면 업종 ETF 로
            log.warning("breadth_sectors: 일본 업종 목록을 못 읽어 ETF 를 씁니다: %s", exc)
    px = {}
    if group:
        try:
            px = closes([t for v in group.values() for t in v])
        except Exception as exc:                                     # noqa: BLE001
            log.warning("breadth_sectors: %s 종목 묶음 일봉 실패: %s", market, type(exc).__name__)
    for t, label in names.items():
        if label in rows:
            continue
        try:
            mine = {c: px[c] for c in group.get(label) or () if c in px}
            rs = basket(mine, [r["date"] for r in bench]) if len(mine) >= 3 else []
            if not t.startswith("HKB:") and (not rs or rs[-1]["date"] < bench[-1]["date"]):
                rs = one(t) or rs
        except Exception as exc:                                     # noqa: BLE001 — 한 섹터가 나머지를 막지 않는다
            log.warning("breadth_sectors: %s %s 실패: %s", market, t, type(exc).__name__)
            rs = []
        if rs := cut(rs):
            rows[label] = rs
    miss = [n for n in names.values() if n not in rows]
    rows = {n: rows[n] for n in names.values() if n in rows}
    if not rows and old:
        return old["bench"], old["rows"], old["miss"]
    if rows:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}")
        tmp.write_text(json.dumps({"exp": exp, "at": time.time(), "names": names, "bench": bench, "rows": rows, "miss": miss}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    return bench, rows, miss
