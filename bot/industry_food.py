"""🍜 음식료·담배 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
ram|라면|한국 식품 수출의 으뜸.|한 제품(불닭)에 쏠려 있다. 새 공장이 도는 만큼 더 파는지, 미국·중국 다음 나라가 있는지 볼 것.|
snk|과자·아이스크림|초코파이·메로나처럼 나라마다 공장을 두고 판다.|코코아·설탕값과 현지 공장 이익률.|
sea|김·수산|검은 반도체라 불리는 김과 참치.|원료 김값이 오르면 가공 회사 이익이 준다.|
hmr|가공식품·소스·만두|비비고 만두·햇반·소스.|미국 냉동식품 점유율과 판촉비.|
dai|유제품·음료|우유·커피·탄산.|국내 인구가 줄어 값 인상과 해외로 버틴다.|
alc|주류|소주·맥주·위스키.|국내는 덜 마신다. 과일소주 수출이 메우는지 볼 것.|
tob|담배|궐련과 전자담배.|해외 판매량과 값 인상, 주주환원.|
ing|사료·바이오·원재료|설탕·밀가루·사료와 아미노산.|곡물값과 중국의 아미노산 덤핑 관세.|
chk|닭·돼지·축산|닭고기와 사료를 함께 하는 회사.|닭 시세와 사료값의 차이.|
eat|외식·급식|프랜차이즈와 단체급식.|소비가 줄면 가장 먼저 준다.|
pol|관세·살 빼는 약·규제|미국 관세, 비만약, 당류 규제.|비만약을 먹는 사람이 늘며 과자·술이 덜 팔리는지 볼 것.|
""")
BANDS = (("해외로 나가는 것", "ram snk sea hmr"), ("마시고 피우는 것", "dai alc tob"), ("재료", "ing chk"), ("파는 곳과 규제", "eat pol"))

COS = _cos("""
003230.KS|삼양식품|Samyang Foods|ram pol|불닭볶음면
004370.KS|농심|Nongshim|ram snk|신라면
007310.KS|오뚜기|Ottogi|ram hmr|진라면·소스
271560.KS|오리온|Orion|snk|초코파이
280360.KS|롯데웰푸드|Lotte Wellfood|snk|과자·아이스크림
005180.KS|빙그레|Binggrae|snk dai|메로나·바나나맛우유
101530.KS|해태제과식품|Haitai|snk|과자
264900.KS|크라운제과|Crown|snk|과자
097950.KS|CJ제일제당|CJ CheilJedang|hmr ing|비비고·바이오
001680.KS|대상|Daesang|hmr ing|종가·청정원
017810.KS|풀무원|Pulmuone|hmr eat|두부·면
248170.KS|샘표식품|Sempio|hmr|간장
006040.KS|동원산업|Dongwon|sea hmr|참치·동원F&B
007160.KS|사조산업|Sajo|sea hmr|참치
011150.KS|CJ씨푸드|CJ Seafood|sea|김·어묵
103840.KQ|우양|Wooyang|hmr|냉동 핫도그
260970.KQ|에스앤디|S&D|ram|불닭 스프 원료
145990.KS|삼양사|Samyang Corp|ing|설탕·알룰로스
001790.KS|대한제당|TS Corp|ing|설탕
005300.KS|롯데칠성|Lotte Chilsung|dai alc|음료·주류
000080.KS|하이트진로|HiteJinro|alc|참이슬·테라
267980.KQ|매일유업|Maeil|dai|우유
003920.KS|남양유업|Namyang|dai|우유
033780.KS|KT&G|KT&G|tob|담배·홍삼
136480.KQ|하림|Harim|chk|닭고기
003380.KQ|하림지주|Harim Holdings|chk ing|사료·축산·해운
136490.KS|선진|Sunjin|chk ing|돼지·사료
027740.KS|마니커|Maniker|chk|닭고기
051500.KQ|CJ프레시웨이|CJ Freshway|eat|식자재
339770.KS|교촌에프앤비|Kyochon|eat|치킨
475560.KS|더본코리아|Theborn Korea|eat|프랜차이즈
KO|코카콜라|Coca-Cola|dai|음료 1위
PEP|펩시코|PepsiCo|snk dai pol|과자·음료
MDLZ|몬델리즈|Mondelez|snk|오레오
PM|필립모리스|Philip Morris|tob|아이코스
MO|알트리아|Altria|tob|말버러(미국)
GIS|제너럴밀스|General Mills|hmr|가공식품
KHC|크래프트하인즈|Kraft Heinz|hmr|소스
TSN|타이슨푸드|Tyson|chk|육류
STZ|컨스텔레이션브랜즈|Constellation Brands|alc|맥주
ADM|ADM|ADM|ing|곡물
MNST|몬스터|Monster|dai|에너지음료
MCD|맥도날드|McDonald|eat|외식
NESN.SW|네슬레|Nestle;Nestlé|hmr dai|세계 최대 식품
HEIA.AS|하이네켄|Heineken|alc|네덜란드 맥주
RI.PA|페르노리카|Pernod Ricard|alc|프랑스 양주
LISN.SW|린트|Lindt|snk|스위스 초콜릿
BATS.L|브리티시아메리칸토바코|British American Tobacco|tob|영국 담배
BN.PA|다논|Danone|dai|유제품
ABI.BR|AB인베브|Anheuser-Busch|alc|맥주 1위
DGE.L|디아지오|Diageo|alc|위스키
2897.T|닛신식품|Nissin;日清|ram|컵누들
2802.T|아지노모토|Ajinomoto;味の素|ing hmr|조미료·반도체 필름
2914.T|일본담배|Japan Tobacco;JT;日本たばこ|tob|담배
2502.T|아사히|Asahi;アサヒ|alc dai|맥주
600519.SS|마오타이|Moutai;茅台|alc|바이주
0322.HK|팅이|Tingyi;康師傅|ram dai|캉스푸 라면
1216.TW|유니프레지던트|Uni-President;統一|ram dai eat|식품·편의점
001130.KS|대한제분|Daehan Flour|ing|밀가루
014710.KS|사조씨푸드|Sajo Seafood|sea|참치·김
004970.KS|신라교역|Silla|sea|원양 참치
027710.KQ|팜스토리|Farmstory|chk ing|돼지고기·배합사료
035810.KQ|이지홀딩스|Easy Holdings|chk ing|사료·양돈·닭 지주
066360.KQ|체리부로|Cherrybro|chk|닭고기
073560.KS|우리손에프앤지|Woorison F&G|chk|양돈
036580.KS|팜스코|Farmsco|chk ing|돼지고기·사료
BTI|브리티시아메리칸토바코|British American Tobacco|tob|던힐·벨로·뷰즈
IMB.L|임페리얼브랜즈|Imperial Brands|tob|영국 담배
""")

CLAIMS = _claims("""
003230.KS|ram|해외 소비자|sales|2026-11|3분기 매출 7,918억원, 영업이익 1,962억원으로 분기 최대다. 해외가 매출의 83.5%다.|https://www.koreareport.co.kr/news/articleView.html?idxno=54909
003230.KS|ram|중국 소비자|order|2026-12|첫 해외 공장을 중국 자싱에 다 지었다. 1월부터 연 11억 개까지 만들어 중국에 판다.|https://zdnet.co.kr/view/?no=20261223162140
004370.KS|ram|국내외 소비자|sales|2026-11|3분기 매출은 9,296억원으로 6.7% 늘었지만 영업이익은 497억원으로 8.6% 줄었다. 국내 원가가 올랐다.|https://www.newsinside.kr/news/articleView.html?idxno=5050133
271560.KS|snk|중국·베트남·러시아|sales|2026-11|3분기 매출 9,227억원(+11.3%), 영업이익 1,509억원(+9.4%)이다.|https://supple.kr/news/cmwfj5hn2mxcsal9pw1lrjata
097950.KS|hmr|국내외 소비자|sales|2026-11|대한통운을 뺀 3분기 영업이익이 2,030억원으로 6.9% 늘었다. 식품 이익은 제자리였다.|https://www.newsinside.kr/news/articleView.html?idxno=5050133
033780.KS|tob|해외 흡연자|sales|2026-11|3분기 영업이익이 5,301억원으로 13.9% 늘었다. 해외 궐련 매출이 가장 많았다.|https://www.businesspost.co.kr/BP?command=article_view&num=451292
005300.KS|dai|국내 소비자|sales|2026-11|3분기 영업이익이 570억원으로 37.9% 줄었다. 국내 소비가 약하고 원료가 비쌌다.|https://www.inthenews.co.kr/news/article.html?no=94220
005180.KS|snk|국내외 소비자|sales|2026-11|3분기 영업이익이 652억원으로 10.7% 늘었다. 매출은 4.8% 줄었고 판촉비를 아꼈다.|https://www.inthenews.co.kr/news/article.html?no=94574
KO|dai|전 세계|sales|2026-10|3분기에 값과 물량을 합쳐 7% 성장했고 한 해 전망을 올렸다.|https://investors.coca-colacompany.com/_assets/_ecae4c357b948965845b22b28d5df02c/cocacolacompany/db/880/11140/earnings_release/Coca-Cola+2026+Q3+Earnings+Release_Full+Release_10.27.26.pdf
PEP|pol|북미 소비자|sales|2026-10|북미 과자가 제자리라 한 해 이익 증가 전망을 4~6%에서 1~2%로 낮췄다. 비만약도 부담으로 꼽힌다.|https://finance.biggo.com/news/a7d52913-7ab5-4bc0-85e7-5c37663ca2ae
MDLZ|snk|전 세계|sales|2026-10|3분기 매출이 99억 7,000만 달러로 2.3% 늘었다. 코코아값은 작년보다 내렸다.|https://sec-api.io/insights/mondelez-mdlz-q3-2026-earnings-sec-filing-analysis
""")

EXPORTS = _prices("""
ram|먹는 것|라면|1902301010|ram
bis|먹는 것|비스킷·초코파이류|190531 190590|snk
ice|먹는 것|아이스크림|2105|snk
lav|먹는 것|조미김|2008995010|sea
dry|먹는 것|마른김|121221|sea
sau|먹는 것|소스·장류|210390|hmr
dum|먹는 것|만두|190220|hmr
tun|먹는 것|참치|160414|sea
kim|먹는 것|김치|2005991000|hmr
ric|먹는 것|즉석밥·떡 등 곡물 조제품|190490|hmr
cho|먹는 것|초콜릿|1806|snk
can|먹는 것|사탕·젤리|1704|snk
hfd|먹는 것|건강식품·조제식품|210690|ing
gin|먹는 것|인삼·홍삼|121120|ing
chk|먹는 것|닭고기 조제품|160232|chk
sug|먹는 것|설탕|1701|ing
pet|먹는 것|사료|2309|ing
ber|먹는 것|딸기|0810100000|ing
pea|먹는 것|배|0808300000|ing
mil|마시고 피우는 것|분유 등 영유아 식품|190110|dai
cof|마시고 피우는 것|커피·차 조제품|2101|dai
bee|마시고 피우는 것|맥주|2203|alc
mak|마시고 피우는 것|막걸리 등 발효주|220600|alc
hea|마시고 피우는 것|궐련형 전자담배|240411|tob
sju|마시고 피우는 것|소주·과일소주|2208904000 220870|alc
drk|마시고 피우는 것|음료|2202|dai
cig|마시고 피우는 것|담배|240220|tob
""")

PLANTS = (
    Plant("중국 자싱", "삼양식품 첫 해외 공장 가동", "003230.KS", "1월", "준공", "2026년 12월 23일 준공, 연 11억 개. 중국에서만 팝니다"),
    Plant("한국", "K-푸드 연간 수출 실적 발표", "", "1월", "예정", "2026년 11월 중순까지 122억 9,000만 달러로 이미 최대"),
    Plant("미국 사우스다코타", "CJ제일제당 만두 공장 완공", "097950.KS", "2027년", "건설 중", "헝가리 공장과 함께 8,000억원을 들입니다. 2024년 11월 발표 기준입니다", "https://magazine.hankyung.com/business/article/202411214931b"),
)

_W = r"식품|라면|과자|음료|주류|소주|맥주|담배|김\b|만두|외식|급식|닭고기|사료|아이스크림|유제품|식자재|food|snack|beverage|noodle|tobacco|cigarette|beer|spirits|drink|dairy|restaurant|chicken|食品|饮料|啤酒|白酒|たばこ|飲料"
TOPIC = Topic(
    key="ind_food", emoji="🍜", title="음식료·담배", short="음식료", unit="분야", db="industry/food.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="음식료", core=re.compile(_W + r"|불닭|K-?푸드|수출|원재료|코코아|설탕|밀가루|organic|volume|pricing", re.I),
    strong=re.compile(r"라면|식품|음료|담배|주류|급식|식자재", re.I), weak=re.compile(r"(?!)"),
    kinds=(("ram", r"라면|불닭"), ("tob", r"담배"), ("eat", r"급식|식자재|프랜차이즈"), ("alc", r"주류|소주|맥주"), ("sea", r"김|참치|수산"), ("dai", r"음료|우유"), ("chk", r"닭|축산|사료"), ("hmr", r"식품|만두|소스")),
    what="**음식료·담배** 분기 실적, 해외 공장·판매망, 값 인상·인하, 수출 실적, 원재료값, 관세·당류·비만약 영향", skip="증권사 목표가·주가 등락·신제품 홍보는 빼십시오. 해외 판매는 나라와 금액을, 공장은 능력과 가동 시기를 적으십시오.", weak_word="용도 미상 계약")

FOOD = Industry(
    key="food", topic=TOPIC, bands=BANDS, page="ind_food.html", hint="삼양식품, 라면, 담배",
    lead="국내는 인구가 줄고 원료가 비싸 남는 게 적습니다. 해외에서 파는 비중이 이익률을 가릅니다.",
    market=("라면 수출은 2026년 1~10월 15억 8,510만 달러로 26.3% 늘어 이미 작년 한 해를 넘었습니다.", "https://www.etoday.co.kr/news/view/2650393"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|수출|성장|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|organic|growth|売上|営業利益|营收|營收",
          "order": r"계약|체결|인수|착공|준공|입점|인상|확정|의결|contract|acquir|agree|launch|sign|approve",
          "test": r"협의|검토|심사|시험 ?판매|허가|negotiat|review|trial|pilot|\bMOU\b"},
    labels={"sales": "판매·실적", "order": "공장·계약", "test": "협의·심사", "plan": "계획", "": "근거 없음"},
    steps="sales=팔렸거나 분기 실적·수출 통계로 나왔다, order=공장 착공·인수·입점·값 인상이 정해졌다, test=협의·심사 중, plan=계획·전망",
    plants=PLANTS, plant_note="2027-01-01에 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="오리온·농심의 해외 공장 판매는 여기 잡히지 않습니다. 지역별로는 소비재 화면과 한국 수출 화면을 함께 보십시오.", fact="해외에서 얼마나 팔고, 한 제품에 기대지 않는가")
