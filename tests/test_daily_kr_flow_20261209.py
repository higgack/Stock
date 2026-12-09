"""2026-12-09 — KRX 비밀번호를 바꾼 직후 `daily_kr_flow --why` ④ 는 ✅ 인데 ⑥ 이
'위 사유가 원인이다' 라고 빈 곳을 가리켰다(#55·#187b)."""
from bot import daily_kr_flow as k


def _lines(krx_ok):
    t = k.timer_verdict({}, "2026-12-08 19:00", cause_shown=not krx_ok)
    return k.why_verdict(td=True, llm_ok=True, login_kind="ok", login_fix="",
                         krx_ok=krx_ok, kr_age=5, missed_sessions=3,
                         stamp="2026-12-08 19:00", timer=t)


def test_recovered_source_does_not_point_at_missing_reason():
    out = _lines(True)
    assert not any("위 사유" in l for l in out)
    last = out[-1]
    assert last.startswith("↪") and "지금은 KRX 재료가 온다" in last


def test_failure_still_points_at_reason_above():
    out = _lines(False)
    assert any(l.startswith("❌") for l in out)
    assert "위 사유가 원인이다" in out[-1]


def test_systemd_line_also_honours_flag():
    f = {"ok": True, "t_LoadState": "loaded", "t_ActiveState": "active",
         "t_LastTriggerUSec": "x", "s_Result": "success", "s_ExecMainStatus": "0"}
    assert "위 사유" not in k._timer_line(f, cause_shown=False)
    assert "위 사유가 원인이다" in k._timer_line(f)
