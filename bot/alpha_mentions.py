"""Alpha-lab 캠페인: "언급 급증이 이후 수익률을 앞서는가" (사용자 2026-12-15).

입력(읽기만 — 수정·삭제·이동 금지): thesis 봇이 매시간 만드는
  ~/Thesis/data/alpha/mentions_daily.csv  (date, entity, docs, late_docs, edges, new_links, first_seen)
  ~/Thesis/data/alpha/coverage.csv        (date, ingested, kg_docs, late_docs, flag[, basis])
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
     basis=arrival(thesis 백필 — 날짜는 도착일, 엔티티 표기는 추출 시점) 인 날도 제외(`BACKFILL`).
  C3 정규화·임계값은 학습 구간 데이터로만 fit(walk-forward).
  C4 기간을 나눠도(전반/후반, 한국/미국) 부호가 유지되는지 보고.
  C5 신호 피처는 t 이하 데이터로만(롤링은 과거 창). C6 거래비용 차감 후 보고.
  C7 표본이 작으면(실효 n < 30) FLAGGED — 근거로 쓰지 않는다.

사용:
  cd ~/stock && .venv/bin/python -m bot.alpha_mentions map      # 유니버스 별칭표(입력 없어도 됨)
  cd ~/stock && .venv/bin/python -m bot.alpha_mentions design   # 워크스페이스 뼈대 + 실험 설계 기록
  cd ~/stock && .venv/bin/python -m bot.alpha_mentions run      # 입력이 있으면 실행
  cd ~/stock && .venv/bin/python -m bot.alpha_mentions check    # 읽기 전용 상태
"""
from __future__ import annotations

import bisect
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

VERSION = "alpha_mentions v3 (2026-12-15)"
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


# 유니버스를 나눠 돈다(사용자 2026-12-15 "두개를 나눠서 해줘 보유랑 관심") — 실험 × 유니버스가 한 행.
# 보유 = 지금 들고 있는 종목(편입일 기록 없음 → 사후 유니버스) · 관심 = 관심종목(편입일 이후 날만 쓴다).
UNIVERSES = (("hold", "보유"), ("watch", "관심"))
RUNS = [dict(e, name=f"{e['name']}__{u}", universe=u, universe_label=lb,
             hypothesis=f"[{lb}] {e['hypothesis']}") for e in EXPERIMENTS for u, lb in UNIVERSES]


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


def kr_suffix(sym: str) -> str:
    """국내 심볼의 .KS/.KQ 를 KRX 시장 목록으로 바로잡는다(`bot.market.normalize_kr_ticker_suffix`, #38).
    보유 기록은 접미가 없으면 .KS 로 짐작해, 코스닥 종목이 야후에서 '상장폐지 의심'으로 통째로 빠졌다
    (2026-12-15 VM 실행: 시세 305/411). 목록을 못 읽으면 그대로 둔다."""
    try:
        from bot.market import normalize_kr_ticker_suffix
        return normalize_kr_ticker_suffix(sym)
    except Exception:                                          # noqa: BLE001
        return sym


def universe_aliases() -> list[dict]:
    """내 유니버스(보유 ∪ 관심종목)의 종목별 별칭. 행 = {key, market, ticker, yf, alias, src, since}.

    since = 그 종목이 유니버스에 들어온 날(관심종목 saved_date). 보유 종목은 매수일 기록이 없어 None —
    그 종목은 **사후 유니버스**(지금 들고 있어서 들어온 것)라 결과가 낙관적으로 기울 수 있다(Critic H1)."""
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
               "yf": kr_suffix(yahoo_symbol(s) if yahoo_symbol else s["ticker"])}
        seen_keys[s["key"]] = ent
        rows.append({**ent, "alias": s.get("name") or "", "src": "holding", "since": None})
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
            mk, code, yf = "KR", tk.split(".")[0], kr_suffix(tk)
        elif "." not in tk:
            mk, code, yf = "US", tk, tk.replace(".", "-")
        else:
            continue                                            # 그 밖 시장은 거래비용 가정이 없어 제외
        key = f"{mk}:{code}"
        ent = seen_keys.setdefault(key, {"key": key, "market": mk, "ticker": code, "yf": yf})
        since = str(f.get("saved_date") or "")[:10] or None
        for a, src in ((f.get("name"), "fav_name"), (f.get("name_kr"), "fav_name_kr")):
            if a:
                rows.append({**ent, "alias": str(a), "src": src, "since": since})
        if mk == "US" and len(code) >= 3:
            rows.append({**ent, "alias": code, "src": "ticker", "since": since})
    return [r for r in rows if norm(r["alias"])]


def _pick_us(syms: list[str]) -> str:
    """같은 회사명의 미국 심볼이 여럿(GOOG/GOOGL 같은 복수 클래스)이면 기호 없는 것 → 짧은 것 → 알파벳 순."""
    return sorted(syms, key=lambda t: (any(c in t for c in ".-$"), len(t), t))[0]


def market_aliases(*, kr=None, us=None, kr_sets=None, us_etfs=None) -> tuple[list[dict], dict]:
    """전 시장 상장사 별칭(사용자 2026-12-16 "시장 종목 전체로"). 행 = universe_aliases 와 같은 모양, src="market".

    - 국내 = DART 회사 목록(상장사만 종목코드가 있다) · KRX 시장 목록이 있으면 지금 상장된 것만 · 스팩 제외.
      같은 정규화 이름이 둘 이상이면 서로 다른 회사라 넣지 않는다(모호).
    - 미국 = NASDAQ Trader 상장 목록(`us_symbol_names`) · ETF 제외 · 같은 이름의 여러 심볼은 한 회사(복수 클래스)로 본다.
    이름이 **정확히** 같을 때만 붙고(build_entity_map) 유사도 추측은 하지 않는다. 인자는 테스트용 주입.
    반환 (행, 정보 {kr, us, kr_listed_check, dropped_ambiguous})."""
    info = {"kr": 0, "us": 0, "kr_listed_check": False, "kr_ambiguous": 0}
    rows: list[dict] = []
    if kr is None:
        try:
            from bot.dart_client import get_dart
            d = get_dart()
            d._load_corp_code_map()
            kr = d._name_map or {}
        except Exception:                                      # noqa: BLE001
            kr = {}
    if kr_sets is None:
        try:
            from bot.market import _kr_market_code_sets
            kr_sets = _kr_market_code_sets()
        except Exception:                                      # noqa: BLE001
            kr_sets = (set(), set())
    kospi, kosdaq = kr_sets
    info["kr_listed_check"] = bool(kospi or kosdaq)
    for entries in kr.values():
        codes = {e["stock_code"] for e in entries}
        if len(codes) != 1:
            info["kr_ambiguous"] += 1
            continue
        e = entries[0]
        code, name = e["stock_code"], str(e.get("name") or "")
        if "스팩" in name or not norm(name):
            continue
        if info["kr_listed_check"]:
            if code in kospi:
                yf = f"{code}.KS"
            elif code in kosdaq:
                yf = f"{code}.KQ"
            else:
                continue                                       # 지금 상장 목록에 없음(상장폐지 등)
        else:
            yf = f"{code}.KS"
        rows.append({"key": f"KR:{code}", "market": "KR", "ticker": code, "yf": yf,
                     "alias": name, "src": "market", "since": None})
        info["kr"] += 1
    if us is None:
        try:
            from bot.us_symbol_names import us_symbol_names
            us = us_symbol_names()
        except Exception:                                      # noqa: BLE001
            us = {}
    if us_etfs is None:
        try:
            from bot.us_symbol_names import us_etf_symbols
            us_etfs = us_etf_symbols()
        except Exception:                                      # noqa: BLE001
            us_etfs = set()
    by_name: dict[str, list[str]] = {}
    for sym, name in (us or {}).items():
        sym = str(sym).strip().upper()
        if not sym or "$" in sym or sym in us_etfs or not norm(name):
            continue
        by_name.setdefault(norm(name), []).append(sym)
    for nm, syms in by_name.items():
        sym = _pick_us(syms)
        rows.append({"key": f"US:{sym}", "market": "US", "ticker": sym, "yf": sym.replace(".", "-"),
                     "alias": us[sym] if sym in us else nm, "src": "market", "since": None})
        info["us"] += 1
    return rows, info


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


def build_entity_map(entities: dict[str, float], aliases: list[dict], manual: dict[str, str],
                     market: list[dict] | None = None):
    """entity → 종목. 정규화한 이름이 **정확히** 같을 때만. 둘 이상이면 모호 → 버림(사유 기록).

    market = 전 시장 상장사 별칭(`market_aliases`). 주면 내 유니버스(aliases)에서 못 찾은 entity 만 거기서
    찾는다(method="market") — 내 별칭(관심종목 한글명 등)이 이긴다.
    entities = {entity: 총 docs}. 반환 (mapped: {entity: ent}, dropped: [(entity, docs, 사유)])."""
    mk_alias: dict[str, dict[str, dict]] = {}
    for a in market or []:
        mk_alias.setdefault(norm(a["alias"]), {})[a["key"]] = {k: a[k] for k in ("key", "market", "ticker", "yf")}
    by_alias: dict[str, dict[str, dict]] = {}
    by_ticker: dict[str, dict[str, dict]] = {}
    keyinfo: dict[str, dict] = {}
    for a in aliases:
        info = {k: a[k] for k in ("key", "market", "ticker", "yf")}
        keyinfo[a["key"]] = info
        if a.get("src") == "ticker":
            # 티커 별칭은 원문이 **대소문자까지** 같을 때만 — 정규화하면 'Now'·'Key'·'All' 같은
            # 일반 낱말이 ServiceNow·KeyCorp·Allstate 로 붙는다(사용자 2026-12-15).
            by_ticker.setdefault(str(a["alias"]).strip(), {})[a["key"]] = info
        else:
            by_alias.setdefault(norm(a["alias"]), {})[a["key"]] = info
    mapped, dropped = {}, []
    for e, n in sorted(entities.items(), key=lambda kv: -kv[1]):
        ne = norm(e)
        if ne in manual:
            k = manual[ne]
            mk_info = next((v[k] for v in mk_alias.values() if k in v), None) if k else None
            if k and (k in keyinfo or mk_info):
                mapped[e] = {**(keyinfo.get(k) or mk_info), "method": "manual"}
            else:
                dropped.append((e, n, "manual: 버림" if not k else f"manual: 유니버스에 없는 {k}"))
            continue
        hits = by_alias.get(ne) or by_ticker.get(str(e).strip()) or {}
        if len(hits) == 1:
            mapped[e] = {**next(iter(hits.values())), "method": "exact"}
        elif len(hits) > 1:
            dropped.append((e, n, "모호: " + "|".join(sorted(hits))))
        elif market is not None and len(mk_alias.get(ne) or {}) == 1:
            mapped[e] = {**next(iter(mk_alias[ne].values())), "method": "market"}
        elif market is not None and mk_alias.get(ne):
            dropped.append((e, n, "모호(시장): " + "|".join(sorted(mk_alias[ne]))))
        else:
            dropped.append((e, n, "유니버스 밖" if market is None else "상장사 이름과 안 맞음"))
    return mapped, dropped


# ── 2. 입력 · 피처 ──────────────────────────────────────────────────────────────
def _d(s: str) -> date:
    return date.fromisoformat(str(s).strip()[:10])


BACKFILL = "backfill"   # coverage 의 basis=arrival 날 — load_coverage 가 flag 자리에 싣는다


def load_coverage(p: Path) -> dict[date, str]:
    """{날짜: flag}. thesis 가 basis=arrival 로 적은 날(2026-12-15 과거 문서 백필)은 flag 대신 `BACKFILL`.

    그 기간 문서는 날짜를 도착일(ingested_at)로 매기지만 엔티티 표기·연결은 **지금 추출한 KG** 기준이라
    그 시점에 몰랐을 정보가 섞인다(미세한 look-ahead). 그리고 late_docs 규약(추출일 기준)과도 다르다.
    그래서 신호 계산에선 before 와 같이 날짜축에서 뺀다 — 결과가 06-24 이후 규약 하나로만 나오게."""
    out = {}
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            basis = str(r.get("basis") or "").strip().lower()
            out[_d(r["date"])] = BACKFILL if basis == "arrival" else str(r.get("flag") or "").strip().lower()
    return out


def excluded_days(coverage: dict[date, str]) -> dict[str, int]:
    """날짜축에서 뺀 날 수(갈래별) — 보고서가 무엇을 왜 뺐는지 말하게."""
    return {k: sum(1 for fl in coverage.values() if fl == k) for k in ("before", BACKFILL)}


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


def daily_panel(rows, mapped, coverage, since=None):
    """{key: {date: {sig, raw, nl, fs}}} + 연속 달력 날짜축.

    - 날짜축 = before·백필(BACKFILL)이 아닌 첫 날 ~ coverage 마지막 날의 **연속 달력**(롤링 창이 날짜를 센다 — 행을
      세면 coverage 가 빠진 날만큼 창이 늘어난다, Critic M5).
    - gap·low 이거나 coverage 에 없는 날 = 결측(NaN, C2). before·백필 = 축에서 제외(축 안에 백필 날이
      끼어 있으면 그날은 결측).
    - 같은 종목의 별칭 여러 개는 max(문서 합집합의 하한 — 합은 중복 계산).
    - fs(처음 등장일) = **그날까지 들어온 행**의 first_seen 최소(미래 행이 과거 날짜를 바꾸지 않게, Critic H2).
    - since = {key: 날짜}: 그 종목이 내 유니버스에 들어온 날. 그 전 날은 결측(사후 유니버스 축소, Critic H1)."""
    since = since or {}
    valid = sorted(d for d, fl in coverage.items() if fl not in ("before", BACKFILL))
    if not valid:
        return {}, []
    first, last = valid[0], max(coverage)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    bad = {d for d in days if coverage.get(d) in ("gap", "low", BACKFILL) or d not in coverage}
    acc: dict[str, dict[date, dict]] = {}
    for r in rows:
        ent = mapped.get(r["entity"])
        if not ent or r["date"] < first or r["date"] > last:
            continue
        slot = acc.setdefault(ent["key"], {}).setdefault(r["date"], {"sig": 0.0, "raw": 0.0, "nl": 0.0, "fs": None})
        slot["sig"] = max(slot["sig"], r["docs"] - r["late_docs"])
        slot["raw"] = max(slot["raw"], r["docs"])
        slot["nl"] = max(slot["nl"], r["new_links"])
        if r["first_seen"] and (slot["fs"] is None or r["first_seen"] < slot["fs"]):
            slot["fs"] = r["first_seen"]
    nan = {"sig": math.nan, "raw": math.nan, "nl": math.nan, "fs": None}
    panel = {}
    for k, by in acc.items():
        fs_run, series, sk = None, {}, since.get(k)
        for d in days:
            v = by.get(d)
            if v and v["fs"] and (fs_run is None or v["fs"] < fs_run):
                fs_run = v["fs"]
            if d in bad or (sk and d < sk):
                series[d] = dict(nan)
            else:
                v = v or {"sig": 0.0, "raw": 0.0, "nl": 0.0}
                series[d] = {"sig": v["sig"], "raw": v["raw"], "nl": v["nl"],
                             "fs": fs_run if fs_run and fs_run <= d else None}
        panel[k] = series
    return panel, days


def _mean(xs):
    xs = [x for x in xs if not math.isnan(x)]
    return sum(xs) / len(xs) if xs else math.nan


def build_features(panel, days):
    """{key: {date: {surge, surge_raw, level, newlinks, fresh}}} — t 의 피처는 t 이하 창만 본다(C5).
    창(연속 달력)의 절반 넘게 결측이면 NaN. 그날 자체가 결측이면 모든 피처 NaN(C2)."""
    out = {}
    for k, ser in panel.items():
        sig = [ser[d]["sig"] for d in days]
        raw = [ser[d]["raw"] for d in days]
        nl = [ser[d]["nl"] for d in days]
        feats = {}
        for i, d in enumerate(days):
            if math.isnan(sig[i]):
                feats[d] = {f: math.nan for f in FEATURES}
                continue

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
                "fresh": -float((d - fs).days) if fs else math.nan,      # 클수록 신선
            }
        out[k] = feats
    return out


FEATURES = ("surge", "surge_raw", "level", "newlinks", "fresh")


# ── 3. 수익률 · 검증 ────────────────────────────────────────────────────────────
MAX_ENTRY_GAP_DAYS = 7          # 신호 뒤 진입 봉이 이보다 멀면(거래정지·상장 전) 그 표본은 버린다


def entry_exit(cal: list[date], d: date, h: int):
    """시장 달력 `cal`(그 시장 거래일 오름차순) 위에서 t=d 신호의 (진입일, 청산일).
    진입 = d **다음** 거래일 시가, 청산 = 그로부터 h 거래일 뒤 시가(C1). 없으면 None."""
    i = bisect.bisect_right(cal, d)
    if i + h >= len(cal) or (cal[i] - d).days > MAX_ENTRY_GAP_DAYS:
        return None
    return cal[i], cal[i + h]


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


MIN_LEGS = 5


def run_market(features, bars_by_key, keys, days, feat, h, mk, audit):
    """한 시장의 확장창 walk-forward 표본 목록.

    - 고르는 기준 = **그날 단면**의 상위 1/3(2026-12-23). 옛 판은 학습 구간 전체 값으로 문턱을 정했는데, thesis
      수집량이 늘면 언급 수 자체가 커져 나중엔 거의 전 종목이 문턱을 넘었다(고른 종목 ≈ 유니버스 → 차이 0).
      그날 값끼리의 순위는 수집량 변화와 무관하고 그날 이미 아는 값만 쓴다(C3 그대로). 학습 구간(MIN_TRAIN_DAYS,
      학습 값 30개 이상)은 시작 시점·폴드 기록용으로 남긴다. 그날 값이 전부 같으면(경계 동률) 아무것도 안 고른다.
    - 표본: 평일 신호 d → 시장 달력의 다음 거래일 시가 진입, h 거래일 뒤 시가 청산. 직전 표본의 청산일
      전에는 새 표본을 열지 않는다(겹침·중복 진입 금지, Critic M7).
    - 그날 바스켓 = 진입·청산 봉이 **정확히 그 날** 있는 종목만(거래정지·상장 전 종목은 빠진다).
    - 초과수익 = 상위 1/3 동일가중 − 같은 날 유니버스 동일가중(롱 온리 초과 — 벤치마크 쪽 비용은 없다).
      비용 = 고른 종목마다 그 시장 왕복 비용(보수적으로 매 표본 전량 회전).
    - 고른 종목이 없으면 그 표본은 **0**(포지션 없음)으로 센다(빼면 평균·적중이 부푼다, Critic H3).
      종목이 MIN_LEGS 미만인 날은 판정 불가로 빼고 그 수를 센다."""
    cal = sorted({d for k in keys for d in (bars_by_key.get(k) or {})})
    signal_days = [d for d in days if d.weekday() < 5]
    need = MIN_TRAIN_DAYS + 20
    if not cal:
        return [], {"reason": f"{mk}: 시세 받은 종목 없음"}
    if len(signal_days) < need:
        return [], {"too_short": True,
                    "reason": f"{mk}: 평일 신호일 {len(signal_days)}일 < 필요 {need}일"
                              f"(학습 {MIN_TRAIN_DAYS} + 검증 20)"}
    months = sorted({(d.year, d.month) for d in signal_days})
    ref = signal_days[MIN_TRAIN_DAYS]
    samples, info, last_exit = [], {"dropped_thin": 0, "folds": 0}, None
    for (y, m) in [mm for mm in months if mm > (ref.year, ref.month)]:
        start = date(y, m, 1)
        train = [d for d in signal_days if d < start]
        test = [d for d in signal_days if (d.year, d.month) == (y, m)]
        tv = [features[k][d][feat] for k in keys for d in train if not math.isnan(features[k][d][feat])]
        if len(tv) < 30 or not test:
            continue
        info["folds"] += 1
        audit.append({"kind": "fold", "mk": mk, "fold": f"{y}-{m:02d}", "fit_max_date": max(train).isoformat(),
                      "fit_n": len(tv), "test_min_date": min(test).isoformat()})
        for d in test:
            ex = entry_exit(cal, d, h)
            if ex is None:
                continue
            e, x = ex
            if last_exit and e < last_exit:
                continue
            legs = []
            for k in keys:
                v = features[k][d][feat]
                b = bars_by_key.get(k) or {}
                if math.isnan(v) or e not in b or x not in b or b[e] <= 0:
                    continue
                legs.append((k, v, b[x] / b[e] - 1.0))
            if len(legs) < MIN_LEGS:
                info["dropped_thin"] += 1
                continue
            audit.append({"kind": "sample", "mk": mk, "signal": d.isoformat(), "entry": e.isoformat(),
                          "exit": x.isoformat(), "next_bar": cal[bisect.bisect_right(cal, d)].isoformat()})
            uni = sum(r for *_, r in legs) / len(legs)
            thr = _quantile([v for _, v, _ in legs], 2 / 3)        # 그날 단면의 상위 1/3 경계
            pick = [r for _, v, r in legs if v > thr]
            gross = (sum(pick) / len(pick) - uni) if pick else 0.0
            net = gross - (COST_RT[mk] if pick else 0.0)
            samples.append({"d": d, "e": e, "x": x, "net": net, "gross": gross, "n": len(pick),
                            "ic": spearman([v for _, v, _ in legs], [r for *_, r in legs])})
            last_exit = x
    return samples, info


def summarize(samples, info=None):
    """표본 목록 → 지표. 연율화는 **실제 표본 빈도**(표본 수 ÷ 덮은 햇수, Critic L10).
    기간 분할 = 달력 중간날 기준 전반/후반 + 연도별 부호(C4)."""
    info = info or {}
    if not samples:
        return {"status": "no_samples", **info}
    samples = sorted(samples, key=lambda s: s["d"])
    rets = [s["net"] for s in samples]
    n = len(rets)
    mu = sum(rets) / n
    sd = math.sqrt(sum((r - mu) ** 2 for r in rets) / (n - 1)) if n > 1 else math.nan
    years = max((samples[-1]["x"] - samples[0]["e"]).days / 365.25, 1 / 365.25)
    per_year = n / years
    mid = samples[0]["d"] + (samples[-1]["d"] - samples[0]["d"]) / 2
    h1 = [s["net"] for s in samples if s["d"] <= mid]
    h2 = [s["net"] for s in samples if s["d"] > mid]
    m1 = sum(h1) / len(h1) if h1 else math.nan
    m2 = sum(h2) / len(h2) if h2 else math.nan
    by_year: dict[int, list] = {}
    for s in samples:
        by_year.setdefault(s["d"].year, []).append(s["net"])
    ics = [s["ic"] for s in samples if not math.isnan(s["ic"])]
    ic_mu = sum(ics) / len(ics) if ics else math.nan
    ic_sd = math.sqrt(sum((x - ic_mu) ** 2 for x in ics) / (len(ics) - 1)) if len(ics) > 1 else math.nan
    return {
        "status": "ok",
        "oos_sharpe_net": mu / sd * math.sqrt(per_year) if sd and sd > 0 else math.nan,
        "oos_mean_excess_net_bp": mu * 1e4,
        "oos_mean_excess_gross_bp": sum(s["gross"] for s in samples) / n * 1e4,
        "ic_mean": ic_mu,
        "ic_t": ic_mu / (ic_sd / math.sqrt(len(ics))) if ic_sd and ic_sd > 0 else math.nan,
        "hit_rate": sum(1 for r in rets if r > 0) / n,
        "no_pick_samples": sum(1 for s in samples if s["n"] == 0),
        "eff_n": n,
        "flagged": n < EFF_N_MIN,
        "first_half_bp": m1 * 1e4, "second_half_bp": m2 * 1e4,
        "split_consistent": (m1 > 0) == (m2 > 0) if h1 and h2 else None,
        "year_mean_bp": {str(y): sum(v) / len(v) * 1e4 for y, v in sorted(by_year.items())},
        "samples_per_year": per_year,
        "sample_from": samples[0]["d"].isoformat(), "sample_to": samples[-1]["d"].isoformat(),
        **info,
    }


def walk_forward(features, bars_by_key, market_of, days, feat, h, *, audit=None):
    """시장별로 따로 돌려(달력·임계값·비용이 시장마다 다르다, Critic M7·L15) 표본을 합친다.
    반환 = 합친 지표 + 시장별 지표(KR_/US_ 접두)."""
    if audit is None:
        audit = []
    allv, out, reasons = [], {}, []
    for mk in ("KR", "US"):
        keys = sorted(k for k in features if market_of.get(k) == mk)
        if not keys:
            continue
        s, info = run_market(features, bars_by_key, keys, days, feat, h, mk, audit)
        allv += s
        if not s:
            reasons.append((bool(info.get("too_short")), info.get("reason") or
                            f"{mk}: 검증 표본 없음(폴드 {info.get('folds', 0)} · 종목 부족 {info.get('dropped_thin', 0)}일)"))
        r = summarize(s, info)
        for f in ("oos_sharpe_net", "oos_mean_excess_net_bp", "eff_n", "flagged", "split_consistent",
                  "dropped_thin"):
            out[f"{mk}_{f}"] = r.get(f)
    res = summarize(allv)
    res.update(out)
    if not allv:
        # 표본이 없을 때 사유를 결과에 싣는다 — 'no_samples' 만 남기면 기간 부족·종목 부족·시세 없음을
        # 가를 수 없다(2026-12-15 VM 첫 실행, #43·#82).
        res["status"] = "too_short" if reasons and all(t for t, _ in reasons) else "no_samples"
        res["reason"] = "; ".join(r for _, r in reasons) or "검증 표본 없음(종목·시세 부족)"
    return res


def critic_checks(audit: list[dict], coverage: dict[date, str], panel: dict, days: list[date]) -> list[str]:
    """C1·C2·C3 을 **실행 기록**으로 재검사(빈 목록 = 통과).
    C1 진입일 = 신호 뒤 그 시장의 첫 거래일(시장 달력에서 다시 계산한 값과 같아야)·청산 > 진입.
    C2 날짜축에 before 없음 · gap/low/백필/coverage 없는 날은 모든 값이 결측. C3 학습 마지막 날 < 테스트 첫날."""
    bad = []
    for a in audit:
        if a.get("kind") == "sample":
            if not (a["signal"] < a["entry"] == a["next_bar"] and a["exit"] > a["entry"]):
                bad.append(f"C1 위반: {a['mk']} 신호 {a['signal']} 진입 {a['entry']} (다음 봉 {a['next_bar']})")
        elif a.get("kind") == "fold":
            if not a["fit_max_date"] < a["test_min_date"]:
                bad.append(f"C3 위반: {a['mk']} fold {a['fold']} 학습 {a['fit_max_date']} ≥ 테스트 {a['test_min_date']}")
    for d in days:
        if coverage.get(d) == "before":
            bad.append(f"C2 위반: before 날 {d} 가 날짜축에 있음")
    for k, ser in panel.items():
        for d, v in ser.items():
            fl = coverage.get(d)
            if (fl in ("gap", "low", BACKFILL) or d not in coverage) and not (
                    math.isnan(v["sig"]) and math.isnan(v["raw"]) and math.isnan(v["nl"]) and v["fs"] is None):
                bad.append(f"C2 위반: {fl or '기록 없음'} 날 {d} 가 결측이 아님({k})")
    return bad[:50]


YF_CHUNK = 40          # 한 번에 묻는 심볼 수 — 400여 개를 한 번에 물으면 야후가 429(YFRateLimitError)
YF_PAUSE_SEC = 3.0     # 묶음 사이 쉼
YF_RETRY_WAIT_SEC = 60.0


def _yf_open(yf, syms, start, today, sink: dict) -> None:
    df = yf.download(syms, start=start.isoformat(), interval="1d", group_by="ticker",
                     auto_adjust=True, threads=True, progress=False, timeout=30)
    if df is None or getattr(df, "empty", True):
        return
    for s in syms:
        try:
            sub = df[s] if getattr(df.columns, "nlevels", 1) > 1 else df
            col = sub["Open"].dropna()
        except Exception:                                      # noqa: BLE001
            continue
        bars = {ix.date(): float(v) for ix, v in col.items() if ix.date() < today and v > 0}
        if bars:
            sink[s] = bars


def fetch_open_bars(yf_syms: list[str], start: date, *, sleep=time.sleep,
                    progress=None) -> dict[str, dict[date, float]]:
    """Yahoo 일봉 시가 — `auto_adjust=True`(배당·분할 반영 총수익 기준, Critic M9). 수익률은 두 시가의
    비율만 쓰므로 조정 계수는 두 날 사이의 배당·분할만 반영된다(그 뒤 사건은 두 값에 똑같이 곱해진다).
    오늘(KST) 봉은 버린다 — 완결 세션만.

    YF_CHUNK 개씩 나눠 묻고(사이 YF_PAUSE_SEC), 못 받은 심볼만 YF_RETRY_WAIT_SEC 쉰 뒤 **한 번** 더 묻는다
    (2026-12-15 VM: 411개를 한 번에 물어 105개가 429). `progress(done, total, got, attempt)` 를 주면 묶음마다
    부른다 — 수천 종목은 수십 분이라 멈춘 것과 구별되게(#103)."""
    import yfinance as yf
    out: dict[str, dict[date, float]] = {}
    if not yf_syms:
        return out
    today = datetime.now(KST).date()
    syms = list(dict.fromkeys(yf_syms))
    for attempt in range(2):
        todo = [x for x in syms if x not in out]
        if not todo:
            break
        if attempt:
            sleep(YF_RETRY_WAIT_SEC)
        for i in range(0, len(todo), YF_CHUNK):
            if i:
                sleep(YF_PAUSE_SEC)
            try:
                _yf_open(yf, todo[i:i + YF_CHUNK], start, today, out)
            except Exception:                                  # noqa: BLE001
                pass
            if progress:
                progress(min(i + YF_CHUNK, len(todo)), len(todo), len(out), attempt)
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
    cfg = json.dumps({k: exp[k] for k in ("feature", "h", "universe") if k in exp} | {"cost_rt": COST_RT},
                     ensure_ascii=False)
    desc = (f"[{exp.get('universe_label', '')}] {exp['feature']} 상위 1/3 동일가중 롱 온리 − 유니버스(시장별), {exp['h']}거래일, "
            "t+1 거래일 시가 진입, 왕복 비용 차감")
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
         "phase2_framework_description": f"{VERSION} 결정적 러너(bot/alpha_mentions.py)",
         "phase2_review_file": "review.md",
         "metric": PRIMARY,
         "experiment": {"required_files": [], "entry_point": "bot/alpha_mentions.py",
                        "results_dir": "results", "results_file": "metrics.json",
                        "framework_dir": "", "framework_files": []}}
    (ws / "adapter" / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


CRITIC = """## Critic 체크리스트 (코드가 매 실행 재검사)
- C1 t일 데이터는 t+1 거래일 시가부터만(한국·미국). t일 신호로 t일 수익률 예측 금지. 진입일은 시장 달력에서
  다시 계산해 대조한다. 진입 봉이 7일 넘게 멀면(거래정지·상장 전) 버린다.
- C2 coverage flag gap·low·기록 없는 날 = 결측(NaN, 0 아님 — 모든 피처). before = 제외. 롤링 창은 연속 달력.
- C3 정규화·임계값(상위 1/3)은 학습 구간으로만 fit — 확장창 walk-forward, 테스트 = 다음 달.
- C4 기간 분할(달력 전반/후반) 부호 일치 + 연도별·시장별 평균 보고. 편입일 아는 종목만으로 다시.
- C5 피처는 t 이하 창만(7·28일 롤링). C6 왕복 비용 차감. C7 실효 n < 30 은 FLAGGED.
"""


def write_playbook(ws: Path, lines: list[str]):
    body = [f"# Playbook — alpha_mentions", f"_{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST_", "",
            "## 질문", "언급 급증(docs − late_docs)이 이후 수익률을 앞서는가?", "", CRITIC,
            "## 거래비용 가정(왕복)", f"- 국내 {COST_RT['KR']:.2%} · 미국 {COST_RT['US']:.2%}", "",
            "## 누적 교훈", *lines]
    (ws / "playbook.md").write_text("\n".join(body) + "\n", encoding="utf-8")


def _milestone_path(ws: Path, data_end: str) -> Path:
    """데이터가 28일 넘게 늘면 새 번호, 아니면 마지막 번호를 덮어쓴다. 번호 = 파일 이름의 **최댓값**
    (개수로 세면 옛 파일 하나만 지워도 최신 마일스톤을 덮는다 — 독립 리뷰 2026-12-15)."""
    out = ws / "output"
    out.mkdir(parents=True, exist_ok=True)
    nums = [int(m.group(1)) for p in out.glob("04_milestone_*.md")
            if (m := re.fullmatch(r"04_milestone_(\d+)\.md", p.name))]
    state_p = out / ".milestones.json"
    try:
        st = json.loads(state_p.read_text(encoding="utf-8"))
    except Exception:                                          # noqa: BLE001
        st = {}
    n = max(nums, default=0)
    anchor = st.get(str(n))
    if n == 0 or (anchor and (_d(data_end) - _d(anchor)).days >= 28):
        n += 1
        st[str(n)] = data_end
    elif not anchor:
        st[str(n)] = data_end          # 기록이 없던 마지막 번호 — 지금부터 그 번호의 기준일로 센다
    state_p.write_text(json.dumps(st), encoding="utf-8")
    return out / f"04_milestone_{n:03d}.md"


# ── 명령 ───────────────────────────────────────────────────────────────────────
def cmd_map(ws: Path) -> list[str]:
    (ws / "mapping").mkdir(parents=True, exist_ok=True)
    al = universe_aliases()
    with open(ws / "mapping" / "universe_aliases.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["key", "market", "ticker", "yf", "alias", "src", "since"])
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
    names = {e["name"] for e in RUNS}
    for e in RUNS:
        cur = con.execute("SELECT status FROM experiments WHERE name=?", (e["name"],)).fetchone()
        if not cur:
            upsert(con, e, "to_implement")
    # 유니버스를 나누기 전 이름의 행은 지우지 않고 '취소'로(대시보드가 옛 설계를 현재 것처럼 세지 않게)
    con.execute("UPDATE experiments SET status='cancelled', updated_at=? WHERE status!='cancelled' AND name NOT IN ("
                + ",".join("?" * len(names)) + ")", (time.time(), *sorted(names)))
    con.commit()
    con.close()
    if not (ws / "playbook.md").exists():
        write_playbook(ws, ["- (아직 실행 전 — thesis 입력 파일 대기)"])
    return [f"워크스페이스 {ws}: manifest·experiments.db(실험 {len(EXPERIMENTS)}개 × 유니버스 {len(UNIVERSES)} = "
            f"{len(RUNS)}행)·playbook 준비"]


def universe_groups(aliases: list[dict]) -> tuple[dict[str, set], dict[str, date]]:
    """({hold: 보유 종목 키, watch: 관심종목 키}, {관심종목 키: 편입일}). 둘 다인 종목은 양쪽에 들어간다.
    편입일 = 관심종목 saved_date 최소(별칭 행마다 같은 값). 보유 쪽은 편입일을 모른다(매수일 기록 없음)."""
    groups: dict[str, set] = {"hold": set(), "watch": set()}
    since: dict[str, date] = {}
    for a in aliases:
        k = a["key"]
        if a.get("src") == "holding":
            groups["hold"].add(k)
        else:
            groups["watch"].add(k)
            if a.get("since"):
                d = _d(a["since"])
                since[k] = min(since.get(k, d), d)
    return groups, since


def mask_before(feats: dict, since: dict[str, date]) -> dict:
    """관심종목 유니버스: 편입일 전 날의 피처를 결측으로(그 전엔 내 유니버스가 아니었다, Critic H1)."""
    out = {}
    for k, by in feats.items():
        sk = since.get(k)
        out[k] = by if not sk else {d: (v if d >= sk else {f: math.nan for f in v}) for d, v in by.items()}
    return out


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
    al = universe_aliases()
    mapped, _ = build_entity_map(tot, al, load_manual(ws))
    groups, since = universe_groups(al)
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
    ufeats = {"hold": {k: feats[k] for k in feats if k in groups["hold"]},
              "watch": mask_before({k: feats[k] for k in feats if k in groups["watch"]}, since)}
    for e in RUNS:
        audit: list[dict] = []
        try:
            fu = ufeats[e["universe"]]
            res = walk_forward(fu, bars, market_of, days, e["feature"], e["h"], audit=audit)
            res["universe"] = e["universe"]
            res["n_keys"] = len(fu)
            res["no_since_keys"] = 0 if e["universe"] == "hold" else sum(1 for k in fu if k not in since)
            all_audit += audit
            results[e["name"]] = res
            upsert(con, e, "done" if res.get("status") == "ok" else "analyzed", res)
        except Exception as exc:                               # noqa: BLE001
            upsert(con, e, "analyzed", None, f"{type(exc).__name__}: {exc}")
            results[e["name"]] = {"status": "error", "error": str(exc)}
    con.close()
    viol = critic_checks(all_audit, coverage, panel, days)
    checks = {}
    try:
        checks = json.loads((td / "checks.json").read_text(encoding="utf-8"))
    except Exception:                                          # noqa: BLE001
        pass
    data_end = max(days).isoformat()
    report = _report(results, viol, checks, len(panel), len(bars), days, mapped,
                     {u: len(ufeats[u]) for u, _ in UNIVERSES}, excl=excluded_days(coverage))
    _milestone_path(ws, data_end).write_text(report, encoding="utf-8")
    write_playbook(ws, _lessons(results, viol))
    lines.append(f"실행 완료 — 종목 {len(panel)}(시세 {len(bars)} · 못 받음 {len(panel) - len(bars)}) · "
                 f"날짜 {days[0]}~{days[-1]}({_excl_note(excluded_days(coverage))}) · "
                 f"Critic {'✅ 통과' if not viol else f'❌ {len(viol)}건'}")
    return lines


def _fmt(v, f="{:.2f}"):
    return "—" if v is None or (isinstance(v, float) and math.isnan(v)) else f.format(v)


def _excl_note(excl) -> str:
    excl = excl or {}
    parts = [f"before {excl.get('before', 0)}일"]
    if excl.get(BACKFILL):
        parts.append(f"thesis 백필(basis=arrival — 도착일 날짜·추출 시점 엔티티) {excl[BACKFILL]}일")
    return " · ".join(parts) + " 제외"


def _report(results, viol, checks, n_keys, n_bars, days, mapped, ucount=None, *, excl=None):
    L = [f"# Milestone — alpha_mentions", f"_{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST_", "",
         f"- 데이터: {days[0]} ~ {days[-1]} ({len(days)}일, {_excl_note(excl)}) · 매핑 entity {len(mapped)} → 종목 {n_keys}"
         f" (시세 받은 종목 {n_bars})",
         f"- 지표: {PRIMARY['display_name']} — 걷는 방식 확장창 walk-forward(테스트 = 다음 달)",
         f"- 비용(왕복): 국내 {COST_RT['KR']:.2%} · 미국 {COST_RT['US']:.2%}", "",
         "- 전략: 시장마다 따로 — 피처 상위 1/3 동일가중 **롱 온리** − 같은 날 유니버스 동일가중(벤치마크 쪽 비용 없음)",
         "",
         f"- 유니버스(따로 돈다): 보유 {(ucount or {}).get('hold', '—')}종목 · 관심 {(ucount or {}).get('watch', '—')}종목"
         " — 둘 다인 종목은 양쪽에 들어간다",
         "",
         "| 실험 | 유니버스 | 샤프(순) | 초과(bp, 순/총) | IC 평균 | IC t | 적중 | 실효 n | 전반/후반(bp) | KR/US 샤프(n) | 판정 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in RUNS:
        r = results.get(e["name"]) or {}
        if r.get("status") != "ok":
            L.append(f"| {e['name']} | {e['universe_label']} | — | — | — | — | — | — | — | — | "
                     f"{r.get('status')}: {r.get('reason') or r.get('error') or ''} |")
            continue
        verdict = "FLAGGED(표본 부족)" if r["flagged"] else ("기간 일관" if r["split_consistent"] else "기간 불일치")
        L.append(f"| {e['name']} | {e['universe_label']} | {_fmt(r['oos_sharpe_net'])} | {_fmt(r['oos_mean_excess_net_bp'], '{:.1f}')}/"
                 f"{_fmt(r.get('oos_mean_excess_gross_bp'), '{:.1f}')} | "
                 f"{_fmt(r['ic_mean'], '{:.3f}')} | {_fmt(r['ic_t'])} | {_fmt(r['hit_rate'], '{:.0%}')} | {r['eff_n']} | "
                 f"{_fmt(r['first_half_bp'], '{:.1f}')}/{_fmt(r['second_half_bp'], '{:.1f}')} | "
                 f"{_fmt(r.get('KR_oos_sharpe_net'))}({r.get('KR_eff_n') or 0})/"
                 f"{_fmt(r.get('US_oos_sharpe_net'))}({r.get('US_eff_n') or 0}) | {verdict} |")
    ns = next((r.get("no_since_keys") for r in results.values() if r.get("universe") == "watch"), None)
    L += ["", "## 한계(읽을 때 꼭 볼 것)",
          "- **보유 = 사후 유니버스**: 매수일 기록이 없어 전 기간을 쓴다 — 지금 들고 있는 종목은 '언급되고 올라서'"
          " 들어왔을 수 있어 결과가 낙관적으로 기운다. 관심 쪽(편입일 이후만)이 대조군이다.",
          f"- 관심: 편입일(saved_date) 전 날은 결측. 편입일 기록이 없는 종목 {ns if ns is not None else '—'}개는 전 기간을 쓴다.",
          "- 상장폐지·관심 해제 종목은 빠져 있다(생존 편향). entity 매핑은 전 기간 합계·현재 수동 별칭으로 정했다.",
          "- 연율화는 실제 표본 빈도로 했지만 종목 간 상관을 반영하지 않은 실효 n 이다.",
          "", "## Critic 재검사", "✅ C1·C2·C3 위반 없음" if not viol else "❌ 위반:\n" + "\n".join(f"- {v}" for v in viol),
          "", "## thesis checks.json", "```", json.dumps(checks, ensure_ascii=False)[:1500] or "(없음)", "```",
          "", CRITIC]
    return "\n".join(L) + "\n"


def _lessons(results, viol):
    out = []
    if viol:
        out.append(f"- ❌ Critic 위반 {len(viol)}건 — 결과를 쓰기 전에 고쳐야 한다")
    for e in RUNS:
        r = results.get(e["name"]) or {}
        if r.get("status") != "ok":
            out.append(f"- {e['name']}: {r.get('status')} — 판정 불가({r.get('reason') or r.get('error') or ''})")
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
        for name, st, rj, err in con.execute(
                "SELECT name, status, results_json, error FROM experiments ORDER BY id"):
            try:
                j = json.loads(rj) if rj else {}
            except ValueError:
                j = {}
            why = j.get("reason") or err or ""
            L.append(f"    {name}: {st}" + (f" — {j.get('status')}: {why}" if why else ""))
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
    try:                                                       # CLI 는 봇과 달리 .env 를 안 읽는다(#23) — KRX 로그인용
        from dotenv import load_dotenv
        load_dotenv(Path.home() / "stock" / ".env")
    except Exception:                                          # noqa: BLE001
        pass
    sys.exit(main(sys.argv[1:]))
