"""📚 지식그래프(Thesis)에서 질문에 맞는 자료 찾기 — Archive(RAG)·Note·Wiki·관계·Links·지난 Q&A·언급 수와 텔레그램·블로그 글(사용자 2026-12-26).

모두 **읽기 전용**(`mode=ro`)이고 AI·네트워크를 쓰지 않는다. 한 곳이 없거나 느리면 그 사유만 남기고 나머지로 계속한다.
Universe 는 위키·관계·노트를 그림으로 묶은 화면이고 Commands 는 명령 목록이라 따로 읽을 자료가 없다.
이 레포는 공개다 — 찾은 내용을 레포 파일에 적지 말 것.
"""
from __future__ import annotations

import csv
import logging
import re
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from bot import expert_library as el
from bot.page_text import finder

log = logging.getLogger("bot.qa_library")
KST = timezone(timedelta(hours=9))
SECONDS = 20                       # 원문 색인 한 번에 쓰는 시간 상한 — 색인이 백만 줄이 넘는다
DOCS, BODY = 8, 1100               # 싣는 원문 수 · 하나에서 싣는 글자


def _open(name: str) -> sqlite3.Connection:
    p = el.thesis_data() / name
    if not p.exists():
        raise FileNotFoundError("파일 없음")
    con = el._ro(p)
    end = time.monotonic() + SECONDS
    con.set_progress_handler(lambda: time.monotonic() > end, 20_000)     # 시간이 다 되면 그 질의를 끊는다
    return con


def _today() -> date:
    return datetime.now(KST).date()


def _row(kind: str, title: str, at: str, text: str, url: str, score: float) -> dict:
    return {"k": kind, "t": " ".join(str(title or "제목 없음").split())[:110], "at": at, "x": text, "u": url if str(url).startswith("http") else "", "s": score}


def _fresh(day: str) -> float:
    """최근 글을 앞으로 — 오늘 1, 1년 전 0."""
    try:
        return max(0.0, 1 - (_today() - date.fromisoformat(day[:10])).days / 365)
    except ValueError:
        return 0.0


def _q(w: str) -> str:
    return '"' + w.replace('"', "") + '"'


def archive(ws: list[str], names: list[str]) -> list[dict]:
    """RAG 원문 — 낱말이 함께 나온 글, 회사 이름이 나온 글, 제목에 낱말이 있는 글을 최신 순으로 모아 맞은 낱말 수로 줄 세운다."""
    find, lines_of = finder(ws), {}
    with closing(_open("meta.db")) as con:
        long = [w for w in ws if len(w) >= 3]                            # 글자 색인은 세 글자부터
        asks = ([" AND ".join(map(_q, long[:4]))] if len(long) >= 2 else []) + [_q(n) for n in names[:3] if len(n) >= 3] + [_q(w) for w in long[:5]]
        cut = ""
        for a in dict.fromkeys(asks):
            try:
                for r in con.execute("SELECT doc_id, text FROM chunk_fts WHERE chunk_fts MATCH ? ORDER BY rowid DESC LIMIT 80", (a,)):
                    lines_of.setdefault(r["doc_id"], []).append(r["text"] or "")
            except sqlite3.OperationalError as exc:
                if "interrupted" not in str(exc):
                    raise
                cut = str(exc)
                break
        if cut and not lines_of:
            raise TimeoutError
        con.set_progress_handler(None, 0)
        got = list(dict.fromkeys([*names[:3], *ws[:5]]))                 # 제목은 한 번만 훑는다 — 낱말마다 훑으면 문서 전체를 여덟 번 읽는다
        for r in con.execute(f"SELECT id FROM documents WHERE {' OR '.join(['title LIKE ?'] * len(got))} ORDER BY ingested_at DESC LIMIT 120", [f"%{w}%" for w in got]):
            lines_of.setdefault(r["id"], [])
        out, seen = [], set()
        for i, chunks in lines_of.items():
            d = con.execute("SELECT source, type, title, summary, ingested_at FROM documents WHERE id=?", (i,)).fetchone()
            if not d:
                continue
            key = re.sub(r"\W+", "", str(d["title"] or ""))[:60]
            if key and key in seen:
                continue
            seen.add(key)
            best = sorted(dict.fromkeys(chunks), key=lambda c: -find(c))[:2]
            day = el._kst_day(d["ingested_at"])
            body = " ".join(str(d["summary"] or "").split())[:420]
            for c in best:
                if c[:80] not in body:
                    body += " … " + el.excerpt(c, ws, 520)
            s = 10 * find(f"{d['title']} {d['summary']} {' '.join(best)}") + 6 * find(str(d["title"])) + 6 * _fresh(day)
            out.append(_row("원문", d["title"], day, body[:BODY], str(d["source"] or ""), s))
    return sorted(out, key=lambda r: -r["s"])[:DOCS]


def notes(ws: list[str], names: list[str]) -> list[dict]:
    find, out = finder(ws), []
    for r in el._notes(names + ws, "2000-01-01"):
        n = find(f"{r['title']} {r['body']}")
        if n:
            out.append(_row("학습노트", r["title"], r["arrived"], el.excerpt(r["body"], names + ws, BODY), r["url"], 10 * n + 8 * find(r["title"]) + 5 * _fresh(r["arrived"])))
    return sorted(out, key=lambda r: -r["s"])[:4]


def wiki(ws: list[str], names: list[str]) -> list[dict]:
    """이름이 같은 위키 쪽, 없으면 이름이 들어 있는 쪽."""
    base = el.thesis_data() / "vault" / "SecondBrain" / "Wiki"
    if not base.is_dir():
        raise FileNotFoundError("폴더 없음")
    sq = lambda s: re.sub(r"[\W_]+", "", s).lower()                      # noqa: E731
    want, got = [sq(w) for w in dict.fromkeys([*names, *ws]) if len(sq(w)) >= 2], []
    for p in base.glob("*.md"):
        k = sq(p.stem)
        s = max((3 if k == w else 1 if len(w) >= 3 and w in k and len(k) <= len(w) + 8 else 0 for w in want), default=0)
        if s:
            got.append((s, p.stat().st_mtime, p))
    out = []
    for s, at, p in sorted(got, key=lambda x: (-x[0], -x[1]))[:4]:
        t = re.sub(r"\A---\n.*?\n---\n", "", p.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
        out.append(_row("위키", p.stem, f"{datetime.fromtimestamp(at, KST):%Y-%m-%d}", " ".join(t.split())[:1500 if s == 3 else 600], "", 20 * s))
    return out


def relations(ws: list[str], names: list[str]) -> list[dict]:
    """지식그래프의 관계 — 이름이 같은 개체에 붙은 것만(부분일치는 남의 회사를 부른다)."""
    with closing(_open("kg.db")) as con:
        key = lambda s: re.sub(r"[\s_\-·]+", "", s).lower()              # noqa: E731
        ks = list(dict.fromkeys(key(w) for w in [*names, *ws] if len(w) >= 2))[:12]
        if not ks:
            return []
        who = [r[0] for r in con.execute(f"SELECT canonical FROM entity_canon WHERE norm_key IN ({','.join('?' * len(ks))})", ks)]
        out = []
        for w in dict.fromkeys(who):
            rs = con.execute("SELECT src, rel, dst, ts FROM (SELECT * FROM edges WHERE src=? UNION SELECT * FROM edges WHERE dst=?) ORDER BY confidence DESC, ts DESC LIMIT 40", (w, w)).fetchall()
            if rs:
                xs = list(dict.fromkeys(f"{r['src']} — {r['rel']} → {r['dst']}" for r in rs))
                out.append(_row("관계", w, max(str(r["ts"] or "") for r in rs)[:10], " · ".join(xs)[:1600], "", 14 + min(len(xs), 20) / 4))
    return sorted(out, key=lambda r: -r["s"])[:3]


def links(ws: list[str], names: list[str]) -> list[dict]:
    find = finder([*names, *ws])
    with closing(_open("bookmarks.db")) as con:
        rs = con.execute("SELECT url, title, tags, memo, category, created FROM links ORDER BY created DESC").fetchall()
    out = [_row("링크", r["title"] or r["url"], str(r["created"])[:10], " · ".join(x for x in (f"분류 {r['category']}", r["tags"], r["memo"]) if x), r["url"], 5 * n) for r in rs if (n := find(f"{r['title']} {r['tags']} {r['memo']}"))]
    return sorted(out, key=lambda r: -r["s"])[:6]


def asked(ws: list[str], names: list[str]) -> list[dict]:
    """지식그래프에 전에 물어본 것 — AI 가 쓴 답이라 참고로만."""
    find = finder([*names, *ws])
    with closing(_open("qna.db")) as con:
        rs = con.execute("SELECT ts, question, answer FROM qna ORDER BY id DESC LIMIT 1500").fetchall()
    out = [_row("지난 Q&A(AI 답)", r["question"], str(r["ts"])[:10], " ".join(str(r["answer"]).split())[:700], "", 4 * n) for r in rs if (n := find(r["question"]))]
    return sorted(out, key=lambda r: (-r["s"], r["at"]))[:2]


def mentions(ws: list[str], names: list[str]) -> list[dict]:
    """내 자료에 이 이름이 하루 몇 건 나왔나 — 최근 14일과 그 앞 14일."""
    p = el.thesis_data() / "alpha" / "mentions_daily.csv"
    if not p.exists():
        raise FileNotFoundError("파일 없음")
    want = {n.lower() for n in names}
    if not want:
        return []
    t = _today()
    a, b = (t - timedelta(days=14)).isoformat(), (t - timedelta(days=28)).isoformat()
    cnt: dict[str, list[int]] = {}
    with p.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["date"] >= b and r["entity"].lower() in want:
                cnt.setdefault(r["entity"], [0, 0])[r["date"] < a] += int(float(r["docs"] or 0))
    return [_row("언급 수", n, t.isoformat(), f"내가 모은 글 가운데 {n} 이(가) 나온 글: 최근 14일 {x}건, 그 앞 14일 {y}건(기록된 날만)", "", 8) for n, (x, y) in cnt.items()][:3]


def _posts(fn, kind: str, days: int, top: int):
    def f(ws, names):
        find, out = finder([*names, *ws]), []
        for r in fn(names + [w for w in ws if len(w) >= 3], (_today() - timedelta(days=days)).isoformat()):
            n = find(f"{r['title']} {r['body']}")
            if n:
                out.append(_row(kind, f"{r['source']} · {r['title']}", r["arrived"], el.excerpt(r["body"], names + ws, 700), r["url"], 7 * n + 5 * _fresh(r["arrived"])))
        return sorted(out, key=lambda r: (-r["s"], r["at"]))[:top]
    return f


SOURCES = (("Archive", archive), ("Note", notes), ("Wiki", wiki), ("관계", relations), ("Links", links), ("지난 Q&A", asked), ("언급 수", mentions),
           ("텔레그램·X", _posts(el._channels, "채널 글", 10, 4)), ("블로그", _posts(el._blogs, "블로그", 60, 4)))


def search(ws: list[str], names: list[str], sources=None) -> tuple[list[dict], list[str]]:
    """(맞는 자료, 못 연 곳과 사유)."""
    if not ws and not names:
        return [], []
    got, bad = [], []
    for lab, fn in sources or SOURCES:
        t0 = time.monotonic()
        try:
            xs = fn(ws, names)
        except Exception as exc:                                         # noqa: BLE001 — 한 곳이 막혀도 나머지로
            log.info("qa_library: %s 를 못 읽음: %s: %s", lab, type(exc).__name__, exc)
            bad.append(f"{lab}({'시간 초과' if isinstance(exc, TimeoutError) or 'interrupted' in str(exc) else '아직 없음' if isinstance(exc, FileNotFoundError) else f'{type(exc).__name__}: {str(exc)[:80]}'})")
            continue
        log.info("qa_library: %s %d건 %.1f초", lab, len(xs), time.monotonic() - t0)
        got += xs
    return got, bad


def main(argv: list[str] | None = None) -> int:
    """`python -m bot.qa_library 낱말 …` — 원천마다 몇 건이 몇 초에 나오는지. 읽기 전용."""
    import sys
    ws = (sys.argv[1:] if argv is None else argv) or ["삼성전자", "HBM"]
    print(f"지식그래프 자료 찾기 · 낱말 {', '.join(ws)} · 폴더 {el.thesis_data()} · 읽기 전용")
    n = 0
    for lab, fn in SOURCES:
        t0 = time.monotonic()
        xs, bad = search(ws, ws[:1], [(lab, fn)])
        n += len(xs)
        print(f"  {'❌' if bad else '✅' if xs else '❓'} {lab}: {bad[0] if bad else f'{len(xs)}건'} · {time.monotonic() - t0:.1f}초" + (f" · {xs[0]['at']}" if xs else ""))
    return 0 if n else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    raise SystemExit(main())
