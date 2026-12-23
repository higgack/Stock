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
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 * (1.01 ** i)),
            "B.KS": _bars(cal, lambda i: 100.0 + (i % 2))}
    # 판정은 '전체 대비' — 같은 날 다른 사건(B: 제자리)이 있어야 A 가 갈린다(2026-12-16)
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": d, "key": k, "yf": f"{k}.KS", "group": g} for d in cal[:60]
         for k, g in (("A", "g"), ("B", "b"))], {"x": 1})))
    out = ae.run_campaign("t", fetch=lambda syms, start: {s: bars[s] for s in syms if s in bars})
    ws = tmp_path / "t"
    assert "Critic ✅" in out[0]
    man = json.loads((ws / "adapter" / "manifest.json").read_text())
    assert man["metric"]["primary_metric"] == man["metric"]["extract_key"] == "mean_excess_net_bp"
    rows = sqlite3.connect(ws / "experiments.db").execute("SELECT name, status FROM experiments").fetchall()
    assert {n for n, _ in rows} == {f"{g}__h{h}" for g in ("g", "b") for h in (1, 5, 20)}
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


def test_kg_events_use_only_relations_known_by_then(tmp_path, monkeypatch):
    from bot import alpha_mentions as am
    db = tmp_path / "kg.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE edges(id INTEGER PRIMARY KEY, src TEXT, rel TEXT, dst TEXT, doc_id TEXT, confidence REAL, ts TEXT)")
    con.executemany("INSERT INTO edges(src, rel, dst, ts) VALUES (?,?,?,?)", [
        ("가나", "부품 공급", "다라", "2026-01-10T09:00:00"),
        ("가나", "언급", "모름회사", "2026-01-01T09:00:00")])
    con.commit()
    con.close()
    monkeypatch.setenv("THESIS_KG_DB", str(db))
    monkeypatch.setattr(am, "universe_aliases", lambda: [
        {"key": "KR:1", "market": "KR", "ticker": "1", "yf": "A.KS", "alias": "가나", "src": "holding"},
        {"key": "KR:2", "market": "KR", "ticker": "2", "yf": "B.KS", "alias": "다라", "src": "holding"}])
    cal = _cal(40)
    a = {d: 100.0 for d in cal}
    a[cal[3]] = 110.0                                   # cal[2]→cal[3] +10% → 알게 된 날 cal[3] (관계 등록 전)
    a[cal[12]] = 120.0                                  # cal[11]→cal[12] +20% (관계 등록 뒤)
    monkeypatch.setattr(am, "fetch_open_bars", lambda syms, start, **k: {s: a for s in syms})
    evs, info = ae._kg_events()
    got = sorted((e["date"], e["key"], e["group"]) for e in evs)
    assert (cal[12], "KR:2", "연결사 급등 · 공급·거래") in got
    assert all(d >= date(2026, 1, 10) for d, *_ in got)        # 관계를 알기 전 사건은 없다
    assert info["pairs"] == 2 and "_bars" in info
    assert ae.rel_group("competitor of") == "경쟁" and ae.rel_group("CEO") == "기타 관계"


def test_inst_events_lists_and_control(tmp_path, monkeypatch):
    from bot import daily_inst as di
    rec_dir, raw_dir = tmp_path / "records", tmp_path / "raw"
    rec_dir.mkdir(); raw_dir.mkdir()
    monkeypatch.setattr(di, "_REC_DIR", rec_dir)
    monkeypatch.setattr(di, "_RAW_DIR", raw_dir)
    rec = {"ver": di.REC_VER, "date": "2026-12-01", "tiers": [
        {"key": "big", "label": "시가총액 1조 이상",
         "lists": {"strength": [{"t": "000001.KS", "n": "a"}], "turn": None, "streak": []}}]}
    (rec_dir / "2026-12-01.json").write_text(json.dumps(rec), encoding="utf-8")
    (rec_dir / "2026-12-02.json").write_text(json.dumps(
        {"ver": di.REC_VER, "date": "2026-12-02", "nodata": "missing", "tiers": []}), encoding="utf-8")
    raw = {"date": "2026-12-01", "nets": {"000002.KQ": ["b", -5e9], "000003.KS": ["c", 1e9]},
           "mcap": {"000002": 2e12, "000003": 2e12}}
    (raw_dir / "2026-12-01.json").write_text(json.dumps(raw), encoding="utf-8")
    evs, info = ae._inst_events()
    got = sorted((e["yf"], e["group"]) for e in evs)
    assert ("000001.KS", "순매수 강도 TOP 10 · 시가총액 1조 이상") in got
    assert ("000001.KS", "순매수 강도 TOP 10 · 전체 구간") in got
    assert ("000002.KQ", "대조군 순매도 강도 하위 10 · 시가총액 1조 이상") in got
    assert not any(e["yf"] == "000003.KS" for e in evs)       # 순매수는 대조군이 아니다
    assert all(e["date"] == date(2026, 12, 1) for e in evs)
    assert info == {"records": 1, "nodata": 1, "control_days": 1}


def test_mention_events_top_bottom_and_prereg_phase(tmp_path, monkeypatch):
    import math
    from bot import alpha_mentions as am
    (tmp_path / "mentions_daily.csv").write_text("x", encoding="utf-8")
    (tmp_path / "coverage.csv").write_text("x", encoding="utf-8")
    monkeypatch.setattr(am, "thesis_dir", lambda: tmp_path)
    monkeypatch.setattr(am, "load_mentions", lambda p: [])
    monkeypatch.setattr(am, "load_coverage", lambda p: {})
    monkeypatch.setattr(am, "universe_aliases", lambda: [])
    monkeypatch.setattr(am, "load_manual", lambda ws: {})
    keys = [f"KR:{i:06d}" for i in range(20)]
    monkeypatch.setattr(am, "build_entity_map", lambda t, a, m: (
        {k: {"key": k, "yf": f"{k[3:]}.KS"} for k in keys}, None))
    # 관심 전용 종목 K19 는 편입일(12-16) 전 날이 결측이어야 한다
    monkeypatch.setattr(am, "universe_groups", lambda al: (
        {"hold": set(keys[:19]), "watch": {keys[19]}}, {keys[19]: date(2026, 12, 16)}))
    d1, d2 = date(2026, 12, 15), date(2026, 12, 16)
    monkeypatch.setattr(am, "daily_panel", lambda rows, mapped, cov: ({k: {} for k in keys}, [d1, d2]))
    feats = {k: {d: {"level": float(i), "newlinks": math.nan} for d in (d1, d2)} for i, k in enumerate(keys)}
    monkeypatch.setattr(am, "build_features", lambda panel, days: feats)
    evs, info = ae._mention_events()
    got = {(e["date"], e["key"], e["group"]) for e in evs}
    assert (d1, keys[18], "언급 수준 상위 10% · 탐색(등록 전)") in got      # K19 는 편입 전이라 빠진다
    assert not any(k == keys[19] and d == d1 for d, k, _ in got)
    assert (d2, keys[19], "언급 수준 상위 10% · 확인(등록 후)") in got
    assert (d2, keys[0], "언급 수준 하위 10% · 확인(등록 후)") in got
    assert not any("신규 연결" in g for _, _, g in got)               # 값이 없으면 단면을 만들지 않는다
    assert info["cross_sections"] == 2


def _customs_db(tmp_path, rows):
    import json as _j
    con = sqlite3.connect(tmp_path / "customs.db")
    con.execute("CREATE TABLE mti_series (mti6 TEXT PRIMARY KEY, payload_json TEXT NOT NULL, import_json TEXT, updated_ts REAL)")
    con.executemany("INSERT INTO mti_series VALUES (?,?,NULL,0)",
                    [(k, _j.dumps({"name": n, "industry": "반도체", "months": m}, ensure_ascii=False)) for k, n, m in rows])
    con.commit(); con.close()


def test_export_events_customs_item_yoy_to_curated_companies(tmp_path, monkeypatch):
    """⑥(2026-12-18 교체): 사람이 올린 시각이 아니라 관세청 공표 규약일(익월 15일), 품목→상장사는 수출입
    대시보드의 큐레이션. 한 회사가 같은 달 두 품목에 걸려도 묶음마다 한 번."""
    from trade import mti_companies as mc
    m = {"2025-09": 100, "2025-10": 100, "2026-09": 110, "2026-10": 150, "2026-11": 90, "2025-11": 100}
    _customs_db(tmp_path, [("831110", "디램", m), ("831120", "낸드", {"2025-10": 100, "2026-10": 50}),
                           ("999999", "아무품목", m)])
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ae, "root", lambda: tmp_path / "camp")
    monkeypatch.setattr(ae.am, "kr_suffix", lambda s: s)
    monkeypatch.setattr(mc, "companies_for", lambda n: {"디램": ["삼성전자", "비상장사"], "낸드": ["삼성전자"]}.get(n, []))
    monkeypatch.setattr(mc, "_krx_code", lambda n: {"삼성전자": "005930"}.get(n, ""))
    real_now = ae.datetime.now
    monkeypatch.setattr(ae, "datetime", type("DT", (ae.datetime,), {"now": staticmethod(lambda tz=None: real_now(tz).replace(2026, 12, 10))}))
    evs, info = ae._export_events()
    got = {(e["key"], e["date"], e["group"]) for e in evs}
    assert ("KR:005930", date(2026, 11, 15), "품목 수출 YoY ≥ +20% · 탐색(과거)") in got      # 디램 10월 +50%
    assert ("KR:005930", date(2026, 11, 15), "품목 수출 YoY < 0 · 탐색(과거)") in got         # 낸드 10월 −50%
    assert ("KR:005930", date(2026, 11, 15), "가속(ΔYoY > 0) · 탐색(과거)") in got            # 디램 +50 vs 9월 +10
    assert ("KR:005930", date(2026, 10, 15), "품목 수출 YoY 0 ~ +20% · 탐색(과거)") in got
    assert sum(1 for e in evs if e["group"] == "전체 품목 · 탐색(과거)" and e["date"] == date(2026, 11, 15)) == 1  # 두 품목 → 한 번
    assert not any(d == date(2026, 12, 15) for _, d, _ in got)               # 11월분은 공표 규약일 전
    assert info["no_company"] == 1 and info["no_code"] == 1 and info["items"] == 3
    # 장부: mti_series 가 다음 스캔에서 옛 달을 잃어도 사건이 남는다
    con = sqlite3.connect(tmp_path / "customs.db"); con.execute("DELETE FROM mti_series"); con.commit(); con.close()
    evs2, _ = ae._export_events()
    assert {(e["key"], e["date"], e["group"]) for e in evs2} == got


def test_matched_yoy_ignores_codes_present_in_only_one_year():
    """HS 개정으로 코드가 바뀐 달: 작년에만 있는 코드 A·올해에만 있는 코드 B 를 합계로 비교하면 가짜 YoY 가 된다."""
    leaves = {"1111111111": {"months": {"2025-01": {"exp_dlr": 100}}},           # 옛 코드
              "2222222222": {"months": {"2026-01": {"exp_dlr": 300}}},           # 새 코드
              "3333333333": {"months": {"2025-01": {"exp_dlr": 50}, "2026-01": {"exp_dlr": 60}}},
              "4444444444": {"months": {"2025-01": {"exp_dlr": 9}, "2026-01": {"exp_dlr": 99}}},  # 기타
              "5555555555": {"months": {"2025-01": {"exp_dlr": 9}, "2026-01": {"exp_dlr": 99}}}}  # 연계표 밖
    hsk = {"1111111111": ("831110", "반도체", ""), "2222222222": ("831110", "반도체", ""),
           "3333333333": ("831110", "반도체", ""), "4444444444": ("999999", "기타", "")}
    tot, yoy = ae.matched_yoy(leaves, hsk, "기타")
    assert tot == {"831110": {"2025-01": 150, "2026-01": 360}}
    assert abs(yoy["831110"]["2026-01"] - 20.0) < 1e-9                     # 50 → 60 만 비교(합계로는 +140%)


def _xml(rows):
    items = "".join(f"<item><hsCode>{h}</hsCode><statKor>n</statKor><year>{ym.replace('-', '.')}</year>"
                    f"<expDlr>{v}</expDlr></item>" for h, ym, v in rows)
    return f"<response><header><resultCode>00</resultCode></header><body><items>{items}</items></body></response>"


def test_backfill_customs_skips_empty_start_resumes_and_never_bakes_partial(tmp_path, monkeypatch):
    from urllib.parse import parse_qs, urlparse
    from trade import customs_scan as cs, mti_map
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(cs, "CHAPTERS", ["84", "85"])
    monkeypatch.setattr(mti_map, "load_mti", lambda *a, **k: {"8542321010": ("831110", "반도체", "")})
    monkeypatch.setattr(mti_map, "mti_names", lambda *a, **k: {"831110": ("디램", "반도체")})
    calls, fail = [], {"on": True}

    def fetcher(url):
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        ch, s = q["hsSgn"], q["strtYymm"]
        calls.append((ch, s, q["pageNo"]))
        if s.startswith("2023"):
            return _xml([])                                    # 원천이 안 주는 앞 구간
        if ch == "84" and fail["on"]:
            raise OSError("timeout")
        if ch == "85":
            y = int(s[:4])
            return _xml([("8542321010", f"{y}-01", 100 * (y - 2023))])
        return _xml([])
    out = ae.backfill_customs("2023-01", "2025-12", fetcher=fetcher)
    assert out[0].startswith("⚠️") and not ae._ledger_path().exists()      # 84장이 빠지면 쓰지 않는다
    n1 = len(calls)
    fail["on"] = False
    ae._write_ledger({"831110": {"name": "디램", "months": {"2025-01": 999}}})   # 운영 스캔이 이미 준 달
    out = ae.backfill_customs("2023-01", "2025-12", fetcher=fetcher)
    assert out[0].startswith("✅"), out
    assert all(c[0] == "84" or c[1].startswith("2023") for c in calls[n1:])   # 받은 85장은 다시 안 묻는다
    led = json.loads(ae._ledger_path().read_text(encoding="utf-8"))
    assert led["831110"]["months"] == {"2024-01": 100, "2025-01": 999}           # 운영 스캔 값(최신 수정)이 이긴다
    assert abs(led["831110"]["yoy"]["2025-01"] - 100.0) < 1e-9
    out = ae.backfill_customs("2023-01", "2025-12", fetcher=fetcher, budget=0)
    assert out[0].startswith("✅")                                         # 전부 디스크에 있으면 호출 0


def test_backfill_customs_stops_at_call_budget(tmp_path, monkeypatch):
    from trade import customs_scan as cs, mti_map
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(cs, "CHAPTERS", ["01", "02", "85"])
    monkeypatch.setattr(mti_map, "load_mti", lambda *a, **k: {})
    monkeypatch.setattr(mti_map, "mti_names", lambda *a, **k: {})
    n = [0]

    def fetcher(url):
        n[0] += 1
        return _xml([("8542321010", "2025-01", 1)])
    out = ae.backfill_customs("2025-01", "2025-12", fetcher=fetcher, budget=2)
    assert n[0] == 2 and out[0].startswith("⚠️") and any("호출 상한" in o for o in out)
    assert not ae._ledger_path().exists()


def test_backfill_customs_refuses_second_concurrent_run(tmp_path, monkeypatch):
    import fcntl
    import os
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    (tmp_path / "export_yoy").mkdir()
    p = tmp_path / "export_yoy" / ".backfill.lock"
    fd = os.open(p, os.O_RDWR | os.O_CREAT)
    os.write(fd, b"4242")
    fcntl.flock(fd, fcntl.LOCK_EX)                             # 다른 프로세스의 백필이 잡고 있는 상태
    called = []
    try:
        out = ae.backfill_customs("2025-01", "2025-12", fetcher=lambda u: called.append(u))
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)
    assert out[0].startswith("❌ 다른 백필이 이미 실행 중(PID 4242)") and not called
    out = ae.backfill_customs("2025-01", "2025-12", fetcher=lambda u: _xml([]))  # 풀리면 다시 된다
    assert not out[0].startswith("❌ 다른 백필")


def test_export_events_prefer_backfilled_matched_yoy(tmp_path, monkeypatch):
    from trade import mti_companies as mc
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ae, "root", lambda: tmp_path / "camp")
    monkeypatch.setattr(ae.am, "kr_suffix", lambda s: s)
    monkeypatch.setattr(mc, "companies_for", lambda n: ["삼성전자"])
    monkeypatch.setattr(mc, "_krx_code", lambda n: "005930")
    ae._write_ledger({"831110": {"name": "디램", "months": {"2019-01": 100, "2020-01": 300},
                                 "yoy": {"2020-01": -10.0}}})
    evs, _ = ae._export_events()
    got = {(e["date"], e["group"]) for e in evs}
    assert (date(2020, 2, 15), "품목 수출 YoY < 0 · 탐색(과거)") in got       # 합계(+200%)가 아니라 같은 코드끼리
    ae._write_ledger({"831110": {"name": "디램", "months": {"2026-01": 100, "2027-01": 130}}})
    monkeypatch.setattr(ae, "datetime", type("DT", (ae.datetime,), {"now": staticmethod(
        lambda tz=None: ae.datetime(2027, 3, 1, tzinfo=tz))}))
    evs, _ = ae._export_events()
    assert (date(2027, 2, 15), "품목 수출 YoY ≥ +20% · 확인(이후)") in {(e["date"], e["group"]) for e in evs}


def test_export_events_without_customs_db_says_why(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ae, "root", lambda: tmp_path / "camp")
    evs, info = ae._export_events()
    assert evs == [] and "customs.db 없음" in info["missing"]


def test_run_all_shares_bars_across_campaigns(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    cal = _cal(200)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 + i)}
    calls = []

    def fake(syms, start, **kw):
        calls.append((tuple(sorted(syms)), start))
        return {s: bars[s] for s in syms if s in bars}
    monkeypatch.setattr(ae.am, "fetch_open_bars", fake)
    ev = lambda d0: (lambda: ([{"date": d, "key": "A", "yf": s, "group": "g"}      # noqa: E731
                               for d in cal[d0:d0 + 40] for s in ("A.KS", "Z.KS")], {}))
    monkeypatch.setattr(ae, "CAMPAIGNS", {"c1": dict(title="1", question="q", events=ev(20)),
                                          "c2": dict(title="2", question="q", events=ev(30)),
                                          "c3": dict(title="3", question="q", events=ev(0))})
    out = ae.run_all()
    assert len(calls) == 2, calls                       # c2 는 c1 시세를 그대로 쓴다(못 받은 Z.KS 도 다시 안 묻는다)
    assert calls[1][1] < calls[0][1]                    # c3 은 더 이른 날부터 필요해 다시 묻는다
    assert all("시세 붙음 0" not in o for o in out), out



def test_run_campaign_drops_rows_of_bundles_no_longer_produced(tmp_path, monkeypatch):
    """원천·묶음이 바뀐 캠페인(⑥ 나쁜양파 → 관세청)의 옛 줄이 화면에 남으면 지금 재료의 결과처럼 읽힌다."""
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    cal = _cal(200)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 + i)}
    monkeypatch.setattr(ae.am, "fetch_open_bars", lambda syms, start, **kw: {s: bars[s] for s in syms if s in bars})
    monkeypatch.setattr(ae, "CAMPAIGNS", {"c1": dict(title="1", question="q", events=lambda: (
        [{"date": d, "key": "A", "yf": "A.KS", "group": "새 묶음"} for d in cal[20:60]], {}))})
    (tmp_path / "c1").mkdir()
    con = ae.am._db(tmp_path / "c1")
    con.execute("INSERT INTO experiments (name, description, status, created_at, updated_at)"
                " VALUES ('수출 YoY < 0__h5', 'd', 'done', 0, 0)")
    con.commit(); con.close()
    ae.run_campaign("c1")
    con = sqlite3.connect(tmp_path / "c1" / "experiments.db")
    names = {n for (n,) in con.execute("SELECT name FROM experiments")}
    con.close()
    assert names == {f"새 묶음__h{h}" for h in ae.HORIZONS}


def test_summarize_judges_against_same_day_baseline_and_clips():
    d0 = date(2026, 3, 2)
    rows = []
    for i in range(40):
        d = d0 + timedelta(days=i)
        rows.append({"key": "A", "entry": d, "mk": "KR", "group": "g", "ret": {20: 0.05 + 0.001 * (-1) ** i}})
        rows.append({"key": "B", "entry": d, "mk": "KR", "group": "z", "ret": {20: 0.05 - 0.001 * (-1) ** i}})
    base = ae.baseline(rows, 20)
    g = ae.summarize([r for r in rows if r["group"] == "g"], 20, base)
    assert g["mean_excess_net_bp"] > 400                 # 시장 대비는 크게 + 지만
    assert abs(g["vs_base_bp"]) < 20 and not g["significant"]   # 같은 날 다른 사건과 비슷하면 유의 아님
    cal = [d0 + timedelta(days=i) for i in range(30)]
    bars = {"^KS11": {d: 100.0 for d in cal}, "X.KS": {d: (100.0 if i < 2 else 10000.0) for i, d in enumerate(cal)}}
    r = ae.event_returns([{"date": cal[0], "key": "X", "yf": "X.KS", "group": "g"}], bars)
    assert r[0]["ret"][5] == ae.CLIP                    # 시세 오류 한 건이 평균을 +9900% 로 만들지 않게


def test_disk_bar_cache_fills_gaps_across_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ae, "FETCH_BUDGET", 2)
    cal = _cal(120)
    full = {s: _bars(cal, lambda i: 100.0 + i) for s in ("^KS11", "A.KS", "B.KS", "C.KS")}
    asked = []

    def fetch(syms, start):
        asked.append(sorted(syms))
        return {s: full[s] for s in syms}
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": cal[10], "key": k, "yf": f"{k}.KS", "group": "g"} for k in "ABC"], {})))
    ae.run_campaign("t", fetch=fetch)
    ae.run_campaign("t", fetch=fetch)
    assert len(asked[0]) == 2                          # 예산만큼만 묻고
    assert set(asked[1]) | set(asked[0]) == {"^KS11", "A.KS", "B.KS", "C.KS"}   # 다음 실행이 빈자리를 먼저 채운다
    assert len(asked) == 2
    ae.run_campaign("t", fetch=fetch)
    assert len(asked) == 2                             # 같은 날 이미 받은 것은 다시 안 묻는다


def test_disk_bar_cache_asks_never_fetched_before_stale(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ae, "FETCH_BUDGET", 2)
    cal = _cal(120)
    full = {s: _bars(cal, lambda i: 100.0 + i) for s in ("^KS11", "A.KS", "B.KS", "C.KS")}
    ae._disk_save({s: {"start": "2000-01-01", "fetched": "2000-01-01",
                       "bars": {d.isoformat(): v for d, v in full[s].items()}} for s in ("^KS11", "A.KS")})
    asked = []
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": cal[10], "key": k, "yf": f"{k}.KS", "group": "g"} for k in "ABC"], {})))
    ae.run_campaign("t", fetch=lambda syms, start: asked.append(sorted(syms)) or {s: full[s] for s in syms})
    assert asked == [["B.KS", "C.KS"]]                 # 한 번도 못 받은 것이 오래된 것보다 먼저


def test_market_aliases_kr_listed_only_and_us_classes():
    """⑦ 전 시장 별칭: 국내는 지금 상장(KRX 목록)만·스팩·같은 이름 다른 회사 제외, 미국은 ETF 제외·복수 클래스 한 회사."""
    from bot import alpha_mentions as am
    kr = {"삼성전자": [{"name": "삼성전자", "stock_code": "005930"}],
          "에코프로": [{"name": "에코프로", "stock_code": "086520"}],
          "폐지회사": [{"name": "폐지회사", "stock_code": "999990"}],
          "하나스팩1호": [{"name": "하나스팩1호", "stock_code": "123450"}],
          "동명": [{"name": "동명", "stock_code": "111110"}, {"name": "동명", "stock_code": "222220"}]}
    us = {"GOOGL": "Alphabet Inc.", "GOOG": "Alphabet Inc.", "SPY": "SPDR S&P 500", "BRK.B": "Berkshire Hathaway",
          "ABC$P": "Pref"}
    rows, info = am.market_aliases(kr=kr, us=us, kr_sets=({"005930", "111110", "222220"}, {"086520", "123450"}),
                                   us_etfs={"SPY"})
    got = {(r["key"], r["yf"]) for r in rows}
    assert ("KR:005930", "005930.KS") in got and ("KR:086520", "086520.KQ") in got
    assert not any(k in ("KR:999990", "KR:123450", "KR:111110", "KR:222220") for k, _ in got)
    assert ("US:GOOG", "GOOG") in got and ("US:BRK.B", "BRK-B") in got
    assert not any(k in ("US:GOOGL", "US:SPY", "US:ABC$P") for k, _ in got)
    assert info["kr_ambiguous"] == 1 and info["kr_listed_check"] is True
    # 목록을 못 받으면 상장 확인 없이 .KS 로 둔다(그 사실을 info 가 말한다)
    rows2, info2 = am.market_aliases(kr={"삼성전자": kr["삼성전자"]}, us={}, kr_sets=(set(), set()), us_etfs=set())
    assert info2["kr_listed_check"] is False and rows2[0]["yf"] == "005930.KS"


def test_build_entity_map_market_fallback_and_priority():
    from bot import alpha_mentions as am
    mine = [{"key": "KR:005930", "market": "KR", "ticker": "005930", "yf": "005930.KS", "alias": "삼성전자",
             "src": "holding", "since": None}]
    market = [{"key": "KR:005930", "market": "KR", "ticker": "005930", "yf": "005930.KS", "alias": "삼성전자", "src": "market"},
              {"key": "KR:000660", "market": "KR", "ticker": "000660", "yf": "000660.KS", "alias": "SK하이닉스", "src": "market"},
              {"key": "KR:111110", "market": "KR", "ticker": "111110", "yf": "111110.KS", "alias": "중복", "src": "market"},
              {"key": "US:DUP", "market": "US", "ticker": "DUP", "yf": "DUP", "alias": "중복", "src": "market"}]
    ents = {"삼성전자": 9, "SK하이닉스": 5, "중복": 3, "엔비디아칩": 1}
    m, dropped = am.build_entity_map(ents, mine, {}, market=market)
    assert m["삼성전자"]["method"] == "exact" and m["SK하이닉스"]["method"] == "market"
    why = {e: w for e, _, w in dropped}
    assert why["중복"].startswith("모호(시장)") and why["엔비디아칩"] == "상장사 이름과 안 맞음"
    m0, d0 = am.build_entity_map(ents, mine, {}, market=None)          # 기존 경로는 그대로
    assert set(m0) == {"삼성전자"} and {w for _, _, w in d0} == {"유니버스 밖"}
    m1, _ = am.build_entity_map(ents, mine, {am.norm("엔비디아칩"): "KR:000660"}, market=market)
    assert m1["엔비디아칩"]["key"] == "KR:000660" and m1["엔비디아칩"]["method"] == "manual"


def test_mention_market_events_split_inside_outside(tmp_path, monkeypatch):
    import math
    from bot import alpha_mentions as am
    (tmp_path / "mentions_daily.csv").write_text("x", encoding="utf-8")
    (tmp_path / "coverage.csv").write_text("x", encoding="utf-8")
    monkeypatch.setattr(am, "thesis_dir", lambda: tmp_path)
    monkeypatch.setattr(am, "load_mentions", lambda p: [])
    monkeypatch.setattr(am, "load_coverage", lambda p: {})
    monkeypatch.setattr(am, "universe_aliases", lambda: [])
    monkeypatch.setattr(am, "load_manual", lambda ws: {})
    keys = [f"KR:{i:06d}" for i in range(20)]
    seen = {}

    def fake_map(t, a, m, market=None):
        seen["market"] = market
        return {k: {"key": k, "yf": f"{k[3:]}.KS", "method": "market" if i else "exact"}
                for i, k in enumerate(keys)}, [("x", 1, "모호(시장): a|b")]
    monkeypatch.setattr(am, "build_entity_map", fake_map)
    monkeypatch.setattr(am, "universe_groups", lambda al: ({"hold": {keys[19]}, "watch": {keys[0]}}, {}))
    d1 = date(2026, 12, 10)
    monkeypatch.setattr(am, "daily_panel", lambda rows, mapped, cov: ({k: {} for k in keys}, [d1]))
    feats = {k: {d1: {"level": float(i), "newlinks": math.nan}} for i, k in enumerate(keys)}
    monkeypatch.setattr(am, "build_features", lambda panel, days: feats)
    evs, info = ae._mention_market_events(market=["M"])
    got = {(e["key"], e["group"]) for e in evs}
    assert seen["market"] == ["M"]
    assert (keys[19], "언급 수준 상위 10% · 내 유니버스") in got
    assert (keys[18], "언급 수준 상위 10% · 유니버스 밖") in got
    assert (keys[0], "언급 수준 하위 10% · 내 유니버스") in got
    assert (keys[1], "언급 수준 하위 10% · 유니버스 밖") in got
    assert info["mine"] == 2 and info["ambiguous"] == 1 and info["mapped_by"]["market"] == 19
    # 2026-12-23 ⑨ 추가로 끝 위치 리터럴이 깨졌다(#67·#85 위치는 규약이 아니라 결과) — 순서 관계만 본다
    names = list(ae.CAMPAIGNS)
    assert "mention_market" in names and names.index("mention_market") == names.index("ir_events") - 1


def test_cross_section_ties_included_whole_and_markets_split():
    """2026-12-17 ⑦: 대부분 0 인 언급 수준을 (값, 키) 정렬로 잘라 '하위 10%' 가 키 순서(낮은 종목코드)로 정해졌다."""
    d = date(2026, 12, 10)
    kr = {f"KR:{i:06d}": {d: {"level": 0.0 if i < 15 else float(i)}} for i in range(20)}
    info = {"cross_sections": 0}
    out = dict(ae._cross_section(kr, d, "level", info))
    assert set(out["하위 10%"]) == {f"KR:{i:06d}" for i in range(15)}    # 동률 0 은 통째로(앞 2개만 아님)
    assert out["상위 10%"] == ["KR:000018", "KR:000019"]
    flat = {f"KR:{i:06d}": {d: {"level": 0.0}} for i in range(20)}       # 전부 같으면 단면을 안 만든다
    info2 = {"cross_sections": 0}
    assert ae._cross_section(flat, d, "level", info2) == [] and info2["tied_skipped"] == 1
    mixed = {**{f"KR:{i:06d}": {d: {"level": float(i)}} for i in range(10)},
             **{f"US:S{i:02d}": {d: {"level": 100.0 + i}} for i in range(10)}}
    out3 = dict(ae._cross_section(mixed, d, "level", {"cross_sections": 0}))
    assert set(out3["하위 10%"]) == {"KR:000000", "US:S00"}               # 시장마다 따로 자른다
    assert set(out3["상위 10%"]) == {"KR:000009", "US:S09"}


def test_overlap_corrected_t_judges_significance():
    """2026-12-17 ⑦: h 일 보유를 날마다 새로 잡으면 이웃 날짜가 h−1 일 겹친다 — 보통 t 는 부풀고 판정은 보정 t 로."""
    import random
    rnd = random.Random(7)
    xs = [rnd.gauss(0, 1) for _ in range(40)]
    assert ae._tstat_nw(xs, 0) == pytest.approx(ae._tstat(xs))           # 시차 0 = 보통 t
    rn2 = random.Random(1)                                                # 보통 t 8.9 · 보정 t 2.3 인 계열
    noise = [rn2.gauss(0.004, 0.02) for _ in range(140)]
    over = [sum(noise[i:i + 20]) for i in range(120)]                      # 20일 겹치는 보유 수익률
    naive, nw = ae._tstat(over), ae._tstat_nw(over, 19)
    assert naive >= 3 and abs(nw) < 3 and abs(nw) < naive / 2
    d0 = date(2026, 7, 1)
    rows = [{"key": f"K{i}", "entry": d0 + timedelta(days=i), "mk": "US", "ret": {20: v}} for i, v in enumerate(over)]
    base = {r["entry"]: 0.0 for r in rows}
    s20 = ae.summarize(rows, 20, base)
    assert s20["t_vs_base_naive"] == pytest.approx(naive) and s20["t_vs_base"] == pytest.approx(nw)
    assert s20["split_consistent"] and s20["significant"] is False        # 보정 전 t 였다면 유의
    rows1 = [{**r, "ret": {1: r["ret"][20]}} for r in rows]               # h=1 은 겹침이 없어 보통 t 그대로
    s1 = ae.summarize(rows1, 1, base)
    assert s1["t_vs_base"] == pytest.approx(s1["t_vs_base_naive"])


def test_playbook_star_line_carries_direction_t_and_dates(tmp_path, monkeypatch):
    """2026-12-17: ⭐ 줄이 묶음 이름만 적어 오르는지 내리는지 마일스톤을 열어야 알았다 — 방향·t·날짜를 같은 줄에,
    값은 experiments.db 의 그 행과 같아야 하고(두 벌이 되면 안 된다), |t| 큰 순."""
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    cal = _cal(200)
    bars = {"^KS11": _bars(cal, lambda i: 100.0), "A.KS": _bars(cal, lambda i: 100.0 * (1.01 ** i)),
            "B.KS": _bars(cal, lambda i: 100.0 + (i % 2))}
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": d, "key": k, "yf": f"{k}.KS", "group": g} for d in cal[:60]
         for k, g in (("A", "g"), ("B", "b"))], {"x": 1})))
    ae.run_campaign("t", fetch=lambda syms, start: {s: bars[s] for s in syms if s in bars})
    ws = tmp_path / "t"
    pb = (ws / "playbook.md").read_text()
    assert ae.VERSION in pb and "v1" not in ae.VERSION
    star = [ln for ln in pb.splitlines() if ln.startswith("- ⭐")]
    res = {n: json.loads(j) for n, j in sqlite3.connect(ws / "experiments.db").execute(
        "SELECT name, results_json FROM experiments")}
    sig = {n: r for n, r in res.items() if r.get("significant")}
    assert sig and len(star) == len(sig)
    for n, r in sig.items():
        g, h = n.split("__h")
        ln = next(x for x in star if x.startswith(f"- ⭐ {g} h{h} "))
        assert ("▲" if r["vs_base_bp"] > 0 else "▼") in ln
        assert f"{r['vs_base_bp']:+.0f}bp" in ln and f"t {r['t_vs_base']:+.2f}" in ln
        assert f"날짜 {r['n_dates']}" in ln
    ts = [abs(float(x.split("· t ")[1].split(" ")[0])) for x in star]
    assert ts == sorted(ts, reverse=True)
    assert any("▲" in x for x in star) and any("▼" in x for x in star)   # 두 방향이 실제로 갈리는 픽스처


def test_ir_events_groups_and_point_in_time_controls(tmp_path, monkeypatch):
    """⑧ — IR 사건 묶음 + 대조군(같은 날 · 직전 30일 IR 없음 · 그 전에 IR 한 적 있는 종목만, 과거만 본다)."""
    monkeypatch.setattr(ae.am, "thesis_dir", lambda: tmp_path)
    monkeypatch.setattr(ae.am, "kr_suffix", lambda s: s[:-3] + ".KQ" if s.startswith("2") else s)
    rows = [("1", "005930", "2025-01-10"), ("2", "005930", "2026-05-10"), ("3", "005930", "2026-05-10"),
            ("4", "278650", "2026-02-01"), ("5", "205100", "2026-05-20"), ("6", "000660", "2026-04-25"),
            ("7", "bad", "2026-05-10"), ("8", "005380", "x")]
    (tmp_path / "ir_events.csv").write_text(
        "ir_seq,isur_cd,code,company,date,first_seen\n"
        + "".join(f"{s},{c[:5]},{c},n,{d},2026-12-20\n" for s, c, d in rows), encoding="utf-8")
    evs, info = ae._ir_events()
    assert info["rows"] == 8 and info["bad"] == 2 and info["ir_events"] == 5   # 같은 날 재게시는 사건 하나
    g = {(e["key"], e["date"].isoformat(), e["group"]) for e in evs}
    assert ("KR:005930", "2026-05-10", "IR 전체") in g and ("KR:005930", "2026-05-10", "IR · 실적 시즌") in g
    assert ("KR:005930", "2026-05-10", "IR · 1년 안에 또 한 IR") not in g      # 직전 IR 은 1년 넘게 전
    assert ("KR:005930", "2026-05-10", "IR · 1년 만의 첫 IR") in g
    assert ("KR:278650", "2026-02-01", "IR · 코스닥") in g
    assert not any(e["date"] == date(2025, 1, 10) and "첫 IR" in e["group"] for e in evs)  # 목록 첫 1년은 모름
    ctrl = {(e["key"], e["date"].isoformat()) for e in evs if e["group"].startswith("대조")}
    # 05-20: 005930(05-10 IR, 10일 전)·000660(04-25, 25일 전)은 빠지고 278650(02-01)만 대조, 205100 은 그날 IR
    assert {k for k, d in ctrl if d == "2026-05-20"} == {"KR:278650"}
    # 2025-01-10: 그 전에 IR 한 종목이 없다 — 대조 없음(미래 IR 을 보고 고르지 않는다)
    assert not any(d == "2025-01-10" for _, d in ctrl)
    names = list(ae.CAMPAIGNS)
    assert names.index("ir_events") > names.index("mention_market")     # 위치 리터럴 대신 순서(#67·#85)


def test_ir_events_missing_file_says_why(tmp_path, monkeypatch):
    monkeypatch.setattr(ae.am, "thesis_dir", lambda: tmp_path)
    evs, info = ae._ir_events()
    assert evs == [] and "없음" in info["missing"]
