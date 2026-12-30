"""Breadth 전략에 일본·대만·중국·홍콩·유럽(사용자 2026-12-30 "유럽말고도 다른 나라도 해줘. 다 포함해서")."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import time

import pandas as pd
import pytest

from bot import breadth_sectors as sec
from bot import breadth_strategy as bs

EXP = "2026-12-30"
DAYS = [str(d)[:10] for d in pd.bdate_range(end="2026-12-31", periods=430)]          # 마지막 봉(12-31)은 아직 안 끝난 날


def rows(step: float, days=DAYS) -> list[dict]:
    return [{"date": d, "close": 100 * (1 + step) ** i, "high": 0, "low": 0, "volume": 1} for i, d in enumerate(days)]


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(bs, "_SIGNAL_DIR", tmp_path)
    asked: list = []

    def series(t, days=400):
        asked.append(t)
        return rows(.001 if t in {b[0] for b in sec.BENCH.values()} else .002 if sum(map(ord, t)) % 3 else -.001)
    monkeypatch.setattr(bs, "_series", series)
    monkeypatch.setattr(bs, "_fetch_sentiment", lambda m: {})
    real = sec.fetch
    monkeypatch.setattr(sec, "fetch", lambda m, s, **k: real(m, s, **{"exp": EXP, "tw": lambda n, a: (asked.append("TW " + n), rows(.001))[1],
                                                                        "closes": lambda ts: (asked.append("HK"), {t: {r["date"]: r["close"] for r in rows(.0015)} for t in ts})[1], **k}))
    return asked


def test_the_lists_are_whole_and_never_overlap():
    assert [len(sec.sectors(m)) for m in sec.MARKETS] == [13, 11, 17, 27, 16, 16, 19]
    for m in sec.MARKETS:
        s = sec.sectors(m)
        assert len(set(s.values())) == len(s) and m in sec.BENCH and m in sec.NAME and sec.source_label(m) != "섹터 ETF"
    hk = [c for v in sec.HK.values() for c in v.split()]
    assert len(hk) == len(set(hk)) > 75 and all(re.fullmatch(r"\d{4}", c) for c in hk) and min(len(v.split()) for v in sec.HK.values()) >= 3
    assert sec.sectors("JP")["1631.T"] == "은행" and sec.sectors("JP")["1633.T"] == "부동산" and sec.sectors("JP")["1621.T"] == "의약품"


def test_every_country_gets_a_card_that_stops_at_the_last_finished_day(box):
    data = bs.build_all()
    assert list(data) == list(sec.MARKETS)
    for m in ("JP", "TW", "CN_A", "HK", "EU"):
        d = data[m]
        assert d["asof"] == EXP and d["breadth"]["counted"] == len(sec.sectors(m)) and d["regime"] and not d["sentiment"], m
        assert len(bs.load_signals(m)) == bs._BACKFILL_MONTHS
    n = len(box)
    bs.build_all()
    again = box[n:]
    assert set(again) == {t for m in ("KR", "US") for t in (*sec.sectors(m), sec.BENCH[m][0])}, "그날 것을 받았으면 다시 묻지 않는다"


def test_only_what_was_missing_is_asked_again(box, monkeypatch):
    bad = {"Semiconductor", "Food"}
    tw = lambda n, a: [] if n in bad else (box.append(n), rows(.001))[1]          # noqa: E731
    _b, r, miss = sec.fetch("TW", None, tw=tw)
    assert miss == ["반도체", "식품"] and len(r) == 25
    box.clear()
    bad.clear()
    assert sec.fetch("TW", None, tw=tw)[2] == ["반도체", "식품"] and not box, "방금 물었으면 또 묻지 않는다(시장타이밍과 이 보드가 잇따라 부른다)"
    later = time.time() + 3100
    monkeypatch.setattr(sec.time, "time", lambda: later)
    _b, r, miss = sec.fetch("TW", None, tw=tw)
    assert not miss and sorted(box) == ["Food", "Semiconductor"] and list(r) == list(sec.sectors("TW").values())


def test_a_month_is_not_fixed_from_a_quarter_missing_sample(box, monkeypatch):
    keep = bs._series
    monkeypatch.setattr(bs, "_series", lambda t, days=400: [] if t in ("EXV1.DE", "EXV2.DE", "EXV3.DE", "EXV4.DE", "EXV5.DE") else keep(t))
    live, new = bs.build_with_signals("EU")
    assert live["breadth"]["counted"] == 14 and not new and not bs.load_signals("EU")


def test_no_index_means_no_card_not_a_broken_one(box, monkeypatch):
    monkeypatch.setattr(bs, "_series", lambda t, days=400: [])
    assert bs.build_with_signals("JP") == ({}, [])


def test_the_equal_weight_basket():
    d = ["1", "2", "3", "4"]
    px = {"a": {"1": 100, "2": 110, "3": 110, "4": 121}, "b": {"1": 50, "2": 50, "3": 55}, "c": {"1": 10, "2": 11, "3": 11}}
    b = sec.basket(px, d)
    assert [r["date"] for r in b] == ["1", "2", "3"], "절반 넘게 값이 있는 날만"
    assert b[1]["close"] == pytest.approx(100 * (1 + (.1 + 0 + .1) / 3)) and b[2]["close"] == pytest.approx(b[1]["close"] * (1 + .1 / 3))


def test_the_page_opens_one_country_at_a_time_and_says_which_it_could_not_get(box, tmp_path):
    data = bs.build_all()
    del data["HK"]
    h = bs.render_page(data)
    assert h.count("class='js-bs-p'") == 6 and "🇭🇰 홍콩</b></td><td colspan='7'" in h and "F&amp;G" not in re.search(r"data-m='JP'>(.*?)js-bs-p", h, re.S)[1]
    used = set(re.findall(r"bs-[a-z]+", re.sub(r"<style>.*?</style>|<script>.*?</script>", "", h, flags=re.S))) - {"bs-p"}
    assert used <= set(re.findall(r"\.(bs-[a-z]+)", h)), used
    if shutil.which("node"):
        js = """const mk=m=>({m,style:{},on:0,getAttribute(){return m},classList:{toggle(c,v){}},addEventListener(t,f){this.f=f}});
const B=%s.map(mk),P=%s.map(mk);global.document={querySelector(){return null},querySelectorAll:s=>s==='.bs-b'?B:P};global.location={hash:'#EU'};let H;global.window={addEventListener(t,f){H=f}};global.history={replaceState(){}};
%s;const vis=()=>P.filter(x=>x.style.display==='').map(x=>x.m).join();const a=vis();B[2].f();const b=vis();location.hash='#CN_A';H();const c=vis();location.hash='#x';H();console.log(a,b,c,vis())""" % (json.dumps(list(data)), json.dumps(list(data)), bs._BS_JS)
        (tmp_path / "t.js").write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=30)
        assert r.stdout.split() == ["EU", "JP", "CN_A", "CN_A"], r.stderr
