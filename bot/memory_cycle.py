"""🔁 메모리 사이클 한 장 — 한국 수출 · 대만 월매출 · 회사 분기 실적으로 메모리 경기가 어디쯤인지 본다. 비용 0(AI 없음).

이미 모으고 있는 자료를 읽기만 한다: 관세청 확정치·잠정치(`trade`), 대만 월매출(`bot.tw_revenue`), 빅테크 설비투자(`bot.ai_stack`).
새로 받는 것은 메모리 회사 여섯 곳의 분기 매출·영업이익·재고뿐이다(DART·SEC·대만 거래소 공시, 주 1회).

국면은 두 가지만 본다 — 전년비가 플러스인가(높이), 최근 석 달 전년비가 그 앞 석 달보다 빨라졌나(방향).
  확장 = 플러스이고 빨라지거나 유지 · 둔화 = 플러스인데 느려짐 · 위축 = 마이너스이고 나빠지거나 유지 · 회복 = 마이너스인데 나아짐
단가는 수출 금액 ÷ 무게라 계약 가격이 아니다. HBM 같은 비싼 제품 비중이 늘어도 오른다.

  cd ~/stock && .venv/bin/python -m bot.memory_cycle --check
"""
from __future__ import annotations

import argparse
import html
import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.memory_cycle")
KST = timezone(timedelta(hours=9))
FLAT = 3.0                                # 석 달 전년비가 이보다 덜 움직이면 '유지'(%p)
FIRM_FLAT = 1.0                           # 영업이익률은 이만큼(%p)
STALE = timedelta(days=6)                 # 회사 실적을 다시 묻는 간격
RETRY = timedelta(hours=5)               # 못 받은 회사는 다음 실행(6시간 간격)에 다시
PHASES = ("확장", "둔화", "위축", "회복")
EXPORTS = (("D램", "D램"), ("플래시메모리", "낸드"), ("메모리 복합칩(MCP)", "복합칩(MCP)"), ("D램 모듈", "D램 모듈"), ("SSD 등 보조기억장치", "SSD"))
_FIRMS = (("000660.KS", "SK하이닉스", ""), ("005930.KS", "삼성전자", "휴대폰·가전까지 합친 회사 전체 숫자"), ("MU", "마이크론", "8월 결산"), ("SNDK", "샌디스크", "낸드"),
         ("2408.TW", "난야테크", "범용 D램"), ("2344.TW", "윈본드", "특수 D램·노어"))
FIRMS: list[tuple[str, str, str]] = []


def refresh() -> None:
    """화면에서 넣고 뺀 회사를 이 프로세스의 목록에 맞춘다."""
    from bot.ideas import more
    adds, no = more("memory")
    FIRMS[:] = [f for f in (*_FIRMS, *((d["t"], d["n"], d["w"]) for d in adds)) if f[0] not in no]


refresh()
VOTES = 8                                 # 판정에 쓰는 신호 — D램·낸드 단가, D램·낸드·SSD 수출액, 대만 메모리, SK하이닉스·마이크론
TW_FIRMS = ("2408", "2344", "2337", "8299", "3260")
TSMC = "TSMC 월매출"                       # 비메모리(파운드리) — 판정에는 넣지 않고 메모리와 견주는 데만 쓴다


def db_path() -> Path:
    return Path.home() / ".tradingagents" / "memory_cycle.db"


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.executescript("CREATE TABLE IF NOT EXISTS q(tk TEXT, e TEXT, label TEXT, rev REAL, op REAL, inv REAL, PRIMARY KEY(tk, e)) WITHOUT ROWID;"
                      "CREATE TABLE IF NOT EXISTS firm(tk TEXT PRIMARY KEY, at TEXT, why TEXT);"
                      "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);")
    return con


def back(ym: str, n: int) -> str:
    y, m = divmod(int(ym[:4]) * 12 + int(ym[5:7]) - 1 - n, 12)
    return f"{y}-{m + 1:02d}"


def pct(a, b) -> float | None:
    return round((a / b - 1) * 100, 1) if a is not None and b and b > 0 else None


# ── 국면 ─────────────────────────────────────────────────────────────
def y3(s: dict[str, float], ym: str) -> float | None:
    """그 달까지 석 달 합의 전년비 — 한 달이라도 비면 None."""
    a = [s.get(back(ym, i)) for i in range(3)]
    b = [s.get(back(ym, 12 + i)) for i in range(3)]
    return pct(sum(a), sum(b)) if None not in a and None not in b else None


def phase(now: float | None, before: float | None, flat: float = FLAT) -> str:
    if now is None or before is None:
        return ""
    d = now - before
    return ("둔화" if d < -flat else "확장") if now > 0 else ("회복" if d > flat else "위축")


def signal(s: dict[str, float]) -> dict | None:
    """월별 계열 하나 → 최신 달의 전년비·석 달 전년비·국면."""
    if not s:
        return None
    ym = max(s)
    a, b = y3(s, ym), y3(s, back(ym, 3))
    return {"ym": ym, "v": s[ym], "yoy": pct(s[ym], s.get(back(ym, 12))), "y3": a, "was": b, "p": phase(a, b)}


def history(s: dict[str, float]) -> list[list]:
    """[달, 석 달 전년비, 국면]."""
    out = []
    for ym in sorted(s):
        a = y3(s, ym)
        if a is not None:
            out.append([ym, a, phase(a, y3(s, back(ym, 3)))])
    return out


def cycles(h: list[list], least: int = 6, gap: int = 2) -> list[dict]:
    """전년비가 플러스였던 구간들 — 두 달 이하의 끊김은 잇고, 여섯 달이 안 되는 구간은 뺀다. 아직 안 끝난 구간은 end 가 비어 있다."""
    runs, cur, miss = [], [], 0
    for ym, v, _p in h:
        if v > 0:
            cur.append((ym, v))
            miss = 0
        elif cur:
            miss += 1
            if miss > gap:
                runs.append((cur, False))
                cur, miss = [], 0
    if cur:
        runs.append((cur, True))
    out = []
    for i, (r, live) in enumerate(runs):
        if len(r) < least and not live:
            continue
        top = max(r, key=lambda x: x[1])
        out.append({"start": r[0][0], "peak": top[0], "top": top[1], "end": "" if live else r[-1][0], "cut": i == 0 and r[0][0] == h[0][0],
                    "to_peak": _gap(r[0][0], top[0]), "after": _gap(top[0], r[-1][0])})
    return out


def _gap(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


# ── 자료 읽기 ─────────────────────────────────────────────────────────
def _ro(p: Path) -> sqlite3.Connection:
    if not p.exists():
        raise FileNotFoundError(p.name)
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)


def item(name: str):
    from trade.export_catalog import BY_NAME
    return BY_NAME[name]


def exports() -> dict[str, dict]:
    """{이름: {usd: {달: 달러}, price: {달: 달러/kg}}} — 관세청 확정치."""
    from trade import export_flow as ef
    con = _ro(ef.db_path())
    try:
        end = ef.latest(con)
        out = {}
        for key, name in EXPORTS:
            s = {m: v for m, v in ef.series(con, item(key)).items() if m <= end}
            out[name] = {"usd": {m: u for m, (u, _k) in s.items()}, "price": {m: u / k for m, (u, k) in s.items() if k}}
        return out
    finally:
        con.close()


def places(n: int = 6) -> list[dict]:
    """D램이 어디로 가나 — 최근 석 달과 1년 전 같은 석 달."""
    from trade import export_flow as ef
    con = _ro(ef.db_path())
    try:
        ym = ef.latest(con)
        rows = ef.detail(con, item("D램"), ym)["countries"]
        it, q = item("D램"), {}
        for m, cc, u in con.execute(f"SELECT ym, cc, SUM(usd) FROM country WHERE hs IN ({','.join('?' * len(it.hs))}) GROUP BY ym, cc", it.hs):
            q.setdefault(cc, {})[m] = u
    finally:
        con.close()
    names, out = {r["cc"]: r["name"] for r in rows}, []
    tot = [sum(v.get(back(ym, o + i), 0) for v in q.values() for i in range(3)) for o in (0, 12)]
    for cc, v in q.items():
        a, b = (sum(v.get(back(ym, o + i), 0) for i in range(3)) for o in (0, 12))
        if a:
            out.append({"n": names.get(cc, cc), "ym": ym, "v": a, "y": pct(a, b), "sh": round(a / tot[0] * 100, 1), "was": round(b / tot[1] * 100, 1) if tot[1] else None})
    return sorted(out, key=lambda r: -r["v"])[:n]


def early() -> dict | None:
    """관세청 10일 단위 잠정치의 반도체 — 가장 빠른 숫자. 작년 같은 날까지와 견준다."""
    from trade import customs_provisional as cp
    from trade import customs
    if not Path(customs.DEFAULT_DB).exists():
        raise FileNotFoundError("customs.db")
    with customs.session(customs.DEFAULT_DB) as con:
        rows = cp.load_rows(con).get("exp_item") or []
    by = {(r["ym"], r["decile"]): r["amt"][1] for r in rows if len(r.get("amt") or []) > 1}
    order = {"D1": 0, "D2": 1, "FULL": 2}
    for ym, dc in sorted(by, key=lambda k: (k[0], order.get(k[1], -1)), reverse=True):
        old = by.get((back(ym, 12), dc))
        if dc in order and old and by[ym, dc]:
            return {"ym": ym, "d": {"D1": "1~10일", "D2": "1~20일", "FULL": "한 달"}[dc], "v": by[ym, dc], "y": pct(by[ym, dc], old)}
    return None


def taiwan() -> dict[str, dict]:
    """{이름: {달: 천 대만달러}} — 단계 합계는 발표가 90% 넘게 찬 달만."""
    from bot import tw_revenue as tr
    from bot.tw_supply import KO, STAGES
    con = _ro(tr.db_path())
    try:
        new = tr.newest(con)
        _cos, rev = tr.load(con)
    finally:
        con.close()
    if not new:
        return {}
    out = {}
    for k, name in (("mem", "대만 메모리"), ("osat", "대만 후공정·테스트"), ("server", "대만 AI 서버 조립")):
        ser = tr.series(next(s.codes for s in STAGES if s.key == k), rev, new, need=.9)
        out[name] = {m: v for m, v, _y in ser}
    for c in TW_FIRMS:
        out[KO.get(c, c)] = dict(rev.get(c) or {})
    out[TSMC] = dict(rev.get("2330") or {})
    return out


# ── 회사 분기 실적 ────────────────────────────────────────────────────
def quarters(tk: str) -> list[tuple]:
    """[(분기 끝 달, 이름표, 매출, 영업이익, 재고)] — 그 나라 돈. 못 받으면 예외."""
    if tk.endswith((".KS", ".KQ")):
        from bot.dart_client import dart_ready, get_dart
        from bot.dart_quarterly import get_quarterly_series
        dart = get_dart()
        if not dart_ready(dart):
            raise LookupError("DART 인증키 없음")
        out = []
        for q in get_quarterly_series(dart, tk, n=9) or []:
            f = q.get("financials") or {}
            if f.get("매출") and f.get("영업이익") is not None:
                out.append((f"{q['year']}-{q['quarter'] * 3:02d}", q["label"], f["매출"], f["영업이익"], f.get("재고자산")))
    else:
        from bot.longfin import recent                            # 미국은 SEC, 대만은 거래소 공시(야후는 분기 손익을 빈칸으로 주는 날이 잦다)
        out = [(d[:7], f"{d[2:4]}년 {int(d[5:7])}월", rev, op, inv) for d, _p, rev, op, inv, _c, _s in recent(tk)[-9:] if op is not None]
    if not out:
        raise LookupError("분기 실적 없음")
    return out


def pull(con: sqlite3.Connection, *, now: datetime, get=quarters) -> int:
    n = 0
    for tk, _name, _note in FIRMS:
        r = con.execute("SELECT at, why FROM firm WHERE tk=?", (tk,)).fetchone()
        if r and now - datetime.fromisoformat(r[0]) < (RETRY if r[1] else STALE):
            continue
        why = ""
        try:
            rows = get(tk)
            with con:
                con.executemany("INSERT OR REPLACE INTO q VALUES(?,?,?,?,?,?)", [(tk, *x) for x in rows])
            n += 1
        except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않게
            why = f"{type(exc).__name__}: {str(exc)[:80]}"
            log.info("memory_cycle: %s 못 받음 — %s", tk, why)
        with con:
            con.execute("INSERT OR REPLACE INTO firm VALUES(?,?,?)", (tk, now.isoformat(timespec="minutes"), why))
    return n


def firms(con: sqlite3.Connection) -> list[dict]:
    """회사마다 최근 분기의 매출 전년비·영업이익률·재고 부담(재고 ÷ 분기 매출)과 국면."""
    out = []
    whys = dict(con.execute("SELECT tk, why FROM firm"))
    for tk, name, note in FIRMS:
        s = {e: (lb, rev, op, inv) for e, lb, rev, op, inv in con.execute("SELECT e, label, rev, op, inv FROM q WHERE tk=? ORDER BY e", (tk,))}
        r = {"t": tk, "n": name, "note": note, "why": whys.get(tk, "아직 받지 않았습니다"), "q": []}
        for e, (lb, rev, op, inv) in s.items():
            r["q"].append([e, lb, round(op / rev * 100, 1) if rev else None, round(inv / rev, 2) if inv and rev else None])
        if s:
            e = max(s)
            lb, rev, op, inv = s[e]
            near = lambda n: next((s[k] for k in sorted(s, reverse=True) if abs(_gap(k, e) - n) <= 1), None)     # noqa: E731 — 결산월이 한 달 밀리는 회사
            y, p = near(12), near(3)
            m = op / rev * 100
            pm = p[2] / p[1] * 100 if p and p[1] else None
            r |= {"e": lb, "end": e, "y": pct(rev, y[1]) if y else None, "m": round(m, 1), "pm": round(pm, 1) if pm is not None else None,
                  "ym": round(y[2] / y[1] * 100, 1) if y and y[1] else None, "inv": r["q"][-1][3], "pinv": round(p[3] / p[1], 2) if p and p[3] and p[1] else None,
                  "yinv": round(y[3] / y[1], 2) if y and y[3] and y[1] else None}
            # 회사의 국면은 매출 전년비의 부호와 영업이익률의 방향
            r["p"] = ("" if r["y"] is None or pm is None else ("둔화" if m - pm < -FIRM_FLAT else "확장") if r["y"] > 0 else ("회복" if m - pm > FIRM_FLAT else "위축"))
        out.append(r)
    return out


# ── 한 장 ─────────────────────────────────────────────────────────────
def read(name: str, f, empty):
    """원천 하나가 막혀도 나머지는 나온다. (값, 사유)."""
    try:
        return f(), ""
    except FileNotFoundError:
        return empty, f"{name}: 아직 받아 둔 자료가 없습니다"
    except Exception as exc:                                     # noqa: BLE001
        log.warning("memory_cycle: %s 읽기 실패", name, exc_info=True)
        return empty, f"{name}: 읽지 못했습니다({type(exc).__name__})"


def payload(now: datetime | None = None) -> dict:
    refresh()
    now = now or datetime.now(KST)
    ex, w1 = read("한국 수출", exports, {})
    pl, w2 = read("D램 수출 나라", places, [])
    ea, w3 = read("관세청 잠정치", early, None)
    tw, w4 = read("대만 월매출", taiwan, {})
    con = connect()
    try:
        fs = firms(con)
    finally:
        con.close()
    sig = []

    def add(group: str, name: str, s: dict, unit: str, vote: bool) -> None:
        r = signal(s)
        if r:
            sig.append({"g": group, "n": name, "u": unit, "vote": vote, "h": history(s), **r})
    for name in ("D램", "낸드", "복합칩(MCP)", "D램 모듈", "SSD"):
        d = ex.get(name) or {"usd": {}, "price": {}}
        add("가격", f"{name} 수출 단가", d["price"], "달러/kg", name in ("D램", "낸드"))
        add("수출", f"{name} 수출액", d["usd"], "달러", name in ("D램", "낸드", "SSD"))
    for name, s in tw.items():
        add("대만", name, s, "천 대만달러", name == "대만 메모리")
    for f in fs:
        if f.get("p") and f["t"] in ("000660.KS", "MU"):          # 나머지 회사는 아래 회사 표에만 둔다(삼성전자는 메모리만의 숫자가 아니다)
            sig.append({"g": "회사", "n": f["n"], "u": "", "vote": True, "h": [], "ym": f["end"], "v": None, "yoy": f["y"], "y3": f["m"], "was": f["pm"], "p": f["p"]})
    votes = [s for s in sig if s["vote"] and s["p"]]
    cnt = {p: sum(s["p"] == p for s in votes) for p in PHASES}
    main = next((s for s in sig if s["n"] == "D램 수출 단가"), None)
    amt = next((s for s in sig if s["n"] == "D램 수출액"), None)
    return {"at": now.isoformat(timespec="minutes"), "sig": sig, "cnt": cnt, "n": len(votes), "of": VOTES, "verdict": verdict(cnt, len(votes)), "places": pl, "early": ea, "firms": fs,
            "cyc": {"단가": cycles(main["h"]) if main else [], "수출액": cycles(amt["h"]) if amt else []}, "why": [w for w in (w1, w2, w3, w4) if w]}


def verdict(cnt: dict[str, int], n: int) -> str:
    """신호의 3분의 2가 같은 국면이면 그 이름, 아니면 갈렸다고 말한다. 신호가 넷이 안 되면 판정하지 않는다."""
    if n < 4:
        return ""
    top = max(PHASES, key=lambda p: cnt[p])
    return top if cnt[top] * 3 >= n * 2 else "엇갈림"


MEAN = {"확장": "값과 금액이 작년보다 많고, 늘어나는 속도도 줄지 않았습니다.", "둔화": "아직 늘고 있지만 속도가 줄고 있습니다. 금액의 꼭대기는 증가율이 꺾인 뒤에 오므로 가장 조심해서 볼 구간입니다.",
        "위축": "작년보다 줄고 있고 나아지지도 않았습니다.", "회복": "아직 작년보다 적지만 줄어드는 속도가 느려지고 있습니다.",
        "엇갈림": "신호가 한쪽으로 모이지 않았습니다. 국면이 바뀌는 때에 자주 나타납니다.", "": "판정에 쓸 자료가 아직 모자랍니다."}


# ── 알림·실행 ─────────────────────────────────────────────────────────
def digest(d: dict, done: str) -> tuple[str, str]:
    """판정이나 신호의 국면이 바뀌었을 때만. (글, 지금 상태)."""
    cur = {"v": d["verdict"], **{s["n"]: s["p"] for s in d["sig"] if s["vote"] and s["p"]}}
    try:
        old = json.loads(done) if done else {}
    except ValueError:
        old = {}
    keep = json.dumps({**old, **cur}, ensure_ascii=False)         # 이번에 못 읽은 신호는 앞 값을 남긴다 — 돌아왔을 때 바뀐 것으로 읽지 않게
    if not old:
        return "", keep
    ch = [(k, old[k], v) for k, v in cur.items() if k != "v" and old.get(k) and old[k] != v]
    if not ch and old.get("v") == cur["v"]:
        return "", keep
    e = html.escape
    head = f"🔁 <b>메모리 사이클 — {e(cur['v'] or '판정 보류')}</b>" + (f" (전에는 {e(old['v'])})" if old.get("v") and old["v"] != cur["v"] else "")
    return head + f"\n{MEAN[cur['v']]}" + ("\n" + "\n".join(f"• {e(k)}: {e(a)} → <b>{e(b)}</b>" for k, a, b in ch) if ch else ""), keep


def check(out=print) -> int:
    d = payload()
    out(f"판정 {d['verdict'] or '보류'} — 신호 {d['n']}/{d['of']}개 · " + " · ".join(f"{k} {v}" for k, v in d["cnt"].items()))
    for w in d["why"]:
        out(f"❌ {w}")
    for s in d["sig"]:
        out(f"{'✅' if s['p'] else '❓'} {s['g']} · {s['n']} {s['ym']} 전년비 {s['yoy']}% · {'이익률' if s['g'] == '회사' else '석 달'} {s['y3']}%(앞 {s['was']}%) → {s['p'] or '판정 불가'}{'' if s['vote'] else ' (참고)'}")
    for f in d["firms"]:
        if f["why"]:
            out(f"⚠️ {f['n']} — {f['why']}")
    out(f"{'✅' if d['early'] else '⚠️'} 잠정치 {d['early'] or '없음'}")
    return 1 if d["why"] or d["n"] < 4 else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="메모리 사이클")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return check()
    from bot.env_keys import env_key
    from bot.memory_cycle_page import regenerate
    env_key("DART_API_KEY")
    now, con = datetime.now(KST), connect()
    try:
        n = pull(con, now=now)
    finally:
        con.close()
    d = payload(now)
    try:
        from bot.data_digest import deliver
        deliver("mc", lambda done: digest(d, done))
    except Exception:                                            # noqa: BLE001 — 알림이 막혀도 화면은 그린다
        log.exception("memory_cycle: 알림 실패")
    print(f"회사 {n}곳 갱신 · 판정 {d['verdict'] or '보류'} · 화면", "다시 그렸습니다" if regenerate(d) else "그대로", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
