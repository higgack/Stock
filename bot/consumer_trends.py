"""🌍 글로벌 소비 트렌드 — 유행을 말이 아니라 통계로 확인한다(목록·설명은 `bot.trend_catalog`).

  1 교역   UN Comtrade 월별 수입(무료 · 키 없음). 큰 소비국 21곳이 품목마다 얼마나 사들이나, 그중 한국산은 얼마나 되나.
  2 회사   `bot.consumer_growth` 가 분기 공시에서 읽은 매출 성장.
  3 관심   위키백과 월별 조회수(보조). 못 받으면 그 칸만 비고 판정에는 쓰지 않는다.
  4 발굴   주 1회 Claude 구독 한도로 새 유행 후보를 찾는다. **교역 통계로 확인되기 전에는 '미확인' 으로만 적는다.** 요금 결제 경로는 없다.

판정은 최근 석 달을 1년 전 같은 석 달과 견준다. 두 기간을 모두 낸 나라만 양쪽에 넣는다(늦게 내는 나라가 빠져 줄어 보이지 않게).
  cd ~/stock && .venv/bin/python -m bot.consumer_trends --check
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

from bot import consumer_growth as cg
from bot.trend_catalog import BY_HS, IMPORTERS, KOREA, KOREAN, LANDS, PRODUCTS, TRENDS, land

log = logging.getLogger("bot.consumer_trends")
KST = cg.KST
API = "https://comtradeapi.un.org/public/v1/"
FIRST_YM = "2023-07"
RECENT = 8                    # 늦게 내거나 고쳐 내는 나라를 다시 살필 최근 달 수
ROWS = 480                    # 한 번에 500행까지만 온다 — 품목 × 나라 × (전체·한국산)
PACE = 2.5
BUDGET_SEC = 1000
SCAN_DAYS = 3                         # 새 후보 찾기는 매주 금요일이라 같은 날 두 번째 실행만 막으면 된다
RETRY = timedelta(hours=4)            # 못 찾았으면 같은 날 13:30 실행이 다시
WIKI_PACE, WIKI_WAIT = 2, 600        # 문서 사이 간격 · 한 번 실행에서 위키백과가 기다리라는 시간을 지켜 줄 합계(초)
UA = "Mozilla/5.0 (compatible; consumer-trend-reader)"


def db_path() -> Path:
    return cg.db_path().parent / "trends.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS imp(hs TEXT, ym TEXT, cc INTEGER, usd REAL, kg REAL, kr REAL, PRIMARY KEY(hs, ym, cc)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS done(ym TEXT, cc INTEGER, part TEXT, rel TEXT, PRIMARY KEY(ym, cc, part)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS wiki(title TEXT, ym TEXT, v INTEGER, PRIMARY KEY(title, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cand(name TEXT PRIMARY KEY, js TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    return con


def _meta(con: sqlite3.Connection, k: str, v: str | None = None) -> str:
    if v is not None:
        with con:
            con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))
        return v
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


# ── 원천 ─────────────────────────────────────────────────────────────
class Comtrade:
    def __init__(self):
        import requests
        self.s, self.last = requests.Session(), 0.0
        self.s.headers["User-Agent"] = UA

    def _get(self, path: str, params: dict) -> list[dict]:
        why = ""
        for wait in (0, 15, 45):
            time.sleep(max(wait, PACE - (time.time() - self.last)))
            try:
                r = self.s.get(API + path, params=params, timeout=60)
            except OSError as exc:
                why = type(exc).__name__
                continue
            finally:
                self.last = time.time()
            if r.status_code == 200:
                d = r.json()
                if d.get("error"):
                    raise RuntimeError(f"원천 오류 — {str(d['error'])[:100]}")
                return d.get("data") or []
            why = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        raise cg.Blocked(f"UN 무역통계가 답하지 않습니다({why})")

    def released(self, ym: str) -> dict[int, str]:
        """그 달을 이미 낸 나라 → 마지막으로 낸 시각."""
        return {int(x["reporterCode"]): str(x.get("lastReleased") or "") for x in self._get("getDa/C/M/HS", {"period": ym.replace("-", "")}) if int(x["reporterCode"]) in IMPORTERS}

    def rows(self, ym: str, hs: list[str], ccs: list[int]) -> list[dict]:
        d = self._get("preview/C/M/HS", {"reporterCode": ",".join(map(str, ccs)), "period": ym.replace("-", ""), "cmdCode": ",".join(hs), "flowCode": "M", "partnerCode": f"0,{KOREA}",
                                         "partner2Code": 0, "motCode": 0, "customsCode": "C00"})
        if len(d) < 500:
            return d
        if len(ccs) == 1:
            raise RuntimeError(f"{ym} 응답이 500행에서 잘렸습니다")
        m = len(ccs) // 2
        return self.rows(ym, hs, ccs[:m]) + self.rows(ym, hs, ccs[m:])


def store(con: sqlite3.Connection, ym: str, hs: list[str], rel: dict[int, str], got: list[dict]) -> None:
    acc: dict[tuple, dict] = {}
    for x in got:
        k = (str(x["cmdCode"]), int(x["reporterCode"]))
        v = x.get("primaryValue")
        if k[0] not in hs or k[1] not in rel or v is None:
            continue
        a = acc.setdefault(k, {"usd": 0.0, "kg": None, "kr": 0.0})
        if int(x["partnerCode"]) == KOREA:
            a["kr"] = max(a["kr"], float(v))
        else:
            a["usd"], a["kg"] = max(a["usd"], float(v)), x.get("netWgt") or a["kg"]
    with con:
        for h in hs:
            con.executemany("DELETE FROM imp WHERE hs=? AND ym=? AND cc=?", [(h, ym, c) for c in rel])
        con.executemany("INSERT INTO imp VALUES(?,?,?,?,?,?)", [(h, ym, c, a["usd"], a["kg"], a["kr"]) for (h, c), a in acc.items() if a["usd"] > 0])
        con.executemany("INSERT OR REPLACE INTO done VALUES(?,?,?,?)", [(ym, c, h, r) for c, r in rel.items() for h in hs])


def order(now: datetime) -> list[str]:
    """받는 차례 — 최근 달과 그 1년 전을 짝지어 먼저(첫날부터 전년비가 나오게)."""
    ms, m = [], cg.back(now.strftime("%Y-%m"), 1)
    while m >= FIRST_YM:
        ms.append(m)
        m = cg.back(m, 1)
    out = []
    for m in ms:
        out += [x for x in (m, cg.back(m, 12)) if x in ms and x not in out]
    return out


def codes(con: sqlite3.Connection) -> list[str]:
    extra = {h for (js,) in con.execute("SELECT js FROM cand") for h in json.loads(js)["hs"]}
    from bot.humanoid_catalog import PARTS
    from bot.ai_layers import LAYERS
    extra |= {h for p in (*PARTS, *(p for y in LAYERS for p in y.topic.parts)) for h in p.hs}     # 휴머노이드 부품·AI 5단 — 소비재 평균에는 넣지 않는다
    return [p.hs for p in PRODUCTS] + sorted(extra - set(BY_HS))


def pull(con: sqlite3.Connection, src, *, now: datetime, until: float) -> int:
    hs, n = codes(con), 0
    ms = order(now)
    fresh = set(sorted(ms)[-RECENT:])
    for ym in ms:
        have = {(c, h): r for c, h, r in con.execute("SELECT cc, part, rel FROM done WHERE ym=?", (ym,))}
        if ym not in fresh and have and {h for _c, h in have} >= set(hs):
            continue
        if time.time() > until:
            break
        rel = src.released(ym)
        step = min(60, max(1, ROWS // (2 * max(1, len(rel)))))
        for i in range(0, len(hs), step):
            part = hs[i:i + step]
            need = {c: r for c, r in rel.items() if any(have.get((c, h)) != r for h in part)}
            if not need:
                continue
            if time.time() > until:
                return n
            store(con, ym, part, need, src.rows(ym, part, sorted(need)))
            n += 1
    return n


def pull_wiki(con: sqlite3.Connection, *, now: datetime, get=None, sleep=time.sleep) -> str:
    """위키백과(영어) 월별 조회수. 429 면 원천이 적어 준 시간(Retry-After)만큼 기다렸다 다시 묻고, 그래도 막히면 받은 데까지 두고 다음 실행이 잇는다."""
    import requests
    from urllib.parse import quote
    get = get or requests.get
    ua = UA + (f" {os.environ['WIKIMEDIA_CONTACT']}" if os.environ.get("WIKIMEDIA_CONTACT") else "")
    last = cg.back(now.strftime("%Y-%m"), 1)
    miss, waited = [], 0.0
    want = [t for t in TRENDS if t.wiki]
    have = {x for x, in con.execute("SELECT title FROM wiki WHERE ym=?", (last,))}

    def stop(why: str) -> str:
        return f"위키백과 관심도는 {len(want)}개 중 {len(have)}개까지 받았고 나머지는 다음 갱신에서 이어 받습니다({why}). 보조 자료라 판정에는 영향이 없습니다."
    for t in want:
        if t.wiki in have:
            continue
        sleep(WIKI_PACE)
        url = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{quote(t.wiki.replace(' ', '_'), safe='')}/monthly/{cg.back(last, 26).replace('-', '')}01/{now:%Y%m}01"
        try:
            r = get(url, headers={"User-Agent": ua}, timeout=20)
            while r.status_code == 429:
                w = str((getattr(r, "headers", None) or {}).get("retry-after") or "")
                w = max(int(w), 1) if w.isdigit() else 30
                if waited + w > WIKI_WAIT:
                    return stop("위키백과가 요청을 제한함")
                waited += w
                sleep(w)
                r = get(url, headers={"User-Agent": ua}, timeout=20)
        except OSError as exc:
            return stop(type(exc).__name__)
        if r.status_code == 404:
            miss.append(t.wiki)
            continue
        if r.status_code != 200:
            return stop(f"HTTP {r.status_code}")
        with con:
            con.executemany("INSERT OR REPLACE INTO wiki VALUES(?,?,?)", [(t.wiki, f"{x['timestamp'][:4]}-{x['timestamp'][4:6]}", int(x["views"])) for x in r.json().get("items") or [] if f"{x['timestamp'][:4]}-{x['timestamp'][4:6]}" <= last])
        have.add(t.wiki)
    return "" if not miss else "제목을 못 찾은 문서: " + ", ".join(miss)


# ── 계산 ─────────────────────────────────────────────────────────────
class Board:
    """받아 둔 수입을 한 번 읽어 품목 묶음마다 같은 잣대로 잰다."""

    def __init__(self, con: sqlite3.Connection):
        self.d: dict[str, dict[tuple, tuple]] = {}
        for h, ym, c, u, k, kr in con.execute("SELECT hs, ym, cc, usd, kg, kr FROM imp"):
            self.d.setdefault(h, {})[(ym, c)] = (u, k, kr)
        # 품목 하나라도 덜 받은 달·나라는 '냈다' 로 세지 않는다 — 덜 받은 것이 0 으로 읽힌다
        need = len(PRODUCTS)
        n: dict[tuple, int] = {}
        self.side: dict[str, set[tuple]] = {}                    # 소비재 밖 품목은 품목마다 받은 달이 다르다
        for ym, c, h in con.execute("SELECT ym, cc, part FROM done"):
            if h not in BY_HS:
                self.side.setdefault(h, set()).add((ym, c))
            n[(ym, c)] = n.get((ym, c), 0) + (h in BY_HS)
        self.av: dict[str, set[int]] = {}
        for (ym, c), k in n.items():
            if k >= need:
                self.av.setdefault(ym, set()).add(c)
        w: dict[int, float] = {}
        for x in self.d.values():
            for (_ym, c), v in x.items():
                w[c] = w.get(c, 0) + v[0]
        self.w = w
        self.end, self.cs, self.cs2 = "", set(), set()
        tot = sum(w.values())
        for ym in sorted(self.av, reverse=True):
            cs = self._all(ym, (0, 1, 2, 12, 13, 14))
            if tot and sum(w.get(c, 0) for c in cs) >= tot * .7:
                self.end, self.cs = ym, cs
                cs2 = cs & self._all(ym, (3, 4, 5, 15, 16, 17))
                self.cs2 = cs2 if sum(w.get(c, 0) for c in cs2) >= tot * .6 else set()
                break
        self.base = self.measure([p.hs for p in PRODUCTS]) if self.end else None

    def _all(self, ym: str, backs) -> set[int]:
        return set.intersection(*(self.av.get(cg.back(ym, b), set()) for b in backs))

    def _sum(self, hs, cs, off: int, i: int = 0) -> dict[int, float]:
        out = dict.fromkeys(cs, 0.0)
        for h in hs:
            x = self.d.get(h, {})
            for b in range(3):
                ym = cg.back(self.end, off + b)
                for c in cs:
                    out[c] += (x.get((ym, c)) or (0, 0, 0))[i] or 0
        return out

    def measure(self, hs, korean: bool = False) -> dict | None:
        """korean=True 면 금액·나라·추이를 모두 한국산 수입으로 잰다(비중만 전체 대비)."""
        ix = 2 if korean else 0
        if not self.end:
            return None
        for h in hs:                                             # 덜 받은 품목 — 빈 달을 0 으로 읽으면 가짜 급증이 된다
            if h not in BY_HS and not {(cg.back(self.end, o), c) for o in (0, 1, 2, 12, 13, 14) for c in self.cs} <= self.side.get(h, set()):
                return None
        now, py = self._sum(hs, self.cs, 0, ix), self._sum(hs, self.cs, 12, ix)
        a, b = sum(now.values()), sum(py.values())
        g = cg.pct(a, b)
        if g is None or b < 5e6:
            return None
        a3, b3 = sum(self._sum(hs, self.cs2, 3, ix).values()), sum(self._sum(hs, self.cs2, 15, ix).values())
        g2 = cg.pct(sum(now[c] for c in self.cs2), sum(py[c] for c in self.cs2))
        gp = cg.pct(a3, b3)
        big = [c for c in self.cs if py[c] >= max(3e5, b * .002)]
        # 물량 — 여섯 달 모두 무게를 적은 (품목, 나라)만. 절반을 못 덮으면 말하지 않는다
        k1 = k0 = cov = 0.0
        for h in hs:
            x = self.d.get(h, {})
            for c in self.cs:
                m = [x.get((cg.back(self.end, o), c)) for o in (0, 1, 2, 12, 13, 14)]
                if all(v and v[1] for v in m):
                    k1 += sum(v[1] for v in m[:3])
                    k0 += sum(v[1] for v in m[3:])
                    cov += sum(v[0] for v in m[:3])
        all1, all0 = (sum(self._sum(hs, self.cs, o).values()) for o in (0, 12))
        kr1, kr0 = sum(self._sum(hs, self.cs, 0, 2).values()), sum(self._sum(hs, self.cs, 12, 2).values())
        top = sorted(big, key=lambda c: now[c] - py[c], reverse=g >= 0)[:4]
        ser = []
        for ym in sorted(self.av):
            if ym <= self.end and self.cs <= self.av[ym]:
                ser.append([ym, round(sum((self.d.get(h, {}).get((ym, c)) or (0, 0, 0))[ix] or 0 for h in hs for c in self.cs) / 1e6, 1)])
        return {"v": a, "g": g, "turn": round(g2 - gp, 1) if None not in (g2, gp) else None, "up": sum(now[c] > py[c] for c in big), "of": len(big),
                "kg": cg.pct(k1, k0) if cov >= a * .5 and not korean else None, "own": korean, "kr": round(kr1 / all1 * 100, 1), "krp": round(kr0 / all0 * 100, 1), "krg": cg.pct(kr1, kr0) if kr0 >= 1e6 else None,
                "top": [[IMPORTERS[c], cg.pct(now[c], py[c])] for c in top if (now[c] > py[c]) == (g >= 0)], "ser": ser}


def verdict(m: dict | None, base: float | None) -> str:
    """hot 넓게 확산 · up 성장 · price 금액은 느는데 물량은 준다(값 위주) · flat 제자리 · down 줄어듦 · '' 통계 없음. 달러 가치와 물가가 모든 품목을 같이 밀어서 소비재 평균과 견준다."""
    if not m or base is None:
        return ""
    ex = m["g"] - base
    if m["g"] > 0 and ex >= 2 and (m.get("kg") or 0) <= -2:
        return "price"
    if m["g"] >= 10 and ex >= 8 and m["of"] and m["up"] / m["of"] >= .6:
        return "hot"
    if m["g"] > 0 and ex >= 2:
        return "up"
    return "down" if m["g"] <= -2 else "flat"


def companies(path: Path | None = None) -> dict[str, dict]:
    """티커 → 최근 분기 매출 성장과 가장 빠른 부문(`consumer_growth` 가 읽은 것)."""
    p = path or cg.db_path()
    if not p.exists():
        return {}
    con = cg.connect(p)
    try:
        out: dict[str, dict] = {}
        for r in cg.rows(con):
            x = out.setdefault(r["tk"], {})
            if r["axis"] == "all":
                x |= {"y": r["y"], "turn": r["turn"], "ym": r["ym"]} | ({"h": 1} if cg.back(r["ym"], 4) >= r["s"][:7] else {})
            elif r["rank"] and r["y"] is not None and r["y"] > (x.get("seg") or ["", -1e9])[1]:
                x["seg"] = [r["n"], r["y"]]
        return {k: v for k, v in out.items() if v}
    finally:
        con.close()


def korea(path: Path | None = None) -> list[tuple[str, tuple[str, ...], dict[str, int]]]:
    """관세청 한국 수출(`trade.export_flow` 가 받아 둔 것) — (품목 이름, HS 접두어, {달: 달러}). 없으면 빈 목록."""
    from trade import export_flow as ef
    p = path or ef.db_path()
    if not p.exists():
        return []
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        d: dict[str, dict[str, int]] = {}
        for h, ym, u in con.execute("SELECT hs, ym, usd FROM item WHERE ym>='2023-01'"):
            d.setdefault(h, {})[ym] = u
        return [(i.name, i.hs, {h: d[h] for h in i.hs if h in d}) for i in ef.ITEMS if any(h in d for h in i.hs)]
    finally:
        con.close()


def korea_of(ex: list, hs) -> dict | None:
    """트렌드 품목과 겹치는 한국 수출 — 최근 석 달 ÷ 1년 전 같은 석 달."""
    use, names = {}, []
    for name, _all, d in ex:
        got = {h: v for h, v in d.items() if len(h) >= 6 and h[:6] in hs}
        if got:
            use |= got
            names.append(name)
    end = min((max(v) for v in use.values() if v), default="")
    if not end:
        return None
    a, b = (sum(v.get(cg.back(end, o + i), 0) for v in use.values() for i in range(3)) for o in (0, 12))
    a3, b3 = (sum(v.get(cg.back(end, o + i), 0) for v in use.values() for i in range(3)) for o in (3, 15))
    g, gp = cg.pct(a, b), cg.pct(a3, b3)
    return {"end": end, "v": a, "g": g, "turn": round(g - gp, 1) if None not in (g, gp) else None, "n": names} if g is not None and b >= 1e6 else None


def market(tk: str) -> int:
    """화면 차례 — 한국 0 · 미국 1 · 유럽 · 일본 · 중국 · 홍콩 · 대만 · 그 밖."""
    return list(LANDS).index(land(tk))


def payload() -> dict:
    con = connect()
    try:
        b, co = Board(con), companies()
        try:
            ex = korea()
        except (sqlite3.Error, ImportError) as exc:              # 곁들이 — 트렌드 화면을 막지 않는다
            log.warning("consumer_trends: 한국 수출을 못 읽었습니다(%s)", exc)
            ex = []
        base = b.base["g"] if b.base else None
        wiki: dict[str, dict[str, int]] = {}
        for t, ym, v in con.execute("SELECT title, ym, v FROM wiki"):
            wiki.setdefault(t, {})[ym] = v

        def firm(c):
            return [c[0], c[1], c[2], co.get(c[1][:6] if c[1].endswith((".KS", ".KQ")) else c[1]) or None, land(c[1])]

        def row(key, group, name, fit, hs, cos, trait, risk, w="", **more):
            m = b.measure(hs, key in KOREAN) if hs else None
            q = wiki.get(w) or {}
            e = max(q, default="")
            iv = [sum(q.get(cg.back(e, o + i), 0) for i in range(3)) if all(cg.back(e, o + i) in q for i in range(3)) else None for o in (0, 12)] if e else [None, None]
            return {"k": key, "g": group, "n": name, "fit": fit, "hs": [[h, BY_HS[h].name if h in BY_HS else ""] for h in hs], "m": m, "s": verdict(m, base), "cos": [firm(c) for c in sorted(cos, key=lambda c: market(c[1]))], "kx": korea_of(ex, hs), "tr": trait, "rk": risk,
                    "w": cg.pct(*iv), "wym": e} | more
        ts = [row(t.key, t.group, t.name, t.fit, t.hs, t.cos, t.trait, t.risk, t.wiki) for t in TRENDS]
        from bot.ideas import decided
        no = decided("trend")                                    # 정식으로 넣었거나 필요 없다고 한 후보
        cs = [row("", "새 후보", x["name"], "~", x["hs"], x["cos"], x["trait"], x["risk"], url=x["url"], at=at) for js, at in con.execute("SELECT js, at FROM cand ORDER BY at DESC, name") for x in [json.loads(js)] if x["name"] not in no]
        of = {h: t.name for t in reversed(TRENDS) for h in t.hs}
        ps = [{"hs": p.hs, "n": p.name, "g": p.group, "t": of.get(p.hs, ""), "m": m, "s": verdict(m, base)} for p in PRODUCTS if (m := b.measure([p.hs]))]
        for p in ps:
            p["m"].pop("ser")
        return {"end": b.end, "base": base, "ccs": [IMPORTERS[c] for c in IMPORTERS if c in b.cs], "tr": ts, "cand": cs, "pr": ps, "why": {k: _meta(con, k) for k in ("trade", "wiki", "scan")}}
    finally:
        con.close()


# ── 새 후보 ──────────────────────────────────────────────────────────
SYSTEM = "당신은 소비재 산업 조사원입니다. 웹 검색으로 확인한 것만 적고, 확인하지 못한 회사·숫자·주소는 쓰지 않습니다. 요청한 JSON 만 출력합니다."


def scan_prompt(ps: list[dict], today: str) -> str:
    from bot.ideas import decided
    no = sorted(decided("trend") - {t.name for t in TRENDS})
    hot = ", ".join(f"{p['n']} {p['m']['g']:+.0f}%" for p in sorted(ps, key=lambda p: -p["m"]["g"])[:15])
    return (f"오늘은 {today} 입니다. 지금 여러 나라에서 새로 뜨는 소비재 유행을 웹에서 찾아 최대 6개만 고르십시오.\n"
            f"이미 다루는 것(제외): {', '.join((*(t.name for t in TRENDS), *(x for x in no if '/' not in x)))}\n참고 — 최근 수입이 빠르게 느는 품목: {hot or '없음'}\n"
            "조건: ① 최근 6개월 안의 신뢰할 만한 근거(회사 공시·통계 기관·주요 언론·시장조사 회사) 2곳 이상, 서로 다른 사이트 ② 관련 상장사 1곳 이상(한국·미국 상장사가 있으면 반드시 넣을 것) ③ 한 나라의 짧은 유행이 아니라 두 나라 이상. 조건에 맞는 것이 없으면 빈 배열.\n"
            '형식: [{"name":"한국어 이름(20자 이내)","trait":"특징 — 왜·누가 사나(2문장)","risk":"주의할 점(1문장)","hs":["가장 가까운 HS 2022 6자리 코드, 최대 2개, 모르면 빈 배열"],'
            '"cos":[["회사명","야후 티커(예: 7936.T, 278470.KS)","하는 일(15자)","영문 이름"]],"url":["https://근거","https://근거"]}]')


def parse_scan(text: str) -> list[dict]:
    """형식과 근거가 갖춰진 후보만. 하나라도 모자라면 그 후보를 버린다."""
    from urllib.parse import urlparse
    from bot.chain_map import rows_of
    if (xs := rows_of(text)) is None:
        raise ValueError("JSON 배열이 없습니다")
    out = []
    for x in xs:
        if not isinstance(x, dict):
            continue
        s = {k: str(x.get(k) or "").strip() for k in ("name", "trait", "risk")}
        url = [u for u in x.get("url") or [] if isinstance(u, str) and re.match(r"https://[\w.-]+/\S*$", u)]
        cos = [[str(v).strip()[:40] for v in c] for c in x.get("cos") or [] if isinstance(c, list) and len(c) in (3, 4) and re.fullmatch(r"[A-Z0-9&-]{1,10}(?:\.[A-Z]{1,3})?", str(c[1]).strip())]
        if not all(s.values()) or not cos or len({urlparse(u).hostname.removeprefix("www.") for u in url}) < 2 or any(s["name"] == t.name for t in TRENDS):
            continue
        out.append({"name": s["name"][:30], "trait": s["trait"][:300], "risk": s["risk"][:200], "hs": [h for h in x.get("hs") or [] if re.fullmatch(r"(?:0[1-9]|[1-9]\d)\d{4}", str(h))][:2], "cos": cos[:6], "url": url[:4]})
    return out[:6]


def scan(con: sqlite3.Connection, *, now: datetime, ask=None) -> str:
    """주 1회. 구독 한도로만 돈다 — 막히면 다음 실행이 다시 하고, 다른 유료 AI 로 넘어가지 않는다."""
    last = _meta(con, "scan_at")
    if last and now - datetime.fromisoformat(last) < timedelta(days=SCAN_DAYS):
        return ""
    if ask is None:
        from bot import claude_sub
        if not claude_sub.ready():
            return _meta(con, "scan", "Claude 구독 연결이 없어 새 후보를 찾지 않았습니다")
        from bot.brief_ai import ask_in_turn
        ask = ask_in_turn
    b = Board(con)
    ps = [{"n": p.name, "m": m} for p in PRODUCTS if (m := b.measure([p.hs]))]
    _meta(con, "scan_at", (now - timedelta(days=SCAN_DAYS) + RETRY).isoformat())           # 실패하면 네 시간 뒤부터 다시
    text, why, _model = ask(scan_prompt(ps, now.strftime("%Y-%m-%d")), system=SYSTEM, timeout=600, search=True, models=("sonnet",), label="trend_scan")
    if not text:
        return _meta(con, "scan", f"새 후보를 찾지 못했습니다({why[:80]})")
    try:
        got = parse_scan(text)
    except ValueError as exc:
        return _meta(con, "scan", f"새 후보 답을 읽지 못했습니다({str(exc)[:60]})")
    with con:
        con.execute("DELETE FROM cand WHERE at<?", ((now - timedelta(days=60)).strftime("%Y-%m-%d"),))
        for x in got:
            con.execute("INSERT OR REPLACE INTO cand VALUES(?,?,?)", (x["name"], json.dumps(x, ensure_ascii=False), now.strftime("%Y-%m-%d")))
    _meta(con, "scan_at", now.isoformat())
    return _meta(con, "scan", f"{now:%m-%d} 조사 · 후보 {len(got)}개")


def sync(*, out=print, src=None, now: datetime | None = None, budget_sec: float = BUDGET_SEC, ask=None, wiki_get=None, find: bool = True) -> None:
    now, t0, con = now or datetime.now(KST), time.time(), connect()
    try:
        why, n = "", 0
        try:
            n = pull(con, src or Comtrade(), now=now, until=t0 + budget_sec)
        except cg.Blocked as exc:
            why = str(exc)
        except Exception as exc:                                 # noqa: BLE001 — 교역이 막혀도 나머지는 한다
            log.warning("consumer_trends: 교역 수집 실패", exc_info=True)
            why = f"UN 무역통계를 읽다 멈췄습니다({type(exc).__name__})"
        _meta(con, "trade", why)
        w = _meta(con, "wiki", pull_wiki(con, now=now, get=wiki_get, sleep=(lambda _s: None) if wiki_get else time.sleep))
        s = scan(con, now=now, ask=ask) if find and con.execute("SELECT 1 FROM done LIMIT 1").fetchone() else ""
        _meta(con, "at", now.isoformat(timespec="minutes"))
        out(" · ".join(x for x in (f"교역 {n}묶음 받음", why, w, s, f"{time.time() - t0:.0f}초") if x))
    finally:
        con.close()


def discover(*, out=print, now: datetime | None = None, ask=None) -> None:
    """새 후보 찾기만(금요일 07:45). 자료 수집은 매일 08:30 실행이 하고, 거기서 후보 품목의 통계도 붙는다."""
    con = connect()
    try:
        out((scan(con, now=now or datetime.now(KST), ask=ask) or "이미 찾았습니다") if con.execute("SELECT 1 FROM done LIMIT 1").fetchone() else "교역 자료가 아직 없어 찾지 않았습니다")
    finally:
        con.close()


def check(out=print) -> int:
    if not db_path().exists():
        out("❓ 아직 한 번도 받지 않았습니다")
        return 2
    d = payload()
    con = connect()
    try:
        ms = con.execute("SELECT COUNT(DISTINCT ym), MIN(ym), MAX(ym) FROM done").fetchone()
        at = _meta(con, "at")
    finally:
        con.close()
    ok = bool(d["end"])
    out(f"마지막 확인 {at or '없음'} · 받은 달 {ms[0]}개({ms[1]}~{ms[2]})")
    out(f"{'✅' if ok else '❌'} 교역: 기준 {d['end'] or '아직 없음'} · {len(d['ccs'])}개국 · 소비재 평균 {d['base'] if d['base'] is not None else '—'}% · 품목 {len(d['pr'])}/{len(PRODUCTS)}개")
    for k, v in d["why"].items():
        if v:
            out(f"   {'ℹ️' if k == 'scan' else '⚠️'} {v}")
    none = [t["n"] for t in d["tr"] if t["hs"] and not t["m"]]
    if ok and none:
        out(f"   ⚠️ 품목은 있는데 숫자가 없는 트렌드: {', '.join(none)}")
    n = sum(1 for t in d["tr"] for c in t["cos"] if c[3])
    out(f"   ℹ️ 관심도 {sum(t['w'] is not None for t in d['tr'])}/{len(TRENDS)}개 · 회사 실적이 붙은 자리 {n}곳")
    for t in sorted((t for t in d["tr"] if t["m"]), key=lambda t: -t["m"]["g"])[:8]:
        out(f"   {t['n']} {t['m']['g']:+.1f}% · {t['m']['up']}/{t['m']['of']}개국 증가 · 한국산 {t['m']['kr']}%")
    return 0 if ok else 1


def tickers(out=print, px=None) -> int:
    """목록의 티커가 지금도 거래되는지 — 시세가 없는 것만 적는다(상장폐지·이름 바뀜)."""
    if px is None:
        import yfinance as yf

        def px(tk):
            return not yf.Ticker(tk).history(period="5d").empty
    seen, dead = set(), []
    for t in TRENDS:
        for n, tk, _d in t.cos:
            if tk not in seen:
                seen.add(tk)
                try:
                    good = px(tk)
                except Exception as exc:                         # noqa: BLE001
                    good, n = False, f"{n}({type(exc).__name__})"
                if not good:
                    dead.append(f"{n} {tk}")
    out(f"{'✅' if not dead else '⚠️'} 티커 {len(seen)}개 확인 · 시세 없음 {len(dead)}개{': ' + ', '.join(dead) if dead else ''}")
    return int(bool(dead))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="글로벌 소비 트렌드")
    for f in ("sync", "find", "check", "tickers"):
        ap.add_argument("--" + f, action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if a.tickers:
        return tickers()
    if a.sync or a.find:
        (sync if a.sync else discover)(out=lambda s: print(s, flush=True))
        from bot.consumer_growth_page import regenerate
        regenerate()
        return 0
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
