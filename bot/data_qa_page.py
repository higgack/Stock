"""💬 자료 질문란 화면 — `ask.html`. 답은 대시보드 서버가 만든다(`bot.data_qa`)."""
from __future__ import annotations

import html

from bot import chain_page as cp

PAGE = "ask.html"
EX = ("메모리 사이클은 지금 어디쯤이고 무엇이 꺾이면 조심해야 하나", "삼성전기에 대해 내가 모아 둔 것을 다 정리하면", "하이브리드 본딩은 누가 앞서 있고 최근 무엇이 바뀌었나", "지금 시장은 과열인가, 유동성은 어떤가", "최근 목표가가 많이 오른 회사와 그 까닭", "한국 수출에서 요즘 가장 빨리 느는 품목과 관련 회사",
      "AI 데이터센터 전력 쪽에서 실제 매출이 나는 한국 회사", "여러 AI 에이전트가 함께 쓰는 회사는 어디인가")

CSS = """
.ask textarea{width:100%;min-height:74px;padding:11px 14px;font:inherit;font-size:15px;color:var(--text);background:var(--card);border:1px solid var(--border);border-radius:10px;resize:vertical}
.ask textarea:focus{outline:2px solid var(--accent);outline-offset:-1px}
.go{display:flex;gap:12px;align-items:center;margin:8px 0 12px;flex-wrap:wrap}
.go button{border:0;border-radius:8px;background:var(--accent);color:var(--card);font:inherit;font-weight:650;padding:8px 18px;cursor:pointer}
.go button:disabled{opacity:.5;cursor:default}
.ex{display:flex;gap:6px;flex-wrap:wrap}
.ex button{border:1px solid var(--border);border-radius:999px;background:none;color:var(--text);font:inherit;font-size:12.5px;padding:4px 11px;cursor:pointer;text-align:left}
.qa{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:12px 16px;margin-bottom:10px}
.qa summary{cursor:pointer;font-weight:650;color:var(--strong);font-size:15px;line-height:1.5}
.qa summary small{font-weight:400;color:var(--muted);margin-left:8px;white-space:nowrap}
.qa p{line-height:1.7;margin:10px 0;max-width:78ch}.qa ul{margin:0 0 10px;padding-left:20px;color:var(--muted);font-size:13px}
.rf{display:inline-block;min-width:18px;text-align:center;font-size:11px;font-weight:650;border-radius:5px;padding:0 4px;margin-left:3px;background:var(--sel);color:var(--accent);text-decoration:none}
.nr{font-size:11.5px;color:var(--hot)}
.srcs{display:grid;gap:4px;border-top:1px solid var(--row);padding-top:10px;font-size:13px}.srcs small{color:var(--muted);margin-left:8px}
.nl{color:var(--text)}
.del{border:0;background:none;color:var(--muted);font:inherit;font-size:12.5px;cursor:pointer;padding:0;text-decoration:underline}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 쓰는 법</summary><ul>
<li><b>답의 바탕은 세 묶음</b>입니다. 웹 검색은 하지 않습니다.<br>
① <b>숫자</b> — 한국 수출 · 대만 월매출 · 메모리 사이클 · AI 5단 · 휴머노이드 · 산업분석 · 에이전트 겹침 · 소비 트렌드 · 발표 결과 · 증권사 목표가 · 내 노트. 질문에 한국·미국 종목이 있으면 시세, 최근 30일 공시, NOAH 분석을 더합니다.<br>
② <b>다른 모든 주식 화면의 글</b> — 메인 · 종목분석 · DART · 밸류체인 · 유동성 · 물가 · 시장타이밍 · Daily Byte · 공급망 트래커 · 보유종목 News · 수출입 · 전문가뷰 등. 새 화면을 만들면 저절로 들어갑니다. 지난달 이전 글은 화면에서 접혀 따로 저장되므로 빠집니다.<br>
③ <b>지식그래프</b> — Archive(원문) · Note · Wiki · 관계 · Links · 지난 Q&amp;A · 언급 수, 그리고 텔레그램·X 채널 글(10일)과 블로그(60일). 읽기만 하고 아무것도 고치지 않습니다. Universe는 위 자료를 그림으로 묶은 화면이라 따로 읽지 않습니다.</li>
<li><b>빼 둔 것</b>: 자산·가계부는 개인 금액이라 AI에게 보내지 않습니다. 부동산도 주식 자료가 아니라 뺐습니다.</li>
<li>문단 끝 <b>번호</b>를 누르면 그 자료의 화면이나 원문으로 갑니다. 주소가 없는 자료(위키·관계 등)는 이름과 날짜만 적습니다. 번호가 없는 문단은 근거를 대지 못한 것입니다.</li>
<li>답에 적힌 숫자는 코드가 자료와 다시 맞춰 봅니다. 자료에 그대로 없는 숫자는 답 아래에 따로 적습니다.</li>
<li>모아 둔 것에 없으면 없다고 답합니다. 새 뉴스나 전망이 필요하면 전문가뷰의 질문란을 쓰십시오.</li>
<li>회사·품목 이름을 정확히 적을수록 자료를 잘 찾습니다. 바로 앞 질문과 답은 이어지는 질문에 함께 쓰입니다.</li>
<li>답은 Claude 구독 한도로 만들고, 막히면 Gemini가 대신합니다(이때만 요금). 최근 100개까지 남깁니다.</li></ul></details>"""

JS = r"""
(function(){'use strict';
var $=function(i){return document.getElementById(i)},ta=$('q'),btn=$('send'),msg=$('msg'),list=$('list'),timer=null;
function load(){fetch('api/data_qa',{credentials:'include',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
  if(!d.ok){list.textContent='질문 목록을 받지 못했습니다: '+(d.error||'');return}
  if(list.getAttribute('data-raw')!==d.html){var open={},old=list.querySelectorAll('details[data-id]');old.forEach(function(x){open[x.getAttribute('data-id')]=x.open});
   list.innerHTML=d.html||'<p class="empty">아직 질문이 없습니다. 위에 적거나 예시를 눌러 보십시오.</p>';list.setAttribute('data-raw',d.html);
   list.querySelectorAll('details[data-id]').forEach(function(x){var i=x.getAttribute('data-id');if(i in open)x.open=open[i]})}
  clearTimeout(timer);if(d.running>0)timer=setTimeout(load,4000)
 }).catch(function(){if(!list.getAttribute('data-raw'))list.textContent='질문 목록을 받지 못했습니다(대시보드 서버 응답 없음).';clearTimeout(timer);timer=setTimeout(load,15000)})}
function post(p,b){return fetch(p,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(function(r){return r.json()})}
function send(){var q=ta.value.trim();if(!q||btn.disabled)return;btn.disabled=true;msg.textContent='보내는 중입니다.';
 post('api/data_ask',{q:q}).then(function(d){if(d.ok){ta.value='';msg.textContent='접수했습니다. 화면을 닫아도 저장됩니다.';load()}else msg.textContent=d.error||'접수하지 못했습니다'}).catch(function(){msg.textContent='접수하지 못했습니다(대시보드 서버 응답 없음)'}).then(function(){btn.disabled=false})}
btn.addEventListener('click',send);ta.addEventListener('keydown',function(ev){if((ev.ctrlKey||ev.metaKey)&&ev.key==='Enter')send()});
document.addEventListener('click',function(ev){var b=ev.target.closest('[data-ex]');if(b){ta.value=b.textContent;ta.focus();return}
 b=ev.target.closest('[data-del]');if(b&&confirm('이 질문과 답을 지울까요?'))post('api/data_qa_delete',{id:b.getAttribute('data-del')}).then(function(d){msg.textContent=d.ok?'지웠습니다':(d.error||'지우지 못했습니다');load()}).catch(function(){msg.textContent='지우지 못했습니다'})});
load();
})();
"""


def render() -> str:
    ex = "".join(f"<button type='button' data-ex='1'>{html.escape(x)}</button>" for x in EX)
    return cp.shell("💬 자료 질문", (f"<h1>💬 자료 질문</h1><p class='sub'>모든 주식 화면과 지식그래프에 모아 둔 자료에게 묻습니다. 답마다 어느 자료를 썼는지 번호로 적습니다</p>{GUIDE}"
                                 f"<div class='card ask'><textarea id='q' maxlength='500' aria-label='질문' placeholder='예: 대만 월매출로 보면 삼성전기는 어떤가'></textarea><div class='go'><button type='button' id='send'>묻기</button><span id='msg' class='note' aria-live='polite'></span></div><div class='ex'>{ex}</div></div>"
                                 f"<div id='list'><p class='empty'>불러오는 중입니다.</p></div><script>{JS}</script>"), CSS)


def regenerate() -> bool:
    return cp.save(PAGE, render())
