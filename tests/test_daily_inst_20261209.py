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
