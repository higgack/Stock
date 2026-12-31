"""⛽ 에너지(정유·가스·자원개발) — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

발전·전력기기는 원전·ESS 쪽에, 나프타를 쪼개 만드는 플라스틱 원료는 석유화학 쪽에 있다. 여기는 기름과 가스를 캐고, 옮기고, 정제하고, 파는 회사다.
근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
ref|정유|원유를 사서 휘발유·경유·항공유로 만들어 판다.|유가 자체보다 원유와 제품의 값 차이(정제마진). 유가가 급히 내리면 비싸게 산 재고에서 손실이 난다.|
lub|윤활유|정제하고 남은 기름으로 만드는 윤활유 원료(기유).|정유보다 이익률이 높고 출렁임이 적다.|
up|원유·가스 생산|땅과 바다에서 기름과 가스를 캔다.|유가가 바로 이익이 된다. 캐는 양이 느는지 같이 볼 것.|
svc|유전 서비스|시추와 유전 장비를 맡는 회사.|석유회사가 투자를 늘리고 나서야 는다. 유가보다 늦다.|
lng|LNG·가스 도입|가스를 얼려 배로 들여와 판다.|공기업은 요금이 묶여 받을 돈이 쌓인다. 받을 돈이 주는지 볼 것.|
cty|도시가스|집과 공장에 관으로 가스를 보낸다.|요금이 정해져 있어 이익이 고르다. 추운 겨울에 판매가 는다.|
lpg|LPG·석유 유통|프로판·부탄과 주유소.|수입값과 판매값의 차이. 중동 소식에 주가가 먼저 뛰는 작은 회사가 많다.|
pip|파이프라인·수출 터미널|가스와 기름을 나르는 관과 미국 LNG 수출 시설.|장기 계약이라 유가를 덜 탄다. 새 시설이 언제 도는지 볼 것.|
pol|산유국·정책|산유국 협의체의 생산량, 제재, 유류세.|생산량 결정과 전쟁 소식이 유가를 하루에 몇 %씩 움직인다.|
""")
BANDS = (("캐는 단계", "up svc"), ("옮기고 들여오는 단계", "pip lng"), ("만드는 단계", "ref lub"), ("파는 단계", "cty lpg"), ("값을 정하는 것", "pol"))

COS = _cos("""
096770.KS|SK이노베이션|SK Innovation;SK에너지;SK엔무브|ref lub lng up|정유 1위, SK온·E&S 포함
010950.KS|S-Oil|S-OIL;에쓰오일|ref lub pol|사우디 아람코 계열
078930.KS|GS|GS Holdings;GS칼텍스|ref lub|GS칼텍스 지주
267250.KS|HD현대|HD Hyundai;HD현대오일뱅크|ref lub|HD현대오일뱅크 지주
036460.KS|한국가스공사|KOGAS;Korea Gas|lng up|가스 도입·도매
047050.KS|포스코인터내셔널|POSCO International|up lng|미얀마·호주 가스, LNG 터미널
018670.KS|SK가스|SK Gas|lpg lng|LPG 1위, 울산GPS
017940.KS|E1|E1|lpg|LPG
004690.KS|삼천리|Samchully|cty|경기·인천 도시가스
017390.KS|서울가스|Seoul City Gas|cty|서울 서부 도시가스
117580.KS|대성에너지|Daesung Energy|cty|대구 도시가스
267290.KS|경동도시가스|Kyungdong City Gas|cty|울산 도시가스
034590.KS|인천도시가스|Incheon City Gas|cty|인천 도시가스
015360.KS|예스코홀딩스|Yesco Holdings|cty|서울 동부 도시가스 지주
053050.KQ|지에스이|GSE|cty|경남 서부 도시가스
071320.KS|지역난방공사|Korea District Heating;한국지역난방공사|cty|지역난방
016710.KS|대성홀딩스|Daesung Holdings|cty|대성에너지 지주
128820.KS|대성산업|Daesung Industrial|lpg|주유소·가스
024060.KQ|흥구석유|Hung Gu Oil|lpg|대구·경북 석유 유통
000440.KQ|중앙에너비스|Joongang Enervis|lpg|주유소·LPG
014530.KS|극동유화|Kukdong Oil & Chemicals|lpg lub|윤활유·아스팔트
003650.KS|미창석유|Michang Oil|lub|윤활유
004090.KS|한국석유|Korea Petroleum;한국석유공업|lpg|아스팔트
XOM|엑슨모빌|ExxonMobil;Exxon|up ref|미국 1위 석유회사
CVX|셰브론|Chevron|up ref|미국 2위 석유회사
COP|코노코필립스|ConocoPhillips|up|생산 전문
OXY|옥시덴털|Occidental|up|미국 셰일
EOG|EOG리소시스|EOG Resources|up|미국 셰일
DVN|데번에너지|Devon Energy|up|미국 셰일
FANG|다이아몬드백|Diamondback|up|퍼미안 셰일
EQT|EQT|EQT Corporation|up|미국 천연가스 1위권
VLO|발레로|Valero|ref|미국 정유
MPC|마라톤페트롤리엄|Marathon Petroleum|ref|미국 정유
PSX|필립스66|Phillips 66|ref|미국 정유
SLB|SLB|Schlumberger|svc|유전 서비스 1위
HAL|핼리버튼|Halliburton|svc|유전 서비스
BKR|베이커휴즈|Baker Hughes|svc|유전·LNG 장비
LNG|셰니에르|Cheniere|pip lng|미국 LNG 수출 1위
KMI|킨더모건|Kinder Morgan|pip|가스관
WMB|윌리엄스|Williams Companies|pip|가스관
SHEL|셸|Shell|up lng ref|LNG 거래 1위권
BP|BP|BP p.l.c.|up ref|영국 석유회사
TTE|토탈에너지|TotalEnergies|up lng|프랑스 석유회사
ENI.MI|에니|Eni S.p.A.;Eni SpA|up ref lng|이탈리아 종합 석유
EQNR.OL|에퀴노르|Equinor|up lng|노르웨이, 유럽 가스 공급 1위
REP.MC|렙솔|Repsol|ref up|스페인 정유
TEN.MI|테나리스|Tenaris|svc|유정용 강관 1위
5020.T|에네오스|ENEOS;エネオス|ref|일본 정유 1위
5019.T|이데미쓰코산|Idemitsu;出光興産|ref|일본 정유
5021.T|코스모에너지|Cosmo Energy;コスモエネルギー|ref|일본 정유
1605.T|인펙스|INPEX|up lng|일본 자원개발 1위
9531.T|도쿄가스|Tokyo Gas;東京ガス|cty lng|일본 도시가스 1위
9532.T|오사카가스|Osaka Gas;大阪ガス|cty lng|일본 도시가스
6505.TW|포모사석유화학|Formosa Petrochemical;台塑化|ref|대만 정유
9918.TW|신신천연가스|Shin Shin Natural Gas;欣天然|cty|대만 도시가스
601857.SS|페트로차이나|PetroChina;中国石油|up ref|중국 석유 1위
600028.SS|시노펙|Sinopec;China Petroleum & Chemical;中国石化|ref|중국 정유 1위
0883.HK|중국해양석유|CNOOC;中国海油;中國海洋石油|up|바다 유전
2883.HK|중국유전서비스|China Oilfield Services;COSL;中海油服|svc|해양 시추
2688.HK|신아오에너지|ENN Energy;新奧能源|cty|중국 도시가스
0384.HK|중국가스|China Gas Holdings;中國燃氣|cty|중국 도시가스
0003.HK|홍콩중화가스|Hong Kong and China Gas;Towngas;中華煤氣|cty|홍콩 도시가스
1193.HK|화룬가스|China Resources Gas;華潤燃氣|cty|중국 도시가스
""")

CLAIMS = _claims("""
096770.KS|ref|주유소·항공·수출|sales|2026-10|3분기 매출 28조 7,738억원, 영업이익 3조 7,043억원으로 역대 가장 많다. 중동·러시아 공급이 막혀 정제마진이 올랐다.|https://ceoscoredaily.com/page/view/2026102910592484555
010950.KS|ref|주유소·항공·수출|sales|2026-11|3분기 영업이익이 1조 4천억원대로 1년 전의 6배다. 유가와 정제마진, 윤활기유가 함께 올랐다.|https://newstomato.com/ReadNews.aspx?no=1318905
047050.KS|up|가스 구매처|sales|2026-11|1~3분기 영업이익이 1조 1,873억원으로 26.8% 늘어, 지난해 1년치를 이미 넘었다.|https://www.ceoscoredaily.com/page/view/2026110215530266916
036460.KS|lng|도시가스·발전사|sales|2026-11|3분기 영업이익이 5,877억원으로 51.1% 늘었다. 매출은 7조 5,059억원이다.|https://stockhub.kr/insights/view_1794464677004_b39hysvgs
XOM|up|정유사·발전사|sales|2026-10|3분기 매출이 1,131억 6천만 달러로 33% 늘었다. 가이아나와 퍼미안에서 많이 캤다.|https://www.ksat.com/business/2026/10/30/exxonmobil-and-chevron-top-q3-estimates-on-higher-prices-and-strong-output/
CVX|ref|미국 주유소·항공|sales|2026-10|3분기 순이익이 99억 달러다. 미국 정유공장은 98% 돌았다.|https://www.ksat.com/business/2026/10/30/exxonmobil-and-chevron-top-q3-estimates-on-higher-prices-and-strong-output/
601857.SS|up|중국 정유·가스|sales|2026-10|3분기 순이익이 518억 위안으로 21.6% 늘었다. 매출은 7,935억 7천만 위안이다.|https://egyptoil-gas.com/news/petrochina-net-profit-rises-21-6-yoy-in-q3-2026/
600028.SS|ref|중국 주유소|sales|2026-10|3분기 순이익이 133억 6천만 위안으로 57% 늘었다. 유가와 정제마진이 올랐다.|https://egyptoil-gas.com/news/sinopecs-q3-profit-jumps-57-yoy-on-higher-oil-prices-refining-margins/
010950.KS|pol|산유국 협의체|plan|2026-12|러시아는 산유국 협의체의 12월 생산 목표를 1월에도 그대로 쓴다고 밝혔다. 다음 목표는 2027년 6월에 정할 예정이다.|https://www.oilandgas360.com/russia-signals-unchanged-opec-output-policy-heading-into-2027/
""")

EXPORTS = _prices("""
gsl|석유제품|휘발유|2710121000|ref
dsl|석유제품|경유|2710193000|ref
jet|석유제품|항공유|2710191010|ref
bas|석유제품|윤활유 원료(기유)|2710195020|lub
lbo|석유제품|윤활유|2710197|lub
cru|수입|원유 수입|<2709|ref
lng|수입|LNG 수입|<2711110000|lng
pro|수입|프로판 수입|<2711120000|lpg
but|수입|부탄 수입|<2711130000|lpg
coa|수입|유연탄 수입|<270112|pol
""")

PLANTS = (
    Plant("산유국 협의체", "생산 능력을 다시 재는 협의", "", "2027년 3월 말", "예정", "11월 29일 회의에서 2027년 전체 기준을 정하지 못해 이어서 논의합니다"),
    Plant("산유국 협의체", "다음 생산 목표 결정", "", "2027년 6월", "예정", "그때까지는 12월 목표를 이어 씁니다"),
    Plant("한국", "석유 최고가격제 단계 해제", "", "2027년", "검토", "정부의 2027년 경제정책방향에 들어 있고 시점은 정하지 않았습니다. 정유사 내수 이익에 닿습니다", "https://view.asiae.co.kr/en/article/2026122212574964475"),
    Plant("한국", "유류세 인하가 끝나는 날", "", "2027년 1월 31일", "연장 여부 미정", "휘발유 15%, 경유와 부탄 25%를 깎아 주고 있습니다", "https://www.news-wa.com/amp/automobiles/drive-info/2026/12/04/20261204500023"),
    Plant("미국 텍사스", "골든패스 LNG 둘째 설비 생산", "XOM", "2027년 상반기", "예정", "첫 설비는 2026년 4월부터 수출합니다", "https://www.spglobal.com/energy/en/news-research/latest-news/lng/062626-golden-pass-lng-exports-third-cargo-as-commissioning-advances"),
)

_W = r"정유|정제마진|원유|유가|석유|휘발유|경유|항공유|윤활|천연가스|도시가스|가스전|자원개발|\bLNG\b|\bLPG\b|주유소|crude|\boil\b|refin|natural gas|liquefied|petroleum|gasoline|diesel|lubricant|upstream|drilling|OPEC|barrel|pipeline|石油|原油|炼油|煉油|天然气|天然氣|燃气|燃氣|ガス|製油"
TOPIC = Topic(
    key="ind_energy", emoji="⛽", title="에너지(정유·가스·자원개발)", short="에너지", unit="분야", db="industry/energy.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="정유·가스·자원개발", core=re.compile(_W + r"|재고평가|미수금|감산|증산|shale|rig|output", re.I),
    strong=re.compile(r"원유|석유제품|천연가스|\bLNG\b|\bLPG\b|윤활기유|도시가스|가스전|유전|시추", re.I), weak=re.compile(r"(?!)"),
    kinds=(("lub", r"윤활"), ("svc", r"시추|유전\s*서비스"), ("up", r"가스전|유전|광구|탐사"), ("lng", r"\bLNG\b|액화천연가스|가스\s*도입"), ("lpg", r"\bLPG\b|프로판|부탄|주유소"), ("cty", r"도시가스|열\s*공급|지역난방"), ("pip", r"배관|파이프라인|터미널"), ("ref", r"정유|원유|석유제품|휘발유|경유|항공유")),
    what="**정유·가스·자원개발** 정제마진과 정유사 실적, 산유국 생산 결정, LNG 장기 계약, 가스요금·미수금, 유전·가스전 투자", skip="하루 유가 등락·증권사 목표가·주가 소식은 빼십시오. 계약은 상대·물량·기간을 적고, 양해각서와 본계약을 가르십시오.", weak_word="용도 미상 계약")

ENERGY = Industry(
    key="energy", topic=TOPIC, bands=BANDS, page="ind_energy.html", hint="S-Oil, 정제마진, LNG",
    lead="중동·러시아 공급이 막히며 정유사가 큰 이익을 냈습니다. 유가가 내려갈 때 재고 손실이 얼마나 나는지, 정제마진이 버티는지가 다음 분기를 가릅니다.",
    market=("러시아는 산유국 협의체의 12월 생산 목표를 2027년 1월에도 그대로 쓴다고 밝혔고, 다음 목표는 2027년 6월에 정합니다.", "https://www.oilandgas360.com/russia-signals-unchanged-opec-output-policy-heading-into-2027/"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|생산|revenue|sales|net (?:income|profit|loss)|profit|earnings|production|売上|営業利益|营收|净利",
          "order": r"계약|체결|수주|확정|투자\s*결정|contract|agreement|signed|award|final investment|合同|契約",
          "test": r"협의|시험|탐사|시추|양해각서|추진|negotiat|explor|pilot|\bMOU\b"},
    labels={"sales": "실적·생산", "order": "계약·투자 결정", "test": "탐사·협의", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 실제로 생산·판매 중이다, order=장기 공급 계약·투자를 확정했다, test=탐사·협의 중, plan=계획·정책·전망",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="석유제품은 우리나라 큰 수출 품목입니다. 원유·LNG 수입액은 값이 올라도, 양이 늘어도 커집니다.", fact="정제마진이 버티나, 유가가 내릴 때 재고 손실이 얼마나 나나, 받을 돈이 줄어드나")
