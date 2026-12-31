"""숫자가 언제 것인지 적는 말 — '26년 9~11월'. 화면마다 따로 적다가 '석 달'·'최근 분기'·'전년비'가 언제인지 안 보였다(사용자 2026-12-27)."""
from __future__ import annotations

import re
from collections import Counter


def span(e: str, back: int = 0) -> str:
    """끝 달(2026-11)까지의 석 달. `back` 해 전 같은 석 달도 낸다. 해를 넘기면 두 해를 다 적는다."""
    y, m = int(e[:4]) - back, int(e[5:7])
    a, z = (m - 2, y) if m > 2 else (m + 10, y - 1)
    return f"{z % 100:02d}년 {a}" + (f"월~{y % 100:02d}년 {m}월" if z < y else f"~{m}월")


def half(e: str, back: int = 0) -> str:
    """반기만 보고하는 회사의 여섯 달 — '26년 1~6월'."""
    y, m = int(e[:4]) - back, int(e[5:7])
    a, z = (m - 5, y) if m > 5 else (m + 7, y - 1)
    return f"{z % 100:02d}년 {a}" + (f"월~{y % 100:02d}년 {m}월" if z < y else f"~{m}월")


def quarter(label: str, back: int = 0) -> str:
    """회사 분기 이름표 — '2026-09'(끝난 달)는 석 달로, '2026-06H'(반기 보고)는 여섯 달로, DART '26.3Q'는 그대로."""
    if re.fullmatch(r"\d{4}-\d\dY", label):                       # 한 해 매출만 있는 회사
        y, m = int(label[:4]) - back, int(label[5:7])
        return f"{y % 100:02d}년 한 해" if m == 12 else f"{(y - 1) % 100:02d}년 {m + 1}월~{y % 100:02d}년 {m}월"
    if re.fullmatch(r"\d{4}-\d\dH", label):
        return half(label[:7], back)
    if re.fullmatch(r"\d{4}-\d\d", label):
        return span(label, back)
    m = re.fullmatch(r"(\d\d)\.(\dQ)", label)
    return f"{int(m[1]) - back:02d}.{m[2]}" if m else label


def mostly(labels: list[str]) -> str:
    """여러 회사를 줄 세운 숫자가 주로 언제 것인지 — '주로 26년 7~9월(41/52곳)'. 회사마다 결산월이 다르다."""
    ends = Counter()
    for x in (labels := [x for x in labels if x]):
        m = re.fullmatch(r"(\d\d)\.(\d)Q", x)
        ends[f"20{m[1]}-{int(m[2]) * 3:02d}" if m else x] += 1
    if not ends:
        return ""
    e, n = max(ends.items(), key=lambda t: (t[1], t[0]))
    return f"주로 {quarter(e)}({n}/{len(labels)}곳)" if n < len(labels) else quarter(e)


# 같은 말을 화면 스크립트에서도 — 회귀가 두 벌의 결과를 맞춰 본다
JS = r"""function sp(e,b,h){if(!e)return '';var y=+e.slice(0,4)-(b||0),m=+e.slice(5,7),a=m-(h?5:2),z=y,t=function(v){return ('0'+v%100).slice(-2)};if(a<1){a+=12;z--}return t(z)+'년 '+a+(z<y?'월~'+t(y)+'년 '+m+'월':'~'+m+'월')}
function ql(l,b){var w=/^(\d{4})-(\d\d)Y$/.exec(l);if(w){var t=function(v){return ('0'+v%100).slice(-2)},y=w[1]-(b||0),k=+w[2];return k===12?t(y)+'년 한 해':t(y-1)+'년 '+(k+1)+'월~'+t(y)+'년 '+k+'월'}if(/^\d{4}-\d\dH$/.test(l))return sp(l.slice(0,7),b,1);if(/^\d{4}-\d\d$/.test(l))return sp(l,b);var m=/^(\d\d)(\.\dQ)$/.exec(l);return m?('0'+(m[1]-(b||0))).slice(-2)+m[2]:l}
"""
