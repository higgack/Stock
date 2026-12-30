"""🌍 소비 트렌드의 한국·미국 밖 회사 — 목록 · 반기와 분기 · 하루에 나눠 받기 · 화면(사용자 2026-12-30). 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import consumer_growth as cg
from bot import consumer_growth_page as page
from bot import consumer_trends as ct
from bot import trend_catalog as cat

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=cg.KST)
Q = [("2025-09-30", 100.0), ("2025-12-31", 110.0), ("2026-03-31", 105.0), ("2026-06-30", 120.0), ("2026-09-30", 130.0)]
H = [("2025-06-30", 200.0), ("2025-12-31", 230.0), ("2026-06-30", 250.0)]


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    return tmp_path


def test_every_trend_has_companies_from_more_than_two_lands():
    ls = {t.key: {cat.land(c[1]) for c in t.cos} for t in cat.TRENDS}
    thin = [k for k, v in ls.items() if len(v - {"KR", "US"}) < 2]
    assert len(thin) <= 6, thin
    assert {x[0] for x in cg.world()} >= {"EU", "JP", "CN", "HK", "TW"} and len(cg.world()) > 200
    assert [cat.land(t) for t in ("005930.KS", "NKE", "ONON", "LKNCY", "MC.PA", "7203.T", "600519.SS", "9992.HK", "2330.TW", "BRG.AX")] == \
        ["KR", "US", "EU", "CN", "EU", "JP", "CN", "HK", "TW", "ETC"]


def test_half_year_reporters_are_compared_half_with_half():
    q = cg.periods(Q)
    assert q[-1] == ("2026-07-01", "2026-09-30", 130.0, 100.0) and q[0][3] is None
    assert cg.periods(H)[-1] == ("2026-01-01", "2026-06-30", 250.0, 200.0)
    assert cg.periods(Q[:1]) == [] and cg.periods([Q[0], Q[-1]]) == []          # 하나뿐이거나 한 해 간격뿐이면 지어내지 않는다


def _get(tk):
    if tk == "OR.PA":
        return "EUR", H
    if tk == "MC.PA":
        raise LookupError("야후에 분기 매출이 없습니다")
    return "JPY", Q


def test_the_oldest_company_is_asked_first_and_a_failure_does_not_stop(db, monkeypatch):
    monkeypatch.setattr(cg, "world", lambda: [("EU", "MC.PA", "LVMH", "패션"), ("EU", "OR.PA", "로레알", "뷰티"), ("JP", "7974.T", "닌텐도", "취미")])
    say = []
    assert cg.sync_world(out=say.append, now=NOW, get=_get) == {"ok": 2, "bad": 1, "left": 0}
    asked = []
    cg.sync_world(out=say.append, now=NOW + timedelta(hours=21), get=lambda t: asked.append(t) or _get(t))
    assert asked == ["MC.PA"]                                                   # 받은 회사는 엿새 뒤, 실패한 회사는 이튿날
    con = cg.connect()
    r = {x["tk"]: x for x in cg.rows(con)}
    con.close()
    assert (r["OR.PA"]["y"], r["OR.PA"]["cur"], r["OR.PA"]["ym"], r["OR.PA"]["rank"]) == (25.0, "EUR", "2026-06", False) and r["7974.T"]["y"] == 30.0
    co = ct.companies()
    assert co["OR.PA"]["h"] == 1 and "h" not in co["7974.T"]


def test_a_blocked_source_stops_the_run(db, monkeypatch):
    monkeypatch.setattr(cg, "world", lambda: [("JP", f"{i}.T", str(i), "x") for i in range(1000, 1030)])
    n = []

    def no(tk):
        n.append(tk)
        raise OSError("429")
    assert cg.sync_world(out=lambda s: None, now=NOW, get=no)["left"] == 22 and len(n) == 8


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_one_country_can_be_picked(db, monkeypatch, tmp_path):
    monkeypatch.setattr(cg, "world", lambda: [("EU", "OR.PA", "로레알", "뷰티"), ("JP", "7974.T", "닌텐도", "취미")])
    cg.sync_world(out=lambda s: None, now=NOW, get=_get)
    h = page.render(page.payload())
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]

    def run(extra):
        (tmp_path / "t.js").write_text("""const els={},L={};function el(s){return els[s]||(els[s]={innerHTML:'',value:'',hidden:true,textContent:'',addEventListener(){}})}
el('data').textContent=%s;global.location={hash:''};global.window={addEventListener(){},scrollTo(){}};global.document={getElementById:el,querySelector:el,addEventListener(t,f){L[t]=f}};
%s
function tap(k,v){L.click({target:{closest:()=>({tagName:'BUTTON',hasAttribute:a=>a===k[0],getAttribute:a=>a===k[0]?k[1]||v:v})}})}
%s;console.log(el('#main').innerHTML)""" % (json.dumps(data), page.JS, extra), encoding="utf-8")
        r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr[-600:]
        assert "undefined" not in r.stdout and "NaN" not in r.stdout
        return r.stdout
    eu = run("tap(['data-f','mk'],'EU')")
    assert "<span>향수</span>" in eu and "로레알 <span class=\"up\">+25.0%" in eu and "<span>에어프라이어" in eu
    tw = run("tap(['data-f','mk'],'TW')")
    assert "자이언트" in tw and "<span>향수</span>" not in tw                      # 대만 회사가 없는 트렌드는 빠진다
    assert all(f">{n}</button>" in eu for n in ("한국", "미국", "유럽", "일본", "중국", "홍콩", "대만"))
    co = run("tap(['data-t'],'co')")
    assert "엔</td>" in co and "유로</td>" in co and "부문" in co


def test_every_page_is_redrawn_when_the_bot_starts():
    """배포는 봇을 다시 띄운다 — 화면 파일이 시작 목록에 없으면 새 표시가 다음 정기 실행까지 안 보인다(2026-12-30 월별 수입액 숫자)."""
    from pathlib import Path
    src = Path("bot/telegram_bot.py").read_text(encoding="utf-8") + Path("bot/ai_stack_page.py").read_text(encoding="utf-8")
    pages = [p.stem for p in Path("bot").glob("*_page.py") if re.search(r"^def regenerate\(", p.read_text(encoding="utf-8"), re.M)]
    assert len(pages) > 12 and not [p for p in pages if p not in src and p != "alerts_page"]     # 알림 화면은 dashboard.regenerate_alerts_index 가 부른다
    assert "regenerate_alerts_index()" in src
