"""분야 → 회사 → 단계 화면 틀 — 🤖 휴머노이드와 🎂 AI 5단 층별 화면이 같이 쓴다(자료는 `bot.chain_map`)."""
from __future__ import annotations

import html
import json

from bot.humanoid_catalog import Topic
from bot.period import JS as PERIOD_JS

CSS = """
.map{display:grid;grid-template-columns:300px 1fr;gap:16px;align-items:start}
.map>div{min-width:0}
.segs{min-width:0}.seg{min-width:0;max-width:100%;overflow-x:auto}.seg button{white-space:nowrap;flex:none}
.bodyfig{width:100%;max-width:300px;margin:0 auto;display:block}
.bodyfig .b{fill:var(--sel);stroke:var(--border);stroke-width:1.5}
.bodyfig .h{cursor:pointer}
.bodyfig .h circle{fill:var(--card);stroke:var(--accent);stroke-width:2}
.bodyfig .h.on circle{fill:var(--accent)}
.bodyfig .h text{font-size:10px;font-weight:700;fill:var(--accent);text-anchor:middle;pointer-events:none}
.bodyfig .h.on text{fill:var(--card)}
.pl{display:grid;gap:8px}
.pl button{display:flex;gap:10px;align-items:center;width:100%;text-align:left;border:1px solid var(--border);border-radius:10px;background:var(--card);color:var(--text);font:inherit;padding:9px 12px;cursor:pointer}
.pl button:hover{border-color:var(--accent)}
.pl .no{flex:none;width:22px;height:22px;border-radius:50%;background:var(--sel);color:var(--accent);font-size:12px;font-weight:700;display:grid;place-items:center}
.pl b{color:var(--strong);font-weight:600;flex:1;min-width:0}
.pl small{color:var(--muted);text-align:right}
.vd{display:inline-block;border-radius:6px;padding:1px 7px;font-size:12px;font-weight:600;white-space:nowrap}
.vd.sales{background:#e5484d22;color:var(--up)}
.vd.order{background:#e0a03022;color:var(--hot)}
.vd.test{background:#8b5cf622;color:var(--accent)}
.vd.plan{background:#3b82f622;color:var(--down)}
.vd.rb{background:#8882;color:var(--text)}
.vd.end,.vd.cut{background:#e5484d;color:#fff}
.gone{border-left:3px solid var(--up);padding-left:8px}
.off{opacity:.6;text-decoration:line-through}
.vd.none{background:#8882;color:var(--muted)}
.cl{border-top:1px solid var(--row);padding:10px 0}
.cl:first-of-type{border-top:0}
.cl p{margin:4px 0 0;line-height:1.6}
.cl small{color:var(--muted)}
.cl q{display:block;margin-top:4px;color:var(--muted);font-size:12.5px}
td.nm{white-space:normal;min-width:130px}
.bodyfig .bt{font-size:9px;fill:var(--muted);text-anchor:start}
.bodyfig .h .bt{font-weight:400;fill:var(--text)}
.bodyfig .ln{stroke:var(--border);stroke-width:2}
.lay{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 10px}
.lay a{border:1px solid var(--border);border-radius:999px;padding:4px 11px;font-size:12.5px;color:var(--text);text-decoration:none;background:var(--card)}
.lay a{white-space:nowrap}
@media(max-width:700px){.lay.many{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px}}
.lay a.on{border-color:var(--accent);color:var(--accent);font-weight:700}
.lead{margin:2px 0 8px;line-height:1.6}
.pxc svg{display:block;width:100%;touch-action:pan-y}
.pxc text{font-size:11px;fill:var(--muted)}
.pxl{stroke:var(--accent);fill:none;stroke-width:2}
.pxb{stroke:var(--muted);fill:none;stroke-width:1.5}
.pxs{fill:var(--accent);opacity:.28}
.pxg{stroke:var(--row)}
.pxa{stroke:var(--hot);stroke-dasharray:4 3}
.pxh{stroke:var(--muted);stroke-width:1}
.key{display:inline-block;width:16px;border-top:3px solid var(--accent);margin-right:5px;vertical-align:4px}
.key.b{border-color:var(--muted)}.key.a{border-top:2px dashed var(--hot)}
.ps{display:inline-block;width:56px;height:6px;border-radius:3px;background:var(--sel);vertical-align:2px;margin-right:6px;overflow:hidden}
.pn{display:inline-block;min-width:58px}
.ps i{display:block;height:100%;background:var(--accent)}
tr.sel{background:var(--sel)}
.ph{display:none}
@media(max-width:640px){.ph{display:inline}.per th small{display:none}}
@media(max-width:820px){.map{grid-template-columns:1fr}.bodyfig{max-width:210px}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>단계</b>는 근거가 말하는 만큼만 적습니다. <span class='vd sales'>매출 발생</span> 이미 팔고 있음 · <span class='vd order'>수주·계약</span> 계약이나 주문이 있음 · <span class='vd test'>시제품·협의</span> 표본·시험·평가 단계 · <span class='vd plan'>개발·계획</span> 하겠다고 밝힘 · <span class='vd none'>후보</span> 이 분야 회사지만 {short} 계약은 확인되지 않음.</li>
<li><b>한국 공급계약 공시</b>는 매주 월요일에 지난 공시를 훑어 반영합니다. 공시에 {short} 용도가 적힌 계약만 수주로 올리고, 관련 품목이라고만 적혀 있으면 <span class='vd rb'>{rb}</span> 으로 따로 적어 단계를 올리지 않습니다. 상대나 계약 이름을 가린 공시는 놓칠 수 있습니다.</li>
<li>계약이 깨지면 <span class='vd end'>취소·해지</span> 를 붙이고 그 근거를 단계에서 뺍니다. <span class='vd cut'>축소·지연</span> 은 표시만 하고 단계는 그대로 둡니다.</li>
<li><b>새 분야 후보</b>는 {n}개 {unit}에 안 맞는 것이 소식에 나올 때 생깁니다.</li>
<li><b>매출 전년비는 회사 전체 숫자</b>입니다. {short} 매출만 따로 밝히는 회사는 많지 않습니다. 대만은 최근 석 달 월매출, 한국은 DART, 미국은 SEC, 중국·홍콩은 공시 집계(동방재부), 나머지는 Yahoo 분기입니다. 반기만 보고하는 회사는 여섯 달 숫자이고 기간을 '1~6월'처럼 적습니다. 분기도 반기도 없는 유럽 회사는 '25년 한 해'처럼 한 해 매출을 앞 해와 견주며, 가운데값에는 넣지 않습니다.</li>
<li><b>원문 확인</b>은 서버가 기사·공시를 받아 회사 이름과 {word} 이야기가 있는지 대조한 결과입니다. 내용 해석까지 보증하지는 않으니 중요한 판단은 원문을 여십시오. 원문과 어긋난 근거는 화면에서 빠집니다.</li>
<li><b>매주 월요일 07:30에 한 번</b> 전체를 새로 고칩니다. 이때 AI가 새 소식을 찾고(Claude 구독 한도 — 오후까지 막히면 Gemini가 대신), 공시·원문 대조·회사 매출도 함께 갱신합니다. 인용한 문장이 원문에 그대로 없으면 버립니다. 공급사를 밝히지 않는 회사 이야기는 <b>보도</b>일 뿐입니다.</li>
<li>업황 참고로 붙인 교역 통계는 {short}보다 훨씬 넓은 품목입니다. 방향만 보십시오.</li></ul></details>"""

JS = r"""
var D=JSON.parse(document.getElementById('data').textContent),C=D.cos,P=D.parts,F={t:D.tab||'part',p:'',m:'',s:'',n:40,x:'',y:60},$=function(s){return document.querySelector(s)};
var ST={sales:'매출 발생',order:'수주·계약',test:'시제품·협의',plan:'개발·계획','':'후보',rb:D.rb,cut:'축소·지연',end:'취소·해지'},SW=D.sw||'매출·계약',SO=['sales','order','test','plan',''],MK={KR:'한국',US:'미국',TW:'대만',JP:'일본',CN:'중국',EU:'유럽'};
for(var _k in D.st||{})ST[_k]=D.st[_k];
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
var N=D.new||[],AP=P.concat(N);
function pc(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%</span>'}
function vd(s){return '<span class="vd '+(s||'none')+'">'+ST[s]+'</span>'}
function ym(y){return y.slice(2,4)+'년 '+(+y.slice(5))+'월'}
//PERIOD
function pn(k){for(var i=0;i<AP.length;i++)if(AP[i].k===k)return AP[i].n.split(' — ')[0];return k}
function big(v){return v>=1e12?(v/1e12).toFixed(2)+'조':v>=1e8?Math.round(v/1e8).toLocaleString()+'억':Math.round(v/1e4).toLocaleString()+'만'}
var CU={KRW:'원',USD:'달러',JPY:'엔',TWD:'대만달러',CNY:'위안',HKD:'홍콩달러',EUR:'유로'};
function money(n){return big(n[1])+' '+(CU[n[2]]||n[2])}
function of(k){return C.filter(function(c){return c.p.indexOf(k)>=0})}
function dead(x){return !!x.gone&&x.gone[0]==='end'}
function part1(c,k){var b=c.c.filter(function(x){return x.p===k&&!dead(x)}),a=b.filter(function(x){return !x.old});if(!a.length)a=b;for(var i=0;i<SO.length;i++)for(var j=0;j<a.length;j++)if(a[j].s===SO[i])return SO[i];return ''}
function row(c,k){var x=c.c.filter(function(x){return !k||x.p===k})[0]||c.c[0],s=k?part1(c,k):c.s;return '<tr class="pick" data-c="'+esc(c.t)+'"><td class="nm"><b>'+esc(c.n)+'</b> <span class="ph">'+vd(s)+'</span><small>'+esc(c.t)+' · '+(c.h||MK[c.m])+' · '+(k?esc(c.w):c.p.map(pn).map(esc).join(', '))+'</small></td><td class="l">'+vd(s)+'</td><td class="l nm">'+(x&&(!k||x.p===k)?esc(x.who)+'<small>'+ym(x.ym)+'</small>':'<span class="flat">—</span>')+'</td><td>'+pc(c.num&&c.num[3])+(c.num?'<small>'+esc(ql(c.num[0]))+'</small>':'')+'</td>'+(D.op?'<td>'+opm(c)+'</td>':'')+'</tr>'}
function opm(c){var o=c.op;return !o?'<span class="flat">—</span>':'<span class="'+(o[2]<0?'down':'')+'">'+o[2].toFixed(1)+'%</span>'+(c.num&&c.num[0]===o[0]?'':'<small>'+esc(ql(o[0]))+'</small>')+(o[3]==null?'':'<small>1년 전 '+o[3].toFixed(1)+'%</small>')}
function table(a,k){return '<div class="scroll"><table><thead><tr><th>회사</th><th class="l">단계</th><th class="l">상대</th><th>'+(D.net?'순이익':'매출')+' 전년비<small>1년 전 같은 분기 대비</small></th>'+(D.op?'<th>영업이익률</th>':'')+'</tr></thead><tbody>'+a.map(function(c){return row(c,k)}).join('')+'</tbody></table></div>'}
function seg(k,o){return '<span class="seg">'+o.map(function(x){return '<button data-f="'+k+'" data-v="'+x[0]+'"'+(String(F[k])===String(x[0])?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
function fig(){if(D.bands)return bands();var b=function(x,y,w,h,r){return '<rect class="b" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'"/>'};
 return '<svg class="bodyfig" viewBox="0 0 220 410" role="img" aria-label="휴머노이드 부위">'+b(88,34,44,46,16)+b(102,80,16,12,3)+b(70,92,80,96,16)+b(80,192,60,26,9)+b(48,94,20,70,10)+b(152,94,20,70,10)+b(42,168,18,58,9)+b(160,168,18,58,9)+b(36,230,24,26,9)+b(160,230,24,26,9)+b(80,222,26,82,12)+b(114,222,26,82,12)+b(82,308,22,66,10)+b(116,308,22,66,10)+b(74,378,34,16,7)+b(112,378,34,16,7)
 +P.map(function(p,i){return '<g class="h'+(F.p===p.k?' on':'')+'" data-p="'+p.k+'"><circle cx="'+p.x+'" cy="'+p.y+'" r="11"/><text x="'+p.x+'" y="'+(p.y+3.5)+'">'+(i+1)+'</text></g>'}).join('')+'</svg>'}
function bands(){var y=8,o='',ix={};P.forEach(function(p,i){ix[p.k]=i});
 D.bands.forEach(function(g,gi){var ks=g[1],h=22+Math.ceil(ks.length/2)*34;if(gi)o+='<path class="ln" d="M110 '+(y-10)+'V'+y+'"/>';o+='<rect class="b" x="6" y="'+y+'" width="208" height="'+h+'" rx="10"/><text class="bt" x="14" y="'+(y+14)+'">'+esc(g[0])+'</text>';
  ks.forEach(function(k,i){var p=P[ix[k]],cx=24+(i%2)*102,cy=y+35+Math.floor(i/2)*34;o+='<g class="h'+(F.p===k?' on':'')+'" data-p="'+k+'"><circle cx="'+cx+'" cy="'+cy+'" r="11"/><text x="'+cx+'" y="'+(cy+3.5)+'">'+(ix[k]+1)+'</text></g><text class="bt" x="'+(cx+15)+'" y="'+(cy+3)+'">'+esc(p.n.split(/[(·,]/)[0].slice(0,9))+'</text>'});
  y+=h+10});
 return '<svg class="bodyfig" viewBox="0 0 220 '+y+'" role="img" aria-label="'+esc(D.title)+' 분야">'+o+'</svg>'}
function tabs(){return '<div class="tabs">'+(D.px?[['px','제품 마진']]:[]).concat(D.ex?[['ex','품목별 수출']]:[],[['part',D.unit+'별'],['co','전체 회사']],D.cap?[['cap',D.cap.head[0]]]:[],[['new','최근 소식']]).map(function(x){return '<button data-t="'+x[0]+'"'+(F.t===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</div>'}
function trade(p){var a=[];if(p.tr)a.push('각국 수입('+sp(p.tr.end)+') '+pc(p.tr.g)+(p.tr.kg==null?'':' · 물량 '+pc(p.tr.kg)));if(p.kx)a.push('한국 수출('+sp(p.kx.end)+') '+pc(p.kx.g)+' ('+esc(p.kx.n.join(', '))+')');return a.length?'<p class="note">업황 참고 — '+a.join(' · ')+'. 1년 전 같은 석 달과 견준 값이고 '+esc(D.short)+'보다 넓은 품목입니다.</p>':''}
function sum(a,k){var n={};a.forEach(function(c){var s=part1(c,k);n[s]=(n[s]||0)+1});return (n.sales||0)+(n.order||0)+'곳 '+SW+' / '+a.length+'곳'}
function usd(v){return v==null?'<span class="flat">—</span>':v.toLocaleString()}
function dif(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toLocaleString()+'</span>'}
function lvl(p){return p==null?'<span class="flat">—</span>':'<span class="ps"><i style="width:'+p+'%"></i></span><span class="pn">'+(p>=100?'최고':p<=0?'최저':p>=50?'상위 '+(100-p)+'%':'하위 '+p+'%')+'</span>'}
function pxrow(r,on){return '<tr class="pick'+(on?' sel':'')+'" data-x="'+r.k+'"><td class="nm"><b>'+esc(r.n)+'</b></td><td><b>'+usd(r.sp)+'</b></td><td>'+dif(r.sp==null||r.sp0==null?null:r.sp-r.sp0)+'</td><td>'+lvl(r.pos)+'</td><td>'+usd(r.now)+'</td><td>'+pc(r.m)+'</td><td>'+pc(r.y)+'</td></tr>'}
function back(e,n){var i=e.slice(0,4)*12+(+e.slice(5))-1-n;return ym(Math.floor(i/12)+'-'+('0'+(i%12+1)).slice(-2))}
function pxtab(a,on){var g='',o='',e=D.px.ym,t=ym(e),q=back(e,12);a.forEach(function(r){if(r.g!==g){g=r.g;o+='<tr><td colspan="7"><small>'+esc(g)+'</small></td></tr>'}o+=pxrow(r,r.k===on)});
 return '<div class="scroll"><table class="per"><thead><tr><th>제품</th><th>마진($/톤)<small>'+t+'</small></th><th>1년 전보다<small>'+q+' 대비</small></th><th>마진 수준<small>2015년 이후 중</small></th><th>수출단가($/톤)<small>'+t+'</small></th><th>전월비<small>'+back(e,1)+' 대비</small></th><th>전년비<small>'+q+' 대비</small></th></tr></thead><tbody>'+o+'</tbody></table></div>'}
function pxview(){var X=D.px,r=X.rows.filter(function(x){return x.k===F.x})[0]||X.rows.filter(function(x){return x.sp!=null})[0]||X.rows[0];F.x=r.k;
 return '<p class="lead"><b>'+esc(X.say)+'</b></p><div class="card pxc"><div class="hd"><h2>'+esc(r.n)+'</h2>'+seg('y',[[36,'3년'],[60,'5년'],[999,'2015년부터']])+'</div><div class="read" id="pxr"></div><div class="legend"><span><i class="key"></i>'+esc(r.n)+' 수출단가</span><span><i class="key b"></i>'+esc(X.base)+' 수입단가</span></div><svg id="pxa" role="img" aria-label="'+esc(r.n)+'와 '+esc(X.base)+' 단가"></svg><div class="legend"><span>마진(두 값의 차이)</span><span><i class="key a"></i>2015년 이후 평균</span></div><svg id="pxs" role="img" aria-label="마진"></svg></div><div class="card"><div class="hd"><h2>제품별 마진</h2><small class="flat">'+ym(X.ym)+' 통관 · 톤당 달러 · '+esc(X.base)+' '+usd(X.b[X.b.length-1])+'</small></div>'+pxtab(X.rows,r.k)+'<p class="note">제품을 누르면 위 그래프가 바뀝니다.</p></div>'}
function plot(A,ms){var N=ms.length,W=Math.max(A.clientWidth,280),L=46,R=8,x=function(i){return L+(W-L-R)*(N<2?0:i/(N-1))},g={W:W,L:L,R:R,N:N,x:x};
 function step(m){var p=Math.pow(10,Math.floor(Math.log(m)/Math.LN10)),q=m/p;return (q>5?2:q>2?1:.5)*p}
 g.axes=function(lo,hi,H){var t=step(Math.max(hi-lo,1e-6)),o='',y=function(z){return 8+(H-28)*(hi-z)/((hi-lo)||1)};for(var k=Math.ceil(lo/t);k*t<=hi+t*1e-6;k++){var v=+(k*t).toPrecision(6);o+='<line class="pxg" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'"/><text x="'+(L-6)+'" y="'+(y(v)+4)+'" text-anchor="end">'+v.toLocaleString()+'</text>'}
  var w=N>72?24:N>40?12:6,lx=-99;ms.forEach(function(m,i){if((+m.slice(5)===1||w===6&&+m.slice(5)===7)&&(w<24||m.slice(0,4)%2===0)&&x(i)-lx>44&&x(i)<W-20){lx=x(i);o+='<text x="'+x(i)+'" y="'+(H-4)+'" text-anchor="middle">'+m.slice(2).replace('-','.')+'</text>'}});return [o,y]};
 g.line=function(a,y,c){var d='',up=1;a.forEach(function(z,i){if(z==null){up=1;return}d+=(up?'M':'L')+x(i).toFixed(1)+' '+y(z).toFixed(1);up=0});return '<path class="'+c+'" d="'+d+'"/>'};
 g.bars=function(a,y){var o='',bw=Math.max((W-L-R)/N-1,1);a.forEach(function(z,i){if(z!=null){var x0=Math.max(L,x(i)-bw/2),x1=Math.min(W-R,x(i)+bw/2);o+='<rect class="pxs" x="'+x0+'" width="'+(x1-x0)+'" y="'+Math.min(y(z),y(0))+'" height="'+Math.abs(y(z)-y(0))+'"/>'}});return o};
 g.put=function(S,H,h,n){S.setAttribute('viewBox','0 0 '+W+' '+H);S.innerHTML=h+'<line class="pxh" id="pxh'+n+'" y1="8" y2="'+(H-20)+'" visibility="hidden"/>'};
 g.read=function(xs,say){function read(i,on){$('#pxr').innerHTML='<b>'+ym(ms[i])+'</b> '+say(i);['#pxh1','#pxh2'].forEach(function(e){var l=$(e);l.setAttribute('visibility',on?'visible':'hidden');l.setAttribute('x1',x(i));l.setAttribute('x2',x(i))})}
  read(N-1,0);xs.forEach(function(q){q.onpointermove=function(e){var c=q.getBoundingClientRect(),i=Math.round(((e.clientX-c.left)*W/c.width-L)/((W-L-R)/Math.max(N-1,1)));read(Math.max(0,Math.min(N-1,i)),1)};q.onpointerleave=function(){read(N-1,0)}})};
 return g}
function has(z){return z!=null}
function pxdraw(){var X=D.px,A=$('#pxa'),S=$('#pxs');if(!A)return;var r=X.rows.filter(function(x){return x.k===F.x})[0],k=Math.max(X.ms.length-F.y,0),v=r.v.slice(k),b=X.b.slice(k),s=v.map(function(x,i){return x==null||b[i]==null?null:x-b[i]}),g=plot(A,X.ms.slice(k));
 var q=g.axes(0,Math.max.apply(0,v.concat(b).filter(has))*1.05,230);g.put(A,230,q[0]+g.line(b,q[1],'pxb')+g.line(v,q[1],'pxl'),1);
 var sl=s.filter(has).concat([0],r.avg==null?[]:[r.avg]),p=g.axes(Math.min.apply(0,sl),Math.max.apply(0,sl)*1.05,150);
 g.put(S,150,p[0]+g.bars(s,p[1])+(r.avg==null?'':'<line class="pxa" x1="'+g.L+'" x2="'+(g.W-g.R)+'" y1="'+p[1](r.avg)+'" y2="'+p[1](r.avg)+'"/>'),2);
 g.read([A,S],function(i){return esc(r.n)+' '+usd(v[i])+' · '+esc(X.base)+' '+usd(b[i])+' · 마진 <b>'+usd(s[i])+'</b>'+(r.avg==null?'':' (평균 '+usd(r.avg)+')')})}
function exrow(r,on){return '<tr class="pick'+(on?' sel':'')+'" data-x="'+r.k+'"><td class="nm"><b>'+esc(r.n)+'</b></td><td>'+pc(r.y)+'</td><td>'+pc(r.q)+'</td><td>'+pc(r.c)+'</td><td><b>'+usd(r.now)+'</b></td><td>'+lvl(r.pos)+'</td></tr>'}
function extab(a,on){var g='',o='',t=sp(D.ex.ym),q=sp(D.ex.ym,1);a.forEach(function(r){if(r.g!==g){g=r.g;o+='<tr><td colspan="6"><small>'+esc(g)+'</small></td></tr>'}o+=exrow(r,r.k===on)});
 return '<div class="scroll"><table class="per"><thead><tr><th>품목</th><th>전년비<small>'+q+' 대비</small></th><th>물량<small>전년비</small></th><th>단가<small>전년비</small></th><th>금액(백만$)<small>'+t+' 합계</small></th><th>금액 수준<small>2015년 이후 중</small></th></tr></thead><tbody>'+o+'</tbody></table></div>'}
function exview(){var X=D.ex,r=X.rows.filter(function(x){return x.k===F.x})[0]||X.rows.filter(function(x){return x.now!=null})[0]||X.rows[0],w=r.imp?'수입':'수출';F.x=r.k;
 return '<p class="lead"><b>'+esc(X.say)+'</b></p><div class="card pxc"><div class="hd"><h2>'+esc(r.n)+'</h2>'+seg('y',[[36,'3년'],[60,'5년'],[999,X.ms[r.from].slice(0,4)+'년부터']])+'</div><div class="read" id="pxr"></div><div class="legend"><span>월 '+w+'액(백만달러)</span></div><svg id="pxa" role="img" aria-label="'+esc(r.n)+' 월 '+w+'액"></svg><div class="legend"><span><i class="key"></i>1kg 단가(달러)</span></div><svg id="pxs" role="img" aria-label="'+esc(r.n)+' 단가"></svg>'+(r.memo?'<p class="note">'+esc(r.memo)+'</p>':'')+'</div><div class="card"><div class="hd"><h2>품목별 수출</h2><small class="flat">'+sp(X.ym)+' 합계를 '+sp(X.ym,1)+'과 비교 · 관세청 확정치</small></div>'+extab(X.rows,r.k)+'<p class="note">품목을 누르면 위 그래프가 바뀝니다. '+esc(X.note||'')+'</p></div>'}
function exdraw(){var X=D.ex,A=$('#pxa'),S=$('#pxs');if(!A)return;var r=X.rows.filter(function(x){return x.k===F.x})[0];if(!r.u.length){$('#pxr').innerHTML='아직 받지 않은 품목입니다.';return}
 var k=Math.max(X.ms.length-F.y,r.from),u=r.u.slice(k),w=r.w.slice(k),g=plot(A,X.ms.slice(k)),q=g.axes(0,(Math.max.apply(0,u)||1)*1.05,230),wl=w.filter(has),p=g.axes(0,(Math.max.apply(0,wl.concat([0]))||1)*1.05,150);
 g.put(A,230,q[0]+g.bars(u,q[1]),1);g.put(S,150,p[0]+g.line(w,p[1],'pxl'),2);
 g.read([A,S],function(i){return (r.imp?'수입':'수출')+' <b>'+usd(u[i])+'</b>백만달러 · 1kg '+usd(w[i])+'달러'})}
function capview(){var A=D.cap;return '<div class="card"><div class="hd"><h2>'+esc(A.head[1])+'</h2></div><div class="scroll"><table><thead><tr><th>'+esc(A.head[2])+'</th><th>'+esc(A.head[3])+'</th><th class="l">상태</th></tr></thead><tbody>'+A.rows.map(function(r){return '<tr'+(r[2]?' class="pick" data-c="'+esc(r[2])+'"':'')+'><td class="nm"><b>'+esc(r[1])+'</b> <span class="ph">'+esc(r[4])+'</span><small>'+esc(r[0])+' · '+esc(r[5])+(r[6]?' <a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(r[6])+'">출처</a>':'')+'</small></td><td>'+(r[3]==null?'<span class="flat">미정</span>':typeof r[3]==='string'?esc(r[3]):dif(r[3]))+'</td><td class="l">'+esc(r[4])+'</td></tr>'}).join('')+'</tbody></table></div><p class="note">'+esc(A.note)+'</p></div>'}
function home(){var h=(D.pxsay?'<p class="note"><b>주가</b> '+esc(D.pxsay)+'</p>':'')+tabs();
 if(F.t==='px')h+=pxview();
 else if(F.t==='ex')h+=exview();
 else if(F.t==='cap')h+=capview();
 else if(F.t==='part'){
  h+='<div class="map"><div class="card">'+fig()+'</div><div>';
  if(!F.p)h+='<div class="pl">'+P.map(function(p,i){return '<button data-p="'+p.k+'"><span class="no">'+(i+1)+'</span><b>'+esc(p.n)+'</b><small>'+sum(of(p.k),p.k)+'</small></button>'}).join('')+(N.length?'<h2>새 분야 후보</h2><p class="note">주간 조사에서 위 '+P.length+'개 '+D.unit+'에 안 맞는 것으로 나온 분야입니다.</p>'+N.map(function(p){return '<button data-p="'+esc(p.k)+'"><span class="no">+</span><b>'+esc(p.n)+'</b><small>'+of(p.k).length+'곳</small></button>'}).join(''):'')+'</div>';
  else{var p=AP.filter(function(x){return x.k===F.p})[0],a=of(p.k).sort(function(x,y){return SO.indexOf(part1(x,p.k))-SO.indexOf(part1(y,p.k))});
   h+='<div class="card"><button class="link" data-p="">← 모든 '+D.unit+'</button><h2>'+esc(p.n)+'</h2><p>'+esc(p.w)+'</p><p><b>체크포인트</b> '+esc(p.t)+'</p>'+trade(p)+'</div>'+(D.px&&D.px.rows.some(function(r){return r.p===p.k})?'<div class="card"><div class="hd"><h2>이 분야 제품의 마진</h2><small class="flat">'+ym(D.px.ym)+' 통관 · 톤당 달러</small></div>'+pxtab(D.px.rows.filter(function(r){return r.p===p.k}),'')+'</div>':'')+(D.ex&&D.ex.rows.some(function(r){return r.p===p.k})?'<div class="card"><div class="hd"><h2>이 분야 품목의 수출</h2><small class="flat">'+sp(D.ex.ym)+' 합계를 '+sp(D.ex.ym,1)+'과 비교 · 관세청 확정치</small></div>'+extab(D.ex.rows.filter(function(r){return r.p===p.k}),'')+'</div>':'')+'<div class="card">'+table(a,p.k)+'</div>'}
  h+='</div></div>';
 }else if(F.t==='co'){
  var a=C.filter(function(c){return(!F.m||c.m===F.m)&&(!F.s||(F.s==='x'?!c.s:c.s===F.s))});
  h+='<div class="hd"><span class="segs">'+seg('m',[['','전체'],['KR','한국'],['US','미국'],['TW','대만'],['JP','일본'],['CN','중국'],['EU','유럽']])+seg('s',D.st?[['','모든 단계'],['sales',ST.sales],['order',ST.order],['test',ST.test],['plan',ST.plan],['x',ST['']]]:[['','모든 단계'],['sales','매출'],['order','수주'],['test','시제품'],['plan','계획'],['x','후보']])+'</span></div><div class="card"><div class="hd"><h2>관련 상장사</h2><small class="flat">'+a.length+'곳</small></div>'+(a.length?table(a.slice(0,F.n),''):'<p class="empty">해당하는 회사가 없습니다.</p>')+(a.length>F.n?'<button class="more" data-more="1">더 보기</button>':'')+'</div>';
 }else{
  var x=[];C.forEach(function(c){c.c.forEach(function(y){x.push([c,y])})});x.sort(function(a,b){return b[1].ym<a[1].ym?-1:b[1].ym>a[1].ym?1:SO.indexOf(a[1].s)-SO.indexOf(b[1].s)});
  h+='<div class="card"><div class="hd"><h2>근거 '+x.length+'건</h2><small class="flat">'+esc(D.scan||D.day||'새 근거는 매주 월요일에 찾습니다')+'</small></div>'+x.slice(0,F.n).map(function(y){return cl(y[1],y[0])}).join('')+(x.length>F.n?'<button class="more" data-more="1">더 보기</button>':'')+'</div>';
 }
 $('#main').innerHTML=h;if(F.t==='px')pxdraw();if(F.t==='ex')exdraw()}
function cl(x,c){var ok=x.dart?'DART 공시':x.ok===1?'✅ 원문 확인':x.ok===2?'원문을 서버가 못 읽음':'원문 확인 전';
 return '<div class="cl">'+vd(x.s)+' '+(c?'<button class="link" data-c="'+esc(c.t)+'">'+esc(c.n)+'</button> ':'')+'<small>'+ym(x.ym)+' · '+esc(pn(x.p))+' · 상대 '+esc(x.who)+(x.old?' · ⚠️ 1년 넘은 근거':'')+'</small><p'+(dead(x)?' class="off"':'')+'>'+esc(x.x)+'</p>'+(x.gone?'<p class="gone">'+vd(x.gone[0])+' '+ym(x.gone[1])+' · '+esc(x.gone[2])+' <a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(x.gone[3])+'">원문</a></p>':'')+(x.q?'<q>'+esc(x.q)+'</q>':'')+'<small><a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(x.u)+'">'+esc(x.u.split('/')[2])+' 원문</a> · '+ok+(x.at?' · '+esc(x.at)+' 추가':'')+'</small></div>'}
function detail(t){var c=C.filter(function(x){return x.t===t})[0];if(!c)return home();var n=c.num;
 $('#main').innerHTML='<div class="card"><div class="top"><div><button class="link" data-home="1">← 목록</button><h2>'+esc(c.n)+' '+vd(c.s)+'</h2><small>'+esc(c.t)+' · '+(c.h||MK[c.m])+' · '+esc(c.w)+'</small></div><a class="link" href="lookup/'+encodeURIComponent(c.t)+'">종목 보기 →</a></div><div class="stats"><div><small>맡는 '+D.unit+'</small>'+c.p.map(function(k){return '<button class="link" data-p="'+esc(k)+'">'+esc(pn(k))+'</button>'}).join(' ')+'</div>'+(n?'<div><small>'+esc(ql(n[0]))+(D.net?' 순이익':' 매출')+'</small>'+money(n)+'</div><div><small>전년비('+esc(ql(n[0],1))+' 대비)</small>'+pc(n[3])+'</div>':'')+(c.op?'<div><small>영업이익률('+esc(ql(c.op[0]))+')</small>'+opm({num:c.op,op:c.op})+'</div>':'')+'</div><p class="note">'+(D.net?'순이익':'매출')+'은 회사 전체 숫자입니다'+(n?'('+esc(n[4])+')':'. 아직 받지 못했습니다')+'.</p></div><div class="card"><div class="hd"><h2>'+esc(D.short)+' 근거</h2></div>'+(c.c.length?c.c.map(function(x){return cl(x)}).join(''):'<p class="empty">계약이나 매출이 확인된 근거가 없습니다. 이 분야 회사라 후보로만 적었습니다.</p>')+'</div>'}
function route(){var m=/^#c=(.+)$/.exec(location.hash);if(m)detail(decodeURIComponent(m[1]));else home()}
document.addEventListener('click',function(e){var t=e.target.closest('a,[data-t],[data-p],[data-x],[data-f],[data-c],[data-more],[data-home]');if(!t||t.tagName==='A')return;
 if(t.hasAttribute('data-t')){F.t=t.getAttribute('data-t');F.n=40;home()}
 else if(t.hasAttribute('data-p')){F.p=t.getAttribute('data-p');F.t='part';if(location.hash)location.hash='';else home()}
 else if(t.hasAttribute('data-x')){F.x=t.getAttribute('data-x');var kx=t.getAttribute('data-x');F.t=D.ex&&D.ex.rows.some(function(r){return r.k===kx})?'ex':'px';if(location.hash)location.hash='';else home();var g=$('.pxc');if(g&&g.scrollIntoView)g.scrollIntoView({block:'nearest'})}
 else if(t.hasAttribute('data-f')){F[t.getAttribute('data-f')]=t.getAttribute('data-v');F.n=40;home()}
 else if(t.hasAttribute('data-more')){F.n+=60;home()}
 else if(t.hasAttribute('data-home')){location.hash=''}
 else{location.hash='c='+encodeURIComponent(t.getAttribute('data-c'));$('#hits').hidden=true;$('#q').value=''}});
$('#q').addEventListener('input',function(){var q=this.value.replace(/\s/g,'').toLowerCase(),b=$('#hits');if(!q){b.hidden=true;return}
 var a=C.filter(function(c){return (c.n+c.t+c.w+c.c.map(function(x){return x.who}).join('')).replace(/\s/g,'').toLowerCase().indexOf(q)>=0}).slice(0,15);
 b.innerHTML=a.length?a.map(function(c){return '<button data-c="'+esc(c.t)+'"><small>'+esc(c.t)+'</small><span>'+esc(c.n)+' <small>'+ST[c.s]+'</small></span></button>'}).join(''):'<p class="empty">찾는 회사가 없습니다.</p>';b.hidden=false});
window.addEventListener('hashchange',function(){route();window.scrollTo(0,0)});
window.addEventListener('resize',function(){if(F.t==='px')pxdraw();if(F.t==='ex')exdraw()});
route();
var on=$('.lay .on');if(on&&on.parentNode)on.parentNode.scrollLeft=on.offsetLeft-60;
""".replace("//PERIOD\n", PERIOD_JS)

# 🎂 AI 5단 안의 화면 묶음 — 메인에는 'AI 5단' 하나만 두고 여기서 오간다(사용자 2026-12-26 "대시보드가 너무 많이 생겼어").
TABS = [("ai_stack.html", "🎂 전체"), ("ai_layer1.html", "1층 에너지"), ("ai_layer2.html", "2층 칩"), ("ai_layer3.html", "3층 인프라"), ("ai_layer4.html", "4층 모델"),
        ("ai_layer5.html", "5층 응용·에이전트"), ("humanoid.html", "🤖 휴머노이드"), ("agents.html", "🕸️ 에이전트 겹침"), ("memory_cycle.html", "🔁 메모리 사이클")]


def tabs(page: str) -> str:
    return "<div class='lay'>" + "".join(f"<a href='{p}'{' class=on' if p == page else ''}>{n}</a>" for p, n in TABS) + "</div>"


def shell(title: str, body: str, css: str = "") -> str:
    from bot.tw_revenue_page import CSS as BASE
    from bot.tw_revenue_page import THEME_JS
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{BASE}{CSS}{css}</style></head><body>{THEME_JS}<div class='wrap'><div class='nav'><a href='market.html'>← 메인</a></div>{body}</div></body></html>")


def blob(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def render(d: dict, t: Topic, *, sub: str, market: tuple[str, str], hint: str, nav: str = "", lead: str = "", bands: tuple = (), guide: str = "", box: str = "") -> str:
    from bot.ideas import CSS as idea_css
    d = {**d, "title": t.title, "short": t.short, "unit": t.unit, "rb": t.weak_word}
    if bands:
        more = [p["k"] for p in d["parts"] if p["k"].startswith("new:")]          # 화면에서 정식으로 넣은 분야
        d["bands"] = [[n, ks.split()] for n, ks in bands] + ([["새로 넣은 분야", more]] if more else [])
    n = sum(bool(c["c"]) for c in d["cos"])
    return shell(f"{t.emoji} {t.title}", (
        f"<h1>{t.emoji} {html.escape(t.title)}</h1><p class='sub'>{html.escape(sub)} · 상장사 {len(d['cos'])}곳 중 근거가 있는 곳 {n}곳</p>{nav}"
        + (f"<p class='lead'>{html.escape(lead)}</p>" if lead else "")
        + f"<p class='note'>{html.escape(market[0])} <a class='link' target='_blank' rel='noopener noreferrer' href='{html.escape(market[1])}'>출처</a></p>"
        f"<div class='find'><input id='q' type='search' autocomplete='off' placeholder='회사·고객 찾기 (예: {html.escape(hint)})' aria-label='회사·고객 찾기'><div id='hits' class='hits' hidden></div></div>"
        + (guide or GUIDE.format(short=t.short, unit=t.unit, rb=t.weak_word, n=len(t.parts), word=t.about_word))
        + f"{box}<div id='main'></div><script id='data' type='application/json'>{blob(d)}</script><script>{JS}</script>"), idea_css if box else "")


def save(page: str, text: str) -> bool:
    from bot.dashboard import ARCHIVE_ROOT
    from bot.update_key import write_text_if_changed
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    return write_text_if_changed(ARCHIVE_ROOT / page, text)
