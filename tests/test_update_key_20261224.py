"""업데이트 배너 헛알림 제거(사용자 2026-12-24 "헛알림 없애고 배포") — 시세·생성시각만 바뀐 재생성은
열쇠가 그대로이고, 새 항목이 생겼을 때만 바뀐다. JS 는 node 로 실제 실행해 배너가 뜨는지를 잰다."""
import json
import re
import shutil
import subprocess

import pytest

import bot.dashboard as d
from bot import update_key as uk

BODY = "<html><body><p>{}</p></body></html>"


def _keys(root, stem):
    html = (root / f"{stem}.html").read_text(encoding="utf-8")
    k = json.loads(re.search(r"__updKey=(\"[^\"]+\");", html).group(1))
    return k, json.loads((root / f"{stem}.upd.json").read_text())["k"]


def test_price_only_change_keeps_the_key_and_new_item_changes_it(tmp_path):
    p = tmp_path / "m.html"
    assert uk.publish(p, BODY.format("코스피 1"), ["a"])
    k1, pub1 = _keys(tmp_path, "m")
    assert k1 == pub1
    assert uk.publish(p, BODY.format("코스피 2"), ["a"])          # 파일은 새로 쓴다(30분 자동 반영의 재료)
    assert _keys(tmp_path, "m") == (k1, k1)
    uk.publish(p, BODY.format("코스피 2"), ["a", "b"])
    k2, pub2 = _keys(tmp_path, "m")
    assert k2 == pub2 != k1
    for ids in (["b"], [], ["a", "b"]):                          # 창 밖으로 밀림 · 일시 수집 실패 · 되돌아옴
        uk.publish(p, BODY.format("코스피 2"), ids)
        assert _keys(tmp_path, "m") == (k2, k2), ids


def test_same_content_is_not_rewritten(tmp_path):
    p = tmp_path / "m.html"
    assert uk.publish(p, BODY.format("x"), []) is True
    assert uk.publish(p, BODY.format("x"), []) is False
    assert [f.name for f in tmp_path.iterdir() if f.name.endswith(".tmp")] == []


def test_two_processes_seeing_the_same_new_item_agree():
    st = uk.next_state({}, ["a"], "2026-12-24")
    assert uk.next_state(st, ["a", "b"], "2026-12-24")["k"] == uk.next_state(st, ["b", "a"], "2026-12-25")["k"]


def test_seen_items_expire_only_after_the_window():
    st = uk.next_state({}, ["a", "b"], "2026-12-01")
    mid = uk.next_state(st, ["b"], "2026-12-30")
    assert len(mid["seen"]) == 2
    late = uk.next_state(mid, ["b"], "2027-01-05")
    assert len(late["seen"]) == 1 and late["k"] == st["k"]


def test_board_without_ids_ignores_clock_text_only():
    a = "<p>데이터 적용시각 2026-12-24 21:00 KST · 점검 12-24 21:00 · 3시간 전 · CPI 3.1</p>"
    b = "<p>데이터 적용시각 2026-12-25 00:00 KST · 점검 12-25 00:00 · 1일 전 · CPI 3.1</p>"
    assert uk.content_id(a) == uk.content_id(b)
    assert uk.content_id(a) != uk.content_id(b.replace("3.1", "3.2"))


def test_key_failure_still_publishes_the_page(tmp_path, monkeypatch):
    monkeypatch.setattr(uk, "next_state", lambda *a: 1 / 0)
    p = tmp_path / "m.html"
    assert uk.publish(p, BODY.format("x"), ["a"])
    assert "__updKey" not in p.read_text(encoding="utf-8")       # 옛 방식(파일 시각) 배너로 물러난다


def test_corrupt_state_recovers(tmp_path):
    (tmp_path / ".m.seen.json").write_bytes(b"\xff{")
    uk.publish(tmp_path / "m.html", BODY.format("x"), ["a"])
    a, b = _keys(tmp_path, "m")
    assert a == b


def test_home_ids_cover_news_but_not_prices(monkeypatch):
    monkeypatch.setattr(d, "_load_latest_market_daily",
                        lambda a, k: {"_date": "2026-12-24", "_filename": f"{k}.json", "body": "x"})
    from bot import supply_chain_tracker as sc
    monkeypatch.setattr(sc, "load_store", lambda *a, **k: {"events": [{"added": "2026-12-24", "title": "T"}]})
    base = {"snapshot": {"KOSPI": 1}, "macro": {"ts": "1"}, "sector_movers": {"up": [1]},
            "research_kr": [{"code": "005930", "broker": "B", "title": "t1", "date": "12-24", "target": 1}],
            "research_kr_note": {"stale": True}, "earnings": [{"symbol": "AAPL", "date": "2027-01-28"}]}
    ids = d._home_update_ids(base)
    assert len(ids) == 5
    moved = {**base, "snapshot": {"KOSPI": 2}, "macro": {"ts": "2"}, "sector_movers": {"up": [2]},
             "research_kr_note": {}}
    assert d._home_update_ids(moved) == ids
    for k, row in (("research_kr", {"code": "000660", "title": "t2"}), ("research_us", {"symbol": "NVDA", "firm": "F"}),
                   ("earnings", {"symbol": "MSFT", "date": "2027-01-29"})):
        assert set(d._home_update_ids({**base, k: (base.get(k) or []) + [row]})) - set(ids), k


def _regen_home(monkeypatch, tmp_path, data):
    from bot import market_overview as mo
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(mo, "fetch_all_market_data", lambda: data)
    monkeypatch.setattr(d, "_render_market_page", lambda x: BODY.format(x["px"]))
    monkeypatch.setattr(d, "_render_asia_page", lambda x: BODY.format(x["px"]))
    d.regenerate_market_index()


def test_home_and_asia_wiring(monkeypatch, tmp_path):
    _regen_home(monkeypatch, tmp_path, {"px": 1})
    home, asia = _keys(tmp_path, "market"), _keys(tmp_path, "asia")
    _regen_home(monkeypatch, tmp_path, {"px": 2})
    assert "2" in (tmp_path / "market.html").read_text(encoding="utf-8")
    assert (_keys(tmp_path, "market"), _keys(tmp_path, "asia")) == (home, asia)
    _regen_home(monkeypatch, tmp_path, {"px": 2, "research_kr": [{"code": "1", "title": "새 리포트"}]})
    assert _keys(tmp_path, "market") != home and _keys(tmp_path, "asia") == asia


def test_dart_wiring(monkeypatch, tmp_path):
    day = {"2026-12-24": [{"rcept_no": "1", "detail": []}], "2026-12-23": [], "2026-12-20": []}
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(d, "_load_dart_feed_data", lambda days_back: day)
    n = iter(range(99))
    monkeypatch.setattr(d, "_render_dart_feed_page", lambda b: (BODY.format(f"생성 {next(n)}"), {}))
    seen = []
    for step in (None, ("2026-12-24", {"rcept_no": "1", "detail": ["시가총액: 1조"]}),
                 ("2026-12-24", {"rcept_no": "1", "detail": ["계약금액: 3억"]}),
                 ("2026-12-24", {"rcept_no": "2", "detail": []}),
                 ("2026-12-20", {"rcept_no": "0", "detail": []})):
        if step:
            day[step[0]].append(step[1])
        d.regenerate_dart_feed_index()
        seen.append(_keys(tmp_path, "dart_feed")[0])
    assert seen[0] == seen[1] and len({seen[1], seen[2], seen[3]}) == 3 and seen[3] == seen[4]


@pytest.mark.parametrize("page,regen,loader,mk", [
    ("valuechain", "regenerate_valuechain_index", "_load_valuechain_edges",
     lambda i: {"company": f"c{i}", "relation": "r", "target": "t", "source": "s", "date": "2026-12-24"}),
    ("blog", "regenerate_blog_index", "_load_blog_runs", None),
    ("reddit_insider", "regenerate_reddit_insider_index", "_load_reddit_insider_runs", None),
    ("daily_byte", "regenerate_daily_byte_index", "_load_daily_byte_runs", None),
])
def test_feed_pages_change_key_only_on_a_new_record(monkeypatch, tmp_path, page, regen, loader, mk):
    mk = mk or (lambda i: {"ts": f"2026-12-2{i}T09:00:00+09:00", "date": f"2026-12-2{i}", "_date": f"2026-12-2{i}",
                           "_path": f"/a/{i}.json", "_filename": f"{i}.json", "title": f"t{i}", "body": "b", "link": ""})
    rows = [mk(1)]
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(d, loader, lambda: list(rows))
    cost = [0.0]
    monkeypatch.setattr(d, "_kg_candidate_cost_usd", lambda *a, **k: (cost[0],) * 3)
    getattr(d, regen)()
    k1 = _keys(tmp_path, page)
    cost[0] = 5.0
    getattr(d, regen)()
    assert _keys(tmp_path, page) == k1
    rows.append(mk(2))
    getattr(d, regen)()
    assert _keys(tmp_path, page) != k1


_HARNESS = """
let now=1000, hidden=false, mtime='A', key='K1', status=200, reloads=0, tick=null, fetched=[], removed=0;
Date.now=()=>now;
const els={};
function el(){ return {style:{},children:[],appendChild(c){this.children.push(c); if(c.id)els[c.id]=c;},
  remove(){ delete els[this.id]; removed++; }}; }
globalThis.window=globalThis; window.scrollY=0; window.scrollTo=()=>{};
globalThis.location={pathname:'/market.html',search:'',reload(){reloads++;}};
globalThis.sessionStorage={getItem(){return null;},setItem(){},removeItem(){}};
globalThis.document={get hidden(){return hidden;},activeElement:null,addEventListener(){},querySelectorAll(){return [];},
  querySelector(){return null;},getElementById(i){return els[i]||null;},createElement:el,body:el()};
globalThis.setInterval=(f)=>{tick=f;}; globalThis.setTimeout=()=>{};
globalThis.fetch=async(u,o)=>{ fetched.push((o&&o.method||'GET')+' '+u);
  if(o&&o.method==='HEAD') return {ok:true,headers:{get(){return mtime;}}};
  return {ok:status===200,json:async()=>({k:key})}; };
const settle=()=>new Promise(r=>setImmediate(r));
async function step(){ tick(); for(let i=0;i<8;i++) await settle(); }
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_banner_js_pops_only_for_a_new_key(tmp_path):
    js = re.search(r"<script>(.*)</script>", d._UPDATE_BANNER_JS, re.S).group(1)
    scen = """
(async()=>{ for(let i=0;i<8;i++) await settle(); const out={}; const b=()=>!!els['upd-banner'];
  await step(); out.idle=b(); out.idleGets=fetched.filter(x=>x.startsWith('GET')).length;
  mtime='B'; await step(); out.priceOnly=b();
  mtime='C'; key='K2'; await step(); out.newItem=b();
  key='K3'; mtime='D'; await step(); els['upd-banner'].children[2].onclick(); out.closed=!b();
  mtime='E'; await step(); out.afterIgnore=b();
  key='K4'; mtime='F'; await step(); out.nextItem=b(); els['upd-banner'].children[2].onclick();
  status=404; key='K5'; mtime='G'; await step(); out.keyMissing=b(); out.early=reloads;
  now+=1800001; await step(); out.baseline=reloads;
  console.log(JSON.stringify(out)); })();
"""
    f = tmp_path / "t.js"
    f.write_text(_HARNESS + "window.__updKey='K1';window.__updKeyUrl='market.upd.json';\n" + js + scen, encoding="utf-8")
    r = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == {"idle": False, "idleGets": 0, "priceOnly": False, "newItem": True, "closed": True,
                                    "afterIgnore": False, "nextItem": True, "keyMissing": False, "early": 0, "baseline": 1}


def test_every_page_with_the_banner_is_published_with_a_key_or_compares_content():
    """배너를 넣는 함수가 페이지를 그냥 덮어쓰면(파일 시각만 바뀜) 헛알림이 돌아온다."""
    import ast
    from pathlib import Path
    own_compare = {"alpha_playbook.py", "daily_inst.py", "expert_view_page.py", "holdings_news.py",
                   "world_sector_pages.py"}                    # 자기 본문 비교로 같은 내용이면 안 쓴다
    bad, seen = [], set()
    for p in sorted(Path("bot").glob("*.py")):
        src = p.read_text(encoding="utf-8")
        if "_inject_update_banner(" not in src:
            continue
        for fn in ast.walk(ast.parse(src)):
            if not isinstance(fn, ast.FunctionDef):
                continue
            calls = {getattr(c.func, "id", getattr(c.func, "attr", "")) for c in ast.walk(fn) if isinstance(c, ast.Call)}
            if "_inject_update_banner" in calls:
                seen.add(p.name)
                if p.name not in own_compare and not calls & {"_publish_page", "_write_text_if_changed"}:
                    bad.append(f"{p.name}:{fn.name}")
    assert not bad, bad
    assert own_compare <= seen, "안 쓰는 예외가 남았다"
