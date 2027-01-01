"""📑 분기실적분석 — 분기보고서가 나올 때마다 회사마다 무엇이 달라졌나(사용자 2026-12-30). 2026년 3분기 보고서부터 쌓는다.

원천(전부 무료 · AI 0)
  · 한국: DART 정기보고서 — 재무제표 전체 계정(한 번 부르면 이번 분기와 1년 전 같은 분기가 같이 온다) · 직원 현황 · 보고서 원문
    (재고의 종류, 가동률, 새로 적힌 문장). 시가총액·업종·코스피/코스닥은 보고서를 낸 날의 KRX 표.
  · 미국: SEC 'frames'(한 번 부르면 그 분기의 전 회사 값) + 현금흐름만 회사별. 중국 본토: 동방재부가 모은 공시 집계(전 상장사).
  · 일본·대만·홍콩·유럽: 야후(큰 회사만).

지키는 것
  · 석 달 값이 없고 누적만 있으면(현금흐름표, 넷째 분기, 중국) 같은 해 앞 분기 누적을 빼서 만든다. 재료가 없으면 비운다.
  · 재고의 종류는 보고서 표에서 읽되, 합계가 재무상태표의 재고자산과 맞는 표만 쓴다 — 단위와 열을 짐작하지 않는다.
  · '새로 적힌 것'은 직전 보고서에 없던 문장이다. 숫자만 바뀐 문장은 세지 않는다.

  python -m bot.quarter_report --sync             받고 화면 자료를 다시 만든다(타이머: 매일 20:40 KST, 이어받기)
  python -m bot.quarter_report --live             방금 DART 에 올라온 한국 보고서만(타이머: 07:00~20:38, 2분마다). 숫자부터 싣고 원문을 읽는다
  python -m bot.quarter_report --check            저장분 상태(원천을 부르지 않는다)
  python -m bot.quarter_report --why 005930       한 회사를 지금 받아 단계마다 무엇이 나왔는지 찍는다(저장하지 않는다)
"""
from __future__ import annotations

import argparse
import io
import json
import logging
import os
import re
import statistics
import sqlite3
import sys
import threading
import time
import zipfile
import zlib
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path

log = logging.getLogger("bot.quarter_report")
KST = timezone(timedelta(hours=9))
FIRST = "2026-09-30"                 # 이보다 앞에 끝난 분기의 보고서는 '이번'으로 싣지 않는다(견주는 값으로만 쓴다)
RUN_SEC = 5400                       # 한 번에 쓰는 시간
DART_DAY = 6000                      # 하루에 이 화면이 쓰는 DART 호출(키 한도 2만, 공시 수집과 나눠 쓴다)
DART_ALL = 13000                     # 다른 수집까지 합쳐 오늘 이만큼 썼으면 멈춘다
LIVE_DAY = 9000                      # 실시간 수집이 하루에 쓰는 DART 호출(마감날 천 곳 넘게 한꺼번에 낸다)
LIVE_ALL = 16500                     # 다른 수집까지 합쳐 오늘 이만큼이면 실시간도 멈춘다(키 한도 2만)
LIVE_SEC = 540                       # 실시간 한 번에 쓰는 시간
YAHOO_RUN = 340                      # 한 번에 야후에 묻는 회사
CASH_RUN = 600                       # 한 번에 SEC 에 현금흐름을 묻는 회사
MKS = ("KR", "US", "CN", "JP", "TW", "HK", "EU")
LAND = {"KR": "한국", "US": "미국", "CN": "중국", "JP": "일본", "TW": "대만", "HK": "홍콩", "EU": "유럽"}
HOME = {"KR": "KRW", "US": "USD", "CN": "CNY", "JP": "JPY", "TW": "TWD", "HK": "HKD", "EU": "EUR"}      # 시가총액의 돈
FLOW = ("rev", "op", "ni", "ocf", "ppe")
STOCK = ("inv", "fin", "wip", "raw", "etc", "emp", "util")
API = "https://opendart.fss.or.kr/api"


class Stop(RuntimeError):
    """더 물어도 답이 바뀌지 않는다(한도·키) — 이번 실행의 그 원천을 멈춘다."""


def db_path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_QREP_DB") or Path.home() / ".tradingagents" / "quarter_report.db")


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.executescript("""
CREATE TABLE IF NOT EXISTS co(id TEXT PRIMARY KEY, mk TEXT, tk TEXT, name TEXT, ind TEXT, seg TEXT, cap REAL, cap_d TEXT, e TEXT, filed TEXT, url TEXT, cur TEXT, at TEXT, why TEXT, tries INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS val(id TEXT, item TEXT, s TEXT, e TEXT, v REAL, PRIMARY KEY(id, item, s, e)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS rate(id TEXT, e TEXT, name TEXT, v REAL, PRIMARY KEY(id, e, name)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS doc(id TEXT, e TEXT, rcept TEXT, z BLOB, PRIMARY KEY(id, e));
CREATE TABLE IF NOT EXISTS news(id TEXT, e TEXT, n INT, tag TEXT, sec TEXT, t TEXT, PRIMARY KEY(id, e, n));
CREATE TABLE IF NOT EXISTS seen(id TEXT, e TEXT, n INT, kept INT, PRIMARY KEY(id, e));
CREATE TABLE IF NOT EXISTS live(id TEXT PRIMARY KEY, e TEXT, rcept TEXT, f TEXT, got TEXT, num TEXT, txt TEXT, n INT DEFAULT 0, due REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);""")
    return con


def meta(con, k: str, v: str | None = None) -> str:
    if v is not None:
        con.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, v))
        con.commit()
        return v
    r = con.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


# ── 기간 ──────────────────────────────────────────────────────────────
def _d(s: str) -> date:
    return date.fromisoformat(s)


def qend(y: int, q: int) -> str:
    return f"{y}-{('03-31', '06-30', '09-30', '12-31')[q - 1]}"


def yq(e: str) -> tuple[int, int]:
    return int(e[:4]), (int(e[5:7]) + 2) // 3


def back(e: str, n: int) -> str:
    y, q = yq(e)
    k = y * 4 + q - 1 - n
    return qend(k // 4, k % 4 + 1)


def label(e: str) -> str:
    """끝난 날 → '26년 3분기'. 회계연도가 다른 회사가 많아 달력 분기로 부른다(두 달 안쪽 어긋남은 가까운 분기로)."""
    d = _d(e) - timedelta(days=45)
    return f"{d.year % 100}년 {(d.month + 2) // 3}분기"


Vals = dict[str, dict[tuple[str, str], float]]


def flow(vs: dict[tuple[str, str], float], e: str, lo: int = 75, hi: int = 119) -> float | None:
    """e 에 끝나는 한 기간(기본 석 달)의 값. 그대로 있으면 그것, 없으면 같은 날 시작한 누적 둘의 차, 그것도 없으면 연간 − 앞의 세 분기."""
    longs = []
    for (s, x), v in vs.items():
        if not s or abs((_d(x) - _d(e)).days) > 3:
            continue
        n = (_d(x) - _d(s)).days + 1
        if lo <= n <= hi:
            return v
        if n > hi:
            longs.append((n, s, x, v))
    for _n, s, x, v in sorted(longs):
        for (s0, x0), v0 in vs.items():
            if s0 == s and lo <= (_d(x) - _d(x0)).days <= hi:
                return v - v0
    for n, s, x, v in longs:
        if 350 <= n <= 380 and hi < 130:
            got, end = 0.0, _d(s) - timedelta(days=1)
            for _i in range(3):
                nxt = next(((b, w) for (a, b), w in vs.items() if a and abs((_d(a) - end).days - 1) <= 3 and lo <= (_d(b) - _d(a)).days + 1 <= hi), None)
                if nxt is None:
                    break
                got, end = got + nxt[1], _d(nxt[0])
            else:
                if lo <= (_d(x) - end).days <= 125:                      # 넷째 분기를 16~17주로 잡는 회사가 있다(코스트코)
                    return v - got
    return None


def step(vs: Vals) -> int:
    """이 회사가 석 달마다 내나(3) 여섯 달마다 내나(6). 매출이나 순이익이 끝난 날의 간격으로 본다."""
    es = sorted({_d(e) for k in ("rev", "ni", "op") for (s, e) in vs.get(k, {}) if s})
    gap = [(b - a).days for a, b in zip(es, es[1:]) if (b - a).days > 40]
    return 6 if gap and min(gap) > 150 else 3


def at(vs: dict[tuple[str, str], float], e: str) -> float | None:
    """시점 값(재고·직원) — 끝난 날이 열흘 안쪽인 것."""
    return next((v for (s, x), v in vs.items() if not s and abs((_d(x) - _d(e)).days) <= 10), None)


def near(ends: list[str], e: str, months: int) -> str | None:
    want = _d(e) - timedelta(days=round(months * 30.44))
    got = min(ends, key=lambda x: abs((_d(x) - want).days), default=None)
    return got if got and abs((_d(got) - want).days) <= 25 else None      # 16주짜리 분기를 쓰는 회사(코스트코)는 3주 넘게 어긋난다


def row(vs: Vals, e: str) -> dict:
    """한 회사의 이번 · 직전 · 1년 전. {항목: [이번, 직전, 1년 전]}"""
    n = step(vs)
    lo, hi = (75, 119) if n == 3 else (165, 200)
    ends = sorted({x for d in vs.values() for (_s, x) in d})
    three = [e, near(ends, e, n), near(ends, e, 12)]
    out: dict = {"n": n, "es": three}
    for k in FLOW:
        out[k] = [flow(vs.get(k, {}), x, lo, hi) if x else None for x in three]
    for k in STOCK:
        out[k] = [at(vs.get(k, {}), x) if x else None for x in three]
    out["fcf"] = [a - abs(b) if a is not None and b is not None else None for a, b in zip(out["ocf"], out.pop("ppe"))]
    was = near(ends, e, n + 12)                                      # 직전 분기의 1년 전 — 성장이 빨라졌나 느려졌나를 잰다
    out["was"] = [flow(vs.get(k, {}), was, lo, hi) if was else None for k in ("rev", "op")]
    out["high"] = record(vs, ends, e, n, lo, hi)
    return out


def record(vs: Vals, ends: list[str], e: str, n: int, lo: int, hi: int) -> list[int]:
    """[매출, 영업이익] 이 지난 몇 분기 가운데 가장 큰가. 2년치(석 달 보고 8개)가 안 되면 말하지 않는다(0)."""
    need = 24 // n
    past = [x for i in range(1, 13) if (x := near(ends, e, n * i))]
    out = [0, 0]
    if len(past) < need:
        return out
    for j, k in enumerate(("rev", "op")):
        now = flow(vs.get(k, {}), e, lo, hi)
        old = [v for x in past if (v := flow(vs.get(k, {}), x, lo, hi)) is not None]
        if now is not None and now > 0 and len(old) >= need and now > max(old):
            out[j] = len(old) + 1
    return out


# ── 신호 ──────────────────────────────────────────────────────────────
def grow(a, b) -> float | None:
    return round((a / b - 1) * 100, 1) if a is not None and b is not None and b > 0 else None


def margin(a, r) -> float | None:
    return a / r * 100 if a is not None and r is not None and r > 0 else None


_BANK = re.compile(r"금융|은행|보험|증권|캐피탈|[Bb]ank|[Ii]nsur|[Ff]inanc|银行|保险|证券")      # 이자·예금이 오가는 업종은 영업 현금흐름의 뜻이 다르다


def speed(x: dict) -> tuple[float | None, float | None]:
    """(이번 매출의 1년 전 대비, 직전 분기 매출의 1년 전 대비)."""
    return grow(x["rev"][0], x["rev"][2]), grow(x["rev"][1], (x.get("was") or [None])[0])


def _pct0(v: float) -> str:
    return "0%" if round(v) == 0 else f"{v:+.0f}%"                   # '-0%' 라고 적지 않는다


def signals(x: dict) -> list[str]:
    """화면 맨 위와 '신호' 칸이 쓰는 표식. 이름은 `SIGNS` 에 있다."""
    out = []
    rev, op, ni, fcf = x["rev"], x["op"], x["ni"], x["fcf"]
    ry, rq = grow(rev[0], rev[2]), grow(rev[0], rev[1])
    if op[0] is not None and op[2] is not None:
        if op[0] > 0 >= op[2]:
            out.append("black")
        elif op[0] <= 0 < op[2]:
            out.append("red")
    if ry is not None and ry >= 30 and (rq is None or rq > 0):
        out.append("sales")
    if op[0] is not None and op[2] is not None and op[2] > 0 and op[0] >= op[2] * 1.5 and (op[1] is None or op[0] > op[1]):
        out.append("profit")
    m = [margin(a, r) for a, r in zip(op, rev)]
    if m[0] is not None and m[2] is not None and abs(m[0]) <= 100:
        d = m[0] - m[2]
        if d >= 5 and (m[1] is None or m[0] > m[1]):
            out.append("margin")
        elif d <= -5 and (m[1] is None or m[0] < m[1]):
            out.append("thin")
    oy = grow(op[0], op[2])
    a, b = speed(x)
    if a is not None and b is not None:
        if a >= 10 and a - b >= 10:
            out.append("speed")
        elif b >= 10 and b - a >= 10 and a < 100:                    # 아직 두 배 넘게 크는 회사는 느려졌다고 부르지 않는다
            out.append("slow")
    if ry is not None and oy is not None and "profit" not in out and ry >= 5 and oy >= max(20, ry * 2):
        out.append("lever")
    if ry is not None and oy is not None and ry >= 5 and oy <= -10:
        out.append("hollow")
    if x.get("high") and any(x["high"]):
        out.append("high")
    ocf = x.get("ocf") or [None] * 3
    if not _BANK.search(x.get("ind") or "") and None not in (ni[0], ocf[0], ocf[2]) and ni[0] > 0 > ocf[0] and ocf[2] > 0 and (rev[0] or 0) > 0 and -ocf[0] >= rev[0] * .03:
        out.append("paper")
    if fcf[0] is not None and fcf[2] is not None and fcf[0] > 0 > fcf[2]:
        out.append("cash")
    if ni[0] is not None and ni[2] is not None and ni[0] > 0 >= ni[2] and "black" not in out:
        out.append("netblack")
    fin = grow(*(x["fin"][:2] if x["fin"][0] is not None and x["fin"][1] is not None else x["inv"][:2]))
    big = x["inv"][0] is not None and rev[0] and x["inv"][0] >= rev[0] * .1            # 재고가 매출의 1할도 안 되면 의미가 없다
    if fin is not None and big and rq is not None:
        if fin >= 15 and fin - rq >= 15:
            iy = grow(x["inv"][0], x["inv"][2])                       # 1년 전과 견줘 재고가 매출보다 천천히 늘었으면 커지는 회사의 준비일 수 있다
            out.append("pilen" if ry is not None and ry >= 15 and iy is not None and iy <= ry else "pile")
        elif fin <= -10 and rq >= 0:
            out.append("sold")
    raw = grow(*x["raw"][:2])
    if raw is not None and big and raw >= 20 and (x["raw"][0] or 0) >= (x["inv"][0] or 0) * .15:
        t = [v for v in (ry, rq) if v is not None]
        out.append("raw" if t and max(t) >= 5 and min(t) > -3 else "rawx" if t and max(t) <= -3 else "rawn")
    u = x["util"]
    if u[0] is not None and u[1] is not None and abs(u[0] - u[1]) >= 5:
        out.append("busy" if u[0] > u[1] else "idle")
    q, y = grow(*x["emp"][:2]), grow(x["emp"][0], x["emp"][2])
    if (x["emp"][0] or 0) >= 50:
        g, better = y if y is not None else q, None if op[0] is None or op[2] is None else op[0] > op[2]
        if (q is not None and q >= 5) or (y is not None and y >= 10):
            out.append("hiren" if ry is None or better is None else "hire" if ry >= g and better else "hirex" if ry < g and not better else "hiren")
        elif (q is not None and q <= -5) or (y is not None and y <= -10):
            out.append("cutn" if ry is None or better is None else "lean" if ry >= 0 and better else "cut" if ry < 0 and not better else "cutn")
    return out


# 이름, 좋은 쪽(+1)·나쁜 쪽(−1)·그냥 변화(0), 뜻
SIGNS = {
    "black": ("영업 흑자전환", 1, "1년 전 같은 분기는 영업적자, 이번은 흑자"),
    "netblack": ("순이익 흑자전환", 1, "1년 전은 순손실, 이번은 순이익(영업이익은 그대로 흑자이거나 자료 없음)"),
    "sales": ("매출 급증", 1, "1년 전보다 30% 넘게 늘고 직전 분기보다도 늘었다"),
    "profit": ("영업이익 급증", 1, "1년 전보다 50% 넘게 늘고 직전 분기보다도 늘었다"),
    "lever": ("이익이 더 빨리 증가", 1, "영업이익이 매출보다 두 배 넘게 빨리 늘었다. 더 팔수록 남는 몫이 커지는 구간일 수 있다"),
    "speed": ("성장이 빨라짐", 1, "매출의 1년 전 대비 증가율이 직전 분기보다 10%p 넘게 높아졌다"),
    "high": ("2년 새 최대", 1, "매출이나 영업이익이 우리가 가진 지난 2년 넘는 기간에서 가장 크다. 모아 둔 기록이 2년이 안 되는 회사는 재지 않는다"),
    "margin": ("이익률 개선", 1, "영업이익률이 1년 전보다 5%p 넘게 높고 직전 분기보다도 높다"),
    "cash": ("현금 흑자전환", 1, "잉여현금흐름이 1년 전 마이너스에서 플러스로"),
    "sold": ("재고 감소", 1, "매출은 줄지 않았는데 완제품 재고(따로 모르면 전체 재고)가 10% 넘게 줄었다"),
    "raw": ("원재료 쌓는 중", 1, "매출이 느는 가운데 원재료·부품 재고가 직전 분기보다 20% 넘게 늘었다. 생산을 늘릴 준비일 수 있다"),
    "busy": ("가동률 상승", 1, "직전 보고서보다 5%p 넘게 올랐다"),
    "hire": ("성장하며 채용", 1, "직원이 직전 분기보다 5% 또는 1년 전보다 10% 넘게 늘었고, 매출은 그보다 빨리, 영업이익도 함께 늘었다"),
    "lean": ("적은 인원으로 더 벌기", 1, "직원은 직전 분기보다 5% 또는 1년 전보다 10% 넘게 줄었는데 매출은 줄지 않고 영업이익은 늘었다"),
    "new": ("새 사업", 1, "직전 보고서에 없던 신사업·신제품 문장이 있다"),
    "red": ("영업 적자전환", -1, "1년 전은 영업흑자, 이번은 적자"),
    "thin": ("이익률 악화", -1, "영업이익률이 1년 전보다 5%p 넘게 낮고 직전 분기보다도 낮다"),
    "hollow": ("팔아도 덜 남음", -1, "매출은 5% 넘게 늘었는데 영업이익은 10% 넘게 줄었다. 원가나 비용이 더 빨리 늘었다는 뜻이다"),
    "slow": ("성장이 느려짐", -1, "매출의 1년 전 대비 증가율이 직전 분기보다 10%p 넘게 낮아졌다. 아직 두 배 넘게 크는 회사는 뺀다"),
    "paper": ("현금이 안 들어옴", -1, "순이익은 났는데 영업에서 현금이 빠져나갔고, 1년 전에는 그렇지 않았다. 외상값이나 재고가 늘었을 수 있다"),
    "pile": ("재고 쌓임", -1, "완제품 재고(따로 모르면 전체 재고)가 매출보다 15%p 넘게 빨리 늘었다"),
    "idle": ("가동률 하락", -1, "직전 보고서보다 5%p 넘게 내렸다"),
    "cut": ("실적과 함께 감원", -1, "직원이 직전 분기보다 5% 또는 1년 전보다 10% 넘게 줄었고 매출과 영업이익도 줄었다"),
    "hirex": ("사람만 늘어남", -1, "직원이 5~10% 넘게 늘었는데 매출은 그만큼 늘지 않았고 영업이익은 줄었다"),
    "rawx": ("원재료만 쌓임", -1, "매출이 줄고 있는데 원재료·부품 재고가 직전 분기보다 20% 넘게 늘었다"),
    "pilen": ("재고 늘림(성장 중)", 0, "완제품이 직전 분기보다 크게 늘었지만, 1년으로 보면 매출이 재고보다 빨리 늘었다. 팔 준비인지 안 팔린 것인지 다음 분기를 봐야 한다"),
    "rawn": ("원재료 늘림", 0, "원재료·부품 재고가 20% 넘게 늘었는데 매출은 거의 그대로다. 생산 준비인지 남은 것인지 이것만으로는 모른다"),
    "hiren": ("직원 증가", 0, "직원이 크게 늘었지만 매출이나 이익 가운데 하나만 따라왔다. 앞날을 위한 투자일 수도 비용일 수도 있다"),
    "cutn": ("직원 감소", 0, "직원이 크게 줄었지만 매출과 이익이 엇갈린다. 효율이 좋아진 것인지 사업이 준 것인지 함께 봐야 한다"),
}


def _pct(v: float) -> str:
    return f"{v / 100 + 1:.0f}배로" if v >= 400 else f"{abs(v):.0f}%"


def say(x: dict, sig: list[str]) -> str:
    """숫자를 말로 — 무엇이 달라졌고 왜 볼 만한가. 표식과 같은 값으로만 짓는다(AI 없음)."""
    ry, oy, op, out = grow(x["rev"][0], x["rev"][2]), grow(x["op"][0], x["op"][2]), x["op"], []
    if (x["rev"][0] or 0) < 0:                                       # 보험·증권은 투자 손실이 매출에서 빠진다
        ry = None
    d1 = 0 if ry is None or abs(ry) < 2 else 1 if ry > 0 else -1      # 매출 방향
    d2, b, how = 0, "", ""                                           # 영업이익 방향, 주어, 서술
    if op[0] is not None and op[2] is not None:
        d2 = 0 if op[0] == op[2] or oy is not None and abs(oy) < 2 else 1 if op[0] > op[2] else -1
        if op[0] > 0 >= op[2] or op[0] <= 0 < op[2]:
            b, how = "영업이익", ("흑자로" if op[0] > 0 else "적자로") + " 돌아섰습니다"
        elif op[0] <= 0:
            b, how = "영업적자", "비슷합니다" if not d2 else "줄었습니다" if d2 > 0 else "커졌습니다"
        elif oy is not None:
            b, how = "영업이익", f"{_pct(oy)} " + ("늘었습니다" if d2 > 0 else "줄었습니다") if d2 else "비슷합니다"
    if ry is not None and b:
        if not d1 and not d2 and b == "영업이익":
            out.append("매출과 영업이익 모두 1년 전과 비슷합니다")
        else:
            a = f"매출이 1년 전보다 {_pct(ry)} " + ("늘" if d1 > 0 else "줄") if d1 else "매출은 1년 전과 비슷하"
            sep = "고" if not d1 else "었지만" if d1 * d2 < 0 else "고"
            same = d1 == d2 != 0 and "돌아" not in how and b == "영업이익"
            out.append(f"{a}{sep} {b}{'도' if same else '은' if b == '영업이익' else '는'} {how}")
    elif ry is not None:
        out.append(f"매출이 1년 전보다 {_pct(ry)} {'늘' if d1 > 0 else '줄'}었습니다" if d1 else "매출은 1년 전과 비슷합니다")
    elif b:
        out.append(f"{b}{'은' if b == '영업이익' else '는'} {how}" + (" (1년 전 대비)" if "돌아" not in how else ""))
    s = set(sig)
    sa, sb = speed(x)
    stock = "완제품 재고" if None not in x["fin"][:2] else "재고"          # 완제품을 따로 모르면 전체 재고로 잰 것이다
    more = [
        ("hollow", "더 팔고도 남는 돈은 줄었으니 원가와 판매비가 왜 늘었는지 볼 만합니다"),
        ("pile", f"{stock}가 매출보다 빨리 쌓여 다음 분기에 값을 내리거나 생산을 줄일 수 있습니다"),
        ("paper", "이익은 났지만 영업에서 현금이 빠져나가 외상값과 재고를 확인할 필요가 있습니다"),
        ("sold", (f"{stock}가 줄어 만드는 것보다 많이 팔리고 있습니다" if stock != "재고" else "매출은 줄지 않았는데 재고가 줄었습니다") + (". 가동률도 올랐습니다" if "busy" in s else "")),
        ("slow", f"성장 속도는 직전 분기 {_pct0(sb)}에서 {_pct0(sa)}로 느려졌습니다" if None not in (sa, sb) else ""),
        ("speed", f"성장 속도는 직전 분기 {_pct0(sb)}에서 {_pct0(sa)}로 빨라졌습니다" if None not in (sa, sb) else ""),
        ("lever", "이익이 매출보다 훨씬 빨리 늘어, 더 팔수록 남는 몫이 커지는 모습입니다"),
        ("raw", "원재료를 늘려 생산을 늘릴 준비를 하는 것일 수 있습니다"),
        ("busy", "" if "sold" in s else "가동률이 올랐습니다"), ("idle", "가동률이 떨어졌습니다"),
        ("high", ("매출과 영업이익이" if all(x.get("high") or [0]) else "매출이" if (x.get("high") or [0])[0] else "영업이익이") + " 우리가 가진 기간에서 가장 큽니다"),
        ("hirex", "사람은 늘었는데 매출과 이익이 따라오지 못했습니다"), ("lean", "더 적은 인원으로 더 벌었습니다"), ("hire", "매출과 이익이 느는 가운데 사람을 늘리고 있습니다"), ("cut", "매출과 이익이 주는 가운데 직원도 줄었습니다"),
        ("rawx", "매출은 주는데 원재료가 쌓였습니다"), ("pilen", "완제품이 크게 늘었는데 매출도 빨리 늘고 있어 다음 분기 판매를 볼 만합니다"),
    ]
    return ". ".join(out + [t for k, t in more if k in s and t][:2]) + "." if out or s & {k for k, _ in more} else ""


# 여러 회사가 같은 때 새로 적는 말 — (이름, 찾는 말)
THEMES = [(n, re.compile(p, re.I)) for n, p in (
    ("AI 데이터센터", r"데이터\s*센터|AI\s*서버|AI\s*인프라"), ("고대역폭 메모리(HBM)", r"HBM|고대역폭"), ("첨단 패키징", r"첨단\s*패키|어드밴스드\s*패키|2\.5D|칩렛|하이브리드\s*본딩|FC-?BGA"),
    ("유리기판", r"유리\s*기판|글[라래]스\s*기판|(?<![A-Za-z])TGV(?![A-Za-z])"), ("로봇", r"로봇|휴머노이드|액추에이터"), ("자율주행", r"자율\s*주행|(?<![A-Za-z])ADAS|라이다"),
    ("전력기기", r"변압기|차단기|배전반|전력\s*기기|전력망|HVDC|초고압"), ("원전", r"원전|원자력|(?<![A-Za-z])SMR(?![A-Za-z])"), ("에너지저장장치", r"(?<![A-Za-z])ESS(?![A-Za-z])|에너지\s*저장"), ("2차전지", r"2차\s*전지|이차\s*전지|배터리|양극재|음극재|전고체"),
    ("태양광·풍력", r"태양광|풍력"), ("수소", r"수소|연료\s*전지"), ("방산", r"방산|방위\s*산업|유도\s*무기|탄약|무인기|드론"), ("우주·위성", r"우주|위성|발사체"), ("조선·해양", r"LNG|선박|조선소|해양\s*플랜트"),
    ("비만·당뇨 치료제", r"비만|GLP-?1|당뇨"), ("신약 임상", r"임상\s*[123I]|품목\s*허가|FDA"), ("위탁개발생산(CDMO)", r"(?<![A-Za-z])CD?MO(?![A-Za-z])|위탁\s*(개발)?\s*생산"), ("화장품", r"화장품|뷰티|스킨케어"), ("식품 수출", r"(식품|라면|조미\s*김|김밥|음료|(?<![가-힣])소스).{0,30}(수출|해외)"),
    ("미국 공장·법인", r"(미국|텍사스|조지아|애리조나|인디애나|테네시).{0,40}(공장|법인|생산|라인|투자)"), ("동남아·인도 진출", r"(베트남|인도(?!네시아|하|받|될|되|한|량|일|기|를|가|금|조건|시점|\s*(완료|예정|시점|기준|후|이후))|태국|말레이시아|인도네시아|필리핀).{0,40}(공장|법인|생산|라인|진출)"),
    ("관세", r"관세"), ("희토류·광물", r"희토류|핵심\s*광물|영구\s*자석"), ("스테이블코인·디지털자산", r"스테이블\s*코인|가상\s*자산|디지털\s*자산|토큰\s*증권|(?<![A-Za-z])STO(?![A-Za-z])"), ("AI 서비스", r"생성형|(?<![A-Za-z])s?LLM|거대\s*언어|AI\s*(에이전트|솔루션|서비스|플랫폼)"),
)]


def themes(news: list[tuple]) -> list[int]:
    t = "\n".join(n[2] for n in news)
    return [i for i, (_n, rx) in enumerate(THEMES) if t and rx.search(t)]


# ── 보고서 원문: 글 ────────────────────────────────────────────────────
_TITLE = re.compile(r"<TITLE[^>]*>(.*?)</TITLE>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_BLOCK = re.compile(r"<TABLE\b.*?</TABLE>|<P\b[^>]*>.*?</P>", re.S | re.I)
_TR = re.compile(r"<TR\b.*?</TR>", re.S | re.I)
_CELL = re.compile(r"<T[DHUE]\b[^>]*>(.*?)</T[DHUE]>", re.S | re.I)
_CUT = re.compile(r"(?<=[다음임함됨][.])\s+|(?<=니다\.)\s*|(?<=[.])\s+(?=[가-힣A-Z(\[①-⑳■○●-])")


def plain(s: str) -> str:
    return re.sub(r"\s+", " ", unescape(_TAG.sub(" ", s))).strip()


def sections(mark: str) -> list[tuple[str, str]]:
    """[(소제목, 글 뭉치)] — I. 회사의 개요(개요·연혁·정관만)와 II. 사업의 내용."""
    hit = [(m.start(), m.end(), plain(m[1])) for m in _TITLE.finditer(mark)]
    out, part = [], ""
    for i, (_a, b, t) in enumerate(hit):
        if m := re.match(r"\s*([IVX]+|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+)\s*\.", t):
            part = {"Ⅰ": "I", "Ⅱ": "II"}.get(m[1], m[1])
        if part not in ("I", "II") or part == "I" and not re.search(r"회사의\s*개요|연혁|정관", t):
            continue
        out.append((t, mark[b:hit[i + 1][0] if i + 1 < len(hit) else len(mark)]))
    return out


def units(mark: str) -> list[tuple[str, str]]:
    """[(소제목, 문장 또는 표의 한 줄)]"""
    out = []
    for t, body in sections(mark):
        for m in _BLOCK.finditer(body):
            b = m[0]
            if b[:6].upper() == "<TABLE":
                for r in _TR.findall(b):
                    cs = [c for c in (plain(x) for x in _CELL.findall(r)) if c and c != "-"]
                    if s := " | ".join(cs):
                        out.append((t, s))
            else:
                out += [(t, s.strip()) for s in _CUT.split(plain(b)) if s.strip()]
    return out


def bare(s: str) -> str:
    return re.sub(r"[^가-힣a-z]", "", s.lower())


def grams(s: str) -> set[str]:
    b = bare(s)
    return {b[i:i + 5] for i in range(len(b) - 4)}


TAGS = [  # (표식, 무게, 찾는 말) — 앞에 있는 것이 먼저
    ("신사업", 6, r"신규\s*사업|신사업|신성장|새로운\s*사업|사업\s*목적.{0,20}(추가|신설)|(시장|사업|분야)(에|으로)\s*(신규\s*)?진출|사업을?\s*(개시|시작|추진|준비|다각화)"),
    ("중단·매각", 5, r"(사업|생산|판매|영업|운영|공장|법인|점포|서비스)[^.|]{0,16}(중단|철수|종료|폐쇄|정지|청산|양도|매각)"),
    ("증설·투자", 5, r"증설|신설|착공|준공|신규\s*(시설|라인|공장|투자)|공장[^.|]{0,14}(건설|설립|확장|완공)|생산능력[^.|]{0,14}(확대|확충|증가)|설비\s*투자를?\s*(결정|진행|계획|추진)"),
    ("신제품·개발", 4, r"신제품|신규\s*(제품|모델|브랜드|서비스|품목)|출시|런칭|상용화|양산|개발(을|에)?\s*(완료|성공)|시제품|품목\s*허가|임상|인증(을)?\s*(획득|취득)|특허"),
    ("인수·재편", 4, r"인수|합병|분할|편입|(지분|주식)[^.|]{0,12}취득|(법인|자회사|종속회사|합작)[^.|]{0,14}(설립|신설)"),
    ("수주·고객", 4, r"수주|공급\s*계약|계약을?\s*체결|(고객사?|거래처|매출처)[^.|]{0,14}(확보|추가|확대|다변화)|납품을?\s*(시작|개시)|공급을?\s*(시작|개시)"),
]
_RX = [(n, w, re.compile(p)) for n, w, p in TAGS]
_DULL = re.compile(r"감사인|회계(처리|정책|기준)|기준서|공정가치|손상|상각|이자율|환율|의결권|이사회|주주총회|사외이사|보통주|우선주|전환사채|신주인수권|배당|신용위험|유동성\s*위험|법률|시행령|규정에|작성기준|기재하지|해당\s*사항|참조|참고하|하시기 바랍니다|공시서류|단위\s*:")
_OURS = re.compile(r"당사|회사는|회사의|연결실체|연결회사|지배기업|자회사|종속|당분기|올해|금년|202[6-9]|203\d")


def fresh(now: list[tuple[str, str]], old: list[tuple[str, str]], top: int = 14) -> tuple[list[tuple[str, str, str]], int]:
    """직전 보고서에 없던 문장 [(표식, 소제목, 글)] 과 새 문장의 수. 말의 다섯 글자 토막이 절반 넘게 새로우면 새 문장으로 본다."""
    had: set[str] = set()
    for _t, s in old:
        had |= grams(s)
    got, n, dup = [], 0, set()
    for t, s in now:
        g = grams(s)
        if len(g) < 8:
            continue
        new = len(g - had) / len(g)
        if new < .5:
            continue
        n += 1
        k = bare(s)[:60]
        if k in dup or _DULL.search(s):
            continue
        hit = next(((a, w) for a, w, rx in _RX if rx.search(s)), None)
        if hit:
            dup.add(k)
            got.append((hit[1] * new + (2 if _OURS.search(s) else 0) + (1 if len(s) < 260 else 0), hit[0], t, s if len(s) <= 320 else s[:320] + "…"))
    got.sort(key=lambda x: -x[0])
    return [x[1:] for x in got[:top]], n


# ── 보고서 원문: 표 ────────────────────────────────────────────────────
_TABLE = re.compile(r"<TABLE\b.*?</TABLE>", re.S | re.I)
_SPAN = re.compile(r"\b(COL|ROW)SPAN\s*=\s*[\"']?(\d+)", re.I)
_CELLS = re.compile(r"<T[DHUE]\b([^>]*)>(.*?)</T[DHUE]>", re.S | re.I)


def grid(tab: str) -> list[list[str]]:
    """합친 칸을 펴서 네모난 표로."""
    out: list[list[str]] = []
    hold: dict[int, tuple[int, str]] = {}
    for tr in _TR.findall(tab):
        r: list[str] = []

        def fill(r=r):
            while len(r) in hold:
                n, v = hold[len(r)]
                if n <= 1:
                    del hold[len(r)]
                else:
                    hold[len(r)] = (n - 1, v)
                r.append(v)
        for a, b in _CELLS.findall(tr):
            fill()
            sp = {k.upper(): min(int(n), 40) for k, n in _SPAN.findall(a)}
            v = plain(b)
            for _i in range(max(sp.get("COL", 1), 1)):
                if sp.get("ROW", 1) > 1:
                    hold[len(r)] = (sp["ROW"] - 1, v)
                r.append(v)
        fill()
        if r:
            out.append(r)
    return out


def number(s: str) -> float | None:
    t = s.replace(",", "").replace(" ", "").replace("△", "-").replace("▲", "-")
    if m := re.fullmatch(r"\((\d+(?:\.\d+)?)\)", t):
        return -float(m[1])
    return float(t) if re.fullmatch(r"-?\d+(?:\.\d+)?", t) else None


KINDS = [("wip", r"재공|반제품|미완성|미성|가공중|제작중|미분양|건설중"), ("raw", r"원재료|부재료|원부|저장|부품|재료|포장재|소모품|원료"), ("fin", r"제품|상품|완성|제조품|판매용|주택")]
_SUM = re.compile(r"^(소\s*계|합\s*계|총\s*계|계|총합계|합|재고자산\s*(합계|총계)?|재고자산계|합계금액)$")


def kind(name: str) -> str:
    return next((k for k, p in KINDS if re.search(p, name)), "etc")


def _match(cells: list[tuple[str, float]], total: float) -> dict[str, float] | None:
    """[(이름, 값)] 의 합이 재무상태표 재고자산과 맞으면 종류별 합(원). 묶음마다 합계가 따로 있으면 묶음 하나가 맞아도 된다."""
    packs, cur = [], []
    for n, v in cells:
        if _SUM.match(n.strip()):
            packs.append(cur)
            cur = []
        else:
            cur.append((n, v))
    packs.append(cur)
    packs = [p for p in packs if len(p) >= 2]
    for p in [*packs, [x for q in packs for x in q]]:
        s = sum(v for _n, v in p)
        for u in (1, 1e3, 1e6, 1e8):
            if s > 0 and abs(s * u / total - 1) <= .006 and len({kind(n) for n, _v in p} & {"fin", "wip", "raw"}) >= 2:
                out: dict[str, float] = defaultdict(float)
                for n, v in p:
                    out[kind(n)] += v * u
                return dict(out)
    return None


def stocks(mark: str, total: float | None) -> dict[str, float] | None:
    """재고의 종류별 금액 {fin, wip, raw, etc}. 합계가 재무상태표와 맞는 표를 찾지 못하면 None."""
    if not total or total <= 0:
        return None
    best = None
    for m in _TABLE.finditer(mark):
        t = m[0]
        if len(t) > 60_000 or not re.search(r"재\s*공\s*품|원\s*재\s*료|반제품|저장품", t):
            continue
        g = grid(t)
        w = max(map(len, g), default=0)
        g = [r + [""] * (w - len(r)) for r in g]
        for a in (g, [list(c) for c in zip(*g)]):                  # 종류가 세로로 놓인 표와 가로로 놓인 표
            wide = max(map(len, a), default=0)
            for nm in range(min(3, wide)):
                for col in range(nm + 1, wide):
                    cs = [(re.sub(r"\s+", "", r[nm]), v) for r in a if r[nm] and (v := number(r[col])) is not None]
                    if 2 <= len(cs) <= 80 and (got := _match(cs, total)) and (best is None or len(got) > len(best)):
                        best = got
        if best and len(best) >= 3:
            break
    return best


def rates(html_table: str) -> dict[str, float]:
    """가동률 표 → {품목·공장: %}. '가동률' 머리글이 있는 열, 없으면 '가동률' 이라고 적힌 줄."""
    g = grid(html_table)
    out: dict[str, float] = {}
    if not g:
        return out
    w = max(map(len, g))
    g = [r + [""] * (w - len(r)) for r in g]
    hot = re.compile(r"가\s*동\s*[률율]")

    def pct(s: str) -> float | None:
        v = number(s.replace("%", ""))
        return v if v is not None and 0 <= v <= 250 else None
    head = next((i for i, r in enumerate(g) if any(hot.search(c) for c in r)), None)
    if head is None:
        return out
    cols = [i for i, c in enumerate(g[head]) if hot.search(c) and not re.search(r"시간|전기|전년|제\s*\d+\s*기.*제\s*\d+", c)]
    body = [r for r in g[head + 1:] if not any(hot.search(c) for c in r)]
    for r in body:
        for c in cols[:1] if len(cols) > 1 else cols:
            v = pct(r[c])
            name = " ".join(dict.fromkeys(x for x in r[:c] if x and number(x) is None and "%" not in x))[:40]
            if v is not None and name:
                out.setdefault(name, v)
    if not out:
        for r in g:
            i = next((i for i, c in enumerate(r) if hot.search(c)), None)
            if i is None:
                continue
            for c in range(i + 1, w):
                if "%" in r[c] and (v := pct(r[c])) is not None:
                    out.setdefault(" ".join(dict.fromkeys(x for x in (g[0][c] if g[0] is not r else "", r[0] if i else "") if x and not hot.search(x)))[:40] or "전체", v)
                    break
    return out


def rate_of(now: dict[str, float], old: dict[str, float]) -> tuple[float | None, float | None]:
    """한 숫자로 — 합계 줄이 있으면 그것, 없으면 두 보고서에 다 있는 품목끼리의 단순 평균."""
    for k in now:
        if re.search(r"합\s*계|총\s*계|평\s*균|전\s*체|^계$", k):
            return now[k], old.get(k)
    both = [k for k in now if k in old]
    if both:
        return sum(now[k] for k in both) / len(both), sum(old[k] for k in both) / len(both)
    return (sum(now.values()) / len(now) if now else None), None


# ── 한국: DART ─────────────────────────────────────────────────────────
CODE = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}


_COUNT = threading.Lock()


class Ahead:
    """곧 읽을 회사의 DART 자료를 여러 줄기로 미리 받아 둔다 — 한 곳을 읽는 시간의 대부분이 원문이 오기를 기다리는 시간이다(2026-12-31 서버: 65곳에 90분).
    `Dart` 처럼 부르고, 미리 받아 둔 것이 없으면 그 자리에서 묻는다. 오류는 쓰는 자리에서 난다."""

    def __init__(self, dart: "Dart", workers: int = 6):
        from concurrent.futures import ThreadPoolExecutor
        self.dart, self.pool, self.box = dart, ThreadPoolExecutor(workers), {}

    def _key(self, path: str, kw: dict) -> tuple:
        return path, *sorted((k, str(v)) for k, v in kw.items())

    def want(self, path: str, **kw) -> None:
        k = self._key(path, kw)
        if k not in self.box:
            self.box[k] = self.pool.submit(self.dart.doc, kw["rcept"]) if path == "doc" else self.pool.submit(self.dart.js, path, **kw)

    def js(self, path: str, **kw) -> dict:
        f = self.box.pop(self._key(path, kw), None)
        return f.result() if f else self.dart.js(path, **kw)

    def doc(self, rcept: str) -> str:
        f = self.box.pop(self._key("doc", {"rcept": rcept}), None)
        return f.result() if f else self.dart.doc(rcept)

    def close(self) -> None:
        self.pool.shutdown(wait=True, cancel_futures=True)


class Dart:
    """호출 수를 세며 묻는다. 한도·키 오류는 `Stop`."""

    def __init__(self, key: str, *, get=None, cap: int = DART_DAY, ceil: int = DART_ALL, sleep=time.sleep):
        import requests
        self.key, self.n, self.cap, self.ceil, self.sleep = key, 0, cap, ceil, sleep
        self.get = get or requests.get

    def _ask(self, path: str, timeout: int, **kw):
        from bot.dart_feed import _budget_add, _budget_today
        if self.n >= self.cap:
            raise Stop("이 화면의 오늘 몫을 다 썼습니다")
        if _budget_today() > self.ceil:
            raise Stop("오늘 DART 호출이 많아 멈춥니다")
        with _COUNT:
            self.n += 1
            _budget_add(1)
        self.sleep(.06)
        r = self.get(f"{API}/{path}", params={"crtfc_key": self.key, **kw}, timeout=timeout)
        r.raise_for_status()
        return r

    def js(self, path: str, **kw) -> dict:
        d = self._ask(path, 25, **kw).json()
        st = str(d.get("status"))
        if st in ("010", "011", "012", "020", "021", "901"):
            raise Stop(f"DART 가 거절했습니다({st} {str(d.get('message'))[:40]})")
        if st == "800":
            raise ConnectionError("DART 점검 중")
        return d if st == "000" else {}

    def doc(self, rcept: str) -> str:
        """보고서 본문 마크업. 원문이 없으면 LookupError."""
        b = self._ask("document.xml", 60, rcept_no=rcept).content
        if b[:2] != b"PK":
            if b"<status>020" in b[:300]:
                raise Stop("DART 하루 한도를 넘었습니다")
            raise LookupError("DART 가 보고서 원문을 주지 않습니다")
        z = zipfile.ZipFile(io.BytesIO(b))
        ns = [n for n in z.namelist() if n.lower().endswith(".xml")] or z.namelist()
        raw = z.read(next((n for n in ns if n == f"{rcept}.xml"), max(ns, key=lambda n: z.getinfo(n).file_size)))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp949", errors="replace")


_RPT = re.compile(r"(분기|반기|사업)보고서\s*\((\d{4})\.(\d{2})\)")


def _take(out: dict, x: dict, cls: str) -> tuple[str, str] | None:
    """공시 목록 한 줄이 12월 결산 회사의 정기보고서면 `out` 에 담고 그 열쇠를 돌려준다."""
    m = _RPT.search(x.get("report_nm") or "")
    code = (x.get("stock_code") or "").strip()
    if not m or not code or "첨부" in x["report_nm"]:
        return None
    y, mo = int(m[2]), int(m[3])
    if (m[1], mo) not in (("분기", 3), ("반기", 6), ("분기", 9), ("사업", 12)):
        return None
    k = (code, qend(y, mo // 3))
    day = f"{x['rcept_dt'][:4]}-{x['rcept_dt'][4:6]}-{x['rcept_dt'][6:]}"
    old = out.get(k)
    out[k] = {"corp": x["corp_code"], "name": x["corp_name"].strip(), "rcept": x["rcept_no"], "filed": old["filed"] if old else day, "seg": "코스피" if cls == "Y" else "코스닥"}
    return k


def filings(dart: Dart, bgn: date, end: date) -> dict[tuple[str, str], dict]:
    """(종목코드, 분기 끝) → 보고서. 정정이 있으면 본문은 나중 것, 낸 날은 처음 것. 12월 결산이 아닌 회사의 어긋난 분기는 뺀다."""
    out: dict[tuple[str, str], dict] = {}
    for cls in ("Y", "K"):
        page, last = 1, 1
        while page <= last:
            d = dart.js("list.json", bgn_de=f"{bgn:%Y%m%d}", end_de=f"{end:%Y%m%d}", pblntf_ty="A", corp_cls=cls, page_no=page, page_count=100, sort="date", sort_mth="asc")
            last = int(d.get("total_page") or 0)
            for x in d.get("list") or []:
                _take(out, x, cls)
            page += 1
    return out


def fin_vals(items: list[dict], y: int, q: int) -> dict[tuple[str, str, str], float]:
    """재무제표 응답 한 벌 → {(항목, 시작, 끝): 값}. 이번 해와 1년 전이 같이 온다."""
    from bot.dart_client import _extract_dart_financials as take
    name = {"매출": "rev", "영업이익": "op", "당기순이익": "ni", "영업활동현금흐름": "ocf", "유형자산취득": "ppe", "재고자산": "inv"}
    out: dict[tuple[str, str, str], float] = {}

    def add(field: str, yy: int, keys: tuple, how: str) -> None:
        f = take(items, amount_field=field)
        part = f.get("_component_accounts") or {}
        for ko in keys:
            v, k = f.get(ko), name[ko]
            if v is None or ko in part:                             # 이자수익처럼 매출의 일부만 담은 계정은 매출로 쓰지 않는다
                continue
            v = abs(v) if k == "ppe" else v
            key = (k, "", qend(yy, 4) if how == "ye" else qend(yy, q)) if how in ("at", "ye") else (k, qend(yy - 1, 4) if how == "cum" else back(qend(yy, q), 1), qend(yy, q))
            if key[1]:
                key = (key[0], (_d(key[1]) + timedelta(days=1)).isoformat(), key[2])
            out.setdefault(key, float(v))
    inc, cash = ("매출", "영업이익", "당기순이익"), ("영업활동현금흐름", "유형자산취득")
    if q == 4:
        add("thstrm_amount", y, inc + cash, "cum")
        add("frmtrm_amount", y - 1, inc + cash, "cum")
    else:
        add("thstrm_add_amount", y, inc, "cum")
        add("frmtrm_add_amount", y - 1, inc, "cum")
        cum = {k for k in out}
        add("thstrm_amount", y, inc, "3m")
        add("frmtrm_q_amount", y - 1, inc, "3m")
        if q > 1:                                                    # 석 달 칸에 누적을 적어 낸 회사 — 석 달 값으로 믿지 않는다
            for k in ("rev", "op", "ni"):
                for yy in (y, y - 1):
                    a, b = (k, f"{yy}-01-01", qend(yy, q)), (k, (_d(back(qend(yy, q), 1)) + timedelta(days=1)).isoformat(), qend(yy, q))
                    if a in cum and out.get(b) is not None and out[a] == out[b] != 0:
                        del out[b]
        add("thstrm_amount", y, cash, "cum")
        for f in ("frmtrm_q_amount", "frmtrm_amount", "frmtrm_add_amount"):
            add(f, y - 1, cash, "cum")
    add("thstrm_amount", y, ("재고자산",), "at")
    add("frmtrm_amount", y - 1, ("재고자산",), "ye")
    return out


def staff(rows: list[dict]) -> float | None:
    """직원 현황 → 합계 인원. '성별합계' 줄이 있으면 그것만 더한다(부문 줄과 겹쳐 두 번 세지 않게)."""
    def n(x, k):
        return number(str(x.get(k) or "").strip()) or 0
    tot = [x for x in rows if re.search(r"합\s*계|총\s*계", str(x.get("fo_bbm") or ""))]
    use = tot or rows
    v = sum(n(x, "sm") or n(x, "rgllbr_co") + n(x, "cnttk_co") for x in use)
    return v or None


NO_FIN = "재무제표를 DART 자료로 받지 못했습니다"
WAIT_TXT = "숫자를 먼저 실었습니다. 직원 수, 재고 종류, 새로 적힌 문장은 원문을 읽는 대로 붙습니다"


def kr_one(dart: Dart, code: str, f: dict, e: str, prev: dict | None, con=None, say=None, part: str = "") -> dict:
    """회사 하나 — {vals, rates, docs, news, seen, why}. 어느 단계가 안 됐는지는 why 에 남기고 나머지는 그대로 싣는다.
    part: "num" = 재무제표만(빠르다) · "txt" = 직원 수와 원문만 · "" = 전부."""
    say = say or (lambda s: None)
    cid, (y, q) = f"KR:{code}", yq(e)
    vals: dict[tuple[str, str, str], float] = {}
    why: list[str] = []
    have = {r[0] for r in con.execute("SELECT DISTINCT e FROM val WHERE id=? AND item IN ('ocf', 'inv')", (cid,))} if con else set()
    p = back(e, 1)

    def fin(yy: int, qq: int) -> int:
        for div in ("CFS", "OFS"):
            it = dart.js("fnlttSinglAcntAll.json", corp_code=f["corp"], bsns_year=yy, reprt_code=CODE[qq], fs_div=div).get("list") or []
            if it and (got := fin_vals(it, yy, qq)):
                vals.update({k: v for k, v in got.items() if k not in vals})
                say(f"재무 {yy}년 {qq}분기 {'연결' if div == 'CFS' else '별도'}: 계정 {len(it)}줄 → {len(got)}칸")
                return len(got)
        return 0
    if part != "txt":
        if not fin(y, q):
            why.append(NO_FIN)
        elif p not in have:
            fin(*yq(p))
    if part == "num":
        return {"vals": vals, "rates": {}, "docs": {}, "news": [], "seen": None, "why": why}
    for yy, qq in {yq(e), yq(p), yq(back(e, 4))}:
        t = qend(yy, qq)
        if con and con.execute("SELECT 1 FROM val WHERE id=? AND item='emp' AND e=?", (cid, t)).fetchone():
            continue
        n = staff(dart.js("empSttus.json", corp_code=f["corp"], bsns_year=yy, reprt_code=CODE[qq]).get("list") or [])
        say(f"직원 {yy}년 {qq}분기: {n if n else '없음'}")
        if n:
            vals[("emp", "", t)] = n
    res = {"vals": vals, "rates": {}, "docs": {}, "news": [], "seen": None, "why": why}

    def total(t: str) -> float | None:
        v = vals.get(("inv", "", t))
        if v is None and con:
            r = con.execute("SELECT v FROM val WHERE id=? AND item='inv' AND s='' AND e=?", (cid, t)).fetchone()
            v = r[0] if r else None
        return v

    def read(rcept: str, t: str) -> list[tuple[str, str]]:
        from bot.dart_production import parse_production
        mark = dart.doc(rcept)
        us = units(mark)
        st = stocks(mark, total(t))
        pr = parse_production(re.sub(r"\s+", " ", mark))
        rt = rates(pr["table_html"]) if pr and pr["has_rate"] else {}
        say(f"원문 {label(t)}: {len(mark):,}자 · 문장·줄 {len(us):,} · 재고 종류 {st or '못 찾음'} · 가동률 {rt or '없음'}")
        for k, v in (st or {}).items():
            vals[(k, "", t)] = v
        res["rates"][t] = rt
        res["docs"][t] = (rcept, us)
        return us
    try:
        now = read(f["rcept"], e)
        old = None
        if con and (r := con.execute("SELECT z FROM doc WHERE id=? AND e=?", (cid, p)).fetchone()):
            old = [tuple(x) for x in json.loads(zlib.decompress(r[0]))]
            res["rates"][p] = dict(con.execute("SELECT name, v FROM rate WHERE id=? AND e=?", (cid, p)))
        elif prev:
            old = read(prev["rcept"], p)
        if old:
            res["news"], n = fresh(now, old)
            res["seen"] = (n, len(res["news"]))
            say(f"새 문장 {n}개 가운데 {len(res['news'])}개를 싣습니다")
        elif now:
            why.append("직전 보고서가 없어 새로 적힌 것을 가려내지 못했습니다")
    except LookupError as exc:
        why.append(str(exc))
    a, b = rate_of(res["rates"].get(e) or {}, res["rates"].get(p) or {})
    for t, v in ((e, a), (p, b)):
        if v is not None:
            vals[("util", "", t)] = round(v, 1)
    return res


def krx_day(day: str, *, stock=None, back_days: int = 8) -> dict[str, tuple[str, str, str, float]]:
    """그날(쉬는 날이면 바로 앞 거래일)의 {코드: (이름, 시장, 업종, 시가총액)}. KRX 업종 분류표 두 번."""
    if stock is None:
        from bot.daily_inst import _pykrx_stock
        stock = _pykrx_stock()
    for i in range(back_days + 1):
        d = _d(day) - timedelta(days=i)
        if d.weekday() > 4:
            continue
        out = {}
        for mkt, ko in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
            df = stock.get_market_sector_classifications(f"{d:%Y%m%d}", mkt)
            if df is None or not len(df):
                break
            for c, r in df.iterrows():
                out[str(c).zfill(6)] = (str(r["종목명"]), ko, str(r["업종명"]), float(r["시가총액"]))
        else:
            return out
    return {}


def save(con, cid: str, res: dict, e: str) -> None:
    con.executemany("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", [(cid, k, s, t, v) for (k, s, t), v in res["vals"].items()])
    for t, rt in res["rates"].items():
        con.executemany("INSERT OR REPLACE INTO rate VALUES(?,?,?,?)", [(cid, t, n, v) for n, v in rt.items()])
    for t, (rc, us) in res["docs"].items():
        con.execute("INSERT OR REPLACE INTO doc VALUES(?,?,?,?)", (cid, t, rc, zlib.compress(json.dumps(us, ensure_ascii=False).encode(), 9)))
    con.execute("DELETE FROM doc WHERE id=? AND e<?", (cid, back(e, 1)))
    if res["seen"]:
        con.execute("DELETE FROM news WHERE id=? AND e=?", (cid, e))
        con.executemany("INSERT INTO news VALUES(?,?,?,?,?,?)", [(cid, e, i, *x) for i, x in enumerate(res["news"])])
        con.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)", (cid, e, *res["seen"]))


def put(con, code: str, f: dict, e: str, x: tuple | None, capd: str, why: str, tries: int, now: datetime) -> None:
    con.execute("INSERT OR REPLACE INTO co VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        f"KR:{code}", "KR", code, f["name"], x[2] if x else "", x[1] if x else f["seg"], x[3] if x else None, capd, e, f["filed"],
        f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={f['rcept']}", "KRW", now.isoformat(timespec="minutes"), why, tries))
    con.commit()


AHEAD = 5                            # 몇 회사 앞까지 미리 받아 두나


def line_up(ah: Ahead, con, c: str, f: dict, e: str, prev: dict | None) -> None:
    """`kr_one` 이 물을 것을 미리 줄 세운다. 물을지 확실한 것만(연결이 없을 때의 별도 재무제표처럼 답을 보고 정하는 것은 뺀다)."""
    cid, p = f"KR:{c}", back(e, 1)
    y, q = yq(e)
    ah.want("doc", rcept=f["rcept"])
    ah.want("fnlttSinglAcntAll.json", corp_code=f["corp"], bsns_year=y, reprt_code=CODE[q], fs_div="CFS")
    if prev and not con.execute("SELECT 1 FROM doc WHERE id=? AND e=?", (cid, p)).fetchone():
        ah.want("doc", rcept=prev["rcept"])
    if not con.execute("SELECT 1 FROM val WHERE id=? AND e=? AND item IN ('ocf', 'inv')", (cid, p)).fetchone():
        yy, qq = yq(p)
        ah.want("fnlttSinglAcntAll.json", corp_code=f["corp"], bsns_year=yy, reprt_code=CODE[qq], fs_div="CFS")
    for t in {e, p, back(e, 4)}:
        if not con.execute("SELECT 1 FROM val WHERE id=? AND item='emp' AND e=?", (cid, t)).fetchone():
            yy, qq = yq(t)
            ah.want("empSttus.json", corp_code=f["corp"], bsns_year=yy, reprt_code=CODE[qq])


def quick_kr(con, dart, xs: list[tuple], capd: str, now: datetime) -> int:
    """처음 보는 보고서의 매출·영업이익·순이익을 백 곳씩 한 번에. 재고·현금·원문은 `kr_one` 이 회사마다 채운다."""
    n = 0
    for e in sorted({x[2] for x in xs}):
        y, q = yq(e)
        part = [x for x in xs if x[2] == e]
        for a in range(0, len(part), 100):
            by = {str(f["corp"]): (c, f, x) for c, f, _e, x in part[a:a + 100]}
            got: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
            for r in dart.js("fnlttMultiAcnt.json", corp_code=",".join(by), bsns_year=y, reprt_code=CODE[q]).get("list") or []:
                if str(r.get("corp_code")) in by:
                    got[str(r["corp_code"])][str(r.get("fs_div"))].append(r)
            for k, d in got.items():
                c, f, x = by[k]
                v = {k_: v_ for k_, v_ in fin_vals(d.get("CFS") or d.get("OFS") or [], y, q).items() if k_[0] in ("rev", "op", "ni")}
                if not any(t == e for _i, _s, t in v):
                    continue
                con.executemany("INSERT OR IGNORE INTO val VALUES(?,?,?,?,?)", [(f"KR:{c}", *k_, v_) for k_, v_ in v.items()])
                put(con, c, f, e, x, capd if x else "", WAIT_TXT, 0, now)
                n += 1
    return n


def sync_kr(con, *, dart: Dart | None = None, day=krx_day, now: datetime | None = None, out=print, budget: float = RUN_SEC) -> str:
    """새로 나온 정기보고서를 시가총액이 큰 회사부터 읽는다. 다 못 읽으면 다음 실행이 잇는다."""
    now, t0 = now or datetime.now(KST), time.time()
    if dart is None:
        from bot.env_keys import env_key
        if not (key := env_key("DART_API_KEY")):
            return "DART 키가 없습니다"
        dart = Dart(key)
    today, n, bad, why, fast = now.date(), 0, 0, "", 0
    ah: Ahead | None = None
    try:
        fl = filings(dart, today - timedelta(days=88), today)
        cur: dict[str, str] = {}
        for c, e in fl:
            if e >= FIRST and e > cur.get(c, ""):
                cur[c] = e
        done = {r[0][3:]: (r[1], r[2], r[3]) for r in con.execute("SELECT id, e, why, tries FROM co WHERE mk='KR'")}
        todo = [c for c, e in cur.items() if c not in done or done[c][0] < e or done[c][1] and done[c][2] < 3]
        if not todo:
            return f"새 보고서 없음(보고서 {len(cur):,}곳은 이미 읽었습니다)"
        prev = {}
        if any(c not in done or done[c][1] == WAIT_TXT for c in todo):                       # 처음 보는 회사 — 직전 보고서를 찾는다(석 달 넘게 거슬러 두 번 나눠 묻는다)
            for a, b in ((176, 89), (264, 177)):
                prev = {**filings(dart, today - timedelta(days=a), today - timedelta(days=b)), **prev}
        prev = {**prev, **fl}
        days: dict[str, dict] = {}

        def px(d: str) -> dict:
            if d not in days:
                try:
                    days[d] = day(d)
                except Exception as exc:                             # noqa: BLE001 — 시총을 못 받아도 숫자는 싣는다
                    log.warning("quarter_report: %s KRX 표를 못 받았습니다: %s", d, exc)
                    days[d] = {}
            return days[d]
        last = px(today.isoformat())
        todo.sort(key=lambda c: -(last.get(c) or ("", "", "", 0))[3])
        fast = quick_kr(con, dart, [(c, fl[(c, cur[c])], cur[c], last.get(c)) for c in todo if c not in done or done[c][0] < cur[c]], today.isoformat(), now)
        if fast:
            build(con, ("KR",))                                      # 지난 분기를 채우다 멈춰도 새 회사는 화면에 나오게
            fill_kr(con, dart=dart, corp={c: f["corp"] for (c, _e), f in fl.items()}.get, now=now)      # 1년 전·직전 분기도 같이 있어야 견줄 수 있다
            build(con, ("KR",))                                      # 매출·이익은 몇 분이면 전부 — 원문은 큰 회사부터 며칠에 나눠
        ah = Ahead(dart)
        for i, c in enumerate(todo):
            for d in todo[i:i + AHEAD]:
                line_up(ah, con, d, fl[(d, cur[d])], cur[d], prev.get((d, back(cur[d], 1))))
            if time.time() - t0 > budget:
                why = f"시간이 다 돼 {len(todo) - i:,}곳은 다음 실행이 잇습니다"
                break
            f, e = fl[(c, cur[c])], cur[c]
            try:
                res = kr_one(ah, c, f, e, prev.get((c, back(e, 1))), con)
                errs = "; ".join(res["why"])
                save(con, f"KR:{c}", res, e)
                n += 1
            except Stop:
                raise
            except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않는다
                log.warning("quarter_report: %s 실패: %s: %s", c, type(exc).__name__, exc)
                errs, bad = f"받다가 멈췄습니다({type(exc).__name__})", bad + 1
            x = px(f["filed"]).get(c) or last.get(c)
            tries = (done[c][2] if c in done and done[c][0] == e else 0) + 1
            put(con, c, f, e, x, f["filed"] if px(f["filed"]).get(c) else today.isoformat(), errs, tries, now)
            if n and not n % 200:
                build(con, ("KR",))                                  # 첫 며칠은 한 번에 한 시간 넘게 돈다 — 읽은 만큼 먼저 보이게
    except Stop as exc:
        why = str(exc)
    finally:
        if ah:
            ah.close()
    return (f"숫자 먼저 {fast:,}곳 · " if fast else "") + f"원문까지 {n:,}곳 읽음 · 실패 {bad} · DART {dart.n:,}번" + (f" · {why}" if why else "")


def fill_kr(con, *, dart: Dart | None = None, corp=None, now: datetime | None = None) -> str:
    """지난 2년의 매출·영업이익·순이익. 한 번에 백 곳씩 물어 분기마다 스물댓 번이면 끝난다. 이미 있는 값은 그대로 두고 빈 곳만 채운다."""
    if dart is None:
        from bot.env_keys import env_key
        if not (key := env_key("DART_API_KEY")):
            return "DART 키가 없습니다"
        dart = Dart(key, cap=400)
    if corp is None:
        from bot.dart_client import get_dart
        corp = get_dart().stock_code_to_corp_code
    now = now or datetime.now(KST)
    codes = [r[0] for r in con.execute("SELECT tk FROM co WHERE mk='KR' ORDER BY cap DESC")]
    last, n, why = back(qend(*yq((now.date() - timedelta(days=50)).isoformat())), 1), 0, ""
    try:
        for i in range(7):
            y, q = yq(back(last, i))
            done = set(json.loads(meta(con, f"krm:{y}Q{q}") or "[]"))
            todo = [c for c in codes if c not in done]
            if not todo:
                continue
            ids = {k: c for c in todo if (k := corp(c))}
            ks = list(ids)
            for a in range(0, len(ks), 100):
                got: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
                for x in dart.js("fnlttMultiAcnt.json", corp_code=",".join(ks[a:a + 100]), bsns_year=y, reprt_code=CODE[q]).get("list") or []:
                    if c := ids.get(str(x.get("corp_code"))):
                        got[c][str(x.get("fs_div"))].append(x)
                for c, d in got.items():
                    con.executemany("INSERT OR IGNORE INTO val VALUES(?,?,?,?,?)", [(f"KR:{c}", k, s, e, v) for (k, s, e), v in fin_vals(d.get("CFS") or d.get("OFS") or [], y, q).items() if k in ("rev", "op", "ni")])
                n += len(got)
                done.update(ids[k] for k in ks[a:a + 100])
                meta(con, f"krm:{y}Q{q}", json.dumps(sorted(done)))
            meta(con, f"krm:{y}Q{q}", json.dumps(sorted(done | set(todo))))
    except Stop as exc:
        why = f" · {exc}"
    return f"{n:,}건 채움 · DART {dart.n:,}번{why}"


# ── 한국: 방금 올라온 보고서 ───────────────────────────────────────────
def _new(con, dart: Dart, today: date) -> int:
    """오늘 목록에서 처음 보는 접수를 줄에 세운다(정정도 새 접수다). 보통 한 번 묻는다."""
    page, last = 1, 1
    add: dict[str, tuple] = {}                                        # 끝까지 읽은 뒤 한꺼번에 적는다 — 중간에 끊기면 다음 번에 처음부터 다시
    d8 = f"{today:%Y%m%d}"
    while page <= last:
        d = dart.js("list.json", bgn_de=d8, end_de=d8, pblntf_ty="A", page_no=page, page_count=100, sort="date", sort_mth="desc")
        last = int(d.get("total_page") or 0)
        known = False
        for x in d.get("list") or []:
            if x.get("corp_cls") not in ("Y", "K"):
                continue
            one: dict = {}
            if f"KR:{(x.get('stock_code') or '').strip()}" in add:     # 같은 날 정정까지 낸 회사 — 먼저 온 것이 나중 접수다
                continue
            if not (k := _take(one, x, x["corp_cls"])) or k[1] < FIRST:
                continue
            f, cid = one[k], f"KR:{k[0]}"
            q = con.execute("SELECT e, rcept FROM live WHERE id=?", (cid,)).fetchone()
            if q and (q[0], q[1]) >= (k[1], f["rcept"]):              # 새것부터 온다 — 아는 접수가 나오면 그 뒤는 다 아는 것이다
                known = True
                continue
            r = con.execute("SELECT e, filed, url, why FROM co WHERE id=?", (cid,)).fetchone()
            if r and (r[0] > k[1] or r[0] == k[1] and r[2].endswith(f["rcept"]) and not r[3]):
                continue
            if r and r[0] == k[1]:
                f["filed"] = r[1]                                      # 정정 — 낸 날은 처음 것
            add[cid] = (cid, k[1], f["rcept"], json.dumps(f, ensure_ascii=False), datetime.now(KST).isoformat(timespec="minutes"))
        if known:
            break
        page += 1
    con.executemany("INSERT OR REPLACE INTO live(id, e, rcept, f, got) VALUES(?,?,?,?,?)", add.values())
    con.commit()
    return len(add)


def px_kept(day: str) -> dict[str, tuple]:
    """시가총액·업종 표 — 2분마다 KRX 에 묻지 않게 여섯 시간 쓴다."""
    p = db_path().with_name("quarter_report_px.json")
    try:
        if time.time() - p.stat().st_mtime < 6 * 3600:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d["day"] == day:
                return {k: tuple(v) for k, v in d["px"].items()}
    except (OSError, ValueError, KeyError):
        pass
    px = krx_day(day)
    if px:
        tmp = p.with_name(f"{p.name}.{os.getpid()}")
        tmp.write_text(json.dumps({"day": day, "px": px}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    return px


def live_kr(con, *, dart: Dart | None = None, day=px_kept, now: datetime | None = None, budget: float = LIVE_SEC, clock=time.time) -> str:
    """방금 올라온 보고서 — 먼저 줄에 선 회사 모두의 숫자를, 그다음 원문을 큰 회사부터. 할 일이 없으면 빈 글."""
    now, t0 = now or datetime.now(KST), clock()
    today = now.date().isoformat()
    key_n = f"live:{today}"
    used = int(meta(con, key_n) or 0)
    if dart is None:
        from bot.env_keys import env_key
        if not (key := env_key("DART_API_KEY")):
            return "DART 키가 없습니다"
        dart = Dart(key, cap=LIVE_DAY - used, ceil=LIVE_ALL)
    num = txt = 0
    said = ""
    px: dict | None = None

    def cap(cid: str) -> float:
        return -((px or {}).get(cid[3:]) or ("", "", "", 0))[3]

    def left(sql: str) -> list:
        rs = con.execute("SELECT id, e, f, num, n FROM live WHERE due<=? AND " + sql, (clock(),)).fetchall()
        return sorted(rs, key=lambda r: cap(r[0]))
    try:
        _new(con, dart, now.date())
        con.execute("UPDATE live SET num=coalesce(num, got), txt=coalesce(txt, got) WHERE (num IS NULL OR txt IS NULL) AND EXISTS(SELECT 1 FROM co WHERE co.id=live.id AND co.e=live.e AND co.why='' AND co.url LIKE '%'||live.rcept)")
        if not left("(num IS NULL OR txt IS NULL)"):
            return ""
        try:
            px = day(today)
        except Exception as exc:                                     # noqa: BLE001 — 시총을 못 받아도 숫자는 싣는다
            log.warning("quarter_report: KRX 표를 못 받았습니다: %s", exc)
            px = {}

        def one(r, part: str) -> None:
            nonlocal num, txt
            cid, e, f, had, n = r[0], r[1], json.loads(r[2]), r[3], r[4]
            c = cid[3:]
            was = con.execute("SELECT ind, seg, cap, cap_d FROM co WHERE id=? AND e=?", (cid, e)).fetchone()
            x = px.get(c) or (("", was[1], was[0], was[2]) if was else None)
            at = datetime.now(KST).isoformat(timespec="minutes")
            wait = clock() + (600 if n < 12 else 3600 if n < 36 else 86400)     # 아직 DART 자료가 없으면 두 시간은 10분마다, 하루쯤 한 시간마다, 그 뒤 하루 한 번
            try:
                res = kr_one(dart, c, f, e, None, con, part=part)
            except (Stop, KeyboardInterrupt):
                raise
            except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않는다
                log.warning("quarter_report: 실시간 %s 실패: %s: %s", c, type(exc).__name__, exc)
                con.execute("UPDATE live SET n=n+1, due=? WHERE id=?", (wait, cid))
                con.commit()
                return
            save(con, cid, res, e)
            if part == "num":
                ok = NO_FIN not in res["why"]
                done = con.execute("SELECT txt FROM live WHERE id=?", (cid,)).fetchone()[0]
                con.execute("UPDATE live SET num=?, n=n+1, due=? WHERE id=?", (at if ok else None, 0 if ok or not done else wait, cid))
                put(con, c, f, e, x, today if px.get(c) else was[3] if was else "", (NO_FIN if not ok else "") if done else WAIT_TXT, 0, now)
                num += ok
            else:
                why = "; ".join(([] if had else [NO_FIN]) + res["why"])
                con.execute("UPDATE live SET txt=?, n=0, due=? WHERE id=?", (at, 0 if had else wait, cid))
                con.execute("UPDATE co SET why=?, at=? WHERE id=?", (why, now.isoformat(timespec="minutes"), cid))
                txt += 1
            con.commit()
        first = left("num IS NULL")
        for r in first:
            if clock() - t0 > budget:
                break
            one(r, "num")
        if num:
            build(con, ("KR",))                                       # 원문을 읽기 전에 숫자부터 보이게
        for i, r in enumerate(left("txt IS NULL"), 1):
            if clock() - t0 > budget:
                break
            one(r, "txt")
            if not i % 40:
                build(con, ("KR",))
    except Stop as exc:
        said = str(exc)
    finally:
        meta(con, key_n, str(used + dart.n))
        con.execute("DELETE FROM kv WHERE k LIKE 'live:%' AND k<?", (key_n,))
        con.execute("DELETE FROM live WHERE got<?", ((now - timedelta(days=100)).isoformat(),))
        con.commit()
    if num or txt:
        build(con, ("KR",))
        meta(con, "live", now.isoformat(timespec="minutes"))
    wait = con.execute("SELECT count(*) FROM live WHERE num IS NULL OR txt IS NULL").fetchone()[0]
    return f"숫자 {num:,}곳 · 원문 {txt:,}곳 · 남은 회사 {wait:,}곳 · DART {dart.n:,}번(오늘 {used + dart.n:,})" + (f" · {said}" if said else "")


def _alone(wait: float = 0):
    """한 번에 하나만 돈다 — 매일 수집과 실시간 수집이 같은 회사를 겹쳐 읽지 않게. 못 잡으면 None."""
    import fcntl
    p = db_path().with_suffix(".lock")
    p.parent.mkdir(parents=True, exist_ok=True)
    fh, end = open(p, "w"), time.time() + wait
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            if time.time() >= end:
                fh.close()
                return None
            time.sleep(2)


def live(out=print) -> int:
    lock = _alone()
    if lock is None:
        out("⏸ 다른 수집이 도는 중이라 이번은 건너뜁니다")
        return 0
    with lock, closing(connect()) as con:
        try:
            if new := recap(con):
                out("시가총액 갱신: " + ", ".join(f"{LAND[k]} {cap_day(k)}" for k in new))
        except Exception:                                            # noqa: BLE001 — 시총 때문에 새 보고서를 못 읽으면 안 된다
            log.exception("quarter_report: 시가총액을 못 고쳤습니다")
        try:
            s = live_kr(con)
        except Exception as exc:                                     # noqa: BLE001 — 예외 글에는 키가 든 주소가 실릴 수 있어 종류만 적는다
            out(f"❌ 실시간 실패({type(exc).__name__}) — 2분 뒤 다시 돕니다")
            return 1
        meta(con, "live_at", datetime.now(KST).isoformat(timespec="minutes"))
    if s:
        out(s)
        from bot.quarter_report_page import regenerate
        regenerate()
    return 0


# ── 미국: SEC ──────────────────────────────────────────────────────────
US_FLOW = {"rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "RevenuesNetOfInterestExpense", "RegulatedAndUnregulatedOperatingRevenue"],
           "op": ["OperatingIncomeLoss"], "ni": ["NetIncomeLoss", "ProfitLoss"]}
US_AT = {"inv": ["InventoryNet"], "fin": ["InventoryFinishedGoodsNetOfReserves"], "wip": ["InventoryWorkInProcessNetOfReserves"],
         "raw": ["InventoryRawMaterialsNetOfReserves", "InventoryRawMaterialsAndSuppliesNetOfReserves"]}
US_CASH = {"ocf": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
           "ppe": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsToAcquireOtherProductiveAssets"]}


def _sec(url: str):
    import requests

    from bot.edgar_client import _UA
    for wait in (20, 60, 0):                                         # 너무 자주 물었다고(429) 하거나 잠깐 막히면 쉬었다가 다시
        time.sleep(.15)
        try:
            r = requests.get(url, headers={"User-Agent": _UA}, timeout=40)
        except (requests.ConnectionError, requests.Timeout):
            if not wait:
                raise
        else:
            if not wait or r.status_code != 429 and r.status_code < 500:
                break
        time.sleep(wait)
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return r.json()


def _hk_ind() -> dict[str, str]:
    """{0700.HK: 업종(영문)} — 은행·보험을 가려내고 업종끼리 묶는 데 쓴다."""
    return {t: v[0] for t, v in _hk_rows().items()}


def _hk_rows() -> dict[str, tuple[str, float | None, str, str]]:
    """{0700.HK: (업종, 시가총액, 그날, 이름)} — 저장된 홍콩 전 종목 표에서. 같은 회사의 다른 주식은 뺀다."""
    from bot import world_sectors as ws
    ds = ws.stored_dates("HK")
    rs = (ws.load_snapshot("HK", max(ds)) or {}).get("rows") if ds else []
    out = {}
    for r in rs or []:
        x = dict(zip(ws.ROW, r))
        c = str(x["sym"]).rpartition(":")[2]
        if c.isdigit() and not x["fx"]:
            out[f"{int(c):04d}.HK"] = (x["industry"] or x["sector"] or "", x["cap"], max(ds), str(x["name"]))
    return out


def universe(mk: str) -> dict[str, tuple[str, str, float | None, str]]:
    """{야후 표기: (이름, 업종, 시가총액, 그날)} — 이미 받아 둔 나라별 전 종목 표에서. 유럽은 정해 둔 대형주."""
    if mk == "EU":
        from bot.eu_universe import ALL
        from bot.index_members import eu_names
        more = {t: v for t, v in eu_names().items() if t not in ALL}
        from bot import world_sectors as ws
        d = next(iter(sorted(ws.stored_dates("EU"), reverse=True)), None)
        snap = ws.load_snapshot("EU", d) if d else None              # 시가총액(유로) — 유럽 전 종목 표가 채워진 뒤부터 있다
        cap = {str(x["sym"]).partition(":")[2]: x["cap"] for x in (dict(zip(ws.ROW, r)) for r in (snap or {}).get("rows") or [])}
        return {t: (n, ind, cap.get(t), d if cap.get(t) else "") for t, (n, ind) in {**ALL, **more}.items()}
    if mk == "HK":
        hk = _hk_rows()
        if hk:
            return {t: (x[3], *x[:3]) for t, x in hk.items()}
        from bot.bollinger_board import _universe                    # 전 종목 표가 아직 없는 날
        return {t: (str(x.get("name") or t), "", x.get("mcap"), "") for t, x in _universe("HK")[0].items()}
    from bot import world_sectors as ws
    key = {"CN": "CN_A"}.get(mk, mk)
    d = next(iter(sorted(ws.stored_dates(key), reverse=True)), None)
    snap = ws.load_snapshot(key, d) if d else None
    out = {}
    for r in (snap or {}).get("rows") or []:
        x = dict(zip(ws.ROW, r))
        if mk == "US" and x["fx"]:                                   # 같은 회사의 다른 주식(GOOG)
            continue
        ex, _, s = str(x["sym"]).rpartition(":")
        s = s.replace(".", "-") if mk == "US" else s
        t = {"JP": f"{s}.T", "TW": f"{s}.{'TWO' if 'TPEX' in ex else 'TW'}", "CN": f"{s}.{'SS' if s[:1] in '69' else 'SZ'}"}.get(mk, s)
        out[t] = (x["name"], x["industry"] or x["sector"] or "", x["cap"], d)
    return out


FLOOR = {"US": 0, "CN": 5e9, "JP": 1e11, "TW": 1e10}              # 이보다 작은 회사는 싣지 않는다(그 나라 돈)


_SHELL = re.compile(r"\bAcquisitions? (Corp|Co\b|Inc|Ltd|Limited|Holdings|Company|Group)|\bBlank Check", re.I)      # 합병 상대를 찾는 빈 회사(스팩)


def _us_rows() -> tuple[list[dict], str]:
    from bot import world_sectors as ws
    d = max(ws.stored_dates("US"), default="")
    return [dict(zip(ws.ROW, r)) for r in ((ws.load_snapshot("US", d) or {}).get("rows") if d else []) or []], d


def _us_ex() -> dict[str, str]:
    """{AMAT: NASDAQ}"""
    return {str(x["sym"]).rpartition(":")[2].replace(".", "-"): str(x["sym"]).partition(":")[0] for x in _us_rows()[0]}


def us_all(cik: dict[str, str]) -> dict[str, tuple[str, str, float | None, str]]:
    """미국에 상장된 회사 전부 — ADR 과 '주 상장이 아님' 으로 표시된 회사도 넣고, 같은 회사는 SEC 회사 번호로 하나만 남긴다. `universe("US")` 는 등락 화면용이라
    그 표시가 붙은 종목을 빼는데, 그대로 쓰면 큰 회사가 말없이 빠진다(사용자 2026-12-31 "AMAT 가 안 보인다"). 지수에 드는데 표에 없는 회사도 넣는다."""
    from bot.index_members import of
    xs, d = _us_rows()
    out: dict = {}
    seen: set = set()
    for x in sorted(xs, key=lambda x: (x["fx"] or 0, -(x["cap"] or 0))):
        t = str(x["sym"]).rpartition(":")[2].replace(".", "-")
        k = cik.get(t) or re.sub(r"\W|class [a-c]\b|adr$", "", str(x["name"]).lower())
        if k not in seen:
            seen.add(k)
            out[t] = (x["name"], x["industry"] or x["sector"] or "", x["cap"], d)
    for t in of("US"):
        if t in cik and t not in out and cik[t] not in seen:
            seen.add(cik[t])
            out[t] = (t, "", None, "")
    return out


def frame(tag: str, per: str, get=_sec) -> list[dict]:
    return (get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{per}.json") or {}).get("data") or []


def ciks() -> dict[str, str]:
    from bot import edgar_client as ec
    ec._ticker_to_cik("AAPL")
    return ec._load_cache("company_tickers", max_age_h=24 * 60) or {}


def sync_us(con, *, now: datetime | None = None, get=_sec, uni=None, cik=None, out=print) -> str:
    now = now or datetime.now(KST)
    cik = cik if cik is not None else ciks()
    uni = uni if uni is not None else {t: x for t, x in us_all(cik).items() if x[2] is None or x[2] >= FLOOR["US"]}
    if not uni or not cik:
        return "미국 종목표나 SEC 회사 번호를 못 읽었습니다"
    who: dict[int, str] = {}
    for t in sorted(uni, key=lambda t: -(uni[t][2] or 0)):           # 같은 회사의 여러 종류 주식은 큰 쪽 하나로
        if t in cik:
            who.setdefault(int(cik[t]), t)
    lastq = yq((now.date() - timedelta(days=20)).isoformat())
    qs = [back(qend(*lastq), i) for i in range(11)]             # 이번 달력 분기부터 — 11월에 분기를 닫는 회사(코스트코·마이크론)는 벌써 냈다
    full = (meta(con, "us_from") or "9") > qs[-1] or meta(con, "us_uni") != "all"              # 처음이거나 더 옛 분기가 필요해졌으면 전부
    got: dict[tuple[str, str, str, str], float] = {}
    filed: dict[str, tuple[str, str]] = {}
    acc: dict[str, dict[str, str]] = defaultdict(dict)
    plan = [(k, t, f"CY{yq(e)[0]}Q{yq(e)[1]}") for i, e in enumerate(qs) if full or i < 4 for k, ts in US_FLOW.items() for t in ts]
    plan += [(k, t, f"CY{yq(e)[0]}Q{yq(e)[1]}I") for i, e in enumerate(qs) if full or i < 4 for k, ts in US_AT.items() for t in ts]
    plan += [(k, t, f"CY{y}") for y in range(yq(qs[1])[0] - (2 if full else 1), yq(qs[1])[0] + 1) for k, ts in US_FLOW.items() for t in ts]
    n, cut = 0, ""
    for k, t, per in plan:
        try:
            fs = frame(t, per, get)
        except Exception as exc:                                     # noqa: BLE001 — 받은 데까지는 쓴다. 나머지는 다음 실행이 처음부터 다시 받는다
            code = getattr(getattr(exc, "response", None), "status_code", None)
            log.warning("quarter_report: SEC %s %s 실패: %s", t, per, exc)
            cut = f"SEC 가 거절했습니다({f'HTTP {code}' if code else type(exc).__name__}) — 표 {n}/{len(plan)}장까지 받고 멈춤"
            break
        for x in fs:
            tk = who.get(x["cik"])
            if not tk:
                continue
            key = (f"US:{tk}", k, x.get("start") or "", x["end"])
            if key not in got or k == "rev" and x["val"] > got[key]:  # 매출은 일부만 담은 이름을 피한다
                got[key] = float(x["val"])
            if x.get("start") and x["end"] > acc[key[0]].get("e", ""):
                acc[key[0]] = {"e": x["end"], "accn": x["accn"], "cik": str(x["cik"])}
        n += 1
    con.executemany("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", [(*k, v) for k, v in got.items()])
    was = {r[0]: r[1] for r in con.execute("SELECT id, e FROM co WHERE mk='US'")}
    new = 0
    for cid, a in acc.items():
        if a["e"] < "2026-08-16" or a["e"] < was.get(cid, ""):       # 3분기로 부르는 가장 이른 끝(8월 중순)
            continue
        t = cid[3:]
        new += a["e"] > was.get(cid, "")
        nm, ind, cap, d = uni[t]
        con.execute("INSERT INTO co VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, ind=excluded.ind, cap=CASE WHEN excluded.e>co.e THEN excluded.cap ELSE co.cap END, "
                    "cap_d=CASE WHEN excluded.e>co.e THEN excluded.cap_d ELSE co.cap_d END, e=excluded.e, url=excluded.url, at=excluded.at", (
                        cid, "US", t, nm, ind, "", cap, d, a["e"], "", f"https://www.sec.gov/Archives/edgar/data/{a['cik']}/{a['accn'].replace('-', '')}/", "USD", now.isoformat(timespec="minutes"), "", 0))
    if not cut:
        meta(con, "us_from", qs[-1])
        meta(con, "us_uni", "all")                                   # 2026-12-31 작은 회사까지 넓혔다 — 새로 든 회사의 옛 분기를 한 번 받는다
    con.commit()
    if cut:
        return f"{cut} · {len(acc):,}곳 · 새 분기 {new:,}곳"
    c = cash_us(con, {f"US:{t}": k for k, t in who.items()}, get=get)
    return f"표 {n}장 · {len(acc):,}곳 · 새 분기 {new:,}곳 · 현금흐름 {c} · 빈 분기 채움 {fill_us(con, {f'US:{t}': k for k, t in who.items()}, get=get)}"


def _concept(cik: int, tag: str, get) -> list[dict]:
    fs = ((get(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{tag}.json") or {}).get("units") or {}).get("USD") or []
    return sorted((f for f in fs if f.get("start") and f["end"] >= "2024-08-01"), key=lambda f: f["filed"])


def fill_us(con, cik: dict[str, int], *, get=_sec, cap: int = 400, budget: float = 900) -> str:
    """묶음표는 달력 분기마다 회사당 한 줄이라, 분기가 달력과 어긋나는 회사(코스트코)는 한 분기가 빠진다. 매출·순이익에 빈칸이 있는 회사만 회사별 이력으로 채운다(분기마다 한 번)."""
    n, t0 = 0, time.time()
    for cid, e in con.execute("SELECT id, e FROM co WHERE mk='US' ORDER BY cap DESC").fetchall():
        if n >= cap or time.time() - t0 > budget:
            break
        if cid not in cik or meta(con, f"fill:{cid}") == e:
            continue
        vs: Vals = defaultdict(dict)
        for k, s, x, v in con.execute("SELECT item, s, e, v FROM val WHERE id=? AND item IN ('rev','op','ni')", (cid,)):
            vs[k][(s, x)] = v
        r = row(vs, e)
        if None not in r["rev"] and None not in r["ni"] and (None not in r["op"] or r["op"] == [None] * 3):
            continue
        try:
            for k, tags in US_FLOW.items():
                for tag in tags:
                    for f in _concept(cik[cid], tag, get):
                        key = (f["start"], f["end"])
                        if key not in vs[k] or k == "rev" and f["val"] > vs[k][key]:
                            vs[k][key] = float(f["val"])
                            con.execute("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", (cid, k, *key, float(f["val"])))
        except Exception as exc:                                     # noqa: BLE001
            log.warning("quarter_report: %s 빈 분기를 못 채움: %s", cid, type(exc).__name__)
            continue
        n += 1
        meta(con, f"fill:{cid}", e)
    con.commit()
    return f"{n:,}곳"


def cash_us(con, cik: dict[str, int], *, get=_sec, cap: int = CASH_RUN, budget: float = 1200) -> str:
    """현금흐름표는 누적으로만 내는 회사가 많아 회사별로 받는다 — 아직 이번 분기 현금흐름이 없는 회사, 큰 곳부터."""
    todo = [r[0] for r in con.execute("""SELECT id FROM co WHERE mk='US' AND (SELECT count(DISTINCT v.item) FROM val v WHERE v.id=co.id AND v.item IN ('ocf','ppe') AND v.e=co.e)<2
        AND COALESCE((SELECT v FROM kv WHERE k='cash:'||co.id), '')<>co.e||':3' ORDER BY cap DESC""")]
    n, t0, left, bad = 0, time.time(), len(todo), 0
    for cid in todo[:cap]:
        if time.time() - t0 > budget or cid not in cik:
            continue
        if bad >= 5:
            break
        e = con.execute("SELECT e FROM co WHERE id=?", (cid,)).fetchone()[0]
        try:
            for k, tags in US_CASH.items():
                for tag in tags:
                    fs = _concept(cik[cid], tag, get)
                    con.executemany("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", [(cid, k, f["start"], f["end"], float(f["val"])) for f in fs])
                    if fs and max(f["end"] for f in fs) >= e:         # 항목 이름을 바꾼 회사는 옛 이름에 옛 값만 남아 있다
                        break
            n, left, bad = n + 1, left - 1, 0
        except Exception as exc:                                     # noqa: BLE001 — 못 물어본 것은 '세 번 물어도 없음' 에 세지 않는다
            log.warning("quarter_report: %s 현금흐름 실패: %s", cid, exc)
            bad += 1
            continue
        p, _, k = meta(con, f"cash:{cid}").partition(":")
        meta(con, f"cash:{cid}", f"{e}:{min(int(k or 0) + 1, 3) if p == e else 1}")
    con.commit()
    return f"{n:,}곳" + (f"(남은 {left:,}곳)" if left else "")


# ── 중국 본토: 공시 집계 ────────────────────────────────────────────────
CN = (("RPT_DMSK_FN_INCOME", {"rev": "TOTAL_OPERATE_INCOME", "op": "OPERATE_PROFIT", "ni": "PARENT_NETPROFIT"}),
      ("RPT_DMSK_FN_CASHFLOW", {"ocf": "NETCASH_OPERATE", "ppe": "CONSTRUCT_LONG_ASSET"}), ("RPT_DMSK_FN_BALANCE", {"inv": "INVENTORY"}))


def _em(report: str, day: str, page: int) -> dict:
    import requests
    r = requests.get("https://datacenter.eastmoney.com/securities/api/data/v1/get", timeout=40, params={
        "reportName": report, "columns": "ALL", "pageSize": 500, "pageNumber": page, "sortColumns": "SECURITY_CODE", "sortTypes": 1, "filter": f"(REPORT_DATE='{day}')"})
    r.raise_for_status()
    return (r.json() or {}).get("result") or {}


def sync_cn(con, *, now: datetime | None = None, get=_em, uni=None, out=print) -> str:
    """분기 말마다 전 상장사. 누적 값이라 석 달 값은 앞 분기를 빼서 만든다. 낸 회사가 다 차면 일주일에 한 번만 다시 묻는다."""
    now = now or datetime.now(KST)
    uni = uni if uni is not None else {t: x for t, x in universe("CN").items() if (x[2] or 0) >= FLOOR["CN"]}
    if not uni:
        return "중국 종목표를 못 읽었습니다"
    e = qend(*yq((now.date() - timedelta(days=12)).isoformat()))
    cur = [x for x in (back(e, 1), back(e, 2)) if x >= FIRST and (now.date() - _d(x)).days <= 200]
    say = []
    for x in cur:
        need = [x] + [y for y in (back(x, i) for i in range(1, 10)) if not meta(con, f"cn:{y}")]
        at_, cnt = (meta(con, f"cn:{x}").split("|") + ["", ""])[:2]
        if at_ and now - datetime.fromisoformat(at_) < (timedelta(days=7) if int(cnt or 0) >= len(uni) * .97 else timedelta(hours=20)):
            say.append(f"{label(x)} 최근에 받음({cnt}곳)")
            need = need[1:]                                          # 견줄 옛 분기를 덜 받았으면 그것만 마저 받는다
        for y in need:
            rows, seen, note = [], set(), {}
            for rep, cols in CN:
                pg, last = 1, 1
                while pg <= last:
                    d = get(rep, y, pg)
                    last = int(d.get("pages") or 0)
                    for r in d.get("data") or []:
                        c = str(r["SECURITY_CODE"])
                        t = f"{c}.{'SS' if c[:1] in '69' else 'SZ'}"
                        if t not in uni:
                            continue
                        seen.add(t)
                        note[t] = max(note.get(t, ""), str(r.get("NOTICE_DATE") or "")[:10])
                        for k, f in cols.items():
                            if isinstance(r.get(f), (int, float)):
                                rows.append((f"CN:{t}", k, "" if k == "inv" else f"{y[:4]}-01-01", y, float(r[f])))
                    pg += 1
                    time.sleep(.2 if get is _em else 0)
            con.executemany("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", rows)
            if y == x:
                for t in seen:
                    nm, ind, cap, d = uni[t]
                    con.execute("INSERT INTO co VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, ind=excluded.ind, cap=CASE WHEN excluded.e>co.e THEN excluded.cap ELSE co.cap END, "
                                "cap_d=CASE WHEN excluded.e>co.e THEN excluded.cap_d ELSE co.cap_d END, e=MAX(co.e, excluded.e), filed=excluded.filed, at=excluded.at", (
                                    f"CN:{t}", "CN", t, nm, ind, "", cap, d, y, note[t], f"https://data.eastmoney.com/bbsj/{t[:6]}.html", "CNY", now.isoformat(timespec="minutes"), "", 0))
                say.append(f"{label(y)} {len(seen):,}곳")
            meta(con, f"cn:{y}", f"{now.isoformat(timespec='minutes')}|{len(seen)}")
    con.commit()
    return " · ".join(say) or "받을 분기가 아직 없습니다"


# ── 일본·대만·홍콩·유럽: 야후 ────────────────────────────────────────────
YH = {"rev": ("i", "Total Revenue"), "op": ("i", "Operating Income"), "ni": ("i", "Net Income Common Stockholders"), "ocf": ("c", "Operating Cash Flow"), "ppe": ("c", "Purchase Of PPE", "Capital Expenditure"),
      "inv": ("b", "Inventory"), "fin": ("b", "Finished Goods"), "wip": ("b", "Work In Process"), "raw": ("b", "Raw Materials")}
TOP = {"JP": 450, "TW": 300, "HK": 300, "EU": 1200, "US": 900}


def _yahoo(tk: str) -> tuple[dict, str]:
    import yfinance as yf

    from bot.abroad_quarters import loud, money
    from bot.finviz_client import is_rate_limit_error
    t, d = yf.Ticker(tk), {"c": None, "b": None}
    with loud():                                                     # 요청 제한이 빈 표로 오면 멀쩡한 회사가 한 달 동안 '자료 없음' 이 된다
        d["i"] = t.quarterly_income_stmt
        for k, name in (("c", "quarterly_cashflow"), ("b", "quarterly_balance_sheet")):
            try:
                d[k] = getattr(t, name)
            except Exception as exc:                                 # noqa: BLE001 — 현금흐름·재고 표가 없어도 손익은 싣는다
                if is_rate_limit_error(exc):
                    raise
    try:
        info = t.info or {}
    except Exception:                                                # noqa: BLE001 — 요약이 막히면 숫자에 실린 통화를 쓴다
        info = {}
    return d, money(t, info)


def of_yahoo(d: dict) -> dict[tuple[str, str, str], float]:
    """야후 표 셋 → {(항목, 시작, 끝): 값}. 시작은 회사가 석 달마다 내는지 여섯 달마다 내는지로 정한다."""
    es = sorted({c.date() for c in (d["i"].columns if d["i"] is not None and len(d["i"]) else [])})
    gap = min(((b - a).days for a, b in zip(es, es[1:])), default=0)
    n = 91 if 80 <= gap <= 100 else 182 if 170 <= gap <= 195 else 0
    out = {}
    if not n:
        return out
    for k, (w, *names) in YH.items():
        df = d[w]
        nm = next((x for x in names if df is not None and x in df.index), None)
        if not nm:
            continue
        for c, v in df.loc[nm].items():
            if v == v and v is not None:
                e = c.date()
                out[(k, "" if w == "b" else (e - timedelta(days=n - 1)).isoformat(), e.isoformat())] = abs(float(v)) if k == "ppe" else float(v)
    return out


def sync_yahoo(con, *, now: datetime | None = None, get=_yahoo, unis=None, paused=None, cap: int = YAHOO_RUN, sleep=time.sleep, out=print) -> str:
    """새 분기가 나왔을 만한 회사부터(마지막 분기 말에서 석 달 열흘 뒤). 아직이면 닷새 뒤 다시 묻는다."""
    from bot.finviz_client import is_rate_limit_error
    if paused is None:
        from bot.finviz_client import yf_paused as paused
    if paused():
        return "야후 일시정지"
    now = now or datetime.now(KST)
    todo = []
    from bot.index_members import of
    for mk in ("US", "JP", "TW", "HK", "EU"):
        u = (unis or {}).get(mk) if unis is not None else universe(mk) if mk != "US" else us_all(ciks())
        if mk == "US":                                               # SEC 묶음표에 새 분기가 없는 회사만 — 해외 회사(ASML·알리바바)와 SEC 자료에 구멍이 난 회사(씨티·듀크에너지, 2026-12-31 실측)
            ok_ = {r[0][3:] for r in con.execute("SELECT id, e FROM co WHERE mk='US' AND url LIKE '%sec.gov%'") if (now.date() - _d(r[1])).days < 150}
            u = {t: x for t, x in (u or {}).items() if t not in ok_ and (meta(con, f"yus:{t}") or "0") < (now - timedelta(days=5)).isoformat()}
        must = of(mk)
        con.executemany("UPDATE co SET cap=?, cap_d=? WHERE id=? AND cap IS NULL", [(x[2], x[3], f"{mk}:{t}") for t, x in (u or {}).items() if x[2]])      # 숫자를 먼저 받고 시가총액이 나중에 온 회사
        big = sorted(((t, x) for t, x in (u or {}).items() if x[2] is None or x[2] >= (3e8 if mk == "US" else FLOOR.get(mk, 0))), key=lambda x: -(x[1][2] or 0))
        big = [b for i, b in enumerate(big) if i < TOP[mk] or b[0] in must]      # 지수에 드는 회사는 순위와 상관없이
        for i, (t, x) in enumerate(big):
            r = con.execute("SELECT e, at, why, url LIKE '%sec.gov%' FROM co WHERE id=?", (f"{mk}:{t}",)).fetchone()
            e, a, w, sec = r or ("", "", "", 0)
            rev = {(s, z): v for s, z, v in con.execute("SELECT s, e, v FROM val WHERE id=? AND item='rev'", (f"{mk}:{t}",))} if e else {}
            n = step({"rev": rev}) if e else 3
            if a and not sec and (now - datetime.fromisoformat(a) < timedelta(days=30 if w else 5) or rev and max(z for _s, z in rev) == e and (now.date() - _d(e)).days < n * 30 + 15):
                continue
            todo.append((bool(a), i, mk, t, x))
    todo.sort(key=lambda x: x[:2])
    ok = bad = 0
    why = ""
    for i, (_a, _i, mk, t, (nm, ind, mc, d)) in enumerate(todo[:cap]):
        if i:
            sleep(1.2)
        cid, err, vals, cur = f"{mk}:{t}", "", {}, ""
        if mk == "US":
            meta(con, f"yus:{t}", now.isoformat())
        try:
            raw, cur = get(t)
            vals = of_yahoo(raw)
            err = "" if vals else "야후에 이어지는 분기 자료가 없습니다"
        except Exception as exc:                                     # noqa: BLE001
            if is_rate_limit_error(exc):
                why = "야후가 요청을 제한해 다음 실행이 잇습니다"
                break
            err = f"받지 못했습니다({type(exc).__name__})"
            if (bad := bad + 1) >= 12 and not ok:
                why = "야후가 내리 실패해 멈췄습니다"
                break
        e = max((x for k, s, x in vals if s and k in ("rev", "ni")), default="")
        ok += bool(e)
        con.executemany("INSERT OR REPLACE INTO val VALUES(?,?,?,?,?)", [(cid, k, s, x, v) for (k, s, x), v in vals.items()])
        con.execute("INSERT INTO co VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, ind=excluded.ind, cap=excluded.cap, cap_d=excluded.cap_d, e=MAX(co.e, excluded.e), "
                    "cur=COALESCE(NULLIF(excluded.cur, ''), co.cur), at=excluded.at, why=excluded.why", (cid, mk, t, nm, ind, "", mc, d, e, "", f"https://finance.yahoo.com/quote/{t}/financials", cur, now.isoformat(timespec="minutes"), err, 0))
        con.commit()
    left = max(len(todo) - ok - bad, 0)
    return f"{ok:,}곳 받음 · 실패 {bad}" + (f" · {why}" if why else f" · 남은 {left:,}곳" if left else "")


# ── 화면이 읽는 자료 ────────────────────────────────────────────────────
KEYS = ("tk", "name", "seg", "ind", "cap", "capd", "e", "filed", "url", "cur", "n", "es", "rev", "op", "ni", "fcf", "inv", "fin", "wip", "raw", "etc", "emp", "util", "sig", "new", "top", "why", "ocf", "was", "high", "say", "th", "org", "idx", "p", "mat", "per")


SHAPE = "|2"                           # 화면 자료의 모양 — 칸의 뜻을 바꾸면 올린다. 배포 뒤 첫 확인(2분마다)이 새 모양으로 다시 만든다


def _slim(v):
    """숫자를 다섯 자리로 줄인다 — 화면은 억·조로 적고 비율은 한 자리까지다."""
    if isinstance(v, list):
        return [_slim(x) for x in v]
    if isinstance(v, float):
        return int(v) if abs(v) < 1e5 and v == int(v) else float(f"{v:.6g}")
    return v


def cap_day(mk: str) -> str:
    """시가총액 표의 가장 최근 날. 한국은 KRX(아래 `pull_kr_caps`), 나머지는 나라별 전 종목 표(마감 서너 시간 뒤 받는다)."""
    if mk == "KR":
        return _kr_caps()[0]
    from bot import world_sectors as ws
    return max(ws.stored_dates({"CN": "CN_A"}.get(mk, mk)), default="")


def _kr_caps() -> tuple[str, dict[str, float]]:
    try:
        d = json.loads(db_path().with_name("quarter_report_cap_KR.json").read_text(encoding="utf-8"))
        return d["day"], d["cap"]
    except (OSError, ValueError, KeyError, TypeError):
        return "", {}


def caps(mk: str) -> dict[str, tuple[float, str]]:
    """{종목: (시가총액, 그날)} — 가장 최근에 마감한 날. 표에 없는 회사는 회사 줄에 적힌 값을 그대로 쓴다."""
    if mk == "KR":
        d, m = _kr_caps()
        return {t: (v, d) for t, v in m.items()}
    try:
        return {t: (x[2], x[3]) for t, x in (us_all(ciks()) if mk == "US" else universe(mk)).items() if x[2] and x[3]}
    except Exception as exc:                                         # noqa: BLE001 — 시총을 못 고쳐도 숫자는 싣는다
        log.warning("quarter_report: %s 시가총액 표를 못 읽었습니다: %s", mk, exc)
        return {}


def pull_kr_caps(con, *, now: datetime | None = None, day=krx_day) -> str:
    """마감 한 시간 뒤부터 그날 KRX 시가총액을 한 번 받는다. 아직 안 나왔으면 30분 뒤 다시. 받은 날(안 받았으면 빈 글)."""
    from bot.kr_session import last_closed_session
    now = now or datetime.now(KST)
    d = last_closed_session(now - timedelta(hours=1))
    if not d or d <= _kr_caps()[0] or now.isoformat() < meta(con, "capkr:next"):
        return ""
    meta(con, "capkr:next", (now + timedelta(minutes=30)).isoformat())
    try:
        px = day(d, back_days=0)
    except Exception as exc:                                         # noqa: BLE001 — 사유에 계정 값이 섞일 수 있어 종류만
        log.warning("quarter_report: %s KRX 시가총액을 못 받았습니다(%s)", d, type(exc).__name__)
        return ""
    if len(px) < 1500:                                               # 한 시장만 온 날·집계 전 — 다 온 뒤에 바꾼다
        return ""
    p = db_path().with_name("quarter_report_cap_KR.json")
    tmp = p.with_name(f"{p.name}.{os.getpid()}")
    tmp.write_text(json.dumps({"day": d, "cap": {c: v[3] for c, v in px.items() if v[3] > 0}}), encoding="utf-8")
    os.replace(tmp, p)
    return d


def recap(con, *, now: datetime | None = None, day=krx_day) -> list[str]:
    """새 날의 시가총액이 왔거나, 받은 회사 수가 화면 자료를 만들 때와 달라진 나라만 다시 만든다."""
    pull_kr_caps(con, now=now, day=day)
    have = dict(con.execute("SELECT mk, count(*) FROM co GROUP BY mk"))
    todo = [mk for mk in MKS if mk in have and ((d := cap_day(mk)) and d + SHAPE != meta(con, f"cap:{mk}") or str(have[mk]) != meta(con, f"n:{mk}"))]      # 수집이 도중에 멈추면 받은 회사와 화면이 갈린다
    build(con, todo)
    return todo


def rows(con, mk: str) -> list[dict]:
    vals: dict[str, Vals] = defaultdict(lambda: defaultdict(dict))
    for i, k, s, e, v in con.execute("SELECT id, item, s, e, v FROM val WHERE id>=? AND id<?", (f"{mk}:", f"{mk};")):
        vals[i][k][(s, e)] = v
    news: dict[str, list] = defaultdict(list)
    for i, e, tag, sec, t in con.execute("SELECT id, e, tag, sec, t FROM news WHERE id>=? AND id<? ORDER BY id, e, n", (f"{mk}:", f"{mk};")):
        news[f"{i}|{e}"].append((tag, sec, t))
    ind, kor = _ko(mk), _names(con, mk)
    hk = _hk_ind() if mk == "HK" else {}
    fresh = caps(mk)
    from bot import index_members, quarter_price
    px = quarter_price.paths(con, mk)
    pr, mid0 = quarter_price.recent(con, mk, px), quarter_price.drift(px)
    idx, ex = index_members.of(mk), _us_ex() if mk == "US" else index_members.jp_ex() if mk == "JP" else {}
    out = []
    for i, tk, name, d, seg, cap, capd, e, filed, url, cur, why in con.execute("SELECT id, tk, name, ind, seg, cap, cap_d, e, filed, url, cur, why FROM co WHERE mk=? ORDER BY cap DESC", (mk,)):
        if not e or label(e) < label(FIRST):
            continue
        d = d or hk.get(tk, "")
        cap, capd = fresh.get(tk) or (cap, capd)
        x = row(vals[i], e)
        if mk == "US" and x["rev"][0] is None and _SHELL.search(name):
            continue
        if all(x[k][0] is None for k in ("rev", "op", "ni")) and not news.get(f"{i}|{e}") and mk != "KR":
            continue
        ns = news.get(f"{i}|{e}") or []
        x["ind"] = ind.get(d, d)
        sig = signals(x)
        if any(t[0] in ("신사업", "신제품·개발") for t in ns):
            sig.append("new")
        x.update(tk=tk, name=kor.get(tk) or name, seg=seg or index_members.exchange(mk, tk, ex.get(tk, "")), idx=idx.get(tk, []), ind=ind.get(d, d), cap=cap, capd=capd, e=e, filed=filed, url=url, cur=cur, why=why or "", sig=sig, new=len(ns), top=list(ns[0][::2]) if ns else [], say=say(x, sig), th=themes(ns), org=name if kor.get(tk, name) != name else "")
        x["p"], x["mat"] = pr.get(tk) or [None] * 5, quarter_price.match(vals[i], e, px.get(tk) or {}, mid0)
        x["per"] = quarter_price.price_tag(vals[i], e, cap, x["p"][0]) if (cur or "") == HOME[mk] else None
        out.append(x)
    mid = [statistics.median(v) if len(v := [x["p"][j] for x in out if x["p"][j] is not None]) >= 20 else None for j in range(5)]
    for x in out:
        x["say"] = " ".join(s for s in (x["say"], quarter_price.talk(x, mid)) if s)
    return sorted(({k: _slim(x.get(k)) for k in KEYS} for x in out), key=lambda x: -(x["cap"] or 0))


def _ko(mk: str) -> dict[str, str]:
    """업종 영문 → 한국어. 나라별 전 종목 표가 같이 실어 온 이름을 쓴다."""
    if mk in ("KR", "EU"):
        return {}
    try:
        from bot import world_sectors as ws
        key = {"CN": "CN_A"}.get(mk, mk)
        lab = (ws.load_snapshot(key, max(ws.stored_dates(key))) or {}).get("labels") or {}
        return {**(lab.get("sec") or {}), **(lab.get("ind") or {})}
    except Exception as exc:                                         # noqa: BLE001 — 이름을 못 옮기면 영어 그대로
        log.warning("quarter_report: 업종 이름을 못 읽었습니다: %s", exc)
        return {}


def _names(con, mk: str) -> dict[str, str]:
    """{종목: 한글 이름} — 다른 화면이 이미 옮겨 둔 것만 쓴다. 외부 호출 0."""
    if mk not in ("CN", "JP", "TW", "HK"):
        return {}
    try:
        from bot.chart_translate import translate_names_kr
        from bot.earn_results import asia_names
        return {**(translate_names_kr(con.execute("SELECT tk, name FROM co WHERE mk=?", (mk,)).fetchall(), cache_only=True) or {}), **asia_names()}
    except Exception as exc:                                         # noqa: BLE001 — 이름을 못 옮기면 원래 이름 그대로
        log.warning("quarter_report: 한글 이름을 못 읽었습니다: %s", exc)
        return {}


def out_path(mk: str) -> Path:
    return db_path().with_name(f"quarter_report_{mk}.json")


def build(con, mks=MKS) -> dict[str, int]:
    """나라마다 한 파일 — 화면이 요청할 때 다시 계산하지 않게 미리 구워 둔다."""
    from bot.quarter_price import scores
    n = {}
    for mk in mks:
        d = cap_day(mk)
        rs = rows(con, mk)
        p = out_path(mk)
        tmp = p.with_name(p.name + f".{os.getpid()}")
        tmp.write_text(json.dumps({"k": KEYS, "r": [[x[k] for k in KEYS] for x in rs], "f": scores(mk)}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, p)
        meta(con, f"cap:{mk}", d + SHAPE)
        meta(con, f"n:{mk}", str(con.execute("SELECT count(*) FROM co WHERE mk=?", (mk,)).fetchone()[0]))
        n[mk] = len(rs)
    return n


def api(q: dict) -> dict:
    """화면의 요청 — at=나라 자료를 만든 때, m=나라 전체, id=회사 하나의 새 문장과 가동률 품목."""
    if (mk := q.get("at")) in MKS:
        try:
            return {"ok": True, "at": str(out_path(mk).stat().st_mtime_ns)}
        except OSError:
            return {"ok": False, "why": "아직 첫 수집 전입니다."}
    if (mk := q.get("m")) in MKS:
        try:
            return {"ok": True, "at": str(out_path(mk).stat().st_mtime_ns), **json.loads(out_path(mk).read_text(encoding="utf-8"))}
        except FileNotFoundError:
            return {"ok": False, "why": "아직 첫 수집 전입니다."}
    cid = str(q.get("id") or "")
    if not re.fullmatch(r"[A-Z]{2}:[\w.\-]{1,14}", cid) or not db_path().exists():
        return {"ok": False, "why": "회사를 찾지 못했습니다."}
    with closing(sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True, timeout=10)) as con:
        r = con.execute("SELECT e FROM co WHERE id=?", (cid,)).fetchone()
        if not r:
            return {"ok": False, "why": "회사를 찾지 못했습니다."}
        e = r[0]
        seen = con.execute("SELECT n FROM seen WHERE id=? AND e=?", (cid, e)).fetchone()
        old = dict(con.execute("SELECT name, v FROM rate WHERE id=? AND e=?", (cid, back(e, 1)))) if cid[:2] == "KR" else {}
        from bot.quarter_price import chart
        return {"ok": True, **chart(con, cid, e), "news": con.execute("SELECT tag, sec, t FROM news WHERE id=? AND e=? ORDER BY n", (cid, e)).fetchall(), "seen": seen[0] if seen else None,
                "rate": [[n, v, old.get(n)] for n, v in con.execute("SELECT name, v FROM rate WHERE id=? AND e=?", (cid, e))]}


# ── 실행 ──────────────────────────────────────────────────────────────
def sync(now: datetime | None = None, out=print, only: tuple = ()) -> int:
    now = now or datetime.now(KST)
    lock = _alone(900)
    if lock is None:
        out("❌ 다른 수집이 15분 넘게 돌고 있어 시작하지 못했습니다")
        return 1
    with lock, closing(connect()) as con:
        try:
            recap(con, now=now)
        except Exception:                                            # noqa: BLE001 — 시총 때문에 새 보고서를 못 읽으면 안 된다
            log.exception("quarter_report: 시가총액을 못 고쳤습니다")
        try:
            from bot.index_members import pull
            pull(now=now)
        except Exception:                                            # noqa: BLE001 — 지수 이름 때문에 보고서를 못 읽으면 안 된다
            log.exception("quarter_report: 지수 구성종목을 못 받았습니다")
        from bot import quarter_price
        try:
            out("주가 등락: " + quarter_price.pull_perf(con, now=now))
        except Exception:                                            # noqa: BLE001 — 주가를 못 받아도 실적은 싣는다
            log.exception("quarter_report: 주가 등락을 못 받았습니다")
        for name, fn, mks in (("미국", sync_us, ("US",)), ("중국", sync_cn, ("CN",)), ("한국", sync_kr, ("KR",)), ("일본·대만·홍콩·유럽", sync_yahoo, ("JP", "TW", "HK", "EU", "US"))):
            if only and name not in only:
                continue
            try:
                s = fn(con, now=now)
            except Exception as exc:                                 # noqa: BLE001 — 한 나라가 나머지를 막지 않는다
                log.exception("quarter_report: %s 실패", name)
                s = f"실패({type(exc).__name__}: {str(exc)[:80]})"
            con.commit()
            meta(con, f"run:{name}", f"{datetime.now(KST).isoformat(timespec='minutes')}|{s}")
            out(f"{name}: {s} → 화면 " + " · ".join(f"{LAND[k]} {n:,}곳" for k, n in build(con, mks).items()))
        if not only:
            try:
                out("한국 지난 분기: " + fill_kr(con, now=now))
            except Exception:                                        # noqa: BLE001
                log.exception("quarter_report: 한국 지난 분기를 못 채웠습니다")
            quarter_price.sync(con, now=now, out=out)
            build(con)
        meta(con, "at", datetime.now(KST).isoformat(timespec="minutes"))
    from bot.quarter_report_page import regenerate
    regenerate()
    try:                                                             # 산업분석의 주가 문단이 이 파일들을 읽는다
        from bot.industry_page import regenerate as industry
        industry()
    except Exception:                                                # noqa: BLE001 — 다른 화면 때문에 이 수집이 실패로 끝나지 않게
        log.exception("quarter_report: 산업분석 화면을 다시 못 그렸습니다")
    return 0


def find(tks: list[str], out=print) -> int:
    """미국 회사가 왜 안 보이나 — 종목표·SEC 번호·받은 숫자·화면 순서로 짚는다. 읽기만 한다."""
    xs, d = _us_rows()
    raw_, cik = {str(x["sym"]).rpartition(":")[2].replace(".", "-"): x for x in xs}, ciks()
    uni = us_all(cik)
    out(f"미국 종목표 {d or '없음'} {len(xs):,}줄 · 골라낸 회사 {len(uni):,}곳")
    with closing(sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True)) as con:
        for t in (t.upper().replace(".", "-") for t in tks):
            x, r = raw_.get(t), con.execute("SELECT e, url, at, why FROM co WHERE id=?", (f"US:{t}",)).fetchone()
            out(f"{t}: 종목표 " + (f"{x['sym']} 시총 {x['cap'] or 0:,.0f} 가중 제외 {x['fx']}" if x else "없음") + f" · SEC 번호 {cik.get(t, '없음')} · 대상 {'예' if t in uni else '아니오'} · 받은 분기 {f'{r[0]} ({r[1][:28]} · {r[2]}) {r[3]}' if r else '없음'}")
    return 0


def check(out=print) -> int:
    if not db_path().exists():
        out("❌ 저장분이 없습니다 — 첫 수집 전입니다")
        return 1
    with closing(sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True)) as con:
        out(f"마지막 수집 {meta(con, 'at') or '아직 끝난 적 없음'}")
        for k, v in con.execute("SELECT k, v FROM kv WHERE k LIKE 'run:%'"):
            out(f"  {k[4:]}: {v.replace('|', ' ')}")
        for mk in MKS:
            rs = rows(con, mk)
            if not rs:
                out(f"⏳ {LAND[mk]}: 0곳")
                continue
            try:
                n = len(json.loads(out_path(mk).read_text(encoding="utf-8"))["r"])
            except (OSError, ValueError, KeyError):
                n = 0
            if n != len(rs):
                out(f"⚠️ {LAND[mk]}: 화면 자료에는 {n:,}곳뿐입니다 — 평일 낮 2분마다 도는 확인이나 다음 수집이 다시 만듭니다")
            if mk == "KR":
                w = con.execute("SELECT count(*) FROM co WHERE mk='KR' AND why=?", (WAIT_TXT,)).fetchone()[0]
                out(f"   한국 원문까지 읽은 곳 {len(rs) - w:,} · 남은 곳 {w:,}")
            f = lambda k: sum(x[k][0] is not None for x in rs)       # noqa: E731
            out(f"✅ {LAND[mk]} {len(rs):,}곳(시가총액 {cap_day(mk) or '날짜 모름'}) — 매출 {f('rev'):,} · 영업이익 {f('op'):,} · 순이익 {f('ni'):,} · FCF {f('fcf'):,} · 재고 {f('inv'):,}(종류 {f('fin'):,}) · 가동률 {f('util'):,} · 직원 {f('emp'):,} · 새 문장 {sum(x['new'] > 0 for x in rs):,}")
        try:
            rs = con.execute("SELECT f, got, num, txt FROM live ORDER BY got DESC LIMIT 8").fetchall()
            n, w = con.execute("SELECT count(*), sum(num IS NULL OR txt IS NULL) FROM live").fetchone()
            out(f"⚡ 실시간: 마지막 반영 {meta(con, 'live') or '없음'} · 받은 보고서 {n:,}건 · 남은 것 {w or 0:,}건")
            for f, got, a, b in rs:
                out(f"   {json.loads(f)['name']}: 접수 확인 {got[5:16]} → 숫자 {(a or '')[11:16] or '아직'} · 원문 {(b or '')[11:16] or '아직'}")
        except sqlite3.OperationalError:
            out("⚡ 실시간: 아직 돈 적이 없습니다")
        bad = con.execute("SELECT why, count(*) FROM co WHERE why<>'' GROUP BY why ORDER BY 2 DESC LIMIT 6").fetchall()
        for w, n in bad:
            out(f"  ⚠️ {n:,}곳: {w}")
    return 0


def why(code: str, out=print) -> int:
    """한 회사를 지금 받아 단계마다 찍는다. DART 를 일고여덟 번 부르고, 저장하지 않는다."""
    from bot.env_keys import env_key
    dart = Dart(env_key("DART_API_KEY") or "")
    if not dart.key:
        out("❌ DART 키가 없습니다")
        return 1
    code, today = code.split(".")[0].zfill(6), datetime.now(KST).date()
    fl: dict = {}
    for a, b in ((264, 177), (176, 89), (88, 0)):
        fl.update(filings(dart, today - timedelta(days=a), today - timedelta(days=b)))
    es = sorted(e for c, e in fl if c == code)
    if not es:
        out(f"❌ {code}: 최근 아홉 달 안에 낸 정기보고서가 없습니다(12월 결산이 아닌 회사는 다루지 않습니다)")
        return 1
    e = es[-1]
    f = fl[(code, e)]
    out(f"{f['name']} {label(e)} 보고서 {f['rcept']} · {f['filed']} 제출")
    res = kr_one(dart, code, f, e, fl.get((code, back(e, 1))), None, out)
    vs: Vals = defaultdict(dict)
    for (k, s, t), v in res["vals"].items():
        vs[k][(s, t)] = v
    x = row(vs, e)
    for k in ("rev", "op", "ni", "fcf", "inv", "fin", "wip", "raw", "etc", "emp", "util"):
        out(f"  {k:5} 이번 {x[k][0]} · 직전 {x[k][1]} · 1년 전 {x[k][2]}")
    out("  신호 " + (", ".join(SIGNS[s][0] for s in signals(x)) or "없음"))
    for tag, sec, t in res["news"]:
        out(f"  [{tag}] {sec}: {t[:160]}")
    for w in res["why"]:
        out(f"  ⚠️ {w}")
    out(f"DART {dart.n}번")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="분기실적분석")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sync", action="store_true")
    g.add_argument("--live", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--why", metavar="종목코드")
    g.add_argument("--find", metavar="AMAT", nargs="+")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    return find(a.find) if a.find else why(a.why) if a.why else check() if a.check else live() if a.live else sync()


if __name__ == "__main__":
    raise SystemExit(main())
