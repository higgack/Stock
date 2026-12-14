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

VERSION = "alpha_bollinger_study v1 (2026-12-14)"
KST = timezone(timedelta(hours=9))
SERIES_DIR = Path.home() / ".tradingagents" / "bollinger"
# 시장 대표 지수 — 레포가 이미 쓰는 티커(breadth_strategy._BENCH · market_timing).
INDEX = {"KR": "^KS11", "US": "^GSPC", "JP": "^N225", "TW": "^TWII",
         "HK": "^HSI", "CN_A": "000300.SS"}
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
    """d 이하 마지막 지수 종가 → h 거래일 뒤 종가. 날짜가 비면(휴장 차이) d 이전 최근 종가를 쓴다."""
    idx = None
    for i, (dd, _) in enumerate(closes):
        if dd <= date:
            idx = i
        else:
            break
    if idx is None or idx + h >= len(closes):
        return None
    return closes[idx + h][1] / closes[idx][1] - 1.0


def past_return(closes, date: str, h: int = 20):
    idx = None
    for i, (dd, _) in enumerate(closes):
        if dd <= date:
            idx = i
        else:
            break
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
    def rank(a):
        o = sorted(range(len(a)), key=lambda i: a[i])
        r = [0.0] * len(a)
        for pos, i in enumerate(o):
            r[i] = pos
        return r
    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return round(cov / (vx * vy), 3) if vx and vy else None


def study(rows: list[dict], closes: list[tuple[str, float]]) -> dict:
    sig = with_signal(rows)
    res = {"sessions": len(rows), "live": sum(1 for r in rows if r["live"]),
           "first": rows[0]["date"] if rows else None, "last": rows[-1]["date"] if rows else None,
           "horizons": {}}
    for h in HORIZONS:
        groups: dict = {}
        xs, ys = [], []
        for r in sig:
            if r["bucket"] is None:
                continue
            fr = forward_returns(closes, r["date"], h)
            if fr is None:
                continue
            for key in ("all", r["bucket"], f"{r['bucket']}|{'live' if r['live'] else 'backfill'}"):
                groups.setdefault(key, []).append(fr)
            pr = past_return(closes, r["date"])
            if pr is not None:
                groups.setdefault("mom_up" if pr > 0 else "mom_down", []).append(fr)
            xs.append(r["ratio5"]); ys.append(fr)
        res["horizons"][str(h)] = {"ic": spearman(xs, ys),
                                   **{k: _stats(v, h) for k, v in sorted(groups.items())}}
    return res


def _fetch_closes(ticker: str, start: str) -> list[tuple[str, float]]:
    import yfinance as yf
    df = yf.Ticker(ticker).history(start=start, auto_adjust=False)
    if df is None or df.empty:
        return []
    return [(d.strftime("%Y-%m-%d"), float(c)) for d, c in zip(df.index, df["Close"]) if c == c]


def main(argv: list[str] | None = None) -> int:
    from bot.scripts.probe_progress import stream_stdout
    stream_stdout()
    print(f"{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST · python {sys.executable}")
    print("읽기 전용 — series 파일을 읽고 지수 일봉만 받습니다. 아무 파일도 쓰지 않습니다.")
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
        r = study(rows, closes)
        r["index"], r["index_last"] = tk, closes[-1][0]
        out["markets"][m] = r
        print(f"\n── {m} ({tk}) 세션 {r['sessions']} (live {r['live']}) {r['first']}~{r['last']}")
        for h, hs in r["horizons"].items():
            print(f"  {h}일 뒤 · 순위상관 IC {hs.get('ic')}")
            for k in ("all", "high", "mid", "low", "mom_up", "mom_down", "high|live", "low|live"):
                s = hs.get(k)
                if s and s.get("n"):
                    fl = " ⚑FLAGGED" if s["flagged"] else ""
                    print(f"    {k:10} n={s['n']:4} 유효≈{s['eff_n']:5} 평균 {s['mean_pct']:+.2f}% "
                          f"상승비율 {s['hit_pct']:.0f}%{fl}")
    print("\n===JSON 시작 (이 블록을 그대로 붙여 주십시오)===")
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print("===JSON 끝===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
