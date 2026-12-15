"""bot.scripts.alpha_mentions — 언급 급증 캠페인 러너(합성 데이터만, 2026-12-15)."""
from __future__ import annotations

import csv
import json
import math
import random
import sqlite3
from datetime import date, timedelta

import pytest

from bot.scripts import alpha_mentions as am


def test_norm_strips_corporate_tails_only():
    assert am.norm("(주)가나전자") == am.norm("가나전자 주식회사") == "가나전자"
    assert am.norm("Foo Corp.") == am.norm("FOO, Inc.") == "foo"
    assert am.norm("가나전자") != am.norm("가나전자우")      # 유사도 추측 없음


def test_entity_map_exact_ambiguous_manual():
    al = [{"key": "KR:000001", "market": "KR", "ticker": "000001", "yf": "000001.KS", "alias": "가나전자"},
          {"key": "US:FOOX", "market": "US", "ticker": "FOOX", "yf": "FOOX", "alias": "Foo Corp"},
          {"key": "US:BARX", "market": "US", "ticker": "BARX", "yf": "BARX", "alias": "Foo Inc"}]
    mapped, dropped = am.build_entity_map({"가나전자": 5, "foo": 3, "없는회사": 1, "수동": 2}, al,
                                          {am.norm("수동"): "KR:000001"})
    assert mapped["가나전자"]["key"] == "KR:000001" and mapped["수동"]["method"] == "manual"
    reasons = {e: r for e, _, r in dropped}
    assert reasons["foo"].startswith("모호") and reasons["없는회사"] == "유니버스 밖"


def _days(n, start=date(2026, 1, 1)):
    return [start + timedelta(days=i) for i in range(n)]


def test_panel_gap_low_nan_before_excluded_absent_zero():
    ds = _days(5)
    cov = {ds[0]: "before", ds[1]: "ok", ds[2]: "gap", ds[3]: "low", ds[4]: "ok"}
    rows = [{"date": d, "entity": "가나", "docs": 4, "late_docs": 1, "new_links": 0, "first_seen": ds[1]}
            for d in (ds[0], ds[2], ds[3], ds[4])]
    mapped = {"가나": {"key": "KR:1", "market": "KR", "ticker": "1", "yf": "1.KS"}}
    panel, days = am.daily_panel(rows, mapped, cov)
    s = panel["KR:1"]
    assert ds[0] not in s and days == ds[1:]
    assert s[ds[1]]["sig"] == 0.0                     # 행 없음 = 언급 없음
    assert math.isnan(s[ds[2]]["sig"]) and math.isnan(s[ds[3]]["sig"])
    assert s[ds[4]]["sig"] == 3.0                     # docs − late_docs
    assert am.critic_checks([], cov, panel) == []


def test_features_use_only_past_window():
    ds = _days(40)
    ser = {d: {"sig": float(i), "raw": float(i), "nl": 0.0, "fs": ds[0]} for i, d in enumerate(ds)}
    f1 = am.build_features({"k": ser}, ds)
    ser2 = dict(ser)
    for d in ds[30:]:
        ser2[d] = {"sig": 9999.0, "raw": 9999.0, "nl": 0.0, "fs": ds[0]}
    f2 = am.build_features({"k": ser2}, ds)
    assert f1["k"][ds[29]] == f2["k"][ds[29]]         # 미래를 바꿔도 과거 피처 불변(C5)
    assert math.isnan(f1["k"][ds[10]]["surge"])       # 28일 창이 안 차면 NaN


def test_entry_is_next_trading_day_open():
    bars = {date(2026, 1, 2): 100.0, date(2026, 1, 5): 110.0, date(2026, 1, 6): 121.0}
    e, r = am.entry_exit(bars, date(2026, 1, 2), 1)   # t 당일 봉은 쓰지 않는다(C1)
    assert e == date(2026, 1, 5) and abs(r - 0.1) < 1e-12
    assert am.entry_exit(bars, date(2026, 1, 6), 1) is None


def _synthetic(n_days=260, n_keys=12, leak=False, seed=1):
    rnd = random.Random(seed)
    days = _days(n_days)
    feats, bars, mk = {}, {}, {}
    for j in range(n_keys):
        k = f"KR:{j:06d}"
        mk[k] = "KR" if j % 2 else "US"
        px, b, f = 100.0, {}, {}
        sig = [rnd.random() for _ in days]
        for i, d in enumerate(days):
            f[d] = {"surge": sig[i], "level": 0.0, "newlinks": 0.0, "fresh": 0.0, "surge_raw": sig[i]}
            # t 신호가 t+1→t+2 시가 수익을 만든다(설계상 진짜 예측력 — C1 창과 같은 자리)
            drift = 0.01 * (sig[i - 2] - 0.5) if i >= 2 else 0.0   # t 신호 → t+1 시가→t+2 시가
            px *= 1 + drift + rnd.gauss(0, 0.002)
            b[d] = px
        feats[k], bars[k] = f, b
    return feats, bars, mk, days


def test_walk_forward_detects_real_signal_and_audits_order():
    feats, bars, mk, days = _synthetic()
    audit = []
    r = am.walk_forward(feats, bars, mk, days, "surge", 1, audit=audit)
    assert r["status"] == "ok" and r["oos_sharpe_net"] > 1 and r["ic_mean"] > 0
    assert am.critic_checks(audit, {}, {}) == []
    assert any("fit_max_date" in a for a in audit) and any("entry" in a for a in audit)


def test_walk_forward_noise_is_not_significant():
    feats, bars, mk, days = _synthetic(seed=7)
    rnd = random.Random(3)
    for k in feats:                                    # 신호를 수익과 무관한 잡음으로 바꾼다
        for d in feats[k]:
            feats[k][d]["surge"] = rnd.random()
    r = am.walk_forward(feats, bars, mk, days, "surge", 5)
    assert r["status"] == "ok" and abs(r["ic_mean"]) < 0.1


def test_critic_catches_violations():
    bad = am.critic_checks([{"signal": "2026-01-05", "entry": "2026-01-05", "key": "k"},
                            {"fold": "2026-02", "fit_max_date": "2026-02-03", "test_min_date": "2026-02-01"}],
                           {date(2026, 1, 1): "gap"}, {"k": {date(2026, 1, 1): {"sig": 1.0}}})
    assert any(b.startswith("C1") for b in bad) and any(b.startswith("C3") for b in bad)
    assert any(b.startswith("C2") for b in bad)


def test_run_end_to_end_writes_dashboard_files(tmp_path, monkeypatch):
    inp, ws = tmp_path / "in", tmp_path / "ws"
    inp.mkdir()
    monkeypatch.setenv("ALPHA_MENTIONS_INPUT", str(inp))
    feats, bars, mk, days = _synthetic(n_days=200, n_keys=10)
    names = {k: f"회사{i}" for i, k in enumerate(feats)}
    al = [{"key": k, "market": mk[k], "ticker": k.split(":")[1], "yf": k, "alias": names[k], "src": "t"}
          for k in feats]
    monkeypatch.setattr(am, "universe_aliases", lambda: al)
    monkeypatch.setattr(am, "fetch_open_bars", lambda syms, start: {s: bars[s] for s in syms})
    with open(inp / "coverage.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "ingested", "kg_docs", "late_docs", "flag"])
        w.writerow([(days[0] - timedelta(days=1)).isoformat(), 0, 0, 0, "before"])
        for i, d in enumerate(days):
            w.writerow([d.isoformat(), 1, 1, 0, "gap" if i == 50 else "ok"])
    with open(inp / "mentions_daily.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "entity", "docs", "late_docs", "edges", "new_links", "first_seen"])
        for k in feats:
            for d in days:
                w.writerow([d.isoformat(), names[k], int(feats[k][d]["surge"] * 10), 0, 0, 0, days[0].isoformat()])
        w.writerow([days[5].isoformat(), "유니버스밖회사", 3, 0, 0, 0, days[5].isoformat()])
    (inp / "checks.json").write_text(json.dumps({"ok": True}))
    out = am.cmd_run(ws)
    assert any("실행 완료" in x for x in out), out
    man = json.loads((ws / "adapter" / "manifest.json").read_text())
    assert man["metric"]["primary_metric"] == man["metric"]["extract_key"] == "oos_sharpe_net"
    assert man["metric"]["direction"] == "maximize"
    con = sqlite3.connect(ws / "experiments.db")
    rows = con.execute("SELECT name, status, results_json FROM experiments").fetchall()
    assert len(rows) == len(am.EXPERIMENTS)
    res = {n: json.loads(r) for n, s, r in rows if r}
    assert any("oos_sharpe_net" in r for r in res.values())
    assert sorted(p.name for p in (ws / "output").glob("04_milestone_*.md")) == ["04_milestone_001.md"]
    rep = (ws / "output" / "04_milestone_001.md").read_text()
    assert "✅ C1·C2·C3 위반 없음" in rep
    assert (ws / "playbook.md").exists()
    unm = (ws / "mapping" / "unmapped.csv").read_text()
    assert "유니버스밖회사" in unm
    am.cmd_run(ws)                                     # 같은 데이터로 다시 돌면 마일스톤 번호를 늘리지 않는다
    assert len(list((ws / "output").glob("04_milestone_*.md"))) == 1


def test_run_without_input_only_designs(tmp_path, monkeypatch):
    monkeypatch.setenv("ALPHA_MENTIONS_INPUT", str(tmp_path / "none"))
    monkeypatch.setattr(am, "universe_aliases", lambda: [])
    out = am.cmd_run(tmp_path / "ws")
    assert any("입력 대기" in x for x in out)
    assert (tmp_path / "ws" / "adapter" / "manifest.json").exists()
    con = sqlite3.connect(tmp_path / "ws" / "experiments.db")
    assert {s for (s,) in con.execute("SELECT status FROM experiments")} == {"to_implement"}


def test_registered_as_daily_task():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "bot" / "telegram_bot.py").read_text(encoding="utf-8")
    assert "async def _periodic_alpha_mentions" in src
    assert "asyncio.create_task(_periodic_alpha_mentions())" in src
