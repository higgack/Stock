"""Alpha-lab 결함 6건 + 추가분(사용자 2026-12-23 "Alpha lab 전부 결함 고치고 … 더 넣을 만한 것도 다 넣어줘").

합성 데이터만 쓴다. 결함마다 옛 판이 틀리는 입력을 재현한다.
"""
from __future__ import annotations

import asyncio
import json
import math
import sqlite3
from datetime import date, timedelta

import pytest

from bot import alpha_events as ae
from bot import alpha_mentions as am


def _cal(n=400, start=date(2026, 1, 1)):
    return [start + timedelta(days=i) for i in range(n) if (start + timedelta(days=i)).weekday() < 5]


def _row(key, d, group, h, v, mk="KR", exit_=None):
    return {"key": key, "entry": d, "mk": mk, "group": group, "ret": {h: v},
            **({"exit": {h: exit_}} if exit_ else {})}


# ── 결함 3: 기준선에 묶음 자신이 들어갔다 ──────────────────────────────────────────
def test_baseline_excludes_the_bucket_itself_and_drops_days_without_others():
    d0 = date(2026, 3, 2)
    rows = []
    for i in range(40):
        d = d0 + timedelta(days=i)
        rows.append(_row("A", d, "g", 1, 0.03))                 # 묶음 g: 늘 +3%
        if i % 2 == 0:
            rows.append(_row("B", d, "z", 1, 0.01))             # 다른 사건은 짝수 날에만 +1%
    base = ae.baseline(rows, 1)
    r = ae.summarize([x for x in rows if x["group"] == "g"], 1, base)
    assert r["n_dates"] == 20 and r["n_dates_all"] == 40     # 다른 사건이 없는 날(차이 0)은 판정에서 빠진다
    assert r["vs_base_bp"] == pytest.approx(200.0)            # +3% − (B 만의 +1%). 옛 판: (3−2)=+1% 로 쏠림


def test_baseline_leave_out_uses_keys_shared_across_buckets():
    """같은 사건이 두 묶음(톤·분류)에 함께 실리면 기준선에서 그 사건을 한 번만, 그리고 자기 묶음에선 뺀다."""
    d = date(2026, 3, 2)
    rows = [_row("A", d, "톤:호재", 1, 0.05), _row("A", d, "분류:X", 1, 0.05), _row("C", d, "분류:Y", 1, -0.01)]
    base = ae.baseline(rows, 1)
    assert base[d] == {"A": 0.05, "C": -0.01}
    r = ae.summarize([x for x in rows if x["group"] == "톤:호재"], 1, base)
    assert r["vs_base_bp"] == pytest.approx(600.0)            # 5% − (−1%) — A 자신은 기준선에서 빠진다


# ── 결함 2: 20일 판정이 독립 표본 없이 유의로 나왔다 ────────────────────────────────
def test_nonoverlap_gate_flags_h20_with_daily_dates_but_not_h1():
    cal = _cal()
    bars = {"^KS11": {d: 100.0 for d in cal}, "A.KS": {d: 100.0 * (1.002 ** i) for i, d in enumerate(cal)},
            "B.KS": {d: 100.0 for d in cal}}
    evs = [{"date": d, "key": k, "yf": f"{k}.KS", "group": g} for d in cal[:80] for k, g in (("A", "a"), ("B", "b"))]
    rows = ae.event_returns(evs, bars)
    base20, base1 = ae.baseline(rows, 20), ae.baseline(rows, 1)
    a = [r for r in rows if r["group"] == "a"]
    s20, s1 = ae.summarize(a, 20, base20), ae.summarize(a, 1, base1)
    assert s20["n_dates"] >= 30 and s20["n_indep"] < 30        # 날짜는 넉넉해도 20일 독립 구간은 3~4개
    assert s20["flagged"] and not s20["significant"] and "겹치지 않는 20일 구간" in s20["flag_reason"]
    assert s1["n_indep"] == s1["n_dates"] and not s1["flagged"]   # h=1 은 겹치지 않는다


def test_nonoverlap_count_greedy():
    ds = [date(2026, 1, i) for i in (1, 2, 3, 10, 11, 25)]
    ex = {d: d + timedelta(days=7) for d in ds}
    assert ae.nonoverlap_count(ds, ex) == 3                     # 1 → (8일 이후) 10 → (17일 이후) 25


# ── 결함 5: 검정 수·다중검정 ─────────────────────────────────────────────────────
def test_bh_q_matches_reference_and_keeps_order():
    ps = [0.01, 0.04, 0.03, 0.005, math.nan]
    q = ae.bh_q(ps)
    assert q[3] == pytest.approx(0.02) and q[0] == pytest.approx(0.02)
    assert q[2] == pytest.approx(0.04) and q[1] == pytest.approx(0.04)
    assert math.isnan(q[4])
    q2 = ae.bh_q([0.01, 0.02, 0.021])                          # 단조 보정이 실제로 값을 바꾸는 입력
    assert q2 == pytest.approx([0.021, 0.021, 0.021])          # 보정 없으면 [0.03, 0.03, 0.021]


def test_mde_is_threshold_times_overlap_corrected_se():
    d0 = date(2026, 1, 5)
    rows = [_row("A", d0 + timedelta(days=i), "g", 1, 0.01 + 0.002 * (-1) ** i) for i in range(50)]
    r = ae.summarize(rows, 1, {x["entry"]: 0.0 for x in rows})
    assert r["mde_bp"] == pytest.approx(ae.SIG_T * abs(r["vs_base_bp"] / r["t_vs_base"]))


def test_confirm_sample_only_after_registration_date():
    d0 = ae.CONFIRM_FROM - timedelta(days=10)
    rows = [_row("A", d0 + timedelta(days=i), "g", 1, (0.01 if d0 + timedelta(days=i) > ae.CONFIRM_FROM else 0.0))
            for i in range(20)]
    r = ae.summarize(rows, 1, {x["entry"]: 0.0 for x in rows}, confirm_from=ae.CONFIRM_FROM)
    assert r["conf_n_dates"] == 9 and r["conf_vs_base_bp"] == pytest.approx(100.0)


def _campaign(monkeypatch, tmp_path, evs_fn, bars):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=evs_fn))
    return lambda **kw: ae.run_campaign("t", fetch=lambda syms, start: {s: bars[s] for s in syms if s in bars}, **kw)


def test_report_carries_tests_q_mde_confirm_and_paths(tmp_path, monkeypatch):
    cal = _cal(300)
    bars = {"^KS11": {d: 100.0 for d in cal}, "A.KS": {d: 100.0 * (1.01 ** i) for i, d in enumerate(cal)},
            "B.KS": {d: 100.0 + (i % 2) for i, d in enumerate(cal)}}
    run = _campaign(monkeypatch, tmp_path, lambda: (
        [{"date": d, "key": k, "yf": f"{k}.KS", "group": g} for d in cal[:60] for k, g in (("A", "g"), ("B", "b"))],
        {}), bars)
    run()
    ws = tmp_path / "t"
    md = sorted((ws / "output").glob("04_milestone_*.md"))[-1].read_text()
    assert "이 캠페인 검정 6개" in md and "우연히 나올 기대 개수" in md
    assert "| q | 검출 한계(±bp) |" in md and "확인(등록 후)" in md
    assert "## ⭐ 묶음의 반응 경로" in md
    path_rows = [ln for ln in md.splitlines() if ln.startswith("| g | 1 | ") and ln.count("|") == len(ae.PATH_POINTS) + 3]
    assert path_rows                                              # ⭐ 행의 1~20일 경로가 표에 실린다
    res = {n: json.loads(j) for n, j in sqlite3.connect(ws / "experiments.db").execute(
        "SELECT name, results_json FROM experiments")}
    assert all("q_bh" in r for r in res.values() if r.get("status") == "ok")
    pb = (ws / "playbook.md").read_text()
    assert " · q " in next(x for x in pb.splitlines() if x.startswith("- ⭐"))


def test_path_profile_is_cumulative_leave_out_excess():
    cal = _cal(200)
    bars = {"^KS11": {d: 100.0 for d in cal}, "A.KS": {d: 100.0 + i for i, d in enumerate(cal)},
            "B.KS": {d: 100.0 for d in cal}}
    rows = ae.event_returns([{"date": cal[5], "key": k, "yf": f"{k}.KS", "group": k} for k in "AB"], bars)
    pp = ae.path_profile([r for r in rows if r["group"] == "A"], rows)
    i = cal.index(cal[6])                                         # 진입 = 다음 거래일
    assert pp[1] == pytest.approx(((100 + i + 1) / (100 + i) - 1) * 1e4)
    assert pp[20] == pytest.approx(((100 + i + 20) / (100 + i) - 1) * 1e4)


# ── 결함 4: 조정 기준이 다른 시세를 이어 붙였다 ──────────────────────────────────────
def test_disk_bar_cache_replaces_wholesale_on_refetch(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    cal = _cal(120)
    old = {"start": "2000-01-01", "fetched": "2000-01-01",
           "bars": {"2000-01-03": 1.0, **{d.isoformat(): 50.0 for d in cal}}}   # 옛 조정 기준(분할 전)
    ae._disk_save({"A.KS": old, "^KS11": {**old}})
    new = {d: 100.0 for d in cal}
    monkeypatch.setitem(ae.CAMPAIGNS, "t", dict(title="t", question="q", events=lambda: (
        [{"date": cal[10], "key": "A", "yf": "A.KS", "group": "g"}], {})))
    ae.run_campaign("t", fetch=lambda syms, start: {s: new for s in syms})
    disk = ae._disk_load()
    assert "2000-01-03" not in disk["A.KS"]["bars"]              # 이번 범위 밖 옛 봉은 버린다
    assert set(disk["A.KS"]["bars"].values()) == {100.0}
    assert disk["A.KS"]["start"] == (cal[10] - timedelta(days=10)).isoformat()


# ── 추가: ⭐ 변화 알림 ──────────────────────────────────────────────────────────
def test_sig_changes_seed_silently_then_report_added_and_removed(tmp_path, monkeypatch):
    cal = _cal(300)
    up = {d: 100.0 * (1.01 ** i) for i, d in enumerate(cal)}
    flat = {d: 100.0 + (i % 2) for i, d in enumerate(cal)}
    bars = {"^KS11": {d: 100.0 for d in cal}, "A.KS": up, "B.KS": flat}
    evs = lambda: ([{"date": d, "key": k, "yf": f"{k}.KS", "group": g}         # noqa: E731
                    for d in cal[:60] for k, g in (("A", "g"), ("B", "b"))], {})
    run = _campaign(monkeypatch, tmp_path, evs, bars)
    ch: list = []
    run(changes=ch)
    # 2026-12-23 계약 변경(#222): 첫 실행의 ⭐ 는 '첫 판정' 으로 **알린다** — 옛 판은 기록만 해 새 캠페인(⑨)의
    # 첫 유의 판정이 영영 안 왔다. 기존 캠페인은 상태 파일이 있어 이 갈래를 안 탄다.
    assert len(ch) == 1 and ch[0][1].get("first") and ch[0][1]["added"] and not ch[0][1]["removed"]
    ch.clear()
    run(changes=ch)
    assert ch == []                                               # 그대로면 알림 없음
    bars["A.KS"], bars["B.KS"] = flat, up                         # 방향이 뒤집힌다 → ⭐ 가 바뀐다
    ae._disk_save({})
    run(changes=ch)
    assert ch and ch[0][0] == "t" and ch[0][1]["added"] and ch[0][1]["removed"]
    txt = ae.changes_text(ch + [("<x>", {"added": ["- ⭐ a&b"], "removed": []})])
    assert "Alpha-lab ⭐ 변화" in txt and "&lt;x&gt;" in txt and "a&amp;b" in txt
    assert ae.changes_text([]) == ""
    many = [(f"c{i}", {"added": [f"- ⭐ 분류:A&B h5 ▲ 전체 대비 +{i}bp · t +3.10"] * 5, "removed": []}) for i in range(80)]
    long = ae.changes_text(many)
    assert len(long) <= 3900 and "줄 생략" in long                # 줄 단위로 자른다(글자로 자르면 엔티티·태그가 깨진다)
    assert long.count("<b>") == long.count("</b>") and not long.rstrip().endswith("&")
    body = long.split("\n… 외")[0]
    assert all(ln.endswith(("</b>", "+3.10")) or ln.startswith("🧪") or not ln for ln in body.splitlines())


def test_report_non_ok_row_has_header_column_count(tmp_path, monkeypatch):
    rs = {("g", 1): {"status": "no_samples", "reason": "없음"}}
    md = ae._report("t", {"question": "q"}, rs, {}, 0, [], "—", tests={}, paths={})
    hdr = next(ln for ln in md.splitlines() if ln.startswith("| 묶음 |"))
    row = next(ln for ln in md.splitlines() if ln.startswith("| g | 1 |"))
    assert row.count("|") == hdr.count("|") and row.rstrip(" |").endswith("no_samples: 없음")


def test_event_returns_shares_one_path_per_event_across_bundles():
    """톤·분류처럼 같은 사건이 여러 묶음에 실리면 경로를 한 벌만 만든다(행마다 20칸 dict 두 개 → 수백 MB)."""
    cal = _cal(200)
    bars = {"^KS11": {d: 100.0 for d in cal}, "A.KS": {d: 100.0 + i for i, d in enumerate(cal)}}
    evs = [{"date": cal[5], "key": "A", "yf": "A.KS", "group": g} for g in ("톤:호재", "분류:X")]
    audit: list = []
    rows = ae.event_returns(evs, bars, audit)
    assert len(rows) == 2 and rows[0]["path"] is rows[1]["path"] and len(audit) == 2
    assert rows[0]["ret"] == rows[1]["ret"] and rows[0]["entry"] == rows[1]["entry"] == cal[6]
    assert ae._exit_of(rows, cal[6], 20) == cal[6 + 20]


def test_scheduler_runs_events_even_if_mentions_fail(monkeypatch):
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x:y")
    import bot.telegram_bot as tb
    called = []
    monkeypatch.setattr(am, "cmd_run", lambda ws: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(ae, "run_all", lambda *, changes=None: called.append(1) or (changes.append(("t", {"added": ["- ⭐ x"], "removed": []})) or ["t: ok"]))
    lines, changes = asyncio.run(tb._run_alpha_lab_once())
    assert called == [1] and lines == ["t: ok"] and changes[0][0] == "t"


# ── 결함 6: A 전략 문턱이 과거 수준에 고정됐다 ─────────────────────────────────────
def test_mentions_strategy_picks_top_third_of_the_day_even_when_level_drifts():
    """언급 수가 날마다 늘면(수집량 증가) 옛 판의 '과거 값 상위 1/3' 문턱은 검증 구간에서 전 종목이 넘는다 —
    그러면 고른 종목 = 유니버스라 차이가 늘 0 이었다. 그날 순위면 진짜 신호가 보인다."""
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(260)]
    wd = [d for d in days if d.weekday() < 5]
    keys = [f"KR:{i}" for i in range(9)]
    feats, bars = {}, {}
    for j, k in enumerate(keys):
        feats[k] = {d: {"surge": (n + 1) * 10.0 + j} for n, d in enumerate(days)}       # 수준이 계속 오른다
        price, b = 100.0, {}
        for d in wd:
            b[d] = price
            price *= 1.0 + (0.01 if j >= 6 else 0.0)                 # 순위 상위 1/3(j 6~8)만 오른다
        bars[k] = b
    s, info = am.run_market(feats, bars, keys, days, "surge", 1, "KR", [])
    assert s and info["folds"] > 0
    assert all(x["n"] == 3 for x in s)                               # 매일 9개 중 3개
    assert sum(x["gross"] for x in s) / len(s) > 0.005               # 옛 판: 9개 전부 → gross 0


# ── 추가: DART 카드 참고 통계 ────────────────────────────────────────────────────
def test_category_notes_only_significant_and_best_t():
    res = {"분류:자금조달__h20": {"significant": True, "t_vs_base": -6.0, "vs_base_bp": -325, "n_dates": 114},
           "분류:자금조달__h5": {"significant": True, "t_vs_base": -3.5, "vs_base_bp": -100, "n_dates": 120},
           "분류:주주환원__h5": {"significant": False, "t_vs_base": 9.0, "vs_base_bp": 50, "n_dates": 200},
           "톤:호재__h5": {"significant": True, "t_vs_base": 4.0, "vs_base_bp": 80, "n_dates": 90}}
    n = ae.category_notes(res)
    assert set(n) == {"자금조달"} and n["자금조달"]["h"] == 20
    assert ae.category_note_text(n["자금조달"]).startswith("📊 과거 통계 · 이 분류 공시 뒤 20거래일 전체 대비 -3.2% · t -6.0 · 날짜 114")


def test_dart_card_shows_alpha_note_for_significant_category(tmp_path, monkeypatch):
    import bot.dashboard as db
    from bot import dart_feed as d
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    ae._CAT_NOTE_CACHE.clear()
    ws = tmp_path / "dart_events"
    ws.mkdir()
    con = am._db(ws)
    con.execute("INSERT INTO experiments (name, description, hypothesis, status, config_json, results_json,"
                " created_at, updated_at, finished_at) VALUES (?,?,?,?,?,?,0,0,0)",
                ("분류:자금조달__h20", "", "", "done", "{}", json.dumps(
                    {"significant": True, "t_vs_base": -6.0, "vs_base_bp": -325.0, "n_dates": 114, "q_bh": 0.01})))
    con.commit()
    con.close()
    monkeypatch.setattr(d, "_market_cap_won", lambda code: None)
    monkeypatch.setattr(d, "_market_cap_price_lines", lambda code: [])
    mk = lambda rid, cat: {"rcept_no": rid, "corp_name": "가", "stock_code": "183300", "corp_code": "C",   # noqa: E731
                           "report_nm": "주요사항보고서", "category": cat, "date": "20261221", "url": "#", "detail": []}
    html = db._render_dart_feed_page({"2026-12-21": [mk("R1", "자금조달"), mk("R2", "기타")]})[0]
    def card(rid):                                               # 그 카드 하나만 잘라 본다(#55·#75)
        import re
        i = html.index(f'data-imp-id="{rid}"')
        m = re.compile(r'<div class="df-card[ "]').search(html, i)
        return html[i:m.start()] if m else html[i:i + 3000]
    c1, c2 = card("R1"), card("R2")
    assert 'class="df-alpha-note"' in c1 and "전체 대비 -3.2% · t -6.0 · 날짜 114 · q 0.01" in c1
    assert 'class="df-alpha-note"' not in c2
    assert ".df-alpha-note{" in html                              # CSS 정의(#201)
    assert "📊 과거 통계</span> Alpha-lab" in html                 # 범례


# ── 추가 2차(2026-12-23 "이어서 구현해줘"): 규모 맞춤 · 상장폐지 보강 ─────────────────────
from bot import alpha_krx as ak


def test_size_buckets_quintiles_and_ties():
    caps = {f"{i:06d}": float(i) for i in range(1, 11)}
    caps["999999"] = 10.0                                       # 동률은 같은 분위
    b = ak.size_buckets(caps)
    assert b["000001"] == 1 and b["000010"] == 5 and b["999999"] == b["000010"]
    assert set(b.values()) == {1, 2, 3, 4, 5}
    assert ak.size_buckets({}) == {}


def test_day_table_caches_budgets_and_never_caches_failure(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(ak, "_today", lambda: date(2026, 12, 23))

    def fetch(d, kind, budget):
        calls.append((d, kind))
        return None if d == date(2026, 12, 1) else {"005930": 5}
    bud = ak.Budget(2)
    assert ak.day_table(tmp_path, date(2026, 12, 2), "size", bud, fetch=fetch) == {"005930": 5}
    assert ak.day_table(tmp_path, date(2026, 12, 1), "size", bud, fetch=fetch) is None     # 실패
    assert ak.day_table(tmp_path, date(2026, 12, 3), "size", bud, fetch=fetch) is None     # 예산 끝
    assert bud.skipped == 1 and bud.failed == 1 and bud.calls == 2
    assert ak.day_table(tmp_path, date(2026, 12, 23), "size", ak.Budget(), fetch=fetch) is None   # 오늘은 안 묻는다
    assert (tmp_path / "_krx" / "size_20261202.json").exists()
    assert not (tmp_path / "_krx" / "size_20261201.json").exists()           # 못 받은 날은 캐시하지 않는다
    bud2 = ak.Budget(5)
    assert ak.day_table(tmp_path, date(2026, 12, 2), "size", bud2, fetch=fetch) == {"005930": 5}
    assert bud2.calls == 0 and len(calls) == 2                                # 디스크에서 — 다시 안 묻는다


def test_day_table_stops_asking_when_source_unusable(tmp_path, monkeypatch):
    monkeypatch.setattr(ak, "_today", lambda: date(2026, 12, 23))
    n = []

    def fetch(d, kind, budget):
        n.append(d)
        budget.reason = "KRX 로그인 정보 없음"
        return None
    bud = ak.Budget(10)
    for k in range(1, 6):
        ak.day_table(tmp_path, date(2026, 12, k), "ohlcv", bud, fetch=fetch)
    assert len(n) == 1 and bud.reason                               # 로그인이 없으면 한 번만 묻고 멈춘다


def test_stale_terminals_only_when_recently_fetched():
    today = date(2026, 12, 22)
    bars = {"A.KS": {date(2026, 11, 2): 10.0, date(2026, 11, 3): 9.0},
            "B.KS": {date(2026, 11, 2): 10.0}, "^KS11": {date(2026, 11, 3): 1.0}}
    t = ae.stale_terminals(bars, {"A.KS": today, "B.KS": date(2026, 11, 4), "^KS11": today})
    assert t == {"A.KS": (date(2026, 11, 3), 9.0)}                   # B 는 그때 받은 옛 시세 — 끊긴 게 아니다


def test_terminal_exit_uses_last_price_after_series_ends():
    cal = _cal(200)
    bench = {d: 100.0 for d in cal}
    a = {d: 100.0 for d in cal[:10]}                                 # 10번째 거래일 뒤로 시세가 없다(상장폐지)
    rows = ae.event_returns([{"date": cal[5], "key": "A", "yf": "A.KS", "group": "g"}],
                            {"^KS11": bench, "A.KS": a}, terminal={"A.KS": (cal[9], 60.0)})
    r = rows[0]
    assert r["terminal"] is True and r["ret"][1] == 0.0                # 끊기기 전은 실제 시세
    assert r["ret"][20] == pytest.approx(-0.4)                         # 끊긴 뒤는 마지막 가격 60 으로 청산
    plain = ae.event_returns([{"date": cal[5], "key": "A", "yf": "A.KS", "group": "g"}], {"^KS11": bench, "A.KS": a})
    assert 20 not in plain[0]["ret"] and plain[0]["terminal"] is False   # 옛 판: 그 사건의 20일이 빠졌다


def test_krx_fill_adds_missing_kr_symbol_and_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 6, 1))
    cal = _cal(120)
    stop = cal[14]

    def fetch(d, kind, budget):
        base = {"005930": [100.0, 101.0]}
        if d <= stop:
            base["000001"] = [50.0, 40.0 if d == stop else 50.0]
        return base
    monkeypatch.setattr(ak, "_pykrx_fetch", fetch)
    bars = {"^KS11": {d: 100.0 for d in cal}}
    evs = [{"date": cal[5], "key": "KR:000001", "yf": "000001.KS", "group": "g"}]
    filled, term = ae._krx_fill(evs, bars, ak.Budget())
    assert filled == {"000001.KS"} and bars["000001.KS"][cal[6]] == 50.0
    assert term == {"000001.KS": (stop, 40.0)}                         # 마지막 '종가'
    assert ae._krx_fill([{**evs[0], "yf": "AAPL"}], {"^GSPC": {}}, ak.Budget()) == (set(), {})   # 미국은 대상 아님


def test_size_matched_removes_size_effect():
    d0 = date(2026, 3, 2)
    rows = []
    for i in range(40):
        d = d0 + timedelta(days=i)
        rows += [{**_row("S1", d, "g", 1, 0.02), "size": 1}, {**_row("S2", d, "z", 1, 0.02), "size": 1},
                 {**_row("B1", d, "z", 1, 0.0 + 0.001 * (-1) ** i), "size": 5}]
    g = [r for r in rows if r["group"] == "g"]
    r = ae.summarize(g, 1, ae.baseline(rows, 1), size_base=ae.size_baseline(rows, 1))
    assert r["vs_base_bp"] > 90                                         # 전체 대비는 소형주 쏠림이 남는다
    assert r["vs_size_bp"] == pytest.approx(0.0) and r["n_dates_size"] == 40   # 같은 분위끼리면 차이 0


def test_run_campaign_wires_krx_size_and_delisting_into_report(tmp_path, monkeypatch):
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 6, 1))
    cal = _cal(300)
    bars = {"^KS11": {d: 100.0 for d in cal}, "000002.KS": {d: 100.0 * (1.01 ** i) for i, d in enumerate(cal)}}
    seen = []

    def fetch(d, kind, budget):
        seen.append(kind)
        if kind == "size":
            return {"000001": 1, "000002": 1, "000003": 5}
        return {"000001": [10.0, 10.0]} if d <= cal[3] else {"000005": [1.0, 1.0]}
    monkeypatch.setattr(ak, "_pykrx_fetch", fetch)
    evs = [{"date": d, "key": f"KR:{c}", "yf": f"{c}.KS", "group": g}
           for d in cal[:60] for c, g in (("000002", "up"), ("000001", "gone"))]
    run = _campaign(monkeypatch, tmp_path, lambda: (evs, {}), bars)
    run()
    md = sorted((tmp_path / "t" / "output").glob("04_milestone_*.md"))[-1].read_text()
    assert "| 규모 맞춤(bp · t · 날짜) |" in md and '"KRX로 채운 종목": 1' in md
    assert '"마지막 거래가로 청산한 사건": ' in md and '"마지막 거래가로 청산한 사건": 0' not in md
    assert '"규모 구간 붙은 국내 사건": "' in md and "size" in seen and "ohlcv" in seen
    res = {n: json.loads(j) for n, j in sqlite3.connect(tmp_path / "t" / "experiments.db").execute(
        "SELECT name, results_json FROM experiments")}
    assert any(r.get("n_dates_size") for r in res.values())
    hdr = next(ln for ln in md.splitlines() if ln.startswith("| 묶음 |"))
    assert all(ln.count("|") == hdr.count("|") for ln in md.splitlines()
               if ln.startswith(("| up |", "| gone |")))


def test_size_uses_signal_day_table_not_next_day(tmp_path, monkeypatch):
    """E1: 사건일 다음 날(진입일) 시총은 그때 아직 모른다 — 사건일 이전 마지막 거래일 표만."""
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 6, 1))
    cal = _cal(60)
    monkeypatch.setattr(ak, "_pykrx_fetch", lambda d, kind, b: {"000001": (1 if d == cal[5] else 5)})
    bars = {"^KS11": {d: 100.0 for d in cal}, "000001.KS": {d: 100.0 for d in cal}}
    rows = ae.event_returns([{"date": cal[5], "key": "K", "yf": "000001.KS", "group": "g"}], bars)
    ae._assign_sizes(rows, ak.Budget())
    assert rows[0]["size"] == 1


def test_krx_fill_halted_then_resumed_is_not_terminal(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 6, 1))
    cal = _cal(120)
    halt = set(cal[8:12])
    monkeypatch.setattr(ak, "_pykrx_fetch",
                        lambda d, kind, b: ({"000001": [50.0, 50.0]} if d not in halt else {"005930": [1.0, 1.0]}))
    bars = {"^KS11": {d: 100.0 for d in cal}}
    filled, term = ae._krx_fill([{"date": cal[5], "key": "K", "yf": "000001.KS", "group": "g"}], bars, ak.Budget())
    assert filled == {"000001.KS"} and term == {}                      # 정지 뒤 다시 거래 → 끊긴 게 아니다


def test_size_matched_excludes_the_bucket_itself():
    d0 = date(2026, 3, 2)
    rows = []
    for i in range(10):
        d = d0 + timedelta(days=i)
        rows += [{**_row("S1", d, "g", 1, 0.03), "size": 1}, {**_row("S2", d, "z", 1, 0.01), "size": 1}]
    r = ae.summarize([x for x in rows if x["group"] == "g"], 1, ae.baseline(rows, 1),
                     size_base=ae.size_baseline(rows, 1))
    assert r["vs_size_bp"] == pytest.approx(200.0)                     # 자기를 넣으면 +100bp 로 쏠린다


def test_day_table_empty_response_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(ak, "_today", lambda: date(2026, 12, 23))
    bud = ak.Budget(3)
    assert ak.day_table(tmp_path, date(2026, 12, 2), "ohlcv", bud, fetch=lambda d, k, b: {}) is None
    assert not (tmp_path / "_krx" / "ohlcv_20261202.json").exists() and bud.failed == 1


def test_run_all_logs_each_campaign_progress(monkeypatch, caplog):
    import logging
    calls = []

    def fake(name, **kw):
        calls.append(name)
        if name == "research_targets":
            raise ValueError("boom")
        return [f"{name}: ok"]
    monkeypatch.setattr(ae, "run_campaign", fake)
    with caplog.at_level(logging.INFO, logger="bot.alpha_events"):
        out = ae.run_all()
    n = len(ae.CAMPAIGNS)
    prog = [r.getMessage() for r in caplog.records if "진행" in r.getMessage()]
    assert len(prog) == n and calls == list(ae.CAMPAIGNS)                 # 캠페인마다 한 줄 — 실패해도 이어 간다
    assert prog[0].startswith(f"alpha_events: 진행 1/{n}") and f"{n}/{n}" in prog[-1]
    assert any("research_targets: ❌ ValueError: boom" in m for m in prog)
    assert "research_targets: ❌ ValueError: boom" in out
    assert any("시작" in r.getMessage() for r in caplog.records)


# ── v8: 규모 판정 · KRX 최근 날짜부터 · ⑨ 외국인·기관 순매수 ──────────────────────────────

def _sz(bp, sb, st, n):
    return {"vs_base_bp": bp, "vs_size_bp": sb, "t_vs_size": st, "n_dates_size": n}


def test_size_note_branches():
    assert ae.size_note({}) == ""
    assert ae.size_note(_sz(-47, -40, -1.0, 12)).endswith("판정 보류(날짜 30 미만)")
    assert ae.size_note(_sz(-47, -40, -2.5, 40)).endswith("규모로 설명되지 않음")
    assert ae.size_note(_sz(-47, 10, -2.5, 40)).endswith("규모 쏠림 의심")          # 방향이 뒤집힘
    assert ae.size_note(_sz(-47, -5, -0.5, 40)).endswith("규모 쏠림 의심")          # 사라짐
    assert ae.size_note(_sz(-47, -30, -1.5, 40)).endswith("규모 맞춤에선 약해짐")
    assert ae.size_note(_sz(-47, -30, -2.0, 30)).endswith("규모로 설명되지 않음")    # 경계 포함


def test_playbook_puts_size_line_under_the_star_only():
    res = {("a", 1): {"significant": True, "vs_base_bp": -47.0, "t_vs_base": -3.2, "n_dates": 136, "n_events": 9,
                      "q_bh": 0.01, **_sz(-47, -40, -2.5, 40)},
           ("b", 1): {"significant": True, "vs_base_bp": 57.0, "t_vs_base": 3.9, "n_dates": 136, "n_events": 9,
                      "q_bh": 0.0},
           ("c", 1): {"significant": False, **_sz(10, 10, 3, 40)}}
    lines = ae.playbook_lines(res)
    assert lines[0].startswith("- ⭐ b h1") and lines[0].endswith("q 0.00")
    assert lines[1].startswith("- ⭐ a h1") and lines[1].endswith("q 0.01")         # ⭐ 줄 꼬리는 그대로
    assert lines[2] == "  ↳ 규모 맞춤 -40bp · t -2.50 · 40일 → 규모로 설명되지 않음"
    assert len(lines) == 3


def test_sizes_are_fetched_newest_first_under_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 1, 1))
    cal = _cal(100)
    asked = []
    monkeypatch.setattr(ak, "_pykrx_fetch", lambda d, k, b: (asked.append(d), {"005930": 5})[1])
    rows = [{"yf": "005930.KS", "date": cal[i], "_cal": cal, "key": f"K{i}", "entry": cal[i + 1]} for i in (5, 30, 50)]
    done = ae._assign_sizes(rows, ak.Budget(1))
    assert asked == [cal[50]] and done == {("K50", cal[51])}


def test_krx_fill_asks_newest_dates_first(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(ak, "_today", lambda: date(2027, 1, 1))
    cal = _cal(80)
    asked = []
    monkeypatch.setattr(ak, "_pykrx_fetch", lambda d, k, b: (asked.append(d), {"111111": [10.0, 11.0]})[1])
    evs = [{"yf": "111111.KS", "date": cal[5]}, {"yf": "111111.KS", "date": cal[50]}]
    ae._krx_fill(evs, {"^KS11": {d: 1.0 for d in cal}}, ak.Budget(3))
    assert asked == sorted(asked, reverse=True) and asked[0] > cal[50]


def test_flow_events_build_top_and_control_per_tier(tmp_path, monkeypatch):
    from bot import daily_inst as di
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    monkeypatch.setattr(di, "settled_session", lambda now=None: "2026-12-22")
    monkeypatch.setattr(di, "recent_sessions", lambda end, n: ["2026-12-21", "2026-12-22"])
    monkeypatch.setattr(di, "TIERS", (("big", "1조 이상", 1e12, None), ("small", "1조 미만", 0, 1e12)))
    monkeypatch.setattr(di, "TOP_N", 1)
    tables = {"cap": {"000001": 2e12, "000002": 3e12, "000003": 5e11, "000004": 4e11},
              "fnet": {"000001.KS": 4e10, "000002.KS": 5e10, "000003.KQ": -1e9, "000004.KQ": -8e9},
              "inet": {"000001.KS": -1e9, "000002.KS": 1e9, "000003.KQ": 0.0, "000004.KQ": 4e9}}
    seen = []

    def fake(root, d, kind, bud, **kw):
        seen.append((d, kind))
        if d == date(2026, 12, 22) or kind == "cap":
            return tables[kind]                                      # 12-21 은 시총만 있고 순매수는 못 받음
        return None
    monkeypatch.setattr(ak, "day_table", fake)
    evs, info = ae._flow_events()
    g = {(e["group"], e["yf"]) for e in evs}
    assert ("외국인 순매수 강도 TOP 10 · 1조 이상", "000001.KS") in g          # 4e10/2e12 > 3e10/3e12
    assert ("외국인 순매수 강도 TOP 10 · 1조 이상", "000002.KS") not in g        # TOP_N=1 · 금액 아닌 강도로 줄 세움
    assert ("기관 순매수 강도 TOP 10 · 1조 이상", "000004.KQ") not in g          # 구간 밖 종목은 그 구간에 안 든다
    assert ("대조군 외국인 순매도 강도 하위 10 · 1조 미만", "000004.KQ") in g     # -8e9/4e11 가 가장 음
    assert ("외국인 순매수 강도 TOP 10 · 전체 구간", "000001.KS") in g
    assert ("기관 순매수 강도 TOP 10 · 1조 미만", "000004.KQ") in g
    assert not any(e["yf"] == "000003.KQ" and e["group"].startswith("기관") for e in evs)   # 0 은 어느 쪽도 아님
    assert all(e["date"] == date(2026, 12, 22) for e in evs)
    assert seen[0] == (date(2026, 12, 22), "cap")                                 # 최근 날짜부터
    assert info["days"] == 1 and info["missing_cap"] == 0 and info["missing_fnet"] == 1 and info["sessions"] == 2


def test_flow_campaign_registered():
    assert "foreign_flow" in ae.CAMPAIGNS and ae.CAMPAIGNS["foreign_flow"]["events"] is ae._flow_events


def test_net_tables_need_both_markets(monkeypatch):
    import sys
    import types

    import pandas as pd
    from bot import kr_bulk_rank, pykrx_client
    monkeypatch.setattr(pykrx_client, "krx_login_ready", lambda: True)
    monkeypatch.setitem(sys.modules, "pykrx", types.SimpleNamespace(stock=object()))
    frames = {"KOSPI": pd.DataFrame({"순매수거래대금": [5.0, -2.0]}, index=["005930", "000660"]),
              "KOSDAQ": pd.DataFrame({"순매수거래대금": [0.0]}, index=["247540"])}
    asked = []

    def frame(stock, name, *a, **kw):
        asked.append(a)
        return frames[a[2]], ""
    monkeypatch.setattr(kr_bulk_rank, "_frame", frame)
    assert ak._pykrx_fetch(date(2026, 12, 22), "fnet", ak.Budget()) is None        # 코스닥 전 종목 0 = 못 받음
    assert asked[0][3] == "외국인"
    frames["KOSDAQ"] = pd.DataFrame({"순매수거래대금": [3.0]}, index=["247540"])
    out = ak._pykrx_fetch(date(2026, 12, 22), "inet", ak.Budget())
    assert out == {"005930.KS": 5.0, "000660.KS": -2.0, "247540.KQ": 3.0} and asked[-1][3] == "기관합계"


def test_every_krx_query_gets_a_timeout(monkeypatch):
    """pykrx 는 기본 timeout 이 없다 — 조회마다(순매수는 시장마다) 세션에 timeout 을 붙인다(독립 리뷰 2026-12-23)."""
    import sys
    import types

    import pandas as pd
    from bot import daily_inst, kr_bulk_rank, pykrx_client
    calls = []
    monkeypatch.setattr(pykrx_client, "krx_login_ready", lambda: True)
    monkeypatch.setitem(sys.modules, "pykrx", types.SimpleNamespace(stock=object()))
    monkeypatch.setattr(daily_inst, "_ensure_krx_timeout", lambda: calls.append("t"))
    monkeypatch.setattr(kr_bulk_rank, "_frame", lambda st, name, *a, **kw: (
        calls.append(name), (pd.DataFrame({"순매수거래대금": [1.0]}, index=["005930"]), ""))[1])
    ak._pykrx_fetch(date(2026, 12, 22), "fnet", ak.Budget())
    assert calls[0] == "t" and calls.count("t") == 3                          # 앞 1 + 시장마다 1
    assert all(calls[i - 1] == "t" for i, c in enumerate(calls) if c != "t")  # 모든 조회 직전에 붙인다


# ── 재시작해도 같은 날 다시 돌지 않는다(디스크 실행 기록) ─────────────────────────────

def test_should_run_today_branches():
    T, V = "2026-12-23", ae.VERSION
    assert ae.should_run_today({}, T)[0] is True
    assert ae.should_run_today({"date": "2026-12-22", "status": "done", "version": V, "attempts": 3}, T)[0]
    assert ae.should_run_today({"date": T, "status": "done", "version": V, "attempts": 1}, T) == (False, "오늘 이미 끝남")
    go, why = ae.should_run_today({"date": T, "status": "done", "version": "old", "attempts": 1}, T)
    assert go and "판이 바뀌어" in why
    go, why = ae.should_run_today({"date": T, "status": "started", "version": V, "attempts": 1}, T)
    assert go and "끊김" in why
    assert ae.should_run_today({"date": T, "status": "started", "version": V, "attempts": 3}, T)[0] is False
    assert ae.should_run_today({"date": T, "status": "done", "version": "old", "attempts": 3}, T)[0] is False


def test_runs_every_other_day_from_monday_at_13():
    from datetime import date, datetime, timedelta
    assert ae.RUN_ANCHOR.weekday() == 0 and ae.RUN_HOUR == 13
    assert not ae.is_run_day(date(2027, 1, 2)) and not ae.is_run_day(date(2027, 1, 3))
    got = [ae.is_run_day(date(2027, 1, 4) + timedelta(days=i)) for i in range(6)]
    assert got == [True, False, True, False, True, False]
    assert ae.secs_to_wake(datetime(2027, 1, 4, 12, 30, tzinfo=ae.KST)) == 1801      # 13:00 정각에 깬다
    assert ae.secs_to_wake(datetime(2027, 1, 4, 8, 0, tzinfo=ae.KST)) == 3600
    assert ae.secs_to_wake(datetime(2027, 1, 4, 13, 0, tzinfo=ae.KST)) == 3600


def test_run_state_survives_restart_and_bad_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    assert ae.load_run_state() == {}
    ae.save_run_state({"date": "2026-12-23", "status": "done", "version": ae.VERSION, "attempts": 1})
    assert ae.load_run_state()["status"] == "done"
    (tmp_path / ae.RUN_STATE).write_text("[1, 2]", encoding="utf-8")
    assert ae.load_run_state() == {}
    (tmp_path / ae.RUN_STATE).write_bytes(b"\xff\xfe garbage")
    assert ae.load_run_state() == {}


def test_scheduler_runs_once_across_restarts(tmp_path, monkeypatch):
    pytest.importorskip("telegram")
    import bot.telegram_bot as tb
    monkeypatch.setattr(ae, "root", lambda: tmp_path)
    runs = []

    async def fake_once():
        runs.append(ae.load_run_state().get("status"))
        return [], []
    monkeypatch.setattr(tb, "_run_alpha_lab_once", fake_once)

    class _DT:
        @staticmethod
        def now(tz=None):
            import datetime as _d
            return _d.datetime(2027, 1, 4, 13, 0, tzinfo=tz)
    monkeypatch.setattr(tb, "datetime", _DT)

    def drive(wakes):
        n = {"k": 0}

        async def fake_sleep(sec):
            n["k"] += 1
            if n["k"] > wakes:
                raise asyncio.CancelledError
        monkeypatch.setattr(tb.asyncio, "sleep", fake_sleep)
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(tb._periodic_alpha_mentions(None))
    drive(3)                                                   # 한 프로세스에서 세 번 깨어나도 한 번
    assert runs == ["started"] and ae.load_run_state()["status"] == "done"
    drive(2)                                                   # 재시작(새 루프) — 같은 날 다시 안 돈다
    assert runs == ["started"]
    st = ae.load_run_state()
    ae.save_run_state({**st, "status": "started"})            # 실행 중에 죽은 것처럼
    drive(1)
    assert len(runs) == 2 and ae.load_run_state()["attempts"] == 2
