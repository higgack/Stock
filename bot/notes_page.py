"""🗒️ 내 노트 화면 `notes.html`, 종목 화면의 '기록' 탭과 일곱 걸음 줄, 홈의 '오늘 챙길 것'. 자료는 `bot.notes`·`bot.ticker_flow`(요청할 때 읽는다)."""
from __future__ import annotations

import json

from bot import chain_page as cp
from bot import notes

PAGE = "notes.html"

NOTE_CSS = """
.nt{--nt-up:#c4161c;--nt-dn:#0a58d8;font-size:13.5px;line-height:1.55}
body.dark .nt,:root[data-theme="dark"] .nt{--nt-up:#ef6b6f;--nt-dn:#6ea6fb}
.nt-u{color:var(--nt-up)}
.nt-d{color:var(--nt-dn)}
.nt-dim{opacity:.74;font-size:12px}
.nt-ed{border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin:0 0 12px}
.nt-ed textarea{display:block;width:100%;box-sizing:border-box;min-height:84px;resize:vertical;border:0;outline:0;background:none;color:inherit;font:inherit;font-size:14px;line-height:1.6;padding:6px 0}
.nt-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.nt-row input{border:1px solid var(--border);border-radius:8px;background:none;color:inherit;font:inherit;font-size:13px;padding:5px 9px}
.nt-k{border:1px solid var(--border);border-radius:999px;background:none;color:inherit;font:inherit;font-size:12.5px;padding:4px 11px;cursor:pointer}
.nt-k.nt-on{border-color:var(--accent);color:var(--accent);font-weight:650}
.nt-b{border:0;background:none;color:var(--accent);font:inherit;font-size:13px;cursor:pointer;padding:4px 6px}
.nt-go{border:1px solid var(--accent);border-radius:8px;background:none;color:var(--accent);font:inherit;font-size:13px;font-weight:650;cursor:pointer;padding:5px 16px;margin-left:auto}
.nt-c{border:1px solid var(--border);border-radius:10px;padding:10px 12px;margin:0 0 8px}
.nt-c.nt-off{opacity:.62}
.nt-hd{display:flex;gap:4px 10px;flex-wrap:wrap;align-items:baseline;font-size:12.5px}
.nt-hd b{font-size:14px}
.nt-hd a{color:inherit;text-decoration:none}
.nt-tag{border:1px solid var(--border);border-radius:5px;padding:0 6px;font-size:11.5px;white-space:nowrap}
.nt-fix{border-color:var(--nt-up);color:var(--nt-up)}
.nt-x{white-space:pre-line;overflow-wrap:anywhere;margin:6px 0 4px;font-size:14px}
.nt-x a,.nt-x button{color:var(--accent);text-decoration:none;border:0;background:none;font:inherit;padding:0;cursor:pointer}
.nt-doc{padding:7px 0;border-bottom:1px solid rgba(128,136,150,.28)}
.nt-doc a{color:var(--accent);text-decoration:none}
"""

NOTE_JS = r"""
(function(){if(window.ntApp)return;var K=/*KINDS*/,TAGS={due:'기한',new:'발표 뒤 안 고침',alone:'외딴 노트'};
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function ls(k,v){try{if(v===undefined)return localStorage.getItem(k)||'';if(v)localStorage.setItem(k,v);else localStorage.removeItem(k)}catch(e){}return ''}
 function pc(v){var x=+v.toFixed(1);return '<span class="'+(x>0?'nt-u':x<0?'nt-d':'')+'">'+(x>0?'+':'')+x.toFixed(1)+'%</span>'}
 function mo(v,c){return (c==='USD'?'$':'')+v.toLocaleString('en-US',{maximumFractionDigits:v>=1000?0:2})+(c==='KRW'?'원':c&&c!=='USD'?' '+esc(c):'')}
 function body(n,base){var L={};(n.ln||[]).forEach(function(x){L[x[2]]=x});
  return esc(n.body).replace(/\[\[([^\[\]\n]{1,40})\]\]|(https?:\/\/[^\s<]+)|(^|[^\w&\/#;])#([0-9A-Za-z가-힣_][\w가-힣·.\-]{0,29})/g,function(m,c,u,p,t){
   if(u)return '<a href="'+u+'" target="_blank" rel="noopener noreferrer">'+u.slice(0,60)+(u.length>60?'…':'')+'</a>';
   if(c){var x=(n.ln||[]).filter(function(y){return esc(y[2])===c.trim()})[0];return x&&x[0]==='co'?'<a href="'+base+'lookup/'+encodeURIComponent(x[1])+'#notes">'+c+'</a>':'<button type="button" data-nt="tag" data-v="'+c.trim().toLowerCase()+'">'+c+'</button>'}
   if(/^\d+$/.test(t))return m;return p+'<button type="button" data-nt="tag" data-v="'+t.toLowerCase()+'">#'+t+'</button>'})}
 window.ntEsc=esc;
 /* 한 곳에 붙이는 노트 앱 — o={base,tk,name(회사 이름 보이기),onlist(목록이 바뀔 때),pick(태그 누를 때)} */
 window.ntApp=function(el,o){var N=[],C=[],F=null,E={id:'',kind:'think',due:'',tk:o.tk||''},DK='nt:'+(o.tk||'all'),msg='',last='',docs='',show=20,me=this;
  function ed(){return '<div class="nt-ed"><div class="nt-row">'+(o.tk||E.id?'':'<input data-nt="tk" size="16" placeholder="회사(비워도 됨)" aria-label="회사" value="'+esc(E.tk)+'">')+Object.keys(K).map(function(k){return '<button type="button" class="nt-k'+(E.kind===k?' nt-on':'')+'" data-nt="kind" data-v="'+k+'" aria-pressed="'+(E.kind===k)+'">'+K[k]+'</button>'}).join('')+(E.kind==='check'?'<label class="nt-dim">기한 <input type="date" data-nt="due" value="'+esc(E.due)+'"></label>':'')+'</div>'
    +'<textarea data-nt="body" aria-label="노트 내용" placeholder="'+(E.kind==='check'?'다음 발표에서 무엇을 확인할까':E.kind==='review'?'무엇이 맞았고 무엇이 틀렸나':'왜 보고 있나, 무엇이 바뀌면 생각을 바꿀까')+'"></textarea>'
    +'<div class="nt-row"><span class="nt-dim">[[회사]] 와 #주제 는 서로 이어집니다</span><span class="nt-dim" data-ntm role="status">'+esc(msg)+'</span>'+(E.id?'<button type="button" class="nt-b" data-nt="cancel" style="margin-left:auto">그만두기</button><button type="button" class="nt-go" style="margin-left:0" data-nt="save">고침</button>':'<button type="button" class="nt-go" data-nt="save">저장</button>')+'</div></div>'}
  function card(n){return '<div class="nt-c'+(n.done?' nt-off':'')+'"><div class="nt-hd">'+(n.tk&&(o.name||n.tk!==o.tk)?'<b><a href="'+o.base+'lookup/'+encodeURIComponent(n.tk)+'#notes">'+esc(n.name||n.tk)+'</a></b>':'')+'<span class="nt-tag">'+K[n.kind]+(n.done?' · 확인함':'')+'</span>'+(n.due?'<span>'+esc(n.due.slice(5).replace('-','/'))+'까지</span>':'')+(n.fix||[]).map(function(f){return '<span class="nt-tag'+(f==='alone'?'':' nt-fix')+'">'+TAGS[f]+(f==='new'&&n.rep?' '+esc(n.rep.slice(5).replace('-','/')):'')+'</span>'}).join('')
    +'<span class="nt-dim">'+esc(n.at.slice(0,10))+(n.up.slice(0,10)!==n.at.slice(0,10)?' 씀 · '+esc(n.up.slice(5,10).replace('-','/'))+' 고침':'')+'</span>'+(n.price?'<span class="nt-dim">그때 '+mo(n.price,n.cur)+(n.chg!=null?' → 지금까지 '+pc(n.chg):'')+'</span>':'')+'</div><div class="nt-x">'+body(n,o.base)+'</div><div class="nt-row">'
    +(n.kind==='check'?'<button type="button" class="nt-b" data-nt="done" data-id="'+n.id+'">'+(n.done?'다시 열기':'확인함')+'</button>':'')+'<button type="button" class="nt-b" data-nt="edit" data-id="'+n.id+'">고치기</button><button type="button" class="nt-b" data-nt="gone" data-id="'+n.id+'">지우기</button></div></div>'}
  function memo(c){return '<div class="nt-c"><div class="nt-hd">'+(o.name?'<b><a href="'+o.base+'lookup/'+encodeURIComponent(c.tk)+'#notes">'+esc(c.tk)+'</a></b>':'')+'<span class="nt-tag">'+esc(c.where)+'</span><span class="nt-dim">'+esc(c.up.slice(0,10))+'</span></div><div class="nt-x">'+esc(c.body)+'</div></div>'}
  function draw(keep){var t=el.querySelector('textarea'),had=t&&document.activeElement===t,pos=t?t.selectionStart:0,v=keep===undefined?(t?t.value:ls(DK)):keep,L=F?N.filter(F):N,M=F?C.filter(function(c){return F(c)}):C;
   el.innerHTML=ed()+(last?'<p class="nt-dim">노트를 지웠습니다. <button type="button" class="nt-b" data-nt="undo">되돌리기</button></p>':'')+(L.length||M.length?L.slice(0,show).map(card).join('')+(L.length>show?'<button type="button" class="nt-b" data-nt="more">더 보기 ('+show+'/'+L.length+')</button>':'')+M.map(memo).join(''):'<p class="nt-dim">'+(N.length?'조건에 맞는 노트가 없습니다.':'아직 적은 노트가 없습니다. 적을 때의 주가가 함께 남아 나중에 견줄 수 있습니다.')+'</p>')
    +(o.tk?'<div style="margin-top:14px">'+(docs||'<button type="button" class="nt-b" data-nt="docs">내 자료(RAG·텔레그램·블로그)에서 이 회사 글 찾기</button>')+'</div>':'');
   t=el.querySelector('textarea');t.value=v;if(had){t.focus();try{t.setSelectionRange(pos,pos)}catch(e){}}}
  function say(s){msg=s;var x=el.querySelector('[data-ntm]');if(x)x.textContent=s}
  function post(b,f){fetch(o.base+'api/note_do',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(function(r){return r.json()}).then(function(j){if(!j.ok){say(j.error||'저장하지 못했습니다');return}f(j);load()}).catch(function(){say('서버가 답하지 않았습니다. 적은 글은 이 화면에 남아 있습니다.')})}
  function load(){fetch(o.base+'api/notes'+(o.tk?'?ticker='+encodeURIComponent(o.tk):''),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(!j.ok)throw 0;N=j.notes;C=j.cards;draw();if(o.onlist)o.onlist(j)}).catch(function(){draw();say('노트를 불러오지 못했습니다. 화면을 새로 열어 주십시오.')})}
  function by(id){return N.filter(function(n){return n.id===id})[0]}
  el.addEventListener('input',function(e){var k=e.target.getAttribute('data-nt');if(k==='body'){if(!E.id)ls(DK,e.target.value)}else if(k==='due')E.due=e.target.value;else if(k==='tk')E.tk=e.target.value});
  el.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-nt]');if(!b||b.tagName!=='BUTTON')return;var k=b.getAttribute('data-nt'),id=b.getAttribute('data-id'),n=id&&by(id),t=el.querySelector('textarea');
   if(k==='kind'){E.kind=b.getAttribute('data-v');draw()}else if(k==='more'){show+=50;draw()}else if(k==='tag'){if(o.pick)o.pick(b.getAttribute('data-v'));else location.href=o.base+'notes.html#tag='+encodeURIComponent(b.getAttribute('data-v'))}
   else if(k==='edit'){E={id:n.id,kind:n.kind,due:n.due||'',tk:n.tk};msg='';draw(n.body);el.querySelector('textarea').focus();el.scrollIntoView({block:'nearest'})}
   else if(k==='cancel'){E={id:'',kind:'think',due:'',tk:o.tk||''};msg='';draw(ls(DK))}
   else if(k==='save'){if(!t.value.trim()){say('적은 내용이 없습니다');return}b.disabled=true;setTimeout(function(){b.disabled=false},4000);say('저장하는 중…');var was=E.id;post({do:'save',id:E.id,tk:E.tk,kind:E.kind,due:E.due,body:t.value},function(){if(!was)ls(DK,'');E={id:'',kind:'think',due:'',tk:o.tk||''};msg='저장했습니다';last='';draw(was?ls(DK):'')})}
   else if(k==='done')post({do:'done',id:id,on:!n.done},function(){});else if(k==='gone')post({do:'gone',id:id,on:true},function(){last=id});else if(k==='undo'){var u=last;post({do:'gone',id:u,on:false},function(){last=''})}
   else if(k==='docs'){docs='<p class="nt-dim">찾는 중… (몇 초 걸립니다)</p>';draw();fetch(o.base+'api/note_docs?ticker='+encodeURIComponent(o.tk)).then(function(r){return r.json()}).then(function(j){me.R=j.rows||[];docs=j.ok?'<b>내 자료</b> <span class="nt-dim">최근 90일 '+j.n+'건'+(j.n>me.R.length?' 중 '+me.R.length+'건':'')+' · 찾은 이름 '+esc(j.names.join(', '))+(j.why.length?' · 못 읽은 곳: '+esc(j.why.join(', ')):'')+'</span>'+me.R.map(function(r,i){return '<div class="nt-doc">'+(/^https?:/.test(r.u)?'<a href="'+esc(r.u)+'" target="_blank" rel="noopener noreferrer">'+esc(r.t)+'</a>':esc(r.t))+' <span class="nt-dim">'+esc(r.d)+' · '+esc(r.src===r.who?r.src:r.src+' '+r.who)+'</span> <button type="button" class="nt-b" data-nt="cite" data-id="'+i+'">노트에 넣기</button></div>'}).join(''):'<p class="nt-dim">'+esc(j.error||'찾지 못했습니다')+'</p>';draw()}).catch(function(){docs='';draw();say('내 자료를 찾지 못했습니다')})}
   else if(k==='cite'){var r=me.R[+id];t.value+=(t.value&&!/\n$/.test(t.value)?'\n':'')+r.t+' ('+r.d+')'+(r.u?' '+r.u:'')+'\n';if(!E.id)ls(DK,t.value);t.focus()}});
  this.filter=function(f){F=f;show=20;draw()};draw(ls(DK));load()}})();
"""

STRIP_CSS = """
.fl{display:flex;gap:6px;overflow-x:auto;margin:0 0 12px;padding-bottom:4px;scrollbar-width:thin}
.fl-s{flex:1 0 106px;display:flex;flex-direction:column;justify-content:flex-start;text-align:left;border:1px solid var(--border);border-radius:10px;background:var(--card);color:inherit;font:inherit;font-size:12px;line-height:1.4;padding:7px 9px;text-decoration:none;cursor:pointer}
.fl-s:hover{border-color:var(--accent)}
.fl-s b{display:block;font-size:12px;font-weight:600;color:var(--accent)}
.fl-s span{overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.fl-m{display:flex;gap:6px 14px;flex-wrap:wrap;font-size:12.5px;margin:-4px 0 12px}
.fl-m a{color:var(--accent);text-decoration:none}
"""

STRIP_JS = r"""
(function(){var b=document.getElementById('si-fl');if(!b)return;var W=window.__fl=window.__fl||{};
 function tkr(){return typeof NOAH_TICKER!=='undefined'?NOAH_TICKER:''}
 function base(){return typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../'}
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function tab(p){var t=document.querySelector('.si-tab[data-pane="'+p+'"]');if(t){t.click();t.scrollIntoView({block:'nearest',inline:'center'})}}
 function draw(){var e=document.getElementById('si-fl');if(!e||!W.d)return;e.innerHTML='<div class="fl">'+W.d.map(function(s){var x='<b>'+esc(s.n)+'</b><span'+(s.c==='up'?' style="color:var(--fl-u)"':s.c==='down'?' style="color:var(--fl-d)"':'')+'>'+esc(s.t||'자료 없음')+'</span>';
   return s.u?'<a class="fl-s" href="'+base()+esc(s.u)+'">'+x+'</a>':'<button type="button" class="fl-s" data-fl="'+esc(s.pane||s.k)+'">'+x+'</button>'}).join('')+'</div>'+(W.o?'<div class="fl-m">'+(W.d.filter(function(s){return s.k==='flow'})[0].bs.map(function(x){return '<a href="'+base()+esc(x.u)+'">'+esc(x.n)+' · '+esc(x.t)+'</a>'}).join('')||'<span>이 회사가 실린 업황 화면이 없습니다.</span>')+'</div>':'')}
 function back(n){var a=document.querySelector('.si-tab.active');if(!W.last||(a&&a.getAttribute('data-pane')===W.last))return;var t=document.querySelector('.si-tab[data-pane="'+W.last+'"]');if(t)t.click();if(n)setTimeout(function(){back(n-1)},150)}
 if(!W.on){W.on=1;document.addEventListener('click',function(e){var k=e.target.closest&&e.target.closest('.si-tab[data-pane]');if(k)W.last=k.getAttribute('data-pane');var x=e.target.closest&&e.target.closest('[data-fl]');if(!x)return;var p=x.getAttribute('data-fl');if(p==='flow'){W.o=!W.o;draw()}else tab(p)});
  setTimeout(function(){var h={earnings:1,longfin:1,notes:1}[location.hash.slice(1)];if(h)tab('si-'+location.hash.slice(1))},120)}else setTimeout(function(){back(12)},30); /* 상세가 다시 들어오면 보던 탭으로 */
 /* 종목 주소는 이 스크립트보다 늦게 실린다 */
 function get(n){if(W.d||W.busy)return;if(!tkr()){if(n)setTimeout(function(){get(n-1)},150);return}W.busy=1;fetch(base()+'api/ticker_flow?ticker='+encodeURIComponent(tkr()),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){W.busy=0;if(j.ok){W.d=j.steps;draw()}}).catch(function(){W.busy=0})}
 if(W.d)draw();else get(20)})();
"""

PANE_JS = r"""
(function(){var on=false;function load(){var b=document.getElementById('si-nt');if(!b||b.__nt)return;if(window.__ntEl){b.parentNode.replaceChild(window.__ntEl,b);return} /* 쓰던 글을 그대로 */ if(typeof NOAH_TICKER==='undefined'||!NOAH_TICKER)return;b.__nt=1;window.__ntEl=b;new ntApp(b,{base:typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../',tk:NOAH_TICKER})}
 if(!window.__ntWired){window.__ntWired=1;document.addEventListener('click',function(e){if(e.target.closest&&e.target.closest('.si-tab[data-pane="si-notes"]'))setTimeout(window.__ntLoad,30)})}
 window.__ntLoad=load;var p=document.getElementById('si-notes');if(p&&(window.__ntEl||p.classList.contains('active')))load()})();
"""


def _note_js() -> str:
    return NOTE_JS.replace("/*KINDS*/", json.dumps(notes.KINDS, ensure_ascii=False))


def strip() -> str:
    """종목 화면 탭 위의 일곱 걸음."""
    return ("<style>" + STRIP_CSS + "#si-fl{--fl-u:#26a69a;--fl-d:#e2574c}</style><div id=\"si-fl\"></div><script>" + STRIP_JS + "</script>")


def pane() -> str:
    """종목 화면 '기록' 탭."""
    return ("<div class=\"si-pane\" id=\"si-notes\"><style>" + NOTE_CSS + "</style><div class=\"si-section\"><div class=\"si-section-title\">기록 — 이 회사에 적은 노트</div>"
            "<div id=\"si-nt\" class=\"nt\">탭을 열면 불러옵니다…</div></div><script>" + _note_js() + PANE_JS + "</script></div>")


# ── 홈 ───────────────────────────────────────────────────────────────
HOME_CSS = """
#myday{border:1px solid var(--border);border-radius:12px;background:var(--card);margin:0 0 16px;padding:0 14px}
#myday summary{cursor:pointer;padding:11px 0;font-size:14px;font-weight:650}
#myday summary small{font-weight:400;font-size:12px;color:var(--muted);margin-left:8px}
.md-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:4px 22px;padding:0 0 12px}
.md-c h3{font-size:12.5px;font-weight:600;color:var(--muted);margin:4px 0 2px}
.md-c a{display:block;padding:5px 0;font-size:13px;line-height:1.45;color:var(--text);text-decoration:none}
.md-c a b{font-weight:600}
.md-c a:hover b{color:var(--accent)}
.md-c span{display:block;font-size:12px;color:var(--muted)}
.md-c small{display:block;font-size:12px;line-height:1.5;color:var(--muted)}
.md-c .md-u{color:var(--pos)}
.md-c .md-dn{color:var(--neg)}
.md-w{margin:0;padding:0 0 9px;font-size:12px;line-height:1.55;color:var(--muted)}
.md-l{padding:0 0 11px;font-size:12.5px}
.md-l a{color:var(--accent);text-decoration:none;margin-right:14px}
"""

HOME_JS = r"""
(function(){var b=document.getElementById('md-b'),s=document.getElementById('md-s');if(!b)return;var G=[['soon','곧 발표'],['said','나온 발표'],['goal','목표가 변화'],['call','새 컨콜'],['note','손볼 노트']];
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function link(x){return x.h&&x.h.charAt(0)!=='#'?x.h:'lookup/'+encodeURIComponent(x.tk)+(x.h||'')}
 function load(){fetch('api/my_day',{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){if(!j.ok)throw 0;var n=0;var h=G.map(function(g){var L=j[g[0]];n+=L.length+(j.more[g[0]]||0);return L.length?'<div class="md-c"><h3>'+g[1]+'</h3>'+L.map(function(x){return '<a href="'+esc(link(x))+'"><b>'+esc(x.name)+'</b><span'+(x.c==='up'?' class="md-u"':x.c==='down'?' class="md-dn"':'')+'>'+esc(x.t)+'</span>'+(x.s||[]).map(function(t){return '<small>'+esc(t)+'</small>'}).join('')+'</a>'}).join('')+(j.more[g[0]]?'<span>외 '+j.more[g[0]]+'건</span>':'')+'</div>':''}).join('');
   s.textContent=(n?n+'건':'없음')+' · 관심·보유 종목 기준'+(j.bad.length?' · 못 읽은 것: '+j.bad.join(', '):'');b.innerHTML=h||'<p class="md-l">관심·보유 종목에 새로 챙길 일이 없습니다.</p>'}).catch(function(){s.textContent='불러오지 못했습니다'})}
 load();setInterval(function(){if(!document.hidden)load()},600000)})();
"""


def home() -> str:
    """홈 검색창 아래의 '오늘 챙길 것'."""
    return ("<style>" + HOME_CSS + "</style><details id=\"myday\"><summary>☀️ 오늘 챙길 것<small id=\"md-s\">불러오는 중…</small></summary><div id=\"md-b\" class=\"md-g\"></div>"
            "<p class=\"md-w\">관심·보유 종목만 봅니다. 곧 발표 = 이레 안 · 나온 발표·목표가 변화·새 컨콜 = 최근 나흘 · 손볼 노트 = 기한이 사흘 안이거나 지난 것, 적은 뒤 새 실적이 나온 것. "
            "자료는 발표 결과 07:20·18:40, 목표가 07:40·12:10·18:50, 컨콜 14:20에 받고 이 칸은 열어 두면 10분마다 다시 읽습니다.</p>"
            "<div class=\"md-l\"><a href=\"notes.html\">🗒️ 내 노트</a><a href=\"earnings_results.html\">📊 발표 결과</a><a href=\"targets.html\">🎯 증권사 목표가</a><a href=\"compare.html\">⚖️ 종목 비교</a></div></details><script>" + HOME_JS + "</script>")


# ── 노트 화면 ─────────────────────────────────────────────────────────
CSS = """
.ctl{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.ctl input[type=search]{flex:1 1 180px;min-width:0;border:1px solid var(--border);border-radius:8px;background:var(--card);color:inherit;font:inherit;font-size:13px;padding:7px 11px}
.two{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:16px;align-items:start}
.mp{width:100%;height:auto;display:block}
.mp line{stroke:var(--border);stroke-width:1.4}
.mp circle{fill:var(--accent);cursor:pointer}
.mp .t circle{fill:var(--hot)}
.mp text{font-size:12px;fill:var(--text);text-anchor:middle;pointer-events:none}
.mp .on circle{stroke:var(--strong);stroke-width:2.5}
.nt-c,.nt-ed{background:var(--card)}
@media(max-width:900px){.two{grid-template-columns:1fr}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li><b>적기</b>: 회사를 넣고 생각·확인할 것·발표 복기 중 하나를 골라 씁니다. 종목 화면의 '기록' 탭에서 적은 것도 여기 모입니다. 적을 때의 주가가 함께 남습니다.</li>
<li><b>잇기</b>: 글 속에 <b>[[SK하이닉스]]</b>처럼 쓰면 그 회사와, <b>#HBM</b>처럼 쓰면 그 주제와 이어집니다. 이어진 회사의 '기록' 탭에도 그 노트가 보입니다.</li>
<li><b>손볼 노트</b>: '기한'은 확인할 날이 사흘 안이거나 지난 것, '발표 뒤 안 고침'은 마지막으로 적은 뒤에 그 회사가 새 실적을 낸 것, '외딴 노트'는 어디에도 이어지지 않은 것입니다.</li>
<li><b>연결 지도</b>의 큰 점일수록 이어진 노트가 많습니다. 파란 점은 회사, 노란 점은 주제이고, 누르면 그 노트만 봅니다.</li>
<li>'지금까지'의 등락은 마지막 종가와 견준 것입니다. 주식 분할이 있으면 맞지 않을 수 있습니다.</li>
<li>노트는 이 서버에만 저장되고 하루에 한 번 사본을 남깁니다. 지운 노트는 30일 동안 되돌릴 수 있습니다.</li></ul></details>"""

JS = r"""
(function(){var $=function(i){return document.getElementById(i)},esc=ntEsc,D={notes:[],cards:[],trash:[]},S={f:'all',q:'',n:''};
 function txt(n){return ((n.name||'')+' '+(n.tk||'')+' '+n.body+' '+(n.ln||[]).map(function(x){return x[2]+' '+x[1]}).join(' ')).toLowerCase()}
 function ok(n){var q=S.q.trim().toLowerCase();if(q&&!q.split(/\s+/).every(function(w){return txt(n).indexOf(w)>=0}))return false;
  if(S.n){var a=S.n.split(':'),v=a.slice(1).join(':');if(!((a[0]==='co'&&n.tk===v)||(n.ln||[]).some(function(x){return x[0]===a[0]&&x[1]===v})))return false}
  return S.f==='all'||(S.f==='fix'?(n.fix||[]).some(function(x){return x!=='alone'}):S.f==='alone'?(n.fix||[]).indexOf('alone')>=0:n.kind===S.f)}
 function seg(){var c=function(f){var o=S.f,x;S.f=f;x=D.notes.filter(ok).length;S.f=o;return x};$('seg').innerHTML='<span class="seg">'+[['all','전체'],['fix','손볼 노트'],['think','생각'],['check','확인할 것'],['review','발표 복기'],['alone','외딴 노트']].map(function(x){return '<button type="button" data-f="'+x[0]+'" aria-pressed="'+(S.f===x[0])+'"'+(S.f===x[0]?' class="on"':'')+'>'+x[1]+' '+c(x[0])+'</button>'}).join('')+'</span>'+(S.n?' <button type="button" class="link" data-n="">'+esc(label(S.n))+' 만 보는 중 ×</button>':'')}
 var NM={};function label(k){return NM[k]||k.slice(k.indexOf(':')+1)}
 function graph(){var V={},E={};NM={};function node(k,l){if(!V[k]){V[k]={k:k,n:0,d:{}};NM[k]=l}return V[k]}
  D.notes.forEach(function(n){var P=[];if(n.tk){P.push('co:'+n.tk);node('co:'+n.tk,n.name||n.tk).n++;if(n.name)NM['co:'+n.tk]=n.name}(n.ln||[]).forEach(function(x){var k=x[0]+':'+x[1];node(k,x[0]==='tag'?'#'+x[2]:x[2]).n++;P.push(k)});
   for(var i=0;i<P.length;i++)for(var j=i+1;j<P.length;j++)if(P[i]!==P[j]&&(n.tk?i===0:1)){var k=[P[i],P[j]].sort().join('|');E[k]=(E[k]||0)+1;V[P[i]].d[P[j]]=V[P[j]].d[P[i]]=1}});
  var L=Object.keys(V).map(function(k){return V[k]}).filter(function(v){return Object.keys(v.d).length}).sort(function(a,b){return b.n-a.n}).slice(0,60),M={};L.forEach(function(v){M[v.k]=v});
  if(L.length<2){$('map').innerHTML='<p class="note">노트가 [[회사]]나 #주제로 이어지면 여기에 지도가 그려집니다.</p>';return}
  var W=520,H=Math.min(520,240+L.length*8);L.forEach(function(v,i){var a=i*2.399963,r=14*Math.sqrt(i+.5);v.x=W/2+r*Math.cos(a)*1.6;v.y=H/2+r*Math.sin(a)});
  var es=Object.keys(E).map(function(k){var a=k.split('|');return [M[a[0]],M[a[1]],E[k]]}).filter(function(e){return e[0]&&e[1]}),i,j,s;
  for(s=0;s<260;s++){var c=1-s/260;for(i=0;i<L.length;i++)for(j=i+1;j<L.length;j++){var dx=L[i].x-L[j].x,dy=L[i].y-L[j].y,q=dx*dx+dy*dy||1,f=Math.min(5200/q,9)*c/Math.sqrt(q)*3;L[i].x+=dx*f;L[i].y+=dy*f;L[j].x-=dx*f;L[j].y-=dy*f}
   es.forEach(function(e){var dx=e[1].x-e[0].x,dy=e[1].y-e[0].y,d=Math.sqrt(dx*dx+dy*dy)||1,f=(d-92)*.05*c/d;e[0].x+=dx*f;e[0].y+=dy*f;e[1].x-=dx*f;e[1].y-=dy*f});
   L.forEach(function(v){v.x=Math.max(44,Math.min(W-44,v.x+(W/2-v.x)*.01*c));v.y=Math.max(20,Math.min(H-26,v.y+(H/2-v.y)*.014*c))})}
  $('map').innerHTML='<svg class="mp" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="노트 연결 지도">'+es.map(function(e){return '<line x1="'+e[0].x.toFixed(1)+'" y1="'+e[0].y.toFixed(1)+'" x2="'+e[1].x.toFixed(1)+'" y2="'+e[1].y.toFixed(1)+'"/>'}).join('')+L.map(function(v){var l=label(v.k);return '<g class="'+(v.k.charAt(0)==='t'?'t':'')+(S.n===v.k?' on':'')+'"><circle data-n="'+esc(v.k)+'" cx="'+v.x.toFixed(1)+'" cy="'+v.y.toFixed(1)+'" r="'+Math.min(6+v.n*1.6,15)+'"><title>'+esc(l)+' · 노트 '+v.n+'개</title></circle><text x="'+v.x.toFixed(1)+'" y="'+(v.y+Math.min(6+v.n*1.6,15)+13).toFixed(1)+'">'+esc(l.length>11?l.slice(0,10)+'…':l)+'</text></g>'}).join('')+'</svg>'}
 function trash(){$('tr').innerHTML=D.trash.length?'<details class="guide"><summary>지운 노트 '+D.trash.length+'개 (30일 뒤 사라짐)</summary>'+D.trash.map(function(t){return '<p class="note"><b>'+esc(t.name||t.tk||'회사 없음')+'</b> '+esc(t.body.slice(0,80))+' <button type="button" class="link" data-back="'+t.id+'">되돌리기</button></p>'}).join('')+'</details>':''}
 function draw(){seg();app.filter(ok);graph()}
 function pick(k){S.n=S.n===k?'':k;draw()}
 var app=new ntApp($('app'),{base:'',name:1,pick:function(t){pick('tag:'+t)},onlist:function(j){D=j;seg();app.filter(ok);graph();trash()}});
 document.addEventListener('click',function(e){var x,t=e.target;if(!t.closest)return;if(x=t.closest('[data-f]')){S.f=x.getAttribute('data-f');draw()}else if(x=t.closest('[data-n]'))pick(x.getAttribute('data-n'));
  else if(x=t.closest('[data-back]'))fetch('api/note_do',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({do:'gone',id:x.getAttribute('data-back'),on:false})}).then(function(){location.reload()})});
 $('q').addEventListener('input',function(e){S.q=e.target.value;seg();app.filter(ok)});
 var m=/tag=([^&]+)/.exec(location.hash);if(m)S.n='tag:'+decodeURIComponent(m[1])})();
"""


def render() -> str:
    from bot.earn_results_page import bar
    return cp.shell("🗒️ 내 노트", (
        f"{bar(PAGE)}<h1>🗒️ 내 노트</h1><p class='sub'>회사마다 적은 생각과 확인할 것 · 서로 이어 보기</p>{GUIDE}"
        "<div class='ctl'><span id='seg' class='segs'></span><input id='q' type='search' placeholder='노트 전체에서 찾기' aria-label='노트 찾기'></div>"
        "<div class='two'><div><div id='app' class='nt'></div><div id='tr'></div></div><div class='card'><div class='hd'><h2>연결 지도</h2></div><div id='map'></div></div></div>"
        f"<script>{_note_js()}</script><script>{JS}</script>"), CSS + NOTE_CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())


def api_post(p: dict) -> dict:
    do, nid = p.get("do"), str(p.get("id") or "")
    if do == "save":
        return notes.save(p)
    if do in ("done", "gone") and nid:
        return notes.flag(nid, do, bool(p.get("on")))
    return {"ok": False, "error": "모르는 요청입니다"}


def api_list(tk: str = "") -> dict:
    return {"ok": True, "notes": notes.listing(tk), "cards": notes.part(lambda: notes.cards(tk), []), "trash": [] if tk else notes.trash()}
