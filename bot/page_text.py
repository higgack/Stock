"""🔎 대시보드 화면에서 글 찾기 — 만들어 둔 화면(HTML)을 읽어 질문 낱말이 나온 줄을 뽑는다(사용자 2026-12-26 "모든 주식 메인대시보드를 기반으로").

화면 이름을 열거하지 않고 폴더를 훑는다 — 새 화면을 만들면 저절로 들어온다. 뺄 것만 적는다(`SKIP`). AI·네트워크 0, 읽기만 한다.
자료를 스크립트로 싣는 화면(`<script id='data'>`)은 여기서 글이 안 보인다 — 그런 화면은 `bot.data_qa` 가 따로 읽는다.
"""
from __future__ import annotations

import html
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
# 개인 자산·가계부는 금액이 들어 있어 AI 에게 주지 않는다. 나머지는 주식 자료가 아니거나 같은 내용을 다른 길로 읽는 화면.
PRIVATE = {"portfolio.html": "자산", "budget.html": "가계부"}
SKIP = set(PRIVATE) | {"realestate.html", "cheongyak.html", "errors.html", "gics_candidates.html", "screener_domains.html", "lab.html", "ask.html", "compare.html", "calls.html", "notes.html", "blog.html", "my_archive.html"}
MAX_FILE = 40_000_000
SECONDS = 25                       # 화면을 훑는 데 쓰는 시간 상한
PER_PAGE, WHOLE = 1800, 2600       # 한 화면에서 뽑는 글자 · 화면 전체를 물었을 때 앞에서부터 싣는 글자

_DROP = re.compile(r"<!--.*?-->|<(script|style|svg|template|head|nav|select|noscript)\b.*?</\1\s*>|<details\b[^>]*\bguide\b.*?</details>|<div class=['\"]nav['\"].*?</div>", re.S | re.I)
_HEAD = re.compile(r"<(?:h[1-5]|summary)\b[^>]*>", re.I)
_TH = re.compile(r"<tr\b[^>]*>\s*(?=<th\b)", re.I)
_CELL = re.compile(r"</t[dh]\s*>", re.I)
_BREAK = re.compile(r"</(?:tr|li|p|div|h[1-6]|summary|section|article|details|thead|caption|figcaption)\s*>|<br\s*/?>|<(?:tr|li|p|div|table|ul)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_ASOF = re.compile(r"(?:기준|갱신|업데이트|생성|마지막)[^0-9]{0,16}(20\d\d-\d\d-\d\d(?:[ T]\d\d:\d\d)?)|(20\d\d-\d\d-\d\d(?: \d\d:\d\d)?)[^0-9<]{0,12}(?:기준|갱신|집계)")


def lines(src: str) -> list[tuple[str, str]]:
    """[(종류, 글)] — 종류는 'h' 제목 · 'th' 표 머리 · '' 본문."""
    s = _DROP.sub(" ", src)
    s = _HEAD.sub("\n\x01", s)
    s = _TH.sub("\n\x02", s)
    s = _BREAK.sub("\n", _CELL.sub(" | ", s))
    out: list[tuple[str, str]] = []
    for ln in html.unescape(_TAG.sub(" ", s)).split("\n"):
        k = "h" if "\x01" in ln else "th" if "\x02" in ln else ""
        t = " ".join(ln.replace("\x01", " ").replace("\x02", " ").split()).strip(" |")
        if len(t) >= 2 and not (out and out[-1][1] == t):
            out.append((k, t))
    return out


def finder(words: list[str]):
    """낱말이 줄에 나오나 — 짧은 영문은 앞뒤가 영문·숫자가 아닐 때만(AI 가 'fail' 에 걸리지 않게)."""
    ps = [re.compile(rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])" if re.fullmatch(r"[A-Za-z0-9.&+-]+", w) else re.escape(w), re.I) for w in words]
    return lambda t: sum(bool(p.search(t)) for p in ps)


def clip(t: str, words: list[str], n: int = 420) -> str:
    if len(t) <= n:
        return t
    low = t.lower()
    at = min((i for w in words if (i := low.find(w.lower())) >= 0), default=0)
    a = max(0, at - n // 3)
    return ("… " if a else "") + t[a:a + n] + (" …" if a + n < len(t) else "")


def pick(ls: list[tuple[str, str]], words: list[str], n: int = PER_PAGE) -> tuple[list[str], int]:
    """(질문 낱말이 나온 줄과 그 제목·표 머리·앞뒤 줄, 가장 많이 맞은 낱말 수)."""
    find = finder(words)
    score = [find(t) for _k, t in ls]
    top = max(score, default=0)
    if not top:
        return [], 0
    keep: set[int] = set()
    size = 0
    for i in sorted((i for i, s in enumerate(score) if s), key=lambda i: (-score[i], i)):
        around = {i}
        if "|" in ls[i][1]:                                              # 표의 줄 — 표 머리를 함께
            j = next((j for j in range(i, max(-1, i - 400), -1) if ls[j][0] in ("th", "h")), None)
            around |= {j} if j is not None else set()
        else:                                                            # 카드의 줄 — 앞뒤 줄을 함께
            around |= {j for j in (i - 1, i + 1, i + 2) if 0 <= j < len(ls) and len(ls[i][1]) < 160}
        j = next((j for j in range(i, max(-1, i - 60), -1) if ls[j][0] == "h"), None)
        around |= {j} if j is not None else set()
        new = around - keep
        cost = sum(min(len(ls[j][1]), 420) for j in new)
        if size + cost > n and keep:
            break
        keep |= new
        size += cost
    return [clip(ls[j][1], words) for j in sorted(keep)], top


def asof(src: str, path: Path) -> str:
    m = _ASOF.search(_TAG.sub(" ", _DROP.sub(" ", src[:400_000])))
    return (m[1] or m[2]).replace("T", " ") if m else f"화면 갱신 {datetime.fromtimestamp(path.stat().st_mtime, KST):%Y-%m-%d %H:%M}"


def title(src: str) -> str:
    m = re.search(r"<title>(.*?)</title>", src[:20_000], re.S | re.I)
    return re.sub(r"^[^\w가-힣]+", "", html.unescape(m[1])).strip() if m else ""


def files(root: Path) -> list[tuple[Path, str]]:
    """(파일, 화면 주소) — NOAH 화면과 수출입 화면."""
    out = [(p, p.name) for p in sorted(root.glob("*.html"))] if root.is_dir() else []
    tr = Path(os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade") / "dashboard"
    return out + ([(p, f"trade/{p.name}") for p in sorted(tr.glob("*.html"))] if tr.is_dir() else [])


def search(root: Path, words: list[str], whole: set[str], skip: set[str], *, clock=time.monotonic) -> tuple[list[dict], list[str]]:
    """[{t 화면 이름, u 주소, at 기준, ls 줄, hit 맞은 낱말 수, all 화면 전체를 물었나}], 못 본 화면."""
    out, bad, t0 = [], [], clock()
    todo = [(p, u) for p, u in files(root) if u not in skip and u not in SKIP]
    todo.sort(key=lambda x: x[1] not in whole)                           # 물어본 화면부터
    for i, (p, u) in enumerate(todo):
        if clock() - t0 > SECONDS:
            bad.append(f"화면 {len(todo) - i}개(시간 초과)")
            break
        try:
            if p.stat().st_size > MAX_FILE:
                bad.append(f"{p.name}(너무 큼)")
                continue
            src = p.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            bad.append(f"{p.name}({type(exc).__name__})")
            continue
        low = src.lower()
        if u not in whole and not any(w.lower() in low for w in words):
            continue
        ls = lines(src)
        got, n = pick(ls, words) if words else ([], 0)
        if u in whole:
            size, head = 0, []
            for _k, t in ls:
                if size > WHOLE:
                    break
                head.append(clip(t, words))
                size += len(head[-1])
            got = head + [x for x in got if x not in head]
        if got:
            out.append({"t": title(src) or p.stem, "u": u, "at": asof(src, p), "ls": got, "hit": n, "all": u in whole})
    return out, bad
