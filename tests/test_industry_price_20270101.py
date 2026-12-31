"""산업분석의 주가 문단과 직전 분기 대비(사용자 2027-01-01)."""
import json
import re

import pytest

from bot import industry_price as ip
from bot import quarter_report as qr

K = ("tk", "name", "cap", "cur", "n", "rev", "op", "ni", "p", "mat")


def put(monkeypatch, tmp_path, rows, mk="KR"):
    monkeypatch.setattr(qr, "out_path", lambda m: tmp_path / f"{m}.json")
    monkeypatch.setattr(ip, "_SEEN", {})
    (tmp_path / f"{mk}.json").write_text(json.dumps({"k": K, "r": rows}), encoding="utf-8")


def co(i, p6, p3, op=(12, 10, 10), mat=(6, 10, 5, 10), rev=(110, 100, 100), n=3, cur="KRW"):
    return [f"{i:06d}", f"회사{i}", 1000 - i, cur, n, list(rev), list(op), list(op), [p6 * 2, p6, p3, 0, -5], list(mat) if mat else None]


REST = [co(100 + i, 0, 0) for i in range(40)]                      # 나라의 나머지 회사 — 가운데 등락 0%
TKS = [f"{i:06d}.KS" for i in range(8)]


def test_good_results_and_a_lagging_price_are_read_through_the_industrys_own_habit(monkeypatch, tmp_path):
    put(monkeypatch, tmp_path, [co(i, -20, -10, mat=(8, 10, 5, 10)) for i in range(8)] + REST)
    d = ip.look(TKS)
    assert d["n"] == 8 and d["p6"] == -20 and d["r6"] == -20 and d["rq"] == 10
    assert "20% 내려 같은 나라 가운데 회사보다 20%p 뒤졌습니다" in d["say"] and "8곳 가운데 8곳이 1년 전보다 늘었습니다" in d["say"]
    assert "다음 분기들이 꺾일 것을 미리 본 것일 수 있습니다" in d["say"] and "여섯 달 80%, 끝난 뒤 석 달 50%로 주가가 먼저 움직였습니다" in d["say"] and "뒤진 곳은 회사0, 회사1, 회사2입니다" in d["say"]
    put(monkeypatch, tmp_path, [co(i, -20, -10, mat=(5, 10, 8, 10)) for i in range(8)] + REST)
    assert "아직 덜 비쳤을 수 있습니다" in ip.look(TKS)["say"]
    put(monkeypatch, tmp_path, [co(i, -20, -10, mat=None) for i in range(8)] + REST)
    say = ip.look(TKS)["say"]
    assert "가를 수 없습니다" in say and "비율은" not in say                # 재지 못한 버릇은 말하지 않는다


def test_the_other_three_corners_and_a_turn_in_the_last_three_months(monkeypatch, tmp_path):
    put(monkeypatch, tmp_path, [co(i, 30, -6, op=(8, 9, 10)) for i in range(8)] + REST)
    say = ip.look(TKS)["say"]
    assert "실적은 나빠졌는데 주가가 앞선 산업" in say and "최근 석 달은 6%p 뒤져 힘이 빠졌습니다" in say
    put(monkeypatch, tmp_path, [co(i, 30, 10) for i in range(8)] + REST)
    assert "실적과 주가가 함께 좋습니다" in ip.look(TKS)["say"]
    put(monkeypatch, tmp_path, [co(i, -30, 6, op=(8, 9, 10)) for i in range(8)] + REST)
    say = ip.look(TKS)["say"]
    assert "함께 나쁩니다" in say and "앞서 돌아서는 모습" in say


def test_quarter_over_quarter_leaves_out_half_year_reporters_and_losses_before(monkeypatch, tmp_path):
    put(monkeypatch, tmp_path, [co(i, 1, 1, rev=(120, 100, 100), op=(24, 10, 10)) for i in range(5)] + [co(i, 1, 1, rev=(900, 100, 100), n=6) for i in range(5, 8)] + REST)
    d = ip.look(TKS)
    assert d["rq"] == 20 and d["oq"] == 10
    assert ip.look(TKS, net=True)["oq"] is None and ip.look(TKS, net=True)["rq"] == 140


@pytest.mark.parametrize("files", [False, True])
def test_too_few_companies_or_no_file_says_nothing(monkeypatch, tmp_path, files):
    put(monkeypatch, tmp_path, ([co(i, 5, 5) for i in range(3)] + REST) if files else [])
    if not files:
        (tmp_path / "KR.json").unlink()
    d = ip.look(TKS)
    assert d["say"] == "" and d["r6"] is None


@pytest.mark.parametrize("tk,mk,code", [("6857.T", "JP", "6857.T"), ("2330.TW", "TW", "2330.TW"), ("600519.SS", "CN", "600519.SS"), ("0700.HK", "HK", "0700.HK"), ("ASML.AS", "EU", "ASML.AS"), ("NVDA", "US", "NVDA"), ("035420.KQ", "KR", "035420")])
def test_every_country_finds_its_own_file(monkeypatch, tmp_path, tk, mk, code):
    put(monkeypatch, tmp_path, [[code, "회사", 1, "X", 3, [1, 1, 1], [1, 1, 1], [1, 1, 1], [1, 1, 1, 1, 1], None]], mk)
    assert ip.find(tk)[0]["tk"] == code and ip.find("없는종목.T") is None


def test_the_card_the_industry_page_and_the_table_carry_it(monkeypatch, tmp_path):
    from bot import industry as ind
    from bot import industry_page as pg
    monkeypatch.setenv("HOME", str(tmp_path))
    c = ind.ALL["med"]
    d = c.payload()
    monkeypatch.setattr(ip, "look", lambda t, net=False: {"say": "주가 문단입니다.", "n": 9, "p6": 12.0, "r6": -3.4, "rq": 5.5, "oq": 1.2})
    h = pg.render_hub([(c, d, None, None)])
    assert "<b>주가</b> 주가 문단입니다." in h and all(x in h for x in ("+5.5%", "+1.2%p", "+12.0%", "-3.4%p"))
    t = re.search(r"<table>(.*?)</table>", h, re.S)[1]
    assert t.count("<th>") == 9 == t.split("<tbody>")[1].count("<td")
    one = pg.render_one(c, d, None)
    assert "주가 문단입니다." in one and "D.pxsay" in one
