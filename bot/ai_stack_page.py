"""🎂 AI 5단 화면 — `ai_stack.html`(층 비교)과 `ai_layer1~5.html`(층별, 틀은 `bot.chain_page`)."""
from __future__ import annotations

import html

from bot import ai_stack as st
from bot import chain_page as cp
from bot.ideas import CSS as IDEA_CSS
from bot.ai_layers import LAYERS
from bot.feed_health import last, note
from bot.period import span

HINT = {1: "효성중공업, 메타, VST", 2: "한미반도체, 엔비디아, MU", 3: "LG전자, 아마존, 2382", 4: "네이버, 앤트로픽, SNOW", 5: "엠로, 팔란티어, 에이전트"}
e = html.escape

CSS = """
.cake{display:grid;gap:7px;margin:0 0 14px}
.cake a{display:grid;grid-template-columns:34px 1fr auto;gap:12px;align-items:center;border:1px solid var(--border);border-radius:12px;background:var(--card);padding:11px 14px;color:var(--text);text-decoration:none;margin:0 auto;width:100%}
.cake a:hover{border-color:var(--accent)}
.cake .no{width:30px;height:30px;border-radius:9px;background:var(--sel);color:var(--accent);font-weight:700;display:grid;place-items:center}
.cake b{color:var(--strong)}
.cake small{display:block;color:var(--muted);line-height:1.5}
.cake .r{text-align:right;white-space:nowrap}
.cake .bar{height:5px;border-radius:3px;background:var(--sel);margin-top:6px;overflow:hidden}
.cake .bar i{display:block;height:100%;background:var(--accent)}
.nw{border-top:1px solid var(--row);padding:9px 0}
.nw:first-of-type{border-top:0}
.nw p{margin:3px 0 0;line-height:1.55}
.nw small{color:var(--muted)}
.cx{border-top:1px solid var(--row)}
.cx summary{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline;padding:10px 2px;cursor:pointer}
.cx summary::before{content:'▸';color:var(--muted)}
.cx[open] summary::before{content:'▾'}
.cx summary::-webkit-details-marker{display:none}
.cx summary span{margin-left:auto}
@media(max-width:640px){.cake a{grid-template-columns:30px 1fr auto;gap:9px;padding:10px}}
"""

GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>젠슨 황이 말한 <b>AI 5단 케이크</b>를 그대로 따릅니다. 아래에서부터 에너지 → 칩 → 인프라 → 모델 → 응용입니다. 층을 누르면 분야별 회사와 계약 근거가 나옵니다.</li>
<li><b>파란 막대</b>는 매출이 느는 속도를 층끼리 견준 것입니다. 가장 빨리 느는 층이 가득 찬 막대이고, 나머지는 그 층의 몇 %인지입니다. 목표를 얼마나 채웠는지가 아니며, 매출이 준 층은 비웁니다.</li>
<li><b>매출·계약 20곳 / 80곳</b>은 그 층 회사 80곳 가운데 매출이나 계약까지 원문으로 확인된 곳이 20곳이라는 뜻입니다. 막대와는 관계가 없습니다.</li>
<li><b>매출 가운데값</b>은 그 층 상장사들의 매출 전년비를 줄 세웠을 때 한가운데 값입니다. 회사 전체 매출이라 AI 몫만은 아닙니다. 회사마다 분기 끝나는 때가 달라 한두 분기 차이가 날 수 있습니다.</li>
<li><b>+20% 넘는 비중</b>이 높으면 몇 곳만이 아니라 층 전체가 좋다는 뜻입니다.</li>
<li><b>4주 전 대비</b>는 이 화면이 적어 둔 기록과 견준 값입니다. 기록이 쌓이기 전이나 받은 회사 수가 크게 달라졌을 때는 비워 둡니다.</li>
<li>한 회사가 여러 층에 있을 수 있습니다(엔비디아·마이크로소프트·네이버). 층끼리 더하면 겹칩니다.</li>
<li><b>빅테크 설비투자</b>는 1~3층 매출의 원천입니다. 현금흐름표 기준이라 리스로 빌린 몫은 빠져 있고, 회사가 발표하는 숫자와 다를 수 있습니다. 미국은 SEC 공시(빠진 분기는 트레이딩뷰), 그 밖은 트레이딩뷰에서 받습니다. 모든 나라를 매주 월요일 아침 이 화면의 수집 때 함께 받습니다. 공장을 짓는 반도체 회사는 AI 서버를 사는 쪽이 아니라 넣지 않았습니다.</li>
<li>매주 월요일 07:30에 다섯 층을 차례로 새로 고칩니다. AI는 층마다 한 번, Claude 구독 한도로 찾습니다. 한도가 차면 오후 1시 30분에 이어서 하고, 그때도 막히면 Gemini가 대신합니다(이때만 요금).</li></ul></details>"""


def _p(v: float | None) -> str:
    return "<span class='flat'>—</span>" if v is None else f"<span class='{'up' if v > 0 else 'down' if v < 0 else 'flat'}'>{v:+.1f}%</span>"


def nav(no: int) -> str:
    return cp.tabs(f"ai_layer{no}.html" if no else "ai_stack.html")


def _verdict(rows: list[dict]) -> str:
    """층 순위를 한 문장으로 — 숫자가 있는 층이 셋은 돼야 말한다."""
    xs = sorted((r for r in rows if r["all"]["med"] is not None), key=lambda r: -r["all"]["med"])
    if len(xs) < 3:
        return "회사 매출을 아직 모으는 중입니다."
    s = f"지금 매출이 가장 빨리 느는 층은 {xs[0]['no']}층 {xs[0]['name']}(가운데값 {xs[0]['all']['med']:+.1f}%), 가장 느린 층은 {xs[-1]['no']}층 {xs[-1]['name']}({xs[-1]['all']['med']:+.1f}%)입니다."
    mv = sorted((r for r in xs if r["was"]), key=lambda r: r["was"][1] - r["all"]["med"])
    if mv and mv[0]["all"]["med"] - mv[0]["was"][1] >= 3:
        s += f" 4주 새 가장 빨라진 층은 {mv[0]['no']}층({mv[0]['was'][1]:+.1f}% → {mv[0]['all']['med']:+.1f}%)입니다."
    return s


def _cap_rows(rows: list[dict]) -> str:
    body = ""
    for x in rows:
        yr = x["k"] == "a"
        when, was = (f"{_ym(x['e'])} 끝난 한 해", "그 앞 한 해 대비") if yr else (span(x["e"]), f"{span(x['e'], 1)} 대비")
        y, was = (x["ay"], f"{_ym(x['ae'])} 끝난 한 해, 그 앞 한 해 대비") if "ay" in x else (x["y"], was if x["y"] is not None else "1년 전 분기 값 없음")
        body += f"<tr><td class='nm'><b>{e(x['n'])}</b><small>{e(x['t'])}</small></td><td>{_eok(x['v'])}<small>{when}</small></td><td>{_p(y)}<small>{was}</small></td></tr>"
    return body


def _eok(v: float) -> str:
    return f"{v / 1e8:,.0f}억 달러" if v >= 1e9 else f"{v / 1e8:,.1f}억 달러"


def _groups(gs: list[dict]) -> str:
    """묶음마다 접히는 표 하나 — 접힌 채로도 합계가 보인다."""
    out = ""
    for g in gs:
        if not g["rows"]:
            continue
        s = f"분기 합계 {_eok(g['sum'])}, {_p(g['y'])}" if g["n"] > 1 else ""
        miss = f"<p class='note'>값을 받지 못한 곳: {e(' · '.join(g['miss']))}</p>" if g["miss"] else ""
        out += (f"<details class='cx'><summary><b>{e(g['g'])}</b> <small class='flat'>{len(g['rows'])}곳</small><span>{s}</span></summary><div class='scroll'><table><thead><tr><th>회사</th><th>최근 분기</th><th>전년비</th></tr></thead>"
                f"<tbody>{_cap_rows(g['rows'])}</tbody></table></div>{miss}</details>")
    return out


def _far(groups: list[dict], at: str = "") -> str:
    """미국 밖의 설비투자 — 지역마다 접어 둔다."""
    body = _groups(groups)
    when = f"{at[:10]} 확인" if at else ""
    return (f"<div class='card'><div class='hd'><h2>미국 밖 설비투자</h2><small class='flat'>{when}</small></div>" + (body or "<p class='empty'>아직 받지 못했습니다. 월요일 아침 수집 때 다시 받습니다.</p>")
            + "<p class='note'>지역 이름을 누르면 회사가 펼쳐집니다. 매주 월요일 아침 이 화면을 새로 만들 때 트레이딩뷰에서 받은 달러 값이고, 합계는 분기 전년비가 있는 회사끼리만 더합니다. 분기 현금흐름을 공개하지 않는 회사는 한 해 값을 적습니다. "
            "클라우드 회사가 따로 없는 나라는 데이터센터를 짓는 통신사를 넣어 통신망 투자도 들어 있습니다. 바이트댄스·휴메인(사우디)·G42(아랍에미리트)는 비상장이라 공시가 없습니다.</p></div>")


def _ym(m: str) -> str:
    return f"{m[2:4]}년 {int(m[5:])}월"


def render(d: dict, box: str = "") -> str:
    rows = sorted(d["rows"], key=lambda r: -r["no"])             # 5층이 위
    top = max((r["all"]["med"] or 0 for r in rows), default=0)
    wide = lambda v: v / top * 100 if v and v > 0 else 0         # noqa: E731 — 준 층은 비운다(는 층과 같은 막대면 는 것으로 읽힌다)
    cake = "".join(f"<a href='ai_layer{r['no']}.html' style='max-width:{100 - (r['no'] - 1) * 5}%'><span class='no'>{r['no']}</span><span><b>{r['emoji']} {e(r['name'])}</b><small>{e(r['lead'])}</small>"
                   f"<span class='bar' style='display:block'><i style='width:{wide(r['all']['med']):.0f}%'></i></span></span>"
                   f"<span class='r'>{_p(r['all']['med'])}<small>매출·계약 {r['ev']}곳 / {r['cos']}곳</small></span></a>" for r in rows)
    table = "".join(f"<tr><td class='nm'><b>{r['no']}층 {e(r['name'])}</b><small>{r['all']['n']}곳 숫자{' · ' + r['all']['when'] if r['all']['when'] else ''}</small></td><td>{_p(r['all']['med'])}</td><td>{'—' if r['all']['hot'] is None else str(r['all']['hot']) + '%'}</td><td>{_p(r['kr']['med'])}</td><td>{_p(r['us']['med'])}</td>"
                    f"<td class='l'>{_p(round(r['all']['med'] - r['was'][1], 1)).replace('%', '%p') if r['was'] else '—'}</td></tr>" for r in rows)
    c = d["capex"]
    scans = "".join(f"<li>{r['no']}층 — {e(r['scan'] or '아직 조사하지 않았습니다')}</li>" for r in rows)
    n, body = len(c["rows"]), _groups(c["us"]).replace("<details class='cx'>", "<details class='cx' open>", 1)
    miss = [x for g in c["us"] if not g["rows"] for x in g["miss"]]
    cap = (f"<div class='card'><div class='hd'><h2>빅테크 설비투자</h2><small class='flat'>미국 {n}곳 · 1~3층 매출의 원천</small></div>" + (f"<p class='lead'>전년비를 낼 수 있는 {c['n']}곳 합계 {_eok(c['sum'])}, {_p(c['y'])}</p>" if c["y"] is not None else "")
           + (body or "<p class='empty'>아직 받지 못했습니다.</p>") + (f"<p class='note'>값을 받지 못한 곳: {e(' · '.join(miss))}</p>" if miss and body else "") + "</div>")
    cap += _far(c["abroad"], c["at"])
    news = "".join(f"<div class='card'><div class='hd'><h2>{r['emoji']} {r['no']}층 {e(r['name'])}</h2><a class='link' href='ai_layer{r['no']}.html'>자세히 →</a></div>"
                   + "".join(f"<div class='nw'><span class='vd {x['s']}'>{e(st.STAGES[x['s']])}</span> <a class='link' href='ai_layer{r['no']}.html#c={e(x['t'])}'>{e(x['n'])}</a> <small>{x['ym'][2:4]}년 {int(x['ym'][5:])}월</small><p>{e(x['x'])} <a class='link' target='_blank' rel='noopener noreferrer' href='{e(x['u'])}'>원문</a></p></div>" for x in r["news"])
                   + "</div>" for r in rows)
    return cp.shell("🎂 AI 5단", (f"<h1>🎂 AI 5단 케이크</h1><p class='sub'>에너지부터 에이전트까지, 돈이 어느 층에서 늘고 있나 · {e(note('ai_stack') if last('ai_stack') else '첫 자동 갱신은 월요일 07:30')}</p>{nav(0)}<p class='lead'><b>{e(_verdict(d['rows']))}</b></p>{box}{GUIDE}<div class='cake'>{cake}</div><p class='sub'>막대 = 매출이 느는 속도 비교(가장 빠른 층이 가득) · 오른쪽 % = 그 층 상장사의 최근 분기 매출을 1년 전 같은 분기와 견준 가운데값(층마다 언제 분기인지는 아래 표)</p>"
                                 f"<div class='card'><div class='hd'><h2>층별 매출 성장</h2><small class='flat'>상장사 매출 전년비의 가운데값 · 회사별 최근 분기를 1년 전 같은 분기와 비교</small></div><div class='scroll'><table><thead><tr><th>층</th><th>전체</th><th>+20% 넘는 비중</th><th>한국</th><th>미국</th><th class='l'>4주 전 대비</th></tr></thead><tbody>{table}</tbody></table></div></div>"
                                 f"{cap}<h2>한국·미국 최근 근거</h2>{news}<details class='guide'><summary>이번 주 AI 조사 결과</summary><ul>{scans}</ul></details>"), CSS + IDEA_CSS)


def _box(pay: dict) -> str:
    """'넣을까요?' — 다섯 층과 휴머노이드·에이전트의 새 분야를 한곳에서 정한다."""
    from bot import agents, humanoid
    from bot.ideas import panel
    ds = [(st.CHAINS[no].T, p) for no, p in pay.items()] + [(m.T, m.payload()) for m in (humanoid.MAP, agents.MAP)]
    return panel("ai", [{"uid": t.key, "key": p["k"], "n": f"{t.title} › {p['n']}", "w": p["w"]} for t, d in ds for p in d["new"]])


def regenerate(save: bool = False) -> int:
    d, pay = st.overview(save=save)
    n = cp.save("ai_stack.html", render(d, _box(pay)))
    for y in LAYERS:
        n += cp.save(f"ai_layer{y.no}.html", cp.render(pay[y.no], y.topic, sub="누가 무엇을 맡고, 계약과 매출이 어디까지 왔나", market=y.market, hint=HINT[y.no], nav=nav(y.no), lead=y.lead, bands=y.bands))
    return n


def regenerate_all() -> int:
    """🤖 휴머노이드·🔁 메모리 사이클·🕸️ 에이전트 겹침·💬 자료 질문·🏭 산업분석까지 저장된 자료만으로 다시 그린다(외부 호출 0). 봇이 시작할 때 부른다 — 수집은 월요일 타이머가 한다."""
    from bot.humanoid_page import regenerate as humanoid
    from bot.memory_cycle_page import regenerate as memory
    from bot.agents_page import regenerate as agents
    from bot.data_qa_page import regenerate as ask
    from bot.lab_page import regenerate as lab
    from bot.industry_page import regenerate as industry
    return humanoid() + regenerate() + memory() + agents() + lab() + ask() + industry()
