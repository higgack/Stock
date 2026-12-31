"""🌏 한국 수출 화면 — `export_flow.html` 과 그 화면이 묻는 API(품목·나라·회사·검색).

첫 화면은 품목 요약만 싣고(가볍게), 고른 것의 자세한 값은 API 가 DB 에서 바로 읽어 준다 — 목록에 없는 HS 코드도 같은
경로로 그 자리에서 불러온다. 지역 금액을 회사 매출로 읽지 않도록 화면이 추정의 근거와 한계를 함께 적는다.
"""
from __future__ import annotations

import html
import json
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trade import export_flow as ef
from trade import factory_sites
from trade.archive_template import back_nav_html
from trade.export_catalog import ITEMS, SECTORS, refresh

log = logging.getLogger("trade.export_flow_page")
KST = timezone(timedelta(hours=9))
PAGE, MAP = "export_flow.html", "kr_regions.json"
_MAP_SRC = Path(__file__).parent / "data" / MAP


def _ym_kr(ym: str) -> str:
    return f"{ym[:4]}년 {int(ym[5:7])}월" if len(ym) == 7 else "—"


def payload(con) -> dict:
    refresh()
    ym = ef.latest(con)
    items = [s for it in ITEMS if ym and (s := ef.summary(con, it, ym))]
    chk = con.execute("SELECT v FROM meta WHERE k='checked'").fetchone()
    sites = factory_sites.load()
    return {"ym": ym, "items": items, "sectors": list(SECTORS), "total": len(ITEMS), "checked": chk[0] if chk else "",
            "countries": ef.countries(con, ym)[:80] if ym else [],
            "companies": sorted({c for i in ITEMS for c in i.companies}),
            "sites": sum(bool(e.get("sites")) for e in sites.values())}


def render(con) -> str:
    from bot.ideas import CSS as BOX
    from bot.ideas import panel
    d = payload(con)
    now = datetime.now(KST)
    when = f"{_ym_kr(d['ym'])} 확정치" if d["ym"] else "첫 수집을 기다리는 중"
    chk = f" · 원천 확인 {d['checked'][5:16].replace('T', ' ')} KST" if d["checked"] else ""
    data = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'><title>🌏 한국 수출</title>"
            f"<style>{CSS}{BOX}</style></head><body>{THEME_JS}<div class='wrap'>{back_nav_html()}"
            f"<h1>🌏 한국 수출</h1><p class='sub'>{html.escape(when)} · 관세청{html.escape(chk)} · 매월 15일 무렵 전월치가 나옵니다</p>"
            "<div class='find'><input id='q' type='search' autocomplete='off' "
            "placeholder='품목 · 나라 · 회사 · HS코드 (예: 변압기, 미국, 삼양식품, 850423)' aria-label='검색'>"
            "<div id='hits' class='hits' hidden></div></div>"
            + panel("export", up="../") + GUIDE +
            "<div class='cols'><aside id='side'></aside><main id='main'></main></div>"
            f"<div class='asof-ftr'>품목 {len(d['items'])}/{d['total']}개 · 공장 위치를 읽은 회사 {d['sites']}곳 · "
            f"페이지 생성 {now:%Y-%m-%d %H:%M} KST</div></div>"
            f"<script id='data' type='application/json'>{data}</script><script>{JS}</script></body></html>")


def regenerate(out_dir: Path | None = None) -> Path:
    d = out_dir or ef.db_path().parent / "dashboard"
    d.mkdir(parents=True, exist_ok=True)
    con = ef.connect()
    try:
        text = render(con)
    finally:
        con.close()
    m = d / MAP
    if not m.exists() or m.read_bytes() != _MAP_SRC.read_bytes():
        shutil.copyfile(_MAP_SRC, m)
    tmp = d / (PAGE + ".tmp")
    tmp.write_text(text, "utf-8")
    os.replace(tmp, d / PAGE)
    return d / PAGE


# ── API ──────────────────────────────────────────────────────────────
def _read(fn) -> dict:
    con = ef.connect()
    try:
        ym = ef.latest(con)
        if not ym:
            return {"ok": False, "why": "아직 첫 수집이 끝나지 않았습니다. 잠시 뒤 다시 열어 주십시오."}
        return {"ok": True, **fn(con, ym)}
    finally:
        con.close()


def api_item(key: str) -> dict:
    try:
        it = ef.item_of(key)
    except KeyError:
        return {"ok": False, "why": f"HS 코드 {key} 를 찾지 못했습니다(4·6·10자리)."}
    st = ef.ensure(key)

    def fn(con, ym):
        d = ef.detail(con, it, ym)
        names = d["companies"] or _guess(it)
        sites = factory_sites.load()
        near = factory_sites.link(names, sites, factory_sites.listed())
        for r in d["region"]["rows"]:
            hit = near.get(r["id"]) or {}
            r["f"], r["h"], r["s"] = hit.get("f", []), hit.get("h", []), hit.get("s", [])
        return d | {"unread": factory_sites.unread(names, sites), "companies": names, "pending": st["pending"], "note": st["why"]}
    return _read(fn)


def _guess(it) -> list[str]:
    """목록 밖 품목 — 레포의 품목→상장사 표가 공식 품명으로 아는 회사."""
    from trade.mti_companies import companies_for
    return companies_for(it.name.split(" › ")[-1])


def api_country(cc: str) -> dict:
    return _read(lambda con, ym: ef.by_country(con, cc.upper()[:2], ym))


def api_company(name: str) -> dict:
    """회사 — 공장이 있는 지역에서 그 회사 품목이 얼마나 나갔나(지역 전체 금액이지 회사 몫이 아니다)."""
    e = factory_sites.load().get(name) or {}
    mine = [i for i in ITEMS if name in i.companies]
    if not mine:
        return {"ok": False, "why": f"'{name}' 은(는) 목록 품목의 후보 회사가 아닙니다."}

    def fn(con, ym):
        rows = []
        for it in mine:
            reg = ef.regions(con, it, ym)
            got = {r["id"]: r for r in reg["rows"]}
            for rid, s in (e.get("sites") or {}).items():
                if rid in got:
                    rows.append({"key": it.key, "item": it.name, "id": rid, "why": s["why"], **{k: got[rid][k] for k in ("usd", "py", "y12", "py12", "spark")}})
        rows.sort(key=lambda r: -r["y12"])
        return {"name": name, "ym": ym, "code": e.get("code", ""), "hq": e.get("hq", ""), "report": e.get("report", ""), "rcept": e.get("rcept", ""),
                "sites": [{"id": k, "why": v["why"]} for k, v in (e.get("sites") or {}).items()], "why": e.get("why", "") if e else "아직 사업보고서를 읽지 않았습니다",
                "items": [ef.summary(con, i, ym) or {"key": i.key, "name": i.name} for i in mine], "rows": rows}
    return _read(fn)


def api_search(q: str) -> dict:
    """공식 HS 품명 17,000여 개에서 찾는다(목록 품목·나라·회사는 화면이 스스로 찾는다)."""
    from trade.hs_names import load_hs_names
    s = q.replace(" ", "").replace(".", "").replace("-", "").lower()
    if len(s) < 2:
        return {"ok": True, "rows": []}
    names = load_hs_names()
    if s.isdigit():
        hit = [k for k in names if k.startswith(s) and len(k) in (4, 6, 10)]
        if hit and len(s) in (4, 6) and s not in names:         # 이름표에 묶음 줄이 없어도 묶음째 볼 수 있게
            hit.append(s)
        hit.sort(key=lambda k: (len(k), k))
    else:
        hit = [k for k, n in names.items() if len(k) in (4, 6, 10) and s in n.replace(" ", "").lower()]
        hit.sort(key=lambda k: (len(names[k]), k))

    return {"ok": True, "rows": [{"hs": k, "name": (ef.hs_label(k) or ef.item_of(k).name + " 등")[:90]} for k in hit[:30]]}


THEME_JS = ("<script>function applyDarkMode(){var h=(new Date().getUTCHours()+9)%24;document.body.classList.toggle('dark',h>=19||h<7);}"
            "applyDarkMode();setInterval(applyDarkMode,60000);</script>")

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>금액</b>은 관세청 월별 확정치(달러)입니다. 관세청이 지난 달 숫자도 고치므로 새 달이 나오면 최근 12개월을 다시 받습니다.</li>
<li><b>나라</b>는 도착지 기준입니다. 비교는 모두 전년 같은 기간입니다.</li>
<li><b>지역</b>은 수출신고서의 <b>제조장소 우편번호</b> 기준입니다. HS 6자리까지만 나와 품목보다 넓은 묶음일 수 있고, 그때는 화면이 무엇이 함께 들어 있는지 적습니다.</li>
<li><b>회사</b>는 사업보고서에 적힌 공장 주소와 지역을 이은 <b>추정</b>입니다. 그 지역 금액에는 비상장사·협력사 물량도 들어 있어 회사 매출과 같지 않습니다. 방향을 먼저 보는 용도로 쓰십시오.</li>
<li>🏭 후보 회사의 공장이 한 곳 · 🏘 여러 곳 · 🏢 공장은 못 찾고 본사만 있는 지역 · 🔎 후보 회사와 <b>업종이 같은</b> 다른 상장사가 있는 지역(그 품목을 만드는지는 확인하지 않았습니다)입니다.</li>
<li>공장이 다른 곳에 있어도 <b>본사 주소로 잡히기도 합니다</b>. 그래서 공장이 없는 도시가 위에 올 수 있습니다.</li>
<li>인천 중구·동구와 서구는 2026년 7월 행정구역이 나뉘어 전년과 비교할 수 있게 묶어서 보여 줍니다. 광주·전남은 옛 이름으로 이었습니다.</li>
<li>목록에 없는 품목은 HS코드나 품명으로 찾으면 그 자리에서 관세청에 물어 옵니다. 지역까지 1분 안쪽입니다.</li></ul></details>"""

CSS = """
:root{--bg:#f7f8f9;--card:#fff;--border:#e4e5e9;--text:#282a30;--strong:#16171a;--muted:#5f6570;--accent:#3f51c4;--row:#eef0f2;
--up:#c4161c;--down:#0a58d8;--bar:#8d9ccb;--hot:#8f5c00;--land:#e3e7f1;--line:#b9c1d6;--sel:#eceffb}
body.dark{--bg:#0b0c0e;--card:#141518;--border:#26272b;--text:#e2e3e6;--strong:#f7f8f8;--muted:#9aa0a9;--accent:#9aa2f0;--row:#1f2023;
--up:#ef6b6f;--down:#6ea6fb;--bar:#5a6da8;--hot:#e0a94a;--land:#1a2136;--line:#35426b;--sel:#1d2135}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 'Inter',-apple-system,'Apple SD Gothic Neo','Pretendard',sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1380px;margin:0 auto;padding:20px 16px 56px}
.nav{font-size:13px;margin-bottom:14px}.nav a{color:var(--accent);text-decoration:none}
h1{font-size:22px;margin:0 0 4px;color:var(--strong)}h2{font-size:15px;margin:0;color:var(--strong)}
.sub{color:var(--muted);font-size:13px;margin:0 0 14px}
.find{position:relative;margin-bottom:10px}
.find input{width:100%;padding:11px 14px;font-size:15px;color:var(--text);background:var(--card);border:1px solid var(--border);border-radius:10px}
.find input:focus{outline:2px solid var(--accent);outline-offset:-1px}
.hits{position:absolute;z-index:9;left:0;right:0;top:46px;max-height:380px;overflow:auto;background:var(--card);border:1px solid var(--border);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.22)}
.hits button{display:flex;gap:10px;width:100%;padding:9px 14px;text-align:left;border:0;background:none;color:var(--text);font:inherit;cursor:pointer}
.hits button:hover,.hits button:focus{background:var(--sel);outline:0}
.hits small{color:var(--muted);min-width:78px;flex:none}
.guide{font-size:13px;margin-bottom:14px;color:var(--muted)}.guide summary{cursor:pointer;color:var(--accent)}.guide li{margin:3px 0}.guide b{color:var(--text)}
.cols{display:grid;grid-template-columns:330px minmax(0,1fr);gap:14px;align-items:start}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:14px}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:8px;overflow:hidden}
.seg button{border:0;background:none;color:var(--muted);font:inherit;font-size:12.5px;padding:5px 10px;cursor:pointer}
.seg button.on{background:var(--accent);color:var(--card);font-weight:600}
.hd{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px}
.hd .segs{display:flex;gap:8px;flex-wrap:wrap}
#side .card{padding:12px 0 6px}#side .hd{padding:0 12px}
.sec{width:100%;display:flex;justify-content:space-between;gap:8px;padding:8px 12px;border:0;border-top:1px solid var(--row);background:none;color:var(--strong);font:inherit;font-weight:650;cursor:pointer;text-align:left}
.sec span:last-child{font-weight:500}
.it{width:100%;display:grid;grid-template-columns:minmax(0,1fr) 56px 62px 60px;gap:6px;align-items:center;padding:6px 12px;border:0;background:none;color:var(--text);font:inherit;font-size:13px;text-align:left;cursor:pointer}
.it:hover{background:var(--row)}.it.on{background:var(--sel);box-shadow:inset 3px 0 var(--accent)}
.it b{font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.it i{font-style:normal;text-align:right;font-variant-numeric:tabular-nums}
.up{color:var(--up)}.down{color:var(--down)}.flat{color:var(--muted)}
.top{display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap}
.top h2{font-size:22px}.top .hs{color:var(--muted);font-size:12.5px;margin-top:2px}
.big{font-size:34px;font-weight:300;color:var(--strong);line-height:1.1;text-align:right}.big small{font-size:14px;font-weight:500}
.stats{display:flex;flex-wrap:wrap;gap:8px 26px;margin-top:12px;padding-top:12px;border-top:1px solid var(--row)}
.stats div{font-size:15px;font-weight:650}.stats small{display:block;font-size:12px;font-weight:400;color:var(--muted)}
.chart{width:100%;height:300px;display:block;touch-action:pan-y}
.read{font-size:13px;color:var(--muted);min-height:20px;margin-bottom:4px}.read b{color:var(--strong)}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 14px;align-items:start}
.two.wide{grid-template-columns:minmax(0,1.35fr) minmax(0,1fr)}.two>[hidden]+.card{grid-column:1/-1}
table{width:100%;border-collapse:collapse;font-size:13px}
th{color:var(--muted);font-weight:500;font-size:12px;text-align:right;padding:5px 6px;border-bottom:1px solid var(--border)}
td{padding:6px;text-align:right;border-bottom:1px solid var(--row);font-variant-numeric:tabular-nums;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
td small{display:block;color:var(--muted);font-size:11.5px;line-height:1.35}
tr.pick{cursor:pointer}tr.pick:hover,tr.hov{background:var(--sel)}
.scroll{overflow-x:auto}
.more{border:0;background:none;color:var(--accent);font:inherit;font-size:13px;cursor:pointer;padding:8px 6px}
.link{border:0;background:none;padding:0;color:var(--accent);font:inherit;cursor:pointer;text-align:left}
.map{width:100%;max-height:820px;display:block}
.map path{fill:var(--land);stroke:var(--line);stroke-width:.45}
.map path.has{cursor:pointer}.map path.hov{stroke:var(--strong);stroke-width:1.2}
.map text{font-size:13.5px;fill:var(--strong);paint-order:stroke;stroke:var(--card);stroke-width:3px;stroke-linejoin:round;pointer-events:none}
.map .co{font-size:11.5px;fill:var(--hot)}
.map .py{fill:var(--accent);opacity:.55;pointer-events:none}.map .add{fill:var(--hot);opacity:.95;pointer-events:none}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin:6px 0}
.dot{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:0}
.dot.a{background:var(--accent);opacity:.55}.dot.b{background:var(--hot)}
.note{font-size:12.5px;color:var(--muted);margin:8px 0 0}.warn{color:var(--hot)}
.empty{padding:36px 0;text-align:center;color:var(--muted)}
.asof-ftr{margin:14px 0 4px;font-size:11px;color:var(--muted);text-align:center}
@media(max-width:1180px){.two,.two.wide{grid-template-columns:minmax(0,1fr)}}
@media(max-width:820px){.cols{grid-template-columns:1fr}#side .list{max-height:330px;overflow:auto}#main{order:-1}.big{text-align:left}.wrap{padding:14px 12px 40px}}
"""

JS = r"""
(function(){
'use strict';
var D=JSON.parse(document.getElementById('data').textContent),$=function(s,r){return (r||document).querySelector(s)};
var S={sort:'sector',open:{},cur:null,metric:'usd',span:'all',cby:'add',cterm:'m',rterm:'m',call:false,rall:false},MAP=null,seq=0;
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function money(v){if(v==null)return '—';var a=Math.abs(v),s=v<0?'−':'';if(a>=1e10)return s+(a/1e8).toFixed(0).replace(/\B(?=(\d{3})+$)/g,',')+'억$';
 if(a>=1e8)return s+(a/1e8).toFixed(a>=1e9?1:2)+'억$';if(a>=1e4)return s+Math.round(a/1e4).toLocaleString()+'만$';return s+Math.round(a).toLocaleString()+'$'}
function plus(v){return v==null?'—':(v>0?'+':'')+money(v)}
function rate(a,b){return b?(a-b)/b*100:null}
function pct(p,isNew){if(p==null)return isNew?'<span class="up">신규</span>':'<span class="flat">—</span>';
 var t=Math.abs(p)>=1000?Math.round(p).toLocaleString():p.toFixed(1);return '<span class="'+(p>0?'up':p<0?'down':'flat')+'">'+(p>0?'+':'').concat(t).replace('-','−')+'%</span>'}
function sgn(v){return v>0?'up':v<0?'down':'flat'}
function ymk(m){return m.slice(0,4)+'년 '+(+m.slice(5))+'월'}
function spark(a,w,h){var m=Math.max.apply(null,a.concat([1])),n=a.length;if(n<2)return '';
 return '<svg width="'+w+'" height="'+h+'" aria-hidden="true"><polyline fill="none" stroke="var(--hot)" stroke-width="1.4" points="'+a.map(function(v,i){return (i/(n-1)*(w-2)+1).toFixed(1)+','+(h-2-v/m*(h-4)).toFixed(1)}).join(' ')+'"/></svg>'}
function api(p){return fetch('api/'+p,{credentials:'include',cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json()})}
function seg(id,opts,cur){return '<span class="seg" data-seg="'+id+'">'+opts.map(function(o){return '<button type="button" data-v="'+o[0]+'"'+(o[0]===cur?' class="on" aria-pressed="true"':' aria-pressed="false"')+'>'+o[1]+'</button>'}).join('')+'</span>'}
function go(h){if(location.hash==='#'+h)route();else location.hash=h}

/* 왼쪽 목록 */
function side(){
 var by=S.sort,h='<div class="card"><div class="hd"><h2>품목</h2>'+seg('sort',[['sector','업종'],['usd','금액'],['add','증가액'],['yoy','증가율']],by)+'</div><div class="list">';
 function row(i){return '<button type="button" class="it'+(S.cur===i.key?' on':'')+'" data-item="'+esc(i.key)+'"><b title="'+esc(i.name)+'">'+esc(i.name)+'</b>'+spark(i.spark.slice(-12),54,18)+'<i>'+(i.usd==null?'—':money(i.usd))+'</i><i>'+(by==='add'?'<span class="'+sgn(i.add)+'">'+plus(i.add)+'</span>':pct(i.yoy))+'</i></button>'}
 if(by==='sector'){D.sectors.forEach(function(s){var it=D.items.filter(function(i){return i.sector===s});if(!it.length)return;
   var u=0,p=0;it.forEach(function(i){if(i.usd!=null&&i.add!=null){u+=i.usd;p+=i.usd-i.add}else u+=i.usd||0});
   it.sort(function(a,b){return (b.usd||0)-(a.usd||0)});var on=S.open[s];
   h+='<button type="button" class="sec" data-sec="'+esc(s)+'" aria-expanded="'+!!on+'"><span>'+(on?'▾ ':'▸ ')+esc(s)+'</span><span>'+money(u)+' '+pct(rate(u,p))+'</span></button>';
   if(on)h+=it.map(row).join('')})}
 else{var it=D.items.filter(function(i){return i[by]!=null&&(by!=='yoy'||i.usd>=5e6)});it.sort(function(a,b){return b[by]-a[by]});h+=it.map(row).join('')}
 h+='</div>'+(by==='yoy'?'<p class="note" style="padding:0 12px">월 수출 500만 달러 이상만 보여 줍니다.</p>':'')+'</div>';
 if(!D.items.length)h='<div class="card"><p class="empty">첫 수집을 기다리는 중입니다.</p></div>';
 $('#side').innerHTML=h}

/* 막대 그림 */
function chart(d){
 var a=d.series;if(S.span!=='all'){var n=S.span==='5'?60:24;a=a.slice(-n)}
 var v=a.map(function(r){return S.metric==='usd'?r[1]:S.metric==='kg'?r[2]:(r[2]?r[1]/r[2]:0)}),m=Math.max.apply(null,v.concat([0]))||1;
 var W=Math.max(300,$('#bars').clientWidth||900),H=300,L=52,B=22,w=(W-L)/a.length,h='';
 function lab(x){return S.metric==='usd'?money(x):S.metric==='kg'?ton(x):x.toFixed(x>=100?0:2)+'$'}
 [0,.5,1].forEach(function(t){var y=8+(H-B-8)*(1-t);h+='<line x1="'+L+'" x2="'+W+'" y1="'+y+'" y2="'+y+'" stroke="var(--row)"/><text x="'+(L-6)+'" y="'+(y+4)+'" text-anchor="end" font-size="11" fill="var(--muted)">'+lab(m*t)+'</text>'});
 a.forEach(function(r,i){var bh=(H-B-8)*v[i]/m;h+='<rect data-i="'+i+'" x="'+(L+i*w+w*.12).toFixed(2)+'" y="'+(H-B-bh).toFixed(2)+'" width="'+(w*.76).toFixed(2)+'" height="'+Math.max(bh,0).toFixed(2)+'" fill="var('+(i>=a.length-12?'--hot':'--bar')+')"/>';
  if(r[0].slice(5)==='01'&&(a.length<=60||+r[0].slice(0,4)%(W<500?4:2)===(W<500?3:1)))h+='<text x="'+(L+i*w).toFixed(1)+'" y="'+(H-6)+'" font-size="11" fill="var(--muted)">'+r[0].slice(0,4)+'</text>'});
 var box=$('#bars');box.innerHTML='<svg class="chart" viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" role="img" aria-label="월별 수출 막대">'+h+'</svg>';
 var by={};d.series.forEach(function(r){by[r[0]]=r});
 function read(i){var r=a[i],p=by[(+r[0].slice(0,4)-1)+r[0].slice(4)]||[0,0,0],up=r[2]?r[1]/r[2]:null,pp=p[2]?p[1]/p[2]:null;
  $('#read').innerHTML='<b>'+ymk(r[0])+'</b> · '+money(r[1])+' '+pct(rate(r[1],p[1]))+' · '+ton(r[2])+' '+pct(rate(r[2],p[2]))+(up?' · '+up.toFixed(2)+'$/kg '+pct(rate(up,pp)):'')}
 function at(e){var b=box.firstChild.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*W;read(Math.max(0,Math.min(a.length-1,Math.floor((x-L)/w))))}
 box.onpointermove=at;box.onpointerdown=at;box.onpointerleave=function(){read(a.length-1)};if(a.length)read(a.length-1)}
function ton(k){return k>=1e7?(k/1e6).toLocaleString(undefined,{maximumFractionDigits:1})+'천톤':k>=1e3?Math.round(k/1e3).toLocaleString()+'톤':Math.round(k).toLocaleString()+'kg'}

/* 품목 화면 */
var CUR=null;
function item(d){
 CUR=d;var s=d.sum,m=$('#main');
 if(!s){m.innerHTML='<div class="card"><p class="empty">'+(d.pending?'관세청에서 받는 중입니다. 처음 여는 품목은 20초쯤 걸립니다.':d.note?esc(d.note):'이 품목은 아직 받지 못했습니다. 다음 동기화가 받습니다.')+'</p></div>';return}
 var late=s.usd==null;
 m.innerHTML='<div class="card"><div class="top"><div><h2>'+esc(d.name)+'</h2><div class="hs">HS '+d.hs.map(esc).join(' · ')+' · '+esc(d.sector)+'</div></div><div><div class="hs" style="text-align:right">'+ymk(d.ym)+'</div><div class="big">'+(late?'—':money(s.usd))+'</div></div></div>'
 +(late?'<p class="note">'+ymk(d.ym)+' 수출이 없습니다. 마지막 수출은 '+ymk(s.last)+'입니다.</p>':'')
 +'<div class="stats"><div><small>전년 같은 달</small>'+pct(s.yoy)+'</div><div><small>전월</small>'+pct(s.mom)+'</div><div><small>최근 3개월(전년비)</small>'+pct(s.m3)+'</div><div><small>역대 최대 '+esc(s.peak)+'</small>'+(s.peak===d.ym?'이번 달':pct(s.peak_gap))+'</div><div><small>단가</small>'+(s.price==null?'—':s.price.toFixed(2)+'$/kg')+'</div></div></div>'
 +'<div class="two wide"><div class="card"><div class="hd"><h2>월별 수출</h2><div class="segs">'+seg('metric',[['usd','금액'],['kg','물량'],['price','단가']],S.metric)+seg('span',[['all','2015년부터'],['5','5년'],['2','2년']],S.span)+'</div></div><div id="read" class="read"></div><div id="bars"></div><p class="note">노란 막대가 최근 12개월입니다. 품목 코드가 새로 생긴 해 이전은 비어 있습니다.</p></div><div class="card" id="ctry"></div></div>'
 +'<div class="two"><div class="card" id="mapc"></div><div class="card" id="regs"></div></div>';
 chart(d);ctry(d);regs(d)}
function term(r,t){return t==='m'?[r.usd,r.py]:[r.y12,r.py12]}
function ctry(d){
 var t=S.cterm,rows=d.countries.map(function(r){var v=term(r,t);return {r:r,a:v[0],b:v[1]}}).filter(function(x){return x.a||x.b}),tot=0;
 rows.forEach(function(x){tot+=x.a});
 rows.sort(S.cby==='usd'?function(x,y){return y.a-x.a}:function(x,y){return Math.abs(y.a-y.b)-Math.abs(x.a-x.b)});
 var n=rows.length;if(S.cby==='add'){rows=rows.slice(0,S.call?n:12);rows.sort(function(x,y){return (y.a-y.b)-(x.a-x.b)})}else if(!S.call)rows=rows.slice(0,12);
 var st=d.country_state,h='<div class="hd"><h2>나라별</h2><div class="segs">'+seg('cterm',[['m',(+d.ym.slice(5))+'월'],['y','12개월']],t)+seg('cby',[['add','변화 큰 순'],['usd','금액순']],S.cby)+'</div></div>';
 if(st.s==='none')h+='<p class="empty">'+(st.why?'나라별 자료를 받지 못했습니다: '+esc(st.why):'나라별 자료를 아직 받지 않았습니다.')+'</p>';
 else{h+='<div class="scroll"><table><tr><th>나라</th><th>수출액</th><th>비중</th><th>증감</th><th>전년비</th></tr>'+rows.map(function(x){return '<tr class="pick" data-cc="'+esc(x.r.cc)+'"><td><button type="button" class="link">'+esc(x.r.name)+'</button></td><td>'+money(x.a)+'</td><td>'+(tot?(x.a/tot*100).toFixed(1)+'%':'—')+'</td><td class="'+sgn(x.a-x.b)+'">'+plus(x.a-x.b)+'</td><td>'+pct(rate(x.a,x.b),x.a>0)+'</td></tr>'}).join('')+'</table></div>';
  if(n>12)h+='<button type="button" class="more" data-more="call">'+(S.call?'줄이기':n+'개 나라 모두 보기')+'</button>';
  if(st.s==='old')h+='<p class="note warn">나라별 자료가 아직 '+ymk(d.ym)+'까지 오지 않았습니다.'+(st.why?' '+esc(st.why):'')+'</p>'}
 $('#ctry').innerHTML=h}
function few(a,n){return a.slice(0,n).join(', ')+(a.length>n?' 외 '+(a.length-n)+'곳':'')}
function who(r){var o=[];if(r.f.length)o.push((r.f.length>1?'🏘 ':'🏭 ')+few(r.f,3));if(r.h.length)o.push('🏢 '+few(r.h,3)+' 본사');if(!o.length&&r.s.length)o.push('🔎 같은 업종: '+few(r.s,3));return o.map(esc).join('<br>')}
function regs(d){
 var g=d.region,t=S.rterm,box=$('#regs'),mp=$('#mapc'),h='<div class="hd"><h2>지역별</h2>'+seg('rterm',[['m',(+d.ym.slice(5))+'월'],['y','12개월']],t)+'</div>';
 mp.hidden=true;
 if(d.pending){box.innerHTML=h+'<p class="empty">지역별 자료를 관세청에서 받는 중입니다. 20초쯤 걸립니다.</p>';return}
 if(g.bad){box.innerHTML=h+'<p class="empty">지역 합이 전국 금액과 맞지 않아('+Math.round(g.cover*100)+'%) 싣지 않았습니다.</p>';return}
 if(!g.rows.length){box.innerHTML=h+'<p class="empty">'+(g.state.why?'지역별 자료를 받지 못했습니다: '+esc(g.state.why):g.state.s==='ok'?'이 품목은 지역별 수출이 없습니다.':'지역별 자료를 아직 받지 않았습니다.')+'</p>';return}
 var rows=g.rows.map(function(r){var v=term(r,t);return {r:r,a:v[0],b:v[1]}}).filter(function(x){return x.a||x.b});rows.sort(function(x,y){return y.a-x.a});
 var n=rows.length,show=S.rall?rows:rows.slice(0,12);
 h+='<div class="scroll"><table><tr><th>지역</th><th>수출액</th><th>증감</th><th>전년비</th></tr>'+show.map(function(x){var k=who(x.r);return '<tr data-rid="'+esc(x.r.id)+'"><td>'+esc(x.r.id)+(k?'<small>'+k+'</small>':'')+'</td><td>'+money(x.a)+'</td><td class="'+sgn(x.a-x.b)+'">'+plus(x.a-x.b)+'</td><td>'+pct(rate(x.a,x.b),x.a>0)+'</td></tr>'}).join('')+'</table></div>';
 if(n>12)h+='<button type="button" class="more" data-more="rall">'+(S.rall?'줄이기':n+'개 지역 모두 보기')+'</button>';
 h+='<p class="note">HS 6자리 기준: '+g.hs6.map(function(x){return esc(x[0]+(x[1]?' '+(x[1].length>24?x[1].slice(0,24)+'…':x[1]):''))}).join(' · ')+(g.exact?'':' — 이 품목보다 넓은 묶음입니다')+'. 이 품목 금액의 '+Math.round(g.share*100)+'%를 덮습니다'+(g.cover!=null?' · 지역 합은 전국의 '+Math.round(g.cover*100)+'%입니다':'')+'.</p>';
 if(g.state.s==='old')h+='<p class="note warn">지역별 자료가 아직 '+ymk(d.ym)+'까지 오지 않았습니다.'+(g.state.why?' '+esc(g.state.why):'')+'</p>';
 if(d.unread)h+='<p class="note warn">회사 공장 위치를 아직 읽는 중입니다(후보 '+d.companies.length+'곳 가운데 '+d.unread+'곳 남음). 이름은 읽는 대로 붙습니다.</p>';
 box.innerHTML=h;mp.hidden=false;map(rows,mp,d)}
function map(rows,box,d){
 if(!MAP){box.innerHTML='<p class="empty">지도를 불러오는 중입니다.</p>';fetch('kr_regions.json',{credentials:'include'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}).then(function(j){MAP=j;if(CUR===d)map(rows,box,d)}).catch(function(e){box.innerHTML='<p class="empty">지도를 불러오지 못했습니다('+esc(e.message)+').</p>'});return}
 var by={},mx=1;rows.forEach(function(x){by[x.r.id]=x;mx=Math.max(mx,x.a,x.b)});
 var h='',o='',T=130;
 Object.keys(MAP.regions).forEach(function(k){var g=MAP.regions[k],x=by[k],a=x?Math.min(.75,.12+.63*Math.sqrt(x.a/mx)):0;
  h+='<path d="'+g.d+'" data-rid="'+esc(k)+'"'+(x?' class="has" style="fill:color-mix(in srgb,var(--accent) '+Math.round(a*100)+'%,var(--land))"':'')+'><title>'+esc(k)+(x?' '+money(x.a):'')+'</title></path>'});
 var top=rows.filter(function(x){return MAP.regions[x.r.id]&&x.a>0}).slice(0,10);
 top.slice().sort(function(x,y){return MAP.regions[x.r.id].y-MAP.regions[y.r.id].y}).forEach(function(x){var g=MAP.regions[x.r.id],b=Math.min(x.a,x.b)/mx*T,c=Math.max(0,x.a-x.b)/mx*T;
  o+='<rect class="py" x="'+(g.x-5)+'" y="'+(g.y-b).toFixed(1)+'" width="10" height="'+b.toFixed(1)+'" rx="1.5"/><rect class="add" x="'+(g.x-5)+'" y="'+(g.y-b-c).toFixed(1)+'" width="10" height="'+c.toFixed(1)+'" rx="1.5"/>'});
 var used=[];top.slice(0,8).forEach(function(x){var g=MAP.regions[x.r.id],hh=Math.max(x.a,0)/mx*T,p=rate(x.a,x.b),nm=x.r.id.split(' ').pop()+' '+money(x.a)+(p==null?'':' '+(p>0?'+':'−')+Math.abs(p).toFixed(0)+'%'),sub=x.r.f.length?few(x.r.f,1):x.r.h.length?few(x.r.h,1)+' 본사':'',w=Math.max(nm.length*9.4,sub.length*12),hh2=sub?14:0,tx=g.x+9,ty=g.y-hh+9,anc='start';
  if(tx+w>MAP.w-4){tx=g.x-9;anc='end'}
  var l=anc==='end'?tx-w:tx,k=0;while(k++<40&&used.some(function(u){return l<u[1]&&l+w>u[0]&&ty-13<u[3]&&ty+hh2>u[2]-13}))ty+=8;
  used.push([l,l+w,ty,ty+hh2]);o+='<text x="'+tx+'" y="'+ty.toFixed(1)+'" text-anchor="'+anc+'">'+esc(nm)+(sub?'<tspan class="co" x="'+tx+'" dy="14">'+esc(sub)+'</tspan>':'')+'</text>'});
 box.innerHTML='<div class="hd"><h2>어느 지역에서 나갔나 · '+(S.rterm==='y'?'최근 12개월':ymk(d.ym))+'</h2></div><div class="legend"><span><i class="dot a"></i>작년만큼</span><span><i class="dot b"></i>작년보다 늘어난 만큼</span><span>기둥은 상위 10곳</span></div><svg class="map" viewBox="0 0 '+MAP.w+' '+MAP.h+'" role="img" aria-label="시군구별 수출 지도">'+h+o+'</svg>'}

/* 나라·회사 화면 */
function country(d){
 var u=0,p=0;d.rows.forEach(function(r){u+=r.usd;p+=r.py});
 $('#main').innerHTML='<div class="card"><div class="top"><div><h2>'+esc(d.name)+'</h2><div class="hs">목록 품목 '+d.rows.length+'개를 합친 금액 · 전체 수출이 아닙니다</div></div><div><div class="hs" style="text-align:right">'+ymk(d.ym)+'</div><div class="big">'+money(u)+' <small>'+pct(rate(u,p))+'</small></div></div></div></div><div class="card"><div class="hd"><h2>무엇이 늘고 줄었나</h2></div><div class="scroll"><table><tr><th>품목</th><th>수출액</th><th>증감</th><th>전년비</th></tr>'+d.rows.map(function(r){return '<tr class="pick" data-item="'+esc(r.key)+'"><td><button type="button" class="link">'+esc(r.name)+'</button><small>'+esc(r.sector)+'</small></td><td>'+money(r.usd)+'</td><td class="'+sgn(r.usd-r.py)+'">'+plus(r.usd-r.py)+'</td><td>'+pct(rate(r.usd,r.py),r.usd>0)+'</td></tr>'}).join('')+'</table></div></div>'}
function company(d){
 var h='<div class="card"><div class="top"><div><h2>'+esc(d.name)+'</h2><div class="hs">'+(d.hq?'본사 '+esc(d.hq)+' · ':'')+(d.rcept?'<a class="link" target="_blank" rel="noopener" href="https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+esc(d.rcept)+'">'+esc(d.report)+' ↗</a>':'')+'</div></div></div>';
 if(d.why)h+='<p class="note warn">'+esc(d.why)+'</p>';
 h+='<div class="stats">'+d.items.map(function(i){return '<div><small>'+esc(i.name)+' · 전국</small><button type="button" class="link" data-item="'+esc(i.key)+'">'+(i.usd==null?'—':money(i.usd))+'</button> '+pct(i.yoy)+'</div>'}).join('')+'</div></div>';
 h+='<div class="card"><div class="hd"><h2>공장이 있는 지역의 수출</h2></div>';
 h+=d.rows.length?'<div class="scroll"><table><tr><th>지역 · 품목</th><th>'+(+d.ym.slice(5))+'월</th><th>전년비</th><th>12개월</th><th>전년비</th><th>추이</th></tr>'+d.rows.map(function(r){return '<tr class="pick" data-item="'+esc(r.key)+'"><td>'+esc(r.id)+'<small>'+esc(r.item)+'(HS 6자리 묶음)</small></td><td>'+money(r.usd)+'</td><td>'+pct(rate(r.usd,r.py),r.usd>0)+'</td><td>'+money(r.y12)+'</td><td>'+pct(rate(r.y12,r.py12),r.y12>0)+'</td><td>'+spark(r.spark,70,20)+'</td></tr>'}).join('')+'</table></div>':'<p class="empty">공장 지역과 겹치는 수출이 없습니다.</p>';
 h+='<p class="note">그 지역 전체 금액입니다. 다른 회사 물량이 섞여 있을 수 있습니다.</p></div>';
 if(d.sites.length)h+='<div class="card"><div class="hd"><h2>사업보고서에서 읽은 공장 지역</h2></div><table>'+d.sites.map(function(s){return '<tr><td>'+esc(s.id)+'<small>'+esc(s.why)+'</small></td></tr>'}).join('')+'</table></div>';
 $('#main').innerHTML=h}

/* 이동 */
function route(){
 var h=decodeURIComponent(location.hash.slice(1)),m=h.match(/^(item|cc|co)=(.+)$/),my=++seq;
 if(!m){if(!D.items.length){$('#main').innerHTML='<div class="card"><p class="empty">첫 수집이 끝나면 여기에 품목이 나타납니다.</p></div>';side();return}
  var best=D.items.slice().sort(function(a,b){return (b.add||0)-(a.add||0)})[0];m=[0,'item',best.key]}
 S.call=S.rall=false;S.cur=m[1]==='item'?m[2]:null;
 var it=D.items.filter(function(i){return i.key===S.cur})[0];if(it)S.open[it.sector]=true;side();
 $('#main').innerHTML='<div class="card"><p class="empty">'+(it||m[1]!=='item'?'불러오는 중입니다.':'관세청에 묻는 중입니다.')+'</p></div>';
 var url=m[1]==='item'?'export_item?key=':m[1]==='cc'?'export_country?cc=':'export_company?name=',tries=0;
 (function load(){api(url+encodeURIComponent(m[2])).then(function(d){if(my!==seq)return;
   if(!d.ok){$('#main').innerHTML='<div class="card"><p class="empty">'+esc(d.why)+'</p></div>';return}
   if(m[1]==='item'){if(tries&&CUR&&CUR.key===d.key&&CUR.sum&&CUR.countries.length===d.countries.length){CUR=d;regs(d)}else item(d);if(d.pending&&tries++<40)setTimeout(function(){if(my===seq)load()},3000)}
   else if(m[1]==='cc')country(d);else company(d)}).catch(function(e){if(my===seq)$('#main').innerHTML='<div class="card"><p class="empty">불러오지 못했습니다('+esc(e.message)+'). 새로 고쳐 주십시오.</p></div>'})})()}
window.addEventListener('hashchange',route);
window.addEventListener('resize',function(){if(CUR&&$('#bars'))chart(CUR)});
document.addEventListener('click',function(e){
 var b=e.target.closest('[data-seg] button');if(b){var k=b.parentNode.dataset.seg;S[k]=b.dataset.v;if(k==='sort')return side();if(!CUR)return;
  b.parentNode.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b)});
  if(k==='metric'||k==='span')chart(CUR);else if(k==='rterm')regs(CUR);else ctry(CUR);return}
 b=e.target.closest('[data-more]');if(b){S[b.dataset.more]=!S[b.dataset.more];return b.dataset.more==='call'?ctry(CUR):regs(CUR)}
 b=e.target.closest('[data-sec]');if(b){S.open[b.dataset.sec]=!S.open[b.dataset.sec];return side()}
 b=e.target.closest('[data-go]');if(b){$('#hits').hidden=true;$('#q').value='';return go(b.dataset.go)}
 if(e.target.closest('a'))return;
 b=e.target.closest('[data-item]');if(b)return go('item='+encodeURIComponent(b.dataset.item));
 b=e.target.closest('[data-cc]');if(b)return go('cc='+encodeURIComponent(b.dataset.cc));
 if(!e.target.closest('.find'))$('#hits').hidden=true});
document.addEventListener('mouseover',function(e){var t=e.target.closest('[data-rid]');document.querySelectorAll('.hov').forEach(function(x){x.classList.remove('hov')});
 if(t)document.querySelectorAll('[data-rid]').forEach(function(x){if(x.dataset.rid===t.dataset.rid)x.classList.add('hov')})});

/* 검색 */
var timer=0,qn=0;
$('#q').addEventListener('input',function(){clearTimeout(timer);var q=this.value.trim(),n=++qn,s=q.replace(/\s/g,'').toLowerCase(),box=$('#hits');
 if(!s){box.hidden=true;return}
 function has(x){return x.replace(/\s/g,'').toLowerCase().indexOf(s)>=0}
 var a=[];D.items.forEach(function(i){if(has(i.name)||i.key.split('+').some(function(k){return k.indexOf(s)===0}))a.push(['item='+encodeURIComponent(i.key),'품목',i.name])});
 D.countries.forEach(function(c){if(has(c.name))a.push(['cc='+c.cc,'나라',c.name])});
 D.companies.forEach(function(c){if(has(c))a.push(['co='+encodeURIComponent(c),'회사',c])});
 function show(more,busy){box.innerHTML=a.slice(0,14).concat(more).map(function(x){return '<button type="button" data-go="'+esc(x[0])+'"><small>'+esc(x[1])+'</small><span>'+esc(x[2])+'</span></button>'}).join('')||'<p class="empty">'+(busy?'찾는 중입니다.':'찾지 못했습니다. HS코드(4·6·10자리)로도 찾을 수 있습니다.')+'</p>';box.hidden=false}
 show([],true);
 timer=setTimeout(function(){api('export_search?q='+encodeURIComponent(q)).then(function(d){if(n===qn)show(d.rows.map(function(r){return ['item='+r.hs,'HS '+r.hs,r.name]}))}).catch(function(e){if(n===qn)box.innerHTML='<p class="empty">품명 검색에 실패했습니다('+esc(e.message)+').</p>'})},250)});
$('#q').addEventListener('keydown',function(e){if(e.key==='Enter'){var b=$('#hits button');if(b)b.click()}else if(e.key==='Escape')$('#hits').hidden=true});
route();
})();
"""


if __name__ == "__main__":
    print(regenerate())
