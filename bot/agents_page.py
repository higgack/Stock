"""🕸️ AI 에이전트 겹침 화면 — `agents.html`. 자료는 `bot.agents`."""
from __future__ import annotations

import html

from bot import agents as ag
from bot import chain_page as cp
from bot.feed_health import last, note
from bot.period import JS as PERIOD_JS
from bot.trend_catalog import LANDS

PAGE = "agents.html"
e = html.escape

CSS = """
.seg{margin:0}
.bar3{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.cnt{font-size:22px;font-weight:300;color:var(--strong)}
.ch{display:inline-block;border:1px solid var(--border);border-radius:999px;padding:2px 9px;margin:2px 4px 2px 0;font-size:12.5px;white-space:nowrap;color:var(--text);background:none;font-family:inherit}
button.ch{cursor:pointer}
.ch.on{border-color:var(--accent);color:var(--accent);font-weight:600}
td.g,th.g{text-align:left;white-space:normal;min-width:220px}
.row{border-top:1px solid var(--row);padding:9px 0}.row:first-of-type{border-top:0}.row p{margin:3px 0 0;line-height:1.55}.row small{color:var(--muted)}
.gr{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px}.gr .card{margin:0}
@media(max-width:640px){td.g,th.g{min-width:170px}.gr{grid-template-columns:1fr}.k{display:none}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>어느 에이전트가 이길지는 모릅니다. 하지만 <b>여러 에이전트가 함께 쓰는 회사</b>는 누가 이겨도 쓰입니다. 그래서 회사마다 붙어 있는 서로 다른 에이전트를 셉니다.</li>
<li><b>쓰는 중</b>은 이용자가 지금 쓸 수 있다고 원문이 말한 것, <b>계약·제휴</b>는 발표만 확인된 것입니다. 진한 칸이 쓰는 중입니다.</li>
<li>자기 회사 에이전트(구글의 제미나이)와 중단된 연결은 세지 않습니다. 축소·지연된 연결은 세되 그 사실을 함께 적습니다.</li>
<li><b>연결됐다고 매출이 나는 것은 아닙니다.</b> 앱 대신 에이전트로 손님이 옮겨 가 광고 매출이 줄 수도 있습니다. 매출 전년비는 회사 전체 숫자이고 에이전트 몫이 아닙니다.</li>
<li>찾아낸 것만 셉니다. 숫자가 작다고 연결이 없다는 뜻은 아닙니다. 회사가 스스로 여러 곳에 발표하면 많이 잡힙니다.</li>
<li>매주 월요일에 Claude 구독 한도로 새 연결을 찾고, 인용한 문장이 원문에 글자 그대로 있을 때만 받습니다. 한도가 차면 오후 1시 30분에 Gemini가 대신합니다(이때만 요금).</li></ul></details>"""

JS = r"""
(function(){'use strict';
var D=JSON.parse(document.getElementById('data').textContent),S={m:'',p:'',tab:'ag'},$=function(i){return document.getElementById(i)};
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function pct(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1)+'%</span>'}
//PERIOD
function ym(m){return m.slice(2,4)+'년 '+(+m.slice(5))+'월'}
function part(k){return D.parts[k]||k.replace(/^new:/,'')}
function vis(){return D.cos.filter(function(c){return (!S.m||c.m===S.m)&&(!S.p||c.a.some(function(a){return a[1].p===S.p}))})}
function chk(x){return x.ok===1||x.q?'':x.ok===2?' · 원문을 자동으로 열지 못해 대조하지 못했습니다':' · 원문 대조 전'}
function line(a){var x=a[1];return '<div class="row"><b>'+esc(a[0])+'</b> <span class="vd '+esc(x.s)+'">'+esc(D.st[x.s])+'</span> <small>'+esc(part(x.p))+' · '+ym(x.ym)+(x.old?' · 1년 넘은 소식':'')+chk(x)+'</small><p>'+esc(x.x)+' <a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(x.u)+'">원문</a></p>'+(x.gone?'<p class="gone">'+esc(D.st[x.gone[0]])+' '+ym(x.gone[1])+' — '+esc(x.gone[2])+'</p>':'')+'</div>'}
function cos(){var a=vis();return a.length?'<div class="card"><div class="scroll"><table><thead><tr><th>회사</th><th>에이전트</th><th class="g">붙어 있는 에이전트</th><th class="k">매출 전년비<small>1년 전 같은 분기 대비</small></th></tr></thead><tbody>'+a.map(function(c){return '<tr class="pick" data-c="'+esc(c.t)+'"><td class="nm"><button type="button" class="link">'+esc(c.n)+'</button><small>'+esc(c.w)+'</small></td><td><span class="cnt">'+c.a.length+'</span><small>쓰는 중 '+c.live+'</small></td><td class="g">'+c.a.map(function(x){return '<span class="ch'+(x[1].s==='sales'?' on':'')+'">'+esc(x[0])+'</span>'}).join('')+'</td><td class="k">'+(c.num?pct(c.num[3])+'<small>'+esc(ql(c.num[0]))+'</small>':'<span class="flat">—</span>')+'</td></tr>'}).join('')+'</tbody></table></div></div>':'<p class="empty">해당하는 회사가 없습니다.</p>'}
function byAgent(){var m={},a=vis();a.forEach(function(c){c.a.forEach(function(x){if(!S.p||x[1].p===S.p)(m[x[0]]=m[x[0]]||[]).push([c,x[1]])})});
 var k=Object.keys(m).sort(function(x,y){return m[y].length-m[x].length||(x<y?-1:1)});
 return k.length?'<div class="gr">'+k.map(function(n){return '<div class="card"><div class="hd"><h2>'+esc(n)+'</h2><small class="flat">'+(D.who[n]&&D.who[n]!==n?esc(D.who[n])+' · ':'')+m[n].length+'곳</small></div>'+m[n].sort(function(x,y){return (y[1].s==='sales')-(x[1].s==='sales')}).map(function(x){return '<button type="button" class="ch'+(x[1].s==='sales'?' on':'')+'" data-c="'+esc(x[0].t)+'">'+esc(x[0].n)+' <small>'+esc(part(x[1].p))+'</small></button>'}).join('')+'</div>'}).join('')+'</div>':'<p class="empty">해당하는 연결이 없습니다.</p>'}
function one(t){var c=D.cos.filter(function(x){return x.t===t})[0];if(!c)return list();
 $('main').innerHTML='<p class="nav"><button type="button" class="link" data-c="">← 목록</button></p><div class="card"><div class="hd"><h2>'+esc(c.n)+'</h2><a class="link" href="lookup/'+encodeURIComponent(c.t)+'">종목 조회 ↗</a></div><p class="note">'+esc(c.t)+' · '+esc(c.w)+(c.num?' · 회사 전체 매출 '+esc(ql(c.num[0]))+' 전년비('+esc(ql(c.num[0],1))+' 대비) '+pct(c.num[3]):'')+'</p>'+c.a.map(line).join('')+'</div>'}
function list(){function b(k,o){return '<span class="seg">'+o.map(function(x){return '<button type="button" data-k="'+k+'" data-v="'+x[0]+'"'+(S[k]===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
 $('main').innerHTML='<div class="bar3">'+b('tab',[['ag','에이전트별'],['co','회사별']])+b('m',[['','전체']].concat(Object.keys(D.lands).filter(function(k){return D.cos.some(function(c){return c.m===k})}).map(function(k){return [k,D.lands[k]]})))+'<select id="p" aria-label="역할"><option value="">모든 역할</option>'+Object.keys(D.parts).map(function(k){return '<option value="'+esc(k)+'"'+(S.p===k?' selected':'')+'>'+esc(D.parts[k])+'</option>'}).join('')+'</select></div>'+(S.tab==='co'?cos():byAgent())}
function route(){var m=decodeURIComponent(location.hash.slice(1)).match(/^c=(.+)$/);if(m){one(m[1]);window.scrollTo(0,0)}else list()}
document.addEventListener('click',function(ev){var b=ev.target.closest('[data-k]');if(b){S[b.getAttribute('data-k')]=b.getAttribute('data-v');return list()}if(ev.target.closest('a'))return;b=ev.target.closest('[data-c]');if(b){var t=b.getAttribute('data-c');if(t)location.hash='c='+t;else{history.pushState(null,'',location.pathname+location.search);list()}}});
document.addEventListener('change',function(ev){if(ev.target.id==='p'){S.p=ev.target.value;list()}});
window.addEventListener('hashchange',route);window.addEventListener('popstate',route);route();
})();
""".replace("//PERIOD\n", PERIOD_JS)


def render(d: dict) -> str:
    cos = ag.overlap(d)
    names = {p["k"]: p["n"] for p in d["parts"]} | {p["k"]: p["n"] for p in d["new"]}
    data = {"cos": cos, "parts": names, "st": ag.Agents.LABELS, "who": {a.name: a.who for a in ag.AGENTS}, "lands": LANDS}
    top = [c for c in cos if len(c["a"]) >= 2]
    n = {a for c in cos for a, _x in c["a"]}
    best = max((len(c["a"]) for c in cos), default=0)
    lead = f"둘 이상의 에이전트가 함께 쓰는 상장사는 {len(top)}곳입니다. 가장 많이 겹치는 곳은 {', '.join(c['n'] for c in cos if len(c['a']) == best)}({best}개)입니다." if best >= 2 else "아직 겹치는 회사를 찾지 못했습니다."
    nav = cp.tabs(PAGE)
    from bot.humanoid_page import box
    from bot.ideas import CSS as idea_css
    return cp.shell("🕸️ AI 에이전트 겹침", (f"<h1>🕸️ AI 에이전트 겹침</h1><p class='sub'>누가 이겨도 쓰이는 회사 — 에이전트 {len(n)}개, 상장사 {len(cos)}곳 · {e(note('agents') if last('agents') else '첫 자동 갱신은 월요일 07:30')}</p>{nav}<p class='lead'><b>{e(lead)}</b></p>"
                                          f"<p class='note'>{e(d['scan'] or '새 연결 조사는 월요일에 합니다.')}</p>{GUIDE}{box(d, ag.MAP.T)}<div id='main'></div><script id='data' type='application/json'>{cp.blob(data)}</script><script>{JS}</script>"), CSS + idea_css)


def regenerate() -> bool:
    return cp.save(PAGE, render(ag.MAP.payload()))
