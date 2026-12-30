"""⛏️ 철강·비철·희토류 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
flt|판재(자동차·가전 강판)|쇳물을 얇게 펴 만든 철판. 자동차와 가전이 쓴다.|철광석·석탄 값과 판매가의 차이가 이익이다. 중국산이 얼마에 들어오는지 볼 것.|
lng|봉형강(철근·H형강)|건물 뼈대에 쓰는 철. 고철을 녹여 만든다.|국내 아파트 착공이 줄면 바로 준다. 공장을 닫는 회사가 나오는지 볼 것.|
spc|특수강·스테인리스|자동차 부품·설비·항공에 쓰는 단단하거나 녹슬지 않는 철.|니켈값과 자동차 생산량, 중국산 봉강 관세를 볼 것.|
pip|강관|석유·가스를 뽑고 나르는 관.|미국 시추 장비 수와 관세가 전부다. 미국에 공장이 있는지 볼 것.|
cu|구리|전선·변압기·데이터센터에 들어가는 금속.|미국이 정련 구리에 관세를 매길지, 재고가 어디로 쏠렸는지 볼 것.|
zn|아연·납·귀금속 제련|광석을 녹여 아연·납과 함께 금·은을 뽑는다.|제련 수수료는 바닥이라 부산물(금·은·안티모니)로 번다. 환율에 약하다.|
al|알루미늄|캔·자동차·배터리 껍질과 포일.|전기료가 원가의 큰 몫이다. 미국 관세와 배터리 포일 수요를 볼 것.|
ree|희토류·전략광물|자석·방산에 쓰는 원소. 중국이 거의 다 정제한다.|정부가 최저 가격을 보장하는지, 정제 공장이 실제로 도는지 볼 것.|
min|광산|철광석·구리를 캐는 회사.|중국 수요와 새 광산 일정.|
trd|관세·쿼터·탄소|미국·유럽의 수입 제한과 탄소 비용.|무관세 물량이 얼마인지, 넘으면 몇 %인지.|
""")
BANDS = (("철", "flt lng spc pip"), ("비철", "cu zn al"), ("땅에서 나는 것", "ree min"), ("판이 바뀌는 곳", "trd"))

COS = _cos("""
005490.KS|POSCO홀딩스|POSCO|flt spc trd ree|국내 1위 철강·리튬
004020.KS|현대제철|Hyundai Steel|flt lng trd|자동차 강판·철근
460860.KS|동국제강|Dongkuk Steel|lng flt|철근·후판
001230.KS|동국홀딩스|Dongkuk Holdings|lng|동국제강 지주
016380.KS|KG스틸|KG Steel|flt|컬러강판
058430.KS|포스코스틸리온|POSCO Steeleon|flt|컬러강판
002710.KS|TCC스틸|TCC Steel|flt|배터리용 도금강판
084010.KS|대한제강|Daehan Steel|lng|철근
104700.KS|한국철강|Kisco|lng|철근
001430.KS|세아베스틸지주|SeAH Besteel|spc|특수강 봉강
058650.KS|세아홀딩스|SeAH Holdings|spc|냉간 봉강(세아특수강) 지주
306200.KS|세아제강|SeAH Steel|pip trd|강관
003030.KS|세아제강지주|SeAH Steel Holdings|pip|강관 지주
005010.KS|휴스틸|Husteel|pip|강관
071090.KS|하이스틸|Histeel|pip|강관
047050.KS|포스코인터내셔널|POSCO International|ree flt|무역·희토류 자석
010130.KS|고려아연|Korea Zinc|zn ree cu|아연·은·안티모니
000670.KS|영풍|Young Poong|zn|아연
103140.KS|풍산|Poongsan|cu|구리판·탄약
005810.KS|풍산홀딩스|Poongsan Holdings|cu|풍산 지주
006260.KS|LS|LS MnM;LS Corp|cu|LS MnM(동제련) 모회사
012800.KS|대창|Daechang|cu|황동봉
021050.KS|서원|Seowon|cu|구리합금
018470.KS|조일알미늄|Choil Aluminum|al|알루미늄판
006110.KS|삼아알미늄|Sam-A Aluminium|al|배터리 포일
008350.KS|남선알미늄|Namsun|al|창호·부품
047400.KS|유니온머티리얼|Union Materials|ree|자석
NUE|뉴코어|Nucor|flt lng trd|미국 최대 철강
STLD|스틸다이내믹스|Steel Dynamics|flt lng|미국 철강
CLF|클리블랜드클리프스|Cleveland-Cliffs|flt|미국 자동차 강판
ATI|ATI|ATI|spc|항공 특수합금
FCX|프리포트맥모란|Freeport|cu min|구리 광산
SCCO|서던코퍼|Southern Copper|cu min|구리 광산
AA|알코아|Alcoa|al|알루미늄
MP|MP머티리얼즈|MP Materials|ree|미국 희토류
USAR|USA레어어스|USA Rare Earth|ree|자석
NEM|뉴몬트|Newmont|min|금광
MT.AS|아르셀로미탈|ArcelorMittal|flt trd|세계 2위 철강
RIO.L|리오틴토|Rio Tinto|min al|철광석·알루미늄
BHP.L|BHP|BHP|min cu|철광석·구리
GLEN.L|글렌코어|Glencore|min cu|광산·거래
5401.T|일본제철|Nippon Steel;日本製鉄|flt trd|US스틸 인수
5411.T|JFE홀딩스|JFE|flt|일본 2위
5713.T|스미토모금속광산|Sumitomo Metal Mining;住友金属鉱山|cu zn|니켈·구리
600019.SS|바오산강철|Baosteel;宝钢|flt|중국 최대
600111.SS|북방희토|Northern Rare Earth;北方稀土|ree|중국 최대 희토류
601899.SS|쯔진광업|Zijin;紫金矿业|min cu|구리·금
601600.SS|중국알루미늄|Chalco;中国铝业|al|알루미늄
2002.TW|중국강철|China Steel;中鋼|flt|대만 최대
004560.KS|현대비앤지스틸|Hyundai BNG Steel|spc|스테인리스 냉연
092790.KS|넥스틸|Nexteel|pip|미국 수출 유정관
008970.KS|동양철관|Dongyang Steel Pipe|pip|대구경 강관
""")

CLAIMS = _claims("""
005490.KS|flt|자동차·조선 회사|sales|2026-11|3분기 영업이익이 9,450억원으로 47.9% 늘었다. 인프라가 끌었고, 철강 부문은 13.1% 줄었다.|https://www.g-enews.com/article/Industry/2026/11/20261102142846198724debea800_1
004020.KS|flt|자동차 회사|sales|2026-10|3분기 영업이익이 871억원으로 1년 전보다 6.5% 줄었다. 직전 분기보다는 51% 늘었다.|https://www.thepublic.kr/news/articleView.html?idxno=324881
001430.KS|spc|자동차·기계 회사|sales|2026-10|3분기 매출 1조 563억원(+14.1%), 영업이익 144억원(-46.4%)이다. 값싼 중국산과 물류비가 눌렀다.|https://www.ddaily.co.kr/page/view/2026102914314566491
016380.KS|flt|가전·건설 회사|sales|2026-11|3분기 매출은 20.5% 늘었지만 영업이익은 248억원으로 53.9% 줄었다.|https://www.ddaily.co.kr/page/view/2026110315114632555
010130.KS|zn|금속 수요처|sales|2026-11|3분기 매출이 6조 861억원으로 46.3% 늘었지만 영업이익은 1,417억원으로 48.2% 줄었다. 환율이 갑자기 내린 탓이다.|https://m.ddaily.co.kr/page/view/2026110418240186432
005490.KS|trd|유럽연합|sales|2026-07|유럽연합이 7월부터 무관세 철강 물량을 46% 줄이고, 넘는 물량에 50% 관세를 매긴다. 한국 몫은 19.7% 줄어든 207만톤이다.|https://view.asiae.co.kr/article/2026063018121320171
NUE|flt|미국 건설·제조|sales|2026-10|3분기 순이익이 13억 2,000만 달러로 1년 전 6억 700만 달러의 두 배를 넘었다.|https://www.prnewswire.com/news-releases/higher-metal-prices-are-showing-up-in-third-quarter-results-at-mines-mills-and-alloy-makers-302926191.html
FCX|cu|구리 수요처|sales|2026-10|3분기 순이익이 12억 달러다. 구리와 몰리브덴 값이 좋았다.|https://www.prnewswire.com/news-releases/higher-metal-prices-are-showing-up-in-third-quarter-results-at-mines-mills-and-alloy-makers-302926191.html
MP|ree|미국 국방부 등|sales|2026-11|3분기 매출이 1억 4,760만 달러로 세 배 가까이 늘었다. 정부의 가격 보장이 도왔고, 순손실 2,070만 달러는 남았다.|https://www.miningweekly.com/article/mp-materials-q3-results-beat-expectations-on-rising-sales-us-price-support-2026-11-06
""")

EXPORTS = _prices("""
hot|철|열연강판|7208|flt
cld|철|냉연강판|7209|flt
gal|철|도금·컬러강판|7210|flt
sts|철|스테인리스 강판|7219|spc
wpi|철|용접강관|7306|pip
plt|철|두꺼운 철판(후판)|720851 720852|flt
ele|철|전기강판|722511 722611|spc
alh|철|합금강판|7225|spc
bar|철|철근·봉강|7214|lng
sec|철|형강|7216|lng
rod|철|선재|7213 7227|lng
smp|철|이음매 없는 강관|7304|pip
pb|비철|납 덩어리|7801|zn
au|비철|금|7108|zn
alf|비철|알루미늄 포일|7607|al
ti|비철|타이타늄|8108|ree
ore|수입(원료)|철광석 수입|<2601|min
zno|수입(원료)|아연 광석 수입|<2608|zn
rem|수입(원료)|영구자석 수입|<850511|ree
rec|수입(원료)|희토류 화합물 수입|<2846|ree
cup|비철|구리판|7409|cu
foil|비철|구리 포일|7410|cu
zn|비철|아연 덩어리|7901|zn
ag|비철|은|7106|zn
alp|비철|알루미늄판|7606|al
scr|수입(원료)|고철 수입|<7204|lng
cuo|수입(원료)|구리 광석 수입|<2603|cu
""")

PLANTS = (
    Plant("한국", "고려아연 자사주 24만 6,665주 소각", "010130.KS", "1월", "예정", "경영권 다툼과 얽힌 주주환원입니다"),
    Plant("미국", "정련 구리 수입 관세 여부", "", "미정", "검토", "그 전에 미국으로 구리가 쏠려 거래소 재고가 100만 톤을 넘었습니다"),
    Plant("유럽", "탄소국경세를 철강 가공품까지 넓힘", "005490.KS", "2028년", "예정", "철강 자체에는 2026년부터 비용이 붙었습니다"),
)

_W = r"철강|제철|강판|강관|철근|형강|특수강|스테인리스|구리|전기동|아연|알루미늄|희토류|제련|비철|광산|니켈|안티모니|고철|steel|copper|zinc|alumin|rare earth|smelt|mine\b|mining|metal|钢|鋼|铜|銅|铝|稀土|製鉄"
TOPIC = Topic(
    key="ind_metal", emoji="⛏️", title="철강·비철·희토류", short="철강·비철", unit="분야", db="industry/metal.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="철강·비철", core=re.compile(_W + r"|고로|전기로|쿼터|CBAM|tariff|quota", re.I),
    strong=re.compile(r"강판|강관|철근|후판|특수강|전기동|동판|희토류|알루미늄|아연|제련", re.I), weak=re.compile(r"(?!)"),
    kinds=(("ree", r"희토류|자석|안티모니|게르마늄"), ("pip", r"강관|파이프"), ("lng", r"철근|형강|봉강"), ("spc", r"특수강|스테인리스|합금"), ("cu", r"구리|전기동|동판|황동"), ("al", r"알루미늄|알미늄"), ("zn", r"아연|납|은\b"), ("flt", r"강판|후판|철강|강재")),
    what="**철강·비철·희토류** 분기 실적, 가격 인상·감산·공장 폐쇄, 공급계약, 제련소·희토류 공장 투자, 관세·쿼터·탄소 규제", skip="증권사 목표가·주가 등락·하루 시세는 빼십시오. 감산은 물량과 기간을, 관세는 시행일과 품목을 적으십시오.", weak_word="용도 미상 계약")

METAL = Industry(
    key="metal", topic=TOPIC, bands=BANDS, page="ind_metal.html", hint="POSCO홀딩스, 구리, 희토류",
    lead="철은 중국산과 관세 사이에 끼어 많이 팔아도 덜 남습니다. 비철은 값이 이익을 정하는데, 9월에 사상 최고를 찍은 구리가 11월에 크게 떨어졌습니다.",
    market=("런던 구리값은 2026년 9월 톤당 1만 4,600~1만 4,900달러로 최고를 찍고 12월 22일 1만 2,039달러로 내려왔습니다.", "https://admiralmarkets.com/analytics/traders-blog/copper-price-today-december-2026"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|출하|시행|가격|판매|revenue|sales|net (?:income|profit|loss|earnings)|operating (?:income|profit|loss)|EBIT|price|営業利益|营收|營收",
          "order": r"계약|체결|의결|확정|인수|착공|수주|contract|sign|acquir|award|approve|受注|订单",
          "test": r"협의|협상|검토|시험|시운전|인증|negotiat|review|trial|pilot|\bMOU\b"},
    labels={"sales": "판매·실적", "order": "계약·확정", "test": "협의·시험", "plan": "계획", "": "근거 없음"},
    steps="sales=팔렸거나 분기 실적·시행된 규제로 나왔다, order=계약·이사회 의결로 정해졌다, test=협의·시운전 중, plan=계획·전망",
    plants=PLANTS, plant_note="2026-12-26에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="값이 오르면 물량이 그대로여도 금액이 늡니다. 물량과 단가를 나눠 보십시오. 원료 수입은 위 한 줄 요약에서 뺐습니다.", fact="중국산이 줄어드나, 관세를 넘어 팔 곳이 있나, 금속 값이 이익이 되나")
