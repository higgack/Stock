"""⚖️ 종목 비교 — 회사 한 곳의 비교용 숫자(TenQ 방식 개편 5단계, 사용자 2026-12-26 "비교 화면 시작해줘"). 화면은 `bot.compare_page`.

새 원천은 없다. 현재가·시가총액 = 종목 화면의 실시간 값(`dashboard.build_live_quote`) · 재무 = 10년 재무(`longfin`) · 발표 = `earn_results` · 목표가 = `targets`.

셈법 — 비교표는 옆으로 읽으므로 모든 회사를 같은 식으로 만든다(원천이 주는 배수를 섞지 않는다)
  · PER = 시가총액 ÷ 최근 네 분기 순이익. PSR·PBR·FCF 수익률도 같은 방식. 분기 넷이 이어져 있지 않으면 최근 회계연도로 만들고 그렇게 적는다.
  · 시가총액과 재무의 통화가 다르면(예: TSMC 의 미국 주식) 원화로 바꾼 뒤 나눈다. 환율을 못 받으면 비운다.
  · 적자라 뜻이 없는 배수는 비우고 '적자'라고 적는다.

  cd ~/stock && .venv/bin/python -m bot.compare NVDA 000660.KS TSM
"""
from __future__ import annotations

import logging
import sys
import time
from datetime import date

log = logging.getLogger("bot.compare")
MAX = 5
KEYS = ("rev", "gp", "op", "ni", "ocf", "capex", "fcf", "rd", "inv", "eq", "assets", "liab")       # 화면이 그리는 줄
FLOWS = ("rev", "gp", "op", "ni", "fcf", "rd", "ocf", "ebitda")
QUOTE_TTL = 300
_QUOTES: dict[str, tuple[float, dict]] = {}


def days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def krw_per(cur: str, *, kr=None, world=None) -> float | None:
    """그 통화 1단위가 몇 원인지. 엔처럼 원천이 100단위로 주는 통화가 있어 원/달러와 달러당 값으로 만든다."""
    from bot.live_pct import fx_level_map
    from bot.market_overview import fx_per_dollar
    if cur == "KRW":
        return 1.0
    if kr is None:
        from bot.naver_marketindex import fetch_kr_fx as kr
    usd = fx_level_map(kr()).get("USD")
    if not usd or cur == "USD":
        return usd
    if world is None:
        from bot.naver_marketindex import fetch_world_fx as world
    r = fx_per_dollar(world(), cur)
    return usd / r["close"] if r else None


def back(xs: list[dict], i: int, years: int = 1) -> dict | None:
    """i 번째 칸의 `years` 년 전 칸(날짜로 찾는다)."""
    return next((x for x in xs[:i] if abs(days(x["end"], xs[i]["end"]) - 365.25 * years) <= 16), None)


def grow(a, b) -> float | None:
    return (a / b - 1) * 100 if a is not None and b is not None and b > 0 else None


def base(t: dict) -> tuple[dict, dict, dict, str]:
    """(최근 한 해 흐름, 그 앞 한 해 흐름, 마지막 재무상태 칸, 기준 이름). 분기 넷이 이어지지 않으면 회계연도."""
    q, a = t["q"], t["a"]

    def four(xs):
        return {k: sum(x["v"][k] for x in xs) for k in FLOWS if all(k in x["v"] for x in xs)} if len(xs) == 4 and 255 <= days(xs[0]["end"], xs[-1]["end"]) <= 290 else {}
    if q and "rev" in (now := four(q[-4:])) and (not a or days(a[-1]["end"], q[-1]["end"]) > -20):
        return now, four(q[-8:-4]), q[-1], f"{q[-1]['p']}까지 네 분기"
    if a:
        p = back(a, len(a) - 1)
        return {k: a[-1]["v"][k] for k in FLOWS if k in a[-1]["v"]}, {k: p["v"][k] for k in FLOWS if p and k in p["v"]}, a[-1], a[-1]["p"]
    return {}, {}, q[-1] if q else {"v": {}, "p": "", "end": ""}, ""


def ratios(t: dict, cap: float | None) -> tuple[dict, dict, str]:
    """({항목: 값}, {항목: 값이 없는 사유}, 기준). `cap` = 재무 통화로 바꾼 시가총액."""
    now, old, bs, name = base(t)
    m, why, b = {}, {}, bs["v"]

    def put(k, v):
        if v is not None:
            m[k] = v

    def times(k, d):
        if d is not None and d <= 0:
            why[k] = "적자" if k == "per" else "마이너스"
        elif cap and d:
            m[k] = cap / d
    times("per", now.get("ni"))
    times("psr", now.get("rev"))
    times("pbr", b.get("eq"))
    if cap and "fcf" in now:
        m["fcfy"] = now["fcf"] / cap * 100
    r = now.get("rev")
    for k, n in (("gm", "gp"), ("om", "op"), ("nm", "ni"), ("fm", "fcf"), ("rdm", "rd")):
        if r and r > 0 and n in now:
            m[k] = now[n] / r * 100
    put("g_rev", grow(r, old.get("rev")))
    put("g_op", grow(now.get("op"), old.get("op")))
    if (old.get("op") or 0) <= 0 and old.get("op") is not None and now.get("op") is not None:
        why["g_op"] = "흑자전환" if now["op"] > 0 else "적자"
    q, a = t["q"], t["a"]
    if q and (p := back(q, len(q) - 1)):
        put("q_rev", grow(q[-1]["v"].get("rev"), p["v"].get("rev")))
    for k, y in (("c3", 3), ("c5", 5)):
        if a and (p := back(a, len(a) - 1, y)) and (g := grow(a[-1]["v"].get("rev"), p["v"].get("rev"))) is not None and g > -100:
            m[k] = ((1 + g / 100) ** (1 / y) - 1) * 100
    xs = q if q and bs is q[-1] else a
    p = back(xs, len(xs) - 1) if xs else None
    e0, e1 = b.get("eq"), p["v"].get("eq") if p else None
    if "ni" in now and e0 and e1 and e0 > 0 and e1 > 0:
        m["roe"] = now["ni"] / ((e0 + e1) / 2) * 100
    if (e0 or 0) > 0 and "liab" in b:
        m["debt"] = b["liab"] / e0 * 100
    if b.get("cl") and "ca" in b:
        m["cur"] = b["ca"] / b["cl"] * 100
    return m, why, name


def quote(tk: str, *, live=None, now: float | None = None) -> dict:
    """종목 화면과 같은 현재가·시가총액·선행 PER·배당. 5분 기억."""
    now = now or time.time()
    if (h := _QUOTES.get(tk)) and now - h[0] < QUOTE_TTL:
        return h[1]
    if live is None:
        from bot.dashboard import build_live_quote as live
    r = (live(tk) or {}).get("raw") or {}
    if r.get("price"):
        _QUOTES[tk] = (now, r)
        for k in [k for k, v in _QUOTES.items() if now - v[0] > QUOTE_TTL]:
            _QUOTES.pop(k, None)
    return r


def name_of(tk: str, r: dict) -> str:
    from bot.market_favorites import get_favorites
    for f in get_favorites():
        if str(f.get("ticker") or "").upper() == tk and f.get("name_kr"):
            return str(f["name_kr"])
    if tk.endswith((".KS", ".KQ")):
        from bot.dart_client import get_dart
        if n := get_dart().stock_code_to_name(tk[:6]):
            return n
    return str(r.get("name") or tk)


def one(tk: str, *, live=None, fin=None, fx=krw_per) -> dict:
    """회사 한 곳. 한 부분을 못 받아도 나머지는 준다 — 못 받은 것은 `note` 가 말한다."""
    from bot.stock_snapshot import norm_cur
    note: list[str] = []

    def part(label, f, empty):
        try:
            return f()
        except LookupError as exc:
            note.append(f"{label}: {str(exc).strip(chr(39))}")
        except Exception as exc:                                 # noqa: BLE001
            log.warning("compare: %s %s 실패", tk, label, exc_info=True)
            note.append(f"{label}: 받지 못했습니다({type(exc).__name__})")
        return empty
    if fin is None:
        from bot.longfin import get as fin
    r = part("현재가", lambda: quote(tk, live=live), {})
    if not r.get("price") and not note:
        note.append("현재가: 원천이 답하지 않습니다")
    t = part("재무", lambda: fin(tk), None) or {"a": [], "q": [], "cur": "", "src": "", "note": []}
    qc, fc = norm_cur(r.get("currency")), norm_cur(t["cur"])
    k_q = part("환율", lambda: fx(qc), None) if qc else None
    k_f = k_q if fc == qc else part("환율", lambda: fx(fc), None) if fc else None
    cap = r.get("mcap")
    in_f = cap if qc == fc else cap * k_q / k_f if cap and k_q and k_f else None
    if cap and fc and in_f is None:
        note.append(f"환율({qc}→{fc})을 못 받아 시가총액을 쓰는 배수를 비웠습니다")
    m, why, basis = ratios(t, in_f)
    for a, b in (("fper", "forwardPE"), ("dy", "dy")):
        if r.get(b) is not None:
            m[a] = r[b]
    if r.get("price") and (r.get("w52h") or 0) > (r.get("w52l") or 0) > 0:
        m["w52"] = (r["price"] - r["w52l"]) / (r["w52h"] - r["w52l"]) * 100

    def goal():
        from bot import targets as tg
        s = tg.card(tk)["s"]
        if s.get("avg"):
            return {"avg": s["avg"], "n": s["n"], "up": s["up"] or 0, "dn": s["dn"] or 0, "u": tg.upside(s["avg"], r.get("price")), "x30": s["x30"]}
        return {"avg": r["target"], "n": 0, "u": tg.upside(r["target"], r.get("price"))} if r.get("target") else {}

    def last():
        from bot import earn_results as er

        def no(_t):
            raise LookupError
        h = er.card(tk, fin=no)["r"]
        return {"d": h["d"], "v": h["v"], "g": h["g"], "x": h["x"]} if h else {}
    return {"ok": bool(r.get("price") or t["a"] or t["q"]), "t": tk, "name": part("이름", lambda: name_of(tk, r), tk), "cur": qc, "price": r.get("price"), "unit": r.get("currency") or qc,
            "cap": cap * k_q if cap and k_q else None, "at": r.get("ts") or "", "m": m, "why": why, "basis": basis, "fcur": fc, "krw": k_f, "src": t["src"], "stale": t.get("stale") or "",
            "a": [{"p": x["p"], "end": x["end"], "v": {k: x["v"][k] for k in KEYS if k in x["v"]}} for x in t["a"][-11:]],
            "q": [{"p": x["p"], "end": x["end"], "v": {k: x["v"][k] for k in KEYS if k in x["v"]}} for x in t["q"][-16:]],
            "goal": part("목표가", goal, {}), "er": part("발표", last, {}), "note": note}


def main(argv: list[str] | None = None) -> int:
    bad = 0
    for tk in (argv if argv is not None else sys.argv[1:]):
        d = one(tk.upper())
        bad += not d["ok"]
        f = lambda k, u="": "—" if d["m"].get(k) is None else f"{d['m'][k]:,.1f}{u}"             # noqa: E731
        print(f"{'✅' if d['ok'] else '❌'} {d['name']}({d['t']}) · 현재가 {d['price'] or 0:,.2f} {d['unit']} · 시가총액 {(d['cap'] or 0) / 1e12:,.1f}조원 · {d['basis'] or '재무 없음'}({d['src']})")
        print(f"   PER {f('per', '배')} · 선행 {f('fper', '배')} · PBR {f('pbr', '배')} · PSR {f('psr', '배')} · 영업이익률 {f('om', '%')} · ROE {f('roe', '%')} · 매출 증가 {f('g_rev', '%')}")
        for n in d["note"]:
            print("   ⚠️ " + n)
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
