"""모든 화면의 표를 머리(열 이름)를 눌러 정렬한다(사용자 2027-01-01 "정렬안되는것들 모든 대시보드들 다 들어가서 정렬가능하게").

화면마다 넣지 않고 서버가 HTML 을 내보낼 때 스크립트 하나를 붙인다 — 저장된 옛 화면·즉석 화면·수출입 화면이 모두 한 곳을 지난다
(`bot.dashboard_server`). 이미 자기 정렬이 있는 표는 건드리지 않는다.
표가 다시 그려져도(시세 갱신·행 누르기) 같은 머리의 표를 찾아 고른 정렬을 되살린다. 세 번째 누르면 원래 순서다."""
from __future__ import annotations

# 글자를 값으로 — 노드에서 그대로 시험한다(tests/test_table_sort_20270101.py)
CORE = r"""
function tsVal(s){s=String(s==null?'':s).replace(/\s+/g,' ').trim();if(!s||/^([—–-]|N\/?A|없음|미공개|비공개)$/i.test(s))return null;
 if(/^최고/.test(s))return 100;if(/^최저/.test(s))return 0;var m;if(m=/^(상위|하위) ?([\d.]+)%/.exec(s))return m[1]==='상위'?100-m[2]:+m[2];
 if(/^흑자 ?전환/.test(s))return 1e17;if(/^적자 ?전환/.test(s))return -1e17;if(/^적자/.test(s))return -1e16;
 if(m=/^['’]?(\d{2,4})[-./년] ?(\d{1,2})(?:[-./월] ?(\d{1,2}))?/.exec(s))if(m[3]||/^\d{4}[-.\/]\d\d(\D|$)/.test(s)||/^\S{2,5}년/.test(s))return (+m[1]<100?2000+ +m[1]:+m[1])*1e4+m[2]*100+ +(m[3]||0);
 if(m=/^(\d{1,4}) ?\/ ?(\d{1,4}) ?(곳|개|종목|건|명|회)/.exec(s))return +m[2]?m[1]/m[2]:null;
 if(m=/^(\d{1,2})[\/월] ?(\d{1,2})/.exec(s))return m[1]*100+ +m[2];
 m=/^([^\d\p{L}]*)(?:(?:US|HK|NT|C|A)?\$|₩|€|£|¥|RMB|USD|KRW)? ?([-+−]?)(?=[\d.])/u.exec(s);if(!m)return NaN;
 var neg=/[-−▼▽]/.test(m[1]+m[2]),U={'조':1e12,'억':1e8,'만':1e4,'천':1e3,T:1e12,B:1e9,M:1e6,K:1e3},r=s.slice(m[0].length),v=0,n=0,x;
 while(x=/^ ?(\d[\d,]*\.?\d*|\.\d+) ?(조|억|만|천|[TBMK](?![A-Za-z]))?/.exec(r)){if(n&&!x[2]&&!/^ ?\d[\d,]* ?(원|주|달러|엔|위안)/.test(r))break;v+=parseFloat(x[1].replace(/,/g,''))*(U[x[2]]||1);n++;r=r.slice(x[0].length);if(!/[조억만]/.test(x[2]||''))break}
 return n?(neg?-v:v):NaN}
function tsCur(s){var m=/HK\$|NT\$|C\$|A\$|[$₩€£¥]|\d ?(원|달러|엔|위안|유로|홍콩달러|대만달러)/.exec(s);return m?(m[1]||m[0]):''}
// 한 열의 값들 → {t:'n'|'s', v:[…]} 또는 null(정렬할 뜻이 없는 열)
function tsKeys(a){var v=a.map(tsVal),k=v.filter(function(x){return x!==null}),ok=k.filter(function(x){return x===x}).length;if(!k.length)return null;
 if(ok<k.length*.6)return {t:'s',v:a.map(function(s,i){return v[i]===null?null:s.trim().replace(/^[^\p{L}\d]+/u,'')})};
 var f=a.filter(function(s,i){return v[i]===v[i]&&v[i]!==null}),p=f.filter(function(s){return /^[^\p{L}]*%/u.test(s)||/^[^\d]*[\d.,]+ ?%/.test(s)}).length;
 if(f.length>=4&&p>=f.length*.2&&p<=f.length*.8&&!f.some(function(s){return /[상하]위|최[고저]|전환|적자/.test(s)}))return null;
 var c={},cs=a.map(tsCur);cs.forEach(function(x){if(x)c[x]=1});return {t:'n',v:v.map(function(x){return x===x?x:null}),c:Object.keys(c).length>1?cs:null}}
function tsOrder(k,d){var ix=k.v.map(function(_,i){return i});return ix.sort(function(i,j){var x=k.v[i],y=k.v[j];if(x===null||y===null)return x===y?i-j:x===null?1:-1;
 if(k.c&&k.c[i]!==k.c[j])return k.c[i]<k.c[j]?-1:1;var r=k.t==='n'?x-y:x.localeCompare(y,'ko',{numeric:true});return r?r*d:i-j})}
"""

DOM = r"""
var S={};
function txt(c){if(c.hasAttribute('data-v'))return c.getAttribute('data-v');var q=c.cloneNode(true);q.querySelectorAll('small,script,style,svg,.ph,[hidden]').forEach(function(x){x.remove()});return q.textContent.trim()||c.textContent}
function head(t){if(t.tHead&&t.tHead.rows.length)return [].slice.call(t.tHead.rows);var r=t.rows[0];return r&&r.cells.length>1&&[].every.call(r.cells,function(c){return c.tagName==='TH'})?[r]:null}
function own(t,h){return !!t.closest('[data-ts-off]')||/sort/i.test(t.className)||h.some(function(r){return [].some.call(r.cells,function(c){return c.onclick||c.hasAttribute('onclick')||c.hasAttribute('data-k')||c.hasAttribute('data-sort')||/sort/i.test(c.className)||c.querySelector('button,input,select,a')||(!c.classList.contains('ts-h')&&getComputedStyle(c).cursor==='pointer')})})}
// 머리 칸이 가리키는 열 번호. 여러 열을 묶은 칸이면 -1
function col(h,th){var g=[],at=-1;h.forEach(function(r,i){g[i]=g[i]||[];var x=0;[].forEach.call(r.cells,function(c){while(g[i][x])x++;for(var a=0;a<c.rowSpan;a++)for(var b=0;b<c.colSpan;b++){g[i+a]=g[i+a]||[];g[i+a][x+b]=c}if(c===th&&c.colSpan===1&&(i+c.rowSpan>=h.length))at=x;x+=c.colSpan})});return at}
function cell(r,k){var x=0,i,c;for(i=0;i<r.cells.length;i++){c=r.cells[i];if(k<x+c.colSpan)return c;x+=c.colSpan}return null}
function sig(t,h){return h.map(function(r){return [].map.call(r.cells,function(c){return c.textContent.replace(/[▲▼↕\s\d]/g,'')}).join('|')}).join('/')}
function find(key){var p=key.split('#'),i=+p.pop(),k=p.join('#');return [].filter.call(document.querySelectorAll('table'),function(t){var h=head(t);return h&&sig(t,h)===k})[i]||null}
function key(t,h){var k=sig(t,h),i=0;[].some.call(document.querySelectorAll('table'),function(x){if(x===t)return true;var y=head(x);if(y&&sig(x,y)===k)i++;return false});return k+'#'+i}
// 몸통 줄을 [회사 줄 + 딸린 줄] 묶음으로. 갈래 제목 줄은 정렬하는 동안 감춘다
function packs(b,h){var P=[],T=[],rows=[].filter.call(b.rows,function(r){return h.indexOf(r)<0}),bad=false;rows.forEach(function(r,i){if(r.__ts==null)bad=true});if(bad)rows.forEach(function(r,i){r.__ts=i});
 rows.slice().sort(function(a,c){return a.__ts-c.__ts}).forEach(function(r){var c=r.cells,one=c.length===1&&c[0].colSpan>1;if([].some.call(c,function(x){return x.rowSpan>1}))P.bad=1;
  if(one){var kid=P.length&&(r.__tsk||r.hidden||(!r.__tsh&&getComputedStyle(r).display==='none')||/det|child|exp|memo|panel|more/i.test(r.className)||c[0].querySelector('table,svg,p,div'));if(kid){r.__tsk=1;P[P.length-1].push(r)}else T.push([r,P.length])}
  else if(c.length)P.push([r])});return {p:P,t:T}}
function total(p,i,l){return (i===0||i===l-1)&&/^(합계|총계|소계|계|총합|전체 합|평균|total)/i.test((p[0].cells[0].textContent||'').trim())}
function able(t,h,k){if(k<0)return null;var out=[],any=false;[].forEach.call(t.tBodies.length?t.tBodies:[t],function(b){var q=packs(b,h),m=q.p.filter(function(p,i){return !total(p,i,q.p.length)});if(q.p.bad)any='bad';var v=tsKeys(m.map(function(p){var c=cell(p[0],k);return c?txt(c):''}));if(m.length>1&&v&&any!=='bad')any=true;out.push([b,q,m,v])});return any===true?out:null}
function apply(t,h,k,d){var a=able(t,h,k);if(!a)return false;a.forEach(function(x){var b=x[0],q=x[1],m=x[2],f=document.createDocumentFragment(),foot=q.p.filter(function(p){return m.indexOf(p)<0}),put=function(r){f.appendChild(r)};
  if(!d||!x[3]){var all=[].concat.apply([],q.p).concat(q.t.map(function(y){return y[0]})).sort(function(p,s){return p.__ts-s.__ts});all.forEach(put);q.t.forEach(function(y){if(y[0].__tsh){y[0].__tsh=0;y[0].style.display=''}})}
  else{foot.filter(function(p){return p===q.p[0]}).forEach(function(p){p.forEach(put)});tsOrder(x[3],d).forEach(function(i){m[i].forEach(put)});foot.filter(function(p){return p!==q.p[0]}).forEach(function(p){p.forEach(put)});
   q.t.forEach(function(y){put(y[0]);if(y[1]<q.p.length&&!y[0].__tsh){y[0].__tsh=1;y[0].style.display='none'}})}
  b.appendChild(f)});
 h.forEach(function(r){[].forEach.call(r.cells,function(c){c.removeAttribute('aria-sort')})});return true}
function mark(h,k,d){h.forEach(function(r){[].forEach.call(r.cells,function(c){if(d&&col(h,c)===k){c.classList.add('ts-h');c.setAttribute('aria-sort',d>0?'ascending':'descending')}})})}
function more(t){var b=t.closest('.card')||t.parentNode.parentNode;return b&&[].filter.call(b.querySelectorAll('button'),function(x){return /^더 ?보기/.test(x.textContent.trim())&&(t.compareDocumentPosition(x)&4)})[0]}
document.addEventListener('mouseover',function(e){var th=e.target.closest&&e.target.closest('th');if(!th||th.__tso)return;th.__tso=1;var t=th.closest('table'),h=t&&head(t);if(!h||h.indexOf(th.parentNode)<0||own(t,h)||!able(t,h,col(h,th)))return;th.classList.add('ts-h');if(!th.title)th.title='누르면 이 열로 정렬합니다(다시 누르면 반대로, 한 번 더 누르면 원래 순서)'});
document.addEventListener('click',function(e){var th=e.target.closest&&e.target.closest('th');if(!th||e.defaultPrevented||e.target.closest('a,button,input,select,summary'))return;var t=th.closest('table'),h=t&&head(t);if(!h||h.indexOf(th.parentNode)<0||own(t,h))return;var k=col(h,th),a=able(t,h,k);if(!a)return;
 var id=key(t,h),o=S[id],first=(a.filter(function(x){return x[3]})[0][3].t==='n')?-1:1,d=!o||o[0]!==k?first:o[1]===first?-first:0;
 if(d){var b,g=0;while((b=more(t))&&g++<60){var n0=t.rows.length;b.click();t=find(id);if(!t)return;h=head(t);if(t.rows.length<=n0)break}S[id]=[k,d]}else delete S[id];
 if(apply(t,h,k,d)){mark(h,k,d);t.__tsn=S[id]?k+':'+d+':'+t.rows.length:''}});
function again(){for(var id in S){var t=find(id);if(!t)continue;var h=head(t),o=S[id],w=o[0]+':'+o[1]+':'+t.rows.length,fresh=[].some.call(t.rows,function(r){return h.indexOf(r)<0&&r.__ts==null});if(!fresh&&t.__tsn===w)continue;if(apply(t,h,o[0],o[1])){mark(h,o[0],o[1]);t.__tsn=w}}}
function start(){new MutationObserver(function(){for(var i in S){again();break}}).observe(document.body,{childList:true,subtree:true})}
if(document.body)start();else document.addEventListener('DOMContentLoaded',start);
"""

TAG = ("<style>th.ts-h{cursor:pointer}th[aria-sort].ts-h::after{content:' ▼';font-size:.8em;color:var(--accent,#7c84e8)}th[aria-sort=ascending].ts-h::after{content:' ▲'}</style>"
       "<script>(function(){if(window.__tsort)return;window.__tsort=1;" + CORE + DOM + "})();</script>")
_B = TAG.encode("utf-8")


def inject(body: bytes) -> bytes:
    """온전한 HTML 문서에만 붙인다 — 조각(탭 안에 끼우는 HTML)은 그 문서가 이미 갖고 있다."""
    if b"<html" not in body[:3000].lower() or b"window.__tsort" in body:
        return body
    i = body.rfind(b"</body>")
    return body + _B if i < 0 else body[:i] + _B + body[i:]
