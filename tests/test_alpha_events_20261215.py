"""bot.alpha_events — 이벤트 스터디 엔진 + ① DART 캠페인(합성 데이터만, 2026-12-15)."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta

import pytest

from bot import alpha_events as ae


def _cal(n=120, start=date(2026, 1, 1)):
    return [start + timedelta(days=i) for i in range(n) if (start + timedelta(days=i)).weekday() < 5]


def _bars(cal, f):
    return {d: f(i) for i, d in enumerate(cal)}


def test_entry_is_next_bench_bar_and_excess_vs_bench():
    cal = _cal(30)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 * (1.01 ** i))}
    ev = [{"date": cal[3], "key": "KR:A", "yf": "A.KS", "group": "g"}]
    audit = []
    rows = ae.event_returns(ev, bars, audit)
    assert rows[0]["entry"] == cal[4]                          # 사건일 당일 봉이 아니라 다음 거래일(E1)
    assert abs(rows[0]["ret"][1] - 0.01) < 1e-9
    assert ae.critic_checks(audit) == []
    assert ae.critic_checks([{"signal": "2026-01-05", "entry": "2026-01-05", "next_bar": "2026-01-05"}])


def test_same_day_events_count_as_one_date_and_cost_deducted():
    cal = _cal(200)
    bench = _bars(cal, lambda i: 100.0)
    bars = {"^KS11": bench}
    evs = []
    for j in range(3):
        bars[f"S{j}.KS"] = _bars(cal, lambda i: 100.0 * (1.02 ** i))
        for d in cal[:40]:
            evs.append({"date": d, "key": f"K{j}", "yf": f"S{j}.KS", "group": "g"})
    rows = ae.event_returns(evs, bars)
    r = ae.summarize(rows, 1)
    assert r["n_events"] == 120 and r["n_dates"] == 40          # 같은 날 3건 = 날짜 1개(E2)
    assert abs(r["mean_excess_net_bp"] - (200 - 30)) < 1e-6     # +2% − 왕복 0.30%(E3)
    assert not r["flagged"]


def test_flagged_and_significance_rules():
    cal = _cal(200)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 * (1.02 ** i) * (1 + 0.001 * (i % 2)))}
    few = ae.event_returns([{"date": d, "key": "A", "yf": "A.KS", "group": "g"} for d in cal[:10]], bars)
    assert ae.summarize(few, 1)["flagged"] is True and ae.summarize(few, 1)["significant"] is False
    many = ae.event_returns([{"date": d, "key": "A", "yf": "A.KS", "group": "g"} for d in cal[:60]], bars)
    r = ae.summarize(many, 1)
    assert r["significant"] is True and r["split_consistent"] is True


def test_dart_events_tone_and_category(tmp_path, monkeypatch):
    from bot import dart_feed as df
    monkeypatch.setattr(df, "_ARCHIVE_DIR", tmp_path)
    (tmp_path / "2026-12-01.json").write_text(json.dumps([
        {"date": "20261201", "stock_code": "005930", "category": "계약", "report_nm": "단일판매·공급계약체결"},
        {"date": "20261201", "stock_code": "", "category": "기타", "report_nm": "x"}]), encoding="utf-8")
    monkeypatch.setattr(df, "significance_info", lambda it: ("r", df.SIG_GOOD))
    evs, info = ae._dart_events()
    assert info == {"files": 1, "items": 2, "no_code": 1}
    assert {e["group"] for e in evs} == {"톤:호재", "분류:계약"}
    assert all(e["date"] == date(2026, 12, 1) and e["key"] == "KR:005930" for e in evs)


def test_run_campaign_writes_alpha_lab_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    cal = _cal(200)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 * (1.01 ** i))}
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": d, "key": "A", "yf": "A.KS", "group": "g"} for d in cal[:60]], {"x": 1})))
    out = ae.run_campaign("t", fetch=lambda syms, start: {s: bars[s] for s in syms if s in bars})
    ws = tmp_path / "t"
    assert "Critic ✅" in out[0]
    man = json.loads((ws / "adapter" / "manifest.json").read_text())
    assert man["metric"]["primary_metric"] == man["metric"]["extract_key"] == "mean_excess_net_bp"
    rows = sqlite3.connect(ws / "experiments.db").execute("SELECT name, status FROM experiments").fetchall()
    assert {n for n, _ in rows} == {"g__h1", "g__h5", "g__h20"}
    assert (ws / "output" / "04_milestone_001.md").exists() and (ws / "playbook.md").exists()
    assert "⭐" in (ws / "playbook.md").read_text()


def test_registered_in_daily_task():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "bot" / "telegram_bot.py").read_text(encoding="utf-8")
    assert "from bot.alpha_events import run_all" in src


def test_research_events_compare_same_broker_previous_target(tmp_path, monkeypatch):
    import bot.market_overview as mo
    monkeypatch.setattr(mo, "_CACHE_DIR", tmp_path)
    (tmp_path / "research").mkdir()
    rows = [{"code": "005930", "broker": "A", "date": "2026-11-01", "target": "100,000", "title": "t1"},
            {"code": "005930", "broker": "A", "date": "2026-11-20", "target": 120000, "title": "t2"},
            {"code": "005930", "broker": "B", "date": "2026-11-21", "target": 90000, "title": "t3"},
            {"code": "005930", "broker": "A", "date": "2026-12-01", "target": 110000, "title": "t4"},
            {"code": "005930", "broker": "A", "date": "2026-12-01", "target": 110000, "title": "t4"}]   # 중복
    (tmp_path / "research" / "kr_2026-12-01.json").write_text(json.dumps({"rows": rows}))
    (tmp_path / "research" / "kr_industry_2026-12-01.json").write_text(json.dumps({"rows": rows}))
    evs, info = ae._research_events()
    g = [(e["date"].isoformat(), e["group"]) for e in evs if e["group"] != "전체 리포트"]
    assert g == [("2026-11-01", "첫 목표가"), ("2026-11-20", "목표가 상향"), ("2026-11-21", "첫 목표가"),
                 ("2026-12-01", "목표가 하향")]       # B 는 A 와 따로 비교
    assert info == {"files": 1, "rows": 4, "with_target": 4}
