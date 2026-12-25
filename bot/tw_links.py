"""대만 월매출 ↔ 한국·미국 상장사 연결표 — 대만 숫자가 나왔을 때 어느 종목을 볼지(사용자 2026-12-27).

관계는 셋뿐이다. **고객**(대만 회사가 그 회사에 판다) · **지분·장기계약** · **같은 제품**(경쟁사이자 같은 업황).
앞의 둘은 거래 관계를 말하는 것이라 근거 주소가 있어야만 적는다(웹 검색으로 찾았고 전문을 읽은 것은 아니다). 같은 제품은 사업 내용이 겹친다는 뜻일 뿐 거래가 있다는 말이 아니다.
같이 움직인 정도는 저장된 숫자로 잰다 — 대만 단계의 월매출 전년비와 한국 수출 품목의 전년비.
"""
from __future__ import annotations

from typing import NamedTuple

from bot.tw_supply import STAGES

REL = {"c": "고객", "p": "지분·장기계약", "r": "같은 제품"}


class Link(NamedTuple):
    src: str                    # 대만 회사코드(여럿이면 공백) 또는 @단계
    rel: str
    tk: str
    name: str
    what: str
    url: str


_TF = "https://www.trendforce.com/news/"
_KGI = "https://www.kgi.com.hk/zh-cn/-/media/files/kgishk/research-reports/tw-reports/it-hardware_01072026e.pdf"
_AWS = "https://www.taiwannews.com.tw/en/news/6480283"
_COLD = "https://ground.news/article/nvidia-standardizes-vera-rubin-liquid-cooling-names-four-cold-plate-suppliers_797c41"

_L = f"""
2330|c|NVDA|엔비디아|AI 칩 위탁생산|{_TF}2026/06/01/news-vera-rubin-buildout-nvidia-reportedly-pushes-tsmc-above-20-revenue-share-power-and-cooling-suppliers-benefit/
2330|c|000660.KS|SK하이닉스|HBM4 맨 아래 칩(베이스 다이) 생산|https://digitimes.com/news/a20260424VL208/sk-hynix-tsmc-hbm4-dram.html
3661|c|AMZN|아마존|자체 AI 칩 설계 서비스|{_TF}2026/03/20/news-csps-accelerate-asic-push-in-2h26-challenging-nvidia-as-mediatek-guc-alchip-benefit/
3443|c|GOOGL|알파벳|자체 서버 칩 설계 서비스|{_TF}2026/03/20/news-csps-accelerate-asic-push-in-2h26-challenging-nvidia-as-mediatek-guc-alchip-benefit/
2454|c|GOOGL|알파벳|구글 TPU 설계 협력|{_TF}2026/10/19/news-mediateks-google-tpu-v9-shipments-may-slip-to-1q28-asic-race-heats-up-as-taiwan-firms-eye-new-opportunities/
2317|c|NVDA|엔비디아|AI 서버 랙 조립|https://wccftech.com/nvidia-vera-rubin-ai-servers-are-already-in-development-by-foxconn/
2382 3231|c|NVDA|엔비디아|GB300 서버 조립|https://news.ltn.com.tw/news/focus/breakingnews/5315359
2317 2382|c|GOOGL|알파벳|구글 TPU 서버 랙 조립|{_KGI}
6669|c|AMZN|아마존|AWS 자체 칩 서버 랙 조립|{_KGI}
2345|c|AMZN|아마존|트레이니엄3 가속기 카드|{_AWS}
3665|c|AMZN|아마존|서버용 고속 케이블|{_AWS}
3017 2308|c|NVDA|엔비디아|베라 루빈 냉각판|{_COLD}
3324|c|NVDA|엔비디아|베라 루빈 냉각판|https://www.aiposthub.com/en/auras-3324-november-revenue-hits-nt-4-186-billion-breaking-nt-4-billion-for-the-first-time-winning-nvidia-vera-rubin-cold-plates-asic-coolin-en-227de5/
2449|c|NVDA|엔비디아|AI 칩 최종 검사|https://cryptobriefing.com/nvidia-kyec-high-volume-production-april-2027/
3037 3189|c|NVDA|엔비디아|AI 칩용 패키지 기판|{_TF}2026/12/01/news-ibiden-eyes-jpy-2t-expansion-more-capacity-for-intel-emib-taiwan-firms-could-win-more-nvidia-substrate-orders/
6488|p|MU|마이크론|10년 웨이퍼 공급계약과 5억 달러 지원|https://www.tomshardware.com/tech-industry/semiconductors/micron-commits-500-million-to-globalwafers-texas-wafer-plant-as-it-raises-us-spending-to-250-billion
2408|p|SNDK|샌디스크|10억 달러 투자와 여러 해 D램 공급계약|https://www.tradingview.com/news/tradingview:5ff336b486794:0-sandisk-to-invest-1-0-billion-in-nanya-and-launch-multi-year-dram-supply-deal/
2408|p|000660.KS|SK하이닉스|자회사 솔리다임이 지분 투자|{_TF}2026/03/26/news-nand-leaders-bet-on-taiwans-dram-maker-why-kioxia-sandisk-and-sk-hynix-back-nanya-techs-2-5b-private-placement/
1476|c|NKE|나이키|기능성 의류|https://www.taipeitimes.com/News/biz/archives/2026/10/07/2003865510
1476|c|LULU|룰루레몬|기능성 의류|https://www.taipeitimes.com/News/biz/archives/2026/10/07/2003865510
9910|c|NKE|나이키|운동화|https://sgbonline.com/exec-feng-tay-footwear-manufacturing-sales-trend-swings-positive-in-october/
2383|r|000150.KS|두산|AI 서버용 동박적층판 — 엔비디아 납품을 놓고 겨룬다|https://www.digitimes.com/news/a20251121PD242.html
2330|r|005930.KS|삼성전자|파운드리|
2330|r|INTC|인텔|파운드리·패키징|
2303 5347 6770|r|000990.KS|DB하이텍|8인치 파운드리|
2303 5347 6770|r|GFS|글로벌파운드리스|구형 공정 파운드리|
2303 5347 6770|r|TSEM|타워 세미컨덕터|아날로그·전력 파운드리|
2454|r|QCOM|퀄컴|스마트폰 칩|
3034|r|108320.KS|LX세미콘|디스플레이 구동 칩|
6415|r|MPWR|모놀리식 파워|전력 관리 칩|
@asic|r|AVGO|브로드컴|맞춤형 AI 칩|
@asic|r|MRVL|마벨|맞춤형 AI 칩|
@asic|r|399720.KQ|가온칩스|칩 설계 서비스|
@asic|r|200710.KQ|에이디테크놀로지|칩 설계 서비스|
2408|r|MU|마이크론|D램|
2408|r|005930.KS|삼성전자|D램|
2344|r|080220.KQ|제주반도체|저용량 메모리|
8299|r|440110.KQ|파두|SSD 컨트롤러|
8299|r|SIMO|실리콘모션|SSD 컨트롤러|
@osat|r|AMKR|앰코|패키징·검사|
3711 6239|r|067310.KQ|하나마이크론|메모리 패키징|
3711 6239|r|036540.KQ|SFA반도체|메모리 패키징|
2449|r|131970.KQ|두산테스나|시스템 반도체 검사|
6147 8150|r|061970.KQ|LB세미콘|디스플레이 구동 칩 후공정|
6515|r|095340.KQ|ISC|검사용 소켓|
6515|r|058470.KQ|리노공업|검사용 소켓·핀|
6223|r|FORM|폼팩터|프로브 카드|
6223|r|131290.KQ|티에스이|프로브 카드|
3131 3583|r|079370.KQ|제우스|습식 세정 장비|
2404 6139|r|045100.KQ|한양이엔지|반도체 공장 설비|
2467 6187|r|042700.KS|한미반도체|패키징 장비|
1773|r|357780.KQ|솔브레인|반도체용 화학소재|
3105|r|SWKS|스카이웍스|통신용 전력증폭기|
3105|r|QRVO|코보|통신용 전력증폭기|
3081 2455 4979 3363|r|LITE|루멘텀|광통신 레이저·부품|
3081 2455 4979 3363|r|COHR|코히런트|광통신 레이저·부품|
3163 4977 3234|r|AAOI|어플라이드 옵토|광모듈|
8358 4989|r|020150.KS|롯데에너지머티리얼즈|동박|
8358 4989|r|336370.KS|솔루스첨단소재|동박|
@substrate|r|009150.KS|삼성전기|AI 칩용 패키지 기판|
@substrate|r|353200.KS|대덕전자|패키지 기판|
@substrate|r|011070.KS|LG이노텍|패키지 기판|
3189|r|222800.KQ|심텍|메모리용 기판|
2368 3044 2313|r|007660.KS|이수페타시스|AI 서버·네트워크용 다층기판|
2368 3044 2313|r|TTMI|TTM 테크놀로지스|서버·방산용 다층기판|
2327 2492 3026|r|009150.KS|삼성전기|MLCC|
2327 2492 3026|r|001820.KS|삼화콘덴서|MLCC|
2327|r|VSH|비셰이|저항·커패시터|
@server|r|DELL|델|AI 서버|
@server|r|SMCI|슈퍼마이크로|AI 서버|
@server|r|HPE|HPE|AI 서버|
@cooling|r|VRT|버티브|데이터센터 냉각|
@cooling|r|083450.KQ|GST|액침·온도조절 장비|
@cooling|r|053080.KQ|케이엔솔|액침냉각|
2308|r|VRT|버티브|데이터센터 전원|
6121 3211 6781|r|006400.KS|삼성SDI|서버 백업 배터리|
3533 3665|r|APH|암페놀|서버 커넥터·케이블|
3533|r|TEL|TE 커넥티비티|서버 커넥터·소켓|
3665|r|CRDO|크레도|서버용 고속 케이블|
2345|r|ANET|아리스타|데이터센터 스위치|
2345|r|CLS|셀레스티카|데이터센터 스위치 제조|
5388 3596|r|CSCO|시스코|네트워크 장비|
2409 3481|r|034220.KS|LG디스플레이|패널|
3008 3406|r|011070.KS|LG이노텍|스마트폰 카메라|
3376 3548|r|060720.KQ|KH바텍|폴더블폰 힌지|
1519 1503 1513 1514|r|267260.KS|HD현대일렉트릭|변압기·배전반|
1519 1503 1513 1514|r|298040.KS|효성중공업|변압기·차단기|
1519 1503 1513 1514|r|010120.KS|LS ELECTRIC|배전반·변압기|
1519|r|GEV|GE 버노바|변압기|
1513 1514|r|ETN|이튼|배전 장비|
1605 1609 1608|r|001440.KS|대한전선|전력 케이블|
1605 1609 1608|r|006260.KS|LS|전력 케이블(LS전선)|
2049|r|004380.KS|삼익THK|직선 가이드|
2049|r|TKR|팀켄|베어링·직선 운동 부품|
2603 2609 2615|r|011200.KS|HMM|컨테이너선|
2603 2609 2615|r|ZIM|짐 라인|컨테이너선|
2610 2618|r|003490.KS|대한항공|항공 화물·여객|
2002|r|005490.KS|POSCO홀딩스|철강|
2002|r|NUE|뉴코|철강|
1301 1303 1326|r|011170.KS|롯데케미칼|석유화학|
1301 1303 1326|r|051910.KS|LG화학|석유화학|
9904 9910|r|241590.KS|화승엔터프라이즈|운동화 위탁생산|
1476 1477|r|111770.KS|영원무역|의류 위탁생산|
1476 1477|r|105630.KS|한세실업|의류 위탁생산|
2912|r|282330.KS|BGF리테일|편의점|
"""

LINKS: tuple[Link, ...] = tuple(Link(s, *r) for s, *r in ((c, *rest) for srcs, *rest in (x.split("|") for x in _L.strip().splitlines()) for c in srcs.split()))

# 대만 단계 옆에 놓고 잴 한국 수출 품목(trade/export_catalog 이름)
PAIRS: dict[str, tuple[str, ...]] = {
    "mem": ("D램", "플래시메모리"), "osat": ("D램", "메모리 복합칩(MCP)"), "equip": ("반도체 제조장비", "반도체 검사장비"), "material": ("실리콘 웨이퍼",),
    "ccl": ("동박", "인쇄회로기판(PCB)"), "substrate": ("인쇄회로기판(PCB)",), "pcb": ("인쇄회로기판(PCB)",), "passive": ("MLCC",), "server": ("D램", "SSD 등 보조기억장치", "D램 모듈"),
    "network": ("통신장비",), "panel": ("OLED 모듈", "LCD 모듈"), "phone": ("카메라 모듈 등", "휴대폰 부품"), "heavy": ("초대형 변압기(1만kVA 초과)", "고압 전선·케이블"),
    "robot": ("감속기·기어·볼스크루", "공작기계"), "auto": ("자동차부품",), "fab": ("프로세서·컨트롤러",), "fabless": ("기타 집적회로",)}

LAGS = range(-3, 4)             # +n = 대만이 n달 먼저
MONTHS, MIN_N = 60, 36


def corr(a: list[float], b: list[float]) -> float | None:
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (va * vb) ** .5 if va and vb else None


def together(tw: dict[str, float], kr: dict[str, float], add) -> dict | None:
    """두 전년비 계열의 상관 — 같은 달, 그리고 석 달 안에서 가장 높은 어긋남. 모든 어긋남을 **같은 달들**로 잰다(어긋남마다 표본이 다르면 견줄 수 없다)."""
    ms = [m for m in sorted(tw) if all(add(m, k) in kr for k in LAGS)][-MONTHS:]
    if len(ms) < MIN_N:
        return None
    r = {k: corr([tw[m] for m in ms], [kr[add(m, k)] for m in ms]) for k in LAGS}
    if None in r.values():
        return None
    best = max(r, key=lambda k: (r[k], -abs(k)))
    return {"r0": round(r[0], 2), "lag": best, "r": round(r[best], 2), "n": len(ms)}


def pairs(cos: dict, rev: dict, ym: str) -> list[dict]:
    from bot import tw_revenue as tr
    from bot.memory_cycle import item
    from trade import export_flow as ef
    if not ef.db_path().exists():
        return []
    out, con = [], tr.sqlite3.connect(f"file:{ef.db_path()}?mode=ro", uri=True, timeout=5)
    try:
        for s in STAGES:
            if not PAIRS.get(s.key):
                continue
            tw = {m: y for m, _v, y in tr.series([c for c in s.codes if c in cos], rev, ym) if y is not None}
            for name in PAIRS[s.key]:
                k = {m: u for m, (u, _k) in ef.series(con, item(name)).items()}
                ky = {m: p for m, v in k.items() if (p := tr.pct(v, k.get(tr.add_months(m, -12)))) is not None}
                t = together(tw, ky, tr.add_months)
                if t:
                    last = max(ky)
                    out.append({"s": s.key, "sn": s.name, "k": name, "hs": item(name).key, "ty": tw[max(tw)], "tm": max(tw), "ky": ky[last], "km": last} | t)
    finally:
        con.close()
    return sorted(out, key=lambda x: -x["r"])


def table() -> list[dict]:
    """한국·미국 종목마다 이어진 대만 회사·단계(화면이 최근 매출을 붙인다)."""
    out: dict[str, dict] = {}
    for x in LINKS:
        r = out.setdefault(x.tk, {"t": x.tk, "n": x.name, "m": "KR" if x.tk.endswith((".KS", ".KQ")) else "US", "l": []})
        r["l"].append([x.src, x.rel, x.what, x.url])
    return list(out.values())


def check(out=print) -> int:
    """근거 글이 열리고 그 회사 이름이 있는지, 한국 종목명이 DART 와 맞는지. 화면은 바꾸지 않는다."""
    from bot.chain_map import fetch, squash
    from bot.dart_client import get_dart
    bad, dart = 0, get_dart()
    en = {"NVDA": "nvidia", "000660.KS": "hynix", "AMZN": "a", "GOOGL": "google", "MU": "micron", "SNDK": "sandisk", "NKE": "nike", "LULU": "lululemon", "000150.KS": "doosan"}
    en["AMZN"] = "aws"
    for x in dict.fromkeys((i.tk, i.name, i.url) for i in LINKS if i.url):
        try:
            hit = en[x[0]] in squash(fetch(x[2])) or (x[0] == "AMZN" and "amazon" in squash(fetch(x[2])))
            out(f"{'✅' if hit else '❌ 원문에 그 회사 이름이 없습니다'} {x[1]} {x[2]}")
            bad += not hit
        except Exception as exc:                                # noqa: BLE001 — 막힌 언론사는 판정 불가
            out(f"❓ 원문을 열지 못했습니다({type(exc).__name__}) {x[1]} {x[2]}")
    for tk, name in dict.fromkeys((i.tk, i.name) for i in LINKS if i.tk.endswith((".KS", ".KQ"))):
        real = dart.stock_code_to_name(tk[:6]) if dart else None
        if real and squash(name) not in squash(real) and squash(real) not in squash(name):
            bad += 1
            out(f"❌ {tk} 목록 {name} ↔ DART {real}")
    out(f"연결 {len(LINKS)}줄 · 한국·미국 종목 {len(table())}곳 · 어긋남 {bad}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(check())
