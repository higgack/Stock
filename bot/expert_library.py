"""📚 내가 이미 모아 둔 자료에서 찾기 — 새로 AI 로 읽기 전에 먼저 본다(사용자 2026-12-24 "우리 기존자료들(텔레그램, Stock,
RAG 및 학습노트)도 최대한 활용하면 비용과 내용을 더 좋게 할수 있을거야").

전부 같은 서버의 파일을 **읽기 전용**으로 연다(AI·네트워크 0). Thesis 폴더에는 아무것도 쓰지 않는다 — SQLite 도 `mode=ro`.
  · RAG       ~/Thesis/data/meta.db   — 텔레그램·링크·유튜브·PDF 원문 조각과 요약('Noah의 RAG')
  · 학습노트   ~/Thesis/data/notes.db + notes/*.md
  · 텔레그램·X ~/telegram-bot/(x-summary/)msg_store/*.json.gz — 요약 봇이 모은 채널 글 원문(최근 10일)
  · 블로그     ~/.tradingagents/blog_archive — 구독 블로그 글
한 곳이 없거나 못 열리면 그 사유만 남기고 나머지로 계속한다. 이 레포는 공개다 — 찾은 내용을 레포 파일에 적지 말 것.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.expert_library")
_KST = timezone(timedelta(hours=9))
RETRY = 20                         # 데이터베이스가 잠겨 있으면 쉬었다 다시 읽는 초
MAX_DOCS = 60                      # 한 번에 돌려주는 자료 수(최신 순)
BODY = 9000                        # 자료 하나에서 넘기는 글자
FULL = 120_000                     # 유튜브 자막은 통째로(대담 뒷부분을 놓치지 않게)


def thesis_data() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_THESIS_DATA") or Path.home() / "Thesis" / "data")


def _ro(db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    try:
        con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
    except sqlite3.OperationalError as exc:
        con.close()
        # 아무도 열고 있지 않은 WAL 파일은 읽기만 해도 옆에 보조 파일을 만들려 한다 — 남의 폴더라 못 만들어 막힌다(2026-12-26 bookmarks.db).
        # 쓰는 중인 기록(-wal)이 없을 때만 파일을 그대로 읽는다. 아무것도 만들지 않는다.
        if not re.search(r"readonly|unable to open", str(exc)) or not db.exists() or db.with_name(db.name + "-wal").exists():
            raise
        con = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def said_day(text: str, arrived: str) -> tuple[str, bool]:
    """(말한 날, 어림인가) — 글 머리에 적힌 날짜(들어온 날보다 늦지 않은 첫 것), 없으면 들어온 날."""
    for m in re.finditer(r"(20\d\d)\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})", (text or "")[:400]):
        try:
            d = date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            continue
        if d <= arrived:
            return d, False
    return arrived, True


def excerpt(text: str, names: list[str], n: int = BODY) -> str:
    """긴 글은 이름이 나온 자리 앞뒤만 — 짧거나 이름이 머리에 있으면 앞에서부터."""
    t = " ".join(str(text or "").split())
    if len(t) <= n:
        return t
    hits = [m.start() for a in names for m in re.finditer(re.escape(a), t, re.I)]
    if not hits or min(hits) < 300:
        return t[:n]
    out, end = [], 0
    for h in sorted(hits):
        if h < end:
            continue
        a, end = max(end, h - 500), h + 1200
        out.append(t[a:end])
        if sum(map(len, out)) >= n:
            break
    return " … ".join(out)[:n]


def is_talk(title: str, names: list[str]) -> bool:
    """본인이 나온 대담의 녹취·전문인가 — 이런 글은 자르지 않고 통째로 읽는다."""
    return _has(title or "", names) and bool(re.search(r"transcript|interview|인터뷰|대담|녹취|전문\s*번역", title or "", re.I))


def _has(text: str, names: list[str]) -> bool:
    low = str(text or "").lower()
    return any(a.lower() in low for a in names)


def _kst_day(iso_utc: str) -> str:
    try:
        d = datetime.fromisoformat(str(iso_utc))
    except ValueError:
        return str(iso_utc)[:10]
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(_KST).date().isoformat()


def _rag(names: list[str], since: str) -> list[dict]:
    con = _ro(thesis_data() / "meta.db")
    try:
        lo = (date.fromisoformat(since) - timedelta(days=1)).isoformat()      # 저장 시각이 UTC 라 하루 넉넉히
        like = " OR ".join(["title LIKE ? OR summary LIKE ?"] * len(names))
        rows = {r["id"]: dict(r) for r in con.execute(
            f"SELECT id, source, type, title, summary, ingested_at FROM documents WHERE ingested_at >= ? AND ({like})",
            [lo] + [f"%{a}%" for a in names for _ in (0, 1)])}
        # 제목·요약에 없고 본문에만 이름이 있는 글(글자 색인은 세 글자부터).
        for a in names:
            if len(a) < 3:
                continue
            for r in con.execute(
                    "SELECT d.id, d.source, d.type, d.title, d.summary, d.ingested_at FROM documents d WHERE d.ingested_at >= ? AND d.id IN "
                    "(SELECT doc_id FROM chunk_fts WHERE chunk_fts MATCH ?)", (lo, '"' + a.replace('"', '') + '"')):
                rows.setdefault(r["id"], dict(r))
        out = []
        for d in sorted(rows.values(), key=lambda r: r["ingested_at"], reverse=True)[:MAX_DOCS]:
            body = " ".join(r[0] or "" for r in con.execute(
                "SELECT f.text FROM chunk_fts_map m JOIN chunk_fts f ON f.rowid = m.rid WHERE m.doc_id = ? ORDER BY m.rid LIMIT 300", (d["id"],)))
            src = str(d["source"] or "")
            out.append({"key": f"rag:{d['id']}", "src": "RAG", "title": d["title"] or "", "summary": d["summary"] or "", "body": body,
                        "arrived": _kst_day(d["ingested_at"]), "url": src if src.startswith("http") else "", "source": "내 RAG"})
        return out
    finally:
        con.close()


def _notes(names: list[str], since: str) -> list[dict]:
    base = thesis_data()
    con = _ro(base / "notes.db")
    try:
        rows = [dict(r) for r in con.execute("SELECT id, title, source_ref, md_path, created FROM notes WHERE created >= ? "
                                             "ORDER BY created DESC LIMIT 400", (since,))]
    finally:
        con.close()
    out = []
    for r in rows:
        try:                                                   # 저장된 경로는 컨테이너 안의 경로다 — 파일 이름만 쓴다
            md = (base / "notes" / Path(r["md_path"] or f"{r['id']}.md").name).read_text(encoding="utf-8")
        except OSError:
            md = ""
        if _has(r["title"], names) or _has(md, names):
            ref = str(r["source_ref"] or "")
            out.append({"key": f"note:{r['id']}", "src": "학습노트", "title": r["title"] or "", "summary": "", "body": md,
                        "arrived": str(r["created"])[:10], "url": ref if ref.startswith("http") else "", "source": "내 학습노트"})
    return out


def _channels(names: list[str], since: str) -> list[dict]:
    base = Path(os.environ.get("TRADINGAGENTS_SUMMARY_BOT_DIR") or Path.home() / "telegram-bot")
    files = sorted([*(base / "msg_store").glob("*.json.gz"), *(base / "x-summary" / "msg_store").glob("*.json.gz")])
    if not files:
        raise FileNotFoundError("요약 봇 수집분 없음")
    out: dict[str, dict] = {}
    for p in files:
        try:
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                recs = json.load(fh).get("records") or []
        except (OSError, ValueError, EOFError, AttributeError) as exc:       # 요약 봇이 막 지우거나 쓰는 중일 수 있다
            log.info("expert_library: %s 읽기 실패: %s", p.name, exc)
            continue
        for r in recs:
            txt, link = str(r.get("text") or ""), str(r.get("link") or "")
            if str(r.get("ts") or "")[:10] >= since and len(txt) >= 80 and _has(txt, names):
                k = link or txt[:80]
                out.setdefault(k, {"key": f"msg:{k}", "src": "X" if p.name.startswith("x_") else "텔레그램", "title": " ".join(txt.split())[:80],
                                   "summary": "", "body": txt, "arrived": str(r["ts"])[:10], "url": link if link.startswith("http") else "",
                                   "source": str(r.get("folder") or r.get("user") or "채널 글")})
    return list(out.values())


def _blogs(names: list[str], since: str) -> list[dict]:
    base = Path.home() / ".tradingagents" / "blog_archive"
    out = []
    for day in sorted((p for p in base.iterdir() if p.is_dir() and p.name >= since), reverse=True):
        for f in day.glob("*.json"):
            try:
                r = json.loads(f.read_text(encoding="utf-8"))
                txt = f"{r.get('title')} {r.get('desc')}"
            except (OSError, ValueError, AttributeError):
                continue
            if _has(txt, names):
                out.append({"key": f"blog:{r.get('guid') or f.name}", "src": "블로그", "title": str(r.get("title") or ""), "summary": "",
                            "body": re.sub(r"<[^>]+>", " ", str(r.get("desc") or "")), "arrived": day.name,
                            "url": str(r.get("link") or ""), "source": str(r.get("blog_title") or "블로그")})
    return out


SOURCES = (("학습노트", _notes), ("RAG", _rag), ("텔레그램·X", _channels), ("블로그", _blogs))


def find(names: list[str], since: str) -> tuple[list[dict], dict[str, int], list[str]]:
    """`names` 중 하나가 나온 내 자료 → (자료 목록 최신 순, 원천별 건수, 못 연 원천의 사유). 같은 글은 한 번만."""
    got, cnt, why, seen = [], {}, [], set()
    for lab, fn in SOURCES:
        try:
            try:
                rows = fn(names, since)
            except sqlite3.OperationalError as exc:            # Thesis 가 저장하는 중이면 잠깐 막힌다(2026-12-25 실측) — 한 번 더
                if not (thesis_data() / "meta.db").exists():
                    raise                                      # 없는 파일은 기다려도 안 생긴다
                log.info("expert_library: %s 다시 읽기: %s", lab, exc)
                time.sleep(RETRY)
                rows = fn(names, since)
        except Exception as exc:                               # noqa: BLE001 — 한 원천이 막혀도 나머지로
            why.append(f"{lab}: {type(exc).__name__}" + (f"({str(exc)[:60]})" if isinstance(exc, sqlite3.Error) else ""))
            log.info("expert_library: %s 를 못 읽음: %s", lab, exc)
            continue
        n = 0
        for r in rows:
            text = f"{r['title']} {r['summary']} {r['body']}"
            r["date"], r["approx"] = said_day(f"{r['title']} {r['body']}", r["arrived"])
            sig = re.sub(r"\W+", "", str(r["body"] or r["title"]))[:160]
            if r["date"] < since or sig in seen or (r["url"] and r["url"] in seen):
                continue
            seen |= {sig, r["url"]} - {""}
            r["long"] = is_talk(r["title"], names)
            r["body"] = (r["body"] or text)[:FULL] if "youtu" in r["url"] or r["long"] else excerpt(r["body"] or text, names)
            got.append(r)
            n += 1
        cnt[lab] = n
    return sorted(got, key=lambda r: r["date"], reverse=True)[:MAX_DOCS], cnt, why


def topic_lines(terms: list[str], since: str, n: int = 8) -> list[str]:
    """질문 속 종목·주제에 대한 내 RAG 의 최근 요약 줄(제목에 그 낱말이 있는 글, 최신 순) — 질문 답변의 재료."""
    out, seen = [], set()
    try:
        con = _ro(thesis_data() / "meta.db")
    except sqlite3.Error as exc:
        log.info("expert_library: RAG 를 못 엶: %s", exc)
        return []
    try:
        for t in [x for x in terms if len(x) >= 2][:4]:
            for r in con.execute("SELECT title, summary, ingested_at FROM documents WHERE ingested_at >= ? AND title LIKE ? AND length(summary) > 80 "
                                 "ORDER BY ingested_at DESC LIMIT ?", (since, f"%{t}%", n)):
                k = re.sub(r"\W+", "", r["title"])[:40]
                if k not in seen:
                    seen.add(k)
                    out.append((_kst_day(r["ingested_at"]), " ".join(str(r["title"]).split())[:90], " ".join(str(r["summary"]).split())[:450]))
    except sqlite3.Error as exc:
        log.info("expert_library: RAG 주제 찾기 실패: %s", exc)
    finally:
        con.close()
    return [f"- {d} · {t}: {s}" for d, t, s in sorted(out, reverse=True)[:n]]
