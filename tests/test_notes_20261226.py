"""내 노트·일곱 걸음·오늘 챙길 것(TenQ 6단계) — 저장·연결·손볼 노트·한 부분 실패·화면."""
from __future__ import annotations

import ast
import json
import shutil
import sqlite3
import subprocess
import time
from datetime import date, datetime

import pytest

from bot import calls, earn_results as er, notes as n, notes_page as page, targets as tg, ticker_flow as tf

CO = {"sk하이닉스": "000660.KS", "마이크론": "MU", "엔비디아": "NVDA"}
TODAY = "2026-12-26"


@pytest.fixture(autouse=True)
def _alone(monkeypatch, tmp_path):
    for k in ("NOTES", "TARGETS", "EARN", "CALLS"):
        monkeypatch.setenv(f"TRADINGAGENTS_{k}_DB", str(tmp_path / k.lower() / "x.db"))
        (tmp_path / k.lower()).mkdir()
    monkeypatch.setenv("TRADINGAGENTS_LONGFIN", str(tmp_path / "lf"))
    monkeypatch.setattr("bot.memos._FILE", tmp_path / "memos.json")
    monkeypatch.setattr(tf, "_BOARD", {})
    monkeypatch.setattr("bot.data_qa.root", lambda: tmp_path / "pages")


def add(tk="NVDA", body="글", at="", **k):
    r = n.save({"tk": tk, "body": body, **k}, find=lambda s: CO.get(s.lower(), ""), quote=lambda t: {"price": 100., "currency": "USD"}, name=lambda t, q: {"NVDA": "엔비디아"}.get(t, t))
    assert r["ok"], r
    if at:
        with sqlite3.connect(n.db_path()) as con:
            con.execute("UPDATE note SET at=?, up=? WHERE id=?", (at, at, r["id"]))
    return r["id"]


def rep(con, tk, d, m="us", **k):
    d = {"m": m, "tk": tk, "d": d, "name": tk, **k}
    con.execute(f"INSERT INTO rep({','.join(d)}) VALUES({','.join('?' * len(d))})", list(d.values()))


# ── 저장 ─────────────────────────────────────────────────────────────
def test_a_note_keeps_the_price_and_day_it_was_written():
    i = add(body="[[SK하이닉스]] 먼저 #HBM", at="2026-12-01T09:00:00+09:00")
    n.save({"id": i, "body": "고친 글", "kind": "check", "due": "2026-12-27"}, find=lambda s: "")
    x, = n.listing(today=TODAY)
    assert (x["price"], x["cur"], x["name"], x["tk"]) == (100., "USD", "엔비디아", "NVDA") and x["at"] < x["up"] and x["body"] == "고친 글"
    assert (x["kind"], x["due"], x["ln"]) == ("check", "2026-12-27", [])                      # 고치면 연결도 다시 만든다
    n.save({"id": i, "body": "[[엔비디아]]", "kind": "think", "due": "2026-12-27"}, find=lambda s: CO[s])
    assert (n.listing()[0]["ln"], n.listing()[0]["due"]) == ([], "")                          # 자기 회사로는 잇지 않고, 기한은 '확인할 것' 에만


def test_bad_input_is_refused_with_a_reason():
    for d in ({"body": " "}, {"body": "x" * (n.MAX_BODY + 1)}, {"body": "x", "kind": "check", "due": "2026-13-40"}, {"id": "nope", "body": "x"}):
        r = n.save(d, find=lambda s: "")
        assert not r["ok"] and r["error"]
    assert not n.flag("nope", "gone", True)["ok"] and not n.flag("nope", "body", True)["ok"]
    assert not n.listing()


def test_a_failed_quote_still_saves_the_note():
    def no(*_a):
        raise RuntimeError("막힘")
    assert n.save({"tk": "NVDA", "body": "글"}, find=lambda s: "", quote=no, name=no)["ok"]
    assert n.listing()[0]["price"] is None and n.listing()[0]["name"] == "NVDA"


def test_deleted_notes_come_back_and_old_ones_go():
    i, j = add(body="하나"), add(body="둘")
    n.flag(i, "gone", True)
    assert not n.save({"id": i, "body": "지운 글 고치기"}, find=lambda s: "")["ok"]
    assert [x["body"] for x in n.listing()] == ["둘"] and [x["id"] for x in n.trash()] == [i]
    n.flag(i, "gone", False)
    assert len(n.listing()) == 2 and not n.trash()
    with sqlite3.connect(n.db_path()) as con:
        con.execute("UPDATE note SET gone='2026-01-01' WHERE id=?", (j,))
    add(body="셋")
    assert not n.trash() and len(n.listing()) == 2


def test_one_copy_a_day_and_only_the_latest_are_kept():
    add(body="첫 글")                                                                          # 저장 전이라 사본이 없다
    for d in range(1, 21):
        n.backup(f"2026-12-{d:02d}")
    fs = sorted((n.db_path().parent / "notes_backup").glob("*"))
    assert len(fs) == n.BACKUPS and fs[-1].name == "notes-2026-12-20.db"
    add(body="둘째 글")
    assert len(list((n.db_path().parent / "notes_backup").glob(f"notes-{n._now()[:10]}.db"))) == 1      # 저장이 스스로 사본을 남긴다
    n.backup("2026-12-20")
    with sqlite3.connect(fs[-1]) as con:
        assert con.execute("SELECT count(*) FROM note").fetchone()[0] == 1                    # 그날 첫 사본을 덮지 않는다


# ── 연결 ─────────────────────────────────────────────────────────────
def test_links_split_companies_and_topics():
    f = lambda s: CO.get(s.lower(), "")                                                       # noqa: E731
    assert n.links("[[SK하이닉스]] [[엔비디아]] [[새 회사]] #HBM #hbm #1 #하이브리드본딩. https://a.b/#frag", "NVDA", f) == [
        ("co", "000660.KS", "SK하이닉스"), ("tag", "새 회사", "새 회사"), ("tag", "hbm", "HBM"), ("tag", "하이브리드본딩", "하이브리드본딩")]


def test_a_pointed_company_sees_the_note_too():
    add(body="[[SK하이닉스]] 먼저")
    add("MU", "딴 얘기")
    assert [x["tk"] for x in n.listing("000660.KS")] == ["NVDA"] and [x["tk"] for x in n.listing("MU")] == ["MU"]


def test_korean_codes_share_one_name(monkeypatch):
    monkeypatch.setattr("bot.market.normalize_kr_ticker_suffix", lambda t: t.replace(".KS", ".KQ"))
    assert n.full("0015g0") == "0015G0.KQ" and n.full("nvda") == "NVDA" and n.full("7203.T") == "7203.T"


def test_find_co_takes_known_names_and_plain_tickers(monkeypatch):
    monkeypatch.setattr("bot.dashboard.resolve_name_to_ticker", lambda s: {"삼성전자": "005930.KS"}.get(s))
    assert [n.find_co(x) for x in ("삼성전자", "NVDA", "7203.T", "없는 회사", "hbm")] == ["005930.KS", "NVDA", "7203.T", "", ""]


# ── 손볼 노트 ─────────────────────────────────────────────────────────
def test_notes_that_need_a_hand():
    with er.connect() as con:
        rep(con, "NVDA", "2026-12-20")
        rep(con, "MU", "2026-12-01")
    old = add(body="옛 글 #a", at="2026-11-01T09:00:00+09:00")
    mid = add(body="그 뒤 글 #a", at="2026-12-05T09:00:00+09:00")
    mu = add("MU", "발표 뒤에 쓴 글", at="2026-12-10T09:00:00+09:00")
    due = add("MU", "곧 #a", kind="check", due="2026-12-29", at="2026-12-10T08:00:00+09:00")
    far = add("MU", "먼 일 #a", kind="check", due="2026-12-30", at="2026-12-09T08:00:00+09:00")
    fix = {x["id"]: x["fix"] for x in n.listing(today=TODAY)}
    assert fix == {old: [], mid: ["new"], mu: ["alone"], due: ["due"], far: []}               # 새 실적은 가장 최근 노트에만 붙는다
    n.flag(due, "done", True)
    assert {x["id"]: x["fix"] for x in n.listing(today=TODAY)}[due] == []
    add("NVDA", "[[마이크론]] 도")
    assert {x["id"]: x["fix"] for x in n.listing(today=TODAY)}[mu] == []                       # 누가 가리키면 외딴 노트가 아니다


def test_change_since_the_note_uses_a_later_close_only():
    with tg.connect() as con:
        con.execute("INSERT INTO px VALUES('us','NVDA','2026-12-24',120)")
    a, b = add(body="전 #a", at="2026-12-01T09:00:00+09:00"), add(body="뒤 #a", at="2026-12-25T09:00:00+09:00")
    g = {x["id"]: x["chg"] for x in n.listing(today=TODAY)}
    assert g[a] == pytest.approx(20) and g[b] is None


def test_a_broken_side_store_does_not_hide_the_notes(monkeypatch):
    add()
    monkeypatch.setattr(n, "reports", lambda: 1 / 0)
    monkeypatch.setattr(n, "closes", lambda s: 1 / 0)
    monkeypatch.setattr(n, "cards", lambda t: 1 / 0)
    d = page.api_list("NVDA")
    assert d["ok"] and len(d["notes"]) == 1 and d["cards"] == []


def test_card_memos_are_shown_with_their_company(tmp_path):
    (tmp_path / "memos.json").write_text(json.dumps({"analysis": {"NVDA|2026-11-01": {"text": "카드 메모", "updated": 1764500000}}, "screener": {"MU": {"text": "둘", "updated": 1}},
                                                     "dart": {"20261201000001": {"text": "공시 메모", "updated": 1}}, "blog": {"NVDA": {"text": "x", "updated": 1}}}))
    assert [(x["tk"], x["body"]) for x in n.cards()] == [("NVDA", "카드 메모"), ("MU", "둘")] and [x["tk"] for x in n.cards("MU")] == ["MU"]


def test_docs_reads_my_library_and_reports_what_it_missed(monkeypatch):
    monkeypatch.setattr("bot.calls.names_of", lambda t: ["엔비디아"])
    monkeypatch.setattr("bot.expert_library.find", lambda ns, since: ([{"title": f"글{i}", "arrived": "2026-12-01", "src": "RAG", "source": "내 RAG", "url": ""} for i in range(50)], {}, ["블로그(없음)"]))
    d = n.docs("NVDA")
    assert d["n"] == 50 and len(d["rows"]) == 40 and d["why"] == ["블로그(없음)"]
    monkeypatch.setattr("bot.calls.names_of", lambda t: [])
    assert not n.docs("ZZZZ")["ok"]


def test_check_only_reads(capsys):
    assert n.check() == 0 and not n.db_path().exists() and "❓" in capsys.readouterr().out
    add(body="#a")
    assert n.check() == 0 and "✅ 노트 1개" in capsys.readouterr().out


# ── 일곱 걸음 ─────────────────────────────────────────────────────────
def test_steps_on_empty_stores_say_so_and_make_nothing(tmp_path):
    d = {s["k"]: s for s in tf.steps("NVDA", date(2026, 12, 26))}
    assert list(d) == ["when", "said", "call", "fin", "goal", "cmp", "flow", "note"] and "읽지 못함" not in {s["t"] for s in d.values()}
    assert d["cmp"]["u"] == "compare.html#add=NVDA" and d["flow"]["bs"] == []
    assert not [p for k in ("notes", "earn", "calls", "targets") for p in (tmp_path / k).glob("*.db")]


def test_steps_read_each_store():
    with er.connect() as con:
        rep(con, "NVDA", "2026-12-20", eps_e=1., eps_a=1.2, p0=100., p1=103., hour="amc")
        con.execute("INSERT INTO due(m, tk, d) VALUES('us','NVDA','2026-12-29')")
        con.execute("INSERT INTO due(m, tk, d) VALUES('us','NVDA','2027-03-29')")
        con.execute("INSERT INTO due(m, tk, d) VALUES('us','NVDA','2026-12-01')")
    with calls.connect() as con:
        con.execute("INSERT INTO call VALUES('NVDA','2027Q3','av','2026-10-25',0,30,'')")
        con.execute("INSERT INTO brief VALUES('NVDA','2027Q3','av',0,?,'claude')", (json.dumps({"mood": {"k": "보통"}}),))
    add(at="2026-12-01T09:00:00+09:00")
    d = {s["k"]: s for s in tf.steps("NVDA", date(2026, 12, 26))}
    assert d["when"]["t"] == "12/29 3일 뒤" and (d["said"]["t"], d["said"]["c"]) == ("12/20 상회 · 주가 +3.0%", "up")
    assert d["call"]["t"] == "FY2027 3분기 · 보통" and d["note"]["t"] == "1개 · 최근 12/1 · 손볼 것 1"


def test_one_broken_step_leaves_the_rest(monkeypatch):
    monkeypatch.setattr(tg, "card", lambda t: 1 / 0)
    d = {s["k"]: s["t"] for s in tf.steps("NVDA")}
    assert d["goal"] == "읽지 못함" and len(d) == 8 and d["note"] == "아직 없음"


def test_boards_follow_the_page_files(tmp_path):
    f = tmp_path / "pages" / "ai_layer2.html"
    f.parent.mkdir()

    def put(cos, at):
        f.write_text("<script id='data' type='application/json'>" + json.dumps({"cos": cos}) + "</script>", encoding="utf-8")
        import os
        os.utime(f, (at, at))
    put([{"t": "NVDA", "s": "sales"}], 1000)
    assert tf.boards("NVDA") == [{"n": "AI 2층 칩", "t": "매출 발생", "u": "ai_layer2.html#c=NVDA"}] and tf.boards("MU") == []
    put([{"t": "MU", "s": "order"}], 2000)
    assert tf.boards("NVDA") == [] and tf.boards("MU")[0]["t"] == "수주·계약"
    (f.parent / "memory_cycle.html").write_text("<script id='data' type='application/json'>" + json.dumps({"d": {"verdict": "확장기", "firms": [{"t": "MU"}]}}) + "</script>", encoding="utf-8")
    assert {"n": "메모리 사이클", "t": "확장기", "u": "memory_cycle.html"} in tf.boards("MU")


# ── 홈 ───────────────────────────────────────────────────────────────
NOW = datetime(2026, 12, 26, 9, tzinfo=n.KST)


def test_my_day_keeps_to_my_companies_and_recent_days():
    with er.connect() as con:
        for tk, d in (("NVDA", "2026-12-24"), ("NVDA", "2026-12-10"), ("AAPL", "2026-12-24")):
            rep(con, tk, d, eps_e=1., eps_a=.9)
        for tk, d in (("MU", "2026-12-26"), ("MU", "2027-01-20"), ("AAPL", "2026-12-28"), ("000660", "2026-12-28")):
            con.execute("INSERT INTO due(m, tk, d, name) VALUES('us',?,?,?)", (tk, d, tk))
    with tg.connect() as con:
        for tk, d, f, t, t0 in (("NVDA", "2026-12-24", "KB", 210, 190), ("NVDA", "2026-12-23", "MS", 180, 200), ("NVDA", "2026-12-23", "GS", 230, 200), ("MU", "2026-12-24", "KB", 100, 100), ("MU", "2026-12-01", "MS", 120, 100), ("AAPL", "2026-12-24", "KB", 3, 2)):
            tg.put(con, "us", tk, {"d": d, "fk": f, "firm": f, "name": tk, "t": t, "t0": t0, "grade": "", "g0": "", "title": "", "url": ""})
    with calls.connect() as con:
        t = NOW.timestamp()
        for tk, q, fin, at in (("NVDA", "2027Q3", "2026-10-25", t), ("MU", "2026Q1", "2025-11-30", t), ("MU", "2027Q1", "2026-11-28", t - 9 * 86400), ("MU", "2026Q4", "2026-09-20", t), ("AAPL", "2026Q4", "2026-09-26", t)):
            con.execute("INSERT INTO call VALUES(?,?,'av',?,?,9,'')", (tk, q, fin, at))
    add("MU", "확인", kind="check", due="2026-12-20")
    d = tf.my_day(NOW, {"NVDA", "MU", "000660"})
    assert [(x["tk"], x["t"]) for x in d["soon"]] == [("MU", "오늘 발표"), ("000660", "12/28 발표(2일 뒤)")]
    assert [(x["tk"], x["t"], x["c"]) for x in d["said"]] == [("NVDA", "12/24 하회 -10.0%", "down")]
    assert [(x["tk"], x["t"], x["c"]) for x in d["goal"]] == [("NVDA", "목표가 상향 2곳 · 하향 1곳", "up")]
    assert [x["t"] for x in d["call"]] == ["새 컨콜 FY2027 3분기"]                              # 채워 넣은 지난 분기는 새 컨콜이 아니다
    assert [(x["t"], x["c"]) for x in d["note"]] == [("확인할 것(12/20까지): 확인", "down")] and not d["bad"]


def test_my_day_says_what_it_could_not_read(monkeypatch):
    assert tf.my_day(NOW, set())["bad"] == []                                                 # 저장분이 아직 없는 것은 실패가 아니다
    monkeypatch.setattr(n, "listing", lambda **k: 1 / 0)
    d = tf.my_day(NOW, {"NVDA"})
    assert d["ok"] and d["bad"] == ["노트"]


# ── 화면 ─────────────────────────────────────────────────────────────
def test_server_routes(monkeypatch):
    from bot import dashboard_server as ds
    out = []

    class H:
        headers = {"Content-Length": "0"}
        _reply_json = lambda self, c, d: out.append((c, d))                                   # noqa: E731
    h, go = H(), ds.DashboardHandler._handle_notes
    add()
    h.path = "/api/notes?ticker=nvda"
    go(h, "/api/notes")
    h.path = "/api/ticker_flow?ticker=NVDA"
    go(h, "/api/ticker_flow")
    h.path = "/api/ticker_flow"
    go(h, "/api/ticker_flow")
    assert [c for c, _ in out] == [200, 200, 400] and len(out[0][1]["notes"]) == 1 and len(out[1][1]["steps"]) == 8
    import io
    b = json.dumps({"do": "gone", "id": out[0][1]["notes"][0]["id"], "on": True}).encode()
    h.headers, h.rfile = {"Content-Length": str(len(b))}, io.BytesIO(b)
    go(h, None)
    assert out[-1] == (200, {"ok": True, "error": ""}) and not n.listing()
    h.headers = {"Content-Length": "999999"}
    go(h, None)
    assert out[-1][0] == 200 and "너무 길" in out[-1][1]["error"]
    src = ast.unparse(ast.parse(open(ds.__file__, encoding="utf-8").read()))
    assert "self._handle_notes(raw)" in src and "self._handle_notes(None)" in src


def test_ticker_page_and_home_carry_the_new_pieces():
    from bot import dashboard as d
    p = d._render_stock_info_html({"ticker": "NVDA", "date": TODAY, "stock_info": {"info": {"currentPrice": 1., "currency": "USD"}}})
    assert 'id="si-fl"' in p["tabs"] and p["tabs"].index('id="si-fl"') < p["tabs"].index("si-tab-bar") and 'data-pane="si-notes"' in p["tabs"]
    assert p["other_panes"].count('id="si-notes"') == 1
    src = ast.unparse(next(x for x in ast.parse(open(d.__file__, encoding="utf-8").read()).body if isinstance(x, ast.FunctionDef) and x.name == "_render_market_page"))
    assert "_my_day()" in src and "notes.html" in page.home()
    from bot.earn_results_page import bar
    assert "notes.html" in bar("compare.html")


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_late_panes_draw_again_after_the_second_load():
    """상세는 두 번 들어온다 — 첫 번째 때 연 탭이 '불러옵니다' 에 멈추지 않는다."""
    from bot import calls_page, earn_results_page, targets_page
    js = r"""
let L=[],tm=[];const mk=()=>({textContent:'탭을 열면',style:{},innerHTML:''});let E={};
global.window=global;global.location={hash:''};global.setTimeout=(f)=>{tm.push(f)};global.NOAH_TICKER='NVDA';global.innerHeight=900;
global.document={readyState:'complete',getElementById:i=>E[i]||null,querySelector:()=>null,addEventListener:(k,f)=>L.push([k,f])};
global.fetch=u=>Promise.resolve({json:()=>Promise.resolve({ok:true})});
const drawn=[];global.tgCard=(b)=>{b.done=1;drawn.push('tg')};global.erCard=(b)=>{b.done=1;drawn.push('er')};
const click=p=>L.filter(x=>x[0]==='click').forEach(x=>x[1]({target:{closest:s=>s.includes(p)?{}:null}}));
const run=async()=>{const t=tm;tm=[];t.forEach(f=>f());for(let i=0;i<9;i++)await null};
(async()=>{for(const src of [TG,ER])eval(src);await run();for(const k of [1,2]){E={'si-tg':mk(),'si-er':mk()};click('si-research');click('si-earnings');await run();click('si-research');await run();console.log(k,!!E['si-tg'].done,!!E['si-er'].done,drawn.length)}})()
"""
    js = js.replace("[TG,ER]", json.dumps([targets_page.PANE_JS, earn_results_page.PANE_JS]))
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
    assert r.stdout.split("\n")[:2] == ["1 true true 2", "2 true true 4"], r.stdout + r.stderr
    assert "if(D){st('');draw()}else load(" in calls_page.JS


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_scripts_parse():
    for s in (page._note_js(), page.STRIP_JS, page.PANE_JS, page.HOME_JS, page.JS):
        r = subprocess.run(["node", "--check", "-"], input=s, capture_output=True, text=True, timeout=60)
        assert not r.returncode, r.stderr


HARNESS = r"""
function el(){const o={H:{},_h:'',ta:{value:'',focus(){},setSelectionRange(){}},getAttribute(){return null},addEventListener(k,f){this.H[k]=f},scrollIntoView(){},querySelector(s){return s==='textarea'?this.ta:s==='[data-ntm]'?(this.m=this.m||{}):null}};
 Object.defineProperty(o,'innerHTML',{get(){return this._h},set(v){this._h=v;this.ta={value:'',focus(){},setSelectionRange(){}}}});return o}
global.window=global;const LS={};global.localStorage={getItem:k=>LS[k]||null,setItem:(k,v)=>{LS[k]=v},removeItem:k=>{delete LS[k]}};global.document={activeElement:null};global.location={href:''};
let posts=[],bad=false;const N=NOTES;global.fetch=(u,o)=>{if(o&&o.body){posts.push(JSON.parse(o.body));return bad?Promise.reject(1):Promise.resolve({json:()=>Promise.resolve({ok:true,id:'z'})})}return Promise.resolve({json:()=>Promise.resolve({ok:true,notes:N,cards:[],trash:[]})})};global.setTimeout=()=>0;
eval(SRC);const w=async()=>{for(let i=0;i<20;i++)await null};
const btn=(k,v,id)=>{const b={tagName:'BUTTON',getAttribute:a=>({'data-nt':k,'data-v':v,'data-id':id})[a]};return {target:{closest:()=>b}}};
(async()=>{const e=el(),a=new ntApp(e,{base:'../',tk:'NVDA'});await w();const out={html:e.innerHTML};
e.ta.value='쓰는 중';e.H.input({target:{getAttribute:()=>'body',value:'쓰는 중'}});out.draft=LS['nt:NVDA'];e.H.click(btn('kind','check'));out.kept=e.ta.value;out.due=e.innerHTML.includes('type="date"');
bad=true;e.H.click(btn('save'));await w();out.failed=[e.ta.value,LS['nt:NVDA'],e.m.textContent];bad=false;e.H.click(btn('save'));await w();out.after=[e.ta.value,LS['nt:NVDA']||''];
LS['nt:NVDA']='새 글 초안';e.H.click(btn('edit','','a1'));out.edit=e.ta.value;e.H.click(btn('save'));await w();out.back=e.ta.value;e.H.click(btn('gone','','a1'));await w();out.undo=e.innerHTML.includes('data-nt="undo"');out.posts=posts;console.log(JSON.stringify(out))})()
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_editor_never_loses_text():
    ns = [{"id": "a1", "tk": "NVDA", "name": "엔비디아", "kind": "think", "body": "<b>x</b> [[SK하이닉스]] [[새 회사]] #HBM #1 https://a.b/c#d", "due": "", "done": 0, "price": 100, "cur": "USD", "at": "2026-12-01T", "up": "2026-12-01T",
           "chg": -0.04, "ln": [["co", "000660.KS", "SK하이닉스"], ["tag", "새 회사", "새 회사"], ["tag", "hbm", "HBM"]], "fix": ["new"], "rep": "2026-12-20"}]
    r = subprocess.run(["node", "-e", HARNESS.replace("NOTES", json.dumps(ns)).replace("SRC", json.dumps(page._note_js()))], capture_output=True, text=True, timeout=60)
    assert r.stdout, r.stderr
    o = json.loads(r.stdout)
    h = o["html"]
    assert "<b>x</b>" not in h and "&lt;b&gt;x" in h and 'href="../lookup/000660.KS#notes">SK하이닉스' in h and 'data-v="새 회사">새 회사' in h and 'data-v="hbm">#HBM' in h
    assert '<a href="https://a.b/c#d"' in h and 'data-v="1"' not in h and ">0.0%" in h and "발표 뒤 안 고침 12/20" in h
    assert o["draft"] == "쓰는 중" and o["kept"] == "쓰는 중" and o["due"]
    assert o["failed"][:2] == ["쓰는 중", "쓰는 중"] and "서버가 답하지" in o["failed"][2] and o["after"] == ["", ""]
    assert o["back"] == "새 글 초안"                                                       # 고치는 동안에도 쓰다 만 새 글은 남는다
    assert o["edit"].startswith("<b>x</b>") and o["undo"] and [p["do"] for p in o["posts"]] == ["save", "save", "save", "gone"]
    assert o["posts"][1] | {} == {"do": "save", "id": "", "tk": "NVDA", "kind": "check", "due": "", "body": "쓰는 중"} and o["posts"][2]["id"] == "a1"
