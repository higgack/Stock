"""알파랩 캠페인 '언급 급증 → 이후 수익률' 준비 스크립트 회귀 (사용자 2026-12-15).

지키는 계약: t일 신호의 진입은 t 보다 엄격히 뒤 첫 거래일 · gap/low 는 0 이 아니라 NaN ·
before 는 제외 · 첫 등장 전 날에 first_seen 을 싣지 않음 · 입력 폴더는 읽기만 ·
manifest 의 metric 이 대시보드 순위 키와 일치.
"""
import importlib.util
import json
import math
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "research/alpha_lab/mentions/prepare.py"


@pytest.fixture(scope="module")
def prep():
    spec = importlib.util.spec_from_file_location("alpha_mentions_prepare", SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _univ(prep):
    return pd.DataFrame({
        "ticker": ["005930.KS", "NVDA", "042700.KQ", "ARM", "AAA", "BBB"],
        "name": ["Samsung Electronics Co., Ltd.", "NVIDIA Corporation", "Hanmi Semiconductor",
                 "Arm Holdings plc", "Twin Inc", "Twin Corp"],
        "name_kr": ["삼성전자", "엔비디아", "(주)한미반도체", None, None, None],
    }).assign(market=lambda d: d["ticker"].map(prep.market_of))


def test_norm_key_strips_corporate_suffixes(prep):
    assert prep.norm_key("Samsung Electronics Co., Ltd.") == prep.norm_key("samsung electronics")
    assert prep.norm_key("(주)한미반도체") == prep.norm_key("한미반도체") == "한미반도체"
    assert prep.norm_key("NVIDIA Corporation") == "nvidia"
    assert prep.norm_key(None) == ""


def test_match_entities_branches(prep):
    m = prep.match_entities(
        ["삼성전자", "Samsung Electronics", "엔비디아", "NVDA", "Nvda", "Arm", "Twin",
         "HBM", "제외할이름", "남의종목"],
        _univ(prep), {"제외할이름": "-", "남의종목": "TSLA"})
    got = dict(zip(m["entity"], zip(m["ticker"], m["matched_by"])))
    assert got["삼성전자"] == ("005930.KS", "name")
    assert got["Samsung Electronics"] == ("005930.KS", "name")
    assert got["NVDA"] == ("NVDA", "ticker")
    assert got["Nvda"][0] is None            # 티커는 원문이 정확히 같을 때만
    assert got["Arm"][0] is None              # 'Arm Holdings' 이름키는 armholdings — 낱말 Arm 과 다르다
    assert got["Twin"] == (None, "ambiguous")  # 두 종목이 같은 키 → 버린다
    assert got["HBM"] == (None, "unmatched")
    assert got["제외할이름"] == (None, "manual_exclude")
    assert got["남의종목"] == (None, "manual_not_in_universe")


def _inputs():
    mentions = pd.DataFrame([
        # date, entity, docs, late, edges, new_links, first_seen
        ("2026-12-03", "삼성전자", 5, 1, 2, 1, "2026-12-03"),   # 목 ok
        ("2026-12-04", "삼성전자", 9, 0, 3, 0, "2026-12-03"),   # 금 gap → NaN
        ("2026-12-04", "Samsung Electronics", 2, 0, 0, 0, "2026-12-04"),
        ("2026-12-01", "삼성전자", 7, 0, 0, 0, "2026-12-01"),   # before → 제외
        ("2026-12-02", "NVDA", 3, 3, 0, 0, "2026-12-02"),
        ("2026-12-03", "한미반도체", 1, 0, 0, 1, "2026-12-03"),
    ], columns=["date", "entity", "docs", "late_docs", "edges", "new_links", "first_seen"])
    coverage = pd.DataFrame({
        "date": ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05"],
        "ingested": [0, 10, 10, 1, 4], "kg_docs": [0, 9, 9, 1, 3], "late_docs": [0, 0, 0, 0, 0],
        "flag": ["before", "ok", "ok", "gap", "low"]})
    prices = pd.DataFrame({
        "date": ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"] * 2,
        "ticker": ["005930.KS"] * 5 + ["NVDA"] * 5,
        "open": [1.0] * 10, "close": [1.0] * 10})
    return mentions, coverage, prices


def test_build_panel_rules(prep):
    mentions, coverage, prices = _inputs()
    univ = _univ(prep)
    match = prep.match_entities(sorted(mentions["entity"].unique()), univ, {})
    p, st = prep.build_panel(mentions, coverage, match, prices, univ)
    p["d"] = p["date"].dt.strftime("%Y-%m-%d")
    row = {(r.d, r.ticker): r for r in p.itertuples()}

    assert "2026-12-01" not in set(p["d"])                    # before 제외
    s3 = row[("2026-12-03", "005930.KS")]
    assert s3.signal == 4 and s3.coverage_flag == "ok"        # docs - late_docs
    assert str(s3.entry_date.date()) == "2026-12-04"          # 엄격히 뒤 첫 거래일
    s4 = row[("2026-12-04", "005930.KS")]
    assert math.isnan(s4.signal) and math.isnan(s4.docs)      # gap 은 0 이 아니라 NaN
    assert str(s4.entry_date.date()) == "2026-12-07"          # 금 → 다음 월요일
    assert math.isnan(row[("2026-12-05", "005930.KS")].signal)  # low 도 NaN
    n2 = row[("2026-12-02", "NVDA")]
    assert n2.signal == 0                                     # late 만 있으면 신호 0
    assert row[("2026-12-03", "NVDA")].signal == 0            # 덮인 날 언급 없음 = 0
    # 첫 등장 전인 날엔 first_seen 이 비어 있어야 한다(미래정보)
    assert pd.isna(row[("2026-12-02", "042700.KQ")].first_seen)
    assert str(row[("2026-12-03", "042700.KQ")].first_seen.date()) == "2026-12-03"
    assert row[("2026-12-04", "005930.KS")].n_entities == 2
    assert st["dropped_before_days"] == 1 and st["nan_days"] == 2


def test_entry_date_none_after_last_session(prep):
    keys = pd.DataFrame({"date": pd.to_datetime(["2026-12-08"]), "ticker": ["NVDA"]})
    _, _, prices = _inputs()
    assert prep.entry_dates(keys, prices).isna().all()


def _fake_alpha_lab(tmp):
    d = tmp / "MSML/projects/alpha-lab/src/alpha_lab/adapters/time_series"
    d.mkdir(parents=True)
    for k in ("phase1", "phase2_builder", "phase2_critic", "phase2_tester",
              "phase3_strategist", "phase3_worker_implement", "phase3_worker_analyze",
              "phase3_reporter", "phase3_fixer"):
        (d / f"{k}.md").write_text(f"template {k}")
    return tmp / "MSML/projects/alpha-lab"


def test_main_end_to_end_reads_only(prep, tmp_path):
    al = _fake_alpha_lab(tmp_path)
    ws, thesis = tmp_path / "alpha_mentions", tmp_path / "Thesis/data/alpha"
    uni = tmp_path / "fav.json"
    uni.write_text(json.dumps([{"ticker": t, "name": n, "name_kr": k} for t, n, k in
                               _univ(prep)[["ticker", "name", "name_kr"]].itertuples(index=False)]))
    args = ["--workspace", str(ws), "--thesis-dir", str(thesis), "--universe", str(uni),
            "--alpha-lab-dir", str(al), "--no-prices"]
    # 1) 입력 미생성 — adapter·config·유니버스까지만
    assert prep.main(args) == 0
    man = json.loads((ws / "adapter/manifest.json").read_text())
    assert man["metric"]["primary_metric"] == man["metric"]["extract_key"] == "net_sharpe"
    crit = (ws / "adapter/phase2_critic.md").read_text()
    assert "t+1 open rule" in crit and "Coverage NaN" in crit
    assert (ws / "adapter/phase1.md").read_text() == "template phase1"
    cfg = json.loads((ws / "campaign_config.json").read_text())
    assert Path(cfg["data_path"]).is_absolute() and cfg["data_path"].endswith("data/panel.csv")
    assert not (ws / "data/panel.csv").exists()
    # 2) 입력 생성 후 — 패널, 입력 폴더는 그대로
    mentions, coverage, _ = _inputs()
    thesis.mkdir(parents=True)
    mentions.to_csv(thesis / "mentions_daily.csv", index=False)
    coverage.to_csv(thesis / "coverage.csv", index=False)
    (thesis / "checks.json").write_text('{"ok": true}')
    before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in thesis.iterdir()}
    assert prep.main(args) == 0
    after = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in thesis.iterdir()}
    assert before == after
    panel = pd.read_csv(ws / "data/panel.csv")
    assert set(panel["coverage_flag"]) == {"ok", "gap", "low"}
    rep = json.loads((ws / "data/prepare_report.json").read_text())
    assert rep["mapped_tickers"] == 3 and rep["dropped_before_days"] == 1
    assert (ws / "mapping/entity_match.csv").exists() and (ws / "data/checks.json").exists()


def test_refuses_workspace_inside_thesis(prep, tmp_path):
    thesis = tmp_path / "t"
    assert prep.main(["--workspace", str(thesis / "ws"), "--thesis-dir", str(thesis)]) == 2
    assert not (thesis / "ws").exists()


def test_metrics_named_in_knowledge_match_manifest():
    man = json.loads((SRC.parent / "adapter/manifest.json").read_text())
    dk = (SRC.parent / "adapter/domain_knowledge.md").read_text()
    for k in [man["metric"]["primary_metric"], *man["metric"]["secondary_metrics"]]:
        assert k in dk, k


def test_suffix_stripped_only_as_whole_word(prep):
    # 붙인 뒤 자르면 Visa→vi · Cisco→cis · Costco→cost 가 된다 (리뷰 2026-12-15)
    assert prep.norm_key("Visa Inc.") == "visa"
    assert prep.norm_key("Cisco Systems, Inc.") == "ciscosystems"
    assert prep.norm_key("Costco") == "costco" and prep.norm_key("POSCO") == "posco"
    assert prep.norm_key("Co") == "co"  # 이름 전체가 접미어면 남긴다


def test_short_letter_tickers_need_manual_alias(prep):
    univ = pd.DataFrame({"ticker": ["AI", "MU", "NVDA", "005930.KS"],
                         "name": ["C3.ai, Inc.", "Micron Technology", "NVIDIA", "Samsung"],
                         "name_kr": [None] * 4}).assign(market="US")
    m = prep.match_entities(["AI", "MU", "NVDA", "005930"], univ, {"MU": "MU"})
    got = dict(zip(m["entity"], zip(m["ticker"], m["matched_by"])))
    assert got["AI"] == (None, "short_ticker_needs_manual")
    assert got["MU"] == ("MU", "manual")
    assert got["NVDA"] == ("NVDA", "ticker") and got["005930"] == ("005930.KS", "ticker")


def test_aliases_take_max_not_sum_and_blank_flag_is_unknown(prep):
    univ = _univ(prep)
    mentions = pd.DataFrame([("2026-12-03", "삼성전자", 5, 1, 0, 0, "2026-12-03"),
                             ("2026-12-03", "Samsung Electronics", 3, 0, 0, 0, "2026-12-03"),
                             ("2026-12-04", "삼성전자", 2, 0, 0, 0, "2026-12-03")],
                            columns=["date", "entity", "docs", "late_docs", "edges",
                                     "new_links", "first_seen"])
    coverage = pd.DataFrame({"date": ["2026-12-03", "2026-12-04"], "flag": ["ok", None]})
    match = prep.match_entities(sorted(mentions["entity"].unique()), univ, {})
    p, _ = prep.build_panel(mentions, coverage, match, None, univ)
    r3 = p[(p["date"] == "2026-12-03") & (p["ticker"] == "005930.KS")].iloc[0]
    assert r3.signal == 4 and r3.docs == 5 and r3.docs_sum == 8
    r4 = p[(p["date"] == "2026-12-04") & (p["ticker"] == "005930.KS")].iloc[0]
    assert r4.coverage_flag == "unknown" and math.isnan(r4.signal)


def test_drop_unfinished_uses_market_local_date(prep):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    pr = pd.DataFrame({"date": pd.to_datetime(["2026-12-14", "2026-12-15"] * 2),
                       "ticker": ["005930.KS"] * 2 + ["NVDA"] * 2, "open": 1.0, "close": 1.0})
    # KST 12-15 10:00 = 뉴욕 12-14 20:00 — 한국은 12-15 장중 봉을 버리고 미국은 12-14 를 남긴다
    now = datetime(2026, 12, 15, 10, 0, tzinfo=ZoneInfo("Asia/Seoul"))
    kept = prep.drop_unfinished(pr, now)
    got = {(t, d.strftime("%m-%d")) for t, d in zip(kept["ticker"], kept["date"])}
    assert got == {("005930.KS", "12-14")}
    assert prep.market_of("7203.T") == "JP" and prep.market_of("2330.TW") == "TW"


def test_missing_template_prompt_reports_instead_of_crashing(prep, tmp_path):
    al = _fake_alpha_lab(tmp_path)
    (al / "src/alpha_lab/adapters/time_series/phase3_fixer.md").unlink()
    msg = prep.install_adapter(tmp_path / "ws", al, force=False)
    assert msg.startswith("❌") and "phase3_fixer.md" in msg
    assert not (tmp_path / "ws/adapter").exists()
