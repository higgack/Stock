"""🆕 넣을까요? — 세상이 바뀌어 화면이 낡는 것을 AI 가 찾아 묻고, 사람이 화면에서 넣거나 뺀다(사용자 2026-12-31 "새로운거 할만한게 있으면 물어보는 방식으로 업데이트 계속").

묻는 것: 새 업종(산업분석) · 새 분야(산업분석·AI 5단·휴머노이드·에이전트의 주간 조사가 찾은 것) · 설명 바꾸기(산업 분야 설명과 실험실 공정 설명) · 새 3D 모형(실험실).
찾기는 주 한 번 두 질문(Claude 구독, 오후까지 막히면 Gemini)이고, 인용문이 원문에 글자 그대로 있는 것만 싣는다. 사람이 누르기 전에는 화면이 바뀌지 않는다.
설명은 화면이 고쳐진 글로 바꿔 끼울 뿐이라(`fixes`) 언제든 되돌리고, 그 뒤에 코드의 글이 바뀌면 코드가 이긴다. 저장 `~/.tradingagents/ideas.json`.
"""
from __future__ import annotations

import fcntl
import hashlib
import html
import json
import logging
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger("bot.ideas")

EVERY = timedelta(days=6.5)            # 찾기는 주 한 번
UNITS = 16                             # 한 번에 훑는 화면 수 — 130여 개를 여덟 주쯤에 한 바퀴 돈다
STALE = timedelta(minutes=45)
KEEP = 400
BOARD = {"industry": "산업분석", "lab": "실험실", "ai": "AI 5단·로봇·에이전트", "compare": "종목 비교", "trend": "소비 트렌드", "tw": "대만 월매출", "expert": "전문가뷰", "supply": "공급망 트래커", "export": "한국 수출", "memory": "메모리 사이클", "fred": "PPI·CPI·유동성", "econ": "경제 캘린더", "etf": "섹터 ETF(Breadth·시장타이밍·섹터종목)", "eu": "유럽 대형주(볼린저·심리지도)"}


# ── 저장 ─────────────────────────────────────────────────────────────
def path() -> Path:
    return Path.home() / ".tradingagents" / "ideas.json"


def load() -> dict:
    """{"rows": [...], "seen": {훑은 화면: 날}, "at": {질문: 마지막으로 찾은 때}, "said": 그 결과}. 깨진 파일이면 예외 — 빈 것으로 보면 다음 저장이 결정을 지운다."""
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"rows": [], "seen": {}, "at": {}, "said": ""}
    if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
        raise ValueError("제안 기록의 형식이 다름")
    return d


@contextmanager
def edit():
    """읽고 고치고 쓰는 동안 잠근다 — 대시보드와 타이머가 서로 다른 프로세스다."""
    from bot.expert_view import atomic_write
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.with_suffix(".lock").open("a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        d = load()
        yield d
        done = [r for r in d["rows"] if r["st"] == "no"]
        drop = {id(r) for r in done[:-KEEP]}
        d["rows"] = [r for r in d["rows"] if id(r) not in drop]
        atomic_write(p, json.dumps(d, ensure_ascii=False, indent=1))


def rows() -> list[dict]:
    """화면을 그리는 쪽 — 기록을 못 읽어도 화면은 그린다."""
    try:
        return load()["rows"]
    except (OSError, ValueError) as exc:
        log.warning("ideas: 기록을 못 읽었습니다(%s)", type(exc).__name__)
        return []


def rid(*parts: str) -> str:
    return "i" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:11]


def now_kst() -> datetime:
    from bot.expert_view import now_kst as f
    return f()


# ── 넣은 것을 화면에 ─────────────────────────────────────────────────
def fixes() -> dict[tuple[str, str], tuple[str, str]]:
    """{(화면, 자리): (바꾸기 전 글, 넣은 글)}."""
    return {(r["uid"], r["slot"]): (r["old"], r["new"]) for r in rows() if r["k"] == "text" and r["st"] == "yes"}


def fix(fx: dict, uid: str, slot: str, text: str) -> str:
    old, new = fx.get((uid, slot), ("", ""))
    return new if new and old == text else text        # 그 뒤에 코드의 글을 손으로 고쳤으면 그쪽이 새것이다


def fields(uid: str) -> tuple[set[str], set[str]]:
    """이 화면의 새 분야 가운데 (정식으로 넣은 것, 필요 없다고 한 것)."""
    xs = [r for r in rows() if r["k"] == "part" and r["uid"] == uid]
    return {r["key"] for r in xs if r["st"] == "yes"}, {r["key"] for r in xs if r["st"] == "no"}


def more(b: str) -> tuple[list[dict], set[str]]:
    """목록으로 도는 화면(`bot.ideas_more`)에서 (넣은 것, 뺀 이름표)."""
    xs = [r for r in rows() if r["k"] == "add" and r["b"] == b and r["st"] == "yes"]
    return [r["data"] for r in xs if r["op"] == "add"], {r["key"] for r in xs if r["op"] == "drop"}


def decided(b: str) -> set[str]:
    return {r["key"] for r in rows() if r["k"] == "add" and r["b"] == b and r["st"] != "open"}


def lab_no() -> set[str]:
    return {r["key"] for r in rows() if r["k"] == "lab" and r["st"] == "no"}


def models() -> list[dict]:
    """실험실에 새로 만들자고 제안된 모형(아직 정하지 않은 것 + 만든 것)."""
    return [r for r in rows() if r["k"] == "model" and r["st"] != "no"]


# ── 새 업종: AI 가 준 목록 → 산업분석의 등록 형식 ───────────────────
SAYS = {"sales": r"매출|영업이익|영업손실|순이익|납품|인도|출하|양산|revenue|sales|net (?:income|profit|loss)|profit|earnings|deliver|shipp|売上|営業利益|营收|净利|出货",
        "order": r"계약|체결|수주|낙찰|선정|인수|승인|contract|agreement|order|award|approv|acqui|合同|订单|受注|承認",
        "test": r"입찰|협의|양해각서|시범|시험|임상|샘플|실증|bid|review|negotiat|pilot|trial|sample|\bMOU\b|試作|试产"}
LABELS = {"sales": "실적·납품", "order": "계약·수주", "test": "시험·협의", "plan": "계획·정책", "": "근거 없음"}
STEPS = "sales=분기 실적이 나왔거나 납품했다, order=계약·수주·승인, test=시험·시범·협의 중, plan=계획·정책·전망"


def _any(ws) -> str:
    """낱말 목록 → 정규식. 짧은 영문은 다른 낱말 속에서 걸리지 않게 경계를 둔다."""
    out = [rf"\b{re.escape(w)}\b" if re.fullmatch(r"[A-Za-z0-9 .&-]{1,4}", w) else re.escape(w) for w in dict.fromkeys(ws) if w]
    return "|".join(out) or r"(?!)"


def industry_of(c: dict):
    """저장된 목록 하나 → `Industry`."""
    from bot.humanoid_catalog import Co, Part, Topic
    from bot.industry_catalog import Industry
    ps = tuple(Part(p["k"], p["n"], 0, 0, p["w"], p["t"], ()) for p in c["parts"])
    cos = tuple(Co(x["tk"], x["n"], x["en"], tuple(x["p"]), x["w"]) for x in c["cos"])
    about = re.compile(_any(c["words"]), re.I)
    t = Topic(key=f"ind_{c['key']}", emoji=c["emoji"], title=c["title"], short=c["title"], unit="분야", db=f"industry/{c['key']}.db", parts=ps, cos=cos, claims=(),
              about=about, about_word=c["title"], core=about, strong=re.compile(_any([w for p in c["parts"] for w in p["words"]]), re.I), weak=re.compile(r"(?!)"),
              kinds=tuple((p["k"], _any(p["words"])) for p in c["parts"] if p["words"]), what=f"**{c['title']}** {c['what']}",
              skip="증권사 목표가·주가 등락은 빼십시오. 수주는 상대·금액·기간을 적으십시오.", weak_word="용도 미공개")
    return Industry(key=c["key"], topic=t, bands=tuple((n, " ".join(ks)) for n, ks in c["bands"]), page=f"ind_{c['key']}.html", hint=", ".join(x["n"] for x in c["cos"][:3]), lead=c["lead"], market=(c["why"], c["url"]),
                    says=SAYS, labels=LABELS, steps=STEPS, no_export="화면에서 넣은 업종이라 품목별 수출은 이어 두지 않았습니다.", fact=c["fact"])


def industries() -> list:
    """화면에서 넣은 업종들. 하나가 깨져도 나머지는 나온다."""
    out = []
    for r in rows():
        if r["k"] == "industry" and r.get("cat"):
            try:
                out.append(industry_of(r["cat"]))
            except (KeyError, TypeError, ValueError, re.error) as exc:
                log.warning("ideas: 업종 %s 를 못 읽었습니다(%s)", r.get("n"), exc)
    return out


CATALOG = """'{name}' 업종을 산업분석 화면에 새로 넣으려고 합니다. 왜 넣나: {why}

웹에서 이 업종이 어떤 분야로 나뉘고 누가 상장해 있는지 확인해, 아래 형식의 JSON 하나만 출력하십시오.
{{"emoji":"그림글자 하나","title":"화면 이름(16자 안)","lead":"지금 이 업종에서 돈이 어디서 남는지 한두 문장(~합니다)","fact":"이 화면에서 볼 것 한 줄","what":"매주 찾을 소식의 종류를 쉼표로","words":["원문이 이 업종 이야기인지 가를 낱말"],
"parts":[{{"k":"영문 소문자 2~6자","n":"분야 이름","w":"무엇을 하는 분야인지 한 문장","t":"투자자가 지켜볼 것 한 문장","words":["국내 공급계약 공시에 적힐 제품 낱말"]}}],
"bands":[["분야 묶음 이름",["k","k"]]],
"cos":[{{"tk":"야후 티커","n":"한국어 회사 이름","en":"영문 이름;현지 이름","p":["k"],"w":"하는 일 짧게"}}]}}
- parts 6~12개, bands 2~4개(모든 분야가 한 번씩), words 12~40개(한국어·영어, 있으면 일본어·중국어).
- cos 는 한국·미국·일본·대만·중국·홍콩·유럽 상장사 20~50곳. **이름과 티커를 검색으로 함께 확인한 곳만** 적습니다. 비상장사는 빼십시오. 한국은 005930.KS·247540.KQ, 일본 6501.T, 대만 2330.TW·6488.TWO, 중국 600519.SS·300750.SZ, 홍콩 0700.HK 꼴입니다.
- 이미 있는 업종과 겹치는 분야는 넣지 마십시오. 이미 있는 업종: {have}
- 확인하지 못한 숫자는 쓰지 않습니다."""
SYSTEM = "당신은 산업 조사원입니다. 웹 검색으로 확인한 것만 적습니다. 추측·목표가·종목 추천은 적지 않습니다. 요청한 JSON 만 출력합니다."
_TK = re.compile(r"[A-Z0-9&-]{1,10}(?:\.[A-Z]{1,3})?")


def listed(cos: list[dict], universe=None) -> tuple[list[dict], list[str]]:
    """(이름과 코드가 전 종목 표에서 함께 맞은 회사, 뺀 회사). 표에 없는 나라는 확인할 수 없어 뺀다."""
    from bot.chain_map import market, same_co, squash
    if universe is None:
        from bot.quarter_report import universe
    book: dict[str, dict] = {}
    ok, bad = [], []
    for c in cos:
        mk = market(c["tk"])
        mk = "HK" if c["tk"].endswith(".HK") else mk
        if mk not in book:
            try:
                book[mk] = universe(mk)
            except Exception:                                    # noqa: BLE001 — 한 나라의 표를 못 읽으면 그 나라 회사만 뺀다
                log.exception("ideas: %s 종목 표를 못 읽었습니다", mk)
                book[mk] = {}
        hit = book[mk].get(c["tk"]) or (book[mk].get(c["tk"].partition(".")[0]) if mk == "KR" else None)
        nm = str(hit[0]) if hit else ""
        words = {w for s in (c["en"], c["n"]) for w in re.findall(r"[a-z]{3,}", s.lower())} - {"inc", "corp", "the", "and", "ltd", "holdings", "group", "company", "international", "technologies", "technology"}
        same = nm and (any(same_co(x, nm) for x in (c["n"], *c["en"].split(";")) if len(squash(x)) >= 2) or bool(words & set(re.findall(r"[a-z]{3,}", nm.lower()))))
        (ok if same else bad).append(c)
    return ok, [f"{c['n']}({c['tk']})" for c in bad]


def catalog(d: dict, name: str, why: str, url: str, universe=None) -> tuple[dict, list[str]]:
    """AI 가 준 목록 → 저장할 목록. 어긋나면 고쳐 달라고 할 수 있게 이유를 말하는 ValueError."""
    from bot.lab_custom import _text
    ps, seen = [], set()
    for p in d.get("parts") or ():
        k = str(p.get("k") or "")
        if not re.fullmatch(r"[a-z]{2,6}", k) or k in seen:
            raise ValueError(f"분야 key {k!r}: 겹치지 않는 영문 소문자 2~6자여야 합니다")
        seen.add(k)
        ps.append({"k": k, "n": _text(p.get("n"), 2, 24, f"{k} 이름"), "w": _text(p.get("w"), 6, 160, f"{k} 설명"), "t": _text(p.get("t"), 6, 200, f"{k} 지켜볼 것"), "words": [w for w in (str(x).strip() for x in p.get("words") or ()) if 2 <= len(w) <= 30][:20]})
    if not 4 <= len(ps) <= 14:
        raise ValueError(f"parts 는 4~14개여야 합니다(지금 {len(ps)}개)")
    cos, had = [], set()
    for c in d.get("cos") or ():
        tk = str(c.get("tk") or "").strip().upper()
        mine = [k for k in c.get("p") or () if k in seen]
        if _TK.fullmatch(tk) and tk not in had and mine and str(c.get("n") or "").strip():
            had.add(tk)
            cos.append({"tk": tk, "n": str(c["n"]).strip()[:24], "en": str(c.get("en") or "").replace("|", " ").strip()[:80], "p": mine, "w": str(c.get("w") or "").strip()[:60]})
    cos, bad = listed(cos, universe)
    if len(cos) < 8:
        raise ValueError(f"이름과 티커가 함께 확인된 회사가 {len(cos)}곳뿐입니다. 어긋난 곳: {', '.join(bad[:12]) or '없음'}")
    words = [w for w in (str(x).strip() for x in d.get("words") or ()) if 2 <= len(w) <= 40][:60]
    if len(words) < 5:
        raise ValueError("words 가 5개보다 적습니다")
    left, bands = set(seen), []
    for b in d.get("bands") or ():
        ks = [k for k in (b[1] if isinstance(b, list) and len(b) == 2 and isinstance(b[1], list) else ()) if k in left]
        if ks:
            bands.append([str(b[0])[:24], ks])
            left -= set(ks)
    if left:
        bands.append(["그 밖에", sorted(left)])
    emo = str(d.get("emoji") or "")
    return {"key": "x" + hashlib.sha1(name.encode()).hexdigest()[:7], "emoji": emo if 0 < len(emo) <= 3 and not re.search(r"[\w<>&\"']", emo) else "🆕", "title": _text(d.get("title"), 2, 20, "title"), "lead": _text(d.get("lead"), 10, 240, "lead"),
            "fact": _text(d.get("fact"), 4, 100, "fact"), "what": _text(d.get("what"), 6, 300, "what"), "why": why, "url": url, "words": words, "parts": ps, "bands": bands, "cos": cos}, bad


def draw_industry(r: dict, ai=None, universe=None) -> dict:
    from bot.industry import ALL
    from bot.lab_custom import ask, read
    ai = ai or (lambda p, s: ask(p, s, system=SYSTEM))
    prompt = CATALOG.format(name=r["n"], why=r["w"], have=", ".join(c.T.title for c in ALL.values()))
    text, why, who = ai(prompt, True)
    if not text:
        raise ValueError(f"AI 가 답하지 못했습니다 — {why}")
    try:
        cat, bad = catalog(read(text, ("parts", "cos")), r["n"], r["w"], r["url"], universe)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        log.warning("ideas: %s 첫 답을 고쳐 받습니다 — %s", r["n"], exc)
        text, why, who = ai(f"{prompt}\n\n=== 앞서 낸 답 ===\n{text[:40000]}\n\n이 답은 검사에서 걸렸습니다: {exc}\n고친 JSON 전체를 다시 출력하십시오.", True)
        if not text:
            raise ValueError(f"고친 답을 받지 못했습니다 — {why}") from None
        cat, bad = catalog(read(text, ("parts", "cos")), r["n"], r["w"], r["url"], universe)
    return {"cat": cat, "by": who, "say": f"상장사 {len(cat['cos'])}곳 · 분야 {len(cat['parts'])}개" + (f" · 이름과 티커가 안 맞아 뺀 곳 {len(bad)}: {', '.join(bad[:6])}" if bad else "")}


# ── 찾기(주 한 번) ───────────────────────────────────────────────────
def units() -> dict[str, tuple[str, dict[str, str]]]:
    """훑을 화면 — {이름표: (화면 이름, {자리: 지금 글})}."""
    from bot.industry import ALL, others
    from bot.lab import SCENES
    out = {}
    for f in SCENES:
        s = f()
        t = {"lead": s["lead"]}
        for k, p in s["parts"].items():
            t |= {f"{k}.w": p[1]} if p[1] else {}
            t |= {f"{k}.t": p[3]} if len(p) > 3 else {}
        t |= {f"step{i}": x[1] for i, x in enumerate(s.get("steps") or ())}
        out[f"lab:{s['id']}"] = (f"실험실 {s['n']}", t)
    for c in (*ALL.values(), *others()):
        t = {f"{p.key}.{a}": v for p in c.PARTS for a, v in (("w", p.what), ("t", p.watch))}
        if hasattr(c, "Y"):
            t["lead"] = c.Y.lead
        out[c.T.key] = (c.T.title, t)
    from bot.expert_view import _EXPERTS
    from bot.trend_catalog import _BASE
    out |= {f"trend:{t.key}": (f"소비 트렌드 {t.name}", {"trait": t.trait, "risk": t.risk}) for t in _BASE}
    return out | {f"ex:{x['key']}": (f"전문가 {x['name']}", {"role": x["role"]}) for x in _EXPERTS}


TEXTS = """오늘은 {today} 입니다. 아래는 투자자가 보는 화면의 설명 글입니다. 이 가운데 **최근 1년 사이 사실이 바뀌어 틀리게 되었거나, 공정·제품 세대가 바뀌어 꼭 더해야 할 것**만 찾으십시오.
웹에서 회사 발표·업계 매체로 확인된 것만 적고, 말투를 다듬거나 자세히 하려는 것은 적지 마십시오. 최대 6건, 없으면 빈 배열.

{texts}

형식: [{{"uid":"화면 이름표","slot":"자리","new":"바꿔 넣을 글 전체(지금 글과 비슷한 길이·말투, 쉬운 한국어)","why":"무엇이 바뀌었나 한 문장","quote":"그 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)","url":"https://원문"}}]"""

NEWS = """오늘은 {today} 입니다. 투자자용 화면에 **새로 넣을 만한 것**을 찾으십시오. 최근 1년 사이 생겨났거나 빠르게 커진 것만, 최대 4건, 없으면 빈 배열.
- kind=industry: 아래 업종 어디에도 들어가지 않는 새 업종. 상장사가 여러 나라에 8곳 넘게 있어야 합니다.
- kind=model: 3D 모형으로 보면 이해가 쉬운 새 제품·부품·공정(눈에 보이는 구조가 있는 것).
이미 있는 업종과 분야: {have}
이미 있는 3D 모형: {models}
이미 묻고 있거나 필요 없다고 한 것(다시 내지 마십시오): {no}

형식: [{{"kind":"industry 또는 model","name":"짧은 한국어 이름","why":"무엇이고 왜 지금 넣어야 하나 1~2문장","cos":[{{"tk":"야후 티커","name":"회사"}}],"quote":"커지고 있다는 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)","url":"https://원문"}}]"""


def _proof(x: dict, get) -> tuple[str, str, str]:
    """(인용문, 주소, 원문) — 인용문이 원문에 글자 그대로 있어야 한다."""
    from bot.chain_map import Unreadable, landing, squash
    q, url = " ".join(str(x.get("quote") or "").split()), str(x.get("url") or "").strip()
    if len(squash(q)) < 15 or not url.startswith("https://"):
        raise ValueError("인용문이나 주소가 없음")
    try:
        url = landing(url)
        page = get(url)
    except Unreadable as exc:
        raise ValueError(f"원문을 못 읽음({exc})") from None
    if squash(q) not in squash(page):
        raise ValueError("인용한 문장이 원문에 없음")
    return q[:300], url, page


def text_row(x: dict, us: dict, get, fx: dict | None = None) -> dict:
    from bot.chain_map import lost_numbers
    uid, slot, new, why = (" ".join(str(x.get(k) or "").split()) for k in ("uid", "slot", "new", "why"))
    if uid not in us or slot not in us[uid][1]:
        raise ValueError("묻지 않은 자리")
    old = us[uid][1][slot]
    was = fix(fx or {}, uid, slot, old)                         # 앞서 바꿔 끼운 글이 있으면 화면의 지금 글은 그것이다
    if not 8 <= len(new) <= 260 or new in (old, was) or len(why) < 8:
        raise ValueError("바꿀 글이나 까닭이 없음")
    q, url, page = _proof(x, get)
    if ns := lost_numbers(new, page + " " + was):
        raise ValueError("원문에 없는 숫자: " + ", ".join(ns[:4]))
    return {"id": rid("text", uid, slot, new), "k": "text", "uid": uid, "slot": slot, "n": us[uid][0], "old": old, "was": was, "new": new, "w": why[:200], "q": q, "url": url}


def news_row(x: dict, have: set[str], get) -> dict:
    from bot.chain_map import squash
    kind, name, why = str(x.get("kind")), " ".join(str(x.get("name") or "").split()), " ".join(str(x.get("why") or "").split())
    if kind not in ("industry", "model") or not 2 <= len(name) <= 24 or not re.search(r"[가-힣]", name) or len(why) < 15:
        raise ValueError("형식")
    if squash(name) in have:
        raise ValueError("이미 있거나 물어본 것")
    cos = [{"tk": str(c.get("tk") or "").upper(), "n": str(c.get("name") or "")[:24]} for c in x.get("cos") or () if isinstance(c, dict) and _TK.fullmatch(str(c.get("tk") or "").upper())][:10]
    if kind == "industry" and len(cos) < 3:
        raise ValueError("상장사가 세 곳이 안 됨")
    q, url, _page = _proof(x, get)
    return {"id": rid(kind, squash(name)), "k": kind, "n": name, "w": why[:260], "cos": cos, "q": q, "url": url}


def find(*, now: datetime | None = None, out=print, ask=None, get=None, draw=None) -> int:
    """주 한 번 — 새로 물어볼 것의 수. 막히면 다음 실행이 다시 한다."""
    from bot.chain_map import ask_ai, fetch, rows_of, squash
    from bot.industry import ALL, others
    from bot.lab import SCENES
    now, get, st = now or now_kst(), get or fetch, load()
    last = st.get("at") if isinstance(st.get("at"), dict) else {}
    owed = [k for k in ("ideas_text", "ideas_new") if not last.get(k) or now - datetime.fromisoformat(last[k]) >= EVERY]      # 한쪽만 막혔으면 그쪽만 다시 묻는다
    from bot import ideas_more
    extra = ideas_more.jobs(st, now, get)
    autos = ideas_more.autos(st, now)
    if not owed and not extra and not autos:
        return 0
    ask = ask or (lambda p, label: ask_ai(p, system=SYSTEM, label=label, backup=now.hour >= 13))
    us, seen, day = units(), dict(st.get("seen") or {}), now.strftime("%Y-%m-%d")
    pick = sorted(us, key=lambda u: seen.get(u, ""))[:UNITS]
    ids = {r["id"] for r in st["rows"]}
    busy = {(r["uid"], r["slot"]) for r in st["rows"] if r["k"] == "text" and r["st"] == "open"}
    fx = fixes()
    chains = (*ALL.values(), *others())
    names = [r["n"] for r in st["rows"] if r["k"] in ("industry", "model")]
    have = {squash(x) for x in (*(c.T.title for c in chains), *(p.name for c in chains for p in c.PARTS), *(f()["n"] for f in SCENES), *names)}
    texts = "\n\n".join(f"[{u}] {us[u][0]}\n" + "\n".join(f"- {s}: {fix(fx, u, s, t)}" for s, t in us[u][1].items()) for u in pick)
    jobs = (("설명", "ideas_text", TEXTS.format(today=day, texts=texts), lambda x: text_row(x, {u: us[u] for u in pick}, get, fx)),
            ("새것", "ideas_new", NEWS.format(today=day, have=" / ".join(f"{c.T.title}({', '.join(p.name for p in c.PARTS)})" for c in chains), models=", ".join(f()["n"] for f in SCENES), no=", ".join(names) or "없음"), lambda x: news_row(x, have, get)))
    got, said, miss = [], [], dict(st.get("miss") or {})
    for title, label, fn in autos:                               # AI 없이 우리가 재는 것 — 한도와 상관없이 돈다
        try:
            xs = [r for r in fn() if r["id"] not in ids]
        except Exception as exc:                                 # noqa: BLE001 — 원천 하나가 막혀도 나머지는 찾는다
            log.warning("ideas: %s 점검 실패 — %s: %s", title, type(exc).__name__, exc)
            miss[label] = now.isoformat()
            said.append(f"{title} 점검 못 함({str(exc)[:60]})")
            continue
        ids |= {r["id"] for r in xs}
        got += [r | {"st": "open", "at": now.isoformat(timespec="minutes")} for r in xs]
        said.append(f"{title} 점검 {len(xs)}건")
        last = last | {label: now.isoformat()}
        miss.pop(label, None)
    for title, label, prompt, make in (*(j for j in jobs if j[1] in owed), *extra):
        text, why, _by = ask(prompt, label)
        xs = rows_of(text)
        if xs is None:
            miss[label] = now.isoformat()
            said.append(f"{title} 못 찾음({(why or '답을 읽지 못함')[:80]})")
            continue
        n = 0
        for x in xs[:8]:
            try:
                r = make(x if isinstance(x, dict) else {})
            except (ValueError, TypeError, AttributeError, KeyError) as exc:
                log.info("ideas: 버림 — %s · %s", str(x)[:120], exc)
                continue
            if r["id"] in ids or (r.get("uid"), r.get("slot")) in busy:
                continue
            ids.add(r["id"])
            busy.add((r.get("uid"), r.get("slot"))) if r["k"] == "text" else None
            got.append(r | {"st": "open", "at": now.isoformat(timespec="minutes")})
            n += 1
        said.append(f"{title} {n}건(버림 {len(xs[:8]) - n})")
        last = last | {label: now.isoformat()}
        miss.pop(label, None)
        if label == "ideas_text":
            seen |= {u: day for u in pick}
    with edit() as d:
        d["rows"] += got
        d["seen"], d["said"], d["at"], d["tried"] = {u: v for u, v in seen.items() if u in us}, f"{now:%m-%d} " + " · ".join(said), last, now.isoformat()
        d["miss"] = miss
    out(f"넣을 것 찾기 — {' · '.join(said)}")
    for k in dict.fromkeys((*(j[1].removeprefix("ideas_") for j in extra), *(j[1].removeprefix("auto_") for j in autos), *(_board(r) for r in got))):       # 이 화면들은 자기 일정이 드물어(또는 없어) 여기서 그려야 물음이 보인다
        try:
            (draw or redraw)((k,))
        except Exception:                                       # noqa: BLE001 — 한 화면이 나머지를 막지 않게
            log.exception("ideas: %s 화면 그리기 실패", k)
    return len(got)


# ── 사람이 정한 것 ───────────────────────────────────────────────────
def redraw(kinds=("industry", "lab", "ai")) -> None:
    from bot.agents_page import regenerate as agents
    from bot.ai_stack_page import regenerate as stack
    from bot.humanoid_page import regenerate as humanoid
    from bot.industry_page import regenerate as industry
    from bot.lab_page import regenerate as lab
    from bot.ideas_more import BOARDS
    todo = {"industry": (industry,), "lab": (lab,), "ai": (stack, humanoid, agents)} | {k: (b.draw,) for k, b in BOARDS.items()}
    for k in kinds:
        for f in todo[k]:
            f()


def board_of(uid: str) -> str:
    for k, b in (("lab:", "lab"), ("trend:", "trend"), ("ex:", "expert"), ("ind_", "industry")):
        if uid.startswith(k):
            return b
    return "ai"


def _board(r: dict) -> str:
    return "industry" if r["k"] == "industry" else "lab" if r["k"] in ("lab", "model") else r["b"] if r["k"] == "add" else board_of(r["uid"])


def _candidate(kind: str, uid: str, key: str) -> dict:
    """아직 기록에 없는 새 분야 — 화면이 보낸 이름을 믿지 않고 조사 자료에서 찾는다."""
    if kind == "part":
        from bot.industry import ALL, others, refresh
        refresh()
        c = next((c for c in (*ALL.values(), *others()) if c.T.key == uid), None)
        x = next((p for p in c.payload()["new"] if p["k"] == key), None) if c else None
        if x:
            return {"id": rid("part", uid, key), "k": "part", "uid": uid, "key": key, "n": f"{c.T.title} › {x['n']}", "w": x["w"], "st": "open", "at": now_kst().isoformat(timespec="minutes")}
    elif kind == "lab":
        from bot.lab import find_new
        x = find_new(uid, key)
        if x:
            return {"id": rid("lab", uid, key), "k": "lab", "uid": uid, "key": f"{uid}:{key}", "n": f"3D 모형 › {x['n']}", "w": x["w"], "st": "open", "at": now_kst().isoformat(timespec="minutes")}
    elif kind == "trend":
        from bot.ideas_more import trend_of
        x = trend_of(key)
        if x:
            return x | {"id": rid("add", "trend", "add", key, ""), "k": "add", "op": "add", "b": "trend", "st": "open", "at": now_kst().isoformat(timespec="minutes")}
    raise ValueError("조사 자료에서 찾지 못했습니다. 화면을 새로 고쳐 주십시오")


def running(r: dict) -> bool:
    return r["st"] == "running" and now_kst() - datetime.fromisoformat(r["job"]) < STALE


def decide(p: dict, *, start: bool = True, draw=None) -> dict:
    """{id | kind·uid·key, do: yes|no|undo}. 업종을 넣는 것만 뒤에서 오래 돌고, 나머지는 바로 화면을 다시 그린다."""
    do, draw = str(p.get("do")), draw or redraw
    if do not in ("yes", "no", "undo"):
        raise ValueError("요청 형식이 다릅니다")
    new = None if p.get("id") else _candidate(str(p.get("kind")), str(p.get("uid") or ""), str(p.get("key") or ""))
    want, gone = new["id"] if new else str(p["id"]), None
    with edit() as d:
        r = next((r for r in d["rows"] if r["id"] == want), None)
        if r is None:
            if not new:
                raise ValueError("이미 정리된 제안입니다. 화면을 새로 고쳐 주십시오")
            r = new
            d["rows"].append(r)
        if running(r):
            raise ValueError("만드는 중입니다. 끝난 뒤 다시 눌러 주십시오")
        if r["k"] == "industry" and do == "yes":
            if any(running(x) for x in d["rows"]):
                raise ValueError("다른 업종을 만드는 중입니다. 끝난 뒤 다시 눌러 주십시오")
            r |= {"st": "running", "job": now_kst().isoformat(timespec="seconds"), "why": ""}
        else:
            if r["k"] == "industry" and r.get("cat"):
                gone = r.pop("cat")["key"]
            r |= {"st": {"yes": "yes", "no": "no", "undo": "open"}[do], "on": now_kst().isoformat(timespec="minutes"), "why": ""}
        row = dict(r)
    if row["st"] == "running":
        if start:
            threading.Thread(target=build, args=(row,), daemon=True, name=f"idea-{want}").start()
        return {"ok": True, "wait": want}
    if gone:
        from bot.archive import ARCHIVE_ROOT
        (ARCHIVE_ROOT / f"ind_{gone}.html").unlink(missing_ok=True)
    draw((_board(row), "lab") if row["k"] == "part" and _board(row) != "lab" else (_board(row),))
    if row["k"] == "add" and do == "yes":
        from bot.ideas_more import later
        later(row["b"])
    return {"ok": True}


def build(r: dict, *, ai=None, universe=None, draw=None, num=None) -> None:
    """새 업종 만들기(뒤에서 돈다) — 목록을 받아 화면에 넣고, 매출을 받아 한 번 더 그린다. 근거는 다음 날 07:30 조사가 찾는다."""
    draw = draw or redraw
    try:
        patch = {"st": "yes", "on": now_kst().isoformat(timespec="minutes"), **draw_industry(r, ai, universe)}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        log.warning("ideas: %s 만들기 실패 — %s", r["n"], exc)
        patch = {"st": "open", "why": str(exc)[:300]}
    except Exception as exc:                                    # noqa: BLE001 — 뒤에서 도는 스레드라 여기서 안 잡으면 화면이 영영 '만드는 중' 이다
        log.exception("ideas: %s 만들기 실패", r["n"])
        patch = {"st": "open", "why": f"도중 오류({type(exc).__name__})"}
    try:
        with edit() as d:
            for x in d["rows"]:
                if x["id"] == r["id"]:
                    x |= patch
        draw(("industry",))
        if "cat" in patch:
            from bot.industry import ALL, refresh
            refresh()
            c = ALL[patch["cat"]["key"]]
            c.fill_numbers(now=now_kst(), num=num or c.numbers, until=time.time() + 900)
            draw(("industry",))
    except Exception:                                           # noqa: BLE001
        log.exception("ideas: %s 넣은 뒤 화면 그리기 실패", r["n"])


def jobs() -> dict:
    return {"ok": True, "run": [r["id"] for r in rows() if running(r)]}


# ── 화면 ─────────────────────────────────────────────────────────────
CSS = """
.idea{border-top:1px solid var(--row,var(--border));padding:11px 0}.idea p{margin:4px 0;line-height:1.55}.idea small{color:var(--muted)}
.idea .was{color:var(--muted)}.idea .bt{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:7px}
.idea button{font:inherit;font-size:13px;padding:6px 13px;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--text);cursor:pointer}.idea button.go{border-color:var(--accent);color:var(--accent)}.idea button:disabled{opacity:.5;cursor:default}
#ideas .link{color:var(--accent);text-decoration:none}#ideas .warn{color:var(--hot,#c98a1b)}#ideas .note{background:none;border:0;padding:0;font-size:12.5px;color:var(--muted);margin:8px 0 0}#ideas summary{cursor:pointer}
"""
JS = """<script>(function(){var box=document.getElementById('ideas');if(!box)return;var on=0;
function api(u,b){return fetch('api/'+u,b?{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{credentials:'include',cache:'no-store'}).then(function(r){return r.json()}).catch(function(){return{ok:false,error:'서버에 닿지 못했습니다. 잠시 뒤 다시 눌러 주십시오'}})}
function say(r,t,off){r.querySelector('[role=status]').textContent=t;r.querySelectorAll('button').forEach(function(b){b.disabled=!!off})}
function wait(r,id){say(r,'AI가 회사와 분야를 확인하는 중입니다. 10~30분쯤 걸리고 화면을 닫아도 계속합니다.',1);on=setTimeout(function(){api('idea_jobs').then(function(d){d.ok&&d.run.indexOf(id)<0?location.reload():wait(r,id)})},10000)}
box.onclick=function(e){var b=e.target.closest('button[data-do]');if(!b)return;var r=b.closest('.idea');say(r,'화면을 다시 그리는 중…',1);
api('idea',{id:r.dataset.id||'',kind:r.dataset.kind||'',uid:r.dataset.uid||'',key:r.dataset.key||'',do:b.dataset.do}).then(function(d){if(!d.ok)say(r,d.error);else if(d.wait)wait(r,d.wait);else location.reload()})};
box.querySelectorAll('.idea[data-run]').forEach(function(r){wait(r,r.dataset.id)})})()</script>"""
TAG = {"industry": "새 업종", "part": "새 분야", "text": "설명 바꾸기", "model": "새 3D 모형", "lab": "3D 모형", "add": "새로 넣기", "trend": "새 유행"}


def _tag(r: dict) -> str:
    return "빼기" if r.get("op") == "drop" else TAG[r["k"]]


def _fid(x: dict) -> str:
    """조사가 찾은 후보의 기록 이름 — 이미 정했나를 가린다."""
    return rid("add", "trend", "add", x["key"], "") if x.get("k") == "trend" else rid("part", x["uid"], x["key"])


def _row(r: dict) -> str:
    e = html.escape
    run = r["st"] == "running"
    body = f"<p class='was'>지금: {e(r.get('was') or r['old'])}</p><p>바꿀 글: {e(r['new'])}</p><p><small>{e(r['w'])}</small></p>" if r["k"] == "text" else f"<p>{e(r['w'] or '설명이 아직 없습니다')}</p>"
    cos = f"<p><small>{e(', '.join(c['n'] for c in r['cos']))}</small></p>" if r.get("cos") else ""
    src = f"<p><small>\u201c{e(r['q'])}\u201d <a class='link' href='{e(r['url'])}' target='_blank' rel='noopener noreferrer'>원문</a></small></p>" if r.get("q") else ""
    why = f"<p class='warn'>넣지 못했습니다: {e(r['why'])}</p>" if r.get("why") else "<p class='warn'>서버가 도중에 다시 시작돼 멈췄습니다. 다시 눌러 주십시오.</p>" if run and not running(r) else ""
    key = f"data-id='{e(r['id'])}'" if "at" in r else f"data-kind='{r['k']}' data-uid='{e(r['uid'])}' data-key='{e(r['key'])}'"
    return (f"<div class='idea' {key}{' data-run=1' if run and running(r) else ''}><b>{e(r['n'])}</b> <small>{_tag(r)}{' · ' + r['at'][5:10] if r.get('at') else ''}</small>{body}{cos}{src}{why}"
            f"<div class='bt'><button type='button' class='go' data-do='yes'>{'바꾸기' if r['k'] == 'text' else '빼기' if r.get('op') == 'drop' else '넣기'}</button><button type='button' data-do='no'>{'그대로 두기' if r.get('op') == 'drop' else '필요 없음'}</button><small role='status'></small></div></div>")


INTRO = {"industry": " 새 업종은 Claude 구독 한도를 쓰고, 막혀 있으면 유료인 Gemini가 대신합니다. 나머지는 요금이 없습니다.", "lab": "", "ai": ""}


def panel(board: str, fresh: list[dict] = (), up: str = "", only=None) -> str:
    """화면 위의 상자. `up` = API 까지의 상대 경로(하위 폴더의 화면). `fresh` = 조사가 찾은 새 분야 가운데 아직 정하지 않은 것({uid, key, n, w}). `only` = 이 화면 것만 고르는 함수."""
    e, xs = html.escape, rows()
    mine = [r for r in xs if _board(r) == board and (only is None or only(r))]
    had = {r["id"] for r in mine if r["st"] != "open"}
    ask = [r for r in mine if r["st"] in ("open", "running") and r["k"] in ("industry", "text", "add")] + [{"k": "part", "st": "open", **x} for x in fresh if _fid(x) not in had]
    done = [r for r in mine if r["st"] in ("yes", "no")][-20:][::-1]
    try:
        st = load()
        said = st.get("said") or "첫 찾기는 다음 07:30 실행에서 합니다"
        if board not in INTRO:                                  # 화면마다 도는 날이 달라 그 화면의 날을 적는다
            at, miss = (max((st.get(k) or {}).get(f"{p}_{board}", "") for p in ("ideas", "auto")) for k in ("at", "miss"))
            said = (f"{at[:10]}" if at else "아직 하지 않았습니다(며칠 안에 차례가 옵니다)") + (f" · {miss[:10]} 에는 답을 받지 못해 다시 합니다" if miss else "")
    except (OSError, ValueError):
        said = "제안 기록을 읽지 못했습니다"
    log_ = "".join(f"<div class='idea' data-id='{e(r['id'])}'><b>{e(r['n'])}</b> <small>{_tag(r)} · {'필요 없음' if r['st'] == 'no' else '뺌' if r.get('op') == 'drop' else '넣음'} {r.get('on', '')[5:10]}{' · ' + e(r['say']) if r.get('say') and r['st'] == 'yes' else ''}</small><div class='bt'><button type='button' data-do='undo'>되돌리기</button><small role='status'></small></div></div>" for r in done)
    head = f"🆕 넣을까요? {len(ask)}건" + (f" — {e(' · '.join(r['n'] for r in ask[:3]))}{' …' if len(ask) > 3 else ''}" if ask else " — 지금은 물어볼 것이 없습니다")
    if board in INTRO:
        how = "AI가 매주 새로 생긴 것과 낡은 설명을 찾아 여기에 묻습니다. 누르기 전에는 화면이 바뀌지 않습니다." + INTRO[board]
    else:
        from bot.ideas_more import BOARDS
        how = BOARDS[board].how or "AI가 두 주에 한 번 새로 넣을 것과 이제 틀린 것을 찾아 여기에 묻습니다. 누르기 전에는 화면이 바뀌지 않고, 나중에 되돌릴 수 있습니다. " + BOARDS[board].note
    return (f"<details class='guide' id='ideas'{' open' if any(r['st'] == 'running' for r in ask) else ''}><summary>{head}</summary><p>{how}</p>"
            + "".join(map(_row, ask)) + (f"<details><summary>지난 결정 {len(done)}건</summary>{log_}</details>" if log_ else "") + f"<p class='note'>마지막 찾기: {e(said)}</p></details>" + JS.replace("'api/'", f"'{up}api/'"))


def digest(done: str) -> tuple[str, str]:
    """텔레그램 한 통 — 지난번 뒤에 새로 물어볼 것."""
    xs = [r for r in rows() if r["st"] == "open" and r["k"] in ("industry", "text", "model", "add") and r["at"] > done]
    if not xs:
        return "", done
    body = "\n".join(f"• [{_tag(r)}] {html.escape(r['n'])} — {html.escape(r['w'][:110])} ({BOARD[_board(r)]})" for r in xs[:12])
    return f"🆕 <b>화면에 넣을까요? {len(xs)}건</b>\n{body}\n\n각 화면 위쪽 '넣을까요?' 에서 정하시면 됩니다.", max(r["at"] for r in xs)
