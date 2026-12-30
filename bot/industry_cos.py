"""💄 화장품 — 분야·상장사·첫 근거·수출 품목(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
skin|기초(스킨케어)|토너·에센스·크림. 우리 수출의 가장 큰 몫.|한 제품이 뜬 뒤 다음 제품으로 이어지는지. 광고비를 뺀 이익이 남는지.|
sun|선케어|바르는 자외선 차단제. 미국에서는 의약품처럼 관리된다.|미국이 2026년에 새 차단 성분을 허용했다. 우리 제품을 그대로 팔 수 있는 범위가 넓어지는지 볼 것.|
mak|색조|립·쿠션·아이섀도.|유행이 빨라 재고가 남기 쉽다. 일본과 동남아 비중을 볼 것.|
mask|마스크팩·패드|한 번 쓰는 시트 마스크와 토너 패드.|값이 싸고 부피가 커서 운임과 관세에 민감하다.|
hair|헤어·바디|샴푸, 두피 관리, 세정제.|스킨케어 다음 수출 품목이 될지. 미국 매장에 전용 진열대가 생겼다.|
dev|뷰티 기기|집에서 쓰는 피부 관리 기기.|기기를 산 사람이 화장품을 다시 사는지.|
lux|고급 화장품|면세점과 백화점에서 파는 비싼 브랜드.|중국 소비가 돌아오는지. 비중이 크면 회복도 하락도 크게 온다.|
odm|위탁생산(ODM)|브랜드 대신 개발하고 만들어 주는 회사. 어느 브랜드가 뜨든 물량이 온다.|공장이 얼마나 도는지, 미국·중국 공장이 흑자인지, 큰 고객이 얼마나 몰려 있는지.|
pkg|용기·펌프|화장품을 담는 병, 튜브, 펌프.|작은 브랜드가 늘면 이미 만들어 둔 금형을 쓰는 표준 용기가 잘 팔린다.|
ing|원료|자외선 차단 소재, 펩타이드, 추출물.|글로벌 원료 회사에 넣는 비중과 증설 시점.|
ret|유통|올리브영, 해외 도매, 미국 화장품 매장.|우리 제품을 새 나라 매장에 넣는 회사가 어디인지. 창고 재고가 쌓이는지 볼 것.|
pol|규제·관세|미국 화장품 안전법(MoCRA)·관세, 유럽 성분 규제, 상장 일정.|시행 날짜와 작은 회사 예외를 볼 것.|
""")
BANDS = (("무엇을 파나", "skin sun mak mask hair dev lux"), ("누가 만드나", "odm pkg ing"), ("어디서 팔리나", "ret pol"))

COS = _cos("""
278470.KS|에이피알|APR|skin dev|메디큐브, 뷰티 기기
090430.KS|아모레퍼시픽|Amorepacific|skin lux|설화수·라네즈·코스알엑스
002790.KS|아모레퍼시픽홀딩스|Amorepacific Holdings;아모레G;아모레퍼시픽그룹|skin mak|아모레 지주, 이니스프리
051900.KS|LG생활건강|LG H&H;LG생건|lux hair|더후·생활용품
483650.KS|달바글로벌|d'Alba|skin sun|미스트·선크림
018290.KQ|브이티|VT|skin mask|리들샷
237880.KQ|클리오|CLIO|mak|색조, 구달
114840.KQ|아이패밀리에스씨|iFamily|mak|롬앤
439090.KQ|마녀공장|ma:nyo|skin|클렌징 오일
078520.KS|에이블씨엔씨|Able C&C;미샤|mak skin|미샤
214420.KS|토니모리|Tonymoly|mak mask|로드숍, 메가코스
018250.KS|애경산업|Aekyung|mak hair|에이지투웨니스
092730.KQ|네오팜|Neopharm|skin|아토팜
214450.KQ|파마리서치|PharmaResearch|skin|리쥬란 화장품
031430.KS|신세계인터내셔날|Shinsegae International|lux ret|수입 향수·연작
027050.KQ|코리아나|Coreana|skin odm|코리아나화장품
192820.KS|코스맥스|Cosmax|odm mask|세계 1위 화장품 ODM
161890.KS|한국콜마|Kolmar;Kolmar Korea|odm sun|선크림 ODM
024720.KS|콜마홀딩스|Kolmar Holdings|odm|콜마 지주
241710.KQ|코스메카코리아|Cosmecca|odm|미국 잉글우드랩 모회사
950140.KQ|잉글우드랩|Englewood Lab|odm sun|미국 공장 ODM
352480.KQ|씨앤씨인터내셔널|C&C International|odm mak|색조 ODM
123330.KQ|제닉|Genic|odm mask|하이드로겔 마스크
003350.KS|한국화장품제조|Hankook Cosmetics Manufacturing|odm|ODM
251970.KQ|펌텍코리아|Pumtech|pkg|펌프·튜브 용기
086710.KQ|선진뷰티사이언스|Sunjin Beauty|ing sun|무기 자외선 차단 소재
453860.KQ|에이에스텍|AS Tech|ing sun|유기 자외선 차단 원료
214370.KQ|케어젠|Caregen|ing|펩타이드
052260.KQ|현대바이오랜드|Hyundai Bioland|ing|천연 원료·마스크 시트
257720.KQ|실리콘투|Silicon2;SILICON2|ret|K뷰티 해외 도매
001040.KS|CJ|CJ|ret|올리브영 모회사
OR.PA|로레알|L'Oréal;L'Oreal;L’Oréal|skin mak hair lux|세계 1위
EL|에스티로더|Estée Lauder;Estee Lauder|lux skin|고급 화장품·향수
ELF|엘프뷰티|e.l.f.|mak skin pol|저가 색조·로드, 중국 생산이 많아 관세에 민감
COTY|코티|Coty|lux mak|향수
ULTA|울타뷰티|Ulta|ret|미국 화장품 전문점
TGT|타깃|Target|ret|미국 대형마트, 뷰티 스튜디오
MC.PA|LVMH|LVMH;Sephora|ret lux|세포라 모회사
PG|P&G|Procter|hair lux|SK-II·팬틴
UL|유니레버|Unilever|hair skin|도브
BEI.DE|바이어스도르프|Beiersdorf|sun skin|니베아
HEN3.DE|헨켈|Henkel|hair|독일, 헤어·세제
GIVN.SW|지보단|Givaudan|ing|향료
4911.T|시세이도|Shiseido;資生堂|lux sun|일본 1위
4452.T|가오|Kao;花王|hair sun|비오레
4922.T|고세|Kose;KOSÉ;コーセー|skin lux|데코르테
603605.SS|프로야|Proya;珀莱雅|skin mak|중국 최대 토종 브랜드
1318.HK|마오거핑|Mao Geping;毛戈平|mak lux|중국 고급 색조
2145.HK|상메이|Chicmax;上美|skin|중국 칸스
300957.SZ|보타니|Botanee;贝泰妮|skin|중국 민감성 피부 화장품
460870.KQ|에스엠씨지|SMCG|pkg|유리 용기
ATR|앱타|Aptar|pkg|펌프·스프레이
SLGN|실간|Silgan|pkg|펌프·금속 용기
078140.KQ|대봉엘에스|Daebong LS|ing|화장품 원료
6630.T|YA-MAN|ヤーマン|dev|가정용 고주파 미용기기
""")

CLAIMS = _claims("""
278470.KS|skin|미국 등 해외|sales|2026-10|3분기 매출 7,731억원(+100.3%), 영업이익 1,606억원(+68.9%). 영업이익이 아모레퍼시픽그룹과 LG생활건강을 모두 앞섰다.|https://www.inews24.com/view/2022656
090430.KS|skin|북미·유럽|sales|2026-10|3분기 매출 1조 1,295억원(+11%), 영업이익 1,152억원(+25%)이다.|https://news.mtn.co.kr/article/2026102917475866560
002790.KS|skin|회사 전체|sales|2026-10|3분기 영업이익이 1,301억원으로 24.7% 늘었다.|https://news.mtn.co.kr/article/2026102917475866560
051900.KS|lux|국내·중국|sales|2026-10|3분기 영업이익은 704억원이다. 화장품 사업은 아직 적자지만 손실이 줄었다.|https://www.inews24.com/view/2022656
483650.KS|skin|해외|sales|2026-11|3분기 매출 1,556억원(+36.3%), 영업이익 334억원(약 +101%). 해외가 매출의 75%다.|https://news2day.co.kr/article/20261112500327
114840.KQ|mak|미국·유럽 준비|sales|2026-11|3분기 매출 556억원(+3.9%), 영업이익 19억원(-69.5%). 미국·유럽 확장 비용을 먼저 썼다.|https://dealsite.co.kr/articles/172632
214420.KS|mak|국내 매장|sales|2026-11|3분기 매출 562억원으로 제자리였고 영업이익은 31억원으로 27.9% 줄었다.|https://news.tf.co.kr/read/economy/2357252.htm
192820.KS|odm|국내외 브랜드|sales|2026-11|3분기 매출 8,758억원(+50%), 영업이익 833억원(+95%). 미국 법인이 두 분기 연속 흑자를 냈다.|https://news2day.co.kr/article/20261111500304
161890.KS|odm|국내외 브랜드|sales|2026-11|3분기 매출 8,282억원(+21.3%), 영업이익 819억원(+40.5%). 선크림과 기초 제품이 함께 늘었다.|https://news.mtn.co.kr/article/2026110610175545288
251970.KQ|pkg|화장품 브랜드|sales|2026-11|3분기 영업이익이 251억원으로 64% 늘었다.|https://www.knowingasset.com/app/calendar/14768
257720.KQ|ret|유럽·미국 매장|sales|2026-11|3분기 매출 4,243억원(+41.7%), 영업이익 696억원(+10.4%)이다. 매출만큼 이익이 늘지는 못했다.|https://www.knowingasset.com/app/calendar/15113
001040.KS|ret|세포라|sales|2026-08|미국 세포라 580여 개 매장에 올리브영이 고른 K뷰티 진열대가 들어갔다.|https://www.emarketer.com/content/sephora-taps-olive-young-scale-k-beauty-demand-surges
001040.KS|ret|미국 소비자|plan|2026-08|미국 캘리포니아에 연 매장 두 곳에 이어 2027년 상반기까지 다섯 곳을 더 열 계획이다.|https://cosmeticsbusiness.com/olive-young-to-open-five-more-us-stores
TGT|ret|K뷰티 브랜드|sales|2026-09|울타 매장이 빠진 자리에 자체 화장품 매장 '뷰티 스튜디오'를 열고 K뷰티 브랜드를 들였다.|https://www.modernretail.co/operations/target-gets-k-beauty-brands-to-think-beyond-sephora-ulta-with-new-beauty-studio/
OR.PA|skin|세계|sales|2026-10|3분기 매출 115억 6,000만 유로로 11.9% 늘었다.|https://www.newsquawk.com/headlines/loreal-or-fp-q3-2026-eur-sales-1156bln-exp-1123bln-adj-lfl-revenue-77-exp-543-2026-outlook-sees-another-year-of-growth-in-sales-and-profit
EL|lux|중국·세계|sales|2026-11|7~9월 매출이 7% 늘었고 중국 본토도 9% 늘었다. 한 해 전망을 올렸다.|https://www.elcompanies.com/en/news-and-media/newsroom/press-releases/2026/11-02-2026-110046663
ELF|mak|미국 소비자|sales|2026-11|7~9월 매출이 5억 2,080만 달러로 51% 늘었다. 헤일리 비버의 로드를 사들인 효과가 컸다.|https://www.personalcareinsights.com/news/elf-beauty-q2-earnings-rhode.html
ULTA|ret|미국 소비자|sales|2026-12|8~10월 매출이 7.8% 늘었고 한 해 전망을 다시 올렸다.|https://www.personalcareinsights.com/news/ulta-beauty-q3-2026-sales-raises-outlook.html
4911.T|lux|중국·면세|sales|2026-11|1~9월 핵심 영업이익이 675억엔으로 124% 늘었다. 다만 중국 소비자 구매는 1년 전보다 적었다.|https://www.personalcareinsights.com/news/shiseido-2026-profit-growth-turnaround.html
603605.SS|skin|중국 소비자|sales|2026-10|3분기 매출이 29.76% 늘었지만 광고비가 늘어 순이익은 61.18% 줄었다.|https://wap.eastmoney.com/a/202610293914421593.html
""")

EXPORTS = _prices("""
skin|기초·색조|기초 화장품|3304991000|skin
make|기초·색조|메이크업(쿠션 등)|3304992000|mak
lip|기초·색조|입술 화장품|330410|mak
eye|기초·색조|눈 화장품|330420|mak
etc|기초·색조|그 밖의 화장품(선크림 등)|3304999000|sun
mask|기초·색조|마스크팩|3307904000|mask
wash|세정·헤어|세안제|3401300000|skin
sham|세정·헤어|샴푸|3305100000|hair
hair|세정·헤어|그 밖의 헤어 제품|330590|hair
nail|기초·색조|매니큐어|330430|mak
pow|기초·색조|파우더|330491|mak
bath|세정·헤어|목욕용 제품|330730|hair
tooth|세정·헤어|치약|330610|hair
puff|기기·향수|분첩·패드|961620|pkg
imp|수입|기초 화장품 수입|<3304991000|lux
dev|기기·향수|미용 기기|8543702020|dev
perf|기기·향수|향수|330300|lux
""")

PLANTS = (
    Plant("한국", "구다이글로벌(조선미녀·티르티르) 코스피 상장", "", "2027년", "예비심사 신청", "2026년 11월에 신청했습니다. 상장 날짜는 정해지지 않았습니다"),
    Plant("미국", "올리브영 캘리포니아 매장 다섯 곳 추가", "001040.KS", "상반기", "계획", "2026년에 두 곳을 열었습니다"),
    Plant("해외", "세포라 올리브영 진열대 확대(캐나다·호주·영국·중동)", "001040.KS", "2027년", "계획", "2026년 미국에서 시작했습니다"),
)

_W = r"화장품|뷰티|스킨케어|색조|선크림|선케어|마스크팩|올리브영|cosmetic|beauty|skin ?care|makeup|fragrance|sunscreen|化妆品|美妆|护肤|化粧品|スキンケア"
TOPIC = Topic(
    key="ind_cos", emoji="💄", title="화장품", short="화장품", unit="분야", db="industry/cos.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="화장품",
    core=re.compile(_W + r"|메디큐브|라네즈|설화수|코스알엑스|롬앤|리들샷|ODM|브랜드|용기|세포라|sephora|rhode|色妆|彩妆", re.I),
    strong=re.compile(r"화장품|스킨케어|색조|선크림|선케어|마스크\s*팩|뷰티\s*(?:기기|디바이스)|화장품\s*(?:용기|원료)", re.I),
    weak=re.compile(r"(?!)"), kinds=(("sun", r"선크림|선케어|자외선"), ("mask", r"마스크\s*팩|시트"), ("mak", r"색조|메이크업|립"), ("dev", r"기기|디바이스"), ("pkg", r"용기|펌프"), ("ing", r"원료"), ("hair", r"샴푸|헤어"), ("odm", r"ODM|OEM|위탁"), ("skin", r"화장품|스킨케어")),
    what="**화장품** 해외 매장·온라인 판매 확대, 위탁생산 수주·증설, 나라별 수출 통계, 성분·관세 규제, 인수·상장, 분기 실적", skip="증권사 목표가·주가 등락·광고 모델 발탁·할인 행사 알림은 빼십시오. 매장 수·나라를 적으십시오.", weak_word="용도 미상 계약")

COSM = Industry(
    key="cos", topic=TOPIC, bands=BANDS, page="ind_cos.html", hint="에이피알, 선크림, 올리브영",
    lead="중국에 기대던 화장품이 미국·유럽으로 팔리는 산업이 됐습니다. 새 브랜드가 뜰 때마다 위탁생산·용기·도매 회사로 주문이 이어집니다.",
    market=("2026년 11월 화장품 수출은 14억 5,000만 달러로 52.8% 늘었고, 미국과 유럽연합은 두 배 이상 늘었습니다(산업통상부).", "https://sateconomy.co.kr/news/view/1065607268857327"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|출시|입점|수출|revenue|sales|net (?:income|profit)|operating (?:income|profit|loss)|launch|opened|stores|売上|营收|营业收入|營收",
          "order": r"수주|계약|체결|인수|확정|시행|승인|허가|approv|acquir|agree|sign|contract",
          "test": r"임상|심사|신청|제출|시범|trial|submit|application|review|pilot"},
    labels={"sales": "판매·실적", "order": "계약·인수", "test": "심사·시범", "plan": "계획", "": "근거 없음"},
    steps="sales=매장·온라인에서 팔리거나 분기 실적으로 나왔다, order=공급·인수 계약을 맺었거나 규제가 확정됐다, test=상장·허가 심사 중이거나 시범 판매 중, plan=계획·전망",
    plants=PLANTS, plant_note="2026-12-26에 보도로 확인했습니다. 날짜는 바뀔 수 있고 결과는 '최근 소식'에 쌓입니다.", plant_head=("2027년 일정", "2027년에 지켜볼 일정", "회사·일정", "시기"),
    exports=EXPORTS, export_note="해외 공장에서 만든 몫과 여행객이 사 간 몫은 들어 있지 않습니다. 선크림은 '그 밖의 화장품'에 섞여 있습니다.", fact="어느 나라 매장에서 팔리고, 누가 만들고, 이익이 남나")
