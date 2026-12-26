"""🗒️ 내 노트 — 회사마다 적는 생각·확인할 것·발표 복기, 그리고 서로의 연결(TenQ 방식 개편 6단계, 사용자 2026-12-26 "홈·기록 연결 해줘"). 화면은 `bot.notes_page`.

  · 저장 `~/.tradingagents/notes.db`(이 서버에만, 레포는 공개다). 하루 첫 저장 전에 `notes_backup/` 에 사본을 남긴다(14개). 지운 노트는 30일 동안 되살릴 수 있다.
  · 적을 때의 주가를 같이 남긴다 — 나중에 "그때 뒤로 얼마나 움직였나"를 볼 수 있게.
  · 연결: 글 속의 [[회사]] 는 그 회사와, #주제 는 그 주제와 잇는다. 회사를 못 찾은 [[이름]] 은 주제로 둔다.
  · 손볼 노트: 기한이 온 '확인할 것' · 마지막 노트 뒤에 새 실적이 나온 회사 · 아무 데도 이어지지 않은 노트.

  cd ~/stock && .venv/bin/python -m bot.notes --check     저장분 상태(읽기만)
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import sys
import uuid
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.notes")
KST = timezone(timedelta(hours=9))
KINDS = {"think": "생각", "check": "확인할 것", "review": "발표 복기"}
MAX_BODY, TRASH_DAYS, BACKUPS = 20000, 30, 14
_CO = re.compile(r"\[\[([^\[\]\n]{1,40})\]\]")
_TAG = re.compile(r"(?<![\w&/#])#([0-9A-Za-z가-힣_][\w·.-]{0,29})")


def db_path() -> Path:
    return Path(os.environ.get("TRADINGAGENTS_NOTES_DB") or Path.home() / ".tradingagents" / "notes.db")


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript("""
CREATE TABLE IF NOT EXISTS note(id TEXT PRIMARY KEY, tk TEXT, name TEXT, kind TEXT, body TEXT, due TEXT, done INT DEFAULT 0, price REAL, cur TEXT, at TEXT, up TEXT, gone TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS link(id TEXT, k TEXT, v TEXT, label TEXT, PRIMARY KEY(id, k, v));""")
    return con


def _now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def backup(today: str | None = None) -> None:
    """그날 첫 저장 전의 사본. 실패해도 저장은 막지 않는다."""
    p = db_path()
    f = p.parent / "notes_backup" / f"notes-{today or _now()[:10]}.db"
    if not p.exists() or f.exists():
        return
    try:
        f.parent.mkdir(exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        with closing(sqlite3.connect(p)) as a, closing(sqlite3.connect(tmp)) as b:
            a.backup(b)
        os.replace(tmp, f)
        for old in sorted(f.parent.glob("notes-*.db"))[:-BACKUPS]:
            old.unlink()
    except (OSError, sqlite3.Error) as exc:
        log.warning("notes: 사본을 못 남김(%s)", exc)


# ── 연결 ─────────────────────────────────────────────────────────────
def full(tk: str) -> str:
    """'005930' → '005930.KS'. 노트는 종목 화면과 같은 이름으로 묶는다."""
    tk = tk.strip().upper()
    if re.fullmatch(r"\d[0-9A-Z]{5}", tk):
        from bot.market import normalize_kr_ticker_suffix
        return normalize_kr_ticker_suffix(f"{tk}.KS") or f"{tk}.KS"
    return tk


def find_co(s: str) -> str:
    """이름이나 티커 → 티커. 못 찾으면 ''."""
    from bot.dashboard import resolve_name_to_ticker
    s = s.strip()
    try:
        if t := resolve_name_to_ticker(s):
            return full(t)
    except Exception as exc:                                     # noqa: BLE001 — 이름 하나가 저장을 막지 않게
        log.warning("notes: '%s' 를 못 찾음(%s)", s, type(exc).__name__)
        return ""
    return s if re.fullmatch(r"[A-Z]{1,5}([.-][A-Z]{1,2})?|\d{4,5}\.[A-Z]{1,3}", s) else ""


def links(body: str, tk: str, find=find_co) -> list[tuple[str, str, str]]:
    """[(co|tag, 값, 보이는 이름)] — 자기 회사로 가는 연결은 뺀다."""
    out: dict[tuple[str, str], str] = {}
    for m in _CO.finditer(body):
        s = m[1].strip()
        if t := find(s):
            if t != tk:
                out[("co", t)] = s
        elif s:
            out[("tag", s.lower())] = s
    for m in _TAG.finditer(_CO.sub(" ", body)):
        v = m[1].rstrip(".-·")
        if v and not v.isdigit():                                # '#1' 은 순번이다
            out.setdefault(("tag", v.lower()), v)
    return [(k, v, lab) for (k, v), lab in out.items()]


# ── 쓰기 ─────────────────────────────────────────────────────────────
def save(d: dict, *, find=find_co, quote=None, name=None) -> dict:
    """새로 쓰거나 고친다. 고칠 때는 처음 적은 때와 그때 주가를 그대로 둔다."""
    body = str(d.get("body") or "").strip()
    kind = d.get("kind") if d.get("kind") in KINDS else "think"
    due = str(d.get("due") or "").strip() if kind == "check" else ""
    if not body:
        return {"ok": False, "error": "적은 내용이 없습니다"}
    if len(body) > MAX_BODY:
        return {"ok": False, "error": f"노트 하나는 {MAX_BODY:,}자까지입니다(지금 {len(body):,}자)"}
    try:
        due = date.fromisoformat(due).isoformat() if due else ""
    except ValueError:
        return {"ok": False, "error": "기한 날짜가 올바르지 않습니다"}
    nid, tk = str(d.get("id") or ""), full(str(d.get("tk") or ""))
    if nid:
        with closing(connect()) as con:
            if not (r := con.execute("SELECT tk FROM note WHERE id=? AND gone=''", (nid,)).fetchone()):
                return {"ok": False, "error": "그 노트가 없습니다"}
            tk = r["tk"]
    ls = links(body, tk, find)
    q, nm = {}, ""
    if not nid and tk:
        if quote is None:
            from bot.compare import quote
        if name is None:
            from bot.compare import name_of as name
        try:
            q = quote(tk)
            nm = name(tk, q)
        except Exception as exc:                                 # noqa: BLE001 — 주가를 못 받아도 노트는 남긴다
            log.warning("notes: %s 주가·이름을 못 받음(%s)", tk, type(exc).__name__)
    backup()
    now = _now()
    with closing(connect()) as con:
        if nid:
            con.execute("UPDATE note SET kind=?, body=?, due=?, up=? WHERE id=?", (kind, body, due, now, nid))
        else:
            nid = uuid.uuid4().hex[:12]
            con.execute("INSERT INTO note(id, tk, name, kind, body, due, price, cur, at, up) VALUES(?,?,?,?,?,?,?,?,?,?)", (nid, tk, nm or tk, kind, body, due, q.get("price"), q.get("currency") or "", now, now))
        con.execute("DELETE FROM link WHERE id=?", (nid,))
        con.executemany("INSERT INTO link VALUES(?,?,?,?)", [(nid, *x) for x in ls])
        con.execute("DELETE FROM link WHERE id IN (SELECT id FROM note WHERE gone<>'' AND gone<?)", (lo := (datetime.now(KST) - timedelta(days=TRASH_DAYS)).isoformat(),))
        con.execute("DELETE FROM note WHERE gone<>'' AND gone<?", (lo,))
        con.commit()
    return {"ok": True, "id": nid}


def flag(nid: str, what: str, on: bool) -> dict:
    """done(확인함) · gone(지움) 켜고 끄기."""
    if what not in ("done", "gone"):
        return {"ok": False, "error": "모르는 요청입니다"}
    backup()
    with closing(connect()) as con:
        n = con.execute(f"UPDATE note SET {what}=? WHERE id=?", ((1 if on else 0) if what == "done" else (_now() if on else ""), nid)).rowcount
        con.commit()
    return {"ok": bool(n), "error": "" if n else "그 노트가 없습니다"}


# ── 읽기 ─────────────────────────────────────────────────────────────
def reports() -> dict[str, str]:
    """회사별 마지막 발표일(실적 발표 화면의 저장분). 국내는 6자리."""
    from bot import earn_results as er
    if not er.db_path().exists():
        return {}
    with closing(sqlite3.connect(f"file:{er.db_path()}?mode=ro", uri=True, timeout=10)) as con:
        return dict(con.execute("SELECT tk, max(d) FROM rep GROUP BY tk"))


def closes(tks: set[str]) -> dict[str, tuple[str, float]]:
    """마지막 종가(목표가 화면의 저장분) — {티커: (날짜, 값)}."""
    from bot import targets as tg
    if not tks or not tg.db_path().exists():
        return {}
    out = {}
    with closing(sqlite3.connect(f"file:{tg.db_path()}?mode=ro", uri=True, timeout=10)) as con:
        for t in tks:
            if r := con.execute("SELECT d, c FROM px WHERE m=? AND tk=?", tg.market(t)).fetchone():
                out[t] = r
    return out


def code(tk: str) -> str:
    return re.sub(r"\.K[SQ]$", "", tk)


def part(f, empty):
    """곁들이 자료 — 못 읽어도 노트는 보인다."""
    try:
        return f()
    except Exception as exc:                                     # noqa: BLE001
        log.warning("notes: 곁들이 자료를 못 읽음(%s: %s)", type(exc).__name__, exc)
        return empty


def listing(tk: str = "", *, today: str | None = None) -> list[dict]:
    """노트들(최근 고친 것부터). `tk` 가 있으면 그 회사의 노트와 그 회사를 [[ ]] 로 가리킨 노트."""
    from bot.targets import upside
    today = today or _now()[:10]
    if not db_path().exists():
        return []
    with closing(connect()) as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM note WHERE gone='' ORDER BY up DESC")]
        ln: dict[str, list] = {}
        for r in con.execute("SELECT * FROM link"):
            ln.setdefault(r["id"], []).append([r["k"], r["v"], r["label"]])
    rep, px = part(reports, {}), part(lambda: closes({r["tk"] for r in rows if r["tk"]}), {})
    newest = {r["tk"]: max(x["up"] for x in rows if x["tk"] == r["tk"]) for r in rows}
    aimed = {v for r in rows for k, v, _l in ln.get(r["id"], []) if k == "co"}
    soon = (date.fromisoformat(today) + timedelta(days=3)).isoformat()
    out = []
    for r in rows:
        r["ln"] = ln.get(r["id"], [])
        if tk and r["tk"] != tk and not any(k == "co" and v == tk for k, v, _l in r["ln"]):
            continue
        d, c = px.get(r["tk"], ("", None))
        r["now"], r["chg"] = d, upside(c, r["price"]) if d >= r["at"][:10] else None
        r["fix"] = [k for k, on in (("due", r["kind"] == "check" and not r["done"] and r["due"] and r["due"] <= soon), ("new", r["tk"] and r["up"] == newest[r["tk"]] and rep.get(code(r["tk"]), "") > r["up"][:10]),
                                    ("alone", not r["ln"] and r["tk"] not in aimed)) if on]
        r["rep"] = rep.get(code(r["tk"]), "")
        out.append(r)
    return out


def trash() -> list[dict]:
    if not db_path().exists():
        return []
    with closing(connect()) as con:
        return [dict(r) for r in con.execute("SELECT id, tk, name, kind, body, gone FROM note WHERE gone<>'' ORDER BY gone DESC LIMIT 50")]


def cards(tk: str = "") -> list[dict]:
    """다른 화면(종목 분석·스크리너 카드)에 적어 둔 메모. 읽기만 한다."""
    from bot.memos import _load
    out = []
    for s, lab in (("analysis", "종목 분석 카드"), ("screener", "스크리너 카드")):
        for i, v in (_load().get(s) or {}).items():
            t = i.split("|")[0].upper()
            if isinstance(v, dict) and v.get("text") and re.fullmatch(r"[0-9A-Z][0-9A-Z.\-]{0,11}", t) and (not tk or full(t) == tk):
                out.append({"tk": full(t), "where": lab, "body": v["text"], "up": datetime.fromtimestamp(v.get("updated") or 0, KST).isoformat(timespec="seconds"), "ref": i.split("|", 1)[1] if "|" in i else ""})
    return sorted(out, key=lambda x: x["up"], reverse=True)


def docs(tk: str, days: int = 90) -> dict:
    """내 자료(RAG·학습노트·텔레그램·블로그)에서 이 회사가 나온 글."""
    from bot.calls import names_of
    from bot.expert_library import find
    ns = names_of(tk)
    if not ns:
        return {"ok": False, "error": "이 회사의 이름을 몰라 내 자료에서 찾을 수 없습니다"}
    got, cnt, why = find(ns, (datetime.now(KST).date() - timedelta(days=days)).isoformat())
    return {"ok": True, "names": ns, "n": len(got), "cnt": cnt, "why": why, "rows": [{"t": str(x["title"] or "제목 없음")[:140], "d": x["arrived"], "src": x["src"], "who": x["source"], "u": x["url"]} for x in got[:40]]}


def check(out=print) -> int:
    out(f"# notes --check · {sys.executable} · 읽기만 합니다")
    if not db_path().exists():
        out("❓ 아직 적은 노트가 없습니다")
        return 0
    xs = listing()
    n = {k: sum(x["kind"] == k for x in xs) for k in KINDS}
    out(f"✅ 노트 {len(xs)}개({' · '.join(f'{KINDS[k]} {v}' for k, v in n.items())}) · 회사 {len({x['tk'] for x in xs if x['tk']})}곳 · 연결 {sum(len(x['ln']) for x in xs)}개 · 지운 것 {len(trash())}개")
    out("   손볼 것: " + " · ".join(f"{t} {sum(k in x['fix'] for x in xs)}" for k, t in (("due", "기한"), ("new", "새 실적"), ("alone", "외딴"))))
    out(f"   사본 {len(list((db_path().parent / 'notes_backup').glob('notes-*.db')))}개")
    return 0


if __name__ == "__main__":
    sys.exit(check())
