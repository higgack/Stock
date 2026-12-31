"""🚚 물류·철도 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

배로 나르는 회사는 조선·해운에, 온라인 쇼핑몰은 유통·여행에 있다. 여기는 땅에서 나르는 일(택배·트럭·철도)과 창고·항만, 그리고 기차를 만드는 회사다.
근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
par|택배·특송|집 앞까지 나르는 작은 짐.|개수보다 한 개 값. 쿠팡이 직접 나르면서 값 경쟁이 심하다.|
con|창고·계약 물류|기업의 보관·포장·운송을 통째로 맡는다.|계약이 길어 이익이 고르다. 새 고객이 붙는 첫해에는 비용이 먼저 든다.|
fwd|국제 운송 주선|배와 비행기 자리를 사서 화주에게 판다.|운임이 오르면 매출이 뛰지만, 이익은 사고파는 값의 차이다.|
prt|항만·하역|컨테이너와 벌크 짐을 싣고 내린다.|수출입 물량을 따라간다. 관세로 물량이 주는지 볼 것.|
trk|트럭 운송|큰 짐을 나르는 트럭.|미국 트럭 운임은 경기를 먼저 보여 준다.|
rai|철도 운영|기차로 사람과 짐을 나른다.|미국은 회사끼리 합치는 심사, 일본은 관광객과 운임 인상을 볼 것.|
veh|철도차량|전동차와 고속열차를 만든다.|수주 잔고는 큰데 이익률이 낮다. 싸게 딴 옛 계약이 끝나는지 볼 것.|
sig|신호·철도 부품|신호 장치와 차량 부품, 개찰구.|나라 예산과 노후 차량 교체를 따라간다.|
bus|고속버스·터미널|시외 버스와 터미널 땅.|버스보다 터미널 재개발 소식에 움직인다.|
pol|합병 심사·운임 정책|철도 합병 심사, 택배 근로 규칙, 화물 운임제.|규칙이 바뀌면 비용이 한꺼번에 는다.|
""")
BANDS = (("집과 기업에 나르기", "par con trk"), ("나라 사이", "fwd prt"), ("철도", "rai veh sig"), ("사람과 규칙", "bus pol"))

COS = _cos("""
000120.KS|CJ대한통운|CJ Logistics|par con fwd pol|택배 1위
002320.KS|한진|Hanjin Transportation;Hanjin Logistics|par prt|택배·하역
086280.KS|현대글로비스|Hyundai Glovis|con fwd|현대차그룹 물류·자동차 운반선
004360.KS|세방|Sebang|prt trk|항만 하역·중량물
004140.KS|동방|Dongbang Transport|prt trk|하역·운송
009070.KS|KCTC|KCTC|prt con|컨테이너 보관·운송
129260.KS|인터지스|Intergis|prt|부산항 하역
009180.KS|한솔로지스틱스|Hansol Logistics|con fwd|기업 물류
124560.KQ|태웅로직스|Taewoong Logistics|fwd|화학제품 운송 주선
014130.KS|한익스프레스|Han Express|con trk|가전·화학 운송
000650.KS|천일고속|Chunil Express|bus|고속버스·터미널 지분
084670.KS|동양고속|Dongyang Express|bus|고속버스·터미널 지분
064350.KS|현대로템|Hyundai Rotem|veh sig|전동차·고속열차, 전차
068240.KQ|다원시스|Dawonsys|veh|전동차
045390.KQ|대아티아이|Daea TI|sig|철도 신호
094940.KQ|푸른기술|Puloon|sig|개찰구·자동화 기기
234300.KQ|에스트래픽|S-Traffic|sig|요금 징수·철도 통신
UPS|UPS|United Parcel Service|par|미국 특송
FDX|페덱스|FedEx|par|미국 특송
GXO|GXO|GXO Logistics|con|창고 전문
XPO|XPO|XPO, Inc.|trk|트럭 혼적 운송
ODFL|올드도미니언|Old Dominion|trk|트럭 혼적 운송
JBHT|JB헌트|J.B. Hunt|trk|트럭·철도 연계
CHRW|CH로빈슨|C.H. Robinson|fwd|운송 주선
EXPD|엑스페디터스|Expeditors|fwd|국제 운송 주선
UNP|유니언퍼시픽|Union Pacific|rai pol|미국 서부 철도
NSC|노퍽서던|Norfolk Southern|rai pol|미국 동부 철도
CSX|CSX|CSX Corporation|rai|미국 동부 철도
CNI|캐나다내셔널|Canadian National|rai|캐나다 철도
CP|캐나다퍼시픽캔자스시티|Canadian Pacific Kansas City;CPKC|rai|북미 종단 철도
WAB|웹텍|Wabtec|veh sig|기관차·부품
PLD|프롤로지스|Prologis|con|물류창고 임대 1위
DHL.DE|DHL|Deutsche Post|par fwd|독일 특송
DSV.CO|DSV|DSV A/S|fwd|덴마크 운송 주선 1위권
KNIN.SW|퀴네앤드나겔|Kuehne + Nagel;Kuehne+Nagel;Kühne|fwd con|스위스, 해상 운송 주선 1위권
ALO.PA|알스톰|Alstom|veh sig|프랑스 철도차량
9064.T|야마토|Yamato Holdings;ヤマト|par|일본 택배 1위
9143.T|SG홀딩스|SG Holdings;佐川急便|par|사가와 택배
9147.T|닛폰익스프레스|Nippon Express;NXHD|fwd con|일본 종합 물류
9020.T|JR동일본|East Japan Railway;JR東日本|rai|일본 철도
9022.T|JR도카이|Central Japan Railway;JR東海|rai|도카이도 신칸센
9021.T|JR서일본|West Japan Railway;JR西日本|rai|일본 철도
7122.T|긴키차량|Kinki Sharyo;近畿車輛|veh|일본 철도차량
2633.TW|대만고속철|Taiwan High Speed Rail;台灣高鐵|rai|대만 고속철
2608.TW|케리TJ|Kerry TJ Logistics;嘉里大榮|par con|대만 택배
2636.TW|T3EX|T3EX;台驊|fwd|대만 운송 주선
002352.SZ|SF홀딩|S.F. Holding;SF Express;顺丰|par con|중국 특송 1위
600233.SS|위안퉁|YTO Express;圆通速递|par|중국 택배
002120.SZ|윈다|Yunda;韵达股份|par|중국 택배
601816.SS|징후고속철|Beijing-Shanghai High-Speed Railway;京沪高铁|rai|베이징~상하이 고속철
2057.HK|ZTO익스프레스|ZTO Express;中通快遞|par|중국 택배 1위
2618.HK|징둥물류|JD Logistics;京東物流|con par|중국 창고·배송
1519.HK|J&T익스프레스|J&T Global Express;極兔速遞|par|동남아·중국 택배
0636.HK|KLN물류|KLN Logistics;Kerry Logistics;嘉里物流|fwd|홍콩 운송 주선
1766.HK|중국중차|CRRC;中國中車|veh|철도차량 세계 1위
3969.HK|중국통호|China Railway Signal;中國通號|sig|철도 신호
0066.HK|홍콩철도|MTR Corporation;港鐵|rai|홍콩 지하철
""")

CLAIMS = _claims("""
000120.KS|par|온라인 쇼핑몰|sales|2026-11|3분기 영업이익이 1,105억원으로 25.3% 줄었다. 추석이 3분기에 들어 일한 날이 적었고 투자비가 들었다.|https://news.mtn.co.kr/article/2026111009465349231
086280.KS|con|현대차·기아, 그 밖의 화주|sales|2026-10|3분기 매출 9조 536억원(+23.1%), 영업이익 5,665억원(+8.1%)으로 가장 많다.|https://www.carmgz.kr/news/articleView.html?idxno=23124
064350.KS|veh|국내외 철도 회사|sales|2026-10|3분기 철도 매출은 6,561억원으로 21.4% 늘었지만 영업이익률은 0.9%다.|https://news2day.co.kr/article/20261019500206
UNP|rai|미국 화주|sales|2026-10|3분기 순이익이 21억 달러로 16% 늘었다. 물량이 6% 늘었다.|https://www.railwayage.com/news/up-reports-16-increase-in-3q26-earnings/
UNP|pol|미국 철도 심사 기관|plan|2026-10|노퍽서던과 합치는 안을 심사받고 있다. 회사는 2027년 하반기에 마칠 것으로 본다.|https://247wallst.com/cards/record-quarterly-results-give-vena-a-stronger-hand-heading-i-unp-quote-01m5hq6qj9a22wrcmyzdvkf88s
2057.HK|par|중국 온라인 쇼핑몰|sales|2026-11|3분기 매출이 143억 6천만 위안으로 21% 늘었다. 102억 4천만 개를 날랐다(+7.0%).|https://www.nasdaq.com/press-release/zto-reports-third-quarter-2026-unaudited-financial-results-2026-11-17
""")

EXPORTS = _prices("""
emu|철도|전동차·고속열차|8603|veh
loc|철도|기관차|8602|veh
rpt|철도|철도차량 부품|8607|sig
sgn|철도|철도 신호·선로 장치|8608|sig
cnt|물류 장비|컨테이너|8609|prt
agv|물류 장비|무인 운반 로봇|8427103000|con
cnv|물류 장비|컨베이어·이송 장치|842833|con
crn|물류 장비|항만·창고 크레인|8426|prt
""")

PLANTS = (
    Plant("미국", "유니언퍼시픽·노퍽서던 합병 심사", "UNP", "2027년 하반기", "심사 중", "회사가 예상하는 마무리 시점입니다. 심사 기관의 결정은 아직 없습니다"),
    Plant("한국", "CJ대한통운 4분기 실적", "000120.KS", "2027년 2월", "예정", "3분기에 빠진 추석 영향이 되돌아오는지 봅니다"),
    Plant("미국", "유니언퍼시픽·노퍽서던 합병 반대 의견 마감", "UNP", "2027년 2월 16일", "예정", "화주와 경쟁 철도가 조건을 요구하는 마지막 날입니다", "https://www.freightwaves.com/news/regulators-set-schedule-for-review-of-up-ns-merger"),
    Plant("미국", "합병 심사 마지막 서면 제출", "UNP", "2027년 5월 28일", "예정", "기록이 닫힌 뒤 90일 안에 결정합니다", "https://www.freightwaves.com/news/regulators-set-schedule-for-review-of-up-ns-merger"),
)

_W = r"물류|택배|화물|운송|배송|창고|하역|항만|철도|전동차|고속철|고속버스|터미널|풀필먼트|포워딩|logistic|parcel|freight|courier|express|shipping|warehouse|rail|train|trucking|forwarding|locomotive|deliver|物流|快递|快遞|铁路|鐵路|鉄道|高铁|高鐵|宅配|运输|運輸"
TOPIC = Topic(
    key="ind_logi", emoji="🚚", title="물류·철도", short="물류·철도", unit="분야", db="industry/logi.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="물류·철도", core=re.compile(_W + r"|운임|물동량|3PL|intermodal|tonnage|volume", re.I),
    strong=re.compile(r"물류|택배|운송|하역|철도|전동차|고속차량|신호|창고|풀필먼트", re.I), weak=re.compile(r"(?!)"),
    kinds=(("sig", r"신호|개찰|요금\s*징수|철도\s*통신"), ("veh", r"전동차|고속차량|철도차량|객차"), ("rai", r"철도\s*운영|유지보수"), ("prt", r"하역|항만|부두"), ("fwd", r"포워딩|국제\s*운송|해상\s*운송"), ("trk", r"화물차|트럭|육상\s*운송"), ("con", r"물류|창고|보관|풀필먼트"), ("par", r"택배|배송"), ("bus", r"고속버스|터미널")),
    what="**물류·철도** 택배 물량과 값, 대형 물류 계약, 국제 운임과 운송 주선 실적, 전동차·고속열차 수주, 미국 철도 합병 심사, 화물 운임·택배 근로 규칙", skip="배 회사 실적은 다른 화면에서 봅니다. 증권사 목표가·주가 등락은 빼십시오. 수주는 상대·금액·기간을 적고, 우선협상과 본계약을 가르십시오.", weak_word="용도 미상 계약")

LOGI = Industry(
    key="logi", topic=TOPIC, bands=BANDS, page="ind_logi.html", hint="CJ대한통운, 전동차, 합병",
    lead="짐은 늘어도 값이 안 올라 국내 택배는 이익이 줄었고, 해외 물류를 키운 회사가 돈을 벌었습니다. 철도차량은 주문이 쌓였지만 아직 남는 게 적습니다.",
    market=("국내 택배는 2025년 64억 개를 넘었습니다. CJ대한통운은 2026년 3분기 물량이 4.6% 늘었는데도 이익이 줄었습니다.", "https://news.mtn.co.kr/article/2026111009465349231"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|납품|인도|revenue|sales|net (?:income|profit|loss)|profit|earnings|deliver|売上|営業利益|营收|净利",
          "order": r"계약|체결|수주|낙찰|선정|contract|agreement|order|award|合同|订单|受注",
          "test": r"입찰|우선협상|심사|협의|양해각서|시범|bid|review|negotiat|pilot|\bMOU\b"},
    labels={"sales": "실적·납품", "order": "계약·수주", "test": "입찰·심사", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 납품했다, order=물류·차량 계약을 맺었다, test=입찰·우선협상·심사 중, plan=계획·정책·전망",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="나르는 일은 수출 통계에 잡히지 않아 기차와 물류 장비만 보입니다. 전동차는 한꺼번에 실어 보내 달마다 크게 출렁입니다.", fact="짐 한 개 값이 오르나, 새 물류 고객이 붙나, 기차가 남는 장사가 되나")
