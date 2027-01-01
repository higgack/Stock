"""🆕 넣을까요? — 숫자로 도는 화면이 쓰는 목록(사용자 2027-01-01 "CPI, PPI, 유동성보드도 적용되는거지? … ETF 들 새로 생기는것들도 … 볼린저밴드도 유효한 종목들 기반인가도").

  · fred  PPI·CPI·유동성 보드의 지표. 새 지표는 AI 가 찾고 세인트루이스 연은에 **그 번호가 있고 지금도 발표되는지** 물어 맞는 것만 묻는다. 발표가 멈춘 지표는 우리가 재서 빼자고 묻는다.
  · econ  경제 캘린더의 지표와 메가테크 실적. AI 는 연은의 지표 번호만 내고, 어느 발표에 실리는지·다음 발표일이 있는지는 연은에 물어 맞는 것만 묻는다. 일정이 끊긴 지표는 우리가 재서 묻는다.
  · etf   Breadth 전략·시장타이밍 시장 폭·국가별 섹터종목이 쓰는 섹터 ETF 와 홍콩 섹터 묶음. 새 ETF 는 시세가 120거래일 넘게 있고 이미 있는 ETF 와 거의 똑같이 움직이지 않을 때만. 시세가 끊긴 ETF 는 우리가 재서 묻는다.
  · eu    유럽 대형주 목록(볼린저·심리지도·섹터혼합·급등락·신고저). 트레이딩뷰의 유럽 전 종목과 견줘 새로 커진 회사와 사라진 회사를 찾는다. AI 를 쓰지 않는다.
나머지 나라의 종목 목록은 지수 구성종목·거래소 상장 목록을 주기적으로 다시 받아 스스로 바뀐다. 저장·버튼·되돌리기는 `bot.ideas` 그대로다.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime

log = logging.getLogger("bot.ideas_data")

FRED_PAGES = {"ppi": ("PPI", "ppi.html"), "cpi": ("CPI", "cpi.html"), "liq": ("유동성", "liquidity.html")}
PAGES = {"fred": tuple(p for _n, p in FRED_PAGES.values()), "etf": ("breadth_strategy.html", "market_timing.html", "sector_stocks.html"), "eu": ("bollinger.html", "sentiment_map.html", "sector_mix.html"), "econ": ("econ_calendar.html",)}
OLD = 6                                # 이만큼(달) 새 값이 없으면 빼자고 묻는다. 분기 지표는 두 배
SAME = .97                             # 하루 등락이 이만큼 같이 움직이면 같은 ETF 로 본다
BIG_EU = 400                           # 유럽에서 시가총액이 이 안에 드는 회사를 넣자고 묻는다
AT_ONCE = 8                            # 한 번에 묻는 수


# ── 화면에 상자 끼우기 ───────────────────────────────────────────────
_MARK = ("<!--ideas-->", "<!--/ideas-->")


def css() -> str:
    """이 화면들은 글자색 이름(--fg)이 달라 바깥 글자색을 물려받게 한다."""
    from bot.ideas import CSS
    return "<style>" + CSS.replace("var(--text)", "inherit").replace("var(--row,var(--border))", "var(--border)") + "</style>"


def box(key: str, page: str = "") -> str:
    """'넣을까요?' 상자. 기록을 못 읽어도 본 화면은 그린다."""
    from bot.ideas import panel
    try:
        only = next((k for k, (_n, p) in FRED_PAGES.items() if p == page), "")
        return _MARK[0] + css() + panel(key, only=(lambda r: r.get("sub") == only) if only else None) + _MARK[1]
    except Exception:                                           # noqa: BLE001 — 곁들이가 보드를 지우지 않는다
        log.exception("ideas_data: %s 상자를 못 그렸습니다", key)
        return _MARK[0] + _MARK[1]


def repaint(key: str) -> None:
    """저장된 화면에서 상자만 바꿔 끼운다 — 보드를 통째로 다시 그리면 바깥에 수십 번 물어야 해 단추가 한참 멈춘다."""
    import os

    from bot.archive import ARCHIVE_ROOT
    for page in PAGES[key]:
        p = ARCHIVE_ROOT / page
        try:
            h = p.read_text(encoding="utf-8")
        except OSError:
            continue
        a, b = h.find(_MARK[0]), h.find(_MARK[1])
        if a < 0 or b < a:
            continue
        tmp = p.with_name(f"{page}.{os.getpid()}.tmp")
        tmp.write_text(h[:a] + box(key, page) + h[b + len(_MARK[1]):], encoding="utf-8")
        os.replace(tmp, p)


# ── CPI·PPI·유동성 ───────────────────────────────────────────────────
def _lists() -> dict[str, list]:
    from bot import fred_boards_catalog as fc
    return {"ppi": fc.PPI_SERIES, "cpi": fc.CPI_SERIES, "liq": fc.LIQ_SERIES}


def fred_have() -> dict[str, str]:
    return {s["id"]: f"{FRED_PAGES[b][0]} · {s.get('cat') or s.get('category')} · {s['name']}" for b, xs in _lists().items() for s in xs}


# 유동성 점수와 순유동성을 만드는 지표 — 빼면 계산이 무너져 묻지 않는다
KEEP_FRED = frozenset(("WALCL", "WTREGEN", "RRPONTSYD", "WRESBAL", "M2SL", "TOTBKCR", "BAMLH0A0HYM2", "NFCI", "VIXCLS", "T10Y3M"))


def cats() -> str:
    return " / ".join(f"{b}: {', '.join(dict.fromkeys(s.get('cat') or s.get('category') for s in xs))}" for b, xs in _lists().items())


def _months(day: str, today: date) -> int:
    return (today.year - int(day[:4])) * 12 + today.month - int(day[5:7])


def fred_make(x: dict, *, meta=None, today: date | None = None) -> tuple:
    from bot.ideas import now_kst
    from bot.ideas_more import _s
    if meta is None:
        from bot.fred_client import fetch_series_meta as meta
    b, sid = str(x.get("board")), str(x.get("id") or "").strip().upper()
    xs = _lists().get(b)
    if xs is None or not re.fullmatch(r"[A-Z0-9]{3,30}", sid) or sid in fred_have():
        raise ValueError(f"보드나 번호가 안 맞거나 이미 있는 지표({sid})")
    cat = _s(x, "cat", 2, 40)
    if cat not in {s.get("cat") or s.get("category") for s in xs}:
        raise ValueError(f"없는 분류({cat})")
    name = _s(x, "name", 3, 60)
    m = meta(sid)
    if not m:
        raise ValueError(f"세인트루이스 연은에 없는 번호({sid})")
    today = today or now_kst().date()
    f, end = str(m.get("frequency_short") or ""), str(m.get("observation_end") or "")
    if b != "liq" and f != "M":
        raise ValueError(f"달마다 나오는 지표가 아님({f})")
    if not re.match(r"\d{4}-\d{2}", end) or _months(end, today) > (8 if f == "Q" else 3) or f not in ("D", "W", "BW", "M", "Q"):
        raise ValueError(f"지금 발표되지 않는 지표(마지막 {end or '모름'})")
    if _months(str(m.get("observation_start") or end), today) < 36:
        raise ValueError("세 해 치 값이 안 됨")
    if b == "liq":
        s = {"id": sid, "name": name, "category": cat, "unit": str(m.get("units_short") or "")[:16], "desc": _s(x, "desc", 6, 160), "interpret": _s(x, "interpret", 10, 400), "how_to_read": _s(x, "read", 10, 300), "kr_impact": _s(x, "kr", 6, 300),
             "is_rate": "%" in str(m.get("units_short") or "")} | ({"freq": "Q"} if f == "Q" else {})
        if s["is_rate"]:
            s["unit"] = "%"
    else:
        s = {"id": sid, "name": name, "cat": cat, "stocks": _s(x, "stocks", 6, 200)}
    return sid, f"{FRED_PAGES[b][0]} › {name} — {str(m.get('title') or '')[:90]} ({sid}, 마지막 {end[:7]})", {"b": b, "s": s}, []


def fred_auto(now: datetime, *, hist=None) -> list[dict]:
    """새 값이 끊긴 지표. 보드가 열두 달이면 스스로 숨기지만 목록에는 남아 계속 묻는다 — 그것까지 정리한다."""
    from bot.fred_boards import _HIST_TTL_H, _PPI_START, _alt_history
    if hist is None:
        from bot.fred_client import fetch_history

        def hist(s):
            return _alt_history(s["src"]) if s.get("src") else fetch_history(s["id"], _PPI_START, ttl_hours=max(_HIST_TTL_H, 24))
    out, n, none = [], 0, 0
    for b, xs in _lists().items():
        for s in xs:
            if s["id"] in KEEP_FRED:
                continue
            n += 1
            h = hist(s) or []
            if not h:
                none += 1
                continue                                        # 못 받은 것과 없어진 것을 여기서 못 가른다 — 아래에서 따로 센다
            age, lim = _months(str(h[-1][0]), now.date()), OLD * (2 if s.get("freq") == "Q" else 1)
            if age >= lim:
                out.append({"op": "drop", "key": s["id"], "n": fred_have()[s["id"]][:80], "w": f"마지막 값이 {str(h[-1][0])[:7]} 로 {age}개월째 새 값이 없습니다. 발표가 멈춘 것으로 보입니다.", "sub": b, "age": age})
    if n and none > n * .2:
        raise LookupError(f"지표 {n}개 가운데 {none}개를 못 받아 판정하지 않음")
    return sorted(out, key=lambda r: -r.pop("age"))[:AT_ONCE]


def fred_sub(key: str, data: dict) -> str:
    return data.get("b") or next((b for b, xs in _lists().items() if any(s["id"] == key for s in xs)), "")


def fred_full() -> None:
    """넣거나 뺀 뒤 보드를 다시 그린다(뒤에서 돈다 — 원천에 여러 번 묻는다)."""
    from bot.fred_boards import regenerate_fred_boards
    regenerate_fred_boards()


# ── 경제 캘린더 ──────────────────────────────────────────────────────
ECON_GROUPS = ("미국 5거래일 변동성", "정책민감도", "경기침체 조기경보")
_LAG = {"W": 3, "BW": 5, "M": 15, "Q": 25}                   # 관측 기간과 발표 사이의 최소 날수 — 발표 당시 값을 못 받을 때만 쓴다


def econ_have() -> dict[str, str]:
    from bot import econ_calendar as ec
    return {r["key"]: f"{r['label']} · {r.get('series') or ec._SERIES_FOR_ACTUAL.get(r['key']) or '값 없음'}" for r in ec.releases()} | {f"실적 {t}": f"메가테크 실적일 · {t}" for t in ec.watchlist()}


def econ_make(x: dict, *, meta=None, release=None, dates=None, today: date | None = None) -> tuple:
    from datetime import timedelta

    from bot import econ_calendar as ec
    from bot import fred_client as fc
    from bot.ideas import now_kst
    from bot.ideas_more import _firms, _s, _show
    if x.get("cos"):
        ok, bad = _firms(x)
        if len(ok) != 1 or not re.fullmatch(r"[A-Z]{1,5}", ok[0]["tk"]) or ok[0]["tk"] in ec.watchlist():
            raise ValueError(f"미국 상장사 한 곳이 아니거나 이미 있는 회사({', '.join(bad) or '형식'})")
        t = ok[0]["tk"]
        return f"실적 {t}", f"메가테크 실적일 › {ok[0]['n']}({t})", {"tk": t}, _show(ok)
    sid = str(x.get("id") or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{3,30}", sid) or sid in {r.get("series") or ec._SERIES_FOR_ACTUAL.get(r["key"]) for r in ec.releases()}:
        raise ValueError(f"번호가 안 맞거나 이미 있는 지표({sid})")
    name, gs = _s(x, "name", 2, 30), [g for g in x.get("groups") or () if g in ECON_GROUPS]
    if not gs:
        raise ValueError("분류가 없음")
    m, rel = (meta or fc.fetch_series_meta)(sid), (release or fc.fetch_series_release)(sid)
    if not m or not rel:
        raise ValueError(f"세인트루이스 연은에 없는 번호({sid})")
    f = str(m.get("frequency_short") or "")
    if f not in _LAG:
        raise ValueError(f"정해진 날 발표하는 지표가 아님({f})")
    today = today or now_kst().date()
    ds = (dates or fc.fetch_release_dates)(int(rel["id"]), (today - timedelta(days=60)).isoformat(), (today + timedelta(days=180)).isoformat())
    gap = 4 if f in ("W", "BW") else 10
    if len(ds) < 2 or not any(d >= today.isoformat() for d in ds) or not ec._is_plausible_release_cadence(ds, min_avg_gap_days=gap):
        raise ValueError(f"다음 발표일이 없거나 날마다 나오는 묶음({rel.get('name')} · {len(ds)}일)")
    r = {"key": f"x_{sid.lower()}", "label": f"🆕 {name}", "search": str(rel.get("name") or ""), "rid": int(rel["id"]), "series": sid, "groups": gs, "min_avg_gap_days": gap, "actual_min_lag_days": _LAG[f],
         "is_rate": "%" in str(m.get("units_short") or "")}
    nxt = next(d for d in ds if d >= today.isoformat())
    return r["key"], f"{name} — {str(m.get('title') or '')[:80]} ({sid}, 다음 발표 {nxt})", {"r": r}, []


def econ_auto(now: datetime, *, find=None, dates=None) -> list[dict]:
    """발표 일정이 끊긴 지표. 지금은 화면이 그런 카드를 말없이 숨긴다."""
    from datetime import timedelta

    from bot import econ_calendar as ec
    from bot import fred_client as fc
    find, dates = find or fc.find_release_id, dates or fc.fetch_release_dates
    a, z, out, rs = (now.date() - timedelta(days=130)).isoformat(), (now.date() + timedelta(days=180)).isoformat(), [], ec.releases()
    for r in rs:
        rid = r.get("rid") or find(r["search"])
        if not (rid and dates(rid, a, z)):
            out.append({"op": "drop", "key": r["key"], "n": r["label"], "w": "넉 달 전부터 여섯 달 뒤까지 발표 일정이 하나도 없습니다. 발표가 멈췄거나 이름이 바뀐 것으로 보입니다. 지금도 화면에는 나오지 않습니다."})
    if len(out) > len(rs) * .3:
        raise LookupError(f"지표 {len(rs)}개 가운데 {len(out)}개의 일정을 못 받아 판정하지 않음")
    return out


def econ_full() -> None:
    from bot.econ_calendar import regenerate_econ_calendar
    regenerate_econ_calendar()


# ── 섹터 ETF ─────────────────────────────────────────────────────────
LAND = {"KR": "한국", "US": "미국", "CN_A": "중국", "EU": "유럽", "HK": "홍콩"}
_ETF_TK = {"US": r"XL[A-Z]{1,3}", "CN_A": r"[0135]\d{5}\.(?:SS|SZ)", "EU": r"[A-Z0-9]{3,5}\.DE"}


def etf_have() -> dict[str, str]:
    from bot import breadth_sectors as bs
    out = {f"{m}:{t}": f"{LAND[m]} 섹터 ETF · {n}" for m in ("KR", "US", "CN_A", "EU") for t, n in bs.sectors(m).items()}
    return out | {f"HK:{g}": f"홍콩 섹터 묶음 {g} — {cs}" for g, cs in bs.hongkong().items()}


def _series(t: str) -> list[dict]:
    from bot.market_timing import fetch_index_history
    return fetch_index_history(t, 400)


def _moves(rows: list[dict]) -> dict[str, float]:
    c = [(r["date"], float(r["close"])) for r in rows if r.get("close")]
    return {d: b / a - 1 for (_x, a), (d, b) in zip(c, c[1:]) if a}


def _alike(a: dict[str, float], b: dict[str, float]) -> float | None:
    import statistics
    ds = sorted(set(a) & set(b))[-120:]
    if len(ds) < 60:
        return None
    try:
        return statistics.correlation([a[d] for d in ds], [b[d] for d in ds])
    except statistics.StatisticsError:
        return None


def etf_make(x: dict, *, series=None, today: date | None = None) -> tuple:
    from bot import breadth_sectors as bs
    from bot.ideas import now_kst
    from bot.ideas_more import _firms, _s, _show
    from bot.krx_code import is_krx_code
    series, m = series or _series, str(x.get("land"))
    if m == "HK":
        g = str(x.get("group"))
        ok, bad = _firms(x)
        if g not in bs.HK or len(ok) != 1 or not re.fullmatch(r"\d{4}\.HK", ok[0]["tk"]):
            raise ValueError(f"묶음이나 회사가 안 맞음({', '.join(bad) or g})")
        code = ok[0]["tk"][:4]
        if any(code in cs.split() for cs in bs.hongkong().values()):
            raise ValueError("이미 어느 묶음에 있는 회사")
        return f"HK:{g}/{code}", f"홍콩 › {g} 묶음에 {ok[0]['n']}({code})", {"land": "HK", "group": g, "code": code}, _show(ok)
    t, n = str(x.get("tk") or "").strip().upper(), _s(x, "name", 2, 16)
    good = t.endswith(".KS") and is_krx_code(t[:-3]) if m == "KR" else m in _ETF_TK and re.fullmatch(_ETF_TK[m], t)
    if not good or f"{m}:{t}" in etf_have():
        raise ValueError(f"나라·코드가 안 맞거나 이미 있는 ETF({m} {t})")
    if n in bs.sectors(m).values():                             # 섹터 이름으로 묶어 세는 곳이 있어 같은 이름 둘은 하나를 덮는다
        raise ValueError(f"이미 있는 업종 이름({n})")
    rows = series(t)
    today = today or now_kst().date()
    if len(rows) < 120 or (today - date.fromisoformat(str(rows[-1]["date"])[:10])).days > 14:
        raise ValueError(f"시세가 모자람({len(rows)}일, 마지막 {rows[-1]['date'] if rows else '없음'})")
    mine = _moves(rows)
    for o, on in bs.sectors(m).items():
        if (r := _alike(mine, _moves(series(o)))) is not None and r >= SAME:
            raise ValueError(f"이미 있는 {on}({o})과 거의 똑같이 움직임({r:.2f})")
    return f"{m}:{t}", f"{LAND[m]} › {n}({t.partition('.')[0]})", {"land": m, "tk": t, "name": n, "days": len(rows)}, []


def etf_code(x: dict) -> str:
    """원문에 함께 나와야 하는 글자 — 이름과 코드를 AI 가 짝지어 지어내지 못하게."""
    return str(x.get("tk") or "").partition(".")[0]


def etf_draw() -> None:
    repaint("etf")


def etf_auto(now: datetime, *, series=None) -> list[dict]:
    from bot import breadth_sectors as bs
    series, out, none, n = series or _series, [], 0, 0
    for m in ("KR", "US", "CN_A", "EU"):
        for t, nm in bs.sectors(m).items():
            n += 1
            rows = series(t)
            if not rows:
                none += 1
                continue
            gap = (now.date() - date.fromisoformat(str(rows[-1]["date"])[:10])).days
            if gap > 21:
                out.append({"op": "drop", "key": f"{m}:{t}", "n": f"{LAND[m]} 섹터 ETF · {nm}({t.partition('.')[0]})", "w": f"마지막 시세가 {rows[-1]['date']} 로 {gap}일째 새 값이 없습니다. 상장이 끝났거나 이름이 바뀐 것으로 보입니다."})
    if n and none > n * .2:
        raise LookupError(f"ETF {n}개 가운데 {none}개의 시세를 못 받아 판정하지 않음")
    return out[:AT_ONCE]


# ── 유럽 대형주 ──────────────────────────────────────────────────────
def eu_draw() -> None:
    from bot import eu_universe
    eu_universe.refresh()
    repaint("eu")


_COUNTRIES = ("germany", "uk", "france", "netherlands", "switzerland", "sweden", "italy", "spain", "denmark", "finland", "norway", "belgium", "austria", "ireland", "portugal", "poland")
_KIND = re.compile(r"[\s,.]*\b(class [a-z]|pref|registered|bearer|partizipsch|temp|sponsored|adr|depositary receipts?)\b.*$", re.I)


def eu_have() -> dict[str, str]:
    from bot.eu_universe import ALL
    return {t: f"{n} · {i}" for t, (n, i) in ALL.items()}


def _eu_rows() -> list[dict]:
    """[{"s": 기호, "n": 이름, "i": 업종, "cap": 시가총액(달러), "ex": 거래소}] — 본국에 상장한 유럽 보통주, 큰 순서로."""
    import requests

    from bot import eu_sectors as es
    from bot import tv_scanner as tv
    r = requests.post("https://scanner.tradingview.com/global/scan", headers=tv._HEADERS, timeout=tv._TIMEOUT, json={
        "markets": list(_COUNTRIES), "symbols": {"query": {"types": []}, "tickers": []}, "columns": ["description", "industry", "market_cap_basic"],
        "filter": [{"left": "is_primary", "operation": "equal", "right": True}, {"left": "exchange", "operation": "in_range", "right": sorted(set(es.EX.values()))}, {"left": "type", "operation": "equal", "right": "stock"}],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"}, "range": [0, 1500]})
    r.raise_for_status()
    return [{"s": x["s"], "n": x["d"][0], "i": x["d"][1], "cap": x["d"][2] or 0} for x in r.json().get("data") or []]


def _eu_alive(tks: list[str]) -> dict[str, str]:
    """{우리 종목: 회사 이름} — 트레이딩뷰가 지금 시세를 주는 것만."""
    import requests

    from bot import eu_sectors as es
    from bot import tv_scanner as tv
    sym = {es.tv_symbol(t): t for t in tks}
    r = requests.post("https://scanner.tradingview.com/global/scan", headers=tv._HEADERS, timeout=tv._TIMEOUT, json={"symbols": {"tickers": list(sym)}, "columns": ["description", "close"]})
    r.raise_for_status()
    return {sym[x["s"]]: x["d"][0] for x in r.json().get("data") or [] if x["s"] in sym and x["d"][1]}


_TAIL = {"XETR": "DE", "LSE": "L", "BME": "MC", "MIL": "MI", "OMXSTO": "ST", "OMXCOP": "CO", "OMXHEX": "HE", "OSL": "OL", "VIE": "VI", "GPW": "WA", "SIX": "SW"}


def yahoo(sym: str) -> str:
    """트레이딩뷰 기호 → 야후 표기. 유로넥스트는 나라를 알 수 없어 '' (호출부가 후보를 물어본다)."""
    ex, _, s = sym.partition(":")
    return f"{s.rstrip('.').replace('_', '-').replace('.', '-')}.{_TAIL[ex]}" if ex in _TAIL else ""


def _euronext(s: str, *, get=None) -> str:
    """유로넥스트 종목의 야후 꼬리 — 다섯 거래소를 실제로 물어 시세가 오는 것 하나."""
    if get is None:
        from bot.eu_universe import _download as get
    px, _bad = get([f"{s.replace('_', '-')}.{x}" for x in ("PA", "AS", "BR", "LS", "IR")])
    return max(px, key=lambda t: float((px[t]["Close"] * px[t]["Volume"]).tail(20).sum()), default="")


def _base(n: str) -> str:
    from bot.chain_map import squash
    return squash(_KIND.sub("", n or ""))


def eu_auto(now: datetime, *, rows=None, alive=None, tail=None, names=None) -> list[dict]:
    from bot.eu_sectors import MAP
    from bot.eu_universe import ALL
    from bot.index_members import _IND
    xs, live = (rows or _eu_rows)(), (alive or _eu_alive)(list(ALL))
    if len(xs) < BIG_EU or len(live) < len(ALL) * .9:
        raise LookupError(f"트레이딩뷰가 일부만 줌(전체 {len(xs)}곳, 우리 목록 {len(live)}/{len(ALL)}곳)")
    out = [{"op": "drop", "key": t, "n": f"{ALL[t][0]}({t})", "w": "거래소 시세에서 사라졌습니다. 인수됐거나 상장이 끝난 것으로 보입니다."} for t in ALL if t not in live][:AT_ONCE]
    from bot import eu_sectors as es
    mine, have = {_base(n) for n in live.values()}, {es.tv_symbol(t) for t in ALL}
    ind = {**{i: k for k, (_s, i) in reversed(MAP.items())}, **_IND}
    new = []
    for k, x in enumerate(xs[:BIG_EU], 1):
        b = _base(x["n"])
        if x["s"] in have or b in mine or (i := ind.get(x["i"])) not in MAP:
            continue
        mine.add(b)
        t = yahoo(x["s"]) or (tail or _euronext)(x["s"].partition(":")[2])
        if t and t not in ALL:
            new.append((t, x, i, k))
        if len(new) >= AT_ONCE:
            break
    if names is None:
        from bot.chart_translate import translate_names_kr as names
    ko = names([(t, x["n"]) for t, x, _i, _k in new]) if new else {}
    return out + [{"op": "add", "key": t, "n": f"{ko.get(t) or x['n']}({t}) · {i}", "w": f"시가총액 {x['cap'] / 1e8:,.0f}억 달러로 유럽 약 {k}번째인데 우리 목록에 없습니다.", "data": {"tk": t, "n": ko.get(t) or x["n"], "i": i}} for t, x, i, k in new]
