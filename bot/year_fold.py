"""쌓이는 화면의 연도 접기 — 달 묶음을 한 해씩 한 번 더 접는다(사용자 2027-01-01 "쌓이는건 연도별로도 접히게").

올해 것만 있으면 감싸지 않는다(접을 것이 없다). 지난해 것이 하나라도 있으면 해마다 감싸고 가장 최근 해만 펼친다.
달 묶음을 만드는 쪽은 그대로 두고 `at(달)` 을 달 묶음 바로 앞에, `end()` 를 맨 끝에 넣으면 된다.
"""
from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
CSS = """<style>details.yr{margin:0 0 14px}details.yr>summary{cursor:pointer;list-style:none;display:flex;align-items:baseline;gap:9px;font-size:18px;font-weight:700;padding:9px 2px;border-bottom:1px solid var(--border,#8885)}
details.yr>summary::-webkit-details-marker{display:none}details.yr>summary::before{content:"▸";font-size:.8em;opacity:.7}details.yr[open]>summary::before{content:"▾"}.yr-n{font-size:12.5px;font-weight:400;opacity:.65}</style>"""
# 달을 숨기거나 펼치는 것은 화면마다 제 스크립트가 한다. 여기서는 그 결과만 보고 해를 맞춘다: 찾는 중이면 걸린 달이 든 해를 펼치고, 보일 달이 없는 해는 숨긴다.
JS = """<script>document.addEventListener('DOMContentLoaded',function(){if(window.__yr)return;window.__yr=1;var Y=[].slice.call(document.querySelectorAll('details.yr')),was=Y.map(function(y){return y.open}),on=false,t=0;if(!Y.length)return;
function kids(y){return [].slice.call(y.children,1)}
function busy(){var c=document.documentElement.classList;return c.contains('imp-only')||c.contains('memo-only')||[].some.call(document.querySelectorAll('input[type=search],input[type=text]'),function(i){return i.value.trim()&&i.offsetParent!==null})}
function run(){t=0;var b=busy();if(b&&!on)was=Y.map(function(y){return y.open});
Y.forEach(function(y,i){var o=y.open,see=kids(y).some(function(m){return getComputedStyle(m).display!=='none'});y.style.display=see?'':'none';y.open=b?see:on?was[i]:o});on=b}
function soon(){if(!t)t=setTimeout(run,60)}
document.addEventListener('input',soon);document.addEventListener('click',function(e){if(!(e.target.closest&&e.target.closest('details.yr>summary')))soon()});
new MutationObserver(soon).observe(document.documentElement,{attributes:true,attributeFilter:['class']});
Y.forEach(function(y){kids(y).forEach(function(m){new MutationObserver(function(rs){rs.forEach(function(r){if(r.attributeName==='open'&&m.open||r.attributeName==='class'&&r.oldValue&&/collapsed/.test(r.oldValue)&&!/collapsed/.test(m.className))y.open=true;else if(r.attributeName==='style'||r.attributeName==='hidden')soon()})}).observe(m,{attributes:true,attributeOldValue:true,attributeFilter:['open','class','style','hidden']})})});
function hash(){var h=decodeURIComponent(location.hash.slice(1)),e=h&&document.getElementById(h),y=e&&e.closest('details.yr');if(y)y.open=true}hash();window.addEventListener('hashchange',hash)})</script>"""


class Years:
    """`counts` = {'2026-12': 건수}. 쓰는 법: 달마다 `out += y.at(달) + 달묶음`, 끝에 `out += y.end()`."""

    def __init__(self, counts: dict[str, int], *, unit: str = "건", now: datetime | None = None, js: bool = True):
        self.n: dict[str, int] = {}
        for ym, n in counts.items():
            self.n[str(ym)[:4]] = self.n.get(str(ym)[:4], 0) + n
        this = str((now or datetime.now(KST)).astimezone(KST).year)
        self.on = any(y < this for y in self.n if y)
        self.new, self.unit, self.js = max(self.n, default=""), unit, js
        self.cur: str | None = None

    def at(self, ym: str) -> str:
        y = str(ym)[:4]
        if not self.on or y == self.cur:
            return ""
        head = (CSS if self.js else "") if self.cur is None else "</details>"
        self.cur = y
        name = f"{y}년" if y.isdigit() else "날짜 없음"
        return f"{head}<details class='yr'{' open' if y == self.new else ''}><summary>🗂️ {html.escape(name)} <span class='yr-n'>{self.n.get(y, 0):,}{self.unit}</span></summary>"

    def end(self) -> str:
        if self.cur is None:
            return ""
        self.cur = None
        return "</details>" + (JS if self.js else "")
