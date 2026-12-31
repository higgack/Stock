"""🛍️ 소비재 성장 화면 — `consumer_growth.html`. 숫자를 다 싣고 브라우저가 그린다(자료는 `bot.consumer_growth`)."""
from __future__ import annotations

import html
import json
import logging

from bot import consumer_growth as cg
from bot.period import JS as PERIOD_JS
from bot.trend_catalog import LANDS

log = logging.getLogger("bot.consumer_growth_page")
PAGE = "consumer_growth.html"

CSS = """
.segs{min-width:0}.seg{min-width:0;max-width:100%;overflow-x:auto}.seg button{white-space:nowrap;flex:none}
.nm b{color:var(--strong);font-weight:600}
.sp{width:90px;height:26px;vertical-align:middle}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.vd{display:inline-block;border-radius:6px;padding:1px 7px;font-size:12px;font-weight:600;white-space:nowrap}
.vd.hot{background:#e5484d22;color:var(--up)}
.vd.up{background:#e0a03022;color:var(--hot)}
.vd.price{background:#8b5cf622;color:var(--accent)}
.vd.flat,.vd.none{background:#8882;color:var(--muted)}
.vd.down{background:#3b82f622;color:var(--down)}
.trs{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:12px;margin-bottom:14px}
.tr{border:1px solid var(--border);border-radius:12px;padding:13px 14px;background:var(--card);cursor:pointer;min-width:0}
.tr:hover{border-color:var(--accent)}
.tr h3{margin:0 0 5px;font-size:15px;color:var(--strong);display:flex;justify-content:space-between;gap:8px;align-items:center}
.tr p{margin:6px 0 0;font-size:13px;line-height:1.55;color:var(--text)}
.nums{font-size:13px}
.tr .cs{color:var(--muted);font-size:12px;margin-top:7px}
.two .card{margin:0;min-width:0}
td.nm{white-space:normal;min-width:120px}
@media(max-width:900px){.two{grid-template-columns:1fr}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>트렌드</b>의 성장률은 UN 무역통계(각국 세관 신고)의 최근 석 달 수입을 1년 전 같은 석 달과 견준 값입니다. 두 기간을 모두 낸 나라만 셉니다. 보통 두세 달 늦습니다.</li>
<li>판정은 소비재 전체 평균과 견줍니다. <b>넓게 확산</b>은 10% 넘게 늘고 평균보다 8%p 빠르며 나라 열에 여섯 이상이 늘린 것입니다. <b>성장</b>은 평균보다 2%p 넘게 빠른 것, <b>값 위주</b>는 금액은 늘었지만 물량이 2% 넘게 준 것, <b>줄어듦</b>은 2% 넘게 준 것, 나머지는 <b>제자리</b>입니다. K뷰티·K라면·K푸드·김은 각국이 사들인 <b>한국산</b>으로 판정합니다.</li>
<li><b>한국 수출</b>은 관세청 확정치(매월 15일 무렵 전월분)라 각국 수입 통계보다 한두 달 빠릅니다. 회사는 한국, 미국, 유럽, 일본, 중국, 홍콩, 대만 순으로 적고, 위 단추로 한 나라만 골라 볼 수 있습니다. 나라는 상장한 곳입니다.</li>
<li>금액은 달러라 물가와 환율이 섞입니다. <b>물량</b>이 같이 늘었는지 보십시오. 자기 나라에서 만들어 파는 것은 수입에 안 잡혀 <b>회사 실적</b>으로 봅니다.</li>
<li>특징과 주의 글은 미리 적어 둔 설명이고, 성장 판정은 통계만 씁니다. <b>새 후보</b>는 AI가 매주 웹에서 찾은 것이라 통계가 붙기 전에는 미확인입니다.</li>
<li><b>회사 부문</b>은 회사가 분기 공시에 직접 적은 <b>부문·제품·지역별 매출</b>입니다. 순위는 성장률이 아니라 <b>성장률이 직전 분기보다 몇 %p 움직였나</b>로 매깁니다. 20%에서 45%로 뛰면 +25%p 입니다.</li>
<li><b>전년비</b>는 같은 보고서에 적힌 1년 전 값과 견줍니다. 부문을 다시 나눈 회사도 같은 기준끼리 비교됩니다.</li>
<li>분기 실적에서 확인하는 숫자라 유행보다 한두 달 늦습니다. 끝난 달은 회사마다 다릅니다(예: 8~10월).</li>
<li>갑자기 100% 넘게 뛴 곳은 <b>인수나 사업 이관</b>일 수 있습니다. 공시로 확인하십시오. 작은 부문(분기 매출 미국 2천만 달러, 한국 50억원 미만)은 순위에 넣지 않습니다.</li>
<li><b>4분기</b>는 따로 공시되지 않아 연간에서 앞 세 분기를 뺀 값이고 <span class='tag'>계산</span> 표시를 붙입니다.</li>
<li>미국은 SEC, 한국은 DART 원본입니다. 한국은 부문까지 전산 형식으로 내는 회사만 나옵니다. <b>유럽·일본·중국·홍콩·대만</b> 회사는 부문 자료가 없어 회사 전체 매출만 싣습니다(대만은 거래소 공시, 나머지는 야후). 유럽과 홍콩은 반년마다 내는 회사가 많아 그때는 반기끼리 견줍니다. 회사마다 엿새에 한 번 다시 받습니다.</li></ul></details>"""

JS = r"""
var D=JSON.parse(document.getElementById('data').textContent),R=D.rows,T=D.T||{tr:[],pr:[],cand:[],ccs:[],why:{}},F={mk:'',cat:'',ax:'',t:'tr',sort:'v',g:'',s:''},$=function(s){return document.querySelector(s)};
var AX={seg:'부문',prod:'제품',geo:'지역',all:'회사 전체'};
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function pc(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%</span>'}
function pp(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%p</span>'}
var LD=D.lands||{},WON={JPY:'엔',CNY:'위안',HKD:'홍콩달러',TWD:'대만달러',EUR:'유로',GBP:'파운드',CHF:'스위스프랑',SEK:'크로나',DKK:'덴마크크로네',NOK:'노르웨이크로네',PLN:'즈워티',AUD:'호주달러',INR:'루피',MXN:'페소'};
function money(v,mk,c){if(c&&c!=='USD'&&c!=='KRW'||mk&&mk!=='US'&&mk!=='KR'&&!c)return (v>=1e12?(v/1e12).toFixed(2)+'조':v>=1e10?Math.round(v/1e8).toLocaleString()+'억':(v/1e8).toFixed(1)+'억')+(c?WON[c]||' '+esc(c):' (통화 미확인)');if(mk==='KR')return v>=1e12?(v/1e12).toFixed(2)+'조원':Math.round(v/1e8).toLocaleString()+'억원';return v>=1e9?'$'+(v/1e9).toFixed(2)+'B':'$'+Math.round(v/1e6).toLocaleString()+'M'}
function lands(has,all){return [['',all]].concat(Object.keys(LD).filter(function(k){return has(k)}).map(function(k){return [k,LD[k]]}))}
function first(cs){return F.mk?cs.filter(function(c){return c[4]===F.mk}).concat(cs.filter(function(c){return c[4]!==F.mk})):cs}
function per(r){var a=new Date(+new Date(r.s)+15*864e5).getUTCMonth()+1;var y=+r.ym.slice(2,4),m=+r.ym.slice(5);return a>m?(y-1)+'년 '+a+'월~'+y+'년 '+m+'월':y+'년 '+a+'~'+m+'월'}
function nm(r){return r.axis==='all'?esc(r.c):esc(r.c)+' <b>'+esc(r.n)+'</b>'}
function spark(r){var a=r.ser.filter(function(x){return x[2]!=null}).slice(-8);if(a.length<2)return '';var y=a.map(function(x){return x[2]}),lo=Math.min.apply(0,y),hi=Math.max.apply(0,y),w=hi-lo||1;
 return '<svg class="sp" viewBox="0 0 90 26" aria-hidden="true"><polyline fill="none" stroke="var(--hot)" stroke-width="1.6" points="'+y.map(function(v,i){return (3+i*84/(y.length-1)).toFixed(1)+','+(23-(v-lo)/w*20).toFixed(1)}).join(' ')+'"/></svg>'}
function pick(){return R.filter(function(r){return(!F.mk||r.mk===F.mk)&&(!F.cat||r.cat===F.cat)&&(!F.ax||r.axis===F.ax)})}
function tr(r,why){return '<tr class="pick" data-i="'+R.indexOf(r)+'"><td class="nm">'+nm(r)+(r.how?'<span class="tag">계산</span>':'')+'<small>'+esc(r.tk||'')+' · '+esc(r.cat)+' · '+AX[r.axis]+' · '+per(r)+'</small></td><td class="l">'+spark(r)+'</td><td>'+money(r.v,r.mk,r.cur)+'</td><td>'+pc(r.y)+'</td><td>'+(why==='all'?pc(r.yp):pp(r.turn))+'</td></tr>'}
function table(rs,h,why){return '<div class="scroll"><table><thead><tr><th>브랜드·부문</th><th class="l">전년비 추이</th><th>분기 매출</th><th>전년비<small>1년 전 같은 분기 대비</small></th><th>'+h+'</th></tr></thead><tbody>'+rs.map(function(r){return tr(r,why)}).join('')+'</tbody></table></div>'}
function seg(k,o){return '<span class="seg">'+o.map(function(x){return '<button data-f="'+k+'" data-v="'+x[0]+'"'+(F[k]===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
var VD={hot:'넓게 확산',up:'성장',price:'값 위주',flat:'제자리',down:'줄어듦','':'통계 없음'},VS=['hot','up','price','flat','down',''];
function vd(s){return '<span class="vd '+(s||'none')+'">'+VD[s]+'</span>'}
function lk(c){return '<a class="link" href="lookup/'+encodeURIComponent(c[1])+'">'+esc(c[0])+'</a>'}
function mon(y){return y?y.slice(2,4)+'년 '+(+y.slice(5))+'월':''}
//PERIOD
function win(e){return sp(e)}
function co1(t){var a=t.cos.filter(function(c){return c[3]&&c[3].y!=null&&(!F.mk||c[4]===F.mk)}).sort(function(x,y){return y[3].y-x[3].y})[0];return a?esc(a[0])+' '+pc(a[3].y):''}
function tcard(t,i,c){var m=t.m,a=m?[(m.own?'한국산 수입 ':'수입 ')+pc(m.g),m.kg==null?'':'물량 '+pc(m.kg),m.of?m.up+'/'+m.of+'개국 증가':'']:[],b=co1(t);if(t.kx)a.push('한국 수출 '+pc(t.kx.g));if(b)a.push(b);if(t.w!=null)a.push('관심 '+pc(t.w));
 return '<div class="tr" data-tr="'+(c?'c':'')+i+'"><h3><span>'+esc(t.n)+'</span>'+(c&&!m?'<span class="vd none">미확인</span>':vd(t.s))+'</h3><div class="nums">'+(a.filter(Boolean).join(' · ')||'<span class="flat">확인된 숫자가 아직 없습니다</span>')+'</div><p>'+esc(t.tr)+'</p><div class="cs">'+first(t.cos).slice(0,5).map(function(c){return esc(c[0])}).join(' · ')+(t.cos.length>5?' 외 '+(t.cos.length-5):'')+'</div></div>'}
function why(){var y=T.why||{};return (y.trade?'<p class="warn">⚠️ '+esc(y.trade)+'</p>':'')+(y.wiki?'<p class="note">'+esc(y.wiki)+'</p>':'')}
function trends(){
 var gs=[];T.tr.forEach(function(t){if(gs.indexOf(t.g)<0)gs.push(t.g)});
 var a=T.tr.map(function(t,i){return [t,i]}).filter(function(x){return(!F.g||x[0].g===F.g)&&(!F.s||x[0].s===F.s)&&(!F.mk||x[0].cos.some(function(c){return c[4]===F.mk}))}).sort(function(x,y){return VS.indexOf(x[0].s)-VS.indexOf(y[0].s)||((y[0].m||{}).g||-1e9)-((x[0].m||{}).g||-1e9)});
 var h='<div class="hd"><span class="segs">'+seg('s',[['','전체']].concat(VS.slice(0,5).map(function(s){return [s,VD[s]]})))+seg('mk',lands(function(k){return T.tr.some(function(t){return t.cos.some(function(c){return c[4]===k})})},'모든 회사'))+'</span><select id="tg" aria-label="분야"><option value="">모든 분야</option>'+gs.map(function(g){return '<option'+(F.g===g?' selected':'')+'>'+esc(g)+'</option>'}).join('')+'</select></div>';
 h+='<p class="note">'+(T.end?'기준 '+win(T.end)+' · '+T.ccs.length+'개국 수입 · 1년 전 같은 석 달과 비교 · 소비재 전체 평균 '+pc(T.base):'교역 통계를 처음 받는 중입니다. 숫자는 받는 대로 채워집니다.')+'</p>'+why();
 h+='<div class="trs">'+a.map(function(x){return tcard(x[0],x[1])}).join('')+'</div>'+(a.length?'':'<div class="card"><p class="empty">해당하는 트렌드가 없습니다.</p></div>');
 if(!F.g&&!F.s&&!F.mk)h+='<div class="hd"><h2>새 후보</h2><small class="flat">'+esc((T.why&&T.why.scan)||'매주 금요일에 찾습니다')+'</small></div>'+(T.cand.length?'<p class="note">AI가 웹에서 찾아 근거를 붙인 후보입니다. 수입 통계가 붙기 전에는 미확인으로 둡니다. 정식 목록에 넣을지는 화면 위 \'넣을까요?\' 에서 정합니다.</p><div class="trs">'+T.cand.map(function(t,i){return tcard(t,i,1)}).join('')+'</div>':'<div class="card"><p class="empty">아직 찾은 후보가 없습니다.</p></div>');
 return h}
function prods(){var gs=[];T.pr.forEach(function(p){if(gs.indexOf(p.g)<0)gs.push(p.g)});
 var a=T.pr.filter(function(p){return !F.g||p.g===F.g}).sort(function(x,y){return y.m.g-x.m.g});
 var h='<div class="hd"><small class="flat">'+(T.end?win(T.end)+' · '+T.ccs.length+'개국 수입 · 소비재 전체 평균 '+pc(T.base):'')+'</small><select id="tg" aria-label="분야"><option value="">모든 분야</option>'+gs.map(function(g){return '<option'+(F.g===g?' selected':'')+'>'+esc(g)+'</option>'}).join('')+'</select></div>'+why();
 if(!a.length)return h+'<div class="card"><p class="empty">교역 통계를 처음 받는 중입니다.</p></div>';
 return h+'<div class="card"><div class="scroll"><table><thead><tr><th>품목</th><th>수입<small>'+win(T.end)+' 합계</small></th><th>전년비<small>'+sp(T.end,1)+' 대비</small></th><th>변화 폭<small>직전 석 달보다</small></th><th>물량</th><th>증가한 나라</th><th>한국산 비중</th></tr></thead><tbody>'+a.slice(0,N*2).map(function(p){var m=p.m;return '<tr><td class="nm"><b>'+esc(p.n)+'</b><small>'+esc(p.g)+(p.t?' · '+esc(p.t):'')+'</small></td><td>'+money(m.v,'US')+'</td><td>'+pc(m.g)+'</td><td>'+pp(m.turn)+'</td><td>'+pc(m.kg)+'</td><td>'+(m.of?m.up+'/'+m.of:'—')+'</td><td>'+m.kr.toFixed(1)+'%</td></tr>'}).join('')+'</tbody></table></div>'+(a.length>N*2?'<button class="more" data-more="1">더 보기</button>':'')+'</div>'}
function trail(s){var n=s.length;if(n<13)return '';var a=s[n-1],b=s[n-13],t=s.slice(-12).reduce(function(p,x){return p+x[1]},0);
 return '<p class="note">'+mon(a[0])+' '+money(a[1]*1e6,'US')+' · 1년 전 같은 달 '+money(b[1]*1e6,'US')+(b[1]>0?' '+pc((a[1]/b[1]-1)*100):'')+' · 최근 열두 달 합계 '+money(t*1e6,'US')+'</p>'}
function tick(v){return v>=1000?(v/1000).toFixed(v%1000?1:0)+'B':v>=1?Math.round(v)+'M':v?v.toFixed(1)+'M':'0'}
function tchart(s){var L=44,W=640,H=222,n=s.length,bw=(W-L)/n,mx=Math.max.apply(0,s.map(function(x){return x[1]}))||1,o='',vs=s.map(function(x){return x[1]}),hi=vs.lastIndexOf(Math.max.apply(0,vs)),lo=vs.lastIndexOf(Math.min.apply(0,vs)),yr=n-13;
 var raw=mx/3,mag=Math.pow(10,Math.floor(Math.log10(raw))),st=[1,2,2.5,5,10].map(function(m){return m*mag}).filter(function(v){return v>=raw})[0];
 for(var g=0;g<=mx;g+=st){var gy=(192-g/mx*160).toFixed(1);o+='<line x1="'+L+'" x2="'+W+'" y1="'+gy+'" y2="'+gy+'" stroke="var(--border)"/><text x="'+(L-6)+'" y="'+(+gy+4)+'" text-anchor="end" font-size="11" fill="var(--muted)">$'+tick(g)+'</text>'}
 s.forEach(function(x,i){var h=x[1]/mx*160;if(i===n-1||i===hi||i===lo||i===yr)if(!(i!==n-1&&Math.abs(i-(n-1))<3)&&!(i===yr&&(Math.abs(i-hi)<3||Math.abs(i-lo)<3)))o+='<text x="'+Math.min(L+i*bw+bw/2,W-16).toFixed(1)+'" y="'+(188-h).toFixed(1)+'" text-anchor="middle" font-size="11" font-weight="650" fill="var(--strong)" stroke="var(--card)" stroke-width="3" paint-order="stroke">$'+tick(x[1])+'</text>';
  o+='<rect x="'+(L+i*bw+bw*.15).toFixed(1)+'" y="'+(192-h).toFixed(1)+'" width="'+(bw*.7).toFixed(1)+'" height="'+h.toFixed(1)+'" rx="1.5" fill="var(--bar)"'+(i<n-3?' opacity=".5"':'')+'><title>'+x[0]+' '+money(x[1]*1e6,'US')+'</title></rect>';
  if((n-1-i)%6===0)o+='<text x="'+(L+i*bw+bw/2).toFixed(1)+'" y="211" text-anchor="'+(i===n-1?'end':'middle')+'" font-size="11" fill="var(--muted)">'+x[0].slice(2).replace('-','.')+'</text>'});
 return '<svg class="chart" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="월별 수입액">'+o+'</svg>'}
function tdetail(k){var c=k[0]==='c',t=c?T.cand[+k.slice(1)]:T.tr[+k];if(!t)return home();var m=t.m;
 var h='<div class="card"><div class="top"><div><button class="link" data-home="1">← 목록</button><h2>'+esc(t.n)+' '+(c&&!m?'<span class="vd none">미확인</span>':vd(t.s))+'</h2><small>'+esc(t.g)+(c?' · '+esc(t.at)+' 발굴':'')+'</small></div></div>';
 if(m)h+='<div class="stats"><div><small>'+win(T.end)+(m.own?' 한국산 수입':' 수입')+'</small>'+money(m.v,'US')+'</div><div><small>전년비('+sp(T.end,1)+' 대비)</small>'+pc(m.g)+'</div><div><small>직전 석 달보다</small>'+pp(m.turn)+'</div>'+(m.own?'':'<div><small>물량</small>'+pc(m.kg)+'</div>')+'<div><small>증가한 나라</small>'+m.up+'/'+m.of+'</div><div><small>한국산 비중</small>'+m.kr.toFixed(1)+'% <small>1년 전 '+m.krp.toFixed(1)+'%</small></div></div>';
 if(t.kx)h+='<div class="stats"><div><small>한국 수출 '+win(t.kx.end)+'</small>'+money(t.kx.v,'US')+'</div><div><small>전년비('+sp(t.kx.end,1)+' 대비)</small>'+pc(t.kx.g)+'</div><div><small>직전 석 달보다</small>'+pp(t.kx.turn)+'</div></div><p class="note">관세청 확정치 · '+esc(t.kx.n.join(', '))+'</p>';
 h+='<p><b>특징</b> '+esc(t.tr)+'</p><p><b>주의</b> '+esc(t.rk)+'</p>'+(t.url?'<p><b>근거</b> '+t.url.map(function(u,i){return '<a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">'+esc(u.split('/')[2])+'</a>'}).join(' · ')+'</p>':'')+'</div>';
 h+='<div class="card"><div class="hd"><h2>관련 회사</h2><small class="flat">최근 분기 매출 · 전년비</small></div><div class="scroll"><table><thead><tr><th>회사</th><th>매출 전년비</th><th>변화 폭</th><th class="l">가장 빠른 부문</th></tr></thead><tbody>'+first(t.cos).map(function(c){var x=c[3]||{};return '<tr><td class="nm">'+lk(c)+'<small>'+esc(c[2])+'</small><small>'+(LD[c[4]]?LD[c[4]]+' · ':'')+esc(c[1])+(x.ym?' · '+mon(x.ym)+(x.h?' 끝난 반기':' 끝난 분기'):'')+'</small></td><td>'+pc(x.y)+'</td><td>'+pp(x.turn)+'</td><td class="l">'+(x.seg?esc(x.seg[0])+' '+pc(x.seg[1]):'<span class="flat">—</span>')+'</td></tr>'}).join('')+'</tbody></table></div></div>';
 if(m){h+='<div class="card"><div class="hd"><h2>'+(m.own?'월별 한국산 수입액':'월별 수입액')+'</h2><small class="flat">'+T.ccs.length+'개국 합계 · 달러(M = 백만, B = 십억)</small></div>'+tchart(m.ser)+trail(m.ser)+(m.top.length?'<p class="note">'+(m.g>=0?'가장 많이 늘린 나라':'가장 많이 줄인 나라')+': '+m.top.map(function(x){return esc(x[0])+' '+pc(x[1])}).join(' · ')+'</p>':'')+(m.krg!=null&&!m.own?'<p class="note">이 나라들의 한국산 수입 '+pc(m.krg)+'</p>':'')+'</div>'}
 h+='<div class="card"><p class="note">'+(t.hs.length?'본 품목: '+t.hs.map(function(x){return esc(x[1]||'HS '+x[0])+' ('+x[0]+')'}).join(', ')+(t.fit==='~'?' — 이 트렌드보다 <b>넓은 품목</b>이라 방향만 참고하십시오.':''):'수입 통계로 볼 수 없는 트렌드라 회사 실적으로만 봅니다.')+(t.w!=null?' · 위키백과 조회수 '+pc(t.w)+' (최근 석 달)':'')+'</p></div>';
 $('#main').innerHTML=h}
function bar(){var c=[];R.forEach(function(r){if(c.indexOf(r.cat)<0)c.push(r.cat)});
 return '<div class="tabs">'+[['tr','트렌드'],['pr','품목 순위'],['up','회사 부문'],['co','회사 전체'],['all','모든 부문']].map(function(x){return '<button data-t="'+x[0]+'"'+(F.t===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</div>'+(F.t==='tr'||F.t==='pr'?'':'<div class="hd"><span class="segs">'+seg('mk',lands(function(k){return F.t==='co'?R.some(function(r){return r.mk===k}):k==='KR'||k==='US'},'전체'))+seg('ax',F.t==='co'?[['','전체']]:[['','전체'],['seg','부문'],['prod','제품'],['geo','지역']])+'</span><select id="cat" aria-label="업종"><option value="">모든 업종</option>'+c.sort().map(function(x){return '<option'+(F.cat===x?' selected':'')+'>'+esc(x)+'</option>'}).join('')+'</select></div>')}
var N=25;
function home(){
 if(F.t==='tr'||F.t==='pr'){$('#main').innerHTML=bar()+(F.t==='tr'?trends():prods());return}
 if(!R.length){$('#main').innerHTML=bar()+'<div class="card"><p class="empty">첫 수집을 기다리는 중입니다. 회사가 많아 처음 채우는 데 하루쯤 걸립니다.</p></div>';return}
 if(F.t==='co')F.ax='';
 var p=pick(),h=bar();
 if(F.t==='up'){
  var q=p.filter(function(r){return r.rank&&r.turn!=null}),u=q.filter(function(r){return r.turn>0}).sort(function(a,b){return b.turn-a.turn}),d=q.filter(function(r){return r.turn<0}).sort(function(a,b){return a.turn-b.turn});
  h+='<div class="two">'+[['성장 가속',u],['성장 둔화',d]].map(function(x){return '<div class="card"><div class="hd"><h2>'+x[0]+'</h2><small class="flat">'+x[1].length+'곳 · 변화 폭 순</small></div>'+(x[1].length?table(x[1].slice(0,N),'변화 폭'):'<p class="empty">해당하는 부문이 없습니다.</p>')+(x[1].length>N?'<button class="more" data-more="1">더 보기</button>':'')+'</div>'}).join('')+'</div>';
 }else{
  var a=p.filter(function(r){return F.t==='co'?r.axis==='all':r.axis!=='all'}).sort(function(x,y){return F.sort==='v'?(y.y==null?-1e9:y.y)-(x.y==null?-1e9:x.y):0});
  h+='<div class="card"><div class="hd"><h2>'+(F.t==='co'?'회사 전체 매출 성장':'모든 부문')+'</h2><small class="flat">'+a.length+'곳 · 전년비 순</small></div>'+(a.length?table(a.slice(0,N*2),'직전 분기','all'):'<p class="empty">해당하는 곳이 없습니다.</p>')+(a.length>N*2?'<button class="more" data-more="1">더 보기</button>':'')+'</div>';
 }
 $('#main').innerHTML=h;
}
function chart(r){var s=r.ser,W=640,H=250,n=s.length,bw=W/n,mx=Math.max.apply(0,s.map(function(x){return x[1]}))||1,y=s.filter(function(x){return x[2]!=null}).map(function(x){return x[2]}),lo=Math.min.apply(0,y.concat([0])),hi=Math.max.apply(0,y.concat([0])),k=hi-lo||1,pts=[],o='';
 s.forEach(function(x,i){var h=x[1]/mx*110,X=i*bw+bw*.18;o+='<rect x="'+X.toFixed(1)+'" y="'+(215-h).toFixed(1)+'" width="'+(bw*.64).toFixed(1)+'" height="'+h.toFixed(1)+'" rx="2" fill="var(--bar)"'+(i<n-1?' opacity=".55"':'')+'><title>'+x[0]+' '+money(x[1],r.mk,r.cur)+'</title></rect>';
  if(i%2===(n-1)%2)o+='<text x="'+(i*bw+bw/2).toFixed(1)+'" y="234" text-anchor="middle" font-size="11" fill="var(--muted)">'+x[0].slice(2).replace('-','.')+'</text>';
  if(x[2]!=null)pts.push([i*bw+bw/2,85-(x[2]-lo)/k*62,x[2],i])});
 for(var i=1;i<pts.length;i++)if(pts[i][3]===pts[i-1][3]+1)o+='<line x1="'+pts[i-1][0].toFixed(1)+'" y1="'+pts[i-1][1].toFixed(1)+'" x2="'+pts[i][0].toFixed(1)+'" y2="'+pts[i][1].toFixed(1)+'" stroke="var(--hot)" stroke-width="2"/>';
 pts.forEach(function(p){o+='<circle cx="'+p[0].toFixed(1)+'" cy="'+p[1].toFixed(1)+'" r="2.6" fill="var(--hot)"/><text x="'+p[0].toFixed(1)+'" y="'+(p[1]-8).toFixed(1)+'" text-anchor="middle" font-size="11" fill="var(--strong)">'+p[2].toFixed(1)+'</text>'});
 return '<svg class="chart" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="분기 매출과 전년비">'+o+'</svg>'}
function detail(i){var r=R[i];if(!r)return home();
 var sib=R.filter(function(x){return x.co===r.co&&x!==r}).sort(function(a,b){return b.v-a.v}),gap=r.axis!=='all'&&r.y!=null&&r.ty!=null?r.y-r.ty:null;
 var url=r.tk&&/^[A-Z0-9.\-]+$/.test(r.tk)?'<a class="link" href="lookup/'+encodeURIComponent(r.tk)+'">종목 보기 →</a>':'';
 $('#main').innerHTML='<div class="card"><div class="top"><div><button class="link" data-home="1">← 목록</button><h2>'+nm(r)+(r.how?'<span class="tag">계산</span>':'')+'</h2><small>'+esc(r.tk||'')+' · '+esc(r.cat)+' · '+AX[r.axis]+(r.old?' · ⚠️ 최근 보고서에는 이 항목이 없습니다':'')+'</small></div>'+url+'</div><div class="stats"><div><small>'+per(r)+' 매출</small>'+money(r.v,r.mk,r.cur)+'</div><div><small>전년비</small>'+pc(r.y)+'</div><div><small>직전 분기 전년비</small>'+pc(r.yp)+'</div>'+(gap==null?'':'<div><small>회사 전체 성장률</small>'+pc(r.ty)+'</div><div><small>회사 전체와 차이</small>'+pp(Math.round(gap*10)/10)+'</div>')+'</div></div><div class="card"><div class="hd"><h2>분기 매출과 성장률</h2></div><div class="legend"><span><i style="background:var(--bar)"></i>분기 매출</span><span><i style="background:var(--hot)"></i>전년비(%)</span></div>'+chart(r)+'<p class="note">가로축은 분기가 끝난 달입니다.</p></div>'+(sib.length?'<div class="card"><div class="hd"><h2>같은 회사의 다른 항목</h2></div>'+table(sib,'변화 폭')+'</div>':'');
}
function route(){var m=/^#i=(\d+)$/.exec(location.hash);if(m)return detail(+m[1]);m=/^#t=(c?\d+)$/.exec(location.hash);if(m)tdetail(m[1]);else home()}
document.addEventListener('click',function(e){var t=e.target.closest('a,[data-tr],[data-t],[data-f],[data-i],[data-home],[data-more]');if(!t||t.tagName==='A')return;
 if(t.hasAttribute('data-tr')){location.hash='t='+t.getAttribute('data-tr');$('#hits').hidden=true;$('#q').value='';return}
 if(t.hasAttribute('data-t')){F.t=t.getAttribute('data-t');F.g=F.s='';if((F.t==='up'||F.t==='all')&&F.mk!=='KR'&&F.mk!=='US'||F.t==='co'&&!R.some(function(r){return r.mk===F.mk}))F.mk='';N=25;home()}
 else if(t.hasAttribute('data-f')){F[t.getAttribute('data-f')]=t.getAttribute('data-v');N=25;home()}
 else if(t.hasAttribute('data-more')){N+=50;home()}
 else if(t.hasAttribute('data-home')){location.hash=''}
 else{location.hash='i='+t.getAttribute('data-i');$('#hits').hidden=true;$('#q').value=''}});
document.addEventListener('change',function(e){if(e.target.id==='tg'){F.g=e.target.value==='모든 분야'?'':e.target.value;home()}if(e.target.id==='cat'){F.cat=e.target.value==='모든 업종'?'':e.target.value;home()}});
$('#q').addEventListener('input',function(){var q=this.value.replace(/\s/g,'').toLowerCase(),b=$('#hits');if(!q){b.hidden=true;return}
 var a=R.filter(function(r){return (r.c+r.n+(r.tk||'')).replace(/\s/g,'').toLowerCase().indexOf(q)>=0}).sort(function(x,y){return (x.axis==='all'?0:1)-(y.axis==='all'?0:1)||y.v-x.v}).slice(0,20);
 var ts=T.tr.map(function(t,i){return [t,i]}).filter(function(x){return (x[0].n+x[0].cos.map(function(c){return c[0]+c[1]}).join('')).replace(/\s/g,'').toLowerCase().indexOf(q)>=0}).slice(0,8).map(function(x){return '<button data-tr="'+x[1]+'"><small>트렌드</small><span>'+esc(x[0].n)+'</span></button>'}).join('');
 b.innerHTML=ts+(a.length?a.map(function(r){return '<button data-i="'+R.indexOf(r)+'"><small>'+esc(r.tk||'')+'</small><span>'+nm(r)+'</span></button>'}).join(''):ts?'':'<p class="empty">찾는 곳이 없습니다.</p>');b.hidden=false});
window.addEventListener('hashchange',function(){route();window.scrollTo(0,0)});
route();
""".replace("//PERIOD\n", PERIOD_JS)


def render(d: dict) -> str:
    from bot.ideas import CSS as IDEAS
    from bot.tw_revenue_page import CSS as BASE
    from bot.tw_revenue_page import THEME_JS
    data = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    warn = f"<p class='warn'>⚠️ {html.escape(d['dead'])} — 지난 값을 보여 드립니다.</p>" if d.get("dead") else ""
    n = len({r["co"] for r in d["rows"]})
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>🛍️ 소비 트렌드</title><style>{BASE}{CSS}{IDEAS}</style></head><body>{THEME_JS}<div class='wrap'><div class='nav'><a href='market.html'>← 메인</a></div>"
            f"<h1>🛍️ 소비 트렌드</h1><p class='sub'>세계가 무엇을 더 사고 덜 사나 · 각국 수입 통계 + 회사 {n}곳 분기 공시</p>{warn}{_box(d)}"
            "<div class='find'><input id='q' type='search' autocomplete='off' placeholder='트렌드·브랜드 찾기 (예: 말차, 셀시어스, CELH)' aria-label='트렌드·브랜드 찾기'>"
            f"<div id='hits' class='hits' hidden></div></div>{GUIDE}<div id='main'></div>"
            f"<script id='data' type='application/json'>{data}</script><script>{JS}</script></div></body></html>")


def _box(d: dict) -> str:
    """'넣을까요?' — 금요일 조사가 찾은 새 유행도 여기서 정한다."""
    from bot.ideas import panel
    return panel("trend", [{"k": "trend", "uid": "trend", "key": c["n"], "n": c["n"], "w": c["tr"], "cos": [{"n": x[0]} for x in c["cos"]]} for c in (d.get("T") or {}).get("cand") or ()])


def _trends() -> dict:
    """트렌드 쪽이 깨져도 회사 실적 화면은 나온다 — 사유를 화면에 적는다."""
    from bot import consumer_trends as ct
    try:
        return ct.payload()
    except Exception as exc:                                     # noqa: BLE001
        log.warning("consumer_growth_page: 트렌드 계산 실패", exc_info=True)
        return {"end": "", "base": None, "ccs": [], "tr": [], "cand": [], "pr": [], "why": {"trade": f"트렌드 계산 오류({type(exc).__name__})"}}


def payload() -> dict:
    from bot.trend_catalog import refresh
    refresh()
    con = cg.connect()
    try:
        rs = cg.rows(con)
        dead = con.execute("SELECT v FROM meta WHERE k='dead'").fetchone()
    finally:
        con.close()
    rs.sort(key=lambda r: (r["co"], r["axis"], -r["v"], r["n"]))
    keep = ("co", "mk", "tk", "c", "cat", "axis", "n", "ym", "s", "v", "y", "yp", "turn", "ty", "how", "ser", "old", "rank", "cur")
    return {"rows": [{k: r[k] for k in keep} for r in rs], "dead": dead[0] if dead else "", "T": _trends(), "lands": LANDS}


def regenerate() -> bool:
    from bot.dashboard import ARCHIVE_ROOT
    from bot.update_key import write_text_if_changed
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    return write_text_if_changed(ARCHIVE_ROOT / PAGE, render(payload()))
