"""🌾 농업·비료·사료 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

먹는 완제품과 담배는 음식료에 있다. 여기는 농사에 쓰는 것(비료·농약·씨앗·기계)과 가축이 먹는 것, 곡물을 사고파는 회사다.
근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
nit|요소·질소비료|천연가스나 석탄으로 만드는 가장 많이 쓰는 비료.|가스값과 중국의 수출 허용량이 값을 정한다. 인도 입찰 값이 세계 기준이다.|
kps|칼륨·인산비료|광산에서 캐는 비료.|몇 나라가 공급을 쥐고 있다. 인산은 황값이 오르면 이익이 준다.|
npk|복합비료·국내 비료|원료를 섞어 농가에 파는 비료.|농협 납품값이 원료값을 따라오는지 볼 것. 봄에 매출이 몰린다.|
pes|농약|벌레·병·잡초를 막는 약.|창고 재고가 줄었는지, 중국산 값싼 제품이 얼마나 들어오는지.|
see|씨앗|채소·곡물 씨앗.|이익률이 높고 경기를 덜 탄다. 인도·동남아에서 느는지 볼 것.|
smt|농기계·스마트팜|트랙터와 온실·자동화 설비.|미국 농가 소득과 금리. 스마트팜은 수주 금액과 중동 계약이 실제로 진행되는지.|
fee|사료|가축이 먹는 배합사료.|옥수수·콩 값과 환율이 원가다. 값을 올려 받을 수 있는지 볼 것.|
gra|곡물 거래|콩·옥수수·밀을 사서 나르고 짜서 판다.|풍년이면 값이 내려 이익이 준다. 콩기름은 바이오연료 정책을 탄다.|
pol|수출 규제·정책|비료·곡물 수출 제한과 농가 지원.|중국·러시아가 수출을 막으면 하루 만에 값이 뛴다.|
""")
BANDS = (("땅에 주는 것", "nit kps npk"), ("지키고 심는 것", "pes see"), ("기계와 온실", "smt"), ("가축과 곡물", "fee gra"), ("규제", "pol"))

COS = _cos("""
025860.KS|남해화학|Namhae Chemical|npk nit pol|농협 계열 비료 1위
001550.KS|조비|Chobi|npk|비료
002100.KS|경농|Kyung Nong|pes npk|농약, 조비 모회사
001390.KS|KG케미칼|KG Chemical|npk|비료·건설 소재
097870.KQ|효성오앤비|Hyosung ONB|npk|유기질 비료
332290.KQ|누보|Nousbo|npk|천천히 녹는 비료 수출
007590.KS|동방아그로|Dongbang Agro|pes|농약
352940.KQ|인바이오|Enbio|pes|친환경 농약
054050.KQ|농우바이오|Nongwoo Bio;NH농우바이오|see|채소 씨앗 1위
154030.KQ|아시아종묘|Asia Seed|see|채소 씨앗
000490.KS|대동|Daedong|smt|트랙터 1위
002900.KS|TYM|TYM|smt|트랙터
050860.KQ|아세아텍|Asia Technology|smt|농기계
186230.KQ|그린플러스|Green Plus|smt|온실
036580.KS|팜스코|Farmsco|fee|사료·돼지
027710.KQ|팜스토리|Farmstory|fee gra|사료·곡물
136490.KS|선진|Sunjin|fee|사료·돼지
003380.KQ|하림지주|Harim Holdings;제일사료|fee|사료·닭
353810.KQ|이지바이오|Easy Bio|fee|사료 첨가제
218150.KQ|미래생명자원|Mirae Resources|fee|사료 원료
025880.KQ|케이씨피드|KC Feed|fee|사료
047050.KS|포스코인터내셔널|POSCO International|gra|곡물 거래
NTR|뉴트리엔|Nutrien|kps nit npk|칼륨 1위·농자재 유통
MOS|모자이크|Mosaic|kps|인산·칼륨
CF|CF인더스트리스|CF Industries|nit pol|미국 질소비료 1위
ICL|ICL|ICL Group|kps|이스라엘 칼륨·인산
IPI|인트레피드포타시|Intrepid Potash|kps|미국 칼륨
UAN|CVR파트너스|CVR Partners|nit|미국 질소비료
CTVA|코르테바|Corteva|see pes|씨앗·농약
FMC|FMC|FMC Corporation|pes|농약
SMG|스콧미라클그로|Scotts Miracle-Gro|npk|정원용 비료
DE|디어|Deere|smt|농기계 1위
AGCO|AGCO|AGCO Corporation|smt|농기계
ADM|ADM|Archer-Daniels-Midland|gra|곡물 메이저
BG|번지|Bunge|gra|곡물 메이저
YAR.OL|야라|Yara|nit npk|유럽 비료 1위
SDF.DE|K+S|K+S Aktiengesellschaft|kps|독일 칼륨
4021.T|닛산화학|Nissan Chemical;日産化学|pes|농약
4996.T|구미아이화학|Kumiai Chemical;クミアイ化学|pes|농약
4997.T|일본농약|Nihon Nohyaku;日本農薬|pes|농약
4031.T|가타쿠라코프아그리|Katakura & Co-op Agri;片倉コープアグリ|npk|일본 비료
1377.T|사카타종묘|Sakata Seed;サカタのタネ|see|채소·꽃 씨앗
6326.T|구보타|Kubota;クボタ|smt|농기계
2060.T|피드원|Feed One;フィード・ワン|fee|일본 사료
1722.TW|대만비료|Taiwan Fertilizer;台肥|npk nit|대만 비료
1712.TW|싱농|Sinon;興農|pes|대만 농약
1215.TW|복서우(卜蜂)|Charoen Pokphand Enterprise;卜蜂|fee|대만 사료·닭
000792.SZ|칭하이염호|Qinghai Salt Lake;盐湖股份|kps|중국 칼륨 1위
600096.SS|윈톈화|Yunnan Yuntianhua;云天化|kps npk|중국 인산비료
000902.SZ|신양펑|YONFER;新洋丰|npk kps|중국 복합비료
600426.SS|화루헝성|Hualu-Hengsheng;华鲁恒升|nit|중국 요소
600486.SS|양농화학|Yangnong Chemical;扬农化工|pes|중국 농약
000998.SZ|룽핑하이테크|Longping High-tech;隆平高科|see|벼·옥수수 씨앗
002311.SZ|하이다그룹|Haid Group;海大集团|fee|중국 사료 1위
000876.SZ|신시왕|New Hope Liuhe;新希望|fee|중국 사료·돼지
1866.HK|신롄신비료|China XLX;心連心|nit npk|중국 요소
3983.HK|중해석유화학|China BlueChemical;中海石油化學|nit|중국 요소
0297.HK|시노펙트|Sinofert;中化化肥|npk kps|중국 비료 유통
""")

CLAIMS = _claims("""
025860.KS|npk|농협·농가|sales|2026-08|2분기 매출 5,049억원(+18.5%), 영업이익 129억원(-8.7%)이다.|https://etfshopping.com/stock/025860/earnings
NTR|kps|세계 농가|sales|2026-11|3분기 순이익이 2억 8,800만 달러로 39% 줄었다. 올해 세계 칼륨 출하는 7,400만~7,700만톤으로 봤다.|https://www.morningstar.com/news/business-wire/20261028001666/nutrien-reports-third-quarter-2026-results
CF|nit|미국 농가|sales|2026-11|3분기 매출이 18억 6천만 달러로 1년 전(16억 6천만 달러)보다 늘었다. 암모니아값은 올랐고 요소값은 내렸다.|https://finviz.com/news/416131/cf-industries-holdings-inc-reports-first-nine-months-2026-net-earnings-of-178-billion-adjusted-ebitda-of-301-billion
MOS|kps|세계 농가|sales|2026-11|3분기에 7,200만 달러 순손실이 났다. 황값이 올라 인산 부문이 적자다.|https://www.gurufocus.com/news/9166782/mosaic-co-reports-q3-2026-net-loss-of-72-million-and-31-billion-revenue-missing-analyst-estimates
CF|pol|인도 정부 입찰|plan|2026-12|세계 요소값이 톤당 400달러 안팎이다. 올해 앞서 700달러까지 갔다가 내려왔다. 인도는 150만톤 입찰 마감을 12월 10일로 늦췄다.|https://www.sahi.com/news/india-extends-urea-tender-deadline-by-two-days-as-global-prices-fall-to-400-tonne
""")

EXPORTS = _prices("""
npk|비료|복합비료|3105200000|npk
urx|비료|요소|3102101000|nit
ams|비료|황산암모늄|3102210000|nit
pst|농약|농약(살충·살균·제초제)|3808|pes
veg|씨앗|채소 씨앗|120991|see
trc|농기계|트랙터|8701|smt
hvt|농기계|수확기·탈곡기|8433|smt
fdd|사료|배합·보조 사료|230990|fee
pet|사료|개·고양이 사료|230910|fee
uri|수입|요소 수입|<3102101000|nit
kcl|수입|염화칼륨 수입|<3104200000|kps
dap|수입|인산이암모늄 수입|<3105300000|kps
amm|수입|암모니아 수입|<2814100000|nit
crn|수입|옥수수 수입|<1005|gra
soy|수입|콩 수입|<1201|gra
whe|수입|밀 수입|<1001|gra
""")

PLANTS = (
    Plant("인도", "요소 150만톤 입찰 결과", "", "2026년 12월", "확인 필요", "세계 요소값의 기준이 됩니다. 결과는 아직 확인하지 못했습니다"),
    Plant("중국", "2027년 비료 수출 허용량", "", "2027년 초", "발표 대기", "허용량이 줄면 요소값이 바로 뜁니다"),
    Plant("유럽", "탄소국경세 인증서 판매 시작", "", "2027년 2월 1일", "예정", "비료를 유럽에 파는 회사가 내는 돈이 정해지기 시작합니다", "https://taxation-customs.ec.europa.eu/news/cbam-call-tender-establish-common-central-platform-ccp-2026-03-02_en"),
    Plant("유럽", "2026년 수입분 탄소국경세 인증서 제출", "", "2027년 9월 30일", "예정", "2026년에 들여온 비료의 첫 정산입니다. 비료를 뺄지는 아직 다툽니다", "https://carbonherald.com/eu-sets-timetable-for-cbam-certificate-trading-and-annual-compliance/"),
)

_W = r"비료|요소|칼륨|인산|농약|제초제|종자|씨앗|종묘|사료|곡물|옥수수|대두|농기계|트랙터|스마트팜|온실|농업|농가|fertili[sz]er|urea|potash|phosphate|nitrogen|ammonia|crop|pesticide|herbicide|seed|feed|grain|corn|soybean|tractor|farm|agri|化肥|肥料|尿素|钾肥|鉀肥|磷肥|农药|農藥|農薬|种子|饲料|飼料"
TOPIC = Topic(
    key="ind_agri", emoji="🌾", title="농업·비료·사료", short="농업·비료", unit="분야", db="industry/agri.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="농업·비료", core=re.compile(_W + r"|수출\s*제한|입찰|작황|harvest|tender|quota", re.I),
    strong=re.compile(r"비료|요소|농약|종자|사료|곡물|트랙터|농기계|스마트팜|온실", re.I), weak=re.compile(r"(?!)"),
    kinds=(("smt", r"스마트팜|온실|트랙터|농기계"), ("pes", r"농약|제초제|살충제"), ("see", r"종자|씨앗"), ("fee", r"사료"), ("gra", r"곡물|옥수수|대두"), ("kps", r"칼륨|인산"), ("nit", r"요소|암모니아"), ("npk", r"비료")),
    what="**농업·비료·사료** 요소·칼륨·인산 값과 중국·러시아 수출 제한, 인도 입찰, 농약·씨앗 실적, 스마트팜·농기계 수주, 옥수수·콩 값과 사료값", skip="하루 선물 가격 등락·증권사 목표가·주가 소식은 빼십시오. 계약은 상대·물량·기간을 적고, 양해각서와 본계약을 가르십시오.", weak_word="용도 미상 계약")

AGRI = Industry(
    key="agri", topic=TOPIC, bands=BANDS, page="ind_agri.html", hint="남해화학, 요소, 스마트팜",
    lead="봄에 전쟁으로 뛰었던 요소값이 중국 수출이 풀리며 내려왔습니다. 비싸게 산 원료를 가진 회사가 얼마나 손실을 보는지, 봄 성수기 앞에 값이 다시 오르는지를 봅니다.",
    market=("세계 요소값은 톤당 400달러 안팎으로, 올해 앞서 기록한 700달러에서 크게 내려왔습니다.", "https://www.sahi.com/news/india-extends-urea-tender-deadline-by-two-days-as-global-prices-fall-to-400-tonne"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|순손실|판매|revenue|sales|net (?:income|profit|loss|earnings)|profit|earnings|売上|営業利益|营收|净利",
          "order": r"계약|체결|수주|낙찰|공급|contract|agreement|order|award|supply|合同|订单",
          "test": r"시험|등록|입찰|협의|양해각서|trial|registration|bid|negotiat|\bMOU\b"},
    labels={"sales": "실적·판매", "order": "계약·수주", "test": "입찰·등록", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 팔고 있다, order=공급·수주 계약을 맺었다, test=입찰·등록·시험 중, plan=계획·정책·값 전망",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="비료 원료와 곡물은 거의 다 사 옵니다. 수입액이 줄었다면 양이 준 것인지 값이 내린 것인지 단가를 같이 보십시오.", fact="요소값이 바닥인가, 중국이 수출을 다시 막나, 원료값을 판매값에 옮겼나")
