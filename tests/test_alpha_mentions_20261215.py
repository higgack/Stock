"""bot.alpha_mentions — 언급 급증 캠페인 러너(합성 데이터만, 2026-12-15)."""
from __future__ import annotations

import csv
import json
import math
import random
import sqlite3
from datetime import date, timedelta

import pytest

from bot import alpha_mentions as am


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


def test_ticker_alias_matches_only_case_exact():
    """3글자 미국 티커 별칭이 정규화로 일반 낱말('Now')을 집어먹지 않는다(사용자 2026-12-15)."""
    al = [{"key": "US:NOW", "market": "US", "ticker": "NOW", "yf": "NOW", "alias": "ServiceNow, Inc.",
           "src": "fav_name"},
          {"key": "US:NOW", "market": "US", "ticker": "NOW", "yf": "NOW", "alias": "NOW", "src": "ticker"}]
    mapped, dropped = am.build_entity_map({"Now": 9, "now": 4, "NOW": 3, "ServiceNow": 2}, al, {})
    assert mapped["NOW"]["key"] == "US:NOW" and mapped["ServiceNow"]["key"] == "US:NOW"
    assert {e for e, _, _ in dropped} == {"Now", "now"}


def _days(n, start=date(2026, 1, 1)):
    return [start + timedelta(days=i) for i in range(n)]


M = {"가나": {"key": "KR:1", "market": "KR", "ticker": "1", "yf": "1.KS"}}


def test_panel_gap_low_missing_nan_before_excluded_absent_zero():
    ds = _days(6)
    cov = {ds[0]: "before", ds[1]: "ok", ds[2]: "gap", ds[3]: "low", ds[5]: "ok"}   # ds[4] 기록 없음
    rows = [{"date": d, "entity": "가나", "docs": 4, "late_docs": 1, "new_links": 2, "first_seen": ds[1]}
            for d in (ds[0], ds[2], ds[3], ds[4], ds[5])]
    panel, days = am.daily_panel(rows, M, cov)
    s = panel["KR:1"]
    assert days == ds[1:] and ds[0] not in s
    assert s[ds[1]]["sig"] == 0.0                     # 행 없음 = 언급 없음
    for d in (ds[2], ds[3], ds[4]):                   # gap·low·기록 없음 = 모든 값 결측(C2, Critic M5·M6)
        assert math.isnan(s[d]["sig"]) and math.isnan(s[d]["nl"]) and s[d]["fs"] is None
    assert s[ds[5]]["sig"] == 3.0                     # docs − late_docs
    assert am.critic_checks([], cov, panel, days) == []
    f = am.build_features(panel, days)
    assert all(math.isnan(v) for v in f["KR:1"][ds[2]].values())


def test_first_seen_uses_only_rows_known_by_that_day():
    """Critic H2: 뒤늦게 온 행이 더 이른 first_seen 을 들고 와도 그 전 날의 값을 바꾸지 않는다."""
    ds = _days(10)
    cov = {d: "ok" for d in ds}
    rows = [{"date": ds[1], "entity": "가나", "docs": 1, "late_docs": 0, "new_links": 0, "first_seen": ds[1]},
            {"date": ds[8], "entity": "가나", "docs": 1, "late_docs": 1, "new_links": 0, "first_seen": ds[0]}]
    panel, days = am.daily_panel(rows, M, cov)
    s = panel["KR:1"]
    assert s[ds[0]]["fs"] is None and s[ds[5]]["fs"] == ds[1] and s[ds[8]]["fs"] == ds[0]


def test_since_masks_days_before_universe_entry():
    """Critic H1: 유니버스 편입 전 날은 결측."""
    ds = _days(10)
    rows = [{"date": d, "entity": "가나", "docs": 2, "late_docs": 0, "new_links": 0, "first_seen": ds[0]} for d in ds]
    panel, _ = am.daily_panel(rows, M, {d: "ok" for d in ds}, {"KR:1": ds[5]})
    assert math.isnan(panel["KR:1"][ds[4]]["sig"]) and panel["KR:1"][ds[5]]["sig"] == 2.0
    al = [{"key": "KR:1", "since": "2026-01-03", "src": "fav_name"}, {"key": "KR:1", "since": "2026-01-02", "src": "fav_name_kr"},
          {"key": "US:H", "since": "2026-01-01", "src": "fav_name"}, {"key": "US:H", "since": None, "src": "holding"},
          {"key": "US:O", "since": None, "src": "holding"}]
    groups, since = am.universe_groups(al)
    assert groups == {"hold": {"US:H", "US:O"}, "watch": {"KR:1", "US:H"}}      # 둘 다인 종목은 양쪽
    assert since == {"KR:1": date(2026, 1, 2), "US:H": date(2026, 1, 1)}
    f = {"KR:1": {date(2026, 1, 1): {"surge": 1.0}, date(2026, 1, 2): {"surge": 2.0}}}
    m = am.mask_before(f, since)
    assert math.isnan(m["KR:1"][date(2026, 1, 1)]["surge"]) and m["KR:1"][date(2026, 1, 2)]["surge"] == 2.0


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


def test_entry_is_next_trading_day_open_and_gap_limit():
    cal = [date(2026, 1, 2), date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 20), date(2026, 1, 21)]
    assert am.entry_exit(cal, date(2026, 1, 2), 1) == (date(2026, 1, 5), date(2026, 1, 6))   # t 당일 봉 제외(C1)
    assert am.entry_exit(cal, date(2026, 1, 6), 1) is None    # 다음 봉이 14일 뒤 — 거래정지 등(Critic L14)
    assert am.entry_exit(cal, date(2026, 1, 20), 1) is None   # 청산 봉 없음


def _synthetic(n_days=260, n_keys=12, seed=1, power=0.01):
    rnd = random.Random(seed)
    days = _days(n_days)
    feats, bars, mk = {}, {}, {}
    for j in range(n_keys):
        k = f"K:{j:03d}"
        mk[k] = "KR" if j % 2 else "US"
        px, b, f = 100.0, {}, {}
        sig = [rnd.random() for _ in days]
        for i, d in enumerate(days):
            f[d] = {"surge": sig[i], "level": 0.0, "newlinks": 0.0, "fresh": 0.0, "surge_raw": sig[i]}
        bar_sigs: list[float] = []
        for i, d in enumerate(days):
            if d.weekday() >= 5:                       # 주말엔 봉이 없다(시장 달력)
                continue
            # 봉 j 의 시가 = 봉 j-1 시가 × (1 + 봉 j-2 날 신호의 효과) — 즉 t 신호가 t+1 시가 → t+2 시가
            # 수익을 만든다(C1 창과 같은 자리)
            drift = power * (bar_sigs[-2] - 0.5) if len(bar_sigs) >= 2 else 0.0
            px *= 1 + drift + rnd.gauss(0, 0.002)
            b[d] = px
            bar_sigs.append(sig[i])
        feats[k], bars[k] = f, b
    return feats, bars, mk, days


def test_walk_forward_detects_real_signal_and_audits_order():
    feats, bars, mk, days = _synthetic()
    audit = []
    r = am.walk_forward(feats, bars, mk, days, "surge", 1, audit=audit)
    assert r["status"] == "ok" and r["oos_sharpe_net"] > 1 and r["ic_mean"] > 0
    assert r["KR_eff_n"] and r["US_eff_n"]
    assert am.critic_checks(audit, {}, {}, []) == []
    assert any(a["kind"] == "fold" for a in audit) and any(a["kind"] == "sample" for a in audit)


def test_samples_never_overlap_or_share_entry():
    """Critic M7: 평일 휴장으로 신호 둘이 같은 진입 봉에 몰리거나 보유 기간이 겹치면 안 된다."""
    feats, bars, mk, days = _synthetic()
    hol = date(2026, 6, 3)                            # 수요일 휴장
    for k in bars:
        bars[k].pop(hol, None)
    for h in (1, 5):
        audit = []
        am.walk_forward(feats, bars, mk, days, "surge", h, audit=audit)
        for m in ("KR", "US"):
            ss = [a for a in audit if a["kind"] == "sample" and a["mk"] == m]
            assert len({a["entry"] for a in ss}) == len(ss)
            assert all(b["entry"] >= a["exit"] for a, b in zip(ss, ss[1:]))


def test_no_pick_counts_as_zero_not_dropped():
    """Critic H3: 임계값을 넘는 종목이 없는 날은 0 으로 센다."""
    feats, bars, mk, days = _synthetic(power=0.0)
    cut = days[200]
    for k in feats:
        for d in days:
            if d >= cut:
                feats[k][d]["surge"] = 0.0             # 테스트 후반엔 아무도 임계값을 못 넘는다
    r = am.walk_forward(feats, bars, mk, days, "surge", 1)
    assert r["no_pick_samples"] > 0


def test_walk_forward_noise_is_not_significant():
    feats, bars, mk, days = _synthetic(seed=7, power=0.0, n_keys=40)
    r = am.walk_forward(feats, bars, mk, days, "surge", 5)
    assert r["status"] == "ok" and abs(r["ic_t"]) < 3


def test_critic_catches_violations():
    bad = am.critic_checks(
        [{"kind": "sample", "mk": "KR", "signal": "2026-01-05", "entry": "2026-01-06", "exit": "2026-01-07",
          "next_bar": "2026-01-05"},                   # 진입이 '다음 봉' 이 아니다
         {"kind": "fold", "mk": "KR", "fold": "2026-02", "fit_max_date": "2026-02-03", "test_min_date": "2026-02-01"}],
        {date(2026, 1, 1): "gap", date(2026, 1, 2): "before"},
        {"k": {date(2026, 1, 1): {"sig": 1.0, "raw": 1.0, "nl": 0.0, "fs": None}}},
        [date(2026, 1, 2)])
    assert any(b.startswith("C1") for b in bad) and any(b.startswith("C3") for b in bad)
    assert sum(b.startswith("C2") for b in bad) == 2


def test_critic_catches_leak_seeded_through_pipeline(monkeypatch):
    """Critic M4: 실제 파이프라인에 '당일 봉 진입' 결함을 심으면 critic_checks 가 잡는다."""
    feats, bars, mk, days = _synthetic()
    monkeypatch.setattr(am, "entry_exit", lambda cal, d, h: (d, cal[cal.index(d) + h]) if d in cal and
                        cal.index(d) + h < len(cal) else None)
    audit = []
    am.walk_forward(feats, bars, mk, days, "surge", 1, audit=audit)
    assert any(b.startswith("C1") for b in am.critic_checks(audit, {}, {}, []))


def test_run_end_to_end_writes_dashboard_files(tmp_path, monkeypatch):
    inp, ws = tmp_path / "in", tmp_path / "ws"
    inp.mkdir()
    monkeypatch.setenv("ALPHA_MENTIONS_INPUT", str(inp))
    feats, bars, mk, days = _synthetic(n_days=200, n_keys=33)
    names = {k: f"회사{i}" for i, k in enumerate(feats)}
    al = [{"key": k, "market": mk[k], "ticker": k.split(":")[1], "yf": k, "alias": names[k],
           "src": "holding" if i % 3 == 0 else "fav_name", "since": None if i % 3 == 0 else days[120].isoformat()}
          for i, k in enumerate(feats)]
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
    assert len(rows) == len(am.RUNS) == 2 * len(am.EXPERIMENTS)
    res = {n: json.loads(r) for n, s, r in rows if r}
    assert any("oos_sharpe_net" in r for r in res.values())
    assert sorted(p.name for p in (ws / "output").glob("04_milestone_*.md")) == ["04_milestone_001.md"]
    rep = (ws / "output" / "04_milestone_001.md").read_text()
    assert "✅ C1·C2·C3 위반 없음" in rep and "사후 유니버스" in rep
    assert {r["universe"] for r in res.values()} == {"hold", "watch"}
    assert {r["n_keys"] for r in res.values() if r["universe"] == "hold"} == {11}
    assert {r["n_keys"] for r in res.values() if r["universe"] == "watch"} == {22}
    assert any(r.get("eff_n") for r in res.values() if r["universe"] == "hold")
    assert any(r.get("eff_n") for r in res.values() if r["universe"] == "watch")
    assert "보유 = 사후 유니버스" in rep
    # 관심 쪽은 편입일(days[120]) 전 신호를 쓰지 않는다 — 보유 쪽은 전 기간
    assert all(r["sample_from"] >= days[120].isoformat() for r in res.values()
               if r["universe"] == "watch" and r.get("status") == "ok")
    assert any(r["sample_from"] < days[120].isoformat() for r in res.values()
               if r["universe"] == "hold" and r.get("status") == "ok")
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
    # 2026-12-23: ⭐ 변화 알림을 보내려고 application 을 넘긴다(계약은 '일일 작업으로 등록' 그대로, #222)
    assert "asyncio.create_task(_periodic_alpha_mentions(application))" in src


def test_bad_day_features_all_nan_even_with_full_window():
    """C2: 창이 다 찼어도 그날 자체가 gap 이면 모든 피처가 결측(롤링 창이 그날을 '값'으로 만들지 않게)."""
    ds = _days(60)
    cov = {d: ("gap" if d == ds[45] else "ok") for d in ds}
    rows = [{"date": d, "entity": "가나", "docs": 3, "late_docs": 0, "new_links": 1, "first_seen": ds[0]} for d in ds]
    panel, days = am.daily_panel(rows, M, cov)
    f = am.build_features(panel, days)["KR:1"]
    assert not math.isnan(f[ds[44]]["surge"]) and not math.isnan(f[ds[46]]["surge"])
    assert all(math.isnan(v) for v in f[ds[45]].values())


def test_critic_c2_checks_every_field_not_only_sig():
    cov = {date(2026, 1, 1): "low"}
    panel = {"k": {date(2026, 1, 1): {"sig": math.nan, "raw": math.nan, "nl": 2.0, "fs": None}}}
    assert any(b.startswith("C2") for b in am.critic_checks([], cov, panel, []))


def test_milestone_number_follows_highest_file_not_count(tmp_path):
    """독립 리뷰 2026-12-15: 옛 마일스톤을 지워도 최신 번호를 덮지 않는다."""
    out = tmp_path / "output"
    out.mkdir()
    (out / "04_milestone_002.md").write_text("x")
    (out / ".milestones.json").write_text(json.dumps({"2": "2026-01-01"}))
    assert am._milestone_path(tmp_path, "2026-01-10").name == "04_milestone_002.md"
    assert am._milestone_path(tmp_path, "2026-02-15").name == "04_milestone_003.md"


def test_old_unsplit_rows_are_cancelled_not_deleted(tmp_path):
    """유니버스를 나누기 전 이름(surge7_28_h1 등)은 지우지 않고 '취소'로 — 대시보드가 옛 설계를 세지 않게."""
    ws = tmp_path / "ws"
    ws.mkdir()
    con = am._db(ws)
    am.upsert(con, am.EXPERIMENTS[0], "to_implement")
    con.close()
    am.cmd_design(ws)
    con = sqlite3.connect(ws / "experiments.db")
    st = dict(con.execute("SELECT name, status FROM experiments"))
    assert st[am.EXPERIMENTS[0]["name"]] == "cancelled"
    assert all(st[r["name"]] == "to_implement" for r in am.RUNS)


def test_short_data_reports_reason_not_bare_no_samples(tmp_path):
    """2026-12-15 VM 첫 실행: 90일 데이터에 7개 전부 'no_samples' 만 찍혀 원인을 못 갈랐다."""
    feats, bars, mk, days = _synthetic(n_days=90)
    r = am.walk_forward(feats, bars, mk, days, "surge", 5)
    assert r["status"] == "too_short"
    assert "신호일" in r["reason"] and "필요 80일" in r["reason"] and "KR" in r["reason"] and "US" in r["reason"]
    ws = tmp_path / "ws"
    ws.mkdir()
    con = am._db(ws)
    am.upsert(con, am.RUNS[0], "analyzed", r)
    con.close()
    out = "\n".join(am.cmd_check(ws))
    assert am.VERSION in out and "too_short: KR: 평일 신호일" in out


def test_fetch_chunks_and_retries_only_missing(monkeypatch):
    """2026-12-15 VM: 411개를 한 번에 물어 105개가 429 — 묶음으로 나누고 못 받은 것만 한 번 더."""
    import sys
    import types
    import pandas as pd
    calls = []

    def download(syms, **kw):
        calls.append(list(syms))
        ok = [s for s in syms if not (s == "B.KS" and len(calls) == 1)]   # 첫 묶음에서 B 만 실패
        if not ok:
            return pd.DataFrame()
        idx = pd.to_datetime(["2026-01-05", "2026-01-06"])
        cols = pd.MultiIndex.from_product([ok, ["Open"]])
        return pd.DataFrame([[1.0] * len(ok), [2.0] * len(ok)], index=idx, columns=cols)
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(download=download))
    monkeypatch.setattr(am, "YF_CHUNK", 2)
    slept = []
    syms = ["A.KS", "B.KS", "C.KS"]
    prog = []
    out = am.fetch_open_bars(syms, date(2026, 1, 1), sleep=slept.append, progress=lambda *a: prog.append(a))
    assert set(out) == set(syms)
    assert prog == [(2, 3, 1, 0), (3, 3, 2, 0), (1, 1, 3, 1)]      # 묶음마다 (진행, 전체, 받음, 재시도)
    assert calls[:2] == [["A.KS", "B.KS"], ["C.KS"]] and calls[2] == ["B.KS"]
    assert am.YF_RETRY_WAIT_SEC in slept


def test_kr_suffix_uses_krx_market_lists(monkeypatch):
    import bot.market as mkt
    monkeypatch.setattr(mkt, "_kr_market_code_sets", lambda: ({"005930"}, {"033170"}))
    assert am.kr_suffix("033170.KS") == "033170.KQ" and am.kr_suffix("005930.KS") == "005930.KS"
    assert am.kr_suffix("NVDA") == "NVDA"


def test_universe_aliases_wires_kr_suffix_fix(monkeypatch):
    """배선: 보유 종목(접미 없음 → .KS 짐작)이 코스닥이면 .KQ 로 묻는다."""
    import bot.holdings_news as hn
    import bot.market as mkt
    import bot.market_favorites as mf
    monkeypatch.setattr(mkt, "_kr_market_code_sets", lambda: ({"005930"}, {"033170", "045970"}))
    monkeypatch.setattr(hn, "universe", lambda *a, **k: ([
        {"key": "KR:033170", "market": "KR", "ticker": "033170", "name": "가상코스닥", "sym": "033170"}], {}))
    monkeypatch.setattr(mf, "_load", lambda *a, **k: [{"ticker": "033170.KS", "name": "x", "saved_date": "2026-07-01"},
                                                      {"ticker": "045970.KS", "name": "y", "saved_date": "2026-07-01"}])
    yfs = {r["yf"] for r in am.universe_aliases()}
    assert yfs == {"033170.KQ", "045970.KQ"}      # 보유 경로·관심종목 경로 둘 다


def test_kr_market_code_sets_remembers_failure(monkeypatch, tmp_path):
    import sys
    import types
    import bot.market as mkt
    calls = []

    def boom(**kw):
        calls.append(kw)
        raise ValueError("Expecting value")
    monkeypatch.setitem(sys.modules, "pykrx", types.SimpleNamespace(stock=types.SimpleNamespace(get_market_ticker_list=boom)))
    monkeypatch.setitem(sys.modules, "pykrx.stock", sys.modules["pykrx"].stock)
    monkeypatch.setattr(mkt, "_kr_codes_fail_at", [])
    monkeypatch.setenv("HOME", str(tmp_path))
    for _ in range(5):
        assert mkt._kr_market_code_sets() == (set(), set())
    assert len(calls) == 1                     # 실패 뒤 10분은 다시 묻지 않는다
    mkt._kr_codes_fail_at[-1] -= mkt._KR_CODES_FAIL_TTL + 1
    mkt._kr_market_code_sets()
    assert len(calls) == 2                     # 지나면 다시 묻는다


def test_backfill_arrival_days_are_split_off(tmp_path):
    """thesis 2026-12-15 백필: coverage 의 basis=arrival 날은 날짜는 도착일·엔티티는 추출 시점이라
    신호 계산에서 before 와 같이 뺀다(축 안에 끼면 결측). 보고서 문구가 뺀 날 수를 말한다."""
    p = tmp_path / "coverage.csv"
    d0 = date(2026, 5, 6)
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "ingested", "kg_docs", "late_docs", "flag", "basis"])
        w.writerow([(d0 - timedelta(days=1)).isoformat(), 0, 0, 0, "before", ""])
        for i in range(3):
            w.writerow([(d0 + timedelta(days=i)).isoformat(), 5, 5, 0, "ok", "arrival"])
        for i in range(3, 6):
            w.writerow([(d0 + timedelta(days=i)).isoformat(), 5, 5, 0, "ok", "Extraction" if i == 3 else ""])
        w.writerow([(d0 + timedelta(days=6)).isoformat(), 5, 5, 0, "ok", "ARRIVAL"])   # 축 안에 낀 백필
        w.writerow([(d0 + timedelta(days=7)).isoformat(), 5, 5, 0, "ok", ""])
    cov = am.load_coverage(p)
    assert cov[d0] == am.BACKFILL and cov[d0 + timedelta(days=3)] == "ok"
    assert am.excluded_days(cov) == {"before": 1, am.BACKFILL: 4}
    mapped = {"회사": {"key": "KR:000001", "market": "KR", "yf": "000001.KS"}}
    rows = [{"date": d0 + timedelta(days=i), "entity": "회사", "docs": 7.0, "late_docs": 0.0, "new_links": 1.0,
             "first_seen": d0} for i in range(8)]
    panel, days = am.daily_panel(rows, mapped, cov)
    assert days[0] == d0 + timedelta(days=3) and days[-1] == d0 + timedelta(days=7)
    ser = panel["KR:000001"]
    assert ser[d0 + timedelta(days=3)]["sig"] == 7.0
    assert math.isnan(ser[d0 + timedelta(days=6)]["sig"])          # 축 안 백필 = 결측
    assert am.critic_checks([], cov, panel, days) == []
    bad = {**panel, "KR:000001": {**ser, d0 + timedelta(days=6): {"sig": 1.0, "raw": 1.0, "nl": 0.0, "fs": None}}}
    assert any("backfill" in v for v in am.critic_checks([], cov, bad, days))
    assert "백필" in am._excl_note(am.excluded_days(cov)) and "4일" in am._excl_note(am.excluded_days(cov))
    assert "백필" not in am._excl_note({"before": 1, am.BACKFILL: 0})
