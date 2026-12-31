"""유럽 대형주를 심리지도·섹터혼합·섹터종목에, 섹터 ETF 가 없는 나라는 시가총액 상위로(사용자 2026-12-30)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from bot import eu_sectors as es
from bot import eu_universe as eu
from bot import world_sector_pages as wp
from bot import world_sectors as ws
from bot.tv_scanner import ScanError
from tests import world_sectors_fixture as fx

K = timezone(timedelta(hours=9))


def bars(last: str, n: int = 60, step: float = .01):
    idx = pd.bdate_range(end=last, periods=n)
    out = {}
    for i, t in enumerate(eu.ALL):
        c = [100 + i * .1 + j * step * (1 + i % 7) for j in range(n)]
        out[t] = pd.DataFrame({"Close": c, "High": c, "Low": c, "Volume": [1000 + i + j for j in range(n)]}, index=idx)
    return out


SH = dict.fromkeys(eu.ALL, 1e6)


def test_every_industry_of_the_universe_has_a_shared_name():
    assert {v[1] for v in eu.ALL.values()} <= set(es.MAP)
    assert {s for s, _i in es.MAP.values()} == set(es.SEC_KO)


def test_scan_turns_bars_into_the_same_rows_the_other_countries_have():
    got = es.scan("2026-12-29", px=bars("2026-12-29"), sh=SH, rate=lambda c: {"GBp": .0115}.get(c, 1.0))
    assert len(got["rows"]) == len(eu.ALL)
    r = next(x for x in got["rows"] if x["name"] == "SHEL.L")
    b = bars("2026-12-29")["SHEL.L"]
    assert r["close"] == pytest.approx(b["Close"].iloc[-1] * .0115) and r["market_cap_basic"] == pytest.approx(r["close"] * 1e6)
    assert r["Value.Traded"] == pytest.approx(r["close"] * b["Volume"].iloc[-1])
    assert r["change"] == pytest.approx((b["Close"].iloc[-1] / b["Close"].iloc[-2] - 1) * 100)
    n = ws.normalize(r)
    assert n and wp.lookup_href(n[0]) == "lookup/SHEL.L" and not n[9]


@pytest.mark.parametrize("kw,kind", [
    ({"px": bars("2026-12-28"), "sh": SH}, "stale"), ({"px": dict(list(bars("2026-12-29").items())[:100]), "sh": SH}, "partial"), ({"px": bars("2026-12-29"), "sh": {}}, "partial")])
def test_a_half_received_day_is_refused(kw, kind):
    with pytest.raises(ScanError) as e:
        es.scan("2026-12-29", rate=lambda c: 1.0, **kw)
    assert e.value.kind == kind


def test_a_currency_without_a_rate_and_a_split_bar_are_left_out():
    px = bars("2026-12-29")
    px["SHEL.L"].loc[px["SHEL.L"].index[-1], "Close"] = 10
    got = es.scan("2026-12-29", px=px, sh=SH, rate=lambda c: None if c == "SEK" else 1.0)
    names = {r["name"] for r in got["rows"]}
    assert "SHEL.L" not in names and not any(t.endswith(".ST") for t in names) and len(names) > 400


def test_share_counts_are_kept_and_filled_in_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    asked = []

    def get(t):
        asked.append(t)
        if t == "BAD":
            raise OSError("x")
        return 5.0
    ts = [f"T{i}" for i in range(es.FILL + 50)]
    assert len(es.shares(ts, get=get, sleep=lambda s: None, now=1e9)) == es.FILL
    assert len(es.shares(ts, get=get, sleep=lambda s: None, now=1e9)) == es.FILL + 50 and len(asked) == es.FILL + 50
    es.shares(ts, get=get, sleep=lambda s: None, now=1e9 + 100)
    assert len(asked) == es.FILL + 50, "아는 것은 다시 묻지 않는다"
    assert es.shares(["T0"], get=lambda t: 1 / 0, sleep=lambda s: None, now=1e9 + es.KEEP + 9) == {"T0": 5.0}, "못 받으면 옛 값"


def test_first_run_fills_the_past_weeks_from_the_same_bars(tmp_path, monkeypatch):
    real = es.scan
    with fx.patched(tmp_path, monkeypatch):
        monkeypatch.setattr(es, "scan", lambda day, **kw: real(day, **{"px": bars("2026-10-12"), "sh": SH, "rate": lambda c: 1.0, **kw}))
        now = datetime(2026, 10, 13, 9, 30, tzinfo=K)
        ws.tick(now)
        have = ws.stored_dates("EU")
        assert have[-1] == "2026-10-12" and len(have) >= ws.BASE_N + 5
        snap = ws.load_snapshot("EU", "2026-10-07")
        r = next(x for x in snap["rows"] if x[0] == "EU:SAP.DE")
        b = bars("2026-10-12")["SAP.DE"]["Close"].loc[:"2026-10-07"]
        assert r[4] == pytest.approx((b.iloc[-1] / b.iloc[-2] - 1) * 100, abs=.01), "지난 날엔 그날의 등락"
        n = len(have)
        ws.tick(now + timedelta(minutes=15))
        assert len(ws.stored_dates("EU")) == n


def test_top_by_cap_and_the_labels(tmp_path, monkeypatch):
    with fx.patched(tmp_path, monkeypatch) as fake:
        fx.simulate(fake, datetime(2026, 9, 28, tzinfo=K), 15)
        now = datetime(2026, 10, 13, 9, 30, tzinfo=K)
        p = wp.stocks_payloads(now)
        assert set(p) == set(ws.MARKETS)
        for m in ("JP", "TW", "CN_A", "HK", "EU"):
            assert len(p[m]["etfs"]) >= 3 and len(p[m]["weeks"]) == 2 and "ETF 보유 목록이 아닙니다" in p[m]["head"]
            for e in p[m]["etfs"]:
                rows = e["tables"][0]["rows"]
                assert len(rows) == wp.TOP_CAP and [r["cap"] for r in rows] == sorted((r["cap"] for r in rows), reverse=True)
                assert e["tables"][0]["wt"] == "섹터 몫" and 0 < sum(r["w"] for r in rows) <= 100.001
        assert p["KR"]["etfs"][0]["tables"][0].get("wt") is None
        html = wp.render_stocks(p, ws.load_state(), now)
        assert "ws-etf-EU-0-0" in html and '"wt": "섹터 몫"' in html and "🇪🇺" in html


def test_a_label_that_read_badly_is_fixed_when_stored_days_are_read(tmp_path):
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"labels": {"ind": {"Pharmaceuticals: Major": "의약품: 주요", "Semiconductors": "반도체"}}}, ensure_ascii=False), encoding="utf-8")
    got = ws._fix_labels(json.loads(f.read_text(encoding="utf-8")))
    assert got["labels"]["ind"] == {"Pharmaceuticals: Major": "제약(신약·오리지널)", "Semiconductors": "반도체"}
    assert ws._fix_labels(None) is None


def test_a_mix_record_frozen_before_europe_still_draws():
    assert wp._mix_cell("EU", None, "week", {"markets": {}}) == "<td class='ws-off'>—</td>"


def test_the_probe_asks_yahoo_for_europe(monkeypatch, capsys):
    real = es.scan
    monkeypatch.setattr(ws, "due_session", lambda m, now=None: "2026-12-29")
    monkeypatch.setattr(es, "scan", lambda d: real(d, px=bars(d), sh=SH, rate=lambda c: 1.0))
    monkeypatch.setattr(ws, "_scanner", lambda: __import__("bot.tv_scanner", fromlist=["x"]))
    ws.probe("EU")
    assert f"✅ EU: 원천 totalCount {len(eu.ALL)} · 받은 행 {len(eu.ALL)}" in capsys.readouterr().out
