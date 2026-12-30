"""🎯 증권사 목표가 — 누가 언제 얼마를 불렀고 어떻게 바꿨나(TenQ 방식 개편 4단계, 사용자 2026-12-26 "증권사 목표가 해줘").

원천(추가 비용 0)
  · 한국: 네이버 종목 리포트. 메인 화면이 날마다 남긴 목록(`cache/research/kr_날짜.json`)을 모으고, 종목 화면을 열 때 받은 것도 넣는다.
  · 미국·그 밖: 야후의 증권사별 의견 이력. 메인 화면과 종목 화면이 이미 받는 표를 그대로 저장하고(새 호출 없음), 관심·보유 종목만 하루 한 번 더 받는다.
    목표가 칸(currentPriceTarget·priorPriceTarget)은 원천이 줄 때만 있다. 없으면 의견 변화만 남고 화면이 그렇게 말한다.
  · 현재가: 한국 = KRX 하루치 표, 미국 = 나스닥 전 종목 표(한 번 호출, 막히면 목표가가 있는 종목만 야후 일봉), 그 밖 = 야후 일봉.

셈법
  · 평균 목표가 = 증권사마다 최근 180일 안의 마지막 목표가 하나씩의 평균.
  · 한 달 전과의 변화 = 그때와 지금 둘 다 목표가가 있는 증권사끼리만 견준다(새로 낀 증권사 때문에 평균이 움직인 것을 상향으로 읽지 않게).
  · 두 목표가가 2.2배 넘게 벌어지면 분할 같은 기준 변화로 보고 상향·하향으로 세지 않는다.

  python -m bot.targets --sync     모으고 화면을 다시 만든다(타이머: 매일 07:40·12:10·18:50 KST)
  python -m bot.targets --check    저장분 상태(원천을 부르지 않는다)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.targets")
KST = timezone(timedelta(hours=9))
SPAN = 180                       # 이보다 오래된 목표가는 평균에 넣지 않는다
KEEP = 900
BACK = 45                        # 화면에 싣는 날 수
OWN_MAX = 120
LEAP = 2.2
LIMITED = "야후가 요청을 제한함"
MK = {"US": "us", "KR": "kr", "JP": "jp", "HK": "hk", "TW": "tw", "CN_A": "cn"}


def db_path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_TARGETS_DB") or Path.home() / ".tradingagents" / "targets.db")


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript("""
CREATE TABLE IF NOT EXISTS rep(m TEXT, tk TEXT, d TEXT, fk TEXT, firm TEXT, name TEXT, t REAL, t0 REAL, grade TEXT, g0 TEXT, title TEXT, url TEXT, PRIMARY KEY(m, tk, d, fk));
CREATE TABLE IF NOT EXISTS px(m TEXT, tk TEXT, d TEXT, c REAL, PRIMARY KEY(m, tk));
CREATE TABLE IF NOT EXISTS seen(m TEXT, tk TEXT, at REAL, n INT, PRIMARY KEY(m, tk));
CREATE TABLE IF NOT EXISTS cons(m TEXT, tk TEXT, d TEXT, name TEXT, avg REAL, hi REAL, lo REAL, n INT, PRIMARY KEY(m, tk, d));
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);""")
    return con


def num(v) -> float | None:
    try:
        f = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return f if f == f and 0 < f < 1e12 else None


def firm_key(s: str) -> str:
    """'미래에셋증권' = '미래에셋', 'JP Morgan' = 'JPMorgan'."""
    x = re.sub(r"[\s.,&()-]+", "", str(s or "")).lower()
    return re.sub(r"(금융투자|투자증권|증권|리서치센터|securities|capitalmarkets)$", "", x) or x


def market(tk: str) -> tuple[str, str]:
    """(시장, 저장하는 종목 이름) — 국내는 6자리 코드."""
    from bot.market import detect_market
    tk = tk.upper()
    if re.fullmatch(r"\d[0-9A-Z]{5}(\.K[SQ])?", tk):
        return "kr", tk[:6]
    m = MK.get(detect_market(tk), "us")
    if m == "us" and re.search(r"\.[A-Z]{1,3}$", tk) and not re.search(r"\.[A-C]$", tk):      # ASML.AS·SIE.DE — BRK.B 는 미국 주식 종류다
        return "etc", tk
    return m, tk.replace(".", "-") if m == "us" else tk


# ── 저장 ─────────────────────────────────────────────────────────────
def put(con, m: str, tk: str, r: dict) -> int:
    """한 줄. 같은 날·같은 증권사면 목표가가 있는 쪽을 남긴다. 새로 넣었으면 1."""
    if not r.get("firm") or not re.fullmatch(r"\d{4}-\d\d-\d\d", str(r.get("d") or "")):
        return 0
    n = con.execute("INSERT OR IGNORE INTO rep(m, tk, d, fk, firm) VALUES(?,?,?,?,?)", (m, tk, r["d"], firm_key(r["firm"]), r["firm"])).rowcount
    con.execute("""UPDATE rep SET name=coalesce(nullif(?, ''), name), t=coalesce(?, t), t0=coalesce(?, t0), grade=coalesce(nullif(?, ''), grade), g0=coalesce(nullif(?, ''), g0),
                   title=coalesce(nullif(?, ''), title), url=coalesce(nullif(?, ''), url) WHERE m=? AND tk=? AND d=? AND fk=?""",
                (r.get("name") or "", r.get("t"), r.get("t0"), r.get("grade") or "", r.get("g0") or "", r.get("title") or "", r.get("url") or "", m, tk, r["d"], firm_key(r["firm"])))
    return n


def of_naver(x: dict) -> dict:
    t = num(x.get("target"))
    if t is not None and (t < 100 or str(int(t)) == str(x.get("code") or "").lstrip("0")):     # 종목코드가 목표가 자리에 온 적이 있다
        t = None
    return {"d": str(x.get("date") or "").replace(".", "-")[:10], "firm": str(x.get("broker") or "").strip(), "name": x.get("name") or "", "t": t, "grade": x.get("rating") or "",
            "title": x.get("title") or "", "url": x.get("link") or x.get("url") or ""}


def of_yahoo(df) -> list[dict]:
    """야후 의견 이력 표 → 줄들. 목표가 칸이 없는 판이면 t 가 비고, 0 은 '없음'이다."""
    out = []
    for i, r in df.iterrows():
        g = lambda k: "" if (v := r.get(k)) is None or v != v else str(v)   # noqa: E731
        out.append({"d": str(i.date()) if hasattr(i, "date") else str(i)[:10], "firm": g("Firm").strip(), "t": num(r.get("currentPriceTarget")), "t0": num(r.get("priorPriceTarget")),
                    "grade": g("ToGrade"), "g0": g("FromGrade")})
    return out


def keep(tk: str, *, yahoo=None, naver=None) -> int:
    """다른 화면이 방금 받은 표를 저장한다. 곁들이라 어떤 실패도 밖으로 내지 않는다."""
    try:
        m, k = market(tk)
        xs = of_yahoo(yahoo) if yahoo is not None else [of_naver(dict(x, code=k)) for x in naver or []]
        lo = (datetime.now(KST).date() - timedelta(days=KEEP)).isoformat()
        with closing(connect()) as con:
            n = sum(put(con, m, k, x) for x in xs if x["d"] >= lo)
            con.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)", (m, k, time.time(), len(xs)))
            con.commit()
        return n
    except Exception as exc:                                     # noqa: BLE001
        log.warning("targets: %s 저장 실패(%s: %s)", tk, type(exc).__name__, exc)
        return 0


def sync_kr(con, folder: Path | None = None) -> int:
    """메인 화면이 날마다 남긴 리포트 목록을 모은다. 처음엔 전부, 다음부터는 바뀐 파일만."""
    if folder is None:
        from bot.market_overview import _CACHE_DIR
        folder = _CACHE_DIR / "research"
    last, n, top = float(meta(con, "kr_files") or 0), 0, 0.0
    for p in sorted(folder.glob("kr_20??-??-??.json")):
        at = p.stat().st_mtime
        top = max(top, at)
        if at <= last:
            continue
        try:
            js = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("targets: %s 를 못 읽음", p.name)
            continue
        for x in (js.get("rows") if isinstance(js, dict) else js) or []:
            code = str(x.get("code") or "").strip().upper()
            if re.fullmatch(r"\d[0-9A-Z]{5}", code):
                n += put(con, "kr", code, of_naver(x))
    con.execute("INSERT OR REPLACE INTO kv VALUES('kr_files', ?)", (str(max(top, last)),))
    con.commit()
    return n


def own() -> list[str]:
    from bot import portfolio
    from bot.market_favorites import get_favorites
    fav = get_favorites()
    xs = [f.get("ticker") for f in fav if f.get("starred")] + [h.get("ticker") for h in (portfolio.load() or {}).get("holdings") or [] if h.get("matched")] + [f.get("ticker") for f in fav]
    return list(dict.fromkeys(str(x or "").upper() for x in xs if x))


def _yahoo_table(tk: str):
    import yfinance as yf
    return yf.Ticker(tk).upgrades_downgrades


def sync_own(con, tks: list[str] | None = None, *, table=_yahoo_table, sleep=time.sleep, paused=None, now: float | None = None) -> tuple[int, int, str]:
    """관심·보유 해외 종목의 증권사별 이력. (받은 종목, 실패, 멈춘 사유)."""
    from bot.finviz_client import is_rate_limit_error
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if paused():
        return 0, 0, "야후 일시정지"
    now = now or time.time()
    at = {(r["m"], r["tk"]): r["at"] for r in con.execute("SELECT m, tk, at FROM seen")}
    todo = [t for t in (own() if tks is None else tks) if market(t)[0] != "kr" and now - at.get(market(t), 0) > 20 * 3600]
    ok = bad = 0
    for i, t in enumerate(todo[:OWN_MAX]):
        if i:
            sleep(.5)
        try:
            df = table(t.replace(".", "-") if market(t)[0] == "us" else t)
        except Exception as exc:                                 # noqa: BLE001
            if is_rate_limit_error(exc):
                return ok, bad, f"{LIMITED} — 다음 실행에서 잇습니다"
            bad += "No upgrade" not in str(exc)                   # 이력이 아예 없는 종목은 실패가 아니다
            keep(t, naver=[])
            continue
        if df is None or df.empty:
            keep(t, naver=[])
            continue
        keep(t, yahoo=df)
        ok += 1
    return ok, bad, ""


# ── 다른 나라 ──────────────────────────────────────────────────────────
# 홍콩은 증권사별 줄이 있고(동방재부 집계), 중국 본토는 회사마다 최고·최저와 증권사 수만, 일본·대만·유럽은 야후가 낸 평균만 있다.
RATE_KO = {"买入": "매수", "强烈推荐": "적극 매수", "推荐": "추천", "增持": "비중확대", "持有": "보유", "中性": "중립", "减持": "비중축소", "卖出": "매도", "沽出": "매도",
           "跑赢行业": "업종 상회", "跑赢大市": "시장 상회", "优于大市": "시장 상회", "审慎增持": "비중확대", "谨慎增持": "비중확대", "收集": "매집", "与大市同步": "시장 수준", "跑输大市": "시장 하회"}
AVG_RUN, AVG_DAYS = 120, 3           # 한 번에 야후에 묻는 회사 · 같은 회사를 다시 묻는 간격(일)
AVG_TOP = {"JP": 300, "TW": 200, "EU": 600}


def _em(report: str, page: int, **kw) -> dict:
    import httpx
    r = httpx.get("https://datacenter.eastmoney.com/securities/api/data/v1/get", timeout=40, params={"reportName": report, "columns": "ALL", "pageSize": 500, "pageNumber": page, **kw})
    r.raise_for_status()
    return (r.json() or {}).get("result") or {}


def _pages(get, report: str, **kw) -> list[dict]:
    out, page, last = [], 1, 1
    while page <= min(last, 40):
        d = get(report, page, **kw)
        last, page = int(d.get("pages") or 0), page + 1
        out += d.get("data") or []
    return out


def _uni(mk: str) -> dict:
    from bot.quarter_report import universe
    return universe(mk)


def sync_hk(con, today: date, *, get=_em, uni=None) -> int:
    """홍콩 — 증권사별 의견과 목표가. 처음엔 여섯 달치, 다음부터는 지난번 것에서 열흘 겹쳐 묻는다."""
    last = meta(con, "hk_to")
    lo = (date.fromisoformat(last) - timedelta(days=10) if last else today - timedelta(days=SPAN)).isoformat()
    name = {k: v[0] for k, v in (_uni("HK") if uni is None else uni).items()}
    n = 0
    for x in _pages(get, "RPT_HKF10_INFO_ORGRATING", filter=f"(PUBLISH_DATE>='{lo}')", sortColumns="PUBLISH_DATE,SECURITY_CODE,ORG_CODE", sortTypes="-1,1,1"):
        c = str(x.get("SECURITY_CODE") or "")
        if not re.fullmatch(r"0\d{4}", c):                       # 8xxxx 는 같은 회사의 위안화 거래 번호다
            continue
        tk, g = f"{int(c):04d}.HK", str(x.get("RATING_NAME") or "").split("(")[0].strip()
        n += put(con, "hk", tk, {"d": str(x.get("PUBLISH_DATE") or "")[:10], "firm": re.sub(r"(股份)?有限(责任)?公司$|\(香港\)", "", str(x.get("ORG_NAME") or "")), "t": num(x.get("TARGET_PRICE")),
                                 "grade": RATE_KO.get(g, g), "name": name.get(tk) or x.get("SECURITY_NAME_ABBR") or ""})
    con.execute("INSERT OR REPLACE INTO kv VALUES('hk_to', ?)", (today.isoformat(),))
    con.commit()
    return n


def sync_cn(con, today: date, *, get=_em, uni=None) -> int:
    """중국 본토 — 회사마다 증권사 수와 최고·최저 목표가(하루 한 번). 평균은 원천에 없어 최고와 최저의 가운데를 쓴다. 현재가는 저장된 전 종목 표."""
    if con.execute("SELECT 1 FROM cons WHERE m='cn' AND d=?", (today.isoformat(),)).fetchone():
        return 0
    uni = _uni("CN") if uni is None else uni
    n = 0
    for x in _pages(get, "RPT_WEB_RESPREDICT", sortColumns="SECURITY_CODE", sortTypes=1):
        c, hi, lo = str(x.get("SECURITY_CODE") or ""), num(x.get("DEC_AIMPRICEMAX")), num(x.get("DEC_AIMPRICEMIN"))
        if not hi or not lo or not re.fullmatch(r"\d{6}", c) or (x.get("RATING_ORG_NUM") or 0) < 2:
            continue
        tk = f"{c}.{'SS' if c[0] in '69' else 'SZ'}"
        con.execute("INSERT OR REPLACE INTO cons VALUES('cn',?,?,?,?,?,?,?)", (tk, today.isoformat(), (uni.get(tk) or (x.get("SECURITY_NAME_ABBR"),))[0], (hi + lo) / 2, hi, lo, x["RATING_ORG_NUM"]))
        n += 1
    con.commit()
    return n


def _avg(tk: str) -> dict:
    import yfinance as yf
    js = yf.Ticker(tk)._analysis._fetch(["financialData"])
    return (((js or {}).get("quoteSummary") or {}).get("result") or [{}])[0].get("financialData") or {}


def sync_avg(con, today: date, *, get=_avg, unis=None, paused=None, sleep=time.sleep, cap: int = AVG_RUN) -> tuple[int, int, str]:
    """일본·대만·유럽 — 야후가 모은 평균 목표가. 큰 회사부터 사흘에 한 번씩 돌아간다. (받음, 실패, 멈춘 사유)"""
    from bot.finviz_client import is_rate_limit_error
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if paused():
        return 0, 0, "야후 일시정지"
    at = {(m, t): a for m, t, a in con.execute("SELECT m, tk, max(at) FROM seen GROUP BY m, tk")}
    todo = []
    for mk, m in (("JP", "jp"), ("TW", "tw"), ("EU", "etc")):
        u = (unis or {}).get(mk, {}) if unis is not None else _uni(mk)
        for i, (t, x) in enumerate(sorted(u.items(), key=lambda kv: -(kv[1][2] or 0))[:AVG_TOP[mk]]):
            a = at.get((m, t), 0)
            if time.time() - a > AVG_DAYS * 86400:
                todo.append((a, i, m, t, x[0]))
    ok = bad = 0
    for i, (_a, _i, m, t, nm) in enumerate(sorted(todo)[:cap]):
        if i:
            sleep(1)
        try:
            d = get(t)
        except Exception as exc:                                 # noqa: BLE001
            if is_rate_limit_error(exc):
                return ok, bad, f"{LIMITED} — 다음 실행에서 잇습니다"
            if (bad := bad + 1) >= 10 and not ok:
                return ok, bad, "야후가 내리 실패해 멈췄습니다"
            continue
        a, c = num(d.get("targetMeanPrice")), num(d.get("currentPrice"))
        con.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)", (m, t, time.time(), 0))
        if a:
            con.execute("INSERT OR REPLACE INTO cons VALUES(?,?,?,?,?,?,?,?)", (m, t, today.isoformat(), nm, a, num(d.get("targetHighPrice")) or a, num(d.get("targetLowPrice")) or a, int(d.get("numberOfAnalystOpinions") or 0)))
            ok += 1
        if c:
            con.execute("INSERT OR REPLACE INTO px VALUES(?,?,?,?)", (m, t, today.isoformat(), c))
        con.commit()
    return ok, bad, ""


def crowd(con, today: date) -> dict[tuple[str, str], dict]:
    """평균만 있는 회사의 요약 — 가장 최근 값과, 25일에서 60일 앞의 값에 견준 변화."""
    lo, a, b = ((today - timedelta(days=k)).isoformat() for k in (14, 60, 25))
    px = {(r["m"], r["tk"]): r["c"] for r in con.execute("SELECT m, tk, c FROM px WHERE d>=?", ((today - timedelta(days=12)).isoformat(),))}
    old = {(r["m"], r["tk"]): r["avg"] for r in con.execute("SELECT m, tk, avg, d FROM cons WHERE d>=? AND d<=? ORDER BY d", (a, b))}
    out = {}
    for r in con.execute("SELECT * FROM cons WHERE d>=? ORDER BY d", (lo,)):
        k = (r["m"], r["tk"])
        v, x = move(r["avg"], old.get(k))
        out[k] = {"avg": r["avg"], "hi": r["hi"], "lo": r["lo"], "n": r["n"], "x30": x, "n30": 0, "up": None, "dn": None, "u": upside(r["avg"], px.get(k)), "c": px.get(k), "last": r["d"], "name": r["name"] or ""}
    return out


# ── 현재가 ────────────────────────────────────────────────────────────
def _nasdaq() -> dict[str, float]:
    import httpx
    r = httpx.get("https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&download=true",
                  headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}, timeout=25, follow_redirects=True)
    r.raise_for_status()
    return of_nasdaq(r.json())


def of_nasdaq(js: dict) -> dict[str, float]:
    d = js.get("data") or {}
    return {str(x.get("symbol") or "").strip().upper().replace(".", "-").replace("/", "-"): p for x in d.get("rows") or (d.get("table") or {}).get("rows") or []
            if (p := num(str(x.get("lastsale") or "").replace("$", "")))}


def sync_px(con, today: date, *, now: datetime | None = None, kr=None, us=None, asia=None) -> str:
    """현재가. 못 받은 시장의 사유(빈 문자열 = 다 받음)."""
    why = []
    if kr is None:
        def kr():
            from bot import alpha_events, alpha_krx
            bud = alpha_krx.Budget(6)
            for i in range(1, 9):
                d = today - timedelta(days=i)
                if d.weekday() < 5 and (t := alpha_krx.day_table(alpha_events.root(), d, "ohlcv", bud)):
                    return d.isoformat(), {k: v[1] for k, v in t.items()}
            return "", {}
    if asia is None:
        def asia(tks):
            from bot.finviz_client import yf_paused
            from bot.holdings_news import _yf_daily
            return {} if yf_paused() else _yf_daily(tks, (today - timedelta(days=10)).isoformat(), today.isoformat())[0]

    err: dict[str, str] = {}

    def run(name, f):
        try:
            return f()
        except Exception as exc:                                 # noqa: BLE001 — 한 시장이 나머지를 막지 않게
            code = getattr(getattr(exc, "response", None), "status_code", None)
            err[name] = f"HTTP {code}" if code else type(exc).__name__
            log.warning("targets: %s 현재가 실패(%s)", name, type(exc).__name__)
            return None
    d, t = run("한국", kr) or ("", {})
    con.executemany("INSERT OR REPLACE INTO px VALUES('kr',?,?,?)", [(k, d, v) for k, v in t.items()])
    if not t:
        why.append("한국")
    from bot.earn_results import confirmed
    from bot.market_calendar import last_session_on_or_before
    d = confirmed("us", now or datetime.now(KST))
    d = last_session_on_or_before("US", d) or d                    # 나스닥 표는 날짜를 주지 않는다 — 마감이 확정된 마지막 거래일로 적는다
    t = run("미국", us or _nasdaq) or {}
    con.executemany("INSERT OR REPLACE INTO px VALUES('us',?,?,?)", [(k, d, v) for k, v in t.items()])
    lo = (today - timedelta(days=SPAN)).isoformat()
    if not t:                                                    # 나스닥이 막히면 견줄 목표가가 있는 종목만 야후 일봉으로 받는다(의견 이력과 달리 일봉은 인증 없이 온다)
        need = [r[0] for r in con.execute("SELECT tk FROM rep WHERE m='us' AND t IS NOT NULL AND d>=? GROUP BY tk ORDER BY max(d) DESC LIMIT 80", (lo,))]
        got = run("미국 일봉", lambda: asia(need)) or {} if need else {}
        for tk in need:
            if b := {k: v for k, v in (got.get(tk) or {}).items() if k <= d}:
                con.execute("INSERT OR REPLACE INTO px VALUES('us',?,?,?)", (tk, max(b), b[max(b)]))
        log.warning("targets: 미국 현재가 — 나스닥 %s, 야후 일봉 %d/%d종목", err.get("미국") or "빈 응답", len(got), len(need))
        if need and not got:
            why.append(f"미국(나스닥 {err.get('미국') or '빈 응답'})")
    rest = [(r["m"], r["tk"]) for r in con.execute("SELECT DISTINCT m, tk FROM rep WHERE m NOT IN ('kr','us') AND t IS NOT NULL AND d>=?", (lo,))][:300]
    if rest:
        got = run("아시아", lambda: asia([t for _m, t in rest])) or {}
        for m, tk in rest:
            if b := got.get(tk):
                con.execute("INSERT OR REPLACE INTO px VALUES(?,?,?,?)", (m, tk, max(b), b[max(b)]))
        if not got:
            why.append("아시아")
    if con.execute("SELECT 1 FROM cons WHERE m='cn' LIMIT 1").fetchone():
        def cn():
            from bot import world_sectors as ws
            ds = ws.stored_dates("CN_A")
            rs = (ws.load_snapshot("CN_A", max(ds)) or {}).get("rows") if ds else []
            i, j = ws.ROW.index("sym"), ws.ROW.index("close")
            return [("cn", f"{c}.{'SS' if c[:1] in '69' else 'SZ'}", max(ds), r[j]) for r in rs or [] if r[j] and (c := str(r[i]).split(":")[-1])]
        con.executemany("INSERT OR REPLACE INTO px VALUES(?,?,?,?)", run("중국", cn) or [])
    con.commit()
    return "·".join(why)


# ── 셈 ───────────────────────────────────────────────────────────────
def move(t, t0) -> tuple[str, float | None]:
    """(상향|하향|유지|기준 바뀜|'', 변화율 %)."""
    if not t or not t0:
        return "", None
    x = t / t0
    if x > LEAP or x < 1 / LEAP:
        return "기준 바뀜", None
    return ("유지" if abs(x - 1) < .001 else "상향" if x > 1 else "하향"), (x - 1) * 100


def chain(rows: list[dict]) -> list[dict]:
    """한 종목의 줄(오래된 것부터)에 직전 목표가 `p`, 판정 `v`, 변화율 `x` 를 붙인다. 원천이 준 직전 값이 있으면 그것이 먼저다."""
    last: dict[str, float] = {}
    out = []
    for r in rows:
        r = dict(r)
        r["p"] = r["t0"] or last.get(r["fk"])
        r["v"], r["x"] = move(r["t"], r["p"])
        if r["t"] and not r["p"]:
            r["v"] = "첫 목표가"
        if r["t"]:
            last[r["fk"]] = r["t"]
        out.append(r)
    return out


def standing(rows: list[dict], day: str) -> dict[str, dict]:
    """그날 서 있던 증권사별 목표가(최근 `SPAN` 일의 마지막 것)."""
    lo = (date.fromisoformat(day) - timedelta(days=SPAN)).isoformat()
    out: dict[str, dict] = {}
    for r in rows:
        if r["t"] and lo < r["d"] <= day:
            if out.get(r["fk"], {}).get("d", "") <= r["d"]:
                out[r["fk"]] = r
    return out


def mean(xs) -> float | None:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def drift(rows: list[dict], day: str, days: int) -> tuple[float | None, int]:
    """(같은 증권사끼리 견준 목표가 변화율 %, 견준 증권사 수)."""
    a, b = standing(rows, (date.fromisoformat(day) - timedelta(days=days)).isoformat()), standing(rows, day)
    ks = [k for k in a if k in b and move(b[k]["t"], a[k]["t"])[0] != "기준 바뀜"]
    return ((mean(b[k]["t"] for k in ks) / mean(a[k]["t"] for k in ks) - 1) * 100 if ks else None), len(ks)


def upside(t, c) -> float | None:
    """현재가 대비 %. 네 배 넘게 벌어지면 분할 전 목표가일 수 있어 비운다."""
    return (t / c - 1) * 100 if t and c and .25 < t / c < 4 else None


def company(rows: list[dict], day: str, price: float | None) -> dict:
    """회사 한 곳의 요약."""
    s = [r["t"] for r in standing(rows, day).values()]
    avg = mean(s)
    d30, n30 = drift(rows, day, 30)
    lo = (date.fromisoformat(day) - timedelta(days=30)).isoformat()
    new = [r["v"] for r in rows if r["d"] > lo]
    return {"avg": avg, "hi": max(s, default=None), "lo": min(s, default=None), "n": len(s), "x30": d30, "n30": n30, "up": new.count("상향"), "dn": new.count("하향"),
            "u": upside(avg, price), "c": price, "last": rows[-1]["d"] if rows else ""}


def groups(con, since: str) -> dict[tuple[str, str], list[dict]]:
    """최근 리포트가 있는 회사의 모든 줄(오래된 것부터)."""
    out: dict = {}
    for r in con.execute("SELECT r.* FROM rep r JOIN (SELECT DISTINCT m, tk FROM rep WHERE d>=?) USING(m, tk) ORDER BY m, tk, d", (since,)):
        out.setdefault((r["m"], r["tk"]), []).append(dict(r))
    return {k: chain(v) for k, v in out.items()}


def names(con) -> dict[tuple[str, str], str]:
    out = {(r["m"], r["tk"]): r["name"] for r in con.execute("SELECT m, tk, name FROM rep WHERE name<>'' ORDER BY d")}
    try:
        from bot.us_symbol_names import us_symbol_names
        for k, v in (us_symbol_names() or {}).items():
            out.setdefault(("us", str(k).replace(".", "-")), v)
    except Exception as exc:                                     # noqa: BLE001
        log.info("targets: 미국 이름표 없음(%s)", type(exc).__name__)
    return out


def card(tk: str) -> dict:
    """종목 화면의 목표가 카드."""
    m, k = market(tk)
    out = {"ok": True, "m": m, "tk": k, "rows": [], "s": {}, "line": [], "pd": ""}
    if not db_path().exists():
        return out
    with closing(connect()) as con:
        rs = chain([dict(r) for r in con.execute("SELECT * FROM rep WHERE m=? AND tk=? ORDER BY d", (m, k))])
        p = con.execute("SELECT d, c FROM px WHERE m=? AND tk=?", (m, k)).fetchone()
        many = con.execute("SELECT d, avg, hi, lo, n FROM cons WHERE m=? AND tk=? ORDER BY d", (m, k)).fetchall() if not any(r["t"] for r in rs) else []
        if many:                                                 # 증권사별 줄이 없는 나라 — 평균과 그 흐름만
            out["s"], out["pd"] = crowd(con, datetime.now(KST).date()).get((m, k)) or {}, p["d"] if p else ""
            out["cons"] = [list(r) for r in many]
    if not rs or out["s"]:
        return out
    today = datetime.now(KST).date()
    price = p["c"] if p and p["d"] >= (today - timedelta(days=12)).isoformat() else None
    now = standing(rs, today.isoformat())
    out["s"], out["pd"] = company(rs, today.isoformat(), price), p["d"] if price else ""
    out["rows"] = [{**{x: r[x] for x in ("d", "firm", "t", "p", "v", "x", "grade", "g0", "title", "url")}, "now": now.get(r["fk"]) is r, "u": upside(r["t"], price)} for r in reversed(rs[-60:])]
    first = max(date.fromisoformat(rs[0]["d"]), today - timedelta(days=364))
    for i in range(53):
        d = first + timedelta(days=7 * i)
        if d > today:
            break
        s = [r["t"] for r in standing(rs, d.isoformat()).values()]
        if len(s) >= 2:
            out["line"].append([d.isoformat(), mean(s), len(s)])
    return out


# ── 실행 ─────────────────────────────────────────────────────────────
def meta(con, k: str) -> str:
    r = con.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


def last_abroad(con) -> datetime | None:
    """해외 종목의 의견 이력을 마지막으로 받은 때(빈 답은 치지 않는다)."""
    t = con.execute("SELECT max(at) FROM seen WHERE m<>'kr' AND n>0").fetchone()[0]
    return datetime.fromtimestamp(t, KST) if t else None


def sync(now: datetime | None = None, out=print) -> int:
    from bot.feed_health import mark
    now = now or datetime.now(KST)
    today, notes, bad = now.astimezone(KST).date(), {}, 0
    with closing(connect()) as con:
        for name, f in (("kr", lambda: sync_kr(con)), ("us", lambda: sync_own(con)), ("hk", lambda: sync_hk(con, today)), ("cn", lambda: sync_cn(con, today)), ("avg", lambda: sync_avg(con, today)), ("px", lambda: sync_px(con, today, now=now))):
            try:
                got = f()
            except Exception as exc:                             # noqa: BLE001
                log.exception("targets: %s 실패", name)
                con.rollback()
                notes[name], bad = f"처리 중 오류({type(exc).__name__})", bad + 1
                continue
            if name == "kr":
                out(f"🇰🇷 한국 리포트 새로 {got:,}건")
            elif name == "us":
                out(f"🌏 관심·보유 해외 {got[0]}종목 받음 · 실패 {got[1]}{' — ' + got[2] if got[2] else ''}")
                notes["us"] = got[2]
            elif name in ("hk", "cn"):
                out(f"{'🇭🇰 홍콩 리포트 새로' if name == 'hk' else '🇨🇳 중국 회사'} {got:,}")
            elif name == "avg":
                out(f"🌏 일본·대만·유럽 평균 {got[0]}종목 받음 · 실패 {got[1]}{' — ' + got[2] if got[2] else ''}")
                notes["avg"] = "" if got[0] else got[2]
            else:
                out(f"💰 현재가 {'다 받음' if not got else got + ' 못 받음'}")
                notes["px"] = f"{got} 현재가를 못 받아 이전 값으로 견줍니다" if got else ""
        lo = (today - timedelta(days=KEEP)).isoformat()
        con.execute("DELETE FROM rep WHERE d<?", (lo,))
        con.execute("DELETE FROM cons WHERE d<?", (lo,))
        con.execute("DELETE FROM rep WHERE m='us' AND tk GLOB '*-[A-Z][A-Z]'")      # 유럽 종목을 미국 표기로 넣었던 첫날의 줄
        con.execute("INSERT OR REPLACE INTO kv VALUES('notes', ?)", (json.dumps(notes, ensure_ascii=False),))
        con.execute("INSERT OR REPLACE INTO kv VALUES('at', ?)", (now.isoformat(timespec="seconds"),))
        con.commit()
    if bad < 3:
        mark("targets")
    return int(bad >= 3)


def check(out=print) -> int:
    out(f"# targets --check · {sys.executable} · 원천을 부르지 않습니다")
    if not db_path().exists():
        out("❓ 아직 받은 자료가 없습니다 — cd ~/stock && .venv/bin/python -m bot.targets --sync")
        return 2
    today = datetime.now(KST).date()
    with closing(connect()) as con:
        out(f"마지막 실행 {meta(con, 'at')[:16] or '없음'}")
        for m, nm in (("kr", "🇰🇷 한국"), ("us", "🇺🇸 미국"), ("jp", "🇯🇵 일본"), ("hk", "🇭🇰 홍콩"), ("tw", "🇹🇼 대만"), ("cn", "🇨🇳 중국"), ("etc", "🌍 유럽 등")):
            n, t, tk, lo, hi = con.execute("SELECT count(*), count(t), count(DISTINCT tk), min(d), max(d) FROM rep WHERE m=?", (m,)).fetchone()
            if n:
                out(f"  {nm} {n:,}건 · 목표가 있는 것 {t:,}({t / n:.0%}) · {tk:,}종목 · {lo} ~ {hi} · 현재가 {con.execute('SELECT count(*) FROM px WHERE m=?', (m,)).fetchone()[0]:,}종목")
        for m, tk, hi, a in con.execute("SELECT m, count(DISTINCT tk), max(d), min(d) FROM cons GROUP BY m"):
            out(f"  평균 목표가 {m} {tk:,}종목 · {a} ~ {hi}")
        if (r := con.execute("SELECT count(*), count(t) FROM rep WHERE m='us'").fetchone())[0] and not r[1]:
            out("  ⚠️ 미국: 야후가 목표가 칸을 주지 않습니다 — 의견 변화만 나옵니다")
        nm = names(con)
        g = groups(con, (today - timedelta(days=14)).isoformat())
        for k, rs in sorted(g.items(), key=lambda kv: -len(standing(kv[1], today.isoformat())))[:4]:
            p = con.execute("SELECT c FROM px WHERE m=? AND tk=?", k).fetchone()
            s = company(rs, today.isoformat(), p["c"] if p else None)
            if s["avg"]:
                out(f"     {nm.get(k) or k[1]}({k[1]}) 증권사 {s['n']}곳 평균 {s['avg']:,.0f} · 현재가 {s['c'] or 0:,.0f} · 여력 {'—' if s['u'] is None else format(s['u'], '+.1f') + '%'} · 30일 상향 {s['up']} 하향 {s['dn']}")
        for k, v in json.loads(meta(con, "notes") or "{}").items():
            if v:
                out(f"  ⚠️ {k}: {v}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="증권사 목표가")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if a.sync:
        from bot.targets_page import regenerate
        rc = sync()
        regenerate()
        return rc
    return check()


if __name__ == "__main__":
    sys.exit(main())
