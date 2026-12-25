"""말로 적는 조건 감시 — `/watch SK하이닉스 영업이익률 70% 아래` · `D램 수출 증가율 100% 아래` · `서버 조립 월매출 2개월 연속 감소`.

`bot.watchlist` 는 영문 기호 조건(rsi<30)만 알았다. 여기는 한국어 한 문장을 조건으로 바꾸고, 이미 모아 둔 자료(한국 수출·대만 월매출·
분기 실적·매크로 카드·시세)에서 지금 값을 읽는다. AI 를 쓰지 않는다 — 못 알아들으면 지어내지 않고 무엇이 모자란지 답한다.
저장·검사·발송은 `bot.watchlist` 가 한다(같은 파일, 같은 타이머).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import datetime, timedelta, timezone

log = logging.getLogger("bot.watch_data")
KST = timezone(timedelta(hours=9))

MACRO = {"환율": "usdkrw", "원달러": "usdkrw", "원/달러": "usdkrw", "달러환율": "usdkrw", "달러인덱스": "dxy", "미국2년": "us_2y", "미국10년": "us_10y",
         "미국채10년": "us_10y", "미국채2년": "us_2y", "장단기금리차": "us_10y2y", "하이일드": "us_hy", "국고채10년": "kr_10y", "국고채3년": "kr_3y",
         "기준금리": "kr_rate", "나스닥": "nasdaq", "s&p500": "sp500", "sp500": "sp500", "vix": "vix", "빅스": "vix", "sox": "sox",
         "필라델피아반도체": "sox", "wti": "wti", "유가": "wti", "브렌트": "brent", "브렌트유": "brent", "천연가스": "natgas", "금": "gold", "금값": "gold",
         "은": "silver", "구리": "copper", "팔라듐": "palladium", "니켈": "nickel", "비트코인": "btc", "이더리움": "eth", "솔라나": "sol"}
METRICS = {"주가": "price", "가격": "price", "현재가": "price", "영업이익률": "opm", "예상per": "fper", "선행per": "fper", "per": "per", "월매출": "tw", "매출": "tw", "수출": "ex"}
UNIT = {"price": "", "opm": "%", "per": "배", "fper": "배", "tw": "%", "ex": "%", "macro": ""}
NAME = {"price": "주가", "opm": "영업이익률", "per": "PER", "fper": "예상 PER", "tw": "월매출 전년비", "ex": "수출 전년비", "macro": ""}
EXAMPLES = ("SK하이닉스 영업이익률 70% 아래", "D램 수출 증가율 100% 아래", "서버·PC 조립 월매출 2개월 연속 감소", "TSMC 월매출 증가율 20% 아래",
            "삼성전자 주가 100000 위", "환율 1500 위")
OPM_HOURS = 12                       # 분기 실적은 이만큼 다시 묻지 않는다

_DOWN, _UP = r"아래|이하|미만|밑|하회|내려|떨어|<", r"위|이상|초과|넘|상회|올라|돌파|>"
_M = r"예상\s*PER|선행\s*PER|영업이익률|월매출|현재가|주가|가격|매출|수출|PER"
_J = r"(?:\s*(?:이|가|은|는|을|를))?"
_STREAK = re.compile(rf"^(?P<s>.+?)\s*(?P<m>월매출|매출|수출){_J}\s*(?P<n>\d+)\s*(?:개월|달)\s*(?:연속|째)\s*(?P<d>감소|줄|늘|증가)", re.I)
_LEVEL = re.compile(rf"^(?P<s>.+?)\s*(?:(?P<m>{_M}){_J})?(?:\s*(?:전년비|전년\s*대비|증가율|성장률|증감률){_J})?\s*(?P<v>[-−+]?\s*[$₩]?\s*\d[\d,]*(?:\.\d+)?)\s*"
                    rf"(?P<k>만|억)?\s*(?P<u>%|퍼센트|배|원|달러|엔|x)?\s*(?:보다|선|을|를)?\s*(?P<o>{_DOWN}|{_UP})", re.I)


class Unknown(ValueError):
    """못 알아들은 조건 — 메시지를 그대로 사용자에게 보인다."""


class NoValue(RuntimeError):
    """지금 값을 못 읽었다(조건이 틀린 것이 아니다)."""


def _key(s: str) -> str:
    return re.sub(r"[\s·,/()\-]", "", s).lower()


def _one(cands: dict[str, str], q: str, what: str) -> tuple[str, str]:
    """{키: 이름} 에서 하나 — 이름이 같은 것, 없으면 들어 있는 것이 하나뿐일 때만. 여럿이면 이름을 대며 되묻는다."""
    k = _key(q)

    def full(n: str) -> set[str]:
        """'폭스콘(훙하이)' 는 폭스콘으로도 훙하이로도 부른다 — '폭스콘테크' 와 겹치지 않게 통째로 같은 이름으로 본다."""
        return {_key(n), *(_key(x) for x in re.split(r"[()]", n) if _key(x))}
    same = [c for c, n in cands.items() if k in full(n) or c.lower() == k]
    words = [_key(x) for x in q.split() if _key(x)]
    hit = same or [c for c, n in cands.items() if len(k) >= 2 and (k in _key(n) or (len(words) > 1 and all(x in _key(n) for x in words)))]
    if len(hit) == 1:
        return hit[0], cands[hit[0]]
    if not hit:
        raise Unknown(f"'{q}' 을(를) {what}에서 못 찾았습니다.")
    raise Unknown(f"'{q}' 에 맞는 {what}이 여럿입니다: " + ", ".join(cands[c] for c in hit[:6]) + ". 하나를 골라 적어 주십시오.")


def _ticker(q: str) -> tuple[str, str]:
    from bot.dashboard import resolve_name_to_ticker
    t = resolve_name_to_ticker(q)
    if t:
        return t, q
    if re.fullmatch(r"[A-Za-z][A-Za-z.\-]{0,9}|[0-9A-Za-z]{4,6}\.[A-Za-z]{1,3}", q):
        return q.upper(), q.upper()
    raise Unknown(f"'{q}' 종목을 찾지 못했습니다. 종목코드로 적어 보십시오(예: 005930.KS, NVDA).")


def _subject(metric: str, q: str) -> tuple[str, str]:
    q = q.strip()
    if metric == "ex":
        from trade.export_catalog import ITEMS
        return _one({i.key: i.name for i in ITEMS}, re.sub(r"^한국\s*", "", q), "한국 수출 품목")
    if metric == "tw":
        from bot.tw_supply import KO, STAGES
        q = re.sub(r"^대만\s*", "", q)
        names = {f"s:{s.key}": s.name for s in STAGES} | {f"c:{c}": n for c, n in KO.items()}
        if re.fullmatch(r"\d{4}", q):
            return f"c:{q}", KO.get(q) or _tw_name(q)
        try:
            return _one(names, q, "대만 월매출의 공급망 단계·회사")
        except Unknown as exc:
            more = _tw_find(q)
            if len(more) == 1:
                return more[0]
            raise exc
    return _ticker(q)


def _tw_con() -> sqlite3.Connection:
    from bot import tw_revenue as tr
    if not tr.db_path().exists():
        raise NoValue("대만 월매출을 아직 한 번도 받지 않았습니다")
    return sqlite3.connect(f"file:{tr.db_path()}?mode=ro", uri=True, timeout=10)


def _tw_name(code: str) -> str:
    con = _tw_con()
    try:
        r = con.execute("SELECT en, name FROM co WHERE code=?", (code,)).fetchone()
    finally:
        con.close()
    if not r:
        raise Unknown(f"{code} 는 대만 월매출 명부에 없습니다.")
    return r[0] or r[1]


def _tw_find(q: str) -> list[tuple[str, str]]:
    try:
        con = _tw_con()
    except NoValue:
        return []
    try:
        return [(f"c:{c}", e or n) for c, e, n in con.execute("SELECT code, en, name FROM co WHERE lower(en)=? OR name=?", (q.lower(), q))]
    finally:
        con.close()


def parse(text: str) -> dict:
    """한 문장 → 조건. 못 알아들으면 `Unknown`."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()[:120]
    m = _STREAK.match(t)
    if m:
        metric = METRICS[m["m"].lower()]
        key, label = _subject(metric, m["s"])
        n, up = int(m["n"]), m["d"] in ("늘", "증가")
        if not 2 <= n <= 24:
            raise Unknown("연속 개월은 2~24 사이로 적어 주십시오.")
        return {"kind": "streak", "metric": metric, "key": key, "label": label, "op": ">" if up else "<", "value": n,
                "text": f"{label} {'월매출' if metric == 'tw' else '수출'} {n}개월 연속 {'증가' if up else '감소'}"}
    m = _LEVEL.match(t)
    if not m:
        raise Unknown("조건을 알아듣지 못했습니다. 예: " + " / ".join(EXAMPLES[:4]))
    v = float(re.sub(r"[^\d.\-]", "", m["v"].replace("−", "-"))) * {"만": 1e4, "억": 1e8}.get(m["k"] or "", 1)
    op = "<" if re.fullmatch(_DOWN, m["o"]) else ">"
    word = re.sub(r"\s", "", m["m"] or "").lower()
    subj = m["s"].strip()
    if not word and re.search(r"[가-힣](?:이|가|은|는)$", subj) and _key(subj[:-1]) in {_key(k) for k in MACRO}:
        subj = subj[:-1]                                        # '환율이 1500 위' — 조사가 이름에 붙어 왔다
    # 지표를 안 적었거나 '가격' 이면 매크로 이름부터 본다. '금' 같은 한 글자는 똑같을 때만.
    if METRICS.get(word, "price") == "price" and _key(subj) in {_key(k) for k in MACRO}:
        key = next(k for n, k in MACRO.items() if _key(n) == _key(subj))
        metric, label = "macro", _macro_label(key)
    else:
        if not word and m["u"] in ("%", "퍼센트"):
            raise Unknown(f"'{subj}' 의 무엇이 {v:g}% 인지 적어 주십시오(영업이익률 · 수출 증가율 · 월매출 증가율).")
        metric = METRICS.get(word, "price")
        key, label = _subject(metric, subj)
    unit = UNIT[metric]
    name = f"{label} {NAME[metric]}".strip()
    return {"kind": "level", "metric": metric, "key": key, "label": label, "op": op, "value": v,
            "text": f"{name} {_num(v)}{unit} {'아래' if op == '<' else '위'}"}


def _num(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1000 else f"{v:,.0f}"


# ── 지금 값 ──────────────────────────────────────────────────────────
def _macro_label(key: str) -> str:
    from bot.macro_snapshot import DOMESTIC, GLOBAL
    return next(r[1] for r in (*DOMESTIC, *GLOBAL) if r[0] == key)


def _macro(key: str) -> tuple[float, str]:
    """메인 화면 매크로 카드의 저장분(봇이 30초마다 다시 만든다). 6시간 넘게 낡았으면 쓰지 않는다."""
    from bot import macro_snapshot as ms
    p = ms._CACHE_DIR / "snapshot.json"
    try:
        age = datetime.now(KST).timestamp() - p.stat().st_mtime
        d = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError) as exc:
        raise NoValue("메인 화면의 매크로 자료를 읽지 못했습니다") from exc
    if age > 6 * 3600:
        raise NoValue(f"메인 화면의 매크로 자료가 {age / 3600:.0f}시간 전 것입니다")
    r = next((x for x in (d.get("domestic") or []) + (d.get("global") or []) if x.get("key") == key), None)
    if not r or r.get("value") is None:
        raise NoValue("메인 화면에 이 지표 값이 없습니다")
    return float(r["value"]), str(r.get("asof") or d.get("ts") or "")


def _tw_series(key: str) -> list[list]:
    """[[달, 매출, 전년비]] — 단계는 매출 비중 90% 넘게 발표한 달만(발표가 덜 끝난 달로 판정하지 않는다)."""
    from bot import tw_revenue as tr
    from bot.tw_supply import STAGES
    con = _tw_con()
    try:
        new = tr.newest(con)
        cos, rev = tr.load(con)
    finally:
        con.close()
    if key.startswith("s:"):
        codes = next((s.codes for s in STAGES if s.key == key[2:]), ())
        return tr.series(codes, rev, new, need=.9, start=tr.add_months(new, -30)) if new else []
    s = rev.get(key[2:]) or {}
    return [[m, s[m], tr.pct(s[m], s.get(tr.add_months(m, -12)))] for m in sorted(s)[-30:]]


def _ex_series(key: str) -> list[list]:
    from trade import export_flow as ef
    p = ef.db_path()
    if not p.exists():
        raise NoValue("한국 수출 자료를 아직 받지 않았습니다")
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    try:
        ym = ef.latest(con)
        s = {m: u for m, (u, _k) in ef.series(con, ef.item_of(key)).items() if m <= ym}
    finally:
        con.close()
    return [[m, s[m], ef.pct(s[m], s.get(ef.add_months(m, -12)))] for m in sorted(s)[-30:]]


def _opm(ticker: str) -> tuple[float, str]:
    if ticker.upper().endswith((".KS", ".KQ")):
        from bot.dart_client import dart_ready, get_dart
        from bot.dart_quarterly import get_quarterly_series
        dart = get_dart()
        if not dart_ready(dart):
            raise NoValue("DART 인증키가 없어 분기 실적을 읽지 못했습니다")
        qs = get_quarterly_series(dart, ticker, n=2)
    else:
        from bot.quarterly_series import series_from_yfinance
        from bot.stock_snapshot import collect_stock_snapshot
        qs = series_from_yfinance(collect_stock_snapshot(ticker), n=2)
    for q in reversed(qs or []):
        v = (q.get("ratios") or {}).get("영업이익률")
        if v is not None:
            return round(float(v), 1), str(q.get("label") or "")
    raise NoValue("분기 영업이익률을 받지 못했습니다")


def _multiple(ticker: str, fwd: bool) -> tuple[float, str]:
    """종목 화면에 적히는 PER 그대로."""
    from bot.dashboard import build_live_quote
    from bot.expert_view_qa import kr_multiples
    f = (build_live_quote(ticker) or {}).get("fmt") or {}
    k = "forwardPE" if fwd else "trailingPE"
    s = str(f.get(k) or (kr_multiples(ticker, f["price"]).get(k) if f.get("price") else "") or "")
    m = re.search(r"\d[\d,]*\.?\d*", s)
    if not m or "적자" in s:
        raise NoValue(f"{'예상 ' if fwd else ''}PER 을 받지 못했습니다{'(적자)' if '적자' in s else ''}")
    return float(m[0].replace(",", "")), "지금 주가"


def current(c: dict) -> tuple[float, str]:
    """(지금 값, 기준). 못 읽으면 `NoValue` — 값이 없는 것을 '조건 밖' 으로 세지 않는다."""
    k, key = c["metric"], c["key"]
    if k == "macro":
        return _macro(key)
    if k in ("tw", "ex"):
        s = _tw_series(key) if k == "tw" else _ex_series(key)
        s = [r for r in s if r[2] is not None]
        if not s:
            raise NoValue("전년비를 계산할 자료가 아직 없습니다")
        if c["kind"] == "level":
            return s[-1][2], s[-1][0]
        # 전월비가 아니라 전년비 방향이 몇 달째 같은가 — 달력에서 이어진 달만 센다
        from bot.tw_revenue import add_months
        sign, n = (1 if s[-1][2] > 0 else -1 if s[-1][2] < 0 else 0), 0
        want = s[-1][0]
        for m, _v, y in reversed(s):
            if m != want or not sign or y * sign <= 0:
                break
            n, want = n + 1, add_months(m, -1)
        return float(n * sign), s[-1][0]
    if k == "opm":
        return _opm(key)
    if k in ("per", "fper"):
        return _multiple(key, k == "fper")
    from bot.per_band import live_price
    v = live_price(key)
    if v is None:
        raise NoValue("시세를 받지 못했습니다")
    return float(v), "지금"


def met(c: dict, v: float) -> bool:
    if c["kind"] == "streak":
        return v >= c["value"] if c["op"] == ">" else v <= -c["value"]
    return v < c["value"] if c["op"] == "<" else v > c["value"]


def cleared(c: dict, v: float) -> bool:
    """다시 울릴 준비가 됐나 — 경계에서 오르내릴 때마다 울리지 않게 기준값에서 조금(시세 1% · 비율 1%p) 벗어나야 푼다."""
    if c["kind"] == "streak":
        return not met(c, v)
    gap = 1.0 if UNIT[c["metric"]] == "%" else abs(c["value"]) * .01
    return v >= c["value"] + gap if c["op"] == "<" else v <= c["value"] - gap


def show(c: dict, v: float) -> str:
    if c["kind"] == "streak":
        return f"{abs(v):.0f}개월 연속 {'증가' if v > 0 else '감소'}" if v else "방향 없음"
    sign = "+" if c["metric"] in ("tw", "ex") and v > 0 else ""
    return f"{sign}{_num(v)}{UNIT[c['metric']]}"


def when(asof: str) -> str:
    return f"{asof[:4]}년 {int(asof[5:])}월" if re.fullmatch(r"\d{4}-\d{2}", asof) else asof


def check(w: dict, now: datetime) -> dict:
    """감시 하나를 지금 값으로 — 바뀐 상태만 돌려준다: {v, asof, at, why, fired}. `fired` 가 새로 참이면 알릴 차례다."""
    c, st = w["data"], dict(w.get("state") or {})
    if c["metric"] == "opm" and st.get("v") is not None and not st.get("why"):
        try:
            if now - datetime.fromisoformat(st["at"]) < timedelta(hours=OPM_HOURS):
                return st
        except (KeyError, ValueError):
            pass
    at = now.isoformat(timespec="minutes")
    try:
        v, asof = current(c)
    except NoValue as exc:
        return st | {"why": str(exc), "tried": at}
    except Exception as exc:                                    # noqa: BLE001 — 한 조건의 원천 오류가 나머지를 막지 않게
        log.warning("watch_data: %s 확인 실패 — %s", c["text"], exc)
        return st | {"why": f"확인 중 오류({type(exc).__name__})", "tried": at}
    fired = st.get("fired", "")
    if met(c, v):
        fired = fired or at
    elif cleared(c, v):
        fired = ""
    return {"v": v, "asof": asof, "at": at, "why": "", "tried": at, "fired": fired, "first": st.get("first", v)}


def alert_text(w: dict, st: dict) -> str:
    import html
    c = w["data"]
    first = f" · 등록 때 {show(c, st['first'])}" if st.get("first") is not None else ""
    out = f"🔔 <b>{html.escape(c['text'])}</b>\n지금 {html.escape(show(c, st['v']))} ({html.escape(when(st['asof']))}){html.escape(first)}"
    if c["metric"] in ("price", "opm", "per", "fper"):
        out += f"\n분석: /{html.escape(c['key'])}"
    return out + "\n<i>직접 거신 조건입니다. 벗어났다가 다시 닿으면 또 알려 드립니다.</i>"


def added_text(w: dict) -> str:
    """등록 답 — 지금 값과, 이미 조건 안이면 그 사실."""
    import html
    c, st = w["data"], w.get("state") or {}
    out = f"✅ <b>{html.escape(c['text'])}</b> 감시를 시작했습니다."
    if st.get("why"):
        return out + f"\n⚠️ 지금 값은 못 읽었습니다: {html.escape(st['why'])}. 읽히는 대로 확인합니다."
    out += f"\n지금 {html.escape(show(c, st['v']))} ({html.escape(when(st['asof']))})"
    return out + ("\nℹ️ 이미 조건 안에 있습니다. 벗어났다가 다시 닿으면 알려 드립니다." if st.get("fired") else "")
