"""자료가 새로 나오면 보내는 자동 요약 — 대만 월매출(회사 발표 · 공급망 단계)과 한국 수출 확정치.

조건을 걸지 않아도 오는 쪽이다(`bot.watch_data` 는 직접 거는 쪽). 이미 모아 둔 DB 만 읽는다 — 새 원천·AI 0.
처음 켠 날 있던 것은 보내지 않고, 보낸 사실은 **전달된 뒤에** 적는다. 보유·관심종목과 이어지는 것이 맨 위에 온다(개인 채팅으로만 보낸다).
"""
from __future__ import annotations

import html
import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.data_digest")
KST = timezone(timedelta(hours=9))
STATE = Path.home() / ".tradingagents" / "data_digest.json"
KINDS = {"tw": "대만 월매출 발표", "stage": "대만 공급망 변화", "ex": "한국 수출 확정치", "hm": "휴머노이드 공급망 새 소식", "ai": "AI 5단 새 소식", "ag": "에이전트 새 연결", "mc": "메모리 사이클 국면 변화", "ind": "산업분석 새 소식",
         "er": "내 종목 실적 발표", "tg": "목표가가 크게 바뀐 종목", "cx": "빅테크 설비투자 새 분기", "cl": "정책 시행일 임박", "ct": "소비 트렌드 새 후보", "id": "화면에 넣을지 물어볼 것"}
# 늘 알릴 대만 회사 — AI 공급망의 길목. 관심종목·보유종목·직접 건 조건의 대만 회사는 저절로 더해진다.
CORE = ("2330", "2317", "3711", "2454", "2303", "2382", "3231", "6669", "2308", "3037", "2408", "3131", "3443", "3661")
TURN_PP = 15.0                    # 단계 전년비가 한 달 새 이만큼 움직이면 '변화'
MIN_USD = 10_000_000              # 이보다 작은 품목의 급증·급감은 싣지 않는다
READY = .9                        # 이만큼 갖춰져야 '나왔다' 로 본다


def load_state() -> dict:
    try:
        d = json.loads(STATE.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
    os.replace(tmp, STATE)


def set_on(kind: str, on: bool) -> None:
    if kind not in KINDS:
        raise ValueError("모르는 요약입니다")
    st = load_state()
    st["off"] = sorted(set(st.get("off") or []) - {kind} | (set() if on else {kind}))
    save_state(st)


def chat() -> str:
    """받을 개인 채팅 — 다른 운영 알림과 같은 곳(/dart_alert on 을 한 채팅)."""
    from bot.dart_fav_alerts import status
    return str((status() or {}).get("chat_id") or "")


def mine() -> dict[str, str]:
    """{티커: 이름} — 관심종목 + 자산 기록의 보유 종목. 한쪽을 못 읽어도 나머지로 한다."""
    out: dict[str, str] = {}
    try:
        from bot.market_favorites import get_favorites
        for f in get_favorites() or []:
            out[str(f.get("ticker") or "").upper()] = str(f.get("name_kr") or f.get("name") or "")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("data_digest: 관심종목 읽기 실패 — %s", exc)
    try:
        from bot.holdings_news import universe
        for s in universe()[0]:
            out.setdefault(str(s.get("sym") or s["ticker"]).upper(), str(s.get("name") or ""))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("data_digest: 보유종목 읽기 실패 — %s", exc)
    out.pop("", None)
    return out


def _p(v: float | None) -> str:
    return "—" if v is None else f"{v:+.1f}%"


def _ntd(v: int) -> str:
    """천 대만달러 → 억 대만달러."""
    e = v / 1e5
    return f"{e:,.0f}억" if abs(e) >= 10 else f"{e:,.1f}억"


def _usd(v: int) -> str:
    return f"{v / 1e8:,.2f}억$" if abs(v) >= 1e8 else f"{v / 1e4:,.0f}만$"


def _ym(ym: str) -> str:
    return f"{int(ym[5:])}월"


# ── 대만 ─────────────────────────────────────────────────────────────
def tw_codes(own: dict[str, str], watches: list[dict]) -> list[str]:
    fav = [t.split(".")[0] for t in own if t.endswith((".TW", ".TWO", ".TT"))]
    asked = [w["data"]["key"][2:] for w in watches if (w.get("data") or {}).get("metric") == "tw" and w["data"]["key"].startswith("c:")]
    return list(dict.fromkeys([*fav, *asked, *CORE]))


def tw_news(con: sqlite3.Connection, codes: list[str], sent: dict[str, str], now: datetime) -> tuple[str, dict[str, str]]:
    """새로 발표한 회사들. (글, {회사: 알린 달})."""
    from bot import tw_revenue as tr
    cos, rev = tr.load(con)
    lo = (now - timedelta(days=3)).isoformat()
    lines, mark = [], {}
    for c in codes:
        r = con.execute("SELECT ym, at FROM seen WHERE code=? ORDER BY ym DESC LIMIT 1", (c,)).fetchone()
        if not r or c not in cos:
            if c not in sent:
                mark[c] = "0"                                   # 아직 한 달도 못 본 회사 — 첫 발표는 새것이다
            continue
        if sent.get(c, "") >= r[0]:
            continue
        mark[c] = r[0]
        # 처음 보는 회사(방금 목록에 든 것)와 사흘 넘은 발표는 기준점만 찍는다
        if c not in sent or not r[1] or r[1] < lo:
            continue
        ym, s = r[0], rev[c]
        v = s.get(ym)
        if v is None:
            continue
        y, m = tr.pct(v, s.get(tr.add_months(ym, -12))), tr.pct(v, s.get(tr.add_months(ym, -1)))
        rec = tr.record(s, ym)
        lines.append((-(v or 0), f"• <b>{html.escape(tr.label(cos[c]))}</b> {_ym(ym)} {_ntd(v)} 대만달러 · 전년비 {_p(y)} · 전월비 {_p(m)}" + (f" · {rec}년 이후 최고" if rec else "")))
    if not lines:
        return "", mark
    return "💹 <b>대만 월매출 발표</b>\n" + "\n".join(t for _v, t in sorted(lines)), mark


def tw_stages(con: sqlite3.Connection, done: str) -> tuple[str, str]:
    """공급망 단계의 방향이 크게 바뀐 곳 — 그 달 발표가 매출 비중 90% 넘게 찬 뒤 한 번. (글, 끝낸 달)."""
    from bot import tw_revenue as tr
    from bot.tw_supply import STAGES
    new = tr.newest(con)
    if not new or new <= done:
        return "", done
    cos, rev = tr.load(con)
    got = []
    for s in STAGES:
        ser = tr.series(s.codes, rev, new, need=READY, start=tr.add_months(new, -1))
        if len(ser) == 2 and ser[-1][0] == new and None not in (ser[0][2], ser[1][2]):
            got.append((s, ser[0][2], ser[1][2]))
    if len(got) < len(STAGES) * READY:
        return "", done                                         # 아직 덜 찼다 — 다음에 다시
    if not done:
        return "", new
    turn = sorted((x for x in got if abs(x[2] - x[1]) >= TURN_PP or x[1] * x[2] < 0), key=lambda x: x[1] - x[2])
    if not turn:
        return "", new
    up, down = [x for x in turn if x[2] > x[1]], [x for x in reversed(turn) if x[2] < x[1]]
    out = [f"🧭 <b>대만 공급망 {_ym(new)} — 방향이 바뀐 단계</b>"]
    for head, xs in (("빨라진 곳", up), ("꺾인 곳", down)):
        if xs:
            out.append(f"\n<b>{head}</b>\n" + "\n".join(f"• {html.escape(s.name)} 전년비 {_p(a)} → {_p(b)}" for s, a, b in xs[:6]))
    return "\n".join(out), new


# ── 한국 수출 ────────────────────────────────────────────────────────
def exports(con: sqlite3.Connection, done: str, own: dict[str, str]) -> tuple[str, str]:
    from trade import export_flow as ef
    from trade.export_catalog import ITEMS
    ym = ef.latest(con)
    if not ym or ym <= done:
        return "", done
    rows = []
    for it in ITEMS:
        s = {m: u for m, (u, _k) in ef.series(con, it).items() if m <= ym}
        if s.get(ym) is None:
            continue
        pm = ef.add_months(ym, -1)
        y, py = ef.pct(s[ym], s.get(ef.add_months(ym, -12))), ef.pct(s.get(pm), s.get(ef.add_months(pm, -12)))
        rows.append({"it": it, "v": s[ym], "y": y, "py": py, "turn": y - py if None not in (y, py) else None,
                     "peak": len(s) >= 36 and s[ym] >= max(s.values())})
    if len(rows) < len(ITEMS) * READY:
        return "", done                                         # 품목을 아직 받는 중
    if not done:
        return "", ym

    def line(r: dict, who: bool = True) -> str:
        cos = ", ".join(r["it"].companies[:3])
        return (f"• {html.escape(r['it'].name)} {_usd(r['v'])} · 전년비 {_p(r['y'])}" + (f"(전달 {_p(r['py'])})" if r["py"] is not None else "")
                + (f" <i>{html.escape(cos)}</i>" if who and cos else ""))
    names = {n.replace(" ", "") for n in own.values() if n}
    held = [(r, [c for c in r["it"].companies if c.replace(" ", "") in names]) for r in rows]
    held = sorted((x for x in held if x[1]), key=lambda x: -x[0]["v"])
    big = [r for r in rows if r["v"] >= MIN_USD and r["turn"] is not None]
    out = [f"🌏 <b>한국 수출 {_ym(ym)} 확정치</b> (품목 {len(rows)}개)"]
    if held:
        out.append("\n<b>⭐ 보유·관심종목과 이어지는 품목</b>\n" + "\n".join(f"{line(r, False)} <i>{html.escape(', '.join(cs))}</i>" for r, cs in held[:8]))
    seen = {r["it"].key for r, _c in held[:8]}
    for head, xs in (("역대 최대", sorted((r for r in rows if r["peak"] and r["v"] >= MIN_USD), key=lambda r: -r["v"])),
                     ("증가세가 빨라진 품목", sorted((r for r in big if r["turn"] > 0), key=lambda r: -r["turn"])),
                     ("증가세가 꺾인 품목", sorted((r for r in big if r["turn"] < 0), key=lambda r: r["turn"]))):
        xs = [r for r in xs if r["it"].key not in seen][:5]
        seen |= {r["it"].key for r in xs}
        if xs:
            out.append(f"\n<b>{head}</b>\n" + "\n".join(map(line, xs)))
    out.append("\n<i>회사는 그 품목을 만드는 것으로 알려진 곳이며 회사 실적이 아닙니다.</i>")
    return "\n".join(out), ym


def deliver(kind: str, make, *, push=None) -> bool:
    """수집기가 받은 직후 직접 부르는 요약 한 종류. `make(어디까지 알렸나) → (글, 새 표시)`. 전달되지 않으면 표시를 남기지 않는다."""
    from bot import watchlist as wl
    st, to = load_state(), chat()
    if not to:
        return False
    text, mark = make(st.get(kind, ""))
    send = bool(text) and kind not in set(st.get("off") or [])
    if send and not (push or wl._push)(to, text):
        log.warning("data_digest: %s 전달 실패 — 다음에 다시 보냅니다", kind)
        return False
    cur = load_state()
    cur[kind] = mark
    save_state(cur)
    return send


# ── 실행 ─────────────────────────────────────────────────────────────
def _ro(p: Path) -> sqlite3.Connection | None:
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10) if p.exists() else None


def run(*, now: datetime | None = None, push=None, watches: list[dict] | None = None, own: dict[str, str] | None = None) -> list[str]:
    """새로 나온 것만 보낸다. 돌려주는 값은 보낸 요약 종류."""
    from bot import watchlist as wl
    now, push, to = now or datetime.now(KST), push or wl._push, chat()
    if not to:
        log.info("data_digest: 받을 채팅이 없어 건너뜁니다(/dart_alert on)")
        return []
    st, sent = load_state(), []
    off = set(st.get("off") or [])
    own = mine() if own is None else own
    watches = wl.all_watches() if watches is None else watches

    def step(kind: str, path: Path, make, apply) -> None:
        """글을 만들고, 보내지면(또는 보낼 것이 없으면) 어디까지 했는지 적는다. 꺼 둔 요약도 기준점은 따라간다."""
        con = _ro(path)
        if con is None:
            return
        try:
            text, mark = make(con)
        except Exception:                                       # noqa: BLE001 — 한 요약의 오류가 다른 요약을 막지 않게
            log.exception("data_digest: %s 실패", kind)
            return
        finally:
            con.close()
        if text and kind not in off:
            if not push(to, text):
                log.warning("data_digest: %s 전달 실패 — 다음에 다시 보냅니다", kind)
                return
            sent.append(kind)
        cur = load_state()                                      # 그 사이 화면에서 켜고 끈 것을 되돌리지 않게
        apply(cur, mark)
        save_state(cur)
    from bot import tw_revenue as tr
    from trade import export_flow as ef
    old = dict(st.get("tw") or {})
    step("tw", tr.db_path(), lambda c: tw_news(c, tw_codes(own, watches), old, now), lambda s, m: s.__setitem__("tw", {**(s.get("tw") or {}), **m}))
    step("stage", tr.db_path(), lambda c: tw_stages(c, st.get("stage", "")), lambda s, m: s.__setitem__("stage", m))
    step("ex", ef.db_path(), lambda c: exports(c, st.get("ex", ""), own), lambda s, m: s.__setitem__("ex", m))
    if not 7 <= now.hour < 23:                                  # 30분마다 도는 검사라 밤에는 쉬었다가 아침에 보낸다
        return sent
    try:
        from bot import data_digest_more as more
        for kind, path, make in more.steps(st, now):
            step(kind, path, make, lambda s, m, kind=kind: s.__setitem__(kind, m))
        from bot.supply_chain_tracker import STORE, load_store
        if STORE.exists():
            step("cl", STORE, lambda _c: more.cliffs(load_store(), st.get("cl", ""), now.date()), lambda s, m: s.__setitem__("cl", m))
    except Exception:                                           # noqa: BLE001 — 새 요약이 막혀도 앞의 요약은 이미 나갔다
        log.exception("data_digest: 추가 요약 실패")
    log.info("data_digest: 보냄 %s", ", ".join(sent) or "없음")
    return sent
