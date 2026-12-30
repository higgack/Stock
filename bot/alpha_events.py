"""Alpha-lab 이벤트 스터디 엔진 + 캠페인 레지스트리(사용자 2026-12-15 "1에서 6까지 다 해줘").

사건(언제 알게 됐나 · 어느 종목 · 어떤 묶음) → 다음 거래일 시가 진입 → h 거래일 뒤 시가 청산의
**시장 대비 초과수익**을 묶음별로 잰다. 학습으로 정하는 값이 없으므로 walk-forward 가 아니라
사건 표본 그 자체를 본다 — 대신 여러 묶음을 동시에 재므로 '유의' 문턱을 높게 둔다(|t| ≥ 3).

규칙(Critic 체크리스트 — `critic_checks` 가 실행 기록으로 재검사):
  E1 t일에 알게 된 사건은 t+1 거래일 **시가**부터(벤치마크 지수 달력 기준). t일 수익률 금지.
  E2 같은 날 몰린 사건은 날짜 단위로 평균을 낸 뒤 t 를 잰다(같은 날 사건끼리 상관 → 표본 부풀림 방지).
  E3 비용: 왕복(국내 0.30% · 미국 0.10%) — 사건 하나를 사고팔았다고 본다.
  E4 기간 분할(앞 절반 날짜 / 뒤 절반 날짜) 부호 일치 보고.
  E5 판정 날짜 < 30 또는 서로 겹치지 않는 h 일 구간 < 30 은 FLAGGED. 묶음이 많아 '유의' = |t| ≥ 3 ·
     FLAGGED 아님 · 기간 일관. 캠페인 안 검정 수·우연 기대 개수·BH q 를 표에 같이 싣는다(2026-12-23).
  E6 기준선 = 같은 날 **다른** 사건(그 묶음 종목 제외) — 자기 자신을 기준선에 넣지 않는다(2026-12-23).

출력 = 캠페인마다 `~/alpha_campaigns/<이름>/` 에 MSML alpha-lab 과 같은 배치
(experiments.db · adapter/manifest.json · playbook.md · output/04_milestone_NNN.md).

  cd ~/stock && .venv/bin/python -m bot.alpha_events run [이름]   # 전부 또는 하나
  cd ~/stock && .venv/bin/python -m bot.alpha_events check
"""
from __future__ import annotations

import bisect
import json
import logging
import math
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from bot import alpha_krx
from bot import alpha_mentions as am

log = logging.getLogger("bot.alpha_events")

VERSION = ("alpha_events v8 (2026-12-23 · ⑨ 외국인·기관 순매수(KRX 1년) · 규모 판정 · KRX 최근 날짜부터 · 규모 맞춤(KRX 시총 5분위) · 상장폐지 보강(KRX 시세·마지막 거래가) · "
           "겹치지 않는 구간 게이트 · 자기 제외 기준선 · BH q · 검출 한계 · 확인 표본 · 1~20일 경로)")
KST = timezone(timedelta(hours=9))
HORIZONS = (1, 5, 20)
PATH_H = 20                 # 1~PATH_H 거래일 누적 경로(⭐ 묶음의 반응이 언제 끝나나 — 2026-12-23)
PATH_POINTS = (1, 2, 3, 5, 10, 15, 20)
CONFIRM_FROM = date(2026, 12, 23)   # 전 캠페인 공통 '확인(등록 후)' 표본 시작 — 이날까지 본 결과로 세운 가설을
                                    # 이후 자료로만 다시 잰다(⑤⑥⑦ 의 사전등록을 전 캠페인으로, 사용자 2026-12-23)
FDR_Q = 0.10                # BH q 표기 기준(판정 조건 아님 — 표에 '다중검정 통과' 로만 적는다)
COST_RT = am.COST_RT
MIN_DATES = 30
SIG_T = 3.0
CLIP = 0.5            # 사건 하나의 초과수익을 ±50% 로 자른다 — 시세 오류·코드 재사용 한 건이 평균을 +100% 로 만들었다(2026-12-16 VM)
FETCH_BUDGET = 1500   # 한 실행이 야후에 새로 묻는 심볼 상한 — 나머지는 디스크 시세를 쓰고 다음 실행이 이어 받는다
MAX_ENTRY_GAP_DAYS = am.MAX_ENTRY_GAP_DAYS
LOOKBACK_DAYS = 400


def root() -> Path:
    return Path.home() / "alpha_campaigns"


def bench_of(yf_sym: str) -> tuple[str, str]:
    """(시장, 벤치마크 지수). 코스피 .KS → ^KS11 · 코스닥 .KQ → ^KQ11 · 그 밖 = 미국 → ^GSPC."""
    if yf_sym.endswith(".KQ"):
        return "KR", "^KQ11"
    if yf_sym.endswith(".KS"):
        return "KR", "^KS11"
    return "US", "^GSPC"


# ── 수익률 ─────────────────────────────────────────────────────────────────────
def event_returns(events: list[dict], bars: dict[str, dict[date, float]], audit: list | None = None,
                  terminal: dict | None = None) -> list[dict]:
    """사건마다 horizon 별 초과수익(종목 시가→시가 − 벤치마크 시가→시가).
    진입 = 벤치마크 달력에서 사건일 **다음** 거래일. 종목 봉이 그 날·청산 날에 정확히 있어야 한다.

    `terminal` = {심볼: (마지막 거래일, 마지막 가격)} — 시세가 그날 뒤로 끊긴(상장폐지·장기 정지) 종목은 그 뒤 청산일을
    마지막 가격으로 친다(2026-12-23). 옛 판은 그 사건을 빼서 악재 묶음이 덜 나빠 보였다(생존 편향). 그 가격은 실제 정리
    가격이 아니라 **마지막 거래가**다 — 정리매매·상폐 뒤 가치가 더 낮을 수 있어 여전히 낙관 쪽이다. 쓴 행은 `terminal`."""
    terminal = terminal or {}
    out = []
    cals = {}
    shared: dict = {}      # (심볼, 사건일) → (경로 리스트, 진입일, 달력 위치) — 톤·분류처럼 같은 사건이 여러 묶음에
                           # 실리면 경로를 한 벌만 만든다(행마다 20칸 dict 두 개를 만들면 DART 수십만 행에서 수백 MB)
    for ev in events:
        mk, bench = bench_of(ev["yf"])
        hit = shared.get((ev["yf"], ev["date"]))
        if hit is not None:
            path, e, i, cal, term = hit
            if path is None:
                continue
            if audit is not None:
                audit.append({"signal": ev["date"].isoformat(), "entry": e.isoformat(), "next_bar": e.isoformat(),
                              "bench": bench})
            out.append({**ev, "mk": mk, "entry": e, "ret": {h: path[h - 1] for h in HORIZONS
                                                            if h <= len(path) and path[h - 1] is not None},
                        "path": path, "_cal": cal, "_i": i, "terminal": term})
            continue
        b = bars.get(bench) or {}
        s = bars.get(ev["yf"]) or {}
        cal = cals.setdefault(bench, sorted(b))
        i = bisect.bisect_right(cal, ev["date"])
        if i >= len(cal) or (cal[i] - ev["date"]).days > MAX_ENTRY_GAP_DAYS:
            continue
        e = cal[i]
        if e not in s or s[e] <= 0:
            continue
        path = []                                   # path[h-1] = h 거래일 초과수익(시세 없으면 None)
        tm = terminal.get(ev["yf"])
        term = False
        for h in range(1, max(PATH_H, *HORIZONS) + 1):
            if i + h >= len(cal):
                break
            x = cal[i + h]
            px = s.get(x)
            if px is None and tm and x > tm[0] and tm[1] > 0:
                px, term = tm[1], True
            path.append(max(-CLIP, min(CLIP, (px / s[e] - 1.0) - (b[x] / b[e] - 1.0))) if px else None)
        rets = {h: path[h - 1] for h in HORIZONS if h <= len(path) and path[h - 1] is not None}
        if not rets:
            shared[(ev["yf"], ev["date"])] = (None, e, i, cal, False)
            continue
        shared[(ev["yf"], ev["date"])] = (path, e, i, cal, term)
        if audit is not None:
            audit.append({"signal": ev["date"].isoformat(), "entry": e.isoformat(), "next_bar": e.isoformat(),
                          "bench": bench})
        out.append({**ev, "mk": mk, "entry": e, "ret": rets, "path": path, "_cal": cal, "_i": i, "terminal": term})
    return out


def _tstat(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return math.nan
    mu = sum(xs) / n
    sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / (n - 1))
    return mu / (sd / math.sqrt(n)) if sd > 0 else math.nan


def _nw_se(xs: list[float], lag: int) -> float:
    """평균의 Newey-West 표준오차(Bartlett, 시차 `lag`) — `_tstat_nw` 와 검출 한계가 같은 값을 쓴다."""
    n = len(xs)
    if n < 2:
        return math.nan
    mu = sum(xs) / n
    d = [x - mu for x in xs]
    lag = max(0, min(lag, n - 1))
    lrv = sum(v * v for v in d) / n
    for k in range(1, lag + 1):
        g = sum(d[i] * d[i - k] for i in range(k, n)) / n
        lrv += 2 * (1 - k / (lag + 1)) * g
    lrv *= n / (n - 1)
    return math.sqrt(lrv / n) if lrv > 0 else math.nan


def _tstat_nw(xs: list[float], lag: int) -> float:
    """겹침 보정 t(Newey-West, Bartlett 가중, 시차 `lag`). h 거래일 보유 수익률을 날마다 새로 잡으면 이웃한
    날짜끼리 h−1 일이 겹쳐 서로 독립이 아니다 — 그걸 독립으로 세면 t 가 최대 √h 배 부푼다(2026-12-17 ⑦ VM
    실행: 20일 t −4.8 이 판정을 지었다). 시차 = h−1 · lag 0 이면 보통 t 와 같다(같은 n/(n−1) 보정).
    ⚠️ 날짜 사이 간격은 재지 않는다 — 표본 날짜가 성기면 실제보다 덜 겹친 것을 겹친 것으로 세어 **보수적**이다."""
    se = _nw_se(xs, lag)
    return (sum(xs) / len(xs)) / se if se == se and se > 0 else math.nan


def _rh(r: dict, h: int):
    """사건 r 의 h 거래일 초과수익 — 판정 horizon 은 `ret`, 그 밖(경로)은 `path`."""
    v = r["ret"].get(h)
    if v is not None:
        return v
    p = r.get("path")
    return p[h - 1] if p and h <= len(p) else None


def baseline(rows: list[dict], h: int) -> dict[date, dict]:
    """같은 캠페인의 **모든** 사건(같은 종목·같은 진입일은 한 번)의 날짜별 {종목: 초과수익} — 묶음 판정의 기준선.
    2026-12-16 VM: 20일 초과수익이 거의 모든 묶음에서 +3~7% 였다(생존·시총 쏠림처럼 묶음과 무관한 치우침).
    그래서 '시장 대비' 가 아니라 '같은 날 다른 사건 대비' 로 판정한다.

    ⚠️ 2026-12-23: 평균이 아니라 종목별 값을 돌려준다 — `summarize` 가 **그 묶음의 종목을 뺀** 나머지로 평균을
    낸다(자기 제외). 옛 판은 기준선에 묶음 자신이 들어가 차이가 0 쪽으로 쏠렸고, 그 묶음 사건만 있는 날은 차이가
    정확히 0 인데도 '날짜 30개' 계수에 들어갔다."""
    by_d: dict[date, dict] = {}
    for r in rows:
        v = _rh(r, h)
        if v is not None:
            by_d.setdefault(r["entry"], {}).setdefault(r["key"], v)
    return by_d


def _exit_of(rs: list[dict], d: date, h: int) -> date:
    """그날 묶음의 h 일 청산일(가장 늦은 것) — 벤치 달력의 진입 위치 + h. 달력이 없는 손수 만든 행은
    달력일 ≈ h×7/5 로 어림한다."""
    xs = [r["_cal"][r["_i"] + h] for r in rs
          if r.get("_cal") is not None and r["_i"] + h < len(r["_cal"])]
    return max(xs) if xs else d + timedelta(days=max(1, round(h * 7 / 5)))


def nonoverlap_count(dates: list[date], exits: dict[date, date]) -> int:
    """앞 보유가 끝난 뒤(진입 ≥ 직전 청산)에 시작하는 날짜만 세는 탐욕 계수 — 서로 독립인 h 일 보유 구간 수.
    h=1 이면 이웃 거래일이 모두 들어간다(겹치지 않는다). 순수."""
    n, last = 0, None
    for d in sorted(dates):
        if last is None or d >= last:
            n += 1
            last = exits[d]
    return n


def _p_two_sided(t: float) -> float:
    return math.erfc(abs(t) / math.sqrt(2)) if t == t else math.nan


def bh_q(ps: list[float]) -> list[float]:
    """Benjamini-Hochberg q 값(입력 순서 그대로). NaN 은 NaN. 순수."""
    idx = sorted((i for i, p in enumerate(ps) if p == p), key=lambda i: ps[i])
    m = len(idx)
    q = [math.nan] * len(ps)
    run = 1.0
    for rank in range(m, 0, -1):
        i = idx[rank - 1]
        run = min(run, ps[i] * m / rank)
        q[i] = run
    return q


def summarize(rows: list[dict], h: int, base: dict | None = None, *, confirm_from: date | None = None,
              size_base: dict | None = None) -> dict:
    """한 묶음·한 horizon. 날짜별 평균 → 날짜 단위 t(E2). 순·총 모두 날짜 가중(서로 비교되게).
    `base`(= `baseline()`)가 있으면 날짜마다 (묶음 평균 − **그 묶음 종목을 뺀** 같은 날 사건 평균) 을 재고 그 값으로
    판정한다. 나머지 사건이 없는 날은 판정에서 빠진다(차이 0 을 표본으로 세지 않는다).

    FLAGGED = 판정 날짜 < 30 **또는** 서로 겹치지 않는 h 일 구간 < 30(2026-12-23). 20일 보유를 날마다 잡으면 4개월
    자료가 날짜 80개여도 독립 구간은 5~6개다 — 그 표본에서 시차 19 의 Newey-West 는 분산을 작게 잡아 t 가 부푼다."""
    by_d: dict[date, list] = {}
    rs_d: dict[date, list] = {}
    for r in rows:
        v = _rh(r, h)
        if v is not None:
            by_d.setdefault(r["entry"], []).append((v, COST_RT[r["mk"]]))
            rs_d.setdefault(r["entry"], []).append(r)
    if not by_d:
        return {"status": "no_samples", "reason": f"{h}거래일 뒤 시세가 있는 사건 없음"}
    ds = sorted(by_d)
    g = {d: sum(x for x, _ in by_d[d]) / len(by_d[d]) for d in ds}
    m = [sum(x - c for x, c in by_d[d]) / len(by_d[d]) for d in ds]
    rel_ds, rel = [], []
    for d in ds:
        if base is None:
            rel_ds.append(d)
            rel.append(sum(x - c for x, c in by_d[d]) / len(by_d[d]))   # 기준선 없음 = 시장 대비(순)
            continue
        bv = base.get(d)
        if isinstance(bv, (int, float)):                    # 손수 준 날짜별 평균(옛 형식)
            b = float(bv)
        elif isinstance(bv, dict):
            mine = {r["key"] for r in rs_d[d]}
            rest = [v for k, v in bv.items() if k not in mine]
            if not rest:
                continue                                    # 비교할 다른 사건이 없는 날 — 차이 0 을 세지 않는다
            b = sum(rest) / len(rest)
        else:
            continue
        rel_ds.append(d)
        rel.append(g[d] - b)
    n_all = len(m)
    n = len(rel)
    exits = {d: _exit_of(rs_d[d], d, h) for d in rel_ds}
    n_indep = nonoverlap_count(rel_ds, exits)
    half = n // 2
    r1 = sum(rel[:half]) / half if half else math.nan
    r2 = sum(rel[half:]) / (n - half) if n - half else math.nan
    n_ev = sum(len(v) for v in by_d.values())
    t_rel = _tstat_nw(rel, h - 1) if n else math.nan    # 판정은 겹침 보정 t 로(#480)
    se = _nw_se(rel, h - 1) if n else math.nan
    reasons = []
    if n < MIN_DATES:
        reasons.append(f"판정 날짜 {n} < {MIN_DATES}")
    if n_indep < MIN_DATES:
        reasons.append(f"겹치지 않는 {h}일 구간 {n_indep} < {MIN_DATES}")
    flagged = bool(reasons)
    consistent = (r1 > 0) == (r2 > 0) if half and n - half else None
    clipped = sum(1 for v in by_d.values() for x, _ in v if abs(x) >= CLIP)
    out = {
        "status": "ok", "h": h, "n_events": n_ev, "n_dates": n, "n_dates_all": n_all, "n_indep": n_indep,
        "mean_excess_net_bp": sum(m) / n_all * 1e4, "mean_excess_gross_bp": sum(g.values()) / n_all * 1e4,
        "t_dates": _tstat_nw(m, h - 1), "hit_rate": sum(1 for x in rel if x > 0) / n if n else math.nan,
        "vs_base_bp": sum(rel) / n * 1e4 if n else math.nan, "t_vs_base": t_rel,
        "t_vs_base_naive": _tstat(rel), "p_vs_base": _p_two_sided(t_rel),
        "mde_bp": SIG_T * se * 1e4 if se == se else math.nan,
        "first_half_bp": r1 * 1e4, "second_half_bp": r2 * 1e4, "split_consistent": consistent,
        "flagged": flagged, "flag_reason": " · ".join(reasons), "clipped": clipped,
        "significant": bool(not flagged and consistent and t_rel == t_rel and abs(t_rel) >= SIG_T),
        "sample_from": ds[0].isoformat(), "sample_to": ds[-1].isoformat(),
    }
    if size_base is not None:
        out.update(_size_matched(rs_d, h, size_base))
    if confirm_from is not None:
        cr = [x for d, x in zip(rel_ds, rel) if d > confirm_from]
        out.update({"confirm_from": confirm_from.isoformat(), "conf_n_dates": len(cr),
                    "conf_vs_base_bp": sum(cr) / len(cr) * 1e4 if cr else math.nan,
                    "conf_t": _tstat_nw(cr, h - 1) if len(cr) >= 2 else math.nan})
    return out


def _size_matched(rs_d: dict[date, list], h: int, size_base: dict) -> dict:
    """규모 맞춤 '전체 대비'(2026-12-23): 날짜마다 시총 분위별로 (내 묶음 평균 − 같은 날·같은 분위 **다른** 사건 평균)
    을 내 묶음 사건 수로 가중 평균. 분위가 없거나 비교 상대가 없는 날은 뺀다. 판정 조건은 아니다(참고 열) —
    국내만 분위가 붙고, '전체 대비' 와 방향이 같으면 규모 쏠림으로는 설명되지 않는다는 뜻이다."""
    ds, xs = [], []
    for d in sorted(rs_d):
        by_b: dict[int, dict] = {}
        for r in rs_d[d]:
            v = _rh(r, h)
            if v is not None and r.get("size"):
                by_b.setdefault(r["size"], {}).setdefault(r["key"], v)
        num = wsum = 0.0
        for b, mine in by_b.items():
            rest = [v for k, v in ((size_base.get(d) or {}).get(b) or {}).items() if k not in mine]
            if not rest:
                continue
            w = len(mine)
            num += w * (sum(mine.values()) / w - sum(rest) / len(rest))
            wsum += w
        if wsum:
            ds.append(d)
            xs.append(num / wsum)
    n = len(xs)
    return {"n_dates_size": n, "vs_size_bp": sum(xs) / n * 1e4 if n else math.nan,
            "t_vs_size": _tstat_nw(xs, h - 1) if n >= 2 else math.nan}


def path_profile(rows: list[dict], all_rows: list[dict], points=PATH_POINTS) -> dict[int, float]:
    """한 묶음의 '전체 대비' 누적 초과수익 경로(bp) — 1·2·3·5·10·15·20 거래일. 같은 자기 제외 기준선."""
    out = {}
    for k in points:
        r = summarize(rows, k, baseline(all_rows, k))
        if r.get("status") == "ok" and r["n_dates"]:
            out[k] = r["vs_base_bp"]
    return out


def critic_checks(audit: list[dict]) -> list[str]:
    bad = []
    for a in audit:
        if not a["signal"] < a["entry"] == a["next_bar"]:
            bad.append(f"E1 위반: 사건 {a['signal']} 진입 {a['entry']}")
    return bad[:50]


# ── 캠페인 ─────────────────────────────────────────────────────────────────────
def _dart_events() -> tuple[list[dict], dict]:
    """① DART 공시: 공시 접수일(rcept_dt) = 알게 된 날. 묶음 = 🔥 톤(호재/악재/판단/없음) + 분류.
    톤은 대시보드와 같은 판정(`dart_feed.significance_info`, #38) — 시총·주식수가 필요한 규칙은 빠진다."""
    from bot import dart_feed as df
    evs, info = [], {"files": 0, "items": 0, "no_code": 0}
    for p in sorted(df._ARCHIVE_DIR.glob("????-??-??.json")):
        info["files"] += 1
        try:
            items = json.loads(p.read_text(encoding="utf-8"))
        except Exception:                                      # noqa: BLE001
            continue
        for it in items if isinstance(items, list) else []:
            info["items"] += 1
            code = str(it.get("stock_code") or "").strip()
            try:
                d = date.fromisoformat(f"{str(it.get('date'))[:4]}-{str(it.get('date'))[4:6]}-{str(it.get('date'))[6:8]}"
                                       if len(str(it.get("date") or "")) == 8 else str(it.get("date"))[:10])
            except ValueError:
                continue
            if len(code) != 6:
                info["no_code"] += 1
                continue
            try:
                si = df.significance_info(it)
            except Exception:                                  # noqa: BLE001
                si = None
            tone = df.SIG_TONES[si[1]][1] if si and si[1] in df.SIG_TONES else "없음"
            yf = am.kr_suffix(f"{code}.KS")
            for g in (f"톤:{tone}", f"분류:{it.get('category') or '?'}"):
                evs.append({"date": d, "key": f"KR:{code}", "yf": yf, "group": g})
    return evs, info


def _num(v):
    try:
        x = float(str(v).replace(",", ""))
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def _research_events() -> tuple[list[dict], dict]:
    """② 리서치 목표가 변경: 네이버 종목 리포트 목록(`market_overview` 일별 캐시 kr_YYYY-MM-DD.json)을 합쳐
    같은 증권사·같은 종목의 **직전 리포트 목표가**와 비교한다. 묶음 = 상향 / 하향 / 유지 / 첫 목표가 + 전체.
    리포트 날짜 = 알게 된 날(그날 장중에 나온다 — 다음 거래일 시가 진입이 보수적)."""
    import re
    from bot.market_overview import _CACHE_DIR
    rows, seen, info = [], set(), {"files": 0, "rows": 0, "with_target": 0}
    for p in sorted((_CACHE_DIR / "research").glob("kr_*.json")):
        if not re.fullmatch(r"kr_\d{4}-\d{2}-\d{2}\.json", p.name):
            continue                                           # kr_industry_ · kr_strategy_ 는 종목 리포트가 아니다
        info["files"] += 1
        try:
            js = json.loads(p.read_text(encoding="utf-8"))
        except Exception:                                      # noqa: BLE001
            continue
        for r in (js.get("rows") if isinstance(js, dict) else js) or []:
            code = str(r.get("code") or "").strip()
            try:
                d = date.fromisoformat(str(r.get("date") or "").replace(".", "-")[:10])
            except ValueError:
                continue
            k = (code, r.get("broker"), d, r.get("title"))
            if len(code) != 6 or k in seen:
                continue
            seen.add(k)
            rows.append({"code": code, "broker": r.get("broker") or "", "date": d, "target": _num(r.get("target"))})
    info["rows"] = len(rows)
    evs, last = [], {}
    for r in sorted(rows, key=lambda r: (r["date"], r["code"], r["broker"])):
        yf = am.kr_suffix(f"{r['code']}.KS")
        base = {"date": r["date"], "key": f"KR:{r['code']}", "yf": yf}
        evs.append({**base, "group": "전체 리포트"})
        if r["target"] is None:
            continue
        info["with_target"] += 1
        prev = last.get((r["code"], r["broker"]))
        last[(r["code"], r["broker"])] = r["target"]
        g = ("첫 목표가" if prev is None else "목표가 상향" if r["target"] > prev * 1.001
             else "목표가 하향" if r["target"] < prev * 0.999 else "목표가 유지")
        evs.append({**base, "group": g})
    return evs, info


def _inst_events() -> tuple[list[dict], dict]:
    """④ 기관 순매수 지속성: Daily 기관매수 기록(`~/.tradingagents/daily_inst/records`)의 구간 × 목록(강도·전환·
    5일 연속) TOP 10 에 오른 종목. 기록은 그날 애프터마켓 뒤에 굳으므로 다음 거래일 시가 진입이 정직하다.
    대조군 = 원자료(최근 45일만 남는다)의 같은 구간 **순매도 강도** 하위 10 — 기록에 없는 날은 만들지 않는다."""
    from bot import daily_inst as di
    evs, info = [], {"records": 0, "nodata": 0, "control_days": 0}
    labels = dict(di.LISTS)
    for rec in di.load_records():
        try:
            d = date.fromisoformat(str(rec.get("date")))
        except ValueError:
            continue
        if rec.get("nodata"):
            info["nodata"] += 1
            continue
        info["records"] += 1
        for tier in rec.get("tiers") or []:
            for lk, rows in (tier.get("lists") or {}).items():
                for r in rows or []:
                    t = str(r.get("t") or "")
                    if not t:
                        continue
                    base = {"date": d, "key": f"KR:{t.split('.')[0]}", "yf": t}
                    evs.append({**base, "group": f"{labels.get(lk, lk)} · {tier.get('label')}"})
                    evs.append({**base, "group": f"{labels.get(lk, lk)} · 전체 구간"})
        raw, cap = di.load_raw(d.isoformat()), di.cached_mcap(d.isoformat())
        if not (raw and isinstance(raw.get("nets"), dict) and cap):
            continue
        info["control_days"] += 1
        for key, label, lo, hi in di.TIERS:
            neg = []
            for t, v in raw["nets"].items():
                c = cap.get(t.split(".")[0])
                if c and c > 0 and c >= lo and (hi is None or c < hi) and v[1] < 0:
                    neg.append((v[1] / c, t))
            for _, t in sorted(neg)[:di.TOP_N]:
                evs.append({"date": d, "key": f"KR:{t.split('.')[0]}", "yf": t,
                            "group": f"대조군 순매도 강도 하위 10 · {label}"})
    return evs, info


FLOW_DAYS = 250              # ⑨ 최근 이만큼의 거래일(약 1년)
FLOW_BUDGET = 150            # ⑨ 한 실행이 새로 묻는 KRX 표 수(날짜당 시총·외국인·기관 = 3) — 나머지는 다음 실행이 잇는다
FLOW_ACTORS = (("fnet", "외국인"), ("inet", "기관"))


def _flow_events() -> tuple[list[dict], dict]:
    """⑨ 외국인·기관 순매수 강도(KRX 이력, 사용자 2026-12-23 "덤으로 생긴 것도 해 주고").

    ④ 는 Daily 기관매수 **기록**(봇이 그날그날 쌓은 것 · 최근 몇 달)만 읽는다. 여기는 같은 KRX 원천
    (`get_market_net_purchases_of_equities` · `daily_inst.fetch_nets` 와 같은 호출)을 **과거 날짜로 직접** 물어 약 1년을
    채우고, 외국인도 같은 모양으로 본다. 값 = 그날 순매수대금 ÷ 그날 시가총액, 구간 = ④ 와 같은 시총 3구간.
    묶음 = 순매수 강도 TOP 10 · 대조군 = 순매도 강도 하위 10(같은 날·같은 구간). 집계가 끝난 거래일만 묻고
    (`daily_inst.settled_session`), 다음 거래일 시가 진입이라 그날 값을 미리 보는 일은 없다.
    ⚠️ 네이버 새 목록의 `foreignPureBuy`·`organizationPureBuy` 는 **오늘 한 장**만 주고 과거가 없어 이벤트 스터디에
    못 쓴다 — 그래서 과거를 주는 KRX 로 했다(#141 원천이 완제품을 주는지 먼저 · 이력이 있어야 통계가 선다)."""
    from bot import daily_inst as di
    info: dict = {"sessions": 0, "days": 0, "missing_cap": 0, "missing_fnet": 0, "missing_inet": 0}
    end = di.settled_session()
    ss = di.recent_sessions(end, FLOW_DAYS) if end else None
    if not ss:
        info["reason"] = "거래일 달력을 못 읽었습니다"
        return [], info
    info["sessions"] = len(ss)
    bud = alpha_krx.Budget(FLOW_BUDGET)
    evs: list[dict] = []
    for s in reversed(ss):                                      # 최근 날짜부터
        d = date.fromisoformat(s)
        cap = alpha_krx.day_table(root(), d, "cap", bud)
        if not cap:
            info["missing_cap"] += 1
            continue
        got = False
        for kind, actor in FLOW_ACTORS:
            nets = alpha_krx.day_table(root(), d, kind, bud)
            if not nets:
                info[f"missing_{kind}"] += 1
                continue
            got = True
            for _key, label, lo, hi in di.TIERS:
                pos, neg = [], []
                for t, v in nets.items():
                    c = cap.get(t.split(".")[0])
                    if not c or c < lo or (hi is not None and c >= hi) or not v:
                        continue
                    (pos if v > 0 else neg).append((v / c, t))
                for grp, picked in ((f"{actor} 순매수 강도 TOP 10", sorted(pos, reverse=True)[:di.TOP_N]),
                                    (f"대조군 {actor} 순매도 강도 하위 10", sorted(neg)[:di.TOP_N])):
                    for _, t in picked:
                        base = {"date": d, "key": f"KR:{t.split('.')[0]}", "yf": t}
                        evs.append({**base, "group": f"{grp} · {label}"})
                        evs.append({**base, "group": f"{grp} · 전체 구간"})
        info["days"] += got
    info.update({"KRX 조회": bud.calls, "KRX 실패": bud.failed, "KRX 예산 밖": bud.skipped,
                 **({"KRX 사유": bud.reason} if bud.reason else {})})
    return evs, info


PREREG = date(2026, 12, 15)   # ⑤ 가설을 적은 날 — 이후 자료만 '확인' 표본(그 전은 이 가설을 낳은 탐색 표본)
MENTION_Q = 0.10              # 하루 단면의 상·하위 비율(고정값)
MENTION_MIN_KEYS = 10         # 그날 값이 있는 종목이 이보다 적으면 단면을 만들지 않는다
_MENTION_FEATS = (("level", "언급 수준"), ("newlinks", "신규 연결"))


def _cross_section(feats: dict, d: date, f: str, info: dict) -> list[tuple[str, list[str]]]:
    """그날 피처 f 의 단면 상·하위 묶음 — **시장마다 따로**, 경계 **동률은 통째로**.

    2026-12-17 ⑦ VM 실행에서 발각: 언급 수준은 최근 7일 언급이 없으면 0 이라 대부분의 종목이 0 으로
    동률이었는데, (값, 키) 정렬의 앞 n 개를 '하위 10%' 로 잘라 **키 순서**(KR:000020… 낮은 종목코드)가
    묶음을 정했다 — 언급과 무관한 '오래된 국내 종목' 묶음이 +200bp 로 찍혔고, 같은 날 기준선에도 섞여
    상위 묶음까지 오염됐다. 그래서 (a) 경계값과 같은 종목은 전부 넣는다(묶음이 10% 를 넘을 수 있다 — 크기는
    날짜 가중 평균이라 결과를 기울이지 않는다) (b) 상·하위 경계가 같으면(값이 거의 다 같다) 그 단면은 만들지
    않는다 (c) 국내·미국은 언급량 규모가 달라 따로 자른다."""
    by_mk: dict[str, list[tuple[float, str]]] = {}
    for k, by in feats.items():
        v = (by.get(d) or {}).get(f, math.nan)
        if not math.isnan(v):
            by_mk.setdefault(k.split(":")[0], []).append((v, k))
    top: list[str] = []
    bot: list[str] = []
    for mk in sorted(by_mk):
        xs = sorted(by_mk[mk])
        if len(xs) < MENTION_MIN_KEYS:
            continue
        n = max(1, int(len(xs) * MENTION_Q))
        lo, hi = xs[n - 1][0], xs[-n][0]
        if lo >= hi:
            info["tied_skipped"] = info.get("tied_skipped", 0) + 1
            continue
        info["cross_sections"] += 1
        top += [k for v, k in xs if v >= hi]
        bot += [k for v, k in xs if v <= lo]
    return [("상위 10%", top), ("하위 10%", bot)] if top or bot else []


def _mention_events() -> tuple[list[dict], dict]:
    """⑤ 언급 역추세(사전등록 2026-12-15): v2 에서 언급 수준·신규 연결의 IC 가 음수(t≈−2, FLAGGED)였다.
    가설 = 그날 단면 **상위 10%** 는 다음 거래일 시가부터 시장 대비 **음(−)**, 하위 10% 는 양(+). 피처·유니버스
    (보유 + 관심은 편입일 이후)는 `alpha_mentions` 와 같다. 묶음은 등록 전 '탐색'과 등록 후 '확인'으로 나뉜다 —
    판정은 확인 표본으로만 한다(탐색 표본은 이 가설을 만든 자료라 다시 쓰면 순환이다)."""
    td = am.thesis_dir()
    mp, cp = td / "mentions_daily.csv", td / "coverage.csv"
    info = {"keys": 0, "days": 0, "cross_sections": 0}
    if not (mp.exists() and cp.exists()):
        info["missing"] = "mentions_daily.csv·coverage.csv 없음"
        return [], info
    rows = am.load_mentions(mp)
    tot: dict[str, float] = {}
    for r in rows:
        tot[r["entity"]] = tot.get(r["entity"], 0) + r["docs"]
    al = am.universe_aliases()
    mapped, _ = am.build_entity_map(tot, al, am.load_manual(am.workspace()))
    groups, since = am.universe_groups(al)
    cov = am.load_coverage(cp)
    panel, days = am.daily_panel(rows, mapped, cov)   # thesis 백필(basis=arrival) 날은 alpha_mentions 와 같이 뺀다
    feats = am.build_features(panel, days)
    feats = {**{k: v for k, v in feats.items() if k in groups["hold"]},
             **am.mask_before({k: v for k, v in feats.items() if k in groups["watch"] and k not in groups["hold"]},
                              since)}
    yf = {ent["key"]: ent["yf"] for ent in mapped.values()}
    info.update(keys=len(feats), days=len(days), backfill_days_excluded=am.excluded_days(cov)[am.BACKFILL])
    evs = []
    for d in days:
        phase = "확인(등록 후)" if d > PREREG else "탐색(등록 전)"
        for f, label in _MENTION_FEATS:
            for side, picks in _cross_section(feats, d, f, info):
                for k in picks:
                    evs.append({"date": d, "key": k, "yf": yf[k], "group": f"{label} {side} · {phase}"})
    return evs, info


EXPORT_YOY_HI = 20.0          # ⑥ 묶음 경계(%, 고정값 — 학습하지 않는다)


def _mention_market_events(*, market=None) -> tuple[list[dict], dict]:
    """⑦ 언급 역추세 — 전 시장(사용자 2026-12-16 "보유·관심이 아니라 시장 종목 전체로").

    ⑤ 와 같은 가설·피처·문턱(상·하위 10%)을 KG entity 중 **상장사 이름과 정확히 맞는 것 전부**에 건다
    (`alpha_mentions.market_aliases`). 단면도 전 시장에서 자른다. 묶음은 그 종목이 내 유니버스(보유 ∪ 관심)
    안인지 밖인지로 가른다 — ⑤ 의 가설은 **내 유니버스**를 보고 세웠으니, 밖 종목은 그 가설을 만드는 데 안
    쓰인 표본이다(같은 기간이라 시간상 표본 밖은 아니다). 판정은 '유니버스 밖' 묶음으로 한다.
    ⚠️ 상장 목록은 **지금** 것이라 그 사이 상장폐지된 종목은 빠진다(생존 편향). 내 유니버스 표시도 지금
    기준이다(분류 표시일 뿐 신호·단면엔 안 쓴다)."""
    td = am.thesis_dir()
    mp, cp = td / "mentions_daily.csv", td / "coverage.csv"
    info = {"keys": 0, "days": 0, "cross_sections": 0}
    if not (mp.exists() and cp.exists()):
        info["missing"] = "mentions_daily.csv·coverage.csv 없음"
        return [], info
    rows = am.load_mentions(mp)
    tot: dict[str, float] = {}
    for r in rows:
        tot[r["entity"]] = tot.get(r["entity"], 0) + r["docs"]
    al = am.universe_aliases()
    if market is None:
        market, minfo = am.market_aliases()
        info["master"] = minfo
    mapped, dropped = am.build_entity_map(tot, al, am.load_manual(am.workspace()), market=market)
    info["mapped_by"] = {m: sum(1 for v in mapped.values() if v["method"] == m) for m in ("exact", "manual", "market")}
    info["ambiguous"] = sum(1 for _, _, why in dropped if why.startswith("모호"))
    groups, _since = am.universe_groups(al)
    mine = groups["hold"] | groups["watch"]
    cov = am.load_coverage(cp)
    panel, days = am.daily_panel(rows, mapped, cov)
    feats = am.build_features(panel, days)
    yf = {ent["key"]: ent["yf"] for ent in mapped.values()}
    info.update(keys=len(feats), days=len(days), mine=sum(1 for k in feats if k in mine),
                backfill_days_excluded=am.excluded_days(cov)[am.BACKFILL])
    evs = []
    for d in days:
        for f, label in _MENTION_FEATS:
            for side, picks in _cross_section(feats, d, f, info):
                for k in picks:
                    where = "내 유니버스" if k in mine else "유니버스 밖"
                    evs.append({"date": d, "key": k, "yf": yf[k], "group": f"{label} {side} · {where}"})
    return evs, info


def customs_db_path() -> Path:
    import os
    base = os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade"
    return Path(base) / "customs.db"


CUSTOMS_PUB_DAY = 15          # 관세청 확정치 공표 = 익월 15일경(trade/customs.py) — 그날 '알게 됐다' 로 본다(추정 규약)


def _next_month(ym: str) -> tuple[int, int]:
    y, m = int(ym[:4]), int(ym[5:7])
    return (y + 1, 1) if m == 12 else (y, m + 1)


def _prev_ym(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7]) - k
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y:04d}-{m:02d}"


def _customs_ledger(info: dict) -> dict:
    """{mti6: {name, months:{YYYY-MM: 수출 USD}}} — 수출입 대시보드가 쓰는 관세청 확정치 하위품목 시계열
    (`~/.trade/customs.db` mti_series, 읽기 전용)을 캠페인 폴더의 장부에 합쳐 둔다. mti_series 는 스캔마다
    최근 16개월로 갈아 끼워지므로, 장부가 없으면 지난 달들의 사건이 매달 사라진다(표본이 안 쌓인다)."""
    led = _read_ledger()
    p = customs_db_path()
    if not p.exists():
        info["missing"] = f"{p.name} 없음"
        return led
    import sqlite3
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    try:
        rows = con.execute("SELECT mti6, payload_json FROM mti_series").fetchall()
    except sqlite3.Error as exc:
        info["missing"] = f"mti_series 읽기 실패: {exc}"
        rows = []
    finally:
        con.close()
    for mti6, pj in rows:
        try:
            node = json.loads(pj)
        except Exception:                                      # noqa: BLE001
            continue
        cur = led.setdefault(str(mti6), {"name": node.get("name") or str(mti6), "months": {}})
        cur["name"] = node.get("name") or cur["name"]
        for ym, v in (node.get("months") or {}).items():
            if isinstance(v, (int, float)) and v > 0:
                cur["months"][ym] = v                          # 같은 달은 최신 스캔 값(수정 반영)
    if rows:
        _write_ledger(led)
    info["items"] = len(led)
    return led


EXPORT_CONFIRM_FROM = date(2026, 12, 18)   # 품목→상장사 목록은 '지금' 고른 것 — 이 날 전 사건은 탐색(소급), 이후가 확인
BACKFILL_FROM = "2019-01"                  # 기본 백필 시작 월(관세청이 더 앞을 주면 --from 으로 늘린다)
BACKFILL_CALL_BUDGET = 4000                # 한 실행의 API 호출 상한 — 운영 스캔과 같은 키라 하루 한도(10,000)를 남긴다


def _ledger_path() -> Path:
    return root() / "export_yoy" / "customs_mti_months.json"


def _customs_key() -> str:
    """관세청 키. 봇(`~/stock`)의 .env 에 없으면 수출입 체크아웃의 .env 에서 **그 키만** 읽는다(#23)."""
    from bot.env_keys import env_key, remember_secret
    k = env_key("TRADE_DATA_GO_KR_KEY")
    if k:
        return k
    try:
        from dotenv import dotenv_values
        k = ((dotenv_values(Path.home() / "stock-trade" / ".env") or {}).get("TRADE_DATA_GO_KR_KEY") or "").strip()
    except Exception:                                          # noqa: BLE001
        k = ""
    if k:
        remember_secret(k)                                     # 예외 문구·로그에 평문으로 남지 않게(#416)
    return k


def matched_yoy(leaves: dict, hsk: dict, catch_all: str) -> tuple[dict, dict]:
    """leaf 시계열 → ({mti6: {ym: 합계}}, {mti6: {ym: YoY%}}). YoY 는 **그 달과 작년 같은 달에 둘 다 수출이 있는
    HS 세부코드만** 더해 비교한다 — HS 개정으로 코드가 바뀐 달에 한쪽에만 있는 코드가 가짜 급등락을 만들지 않게.
    연계표에 없는 코드(옛 코드)·'기타' 산업은 뺀다(수출입 대시보드 aggregate_by_mti 와 같은 범위)."""
    tot: dict = {}
    num: dict = {}
    den: dict = {}
    for hs, node in leaves.items():
        rec = hsk.get(hs)
        if not rec or not rec[0] or rec[1] == catch_all:
            continue
        mti6 = rec[0]
        ms = {ym: (f.get("exp_dlr") or 0) for ym, f in (node.get("months") or {}).items()}
        for ym, v in ms.items():
            if v <= 0:
                continue
            tot.setdefault(mti6, {})[ym] = tot.get(mti6, {}).get(ym, 0) + v
            pv = ms.get(_prev_ym(ym, 12)) or 0
            if pv > 0:
                num.setdefault(mti6, {})[ym] = num.get(mti6, {}).get(ym, 0) + v
                den.setdefault(mti6, {})[ym] = den.get(mti6, {}).get(ym, 0) + pv
    yoy = {k: {ym: (num[k][ym] / den[k][ym] - 1.0) * 100.0 for ym in num[k]} for k in num}
    return tot, yoy


def backfill_customs(start: str = BACKFILL_FROM, end: str | None = None, *, fetcher=None,
                     budget: int = BACKFILL_CALL_BUDGET, out=None) -> list[str]:
    """⑥ 장부에 관세청 확정치 과거분을 채운다(1회성 — 다시 돌리면 받은 구간은 디스크에서 읽고 남은 것만 묻는다).
    재료 = 수출입 대시보드 스캐너와 같은 함수(`trade.customs_scan.fetch_chapter`, HS 챕터 01~97 × ≤12개월 창).
    대시보드 표(`customs.db`)는 건드리지 않는다. 챕터·창이 하나라도 빠지면 장부에 쓰지 않는다(부분을 굽지 않는다)."""
    import fcntl
    import os
    lock_p = root() / "export_yoy" / ".backfill.lock"
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_p, os.O_RDWR | os.O_CREAT, 0o644)
    try:                                                       # 두 번 띄우면 같은 키로 API 를 두 배 부른다(2026-12-18 VM 실측)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        held = os.read(fd, 32).decode("ascii", "ignore").strip() or "?"
        os.close(fd)
        return [f"❌ 다른 백필이 이미 실행 중(PID {held}) — 끝나기를 기다리거나 그 프로세스를 끈 뒤 다시 실행"]
    try:
        os.ftruncate(fd, 0)
        os.write(fd, str(os.getpid()).encode())
        return _backfill_customs(start, end, fetcher=fetcher, budget=budget, out=out)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)                         # 프로세스가 죽어도 커널이 푼다 — 남은 파일은 무해
        os.close(fd)


def _backfill_customs(start: str, end: str | None, *, fetcher, budget: int, out) -> list[str]:
    import gzip
    from trade import customs, customs_scan as cs, mti_map
    say = out or (lambda m: print(m, file=sys.stderr, flush=True))
    today = datetime.now(KST).date()
    if end is None:
        y, m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        end = f"{y:04d}-{m:02d}"
    key = "" if fetcher else _customs_key()
    if not fetcher and not key:
        return ["❌ TRADE_DATA_GO_KR_KEY 를 못 찾음 — ~/stock/.env 또는 ~/stock-trade/.env 에 있어야 한다(값은 찍지 않는다)"]
    calls = [0]
    http = fetcher or customs._http_get

    def counted(url: str) -> str:
        if calls[0] >= budget:
            raise customs.CustomsAPIError(f"호출 상한 {budget}회 도달 — 내일 같은 명령으로 이어서 받는다")
        calls[0] += 1
        return http(url)
    raw = root() / "export_yoy" / "_customs_raw"
    raw.mkdir(parents=True, exist_ok=True)

    def get(ch: str, s: str, e: str):
        p = raw / f"{ch}_{s}_{e}.json.gz"
        if p.exists():
            try:
                return json.loads(gzip.decompress(p.read_bytes()).decode("utf-8"))
            except Exception:                                  # noqa: BLE001 — 깨진 파일은 다시 받는다
                pass
        rows = cs.fetch_chapter(ch, s, e, key=key or "x", fetcher=counted)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False).encode("utf-8")))
        import os
        os.replace(tmp, p)
        return rows
    wins = cs._split_windows(start.replace("-", ""), end.replace("-", ""), 12)
    first = None
    for s_, e_ in wins:                                        # 관세청이 어디부터 주나 — 85장(전기·전자)으로 잰다
        try:
            if get("85", s_, e_):
                first = (s_, e_)
                break
        except Exception as exc:                               # noqa: BLE001
            return [f"❌ 85장 {s_}~{e_} 조회 실패 — {type(exc).__name__}: {exc}"]
        say(f"  85장 {s_}~{e_}: 0행 — 이 창은 원천에 없다(건너뜀)")
    if first is None:
        return [f"❌ {start}~{end} 전 구간에서 85장이 0행 — 원천이 이 기간을 안 준다"]
    wins = wins[wins.index(first):]
    todo = [(ch, s_, e_) for ch in cs.CHAPTERS for s_, e_ in wins]
    fails: list[str] = []
    empty = 0                                                  # 0행 챕터×창 — 원래 빈 챕터(77장 등)인지 원천이 비워 준 것인지는 못 가른다
    t0 = time.time()
    for n, (ch, s_, e_) in enumerate(todo, 1):
        try:
            empty += not get(ch, s_, e_)
        except Exception as exc:                               # noqa: BLE001
            fails.append(f"{ch}:{s_}~{e_} {type(exc).__name__}: {exc}"[:160])
            if "호출 상한" in str(exc):
                fails.append(f"… 남은 {len(todo) - n}개 창은 이번 실행에서 묻지 않음")
                break
        if n % 50 == 0 or n == len(todo):
            el = time.time() - t0
            say(f"  [관세청 {n}/{len(todo)} · 호출 {calls[0]} · 실패 {len(fails)} · "
                f"남은 약 {el / n * (len(todo) - n) / 60:.0f}분]")
    head = (f"백필 {wins[0][0][:4]}-{wins[0][0][4:]}~{end} · 챕터×창 {len(todo)} · API 호출 {calls[0]}"
            f"(상한 {budget}) · 실패 {len(fails)} · 0행 {empty}")
    if fails:
        return [f"⚠️ {head} — 하나라도 빠지면 장부에 쓰지 않는다. 같은 명령을 다시 돌리면 받은 것은 건너뛴다.",
                *[f"  {f}" for f in fails[:8]]]
    hsk = mti_map.load_mti()
    names = mti_map.mti_names()
    led = _read_ledger()
    n_y = 0
    for ch in cs.CHAPTERS:                                     # 챕터 단위로 읽고 버린다(메모리)
        rows = [r for s_, e_ in wins for r in get(ch, s_, e_)]
        tot, yoy = matched_yoy(cs.build_series(rows), hsk, mti_map.CATCH_ALL)
        for mti6 in set(tot) | set(yoy):
            nd = led.setdefault(mti6, {"name": names.get(mti6, (mti6, ""))[0], "months": {}})
            for ym, v in tot.get(mti6, {}).items():
                nd["months"].setdefault(ym, v)                 # 운영 스캔 값이 있으면 그쪽(더 최신 수정)이 이긴다
            ny = nd.setdefault("yoy", {})
            for ym, v in yoy.get(mti6, {}).items():
                if ym not in ny:
                    ny[ym] = v
                    n_y += 1
    _write_ledger(led)
    return [f"✅ {head} · 품목 {len(led)} · 새 YoY(같은 코드끼리) {n_y}개 달·품목"]


def _read_ledger() -> dict:
    try:
        led = json.loads(_ledger_path().read_text(encoding="utf-8"))
        return led if isinstance(led, dict) else {}
    except Exception:                                          # noqa: BLE001 — 없거나 깨졌으면 새로 쌓는다
        return {}


def _write_ledger(led: dict) -> None:
    import os
    p = _ledger_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(led, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _export_events() -> tuple[list[dict], dict]:
    """⑥ 관세청 품목 수출 YoY → 관련 상장사(월간). 재료 = 수출입 대시보드의 관세청 확정치 하위품목(MTI)
    월 수출과 그 화면의 품목→관련 상장사 큐레이션(`trade.mti_companies.companies_for`) — 둘 다 이미 운영 중.
    사건일 = 그 달 다음 달 15일(관세청 확정 공표 규약 — 실제 공표 시각은 재지 않은 **추정**). 사람이 올린
    시각(옛 나쁜양파 게시 시각)을 쓰지 않는다 — 지난 달 수치를 늦게 올리면 시장이 이미 안 정보로 산다.
    묶음 = 품목 수출 YoY ≥ +20% / 0~+20% / < 0 · 가속(ΔYoY>0)/감속 + 전체. 회사 매출에서 그 품목 비중은 모른다."""
    from bot.krx_code import is_krx_code
    from trade import mti_companies as mc
    info = {"items": 0, "item_months": 0, "no_company": 0, "no_code": 0}
    led = _customs_ledger(info)
    today = datetime.now(KST).date()
    seen: set = set()
    evs: list[dict] = []
    unresolved: set = set()
    for mti6, node in sorted(led.items()):
        cos = mc.companies_for(node.get("name") or "")
        months = node.get("months") or {}
        if not cos:
            info["no_company"] += 1
            continue
        codes = []
        for c in mc.dedup_companies(cos):
            code = mc._krx_code(mc.canon_company(c))
            if code and is_krx_code(code):
                codes.append(code)
            else:
                unresolved.add(c)
        if not codes:
            continue
        given = node.get("yoy") or {}                          # 백필이 같은 코드끼리 잰 YoY — 있으면 그것을 쓴다

        def yoy_of(ym):
            if ym in given:
                return given[ym]
            cur, prev = months.get(ym), months.get(_prev_ym(ym, 12))
            return (cur / prev - 1.0) * 100.0 if cur and prev else None
        for ym in sorted(set(months) | set(given)):
            yoy = yoy_of(ym)
            if yoy is None:
                continue
            yp = yoy_of(_prev_ym(ym, 1))
            dyoy = yoy - yp if yp is not None else None
            y, m = _next_month(ym)
            d = date(y, m, CUSTOMS_PUB_DAY)
            if d > today:
                continue                                       # 공표 규약일 전 — 다음 실행이 넣는다
            info["item_months"] += 1
            gs = ["전체 품목", "품목 수출 YoY ≥ +20%" if yoy >= EXPORT_YOY_HI
                  else "품목 수출 YoY 0 ~ +20%" if yoy >= 0 else "품목 수출 YoY < 0"]
            if dyoy is not None:
                gs.append("가속(ΔYoY > 0)" if dyoy > 0 else "감속(ΔYoY ≤ 0)")
            for code in codes:
                for g in gs:
                    k = (g, code, d)
                    if k in seen:                              # 한 회사가 같은 달 여러 품목에 걸리면 한 번만
                        continue
                    seen.add(k)
                    tag = "확인(이후)" if d >= EXPORT_CONFIRM_FROM else "탐색(과거)"
                    evs.append({"date": d, "key": f"KR:{code}", "yf": am.kr_suffix(f"{code}.KS"),
                                "group": f"{g} · {tag}"})
    info["no_code"] = len(unresolved)
    if unresolved:
        info["no_code_sample"] = sorted(unresolved)[:5]
    return evs, info


SHOCK = 0.05          # 연결사 '큰 움직임' — 시가→다음 시가 ±5%(고정값, 학습하지 않는다)
_REL_GROUPS = (("공급·거래", ("공급", "납품", "고객", "발주", "수주", "계약", "supplier", "supplies", "customer",
                             "supply", "order", "contract")),
               ("경쟁", ("경쟁", "competitor", "compete", "rival")))


def rel_group(rel: str) -> str:
    r = str(rel or "").casefold()
    for g, kws in _REL_GROUPS:
        if any(k in r for k in kws):
            return g
    return "기타 관계"


def kg_path() -> Path:
    import os
    return Path(os.environ.get("THESIS_KG_DB") or Path.home() / "Thesis" / "data" / "kg.db")


def _kg_events() -> tuple[list[dict], dict]:
    """③ KG 관계 전파: thesis KG(읽기 전용)에서 **양 끝이 모두 내 유니버스 종목**인 관계를 뽑고, 한쪽(A)이
    시가→다음 시가 ±5% 움직인 날을 사건으로 다른 쪽(B)의 이후 초과수익을 잰다.

    - A 의 움직임은 A 의 다음 거래일 시가에야 확정 → 그 날짜가 '알게 된 날'(B 진입은 그 **뒤** 거래일).
    - 관계는 그 날까지 KG 에 들어온 것만(엣지 ts 날짜 ≤ 사건일) — 나중에 알게 된 관계로 과거를 재지 않는다.
    - 묶음 = 방향(급등/급락) × 관계 종류(공급·거래/경쟁/기타 — 관계 이름의 낱말로 가른다)."""
    import sqlite3
    db = kg_path()
    info: dict = {"db": str(db)}
    if not db.exists():
        return [], {**info, "reason": "KG DB 없음"}
    al = am.universe_aliases()
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    try:
        names = [r[0] for r in con.execute("SELECT src FROM edges UNION SELECT dst FROM edges")]
        mapped, _ = am.build_entity_map({n: 1.0 for n in names}, al, {})
        pair_first: dict[tuple, tuple] = {}
        rel_count: dict[str, int] = {}
        for src, rel, dst, ts in con.execute("SELECT src, rel, dst, ts FROM edges"):
            a, b = mapped.get(src), mapped.get(dst)
            if not a or not b or a["key"] == b["key"]:
                continue
            g = rel_group(rel)
            rel_count[str(rel)] = rel_count.get(str(rel), 0) + 1
            try:
                d = date.fromisoformat(str(ts)[:10])
            except ValueError:
                continue
            for x, y in ((a, b), (b, a)):                      # 관계는 양방향으로 전파를 본다
                k = (x["yf"], y["yf"], y["key"], g)
                if k not in pair_first or d < pair_first[k][0]:
                    pair_first[k] = (d,)
    finally:
        con.close()
    info.update(entities_mapped=len(mapped), pairs=len(pair_first),
                top_rels=sorted(rel_count.items(), key=lambda kv: -kv[1])[:10])
    if not pair_first:
        return [], {**info, "reason": "양 끝이 모두 유니버스 종목인 관계 없음"}
    a_syms = sorted({k[0] for k in pair_first})
    start = min(v[0] for v in pair_first.values()) - timedelta(days=10)
    bars = am.fetch_open_bars(a_syms, start)
    shocks: dict[str, list[tuple[date, str]]] = {}
    for sym, b in bars.items():
        ds = sorted(b)
        for i in range(len(ds) - 1):
            r = b[ds[i + 1]] / b[ds[i]] - 1.0
            if abs(r) >= SHOCK:
                shocks.setdefault(sym, []).append((ds[i + 1], "급등" if r > 0 else "급락"))
    evs, seen = [], set()
    for (a_sym, b_sym, b_key, g), (known,) in pair_first.items():
        for d, way in shocks.get(a_sym, []):
            k = (b_key, d, way, g)
            if d < known or k in seen:
                continue
            seen.add(k)
            evs.append({"date": d, "key": b_key, "yf": b_sym, "group": f"연결사 {way} · {g}"})
    info["_bars"] = bars
    return evs, info


IR_CTRL_PER_DATE = 20   # ⑧ 대조군: 그날 고르는 'IR 없는 IR 기업' 수(고정값)
IR_QUIET_DAYS = 30      # ⑧ 대조군 조건: 그 종목의 IR 이 그날 포함 직전 30일 안에 없음(과거만 본다 — E1)
IR_SEASON_MONTHS = (2, 3, 5, 8, 11)   # ⑧ 실적 시즌(연간 2·3월 · 분기 5·8·11월, 고정값)


def ir_events_path() -> Path:
    return am.thesis_dir() / "ir_events.csv"


def _ir_events() -> tuple[list[dict], dict]:
    """⑧ IR 이후 주가(사용자 2026-12-20 "IR 한 이후에 주가흐름이 어떤지"): thesis 가 모은 KIND IR자료실 목록
    (`~/Thesis/data/alpha/ir_events.csv` — 집 PC 가 받아 올린다. KIND 는 클라우드 IP 를 403 으로 막는다).
    사건 = 그 IR 이 목록에 올라온 날(≈개최일 · IR 은 공시로 미리 알려진 행사라 그날 '알게 됐다' 고 본다).

    판정 기준선이 '같은 날 이 캠페인 전체 사건 평균'이라 IR 사건만 넣으면 'IR 전체' 는 늘 0 이 된다 — 그래서
    **대조군**을 같이 넣는다: 같은 날, 그날 포함 직전 IR_QUIET_DAYS 일에 IR 이 없고 그 전에 IR 을 한 적이 있는
    (= 그날 이미 'IR 하는 회사'로 알려진) 종목 중 IR_CTRL_PER_DATE 곳(날짜+코드 해시로 고정 추첨). 같은 IR 기업
    모집단이라 시총·업종 쏠림이 IR 묶음과 대조군에 똑같이 실린다.
    ⚠️ 목록은 지금 상장된 회사만 시세가 붙는다(상장폐지 종목 빠짐 — 생존 편향). KIND 회사 id(5자) + '0' 을
    상장코드로 쓴다(보통주) — 시세가 없으면 빠진다."""
    import csv
    import hashlib
    p = ir_events_path()
    info = {"rows": 0, "bad": 0, "ir_events": 0, "controls": 0}
    if not p.exists():
        info["missing"] = f"{p} 없음 — 집 PC 의 KIND 목록 백필 전"
        return [], info
    by_code: dict[str, list[date]] = {}
    seen = set()
    with open(p, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            info["rows"] += 1
            code = str(r.get("code") or "").strip()
            try:
                d = date.fromisoformat(str(r.get("date") or "")[:10])
            except ValueError:
                info["bad"] += 1
                continue
            if len(code) != 6 or (code, d) in seen:           # 첨부 여러 개·재게시 = 사건 하나
                if len(code) != 6:
                    info["bad"] += 1
                continue
            seen.add((code, d))
            by_code.setdefault(code, []).append(d)
    if not by_code:
        return [], info
    for v in by_code.values():
        v.sort()
    yf = {c: am.kr_suffix(f"{c}.KS") for c in by_code}
    first_day = min(v[0] for v in by_code.values())
    evs, by_date = [], {}
    for c, ds in by_code.items():
        for i, d in enumerate(ds):
            by_date.setdefault(d, []).append(c)
            mk = "코스닥" if yf[c].endswith(".KQ") else "코스피"
            season = "실적 시즌" if d.month in IR_SEASON_MONTHS else "비시즌"
            gs = ["IR 전체", f"IR · {mk}", f"IR · {season}"]
            if d >= first_day + timedelta(days=365):            # 목록 첫 1년은 '처음' 인지 알 수 없다
                prev = ds[i - 1] if i else None
                gs.append("IR · 1년 만의 첫 IR" if prev is None or (d - prev).days > 365 else "IR · 1년 안에 또 한 IR")
            for g in gs:
                evs.append({"date": d, "key": f"KR:{c}", "yf": yf[c], "group": g})
            info["ir_events"] += 1
    for d in sorted(by_date):
        lo = d - timedelta(days=IR_QUIET_DAYS)
        cands = []
        for c, ds in by_code.items():
            j = bisect.bisect_right(ds, d)                      # d 까지(포함) 알려진 IR 만 본다
            if j == 0 or ds[j - 1] > lo:
                continue                                       # IR 기업이 아니었거나 최근 30일 안에 IR
            cands.append(c)
        cands.sort(key=lambda c: hashlib.sha1(f"{d.isoformat()}:{c}".encode()).hexdigest())
        for c in cands[:IR_CTRL_PER_DATE]:
            evs.append({"date": d, "key": f"KR:{c}", "yf": yf[c], "group": "대조: 같은 날 IR 없는 IR 기업"})
            info["controls"] += 1
    info["codes"] = len(by_code)
    info["span"] = f"{first_day}~{max(by_date)}"
    return evs, info


CAMPAIGNS: dict[str, dict] = {
    "dart_events": dict(title="① DART 공시 이벤트 스터디",
                        question="공시 종류(🔥 호재/악재/판단, 분류)별로 다음 거래일 시가부터 시장 대비 초과수익이 나는가",
                        events=_dart_events),
    "research_targets": dict(title="② 리서치 목표가 변경",
                             question="같은 증권사의 직전 목표가 대비 상향/하향 리포트가 다음 거래일 시가부터 시장 대비 초과수익을 내는가",
                             events=_research_events),
    "kg_propagation": dict(title="③ KG 관계 전파",
                           question="thesis KG 로 엮인 회사가 ±5% 움직인 뒤 내 종목이 따라가는가(공급·거래/경쟁/기타)",
                           events=_kg_events),
    "inst_persistence": dict(title="④ 기관 순매수 지속성",
                             question="기관 순매수 강도·전환·5일 연속 TOP 10 종목이 다음 거래일 시가부터 시장 대비 초과수익을 내는가(대조군: 순매도 강도 하위 10)",
                             events=_inst_events),
    "mention_contrarian": dict(title="⑤ 언급 역추세(사전등록 2026-12-15)",
                               question="언급 수준·신규 연결 단면 상위 10% 는 시장 대비 음(−), 하위 10% 는 양(+)의 초과수익을 내는가 — '확인(등록 후)' 묶음으로만 판정",
                               events=_mention_events),
    "export_yoy": dict(title="⑥ 관세청 품목 수출 YoY → 관련 상장사(월간)",
                       question="관세청 확정치 품목 수출 YoY(공표 규약일 = 익월 15일) 다음 거래일 시가부터 그 품목 관련 상장사의 초과수익이 YoY·가속 묶음별로 갈리는가",
                       events=_export_events),
    "mention_market": dict(title="⑦ 언급 역추세 — 전 시장",
                           question="⑤ 와 같은 가설(언급 수준·신규 연결 단면 상위 10% 는 음, 하위 10% 는 양)이 내 유니버스 밖 상장사에서도 성립하는가 — '유니버스 밖' 묶음으로 판정",
                           events=_mention_market_events),
    "ir_events": dict(title="⑧ IR(기업설명회) 이후 주가",
                      question="IR 을 한 종목이 다음 거래일 시가부터 같은 날 IR 이 없던 IR 기업(대조군)보다 더 오르는가 — 'IR 전체' 줄로 판정, 시장·실적 시즌·첫 IR 여부로 나눠 본다",
                      events=_ir_events),
    "foreign_flow": dict(title="⑨ 외국인·기관 순매수 강도(KRX 1년)",
                         question="외국인·기관 순매수 강도(순매수대금 ÷ 시총) TOP 10 종목이 다음 거래일 시가부터 같은 날 다른 사건보다 더 오르는가(대조군: 순매도 강도 하위 10, 시총 3구간)",
                         events=_flow_events),
}


# ── 워크스페이스 ───────────────────────────────────────────────────────────────
PRIMARY = {"primary_metric": "mean_excess_net_bp", "extract_key": "mean_excess_net_bp",
           "direction": "maximize", "display_name": "평균 초과수익(bp, 비용 차감)",
           "secondary_metrics": ["t_dates", "n_events", "n_dates", "hit_rate", "flagged", "significant"]}


def _write_manifest(ws: Path, name: str, spec: dict):
    (ws / "adapter").mkdir(parents=True, exist_ok=True)
    m = {"domain_name": name, "domain_description": spec["question"],
         "phase2_framework_description": f"{VERSION} 결정적 이벤트 스터디(bot/alpha_events.py)",
         "phase2_review_file": "review.md", "metric": PRIMARY,
         "experiment": {"required_files": [], "entry_point": "bot/alpha_events.py", "results_dir": "results",
                        "results_file": "metrics.json", "framework_dir": "", "framework_files": []}}
    (ws / "adapter" / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def _verdict(r: dict) -> str:
    if r["flagged"]:
        return f"FLAGGED({r.get('flag_reason') or '표본 부족'})"
    if r["significant"]:
        q = r.get("q_bh")
        return "⭐ 유의" + (" · 다중검정 통과" if q == q and q is not None and q <= FDR_Q else "")
    return "기간 불일치" if r["split_consistent"] is False else "유의 아님"


def _report(name, spec, results, info, n_events, viol, span, *, tests=None, paths=None) -> str:
    tests = tests or {}
    L = [f"# Milestone — {name}", f"_{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST_", "",
         f"- 질문: {spec['question']}",
         f"- 사건 {n_events}건(시세 붙은 것) · 기간 {span} · 원천 {json.dumps(info, ensure_ascii=False)}",
         f"- 측정: 사건일 다음 거래일 시가 진입 → h 거래일 뒤 시가 · 시장 지수 대비 · 비용(왕복) 국내 "
         f"{COST_RT['KR']:.2%} · 미국 {COST_RT['US']:.2%} · t = 날짜 단위, h 일 보유가 이웃 날짜와 겹치는 것을 "
         f"보정(Newey-West, 시차 h−1 · 괄호는 보정 전) · 사건 하나는 ±{CLIP:.0%} 로 자름",
         f"- **판정 기준 = '전체 대비'**: 같은 날 이 캠페인의 **다른** 사건(그 묶음 종목 제외) 평균을 뺀 값 — 다른 사건이 "
         f"없는 날은 판정에서 빠집니다. '유의' = 그 t 의 |t|≥{SIG_T:g} · 판정 날짜≥{MIN_DATES} · 서로 겹치지 않는 "
         f"h 일 구간≥{MIN_DATES} · 전반/후반 같은 부호. '시장 대비' 는 참고(모든 묶음에 같은 치우침이 실릴 수 있다).",
         f"- **다중검정**: 이 캠페인 검정 {tests.get('n_tests', 0)}개 — |t|≥{SIG_T:g} 가 우연히 나올 기대 개수 ≈ "
         f"{tests.get('chance_t3', 0):.2f}개. q = Benjamini-Hochberg(캠페인 안) · q≤{FDR_Q:g} 이면 '다중검정 통과'.",
         f"- **검출 한계** = 지금 표본으로 |t|≥{SIG_T:g} 가 되려면 필요한 '전체 대비' 크기(±bp). 이보다 작은 효과는 "
         f"'유의 아님' 이어도 없다는 뜻이 아니라 아직 모른다는 뜻입니다.",
         f"- **확인(등록 후)** = {CONFIRM_FROM} 뒤에 진입한 사건만의 '전체 대비'(bp · t · 날짜) — 이날까지의 결과로 "
         f"가설을 세웠으니 이 열이 표본 밖 검증입니다.",
         f"- **규모 맞춤** = 같은 날·같은 **시총 5분위**(사건일 이전 마지막 거래일의 KRX 전 종목 시총) 다른 사건 대비 — 국내만. "
         f"'전체 대비' 와 방향이 같으면 소형주 쏠림으로 설명되지 않습니다(판정 조건은 아님).",
         f"- **상장폐지·끊긴 시세**: 야후에 없는 국내 종목은 KRX 일별 시세로 채우고, 시세가 끊긴 종목은 마지막 거래가로 "
         f"청산합니다(정리 가치가 더 낮을 수 있어 여전히 낙관 쪽). 건수는 위 원천의 '보강' 칸.",
         "", "| 묶음 | h | 사건 | 날짜(판정/전체) | 독립 구간 | 시장 대비(bp, 순/총) | 전체 대비(bp) | t(전체 대비, 겹침 보정 · 보정 전) | q | 검출 한계(±bp) | 규모 맞춤(bp · t · 날짜) | 적중 | 전반/후반(전체 대비) | 확인(등록 후) | 잘림 | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (g, h), r in sorted(results.items()):
        if r.get("status") != "ok":
            L.append(f"| {g} | {h} | " + "— | " * 13 + f"{r.get('status')}: {r.get('reason', '')} |")
            continue
        size = (f"{am._fmt(r.get('vs_size_bp'), '{:.1f}')} · t {am._fmt(r.get('t_vs_size'))} · {r.get('n_dates_size')}일"
                + (f" · {size_note(r).split('→ ')[-1]}" if size_note(r) else "")
                if r.get("n_dates_size") else "—")
        conf = (f"{am._fmt(r.get('conf_vs_base_bp'), '{:.1f}')} · t {am._fmt(r.get('conf_t'))} · {r.get('conf_n_dates', 0)}일"
                if r.get("conf_n_dates") else "아직 없음")
        L.append(f"| {g} | {h} | {r['n_events']} | {r['n_dates']}/{r.get('n_dates_all', r['n_dates'])} | "
                 f"{r.get('n_indep', '—')} | {r['mean_excess_net_bp']:.1f}/{r['mean_excess_gross_bp']:.1f} | "
                 f"{am._fmt(r['vs_base_bp'], '{:.1f}')} | {am._fmt(r['t_vs_base'])} ({am._fmt(r.get('t_vs_base_naive'))}) | "
                 f"{am._fmt(r.get('q_bh'))} | {am._fmt(r.get('mde_bp'), '{:.0f}')} | {size} | "
                 f"{am._fmt(r['hit_rate'], '{:.0%}')} | {am._fmt(r['first_half_bp'], '{:.1f}')}/"
                 f"{am._fmt(r['second_half_bp'], '{:.1f}')} | {conf} | {r['clipped']} | {_verdict(r)} |")
    if paths:
        L += ["", "## ⭐ 묶음의 반응 경로 (전체 대비 누적, bp)",
              "| 묶음 | h | " + " | ".join(f"{k}일" for k in PATH_POINTS) + " |",
              "|---|---|" + "---|" * len(PATH_POINTS)]
        for (g, h), pp in sorted(paths.items()):
            L.append(f"| {g} | {h} | " + " | ".join(f"{pp[k]:.0f}" if k in pp else "—" for k in PATH_POINTS) + " |")
    L += ["", "## Critic 재검사", "✅ E1 위반 없음" if not viol else "❌ " + "; ".join(viol), "",
          "## 한계", f"- 묶음을 여럿 동시에 잰다 — 위 '다중검정' 줄의 기대 개수만큼은 우연 ⭐ 가 나올 수 있다.",
          "- 규모 맞춤은 국내만(미국은 과거 시점 시총 원천이 없다) · 업종은 맞추지 않는다.",
          "- 미국 상장폐지 종목은 여전히 빠진다(시세 원천 없음)."]
    return "\n".join(L) + "\n"


def _disk_path() -> Path:
    return root() / "_bars" / "open_bars.json.gz"


def _disk_load() -> dict:
    """{심볼: {start, fetched(KST 날짜), bars: {날짜: 시가}}} — 요청 제한으로 못 받은 종목을 다음 실행이 이어 받는다."""
    import gzip
    try:
        d = json.loads(gzip.decompress(_disk_path().read_bytes()).decode("utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:                                          # noqa: BLE001
        return {}


def _disk_save(d: dict) -> None:
    import gzip
    import os
    p = _disk_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False).encode("utf-8")))
    os.replace(tmp, p)


def _progress(done: int, total: int, got: int, attempt: int) -> None:
    print(f"  [시세{' 재시도' if attempt else ''} {done}/{total} · 받음 {got}]", file=sys.stderr, flush=True)


_FETCHED = "__fetched__"     # run_all 공유 cache 안의 '시세 받은 날' 칸(심볼 키와 겹치지 않는 이름)
STALE_DAYS = 7               # 받은 날보다 이만큼 앞에서 시세가 끝나면 '끊긴 시세'(상장폐지·장기 정지)로 본다


def stale_terminals(bars: dict, fetched_of: dict) -> dict:
    """{심볼: (마지막 거래일, 마지막 시가)} — 시세를 **최근에 받았는데도** 받은 날보다 STALE_DAYS 넘게 앞에서 끝난
    종목. 옛 디스크 시세(예산 밖)는 받은 날 자체가 옛날이라 걸리지 않는다. 지수(^)는 제외. 순수."""
    out = {}
    for sym, b in bars.items():
        if sym.startswith("^") or not b:
            continue
        f = fetched_of.get(sym)
        last = max(b)
        if f and (f - last).days > STALE_DAYS:
            out[sym] = (last, b[last])
    return out


def _krx_fill(evs: list[dict], bars: dict, krx) -> tuple[set, dict]:
    """야후 시세가 **아예 없는** 국내 종목을 KRX 일별 전 종목 시세로 채운다(그날 상장돼 있던 종목 전부 — 상장폐지
    종목도 그때 값이 있다). 묻는 날짜 = 그 사건들의 진입~PATH_H 거래일(벤치 달력). 그 창 안에서 시세가 끊기면
    (마지막 거래일 뒤 받은 표에 그 종목이 없으면) 마지막 **종가**로 끝나는 terminal 을 돌려준다.
    ⚠️ KRX 시세는 수정주가가 아니다 — 창(최대 21거래일) 안의 분할은 ±50% 자르기에 걸린다."""
    want: dict[date, set] = {}
    syms: dict[str, str] = {}
    cals: dict = {}
    for ev in evs:
        code = alpha_krx.kr_code(ev["yf"])
        if not code or bars.get(ev["yf"]):
            continue
        bench = bench_of(ev["yf"])[1]
        cal = cals.setdefault(bench, sorted(bars.get(bench) or {}))
        i = bisect.bisect_right(cal, ev["date"])
        for d in cal[i:i + PATH_H + 1]:
            want.setdefault(d, set()).add(code)
        syms[code] = ev["yf"]
    if not want:
        return set(), {}
    series: dict[str, dict] = {}
    absent_after: dict[str, date] = {}
    for d in sorted(want, reverse=True):          # 최근 날짜부터 — 예산이 모자라면 오래된 사건이 다음 실행으로 밀린다
        tbl = alpha_krx.day_table(root(), d, "ohlcv", krx)
        if not tbl:
            continue
        for code in want[d]:
            v = tbl.get(code)
            if v:
                series.setdefault(code, {})[d] = v
            else:
                absent_after[code] = max(absent_after.get(code, d), d)
    filled, term = set(), {}
    for code, ser in series.items():
        sym = syms[code]
        bars[sym] = {d: v[0] for d, v in ser.items()}
        filled.add(sym)
        last = max(ser)
        if absent_after.get(code) and absent_after[code] > last:
            term[sym] = (last, ser[last][1])
    return filled, term


def _assign_sizes(rows: list[dict], krx) -> set:
    """국내 행에 r['size'] = 사건일(그날 포함) 이전 마지막 거래일의 전 종목 시총 5분위. 붙인 (종목, 진입일) 집합."""
    done = set()
    # 최근 사건부터(2026-12-23 사용자 — 오래된 날짜부터 받아 정작 판정에 쓰는 최근 사건에 값이 가장 늦게 붙었다).
    # 하루 예산(CALL_BUDGET)이 모자라면 오래된 날짜가 다음 실행으로 밀리고, 받은 날은 영구 캐시라 며칠이면 다 찬다.
    for r in sorted(rows, key=lambda x: x["date"], reverse=True):
        code = alpha_krx.kr_code(r.get("yf") or "")
        cal = r.get("_cal")
        if not code or not cal:
            continue
        j = bisect.bisect_right(cal, r["date"]) - 1
        if j < 0:
            continue
        tbl = alpha_krx.day_table(root(), cal[j], "size", krx)
        b = (tbl or {}).get(code)
        if b:
            r["size"] = int(b)
            done.add((r["key"], r["entry"]))
    return done


def size_baseline(rows: list[dict], h: int) -> dict[date, dict]:
    """{날짜: {분위: {종목: 초과수익}}} — 규모 맞춤 기준선(같은 날·같은 시총 분위의 사건). 분위가 없는 행은 뺀다."""
    out: dict[date, dict] = {}
    for r in rows:
        v = _rh(r, h)
        if v is not None and r.get("size"):
            out.setdefault(r["entry"], {}).setdefault(r["size"], {}).setdefault(r["key"], v)
    return out


def run_campaign(name: str, *, fetch=None, cache: dict | None = None, changes: list | None = None,
                 krx=None) -> list[str]:
    """`cache` = {심볼: (시작일, 봉)} — run_all 이 캠페인끼리 넘긴다. 시작일이 이번 요구보다 이르거나 같으면
    다시 묻지 않는다(같은 국내 종목을 ①~⑥ 이 각자 받느라 수십 분이 걸렸다)."""
    spec = CAMPAIGNS[name]
    ws = root() / name
    ws.mkdir(parents=True, exist_ok=True)
    _write_manifest(ws, name, spec)
    evs, info = spec["events"]()
    pre = info.pop("_bars", {}) or {}                          # 사건을 만들며 이미 받은 시세는 다시 묻지 않는다
    if not evs:
        return [f"{name}: 사건 없음 — {info}"]
    start = min(e["date"] for e in evs) - timedelta(days=10)
    syms = sorted({e["yf"] for e in evs} | {bench_of(e["yf"])[1] for e in evs})
    cache = {} if cache is None else cache
    fetched_of = cache.setdefault(_FETCHED, {})                # 심볼 → 시세를 받은 날(끊긴 시세 판정용)
    today_d = datetime.now(KST).date()
    for s, b in pre.items():
        cache[s] = (start, b)
        fetched_of[s] = today_d
    need = [s for s in syms if not (s in cache and cache[s][0] <= start)]
    print(f"{name}: 사건 {len(evs)} · 종목 {len(syms)}(공유 시세 재사용 {len(syms) - len(need)} · 새로 받음 {len(need)})",
          file=sys.stderr, flush=True)
    if need:
        disk = _disk_load()
        today = datetime.now(KST).date().isoformat()
        fresh = [s for s in need if (disk.get(s) or {}).get("fetched") == today
                 and (disk[s].get("start") or "9") <= start.isoformat() and disk[s].get("bars")]
        stale = [s for s in need if s not in fresh]
        # 한 번도 못 받은 것 먼저, 그다음 오래전에 받은 것 — 한 실행은 FETCH_BUDGET 까지만 묻는다
        stale.sort(key=lambda s: (bool((disk.get(s) or {}).get("bars")), (disk.get(s) or {}).get("fetched") or ""))
        ask = stale[:FETCH_BUDGET]
        print(f"  디스크 시세 오늘분 {len(fresh)} · 야후에 물음 {len(ask)} · 예산 밖(옛 디스크 시세 사용) "
              f"{len(stale) - len(ask)}", file=sys.stderr, flush=True)
        got = (fetch or (lambda x, st: am.fetch_open_bars(x, st, progress=_progress)))(ask, start) if ask else {}
        for s in ask:
            if got.get(s):
                # 통째로 갈아 끼운다(2026-12-23) — 조정 시가(auto_adjust)는 배당·분할이 날 때마다 과거값 전체가
                # 다시 계산된다. 옛 봉에 새 봉을 덮어 합치면 그 이음매에 가짜 수익이 생긴다. 이번에 받은 범위보다
                # 앞선 봉은 버리고 `start` 를 이번 시작으로 적는다 — 더 이른 시작이 필요한 캠페인은 다시 묻는다.
                disk[s] = {"start": start.isoformat(), "fetched": today,
                           "bars": {d.isoformat(): v for d, v in got[s].items()}}
        _disk_save(disk)
        for s in need:                                         # 못 받은 심볼도 기록 — 다음 캠페인이 또 묻지 않게
            b = (disk.get(s) or {}).get("bars") or {}
            cache[s] = (start, {date.fromisoformat(d): v for d, v in b.items()})
            try:
                fetched_of[s] = date.fromisoformat((disk.get(s) or {}).get("fetched") or "")
            except ValueError:
                pass
    bars = {s: cache[s][1] for s in syms if cache.get(s) and cache[s][1]}
    krx = krx or alpha_krx.Budget()
    filled, term = _krx_fill(evs, bars, krx)                  # 야후에 없는 국내 종목(대개 상장폐지)을 KRX 시세로
    term.update(stale_terminals({s: b for s, b in bars.items() if s not in filled}, fetched_of))
    rows_terminal_syms = set(term)
    audit: list = []
    rows = event_returns(evs, bars, audit, terminal=term)
    sized = _assign_sizes(rows, krx)
    groups = sorted({e["group"] for e in evs})
    bases = {h: baseline(rows, h) for h in HORIZONS}
    sbases = {h: size_baseline(rows, h) for h in HORIZONS}
    results = {(g, h): summarize([r for r in rows if r["group"] == g], h, bases[h], confirm_from=CONFIRM_FROM,
                                 size_base=sbases[h])
               for g in groups for h in HORIZONS}
    kr_rows = {(r["key"], r["entry"]) for r in rows if alpha_krx.kr_code(r["yf"])}
    info = {**info, "보강": {
        "KRX로 채운 종목": len(filled),
        "마지막 거래가로 청산한 사건": len({(r["key"], r["entry"]) for r in rows if r.get("terminal")}),
        "끊긴 시세 종목": len(rows_terminal_syms),
        "규모 구간 붙은 국내 사건": f"{len(sized)}/{len(kr_rows)}",
        "KRX 조회": krx.calls, "KRX 실패": krx.failed, "KRX 예산 밖": krx.skipped,
        **({"KRX 사유": krx.reason} if krx.reason else {})}}
    ok = [k for k, r in results.items() if r.get("status") == "ok"]
    for k, q in zip(ok, bh_q([results[k]["p_vs_base"] for k in ok])):   # 다중검정(BH) — 캠페인 안의 모든 검정
        results[k]["q_bh"] = q
    tests = {"n_tests": len(ok), "chance_t3": len(ok) * _p_two_sided(SIG_T)}
    paths = {(g, h): path_profile([r for r in rows if r["group"] == g], rows)
             for (g, h), r in results.items() if r.get("significant")}
    viol = critic_checks(audit)
    con = am._db(ws)
    now = time.time()
    keep = {f"{g}__h{h}" for (g, h) in results}
    stale = [n for (n,) in con.execute("SELECT name FROM experiments").fetchall() if n not in keep]
    if stale:                                                  # 원천·묶음이 바뀐 옛 줄이 화면에 남지 않게(⑥ 2026-12-18 교체)
        con.executemany("DELETE FROM experiments WHERE name=?", [(n,) for n in stale])
    for (g, h), r in results.items():
        nm = f"{g}__h{h}"
        con.execute(
            "INSERT INTO experiments (name, description, hypothesis, status, config_json, results_json,"
            " created_at, updated_at, finished_at) VALUES (?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(name) DO UPDATE SET status=excluded.status, results_json=excluded.results_json,"
            " updated_at=excluded.updated_at, finished_at=excluded.finished_at",
            (nm, f"{g} 사건 → {h}거래일 시장 대비 초과수익(순)", spec["question"],
             "done" if r.get("status") == "ok" else "analyzed",
             json.dumps({"group": g, "h": h, "cost_rt": COST_RT}, ensure_ascii=False),
             json.dumps({k: am._clean(v) for k, v in r.items()}, ensure_ascii=False), now, now, now))
    con.commit()
    con.close()
    span = f"{min(r['entry'] for r in rows)}~{max(r['entry'] for r in rows)}" if rows else "—"
    n_rows = len({(r['key'], r['entry']) for r in rows})
    ms_end = max(e["date"] for e in evs).isoformat()
    am._milestone_path(ws, ms_end).write_text(_report(name, spec, results, info, n_rows, viol, span,
                                                       tests=tests, paths=paths), encoding="utf-8")
    sig = [f"{g} h{h}" for (g, h), r in results.items() if r.get("significant")]
    sig_lines = playbook_lines(results)
    (ws / "playbook.md").write_text(
        f"# Playbook — {name}\n_{VERSION}_\n\n## 질문\n{spec['question']}\n\n## 현재 판정\n"
        + ("\n".join(sig_lines) if sig_lines else "- 유의한 묶음 없음(|t|≥3·날짜≥30·기간 일관)") + "\n",
        encoding="utf-8")
    diff = _sig_diff(ws, {_sig_key(g, h, r): _sig_line(g, h, r) for (g, h), r in results.items()
                          if r.get("significant")})
    if diff and changes is not None:
        changes.append((name, diff))
    return [f"{name}: 사건 {len(evs)}(시세 붙음 {len(rows)}) · 묶음 {len(groups)} · 유의 {len(sig)} · "
            f"Critic {'✅' if not viol else f'❌ {len(viol)}'} · 종목 시세 못 받음 "
            f"{len({e['yf'] for e in evs} - set(bars))}"]


def _sig_line(g: str, h: int, r: dict) -> str:
    """⭐ 한 줄 — 방향(전체 대비 bp 의 부호)·확신(겹침 보정 t)·표본(날짜)을 같은 줄에. 묶음 이름만 적으면 오르는지
    내리는지를 마일스톤 표를 열어야 알 수 있었다(사용자 2026-12-17)."""
    bp, t = r.get("vs_base_bp"), r.get("t_vs_base")
    arrow = "▲" if (bp or 0) > 0 else "▼"
    q = r.get("q_bh")
    return (f"- ⭐ {g} h{h} {arrow} 전체 대비 {bp:+.0f}bp · t {t:+.2f} · 날짜 {r.get('n_dates')}"
            f" · 사건 {r.get('n_events')}" + (f" · q {q:.2f}" if q == q and q is not None else ""))


SIZE_MIN_DATES = 30          # 규모 맞춤 판정에 필요한 날짜 수(판정 게이트와 같은 문턱)


def size_note(r: dict) -> str:
    """규모 맞춤이 '전체 대비' 결과를 어떻게 바꾸나 — 한 줄 판정(2026-12-23 사용자 "3번도 해주고"). 순수.

    규모 맞춤 = 같은 날·같은 시총 5분위 다른 사건 대비. 판정은 숫자가 말하는 만큼만 한다:
      · 날짜 < 30            → 판정 보류(값만 보인다)
      · 같은 방향 · |t| ≥ 2  → 규모로 설명되지 않음(소형주 쏠림 때문이 아니다)
      · 반대 방향 또는 |t|<1 → 규모 쏠림 의심(같은 규모끼리 비교하면 차이가 사라지거나 뒤집힌다)
      · 그 사이              → 규모 맞춤에선 약해짐
    국내 사건에만 값이 있다 — 값이 없으면 빈 문자열."""
    n = r.get("n_dates_size") or 0
    sb, st, bp = r.get("vs_size_bp"), r.get("t_vs_size"), r.get("vs_base_bp")
    if not n or sb is None or sb != sb:
        return ""
    t = st if st is not None and st == st else 0.0
    head = f"규모 맞춤 {sb:+.0f}bp · t {t:+.2f} · {n}일"
    if n < SIZE_MIN_DATES:
        return f"{head} → 판정 보류(날짜 {SIZE_MIN_DATES} 미만)"
    same = (bp or 0) * sb > 0
    if same and abs(t) >= 2:
        return f"{head} → 규모로 설명되지 않음"
    if not same or abs(t) < 1:
        return f"{head} → 규모 쏠림 의심"
    return f"{head} → 규모 맞춤에선 약해짐"


def playbook_lines(results: dict) -> list[str]:
    """playbook '현재 판정' 줄들(순수) — ⭐ 를 |t| 큰 순으로, 국내 값이 있으면 그 아래 `↳ 규모 맞춤 …` 한 줄.
    ⭐ 줄 자체는 바꾸지 않는다(thesis 가 그 줄 끝의 ` · q` 를 읽는다)."""
    out: list[str] = []
    for (g, h), r in sorted(results.items(), key=lambda kv: -abs(kv[1].get("t_vs_base") or 0)):
        if r.get("significant"):
            out.append(_sig_line(g, h, r))
            note = size_note(r)
            if note:
                out.append(f"  ↳ {note}")
    return out


def _sig_key(g: str, h: int, r: dict) -> str:
    """⭐ 의 정체성 = 묶음·기간·방향(값이 매일 조금씩 바뀌는 것은 변화로 치지 않는다)."""
    return f"{g} h{h} {'▲' if (r.get('vs_base_bp') or 0) > 0 else '▼'}"


def _sig_diff(ws: Path, now: dict[str, str]) -> dict | None:
    """직전 실행의 ⭐ 목록과 비교해 생긴 것·사라진 것. 처음(상태 파일 없음)은 기록만 하고 알리지 않는다(#9 seed).
    상태 파일을 못 쓰면 None(다음 실행이 같은 변화를 다시 알린다 — 조용히 잃는 것보다 낫다)."""
    p = ws / "_sig_state.json"
    try:
        prev = json.loads(p.read_text(encoding="utf-8"))
        prev = prev if isinstance(prev, dict) else None
    except Exception:                                          # noqa: BLE001
        prev = None
    try:
        p.write_text(json.dumps(now, ensure_ascii=False), encoding="utf-8")
    except OSError:
        return None
    if prev is None:
        # 처음 도는 캠페인(⑨ 처럼 새로 붙은 것)의 첫 ⭐ 는 **알린다**(2026-12-23 — '첫 유의 판정 알림'). 옛 판은
        # 처음이면 무조건 침묵해 새 캠페인이 첫 실행에서 낸 ⭐ 를 영영 안 알렸다. 기존 캠페인은 상태 파일이 이미
        # 있어 이 갈래를 안 탄다(재알림 폭주 없음) — 그리고 ⭐ 가 없으면 여전히 조용히 기록만.
        return {"added": [now[k] for k in sorted(now)], "removed": [], "first": True} if now else None
    added = [now[k] for k in sorted(now) if k not in prev]
    removed = [prev[k] for k in sorted(prev) if k not in now]
    return {"added": added, "removed": removed} if added or removed else None


def changes_text(changes: list) -> str:
    """⭐ 변화 → 텔레그램 HTML 본문(인사이트 기록 후보). 변화가 없으면 빈 문자열. 순수."""
    import html as _h
    if not changes:
        return ""
    lines = []
    for name, d in changes:
        lines.append(f"\n<b>{_h.escape(name)}</b>" + (" — 첫 판정" if d.get("first") else ""))
        lines += ["＋ " + _h.escape(x[2:]) for x in d.get("added", [])]
        lines += ["－ (사라짐) " + _h.escape(x[2:]) for x in d.get("removed", [])]
    out = ["🧪 <b>Alpha-lab ⭐ 변화</b> — insights.md 기록 후보입니다(판정 규칙은 마일스톤 참고)."]
    size = len(out[0])
    for i, ln in enumerate(lines):          # 줄 단위로만 자른다 — 글자로 자르면 태그·엔티티가 깨져 텔레그램이 거부한다
        if size + len(ln) + 1 > 3800:
            out.append(f"\n… 외 {len(lines) - i}줄 생략 — 캠페인별 playbook.md 를 보십시오.")
            break
        out.append(ln)
        size += len(ln) + 1
    return "\n".join(out)


_CAT_NOTE_CACHE: dict = {}


def category_notes(results: dict[str, dict]) -> dict[str, dict]:
    """① `dart_events` 결과(experiments 이름 → results) → {DART 분류: 가장 확신 큰 ⭐ 행}. ⭐(유의)만 싣는다 —
    FLAGGED·유의 아님은 카드에 숫자를 달 근거가 아니다. 순수."""
    best: dict[str, dict] = {}
    for name, r in results.items():
        if not (isinstance(r, dict) and r.get("significant")) or not name.startswith("분류:") or "__h" not in name:
            continue
        g, h = name.rsplit("__h", 1)
        cat = g[len("분류:"):]
        t = r.get("t_vs_base")
        if not isinstance(t, (int, float)) or t != t:
            continue
        if cat not in best or abs(t) > abs(best[cat]["t_vs_base"]):
            best[cat] = {**r, "h": int(h)}
    return best


def category_note_text(r: dict) -> str:
    """카드 한 줄 — 무엇을 비교했고(전체 대비) 얼마나 확실한지(t·날짜). 순수."""
    q = r.get("q_bh")
    return (f"📊 과거 통계 · 이 분류 공시 뒤 {r['h']}거래일 전체 대비 {r['vs_base_bp'] / 100:+.1f}% · "
            f"t {r['t_vs_base']:+.1f} · 날짜 {r.get('n_dates')}" + (f" · q {q:.2f}" if isinstance(q, (int, float)) and q == q else ""))


def dart_category_notes() -> dict[str, str]:
    """대시보드 DART 카드용 {분류: 한 줄} — `~/alpha_campaigns/dart_events/experiments.db` 를 읽기만 한다(파일 mtime 으로
    캐시 — 렌더가 1분마다 돈다). 없거나 못 읽으면 빈 dict(카드는 그대로)."""
    p = root() / "dart_events" / "experiments.db"
    try:
        mt = p.stat().st_mtime
    except OSError:
        return {}
    if _CAT_NOTE_CACHE.get("mt") == mt:
        return _CAT_NOTE_CACHE["notes"]
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT name, results_json FROM experiments").fetchall()
        finally:
            con.close()
        res = {}
        for n, j in rows:
            try:
                res[n] = json.loads(j or "{}")
            except ValueError:
                continue
        notes = {c: category_note_text(r) for c, r in category_notes(res).items()}
    except Exception:                                          # noqa: BLE001
        return {}
    _CAT_NOTE_CACHE.update(mt=mt, notes=notes)
    return notes


RUN_STATE = "_run_state.json"
RUN_MAX_ATTEMPTS = 3         # 같은 날 다시 시작하는 상한(재시작이 반복돼도 하루 한 시간짜리 실행이 무한히 겹치지 않게)


def run_state_path() -> Path:
    return root() / RUN_STATE


def load_run_state() -> dict:
    """정기 실행 기록 {date, status(started|done), version, attempts}. 못 읽으면 빈 dict(안 던진다)."""
    try:
        d = json.loads(run_state_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:                                          # noqa: BLE001
        return {}


def save_run_state(state: dict) -> None:
    try:
        p = run_state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("alpha_events: 실행 기록 저장 실패 — %s (재시작 시 같은 날 다시 돌 수 있음)", exc)


RUN_ANCHOR = date(2027, 1, 4)     # 월요일 — 여기서부터 이틀에 한 번(사용자 2026-12-30, 그 전엔 매일 07시 이후)
RUN_EVERY_DAYS = 2
RUN_HOUR = 13                     # KST


def is_run_day(d: date) -> bool:
    """정기 실행 날인가 — 월요일(RUN_ANCHOR)부터 이틀 간격. 그 전 날짜는 쉰다. 순수."""
    n = (d - RUN_ANCHOR).days
    return n >= 0 and n % RUN_EVERY_DAYS == 0


def secs_to_wake(now: datetime) -> float:
    """다음에 깨어날 때까지(초) — 한 시간, 그 안에 13:00 이 있으면 13:00 까지. 순수."""
    at = now.replace(hour=RUN_HOUR, minute=0, second=0, microsecond=0)
    left = (at - now).total_seconds()
    return min(3600.0, left + 1) if left > 0 else 3600.0


def should_run_today(state: dict, today: str, version: str = VERSION,
                     max_attempts: int = RUN_MAX_ATTEMPTS) -> tuple[bool, str]:
    """오늘 정기 실행을 (다시) 시작할까 — (할지, 사유). 순수.

    2026-12-23 실측: '오늘 돌았음' 이 메모리에만 있어 배포로 봇이 재시작될 때마다 그날 실행이 처음부터 다시
    돌았고(11:12 v7 재실행), 다음 배포가 그걸 중간에 끊었다. 그래서 기록을 디스크에 둔다:
      · 오늘 기록 없음                      → 실행
      · 오늘 끝남(done) · 같은 엔진 판       → 건너뜀
      · 오늘 끝남 · 엔진 판이 바뀜(배포)     → 다시 실행(새 판 결과를 그날 보게) — 시도 상한 안에서
      · 시작만 하고 안 끝남(재시작에 끊김)   → 다시 실행 — 시도 상한 안에서
    상한을 넘으면 건너뛴다(예외로 매번 죽는 실행이 재시작마다 야후·KRX 를 두드리지 않게)."""
    if state.get("date") != today:
        return True, "오늘 첫 실행"
    n = int(state.get("attempts") or 0)
    if state.get("status") == "done" and state.get("version") == version:
        return False, "오늘 이미 끝남"
    if n >= max_attempts:
        return False, f"오늘 {n}번 시작해 상한({max_attempts}) — 내일 다시"
    if state.get("status") == "done":
        return True, "엔진 판이 바뀌어 다시 실행"
    return True, "지난 실행이 끝나지 않음(재시작에 끊김) — 다시 실행"


def run_all(*, changes: list | None = None) -> list[str]:
    """캠페인을 차례로 돈다. 캠페인 하나가 끝날 때마다 진행 한 줄을 로그에 남긴다(2026-12-23 — 한 시간 넘게 도는데
    끝에 요약 한 줄뿐이라 '도는 중' 과 '멈춤' · '실패' 를 가를 수 없었다, #103). 그 줄 = 순번/전체 · 결과 · 걸린 시간 ·
    KRX 누적 조회."""
    out, cache, krx = [], {}, alpha_krx.Budget()               # KRX 예산·표는 캠페인끼리 나눠 쓴다
    names = list(CAMPAIGNS)
    t0 = time.monotonic()
    log.info("alpha_events: 시작 — 캠페인 %d개 (%s)", len(names), VERSION.split(" (")[0])
    for i, name in enumerate(names, 1):
        t1 = time.monotonic()
        try:
            got = run_campaign(name, cache=cache, changes=changes, krx=krx)
        except Exception as exc:                               # noqa: BLE001
            got = [f"{name}: ❌ {type(exc).__name__}: {exc}"]
            log.exception("alpha_events: %s 실패", name)
        out += got
        log.info("alpha_events: 진행 %d/%d · %s · %.0f초 (누적 %.0f분) · KRX 조회 %d",
                 i, len(names), " / ".join(got) or name, time.monotonic() - t1,
                 (time.monotonic() - t0) / 60, krx.calls)
    return out


def check() -> list[str]:
    L = [f"{VERSION} · python {sys.executable} · {root()}"]
    for name in CAMPAIGNS:
        ws = root() / name
        ms = sorted((ws / "output").glob("04_milestone_*.md")) if (ws / "output").is_dir() else []
        L.append(f"  {name}: " + (f"마일스톤 {len(ms)}개 (최신 {ms[-1].name})" if ms else "아직 실행 전"))
    return L


if __name__ == "__main__":
    try:                                                       # CLI 는 봇과 달리 .env 를 안 읽는다(#23) — KRX 로그인용
        from dotenv import load_dotenv
        load_dotenv(Path.home() / "stock" / ".env")
    except Exception:                                          # noqa: BLE001
        pass
    a = sys.argv[1:]
    if a[:1] == ["backfill-customs"]:
        print(VERSION)
        print("\n".join(backfill_customs(a[1]) if len(a) > 1 else backfill_customs()))
    elif a[:1] == ["run"]:
        print(VERSION)
        print("\n".join(run_campaign(a[1]) if len(a) > 1 else run_all()))
    else:
        print("\n".join(check()))
