"""Daily Byte 시황판 — 장 마감 데이터 대시보드(한국 19:00 · 미국 08:00 KST, 사용자 2026-12-23).

사용자가 첨부한 한국·미국 시황판(지수 히어로 · 한 줄 정리 · 지수 카드 · 환율/금리/원자재 · 시장 온도 ·
투자자별 순매수 · 외국인/기관 상위 · 업종 히트맵 · 테마 · 거래대금 · 주요 종목 · 특징주 · 핵심 드라이버 ·
일정 · 기준시각/출처)을 우리 데이터로 그린다.

원칙(옛 Daily Byte 와 같다):
  · **수치는 Python 이 원천에서 산출**한다(pykrx · yfinance · 매크로 스냅샷 · 네이버 테마). AI 는 한 줄
    정리 · 핵심 드라이버 · 종목 사유만 쓴다 — 화면의 숫자 칸은 AI 를 거치지 않는다(환각 0).
  · 종목 사유는 **우리가 넘긴 종목 코드**에만 붙인다 — 모르는 코드는 버린다(#46 지어낸 종목 차단).
  · 섹션을 못 채우면 지우지 않고 **사유를 적는다**(#43). 사유는 `board["notes"]` 에 섹션 이름과 함께.
  · 아카이브에는 **데이터와 AI 답을 저장**하고 화면은 렌더 때 만든다 — 렌더 코드를 고치면 옛 날짜의
    시황판도 따라온다(#18 구워진 데이터 · #270 렌더타임 파생).
"""
from __future__ import annotations

import html as _html
import json
import logging
import os
import re
from datetime import date as _date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.daily_byte_board")

_KST = timezone(timedelta(hours=9))
_EOK = 1e8
BOARD_VER = 1
BOARD_DIR = "daily_byte_board"          # ARCHIVE_ROOT 아래 시황판 HTML 폴더
# 텔레그램 링크의 대시보드 주소 — 텔레그램 `/portfolio` 와 같은 값(한 곳, #38).
DASH_BASE_DEFAULT = "http://136.115.27.77:8081/06beb08f5f4ad5515007e65f8f60b471/"


def dashboard_base() -> str:
    return os.getenv("NOAH_DASHBOARD_BASE", DASH_BASE_DEFAULT)


def board_rel(market: str, session_date: str) -> str:
    """시황판 상대 경로(ARCHIVE_ROOT 기준) — 파일명에 쓸 수 있는 값만 통과시킨다."""
    m = "us" if market == "us" else "kr"
    d = session_date if re.fullmatch(r"\d{4}-\d{2}-\d{2}", session_date or "") else "unknown"
    return f"{BOARD_DIR}/{m}_{d}.html"


def board_url(market: str, session_date: str) -> str:
    return dashboard_base().rstrip("/") + "/" + board_rel(market, session_date)


# ════════════════════════════════════════════════════════════════════════════════
# 공용 숫자 헬퍼(순수)
# ════════════════════════════════════════════════════════════════════════════════
def _num(v):
    """숫자로 읽을 수 있으면 float, 아니면 None — '0' 과 '없음' 을 가른다(#235)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return f if f == f else None                      # NaN 거부


def _dir(v) -> str:
    v = _num(v)
    if v is None or v == 0:
        return "flat"
    return "up" if v > 0 else "down"


def fmt_num(v, d: int = 2) -> str:
    v = _num(v)
    return "—" if v is None else f"{v:,.{d}f}"


def fmt_signed(v, d: int = 2, suffix: str = "") -> str:
    v = _num(v)
    return "—" if v is None else f"{v:+,.{d}f}{suffix}"


def fmt_eok(v) -> str:
    """억원 → '1조 3,239억' / '+320억' 꼴(부호는 호출부가)."""
    v = _num(v)
    if v is None:
        return "—"
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 10000:
        jo, eok = divmod(round(a), 10000)
        return f"{sign}{jo:,}조 {eok:,}억" if eok else f"{sign}{jo:,}조"
    return f"{sign}{a:,.0f}억"


def fmt_eok_signed(v) -> str:
    v = _num(v)
    if v is None:
        return "—"
    return ("+" if v > 0 else "") + fmt_eok(v)


def _arrow(v) -> str:
    return {"up": "▲", "down": "▼"}.get(_dir(v), "–")


# ════════════════════════════════════════════════════════════════════════════════
# 한국 — 수집
# ════════════════════════════════════════════════════════════════════════════════
# 업종이 아닌 묶음 지수(대표·규모·스타일) — KRX 전체지수 표에서 업종만 남기려고 거른다. 이름 열거가 아니라
# **모양**(지수 이름에 붙는 대표·규모 낱말)으로 가른다 — KRX 가 업종명을 바꿔도 업종은 남는다(#24).
_NOT_SECTOR = re.compile(r"코스피|코스닥|KRX|KOSPI|KOSDAQ|\d|대형|중형|소형|배당|우량|벤처|글로벌|프리미어"
                         r"|기술|중소|스타|레버리지|인버스|선물|변동성|ESG|TOP|테마|중견|신성장")
_SIZE = re.compile(r"^(?:코스피|코스닥)?\s*(대형주|중형주|소형주)$")


def split_sector_rows(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """KRX 전체지수 등락률 행 → (업종, 규모별). 순수(테스트). rows = [{name, pct}]."""
    sectors, size = [], []
    for r in rows:
        nm = str(r.get("name") or "").strip()
        if not nm or _num(r.get("pct")) is None:
            continue
        m = _SIZE.match(nm)
        if m:
            size.append({"name": m.group(1), "pct": _num(r["pct"])})
        elif not _NOT_SECTOR.search(nm):
            sectors.append({"name": nm, "pct": _num(r["pct"])})
    sectors.sort(key=lambda x: x["pct"], reverse=True)
    order = {"대형주": 0, "중형주": 1, "소형주": 2}
    size.sort(key=lambda x: order.get(x["name"], 9))
    return sectors, size


def _df_rows(df, cols: dict) -> list[dict]:
    """pykrx 표 → [{index, <키>: 값}] — 열 이름은 **부분 일치**로 찾는다(라이브러리 판마다 열 이름이 다르다)."""
    out: list[dict] = []
    if df is None or getattr(df, "empty", True):
        return out
    found = {}
    for key, pats in cols.items():
        found[key] = next((c for c in df.columns if any(p in str(c) for p in pats)), None)
    for idx in df.index:
        row = {"index": str(idx)}
        for key, col in found.items():
            if col is None:
                row[key] = None
                continue
            try:
                row[key] = df.loc[idx, col]
            except Exception:                                   # noqa: BLE001
                row[key] = None
        out.append(row)
    return out


def kr_index_table(date: str) -> dict:
    """KRX 전체지수 등락률(코스피·코스닥 표) — 대표지수 스냅샷 + 업종 + 규모별. 시장당 1회 호출.

    pykrx `get_index_price_change(d, d)` 의 '시가' 는 **시작일 전 기준가(전일 종가)** 다 — 독스트링 예시의
    2021-01-01 코스피 시가 2,873.47 이 2020-12-30 종가와 같다. 그래서 같은 날 범위 = 전일 종가 대비 등락이다.
    """
    out = {"indices": {}, "sectors": {}, "size": {}, "why": ""}
    try:
        from pykrx import stock
    except Exception as exc:                                    # noqa: BLE001
        out["why"] = f"pykrx 를 불러오지 못했습니다({exc})"
        return out
    whys = []
    for mk in ("KOSPI", "KOSDAQ"):
        try:
            df = stock.get_index_price_change(date, date, mk)
        except Exception as exc:                                # noqa: BLE001
            whys.append(f"{mk} 지수표 조회 실패({type(exc).__name__})")
            continue
        rows = _df_rows(df, {"base": ("시가",), "close": ("종가",), "pct": ("등락률",),
                             "value": ("거래대금",), "volume": ("거래량",)})
        if not rows:
            whys.append(f"{mk} 지수표가 비었습니다(휴장일이거나 집계 전)")
            continue
        for r in rows:
            nm = r["index"].strip()
            if nm in ("코스피", "코스닥", "코스피 200", "코스피200"):
                key = {"코스피": "kospi", "코스닥": "kosdaq"}.get(nm, "kospi200")
                out["indices"][key] = {
                    "key": key, "name": "코스피200" if key == "kospi200" else nm,
                    "close": _num(r["close"]), "prev": _num(r["base"]), "pct": _num(r["pct"]),
                    "value_eok": (_num(r["value"]) or 0) / _EOK if _num(r["value"]) else None,
                    "volume": _num(r["volume"])}
        sec, size = split_sector_rows([{"name": r["index"], "pct": r["pct"]} for r in rows])
        out["sectors"][mk] = sec
        if size:
            out["size"][mk] = size
    for ix in out["indices"].values():
        if ix.get("close") is not None and ix.get("prev"):
            ix["chg"] = ix["close"] - ix["prev"]
    out["why"] = " · ".join(whys)
    return out


_KR_IDX_CODES = (("kospi", "1001"), ("kosdaq", "2001"), ("kospi200", "1028"))


def kr_index_ohlc(date: str, indices: dict) -> None:
    """대표지수 시가·고가·저가를 덧붙인다(지수당 1회). 실패한 지수는 그 칸만 비운다."""
    try:
        from pykrx import stock
    except Exception:                                           # noqa: BLE001
        return
    for key, code in _KR_IDX_CODES:
        ix = indices.get(key)
        if not ix:
            continue
        try:
            df = stock.get_index_ohlcv(date, date, code)
            rows = _df_rows(df, {"open": ("시가",), "high": ("고가",), "low": ("저가",)})
            if rows:
                for k in ("open", "high", "low"):
                    ix[k] = _num(rows[-1][k])
        except Exception as exc:                                # noqa: BLE001
            log.debug("daily_byte_board: index ohlc %s failed: %s", code, exc)


def kr_quotes(date: str) -> tuple[dict, str]:
    """전종목 하루 시세 {code: {name, market, close, pct, value_eok}} — 시장당 1회(KRX 전종목 등락률).

    같은 날 범위의 등락률 = 전일 종가 대비(위 `kr_index_table` 과 같은 KRX 규약)."""
    try:
        from pykrx import stock
    except Exception as exc:                                    # noqa: BLE001
        return {}, f"pykrx 를 불러오지 못했습니다({exc})"
    out: dict = {}
    whys = []
    for mk in ("KOSPI", "KOSDAQ"):
        try:
            df = stock.get_market_price_change(date, date, market=mk)
        except Exception as exc:                                # noqa: BLE001
            whys.append(f"{mk} 전종목 시세 조회 실패({type(exc).__name__})")
            continue
        rows = _df_rows(df, {"name": ("종목명",), "close": ("종가",), "pct": ("등락률",),
                             "value": ("거래대금",)})
        for r in rows:
            pct = _num(r["pct"])
            if pct is None:
                continue
            v = _num(r["value"])
            out[r["index"]] = {"name": str(r["name"] or r["index"]), "market": mk,
                               "close": _num(r["close"]), "pct": pct,
                               "value_eok": v / _EOK if v is not None else None}
    return out, " · ".join(whys)


def breadth_from_quotes(quotes: dict) -> dict:
    """시장별 상승·보합·하락·상한가·하한가 수(순수). 상·하한가 = ±29.5~30.5%(신규 상장 첫날 +44% 는 빼려고)."""
    out: dict = {}
    for q in quotes.values():
        b = out.setdefault(q.get("market") or "?", {"up": 0, "flat": 0, "down": 0,
                                                     "upper": 0, "lower": 0, "n": 0})
        p = _num(q.get("pct"))
        if p is None:
            continue
        b["n"] += 1
        if p > 0:
            b["up"] += 1
        elif p < 0:
            b["down"] += 1
        else:
            b["flat"] += 1
        if 29.5 <= p <= 30.5:
            b["upper"] += 1
        elif -30.5 <= p <= -29.5:
            b["lower"] += 1
    return out


def _qrow(code: str, quotes: dict, **extra) -> dict:
    q = quotes.get(code) or {}
    return {"code": code, "name": q.get("name") or extra.pop("name", code),
            "close": q.get("close"), "pct": q.get("pct"), "value_eok": q.get("value_eok"),
            "market": q.get("market"), **extra}


def movers_from_quotes(quotes: dict, n: int = 20) -> dict:
    """등락 상·하위와 거래대금 상위(순수). 거래대금 0(거래정지)은 등락 순위에서 뺀다."""
    live = [(c, q) for c, q in quotes.items()
            if _num(q.get("pct")) is not None and (_num(q.get("value_eok")) or 0) > 0]
    gain = sorted(live, key=lambda cq: cq[1]["pct"], reverse=True)[:n]
    lose = sorted(live, key=lambda cq: cq[1]["pct"])[:n]
    by_val = sorted(live, key=lambda cq: cq[1].get("value_eok") or 0, reverse=True)[:12]
    total = {}
    for _c, q in live:
        total[q.get("market")] = total.get(q.get("market"), 0.0) + (q.get("value_eok") or 0)
    return {"gainers": [_qrow(c, quotes) for c, _ in gain],
            "losers": [_qrow(c, quotes) for c, _ in lose],
            "value_top": [_qrow(c, quotes) for c, _ in by_val],
            "value_total": total}


def mcap_top(mcap_eok: dict, quotes: dict, flows_today: dict, n: int = 24) -> list:
    """시가총액 상위 n — 시세·외국인/기관 당일 순매수를 붙인다(순수)."""
    fg = (flows_today.get("외국인") or {}).get("_raw") or {}
    ins = (flows_today.get("기관합계") or {}).get("_raw") or {}
    out = []
    for code, mc in sorted(mcap_eok.items(), key=lambda kv: kv[1] or 0, reverse=True)[:n]:
        out.append(_qrow(code, quotes, mcap_eok=mc,
                         fgn=(fg.get(code) or {}).get("net"),
                         inst=(ins.get(code) or {}).get("net"),
                         name=(fg.get(code) or ins.get(code) or {}).get("name") or code))
    return out


def flow_lists(flows_today: dict, quotes: dict, n: int = 10) -> dict:
    """외국인·기관 당일 순매수/순매도 상위 — 이미 받은 per-stock 수급에서(추가 호출 0)."""
    out = {}
    for inv in ("외국인", "기관합계"):
        td = flows_today.get(inv) or {}
        out[inv] = {
            "buy": [_qrow(t, quotes, net=net, name=nm) for t, nm, net in (td.get("top_buy") or [])[:n]],
            "sell": [_qrow(t, quotes, net=net, name=nm) for t, nm, net in (td.get("top_sell") or [])[:n]],
        }
    return out


def investors_by_market(date: str) -> tuple[dict, str]:
    """시장별 투자주체 순매수(억원) — 코스피·코스닥을 **따로**(옛 Daily Byte 는 합산만 실었다)."""
    try:
        from pykrx import stock
    except Exception as exc:                                    # noqa: BLE001
        return {}, f"pykrx 를 불러오지 못했습니다({exc})"
    want = ("개인", "외국인", "기관합계", "금융투자", "보험", "투신", "사모", "은행", "기타금융",
            "연기금", "기타법인")
    out: dict = {}
    whys = []
    for mk in ("KOSPI", "KOSDAQ"):
        try:
            df = stock.get_market_trading_value_by_investor(date, date, mk)
        except Exception as exc:                                # noqa: BLE001
            whys.append(f"{mk} 투자자별 조회 실패({type(exc).__name__})")
            continue
        rows = _df_rows(df, {"net": ("순매수",)})
        m = {}
        for r in rows:
            label = r["index"].strip()
            v = _num(r["net"])
            if v is None:
                continue
            key = next((w for w in want if w == label or (w in label and w != "기관합계")), None)
            if label.startswith("기관"):
                key = "기관합계"
            if label.startswith("외국인") and "기타" not in label:
                key = "외국인"
            if key and key not in m:
                m[key] = v / _EOK
        if m:
            out[mk] = m
    return out, " · ".join(whys)


def macro_rows(keys: tuple) -> tuple[list, str]:
    """매크로 스냅샷(홈 화면과 같은 캐시 · 30초)에서 원하는 카드만 — 값·직전 대비·기준시각."""
    try:
        from bot.macro_snapshot import fetch_macro_snapshot
        snap = fetch_macro_snapshot() or {}
    except Exception as exc:                                    # noqa: BLE001
        return [], f"매크로 스냅샷을 읽지 못했습니다({type(exc).__name__})"
    pool = {r.get("key"): r for r in (snap.get("domestic") or []) + (snap.get("global") or [])
            if isinstance(r, dict)}
    out = []
    for k in keys:
        r = pool.get(k)
        if not r or _num(r.get("value")) is None:
            continue
        out.append({"key": k, "label": r.get("label") or k, "unit": r.get("unit") or "",
                    "value": _num(r.get("value")), "change": _num(r.get("change")),
                    "change_pct": _num(r.get("change_pct")),
                    "decimals": int(r.get("decimals") or 2),
                    "pct_style": bool(r.get("pct_style")), "asof": str(r.get("asof") or "")})
    missing = [k for k in keys if k not in {r["key"] for r in out}]
    return out, (f"값이 없는 카드 {len(missing)}개: {', '.join(missing)}" if missing else "")


def upcoming_calendar(today: str, days: int = 10) -> tuple[list, str]:
    """경제 캘린더(FRED 발표 일정 · 메가테크 실적)에서 오늘~N일 — 확인된 일정만 싣는다(지어내지 않는다)."""
    try:
        from bot.econ_calendar import _load_econ_calendar
        data = _load_econ_calendar(today)
    except Exception as exc:                                    # noqa: BLE001
        return [], f"경제 캘린더를 읽지 못했습니다({type(exc).__name__})"
    end = (_date.fromisoformat(today) + timedelta(days=days)).isoformat()
    out = []
    for e in data.get("events") or []:
        nx = str(e.get("next") or "")
        if today <= nx <= end:
            out.append({"date": nx, "label": str(e.get("label") or e.get("key") or ""), "src": "FRED 발표 일정"})
    for e in data.get("megatech_earnings") or []:
        d = str(e.get("date") or "")
        if today <= d <= end:
            out.append({"date": d, "label": f"{e.get('symbol', '')} 실적 발표", "src": "Finnhub 실적 일정"})
    out.sort(key=lambda x: (x["date"], x["label"]))
    return out[:14], ""


def _themes_kr(quotes: dict) -> tuple[list, str]:
    try:
        from bot.naver_sector_client import fetch_themes
        th = fetch_themes() or {}
    except Exception as exc:                                    # noqa: BLE001
        return [], f"테마를 읽지 못했습니다({type(exc).__name__})"
    rows = [t for t in th.get("themes") or [] if _num(t.get("pct")) is not None]
    if not rows:
        return [], str(th.get("reason") or "네이버 테마가 비었습니다")
    rows.sort(key=lambda t: t["pct"], reverse=True)
    pick = rows[:12] + [t for t in rows[-8:] if t not in rows[:12]]
    out = []
    for t in pick:
        leaders = []
        for ld in t.get("leaders") or []:
            q = quotes.get(str(ld.get("code") or "")) or {}
            leaders.append({"name": ld.get("name") or q.get("name") or "", "code": ld.get("code"),
                            "pct": q.get("pct")})
        out.append({"name": t.get("name"), "pct": t["pct"], "leaders": leaders})
    return out, ("저장분(네이버 테마 수집 실패)" if th.get("stale") else "")


KR_MACRO_KEYS = ("usdkrw", "kr_3y", "kr_10y", "kr_rate", "dxy", "us_10y", "wti", "brent", "gold",
                 "sp500", "nasdaq", "sox", "vix")


def collect_kr_board(flow: dict, date: str) -> dict:
    """옛 Daily Byte 수급 dict(`collect_flow_data`)에 시황판 데이터를 더한다 — 섹션마다 실패는 사유로."""
    iso = f"{date[:4]}-{date[4:6]}-{date[6:8]}"
    b: dict = {"ver": BOARD_VER, "market": "kr", "session_date": iso,
               "generated": datetime.now(_KST).strftime("%Y-%m-%d %H:%M"), "notes": {}}

    def note(sec: str, why: str):
        if why:
            b["notes"][sec] = why

    it = kr_index_table(date)
    kr_index_ohlc(date, it["indices"])
    b["indices"] = [it["indices"][k] for k in ("kospi", "kosdaq", "kospi200") if k in it["indices"]]
    b["sectors"], b["size"] = it["sectors"], it["size"]
    note("지수·업종", it["why"])
    quotes, why = kr_quotes(date)
    note("종목 시세", why)
    b["breadth"] = breadth_from_quotes(quotes)
    mv = movers_from_quotes(quotes)
    b["gainers"], b["losers"], b["value_top"], b["value_total"] = (
        mv["gainers"], mv["losers"], mv["value_top"], mv["value_total"])
    inv, why = investors_by_market(date)
    b["investors"] = inv
    note("투자자별 순매수", why)
    b["flows"] = flow_lists(flow.get("today") or {}, quotes)
    if not (flow.get("today") or {}).get("외국인"):
        note("외국인·기관 상위", "종목별 순매수 표를 받지 못했습니다")
    b["mcap_top"] = mcap_top(flow.get("mcap_eok") or {}, quotes, flow.get("today") or {})
    if not b["mcap_top"]:
        note("시가총액 상위", "시가총액 표를 받지 못했습니다")
    b["themes"], why = _themes_kr(quotes)
    note("테마", why)
    b["macro"], why = macro_rows(KR_MACRO_KEYS)
    note("환율·금리·원자재", why)
    b["calendar"], why = upcoming_calendar(iso)
    note("일정", why)
    try:
        from bot.fsc_client import market_liquidity_line
        b["liquidity"] = market_liquidity_line() or ""
    except Exception:                                           # noqa: BLE001
        b["liquidity"] = ""
    b["breadth_flow"] = flow.get("breadth") or {}
    return b


# ════════════════════════════════════════════════════════════════════════════════
# 미국 — 수집
# ════════════════════════════════════════════════════════════════════════════════
US_SECTOR_KR = {"Technology": "기술", "Healthcare": "헬스케어", "Financials": "금융",
                "Consumer Discretionary": "경기소비재", "Consumer Staples": "필수소비재",
                "Industrials": "산업재", "Energy": "에너지", "Utilities": "유틸리티",
                "Materials": "소재", "Real Estate": "부동산", "Communication": "커뮤니케이션"}
US_INDEX_KR = {"S&P 500": ("S&P 500", "SPX"), "NASDAQ": ("나스닥 종합", "IXIC"),
               "Dow Jones": ("다우존스", "DJIA"), "Russell 2000": ("러셀 2000", "RUT"),
               "PHLX Semiconductor": ("필라델피아 반도체", "SOX"), "VIX": ("VIX", "VIX")}
US_MACRO_KEYS = ("us_10y", "us_2y", "us_10y2y", "dxy", "wti", "brent", "gold", "silver", "copper",
                 "btc", "eth", "usdkrw")


def us_session_date(today_kst: _date | None = None) -> str:
    """미국 정규장 날짜 — 야후 S&P 500 일봉의 마지막 날짜(원천이 아는 사실, #86). 못 읽으면 KST 어제 이전 평일.

    옛 카드는 한국 실행 날짜(12/23)를 제목에 써서 12/22 장 마감 브리프가 '12월 23일 미국 증시' 로 보였다."""
    try:
        import yfinance as yf
        h = yf.Ticker("^GSPC").history(period="5d")
        if h is not None and len(h):
            return h.index[-1].date().isoformat()
    except Exception as exc:                                    # noqa: BLE001
        log.debug("daily_byte_board: us session date via yf failed: %s", exc)
    d = (today_kst or datetime.now(_KST).date()) - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def collect_us_board(data: dict, session_date: str) -> dict:
    """옛 미국 Daily Byte 데이터(`collect_us_data`)를 시황판 모양으로 — 추가 호출은 매크로·캘린더뿐."""
    b: dict = {"ver": BOARD_VER, "market": "us", "session_date": session_date,
               "generated": datetime.now(_KST).strftime("%Y-%m-%d %H:%M"), "notes": {}}
    idx = []
    for name, s in (data.get("indices") or {}).items():
        kr, sym = US_INDEX_KR.get(name, (name, name))
        p, prev = _num(s.get("price")), _num(s.get("prev"))
        idx.append({"key": sym, "name": kr, "sym": sym, "close": p, "prev": prev,
                    "chg": (p - prev) if p is not None and prev else None, "pct": _num(s.get("chg"))})
    b["indices"] = idx
    if not idx:
        b["notes"]["지수"] = "지수 시세를 받지 못했습니다"
    b["sectors"] = sorted(
        [{"name": US_SECTOR_KR.get(n, n), "etf": n, "pct": _num(s.get("chg"))}
         for n, s in (data.get("sectors") or {}).items() if _num(s.get("chg")) is not None],
        key=lambda x: x["pct"], reverse=True)
    if not b["sectors"]:
        b["notes"]["섹터"] = "섹터 ETF 시세를 받지 못했습니다"
    mv = data.get("movers") or {}
    b["breadth"] = ({"n": mv.get("n"), "up_pct": mv.get("breadth_pct"), "avg": mv.get("avg_chg")}
                    if mv.get("n") else {})
    if not mv.get("n"):
        b["notes"]["S&P 500 종목"] = "S&P 500 전 종목 일봉을 받지 못해 종목 순위가 비었습니다"

    def _m(r):
        return {"code": r.get("ticker"), "name": r.get("name") or r.get("ticker"),
                "pct": _num(r.get("chg")), "dollar_m": _num(r.get("dollar_m")),
                "mcap_b": _num(r.get("mcap_b")), "surge": _num(r.get("surge"))}
    for k in ("gainers", "losers", "by_dollar", "surges"):
        b[k] = [_m(r) for r in mv.get(k) or []]
    try:
        from bot.us_market_daily import _MAG7
    except Exception:                                           # noqa: BLE001
        _MAG7 = {}
    b["mag7"] = [{"code": t, "name": _MAG7.get(t, t), "close": _num(s.get("price")),
                  "pct": _num(s.get("chg"))} for t, s in (data.get("mag7") or {}).items()]
    hl = data.get("highlow") or {}
    b["highlow"] = {"high": hl.get("count_high"), "low": hl.get("count_low")} if hl else {}
    b["macro"], why = macro_rows(US_MACRO_KEYS)
    if why:
        b["notes"]["금리·달러·원자재"] = why
    b["calendar"], why = upcoming_calendar(datetime.now(_KST).date().isoformat())
    if why:
        b["notes"]["일정"] = why
    return b


# ════════════════════════════════════════════════════════════════════════════════
# AI 프롬프트 · 응답 해석
# ════════════════════════════════════════════════════════════════════════════════
def board_codes(board: dict) -> dict:
    """AI 가 사유를 붙여도 되는 종목 {code: name} — 화면에 실리는 목록 전부(순수)."""
    out = {}
    for k in ("gainers", "losers", "mcap_top", "value_top", "mag7", "by_dollar", "surges"):
        for r in board.get(k) or []:
            if r.get("code"):
                out[str(r["code"])] = str(r.get("name") or r["code"])
    for inv in (board.get("flows") or {}).values():
        for side in ("buy", "sell"):
            for r in inv.get(side) or []:
                if r.get("code"):
                    out[str(r["code"])] = str(r.get("name") or r["code"])
    return out


def board_prompt_block(board: dict) -> str:
    """시황판 데이터를 AI 에 넘길 텍스트로 — 옛 데이터 블록 **뒤에** 붙는다(수치는 그대로 인용하게)."""
    L = ["\n=== 시황판 데이터(Python 산출 · 그대로 인용) ==="]
    for ix in board.get("indices") or []:
        L.append(f"  {ix.get('name')}: {fmt_num(ix.get('close'))} ({fmt_signed(ix.get('chg'))}, "
                 f"{fmt_signed(ix.get('pct'), 2, '%')})"
                 + (f" · 고가 {fmt_num(ix['high'])} · 저가 {fmt_num(ix['low'])}" if ix.get("high") else "")
                 + (f" · 거래대금 {fmt_eok(ix['value_eok'])}" if ix.get("value_eok") else ""))
    for mk, bd in (board.get("breadth") or {}).items():
        if isinstance(bd, dict) and bd.get("n"):
            L.append(f"  {mk} 상승 {bd['up']} · 보합 {bd['flat']} · 하락 {bd['down']} · 상한가 {bd['upper']} · 하한가 {bd['lower']}")
    if board.get("market") == "us" and board.get("breadth"):
        bd = board["breadth"]
        L.append(f"  S&P 500 상승 종목 비율 {bd.get('up_pct')}% ({bd.get('n')}종목) · 평균 {fmt_signed(bd.get('avg'), 2, '%')}")
    for mk, inv in (board.get("investors") or {}).items():
        L.append(f"  {mk} 투자자별 순매수(억원): " + ", ".join(f"{k} {fmt_signed(v, 0)}" for k, v in inv.items()))
    secs = board.get("sectors")
    if isinstance(secs, dict):
        for mk, rows in secs.items():
            L.append(f"  {mk} 업종: " + ", ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in rows))
        for mk, rows in (board.get("size") or {}).items():
            L.append(f"  {mk} 규모별: " + ", ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in rows))
    elif secs:
        L.append("  섹터 ETF: " + ", ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in secs))
    if board.get("themes"):
        L.append("  테마(네이버): " + ", ".join(f"{t['name']} {fmt_signed(t['pct'], 2, '%')}" for t in board["themes"]))
    for k, title in (("gainers", "상승 상위"), ("losers", "하락 상위"), ("value_top", "거래대금 상위")):
        rows = board.get(k) or []
        if rows:
            L.append(f"  {title}: " + ", ".join(
                f"{r['name']}({r['code']}) {fmt_signed(r.get('pct'), 2, '%')}" for r in rows))
    for m in board.get("macro") or []:
        L.append(f"  {m['label']}: {fmt_num(m['value'], m['decimals'])}{m['unit']}")
    if board.get("calendar"):
        L.append("  확인된 일정: " + ", ".join(f"{c['date']} {c['label']}" for c in board["calendar"]))
    codes = board_codes(board)
    L.append("  [사유를 붙일 수 있는 종목 코드] " + ", ".join(f"{c}={n}" for c, n in list(codes.items())[:120]))
    return "\n".join(L)


AI_JSON_RULES = """
---
출력 형식(반드시 지킬 것): **JSON 하나만** 출력한다(앞뒤 설명·코드펜스 금지). 키:
{{"headline": "오늘 시장을 한 문장으로(굵게 보일 리드, 90자 이내)",
  "summary": "한 줄 정리 문단 — 지수·수급·업종·특징 종목을 4~7문장으로. 수치는 위 데이터 그대로",
  "drivers": [{{"title": "핵심 드라이버 제목(수치 포함, 70자 이내)", "body": "2~5문장 근거·맥락"}}],
  "stock_notes": {{"<위 목록의 종목 코드>": "그 종목이 움직인 이유 한 줄(확인된 것만, 60자 이내)"}}}}
규칙:
1. 수치는 위 데이터를 글자 그대로 — 재계산·반올림·창작 금지. 위에 없는 수치를 지어내지 말 것.
2. drivers 는 6~12개, 중요한 순서. 뉴스·공시·정책 맥락은 web search 로 확인한 것만, 출처 날짜는 {date} 이하.
3. stock_notes 의 키는 **[사유를 붙일 수 있는 종목 코드] 목록에 있는 코드만**. 이유를 확인 못 한 종목은 넣지 말 것.
4. 투자 권유·목표가·매수/매도 추천 표현 금지. 면책 문구는 넣지 말 것(페이지가 따로 적는다).
5. HTML·마크다운(**, #, ---) 금지 — 일반 텍스트.
"""


def _strip_fence(raw: str) -> str:
    s = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    if m:
        return m.group(1)
    i, j = s.find("{"), s.rfind("}")
    return s[i:j + 1] if i >= 0 and j > i else s


def _clean_text(s, limit: int) -> str:
    s = re.sub(r"<[^>]+>", "", str(s or ""))
    s = re.sub(r"\*\*|__|`|^#+\s*", "", s, flags=re.M).strip()
    return s[:limit].rstrip()


def parse_ai(raw: str, allowed_codes: dict, *, session_date: str = "") -> dict | None:
    """AI 답(JSON) → {headline, summary, drivers, stock_notes}. 못 읽으면 None(호출부가 옛 글 형식으로 둔다).

    · 미래 날짜 인용·없는 날짜는 기존 가드(`screener._strip_*`)로 지운다 — 옛 브리프와 같은 방어.
    · stock_notes 는 넘긴 코드만 남긴다(지어낸 종목 차단)."""
    try:
        obj = json.loads(_strip_fence(raw))
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None

    def guard(s: str) -> str:
        if not session_date:
            return s
        try:
            from bot.screener import _strip_future_dated_citations, _strip_invalid_dates
            s, _ = _strip_future_dated_citations(s, session_date)
            s, _ = _strip_invalid_dates(s)
        except Exception:                                       # noqa: BLE001
            pass
        return s.strip()

    out = {"headline": guard(_clean_text(obj.get("headline"), 160)),
           "summary": guard(_clean_text(obj.get("summary"), 1600)),
           "drivers": [], "stock_notes": {}}
    for d in obj.get("drivers") or []:
        if isinstance(d, dict) and str(d.get("title") or "").strip():
            out["drivers"].append({"title": guard(_clean_text(d.get("title"), 140)),
                                   "body": guard(_clean_text(d.get("body"), 900))})
    out["drivers"] = out["drivers"][:14]
    notes = obj.get("stock_notes") or {}
    if isinstance(notes, dict):
        for c, v in notes.items():
            c = str(c).strip().upper() if not str(c).strip().isdigit() else str(c).strip()
            if c in allowed_codes and str(v or "").strip():
                out["stock_notes"][c] = guard(_clean_text(v, 120))
    if not out["summary"] and not out["drivers"]:
        return None
    return out


def telegram_text(market: str, board: dict, ai: dict) -> str:
    """텔레그램 본문(HTML) — 리드 + 한 줄 정리 + 핵심 드라이버 + 시황판 링크. 아카이브 본문으로도 쓴다."""
    e = _html.escape
    parts = []
    if ai.get("headline"):
        parts.append(f"<b>{e(ai['headline'])}</b>")
    if ai.get("summary"):
        parts.append(e(ai["summary"]))
    if ai.get("drivers"):
        parts.append("📌 <b>핵심 드라이버</b>")
        parts.append("\n".join(f"{i}. <b>{e(d['title'])}</b> — {e(d['body'])}"
                               for i, d in enumerate(ai["drivers"], 1)))
    parts.append(f'📊 <a href="{e(board_url(market, board.get("session_date", "")))}">시황판 전체 보기</a>')
    return "\n\n".join(parts)


# ════════════════════════════════════════════════════════════════════════════════
# 렌더
# ════════════════════════════════════════════════════════════════════════════════
BOARD_CSS = """<style>
.db-wrap{max-width:1100px;margin:0 auto;padding:20px 16px 40px}
.db-hero{background:#11151c;color:#e6e8ec;border-radius:14px;padding:22px 24px;margin:10px 0 14px}
.db-hero-top{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:12px;letter-spacing:.12em;color:#8b93a1}
.db-hero-badge{border:1px solid #3a4150;border-radius:6px;padding:3px 9px;letter-spacing:.04em}
.db-hero-grid{display:grid;grid-template-columns:2fr 1fr 1fr;gap:18px;margin-top:10px}
.db-hero-label{font-size:13px;color:#a3abb8}
.db-hero-big{font-size:52px;font-weight:700;line-height:1.1;font-variant-numeric:tabular-nums}
.db-hero-mid{font-size:26px;font-weight:700;font-variant-numeric:tabular-nums}
.db-hero-sub{font-size:12.5px;color:#a3abb8;margin-top:4px;line-height:1.5}
.db-hero .up,.db-hero .db-up{color:#34d399}.db-hero .down,.db-hero .db-down{color:#f87171}.db-hero .flat,.db-hero .db-flat{color:#a3abb8}
.db-strip{display:flex;flex-wrap:wrap;gap:0;border-top:1px solid #2a303c;margin-top:16px;padding-top:10px;font-size:12.5px}
.db-strip span{padding:4px 14px 4px 0;margin-right:14px;border-right:1px solid #2a303c}
.db-sec{display:flex;justify-content:space-between;align-items:baseline;margin:22px 0 8px;font-weight:700;color:var(--accent);letter-spacing:.06em}
.db-sec small{font-weight:400;color:var(--muted);letter-spacing:0;font-size:12px}
.db-card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
.db-lead{font-size:15px;line-height:1.75}
.db-lead b{font-weight:700}
.db-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.db-three{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.db-kicker{font-size:12px;color:var(--muted);margin-bottom:6px}
.db-idx-name{display:flex;justify-content:space-between;font-weight:700}
.db-idx-name small{color:var(--muted);font-weight:400;font-size:11px}
.db-idx-val{font-size:28px;font-weight:700;margin-top:6px;font-variant-numeric:tabular-nums}
.db-idx-chg{font-size:14px;margin-bottom:8px;font-variant-numeric:tabular-nums}
.db-idx-meta{font-size:12px;color:var(--muted);border-top:1px dashed var(--border);padding-top:8px;line-height:1.6}
.db-rows{display:flex;flex-direction:column}
.db-row{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-bottom:1px solid var(--border)}
.db-row:last-child{border-bottom:none}
.db-row-main{min-width:0}
.db-row-title{font-weight:600}
.db-row-title small{color:var(--muted);font-weight:400;font-size:11px;margin-left:4px}
.db-row-sub{font-size:12px;color:var(--muted);margin-top:2px;line-height:1.5}
.db-row-val{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.db-row-val div:first-child{font-weight:600}
.db-bar-line{display:flex;align-items:center;gap:10px;margin:6px 0}
.db-bar-label{width:70px;font-weight:600;font-size:13px}
.db-bar-track{flex:1;height:18px;background:var(--surface-tint);border-radius:4px;position:relative;overflow:hidden}
.db-bar-fill{position:absolute;top:0;bottom:0}
.db-bar-num{width:90px;text-align:right;font-size:13px;font-variant-numeric:tabular-nums}
.db-temp{height:12px;border-radius:6px;overflow:hidden;display:flex;margin-top:6px}
.db-temp-up{background:var(--pos)}.db-temp-flat{background:var(--neu)}.db-temp-down{background:var(--neg)}
.db-heat{display:grid;grid-template-columns:repeat(auto-fill,minmax(124px,1fr));gap:6px}
.db-heat-cell{border-radius:6px;padding:9px 10px;font-size:13.5px;font-weight:600;color:var(--text)}
.db-heat-cell b{display:block;font-size:17px;font-weight:700;margin-top:3px;font-variant-numeric:tabular-nums}
.db-tbl{width:100%;border-collapse:collapse;font-size:13px}
.db-tbl th{text-align:right;color:var(--muted);font-weight:500;border-bottom:2px solid var(--border);padding:6px}
.db-tbl th:first-child,.db-tbl td:first-child{text-align:left}
.db-tbl td{text-align:right;border-bottom:1px solid var(--border);padding:7px 6px;font-variant-numeric:tabular-nums}
.db-drv{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid var(--border)}
.db-drv:last-child{border-bottom:none}
.db-drv-no{color:var(--accent);font-weight:700;font-variant-numeric:tabular-nums;min-width:22px}
.db-drv-body{line-height:1.7;font-size:14px}
.db-cal{display:flex;gap:14px;padding:9px 0;border-bottom:1px solid var(--border);font-size:13.5px}
.db-cal:last-child{border-bottom:none}
.db-cal-d{color:var(--accent);min-width:72px;font-variant-numeric:tabular-nums}
.db-note{font-size:11.5px;color:var(--muted);line-height:1.6;margin-top:6px}
.db-why{font-size:12.5px;color:var(--muted);padding:8px 0}
.db-foot{font-size:11.5px;color:var(--muted);line-height:1.7;margin-top:24px;border-top:1px solid var(--border);padding-top:12px}
.db-up{color:var(--pos)}.db-down{color:var(--neg)}.db-flat{color:var(--muted)}
@media (max-width:760px){.db-hero-grid,.db-two,.db-three{grid-template-columns:1fr}.db-hero-big{font-size:40px}}
</style>"""


def _e(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def _pct_span(v, d: int = 2) -> str:
    return f'<span class="db-{_dir(v)}">{_e(fmt_signed(v, d, "%"))}</span>'


def _heat_bg(pct) -> str:
    """등락 크기 → 배경색(±4% 에서 최대). 글로벌 관습(상승 초록·하락 빨강, DESIGN.md).
    글씨는 테마 글자색(`--text`)이라 농도 상한 0.5 는 두 테마 모두 명암비 4.5 를 넘게 잡은 값이다(회귀가 잰다)."""
    p = _num(pct) or 0.0
    a = min(abs(p) / 4.0, 1.0) * 0.38 + 0.12
    return f"rgba(16,185,129,{a:.2f})" if p > 0 else (f"rgba(240,77,77,{a:.2f})" if p < 0 else "rgba(138,143,152,.25)")


def _why(board: dict, sec: str, empty: str) -> str:
    """섹션이 비었을 때의 사유 — 수집 기록이 있으면 그것, 없으면 기본 문구(#43)."""
    return f'<div class="db-why">{_e((board.get("notes") or {}).get(sec) or empty)}</div>'


def _sec(title: str, right: str = "") -> str:
    return f'<div class="db-sec"><span>{_e(title)}</span><small>{_e(right)}</small></div>'


def _stock_rows(rows: list, notes: dict, *, value_fmt=None, extra=None, limit: int = 30) -> str:
    out = []
    for r in rows[:limit]:
        sub = []
        if extra:
            x = extra(r)
            if x:
                sub.append(x)
        if notes.get(str(r.get("code"))):
            sub.append(notes[str(r.get("code"))])
        val = value_fmt(r) if value_fmt else (fmt_num(r.get("close"), 0) if r.get("close") is not None else "")
        out.append(
            '<div class="db-row"><div class="db-row-main">'
            f'<div class="db-row-title">{_e(r.get("name"))}<small>{_e(r.get("code"))}</small></div>'
            + (f'<div class="db-row-sub">{_e(" · ".join(sub))}</div>' if sub else "")
            + '</div><div class="db-row-val">'
            f'<div>{_e(val)}</div><div>{_arrow(r.get("pct"))} {_pct_span(r.get("pct"))}</div>'
            '</div></div>')
    return "".join(out)


def _bar_rows(items: list, unit: str = "") -> str:
    """0선 기준 좌(음)·우(양) 막대 — [(label, value)]."""
    vals = [abs(_num(v) or 0) for _, v in items] or [1]
    mx = max(vals) or 1
    out = []
    for label, v in items:
        n = _num(v) or 0
        w = abs(n) / mx * 50
        side = (f"left:50%;width:{w:.1f}%;background:var(--pos)" if n >= 0
                else f"left:{50 - w:.1f}%;width:{w:.1f}%;background:var(--neg)")
        out.append(f'<div class="db-bar-line"><div class="db-bar-label">{_e(label)}</div>'
                   f'<div class="db-bar-track"><div class="db-bar-fill" style="{side}"></div></div>'
                   f'<div class="db-bar-num db-{_dir(n)}">{_e(fmt_signed(n, 0 if unit == "억" else 2, unit))}</div></div>')
    return "".join(out)


def _size_line(rows) -> str:
    return " · ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in rows or [])


def _macro_html(rows: list) -> str:
    out = []
    for m in rows:
        if m.get("pct_style") and m.get("change_pct") is not None:
            ch = fmt_signed(m["change_pct"], 2, "%")
            dv = m["change_pct"]
        else:
            ch = fmt_signed(m.get("change"), m.get("decimals", 2))
            dv = m.get("change")
        unit = m.get("unit") or ""
        val = (f"{unit}{fmt_num(m['value'], m['decimals'])}" if unit in ("$", "₩")
               else f"{fmt_num(m['value'], m['decimals'])}{unit}")
        out.append('<div class="db-row"><div class="db-row-main">'
                   f'<div class="db-row-title">{_e(m["label"])}</div>'
                   f'<div class="db-row-sub">{_e(m.get("asof") or "")}</div></div>'
                   f'<div class="db-row-val"><div>{_e(val)}</div>'
                   f'<div class="db-{_dir(dv)}">{_e(ch)}</div></div></div>')
    return "".join(out)


def _drivers_html(ai: dict) -> str:
    return "".join(
        f'<div class="db-drv"><div class="db-drv-no">{i:02d}</div><div class="db-drv-body">'
        f'<b>{_e(d["title"])}</b> — {_e(d["body"])}</div></div>'
        for i, d in enumerate(ai.get("drivers") or [], 1))


def _calendar_html(rows: list) -> str:
    return "".join(f'<div class="db-cal"><div class="db-cal-d">{_e(c["date"][5:].replace("-", "/"))}</div>'
                   f'<div>{_e(c["label"])}<div class="db-row-sub">{_e(c.get("src") or "")}</div></div></div>'
                   for c in rows)


def _page(title: str, body: str) -> str:
    from bot.dashboard import _SCREENER_CSS
    head = _SCREENER_CSS.replace("<title>Screener — Archive</title>", f"<title>{_e(title)}</title>", 1)
    nav = ('<div class="nav"><a href="../market.html">🌍 홈</a> · <a href="../index.html">🦉 종목분석</a> · '
           '<a href="../daily_byte.html">📰 Daily Byte</a> · <a href="../daily_inst.html">🏦 Daily 기관매수</a></div>')
    return head + BOARD_CSS + f'<div class="db-wrap">{nav}{body}</div></body></html>'


def _footer(board: dict, sources: str) -> str:
    notes = board.get("notes") or {}
    miss = "".join(f"<div>· {_e(k)}: {_e(v)}</div>" for k, v in notes.items())
    return ('<div class="db-foot">'
            f'<div><b>기준 시각</b> — {_e(board.get("session_date"))} 정규장 마감 데이터 · 생성 {_e(board.get("generated"))} KST. '
            '숫자 칸은 원천에서 Python 이 그대로 옮긴 값이고, 한 줄 정리·핵심 드라이버·종목 사유만 AI(웹 검색 확인)가 썼습니다.</div>'
            f'<div><b>출처</b> — {_e(sources)}</div>'
            + (f'<div><b>비어 있는 칸의 사유</b>{miss}</div>' if miss else "")
            + '<div><b>투자 권유가 아닙니다.</b> 공개된 시세·기사를 정리한 참고 자료이며, 판단과 책임은 투자자 본인에게 있습니다.</div>'
            '</div>')


def _kr_date_label(iso: str) -> str:
    try:
        d = _date.fromisoformat(iso)
        return f"{d:%Y.%m.%d}({'월화수목금토일'[d.weekday()]})"
    except ValueError:
        return iso


def render_kr(board: dict, ai: dict | None) -> str:
    ai = ai or {}
    notes = ai.get("stock_notes") or {}
    ix = {i.get("key"): i for i in board.get("indices") or []}
    kospi, kosdaq = ix.get("kospi") or {}, ix.get("kosdaq") or {}
    macro = {m["key"]: m for m in board.get("macro") or []}
    usd = macro.get("usdkrw") or {}
    dl = _kr_date_label(board.get("session_date", ""))
    br = board.get("breadth") or {}
    bk = br.get("KOSPI") or {}
    P = []
    # ── 히어로 ──
    strip = []
    for k in ("kospi", "kosdaq", "kospi200"):
        i = ix.get(k)
        if i:
            strip.append(f'<span>{_e(i["name"])} {_e(fmt_num(i.get("close")))} {_pct_span(i.get("pct"))}</span>')
    for k in ("usdkrw", "kr_3y", "kr_10y", "wti", "sp500", "nasdaq", "sox"):
        m = macro.get(k)
        if m:
            ch = m.get("change_pct") if m.get("pct_style") else None
            strip.append(f'<span>{_e(m["label"])} {_e(fmt_num(m["value"], m["decimals"]))}'
                         + (f' {_pct_span(ch)}' if ch is not None else "") + '</span>')
    meta = []
    if kospi.get("prev") is not None:
        meta.append(f"전일 종가 {fmt_num(kospi['prev'])}")
    if kospi.get("open") is not None:
        meta.append(f"시가 {fmt_num(kospi['open'])} · 고가 {fmt_num(kospi.get('high'))} · 저가 {fmt_num(kospi.get('low'))}")
    if kospi.get("value_eok"):
        meta.append(f"거래대금 {fmt_eok(kospi['value_eok'])}")
    if bk.get("n"):
        meta.append(f"상승 {bk['up']} / 하락 {bk['down']} · 상한가 {bk['upper']}")
    P.append(
        '<div class="db-hero"><div class="db-hero-top"><span>KOSPI · KOSDAQ · KRW / 시황판</span>'
        '<span class="db-hero-badge">● 정규장 마감 · 15:30 KST</span></div>'
        '<div class="db-hero-grid"><div>'
        f'<div class="db-hero-label">코스피 (KOSPI) · {_e(dl)} 장 마감</div>'
        f'<div class="db-hero-big {_dir(kospi.get("pct"))}">{_e(fmt_num(kospi.get("close")))}</div>'
        f'<div class="{_dir(kospi.get("pct"))}">{_arrow(kospi.get("pct"))} {_e(fmt_signed(kospi.get("chg")))} ({_e(fmt_signed(kospi.get("pct"), 2, "%"))})</div>'
        f'<div class="db-hero-sub">{_e(" · ".join(meta))}</div></div>'
        f'<div><div class="db-hero-label">코스닥</div><div class="db-hero-mid {_dir(kosdaq.get("pct"))}">{_e(fmt_num(kosdaq.get("close")))}</div>'
        f'<div class="db-hero-sub">{_e(fmt_signed(kosdaq.get("chg")))} ({_e(fmt_signed(kosdaq.get("pct"), 2, "%"))})</div></div>'
        f'<div><div class="db-hero-label">원/달러</div><div class="db-hero-mid">{_e(fmt_num(usd.get("value"), usd.get("decimals", 1)))}</div>'
        f'<div class="db-hero-sub">{_e(fmt_signed(usd.get("change"), usd.get("decimals", 1)))} · {_e(usd.get("asof") or "")}</div></div>'
        '</div>'
        + (f'<div class="db-strip">{"".join(strip)}</div>' if strip else "")
        + '</div>')
    # ── 오늘 한눈에 ──
    P.append(_sec("오늘 한눈에", f"{board.get('session_date', '')} 15:30 마감"))
    if ai.get("summary") or ai.get("headline"):
        P.append(f'<div class="db-card db-lead"><b>{_e(ai.get("headline"))}</b> {_e(ai.get("summary"))}</div>')
    else:
        P.append('<div class="db-card db-why">AI 한 줄 정리를 받지 못했습니다 — 아래 숫자 칸은 원천 그대로입니다.</div>')
    # 상승 주도 / 부진 (코스피 업종)
    ks = (board.get("sectors") or {}).get("KOSPI") or []
    if ks:
        top = ", ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in ks if r["pct"] > 0)
        bot = ", ".join(f"{r['name']} {fmt_signed(r['pct'], 2, '%')}" for r in reversed(ks) if r["pct"] < 0)
        P.append('<div class="db-two" style="margin-top:10px">'
                 f'<div class="db-card"><div class="db-kicker">상승 주도 (코스피 업종)</div>{_e(top or "상승 업종 없음")}</div>'
                 f'<div class="db-card"><div class="db-kicker">부진 (코스피 업종)</div>{_e(bot or "하락 업종 없음")}</div></div>')
    # ── 지수 스냅샷 ──
    P.append(_sec("지수 스냅샷", "15:30 정규장 확정치 · KRX"))
    if ix:
        cards = []
        for k in ("kospi", "kosdaq", "kospi200"):
            i = ix.get(k)
            if not i:
                continue
            meta = [f"전일 {fmt_num(i.get('prev'))}"]
            if i.get("open") is not None:
                meta.append(f"시가 {fmt_num(i['open'])} · 고 {fmt_num(i.get('high'))} · 저 {fmt_num(i.get('low'))}")
            if i.get("value_eok"):
                meta.append(f"거래대금 {fmt_eok(i['value_eok'])}")
            cards.append('<div class="db-card">'
                         f'<div class="db-idx-name">{_e(i["name"])}<small>{_e(k.upper())}</small></div>'
                         f'<div class="db-idx-val db-{_dir(i.get("pct"))}">{_e(fmt_num(i.get("close")))}</div>'
                         f'<div class="db-idx-chg db-{_dir(i.get("pct"))}">{_arrow(i.get("pct"))} {_e(fmt_signed(i.get("chg")))} ({_e(fmt_signed(i.get("pct"), 2, "%"))})</div>'
                         f'<div class="db-idx-meta">{_e(" · ".join(meta))}</div></div>')
        P.append(f'<div class="db-three">{"".join(cards)}</div>')
    else:
        P.append(_why(board, "지수·업종", "지수 시세를 받지 못했습니다"))
    # ── 환율·금리·원자재 ──
    P.append(_sec("환율 · 금리 · 원자재", "홈 매크로 스냅샷과 같은 값 · 기준시각은 행마다"))
    P.append(f'<div class="db-card db-rows">{_macro_html(board.get("macro") or [])}</div>'
             if board.get("macro") else _why(board, "환율·금리·원자재", "매크로 값을 받지 못했습니다"))
    # ── 시장 온도 ──
    P.append(_sec("시장 온도", "KRX 전종목 등락률"))
    if br:
        rows = []
        for mk, lab in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
            b = br.get(mk)
            if not b or not b.get("n"):
                continue
            n = b["n"]
            rows.append('<div style="margin:6px 0 12px">'
                        f'<div style="display:flex;justify-content:space-between"><span><b>{lab}</b> 상승 <span class="db-up">{b["up"]}</span> · 보합 {b["flat"]} · 하락 <span class="db-down">{b["down"]}</span></span>'
                        f'<span class="db-flat">상한가 {b["upper"]} · 하한가 {b["lower"]}</span></div>'
                        f'<div class="db-temp"><div class="db-temp-up" style="width:{b["up"] / n * 100:.1f}%"></div>'
                        f'<div class="db-temp-flat" style="width:{b["flat"] / n * 100:.1f}%"></div>'
                        f'<div class="db-temp-down" style="width:{b["down"] / n * 100:.1f}%"></div></div></div>')
        P.append(f'<div class="db-card">{"".join(rows)}</div>')
    else:
        P.append(_why(board, "종목 시세", "전종목 시세를 받지 못했습니다"))
    # ── 투자자별 순매수 ──
    inv = board.get("investors") or {}
    P.append(_sec("투자자별 순매수", "KRX 확정 · 억원"))
    if inv:
        trs = "".join(
            f'<tr><td><b>{lab}</b></td>' + "".join(
                f'<td class="db-{_dir((inv.get(mk) or {}).get(k))}">{_e(fmt_signed((inv.get(mk) or {}).get(k), 0))}</td>'
                for k in ("개인", "외국인", "기관합계")) + '</tr>'
            for mk, lab in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")) if mk in inv)
        det = []
        kp = inv.get("KOSPI") or {}
        sub = [f"{k} {fmt_signed(kp[k], 0)}" for k in ("금융투자", "보험", "투신", "사모", "은행", "기타금융", "연기금") if k in kp]
        if sub:
            det.append("코스피 기관 세부: " + " · ".join(sub))
        if "기타법인" in kp:
            det.append(f"코스피 기타법인 {fmt_signed(kp['기타법인'], 0)}억")
        if board.get("liquidity"):
            det.append(board["liquidity"])
        bars = []
        for mk, lab in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
            if mk in inv:
                bars.append(f'<div class="db-kicker" style="margin-top:8px">{lab}</div>'
                            + _bar_rows([(k if k != "기관합계" else "기관", inv[mk].get(k))
                                         for k in ("개인", "외국인", "기관합계")], "억"))
        P.append('<div class="db-card"><table class="db-tbl"><thead><tr><th>시장</th><th>개인</th><th>외국인</th><th>기관</th></tr></thead>'
                 f'<tbody>{trs}</tbody></table>'
                 + (f'<div class="db-note">{_e(" · ".join(det))}</div>' if det else "")
                 + f'{"".join(bars)}<div class="db-note">0선 왼쪽이 순매도, 오른쪽이 순매수 · 단위 억원</div></div>')
    else:
        P.append(_why(board, "투자자별 순매수", "투자자별 순매수를 받지 못했습니다"))
    # ── 외국인·기관 상위 ──
    flows = board.get("flows") or {}
    for inv_key, lab in (("외국인", "외국인"), ("기관합계", "기관")):
        f = flows.get(inv_key) or {}
        for side, word in (("buy", "순매수"), ("sell", "순매도")):
            rows = f.get(side) or []
            P.append(_sec(f"{lab} {word} 상위", "코스피+코스닥 · KRX"))
            if not rows:
                P.append(_why(board, "외국인·기관 상위", "종목별 순매수를 받지 못했습니다"))
                continue
            mx = max(abs(_num(r.get("net")) or 0) for r in rows) or 1
            items = []
            for r in rows:
                w = abs(_num(r.get("net")) or 0) / mx * 100
                col = "var(--pos)" if (r.get("net") or 0) > 0 else "var(--neg)"
                items.append('<div class="db-row" style="display:block">'
                             f'<div style="display:flex;justify-content:space-between"><span class="db-row-title">{_e(r["name"])}<small>{_e(r["code"])}</small></span>'
                             f'<span class="db-row-val"><span class="db-{_dir(r.get("net"))}">{_e(fmt_eok_signed(r.get("net")))}</span> '
                             f'{_e(fmt_num(r.get("close"), 0)) if r.get("close") is not None else ""} {_pct_span(r.get("pct"))}</span></div>'
                             f'<div class="db-bar-track" style="height:5px;margin-top:6px"><div class="db-bar-fill" style="left:0;width:{w:.1f}%;background:{col}"></div></div></div>')
            P.append(f'<div class="db-card db-rows">{"".join(items)}</div>')
    # ── 업종 등락 ──
    secs = board.get("sectors") or {}
    for mk, lab in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
        rows = secs.get(mk) or []
        P.append(_sec(f"{lab} 업종 등락", f"KRX {len(rows)}개 업종 · 종가"))
        if rows:
            P.append('<div class="db-card"><div class="db-heat">' + "".join(
                f'<div class="db-heat-cell" style="background:{_heat_bg(r["pct"])}">{_e(r["name"])}<b>{_e(fmt_signed(r["pct"], 2, "%"))}</b></div>'
                for r in rows) + '</div>'
                + (f'<div class="db-note">규모별: {_e(_size_line((board.get("size") or {}).get(mk)))}</div>'
                   if (board.get("size") or {}).get(mk) else "")
                + '</div>')
        else:
            P.append(_why(board, "지수·업종", "업종 등락을 받지 못했습니다"))
    # ── 테마 온도 ──
    P.append(_sec("테마 온도", "네이버 테마 · 종가 기준"))
    th = board.get("themes") or []
    if th:
        rows = []
        for t in th:
            ld = " · ".join(f"{x['name']} {fmt_signed(x.get('pct'), 2, '%')}" if x.get("pct") is not None else x["name"]
                            for x in t.get("leaders") or [])
            rows.append('<div class="db-row"><div class="db-row-main">'
                        f'<div class="db-row-title">{_e(t["name"])}</div><div class="db-row-sub">{_e(ld)}</div></div>'
                        f'<div class="db-row-val">{_arrow(t["pct"])} {_pct_span(t["pct"])}</div></div>')
        P.append(f'<div class="db-card db-rows">{"".join(rows)}</div>')
    else:
        P.append(_why(board, "테마", "테마를 받지 못했습니다"))
    # ── 거래대금 ──
    vt = board.get("value_top") or []
    tot = board.get("value_total") or {}
    P.append(_sec("거래대금이 몰린 곳", "KRX · 종가 기준"))
    if vt:
        tsum = sum(_num(v) or 0 for v in tot.values())
        top2 = sum(_num(r.get("value_eok")) or 0 for r in vt[:2])
        lead = (f"유가증권 {fmt_eok(tot.get('KOSPI'))} · 코스닥 {fmt_eok(tot.get('KOSDAQ'))}(합 {fmt_eok(tsum)}) · "
                f"상위 2종목이 합계의 {top2 / tsum * 100:.1f}%" if tsum else "")
        P.append(f'<div class="db-card db-rows"><div class="db-note">{_e(lead)}</div>'
                 + _stock_rows(vt, notes, value_fmt=lambda r: fmt_eok(r.get("value_eok"))) + '</div>')
    else:
        P.append(_why(board, "종목 시세", "거래대금 순위를 만들지 못했습니다"))
    # ── 시가총액 상위 ──
    P.append(_sec("시가총액 상위 · 주요 종목", "종가 · 외국인/기관 당일 순매수"))
    mt = board.get("mcap_top") or []
    if mt:
        def _flow_sub(r):
            bits = []
            if r.get("fgn") is not None:
                bits.append(f"외국인 {fmt_eok_signed(r['fgn'])}")
            if r.get("inst") is not None:
                bits.append(f"기관 {fmt_eok_signed(r['inst'])}")
            if r.get("value_eok"):
                bits.append(f"대금 {fmt_eok(r['value_eok'])}")
            return " · ".join(bits)
        P.append(f'<div class="db-card db-rows">{_stock_rows(mt, notes, extra=_flow_sub)}</div>')
    else:
        P.append(_why(board, "시가총액 상위", "시가총액 표를 받지 못했습니다"))
    # ── 특징주 ──
    for key, title in (("gainers", "오늘의 상승 특징주"), ("losers", "오늘의 하락 종목")):
        rows = board.get(key) or []
        P.append(_sec(title, "KRX 등락률 · 거래정지 제외"))
        if rows:
            P.append('<div class="db-card db-rows">'
                     + _stock_rows(rows, notes, extra=lambda r: f"대금 {fmt_eok(r.get('value_eok'))}" if r.get("value_eok") else "")
                     + '</div>')
        else:
            P.append(_why(board, "종목 시세", "등락 순위를 만들지 못했습니다"))
    # ── 핵심 드라이버 ──
    P.append(_sec("핵심 드라이버", "AI · 웹 검색으로 확인한 것만"))
    P.append(f'<div class="db-card">{_drivers_html(ai)}</div>' if ai.get("drivers")
             else '<div class="db-why">AI 핵심 드라이버를 받지 못했습니다.</div>')
    # ── 일정 ──
    P.append(_sec("증시 · 매크로 일정", "확인된 일정만 · 10일"))
    P.append(f'<div class="db-card">{_calendar_html(board.get("calendar") or [])}</div>' if board.get("calendar")
             else _why(board, "일정", "앞으로 10일 안에 확인된 일정이 없습니다"))
    P.append(_footer(board, "KRX(pykrx: 지수·업종·전종목 시세·투자자별·종목별 순매수·시가총액) · 홈 매크로 스냅샷"
                            "(네이버·FRED·ECOS·야후) · 네이버 테마 · 금융투자협회 · FRED 발표 일정 · Finnhub 실적 일정"))
    return _page(f"한국 시황판 {board.get('session_date', '')}", "".join(P))


def render_us(board: dict, ai: dict | None) -> str:
    ai = ai or {}
    notes = ai.get("stock_notes") or {}
    ix = {i.get("sym"): i for i in board.get("indices") or []}
    spx, ndq, dji = ix.get("SPX") or {}, ix.get("IXIC") or {}, ix.get("DJIA") or {}
    P = []
    meta = []
    if spx.get("prev") is not None:
        meta.append(f"전일 {fmt_num(spx['prev'])}")
    bd = board.get("breadth") or {}
    if bd.get("up_pct") is not None:
        meta.append(f"S&P 500 상승 종목 {bd['up_pct']}%")
    P.append(
        '<div class="db-hero"><div class="db-hero-top"><span>NEW YORK CLOSE · S&amp;P 500 / NASDAQ / DOW</span>'
        f'<span class="db-hero-badge">CLOSE · {_e(_kr_date_label(board.get("session_date", "")))} 16:00 ET</span></div>'
        '<div class="db-hero-grid"><div>'
        f'<div class="db-hero-label">S&amp;P 500 · {_e(board.get("session_date", ""))} 정규장 마감</div>'
        f'<div class="db-hero-big {_dir(spx.get("pct"))}">{_e(fmt_num(spx.get("close")))}</div>'
        f'<div class="{_dir(spx.get("pct"))}">{_arrow(spx.get("pct"))} {_e(fmt_signed(spx.get("chg")))} ({_e(fmt_signed(spx.get("pct"), 2, "%"))})</div>'
        f'<div class="db-hero-sub">{_e(" · ".join(meta))}</div></div>'
        f'<div><div class="db-hero-label">나스닥</div><div class="db-hero-mid {_dir(ndq.get("pct"))}">{_e(fmt_num(ndq.get("close")))}</div>'
        f'<div class="db-hero-sub">{_e(fmt_signed(ndq.get("chg")))} ({_e(fmt_signed(ndq.get("pct"), 2, "%"))})</div></div>'
        f'<div><div class="db-hero-label">다우</div><div class="db-hero-mid {_dir(dji.get("pct"))}">{_e(fmt_num(dji.get("close")))}</div>'
        f'<div class="db-hero-sub">{_e(fmt_signed(dji.get("chg")))} ({_e(fmt_signed(dji.get("pct"), 2, "%"))})</div></div>'
        '</div><div class="db-strip"><span>프리마켓 04:00 ET</span><span>정규장 09:30~16:00 ET</span>'
        '<span>한국 시각 = ET + 14시간(서머타임 중 +13)</span></div></div>')
    P.append(_sec("한 줄 정리", f"{board.get('session_date', '')} 마감"))
    P.append(f'<div class="db-card db-lead"><b>{_e(ai.get("headline"))}</b> {_e(ai.get("summary"))}</div>'
             if (ai.get("summary") or ai.get("headline"))
             else '<div class="db-card db-why">AI 한 줄 정리를 받지 못했습니다 — 아래 숫자 칸은 원천 그대로입니다.</div>')
    P.append(_sec("지수 마감", "16:00 ET 확정치 · 야후"))
    if ix:
        cards = []
        for sym in ("SPX", "IXIC", "DJIA", "RUT", "SOX", "VIX"):
            i = ix.get(sym)
            if not i:
                continue
            cards.append('<div class="db-card">'
                         f'<div class="db-idx-name">{_e(i["name"])}<small>{_e(sym)}</small></div>'
                         f'<div class="db-idx-val db-{_dir(i.get("pct"))}">{_e(fmt_num(i.get("close")))}</div>'
                         f'<div class="db-idx-chg db-{_dir(i.get("pct"))}">{_arrow(i.get("pct"))} {_e(fmt_signed(i.get("chg")))} ({_e(fmt_signed(i.get("pct"), 2, "%"))})</div>'
                         f'<div class="db-idx-meta">전일 {_e(fmt_num(i.get("prev")))}</div></div>')
        P.append(f'<div class="db-three">{"".join(cards)}</div>')
    else:
        P.append(_why(board, "지수", "지수 시세를 받지 못했습니다"))
    P.append(_sec("금리 · 달러 · 원자재 · 크립토", "홈 매크로 스냅샷과 같은 값"))
    P.append(f'<div class="db-card db-rows">{_macro_html(board.get("macro") or [])}</div>'
             if board.get("macro") else _why(board, "금리·달러·원자재", "매크로 값을 받지 못했습니다"))
    P.append(_sec("S&P 500 11개 섹터", "섹터 SPDR ETF 하루 등락"))
    if board.get("sectors"):
        P.append(f'<div class="db-card">{_bar_rows([(s["name"], s["pct"]) for s in board["sectors"]], "%")}'
                 + (f'<div class="db-note">S&amp;P 500 {bd.get("n")}종목 중 상승 {bd.get("up_pct")}% · 평균 등락 {_e(fmt_signed(bd.get("avg"), 2, "%"))}'
                    + (f' · 52주 신고가 근접 {board["highlow"].get("high")} vs 신저가 근접 {board["highlow"].get("low")}' if (board.get("highlow") or {}).get("high") is not None else "")
                    + '</div>' if bd else "")
                 + '</div>')
    else:
        P.append(_why(board, "섹터", "섹터 ETF 시세를 받지 못했습니다"))
    P.append(_sec("주요 종목", "빅테크 · 거래대금 상위"))
    if board.get("mag7"):
        P.append('<div class="db-card db-rows"><div class="db-kicker">빅테크 · 메가캡</div>'
                 + _stock_rows(board["mag7"], notes, value_fmt=lambda r: fmt_num(r.get("close"))) + '</div>')
    if board.get("by_dollar"):
        P.append('<div class="db-card db-rows" style="margin-top:10px"><div class="db-kicker">거래대금 상위</div>'
                 + _stock_rows(board["by_dollar"], notes,
                               value_fmt=lambda r: f"${fmt_num(r.get('dollar_m'), 0)}M",
                               extra=lambda r: f"시총 ${fmt_num(r.get('mcap_b'), 0)}B" if r.get("mcap_b") else "")
                 + '</div>')
    for key, title in (("gainers", "오늘의 상승 종목"), ("losers", "오늘의 하락 종목"), ("surges", "거래량 급증 동반 상승")):
        rows = board.get(key) or []
        P.append(_sec(title, "S&P 500 · 거래대금 $200M 이상"))
        if rows:
            P.append('<div class="db-card db-rows">' + _stock_rows(
                rows, notes, value_fmt=lambda r: f"${fmt_num(r.get('dollar_m'), 0)}M",
                extra=lambda r: (f"거래량 {fmt_num(r.get('surge'), 1)}배(5일 평균 대비)" if r.get("surge") else "")) + '</div>')
        else:
            P.append(_why(board, "S&P 500 종목", "해당하는 종목이 없습니다"))
    P.append(_sec("시장을 움직인 것", "AI · 웹 검색으로 확인한 것만"))
    P.append(f'<div class="db-card">{_drivers_html(ai)}</div>' if ai.get("drivers")
             else '<div class="db-why">AI 핵심 드라이버를 받지 못했습니다.</div>')
    P.append(_sec("다가오는 일정 (한국 날짜)", "확인된 일정만 · 10일"))
    P.append(f'<div class="db-card">{_calendar_html(board.get("calendar") or [])}</div>' if board.get("calendar")
             else _why(board, "일정", "앞으로 10일 안에 확인된 일정이 없습니다"))
    P.append(_footer(board, "야후(지수·섹터 ETF·S&P 500 전 종목 일봉) · 홈 매크로 스냅샷(네이버·FRED·야후) · "
                            "52주 신고저 캐시 · FRED 발표 일정 · Finnhub 실적 일정"))
    return _page(f"미국 시황판 {board.get('session_date', '')}", "".join(P))


def render_board(rec: dict) -> str | None:
    """아카이브 레코드 → 시황판 HTML(없으면 None). 판이 다르거나 데이터가 깨져도 던지지 않는다."""
    board = rec.get("board")
    if not isinstance(board, dict):
        return None
    try:
        return (render_us if board.get("market") == "us" else render_kr)(board, rec.get("ai") or {})
    except Exception as exc:                                    # noqa: BLE001
        log.warning("daily_byte_board: render failed (%s): %s", board.get("session_date"), exc)
        return None


def write_boards(runs: list, root: Path) -> int:
    """시황판 HTML 을 쓴다 — 내용이 같으면 안 쓴다(#271 안 바뀌는 것을 다시 쓰지 않는다). 쓴 개수."""
    n = 0
    d = root / BOARD_DIR
    for rec in runs:
        board = rec.get("board")
        if not isinstance(board, dict):
            continue
        html = render_board(rec)
        if not html:
            continue
        d.mkdir(parents=True, exist_ok=True)
        p = root / board_rel(board.get("market", "kr"), board.get("session_date", ""))
        try:
            if p.exists() and p.read_text(encoding="utf-8") == html:
                continue
            tmp = p.with_suffix(".html.tmp")
            tmp.write_text(html, encoding="utf-8")
            tmp.replace(p)
            n += 1
        except OSError as exc:
            log.warning("daily_byte_board: write %s failed: %s", p, exc)
    return n
