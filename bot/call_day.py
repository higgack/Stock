"""컨콜이 실제로 열린 날 — 원문 원천(Alpha Vantage)은 날짜를 주지 않아 두 곳에서 읽는다(사용자 2026-12-27).

  ① 원문 앞부분에서 회사가 스스로 말한 '오늘' 날짜
  ② 회사가 SEC 에 낸 실적 발표문(미국 8-K 2.02 · 해외 회사 6-K)의 컨콜 안내 문장
둘 다 없으면 실적 발표일만 준다. 발표일과 컨콜 날은 다를 수 있어(장 마감 뒤 발표하고 이튿날 여는 회사) 발표일을 컨콜 날로 적지 않는다.
"""
from __future__ import annotations

import html
import logging
import re
from datetime import date, timedelta

log = logging.getLogger("bot.call_day")
_MON = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_DATE = re.compile(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(20\d\d))?", re.I)
_CALL = re.compile(r"conference call|webcast|earnings call|investor call|audio call|teleconference", re.I)
_REPLAY = re.compile(r"replay|archiv|available (?:until|through|for)|re-?broadcast|recording", re.I)
FILES = 4                              # 한 분기에 열어 볼 제출 수


def dates(text: str, lo: date, hi: date) -> list[date]:
    return [d for d, _a, _b in _at(text, lo, hi)]


def _at(text: str, lo: date, hi: date) -> list[tuple[date, int, int]]:
    """글에 적힌 날짜 가운데 [lo, hi] 안의 것과 자리, 나온 순서대로. 연도가 없으면 창에 맞는 해로 읽는다."""
    out = []
    for m in _DATE.finditer(text or ""):
        mon = next(i for i, n in enumerate(_MON, 1) if n.startswith(m[1].lower()[:3]))
        for y in [int(m[3])] if m[3] else sorted({lo.year, hi.year}):
            try:
                d = date(y, mon, int(m[2]))
            except ValueError:
                continue
            if lo <= d <= hi:
                out.append((d, m.start(), m.end()))
                break
    return out


def window(end: str) -> tuple[date, date]:
    e = date.fromisoformat(end)
    return e + timedelta(days=5), e + timedelta(days=100)


def spoken(turns: list[dict], end: str) -> str:
    """원문 앞머리에서 '오늘'·'as of' 와 붙어 나온 날짜. 발표문 날짜('어제 낸 자료')는 쓰지 않는다."""
    lo, hi = window(end)
    t = " ".join(x["en"] for x in turns[:6])[:12000]
    for m in re.finditer(r"\b(?:today is|today['’]s date(?: is|,)?|today,|as of today,?|call (?:is being )?(?:held|recorded)(?: today)?(?: on)?,?|being recorded(?: today)?(?: on)?,?|speak only as of|made as of|as of the date of this call,?|on today['’]s call,?)", t, re.I):
        s = re.split(r"(?<=[a-z\d])[.;]\s", t[m.end():m.end() + 60])[0]
        if (ds := dates(s, lo, hi)):
            return ds[0].isoformat()
    return ""


def announced(text: str, filed: date) -> str:
    """발표문의 컨콜 안내에서 열리는 날. '오늘 오후 5시' 면 발표문 날짜. 다시 듣기 안내의 날짜는 뺀다."""
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", text or ""))).split()), flags=re.I)
    t = re.sub(r"\b(Inc|Corp|Ltd|Co|No|U\.S|E\.T|Jan|Feb|Mar|Apr|Aug|Sept?|Oct|Nov|Dec)\.", r"\1", t)
    lo, hi = filed - timedelta(days=3), filed + timedelta(days=10)
    parts = re.split(r"(?<=[^\s.])[.!?]\s+(?=[A-Z])", t)
    for i, s in enumerate(parts):
        m = _CALL.search(s)
        if not m:
            continue
        near = s[max(0, m.start() - 350):m.end() + 350]
        if (r := _REPLAY.search(near)) and not re.search(r"\bhost|\bhold|\bheld\b|conduct|\bjoin|discuss|\bbegin|take place|scheduled", near[:r.start()], re.I):
            continue
        near = near[:r.start()] if r else near
        ds = [(d, a) for d, a, b in _at(near, lo, hi) if not re.match(r"\s*(?:[-–—/:(]|\bGLOBE|PRNews|Business)", near[b:]) and not re.search(r"(?:released?|issued|dated|announced|reported|ended|filed)\s+(?:\w+,?\s+)?(?:on\s+)?(?:\w+day,?\s+)?$", near[:a], re.I)]
        if ds:                                                    # 머리줄·발표문 날짜를 뺀 것 중 '컨콜' 뒤의 첫 날짜, 없으면 바로 앞 날짜
            c = _CALL.search(near)
            return next((d for d, a in ds if c and a > c.start()), ds[-1][0]).isoformat()
        if re.search(r"\btoday\b(?!,?\s+(?:announc|report|releas|issu|provid|post|publish))|this (?:morning|afternoon|evening)", near, re.I):
            head = dates(t[:3000], filed - timedelta(days=3), filed)
            return (head[0] if head else filed).isoformat()
        nxt = parts[i + 1][:200] if i + 1 < len(parts) else ""
        if re.match(r"(?:Date|When|The (?:conference )?call|It)\b", nxt) and not _REPLAY.search(nxt) and (ds := dates(nxt, lo, hi)):
            return ds[0].isoformat()
    return ""


def clocked(text: str) -> bool:
    """발표문이 컨콜의 시각만 적고 날짜를 안 적었나 — 이런 발표문은 당일 컨콜이다('내일' 이라고 적은 것은 뺀다)."""
    t = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", text or ""))).split())
    for m in _CALL.finditer(t):
        near = t[max(0, m.start() - 200):m.end() + 250]
        near = near[:r.start()] if (r := _REPLAY.search(near)) else near
        if re.search(r"\b\d{1,2}(?::\d\d)?\s*[ap]\.?\s?m\b", near, re.I) and not re.search(r"tomorrow|following (?:day|morning)|next (?:day|morning)", near, re.I) and not _DATE.search(near):
            return True
    return False


def _filings(tk: str, lo: date, hi: date) -> tuple[str, list[tuple[str, date, str, bool]]]:
    """(회사 번호, [(제출번호, 제출일, 본문 파일, 실적 공시인가)]) — 실적 공시(8-K 2.02)가 먼저, 그다음 6-K 를 이른 순서로."""
    from bot import edgar_client as ec
    cik = ec._ticker_to_cik(tk)
    rec = (((ec._submissions(cik) or {}).get("filings") or {}).get("recent") or {}) if cik else {}
    if not rec:
        raise LookupError("SEC 제출 목록을 받지 못했습니다")
    out = []
    for f, d, a, doc, it in zip(rec.get("form") or [], rec.get("filingDate") or [], rec.get("accessionNumber") or [], rec.get("primaryDocument") or [], rec.get("items") or [], strict=False):
        day = date.fromisoformat(d)
        if lo <= day <= hi and (f == "8-K" and "2.02" in it or f == "6-K"):
            out.append((a, day, doc, f == "8-K"))
    return cik, sorted(out, key=lambda x: (not x[3], x[1]))[:FILES]


def _texts(cik: str, acc: str, doc: str) -> list[str]:
    """제출에 딸린 발표문(첨부 99)과 본문."""
    from bot import edgar_client as ec
    base = ec._ARCH_BASE.format(cik=int(cik), acc=acc.replace("-", ""))
    names = [str(x.get("name") or "") for x in (ec._get(f"{base}/index.json").json().get("directory") or {}).get("item") or []]
    htm = [n for n in names if re.search(r"\.(?:htm|html|txt)$", n, re.I) and "index" not in n.lower() and not re.match(r"R\d+\.htm", n)]
    first = sorted(htm, key=lambda n: (not re.search(r"ex[-_]?\w*99|99[-_.]?1|press|release", n, re.I), n == doc))[:2]
    return [ec._get(f"{base}/{n}").text for n in dict.fromkeys(first + ([doc] if doc else []))]


def find(tk: str, turns: list[dict], end: str, *, filings=_filings, texts=_texts) -> dict:
    """{"day": 컨콜이 열린 날, "how": 근거, "rel": 실적 발표 공시일, "why": 못 찾은 사유}"""
    out = {"day": spoken(turns, end), "how": "", "rel": "", "why": ""}
    if out["day"]:
        out["how"] = "원문에 적힌 날짜"
    lo, hi = window(end)
    if out["day"]:
        lo, hi = max(lo, date.fromisoformat(out["day"]) - timedelta(days=7)), date.fromisoformat(out["day"]) + timedelta(days=1)
    try:
        cik, fs = filings(tk, lo, hi)
        out["rel"] = next((d.isoformat() for _a, d, _doc, ok in fs if ok), "")
        if not out["day"]:
            same = ""
            for a, d, doc, ok in fs:
                ts = texts(cik, a, doc)
                got = next((x for t in ts if (x := announced(t, d))), "")
                if got:
                    out |= {"day": got, "how": "회사가 SEC에 낸 발표문", "rel": out["rel"] or d.isoformat()}
                    break
                if ok and not same and any(clocked(t) for t in ts):
                    same = d.isoformat()
            else:
                if same:
                    out |= {"day": same, "how": "발표문에 시각만 있어 실적 발표일과 같은 날로 봄"}
                else:
                    out["why"] = "원문과 회사 발표문에 컨콜 날짜가 없습니다" if fs else "SEC에 이 분기 실적 발표문이 없습니다"
    except Exception as exc:                                     # noqa: BLE001 — 날짜를 못 찾아도 원문은 보여 준다
        log.info("call_day: %s %s 발표문을 못 읽음: %s", tk, end, exc)
        if not out["day"]:
            out["why"] = str(exc) if isinstance(exc, LookupError) else f"SEC가 답하지 않았습니다({type(exc).__name__})"
            out["retry"] = 1
    return out
