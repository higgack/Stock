"""🔁 메모리 사이클 화면 — `memory_cycle.html`. 자료와 판정은 `bot.memory_cycle`."""
from __future__ import annotations

import html

from bot import chain_page as cp
from bot import memory_cycle as mc
from bot.ideas import CSS as BOX
from bot.ideas import panel
from bot.period import span

PAGE = "memory_cycle.html"
e = html.escape
KIND = {"확장": "up", "둔화": "slow", "위축": "dn", "회복": "rec", "엇갈림": "mix"}

CSS = """
.mv{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:center}
.mv .w{font-size:30px;font-weight:750;padding:12px 20px;border-radius:14px}
.mv p{margin:3px 0;line-height:1.6}
.ph0,.p-up,.p-slow,.p-dn,.p-rec,.p-mix{display:inline-block;border-radius:6px;padding:1px 8px;font-size:12px;font-weight:650;white-space:nowrap}
.p-up{background:#e5484d22;color:var(--up)}.p-slow{background:#e0a03022;color:var(--hot)}.p-dn{background:#3b82f622;color:var(--down)}.p-rec{background:#2f9e6e26;color:#2f9e6e}.p-mix,.ph0{background:#8882;color:var(--muted)}
.wheel{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0 0}
.wheel div{border:1px solid var(--border);border-radius:10px;padding:9px 11px;min-width:0}
.wheel b{display:block;font-size:20px;color:var(--strong)}
.wheel small{color:var(--muted);line-height:1.45;display:block}
.pick{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.pick button{border:1px solid var(--border);border-radius:999px;background:none;color:var(--text);font:inherit;font-size:12.5px;padding:4px 11px;cursor:pointer}
.pick button.on{border-color:var(--accent);color:var(--accent);font-weight:650}
.mch{width:100%;height:230px;display:block}
.mch text{fill:var(--muted);font-size:11px}
.mch .z{stroke:var(--muted);stroke-dasharray:3 3}
.mch .l{fill:none;stroke:var(--accent);stroke-width:2}
.mch .c{stroke:var(--muted);stroke-width:1}
.b-확장{fill:#e5484d22}.b-둔화{fill:#e0a0302e}.b-위축{fill:#3b82f626}.b-회복{fill:#2f9e6e2e}
.ref{color:var(--muted);font-size:12px}
@media(max-width:640px){.mv{grid-template-columns:1fr;gap:8px}.mv .w{justify-self:start;font-size:24px;padding:8px 14px}.wheel{grid-template-columns:1fr 1fr}.sg td.l,.sg th.l{display:none}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>국면은 <b>높이</b>(작년보다 많은가)와 <b>방향</b>(최근 석 달의 전년비가 그 앞 석 달보다 빨라졌나) 두 가지로만 정합니다. <b>확장</b> 많고 빨라짐 · <b>둔화</b> 많지만 느려짐 · <b>위축</b> 적고 나아지지 않음 · <b>회복</b> 적지만 나아짐. 3%p 안쪽의 움직임은 '그대로'로 봅니다.</li>
<li>판정은 단가·수출·대만·회사 신호 가운데 <b>3분의 2가 같은 국면</b>일 때만 이름을 붙입니다. 아니면 '엇갈림'입니다. 회색 '참고' 신호는 판정에 넣지 않습니다.</li>
<li><b>수출 단가</b>는 금액 ÷ 무게입니다. 계약 가격이나 현물 가격이 아닙니다. HBM처럼 비싼 제품이 많이 나가도 오릅니다.</li>
<li>한국 수출은 관세청 확정치(다음 달 중순), 대만은 매달 10일 무렵 회사 발표, 회사 실적은 분기 공시입니다. 신호마다 기준 달이 다릅니다.</li>
<li><b>회사</b>의 국면은 매출 전년비와 영업이익률이 앞 분기보다 올랐는지로 정합니다. 삼성전자는 회사 전체 숫자라 판정에서 뺐습니다.</li>
<li><b>재고 부담</b>은 재고 ÷ 분기 매출입니다. 1.0이면 한 분기 매출만큼 재고가 쌓여 있다는 뜻입니다(재고는 원가, 매출은 판매가라 회사끼리보다 같은 회사의 변화를 보십시오).</li>
<li><b>지난 사이클</b>은 석 달 전년비가 플러스였던 구간입니다. 두 달 이하의 끊김은 이어진 것으로 봅니다. 사례가 몇 번뿐이라 평균처럼 쓰면 안 됩니다.</li>
<li><b>TSMC 월매출</b>은 메모리가 아닌 파운드리(위탁생산) 매출입니다. 메모리와 비메모리가 같이 가는지 견주려고 넣었고 판정에는 쓰지 않습니다. 대만달러 기준이라 환율 변화가 섞입니다.</li>
<li><b>현물 가격</b>은 트렌드포스가 날마다 공개하지만, 약관이 프로그램으로 가져가는 것을 금지해 여기에 싣지 않고 위에 링크만 둡니다. 매수·매도 신호가 아닙니다.</li></ul></details>"""

JS = r"""
(function(){'use strict';
var D=JSON.parse(document.getElementById('data').textContent).ch,i=0,box=document.getElementById('ch'),rd=document.getElementById('rd');
function f(v){return (v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1)+'%'}
function ym(m){return m.slice(0,4)+'년 '+(+m.slice(5))+'월'}
function draw(at){var s=D[i],h=s.h,W=Math.max(320,box.clientWidth||900),H=230,L=44,R=8,T=10,B=22;if(!h.length){box.innerHTML='';rd.textContent='추이를 그릴 자료가 없습니다.';return}
 var v=h.map(function(x){return x[1]}),hi=Math.max(20,Math.max.apply(0,v)),lo=Math.min(-20,Math.min.apply(0,v)),x=function(k){return L+(W-L-R)*(h.length<2?.5:k/(h.length-1))},y=function(a){return T+(H-T-B)*(hi-a)/(hi-lo)},o='',k,w=(W-L-R)/Math.max(1,h.length-1);
 for(k=0;k<h.length;k++)if(h[k][2])o+='<rect class="b-'+h[k][2]+'" x="'+(x(k)-w/2).toFixed(1)+'" y="'+T+'" width="'+(w+.6).toFixed(1)+'" height="'+(H-T-B)+'"/>';
 [hi,0,lo].forEach(function(a){o+='<text x="'+(L-6)+'" y="'+(y(a)+4)+'" text-anchor="end">'+Math.round(a)+'%</text>'});
 o+='<line class="z" x1="'+L+'" x2="'+(W-R)+'" y1="'+y(0)+'" y2="'+y(0)+'"/><polyline class="l" points="'+h.map(function(p,k){return x(k).toFixed(1)+','+y(p[1]).toFixed(1)}).join(' ')+'"/>';
 h.forEach(function(p,k){if(p[0].slice(5)==='01'&&(h.length<60||+p[0].slice(0,4)%2===0))o+='<text x="'+x(k)+'" y="'+(H-6)+'" text-anchor="middle">'+p[0].slice(0,4)+'</text>'});
 if(at==null)at=h.length-1;o+='<line class="c" x1="'+x(at)+'" x2="'+x(at)+'" y1="'+T+'" y2="'+(H-B)+'"/>';
 box.innerHTML='<svg class="mch" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+s.n+' 석 달 전년비 추이">'+o+'</svg>';
 rd.innerHTML='<b>'+s.n+'</b> '+ym(h[at][0])+' 석 달 전년비 <b>'+f(h[at][1])+'</b> '+(h[at][2]||'국면 판정 전');
 box.firstChild.onpointermove=function(ev){var b=box.getBoundingClientRect(),p=(ev.clientX-b.left)*W/b.width,k=Math.round((p-L)/(W-L-R)*(h.length-1));k=Math.max(0,Math.min(h.length-1,k));if(k!==at)draw(k)}}
document.addEventListener('click',function(ev){var b=ev.target.closest('[data-i]');if(!b)return;i=+b.getAttribute('data-i');document.querySelectorAll('[data-i]').forEach(function(x){x.classList.toggle('on',x===b)});draw()});
window.addEventListener('resize',function(){draw()});if(D.length)draw();
})();
"""


def _p(v: float | None, unit: str = "%") -> str:
    return "<span class='flat'>—</span>" if v is None else f"<span class='{'up' if v > 0 else 'down' if v < 0 else 'flat'}'>{v:+,.1f}{unit}</span>"


def _ph(p: str) -> str:
    return f"<span class='p-{KIND[p]}'>{p}</span>" if p in KIND else "<span class='ph0'>판정 불가</span>"


def _ym(m: str) -> str:
    return f"{m[2:4]}년 {int(m[5:])}월"


def _money(v: float, unit: str) -> str:
    if unit == "달러":
        return f"{v / 1e8:,.1f}억 달러"
    if unit == "달러/kg":
        return f"kg당 {v:,.0f}달러"
    return f"{v / 1e5:,.0f}억 대만달러"


def _n(v: float | None, tail: str = "") -> str:
    return "—" if v is None else f"{v:,.1f}{tail}" if tail else f"{v:,.2f}"


def render(d: dict) -> str:
    v = d["verdict"]
    lead = f"<div class='mv'><span class='w p-{KIND.get(v, 'mix')}'>{e(v or '판정 보류')}</span><div><p><b>{e(mc.MEAN[v])}</b></p><p class='ref'>판정에 쓰는 신호 {d['of']}개 가운데 읽은 것 {d['n']}개</p></div></div>"
    say = {"확장": "작년보다 많고 빨라짐", "둔화": "작년보다 많지만 느려짐", "위축": "작년보다 적고 그대로", "회복": "작년보다 적지만 나아짐"}
    wheel = "<div class='wheel'>" + "".join(f"<div>{_ph(p)}<b>{d['cnt'][p]}개</b><small>{say[p]}</small></div>" for p in mc.PHASES) + "</div>"
    ea = d["early"]
    fast = (f"<div class='card'><div class='hd'><h2>가장 빠른 숫자</h2><small class='flat'>관세청 잠정치 · 반도체 전체</small></div><p>{_ym(ea['ym'])} {e(ea['d'])} 반도체 수출 {ea['v'] / 1e8:,.1f}억 달러, 작년 같은 기간보다 {_p(ea['y'])}</p>"
            "<p class='note'>메모리만의 숫자가 아니고, 조업일수 차이도 보정하지 않았습니다.</p></div>" if ea else "")
    rows = ""
    for s in d["sig"]:
        firm = s["g"] == "회사"
        rows += (f"<tr><td><b>{e(s['n'])}</b>{'' if s['vote'] else ' <span class=ref>참고</span>'}<small>{e(s['g'])} · {_ym(s['ym'])}{' 분기' if firm else ''}</small></td><td>{_ph(s['p'])}</td>"
                 f"<td class='l'>{'—' if s['v'] is None else _money(s['v'], s['u'])}</td><td>{_p(s['yoy'])}</td>"
                 + (f"<td>이익률 {_n(s['y3'], '%')}<small>앞 분기 {_n(s['was'], '%')}</small></td>" if firm else f"<td>{_p(s['y3'])}<small>앞 석 달 {_p(s['was'])}</small></td>") + "</tr>")
    sigs = f"<div class='card sg'><div class='hd'><h2>신호</h2></div><div class='scroll'><table><thead><tr><th>신호</th><th>국면</th><th class='l'>최근 값</th><th>전년비</th><th>석 달 전년비·이익률</th></tr></thead><tbody>{rows}</tbody></table></div></div>" if rows else ""
    ch = [{"n": s["n"], "h": s["h"]} for s in d["sig"] if s["h"]]
    first = [n for n in ("D램 수출 단가", "D램 수출액", "낸드 수출 단가", "낸드 수출액", "대만 메모리", mc.TSMC, "대만 후공정·테스트", "대만 AI 서버 조립") if any(c["n"] == n for c in ch)]
    ch = sorted((c for c in ch if c["n"] in first), key=lambda c: first.index(c["n"]))
    chart = ("<div class='card'><div class='hd'><h2>국면이 바뀌어 온 길</h2><small class='flat'>석 달 합의 전년비 · 바탕색이 국면</small></div><div class='pick'>" + "".join(f"<button type='button' data-i='{i}'{' class=on' if not i else ''}>{e(c['n'])}</button>" for i, c in enumerate(ch))
             + "</div><div class='read' id='rd'></div><div id='ch'></div></div>") if ch else ""
    cyc = ""
    for name, xs in d["cyc"].items():
        body = "".join(f"<tr><td><b>{_ym(c['start'])}{' 이전' if c['cut'] else ''} ~ {_ym(c['end']) if c['end'] else '지금'}</b></td><td>{_ym(c['peak'])}<small>{_p(c['top'])}</small></td><td>{'—' if c['cut'] else str(c['to_peak']) + '달'}</td><td>{c['after']}달{'째' if not c['end'] else ''}</td></tr>" for c in xs)
        if body:
            cyc += f"<div class='grp'>D램 {e(name)}</div><div class='scroll'><table><thead><tr><th>늘어난 구간</th><th>증가율 꼭대기</th><th>시작부터 꼭대기까지</th><th>꼭대기 뒤 이어진 기간</th></tr></thead><tbody>{body}</tbody></table></div>"
    cyc = f"<div class='card'><div class='hd'><h2>지난 사이클과 견주기</h2></div>{cyc}</div>" if cyc else ""
    pl = "".join(f"<tr><td><b>{e(p['n'])}</b></td><td>{p['v'] / 1e8:,.1f}억 달러</td><td>{_p(p['y'])}</td><td>{p['sh']}%<small>작년 {_n(p['was'], '%')}</small></td></tr>" for p in d["places"])
    pl = f"<div class='card'><div class='hd'><h2>D램이 가는 나라</h2><small class='flat'>{span(d['places'][0]['ym'])} 합계를 {span(d['places'][0]['ym'], 1)}과 비교</small></div><div class='scroll'><table><thead><tr><th>나라</th><th>금액</th><th>전년비</th><th>비중</th></tr></thead><tbody>{pl}</tbody></table></div><p class='note'>대만으로 가는 몫에는 AI 칩과 함께 포장될 HBM이 들어 있습니다. 얼마인지는 통계로 나뉘지 않습니다.</p></div>" if pl else ""
    fr = ""
    for f in d["firms"]:
        if "m" not in f:
            fr += f"<tr><td><b>{e(f['n'])}</b><small>{e(f['note'])}</small></td><td colspan='5' class='flat'>받지 못했습니다</td></tr>"
            continue
        fr += (f"<tr><td><a class='link' href='lookup/{e(f['t'])}'>{e(f['n'])}</a><small>{e(f['e'])}{' · ' + e(f['note']) if f['note'] else ''}</small></td><td>{_ph(f['p'])}</td><td>{_p(f['y'])}</td><td>{_n(f['m'], '%')}<small>앞 분기 {_n(f['pm'], '%')}</small></td>"
               f"<td>{_n(f['inv'])}<small>앞 분기 {_n(f['pinv'])}</small></td><td>{_n(f['yinv'])}</td></tr>")
    fr = f"<div class='card'><div class='hd'><h2>메모리 회사</h2><small class='flat'>분기 실적</small></div><div class='scroll'><table><thead><tr><th>회사</th><th>국면</th><th>매출 전년비</th><th>영업이익률</th><th>재고 부담</th><th>재고 부담 1년 전</th></tr></thead><tbody>{fr}</tbody></table></div></div>"
    why = "".join(f"<p class='warn'>{e(w)}</p>" for w in d["why"])
    nav = cp.tabs(PAGE) + "<p class='note'>같이 볼 자료: <a class='link' href='trade/export_flow.html'>🌏 한국 수출</a> · <a class='link' href='tw_revenue.html'>💹 대만 월매출</a> · <a class='link' href='alerts.html'>🔔 조건 알림</a> · 오늘의 현물가: <a class='link' target='_blank' rel='noopener noreferrer' href='https://www.trendforce.com/price/dram/dram_spot'>D램 ↗</a> <a class='link' target='_blank' rel='noopener noreferrer' href='https://www.trendforce.com/price/flash/flash_spot'>낸드 ↗</a></p>"
    data = cp.blob({"ch": ch, "d": {**d, "sig": [{k: x for k, x in s.items() if k != "h"} for s in d["sig"]]}})      # d 는 자료 질문란이 읽는다
    return cp.shell("🔁 메모리 사이클", (f"<h1>🔁 메모리 사이클 한 장</h1><p class='sub'>수출 단가·물량, 대만 매출, 회사 이익률로 메모리 경기가 어디쯤인지</p>{nav}{panel('memory')}{why}<div class='card'>{lead}{wheel}</div>{GUIDE}{fast}{sigs}{chart}{cyc}{fr}{pl}"
                                         f"<script id='data' type='application/json'>{data}</script><script>{JS}</script>"), CSS + BOX)


def regenerate(d: dict | None = None) -> bool:
    return cp.save(PAGE, render(d or mc.payload()))
