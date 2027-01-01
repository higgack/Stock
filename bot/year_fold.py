"""연도 접기 — 날짜별로 쌓이는 화면의 '월' 묶음을 연도로 한 번 더 접는다(사용자 2027-01-01
"우리쪽 전체 대시보드들 쌓이는건 연도별로도 접히게 해주고").

렌더러마다 월 묶음의 모양이 다르다(`details.month`·`.df-month`·`.hn-month`…). 열두 곳의 렌더에 연도
태그를 끼워 넣는 대신 **브라우저에서 이웃한 월 묶음을 감싼다** — 서버 HTML·조각 파일·검색 JS 는
그대로고, 새 화면도 이 블록만 넣으면 된다. 스크립트가 못 돌면 지금처럼 월만 보인다.

규칙: 가장 최근 연도와 펼친 달이 든 연도는 펼침 · 나머지는 접힘. 검색·★필터·카드 이동이 접힌 연도 안의
달을 펼치면 연도도 따라 펼치고, 그 달들이 다시 접히면 연도도 접는다. 보이는 달이 없는 연도는 숨긴다.
`data-yr-fold="closed"` 를 단 상자 안에서는 모두 접힌 채 시작한다(스크리너). 건수 = 보이는 달의 배지 합. **같은 스크립트가 Thesis `src/dashboard/widgets.py` 에도 있다**(함께 고칠 것).
"""

_CSS = """
.yr-fold{margin:0 0 10px}
.yr-fold>summary{cursor:pointer;list-style:none;display:flex;align-items:baseline;gap:8px;
  padding:10px 4px;margin:0 0 8px;font-size:17px;font-weight:700;border-bottom:2px solid var(--border,currentColor)}
.yr-fold>summary::-webkit-details-marker{display:none}
.yr-fold>summary::before{content:'\\25B8';font-size:13px;opacity:.6}
.yr-fold[open]>summary::before{content:'\\25BE'}
.yr-fold>summary .yr-n{margin-left:auto;font-size:13px;font-weight:400;opacity:.7}
"""

_JS = r"""
(function(){
  if(window.__yrFold){ window.__yrFold(); return; }
  var MONTH='details.month,.df-month,details.di-month,details.hn-month,details.cn-month,'+
    'details.archive-month,details.month-section,details.m-sec,details.sc-mo';
  var BADGE='.count,.cnt,.df-month-cnt,.g-count,.month-count,.hn-meta,.sc-src';
  function head(m){ return m.querySelector(':scope>summary,:scope>.df-month-hd'); }
  function yearOf(m){
    var h=head(m), t=(m.getAttribute('data-month')||'')+' '+(h?h.textContent:'');
    var r=/(20\d\d)\s*[-\/.년]\s*\d{1,2}/.exec(t); return r?r[1]:'';
  }
  function num(m){
    var h=head(m), b=h&&h.querySelector(BADGE), t=b?b.textContent:(h?h.textContent:'');
    var r=/([\d,]+)\s*(건|일|개)/.exec(t)||/\(([\d,]+)\)/.exec(t);
    return r?{n:+r[1].replace(/,/g,''),u:r[2]||'건'}:null;
  }
  function months(y){ return [].slice.call(y.children).filter(function(m){return m.matches(MONTH);}); }
  function shown(m){ return getComputedStyle(m).display!=='none'; }
  function isOpen(m){
    return m.tagName==='DETAILS'?m.open:(!m.classList.contains('collapsed')||!!m.closest('.df-searching'));
  }
  function setOpen(m,on){ if(m.tagName==='DETAILS') m.open=on; else m.classList.toggle('collapsed',!on); }
  function sync(y){
    var ms=months(y).filter(shown), any=ms.some(isOpen), n=0, u='', ok=ms.length>0;
    ms.forEach(function(m){ var c=num(m); if(c){n+=c.n;u=c.u;} else ok=false; });
    y.style.display=ms.length?'':'none';
    y.querySelector('.yr-n').textContent=ok?n.toLocaleString('en-US')+u:ms.length+'개월';
    if(any&&!y.open){ y.__auto=true; y.open=true; }
    else if(!any&&y.__auto&&y.open){ y.open=false; }
  }
  var years=[], mo=new MutationObserver(function(list){
    var hit=[];
    list.forEach(function(r){
      var e=r.target.nodeType===1?r.target:r.target.parentElement;
      var y=e&&e.closest?e.closest('.yr-fold'):null;
      if(y){ if(hit.indexOf(y)<0) hit.push(y); } else hit=years.slice();
    });
    hit.forEach(sync);
  });
  function make(parent,before,yr){
    var y=document.createElement('details'), s=document.createElement('summary');
    y.className='yr-fold'; y.setAttribute('data-year',yr);
    s.innerHTML='<span>🗂 '+yr+'년</span><span class="yr-n"></span>';
    y.appendChild(s); parent.insertBefore(y,before); years.push(y);
    y.addEventListener('toggle',function(){
      if(!y.open){                     // 사람이 접었다 — 안의 달도 접어 둬야 다음 검색이 다시 펼친다
        y.__auto=false;
        months(y).forEach(function(m){ if(isOpen(m)){ m.__yrWas=true; setOpen(m,false);} });
      }else months(y).forEach(function(m){
        if(m.__yrWas&&!y.__auto) setOpen(m,true);
        m.__yrWas=false;
      });
    });
    return y;
  }
  // 바로 옆의 같은 연도만 — 한 화면에 목록이 둘이면(스크리너) 아래 목록의 달이 위 연도로 딸려 가지 않게
  function near(c,yr){ return c&&c.classList.contains('yr-fold')&&c.getAttribute('data-year')===yr?c:null; }
  function scan(){
    years=years.filter(function(y){return y.isConnected;});
    var fresh=[], roots=[];
    [].slice.call(document.querySelectorAll(MONTH)).forEach(function(m){
      var p=m.parentNode, yr=yearOf(m), y;
      if(!yr||p.classList.contains('yr-fold')) return;
      y=near(m.previousElementSibling,yr);
      if(y) y.appendChild(m);
      else if((y=near(m.nextElementSibling,yr))) y.insertBefore(m,y.children[1]||null);
      else{ y=make(p,m,yr); fresh.push(y); y.appendChild(m); }
      mo.observe(m,{attributes:true,attributeFilter:['open','class','style','hidden']});
      if(head(m)) mo.observe(head(m),{childList:true,characterData:true,subtree:true});
      if(roots.indexOf(p)<0) roots.push(p);
    });
    fresh.forEach(function(y){
      if(y.closest('[data-yr-fold="closed"]')){   // 접힌 채 시작 — 연도를 펼치면 그달이 다시 펼쳐진다
        months(y).forEach(function(m){ if(isOpen(m)){ m.__yrWas=true; setOpen(m,false);} });
        return;
      }
      var prev=y.previousElementSibling;
      if(!prev||!prev.classList.contains('yr-fold')||months(y).some(isOpen)) y.open=true;
    });
    roots.concat([document.documentElement,document.querySelector('.wrap')]).forEach(function(r){
      if(r) mo.observe(r,{attributes:true,attributeFilter:['class']});
    });
    years.forEach(sync);
  }
  window.__yrFold=scan;
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',scan); else scan();
})();
"""

CSS = _CSS                             # 서버가 연도 묶음을 직접 그리는 화면(분기 GICS 점검)이 모양만 쓴다
YEAR_FOLD = "<style>" + _CSS + "</style><script>" + _JS + "</script>"
