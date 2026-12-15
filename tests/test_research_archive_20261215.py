"""bot.research_archive — 덮어쓰기 표면을 날짜별로 남기는 적재(Alpha-lab, 2026-12-15)."""
from __future__ import annotations

import gzip
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import bot.research_archive as ra

KST = timezone(timedelta(hours=9))
D1 = datetime(2026, 12, 15, 16, 0, tzinfo=KST)
D2 = datetime(2026, 12, 16, 16, 0, tzinfo=KST)


@pytest.fixture
def env(tmp_path, monkeypatch):
    import bot.archive as ar
    import bot.marketcap_client as mc
    import bot.naver_sector_client as ns
    import bot.portfolio as pf
    home = tmp_path / "home"
    monkeypatch.setattr(ra.Path, "home", classmethod(lambda cls: home))
    mcd, nsd, ard, trd = (tmp_path / x for x in ("mc", "ns", "ar", "trade"))
    for d in (mcd, nsd, ard, trd):
        d.mkdir()
    monkeypatch.setattr(mc, "_CACHE_DIR", mcd)
    monkeypatch.setattr(ns, "_CACHE_DIR", nsd)
    monkeypatch.setattr(ar, "ARCHIVE_ROOT", ard)
    monkeypatch.setattr(pf, "PORTFOLIO_PATH", tmp_path / "portfolio.json")
    monkeypatch.setenv("TRADE_DATA_DIR", str(trd))
    return dict(home=home, mc=mcd, ns=nsd, ar=ard, trade=trd, pf=tmp_path / "portfolio.json")


def _fill(env):
    for axis, *_ in __import__("bot.marketcap_client", fromlist=["x"]).EMBED_AXES:
        (env["mc"] / f"marketcap_{axis}.json").write_text(json.dumps({"rows": [{"r": 1}], "ts": 1}))
    (env["ns"] / "theme.json").write_text(json.dumps({"themes": [{"n": "a"}], "partial": False}))
    (env["ns"] / "upjong.json").write_text(json.dumps({"up": [1], "down": [2]}))
    (env["ar"] / "ws_US.json").write_text(json.dumps(
        {"market": "US", "weeks": [{"monday": "2026-12-07"}, {"monday": "2026-12-14"}]}))
    env["pf"].write_text(json.dumps({"as_of": "x", "holdings": [{"t": "A"}]}))
    con = sqlite3.connect(env["trade"] / "customs.db")
    con.execute("CREATE TABLE customs_heatmap_leaf (hs_code TEXT, ref_ym TEXT, exp REAL)")
    con.executemany("INSERT INTO customs_heatmap_leaf VALUES (?,?,?)",
                    [("0302", "2026-11", 1.0), ("0101", "2026-11", 2.0), ("0101", "2026-10", 3.0)])
    con.commit()
    con.close()
    _touch(env, D1)


def _touch(env, when):
    """원천 캐시의 수정 시각을 그 날로 — 적재 키는 실행 날짜가 아니라 원천이 바뀐 날이다."""
    t = when.timestamp()
    for d in (env["mc"], env["ns"]):
        for p in d.glob("*.json"):
            os.utime(p, (t, t))


def _load(p: Path):
    with gzip.open(p, "rb") as f:
        return json.loads(f.read())


def _files(env, kind):
    d = env["home"] / ".tradingagents" / "research_archive" / kind
    return sorted(x.name for x in d.glob("*.json.gz")) if d.is_dir() else []


def test_write_is_idempotent_and_roundtrips(env):
    assert ra.write("k", "2026-12-15", {"a": 1}) == "wrote"
    assert ra.write("k", "2026-12-15", {"a": 1}) == "same"
    assert ra.write("k", "2026-12-15", {"a": 2}) == "wrote"
    assert _load(ra.root() / "k" / "2026-12-15.json.gz") == {"a": 2}


def test_run_once_archives_every_kind_with_its_own_key(env):
    _fill(env)
    res = ra.run_once(D1)
    assert all(v["ok"] for v in res.values()), res
    assert _files(env, "marketcap") == ["2026-12-15.json.gz"]
    assert _files(env, "theme") == ["2026-12-15.json.gz"]
    assert _files(env, "heatmap") == ["2026-10.json.gz", "2026-11.json.gz"]
    assert _files(env, "ws") == ["US_2026-12-14.json.gz"]
    assert _files(env, "portfolio") == ["2026-12-15.json.gz"]
    hm = _load(ra.root() / "heatmap" / "2026-11.json.gz")
    assert [r["hs_code"] for r in hm["rows"]] == ["0101", "0302"]
    mc = _load(ra.root() / "marketcap" / "2026-12-15.json.gz")
    assert len(mc["axes"]) == 6 and mc["missing"] == []
    st = json.loads((ra.root() / "_state.json").read_text())
    assert st["ver"] == ra.VERSION and set(st["result"]) == set(ra.KINDS)


def test_second_run_writes_nothing_and_portfolio_keys_only_on_change(env):
    _fill(env)
    ra.run_once(D1)
    res = ra.run_once(D2)
    assert res["portfolio"]["keys"] == []          # 내용이 같으면 새 날짜 키를 안 만든다
    assert res["heatmap"]["wrote"] == [] and res["ws"]["wrote"] == []
    assert _files(env, "portfolio") == ["2026-12-15.json.gz"]
    env["pf"].write_text(json.dumps({"as_of": "y", "holdings": []}))
    ra.run_once(D2)
    assert _files(env, "portfolio") == ["2026-12-15.json.gz", "2026-12-16.json.gz"]


def test_partial_upjong_does_not_overwrite_complete_same_day(env):
    """실제로 partial 로 캐시되는 건 업종이다(독립 리뷰 2026-12-15 High) — 둘 다 지킨다."""
    _fill(env)
    ra.run_once(D1)
    (env["ns"] / "upjong.json").write_text(json.dumps({"up": [], "down": [], "partial": True}))
    _touch(env, D1)
    ra.run_once(D1)
    got = _load(ra.root() / "theme" / "2026-12-15.json.gz")
    assert got["upjong"] == {"up": [1], "down": [2]} and "note" in got


def test_unchanged_cache_is_not_copied_to_later_dates(env):
    """아무도 화면을 안 연 주말 — 금요일 캐시가 토·일 날짜로 복제되면 안 된다(독립 리뷰 High)."""
    _fill(env)
    ra.run_once(D1)
    ra.run_once(D2)
    ra.run_once(D2 + __import__("datetime").timedelta(days=1))
    assert _files(env, "marketcap") == ["2026-12-15.json.gz"]
    assert _files(env, "theme") == ["2026-12-15.json.gz"]


def test_bad_key_is_refused(env):
    with pytest.raises(ValueError):
        ra.write("heatmap", "2026/11", {})
    with pytest.raises(ValueError):
        ra.write("heatmap", "..", {})


def test_heatmap_db_opened_read_only(env, monkeypatch):
    _fill(env)
    calls = []
    real = sqlite3.connect
    monkeypatch.setattr(ra.sqlite3, "connect", lambda *a, **k: (calls.append((a, k)), real(*a, **k))[1])
    ra.collect_heatmap(D1)
    assert calls and calls[0][0][0].endswith("?mode=ro") and calls[0][1].get("uri") is True


def test_missing_sources_skip_with_reason_and_check_reports(env):
    res = ra.run_once(D1)
    assert not any(v["ok"] for v in res.values())
    assert "없음" in res["marketcap"]["reason"] and "DB 없음" in res["heatmap"]["reason"]
    out = "\n".join(ra.check())
    assert ra.VERSION in out and "⚠️ 건너뜀" in out and "0개" in out


def test_one_failing_kind_does_not_stop_others(env, monkeypatch):
    _fill(env)
    monkeypatch.setitem(ra.COLLECTORS, "theme", lambda now=None: 1 / 0)
    res = ra.run_once(D1)
    assert res["theme"]["ok"] is False and "ZeroDivisionError" in res["theme"]["reason"]
    assert res["marketcap"]["ok"] and res["portfolio"]["ok"]


def test_registered_as_periodic_task():
    src = (Path(__file__).resolve().parents[1] / "bot" / "telegram_bot.py").read_text(encoding="utf-8")
    assert "async def _periodic_research_archive" in src
    assert "asyncio.create_task(_periodic_research_archive())" in src
