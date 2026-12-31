"""산업마다 주가가 어떻게 움직였고 실적과 어긋나 있나 — 산업분석 카드의 한 문단과 '직전 분기 대비' 숫자(사용자 2027-01-01).

새로 받는 것은 없다. 분기실적분석이 밤마다 구워 두는 나라별 파일(`quarter_report_KR.json` …)에서 이 산업 회사들만 골라 가운데값을 낸다.
주가는 대개 실적보다 먼저 움직인다 → 등락을 실적과 나란히 놓기만 하면 '늦게 따라간다'로 잘못 읽힌다. 그래서 지난 분기들에서 이 산업의 주가가
**분기가 끝나기 전**과 **끝난 뒤** 가운데 언제 이익의 방향과 맞았는지를 같이 재고, 어긋난 까닭은 그 버릇에 맞춰서만 말한다."""
from __future__ import annotations

import json
import logging
import statistics
from datetime import datetime

from bot import quarter_report as qr

log = logging.getLogger("bot.industry_price")
MIN_N = 5                        # 가운데값을 내는 최소 회사 수
SURE = 40                        # 버릇을 말하는 데 필요한 분기 수의 합
_SEEN: dict[str, tuple[float, dict, list]] = {}


def _land(mk: str) -> tuple[float, dict, list]:
    """(파일 시각, {종목: 줄}, 나라 가운데 회사의 [1년, 6개월, 3개월, 1개월] 등락) — 파일이 바뀔 때만 다시 읽는다."""
    f = qr.out_path(mk)
    try:
        at = f.stat().st_mtime
        if _SEEN.get(mk, (0,))[0] != at:
            d = json.loads(f.read_text(encoding="utf-8"))
            xs = [dict(zip(d["k"], r, strict=True)) for r in d["r"]]
            mid = [statistics.median(v) if len(v := [x["p"][i] for x in xs if x.get("p") and x["p"][i] is not None]) >= 20 else None for i in range(4)]
            _SEEN[mk] = (at, {x["tk"]: x for x in xs}, mid)
    except (OSError, ValueError, KeyError) as exc:
        if not isinstance(exc, FileNotFoundError):
            log.warning("industry_price: %s 를 못 읽었습니다(%s: %s)", f.name, type(exc).__name__, exc)
        return 0.0, {}, [None] * 4
    return _SEEN[mk]


def find(tk: str) -> tuple[dict, list, float] | None:
    """산업 화면의 종목 표기(005930.KS) → 분기실적분석의 줄."""
    code = tk[:-3] if tk.endswith((".KS", ".KQ")) else tk
    lands = ("KR",) if code != tk else {"T": ("JP",), "TW": ("TW",), "TWO": ("TW",), "SS": ("CN",), "SZ": ("CN",), "HK": ("HK",)}.get(tk.rpartition(".")[2], ("EU", "US") if "." in tk else ("US",))
    for mk in lands:
        at, xs, mid = _land(mk)
        if code in xs:
            return xs[code], mid, at
    return None


def _med(v: list, d: int = 1) -> float | None:
    return round(statistics.median(v), d) if len(v) >= MIN_N else None


def _josa(v: float) -> str:
    return f"{abs(v):.0f}%p"


def habit(rows: list[dict]) -> tuple[str, float, float] | None:
    """(lead 먼저 | lag 뒤에 | both 앞뒤로 | none 반반, 앞에서 맞은 비율, 뒤에서 맞은 비율)"""
    ms = [x["mat"] for x in rows if x.get("mat")]
    a, n, b, m = (sum(x[i] for x in ms) for i in range(4)) if ms else (0, 0, 0, 0)
    if len(ms) < MIN_N or n < SURE or m < SURE:
        return None
    p, q = a / n * 100, b / m * 100
    k = "lead" if p >= 55 and p - q >= 3 else "lag" if q >= 55 and q - p >= 3 else "both" if min(p, q) >= 55 else "none"
    return k, p, q


GAP = {("up", "lead"): "이 산업 주가는 실적보다 먼저 움직이는 편이라, 덜 오른 것이라기보다 다음 분기들이 꺾일 것을 미리 본 것일 수 있습니다",
       ("up", "lag"): "이 산업 주가는 실적이 나온 뒤에 움직이는 편이라, 좋아진 실적이 아직 덜 비쳤을 수 있습니다",
       ("up", ""): "아직 덜 비친 것인지 다음 실적이 꺾일 것을 미리 본 것인지는 이 숫자만으로 가를 수 없습니다",
       ("dn", "lead"): "이 산업 주가는 실적보다 먼저 움직이는 편이라, 실적이 나아질 것을 먼저 본 모습입니다",
       ("dn", "lag"): "이 산업 주가는 실적이 나온 뒤에 움직이는 편이라, 실적보다 기대가 앞서 있을 수 있습니다",
       ("dn", ""): "나아질 것을 먼저 본 것인지 기대가 앞선 것인지는 이 숫자만으로 가를 수 없습니다"}


def look(tks: list[str], net: bool = False) -> dict:
    """{say 문단(없으면 ''), n 견준 회사 수, p6 여섯 달 등락, r6 나라 가운데 회사 대비, rq 매출 직전 분기 대비, oq 이익률 직전 분기보다(%p)}"""
    hit = {(x["tk"], x["cur"]): (x, mid, at) for t in tks if (h := find(t)) for x, mid, at in (h,)}
    xs, k = [h[0] for h in hit.values()], "ni" if net else "op"
    g = [(x, x["p"][1], x["p"][1] - m[1], None if x["p"][2] is None or m[2] is None else x["p"][2] - m[2]) for x, m, _a in hit.values() if x.get("p") and x["p"][1] is not None and m[1] is not None]
    three = [x for x in xs if (x.get("n") or 3) == 3]
    grow = lambda s: [(x[s][0] / x[s][1] - 1) * 100 for x in three if x[s][0] is not None and (x[s][1] or 0) > 0]                    # noqa: E731
    marg = [x["op"][0] / x["rev"][0] * 100 - x["op"][1] / x["rev"][1] * 100 for x in three if None not in (x["op"][0], x["op"][1]) and (x["rev"][0] or 0) > 0 and (x["rev"][1] or 0) > 0]
    out = {"say": "", "n": len(g), "p6": _med([v[1] for v in g]), "r6": _med([v[2] for v in g]), "rq": _med(grow("ni" if net else "rev")), "oq": None if net else _med(marg)}
    if out["r6"] is None:
        return out
    p6, r6, r3 = out["p6"], out["r6"], _med([v[3] for v in g if v[3] is not None])
    day = datetime.fromtimestamp(max(h[2] for h in hit.values()), qr.KST)
    s = [f"{day.month}/{day.day} 기준 {len(g)}곳의 가운데 회사는 여섯 달 동안 " + (f"{abs(p6):.0f}% {'올라' if p6 > 0 else '내려'}" if abs(p6) >= .5 else "제자리라") + " 같은 나라 가운데 회사" + (f"보다 {_josa(r6)} {'앞섰습니다' if r6 > 0 else '뒤졌습니다'}" if abs(r6) >= 2 else "와 비슷했습니다")]
    if r3 is not None:
        if r6 >= 2 and r3 <= -2:
            s.append(f"다만 최근 석 달은 {_josa(r3)} 뒤져 힘이 빠졌습니다")
        elif r6 <= -2 and r3 >= 2:
            s.append(f"다만 최근 석 달은 {_josa(r3)} 앞서 돌아서는 모습입니다")
    duo = [(x, r, x[k][0] > x[k][2]) for x, _p, r, _q in g if x[k][0] is not None and x[k][2] is not None and x[k][0] != x[k][2]]
    if len(duo) < MIN_N:
        return {**out, "say": ". ".join(s) + "."}
    up = sum(u for _x, _r, u in duo)
    share, h = up / len(duo), habit(xs)
    word = "순이익" if net else "영업이익"
    s.append(f"최근 분기 {word}은 {len(duo)}곳 가운데 {up}곳이 1년 전보다 늘었습니다")
    hk = h[0] if h and h[0] in ("lead", "lag") else ""
    if share >= .55 and r6 <= -3:
        s.append("실적은 좋아졌는데 주가가 뒤진 산업입니다. " + GAP["up", hk])
    elif share <= .45 and r6 >= 3:
        s.append("실적은 나빠졌는데 주가가 앞선 산업입니다. " + GAP["dn", hk])
    elif share >= .55 and r6 >= 3:
        s.append("실적과 주가가 함께 좋습니다" + (". 이미 많이 비친 만큼 다음 분기도 늘어나는지가 중요합니다" if hk == "lead" else ""))
    elif share <= .45 and r6 <= -3:
        s.append("실적과 주가가 함께 나쁩니다")
    if h:
        s.append(f"지난 분기들에서 주가가 {word}의 방향과 맞은 비율은 분기가 끝나기 전 여섯 달 {h[1]:.0f}%, 끝난 뒤 석 달 {h[2]:.0f}%" + {"lead": "로 주가가 먼저 움직였습니다", "lag": "로 실적이 나온 뒤에 움직였습니다", "both": "로 앞뒤로 함께 움직였습니다", "none": "로 반반에 가까워 주가만 보고 실적을 짐작하기 어렵습니다"}[h[0]])
    big = sorted((v for v in duo if v[0]["cur"] == "KRW"), key=lambda v: -(v[0]["cap"] or 0))
    late, ahead = ([x["name"] for x, r, u in big if u is want and (r <= -10 if want else r >= 10)][:3] for want in (True, False))
    who = [f"{t} {', '.join(v)}" for t, v in (("이익은 늘었는데 주가가 뒤진 곳은", late), ("이익은 줄었는데 주가가 앞선 곳은", ahead)) if v]
    if who:
        s.append("한국 회사 가운데 " + ", ".join(who) + "입니다")
    return {**out, "say": ". ".join(s) + "."}
