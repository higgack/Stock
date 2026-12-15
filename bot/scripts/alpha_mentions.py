"""Alpha-lab 캠페인: "언급 급증이 이후 수익률을 앞서는가" (사용자 2026-12-15).

입력(읽기만 — 수정·삭제·이동 금지): thesis 봇이 매시간 만드는
  ~/Thesis/data/alpha/mentions_daily.csv  (date, entity, docs, late_docs, edges, new_links, first_seen)
  ~/Thesis/data/alpha/coverage.csv        (date, ingested, kg_docs, late_docs, flag)
  ~/Thesis/data/alpha/checks.json         (thesis 쪽 데이터 검증 결과)
출력(워크스페이스 ~/alpha_mentions — thesis 대시보드가 이 이름·위치 그대로 읽는다):
  experiments.db             MSML alpha-lab 과 같은 `experiments` 표(같은 열)
  adapter/manifest.json      metric(primary_metric·extract_key·direction·display_name)
  playbook.md                누적 교훈
  output/04_milestone_NNN.md 마일스톤 보고
  mapping/                   entity → 종목 매핑(내 유니버스만)

⚠️ MSML 의 `run.py`(LLM 이 셸 명령을 스스로 실행하는 자율 에이전트)를 운영 VM 에서 돌리지 않는다 —
같은 파일 배치를 쓰는 **결정적 러너**다. 실험은 미리 적은 가설 목록이고 결과만 기록한다.

개인 데이터: 유니버스는 관심종목 ∪ 보유 종목이다. 매핑·결과는 VM 의 워크스페이스에만 쓰고
레포(공개)에는 남기지 않는다.

Critic 체크리스트(코드가 단언으로 강제한다 — `critic_checks`):
  C1 t일 신호 → t+1 거래일 **시가** 진입(한국·미국 모두). t일 수익률 예측 금지.
  C2 coverage flag 가 gap·low 인 날은 0 이 아니라 결측(NaN). before 인 날은 제외.
  C3 정규화·임계값은 학습 구간 데이터로만 fit(walk-forward).
  C4 기간을 나눠도(전반/후반, 한국/미국) 부호가 유지되는지 보고.
  C5 신호 피처는 t 이하 데이터로만(롤링은 과거 창). C6 거래비용 차감 후 보고.
  C7 표본이 작으면(실효 n < 30) FLAGGED — 근거로 쓰지 않는다.

사용:
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_mentions map      # 유니버스 별칭표(입력 없어도 됨)
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_mentions design   # 워크스페이스 뼈대 + 실험 설계 기록
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_mentions run      # 입력이 있으면 실행
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_mentions check    # 읽기 전용 상태
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VERSION = "alpha_mentions v1 (2026-12-15)"
KST = timezone(timedelta(hours=9))

# 왕복 거래비용(진입+청산) — 국내: 매도 거래세 0.18%(2026 코스피·코스닥 기준 가정)+수수료·슬리피지,
# 미국: 수수료·슬리피지. 가정값이라 보고서에 그대로 적는다.
COST_RT = {"KR": 0.0030, "US": 0.0010}
HORIZONS = (1, 5, 20)
MIN_TRAIN_DAYS = 60           # 첫 학습 구간 최소 거래일
EFF_N_MIN = 30

PRIMARY = {
    "primary_metric": "oos_sharpe_net",
    "extract_key": "oos_sharpe_net",
    "direction": "maximize",
    "display_name": "OOS 샤프(비용 차감, 연율)",
    "secondary_metrics": ["oos_mean_excess_net_bp", "ic_mean", "ic_t", "hit_rate",
                          "eff_n", "flagged", "split_consistent"],
}

# 미리 적은 실험(가설). feature 는 build_features 의 열 이름.
EXPERIMENTS = [
    dict(name="surge7_28_h1", feature="surge", h=1,
         hypothesis="7일/28일 평균 비율(급증)이 큰 종목이 다음 1거래일 시가→시가 초과수익이 높다"),
    dict(name="surge7_28_h5", feature="surge", h=5,
         hypothesis="같은 급증 신호가 5거래일 초과수익을 앞선다"),
    dict(name="surge7_28_h20", feature="surge", h=20,
         hypothesis="같은 급증 신호가 20거래일 초과수익을 앞선다"),
    dict(name="level_log_h5", feature="level", h=5,
         hypothesis="급증이 아니라 언급량 수준(log1p 7일 합) 자체가 5거래일 초과수익을 앞선다"),
    dict(name="newlinks7_h5", feature="newlinks", h=5,
         hypothesis="처음 보는 상대와 엮인 횟수(7일 합)가 5거래일 초과수익을 앞선다"),
    dict(name="fresh_h5", feature="fresh", h=5,
         hypothesis="처음 등장 이후 경과일이 짧을수록(신규 화제) 5거래일 초과수익이 높다"),
    dict(name="surge_raw_docs_h5", feature="surge_raw", h=5,
         hypothesis="대조군: late_docs 를 빼지 않은 docs 급증 — 늦게 읽은 옛 문서가 신호를 흐리는지 본다"),
]


def workspace(arg: str | None = None) -> Path:
    return Path(arg).expanduser() if arg else Path.home() / "alpha_mentions"


def thesis_dir() -> Path:
    return Path(os.environ.get("ALPHA_MENTIONS_INPUT") or Path.home() / "Thesis" / "data" / "alpha")


# ── 1. 매핑 ────────────────────────────────────────────────────────────────────
_SUFFIX_RE = re.compile(
    r"(\(주\)|㈜|주식회사|\binc\b\.?|\bcorp(oration)?\b\.?|\bco\b\.?|\bltd\b\.?|\bplc\b|\bn\.?v\b\.?"
    r"|\bs\.?a\b\.?|\bag\b|\bcompany\b|\bclass [ab]\b|\bads?\b|\badr\b)", re.I)


def norm(name: str) -> str:
    """이름 정규화 — 대소문자·공백·법인 꼬리·기호를 걷는다. 그 밖의 추측(유사도)은 하지 않는다."""
    s = str(name or "").casefold()
    s = _SUFFIX_RE.sub(" ", s)
    s = re.sub(r"[\s\.\,\-\_\'\"&·/()]+", "", s)
    return s


def universe_aliases() -> list[dict]:
    """내 유니버스(보유 ∪ 관심종목)의 종목별 별칭. 행 = {key, market, ticker, yf, alias, src}."""
    rows: list[dict] = []
    seen_keys: dict[str, dict] = {}
    try:
        from bot.holdings_news import universe, yahoo_symbol
        stocks, _ = universe()
    except Exception:                                          # noqa: BLE001
        stocks, yahoo_symbol = [], None
    for s in stocks:
        if s["market"] not in COST_RT:
            continue
        ent = {"key": s["key"], "market": s["market"], "ticker": s["ticker"],
               "yf": yahoo_symbol(s) if yahoo_symbol else s["ticker"]}
        seen_keys[s["key"]] = ent
        rows.append({**ent, "alias": s.get("name") or "", "src": "holding"})
    try:
        from bot.market_favorites import _load
        favs = _load()
    except Exception:                                          # noqa: BLE001
        favs = []
    for f in favs:
        tk = str(f.get("ticker") or "").strip().upper()
        if not tk:
            continue
        if tk.endswith((".KS", ".KQ")):
            mk, code, yf = "KR", tk.split(".")[0], tk
        elif "." not in tk:
            mk, code, yf = "US", tk, tk.replace(".", "-")
        else:
            continue                                            # 그 밖 시장은 거래비용 가정이 없어 제외
        key = f"{mk}:{code}"
        ent = seen_keys.setdefault(key, {"key": key, "market": mk, "ticker": code, "yf": yf})
        for a, src in ((f.get("name"), "fav_name"), (f.get("name_kr"), "fav_name_kr")):
            if a:
                rows.append({**ent, "alias": str(a), "src": src})
        if mk == "US" and len(code) >= 3:
            rows.append({**ent, "alias": code, "src": "ticker"})
    return [r for r in rows if norm(r["alias"])]


def load_manual(ws: Path) -> dict[str, str]:
    """사용자가 손으로 고친 별칭(mapping/manual_aliases.csv: entity,key). key 가 비면 '버림'."""
    p = ws / "mapping" / "manual_aliases.csv"
    out: dict[str, str] = {}
    if p.exists():
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("entity"):
                    out[norm(r["entity"])] = (r.get("key") or "").strip()
    return out


def build_entity_map(entities: dict[str, float], aliases: list[dict], manual: dict[str, str]):
    """entity → 종목. 정규화한 이름이 **정확히** 같을 때만. 둘 이상이면 모호 → 버림(사유 기록).

    entities = {entity: 총 docs}. 반환 (mapped: {entity: ent}, dropped: [(entity, docs, 사유)])."""
    by_alias: dict[str, dict[str, dict]] = {}
    keyinfo: dict[str, dict] = {}
    for a in aliases:
        info = {k: a[k] for k in ("key", "market", "ticker", "yf")}
        keyinfo[a["key"]] = info
        by_alias.setdefault(norm(a["alias"]), {})[a["key"]] = info
    mapped, dropped = {}, []
    for e, n in sorted(entities.items(), key=lambda kv: -kv[1]):
        ne = norm(e)
        if ne in manual:
            k = manual[ne]
            if k and k in keyinfo:
                mapped[e] = {**keyinfo[k], "method": "manual"}
            else:
                dropped.append((e, n, "manual: 버림" if not k else f"manual: 유니버스에 없는 {k}"))
            continue
        hits = by_alias.get(ne) or {}
        if len(hits) == 1:
            mapped[e] = {**next(iter(hits.values())), "method": "exact"}
        elif len(hits) > 1:
            dropped.append((e, n, "모호: " + "|".join(sorted(hits))))
        else:
            dropped.append((e, n, "유니버스 밖"))
    return mapped, dropped


# ── 2. 입력 · 피처 ──────────────────────────────────────────────────────────────
def _d(s: str) -> date:
    return date.fromisoformat(str(s).strip()[:10])


def load_coverage(p: Path) -> dict[date, str]:
    out = {}
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            out[_d(r["date"])] = str(r.get("flag") or "").strip().lower()
    return out


def load_mentions(p: Path) -> list[dict]:
    rows = []
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            def num(k):
                try:
                    return float(r.get(k) or 0)
                except ValueError:
                    return 0.0
            rows.append({"date": _d(r["date"]), "entity": r["entity"], "docs": num("docs"),
                         "late_docs": num("late_docs"), "new_links": num("new_links"),
                         "first_seen": _d(r["first_seen"]) if r.get("first_seen") else None})
    return rows


def daily_panel(rows, mapped, coverage):
    """{key: {date: {sig, raw, new_links, first_seen}}} — 같은 종목의 별칭 여러 개는 **max**(문서 합집합의
    하한 — 한 문서가 두 별칭에 걸리면 합은 중복 계산이다). 날짜축 = coverage 의 비-before 날짜.
    gap/low 날은 NaN(C2) — 0 으로 채우지 않는다. 그 밖 날에 행이 없으면 0(그날 언급 없음)."""
    days = sorted(d for d, fl in coverage.items() if fl != "before")
    bad = {d for d, fl in coverage.items() if fl in ("gap", "low")}
    acc: dict[str, dict[date, dict]] = {}
    for r in rows:
        ent = mapped.get(r["entity"])
        if not ent or r["date"] not in coverage or coverage[r["date"]] == "before":
            continue
        slot = acc.setdefault(ent["key"], {}).setdefault(r["date"], {"sig": 0.0, "raw": 0.0, "nl": 0.0, "fs": None})
        slot["sig"] = max(slot["sig"], r["docs"] - r["late_docs"])
        slot["raw"] = max(slot["raw"], r["docs"])
        slot["nl"] = max(slot["nl"], r["new_links"])
        if r["first_seen"] and (slot["fs"] is None or r["first_seen"] < slot["fs"]):
            slot["fs"] = r["first_seen"]
    panel = {}
    for k, by in acc.items():
        fs = min((v["fs"] for v in by.values() if v["fs"]), default=None)
        series = {}
        for d in days:
            if d in bad:
                series[d] = {"sig": math.nan, "raw": math.nan, "nl": math.nan, "fs": fs}
            else:
                v = by.get(d) or {"sig": 0.0, "raw": 0.0, "nl": 0.0}
                series[d] = {"sig": v["sig"], "raw": v["raw"], "nl": v["nl"], "fs": fs}
        panel[k] = series
    return panel, days


def _mean(xs):
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else math.nan


def build_features(panel, days):
    """{key: {date: {surge, surge_raw, level, newlinks, fresh}}} — t 의 피처는 t 이하 창만 본다(C5).
    창의 절반 넘게 결측이면 NaN."""
    out = {}
    idx = {d: i for i, d in enumerate(days)}
    for k, ser in panel.items():
        sig = [ser[d]["sig"] for d in days]
        raw = [ser[d]["raw"] for d in days]
        nl = [ser[d]["nl"] for d in days]
        feats = {}
        for d in days:
            i = idx[d]

            def win(xs, n):
                w = xs[max(0, i - n + 1): i + 1]
                return w if len(w) == n and sum(1 for x in w if not math.isnan(x)) * 2 > n else None
            s7, s28, r7, r28, n7 = win(sig, 7), win(sig, 28), win(raw, 7), win(raw, 28), win(nl, 7)
            fs = ser[d]["fs"]
            feats[d] = {
                "surge": (_mean(s7) + 1) / (_mean(s28) + 1) if s7 and s28 else math.nan,
                "surge_raw": (_mean(r7) + 1) / (_mean(r28) + 1) if r7 and r28 else math.nan,
                "level": math.log1p(7 * _mean(s7)) if s7 else math.nan,
                "newlinks": 7 * _mean(n7) if n7 else math.nan,
                # 경과일이 짧을수록 크게 — 부호를 뒤집어 '클수록 신선'
                "fresh": -float((d - fs).days) if fs and fs <= d else math.nan,
            }
        out[k] = feats
    return out


# ── 3. 수익률 · 검증 ────────────────────────────────────────────────────────────
def entry_exit(bars: dict[date, float], d: date, h: int):
    """t=d 신호 → 진입 = d **다음** 거래일 시가, 청산 = 그로부터 h 거래일 뒤 시가(C1).
    반환 (진입일, 수익률) 또는 None."""
    ds = sorted(x for x in bars if x > d)
    if len(ds) <= h:
        return None
    e, x = ds[0], ds[h]
    po, px = bars[e], bars[x]
    if not po or not px or po <= 0:
        return None
    return e, px / po - 1.0


def _rank(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    if len(a) < 3:
        return math.nan
    ra, rb = _rank(a), _rank(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else math.nan


def _quantile(xs, q):
    s = sorted(xs)
    if not s:
        return math.nan
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def walk_forward(features, bars_by_key, market_of, days, feat, h, *, step_months=1, audit=None):
    """확장 학습창 walk-forward. 학습 구간에서 **피처의 상위 1/3 임계값**을 fit(C3)하고 다음 달(테스트)에
    적용: 신호일마다 임계값을 넘는 종목 동일가중 롱 − 같은 날 유니버스 동일가중(초과수익). 비용은
    롱 바스켓 회전에 왕복 비용을 매긴다(h 일 보유 = 진입·청산 1회). 겹치지 않게 h 거래일마다 표본.
    반환: dict(지표) + audit 기록."""
    if audit is None:
        audit = []
    # 주말 신호는 표본으로 쓰지 않는다 — 금·토·일 신호가 모두 월요일 시가로 들어가 같은 표본이 겹친다.
    # 주말 언급은 롤링 피처(7·28일 창)에는 그대로 들어간다.
    signal_days = [d for d in days if d.weekday() < 5]
    pos = {d: i for i, d in enumerate(signal_days)}
    if len(signal_days) < MIN_TRAIN_DAYS + 20:
        return {"status": "too_short", "n_days": len(signal_days)}
    months = sorted({(d.year, d.month) for d in signal_days})
    start_idx = MIN_TRAIN_DAYS
    test_months = [m for m in months if (m[0], m[1]) > (signal_days[start_idx].year, signal_days[start_idx].month)]
    rets, ics, ns, hits, sampled = [], [], [], [], []
    last_pick: set[str] = set()
    for (y, m) in test_months:
        train_end = date(y, m, 1)
        train = [d for d in signal_days if d < train_end]
        test = [d for d in signal_days if (d.year, d.month) == (y, m)]
        tv = [features[k][d][feat] for k in features for d in train
              if not math.isnan(features[k][d][feat])]
        if len(tv) < 30:
            continue
        thr = _quantile(tv, 2 / 3)
        audit.append({"fold": f"{y}-{m:02d}", "fit_max_date": max(train).isoformat(),
                      "test_min_date": min(test).isoformat() if test else None})
        for d in test:
            if pos[d] % h:
                continue                                        # 겹치지 않는 표본
            xs, ys, legs = [], [], []
            for k in features:
                v = features[k][d][feat]
                bars = bars_by_key.get(k)
                if math.isnan(v) or not bars:
                    continue
                ee = entry_exit(bars, d, h)
                if ee is None:
                    continue
                e, r = ee
                if len(audit) < 5000:
                    audit.append({"signal": d.isoformat(), "entry": e.isoformat(), "key": k})
                xs.append(v)
                ys.append(r)
                legs.append((k, v, r))
            if len(legs) < 5:
                continue
            uni = sum(ys) / len(ys)
            pick = [(k, r) for k, v, r in legs if v > thr]
            ic = spearman(xs, ys)
            if not math.isnan(ic):
                ics.append(ic)
            if not pick:
                continue
            gross = sum(r for _, r in pick) / len(pick) - uni
            cur = {k for k, _ in pick}
            turnover = len(cur - last_pick) / len(cur) if cur else 0.0
            cost = sum(COST_RT[market_of[k]] for k, _ in pick) / len(pick) * (1.0 if h > 1 else turnover)
            last_pick = cur
            rets.append(gross - cost)
            hits.append(1 if gross - cost > 0 else 0)
            ns.append(len(pick))
            sampled.append(d)
    if not rets:
        return {"status": "no_samples"}
    n = len(rets)
    mu = sum(rets) / n
    sd = math.sqrt(sum((r - mu) ** 2 for r in rets) / (n - 1)) if n > 1 else math.nan
    ann = math.sqrt(252 / h)
    half = n // 2
    m1 = sum(rets[:half]) / half if half else math.nan
    m2 = sum(rets[half:]) / (n - half) if n - half else math.nan
    ic_mu = sum(ics) / len(ics) if ics else math.nan
    ic_sd = (math.sqrt(sum((x - ic_mu) ** 2 for x in ics) / (len(ics) - 1)) if len(ics) > 1 else math.nan)
    return {
        "status": "ok",
        "oos_sharpe_net": mu / sd * ann if sd and sd > 0 else math.nan,
        "oos_mean_excess_net_bp": mu * 1e4,
        "ic_mean": ic_mu,
        "ic_t": ic_mu / (ic_sd / math.sqrt(len(ics))) if ic_sd and ic_sd > 0 else math.nan,
        "hit_rate": sum(hits) / n,
        "eff_n": n,
        "flagged": n < EFF_N_MIN,
        "first_half_bp": m1 * 1e4, "second_half_bp": m2 * 1e4,
        "split_consistent": (m1 > 0) == (m2 > 0) if half and n - half else None,
        "avg_picks": sum(ns) / n,
        "sample_from": sampled[0].isoformat(), "sample_to": sampled[-1].isoformat(),
    }


def critic_checks(audit: list[dict], coverage: dict[date, str], panel: dict) -> list[str]:
    """C1·C2·C3 을 기록으로 재검사 — 하나라도 어기면 실패 문자열을 돌려준다(빈 목록 = 통과)."""
    bad = []
    for a in audit:
        if "entry" in a and not a["entry"] > a["signal"]:
            bad.append(f"C1 위반: 신호 {a['signal']} 진입 {a['entry']}")
        if "fit_max_date" in a and a.get("test_min_date") and not a["fit_max_date"] < a["test_min_date"]:
            bad.append(f"C3 위반: fold {a['fold']} 학습 {a['fit_max_date']} ≥ 테스트 {a['test_min_date']}")
    for k, ser in panel.items():
        for d, v in ser.items():
            fl = coverage.get(d)
            if fl == "before":
                bad.append(f"C2 위반: before 날 {d} 가 포함됨({k})")
            if fl in ("gap", "low") and not math.isnan(v["sig"]):
                bad.append(f"C2 위반: {fl} 날 {d} 가 결측이 아님({k})")
    return bad[:50]


def fetch_open_bars(yf_syms: list[str], start: date) -> dict[str, dict[date, float]]:
    """Yahoo 일봉 시가(auto_adjust=False). 받은 봉 중 **오늘(현지) 봉은 버린다** — 장중 시가만 확정이라도
    보수적으로 완결 세션만 쓴다."""
    import yfinance as yf
    out: dict[str, dict[date, float]] = {}
    if not yf_syms:
        return out
    df = yf.download(yf_syms, start=start.isoformat(), interval="1d", group_by="ticker",
                     auto_adjust=False, threads=True, progress=False, timeout=30)
    if df is None or getattr(df, "empty", True):
        return out
    today = datetime.now(KST).date()
    for s in yf_syms:
        try:
            sub = df[s] if getattr(df.columns, "nlevels", 1) > 1 else df
            col = sub["Open"].dropna()
        except Exception:                                      # noqa: BLE001
            continue
        out[s] = {ix.date(): float(v) for ix, v in col.items() if ix.date() < today and v > 0}
    return out


# ── 4. 워크스페이스 출력 ────────────────────────────────────────────────────────
_CREATE = """CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL,
    hypothesis TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'to_implement',
    config_json TEXT NOT NULL DEFAULT '{}', worker_id TEXT, slurm_job_id TEXT, results_json TEXT,
    error TEXT, debrief_path TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    started_at REAL, finished_at REAL, fix_attempts INTEGER NOT NULL DEFAULT 0)"""


def _db(ws: Path) -> sqlite3.Connection:
    con = sqlite3.connect(ws / "experiments.db", timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(_CREATE)
    return con


def _clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def upsert(con, exp: dict, status: str, results: dict | None = None, error: str | None = None):
    now = time.time()
    cfg = json.dumps({k: exp[k] for k in ("feature", "h")} | {"cost_rt": COST_RT}, ensure_ascii=False)
    desc = f"{exp['feature']} 상위 1/3 동일가중 롱 − 유니버스, {exp['h']}거래일, t+1 시가 진입, 비용 차감"
    res = json.dumps({k: _clean(v) for k, v in results.items()}, ensure_ascii=False) if results else None
    con.execute(
        "INSERT INTO experiments (name, description, hypothesis, status, config_json, results_json, error,"
        " created_at, updated_at, finished_at) VALUES (?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(name) DO UPDATE SET description=excluded.description, hypothesis=excluded.hypothesis,"
        " status=excluded.status, config_json=excluded.config_json, results_json=excluded.results_json,"
        " error=excluded.error, updated_at=excluded.updated_at, finished_at=excluded.finished_at",
        (exp["name"], desc, exp["hypothesis"], status, cfg, res, error, now, now,
         now if status == "done" else None))
    con.commit()


def write_manifest(ws: Path):
    (ws / "adapter").mkdir(parents=True, exist_ok=True)
    m = {"domain_name": "alpha_mentions",
         "domain_description": "언급 급증(docs − late_docs)이 이후 수익률을 앞서는가 — thesis 언급량 × 내 유니버스",
         "phase2_framework_description": f"{VERSION} 결정적 러너(bot/scripts/alpha_mentions.py)",
         "phase2_review_file": "review.md",
         "metric": PRIMARY,
         "experiment": {"required_files": [], "entry_point": "bot/scripts/alpha_mentions.py",
                        "results_dir": "results", "results_file": "metrics.json",
                        "framework_dir": "", "framework_files": []}}
    (ws / "adapter" / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


CRITIC = """## Critic 체크리스트 (코드가 매 실행 재검사)
- C1 t일 데이터는 t+1 거래일 시가부터만(한국·미국). t일 신호로 t일 수익률 예측 금지.
- C2 coverage flag gap·low = 결측(NaN, 0 아님). before = 데이터 시작 전이라 제외.
- C3 정규화·임계값(상위 1/3)은 학습 구간으로만 fit — 확장창 walk-forward, 테스트 = 다음 달.
- C4 기간 분할(전반/후반) 부호 일치 보고.
- C5 피처는 t 이하 창만(7·28일 롤링). C6 왕복 비용 차감. C7 실효 n < 30 은 FLAGGED.
"""


def write_playbook(ws: Path, lines: list[str]):
    body = [f"# Playbook — alpha_mentions", f"_{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST_", "",
            "## 질문", "언급 급증(docs − late_docs)이 이후 수익률을 앞서는가?", "", CRITIC,
            "## 거래비용 가정(왕복)", f"- 국내 {COST_RT['KR']:.2%} · 미국 {COST_RT['US']:.2%}", "",
            "## 누적 교훈", *lines]
    (ws / "playbook.md").write_text("\n".join(body) + "\n", encoding="utf-8")


def _milestone_path(ws: Path, data_end: str) -> Path:
    """데이터가 20거래일(약 한 달) 넘게 늘면 새 번호, 아니면 마지막 번호를 덮어쓴다."""
    out = ws / "output"
    out.mkdir(parents=True, exist_ok=True)
    olds = sorted(out.glob("04_milestone_*.md"))
    state_p = ws / "output" / ".milestones.json"
    try:
        st = json.loads(state_p.read_text(encoding="utf-8"))
    except Exception:                                          # noqa: BLE001
        st = {}
    n = len(olds)
    last_end = st.get(str(n))
    if n == 0 or (last_end and (_d(data_end) - _d(last_end)).days >= 28):
        n += 1
    st[str(n)] = data_end if str(n) not in st or n > len(olds) else st[str(n)]
    state_p.write_text(json.dumps(st), encoding="utf-8")
    return out / f"04_milestone_{n:03d}.md"


# ── 명령 ───────────────────────────────────────────────────────────────────────
def cmd_map(ws: Path) -> list[str]:
    (ws / "mapping").mkdir(parents=True, exist_ok=True)
    al = universe_aliases()
    with open(ws / "mapping" / "universe_aliases.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["key", "market", "ticker", "yf", "alias", "src"])
        w.writeheader()
        w.writerows(al)
    man = ws / "mapping" / "manual_aliases.csv"
    if not man.exists():
        man.write_text("entity,key\n", encoding="utf-8")
    keys = {a["key"] for a in al}
    lines = [f"유니버스 {len(keys)}종목 · 별칭 {len(al)}개 → {ws / 'mapping' / 'universe_aliases.csv'}",
             "수동 보정: mapping/manual_aliases.csv (entity,key — key 를 비우면 그 entity 는 버림)"]
    mp = thesis_dir() / "mentions_daily.csv"
    if mp.exists():
        rows = load_mentions(mp)
        tot: dict[str, float] = {}
        for r in rows:
            tot[r["entity"]] = tot.get(r["entity"], 0) + r["docs"]
        mapped, dropped = build_entity_map(tot, al, load_manual(ws))
        with open(ws / "mapping" / "entity_map.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["entity", "key", "market", "ticker", "yf", "method", "total_docs"])
            for e, ent in mapped.items():
                w.writerow([e, ent["key"], ent["market"], ent["ticker"], ent["yf"], ent["method"], tot[e]])
        with open(ws / "mapping" / "unmapped.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["entity", "total_docs", "reason"])
            w.writerows(dropped)
        amb = sum(1 for *_, r in dropped if r.startswith("모호"))
        lines.append(f"entity {len(tot)}개 중 매핑 {len(mapped)} · 모호 {amb} · 유니버스 밖 등 {len(dropped) - amb}"
                     f" → entity_map.csv / unmapped.csv")
    else:
        lines.append(f"⏳ 입력 {mp} 없음 — entity 매핑은 파일이 생기면 `run` 이 한다(별칭표는 준비됨)")
    return lines


def cmd_design(ws: Path) -> list[str]:
    ws.mkdir(parents=True, exist_ok=True)
    write_manifest(ws)
    con = _db(ws)
    for e in EXPERIMENTS:
        cur = con.execute("SELECT status FROM experiments WHERE name=?", (e["name"],)).fetchone()
        if not cur:
            upsert(con, e, "to_implement")
    con.close()
    if not (ws / "playbook.md").exists():
        write_playbook(ws, ["- (아직 실행 전 — thesis 입력 파일 대기)"])
    return [f"워크스페이스 {ws}: manifest·experiments.db({len(EXPERIMENTS)}개 설계)·playbook 준비"]


def cmd_run(ws: Path) -> list[str]:
    lines = cmd_design(ws) + cmd_map(ws)
    td = thesis_dir()
    mp, cp = td / "mentions_daily.csv", td / "coverage.csv"
    if not (mp.exists() and cp.exists()):
        lines.append(f"⏳ 입력 대기 — {mp.name}·{cp.name} 이 아직 없음(설계·별칭표만 준비)")
        return lines
    coverage = load_coverage(cp)
    rows = load_mentions(mp)
    tot: dict[str, float] = {}
    for r in rows:
        tot[r["entity"]] = tot.get(r["entity"], 0) + r["docs"]
    mapped, _ = build_entity_map(tot, universe_aliases(), load_manual(ws))
    panel, days = daily_panel(rows, mapped, coverage)
    if not panel or not days:
        lines.append("❓ 매핑된 종목이 없거나 유효한 날짜가 없음 — mapping/unmapped.csv 를 보십시오")
        return lines
    feats = build_features(panel, days)
    keyinfo = {ent["key"]: ent for ent in mapped.values()}
    bars_raw = fetch_open_bars(sorted({keyinfo[k]["yf"] for k in panel}), days[0] - timedelta(days=5))
    bars = {k: bars_raw.get(keyinfo[k]["yf"]) for k in panel if bars_raw.get(keyinfo[k]["yf"])}
    market_of = {k: keyinfo[k]["market"] for k in panel}
    con = _db(ws)
    results = {}
    all_audit: list[dict] = []
    for e in EXPERIMENTS:
        audit: list[dict] = []
        try:
            res = walk_forward(feats, bars, market_of, days, e["feature"], e["h"], audit=audit)
            for mk in ("KR", "US"):
                sub = {k: v for k, v in feats.items() if market_of.get(k) == mk}
                if len(sub) >= 5:
                    r2 = walk_forward(sub, bars, market_of, days, e["feature"], e["h"])
                    res[f"{mk}_sharpe_net"] = r2.get("oos_sharpe_net")
                    res[f"{mk}_eff_n"] = r2.get("eff_n")
            all_audit += audit
            results[e["name"]] = res
            upsert(con, e, "done" if res.get("status") == "ok" else "analyzed", res)
        except Exception as exc:                               # noqa: BLE001
            upsert(con, e, "analyzed", None, f"{type(exc).__name__}: {exc}")
            results[e["name"]] = {"status": "error", "error": str(exc)}
    con.close()
    viol = critic_checks(all_audit, coverage, panel)
    checks = {}
    try:
        checks = json.loads((td / "checks.json").read_text(encoding="utf-8"))
    except Exception:                                          # noqa: BLE001
        pass
    data_end = max(days).isoformat()
    report = _report(results, viol, checks, len(panel), len(bars), days, mapped)
    _milestone_path(ws, data_end).write_text(report, encoding="utf-8")
    write_playbook(ws, _lessons(results, viol))
    lines.append(f"실행 완료 — 종목 {len(panel)}(시세 {len(bars)}) · 날짜 {days[0]}~{days[-1]} · "
                 f"Critic {'✅ 통과' if not viol else f'❌ {len(viol)}건'}")
    return lines


def _fmt(v, f="{:.2f}"):
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f.format(v)


def _report(results, viol, checks, n_keys, n_bars, days, mapped):
    L = [f"# Milestone — alpha_mentions", f"_{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST_", "",
         f"- 데이터: {days[0]} ~ {days[-1]} ({len(days)}일, before 제외) · 매핑 entity {len(mapped)} → 종목 {n_keys}"
         f" (시세 받은 종목 {n_bars})",
         f"- 지표: {PRIMARY['display_name']} — 걷는 방식 확장창 walk-forward(테스트 = 다음 달)",
         f"- 비용(왕복): 국내 {COST_RT['KR']:.2%} · 미국 {COST_RT['US']:.2%}", "",
         "| 실험 | 샤프(순) | 초과(bp, 순) | IC 평균 | IC t | 적중 | 실효 n | 전반/후반(bp) | KR/US 샤프 | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for e in EXPERIMENTS:
        r = results.get(e["name"]) or {}
        if r.get("status") != "ok":
            L.append(f"| {e['name']} | — | — | — | — | — | — | — | — | {r.get('status')} |")
            continue
        verdict = "FLAGGED(표본 부족)" if r["flagged"] else ("기간 일관" if r["split_consistent"] else "기간 불일치")
        L.append(f"| {e['name']} | {_fmt(r['oos_sharpe_net'])} | {_fmt(r['oos_mean_excess_net_bp'], '{:.1f}')} | "
                 f"{_fmt(r['ic_mean'], '{:.3f}')} | {_fmt(r['ic_t'])} | {_fmt(r['hit_rate'], '{:.0%}')} | {r['eff_n']} | "
                 f"{_fmt(r['first_half_bp'], '{:.1f}')}/{_fmt(r['second_half_bp'], '{:.1f}')} | "
                 f"{_fmt(r.get('KR_sharpe_net'))}/{_fmt(r.get('US_sharpe_net'))} | {verdict} |")
    L += ["", "## Critic 재검사", "✅ C1·C2·C3 위반 없음" if not viol else "❌ 위반:\n" + "\n".join(f"- {v}" for v in viol),
          "", "## thesis checks.json", "```", json.dumps(checks, ensure_ascii=False)[:1500] or "(없음)", "```",
          "", CRITIC]
    return "\n".join(L) + "\n"


def _lessons(results, viol):
    out = []
    if viol:
        out.append(f"- ❌ Critic 위반 {len(viol)}건 — 결과를 쓰기 전에 고쳐야 한다")
    for e in EXPERIMENTS:
        r = results.get(e["name"]) or {}
        if r.get("status") != "ok":
            out.append(f"- {e['name']}: {r.get('status')} — 판정 불가")
        elif r["flagged"]:
            out.append(f"- {e['name']}: 실효 n={r['eff_n']} < {EFF_N_MIN} → FLAGGED, 근거로 쓰지 않음")
        else:
            out.append(f"- {e['name']}: 순샤프 {_fmt(r['oos_sharpe_net'])}, 기간 "
                       f"{'일관' if r['split_consistent'] else '불일치'}")
    return out


def cmd_check(ws: Path) -> list[str]:
    td = thesis_dir()
    L = [f"{VERSION} · python {sys.executable}", f"워크스페이스 {ws} · 입력 {td}"]
    for n in ("mentions_daily.csv", "coverage.csv", "checks.json"):
        p = td / n
        L.append(f"  입력 {n}: " + (f"있음 {p.stat().st_size:,}B · 수정 "
                                    f"{datetime.fromtimestamp(p.stat().st_mtime, KST):%m-%d %H:%M}" if p.exists() else "없음"))
    for n in ("experiments.db", "adapter/manifest.json", "playbook.md", "mapping/universe_aliases.csv",
              "mapping/entity_map.csv"):
        L.append(f"  출력 {n}: {'있음' if (ws / n).exists() else '없음'}")
    ms = sorted((ws / "output").glob("04_milestone_*.md")) if (ws / "output").is_dir() else []
    L.append(f"  마일스톤 {len(ms)}개" + (f" (최신 {ms[-1].name})" if ms else ""))
    if (ws / "experiments.db").exists():
        con = sqlite3.connect(f"file:{ws / 'experiments.db'}?mode=ro", uri=True)
        for name, st in con.execute("SELECT name, status FROM experiments ORDER BY id"):
            L.append(f"    {name}: {st}")
        con.close()
    return L


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    ws = workspace(argv[argv.index("--workspace") + 1] if "--workspace" in argv else None)
    fn = {"map": cmd_map, "design": cmd_design, "run": cmd_run, "check": cmd_check}.get(cmd)
    if fn is None:
        print(__doc__)
        return 2
    print(VERSION)
    if cmd != "check":
        ws.mkdir(parents=True, exist_ok=True)
    for line in fn(ws):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
