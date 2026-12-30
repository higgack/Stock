"""📊 발표 결과 화면 — `earnings_results.html`(표·반응 지도·발표 카드)과 종목 화면 '실적' 탭의 카드. 자료는 `bot.earn_results`."""
from __future__ import annotations

import json
from contextlib import closing
from datetime import datetime, timedelta

from bot import chain_page as cp
from bot import earn_results as er

PAGE = "earnings_results.html"
TABS = (("earnings", "📅 월 달력"), ("earnings_week", "🗓️ 주간(미국)"), (PAGE, "📊 발표 결과"), ("calls.html", "🎙️ 컨콜 찾기"), ("targets.html", "🎯 증권사 목표가"), ("compare.html", "⚖️ 종목 비교"), ("notes.html", "🗒️ 내 노트"))
FLAG = {"kr": "🇰🇷", "us": "🇺🇸", "jp": "🇯🇵", "hk": "🇭🇰", "tw": "🇹🇼", "cn": "🇨🇳", "eu": "🇪🇺"}


def bar(page: str) -> str:
    """실적·목표가·비교·노트 화면이 같이 쓰는 탭 줄(글자 크기·색은 화면마다 다르지 않게 여기서 정한다)."""
    return ("<div style='display:flex;gap:6px;flex-wrap:wrap;margin:0 0 14px'>" + "".join(
        f"<a href='{p}'{' aria-current=page' if p == page else ''} style='font-size:13px;padding:6px 12px;border-radius:999px;text-decoration:none;border:1px solid var(--{'accent' if p == page else 'border'});"
        f"color:var(--{'accent' if p == page else 'text'});font-weight:{650 if p == page else 400}'>{n}</a>" for p, n in TABS) + "</div>")


# ── 발표 카드(결과 화면과 종목 화면이 같이 쓴다) ─────────────────────────────
CARD_CSS = """
.er-card{--er-up:#c4161c;--er-dn:#0a58d8;font-size:13.5px;line-height:1.5}
body.dark .er-card,:root[data-theme="dark"] .er-card{--er-up:#ef6b6f;--er-dn:#6ea6fb}
.er-top{display:flex;justify-content:space-between;gap:8px 16px;flex-wrap:wrap;align-items:baseline;margin-bottom:10px}
.er-top b{font-size:17px}
.er-dim{opacity:.72;font-size:12px}
.er-u{color:var(--er-up)}
.er-d{color:var(--er-dn)}
.er-nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:12px}
.er-n{border:1px solid rgba(128,136,150,.32);border-radius:10px;padding:10px 12px}
.er-n strong{display:block;font-size:19px;font-weight:650;font-variant-numeric:tabular-nums}
.er-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.er-h{font-size:12px;font-weight:650;opacity:.8;margin:0 0 4px}
.er-t{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
.er-t th,.er-t td{padding:5px 6px;text-align:right;border-bottom:1px solid rgba(128,136,150,.32);white-space:nowrap}
.er-t th{font-weight:500;opacity:.72}
.er-t th:first-child,.er-t td:first-child{text-align:left}
.er-sc{overflow-x:auto}
.er-links{margin-top:10px;display:flex;gap:14px;flex-wrap:wrap}
.er-links a{color:var(--accent);text-decoration:none}
"""

CARD_JS = r"""
(function(){if(window.erCard)return;
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function cls(v){return v>0?'er-u':v<0?'er-d':''}
 function pc(v,n){if(v==null)return '';var x=+v.toFixed(n==null?1:n);return '<span class="'+cls(x)+'">'+(x>0?'+':'')+(x||0).toFixed(n==null?1:n)+'%</span>'}
 var S={KRW:'원',USD:'$',JPY:'엔',TWD:'대만달러',HKD:'홍콩달러',CNY:'위안',EUR:'유로'};
 function eok(v){if(v==null)return '—';return Math.abs(v)>=1e4?(v/1e4).toLocaleString('en-US',{maximumFractionDigits:2})+'조원':v.toLocaleString('en-US',{maximumFractionDigits:0})+'억원'}
 function usd(v){if(v==null)return '—';var a=Math.abs(v);return (v<0?'-$':'$')+(a>=1e9?(a/1e9).toFixed(a>=1e11?0:2)+'B':a>=1e6?(a/1e6).toFixed(0)+'M':a.toLocaleString('en-US'))}
 function big(v,c){if(v==null)return '—';if(c==='KRW')return eok(v/1e8);if(c==='USD')return usd(v);var a=Math.abs(v);return (a>=1e12?(v/1e12).toFixed(2)+'조':(v/1e8).toLocaleString('en-US',{maximumFractionDigits:0})+'억')+' '+(S[c]||c||'')}
 function eps(v,m){return v==null?'—':(m==='us'?(v<0?'-$':'$')+Math.abs(v).toFixed(2):v.toLocaleString('en-US',{maximumFractionDigits:2}))}
 function px(v,m){return v==null?'—':(m==='us'?'$':'')+v.toLocaleString('en-US',{maximumFractionDigits:v>=1000?0:2})}
 function box(t,a,e,g,y,v){if(a==null&&e==null)return '';return '<div class="er-n"><span class="er-dim">'+t+'</span><strong>'+a+'</strong><span class="er-dim">'+(e!=null?'예상 '+e:'예상 없음')+'</span>'+(v?' <b class="'+(v==='상회'?'er-u':v==='하회'?'er-d':'')+'">'+v+'</b>':'')+(g!=null?' '+pc(g):'')+(y!=null?'<br><span class="er-dim">작년 같은 분기보다</span> '+(typeof y==='string'?esc(y):pc(y)):'')+'</div>'}
 function vd(a,e,n){if(a==null||e==null)return '';var k=Math.pow(10,n);a=Math.round(a*k);e=Math.round(e*k);return a>e?'상회':a<e?'하회':'부합'}
 function gp(a,e,f){return a==null||e==null||e<=f?null:(a/e-1)*100}
 function win(r){return r.x==null?'':(r.hour==='bmo'?'전날 종가 → 발표일 종가':r.hour==='amc'?'발표일 종가 → 다음 거래일 종가':'발표 전날 종가 → 다음 거래일 종가')}
 window.erFmt={esc:esc,pc:pc,eok:eok,usd:usd,eps:eps,cls:cls,vd:vd,gp:gp};
 window.erCard=function(el,j,base,link){var r=j.r,m=j.m,h='';
  if(r){var kr=m==='kr';
   h+='<div class="er-top"><div><b>'+esc(r.name||j.tk)+'</b> <span class="er-dim">'+esc(r.tk)+' · '+esc(r.d)+(r.hour==='bmo'?' 장 시작 전':r.hour==='amc'?' 장 마감 뒤':'')+' 발표'+(r.per?' · '+esc(r.per):'')+'</span></div>'
    +'<div>'+(r.x!=null?'주가 <b>'+pc(r.x)+'</b> <span class="er-dim">'+win(r)+' ('+r.d0.slice(5)+' '+px(r.p0,m)+' → '+r.d1.slice(5)+' '+px(r.p1,m)+')</span>':'<span class="er-dim">주가 반응은 아직 재지 못했습니다</span>')+'</div></div><div class="er-nums">';
   if(kr)h+=box('영업이익',r.op_a==null?null:eok(r.op_a),r.op_e==null?null:eok(r.op_e),gp(r.op_a,r.op_e,5),r.op_y!=null?r.op_y:(r.turn||null),vd(r.op_a,r.op_e,0))
     +box('순이익',r.ni_a==null?null:eok(r.ni_a),r.ni_e==null?null:eok(r.ni_e),gp(r.ni_a,r.ni_e,5),null,vd(r.ni_a,r.ni_e,0))+box('매출',r.rev_a==null?null:eok(r.rev_a),null,null,r.rev_y);
   else h+=box('주당순이익(EPS)',r.eps_a==null?null:eps(r.eps_a,m),r.eps_e==null?null:eps(r.eps_e,m),gp(r.eps_a,r.eps_e,m==='us'?.05:0),null,vd(r.eps_a,r.eps_e,2))
     +box('매출',r.rev_a==null?null:usd(r.rev_a),r.rev_e==null?null:usd(r.rev_e),gp(r.rev_a,r.rev_e,0),null,vd(r.rev_a,r.rev_e,0));
   h+='</div>'}
  else h+='<p class="er-dim">최근 발표 기록이 아직 없습니다. 매일 07:20과 18:40에 새 발표를 모읍니다.</p>';
  h+='<div class="er-two">';
  if(j.q.length)h+='<div class="er-sc"><p class="er-h">최근 다섯 분기</p><table class="er-t"><tr><th>분기</th><th>매출</th><th>영업이익</th><th>순이익</th></tr>'+j.q.slice().reverse().map(function(q){return '<tr><td>'+esc(q.p)+'</td>'+['rev','op','ni'].map(function(k){return '<td>'+big(q[k],j.cur)+(q.y[k]!=null?'<br>'+pc(q.y[k],0):'')+'</td>'}).join('')+'</tr>'}).join('')+'</table><p class="er-dim">색 있는 숫자는 작년 같은 분기 대비 · '+esc(j.fsrc)+(r&&j.q.length&&Date.parse(r.d)-Date.parse(j.q[j.q.length-1].end)>120*864e5?' · 이번 분기 보고서는 아직 표에 없습니다':'')+'</p></div>';
  else if(j.why)h+='<p class="er-dim">분기 흐름을 못 받았습니다: '+esc(j.why)+'</p>';
  if(j.hist.length)h+='<div class="er-sc"><p class="er-h">지난 발표</p><table class="er-t"><tr><th>발표일</th><th>결과</th><th>예상과 차이</th><th>주가</th></tr>'+j.hist.map(function(x){return '<tr><td>'+esc(x.d)+'</td><td class="'+(x.v==='상회'?'er-u':x.v==='하회'?'er-d':'')+'">'+(x.v||'예상 없음')+'</td><td>'+(pc(x.g)||'—')+'</td><td>'+(pc(x.x)||'—')+'</td></tr>'}).join('')+'</table></div>';
  h+='</div><div class="er-links">'+(link?'<a href="'+base+'lookup/'+encodeURIComponent(j.full)+'">종목 화면</a>':'')+(link&&(m==='us'||m==='kr')?'<a href="'+base+'lookup/'+encodeURIComponent(j.full)+'#calls">컨콜</a>':'')+(r&&/^https?:/.test(r.url||'')?'<a href="'+esc(r.url)+'" target="_blank" rel="noopener">공시 원문 ↗</a>':'')+'</div>';
  el.innerHTML=h}})();
"""

PANE_JS = r"""
(function(){if(window.__erWired)return;window.__erWired=1;
 function load(){var b=document.getElementById('si-er');if(!b||b.__on||typeof NOAH_TICKER==='undefined'||!NOAH_TICKER)return;b.__on=1;b.textContent='발표 카드를 불러오는 중…';var u=typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../';
  fetch(u+'api/earn_card?ticker='+encodeURIComponent(NOAH_TICKER),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(!j.ok)throw 0;erCard(b,j,u,false)}).catch(function(){b.__on=0;b.textContent='발표 카드를 불러오지 못했습니다. 탭을 다시 눌러 주십시오.'})}
 document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('.si-tab[data-pane="si-earnings"]'))setTimeout(load,30)})})();
"""


def pane() -> str:
    """종목 화면 '실적' 탭 맨 위 카드."""
    return ("<style>" + CARD_CSS + "</style><div class=\"si-section\"><div class=\"si-section-title\">최근 발표 — 예상과 비교 · 주가 반응</div>"
            "<div id=\"si-er\" class=\"er-card\">탭을 열면 불러옵니다…</div></div><script>" + CARD_JS + PANE_JS + "</script>")


# ── 결과 화면 ──────────────────────────────────────────────────────────
CSS = """
.ctl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.ctl input[type=search]{flex:1 1 150px;min-width:0;border:1px solid var(--border);border-radius:8px;background:var(--card);color:inherit;font:inherit;font-size:13px;padding:6px 10px}
.ctl label{font-size:13px;display:inline-flex;gap:5px;align-items:center;cursor:pointer}
.rx{width:100%;height:auto;display:block}
.rx text{font-size:11px;fill:var(--muted)}
.rx .ax{stroke:var(--border)}
.rx .zero{stroke:var(--muted);stroke-width:1}
.rx circle{cursor:pointer;fill-opacity:.55}
.rx circle:hover,.rx circle.on{fill-opacity:1;stroke:var(--strong);stroke-width:1.5}
.dot-u{fill:var(--up)}.dot-d{fill:var(--down)}
tr.sel{background:var(--sel)}
.star{color:var(--hot)}
.note{font-size:12.5px;color:var(--muted);line-height:1.65;margin:8px 0 0}
td.v{font-weight:600}
body{--er-up:var(--up);--er-dn:var(--down)}
td.co,th.co{text-align:left;white-space:normal;min-width:104px}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>상회·하회</b>는 발표 직전 증권사 예상 평균과 견준 것입니다. 한국은 영업이익, 그 밖의 나라는 주당순이익(EPS)이 기준입니다. 화면에 적는 자릿수까지 같으면 <b>부합</b>입니다.</li>
<li><b>차이 %</b>는 예상이 적자이거나 0에 가까우면 비율이 뜻을 잃어 비워 둡니다. 상회·하회 판정은 그대로 합니다.</li>
<li><b>주가 반응</b>은 미국 장전 발표면 전날 종가에서 그날 종가까지, 장후 발표면 그날 종가에서 다음 거래일 종가까지입니다. 발표 시각을 모르는 한국·아시아는 전날 종가에서 다음 거래일 종가까지 이틀을 재므로 시장 전체의 움직임이 더 섞입니다. 시장 등락은 빼지 않았습니다.</li>
<li><b>반응 지도</b>의 오른쪽 아래는 예상보다 잘 냈는데 주가가 내린 회사, 왼쪽 위는 못 냈는데 오른 회사입니다. 점을 누르면 발표 카드가 열립니다. 화면 밖으로 나가는 값은 가장자리에 붙입니다.</li>
<li><b>무엇을 싣나</b> — 미국: 상장사 가운데 발표일·실제값이 나왔고 예상이 있는 회사 전부. 한국: 잠정실적을 공시한 회사 전부. 일본·대만·중국·홍콩: 시장마다 대표 회사와 이 대시보드의 산업·AI 목록에 있는 회사(모두 400곳 남짓)만이고, 주당순이익만 봅니다. 최근 60일을 보여 줍니다.</li>
<li>미국의 주가 반응은 예상 매출 5억 달러 이상이거나 관심·보유 종목일 때만 잽니다. 예상이 아예 없는 작은 회사는 싣지 않습니다.</li>
<li>한국은 증권사 예상이 있는 회사가 일부라, 나머지는 '예상 없음'으로 두고 작년 같은 분기와 견준 값만 보입니다. 잠정실적 공시를 내지 않고 정기보고서만 내는 회사는 나오지 않습니다.</li></ul></details>"""

JS = r"""
(function(){var D=JSON.parse(document.getElementById('data').textContent),K=D.k,F=window.erFmt,esc=F.esc,pc=F.pc,FL=/*FLAG*/;
 var R=D.r.map(function(a){var o={};K.forEach(function(k,i){o[k]=a[i]});return o});
 var S={m:'kr',v:'all',n:30,own:false,q:'',d:'',key:'d',dir:-1,show:100,on:''};
 (location.hash||'').slice(1).split('&').forEach(function(p){var a=p.split('=');if(a[0]==='m'&&(FL[a[1]]!=null||a[1]==='asia'))S.m=a[1];if(a[0]==='d'&&/^\d{4}-\d\d-\d\d$/.test(a[1]||'')){S.d=a[1];S.n=0}});
 function $(i){return document.getElementById(i)}
 function med(a){if(!a.length)return null;a=a.slice().sort(function(x,y){return x-y});var h=a.length>>1;return a.length%2?a[h]:(a[h-1]+a[h])/2}
 function pool(){var lo=S.n?new Date(Date.parse(D.today)-S.n*864e5).toISOString().slice(0,10):'',q=S.q.trim().toLowerCase();
  return R.filter(function(r){return (S.m==='all'||(S.m==='asia'?r.m!=='kr'&&r.m!=='us'&&r.m!=='eu':r.m===S.m))&&(!S.d||r.d===S.d)&&(!lo||r.d>lo)&&(!S.own||r.own)&&(!q||(r.name+' '+r.tk).toLowerCase().indexOf(q)>=0)})}
 function seg(id,xs){return '<span class="seg">'+xs.map(function(x){return '<button type="button" data-set="'+id+'" data-val="'+x[0]+'" aria-pressed="'+(String(S[id])===String(x[0]))+'"'+(String(S[id])===String(x[0])?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
 function ctl(){
  $('seg').innerHTML=seg('m',[['kr','🇰🇷 한국'],['us','🇺🇸 미국'],['jp','🇯🇵 일본'],['tw','🇹🇼 대만'],['cn','🇨🇳 중국'],['hk','🇭🇰 홍콩'],['eu','🇪🇺 유럽'],['all','전체']])+seg('v',[['all','전체'],['상회','상회'],['하회','하회'],['부합','부합'],['','예상 없음']])
   +(S.d?'<button type="button" class="link" data-set="d" data-val="">'+S.d+' 하루만 보는 중 ✕</button>':seg('n',[[7,'7일'],[14,'14일'],[30,'30일'],[60,'60일']]))}
 function stat(P){var j=P.filter(function(r){return r.v}),c=function(v){return j.filter(function(r){return r.v===v})},x=function(v){return c(v).filter(function(r){return r.x!=null}).map(function(r){return r.x})},u=x('상회'),d=x('하회');
  function one(t,a){return '<div>'+(a.length?(pc(med(a))||'0.0%'):'—')+'<small>'+t+' 주가 중간값 · '+a.length+'건</small></div>'}
  $('stat').innerHTML='<div>'+P.length.toLocaleString()+'<small>발표</small></div><div><span class="up">'+c('상회').length+'</span> · <span class="down">'+c('하회').length+'</span> · '+c('부합').length+'<small>상회 · 하회 · 부합</small></div><div>'+(j.length?Math.round(c('상회').length/j.length*100)+'%':'—')+'<small>예상이 있던 '+j.length+'건 중 상회</small></div>'+one('상회한 회사',u)+one('하회한 회사',d)}
 function map(P){var L=P.filter(function(r){return r.g!=null&&r.x!=null}),s=innerWidth<640,W=s?390:1100,H=s?330:400,l=44,b=34,mx=50,my=20;
  if(L.length<3){$('map').innerHTML='<p class="note">예상과 주가 반응이 둘 다 있는 발표가 '+L.length+'건뿐이라 지도를 그리지 않습니다.</p>';return}
  function X(v){return l+(Math.max(-mx,Math.min(mx,v))+mx)/(2*mx)*(W-l-10)}function Y(v){return 10+(my-Math.max(-my,Math.min(my,v)))/(2*my)*(H-b-10)}
  var g='';[-50,-25,0,25,50].forEach(function(v){g+='<line class="'+(v?'ax':'zero')+'" x1="'+X(v)+'" x2="'+X(v)+'" y1="10" y2="'+(H-b)+'"/><text text-anchor="'+(v===50?'end':v===-50?'start':'middle')+'" x="'+(X(v)+(v===50?6:v===-50?2:0))+'" y="'+(H-b+15)+'">'+(v===50?'+50%↑':v===-50?'-50%↓':(v>0?'+':'')+v+'%')+'</text>'});
  [-20,-10,0,10,20].forEach(function(v){g+='<line class="'+(v?'ax':'zero')+'" x1="'+l+'" x2="'+(W-10)+'" y1="'+Y(v)+'" y2="'+Y(v)+'"/><text text-anchor="end" x="'+(l-5)+'" y="'+(Y(v)+4)+'">'+(v>0?'+':'')+v+'%</text>'});
  g+='<text text-anchor="middle" x="'+(l+(W-l)/2)+'" y="'+(H-3)+'">← 예상보다 못 냄 · 잘 냄 →</text><text x="'+(l+6)+'" y="24">못 냈는데 오름</text><text text-anchor="end" x="'+(W-16)+'" y="24">잘 내고 오름</text><text x="'+(l+6)+'" y="'+(H-b-8)+'">못 내고 내림</text><text text-anchor="end" x="'+(W-16)+'" y="'+(H-b-8)+'">잘 냈는데 내림</text>';
  L.slice().sort(function(a,c){return a.own-c.own}).forEach(function(r){g+='<circle class="'+(r.x>=0?'dot-u':'dot-d')+(id(r)===S.on?' on':'')+'" data-id="'+esc(id(r))+'" cx="'+X(r.g).toFixed(1)+'" cy="'+Y(r.x).toFixed(1)+'" r="'+(r.own?6.5:4)+'"><title>'+esc((r.name||r.tk)+' · 예상보다 '+r.g.toFixed(1)+'% · 주가 '+r.x.toFixed(1)+'%')+'</title></circle>'});
  $('map').innerHTML='<svg class="rx" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="예상과의 차이와 주가 반응">'+g+'</svg><p class="note">점 하나가 발표 하나입니다('+L.length+'건). 큰 점은 관심·보유 종목입니다.</p>'}
 function id(r){return r.m+'|'+r.tk+'|'+r.d}
 function val(r,k){if(k==='name')return r.name||r.tk;if(k==='a')return r.m==='kr'?(r.op_a!=null?r.op_a:r.ni_a):r.eps_a;return r[k]}
 function nums(r){if(r.m==='kr'){var o=r.op_a!=null||r.op_e!=null,a=o?r.op_a:r.ni_a,e=o?r.op_e:r.ni_e;return ['<small>'+(o?'영업이익':'순이익')+'</small>'+F.eok(a),e==null?'—':F.eok(e)]}
  if(r.eps_a!=null)return ['<small>EPS</small>'+F.eps(r.eps_a,r.m),r.eps_e==null?'—':F.eps(r.eps_e,r.m)];return ['<small>매출</small>'+F.usd(r.rev_a),r.rev_e==null?'—':F.usd(r.rev_e)]}
 function table(P){var L=P.slice().sort(function(a,b){var x=val(a,S.key),y=val(b,S.key);if(x==null||x==='')return y==null||y===''?0:1;if(y==null||y==='')return -1;return (x<y?-1:x>y?1:0)*S.dir});
  function th(k,t,l){return '<th'+(l?' class="co"':'')+'><button type="button" data-sort="'+k+'"'+(S.key===k?' class="on"':'')+'>'+t+(S.key===k?(S.dir<0?' ▼':' ▲'):'')+'</button></th>'}
  $('tbl').innerHTML=L.length?'<table><tr>'+th('d','발표일')+th('name','회사',1)+'<th>실제</th><th>예상</th>'+th('v','결과')+th('g','차이')+'<th>매출</th>'+th('x','주가 반응')+'</tr>'+L.slice(0,S.show).map(function(r){var n=nums(r),rv=r.m==='kr'?(r.rev_a==null?'—':F.eok(r.rev_a)+(r.rev_y!=null?'<small>작년보다 '+pc(r.rev_y)+'</small>':'')):r.rev_a==null?'—':F.usd(r.rev_a)+(F.gp(r.rev_a,r.rev_e,0)!=null?'<small>예상보다 '+pc(F.gp(r.rev_a,r.rev_e,0))+'</small>':'');
   return '<tr class="pick'+(id(r)===S.on?' sel':'')+'" data-id="'+esc(id(r))+'"><td>'+r.d.slice(5)+(r.hour==='bmo'?'<small>장전</small>':r.hour==='amc'?'<small>장후</small>':'')+'</td><td class="co">'+(r.own?'<span class="star">★</span> ':'')+FL[r.m]+' <button type="button" class="link" data-id="'+esc(id(r))+'">'+esc(r.name||r.tk)+'</button><small>'+esc(r.tk)+(r.per?' · '+esc(r.per):'')+'</small></td><td>'+n[0]+'</td><td>'+n[1]+'</td><td class="v '+(r.v==='상회'?'up':r.v==='하회'?'down':'flat')+'">'+(r.v||(r.op_y!=null?'<small>작년보다 '+pc(r.op_y)+'</small>':r.turn?esc(r.turn):'예상 없음'))+'</td><td>'+(pc(r.g)||'—')+'</td><td>'+rv+'</td><td>'+(pc(r.x)||'—')+'</td></tr>'}).join('')+'</table>'
   +(L.length>S.show?'<button type="button" class="more" id="more">더 보기 ('+S.show+'/'+L.length.toLocaleString()+')</button>':''):'<p class="note">조건에 맞는 발표가 없습니다.'+(FL[S.m]&&S.m!=='kr'&&S.m!=='us'&&S.v==='all'&&!S.q?' 이 시장은 3·6·9·12월 결산 뒤 한두 달에 발표가 몰리고, 야후가 실제값을 늦게 싣는 회사도 있습니다.':'')+(S.d?' '+S.d+' 발표는 아직 모으지 않았거나 없습니다.':'')+'</p>'}
 function draw(){var P=pool();ctl();stat(P);map(P);table(P.filter(function(r){return S.v==='all'||r.v===S.v}))}
 var seq=0;
 function open(k){var a=k.split('|'),c=$('card'),me=++seq;S.on=k;draw();c.hidden=false;c.innerHTML='<p class="note">발표 카드를 불러오는 중… (처음 여는 회사는 10~40초)</p>';c.scrollIntoView({block:'nearest'});
  fetch('api/earn_card?ticker='+encodeURIComponent(a[1])+'&m='+a[0]+'&d='+a[2],{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(me!==seq)return;if(!j.ok){c.innerHTML='<p class="note">'+esc(j.error||'불러오지 못했습니다')+'</p>';return}
   c.innerHTML='<div id="cbody" class="er-card"></div><button type="button" class="more" id="cx">닫기</button>';erCard($('cbody'),j,'',true)}).catch(function(){if(me===seq)c.innerHTML='<p class="note">대시보드 서버가 답하지 않았습니다. 다시 눌러 주십시오.</p>'})}
 document.addEventListener('click',function(e){var t=e.target;if(!t.closest)return;var x;
  if(x=t.closest('[data-set]')){var k=x.getAttribute('data-set'),v=x.getAttribute('data-val');S[k]=k==='n'?+v:v;if(k==='d'&&!v)S.n=30;S.show=100;draw();return}
  if(x=t.closest('[data-sort]')){k=x.getAttribute('data-sort');if(S.key===k)S.dir=-S.dir;else{S.key=k;S.dir=k==='name'?1:-1}draw();return}
  if(t.id==='more'){S.show+=200;draw();return}if(t.id==='cx'){seq++;$('card').hidden=true;S.on='';draw();return}
  if(x=t.closest('[data-id]'))open(x.getAttribute('data-id'))});
 $('own').addEventListener('change',function(e){S.own=e.target.checked;draw()});$('q').addEventListener('input',function(e){S.q=e.target.value;S.show=100;draw()});draw()})();
"""

KEYS = ("m", "tk", "d", "name", "hour", "per", "eps_e", "eps_a", "rev_e", "rev_a", "op_e", "op_a", "op_y", "ni_e", "ni_a", "rev_y", "turn", "v", "g", "x")


def _r(v):
    return round(v, 4 if abs(v) < 100 else 2 if abs(v) < 1e6 else 0) if isinstance(v, float) else v


def payload(now: datetime | None = None, own: set | None = None) -> dict:
    today = (now or datetime.now(er.KST)).astimezone(er.KST).date()
    d = {"today": today.isoformat(), "k": [*KEYS, "own"], "r": [], "at": "", "notes": {}}
    if not er.db_path().exists():
        return d
    own = er.mine() if own is None else own
    with closing(er.connect()) as con:
        d["r"] = [[_r(x[k]) for k in KEYS] + [int(x["tk"] in own)] for x in er.rows(con, (today - timedelta(days=er.BACK)).isoformat())]
        d["at"], d["notes"] = er.meta(con, "at")[:16].replace("T", " "), json.loads(er.meta(con, "notes") or "{}")
    return d


def render(d: dict | None = None) -> str:
    import html
    d = d or payload()
    ns = d["notes"]
    warn = [f"{t}: {ns[k]}" for k, t in (("us", "미국"), ("kr", "한국"), ("asia", "아시아"), ("px", "주가 반응")) if ns.get(k)]
    foot = ("미국 Finnhub · 한국 DART 잠정실적과 WISEreport(FnGuide) 예상 · 아시아 야후 주요 종목 · 종가 KRX·야후"
            + (f" · 마지막 갱신 {d['at']} KST" if d["at"] else " · 아직 첫 갱신 전입니다") + " · 매일 07:20과 18:40에 갱신"
            + (f" · 예상이 없어 싣지 않은 미국 회사 {ns['us_none']:,}곳" if ns.get("us_none") else ""))
    data = {k: d[k] for k in ("today", "k", "r")}
    return cp.shell("📊 실적 발표 결과", (
        f"{bar(PAGE)}<h1>📊 실적 발표 결과</h1><p class='sub'>최근 {er.BACK}일의 발표가 예상과 얼마나 달랐고, 주가가 어떻게 움직였나</p>"
        + "".join(f"<p class='warn'>{html.escape(x)}</p>" for x in warn) + GUIDE
        + "<div class='ctl'><span id='seg' class='segs'></span><input id='q' type='search' placeholder='회사·종목 찾기' aria-label='회사·종목 찾기'><label><input id='own' type='checkbox'>관심·보유만</label></div>"
        "<div class='card'><div class='stats' id='stat'></div></div><div class='card' id='card' hidden></div>"
        "<div class='card'><div class='hd'><h2>반응 지도</h2></div><div id='map'></div></div>"
        "<div class='card'><div class='hd'><h2>발표 목록</h2></div><div class='scroll' id='tbl'></div></div>"
        f"<p class='note'>{html.escape(foot)}</p><script id='data' type='application/json'>{cp.blob(data)}</script><script>{CARD_JS}</script>"
        f"<script>{JS.replace('/*FLAG*/', json.dumps(FLAG, ensure_ascii=False))}</script>"), CSS + CARD_CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())
