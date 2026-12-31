"""🏭 산업분석 화면 — `industry.html`(모아 보기)과 산업별 화면(틀은 `bot.chain_page`)."""
from __future__ import annotations

import html

from bot import chain_page as cp
from bot import ideas
from bot import industry as ind
from bot import industry_price as ip
from bot.feed_health import last, note
from bot.industry_catalog import HOME, SOON

PAGE = "industry.html"
e = html.escape
CSS = """
.ig{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:14px;align-items:start}
.nw{border-top:1px solid var(--row);padding:9px 0}
.nw p{margin:3px 0 0;line-height:1.55}
.nw small{color:var(--muted)}
.ig .note{margin-bottom:10px}
.soon{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.soon span{border:1px dashed var(--border);border-radius:999px;padding:5px 12px;color:var(--muted);font-size:13px}
"""
GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>산업마다 상장사들의 숫자를 줄 세워 한가운데 값을 냅니다. 큰 회사 한 곳이 평균을 끌고 가지 않게 하려는 것입니다.</li>
<li><b>영업이익률</b>은 최근 분기와 1년 전 같은 분기를 둘 다 받은 회사만으로 견줍니다. 회사 전체 숫자라 다른 사업이 섞여 있습니다.</li>
<li><b>기간이 다른 까닭</b> — 이 화면의 매출·이익률은 여러 나라 회사가 석 달마다 내는 실적이라 가장 최근이 앞 분기입니다. 산업을 눌렀을 때 나오는 품목별 수출은 우리나라 관세청이 달마다 내는 통관 자료라 두 달쯤 더 최근입니다.</li>
<li><b>직전 분기 대비</b>는 분기실적분석이 받아 둔 숫자로 냅니다. 계절을 타는 산업은 1년 전 대비와 함께 보십시오. 반기만 보고하는 회사는 뺍니다.</li>
<li><b>주가</b>는 회사마다 같은 나라 가운데 회사와 견준 뒤 산업의 가운데 값을 낸 것입니다. 주가는 실적보다 먼저 움직일 때가 많아, 지난 분기들에서 주가가 이익의 방향과 언제 맞았는지(분기가 끝나기 전 여섯 달 · 끝난 뒤 석 달)를 같이 적습니다. 반반이면 50%입니다. 지금 상장된 회사만 있고, 사고파는 신호가 아닙니다.</li>
<li>표의 <b>열 이름을 누르면</b> 그 열로 정렬합니다. 한 번 더 누르면 반대로, 또 누르면 원래 순서입니다.</li>
<li>산업을 누르면 제품 마진이나 품목별 수출, 분야별 회사, 근거와 원문이 나옵니다.</li></ul></details>"""

PAGE_GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
{margin}<li><b>단계</b>는 근거가 말하는 만큼만 적습니다. {steps}</li>
{num}
<li><b>원문 확인</b>은 서버가 기사·공시를 받아 회사 이름과 {word} 이야기, 숫자가 있는지 대조한 결과입니다. 내용 해석까지 보증하지는 않습니다. 원문과 어긋난 근거는 화면에서 빠집니다.</li>
<li><b>매주 {day} 07:30</b>에 새 소식·공시·회사 실적을 갱신합니다. 새 소식 찾기는 Claude 구독 한도를 쓰고, 오후까지 막히면 Gemini가 대신합니다(이때만 요금).</li></ul></details>"""
NUM_GUIDE = "<li><b>매출 전년비와 영업이익률은 회사 전체 숫자</b>입니다. 원가 산업은 값이 오르기만 해도 매출이 늘어, 이익률을 함께 봐야 합니다. 한국은 DART, 미국은 SEC, 대만은 최근 석 달 월매출(이익률 없음), 중국·홍콩은 공시 집계(동방재부), 나머지는 Yahoo 분기입니다. 반기만 보고하는 회사는 여섯 달 숫자이고 기간을 '1~6월'처럼 적습니다.</li>"
NET_GUIDE = "<li><b>순이익 전년비로 견줍니다</b>. 은행·보험·증권은 매출에 외환·파생 거래액이 섞여 늘고 주는 것이 뜻이 없습니다. 1년 전이 적자였으면 비워 둡니다. 한국은 DART, 중국·홍콩은 공시 집계(동방재부), 나머지는 Yahoo 분기입니다.</li>"
MARGIN_GUIDE = """<li><b>마진</b>은 우리나라 세관 자료로 계산합니다: 제품 1톤 수출단가 − {note}. 달마다 15일쯤 확정치가 나오면 갱신합니다.</li>
<li>실제 이익과는 다릅니다. 제품 1톤을 만드는 데 드는 원료가 1톤이 아니고 가공비·운임이 빠져 있습니다. <b>방향과 과거 대비 수준</b>를 보십시오. 계약 뒤 한두 달 지나 통관되므로 시세보다 늦습니다.</li>
<li><b>마진 수준</b>은 2015년 이후 모든 달의 마진을 줄 세웠을 때 지금이 어디쯤인지입니다. '최고'는 그동안 가장 넓다는 뜻이고, '상위 16%'는 지금보다 넓었던 달이 16%쯤이라는 뜻입니다. 한 달 수출이 500톤이 안 되면 단가가 흔들려 비워 둡니다.</li>
"""


EXPORT_GUIDE = """<li><b>품목별 수출</b>은 관세청 통관 자료입니다. 최근 석 달을 1년 전 같은 석 달과 견주고, 는 까닭을 <b>물량</b>(무게)과 <b>단가</b>(1kg 값)로 나눕니다. 단가가 함께 오르면 비싼 제품이 팔린다는 뜻이고, 물량만 늘고 단가가 내리면 값을 깎아 판 것일 수 있습니다.</li>
<li><b>금액 수준</b>은 2015년 이후 모든 석 달 합계를 줄 세웠을 때 지금 금액이 어디쯤인지입니다. '최고'는 그동안 가장 많다는 뜻이고, '상위 16%'는 지금보다 많았던 때가 16%쯤이라는 뜻입니다. 앞으로 더 오른다는 뜻은 아닙니다. 품목번호가 22년에 새로 생긴 품목은 그때부터 셉니다. 해외 공장에서 만들어 파는 몫은 여기 잡히지 않습니다. 달마다 15일쯤 확정치로 갱신합니다.</li>
"""


def nav(page: str) -> str:
    tabs = [(PAGE, "🏭 전체"), *((c.Y.page, f"{c.T.emoji} {c.T.title}") for c in ind.ALL.values())]
    return "<div class='lay many'>" + "".join(f"<a href='{p}'{' class=on' if p == page else ''}>{e(n)}</a>" for p, n in tabs) + "</div>"


def _p(v: float | None, unit: str = "%") -> str:
    return "<span class='flat'>—</span>" if v is None else f"<span class='{'up' if v > 0 else 'down' if v < 0 else 'flat'}'>{v:+.1f}{unit}</span>"


def render_one(c: ind.IndustryChain, d: dict, px: dict | None, ex: dict | None = None) -> str:
    y, st, day = c.Y, c.LABELS, "월화수목금토일"[ind.scan_day(c)] + "요일"
    what = {"sales": "이미 했거나 실적으로 나옴", "order": "의결·계약·승인으로 정해짐", "test": "협의하거나 시험 중", "plan": "하겠다고 밝힘", "": "이 분야 회사지만 최근 근거가 없음"}
    steps = " · ".join(f"<span class='vd {k or 'none'}'>{e(st[k])}</span> {w}" for k, w in what.items())
    guide = PAGE_GUIDE.format(margin=(MARGIN_GUIDE.format(note=e(y.margin.note)) if y.margin else "") + (EXPORT_GUIDE if y.exports else "") + (f"<li>{e(y.no_export)}</li>\n" if y.no_export else ""), num=NET_GUIDE if y.net else NUM_GUIDE, steps=steps, day=day, word=e(c.T.about_word))
    d = {**d, "st": {k: st[k] for k in ("sales", "order", "test", "plan", "")}, "sw": f"{st['sales']}·{st['order']}", "day": f"새 근거는 매주 {day}에 찾습니다", "op": int(not y.net), "net": int(y.net), "tab": "px" if px else "ex" if ex else "part"}
    d["cos"] = [{**x, "h": HOME[x["t"]] + "(미국 상장)"} if x["t"] in HOME else x for x in d["cos"]]
    if say := ip.look([x["t"] for x in d["cos"]], y.net)["say"]:
        d["pxsay"] = say
    if px:
        d["px"] = px
    if ex:
        d["ex"] = {**ex, "note": y.export_note}
    if y.plants:
        d["cap"] = {"head": y.plant_head, "note": y.plant_note, "rows": [[p.site, p.name, p.tk, p.delta, p.state, p.note, p.u] for p in y.plants]}
    return cp.render(d, c.T, sub=y.fact, market=y.market, hint=y.hint, nav=nav(y.page), lead=ideas.fix(ideas.fixes(), c.T.key, "lead", y.lead), bands=y.bands, guide=guide)


def render_hub(xs: list[tuple]) -> str:
    cards = rows = ""
    fx, fresh = ideas.fixes(), [{"uid": c.T.key, "key": p["k"], "n": f"{c.T.title} › {p['n']}", "w": p["w"]} for c, d, _px, _ex in xs for p in d["new"]]
    for c, d, px, ex in xs:
        p, y = ind.pulse(d), c.Y
        q = ip.look([x["t"] for x in d["cos"]], y.net)
        rows += (f"<tr><td class='nm'><a class='link' href='{y.page}'>{c.T.emoji} {e(c.T.title)}</a><small>상장사 {p['n']}곳{' · ' + p['when'] if p['when'] else ''}</small></td><td>{_p(p['rev'])}{'<small>순이익</small>' if y.net else ''}</td><td>{_p(q['rq'])}</td><td>{'—' if p['op'] is None else str(p['op']) + '%'}</td>"
                 f"<td>{_p(round(p['op'] - p['op0'], 1) if p['op'] is not None and p['op0'] is not None else None, '%p')}</td><td>{_p(q['oq'], '%p')}</td><td>{p['red']}/{p['m']}곳</td><td>{_p(q['p6'])}</td><td>{_p(q['r6'], '%p')}</td></tr>")
        say = "".join(f"<p class='note'><b>{w}</b> {e(x['say'])}</p>" for w, x in (("제품 마진", px), ("수출", ex), ("주가", q if q["say"] else None)) if x)     # 언제 숫자인지는 문장이 말한다
        nw = "".join(f"<div class='nw'><span class='vd {x['s']}'>{e(c.LABELS[x['s']])}</span> <a class='link' href='{y.page}#c={e(x['t'])}'>{e(x['n'])}</a> <small>{x['ym'][2:4]}년 {int(x['ym'][5:])}월</small><p>{e(x['x'])} <a class='link' target='_blank' rel='noopener noreferrer' href='{e(x['u'])}'>원문</a></p></div>" for x in ind.news(d, 2))
        cards += (f"<div class='card'><div class='hd'><h2>{c.T.emoji} {e(c.T.title)}</h2><a class='link' href='{y.page}'>자세히 →</a></div><p class='lead'>{e(ideas.fix(fx, c.T.key, 'lead', y.lead))}</p>{say}" + nw + "</div>")
    soon = "".join(f"<span>{e(s)}</span>" for s in SOON)
    return cp.shell("🏭 산업분석", f"<h1>🏭 산업분석</h1><p class='sub'>산업마다 돈이 어디서 남고 판이 어떻게 바뀌나 · {e(note('industry') if last('industry') else '첫 자동 갱신은 07:30')}</p>{nav(PAGE)}{ideas.panel('industry', fresh)}{GUIDE}<div class='card'><div class='hd'><h2>한눈에 비교</h2><small class='flat'>회사들을 줄 세운 가운데값 · 회사별 최근 분기 · 열 이름을 누르면 정렬</small></div><div class='scroll'><table><thead><tr><th>산업</th><th>매출 전년비<small>1년 전 같은 분기 대비</small></th><th>매출 전분기비<small>바로 앞 분기 대비</small></th><th>영업이익률<small>최근 분기</small></th><th>이익률 변화<small>1년 전보다</small></th><th>이익률 변화<small>바로 앞 분기보다</small></th><th>적자 회사</th><th>주가<small>여섯 달</small></th><th>주가<small>나라 가운데 회사 대비</small></th></tr></thead><tbody>{rows}</tbody></table></div></div><div class='ig'>{cards}</div>"
                    + (f"<h2>준비 중</h2><div class='soon'>{soon}</div>" if soon else ""), CSS + ideas.CSS)


def regenerate() -> int:
    ind.refresh()
    xs = [(c, c.payload(), ind.prices(c.Y), ind.exports(c.Y)) for c in ind.ALL.values()]
    return cp.save(PAGE, render_hub(xs)) + sum(cp.save(c.Y.page, render_one(c, d, px, ex)) for c, d, px, ex in xs)
