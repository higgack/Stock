"""🇹🇼 대만 월매출 화면 — `tw_revenue.html` 과 그 화면이 묻는 `/api/tw_revenue`.

첫 화면에 전 회사 요약을 싣고(공급망 단계·업종·순위·전체 표), 한 회사·단계·업종의 긴 추이는 API 가 DB 에서 읽어 준다.
"""
from __future__ import annotations

import html
import json
import logging
import sqlite3

from bot import tw_revenue as tr
from bot import tw_links
from bot.ideas import CSS as BOX
from bot.ideas import panel
from bot.tw_supply import IND, KO, OF, STAGES

log = logging.getLogger("bot.tw_revenue_page")
PAGE = "tw_revenue.html"
FOCUS_W = .5              # 새 달을 발표한 회사가 (전월 매출 비중으로) 절반을 넘으면 화면의 기준 달을 그 달로 옮긴다
BIG, BIG_PY = 300_000, 100_000     # 순위에 올릴 크기(천 대만달러) — 이번 달 3억, 작년 같은 달 1억 대만달러 이상


def focus(cos: dict, rev: dict, new: str) -> str:
    return new if tr.progress(cos, rev, new)["w"] >= FOCUS_W else tr.add_months(new, -1)


def _sum(s: dict[str, int], ms: list[str]) -> int | None:
    return sum(s[m] for m in ms) if all(m in s for m in ms) else None


def _cos_of(cos: dict, *, stage: str = "", ind: str = "") -> list[str]:
    if stage:
        return [c for c in cos if (s := OF.get(c)) and s.key == stage]
    return [c for c, d in cos.items() if d["mk"] != "P" and (not ind or d["ind"] == ind)]


def _pairs(cos: dict, rev: dict, ym: str) -> list[dict]:
    try:
        return tw_links.pairs(cos, rev, ym)
    except Exception as exc:                                    # noqa: BLE001 — 곁들이가 본문을 막지 않게
        log.warning("대만 월매출: 한국 수출과의 상관을 못 쟀습니다 — %s", exc)
        return []


def payload(con: sqlite3.Connection) -> dict:
    from bot import tw_supply
    tw_supply.refresh()
    tw_links.refresh()
    new = tr.newest(con)
    if not new:
        return {"ym": "", "rows": [], "stages": [], "inds": []}
    cos, rev = tr.load(con)
    ym = focus(cos, rev, new)
    cum = {c: (v, p) for c, v, p in con.execute("SELECT code, v, py FROM cum WHERE ym=?", (ym,))}
    full = {c for c, in con.execute("SELECT code FROM hist WHERE ok=1")}      # 과거를 받은 회사만 연속·최고를 말할 수 있다
    yr = [f"{ym[:5]}{i:02d}" for i in range(1, int(ym[5:]) + 1)]
    inds = sorted({d["ind"] for d in cos.values()})
    sidx = {s.key: i for i, s in enumerate(STAGES)}
    rows = []
    for c, d in cos.items():
        s, v = rev[c], rev[c].get(ym)
        cv, cp = cum.get(c) or (_sum(s, yr), _sum(s, [tr.add_months(m, -12) for m in yr]))    # 거래소 표가 나오기 전에는 달마다 더한다
        rows.append([c, d["name"], KO.get(c, ""), d["en"], d["mk"], inds.index(d["ind"]), sidx[OF[c].key] if c in OF else -1,
                     v, tr.pct(v, s.get(tr.add_months(ym, -12))), tr.pct(v, s.get(tr.add_months(ym, -1))), tr.pct(cv, cp),
                     tr.streak(s, ym) if c in full else None, tr.record(s, ym), s.get(tr.add_months(ym, -12))])
    rows.sort(key=lambda r: -(r[7] or 0))

    def group(codes) -> dict:
        a = tr.agg(codes, rev, ym)
        y = [r[2] for r in tr.series(codes, rev, ym, start=tr.add_months(ym, -2))]      # 이력이 덜 찬 달은 빠진다
        return a | {"turn": 0 if len(y) < 3 or None in y else (y[2] > y[1] > y[0]) - (y[2] < y[1] < y[0])}
    fresh = [[c, at[:10], rev[c].get(new), tr.pct(rev[c].get(new), rev[c].get(tr.add_months(new, -12)))]
             for c, at in con.execute("SELECT code, at FROM seen WHERE ym=? AND at<>'' ORDER BY at DESC", (new,)) if c in cos]
    p = tr.progress(cos, rev, new)
    h = dict(con.execute("SELECT ok, COUNT(*) FROM hist GROUP BY ok").fetchall())
    listed = _cos_of(cos)
    return {"ym": ym, "new": new, "prog": p, "rows": rows, "fresh": fresh, "all": group(listed), "count": len(cos),
            "hist": [h.get(1, 0), h.get(0, 0), len(cos)],
            "at": max((tr.meta(con, f"at_{m}") for m in tr.MARKETS), default=""),
            "bad": [f"{tr.MARKETS[m]} 요약표를 못 받았습니다" for m in tr.MARKETS if tr.meta(con, f"why_{m}")],
            "ln": tw_links.table(), "rel": tw_links.REL, "pr": _pairs(cos, rev, ym),
            "mk": tr.MARKETS, "constr": tr.CONSTRUCTION,
            "inds": [{"k": i, "name": IND.get(i, i) or "미분류"} | group(_cos_of(cos, ind=i)) for i in inds],
            "stages": [{"k": s.key, "g": s.group, "name": s.name, "desc": s.desc} | group(_cos_of(cos, stage=s.key)) for s in STAGES]}


def render(d: dict) -> str:
    ym = d["ym"]
    when = f"{ym[:4]}년 {int(ym[5:])}월 매출" if ym else "첫 수집을 기다리는 중"
    data = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    at = f" · 원천 확인 {d['at'][5:16].replace('T', ' ')} KST" if d.get("at") else ""
    warn = f"<p class='warn'>⚠️ {html.escape(' · '.join(d['bad']))} — 지난 값을 보여 드립니다.</p>" if d.get("bad") else ""
    return ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'><title>💹 대만 월매출</title>"
            f"<style>{CSS}{BOX}</style></head><body>{THEME_JS}<div class='wrap'><div class='nav'><a href='market.html'>← 메인</a></div>"
            f"<h1>💹 대만 월매출</h1><p class='sub'>{html.escape(when)} · 단위 대만달러 · 대만 상장사는 매달 10일까지 전월 매출을 공시합니다{at}</p>{warn}{panel('tw')}"
            "<div class='find'><input id='q' type='search' autocomplete='off' "
            "placeholder='회사 찾기 — 대만 회사, 한국·미국 종목 (예: 2330, 폭스콘, 삼성전기, NVDA)' aria-label='회사 찾기'>"
            f"<div id='hits' class='hits' hidden></div></div>{GUIDE}<div id='main'></div>"
            f"<script id='data' type='application/json'>{data}</script><script>{JS}</script></div></body></html>")


def regenerate() -> bool:
    """내용이 바뀔 때만 쓴다."""
    from bot.dashboard import ARCHIVE_ROOT
    from bot.update_key import write_text_if_changed
    con = tr.connect()
    try:
        text = render(payload(con))
    finally:
        con.close()
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    return write_text_if_changed(ARCHIVE_ROOT / PAGE, text)


# ── API ──────────────────────────────────────────────────────────────
def _korea(names: tuple[str, ...], ym: str) -> list[dict]:
    """나란히 볼 한국 수출 품목의 월별 전년비 — 한국 수출 화면의 저장분을 읽기만 한다."""
    if not names:
        return []
    from trade import export_flow as ef
    from trade.export_catalog import ITEMS
    p = ef.db_path()
    if not p.exists():
        return []
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
    try:
        out = []
        for it in ITEMS:
            if it.name in names:
                s = {m: u for m, (u, _k) in ef.series(con, it).items()}
                y = [[m, tr.pct(v, s.get(tr.add_months(m, -12)))] for m, v in s.items() if m >= tr.add_months(ym, -35)]
                if any(v is not None for _m, v in y):
                    out.append({"name": it.name, "key": it.key, "yoy": y})
        return out
    finally:
        con.close()


def api(qs: dict[str, str]) -> dict:
    """c=회사코드 · s=단계 · i=업종 가운데 하나."""
    if not tr.db_path().exists():
        return {"ok": False, "why": "아직 첫 수집이 끝나지 않았습니다."}
    con = sqlite3.connect(f"file:{tr.db_path()}?mode=ro", uri=True, timeout=10)
    try:
        cos, rev = tr.load(con)
        new = tr.newest(con)
        if not new:
            return {"ok": False, "why": "아직 첫 수집이 끝나지 않았습니다."}
        code = qs.get("c", "")
        if code:
            d = cos.get(code)
            if not d:
                return {"ok": False, "why": f"{code} 는 월매출 명부에 없는 회사입니다."}
            s = rev[code]
            h = con.execute("SELECT ok, why FROM hist WHERE code=?", (code,)).fetchone()
            st = OF.get(code)
            return {"ok": True, "kind": "c", "code": code, "title": tr.label(d), "name": d["name"], "en": d["en"], "mk": tr.MARKETS[d["mk"]],
                    "ind": IND.get(d["ind"], d["ind"]), "stage": [st.key, st.name] if st else None, "ticker": tr.ticker(d),
                    "series": [[m, s[m], tr.pct(s[m], s.get(tr.add_months(m, -12)))] for m in sorted(s) if m >= tr.FIRST_YM],
                    "notes": con.execute("SELECT ym, text FROM note WHERE code=? ORDER BY ym DESC LIMIT 24", (code,)).fetchall(),
                    "hist": "" if h and h[0] else (h[1] if h else "과거 매출을 차례로 받는 중입니다. 지금은 최근 달과 작년 같은 달만 있습니다.")}
        ym = focus(cos, rev, new)
        st = next((x for x in STAGES if x.key == qs.get("s")), None)
        if st:
            codes, title, desc = _cos_of(cos, stage=st.key), st.name, st.desc
        elif any(d["ind"] == qs.get("i") for d in cos.values()):
            codes, title, desc = _cos_of(cos, ind=qs["i"]), IND.get(qs["i"], qs["i"]), "공식 업종"
        elif qs.get("all"):
            codes, title, desc = _cos_of(cos), "전체", "상장·장외·예비시장"
        else:
            return {"ok": False, "why": "그런 단계나 업종이 없습니다."}
        try:
            kr = _korea(st.kr, ym) if st else []
        except Exception as exc:                                # noqa: BLE001 — 곁들이가 본문을 막지 않게
            log.warning("대만 월매출: 한국 수출 비교 실패 — %s", exc)
            kr = []
        ser = tr.series(codes, rev, ym)
        return {"ok": True, "kind": "g", "title": title, "desc": desc, "ym": ym, "codes": codes, "series": ser, "kr": kr,
                "want": list(st.kr) if st else [], "hist": "" if len(ser) > 30 else "과거 매출을 차례로 받는 중이라 아직 짧습니다."}
    finally:
        con.close()


THEME_JS = ("<script>function applyDarkMode(){var h=(new Date().getUTCHours()+9)%24;document.body.classList.toggle('dark',h>=19||h<7);}"
            "applyDarkMode();setInterval(applyDarkMode,60000);</script>")

GUIDE = f"""<details class='guide'><summary>ℹ️ 이 화면 읽는 법</summary><ul>
<li>대만 거래소가 매달 공개하는 <b>연결 매출</b>입니다. 이익이 아닙니다. 상장·장외·예비시장(興櫃)에 비상장 공개회사까지 담았습니다. 합계와 순위에는 비상장을 넣지 않습니다.</li>
<li><b>단계 합계</b>는 회사 전체 매출을 더한 것입니다. 한 회사는 매출이 가장 큰 단계 하나에만 넣었습니다(폭스콘의 스마트폰 매출도 서버 칸에 들어 있습니다). 단계 구분은 공식 분류가 아니라 이 화면이 나눈 것입니다.</li>
<li><b>증감</b>은 두 달 모두 숫자가 있는 회사끼리만 견줍니다. 발표가 덜 끝난 달의 합계 금액은 작게 보이지만 증감률은 비틀리지 않습니다.</li>
<li><b>새 발표</b>는 회사마다 발표한 날 무렵 들어옵니다. 발표가 몰리는 매달 1~12일에는 매시간, 그 밖에는 하루 한 번 아직 안 낸 회사를 확인합니다. 발표 기간에는 공급망 단계와 매출 {tr.FAST_TOP}위 안의 회사는 서너 시간에 한 번, 작은 회사는 하루에 한 번 꼴로 확인합니다. 거래소가 모아서 내는 표(보통 중순)가 나오면 그 값과 변동 사유로 바꿉니다.</li>
<li>새 달은 발표한 회사가 매출 비중으로 절반을 넘으면 화면의 기준 달이 됩니다. 그 전에는 <b>순위 › 새 발표</b>에서 먼저 볼 수 있습니다.</li>
<li><b>순위</b>는 이번 달 {BIG // 100_000}억 대만달러, 작년 같은 달 {BIG_PY // 100_000}억 대만달러 이상인 회사만 올립니다. 건설은 준공 때 매출이 한꺼번에 잡혀 뺐습니다.</li>
<li><b>연속</b>은 전년보다 늘거나(+) 줄어든(−) 달이 몇 달째 이어졌는지, <b>최고</b>는 받아 둔 이력(2015년부터)에서 가장 큰 달인지입니다.</li>
<li><b>한국·미국 연결</b>은 대만 매출을 보고 어느 종목을 볼지 찾는 표입니다. '고객'과 '지분·장기계약'은 근거 글이 있는 것만 적었습니다(웹 검색으로 찾았고 전문을 다 읽지는 않았습니다). '같은 제품'은 사업이 겹친다는 뜻이며 거래 관계가 아닙니다.</li>
<li><b>같이 움직인 정도</b>는 최근 다섯 해 전년비끼리의 상관입니다(1에 가까울수록 함께 움직임). 두 숫자가 같은 경기를 탄다는 뜻이지 한쪽이 다른 쪽을 끌었다는 증거가 아닙니다. '몇 달 먼저'는 일곱 가지 어긋남 가운데 가장 높은 것을 고른 값이라 실제보다 좋게 보입니다.</li>
<li><b>변동 사유</b>는 회사가 공시에 적은 원문(중국어)입니다.</li></ul></details>"""

CSS = """
:root{--bg:#f7f8f9;--card:#fff;--border:#e4e5e9;--text:#282a30;--strong:#16171a;--muted:#5f6570;--accent:#3f51c4;--row:#eef0f2;--up:#c4161c;--down:#0a58d8;--bar:#8d9ccb;--hot:#8f5c00;--sel:#eceffb}
body.dark{--bg:#0b0c0e;--card:#141518;--border:#26272b;--text:#e2e3e6;--strong:#f7f8f8;--muted:#9aa0a9;--accent:#9aa2f0;--row:#1f2023;--up:#ef6b6f;--down:#6ea6fb;--bar:#5a6da8;--hot:#e0a94a;--sel:#1d2135}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 'Inter',-apple-system,'Apple SD Gothic Neo','Pretendard',sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1240px;margin:0 auto;padding:20px 16px 56px}
.nav{font-size:13px;margin-bottom:14px}.nav a{color:var(--accent);text-decoration:none}
h1{font-size:22px;margin:0 0 4px;color:var(--strong)}h2{font-size:15px;margin:0;color:var(--strong)}
.sub{color:var(--muted);font-size:13px;margin:0 0 14px}.warn{color:var(--hot);font-size:13px;margin:0 0 12px}
.find{position:relative;margin-bottom:10px}
.find input{width:100%;padding:11px 14px;font-size:15px;color:var(--text);background:var(--card);border:1px solid var(--border);border-radius:10px}
.find input:focus{outline:2px solid var(--accent);outline-offset:-1px}
.hits{position:absolute;z-index:9;left:0;right:0;top:46px;max-height:380px;overflow:auto;background:var(--card);border:1px solid var(--border);border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.22)}
.hits button{display:flex;gap:10px;width:100%;padding:9px 14px;text-align:left;border:0;background:none;color:var(--text);font:inherit;cursor:pointer}
.hits button:hover,.hits button:focus{background:var(--sel);outline:0}.hits small{color:var(--muted);min-width:52px;flex:none}
.guide{font-size:13px;margin-bottom:14px;color:var(--muted)}.guide summary{cursor:pointer;color:var(--accent)}.guide li{margin:3px 0}.guide b{color:var(--text)}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:14px}
.hd{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px}.segs{display:flex;gap:8px;flex-wrap:wrap}
.seg{display:inline-flex;border:1px solid var(--border);border-radius:8px;overflow:hidden}
.seg button{border:0;background:none;color:var(--muted);font:inherit;font-size:12.5px;padding:5px 11px;cursor:pointer}
.seg button.on{background:var(--accent);color:var(--card);font-weight:600}
.tabs{display:flex;gap:4px;margin-bottom:14px;border-bottom:1px solid var(--border);overflow-x:auto}
.tabs button{border:0;background:none;color:var(--muted);font:inherit;font-size:14.5px;padding:8px 14px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
.tabs button.on{color:var(--strong);font-weight:650;border-bottom-color:var(--accent)}
.up{color:var(--up)}.down{color:var(--down)}.flat{color:var(--muted)}
.stats{display:flex;flex-wrap:wrap;gap:8px 28px}.stats div{font-size:16px;font-weight:650;color:var(--strong)}.stats small{display:block;font-size:12px;font-weight:400;color:var(--muted)}
.grp{font-size:13px;font-weight:650;color:var(--muted);margin:16px 0 8px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
.tile{display:flex;flex-direction:column;justify-content:flex-start;width:100%;text-align:left;background:var(--card);border:1px solid var(--border);border-radius:12px;padding:12px 14px;color:var(--text);font:inherit;cursor:pointer}
.tile:hover{border-color:var(--accent)}.tile b{display:block;color:var(--strong);font-size:14.5px}.tile small{color:var(--muted);font-size:12px}
.tile .big{display:block;font-size:24px;font-weight:300;line-height:1.25;margin:6px 0 2px}
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th{color:var(--muted);font-weight:500;font-size:12px;text-align:right;padding:6px;border-bottom:1px solid var(--border);white-space:nowrap}
th button{border:0;background:none;color:inherit;font:inherit;cursor:pointer;padding:0}th button.on{color:var(--accent);font-weight:650}
td{padding:7px 6px;text-align:right;border-bottom:1px solid var(--row);font-variant-numeric:tabular-nums;white-space:nowrap}
th:first-child,td:first-child{text-align:left}td.l,th.l{text-align:left}td.w{white-space:normal;min-width:260px;color:var(--muted);font-size:12.5px;text-align:left}
td.g,th.g{text-align:left;white-space:normal;min-width:260px}.lk{margin-bottom:5px}.k{white-space:nowrap}tr.mark{background:var(--sel)}
th small{display:block;font-size:11px;font-weight:400;line-height:1.35}
td small{display:block;color:var(--muted);font-size:11.5px;line-height:1.35}
tr.pick{cursor:pointer}tr.pick:hover{background:var(--sel)}
.link{border:0;background:none;padding:0;color:var(--accent);font:inherit;cursor:pointer;text-align:left;text-decoration:none}
.tag{display:inline-block;font-size:11px;border:1px solid var(--border);border-radius:5px;padding:0 5px;color:var(--hot);margin-left:5px}
.more{border:0;background:none;color:var(--accent);font:inherit;font-size:13px;cursor:pointer;padding:10px 6px}
select{font:inherit;font-size:13px;color:var(--text);background:var(--card);border:1px solid var(--border);border-radius:8px;padding:5px 8px;max-width:190px}
.top{display:flex;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:12px}.top h2{font-size:22px}.top small{color:var(--muted);font-size:12.5px}
.chart{width:100%;height:280px;display:block;touch-action:pan-y}
.read{font-size:13px;color:var(--muted);min-height:20px;margin-bottom:4px}.read b{color:var(--strong)}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--muted);margin:4px 0 6px}.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:5px;vertical-align:3px}
.note{font-size:12.5px;color:var(--muted);margin:8px 0 0}
.empty{padding:36px 0;text-align:center;color:var(--muted)}
@media(max-width:640px){.wrap{padding:14px 12px 40px}.tiles{grid-template-columns:1fr 1fr}.tile .big{font-size:20px}td.l,th.l{display:none}td.g,th.g{min-width:150px}.k{display:none}}
"""

JS = r"""
(function(){
'use strict';
var D=JSON.parse(document.getElementById('data').textContent),$=function(s){return document.querySelector(s)};
var S={tab:'chain',rank:'up',mk:'',ind:'',lk:'KR',sort:7,dir:-1,n:60,span:'all'},seq=0,CUR=null,COL={C:0,N:1,K:2,E:3,M:4,I:5,G:6,V:7,Y:8,O:9,T:10,R:11,X:12,P:13},BY={};
D.rows.forEach(function(r){BY[r[0]]=r});
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function money(v){if(v==null)return '—';if(!v)return '0';var a=Math.abs(v),s=v<0?'−':'';if(a>=1e9)return s+(a/1e9).toFixed(2)+'조';if(a>=1e7)return s+Math.round(a/1e5).toLocaleString()+'억';if(a>=1e5)return s+(a/1e5).toFixed(1)+'억';return s+Math.round(a/10).toLocaleString()+'만'}
function pct(p){if(p==null)return '<span class="flat">—</span>';var a=Math.abs(p);return '<span class="'+(p>0?'up':p<0?'down':'flat')+'">'+(p>0?'+':p<0?'−':'')+(a>=1000?Math.round(a).toLocaleString():a.toFixed(1))+'%</span>'}
function ymk(m){return m.slice(0,4)+'년 '+(+m.slice(5))+'월'}
function nm(r){return r[COL.K]||r[COL.E]||r[COL.N]}
function seg(id,o,cur){return '<span class="seg" data-seg="'+id+'">'+o.map(function(x){return '<button type="button" data-v="'+x[0]+'"'+(x[0]===cur?' class="on" aria-pressed="true"':' aria-pressed="false"')+'>'+x[1]+'</button>'}).join('')+'</span>'}
function co(r,more){return '<button type="button" class="link">'+esc(nm(r))+'</button>'+(r[COL.X]?'<span class="tag" title="받아 둔 이력에서 가장 큰 달">최고</span>':'')+'<small>'+esc(r[0])+' '+esc(r[COL.N])+(more||'')+'</small>'}
function run(n){return n?'<span class="'+(n>0?'up':'down')+'">'+(n>0?'+':'−')+Math.abs(n)+'달</span>':'<span class="flat">—</span>'}

/* 목록 화면 */
function home(){
 CUR=null;
 if(!D.ym){$('#main').innerHTML='<div class="card"><p class="empty">첫 수집을 기다리는 중입니다. 몇 분 뒤 다시 열어 주십시오.</p></div>';return}
 var a=D.all,ls=D.rows.filter(function(r){return r[COL.M]!=='P'&&r[COL.Y]!=null}),up=ls.filter(function(r){return r[COL.Y]>0}).length,rec=ls.filter(function(r){return r[COL.X]}).length;
 var h='<div class="card"><div class="stats"><div><small>'+ymk(D.ym)+' 전체</small>'+money(a.v)+' <span>'+pct(a.yoy)+'</span></div><div><small>전월보다</small>'+pct(a.mom)+'</div><div><small>전년보다 늘어난 회사</small>'+up.toLocaleString()+' / '+ls.length.toLocaleString()+'곳</div><div><small>매출 최고치</small>'+rec+'곳</div><div><small>'+ymk(D.new)+' 발표</small>'+D.prog.n.toLocaleString()+' / '+D.prog.of.toLocaleString()+'곳</div></div>';
 if(D.hist[0]+D.hist[1]<D.hist[2])h+='<p class="note">과거 매출을 차례로 받는 중입니다('+(D.hist[0]+D.hist[1]).toLocaleString()+' / '+D.hist[2].toLocaleString()+'곳). 연속·최고 표시는 이력이 찬 회사부터 나옵니다.</p>';
 h+='</div><div class="tabs" role="tablist">'+[['chain','공급망'],['ind','업종'],['rank','순위'],['link','한국·미국 연결'],['all','전체 기업']].map(function(t){return '<button type="button" role="tab" data-tab="'+t[0]+'" aria-selected="'+(S.tab===t[0])+'"'+(S.tab===t[0]?' class="on"':'')+'>'+t[1]+'</button>'}).join('')+'</div><div id="pane"></div>';
 $('#main').innerHTML=h;pane()}
function pane(){({chain:chain,ind:inds,rank:rank,link:links,all:all})[S.tab]()}
function chain(){
 var g='',h='';D.stages.forEach(function(s){if(s.g!==g){if(g)h+='</div>';g=s.g;h+='<div class="grp">'+esc(g)+'</div><div class="tiles">'}
  var t=s.turn>0?' · 증가율 석 달째 올라감':s.turn<0?' · 증가율 석 달째 내려감':'';
  h+='<button type="button" class="tile" data-go="s='+s.k+'"><b>'+esc(s.name)+'</b><small>'+esc(s.desc)+'</small><span class="big">'+pct(s.yoy)+'</span><small>'+money(s.v)+' · 전월 '+pct(s.mom)+t+'</small></button>'});
 $('#pane').innerHTML=h+'</div><p class="note">큰 숫자는 전년 같은 달 대비입니다. 누르면 추이와 회사 목록이 나옵니다.</p>'}
function inds(){
 var a=D.inds.filter(function(i){return i.n}).sort(function(x,y){return y.v-x.v});
 $('#pane').innerHTML='<div class="card"><div class="scroll"><table><tr><th>업종</th><th>매출</th><th>전년비</th><th>전월비</th><th>발표</th></tr>'+a.map(function(i){return '<tr class="pick" data-go="i='+encodeURIComponent(i.k)+'"><td><button type="button" class="link">'+esc(i.name)+'</button></td><td>'+money(i.v)+'</td><td>'+pct(i.yoy)+'</td><td>'+pct(i.mom)+'</td><td>'+i.n+' / '+i.of+'곳</td></tr>'}).join('')+'</table></div><p class="note">대만 거래소의 공식 업종입니다. 비상장은 넣지 않았습니다.</p></div>'}
function big(r){return r[COL.M]!=='P'&&r[COL.V]>=__BIG__&&r[COL.P]>=__BIGPY__&&D.inds[r[COL.I]].k!==D.constr}
function rank(){
 var k=S.rank,a,h='<div class="card"><div class="hd"><h2>'+({up:'급증',down:'급감',rec:'최고치',run:'오래 늘어난 곳',fresh:'새 발표'})[k]+'</h2>'+seg('rank',[['up','급증'],['down','급감'],['rec','최고치'],['run','연속 증가'],['fresh','새 발표']],k)+'</div>';
 if(k==='fresh'){
  a=D.fresh.filter(function(f){return BY[f[0]]});var n=a.length;a=a.slice(0,S.n);
  h+=n?'<p class="note">'+ymk(D.new)+' 매출을 새로 낸 회사 '+n.toLocaleString()+'곳 — 이 화면이 처음 본 날 기준, 최근 순입니다.</p><div class="scroll"><table><tr><th>회사</th><th>본 날</th><th>매출</th><th>전년비</th></tr>'+a.map(function(f){return '<tr class="pick" data-go="c='+f[0]+'"><td>'+co(BY[f[0]])+'</td><td>'+esc(f[1].slice(5))+'</td><td>'+money(f[2])+'</td><td>'+pct(f[3])+'</td></tr>'}).join('')+'</table></div>'+(n>S.n?'<button type="button" class="more" data-more="1">더 보기('+(n-S.n)+'곳)</button>':'')
   :'<p class="empty">'+ymk(D.new)+' 매출은 이 화면을 처음 켰을 때 이미 나와 있어 발표 순서를 알 수 없습니다. 다음 달 발표부터 여기에 쌓입니다.</p>';
  $('#pane').innerHTML=h+'</div>';return}
 a=D.rows.filter(function(r){return big(r)&&(k==='rec'?r[COL.X]:k==='run'?r[COL.R]>=3:k==='up'?r[COL.Y]>0:r[COL.Y]<0)});
 a.sort(k==='run'?function(x,y){return y[COL.R]-x[COL.R]||y[COL.V]-x[COL.V]}:k==='rec'?function(x,y){return y[COL.V]-x[COL.V]}:k==='up'?function(x,y){return y[COL.Y]-x[COL.Y]}:function(x,y){return x[COL.Y]-y[COL.Y]});
 $('#pane').innerHTML=h+table(a,false)+'</div>'}
function table(a,head){
 var n=a.length,c=[[COL.V,'매출'],[COL.Y,'전년비'],[COL.O,'전월비'],[COL.T,'올해 누적'],[COL.R,'연속']];
 if(!n)return '<p class="empty">해당하는 회사가 없습니다'+(D.hist[0]<D.hist[2]/2&&(S.rank==='rec'||S.rank==='run')&&!head?'. 과거 매출을 받는 중이라 아직 판정할 수 없습니다':'')+'.</p>';
 return '<div class="scroll"><table><tr><th>회사</th><th class="l">단계·업종</th>'+c.map(function(x){return '<th>'+(head?'<button type="button" data-sort="'+x[0]+'"'+(S.sort===x[0]?' class="on"':'')+'>'+x[1]+(S.sort===x[0]?(S.dir<0?' ▼':' ▲'):'')+'</button>':x[1])+'</th>'}).join('')+'</tr>'
 +a.slice(0,S.n).map(function(r){return '<tr class="pick" data-go="c='+esc(r[0])+'"><td>'+co(r,r[COL.M]==='L'?'':' · '+D.mk[r[COL.M]])+'</td><td class="l">'+esc(r[COL.G]>=0?D.stages[r[COL.G]].name:D.inds[r[COL.I]].name)+'</td><td>'+money(r[COL.V])+'</td><td>'+pct(r[COL.Y])+'</td><td>'+pct(r[COL.O])+'</td><td>'+pct(r[COL.T])+'</td><td>'+run(r[COL.R])+'</td></tr>'}).join('')+'</table></div>'
 +(n>S.n?'<button type="button" class="more" data-more="1">더 보기('+(n-S.n).toLocaleString()+'곳 남음)</button>':'')}
function all(){
 var a=D.rows.filter(function(r){return (S.mk?r[COL.M]===S.mk:true)&&(S.ind===''||r[COL.I]===+S.ind)}),k=S.sort,d=S.dir;
 a=a.filter(function(r){return r[k]!=null}).sort(function(x,y){return (x[k]-y[k])*d}).concat(a.filter(function(r){return r[k]==null}));
 $('#pane').innerHTML='<div class="card"><div class="hd"><h2>'+a.length.toLocaleString()+'곳</h2><div class="segs"><select id="mk" aria-label="시장"><option value="">모든 시장</option>'+Object.keys(D.mk).map(function(m){return '<option value="'+m+'"'+(S.mk===m?' selected':'')+'>'+esc(D.mk[m])+'</option>'}).join('')+'</select><select id="ind" aria-label="업종"><option value="">모든 업종</option>'+D.inds.map(function(i,x){return [i.name,x]}).sort(function(x,y){return x[0]<y[0]?-1:1}).map(function(i){return '<option value="'+i[1]+'"'+(S.ind===String(i[1])?' selected':'')+'>'+esc(i[0])+'</option>'}).join('')+'</select></div></div>'+table(a,true)+'</div>'}

/* 한국·미국 연결 */
function src(l){                                          /* 이어진 대만 회사나 단계 → [이름, 이동, 전년비] */
 if(l[0].charAt(0)==='@'){var s=D.stages.filter(function(x){return x.k===l[0].slice(1)})[0];return s?[s.name+' 단계','s='+s.k,s.yoy]:null}
 var r=BY[l[0]];return r?[nm(r),'c='+r[0],r[COL.Y]]:null}
function chip(l){var x=src(l);if(!x)return '';return '<div class="lk"><button type="button" class="link" data-go="'+esc(x[1])+'">'+esc(x[0])+'</button> '+pct(x[2])+'<small>'+esc(D.rel[l[1]])+' · '+esc(l[2])+(l[3]?' <a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(l[3])+'">근거 ↗</a>':'')+'</small></div>'}
function mid(c){var v=c.l.map(src).filter(function(x){return x&&x[2]!=null}).map(function(x){return x[2]}).sort(function(a,b){return a-b});if(!v.length)return null;var k=v.length>>1;return Math.round((v.length%2?v[k]:(v[k-1]+v[k])/2)*10)/10}
function links(){
 var a=D.ln.filter(function(c){return c.m===S.lk}).map(function(c){return [c,mid(c)]}).sort(function(x,y){return (y[1]==null?-1e9:y[1])-(x[1]==null?-1e9:x[1])});
 var h='<div class="card"><div class="hd"><h2>'+(S.lk==='KR'?'한국':'미국')+' 종목 '+a.length+'곳</h2>'+seg('lk',[['KR','한국'],['US','미국']],S.lk)+'</div><p class="note">'+ymk(D.ym)+' 대만 매출 전년비입니다. 이어진 회사들의 가운데값이 큰 순서로 놓았습니다.</p><div class="scroll"><table><tr><th>종목</th><th>전년비</th><th class="g">이어진 대만 회사</th></tr>'
 +a.map(function(x){var c=x[0];return '<tr id="t-'+esc(c.t)+'"><td><a class="link" href="lookup/'+encodeURIComponent(c.t)+'">'+esc(c.n)+'</a><small>'+esc(c.t)+'</small></td><td>'+pct(x[1])+(c.l.length>1?'<small class="k">'+c.l.filter(src).length+'곳 가운데값</small>':'')+'</td><td class="g">'+c.l.map(chip).join('')+'</td></tr>'}).join('')+'</table></div></div>';
 h+='<div class="card"><div class="hd"><h2>대만 매출과 한국 수출, 얼마나 같이 움직였나</h2></div>';
 h+=D.pr.length?'<div class="scroll"><table><tr><th>대만 단계 → 한국 수출 품목</th><th>같은 달</th><th>가장 높을 때</th><th>대만 최근</th><th>한국 최근</th></tr>'+D.pr.map(function(p){return '<tr><td><button type="button" class="link" data-go="s='+p.s+'">'+esc(p.sn)+'</button> → <a class="link" href="trade/export_flow.html#item='+encodeURIComponent(p.hs)+'">'+esc(p.k)+'</a><small>'+p.n+'달로 쟀습니다</small></td><td>'+p.r0.toFixed(2)+'</td><td>'+p.r.toFixed(2)+'<small>'+(p.lag>0?'대만이 '+p.lag+'달 먼저':p.lag<0?'한국이 '+(-p.lag)+'달 먼저':'같은 달')+'</small></td><td>'+pct(p.ty)+'<small>'+ymk(p.tm)+'</small></td><td>'+pct(p.ky)+'<small>'+ymk(p.km)+'</small></td></tr>'}).join('')+'</table></div>'
  :'<p class="empty">대만과 한국 수출이 함께 있는 달이 세 해를 넘으면 여기에 나옵니다. 아직 자료를 받는 중입니다.</p>';
 $('#pane').innerHTML=h+'</div>'}
function near(d){                                         /* 회사·단계를 볼 때 이어진 한국·미국 종목 */
 var k=d.kind==='c'?[d.code].concat(d.stage?['@'+d.stage[0]]:[]):(function(s){return s?['@'+s.k].concat(d.codes):[]})(D.stages.filter(function(x){return x.name===d.title})[0]),h='';
 D.ln.forEach(function(c){var l=c.l.filter(function(x){return k.indexOf(x[0])>=0});if(!l.length)return;
  h+='<tr><td><a class="link" href="lookup/'+encodeURIComponent(c.t)+'">'+esc(c.n)+'</a><small>'+esc(c.t)+'</small></td><td class="g">'+l.map(function(x){var s=src(x);return s?'<div class="lk">'+esc(D.rel[x[1]])+' · '+esc(x[2])+(d.kind==='g'&&x[0].charAt(0)!=='@'?' <span class="flat">('+esc(s[0])+')</span>':'')+(x[3]?' <a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(x[3])+'">근거 ↗</a>':'')+'</div>':''}).join('')+'</td></tr>'});
 return h?'<div class="card"><div class="hd"><h2>이 매출로 볼 한국·미국 종목</h2></div><div class="scroll"><table><tr><th>종목</th><th class="g">관계</th></tr>'+h+'</table></div></div>':''}

/* 자세히 */
function detail(d){
 CUR=d;var s=d.series,last=s[s.length-1],by={};s.forEach(function(r){by[r[0]]=r});
 var h='<p class="nav"><button type="button" class="link" data-go="">← 목록</button></p><div class="card"><div class="top"><div><h2>'+esc(d.title)+'</h2><small>';
 if(d.kind==='c')h+=esc(d.code)+' '+esc(d.name)+(d.en&&d.en!==d.title?' · '+esc(d.en):'')+' · '+esc(d.mk)+' · '+esc(d.ind)+(d.stage?' · <button type="button" class="link" data-go="s='+d.stage[0]+'">'+esc(d.stage[1])+' 단계</button>':'')+(d.ticker?' · <a class="link" href="lookup/'+encodeURIComponent(d.ticker)+'">종목 조회 ↗</a>':'');
 else h+=esc(d.desc)+' · '+d.codes.length+'곳';
 h+='</small></div></div>';
 if(!last){$('#main').innerHTML=h+'<p class="empty">매출 자료가 없습니다.</p></div>';return}
 var r=BY[d.code]||[],g=d.kind==='g'?(D.stages.concat(D.inds).filter(function(x){return x.name===d.title})[0]||D.all):null;
 h+='<div class="stats"><div><small>'+ymk(last[0])+'</small>'+money(last[1])+'</div><div><small>전년 같은 달</small>'+pct(last[2])+'</div>';
 var pm=s.length>1?s[s.length-2]:null;
 if(d.kind==='c'){h+='<div><small>전월</small>'+pct(pm&&pm[1]>0&&next(pm[0])===last[0]?Math.round((last[1]-pm[1])/pm[1]*1000)/10:null)+'</div><div><small>올해 누적(전년비)</small>'+pct(r[COL.T])+'</div><div><small>연속</small>'+run(r[COL.R]||0)+'</div>'}
 else h+='<div><small>전월</small>'+pct(g.mom)+'</div>';
 h+='</div>'+(d.hist?'<p class="note">'+esc(d.hist)+'</p>':'')+'</div>';
 h+='<div class="card"><div class="hd"><h2>월별 매출</h2>'+seg('span',[['all','2015년부터'],['60','5년'],['24','2년']],S.span)+'</div><div id="read" class="read"></div><div id="bars"></div></div>';
 var ys=s.filter(function(x){return x[2]!=null}).length;
 if(ys>1)h+='<div class="card"><div class="hd"><h2>전년 같은 달 대비'+(d.kr&&d.kr.length?' — 한국 수출과 나란히':'')+'</h2></div><div id="leg" class="legend"></div><div id="line"></div>'+(d.kr&&d.kr.length?'<p class="note">한국은 관세청 수출액(달러), 대만은 회사 매출(대만달러)입니다. 같은 눈금의 증감률이지만 통화와 범위가 달라 방향을 보는 용도입니다.</p>':d.want&&d.want.length?'<p class="note">한국 수출 자료(한국 수출 화면)를 아직 받지 못해 비교 선은 비어 있습니다.</p>':'')+'</div>';
 h+='<!--near-->';
 if(d.kind==='c')h+=(d.notes.length?'<div class="card"><div class="hd"><h2>회사가 적은 변동 사유</h2></div><div class="scroll"><table>'+d.notes.map(function(n){return '<tr><td>'+ymk(n[0])+'</td><td class="w">'+esc(n[1])+' <a class="link" target="_blank" rel="noopener" href="https://translate.google.com/?sl=zh-TW&tl=ko&op=translate&text='+encodeURIComponent(n[1])+'">번역 ↗</a></td></tr>'}).join('')+'</table></div></div>':'');
 else{var a=d.codes.map(function(c){return BY[c]}).filter(Boolean).sort(function(x,y){return (y[COL.V]||0)-(x[COL.V]||0)});h+='<div class="card"><div class="hd"><h2>회사 '+a.length+'곳</h2></div><div id="cos">'+table(a,false)+'</div></div>'}
 h=h.replace('<!--near-->',near(d));$('#main').innerHTML=h;bars();if(ys>1)lines()}
function next(m){var i=+m.slice(0,4)*12+ +m.slice(5);return Math.floor(i/12)+'-'+('0'+(i%12+1)).slice(-2)}
function cut(){                                          /* 빠진 달은 빈자리로 둔다 — 붙여 그리면 이어진 달로 읽힌다 */
 var s=CUR.series,by={},o=[],m=s[0][0],e=s[s.length-1][0];s.forEach(function(r){by[r[0]]=r});
 while(m<=e&&o.length<400){o.push(by[m]||[m,null,null]);m=next(m)}
 return S.span==='all'?o:o.slice(-S.span)}
function wide(q){return Math.max(300,$(q).clientWidth||1100)}
function bars(){
 var a=cut(),W=wide('#bars'),H=280,L=56,B=22,w=(W-L)/a.length,m=Math.max.apply(null,a.map(function(r){return r[1]||0}).concat([1])),h='';
 [0,.5,1].forEach(function(t){var y=8+(H-B-8)*(1-t);h+='<line x1="'+L+'" x2="'+W+'" y1="'+y+'" y2="'+y+'" stroke="var(--row)"/><text x="'+(L-6)+'" y="'+(y+4)+'" text-anchor="end" font-size="11" fill="var(--muted)">'+money(m*t)+'</text>'});
 a.forEach(function(r,i){var b=(H-B-8)*Math.max(r[1],0)/m;h+='<rect x="'+(L+i*w+w*.12).toFixed(2)+'" y="'+(H-B-b).toFixed(2)+'" width="'+(w*.76).toFixed(2)+'" height="'+b.toFixed(2)+'" fill="var('+(i>=a.length-12?'--hot':'--bar')+')"/>';
  if((r[0].slice(5)==='01'&&(a.length<=60||+r[0].slice(0,4)%(W<500?4:2)===(W<500?3:1)))||(i===0&&a.length<14))h+='<text x="'+(L+i*w).toFixed(1)+'" y="'+(H-6)+'" font-size="11" fill="var(--muted)">'+(a.length<14?r[0]:r[0].slice(0,4))+'</text>'});
 var box=$('#bars');box.innerHTML='<svg class="chart" viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" role="img" aria-label="월별 매출 막대">'+h+'</svg>';
 function read(i){$('#read').innerHTML='<b>'+ymk(a[i][0])+'</b> · '+(a[i][1]==null?'아직 자료 없음':money(a[i][1]))+' · 전년비 '+pct(a[i][2])}
 function at(e){var b=box.firstChild.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*W;read(Math.max(0,Math.min(a.length-1,Math.floor((x-L)/w))))}
 box.onpointermove=at;box.onpointerdown=at;box.onpointerleave=function(){read(a.length-1)};read(a.length-1)}
function lines(){
 var s=cut().slice(-36),C=['--accent','--hot','--up'],all=[{name:CUR.title+(CUR.kind==='g'?'(대만)':''),d:s.map(function(r){return [r[0],r[2]]})}].concat((CUR.kr||[]).map(function(k){return {name:'한국 '+k.name+' 수출',d:k.yoy}}));
 var ms=[],m=s[0][0],end=s[s.length-1][0];while(m<=end&&ms.length<60){ms.push(m);m=next(m)}
 var v=[];all.forEach(function(l){l.m={};l.d.forEach(function(x){if(x[1]!=null&&ms.indexOf(x[0])>=0){l.m[x[0]]=x[1];v.push(x[1])}})});
 v.sort(function(a,b){return a-b});var hi=Math.max(20,v[v.length-1]),lo=Math.min(0,v[0]);if(hi>400)hi=400;
 var W=wide('#line'),H=280,L=56,B=22,h='';function X(i){return L+(W-L-8)*(ms.length<2?0:i/(ms.length-1))}function Y(p){return 8+(H-B-8)*(hi-Math.min(p,hi))/(hi-lo)}
 [lo,0,hi/2,hi].filter(function(t,i,a){return a.indexOf(t)===i}).forEach(function(t){h+='<line x1="'+L+'" x2="'+W+'" y1="'+Y(t)+'" y2="'+Y(t)+'" stroke="var('+(t===0?'--border':'--row')+')"/><text x="'+(L-6)+'" y="'+(Y(t)+4)+'" text-anchor="end" font-size="11" fill="var(--muted)">'+(t>0?'+':'')+Math.round(t)+'%</text>'});
 ms.forEach(function(k,i){if(k.slice(5)==='01'||(i===0&&ms.length<14))h+='<text x="'+X(i)+'" y="'+(H-6)+'" font-size="11" fill="var(--muted)">'+k.slice(0,4)+(k.slice(5)==='01'?'':'-'+k.slice(5))+'</text>'});
 all.forEach(function(l,j){var p='',on=false;ms.forEach(function(k,i){if(l.m[k]==null){on=false;return}p+=(on?'L':'M')+X(i).toFixed(1)+' '+Y(l.m[k]).toFixed(1);on=true});h+='<path d="'+p+'" fill="none" stroke="var('+C[j%3]+')" stroke-width="'+(j?1.6:2.4)+'"/>'});
 $('#line').innerHTML='<svg class="chart" viewBox="0 0 '+W+' '+H+'" preserveAspectRatio="none" role="img" aria-label="전년 같은 달 대비 증감률 선">'+h+'</svg>';
 $('#leg').innerHTML=all.map(function(l,j){var x=l.m[end];return '<span><i style="background:var('+C[j%3]+')"></i>'+esc(l.name)+(x==null?'':' '+(x>0?'+':'')+x.toFixed(1)+'%')+'</span>'}).join('')+(v[v.length-1]>400?'<span>400% 넘는 값은 위에서 잘랐습니다</span>':'')}

/* 이동 */
function go(h){if(location.hash.slice(1)===h)route();else if(h)location.hash=h;else history.pushState(null,'',location.pathname+location.search),route()}
function route(){
 var h=decodeURIComponent(location.hash.slice(1)),m=h.match(/^([cis])=(.+)$/),my=++seq;S.n=60;
 if(!m)return home();
 $('#main').innerHTML='<div class="card"><p class="empty">불러오는 중입니다.</p></div>';
 fetch('api/tw_revenue?'+m[1]+'='+encodeURIComponent(m[2]),{credentials:'include',cache:'no-store'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.json()}).then(function(d){if(my!==seq)return;
  if(!d.ok){$('#main').innerHTML='<div class="card"><p class="empty">'+esc(d.why)+'</p></div>';return}detail(d);window.scrollTo(0,0)}).catch(function(e){if(my===seq)$('#main').innerHTML='<div class="card"><p class="empty">불러오지 못했습니다('+esc(e.message)+'). 새로 고쳐 주십시오.</p></div>'})}
window.addEventListener('hashchange',route);window.addEventListener('popstate',function(){if(!location.hash)route()});
window.addEventListener('resize',function(){if(CUR&&$('#bars')){bars();if($('#line'))lines()}});
document.addEventListener('change',function(e){if(e.target.id==='mk'){S.mk=e.target.value;S.n=60;all()}if(e.target.id==='ind'){S.ind=e.target.value;S.n=60;all()}});
document.addEventListener('click',function(e){
 var b=e.target.closest('[data-seg] button');if(b){var k=b.parentNode.dataset.seg;S[k]=b.dataset.v;S.n=60;if(k==='rank')return rank();if(k==='lk')return links();b.parentNode.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b)});bars();if($('#line'))lines();return}
 b=e.target.closest('[data-tab]');if(b){S.tab=b.dataset.tab;S.n=60;return home()}
 b=e.target.closest('[data-sort]');if(b){var c=+b.dataset.sort;S.dir=S.sort===c?-S.dir:-1;S.sort=c;return all()}
 if(e.target.closest('[data-more]')){S.n+=200;if(CUR){var a=CUR.codes.map(function(c){return BY[c]}).filter(Boolean).sort(function(x,y){return (y[COL.V]||0)-(x[COL.V]||0)});$('#cos').innerHTML=table(a,false)}else pane();return}
 if(e.target.closest('a'))return;
 b=e.target.closest('[data-link]');if(b){var t=b.dataset.link;S.tab='link';S.lk=/\.K[SQ]$/.test(t)?'KR':'US';$('#hits').hidden=true;$('#q').value='';history.replaceState(null,'',location.pathname+location.search);home();var w=document.getElementById('t-'+t);if(w){w.classList.add('mark');w.scrollIntoView({block:'center'})}return}
 b=e.target.closest('[data-go]');if(b){$('#hits').hidden=true;$('#q').value='';return go(b.dataset.go)}
 if(!e.target.closest('.find'))$('#hits').hidden=true});
$('#q').addEventListener('input',function(){var s=this.value.replace(/\s/g,'').toLowerCase(),box=$('#hits');if(!s){box.hidden=true;return}
 function has(x){return x.replace(/\s/g,'').toLowerCase().indexOf(s)>=0}
 var a=D.rows.filter(function(r){return r[0].indexOf(s)===0||has(r[COL.K])||has(r[COL.E])||has(r[COL.N])});
 a.sort(function(x,y){return (y[0]===s)-(x[0]===s)});
 var ks=D.ym?D.ln.filter(function(c){return c.t.toLowerCase().indexOf(s)===0||has(c.n)}):[];
 box.innerHTML=a.slice(0,30).map(function(r){return '<button type="button" data-go="c='+esc(r[0])+'"><small>'+esc(r[0])+'</small><span>'+esc(nm(r))+' · '+esc(r[COL.N])+'</span></button>'}).join('')+ks.map(function(c){return '<button type="button" data-link="'+esc(c.t)+'"><small>'+(c.m==='KR'?'한국':'미국')+'</small><span>'+esc(c.n)+' · 이어진 대만 회사 보기</span></button>'}).join('')||'<p class="empty">찾지 못했습니다.</p>';box.hidden=false});
$('#q').addEventListener('keydown',function(e){if(e.key==='Enter'){var b=$('#hits button');if(b)b.click()}else if(e.key==='Escape')$('#hits').hidden=true});
route();
})();
""".replace("__BIGPY__", str(BIG_PY)).replace("__BIG__", str(BIG))


if __name__ == "__main__":
    print("다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다")
