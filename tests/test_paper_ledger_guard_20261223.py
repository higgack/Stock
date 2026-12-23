"""모의투자 장부 보호(2026-12-23): 깨진 파일 → 보관 + 백업 복원 · 읽기 실패 → 저장 거부 · 잠금."""
import json
import threading

from bot import paper_trading as pt


def _point(monkeypatch, tmp_path):
    monkeypatch.setattr(pt, "_HOME", tmp_path)
    monkeypatch.setattr(pt, "_ACCOUNT", tmp_path / "portfolio.json")


def test_corrupt_ledger_is_quarantined_and_restored_from_backup(monkeypatch, tmp_path):
    _point(monkeypatch, tmp_path)
    a = pt._new_account(); a["cash_krw"] = 111.0
    pt._save_account(a)
    a["cash_krw"] = 222.0
    pt._save_account(a)                       # 이제 .bak = 111 판
    (tmp_path / "portfolio.json").write_text("{깨짐", encoding="utf-8")
    got = pt.get_account()
    assert got["cash_krw"] == 111.0           # 새 장부(1천만)로 덮지 않는다
    assert list(tmp_path.glob("portfolio.corrupt-*.json"))


def test_corrupt_without_backup_keeps_copy(monkeypatch, tmp_path):
    _point(monkeypatch, tmp_path)
    (tmp_path / "portfolio.json").write_text("[1,2]", encoding="utf-8")
    got = pt.get_account()
    assert got["cash_krw"] == pt.STARTING_CAPITAL_KRW
    assert (list(tmp_path.glob("portfolio.corrupt-*.json"))[0]).read_text() == "[1,2]"


def test_read_failure_refuses_to_save(monkeypatch, tmp_path):
    _point(monkeypatch, tmp_path)
    a = pt._new_account(); a["cash_krw"] = 5.0
    pt._save_account(a)
    orig = pt.Path.read_text

    def boom(self, *a, **k):
        if self.name == "portfolio.json":
            raise PermissionError("denied")
        return orig(self, *a, **k)
    monkeypatch.setattr(pt.Path, "read_text", boom)
    acct = pt.get_account()
    assert acct.get("_read_failed")
    pt._save_account(acct)
    monkeypatch.setattr(pt.Path, "read_text", orig)
    assert json.loads((tmp_path / "portfolio.json").read_text())["cash_krw"] == 5.0


def test_mutators_hold_the_ledger_lock(monkeypatch, tmp_path):
    _point(monkeypatch, tmp_path)
    seen = []
    real = pt._save_account

    def spy(acct):
        # RLock 소유 여부: 다른 스레드에서 비차단 획득이 실패해야 잠긴 것이다.
        r = []
        t = threading.Thread(target=lambda: r.append(pt._LEDGER_LOCK.acquire(blocking=False)))
        t.start(); t.join()
        if r[0]:
            pt._LEDGER_LOCK.release()
        seen.append(not r[0])
        real(acct)
    monkeypatch.setattr(pt, "_save_account", spy)
    pt.set_auto(True)
    pt.set_auto_size(5)
    pt.snapshot_equity(1000.0)
    assert seen and all(seen)


def test_alpha_first_run_with_star_is_announced(tmp_path):
    """새 캠페인(⑨)의 첫 실행이 낸 ⭐ 는 알린다 — 옛 판은 첫 실행을 무조건 침묵했다(2026-12-23)."""
    from bot import alpha_events as ae
    d = ae._sig_diff(tmp_path, {"k": "- ⭐ 외국인 상위 h5 ▲"})
    assert d and d["first"] and d["added"] == ["- ⭐ 외국인 상위 h5 ▲"]
    assert "첫 판정" in ae.changes_text([("⑨", d)])
    assert ae._sig_diff(tmp_path, {"k": "- ⭐ 외국인 상위 h5 ▲"}) is None      # 둘째부터는 변화만


def _ledger(monkeypatch, tmp_path, rows):
    from bot import usage_tracker as ut
    p = tmp_path / "usage.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    monkeypatch.setattr(ut, "USAGE_LOG", p)
    return ut


def test_cost_anomaly_fires_on_spike_and_names_subsystems(monkeypatch, tmp_path):
    import time as _t
    now = _t.mktime((2026, 12, 23, 12, 0, 0, 0, 0, -1))
    day = 86400
    rows = [{"type": "llm_call", "ts": now - i * day, "cost_usd": 1.0, "subsystem": "daily_byte"}
            for i in range(1, 8)]                                       # 하루 ₩1,380
    rows += [{"type": "llm_call", "ts": now - 60, "cost_usd": 10.0, "subsystem": "screener"},
             {"type": "llm_call", "ts": now - 30, "cost_usd": 1.0, "subsystem": "daily_byte"},
             {"type": "analysis", "ts": now - 10, "cost_usd": 99.0}]   # llm_call 만 센다
    ut = _ledger(monkeypatch, tmp_path, rows)
    a = ut.cost_anomaly(now=now)
    assert a and a["today_krw"] == 11 * ut.KRW_PER_USD and a["avg_krw"] == ut.KRW_PER_USD
    assert a["top"][0][0] == "screener"
    txt = ut.cost_anomaly_text(a)
    assert "AI 비용 급증" in txt and "screener" in txt and "11.0배" in txt


def test_cost_anomaly_quiet_cases(monkeypatch, tmp_path):
    import time as _t
    now = _t.mktime((2026, 12, 23, 12, 0, 0, 0, 0, -1))
    ut = _ledger(monkeypatch, tmp_path, [{"type": "llm_call", "ts": now - 60, "cost_usd": 50.0}])
    assert ut.cost_anomaly(now=now) is None                  # 직전 7일 기록 없음 → 판정 안 함
    rows = [{"type": "llm_call", "ts": now - i * 86400, "cost_usd": 0.001} for i in range(1, 8)]
    rows.append({"type": "llm_call", "ts": now - 60, "cost_usd": 1.0})   # ₩1,380 < 최소액
    ut = _ledger(monkeypatch, tmp_path, rows)
    assert ut.cost_anomaly(now=now) is None
    rows = [{"type": "llm_call", "ts": now - i * 86400, "cost_usd": 5.0} for i in range(1, 8)]
    rows.append({"type": "llm_call", "ts": now - 60, "cost_usd": 10.0})  # 2배 < 3배
    ut = _ledger(monkeypatch, tmp_path, rows)
    assert ut.cost_anomaly(now=now) is None


def test_cost_alert_loop_is_registered():
    import ast
    import pathlib
    src = pathlib.Path("bot/telegram_bot.py").read_text(encoding="utf-8")
    t = ast.parse(src)
    names = {n.func.id for n in ast.walk(t) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "_periodic_cost_alert" in names


def test_market_index_skips_unchanged_writes(monkeypatch, tmp_path):
    """같은 데이터면 market/asia.html 을 다시 쓰지 않는다 — 파일 시각이 안 바뀌어야 업데이트 배너도 조용하다."""
    import sys
    import types
    from bot import dashboard as dash
    monkeypatch.setattr(dash, "ARCHIVE_ROOT", tmp_path)
    fake = types.ModuleType("bot.market_overview")
    fake.fetch_all_market_data = lambda: {}
    monkeypatch.setitem(sys.modules, "bot.market_overview", fake)
    monkeypatch.setattr(dash, "_render_market_page", lambda data: "<html><body>M</body></html>")
    monkeypatch.setattr(dash, "_render_asia_page", lambda data: "<html><body>A</body></html>")
    dash.regenerate_market_index()
    m, a = tmp_path / "market.html", tmp_path / "asia.html"
    assert "M" in m.read_text() and "A" in a.read_text()
    t1 = (m.stat().st_mtime_ns, a.stat().st_mtime_ns)
    import os
    os.utime(m, ns=(1, 1)); os.utime(a, ns=(1, 1))
    dash.regenerate_market_index()
    assert (m.stat().st_mtime_ns, a.stat().st_mtime_ns) == (1, 1)     # 안 썼다
    monkeypatch.setattr(dash, "_render_market_page", lambda data: "<html><body>M2</body></html>")
    dash.regenerate_market_index()
    assert m.stat().st_mtime_ns != 1 and a.stat().st_mtime_ns == 1 and t1


def test_corrupt_ledger_is_quarantined_only_once(monkeypatch, tmp_path):
    _point(monkeypatch, tmp_path)
    a = pt._new_account(); a["cash_krw"] = 7.0
    pt._save_account(a); pt._save_account(a)
    (tmp_path / "portfolio.json").write_text("{깨짐", encoding="utf-8")
    for _ in range(3):
        assert pt.get_account()["cash_krw"] == 7.0
    assert len(list(tmp_path.glob("portfolio.corrupt-*.json"))) == 1     # 되살린 장부를 제자리에 썼다
