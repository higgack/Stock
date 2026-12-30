"""🔢 긴 재무 탭 — 종목 화면 안의 표와 차트(자료·계산은 `bot.longfin`). 비율은 여기서 볼 때마다 금액으로 만든다."""
from __future__ import annotations

import json

from bot.longfin import ROWS

CSS = """
#si-longfin{--pos:#26a69a;--neg:#e2574c}
.lf-bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 10px}
.lf-seg{display:inline-flex;border:1px solid var(--border);border-radius:8px;overflow:hidden}
.lf-seg button{border:0;background:none;color:var(--fg-soft);font:inherit;font-size:12.5px;padding:6px 12px;cursor:pointer}
.lf-seg button.on{background:var(--accent);color:var(--accent-on);font-weight:600}
.lf-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:10px;background:var(--card)}
.lf-t{border-collapse:separate;border-spacing:0;width:100%;font-size:12.5px;font-variant-numeric:tabular-nums}
.lf-t th,.lf-t td{padding:6px 10px;text-align:right;white-space:nowrap;border-bottom:1px solid var(--border)}
.lf-t thead th{color:var(--fg-soft);font-weight:600;font-size:11.5px;line-height:1.35}
.lf-t th small{display:block;font-weight:400;font-size:10.5px}
.lf-t .lf-n{position:sticky;left:0;background:var(--card);text-align:left;min-width:128px;z-index:1}
.lf-t tr.lf-m{cursor:pointer}
.lf-t tr.lf-m:hover td,.lf-t tr.lf-on td{background:color-mix(in srgb,var(--accent) 9%,var(--card))}
.lf-t tr.lf-m td{color:var(--fg)}
.lf-t tr.lf-b td{font-weight:700}
.lf-t tr.lf-r td{color:var(--fg-soft);font-size:11.5px;padding-top:3px;padding-bottom:5px}
.lf-t tr.lf-r .lf-n{padding-left:22px}
.lf-t tr.lf-r td.lf-up{color:var(--pos)}
.lf-t tr.lf-r td.lf-dn{color:var(--neg)}
.lf-t td.lf-last,.lf-t th.lf-last{background:color-mix(in srgb,var(--accent) 6%,var(--card))}
.lf-s{display:block;width:58px;height:18px}
.lf-c{color:var(--accent);font-size:10px;vertical-align:super}
.lf-ch{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin:0 0 12px}
.lf-ch figure{margin:0;border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--card)}
.lf-ch figcaption{font-size:12.5px;font-weight:600;margin-bottom:4px}
.lf-ch svg{width:100%;height:auto;display:block}
.lf-ch text{font-size:10px;fill:var(--fg-soft)}
.lf-ch text.lf-v{fill:var(--fg)}
.lf-ch text.lf-tight{font-size:9px;letter-spacing:-.2px}
.lf-note{font-size:12px;color:var(--fg-soft);line-height:1.65;margin:8px 0 0}
.lf-warn{color:var(--neg)}
@media(max-width:640px){.lf-t th:nth-child(2),.lf-t td:nth-child(2):not([colspan]){display:none}.lf-t .lf-n{min-width:104px}}
"""

# 표에 붙는 비율 줄: 어느 줄 아래, 이름, 종류(g 전년비 · m 매출 대비)
SUB = {"rev": [("매출 증가율", "g")], "gp": [("매출총이익률", "m")], "rd": [("매출 대비", "m")], "op": [("영업이익 증가율", "g"), ("영업이익률", "m")],
       "ni": [("순이익률", "m")], "eps": [("EPS 증가율", "g")], "inv": [("재고 증가율", "g")], "fcf": [("매출 대비", "m")]}
BOLD = {"rev", "gp", "op", "ni", "assets", "eq", "ocf", "fcf"}

JS = r"""
(function(){
 if(window.__lfWired)return;window.__lfWired=1;
 var ROWS=/*ROWS*/,SUB=/*SUB*/,BOLD=/*BOLD*/,T=null,busy=false,F={k:'a',st:'is',n:10,sel:['rev','op']};
 function base(){return typeof NOAH_BASE!=='undefined'?NOAH_BASE:'../'}
 function tkr(){return typeof NOAH_TICKER!=='undefined'?NOAH_TICKER:''}
 function $(i){return document.getElementById(i)}
 function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
 var U={KRW:[1e8,'억원'],USD:[1e6,'백만 달러'],TWD:[1e6,'백만 대만달러'],JPY:[1e6,'백만 엔'],CNY:[1e6,'백만 위안'],HKD:[1e6,'백만 홍콩달러'],EUR:[1e6,'백만 유로']};
 function unit(){return U[T.cur]||[1e6,'백만 '+(T.cur||'')]}
 function num(v,t){if(v==null)return '—';if(t==='e')return v.toLocaleString('en-US',Math.abs(v)>=1000?{maximumFractionDigits:0}:{minimumFractionDigits:2,maximumFractionDigits:2});
  var x=v/(t==='s'?1e6:unit()[0]);return x.toLocaleString('en-US',{maximumFractionDigits:Math.abs(x)<10&&x%1?1:0})}
 function pct(v,s){return v==null?'—':(s&&v>0?'+':'')+v.toFixed(1)+'%'}
 function days(a,b){return (Date.parse(b)-Date.parse(a))/864e5}
 function ago(L,i){for(var j=i-1;j>=0;j--){var d=days(L[j].end,L[i].end);if(d>=350&&d<=380)return L[j];if(d>380)break}return null}
 function grow(L,i,k){var a=L[i].v[k],p=ago(L,i),b=p&&p.v[k];return a==null||b==null||b<=0?null:(a/b-1)*100}
 function turn(L,i,k){var a=L[i].v[k],p=ago(L,i),b=p&&p.v[k];return a==null||b==null||b>0?'':a>0?'흑자전환':a>b?'적자축소':'적자확대'}
 function lost(L,i,k){var a=L[i].v[k],p=ago(L,i),b=p&&p.v[k];return b>0&&a<0}
 function ratio(x,k){var a=x.v[k],b=x.v.rev;return a==null||!b||b<0?null:a/b*100}
 function spark(L,k){var p=L.map(function(x,i){return [i,x.v[k]]}).filter(function(x){return x[1]!=null});if(p.length<3)return '';
  var v=p.map(function(x){return x[1]}),a=Math.min.apply(null,v),b=Math.max.apply(null,v),n=L.length-1||1;
  return '<svg class="lf-s" viewBox="0 0 58 18" aria-hidden="true"><polyline fill="none" stroke="var(--accent)" stroke-width="1.4" points="'+p.map(function(x){return (x[0]/n*56+1).toFixed(1)+','+(b===a?9:16-(x[1]-a)/(b-a)*14).toFixed(1)}).join(' ')+'"/></svg>'}
 function chart(L,all,r){var k=r[0],W=460,H=170,b0=24,v=L.map(function(x){return x.v[k]}),ok=v.filter(function(x){return x!=null});if(!ok.length)return '';
  var hi=Math.max.apply(null,ok.concat(0)),lo=Math.min.apply(null,ok.concat(0)),s=(H-b0-22)/((hi-lo)||1),y0=16+hi*s,w=W/L.length,g='',jo=T.cur==='KRW'&&r[3]!=='e'&&r[3]!=='s'&&Math.max(hi,-lo)>=1e13;
  function tag(a){return jo?(a/1e12).toLocaleString('en-US',{minimumFractionDigits:1,maximumFractionDigits:1})+'조':num(a,r[3])}
  L.forEach(function(x,i){var a=x.v[k],cx=i*w+w/2;if(a!=null){var h=Math.max(Math.abs(a)*s,1),y=a>=0?y0-h:y0;g+='<rect x="'+(cx-w*.34).toFixed(1)+'" y="'+y.toFixed(1)+'" width="'+(w*.68).toFixed(1)+'" height="'+h.toFixed(1)+'" rx="2" fill="var(--'+(a<0?'neg':'accent')+')" opacity="'+(i===L.length-1?1:.62)+'"><title>'+esc(x.p)+' '+num(a,r[3])+'</title></rect>';
   g+='<text class="lf-v'+(L.length>8?' lf-tight':'')+'" text-anchor="middle" x="'+cx.toFixed(1)+'" y="'+(a>=0?y-4:y+h+10).toFixed(1)+'">'+tag(a)+'</text>'}
   g+='<text text-anchor="middle" x="'+cx.toFixed(1)+'" y="'+(H-6)+'">'+short(x.p)+'</text>'});
  return '<figure><figcaption>'+esc(r[1])+' <span class="lf-note">'+(r[3]==='e'?esc(T.cur)+'/주':r[3]==='s'?'백만 주':jo?'조원':unit()[1])+'</span></figcaption><svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+esc(r[1])+' 추이"><line x1="0" x2="'+W+'" y1="'+y0.toFixed(1)+'" y2="'+y0.toFixed(1)+'" stroke="var(--border)"/>'+g+'</svg></figure>'}
 function short(p){var m=/^FY\d\d(\d\d)(?: (\d)분기)?/.exec(p);return m?(m[2]?m[1]+'.'+m[2]+'Q':"'"+m[1]):esc(p)}
 function table(){
  var all=T[F.k],n=F.k==='q'?12:F.n,L=all.slice(-n),off=all.length-L.length,rows=ROWS.filter(function(r){return r[2]===F.st});
  if(!L.length)return '<p class="lf-note">이 회사는 '+(F.k==='q'?'분기':'연간')+' 자료가 없습니다.</p>';
  var last=L.length-1,h='<div class="lf-wrap"><table class="lf-t"><thead><tr><th class="lf-n">'+unit()[1]+'</th><th>추세</th>'+L.map(function(x,i){return '<th'+(i===last?' class="lf-last"':'')+'>'+esc(x.p)+'<small>'+esc(x.end.slice(0,7))+(x.s?' · '+esc(x.s):'')+'</small></th>'}).join('')+'</tr></thead><tbody>';
  rows.forEach(function(r){var k=r[0];if(!L.some(function(x){return x.v[k]!=null}))return;
   h+='<tr class="lf-m'+(BOLD.indexOf(k)>=0?' lf-b':'')+(F.sel.indexOf(k)>=0?' lf-on':'')+'" data-lf="'+k+'"><td class="lf-n">'+esc(r[1])+'</td><td>'+spark(L,k)+'</td>'+L.map(function(x,i){return '<td'+(i===last?' class="lf-last"':'')+'>'+num(x.v[k],r[3])+(x.v[k]!=null&&x.c.indexOf(k)>=0?'<span class="lf-c" title="공시된 값이 아니라 계산한 값">*</span>':'')+'</td>'}).join('')+'</tr>';
   (SUB[k]||[]).forEach(function(s){var c=L.map(function(x,i){if(s[1]==='m')return [ratio(x,k),''];var j=i+off;return lost(all,j,k)?[null,'적자전환']:[grow(all,j,k),turn(all,j,k)]});
    if(!c.some(function(x){return x[0]!=null||x[1]}))return;
    h+='<tr class="lf-r"><td class="lf-n">'+s[0]+'</td><td></td>'+c.map(function(x,i){var bad=x[0]<0||x[1]==='적자전환'||x[1]==='적자확대',cl=s[1]==='g'&&(x[0]!=null||x[1])?(bad?'lf-dn':'lf-up'):'';return '<td class="'+cl+(i===last?' lf-last':'')+'">'+(x[1]||pct(x[0],s[1]==='g'))+'</td>'}).join('')+'</tr>'})});
  return h+'</tbody></table></div>'}
 function seg(id,xs,cur){return '<span class="lf-seg">'+xs.map(function(x){return '<button type="button" data-lfset="'+id+':'+x[0]+'"'+(String(cur)===String(x[0])?' class="on" aria-pressed="true"':' aria-pressed="false"')+'>'+x[1]+'</button>'}).join('')+'</span>'}
 function chk(){return T.chk.map(function(c){return !c.of?c.n+' — 잴 자료 없음':(c.ok===c.of?'✅ ':'<span class="lf-warn">⚠️ </span>')+esc(c.n)+' '+c.ok+'/'+c.of+(c.bad.length?'<span class="lf-warn"> 어긋남: '+esc(c.bad.slice(0,4).join(', '))+'</span>':'')}).join(' · ')}
 function draw(){var b=$('si-lf-body');if(!b||!T)return;var L=T[F.k].slice(-(F.k==='q'?12:F.n)),R={};ROWS.forEach(function(r){R[r[0]]=r});
  b.innerHTML='<div class="lf-bar">'+seg('k',[['a','연간'],['q','분기']],F.k)+seg('st',[['is','손익'],['bs','재무상태'],['cf','현금흐름']],F.st)+(F.k==='a'?seg('n',[[5,'5년'],[10,'10년']],F.n):'')+'</div>'
   +'<div class="lf-ch">'+F.sel.map(function(k){return R[k]?chart(L,T[F.k],R[k]):''}).join('')+'</div>'+table()
   +'<p class="lf-note">줄을 누르면 차트에 올라갑니다(두 개까지). <span class="lf-c">*</span> 는 공시된 값이 아니라 계산한 값입니다. 증가율은 1년 전 같은 기간과 비교합니다.</p>'
   +'<p class="lf-note">검산: '+chk()+'</p><p class="lf-note">'+T.note.map(esc).join('<br>')+(T.note.length?'<br>':'')+'출처: '+esc(T.src)+' · 받은 때 '+esc(T.when)+(T.stale?' · <span class="lf-warn">새로 받지 못해 옛 자료를 보여 줍니다('+esc(T.stale)+')</span>':'')+'</p>';
  var w=b.querySelector('.lf-wrap');if(w)w.scrollLeft=w.scrollWidth}
 function load(){var st=$('si-lf-status');if(T){draw();if(st)st.style.display='none';return}if(busy||!tkr())return;busy=true;if(st)st.textContent='공시 원본을 받는 중… (처음이면 5~30초)';
  fetch(base()+'api/longfin?ticker='+encodeURIComponent(tkr()),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){busy=false;var s=$('si-lf-status');
   if(!j.ok){if(s)s.textContent='재무 자료를 불러오지 못했습니다: '+(j.error||'')+' · 탭을 다시 누르면 다시 받습니다.';return}T=j.t;if(!T.a.length&&T.q.length)F.k='q';draw();if(s)s.style.display='none'})
  .catch(function(){busy=false;var s=$('si-lf-status');if(s)s.textContent='재무 자료를 불러오지 못했습니다. 탭을 다시 눌러 주십시오.'})}
 document.addEventListener('click',function(e){var c=e.target.closest;if(!c)return;
  if(e.target.id==='si-lf-cmp'){e.preventDefault();if(tkr())location.href=base()+'compare.html#add='+encodeURIComponent(tkr());return}
  if(e.target.closest('.si-tab[data-pane="si-longfin"]')){setTimeout(load,30);return}
  var s=e.target.closest('[data-lfset]');if(s){var a=s.getAttribute('data-lfset').split(':');F[a[0]]=a[0]==='n'?+a[1]:a[1];if(a[0]==='st')F.sel={is:['rev','op'],bs:['inv','eq'],cf:['ocf','fcf']}[a[1]];draw();return}
  var r=e.target.closest('tr[data-lf]');if(r){var k=r.getAttribute('data-lf'),i=F.sel.indexOf(k);if(i>=0)F.sel.splice(i,1);else{F.sel.push(k);if(F.sel.length>2)F.sel.shift()}var y=$('si-lf-body').querySelector('.lf-wrap').scrollLeft;draw();$('si-lf-body').querySelector('.lf-wrap').scrollLeft=y}});
 var p=$('si-longfin');if(p&&p.classList.contains('active'))setTimeout(load,60);
})();
"""


def js() -> str:
    d = lambda x: json.dumps(x, ensure_ascii=False)                                         # noqa: E731
    return (JS.replace("/*ROWS*/", d(ROWS)).replace("/*SUB*/", d(SUB)).replace("/*BOLD*/", d(sorted(BOLD))))


def pane() -> str:
    """종목 화면에 끼우는 탭 내용(자료는 탭을 열 때 받는다)."""
    return ("<div class=\"si-pane\" id=\"si-longfin\"><style>" + CSS + "</style><div class=\"si-section\"><div class=\"si-section-title\">긴 재무 — 연간 10년 · 분기 12개 <a href=\"#\" id=\"si-lf-cmp\" class=\"lf-note\">⚖️ 다른 회사와 비교</a></div>"
            "<div id=\"si-lf-status\" class=\"lf-note\">탭을 열면 불러옵니다…</div><div id=\"si-lf-body\"></div></div><script>" + js() + "</script></div>")


def api(ticker: str) -> dict:
    from datetime import datetime, timedelta, timezone

    from bot import longfin
    try:
        t = dict(longfin.get(ticker))
    except LookupError as exc:
        return {"ok": False, "error": str(exc)}
    t["when"] = datetime.fromtimestamp(t["at"], timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    return {"ok": True, "t": t}
