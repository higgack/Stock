"""일본·유럽·중국·홍콩 회사의 최근 분기와 한 해 전 같은 분기 — 산업분석·AI 5단·휴머노이드·에이전트 화면이 같이 쓴다(무료, AI 0).

야후는 이 나라들의 분기 손익을 최근 네댓 칸만 줘서 한 해 전 칸이 비는 회사가 많았다(감사 2026-12-31: 산업마다 중국·홍콩 4~14곳, 일본 4~11곳,
유럽 1~8곳). 중국·홍콩은 동방재부가 모은 공시 집계를 먼저 쓴다. 야후에 한 해 전 칸이 없으면 야후가 따로 주는 '분기 매출 전년비'를 쓴다.

  · 공시 집계는 회계연도 첫날부터의 누적이다. 석 달 값은 같은 해 앞 분기를 빼서 만들고, 앞 분기를 안 낸 회사(반기 보고)는 여섯 달 값 그대로 쓴다.
    여섯 달 값의 이름표에는 H 를 붙인다('2026-06H') — 석 달로 읽히지 않게.
  · 야후에 분기도 반기도 없는 유럽 회사(LVMH, 2026-12-31 실측)는 한 해 매출로 견주고 이름표에 Y 를 붙인다('2025-12Y'). 산업 가운데값에는 넣지 않는다.
  · 한 해 전 값은 **같은 길이**일 때만 짝짓는다. 없으면 비운다.
  · 홍콩은 손익계산서 표에서 읽는다. 한 줄로 모아 주는 지표 표는 홍콩 달러·미국 달러로 보고하는 회사도 위안으로 바꿔 줘 전년비가 환율만큼
    틀어진다(샌즈차이나 상반기 실측: 보고 통화 +11.1%, 지표 표 +5.7%).

  cd ~/stock && .venv/bin/python -m bot.abroad_quarters 0700.HK 600519.SS 7203.T MC.PA     # 읽기 전용
  cd ~/stock && .venv/bin/python -m bot.abroad_quarters --raw MC.PA                        # 야후가 주는 원자료
"""
from __future__ import annotations

import logging
import sys
import threading
from contextlib import contextmanager
from datetime import date

log = logging.getLogger("bot.abroad_quarters")
Row = tuple            # (이름표, 매출 또는 순이익, 영업이익, 통화, 출처, 전년비 — 옛 칸 없이 증가율만 받았을 때)
# 홍콩 손익계산서의 줄 이름 — 일반 회사의 매출은 '营运收入', 보험·은행은 '经营收入总额'
HK = {"营运收入": "rev", "经营收入总额": "rev", "经营溢利": "op", "股东应占溢利": "ni"}
CN = {"TOTAL_OPERATE_INCOME": "rev", "OPERATE_PROFIT": "op", "PARENT_NETPROFIT": "ni"}
_LOUD = threading.Lock()
YF_MIN = (1, 9)        # 야후가 총매출·EPS 의 옛 이름을 비우기 시작했고(2026-12), 새 코드로 채우는 것은 1.9.0 부터다


def yf_old() -> str:
    """야후 라이브러리가 총매출을 못 읽는 옛 판이면 그 판 번호, 아니면 ''."""
    from importlib.metadata import version
    v = version("yfinance")
    return v if tuple(int(x) for x in v.split(".")[:2]) < YF_MIN else ""


def _blank(what: str, df) -> str:
    rows = "빈 표" if df is None or df.empty else f"{len(df.index)}줄 {len(df.columns)}칸이 왔지만 이 줄이 비어 있음"
    old = yf_old()
    return f"분기 {what} 없음({rows}{f' · yfinance {old} 은 야후의 새 항목 이름을 못 읽음 — 1.9.0 이상 필요' if old else ''})"


class NoQuarters(LookupError):
    """야후 분기 표가 통째로 빈 회사. 줄은 왔는데 매출만 빈 것(라이브러리·원천 고장)과 다르다."""


@contextmanager
def loud():
    """이 안에서는 yfinance 가 재무 표의 오류를 숨기지 않는다. 평소엔 요청 제한(429)도 빈 표로 돌려줘 '자료 없음' 과 구별되지 않는다
    (2026-12-31 실측: 도요타·LVMH 가 '분기 매출 없음')."""
    from yfinance.config import YfConfig
    with _LOUD:
        was, YfConfig.debug.hide_exceptions = YfConfig.debug.hide_exceptions, False
        try:
            yield
        finally:
            YfConfig.debug.hide_exceptions = was


def _em(report: str, where: str, columns: str, n: int) -> list[dict]:
    import requests
    r = requests.get("https://datacenter.eastmoney.com/securities/api/data/v1/get", timeout=25, params={
        "reportName": report, "columns": columns, "pageSize": n, "sortColumns": "REPORT_DATE", "sortTypes": -1, "filter": where})
    r.raise_for_status()
    return ((r.json() or {}).get("result") or {}).get("data") or []


def _series(t, types) -> list[dict]:
    """야후 재무 시계열 원자료 — 로그인 값(crumb) 없이도 답한다."""
    import time
    r = t._data.get(url=f"https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{t.ticker}",
                    params={"symbol": t.ticker, "type": ",".join(types), "period1": 1483142400, "period2": int(time.time()) + 86400})
    return ((r.json() or {}).get("timeseries") or {}).get("result") or []


def _cells(rs: list[dict]) -> dict[str, list[dict]]:
    return {k: [x for x in v if x] for r in rs for k, v in r.items() if k not in ("meta", "timestamp") and isinstance(v, list)}


def money(t, info: dict | None = None) -> str:
    """보고 통화 — 야후 요약 칸, 막혀서 비면 숫자마다 실려 오는 통화(2026-12-31 실측: 요약은 429·401 인데 숫자는 왔다)."""
    if c := str((info or {}).get("financialCurrency") or ""):
        return c
    try:
        xs = [x for v in _cells(_series(t, ("quarterlyNetIncome", "quarterlyPretaxIncome", "annualNetIncome", "annualPretaxIncome"))).values() for x in v if x.get("currencyCode")]
        return str(max(xs, key=lambda x: str(x.get("asOfDate")))["currencyCode"]) if xs else ""
    except Exception as exc:                                     # noqa: BLE001 — 통화 이름을 못 받아도 숫자와 비율은 맞다
        log.info("abroad_quarters: %s 통화를 못 받음(%s)", t.ticker, type(exc).__name__)
        return ""


def raw(tk: str, out=print) -> None:
    """야후가 이 회사에 주는 매출·순이익 — 어떤 이름과 기간으로 오는지(읽기 전용)."""
    import yfinance as yf
    names = [p + x for x in ("TotalRevenue", "OperatingRevenue", "NetIncome") for p in ("quarterly", "semiAnnual", "annual", "trailing")] + [f"EQ2CG_{x}" for x in ("3M", "6M", "12M", "TTM")]
    got = _cells(_series(yf.Ticker(tk), names))
    for n in names:
        v = got.get(n) or []
        out(f"  {n}: " + (" · ".join(f"{x.get('asOfDate')} {(x.get('reportedValue') or x.get('restatedValue') or {}).get('raw')} {x.get('currencyCode') or ''}".strip() for x in v[-3:]) or "없음"))


def _yh(tk: str):
    """(분기 손익표, 야후 요약 칸들)."""
    import yfinance as yf
    t = yf.Ticker(tk)
    with loud():
        df = t.quarterly_income_stmt
    try:
        js = t._analysis._fetch(["financialData", "defaultKeyStatistics"])
        d = (((js or {}).get("quoteSummary") or {}).get("result") or [{}])[0]
        info = {**(d.get("defaultKeyStatistics") or {}), **(d.get("financialData") or {})}
    except Exception as exc:                                     # noqa: BLE001 — 곁들이가 본 숫자를 막지 않는다
        log.info("abroad_quarters: %s 요약 칸을 못 받음(%s)", tk, type(exc).__name__)
        info = {}
    if df is not None and not df.empty:
        info["financialCurrency"] = money(t, info)
    return df, info


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def single(cum: dict[str, dict], a: str, b: str = "") -> dict[str, tuple[int, float, float | None]]:
    """누적 {끝난 날: {s 시작, 항목: 값}} → {끝난 날: (석 달이면 3·여섯 달이면 6, a, b)}. 석 달·여섯 달로 안 떨어지는 기간은 뺀다."""
    out = {}
    for e, v in cum.items():
        if a not in v:
            continue
        prev = max((x for x, p in cum.items() if p["s"] == v["s"] and x < e and a in p), default="")
        n = _days(prev or v["s"], e)
        m = 3 if 80 <= n <= 100 else 6 if 170 <= n <= 195 else 0
        if m:
            p = cum[prev] if prev else {a: 0.0, b: 0.0}
            out[e] = (m, v[a] - p[a], v[b] - p[b] if b in v and b in p else None)
    return out


def _pick(q: dict[str, tuple[int, float, float | None]], cur: str, src: str) -> tuple[Row, Row | None]:
    e = max(q)
    old = next((d for d in q if 350 <= _days(d, e) <= 380 and q[d][0] == q[e][0]), None)

    def row(d):
        m, a, b = q[d]
        return d[:7] + ("H" if m == 6 else ""), a, b, cur, src, None
    return row(e), row(old) if old else None


def filed(tk: str, *, net: bool = False, get=_em) -> tuple[Row, Row | None]:
    """중국 본토·홍콩 — 공시 집계."""
    cum: dict[str, dict] = {}
    cur = "CNY"
    if tk.endswith(".HK"):
        names = ",".join(f'"{x}"' for x in HK)
        for r in get("RPT_HKF10_FN_INCOME", f'(SECUCODE="{tk[:-3].zfill(5)}.HK")(ITEM_NAME in ({names}))', "REPORT_DATE,START_DATE,ITEM_NAME,AMOUNT,CURRENCY_CODE", 40):
            if isinstance(r.get("AMOUNT"), (int, float)) and r.get("START_DATE"):
                c = str(r.get("CURRENCY_CODE") or "")
                cur = cur if cum else c                          # 최신 보고서부터 온다
                if c == cur:                                     # 보고 통화를 바꾼 회사 — 다른 통화끼리 빼거나 견주지 않는다
                    cum.setdefault(r["REPORT_DATE"][:10], {"s": r["START_DATE"][:10]})[HK[r["ITEM_NAME"]]] = float(r["AMOUNT"])
    else:
        for r in get("RPT_DMSK_FN_INCOME", f'(SECUCODE="{tk.replace(".SS", ".SH")}")', ",".join(["REPORT_DATE", *CN]), 10):
            e = str(r["REPORT_DATE"])[:10]
            cum[e] = {"s": f"{e[:4]}-01-01"} | {k: float(r[c]) for c, k in CN.items() if isinstance(r.get(c), (int, float))}
    q = single(cum, "ni") if net else {e: v for e, v in single(cum, "rev", "op").items() if v[1] > 0}
    if not q:
        raise LookupError("공시 집계에 분기 자료 없음")
    return _pick(q, cur, "동방재부 공시 집계")


def yahoo(tk: str, *, net: bool = False, get=_yh) -> tuple[Row, Row | None]:
    df, info = get(tk)
    name = "Net Income" if net else "Total Revenue"
    if df is None or df.empty:
        raise NoQuarters(_blank("순이익" if net else "매출", df))
    if name not in df.index:
        raise LookupError(_blank("순이익" if net else "매출", df))
    a = {str(d.date()): float(v) for d, v in df.loc[name].items() if v == v}
    if not a:
        raise LookupError(_blank("순이익" if net else "매출", df))
    b = {str(d.date()): float(v) for d, v in df.loc["Operating Income"].items() if v == v} if not net and "Operating Income" in df.index else {}
    es = sorted(str(d.date()) for d in df.columns)
    half = len(es) > 1 and min(_days(x, y) for x, y in zip(es, es[1:])) >= 170      # 칸 사이가 여섯 달이면 반기 보고 회사다
    now, old = _pick({e: (6 if half else 3, v, b.get(e)) for e, v in a.items()}, str(info.get("financialCurrency") or ""), "Yahoo")
    g, at = info.get("revenueGrowth"), info.get("mostRecentQuarter")
    if old is None and not net and isinstance(g, (int, float)) and isinstance(at, (int, float)):
        from datetime import datetime, timezone
        if abs(_days(max(a), str(datetime.fromtimestamp(at, timezone.utc).date()))) <= 10:      # 다른 분기의 증가율을 이 매출 옆에 놓지 않는다
            now = (*now[:5], round(g * 100, 1))
    return now, old


def _yr(tk: str):
    import yfinance as yf
    t = yf.Ticker(tk)
    with loud():
        df = t.income_stmt
    return df, money(t) if df is not None and not df.empty else ""


def yearly(tk: str, *, get=_yr) -> tuple[Row, Row | None]:
    """한 해 매출과 그 앞 해."""
    df, cur = get(tk)
    if df is None or df.empty or "Total Revenue" not in df.index:
        raise LookupError(_blank("매출", df).replace("분기", "분기·연간", 1))
    v = {n: {str(d.date()): float(x) for d, x in df.loc[n].items() if x == x} for n in ("Total Revenue", "Operating Income") if n in df.index}
    a, b = v["Total Revenue"], v.get("Operating Income") or {}
    if not a:
        raise LookupError(_blank("매출", df).replace("분기", "분기·연간", 1))
    e = max(a)
    old = next((d for d in a if 350 <= _days(d, e) <= 380), None)
    return tuple((d[:7] + "Y", a[d], b.get(d), cur, "Yahoo 연간", None) if d else None for d in (e, old))


def latest(tk: str, *, net: bool = False) -> tuple[Row, Row | None]:
    """(최근 분기, 한 해 전 같은 분기 또는 None). 못 받으면 LookupError·원천 예외."""
    if tk.endswith((".HK", ".SS", ".SZ")):
        try:
            return filed(tk, net=net)
        except Exception as exc:                                 # noqa: BLE001 — 막히면 야후로
            log.info("abroad_quarters: %s 공시 집계를 못 씀(%s) — 야후로", tk, exc if isinstance(exc, LookupError) else type(exc).__name__)
    try:
        return yahoo(tk, net=net)
    except NoQuarters:                                           # 분기 표가 아예 없는 회사만. 요청 제한·매출 줄만 빈 것은 그대로 올려 다음에 다시 묻는다
        if net:                                                  # 순이익은 분기 값으로 쓰는 자리라 한 해치를 넣지 않는다
            raise
        return yearly(tk)


def growth(now: Row, old: Row | None) -> float | None:
    from bot.consumer_growth import pct
    return pct(now[1], old[1]) if old else now[5]


def main(argv: list[str]) -> int:
    from bot.chain_map import market
    from importlib.metadata import version
    print(f"# abroad_quarters · yfinance {version('yfinance')} · {sys.executable}")
    bad = 0
    if argv[:1] == ["--raw"]:
        for tk in argv[1:]:
            print(tk)
            raw(tk)
        return 0
    for tk in argv:
        if market(tk) not in ("JP", "EU", "CN"):
            print(f"❓ {tk}: 한국·미국·대만 회사는 이 원천을 쓰지 않습니다")
            continue
        try:
            a, b = latest(tk)
            y = growth(a, b)
            bad += y is None
            print(f"{'✅' if y is not None else '❌'} {tk}: {a[0]} 매출 {a[1]:,.0f} {a[3]} · 한 해 전 {f'{b[1]:,.0f}' if b else '칸 없음'} · 전년비 {f'{y:+.1f}%' if y is not None else '없음'} · {a[4]}")
        except Exception as exc:                                 # noqa: BLE001
            bad += 1
            print(f"❌ {tk}: {type(exc).__name__}: {str(exc)[:200]}")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["0700.HK", "600519.SS", "7203.T", "MC.PA"]))
