"""알파랩 캠페인 '언급 급증 → 이후 수익률' 준비 (사용자 2026-12-15).

thesis 봇이 만드는 ~/Thesis/data/alpha/{mentions_daily.csv, coverage.csv, checks.json}
을 **읽기만** 해서 캠페인 워크스페이스(기본 ~/alpha_mentions)에 다음을 만든다.

  adapter/            manifest·도메인 지식·Critic 체크리스트(이 폴더의 adapter/) +
                      설치된 MSML alpha-lab 의 time_series 나머지 프롬프트 — 미리 깔아 두면
                      alpha-lab Phase 0 이 LLM 없이 그대로 쓴다(metric 이 바뀌지 않는다).
  campaign_config.json  run.py --config 에 넘길 설정(data_path 는 절대경로).
  mapping/            관심종목(유니버스) 이름표 · 수동 별칭 · entity→티커 대조 결과.
  data/               panel.csv(date×ticker 신호, gap/low=NaN, before 제외, entry_date)
                      prices.csv · checks.json 사본 · prepare_report.json.

입력 파일이 아직 없으면 adapter·config·유니버스 이름표까지만 만들고 그 사실을 말한다.
다시 돌리면 data/ 와 mapping/entity_match.csv 를 새로 만든다(config·adapter 는 --force 때만).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
ADAPTER_SRC = HERE / "adapter"
OWN_ADAPTER_FILES = ("manifest.json", "domain_knowledge.md", "phase2_critic.md")
TEMPLATE_PROMPTS = ("phase1", "phase2_builder", "phase2_tester", "phase3_strategist",
                    "phase3_worker_implement", "phase3_worker_analyze",
                    "phase3_reporter", "phase3_fixer")
NAN_FLAGS = {"gap", "low"}
DROP_FLAGS = {"before"}
COUNT_COLS = ("docs", "late_docs", "edges", "new_links")

_CORP_RE = re.compile(r"(주식회사|\(주\)|㈜|\(유\)|유한회사)")
_SUFFIXES = {"incorporated", "inc", "corporation", "corp", "company", "co", "limited", "ltd",
             "plc", "sa", "ag", "nv", "se", "llc", "lp"}
# 시장 → (접미어, 현지 시간대). 접미어 없는 티커는 US.
_MARKETS = {"KR": ((".KS", ".KQ"), "Asia/Seoul"), "JP": ((".T",), "Asia/Tokyo"),
            "TW": ((".TW", ".TWO"), "Asia/Taipei"), "HK": ((".HK",), "Asia/Hong_Kong"),
            "CN_A": ((".SS", ".SZ"), "Asia/Shanghai")}
KST = ZoneInfo("Asia/Seoul")


def norm_key(s) -> str:
    """이름 대조용 키 — 대소문자·공백·문장부호·법인 접미어를 걷는다.

    접미어는 **낱말 단위**로만 뗀다 — 붙인 뒤에 자르면 'Visa'→'vi'·'Cisco'→'cis' 가 된다.
    """
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    t = unicodedata.normalize("NFKC", str(s)).lower()
    t = _CORP_RE.sub(" ", t)
    toks = [w for w in re.split(r"[^\w]+", t) if w]
    while len(toks) > 1 and toks[-1] in _SUFFIXES:  # "Co., Ltd." 처럼 겹친다
        toks.pop()
    return "".join(toks)


def market_of(ticker: str) -> str:
    t = str(ticker).upper()
    for mk, (sufs, _tz) in _MARKETS.items():
        if t.endswith(sufs):
            return mk
    return "US" if "." not in t else "other"


def market_tz(market: str) -> ZoneInfo:
    if market in _MARKETS:
        return ZoneInfo(_MARKETS[market][1])
    return ZoneInfo("America/New_York" if market == "US" else "UTC")


# ── 유니버스 · 매핑 ──────────────────────────────────────────────────────────
def load_universe(path: Path) -> pd.DataFrame:
    """관심종목 JSON(list[dict]) 또는 CSV(ticker,name,name_kr)."""
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str)
    else:
        raw = json.loads(path.read_text(encoding="utf-8"))
        df = pd.DataFrame(raw if isinstance(raw, list) else raw.get("favorites", []))
    for c in ("ticker", "name", "name_kr"):
        if c not in df.columns:
            df[c] = None
    df = df[df["ticker"].notna() & (df["ticker"].astype(str).str.strip() != "")]
    df = df.assign(ticker=df["ticker"].astype(str).str.strip())
    df = df.drop_duplicates("ticker")[["ticker", "name", "name_kr"]].reset_index(drop=True)
    df["market"] = df["ticker"].map(market_of)
    return df


def load_manual(path: Path) -> dict[str, str]:
    """수동 별칭(entity,ticker) — ticker '-' 는 '이 이름은 버린다'."""
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str).dropna(subset=["entity", "ticker"])
    return {str(e).strip(): str(t).strip() for e, t in zip(df["entity"], df["ticker"])}


def build_alias(univ: pd.DataFrame) -> tuple[dict[str, str], set[str]]:
    """정규화 이름키 → 티커. 두 종목이 같은 키를 가지면 모호 — 버리고 따로 센다."""
    seen: dict[str, set[str]] = {}
    for r in univ.itertuples():
        for nm in (r.name, r.name_kr):
            k = norm_key(nm)
            if len(k) >= 2:
                seen.setdefault(k, set()).add(r.ticker)
    alias = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
    return alias, {k for k, v in seen.items() if len(v) > 1}


def match_entities(entities, univ: pd.DataFrame, manual: dict[str, str]) -> pd.DataFrame:
    alias, ambiguous = build_alias(univ)
    tickers = set(univ["ticker"])
    base = {}
    for t in tickers:  # 티커 자체(005930 · NVDA)는 원문이 정확히 같을 때만 — 'Arm'≠'ARM'
        b = t.split(".")[0]
        if len(b) >= 2:
            base.setdefault(b, set()).add(t)
    # 숫자가 없는 3자 이하 티커(AI·ON·NOW·MU)는 일반 낱말과 겹친다 — 자동으로 붙이지 않고
    # 사람이 manual_aliases.csv 로 정하게 후보로만 남긴다.
    short = {b for b in base if len(b) <= 3 and not any(ch.isdigit() for ch in b)}
    rows = []
    for e in entities:
        es = str(e).strip()
        if es in manual:
            t = manual[es]
            rows.append((e, None if t == "-" else t, "manual_exclude" if t == "-" else "manual"))
            continue
        k = norm_key(es)
        if k in alias:
            rows.append((e, alias[k], "name"))
        elif k in ambiguous:
            rows.append((e, None, "ambiguous"))
        elif es in short:
            rows.append((e, None, "short_ticker_needs_manual"))
        elif es in base and len(base[es]) == 1:
            rows.append((e, next(iter(base[es])), "ticker"))
        else:
            rows.append((e, None, "unmatched"))
    out = pd.DataFrame(rows, columns=["entity", "ticker", "matched_by"])
    bad = out["ticker"].notna() & ~out["ticker"].isin(tickers)
    out.loc[bad, "matched_by"] = "manual_not_in_universe"
    out.loc[bad, "ticker"] = None
    return out


# ── 패널 ─────────────────────────────────────────────────────────────────────
def build_panel(mentions: pd.DataFrame, coverage: pd.DataFrame, match: pd.DataFrame,
                prices: pd.DataFrame | None, univ: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    m = mentions.copy()
    m["date"] = pd.to_datetime(m["date"]).dt.normalize()
    for c in COUNT_COLS:
        m[c] = pd.to_numeric(m.get(c), errors="coerce")
    m = m.merge(match[match["ticker"].notna()][["entity", "ticker"]], on="entity", how="inner")
    m["signal"] = m["docs"] - m["late_docs"].fillna(0)
    m["first_seen"] = pd.to_datetime(m.get("first_seen"), errors="coerce")
    # 한 종목의 여러 이름(삼성전자·Samsung Electronics)은 문서 id 가 없어 중복을 못 걷는다 —
    # 합치면 두 이름을 다 쓴 문서가 두 번 세어져 신호가 '별칭 수'를 따라간다. 최댓값(하한)을 쓰고
    # 합계는 docs_sum 으로 따로 싣는다.
    agg = m.groupby(["date", "ticker"]).agg(
        signal=("signal", "max"), docs=("docs", "max"), late_docs=("late_docs", "max"),
        edges=("edges", "max"), new_links=("new_links", "max"), docs_sum=("docs", "sum"),
        n_entities=("entity", "nunique")).reset_index()
    first = m.groupby("ticker")["first_seen"].min()

    cov = coverage.copy()
    cov["date"] = pd.to_datetime(cov["date"]).dt.normalize()
    cov["flag"] = cov["flag"].fillna("").astype(str).str.strip().str.lower()
    cov.loc[cov["flag"] == "", "flag"] = "unknown"   # 분류 안 된 날은 '덮인 날' 이 아니다
    cov = cov.drop_duplicates("date", keep="last")
    flag_by_date = dict(zip(cov["date"], cov["flag"]))
    unknown_dates = sorted(set(agg["date"]) - set(flag_by_date))

    dates = sorted((set(flag_by_date) | set(unknown_dates)))
    dates = [d for d in dates if flag_by_date.get(d, "unknown") not in DROP_FLAGS]
    tickers = sorted(set(match["ticker"].dropna()))
    grid = pd.MultiIndex.from_product([dates, tickers], names=["date", "ticker"]).to_frame(index=False)
    p = grid.merge(agg, on=["date", "ticker"], how="left")
    p["coverage_flag"] = p["date"].map(lambda d: flag_by_date.get(d, "unknown"))
    nan_day = p["coverage_flag"].isin(NAN_FLAGS | {"unknown"})
    ok = ~nan_day
    for c in ("signal", "docs_sum") + COUNT_COLS:
        p.loc[ok, c] = p.loc[ok, c].fillna(0)      # 덮인 날의 '언급 없음' 은 0
        p.loc[nan_day, c] = float("nan")             # gap/low/모름 은 결측 — 0 아님
    p["n_entities"] = p["n_entities"].fillna(0).astype(int)
    fs = p["ticker"].map(first)
    p["first_seen"] = fs.where(fs <= p["date"])  # 아직 등장 전인 날에 첫 등장일을 알면 미래정보
    p["market"] = p["ticker"].map(dict(zip(univ["ticker"], univ["market"])))
    p["entry_date"] = entry_dates(p[["date", "ticker"]], prices)
    p = p[["date", "ticker", "market", "signal", "docs", "late_docs", "edges", "new_links",
           "docs_sum", "first_seen", "n_entities", "coverage_flag", "entry_date"]]
    stats = {
        "panel_rows": int(len(p)), "tickers": len(tickers), "days": len(dates),
        "nan_days": int(p.loc[nan_day, "date"].nunique()),
        "unknown_flag_dates": [d.strftime("%Y-%m-%d") for d in unknown_dates][:20],
        "dropped_before_days": int(sum(1 for f in flag_by_date.values() if f in DROP_FLAGS)),
        "rows_without_entry_date": int(p["entry_date"].isna().sum()),
    }
    return p, stats


def entry_dates(keys: pd.DataFrame, prices: pd.DataFrame | None) -> pd.Series:
    """각 (date,ticker) 의 진입 세션 = 그 종목 시장의 거래일 중 date 보다 **엄격히 뒤** 첫날.

    KST 로 t일에 안 정보 — KR 은 t+1 거래일 09:00 시가, US 는 미국 날짜 t+1 세션 시가
    (KST 로는 t+1 22:30~23:30) 라 둘 다 t일이 끝난 뒤다.
    """
    out = pd.Series([pd.NaT] * len(keys), index=keys.index, dtype="datetime64[ns]")
    if prices is None or prices.empty:
        return out
    pr = prices.copy()
    pr["date"] = pd.to_datetime(pr["date"]).dt.normalize()
    sessions = {t: g["date"].drop_duplicates().sort_values().to_numpy()
                for t, g in pr.dropna(subset=["open"]).groupby("ticker")}
    for t, idx in keys.groupby("ticker").groups.items():
        s = sessions.get(t)
        if s is None or not len(s):
            continue
        d = keys.loc[idx, "date"].to_numpy(dtype="datetime64[ns]")
        pos = s.searchsorted(d, side="right")
        vals = [s[i] if i < len(s) else pd.NaT for i in pos]
        out.loc[idx] = pd.to_datetime(vals)
    return out


def drop_unfinished(prices: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    """그 시장 현지 날짜로 오늘 이후의 봉을 버린다 — 장중이면 시가·종가가 확정이 아니다.

    다음 실행이 확정된 봉을 받는다. 시간대는 티커 접미어의 시장에서.
    """
    if prices.empty:
        return prices
    now = now or datetime.now(tz=KST)
    mk = prices["ticker"].map(market_of)
    today = {m: pd.Timestamp(now.astimezone(market_tz(m)).date()) for m in set(mk)}
    keep = pd.to_datetime(prices["date"]) < mk.map(today)
    return prices[keep].reset_index(drop=True)


def fetch_prices(tickers, start: datetime) -> tuple[pd.DataFrame, list[str]]:
    import yfinance as yf
    frames, failed = [], []
    for t in tickers:
        try:
            h = yf.Ticker(t).history(start=start.strftime("%Y-%m-%d"), auto_adjust=True)
        except Exception as e:  # noqa: BLE001 — 실패는 목록으로 남긴다
            failed.append(f"{t}: {type(e).__name__}")
            continue
        if h is None or h.empty:
            failed.append(f"{t}: 빈 응답")
            continue
        h = h.reset_index()
        frames.append(pd.DataFrame({
            "date": pd.to_datetime(h["Date"]).dt.tz_localize(None).dt.normalize(),
            "ticker": t, "open": h["Open"], "close": h["Close"]}))
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["date", "ticker", "open", "close"])
    return drop_unfinished(df), failed


# ── 어댑터 · 설정 ────────────────────────────────────────────────────────────
def find_alpha_lab(explicit: str | None) -> Path | None:
    cands = [Path(explicit).expanduser()] if explicit else [
        Path.home() / p for p in ("MSML/projects/alpha-lab", "alpha-lab", "alpha_lab",
                                  "src/MSML/projects/alpha-lab")]
    for c in cands:
        if (c / "src/alpha_lab/adapters/time_series/phase1.md").exists():
            return c
    return None


def install_adapter(ws: Path, alpha_lab: Path | None, *, force: bool) -> str:
    dst = ws / "adapter"
    mine = json.loads((ADAPTER_SRC / "manifest.json").read_text(encoding="utf-8"))
    if (dst / "manifest.json").exists() and not force:
        cur = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
        if cur.get("metric") != mine["metric"]:
            return "⚠️ 기존 adapter 의 metric 이 이 캠페인과 다릅니다 — 덮으려면 --force"
        return "✅ adapter 이미 있음(그대로 둠)"
    if alpha_lab is None:
        return ("❌ MSML alpha-lab 위치를 못 찾았습니다 — --alpha-lab-dir <…/projects/alpha-lab> "
                "로 알려 주세요(나머지 프롬프트 8개를 그 판에서 복사합니다)")
    tpl = alpha_lab / "src/alpha_lab/adapters/time_series"
    lack = [f"{k}.md" for k in TEMPLATE_PROMPTS if not (tpl / f"{k}.md").exists()]
    if lack:
        return f"❌ {tpl} 에 템플릿이 없습니다: {', '.join(lack)} — 그 alpha-lab 판을 확인해 주세요"
    dst.mkdir(parents=True, exist_ok=True)
    for k in TEMPLATE_PROMPTS:
        shutil.copy2(tpl / f"{k}.md", dst / f"{k}.md")
    for f in OWN_ADAPTER_FILES:
        shutil.copy2(ADAPTER_SRC / f, dst / f)
    return f"✅ adapter 설치({alpha_lab} 의 time_series 프롬프트 + 이 캠페인 파일 3개)"


def campaign_config(ws: Path, thesis: Path, *, provider: str, model: str) -> dict:
    d = ws / "data"
    return {
        "data_path": str(d / "panel.csv"),
        "description": (
            "Daily company-mention panel built from the user's own information feed "
            "(reports, news, telegram). One row per (date, ticker): date = KST day the user "
            "learned of the documents; signal = docs - late_docs (NaN on coverage gap/low days, "
            "0 on covered days without mention); entry_date = first trading session strictly "
            f"after date. Prices: {d / 'prices.csv'} (date,ticker,open,close; adjusted). "
            f"Entity mapping: {ws / 'mapping' / 'entity_match.csv'}. Source checks: "
            f"{d / 'checks.json'}. Raw source (read-only, never modify): {thesis}."),
        "target": (
            "Test whether mention surges (e.g. 7-day/28-day signal ratio, new_links, days since "
            "first_seen) lead subsequent returns measured from the open of entry_date "
            "(1/5/20 sessions). Walk-forward, train-only fitting, one cross-section per market "
            "(column market: KR/US/JP/TW/HK/CN_A/other), net of trading costs (assumed round "
            "trip: US 0.10%, every other market 0.30%; report 0x/1x/2x). "
            "Report sub-period robustness. 'No edge after costs' is an acceptable answer."),
        "provider": provider, "model": model, "reasoning_effort": "medium",
        "domain": "",
        "pipeline": {
            "phases": ["phase1", "phase2", "phase3"], "max_fix_iterations": 3,
            "phase3": {"executor": "local", "max_experiments": 20, "worker_count": 2,
                       "strategist_interval": 300, "report_interval": 5, "gpu_ids": [],
                       "cpu_enabled": True, "cpu_max_parallel": 2,
                       "cpu_time_limit_seconds": 3600, "time_limit_seconds": 3600,
                       "convergence_threshold": 10, "python_executable": ""},
        },
    }


def _inside(p: Path, root: Path) -> bool:
    try:
        p.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _provenance(p: Path) -> dict:
    st = p.stat()
    return {"path": str(p), "bytes": st.st_size,
            "mtime_kst": datetime.fromtimestamp(st.st_mtime, tz=KST).strftime("%Y-%m-%d %H:%M:%S")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workspace", default="~/alpha_mentions")
    ap.add_argument("--thesis-dir", default="~/Thesis/data/alpha")
    ap.add_argument("--universe", default="~/.tradingagents/market_favorites.json")
    ap.add_argument("--alpha-lab-dir", default=None)
    ap.add_argument("--provider", default="openai")
    ap.add_argument("--model", default="gpt-5.2")
    ap.add_argument("--no-prices", action="store_true", help="주가 내려받기 생략(테스트용)")
    ap.add_argument("--force", action="store_true", help="adapter·config 를 덮어쓴다")
    a = ap.parse_args(argv)

    ws = Path(a.workspace).expanduser()
    thesis = Path(a.thesis_dir).expanduser()
    if _inside(ws, thesis) or _inside(thesis, ws) or _inside(ws, Path.home() / "Thesis"):
        print(f"❌ 워크스페이스({ws})가 thesis 데이터 폴더와 겹칩니다 — 입력은 읽기만 합니다.")
        return 2
    print(f"alpha_mentions prepare · {sys.executable} · workspace={ws}")
    for sub in ("mapping", "data"):
        (ws / sub).mkdir(parents=True, exist_ok=True)

    msg = install_adapter(ws, find_alpha_lab(a.alpha_lab_dir), force=a.force)
    print(msg)
    cfg_path = ws / "campaign_config.json"
    if not cfg_path.exists() or a.force:
        cfg_path.write_text(json.dumps(campaign_config(ws, thesis, provider=a.provider,
                                                       model=a.model), ensure_ascii=False,
                                       indent=2), encoding="utf-8")
        print(f"✅ config: {cfg_path}")
    else:
        print(f"✅ config 이미 있음(그대로 둠): {cfg_path}")

    uni_path = Path(a.universe).expanduser()
    if not uni_path.exists():
        print(f"❌ 유니버스 파일이 없습니다: {uni_path}")
        return 2
    univ = load_universe(uni_path)
    univ.to_csv(ws / "mapping" / "universe.csv", index=False)
    manual_path = ws / "mapping" / "manual_aliases.csv"
    if not manual_path.exists():
        manual_path.write_text("entity,ticker\n", encoding="utf-8")
    print(f"✅ 유니버스 {len(univ)}종목 → mapping/universe.csv "
          f"({' · '.join(f'{k} {v}' for k, v in univ['market'].value_counts().items())})")

    men_p, cov_p, chk_p = (thesis / "mentions_daily.csv", thesis / "coverage.csv",
                           thesis / "checks.json")
    missing = [p.name for p in (men_p, cov_p) if not p.exists()]
    if missing:
        print(f"⏳ 입력 미생성: {', '.join(missing)} — 매핑 표·adapter·config 까지만 만들었습니다. "
              "thesis 과거 데이터 적재가 끝나면 같은 명령을 다시 돌리세요.")
        return 0 if "❌" not in msg else 1

    mentions = pd.read_csv(men_p)
    coverage = pd.read_csv(cov_p)
    for need, df, nm in ((("date", "entity", "docs", "late_docs"), mentions, men_p.name),
                         (("date", "flag"), coverage, cov_p.name)):
        lack = [c for c in need if c not in df.columns]
        if lack:
            print(f"❌ {nm} 에 열이 없습니다: {lack} (있는 열: {list(df.columns)})")
            return 2
    match = match_entities(sorted(mentions["entity"].dropna().unique()), univ,
                           load_manual(manual_path))
    match.to_csv(ws / "mapping" / "entity_match.csv", index=False)
    vol = mentions.groupby("entity")["docs"].sum()
    um = match[match["matched_by"].isin(["unmatched", "ambiguous",
                                         "short_ticker_needs_manual"])].assign(
        docs_total=lambda d: d["entity"].map(vol)).sort_values("docs_total", ascending=False)
    um.head(300).to_csv(ws / "mapping" / "unmatched_top.csv", index=False)

    prices, failed = None, []
    tickers = sorted(match["ticker"].dropna().unique())
    if not a.no_prices and tickers:
        start = min(pd.to_datetime(coverage["date"]).min(),
                    pd.to_datetime(mentions["date"]).min()) - timedelta(days=10)
        prices, failed = fetch_prices(tickers, start.to_pydatetime())
        prices.to_csv(ws / "data" / "prices.csv", index=False)
    panel, stats = build_panel(mentions, coverage, match, prices, univ)
    panel.to_csv(ws / "data" / "panel.csv", index=False, date_format="%Y-%m-%d")
    checks = None
    if chk_p.exists():
        shutil.copy2(chk_p, ws / "data" / "checks.json")
        try:
            checks = json.loads(chk_p.read_text(encoding="utf-8"))
        except ValueError as e:
            checks = {"_unreadable": str(e)}
    report = {
        "built_at_kst": datetime.now(tz=KST).strftime("%Y-%m-%d %H:%M:%S"),
        "inputs": [_provenance(p) for p in (men_p, cov_p, chk_p) if p.exists()],
        "universe": len(univ), "entities": int(len(match)),
        "matched_by": match["matched_by"].value_counts().to_dict(),
        "mapped_tickers": len(tickers), "price_failed": failed,
        "coverage_flags": coverage["flag"].fillna("").astype(str).str.lower()
                                          .value_counts().to_dict(),
        "checks_keys": list(checks)[:30] if isinstance(checks, dict) else None,
        **stats,
    }
    (ws / "data" / "prepare_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"✅ entity {len(match)}개 중 매핑 {match['ticker'].notna().sum()}개 → {len(tickers)}종목 "
          f"(사유별 {report['matched_by']}) · 못 맞춘 상위는 mapping/unmatched_top.csv")
    print(f"✅ panel {stats['panel_rows']}행 · {stats['days']}일 · 결측(gap/low/모름)일 "
          f"{stats['nan_days']} · before 제외 {stats['dropped_before_days']}일 · "
          f"진입일 없음 {stats['rows_without_entry_date']}행")
    if failed:
        print(f"⚠️ 주가 못 받은 {len(failed)}종목: {', '.join(failed[:10])}")
    if stats["unknown_flag_dates"]:
        print(f"⚠️ coverage.csv 에 없는 날짜(결측 처리): {stats['unknown_flag_dates'][:5]}")
    return 0 if "❌" not in msg else 1


if __name__ == "__main__":
    sys.exit(main())
