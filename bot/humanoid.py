"""🤖 휴머노이드 공급망 — 누가 어느 부위를 맡고, 납품이 어느 단계까지 왔나(목록은 `bot.humanoid_catalog`).

한국 공급계약은 이미 받아 둔 DART 공시 아카이브에서 고른다(새 호출 0). 공시에 '휴머노이드' 라고 적힌 계약만 단계를 올리고,
로봇이라고만 적혀 있으면 용도 미상으로 따로 적는다. 해지 공시와 취소 소식은 앞선 근거를 지목해 그 근거의 효력을 없앤다.
11개 부위에 안 맞는 부품은 '새 분야 후보'(part 가 `new:이름`)로 받는다.

단계는 근거가 정한다. 근거마다 원문을 받아 **회사 이름과 로봇 언급이 실제로 있는지** 코드가 대조한다.
매주 월요일 07:30 에 한 번 돌고, 그때 Claude 구독 한도로 새 근거를 찾는데, 인용한 문장이 원문에 글자 그대로 없으면 버리고, 단계도 문장이 말하는 만큼으로 낮춘다.
매출 성장은 회사 전체 숫자다(휴머노이드만의 매출이 아니다): 대만 = 월매출, 한국 = DART 분기, 그 밖 = Yahoo 분기.

  cd ~/stock && .venv/bin/python -m bot.humanoid --check
"""
from __future__ import annotations

import argparse
import hashlib
import html
import ipaddress
import json
import logging
import re
import socket
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bot.humanoid_catalog import BY_PART, BY_TK, CLAIMS, COS, PARTS, RANK, STAGES, Claim, Co

log = logging.getLogger("bot.humanoid")
KST = timezone(timedelta(hours=9))
GAP = timedelta(days=1)               # 실행은 매주 월요일 07:30 한 번(타이머). 이 간격은 서버 재시작 등으로 두 번 돌 때 AI·매출을 다시 부르지 않게 한다
KEEP_DAYS = 540                      # 새로 찾은 근거를 두는 기간
OLD_MONTHS = 12                      # 이보다 오래된 근거는 '오래됨' 으로 적는다
ROBOT = re.compile(r"휴머노이드|로봇|humanoid|robot|人形|機器人|机器人|ヒューマノイド|ヒト型|ロボット|optimus|digit", re.I)
HUMANOID = re.compile(r"휴머노이드|humanoid|人形|ヒューマノイド|ヒト型|optimus|옵티머스|아틀라스|\batlas\b|\bdigit\b|\bfigure\b", re.I)
# 단계마다 문장에 있어야 할 말 — 없으면 한 단계씩 낮춘다
SAYS = {"sales": re.compile(r"매출|납품|출하|양산 ?공급|revenue|sales|shipped|shipping|shipment|deliver|營收|出貨|营收|出货|売上|出荷", re.I),
        "order": re.compile(r"계약|수주|주문|채택|order|contract|agreement|award|design win|backlog|訂單|订单|合約|定点|受注|採用", re.I),
        "test": re.compile(r"시제품|샘플|표본|시험|협의|협상|인증|검증|prototype|sample|pilot|test|qualif|trial|evaluat|送樣|送样|試作|サンプル", re.I)}


def db_path() -> Path:
    return Path.home() / ".tradingagents" / "humanoid" / "humanoid.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS claim(id TEXT PRIMARY KEY, js TEXT, quote TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS chk(id TEXT PRIMARY KEY, ok INTEGER, why TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS num(tk TEXT PRIMARY KEY, label TEXT, v REAL, cur TEXT, y REAL, src TEXT, why TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS dart(id TEXT PRIMARY KEY, js TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    return con


def _meta(con: sqlite3.Connection, k: str, v: str | None = None) -> str:
    if v is not None:
        with con:
            con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))
        return v
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


def cid(c: Claim) -> str:
    return hashlib.sha256(f"{c.tk}|{c.part}|{c.url}{'|' + c.of if c.of else ''}".encode()).hexdigest()[:16]


# 취소·축소 소식임을 말하는 표현 — 없으면 앞선 근거를 건드리지 않는다
GONE = {"end": re.compile(r"취소|해지|철회|종료|파기|무산|cancel|terminat|withdr|scrap|取消|終止|解約|撤回", re.I),
        "cut": re.compile(r"축소|감액|지연|연기|미뤄|보류|delay|postpon|scal\w+ back|reduc|cut|push\w* back|延後|延期|縮小|减少", re.I)}
NEW = "new:"                         # 11개 부위에 없는 부품


# ── 원문 ─────────────────────────────────────────────────────────────
class Unreadable(RuntimeError):
    """원문을 읽지 못했다 — 근거가 틀렸다는 뜻이 아니다."""


def _public(url: str) -> None:
    """바깥 https 주소만. AI 가 적어 온 주소로 서버 안쪽을 부르지 않게 한다."""
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or u.port not in (None, 443) or u.username:
        raise Unreadable("https 주소가 아닙니다")
    try:
        ips = {a[4][0] for a in socket.getaddrinfo(u.hostname, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        raise Unreadable("주소를 찾지 못했습니다") from None
    if not ips or any(not ipaddress.ip_address(i).is_global for i in ips):
        raise Unreadable("바깥 주소가 아닙니다")


def fetch(url: str) -> str:
    """원문 글자(태그·스크립트 뺀 것)."""
    import requests
    for _hop in range(5):
        _public(url)
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; source-checker)", "Accept-Language": "ko,en;q=0.8"}, timeout=25, allow_redirects=False, stream=True)
            if r.is_redirect:
                url = urljoin(url, r.headers.get("location") or "")
                r.close()
                continue
            if r.status_code != 200:
                raise Unreadable(f"HTTP {r.status_code}")
            if "html" not in (r.headers.get("content-type") or "") and "text" not in (r.headers.get("content-type") or ""):
                raise Unreadable("글이 아닌 파일입니다")
            raw = b""
            for part in r.iter_content(65536):
                raw += part
                if len(raw) > 6_000_000:
                    break
            r.close()
        except requests.RequestException as exc:
            raise Unreadable(type(exc).__name__) from None
        enc = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else None
        if not enc:
            m = re.search(rb"charset=[\"']?([\w-]+)", raw[:4000])
            enc = m[1].decode() if m else "utf-8"
        try:
            t = raw.decode(enc, "replace")
        except LookupError:
            t = raw.decode("utf-8", "replace")
        t = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", t, flags=re.S | re.I)
        return html.unescape(re.sub(r"<[^>]+>", " ", t))
    raise Unreadable("주소가 계속 바뀝니다")


def squash(s: str) -> str:
    """띄어쓰기·따옴표·문장부호 차이를 지운 비교용 글."""
    return re.sub(r"[\W_]+", "", s).lower()


def names(co: Co) -> list[str]:
    return [co.name.split("(")[0], *(x for x in co.en.split(";") if x)]


def confirm(text: str, co: Co, quote: str = "") -> str:
    """원문이 이 근거를 받치나. 문제면 사유, 아니면 빈 글."""
    if len(squash(text)) < 200:
        raise Unreadable("본문이 비어 있습니다")
    s = squash(text)
    if not any(squash(n) in s for n in names(co)):
        return "원문에 회사 이름이 없습니다"
    if not ROBOT.search(text):
        return "원문에 로봇 이야기가 없습니다"
    if quote and squash(quote) not in s:
        return "인용한 문장이 원문에 없습니다"
    return ""


def verify(con: sqlite3.Connection, *, now: datetime, get=fetch, until: float) -> int:
    """아직 대조하지 않았거나 못 읽은 근거를 원문과 맞춰 본다."""
    n = 0
    done = {i: (ok, at) for i, ok, at in con.execute("SELECT id, ok, at FROM chk")}
    pages: dict[str, str | Unreadable] = {}
    for c in CLAIMS:
        i = cid(c)
        if i in done and (done[i][0] == 1 or done[i][1] > (now - GAP).isoformat()):
            continue
        if time.time() > until:
            break
        if c.url not in pages:
            try:
                pages[c.url] = get(c.url)
            except Unreadable as exc:
                pages[c.url] = exc
        p = pages[c.url]
        try:
            if isinstance(p, Unreadable):
                raise p
            why = confirm(p, BY_TK[c.tk])
            ok = 0 if why else 1
        except Unreadable as exc:
            ok, why = 2, str(exc)                                # 2 = 못 읽음
        with con:
            con.execute("INSERT OR REPLACE INTO chk VALUES(?,?,?,?)", (i, ok, why, now.isoformat(timespec="minutes")))
        n += 1
    return n


# ── 새 근거 ──────────────────────────────────────────────────────────
SYSTEM = "당신은 휴머노이드 로봇 공급망 조사원입니다. 웹 검색으로 원문을 확인한 것만 적습니다. 추측·증권사 목표가·종목 추천은 적지 않습니다. 요청한 JSON 만 출력합니다."


def scan_prompt(known: list[Claim], today: str) -> str:
    cos = ", ".join(f"{c.name}={c.tk}" for c in COS)
    old = "\n".join(f"- [{cid(c)}] {c.tk} · {c.part.removeprefix(NEW)} · {c.who} · {STAGES[c.stage]} · {c.ym}" for c in known if not c.of)
    new = sorted({c.part.removeprefix(NEW) for c in known if c.part.startswith(NEW)})
    return (f"오늘은 {today} 입니다. 최근 45일 안에 나온, 상장사의 **휴머노이드 로봇** 부품 납품·수주·시제품·생산 소식을 찾으십시오. 한국과 미국 상장사를 먼저, 그다음 대만·일본·중국·유럽.\n"
            "회사 공시·실적 발표·보도자료를 먼저 보고, 없으면 주요 언론. 주식 추천 글·블로그·커뮤니티는 쓰지 마십시오. 협동로봇·물류로봇만의 소식은 빼십시오.\n"
            f"**아래 목록의 계약·계획이 취소·해지·축소·지연됐는지**도 꼭 확인하십시오.\n이미 아는 것(달라진 것이 있을 때만 다시):\n{old}\n티커 목록(여기 없는 회사는 야후 티커로): {cos}\n"
            f"부위: {', '.join(p.key + '=' + p.name for p in PARTS)}\n단계: sales=매출이 이미 난다, order=계약·주문, test=시제품·표본·협의, plan=개발·계획, end=취소·해지, cut=축소·지연(뒤의 둘은 of 에 위 목록의 [번호] 필수)\n"
            f"부위에 도저히 안 맞는 부품이면 part 를 \"new\" 로 하고 newpart 에 짧은 한국어 이름, newwhy 에 무엇이고 왜 필요한지 한 문장. 이미 있는 새 분야: {', '.join(new) or '없음'}(같은 것이면 같은 이름)\n"
            "최대 10건. 확인된 것이 없으면 빈 배열.\n"
            '형식: [{"tk":"야후 티커","name":"회사 이름","en":"원문에 적힌 회사 이름","part":"부위","who":"고객·상대(비공개면 비공개)","stage":"단계","ym":"원문이 나온 달 2026-12",'
            '"text":"무슨 일인지 한국어 1~2문장, 숫자 포함","quote":"그 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)","url":"https://원문","of":"","newpart":"","newwhy":""}]')


def grade(quote: str, stage: str) -> str:
    """단계는 인용문이 말하는 만큼만 — 말이 없으면 낮춘다."""
    for s in ("sales", "order", "test"):
        if RANK[stage] >= RANK[s] and SAYS[s].search(quote):
            return s
    return "plan"


def new_part(name: str) -> str:
    """새 분야 이름 → 부위 키. 이미 있는 부위의 다른 이름이면 `ValueError`."""
    name = re.sub(r"\s+", " ", re.sub(r"[^\w가-힣·()/ -]", "", name)).strip()
    if not 2 <= len(name) <= 24 or not re.search(r"[가-힣]", name):
        raise ValueError("새 분야 이름")
    if any(squash(name) in squash(p.name) for p in PARTS):
        raise ValueError("이미 있는 부위")
    return NEW + name


def accept(x: dict, *, get, now: datetime, known: dict[str, Claim] | None = None) -> tuple[Claim, str, Co]:
    """AI 가 가져온 근거 하나를 원문과 대조해 받는다. 하나라도 어긋나면 `ValueError`(사유)."""
    f = {k: str(x.get(k) or "").strip() for k in ("tk", "name", "en", "part", "who", "stage", "ym", "text", "quote", "url", "of", "newpart", "newwhy")}
    old = None
    if f["stage"] in GONE:
        old = (known or {}).get(f["of"].strip("[]"))
        if not old or old.tk != f["tk"] or old.of:
            raise ValueError("취소·축소 소식인데 가리키는 근거가 없음")
        if not GONE[f["stage"]].search(f["quote"]):
            raise ValueError("인용문에 취소·축소라는 말이 없음")
        if f["ym"] < old.ym:
            raise ValueError("앞선 근거보다 오래된 소식")
        f["part"] = old.part
    elif f["part"] == "new":
        f["part"] = new_part(f["newpart"])
        if len(f["newwhy"]) < 10:
            raise ValueError("새 분야 설명 없음")
    if not re.fullmatch(r"[A-Z0-9&-]{1,10}(?:\.[A-Z]{1,3})?", f["tk"]) or f["part"] not in BY_PART and not f["part"].startswith(NEW) or f["stage"] not in SAYS and f["stage"] not in GONE and f["stage"] != "plan":
        raise ValueError("형식")
    if not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", f["ym"]) or not cg_back(now, 4) <= f["ym"] <= now.strftime("%Y-%m"):
        raise ValueError("최근 소식이 아님")
    if len(squash(f["quote"])) < 15 or not f["text"]:
        raise ValueError("인용문 없음")
    co = BY_TK.get(f["tk"]) or Co(f["tk"], f["name"][:24], f["en"].replace(";", " ").replace("|", " ")[:60], (f["part"],), "")
    try:
        t = get(f["url"])
        why = confirm(t, co, f["quote"])
    except Unreadable as exc:
        raise ValueError(f"원문을 못 읽음({exc})") from None
    if why:
        raise ValueError(why)
    if not HUMANOID.search(f["quote"] + " " + f["text"]) or not HUMANOID.search(t):
        raise ValueError("휴머노이드 소식이 아님")
    return Claim(f["tk"], f["part"], f["who"][:40] or "비공개", f["stage"] if old else grade(f["quote"], f["stage"]), f["ym"], f["text"][:220], f["url"], cid(old) if old else ""), f["quote"][:300], co


def cg_back(now: datetime, n: int) -> str:
    from bot.consumer_growth import back
    return back(now.strftime("%Y-%m"), n)


def scan(con: sqlite3.Connection, *, now: datetime, ask=None, get=fetch) -> str:
    """실행마다 한 번 · 구독 한도만. 실패하면 다음 실행 때 다시."""
    last = _meta(con, "scan_at")
    if last and now - datetime.fromisoformat(last) < GAP:
        return ""
    if ask is None:
        from bot import claude_sub
        if not claude_sub.ready():
            return _meta(con, "scan", "Claude 구독 연결이 없어 새 근거를 찾지 않았습니다")
        ask = claude_sub.ask
    _meta(con, "scan_at", now.isoformat())
    known = {cid(c): c for c, _q, _a, _c in claims(con)}
    text, why, _m = ask(scan_prompt(list(known.values()), now.strftime("%Y-%m-%d")), system=SYSTEM, timeout=900, search=True, label="humanoid_scan")
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        xs = json.loads(m.group(0)) if m else None
    except ValueError:
        xs = None
    if not isinstance(xs, list):
        return _meta(con, "scan", f"새 근거를 찾지 못했습니다({(why or '답을 읽지 못함')[:80]})")
    got, drop = 0, []
    for x in xs[:12]:
        try:
            c, q, co = accept(x if isinstance(x, dict) else {}, get=get, now=now, known=known)
        except ValueError as exc:
            drop.append(str(exc))
            log.info("humanoid: 버림 — %s · %s", str(x)[:120], exc)
            continue
        i = cid(c)
        if any(cid(k) == i for k in CLAIMS) or con.execute("SELECT 1 FROM claim WHERE id=?", (i,)).fetchone():
            continue
        with con:
            con.execute("INSERT INTO claim VALUES(?,?,?,?)", (i, json.dumps({"c": list(c), "co": [co.tk, co.name, co.en, list(co.parts), co.what], "pw": str(x.get("newwhy") or "").strip()[:160] if c.part.startswith(NEW) else ""}, ensure_ascii=False), q, now.isoformat(timespec="minutes")))
        got += 1
    with con:
        con.execute("DELETE FROM claim WHERE at<?", ((now - timedelta(days=KEEP_DAYS)).isoformat(),))
    return _meta(con, "scan", f"{now:%m-%d} 조사 · 새 근거 {got}건" + (f" · 원문 대조에서 {len(drop)}건 버림" if drop else ""))


def claims(con: sqlite3.Connection) -> list[tuple[Claim, str, str, Co]]:
    """(근거, 인용문, 더한 날, 회사) — 첫 목록은 인용문·날짜가 비어 있다."""
    out = [(c, "", "", BY_TK[c.tk]) for c in CLAIMS]
    for js, q, at in con.execute("SELECT js, quote, at FROM claim ORDER BY at"):
        d = json.loads(js)
        co = d["co"]
        out.append((Claim(*d["c"]), q, at, BY_TK.get(co[0]) or Co(co[0], co[1], co[2], tuple(co[3]), co[4])))
    return out


# ── DART 공급계약 ─────────────────────────────────────────────────────
_HUM = re.compile(r"휴머노이드|humanoid|인간형\s*로봇", re.I)
_BOT = re.compile(r"로봇|robot|액추에이터|엑추에이터|actuator|감속기|boston dynamics|보스턴\s*다이나믹스", re.I)
_KIND = (("red", r"감속기|reducer"), ("act", r"액추에이터|엑추에이터|actuator|구동"), ("hand", r"로봇\s*손|핸드|hand|그리퍼"), ("eye", r"카메라|라이다|비전|lidar|camera"),
         ("sense", r"센서|sensor"), ("batt", r"배터리|이차전지|battery"), ("screw", r"스크류|스크루|screw"), ("brg", r"베어링|bearing"), ("motor", r"모터|motor|자석"))


def _line(lines: list[str], head: str) -> str:
    return next((x.split(":", 1)[1].strip() for x in lines if x.startswith(head + ":")), "")


def contract(it: dict) -> dict | None:
    """공시 하나 → 로봇 공급계약이면 정리한 것, 아니면 None."""
    rn, code = str(it.get("report_nm") or ""), str(it.get("stock_code") or "").strip()
    if not re.search(r"공급계약|단일판매", rn) or "유동성" in rn or not code or not it.get("rcept_no"):
        return None
    lines = [str(x) for x in it.get("detail") or []]
    body = " ".join([rn, *lines])
    co = next((c for c in COS if c.tk.split(".")[0] == code and c.tk.endswith((".KS", ".KQ"))), None)
    hum = bool(_HUM.search(body))
    if not hum and not (co and _BOT.search(body)):
        return None
    name, who = _line(lines, "계약"), _line(lines, "계약상대")
    gone = "해지" in rn or "취소" in rn
    part = next((k for k, p in _KIND if re.search(p, name, re.I) and (not co or k in co.parts)), co.parts[0] if co else "")
    if not part:
        part = next((k for k, p in _KIND if re.search(p, body, re.I)), "maker")
    d = re.sub(r"\D", "", str(it.get("date") or it.get("rcept_dt") or it["rcept_no"]))[:8]
    fix = _line(lines, next((x.split(":")[0] for x in lines if x.startswith("정정")), "정정"))
    down = re.search(r"계약금액[^·]*\((-\d+)%\)", fix)
    if gone:
        text = f"공급계약 해지 공시{f' — {name}' if name else ''}. "
    else:
        text = f"공급계약 공시{f' — {name}' if name else ''}. " + " ".join(f"{k} {v}." for k, v in (("금액", _line(lines, "계약금액")), ("기간", _line(lines, "기간")), ("정정", fix if "금액 무변" not in fix else "")) if v)
    if not hum:
        text += " 휴머노이드용인지는 공시에 없습니다."
    return {"id": str(it["rcept_no"]), "code": code, "tk": co.tk if co else "", "name": co.name if co else str(it.get("corp_name") or code), "part": part, "who": who or "비공개", "kind": "end" if gone else "order" if hum else "rb",
            "d": d, "text": text.strip()[:300], "key": squash(name), "down": bool(down and int(down[1]) <= -10)}


def pull_dart(con: sqlite3.Connection, *, now: datetime, items=None) -> int:
    """받아 둔 공시에서 로봇 공급계약을 고른다. 나중에 상세가 채워진 공시도 다음 번에 잡힌다."""
    if items is None:
        from bot.dart_feed import load_all_archives
        first = not _meta(con, "dart_at")
        items = [x for v in load_all_archives(400 if first else 30).values() for x in v]
    n, quiet = 0, (now - timedelta(days=7)).strftime("%Y%m%d")
    have = {i for (i,) in con.execute("SELECT id FROM dart")}
    for it in items:
        r = contract(it)
        if not r:
            continue
        if not r["tk"]:
            from bot.market import normalize_kr_ticker_suffix
            r["tk"] = normalize_kr_ticker_suffix(r["code"] + ".KS")
        with con:
            if r["id"] in have:
                con.execute("UPDATE dart SET js=? WHERE id=?", (json.dumps(r, ensure_ascii=False), r["id"]))
            else:                                                # 처음 켤 때 딸려 온 옛 공시는 알리지 않는다
                con.execute("INSERT OR IGNORE INTO dart VALUES(?,?,?)", (r["id"], json.dumps(r, ensure_ascii=False), now.isoformat(timespec="minutes") if r["d"] >= quiet else ""))
                have.add(r["id"])
                n += 1
    _meta(con, "dart_at", now.isoformat(timespec="minutes"))
    return n


def contracts(con: sqlite3.Connection) -> list[dict]:
    """공시 목록 — 같은 계약은 마지막 공시만, 해지된 계약에는 `dead`. 최근 것부터."""
    rows = sorted(({**json.loads(js), "at": at} for js, at in con.execute("SELECT js, at FROM dart")), key=lambda r: r["id"])
    live: dict[tuple, dict] = {}
    out = []
    for r in rows:
        k = (r["tk"], r["key"] or r["id"])
        if r["kind"] == "end":
            hit = [x for (tk, _k), x in live.items() if tk == r["tk"] and not x.get("dead") and (r["key"] and r["key"] == x["key"] or not r["key"] and r["who"] != "비공개" and r["who"] == x["who"])]
            r["hit"] = len(hit) == 1
            if r["hit"]:
                hit[0]["dead"] = r
            out.append(r)
        else:
            if k in live and not live[k].get("dead"):
                out.remove(live[k])
                r["at"] = r["at"] if r["down"] else live[k]["at"]    # 금액이 준 정정만 새 소식이다
            live[k] = r
            out.append(r)
    return out[::-1]


# ── 회사 숫자 ────────────────────────────────────────────────────────
def revenue(tk: str) -> tuple[str, float, str, float | None, str]:
    """(기간, 매출, 통화, 전년비, 출처). 못 받으면 예외."""
    from bot.consumer_growth import pct
    if tk.endswith((".KS", ".KQ")):
        from bot.dart_client import dart_ready, get_dart
        from bot.dart_quarterly import get_quarterly_series
        dart = get_dart()
        if not dart_ready(dart):
            raise LookupError("DART 인증키 없음")
        qs = [q for q in get_quarterly_series(dart, tk, n=5) or [] if (q.get("financials") or {}).get("매출")]
        if not qs:
            raise LookupError("분기 매출 없음")
        q = qs[-1]
        old = next((p for p in qs if (p["year"], p["quarter"]) == (q["year"] - 1, q["quarter"])), None)
        return q["label"], float(q["financials"]["매출"]), "KRW", pct(q["financials"]["매출"], old["financials"]["매출"]) if old else None, "DART"
    import yfinance as yf
    t = yf.Ticker(tk)
    df = t.quarterly_income_stmt
    if df is None or df.empty or "Total Revenue" not in df.index:
        raise LookupError("분기 매출 없음")
    s = {d.date(): float(v) for d, v in df.loc["Total Revenue"].items() if v == v}
    if not s:
        raise LookupError("분기 매출 없음")
    e = max(s)
    old = next((v for d, v in s.items() if 350 <= (e - d).days <= 380), None)
    return e.strftime("%Y-%m"), s[e], str((t.fast_info or {}).get("currency") or ""), pct(s[e], old), "Yahoo"


def taiwan() -> dict[str, tuple[str, float, float | None]]:
    """대만 회사 — 최근 석 달 월매출의 전년비(이미 받아 둔 자료)."""
    from bot import tw_revenue as tr
    p = tr.db_path()
    if not p.exists():
        return {}
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    out = {}
    try:
        for c in COS:
            if not c.tk.endswith(".TW"):
                continue
            s = dict(con.execute("SELECT ym, v FROM rev WHERE code=?", (c.tk[:-3],)))
            e = max(s, default="")
            ms, ps = [tr.add_months(e, -i) for i in range(3)] if e else [], [tr.add_months(e, -i) for i in range(12, 15)] if e else []
            if ms and all(m in s for m in ms):
                a = sum(s[m] for m in ms)
                out[c.tk] = (e, a * 1000.0, tr.pct(a, sum(s[m] for m in ps)) if all(m in s for m in ps) else None)
    finally:
        con.close()
    return out


def pull_numbers(con: sqlite3.Connection, *, now: datetime, get=revenue, until: float) -> int:
    lo, n = (now - GAP).isoformat(), 0
    have = dict(con.execute("SELECT tk, at FROM num"))
    for co in {c.tk: c for _c, _q, _a, c in claims(con)} | BY_TK:
        if co.endswith((".TW", ".TWO")) and co in BY_TK or have.get(co, "") > lo:
            continue
        if time.time() > until:
            break
        try:
            row = (*get(co), "")
        except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않게
            log.info("humanoid: %s 매출 못 받음 — %s", co, exc)
            old = con.execute("SELECT label, v, cur, y, src FROM num WHERE tk=?", (co,)).fetchone()
            row = (*(old or ("", None, "", None, "")), f"{type(exc).__name__}: {str(exc)[:60]}")
        with con:
            con.execute("INSERT OR REPLACE INTO num VALUES(?,?,?,?,?,?,?,?)", (co, *row, now.isoformat(timespec="minutes")))
        n += 1
    return n


def sync(*, out=print, now: datetime | None = None, get=fetch, num=revenue, ask=None, items=None, budget_sec: float = 1500) -> None:
    now, t0, con = now or datetime.now(KST), time.time(), connect()
    try:
        v = verify(con, now=now, get=get, until=t0 + budget_sec * .3)
        try:
            d = pull_dart(con, now=now, items=items)
        except Exception as exc:                                 # noqa: BLE001 — 공시 쪽이 막혀도 나머지는 한다
            log.exception("humanoid: 공시 읽기 실패")
            d = f"실패({type(exc).__name__})"
        s = scan(con, now=now, ask=ask, get=get)
        n = pull_numbers(con, now=now, get=num, until=t0 + budget_sec)
        _meta(con, "at", now.isoformat(timespec="minutes"))
        out(" · ".join(x for x in (f"원문 {v}건 대조", f"새 로봇 계약 공시 {d}{'' if isinstance(d, str) else '건'}", s, f"회사 매출 {n}곳", f"{time.time() - t0:.0f}초") if x))
    finally:
        con.close()


# ── 화면 자료 ────────────────────────────────────────────────────────
def market(tk: str) -> str:
    return {"KS": "KR", "KQ": "KR", "TW": "TW", "TWO": "TW", "T": "JP", "SS": "CN", "SZ": "CN", "HK": "CN"}.get(tk.rpartition(".")[2], "EU") if "." in tk else "US"


def payload(now: datetime | None = None) -> dict:
    now, con = now or datetime.now(KST), connect()
    try:
        chk = {i: (ok, w) for i, ok, w in con.execute("SELECT id, ok, why FROM chk")}
        nums = {r[0]: r[1:] for r in con.execute("SELECT tk, label, v, cur, y, src FROM num WHERE v IS NOT NULL")}
        try:
            tw = taiwan()
        except (sqlite3.Error, ImportError) as exc:
            log.warning("humanoid: 대만 월매출을 못 읽었습니다(%s)", exc)
            tw = {}
        nums |= {k: (e, v, "TWD", y, "월매출") for k, (e, v, y) in tw.items()}
        old = cg_back(now, OLD_MONTHS)
        cos: dict[str, dict] = {}
        for c in COS:
            cos[c.tk] = {"t": c.tk, "n": c.name, "m": market(c.tk), "p": list(c.parts), "w": c.what, "c": []}
        cs = claims(con)
        gone = {c.of: (c, cid(c)) for c, _q, _a, _co in sorted(cs, key=lambda x: (x[0].stage == "end", x[0].ym)) if c.of}     # 취소가 축소·지연을 이긴다
        for c, q, at, co in cs:
            r = cos.setdefault(c.tk, {"t": c.tk, "n": co.name, "m": market(c.tk), "p": [], "w": co.what, "c": []})
            if c.part not in r["p"]:
                r["p"].append(c.part)
            ok, why = (1, "") if q else chk.get(cid(c), (None, ""))
            if ok == 0:                                          # 원문과 어긋난 근거는 싣지 않는다
                continue
            r["c"].append({"p": c.part, "who": c.who, "s": c.stage, "ym": c.ym, "x": c.text, "u": c.url, "ok": ok, "q": q, "at": at[:10], "old": c.ym < old})
            if cid(c) in gone:
                g = gone[cid(c)][0]
                r["c"][-1]["gone"] = [g.stage, g.ym, g.text, g.url]
        for x in contracts(con):
            r = cos.setdefault(x["tk"], {"t": x["tk"], "n": x["name"], "m": "KR", "p": [], "w": "휴머노이드 공급계약을 공시한 회사", "c": []})
            if x["part"] not in r["p"]:
                r["p"].append(x["part"])
            ym = f"{x['d'][:4]}-{x['d'][4:6]}"
            r["c"].append({"p": x["part"], "who": x["who"], "s": x["kind"], "ym": ym, "x": x["text"] + ("" if x["kind"] != "end" or x["hit"] else " 어느 계약인지 이 화면의 근거와 이어지지 않아 단계는 그대로 뒀습니다. 원문을 확인하십시오."),
                           "u": dart_url(x["id"]), "ok": 1, "q": "", "at": x["at"][:10], "old": ym < old, "dart": 1})
            if x.get("dead"):
                g = x["dead"]
                r["c"][-1]["gone"] = ["end", f"{g['d'][:4]}-{g['d'][4:6]}", "해지 공시가 나왔습니다.", dart_url(g["id"])]
            elif x["down"]:
                r["c"][-1]["gone"] = ["cut", ym, "정정 공시에서 계약금액이 줄었습니다.", dart_url(x["id"])]
        for r in cos.values():
            r["c"].sort(key=lambda x: (x["ym"], RANK[x["s"]]), reverse=True)
            live = [x for x in r["c"] if not (x.get("gone") or [""])[0] == "end"]
            live = [x for x in live if not x["old"]] or live
            r["s"] = max((x["s"] for x in live if RANK[x["s"]]), key=RANK.get, default="")
            k = nums.get(r["t"])
            r["num"] = [k[0], k[1], k[2], k[3], k[4]] if k else None
        ps = []
        tr, ex = _trade()
        for p in PARTS:
            ps.append({"k": p.key, "n": p.name, "x": p.x, "y": p.y, "w": p.what, "t": p.watch, "tr": tr(p.hs) if p.hs and tr else None, "kx": ex(p.hs) if p.hs and ex else None})
        why = {json.loads(js)["c"][1]: json.loads(js).get("pw", "") for (js,) in con.execute("SELECT js FROM claim ORDER BY at DESC")}
        new = [{"k": k, "n": k.removeprefix(NEW), "w": why.get(k, ""), "t": "아직 11개 부위에 넣지 않은 새 분야입니다. 여러 회사가 겹쳐 나오는지 볼 것."} for k in dict.fromkeys(p for r in cos.values() for p in r["p"] if p.startswith(NEW))]
        return {"parts": ps, "new": new, "cos": sorted(cos.values(), key=lambda r: (-RANK[r["s"]], "KR US TW JP CN EU".split().index(r["m"]), r["n"])), "scan": _meta(con, "scan"), "at": _meta(con, "at"), "bad": sum(ok == 0 for ok, _w in chk.values())}
    finally:
        con.close()


def _trade():
    """부품 품목의 각국 수입·한국 수출(소비 트렌드가 받아 둔 것). 없으면 None."""
    from bot import consumer_trends as ct
    try:
        if not ct.db_path().exists():
            raise FileNotFoundError
        con = ct.connect()
        try:
            b = ct.Board(con)
        finally:
            con.close()

        def tr(hs):
            m = b.measure(hs)
            return {"g": m["g"], "kg": m["kg"], "end": b.end, "v": m["v"], "n": len(b.cs)} if m else None
    except (OSError, sqlite3.Error) as exc:
        log.info("humanoid: 각국 수입 자료 없음(%s)", type(exc).__name__)
        tr = None
    try:
        rows = ct.korea()

        def ex(hs):
            return ct.korea_of(rows, hs)
    except (sqlite3.Error, ImportError) as exc:
        log.warning("humanoid: 한국 수출을 못 읽었습니다(%s)", exc)
        ex = None
    return tr, ex


def dart_url(i: str) -> str:
    return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={i}"


def digest(con: sqlite3.Connection, done: str) -> tuple[str, str]:
    """새로 더한 근거 요약(텔레그램). (글, 어디까지 알렸나)."""
    xs = [(c, at, co) for c, _q, at, co in claims(con) if at]
    xs += [(Claim(x["tk"], x["part"], x["who"], x["kind"], x["d"], x["text"], dart_url(x["id"])), x["at"], Co(x["tk"], x["name"], "", (), "")) for x in contracts(con) if x["at"]]
    new = max((at for _c, at, _co in xs), default="0")
    if not done:
        return "", new
    xs = sorted((x for x in xs if x[1] > done), key=lambda x: ("KR US".find(market(x[0].tk)) < 0, -RANK[x[0].stage]))
    if not xs:
        return "", max(done, new)
    e = html.escape
    return "🤖 <b>휴머노이드 공급망 새 소식</b>\n" + "\n".join(f"• <b>{e(co.name)}</b> [{STAGES[c.stage]}] {e(c.text)} <a href=\"{e(c.url)}\">원문</a>" for c, _a, co in xs[:8]), new


def check(out=print) -> int:
    if not db_path().exists():
        out("❓ 아직 한 번도 받지 않았습니다")
        return 2
    d, con = payload(), connect()
    try:
        chk = con.execute("SELECT id, ok, why FROM chk").fetchall()
        err = con.execute("SELECT tk, why FROM num WHERE why<>''").fetchall()
        extra = con.execute("SELECT COUNT(*) FROM claim").fetchone()[0]
        ds, dat = contracts(con), _meta(con, "dart_at")
    finally:
        con.close()
    by = {cid(c): c for c in CLAIMS}
    ok, bad, un = ([(i, w) for i, o, w in chk if o == k and i in by] for k in (1, 0, 2))
    out(f"마지막 확인 {d['at'] or '없음'} · {d['scan'] or '새 근거 조사는 아직'}")
    out(f"{'✅' if ok and not bad else '❌' if bad else '❓'} 첫 목록 근거 {len(CLAIMS)}건 — 원문과 맞음 {len(ok)} · 어긋남 {len(bad)} · 못 읽음 {len(un)} · 아직 {len(CLAIMS) - len(chk)} / 그 뒤 더한 근거 {extra}건")
    for i, w in bad + un:
        out(f"   {'❌' if (i, w) in bad else '⚠️'} {BY_TK[by[i].tk].name} — {w} · {by[i].url}")
    n = {k: sum(x["kind"] == k for x in ds) for k in ("order", "rb", "end")}
    out(f"{'✅' if dat else '❌'} DART 공급계약 — 마지막 확인 {dat or '없음'} · 휴머노이드 {n['order']} · 로봇(용도 미상) {n['rb']} · 해지 {n['end']}")
    for x in ds[:8]:
        out(f"   {x['d']} {x['name']} [{STAGES[x['kind']]}] {x['text'][:90]}")
    out(f"ℹ️ 새 분야 후보 {', '.join(x['n'] for x in d['new']) or '없음'}")
    have = [r for r in d["cos"] if r["num"] and r["num"][3] is not None]
    out(f"{'✅' if len(have) >= len(d['cos']) * .7 else '❌'} 회사 매출 전년비 {len(have)}/{len(d['cos'])}곳")
    for t, w in err[:15]:
        out(f"   ⚠️ {t} — {w}")
    out(f"ℹ️ 부품 교역 {sum(p['tr'] is not None for p in d['parts'])}/{sum(bool(p.hs) for p in PARTS)}부위 · 한국 수출 {sum(p['kx'] is not None for p in d['parts'])}부위")
    return 1 if bad or len(have) < len(d["cos"]) * .7 else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="휴머노이드 공급망")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return check()
    from bot.env_keys import env_key
    env_key("DART_API_KEY")
    from bot.humanoid_page import regenerate
    regenerate()
    sync(out=lambda s: print(s, flush=True))
    try:
        from bot.data_digest import deliver
        con = connect()
        try:
            deliver("hm", lambda done: digest(con, done))
        finally:
            con.close()
    except Exception:                                            # noqa: BLE001 — 알림이 막혀도 화면은 그린다
        log.exception("humanoid: 알림 실패")
    print("화면:", "다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
