"""🔔 조건 알림 화면 — `alerts.html` 과 그 화면이 묻는 `/api/watch*`.

껍데기만 파일로 굽고 목록·지금 값은 열 때 API 가 읽어 준다(등록은 텔레그램 `/watch` 와 같은 파일 — `bot.watchlist`).
"""
from __future__ import annotations

import logging

log = logging.getLogger("bot.alerts_page")
PAGE = "alerts.html"
HIST_MAX = 30
NO_CHAT = "알림을 받을 텔레그램 채팅이 아직 없습니다. 봇과의 개인 대화에서 /dart_alert on 을 한 번 보내 주십시오."

CSS = """
.al-box{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:14px 16px;margin:0 0 16px}
.al-box h2{font-size:15px;margin:0 0 10px}
.al-form{display:flex;gap:8px}
.al-form input{flex:1;min-width:0;padding:10px 12px;font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--border-input);border-radius:var(--radius-sm)}
.al-btn{padding:0 16px;min-height:40px;font:inherit;font-weight:600;color:var(--accent-on);background:var(--accent);border:0;border-radius:var(--radius-sm);cursor:pointer}
.al-btn:disabled{opacity:.55;cursor:default}
.al-chips{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 0}
.al-chip{padding:5px 10px;font:inherit;font-size:12.5px;color:var(--fg-soft);background:var(--surface-2);border:1px solid var(--border);border-radius:999px;cursor:pointer}
.al-msg{margin:10px 0 0;font-size:13.5px;min-height:1.2em}
.al-row{display:flex;gap:10px;align-items:baseline;padding:10px 0;border-top:1px solid var(--border)}
.al-row:first-of-type{border-top:0}
.al-main{flex:1;min-width:0}
.al-main b{font-weight:600}
.al-main small{display:block;color:var(--fg-soft);font-size:12.5px;margin-top:2px}
.al-now{white-space:nowrap;font-variant-numeric:tabular-nums}
.al-hit{color:var(--al-hot);font-weight:600}
.al-x{font:inherit;font-size:12.5px;color:var(--fg-soft);background:none;border:0;cursor:pointer;padding:4px 6px}
.al-fold summary{cursor:pointer;font-size:15px;font-weight:700}
.al-fold summary small{font-weight:400;font-size:12.5px;color:var(--fg-soft)}
.al-empty{color:var(--fg-soft);margin:0}
.al-sw{display:flex;gap:8px;align-items:center;padding:6px 0;cursor:pointer}
.al-box li{margin:3px 0;font-size:13.5px}
.al-box ul{margin:6px 0 0;padding-left:18px}
:root{--al-hot:#b3261e}
:root[data-theme="dark"]{--al-hot:#ff8a80}
@media (max-width:560px){.al-row{flex-wrap:wrap}.al-now{order:3;width:100%}}
"""

GUIDE = """<details class="al-box"><summary>ℹ️ 어떤 조건을 걸 수 있나</summary><ul>
<li><b>주가·PER·영업이익률</b> — 삼성전자 주가 100000 위 · NVDA PER 30 아래 · SK하이닉스 영업이익률 70% 아래(최근 분기)</li>
<li><b>한국 수출</b> — D램 수출 증가율 100% 아래 · 초대형 변압기 수출 2개월 연속 감소(전년 같은 달 대비)</li>
<li><b>대만 월매출</b> — TSMC 월매출 증가율 20% 아래 · 서버·PC 조립 월매출 2개월 연속 감소</li>
<li><b>매크로</b> — 환율 1500 위 · WTI 60 아래 · 미국10년 5 위 · VIX 30 위</li>
<li>30분마다 확인하고, 조건에 <b>처음 닿는 순간 한 번</b> 텔레그램으로 알립니다. 벗어났다가 다시 닿으면 또 알립니다. AI 를 쓰지 않아 비용이 없습니다.</li>
<li>공급망 단계는 매출 비중 90% 넘게 발표한 달만 봅니다. 발표가 덜 끝난 달로 울리지 않습니다.</li>
<li>텔레그램에서도 같습니다: <code>/watch 환율 1500 위</code> · 목록 <code>/watchlist</code> · 삭제 <code>/unwatch id</code></li></ul></details>"""

JS = r"""
(function(){
var $=function(s){return document.querySelector(s)},msg=$('#al-msg');
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function call(path,body){return fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'}).then(function(r){return r.json()})}
function down(){return '대시보드 서버가 응답하지 않습니다. 잠시 뒤 다시 시도해 주십시오.'}
function draw(d){
 if(!d.ok){$('#al-list').innerHTML='<p class="al-empty">'+esc(d.why)+'</p>';return}
 $('#al-list').innerHTML=d.rows.length?d.rows.map(function(r){
  return '<div class="al-row"><div class="al-main"><b>'+esc(r.text)+'</b><small>'+esc(r.sub)+'</small></div><div class="al-now'+(r.hit?' al-hit':'')+'">'+esc(r.now)+(r.hit?' · 닿음':'')+'</div><button class="al-x" data-del="'+esc(r.id)+'" aria-label="'+esc(r.text)+' 삭제">삭제</button></div>'}).join(''):'<p class="al-empty">아직 건 조건이 없습니다. 위 칸에 한 문장으로 적어 보십시오.</p>';
 $('#al-auto').innerHTML=d.auto.map(function(a){return '<label class="al-sw"><input type="checkbox" data-auto="'+esc(a.k)+'"'+(a.on?' checked':'')+'> <span>'+esc(a.name)+'</span></label>'}).join('');
 $('#al-hist').innerHTML=d.hist.length?d.hist.map(function(h){return '<div class="al-row"><div class="al-main">'+esc(h.text)+'<small>'+esc(h.at)+'</small></div><button class="al-x" data-hdel="'+esc(h.id)+'" aria-label="'+esc(h.text)+' 기록 지우기">지우기</button></div>'}).join(''):'<p class="al-empty">아직 울린 알림이 없습니다.</p>';
 $('#al-hn').textContent=d.hist.length?d.hist_n+'건 · 최근 '+d.hist[0].at+(d.hist_n>d.hist.length?' · 최근 '+d.hist.length+'건만 표시':''):'없음';
 $('#al-chat').textContent=d.chat||'';$('#al-chat').hidden=!d.chat;
}
function load(){return call('api/watch').then(draw).catch(function(){$('#al-list').innerHTML='<p class="al-empty">'+down()+'</p>'})}
function add(){
 var i=$('#al-in'),b=$('#al-go'),t=i.value.trim();if(!t||b.disabled)return;
 b.disabled=true;msg.textContent='지금 값을 확인하는 중입니다…';
 call('api/watch_add',{text:t}).then(function(d){msg.textContent=d.ok?d.msg:d.why;if(d.ok){i.value='';return load()}}).catch(function(){msg.textContent=down()}).then(function(){b.disabled=false});
}
$('#al-form').addEventListener('submit',function(e){e.preventDefault();add()});
document.addEventListener('click',function(e){
 var c=e.target.closest('[data-ex]'),x=e.target.closest('[data-del]'),h=e.target.closest('[data-hdel]');
 if(c){$('#al-in').value=c.textContent;$('#al-in').focus()}
 if(h){h.disabled=true;$('#al-hmsg').textContent='';call('api/watch_hist_del',{id:h.getAttribute('data-hdel')}).then(function(d){$('#al-hmsg').textContent=d.ok?'':d.why;return load()}).catch(function(){h.disabled=false;$('#al-hmsg').textContent=down()})}
 if(x&&confirm('이 조건을 지울까요?'))call('api/watch_del',{id:x.getAttribute('data-del')}).then(function(d){msg.textContent=d.ok?'지웠습니다.':d.why;return load()}).catch(function(){msg.textContent=down()});
});
document.addEventListener('change',function(e){
 var a=e.target.getAttribute&&e.target.getAttribute('data-auto');if(!a)return;
 call('api/watch_auto',{kind:a,on:e.target.checked}).then(function(d){msg.textContent=d.ok?(e.target.checked?'켰습니다.':'껐습니다.'):d.why;if(!d.ok)load()}).catch(function(){msg.textContent=down();load()});
});
load();
})();
"""


def render() -> str:
    import html
    from bot.dashboard import _DETAIL_CSS, _THEME_JS
    from bot.watch_data import EXAMPLES
    chips = "".join(f"<button type='button' class='al-chip' data-ex='1'>{html.escape(e)}</button>" for e in EXAMPLES)
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>🔔 조건 알림</title><script>{_THEME_JS}</script><style>{_DETAIL_CSS}{CSS}</style></head><body><div class='wrap'>"
            "<div class='nav'><a href='market.html'>🌍 홈</a> · <a href='tw_revenue.html'>💹 대만 월매출</a> · <a href='trade/export_flow.html'>🌏 한국 수출</a> · "
            "<a href='paper.html'>🔔 워치리스트</a></div><h1>🔔 조건 알림</h1>"
            "<p class='sub'>생각이 바뀔 숫자를 미리 정해 두면, 닿는 순간 텔레그램으로 알려 드립니다.</p>"
            "<section class='al-box'><h2>조건 걸기</h2><form class='al-form' id='al-form'><input id='al-in' maxlength='120' autocomplete='off' "
            "placeholder='예: SK하이닉스 영업이익률 70% 아래' aria-label='조건'><button class='al-btn' id='al-go'>걸기</button></form>"
            f"<div class='al-chips'>{chips}</div><p class='al-msg' id='al-msg' role='status'></p><p class='al-msg al-hit' id='al-chat' hidden></p></section>"
            "<section class='al-box'><h2>지켜보는 조건</h2><div id='al-list'><p class='al-empty'>불러오는 중입니다…</p></div></section>"
            "<section class='al-box'><h2>자동 요약</h2><p class='al-empty'>새 자료가 나오면 조건 없이도 보냅니다. 보유·관심종목과 이어지는 것이 맨 위에 옵니다.</p>"
            "<div id='al-auto'></div></section><details class='al-box al-fold'><summary>울린 기록 <small id='al-hn'></small></summary><p class='al-msg' id='al-hmsg' role='status'></p><div id='al-hist'></div></details>"
            f"{GUIDE}</div><script>{JS}</script></body></html>")


def regenerate() -> None:
    from bot.dashboard import ARCHIVE_ROOT
    from bot.update_key import write_text_if_changed
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    write_text_if_changed(ARCHIVE_ROOT / PAGE, render())


# ── API ──────────────────────────────────────────────────────────────
def _row(w: dict) -> dict:
    from bot import watch_data as wd
    c, st = w["data"], w.get("state") or {}
    v = st.get("v")
    sub = f"{wd.when(st.get('asof', ''))} 기준 · 확인 {st.get('tried', '')[5:16].replace('T', ' ')}" if v is not None else "아직 값을 읽지 못했습니다"
    if st.get("why"):
        sub += f" · ⚠️ {st['why']}"
    return {"id": w["id"], "text": c["text"], "now": wd.show(c, v) if v is not None else "—", "hit": bool(st.get("fired")), "sub": sub}


def api_list() -> dict:
    from bot import data_digest as dd
    from bot import watchlist as wl
    ws = wl.all_watches()
    old = [{"id": w["id"], "text": f"{w.get('ticker')} {' '.join(w.get('conditions') or [])}", "now": "", "hit": bool(w.get("fired")), "sub": "기호 조건 · 30분마다 확인"}
           for w in ws if not w.get("data")]
    hist = [a for a in wl.load_alerts(100_000) if isinstance(a, dict)]
    off = set(dd.load_state().get("off") or [])
    return {"ok": True, "rows": [_row(w) for w in ws if w.get("data")] + old, "auto": [{"k": k, "name": n, "on": k not in off} for k, n in dd.KINDS.items()],
            "hist_n": len(hist), "hist": [{"id": wl.alert_id(a), "at": str(a.get("ts") or "")[:16].replace("T", " "), "text": f"{a.get('ticker') or ''} {' · '.join(a.get('hits') or [])}".strip()} for a in hist[:HIST_MAX]],
            "chat": "" if dd.chat() else NO_CHAT}


def api_post(path: str, p: dict) -> dict:
    import re
    from bot import data_digest as dd
    from bot import watch_data as wd
    from bot import watchlist as wl
    if path == "/api/watch_add":
        to = dd.chat()
        if not to:
            return {"ok": False, "why": NO_CHAT}
        return {"ok": True, "msg": re.sub(r"<[^>]+>", "", wd.added_text(wl.add_sentence(str(p.get("text") or ""), to)))}
    if path == "/api/watch_del":
        w = next((x for x in wl.all_watches() if x.get("id") == str(p.get("id") or "")), None)
        n = wl.remove_watch(w["chat_id"], w["id"]) if w else 0
        return {"ok": bool(n)} | ({} if n else {"why": "이미 지워진 조건입니다."})
    if path == "/api/watch_hist_del":
        n = wl.remove_alert(str(p.get("id") or ""))
        return {"ok": bool(n)} | ({} if n else {"why": "이미 지워진 기록입니다."})
    dd.set_on(str(p.get("kind") or ""), p.get("on") is True)
    return {"ok": True}
