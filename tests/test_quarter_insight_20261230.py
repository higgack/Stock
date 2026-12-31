"""분기실적분석 해석(성장 속도·이익의 질·한 줄 해석·업종 지도·새로 적은 말)과 볼린저 나라 단추·한국 수출 지역별 순서(사용자 2026-12-30)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from bot import bollinger_board as bb
from bot import quarter_report as qr
from bot import quarter_report_page as page
from tests.test_quarter_report_20261231 import ROW, x

node = pytest.mark.skipif(not shutil.which("node"), reason="node 없음")


def sig(**k):
    return set(qr.signals(x(**k)))


def test_speed_compares_this_growth_with_last_quarters_growth():
    assert "speed" in sig(rev=[150, 120, 100], was=[118, None]) and "slow" not in sig(rev=[150, 120, 100], was=[118, None])
    assert "slow" in sig(rev=[105, 120, 100], was=[80, None])                       # 아직 늘지만 +50% → +5%
    assert not {"speed", "slow"} & sig(rev=[150, 120, 100], was=[None, None])        # 재료가 없으면 말하지 않는다
    assert not {"speed", "slow"} & sig(rev=[112, 120, 100], was=[115, None])
    assert "slow" not in sig(rev=[700, 1000, 100], was=[100, None])                  # +900% → +600% 는 느려진 회사라 부르지 않는다


def test_profit_quality_signals():
    assert "lever" in sig(rev=[110, 105, 100], op=[13, 12, 10]) and "lever" not in sig(rev=[110, 105, 100], op=[11, 12, 10])
    assert "lever" not in sig(rev=[110, 105, 100], op=[20, 12, 10])                   # 영업이익 급증이 이미 말한다
    assert "hollow" in sig(rev=[110, 105, 100], op=[8, 12, 10]) and "hollow" not in sig(rev=[90, 105, 100], op=[8, 12, 10])
    cash = dict(rev=[100, 100, 100], ni=[10, 10, 10], ocf=[-20, 5, 8])
    assert "paper" in sig(**cash, ind="반도체") and "paper" not in sig(**cash, ind="기타금융") and "paper" not in sig(**{**cash, "ocf": [-20, 5, -8]}, ind="반도체")
    assert "paper" not in sig(**{**cash, "ocf": [-20, 5, None]}, ind="반도체")          # 1년 전을 모르면 '그때는 안 그랬다'고 말하지 않는다


def test_record_needs_two_years_and_a_new_high():
    def vals(n, last):
        out, e = {}, "2026-09-30"
        for i in range(n):
            end = qr.back(e, i)
            start = (qr._d(qr.back(end, 1)) + qr.timedelta(days=1)).isoformat()
            out[(start, end)] = float(last if i == 0 else 100 - i)
        return {"rev": out}
    assert qr.row(vals(10, 120), "2026-09-30")["high"] == [10, 0]
    assert qr.row(vals(10, 90), "2026-09-30")["high"] == [0, 0] and qr.row(vals(6, 120), "2026-09-30")["high"] == [0, 0]
    r = qr.row(vals(10, 120), "2026-09-30")
    assert r["rev"] == [120, 99, 96] and r["was"][0] == 95                            # 직전 분기의 1년 전


@pytest.mark.parametrize("k,want", [
    (dict(rev=[150, 120, 100], op=[30, 20, -5]), "매출이 1년 전보다 50% 늘고 영업이익은 흑자로 돌아섰습니다."),
    (dict(rev=[80, 90, 100], op=[12, 9, 10]), "매출이 1년 전보다 20% 줄었지만 영업이익은 20% 늘었습니다."),
    (dict(rev=[80, 90, 100], op=[2, 9, 10]), "매출이 1년 전보다 20% 줄고 영업이익도 80% 줄었습니다."),
    (dict(rev=[900, 90, 100], op=[-5, -1, -9]), "매출이 1년 전보다 9배로 늘고 영업적자는 줄었습니다."),
    (dict(rev=[101, 90, 100], op=[10, 9, 10]), "매출과 영업이익 모두 1년 전과 비슷합니다."),
    (dict(rev=[-20, 90, 100], op=[-5, 9, 10]), "영업이익은 적자로 돌아섰습니다."),
    (dict(op=[1, 1, -1]), "영업이익은 흑자로 돌아섰습니다."), (dict(), "")])
def test_the_sentence_matches_the_numbers(k, want):
    y = x(**k)
    assert qr.say(y, qr.signals(y)) == want


def test_the_sentence_adds_at_most_two_reasons():
    y = x(rev=[150, 120, 100], op=[5, 20, 10], was=[118, None], inv=[50, 30, 30], fin=[50, 30, 30], util=[60, 80, None])
    s = qr.say(y, qr.signals(y))
    assert s.count(".") == 3 and "더 팔고도" in s and "완제품" in s and "None" not in s


def test_themes_come_from_new_sentences():
    n = {t for t, _rx in qr.THEMES}
    got = {qr.THEMES[i][0] for i in qr.themes([("신사업", "a", "유리기판 신규 사업과 AI 데이터센터용 변압기를 준비"), ("증설", "b", "베트남 법인 라인 증설")])}
    assert got == {"유리기판", "AI 데이터센터", "전력기기", "동남아·인도 진출"} and got <= n and qr.themes([]) == []


def test_names_already_translated_are_used(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_QREP_DB", str(tmp_path / "q.db"))
    import bot.chart_translate as ct
    import bot.earn_results as er
    monkeypatch.setattr(ct, "translate_names_kr", lambda pairs, cache_only=False: {"0700.HK": "텐센트"} if cache_only else 1 / 0)
    monkeypatch.setattr(er, "asia_names", lambda: {})
    con = qr.connect()
    for t, n in (("0700.HK", "TENCENT"), ("0001.HK", "CKH")):
        con.execute("INSERT INTO co(id, mk, tk, name, e) VALUES(?,'HK',?,?,'2026-09-30')", (f"HK:{t}", t, n))
        con.execute("INSERT INTO val VALUES(?,'rev','2026-07-01','2026-09-30',5)", (f"HK:{t}",))
    assert {(a["name"], a["org"]) for a in qr.rows(con, "HK")} == {("텐센트", "TENCENT"), ("CKH", "")}
    con.close()


@pytest.mark.parametrize("t,no", [("CMOS 이미지센서 신제품", "위탁개발생산(CDMO)"), ("Business Process 개선", "에너지저장장치"), ("오픈소스 플랫폼을 해외 고객에 제공", "식품 수출"), ("김해 공장 증설로 수출 확대", "식품 수출"),
                                  ("선박 인도 후 생산 재개", "동남아·인도 진출"), ("고객사에 인도하고 신규 라인 가동", "동남아·인도 진출"), ("CUSTOM 제품", "스테이블코인·디지털자산")])
def test_themes_do_not_match_inside_other_words(t, no):
    assert no not in {qr.THEMES[i][0] for i in qr.themes([("a", "b", t)])}


@pytest.mark.parametrize("t,yes", [("CDMO 수주", "위탁개발생산(CDMO)"), ("ESS용 배터리", "에너지저장장치"), ("북미 ESS 공장", "에너지저장장치"), ("조미김 수출 확대", "식품 수출"), ("인도 첸나이 공장 신축", "동남아·인도 진출"), ("인도에 생산법인 설립", "동남아·인도 진출"), ("인도네시아 라인", "동남아·인도 진출")])
def test_themes_still_match_the_real_thing(t, yes):
    assert yes in {qr.THEMES[i][0] for i in qr.themes([("a", "b", t)])}


def test_total_stock_is_not_called_finished_goods():
    y = x(rev=[100, 100, 98], op=[10, 10, 10], inv=[80, 50, None])
    s = qr.say(y, qr.signals(y))
    assert "재고가 매출보다 빨리" in s and "완제품" not in s
    y = x(rev=[100, 100, 98], op=[10, 10, 10], inv=[80, 100, None], util=[80, 70, None])
    s = qr.say(y, qr.signals(y))
    assert s.count("가동률") == 1 and "완제품" not in s and "재고가 줄었습니다" in s


def test_hong_kong_banks_are_known_as_banks(monkeypatch):
    from bot import world_sectors as ws
    monkeypatch.setattr(ws, "stored_dates", lambda m: ["2026-12-30"])
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: {"rows": [["HKEX:5", "HSBC", "Finance", "Major Banks", 1, 1, 1, 1, 1, 0]], "labels": {"ind": {"Major Banks": "주요 은행"}, "sec": {}}})
    assert qr._hk_ind() == {"0005.HK": "Major Banks"} and qr._ko("HK")["Major Banks"] == "주요 은행"


def _run(tmp_path, rows, js=""):
    h = page.render({"at": "", "runs": [], "n": {}})
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    net = {"m=KR": {"ok": True, "at": "1", "k": list(qr.KEYS), "r": [[a[k] for k in qr.KEYS] for a in rows]}}
    (tmp_path / "t.js").write_text("""const els={},L={};function el(s){return els[s]||(els[s]={innerHTML:'',value:'',textContent:'',addEventListener(t,f){this[t]=f}})}
el('data').textContent=%s;global.location={hash:''};global.document={getElementById:el,querySelector:el,addEventListener(t,f){L[t]=f}};global.setInterval=()=>0;
const net=%s;global.fetch=u=>Promise.resolve({json:()=>Promise.resolve(net[u.split('?')[1]]||{ok:false,why:'x'})});
%s
function tap(a,v){const at={};at[a]=v;L.click({target:{closest:s=>s==='a'?null:({hasAttribute:n=>n in at,getAttribute:n=>at[n]})}})}
const wait=()=>new Promise(r=>setTimeout(r,5));
(async()=>{await wait();%s;await wait();console.log(JSON.stringify(Object.fromEntries(Object.entries(els).map(([k,v])=>[k,v.innerHTML]))))})()""" % (json.dumps(data), json.dumps(net), page.JS, js), encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-800:]
    assert "undefined" not in r.stdout and "NaN" not in r.stdout
    return json.loads(r.stdout)


def _many():
    out = []
    for i in range(48):
        k = i // 6
        out.append({**ROW, "tk": f"{i:06d}", "name": f"회사{i}", "ind": f"업종{k}", "cap": 1e12 - i, "rev": [100 + k * 5 + i % 3, 100, 100], "op": [10 + k - 3, 10, 10], "was": [100, 10], "inv": [50, 40, 40],
                    "sig": ["sales", "margin", "cash"] if k == 7 else ["hollow", "slow"] if k == 0 else [], "say": f"문장{i}", "th": [3] if i < 4 else [], "filed": "2020-01-01"})
    return out


@node
def test_the_summary_names_the_strongest_and_weakest(tmp_path):
    o = _run(tmp_path, _many())
    s = o["#sum"]
    assert re.search(r"매출이 가장 많이 는 업종은 .*업종7.*가장 약한 업종은 .*업종0", s)
    assert "서로 다른 세 가지 이상에서 좋은 신호만 나온 회사 <b>6곳</b>" in s and 'data-i="000042"' in s and "서로 다른 두 가지 이상에서 나쁜 신호가 나온 회사 <b>6곳</b>" in s
    assert "영업이익이 는 회사는 <b>50%</b>" in s and "좋아진 쪽" in o["#sig"] and "나빠진 쪽" in o["#sig"]
    assert _run(tmp_path, _many()[:3])["#sum"] == ""                                  # 몇 곳뿐이면 '전체가 이렇다'고 말하지 않는다


@node
def test_sentences_map_peers_themes_and_dates(tmp_path):
    r = _many()
    assert "문장7" in _run(tmp_path, r, "tap('data-t','say')")["#tbl"]
    m = _run(tmp_path, r, "tap('data-t','ind')")["#tbl"]
    assert m.count("<circle") == 8 and "더 팔고 더 남김" in m and 'data-g="업종7"' in m
    d = _run(tmp_path, r, "tap('data-i','000042')")["#det"]
    assert "문장42" in d and "같은 업종과 견주면" in d and re.search(r"6곳 중 \d번째", d)
    t = _run(tmp_path, r, "tap('data-t','txt')")["#tbl"]
    assert "유리기판 4곳" in t and _run(tmp_path, r, "tap('data-t','txt');tap('data-th','3')")["#tbl"].count("data-i=") == 4
    assert re.search(r"1\.[345]달", _run(tmp_path, r, "tap('data-t','inv')")["#tbl"])
    assert "보고서 낸 날" in _run(tmp_path, r)["#ctl"] and "조건에 맞는 회사가 없습니다" in _run(tmp_path, r, "F.day='7';draw()")["#tbl"]


# ── 볼린저: 나라를 눌러 하나씩 ──
def _bb():
    d = {m: {"market": m, "phase": "강세 연장", "asof": "2026-12-30", "count": 17, "scanned": 350, "pct": 4.9, "new": 6, "avg5": 15.2, "chart": [{"date": "2026-12-30", "count": 17, "avg5": 15.2}], "rows": [], "rows_reason": "표 없음"} for m in bb.MARKETS}
    return {**d, "HK": bb._empty("HK", "목록을 받지 못했습니다")}


def test_bollinger_shows_one_land_at_a_time():
    h = bb.render_page(_bb())
    assert h.count("class='js-bb-p'") == h.count("class='bb-b'") == 7 and h.count("<a href='#") == 6
    assert "목록을 받지 못했습니다" in h.split("bb-bar'>")[0]                          # 못 받은 나라도 사유와 함께 남는다
    assert h.index("bbChart('bbc-KR'") < h.index("querySelectorAll('.js-bb-p')")       # 그린 뒤에 숨긴다
    css = "".join(re.findall(r"<style>(.*?)</style>", h, re.S))
    assert all(re.search(rf"\.{c}\b", css) for c in set(re.findall(r"class='(bb-[a-z]+)'", h)))


@node
def test_bollinger_tab_script(tmp_path):
    (tmp_path / "t.js").write_text("""const mk=(m)=>({s:{},style:{},c:false,getAttribute:()=>m,classList:{toggle(n,v){this.on=v}},addEventListener(t,f){this.f=f},querySelector:()=>null});
const b=['KR','US'].map(mk),p=['KR','US'].map(mk);global.document={querySelectorAll:s=>s==='.bb-b'?b:p,querySelector:()=>null};let H;global.window={addEventListener(t,f){H=f}};global.location={hash:''};global.history={replaceState(a,x,u){this.u=u}};
%s
const st=()=>p.map(x=>x.style.display).join('|');const o=[st()];b[1].f();o.push(st(),history.u);location.hash='#KR';H();o.push(st());location.hash='#ZZ';H();o.push(st());console.log(JSON.stringify(o))""" % bb._BB_TAB_JS, encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, timeout=20)
    assert json.loads(r.stdout) == ["|none", "none|", "#US", "|none", "|none"], r.stderr


# ── 한국 수출: 나라별과 지역별의 단추 순서 ──
def test_region_and_country_toggles_share_one_order():
    from trade import export_flow_page as ep
    a, b = (re.search(rf"seg\('{k}',(\[\['m'.*?\]\])", ep.JS)[1] for k in ("cterm", "rterm"))
    assert a == b and "cterm:'m'" in ep.JS and "rterm:'m'" in ep.JS and "d.ym.slice(5)" in a      # 달 이름은 가장 최근 자료에서 온다


def test_breadth_country_links_are_readable():
    from bot import breadth_strategy as bs
    h = bs.render_page({})
    css = "".join(re.findall(r"<style>(.*?)</style>", h, re.S))
    assert re.search(r"\.bs-ov a\{color:var\(--fg\)", css)


# ── 국가별 보드: 종목 구성이 달라진 날끼리는 거래대금을 견주지 않는다 ──
def test_trading_value_is_compared_only_within_the_same_universe(monkeypatch):
    from bot import world_sectors as ws
    ds = [f"2026-12-{i:02d}" for i in range(1, 22)]
    monkeypatch.setattr(ws, "prev_sessions", lambda m, d, n: ds[:20])
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: None)
    old = {d: {"mkt": {}, "uv": 1} for d in ds[:20]}
    assert ws.base_aggs("US", ds[20], {**old, ds[20]: {"mkt": {}, "uv": 2}}) is None
    assert len(ws.base_aggs("US", ds[20], {**old, ds[20]: {"mkt": {}, "uv": 1}})) == 20
    assert len(ws.base_aggs("JP", ds[20], {d: {"mkt": {}} for d in ds})) == 20
    monkeypatch.setattr(ws, "load_snapshot", lambda m, d: {"rows": [["NYSE:TSM"]]})
    assert ws._uni_ver("US", "2026-12-30", {}) == 2 and ws._uni_ver("US", "2026-12-01", {}) == 1


def test_names_of_this_weeks_newcomers_are_asked(monkeypatch):
    from datetime import date, datetime

    from bot import world_sector_pages as wp
    asked = []
    monkeypatch.setattr(wp.ws, "MARKETS", ("HK",))
    monkeypatch.setattr(wp.ws, "latest_monday", lambda m: date(2026, 12, 28))
    monkeypatch.setattr(wp, "_hold_names", lambda m: {})
    monkeypatch.setattr(wp, "_week_payload", lambda m, mm, now, memo, hn: ({"need": [("9988.HK", "ALIBABA")] if mm.day == 28 else [("0001.HK", "CKH")], "cols": [{"status": "none"}]}, {}))
    monkeypatch.setattr(wp, "_ko_warm", asked.extend)
    wp.map_payloads(datetime(2026, 12, 31))
    assert asked == [("9988.HK", "ALIBABA"), ("0001.HK", "CKH")]


def test_two_name_jobs_do_not_erase_each_other(monkeypatch, tmp_path):
    from bot import chart_translate as ct
    from bot import screener
    monkeypatch.setattr(ct, "_NAME_KR_CACHE", tmp_path / "names_kr.json")
    monkeypatch.setattr(ct, "_MISS_CACHE", tmp_path / "miss.json")
    monkeypatch.setattr(ct, "_effective_key", lambda: "k")
    monkeypatch.setattr(ct, "_log_usage", lambda *a: None)

    def ask(*a, **k):
        ct._save_name_kr({"1111.TW": "먼저 저장한 이름"})                    # 답을 기다리는 사이 다른 작업이 저장했다
        return "1. 텐센트", 1, 1
    monkeypatch.setattr(screener, "_call_pro", ask)
    assert ct.translate_names_kr([("0700.HK", "TENCENT")]) == {"0700.HK": "텐센트"}
    assert ct._load_name_kr() == {"1111.TW": "먼저 저장한 이름", "0700.HK": "텐센트"}


def test_a_code_of_a_similar_company_is_dropped():
    from bot import supply_chain_tracker as sc
    us = {"GM": "General Motors Company Common Stock", "GE": "GE Aerospace Common Stock", "AEIS": "Advanced Energy Industries, Inc.", "MU": "Micron Technology, Inc."}
    ev = [{"stocks": [{"name": n, "code": c} for n, c in (("General Motors", "GM"), ("General Dynamics", "GM"), ("Advanced Micro Devices", "AEIS"), ("Micron", "MU"))]}]
    assert sc.check_stocks(ev, None, us) == 2 and [x["code"] for x in ev[0]["stocks"]] == ["GM", "", "", "MU"]


def test_a_refused_request_keeps_what_was_received_and_starts_over(tmp_path, monkeypatch):
    from datetime import datetime
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    now = datetime(2026, 12, 31, 20, 40, tzinfo=qr.KST)
    n, urls = [0], []

    def get(url):
        urls.append(url)
        n[0] += 1
        if n[0] == 3:
            raise ConnectionError("429")
        return {"data": [{"cik": 1, "start": "2026-07-01", "end": "2026-09-30", "val": 10, "accn": "1-2-3"}]} if url.endswith("CY2026Q3.json") else {}
    con, uni = qr.connect(), {"AAA": ("Acme", "Machinery", 5e9, "2026-12-30")}
    say = qr.sync_us(con, now=now, get=get, uni=uni, cik={"AAA": "1"})
    assert "거절" in say and not qr.meta(con, "us_from")                        # 점검이 '거절' 을 보고 알린다
    n[0], urls[:] = 99, []
    qr.sync_us(con, now=now, get=get, uni=uni, cik={"AAA": "1"})
    assert qr.meta(con, "us_from") and any("CY2024.json" in u for u in urls), "2024년 4분기는 한 해 값에서 나온다"
    urls.clear()
    qr.sync_us(con, now=now, get=get, uni=uni, cik={"AAA": "1"})
    assert not any("CY2024" in u for u in urls)
    con.close()


def test_a_failed_cash_flow_question_is_not_counted_as_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(qr, "db_path", lambda: tmp_path / "q.db")
    con = qr.connect()
    for i in range(8):
        con.execute("INSERT INTO co VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"US:A{i}", "US", f"A{i}", "", "", "", 9 - i, "", "2026-09-30", "", "", "USD", "", "", 0))
    asked = []

    def get(url):
        asked.append(url)
        raise ConnectionError("429")
    qr.cash_us(con, {f"US:A{i}": i + 1 for i in range(8)}, get=get)
    assert len(asked) == 5 and not con.execute("SELECT 1 FROM kv WHERE k LIKE 'cash:%'").fetchall()
    con.close()


def test_no_minus_zero_percent():
    assert [qr._pct0(v) for v in (-0.2, 0.4, -12.6, 26)] == ["0%", "0%", "-13%", "+26%"]


def test_the_quarter_before_is_shown_everywhere(tmp_path):
    """사용자 2026-12-31 — 영업이익·순이익·업종·신호에도 직전 분기 비교."""
    r = []
    for k in range(6):
        for i in range(4):
            r.append({**ROW, "tk": f"{k}{i:05d}", "name": f"회사{k}{i}", "ind": f"업종{k}", "filed": "", "rev": [100 + k, 80, 100], "op": [30 + k, 20, -5], "ni": [12, 10, 6]})
    n = _run(tmp_path, r, "F.t='num';F.sort='oq';draw()")["#tbl"]
    row = re.search(r'<tr class="pick" data-i="500000">.*?</tr>', n)[0]
    c = [re.sub("<.*?>", "", x) for x in re.findall(r"<td[^>]*>(.*?)</td>", row)][1:]
    assert c[3:10] == ["35", "흑자전환", "+75.0%", "33.3%", "+38.3%p", "+8.3%p", "12"] and c[10:12] == ["+100.0%", "+20.0%"], c
    assert n.index("회사50") < n.index("회사00"), "직전 대비로 줄 세운다"
    a = _run(tmp_path, r, "F.t='all';draw()")["#tbl"]
    assert "+31.3%" in a and "+75.0%" in a and "보고서 낸 날" not in a, "낸 날을 모르는 나라에서는 빈 칸을 만들지 않는다"
    for vs, first in (("", "1년 전과 같음"), ("q", "직전 분기와 같음")):
        g = _run(tmp_path, r, f"F.t='ind';F.vs='{vs}';draw()")["#tbl"]
        row = re.search(r'<tr class="pick" data-g="업종5">.*?</tr>', g)[0]
        c = [re.sub("<.*?>", "", x) for x in re.findall(r"<td>(.*?)</td>", row)]
        assert first in g and c == ["업종5", "4", "+5.0%", "+31.3%", "+5.0%", "+31.3%", "흑자전환", "+75.0%", "100%", "100%", "+38.3%p", "+8.3%p", "+4.2%", "+12.0%", "-3.0%"], c
