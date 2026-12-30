"""✈️ 유통·여행·항공 — 분야·상장사·첫 근거·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant

PARTS = _parts("""
dep|백화점|명품·패션을 파는 큰 가게. 외국인이 새 손님이다.|외국인 매출 비중과 증가 속도. 원화가 비싸지면 덜 산다.|
mrt|대형마트·창고형|장보기와 창고형 매장.|쿠팡이 흔들리는 사이 손님이 돌아오는지, 새벽배송 규제가 풀리는지 볼 것.|
cvs|편의점·슈퍼|동네 가게.|점포 수가 한계다. 점포당 매출과 자체 상품을 볼 것.|
onl|온라인 쇼핑|앱으로 사고 다음 날 받는 쇼핑.|매출보다 남는 돈. 사고·규제 비용과 해외(대만) 투자를 볼 것.|
hom|홈쇼핑·가전 유통·렌탈|TV 쇼핑과 가전 매장, 빌려 쓰기.|방송 보는 사람이 줄어든다. 송출료가 부담이다.|
air|항공|여객과 화물.|기름값과 환율. 큰 항공사 합병 뒤 노선과 값이 어떻게 바뀌나.|
hot|호텔·카지노·리조트|방값과 외국인 카지노.|빈방이 얼마나 없나. 중국·일본 손님 비중.|
agy|여행사·예약|여행 상품과 예약 앱.|패키지에서 자유여행으로 옮겨 간다. 예약률과 환율을 볼 것.|
dty|면세점|공항·시내에서 세금 없이 파는 가게.|공항 임대료가 무거우면 나오는 게 이익이다. 보따리상 수수료를 볼 것.|
log|택배·물류|물건을 나르는 일.|쿠팡이 직접 배달하는 만큼 줄고, 주말 배송으로 메운다.|
pol|관광·소비 정책|무비자, 유통 규제, 소비쿠폰.|외국인 입국자 수와 규제 완화 시점.|
""")
BANDS = (("사는 곳", "dep mrt cvs onl hom"), ("떠나는 길", "air hot agy dty"), ("나르는 일", "log"), ("판이 바뀌는 곳", "pol"))

COS = _cos("""
004170.KS|신세계|Shinsegae|dep dty pol|백화점·면세점
023530.KS|롯데쇼핑|Lotte Shopping|dep mrt|백화점·마트
069960.KS|현대백화점|Hyundai Department Store|dep dty|백화점·면세점
139480.KS|이마트|E-Mart;Emart|mrt cvs onl|마트·트레이더스
282330.KS|BGF리테일|BGF Retail|cvs|CU
007070.KS|GS리테일|GS Retail|cvs hom|GS25
CPNG|쿠팡|Coupang|onl log|로켓배송
071840.KS|롯데하이마트|Lotte Himart|hom|가전 매장
021240.KS|코웨이|Coway|hom|정수기 렌탈
003490.KS|대한항공|Korean Air|air|아시아나 합병
180640.KS|한진칼|Hanjin KAL|air|대한항공 지주
089590.KS|제주항공|Jeju Air|air|저비용 항공
272450.KS|진에어|Jin Air|air|저비용 항공
008770.KS|호텔신라|Hotel Shilla|dty hot|면세점·호텔
034230.KS|파라다이스|Paradise|hot|외국인 카지노
114090.KS|GKL|Grand Korea Leisure|hot|외국인 카지노
032350.KS|롯데관광개발|Lotte Tour|hot agy|제주 드림타워
035250.KS|강원랜드|Kangwon Land|hot|내국인 카지노
025980.KQ|아난티|Ananti|hot|리조트
039130.KS|하나투어|Hana Tour|agy|여행사 1위
080160.KQ|모두투어|Mode Tour|agy|여행사
104620.KQ|노랑풍선|Yellow Balloon|agy|여행사
000120.KS|CJ대한통운|CJ Logistics|log|택배 1위
002320.KS|한진|Hanjin|log|택배·항만
089860.KS|롯데렌탈|Lotte Rental|hom|차 빌리기
WMT|월마트|Walmart|mrt onl|세계 최대 유통
AMZN|아마존|Amazon|onl log|온라인 쇼핑
COST|코스트코|Costco|mrt|창고형
TGT|타깃|Target|mrt|마트
MELI|메르카도리브레|MercadoLibre|onl|중남미 쇼핑
UBER|우버|Uber|log|차량 호출·배달
DASH|도어대시|DoorDash|log|배달
BKNG|부킹홀딩스|Booking|agy|예약 1위
ABNB|에어비앤비|Airbnb|agy hot|숙박 공유
EXPE|익스피디아|Expedia|agy|예약
MAR|메리어트|Marriott|hot|호텔 1위
HLT|힐튼|Hilton|hot|호텔
RCL|로열캐리비안|Royal Caribbean|hot|크루즈
DAL|델타항공|Delta|air|미국 항공
UAL|유나이티드항공|United Airlines|air|미국 항공
FDX|페덱스|FedEx|log|택배
3382.T|세븐앤아이|Seven & i;セブン|cvs|세븐일레븐
8267.T|이온|Aeon;イオン|mrt|일본 최대 유통
9202.T|ANA|ANA|air|일본 항공
9201.T|일본항공|Japan Airlines;JAL;日本航空|air|일본 항공
9961.HK|트립닷컴|Trip.com;携程|agy|중국 여행 1위
9618.HK|징둥|JD.com;京东;京東|onl log|중국 쇼핑
1928.HK|샌즈차이나|Sands China;金沙|hot|마카오 카지노
601888.SS|중국중면|China Tourism Group;中国中免|dty|중국 면세 1위
2912.TW|프레지던트체인|President Chain;統一超|cvs|대만 세븐일레븐
LHA.DE|루프트한자|Lufthansa|air|유럽 항공
TSCO.L|테스코|Tesco|mrt cvs|영국 최대 마트
AD.AS|아홀드델헤이즈|Ahold Delhaize|mrt|네덜란드·미국 마트
CA.PA|까르푸|Carrefour|mrt cvs|프랑스 마트
ZAL.DE|잘란도|Zalando|onl|유럽 패션 온라인몰
RYA.IR|라이언에어|Ryanair|air|유럽 최대 저비용 항공
AC.PA|아코르|Accor|hot|프랑스 호텔
IHG.L|인터컨티넨탈호텔|InterContinental Hotels;IHG|hot|영국 호텔
AF.PA|에어프랑스KLM|Air France|air|유럽 항공
3099.T|미쓰코시이세탄|Isetan Mitsukoshi|dep|일본 백화점
M|메이시스|Macy's|dep|미국 백화점
DDS|딜라즈|Dillard's|dep|미국 백화점
KSS|콜스|Kohl's|dep|미국 백화점
CASY|케이시스|Casey's|cvs|미국 편의점
950170.KQ|JTC|제이티씨|dty|일본 사후면세점
204620.KQ|글로벌텍스프리|Global Tax Free|dty|외국인 세금 환급
""")

CLAIMS = _claims("""
004170.KS|dep|외국인·내국인|sales|2026-11|3분기 영업이익이 1,643억원으로 64.6% 늘었다. 백화점 외국인 매출이 71% 늘었다.|https://www.hankyung.com/article/2026111082671
023530.KS|dep|외국인·내국인|sales|2026-11|3분기 영업이익이 1,756억원으로 34.5% 늘었다. 명동 본점 외국인 매출이 95% 늘었다.|https://www.ddaily.co.kr/page/view/2026111014412524243
069960.KS|dep|외국인·내국인|sales|2026-11|3분기 백화점 영업이익이 1,141억원으로 27.8% 늘었다.|https://www.segye.com/newsView/20261110515874
CPNG|onl|국내·대만 소비자|sales|2026-11|3분기 매출이 14조 2,209억원으로 가장 많았지만 영업손실이 6,423억원이다. 인천 물류센터 화재를 빼도 적자다.|https://zdnet.co.kr/view/?no=20261104073409
008770.KS|dty|외국인|sales|2026-10|3분기 영업이익이 552억원으로 382.4% 늘었다. 적자를 내던 공항 면세점에서 나온 덕이다.|https://www.inthenews.co.kr/news/article.html?no=93664
003490.KS|air|여객·화물|sales|2026-10|3분기 매출이 5조 448억원으로 가장 많고 영업이익은 4,212억원(+12%)이다. 기름값이 67% 더 들어 기대에는 못 미쳤다.|https://www.sentv.co.kr/article/view/sentv202610160129
003490.KS|air|아시아나항공|order|2026-11|아시아나항공과 12월 17일 한 회사가 되기로 했다. 진에어·에어부산·에어서울은 2027년 3월에 합친다.|https://www.traveldaily.co.kr/news/articleView.html?idxno=72357
039130.KS|agy|내국인 여행객|sales|2026-11|3분기 영업이익이 51억 3,200만원으로 38.0% 줄었다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=712328
004170.KS|pol|외국인 관광객|sales|2026-12|11월까지 한국을 찾은 외국인이 2,115만 명으로 21.4% 늘어 이미 작년 한 해를 넘었다.|https://news.jkn.co.kr/post/1191788
WMT|mrt|미국 소비자|sales|2026-11|8~10월 매출이 5.2% 늘고 온라인이 17% 늘었다. 한 해 전망을 올렸다.|https://www.cnbc.com/2026/11/19/walmart-wmt-q3-2026-earnings.html
MAR|hot|여행객|sales|2026-11|3분기 방 하나당 매출이 6.5% 늘었다. 미국·캐나다는 7.4% 늘었다.|https://www.prnewswire.com/news-releases/marriott-international-reports-third-quarter-2026-results-302925186.html
""")

PLANTS = (
    Plant("한국", "진에어·에어부산·에어서울 통합", "272450.KS", "3월", "예정", "대한항공·아시아나 합병에 이은 저비용 항공 합치기"),
    Plant("한국", "2026년 외국인 관광객 확정치", "", "1월", "예정", "11월까지 2,115만 명"),
    Plant("한국", "쿠팡 수익성 회복 목표", "CPNG", "중반", "회사 전망", "3분기 연속 적자 뒤 경영진이 밝힌 시점"),
)

_W = r"백화점|마트|편의점|쇼핑|유통|면세|항공|여객|호텔|카지노|리조트|여행|관광|택배|물류|외국인|홈쇼핑|렌탈|retail|store|e-?commerce|airline|passenger|hotel|casino|travel|tourism|booking|logistics|parcel|duty.free|RevPAR|航空|旅游|百貨|免税|零售|ホテル|小売"
TOPIC = Topic(
    key="ind_shop", emoji="✈️", title="유통·여행·항공", short="유통·여행", unit="분야", db="industry/shop.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="유통·여행", core=re.compile(_W + r"|거래액|배송|노선|객실|same-store|comparable|flight", re.I),
    strong=re.compile(r"항공기|면세|호텔|카지노|택배|물류센터|백화점|렌탈", re.I), weak=re.compile(r"(?!)"),
    kinds=(("air", r"항공"), ("dty", r"면세"), ("hot", r"호텔|카지노|리조트"), ("log", r"택배|물류|운송"), ("dep", r"백화점"), ("cvs", r"편의점"), ("mrt", r"마트"), ("onl", r"온라인|이커머스")),
    what="**유통·여행·항공** 분기 실적, 외국인 매출·입국자, 항공사 합병·노선·유류할증료, 면세점 입찰·철수, 온라인 쇼핑 제재·규제, 점포 폐점·개점", skip="증권사 목표가·주가 등락·할인 행사 홍보는 빼십시오. 외국인 매출은 비중과 증가율을, 합병은 날짜와 남은 절차를 적으십시오.", weak_word="용도 미상 계약")

SHOP = Industry(
    key="shop", topic=TOPIC, bands=BANDS, page="ind_shop.html", hint="신세계, 쿠팡, 대한항공",
    lead="외국인이 백화점과 호텔을 살렸습니다. 온라인 1위 쿠팡은 사고와 투자로 적자가 이어지고, 항공은 합병 비용과 기름값을 넘어야 합니다.",
    market=("2026년 1~11월 한국을 찾은 외국인은 2,115만 명(+21.4%)이고 관광 카드 사용액은 19조 9,056억원(+44.7%)입니다.", "https://www.lawissue.co.kr/view.php?ud=202612241230117870f34b3b3f63_12"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|입국|관광객|거래액|늘었|줄었|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|RevPAR|bookings|売上|営業利益|营收",
          "order": r"계약|체결|인수|합병|낙찰|선정|개점|폐점|철수|확정|승인|취항|contract|acquir|merge|award|open|close|approve|sign",
          "test": r"입찰|심사|협의|검토|추진|bid|review|negotiat|trial|\bMOU\b"},
    labels={"sales": "실적·집계", "order": "합병·계약", "test": "입찰·심사", "plan": "계획·전망", "": "근거 없음"},
    steps="sales=분기 실적이나 입국자 같은 집계로 나왔다, order=합병·출점·철수·낙찰이 정해졌다, test=입찰·심사·협의 중, plan=계획·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    no_export="유통·여행은 물건을 수출하는 산업이 아니라 품목별 수출 탭이 없습니다. 외국인이 한국에서 쓴 돈은 통관에 잡히지 않습니다.", fact="외국인이 계속 오나, 쿠팡의 빈자리를 누가 채우나, 합친 항공사가 남기나")
