"""🏭 상장사 공장이 어느 시·군·구에 있나 — 사업보고서 본문에서 읽는다(사용자 2026-12-25).

관세청 지역 수출은 '제조장소 우편번호' 기준이라, 그 지역에 공장이 있는 회사를 알면 어느 회사 물량인지 좁힐 수 있다.
회사 이름과 공장 위치를 손으로 적지 않는다 — DART 사업보고서에 적힌 주소·사업장 이름에서 뽑고, **그 문장을 근거로
함께 남긴다**. 본사는 DART 기업개황의 주소다. 무료, AI 0.

못 보는 축: 보고서에 주소가 없거나 '국내 공장' 으로만 적은 회사 · 비상장 자회사·협력사 공장 · 여러 회사가 있는
지역에서 누구 몫인지(지역 금액은 회사별로 나뉘지 않는다).

  cd ~/stock-trade && .venv/bin/python -m trade.factory_sites --why 삼양식품     # 읽기 전용: 뽑힌 지역과 근거 문장
  cd ~/stock-trade && .venv/bin/python -m trade.factory_sites --sync
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from trade.export_catalog import ITEMS
from trade.export_regions import METRO, SIDO_FULL, _LONG, region_id

log = logging.getLogger("trade.factory_sites")
KST = timezone(timedelta(hours=9))
KEEP_DAYS = 80                      # 정기보고서는 분기마다 나온다
RETRY_DAYS = 3                      # 못 받은 회사는 이만큼 뒤에 다시
MAX_SITES = 14
# '공장' 임을 말하는 낱말 — 주소 앞뒤에 이 말이 있어야 공장으로 본다(본사·영업소·연구소 주소를 거른다)
_WORK = r"(?:공장|생산|제조|사업장|캠퍼스|조선소|제철소|제련소|플랜트|야드|정유|FAB|Fab|팹)"
_SITE = r"(?:공장|사업장|캠퍼스|조선소|제철소|제련소|플랜트)"
_OFFICE = re.compile(r"본사|본점|연구소|연구원|영업소|영업본부|지점|사무소|사무실|R&D|물류|대표이사")
_SIDO = "|".join(sorted({*SIDO_FULL, *_LONG, "강원특별자치도", "전북특별자치도"}, key=len, reverse=True))
_ADDR = re.compile(rf"(?<![가-힣])({_SIDO})\s+([가-힣]{{1,5}}[시군구])(?![가-힣]*(?:청|장|민))")


def path() -> Path:
    return Path(os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade") / "factory_sites.json"


@lru_cache(maxsize=1)
def _known() -> dict[str, str]:
    """'밀양' → '경남 밀양시'. 이름만으로 한 곳이 정해지는 시·군만(고성·광주처럼 둘인 것은 뺀다)."""
    ids = json.loads((Path(__file__).parent / "data" / "kr_regions.json").read_text("utf-8"))["regions"]
    by: dict[str, list[str]] = {}
    for rid in ids:
        sido, _, name = rid.partition(" ")
        if name and sido not in METRO and name[-1] in "시군":
            by.setdefault(name[:-1], []).append(rid)
    out = {k: v[0] for k, v in by.items() if len(v) == 1 and len(k) >= 2 and k not in SIDO_FULL}
    return out | {"세종": "세종", "울주": "울산 울주군", "기장": "부산 기장군"}


def known_ids() -> set[str]:
    return set(json.loads((Path(__file__).parent / "data" / "kr_regions.json").read_text("utf-8"))["regions"])


def extract(text: str) -> dict[str, dict]:
    """본문 → {지역: {n: 근거 수, why: 근거 문장}}. 근거가 약한 것(이름만 한 번)은 뺀다."""
    ids = known_ids()
    hit: dict[str, dict] = {}

    def add(rid: str, w: int, a: int, b: int) -> None:
        if rid not in ids:
            return
        h = hit.setdefault(rid, {"n": 0, "why": ""})
        h["n"] += w
        if not h["why"]:
            h["why"] = re.sub(r"\s+", " ", text[max(0, a - 25):b + 35]).strip()

    for m in _ADDR.finditer(text):
        before, after = text[max(0, m.start() - 30):m.start()], text[m.end():m.end() + 40]
        # 주소 바로 앞의 이름표 중 마지막 것이 무엇인가 — '본사 : 서울…' 은 뒤에 공장 줄이 와도 본사, '본사 및 공장 : …' 은 공장이다
        near = [(m2.start(), k) for k, rx in (("o", _OFFICE), ("w", re.compile(_WORK))) for m2 in rx.finditer(before[-16:])]
        if near and max(near)[1] == "o":
            continue
        if re.search(_WORK, before + " " + after):
            add(region_id(f"{m.group(1)} {m.group(2)}"), 2, m.start(), m.end())
    known = _known()
    names = "|".join(sorted(known, key=len, reverse=True))
    for m in re.finditer(rf"(?<![가-힣])({names})(?:시|군)?\s?(?:제?\s?\d\s?)?{_SITE}", text):
        add(known[m.group(1)], 1, m.start(), m.end())
    good = {k: v for k, v in hit.items() if v["n"] >= 2}
    return dict(sorted(good.items(), key=lambda kv: -kv[1]["n"])[:MAX_SITES])


def sig() -> str:
    """추출 코드 지문 — 규칙을 고치면 저장분이 저절로 낡은 것이 된다(손으로 올리는 버전 번호 대신)."""
    src = inspect.getsource(extract) + inspect.getsource(_known) + inspect.getsource(region_id) + _WORK + _SITE + _ADDR.pattern + _OFFICE.pattern
    return hashlib.sha1(src.encode()).hexdigest()[:10]


def fetch(name: str, code: str, api_key: str) -> dict:
    """한 회사 — 최신 사업보고서 본문에서 공장 지역, 기업개황에서 본사 지역."""
    from bot.dart_client import get_dart
    from trade.scripts.probe_dart_revenue import (_fetch_report_list, business_report_candidates, download_doc_raw, flatten)
    d = {"code": code, "at": datetime.now(KST).isoformat(timespec="seconds"), "sig": sig(), "sites": {}, "hq": "", "why": ""}
    dart = get_dart()
    corp = dart.stock_code_to_corp_code(code)
    if not corp:
        return d | {"why": "DART 고유번호를 못 찾았습니다"}
    d["hq"] = region_id((dart.get_company_info(code) or {}).get("adres") or "")
    for cand in business_report_candidates(_fetch_report_list(api_key, corp))[:3]:
        raw = download_doc_raw(api_key, cand["rcept_no"])
        if raw:
            return d | {"sites": extract(flatten(raw)), "report": cand.get("report_nm", ""), "rcept": cand["rcept_no"]}
    return d | {"why": "사업보고서 본문을 못 받았습니다"}


def load() -> dict[str, dict]:
    try:
        d = json.loads(path().read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def companies() -> dict[str, str]:
    """목록 품목의 후보 회사 → 종목코드(거래소 상장 목록이 답한 것만)."""
    from trade.stock_link import kr_codes
    return kr_codes(dict.fromkeys(c for i in ITEMS for c in i.companies))


# ── 전 상장사의 본사·업종 ──────────────────────────────────────────────
# 후보 회사를 품목마다 손으로 적은 것만으로는 이름이 안 붙는 지역이 남는다. 기업개황(회사당 1콜)은 가벼우므로 전 상장사를
# 받아 두고, 후보 회사와 **같은 업종**(표준산업분류 앞 4자리)인 상장사가 그 지역에 있으면 따로 표시한다.
def listed_path() -> Path:
    return path().with_name("listed.json")


def listed() -> dict[str, dict]:
    """{종목코드: {name, ind, hq, at}}."""
    try:
        d = json.loads(listed_path().read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def sync_listed(out=print, *, budget_sec: float = 900, info=None, codes: dict[str, str] | None = None) -> int:
    """후보 회사부터 전 상장사의 기업개황. 한 번 받은 것은 90일 믿는다. 돌려주는 값은 이번에 받은 수."""
    from trade.dart_revenue import dart_key
    if not dart_key():
        out("상장사 본사: DART_API_KEY 가 없어 건너뜁니다")
        return 0
    if info is None:
        from bot.dart_client import get_dart
        dart = get_dart()

        def info(code):
            """기업개황. DART 에 없는 종목(ETF·우선주)은 {}, 잠깐 실패는 None."""
            return dart.get_company_info(code) if dart.stock_code_to_corp_code(code) else {}
    if codes is None:
        from trade.price_provider import _load_krx_master
        codes = _load_krx_master()
    first = set(companies().values())
    have, now, t0 = listed(), datetime.now(KST), time.time()
    old = (now - timedelta(days=90)).isoformat()
    todo = sorted({str(c) for c in codes.values() if (have.get(str(c)) or {}).get("at", "") < old}, key=lambda c: (c not in first, c))
    if not codes:
        out("상장사 본사: KRX 상장 목록이 없어 건너뜁니다")
        return 0
    n = miss = 0

    def save():
        tmp = listed_path().with_suffix(".tmp")
        listed_path().parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(have, ensure_ascii=False), "utf-8")
        os.replace(tmp, listed_path())
    for code in todo:
        if time.time() - t0 > budget_sec:
            break
        d = info(code)
        if d is None:                                           # 잠깐 실패 — 적지 않고 다음에. 이어지면 원천이 막힌 것이다
            miss += 1
            if miss >= 10:
                out("  이어서 10번 실패해 멈춥니다. 다음 실행이 이어서 받습니다")
                break
            continue
        miss = 0
        have[code] = {"name": (d.get("stock_name") or "").strip(), "ind": str(d.get("induty_code") or ""), "hq": region_id(d.get("adres") or "") or "",
                      "at": now.isoformat(timespec="seconds")}
        n += 1
        if n % 200 == 0:
            save()
    if n:
        save()
    out(f"상장사 본사: 받을 것 {len(todo):,}곳 중 {n:,}곳 · {time.time() - t0:.0f}초")
    return n


def peers(names, have: dict[str, dict]) -> dict[str, str]:
    """후보 회사들과 같은 제조업종(분류 앞 4자리)인 다른 상장사 → {이름: 종목코드}."""
    from trade.stock_link import kr_codes
    mine = set(kr_codes(list(names)).values())
    inds = {i for c in mine if len(i := have.get(c, {}).get("ind", "")[:4]) >= 3 and "10" <= i[:2] <= "33"}
    return {e["name"]: c for c, e in have.items() if e.get("name") and c not in mine and e.get("ind", "")[:4] in inds}


def all_peers() -> dict[str, str]:
    have, out = listed(), {}
    for i in ITEMS:
        out |= peers(i.companies, have)
    mine = set(companies().values())
    return {n: c for n, c in out.items() if c not in mine}


def _due(e: dict | None, now: datetime) -> bool:
    if not e or e.get("sig") != sig():
        return True
    try:
        age = now - datetime.fromisoformat(e["at"])
    except (KeyError, ValueError):
        return True
    return age > timedelta(days=RETRY_DAYS if e.get("why") else KEEP_DAYS)


def sync(out=print, *, budget_sec: float = 900, get=fetch) -> int:
    from trade.dart_revenue import dart_key
    key = dart_key()
    if not key:
        out("공장 위치: DART_API_KEY 가 없어 건너뜁니다")
        return 0
    codes = companies()
    codes, have, now, t0 = codes | {n: c for n, c in all_peers().items() if n not in codes}, load(), datetime.now(KST), time.time()
    if not codes:
        out("공장 위치: KRX 상장 목록이 없어 건너뜁니다")
        return 0
    todo = sorted((n for n in codes if _due(have.get(n), now)), key=lambda n: n in have)      # 한 번도 안 읽은 회사부터
    out(f"공장 위치: 회사 {len(codes)}곳 중 받을 것 {len(todo)}곳")
    n = 0
    for name in todo:
        if time.time() - t0 > budget_sec:
            out(f"  시간 예산을 다 써 {len(todo) - n}곳은 다음 실행이 이어서 받습니다")
            break
        try:
            d = get(name, codes[name], key)
        except Exception as exc:                                # noqa: BLE001 — 한 회사가 전체를 막지 않게
            d = {"code": codes[name], "at": now.isoformat(timespec="seconds"), "sig": sig(), "sites": {}, "hq": "",
                 "why": f"{type(exc).__name__}: {str(exc).replace(key, '***')[:100]}"}
        old = have.get(name) or {}
        if d["why"] and old.get("sites"):                       # 잠깐 실패가 있던 값을 지우지 않는다
            d = old | {"at": d["at"], "why": d["why"], "sig": d["sig"]}
        have[name] = d
        n += 1
        if n % 10 == 0 or n == len(todo):
            _save(have)
            out(f"  {n}/{len(todo)} · {time.time() - t0:.0f}초")
    if n:
        _save(have)
    return n


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
    os.replace(tmp, p)


def link(names, sites: dict[str, dict], have: dict[str, dict] | None = None) -> dict[str, dict]:
    """품목의 후보 회사들 → {지역: {f: 공장이 있는 회사, h: 본사만 있는 회사, s: 같은 업종 상장사(공장이나 본사)}}."""
    from trade.stock_link import kr_codes
    have = have or {}
    codes = kr_codes(list(names)) if have else {}
    out: dict[str, dict] = {}

    def put(rid, k, n):
        r = out.setdefault(rid, {"f": [], "h": [], "s": []})
        if rid and n not in r[k]:
            r[k].append(n)
    for n in names:
        e = sites.get(n) or {}
        for rid in e.get("sites") or {}:
            put(rid, "f", n)
        hq = e.get("hq") or have.get(codes.get(n, ""), {}).get("hq")
        if hq and hq not in (e.get("sites") or {}):
            put(hq, "h", n)
    for n, c in (peers(names, have) if have else {}).items():
        for rid in {*((sites.get(n) or {}).get("sites") or {}), have[c].get("hq") or ""} - {""}:
            put(rid, "s", n)
    return out


def unread(names, sites: dict[str, dict]) -> int:
    """후보 회사 가운데 사업보고서를 아직 한 번도 안 읽은 수. 상장 목록에 없는 이름은 읽을 수 없으니 세지 않는다."""
    from trade.stock_link import kr_codes
    return sum(n not in sites for n in kr_codes(list(names)))


def why(name: str, out=print) -> int:
    from trade.dart_revenue import dart_key
    from trade.stock_link import kr_codes
    code = kr_codes([name]).get(name)
    if not code:
        out(f"❌ {name}: KRX 상장 목록에서 못 찾았습니다")
        return 1
    if not dart_key():
        out("❌ DART_API_KEY 가 없습니다")
        return 1
    d = fetch(name, code, dart_key())
    out(f"{name}({code}) · {d.get('report') or '보고서 없음'} {d.get('rcept', '')} · 본사 {d['hq'] or '?'}")
    if d["why"]:
        out(f"❌ {d['why']}")
    for rid, h in d["sites"].items():
        out(f"  {rid} (근거 {h['n']}) … {h['why']}")
    if not d["sites"] and not d["why"]:
        out("  보고서에서 공장 지역을 못 찾았습니다")
    return 0


def coverage(sites: dict[str, dict], have: dict[str, dict]) -> list[str]:
    """품목마다 회사 이름이 붙을 재료가 있는지 — 상장 목록이 모르는 후보, 위치를 하나도 모르는 품목을 이름으로 댄다."""
    ok = companies()
    lost = sorted({c for i in ITEMS for c in i.companies} - set(ok))
    bare = [i.name for i in ITEMS if not link(i.companies, sites, have)]
    read = sum(n in sites for n in ok)
    return [f"상장사 본사·업종 {len(have):,}곳 {'✅' if have else '⏳ 아직 받지 않았습니다'}",
            f"후보 회사 {len(ok)}곳 가운데 사업보고서를 읽은 곳 {read}곳 {'✅' if ok and read == len(ok) else '⏳'}",
            f"회사 위치를 아는 품목 {len(ITEMS) - len(bare)}/{len(ITEMS)}개" + (" · 없는 품목: " + ", ".join(bare) if bare else " ✅"),
            "상장 목록에 없는 후보: " + (", ".join(lost) or "없음 ✅")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="상장사 공장 위치(사업보고서)")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--hq", action="store_true", help="전 상장사 본사·업종만(가볍다)")
    ap.add_argument("--why", metavar="회사")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    from bot.env_keys import env_key
    env_key("DART_API_KEY")                                     # 손으로 돌릴 때 .env 값을 환경변수로 올린다(DART 클라이언트는 환경변수만 본다)
    if a.why:
        return why(a.why)
    if a.hq:
        sync_listed(out=lambda s: print(s, flush=True))
        return 0
    if a.sync:
        sync(out=lambda s: print(s, flush=True))
        return 0
    d = load()
    for line in coverage(d, listed()):
        print(line)
    print(f"저장된 회사 {len(d)}곳 · 공장 지역이 있는 곳 {sum(bool(e.get('sites')) for e in d.values())}곳 · 실패 "
          f"{sum(bool(e.get('why')) for e in d.values())}곳")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
