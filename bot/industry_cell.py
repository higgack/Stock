"""🔋 2차전지 소재·장비 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

전기차 완성차와 배터리 회사의 판매는 자동차에, 전기 저장장치 설치는 원전·ESS 에 있다. 여기는 배터리 안에 들어가는 재료와 그 공장 장비를 하나씩 나눠 본다.
근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
lit|리튬·니켈·코발트|배터리의 원료가 되는 금속.|값이 내리면 비싸게 산 재고에서 손실이 난다. 광산이 문을 닫는지 볼 것.|
pre|전구체|양극재 바로 앞 단계의 가루.|대부분 중국산이다. 미국·유럽 규정이 중국산을 막으면 국내 회사가 받는다.|
cat|양극재|배터리 값의 가장 큰 몫. 니켈이 많은 것(NCM)과 싼 철을 쓰는 것(LFP)이 있다.|국내 회사가 LFP로 옮기는 속도. 계약 금액보다 실제 출하량.|
ano|음극재|흑연과 실리콘.|중국이 흑연 수출을 막는지. 실리콘을 섞는 비율이 느는지.|
sep|분리막|양극과 음극이 닿지 않게 막는 얇은 막.|공장이 남아 이익 내기 어렵다. 가동률을 볼 것.|
ele|전해액|이온이 지나다니는 액체와 그 첨가제.|값이 많이 내렸다. 미국 공장에서 파는 양이 느는지 볼 것.|
foil|동박·알루미늄박|재료를 바르는 얇은 금속판.|전기차가 덜 팔리자 AI 서버용 회로박으로 옮기는 회사가 있다.|
can|캔·부품|배터리 겉 통과 안전 부품.|고객 한두 곳에 매출이 몰려 있다. 고객 공장이 도는지 볼 것.|
add|도전재·바인더|전기가 잘 통하게 하고 붙여 주는 재료. 탄소나노튜브가 여기다.|쓰는 양은 적지만 대체하기 어렵다.|
eqp|전극·조립 장비|재료를 바르고 쌓고 검사하는 장비.|배터리 회사가 투자를 미루면 수주가 바로 준다. 받은 주문이 매출로 바뀌는지 볼 것.|
rec|재활용|다 쓴 배터리에서 금속을 다시 꺼낸다.|금속값이 낮으면 이익이 안 난다.|
sol|전고체 소재|액체 대신 고체를 쓰는 다음 세대 배터리 재료.|양산 연도가 자주 밀린다. 시험 공급과 매출을 가를 것.|
cel|배터리 회사|재료를 사 가는 곳.|이 회사들의 공장 가동률이 재료 회사 매출보다 먼저 움직인다.|
""")
BANDS = (("캐고 만드는 원료", "lit pre"), ("4대 재료", "cat ano sep ele"), ("함께 들어가는 것", "foil can add"), ("공장 장비", "eqp"), ("다시 쓰기와 다음 세대", "rec sol"), ("사 가는 곳", "cel"))

COS = _cos("""
247540.KQ|에코프로비엠|EcoPro BM;Ecopro BM|cat|하이니켈 양극재
086520.KQ|에코프로|EcoPro;Ecopro|lit cat|에코프로비엠 지주
450080.KS|에코프로머티|EcoPro Materials;Ecopro Mat;에코프로머티리얼즈|pre|전구체
003670.KS|포스코퓨처엠|POSCO Future M|cat ano pre|양극재·음극재
066970.KS|엘앤에프|L&F|cat|하이니켈·LFP 양극재
005070.KS|코스모신소재|Cosmo AM&T|cat|양극재
005420.KS|코스모화학|Cosmo Chemical|lit rec|황산코발트·재활용
051910.KS|LG화학|LG Chem|cat|양극재·석유화학
101360.KQ|에코앤드림|Eco&Dream|pre|전구체
005490.KS|POSCO홀딩스|POSCO Holdings;포스코홀딩스|lit|아르헨티나 염호 리튬
078600.KQ|대주전자재료|Daejoo Electronic Materials|ano|실리콘 음극재
361610.KS|SK아이이테크놀로지|SK IE Technology;SKIET|sep|분리막
393890.KQ|더블유씨피|WCP|sep|분리막
348370.KQ|엔켐|Enchem|ele|전해액
357780.KQ|솔브레인|Soulbrain|ele|전해액·반도체 약품
278280.KQ|천보|Chunbo|ele|전해질
093370.KS|후성|Foosung|ele|전해질 원료
025900.KQ|동화기업|Dongwha|ele|전해액 자회사
317330.KQ|덕산테코피아|Duksan Techopia|ele|전해액 자회사
011790.KS|SKC|SKC;SK넥실리스|foil|동박
020150.KS|롯데에너지머티리얼즈|Lotte Energy Materials|foil sol|동박
336370.KS|솔루스첨단소재|Solus Advanced Materials|foil|유럽 동박
006110.KS|삼아알미늄|Sam-A Aluminium|foil|알루미늄박
014820.KS|동원시스템즈|Dongwon Systems|foil can|알루미늄박·캔
091580.KQ|상신이디피|Sangsin EDP|can|캔
243840.KQ|신흥에스이씨|Shinheung SEC|can|안전 부품
121600.KQ|나노신소재|Advanced Nano Products|add|탄소나노튜브 도전재
418550.KQ|제이오|JEIO|add|탄소나노튜브
137400.KQ|피엔티|PNT;People & Technology|eqp|전극 장비
222080.KQ|씨아이에스|CIS|eqp sol|전극 장비
372170.KQ|윤성에프앤씨|Yunsung F&C|eqp|섞는 장비
299030.KQ|하나기술|Hana Technology|eqp|조립·검사 장비
378340.KQ|필에너지|Philenergy|eqp|쌓는 장비
259630.KQ|엠플러스|Mplus|eqp|조립 장비
217820.KQ|원익피앤이|Wonik PNE|eqp|충방전 장비
365340.KQ|성일하이텍|SungEel HiTech|rec|재활용
107600.KQ|새빗켐|Sebitchem|rec|재활용
457190.KS|이수스페셜티케미컬|ISU Specialty Chemical|sol|황화리튬
281740.KQ|레이크머티리얼즈|Lake Materials|sol|황화리튬 자회사
373220.KS|LG에너지솔루션|LG Energy Solution|cel|배터리
006400.KS|삼성SDI|Samsung SDI|cel sol|배터리
ALB|앨버말|Albemarle|lit|리튬 1위권
SQM|SQM|Sociedad Quimica|lit|칠레 염호 리튬
LAC|리튬아메리카스|Lithium Americas|lit|미국 리튬 광산
QS|퀀텀스케이프|QuantumScape|sol|전고체
5713.T|스미토모금속광산|Sumitomo Metal Mining;住友金属鉱山|lit cat|니켈·양극재
3407.T|아사히카세이|Asahi Kasei;旭化成|sep|분리막
3402.T|도레이|Toray;東レ|sep|분리막
4004.T|레조낙|Resonac;レゾナック|ano|음극재
4109.T|스텔라케미파|Stella Chemifa;ステラケミファ|ele|전해질
6752.T|파나소닉|Panasonic;パナソニック|cel|배터리
1723.TW|중국탄소화학|China Steel Chemical;中碳|ano|인조흑연
4739.TW|코어맥스|Coremax;康普|pre|황산코발트·니켈
4721.TWO|미치마|Mechema Chemicals;美琪瑪|pre|황산코발트·니켈
300750.SZ|CATL|Contemporary Amperex;宁德时代;寧德時代|cel|배터리 세계 1위
002460.SZ|간펑리튬|Ganfeng Lithium;赣锋锂业|lit|리튬
002466.SZ|톈치리튬|Tianqi Lithium;天齐锂业|lit|리튬
002812.SZ|언제구펀|Semcorp;Yunnan Energy New Material;恩捷股份|sep|분리막 세계 1위
300919.SZ|중웨이|CNGR;中伟股份|pre|전구체 1위권
002709.SZ|톈츠머티리얼즈|Tinci Materials;天赐材料|ele|전해액 세계 1위
300769.SZ|더팡나노|Dynanonic;德方纳米|cat|LFP 양극재
688005.SS|롱바이|Ronbay;容百科技|cat|하이니켈 양극재
603659.SS|푸타이라이|Putailai;璞泰来|ano sep eqp|음극재·분리막 코팅
603799.SS|화유코발트|Huayou Cobalt;华友钴业|lit pre|코발트·니켈·전구체
002340.SZ|거린메이|GEM Co;格林美|rec pre|재활용
1772.HK|간펑리튬(홍콩)|Ganfeng Lithium;贛鋒鋰業|lit|홍콩 상장
9696.HK|톈치리튬(홍콩)|Tianqi Lithium;天齊鋰業|lit|홍콩 상장
1211.HK|비야디|BYD;比亞迪|cel|전기차·배터리
UMI.BR|유미코어|Umicore|cat rec|유럽 양극재·재활용
""")

CLAIMS = _claims("""
003670.KS|cat|국내 배터리 회사|order|2026-08|2027년부터 2032년까지 6년간 LFP용 양극재를 19만톤 넘게 대기로 했다.|https://www.mt.co.kr/industry/2026/08/06/2026080614403914656
003670.KS|cat|삼성SDI|order|2026-10|삼성SDI와 약 6조원 규모 LFP 양극재 공급 계약을 맺었다는 보도다. 금액은 공시로 확인이 필요하다.|https://news.mtn.co.kr/news-detail/2026100621151180825
066970.KS|cat|LG에너지솔루션|order|2026-11|LG에너지솔루션에 약 1조원 규모 LFP 양극재를 대는 계약을 맺었다.|https://news.mtn.co.kr/article/2026110314473565719
247540.KQ|cat|SK온·삼성SDI|sales|2026-11|3분기 영업이익이 120억원이다. 전기 저장장치용 양극재 매출이 173% 늘어 전기차 부진을 메웠다.|https://www.ddaily.co.kr/page/view/2026110510033532272
ALB|lit|배터리·양극재 회사|sales|2026-11|3분기 매출이 16억 달러로 19% 늘었다. 리튬값이 올라 리튬 부문 매출은 58% 늘었다.|https://www.morningstar.com/news/pr-newswire/20261104ph88312/albemarle-reports-third-quarter-2026-results
002460.SZ|lit|배터리·양극재 회사|sales|2026-10|3분기 순이익이 약 7억 5,500만 위안이다. 1년 전보다 36% 늘었지만 앞 분기보다 약 69% 줄었다. 리튬값이 내렸다.|https://www.webull.com/news/15779427573640192
""")

EXPORTS = _prices("""
ncm|양극재|니켈·코발트·망간 양극재|2841909020|cat
nca|양극재|니켈·코발트·알루미늄 양극재|2841909030|cat
lco|양극재|코발트산 리튬|2841909010|cat
elt|전해액|전해액|3824999053|ele
ela|전해액|전해액 첨가제|3824999052|ele
cuf|동박|구리박|741011|foil
alf|동박|알루미늄박|760711|foil
agr|음극재|인조흑연|380110|ano
pvd|재료|배터리용 바인더(PVDF)|3904691000|add
lih|수입|수산화리튬 수입|<2825202000|lit
lic|수입|탄산리튬 수입|<2836910000|lit
nis|수입|황산니켈 수입|<2833240000|lit
ngr|수입|천연흑연 수입|<250410|ano
cev|배터리|전기차용 배터리|8507602000|cel
ces|배터리|저장장치용 배터리|8507603000|cel
""")

PLANTS = (
    Plant("포항", "포스코퓨처엠 LFP 양극재 양산 공급", "003670.KS", "2026년 말", "시작", "하이니켈 줄 일부를 LFP로 바꿨습니다"),
    Plant("대구", "엘앤에프 LFP 양극재 연 6만톤 체제", "066970.KS", "2027년 상반기", "계획", "연 3만톤 공장부터 돌립니다"),
    Plant("충북 오창", "LG에너지솔루션 전력저장용 LFP 전지 생산", "373220.KS", "2027년", "예정", "처음에는 한 해 1GWh입니다. 2025년 11월 발표 기준입니다", "https://www.koreajoongangdaily.com/business/lg-energy-to-mass-produce-lfp-batteries-for-ess-in-korea/12001206"),
)

_W = r"2차전지|이차전지|배터리|양극재|음극재|전구체|분리막|전해액|전해질|동박|리튬|니켈|코발트|흑연|도전재|전고체|\bLFP\b|\bNCM\b|batter|cathode|anode|precursor|separator|electrolyte|copper foil|lithium|nickel|cobalt|graphite|solid-state|正极|正極|负极|隔膜|电解液|锂|鋰|电池|電池|前驱体|リチウム"
TOPIC = Topic(
    key="ind_cell", emoji="🔋", title="2차전지 소재·장비", short="2차전지 소재", unit="분야", db="industry/cell.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="2차전지 소재·장비", core=re.compile(_W + r"|양산|가동률|재고평가|energy storage|\bESS\b", re.I),
    strong=re.compile(r"2차전지|이차전지|배터리|양극재|음극재|전구체|분리막|전해액|동박|리튬|전극|각형|원통형|파우치", re.I), weak=re.compile(r"(?!)"),
    kinds=(("cat", r"양극재"), ("pre", r"전구체"), ("ano", r"음극재|흑연"), ("sep", r"분리막"), ("ele", r"전해액|전해질"), ("foil", r"동박|알루미늄박"), ("add", r"도전재|탄소나노튜브|바인더"), ("sol", r"전고체|황화"), ("rec", r"재활용|폐배터리"), ("can", r"\bCAN\b|캔|캡"), ("lit", r"리튬|니켈|코발트"), ("eqp", r"장비|설비|제조라인|믹싱|코터"), ("cel", r"배터리|2차전지|이차전지")),
    what="**2차전지 소재·장비** 양극재·음극재·분리막·전해액·동박 장기 공급 계약, LFP 양산, 리튬·니켈 값, 장비 수주와 납기 연기, 중국산 규제, 전고체 소재 시험", skip="증권사 목표가·주가 등락은 빼십시오. 계약은 상대·물량·기간을 적고, 양해각서와 본계약을 가르십시오. 완성차 판매 소식은 재료 주문과 이어질 때만 쓰십시오.", weak_word="용도 미상 계약")

CELL = Industry(
    key="cell", topic=TOPIC, bands=BANDS, page="ind_cell.html", hint="에코프로비엠, 전해액, 리튬",
    lead="전기차용은 아직 약하고, 전기 저장장치용 LFP가 새 일감입니다. 국내 양극재 회사들이 LFP 계약을 잇달아 맺었고, 이제 실제로 얼마나 찍어 내는지가 남았습니다.",
    market=("앨버말은 올해 8월까지 세계 리튬 수요가 1년 전보다 48% 늘었다고 했지만, 4분기 매출은 리튬값이 내려 앞 분기보다 줄 것으로 봤습니다.", "https://www.morningstar.com/news/pr-newswire/20261104ph88312/albemarle-reports-third-quarter-2026-results"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|출하|양산|revenue|sales|net (?:income|profit|loss)|profit|earnings|shipment|mass production|売上|営業利益|营收|净利",
          "order": r"계약|체결|수주|공급|선정|contract|agreement|order|supply|award|合同|订单",
          "test": r"시험|샘플|인증|협의|양해각서|평가|개발|sample|qualif|pilot|negotiat|\bMOU\b"},
    labels={"sales": "판매·양산", "order": "공급 계약", "test": "시험·인증", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 양산해 팔고 있다, order=공급 계약을 맺었다, test=샘플·인증·협의 중, plan=계획·정책·전망",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="LFP 양극재와 분리막은 따로 떼어 낸 품목번호가 없어 여기 없습니다. 해외 공장에서 만들어 파는 것도 잡히지 않습니다.", fact="LFP를 실제로 얼마나 찍어 내나, 리튬값이 멈췄나, 장비 주문이 다시 나오나")
