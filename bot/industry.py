"""🏭 산업분석 — 산업마다 '누가 무엇을 만들고, 마진이 넓은가, 설비가 늘고 주는가' 를 같은 틀(`bot.chain_map`)로 본다.

목록은 `bot.industry_catalog`(등록부)와 산업별 파일(`bot.industry_petro` …)에 있다. 날마다 07:30 에 화면을 다시 그리고(외부 호출 0),
산업마다 일주일에 한 번(수요일 또는 토요일)만 원문 대조·공시·회사 실적·새 소식 찾기(Claude 구독, 산업마다 한 번)를 한다. 단가는 `trade.unit_price` 가 관세청에서 받아 둔 것을 읽는다.

  cd ~/stock && .venv/bin/python -m bot.industry --check
"""
from __future__ import annotations

import argparse
import logging
import re
import sqlite3
import statistics
import time
from datetime import datetime, timedelta
from pathlib import Path

from bot.chain_map import KST, RANK, STAGES, Chain, _meta, digest_all, market
from bot.industry_catalog import Industry, Margin, Price, industries, side
from bot.period import mostly, span

log = logging.getLogger("bot.industry")
SCAN_DAYS = (1, 2, 3, 4, 5, 6)    # 화~일 — 월요일은 AI 5단·휴머노이드·전문가뷰(사용자 2026-12-30 "6일로 나눠서 화~일로 순서대로, 매일 아침 07:30")
# 조사 차례 — 앞에서부터 넷씩 화·수·목·금·토·일. 여기 없는 새 산업은 맨 뒤에 붙는다.
ORDER = ("semi", "chip", "cell", "power",  "def", "auto", "ship", "bio",  "parts", "net", "energy", "med",
         "fin", "build", "petro", "metal",  "cos", "food", "shop", "play",  "wear", "logi", "env", "agri")
MAX_RUN = 6                       # 하루 몫은 넷이고 둘은 밀린 것을 따라잡는 자리. 한 실행에 조사할 산업 수 — 하나가 길어야 25분이고 매출 채우기 25분을 더해도 서비스 시간 상한(3시간 30분) 안에 끝난다
FIRST = "2015-01"
MIN_KG = 500_000                  # 한 달 수출이 이보다 적으면 단가가 몇 건에 흔들려 값으로 쓰지 않는다
MIN_N = 5
FILL_SEC = 1500                   # 하루에 매출 채우기에 쓰는 시간(초)


class IndustryChain(Chain):
    """매출과 함께 영업이익도 남긴다 — 원가 산업은 매출 증가가 값이 오른 탓일 수 있다."""

    def __init__(self, y: Industry):
        super().__init__(y.topic)
        self.Y, self.LABELS, self.STEPS = y, STAGES | y.labels, y.steps
        self._says = {k: re.compile(v, re.I) for k, v in y.says.items()}

    def grade(self, quote: str, stage: str) -> str:                      # type: ignore[override]
        for s in ("sales", "order", "test"):
            if RANK[stage] >= RANK[s] and self._says[s].search(quote):
                return s
        return "plan"

    def num_path(self) -> Path:
        return Path.home() / ".tradingagents" / "industry" / "num.db"

    def num_connect(self) -> sqlite3.Connection:
        con = super().num_connect()
        con.execute("CREATE TABLE IF NOT EXISTS op(tk TEXT PRIMARY KEY, label TEXT, op REAL, rev REAL, op0 REAL, rev0 REAL, at TEXT)")
        return con

    def numbers(self, tk: str) -> tuple:
        """매출 한 줄을 돌려주고 같은 표의 영업이익을 따로 적는다."""
        rows = (nets if self.Y.net else quarters)(tk)
        cur, old = rows[0], rows[1]
        con = self.num_connect()
        try:
            with con:
                if cur[2] is not None:
                    con.execute("INSERT OR REPLACE INTO op VALUES(?,?,?,?,?,?,?)", (tk, cur[0], cur[2], cur[1], old[2] if old else None, old[1] if old else None, datetime.now(KST).isoformat(timespec="minutes")))
                else:                                                    # 새 분기에 영업이익 칸이 없으면 옛 분기 값이 남아 매출과 짝이 안 맞는다
                    con.execute("DELETE FROM op WHERE tk=?", (tk,))
        finally:
            con.close()
        from bot.consumer_growth import pct
        return cur[0], cur[1], cur[3], pct(cur[1], old[1]) if old else cur[5] if len(cur) > 5 else None, cur[4]

    def payload(self, now: datetime | None = None) -> dict:
        d = super().payload(now)
        con = self.num_connect()
        try:
            op = {r[0]: r[1:] for r in con.execute("SELECT tk, label, op, rev, op0, rev0 FROM op")}
        finally:
            con.close()
        for c in d["cos"]:
            r = op.get(c["t"])
            c["op"] = None if not r or not r[2] else [r[0], r[1], round(r[1] / r[2] * 100, 1), round(r[3] / r[4] * 100, 1) if r[3] is not None and r[4] else None]
        return d


def nets(tk: str) -> tuple:
    """quarters 와 같은 꼴 — 매출 자리에 순이익(한국은 지배주주 몫이 두 분기 모두 있을 때 그것), 영업이익은 비운다."""
    if tk.endswith((".KS", ".KQ")):
        from bot.dart_client import dart_ready, get_dart
        from bot.dart_quarterly import get_quarterly_series
        dart = get_dart()
        if not dart_ready(dart):
            raise LookupError("DART 인증키 없음")
        qs = [q for q in get_quarterly_series(dart, tk, n=5) or [] if (q.get("financials") or {}).get("당기순이익") is not None]
        if not qs:
            raise LookupError("분기 순이익 없음")
        q = qs[-1]
        old = next((p for p in qs if (p["year"], p["quarter"]) == (q["year"] - 1, q["quarter"])), None)
        two = [x for x in (q, old) if x]
        k = "지배주주순이익" if all(x["financials"].get("지배주주순이익") is not None for x in two) else "당기순이익"
        return tuple((x["label"], float(x["financials"][k]), None, "KRW", "DART") if x else None for x in (q, old))
    from bot.abroad_quarters import latest
    return latest(tk, net=True)


def quarters(tk: str) -> tuple:
    """(최근 분기, 한 해 전 같은 분기 또는 None) — 각각 (기간, 매출, 영업이익, 통화, 출처[, 옛 칸 없이 증가율만 받은 나라의 전년비])."""
    if tk.endswith((".KS", ".KQ")):
        from bot.dart_client import dart_ready, get_dart
        from bot.dart_quarterly import get_quarterly_series
        dart = get_dart()
        if not dart_ready(dart):
            raise LookupError("DART 인증키 없음")
        qs = [q for q in get_quarterly_series(dart, tk, n=5) or [] if (q.get("financials") or {}).get("매출")]
        if not qs:
            raise LookupError("분기 매출 없음")

        def row(q):
            f = q["financials"]
            return q["label"], float(f["매출"]), None if f.get("영업이익") is None else float(f["영업이익"]), "KRW", "DART"
        q = qs[-1]
        old = next((p for p in qs if (p["year"], p["quarter"]) == (q["year"] - 1, q["quarter"])), None)
        return row(q), row(old) if old else None
    if market(tk) in ("US", "TW"):                                # 공시 원본(SEC·대만 거래소). 야후는 분기 손익을 자주 빈칸으로 준다(서버 실측 2026-12-26)
        from bot.longfin import pair
        a, b = pair(tk)
        return tuple((r[0][:7], r[2], r[3], r[5], r[6]) if r else None for r in (a, b))
    from bot.abroad_quarters import latest
    return latest(tk)


ALL: dict[str, IndustryChain] = {y.key: IndustryChain(y) for y in industries()}


def refresh() -> None:
    """화면에서 새로 넣거나 뺀 업종을 이 프로세스의 목록에 맞춘다."""
    now = {y.key: y for y in industries()}
    for k in [k for k in ALL if k not in now]:
        del ALL[k]
    for k, y in now.items():
        if k not in ALL or k not in ORDER and ALL[k].Y != y:
            ALL[k] = IndustryChain(y)


# ── 마진 ─────────────────────────────────────────────────────────────
def _months(a: str, b: str) -> list[str]:
    out, (y, m) = [], (int(a[:4]), int(a[5:]))
    while f"{y}-{m:02d}" <= b:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _unit(rows: list[dict[str, tuple[int, int]]], ms: list[str]) -> list[float | None]:
    """달마다 톤당 달러. 여러 품목이면 금액·중량을 더해서 나눈다."""
    out: list[float | None] = []
    for m in ms:
        u, k = sum(r.get(m, (0, 0))[0] for r in rows), sum(r.get(m, (0, 0))[1] for r in rows)
        out.append(round(u / k * 1000) if k >= MIN_KG else None)
    return out


def margins(mg: Margin, got: dict) -> dict | None:
    """제품 수출단가 − 원료 수입단가. 원료가 있는 가장 최근 달이 기준이고, 그 달 값이 없는 제품은 비워 둔다."""
    base = got.get(mg.code) or {}
    ym = max((m for m, (_u, k) in base.items() if k >= MIN_KG), default="")
    if not ym:
        return None
    ms = _months(FIRST, ym)
    b = _unit([base], ms)
    rows = []
    for p in mg.items:
        v = _unit([got.get(("exp", c)) or {} for c in p.codes], ms)
        sp = [None if x is None or y is None else x - y for x, y in zip(v, b, strict=True)]
        old = [x for x in sp if x is not None]
        at = (lambda s, n: s[-1 - n] if len(s) > n else None)
        now, was = at(sp, 0), at(sp, 12)

        def ch(n, v=v):
            x, y = at(v, 0), at(v, n)
            return round((x - y) / y * 100, 1) if x is not None and y else None
        rows.append({"k": p.key, "g": p.group, "n": p.name, "p": p.part, "v": v, "now": at(v, 0), "m": ch(1), "y": ch(12), "sp": now, "sp0": was,
                     "pos": round(sum(x < now for x in old) / (len(old) - 1) * 100) if now is not None and len(old) >= 36 else None,
                     "avg": round(statistics.mean(old)) if len(old) >= 36 else None})
    if not any(r["now"] is not None for r in rows):
        return None
    return {"base": mg.base, "note": mg.note, "ms": ms, "b": b, "ym": ym, "rows": rows, "say": verdict(mg.base, rows, ym)}


def verdict(base: str, rows: list[dict], ym: str = "") -> str:
    xs = [r for r in rows if r["avg"] is not None and r["sp"] is not None]
    if len(xs) < MIN_N:
        return "제품 단가를 아직 모으는 중입니다."
    lo = sum(r["sp"] < r["avg"] for r in xs)
    s = (f"{ym[2:4]}년 {int(ym[5:])}월 통관 기준 " if ym else "") + f"{len(xs)}개 제품 가운데 {lo}개의 마진이 2015년 이후 평균보다 좁습니다."
    ys = [r for r in xs if r["sp0"] is not None]
    if ys:
        up, dn = max(ys, key=lambda r: r["sp"] - r["sp0"]), min(ys, key=lambda r: r["sp"] - r["sp0"])
        if up["sp"] > up["sp0"]:
            s += f" 1년 전보다 가장 넓어진 제품은 {up['n']}({up['sp'] - up['sp0']:+,}달러)"
            s += f", 가장 좁아진 제품은 {dn['n']}({dn['sp'] - dn['sp0']:+,}달러)입니다." if dn["sp"] < dn["sp0"] else "입니다."
        else:
            s += f" 1년 전보다 넓어진 제품이 없고, 가장 좁아진 것은 {dn['n']}({dn['sp'] - dn['sp0']:+,}달러)입니다."
    return s


# ── 수출 ─────────────────────────────────────────────────────────────
def _yoy(a: float, b: float) -> float | None:
    return round((a / b - 1) * 100, 1) if b else None


def flows(items: tuple[Price, ...], got: dict, memo: dict | None = None) -> dict | None:
    """최근 석 달 금액을 1년 전과 견주고, 그 차이를 물량(무게)과 단가로 가른다. 달마다 들쭉날쭉해 석 달을 묶는다."""
    ym = max((m for v in got.values() for m in v), default="")
    if not ym:
        return None
    ms, rows = _months(FIRST, ym), []
    for p in items:
        src = [got.get(side(c)) or {} for c in p.codes]
        r = {"k": p.key, "g": p.group, "n": p.name, "p": p.part, "imp": int(p.codes[0].startswith("<")), "u": [], "w": [], "now": None, "d": None, "y": None, "q": None, "c": None, "pos": None,
             "from": 0, "memo": " ".join(dict.fromkeys(memo[c] for c in p.codes if c in (memo or {})))}
        rows.append(r)
        if not any(src):
            continue
        us, ks = ([sum(s.get(m, (0, 0))[i] for s in src) for m in ms] for i in (0, 1))
        r["u"], r["w"] = [round(u / 1e6, 2) for u in us], [round(u / k, 2) if k else None for u, k in zip(us, ks, strict=True)]
        r["from"] = next((i for i, x in enumerate(us) if x), 0)
        if max(m for v in src for m in v) < ym:                      # 새 달을 아직 못 받은 품목 — 0 으로 읽으면 수출이 끊긴 것처럼 보인다
            continue
        roll = [sum(us[i - 2:i + 1]) for i in range(2, len(us))]
        r["now"] = round(roll[-1] / 1e6, 1)
        if len(us) >= 15 and roll[-13]:
            k1, k0 = sum(ks[-3:]), sum(ks[-15:-12])
            r["d"], r["y"], r["q"] = round((roll[-1] - roll[-13]) / 1e6, 1), _yoy(roll[-1], roll[-13]), _yoy(k1, k0)
            r["c"] = _yoy(roll[-1] / k1, roll[-13] / k0) if k1 and k0 else None
        old = roll[next(i for i, x in enumerate(us) if x):]           # 첫 수출이 있는 달부터 — 앞의 반쪽 석 달은 뺀다
        r["pos"] = round(sum(x < roll[-1] for x in old) / (len(old) - 1) * 100) if len(old) >= 36 else None
    return {"ms": ms, "ym": ym, "rows": rows, "say": flow_say(rows, ym)}


def _split(r: dict) -> str:
    return f"{r['n']}({r['y']:+.0f}%, 물량 {r['q']:+.0f}%·단가 {r['c']:+.0f}%)" if r["q"] is not None and r["c"] is not None else f"{r['n']}({r['y']:+.0f}%)"


def flow_say(rows: list[dict], ym: str = "") -> str:
    xs = [r for r in rows if r["y"] is not None and not r["imp"]]
    if not xs:
        return "품목별 수출을 아직 모으는 중입니다."
    n = sum(r["d"] > 0 for r in xs)
    s = f"{span(ym) if ym else '최근 석 달'} 수출이 1년 전 같은 석 달보다 늘어난 품목은 {len(xs)}개 가운데 {n}개입니다."
    up, dn = max(xs, key=lambda r: r["d"]), min(xs, key=lambda r: r["d"])
    if up["d"] > 0:
        s += f" 금액이 가장 많이 늘어난 것은 {_split(up)}입니다."
    if dn["d"] < 0:
        s += f" 가장 많이 줄어든 것은 {_split(dn)}입니다."
    return s


def exports(y: Industry) -> dict | None:
    if not y.exports:
        return None
    from trade.unit_price import memo
    codes = [side(c) for p in y.exports for c in p.codes]
    got = _read(codes)
    return flows(y.exports, got, memo(codes, got))


def _read(codes: list[tuple[str, str]]) -> dict:
    from trade.unit_price import read
    try:
        return read(codes)
    except sqlite3.Error as exc:
        log.warning("industry: 단가를 못 읽었습니다(%s)", exc)
        return {}


def prices(y: Industry) -> dict | None:
    if not y.margin:
        return None
    return margins(y.margin, _read([y.margin.code, *(side(c) for p in y.margin.items for c in p.codes)]))


# ── 산업 하나의 요약(모아 보는 화면) ────────────────────────────────────
def pulse(d: dict) -> dict:
    """매출 전년비·영업이익률의 가운데값, 적자 회사 수. 다섯 곳이 안 되면 비운다."""
    cs = [c["num"] for c in d["cos"] if c["num"] and c["num"][3] is not None and not str(c["num"][0]).endswith("Y")]      # 한 해 매출만 있는 회사는 최근 분기 가운데값에 섞지 않는다
    ys = [x[3] for x in cs]
    pair = [(c["op"][2], c["op"][3]) for c in d["cos"] if c["op"] and c["op"][3] is not None]
    med = lambda s: round(statistics.median(s), 1) if len(s) >= MIN_N else None          # noqa: E731
    return {"n": len(d["cos"]), "when": mostly([x[0] for x in cs]), "rev": med(ys), "op": med([a for a, _b in pair]), "op0": med([b for _a, b in pair]), "m": len(pair),
            "red": sum(a < 0 for a, _b in pair), "red0": sum(b < 0 for _a, b in pair)}


def news(d: dict, n: int = 4) -> list[dict]:
    """한국·미국 회사의 최근 근거. 같은 원문은 한 번만."""
    xs = sorted(((x, c) for c in d["cos"] if c["m"] in ("KR", "US") for x in c["c"] if x["s"] and x["s"] != "rb"), key=lambda t: (t[0]["ym"], RANK[t[0]["s"]]), reverse=True)
    out, seen = [], set()
    for x, c in xs:
        if x["u"] not in seen:
            seen.add(x["u"])
            out.append({"t": c["t"], "n": c["n"], "s": x["s"], "ym": x["ym"], "x": x["x"], "u": x["u"]})
    return out[:n]


# ── 실행 ─────────────────────────────────────────────────────────────
def scan_day(c: Chain) -> int:
    if c.Y.key in ORDER:
        return SCAN_DAYS[ORDER.index(c.Y.key) * len(SCAN_DAYS) // len(ORDER)]      # 하루 넷
    more = [k for k in ALL if k not in ORDER]                    # 화면에서 넣은 업종 — 정해 둔 요일을 흔들지 않고 화요일부터 하나씩
    return SCAN_DAYS[(more.index(c.Y.key) if c.Y.key in more else 0) % len(SCAN_DAYS)]


def due(c: Chain, now: datetime) -> bool:
    """이 산업의 조사를 오늘 할까 — 이 산업의 요일이거나, 처음이거나, 여드레 넘게 못 했거나, 지난번에 실패했을 때."""
    con = c.connect()
    try:
        at, said = _meta(con, "at"), _meta(con, "scan")
    finally:
        con.close()
    return now.weekday() == scan_day(c) or not at or now - datetime.fromisoformat(at) > timedelta(days=8) or "못했습니다" in said


def _last(c: Chain) -> str:
    con = c.connect()
    try:
        return _meta(con, "at")
    finally:
        con.close()


def _seen(c: Chain) -> str:
    con = c.connect()
    try:
        return _meta(con, "dart_at")
    finally:
        con.close()


def sync(*, out=print, now: datetime | None = None, redraw=lambda: None, ask=None, get=None, num=None, items=None) -> int:
    """오늘 조사할 산업만. 돌린 산업 수."""
    now, n = now or datetime.now(KST), 0
    fill(out=out, now=now, num=num)                              # AI 조사(몇 시간)보다 먼저 — 새로 넣은 산업의 매출이 조사가 끝날 때까지 비어 있었다(감사 2026-12-31)
    redraw()
    todo = sorted((c for c in ALL.values() if due(c, now)), key=lambda c: (scan_day(c) != now.weekday(), _last(c)))[:MAX_RUN]      # 오늘 차례 먼저, 그다음 오래 밀린 것 — 남은 것은 다음 날 이어서 한다
    if todo and items is None:                                   # 공시 보관함은 한 번만 읽는다
        from bot.dart_feed import load_all_archives
        try:
            items = [x for v in load_all_archives(400 if any(not _seen(c) for c in todo) else 30).values() for x in v]
        except Exception:                                        # noqa: BLE001 — 공시를 못 읽어도 나머지는 한다
            log.exception("industry: 공시 보관함을 못 읽었습니다")
    for c in todo:
        kw = {k: v for k, v in (("ask", ask), ("get", get), ("items", items)) if v is not None}
        try:
            c.sync(out=lambda s, c=c: out(f"{c.T.title} — {s}"), now=now, num=num or c.numbers, **kw)
            n += 1
        except Exception:                                        # noqa: BLE001 — 한 산업의 오류가 다른 산업을 막지 않게
            log.exception("industry: %s 실패", c.T.title)
            out(f"{c.T.title} — 실패(로그 참고)")
        redraw()
    if not todo:
        out("오늘은 조사하는 날이 아닙니다 — 매출만 채우고 화면을 다시 그립니다")
    return n


def others() -> list[Chain]:
    """휴머노이드·AI 5단·에이전트 — 조사는 월요일뿐이지만 매출은 날마다 같이 채운다."""
    from bot import agents, ai_stack, humanoid
    return [humanoid.MAP, *ai_stack.CHAINS.values(), agents.MAP]


def fill(*, out=print, now: datetime, num=None, budget_sec: float = FILL_SEC) -> int:
    """매출이 비었거나 엿새 넘은 회사를 날마다 이어서 채운다 — 조사하는 날엔 AI 조사가 시간을 다 써서 뒤쪽 회사가 못 받았다(감사 2026-12-28 82/152곳)."""
    end, n = time.time() + budget_sec, 0
    for c in (*ALL.values(), *others()):
        if time.time() > end:
            break
        try:
            n += c.fill_numbers(now=now, num=num or getattr(c, "numbers", None), until=end)
        except Exception:                                        # noqa: BLE001 — 한 산업의 오류가 다른 산업을 막지 않게
            log.exception("industry: %s 매출 채우기 실패", c.T.title)
    out(f"회사 매출 {n}곳 채움")
    return n


def digest(done: str) -> tuple[str, str]:
    return digest_all(ALL, "🏭 <b>산업분석 — 이번 주 새 소식</b>\n\n", done)


def check(out=print) -> int:
    from bot.feed_health import note
    out(note("industry"))
    bad = 0
    for k, c in ALL.items():
        out(f"\n━━ {c.T.emoji} {c.T.title}")
        bad += c.check(out=out) == 1
        if c.db_path().exists() and not c.Y.net:
            p = pulse(c.payload())
            out(f"{'✅' if p['m'] >= MIN_N else '❌'} 영업이익률 {p['m']}/{p['n']}곳 · 가운데값 {p['op']}%(1년 전 {p['op0']}%) · 적자 {p['red']}곳")
            bad += p["m"] < MIN_N
        if c.Y.margin:
            d = prices(c.Y)
            n = sum(r["sp"] is not None for r in d["rows"]) if d else 0
            out(f"{'✅' if n >= len(c.Y.margin.items) * .7 else '❌'} 제품 마진 {n}/{len(c.Y.margin.items)}개" + (f" · {d['ym']} · {d['say']}" if d else " — 단가가 아직 없습니다: cd ~/stock-trade && .venv/bin/python -m trade.unit_price --sync"))
            bad += n < len(c.Y.margin.items) * .7
        if c.Y.exports:
            d = exports(c.Y)
            n = sum(r["now"] is not None for r in d["rows"]) if d else 0
            out(f"{'✅' if n >= len(c.Y.exports) * .7 else '❌'} 품목별 수출 {n}/{len(c.Y.exports)}개" + (f" · {d['ym']} · {d['say']}" if d else " — 아직 받지 않았습니다: cd ~/stock-trade && .venv/bin/python -m trade.unit_price --sync"))
            bad += n < len(c.Y.exports) * .7
    return int(bad > 0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="산업분석")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return check()
    from bot.env_keys import env_key
    from bot.industry_page import regenerate
    env_key("DART_API_KEY")
    refresh()
    regenerate()
    t0 = time.time()
    n = sync(out=lambda s: print(s, flush=True), redraw=regenerate)
    from bot.feed_health import mark
    mark("industry")
    if n:
        try:
            from bot.data_digest import deliver
            deliver("ind", digest)
        except Exception:                                        # noqa: BLE001 — 알림이 막혀도 화면은 그린다
            log.exception("industry: 알림 실패")
    if time.time() - t0 < 9000:                                  # 조사가 길어진 날은 서비스 시간 상한에 걸리지 않게 다음 실행으로 미룬다
        try:
            from bot import ideas
            from bot.data_digest import deliver
            ideas.find(out=lambda s: print(s, flush=True))
            deliver("id", ideas.digest)
        except Exception:                                        # noqa: BLE001 — 제안을 못 찾아도 화면은 그린다
            log.exception("industry: 넣을 것 찾기 실패")
    from bot.agents_page import regenerate as agents             # 이 화면들의 회사 매출도 방금 채웠다
    from bot.ai_stack_page import regenerate as stack
    from bot.humanoid_page import regenerate as humanoid
    from bot.lab_page import regenerate as lab
    from bot.ai_stack import refresh_capex
    refresh_capex()
    for draw in (humanoid, stack, agents, lab):
        draw()
    print(f"화면 {regenerate()}장을 다시 그렸습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
