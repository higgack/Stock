"""🎙️ 컨콜 화면 — 종목 화면의 '컨콜' 탭과, 모아 둔 컨콜에서 낱말을 찾는 `calls.html`. 자료는 `bot.calls`."""
from __future__ import annotations

from bot import chain_page as cp

PAGE = "calls.html"

CSS = """
.cl-bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 12px}
.cl-seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;overflow:hidden}
.cl-seg button,.cl-btn{border:0;background:none;color:var(--fg-soft);font:inherit;font-size:12.5px;padding:6px 11px;cursor:pointer}
.cl-seg button.on{background:var(--accent);color:var(--accent-on);font-weight:600}
.cl-seg button.cl-no{opacity:.62}
.cl-btn{border:1px solid var(--accent);color:var(--accent);border-radius:8px;font-weight:600}
.cl-btn:disabled{opacity:.55;cursor:default}
.cl-two{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:14px;align-items:start}
.cl-box{border:1px solid var(--border);border-radius:10px;background:var(--card);padding:14px 16px;min-width:0}
.cl-lead{font-size:15px;font-weight:700;line-height:1.6;margin:0 0 8px;color:var(--fg)}
.cl-h{font-size:12px;font-weight:700;color:var(--fg-soft);margin:14px 0 4px}
.cl-l{margin:0;padding:0;list-style:none}
.cl-l li{font-size:13.5px;line-height:1.65;margin:0;padding:6px 0;border-top:1px solid var(--border);color:var(--fg)}
.cl-l li:first-child{border-top:0}
.cl-l b{font-weight:600}
.cl-r{border:0;background:color-mix(in srgb,var(--accent) 13%,transparent);color:var(--accent);font:inherit;font-size:10.5px;font-weight:700;border-radius:5px;padding:1px 5px;margin-left:3px;cursor:pointer}
.cl-odd{font-size:11px;color:var(--cl-warn);margin-left:4px}
.cl-tp{display:flex;flex-wrap:wrap;gap:6px}
.cl-tp button{border:1px solid var(--border);background:none;color:var(--fg);font:inherit;font-size:12px;border-radius:999px;padding:3px 10px;cursor:pointer}
.cl-t{max-height:74vh;overflow-y:auto;overscroll-behavior:contain}
.cl-u{padding:10px 0;border-top:1px solid var(--border)}
.cl-u:first-child{border-top:0}
.cl-u.cl-hit{background:color-mix(in srgb,var(--accent) 12%,transparent);box-shadow:0 0 0 6px color-mix(in srgb,var(--accent) 12%,transparent);border-radius:4px}
.cl-w{font-size:12px;color:var(--fg-soft);margin-bottom:3px}
.cl-w b{color:var(--fg);font-size:13px}
.cl-x{font-size:13.5px;line-height:1.7;margin:0 0 4px;color:var(--fg);overflow-wrap:anywhere;white-space:pre-line}
.cl-x.cl-en{color:var(--fg-soft);font-size:12.5px}
.cl-x mark{background:#ffd54f;color:#1a1a1a;border-radius:2px}
.cl-q{flex:1 1 140px;min-width:0;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--fg);font:inherit;font-size:13px;padding:6px 10px}
.cl-n{font-size:12px;color:var(--fg-soft);line-height:1.65;margin:8px 0 0}
.cl-day{margin:0 0 12px;font-size:15px;color:var(--fg)}
.cl-day small{font-size:12px;color:var(--fg-soft);margin-left:4px}
.cl-n a{color:var(--accent)}
.cl-warn{color:var(--cl-warn)}
:root{--cl-warn:#a15c00}
:root[data-theme="dark"]{--cl-warn:#ffb74d}
@media(max-width:860px){.cl-two{grid-template-columns:minmax(0,1fr)}.cl-t{max-height:66vh}}
"""

JS = r"""
(function(){
 if(window.__clWired)return;window.__clWired=1;
 var D=null,busy=false,tm=0,F={lang:'en',who:'all',find:''},want=(location.hash.match(/^#call=(\w+)-(\d{4}Q\d)-(\d+)/)||[]);
 function base(){return typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../'}
 function tkr(){return typeof NOAH_TICKER!=='undefined'?NOAH_TICKER:''}
 function $(i){return document.getElementById(i)}
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function st(m,w){var s=$('si-cl-status');if(s){s.textContent=m||'';s.style.display=m?'':'none';s.className='cl-n'+(w?' cl-warn':'')}}
 function refs(x){return x.src.map(function(i){return '<button type="button" class="cl-r" data-clgo="'+i+'" aria-label="'+i+'번 '+(D.src==='av'?'발언':'글')+' 보기">'+i+'</button>'}).join('')+(x.odd&&x.odd.length?'<span class="cl-odd">숫자 확인 필요: '+esc(x.odd.join(', '))+'</span>':'')}
 function list(h,xs,f){return xs&&xs.length?'<div class="cl-h">'+h+'</div><ul class="cl-l">'+xs.map(function(x){return '<li>'+(f?f(x):'')+esc(x.t)+refs(x)+'</li>'}).join('')+'</ul>':''}
 function run(k){return D.jobs[k]&&D.jobs[k].st==='running'}
 function fail(k){return D.jobs[k]&&D.jobs[k].st==='done'&&D.jobs[k].why?'<p class="cl-n cl-warn">'+esc(D.jobs[k].why)+'</p>':''}
 function brief(){var b=D.b;if(!D.ts.length)return '';
  if(!b)return '<div class="cl-box"><p class="cl-n">아직 정리하지 않은 '+(D.src==='av'?'컨콜':'글 모음')+'입니다. Claude 구독으로 정리하고, 구독 한도가 차면 Gemini가 대신합니다(이때만 요금 수십 원).</p><p><button type="button" class="cl-btn" data-cldo="brief"'+(run('brief')?' disabled':'')+'>'+(run('brief')?'정리하는 중… (1~2분)':'정리하기')+'</button></p>'+fail('brief')+'</div>';
  return '<div class="cl-box"><p class="cl-lead">'+esc(b.lead)+(b.lead_odd&&b.lead_odd.length?'<span class="cl-odd">숫자 확인 필요: '+esc(b.lead_odd.join(', '))+'</span>':'')+'</p>'
   +(b.topics.length?'<div class="cl-tp">'+b.topics.map(function(x){return '<button type="button" data-clgo="'+x.src[0]+'">'+esc(x.t)+' <small>'+x.src.length+'</small></button>'}).join('')+'</div>':'')
   +list('핵심',b.points)+list('회사가 말한 전망',b.guide)+list('회사가 인정한 부담',b.risk)+list('지난 분기와 달라진 말',b.diff)
   +(b.mood?list('말투',[b.mood],function(x){return '<b>'+esc(x.k)+'</b> — '}):'')
   +list('질문과 답',b.qa,function(x){return x.who?'<b>'+esc(x.who)+'</b> — ':''})
   +'<p class="cl-n">번호를 누르면 근거가 된 '+(D.src==='av'?'발언':'글')+'로 갑니다. 정리: '+esc(D.engine)+' · '+esc(D.bat)+(b.usd?' · 요금 약 '+Math.round(b.usd*1450)+'원':'')+'</p></div>'}
 function mark(s){var h=esc(s),f=F.find.trim();if(f.length<2)return h;return h.replace(new RegExp(esc(f).replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi'),function(m){return '<mark>'+m+'</mark>'})}
 function hit(t){var f=F.find.trim().toLowerCase();return f.length<2||(t.en+' '+(t.ko||'')).toLowerCase().indexOf(f)>=0}
 function lines(){var L=D.ts.filter(function(t){return (F.who==='all'||(F.who==='an'?t.an:F.who==='co'?!t.an&&!t.op:true))&&hit(t)});
  return (L.length?L:[]).map(function(t){var u=/^https?:\/\//.test(t.url||'')?' · <a href="'+esc(t.url)+'" target="_blank" rel="noopener">원문 ↗</a>':'';
   return '<div class="cl-u" id="cl-u'+t.i+'"><div class="cl-w">'+t.i+' · <b>'+esc(t.who)+'</b>'+(t.firm?' · '+esc(t.firm):t.title?' · '+esc(t.title):'')+u+'</div>'
    +(F.lang!=='en'&&t.ko?'<p class="cl-x">'+mark(t.ko)+(t.odd?'<span class="cl-odd">번역 속 숫자를 원문과 맞춰 보십시오</span>':'')+'</p>':'')
    +(F.lang!=='ko'||!t.ko?'<p class="cl-x'+(F.lang==='two'&&t.ko?' cl-en':'')+'">'+mark(t.en)+'</p>':'')+'</div>'}).join('')||'<p class="cl-n">찾는 말이 나온 발언이 없습니다.</p>'}
 function seg(id,xs,cur){return '<span class="cl-seg">'+xs.map(function(x){return '<button type="button" data-clset="'+id+':'+x[0]+'" aria-pressed="'+(cur===x[0])+'" class="'+(cur===x[0]?'on':x[2]?'cl-no':'')+'">'+esc(x[1])+'</button>'}).join('')+'</span>'}
 function text(){if(!D.ts.length)return '';var n=D.ts.filter(function(t){return t.ko}).length,av=D.src==='av',all=n>=D.ts.length;
  return '<div class="cl-box"><div class="cl-bar">'+(av&&n?seg('lang',[['en','영어'],['ko','한국어'],['two','나란히']],F.lang):'')
   +(av&&!all?'<button type="button" class="cl-btn" data-cldo="ko"'+(run('ko')?' disabled':'')+'>'+(run('ko')?'옮기는 중… '+n+'/'+D.ts.length:n?'나머지 번역하기 ('+n+'/'+D.ts.length+')':'한국어로 번역하기')+'</button>':'')
   +(av?seg('who',[['all','전체'],['co','회사'],['an','애널리스트']],F.who):'<button type="button" class="cl-btn" data-cldo="again">다시 모으기</button>')
   +'<input class="cl-q" id="cl-find" type="search" placeholder="낱말 찾기" aria-label="이 컨콜에서 낱말 찾기" value="'+esc(F.find)+'"></div>'+fail('ko')
   +'<div class="cl-t" id="cl-t">'+lines()+'</div></div>'}
 function kd(d){return d.slice(0,4)+'년 '+(+d.slice(5,7))+'월 '+(+d.slice(8,10))+'일('+'일월화수목금토'[new Date(d+'T00:00:00Z').getUTCDay()]+')'}
 function when(){var h=D.held||{};if(D.src!=='av'||!D.ts.length)return '';
  if(h.day)return '<p class="cl-day"><b>컨콜 '+kd(h.day)+'</b> <small>현지 날짜 · '+esc(h.how)+(h.rel&&h.rel!==h.day?' · 실적 발표 '+kd(h.rel):'')+'</small></p>';
  if(run('day'))return '<p class="cl-day"><small>컨콜이 열린 날을 찾는 중…</small></p>';
  return h.at?'<p class="cl-day"><small>컨콜이 열린 날은 확인하지 못했습니다'+(h.why?'('+esc(h.why)+')':'')+(h.rel?' · 실적 발표 '+kd(h.rel):'')+'</small></p>':''}
 function draw(){var b=$('si-cl-body');if(!b||!D)return;var y=$('cl-t')?$('cl-t').scrollTop:0,typing=document.activeElement&&document.activeElement.id==='cl-find',p=typing?document.activeElement.selectionStart:0;
  b.innerHTML='<div class="cl-bar">'+seg('q',D.qs.map(function(x){return [x.q,x.l,!x.have]}),D.q)+(D.us?seg('src',[['av','원문'],['lib','내 자료']],D.src):'')+'</div>'
   +(D.why?'<p class="cl-n cl-warn">'+esc(D.why)+(D.us&&D.src==='av'&&!D.key?' 무료 키는 alphavantage.co 에서 받아 서버의 .env 에 넣으면 됩니다. 그 전에는 [내 자료]를 눌러 모아 둔 글을 볼 수 있습니다.':'')+'</p>':'')
   +(D.warn?'<p class="cl-n cl-warn">'+esc(D.warn)+'</p>':'')
   +(D.src==='lib'&&D.ts.length?'<p class="cl-n">컨콜 원문이 아니라, 내 RAG·텔레그램·블로그에서 이 회사 이름과 컨콜이 함께 나온 글 '+D.ts.length+'건입니다. 쓴 사람이 잘못 옮겼을 수 있습니다.</p>':'')
   +when()+'<div class="cl-two">'+brief()+text()+'</div>'
   +'<p class="cl-n">'+(D.src==='av'?'원문: Alpha Vantage'+(D.end?' · '+esc(D.end.slice(0,7))+' 마감 분기':'')+(D.at?' · 받은 때 '+esc(D.at):'')+' · 오늘 더 받을 수 있는 원문 '+D.left+'건(하루 25건). 흐린 분기는 누르면 받습니다.':'분기 마감 뒤 5~95일 사이에 들어온 글을 찾습니다. 한국은 컨콜 원문을 무료로 주는 곳이 없어 이렇게 모읍니다.'+(D.at?' · 모은 때 '+esc(D.at):''))+' · <a href="'+base()+'calls.html">모든 컨콜에서 낱말 찾기</a></p>';
  if($('cl-t'))$('cl-t').scrollTop=y;if(typing&&$('cl-find')){$('cl-find').focus();$('cl-find').setSelectionRange(p,p)}
  clearTimeout(tm);if(run('brief')||run('ko')||run('day'))tm=setTimeout(function(){load(D.q,D.src,true)},5000)}
 function go(i){F.find='';F.who='all';draw();var u=$('cl-u'+i);if(!u)return;var t=$('cl-t');t.scrollTop=u.offsetTop-t.offsetTop-8;if(t.getBoundingClientRect().top>innerHeight*.7||t.getBoundingClientRect().bottom<80)t.scrollIntoView({block:'start'});
  [].forEach.call(t.querySelectorAll('.cl-hit'),function(x){x.classList.remove('cl-hit')});u.classList.add('cl-hit')}
 function load(q,src,quiet){if(busy||!tkr())return;busy=true;if(!quiet)st('컨콜을 불러오는 중… (처음이면 10~40초)');
  fetch(base()+'api/calls?ticker='+encodeURIComponent(tkr())+(q?'&q='+q:'')+(src?'&src='+src:''),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){busy=false;
   if(!j.ok){st('컨콜을 불러오지 못했습니다: '+(j.error||''),1);return}
   var had=D&&D.q===j.q&&D.ts.some(function(t){return t.ko});D=j;if(!had&&D.ts.some(function(t){return t.ko}))F.lang='ko';if(!D.ts.some(function(t){return t.ko}))F.lang='en';st('');draw();if(want[3]&&want[2]===D.q){go(+want[3]);want=[]}})
  .catch(function(){busy=false;if(quiet)tm=setTimeout(function(){load(q,src,true)},8000);else st('컨콜을 불러오지 못했습니다. 탭을 다시 눌러 주십시오.',1)})}
 function act(k){D.jobs[k]={st:'running'};draw();fetch(base()+'api/calls_do',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticker:tkr(),q:D.q,src:D.src,do:k})}).then(function(r){return r.json()}).then(function(j){
   if(!j.ok){D.jobs[k]={st:'done',why:j.error||'부탁하지 못했습니다'};draw();return}if(k==='again'){D.jobs={};load(D.q,D.src)}}).catch(function(){D.jobs[k]={st:'done',why:'서버에 닿지 못했습니다'};draw()})}
 document.addEventListener('click',function(e){var c=e.target.closest;if(!c)return;
  if(e.target.closest('.si-tab[data-pane="si-calls"]')){setTimeout(function(){if(D){st('');draw()}else load(want[2]||'',want[1]||'')},30);return}
  var g=e.target.closest('[data-clgo]');if(g){go(+g.getAttribute('data-clgo'));return}
  var d=e.target.closest('[data-cldo]');if(d){act(d.getAttribute('data-cldo'));return}
  var s=e.target.closest('[data-clset]');if(s){var a=s.getAttribute('data-clset').split(':');if(a[0]==='q'){F.find='';load(a[1],D.src)}else if(a[0]==='src'){F.find='';load('',a[1])}else{F[a[0]]=a[1];draw()}}});
 document.addEventListener('input',function(e){if(e.target.id==='cl-find'){F.find=e.target.value;$('cl-t').innerHTML=lines()}});
 function open(){var t=document.querySelector('.si-tab[data-pane="si-calls"]');if((want[0]||location.hash==='#calls')&&t)t.click()}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){setTimeout(open,80)});else setTimeout(open,80);
})();
"""


def pane() -> str:
    """종목 화면에 끼우는 탭 내용(자료는 탭을 열 때 받는다)."""
    return ("<div class=\"si-pane\" id=\"si-calls\"><style>" + CSS + "</style><div class=\"si-section\"><div class=\"si-section-title\">컨퍼런스콜 — 원문 · 정리 · 번역</div>"
            "<div id=\"si-cl-status\" class=\"cl-n\">탭을 열면 불러옵니다…</div><div id=\"si-cl-body\"></div></div><script>" + JS + "</script></div>")


# ── 모아 둔 컨콜에서 찾기 ────────────────────────────────────────────────
SHELF_CSS = """
.cs{display:flex;gap:8px;margin:12px 0}
.cs input{flex:1;min-width:0;border:1px solid var(--border);border-radius:10px;background:var(--card);color:inherit;font:inherit;padding:9px 12px}
.cs button{border:0;border-radius:10px;background:var(--accent);color:var(--bg);font:inherit;font-weight:600;padding:9px 16px;cursor:pointer}
.ci{border-top:1px solid var(--border);padding:11px 0;line-height:1.6}
.ci:first-child{border-top:0}
.ci small{color:var(--muted);margin-left:6px}
.ci .day{color:var(--strong);font-weight:650}
.ci p{margin:3px 0 0;font-size:14px}
.ci a.hit{display:block;margin-top:6px;font-size:13px;color:inherit;text-decoration:none;border-left:3px solid var(--accent);padding-left:9px}
"""
SHELF_JS = r"""
(function(){var box=document.getElementById('list'),q=document.getElementById('w'),n=document.getElementById('n');
 function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
 function url(r,i){return 'lookup/'+encodeURIComponent(r.tk)+'#call='+r.src+'-'+r.q+'-'+(i||1)}
 function kd(d){return d.slice(0,4)+'년 '+(+d.slice(5,7))+'월 '+(+d.slice(8,10))+'일'}
 function when(r){return r.day?' · <span class="day" title="'+esc(r.how)+'">컨콜 '+kd(r.day)+'</span>':r.nod?' · '+(r.rel?'실적 발표 '+kd(r.rel)+' · ':'')+'컨콜 날짜 없음: '+esc(r.nod):''}
 function load(){var w=q.value.trim();n.textContent='찾는 중…';fetch('api/calls?shelf=1&w='+encodeURIComponent(w),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){
  if(!j.ok){n.textContent='불러오지 못했습니다: '+(j.error||'');return}
  n.textContent=j.n?(w?'‘'+w+'’가 나온 컨콜 '+j.n+'건':'모아 둔 컨콜 '+j.n+'건')+(j.n>j.rows.length?' 중 최근 '+j.rows.length+'건':''):(w?'‘'+w+'’가 나온 컨콜이 없습니다. 미국 원문은 영어 낱말로 찾아 보십시오.':'아직 모아 둔 컨콜이 없습니다. 종목 화면의 컨콜 탭을 열거나, 키를 넣으면 관심·보유 종목부터 채워집니다.');
  box.innerHTML=j.rows.map(function(r){return '<div class="ci"><a class="link" href="'+url(r)+'"><b>'+esc(r.tk)+'</b></a><small>'+esc(r.l)+when(r)+(r.src==='lib'?' · 내 자료':'')+(r.h?' · '+r.h+'번':'')+'</small>'+(r.lead?'<p>'+esc(r.lead)+'</p>':'')
   +r.hits.map(function(h){return '<a class="hit" href="'+url(r,h.i)+'">'+esc(h.t)+' <small>'+esc(h.who)+'</small></a>'}).join('')+'</div>'}).join('')}).catch(function(){n.textContent='대시보드 서버가 답하지 않았습니다.'})}
 document.getElementById('f').addEventListener('submit',function(e){e.preventDefault();load()});load()})();
"""


def render() -> str:
    from bot.earn_results_page import bar
    return cp.shell("🎙️ 컨콜 찾기", (bar(PAGE) + "<h1>🎙️ 컨콜 찾기</h1><p class='sub'>모아 둔 컨콜 전체에서 낱말을 찾습니다. 줄을 누르면 그 발언으로 갑니다<br>모으는 기준: 관심종목(별표 먼저)과 보유 종목 가운데 <b>미국 상장사</b>의 최근 4개 분기를 매일 14:20에 자동으로 받고, 종목 화면의 컨콜 탭에서 직접 연 것도 여기 쌓입니다</p>"
                                    "<details class='guide'><summary>ℹ️ 어디서 모으나</summary><ul><li><b>미국</b> — Alpha Vantage의 컨콜 원문(무료, 하루 25건). 매일 14:20에 관심·보유 종목부터 최근 네 분기를 채우고, 종목 화면의 컨콜 탭을 열면 그 자리에서 받습니다.</li>"
                                    "<li><b>한국 등</b> — 무료 원문이 없어 내 RAG·텔레그램·블로그에서 그 회사와 컨콜이 함께 나온 글을 모읍니다('내 자료' 표시).</li>"
                                    "<li><b>컨콜 날짜</b> — 원문에서 회사가 말한 날, 없으면 회사가 SEC에 낸 실적 발표문의 안내에서 읽습니다. 발표문에 시각만 있으면 발표일과 같은 날로 봅니다. 둘 다 없으면 까닭을 적습니다.</li>"
                                    "<li><b>AI 정리</b>는 컨콜마다 한 번만 만들고 저장합니다. 다시 열면 저장분이 나오고 비용이 없습니다.</li></ul></details>"
                                    "<form class='cs' id='f'><input id='w' type='search' placeholder='예: HBM, capex, 감산' aria-label='찾을 낱말'><button type='submit'>찾기</button></form>"
                                    f"<p class='note' id='n'></p><div class='card' id='list'></div><script>{SHELF_JS}</script>"), SHELF_CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())
