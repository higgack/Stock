"""`fred_client --meta` — PPI·CPI 보드 후보 시리즈를 원천 메타로 재는 도구(2026-12-21).

샌드박스는 FRED 를 못 재므로 후보는 VM 에서 이 도구로 실측한 뒤에만 보드에 넣는다(#151)."""
from datetime import date

import bot.fred_client as fc

_TODAY = date(2026, 12, 21)


def _m(**kw):
    base = {"frequency_short": "M", "observation_start": "1985-01-01",
            "observation_end": "2026-11-01", "title": "PPI: X",
            "seasonal_adjustment_short": "NSA"}
    base.update(kw)
    return base


def test_live_monthly_series_passes():
    g, why = fc.meta_verdict(_m(), today=_TODAY)
    assert g == "✅" and "1985-01-01 ~ 2026-11-01" in why


def test_each_disqualifier_is_named():
    assert fc.meta_verdict(_m(frequency_short="Q"), today=_TODAY)[1].startswith("월간 아님")
    assert "시작 2021-06-01" in fc.meta_verdict(_m(observation_start="2021-06-01"), today=_TODAY)[1]
    g, why = fc.meta_verdict(_m(observation_end="2018-08-01"), today=_TODAY)
    assert g == "❌" and "2018-08-01" in why
    # 경계: 150일 정확히는 통과, 하루 넘으면 탈락
    assert fc.meta_verdict(_m(observation_end="2026-07-24"), today=_TODAY)[0] == "✅"
    assert fc.meta_verdict(_m(observation_end="2026-07-23"), today=_TODAY)[0] == "❌"


def test_unfetched_meta_is_unknown_not_fail():
    assert fc.meta_verdict(None, today=_TODAY)[0] == "❓"


def test_report_prints_title_and_tally(monkeypatch, capsys):
    monkeypatch.setattr(fc, "_env_key", lambda k: "k", raising=False)
    import bot.env_keys as ek
    monkeypatch.setattr(ek, "env_key", lambda k: "k")
    metas = {"GOOD": _m(title="PPI by Industry: Flour Milling"), "OLD": _m(observation_end="2015-01-01")}
    monkeypatch.setattr(fc, "fetch_series_meta", lambda sid: metas.get(sid))
    assert fc.meta_report(["GOOD", "OLD", "NONE"]) == 0
    out = capsys.readouterr().out
    good = next(l for l in out.splitlines() if " GOOD " in l)
    assert good.startswith("✅") and "Flour Milling" in good
    assert next(l for l in out.splitlines() if " OLD " in l).startswith("❌")
    assert next(l for l in out.splitlines() if " NONE " in l).startswith("❓")
    assert out.rstrip().splitlines()[-1] == "✅ 1 / ❌ 1 / ❓ 1"


def test_report_without_key_fails(monkeypatch, capsys):
    import bot.env_keys as ek
    monkeypatch.setattr(ek, "env_key", lambda k: "")
    monkeypatch.setattr(fc, "fetch_series_meta", lambda sid: (_ for _ in ()).throw(AssertionError("asked")))
    assert fc.meta_report(["X"]) == 1
