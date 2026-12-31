"""⚖️ 종목 비교 화면 `compare.html` — 껍데기만 정적이고, 회사 숫자는 열 때 `/api/compare` 로 한 곳씩 받는다(셈은 `bot.compare`)."""
from __future__ import annotations

import json

from bot import chain_page as cp
from bot.compare import MAX
from bot.compare_sets import SETS, groups                       # noqa: F401 — SETS 는 회귀가 본다
from bot.ideas import CSS as BOX
from bot.ideas import panel

PAGE = "compare.html"

# 표 줄: (키, 이름, 모양, 좋은 방향 1 클수록 · -1 작을수록 · 0 가리지 않음, 설명)
ROWS = [("지금", [("price", "현재가", "price", 0, ""), ("cap", "시가총액", "krw", 0, "원화 환산"), ("w52", "52주 위치", "pos", 0, "0% 최저 · 100% 최고")]),
        ("값", [("per", "PER", "x", -1, "시가총액 ÷ 순이익"), ("fper", "선행 PER", "x", -1, "증권사 추정"), ("pbr", "PBR", "x", -1, "시가총액 ÷ 자본"), ("psr", "PSR", "x", -1, "시가총액 ÷ 매출"),
                ("fcfy", "FCF 수익률", "p", 1, "잉여현금흐름 ÷ 시가총액"), ("dy", "배당수익률", "p2", 1, "")]),
        ("성장", [("q_rev", "최근 분기 매출", "g", 1, "1년 전 같은 분기보다"), ("g_rev", "최근 한 해 매출", "g", 1, "그 앞 한 해보다"), ("g_op", "최근 한 해 영업이익", "g", 1, "그 앞 한 해보다"),
                 ("c3", "3년 연평균 매출", "g", 1, "회계연도"), ("c5", "5년 연평균 매출", "g", 1, "회계연도")]),
        ("수익성", [("gm", "매출총이익률", "p", 1, ""), ("om", "영업이익률", "p", 1, ""), ("nm", "순이익률", "p", 1, ""), ("fm", "FCF 이익률", "p", 1, "잉여현금흐름 ÷ 매출"), ("roe", "ROE", "p", 1, "순이익 ÷ 평균 자본"),
                  ("rdm", "연구개발 비중", "p", 0, "매출 대비")]),
        ("재무", [("debt", "부채비율", "p", -1, "부채 ÷ 자본"), ("cur", "유동비율", "p", 1, "유동자산 ÷ 유동부채")]),
        ("시장의 눈", [("goal", "평균 목표가까지", "goal", 0, ""), ("move", "최근 30일 목표가", "move", 0, ""), ("er", "최근 발표", "er", 0, "")])]
LINES = [("rev", "매출", "krw"), ("rev100", "매출(처음보다)", "n"), ("op", "영업이익", "krw"), ("om", "영업이익률", "p"), ("g", "매출 증가율", "p"), ("gm", "매출총이익률", "p"), ("nm", "순이익률", "p"), ("fcf", "FCF", "krw"),
         ("rdm", "연구개발 비중", "p"), ("inv", "재고 ÷ 한 해 매출", "p")]

CSS = """
.wrap{--card:#fff;--c0:#257de0;--c1:#f47230;--c2:#00b894;--c3:#f2a600;--c4:#ee7fac}
body.dark .wrap{--card:#141518;--c0:#338ced;--c1:#e76624;--c2:#00a888;--c3:#d28e05;--c4:#e24d8b}
.cx{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}
.co{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--border);border-radius:999px;background:var(--card);padding:6px 8px 6px 12px;font-size:13.5px}
.co b{color:var(--strong);font-weight:600}
.co small{color:var(--muted)}
.co button{border:0;background:none;color:var(--muted);font:inherit;font-size:15px;line-height:1;cursor:pointer;padding:2px 5px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;flex:none}
.pre{display:flex;gap:6px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin:0 0 14px;align-items:center}
.pre button{border:1px solid var(--border);border-radius:999px;background:none;color:var(--text);font:inherit;padding:3px 10px;cursor:pointer}
.pre button[aria-pressed=true]{border-color:var(--accent);color:var(--accent);font-weight:600}
.pre[hidden]{display:none}
.pg{margin-bottom:8px}
.pg button{border-color:transparent;padding:3px 8px}
.pg button[aria-pressed=true]{border-color:transparent;border-bottom-color:var(--accent);border-radius:0;color:var(--strong)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
.two .card{margin-bottom:14px;min-width:0}
.ln{width:100%;height:auto;display:block;touch-action:pan-y}
.ln text{font-size:11px;fill:var(--muted)}
.ln .nm{fill:var(--text);font-weight:600}
.ln .gr{stroke:var(--row)}
.ln .ax{stroke:var(--border)}
.ln path{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.rd{min-height:38px;font-size:12.5px;color:var(--muted);display:flex;gap:2px 14px;flex-wrap:wrap;align-items:baseline;margin:0 0 4px}
.rd b{color:var(--strong);font-weight:600;font-variant-numeric:tabular-nums}
.rd .dot{width:8px;height:8px;margin-right:5px}
.ct th,.ct td{padding:8px 10px}
.ct th{color:var(--strong);font-size:13px;font-weight:600;vertical-align:bottom}
.ct th a{color:inherit;text-decoration:none}
.ct th small{display:block;font-weight:400;color:var(--muted);font-size:11.5px}
.ct .n{position:sticky;left:0;background:var(--card);text-align:left;white-space:normal;min-width:118px;z-index:1}
.ct .gp td{color:var(--muted);font-size:12px;font-weight:650;border-bottom:1px solid var(--border);padding-top:16px;text-align:left}
.ct .best{font-weight:700;color:var(--strong)}
.ct .best::before{content:'●';font-size:7px;color:var(--accent);vertical-align:3px;margin-right:4px}
.wt{color:var(--muted)}
.nt{font-size:12.5px;color:var(--muted);line-height:1.65;margin:6px 0 0}
@media(max-width:900px){.two{grid-template-columns:1fr}}
@media(max-width:640px){
.ct{font-size:12px}
.ct th,.ct td{padding:7px 4px}
.ct th{white-space:normal;font-size:12px;min-width:62px;max-width:92px;overflow-wrap:anywhere}
.ct th small,.ct td small{white-space:normal;font-size:10.5px}
.ct .n{min-width:74px;max-width:84px}
.ct td.n small{display:none}
}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>나라가 달라도 <b>같은 식</b>으로 계산합니다. PER은 시가총액을 최근 네 분기 순이익으로 나눈 값이고, 표 머리에 어느 기간으로 만들었는지 적습니다. 통화가 다르면 오늘 환율로 바꿉니다.</li>
<li>그래서 종목 화면의 PER·ROE와 조금 다를 수 있습니다. 종목 화면은 주당순이익과 지배주주 자본을 쓰고, 여기는 회사끼리 견주려고 시가총액과 총자본으로 통일했습니다. 자회사 지분을 남이 많이 가진 회사는 차이가 커집니다.</li>
<li><b>● 표시</b>는 그 줄에서 숫자가 가장 나은 회사입니다. PER이 낮은 것이 꼭 좋다는 뜻은 아닙니다. 성장이 멈춘 회사도 PER은 낮습니다.</li>
<li><b>적자</b>면 PER은 뜻이 없어 비웁니다.</li>
<li><b>주가 그림</b>은 모두 같은 날에서 출발해 <b>몇 % 올랐나</b>를 그린 것입니다. 세로 간격은 금액이 아니라 비율이라, 100%에서 두 배가 되든 1,000%에서 두 배가 되든 같은 높이로 오릅니다. 한 회사가 스무 배 올라도 나머지 회사의 움직임이 눌리지 않습니다. 각 나라 통화 기준이라 환율은 들어 있지 않습니다. 나중에 상장한 회사가 있으면 그 회사가 상장한 날부터 견줍니다.</li>
<li><b>추이 그림</b>은 회계연도 이름이 아니라 실제로 끝난 달에 점을 찍습니다. 금액은 지난 해도 오늘 환율로 바꾼 것입니다.</li>
<li>처음 여는 회사는 공시 원본을 받느라 5~30초 걸립니다. 12시간 동안은 바로 나옵니다.</li></ul></details>"""

JS = r"""
(function(){var MAX=/*MAX*/,SETS=/*SETS*/,ROWS=/*ROWS*/,LINES=/*LINES*/,$=function(i){return document.getElementById(i)},C=[],P={},F={r:'1y',k:'q',m:'rev100'},R={'3mo':'3개월','6mo':'6개월','1y':'1년','3y':'3년','5y':'5년'},DAY=864e5,HV={},gen=0,FAV=null;
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function col(c){return 'var(--c'+c.i+')'}
 function sg(v,d){if(v==null)return '—';var x=+v.toFixed(d==null?1:d);return '<span class="'+(x>0?'up':x<0?'down':'')+'">'+(x>0?'+':'')+(x||0).toLocaleString('en-US',{minimumFractionDigits:d==null?1:d,maximumFractionDigits:d==null?1:d})+'%</span>'}
 function krw(v){if(!v)return '0';var a=Math.abs(v),s=v<0?'-':'';return s+(a>=1e12?(a/1e12).toLocaleString('en-US',{maximumFractionDigits:a>=1e14?0:1})+'조':a>=1e8?Math.round(a/1e8).toLocaleString('en-US')+'억':a>=1e4?Math.round(a/1e4).toLocaleString('en-US')+'만':Math.round(a).toLocaleString('en-US'))}
 var U={KRW:'원',USD:'달러',JPY:'엔',TWD:'대만달러',CNY:'위안',HKD:'홍콩달러',EUR:'유로',GBp:'펜스',GBP:'파운드',CHF:'프랑'};
 function num(v,d){return v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d})}
 function fmt(v,k){return v==null?'—':k==='krw'?krw(v):k==='p'?num(v,1)+'%':gain(v)}
 /* 처음=100 인 값을 '처음보다 몇 %' 로 */
 function gain(v){var x=Math.round(v-100);return (x>0?'+':'')+(x||0).toLocaleString('en-US')+'%'}
 /* ── 회사 넣고 빼기 ── */
 function save(){var t=C.map(function(c){return c.t}).join(',');history.replaceState(null,'',t?'#t='+t:location.pathname);try{localStorage.setItem('cmp',t)}catch(e){}}
 function slot(){for(var i=0;i<MAX;i++)if(!C.some(function(c){return c.i===i}))return i;return 0}
 function add(t,quiet){t=t.toUpperCase();if(C.some(function(c){return c.t===t})){msg('이미 들어 있습니다: '+t);return}if(C.length>=MAX){msg(MAX+'곳까지 견줄 수 있습니다. 하나를 빼고 넣어 주십시오.');return}
  var c={t:t,i:slot(),d:null,err:''};C.push(c);if(!quiet)msg('');load(c);save();draw()}
 function load(c){c.err='';fetch('api/compare?ticker='+encodeURIComponent(c.t),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(j.ok)c.d=j;else c.err=j.error||(j.note||[]).join(' · ')||'자료를 받지 못했습니다';if(C.indexOf(c)>=0)draw()}).catch(function(){c.err='서버가 답하지 않았습니다';if(C.indexOf(c)>=0)draw()});px(c)}
 function px(c){var k=c.t+F.r,r=F.r;if(P[k])return;P[k]={w:1};fetch('api/chart?ticker='+encodeURIComponent(c.t)+'&interval='+(r==='3y'||r==='5y'?'1wk':'1d')+'&range='+r+'&lite=1').then(function(x){return x.json()}).then(function(j){var a=j.ok&&j.chart&&j.chart.close?j.chart.close.map(function(v,i){return [Date.parse(j.chart.times[i]),v]}).filter(function(p){return p[1]!=null&&p[0]===p[0]}):[];P[k]={a:a};price()}).catch(function(){P[k]={a:[]};price()})}
 function msg(s){$('msg').textContent=s}
 function nm(c){return c.d?c.d.name.replace(/,?\s+(Inc|Corp|Corporation|Company|Co|Ltd|Limited|plc|N\.V|Incorporated|Holdings?)\b\.?.*$/i,''):c.t}
 function chips(){$('cos').innerHTML=C.map(function(c){return '<span class="co"><i class="dot" style="background:'+col(c)+'"></i><b>'+esc(nm(c))+'</b><small>'+esc(c.t)+'</small><button type="button" data-x="'+esc(c.t)+'" aria-label="'+esc(nm(c))+' 빼기">×</button></span>'}).join('')}
 /* ── 표 ── */
 function cell(c,r){var d=c.d,k=r[0],v=d.m[k],w=d.why[k];
  if(k==='price')return d.price==null?'—':num(d.price,d.price>=1000?0:2)+' '+(U[d.unit]||esc(d.unit));
  if(k==='cap')return d.cap?krw(d.cap)+'원':'—';
  if(k==='goal'){var g=d.goal;return g.avg?sg(g.u)+'<small>'+(g.n?'증권사 '+g.n+'곳':'야후 평균')+'</small>':'—'}
  if(k==='move'){g=d.goal;return g.n?'<span class="up">상향 '+g.up+'</span> · <span class="down">하향 '+g.dn+'</span>':'—'}
  if(k==='er'){var e=d.er;return e.d?'<span class="'+(e.v==='상회'?'up':e.v==='하회'?'down':'')+'">'+esc(e.v||'예상치 없음')+'</span>'+(e.g!=null?' '+sg(e.g):'')+'<small>'+esc(e.d.slice(2))+(e.x!=null?' · 주가 '+sg(e.x):'')+'</small>':'—'}
  if(w)return '<span class="wt">'+esc(w)+'</span>';if(v==null)return '—';
  return r[2]==='x'?num(v,v>=100?0:1)+'배':r[2]==='g'?sg(v):r[2]==='pos'?num(v,0)+'%':num(v,r[2]==='p2'?2:1)+'%'}
 function best(r,L){if(!r[3])return null;var a=L.filter(function(c){return c.d.m[r[0]]!=null});if(a.length<2)return null;a.sort(function(x,y){return (y.d.m[r[0]]-x.d.m[r[0]])*r[3]});return a[0].d.m[r[0]].toFixed(1)===a[1].d.m[r[0]].toFixed(1)?null:a[0]}
 function table(){var L=C.filter(function(c){return c.d}),W=C.filter(function(c){return !c.d});
  if(!C.length){$('tbl').innerHTML='<p class="empty">견줄 회사를 넣어 주십시오.</p>';return}
  var h='<table class="ct"><thead><tr><th class="n"></th>'+C.map(function(c){return '<th><i class="dot" style="background:'+col(c)+'"></i> <a href="lookup/'+encodeURIComponent(c.t)+'">'+esc(nm(c))+'</a><small>'+(c.d?esc(c.d.basis||'재무 없음'):c.err?'<span class="down">못 받음</span>':'받는 중…')+'</small></th>'}).join('')+'</tr></thead><tbody>';
  ROWS.forEach(function(g){var b='';g[1].forEach(function(r){if(L.length&&!L.some(function(c){return cell(c,r)!=='—'}))return;var top=best(r,L);b+='<tr><td class="n">'+r[1]+(r[4]?'<small>'+r[4]+'</small>':'')+'</td>'+C.map(function(c){return '<td'+(c===top?' class="best"':'')+'>'+(c.d?cell(c,r):c.err?'—':'<span class="wt">…</span>')+'</td>'}).join('')+'</tr>'});
   if(b)h+='<tr class="gp"><td class="n">'+g[0]+'</td><td colspan="'+C.length+'"></td></tr>'+b});
  $('tbl').innerHTML=h+'</tbody></table>';
  $('note').innerHTML=C.map(function(c){var n=c.d?c.d.note.concat(c.d.stale?['옛 재무 자료입니다('+c.d.stale+')']:[]):c.err?[c.err]:[];return n.length?'<b>'+esc(nm(c))+'</b> — '+n.map(esc).join(' · ')+(c.err?' <button type="button" class="link" data-again="'+esc(c.t)+'">다시 받기</button>':''):''}).filter(Boolean).join('<br>')
   +(L.length?'<br>재무 출처: '+L.map(function(c){return esc(nm(c))+' '+esc(c.d.src||'없음')}).join(' · ')+'. 시세 '+esc(L[0].d.at)+' KST.':'')}
 /* ── 선 그림(주가·추이 공용) ── */
 function lines(id,S,kind,empty){var el=$(id),rd=$(id+'r');HV[id]=null;if(kind==='n')S.forEach(function(s){s.p=s.p.filter(function(p){return p[1]>0})});S=S.filter(function(s){return s.p.length>1});if(!S.length){el.innerHTML='<p class="empty">'+empty+'</p>';rd.innerHTML='';return}
  var N=innerWidth<900,W=N?380:600,H=N?250:290,l=kind==='n'?60:50,r=N?80:92,t=10,b=24,X=[],Y=[];S.forEach(function(s){s.p.forEach(function(p){X.push(p[0]);Y.push(p[1])})});
  var x0=Math.min.apply(null,X),x1=Math.max.apply(null,X),lo=Math.min.apply(null,Y),hi=Math.max.apply(null,Y);if(kind==='krw')lo=Math.min(lo,0);if(hi===lo)hi=lo+1;
  var raw=(hi-lo)/4,mag=Math.pow(10,Math.floor(Math.log10(raw))),st=[1,2,2.5,5,10].map(function(m){return m*mag}).filter(function(v){return v>=raw})[0],a=Math.floor(lo/st)*st,z=Math.ceil(hi/st)*st;
  var T=[],v,lg=kind==='n';for(v=a;v<=z+st/2;v+=st)T.push(v);if(lg){if(hi/lo>3){T=[1,2,5,10,25,50,100,200,500,1000,2000,5000,10000,20000,50000,100000].filter(function(v){return v>=lo*.97&&v<=hi*1.03})}else T=T.filter(function(v){return v>0});a=Math.min(T[0],lo);z=Math.max(T[T.length-1],hi)}
  function x(v){return l+(v-x0)/((x1-x0)||1)*(W-l-r)}function y(v){return t+(lg?Math.log(z/v)/Math.log(z/a):(z-v)/(z-a))*(H-t-b)}
  var g='';T.forEach(function(v){g+='<line class="'+(Math.abs(v)<st/1e6||(kind==='n'&&Math.abs(v-100)<1e-6)?'ax':'gr')+'" x1="'+l+'" x2="'+(W-r)+'" y1="'+y(v).toFixed(1)+'" y2="'+y(v).toFixed(1)+'"/><text text-anchor="end" x="'+(l-6)+'" y="'+(y(v)+4).toFixed(1)+'">'+(kind==='krw'?krw(v):kind==='p'?+v.toFixed(1)+'%':gain(v))+'</text>'});
  [x0,(x0+x1)/2,x1].forEach(function(d,i){g+='<text text-anchor="'+['start','middle','end'][i]+'" x="'+x(d).toFixed(1)+'" y="'+(H-6)+'">'+new Date(d).toISOString().slice(2,7).replace('-','.')+'</text>'});
  var E=S.map(function(s){var q=s.p[s.p.length-1];return {s:s,x:x(q[0]),y:y(q[1])}}).sort(function(p,q){return p.y-q.y});E.forEach(function(e,i){e.ly=i?Math.max(e.y,E[i-1].ly+13):Math.max(e.y,t+6)});for(var i=E.length-1,m=H-b;i>=0;i--){E[i].ly=Math.min(E[i].ly,m);m=E[i].ly-13}
  S.forEach(function(s){g+='<path stroke="'+s.c+'" d="'+s.p.map(function(p,i){return (i?'L':'M')+x(p[0]).toFixed(1)+' '+y(p[1]).toFixed(1)}).join('')+'"/>'+(s.dot?s.p.map(function(p){return '<circle r="3" fill="'+s.c+'" cx="'+x(p[0]).toFixed(1)+'" cy="'+y(p[1]).toFixed(1)+'"/>'}).join(''):'')});
  E.forEach(function(e){var n=e.s.n,q=N?6:8;g+='<circle r="4" fill="'+e.s.c+'" cx="'+e.x.toFixed(1)+'" cy="'+e.y.toFixed(1)+'"/><circle r="3" fill="'+e.s.c+'" cx="'+(W-r+9)+'" cy="'+e.ly.toFixed(1)+'"/><text class="nm" x="'+(W-r+15)+'" y="'+(e.ly+4).toFixed(1)+'">'+esc(n.length>q?e.s.t.split('.')[0]:n)+'</text>'});
  el.innerHTML='<svg class="ln" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(S.map(function(s){return s.n+' '+fmt(s.p[s.p.length-1][1],kind)}).join(', '))+'">'+g+'<line class="ax" id="'+id+'c" y1="'+t+'" y2="'+(H-b)+'" visibility="hidden"/></svg>';
  function read(d){rd.innerHTML='<span>'+(d==null?'마지막 값':new Date(d).toISOString().slice(0,S[0].dot?7:10))+'</span>'+S.map(function(s){var q=s.p[s.p.length-1];if(d!=null)q=s.p.reduce(function(u,w){return Math.abs(w[0]-d)<Math.abs(u[0]-d)?w:u});var far=d!=null&&Math.abs(q[0]-d)>(s.dot?120:12)*DAY;return '<span><i class="dot" style="background:'+s.c+'"></i>'+esc(s.n)+' <b>'+(far?'—':fmt(q[1],kind))+'</b></span>'}).join('')}
  HV[id]=function(px,w){var d=x0+(px/w*W-l)/(W-l-r)*(x1-x0),c=$(id+'c');if(px==null||d<x0-20*DAY||d>x1+20*DAY){c.setAttribute('visibility','hidden');read(null);return}d=Math.max(x0,Math.min(x1,d));var q=S[0].p.reduce(function(u,w){return Math.abs(w[0]-d)<Math.abs(u[0]-d)?w:u});if(Math.abs(q[0]-d)<40*DAY&&!S[0].dot)d=q[0];c.setAttribute('x1',x(d));c.setAttribute('x2',x(d));c.setAttribute('visibility','visible');read(d)};read(null)}
 function price(){var S=C.map(function(c){return {n:nm(c),t:c.t,c:col(c),a:(P[c.t+F.r]||{}).a}}),wait=C.some(function(c){return !(P[c.t+F.r]||{}).a}),ok=S.filter(function(s){return s.a&&s.a.length>5});
  var from=Math.max.apply(null,ok.map(function(s){return s.a[0][0]})),late=ok.filter(function(s){return s.a[0][0]===from})[0],first=Math.min.apply(null,ok.map(function(s){return s.a[0][0]}));
  ok.forEach(function(s){var a=s.a.filter(function(p){return p[0]>=from}),z=a[0]&&a[0][1];s.p=z?a.map(function(p){return [p[0],p[1]/z*100]}):[]});
  $('pxs').innerHTML=seg('r',['3mo','6mo','1y','3y','5y'].map(function(k){return [k,R[k]]}));lines('px',ok,'n',C.length?(wait?'주가를 받는 중…':'주가를 받지 못했습니다.'):'');
  var miss=S.filter(function(s){return s.a&&s.a.length<=5}).map(function(s){return s.n});$('pxn').textContent=(ok.length?'처음보다 몇 % 올랐나 · 세로 간격은 비율(두 배가 되면 어디서나 같은 높이)':'')+(ok.length>1&&from-first>40*DAY?' · '+late.n+' 자료가 시작된 '+new Date(from).toISOString().slice(0,7)+'부터':'')+(miss.length?' · 주가를 못 받은 곳: '+miss.join(', '):'')}
 function hist(d){var A=d[F.k==='q'?'q':'a'],m=F.m,k=d.krw;function pv(i,x){for(var j=i-1;j>=0;j--){var g=(Date.parse(x.end)-Date.parse(A[j].end))/DAY;if(g>=350&&g<=380)return A[j]}return null}
  var o=A.map(function(x,i){var v=x.v,r=v.rev,y=null;if(m==='rev'||m==='op'||m==='fcf')y=v[m]==null||!k?null:v[m]*k;else if(m==='rev100')y=r;else if(m==='g'){var p=pv(i,x);y=r!=null&&p&&p.v.rev>0?(r/p.v.rev-1)*100:null}
   else if(m==='inv')y=v.inv!=null&&r>0?v.inv/(r*(F.k==='q'?4:1))*100:null;else{var n=v[{om:'op',gm:'gp',nm:'ni',rdm:'rd'}[m]];y=n!=null&&r>0?n/r*100:null}return [Date.parse(x.end),y]}).filter(function(p){return p[1]!=null});return o.slice(F.k==='q'?-12:-10)}
 function trend(){var L=C.filter(function(c){return c.d}),S=L.map(function(c){return {n:nm(c),t:c.t,c:col(c),dot:1,p:hist(c.d)}}),K=LINES.filter(function(x){return x[0]===F.m})[0];
  if(F.m==='rev100'){var ok=S.filter(function(s){return s.p.length>1}),from=Math.max.apply(null,ok.map(function(s){return s.p[0][0]}))-50*DAY;ok.forEach(function(s){s.p=s.p.filter(function(p){return p[0]>=from});var z=s.p[0]&&s.p[0][1];s.p=z>0?s.p.map(function(p){return [p[0],p[1]/z*100]}):[]})}
  $('trs').innerHTML=seg('k',[['q','분기'],['a','연간']])+'<select data-m aria-label="추이에 볼 항목">'+LINES.map(function(x){return '<option value="'+x[0]+'"'+(x[0]===F.m?' selected':'')+'>'+x[1]+'</option>'}).join('')+'</select>';
  lines('tr',S,K[2],!C.length?'':C.some(function(c){return !c.d&&!c.err})?'재무를 받는 중… (처음이면 5~30초)':'이 항목의 자료가 없습니다.');var miss=S.filter(function(s){return s.p.length<2}).map(function(s){return s.n});
  $('trn').textContent=(K[2]==='krw'?'오늘 환율로 바꾼 원화':F.m==='rev100'?'모두 자료가 있는 첫 칸보다 몇 % 늘었나 · 세로 간격은 비율':'')+(F.m==='inv'&&F.k==='q'?'분기 매출을 네 배로 본 값':'')+(miss.length&&L.length?' · 자료 없음: '+miss.join(', '):'')}
 function seg(id,xs){return '<span class="seg">'+xs.map(function(x){var on=F[id]===x[0];return '<button type="button" data-set="'+id+'" data-val="'+x[0]+'" aria-pressed="'+on+'"'+(on?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
 function grp(n){document.querySelectorAll('[data-gt]').forEach(function(b){b.setAttribute('aria-pressed',b.getAttribute('data-gt')===n)});document.querySelectorAll('[data-gs]').forEach(function(d){d.hidden=d.getAttribute('data-gs')!==n})}
 function mark(){var now=C.map(function(c){return c.t}).sort().join(' ');document.querySelectorAll('[data-sets]').forEach(function(b){b.setAttribute('aria-pressed',SETS[+b.getAttribute('data-sets')][1].split(' ').sort().join(' ')===now)})}
 function draw(){chips();mark();table();price();trend()}
 /* ── 찾기 ── */
 function favs(q){return (FAV||[]).filter(function(f){return ((f.name_kr||'')+' '+(f.name||'')+' '+f.ticker).toLowerCase().indexOf(q)>=0}).slice(0,8)}
 function hits(){var q=$('q').value.trim().toLowerCase(),b=$('hits');if(!q){b.hidden=true;return}if(!FAV){FAV=[];fetch('api/favorites').then(function(r){return r.json()}).then(function(j){FAV=j.favorites||[];hits()}).catch(function(){})}
  b.innerHTML=favs(q).map(function(f){return '<button type="button" data-add="'+esc(f.ticker)+'"><small>'+esc(f.ticker)+'</small><span>'+esc(f.name_kr||f.name)+'</span></button>'}).join('')+'<button type="button" data-find="1"><small>찾기</small><span>'+esc($('q').value.trim())+'</span></button>';b.hidden=false}
 function find(){var q=$('q').value.trim();if(!q)return;msg('찾는 중…');$('hits').hidden=true;fetch('api/search?q='+encodeURIComponent(q)).then(function(r){return r.json()}).then(function(j){if(!j.ticker){msg("'"+q+"' 를 찾지 못했습니다. 티커로 넣어 보십시오.");return}$('q').value='';add(j.ticker)}).catch(function(){msg('검색 서버가 답하지 않았습니다.')})}
 function put(ts){C=[];msg('');ts.slice(0,MAX).forEach(function(t){add(t,1)});if(!ts.length){save();draw()}}
 $('q').addEventListener('input',hits);$('q').addEventListener('keydown',function(e){if(e.key==='Enter'&&!e.isComposing)find()});
 document.addEventListener('click',function(e){var x,t=e.target;if(!t.closest)return;if(x=t.closest('[data-x]')){C=C.filter(function(c){return c.t!==x.getAttribute('data-x')});msg('');save();draw();return}
  if(x=t.closest('[data-add]')){$('q').value='';$('hits').hidden=true;add(x.getAttribute('data-add'));return}if(t.closest('[data-find]')){find();return}
  if(x=t.closest('[data-gt]')){grp(x.getAttribute('data-gt'));return}
  if(x=t.closest('[data-sets]')){put(SETS[+x.getAttribute('data-sets')][1].split(' '));return}
  if(x=t.closest('[data-again]')){C.forEach(function(c){if(c.t===x.getAttribute('data-again')){load(c);draw()}});return}
  if(x=t.closest('[data-set]')){F[x.getAttribute('data-set')]=x.getAttribute('data-val');if(x.getAttribute('data-set')==='r')C.forEach(px);price();trend();return}
  if(!t.closest('.find'))$('hits').hidden=true});
 document.addEventListener('change',function(e){if(e.target.hasAttribute&&e.target.hasAttribute('data-m')){F.m=e.target.value;trend()}});
 ['px','tr'].forEach(function(id){var el=$(id);el.addEventListener('pointermove',function(e){var r=el.getBoundingClientRect();if(HV[id])HV[id](e.clientX-r.left,r.width)});el.addEventListener('pointerleave',function(){if(HV[id])HV[id](null,1)})});
 function start(){var h=decodeURIComponent(location.hash),a=/add=([\w.\-]+)/.exec(h),t=(/t=([\w.,\-]+)/.exec(h)||[])[1];if(!t)try{t=localStorage.getItem('cmp')}catch(e){}t=(t||'').split(',').filter(Boolean);if(a){var n=a[1].toUpperCase();if(t.indexOf(n)<0){if(t.length>=MAX)t.pop();t.push(n)}}else if(!t.length)t=SETS[0][1].split(' ');put(t)}
 window.addEventListener('hashchange',start);start()})();
"""


def render() -> str:
    from bot.earn_results_page import bar
    d = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")                          # noqa: E731
    gs = groups()
    sets = [x for _g, xs in gs for x in xs]
    js = JS.replace("/*MAX*/", str(MAX)).replace("/*SETS*/", d(sets)).replace("/*ROWS*/", d(ROWS)).replace("/*LINES*/", d(LINES))
    return cp.shell("⚖️ 종목 비교", (
        f"{bar(PAGE)}<h1>⚖️ 종목 비교</h1><p class='sub'>나라가 달라도 같은 식으로 · 최대 {MAX}곳</p>{panel('compare')}{GUIDE}<div id='cos' class='cx'></div>"
        "<div class='find'><input id='q' type='search' autocomplete='off' placeholder='회사 이름이나 티커를 넣고 엔터 (예: 한미반도체, NVDA)' aria-label='견줄 회사 찾기'><div id='hits' class='hits' hidden></div></div>"
        "<div class='pre pg'>묶음 " + "".join(f"<button type='button' data-gt='{i}' aria-pressed='{str(not i).lower()}'>{g}</button>" for i, (g, _x) in enumerate(gs)) + "</div>"
        + "".join(f"<div class='pre' data-gs='{i}'{' hidden' if i else ''}>" + "".join(f"<button type='button' data-sets='{sets.index(x)}'>{x[0]}</button>" for x in xs) + "</div>" for i, (_g, xs) in enumerate(gs))
        + "<div id='msg' role='status' class='nt'></div>"
        "<div class='two'><div class='card'><div class='hd'><h2>주가</h2><span id='pxs' class='segs'></span></div><div id='pxr' class='rd'></div><div id='px'></div><p id='pxn' class='nt'></p></div>"
        "<div class='card'><div class='hd'><h2>추이</h2><span id='trs' class='segs'></span></div><div id='trr' class='rd'></div><div id='tr'></div><p id='trn' class='nt'></p></div></div>"
        f"<div class='card'><div class='scroll' id='tbl'></div><p id='note' class='nt'></p></div><script>{js}</script>"), CSS + BOX)


def regenerate() -> bool:
    return cp.save(PAGE, render())
