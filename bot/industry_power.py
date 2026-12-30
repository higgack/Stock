"""☢️ 원전·SMR·ESS·전력기기 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

데이터센터에 들어가는 전기는 AI 5단 1층에도 있다. 여기는 그 전기를 만들고 담고 보내는 산업 전체를 본다.
근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
big|대형 원전|한 기가 1GW 넘는 원전. 우리 APR1400과 미국 AP1000이 겨룬다.|의향서·설계계약과 짓는 본계약은 다르다. 본계약이 해마다 밀리는지 볼 것.|
smr|SMR(소형 원전)|공장에서 만들어 옮기는 작은 원전.|규제기관 허가 → 첫 콘크리트 → 가동 순서. 아직 매출이 거의 없는 회사가 많다.|
npe|원전 기기·건설|원자로 용기, 증기발생기, 건설.|주문을 받고 3~5년에 걸쳐 매출이 된다. 어느 SMR 회사의 물건을 만드는지 볼 것.|
svc|설계·정비|원전 설계와 멈춰 세우고 하는 정비.|수명을 늘리는 원전의 재가동이 늦으면 정비 매출도 밀린다.|
fue|우라늄·농축|원전 연료의 광산, 변환, 농축.|현물보다 장기계약 값이 중요하다. 러시아 농축을 대신할 곳이 부족하다.|
gen|원전 운영|원전을 돌려 전기를 파는 회사.|빅테크와 맺은 장기 전기 계약의 값과 기간을 볼 것.|
gas|가스터빈·보일러|가스로 전기를 만드는 터빈과 남은 열을 쓰는 보일러(HRSG).|터빈 자리가 2030년 넘어까지 찼다. 예약과 확정 주문을 가를 것.|
ren|태양광·풍력|해와 바람으로 만드는 전기.|미국 보조금이 줄고 관세가 는다. ESS와 묶여 팔리는지 볼 것.|
ess|ESS 배터리·시스템|전기를 담아 두는 큰 배터리와 그 조립.|미국은 중국산에 관세와 부품 규정을 걸었다. 미국 공장에서 만드는지, 이익이 보조금 때문인지 볼 것.|
mat|배터리 소재(LFP)|싸고 오래가는 LFP 배터리의 양극재.|중국이 거의 다 만든다. 국산이 양산에 들어가 값을 맞추는지 볼 것.|
trf|변압기·차단기|발전소 전기의 전압을 바꾸고 끊는 기기.|초고압은 납기가 3~5년이다. 미국 공장 증설과 관세, 중국·유럽 증설을 볼 것.|
cab|전선·해저케이블|땅과 바다로 전기를 보내는 줄.|구리값은 고객에게 넘긴다. 해저케이블은 까는 배까지 있어야 한다.|
dis|배전·전력변환|건물과 공장 안의 전기 상자, 직류·교류를 바꾸는 장치.|데이터센터 비중과 직류 배전 전환을 볼 것.|
pol|전력 계획·규제|나라가 정하는 발전소 계획과 전기요금, 관세.|권고와 확정을 가를 것. 계획에 들어가야 부지와 주문이 이어진다.|
""")
BANDS = (("원전", "big smr npe svc fue gen"), ("가스와 재생에너지", "gas ren"), ("담는 곳", "ess mat"), ("보내는 곳", "trf cab dis"), ("판이 바뀌는 곳", "pol"))

COS = _cos("""
034020.KS|두산에너빌리티|Doosan Enerbility|npe smr gas big|원전 주기기·가스터빈
015760.KS|한국전력|KEPCO|big gen pol|한수원 모회사
000720.KS|현대건설|Hyundai E&C;Hyundai Engineering & Construction|npe smr big|미국·불가리아 원전 시공
047040.KS|대우건설|Daewoo E&C|npe big|체코 원전 시공
375500.KS|DL이앤씨|DL E&C|npe smr|엑스에너지 협력
028260.KS|삼성물산|Samsung C&T|npe smr|SMR·태양광
052690.KS|한전기술|KEPCO E&C|svc big|원전 설계
051600.KS|한전KPS|KEPCO KPS|svc|원전 정비
083650.KQ|비에이치아이|BHI|gas npe|배열회수보일러
032820.KQ|우리기술|Woori Technology|npe|원전 제어
105840.KS|우진|Woojin|npe|원전 계측기
119850.KQ|지엔씨에너지|GnC Energy|dis|비상발전기
457550.KQ|우진엔텍|Woojin Entec|svc|원전 정비
100840.KS|SNT에너지|SNT Energy|gas npe|열교환기·HRSG
094820.KQ|일진파워|Iljin Power|svc npe|발전 정비
298040.KS|효성중공업|Hyosung Heavy|trf ess|초고압 변압기
267260.KS|HD현대일렉트릭|HD Hyundai Electric|trf dis|초고압 변압기
010120.KS|LS ELECTRIC|LS일렉트릭;엘에스일렉트릭|dis trf ess|배전·변압기
062040.KS|산일전기|Sanil Electric|trf|배전 변압기
103590.KS|일진전기|Iljin Electric|trf cab|변압기·전선
033100.KQ|제룡전기|Cheryong|trf|배전 변압기
006260.KS|LS|LS Corp;LS전선|cab|LS전선 모회사
001440.KS|대한전선|Taihan|cab|초고압·해저케이블
000500.KS|가온전선|Gaon Cable|cab|배전 전선
373220.KS|LG에너지솔루션|LG Energy Solution|ess|미국 ESS 공장
006400.KS|삼성SDI|Samsung SDI|ess|삼성 배터리 박스
096770.KS|SK이노베이션|SK Innovation;SK온;SK On|ess|SK온 모회사
178320.KQ|서진시스템|Seojin System|ess|ESS 틀·조립
066970.KS|엘앤에프|L&F|mat|LFP 양극재
003670.KS|포스코퓨처엠|POSCO Future M|mat|양극재·음극재
009830.KS|한화솔루션|Hanwha Solutions;Qcells|ren|미국 태양광
112610.KS|씨에스윈드|CS Wind|ren|풍력 타워
322000.KS|HD현대에너지솔루션|HD Hyundai Energy Solutions|ren|태양광
SMR|뉴스케일|NuScale|smr|미국 첫 SMR 설계 승인
OKLO|오클로|Oklo|smr|소형 고속로
BWXT|BWX테크놀로지스|BWX Technologies|npe smr|해군 원자로·SMR 부품
CCJ|카메코|Cameco|fue big|우라늄·웨스팅하우스 지분
LEU|센트러스|Centrus|fue|농축우라늄
UEC|우라늄에너지|Uranium Energy|fue|미국 우라늄
CEG|콘스텔레이션|Constellation|gen|미국 최대 원전 운영
VST|비스트라|Vistra|gen|원전·가스 발전
TLN|탈렌|Talen|gen|아마존에 전기 공급
GEV|GE버노바|GE Vernova|gas trf smr|가스터빈·변압기·SMR
ETN|이튼|Eaton|dis trf|배전
HUBB|허벨|Hubbell|dis|배전 부품
POWL|파월|Powell|dis|배전반
FLNC|플루언스|Fluence|ess|ESS 시스템
TSLA|테슬라|Tesla|ess|메가팩
EOSE|에오스|Eos|ess|아연 배터리
BE|블룸에너지|Bloom Energy|gas|연료전지
FSLR|퍼스트솔라|First Solar|ren|미국 태양광
ENR.DE|지멘스에너지|Siemens Energy|gas trf|가스터빈·송전
IBE.MC|이베르드롤라|Iberdrola|ren dis|스페인, 풍력·송배전
ENEL.MI|에넬|Enel|ren dis|이탈리아 최대 전력
RWE.DE|RWE|RWE|ren gas|독일, 해상풍력·가스 발전
ORSTED.CO|오스테드|Orsted;Ørsted|ren|덴마크, 해상풍력 1위
NG.L|내셔널그리드|National Grid|dis|영국 송전망
SU.PA|슈나이더|Schneider Electric|dis|배전
PRY.MI|프리즈미안|Prysmian|cab|전선 1위
NEX.PA|넥상스|Nexans|cab|해저케이블
RR.L|롤스로이스|Rolls-Royce|smr|영국 SMR
6501.T|히타치|Hitachi;日立|trf smr|히타치에너지
7011.T|미쓰비시중공업|Mitsubishi Heavy;三菱重工|gas npe|가스터빈·원전
6503.T|미쓰비시전기|Mitsubishi Electric;三菱電機|trf dis|송배전
300750.SZ|CATL|CATL;宁德时代|ess mat|배터리 1위
300274.SZ|선그로우|Sungrow;阳光电源|ess ren|ESS·인버터
600406.SS|국전남서|NARI;国电南瑞|dis|중국 전력망
601985.SS|중국핵전|CNNP;中国核电|gen big|중국 원전 운영
1519.TW|포춘일렉트릭|Fortune Electric;華城|trf|대만 변압기
1513.TW|중흥전기|Chung-Hsin Electric;中興電|dis trf|대만 송배전
006910.KQ|보성파워텍|Bosung Power|dis|송전 철탑
017510.KQ|세명전기|Semyung Electric|dis|송전선 연결 금구
199820.KQ|제일일렉트릭|Cheil Electric|dis|누전·아크 차단 부품
060370.KQ|LS마린솔루션|LS Marine Solution|cab|해저케이블 설치
107640.KQ|한중엔시에스|Hanjung NCS|ess|ESS 수냉 부품
416180.KQ|신성에스티|Shinsung ST|ess|ESS 부스바·모듈 부품
018000.KQ|유니슨|Unison|ren|풍력터빈
100130.KQ|동국S&C|Dongkuk S&C|ren|풍력 타워
100090.KS|SK오션플랜트|SK Oceanplant|ren|해상풍력 하부구조물
VWS.CO|베스타스|Vestas|ren|풍력터빈
126720.KS|수산인더스트리|Soosan Industries|svc|발전소 정비·계측제어
046120.KQ|오르비텍|Orbitech|svc|원전 방사선관리·검사
NXE|넥스젠|NexGen Energy|fue|캐나다 우라늄 광산(개발 중)
DNN|데니슨|Denison Mines|fue|캐나다 우라늄 광산(개발 중)
KAP.L|카자톰프롬|Kazatomprom|fue|세계 최대 우라늄 생산
DUK|듀크에너지|Duke Energy|gen|미국 원전·전력
SO|서던컴퍼니|Southern Company|gen|미국 원전(보글)·전력
301358.SZ|후난위넝|Hunan Yuneng;湖南裕能|mat|LFP 양극재
""")

CLAIMS = _claims("""
034020.KS|npe|테라파워·발전사|sales|2026-10|3분기 영업이익이 2,612억원으로 1년 전보다 약 90% 늘었다. 원전 기기와 가스터빈 비중이 커졌다.|https://zdnet.co.kr/view/?no=20261029162701
034020.KS|gas|오만·베트남·한국|order|2026-10|9월까지 약 10조원을 새로 수주했다. 가스발전소와 SMR 기자재가 함께 들어왔다.|https://www.ddaily.co.kr/page/view/2026102917240874959
034020.KS|smr|뉴스케일|order|2026-11|뉴스케일의 원자로 윗부분을 만들기로 계약했다.|https://www.stocktitan.net/news/SMR/nu-scale-power-reports-third-quarter-2026-83mor1moqzk6.html
SMR|smr|전력회사|plan|2026-11|3분기 매출이 28만 1,000달러뿐이다. 쌓아 둔 현금·투자 약 19억 달러로 버티며 첫 주문을 기다린다.|https://www.stocktitan.net/sec-filings/SMR/8-k-nuscale-power-corp-reports-material-event-7aa7021008f9.html
000720.KS|big|불가리아|test|2026-12|불가리아 원전 두 기의 추가 설계계약을 맺었다. 짓는 본계약은 아직이다.|https://www.kmecnews.co.kr/news/articleView.html?idxno=53249
000720.KS|smr|홀텍(미국)|plan|2026-12|올해 따겠다던 해외 원전 4조 3,000억원은 내년으로 넘어갔다.|https://www.huffingtonpost.kr/article/263074
051600.KS|svc|한수원|sales|2026-11|3분기 영업이익이 117억원으로 75.4% 줄었다. 수명을 늘리려는 원전의 재가동이 늦어 정비가 밀렸다.|https://www.1conomynews.co.kr/news/articleView.html?idxno=51233
052690.KS|svc|한수원|sales|2026-11|3분기 매출은 22% 늘어난 1,446억원, 영업이익은 32% 줄어든 108억원이다.|https://www.newfilenews.com/news/articleView.html?idxno=55334
083650.KQ|gas|발전사|sales|2026-11|3분기 영업이익이 403억원으로 119.7% 늘었다.|https://www.hankyung.com/article/2026111351136
015760.KS|pol|정부|plan|2026-12|원전 공론화위원회가 2040년 원전 비중을 30~50%로 권고했다. 몇 기를 더 지을지는 정하지 않고 정부에 넘겼다.|https://news.jkn.co.kr/post/1172833
CCJ|fue|전력회사|sales|2026-11|11월 말 우라늄 장기계약 값이 파운드당 98.5달러로 역대 가장 높다. 현물은 89.78달러다.|https://www.cameco.com/invest/markets/uranium-price-sensitivity
CCJ|big|미국 전력회사|plan|2026-08|지분을 가진 웨스팅하우스가 미국에 AP1000을 최대 열 기 지으려 한다. 미국 정부가 175억 달러 대출을 조건부로 약속했다.|https://www.ans.org/news/2026-08-05/article-8272/westinghouse-updates-ap1000-potential-ipo-amentum-partnership/
BWXT|npe|미 해군·발전사|sales|2026-11|3분기 매출이 약 9억 5,300만 달러로 10%쯤 늘었다. 민간 원전 쪽은 25% 늘었다.|https://www.nasdaq.com/press-release/bwx-technologies-reports-third-quarter-2026-results-2026-11-02
GEV|gas|전력회사·데이터센터|order|2026-10|가스터빈 주문과 예약이 122GW까지 쌓였다. 예약 13GW가 확정 주문으로 바뀌었다.|https://www.gevernova.com/news/ge-vernova-reports-strong-third-quarter-2026-financial-performance
ENR.DE|gas|전력회사|sales|2026-11|2026 회계연도 매출 442억 유로(+15.5%), 남은 일감 1,640억 유로로 둘 다 사상 최대다.|https://www.tecshx.com/news/siemens-energy-fiscal-2026-results-164-billion-backlog-gas-services-orders
373220.KS|ess|미국 전력·데이터센터|sales|2026-11|3분기 ESS 출하가 전 분기보다 60% 넘게 늘어 매출의 30% 초반이 됐다. 남은 일감은 약 160GWh다.|https://www.newsway.co.kr/news/view?ud=2026110316103067567
006400.KS|ess|한국 정부 입찰|order|2026-11|세 번째 정부 ESS 입찰에서 물량의 63%를 따냈다. 나머지 37%는 SK온이 가져갔다.|https://www.etoday.co.kr/news/view/2653866
096770.KS|ess|북미 고객|sales|2026-11|SK온은 3분기에 영업손실 805억원을 냈다. ESS는 아직 주문을 받는 단계다.|https://www.newsway.co.kr/news/view?ud=2026110316103067567
066970.KS|mat|삼성SDI|order|2026-09|LFP 양극재 양산을 3분기 말 시작하고 내년 상반기에 생산능력을 두 배로 늘린다.|https://zdnet.co.kr/view/?no=20260918092118
FLNC|ess|전력회사|order|2026-11|남은 일감이 89억 달러로 사상 최대인데 한 해 매출은 23억 달러로 제자리다. 공급이 밀려 적자가 커졌다.|https://ir.fluenceenergy.com/news-releases/news-release-details/fluence-energy-inc-reports-2026-financial-results
TSLA|ess|전력회사|sales|2026-10|3분기에 ESS 13.7GWh를 설치했다. 1년 전 12.5GWh보다 늘었지만 시장 기대에는 못 미쳤다.|https://tech-insider.org/tesla-q3-2026-earnings-486532-evs-13-7-gwh-storage/
267260.KS|trf|미국 전력회사|sales|2026-10|3분기 매출 1조 1,799억원(+18.5%), 영업이익 2,845억원(+15.1%)이다. 새 수주는 19.1% 줄었다.|https://www.ftoday.co.kr/news/articleView.html?idxno=368275
298040.KS|trf|미국·유럽 전력회사|sales|2026-10|3분기 영업이익이 2,435억원으로 10.8% 늘었지만 시장 기대에 못 미쳤다. 새 수주는 3조 2,331억원으로 122% 늘었다.|https://www.g-enews.com/article/Industry/2026/10/202610301725557456139bf6e4b2_1
010120.KS|dis|데이터센터·전력회사|sales|2026-10|3분기 매출 1조 8,778억원(+54.4%), 영업이익 2,335억원(+131.7%)이다.|https://www.mediapen.com/news/view/1132273
""")

EXPORTS = _prices("""
trf|보내는 기기|초고압 변압기(10MVA 초과)|8504230000|trf
mid|보내는 기기|중형 변압기|850422|trf
brk|보내는 기기|고압 차단기|853529|trf
pan|보내는 기기|고압 배전반|853720|dis
cab|보내는 기기|고압 전선·케이블|854460|cab
ess|담는 기기|ESS용 배터리|8507603000|ess
rea|만드는 기기|원자로·부품|8401100000 8401400000|npe
sol|만드는 기기|태양광 모듈|8541430000|ren
tpt|보내는 기기|변압기 부품|850490|trf
con|보내는 기기|전력변환장치|850440|dis
ins|보내는 기기|애자|8546|trf
gtb|만드는 기기|대형 가스터빈|841182|gas
stb|만드는 기기|증기터빈|840681 840682|gas
gen|만드는 기기|대형 발전기|850164|gas
twr|만드는 기기|풍력 타워 등 철탑|730820|ren
ura|수입|농축우라늄 수입|<8401300000 <284420|fue
""")

PLANTS = (
    Plant("한국", "12차 전력수급기본계획 확정(새 원전 몇 기인지)", "034020.KS", "2월", "정부안 1월", "1월 초·중순 정부안, 2월 초 발표 계획"),
    Plant("한국", "한빛 1·2호기 계속운전 심의", "051600.KS", "상반기", "예정", "정비 매출이 돌아오는 조건"),
    Plant("미국", "수입 배터리 관세 조사(232조)와 과잉생산 관세 공청회", "373220.KS", "1월", "조사 중", "한국·중국·일본이 모두 대상입니다"),
    Plant("미국", "팰리세이즈 SMR 부분 계약", "000720.KS", "2027년", "증권사 예상", "2026년에서 밀렸습니다"),
    Plant("한국", "SMR 안전 기준안 마련", "", "연말", "예정", "국산 SMR은 2026년 2월 설계 심사를 신청했습니다"),
)

_W = r"원전|원자력|원자로|SMR|우라늄|발전|전력|변압기|차단기|배전|송전|전선|케이블|ESS|에너지\s*저장|배터리|양극재|LFP|터빈|태양광|풍력|nuclear|reactor|uranium|enrich|power|grid|transformer|switchgear|cable|energy storage|battery|turbine|solar|wind|electric|原子力|核电|储能|電力|变压器|變壓器"
TOPIC = Topic(
    key="ind_power", emoji="☢️", title="원전·SMR·ESS·전력기기", short="원전·전력", unit="분야", db="industry/power.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="원전·전력",
    core=re.compile(_W + r"|한수원|한전|전기본|계속운전|HRSG|보일러|GWh|\bMW\b|\bGW\b|\bHVDC\b|AP1000|APR1400|megawatt|gigawatt", re.I),
    strong=re.compile(r"원전|원자력|원자로|\bSMR\b|한국수력원자력|한수원|변압기|차단기|\bESS\b|에너지\s*저장|가스터빈|복합\s*(?:화력|발전)|해저\s*케이블|초고압|\bHVDC\b|\bHRSG\b", re.I),
    weak=re.compile(r"(?!)"), kinds=(("smr", r"SMR|소형\s*모듈"), ("svc", r"정비|설계용역|종합설계"), ("npe", r"원전|원자력|원자로"), ("gas", r"가스터빈|HRSG|복합|보일러"), ("ess", r"ESS|에너지\s*저장|배터리"), ("mat", r"양극재|LFP"), ("cab", r"케이블|전선|HVDC"), ("trf", r"변압기|차단기|초고압"), ("dis", r"배전|수배전|비상\s*발전"), ("ren", r"태양광|풍력|모듈")),
    what="**원전·SMR·ESS·전력기기** 원전 허가·본계약·재가동, SMR 규제 심사, 변압기·전선·가스터빈·ESS 수주, 전력 계획·관세, 분기 실적", skip="증권사 목표가·주가 등락은 빼십시오. 의향서·설계계약과 본계약, 예약과 확정 주문을 가르고, 수주는 상대·금액·납기를 적으십시오.", weak_word="용도 미상 계약")

POWER = Industry(
    key="power", topic=TOPIC, bands=BANDS, page="ind_power.html", hint="두산에너빌리티, ESS, 변압기",
    lead="전기가 모자라 가스터빈과 변압기는 몇 년 치 주문이 찼습니다. 원전은 계획이 커졌지만 짓는 계약은 자꾸 밀리고, 지금 매출이 느는 곳은 ESS입니다.",
    market=("세계 전력망용 배터리 설치는 2026년 368GWh로 34% 늘고, 중국이 아닌 곳은 93GWh에서 178GWh로 거의 두 배가 됩니다(벤치마크, 2026년 12월).", "https://www.ess-news.com/2026/12/18/chinas-share-of-global-bess-falls-below-50-as-ex-china-demand-doubles-reports-benchmark/"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|납품|출하|가동|설치|값이|가격|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|EBIT|deliver|deploy|price|売上|営業利益|营收|營收",
          "order": r"수주|계약|체결|확정|낙찰|선정|확보|양산|잔고|일감|order|booking|backlog|contract|award|sign|reserv|受注|订单|訂單",
          "test": r"설계|협상|입찰|심사|인허가|허가|시험|시운전|의향|협약|licen[sc]|permit|review|application|negotiat|\bMOU\b|\bLOI\b|test"},
    labels={"sales": "납품·실적", "order": "수주·확정", "test": "설계·심사", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=납품·설치했거나 분기 실적으로 나왔다, order=본계약·공급계약을 맺었거나 낙찰됐다, test=설계계약·인허가 심사·협상 단계, plan=계획·정책·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("정책·일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="ESS용 배터리는 자동차 화면에도 나옵니다. 우라늄 수입은 배가 들어오는 달에 몰려 잡히고, 위 한 줄 요약에서는 뺐습니다. 원자로 부품은 몇 건이 한 달을 좌우합니다.", fact="원전 계획이 본계약이 되나, 변압기·가스터빈 주문이 이어지나, ESS가 중국을 이기나")
