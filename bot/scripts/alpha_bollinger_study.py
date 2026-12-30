"""Alpha-lab I-001 — 볼린저 상단 돌파 종목수가 이후 지수 수익률을 앞서나(VM 실행, 읽기 전용).

사용자 2026-12-14 "배포하고 볼린저로 시작해줘". 대시보드 🔋 Bollinger 보드는 원문대로
"현재 에너지"라고만 말하고 예측을 주장하지 않는다(bot/bollinger.py 머리말). 이 스크립트는
그 지표가 **실제로** 이후 수익률과 어떤 관계였는지를 잰다 — 보드의 판정을 바꾸지 않는다.

설계(alpha-lab 방법론 — 미래정보 차단이 첫째):
  · 신호 = 날짜 d 의 5일 평균 돌파 종목수 비율(avg5/scanned). d 종가까지만 쓴다.
  · 구간 = d **이전** 5일선 분포(최근 250세션, 최소 60)에서의 백분위 → 상위 20% / 하위 20% / 중간.
    보드의 `resolve_thresholds` 는 현재 값까지 포함하지만 연구는 과거만 쓴다(정보 누수 차단).
  · 목표 = 시장 대표 지수의 d 종가 → d+h 종가 수익률(h = 5, 20 거래일). 지수 거래일 기준.
  · 기준선 = 같은 평가일 전체의 평균(무정보) · 지난 20일 수익률 부호(모멘텀).
  · 행의 basis: live(그날 실제 관측) vs 그 밖(나중 유니버스로 되짚은 백필) — 백필은 생존편향
    가능성이 있어 **따로** 센다(merge_series ②).
  · h 일 수익률은 겹치므로 유효 표본 ≈ n/h. 유효 표본 30 미만이면 FLAGGED(근거로 쓰지 않는다).

v2 — 독립 Critic 감사(2026-12-14) 반영:
  H1 지수 날짜가 d 와 **정확히 같을 때만** 평가한다(직전 종가로 폴백하면 d 당일 등락이
     수익률 창에 들어가 신호와 동시점 정보가 섞인다). 건너뛴 날은 세어 출력한다.
  H2 백필이 live 행의 5일 평균·백분위 분포까지 오염시키므로, **live 행만으로** 신호와 분포를
     다시 만든 결과(live-only)를 따로 낸다. 기본 결과는 '백필 분포 위의 백분위'라고 밝힌다.
  M3 `high−all`·`low−all` 차이와 IC 에 블록 부트스트랩(블록=h) 90% 구간을 붙인다.
  M4 지수의 오늘 봉(미완결일 수 있음)은 버린다.
  ⚠️ 못 고친 축(M1): 보드의 `merge_series` 는 최근 25세션을 매 실행 다시 계산하며 basis 만
     live 로 남긴다 — live 행의 값도 시점 고정 관측값이 아니다. 이 연구는 그걸 바꾸지 않는다.

읽기만 한다: ~/.tradingagents/bollinger/series_<MKT>.json 을 읽고, 지수 일봉은 yfinance 에서 받는다.
어떤 파일도 쓰지 않는다(결과는 stdout).

실행(VM):
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_bollinger_study | tee /tmp/alpha_bollinger.txt
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = "alpha_bollinger_study v2 (2026-12-14)"
KST = timezone(timedelta(hours=9))
SERIES_DIR = Path.home() / ".tradingagents" / "bollinger"
# 시장 대표 지수 — 레포가 이미 쓰는 티커(breadth_strategy._BENCH · market_timing).
INDEX = {"KR": "^KS11", "US": "^GSPC", "JP": "^N225", "TW": "^TWII",
         "HK": "^HSI", "CN_A": "000300.SS", "EU": "^STOXX"}
HORIZONS = (5, 20)
PCT_WINDOW, PCT_MIN = 250, 60
HI, LO = 0.8, 0.2
EFF_MIN = 30


def load_series(path: Path) -> list[dict]:
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for k in sorted(d):
        r = d[k] or {}
        if r.get("count") is None or not r.get("scanned"):
            continue
        rows.append({"date": str(k)[:10], "count": r["count"], "scanned": r["scanned"],
                     "live": r.get("basis") == "live"})
    return rows


def with_signal(rows: list[dict]) -> list[dict]:
    """각 행에 ratio5(5일 평균 비율)와 **과거만 쓴** 백분위 구간을 붙인다."""
    out = []
    for i, r in enumerate(rows):
        win = rows[i - 4:i + 1] if i >= 4 else []
        ratio5 = (sum(x["count"] / x["scanned"] for x in win) / 5.0) if len(win) == 5 else None
        out.append(dict(r, ratio5=ratio5))
    for i, r in enumerate(out):
        past = [x["ratio5"] for x in out[max(0, i - PCT_WINDOW):i] if x["ratio5"] is not None]
        if r["ratio5"] is None or len(past) < PCT_MIN:
            r["pct"], r["bucket"] = None, None
            continue
        pct = sum(1 for v in past if v < r["ratio5"]) / len(past)
        r["pct"] = pct
        r["bucket"] = "high" if pct >= HI else "low" if pct <= LO else "mid"
    return out


def forward_returns(closes: list[tuple[str, float]], date: str, h: int):
    """지수 종가가 **d 당일** 있을 때만 d → h 거래일 뒤 수익률. 없으면 None(H1)."""
    idx = _exact(closes, date)
    if idx is None or idx + h >= len(closes):
        return None
    return closes[idx + h][1] / closes[idx][1] - 1.0


def _exact(closes, date: str):
    for i, (dd, _) in enumerate(closes):
        if dd == date:
            return i
        if dd > date:
            return None
    return None


def past_return(closes, date: str, h: int = 20):
    idx = _exact(closes, date)
    if idx is None or idx - h < 0:
        return None
    return closes[idx][1] / closes[idx - h][1] - 1.0


def _stats(vals: list[float], h: int) -> dict:
    n = len(vals)
    if not n:
        return {"n": 0}
    mean = sum(vals) / n
    hit = sum(1 for v in vals if v > 0) / n
    eff = n / h
    return {"n": n, "eff_n": round(eff, 1), "mean_pct": round(mean * 100, 2),
            "hit_pct": round(hit * 100, 1), "flagged": eff < EFF_MIN}


def spearman(xs: list[float], ys: list[float]):
    if len(xs) < 3:
        return None
    def rank(a):                       # 동률은 평균 순위(L3)
        o = sorted(range(len(a)), key=lambda i: a[i])
        r = [0.0] * len(a)
        j = 0
        while j < len(o):
            k = j
            while k + 1 < len(o) and a[o[k + 1]] == a[o[j]]:
                k += 1
            for t in range(j, k + 1):
                r[o[t]] = (j + k) / 2.0
            j = k + 1
        return r
    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return round(cov / (vx * vy), 3) if vx and vy else None


def bootstrap_ci(seq: list[tuple], h: int, stat, reps: int = 1000, seed: int = 7):
    """날짜순 표본 seq 를 길이 h 블록으로 다시 뽑아 stat 의 90% 구간(겹치는 수익률 보정, M3)."""
    import random
    n = len(seq)
    if n < 2 * h or n < 10:
        return None
    rnd = random.Random(seed)
    vals = []
    for _ in range(reps):
        smp = []
        while len(smp) < n:
            st = rnd.randrange(0, n - h + 1)
            smp.extend(seq[st:st + h])
        v = stat(smp[:n])
        if v is not None:
            vals.append(v)
    if len(vals) < reps // 2:
        return None
    vals.sort()
    return [round(vals[int(0.05 * len(vals))], 4), round(vals[int(0.95 * len(vals)) - 1], 4)]


def _diff(bucket: str):
    def f(smp):
        allv = [fr for _, b, fr in smp]
        bv = [fr for _, b, fr in smp if b == bucket]
        if not bv or not allv:
            return None
        return (sum(bv) / len(bv) - sum(allv) / len(allv)) * 100
    return f


def _ic(smp):
    return spearman([x for x, _, _ in smp], [fr for _, _, fr in smp])


def study(rows: list[dict], closes: list[tuple[str, float]]) -> dict:
    sig = with_signal(rows)
    res = {"sessions": len(rows), "live": sum(1 for r in rows if r["live"]),
           "first": rows[0]["date"] if rows else None, "last": rows[-1]["date"] if rows else None,
           "horizons": {}}
    for h in HORIZONS:
        groups: dict = {}
        xs, ys, seq = [], [], []
        skipped = 0
        for r in sig:
            if r["bucket"] is None:
                continue
            fr = forward_returns(closes, r["date"], h)
            if fr is None:
                if _exact(closes, r["date"]) is None:
                    skipped += 1
                continue
            seq.append((r["ratio5"], r["bucket"], fr))
            for key in ("all", r["bucket"], f"{r['bucket']}|{'live' if r['live'] else 'backfill'}"):
                groups.setdefault(key, []).append(fr)
            pr = past_return(closes, r["date"])
            if pr is not None:
                groups.setdefault("mom_up" if pr > 0 else "mom_down", []).append(fr)
            xs.append(r["ratio5"]); ys.append(fr)
        res["horizons"][str(h)] = {
            "ic": spearman(xs, ys), "ic_ci90": bootstrap_ci(seq, h, _ic),
            "high_minus_all_ci90": bootstrap_ci(seq, h, _diff("high")),
            "low_minus_all_ci90": bootstrap_ci(seq, h, _diff("low")),
            "skipped_no_index_day": skipped,
            **{k: _stats(v, h) for k, v in sorted(groups.items())}}
    return res


def study_both(rows: list[dict], closes) -> dict:
    """기본(백필 포함 분포) + live-only(H2). live 행만 이어 붙여 신호·분포를 다시 만든다."""
    live = [r for r in rows if r["live"]]
    out = {"all_rows": study(rows, closes)}
    out["live_only"] = study(live, closes) if live else {"sessions": 0}
    return out


def _fetch_closes(ticker: str, start: str) -> list[tuple[str, float]]:
    import yfinance as yf
    df = yf.Ticker(ticker).history(start=start, auto_adjust=False)
    if df is None or df.empty:
        return []
    out = [(d.strftime("%Y-%m-%d"), float(c)) for d, c in zip(df.index, df["Close"]) if c == c]
    try:                                  # M4: 현지 오늘 봉은 미완결일 수 있어 버린다
        today = datetime.now(df.index.tz).strftime("%Y-%m-%d") if df.index.tz else None
    except Exception:                                            # noqa: BLE001
        today = None
    return [x for x in out if x[0] != today]


def main(argv: list[str] | None = None) -> int:
    from bot.scripts.probe_progress import stream_stdout
    stream_stdout()
    print(f"{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST · python {sys.executable}")
    print("읽기 전용 — series 파일을 읽고 지수 일봉만 받습니다. 아무 파일도 쓰지 않습니다.")
    print(f"⚠️ 미리 밝힘(M2): 시장별 ~300세션이면 20일 구간은 유효표본 30 미만이라 전부 FLAGGED 가 "
          f"예상됩니다 — 결론이 아니라 방향 확인용입니다.")
    out = {"version": VERSION, "markets": {}}
    for m, tk in INDEX.items():
        p = SERIES_DIR / f"series_{m}.json"
        if not p.exists():
            print(f"❓ {m}: {p.name} 없음"); out["markets"][m] = {"error": "series 없음"}; continue
        rows = load_series(p)
        if not rows:
            print(f"❓ {m}: 유효 행 0"); out["markets"][m] = {"error": "행 0"}; continue
        start = (datetime.fromisoformat(rows[0]["date"]) - timedelta(days=45)).strftime("%Y-%m-%d")
        try:
            closes = _fetch_closes(tk, start)
        except Exception as e:                                   # noqa: BLE001
            closes, why = [], f"{type(e).__name__}"
        else:
            why = "빈 응답" if not closes else ""
        if not closes:
            print(f"❓ {m}: 지수 {tk} 일봉 못 받음({why})"); out["markets"][m] = {"error": f"지수 {why}"}; continue
        both = study_both(rows, closes)
        both["index"], both["index_last"] = tk, closes[-1][0]
        out["markets"][m] = both
        for label, r in (("백필 포함 분포 위의 백분위", both["all_rows"]),
                         ("live 행만으로 만든 신호·분포", both["live_only"])):
            print(f"\n── {m} ({tk}) · {label} · 세션 {r.get('sessions')} "
                  f"(live {r.get('live', 0)}) {r.get('first')}~{r.get('last')}")
            for h, hs in (r.get("horizons") or {}).items():
                print(f"  {h}일 뒤 · IC {hs.get('ic')} (90% {hs.get('ic_ci90')}) · "
                      f"상위−전체 {hs.get('high_minus_all_ci90')}%p · 하위−전체 {hs.get('low_minus_all_ci90')}%p · "
                      f"지수 날짜 없어 건너뜀 {hs.get('skipped_no_index_day')}")
                for k in sorted(hs):
                    s = hs[k]
                    if isinstance(s, dict) and s.get("n"):
                        fl = " ⚑FLAGGED" if s["flagged"] else ""
                        print(f"    {k:14} n={s['n']:4} 유효≈{s['eff_n']:5} 평균 {s['mean_pct']:+.2f}% "
                              f"상승비율 {s['hit_pct']:.0f}%{fl}")
    print("\n===JSON 시작 (이 블록을 그대로 붙여 주십시오)===")
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print("===JSON 끝===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
