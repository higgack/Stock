"""💊 제약·바이오 — 분야·상장사·첫 근거·수출 품목·허가 일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
obe|비만·당뇨|주 1회 맞거나 하루 한 번 먹어 식욕을 줄이는 약(GLP-1 계열). 제약 역사상 가장 큰 시장이 됐다.|주사에서 알약으로 넘어가는 속도, 보험 적용 범위, 약값 인하 폭을 볼 것.|
onc|항암제|암세포를 직접 죽이거나 면역이 공격하게 만드는 약. 신약 개발비가 가장 많이 들어간다.|키트루다 특허가 2028년부터 끝난다. 뒤를 잇는 약이 무엇인지 볼 것.|
adc|항체약물접합체(ADC)|항체에 독한 약을 매달아 암세포에만 떨어뜨리는 방식.|임상 3상 생존 기간이 기존 약보다 긴지, 부작용이 견딜 만한지 볼 것.|
imm|면역·염증|건선·아토피·류머티즘·장염 약.|한 번 쓰면 오래 쓰는 약이라 처방 점유율이 천천히, 오래 간다.|
cns|뇌·신경|뇌전증·알츠하이머·우울증 약.|효과를 숫자로 보이기 어려워 임상 실패가 잦다. 판매가 시작된 약과 후보를 구분할 것.|
rare|희귀질환·유전자|환자는 적고 값이 비싼 약, 유전자·세포 치료제.|빅파마가 가장 비싸게 사들이는 분야. 환자 수와 약값을 곱해 볼 것.|
vac|백신·혈액제제|예방 백신과 혈장으로 만드는 약.|정부 구매와 계절에 따라 분기 매출이 크게 흔들린다.|
bsi|바이오시밀러|특허가 끝난 바이오의약품의 복제약. 값이 싸다.|경쟁사 수와 미국 보험 목록 등재 여부가 값을 정한다. 직접 파는지 맡겨 파는지도 볼 것.|
cdmo|위탁개발·생산(CDMO)|다른 회사의 약을 대신 만들어 주는 사업.|새 공장이 도는 비율(가동률)과 수주잔고. 미국이 중국 업체를 밀어내는 규제가 수요를 옮긴다.|
plt|플랫폼 기술|약을 피하주사로 바꾸거나 뇌로 보내는 기술처럼 여러 약에 붙는 기술.|계약금·마일스톤은 한 번이고 로열티는 계속 들어온다. 이익이 어느 쪽에서 나왔는지 가를 것.|
kor|국내 전문약·제네릭|병원 처방약과 복제약. 국내 전통 제약사의 본업.|2027년 4월부터 복제약 값이 단계적으로 내린다. 자체 신약 비중을 볼 것.|
tool|시약·장비·원료|연구·생산에 쓰는 장비, 시약, 배지, 원료의약품.|바이오 공장이 바쁘면 소모품 주문이 먼저 는다.|
deal|기술수출·인수합병|후보물질을 팔거나 회사를 사고파는 거래.|총액보다 계약금(돌려주지 않는 돈)을 볼 것. 나머지는 성공해야 받는다.|
pol|약값·관세 정책|미국 약값 인하 협약, 의약품 관세, 중국 바이오 규제, 국내 약가 개편.|발표와 시행 날짜, 예외를 받은 회사가 어디인지 볼 것.|
""")
BANDS = (("약(무엇을 고치나)", "obe onc adc imm cns rare vac"), ("만들고 파는 방식", "bsi cdmo plt kor tool"), ("판이 바뀌는 곳", "deal pol"))

COS = _cos("""
207940.KS|삼성바이오로직스|Samsung Biologics;삼성바이오|cdmo adc|세계 최대급 위탁생산
068270.KS|셀트리온|Celltrion|bsi imm|바이오시밀러·짐펜트라
196170.KQ|알테오젠|Alteogen|plt|피하주사 전환 효소
326030.KS|SK바이오팜|SK Biopharmaceuticals;SK Biopharm|cns|뇌전증 신약 엑스코프리
000100.KS|유한양행|Yuhan|onc kor|폐암 신약 렉라자
128940.KS|한미약품|Hanmi|obe kor deal|비만 신약 에페글레나타이드
069620.KS|대웅제약|Daewoong|kor|나보타·펙수클루
185750.KS|종근당|Chong Kun Dang;CKD|kor|전문약
006280.KS|녹십자|GC Biopharma;GC녹십자|vac rare|혈액제제 알리글로·백신
302440.KS|SK바이오사이언스|SK bioscience|vac cdmo|백신, 독일 IDT 인수
141080.KQ|리가켐바이오|LigaChem|adc deal|ADC 플랫폼
298380.KQ|에이비엘바이오|ABL Bio|plt onc deal|뇌 전달 플랫폼·이중항체
028300.KQ|HLB|HLB|onc|간암 신약 리보세라닙
950160.KQ|코오롱티슈진|Kolon TissueGene|rare|무릎 관절염 세포치료제 TG-C
145020.KQ|휴젤|Hugel|kor|보툴리눔 톡신
086900.KQ|메디톡스|Medytox|kor|보툴리눔 톡신
237690.KS|에스티팜|ST Pharm|cdmo tool|올리고 원료 생산
226950.KQ|올릭스|OliX|obe rare deal|RNA 치료제
347850.KQ|디앤디파마텍|D&D Pharmatech|obe deal|먹는 비만약
087010.KQ|펩트론|Peptron|plt obe|약효 지속 플랫폼
310210.KQ|보로노이|Voronoi|onc|표적 항암제
214450.KQ|파마리서치|PharmaResearch|kor|리쥬란
206650.KQ|유바이오로직스|EuBiologics|vac|콜레라 백신
003850.KS|보령|Boryung|kor onc|고혈압약·항암제
170900.KS|동아에스티|Dong-A ST|kor|전문약
195940.KQ|HK이노엔|HK inno.N;HK이노엔|kor|위식도역류 신약 케이캡
195990.KQ|에이비프로바이오|Abpro Bio|onc|항체 신약
053030.KQ|바이넥스|Binex|cdmo|위탁생산
LLY|일라이릴리|Eli Lilly;Lilly|obe cns onc deal|마운자로·젭바운드
NVO|노보노디스크|Novo Nordisk|obe|위고비·오젬픽
MRK|머크(MSD)|Merck;MSD|onc vac|키트루다
PFE|화이자|Pfizer|onc vac obe|항암제·백신
ABBV|애브비|AbbVie|imm cns deal|스카이리치·린버크
JNJ|존슨앤드존슨|Johnson & Johnson;J&J|onc imm|다잘렉스·리브리반트
BMY|BMS|Bristol Myers;Bristol-Myers|onc cns|옵디보
AMGN|암젠|Amgen|obe bsi imm|월 1회 비만 후보
GILD|길리어드|Gilead|vac onc|HIV·항암
REGN|리제네론|Regeneron|imm onc|듀피젠트·아일리아
VRTX|버텍스|Vertex|rare|낭포성 섬유증·통증
BIIB|바이오젠|Biogen|cns rare|알츠하이머
MRNA|모더나|Moderna|vac onc|mRNA
ALNY|앨나일람|Alnylam|rare|RNA 치료제
DYN|다인|Dyne|rare|근육병
PRAX|프랙시스|Praxis|cns|떨림·뇌전증
EXEL|엑셀릭시스|Exelixis|onc|항암
TMO|써모피셔|Thermo Fisher|tool cdmo|장비·위탁생산
DHR|다나허|Danaher|tool|바이오 공정 장비(싸이티바)
ONC|비원메디슨|BeOne;BeiGene|onc|브루킨사
AZN|아스트라제네카|AstraZeneca|onc adc rare deal|항암·희귀질환
GSK|GSK|GSK|vac onc|백신
NVS|노바티스|Novartis|imm rare onc|방사성 의약품
SNY|사노피|Sanofi|imm vac rare deal|듀피젠트
ROG.SW|로슈|Roche|onc obe|항암·진단
LONN.SW|론자|Lonza|cdmo|위탁생산
SDZ.SW|산도스|Sandoz|bsi|바이오시밀러
TEVA|테바|Teva|bsi cns pol|제네릭·바이오시밀러
4502.T|다케다|Takeda;武田|imm rare|소화기·희귀질환
4568.T|다이이찌산쿄|Daiichi Sankyo;第一三共|adc onc|엔허투
4519.T|주가이|Chugai;中外製薬|onc obe|먹는 비만약 원개발
4503.T|아스텔라스|Astellas;アステラス|onc|항암
4507.T|시오노기|Shionogi;塩野義|rare vac deal|감염병·ALS
4523.T|에자이|Eisai;エーザイ|cns|알츠하이머 레켐비
2269.HK|우시바이오로직스|WuXi Biologics;药明生物|cdmo pol|위탁생산
603259.SS|우시앱텍|WuXi AppTec;药明康德|cdmo tool pol|위탁개발·생산
600276.SS|항서제약|Hengrui;恒瑞|onc deal|중국 최대 신약사
9926.HK|아케소|Akeso;康方|onc deal|이중항체
6446.TW|파마에센시아(藥華藥)|PharmaEssentia;藥華藥|rare|희귀 혈액암
092040.KQ|아미코젠|Amicogen|tool|배지·정제 레진
SRT3.DE|싸토리우스|Sartorius|tool|배양기·여과
3407.T|아사히카세이|Asahi Kasei;旭化成|tool|바이러스 여과막
0126Z0.KS|삼성에피스홀딩스|Samsung Epis;삼성바이오에피스|bsi|바이오시밀러(삼성바이오에피스 지주)
HALO|할로자임|Halozyme|plt|정맥주사를 피하주사로 바꾸는 기술
""")

CLAIMS = _claims("""
207940.KS|cdmo|글로벌 제약사|sales|2026-10|3분기 매출 1조 4,903억원, 영업이익 6,401억원. 올해 산 미국 록빌 공장 매출이 더해져 한 해 매출 성장 전망을 20%로 올렸다.|https://dailypharm.com/user/news/343656
207940.KS|cdmo|유럽 제약사(비공개)|order|2026-12|유럽 제약사와 맺은 위탁생산 계약이 고객 요청으로 2,796억원에서 4,289억원으로 늘었다.|https://sateconomy.co.kr/news/view/1065574620592627
068270.KS|bsi|미국·유럽|sales|2026-10|3분기 매출 1조 5,755억원, 영업이익 5,253억원(+74.3%)으로 분기 최대다.|https://economist.co.kr/article/view/ecn202610270055
196170.KQ|plt|MSD(키트루다 큐렉스)|sales|2026-11|3분기 매출 1,198억원으로 144% 늘어 처음 1,000억원을 넘었다. 피하주사형 키트루다가 팔리면서 기술료가 늘었다.|https://biz.sbs.co.kr/amp/article/20000343904
326030.KS|cns|미국 환자|sales|2026-11|3분기 영업이익 1,163억원(+65.9%). 뇌전증 신약 엑스코프리의 미국 매출이 1억 5,681만 달러다.|https://www.ddaily.co.kr/page/view/2026110519472650183
128940.KS|obe|국내 환자|order|2026-10|국내 개발 첫 비만 신약 에페글레나타이드가 식약처 허가를 받았다.|https://biz.sbs.co.kr/amp/article/20000338812
000100.KS|kor|회사 전체|sales|2026-11|3분기 영업이익이 1년 전보다 늘었다.|https://www.mt.co.kr/article/2026110614512121711
128940.KS|kor|회사 전체|sales|2026-11|3분기 영업이익 378억원으로 31.3% 줄었다. 중국 자회사 북경한미가 부진했다.|https://www.mt.co.kr/article/2026110614512121711
069620.KS|kor|미국 등|sales|2026-11|3분기 영업이익 768억원으로 43.5% 늘었다. 보툴리눔 톡신 나보타 매출이 분기 최대다.|https://www.mt.co.kr/article/2026110614512121711
302440.KS|vac|백신·위탁생산 고객|sales|2026-11|3분기 매출 1,824억원(+21%), 영업손실 112억원으로 손실이 42% 줄었다.|https://news.mtn.co.kr/article/2026110516232129510
028300.KQ|onc|FDA|test|2026-11|간암 신약 리보세라닙을 FDA에 다시 냈다. 심사 목표일은 2027년 4월 9일이고 이번이 네 번째 도전이다.|https://medicaltimes.com/Main/News/NewsView.html?ID=1171608
214450.KQ|kor|해외 고객|sales|2026-11|3분기 매출 1,715억원(+26.7%), 영업이익 626억원. 이익률이 낮은 화장품 비중이 커져 이익률이 36.5%로 내렸다.|https://dailypharm.com/user/news/344631
145020.KQ|kor|미국·중국|sales|2026-11|1~9월 매출이 3,521억원으로 15% 늘었다.|https://www.morningstar.com/news/pr-newswire/20261104cn88538/hugel-reports-q1-q3-net-sales-of-krw3521-billion-up-15-year-on-year
LLY|obe|마운자로·젭바운드 환자|sales|2026-10|3분기 매출 약 244억 달러로 39% 늘었다. 비만·당뇨약 둘이 3분의 2를 차지하고, 한 해 전망을 910억~920억 달러로 올렸다.|https://www.zacks.com/stock/news/3018734/lly-stock-jumps-as-q3-earnings-beat-estimates-2026-sales-view-raised
NVO|obe|위고비 알약 환자|sales|2026-11|3분기 위고비 알약 매출이 53억 9,000만 크로네로 직전 분기보다 53% 늘었다. 올해 전망을 세 번째로 올렸다.|https://www.businessday.co.za/world/2026-11-04-novo-nordisk-lifts-2026-outlook-as-wegovy-pill-surges/
MRK|onc|키트루다 환자|sales|2026-10|3분기 매출 181억 달러(+5%). 키트루다가 86억 달러로 거의 절반이다.|https://lifesciencedaily.news/pharma-q3-2026-earnings/
ABBV|imm|스카이리치·린버크 환자|sales|2026-10|3분기 스카이리치 매출이 57억 7,600만 달러(+22.7%), 린버크가 27억 600만 달러(+23.9%)다.|https://www.prnewswire.com/news-releases/abbvie-reports-third-quarter-2026-financial-results-302924866.html
REGN|imm|듀피젠트 등|sales|2026-10|3분기 매출 51억 달러로 36% 늘었다.|https://www.morningstar.com/news/globe-newswire/9856733/regeneron-reports-third-quarter-2026-financial-and-operating-results
GILD|vac|HIV 환자|sales|2026-10|3분기 제품 매출 83억 달러로 13% 늘었고 한 해 전망을 다시 올렸다.|https://www.gilead.com/news/news-details/2026/gilead-sciences-announces-third-quarter-2026-financial-results
ONC|onc|브루킨사 환자|sales|2026-11|3분기 매출 약 19억 달러로 34% 늘었고 한 해 전망을 올렸다.|https://via.ritzau.dk/pressemeddelelse/15272051/beone-medicines-announces-third-quarter-2026-financial-results-and-business-updates?publisherId=90456
TMO|tool|제약·연구 고객|sales|2026-10|3분기 매출 121억 4,000만 달러로 9% 늘었다.|https://www.proactiveinvestors.com/companies/news/1100478
AZN|deal|리듬 파마슈티컬스|order|2026-12|희귀 비만약 회사 리듬을 101억 달러에 사기로 했다. 2027년 상반기에 마무리할 예정이다.|https://www.rttnews.com/3723260/astrazeneca-to-acquire-rhythm-pharmaceuticals-for-10-1-bln.aspx?type=maa
SNY|deal|인스메드|order|2026-11|폐질환 신약 회사 인스메드를 410억 달러에 사기로 했다.|https://www.labiotech.eu/trends-news/biotech-deals-november-2026/
4507.T|deal|F2G|order|2026-12|항진균제 회사 F2G를 계약금 8억 달러에 사기로 했다.|https://www.pharmexec.com/view/shionogi-acquires-f2g-eli-lilly-multi-target-collaboration-biolojic-design-metis-ai-research-biogen
4568.T|adc|엔허투 환자|sales|2026-10|4~9월 매출 1조 1,670억엔(+19.7%), 영업이익 1,938억엔(+34.4%). 항암제가 성장을 이끌었다.|https://biospace.com/press-releases/daiichi-sankyo-reports-second-quarter-fiscal-year-2026-financial-results
603259.SS|pol|미국 국방부|test|2026-11|미국 국방부 중국군 기업 명단에 올랐지만 법원이 집행을 멈추게 했다.|https://www.hklaw.com/en/insights/publications/2026/11/the-double-helix-bind-wuxi-walks-off-pentagon-list
TEVA|pol|미국 정부|order|2026-08|미국 약값을 다른 선진국 수준에 맞추는 협약에 아홉 회사와 함께 들어갔다.|https://www.whitehouse.gov/fact-sheets/2026/08/fact-sheet-president-donald-j-trump-announces-deal-with-nine-additional-pharmaceutical-manufacturers-to-lower-drug-prices-for-americans/
""")

EXPORTS = _prices("""
bio|바이오의약품|면역물품(항체약·바이오시밀러)|300215|bsi
bulk|바이오의약품|면역물품 원액(위탁생산)|300213 300214|cdmo
tox|바이오의약품|보툴리눔 톡신|3002491000|kor
vac|바이오의약품|백신|300241|vac
blood|바이오의약품|혈액제제·면역혈청|300212|vac
cell|바이오의약품|세포치료제|300251|rare
onc|합성의약품|항암제|3004491000 3004901000|onc
anti|합성의약품|항생제|300410 300420|kor
etc|합성의약품|그 밖의 의약품|3004909900|kor
ins|합성의약품|인슐린 제제|300431|obe
hor|합성의약품|호르몬제|300439|obe
het|원료|핵산 등 헤테로고리 원료|293499|tool
pip|원료|질소고리 화합물 원료|293359|tool
vit|원료|비타민|2936|tool
api|원료|항생물질 원료|2941|tool
glp|원료|호르몬·펩타이드 원료|2937|tool
""")

PLANTS = (
    Plant("미국", "다인 — 근육병 신약(zeleciment rostudirsen)", "DYN", "1월 21일", "FDA 심사", "우선심사 목표일"),
    Plant("미국", "프랙시스 — 떨림 신약(ulixacaltamide)", "PRAX", "1월 29일", "FDA 심사", "심사 목표일"),
    Plant("미국", "길리어드 — 주 1회 HIV 예방 알약(Yeztugo)", "GILD", "2월 2일", "FDA 심사", "심사 목표일"),
    Plant("미국", "버텍스 — 신장병 신약(povetacicept)", "VRTX", "2월 28일", "FDA 심사", "늦어도 이날까지"),
    Plant("미국", "엑셀릭시스 — 항암제(zanzalintinib)", "EXEL", "3월 3일", "FDA 심사", "석 달 미뤄진 날짜"),
    Plant("미국", "HLB — 간암 신약 리보세라닙", "028300.KQ", "4월 9일", "FDA 심사", "세 번 보완 요구를 받은 뒤 네 번째 도전"),
    Plant("미국", "코오롱티슈진 — TG-C 허가 신청", "950160.KQ", "1분기", "신청 계획", "회사가 밝힌 계획이며 3상 결과를 확인할 것"),
    Plant("한국", "복제약 값 단계 인하 시작", "", "4월", "시행 예정", "이미 팔리는 복제약을 45% 수준까지 차례로 조정"),
)

_W = r"제약|바이오|의약|신약|임상|항암|비만|치료제|백신|톡신|허가|환자|pharma|biotech|biolog|\bdrugs?\b|therap|medicine|clinical|\bFDA\b|oncolog|patient|obesity|vaccine|製薬|医薬|药|藥|制药"
TOPIC = Topic(
    key="ind_bio", emoji="💊", title="제약·바이오", short="제약·바이오", unit="분야", db="industry/bio.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W + r"|헬스|health", re.I), about_word="제약·바이오",
    core=re.compile(_W + r"|위탁생산|기술수출|기술이전|\bADC\b|\bC(?:D)?MO\b|\bGLP-?1\b|시밀러", re.I),
    strong=re.compile(r"의약품|신약|임상|기술이전|기술수출|위탁생산|백신|품목허가|바이오시밀러|항체|톡신|치료제", re.I),
    weak=re.compile(r"(?!)"), kinds=(("deal", r"기술이전|기술수출|라이선스|공동연구"), ("cdmo", r"위탁생산|CMO|CDMO|의약품\s*(?:생산|공급)"), ("vac", r"백신|혈액"), ("bsi", r"시밀러"), ("onc", r"항암|암"), ("obe", r"비만|당뇨"), ("tool", r"원료|시약|장비"), ("kor", r"의약품|톡신")),
    what="**제약·바이오** 신약 허가·임상 결과, 기술수출·인수합병, 위탁생산 수주, 약값·관세 정책, 분기 실적", skip="증권사 목표가·주가 등락·학회 참가 알림은 빼십시오. 임상은 상·환자 수·주요 결과를 적으십시오.", weak_word="용도 미상 계약")

BIO = Industry(
    key="bio", topic=TOPIC, bands=BANDS, page="ind_bio.html", hint="삼성바이오로직스, 비만, 키트루다",
    lead="비만약이 세계 제약사의 순위를 바꾸고, 큰 특허가 끝나기 전에 회사를 사들이는 거래가 이어집니다. 우리 회사들은 위탁생산·바이오시밀러·기술료 세 갈래로 돈을 법니다.",
    market=("2026년 10월까지 바이오의약품 수출은 63억 2,000만 달러로 18.5% 늘었습니다(한국보건산업진흥원).", "https://m.dailypharm.com/user/news/345566"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|출시|기술료|로열티|revenue|sales|net (?:income|profit)|operating (?:income|profit|loss)|launch|売上|营收|營收",
          "order": r"허가를? ?(?:받|획득|승인)|품목허가|승인|수주|계약|체결|인수|확정|시행|approv|clear(?:ed|ance)|acquir|agree|sign|contract|licens|協議|承認|获批",
          "test": r"임상|심사|신청|재신청|제출|환자 (?:투여|모집)|탑라인|가처분|phase|trial|submit|application|PDUFA|review|topline|injunction|試験|临床"},
    labels={"sales": "판매·실적", "order": "허가·계약", "test": "임상·심사", "plan": "계획", "": "근거 없음"},
    steps="sales=팔리거나 기술료를 받거나 분기 실적으로 나왔다, order=허가를 받았거나 수주·기술수출·인수 계약을 맺었다, test=임상·허가 심사 중(결과 발표 포함), plan=계획·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 보도로 확인했고, 허가 심사 목표일은 미뤄지거나 앞당겨질 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("허가·정책 일정", "2027년 상반기 허가·정책 일정", "약·일정", "날짜"),
    exports=EXPORTS, export_note="위탁생산 물량은 고객 요청에 따라 달마다 크게 흔들립니다. 해외 공장에서 만든 몫은 들어 있지 않습니다.", fact="무슨 약이 팔리고, 어디까지 허가됐고, 누가 돈을 버나")
