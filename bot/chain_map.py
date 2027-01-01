"""회사 → 분야 → 상대 → 단계를 근거로 잇는 공용 엔진 — 🤖 휴머노이드(`bot.humanoid`)와 🎂 AI 5단(`bot.ai_stack`)이 같이 쓴다.

한국 공급계약은 이미 받아 둔 DART 공시 아카이브에서 고른다(새 호출 0). 공시에 주제가 적힌 계약만 단계를 올리고, 관련 품목이라고만 적혀 있으면
용도 미상으로 따로 적는다. 해지 공시와 취소 소식은 앞선 근거를 지목해 그 근거의 효력을 없앤다. 목록에 없는 분야는 `new:이름` 후보로 받는다.

단계는 근거가 정한다. 근거마다 원문을 받아 **회사 이름과 주제 언급이 실제로 있는지** 코드가 대조한다.
새 근거는 Claude 구독 한도로 찾는데, 인용한 문장이 원문에 글자 그대로 없으면 버리고, 단계도 문장이 말하는 만큼으로 낮춘다.
매출 성장은 회사 전체 숫자다: 대만 = 월매출, 한국 = DART 분기, 그 밖 = Yahoo 분기.
"""
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import logging
import re
import socket
import sqlite3
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bot.humanoid_catalog import RANK, STAGES, Claim, Co, Topic

log = logging.getLogger("bot.chain_map")
KST = timezone(timedelta(hours=9))
GAP = timedelta(days=1)               # 실행은 매주 월요일(타이머). 이 간격은 하루에 두 번 돌 때 AI·매출을 다시 부르지 않게 한다
RETRY = timedelta(hours=4)            # AI 조사가 실패했을 때 이만큼 지나면 다시 한다
BACKUP_HOUR = 13                      # 이 시각부터는 Claude 가 막혔을 때 Gemini(유료)로 대신한다 — 아침에 막힌 한도는 다섯 시간이면 풀린다
MODELS = ("sonnet",)                  # 사용자 2026-12-24 — 조사·요약은 Sonnet. Opus 는 같은 한도를 훨씬 빨리 쓴다
GEMINI = "gemini-2.5-pro"
KEEP_DAYS = 540                      # 새로 찾은 근거를 두는 기간
OLD_MONTHS = 12                      # 이보다 오래된 근거는 '오래됨' 으로 적는다
# 단계마다 문장에 있어야 할 말 — 없으면 한 단계씩 낮춘다
SAYS = {"sales": re.compile(r"매출|납품|출하|양산 ?공급|연환산|revenue|\bARR\b|run[- ]rate|subscribers|sales|shipped|shipping|shipment|deliver|營收|出貨|营收|出货|売上|出荷", re.I),
        "order": re.compile(r"계약|수주|주문|채택|선정|도입|order|signed|contract|agreement|award|design win|backlog|訂單|订单|合約|定点|受注|採用", re.I),
        "test": re.compile(r"시제품|시범|실증|샘플|표본|시험|협의|협상|인증|검증|prototype|sample|pilot|test|qualif|trial|evaluat|送樣|送样|試作|サンプル", re.I)}

# 취소·축소 소식임을 말하는 표현 — 없으면 앞선 근거를 건드리지 않는다
GONE = {"end": re.compile(r"취소|해지|철회|종료|파기|무산|cancel|terminat|withdr|scrap|取消|終止|解約|撤回", re.I),
        "cut": re.compile(r"축소|감액|지연|연기|미뤄|보류|delay|postpon|scal\w+ back|reduc|cut|push\w* back|延後|延期|縮小|减少", re.I)}
NEW = "new:"                         # 목록에 없는 분야


_SCHEMA = """
CREATE TABLE IF NOT EXISTS claim(id TEXT PRIMARY KEY, js TEXT, quote TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS chk(id TEXT PRIMARY KEY, ok INTEGER, why TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS dart(id TEXT PRIMARY KEY, js TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""

_NUM = """
CREATE TABLE IF NOT EXISTS num(tk TEXT PRIMARY KEY, label TEXT, v REAL, cur TEXT, y REAL, src TEXT, why TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS capex(tk TEXT PRIMARY KEY, js TEXT, at TEXT);
"""


def _meta(con: sqlite3.Connection, k: str, v: str | None = None) -> str:
    if v is not None:
        with con:
            con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))
        return v
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else ""


def cid(c: Claim) -> str:
    return hashlib.sha256(f"{c.tk}|{c.part}|{c.url}{'|' + c.of if c.of else ''}".encode()).hexdigest()[:16]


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


def _agent(url: str) -> str:
    """SEC 는 이름을 밝힌 요청만 받는다(없으면 403) — 다른 화면이 SEC 에 쓰는 이름을 같이 쓴다."""
    h = urlparse(url).hostname or ""
    if h == "sec.gov" or h.endswith(".sec.gov"):
        from bot.edgar_client import _UA
        return _UA
    return "Mozilla/5.0 (compatible; source-checker)"


def fetch(url: str) -> str:
    """원문 글자(태그·스크립트 뺀 것)."""
    import requests
    for _hop in range(5):
        _public(url)
        try:
            r = requests.get(url, headers={"User-Agent": _agent(url), "Accept-Language": "ko,en;q=0.8"}, timeout=25, allow_redirects=False, stream=True)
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


_READ = dict(zip("abcdefghijklmnopqrstuvwxyz", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split(), strict=True))


def same_co(a: str, b: str) -> bool:
    """같은 회사 이름인가 — DART 는 'LS ELECTRIC' 을 '엘에스일렉트릭' 으로 적는다. 영문자를 한글 읽기로 바꿔 견준다."""
    def read(x: str) -> str:
        return "".join(_READ.get(c, c) for c in squash(x).replace("electric", "일렉트릭"))
    x, y = read(a), read(b)
    return bool(x and y) and (x in y or y in x)


def squash(s: str) -> str:
    """띄어쓰기·따옴표·문장부호 차이를 지운 비교용 글."""
    return re.sub(r"[\W_]+", "", s).lower()


def names(co: Co) -> list[str]:
    return [co.name.split("(")[0], *(x for x in co.en.split(";") if x)]


def confirm(text: str, co: Co, about, word: str, quote: str = "") -> str:
    """원문이 이 근거를 받치나. 문제면 사유, 아니면 빈 글."""
    if len(squash(text)) < 200:
        raise Unreadable("본문이 비어 있습니다")
    s = squash(text)
    if not any(squash(n) in s for n in names(co)):
        return "원문에 회사 이름이 없습니다"
    if not about.search(text):
        return f"원문에 {word} 이야기가 없습니다"
    if quote and squash(quote) not in s:
        return "인용한 문장이 원문에 없습니다"
    return ""


def grade(quote: str, stage: str) -> str:
    """단계는 인용문이 말하는 만큼만 — 말이 없으면 낮춘다."""
    for s in ("sales", "order", "test"):
        if RANK[stage] >= RANK[s] and SAYS[s].search(quote):
            return s
    return "plan"


def cg_back(now: datetime, n: int) -> str:
    from bot.consumer_growth import back
    return back(now.strftime("%Y-%m"), n)


def _line(lines: list[str], head: str) -> str:
    return next((x.split(":", 1)[1].strip() for x in lines if x.startswith(head + ":")), "")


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
    if market(tk) in ("US", "TW"):                                # 공시 원본(SEC·대만 거래소). 야후는 분기 손익을 자주 빈칸으로 준다(서버 실측 2026-12-26)
        from bot.longfin import pair
        a, b = pair(tk)
        return a[0][:7], a[2], a[5], pct(a[2], b[2]) if b else None, a[6]
    from bot.abroad_quarters import growth, latest
    a, b = latest(tk)
    return a[0], a[1], a[3], growth(a, b), a[4]


def market(tk: str) -> str:
    return {"KS": "KR", "KQ": "KR", "TW": "TW", "TWO": "TW", "T": "JP", "SS": "CN", "SZ": "CN", "HK": "CN"}.get(tk.rpartition(".")[2], "EU") if "." in tk else "US"


_BOARD: dict = {}


def _trade():
    """부품 품목의 각국 수입·한국 수출(소비 트렌드가 받아 둔 것). 없으면 None."""
    from bot import consumer_trends as ct
    try:
        if not ct.db_path().exists():
            raise FileNotFoundError
        k = (str(ct.db_path()), ct.db_path().stat().st_mtime_ns)
        b = _BOARD.get(k)
        if b is None:                                            # 여섯 화면이 같은 자료를 읽는다
            con = ct.connect()
            try:
                b = ct.Board(con)
            finally:
                con.close()
            _BOARD.clear()
            _BOARD[k] = b

        def tr(hs):
            m = b.measure(hs)
            return {"g": m["g"], "kg": m["kg"], "end": b.end, "v": m["v"], "n": len(b.cs)} if m else None
    except (OSError, sqlite3.Error) as exc:
        log.info("chain_map: 각국 수입 자료 없음(%s)", type(exc).__name__)
        tr = None
    try:
        rows = ct.korea()

        def ex(hs):
            return ct.korea_of(rows, hs)
    except (sqlite3.Error, ImportError) as exc:
        log.warning("chain_map: 한국 수출을 못 읽었습니다(%s)", exc)
        ex = None
    return tr, ex


def dart_url(i: str) -> str:
    return f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={i}"


UNREAD = "답을 읽지 못함"
_FIELD = re.compile(r'"(\w+)"\s*:\s*"(.*?)"\s*(?=,\s*"\w+"\s*:|,?\s*\})', re.S)


def rows_of(text: str) -> list | None:
    """AI 답에서 JSON 배열. 앞뒤에 설명·인용 번호([1])·출처 링크가 붙어도, 한 건이 깨져도(원문 문장 속 따옴표 등) 나머지는 읽는다. 하나도 못 읽으면 None."""
    text, dec = text or "", json.JSONDecoder(strict=False)       # strict=False — 문장 속 줄바꿈을 받는다
    best = None
    for m in re.finditer(r"\[", text):
        try:
            xs = dec.raw_decode(text, m.start())[0]
        except ValueError:
            continue
        if xs and all(isinstance(x, dict) for x in xs) and len(xs) > len(best or []):
            best = xs
    if best:
        return best
    if "{" not in text:
        return [] if re.search(r"\[\s*\]", text) else None        # 찾은 것이 없다는 답
    out, at = [], 0
    while (at := text.find("{", at)) >= 0:                       # 배열째로는 못 읽는다 — 한 건씩
        try:
            x, at = dec.raw_decode(text, at)
        except ValueError:
            end = text.find("{", at + 1)
            end = len(text) if end < 0 else end
            x, at = {k: v.replace('\\"', '"').replace("\\n", " ") for k, v in _FIELD.findall(text[at:end])}, end
        if isinstance(x, dict) and x:
            out.append(x)
    return out or None


def ask_ai(prompt: str, *, system: str, label: str, backup: bool) -> tuple[str, str, str]:
    """(글, 실패 사유, 쓴 AI). Claude 구독 먼저. `backup` 이면 막혔거나 답이 깨졌을 때 Gemini(유료, 웹 검색)로 한 번 더."""
    from bot import claude_sub
    text, why = "", "Claude 구독 연결이 없음"
    if claude_sub.ready():
        from bot.brief_ai import WAIT_SEC, _turn
        try:
            with _turn(WAIT_SEC) as mine:                        # Claude 프로세스는 서버에서 한 번에 하나
                text, why, _m = claude_sub.ask(prompt, system=system, timeout=900, search=True, models=MODELS, label=label) if mine else ("", "다른 작업이 Claude 를 쓰는 중", "")
                if text and rows_of(text) is None:                   # 조사는 했는데 형식이 아니다 — 다시 검색하지 않고 형식만 고쳐 받는다
                    log.warning("%s: 답이 JSON 이 아님 — %s", label, re.sub(r"\s+", " ", text)[:300])
                    text, why, _m = claude_sub.ask("아래 조사 답을 정해진 형식의 JSON 배열로만 옮기십시오. 답에 없는 것은 더하지 말고, 문장과 주소는 글자 그대로 두십시오. 확인된 소식이 없다는 답이면 [] 만 쓰십시오.\n\n"
                                                   + prompt[prompt.rfind("형식:"):] + "\n\n=== 조사 답 ===\n" + text[:20000], system="요청한 JSON 만 출력합니다.", timeout=300, models=MODELS, label=label)
        except Exception as exc:                                 # noqa: BLE001 — Claude 쪽 문제로 백업까지 막히면 안 된다
            why = f"{type(exc).__name__}: {exc}"
        if rows_of(text) is not None:
            return text, "", "Claude"
        why = why or UNREAD
        log.warning("%s: Claude 실패 — %s", label, why)
    if not backup:
        return "", why, ""
    from bot.expert_view import call_ai
    text, miss = call_ai(system + "\n\n" + prompt, model=GEMINI, search=True, thinking=4096, retries=(20,), subsystem="chain_scan")
    if rows_of(text) is not None:
        return text, "", "Gemini"
    return "", f"Claude: {why[:60]} / Gemini: {(miss or UNREAD)[:80]}", ""


def landing(url: str) -> str:
    """Gemini 검색이 적어 준 임시 주소(한 달쯤 뒤 끊긴다)를 진짜 주소로."""
    if urlparse(url).hostname != "vertexaisearch.cloud.google.com":
        return url
    import requests
    _public(url)
    try:
        r = requests.get(url, timeout=15, allow_redirects=False, stream=True)
        to = urljoin(url, r.headers.get("location") or "")
        r.close()
    except requests.RequestException as exc:
        raise Unreadable(type(exc).__name__) from None
    if not to or urlparse(to).hostname == urlparse(url).hostname:
        raise Unreadable("임시 주소가 어디로 가는지 알 수 없습니다")
    return to


def digest_all(chains: dict[str, "Chain"], head: str, done: str, limit: int = 4) -> tuple[str, str]:
    """여러 주제의 새 근거를 한 통으로. (글, 주제별로 어디까지 알렸나)."""
    try:
        was = json.loads(done) if done else {}
    except ValueError:
        was = {}
    marks, out = {}, []
    for k, c in chains.items():
        con = c.connect()
        try:
            text, marks[k] = c.digest(con, was.get(k, ""), limit=limit)
        finally:
            con.close()
        if text:
            out.append(text)
    body = ""
    for t in out:                                                # 텔레그램 한 통(4096자)을 넘기지 않는다
        if len(head + body + t) > 3900:
            body += "<i>나머지는 화면에 있습니다.</i>"
            break
        body += t + "\n\n"
    return (head + body.rstrip() if out else ""), json.dumps(marks)


def lost_numbers(claim: str, page: str) -> list[str]:
    """근거에 적은 숫자 가운데 한국어 원문에 없는 것 — 외국어 원문은 단위가 달라(293억 ↔ 29.3 billion) 재지 않는다."""
    if len(re.findall(r"[가-힣]", page)) < 200:
        return []
    have = set(re.findall(r"\d+(?:\.\d+)?", page.replace(",", "")))
    return [n for n in dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", claim.replace(",", ""))) if len(n) > 1 and n not in have]


class Chain:
    """주제 하나. 목록(`T`)만 바꿔 끼우면 수집·대조·취소·화면 자료가 같은 규칙으로 나온다."""

    def __init__(self, t: Topic):
        self.T, self.PARTS, self.COS, self.CLAIMS = t, t.parts, t.cos, t.claims
        self.BY_PART, self.BY_TK = {p.key: p for p in t.parts}, {c.tk: c for c in t.cos}
        self.ABOUT, self.CORE, self.DART_STRONG, self.DART_WEAK, self.KIND = t.about, t.core, t.strong, t.weak, t.kinds
        self.SYSTEM = f"당신은 {t.short} 산업 조사원입니다. 웹 검색으로 원문을 확인한 것만 적습니다. 추측·증권사 목표가·종목 추천은 적지 않습니다. 요청한 JSON 만 출력합니다."

    LABELS = STAGES                       # 단계의 화면 이름과
    STEPS = "sales=매출이 이미 난다, order=계약·주문, test=시제품·표본·협의, plan=개발·계획"
    grade = staticmethod(grade)           # 인용문으로 단계를 정하는 규칙 — 주제에 따라 갈아 끼운다(`bot.agents`)

    def stage(self, k: str) -> str:
        return self.T.weak_word if k == "rb" else self.LABELS[k]

    def num_path(self) -> Path:
        """회사 매출은 여러 화면이 같이 쓴다 — 같은 회사를 두 번 받지 않는다."""
        return Path.home() / ".tradingagents" / "ai_stack" / "num.db"

    def num_connect(self) -> sqlite3.Connection:
        p = self.num_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(p, timeout=30)
        con.executescript(_NUM)
        return con

    def db_path(self) -> Path:
        return Path.home() / ".tradingagents" / self.T.db

    def connect(self, path: Path | None = None) -> sqlite3.Connection:
        p = path or self.db_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(p, timeout=30)
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(_SCHEMA)
        return con

    def verify(self, con: sqlite3.Connection, *, now: datetime, get=fetch, until: float) -> int:
        """아직 대조하지 않았거나 못 읽은 근거를 원문과 맞춰 본다."""
        n = 0
        done = {i: (ok, at) for i, ok, at in con.execute("SELECT id, ok, at FROM chk")}
        pages: dict[str, str | Unreadable] = {}
        for c in self.CLAIMS:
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
                why = confirm(p, self.BY_TK[c.tk], self.ABOUT, self.T.about_word)
                ok = 0 if why else 1
                if ok and (ns := lost_numbers(c.text, p)):           # 화면에서 빼지는 않는다 — 점검이 사람에게 보인다
                    why = "원문에 없는 숫자: " + ", ".join(ns[:5])
            except Unreadable as exc:
                ok, why = 2, str(exc)                                # 2 = 못 읽음
            with con:
                con.execute("INSERT OR REPLACE INTO chk VALUES(?,?,?,?)", (i, ok, why, now.isoformat(timespec="minutes")))
            n += 1
        return n

    def scan_prompt(self, known: list[Claim], today: str) -> str:
        cos = ", ".join(f"{c.name}={c.tk}" for c in self.COS)
        old = "\n".join(f"- [{cid(c)}] {c.tk} · {c.part.removeprefix(NEW)} · {c.who} · {self.LABELS[c.stage]} · {c.ym}" for c in known if not c.of)
        from bot.ideas import fields
        no = {k.removeprefix(NEW) for k in fields(self.T.key)[1]}
        new = sorted({c.part.removeprefix(NEW) for c in known if c.part.startswith(NEW)} - no)
        return (f"오늘은 {today} 입니다. 최근 45일 안에 나온, 상장사의 {self.T.what} 소식을 찾으십시오. 한국과 미국 상장사를 먼저, 그다음 대만·일본·중국·유럽.\n"
                f"회사 공시·실적 발표·보도자료를 먼저 보고, 없으면 주요 언론. 주식 추천 글·블로그·커뮤니티는 쓰지 마십시오. {self.T.skip}\n"
                f"**아래 목록의 계약·계획이 취소·해지·축소·지연됐는지**도 꼭 확인하십시오.\n이미 아는 것(달라진 것이 있을 때만 다시):\n{old}\n티커 목록(여기 없는 회사는 야후 티커로): {cos}\n"
                f"{self.T.unit}(part): {', '.join(p.key + '=' + p.name for p in self.PARTS)}\n단계: {self.STEPS}, end=취소·해지, cut=축소·지연(뒤의 둘은 of 에 위 목록의 [번호] 필수)\n"
                f"{self.T.unit}에 도저히 안 맞는 분야면 part 를 \"new\" 로 하고 newpart 에 짧은 한국어 이름, newwhy 에 무엇이고 왜 필요한지 한 문장. {'필요 없다고 정한 분야(다시 내지 마십시오): ' + ', '.join(sorted(no)) + '. ' if no else ''}이미 있는 새 분야: {', '.join(new) or '없음'}(같은 것이면 같은 이름)\n"
                "최대 10건. 확인된 것이 없으면 빈 배열.\n"
                '형식: [{"tk":"야후 티커","name":"회사 이름","en":"원문에 적힌 회사 이름","part":"위 목록의 key","who":"고객·상대(비공개면 비공개)","stage":"단계","ym":"원문이 나온 달 2026-12",'
                '"text":"무슨 일인지 한국어 1~2문장, 숫자 포함","quote":"그 사실을 말하는 원문 문장 그대로 한 문장(번역 금지)","url":"https://원문","of":"","newpart":"","newwhy":""}]')

    def new_part(self, name: str) -> str:
        """새 분야 이름 → 칸 이름. 이미 있는 칸의 다른 이름이면 `ValueError`."""
        name = re.sub(r"\s+", " ", re.sub(r"[^\w가-힣·()/ -]", "", name)).strip()
        if not 2 <= len(name) <= 24 or not re.search(r"[가-힣]", name):
            raise ValueError("새 분야 이름")
        if any(squash(name) in squash(p.name) for p in self.PARTS):
            raise ValueError("이미 있는 칸")
        return NEW + name

    def accept(self, x: dict, *, get, now: datetime, known: dict[str, Claim] | None = None) -> tuple[Claim, str, Co]:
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
            f["part"] = self.new_part(f["newpart"])
            if len(f["newwhy"]) < 10:
                raise ValueError("새 분야 설명 없음")
        if not re.fullmatch(r"[A-Z0-9&-]{1,10}(?:\.[A-Z]{1,3})?", f["tk"]) or f["part"] not in self.BY_PART and not f["part"].startswith(NEW) or f["stage"] not in SAYS and f["stage"] not in GONE and f["stage"] != "plan":
            raise ValueError("형식")
        if not re.fullmatch(r"20\d\d-(?:0[1-9]|1[0-2])", f["ym"]) or not cg_back(now, 4) <= f["ym"] <= now.strftime("%Y-%m"):
            raise ValueError("최근 소식이 아님")
        if len(squash(f["quote"])) < 15 or not f["text"]:
            raise ValueError("인용문 없음")
        co = self.BY_TK.get(f["tk"]) or Co(f["tk"], f["name"][:24], f["en"].replace(";", " ").replace("|", " ")[:60], (f["part"],), "")
        try:
            f["url"] = landing(f["url"])
            t = get(f["url"])
            why = confirm(t, co, self.ABOUT, self.T.about_word, f["quote"])
        except Unreadable as exc:
            raise ValueError(f"원문을 못 읽음({exc})") from None
        if why:
            raise ValueError(why)
        if not self.CORE.search(f["quote"] + " " + f["text"]) or not self.CORE.search(t):
            raise ValueError(f"{self.T.short} 소식이 아님")
        return Claim(f["tk"], f["part"], f["who"][:40] or "비공개", f["stage"] if old else self.grade(f["quote"], f["stage"]), f["ym"], f["text"][:220], f["url"], cid(old) if old else ""), f["quote"][:300], co

    def scan(self, con: sqlite3.Connection, *, now: datetime, ask=None, get=fetch) -> str:
        """실행마다 한 번. 아침에는 구독 한도만, 오후 1시부터는 막히면 Gemini 가 대신한다."""
        last = _meta(con, "scan_at")
        if last and now - datetime.fromisoformat(last) < GAP and UNREAD not in _meta(con, "scan"):     # 답을 못 읽은 것은 기다려도 안 풀린다 — 다음 실행이 바로 다시
            return ""
        _meta(con, "scan_at", now.isoformat())
        known = {cid(c): c for c, _q, _a, _c in self.claims(con)}
        backup = now.hour >= BACKUP_HOUR
        text, why, by = (ask or ask_ai)(self.scan_prompt(list(known.values()), now.strftime("%Y-%m-%d")), system=self.SYSTEM, label=self.T.key + "_scan", backup=backup)
        xs = rows_of(text)
        if xs is None:
            _meta(con, "scan_at", (now - GAP + RETRY).isoformat())     # 한도가 찼거나 답이 깨졌다 — 오후 실행이 다시 한다
            return _meta(con, "scan", f"{now:%m-%d} 새 근거를 찾지 못했습니다({(why or '답을 읽지 못함')[:140]})" + ("" if backup else " · 다음 자동 실행에서 다시 찾습니다"))
        got, drop = 0, []
        for x in xs[:12]:
            try:
                c, q, co = self.accept(x if isinstance(x, dict) else {}, get=get, now=now, known=known)
            except ValueError as exc:
                drop.append(str(exc))
                log.info("chain_map: 버림 — %s · %s", str(x)[:120], exc)
                continue
            i = cid(c)
            if any(cid(k) == i for k in self.CLAIMS) or con.execute("SELECT 1 FROM claim WHERE id=?", (i,)).fetchone():
                continue
            with con:
                con.execute("INSERT INTO claim VALUES(?,?,?,?)", (i, json.dumps({"c": list(c), "co": [co.tk, co.name, co.en, list(co.parts), co.what], "pw": str(x.get("newwhy") or "").strip()[:160] if c.part.startswith(NEW) else ""}, ensure_ascii=False), q, now.isoformat(timespec="minutes")))
            got += 1
        _meta(con, "scan_drop", json.dumps(Counter(drop).most_common(), ensure_ascii=False))
        with con:
            con.execute("DELETE FROM claim WHERE at<?", ((now - timedelta(days=KEEP_DAYS)).isoformat(),))
        return _meta(con, "scan", f"{now:%m-%d} 조사{'(Gemini 가 대신)' if by == 'Gemini' else ''} · 새 근거 {got}건" + (f" · 원문 대조에서 {len(drop)}건 버림" if drop else ""))

    def claims(self, con: sqlite3.Connection) -> list[tuple[Claim, str, str, Co]]:
        """(근거, 인용문, 더한 날, 회사) — 첫 목록은 인용문·날짜가 비어 있다."""
        out = [(c, "", "", self.BY_TK[c.tk]) for c in self.CLAIMS]
        for js, q, at in con.execute("SELECT js, quote, at FROM claim ORDER BY at"):
            d = json.loads(js)
            co = d["co"]
            out.append((Claim(*d["c"]), q, at, self.BY_TK.get(co[0]) or Co(co[0], co[1], co[2], tuple(co[3]), co[4])))
        return out

    def contract(self, it: dict) -> dict | None:
        """공시 하나 → 이 주제의 공급계약이면 정리한 것, 아니면 None."""
        rn, code = str(it.get("report_nm") or ""), str(it.get("stock_code") or "").strip()
        if not re.search(r"공급계약|단일판매", rn) or "유동성" in rn or not code or not it.get("rcept_no"):
            return None
        lines = [str(x) for x in it.get("detail") or []]
        body = " ".join([rn, *lines])
        co = next((c for c in self.COS if c.tk.split(".")[0] == code and c.tk.endswith((".KS", ".KQ"))), None)
        hum = bool(self.DART_STRONG.search(body))
        if not hum and not (co and self.DART_WEAK.search(body)):
            return None
        name, who = _line(lines, "계약"), _line(lines, "계약상대")
        gone = "해지" in rn or "취소" in rn
        part = next((k for k, p in self.KIND if re.search(p, name, re.I) and (not co or k in co.parts)), co.parts[0] if co else "")
        if not part:
            part = next((k for k, p in self.KIND if re.search(p, body, re.I)), self.PARTS[0].key)
        d = re.sub(r"\D", "", str(it.get("date") or it.get("rcept_dt") or it["rcept_no"]))[:8]
        fix = _line(lines, next((x.split(":")[0] for x in lines if x.startswith("정정")), "정정"))
        down = re.search(r"계약금액[^·]*\((-\d+)%\)", fix)
        if gone:
            text = f"공급계약 해지 공시{f' — {name}' if name else ''}. "
        else:
            text = f"공급계약 공시{f' — {name}' if name else ''}. " + " ".join(f"{k} {v}." for k, v in (("금액", _line(lines, "계약금액")), ("기간", _line(lines, "기간")), ("정정", fix if "금액 무변" not in fix else "")) if v)
        if not hum:
            text += f" {self.T.short}용인지는 공시에 없습니다."
        return {"id": str(it["rcept_no"]), "code": code, "tk": co.tk if co else "", "name": co.name if co else str(it.get("corp_name") or code), "part": part, "who": who or "비공개", "kind": "end" if gone else "order" if hum else "rb",
                "d": d, "text": text.strip()[:300], "key": squash(name), "down": bool(down and int(down[1]) <= -10)}

    def pull_dart(self, con: sqlite3.Connection, *, now: datetime, items=None) -> int:
        """받아 둔 공시에서 이 주제의 공급계약을 고른다. 나중에 상세가 채워진 공시도 다음 번에 잡힌다."""
        if items is None:
            from bot.dart_feed import load_all_archives
            first = not _meta(con, "dart_at")
            items = [x for v in load_all_archives(400 if first else 30).values() for x in v]
        n, quiet = 0, (now - timedelta(days=7)).strftime("%Y%m%d")
        have = {i for (i,) in con.execute("SELECT id FROM dart")}
        for it in items:
            r = self.contract(it)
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

    def contracts(self, con: sqlite3.Connection) -> list[dict]:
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

    def taiwan(self) -> dict[str, tuple[str, float, float | None]]:
        """대만 회사 — 최근 석 달 월매출의 전년비(이미 받아 둔 자료)."""
        from bot import tw_revenue as tr
        p = tr.db_path()
        if not p.exists():
            return {}
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
        out = {}
        try:
            for c in self.COS:
                if not c.tk.endswith((".TW", ".TWO")):
                    continue
                s = dict(con.execute("SELECT ym, v FROM rev WHERE code=?", (c.tk.split(".")[0],)))
                e = max(s, default="")
                ms, ps = [tr.add_months(e, -i) for i in range(3)] if e else [], [tr.add_months(e, -i) for i in range(12, 15)] if e else []
                if ms and all(m in s for m in ms):
                    a = sum(s[m] for m in ms)
                    out[c.tk] = (e, a * 1000.0, tr.pct(a, sum(s[m] for m in ps)) if all(m in s for m in ps) else None)
        finally:
            con.close()
        return out

    def pull_numbers(self, con: sqlite3.Connection, own: sqlite3.Connection, *, now: datetime, get=revenue, until: float, gap: timedelta = GAP) -> int:
        # 전년비가 빈 회사는 하루 만에 다시 묻는다 — 자료를 받는 길을 고쳐도 엿새 동안 빈칸이 남지 않게
        lo, soon, n = (now - gap).isoformat(), (now - min(gap, timedelta(hours=20))).isoformat(), 0
        have = {t for t, a, y in con.execute("SELECT tk, at, y FROM num") if a > (soon if y is None else lo)}
        want = [*self.BY_TK, *(c.tk for _c, _q, _a, c in self.claims(own)), *(x["tk"] for x in self.contracts(own))]      # 공급계약 공시로 들어온 회사도 화면에 나온다
        for co in dict.fromkeys(want):
            if co.endswith((".TW", ".TWO")) and co in self.BY_TK or co in have:
                continue
            if time.time() > until:
                break
            try:
                row = (*get(co), "")
            except Exception as exc:                                 # noqa: BLE001 — 한 회사가 나머지를 막지 않게
                log.info("chain_map: %s 매출 못 받음 — %s", co, exc)
                old = con.execute("SELECT label, v, cur, y, src FROM num WHERE tk=?", (co,)).fetchone()
                row = (*(old or ("", None, "", None, "")), f"{type(exc).__name__}: {str(exc)[:60]}")
            with con:
                con.execute("INSERT OR REPLACE INTO num VALUES(?,?,?,?,?,?,?,?)", (co, *row, now.isoformat(timespec="minutes")))
            n += 1
        return n

    def fill_numbers(self, *, now: datetime, num=None, until: float) -> int:
        """조사하는 날이 아니어도 매출이 비었거나 낡은 회사를 채운다(AI 0)."""
        con, nc = self.connect(), self.num_connect()
        try:
            return self.pull_numbers(nc, con, now=now, get=num or revenue, until=until, gap=timedelta(days=6))
        finally:
            nc.close()
            con.close()

    def sync(self, *, out=print, now: datetime | None = None, get=fetch, num=revenue, ask=None, items=None, budget_sec: float = 1500) -> None:
        now, t0, con = now or datetime.now(KST), time.time(), self.connect()
        try:
            v = self.verify(con, now=now, get=get, until=t0 + budget_sec * .3)
            try:
                d = self.pull_dart(con, now=now, items=items)
            except Exception as exc:                                 # noqa: BLE001 — 공시 쪽이 막혀도 나머지는 한다
                log.exception("chain_map: 공시 읽기 실패")
                d = f"실패({type(exc).__name__})"
            s = self.scan(con, now=now, ask=ask, get=get)
            nc = self.num_connect()
            try:
                n = self.pull_numbers(nc, con, now=now, get=num, until=t0 + budget_sec)
            finally:
                nc.close()
            _meta(con, "at", now.isoformat(timespec="minutes"))
            out(" · ".join(x for x in (f"원문 {v}건 대조", f"새 공급계약 공시 {d}{'' if isinstance(d, str) else '건'}", s, f"회사 매출 {n}곳", f"{time.time() - t0:.0f}초") if x))
        finally:
            con.close()

    def payload(self, now: datetime | None = None) -> dict:
        now, con = now or datetime.now(KST), self.connect()
        try:
            chk = {i: (ok, w) for i, ok, w in con.execute("SELECT id, ok, why FROM chk")}
            nc = self.num_connect()
            try:
                nums = {r[0]: r[1:] for r in nc.execute("SELECT tk, label, v, cur, y, src FROM num WHERE v IS NOT NULL")}
            finally:
                nc.close()
            try:
                tw = self.taiwan()
            except (sqlite3.Error, ImportError) as exc:
                log.warning("chain_map: 대만 월매출을 못 읽었습니다(%s)", exc)
                tw = {}
            nums |= {k: (e, v, "TWD", y, "월매출") for k, (e, v, y) in tw.items()}
            old = cg_back(now, OLD_MONTHS)
            cos: dict[str, dict] = {}
            for c in self.COS:
                cos[c.tk] = {"t": c.tk, "n": c.name, "m": market(c.tk), "p": list(c.parts), "w": c.what, "c": []}
            from bot import ideas
            fx, (yes, no) = ideas.fixes(), ideas.fields(self.T.key)       # 사람이 화면에서 바꾸고 넣고 뺀 것
            cs = [x for x in self.claims(con) if x[0].part not in no]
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
            for x in self.contracts(con):
                r = cos.setdefault(x["tk"], {"t": x["tk"], "n": x["name"], "m": "KR", "p": [], "w": f"{self.T.short} 공급계약을 공시한 회사", "c": []})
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
            for p in self.PARTS:
                ps.append({"k": p.key, "n": p.name, "x": p.x, "y": p.y, "w": ideas.fix(fx, self.T.key, f"{p.key}.w", p.what), "t": ideas.fix(fx, self.T.key, f"{p.key}.t", p.watch), "tr": tr(p.hs) if p.hs and tr else None, "kx": ex(p.hs) if p.hs and ex else None})
            why = {json.loads(js)["c"][1]: json.loads(js).get("pw", "") for (js,) in con.execute("SELECT js FROM claim ORDER BY at DESC")}
            new = [{"k": k, "n": k.removeprefix(NEW), "w": why.get(k, ""), "t": f"아직 이 화면의 {len(self.PARTS)}개 {self.T.unit}에 넣지 않은 새 분야입니다. 여러 회사가 겹쳐 나오는지 볼 것."} for k in dict.fromkeys(p for r in cos.values() for p in r["p"] if p.startswith(NEW))]
            ps += [{"k": x["k"], "n": x["n"], "x": 0, "y": 0, "w": x["w"], "t": "조사에서 찾아 화면에서 넣은 분야입니다. 매출로 이어지는 회사가 늘어나는지 볼 것.", "tr": None, "kx": None} for x in new if x["k"] in yes]
            new = [x for x in new if x["k"] not in yes]
            return {"parts": ps, "new": new, "cos": sorted(cos.values(), key=lambda r: (-RANK[r["s"]], "KR US TW JP CN EU".split().index(r["m"]), r["n"])), "scan": _meta(con, "scan"), "at": _meta(con, "at"), "bad": sum(ok == 0 for ok, _w in chk.values())}
        finally:
            con.close()

    def digest(self, con: sqlite3.Connection, done: str, limit: int = 8) -> tuple[str, str]:
        """새로 더한 근거 요약(텔레그램). (글, 어디까지 알렸나)."""
        xs = [(c, at, co) for c, _q, at, co in self.claims(con) if at]
        xs += [(Claim(x["tk"], x["part"], x["who"], x["kind"], x["d"], x["text"], dart_url(x["id"])), x["at"], Co(x["tk"], x["name"], "", (), "")) for x in self.contracts(con) if x["at"] and not (self.T.quiet_weak and x["kind"] == "rb")]
        new = max((at for _c, at, _co in xs), default="0")
        if not done:
            return "", new
        xs = sorted((x for x in xs if x[1] > done), key=lambda x: ("KR US".find(market(x[0].tk)) < 0, -RANK[x[0].stage]))
        if not xs:
            return "", max(done, new)
        e = html.escape
        return f"{self.T.emoji} <b>{self.T.title} 새 소식</b>\n" + "\n".join(f"• <b>{e(co.name)}</b> [{self.stage(c.stage)}] {e(c.text)} <a href=\"{e(c.url)}\">원문</a>" for c, _a, co in xs[:limit]) + (f"\n… 그 밖에 {len(xs) - limit}건" if len(xs) > limit else ""), new

    def wrong_names(self) -> list[str]:
        """코드가 가리키는 회사와 목록의 이름이 다른 한국 종목(DART 회사 목록과 대조). 목록을 못 읽으면 빈 목록."""
        from bot.dart_client import get_dart
        dart, bad = get_dart(), []
        for c in self.COS:
            if c.tk.endswith((".KS", ".KQ")):
                real = dart.stock_code_to_name(c.tk[:6]) if dart else None
                if real and not any(same_co(n, real) for n in names(c)):
                    bad.append(f"{c.tk} 목록 {c.name} ↔ DART {real}")
        return bad

    def check(self, out=print) -> int:
        if not self.db_path().exists():
            out("❓ 아직 한 번도 받지 않았습니다")
            return 2
        d, con = self.payload(), self.connect()
        try:
            chk = con.execute("SELECT id, ok, why FROM chk").fetchall()
            nc = self.num_connect()
            err = [r for r in nc.execute("SELECT tk, why FROM num WHERE why<>''") if r[0] in self.BY_TK]
            nc.close()
            extra = con.execute("SELECT COUNT(*) FROM claim").fetchone()[0]
            ds, dat, drop = self.contracts(con), _meta(con, "dart_at"), json.loads(_meta(con, "scan_drop") or "[]")
        finally:
            con.close()
        by = {cid(c): c for c in self.CLAIMS}
        ok, bad, un = ([(i, w) for i, o, w in chk if o == k and i in by] for k in (1, 0, 2))
        out(f"마지막 확인 {d['at'] or '없음'} · {d['scan'] or '새 근거 조사는 아직'}")
        for w, n in drop:
            out(f"   버린 까닭 {n}건 — {w}")
        out(f"{'✅' if ok and not bad else '❌' if bad else '❓'} 첫 목록 근거 {len(self.CLAIMS)}건 — 원문과 맞음 {len(ok)} · 어긋남 {len(bad)} · 못 읽음 {len(un)} · 아직 {len(self.CLAIMS) - len(chk)} / 그 뒤 더한 근거 {extra}건")
        for i, w in bad + un:
            out(f"   {'❌' if (i, w) in bad else '⚠️'} {self.BY_TK[by[i].tk].name} — {w} · {by[i].url}")
        for i, w in ok:
            if w:
                out(f"   ⚠️ 숫자 확인 필요 — {self.BY_TK[by[i].tk].name} · {w} · {by[i].url}")
        for w in self.wrong_names():
            out(f"   ⚠️ 이름이 달라 종목코드 확인 필요(영문·한글 표기 차이면 정상) — {w}")
        n = {k: sum(x["kind"] == k for x in ds) for k in ("order", "rb", "end")}
        out(f"{'✅' if dat else '❌'} DART 공급계약 — 마지막 확인 {dat or '없음'} · {self.T.short} {n['order']} · 용도 미상 {n['rb']} · 해지 {n['end']}")
        for x in ds[:8]:
            out(f"   {x['d']} {x['name']} [{self.stage(x['kind'])}] {x['text'][:90]}")
        out(f"ℹ️ 새 분야 후보 {', '.join(x['n'] for x in d['new']) or '없음'}")
        have = [r for r in d["cos"] if r["num"] and r["num"][3] is not None]
        out(f"{'✅' if len(have) >= len(d['cos']) * .7 else '❌'} 회사 매출 전년비 {len(have)}/{len(d['cos'])}곳")
        for t, w in err[:15]:
            out(f"   ⚠️ {t} — {w}")
        out(f"ℹ️ 부품 교역 {sum(p['tr'] is not None for p in d['parts'])}/{sum(bool(p.hs) for p in self.PARTS)}{self.T.unit} · 한국 수출 {sum(p['kx'] is not None for p in d['parts'])}{self.T.unit}")
        return 1 if bad or len(have) < len(d["cos"]) * .7 else 0
