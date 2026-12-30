"""🎯 증권사 목표가 화면 — `targets.html`(회사별·리포트별)과 종목 화면 '리서치' 탭 맨 위 카드. 자료는 `bot.targets`."""
from __future__ import annotations

import html
import json
import re
from contextlib import closing
from datetime import datetime, timedelta

from bot import chain_page as cp
from bot import targets as tg

PAGE = "targets.html"
FLAG = {"kr": "🇰🇷", "us": "🇺🇸", "jp": "🇯🇵", "hk": "🇭🇰", "tw": "🇹🇼", "cn": "🇨🇳", "eu": "🇪🇺", "etc": "🌍"}

CARD_CSS = """
.tg-card{--tg-up:#c4161c;--tg-dn:#0a58d8;font-size:13.5px;line-height:1.5}
body.dark .tg-card,:root[data-theme="dark"] .tg-card{--tg-up:#ef6b6f;--tg-dn:#6ea6fb}
.tg-u{color:var(--tg-up)}
.tg-d{color:var(--tg-dn)}
.tg-dim{opacity:.72;font-size:12px}
.tg-nums{display:flex;flex-wrap:wrap;gap:8px 28px;margin:0 0 12px}
.tg-nums b{display:block;font-size:19px;font-weight:650;font-variant-numeric:tabular-nums}
.tg-sc{overflow-x:auto}
.tg-t{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
.tg-t th,.tg-t td{padding:5px 6px;text-align:right;border-bottom:1px solid rgba(128,136,150,.32);white-space:nowrap}
.tg-t th{font-weight:500;opacity:.72}
.tg-t .tg-l{text-align:left}
.tg-t .tg-w{text-align:left;white-space:normal;min-width:180px}
.tg-t a{color:var(--accent);text-decoration:none}
.tg-old{opacity:.6}
@media(max-width:640px){.tg-p{display:block}.tg-t th,.tg-t td{padding:5px 4px}}
.tg-svg{width:100%;height:auto;display:block;margin:0 0 4px}
.tg-svg text{font-size:11px;fill:currentColor;opacity:.7}
.tg-svg .tg-px{fill:none;stroke:currentColor;stroke-width:1.4;opacity:.55}
.tg-svg .tg-avg{fill:none;stroke:var(--accent);stroke-width:2.2}
.tg-svg .tg-dot{fill:var(--accent);fill-opacity:.42}
.tg-svg .tg-gr{stroke:rgba(128,136,150,.28)}
.tg-more{border:0;background:none;color:var(--accent);font:inherit;font-size:13px;cursor:pointer;padding:8px 6px}
"""

CARD_JS = r"""
(function(){if(window.tgCard)return;
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function pc(v,n){if(v==null)return '—';var x=+v.toFixed(n==null?1:n);return '<span class="'+(x>0?'tg-u':x<0?'tg-d':'')+'">'+(x>0?'+':'')+(x||0).toFixed(n==null?1:n)+'%</span>'}
 function mo(v,m){if(v==null)return '—';return (m==='us'?'$':'')+v.toLocaleString('en-US',{maximumFractionDigits:m==='kr'||v>=1000?0:2})+(m==='kr'?'원':'')}
 function vd(r){return '<span class="'+(r.v==='상향'?'tg-u':r.v==='하향'?'tg-d':'tg-dim')+'">'+esc(r.v||'목표가 없음')+'</span>'}
 function chart(j,P){var W=innerWidth<640?390:1040,H=innerWidth<640?230:260,l=innerWidth<640?48:60,b=22,T=[],now=Date.now(),lo=now-365*864e5;
  (P&&P.close||[]).forEach(function(c,i){var t=Date.parse(P.times[i]);if(c!=null&&t>=lo)T.push([t,c])});
  var D=j.rows.filter(function(r){return r.t&&Date.parse(r.d)>=lo}).map(function(r){return [Date.parse(r.d),r.t,r.firm]}),A=j.line.map(function(x){return [Date.parse(x[0]),x[1]]});
  var all=T.concat(D,A).map(function(x){return x[1]});if(D.length<2||!all.length)return '';
  var hi=Math.max.apply(null,all),mn=Math.min.apply(null,all),pad=(hi-mn)*.06||1;hi+=pad;mn-=pad;var x0=Math.min.apply(null,T.concat(D,A).map(function(x){return x[0]}));
  function X(t){return l+(t-x0)/((now-x0)||1)*(W-l-10)}function Y(v){return 8+(hi-v)/(hi-mn)*(H-b-8)}
  function path(a){return a.map(function(p,i){return (i?'L':'M')+X(p[0]).toFixed(1)+' '+Y(p[1]).toFixed(1)}).join('')}
  var g='';for(var i=0;i<4;i++){var v=mn+(hi-mn)*i/3;g+='<line class="tg-gr" x1="'+l+'" x2="'+(W-10)+'" y1="'+Y(v)+'" y2="'+Y(v)+'"/><text text-anchor="end" x="'+(l-6)+'" y="'+(Y(v)+4)+'">'+v.toLocaleString('en-US',{maximumFractionDigits:v>=1000?0:1})+'</text>'}
  [x0,(x0+now)/2,now].forEach(function(t,i){g+='<text text-anchor="'+['start','middle','end'][i]+'" x="'+X(t).toFixed(1)+'" y="'+(H-6)+'">'+new Date(t).toISOString().slice(0,7)+'</text>'});
  if(T.length>1)g+='<path class="tg-px" d="'+path(T)+'"/>';D.forEach(function(d){g+='<circle class="tg-dot" r="4" cx="'+X(d[0]).toFixed(1)+'" cy="'+Y(d[1]).toFixed(1)+'"><title>'+esc(d[2]+' '+mo(d[1],j.m)+' · '+new Date(d[0]).toISOString().slice(0,10))+'</title></circle>'});
  if(A.length>1)g+='<path class="tg-avg" d="'+path(A)+'"/>';
  return '<svg class="tg-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="목표가와 주가">'+g+'</svg><p class="tg-dim">'+(A.length>1?'굵은 선은 평균 목표가, ':'')+'점은 증권사별 목표가'+(T.length>1?', 가는 선은 주가':'')+'입니다.</p>'}
 window.tgFmt={esc:esc,pc:pc,mo:mo,vd:vd};
 window.tgCard=function(el,j,base,opt){opt=opt||{};var s=j.s,m=j.m,P=null,all=false;
  function draw(){if(j.cons&&j.cons.length&&s.avg){var q=j.cons.filter(function(r,i,a){return !i||r[1]!==a[i-1][1]}).slice(-12).reverse();
    el.innerHTML=(opt.name?'<p><b style="font-size:17px">'+esc(opt.name)+'</b> <span class="tg-dim">'+esc(j.tk)+'</span></p>':'')+'<div class="tg-nums"><div><span class="tg-dim">'+(m==='cn'?'최고와 최저의 가운데':'평균 목표가')+(s.n?' · '+s.n+'곳':'')+'</span><b>'+mo(s.avg,m)+'</b></div><div><span class="tg-dim">낮은 곳 ~ 높은 곳</span><b>'+mo(s.lo,m)+' ~ '+mo(s.hi,m)+'</b></div><div><span class="tg-dim">현재가 대비</span><b>'+pc(s.u)+'</b></div><div><span class="tg-dim">한 달 전보다</span><b>'+pc(s.x30)+'</b></div></div><p class="tg-dim">이 나라는 증권사별 목표가를 무료로 주는 곳이 없어 여러 증권사를 합친 값만 보여 줍니다.</p><div class="tg-sc"><table class="tg-t"><tr><th class="tg-l">바뀐 날</th><th>'+(m==='cn'?'가운데':'평균')+'</th><th>낮은 곳</th><th>높은 곳</th><th>증권사</th></tr>'+q.map(function(r){return '<tr><td class="tg-l">'+esc(r[0].slice(2))+'</td><td>'+mo(r[1],m)+'</td><td>'+mo(r[3],m)+'</td><td>'+mo(r[2],m)+'</td><td>'+(r[4]||'—')+'</td></tr>'}).join('')+'</table></div>'+(opt.link?' <a class="tg-more" style="text-decoration:none" href="'+base+'lookup/'+encodeURIComponent(j.tk)+'#research">종목 화면</a>':'');return}
   if(!j.rows.length){el.innerHTML='<p class="tg-dim">모아 둔 증권사 리포트가 아직 없습니다.</p>';return}
   var L=j.rows,seen=L.filter(function(r){return r.now}),old=L.filter(function(r){return !r.now});
   function row(r){return '<tr class="'+(r.now?'':'tg-old')+'"><td class="tg-l">'+esc(r.d.slice(2))+'</td><td class="tg-l">'+esc(r.firm)+'</td><td>'+(r.p&&r.v!=='첫 목표가'?'<span class="tg-dim tg-p">'+mo(r.p,m)+' → </span>':'')+(r.t?mo(r.t,m):'—')+'</td><td>'+vd(r)+(r.x!=null&&r.v!=='유지'?' '+pc(r.x):'')+'</td><td>'+pc(r.u)+'</td><td class="tg-l">'+(r.g0&&r.g0!==r.grade?'<span class="tg-dim">'+esc(r.g0)+' → </span>':'')+esc(r.grade||'')+'</td><td class="tg-w">'+(/^https?:/.test(r.url||'')?'<a href="'+esc(r.url)+'" target="_blank" rel="noopener">'+esc(r.title||'원문')+'</a>':esc(r.title||''))+'</td></tr>'}
   el.innerHTML=(opt.name?'<p><b style="font-size:17px">'+esc(opt.name)+'</b> <span class="tg-dim">'+esc(j.tk)+'</span></p>':'')
    +(s.avg?'<div class="tg-nums"><div><span class="tg-dim">평균 목표가 · '+s.n+'곳</span><b>'+mo(s.avg,m)+'</b></div><div><span class="tg-dim">낮은 곳 ~ 높은 곳</span><b>'+mo(s.lo,m)+' ~ '+mo(s.hi,m)+'</b></div><div><span class="tg-dim">현재가'+(j.pd?' ('+j.pd.slice(5)+')':'')+' 대비</span><b>'+pc(s.u)+'</b></div><div><span class="tg-dim">한 달 전보다'+(s.n30?' (같은 '+s.n30+'곳)':'')+'</span><b>'+pc(s.x30)+'</b></div><div><span class="tg-dim">최근 30일</span><b><span class="tg-u">상향 '+s.up+'</span> · <span class="tg-d">하향 '+s.dn+'</span></b></div></div>':'<p class="tg-dim">최근 여섯 달 안에 나온 목표가가 없습니다.'+(m!=='kr'&&!L.some(function(r){return r.t})?' 야후가 이 종목의 목표가를 주지 않아 의견 변화만 보입니다.':'')+'</p>')
    +chart(j,P)+'<div class="tg-sc"><table class="tg-t"><tr><th class="tg-l">날짜</th><th class="tg-l">증권사</th><th>목표가</th><th>변화</th><th>현재가 대비</th><th class="tg-l">의견</th><th class="tg-l">리포트</th></tr>'+seen.map(row).join('')+(all||!seen.length?old.map(row).join(''):'')+'</table></div>'
    +(old.length&&seen.length?'<button type="button" class="tg-more">'+(all?'지난 리포트 접기':'지난 리포트 '+old.length+'건 더 보기')+'</button>':'')+(opt.link?' <a class="tg-more" style="text-decoration:none" href="'+base+'lookup/'+encodeURIComponent(j.tk)+'#research">종목 화면</a>':'');
   var x=el.querySelector('button.tg-more');if(x)x.addEventListener('click',function(){all=!all;draw()})}
  draw();if(j.rows.filter(function(r){return r.t}).length>1)fetch(base+'api/chart?ticker='+encodeURIComponent(opt.full||j.full||j.tk)+'&interval=1d&range=1y').then(function(r){return r.json()}).then(function(p){if(p&&p.chart&&p.chart.close&&p.chart.times){P=p.chart;draw()}}).catch(function(){})}})();
"""

PANE_JS = r"""
(function(){if(window.__tgWired)return;window.__tgWired=1;
 function load(){var b=document.getElementById('si-tg');if(!b||b.__on||typeof NOAH_TICKER==='undefined'||!NOAH_TICKER)return;b.__on=1;b.textContent='목표가를 불러오는 중…';var u=typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../';
  fetch(u+'api/targets?ticker='+encodeURIComponent(NOAH_TICKER),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(!j.ok)throw 0;tgCard(b,j,u,{full:NOAH_TICKER})}).catch(function(){b.__on=0;b.textContent='목표가를 불러오지 못했습니다. 탭을 다시 눌러 주십시오.'})}
 document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('.si-tab[data-pane="si-research"]'))setTimeout(load,30)});
 function open(){var t=document.querySelector('.si-tab[data-pane="si-research"]');if(location.hash==='#research'&&t)t.click()}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(open,80)});else setTimeout(open,80)})();
"""


def pane() -> str:
    """종목 화면 '리서치' 탭 맨 위 카드."""
    return ("<style>" + CARD_CSS + "</style><div class=\"si-section\"><div class=\"si-section-title\">증권사 목표가 — 누가 언제 어떻게 바꿨나</div>"
            "<div id=\"si-tg\" class=\"tg-card\">탭을 열면 불러옵니다…</div></div><script>" + CARD_JS + PANE_JS + "</script>")


CSS = """
.ctl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.ctl input[type=search]{flex:1 1 150px;min-width:0;border:1px solid var(--border);border-radius:8px;background:var(--card);color:inherit;font:inherit;font-size:13px;padding:6px 10px}
.ctl label{font-size:13px;display:inline-flex;gap:5px;align-items:center;cursor:pointer}
body{--tg-up:var(--up);--tg-dn:var(--down)}
td.co,th.co{text-align:left;white-space:normal;min-width:104px}
@media(max-width:640px){td.co .link{font-size:13px}}
td.ti{text-align:left;white-space:normal;min-width:190px}
tr.sel{background:var(--sel)}
.star{color:var(--hot)}
.rg{display:block;width:120px;height:16px}
.rg line{stroke:var(--border);stroke-width:4;stroke-linecap:round}
.rg circle{fill:var(--accent)}
.rg rect{fill:var(--strong)}
.note{font-size:12.5px;color:var(--muted);line-height:1.65;margin:8px 0 0}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>평균 목표가</b>는 증권사마다 최근 여섯 달 안의 마지막 목표가를 하나씩 골라 낸 평균입니다. 증권사가 한두 곳이면 한 곳의 의견이나 다름없으니 곳 수를 같이 보십시오.</li>
<li><b>한 달 변화</b>는 한 달 전에도 지금도 목표가가 있는 같은 증권사끼리만 견줍니다. 새로 쓰기 시작한 증권사 때문에 평균이 움직인 것은 빠집니다.</li>
<li><b>상향·하향</b>은 같은 증권사의 바로 앞 목표가와 견준 것입니다. 앞 리포트를 아직 못 모은 경우는 '첫 목표가'로 둡니다. 두 값이 2.2배 넘게 벌어지면 주식 분할 같은 기준 변화일 수 있어 '기준 바뀜'으로 적고 세지 않습니다.</li>
<li><b>범위 그림</b>의 막대는 가장 낮은 곳부터 가장 높은 곳까지, 동그라미는 평균, 네모는 현재가입니다.</li>
<li>한국은 네이버 종목 리포트이고, 메인 화면이 날마다 모아 둔 것부터 쌓입니다. 미국은 야후의 증권사별 이력으로 S&amp;P 500과 관심·보유 종목이 대상입니다.</li>
<li><b>홍콩</b>은 동방재부가 모은 증권사별 의견과 목표가입니다(중국·홍콩 증권사 위주). <b>중국 본토</b>는 회사마다 증권사 수와 최고·최저만 공개돼 평균 칸에 그 가운데 값을 적습니다. <b>일본·대만·유럽</b>은 큰 회사의 야후 평균이고 사흘에 한 번씩 새로 받습니다. 이 셋은 증권사별 상향·하향이 없어, 한 달 변화는 저장해 둔 값이 쌓인 뒤부터 나옵니다.</li>
<li>증권사 목표가는 대개 주가보다 늦게 따라가고 위로 치우쳐 있습니다. 여력의 크기보다 <b>여러 곳이 같은 방향으로 바꾸는지</b>를 보는 편이 낫습니다.</li></ul></details>"""

JS = r"""
(function(){var D=JSON.parse(document.getElementById('data').textContent),F=window.tgFmt,esc=F.esc,pc=F.pc,mo=F.mo,FL=/*FLAG*/;
 function un(k,a){return a.map(function(x){var o={};k.forEach(function(n,i){o[n]=x[i]});return o})}
 var C=un(D.ck,D.c),R=un(D.rk,D.r),by={},S={m:'kr',w:'co',v:'all',n:30,own:false,q:'',key:'',dir:-1,show:80,on:''};C.forEach(function(c){by[c.m+'|'+c.tk]=c});
 if((location.hash.match(/m=(\w+)/)||[])[1])S.m=location.hash.match(/m=(\w+)/)[1];
 function $(i){return document.getElementById(i)}
 function seg(id,xs){return '<span class="seg">'+xs.map(function(x){var on=String(S[id])===String(x[0]);return '<button type="button" data-set="'+id+'" data-val="'+x[0]+'" aria-pressed="'+on+'"'+(on?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
 function inM(m){return S.m==='all'||m===S.m}
 var ML=[['kr','한국'],['us','미국'],['jp','일본'],['tw','대만'],['hk','홍콩'],['cn','중국'],['etc','유럽 등']];
 function upw(c){return c.up==null?c.x30>0:c.up>c.dn}function dnw(c){return c.up==null?c.x30<0:c.dn>c.up}
 function hit(c,extra){var q=S.q.trim().toLowerCase();return !q||(c.name+' '+c.tk+' '+(extra||'')).toLowerCase().indexOf(q)>=0}
 function lo(){return new Date(Date.parse(D.today)-S.n*864e5).toISOString().slice(0,10)}
 function th(k,t,l){return '<th'+(l?' class="co"':'')+'><button type="button" data-sort="'+k+'"'+(S.key===k?' class="on"':'')+'>'+t+(S.key===k?(S.dir<0?' ▼':' ▲'):'')+'</button></th>'}
 function sort(L,k,d){return L.slice().sort(function(a,b){var x=a[k],y=b[k];if(x==null||x==='')return y==null||y===''?0:1;if(y==null||y==='')return -1;return (x<y?-1:x>y?1:0)*d})}
 function rg(c){if(c.n<2||c.hi<=c.lo)return '';var a=Math.min(c.lo,c.c||c.lo),b=Math.max(c.hi,c.c||c.hi);function X(v){return 5+(v-a)/((b-a)||1)*110}
  return '<svg class="rg" viewBox="0 0 120 16" aria-hidden="true"><line x1="'+X(c.lo)+'" x2="'+X(c.hi)+'" y1="8" y2="8"/><circle r="4" cx="'+X(c.avg)+'" cy="8"/>'+(c.c?'<rect width="4" height="12" y="2" x="'+(X(c.c)-2)+'"/>':'')+'</svg>'}
 function who(c,m,sub){return (c.own?'<span class="star">★</span> ':'')+FL[m]+' <button type="button" class="link" data-id="'+esc(m+'|'+c.tk)+'">'+esc(c.name||c.tk)+'</button><small>'+esc(sub||c.tk)+'</small>'}
 function draw(){var co=S.w==='co',has={kr:1,us:1};C.forEach(function(c){has[c.m]=1});
  $('seg').innerHTML=seg('m',ML.filter(function(x){return has[x[0]]}).map(function(x){return [x[0],FL[x[0]]+' '+x[1]]}).concat([['all','전체']]))+seg('w',[['co','회사별'],['rep','리포트별']])+seg('v',[['all','전체'],['up','상향'],['dn','하향']])+(co?'':seg('n',[[3,'3일'],[7,'7일'],[14,'14일'],[30,'30일']]));
  var L,h;
  var base=C.filter(function(c){return inM(c.m)&&(!S.own||c.own)});
  $('stat').innerHTML=(function(){var u=base.filter(upw).length,d=base.filter(dnw).length;return '<div>'+base.length.toLocaleString()+'<small>목표가나 최근 45일 리포트가 있는 회사</small></div><div><span class="up">'+u+'</span> · <span class="down">'+d+'</span><small>최근 30일 상향이 많은 곳 · 하향이 많은 곳</small></div>'})();
  if(co){L=base.filter(function(c){return hit(c)&&(S.v==='all'||(S.v==='up'?upw(c):dnw(c)))});
   var k=S.key||(S.v==='dn'?'dn':'up');L=S.key?sort(L,k,S.dir):L.slice().sort(function(a,b){var x=S.v==='dn'?b.dn-b.up-(a.dn-a.up):b.up-b.dn-(a.up-a.dn);return x||b.n-a.n});
   h='<tr>'+th('name','회사',1)+th('avg','평균 목표가')+th('c','현재가')+th('u','현재가 대비')+'<th class="co">범위</th>'+th('x30','한 달 변화')+th('up','상향')+th('dn','하향')+th('n','증권사')+th('last','최근')+'</tr>'
    +L.slice(0,S.show).map(function(c){var id=c.m+'|'+c.tk;return '<tr class="pick'+(id===S.on?' sel':'')+'" data-id="'+esc(id)+'"><td class="co">'+who(c,c.m)+'</td><td>'+mo(c.avg,c.m)+'</td><td>'+mo(c.c,c.m)+'</td><td>'+pc(c.u)+'</td><td>'+rg(c)+'</td><td>'+pc(c.x30)+(c.n30?'<small>'+c.n30+'곳</small>':'')+'</td><td class="'+(c.up?'up':'flat')+'">'+(c.up==null?'—':c.up)+'</td><td class="'+(c.dn?'down':'flat')+'">'+(c.dn==null?'—':c.dn)+'</td><td>'+c.n+'곳</td><td>'+esc((c.last||'').slice(5))+'</td></tr>'}).join('')}
  else{var l=lo();L=R.filter(function(r){var c=by[r.m+'|'+r.tk]||{name:'',tk:r.tk};r.name=c.name;r.own=c.own;return inM(r.m)&&(!S.own||c.own)&&r.d>l&&(S.v==='all'||r.v===(S.v==='up'?'상향':'하향'))&&hit(c,r.firm+' '+r.title)});
   L=S.key?sort(L,S.key,S.dir):L;
   h='<tr>'+th('d','날짜')+th('name','회사 · 증권사',1)+'<th>목표가</th>'+th('x','변화')+th('u','현재가 대비')+'<th class="co">의견</th><th class="co">리포트</th></tr>'
    +L.slice(0,S.show).map(function(r){return '<tr class="pick" data-id="'+esc(r.m+'|'+r.tk)+'"><td>'+r.d.slice(5)+'</td><td class="co">'+who(r,r.m,r.firm)+'</td><td>'+(r.t?mo(r.t,r.m):'—')+(r.p&&r.v!=='첫 목표가'?'<small>이전 '+mo(r.p,r.m)+'</small>':'')+'</td><td>'+F.vd(r)+(r.x!=null&&r.v!=='유지'?' '+pc(r.x):'')+'</td><td>'+pc(r.u)+'</td><td class="co">'+(r.g0&&r.g0!==r.grade?'<small>'+esc(r.g0)+' →</small>':'')+esc(r.grade||'')+'</td><td class="ti">'+(/^https?:/.test(r.url||'')?'<a class="link" href="'+esc(r.url)+'" target="_blank" rel="noopener">'+esc(r.title||'원문')+'</a>':esc(r.title||''))+'</td></tr>'}).join('')}
  $('tbl').innerHTML=L.length?'<table>'+h+'</table>'+(L.length>S.show?'<button type="button" class="more" id="more">더 보기 ('+S.show+'/'+L.length.toLocaleString()+')</button>':''):'<p class="note">조건에 맞는 것이 없습니다.</p>'}
 var seq=0;
 function open(id){var a=id.split('|'),c=$('card'),me=++seq,x=by[id]||{};S.on=id;draw();c.hidden=false;c.innerHTML='<p class="note">불러오는 중…</p>';c.scrollIntoView({block:'nearest'});
  fetch('api/targets?ticker='+encodeURIComponent(a[1]),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(me!==seq)return;if(!j.ok){c.innerHTML='<p class="note">'+esc(j.error||'불러오지 못했습니다')+'</p>';return}
   c.innerHTML='<div id="cbody" class="tg-card"></div><button type="button" class="more" id="cx">닫기</button>';tgCard($('cbody'),j,'',{name:x.name||a[1],link:true})}).catch(function(){if(me===seq)c.innerHTML='<p class="note">대시보드 서버가 답하지 않았습니다. 다시 눌러 주십시오.</p>'})}
 document.addEventListener('click',function(e){var t=e.target,x;if(!t.closest)return;
  if(x=t.closest('[data-set]')){var k=x.getAttribute('data-set'),v=x.getAttribute('data-val');S[k]=k==='n'?+v:v;if(k==='w'||k==='v')S.key='';S.show=80;draw();return}
  if(x=t.closest('[data-sort]')){k=x.getAttribute('data-sort');if(S.key===k)S.dir=-S.dir;else{S.key=k;S.dir=k==='name'?1:-1}draw();return}
  if(t.id==='more'){S.show+=200;draw();return}if(t.id==='cx'){seq++;$('card').hidden=true;S.on='';draw();return}
  if(t.closest('a'))return;if(x=t.closest('[data-id]'))open(x.getAttribute('data-id'))});
 $('own').addEventListener('change',function(e){S.own=e.target.checked;draw()});$('q').addEventListener('input',function(e){S.q=e.target.value;S.show=80;draw()});draw()})();
"""

CK = ("m", "tk", "name", "own", "avg", "hi", "lo", "n", "x30", "n30", "up", "dn", "u", "c", "last")
RK = ("m", "tk", "d", "firm", "t", "p", "v", "x", "u", "grade", "g0", "title", "url")


def _r(v):
    return round(v, 2) if isinstance(v, float) else v


def payload(now: datetime | None = None, own: set | None = None) -> dict:
    today = (now or datetime.now(tg.KST)).astimezone(tg.KST).date()
    d = {"today": today.isoformat(), "ck": CK, "rk": RK, "c": [], "r": [], "at": "", "notes": {}, "us_t": True, "abroad": ""}
    if not tg.db_path().exists():
        return d
    if own is None:
        try:
            own = {tg.market(t) for t in tg.own()}
        except Exception:                                        # noqa: BLE001 — 별표가 없을 뿐이다
            own = set()
    since = (today - timedelta(days=tg.BACK)).isoformat()
    with closing(tg.connect()) as con:
        g, nm = tg.groups(con, since), tg.names(con)
        px = {(r["m"], r["tk"]): r["c"] for r in con.execute("SELECT m, tk, c FROM px WHERE d>=?", ((today - timedelta(days=12)).isoformat(),))}
        d["at"], d["notes"] = tg.meta(con, "at")[:16].replace("T", " "), json.loads(tg.meta(con, "notes") or "{}")
        d["abroad"] = f"{at:%m월 %d일 %H:%M}" if (at := tg.last_abroad(con)) else ""
        n, t = con.execute("SELECT count(*), count(t) FROM rep WHERE m='us'").fetchone()
        d["us_t"] = bool(t or not n)
    for (m, tk), rs in g.items():
        c = {"m": m, "tk": tk, "name": nm.get((m, tk)) or "", "own": int((m, tk) in own), **tg.company(rs, today.isoformat(), px.get((m, tk)))}
        d["c"].append([_r(c[k]) for k in CK])
        d["r"] += [[_r({**r, "u": tg.upside(r["t"], px.get((m, tk)))}[k]) for k in RK] for r in rs if r["d"] >= since]
    with closing(tg.connect()) as con:
        have = {(c[0], c[1]) for c in d["c"] if c[CK.index("avg")]}
        for (m, tk), c in tg.crowd(con, today).items():
            if (m, tk) not in have:
                d["c"] = [x for x in d["c"] if (x[0], x[1]) != (m, tk)] if (m, tk) in g else d["c"]
                d["c"].append([_r({"m": m, "tk": tk, "own": int((m, tk) in own), **c}[k]) for k in CK])
    i = RK.index("d")
    d["r"].sort(key=lambda r: r[i], reverse=True)
    return d


def warnings(d: dict) -> list[str]:
    """화면 위의 안내. 원천 이름·오류 코드는 점검(`--check`)이 말하고, 여기는 무엇이 빠졌고 언제 채워지는지만 적는다."""
    ns, out = d["notes"], []
    if ns.get("kr"):
        out.append(f"한국: {ns['kr']}")
    if (u := ns.get("us") or "") and (tg.LIMITED in u or "일시정지" in u):
        got = f"{d['abroad']}까지 받은 것입니다" if d.get("abroad") else "아직 없습니다"
        out.append(f"해외 종목은 {'야후가 요청을 막고 있어' if tg.LIMITED in u else '야후 호출을 잠시 멈춰 둔 상태라'} {got}. 하루 세 번 다시 시도합니다." + ("" if ns.get("kr") else " 한국 종목은 정상입니다."))
    elif u:
        out.append(f"해외: {u}")
    if p := ns.get("px"):
        who = re.sub(r"[(][^)]*[)]", "", p).split(" 현재가")[0]
        out.append(f"{who} 주가를 새로 못 받아, 현재가와 견준 숫자는 이전 주가 기준이거나 비어 있습니다." if " 현재가" in p else f"현재가: {p}")
    if not d["us_t"]:
        out.append("미국: 야후가 증권사별 목표가를 주지 않아 의견 변화만 나옵니다.")
    return out


def render(d: dict | None = None) -> str:
    from bot.earn_results_page import bar
    d = d or payload()
    foot = ("한국 네이버 종목 리포트 · 미국 야후 증권사별 이력 · 홍콩·중국 동방재부 · 일본·대만·유럽 야후 평균 · 현재가 KRX·나스닥·야후" + (f" · 마지막 갱신 {d['at']} KST" if d["at"] else " · 아직 첫 갱신 전입니다")
            + " · 매일 07:40, 12:10, 18:50에 갱신")
    return cp.shell("🎯 증권사 목표가", (
        f"{bar(PAGE)}<h1>🎯 증권사 목표가</h1><p class='sub'>누가 언제 목표가를 올리고 내렸나 · 최근 {tg.BACK}일 안에 리포트가 나온 회사</p>"
        + "".join(f"<p class='warn'>{html.escape(x)}</p>" for x in warnings(d)) + GUIDE
        + "<div class='ctl'><span id='seg' class='segs'></span><input id='q' type='search' placeholder='회사·증권사·제목 찾기' aria-label='회사·증권사·제목 찾기'><label><input id='own' type='checkbox'>관심·보유만</label></div>"
        "<div class='card'><div class='stats' id='stat'></div></div><div class='card' id='card' hidden></div><div class='card'><div class='scroll' id='tbl'></div></div>"
        f"<p class='note'>{html.escape(foot)}</p><script id='data' type='application/json'>{cp.blob({k: d[k] for k in ('today', 'ck', 'rk', 'c', 'r')})}</script><script>{CARD_JS}</script>"
        f"<script>{JS.replace('/*FLAG*/', json.dumps(FLAG, ensure_ascii=False))}</script>"), CSS + CARD_CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())
