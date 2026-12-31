"""👁️ 전문가뷰 화면 — 저장분만 읽어 그린다(네트워크·AI 0). 본체 설명은 `bot.expert_view`."""
from __future__ import annotations

import hashlib
import html as _h
import logging
from datetime import datetime

from bot import expert_view as ev

log = logging.getLogger("bot.expert_view_page")
_GEN = "\x00GEN\x00"               # 생성 시각 자리 — 내용 비교에서 빼려고 맨 마지막에 채운다(#442)

CSS = """<style>
.xv-cmp{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin:12px 0}
.xv-cmp-c{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px;color:var(--fg);display:flex;flex-direction:column;align-items:flex-start;width:100%;font:inherit;text-align:left;cursor:pointer}
.xv-cmp-c:hover{border-color:var(--accent)}
.xv-cmp-c[aria-expanded="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.xv-more{margin-top:auto;padding-top:8px;font-size:12.5px;font-weight:600;color:var(--accent)}
.xv-card[hidden]{display:none}
.xv-who{font-size:15px;font-weight:700}
.xv-role{font-size:12.5px;color:var(--muted);margin-top:2px}
.xv-go{color:var(--accent);font-weight:600;text-decoration:none}
.xv-head{font-size:17px;font-weight:700;line-height:1.5;margin:10px 0 6px}
.xv-h2{font-size:18px;margin:26px 0 8px}
.xv-card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:18px 20px;margin:12px 0}
.xv-name{font-size:21px;font-weight:700;margin:0}
.xv-scale{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;margin:12px 0 4px;max-width:640px}
.xv-seg{text-align:center;font-size:12px;padding:6px 4px;border-radius:6px;background:var(--surface2);color:var(--muted)}
.xv-on{color:#fff;font-weight:700}
.xv-s2,.xv-s1{background:#15803d}.xv-s0{background:#64748b}.xv-s-1{background:#b45309}.xv-s-2{background:#b91c1c}
.xv-tag{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;color:#fff;margin-left:6px;vertical-align:middle}
.xv-p{font-size:15px;line-height:1.85;margin:10px 0}
.xv-sum{background:var(--surface2);border-radius:10px;padding:4px 16px;margin:12px 0}
.xv-sec{margin-top:22px;max-width:980px}
.xv-sec h3{font-size:16.5px;margin:0 0 6px}
.xv-li{font-size:14px;line-height:1.65;padding:7px 0;border-bottom:1px solid var(--border)}
.xv-li:last-child{border-bottom:none}
.xv-k{font-weight:700;margin-right:6px}
.xv-b{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:5px;background:var(--surface2);color:var(--fg);margin-left:6px;white-space:nowrap}
.xv-m{font-size:12.5px;color:var(--muted);line-height:1.6}
.xv-m a{color:var(--accent)}
.xv-fold{margin-top:12px;border-top:1px solid var(--border);padding-top:8px}
.xv-fold summary{cursor:pointer;font-size:13.5px;font-weight:600;padding:4px 0}
.xv-ev{font-size:13px;line-height:1.6;padding:7px 0;border-bottom:1px solid var(--border)}
.xv-ask{margin-top:18px;background:var(--surface2);border-radius:12px;padding:14px 16px}
.xv-ask h3{margin:0 0 4px;font-size:16px}
.xv-ta{width:100%;box-sizing:border-box;min-height:68px;resize:vertical;border:1px solid var(--border);border-radius:8px;padding:10px;font:inherit;background:var(--card);color:var(--fg);margin-top:8px}
.xv-btn{margin-top:8px;padding:9px 20px;border:none;border-radius:8px;background:var(--accent);color:var(--accent-on);font-weight:700;font-size:14px;cursor:pointer}
.xv-btn:disabled{opacity:.5;cursor:default}
.xv-msg{font-size:13px;margin-left:10px}
.xv-qa{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:10px 14px;margin-top:10px}
.xv-qa summary{cursor:pointer;font-weight:600;font-size:14px;line-height:1.5}
.xv-del{float:right;border:none;background:none;color:var(--muted);cursor:pointer;font-size:13px}
@media (max-width:760px){.xv-seg{font-size:10.5px;padding:6px 1px}.xv-card{padding:14px}}
</style>"""

JS = """<script>
(function(){
  var timers = {};
  function load(box){
    var key = box.getAttribute('data-xv'), list = box.querySelector('.js-xv-list');
    fetch('api/expert_qa?expert=' + encodeURIComponent(key), {cache:'no-store'})
      .then(function(r){ return r.json(); })
      .then(function(d){
        if (!d.ok) { list.textContent = '질문 목록을 받지 못했습니다: ' + (d.error || ''); return; }
        var open = {};
        list.querySelectorAll('details[data-done]').forEach(function(x){ open[x.getAttribute('data-id')] = x.open; });
        if (list.getAttribute('data-raw') !== d.html) {
          list.innerHTML = d.html; list.setAttribute('data-raw', d.html);
          list.querySelectorAll('details[data-id]').forEach(function(x){
            var id = x.getAttribute('data-id'); if (id in open) x.open = open[id]; });
        }
        if (d.cost) { var c = document.getElementById('xv-cost'); if (c) c.textContent = d.cost; }
        clearTimeout(timers[key]);
        if (d.running > 0) timers[key] = setTimeout(function(){ load(box); }, 5000);
      })
      .catch(function(){
        if (!list.getAttribute('data-raw')) list.textContent = '질문 목록을 받지 못했습니다(대시보드 서버 응답 없음).';
        clearTimeout(timers[key]); timers[key] = setTimeout(function(){ load(box); }, 15000);
      });
  }
  function post(path, body){
    return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)})
      .then(function(r){ return r.json(); });
  }
  document.querySelectorAll('[data-xv]').forEach(function(box){
    var key = box.getAttribute('data-xv'), ta = box.querySelector('textarea'), btn = box.querySelector('.js-xv-send'),
        msg = box.querySelector('.js-xv-msg');
    function send(){
      var q = ta.value.trim();
      if (!q || btn.disabled) return;
      btn.disabled = true; msg.textContent = '보내는 중…';
      post('api/expert_ask', {expert: key, q: q}).then(function(d){
        if (d.ok) { ta.value = ''; msg.textContent = '접수했습니다 — 답은 보통 1~2분 걸립니다. 화면을 닫아도 저장됩니다.'; load(box); }
        else msg.textContent = d.error || '접수하지 못했습니다';
      }).catch(function(){ msg.textContent = '접수하지 못했습니다(대시보드 서버 응답 없음)'; })
        .then(function(){ btn.disabled = false; });
    }
    btn.addEventListener('click', send);
    ta.addEventListener('keydown', function(e){ if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') send(); });
    box.addEventListener('click', function(e){
      var b = e.target.closest('.xv-del'); if (!b) return;
      e.preventDefault();
      if (!confirm('이 질문과 답을 지울까요?')) return;
      post('api/expert_qa_delete', {expert: key, id: b.getAttribute('data-id')}).then(function(d){
        msg.textContent = d.ok ? '지웠습니다' : (d.error || '지우지 못했습니다'); load(box);
      }).catch(function(){ msg.textContent = '지우지 못했습니다'; });
    });
  });
  // 전문가 카드를 누르면 그 아래에 한 사람 것만 펼친다. 다시 누르면 접는다. 질문 목록은 펼칠 때 받는다.
  var tabs = document.querySelectorAll('[data-xv-open]');
  function show(key, jump){
    tabs.forEach(function(t){
      var k = t.getAttribute('data-xv-open'), on = k === key, p = document.getElementById(k);
      t.setAttribute('aria-expanded', on ? 'true' : 'false');
      t.querySelector('.xv-more').textContent = on ? '▲ 접기' : '▼ 자세히 보기';
      p.hidden = !on;
      if (on) {
        var box = p.querySelector('[data-xv]'); if (box) load(box);
        if (jump && p.getBoundingClientRect().top > window.innerHeight * 0.6) p.scrollIntoView({behavior:'smooth', block:'start'});
      }
    });
  }
  tabs.forEach(function(t){
    t.addEventListener('click', function(){
      show(t.getAttribute('aria-expanded') === 'true' ? '' : t.getAttribute('data-xv-open'), true);
    });
  });
  function fromHash(){
    var h = decodeURIComponent(location.hash.slice(1)), key = h.replace(/^ask-/, '');
    tabs.forEach(function(t){
      if (t.getAttribute('data-xv-open') !== key) return;
      show(key, false); document.getElementById(h).scrollIntoView();
    });
  }
  fromHash(); window.addEventListener('hashchange', fromHash);
  // 뒤로 가기로 돌아오면 브라우저가 펼친 상태까지 되살린다 — 다시 들어온 것이므로 접는다(사용자 2026-12-24).
  window.addEventListener('pageshow', function(e){
    if (e.persisted) document.querySelectorAll('.xv-qa[data-done]').forEach(function(x){ x.open = false; });
  });
})();
</script>"""


def _e(v) -> str:
    return _h.escape(str(v if v is not None else ""), quote=True)


def _href(url) -> str:
    u = str(url or "")
    return _e(u) if u.startswith(("https://", "http://")) else ""


def _paras(t: str) -> str:
    return "".join(f'<p class="xv-p">{ev.bold_html(p)}</p>' for p in str(t or "").split("\n\n") if p.strip())


def _sec(title: str, text: str, tail: str = "") -> str:
    return f'<div class="xv-sec"><h3>{title}</h3>{_paras(text)}{tail}</div>' if text or tail else ""


def _positions(v: dict) -> str:
    return "".join(f'<div class="xv-li"><span class="xv-k">{_e(p["asset"])}</span><span class="xv-b">{_e(p["view"])}</span> {_e(p["text"])}</div>'
                   for p in v.get("positions") or [])


def _scale(score: int, ex: dict) -> str:
    return '<div class="xv-scale">' + "".join(
        f'<div class="xv-seg{f" xv-on xv-s{s}" if s == score else ""}">{_e(ev.stances(ex)[s])}</div>' for s in (-2, -1, 0, 1, 2)) + "</div>"


def _status(st: dict) -> str:
    """지금 화면이 언제 것인지 · 마지막 실행이 어땠는지 한 줄."""
    v, r = (st["views"] or [None])[-1], (st["runs"] or [None])[-1]
    out = []
    if v:
        n_all, n_ev = v.get("n_all") or 0, v.get("n_ev", 0)
        more = f" · 모은 {n_all}건 중 중요한 순서로" if n_all > n_ev else ""
        out.append(f'정리 {_e(v["at"][:16].replace("T", " "))} KST · 최근 {v.get("span") or ev.WINDOW_DAYS}일 발언 {v.get("n_ev", 0)}건을 종합{more}(가장 최근 말 {_e(v.get("newest") or "—")}) · {_e(v.get("engine") or "Gemini Pro")} 정리')
        if (v.get("span") or 0) > ev.WINDOW_DAYS:
            out.append("회견 간격이 6주 안팎이라 기간을 넓게 봅니다" if st.get("wide") else "본인 출연이 드물어 기간을 넓게 봅니다" if st.get("rare") else "최근 한 달 발언이 적어 기간을 넓혔습니다")
        if v.get("checked") and v["checked"] != v["at"]:
            out.append(f'{_e(v["checked"][:16].replace("T", " "))} 다시 확인 — 새 발언·공시 없음')
    line = " · ".join(out)
    if r and not r.get("ok"):
        line += (f'<div>⚠️ {_e(r["at"][:16].replace("T", " "))} 정리 실패 — {_e(r.get("why") or "사유 미기록")}'
                 + (" · 위는 그 앞 정리입니다" if v else "") + "</div>")
    return f'<div class="xv-m">{line}</div>' if line else ""


def _sources(st: dict, today) -> str:
    """무엇을 모았는지 — 영상 목록과 이번 수집의 빈칸."""
    r = (st["runs"] or [None])[-1]
    cur, _ = ev.window(st, today)
    by: dict[str, int] = {}
    for e in cur:
        by[e["src"]] = by.get(e["src"], 0) + 1
    vids = [(k, x) for k, x in st["videos"].items() if x.get("status") == "ok" and x.get("date")]
    vids.sort(key=lambda kv: kv[1]["date"], reverse=True)
    lis = "".join(
        f'<div class="xv-ev">{_e(x["date"])} · {_e(x.get("channel"))} · <a href="{_e(ev.video_url(k))}" target="_blank" rel="noopener">'
        f'{_e(x.get("title") or k)} ↗</a>' + (' <span class="xv-b">제3자 해설</span>' if x.get("third") else "") + "</div>" for k, x in vids[:60])
    arts: dict[str, dict] = {}
    for e in cur:
        if e["src"] != "유튜브" and _href(e.get("url")):
            arts.setdefault(e["url"], e)
    lis += "".join(f'<div class="xv-ev">{_e(e["date"])} · {_e(e.get("source"))} · <a href="{_href(u)}" target="_blank" rel="noopener">'
                   f'{_e(e.get("title") or e.get("source") or u)} ↗</a></div>' for u, e in list(arts.items())[:80])
    notes = "".join(f'<div class="xv-m">· {_e(n)}</div>' for n in (r or {}).get("notes") or [])
    head = " · ".join(f"{k} {n}건" for k, n in by.items()) or "아직 없음"
    f = st.get("filing")
    fl = (f'<div class="xv-ev"><b>13F 공시</b> {_e(f["period"])} 분기말 · {_e(f["filed"])} 제출'
          + (" · 정정본 있음(정정 내용은 반영 안 됨)" if f.get("amended") else "")
          + f' · <a href="{_href(f.get("url"))}" target="_blank" rel="noopener">SEC 원문 ↗</a>'
          + "".join(f"<div>{_e(ln)}</div>" for ln in ev.filing_lines(f)) + "</div>") if f else ""
    return (f'<details class="xv-fold"><summary>📚 참고한 자료 — 발언 {head}'
            f'{" · 영상 " + str(len(vids)) + "개" if vids else ""}</summary>{fl}{lis}'
            + (f'<div class="xv-m" style="margin-top:8px"><b>이번 수집에서 빠진 것</b></div>{notes}' if notes else "") + "</details>")


def _history(st: dict) -> str:
    old = list(reversed(st["views"][:-1]))
    if not old:
        return ""
    rows = "".join(f'<div class="xv-ev">{_e(v["at"][:10])} <span class="xv-b">{_e(v["stance_label"])}</span> {_e(v["headline"])}'
                   + "".join(f'<div class="xv-m">· {_e(p["asset"])} {_e(p["view"])} — {_e(p["text"])}</div>' for p in v.get("positions", [])[:5])
                   + "</div>" for v in old[:40])
    return f'<details class="xv-fold"><summary>🕘 지난 정리 {len(old)}개 — 관점이 어떻게 바뀌었나</summary>{rows}</details>'


def _ask_box(ex: dict, ready: bool) -> str:
    eg = ("금리를 더 올리면 반도체주와 환율은 어떻게 될까?" if ex.get("policy") else "지금 삼성전자를 얼마에 매수하면 좋을까?" if ex["region"] == "KR" else "지금 엔비디아를 사도 될까? 산다면 얼마에, 비중은?")
    off = "" if ready else '<div class="xv-m">첫 정리가 끝나면 질문할 수 있습니다.</div>'
    return (f'<div class="xv-ask" id="ask-{_e(ex["key"])}" data-xv="{_e(ex["key"])}"><h3>💬 {_e(ex["name"])}의 AI 페르소나에게 묻기</h3>'
            f'<div class="xv-m">최근 한 달의 발언·포지션으로 만든 페르소나가 1인칭으로 답합니다. 본인의 말이 아니라 AI 가 추론한 것입니다.</div>{off}'
            f'<textarea class="xv-ta" maxlength="600" placeholder="예: {_e(eg)}"></textarea>'
            '<button type="button" class="xv-btn js-xv-send">질문하기</button><span class="xv-msg js-xv-msg"></span>'
            '<div class="js-xv-list"></div></div>')


def card(ex: dict, st: dict, now: datetime) -> str:
    v = (st["views"] or [None])[-1]
    head = (f'<h2 class="xv-name">{_e(ex["name"])}</h2><div class="xv-role">{_e(ex["role"])} · <a class="xv-go" href="#ask-{_e(ex["key"])}">💬 바로 질문하기</a></div>')
    if st.get("_read_failed"):
        return f'<div class="xv-card" id="{_e(ex["key"])}" hidden>{head}<div class="xv-p">⚠️ 저장된 정리를 읽지 못했습니다(파일 손상 의심).</div></div>'
    if not v:
        body = _status(st) or f'<div class="xv-p">첫 정리를 기다리는 중입니다 — {ev.schedule()}에 정리합니다.</div>'
        return f'<div class="xv-card" id="{_e(ex["key"])}" hidden>{head}{body}{_sources(st, now.date()) if st["runs"] else ""}{_ask_box(ex, False)}</div>'
    parts = [head, _scale(v["stance"], ex), f'<div class="xv-head">{_e(v["headline"])}</div>', _status(st),
             f'<div class="xv-sum">{_paras(v["summary"])}</div>' if v["summary"] else ""]
    act = v.get("action") or ""
    if "**" not in act:                                        # 강조 표시 전에 쓴 정리 — 칸 전체를 굵게
        v = dict(v, action="\n\n".join(f"**{p}**" for p in act.split("\n\n") if p))
    parts += [_sec(title, v.get(k, ""), _positions(v) if k == "position" else "") for k, title in ev.sections(ex)]
    parts.append(_sec("❔ 자료로는 알 수 없는 것", v.get("gaps", "")))
    parts += [_ask_box(ex, True), _history(st), _sources(st, now.date())]
    return f'<div class="xv-card" id="{_e(ex["key"])}" hidden>{"".join(parts)}</div>'


def qa_cost(r: dict) -> str:
    """질문 하나에 든 AI 비용 — 접힌 줄에서도 보이게."""
    usd = r.get("cost_usd")
    if not isinstance(usd, (int, float)):
        return ""
    from bot.usage_tracker import KRW_PER_USD
    return f'<span class="xv-b" title="이 질문에 든 AI 비용(추정)">₩{round(usd * KRW_PER_USD):,}</span>'


def qa_html(r: dict) -> str:
    """질문·답 한 장(서버가 `/api/expert_qa` 로 준다). 답이 나온 것은 접어 둔다(질문이 여럿 쌓인다)."""
    from bot.expert_view_qa import is_stale
    at = _e(str(r.get("at", ""))[:16].replace("T", " "))
    rm = f'<button type="button" class="xv-del" data-id="{_e(r["id"])}" title="지우기">🗑️</button>'
    if is_stale(r):
        r = dict(r, status="fail", why="답을 만들던 중 서버가 다시 시작됐습니다 — 다시 물어봐 주십시오")
    if r.get("status") == "running":
        return (f'<details class="xv-qa" data-id="{_e(r["id"])}" open><summary>{rm}⏳ {_e(r["q"])}</summary>'
                f'<div class="xv-m">{at} 질문 · 답을 만드는 중입니다(보통 1~2분).</div></details>')
    if r.get("status") != "done" or not r.get("a"):
        return (f'<details class="xv-qa" data-id="{_e(r["id"])}" data-done><summary>{rm}{_e(r["q"])}<span class="xv-b">답 실패</span>{qa_cost(r)}</summary>'
                f'<div class="xv-m">{at} 질문 · 답을 만들지 못했습니다 — {_e(r.get("why") or "사유 미기록")}</div></details>')
    a = r["a"]
    quotes = "".join(f'<div class="xv-m">📈 {_e(q)}</div>' for q in r.get("quotes") or [])
    return (f'<details class="xv-qa" data-id="{_e(r["id"])}" data-done><summary>{rm}{_e(r["q"])}'
            f'<span class="xv-b">{_e(a["verdict"])}</span>{qa_cost(r)}</summary><div>'
            f'<div class="xv-m">{at} 질문 · {_e(str(r.get("view_at", ""))[:10])} 정리 기준 · {_e(r.get("engine") or "Gemini Pro")} 답변</div>{quotes}'
            f'<div class="xv-sum">{_paras(a["conclusion"])}</div>'
            + "".join(_sec(_e(x["title"]), x["text"]) for x in a["sections"]) + "</div></details>")


_GUIDE = f"""<details class="guide"><summary>ℹ️ 이 화면 읽는 법</summary>
<b>무엇인가</b> — 전문가마다 최근 {ev.WINDOW_DAYS}일의 유튜브·뉴스·기고·인터뷰·공시를 모아 '지금 시장을 어떻게 보고, 어떤 포지션이며, 앞으로
어떻게 하라고 하는지'를 정리하고, 그 관점으로 내 질문에 답하는 화면입니다.<br>
<b>언제 갱신되나</b> — {ev.schedule()}에 수집을 시작하고, 끝나는 대로 이 화면과 텔레그램에 올립니다. 새 자료가 하나도 없으면
앞 정리를 그대로 두고 '다시 확인' 시각만 적습니다.<br>
<b>어떻게 모으나</b> — 내가 이미 모아 둔 자료(RAG·학습노트·텔레그램 채널·블로그)를 먼저 보고, 거기 없는 것만 새로 읽습니다. 한 번 읽은 것은 다시 읽지 않고,
새 발언이나 공시가 없으면 정리도 그대로 둡니다. 유튜브는 검색으로 최근 한 달 영상을 찾아 영상마다 본인이 한 말만 뽑습니다(진행자·다른 출연자의 말은 뺍니다).
몇 해 전 대담을 최근에 다시 올린 것은 말의 내용으로 시기를 대조해 최근 뷰에서 뺍니다. 본인이 진행하는 방송은 대부분 초대손님 말이라 정리마다 최근 {ev.MAX_HOSTED}개(첫 정리 {ev.MAX_HOSTED_FIRST}개)만 읽습니다. 드러켄밀러·애크먼처럼 본인 출연보다 해설이 훨씬 많은 경우엔 해설 영상을 참고로만 쓰고, 본인인 척하는 것으로 보이는 영상은 읽지 않습니다. 뉴스는
네이버·구글 뉴스, 그 밖의 웹은 AI 웹 검색으로 찾고 주소를 실제로 열어 본인 이름이 있는지 확인합니다. 드러켄밀러와 애크먼은 미국 증권거래위원회(SEC) 13F
공시를 직접 받아 직전 분기와 비교합니다.<br>
<b>중앙은행 총재</b> — 미국 연준 의장과 한국은행 총재는 투자자가 아니라 정책 결정자라, 포지션 대신 정책 방향(완화↔긴축)을 정리합니다. '투자자는 어떻게 읽어야 하나'는 본인의 조언이 아니라 AI 의 해석입니다. 회견 간격이 6주 안팎이라 최근 {ev.SPARSE_DAYS}일을 봅니다.<br>
<b>13F 의 한계</b> — 분기말 보유를 최대 45일 뒤에 알리는 공시라 이미 바뀌었을 수 있고, 미국 상장 주식·옵션만 보입니다(채권·현금·외환·공매도는 안 보입니다).<br>
<b>누가 쓰나</b> — 정리 글과 질문 답변은 Claude Sonnet 구독으로 쓰고(따로 요금 없음), 구독이 연결돼 있지 않거나 한도가 찼거나 실패하면 Gemini 가 대신 씁니다. 어느 쪽이 썼는지는 정리·질문 시각 옆에 적습니다. 기사 읽기·웹에서 찾기·말한 시기와 숫자 점검도 Claude 가 먼저 하고, 막히면 Gemini 로 넘깁니다. 영상 듣기와 질문 속 종목 찾기는 Gemini 이고, 비용 칸은 Gemini 요금입니다.<br>
<b>페르소나와 질문란</b> — 정리할 때마다 그가 판단하는 순서·잣대·습관을 최근 발언으로 다시 써서 AI 페르소나를 갱신합니다. 질문하면 그 페르소나가
현재 뷰에 지금 시세·최신 뉴스와 내 자료(RAG 요약·NOAH 종목분석·최근 DART 공시)를 더해 분석과 전략을 답합니다. 답이 나오면 접어 두니
질문을 눌러 펼치십시오. 질문마다 든 AI 비용을 옆에 적습니다.<br>
<b>굵은 글씨</b> — 앞으로 무엇을 어떻게 하라는 말(사고·기다리고·줄이고·섞는 행동과 조건)입니다.<br>
<b>주의</b> — 전문가 본인이 쓰거나 확인한 내용이 아닙니다. AI 가 말을 잘못 옮길 수 있으니 중요한 판단은 맨 아래 접힌 자료의 원문을 확인하십시오. 투자 권유가 아닙니다.
</details>"""


def cost_line(now: datetime) -> str:
    from bot.holdings_news import _cost_line
    return _cost_line(now, ev.SUBSYSTEM)


def render_page(stores: dict[str, dict], now: datetime, gen: str = "") -> str:
    from bot.feed_health import note as _note
    from bot.fred_boards import _BOARD_CSS, _theme_head
    from bot.ideas import CSS as BOX
    from bot.ideas import panel

    def tab(ex: dict) -> str:
        v = (stores[ex["key"]]["views"] or [None])[-1]
        tag = f'<span class="xv-tag xv-s{v["stance"]}">{_e(v["stance_label"])}</span>' if v else ""
        return (f'<button type="button" class="xv-cmp-c" data-xv-open="{_e(ex["key"])}" aria-expanded="false" aria-controls="{_e(ex["key"])}">'
                f'<div><span class="xv-who">{_e(ex["name"])}</span>{tag}</div><div class="xv-role">{_e(ex["role"])}</div>'
                f'<div class="xv-head">{_e(v["headline"]) if v else "첫 정리를 기다리는 중"}</div>'
                + (f'<div class="xv-m">{_e(v["at"][:10])} 정리 · 최신 근거 {_e(v.get("newest") or "—")}</div>' if v else "")
                + '<div class="xv-more">▼ 자세히 보기</div></button>')
    body = ""
    for rg, title in ev.REGIONS:
        xs = [x for x in ev.EXPERTS if x["region"] == rg]
        if xs:
            body += f'<h2 class="xv-h2">{title}</h2><div class="xv-cmp">{"".join(map(tab, xs))}</div>' + "".join(card(x, stores[x["key"]], now) for x in xs)
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>전문가뷰</title>{_BOARD_CSS}{CSS}<style>{BOX}#ideas{{--text:var(--fg)}}</style>
{_theme_head()}
</head><body><div class="wrap">
<div class="nav"><a href="market.html">🌍 홈</a> · <a href="index.html">🦉 종목분석</a> · <a href="daily_byte.html">📰 Daily Byte</a> · <a href="market_timing.html">🚦 시장타이밍</a></div>
<h1>👁️ 전문가뷰</h1>
<div class="sub">전문가의 눈으로 본 지금 시장 · 최근 {ev.WINDOW_DAYS}일 공개 발언과 공시를 AI 가 정리 · {ev.schedule(now)} 갱신 ·
{_e(_note(ev.FEED))} · 비용 오늘/이번 달/누적 <span id="xv-cost">{_e(cost_line(now))}</span></div>
{panel("expert")}
{_GUIDE}
{body}
<div class="footer">전문가뷰 — 공개 발언을 AI 가 정리한 참고 자료이며 본인이 확인한 내용도, 투자 권유도 아닙니다 · 생성 {gen}</div>
</div>{JS}</body></html>"""


def regenerate(now: datetime | None = None) -> bool:
    """expert_view.html — 내용이 바뀔 때만 쓴다. 비용·점검 줄만 바뀐 것은 바뀐 것으로 치지 않는다. 썼으면 True."""
    try:
        import re

        from bot.dashboard import ARCHIVE_ROOT, _inject_update_banner
        ev.refresh()
        now = now or ev.now_kst()
        body = _inject_update_banner(render_page({x["key"]: ev.load(x["key"]) for x in ev.EXPERTS}, now, _GEN))
        core = re.sub(r'<span id="xv-cost">.*?</span>', "", body)
        sig = hashlib.sha1(core.encode("utf-8")).hexdigest()
        out, sp = ARCHIVE_ROOT / ev.PAGE, ARCHIVE_ROOT / (ev.PAGE + ".sig")
        try:
            if out.exists() and sp.read_text(encoding="utf-8").strip() == sig:
                return False
        except OSError:
            pass
        ev.atomic_write(out, body.replace(_GEN, now.strftime("%Y-%m-%d %H:%M KST")))
        sp.write_text(sig, encoding="utf-8")
        return True
    except Exception as exc:                                   # noqa: BLE001
        log.warning("expert_view: 페이지 재생성 실패: %s", exc)
        return False
