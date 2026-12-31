"""🎯 증권사 목표가 — 일본·대만·홍콩·중국·유럽(사용자 2026-12-30). 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from contextlib import closing
from datetime import date, datetime

import pytest

from bot import targets as tg
from bot import targets_page as page

DAY = date(2026, 12, 31)


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "t.db"))
    monkeypatch.setattr("bot.us_symbol_names.us_symbol_names", lambda: {})

    class Day(tg.datetime):                                      # 자료가 2026-12-31 것이라 그날로 묶는다 — 안 묶으면 한 달 뒤부터 깨진다
        @classmethod
        def now(cls, tz=None):
            return cls(DAY.year, DAY.month, DAY.day, 12, tzinfo=tz)
    monkeypatch.setattr(tg, "datetime", Day)
    with closing(tg.connect()) as c:
        yield c


def hk(c, org, t, d, g="买入"):
    return {"SECURITY_CODE": c, "ORG_NAME": org, "TARGET_PRICE": t, "PUBLISH_DATE": d + " 00:00:00", "RATING_NAME": g, "SECURITY_NAME_ABBR": "腾讯控股"}


def fill(con):
    asked = []

    def em(rep, pg, **kw):
        asked.append((rep, pg, kw))
        if rep == "RPT_HKF10_INFO_ORGRATING":
            return {"pages": 2, "data": [hk("00700", "招银国际金融有限公司", "600", "2026-12-20"), hk("80700", "招银国际金融有限公司", "600", "2026-12-20")] if pg == 1 else
                    [hk("00700", "招银国际金融有限公司", "500", "2026-10-02", "增持"), hk("00700", "华安证券股份有限公司", None, "2026-12-21", "买入(Buy)")]}
        return {"pages": 1, "data": [{"SECURITY_CODE": "600519", "SECURITY_NAME_ABBR": "贵州茅台", "RATING_ORG_NUM": 43, "DEC_AIMPRICEMAX": 2030, "DEC_AIMPRICEMIN": 1570},
                                     {"SECURITY_CODE": "000009", "RATING_ORG_NUM": 1, "DEC_AIMPRICEMAX": 5, "DEC_AIMPRICEMIN": 5}, {"SECURITY_CODE": "000010", "RATING_ORG_NUM": 9, "DEC_AIMPRICEMAX": None, "DEC_AIMPRICEMIN": None}]}
    assert tg.sync_hk(con, DAY, get=em, uni={"0700.HK": ("텐센트", "", None, "")}) == 3
    assert tg.sync_cn(con, DAY, get=em, uni={"600519.SS": ("Kweichow Moutai", "", 1, "")}) == 1 and tg.sync_cn(con, DAY, get=em, uni={}) == 0
    unis = {"JP": {"7203.T": ("Toyota", "", 9, ""), "1.T": ("없음", "", 1, "")}, "EU": {"MC.PA": ("LVMH", "", None, "")}}
    vals = {"7203.T": {"targetMeanPrice": 3300, "targetHighPrice": 4000, "targetLowPrice": 2500, "currentPrice": 3000, "numberOfAnalystOpinions": 18}, "1.T": {"currentPrice": 10}, "MC.PA": {"targetMeanPrice": 700, "currentPrice": 600}}
    assert tg.sync_avg(con, DAY, get=vals.get, unis=unis, paused=lambda: False, sleep=lambda s: None) == (2, 0, "")
    assert tg.sync_avg(con, DAY, get=lambda t: 1 / 0, unis=unis, paused=lambda: False, sleep=lambda s: None) == (0, 0, "")       # 방금 물은 회사는 사흘 뒤에
    return asked


def test_hong_kong_has_brokers_and_the_rest_have_averages(con):
    asked = fill(con)
    assert "2026-07-04" in asked[0][2]["filter"]
    c = tg.card("0700.HK")
    assert [(r["firm"], r["t"], r["v"], r["grade"]) for r in c["rows"]] == [("华安证券", None, "", "매수"), ("招银国际金融", 600.0, "상향", "매수"), ("招银国际金融", 500.0, "첫 목표가", "비중확대")] and "cons" not in c
    tg.sync_hk(con, DAY, get=lambda rep, pg, **kw: asked.append(kw["filter"]) or {}, uni={})
    assert "2026-12-21" in asked[-1]                                              # 두 번째부터는 열흘만 겹쳐 묻는다
    j = tg.card("7203.T")
    assert j["rows"] == [] and round(j["s"]["u"]) == 10 and j["cons"] == [["2026-12-31", 3300.0, 4000.0, 2500.0, 18]]
    assert tg.card("600519.SS")["s"]["avg"] == 1800 and tg.card("MC.PA")["s"]["n"] == 0


def test_the_average_is_compared_with_a_month_ago(con):
    fill(con)
    con.execute("INSERT INTO cons VALUES('jp','7203.T','2026-11-25','Toyota',3000,4000,2500,18)")
    con.execute("INSERT INTO cons VALUES('jp','7203.T','2026-12-20','Toyota',3290,4000,2500,18)")
    assert round(tg.crowd(con, DAY)[("jp", "7203.T")]["x30"]) == 10


def test_a_rate_limit_stops_quietly(con):
    class Lim(Exception):
        pass
    Lim.__name__ = "YFRateLimitError"

    def get(t):
        raise Lim("Too Many Requests. Rate limited. Try after a while.")
    got = tg.sync_avg(con, DAY, get=get, unis={"JP": {"1.T": ("a", "", 1, "")}}, paused=lambda: False, sleep=lambda s: None)
    assert got[0] == 0 and got[2].startswith(tg.LIMITED)


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_each_country_has_its_own_button(con, tmp_path):
    fill(con)
    con.commit()
    h = page.render(page.payload(datetime(2026, 12, 31, 9, tzinfo=tg.KST), own=set()))
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    js = "\n".join(re.findall(r"<script>(.*?)</script>", h, re.S)[1:])

    def run(m, act=""):
        (tmp_path / "t.js").write_text("""const E={},L={};const mk=()=>({innerHTML:'',textContent:'',hidden:true,addEventListener(){},scrollIntoView(){},querySelector(){return null}});
global.window=global;global.innerWidth=1200;global.location={hash:'#m=%s'};global.document={getElementById:i=>E[i]||(E[i]=mk()),addEventListener:(t,f)=>{L[t]=f}};E.data={textContent:%s};
global.fetch=()=>Promise.resolve({json:()=>Promise.resolve(%s)});
%s
%s;setTimeout(()=>console.log(JSON.stringify([E.seg.innerHTML,E.tbl.innerHTML,(E.cbody||{}).innerHTML||''])),20)""" % (m, json.dumps(data), json.dumps(tg.card("7203.T")), js, act), encoding="utf-8")
        r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr[-600:]
        assert "undefined" not in r.stdout and "NaN" not in r.stdout
        return json.loads(r.stdout)
    seg, tbl, _c = run("jp")
    assert all(n in seg for n in ("한국", "미국", "일본", "홍콩", "중국", "유럽 등")) and "Toyota" in tbl and "LVMH" not in tbl and "+10.0%" in tbl
    assert "텐센트" in run("hk")[1] and "Kweichow" in run("cn")[1]
    got = run("jp", "L.click({target:{id:'',closest:s=>s==='[data-id]'?{getAttribute:()=>'jp|7203.T'}:null}})")[2]
    assert "평균 목표가 · 18곳" in got and "3,300" in got and "무료로 주는 곳이 없어" in got
