"""전략 공급망·정책 통제 트래커 — Daily Byte 의 한 갈래(화·금 08:30 KST, 사용자 2026-12-26).

사용자가 첨부한 「전략 공급망·정책 통제 트래커」 형식: 8개 버킷(핵심광물·영구자석 / 반도체 소재·장비 통제 /
방산·조선·드론 / 에너지·전력 / 의약품·바이오시큐어 + 2026-12-30 배터리·전기차 / 관세·통상 / 해운·물류) · 다가오는 정책 절벽(D-N) · 버킷별 주별 추이 · 일별·주별
신규 이벤트 · 버킷·신호 유형 분포 · 모니터링 키워드 사전 · 누적 기록 목록.

흐름: Claude(구독)가 — 못 쓰면 Gemini Pro + Google 검색이 —  버킷별 키워드로 **최근 며칠의 실제 보도·공시·정부 발표**를 찾아 JSON 으로
돌려주면 → 관련 종목 코드를 거래소·DART 이름과 대조하고 원문 주소가 열리는지 본 뒤 → 이미 있는 기록과 겹치는 것(원문 주소·제목)을 빼고 누적 저장 → 페이지(`supply_chain.html`)를 다시 그리고
→ 텔레그램 채널에 그날 새 기록과 가까운 절벽을 보낸다. 기록·절벽은 **AI 가 웹 검색으로 찾은 것**이라 화면이
그렇게 밝힌다(원문 링크로 확인 — 재지 않은 것을 단정하지 않는다, #165). 미래 날짜 기록은 버리고, 지난 절벽은
'다가오는' 칸에서 뺀다.
"""
from __future__ import annotations

import html as _html
import json
import logging
import os
import re
from collections import Counter
from datetime import date as _date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.supply_chain_tracker")

_KST = timezone(timedelta(hours=9))
STORE = Path.home() / ".tradingagents" / "supply_chain" / "events.json"
PAGE = "supply_chain.html"
SEED_DAYS = 30          # 처음(저장분 없음)은 최근 30일을 한 번에 찾는다
RUN_DAYS = 8            # 그 뒤로는 최근 8일 — 화·금 수집이라 가장 긴 간격이 4일(금→화), 한 번 거르면 7일(#269)
MAX_NEW = 40            # 한 번에 받는 새 기록 상한
KEEP_DAYS = 365         # 이보다 오래된 기록은 저장에서 뺀다
# 비용 절감(사용자 2026-12-23 "품질에 영향 없는 선에서"): Pro 의 내부 사고(thinking) 토큰은 출력 요금으로 청구되는데
# 이 작업은 검색 결과를 정해진 JSON 으로 옮겨 적는 일이라 긴 추론이 필요 없다 — 상한을 건다. 답 자체(JSON)의 길이는
# 건드리지 않는다. 중복 방지 목록도 검색 창 근처(검색 창 앞 14일까지)만 넘긴다 — 창 밖 기사와는 겹칠 수 없다.
THINKING_BUDGET = 4096
KNOWN_DAYS = 14

TYPES = ("뉴스·보도", "사업·투자", "정책·규제")
_BUCKETS: list[dict] = [
    {"key": "minerals", "name": "핵심광물·영구자석", "color": "#c8643c",
     "ko": ["희토류", "영구자석", "네오디뮴", "디스프로슘", "터븀", "사마륨코발트", "갈륨", "게르마늄", "안티모니",
            "흑연", "인조흑연 음극재", "텅스텐", "탄탈룸", "채굴·분리·정제", "수출 통제", "수출 허가", "전략 비축", "가격 하한"],
     "en": ["rare earth", "permanent magnet", "NdFeB", "SmCo", "dysprosium", "terbium", "gallium", "germanium",
            "antimony", "graphite anode", "tungsten", "critical minerals", "export licence", "stockpile",
            "price floor", "mine-to-magnet"],
     "codes": ["DFARS 252.225-7052·7961", "10 U.S.C. §4872 / NDAA §844·§848", "행정명령 14415호",
               "중국 상무부 수출통제 공고", "Project Vault", "Section 301 제외 품목"],
     "watch": ["중국 상무부(MOFCOM)·해관총서", "미 국방부·BIS·USTR", "MP Materials·Lynas·LS에코에너지", "고려아연·포스코인터내셔널"]},
    {"key": "semis", "name": "반도체 소재·장비 통제", "color": "#1f4e6b",
     "ko": ["반도체 장비", "노광장비", "몰수입 DUV", "EUV", "식각", "증착", "하이브리드 본딩", "열압착 본딩", "첨단 패키징",
            "HBM", "전자특수가스", "포토레지스트", "AI 가속기", "엔티티 리스트", "원격 접속", "우회 수출"],
     "en": ["semiconductor manufacturing equipment", "lithography", "DUV immersion", "hybrid bonding",
            "thermocompression bonding", "advanced packaging", "HBM", "Entity List", "foreign direct product rule",
            "remote access", "transshipment", "chokepoint equipment", "AI OVERWATCH", "MATCH Act"],
     "codes": ["EAR §744.11·§744.24", "ECCN 3A090·4A090·3B001·3B993", "EAR §1758A", "NDAA FY2027",
               "일본 경제산업성 고시", "네덜란드 DUV 수출허가"],
     "watch": ["BIS·USTR·미 의회", "네덜란드 정부·ASML", "일본 METI·도쿄일렉트론", "엔비디아·TSMC·삼성전자·SK하이닉스"]},
    {"key": "defense", "name": "방산·조선·드론", "color": "#2e7d4f",
     "ko": ["함정", "잠수함", "이지스구축함", "호위함", "군수지원함", "핵추진잠수함", "미 해군 MRO", "마스가(MASGA)",
            "해외 건조", "방산 수출", "국방수권법(NDAA)", "ITAR", "번스-톨레프슨 수정안", "존스법", "드론", "FPV 드론"],
     "en": ["naval shipbuilding", "warship", "submarine", "Aegis destroyer", "MRO", "MSRA", "MASGA",
            "foreign shipbuilding waiver", "Burns-Tollefson", "Jones Act", "NDAA", "ITAR", "drone", "UAV", "dual-use"],
     "codes": ["NDAA FY2027 해외 군함 건조 조항", "FY2027 국방세출법", "번스-톨레프슨 수정안·존스법", "ITAR (22 CFR)",
               "중국 드론·부품 수출통제 공고", "MASGA 한미 조선 협력"],
     "watch": ["방위사업청·산업통상부", "HD현대중공업·한화오션·삼성중공업", "미 해군 NAVSUP·NAVSEA·의회"]},
    {"key": "energy", "name": "에너지·전력", "color": "#c49a2c",
     "ko": ["전력망", "송전망", "변전소", "변압기", "초고압 변압기", "배전변압기", "개폐장치", "차단기", "전력케이블", "HVDC",
            "데이터센터 전력", "전기강판", "구리", "가스터빈", "우라늄", "농축", "HALEU", "SMR"],
     "en": ["power grid", "transmission", "large power transformer", "switchgear", "HVDC", "grid interconnection",
            "data centre power", "electrical steel", "copper", "gas turbine", "uranium", "enrichment", "SWU",
            "HALEU", "SMR", "uranium import ban"],
     "codes": ["미 전력 인프라 인허가법", "45X 첨단제조 생산세액공제", "미 DOE 배전변압기 규격", "러시아 우라늄 수입 금지법",
               "NRC 라이선스 (10 CFR)", "EU 공공조달법"],
     "watch": ["미 DOE·NRC·FERC·PJM", "한국전력·HD현대일렉트릭·효성중공업·LS일렉트릭", "Centrus·Urenco·Orano", "GE Vernova·지멘스에너지"]},
    {"key": "bio", "name": "의약품·바이오시큐어", "color": "#6b4fa0",
     "ko": ["생물보안법", "우려 바이오기업 명단", "바이오 CDMO", "CRO", "CMO", "원료의약품(API)", "핵심 시작물질(KSM)",
            "항생제", "펩타이드", "항체약물접합체(ADC)", "세포·유전자 치료제", "기술 수출", "의약품 관세", "최혜국 대우(MFN)"],
     "en": ["BIOSECURE Act", "biotechnology company of concern", "CDMO", "API", "key starting materials",
            "ADC", "cell and gene therapy", "siRNA", "Section 232 pharmaceutical tariff", "onshoring",
            "Most Favoured Nation", "WuXi AppTec"],
     "codes": ["BIOSECURE Act (FY2026 NDAA §851)", "OMB BCC 명단", "Section 232 의약품 관세", "대외투자 규칙·COINS Act",
               "중국 기술수출 목록 개정"],
     "watch": ["OMB·HHS·FDA·상무부·USTR", "중국 상무부·과기부", "우시앱텍·우시바이오로직스", "삼성바이오로직스·셀트리온"]},
    {"key": "battery", "name": "배터리·전기차", "color": "#3f8f9b",
     "ko": ["리튬", "니켈", "코발트", "양극재", "음극재", "분리막", "전해액", "전구체", "LFP", "전고체 배터리", "ESS",
            "배터리 여권", "폐배터리 재활용", "배터리 기술 수출통제", "전기차 보조금"],
     "en": ["lithium", "nickel", "cobalt", "cathode active material", "precursor", "separator", "LFP", "solid-state battery",
            "energy storage system", "prohibited foreign entity", "battery passport", "black mass", "battery export control"],
     "codes": ["45X 첨단제조 생산세액공제·금지외국기관(PFE) 규정", "EU 배터리 규정 (EU) 2023/1542", "EU 핵심원자재법(CRMA)",
               "중국 상무부 리튬배터리·흑연 음극재 수출통제 공고"],
     "watch": ["미 재무부·IRS·DOE", "EU 집행위", "중국 상무부", "LG에너지솔루션·삼성SDI·SK온", "에코프로비엠·포스코퓨처엠·엘앤에프", "CATL·BYD"]},
    {"key": "trade", "name": "관세·통상", "color": "#b0486b",
     "ko": ["상호관세", "품목관세", "무역확장법 232조", "무역법 301조", "무역법 122조", "철강·알루미늄 관세", "자동차 관세", "반도체 관세",
            "관세 환급", "반덤핑", "상계관세", "세이프가드", "원산지", "탄소국경조정제도(CBAM)", "강제노동 수입금지", "한미 통상 합의"],
     "en": ["Section 232", "Section 301", "Section 122", "reciprocal tariff", "tariff exclusion", "antidumping", "countervailing duty",
            "safeguard", "rules of origin", "CBAM", "UFLPA", "USMCA review", "trade deal", "tariff refund"],
     "codes": ["Trade Expansion Act §232", "Trade Act §301·§122·§201", "USTR 301 제외 품목 공고", "EU CBAM 규정 (EU) 2023/956",
               "USMCA 공동검토", "UFLPA"],
     "watch": ["USTR·미 상무부·CBP·백악관", "미 연방대법원·국제무역법원(CIT)", "EU 집행위", "산업통상부·무역위원회", "현대차·기아·포스코·현대제철"]},
    {"key": "shipping", "name": "해운·물류 요충지", "color": "#7a6a52",
     "ko": ["호르무즈 해협", "홍해·바브엘만데브", "수에즈 운하", "파나마 운하", "말라카 해협", "대만 해협", "입항 수수료", "항만 파업",
            "컨테이너 운임", "유조선", "LNG 운반선", "해저 케이블", "항공 화물", "제재 선박", "IMO 탄소 규제"],
     "en": ["Strait of Hormuz", "Red Sea", "Bab el-Mandeb", "Suez Canal", "Panama Canal", "Taiwan Strait", "USTR port fees",
            "port strike", "container freight rate", "tanker", "LNG carrier", "subsea cable", "shadow fleet", "air cargo"],
     "codes": ["USTR 301 중국 선박 입항 수수료", "OFAC 선박 제재", "IMO 넷제로 프레임워크", "EU ETS 해운 부문"],
     "watch": ["USTR·OFAC·미 해안경비대", "IMO·EU 집행위", "해양수산부·HMM·팬오션", "머스크·MSC·COSCO"]},
]
BUCKETS: list[dict] = []
_COLORS = ("#8a6d3b", "#4d7c8a", "#a05195", "#5b8c5a", "#d45087", "#665191")      # 화면에서 넣은 묶음
EFFECTS = ("수혜", "부담", "엇갈림")      # 관련 종목에 붙는 AI 의견 — 매매 판단이 아니라 영향의 방향
IMPACTS = ("상", "중", "하")
_BNAME: dict[str, str] = {}
_BCOLOR: dict[str, str] = {}


def refresh() -> None:
    """화면에서 넣은 묶음·검색어를 이 프로세스의 목록에 맞춘다."""
    from bot.ideas import more
    adds = more("supply")[0]
    xs = [*_BUCKETS, *(d | {"color": _COLORS[i % len(_COLORS)]} for i, d in enumerate(d for d in adds if "name" in d))]
    kw = [d for d in adds if "name" not in d]
    BUCKETS[:] = [b | {k: [*b[k], *(w for d in kw if d["key"] == b["key"] for w in d[k])] for k in ("ko", "en")} for b in xs]
    for d, k in ((_BNAME, "name"), (_BCOLOR, "color")):
        d.clear()
        d.update((b["key"], b[k]) for b in BUCKETS)


refresh()


def today_kst() -> _date:
    return datetime.now(_KST).date()


# ── 저장 ────────────────────────────────────────────────────────────────────────
def load_store(path: Path | None = None) -> dict:
    p = path or STORE
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            d.setdefault("events", [])
            d.setdefault("cliffs", [])
            d.setdefault("watching", "")
            return d
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as exc:
        log.error("supply_chain: 저장분을 읽지 못했습니다(%s) — 이번 실행은 덮어쓰지 않습니다", exc)
        return {"events": [], "cliffs": [], "watching": "", "_read_failed": True}
    return {"events": [], "cliffs": [], "watching": ""}


def save_store(store: dict, path: Path | None = None) -> None:
    if store.get("_read_failed"):
        log.error("supply_chain: 저장분 읽기가 실패한 상태라 저장하지 않습니다(누적 기록 보호)")
        return
    p = path or STORE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(s or "")).lower()


def event_key(ev: dict) -> str:
    """겹침 판정 키 — 원문 주소가 있으면 주소, 없으면 날짜+제목. 꼬리표(utm_…)만 뗀다: 정부 보도자료는 글 번호가 `?newsId=` 에 있다."""
    url, _, qs = str(ev.get("url") or "").split("#")[0].partition("?")
    qs = "&".join(sorted(x for x in qs.split("&") if x and not re.match(r"utm_|fbclid|gclid|ref=|cmpid|mod=|sid=", x, re.I)))
    url = (url.rstrip("/") + (f"?{qs}" if qs else "")).lower()
    return url if url.startswith("http") else f"{ev.get('date')}|{_norm(ev.get('title'))}"


# ── AI 응답 해석(순수) ──────────────────────────────────────────────────────────
def _iso(s) -> str | None:
    m = re.search(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})", str(s or ""))
    if not m:
        return None
    try:
        return _date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def _txt(v, n: int) -> str:
    s = re.sub(r"<[^>]+>|\*\*|`", "", str(v or "")).strip()
    return s[:n]


def _stocks(v) -> list[dict]:
    """관련 상장사 최대 5곳 — {name, code, effect}. 코드는 모양만 본다(맞는지는 `check_stocks`)."""
    out: list[dict] = []
    for x in v if isinstance(v, list) else []:
        if not isinstance(x, dict) or not (nm := _txt(x.get("name"), 40)) or any(o["name"] == nm for o in out):
            continue
        code = re.sub(r"\.K[SQ]$", "", str(x.get("code") or "").strip().upper())
        ef = str(x.get("effect") or "").strip()
        out.append({"name": nm, "code": code if re.fullmatch(r"\d{5}[0-9A-Z]|[A-Z]{1,5}([.-][A-Z])?|[0-9A-Z]{1,6}\.[A-Z]{1,3}", code) else "",
                    "effect": ef if ef in EFFECTS else ""})
    return out[:5]


def parse_ai(raw: str, today: _date, *, oldest: _date) -> dict | None:
    """AI 답(JSON) → {events, cliffs, watching}. 못 읽으면 None.

    · 기록 날짜가 오늘보다 뒤면 버린다(미래 보도는 있을 수 없다) · `oldest` 보다 앞이어도 버린다(창 밖).
    · 버킷·유형은 정해진 값만 받는다(모르는 버킷은 버린다 — 화면 집계가 갈라지지 않게).
    · 절벽은 오늘 이후 날짜만."""
    s = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    s = m.group(1) if m else s[s.find("{"): s.rfind("}") + 1] if "{" in s else s
    try:
        obj = json.loads(s)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    events = []
    for e in obj.get("events") or []:
        if not isinstance(e, dict):
            continue
        d = _iso(e.get("date"))
        b = str(e.get("bucket") or "").strip()
        b = b if b in _BNAME else next((k for k, nm in _BNAME.items() if nm == b), "")
        t = str(e.get("type") or "").strip()
        title = _txt(e.get("title"), 160)
        if not (d and b and title) or d > today.isoformat() or d < oldest.isoformat():
            continue
        url = str(e.get("url") or "").strip()
        events.append({
            "date": d, "bucket": b, "type": t if t in TYPES else "뉴스·보도", "title": title,
            "source": _txt(e.get("source"), 80), "region": _txt(e.get("region"), 20),
            "summary": _txt(e.get("summary"), 600),
            "impact": str(e.get("impact") or "").strip() if str(e.get("impact") or "").strip() in IMPACTS else "",
            "so_what": _txt(e.get("so_what"), 200), "stocks": _stocks(e.get("stocks")),
            "tags": [_txt(x, 30) for x in (e.get("tags") or []) if str(x or "").strip()][:8],
            "url": url if url.startswith(("http://", "https://")) else ""})
    cliffs = []
    for c in obj.get("cliffs") or []:
        if not isinstance(c, dict):
            continue
        d = _iso(c.get("date"))
        title = _txt(c.get("title"), 160)
        if not (d and title) or d < today.isoformat():
            continue
        url = str(c.get("url") or "").strip()
        cliffs.append({"date": d, "title": title, "body": _txt(c.get("body"), 500),
                       "source": _txt(c.get("source"), 80),
                       "url": url if url.startswith(("http://", "https://")) else ""})
    return {"events": events[:MAX_NEW], "cliffs": cliffs[:12], "watching": _txt(obj.get("watching"), 400)}


def merge(store: dict, got: dict, today: _date) -> list[dict]:
    """새 기록을 누적에 더하고 **실제로 새로 들어간 기록**을 돌려준다(순수 — store 를 바꾼다).
    절벽은 새 답으로 갈아 끼우되(일정이 바뀐다) 답이 비면 지난 목록에서 아직 안 지난 것만 남긴다."""
    same = lambda e: (e.get("date"), _norm(e.get("title")))     # noqa: E731 — 주소의 꼬리만 다른 같은 기사
    seen = {event_key(e) for e in store["events"]} | {same(e) for e in store["events"]}
    added = []
    for e in got.get("events") or []:
        k = event_key(e)
        if k in seen or same(e) in seen:
            continue
        seen |= {k, same(e)}
        e = dict(e, added=today.isoformat())
        store["events"].append(e)
        added.append(e)
    cut = (today - timedelta(days=KEEP_DAYS)).isoformat()
    store["events"] = sorted((e for e in store["events"] if e.get("date", "") >= cut),
                             key=lambda e: (e.get("date", ""), e.get("title", "")), reverse=True)
    t = today.isoformat()
    # 아직 안 지난 기존 절벽 + 새 답을 합친다(새 답이 같은 일정이면 새 내용이 이긴다) — AI 가 날마다 다른 부분집합을
    # 주면 이미 확인된 시행일이 사라졌다 돌아왔다 했다(독립 리뷰).
    cl = [c for c in store.get("cliffs") or [] if c.get("date", "") >= t] + list(got.get("cliffs") or [])
    store["cliffs"] = sorted({(c["date"], _norm(c["title"])): c for c in cl}.values(), key=lambda c: c["date"])
    if got.get("watching"):
        store["watching"] = got["watching"]
    return added


# ── 받은 것 대조 ────────────────────────────────────────────────────────────────
def _words(name: str) -> list[str]:
    """회사 이름의 앞 두 낱말 — Inc·Corp 같은 꼬리말은 뺀다."""
    tail = {"inc", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "holdings", "holding", "group", "the", "common", "stock", "class", "ordinary", "shares", "sa", "nv", "ag", "se"}
    return [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in tail][:2]


def check_stocks(events: list[dict], kr_name=None, us_names: dict | None = None) -> int:
    """AI 가 적은 종목코드를 DART·거래소 회사명과 대조한다 — 다르거나 확인 못 하면 코드를 지우고 이름만 남긴다. 지운 수를 돌려준다.
    한국·미국만 대조할 표가 있어 그 밖(7203.T 등)은 코드를 남기지 않는다."""
    from bot.chain_map import same_co
    bad = 0
    for e in events:
        for x in e.get("stocks") or []:
            c = x["code"]
            if not c:
                continue
            if re.fullmatch(r"\d{5}[0-9A-Z]", c):
                real = kr_name(c) if kr_name else None
                ok = bool(real) and same_co(x["name"], real)
            else:
                # 한글로 적은 미국 회사명은 견줄 수 없다 — 영문 이름의 앞 두 낱말이 같을 때만 믿는다
                real = (us_names or {}).get(c.replace("-", ".")) or ""
                a, b = _words(real), _words(x["name"])
                ok = bool(a and b) and a[0] == b[0] and (len(a) < 2 or len(b) < 2 or a[1] == b[1])      # General Motors 와 General Electric 을 가른다
            if not ok:
                x["code"] = ""
                bad += 1
    return bad


def _verify_stocks(events: list[dict]) -> None:
    try:
        kr = us = None
        codes = [x["code"] for e in events for x in e.get("stocks") or [] if x["code"]]
        if any(c[0].isdigit() for c in codes):
            from bot.dart_client import get_dart
            dart = get_dart()
            kr = dart.stock_code_to_name if dart else None
        if any(c[0].isalpha() for c in codes):
            from bot.us_symbol_names import us_symbol_names
            us = us_symbol_names()
        n = check_stocks(events, kr, us)
        log.info("supply_chain: 관련 종목 코드 %d개 중 %d개는 이름이 안 맞거나 확인 못 해 지움", len(codes), n)
    except Exception as exc:                                    # noqa: BLE001 — 대조를 못 하면 코드를 믿지 않는다
        log.warning("supply_chain: 종목코드 대조 실패(%s) — 코드 없이 이름만 남깁니다", exc)
        for e in events:
            for x in e.get("stocks") or []:
                x["code"] = ""


def link_state(url: str) -> str:
    """원문 주소가 열리나 — 'ok' · 'dead'(404·410·없는 도메인) · ''(막힘·시간초과라 모름). 바깥 https 주소만 부른다."""
    from urllib.parse import urljoin
    import requests
    from bot.chain_map import Unreadable, _public
    try:
        for _hop in range(5):
            _public(url)
            with requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; source-checker)"}, timeout=10,
                              allow_redirects=False, stream=True) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location") or "")
                    continue
                return "ok" if r.status_code == 200 else "dead" if r.status_code in (404, 410) else ""
    except Unreadable as exc:
        return "dead" if "찾지 못" in str(exc) else ""
    except requests.RequestException:
        pass
    return ""


def check_links(rows: list[dict]) -> None:
    """새로 받은 기록·절벽에만 `link` 를 적는다(한 번에 6개씩, 하나에 10초 상한)."""
    from concurrent.futures import ThreadPoolExecutor
    rows = [r for r in rows if r.get("url")]
    try:
        with ThreadPoolExecutor(6) as ex:
            for r, st in zip(rows, ex.map(lambda x: link_state(x["url"]), rows), strict=True):
                r["link"] = st
    except Exception as exc:                                    # noqa: BLE001 — 확인을 못 해도 기록은 남긴다
        log.warning("supply_chain: 원문 주소 확인 실패: %s", exc)


# ── 프롬프트 ────────────────────────────────────────────────────────────────────
def empty_buckets(store: dict) -> list[str]:
    """아직 기록이 하나도 없는 버킷 — 나중에 더한 묶음도 처음엔 30일치를 찾는다."""
    have = {e.get("bucket") for e in store["events"]}
    return [b["key"] for b in BUCKETS if b["key"] not in have]


def in_window(events: list[dict], fresh: list[str], today: _date) -> list[dict]:
    """빈 버킷만 30일 창, 나머지는 8일 창 — 새 묶음 때문에 옛 기사가 다른 묶음에 섞이지 않게."""
    cut = (today - timedelta(days=RUN_DAYS)).isoformat()
    return [e for e in events if e["bucket"] in fresh or e["date"] >= cut]


def build_prompt(store: dict, today: _date) -> tuple[str, _date]:
    fresh = empty_buckets(store)
    days = SEED_DAYS if fresh else RUN_DAYS
    oldest = today - timedelta(days=days)
    near = (today - timedelta(days=days + KNOWN_DAYS)).isoformat()
    known = "\n".join([f"- {e['date']} {e['title']}" for e in store["events"]
                       if e.get("date", "") >= near][:80]) or "(없음)"
    part = "" if not fresh or len(fresh) == len(BUCKETS) else (
        f"\n단, 이 넓은 기간은 기록이 아직 없는 버킷({', '.join(fresh)})에만 씁니다. 나머지 버킷은 "
        f"{(today - timedelta(days=RUN_DAYS)).isoformat()} 이후 것만 찾으세요.")
    buckets = "\n".join(
        f"[{b['key']}] {b['name']}\n  국문: {', '.join(b['ko'])}\n  영문: {', '.join(b['en'])}\n"
        f"  법안·규정: {', '.join(b['codes'])}\n  감시 기관·기업: {', '.join(b['watch'])}" for b in BUCKETS)
    prompt = f"""당신은 전략 공급망·수출통제 정책 리서처입니다. 오늘은 {today.isoformat()}(KST) 입니다.
아래 {len(BUCKETS)}개 버킷의 키워드로 **웹 검색**을 해서 {oldest.isoformat()} ~ {today.isoformat()} 사이에 나온 **실제** 보도·기업 공시·
정부 발표를 찾으세요(미국·중국·일본·EU·한국 포함). 각 버킷에서 중요한 것을 고르고, 이미 수록된 기록은 빼세요.{part}
또한 오늘 이후 시행·만료·마감되는 정책 일정(정책 절벽)을 찾으세요.

{buckets}

이미 수록된 기록(중복 금지):
{known}

출력: **JSON 하나만**(설명·코드펜스 금지).
{{"events": [{{"date": "YYYY-MM-DD(보도·발표일)", "bucket": "{'|'.join(b['key'] for b in BUCKETS)}",
   "type": "뉴스·보도|사업·투자|정책·규제", "title": "한국어 제목(70자 이내)", "source": "매체·기관명",
   "region": "한국|미국|중국|일본|유럽|글로벌", "summary": "2~3문장 한국어 요약(수치·조항·기관 명시)",
   "impact": "상|중|하(산업·시장에 미치는 크기)", "so_what": "그래서 무엇이 달라지나 한 문장(80자 이내)",
   "stocks": [{{"name": "직접 영향을 받는 상장사 이름(한국 회사는 한국어, 미국 회사는 영문 정식 이름)", "code": "한국 6자리 코드 또는 미국 티커",
     "effect": "수혜|부담|엇갈림"}}], "tags": ["키워드", "..."], "url": "원문 주소"}}],
 "cliffs": [{{"date": "YYYY-MM-DD(시행·만료일)", "title": "한국어 제목", "body": "1~2문장 무엇이 바뀌는지",
   "source": "매체·기관명", "url": "원문 주소"}}],
 "watching": "아직 날짜가 확정되지 않은 지켜보는 사안 한두 문장"}}
규칙: 1) 웹 검색으로 확인한 것만 — 확인 못 한 사건·수치·주소를 지어내지 말 것. 2) 기록 날짜는 {today.isoformat()} 이하,
절벽 날짜는 {today.isoformat()} 이상. 3) events 는 최대 {MAX_NEW}건(버킷마다 고르게, 중요도 순). 4) 투자 권유 표현 금지.
5) stocks 는 기사 내용으로 영향이 설명되는 상장사만 최대 5곳(한국 회사 우선), 없으면 빈 배열. 코드를 모르면 빈 문자열.
6) 한 사건이 여러 버킷에 걸치면 가장 가까운 버킷 하나에만 넣을 것(관세 자체가 주제면 trade, 뱃길·항만이 주제면 shipping)."""
    return prompt, oldest


# ── 텔레그램 ────────────────────────────────────────────────────────────────────
def dashboard_url() -> str:
    from bot.daily_byte_board import dashboard_base
    return dashboard_base().rstrip("/") + "/" + PAGE


def telegram_text(store: dict, added: list[dict], today: _date) -> str:
    e = _html.escape
    lines = [f"🧭 <b>전략 공급망·정책 통제 트래커 — {today:%Y.%m.%d}</b>",
             f"<i>새 기록 {len(added)}건 · 누적 {len(store['events'])}건 · AI 웹 검색 수집(원문으로 확인)</i>"]
    by = Counter(a["bucket"] for a in added)
    if added:
        lines.append(" · ".join(f"{_BNAME[k]} {by[k]}" for k in _BNAME if by.get(k)))
        lines.append("")
        for a in sorted(added, key=lambda x: x.get("impact") != "상")[:15]:
            lines.append(f"• {'🔺 ' if a.get('impact') == '상' else ''}[{e(_BNAME[a['bucket']])}] <b>{e(a['title'])}</b> — {e(a['source'])}")
        if len(added) > 15:
            lines.append(f"… 외 {len(added) - 15}건")
    else:
        lines.append("오늘은 새로 수록할 기록이 없었습니다.")
    up = [c for c in store.get("cliffs") or [] if c["date"] >= today.isoformat()][:5]
    if up:
        lines += ["", "⏳ <b>다가오는 정책 절벽</b>"]
        for c in up:
            dd = (_date.fromisoformat(c["date"]) - today).days
            lines.append(f"• {c['date']} (D-{dd}) {e(c['title'])}")
    lines += ["", f'📊 <a href="{e(dashboard_url())}">트래커 전체 보기</a>']
    return "\n".join(lines)




# ── 렌더 ────────────────────────────────────────────────────────────────────────
CSS = """<style>
.sc-wrap{max-width:1100px;margin:0 auto;padding:20px 16px 40px}
.sc-head{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.sc-total{font-size:40px;font-weight:700;text-align:right;line-height:1}
.sc-total small{display:block;font-size:12px;color:var(--muted);font-weight:400}
.sc-pills{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:14px 0}
.sc-pill{background:var(--card);color:var(--text);border:1px solid var(--border);border-radius:12px;padding:10px 12px;font:inherit;text-align:left;cursor:pointer}
.sc-pill:hover{border-color:var(--text)}
.sc-pill b{display:block;font-size:22px;margin-top:4px}
.sc-pill-on{background:var(--text);color:var(--bg);border-color:var(--text)}
.sc-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:middle}
.sc-card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:16px 18px;margin:12px 0}
.sc-card h2{font-size:17px;margin:0 0 4px}
.sc-sub{font-size:12.5px;color:var(--muted);margin-bottom:10px}
.sc-cliff{padding:10px 0;border-bottom:1px solid var(--border)}
.sc-cliff:last-child{border-bottom:none}
.sc-cliff-d{font-family:ui-monospace,monospace;font-weight:700}
.sc-dday{display:inline-block;margin-left:8px;padding:1px 8px;border-radius:6px;background:var(--surface-tint);font-size:12px;font-weight:700}
.sc-dday-near{color:var(--neg)}
.sc-cliff-t{font-weight:700;margin:4px 0}
.sc-body{font-size:13.5px;line-height:1.65}
.sc-src{font-size:12px;color:var(--muted)}
.sc-src a{color:var(--muted)}
.sc-bar{display:flex;justify-content:space-between;font-size:14px;margin-top:10px}
.sc-track{height:8px;background:var(--surface-tint);border-radius:4px;margin-top:4px;overflow:hidden}
.sc-fill{height:100%}
.sc-chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 10px}
.sc-chip{background:var(--surface-tint);border-radius:999px;padding:3px 10px;font-size:12px}
.sc-chip a{color:var(--text)}
.sc-chip-en{font-family:ui-monospace,monospace}
.sc-code{background:var(--surface-tint);border-radius:8px;padding:7px 10px;margin:5px 0;font-size:13px}
.sc-ev{padding:12px 0;border-bottom:1px solid var(--border)}
.sc-ev:last-child{border-bottom:none}
.sc-ev-meta{font-size:12px;color:var(--muted)}
.sc-ev-t{font-weight:700;margin:3px 0}
.sc-new{display:inline-block;margin-left:6px;padding:0 6px;border-radius:5px;background:var(--accent);color:#fff;font-size:11px}
.sc-svg{width:100%;height:auto}
.sc-legend{font-size:12px;color:var(--muted);margin-top:6px}
.sc-foot{font-size:11.5px;color:var(--muted);line-height:1.7;margin-top:22px;border-top:1px solid var(--border);padding-top:10px}
.sc-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
.sc-tools input[type=search]{flex:1 1 220px;min-width:0}
.sc-tools input[type=search],.sc-tools select{background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:7px 10px;font:inherit;font-size:13px}
.sc-tools label{font-size:13px;display:inline-flex;gap:5px;align-items:center}
.sc-tag{display:inline-block;margin-left:6px;padding:0 6px;border-radius:5px;border:1px solid var(--border);font-size:11px}
.sc-hi{color:var(--neg);font-weight:700}
.sc-what{font-size:13.5px;margin-top:4px}
.sc-mine{border:1px solid var(--accent)}
.sc-mo{margin:8px 0}.sc-mo>summary{cursor:pointer;font-weight:700;padding:7px 2px}
.sc-kw{display:block}
.sc-kw>summary{cursor:pointer;font-size:17px;font-weight:700}
@media (max-width:760px){.sc-pills{grid-template-columns:repeat(2,1fr)}}
</style>"""

JS = r"""
(function(){var L=document.getElementById('sc-list'),N=document.getElementById('sc-n'),Q=document.getElementById('sc-q'),k='';
 function el(i){return document.getElementById(i)}
 function run(go){var n=0,q=Q.value.trim().toLowerCase().split(/\s+/).filter(Boolean),t=el('sc-type').value,g=el('sc-reg').value,hi=el('sc-hi').checked,me=el('sc-me')&&el('sc-me').checked;
  L.querySelectorAll('.sc-ev').forEach(function(x){var s=q.length?x.textContent.toLowerCase():'';
   var on=(!k||x.getAttribute('data-b')===k)&&(!t||x.getAttribute('data-t')===t)&&(!g||x.getAttribute('data-r')===g)&&(!hi||x.getAttribute('data-i')==='상')&&(!me||x.hasAttribute('data-m'))&&q.every(function(w){return s.indexOf(w)>=0});
   x.hidden=!on;if(on)n++});
  var f=k||t||g||hi||me||q.length;L.querySelectorAll('.sc-mo').forEach(function(m,i){var s=m.querySelectorAll('.sc-ev:not([hidden])').length;m.hidden=!s;m.open=f?!!s:!i;m.querySelector('summary span').textContent=s+'건'});
  var name='';document.querySelectorAll('[data-scb]').forEach(function(b){var on=b.getAttribute('data-scb')===k;b.classList.toggle('sc-pill-on',on);b.setAttribute('aria-pressed',on);if(on&&k)name=b.childNodes[1].textContent+' '});
  N.textContent=name+n+'건';el('sc-none').hidden=n>0;if(go)L.scrollIntoView({block:'start',behavior:'smooth'})}
 document.addEventListener('click',function(e){var b=e.target.closest('[data-scb]');if(b){k=b.getAttribute('data-scb');run(true)}});
 Q.addEventListener('input',function(){run()});
 ['sc-type','sc-reg','sc-hi','sc-me'].forEach(function(i){var x=el(i);if(x)x.addEventListener('change',function(){run()})});
})();
"""


def _e(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def _week_start(d: _date) -> _date:
    return d - timedelta(days=d.weekday())


def _pick(i: str, all_: str, xs) -> str:
    return f'<select id="{i}" aria-label="{all_}"><option value="">{all_}</option>' + "".join(f'<option>{_e(x)}</option>' for x in xs) + '</select>'


def _svg_lines(weeks: list[_date], series: dict[str, list[int]]) -> str:
    W, H, L, B, T = 760, 220, 34, 26, 10
    mx = max([1] + [v for s in series.values() for v in s])
    n = max(len(weeks) - 1, 1)
    x = lambda i: L + (W - L - 10) * i / n                     # noqa: E731
    y = lambda v: T + (H - T - B) * (1 - v / mx)                # noqa: E731
    out = [f'<svg class="sc-svg" viewBox="0 0 {W} {H}" role="img" aria-label="버킷별 주별 추이">']
    for g in range(0, mx + 1, max(1, mx // 4)):
        out.append(f'<line x1="{L}" x2="{W - 10}" y1="{y(g):.1f}" y2="{y(g):.1f}" stroke="currentColor" stroke-opacity=".12"/>'
                   f'<text x="{L - 6}" y="{y(g) + 4:.1f}" font-size="11" text-anchor="end" fill="currentColor" fill-opacity=".6">{g}</text>')
    for i, w in enumerate(weeks):
        out.append(f'<text x="{x(i):.1f}" y="{H - 6}" font-size="11" text-anchor="middle" fill="currentColor" fill-opacity=".6">{w.month}/{w.day}</text>')
    for k, vals in series.items():
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<polyline fill="none" stroke="{_BCOLOR[k]}" stroke-width="2.2" points="{pts}"/>')
        out += [f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3" fill="{_BCOLOR[k]}"/>' for i, v in enumerate(vals)]
    return "".join(out) + "</svg>"


def _svg_bars(labels: list[str], vals: list[int], *, ma: list[float] | None = None,
              highlight_last: bool = False, show_vals: bool = False) -> str:
    W, H, L, B, T = 760, 200, 30, 26, 14
    mx = max([1] + vals)
    n = max(len(vals), 1)
    bw = (W - L - 10) / n
    y = lambda v: T + (H - T - B) * (1 - v / mx)                # noqa: E731
    out = [f'<svg class="sc-svg" viewBox="0 0 {W} {H}" role="img">']
    step = max(1, n // 7)
    for i, v in enumerate(vals):
        cx = L + bw * i + bw / 2
        col = "#c8643c" if highlight_last and i == n - 1 else "#2a7380"
        out.append(f'<rect x="{cx - bw * 0.3:.1f}" y="{y(v):.1f}" width="{bw * 0.6:.1f}" height="{H - B - y(v):.1f}" rx="2" fill="{col}"/>')
        if show_vals:
            out.append(f'<text x="{cx:.1f}" y="{y(v) - 4:.1f}" font-size="11" text-anchor="middle" fill="currentColor">{v}</text>')
        if i % step == 0 or i == n - 1:
            out.append(f'<text x="{cx:.1f}" y="{H - 6}" font-size="11" text-anchor="middle" fill="currentColor" fill-opacity=".6">{_e(labels[i])}</text>')
    if ma:
        pts = " ".join(f"{L + bw * i + bw / 2:.1f},{y(v):.1f}" for i, v in enumerate(ma))
        out.append(f'<polyline fill="none" stroke="#c8643c" stroke-width="2" points="{pts}"/>')
    return "".join(out) + "</svg>"


def cost_stats(runs: list[dict], today: _date) -> dict:
    """공급망 실행 기록(Daily Byte 아카이브의 kind=supply_chain)에서 비용 3창(KST) + 실행 수·마지막 실행.

    다른 대시보드와 같은 규약(사용자 2026-07-05 '오늘/이번 달/누적') — 날짜는 기록의 KST `date` 로 가른다."""
    rs = [r for r in runs if r.get("kind") == "supply_chain"]
    d, m = today.isoformat(), today.isoformat()[:7]

    def _c(r):
        try:
            return float(r.get("cost_krw") or 0)
        except (TypeError, ValueError):
            return 0.0
    return {"today": sum(_c(r) for r in rs if r.get("date") == d),
            "month": sum(_c(r) for r in rs if str(r.get("date") or "").startswith(m)),
            "total": sum(_c(r) for r in rs), "n": len(rs),
            "last": max((str(r.get("ts") or "") for r in rs), default=""),
            "engine": str(max(rs, key=lambda r: str(r.get("ts") or "")).get("engine") or "") if rs else ""}


def _load_runs() -> list[dict]:
    try:
        from bot.dashboard import _load_daily_byte_runs
        return _load_daily_byte_runs()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("supply_chain: 실행 기록을 읽지 못해 비용 칸을 비웁니다: %s", exc)
        return []


def _src(r: dict, label: str) -> str:
    """원문 링크 — 열리지 않는 주소는 그렇다고 적는다(AI 가 적은 주소라 틀릴 수 있다)."""
    if not r.get("url"):
        return _e(r.get("source") or "")
    return (f'<a href="{_e(r["url"])}" rel="noopener" target="_blank">{label} ↗</a>'
            + (' <span class="sc-hi">⚠ 주소가 열리지 않음 — 제목으로 다시 찾아보십시오</span>' if r.get("link") == "dead" else ""))


def _stock_chips(e: dict, mine: set[str]) -> str:
    out = []
    for x in e.get("stocks") or []:
        c, own = x.get("code") or "", x.get("code") in mine
        nm = f'<a href="lookup/{_e(c)}">{_e(x["name"])}</a>' if c else _e(x["name"])
        out.append(f'<span class="sc-chip{" sc-mine" if own else ""}">{"⭐ " if own else ""}{nm}'
                   + (f' · {_e(x["effect"])}' if x.get("effect") else "") + '</span>')
    return f'<div class="sc-chips"><span class="sc-src">관련 종목(AI 의견)</span>{"".join(out)}</div>' if out else ""


def stock_counts(evs: list[dict], today: _date, days: int = 30) -> list[tuple[str, str, int, Counter]]:
    """최근 `days` 일 기록에 자주 나온 상장사 — (이름, 코드, 기록 수, 방향별 수). 코드가 있으면 코드로, 없으면 이름으로 묶는다."""
    cut = (today - timedelta(days=days)).isoformat()
    got: dict[str, list] = {}
    for e in evs:
        if e.get("date", "") < cut:
            continue
        for x in e.get("stocks") or []:
            r = got.setdefault(x.get("code") or _norm(x["name"]), [x["name"], x.get("code") or "", 0, Counter()])
            r[2] += 1
            r[3][x.get("effect") or "방향 없음"] += 1
    return [tuple(r) for r in sorted(got.values(), key=lambda r: (-r[2], r[0]))]


def _mine() -> set[str]:
    try:
        from bot.earn_results import mine
        return mine()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("supply_chain: 관심·보유 종목을 못 읽음: %s", exc)
        return set()


def render_page(store: dict, today: _date, *, new_keys: set[str] | None = None,
                runs: list[dict] | None = None, mine: set[str] | None = None) -> str:
    from bot.dashboard import _SCREENER_CSS
    evs = [e for e in store.get("events") or [] if e.get("bucket") in _BNAME]          # 넣었다가 되돌린 묶음의 기록은 저장에만 남는다
    mine = mine or set()
    # NEW = 오늘 수록된 기록(저장된 `added` 에서) — 호출부가 넘기지 않아도(자정·목록 재생성) 같은 표시가 나온다(독립 리뷰).
    new_keys = set(new_keys or ()) | {event_key(e) for e in evs if e.get("added") == today.isoformat()}
    by_b = Counter(e["bucket"] for e in evs)
    by_t = Counter(e.get("type") for e in evs)
    total = len(evs)
    span = f"{min(e['date'] for e in evs)} ~ {max(e['date'] for e in evs)}" if evs else "—"
    P = ['<div class="sc-head"><div><h1 style="margin:0">전략 공급망·정책 통제 트래커</h1>'
         f'<div class="sc-sub">기준 {today.isoformat()}(KST) · 수록 기간 {_e(span)} · {len(BUCKETS)}개 버킷</div>'
         '<div class="sc-sub">AI가 웹 검색으로 찾은 실제 보도·공시·정부 발표를 화·금 08:30 에 누적합니다 — '
         '사실 여부는 각 기록의 원문 링크로 확인하십시오.</div></div>'
         f'<div class="sc-total">{total}건<small>누적</small></div></div>']
    # 비용 — 다른 대시보드와 같은 오늘/이번 달/누적(KST). 기록을 못 읽으면 ₩0 대신 사유를 적는다(#43).
    if runs is None:
        P.append('<div class="sc-sub">비용: 실행 기록을 읽지 못해 표시하지 않습니다.</div>')
    else:
        cs = cost_stats(runs, today)
        last = cs["last"][:16].replace("T", " ") if cs["last"] else "—"
        P.append('<div class="stats">'
                 f'<div class="stat"><div class="stat-v">₩{cs["today"]:,.0f}</div><div class="stat-l">오늘 비용</div></div>'
                 f'<div class="stat"><div class="stat-v">₩{cs["month"]:,.0f}</div><div class="stat-l">이번 달</div></div>'
                 f'<div class="stat"><div class="stat-v">₩{cs["total"]:,.0f}</div><div class="stat-l">누적 비용</div></div>'
                 f'<div class="stat"><div class="stat-v">{cs["n"]}회</div><div class="stat-l">수집 실행</div></div>'
                 f'<div class="stat"><div class="stat-v">{_e(last)}</div><div class="stat-l">마지막 수집 (KST)</div></div>'
                 '</div>'
                 '<div class="sc-sub">비용 = Gemini 로 돌린 실행만(Claude 구독으로 돌린 실행은 ₩0) · Daily Byte 비용에 합산됩니다.'
                 + (f' 마지막 수집: {_e(cs["engine"])}' if cs.get("engine") else "") + '</div>')
    # 칸을 누르면 그 묶음의 기록만 남기고 목록으로 내려간다(사용자 2026-12-29)
    P.append('<div class="sc-pills"><button type="button" class="sc-pill sc-pill-on" data-scb="" aria-pressed="true">전체<b>' + str(total) + '건</b></button>' + "".join(
        f'<button type="button" class="sc-pill" data-scb="{b["key"]}" aria-pressed="false"><span class="sc-dot" style="background:{b["color"]}"></span>{_e(b["name"])}'
        f'<b>{by_b.get(b["key"], 0)}건</b>' + ("" if by_b.get(b["key"]) else '<span class="sc-src">다음 수집(화·금 08:30)에 최근 30일치를 찾습니다</span>') + '</button>' for b in BUCKETS) + '</div>'
        '<div class="sc-sub">칸을 누르면 그 묶음의 기록만 모아 보여 줍니다.</div>')
    # 다가오는 정책 절벽
    up = [c for c in store.get("cliffs") or [] if c["date"] >= today.isoformat()]
    rows = []
    for c in up:
        dd = (_date.fromisoformat(c["date"]) - today).days
        src = _src(c, _e(c.get("source") or "원문"))
        rows.append(f'<div class="sc-cliff"><span class="sc-cliff-d">{_e(c["date"].replace("-", "."))}</span>'
                    f'<span class="sc-dday{" sc-dday-near" if dd <= 14 else ""}">D-{dd}</span>'
                    f'<div class="sc-cliff-t">{_e(c["title"])}</div><div class="sc-body">{_e(c.get("body"))}</div>'
                    f'<div class="sc-src">출처 · {src}</div></div>')
    watch = (f'<div class="sc-body" style="margin-top:8px"><b>지켜보는 중</b> · {_e(store["watching"])}</div>'
             if store.get("watching") else "")
    P.append('<div class="sc-card"><h2>다가오는 정책 절벽</h2>'
             f'<div class="sc-sub">시행일까지 남은 날짜는 {today.isoformat()}(KST) 기준입니다.</div>'
             + ("".join(rows) or '<div class="sc-sub">확인된 다가오는 일정이 없습니다.</div>') + watch + '</div>')
    # 자주 나온 종목
    top_s = stock_counts(evs, today)
    if top_s:
        P.append('<div class="sc-card"><h2>자주 나온 종목 <span class="sc-src">최근 30일</span></h2>'
                 '<div class="sc-sub">기록에 AI 가 붙인 관련 상장사입니다. 방향(수혜·부담)은 AI 의견이고 매매 의견이 아닙니다. ⭐ = 내 관심·보유 종목</div>'
                 '<div class="sc-chips">' + "".join(
                     f'<span class="sc-chip{" sc-mine" if c in mine else ""}">{"⭐ " if c in mine else ""}'
                     + (f'<a href="lookup/{_e(c)}">{_e(nm)}</a>' if c else _e(nm)) + f' <b>{n}건</b> '
                     + _e(" · ".join(f"{k} {v}" for k, v in ef.most_common())) + '</span>' for nm, c, n, ef in top_s[:24]) + '</div></div>')
    # 차트
    if evs:
        first = _week_start(min(_date.fromisoformat(e["date"]) for e in evs))
        weeks = []
        w = first
        while w <= _week_start(today):
            weeks.append(w)
            w += timedelta(days=7)
        weeks = weeks[-12:]
        wk = Counter((e["bucket"], _week_start(_date.fromisoformat(e["date"]))) for e in evs)
        series = {b["key"]: [wk.get((b["key"], w), 0) for w in weeks] for b in BUCKETS}
        legend = " ".join(f'<span><span class="sc-dot" style="background:{b["color"]}"></span>{_e(b["name"])}</span>'
                          for b in BUCKETS)
        P.append('<div class="sc-card"><h2>버킷별 주별 추이</h2><div class="sc-sub">월~일 합산 · 가로축은 주 시작일</div>'
                 + _svg_lines(weeks, series) + f'<div class="sc-legend">{legend}</div></div>')
        days = [(today - timedelta(days=i)) for i in range(29, -1, -1)]
        dc = Counter(e["date"] for e in evs)
        dv = [dc.get(d.isoformat(), 0) for d in days]
        ma = [sum(dv[max(0, i - 6): i + 1]) / len(dv[max(0, i - 6): i + 1]) for i in range(len(dv))]
        top = max(zip(dv, days, strict=True), key=lambda t: (t[0], t[1]))
        P.append('<div class="sc-card"><h2>일별 신규 이벤트</h2>'
                 f'<div class="sc-sub">막대 = 일별 건수(보도일 기준) · 주황 선 = 최근 7일 이동평균 · 최고 {top[1].month}/{top[1].day} · {top[0]}건</div>'
                 + _svg_bars([f"{d.month}/{d.day}" for d in days], dv, ma=ma) + '</div>')
        wv = Counter(_week_start(_date.fromisoformat(e["date"])) for e in evs)
        P.append('<div class="sc-card"><h2>주별 신규 이벤트</h2>'
                 f'<div class="sc-sub">주황 막대는 진행 중인 이번 주 · 이번 주 {wv.get(_week_start(today), 0)}건</div>'
                 + _svg_bars([f"{w.month}/{w.day}" for w in weeks], [wv.get(w, 0) for w in weeks],
                             highlight_last=True, show_vals=True) + '</div>')

    def dist(title, sub, items):
        return (f'<div class="sc-card"><h2>{title}</h2><div class="sc-sub">{sub}</div>' + "".join(
            f'<div class="sc-bar"><span><span class="sc-dot" style="background:{col}"></span>{_e(nm)}</span>'
            f'<span><b>{n}건</b> · {n / total * 100 if total else 0:.0f}%</span></div>'
            f'<div class="sc-track"><div class="sc-fill" style="width:{n / total * 100 if total else 0:.1f}%;background:{col}"></div></div>'
            for nm, n, col in items) + '</div>')
    P.append(dist("버킷별", f"전체 {total}건의 버킷별 분포",
                  [(b["name"], by_b.get(b["key"], 0), b["color"]) for b in BUCKETS]))
    P.append(dist("신호 유형별", "뉴스·보도 / 사업·투자 / 정책·규제 비중",
                  [(t, by_t.get(t, 0), c) for t, c in zip(TYPES, ("#3c6e8f", "#2e7d4f", "#6b4fa0"), strict=True)]))
    by_r = Counter(e.get("region") or "표시 없음" for e in evs)
    P.append(dist("나라별", "어느 나라에서 나온 소식인가",
                  [(k, n, "#2a7380") for k, n in by_r.most_common(8)]))
    # 키워드 사전
    kw = ['<details class="sc-card sc-kw"><summary>모니터링 키워드</summary><div class="sc-sub">버킷별 검색 키워드·법안·감시 기관 — 정기 수집은 이 사전으로 돕니다.</div>']
    for b in BUCKETS:
        kw.append(f'<h3 style="margin:14px 0 4px"><span class="sc-dot" style="background:{b["color"]}"></span>{_e(b["name"])}'
                  f' <span class="sc-src">수록 {by_b.get(b["key"], 0)}건</span></h3>')
        kw.append('<div class="sc-sub">국문</div><div class="sc-chips">' + "".join(f'<span class="sc-chip">{_e(x)}</span>' for x in b["ko"]) + '</div>')
        kw.append('<div class="sc-sub">영문</div><div class="sc-chips">' + "".join(f'<span class="sc-chip sc-chip-en">{_e(x)}</span>' for x in b["en"]) + '</div>')
        kw.append('<div class="sc-sub">주요 법안·규정</div>' + "".join(f'<div class="sc-code">{_e(x)}</div>' for x in b["codes"]))
        kw.append('<div class="sc-sub">감시 기관·기업</div><div class="sc-chips">' + "".join(f'<span class="sc-chip">{_e(x)}</span>' for x in b["watch"]) + '</div>')
    P.append("".join(kw) + '</details>')
    # 기록 목록
    from bot.year_fold import Years
    shown = evs[:400]
    per = Counter(e["date"][:7] for e in shown)
    years, items, ym = Years(per, now=datetime.combine(today, datetime.min.time(), _KST)), [], ""
    for e in shown:
        if e["date"][:7] != ym:                                  # 달마다 접고(가장 최근 달만 펼침) 해가 바뀌면 한 번 더 접는다
            items.append(("</details>" if ym else "") + years.at(e["date"]) + f'<details class="sc-mo"{"" if ym else " open"}><summary>{e["date"][:4]}년 {int(e["date"][5:7])}월 <span class="sc-src">{per[e["date"][:7]]}건</span></summary>')
            ym = e["date"][:7]
        k = event_key(e)
        src = _src(e, f'원문 보기 · {_e(e.get("source") or "")}')
        own = any(x.get("code") in mine for x in e.get("stocks") or [])
        items.append(
            f'<div class="sc-ev" data-b="{_e(e["bucket"])}" data-t="{_e(e.get("type"))}" data-r="{_e(e.get("region"))}" data-i="{_e(e.get("impact"))}"{" data-m" if own else ""}><div class="sc-ev-meta">{_e(e["date"].replace("-", "."))} · {_e(e.get("type"))} · '
            f'<span class="sc-dot" style="background:{_BCOLOR.get(e["bucket"], "#888")}"></span>{_e(_BNAME.get(e["bucket"], ""))}'
            + (f'<span class="sc-tag{" sc-hi" if e["impact"] == "상" else ""}">영향 {_e(e["impact"])}</span>' if e.get("impact") else "")
            + ('<span class="sc-new">NEW</span>' if k in new_keys else "") + '</div>'
            f'<div class="sc-ev-t">{_e(e["title"])}</div>'
            f'<div class="sc-src">{_e(e.get("source"))}{" · " + _e(e["region"]) if e.get("region") else ""}</div>'
            f'<div class="sc-body">{_e(e.get("summary"))}</div>'
            + (f'<div class="sc-what"><b>그래서</b> · {_e(e["so_what"])}</div>' if e.get("so_what") else "") + _stock_chips(e, mine) +
            '<div class="sc-chips">' + "".join(f'<span class="sc-chip">{_e(t)}</span>' for t in e.get("tags") or []) + '</div>'
            f'<div class="sc-src">{src}</div></div>')
    items.append(("</details>" if ym else "") + years.end())
    P.append(f'<div class="sc-card" id="sc-list"><h2>기록 목록 <span id="sc-n">{total}건</span></h2>'
             + '<div class="sc-tools"><input type="search" id="sc-q" placeholder="제목·요약·종목·키워드 찾기" aria-label="기록 찾기">'
             + _pick("sc-type", "모든 유형", TYPES) + _pick("sc-reg", "모든 나라", sorted(r for r in by_r if r != "표시 없음"))
             + '<label><input type="checkbox" id="sc-hi">영향 큰 것만</label>'
             + ('<label><input type="checkbox" id="sc-me">⭐ 내 종목만</label>' if mine else "") + '</div>'
             + '<div class="sc-sub">영향 크기·「그래서」·관련 종목은 AI 의견이며 2026-12-30 이후 수집분부터 붙습니다.</div>'
             + '<div class="sc-sub" id="sc-none" hidden>조건에 맞는 기록이 없습니다.</div>'
             + ("".join(items) if shown else '<div class="sc-sub">아직 기록이 없습니다 — 화·금 08:30 KST 에 수집합니다.</div>') + '</div>')
    P.append('<div class="sc-foot">수집: Claude(구독) 또는 Gemini 2.5 Pro 의 웹 검색. 날짜는 각국 관보·보도 기준이며 연장·유예 여부는 '
             '수시로 바뀔 수 있습니다. 투자 권유가 아닙니다.</div>')
    head = _SCREENER_CSS.replace("<title>Screener — Archive</title>", "<title>공급망·정책 통제 트래커</title>", 1)
    # Daily Byte 목록과 같은 nav(사용자 2026-12-23 "Daily bite 와 같게") + 돌아갈 Daily Byte 링크
    nav = ('<div class="nav"><a href="market.html">🌍 홈</a> · <a href="index.html">🦉 종목분석</a> · '
           '<a href="daily_byte.html">📰 Daily Byte</a> · <a href="daily_inst.html">🏦 Daily 기관매수</a></div>')
    from bot.ideas import CSS as BOX
    from bot.ideas import panel
    return head + CSS + f'<style>{BOX}.sc-wrap .guide{{font-size:13px;margin:10px 0}}.sc-wrap .guide summary{{cursor:pointer}}</style><div class="sc-wrap">{nav}{P[0]}{panel("supply")}{"".join(P[1:])}</div><script>{JS}</script></body></html>'


def regenerate_page(store: dict | None = None, *, new_keys: set[str] | None = None) -> bool:
    from bot.dashboard import ARCHIVE_ROOT, _inject_update_banner, _write_text_if_changed
    refresh()
    store = store if store is not None else load_store()
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    return _write_text_if_changed(ARCHIVE_ROOT / PAGE, _inject_update_banner(render_page(
        store, today_kst(), new_keys=new_keys, runs=_load_runs(), mine=_mine())))


# ── 실행 ────────────────────────────────────────────────────────────────────────
def generate(*, archive: bool = True) -> tuple[str, float] | None:
    """수집 → 해석 → 누적 → 페이지·아카이브 → (텔레그램 본문, 비용 원). 키·응답이 없으면 None."""
    import time as _time
    t0 = _time.monotonic()
    from bot.daily_kr_flow import _effective_key
    api_key = _effective_key()
    if not api_key:
        log.error("supply_chain: GOOGLE_API_KEY missing")
        return None
    today = today_kst()
    store = load_store()
    if store.get("_read_failed"):
        return None
    fresh = empty_buckets(store)
    prompt, oldest = build_prompt(store, today)
    from bot import brief_ai
    from bot.screener import _USD_TO_KRW
    try:
        raw, pt, ot, engine = brief_ai.write(prompt, api_key=api_key, label="supply_chain", thinking_budget=THINKING_BUDGET,
                                             ok=lambda t: parse_ai(t, today, oldest=oldest) is not None)
    except Exception as exc:                                    # noqa: BLE001
        log.exception("supply_chain: AI call failed: %s", exc)
        return None
    cost_krw = (pt * 1.25 + ot * 10.0) / 1e6 * _USD_TO_KRW
    from bot.us_market_daily import _log_usage
    if pt or ot:                                               # Claude 구독으로 썼으면 요금이 없다
        _log_usage(pt, ot, cost_krw)
    got = parse_ai(raw, today, oldest=oldest)
    if got is None:
        log.warning("supply_chain: AI 답을 JSON 으로 읽지 못했습니다 — 기록 없이 끝냅니다(머리 200자: %r)", (raw or "")[:200])
        return None
    got["events"] = in_window(got["events"], fresh, today)
    _verify_stocks(got["events"])
    check_links(got["events"] + got["cliffs"])
    added = merge(store, got, today)
    if archive:
        save_store(store)
        regenerate_page(store, new_keys={event_key(a) for a in added})
    text = telegram_text(store, added, today)
    if archive:
        _save_archive(text, cost_krw, _time.monotonic() - t0, len(added), engine)
        try:
            from bot.dashboard import regenerate_daily_byte_index
            regenerate_daily_byte_index()
        except Exception as exc:                                # noqa: BLE001
            log.warning("supply_chain: daily_byte regen failed: %s", exc)
    return text, cost_krw


def _save_archive(body: str, cost_krw: float, elapsed: float, n_new: int, engine: str = "") -> None:
    """Daily Byte 목록에 한 카드로(kind=supply_chain) — 비용·시각이 다른 브리프와 같은 자리에 남는다."""
    from bot.us_market_daily import _ARCHIVE_DIR
    now = datetime.now(_KST)
    d = Path(_ARCHIVE_DIR) / now.date().isoformat()
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{now:%H%M%S}_supply_chain.json").write_text(json.dumps({
            "ts": now.isoformat(timespec="seconds"), "date": now.date().isoformat(), "kind": "supply_chain",
            "body": body, "cost_krw": round(cost_krw, 4), "elapsed_sec": round(elapsed, 1), "new": n_new, "engine": engine},
            ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log.warning("supply_chain: archive write failed: %s", exc)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    import dotenv
    dotenv.load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    try:
        from bot import feed_health
        feed_health.mark("supply_chain")
    except Exception:                                          # noqa: BLE001
        pass
    res = generate()
    if res:
        from bot.us_market_daily import push_telegram_sync
        push_telegram_sync(res[0])
        print(res[0][:600])
        print(f"\n--- cost: ₩{res[1]:.1f}")
    else:
        print("수집 실패 또는 키 없음 — 위 로그를 보십시오.")
        raise SystemExit(1)                                    # 성공으로 끝나면 systemd 도 감사도 실패를 모른다
