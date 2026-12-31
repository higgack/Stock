"""네이버가 제대로 주지 않는 선물 시세 — 미국 CME 거래소(지수선물 4 · 원자재 9) · 팔라듐 · 알루미늄 · 두바이유 · 달러지수.

2026-12 중순부터 네이버가 이 거래소 상품만 값을 갱신하지 않는다 — 지수선물은 빈 응답, 원자재 9종은 이력이 401 이고 등락이 0 으로 고정돼
옛 값이 그대로 남았다(구리 카드 6.31 vs 야후 일봉 5.5 안팎, 사용자 2026-12-31 캡처). 브렌트·니켈·면화처럼 다른 거래소 상품은 멀쩡하다.
알루미늄은 다른 병이다: 네이버의 `AA` 는 거래가 거의 없는 **알루미늄 합금**이라 2,820 에 고정돼 있었다(런던 알루미늄은 2,514.6 — 2027-01-01 실측). 그래서 늘 갈아 끼우고,
못 받으면 합금 값을 보여 주지 않고 비운다. 두바이유는 네이버가 하루 한 번 주는 현물 값이라 등락이 0 인 날만 다음 달 선물로 바꾼다.
트레이딩뷰(10~30분 지연) → 야후 일봉 → 마지막으로 받은 값(사흘 안) 순으로 찾고, 어느 것인지 `src` 로 말한다.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

log = logging.getLogger("bot.cme_quotes")
KST = timezone(timedelta(hours=9))
URL = "https://scanner.tradingview.com/global/scan"      # 선물과 달러지수를 한 번에
CODES: dict[str, tuple[str, str | None]] = {  # 네이버 코드 → (트레이딩뷰 연속 선물, 야후)
    "CL": ("NYMEX:CL1!", "CL=F"), "NG": ("NYMEX:NG1!", "NG=F"), "GC": ("COMEX:GC1!", "GC=F"), "SI": ("COMEX:SI1!", "SI=F"), "HG": ("COMEX:HG1!", "HG=F"),
    "ZC": ("CBOT:ZC1!", "ZC=F"), "ZS": ("CBOT:ZS1!", "ZS=F"), "ZW": ("CBOT:ZW1!", "ZW=F"), "HE": ("CME:HE1!", "HE=F"),
    "EScv1": ("CME_MINI:ES1!", "ES=F"), "YMcv1": ("CBOT_MINI:YM1!", "YM=F"), "NQcv1": ("CME_MINI:NQ1!", "NQ=F"), "RTYcv1": ("CME_MINI:RTY1!", "RTY=F"),
    "PA": ("NYMEX:PA1!", "PA=F"), "AA": ("LME:AH1!", "ALI=F"), "DXY": ("TVC:DXY", "DX-Y.NYB"), "DCB": ("ICEEUR:DBI", None)}      # DBI 는 다음 달 계약을 붙인다(연속 선물이 끝난 계약에 머문다)
ALWAYS = ("AA",)                                     # 네이버 값이 있어도 갈아 끼운다
_FILE = "cme_quotes.json"
TTL, COOL, KEEP = 60, 300, 3 * 86400                 # 값을 믿는 시간 · 실패한 원천을 다시 묻기까지 · 마지막 값을 쓰는 한도
_FAIL: dict[str, float] = {}


def _tv() -> dict:
    import requests

    from bot.tv_scanner import _HEADERS
    now = datetime.now(timezone.utc)
    y, m = divmod(now.year * 12 + now.month, 12)      # 다음 달 계약 — 그달 계약은 달이 끝나기 전에 멈춘다
    sym = {c: a + ("FGHJKMNQUVXZ"[m] + str(y) if c == "DCB" else "") for c, (a, _b) in CODES.items()}
    r = requests.post(URL, headers=_HEADERS, timeout=(6, 12), json={
        "symbols": {"tickers": list(sym.values()), "query": {"types": []}}, "columns": ["close", "change", "change_abs", "update_mode"]})
    r.raise_for_status()
    got = {x["s"]: x["d"] for x in r.json().get("data") or []}
    out = {}
    for c, s in sym.items():
        v, p, a, mode = ([*(got.get(s) or []), *[None] * 4])[:4]
        late = str(mode or "").rpartition("_")[2]
        if v and a is not None:
            out[c] = {"close": float(v), "prev": float(v) - float(a), "change": float(a), "pct": float(p) if p is not None else 0.0, "src": "트레이딩뷰" + (" 선물" if c == "DCB" else "") + (f", {int(late) // 60}분 지연" if late.isdigit() else "")}
    return out


def _yf() -> dict:
    from bot.finviz_client import yf_paused
    if yf_paused():
        return {}
    from bot.market_overview import _yf_etf_quotes
    got = _yf_etf_quotes([y for _t, y in CODES.values() if y])
    return {c: {"close": r["close"], "prev": r["prev_close"], "change": r["change"], "pct": r["pct"], "src": "야후 일봉"} for c, (_t, y) in CODES.items() if y and (r := got.get(f"nve:{y}"))}


def quotes(*, clock=time.time, steps=None) -> dict[str, dict]:
    """{코드: {close, prev, change, pct, src, _at}} — 못 받은 코드는 없다."""
    from bot.finviz_client import _cache_write, _cached
    now = clock()
    old = _cached(_FILE, ttl=KEEP)
    old = old if isinstance(old, dict) else {}
    if old and all(now - float((old.get(c) or {}).get("_at") or 0) < TTL for c in CODES):
        return old
    out: dict = {}
    for name, fn in steps or (("트레이딩뷰", _tv), ("야후", _yf)):
        if len(out) == len(CODES) or 0 <= now - _FAIL.get(name, 0) < COOL:
            continue
        try:
            got = fn()
        except Exception as exc:                                     # noqa: BLE001 — 한 원천이 막혀도 다음으로
            log.warning("cme_quotes: %s 실패(%s: %s)", name, type(exc).__name__, str(exc)[:120])
            got = {}
        if not got:
            _FAIL[name] = now
        for c, r in got.items():
            out.setdefault(c, {**r, "_at": now})
    for c, r in old.items():
        if c in CODES and c not in out and now - float(r.get("_at") or 0) < KEEP:
            t = datetime.fromtimestamp(float(r["_at"]), KST)
            out[c] = {**r, "src": r["src"] if now - r["_at"] < 900 else f"마지막으로 받은 값 {t:%m-%d %H:%M}"}
    if out:
        _cache_write(_FILE, {c: {**r, "src": (old.get(c) or r)["src"] if str(r["src"]).startswith("마지막") else r["src"]} for c, r in out.items()})
    return out


def patch(recs: dict, codes=None) -> dict:
    """네이버 결과에서 값이 없거나 등락이 0 으로 멈춘 것(과 `ALWAYS`)만 바꿔 끼운다."""
    need = [c for c in (codes or recs) if c in CODES and (c in ALWAYS or not (recs.get(c) or {}).get("change"))]
    if need:
        q = quotes()
        for c in need:
            if c in q:
                recs[c] = {**(recs.get(c) or {}), **q[c]}
            elif c in ALWAYS:
                recs.pop(c, None)
    return recs


if __name__ == "__main__":       # cd ~/stock && .venv/bin/python -m bot.cme_quotes
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _q = quotes()
    for _c in CODES:
        _r = _q.get(_c)
        print(f"{'✅' if _r else '❌'} {_c:7} " + (f"{_r['close']:,.2f} ({_r['pct']:+.2f}%) {_r['src']}" if _r else "못 받음"))
