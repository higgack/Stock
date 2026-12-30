"""🏭 산업분석(석유화학) — 단가 수집, 마진 계산, 이익률, 조사 날짜, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import chain_map as cm
from bot import chain_page as cp
from bot import industry as ind
from bot import industry_page as page
from bot.industry_catalog import SOON, Price, industries, price_codes
from trade import export_flow as ef
from trade import unit_price as up

WED = datetime(2026, 12, 30, 7, 45, tzinfo=cm.KST)
SAT = datetime(2026, 12, 26, 7, 45, tzinfo=cm.KST)
PAD = " 본문을 채우는 문장입니다." * 40
Y = next(y for y in industries() if y.key == "petro")


@pytest.fixture
def petro(tmp_path, monkeypatch):
    monkeypatch.setattr(ind.IndustryChain, "db_path", lambda s: tmp_path / (s.T.key + ".db"))
    monkeypatch.setattr(ind.IndustryChain, "num_path", lambda s: tmp_path / "num.db")
    monkeypatch.setattr(ind.IndustryChain, "taiwan", lambda s: {})
    monkeypatch.setattr(cm, "_trade", lambda: (None, None))
    monkeypatch.setattr(ind, "ALL", {"petro": ind.ALL["petro"]})
    return ind.ALL["petro"]


def feed(prices: dict) -> dict:
    """{품목: [최근 달까지의 톤당 달러]} → 읽는 쪽과 같은 모양."""
    ms = ind._months(ind.FIRST, "2026-11")
    return {c: {m: (int(p * 5000), 5_000_000) for m, p in zip(ms[-len(v):], v, strict=True) if p} for c, v in prices.items()}


# ── 목록 ─────────────────────────────────────────────────────────────
def test_every_industry_list_is_complete():
    from trade.hs_names import load_hs_names
    names = load_hs_names()
    assert all(any(n.startswith(c) for n in names) for _s, c in price_codes()) and len(price_codes()) == len(set(price_codes()))
    for y in industries():
        t = y.topic
        parts, cos = {p.key for p in t.parts}, {c.tk: c for c in t.cos}
        assert len(cos) == len(t.cos) and {p for c in t.cos for p in c.parts} == parts == {k for _n, ks in y.bands for k in ks.split()}
        assert len({cm.cid(c) for c in t.claims}) == len(t.claims)
        for c in t.claims:
            assert c.part in cos[c.tk].parts and c.stage in ("sales", "order", "test", "plan") and c.url.startswith("https://") and re.fullmatch(r"20\d\d-\d\d", c.ym) and c.text.endswith("."), c
        assert {p.tk for p in y.plants if p.tk} <= set(cos) and set(y.says) == {"sales", "order", "test"} and set(y.labels) == {"sales", "order", "test", "plan", ""}
        if y.margin:
            assert {p.part for p in y.margin.items} <= parts and len({p.key for p in y.margin.items}) == len(y.margin.items)
        assert {p.part for p in y.exports} <= parts and len({p.key for p in y.exports}) == len(y.exports) and bool(y.margin or y.exports) != bool(y.no_export) and not {p.key for p in y.exports} & {p.key for p in (y.margin.items if y.margin else ())} and (not y.net or bool(y.no_export))
        assert all(len({c.startswith('<') for c in p.codes}) == 1 for p in y.exports)              # 한 줄에 수출과 수입을 섞지 않는다
        assert t.emoji + ' ' + t.title not in SOON


# ── 단가 ─────────────────────────────────────────────────────────────
def test_unit_price_reads_the_import_side_and_checks_its_total(tmp_path, monkeypatch):
    p, asked = tmp_path / "e.db", []
    con = up.connect(p)
    with con:
        con.execute("INSERT INTO meta VALUES('latest', '2026-11')")
    con.close()

    def call(kind, q, *, path=None):
        a = q["strtYymm"]
        asked.append((q["hsSgn"], a))
        ym = f"{a[:4]}.{a[4:]}"
        rows = [{"year": ym, "hsCode": q["hsSgn"], "impDlr": "800,000", "impWgt": "1,000,000", "expDlr": "5", "expWgt": "1"}, {"year": ym, "hsCode": q["hsSgn"], "impDlr": "200,000", "impWgt": "1,000,000", "expDlr": "5", "expWgt": "1"}]
        return rows + [{"year": "총계", "impDlr": "1000000" if q["hsSgn"] != "2901210000" else "9", "expDlr": "10"}]
    monkeypatch.setattr(ef, "call", call)
    codes = [("imp", "2710124000"), ("exp", "3901200000")]
    assert up.sync(codes, path=p, out=lambda s: None) == 0
    got = up.read(codes, path=p)
    assert got[codes[0]]["2026-01"] == (1_000_000, 2_000_000) and got[codes[1]]["2026-01"] == (10, 2) and asked[0][1] == "201501"
    n = len(asked)
    assert up.sync(codes, path=p, out=lambda s: None) == 0 and len(asked) == n      # 같은 달은 다시 받지 않는다
    assert up.sync([("imp", "2901210000")], path=p, out=lambda s: None) == 1        # 수입 합이 총계와 다르면 싣지 않는다
    assert up.read([("imp", "2901210000")], path=p) == {("imp", "2901210000"): {}}
    con = up.connect(p)
    with con:
        con.execute("UPDATE meta SET v='2026-12' WHERE k='latest'")
        con.execute("INSERT OR REPLACE INTO price VALUES('imp','2710124000','2026-12',1,1)")
    con.close()
    asked.clear()
    up.sync(codes[:1], path=p, out=lambda s: None)
    assert [a for _h, a in asked] == ["202601"]                                     # 새 달이면 최근 열두 달만
    assert up.read(codes, path=tmp_path / "none.db") == {}


def test_a_blocked_product_does_not_stop_the_rest(tmp_path, monkeypatch):
    p = tmp_path / "e.db"
    assert up.sync([("exp", "3901200000")], path=p, out=lambda s: None) == 1        # 최신 달을 모르면 받지 않는다
    con = up.connect(p)
    with con:
        con.execute("INSERT INTO meta VALUES('latest', '2026-11')")
    con.close()
    seen = []

    def pull(side, hs, ym, *, path=None):
        seen.append(hs)
        if hs == "1":
            raise ValueError("막힘")
    monkeypatch.setattr(up, "pull", pull)
    assert up.sync([("exp", "1"), ("exp", "2")], path=p, out=lambda s: None) == 1 and seen == ["1", "2"]


# ── 마진 ─────────────────────────────────────────────────────────────
def test_margin_is_the_product_minus_the_feedstock_of_the_same_month():
    mg, n = Y.margin, 48
    base = [500.0] * (n - 13) + [600.0] + [610.0] * 11 + [800.0]
    d = ind.margins(mg, feed({mg.code: base, ("exp", "2901210000"): [900.0] * (n - 13) + [1000.0] + [1050.0] * 11 + [1100.0], ("exp", "3901300000"): [1500.0] * n}))
    r = {x["k"]: x for x in d["rows"]}
    assert d["ym"] == "2026-11" and len(d["ms"]) == len(d["b"]) == len(r["c2"]["v"]) == 143
    c2 = r["c2"]
    assert (c2["now"], c2["sp"], c2["sp0"], c2["m"], c2["y"]) == (1100, 300, 400, 4.8, 10.0)
    assert c2["pos"] == 0 and c2["avg"] == round((400 * (n - 12) + 440 * 11 + 300) / n) and r["eva"]["sp"] == 700
    assert r["hd"]["sp"] is None and r["hd"]["pos"] is None                          # 받지 못한 제품은 비워 둔다
    top = ind.margins(mg, feed({mg.code: [500.0] * 40, ("exp", "2901210000"): [600.0 + i for i in range(40)]}))
    assert next(x for x in top["rows"] if x["k"] == "c2")["pos"] == 100


def test_a_month_with_little_trade_is_left_blank():
    mg = Y.margin
    got = feed({mg.code: [500.0] * 40, ("exp", "2901210000"): [900.0] * 40})
    got[("exp", "2901210000")]["2026-11"] = (400_000, 400_000)                       # 400톤 — 값이 몇 건에 흔들린다
    c2 = next(x for x in ind.margins(mg, {**got, ("exp", "3901200000"): feed({1: [900.0] * 40})[1]})["rows"] if x["k"] == "c2")
    assert c2["now"] is None and c2["sp"] is None and c2["pos"] is None and c2["v"][-2] == 900
    assert ind.margins(mg, {}) is None and ind.margins(mg, feed({mg.code: [500.0]})) is None
    old = feed({mg.code: [500.0] * 40, ("exp", "2901210000"): [900.0] * 40})
    old[mg.code]["2026-11"] = (100, 100)
    assert ind.margins(mg, old)["ym"] == "2026-10"                                   # 원료가 아직 없는 달은 기준으로 삼지 않는다


def test_codes_of_one_product_are_added_before_dividing():
    got = {("a"): {"2026-11": (1_000_000, 1_000_000)}, ("b"): {"2026-11": (9_000_000, 3_000_000)}}
    assert ind._unit([got["a"], got["b"]], ["2026-11"]) == [2500]


def test_the_sentence_never_calls_a_fall_a_gain():
    row = lambda n, sp, sp0, avg=500: {"n": n, "sp": sp, "sp0": sp0, "avg": avg}      # noqa: E731
    assert "모으는 중" in ind.verdict("나프타", [row("가", 1, 1)] * 4)
    s = ind.verdict("나프타", [row("가", 600, 300), row("나", 400, 700), row("다", 400, 400), row("라", 400, 400), row("마", 600, 600)])
    assert s.startswith("5개 제품 가운데 3개") and "가(+300달러)" in s and "나(-300달러)" in s
    s = ind.verdict("나프타", [row(x, 400, 500 + i) for i, x in enumerate("가나다라마")])
    assert "넓어진 제품이 없고" in s and "마(-104달러)" in s
    s = ind.verdict("나프타", [row(x, 500, 400 - i) for i, x in enumerate("가나다라마")])
    assert "마(+104달러)입니다" in s and "좁아진" not in s


# ── 회사 숫자 ─────────────────────────────────────────────────────────
def test_operating_margin_is_kept_beside_revenue(petro, monkeypatch):
    q = {"051910.KS": (("26.3Q", 100.0, -5.0, "KRW", "DART"), ("25.3Q", 80.0, 4.0, "KRW", "DART")), "DOW": (("2026-09", 50.0, 10.0, "USD", "Yahoo"), None)}
    monkeypatch.setattr(ind, "quarters", lambda t: q[t])
    assert petro.numbers("051910.KS") == ("26.3Q", 100.0, "KRW", 25.0, "DART") and petro.numbers("DOW")[3] is None
    c = {x["t"]: x for x in petro.payload(SAT)["cos"]}
    assert c["051910.KS"]["op"] == ["26.3Q", -5.0, -5.0, 5.0] and c["DOW"]["op"] == ["2026-09", 10.0, 20.0, None] and c["LYB"]["op"] is None
    q["051910.KS"] = (("26.4Q", 100.0, None, "KRW", "DART"), None)
    petro.numbers("051910.KS")
    assert next(x for x in petro.payload(SAT)["cos"] if x["t"] == "051910.KS")["op"] is None      # 앞 분기 이익률이 새 매출 옆에 남지 않는다


def test_quarters_pair_the_same_quarter_a_year_apart(monkeypatch):
    import bot.dart_client as dc
    import bot.dart_quarterly as dq
    rows = [{"year": 2025, "quarter": 3, "label": "25.3Q", "financials": {"매출": 80, "영업이익": 4}}, {"year": 2025, "quarter": 4, "label": "25.4Q", "financials": {"매출": 90, "영업이익": 5}}, {"year": 2026, "quarter": 3, "label": "26.3Q", "financials": {"매출": 100, "영업이익": 0}}]
    monkeypatch.setattr(dc, "get_dart", lambda: object())
    monkeypatch.setattr(dc, "dart_ready", lambda d: True)
    monkeypatch.setattr(dq, "get_quarterly_series", lambda d, t, n: rows)
    a, b = ind.quarters("051910.KS")
    assert a == ("26.3Q", 100.0, 0.0, "KRW", "DART") and b == ("25.3Q", 80.0, 4.0, "KRW", "DART")
    rows.pop(0)
    assert ind.quarters("051910.KS")[1] is None
    rows.clear()
    with pytest.raises(LookupError):
        ind.quarters("051910.KS")


def test_the_pulse_needs_enough_companies_and_both_years():
    co = lambda y, a, b: {"num": ["", 1, "", y, ""], "op": [None, 0, a, b]}           # noqa: E731
    p = ind.pulse({"cos": [co(1.0, -2.0, 3.0), co(2.0, 1.0, 2.0), co(3.0, 5.0, None), co(4.0, 4.0, -1.0), co(5.0, 6.0, 7.0), {"num": None, "op": None}]})
    assert p == {"n": 6, "when": "", "rev": 3.0, "op": None, "op0": None, "m": 4, "red": 1, "red0": 1}
    assert ind.pulse({"cos": [co(1.0, float(i), 10.0) for i in range(5)]})["op"] == 2.0


# ── 조사 ─────────────────────────────────────────────────────────────
def test_the_stage_follows_this_industry_words(petro):
    g = petro.grade
    assert g("대산 공장 가동을 중단했다고 밝혔다", "sales") == "sales" and g("이사회에서 통합안을 의결했다", "sales") == "order"
    assert g("감축 방안을 협의하고 있다", "order") == "test" and g("2028년에 짓겠다고 밝혔다", "sales") == "plan" and g("영업이익 100억원", "plan") == "plan"
    p = petro.scan_prompt([], "2026-12-30")
    assert "분기 실적으로 나왔다" in p and "시제품" not in p and "sales=매출이 이미 난다" in cm.Chain(Y.topic).scan_prompt([], "2026-12-30")


def test_financials_are_compared_by_net_income(tmp_path, monkeypatch):
    import bot.dart_client as dc
    import bot.dart_quarterly as dq
    monkeypatch.setattr(dc, "get_dart", lambda: object())
    monkeypatch.setattr(dc, "dart_ready", lambda d: True)
    q = lambda y, own, tot: {"year": y, "quarter": 3, "label": f"{y % 100}.3Q", "financials": {"매출": 9e12, "영업이익": 1e12, "당기순이익": tot} | ({} if own is None else {"지배주주순이익": own})}      # noqa: E731
    monkeypatch.setattr(dq, "get_quarterly_series", lambda d, t, n: [q(2025, 100.0, 120.0), q(2026, 150.0, 180.0)])
    assert [r[1] for r in ind.nets("105560.KS")] == [150.0, 100.0] and ind.nets("105560.KS")[0][2] is None
    monkeypatch.setattr(dq, "get_quarterly_series", lambda d, t, n: [q(2025, None, 120.0), q(2026, 150.0, 180.0)])
    assert [r[1] for r in ind.nets("105560.KS")] == [180.0, 120.0]                    # 한쪽에 지배주주 몫이 없으면 둘 다 총액으로
    fin = ind.ALL["fin"]
    monkeypatch.setattr(fin, "db_path", lambda: tmp_path / "fin.db")
    assert fin.numbers("105560.KS")[1:4] == (180.0, "KRW", 50.0)
    h = page.render_one(fin, fin.payload(SAT), None, None)
    assert '"net":1' in h.replace(" ", "") and '"op":0' in h.replace(" ", "") and "순이익 전년비로 견줍니다" in h and "영업이익률은 회사 전체" not in h and fin.Y.no_export in h
    hub = page.render_hub([(fin, fin.payload(SAT), None, None)])
    assert "<small>순이익</small>" in hub


def test_the_industries_are_split_over_tuesday_to_sunday(tmp_path, monkeypatch):
    days = [ind.scan_day(c) for c in ind.ALL.values()]
    assert sorted(days) == [d for d in range(1, 7) for _ in range(4)] and set(ind.ORDER) == set(ind.ALL)      # 화~일 넷씩, 월요일은 비운다
    assert [k for k in ind.ORDER if ind.scan_day(ind.ALL[k]) == 1] == ["semi", "chip", "cell", "power"] and ind.scan_day(ind.ALL["agri"]) == 6
    assert max(days.count(x) for x in ind.SCAN_DAYS) <= ind.MAX_RUN
    ran = []
    for k, c in ind.ALL.items():
        monkeypatch.setattr(c, "db_path", lambda k=k: tmp_path / f"{k}.db")

        def go(*, now, c=c, **_k):
            ran.append(c.Y.key)
            con = c.connect()
            cm._meta(con, "at", now.isoformat())
            con.close()
        monkeypatch.setattr(c, "sync", go)
    monkeypatch.setattr(ind, "fill", lambda **k: 0)                                    # 매출 채우기는 따로 잰다
    kw = {"out": lambda s: None, "items": []}
    sun = SAT + timedelta(days=1)
    assert ind.sync(now=sun, **kw) == ind.MAX_RUN < len(ind.ALL)                      # 처음엔 모두 밀려 있어도 상한까지만
    assert set(ran[:4]) == {"wear", "logi", "env", "agri"}      # 일요일 몫이 먼저, 밀린 것은 그다음
    for i in range(1, 8):
        ind.sync(now=sun + timedelta(days=i), **kw)
    assert set(ran) == set(ind.ALL)                                                 # 한 주 안에 다 돈다
    ran.clear()
    ind.sync(now=WED, **kw)
    assert set(ran) == {k for k, c in ind.ALL.items() if ind.scan_day(c) == 2}
    from pathlib import Path
    assert "OnCalendar=*-*-* 07:30:00" in Path("deploy/industry.timer").read_text(encoding="utf-8")
    assert "OnCalendar=Tue..Sun *-*-* 13:30:00" in Path("deploy/industry.timer").read_text(encoding="utf-8")
    assert ind.MAX_RUN * 1500 + ind.FILL_SEC < int(re.search(r"TimeoutStartSec=(\d+)", Path("deploy/industry.service").read_text(encoding="utf-8"))[1])


def test_it_researches_on_its_day_or_when_overdue(petro, monkeypatch):
    now, DAY = {"n": 0}, SAT + timedelta(days=4)
    monkeypatch.setattr(ind, "scan_day", lambda c: DAY.weekday())

    def ask(prompt, **k):
        now["n"] += 1
        return "[]", "", "Claude"
    monkeypatch.setattr(petro, "CLAIMS", ())
    kw = {"out": lambda s: None, "ask": ask, "get": lambda u: PAD, "items": [], "num": lambda t: ("26.3Q", 1.0, "KRW", 1.0, "DART")}
    assert ind.sync(now=SAT, **kw) == 1 and now["n"] == 1                             # 처음은 바로
    assert ind.sync(now=SAT + timedelta(days=1), **kw) == 0 and now["n"] == 1         # 다음 날은 화면만
    assert ind.sync(now=DAY, **kw) == 1 and now["n"] == 2                             # 그 산업의 요일
    assert ind.sync(now=DAY + timedelta(hours=6), **kw) == 1 and now["n"] == 2        # 같은 날 두 번째는 AI 를 다시 부르지 않는다
    assert ind.sync(now=DAY + timedelta(days=9), **kw) == 1                           # 여드레 넘게 못 했으면 다른 요일에도
    ind.sync(now=DAY + timedelta(days=14), **{**kw, "ask": lambda p, **k: ("", "한도", "")})
    assert ind.due(petro, DAY + timedelta(days=15)) is True                           # 지난번에 못 찾았으면 이튿날 다시
    ind.sync(now=DAY + timedelta(days=15), **kw)
    assert ind.due(petro, DAY + timedelta(days=16)) is False
    seen = []
    monkeypatch.setattr(petro, "numbers", lambda t: seen.append(t) or ("26.3Q", 1.0, "KRW", 1.0, "DART"))
    ind.sync(now=DAY + timedelta(days=21), **{k: v for k, v in kw.items() if k != "num"})
    assert "051910.KS" in seen                                                        # 실제 실행은 영업이익까지 적는 쪽을 쓴다


def test_the_digest_is_silent_the_first_time(petro):
    text, mark = ind.digest("")
    assert text == "" and json.loads(mark) == {"petro": "0"}


# ── 화면 ─────────────────────────────────────────────────────────────
def px():
    mg = Y.margin
    codes = {c for p in mg.items for c in p.codes}
    return ind.margins(mg, feed({mg.code: [500.0 + i for i in range(60)], **{("exp", c): [900.0 + 10 * n + i * 2 for i in range(60)] for n, c in enumerate(sorted(codes))}}))


def fill(petro):
    con = petro.num_connect()
    with con:
        for i, x in enumerate(petro.COS):
            con.execute("INSERT INTO num VALUES(?,?,?,?,?,?,'','x')", (x.tk, "26.3Q", 1e12, "KRW", float(i), "DART"))
            con.execute("INSERT INTO op VALUES(?,?,?,?,?,?,'x')", (x.tk, "26.3Q", (i - 3) * 1e10, 1e12, 1e10, 1e12))
    con.close()


def test_the_hub_shows_numbers_news_and_what_is_next(petro):
    fill(petro)
    d = petro.payload(SAT)
    h = page.render_hub([(petro, d, px(), None)])
    assert "<b>제품 마진</b>" in h and f"상장사 {len(petro.COS)}곳" in h and f"/{len(petro.COS)}곳" in h and ("준비 중" in h) == bool(SOON) and "href='ind_petro.html#c=011170.KS'" in h
    n = ind.news(d)
    assert len(n) == 4 and len({x["u"] for x in n}) == 4 and n[0]["ym"] == "2026-12" and {x["t"].endswith((".KS", ".KQ")) or "." not in x["t"] for x in n} == {True}
    more = ind.news(d, 99)
    assert len({x["u"] for x in more}) == len(more) > 15 and not any(x["t"].endswith((".T", ".TW", ".DE", ".SS")) for x in more)
    assert "<b>제품 마진</b>" not in page.render_hub([(petro, d, None, None)])


def test_the_main_menu_has_one_entry():
    from pathlib import Path
    s = Path("bot/dashboard.py").read_text(encoding="utf-8")
    assert s.count('href="industry.html"') == 2 and "ind_petro.html" not in s


NODE = r"""
const fs=require('fs'),vm=require('vm');const [html,acts]=JSON.parse(fs.readFileSync(0,'utf8'));
const js=html.split('<script>').pop().split('</script>')[0],data=html.match(/<script id='data' type='application\/json'>([\s\S]*?)<\/script>/)[1];
const el={},on={};function E(k){return el[k]=el[k]||{k,_h:'',set innerHTML(v){this._h=v},get innerHTML(){return this._h},textContent:k==='#data'?data:'',clientWidth:700,a:{},setAttribute(n,v){this.a[n]=String(v)},addEventListener(){},getBoundingClientRect(){return{left:0,width:700}}}}
const document={getElementById:i=>E('#'+i),querySelector:k=>/^#px|pxc/.test(k)&&!/id="px|pxc/.test(E('#main')._h)?null:E(k),addEventListener:(t,f)=>on[t]=f};
const window={addEventListener(){},scrollTo(){}},location={_h:'',get hash(){return this._h},set hash(v){this._h=v?'#'+v.replace(/^#/,''):''}};
const c=vm.createContext({document,window,location,console,Math,JSON,String,encodeURIComponent,decodeURIComponent});vm.runInContext(js,c);
const out=[E('#main')._h+E('#pxr')._h+E('#pxa')._h+E('#pxs')._h];
for(const [n,v] of acts){const t={tagName:'BUTTON',hasAttribute:x=>x===n||(n==='data-f'&&x==='data-v'),getAttribute:x=>n==='data-f'?(x==='data-f'?v[0]:v[1]):v};if(n==='move'){E('#pxa').onpointermove({clientX:v});}else{on.click({target:{closest:()=>t}});if(n==='data-c')vm.runInContext('route()',c)}
out.push(E('#main')._h+E('#pxr')._h+E('#pxa')._h+E('#pxs')._h)}
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_page_draws_margins_and_switches(petro):
    fill(petro)
    html = page.render_one(petro, petro.payload(SAT), px())
    acts = [["data-x", "eva"], ["move", 46], ["data-f", ["y", "999"]], ["data-t", "cap"], ["data-t", "part"], ["data-p", "pe"], ["data-t", "co"], ["data-c", "051910.KS"]]
    r = subprocess.run(["node", "-e", NODE], input=json.dumps([html, acts]), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    a, eva, move, whole, cap, part, pe, co, one = json.loads(r.stdout)
    assert "<h2>에틸렌</h2>" in a and "26년 11월" in a and "class=\"pxl\" d=\"M" in a and a.count('class="pxs"') == 60 and a.count("data-x=") == len(Y.margin.items) and "NaN" not in a
    assert "나프타 559</small>" in a
    v = next(x for x in px()["rows"] if x["k"] == "eva")
    assert "<h2>EVA</h2>" in eva and f"마진 <b>{v['sp']:,}</b>" in eva and 'class="pick sel" data-x="eva"' in eva
    assert "21년 12월" in move and "NaN" not in whole and whole.count('class="pxs"') == 60 and "2015년부터</button>" in whole
    assert "옛 롯데케미칼 대산 NCC" in cap and "-110" in cap and "미정" in cap
    assert "시행·실적·확정 /" in part and "이 분야 제품의 마진" in pe and pe.count("data-x=") == sum(p.part == "pe" for p in Y.margin.items)
    assert "영업이익률</th>" in co and "1년 전 1.0%" in co and "협의·시운전</button>" in co
    assert "영업이익률(26.3Q)" in one and "시행·실적" in one and "휴머노이드" not in one


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_without_prices_the_page_opens_on_the_parts(petro):
    html = page.render_one(petro, petro.payload(SAT), None)
    r = subprocess.run(["node", "-e", NODE], input=json.dumps([html, [["data-t", "co"]]]), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    a, co = json.loads(r.stdout)
    assert "제품 마진" not in a and "에틸렌·프로필렌(NCC)" in a and "LG화학" in co
    assert "나프타 1톤 수입단가" in html and ("매주 " + "월화수목금토일"[ind.scan_day(ind.ALL["petro"])] + "요일") in html and "매주 월요일" not in re.sub(r"<script>.*", "", html, flags=re.S)


def test_the_other_boards_keep_their_words():
    """산업분석 말고는 옛 문구·칸 그대로."""
    from bot import humanoid_page as hp
    from bot.humanoid import MAP
    h = cp.render({"cos": [], "parts": []}, MAP.T, sub="", market=("", "https://a.b"), hint="")
    assert "매출 발생" in h and hp.JS is cp.JS and '"op"' not in h and '"px"' not in h


def test_the_daily_check_sees_a_stalled_margin(petro, monkeypatch):
    from bot.scripts import new_boards_audit as nb
    monkeypatch.setattr("bot.feed_health.last", lambda f: "2026-12-26 07:45")
    fill(petro)
    petro.connect().close()
    monkeypatch.setattr(ind, "prices", lambda y: px())
    at, info, bad = nb.industry(SAT)
    assert at.hour == 7 and "마진 26/26개(2026-11)" in info and not bad
    monkeypatch.setattr(ind, "prices", lambda y: None)
    assert any("제품 마진이 0개" in x for x in nb.industry(SAT)[2])
    assert any("2026-12까지" in x for x in _late(nb, monkeypatch))
    assert any(b.name == "🏭 산업분석" and b.timer == "industry" for b in nb.BOARDS)


def _late(nb, monkeypatch):
    monkeypatch.setattr(ind, "prices", lambda y: px())
    return nb.industry(datetime(2027, 1, 20, 8, 0, tzinfo=cm.KST))[2]


def test_a_wide_table_scrolls_inside_its_card():
    assert ".map>div{min-width:0}" in cp.CSS                          # 없으면 휴대폰에서 화면 전체가 옆으로 밀린다


# ── 수출(물량·단가) ─────────────────────────────────────────────────
AU = next(y for y in industries() if y.key == "auto")
IT = (Price("a", "묶음", "가", ("1",), "ev"), Price("b", "묶음", "나", ("2", "3"), "ev"), Price("i", "묶음", "다", ("<1",), "ev"), Price("z", "묶음", "라", ("9",), "ev"))


def ex(**late):
    ms = ind._months(ind.FIRST, "2026-11")[-48:]
    f = lambda a, b, ka, kb: {m: (a, ka) if i < 45 else (b, kb) for i, m in enumerate(ms)}      # noqa: E731
    g = {("exp", "1"): f(10_000_000, 15_000_000, 1_000_000, 1_250_000), ("exp", "2"): f(6_000_000, 2_000_000, 500_000, 250_000), ("exp", "3"): f(4_000_000, 3_000_000, 500_000, 250_000), ("imp", "1"): f(1_000_000, 90_000_000, 100, 9_000)}
    for k, m in late.items():
        del g[("exp", k[1:])][m]
    return ind.flows(IT, g)


def test_growth_is_split_into_volume_and_price():
    d = ex()
    a, b, i, z = d["rows"]
    assert (a["now"], a["d"], a["y"], a["q"], a["c"], a["pos"]) == (45.0, 15.0, 50.0, 25.0, 20.0, 100)
    assert (b["now"], b["y"], b["q"], b["c"], b["pos"]) == (15.0, -50.0, -50.0, 0.0, 0) and b["u"][-1] == 5.0 and b["w"][-1] == 10.0
    assert i["imp"] == 1 and z["now"] is None and z["u"] == [] and d["ym"] == "2026-11" and len(a["u"]) == len(d["ms"])
    assert d["say"] == "26년 9~11월 수출이 1년 전 같은 석 달보다 늘어난 품목은 2개 가운데 1개입니다. 금액이 가장 많이 늘어난 것은 가(+50%, 물량 +25%·단가 +20%)입니다. 가장 많이 줄어든 것은 나(-50%, 물량 -50%·단가 +0%)입니다."


def test_a_product_missing_the_new_month_is_not_a_fall():
    a = ex(_1="2026-11")["rows"][0]
    assert a["now"] is None and a["y"] is None and a["u"][-1] == 0
    assert ind.flows(IT, {}) is None and "모으는 중" in ind.flow_say([])


def test_a_young_product_is_ranked_only_against_its_own_months():
    ms = ind._months(ind.FIRST, "2026-11")
    r = ind.flows(IT[:1], {("exp", "1"): {m: (100 - i, 10) for i, m in enumerate(ms[-40:])}, })["rows"][0]
    assert r["pos"] == 0 and ind.flows(IT[:1], {("exp", "1"): dict.fromkeys(ms[-20:], (100, 10))})["rows"][0]["pos"] is None


@pytest.fixture
def auto(petro, monkeypatch):
    c = ind.IndustryChain(AU)
    monkeypatch.setattr(ind, "ALL", {"petro": petro, "auto": c})
    return c


def aex(monkeypatch=None):
    ms = ind._months(ind.FIRST, "2026-11")
    codes = [ind.side(c) for p in AU.exports for c in p.codes]
    return ind.flows(AU.exports, {c: {m: (int((n + 2) * 1e6 + i * 1e4), 200_000 + n * 10) for i, m in enumerate(ms)} for n, c in enumerate(codes)})


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_export_page_draws_and_switches(auto):
    html = page.render_one(auto, auto.payload(SAT), None, aex())
    acts = [["data-x", "evi"], ["data-f", ["y", "999"]], ["move", 46], ["data-t", "cap"], ["data-p", "bat"]]
    r = subprocess.run(["node", "-e", NODE], input=json.dumps([html, acts]), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    a, imp, whole, move, cap, bat = json.loads(r.stdout)
    assert "<h2>내연기관차</h2>" in a and "품목별 수출</button>" in a and "제품 마진" not in a and a.count('class="pxs"') == 60 and 'class="pxl" d="M' in a and "NaN" not in a and a.count("data-x=") == len(AU.exports)
    assert "전기차 수입" in imp and "월 수입액" in imp and "수입 <b>" in imp and whole.count('class="pxs"') == 143 and "15년 1월" in move
    assert "새로 짓거나 바꾸는 공장" in cap and "만대/년" in cap and "+20" in cap and "국내 설비" not in cap
    assert "이 분야 품목의 수출" in bat and bat.count("data-x=") == sum(p.part == "bat" for p in AU.exports)
    for h in (a, bat):                                            # 언제 숫자인지(사용자 2026-12-27) — 전체 표와 분야 안 표 둘 다
        assert "26년 9~11월 합계를 25년 9~11월과 비교" in h and "전년비<small>25년 9~11월 대비" in h and "금액(백만$)<small>26년 9~11월 합계" in h
    assert "물량</b>(무게)" in html and "나프타" not in html.split("<script>")[0]


def test_the_hub_compares_industries_in_one_table(auto, petro):
    h = page.render_hub([(petro, petro.payload(SAT), None, None), (auto, auto.payload(SAT), None, aex())])
    assert h.count("<tbody>") == 1 and h.count("<td class='nm'>") == 2 and "<b>수출</b> 26년 9~11월 수출이" in h


def test_the_daily_check_covers_exports(auto, monkeypatch):
    from bot.scripts import new_boards_audit as nb
    monkeypatch.setattr("bot.feed_health.last", lambda f: "2026-12-26 07:45")
    for c in ind.ALL.values():
        c.connect().close()
        c.num_connect().close()
    monkeypatch.setattr(ind, "prices", lambda y: px() if y.margin else None)
    monkeypatch.setattr(ind, "exports", lambda y: aex() if y.exports else None)
    _at, info, bad = nb.industry(SAT)
    n = len(AU.exports)
    assert f"수출 {n}/{n}개(2026-11)" in info and not any("수출이" in x for x in bad)
    monkeypatch.setattr(ind, "exports", lambda y: None)
    assert any("자동차·전기차 품목별 수출이 0개" in x for x in nb.industry(SAT)[2])


def test_the_comparison_window_is_exactly_a_year_back():
    ms = ind._months(ind.FIRST, "2026-11")[-30:]
    v = {m: (3_000_000, 300_000) for m in ms}
    v |= {"2025-12": (90_000_000, 1_000_000), "2025-08": (90_000_000, 1_000_000)}      # 창 바로 앞뒤 달 — 섞이면 값이 달라진다
    r = ind.flows(IT[:1], {("exp", "1"): v})["rows"][0]
    assert (r["d"], r["y"], r["q"], r["c"], r["pos"]) == (0.0, 0.0, 0.0, 0.0, None)
    row = lambda n, d, y: {"n": n, "d": d, "y": y, "q": None, "c": None, "imp": 0}      # noqa: E731
    assert "가장 많이 는" not in ind.flow_say([row("가", -1, -5)]) and "가장 많이 준" not in ind.flow_say([row("가", 1, 5)])


def test_every_listed_code_is_collected():
    got = set(price_codes())
    assert {ind.side(c) for y in industries() for p in y.exports for c in p.codes} <= got and ("imp", "870380") in got


def test_a_date_can_stand_in_the_change_column():
    assert "typeof r[3]==='string'?esc(r[3])" in cp.JS


def test_a_foreign_company_listed_in_new_york_is_not_called_american():
    c = ind.ALL["bio"]
    d = c.payload(SAT)
    h = {x["t"]: x.get("h") for x in json.loads(re.search(r"<script id='data'[^>]*>(.*?)</script>", page.render_one(c, d, None), re.S).group(1))["cos"]}
    assert h["NVO"] == "덴마크(미국 상장)" and h["LLY"] is None and all("h" not in x for x in d["cos"])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_a_schedule_row_without_a_company_cannot_be_clicked():
    c = ind.ALL["bio"]
    r = subprocess.run(["node", "-e", NODE], input=json.dumps([page.render_one(c, c.payload(SAT), None), [["data-t", "cap"], ["data-t", "co"]]]), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    _a, cap, co = json.loads(r.stdout)
    assert cap.count('class="pick"') == sum(bool(p.tk) for p in c.Y.plants) < len(c.Y.plants) and "복제약 값 단계 인하" in cap
    assert "NVO · 덴마크(미국 상장)" in co and "LLY · 미국 ·" in co


# ── 2022년에 바뀐 품목번호(사용자 2026-12-27 "2022년 이전은 없는거야?") ───────────
def _oldcall(asked, old=100, name="8517703000"):
    def call(kind, q, *, path=None):
        a, h = q["strtYymm"], q["hsSgn"]
        asked.append(h)
        ym, rows = f"{a[:4]}.{a[4:]}", []
        if h in ("851713", "8524") and a >= "202201":
            rows = [{"year": ym, "hsCode": h, "statKor": "새것", "expDlr": "100", "expWgt": "10"}]
        elif h == "851712" and a < "202201":
            rows = [{"year": ym, "hsCode": h, "statKor": "휴대전화", "expDlr": str(old), "expWgt": "10"}]
        elif h == "851770" and a < "202201":
            rows = [{"year": ym, "hsCode": "1", "statKor": "액정 디스플레이", "expDlr": str(old), "expWgt": "10"}, {"year": ym, "hsCode": "2", "statKor": "기타", "expDlr": "9000", "expWgt": "1"}]
        return rows + ([{"year": "총계", "expDlr": str(sum(int(r["expDlr"]) for r in rows))}] if rows else [])
    return call


def _olddb(p):
    con = up.connect(p)
    with con:
        con.execute("INSERT INTO meta VALUES('latest', '2026-11')")
    con.close()


def test_a_renamed_code_is_joined_to_its_old_number(tmp_path, monkeypatch):
    p, asked, codes = tmp_path / "e.db", [], [("exp", "851713"), ("exp", "8524")]
    _olddb(p)
    monkeypatch.setattr(ef, "call", _oldcall(asked))
    up.sync(codes, path=p, out=lambda s: None)
    g = up.read(codes, path=p)
    assert g[codes[0]]["2015-01"] == (100, 10) and g[codes[1]]["2015-01"] == (100, 10)      # '기타' 는 섞지 않는다
    m = up.memo(codes, g, path=p)
    assert "8517.12" in m["851713"] and "이어 붙였습니다" in m["8524"]
    n = len(asked)
    up.sync(codes, path=p, out=lambda s: None)
    assert len(asked) == n                                                                   # 한 번 이으면 다시 받지 않는다


def test_an_old_number_of_another_size_is_not_joined(tmp_path, monkeypatch):
    p, codes = tmp_path / "e.db", [("exp", "8524")]
    _olddb(p)
    monkeypatch.setattr(ef, "call", _oldcall([], old=30))
    up.sync(codes, path=p, out=lambda s: None)
    g = up.read(codes, path=p)
    assert min(g[codes[0]]) == "2022-01" and "섞여" in up.memo(codes, g, path=p)["8524"]


def test_the_graph_starts_where_the_product_starts(auto):
    ms = ind._months(ind.FIRST, "2026-11")
    codes = [ind.side(c) for p in AU.exports for c in p.codes]
    got = {c: {m: (2_000_000, 1000) for m in ms if m >= "2022-01"} for c in codes}
    x = ind.flows(AU.exports, got, {codes[0][1]: "22년 1월에 새로 생긴 품목번호라"})
    assert ms[x["rows"][0]["from"]] == "2022-01"
    html = page.render_one(auto, auto.payload(SAT), None, x)
    r = subprocess.run(["node", "-e", NODE], input=json.dumps([html, [["data-f", ["y", "999"]]]]), capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-600:]
    a, whole = json.loads(r.stdout)
    assert "2022년부터" in a and "2015년부터" not in a and whole.count('class="pxs"') == 59 and "새로 생긴 품목번호" in a


def test_every_old_number_belongs_to_a_listed_product():
    got = {h for s, h in price_codes() if s == "exp"}
    assert set(up.OLD) <= got and set(up.MOVED) <= got and not set(up.OLD) & set(up.MOVED)
