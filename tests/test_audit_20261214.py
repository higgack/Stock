"""2026-12-14 결산 — FCF 원천 차단 ❌ 가 마지막 종목의 ⑤ 섹션 이름을 달고 올라왔다.

`[⑤ ❓ 판정 불가 — 분기 FCF 가 0개뿐…] [yfinance] ❌ 스냅샷 빈 응답 4/4종목` —
차단 줄은 전 종목에 대한 사실인데, 앞에 제목이 없어 결산이 직전 종목의 ⑤ 줄을
섹션으로 붙였다(#292 틀린 라벨은 없는 것보다 나쁘다). 제품 출력 그대로를
`_findings` 에 태워 잰다.
"""


def test_fcf_block_line_gets_its_own_section(monkeypatch, capsys):
    import bot.scripts.fcf_audit as fa
    from bot.audit_sweep import _findings
    monkeypatch.setattr(fa, "audit_one", lambda tk, d, years=3: {
        "lines": [f"── {tk}", "  ⑤ ❓ 판정 불가 — 분기 FCF 가 0개뿐"],
        "bad": 0, "unknown": 1, "bad_axes": [], "unknown_axes": [],
        "snap_empty": True})
    monkeypatch.setattr(fa, "yf_info_probe", lambda tk: f"직접 확인({tk}): 가짜")
    monkeypatch.setattr(fa.sys, "argv", ["fcf_audit", "AAA", "BBB"])
    fa.main()
    hits = [h for h in _findings(capsys.readouterr().out) if "스냅샷 빈 응답" in h]
    assert len(hits) == 1
    assert "⑤" not in hits[0] and "BBB" not in hits[0].split("]")[0]
    assert hits[0].startswith("[원천 상태(전 종목)]")
