"""한국 수주 공시(종목별) — 나쁜양파 `📝 회사 A000000 수주 공시(신규)` 캡션.

발견 경위(사용자 2026-12-18): 나쁜양파가 자기 유료 채널 `Badonion 나쁜양파 (Korea)` 의
수주 공시 카드를 본 채널로 **포워드**한다. 레지스트리 파서 어느 것도 이 문법(계약금액·
내용·상대·기간·추정 수주잔고)을 받지 않아 관련성 필터에서 통째로 드랍되던 새 형식이다
(#83·#261·#330·#332·#370·#441 계열의 여덟 번째).

⚠️ 출처 구별: 이 카드는 **포워드**라 텔레그램이 원래 출처(Korea 채널)를 단다. 봇의 출처
게이트는 그런 포워드를 버리지만, 릴레이(리스너·백필)가 관련성 필터를 통과한 재게시 글의
(원래 채널, 원래 글 번호)를 `trade.relay_origins` 에 보증하므로 받는다(#411). 보드로 가르는
열쇠는 채널이 아니라 **캡션 문법**(헤더 `A######` + `수주 공시`)이다 — 나쁜양파가 같은 카드를
다른 경로로 올려도 같은 보드에 실린다.

수출 종목판과 달리 **월간 계열이 아니라 공시 사건**이다: 한 회사가 한 달에 여러 번 수주를
낼 수 있으므로 키는 (종목, 사건 지문)이고, 카드는 회사별 최신 공시 + 그 회사의 공시 이력 표다.

⚠️ 캡션 원문은 **스크린샷 기반 재구성**이다(2026-12-18 산일전기). 그래서 라벨 뒤 `:`·`：`
유무와 공백에 관대하고, 아는 라벨 밖의 줄도 버리지 않고 **그대로** 실는다(사용자 "밑에 있는
모든 코멘트를 캡쳐") — 원천 형식이 늘어도 화면에서 사라지지 않는다. 링크 문구
(`…에서 확인하기`)만 뺀다. 배포 뒤 첫 실물이 들어오면 픽스처를 원문으로 갈아끼운다(#155).
"""

from __future__ import annotations

import hashlib
import html as _html
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from trade.archive_template import (asof_footer, back_nav_html, card_html,
                                    max_ingest_iso)
from trade.cn_stock_flow import _CSS, _THEME_JS
from trade import stock_link as _sl
from bot.krx_code import is_krx_code

PARSE_VER = 1
TABLE = "kr_orders"
TITLE = "📝 한국 수주 공시(종목별)"

# 헤더: `📝 산일전기 A062040 수주 공시(신규)` — 이모지·공백 접두, 회사명엔 공백이 올 수 있다
# (`LS ELECTRIC`). 코드는 `A` + KRX 단축코드 6자리(영문 혼합 0015G0 포함, #459).
_RE_HEAD = re.compile(
    r"^[^\w\n]*(?P<name>[^\n]+?)\s+A?(?P<code>[0-9][0-9A-Z]{5})\s+수주\s*공시"
    r"\s*(?:\((?P<kind>[^)\n]{1,20})\))?", re.M)
_RE_LABEL = re.compile(r"^\s*(?P<k>[^:：\n]{1,20}?)\s*[:：]\s*(?P<v>.*)$")
_RE_AMT = re.compile(r"(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<u>조|억|만)")
_RE_PCT = re.compile(r"(?P<v>[+\-−]?\d+(?:\.\d+)?)\s*%")
_RE_LINK = re.compile(r"에서\s*확인하기|https?://", re.I)
_UNIT = {"조": 1e4, "억": 1.0, "만": 1e-4}     # 억 원 단위로 환산
_KNOWN = {"계약금액": "amount_text", "내용": "content", "상대": "counterparty",
          "기간": "period", "추정 수주잔고": "backlog_text"}


def amount_eok(s: str) -> float | None:
    """`395억` → 395 · `1조 2,000억` → 12000(억 원). 단위가 없으면 None — 지어내지 않는다(#32)."""
    total, hit = 0.0, False
    for m in _RE_AMT.finditer(s or ""):
        try:
            total += float(m.group("n").replace(",", "")) * _UNIT[m.group("u")]
            hit = True
        except ValueError:
            continue
    return total if hit else None


def _pct(s: str) -> float | None:
    m = _RE_PCT.search(s or "")
    if not m:
        return None
    try:
        return float(m.group("v").replace("−", "-"))
    except ValueError:
        return None


def parse_kr_order(caption: str) -> dict | None:
    """캡션 → 사건 dict 또는 None(이 문법이 아니면)."""
    if not caption:
        return None
    text = caption.replace("**", "").replace("：", ":")
    head = _RE_HEAD.search(text)
    if not head:
        return None
    code = head.group("code")
    name = head.group("name").strip(" -·|")
    if not name or not is_krx_code(code):
        return None
    out: dict = {"stock_code": code, "stock_name": name,
                 "kind": (head.group("kind") or "").strip() or None}
    notes: list[str] = []
    extras: list[str] = []
    for line in text[head.end():].splitlines():
        ln = line.strip()
        if not ln or _RE_LINK.search(ln):
            continue
        if ln.startswith(("*", "※")):
            notes.append(ln.lstrip("*※ ").strip())
            continue
        m = _RE_LABEL.match(ln)
        if m and m.group("k").strip() in _KNOWN:
            v = m.group("v").strip()
            out[_KNOWN[m.group("k").strip()]] = None if v in ("", "-", "—") else v
            continue
        extras.append(ln)                       # 아는 라벨 밖 — 버리지 않는다
    if not out.get("amount_text") and not out.get("content"):
        return None                             # 헤더만 비슷한 남의 글
    amt = out.get("amount_text") or ""
    out["amount_eok"] = amount_eok(amt.split("(")[0])
    out["sales_pct"] = _pct(amt[amt.find("("):]) if "(" in amt else None
    bl = out.get("backlog_text") or ""
    if "→" in bl:
        prev, _, cur = bl.partition("→")
        out["backlog_prev_eok"] = amount_eok(prev)
        out["backlog_eok"] = amount_eok(cur.split("(")[0])
        out["backlog_chg"] = _pct(cur[cur.find("("):]) if "(" in cur else None
    else:
        out["backlog_prev_eok"] = None
        out["backlog_eok"] = amount_eok(bl.split("(")[0])
        out["backlog_chg"] = None
    # 맨 끝의 공시 종류(`단일판매・공급계약체결`) — 라벨 없는 마지막 줄이면 그것으로 본다.
    out["report_type"] = extras.pop() if extras and "계약" in extras[-1] else None
    out["note"] = "\n".join(notes) or None
    out["extra"] = "\n".join(extras) or None
    key = "|".join(str(out.get(k) or "") for k in
                   ("stock_code", "kind", "amount_text", "content", "counterparty", "period"))
    out["event_key"] = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    out["parse_ver"] = PARSE_VER
    return out


COLS = ("stock_code", "event_key", "stock_name", "kind", "amount_text", "amount_eok",
        "sales_pct", "content", "counterparty", "period", "backlog_text",
        "backlog_prev_eok", "backlog_eok", "backlog_chg", "note", "extra",
        "report_type", "chart_media", "source_message_id", "posted_at", "raw_text",
        "updated_at", "parse_ver")
_REAL = ("amount_eok", "sales_pct", "backlog_prev_eok", "backlog_eok", "backlog_chg")
_INT = ("source_message_id", "parse_ver")

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
  stock_code TEXT NOT NULL, event_key TEXT NOT NULL,
  stock_name TEXT, kind TEXT, amount_text TEXT, amount_eok REAL, sales_pct REAL,
  content TEXT, counterparty TEXT, period TEXT, backlog_text TEXT,
  backlog_prev_eok REAL, backlog_eok REAL, backlog_chg REAL, note TEXT, extra TEXT,
  report_type TEXT, chart_media TEXT, source_message_id INTEGER, posted_at TEXT,
  raw_text TEXT, updated_at TEXT, parse_ver INTEGER,
  PRIMARY KEY (stock_code, event_key)
);
"""


def open_kr_orders_db(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.executescript(_SCHEMA)
    have = {r["name"] for r in conn.execute(f"PRAGMA table_info({TABLE})")}
    for col in COLS:                       # 스키마에서 도출한 마이그레이션(#24·#262)
        if col not in have:
            decl = "REAL" if col in _REAL else "INTEGER" if col in _INT else "TEXT"
            conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN {col} {decl}")
    return conn


def upsert(conn: sqlite3.Connection, row: dict, *, chart_media, source_message_id,
           posted_at: str, raw_text: str) -> bool:
    code, key = row.get("stock_code"), row.get("event_key")
    if not code or not key:
        return False
    ex = conn.execute(f"SELECT * FROM {TABLE} WHERE stock_code=? AND event_key=?",
                      (code, key)).fetchone()
    exd = dict(ex) if ex is not None else {}
    merged = {k: row.get(k) for k in COLS}
    for k, v in (("chart_media", chart_media), ("source_message_id", source_message_id),
                 ("posted_at", posted_at), ("raw_text", raw_text)):
        merged[k] = v if v not in (None, "") else exd.get(k)
    if exd.get("posted_at") and posted_at and exd["posted_at"] < posted_at:
        merged["posted_at"] = exd["posted_at"]          # 같은 공시의 되포워드 — 첫 게시 시각을 지킨다
    merged["updated_at"] = datetime.now(timezone.utc).isoformat()
    conn.execute(f"INSERT OR REPLACE INTO {TABLE} ({','.join(COLS)}) VALUES "
                 f"({','.join(':' + c for c in COLS)})", merged)
    return True


def ingest(conn: sqlite3.Connection, caption: str, *, source_message_id=None,
           posted_at: str = "", media_paths: list[str] | None = None) -> bool:
    parsed = parse_kr_order(caption)
    if parsed is None:
        return False
    return upsert(conn, parsed, chart_media=(media_paths or [None])[0],
                  source_message_id=source_message_id, posted_at=posted_at,
                  raw_text=caption)


def list_latest(conn: sqlite3.Connection) -> list[dict]:
    """회사별 가장 최근 공시 한 건씩, 최근 공시 순."""
    rows = [dict(r) for r in conn.execute(
        f"SELECT * FROM {TABLE} ORDER BY COALESCE(posted_at,'') DESC")]
    seen, out = set(), []
    for r in rows:
        if r["stock_code"] in seen:
            continue
        seen.add(r["stock_code"])
        out.append(r)
    return out


def history(conn: sqlite3.Connection, code: str) -> list[dict]:
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM {TABLE} WHERE stock_code=? ORDER BY COALESCE(posted_at,'') DESC",
        (code,))]


def _kst_day(iso: str | None) -> str:
    try:
        from datetime import timedelta
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return t.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return "—"


def _esc(v) -> str:
    return _html.escape(str(v)) if v not in (None, "") else "—"


def _hist_table(hist: list[dict]) -> str:
    if len(hist) < 2:
        return ""
    trs = "".join(
        "<tr>" + f"<td>{_kst_day(h.get('posted_at'))}</td><td>{_esc(h.get('kind'))}</td>"
        f"<td>{_esc(h.get('amount_text'))}</td><td>{_esc(h.get('content'))}</td>"
        f"<td>{_esc(h.get('counterparty'))}</td><td>{_esc(h.get('period'))}</td>"
        f"<td>{_esc(h.get('backlog_text'))}</td></tr>" for h in hist)
    return ('<table class="kr-htbl"><tr><th>게시일(KST)</th><th>구분</th><th>계약금액</th>'
            '<th>내용</th><th>상대</th><th>기간</th><th>추정 수주잔고</th></tr>' + trs + "</table>")


def _card_html(r: dict, hist: list[dict], media_prefix: str, kr_master: dict | None) -> str:
    code = r.get("stock_code") or ""
    raw_name = r.get("stock_name") or code
    name = _sl.linked_name(raw_name, _sl.lookup_href(code, raw_name, kr_master=kr_master))
    kind = f" · {_html.escape(r['kind'])}" if r.get("kind") else ""
    s = [f'<div class="kr-hd"><span class="kr-item">{name}</span>'
         f'<span class="kr-code">{_html.escape(code)}</span>'
         f'<span class="kr-mo">📅 {_kst_day(r.get("posted_at"))}{kind}</span></div>']
    if r.get("amount_text"):
        s.append(f'<div class="kr-rev">💰 계약금액 {_html.escape(r["amount_text"])}</div>')
    for lbl, k in (("📦 내용", "content"), ("🤝 상대", "counterparty"), ("🗓️ 기간", "period")):
        s.append(f'<div class="kr-lead">{lbl} {_esc(r.get(k))}</div>')
    if r.get("backlog_text"):
        s.append(f'<div class="kr-lead">📊 추정 수주잔고 {_html.escape(r["backlog_text"])}</div>')
    for k in ("note", "extra"):
        for ln in (r.get(k) or "").splitlines():
            s.append(f'<div class="kr-lead">{"* " if k == "note" else ""}{_html.escape(ln)}</div>')
    if r.get("report_type"):
        s.append(f'<div class="kr-lead">🏷️ {_html.escape(r["report_type"])}</div>')
    chart = ""
    media = r.get("chart_media") or ""
    if media:
        src = media if media.startswith(("http://", "https://", "/")) else media_prefix + media
        chart = (f'<div class="kr-chart"><img loading="lazy" src="{_html.escape(src)}" '
                 'alt=""></div>')
    return card_html("kr", s, [chart, _hist_table(hist)])


_SUB = ("Badonions 가 유료 채널 <b>Badonion 나쁜양파 (Korea)</b> 에서 포워드하는 "
        "<b>수주 공시</b> 카드를 회사별로 모은 페이지 · 카드 = 그 회사의 가장 최근 공시, "
        "펼치면 차트와 이 회사의 공시 이력<br>"
        "계약금액·추정 수주잔고는 원문 표기를 <b>그대로</b> 옮깁니다(추정 잔고는 나쁜양파의 "
        "추정치 — 공식 잔고 + 그 뒤 공시 수주 − 소진 추정). 아는 라벨 밖의 줄도 버리지 않고 적습니다.")


def render_html(conn: sqlite3.Connection, *, media_url_prefix: str = "../") -> str:
    head = ("<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>한국 수주 공시(종목별)</title><style>" + _CSS +
            "</style></head><body>" + _THEME_JS)
    rows = list_latest(conn)
    nav = back_nav_html()
    if not rows:
        return (head + "<div class='wrap'>" + nav + f"<h1>{TITLE}</h1>"
                "<div class='empty'>아직 수집된 한국 수주 공시(나쁜양파)가 없습니다.</div>"
                + asof_footer(0, "종목", None, max_ingest_iso(conn, TABLE))
                + "</div></body></html>")
    kr = _sl.kr_codes(r.get("stock_name") or "" for r in rows)
    cards = [_card_html(r, history(conn, r["stock_code"]), media_url_prefix, kr) for r in rows]
    latest = max((_kst_day(r.get("posted_at")) for r in rows), default=None)
    return (head + "<div class='wrap'>" + nav + f"<h1>{TITLE}</h1>"
            f"<div class='sub'>{_SUB}</div><div class='grid'>" + "".join(cards) + "</div>"
            + asof_footer(len(rows), "종목", latest if latest != "—" else None,
                          max_ingest_iso(conn, TABLE))
            + "</div></body></html>")


def regenerate(db_path: Path | str, out_path: Path | str, *,
               media_url_prefix: str = "../") -> None:
    conn = open_kr_orders_db(db_path)
    try:
        html = render_html(conn, media_url_prefix=media_url_prefix)
    finally:
        conn.close()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(html, encoding="utf-8")

