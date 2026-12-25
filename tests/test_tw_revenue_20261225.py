"""🇹🇼 대만 월매출 — 수집·검산·합계·화면. 가짜 원천은 2026-12-25 실측 응답 모양 그대로(네트워크 0)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bot import tw_revenue as tr
from bot import tw_revenue_page as page
from bot.tw_supply import GROUPS, IND, KO, OF, STAGES

NOW = datetime(2026, 12, 25, 22, 0, tzinfo=tr.KST)
LISTED = {"2330": ("台積電", "半導體業", 400_000_000), "2317": ("鴻海", "其他電子業", 700_000_000), "2408": ("南亞科", "半導體業", 10_000_000),
          "2344": ("華邦電", "半導體業", 9_000_000), "2542": ("興富發", "建材營造", 5_000_000), "1101": ("台泥", "水泥工業", 13_000_000)}


def rev(code: str, ym: str, base: int) -> int:
    """정해진 식 — 어느 원천으로 물어도 같은 값. 2026년은 작년의 1.5배, 南亞科 은 줄어든다."""
    y, m = int(ym[:4]), int(ym[5:])
    k = (1 + (y - 2015) * .1) * (1 + m / 100)
    return int(base * k * ((.4 if code == "2408" else 1.5) if y == 2026 else 1))


class Fake:
    def __init__(self):
        self.ym, self.fail, self.calls, self.quota, self.only = "2026-11", set(), [], 10 ** 9, None
        self.fresh, self.out = "2026-11", set()       # 거래소 표보다 먼저 발표한 회사

    def table(self, mk: str) -> list[dict]:
        cos = dict(LISTED) if mk == "L" else {}
        cos |= {f"{mk}{i:03d}": (f"公司{i}", "電子工業" if mk == "P" else "其他", 1000 + i) for i in range(tr.MIN_ROWS[mk])}
        roc = f"{int(self.ym[:4]) - 1911}{self.ym[5:]}"
        out = []
        for c, (n, ind, b) in cos.items():
            if self.only is not None and c not in self.only:
                roc_c, ym = f"{int(self.prev[:4]) - 1911}{self.prev[5:]}", self.prev
            else:
                roc_c, ym = roc, self.ym
            yr = [f"{ym[:5]}{i:02d}" for i in range(1, int(ym[5:]) + 1)]
            out.append({"資料年月": roc_c, "公司代號": c, "公司名稱": n, "產業別": ind, "營業收入-當月營收": str(rev(c, ym, b)),
                        "營業收入-上月營收": str(rev(c, tr.add_months(ym, -1), b)), "營業收入-去年當月營收": f"{rev(c, tr.add_months(ym, -12), b):,}",
                        "累計營業收入-當月累計營收": str(sum(rev(c, m, b) for m in yr)),
                        "累計營業收入-去年累計營收": str(sum(rev(c, tr.add_months(m, -12), b) for m in yr)), "備註": "需求<b>增加" if c == "2330" else "-"})
        return out

    @property
    def prev(self) -> str:
        return tr.add_months(self.ym, -1)

    def __call__(self, url, params=None):
        self.calls.append((url, params))
        if url == tr.FINMIND:
            self.quota -= 1
            if self.quota < 0:
                raise tr.QuotaError("한도")
            c = params["data_id"]
            if c not in LISTED:
                return {"data": []}
            b, m, rows = LISTED[c][2], max(tr.FIRST_YM, tr.add_months(params["start_date"][:7], -1)), []
            while m <= (self.fresh if c in self.out else self.ym):                                   # date 는 발표하는 달, revenue 는 원 단위
                rows.append({"date": tr.add_months(m, 1) + "-01", "stock_id": c, "revenue": rev(c, m, b) * 1000, "revenue_month": int(m[5:]), "revenue_year": int(m[:4])})
                m = tr.add_months(m, 1)
            return {"data": rows}
        for mk, u in tr.REV_URL.items():
            if u == url:
                if mk in self.fail:
                    raise RuntimeError("525")
                return self.table(mk)
        mk = next(m for m, u in tr.CO_URL.items() if u == url)
        return [{"公司代號": "2330", "英文簡稱": "TSMC"}, {"公司代號": "1101", "英文簡稱": "TCC　"}] if mk == "L" else [{"SecuritiesCompanyCode": "O001", "Symbol": "OTCCO"}]


@pytest.fixture
def src(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "db_path", lambda: tmp_path / "tw.db")
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path / "trade"))
    return Fake()


def _sync(src, now=NOW, limit=50, **k):
    return tr.sync(out=lambda *_: None, get=src, now=now, limit=limit, pause=0, **k)


# ── 단계표 ───────────────────────────────────────────────────────────
def test_each_company_sits_in_one_stage_and_korean_items_exist():
    codes = [c for s in STAGES for c in s.codes]
    assert len(codes) == len(set(codes)) == len(OF) >= 300 and all(re.fullmatch(r"\d{4}", c) for c in [*codes, *KO])
    assert {s.group for s in STAGES} == set(GROUPS) and len({s.key for s in STAGES}) == len(STAGES)
    from trade.export_catalog import ITEMS
    assert {k for s in STAGES for k in s.kr} <= {i.name for i in ITEMS}


# ── 읽기 ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw,want", [("13,955,298", 13955298), ("-", None), ("", None), (None, None), ("0", 0), ("-52", -52), ("없음", None)])
def test_a_blank_is_not_zero(raw, want):
    assert tr.num(raw) == want


@pytest.mark.parametrize("raw,want", [("11511", "2026-11"), ("9912", ""), ("11513", ""), ("", ""), ("202611", "")])
def test_republic_calendar(raw, want):
    assert tr.roc_ym(raw) == want


# ── 수집 ─────────────────────────────────────────────────────────────
def test_sync_keeps_every_market_and_joins_history(src):
    r = _sync(src)
    con = tr.connect()
    cos, rv = tr.load(con)
    assert len(cos) == len(LISTED) + sum(tr.MIN_ROWS.values()) and {d["mk"] for d in cos.values()} == set("LORP")
    assert cos["1101"]["en"] == "TCC" and tr.label(cos["2330"]) == "TSMC" and tr.label(cos["2542"]) == "興富發"
    assert rv["2330"]["2026-11"] == rev("2330", "2026-11", 400_000_000) and len(rv["2330"]) == 143 and min(rv["2330"]) == "2015-01"
    assert r["done"] == 50 and con.execute("SELECT text FROM note WHERE code='2330'").fetchone()[0] == "需求<b>增加"
    first = [p["data_id"] for u, p in src.calls if u == tr.FINMIND][:3]
    assert set(first) <= set(OF)                                      # 공급망 단계 회사부터 받는다
    con.close()


def test_the_exchange_restatement_wins_over_the_old_history(src):
    _sync(src)
    con = tr.connect()
    con.execute("UPDATE rev SET v=1 WHERE code='2330' AND ym='2025-11'")
    con.commit()
    tr.pull_history(con, "2330", get=src, now=NOW)                       # 과거 원천은 거래소 값을 덮지 않는다
    assert con.execute("SELECT v FROM rev WHERE code='2330' AND ym='2025-11'").fetchone()[0] == 1
    tr.pull_official(con, get=src, now=NOW)
    assert con.execute("SELECT v FROM rev WHERE code='2330' AND ym='2025-11'").fetchone()[0] == rev("2330", "2025-11", 400_000_000)
    con.close()


def test_history_in_the_wrong_unit_is_refused(src):
    con = tr.connect()
    tr.pull_official(con, get=src, now=NOW)

    def thousand(url, params=None):
        d = src(url, params)
        return {"data": [r | {"revenue": r["revenue"] / 1000} for r in d["data"]]}
    assert "맞지 않습니다" in tr.pull_history(con, "2330", get=thousand, now=NOW)
    assert con.execute("SELECT COUNT(*) FROM rev WHERE code='2330'").fetchone()[0] == 3
    con.close()


def test_one_market_down_keeps_the_rest_and_says_so(src):
    src.fail = {"O"}
    _sync(src)
    con = tr.connect()
    d = page.payload(con)
    con.close()
    assert d["bad"] == ["장외 요약표를 못 받았습니다"] and "장외 요약표를 못 받았습니다" in page.render(d)
    src.fail = set()
    _sync(src, NOW + timedelta(hours=1))                             # 못 받은 시장이 있으면 다음 시간에 다시 묻는다
    con = tr.connect()
    assert not page.payload(con)["bad"]
    con.close()


def test_a_truncated_table_is_not_taken_as_the_whole_market(src):
    con = tr.connect()
    got = tr.pull_official(con, get=lambda url, params=None: src(url, params)[:20], now=NOW)
    assert all("20개뿐" in w for w in got.values()) and not tr.newest(con)
    con.close()


def test_the_exchange_table_is_asked_hourly_only_when_it_is_due(src):
    _sync(src)

    def asked(now):
        n = len(src.calls)
        _sync(src, now, limit=0)
        return sum(u in tr.REV_URL.values() for u, _p in src.calls[n:])
    assert asked(NOW + timedelta(hours=2)) == 0 and asked(NOW + timedelta(hours=21)) == 4
    assert asked(datetime(2027, 1, 5, 9, tzinfo=tr.KST)) == 4 and asked(datetime(2027, 1, 5, 10, tzinfo=tr.KST)) == 0
    assert asked(datetime(2027, 1, 12, 9, tzinfo=tr.KST)) == 4 and asked(datetime(2027, 1, 12, 10, tzinfo=tr.KST)) == 4      # 12월 표를 기다리는 때


def test_a_company_shows_up_the_day_it_reports(src):
    """거래소 표는 중순에 한 번 — 발표 당일 값은 회사마다 따로 받는다(사용자 2026-12-25 "TSMC 는 10일에 발표하면 10일에")."""
    _filled(src)
    src.fresh, src.out = "2026-12", {"2330"}
    d10 = datetime(2027, 1, 10, 15, tzinfo=tr.KST)
    r = _sync(src, d10, limit=20)
    assert r["came"] == 1 and r["asked"] == 20
    con = tr.connect()
    d = page.payload(con)
    assert d["new"] == "2026-12" and [f[:2] for f in d["fresh"]] == [["2330", "2027-01-10"]]
    assert d["fresh"][0][2] == rev("2330", "2026-12", 400_000_000)
    src.out = {"2330", "2408"}                                      # 이틀 뒤 다른 회사
    _sync(src, d10 + timedelta(days=2), limit=600)
    assert [f[:2] for f in page.payload(con)["fresh"]] == [["2408", "2027-01-12"], ["2330", "2027-01-10"]]
    n = len(src.calls)
    _sync(src, d10 + timedelta(days=2, hours=1), limit=20)
    assert not {"2330", "2408"} & {p["data_id"] for u, p in src.calls[n:] if u == tr.FINMIND}      # 낸 회사는 다시 묻지 않는다
    con.execute("UPDATE rev SET v=7 WHERE code='2330' AND ym='2026-12'")
    con.commit()
    src.ym = "2026-12"
    _sync(src, d10 + timedelta(days=7), limit=0)                     # 거래소 표가 나오면 그 값이 덮고 본 날은 남는다
    p = page.payload(con)
    assert next(x for x in p["rows"] if x[0] == "2330")[7] == rev("2330", "2026-12", 400_000_000) and ["2330", "2027-01-10"] in [f[:2] for f in p["fresh"]]
    con.close()


def test_supply_chain_companies_are_asked_first_and_everyone_gets_a_turn(src):
    con = tr.connect()
    tr.pull_official(con, get=src, now=NOW)
    now = datetime(2027, 1, 6, 9, tzinfo=tr.KST)
    fast, rest = tr.pending(con, now)
    assert set(fast[:4]) == {"2330", "2317", "2408", "2344"} and len(fast) + len(rest) == sum(v for k, v in tr.MIN_ROWS.items() if k != "P") + len(LISTED)
    tr.pull_fresh(con, fast[0], get=src, now=now)
    again, _r = tr.pending(con, now + timedelta(hours=1))
    assert again[-1] == fast[0]                                     # 방금 물은 회사는 맨 뒤로
    con.close()


def test_year_to_date_is_added_up_before_the_exchange_table(src):
    _filled(src)
    con = tr.connect()
    con.execute("DELETE FROM cum")
    con.commit()
    d = page.payload(con)
    r = next(x for x in d["rows"] if x[0] == "2330")
    a, b = (sum(rev("2330", f"{y}-{i:02d}", 400_000_000) for i in range(1, 12)) for y in (2026, 2025))
    assert r[10] == pytest.approx((a - b) / b * 100, abs=.06)
    con.close()


def test_the_free_quota_stops_and_the_next_run_goes_on(src):
    src.quota = 2
    r = _sync(src)
    assert r["done"] == 2 and "한도" in r["stop"]
    src.quota = 10 ** 9
    n = len(src.calls)
    _sync(src, NOW + timedelta(hours=1), limit=2)
    again = [p["data_id"] for u, p in src.calls[n:] if u == tr.FINMIND]
    assert len(again) == 2
    con = tr.connect()
    assert con.execute("SELECT COUNT(*) FROM hist").fetchone()[0] == 4      # 이미 받은 두 곳을 다시 받지 않았다
    con.close()


# ── 계산 ─────────────────────────────────────────────────────────────
def test_growth_compares_only_companies_with_both_months():
    rv = {"A": {"2025-11": 100, "2026-11": 150}, "B": {"2026-11": 900}, "C": {"2025-11": 500}}
    a = tr.agg("ABC", rv, "2026-11")
    assert a["v"] == 1050 and a["n"] == 2 and a["yoy"] == 50.0


def test_streak_and_record_need_real_history():
    s = {tr.add_months("2023-01", i): 100 + i for i in range(47)}
    assert tr.streak(s, "2026-11") == 35 and tr.record(s, "2026-11") == "2023"
    assert tr.streak(s | {"2025-11": 999}, "2026-11") == -1 and tr.record(s | {"2025-11": 999}, "2026-11") == ""
    assert tr.record({"2026-10": 1, "2026-11": 2}, "2026-11") == "" and tr.streak({"2026-11": 2}, "2026-11") == 0


def test_a_month_missing_big_companies_is_not_drawn_small():
    rv = {"A": {"2026-09": 1, "2026-10": 1, "2026-11": 1}, "B": {"2026-10": 99, "2026-11": 99}}
    assert [m for m, *_ in tr.series("AB", rv, "2026-11")] == ["2026-10", "2026-11"]


def test_the_page_month_moves_only_when_most_revenue_is_in(src):
    _sync(src)
    src.ym, src.only = "2026-12", {"1101"}
    _sync(src, datetime(2027, 1, 4, 9, tzinfo=tr.KST), limit=0)
    con = tr.connect()
    d = page.payload(con)
    assert (d["ym"], d["new"]) == ("2026-11", "2026-12") and [f[0] for f in d["fresh"]] == ["1101"] and d["fresh"][0][1] == "2027-01-04"
    src.only = None
    _sync(src, datetime(2027, 1, 9, 9, tzinfo=tr.KST), limit=0)
    assert page.payload(con)["ym"] == "2026-12"
    con.close()


# ── 화면·API ─────────────────────────────────────────────────────────
def _filled(src):
    _sync(src, limit=60)
    con = tr.connect()
    for c in LISTED:
        tr.pull_history(con, c, get=src, now=NOW)
    d = page.payload(con)
    con.close()
    return d


_DOM = r"""
const IN=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8'));const els={};function el(id){return els[id]=els[id]||{innerHTML:'',value:'',hidden:false,L:{},clientWidth:900,firstChild:{getBoundingClientRect(){return {left:0,width:900}}},
 addEventListener(k,f){this.L[k]=f},classList:{toggle(){},remove(){},add(){}}}}
global.document={getElementById:id=>id==='data'?{textContent:IN.data}:el('#'+id),querySelector:s=>el(s),querySelectorAll:()=>[],addEventListener(k,f){this['on'+k]=f},body:{classList:{toggle(){}}}};
global.window={addEventListener(){},scrollTo(){}};global.history={pushState(){}};global.location={hash:IN.hash,pathname:'/',search:''};
const A=IN.api;global.fetch=(u)=>Promise.resolve({ok:true,json:()=>Promise.resolve(A)});
const tap=(k,v)=>document.onclick({target:{closest:s=>s==='[data-'+k+']'||(k==='seg'&&s==='[data-seg] button')?{dataset:{[k]:v,v:v},parentNode:{dataset:{seg:'rank'},querySelectorAll:()=>[]}}:null}});
"""


def _run(d: dict, api: dict | None = None, hash_: str = "", tail: str = "") -> dict:
    if not shutil.which("node"):
        pytest.skip("node 없음")
    js = _DOM + page.JS + ";setTimeout(()=>{" + tail + ";const o={};for(const k in els)o[k]=els[k].innerHTML;process.stdout.write(JSON.stringify(o));process.exit(0)},200)"
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / "a.js").write_text(js, "utf-8")
        (Path(td) / "in.json").write_text(json.dumps({"data": json.dumps(d), "api": api or {}, "hash": hash_}), "utf-8")
        r = subprocess.run(["node", f"{td}/a.js", f"{td}/in.json"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-800:]
    assert "undefined" not in r.stdout and "NaN" not in r.stdout
    return json.loads(r.stdout)


def test_every_tab_draws_real_numbers(src):
    d = _filled(src)
    o = _run(d)
    assert "2026년 11월 전체" in o["#main"] and "메모리" in o["#pane"] and "data-go=\"s=mem\"" in o["#pane"]
    assert "반도체" in _run(d, tail="tap('tab','ind')")["#pane"]
    up = _run(d, tail="tap('tab','rank')")["#pane"]
    assert "TSMC" in up and "난야" not in up and "興富發" not in up      # 줄어든 회사와 건설은 급증에 없다
    assert "난야" in _run(d, tail="tap('tab','rank');tap('seg','down')")["#pane"]
    assert "발표 순서를 알 수 없습니다" in _run(d, tail="tap('tab','rank');tap('seg','fresh')")["#pane"]
    every = _run(d, tail="tap('tab','all')")["#pane"]
    assert f"{len(d['rows']):,}곳" in every and "비상장" in every


def test_company_view_shows_history_reason_and_lookup(src):
    d = _filled(src)
    a = page.api({"c": "2330"})
    assert a["ticker"] == "2330.TW" and a["hist"] == "" and len(a["series"]) == 143
    o = _run(d, a, "#c=2330")
    assert "需求&lt;b&gt;增加" in o["#main"] and 'href="lookup/2330.TW"' in o["#main"] and "<rect" in o["#bars"] and "<path" in o["#line"]
    r = page.api({"c": "R001"})
    assert r["ticker"] == "" and "받는 중" in r["hist"] or "없는 회사" in r["hist"]


def test_a_gap_is_left_empty_not_joined(src):
    con = tr.connect()
    tr.pull_official(con, get=src, now=NOW)
    d = page.payload(con)
    con.close()
    o = _run(d, page.api({"c": "2330"}), "#c=2330")                    # 세 달(작년 11월·10월·11월)만 있다
    assert o["#bars"].count("<rect") == 13


def test_stage_view_sets_korean_exports_beside_taiwan(src, tmp_path, monkeypatch):
    d = _filled(src)
    a = page.api({"s": "mem"})
    assert a["kr"] == [] and a["want"] == ["D램"] and "아직 받지 못해" in _run(d, a, "#s=mem")["#main"]
    from trade import export_flow as ef
    from trade.export_catalog import ITEMS
    it = next(i for i in ITEMS if i.name == "D램")
    con = ef.connect()
    with con:
        for h in it.hs[:1]:
            con.executemany("INSERT INTO item VALUES(?,?,?,?)", [(h, tr.add_months("2024-01", i), 100 + i, 1) for i in range(35)])
    con.close()
    a = page.api({"s": "mem"})
    o = _run(d, a, "#s=mem")
    assert a["kr"][0]["name"] == "D램" and "한국 D램 수출" in o["#leg"] and o["#line"].count("<path") == 2 and "통화와 범위가 달라" in o["#main"]


@pytest.mark.parametrize("qs", [{}, {"c": "9999"}, {"s": "없음"}, {"i": "x"}])
def test_unknown_things_are_sentences(src, qs):
    assert "첫 수집" in page.api(qs)["why"]
    _sync(src, limit=0)
    assert page.api(qs)["ok"] is False and page.api(qs)["why"]


def test_page_defines_every_class_and_waits_politely(src, tmp_path, monkeypatch):
    import bot.dashboard as db
    monkeypatch.setattr(db, "ARCHIVE_ROOT", tmp_path / "arch")
    assert page.regenerate() is True and page.regenerate() is False       # 같은 내용이면 다시 쓰지 않는다
    assert "첫 수집" in _run({"ym": "", "rows": [], "stages": [], "inds": []})["#main"]
    d = _filled(src)
    assert page.regenerate() is True
    text = (tmp_path / "arch" / page.PAGE).read_text("utf-8")
    drawn = text + "".join(_run(d, tail=f"tap('tab','{t}')")["#main"] for t in ("chain", "all"))
    used = {c for m in re.findall(r"""class=["']([a-zA-Z][\w \-]*)["']""", drawn) for c in m.split()}
    assert not {c for c in used if not re.search(rf"\.{re.escape(c)}(?![\w-])", page.CSS)}


def test_the_main_dashboard_links_here_and_the_server_answers():
    root = Path(__file__).resolve().parent.parent
    src_ = (root / "bot/dashboard.py").read_text("utf-8")
    assert len(re.findall(r'<a href="trade/">🌏 수출입</a>[^<]*<a href="tw_revenue.html">💹 대만 월매출</a>', src_)) == 2      # 메인 · 종목분석
    assert src_.count("tw_revenue.html\">") == 2                  # 국기 이모지는 윈도에서 'TW' 글자로 나와 쓰지 않는다
    assert "tw-revenue.timer" in (root / "deploy/install.sh").read_text("utf-8")
    from bot import dashboard_server as ds
    sent = []

    class H:
        path = "/api/tw_revenue?c=2330"

        def _reply_json(self, code, d):
            sent.append((code, d))
    name = next(n for n in dir(ds) if hasattr(getattr(ds, n), "_handle_tw_revenue"))
    getattr(ds, name)._handle_tw_revenue(H())
    assert sent[0][0] == 200 and "ok" in sent[0][1]


# ── 같이 고친 것: 종목 상세의 단위 ───────────────────────────────────
def test_stock_detail_says_hundred_millions_and_the_revenue_month():
    """FinMind 는 원 단위인데 화면과 분석 자료가 '千元' 이라 적어 1,000배로 읽혔고, 발표하는 달을 매출 월로 적었다."""
    from bot.finmind_client import format_monthly_revenue_block
    row = {"date": "2026-06-01", "stock_id": "2330", "country": "Taiwan", "revenue": 416975163000, "revenue_month": 5, "revenue_year": 2026}
    b = format_monthly_revenue_block([row])
    assert "2026-05: 4,169.8" in b and "千元" not in b and "억 대만달러" in b


def test_order_unlisted_and_unknown_streaks(src):
    con = tr.connect()
    tr.pull_official(con, get=src, now=NOW)
    q = tr.history_queue(con, NOW)
    assert set(q[:4]) == {"2317", "2330", "2408", "2344"}
    assert q[4] == "1101" and all(c[0] == "P" for c in q[-tr.MIN_ROWS["P"]:])      # 단계 회사 → 매출 큰 순 → 비상장
    d = page.payload(con)
    assert {r[11] for r in d["rows"]} == {None}                         # 이력을 받기 전에는 '연속' 을 말하지 않는다
    _cos, rv = tr.load(con)
    assert d["all"]["v"] == sum(v["2026-11"] for c, v in rv.items() if c[0] != "P")
    con.close()


def test_the_page_exists_before_the_first_run_is_over(src, tmp_path, monkeypatch):
    """첫 수집이 끝나야 파일이 생겨 메뉴를 누르면 404 였다(사용자 2026-12-25). 시작할 때 한 번, 전 회사 표를 받으면 또 한 번 그린다."""
    import bot.dashboard as db
    monkeypatch.setattr(db, "ARCHIVE_ROOT", tmp_path / "arch")
    f, seen = tmp_path / "arch" / page.PAGE, []

    def get(url, params=None):
        t = f.read_text("utf-8") if f.exists() else ""
        seen.append((url == tr.FINMIND, "첫 수집을 기다리는 중 · 단위" in t, "台積電" in t))
        return src(url, params)
    real = tr.sync
    monkeypatch.setattr(tr, "sync", lambda **k: real(get=get, now=NOW, limit=2, pause=0, **k))
    assert tr.main(["--sync"]) == 0
    assert seen[0] == (False, True, False)                          # 원천에 묻기도 전에 화면이 있다
    assert [s for s in seen if s[0]][0] == (True, False, True)      # 회사별 과거를 받기 전에 전 회사 숫자가 있다
