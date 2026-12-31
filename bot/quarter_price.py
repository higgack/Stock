"""분기실적분석의 주가 — 최근 1년 등락(나라별 한 번에)과 3년치 월말 값, 그리고 '어떤 신호 뒤에 주가가 올랐나' 채점.

- 등락: 트레이딩뷰 전 종목 표의 1·3·6개월·1년 등락률과 52주 고점. 유럽은 월말 값에서 만든다.
- 월말 값: 한국은 KRX 하루치 전 종목(달마다 한 번), 나머지는 야후 월봉. 종목 화면 그래프와 채점에 쓴다.
- 주가와 실적의 때: 이익이 늘었나 줄었나와 주가(그 나라 가운데 회사 대비)를 **분기가 끝나기 전**과 **끝난 뒤**로 갈라 맞춰 본다. 주가는 대개 실적보다 먼저 움직이므로 한데 섞으면
  '먼저 움직였다'와 '뒤따랐다'를 못 가른다(사용자 2027-01-01).
- 채점: 분기가 끝나고 두 달 뒤(12월 결산은 석 달 뒤) 월말을 '보고서를 다 읽은 때'로 보고, 그 뒤 석 달 주가를 그 나라 가운데 회사와 견준다.
AI 호출 없음. 지금 상장된 회사만 있어 상장폐지된 회사는 채점에 없다.
"""
from __future__ import annotations

import json
import logging
import statistics
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from bot import quarter_report as qr

log = logging.getLogger("bot.quarter_price")
PERF = ("Perf.Y", "Perf.6M", "Perf.3M", "Perf.1M")
COLS = ("name", "close", *PERF, "price_52_week_high")
AGO = (12, 6, 3, 1)                      # `p` 의 순서 — 몇 달 전보다
MONTHS = 49                              # 분기가 끝나기 한 해 전 주가까지 보려고 네 해
DEPTH = "|5y"                            # 야후 월봉을 받은 길이 — 짧게 받아 둔 회사는 한 번 다시 받는다
YRUN = 1500                              # 한 번에 야후 월봉을 받는 회사
FRESH = 28                               # 월봉을 다시 받는 간격(일)
MIN_N = 20                               # 채점에 쓰는 최소 회사 수(신호 하나, 분기 하나)


def tables(con) -> None:
    con.executescript("""
CREATE TABLE IF NOT EXISTS perf(id TEXT PRIMARY KEY, d TEXT, y REAL, h REAL, q REAL, m REAL, top REAL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS px(id TEXT, m TEXT, v REAL, n REAL, PRIMARY KEY(id, m)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pxat(id TEXT PRIMARY KEY, at TEXT) WITHOUT ROWID;""")


def ticker(mk: str, sym: str) -> str:
    """트레이딩뷰 기호 → 이 화면의 종목 표기."""
    ex, _, s = sym.rpartition(":")
    if mk == "US":
        return s.replace(".", "-")
    if mk == "HK":
        return f"{int(s):04d}.HK" if s.isdigit() else s
    return {"JP": f"{s}.T", "TW": f"{s}.{'TWO' if 'TPEX' in ex else 'TW'}", "CN": f"{s}.{'SS' if s[:1] in '69' else 'SZ'}"}.get(mk, s)


# ── 최근 1년 등락 ────────────────────────────────────────────────────────
def scan(mk: str, *, post=None, sleep=time.sleep) -> dict[str, list]:
    """{종목: [1년, 6개월, 3개월, 1개월 등락률, 52주 고점 대비]}"""
    from bot import tv_scanner as tv
    post = post or tv._post
    key, out, at = {"CN": "CN_A"}.get(mk, mk), {}, 0
    cols = list(COLS)
    for _i in range(tv.MAX_PAGES):
        r = post(key, tv.build_query(key, cols, at, tv.PAGE))
        if r.status_code == 400 and (bad := [c for c in tv.unknown_fields(r.text, cols) if c not in ("name", "close")]):
            log.warning("quarter_price: %s 원천이 모르는 열 %s 를 빼고 다시 묻습니다", mk, bad)
            cols = [c for c in cols if c not in bad]
            continue
        r.raise_for_status()
        js = r.json()
        data = js.get("data") or []
        for x in data:
            d = dict(zip(cols, x["d"]))
            hi, c = d.get("price_52_week_high"), d.get("close")
            v = [d.get(k) for k in PERF]
            if any(z is not None for z in v):
                out[ticker(mk, x["s"])] = [None if z is None else round(float(z), 1) for z in v] + [round((c / hi - 1) * 100, 1) if c and hi else None]
        at += len(data)
        if not data or at >= int(js.get("totalCount") or 0):
            break
        sleep(.6)
    return out


def pull_perf(con, mks=("KR", "US", "CN", "JP", "TW", "HK"), *, now=None, get=scan) -> str:
    """나라마다 하루 한 번. 못 받으면 어제 값을 그대로 둔다."""
    tables(con)
    now = now or datetime.now(qr.KST)
    say = []
    for mk in mks:
        d = f"{now:%Y-%m-%d}"
        if qr.meta(con, f"perf:{mk}") >= d:
            continue
        try:
            got = get(mk)
        except Exception as exc:                                     # noqa: BLE001 — 한 나라가 나머지를 막지 않는다
            log.warning("quarter_price: %s 등락을 못 받았습니다(%s: %s)", mk, type(exc).__name__, str(exc)[:120])
            say.append(f"{qr.LAND[mk]} 실패({type(exc).__name__})")
            continue
        if len(got) < 100:
            say.append(f"{qr.LAND[mk]} {len(got)}곳뿐이라 쓰지 않음")
            continue
        con.executemany("INSERT OR REPLACE INTO perf VALUES(?,?,?,?,?,?,?)", [(f"{mk}:{t}", d, *v) for t, v in got.items()])
        qr.meta(con, f"perf:{mk}", d)
        say.append(f"{qr.LAND[mk]} {len(got):,}곳")
    con.commit()
    return " · ".join(say) or "오늘 받음"


# ── 월말 값 ──────────────────────────────────────────────────────────────
def month(d: date, back: int = 0) -> str:
    k = d.year * 12 + d.month - 1 - back
    return f"{k // 12}-{k % 12 + 1:02d}"


def _krx(day: str):
    from bot.daily_inst import _pykrx_stock
    df = _pykrx_stock().get_market_cap_by_ticker(day, market="ALL")
    return {} if df is None or not len(df) else {str(c).zfill(6): (float(r["종가"]), float(r["상장주식수"])) for c, r in df.iterrows() if r["종가"] > 0}


def pull_kr(con, *, now=None, day=_krx, sleep=time.sleep) -> str:
    """끝난 달마다 마지막 거래일의 전 종목 종가와 주식 수."""
    tables(con)
    now = now or datetime.now(qr.KST)
    n = bad = 0
    for i in range(1, MONTHS):
        m = month(now.date(), i)
        if qr.meta(con, f"px:KR:{m}"):
            continue
        end = date(int(m[:4]) + (m[5:] == "12"), int(m[5:]) % 12 + 1, 1)
        got: dict = {}
        for k in range(1, 9):
            d = end - timedelta(days=k)
            if d.weekday() < 5 and len(got := day(f"{d:%Y%m%d}")) >= 1500:
                break
            got = {}
        sleep(1)
        if not got:
            if (bad := bad + 1) >= 2:
                return f"{n}달 받음 · KRX 가 값을 주지 않아 멈춤"
            continue
        con.executemany("INSERT OR REPLACE INTO px VALUES(?,?,?,?)", [(f"KR:{c}", m, v, s) for c, (v, s) in got.items()])
        qr.meta(con, f"px:KR:{m}", str(len(got)))
        n += 1
    return f"{n}달 받음" if n else "빠진 달 없음"


def _bars(tks: list[str]) -> dict[str, dict[str, float]]:
    import yfinance as yf
    df = yf.download(tks, period="5y", interval="1mo", group_by="ticker", threads=True, progress=False, auto_adjust=False)
    if df is None or df.empty:
        return {}
    multi, out = getattr(df.columns, "nlevels", 1) > 1, {}
    have = set(df.columns.get_level_values(0)) if multi else set(tks[:1])
    for t in tks:
        if t in have:
            s = (df[t] if multi else df)["Close"].dropna()
            if len(s) >= 6:
                out[t] = {str(i)[:7]: float(v) for i, v in s.items() if v > 0}
    return out


def pull_yahoo(con, *, now=None, get=_bars, paused=None, cap: int = YRUN, sleep=time.sleep) -> str:
    """큰 회사와 지수에 드는 회사부터. 한 달에 한 번 다시 받는다(분할이 있으면 야후가 옛 값을 고쳐 준다)."""
    from bot.index_members import of
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if paused():
        return "야후 일시정지"
    tables(con)
    now = now or datetime.now(qr.KST)
    old = (now - timedelta(days=FRESH)).isoformat()
    at = dict(con.execute("SELECT id, at FROM pxat"))
    todo = []
    for mk in ("US", "JP", "TW", "HK", "EU", "CN"):
        must = of(mk)
        for i, (t,) in enumerate(con.execute("SELECT tk FROM co WHERE mk=? ORDER BY cap DESC", (mk,)).fetchall()):
            a = at.get(f"{mk}:{t}", "")
            if a < old or not a.endswith(DEPTH):
                todo.append((bool(a), t not in must, i, f"{mk}:{t}", t))
    todo.sort()
    ok = miss = 0
    for i in range(0, min(len(todo), cap), 100):
        part = todo[i:min(i + 100, cap)]
        try:
            got = get([x[4] for x in part])
        except Exception as exc:                                     # noqa: BLE001
            log.warning("quarter_price: 월봉 묶음 실패(%s: %s)", type(exc).__name__, str(exc)[:120])
            got = {}
        if len(got) < len(part) * .3:                                # 요청 제한이면 빈 표로 온다 — '없음' 으로 적지 않는다
            return f"{ok:,}곳 받음 · 야후가 값을 주지 않아 멈춤 · 남은 {len(todo) - ok - miss:,}곳"
        for *_a, cid, t in part:
            for m, v in (got.get(t) or {}).items():
                con.execute("INSERT OR REPLACE INTO px VALUES(?,?,?,NULL)", (cid, m, v))
            con.execute("INSERT OR REPLACE INTO pxat VALUES(?,?)", (cid, now.isoformat() + DEPTH))
            ok, miss = ok + (t in got), miss + (t not in got)
        con.commit()
        sleep(1.5)
    return f"{ok:,}곳 받음" + (f" · 월봉이 없는 {miss}곳" if miss else "") + (f" · 남은 {n:,}곳" if (n := len(todo) - ok - miss) else "")


def adjust(rows: list[tuple[str, float, float | None]]) -> dict[str, float]:
    """[(달, 종가, 주식 수)] → {달: 지금 주식 기준 종가}. 주식 수가 크게 바뀐 달에 주가가 거꾸로 같은 배수만큼 움직였으면 분할·병합·무상증자다."""
    out, k, nxt = {}, 1.0, None
    for m, v, n in sorted(rows, reverse=True):
        if nxt and n and nxt[1]:
            r, p = nxt[1] / n, nxt[0] / v
            if (r >= 1.3 or r <= .77) and .6 <= r * p <= 1.6 and abs(r * p - 1) < abs(p - 1):
                k *= r
        out[m] = v / k
        nxt = (v, n)
    return out


def paths(con, mk: str) -> dict[str, dict[str, float]]:
    """{종목: {달: 값}}"""
    tables(con)
    raw: dict[str, list] = defaultdict(list)
    for i, m, v, n in con.execute("SELECT id, m, v, n FROM px WHERE id>=? AND id<?", (f"{mk}:", f"{mk};")):
        raw[i[len(mk) + 1:]].append((m, v, n))
    return {t: adjust(r) for t, r in raw.items()}


def recent(con, mk: str, px: dict, *, now=None) -> dict[str, list]:
    """{종목: [1년, 6개월, 3개월, 1개월, 고점 대비]} — 등락표가 없는 종목은 월말 값에서 만든다(고점은 월말 가운데 가장 높은 값)."""
    tables(con)
    now = (now or datetime.now(qr.KST)).date()
    lim = (now - timedelta(days=7)).isoformat()
    out = {i[len(mk) + 1:]: [y, h, q, m, top] for i, d, y, h, q, m, top in con.execute("SELECT * FROM perf WHERE id>=? AND id<?", (f"{mk}:", f"{mk};")) if d >= lim}
    for t, p in px.items():
        if t in out or not p:
            continue
        last = max(p)
        if last < month(now, 1):
            continue
        ld = date(int(last[:4]), int(last[5:]), 1)
        v = [round((p[last] / b - 1) * 100, 1) if (b := p.get(month(ld, k))) else None for k in AGO]
        yr = [x for m, x in p.items() if m >= month(ld, 12)]
        if any(x is not None for x in v):
            out[t] = v + [round((p[last] / max(yr) - 1) * 100, 1)]
    return out


# ── 회사마다: 실적과 주가의 방향 · 몸값 ──────────────────────────────────────
def read_month(e: str) -> str:
    """보고서를 다 읽었다고 볼 달의 말. 분기 끝 두 달 뒤, 결산 분기는 석 달 뒤."""
    d = qr._d(e) - timedelta(days=10)
    return month(d, -(3 if d.month == 12 else 2))


def drift(px: dict[str, dict[str, float]]):
    """그 나라 가운데 회사의 등락(%)을 내는 함수 (달, 달) → 값. 값이 있는 회사가 스물이 안 되면 None."""
    memo: dict = {}

    def f(a: str, b: str) -> float | None:
        if (a, b) not in memo:
            v = [(p[b] / p[a] - 1) * 100 for p in px.values() if p.get(a) and p.get(b)]
            memo[(a, b)] = statistics.median(v) if len(v) >= MIN_N else None
        return memo[(a, b)]
    return f


def beat(p: dict[str, float], mid, a: str, b: str) -> float | None:
    """그 사이 주가가 가운데 회사보다 몇 %p 앞섰나."""
    m = mid(a, b) if p.get(a) and p.get(b) else None
    return None if m is None else (p[b] / p[a] - 1) * 100 - m


def qmonth(e: str) -> date:
    return (qr._d(e) - timedelta(days=10)).replace(day=1)


def better(vs, x: str, y: str | None) -> bool | None:
    """이익(없으면 매출)이 1년 전보다 늘었나."""
    for k in ("op", "ni", "rev"):
        u, w = qr.flow(vs.get(k, {}), x), qr.flow(vs.get(k, {}), y) if y else None
        if u is not None and w is not None and u != w:
            return u > w
    return None


def match(vs, e: str, p: dict[str, float], mid) -> list[int] | None:
    """[먼저 맞은 횟수, 견준 횟수, 뒤에 맞은 횟수, 견준 횟수] — 분기마다 이익이 1년 전보다 늘었나와 주가가 가운데 회사를 앞섰나.
    '먼저' = 분기가 끝나기까지 여섯 달(실적을 아무도 모를 때), '뒤에' = 끝난 뒤 석 달(실적이 나오는 때)."""
    if not p or qr.step(vs) != 3:
        return None
    ends = sorted({x for d in vs.values() for (_s, x) in d})
    n = [0, 0, 0, 0]
    for i in range(12):
        x = qr.near(ends, e, 3 * i) if i else e
        up = better(vs, x, qr.near(ends, x, 12)) if x else None
        if up is None:
            continue
        q = qmonth(x)
        for k, a, b in ((0, 6, 0), (2, 0, -3)):
            g = beat(p, mid, month(q, a), month(q, b))
            if g:
                n[k] += up == (g > 0)
                n[k + 1] += 1
    return n if n[1] >= 4 else None


def habit(m: list[int] | None) -> str:
    """이 회사 주가의 버릇 — lead 먼저 · lag 뒤따름 · both 앞뒤로 함께 · none 따로 · '' 가를 수 없음(횟수가 적거나 어중간함)."""
    if not m or m[1] < 5 or m[3] < 4:
        return ""
    a, b = m[0] / m[1], m[2] / m[3]
    if a >= .7 and a - b >= .2:
        return "lead"
    if b >= .7 and b - a >= .2:
        return "lag"
    return "both" if min(a, b) >= .7 else "none" if max(a, b) <= .4 else ""


HABIT = {"lead": "주가가 실적보다 먼저 움직이는 편", "lag": "실적이 나온 뒤에 따라가는 편", "both": "실적 앞뒤로 함께 움직이는 편", "none": "실적과 따로 노는 편"}


def ttm(vs, e: str) -> float | None:
    """그 분기까지 네 분기 순이익."""
    ends = sorted({x for d in vs.values() for (_s, x) in d})
    v = [qr.flow(vs.get("ni", {}), x) if (x := e if not i else qr.near(ends, e, 3 * i)) else None for i in range(4)]
    return sum(v) if None not in v else None


def price_tag(vs, e: str, cap: float | None, y: float | None) -> list | None:
    """[지금 PER, 1년 전 PER] — 네 분기 순이익으로. 1년 전 시가총액은 지금 시가총액을 1년 등락으로 되돌린 값(주식 수가 그대로라고 본다)."""
    if not cap or qr.step(vs) != 3:
        return None
    a = ttm(vs, e)
    ends = sorted({x for d in vs.values() for (_s, x) in d})
    old = qr.near(ends, e, 12)
    b = ttm(vs, old) if old else None
    f = lambda c, n: round(c / n, 1) if n and n > 0 and .5 < c / n < 500 else None      # noqa: E731
    now, was = f(cap, a), f(cap / (1 + y / 100), b) if y is not None and y > -95 else None
    return [now, was] if now else None


def chart(con, cid: str, e: str) -> dict:
    """회사 하나의 그림 재료 — {"px": [[달, 값]], "qs": [[분기 이름, 읽은 달, 매출, 영업이익]]}. 읽기만 한다."""
    import sqlite3
    try:
        p = adjust(con.execute("SELECT m, v, n FROM px WHERE id=?", (cid,)).fetchall())
    except sqlite3.OperationalError:                                 # 주가를 아직 한 번도 받지 않았다
        p = {}
    vs: dict = defaultdict(dict)
    for k, s, x, v in con.execute("SELECT item, s, e, v FROM val WHERE id=? AND item IN ('rev','op','ni')", (cid,)):
        vs[k][(s, x)] = v
    n = qr.step(vs)
    lo, hi = (75, 119) if n == 3 else (165, 200)
    ends = sorted({x for d in vs.values() for (_s, x) in d})
    qs = []
    for i in range(36 // n):
        x = qr.near(ends, e, n * i) if i else e
        z = [qr.flow(vs.get(k, {}), x, lo, hi) for k in ("rev", "op")] if x else []
        if any(v is not None for v in z):
            qs.append([qr.label(x) if n == 3 else f"{x[2:4]}년 {int(x[5:7])}월까지", x[:7], *z])
    return {"px": [[m, float(f"{v:.5g}")] for m, v in sorted(p.items())], "qs": qs[::-1]}


def _word(v: float) -> str:
    return "제자리였습니다" if abs(v) < 3 else f"{qr._pct(v)} {'올랐' if v > 0 else '내렸'}습니다"


LATE = {"lead": "이 회사는 주가가 먼저 움직이는 편이라, 덜 비친 것이기보다 다음 실적이 꺾일 것을 미리 본 것일 수 있습니다",
        "lag": "이 회사는 실적이 나온 뒤에 움직이는 편이라, 좋아진 실적이 아직 덜 비쳤을 수 있습니다",
        "": "주가는 실적보다 먼저 움직일 때가 많아, 아직 덜 비친 것인지 다음 실적이 꺾일 것을 미리 본 것인지는 이 숫자만으로 가를 수 없습니다"}


def talk(x: dict, mid: list) -> str:
    """한 줄 해석에 덧붙이는 말 — 직전 분기와 견준 것, 주가가 실적을 따라갔나, 지난 분기들의 방향."""
    out = []
    rq, oq = qr.grow(x["rev"][0], x["rev"][1]), qr.grow(x["op"][0], x["op"][1])
    was = "직전 반기" if x.get("n") == 6 else "직전 분기"
    move = lambda v: "비슷했고" if abs(v) < 2 else f"{qr._pct(v)} " + ("늘었고" if v > 0 else "줄었고")      # noqa: E731
    end = lambda s: s.replace("비슷했고", "비슷했습니다").replace("었고", "었습니다")                       # noqa: E731
    op = x["op"]
    turn = "" if op[0] is None or op[1] is None else "흑자로 돌아섰습니다" if op[0] > 0 >= op[1] else "적자로 돌아섰습니다" if op[0] <= 0 < op[1] else end(move(oq)) if oq is not None and op[0] > 0 else "여전히 적자입니다"
    if rq is not None and (x["rev"][0] or 0) > 0:
        out.append(f"{was}보다는 매출이 {move(rq)} 영업이익은 {turn}" if turn else f"{was}보다는 매출이 {end(move(rq))}")
    elif turn:
        out.append(f"{was}보다는 영업이익이 {turn}")
    p = x.get("p") or [None] * 5
    k = 1 if p[1] is not None and mid[1] is not None else 0
    if p[k] is not None and mid[k] is not None:
        gap, oy = p[k] - mid[k], qr.grow(op[0], op[2])
        h = habit(x.get("mat"))
        up = op[0] is not None and op[2] is not None and op[0] > op[2] and (x["rev"][0] or 0) >= (x["rev"][2] or 0)
        dn = op[0] is not None and op[2] is not None and op[0] < op[2]
        s = f"주가는 {'여섯 달' if k else '1년'} 새 {_word(p[k])}"
        if up and (oy is None or oy >= 10) and gap <= -5:
            s = s[:-1 * len("습니다")] + f"고 같은 나라 가운데 회사({mid[k]:+.0f}%)에 뒤졌습니다. " + LATE.get(h, LATE[""]) if s.endswith("습니다") else s
        elif dn and gap >= 10:
            s = s[:-1 * len("습니다")] + f"고 가운데 회사({mid[k]:+.0f}%)를 앞서, 다음 실적이 나아질 것을 먼저 본 모습입니다"
        out.append(s)
    if x.get("mat") and x["mat"][1] >= 5:
        a, n, b, m = x["mat"]
        t = f"지난 {n}개 분기에서 이익과 주가(가운데 회사 대비)의 방향이 맞은 것은 분기가 끝나기 전 여섯 달에 {a}번"
        t += "" if m < 4 else f", 끝난 뒤 석 달에 {b}번" if m == n else f", 끝난 뒤 석 달에 {m}번 중 {b}번"
        out.append(f"{t}입니다" + (f" ({HABIT[h]})" if (h := habit(x["mat"])) else ""))
    return ". ".join(out) + "." if out else ""


# ── 채점: 어떤 신호 뒤에 주가가 올랐나 ────────────────────────────────────────
FACT = (  # 이름, 값을 내는 함수(클수록 '좋은 쪽'으로 세운 값), 설명
    ("rev", "매출 증가율", lambda x, m: qr.grow(x["rev"][0], x["rev"][2])),
    ("speed", "성장이 빨라진 폭", lambda x, m: a - b if None not in ((s := qr.speed(x))) and (a := s[0]) is not None and (b := s[1]) is not None else None),
    ("op", "영업이익 증가율", lambda x, m: qr.grow(x["op"][0], x["op"][2])),
    ("mar", "영업이익률이 좋아진 폭", lambda x, m: a - b if (a := qr.margin(x["op"][0], x["rev"][0])) is not None and (b := qr.margin(x["op"][2], x["rev"][2])) is not None and abs(a) < 100 and abs(b) < 100 else None),
    ("opq", "영업이익의 직전 분기 대비", lambda x, m: qr.grow(x["op"][0], x["op"][1])),
    ("inv", "재고가 매출보다 느리게 는 정도", lambda x, m: qr.grow(x["rev"][0], x["rev"][1]) - g if (g := qr.grow(x["inv"][0], x["inv"][1])) is not None and qr.grow(x["rev"][0], x["rev"][1]) is not None else None),
    ("mom", "보고서 앞 여섯 달 주가", lambda x, m: m))


WIN = ((12, 9), (9, 6), (6, 3), (3, 0), (0, -3), (-3, -6))      # 분기가 끝난 달에서 몇 달 전 ~ 몇 달 전(음수 = 뒤)


def timing(vals: dict, px: dict, lq: str, back: int) -> dict:
    """주가가 실적보다 얼마나 먼저 움직였나.
    "t": 석 달 칸마다 [이익이 는 회사 − 준 회사의 주가 차이(%p, 분기 평균), 는 쪽이 앞선 분기, 잰 분기] — 칸이 겹치지 않아 차이가 **언제** 벌어졌는지 보인다.
    "late"·"led": 이익이 10% 넘게 늘었는데 주가가 여섯 달 동안 가운데 회사에 5%p 넘게 뒤진·앞선 경우의 [횟수, 두 분기 안에 이익이 1년 전보다 준 비율(%), 뒤이은 석 달 주가(가운데 회사 대비 %p)]."""
    mid, got, seen = drift(px), defaultdict(list), {"late": [], "led": []}
    for i in range(back):
        e = qr.back(lq, i)
        q = qmonth(e)
        side: dict[bool, list] = {True: [], False: []}
        for t, vs in vals.items():
            ends = sorted({x for d in vs.values() for (_s, x) in d})
            x = min(ends, key=lambda z: abs((qr._d(z) - qr._d(e)).days), default=None)
            if not x or abs((qr._d(x) - qr._d(e)).days) > 31 or (up := better(vs, x, qr.near(ends, x, 12))) is None:
                continue
            side[up].append(px[t])
            if not up:
                continue
            u, w = (qr.flow(vs.get("op", {}), z) for z in (x, qr.near(ends, x, 12)))
            m0 = read_month(x)
            d0 = date(int(m0[:4]), int(m0[5:]), 1)
            g, nxt = beat(px[t], mid, month(d0, 6), m0), beat(px[t], mid, m0, month(d0, -3))
            later = [better(vs, z, qr.near(ends, z, 12)) if (z := qr.near(ends, x, -3 * k)) else None for k in (1, 2)]
            if u is None or not w or w <= 0 or u < w * 1.1 or g is None or nxt is None or None in later or abs(g) < 5:
                continue
            seen["led" if g > 0 else "late"].append((False in later, nxt))
        if min(map(len, side.values())) < MIN_N:
            continue
        for k, (a, b) in enumerate(WIN):
            v = [[(p[y] / p[z] - 1) * 100 for p in side[s] if p.get(z := month(q, a)) and p.get(y := month(q, b))] for s in (True, False)]
            if min(map(len, v)) >= MIN_N:
                got[k].append(statistics.median(v[0]) - statistics.median(v[1]))
    out = {"t": [[round(statistics.mean(got[k]), 1), sum(z > 0 for z in got[k]), len(got[k])] if got[k] else None for k in range(len(WIN))]}
    return out | {k: [len(v), round(sum(a for a, _r in v) / len(v) * 100), round(statistics.median(r for _a, r in v), 1)] for k, v in seen.items() if len(v) >= MIN_N}


def score(con, mk: str, px: dict | None = None, *, last: str = "", back: int = 9) -> dict:
    """{"s": {신호: [회사 수, 석 달 뒤 초과 등락 가운데 값, 이긴 분기, 잰 분기]}, "f": [[이름, 위 1/5, 아래 1/5, 위가 이긴 분기, 잰 분기, 회사 수]], "q": [분기 이름]}"""
    px = px if px is not None else paths(con, mk)
    vals: dict = defaultdict(lambda: defaultdict(dict))
    for i, k, s, e, v in con.execute("SELECT id, item, s, e, v FROM val WHERE id>=? AND id<?", (f"{mk}:", f"{mk};")):
        if i[len(mk) + 1:] in px:
            vals[i[len(mk) + 1:]][k][(s, e)] = v
    ind = {i[len(mk) + 1:]: d for i, d in con.execute("SELECT id, ind FROM co WHERE mk=?", (mk,))}
    last = last or max((e for (e,) in con.execute("SELECT DISTINCT e FROM co WHERE mk=? AND e<>''", (mk,))), default="")
    sig: dict[str, list] = defaultdict(list)
    fac: dict[str, list] = defaultdict(list)
    used = []
    if not last:
        return {"s": {}, "f": [], "q": [], "l": {"t": [None] * len(WIN)}}
    lq = qr.back(qr.qend(*qr.yq((qr._d(last) - timedelta(days=45)).isoformat())), 0)
    for i in range(back):
        e = qr.back(lq, i)
        m0 = read_month(e)
        d0 = date(int(m0[:4]), int(m0[5:]), 1)
        m1, mb = month(d0, -3), month(d0, 6)
        rows = []
        for t, vs in vals.items():
            p = px[t]
            a, b = p.get(m0), p.get(m1)
            if not a or not b:
                continue
            ends = {x for d in vs.values() for (_s, x) in d}
            x_ = min(ends, key=lambda z: abs((qr._d(z) - qr._d(e)).days), default=None)
            if not x_ or abs((qr._d(x_) - qr._d(e)).days) > 46 or x_ > e and (qr._d(x_) - qr._d(e)).days > 31:
                continue
            x = qr.row(vs, x_)
            if qr.grow(x["rev"][0], x["rev"][2]) is None:
                continue
            x["ind"] = ind.get(t, "")
            rows.append((x, (b / a - 1) * 100, (a / c - 1) * 100 if (c := p.get(mb)) else None))
        if len(rows) < 100:
            continue
        used.append(qr.label(e))
        mid = statistics.median(r for _x, r, _m in rows)
        by: dict[str, list] = defaultdict(list)
        for x, r, _m in rows:
            for k in qr.signals(x):
                by[k].append(r - mid)
        for k, rs in by.items():
            if len(rs) >= MIN_N:
                sig[k].append((len(rs), statistics.median(rs)))
        for k, _n, fn in FACT:
            v = sorted(((z, r - mid) for x, r, m in rows if (z := fn(x, m)) is not None), key=lambda z: z[0])
            n = len(v) // 5
            if n >= MIN_N:
                fac[k].append((statistics.median(r for _z, r in v[-n:]), statistics.median(r for _z, r in v[:n]), len(v)))
    f = [[name, round(statistics.mean(a for a, _b, _n in fac[k]), 1), round(statistics.mean(b for _a, b, _n in fac[k]), 1), sum(a > b for a, b, _n in fac[k]), len(fac[k]), sum(n for *_z, n in fac[k])] for k, name, _fn in FACT if fac.get(k)]
    return {"s": {k: [sum(n for n, _v in v), round(statistics.mean(z for _n, z in v), 1), sum(z > 0 for _n, z in v), len(v)] for k, v in sig.items()}, "f": sorted(f, key=lambda x: x[2] - x[1]), "q": used, "l": timing(vals, px, lq, back)}


def score_path(mk: str):
    return qr.db_path().with_name(f"quarter_report_score_{mk}.json")


def scores(mk: str) -> dict:
    try:
        return json.loads(score_path(mk).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sync(con, *, now=None, out=print) -> None:
    """하루 한 번 — 등락, 월말 값, 채점."""
    for name, fn in (("등락", pull_perf), ("한국 월말 값", pull_kr), ("해외 월봉", pull_yahoo)):
        try:
            s = fn(con, now=now)
        except Exception as exc:                                     # noqa: BLE001 — 주가를 못 받아도 실적은 싣는다
            log.exception("quarter_price: %s 실패", name)
            s = f"실패({type(exc).__name__})"
        con.commit()
        qr.meta(con, f"run:주가 {name}", f"{datetime.now(qr.KST).isoformat(timespec='minutes')}|{s}")
        out(f"주가 {name}: {s}")
    for mk in qr.MKS:
        try:
            r = score(con, mk)
            p = score_path(mk)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            tmp.replace(p)
            if r["q"]:
                out(f"채점 {qr.LAND[mk]}: {len(r['q'])}개 분기({r['q'][-1]}~{r['q'][0]}) · 신호 {len(r['s'])}가지")
        except Exception:                                            # noqa: BLE001
            log.exception("quarter_price: %s 채점 실패", mk)
