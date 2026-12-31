"""📑 분기실적분석 화면 — `quarter_report.html`. 자료는 `bot.quarter_report` 가 나라마다 구워 둔 파일을 화면이 불러 그린다."""
from __future__ import annotations

import html
import logging
import sqlite3
from contextlib import closing

from bot import chain_page as cp
from bot import quarter_report as qr
from bot import xlsx_js

log = logging.getLogger("bot.quarter_report_page")
PAGE = "quarter_report.html"

CSS = """
.qr-h{margin:0 0 4px}
.qr-f{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px;align-items:center}
.qr-f select,.qr-f input{font:inherit;font-size:13px;color:var(--text);background:var(--card);border:1px solid var(--border);border-radius:8px;padding:6px 9px;min-width:0;max-width:100%}
.qr-f input{flex:1 1 180px}
.qr-f .seg{overflow-x:auto;max-width:100%}
.qr-f .seg button{white-space:nowrap;flex:none}
.qr-g{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:10px;margin-bottom:14px}
.qr-s{text-align:left;border:1px solid var(--border);border-radius:12px;background:var(--card);padding:11px 13px;font:inherit;color:var(--text);cursor:pointer;min-width:0}
.qr-s:hover,.qr-s.on{border-color:var(--accent)}
.qr-s.on{background:var(--sel)}
.qr-s b{display:flex;justify-content:space-between;gap:8px;font-size:13.5px;color:var(--strong)}
.qr-s i{font-style:normal;font-size:18px;font-weight:650;font-variant-numeric:tabular-nums}
.qr-s small{display:block;font-size:12px;color:var(--muted);line-height:1.45;margin-top:3px}
.qr-gh{font-size:13px;font-weight:650;color:var(--strong);margin:0 0 7px}
.qr-i{border:1px solid var(--border);border-radius:12px;background:var(--card);padding:13px 16px;margin-bottom:14px}
.qr-i h2{font-size:15px;margin:0 0 8px}
.qr-i ul{margin:0;padding-left:18px;font-size:13.5px;line-height:1.75}
.qr-i li{margin-bottom:3px}
.qr-i b{color:var(--strong)}
.qr-c{font:inherit;font-size:12.5px;border:1px solid var(--border);border-radius:999px;background:none;color:var(--text);padding:3px 10px;margin:0 5px 6px 0;cursor:pointer}
.qr-ix{color:var(--accent)}
.qr-c:hover,.qr-c.on{border-color:var(--accent);color:var(--accent)}
.qr-o{border:0;background:none;color:var(--accent);font:inherit;padding:0;cursor:pointer}
.qr-v{display:block;width:100%;min-width:680px;height:auto}
.qr-v text{fill:var(--muted);font-size:11.5px}
.qr-v .n{fill:var(--text)}
.qr-v line{stroke:var(--border)}
.qr-v circle{fill:var(--accent);fill-opacity:.55;stroke:var(--card);stroke-width:2;cursor:pointer}
.qr-v circle:hover{fill-opacity:1}
.qr-y{font-size:13.5px;line-height:1.7;margin:8px 0}
.qr-t{display:inline-block;border-radius:6px;padding:1px 7px;margin:0 4px 3px 0;font-size:11.5px;font-weight:600;white-space:nowrap}
.qr-t.p{background:#e5484d1f;color:var(--up)}
.qr-t.m{background:#3b82f61f;color:var(--down)}
.qr-t.z{background:#8882;color:var(--muted)}
td.qr-n{white-space:normal;min-width:165px}
td.qr-n b{color:var(--strong);font-weight:600}
td.qr-w{white-space:normal;min-width:150px;text-align:left}
.qr-d{border:1px solid var(--accent);border-radius:12px;background:var(--card);padding:14px 16px;margin-bottom:14px}
.qr-dh{display:flex;justify-content:space-between;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:8px}
.qr-dh h2{font-size:18px}
.qr-2{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:18px}
.qr-3{font-size:13px;font-weight:650;color:var(--strong);margin:14px 0 6px}
.qr-3:first-child{margin-top:0}
.qr-p{border-left:3px solid var(--border);padding:2px 0 2px 10px;margin:0 0 10px;font-size:13px;line-height:1.6;overflow-wrap:anywhere}
.qr-p small{display:block;color:var(--muted);font-size:11.5px}
.qr-b{display:flex;height:14px;border-radius:4px;overflow:hidden;gap:2px;margin:3px 0 4px;background:var(--card)}
.qr-b span{display:block;min-width:2px}
.qr-k1{background:#4f7df0}.qr-k2{background:#d98a00}.qr-k3{background:#0f9d76}.qr-k4{background:#8a8f99}
.qr-l{font-size:12px;color:var(--muted);line-height:1.7}
.qr-l u{text-decoration:none;display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px}
.qr-x{border:0;background:none;color:var(--accent);font:inherit;font-size:13px;cursor:pointer;padding:2px 4px}
.qr-m{display:block;margin:10px auto 0;border:1px solid var(--border);border-radius:8px;background:none;color:var(--accent);font:inherit;font-size:13px;padding:7px 18px;cursor:pointer}
@media(max-width:820px){.qr-2{grid-template-columns:minmax(0,1fr)}.qr-g{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>회사가 분기마다 내는 보고서를 읽어 <b>1년 전 같은 분기</b>와 <b>직전 분기</b>에 견줍니다. 2026년 3분기 보고서부터 쌓고, 새 보고서가 나오면 회사별로 넘어갑니다.</li>
<li><b>위쪽 신호 칸</b>을 누르면 해당 회사만 남습니다. 빨강은 좋아진 쪽, 파랑은 나빠진 쪽입니다. 칸을 다시 누르면 풀립니다. 표에서 회사를 누르면 자세한 비교가 열립니다.</li>
<li><b>한 줄 해석</b>은 숫자를 말로 옮긴 것입니다. 매출과 이익이 어디로 갔고, 그 가운데 볼 만한 것을 두 가지까지 적습니다. 사람이나 AI의 의견이 아니라 신호와 같은 규칙으로 짓습니다.</li>
<li><b>성장이 빨라짐·느려짐</b>은 이번 매출 증가율(1년 전 대비)을 직전 분기의 증가율과 견준 것입니다. 매출이 늘고 있어도 속도가 꺾이면 느려짐으로 나옵니다. <b>팔아도 덜 남음</b>은 매출이 늘었는데 영업이익이 준 회사, <b>현금이 안 들어옴</b>은 이익은 났는데 영업에서 현금이 빠져나간 회사입니다(은행·보험·증권은 뺍니다).</li>
<li><b>업종 지도</b>는 업종마다 가운데 회사의 매출 증가율(가로)과 영업이익률 변화(세로)입니다. 오른쪽 위는 더 팔면서 더 남긴 업종, 오른쪽 아래는 더 팔았지만 덜 남긴 업종입니다. 위의 단추로 직전 분기와 견준 지도로 바꿀 수 있습니다. 원이 크면 회사가 많습니다.</li>
<li><b>한국</b>은 DART 보고서 전부를 읽습니다. 평일 07:00~20:38에 2분마다 새 보고서를 확인해 매출·이익 같은 숫자를 먼저 싣고, 직원 수·재고 종류·새로 적힌 문장은 원문을 읽는 대로 붙입니다. 화면을 열어 두면 1분마다 새 자료를 스스로 받습니다. 마감일처럼 수백 곳이 한꺼번에 내면 큰 회사부터라 더 걸립니다. 순이익은 비지배 몫까지 포함한 금액, 잉여현금흐름(FCF)은 영업활동 현금흐름에서 유형자산 취득을 뺀 값입니다. 업종은 보고서를 낸 날의 거래소 표입니다.</li>
<li><b>재고</b>의 완제품·만드는 중·원재료는 보고서의 표에서 읽습니다. 합계가 재무상태표와 맞는 표만 쓰므로, 표를 못 찾은 회사는 총액만 나옵니다. 완제품이 매출보다 빨리 늘면 안 팔리고 쌓이는 것일 수 있고, 원재료가 늘면 생산을 늘릴 준비일 수 있습니다.</li>
<li><b>가동률</b>은 보고서의 합계 줄, 없으면 두 보고서에 다 있는 품목의 단순 평균입니다. 회사마다 재는 법이 달라 회사끼리 견주기보다 <b>같은 회사의 변화</b>를 보십시오.</li>
<li><b>새로 적힌 것</b>은 직전 보고서의 '회사의 개요'와 '사업의 내용'에 없던 문장입니다. 숫자만 바뀐 문장은 뺐습니다. 신사업·증설·신제품 같은 말로 고른 것이라 중요하지 않은 문장이 섞이거나 빠지는 것이 있을 수 있습니다. 원문 링크로 확인하십시오.</li>
<li><b>미국</b>은 SEC, <b>중국 본토</b>는 거래소 공시 집계라 대부분의 회사가 있습니다. SEC 의 분기 숫자 표에 없는 미국 상장사(ASML·알리바바 같은 해외 회사, 씨티처럼 SEC 자료에 빠진 회사)는 야후에서 큰 곳부터 채웁니다. <b>일본·대만·홍콩·유럽</b>은 야후에서 받는 큰 회사와 대표 지수 회사입니다. 한국 말고는 직원 수·가동률·새 문장이 없습니다. 유럽과 홍콩에는 여섯 달마다 내는 회사가 많아 <span class='tag'>반기</span>로 표시하고 직전 반기와 견줍니다.</li>
<li><b>시가총액</b>은 보고서를 낸 날이 아니라 <b>가장 최근에 마감한 날</b>의 값이고, 날짜를 표 위에 적습니다. 한국은 마감 한 시간 뒤부터, 다른 나라는 그 나라 마감 서너 시간 뒤에 바뀝니다. 토요일에 들어오는 미국·유럽 금요일 값은 그날 20:40에 반영합니다.</li>
<li><b>엑셀로 받기</b>는 지금 고른 조건에 맞는 회사를 모두 받습니다. 어느 탭에서 눌러도 경영 숫자·한 줄 해석·신호가 함께 들어가고, 업종별 표는 둘째 시트에 있습니다. 재고 탭처럼 자료가 있는 회사만 보이는 탭에서는 그 회사들만 받습니다.</li>
<li>회사 이름 아래에 <b>상장한 거래소와 드는 지수</b>를 적고, 위에서 골라 볼 수 있습니다. 지수 구성종목은 일주일에 한 번 확인합니다(한국·중국은 거래소·공시 집계, 나머지는 위키백과의 구성종목 표라 막 바뀐 종목은 늦을 수 있습니다). 대만은 구성종목 표를 찾지 못해 거래소만 적습니다.</li>
<li>은행·보험은 매출의 뜻이 달라 비거나 크게 움직일 수 있습니다. 1년 전 값이 적자면 비율 대신 흑자전환·적자 확대처럼 말로 적습니다.</li></ul></details>"""

JS = xlsx_js.JS + r"""
var M=JSON.parse(document.getElementById('data').textContent),S=M.signs,D=[],F={mk:'KR',vs:'',at:'',seg:'',cap:'',ind:'',per:'',sig:'',day:'',th:'',t:'num',s:'',sort:'cap',dir:-1,n:60,id:''},SEQ=0,$=function(s){return document.querySelector(s)};
var CUR={KRW:'원',USD:'달러',CNY:'위안',JPY:'엔',TWD:'대만달러',HKD:'홍콩달러',EUR:'유로',GBP:'파운드',CHF:'스위스프랑',SEK:'크로나',DKK:'덴마크크로네',NOK:'노르웨이크로네',PLN:'즈워티'};
var HOME={KR:'KRW',US:'USD',CN:'CNY',JP:'JPY',TW:'TWD',HK:'HKD',EU:'EUR'};
var CAPS={KR:[5e14,1e14,5e13,2e13,1e13,5e12,2e12,1e12,5e11,3e11,1e11],US:[3e12,1e12,5e11,2e11,1e11,5e10,2e10,1e10,5e9,2e9,1e9],CN:[2e12,1e12,5e11,2e11,1e11,5e10,3e10,2e10,1e10],JP:[3e13,2e13,1e13,5e12,3e12,1e12,5e11,3e11],TW:[1e13,1e12,5e11,3e11,1e11,5e10,2e10],HK:[2e12,1e12,5e11,2e11,1e11,5e10,2e10],EU:[3e11,1e11,5e10,3e10,2e10,1e10,5e9]};
function won(v){return v>=1e12?v/1e12+'조':v>=1e11?v/1e11+'천억':v/1e8+'억'}
function capo(){var c=CAPS[F.mk],u=CUR[HOME[F.mk]],n=function(a,z){return D.filter(function(x){return x.cap!=null&&x.cap>=a&&x.cap<z}).length},b=[],o=[],g=function(t,l){return l.length?'<optgroup label="'+t+'">'+l.map(function(x){return '<option value="'+x[0]+'"'+(F.cap===x[0]?' selected':'')+'>'+x[1]+' '+x[2].toLocaleString()+'곳</option>'}).join('')+'</optgroup>':''};
 c.concat([0]).forEach(function(a,i){var z=i?c[i-1]:Infinity,k=n(a,z),t=!i?won(a)+u+' 이상':a?won(a)+'~'+won(z)+u:won(z)+u+' 미만';if(k||F.cap===a+'-'+z)b.push([a+'-'+z,t,k]);if(a&&(k||F.cap===a+'-Infinity'))o.push([a+'-Infinity',won(a)+u+' 이상',n(a,Infinity)])});
 return b.length?'<select data-s="cap" aria-label="모든 시가총액"><option value="">모든 시가총액</option>'+g('구간',b)+g('이만큼 이상 모두',o.slice(1))+'</select>':''}
function ato(){var s=cnt(D,function(x){return F.mk==='KR'?'':x.seg}),t={},o=function(p,m,l){var k=Object.keys(m).sort(function(a,b){return m[b]-m[a]});return k.length?'<optgroup label="'+l+'">'+k.map(function(x){return '<option value="'+esc(p+x)+'"'+(F.at===p+x?' selected':'')+'>'+esc(x)+' '+m[x].toLocaleString()+'곳</option>'}).join('')+'</optgroup>':''};D.forEach(function(x){(x.idx||[]).forEach(function(i){t[i]=(t[i]||0)+1})});
 var h=o('i',t,'지수')+o('s',s,'거래소');return h?'<select data-s="at" aria-label="모든 거래소·지수"><option value="">모든 거래소·지수</option>'+h+'</select>':''}
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function big(v){var a=Math.abs(v),t;if(a>=1e12){t=(a/1e12).toLocaleString('en-US',{maximumFractionDigits:a>=1e14?0:a>=1e13?1:2})+'조'}else if(a>=1e8){t=Math.round(a/1e8).toLocaleString()+'억'}else if(a>=1e4){t=(a/1e8).toFixed(a>=1e7?1:2)+'억'}else t=String(Math.round(a));return (v<0?'-':'')+t}
function mon(v){return v==null?'<span class="flat">—</span>':(v<0?'<span class="down">'+big(v)+'</span>':big(v))}
function sg(v,u,n){if(v==null||!isFinite(v))return '<span class="flat">—</span>';var x=+v.toFixed(n==null?1:n);if(Math.abs(x)>=1000)return '<span class="'+(x>0?'up':'down')+'">'+(x>0?Math.round(x/100+1)+'배':'-'+Math.abs(x)+u)+'</span>';return '<span class="'+(x>0?'up':x<0?'down':'flat')+'">'+(x>0?'+':'')+(x||0).toFixed(n==null?1:n)+u+'</span>'}
function gr(a,b){return a==null||b==null||b<=0?null:(a/b-1)*100}
function turn(a,b){if(a==null||b==null)return '<span class="flat">—</span>';if(b>0&&a>0)return sg(gr(a,b),'%');if(b<=0&&a>0)return '<span class="up">흑자전환</span>';if(b>0)return '<span class="down">적자전환</span>';return a<b?'<span class="down">적자 확대</span>':'<span class="up">적자 축소</span>'}
function mg(x,k,i){var a=x[k][i],r=x.rev[i];return a==null||r==null||r<=0||Math.abs(a/r)>10?null:a/r*100}
function pp(x,k,i){var a=mg(x,k,0),b=mg(x,k,i);return a==null||b==null?null:a-b}
function per(e){var d=new Date(Date.parse(e)-45*864e5),y=d.getUTCFullYear(),q=Math.floor(d.getUTCMonth()/3)+1;return String(y).slice(2)+'년 '+q+'분기'}
function pn(x,i){var e=x.es[i];if(!e)return '자료 없음';if(x.n===6){var m=+e.slice(5,7);return e.slice(2,4)+'년 '+m+'월까지 반년'}return per(e)}
function lk(x){return 'lookup/'+encodeURIComponent(F.mk==='KR'?x.tk+(x.seg==='코스닥'?'.KQ':'.KS'):x.tk)}
function tg(k){var s=S[k];return '<span class="qr-t '+(s[1]>0?'p':s[1]<0?'m':'z')+'" title="'+esc(s[2])+'">'+esc(s[0])+'</span>'}
function capi(x){var r=F.cap.split('-');return x.cap!=null&&x.cap>=+r[0]&&x.cap<+r[1]}
function ago(n){return new Date(Date.now()+324e5-(n-1)*864e5).toISOString().slice(0,10)}
var G={good3:['좋은 신호만 세 가지 이상','이익·매출·현금·재고처럼 서로 다른 세 가지 이상에서 좋은 신호만 나온 회사입니다.'],bad2:['나쁜 신호 두 가지 이상','서로 다른 두 가지 이상에서 나쁜 신호가 나온 회사입니다. 좋은 신호가 함께 있을 수도 있습니다.']};
function has(x,k){return k==='good3'?many(x,1)>=3&&!many(x,-1):k==='bad2'?many(x,-1)>=2:x.sig.indexOf(k)>=0}
function now(a){var c=cnt(a,function(x){return per(x.e)}),k=Object.keys(c).sort(function(p,q){return c[q]-c[p]||(p<q?1:-1)});return k.map(function(p){return [p,c[p]]})}
function base(){var q=F.s.trim().toLowerCase();return D.filter(function(x){return(!F.seg||x.seg===F.seg)&&(F.cap===''||capi(x))&&(!F.at||(F.at[0]==='s'?x.seg===F.at.slice(1):(x.idx||[]).indexOf(F.at.slice(1))>=0))&&(!F.ind||x.ind===F.ind)&&(!F.per||per(x.e)===F.per)&&(!F.day||x.filed&&x.filed>=ago(+F.day))&&(F.th===''||(x.th||[]).indexOf(+F.th)>=0)&&(!q||(x.name+' '+(x.org||'')+' '+x.tk+' '+x.ind+' '+(x.top[1]||'')+' '+(x.th||[]).map(function(i){return M.themes[i]}).join(' ')).toLowerCase().indexOf(q)>=0)})}
function pick(){var a=base();return F.sig?a.filter(function(x){return has(x,F.sig)}):a}
function seg(k,o){return '<span class="seg">'+o.map(function(x){return '<button type="button" data-f="'+k+'" data-v="'+esc(x[0])+'"'+(String(F[k])===String(x[0])?' class="on"':'')+'>'+esc(x[1])+'</button>'}).join('')+'</span>'}
function sel(k,all,o){return '<select data-s="'+k+'" aria-label="'+all+'"><option value="">'+all+'</option>'+o.map(function(x){return '<option value="'+esc(x[0])+'"'+(String(F[k])===String(x[0])?' selected':'')+'>'+esc(x[1])+'</option>'}).join('')+'</select>'}
function cnt(a,f){var m={};a.forEach(function(x){var k=f(x);if(k!=null&&k!=='')m[k]=(m[k]||0)+1});return m}
function ctl(){var i=cnt(D,function(x){return x.ind}),p=cnt(D,function(x){return per(x.e)}),h=seg('mk',M.lands);
 if(F.mk==='KR')h+=seg('seg',[['','전체'],['코스피','코스피'],['코스닥','코스닥']]);
 h+=ato()+capo();
 h+=sel('ind','모든 업종',Object.keys(i).sort(function(a,b){return i[b]-i[a]}).map(function(k){return [k,k+' '+i[k]]}));
 if(Object.keys(p).length>1)h+=sel('per','모든 분기',Object.keys(p).sort().reverse().map(function(k){return [k,k+' '+p[k].toLocaleString()+'곳']}));
 if(D.some(function(x){return x.filed}))h+=sel('day','보고서 낸 날 모두',[[1,'오늘 낸 보고서'],[3,'최근 3일'],[7,'최근 7일'],[30,'최근 30일']]);
 $('#ctl').innerHTML=h}
function card(k,r){return '<button type="button" class="qr-s'+(F.sig===k?' on':'')+'" data-k="'+k+'" title="'+esc(S[k][2])+'"><b><span>'+esc(S[k][0])+'</span><i class="'+(S[k][1]>0?'up':'down')+'">'+r.length.toLocaleString()+'</i></b><small>'+r.slice(0,3).map(function(x){return esc(x.name)}).join(', ')+(r.length>3?' 등':'')+'</small></button>'}
function cards(){var a=base(),h='';[[1,'좋아진 쪽'],[-1,'나빠진 쪽']].forEach(function(g){var c=Object.keys(S).filter(function(k){return S[k][1]===g[0]}).map(function(k){var r=a.filter(function(x){return x.sig.indexOf(k)>=0});return r.length?card(k,r):''}).join('');if(c)h+='<div class="qr-gh">'+g[1]+'</div><div class="qr-g">'+c+'</div>'});$('#sig').innerHTML=h||'<p class="sub">조건에 맞는 신호가 없습니다.</p>';top5(a)}
function who(a){return a.map(function(x){return '<button type="button" class="qr-o" data-i="'+esc(x.tk)+'">'+esc(x.name)+'</button>'}).join(', ')}
var KIN={black:1,netblack:1,profit:1,lever:1,margin:1,red:1,thin:1,hollow:1,sales:2,speed:2,high:2,slow:2,cash:3,paper:3,sold:4,raw:4,pile:4,busy:5,idle:5,hire:6,cut:6,'new':7};
function many(x,s){var g={};x.sig.forEach(function(k){if(S[k]&&S[k][1]===s)g[KIN[k]||k]=1});return Object.keys(g).length}
function top5(a){var o=[],r=a.filter(function(x){return gr(x.rev[0],x.rev[2])!=null}),p=a.filter(function(x){return x.op[0]!=null&&x.op[2]!=null});
 if(r.length<5){$('#sum').innerHTML='';return}
 var u=Math.round(r.filter(function(x){return x.rev[0]>x.rev[2]}).length/r.length*100),v=p.length>4?Math.round(p.filter(function(x){return x.op[0]>x.op[2]}).length/p.length*100):null;
 o.push('1년 전보다 매출이 는 회사는 <b>'+u+'%</b>'+(v==null?'':', 영업이익이 는 회사는 <b>'+v+'%</b>')+'입니다. '+(v==null?'':u-v>=8?'파는 것은 늘었는데 남는 돈은 그만큼 넓게 늘지 않았습니다.':v-u>=8?'매출보다 이익이 더 넓게 좋아졌습니다.':'매출과 이익이 비슷한 폭으로 움직였습니다.'));
 var f=function(k){return a.filter(function(x){return x.sig.indexOf(k)>=0})},s1=f('speed').length,s2=f('slow').length;
 if(s1+s2>4)o.push('성장이 빨라진 회사 <b>'+s1.toLocaleString()+'곳</b>, 느려진 회사 <b>'+s2.toLocaleString()+'곳</b>입니다. '+(s1>s2*1.3?'빨라지는 쪽이 많습니다.':s2>s1*1.3?'느려지는 쪽이 많습니다.':'두 쪽이 비슷합니다.'));
 if(!F.ind){var g=groups(a).filter(function(x){return x.n>=5&&x.mid!=null}).sort(function(x,y){return y.mid-x.mid}),w=function(l){return l.map(function(x){return '<button type="button" class="qr-o" data-g="'+esc(x.k)+'">'+esc(x.k)+'</button> '+sg(x.mid,'%')}).join(', ')};
  if(g.length>=6)o.push('매출이 가장 많이 는 업종은 '+w(g.slice(0,3))+', 가장 약한 업종은 '+w(g.slice(-3).reverse())+'입니다(업종 안 가운데 회사의 1년 전 대비).')}
 var by=function(x,y){return (y.cap||0)-(x.cap||0)},good=a.filter(function(x){return has(x,'good3')}).sort(by),bad=a.filter(function(x){return has(x,'bad2')}).sort(by),go=function(k){return ' <button type="button" class="qr-c'+(F.sig===k?' on':'')+'" data-k="'+k+'" data-go="1">'+(F.sig===k?'풀기':'이 회사들만 보기')+'</button><button type="button" class="qr-c" data-xl="'+k+'">엑셀</button>'},qs=now(a);
 if(good.length)o.push('이익·매출·현금·재고처럼 서로 다른 세 가지 이상에서 좋은 신호만 나온 회사 <b>'+good.length.toLocaleString()+'곳</b>. 큰 곳부터 '+who(good.slice(0,5))+(good.length>5?' 등':'')+'입니다.'+go('good3'));
 if(bad.length)o.push('서로 다른 두 가지 이상에서 나쁜 신호가 나온 회사 <b>'+bad.length.toLocaleString()+'곳</b>. 큰 곳부터 '+who(bad.slice(0,5))+(bad.length>5?' 등':'')+'입니다.'+go('bad2'));
 $('#sum').innerHTML='<div class="qr-i"><h2>이번 분기('+esc(qs[0][0])+')에 눈에 띄는 것</h2>'+(qs.length>1?'<p class="sub">'+qs.slice(0,3).map(function(q){return esc(q[0])+' '+q[1].toLocaleString()+'곳'}).join(' · ')+(qs.length>3?' · 그 밖 '+qs.slice(3).reduce(function(s,q){return s+q[1]},0).toLocaleString()+'곳':'')+'. 결산 달이 회사마다 달라 가장 가까운 분기로 셉니다.</p>':'')+'<ul>'+o.map(function(x){return '<li>'+x+'</li>'}).join('')+'</ul></div>'}
function chips(){var c={};D.forEach(function(x){(x.th||[]).forEach(function(i){c[i]=(c[i]||0)+1})});var k=Object.keys(c).sort(function(a,b){return c[b]-c[a]});return k.length?'<div class="qr-gh">여러 회사가 새로 적은 말</div><div>'+k.slice(0,18).map(function(i){return '<button type="button" class="qr-c'+(String(F.th)===i?' on':'')+'" data-th="'+i+'">'+esc(M.themes[i])+' '+c[i]+'곳</button>'}).join('')+'</div>':''}
function fast(x){var a=gr(x.rev[0],x.rev[2]),b=gr(x.rev[1],(x.was||[])[0]);return a==null||b==null?null:a-b}
function stay(x,i){return x.inv[i]==null||!(x.rev[i]>0)?null:x.inv[i]/(x.rev[i]/x.n)}
function key(x){var k=F.sort;switch(k){case 'cap':return x.cap;case 'rev':return x.rev[0];case 'ry':return gr(x.rev[0],x.rev[2]);case 'rq':return gr(x.rev[0],x.rev[1]);case 'op':return x.op[0];case 'oy':return gr(x.op[0],x.op[2]);case 'oq':return gr(x.op[0],x.op[1]);case 'omq':return pp(x,'op',1);case 'niq':return gr(x.ni[0],x.ni[1]);case 'om':return mg(x,'op',0);case 'omy':return pp(x,'op',2);case 'ni':return x.ni[0];case 'niy':return gr(x.ni[0],x.ni[2]);case 'nm':return mg(x,'ni',0);case 'fcf':return x.fcf[0];case 'inv':return x.inv[0];case 'im':return stay(x,0);case 'fast':return fast(x);case 'iq':return gr(x.inv[0],x.inv[1]);case 'fq':return gr(x.fin[0],x.fin[1]);case 'wq':return gr(x.wip[0],x.wip[1]);case 'aq':return gr(x.raw[0],x.raw[1]);case 'ut':return x.util[0];case 'uq':return x.util[0]==null||x.util[1]==null?null:x.util[0]-x.util[1];case 'emp':return x.emp[0];case 'eq':return gr(x.emp[0],x.emp[1]);case 'ey':return gr(x.emp[0],x.emp[2]);case 'new':return x['new'];case 'sig':return x.sig.reduce(function(a,s){return a+S[s][1]},0)+x.sig.length/100;case 'd':return x.filed?Date.parse(x.filed):null}return null}
function sorted(a){return a.map(function(x){return [key(x),x]}).sort(function(p,q){if(p[0]==null)return q[0]==null?0:1;if(q[0]==null)return -1;return F.dir*(p[0]-q[0])}).map(function(p){return p[1]})}
function th(k,n,s){return '<th><button type="button" data-o="'+k+'"'+(F.sort===k?' class="on"':'')+'>'+n+(F.sort===k?(F.dir<0?' ↓':' ↑'):'')+'</button>'+(s?'<small>'+s+'</small>':'')+'</th>'}
function fc(x){return x.cur&&HOME[F.mk]&&x.cur!==HOME[F.mk]?'<span class="tag">'+esc(CUR[x.cur]||x.cur)+'</span>':''}
function ix(x){return (x.idx||[]).length?'<small class="qr-ix">'+x.idx.map(esc).join(' · ')+'</small>':''}
function name(x){return '<td class="qr-n"><b>'+esc(x.name)+'</b>'+(x.n===6?'<span class="tag">반기</span>':'')+fc(x)+'<small>'+esc([x.tk,x.seg,x.ind].filter(Boolean).join(' · '))+(x.cap!=null?' · '+big(x.cap):'')+'</small>'+ix(x)+'</td>'}
function fd(){return D.some(function(x){return x.filed})}
var T={say:{h:function(){return '<th class="l">한 줄 해석</th>'+th('ry','매출','1년 전 대비')+th('fast','성장 속도','직전 분기 대비')+th('oy','영업이익','1년 전 대비')},r:function(x){return '<td class="w">'+esc(x.say||'견줄 숫자가 아직 모자랍니다.')+'</td><td>'+sg(gr(x.rev[0],x.rev[2]),'%')+'</td><td>'+sg(fast(x),'%p')+'</td><td>'+turn(x.op[0],x.op[2])+'</td>'}},
num:{h:function(){return th('rev','매출')+th('ry','1년 전 대비')+th('rq','직전 대비')+th('op','영업이익')+th('oy','1년 전 대비')+th('oq','직전 대비')+th('om','영업이익률')+th('omy','변화','1년 전 대비')+th('omq','변화','직전 대비')+th('ni','순이익')+th('niy','1년 전 대비')+th('niq','직전 대비')+th('nm','순이익률')+th('fcf','FCF')},r:function(x){var m=mg(x,'op',0),n=mg(x,'ni',0);return '<td>'+mon(x.rev[0])+'</td><td>'+sg(gr(x.rev[0],x.rev[2]),'%')+'</td><td>'+sg(gr(x.rev[0],x.rev[1]),'%')+'</td><td>'+mon(x.op[0])+'</td><td>'+turn(x.op[0],x.op[2])+'</td><td>'+turn(x.op[0],x.op[1])+'</td><td>'+(m==null?'<span class="flat">—</span>':m.toFixed(1)+'%')+'</td><td>'+sg(pp(x,'op',2),'%p')+'</td><td>'+sg(pp(x,'op',1),'%p')+'</td><td>'+mon(x.ni[0])+'</td><td>'+turn(x.ni[0],x.ni[2])+'</td><td>'+turn(x.ni[0],x.ni[1])+'</td><td>'+(n==null?'<span class="flat">—</span>':n.toFixed(1)+'%')+'</td><td>'+mon(x.fcf[0])+'</td>'}},
inv:{h:function(){return th('inv','재고 합계')+th('im','쌓인 양','몇 달치 매출')+th('iq','직전 대비')+th('fq','완제품','직전 대비')+th('wq','만드는 중','직전 대비')+th('aq','원재료·부품','직전 대비')+th('rq','매출','직전 대비')+th('ut','가동률')+th('uq','변화','직전 보고서 대비')},r:function(x){function c(k){return '<td>'+sg(gr(x[k][0],x[k][1]),'%')+(x[k][0]!=null?'<small>'+big(x[k][0])+'</small>':'')+'</td>'}var q=stay(x,0),q1=stay(x,1);return '<td>'+mon(x.inv[0])+'</td><td>'+(q==null?'<span class="flat">—</span>':q.toFixed(1)+'달'+(q1==null?'':'<small>직전 '+q1.toFixed(1)+'달</small>'))+'</td><td>'+sg(gr(x.inv[0],x.inv[1]),'%')+'</td>'+c('fin')+c('wip')+c('raw')+'<td>'+sg(gr(x.rev[0],x.rev[1]),'%')+'</td><td>'+(x.util[0]==null?'<span class="flat">—</span>':x.util[0].toFixed(1)+'%')+'</td><td>'+sg(x.util[0]==null||x.util[1]==null?null:x.util[0]-x.util[1],'%p')+'</td>'},f:function(x){return x.inv[0]!=null||x.util[0]!=null}},
emp:{h:function(){return th('emp','직원 수')+th('eq','직전 분기 대비')+th('ey','1년 전 대비')+th('ry','매출','1년 전 대비')+'<th>직원 1명당 매출<small>석 달</small></th>'},r:function(x){function d(i){var a=x.emp[0],b=x.emp[i];return a==null||b==null?'<span class="flat">—</span>':sg(gr(a,b),'%')+'<small>'+(a>=b?'+':'')+(a-b).toLocaleString()+'명</small>'}return '<td>'+(x.emp[0]==null?'—':x.emp[0].toLocaleString()+'명')+'</td><td>'+d(1)+'</td><td>'+d(2)+'</td><td>'+sg(gr(x.rev[0],x.rev[2]),'%')+'</td><td>'+(x.emp[0]&&x.rev[0]!=null?big(x.rev[0]/x.emp[0]):'—')+'</td>'},f:function(x){return x.emp[0]!=null}},
txt:{h:function(){return th('new','새 문장')+'<th class="l">가장 눈에 띄는 것</th>'+th('d','보고서 낸 날')},r:function(x){return '<td>'+x['new']+'</td><td class="w">'+(x.top.length?'<span class="qr-t z">'+esc(x.top[0])+'</span>'+esc(x.top[1].length>170?x.top[1].slice(0,170)+'…':x.top[1]):'')+'</td><td>'+esc(x.filed||'')+'</td>'},f:function(x){return x['new']>0}},
all:{h:function(){return th('sig','신호')+th('ry','매출','1년 전 대비')+th('rq','매출','직전 대비')+th('oy','영업이익','1년 전 대비')+th('oq','영업이익','직전 대비')+(fd()?th('d','보고서 낸 날'):'')},r:function(x){return '<td class="qr-w">'+(x.sig.map(tg).join('')||'<span class="flat">—</span>')+'</td><td>'+sg(gr(x.rev[0],x.rev[2]),'%')+'</td><td>'+sg(gr(x.rev[0],x.rev[1]),'%')+'</td><td>'+turn(x.op[0],x.op[2])+'</td><td>'+turn(x.op[0],x.op[1])+'</td>'+(fd()?'<td>'+esc(x.filed||'—')+'</td>':'')}}};
function med(a){a=a.filter(function(v){return v!=null&&isFinite(v)}).sort(function(p,q){return p-q});return a.length?a[Math.floor((a.length-1)/2)]:null}
function sum(a,k,i,j){var p=0,q=0;a.forEach(function(x){if(x[k][i]!=null&&x[k][j]!=null){p+=x[k][i];q+=x[k][j]}});return [p,q]}
function groups(l,j){j=j||2;var g={};l.forEach(function(x){if(x.ind)(g[x.ind]=g[x.ind]||[]).push(x)});return Object.keys(g).filter(function(k){return g[k].length>=3}).map(function(k){var a=g[k],s=sum(a,'rev',0,j),o=sum(a,'op',0,j);return {k:k,n:a.length,rv:gr(s[0],s[1]),mid:med(a.map(function(x){return gr(x.rev[0],x.rev[j])})),o:o,om:med(a.map(function(x){return pp(x,'op',j)})),iv:med(a.map(function(x){return gr(x.inv[0],x.inv[1])})),up:a.filter(function(x){return x.op[0]!=null&&x.op[j]!=null&&x.op[0]>x.op[j]}).length,t:a.filter(function(x){return x.op[0]!=null&&x.op[j]!=null}).length}})}
function map(r){var p=r.filter(function(x){return x.mid!=null&&x.om!=null});if(p.length<5)return '';
 var W=900,H=430,L=46,R=16,T0=26,B=40,q=function(f){var v=p.map(function(x){return Math.abs(f(x))}).sort(function(a,b){return a-b});return v[Math.floor((v.length-1)*.92)]},X=Math.max(5,Math.ceil(q(function(x){return x.mid})*1.15/5)*5),Y=Math.max(1,Math.ceil(q(function(x){return x.om})*1.2)),
 cx=function(v){return L+(Math.max(-X,Math.min(X,v))+X)/(2*X)*(W-L-R-44)+22},cy=function(v){return T0+(Y-Math.max(-Y,Math.min(Y,v)))/(2*Y)*(H-T0-B-30)+15},h='',bx=[];
 h+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+cy(0)+'" y2="'+cy(0)+'"/><line x1="'+cx(0)+'" x2="'+cx(0)+'" y1="'+T0+'" y2="'+(H-B)+'"/>';
 h+='<text x="'+(W-R)+'" y="'+(T0-9)+'" text-anchor="end">더 팔고 더 남김</text><text x="'+L+'" y="'+(T0-9)+'">덜 팔고 더 남김</text><text x="'+(W-R)+'" y="'+(H-B+15)+'" text-anchor="end">더 팔고 덜 남김</text><text x="'+L+'" y="'+(H-B+15)+'">덜 팔고 덜 남김</text>';
 [-X,0,X].forEach(function(v){h+='<text x="'+cx(v)+'" y="'+(H-6)+'" text-anchor="'+(v<0?'start':v>0?'end':'middle')+'">'+(v?'매출 '+(v>0?'+':'')+v+'%':F.vs==='q'?'직전 분기와 같음':'1년 전과 같음')+'</text>'});
 [-Y,Y].forEach(function(v){h+='<text x="'+(L-6)+'" y="'+(cy(v)+4)+'" text-anchor="end">'+(v>0?'+':'')+v+'%p</text>'});
 p.sort(function(a,b){return b.n-a.n});p.forEach(function(x){x.r=Math.max(5,Math.min(20,3.2+Math.sqrt(x.n)*1.25));bx.push([cx(x.mid)-x.r,cy(x.om)-x.r,cx(x.mid)+x.r,cy(x.om)+x.r])});
 p.forEach(function(x){h+='<circle cx="'+cx(x.mid).toFixed(1)+'" cy="'+cy(x.om).toFixed(1)+'" r="'+x.r.toFixed(1)+'" data-g="'+esc(x.k)+'"><title>'+esc(x.k)+' '+x.n+'곳 · 매출 '+x.mid.toFixed(1)+'% · 이익률 '+(x.om>0?'+':'')+x.om.toFixed(1)+'%p</title></circle>'});
 p.slice().sort(function(a,b){var f=function(x){return Math.abs(x.mid)/X+Math.abs(x.om)/Y+x.n/200};return f(b)-f(a)}).forEach(function(x){var w=x.k.length*11.2+4,y=cy(x.om),c=cx(x.mid),o=[[c+x.r+3,'start'],[c-x.r-3-w,'end']],i;for(i=0;i<2;i++){var a=[o[i][0],y-8,o[i][0]+w,y+8];if(a[0]<L||a[2]>W-2||bx.some(function(b){return a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1]}))continue;bx.push(a);h+='<text class="n" x="'+(i?a[2]:a[0]).toFixed(1)+'" y="'+(y+4).toFixed(1)+'" text-anchor="'+o[i][1]+'">'+esc(x.k)+'</text>';break}});
 return '<div class="qr-gh">업종 지도</div><div class="scroll"><svg class="qr-v" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="업종별 매출 증가율과 영업이익률 변화">'+h+'</svg></div><p class="note">가로는 매출의 '+(F.vs==='q'?'직전 분기':'1년 전')+' 대비, 세로는 '+(F.vs==='q'?'직전 분기':'1년 전')+'보다 바뀐 영업이익률이고 둘 다 업종 안 가운데 값입니다. 범위를 넘는 업종은 가장자리에 붙였습니다. 원을 누르면 그 업종 회사만 봅니다.</p>'}
function inds(){var a=pick(),y=groups(a,2),q={},r=(F.vs==='q'?groups(a,1):y).slice().sort(function(a,b){return (b.mid==null?-1e9:b.mid)-(a.mid==null?-1e9:a.mid)}),Y={};groups(a,1).forEach(function(x){q[x.k]=x});y.forEach(function(x){Y[x.k]=x});
 var c=function(f){return function(k){return '<td>'+f(Y[k])+'</td><td>'+f(q[k])+'</td>'}},cs=[c(function(x){return sg(x.rv,'%')}),c(function(x){return sg(x.mid,'%')}),c(function(x){return turn(x.o[0],x.o[1])}),c(function(x){return x.t?Math.round(x.up/x.t*100)+'%':'—'}),c(function(x){return sg(x.om,'%p')})],h2=function(t){return '<th>'+t+'<small>1년 전 대비</small></th><th>'+t+'<small>직전 대비</small></th>'};
 return r.length?'<p>'+seg('vs',[['','1년 전 대비'],['q','직전 분기 대비']])+'</p>'+map(r)+'<div class="scroll"><table><thead><tr><th>업종</th><th>회사</th>'+['매출 합계','매출 가운데 값','영업이익 합계','이익 는 회사','이익률 변화'].map(h2).join('')+'<th>재고 변화<small>직전 대비</small></th></tr></thead><tbody>'+r.map(function(x){return '<tr class="pick" data-g="'+esc(x.k)+'"><td>'+esc(x.k)+'</td><td>'+x.n+'</td>'+cs.map(function(f){return f(x.k)}).join('')+'<td>'+sg(x.iv,'%')+'</td></tr>'}).join('')+'</tbody></table></div><p class="note">합계는 두 기간 값이 다 있는 회사끼리만 더했습니다. 이익률과 재고 변화는 업종 안 가운데 회사의 값입니다. 직전 대비는 계절을 타는 업종(유통·난방·건설 등)에서 크게 움직입니다. 업종을 누르면 그 업종 회사만 봅니다.</p>':'<p class="sub">업종으로 묶을 회사가 아직 모자랍니다.</p>'}
function capn(){var c=cnt(D,function(x){return x.cap!=null?x.capd:''}),k=Object.keys(c).sort(function(p,q){return c[q]-c[p]})[0];var n=D.filter(function(x){return x.cap!=null}).length;return !k?'':c[k]>=n*.9?' · 시가총액은 '+esc(k)+' 종가 기준':' · 시가총액 날짜는 회사마다 다름'}
var XB=' <button type="button" class="qr-c" data-xl="">엑셀로 받기</button>';
function list(){var t=T[F.t],a;if(F.t==='ind'){$('#tbl').innerHTML='<p class="sub">'+pick().length.toLocaleString()+'곳'+XB+'</p>'+inds();return}a=pick();if(t.f)a=a.filter(t.f);a=sorted(a);
 $('#tbl').innerHTML=(F.t==='txt'?chips():'')+'<p class="sub">'+(F.th!==''?'<b>'+esc(M.themes[F.th])+'</b>을(를) 새로 적은 회사 · ':'')+(F.sig?'<b>'+esc((S[F.sig]||G[F.sig])[0])+'</b>: '+esc(S[F.sig]?S[F.sig][2]:G[F.sig][1])+' · ':'')+a.length.toLocaleString()+'곳'+(HOME[F.mk]&&F.mk!=='EU'?' · 금액 단위 '+CUR[HOME[F.mk]]+(F.mk==='HK'||F.mk==='US'?'(이름 옆에 다른 통화가 적힌 회사는 그 통화)':''):' · 금액은 회사 보고 통화')+capn()+(a.length?XB:'')+'</p>'+(a.length?'<div class="scroll"><table><thead><tr>'+th('cap','회사','시가총액 순')+t.h()+'</tr></thead><tbody>'+a.slice(0,F.n).map(function(x){return '<tr class="pick'+(x.tk===F.id?' mark':'')+'" data-i="'+esc(x.tk)+'">'+name(x)+t.r(x)+'</tr>'}).join('')+'</tbody></table></div>'+(a.length>F.n?'<button type="button" class="qr-m" data-m="1">더 보기('+(a.length-F.n).toLocaleString()+'곳)</button>':''):'<p>'+(D.length?'조건에 맞는 회사가 없습니다.':'이 나라는 아직 첫 수집 전입니다.')+'</p>')}
function txt(h){return h.replace(/<[^>]*>/g,'').replace(/^—$/,'')}
function nz(v){return v==null||!isFinite(v)?null:+v.toFixed(1)}
function sheets(a){var kr=F.mk==='KR',U=kr?1e8:1e6,un=kr?'억원':'백만',m=function(v){return v==null?null:+(v/U).toFixed(Math.abs(v/U)<100?1:0)},tn=function(p,q){var g=p>0&&q>0?gr(p,q):null;return g==null?txt(turn(p,q)):nz(g)},
 C=[['회사',24,'G',function(x){return x.name}],['종목코드',12,'G',function(x){return x.tk}],['원래 이름',22,'G',function(x){return x.org}],['거래소',12,'G',function(x){return x.seg}],['지수',24,'G',function(x){return (x.idx||[]).join(', ')}],['업종',18,'G',function(x){return x.ind}],['시가총액('+(kr?'억원':'백만 '+CUR[HOME[F.mk]])+')',14,'N',function(x){return x.cap==null?null:Math.round(x.cap/U)}],['시가총액 날짜',12,'G',function(x){return x.cap==null?'':x.capd}],
 ['분기',14,'G',function(x){return pn(x,0)}],['결산일',11,'G',function(x){return x.e}],['보고서 낸 날',11,'G',function(x){return x.filed}],['한 줄 해석',60,'W',function(x){return x.say}],['보고 통화',9,'G',function(x){return x.cur}],
 ['매출('+un+')',13,'N',function(x){return m(x.rev[0])}],['매출 1년 전 대비(%)',11,'P',function(x){return nz(gr(x.rev[0],x.rev[2]))}],['매출 직전 대비(%)',11,'P',function(x){return nz(gr(x.rev[0],x.rev[1]))}],['성장 속도 직전 분기 대비(%p)',12,'P',function(x){return nz(fast(x))}],
 ['영업이익('+un+')',13,'N',function(x){return m(x.op[0])}],['영업이익 1년 전 대비(%)',11,'P',function(x){return tn(x.op[0],x.op[2])}],['영업이익 직전 대비(%)',11,'P',function(x){return tn(x.op[0],x.op[1])}],['영업이익률(%)',10,'P',function(x){return nz(mg(x,'op',0))}],['영업이익률 1년 전 대비(%p)',10,'P',function(x){return nz(pp(x,'op',2))}],['영업이익률 직전 대비(%p)',10,'P',function(x){return nz(pp(x,'op',1))}],
 ['순이익('+un+')',13,'N',function(x){return m(x.ni[0])}],['순이익 1년 전 대비(%)',11,'P',function(x){return tn(x.ni[0],x.ni[2])}],['순이익 직전 대비(%)',11,'P',function(x){return tn(x.ni[0],x.ni[1])}],['순이익률(%)',10,'P',function(x){return nz(mg(x,'ni',0))}],['FCF('+un+')',13,'N',function(x){return m(x.fcf[0])}],
 ['재고('+un+')',13,'N',function(x){return m(x.inv[0])}],['재고(몇 달치 매출)',10,'P',function(x){return nz(stay(x,0))}],['재고 직전 대비(%)',10,'P',function(x){return nz(gr(x.inv[0],x.inv[1]))}]];
 if(kr)C.push(['가동률(%)',9,'P',function(x){return nz(x.util[0])}],['가동률 변화(%p)',9,'P',function(x){return x.util[0]==null||x.util[1]==null?null:nz(x.util[0]-x.util[1])}],['직원 수',9,'N',function(x){return x.emp[0]}],['직원 1년 전 대비(명)',10,'N',function(x){return x.emp[0]==null||x.emp[2]==null?null:x.emp[0]-x.emp[2]}],['새 문장 수',8,'N',function(x){return x['new']}],['가장 눈에 띄는 새 문장',50,'W',function(x){return x.top.length?x.top[0]+': '+x.top[1]:''}]);
 var sg_=function(s){return function(x){return x.sig.filter(function(k){return S[k]&&S[k][1]===s}).map(function(k){return S[k][0]}).join(', ')}};
 C.push(['좋은 신호',30,'W',sg_(1)],['나쁜 신호',30,'W',sg_(-1)],['보고서 원문',30,'G',function(x){return x.url}]);
 var o=[{n:'회사',h:C.map(function(c){return c[0]}),w:C.map(function(c){return c[1]}),f:C.map(function(c){return c[2]}),r:a.map(function(x){return C.map(function(c){return c[3](x)})})}],g=groups(a).sort(function(p,q){return (q.mid==null?-1e9:q.mid)-(p.mid==null?-1e9:p.mid)});
 var g1={};groups(a,1).forEach(function(x){g1[x.k]=x});
 if(g.length){var hs=['매출 합계','매출 가운데 값','영업이익 합계','이익 는 회사','이익률 변화 가운데 값'],un2=['%','%','%','%','%p'],fv=[function(x){return nz(x.rv)},function(x){return nz(x.mid)},function(x){return tn(x.o[0],x.o[1])},function(x){return x.t?Math.round(x.up/x.t*100):null},function(x){return nz(x.om)}],H=['업종','회사 수'];hs.forEach(function(t,i){H.push(t+' 1년 전 대비('+un2[i]+')',t+' 직전 대비('+un2[i]+')')});H.push('재고 직전 대비 가운데 값(%)');
  o.push({n:'업종별',h:H,w:[22,9].concat(H.slice(2).map(function(){return 13})),f:['G','N'].concat(H.slice(2).map(function(){return 'P'})),r:g.map(function(x){var r=[x.k,x.n];fv.forEach(function(f){r.push(f(x),f(g1[x.k]))});r.push(nz(x.iv));return r})})}
 return o}
function excel(k){var a=k?base().filter(function(x){return has(x,k)}):pick(),t=T[F.t];if(!k&&t&&t.f)a=a.filter(t.f);if(!a.length)return;a=sorted(a);k=k||F.sig;
 var l=M.lands.filter(function(x){return x[0]===F.mk})[0][1],n=['분기실적분석',l,now(a)[0][0].replace(' ',''),k?(S[k]||G[k])[0].replace(/[^가-힣A-Za-z0-9]/g,''):'',new Date(Date.now()+324e5).toISOString().slice(0,10)];XL.save(n.filter(Boolean).join('_')+'.xlsx',XL.xlsx(sheets(a)))}
function bar(x,i){var ks=[['fin','qr-k1'],['wip','qr-k2'],['raw','qr-k3'],['etc','qr-k4']],s=0;ks.forEach(function(k){s+=Math.max(x[k[0]][i]||0,0)});return s?'<div class="qr-l">'+esc(pn(x,i))+' · '+big(x.inv[i]!=null?x.inv[i]:s)+'</div><div class="qr-b">'+ks.map(function(k){var v=x[k[0]][i];return v>0?'<span class="'+k[1]+'" style="flex:'+(v/s).toFixed(4)+'"></span>':''}).join('')+'</div>':''}
function peers(x){var a=D.filter(function(y){return y.ind===x.ind});if(!x.ind||a.length<5)return '';
 var h=[['매출 증가율(1년 전 대비)',function(y){return gr(y.rev[0],y.rev[2])},'%'],['직전 분기의 매출 증가율',function(y){return gr(y.rev[1],(y.was||[])[0])},'%'],['영업이익률',function(y){return mg(y,'op',0)},'%'],['영업이익률 변화(1년 전 대비)',function(y){return pp(y,'op',2)},'%p'],['재고(몇 달치 매출)',function(y){return stay(y,0)},'달']].map(function(q){var v=q[1](x),l=a.map(q[1]).filter(function(z){return z!=null&&isFinite(z)});if(v==null||l.length<5)return '';var m=med(l),f=q[2]==='달'||q[0]==='영업이익률'?function(z){return z.toFixed(1)+q[2]}:function(z){return sg(z,q[2])};return '<tr><td>'+q[0]+'</td><td>'+f(v)+'</td><td>'+f(m)+'</td><td>'+l.length+'곳 중 '+(l.filter(function(z){return z>v}).length+1)+'번째</td></tr>'}).join('');
 return h?'<div class="qr-3">같은 업종과 견주면 <small class="sub">'+esc(x.ind)+'</small></div><div class="scroll"><table><thead><tr><th></th><th>이 회사</th><th>업종 가운데 값</th><th>높은 순</th></tr></thead><tbody>'+h+'</tbody></table></div>':''}
function detail(x){var l=[['매출','rev'],['영업이익','op'],['영업이익률','op',1],['순이익','ni'],['순이익률','ni',1],['영업에서 번 현금','ocf'],['잉여현금흐름','fcf'],['재고 합계','inv'],['· 완제품','fin'],['· 만드는 중','wip'],['· 원재료·부품','raw'],['가동률','util',2],['직원 수','emp',3]],h='';
 l.forEach(function(r){var k=r[1],v=x[k];if(r[2]===1){if(mg(x,k,0)==null)return;h+='<tr><td>'+r[0]+'</td>'+[2,1,0].map(function(i){var m=mg(x,k,i);var c=m==null?'—':m.toFixed(1)+'%';return '<td>'+(i?c:'<b>'+c+'</b>')+'</td>'}).join('')+'<td>'+sg(pp(x,k,1),'%p')+'</td><td>'+sg(pp(x,k,2),'%p')+'</td></tr>';return}
  if(!v||v[0]==null&&v[1]==null)return;var f=r[2]===2?function(a){return a==null?'—':a.toFixed(1)+'%'}:r[2]===3?function(a){return a==null?'—':a.toLocaleString()+'명'}:mon,d=r[2]===2?function(i){return sg(v[0]==null||v[i]==null?null:v[0]-v[i],'%p')}:/op|ni|ocf|fcf/.test(k)?function(i){return turn(v[0],v[i])}:function(i){return sg(gr(v[0],v[i]),'%')};
  h+='<tr><td>'+r[0]+'</td><td>'+f(v[2])+'</td><td>'+f(v[1])+'</td><td><b>'+f(v[0])+'</b></td><td>'+d(1)+'</td><td>'+d(2)+'</td></tr>'});
 var bs=bar(x,1)+bar(x,0);
 return '<div class="qr-d"><div class="qr-dh"><h2>'+esc(x.name)+' <small class="sub">'+esc([x.tk,x.seg,x.ind].filter(Boolean).join(' · '))+'</small></h2><button type="button" class="qr-x" data-x="1">닫기</button></div><p class="sub">'+(x.cap!=null?'시가총액 '+big(x.cap)+(CUR[HOME[F.mk]]||'')+(x.capd?' ('+esc(x.capd)+')':'')+' · ':'')+(x.filed?'보고서 '+esc(x.filed)+' 제출 · ':'')+'<a class="link" href="'+esc(x.url)+'" target="_blank" rel="noopener">보고서 원문</a> · <a class="link" href="'+lk(x)+'">종목 화면</a></p>'+ix(x)+'<p>'+x.sig.map(tg).join('')+'</p>'+(x.say?'<p class="qr-y">'+esc(x.say)+'</p>':'')+(x.why?'<p class="warn">'+esc(x.why)+'</p>':'')
 +'<div class="qr-2"><div><div class="scroll"><table><thead><tr><th>'+esc(CUR[x.cur]||x.cur||'보고 통화')+'</th><th>'+esc(pn(x,2))+'</th><th>'+esc(pn(x,1))+'</th><th>'+esc(pn(x,0))+'</th><th>직전 대비</th><th>1년 전 대비</th></tr></thead><tbody>'+h+'</tbody></table></div>'+(bs?'<div class="qr-3">재고의 종류</div>'+bs+'<div class="qr-l"><u class="qr-k1"></u>완제품 <u class="qr-k2"></u>만드는 중 <u class="qr-k3"></u>원재료·부품 <u class="qr-k4"></u>기타</div>':'')+peers(x)+'<div id="rate"></div></div><div id="news">'+(F.mk==='KR'?'<p class="sub">불러오는 중입니다.</p>':'<p class="sub">직원 수, 가동률, 새로 적힌 문장은 한국 회사만 읽습니다.</p>')+'</div></div></div>'}
function open(tk){var x=D.filter(function(r){return r.tk===tk})[0];if(!x)return;F.id=tk;$('#det').innerHTML=detail(x);list();$('#det').scrollIntoView&&$('#det').scrollIntoView({block:'start'});if(F.mk!=='KR')return;
 fetch('api/quarter_report?id=KR:'+encodeURIComponent(tk)).then(function(r){return r.json()}).then(function(j){if(F.id!==tk)return;var e=$('#news');if(!j.ok){e.innerHTML='<p class="warn">'+esc(j.why)+'</p>';return}
  e.innerHTML='<div class="qr-3">직전 보고서에 없던 내용</div>'+(j.news.length?j.news.map(function(n){return '<div class="qr-p"><span class="qr-t z">'+esc(n[0])+'</span>'+esc(n[2])+'<small>'+esc(n[1])+'</small></div>'}).join(''):'<p class="sub">'+(j.seen==null?'직전 보고서와 견주지 못했습니다.':'새로 적힌 문장 '+j.seen+'개 가운데 신사업·증설·신제품 같은 내용은 없습니다.')+'</p>');
  if(j.rate.length)$('#rate').innerHTML='<div class="qr-3">가동률</div><div class="scroll"><table><thead><tr><th>품목·공장</th><th>직전 보고서</th><th>이번</th><th>변화</th></tr></thead><tbody>'+j.rate.slice(0,14).map(function(r){return '<tr><td class="qr-n">'+esc(r[0])+'</td><td>'+(r[2]==null?'—':r[2].toFixed(1)+'%')+'</td><td>'+r[1].toFixed(1)+'%</td><td>'+sg(r[2]==null?null:r[1]-r[2],'%p')+'</td></tr>'}).join('')+'</tbody></table></div>'}).catch(function(){if(F.id===tk)$('#news').innerHTML='<p class="warn">불러오지 못했습니다. 잠시 뒤 다시 눌러 주십시오.</p>'})}
function tabs(){var o=[['say','한 줄 해석'],['num','경영 숫자'],['inv','재고·가동률'],['emp','직원 수'],['txt','새로 적힌 것'],['ind','업종별'],['all','신호 모아 보기']].filter(function(t){return F.mk==='KR'||t[0]!=='emp'&&t[0]!=='txt'});if(!o.some(function(t){return t[0]===F.t}))F.t='num';$('#tabs').innerHTML=o.map(function(t){return '<button type="button" data-t="'+t[0]+'"'+(F.t===t[0]?' class="on"':'')+'>'+t[1]+'</button>'}).join('')}
function draw(){tabs();ctl();cards();list()}
var AT=0;function take(j){D=j.r.map(function(r){var o={};j.k.forEach(function(k,i){o[k]=r[i]});return o})}
function fresh(){var mk=F.mk,q=SEQ;if(document.hidden||!AT)return;fetch('api/quarter_report?at='+mk).then(function(r){return r.json()}).then(function(j){if(!j.ok||j.at===AT||q!==SEQ)return;
 return fetch('api/quarter_report?m='+mk).then(function(r){return r.json()}).then(function(n){if(!n.ok||q!==SEQ)return;AT=n.at;take(n);cards();list()})}).catch(function(){})}
setInterval(fresh,60000);
function load(){var q=++SEQ,mk=F.mk;AT=0;$('#det').innerHTML='';F.id='';$('#tbl').innerHTML='<p class="sub">불러오는 중입니다.</p>';$('#sig').innerHTML='';$('#sum').innerHTML='';D=[];tabs();ctl();
 fetch('api/quarter_report?m='+mk).then(function(r){return r.json()}).then(function(j){if(q!==SEQ)return;if(!j.ok){$('#tbl').innerHTML='<p class="warn">'+esc(j.why)+'</p>';return}AT=j.at;take(j);draw();var h=decodeURIComponent((location.hash||'').slice(1));if(h&&q===1)open(h)}).catch(function(){if(q===SEQ)$('#tbl').innerHTML='<p class="warn">자료를 불러오지 못했습니다. 새로고침해 주십시오.</p>'})}
document.addEventListener('click',function(e){var b=e.target.closest('[data-xl],[data-th],[data-f],[data-k],[data-o],[data-t],[data-m],[data-x],[data-g],[data-i]');if(!b||e.target.closest('a'))return;var g=function(n){return b.getAttribute(n)};
 if(b.hasAttribute('data-xl')){excel(g('data-xl'));return}
 if(b.hasAttribute('data-f')){F[g('data-f')]=g('data-v');F.n=60;if(g('data-f')==='mk'){F.at=F.seg=F.cap=F.ind=F.per=F.sig=F.day=F.th='';load();return}}
 else if(b.hasAttribute('data-th')){F.th=String(F.th)===g('data-th')?'':g('data-th');F.n=60}
 else if(b.hasAttribute('data-k')){F.sig=F.sig===g('data-k')?'':g('data-k');F.n=60;if(F.t==='num'&&F.sig){F.t={pile:'inv',sold:'inv',raw:'inv',busy:'inv',idle:'inv',hire:'emp',cut:'emp','new':'txt',hollow:'say',paper:'say',speed:'say',slow:'say',lever:'say'}[F.sig]||'num'}if(b.hasAttribute('data-go')){draw();var y=$('#tabs');if(F.sig&&y.scrollIntoView)y.scrollIntoView({block:'start'});return}}
 else if(b.hasAttribute('data-o')){if(F.sort===g('data-o'))F.dir=-F.dir;else{F.sort=g('data-o');F.dir=-1}list();return}
 else if(b.hasAttribute('data-t')){F.t=g('data-t');F.n=60;F.sort={txt:'new',all:'sig'}[F.t]||'cap';F.dir=-1;tabs();list();return}
 else if(b.hasAttribute('data-m')){F.n+=120;list();return}
 else if(b.hasAttribute('data-x')){$('#det').innerHTML='';F.id='';list();return}
 else if(b.hasAttribute('data-g')){F.ind=g('data-g');F.t='num'}
 else{open(g('data-i'));return}
 draw()});
document.addEventListener('change',function(e){var k=e.target.getAttribute&&e.target.getAttribute('data-s');if(k){F[k]=e.target.value;F.n=60;draw()}});
$('#q').addEventListener('input',function(e){F.s=e.target.value;F.n=60;cards();list()});
load();
"""


def state() -> dict:
    """머리글에 쓰는 사실 — 마지막 수집과 나라별 회사 수. 네트워크 0."""
    out = {"at": "", "runs": [], "n": {}}
    if not qr.db_path().exists():
        return out
    try:
        with closing(sqlite3.connect(f"file:{qr.db_path()}?mode=ro", uri=True, timeout=10)) as con:
            out["at"] = qr.meta(con, "at")
            out["runs"] = [(k[4:], *v.split("|", 1)) for k, v in con.execute("SELECT k, v FROM kv WHERE k LIKE 'run:%'")]
            out["n"] = dict(con.execute("SELECT mk, count(*) FROM co WHERE e>='2026-08-16' GROUP BY mk"))
    except sqlite3.Error as exc:
        log.warning("quarter_report: 저장분을 못 읽었습니다: %s", exc)
    return out


def warnings(st: dict) -> list[str]:
    """보는 사람이 알아야 할 것만 — 멈춘 나라와 아직 채우는 중인 것."""
    out = []
    for name, _at, said in st["runs"]:
        if said.startswith("실패"):
            out.append(f"{name}: 지난 수집이 실패해 그 전 자료를 보여 줍니다.")
        elif "다음 실행이 잇습니다" in said or "오늘 몫을 다" in said or "호출이 많아" in said:
            out.append(f"{name}: 회사가 많아 며칠에 나눠 읽는 중입니다. 시가총액이 큰 회사부터 채웁니다." if name == "한국" else f"{name}: 나눠 받는 중입니다.")
    return out


def render(st: dict | None = None) -> str:
    st = st or state()
    n = st["n"]
    data = {"signs": {k: list(v) for k, v in qr.SIGNS.items()}, "lands": [[k, qr.LAND[k]] for k in qr.MKS], "themes": [n for n, _rx in qr.THEMES]}
    sub = "분기보고서가 나올 때마다 회사마다 무엇이 달라졌나 · " + (" · ".join(f"{qr.LAND[k]} {n[k]:,}곳" for k in qr.MKS if n.get(k)) or "첫 수집 전입니다")
    foot = "한국 DART·KRX · 미국 SEC · 중국 거래소 공시 집계(동방재부) · 일본·대만·홍콩·유럽 야후 · 한국은 DART 에 올라오면 몇 분 안에(2분마다 확인), 나머지 나라는 매일 20:40" + (f" · 마지막 {st['at'].replace('T', ' ')[:16]} KST" if st["at"] else "")
    return cp.shell("📑 분기실적분석", (
        f"<h1>📑 분기실적분석</h1><p class='sub'>{html.escape(sub)}</p>" + "".join(f"<p class='warn'>{html.escape(x)}</p>" for x in warnings(st)) + GUIDE
        + "<div id='ctl' class='qr-f'></div><div class='qr-f'><input id='q' type='search' placeholder='회사·업종·내용 찾기 (예: 삼성전기, 반도체, 로봇)' aria-label='회사·업종·내용 찾기'></div>"
        "<div id='sum'></div><div id='sig'></div><div id='det'></div><div id='tabs' class='tabs'></div><div class='card' id='tbl'></div>"
        f"<p class='note'>{html.escape(foot)}</p><script id='data' type='application/json'>{cp.blob(data)}</script><script>{JS}</script>"), CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())
