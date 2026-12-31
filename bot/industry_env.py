"""♻️ 환경·수처리 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
lan|매립·소각|쓰레기를 묻거나 태운다.|새로 짓기 어려워 자리를 가진 회사가 값을 정한다. 남은 매립 용량을 볼 것.|
cwa|건설폐기물|건물을 부순 콘크리트를 부숴 골재로 판다.|재건축·철거가 줄면 바로 준다.|
haz|지정·의료폐기물|병원과 공장의 위험한 폐기물.|허가가 진입장벽이다. 병원 폐기물은 코로나 뒤에 줄었다.|
rec|자원 재활용|고철·귀금속·플라스틱을 다시 판다.|금속값이 이익을 정한다.|
wat|상하수도 운영|물을 걸러 보내고 하수를 받아 처리한다.|요금이 정해져 이익이 고르다. 지방정부가 돈을 늦게 주는지 볼 것.|
eqp|수처리 설비·막|물을 거르는 막과 정화 설비.|수주 산업이라 원가를 넘기는 공사가 섞인다.|
upw|초순수|반도체를 씻는 아주 깨끗한 물.|반도체 공장이 지어질 때 주문이 나온다.|
pip|상수도관·계량|물 나르는 관과 새는 곳을 찾는 장비.|나라 예산과 낡은 관 교체를 따라간다.|
air|대기오염 방지|공장 굴뚝의 먼지와 가스를 거른다.|발전소·제철소 규제가 세지면 주문이 난다. 해외 공사 손실을 볼 것.|
hom|정수기|집과 사무실에 빌려주는 정수기.|빌려 쓰는 집이 느는지. 해외, 특히 말레이시아 성장을 볼 것.|
pol|환경 정책|매립 금지, 배출권, 물값.|규칙이 시행되는 날부터 처리값이 바뀐다.|
""")
BANDS = (("쓰레기", "lan cwa haz rec"), ("물", "wat eqp upw pip"), ("공기와 집", "air hom"), ("규칙", "pol"))

COS = _cos("""
060150.KQ|인선이엔티|Insun ENT|cwa lan rec pol|건설폐기물 1위권
067900.KQ|와이엔텍|Y-Entec;YNTEC|lan|여수 산단 매립·소각
151860.KQ|KG에코솔루션|KG Eco Solution;KG ETS|lan|폐기물·KG스틸 지주
010780.KS|아이에스동서|IS Dongseo|cwa rec|건설폐기물·배터리 재활용
038870.KQ|에코바이오|Eco Bio Holdings|lan|매립지 가스
009440.KS|KC그린홀딩스|KC Green Holdings|air lan|환경 지주
119650.KS|KC코트렐|KC Cottrell|air|굴뚝 먼지 제거
126880.KQ|제이엔케이글로벌|JNK Global;제이엔케이히터|air|공업용 히터·수소
347000.KQ|센코|Senko|air|가스 센서
163280.KQ|에어레인|Airrane|air|기체 분리막
025320.KQ|시노펙스|Synopex|eqp upw|필터·막
076080.KQ|웰크론한텍|Welcron Hantec|eqp|수처리·에너지 설비
002150.KS|도화엔지니어링|Dohwa Engineering|wat eqp|상하수도 설계
002990.KS|금호건설|Kumho E&C|eqp|하수처리 시공
060260.KQ|뉴보텍|Newbotec|pip|상하수도관
000970.KS|한국주철관|Korea Cast Iron Pipe|pip|상수도 주철관
021240.KS|코웨이|Coway|hom|정수기 1위
WM|웨이스트매니지먼트|Waste Management|lan haz rec|미국 폐기물 1위
RSG|리퍼블릭서비스|Republic Services|lan rec|미국 폐기물 2위
WCN|웨이스트커넥션스|Waste Connections|lan|미국·캐나다 폐기물
CLH|클린하버스|Clean Harbors|haz|위험 폐기물
CWST|카셀라|Casella Waste|lan|미국 동북부 폐기물
ECL|에코랩|Ecolab|upw eqp|물 관리·위생
XYL|자일럼|Xylem|eqp pip|펌프·계량
VLTO|베랄토|Veralto|eqp|수질 분석
PNR|펜테어|Pentair|eqp hom|정수·수영장
AWK|아메리칸워터|American Water Works|wat|미국 상수도 1위
BMI|배저미터|Badger Meter|pip|수도 계량기
MWA|뮬러워터|Mueller Water|pip|밸브·소화전
ERII|에너지리커버리|Energy Recovery|eqp|바닷물 담수화 부품
VIE.PA|베올리아|Veolia|wat lan haz upw|프랑스, 세계 1위
SVT.L|세번트렌트|Severn Trent|wat|영국 상하수도
UU.L|유나이티드유틸리티스|United Utilities|wat|영국 상하수도
TOM.OL|톰라|Tomra|rec|노르웨이, 재활용 선별기 1위
6370.T|구리타공업|Kurita Water;栗田工業|upw eqp|초순수
6368.T|오르가노|Organo;オルガノ|upw|초순수, TSMC 공급
6254.T|노무라마이크로|Nomura Micro Science;野村マイクロ|upw|초순수
9793.T|다이세키|Daiseki;ダイセキ|haz|폐유·폐액 처리
5857.T|ARE홀딩스|ARE Holdings|rec|귀금속 재활용
9336.T|다이에이환경|Daiei Kankyo;大栄環境|lan|일본 매립
3402.T|도레이|Toray;東レ|eqp|물 거르는 막
8422.TW|클린어웨이|Cleanaway;可寧衛|lan haz|대만 매립
8341.TW|르유|Sunny Friend;日友|haz|대만 의료폐기물
6803.TWO|에코브|ECOVE;崑鼎|lan|대만 소각 운영
6581.TW|대만강련|Taiwan Steel Union;鋼聯|rec|제철 먼지 재활용
8936.TWO|궈퉁|Kuo Toong;國統|pip eqp|대만 상수도관·담수화
300070.SZ|비위안|Originwater;碧水源|eqp|중국 막
600008.SS|서우촹환경|Beijing Capital Eco;首创环保|wat|중국 상하수도
603568.SS|웨이밍환경|Weiming Environment;伟明环保|lan|중국 소각
000967.SZ|잉펑환경|Infore Environment;盈峰环境|lan|청소차
0257.HK|광대환경|China Everbright Environment;光大環境|lan wat|중국 소각 1위
0371.HK|북경수무|Beijing Enterprises Water;北控水務|wat|중국 물 1위
0270.HK|광동투자|Guangdong Investment;粵海投資|wat|홍콩에 물 공급
0586.HK|해라창업|China Conch Venture;海螺創業|lan|중국 소각
0855.HK|중국수무|China Water Affairs;中國水務|wat|중국 상수도
""")

CLAIMS = _claims("""
021240.KS|hom|가정·사무실|sales|2026-11|3분기 매출 1조 4,261억원(+13.7%), 영업이익 2,608억원(+7.3%)이다. 해외 매출이 26.2% 늘었다.|https://biz.sbs.co.kr/amp/article/20000344736
060150.KQ|cwa|건설·철거 회사|sales|2026-08|2분기 매출 503억원(-0.2%), 영업이익 23억원(-38.1%)이다.|https://etfshopping.com/stock/060150/earnings
060150.KQ|pol|수도권 지자체|plan|2026-01|1월 1일부터 수도권 생활쓰레기를 그대로 묻는 것이 금지됐다. 66개 시·군·구 가운데 33곳은 민간 소각장에 맡겨야 한다.|https://www.newsis.com/view/NISX20260102_0003463344
RSG|lan|미국 지자체·기업|sales|2026-10|3분기 매출이 8.2% 늘었고 올해 전망을 올렸다.|https://www.waste360.com/industry-insights/republic-services-raises-2026-financial-guidance-following-q3-results
WM|lan|미국 지자체·기업|sales|2026-10|3분기에 쓰레기 양은 줄었고, 의료폐기물 부문 이익은 33% 늘었다.|https://www.wastedive.com/news/waste-recycling-earnings-results-q3-2026/873335/
VIE.PA|wat|세계 지자체·공장|sales|2026-11|1~9월 매출 약 333억 유로, 상각 전 이익 54억 유로다. 3분기에 성장이 빨라졌다.|https://www.veolia.com/en/our-media/press-releases/nine-months-2026-key-figures
""")

EXPORTS = _prices("""
wfl|물|물 여과·정화기|842121|eqp
gfl|공기|기체 여과·정화기|842139|air
cat|공기|촉매 변환·분진 여과기|8421320000|air
act|물|활성탄|3802100000|eqp
ion|물|이온교환 수지|3914|upw
flw|물|유량 측정기|902610|pip
cip|물|주철관|7303|pip
aci|수입|활성탄 수입|<3802100000|eqp
scr|재활용|고철|7204|rec
""")

PLANTS = (
    Plant("수도권", "생활쓰레기 직매립 금지 시행 2년째", "060150.KQ", "2027년", "시행 중", "공공 소각장이 모자란 곳은 민간에 맡깁니다"),
    Plant("프랑스", "베올리아 2026년 실적 발표", "VIE.PA", "2027년 2월 17일", "예정", "회사가 밝힌 날짜입니다"),
    Plant("한국", "페트병 재생원료 의무 15%로 올리기", "", "2027년", "예고", "2026년은 10%입니다. 고시 개정안을 예고했고 확정됐는지는 확인하지 못했습니다", "https://www.vegannews.co.kr/news/article.html?no=386168"),
)

_W = r"폐기물|쓰레기|매립|소각|재활용|고철|수처리|하수|상수도|정수|폐수|초순수|담수화|분리막|여과|필터|집진|대기오염|탈황|환경|waste|landfill|recycl|incinerat|water|sewage|desalin|filtration|membrane|environment|emission|sanitation|垃圾|固废|廢棄物|废弃物|環保|环保|水务|水務|污水|廃棄物|水処理|超純水"
TOPIC = Topic(
    key="ind_env", emoji="♻️", title="환경·수처리", short="환경·수처리", unit="분야", db="industry/env.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="환경·수처리", core=re.compile(_W + r"|처리\s*단가|반입|톤당|tipping|tariff|concession", re.I),
    strong=re.compile(r"폐기물|소각|매립|재활용|수처리|하수|상수도|폐수|초순수|담수화|집진|탈황|탈질|정수", re.I), weak=re.compile(r"(?!)"),
    kinds=(("upw", r"초순수"), ("haz", r"의료폐기물|지정폐기물"), ("cwa", r"건설폐기물|순환골재"), ("rec", r"재활용|고철"), ("lan", r"소각|매립|폐기물"), ("air", r"집진|탈황|탈질|대기"), ("pip", r"상수도관|주철관|계량기|관로"), ("wat", r"상수도|하수도|위탁\s*운영"), ("eqp", r"수처리|하수|폐수|담수화|막여과|정수장"), ("hom", r"정수기")),
    what="**환경·수처리** 폐기물 처리값과 소각·매립 허가, 직매립 금지 시행, 환경 회사 인수·매각, 하수·담수화·초순수 수주, 정수기 실적", skip="증권사 목표가·주가 등락과 캠페인·행사 소식은 빼십시오. 수주는 상대·금액·기간을 적고, 우선협상과 본계약을 가르십시오.", weak_word="용도 미상 계약")

ENV = Industry(
    key="env", topic=TOPIC, bands=BANDS, page="ind_env.html", hint="인선이엔티, 초순수, 소각",
    lead="쓰레기는 묻을 곳이 모자라 태우는 값이 오르기 쉬운 산업입니다. 다만 국내 건설폐기물은 철거가 줄어 어렵고, 물 쪽은 반도체 공장이 지어질 때 주문이 납니다.",
    market=("2026년 1월 1일부터 수도권에서 생활쓰레기를 그대로 묻는 것이 금지됐고, 66개 시·군·구 중 33곳은 소각장이 모자라 민간에 맡겨야 합니다.", "https://www.newsis.com/view/NISX20260102_0003463344"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|준공|가동|revenue|sales|net (?:income|profit|loss)|profit|EBITDA|earnings|売上|営業利益|营收|净利",
          "order": r"계약|체결|수주|낙찰|선정|인수|contract|agreement|order|award|acqui|合同|订单|受注",
          "test": r"입찰|우선협상|인허가|협의|양해각서|실증|bid|permit|negotiat|pilot|\bMOU\b"},
    labels={"sales": "실적·가동", "order": "계약·인수", "test": "입찰·허가", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 시설이 돌고 있다, order=계약·인수를 확정했다, test=입찰·우선협상·허가 중, plan=계획·정책",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="쓰레기를 치우고 물을 대는 일은 수출 통계에 잡히지 않아 기계와 재료만 보입니다.", fact="처리값이 오르나, 남은 매립 자리가 얼마나 되나, 물 설비 주문이 나오나")
