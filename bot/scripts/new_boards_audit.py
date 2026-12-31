"""2026-12 에 만든 화면들이 제때 갱신되고 있나 — 매일 아침 감사와 손으로 보는 한 번이 같은 명령이다. 읽기 전용, 원천·AI 호출 0.

  cd ~/stock && .venv/bin/python -m bot.scripts.new_boards_audit

화면마다 네 가지를 본다: ① 타이머가 켜져 있고 마지막 실행이 성공했나(systemd) ② 마지막으로 원천을 확인한 때가 상한 안인가
③ 자료가 나와 있어야 할 달·분기까지 왔나, 받은 수가 충분한가 ④ 화면 파일이 있고 그 안의 자료가 읽히나.
❌ 고칠 것 · ❓ 아직 첫 실행 전이거나 이 서버에서 못 물어봄 · ✅ 넷 다 맞음. 한 줄에 어디가 왜 문제인지 다 적는다(결산은 그 줄만 보낸다).
못 보는 것: 숫자 하나하나가 맞는지는 각 화면의 `--check` 가 본다. 📚 10년 재무는 누를 때 받는 화면이라 여기 없다.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, NamedTuple

from bot.claude_sub import limited

KST = timezone(timedelta(hours=9))
VER = 6


class Board(NamedTuple):
    name: str
    timer: str                   # 확장자 없는 유닛 이름('' = 타이머 없음)
    page: str                    # archive 기준 경로('' = 화면 없음)
    cap_h: float                 # 마지막 확인이 이보다 오래면 멈춘 것
    probe: Callable              # now → (마지막 확인 시각 또는 None, 한 줄 사실, [문제])


def _ro(p: Path) -> sqlite3.Connection:
    if not p.exists():
        raise FileNotFoundError
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)


def _when(s: str) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(s))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=KST)


def _back(now: datetime, n: int) -> str:
    i = now.year * 12 + now.month - 1 - n
    return f"{i // 12}-{i % 12 + 1:02d}"


# ── 화면마다 ──────────────────────────────────────────────────────
def expert(now):
    from bot import expert_view as ev
    runs = [(x["name"], ((ev.load(x["key"]).get("runs") or [None])[-1])) for x in ev.EXPERTS]
    have = [(n, r) for n, r in runs if r]
    if not have:
        raise FileNotFoundError
    bad = [f"{n}: {r.get('why') or '사유 없음'}" for n, r in have if not r.get("ok")] + [f"{n}: 실행 기록 없음" for n, r in runs if not r]
    return min(_when(r["at"]) for _n, r in have), f"{len(have)}/{len(runs)}명 정리", bad


def supply(now):
    from bot.us_market_daily import _ARCHIVE_DIR
    fs = sorted(Path(_ARCHIVE_DIR).glob("*/*_supply_chain.json"))
    if not fs:
        raise FileNotFoundError
    d = json.loads(fs[-1].read_text(encoding="utf-8"))
    return _when(d["ts"]), f"최근 브리프 {d['ts'][:16]} · 새 소식 {d.get('new', '?')}건 · {d.get('engine') or 'AI 표시 없음'}", []


def taiwan(now):
    from bot import tw_revenue as tr
    con = _ro(tr.db_path())
    try:
        at = {m: tr.meta(con, f"at_{m}") for m in tr.MARKETS}
        bad = [f"{nm} 표: {w}" for m, nm in tr.MARKETS.items() if (w := tr.meta(con, f"why_{m}"))]
        ym = tr.newest(con)
        cos, rev = tr.load(con)
        p = tr.progress(cos, rev, ym) if ym else {"n": 0, "of": 0, "w": 0}
        hist = con.execute("SELECT COUNT(*) FROM hist WHERE ok=1").fetchone()[0]
    finally:
        con.close()
    want = _back(now, 1 if now.day >= 13 else 2)                 # 월매출은 다음 달 10일까지 낸다
    if ym < want or ym == want and p["w"] < .9:
        bad.append(f"{want} 매출이 매출 비중 {(p['w'] if ym == want else 0) * 100:.0f}%까지만 찼습니다")
    ts = [_when(x) for x in at.values()]
    return (None if None in ts else min(ts)), f"{ym} 매출 {p['n']:,}/{p['of']:,}곳 · 과거 자료 {hist:,}곳", bad


def exports(now):
    from trade import export_flow as ef
    con = _ro(ef.db_path())
    try:
        ym = ef.latest(con)
        r = con.execute("SELECT v FROM meta WHERE k='checked'").fetchone()
        pre = list(dict.fromkeys(h for i in ef.ITEMS for h in i.hs))
        six = list(dict.fromkeys(h for i in ef.ITEMS for h in ef.region_hs6(con, i.hs)[0]))
        had = {(k, h) for k, h in con.execute("SELECT kind, hs FROM pull")}
        new = sum(("item", h) not in had for h in pre)               # 목록에 새로 넣어 아직 첫 수집 전 — 멈춘 것과 가른다
        got = {k: sum(ef.fresh(con, k, h, ym) for h in hs) / max(sum((k, h) in had for h in hs), 1) for k, hs in (("item", pre), ("country", pre), ("region", six))}
    finally:
        con.close()
    names = {"item": "품목", "country": "나라", "region": "지역"}
    bad = [f"{names[k]} 자료가 {v:.0%}만 {ym}까지 왔습니다" for k, v in got.items() if v < .9]
    want = _back(now, 1 if now.day >= 18 else 2)                 # 확정치는 다음 달 15일
    if ym < want:
        bad.append(f"확정치가 {ym}에서 멈췄습니다({want}까지 나와 있을 때입니다)")
    from trade import factory_sites as fs
    sites, cos = fs.load(), fs.companies()
    left = [n for n in cos if n not in sites]
    moving = max((str(sites[n].get("at") or "") for n in cos if n in sites), default="") > (now - timedelta(hours=30)).isoformat()
    if cos and len(left) > len(cos) * .3 and not moving:         # 하루 세 번 이어서 읽는다 — 목록이 늘어난 직후와 멈춘 것을 가른다
        bad.append(f"공장 위치를 한 번도 못 읽은 회사가 {len(left)}/{len(cos)}곳인데 하루 넘게 새로 읽은 곳이 없습니다({', '.join(left[:3])} 등)")
    if new:
        bad += [f"품목 {new}/{len(pre)}개가 아직 첫 수집 전입니다"] if new > len(pre) * .5 else []
        ym += f"(첫 수집 전 품목 {new}개)"
    if left and moving:
        ym += f"(공장 위치 {len(left)}곳은 이어서 읽는 중)"
    got["공장 위치"] = 1 - len(left) / len(cos) if cos else 0
    names["공장 위치"] = "공장 위치"
    return _when(r[0]) if r else None, f"{ym} 확정치 · " + " · ".join(f"{names[k]} {v:.0%}" for k, v in got.items()), bad


def consumer(now):
    from bot import consumer_growth as cg
    from bot import consumer_trends as ct
    a, b = _ro(cg.db_path()), _ro(ct.db_path())
    try:
        m, t = dict(a.execute("SELECT k, v FROM meta")), dict(b.execute("SELECT k, v FROM meta"))
        seg = dict(a.execute("SELECT substr(co, 1, 2), COUNT(DISTINCT co) FROM q WHERE axis<>'all' GROUP BY 1"))
        end = ct.Board(b).end
    finally:
        a.close()
        b.close()
    bad = [f"회사 실적: {m['dead']}"] if m.get("dead") else []
    bad += [f"{nm} 회사의 부문 매출이 하나도 없습니다" for k, nm in (("US", "미국"), ("KR", "한국")) if not seg.get(k)]
    if t.get("trade"):
        bad.append(t["trade"])
    if not end:
        bad.append("각국 수입 자료가 아직 모자라 증가율을 못 냅니다")
    elif end < _back(now, 7):
        bad.append(f"각국 수입 자료가 {end}에서 멈췄습니다")
    ts = [_when(m.get("at", "")), _when(t.get("at", ""))]
    return (None if None in ts else min(ts)), f"각국 수입 {end or '없음'} · 부문 매출 미국 {seg.get('US', 0)}곳 한국 {seg.get('KR', 0)}곳 · 새 후보 {t.get('scan') or '아직'}", bad


def memory(now):
    from bot import memory_cycle as mc
    con = _ro(mc.db_path())
    try:
        fs = con.execute("SELECT tk, at, why FROM firm").fetchall()
    finally:
        con.close()
    d = mc.payload(now)
    bad = list(d["why"]) + ([f"신호가 {d['n']}/{d['of']}개뿐이라 판정을 못 합니다"] if d["n"] < 4 else [])
    lost = [f"{t}({w[:40]})" for t, _a, w in fs if w]
    if lost:
        bad.append("회사 실적을 못 받음: " + ", ".join(lost))
    page = _blob("memory_cycle.html")
    return _when((page.get("d") or {}).get("at", "")) if page else None, f"판정 {d['verdict'] or '보류'} · 신호 {d['n']}/{d['of']}", bad


NATION = {"KR": "한국", "US": "미국", "JP": "일본", "TW": "대만", "CN": "중국·홍콩", "EU": "유럽"}


def _chain(feed: str, maps: Callable):
    def f(now):
        from bot import chain_map as cm
        from bot.feed_health import last
        if not last(feed):
            raise FileNotFoundError
        bad, seen = [], []
        for name, c in maps():
            con = _ro(c.db_path())
            try:
                scan = cm._meta(con, "scan")
            finally:
                con.close()
            d = c.payload(now)
            nc = _ro(c.num_path())
            try:
                asked = dict(nc.execute("SELECT tk, at FROM num"))
            finally:
                nc.close()
            own = [x for x in d["cos"] if x["t"] in c.BY_TK]           # 판정은 우리 목록의 회사로만 — 공시·소식으로 저절로 들어온 회사는 세기만 한다
            ok = lambda xs: sum(bool(x["num"] and x["num"][3] is not None) for x in xs)      # noqa: E731
            n = ok(own)
            seen.append(f"{name}{n}/{len(own)}곳" + (f"(더해진 회사 {ok(d['cos']) - n}/{len(d['cos']) - len(own)}곳)" if len(d["cos"]) > len(own) else ""))
            wait = [x for x in own if x["t"] not in asked and not x["num"]]          # 목록에 새로 넣어 아직 묻지 않은 회사 — 채우기가 돌고 있으면 기다린다
            if wait and max(asked.values(), default="") > (now - timedelta(hours=30)).isoformat():
                seen[-1] += f"(첫 수집 전 {len(wait)}곳)"
            else:
                wait = []
            if n < (len(own) - len(wait)) * .7:
                miss = Counter(x["m"] for x in own if x not in wait and (not x["num"] or x["num"][3] is None))
                bad.append(f"{name}회사 매출 전년비가 {n}/{len(own)}곳뿐입니다(없는 곳: {' · '.join(f'{NATION.get(k, k)} {v}' for k, v in miss.most_common())})")
            if "못했습니다" in scan and not limited(scan):               # 한도는 날짜가 되면 풀리고 자동으로 다시 한다 — 아래 'Claude 구독' 줄이 한 번 말한다
                bad.append(f"{name}{scan}")
        return _when(last(feed).replace(" ", "T")), "매출 전년비 " + " · ".join(seen), bad
    return f


def _hm():
    from bot.humanoid import MAP
    return [("", MAP)]


def _st():
    from bot.ai_stack import CHAINS
    return [(f"{no}층 ", c) for no, c in CHAINS.items()]


def _ind():
    from bot.industry import ALL
    return [(f"{c.T.title} ", c) for c in ALL.values()]


def industry(now):
    from bot import industry as ind
    at, info, bad = _chain("industry", _ind)(now)
    want = _back(now, 1 if now.day >= 18 else 2)                 # 관세청 확정치는 다음 달 15일
    for c in ind.ALL.values():
        p = ind.pulse(c.payload(now))
        info += "" if c.Y.net else f" · {c.T.title} 이익률 {p['m']}곳"
        for what, items, d, k in (("제품 마진", c.Y.margin.items if c.Y.margin else (), ind.prices(c.Y), "sp"), ("품목별 수출", c.Y.exports, ind.exports(c.Y), "now")):
            if items:
                n = sum(r[k] is not None for r in d["rows"]) if d else 0
                info += f" {what.split()[-1]} {n}/{len(items)}개({d['ym'] if d else '없음'})"
                wait = len([r for r in d["rows"] if not r.get("u")]) if d and k == "now" else 0       # 목록에 새로 넣어 아직 첫 수집 전인 품목
                info += f" · 첫 수집 전 {wait}개" if wait else ""
                if d is None and c.Y.margin and k == "now":
                    continue                                       # 단가는 있는데 금액 품목은 아직 하나도 안 받음
                if n < (len(items) - wait) * .7 or not d or d["ym"] < want:
                    bad.append(f"{c.T.title} {what}이 {n}개·{d['ym'] if d else '없음'}까지뿐입니다({want}까지 나와 있을 때입니다)")
    return at, info, bad


def asks(now):
    """'넣을까요?' — 주 한 번 찾기가 돌고 있나. 물어볼 것이 쌓여 있는지도 적는다."""
    from bot import ideas
    d = ideas.load()
    if not d.get("tried"):
        raise FileNotFoundError
    two = [d["at"].get(k) for k in ("ideas_text", "ideas_new")]
    at = min(map(datetime.fromisoformat, two)) if all(two) else None
    from bot.ideas_more import AUTO, BOARDS, EVERY
    slow = [b.name for k, b in BOARDS.items() if (v := d["at"].get(f"ideas_{k}")) and now - datetime.fromisoformat(v) > EVERY * 2 or not v and f"ideas_{k}" in (d.get("miss") or {}) and at and now - at > timedelta(days=6)]
    slow += [f"{b.name} 숫자 점검" for k, b in BOARDS.items() if b.auto and (v := d["at"].get(f"auto_{k}")) and now - datetime.fromisoformat(v) > AUTO * 2]
    n = sum(r["st"] == "open" for r in d["rows"])
    late = at is None and now - datetime.fromisoformat(d["tried"]) < timedelta(hours=30)          # 한쪽 질문이 아직 한 번도 안 됐다 — 다음 실행이 다시 묻는다
    return at or (now if late else None), f"정할 것 {n}건 · {d['said']}", [f"찾기가 밀린 화면: {', '.join(slow)}"] if slow else []


def _ag():
    from bot.agents import MAP
    return [("", MAP)]


def calls(now):
    from bot import calls as cl
    from bot.env_keys import env_ready
    from bot.feed_health import last
    if not env_ready(cl.KEY):
        raise LookupError(f"{cl.KEY} 가 .env 에 없습니다 — 미국 컨콜 원문을 받지 않습니다")
    if not last("calls"):
        raise FileNotFoundError
    con = _ro(cl.db_path())
    try:
        n, b = (con.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM call WHERE src='av' AND n>0", "SELECT COUNT(*) FROM brief"))
    finally:
        con.close()
    return _when(last("calls").replace(" ", "T")), f"미국 원문 {n}건 · 정리 {b}건", [] if n else ["키는 있는데 받은 원문이 하나도 없습니다"]


def europe(now):
    from bot import eu_universe as eu
    from bot.finviz_client import _CACHE_DIR, _cached
    p = Path(_CACHE_DIR) / eu.PX_CACHE
    if not p.exists():
        raise FileNotFoundError
    n = len((_cached(eu.PX_CACHE, ttl=30 * 86400) or {}).get("px") or {})
    return datetime.fromtimestamp(p.stat().st_mtime, KST), f"{n}/{len(eu.ALL)}종목", [] if n >= len(eu.ALL) * 0.8 else [f"종목이 {n}개뿐입니다(목록 {len(eu.ALL)}개) — cd ~/stock && .venv/bin/python -m bot.eu_universe --probe"]


def results(now):
    from bot import earn_results as er
    con = _ro(er.db_path())
    con.row_factory = sqlite3.Row
    try:
        at, notes = er.meta(con, "at"), json.loads(er.meta(con, "notes") or "{}")
        xs = er.rows(con, f"{now - timedelta(days=30):%Y-%m-%d}")
        due = {m: con.execute("SELECT COUNT(*) FROM due WHERE m=? AND d>=?", (m, f"{now:%Y-%m-%d}")).fetchone()[0] for m in ("kr", "us")}
    finally:
        con.close()
    if not at:
        raise FileNotFoundError
    n = {m: [x for x in xs if x["m"] == m] for m in ("kr", "us")}
    bad = [f"미국: {notes['us']}"] if notes.get("us") else []
    bad += [f"{t} 발표 예정일이 하나도 없습니다(종목 화면 '일정'·홈 '곧 발표' 가 비어 있습니다)" for m, t in (("kr", "한국"), ("us", "미국")) if not due[m]]
    if notes.get("px"):
        bad.append(f"주가 반응: {notes['px']}")
    if n["us"] and not any(x["v"] for x in n["us"]):
        bad.append("미국 발표에 예상과 견준 것이 하나도 없습니다")
    if len(n["kr"]) >= 30 and not any(x["op_e"] is not None for x in n["kr"]):
        bad.append(f"한국 발표 {len(n['kr'])}건에 증권사 예상이 하나도 없습니다")
    return _when(at), " · ".join(f"{t} {len(n[m])}건(예상 {sum(bool(x['v']) for x in n[m])} · 반응 {sum(x['x'] is not None for x in n[m])})" for m, t in (("kr", "한국"), ("us", "미국"))) + f" · 예정 한국 {due['kr']:,} 미국 {due['us']:,}", bad


def quarters(now):
    from bot import quarter_report as qr
    con = _ro(qr.db_path())
    try:
        at, runs = qr.meta(con, "at"), dict((k[4:], v.partition("|")[2]) for k, v in con.execute("SELECT k, v FROM kv WHERE k LIKE 'run:%'"))
        perf = dict((k[5:], v) for k, v in con.execute("SELECT k, v FROM kv WHERE k LIKE 'perf:%'"))
        n = dict(con.execute("SELECT mk, count(*) FROM co WHERE e>=? GROUP BY mk", ("2026-08-16",)))
        kr, blank = con.execute("SELECT count(*), sum(NOT EXISTS(SELECT 1 FROM val v WHERE v.id=co.id AND v.item IN ('rev','op') AND v.e=co.e)) FROM co WHERE mk='KR'").fetchone()
        read = con.execute("SELECT count(*) FROM co WHERE mk='KR' AND why<>?", (qr.WAIT_TXT,)).fetchone()[0]      # 원문까지 읽은 회사
        kinds = con.execute("SELECT count(DISTINCT v.id) FROM val v JOIN co ON co.id=v.id AND co.e=v.e WHERE co.mk='KR' AND v.item IN ('fin','raw','wip')").fetchone()[0]
    finally:
        con.close()
    if not at:
        raise FileNotFoundError
    bad = [f"{k}: {v}" for k, v in runs.items() if v.startswith("실패") or "못 읽었습니다" in v or "키가 없습니다" in v or "거절" in v]
    old = [qr.LAND[m] for m in ("KR", "US", "CN", "JP", "TW", "HK") if n.get(m, 0) >= 100 and perf.get(m, "") < f"{now - timedelta(days=4):%Y-%m-%d}"]
    if old and at >= "2027-01-02":                                   # 주가를 붙인 뒤 첫 수집이 끝난 다음부터
        bad.append(f"주가 등락을 나흘 넘게 못 받은 나라: {', '.join(old)}")
    if kr >= 100 and (blank or 0) > kr * .3:
        bad.append(f"한국 {kr:,}곳 중 {blank:,}곳의 매출·영업이익이 비었습니다(재무제표 응답 모양 확인)")
    if read >= 100 and kinds < read * .15:
        bad.append(f"원문까지 읽은 한국 {read:,}곳 중 재고 종류를 읽은 곳이 {kinds:,}곳뿐입니다(보고서 표 모양 확인)")
    return datetime.fromisoformat(at), " · ".join(f"{qr.LAND[k]} {n[k]:,}곳" for k in qr.MKS if n.get(k)) + f" · 재고 종류 {kinds:,}곳", bad


def quarters_live(now):
    from bot import quarter_report as qr
    con = _ro(qr.db_path())
    try:
        at = qr.meta(con, "live_at")
        n, late, last = con.execute("SELECT count(*), coalesce(sum(num IS NULL AND got<?), 0), max(got) FROM live", ((now - timedelta(hours=24)).isoformat(),)).fetchone()
    finally:
        con.close()
    if not at:
        raise FileNotFoundError
    bad = [f"올라온 지 하루가 지나도 재무제표 숫자를 못 받은 보고서가 {late:,}건입니다(DART 자료 모양 확인)"] if n >= 20 and late > n * .3 else []
    return datetime.fromisoformat(at), f"받은 보고서 {n:,}건" + (f" · 마지막 {last[5:16].replace('T', ' ')}" if last else "") + f" · 숫자 대기 {late:,}건", bad


def targets(now):
    from bot import targets as tg
    con = _ro(tg.db_path())
    con.row_factory = sqlite3.Row
    try:
        at, notes = tg.meta(con, "at"), json.loads(tg.meta(con, "notes") or "{}")
        n = {m: con.execute("SELECT count(*), count(t), max(d) FROM rep WHERE m=? AND d>=?", (m, f"{now - timedelta(days=30):%Y-%m-%d}")).fetchone() for m in ("kr", "us")}
        got = tg.last_abroad(con)
    finally:
        con.close()
    if not at:
        raise FileNotFoundError
    tail = ""
    if tg.LIMITED in (notes.get("us") or ""):                     # 야후 제한은 하루 이틀이면 풀린다 — 며칠째 하나도 못 받을 때만 고칠 것이다
        if got and now - got < timedelta(days=3):
            tail, notes["us"] = f" · 해외는 야후 제한으로 {got:%m-%d %H:%M} 것까지", ""
        else:
            notes["us"] += f"(마지막으로 받은 때 {got:%m-%d %H:%M})" if got else "(아직 한 번도 못 받음)"
    bad = [f"{t}: {notes[k]}" for k, t in (("kr", "한국"), ("us", "해외"), ("hk", "홍콩"), ("cn", "중국"), ("avg", "일본·대만·유럽"), ("px", "현재가")) if notes.get(k) and "일시정지" not in notes[k]]
    # 미국 목표가 칸은 야후가 안 주면 우리가 고칠 수 없다 — 건수로만 말하고 경고하지 않는다
    if n["kr"][0] >= 20 and n["kr"][1] < n["kr"][0] * .2:
        bad.append(f"한국 리포트 {n['kr'][0]}건 중 목표가가 있는 것이 {n['kr'][1]}건뿐입니다")
    if (n["kr"][2] or "") < f"{now - timedelta(days=6):%Y-%m-%d}":
        bad.append(f"한국 리포트가 {n['kr'][2] + '에서 멈췄습니다' if n['kr'][2] else '30일 동안 한 건도 없습니다'}")
    return _when(at), f"최근 30일 한국 {n['kr'][0]:,}건(목표가 {n['kr'][1]:,}) · 미국 {n['us'][0]:,}건(목표가 {n['us'][1]:,}){tail}", bad


def questions(now):
    from bot import data_qa as qa
    rows = qa.load()
    bad = []
    if rows and rows[0].get("status") == "fail":
        bad.append(f"마지막 질문이 답을 못 받았습니다({str(rows[0].get('why'))[:80]})")
    elif rows and qa.stale(rows[0]):
        bad.append("마지막 질문이 도중에 멈췄습니다")
    lost = [b for r in rows[:1] for b in r.get("bad") or [] if "오류" in b or "시간 초과" in b]
    return now, f"물어본 것 {len(rows)}개" + (f" · 마지막 답이 못 읽은 자료: {', '.join(lost)[:120]}" if lost else ""), bad


def _brief(feed: str):
    def f(now):
        from bot.feed_health import last
        if not last(feed):
            raise FileNotFoundError
        return _when(last(feed).replace(" ", "T")), f"마지막 실행 {last(feed)}", []
    return f


def static(now):
    return now, "바뀌는 자료 없음(회사 매출은 산업분석이 돈 뒤 매일 같이 갱신)", []


def alerts(now):
    from bot import data_digest as dd
    st = dd.load_state()
    if not dd.chat():
        return now, "받을 채팅 없음", ["알림 받을 채팅이 없습니다 — 텔레그램에서 /dart_alert on"]
    off = ", ".join(st.get("off") or [])
    return now, "자동 요약 기준점 " + ", ".join(k for k in dd.KINDS if st.get(k)) + (f" · 꺼 둔 것 {off}" if off else ""), []


def calendars(now):
    """거래일 달력이 언제까지 아나 — 해가 바뀌면 중국 휴장일은 거래소 공지(12월 하순)를 보고 `market_calendar.CLOSED` 에 적어야 한다."""
    from bot import market_calendar as mc
    last = {m: c.last_session.date() for m in mc._MARKET_TO_XCAL if (c := mc._calendar(m))}
    if not last:
        raise FileNotFoundError
    bad = [f"{m} 달력이 {d} 까지만 있습니다 — 다음 해 휴장일을 bot/market_calendar.py 의 CLOSED 에 적어야 합니다" for m, d in last.items() if (d - now.date()).days < 10]
    return now, f"{len(last)}개 시장 · 가장 짧은 것 {min(last.values())} 까지", bad


BOARDS = (
    Board("🗣 전문가뷰", "expert-view", "expert_view.html", 200, expert),
    Board("🛡 공급망·정책 트래커", "supply-chain-tracker", "supply_chain.html", 110, supply),
    Board("🇹🇼 대만 월매출", "tw-revenue", "tw_revenue.html", 30, taiwan),
    Board("🌏 한국 수출", "trade-bot-export-flow", "trade/export_flow.html", 30, exports),
    Board("🛍 소비 트렌드", "consumer-growth", "consumer_growth.html", 30, consumer),
    Board("🔁 메모리 사이클", "memory-cycle", "memory_cycle.html", 30, memory),
    Board("🤖 휴머노이드", "humanoid", "humanoid.html", 200, _chain("humanoid", _hm)),
    Board("🎂 AI 5단", "humanoid", "ai_stack.html", 200, _chain("ai_stack", _st)),
    Board("🕸 에이전트 겹침", "humanoid", "agents.html", 200, _chain("agents", _ag)),
    Board("🏭 산업분석", "industry", "industry.html", 26, industry),
    Board("🆕 넣을까요?(새 업종·설명 갱신)", "industry", "industry.html", 24 * 9, asks),
    Board("🎙 컨콜", "calls", "calls.html", 50, calls),
    Board("📊 실적 발표 결과", "earn-results", "earnings_results.html", 26, results),
    Board("📑 분기실적분석", "quarter-report", "quarter_report.html", 30, quarters),
    Board("📑 분기실적분석 실시간(DART)", "quarter-live", "quarter_report.html", 70, quarters_live),
    Board("🎯 증권사 목표가", "targets", "targets.html", 26, targets),
    Board("🇪🇺 유럽 급등락·신고저", "highlow-scan", "", 110, europe),
    Board("🧪 실험실", "", "lab.html", 1e9, static),
    Board("💬 자료 질문", "", "ask.html", 1e9, questions),
    Board("🗓 거래일 달력", "", "", 1e9, calendars),
    Board("🔔 조건 알림·자동 요약", "watchlist-check", "", 1e9, alerts),
    Board("📰 Daily Byte 한국", "daily-byte", "daily_byte.html", 80, _brief("daily_byte_kr")),
    Board("📰 Daily Byte 미국", "us-market-daily", "daily_byte.html", 80, _brief("daily_byte_us")),
)


# ── 공통 판정 ──────────────────────────────────────────────────────
def _root() -> Path:
    from bot.archive import ARCHIVE_ROOT
    return ARCHIVE_ROOT


def _there(page: str) -> bool:
    """`trade/` 화면은 이 서버의 다른 폴더(수출입 쪽)에 있고 홈이 이어 준다."""
    if page.startswith("trade/"):
        from trade import export_flow as ef
        return (ef.db_path().parent / "dashboard" / page[6:]).is_file()
    return (_root() / page).is_file()


def _blob(page: str) -> dict:
    import re
    try:
        m = re.search(r"<script id='data' type='application/json'>(.*?)</script>", (_root() / page).read_text(encoding="utf-8"), re.S)
        return json.loads(m[1]) if m else {}
    except (OSError, ValueError):
        return {}


def timer(unit: str, facts=None) -> tuple[str, str]:
    """(판정, 말) — ok · bad · new(아직 한 번도 안 돎) · unknown(이 서버에서 못 물음)."""
    from bot.daily_kr_flow import service_failed, systemd_facts
    f = (facts or systemd_facts)(f"{unit}.timer", f"{unit}.service")
    if not f.get("ok"):
        return "unknown", "타이머 상태를 못 물었습니다"
    if f.get("t_LoadState") != "loaded" or f.get("t_ActiveState") != "active":
        return "bad", f"타이머가 꺼져 있습니다({f.get('t_LoadState')}/{f.get('t_ActiveState')}) — sudo systemctl enable --now {unit}.timer"
    nxt = f.get("t_NextElapseUSecRealtime") or "?"
    if (f.get("t_LastTriggerUSec") or "n/a") in ("n/a", "0"):
        return "new", f"첫 실행 전(다음 {nxt})"
    if service_failed(f):
        return "bad", f"마지막 실행이 실패로 끝났습니다({f.get('s_Result')}·종료 {f.get('s_ExecMainStatus')}) — {last_error(unit)}journalctl -u {unit} -n 60 --no-pager"
    return "ok", f"다음 실행 {nxt}"


def last_error(unit: str) -> str:
    """저널에서 읽은 실패 사유 한 줄(비밀값은 가린다). 못 읽으면 빈 글."""
    from bot.daily_kr_flow import error_lines, journal_tail
    try:
        lines, _why, _kind = journal_tail(f"{unit}.service", 80)
        own = [x for x in lines if "systemd[" not in x]
        return f"저널: {error_lines(own, 2)[-1].split(': ', 1)[-1][:220]} · " if own else ""
    except Exception:                                            # noqa: BLE001 — 사유를 못 읽어도 실패는 말한다
        return ""


def judge(b: Board, now: datetime, *, facts=None, page=None) -> tuple[str, str]:
    """(글리프, 한 줄)."""
    st, said = timer(b.timer, facts) if b.timer else ("ok", "타이머 없음")
    bad, info, new = [said] if st == "bad" else [], "", False
    try:
        at, info, more = b.probe(now)
        bad += more
        if at is None:
            bad.append("마지막 확인 시각이 없습니다")
        elif (h := (now - at).total_seconds() / 3600) > b.cap_h:
            bad.append(f"{h:.0f}시간째 갱신이 없습니다(상한 {b.cap_h:.0f}시간)")
    except FileNotFoundError:
        new, info = True, "아직 받은 자료가 없습니다"
    except LookupError as exc:
        new, info = True, str(exc).strip("'")
    except Exception as exc:                                     # noqa: BLE001 — 한 화면의 오류가 나머지 점검을 막지 않게
        bad.append(f"점검 도중 오류({type(exc).__name__}: {str(exc)[:80]})")
    if b.page and not (page or _there)(b.page):
        bad.append(f"화면 파일 {b.page} 이 없습니다")
    if bad:
        return "❌", f"{b.name} — " + " / ".join(bad) + (f" · {info}" if info else "")
    if new or st in ("new", "unknown"):
        return "❓", f"{b.name} — {info} · {said}"
    return "✅", f"{b.name} — {info} · {said}"


def claude_line(now_ts: float | None = None) -> tuple[str, str]:
    """구독 연결과 최근 이틀 호출의 성패."""
    from bot import claude_sub as cs
    if not cs.ready():
        return "❌", "Claude 구독 — 연결이 안 돼 있어 모두 Gemini(유료)가 대신합니다: cd ~/stock && .venv/bin/python -m bot.claude_sub --check"
    rows, lo = [], (now_ts or time.time()) - 2 * 86400
    try:
        with cs._ledger().open(encoding="utf-8", errors="replace") as fh:
            for x in deque(fh, 400):
                try:
                    r = json.loads(x)
                    if r["ts"] >= lo:
                        rows.append(r)
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    ok = sum(bool(r.get("ok")) for r in rows)
    if not rows:
        return "❓", "Claude 구독 — 연결돼 있습니다 · 최근 이틀 호출 없음"
    till = next((t for r in reversed(rows) if (t := cs.limited(r.get("why") or ""))), "")
    if till and not rows[-1].get("ok"):
        return "❌", f"Claude 구독 — 주간 한도가 찼습니다(풀리는 때 {till}). 그때까지 요약·질문은 Gemini(유료)가 대신하고, 산업분석의 새 소식 찾기는 쉬었다가 저절로 다시 합니다 · 최근 이틀 {len(rows)}번 가운데 {ok}번 성공 · 많이 쓴 작업: " + " / ".join(x.split(" · 입력")[0] for x in cs.usage_lines(7)[:3])
    cap = sum(bool(cs.limited(r.get("why") or "")) for r in rows if not r.get("ok"))
    why = Counter(re.sub(r"\s+", " ", str(r.get("why") or "사유 기록 없음"))[:80] for r in rows if not r.get("ok") and not cs.limited(r.get("why") or ""))
    said = f"Claude 구독 — 최근 이틀 {len(rows)}번 가운데 {ok}번 성공" + (f" · 한도가 찼을 때 {cap}번(지금은 풀렸습니다. 그동안은 Gemini 가 대신했습니다 — 유료)" if cap else "")
    said += f" · 그 밖의 실패 {sum(why.values())}번: " + " / ".join(f"{k} {v}번" for k, v in why.most_common(2)) if why else ""
    return ("✅" if ok * 2 >= len(rows) - cap else "❌"), said


def listed_line() -> tuple[str, str]:
    """목록에 상장이 끝난 회사가 남아 있나."""
    from bot import listing, targets
    try:
        con = _ro(targets.db_path())
        try:
            bad, skip, n = listing.gone(con)
        finally:
            con.close()
    except (FileNotFoundError, sqlite3.OperationalError):
        return "❓", "상장 여부 — 전 종목 시세를 아직 받지 않았습니다"
    end, halt, unsure = listing.sort_out(bad)
    kept = f" · 거래정지 {len(halt)}곳은 상장이 그대로라 남겨 둠: {' · '.join(halt)}" if halt else ""
    kept += f" · 거래정지인지 상장이 끝났는지 못 가른 {len(unsure)}곳(종목 상태 표를 못 받음): {' · '.join(unsure)}" if unsure else ""
    if end:
        return "❌", f"상장 여부 — 상장이 끝난 것으로 보이는 회사 {len(end)}곳: {' · '.join(end)} — 목록에서 빼거나 합병된 회사로 바꿀 것{kept}"
    if unsure:
        return "❓", f"상장 여부 — {n:,}곳 확인{kept}"
    if skip:
        return "❓", f"상장 여부 — {n:,}곳 확인, 시세 표가 덜 와서 판정하지 않은 시장: {' · '.join(skip)}{kept}"
    return "✅", f"상장 여부 — 한국·미국 회사 {n:,}곳 가운데 상장이 끝난 곳 없음(일본·유럽 등은 대조할 표가 없음){kept}"


def yahoo_line() -> tuple[str, str]:
    """서버의 yfinance 가 야후의 새 항목 이름을 읽는 판인가 — 옛 판이면 해외 총매출·EPS 가 오류 없이 빈다(2026-12-31)."""
    from bot.abroad_quarters import yf_old
    v = yf_old()
    return ("❌", f"야후 라이브러리: yfinance {v} 은 총매출·EPS 를 빈칸으로 읽습니다 — `cd ~/stock && .venv/bin/pip install -U 'yfinance>=1.9.0'` 뒤 봇 재시작") if v else ("✅", "야후 라이브러리: 총매출을 읽는 판")


def main() -> int:
    now = datetime.now(KST)
    print(f"# new_boards_audit v{VER} · {now:%Y-%m-%d %H:%M} KST · 읽기 전용")
    got = [judge(b, now) for b in BOARDS] + [listed_line(), claude_line(), yahoo_line()]
    for g, s in got:
        print(g, s)
    n = {g: sum(x == g for x, _s in got) for g in ("✅", "❓", "❌")}
    print(f"모두 {len(got)}개 — 정상 {n['✅']} · 판정 보류 {n['❓']} · 고칠 것 {n['❌']}")
    return int(n["❌"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
