"""🛍️ 소비재 부문별 성장 — 회사가 분기 공시에 적은 부문·제품·지역별 매출이 어디서 빨라지고 느려지나.

원천(무료 · AI 0): 미국 SEC EDGAR — 회사 전체는 companyconcept, 부문은 10-Q·10-K 의 XBRL 원본(`*_htm.xml`). 한국 DART — 정기보고서의
재무제표 원본(`fnlttXbrl.xml`, ZIP). 해석은 `bot.xbrl_segments` 하나가 한다. 한국은 주석까지 XBRL 로 내는 회사만 부문이 나온다.
그 밖의 나라는 회사 전체 매출만 — 대만 FinMind(거래소 공시), 유럽·일본·중국·홍콩은 야후(`sync_world`, 회사마다 엿새에 한 번).
성장률은 **같은 보고서가 적은 1년 전 값**과 견준다. 4분기는 연간에서 앞 세 분기를 빼서 만들고 그렇게 표시한다.
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot import xbrl_segments as xs

log = logging.getLogger("bot.consumer_growth")
KST = timezone(timedelta(hours=9))
KEEP = 9                              # 회사마다 되짚는 보고서 수(2년 남짓 — 한 건에 1년 전 값도 있어 3년이 보인다)
BUDGET_SEC = 1500
RETRY_DAYS = 14                       # 부문 숫자가 없던 보고서를 다시 볼 간격은 없다(보고서는 안 바뀐다) — 받기에 실패한 것만 다시

US = {
    "식음료": "KO PEP KDP MNST CELH ZVIA FIZZ COCO SAM STZ TAP MDLZ HSY GIS KHC CPB SJM CAG HRL TSN PPC MKC LW POST BRBR SMPL FRPT VITL UTZ HAIN FLO",
    "외식": "MCD SBUX CMG YUM YUMC QSR DPZ WING DRI TXRH CAKE BROS CAVA SG SHAK EAT PZZA WEN",
    "의류·신발": "NKE LULU DECK CROX UAA VFC RL PVH LEVI COLM GAP ANF AEO URBN FIGS TPR BOOT VSCO WWW",
    "뷰티·생활용품": "EL ELF COTY ULTA OLPX PG CL KMB CHD CLX HELE IPAR EPC NWL",
    "유통": "WMT TGT COST FIVE OLLI DG DLTR ROST TJX BURL BBY HD LOW TSCO WSM RH ETSY CHWY KR BBWI SIG DKS ASO",
    "레저·내구재": "PII BC HOG YETI HAS MAT PTON GOLF FOXF THO WGO SONO MHK WHR WMG",
}
KR = {
    "뷰티·생활용품": "아모레퍼시픽 LG생활건강 에이피알 코스맥스 한국콜마 브이티 클리오 실리콘투 씨앤씨인터내셔널 마녀공장 토니모리 애경산업 달바글로벌",
    "식음료": "삼양식품 농심 오뚜기 CJ제일제당 오리온 빙그레 롯데웰푸드 롯데칠성 하이트진로 대상 풀무원 KT&G 매일유업 하림지주 더본코리아",
    "의류·신발": "F&F 영원무역 한세실업 신세계인터내셔날 더네이쳐홀딩스 감성코퍼레이션 화승엔터프라이즈",
    "유통": "신세계 롯데쇼핑 현대백화점 이마트 BGF리테일 GS리테일 호텔신라",
    "레저·내구재": "코웨이 쿠쿠홈시스 골프존 하이브 JYP Ent.",
}

# 화면에 적는 이름 — 국내에서 쓰는 브랜드 이름. 없으면 티커 그대로.
KO = dict(x.split(" ", 1) for x in (
    "KO 코카콜라|PEP 펩시코|KDP 큐리그 닥터페퍼|MNST 몬스터|CELH 셀시어스|ZVIA 제비아|FIZZ 내셔널 베버리지|COCO 비타코코|SAM 보스턴 비어|STZ 컨스텔레이션|TAP 몰슨 쿠어스|MDLZ 몬델리즈|HSY 허쉬|GIS 제너럴 밀스|KHC 크래프트 하인즈|"
    "CPB 캠벨|SJM 스머커|CAG 콘아그라|HRL 호멜|TSN 타이슨|PPC 필그림스|MKC 맥코믹|LW 램 웨스턴|POST 포스트|BRBR 벨링 브랜즈|SMPL 심플리 굿 푸드|FRPT 프레시펫|VITL 바이탈 팜스|UTZ 우츠|HAIN 헤인 셀레셜|FLO 플라워스|"
    "MCD 맥도날드|SBUX 스타벅스|CMG 치폴레|YUM 얌 브랜즈|YUMC 얌 차이나|QSR 버거킹(RBI)|DPZ 도미노피자|WING 윙스톱|DRI 다든|TXRH 텍사스 로드하우스|CAKE 치즈케이크팩토리|BROS 더치 브로스|CAVA 카바|SG 스위트그린|SHAK 쉐이크쉑|EAT 브링커(칠리스)|PZZA 파파존스|WEN 웬디스|"
    "NKE 나이키|LULU 룰루레몬|DECK 데커스(호카·어그)|CROX 크록스|UAA 언더아머|VFC VF(노스페이스·반스)|RL 랄프 로렌|PVH PVH(캘빈클라인)|LEVI 리바이스|COLM 컬럼비아|GAP 갭|ANF 아베크롬비|AEO 아메리칸 이글|URBN 어반 아웃피터스|FIGS 피그스|TPR 태피스트리(코치)|BOOT 부트 반|VSCO 빅토리아 시크릿|WWW 울버린|"
    "EL 에스티로더|ELF 엘프 뷰티|COTY 코티|ULTA 울타 뷰티|OLPX 올라플렉스|PG P&G|CL 콜게이트|KMB 킴벌리클라크|CHD 처치앤드와이트|CLX 클로락스|HELE 헬렌 오브 트로이|IPAR 인터파퓸|EPC 에지웰|NWL 뉴웰|"
    "WMT 월마트|TGT 타깃|COST 코스트코|FIVE 파이브빌로|OLLI 올리스|DG 달러 제너럴|DLTR 달러 트리|ROST 로스|TJX TJX|BURL 벌링턴|BBY 베스트바이|HD 홈디포|LOW 로우스|TSCO 트랙터 서플라이|WSM 윌리엄스 소노마|RH RH|ETSY 엣시|CHWY 츄이|KR 크로거|BBWI 배스앤바디웍스|SIG 시그넷|DKS 딕스 스포팅|ASO 아카데미|"
    "PII 폴라리스|BC 브런즈윅|HOG 할리데이비슨|YETI 예티|HAS 해즈브로|MAT 마텔|PTON 펠로톤|GOLF 아쿠쉬네트(타이틀리스트)|FOXF 폭스 팩토리|THO 토르|WGO 위네바고|SONO 소노스|MHK 모호크|WHR 월풀|WMG 워너뮤직").split("|"))


NO_10Q = {"LKNCY", "BUD", "DOLE", "ONON", "AS", "BIRK", "MNSO", "NVO", "BTI", "HLN"}      # 미국에 분기 보고서(10-Q)를 내지 않는 해외 회사


def _trend_companies() -> list[tuple[str, str, str, str]]:
    """(나라, 티커 또는 회사명, 이름, 갈래)."""
    from bot.trend_catalog import TRENDS
    out = []
    for t in TRENDS:
        for n, tk, _d in t.cos:
            if tk.endswith((".KS", ".KQ")):
                out.append(("KR", n, n, t.group))
            elif "." not in tk and tk not in NO_10Q:
                out.append(("US", tk, n, t.group))
    return out


def _codes() -> dict[str, str]:
    from bot.trend_catalog import TRENDS
    return {n: tk[:6] for t in TRENDS for n, tk, _d in t.cos if tk.endswith((".KS", ".KQ"))}


TREND_CO = _trend_companies()
CODE = _codes()
for _a, _k, _n, _c in TREND_CO:
    if _a == "US":
        KO.setdefault(_k, _n)


def universe() -> list[tuple[str, str, str]]:
    """(나라, 티커 또는 회사명, 갈래)."""
    kr = [(("JYP Ent." if n == "JYP" else n), cat) for cat, s in KR.items() for n in s.split() if n != "Ent."]
    base = [("US", t, cat) for cat, s in US.items() for t in s.split()] + [("KR", n, cat) for n, cat in kr]
    seen = {(a, k) for a, k, _c in base}
    for a, k, _n, cat in TREND_CO:                               # 트렌드 화면에 적힌 한국·미국 회사는 실적도 받는다
        if (a, k) not in seen:
            seen.add((a, k))
            base.append((a, k, cat))
    return base


def db_path() -> Path:
    return Path.home() / ".tradingagents" / "consumer_growth" / "consumer.db"


_SCHEMA = """
CREATE TABLE IF NOT EXISTS co(id TEXT PRIMARY KEY, mk TEXT, tk TEXT, name TEXT, cat TEXT, why TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS q(co TEXT, axis TEXT, member TEXT, ym TEXT, s TEXT, e TEXT, v REAL, py REAL, how TEXT, acc TEXT, PRIMARY KEY(co, axis, member, ym)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS doc(co TEXT, acc TEXT, form TEXT, filed TEXT, ok INTEGER, n INTEGER, why TEXT, at TEXT, PRIMARY KEY(co, acc)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lab(co TEXT, member TEXT, name TEXT, PRIMARY KEY(co, member)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS cur(co TEXT PRIMARY KEY, c TEXT);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(_SCHEMA)
    return con


def back(ym: str, n: int) -> str:
    y, m = divmod(int(ym[:4]) * 12 + int(ym[5:]) - 1 - n, 12)
    return f"{y}-{m + 1:02d}"


def pct(a: float | None, b: float | None) -> float | None:
    return round((a / b - 1) * 100, 1) if a is not None and b and b > 0 else None


# ── 원천 ─────────────────────────────────────────────────────────────
class Blocked(RuntimeError):
    """원천이 막혔다 — 이번 실행은 여기서 멈춘다."""


class SEC:
    """미국 — 이 레포가 이미 쓰는 EDGAR 세션(이름표·초당 요청 제한)을 그대로 쓴다."""

    def ident(self, tk: str) -> tuple[str, str]:
        from bot import edgar_client as ec
        cik = ec._ticker_to_cik(tk)
        if not cik:
            raise LookupError("SEC 티커 목록에서 못 찾았습니다")
        return cik, tk

    def docs(self, cik: str) -> list[dict]:
        from bot import edgar_client as ec
        r = ((ec._submissions(cik) or {}).get("filings") or {}).get("recent") or {}
        rows = [{"acc": a, "form": f, "filed": d, "doc": p} for a, f, d, p in zip(r.get("accessionNumber") or [], r.get("form") or [], r.get("filingDate") or [], r.get("primaryDocument") or [])]
        return [x for x in rows if x["form"] in ("10-Q", "10-K") and x["doc"]][:KEEP]

    def read(self, cik: str, d: dict) -> tuple[bytes, dict[str, str]]:
        from bot import edgar_client as ec
        url = ec._ARCH_BASE.format(cik=int(cik), acc=d["acc"].replace("-", "")) + "/" + d["doc"].rsplit(".", 1)[0] + "_htm.xml"
        return ec._get(url, timeout=60).content, {}

    def total(self, cik: str) -> list[xs.Fact]:
        """회사 전체 — 가장 최근까지 이어지는 매출 계정 하나."""
        from bot import edgar_client as ec
        best: list[xs.Fact] = []
        for con in xs.REVENUE[:3]:
            units = ((ec._fetch_concept(cik, "us-gaap", con) or {}).get("units") or {}).get("USD") or []
            last: dict[tuple, tuple] = {}
            for u in units:
                s, e = xs._d(u.get("start")), xs._d(u.get("end"))
                if s and e and u.get("val") is not None and (u.get("filed") or "") >= last.get((s, e), ("",))[0]:
                    last[(s, e)] = (u.get("filed") or "", float(u["val"]))
            fs = [xs.Fact("all", "", s, e, v) for (s, e), (_f, v) in last.items()]
            if fs and (not best or max(f.end for f in fs) > max(f.end for f in best)):
                best = fs
        return best


class DART:
    CODE = {"사업": "11011", "반기": "11012"}

    def __init__(self):
        from bot.dart_client import dart_ready, get_dart
        self.dart = get_dart()
        if not dart_ready(self.dart):
            raise Blocked("DART_API_KEY 가 없습니다")
        self.key = self.dart.api_key

    def ident(self, name: str) -> tuple[str, str]:
        if name in CODE:                                         # 종목코드를 아는 회사는 이름 표기가 달라도 찾는다
            corp = self.dart.stock_code_to_corp_code(CODE[name])
            if not corp:
                raise LookupError("DART 회사 목록에 그 종목코드가 없습니다")
            return corp, CODE[name]
        hit = [h for h in self.dart.find_by_name(name) if h.get("stock_code") and h["name"].replace(" ", "").lower() == name.replace(" ", "").lower()]
        if len(hit) != 1:
            raise LookupError("DART 회사 목록에서 같은 이름을 못 찾았습니다")
        return hit[0]["corp_code"], hit[0]["stock_code"]

    def docs(self, corp: str) -> list[dict]:
        from trade.scripts.probe_dart_revenue import _fetch_report_list
        out = []
        for r in _fetch_report_list(self.key, corp, days=900):
            nm = str(r.get("report_nm") or "")
            if "보고서" not in nm or "첨부" in nm:
                continue
            code = next((c for k, c in self.CODE.items() if k in nm), "")
            if not code and "분기" in nm:
                code = "11013" if ".03)" in nm else "11014"
            if code:
                out.append({"acc": str(r["rcept_no"]), "form": code, "filed": str(r.get("rcept_dt") or "")})
        return out[:KEEP]

    def read(self, corp: str, d: dict) -> tuple[bytes, dict[str, str]]:
        import requests
        try:
            r = requests.get("https://opendart.fss.or.kr/api/fnlttXbrl.xml", params={"crtfc_key": self.key, "rcept_no": d["acc"], "reprt_code": d["form"]}, timeout=60)
        except requests.RequestException as exc:
            raise RuntimeError(type(exc).__name__) from None         # 예외 문구에 인증키가 든 주소가 실린다
        if r.content[:2] != b"PK":
            body = r.content[:300].decode("utf-8", "ignore")
            if ">020<" in body:
                raise Blocked("DART 하루 사용한도를 넘었습니다")
            if ">013<" in body or ">014<" in body:
                return b"", {}
            raise RuntimeError(f"HTTP {r.status_code} · ZIP 이 아닌 응답")
        return xs.dart_zip(r.content)

    def total(self, corp: str) -> list[xs.Fact]:
        return []


# ── 저장 ─────────────────────────────────────────────────────────────
def save(con: sqlite3.Connection, co: str, acc: str, fs: list[xs.Fact], names: dict[str, str]) -> int:
    """한 보고서(또는 회사 전체 계열). 돌려주는 값은 저장한 최근 분기의 부문 항목 수."""
    n = 0
    with con:
        for f, py in xs.pairs(fs, xs.QUARTER):
            row = (co, f.axis, f.member, xs.ym(f.end), f.start.isoformat(), f.end.isoformat(), f.v, py, "", acc)
            if py is None:                                       # 이 보고서의 1년 전 칸 — 그 분기 보고서가 직접 적은 것이 있으면 그대로 둔다
                con.execute("INSERT OR IGNORE INTO q VALUES(?,?,?,?,?,?,?,?,?,?)", row)
                continue
            con.execute("INSERT OR REPLACE INTO q VALUES(?,?,?,?,?,?,?,?,?,?)", row)
            n += f.axis != "all"
        for f, py in xs.pairs(fs, xs.YEAR):                      # 4분기 = 연간 − 앞 세 분기
            ym = xs.ym(f.end)
            # 달이 아니라 날짜로 찾는다 — 12·12·12·16주로 나누는 회사(펩시코·코스트코)는 석 달 간격이 아니다
            got = con.execute("SELECT v, py, e FROM q WHERE co=? AND axis=? AND member=? AND how='' AND s>=? AND e<? ORDER BY e DESC",
                              (co, f.axis, f.member, (f.start - timedelta(days=3)).isoformat(), (f.end - timedelta(days=60)).isoformat())).fetchall()
            if len(got) != 3:
                continue
            v = f.v - sum(g[0] for g in got)
            pv = py - sum(g[1] for g in got) if py is not None and all(g[1] is not None for g in got) else None
            top = max(g[0] for g in got)
            if not 0 < v <= top * 4 or (pv is not None and pv <= 0):
                continue                                         # 부문을 다시 나눈 해 — 뺀 값이 뜻을 잃는다
            if con.execute("SELECT 1 FROM q WHERE co=? AND axis=? AND member=? AND ym=? AND how='' AND py IS NOT NULL", (co, f.axis, f.member, ym)).fetchone():
                continue
            s = (datetime.fromisoformat(got[0][2]) + timedelta(days=1)).date().isoformat()
            con.execute("INSERT OR REPLACE INTO q VALUES(?,?,?,?,?,?,?,?,?,?)", (co, f.axis, f.member, ym, s, f.end.isoformat(), v, pv, "y", acc))
            n += f.axis != "all"
        for m in {f.member for f in fs if f.member}:
            con.execute("INSERT OR REPLACE INTO lab VALUES(?,?,?)", (co, m, xs.member_name(m, names)))
    return n


def sync(*, out=print, src: dict | None = None, now: datetime | None = None, budget_sec: float = BUDGET_SEC, only: set[str] | None = None) -> dict:
    now, t0, con = now or datetime.now(KST), time.time(), connect()
    at, res, dead = now.isoformat(timespec="minutes"), {"docs": 0, "bad": 0, "left": 0}, {}
    kinds = src if src is not None else {"US": SEC, "KR": DART}
    live: dict = {}
    try:
        for mk, key, cat in universe():
            if only and key not in only:
                continue
            if mk in dead or time.time() - t0 > budget_sec:
                res["left"] += 1
                continue
            cid = f"{mk}:{key}"
            try:
                s = live.setdefault(mk, None) or kinds[mk]()
                live[mk] = s
                oid, tk = s.ident(key)
                docs = s.docs(oid)
                done = dict(con.execute("SELECT acc, ok FROM doc WHERE co=?", (cid,)))
                new = [d for d in docs if done.get(d["acc"]) != 1]
                if new:
                    save(con, cid, "total", s.total(oid), {})
                why = "" if docs else "정기보고서를 못 찾았습니다"
                for d in reversed(new):                          # 오래된 것부터 — 연간에서 뺄 앞 분기가 먼저 있어야 한다
                    n, ok, w = 0, 1, ""
                    try:
                        xml, names = s.read(oid, d)
                        n = save(con, cid, d["acc"], xs.facts(xml), names) if xml else 0
                        w = "" if n else "부문별 매출이 XBRL 로 적혀 있지 않습니다"
                        if not xml and d["filed"].replace("-", "") >= (now - timedelta(days=14)).strftime("%Y%m%d"):
                            ok, w = 0, "XBRL 이 아직 올라오지 않았습니다(다음에 다시 확인)"
                    except Blocked:
                        raise
                    except Exception as exc:                     # noqa: BLE001 — 한 보고서의 오류가 나머지를 막지 않게
                        ok, w = 0, f"{type(exc).__name__}: {str(exc)[:90]}"
                        res["bad"] += 1
                    res["docs"] += 1
                    with con:
                        con.execute("INSERT OR REPLACE INTO doc VALUES(?,?,?,?,?,?,?,?)", (cid, d["acc"], d["form"], d["filed"], ok, n, w, at))
                    if res["bad"] >= 8 and res["bad"] == res["docs"]:
                        raise Blocked(w)
                    if time.time() - t0 > budget_sec:
                        break
            except Blocked as exc:
                dead[mk], why, tk = str(exc), str(exc), ""
                res["left"] += 1
            except LookupError as exc:
                why, tk = str(exc).strip("'"), ""
            except Exception as exc:                             # noqa: BLE001
                log.warning("consumer_growth: %s 실패 — %s", cid, exc)
                why, tk = f"확인 중 오류({type(exc).__name__})", ""
            with con:
                con.execute("INSERT INTO co VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET tk=CASE WHEN excluded.tk<>'' THEN excluded.tk ELSE tk END, cat=excluded.cat, why=excluded.why, at=excluded.at",
                            (cid, mk, tk, key, cat, why, at))
        with con:
            con.execute("INSERT OR REPLACE INTO meta VALUES('at',?)", (at,))
            con.execute("INSERT OR REPLACE INTO meta VALUES('dead',?)", (" · ".join(f"{k} {v}" for k, v in dead.items()),))
        out(f"보고서 {res['docs']}건 읽음 · 실패 {res['bad']}건 · 남은 회사 {res['left']}곳{' · 멈춤: ' + str(dead) if dead else ''} · {time.time() - t0:.0f}초")
        return res | {"dead": dead}
    finally:
        con.close()


# ── 한국·미국 밖 ─────────────────────────────────────────────────────
WORLD_SEC, WORLD_DAYS = 900, 6        # 하루에 쓰는 시간 · 한 회사를 다시 묻는 간격(실패한 회사는 이튿날)


def world() -> list[tuple[str, str, str, str]]:
    """(나라, 야후 티커, 이름, 갈래) — 트렌드에 적힌 한국·미국 밖의 회사."""
    from bot.trend_catalog import TRENDS, land
    out = {}
    for t in TRENDS:
        for n, tk, _d in t.cos:
            if (m := land(tk)) not in ("KR", "US"):
                out.setdefault(tk, (m, tk, n, t.group))
    return list(out.values())


def pull(tk: str) -> tuple[str, list[tuple[str, float]]]:
    """(통화, [(끝난 날, 매출)]). 못 받으면 LookupError."""
    if tk.endswith((".TW", ".TWO")):
        from bot.longfin import recent
        rs = recent(tk)
        return rs[-1][5], [(r[0], float(r[2])) for r in rs]
    import yfinance as yf

    from bot.abroad_quarters import loud, money
    t = yf.Ticker(tk)
    with loud():
        df = t.quarterly_income_stmt
    if df is None or df.empty or "Total Revenue" not in df.index:
        raise LookupError("야후에 분기 매출이 없습니다")
    rs = [(d.date().isoformat(), float(v)) for d, v in df.loc["Total Revenue"].items() if v == v]
    try:
        info = t.info or {}
    except Exception:                                            # noqa: BLE001 — 요약이 막혀도 매출은 받았다
        info = {}
    return money(t, info), rs


def periods(rs: list[tuple[str, float]]) -> list[tuple[str, str, float, float | None]]:
    """[(시작, 끝, 매출, 1년 전)] — 끝난 날의 간격으로 분기인지 반기인지 가른다(유럽·홍콩은 반기만 내는 회사가 많다)."""
    d = sorted((datetime.fromisoformat(e).date(), v) for e, v in dict(rs).items() if v > 0)
    gap = min(((b[0] - a[0]).days for a, b in zip(d, d[1:])), default=0)
    n = 3 if 80 <= gap <= 100 else 6 if 170 <= gap <= 195 else 0
    if not n:
        return []
    return [(back(xs.ym(e), n - 1) + "-01", e.isoformat(), v, next((w for p, w in d if 350 <= (e - p).days <= 380), None)) for e, v in d]


def sync_world(*, out=print, now: datetime | None = None, get=pull, budget_sec: float = WORLD_SEC) -> dict:
    """받은 지 오래된 회사부터. 한 회사의 실패가 나머지를 막지 않고, 첫 여덟이 내리 실패하면 원천이 막힌 것으로 보고 멈춘다."""
    now, t0, con = now or datetime.now(KST), time.time(), connect()
    at, res = now.isoformat(timespec="minutes"), {"ok": 0, "bad": 0, "left": 0}
    try:
        seen = {c: (a, w) for c, a, w in con.execute("SELECT id, at, why FROM co")}

        def due(x):
            a, w = seen.get(f"{x[0]}:{x[1]}") or ("", "")
            return not a or now - datetime.fromisoformat(a) > (timedelta(hours=20) if w else timedelta(days=WORLD_DAYS))
        todo = sorted(filter(due, world()), key=lambda x: (seen.get(f"{x[0]}:{x[1]}") or ("",))[0])
        for i, (mk, tk, name, cat) in enumerate(todo):
            if time.time() - t0 > budget_sec or (res["bad"] >= 8 and not res["ok"]):
                res["left"] = len(todo) - i
                break
            cid, why = f"{mk}:{tk}", ""
            try:
                cur, rs = get(tk)
                ps = periods(rs)
                why = "" if ps else "분기나 반기로 이어지는 매출이 없습니다"
                if ps:
                    with con:
                        con.executemany("INSERT OR REPLACE INTO q VALUES(?,'all','',?,?,?,?,?,'','world')", [(cid, xs.ym(datetime.fromisoformat(e).date()), s, e, v, py) for s, e, v, py in ps])
                        con.execute("INSERT OR REPLACE INTO cur VALUES(?,?)", (cid, cur))
            except Exception as exc:                             # noqa: BLE001 — 한 회사의 오류가 나머지를 막지 않게
                why = str(exc)[:80] if isinstance(exc, LookupError) else f"받지 못했습니다({type(exc).__name__})"
                log.info("consumer_growth: %s — %s", cid, why)
            res["bad" if why else "ok"] += 1
            with con:
                con.execute("INSERT OR REPLACE INTO co VALUES(?,?,?,?,?,?,?)", (cid, mk, tk, name, cat, why, at))
        out(f"해외 회사 {res['ok']}곳 받음 · 실패 {res['bad']}곳 · 남은 {res['left']}곳 · {time.time() - t0:.0f}초")
        return res
    finally:
        con.close()


# ── 읽기 ─────────────────────────────────────────────────────────────
SKIP = ("합계", "조정", "내부", "총계", "Eliminat", "Intersegment", "Reconcil", "Total")
FLOOR = {"US": 20e6, "KR": 5e9}       # 이보다 작은 분기 매출은 순위에 올리지 않는다(표에는 있다)


def rows(con: sqlite3.Connection) -> list[dict]:
    """항목마다 최신 분기·전년비·변화 폭. 회사 전체 한 줄 + 부문들."""
    cos = {r[0]: r[1:] for r in con.execute("SELECT id, mk, tk, name, cat FROM co")}
    lab = {(c, m): n for c, m, n in con.execute("SELECT co, member, name FROM lab")}
    cur = dict(con.execute("SELECT co, c FROM cur"))
    by: dict[tuple, dict] = {}
    for co, axis, m, ym, v, py, how, s, e in con.execute("SELECT co, axis, member, ym, v, py, how, s, e FROM q ORDER BY ym"):
        by.setdefault((co, axis, m), {})[ym] = (v, py, how, s, e)
    new = {}
    for (co, _a, _m), d in by.items():
        new[co] = max(new.get(co, ""), max((y for y, x in d.items() if x[1] is not None), default=""))
    out = []
    for (co, axis, m), d in by.items():
        if co not in cos:
            continue
        mk, tk, name, cat = cos[co]
        nm = lab.get((co, m), "") if axis != "all" else ""
        last = max((y for y, x in d.items() if x[1] is not None), default="")
        if not last or any(w in nm for w in SKIP):
            continue
        tot = by.get((co, "all", ""), {}).get(last)
        v, py, how, s, e = d[last]
        if axis != "all" and tot and v >= tot[0] * .98:
            continue                                             # 회사 전체를 부문 이름으로 한 번 더 적은 줄
        y = pct(v, py)
        prev = next((d[k] for k in (back(last, i) for i in ((3, 2, 4) if mk in FLOOR else (3, 6))) if k in d), None)
        yp = pct(prev[0], prev[1]) if prev else None
        ser = [[k, d[k][0], pct(d[k][0], d[k][1]) if d[k][1] is not None else None, d[k][2]] for k in sorted(d)[-14:]]
        out.append({"co": co, "mk": mk, "tk": tk, "c": KO.get(name, name) if mk == "US" else name, "cat": cat, "axis": axis, "n": nm, "ym": last, "s": s, "e": e, "v": v, "y": y, "yp": yp,
                    "turn": round(y - yp, 1) if None not in (y, yp) else None, "ty": pct(tot[0], tot[1]) if tot else None, "how": how, "ser": ser,
                    "old": last < new[co], "cur": cur.get(co, ""), "rank": axis != "all" and mk in FLOOR and v >= FLOOR[mk] and (py or 0) >= FLOOR[mk] / 4 and last == new[co]})
    return out


def check(out=print) -> int:
    """읽기 전용 점검. 0 정상 · 1 문제 · 2 판정 불가."""
    if not db_path().exists():
        out("❓ 아직 한 번도 받지 않았습니다(타이머가 매일 08:30에 받습니다)")
        return 2
    con = sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True)
    try:
        rs, bad = rows(con), 0
        m = dict(con.execute("SELECT k, v FROM meta"))
        out(f"마지막 확인 {m.get('at', '없음')}{' · ⚠️ ' + m['dead'] if m.get('dead') else ''}")
        for mk, nm in (("US", "미국"), ("KR", "한국")):
            want = [k for a, k, _c in universe() if a == mk]
            have = {r["co"].split(":", 1)[1] for r in rs if r["mk"] == mk}
            seg = {r["co"].split(":", 1)[1] for r in rs if r["mk"] == mk and r["axis"] != "all"}
            ok, no, err = (con.execute(f"SELECT COUNT(*) FROM doc WHERE co LIKE ? AND {w}", (mk + ":%",)).fetchone()[0] for w in ("ok=1 AND n>0", "ok=1 AND n=0", "ok=0"))
            bad += not seg
            out(f"{'✅' if seg else '❌'} {nm} {len(want)}곳 · 회사 매출 {len(have)}곳 · 부문까지 {len(seg)}곳 · 보고서 {ok}건 읽음 · 부문 없음 {no}건 · 실패 {err}건")
            for w, n, ex in con.execute("SELECT why, COUNT(*), MIN(co) FROM doc WHERE co LIKE ? AND ok=0 GROUP BY why ORDER BY 2 DESC LIMIT 3", (mk + ":%",)):
                out(f"   ⚠️ {w} — {n}건(예: {ex})")
            for w, names in con.execute("SELECT why, group_concat(name, ', ') FROM co WHERE mk=? AND why<>'' GROUP BY why", (mk,)):
                out(f"   ⚠️ {w}: {names[:200]}")
            lack = sorted(have - seg)
            if lack:
                out(f"   ℹ️ 부문이 없는 회사 {len(lack)}곳: {', '.join(lack[:25])}")
        want, have = world(), {r["co"] for r in rs if r["axis"] == "all"}
        tried = {c for c, in con.execute("SELECT id FROM co WHERE mk NOT IN ('US','KR')")}
        ids = [f"{m}:{tk}" for m, tk, _n, _c in want]
        n, t = sum(i in have for i in ids), sum(i in tried for i in ids)
        bad += t == len(ids) and n < len(ids) * .6
        out(f"{'❓' if not t else '❌' if n < t * .6 else '✅'} 한국·미국 밖 {len(ids)}곳 · 확인 {t}곳 · 매출과 전년비 {n}곳" + ("" if t == len(ids) else " · 하루에 나눠 받는 중"))
        for w, k, ex in con.execute("SELECT why, COUNT(*), group_concat(name, ', ') FROM co WHERE mk NOT IN ('US','KR') AND why<>'' GROUP BY why ORDER BY 2 DESC LIMIT 4"):
            out(f"   ⚠️ {w} — {k}곳: {ex[:160]}")
        # 대조군 — 한 축의 합이 회사 전체와 맞는가
        tot, sums = {r["co"]: r for r in rs if r["axis"] == "all"}, {}
        for r in rs:
            t = tot.get(r["co"])
            if r["axis"] != "all" and t and t["ym"] == r["ym"]:
                sums[(r["co"], r["axis"])] = sums.get((r["co"], r["axis"]), 0) + r["v"] / t["v"]
        near = sum(.97 <= x <= 1.03 for x in sums.values())
        out(f"{'❓ 합계 대조 — 견줄 것이 없습니다' if not sums else f'ℹ️ 부문 합 = 회사 매출(3% 안): {near}/{len(sums)}묶음 — 소계를 같이 적거나 일부만 나누는 회사는 맞지 않는 것이 정상입니다'}")
        for r in sorted((r for r in rs if r["rank"] and r["turn"] is not None), key=lambda r: -r["turn"])[:5]:
            out(f"   예) {r['c']} {r['n']} {r['ym']} {r['yp']:+.1f}% → {r['y']:+.1f}%")
        return 1 if bad else 0
    finally:
        con.close()


def why(key: str, out=print, src: dict | None = None) -> int:
    """한 회사의 최신 보고서를 그 자리에서 읽어 무엇이 보이는지 — 저장하지 않는다."""
    mk = next((a for a, k, _c in universe() if k == key), "KR" if not key.isascii() else "US")
    s = (src or {"US": SEC, "KR": DART})[mk]()
    oid, _tk = s.ident(key)
    docs = s.docs(oid)
    out(f"{key} · 정기보고서 {len(docs)}건")
    for d in docs[:2]:
        xml, names = s.read(oid, d)
        fs = xs.facts(xml) if xml else []
        out(f"\n{d['form']} {d['filed']} {d['acc']} · 원본 {len(xml):,}바이트 · 매출 칸 {len(fs)}개")
        for f, py in sorted(xs.pairs(fs, xs.QUARTER) + xs.pairs(fs, xs.YEAR), key=lambda x: (x[0].axis, x[0].member, x[0].end)):
            if py is not None:
                out(f"  {f.axis:<4} {xs.member_name(f.member, names) or '(전체)':<24} {f.start}~{f.end} {f.v:>18,.0f} 전년비 {pct(f.v, py)}%  [{f.member}]")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="소비재 부문별 성장")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    ap.add_argument("--world", action="store_true", help="한국·미국 밖 회사만 지금 받는다(무료)")
    ap.add_argument("--why", metavar="티커·회사명")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if a.why:
        from bot.env_keys import env_key
        env_key("DART_API_KEY")
        return why(a.why)
    if a.world:
        from bot.consumer_growth_page import regenerate
        sync_world(out=lambda s: print(s, flush=True), budget_sec=3000)
        regenerate()
        return check()
    if a.check or not a.sync:
        return check()
    from bot.consumer_growth_page import regenerate
    regenerate()                                                 # 첫 실행이 끝나기 전에도 화면이 열리게
    from bot import consumer_trends
    consumer_trends.sync(out=lambda s: print("트렌드:", s, flush=True), find=False)      # 새 후보는 consumer-find.timer(금)
    regenerate()
    sync(out=lambda s: print(s, flush=True))
    regenerate()
    sync_world(out=lambda s: print(s, flush=True))
    print("화면:", "다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
