"""2026-12-09 — `daily_inst --probe` 가 KRX 로그인 갈래를 가른다(#82·#279).

VM `--why`: 연속 실패 18 · 기관·시총 둘 다 빈 응답 → 사유 '로그인·장애' 한 문장. 처방이
정반대라 probe 가 pykrx 가 stdout 으로 찍는 로그인 원문을 daily_kr_flow 판정기로 읽는다.
"""
from bot import daily_inst as di


def _run(monkeypatch, capsys, printed):
    def nets(d):
        print(printed)
        return None, "KOSPI 응답이 비었다", "empty"
    monkeypatch.setattr(di, "fetch_nets", nets)
    monkeypatch.setattr(di, "fetch_mcap", lambda d: (None, "시가총액 조회 실패", "error"))
    monkeypatch.setattr(di, "_load_env", lambda: None)
    rc = di.probe("2026-12-08")
    return rc, capsys.readouterr().out


def test_probe_names_password_change_branch(monkeypatch, capsys):
    rc, out = _run(monkeypatch, capsys, "KRX 로그인 실패: 비밀번호 변경이 필요합니다")
    assert rc == 1
    line = next(l for l in out.splitlines() if "KRX 로그인" in l)
    assert line.startswith("❌") and "[pw_change]" in line


def test_probe_without_known_phrase_shows_raw(monkeypatch, capsys):
    _, out = _run(monkeypatch, capsys, "알 수 없는 응답 XYZ")
    line = next(l for l in out.splitlines() if l.startswith("❓ KRX 로그인"))
    assert "XYZ" in line          # 단정 대신 원문 표본(#165)
    assert "비밀번호 변경이 필요합니다" not in out


def test_outage_reason_points_to_probe():
    assert "--probe" in di._PROBE_HINT and di._PROBE_HINT.startswith("cd ~/stock && ")


def _state_tick(monkeypatch, tmp_path, env_mtime):
    from datetime import datetime, timedelta
    import os
    monkeypatch.setattr(di, "_DIR", tmp_path)
    monkeypatch.setattr(di, "_STATE", tmp_path / "state.json")
    env = tmp_path / ".env"
    env.write_text("X=1\n")
    monkeypatch.setattr(di, "_ENV_FILE", env)
    from bot import code_freshness as cf
    monkeypatch.setattr(cf, "process_started", lambda: 0.0)   # 오래전에 뜬 프로세스
    now = di._now(datetime(2026, 12, 9, 17, 30))
    last = now - timedelta(hours=2)
    os.utime(env, (env_mtime(last).timestamp(),) * 2)
    di._write_json(di._STATE, {"fails": 18, "last_try": di._iso(last),
                               "next_try": di._iso(now + timedelta(hours=1)),
                               "reason": "KRX 가 답하지 않음",
                               "days": {"recheck:2026-12-04": {
                                   "n": 38, "next_try": di._iso(now + timedelta(hours=1))}}})
    seen = {}

    def body(st, now_, budget, res):
        seen["env_reset"] = res.get("env_reset")
    monkeypatch.setattr(di, "_tick_body", body)
    res = di.tick(now=now)
    return res, seen


def test_env_changed_after_last_try_skips_backoff(monkeypatch, tmp_path):
    """2026-12-09: KRX 비밀번호를 바꿨는데 연속 실패 대기(3시간)를 다 기다렸다."""
    from datetime import timedelta
    res, seen = _state_tick(monkeypatch, tmp_path, lambda last: last + timedelta(minutes=30))
    assert res["status"] != "backoff" and seen.get("env_reset") is True


def test_env_older_than_last_try_keeps_backoff(monkeypatch, tmp_path):
    from datetime import timedelta
    res, seen = _state_tick(monkeypatch, tmp_path, lambda last: last - timedelta(minutes=30))
    assert res["status"] == "backoff" and not seen       # 대기를 지킨다(한 번만 당겨진다)


def test_missing_env_file_keeps_backoff(monkeypatch, tmp_path):
    from datetime import datetime
    from bot import code_freshness as cf
    monkeypatch.setattr(cf, "process_started", lambda: 0.0)
    monkeypatch.setattr(di, "_ENV_FILE", tmp_path / "nope")
    assert di._env_changed_since(datetime(2026, 1, 1)) is False
    assert di._env_changed_since(None) is False


def test_restart_after_last_try_skips_backoff(monkeypatch, tmp_path):
    """2026-12-09 실측: 계정 잠금만 풀려 `.env` 는 9월 이후 그대로였다 — 봇 재시작이 신호다."""
    from datetime import timedelta
    from bot import code_freshness as cf
    _, _ = _state_tick(monkeypatch, tmp_path, lambda last: last - timedelta(days=90))
    di._write_json(di._STATE, {"fails": 18, "last_try": "2026-12-09T15:51:24+09:00",
                               "next_try": "2026-12-09T23:00:00+09:00"})
    from datetime import datetime
    now = di._now(datetime(2026, 12, 9, 18, 35))
    monkeypatch.setattr(cf, "process_started", lambda: now.timestamp() - 60)
    res = di.tick(now=now)
    assert res["status"] != "backoff" and res.get("env_reset") is True
    monkeypatch.setattr(cf, "process_started", lambda: now.timestamp() - 86400)
    di._write_json(di._STATE, {"fails": 18, "last_try": di._iso(now),
                               "next_try": "2026-12-09T23:00:00+09:00"})
    assert di.tick(now=now)["status"] == "backoff"     # 재시작 뒤 한 번 시도했으면 다시 대기
