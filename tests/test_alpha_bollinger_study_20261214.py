"""alpha_bollinger_study — 과거만 쓰는 구간·전방 수익률·live/backfill 분리(사용자 2026-12-14)."""
import json

from bot.scripts import alpha_bollinger_study as s


def _rows(n, live_from=None):
    out = []
    for i in range(n):
        out.append({"date": f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", "count": (i * 7) % 40,
                    "scanned": 350, "live": live_from is not None and i >= live_from})
    return out


def test_bucket_uses_only_past_values():
    rows = _rows(80)
    sig = s.with_signal(rows)
    i = 70
    past = [x["ratio5"] for x in sig[max(0, i - s.PCT_WINDOW):i] if x["ratio5"] is not None]
    want = sum(1 for v in past if v < sig[i]["ratio5"]) / len(past)
    assert sig[i]["pct"] == want
    # 앞부분(과거 60개 미만)은 판정하지 않는다
    assert sig[s.PCT_MIN + 3]["bucket"] is None
    assert any(r["bucket"] for r in sig)


def test_current_value_does_not_leak_into_its_own_percentile():
    rows = _rows(70) + [{"date": "2026-12-31", "count": 349, "scanned": 350, "live": True}] * 0
    rows.append({"date": "2026-12-30", "count": 349, "scanned": 350, "live": True})
    sig = s.with_signal(rows)
    # 역대 최고치가 오늘 처음 나오면 과거 대비 1.0 이어야 한다 — 자기 자신을 넣으면 <1
    assert sig[-1]["pct"] == 1.0 and sig[-1]["bucket"] == "high"


def test_forward_return_needs_the_exact_index_day():
    closes = [("2026-01-02", 100.0), ("2026-01-05", 110.0), ("2026-01-06", 121.0)]
    # H1: 지수에 그날이 없으면 직전 종가로 폴백하지 않는다(d 당일 등락이 창에 섞인다)
    assert s.forward_returns(closes, "2026-01-03", 1) is None
    assert s.past_return(closes, "2026-01-03", 1) is None
    assert abs(s.forward_returns(closes, "2026-01-02", 2) - 0.21) < 1e-12
    assert s.forward_returns(closes, "2026-01-06", 1) is None               # 미래 없음
    assert s.forward_returns(closes, "2025-12-31", 1) is None


def test_study_splits_live_and_backfill_and_flags_small_samples():
    rows = _rows(120, live_from=100)
    closes = [(r["date"], 100.0 + i) for i, r in enumerate(rows)] + [("2027-01-01", 999.0)]
    res = s.study(rows, closes)
    h5 = res["horizons"]["5"]
    assert res["live"] == 20
    assert any(k.endswith("|live") for k in h5) and any(k.endswith("|backfill") for k in h5)
    assert h5["all"]["n"] == sum(h5[k]["n"] for k in ("high", "mid", "low") if k in h5)
    assert h5["all"]["flagged"] is (h5["all"]["n"] / 5 < s.EFF_MIN)


def test_main_reads_series_and_prints_json(tmp_path, monkeypatch, capsys):
    rows = _rows(90)
    (tmp_path / "series_KR.json").write_text(json.dumps(
        {r["date"]: {"count": r["count"], "scanned": 350} for r in rows}))
    monkeypatch.setattr(s, "SERIES_DIR", tmp_path)
    monkeypatch.setattr(s, "INDEX", {"KR": "^KS11", "US": "^GSPC"})
    monkeypatch.setattr(s, "_fetch_closes", lambda tk, start: [(r["date"], 100.0 + i) for i, r in enumerate(rows)])
    assert s.main([]) == 0
    o = capsys.readouterr().out
    assert "series_US.json 없음" in o
    blob = o.split("===JSON 시작 (이 블록을 그대로 붙여 주십시오)===\n")[1].split("\n===JSON 끝===")[0]
    data = json.loads(blob)
    kr = data["markets"]["KR"]
    assert kr["all_rows"]["sessions"] == 90 and data["markets"]["US"]["error"] == "series 없음"
    assert kr["live_only"]["sessions"] == 0
    assert "FLAGGED 가 예상됩니다" in o


def test_live_only_rebuilds_signal_from_live_rows():
    rows = _rows(80) + [dict(r, live=True, date=f"2027-{1 + i // 28:02d}-{1 + i % 28:02d}")
                        for i, r in enumerate(_rows(70))]
    closes = [(r["date"], 100.0 + i) for i, r in enumerate(rows)]
    both = s.study_both(rows, closes)
    assert both["all_rows"]["sessions"] == 150 and both["live_only"]["sessions"] == 70
    assert both["live_only"]["live"] == 70


def test_skipped_days_are_counted_and_bootstrap_gives_interval():
    rows = _rows(130)
    closes = [(r["date"], 100.0 * (1.001 ** i)) for i, r in enumerate(rows) if i % 10]   # 10일마다 지수 결측
    h5 = s.study(rows, closes)["horizons"]["5"]
    assert h5["skipped_no_index_day"] > 0
    lo, hi = h5["ic_ci90"]
    assert lo <= hi


def test_spearman_ties_use_average_rank():
    assert s.spearman([1, 2, 3], [3, 2, 1]) == -1.0
    assert s.spearman([1, 1, 1, 2], [1, 2, 3, 4]) == 0.775


def test_todays_index_bar_is_dropped(monkeypatch):
    import sys, types
    from datetime import datetime, timedelta
    import pandas as pd
    tz = "Asia/Seoul"
    now = datetime.now(__import__("zoneinfo").ZoneInfo(tz))
    idx = pd.DatetimeIndex([now - timedelta(days=2), now - timedelta(days=1), now])   # tz 있는 인덱스
    df = pd.DataFrame({"Close": [1.0, 2.0, 3.0]}, index=idx)
    fake = types.SimpleNamespace(Ticker=lambda t: types.SimpleNamespace(history=lambda **k: df))
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    got = s._fetch_closes("^KS11", "2026-01-01")
    assert [c for _, c in got] == [1.0, 2.0]
