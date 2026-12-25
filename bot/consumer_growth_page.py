"""🛍️ 소비재 성장 화면 — `consumer_growth.html`. 숫자를 다 싣고 브라우저가 그린다(자료는 `bot.consumer_growth`)."""
from __future__ import annotations

import html
import json
import logging

from bot import consumer_growth as cg

log = logging.getLogger("bot.consumer_growth_page")
PAGE = "consumer_growth.html"

CSS = """
.nm b{color:var(--strong);font-weight:600}
.sp{width:90px;height:26px;vertical-align:middle}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.two .card{margin:0;min-width:0}
td.nm{white-space:normal;min-width:120px}
@media(max-width:900px){.two{grid-template-columns:1fr}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>회사가 분기 공시에 직접 적은 <b>부문·제품·지역별 매출</b>입니다. 순위는 성장률이 아니라 <b>성장률이 직전 분기보다 몇 %p 움직였나</b>로 매깁니다. 20%에서 45%로 뛰면 +25%p 입니다.</li>
<li><b>전년비</b>는 같은 보고서에 적힌 1년 전 값과 견줍니다. 부문을 다시 나눈 회사도 같은 기준끼리 비교됩니다.</li>
<li>분기 실적에서 확인하는 숫자라 유행보다 한두 달 늦습니다. 끝난 달은 회사마다 다릅니다(예: 8~10월).</li>
<li>갑자기 100% 넘게 뛴 곳은 <b>인수나 사업 이관</b>일 수 있습니다. 공시로 확인하십시오. 작은 부문(분기 매출 미국 2천만 달러, 한국 50억원 미만)은 순위에 넣지 않습니다.</li>
<li><b>4분기</b>는 따로 공시되지 않아 연간에서 앞 세 분기를 뺀 값이고 <span class='tag'>계산</span> 표시를 붙입니다.</li>
<li>미국은 SEC, 한국은 DART 원본입니다. 한국은 부문까지 전산 형식으로 내는 회사만 나옵니다. 유럽·일본 회사는 없습니다.</li></ul></details>"""

JS = r"""
var D=JSON.parse(document.getElementById('data').textContent),R=D.rows,F={mk:'',cat:'',ax:'',t:'up',sort:'v'},$=function(s){return document.querySelector(s)};
var AX={seg:'부문',prod:'제품',geo:'지역',all:'회사 전체'};
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function pc(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%</span>'}
function pp(v){return v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%p</span>'}
function money(v,mk){if(mk==='KR')return v>=1e12?(v/1e12).toFixed(2)+'조원':Math.round(v/1e8).toLocaleString()+'억원';return v>=1e9?'$'+(v/1e9).toFixed(2)+'B':'$'+Math.round(v/1e6).toLocaleString()+'M'}
function per(r){var a=new Date(+new Date(r.s)+15*864e5).getUTCMonth()+1;return r.ym.slice(2,4)+'년 '+a+'~'+(+r.ym.slice(5))+'월'}
function nm(r){return r.axis==='all'?esc(r.c):esc(r.c)+' <b>'+esc(r.n)+'</b>'}
function spark(r){var a=r.ser.filter(function(x){return x[2]!=null}).slice(-8);if(a.length<2)return '';var y=a.map(function(x){return x[2]}),lo=Math.min.apply(0,y),hi=Math.max.apply(0,y),w=hi-lo||1;
 return '<svg class="sp" viewBox="0 0 90 26" aria-hidden="true"><polyline fill="none" stroke="var(--hot)" stroke-width="1.6" points="'+y.map(function(v,i){return (3+i*84/(y.length-1)).toFixed(1)+','+(23-(v-lo)/w*20).toFixed(1)}).join(' ')+'"/></svg>'}
function pick(){return R.filter(function(r){return(!F.mk||r.mk===F.mk)&&(!F.cat||r.cat===F.cat)&&(!F.ax||r.axis===F.ax)})}
function tr(r,why){return '<tr class="pick" data-i="'+R.indexOf(r)+'"><td class="nm">'+nm(r)+(r.how?'<span class="tag">계산</span>':'')+'<small>'+esc(r.tk||'')+' · '+esc(r.cat)+' · '+AX[r.axis]+' · '+per(r)+'</small></td><td class="l">'+spark(r)+'</td><td>'+money(r.v,r.mk)+'</td><td>'+pc(r.y)+'</td><td>'+(why==='all'?pc(r.yp):pp(r.turn))+'</td></tr>'}
function table(rs,h,why){return '<div class="scroll"><table><thead><tr><th>브랜드·부문</th><th class="l">전년비 추이</th><th>분기 매출</th><th>전년비</th><th>'+h+'</th></tr></thead><tbody>'+rs.map(function(r){return tr(r,why)}).join('')+'</tbody></table></div>'}
function seg(k,o){return '<span class="seg">'+o.map(function(x){return '<button data-f="'+k+'" data-v="'+x[0]+'"'+(F[k]===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</span>'}
function bar(){var c=[];R.forEach(function(r){if(c.indexOf(r.cat)<0)c.push(r.cat)});
 return '<div class="tabs">'+[['up','성장 가속·둔화'],['co','회사 전체'],['all','모든 부문']].map(function(x){return '<button data-t="'+x[0]+'"'+(F.t===x[0]?' class="on"':'')+'>'+x[1]+'</button>'}).join('')+'</div><div class="hd"><span class="segs">'+seg('mk',[['','전체'],['US','미국'],['KR','한국']])+seg('ax',F.t==='co'?[['','전체']]:[['','전체'],['seg','부문'],['prod','제품'],['geo','지역']])+'</span><select id="cat" aria-label="업종"><option value="">모든 업종</option>'+c.sort().map(function(x){return '<option'+(F.cat===x?' selected':'')+'>'+esc(x)+'</option>'}).join('')+'</select></div>'}
var N=25;
function home(){
 if(!R.length){$('#main').innerHTML='<div class="card"><p class="empty">첫 수집을 기다리는 중입니다. 회사가 많아 처음 채우는 데 하루쯤 걸립니다.</p></div>';return}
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
 s.forEach(function(x,i){var h=x[1]/mx*110,X=i*bw+bw*.18;o+='<rect x="'+X.toFixed(1)+'" y="'+(215-h).toFixed(1)+'" width="'+(bw*.64).toFixed(1)+'" height="'+h.toFixed(1)+'" rx="2" fill="var(--bar)"'+(i<n-1?' opacity=".55"':'')+'><title>'+x[0]+' '+money(x[1],r.mk)+'</title></rect>';
  if(i%2===(n-1)%2)o+='<text x="'+(i*bw+bw/2).toFixed(1)+'" y="234" text-anchor="middle" font-size="11" fill="var(--muted)">'+x[0].slice(2).replace('-','.')+'</text>';
  if(x[2]!=null)pts.push([i*bw+bw/2,85-(x[2]-lo)/k*62,x[2],i])});
 for(var i=1;i<pts.length;i++)if(pts[i][3]===pts[i-1][3]+1)o+='<line x1="'+pts[i-1][0].toFixed(1)+'" y1="'+pts[i-1][1].toFixed(1)+'" x2="'+pts[i][0].toFixed(1)+'" y2="'+pts[i][1].toFixed(1)+'" stroke="var(--hot)" stroke-width="2"/>';
 pts.forEach(function(p){o+='<circle cx="'+p[0].toFixed(1)+'" cy="'+p[1].toFixed(1)+'" r="2.6" fill="var(--hot)"/><text x="'+p[0].toFixed(1)+'" y="'+(p[1]-8).toFixed(1)+'" text-anchor="middle" font-size="11" fill="var(--strong)">'+p[2].toFixed(1)+'</text>'});
 return '<svg class="chart" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="분기 매출과 전년비">'+o+'</svg>'}
function detail(i){var r=R[i];if(!r)return home();
 var sib=R.filter(function(x){return x.co===r.co&&x!==r}).sort(function(a,b){return b.v-a.v}),gap=r.axis!=='all'&&r.y!=null&&r.ty!=null?r.y-r.ty:null;
 var url=r.tk&&/^[A-Z0-9.\-]+$/.test(r.tk)?'<a class="link" href="lookup/'+encodeURIComponent(r.tk)+'">종목 보기 →</a>':'';
 $('#main').innerHTML='<div class="card"><div class="top"><div><button class="link" data-home="1">← 목록</button><h2>'+nm(r)+(r.how?'<span class="tag">계산</span>':'')+'</h2><small>'+esc(r.tk||'')+' · '+esc(r.cat)+' · '+AX[r.axis]+(r.old?' · ⚠️ 최근 보고서에는 이 항목이 없습니다':'')+'</small></div>'+url+'</div><div class="stats"><div><small>'+per(r)+' 매출</small>'+money(r.v,r.mk)+'</div><div><small>전년비</small>'+pc(r.y)+'</div><div><small>직전 분기 전년비</small>'+pc(r.yp)+'</div>'+(gap==null?'':'<div><small>회사 전체 성장률</small>'+pc(r.ty)+'</div><div><small>회사 전체와 차이</small>'+pp(Math.round(gap*10)/10)+'</div>')+'</div></div><div class="card"><div class="hd"><h2>분기 매출과 성장률</h2></div><div class="legend"><span><i style="background:var(--bar)"></i>분기 매출</span><span><i style="background:var(--hot)"></i>전년비(%)</span></div>'+chart(r)+'<p class="note">가로축은 분기가 끝난 달입니다.</p></div>'+(sib.length?'<div class="card"><div class="hd"><h2>같은 회사의 다른 항목</h2></div>'+table(sib,'변화 폭')+'</div>':'');
}
function route(){var m=/^#i=(\d+)$/.exec(location.hash);if(m)detail(+m[1]);else home()}
document.addEventListener('click',function(e){var t=e.target.closest('[data-t],[data-f],[data-i],[data-home],[data-more]');if(!t)return;
 if(t.hasAttribute('data-t')){F.t=t.getAttribute('data-t');N=25;home()}
 else if(t.hasAttribute('data-f')){F[t.getAttribute('data-f')]=t.getAttribute('data-v');N=25;home()}
 else if(t.hasAttribute('data-more')){N+=50;home()}
 else if(t.hasAttribute('data-home')){location.hash=''}
 else{location.hash='i='+t.getAttribute('data-i');$('#hits').hidden=true;$('#q').value=''}});
document.addEventListener('change',function(e){if(e.target.id==='cat'){F.cat=e.target.value==='모든 업종'?'':e.target.value;home()}});
$('#q').addEventListener('input',function(){var q=this.value.replace(/\s/g,'').toLowerCase(),b=$('#hits');if(!q){b.hidden=true;return}
 var a=R.filter(function(r){return (r.c+r.n+(r.tk||'')).replace(/\s/g,'').toLowerCase().indexOf(q)>=0}).sort(function(x,y){return (x.axis==='all'?0:1)-(y.axis==='all'?0:1)||y.v-x.v}).slice(0,20);
 b.innerHTML=a.length?a.map(function(r){return '<button data-i="'+R.indexOf(r)+'"><small>'+esc(r.tk||'')+'</small><span>'+nm(r)+'</span></button>'}).join(''):'<p class="empty">찾는 곳이 없습니다.</p>';b.hidden=false});
window.addEventListener('hashchange',function(){route();window.scrollTo(0,0)});
route();
"""


def render(d: dict) -> str:
    from bot.tw_revenue_page import CSS as BASE
    from bot.tw_revenue_page import THEME_JS
    data = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    warn = f"<p class='warn'>⚠️ {html.escape(d['dead'])} — 지난 값을 보여 드립니다.</p>" if d.get("dead") else ""
    n = len({r["co"] for r in d["rows"]})
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>🛍️ 소비재 성장</title><style>{BASE}{CSS}</style></head><body>{THEME_JS}<div class='wrap'><div class='nav'><a href='market.html'>← 메인</a></div>"
            f"<h1>🛍️ 소비재 성장</h1><p class='sub'>브랜드·부문별 매출이 어디서 빨라지고 느려지나 · 회사 {n}곳 · SEC·DART 분기 공시</p>{warn}"
            "<div class='find'><input id='q' type='search' autocomplete='off' placeholder='브랜드 찾기 (예: 셀시어스, CELH, 북미, 아모레)' aria-label='브랜드 찾기'>"
            f"<div id='hits' class='hits' hidden></div></div>{GUIDE}<div id='main'></div>"
            f"<script id='data' type='application/json'>{data}</script><script>{JS}</script></div></body></html>")


def payload() -> dict:
    con = cg.connect()
    try:
        rs = cg.rows(con)
        dead = con.execute("SELECT v FROM meta WHERE k='dead'").fetchone()
    finally:
        con.close()
    rs.sort(key=lambda r: (r["co"], r["axis"], -r["v"], r["n"]))
    keep = ("co", "mk", "tk", "c", "cat", "axis", "n", "ym", "s", "v", "y", "yp", "turn", "ty", "how", "ser", "old", "rank")
    return {"rows": [{k: r[k] for k in keep} for r in rs], "dead": dead[0] if dead else ""}


def regenerate() -> bool:
    from bot.dashboard import ARCHIVE_ROOT
    from bot.update_key import write_text_if_changed
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    return write_text_if_changed(ARCHIVE_ROOT / PAGE, render(payload()))
