"""🏭 산업분석 화면 — `industry.html`(모아 보기)과 산업별 화면(틀은 `bot.chain_page`)."""
from __future__ import annotations

import html

from bot import chain_page as cp
from bot import industry as ind
from bot.feed_health import last, note
from bot.industry_catalog import SOON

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
<li>산업을 누르면 제품 마진, 분야별 회사, 설비 변화, 근거와 원문이 나옵니다.</li></ul></details>"""

PAGE_GUIDE = """<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
{margin}<li><b>단계</b>는 근거가 말하는 만큼만 적습니다. {steps}</li>
<li><b>매출 전년비와 영업이익률은 회사 전체 숫자</b>입니다. 원가 산업은 값이 오르기만 해도 매출이 늘어, 이익률을 함께 봐야 합니다. 한국은 DART 분기, 대만은 최근 석 달 월매출(이익률 없음), 나머지는 Yahoo 분기입니다.</li>
<li><b>원문 확인</b>은 서버가 기사·공시를 받아 회사 이름과 {word} 이야기, 숫자가 있는지 대조한 결과입니다. 내용 해석까지 보증하지는 않습니다. 원문과 어긋난 근거는 화면에서 빠집니다.</li>
<li><b>매주 수요일 07:45</b>에 새 소식·공시·회사 실적을 갱신합니다. 새 소식 찾기는 Claude 구독 한도를 쓰고, 오후까지 막히면 Gemini가 대신합니다(이때만 요금).</li></ul></details>"""
MARGIN_GUIDE = """<li><b>마진</b>은 우리나라 세관 자료로 계산합니다: 제품 1톤 수출단가 − {note}. 달마다 15일쯤 확정치가 나오면 갱신합니다.</li>
<li>실제 이익과는 다릅니다. 제품 1톤을 만드는 데 드는 원료가 1톤이 아니고 가공비·운임이 빠져 있습니다. <b>방향과 과거 대비 위치</b>를 보십시오. 계약 뒤 한두 달 지나 통관되므로 시세보다 늦습니다.</li>
<li><b>위치</b>는 2015년 이후 모든 달 가운데 지금 마진이 어디쯤인지입니다. 0이면 가장 좁고 100이면 가장 넓습니다. 한 달 수출이 500톤이 안 되면 단가가 흔들려 비워 둡니다.</li>
"""


def nav(page: str) -> str:
    tabs = [(PAGE, "🏭 전체"), *((c.Y.page, f"{c.T.emoji} {c.T.title}") for c in ind.ALL.values())]
    return "<div class='lay'>" + "".join(f"<a href='{p}'{' class=on' if p == page else ''}>{e(n)}</a>" for p, n in tabs) + "</div>"


def _p(v: float | None, unit: str = "%") -> str:
    return "<span class='flat'>—</span>" if v is None else f"<span class='{'up' if v > 0 else 'down' if v < 0 else 'flat'}'>{v:+.1f}{unit}</span>"


def render_one(c: ind.IndustryChain, d: dict, px: dict | None) -> str:
    y, st = c.Y, c.LABELS
    what = {"sales": "이미 했거나 실적으로 나옴", "order": "의결·계약·승인으로 정해짐", "test": "협의하거나 시험 중", "plan": "하겠다고 밝힘", "": "이 분야 회사지만 최근 근거가 없음"}
    steps = " · ".join(f"<span class='vd {k or 'none'}'>{e(st[k])}</span> {w}" for k, w in what.items())
    guide = PAGE_GUIDE.format(margin=MARGIN_GUIDE.format(note=e(y.margin.note)) if y.margin else "", steps=steps, word=e(c.T.about_word))
    d = {**d, "st": {k: st[k] for k in ("sales", "order", "test", "plan", "")}, "sw": f"{st['sales']}·{st['order']}", "day": "새 근거는 매주 수요일에 찾습니다", "op": 1, "tab": "px" if px else "part"}
    if px:
        d["px"] = px
    if y.plants:
        d["cap"] = {"note": y.plant_note, "rows": [[p.site, p.name, p.tk, p.delta, p.state, p.note] for p in y.plants]}
    return cp.render(d, c.T, sub="마진이 넓은가, 설비가 늘고 주는가, 누가 버티나" if px else "누가 무엇을 만들고 어디까지 왔나", market=y.market, hint=y.hint, nav=nav(y.page), lead=y.lead, bands=y.bands, guide=guide)


def render_hub(xs: list[tuple]) -> str:
    cards = ""
    for c, d, px in xs:
        p, y = ind.pulse(d), c.Y
        stats = (f"<div><small>매출 전년비</small>{_p(p['rev'])}</div><div><small>영업이익률(가운데값)</small>{'—' if p['op'] is None else str(p['op']) + '%'}</div>"
                 f"<div><small>1년 전보다</small>{_p(round(p['op'] - p['op0'], 1) if p['op'] is not None and p['op0'] is not None else None, '%p')}</div><div><small>적자 회사</small>{p['red']}/{p['m']}곳</div>")
        nw = "".join(f"<div class='nw'><span class='vd {x['s']}'>{e(c.LABELS[x['s']])}</span> <a class='link' href='{y.page}#c={e(x['t'])}'>{e(x['n'])}</a> <small>{x['ym'][2:4]}년 {int(x['ym'][5:])}월</small><p>{e(x['x'])} <a class='link' target='_blank' rel='noopener noreferrer' href='{e(x['u'])}'>원문</a></p></div>" for x in ind.news(d))
        cards += (f"<div class='card'><div class='hd'><h2>{c.T.emoji} {e(c.T.title)}</h2><a class='link' href='{y.page}'>자세히 →</a></div><p class='lead'>{e(y.lead)}</p><div class='stats'>{stats}</div>"
                  + (f"<p class='note'><b>제품 마진({px['ym'][2:4]}년 {int(px['ym'][5:])}월)</b> {e(px['say'])}</p>" if px else "") + nw + "</div>")
    soon = "".join(f"<span>{e(s)}</span>" for s in SOON)
    return cp.shell("🏭 산업분석", f"<h1>🏭 산업분석</h1><p class='sub'>산업마다 돈이 어디서 남고 판이 어떻게 바뀌나 · {e(note('industry') if last('industry') else '첫 자동 갱신은 07:45')}</p>{nav(PAGE)}{GUIDE}<div class='ig'>{cards}</div>"
                    + (f"<h2>준비 중</h2><div class='soon'>{soon}</div>" if soon else ""), CSS)


def regenerate() -> int:
    xs = [(c, c.payload(), ind.prices(c.Y)) for c in ind.ALL.values()]
    return cp.save(PAGE, render_hub(xs)) + sum(cp.save(c.Y.page, render_one(c, d, px)) for c, d, px in xs)
