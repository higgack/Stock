"""🩺 의료기기 — 분야·상장사·첫 근거·수출 품목(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
las|미용 장비(레이저·초음파·고주파)|피부를 당기고 태워 탄력을 만드는 병원 장비. 우리 회사들이 가장 잘하는 분야.|장비를 한 번 팔고 끝나는지, 쓸 때마다 사는 소모품(팁·카트리지) 매출이 붙는지 볼 것.|
inj|톡신·필러·스킨부스터|주름을 펴고 피부를 채우는 주사.|나라별 허가와 가격 경쟁. 비만약으로 살이 빠진 뒤 처진 피부 수요가 새로 생겼다.|
den|치과(임플란트·교정)|임플란트, 투명 교정기, 치과 엑스선·3D 프린터.|중국의 대량 구매 입찰(VBP)이 값을 크게 깎는다. 입찰 앞뒤로 유통 재고가 출렁인다.|
img|영상진단|CT·MRI·초음파·엑스선 장비와 그 안의 센서(디텍터).|병원 투자 예산을 탄다. 주문이 매출보다 먼저 움직인다.|
sur|수술로봇|의사가 조종하는 수술 로봇과 관절 기구.|깔린 대수보다 수술 건수. 한 번 쓸 때마다 소모품이 팔린다.|
car|심장·혈관|부정맥 시술, 인공 판막, 스텐트.|펄스장 절제(PFA)로 시술 방식이 바뀌며 점유율이 크게 움직인다.|
ort|정형외과·척추|인공관절, 나사, 뼈 이식재.|미뤘던 수술이 돌아오는지, 병원이 값을 깎는지.|
ivd|체외진단|피·침으로 병을 찾는 시약과 장비.|장비를 깔면 시약이 따라 팔린다. 유행병 매출이 빠진 뒤 본업이 크는지 볼 것.|
glu|혈당·당뇨 기기|몸에 붙여 혈당을 재는 센서와 인슐린 펌프.|비만·당뇨약이 늘면 손님이 줄지, 인슐린을 안 쓰는 환자까지 넓어질지.|
mon|환자감시·체성분|입원 환자를 무선으로 지켜보는 장치, 체성분 측정기.|병상에 깔린 수와 병상당 요금.|
ai|의료 AI|엑스선·유방 촬영·심전도를 읽는 소프트웨어.|건강보험이 돈을 내 주는지, 병원이 계속 구독하는지가 매출을 정한다.|
eye|안과·렌즈|콘택트렌즈, 안과 검사 장비, 백내장 렌즈.|주문자 생산(ODM) 고객이 누구인지, 공장이 얼마나 도는지.|
pol|규제·관세·입찰|미국 관세 조사, 중국 대량 구매, 나라별 허가·보험 수가.|시행 날짜와 예외 품목을 볼 것.|
""")
BANDS = (("미용·치과", "las inj den"), ("병원 장비", "img sur car ort"), ("진단·관리", "ivd glu mon ai eye"), ("판이 바뀌는 곳", "pol"))

COS = _cos("""
214150.KQ|클래시스|Classys|las|슈링크·볼뉴머
336570.KQ|원텍|Wontech|las|올리지오·레이저
149980.KQ|하이로닉|Hironic|las|집속 초음파
199550.KQ|레이저옵텍|Laseroptek|las|피부 레이저
450950.KQ|아스테라시스|Asterasys|las|고주파·초음파
214450.KQ|파마리서치|PharmaResearch|inj|리쥬란
145020.KQ|휴젤|Hugel|inj|보툴리눔 톡신·필러
086900.KQ|메디톡스|Medytox|inj|보툴리눔 톡신·필러
200670.KQ|휴메딕스|Humedix|inj|필러·관절 주사
290650.KQ|엘앤씨바이오|L&C Bio|inj ort|피부 이식재
145720.KS|덴티움|Dentium|den|임플란트, 중국 비중 큼
039840.KQ|디오|DIO|den|디지털 임플란트
261200.KQ|덴티스|Dentis|den|임플란트·수술등
228670.KQ|레이|Ray|den img|치과 영상·3D 프린터
318060.KQ|그래피|Graphy|den|형상기억 투명 교정 소재
043150.KQ|바텍|Vatech|den img|치과 CT
228850.KQ|레이언스|Rayence|img|엑스선 디텍터
100120.KQ|뷰웍스|Vieworks|img|엑스선 디텍터·산업 카메라
214680.KQ|디알텍|DRTECH|img|엑스선 디텍터
122310.KQ|제노레이|Genoray|img den|수술용 엑스선
328130.KQ|루닛|Lunit|ai|암 영상 AI, 볼파라 인수
338220.KQ|뷰노|VUNO|ai|심정지 예측 AI
315640.KQ|딥노이드|Deepnoid|ai|영상 판독 AI
322510.KQ|제이엘케이|JLK|ai|뇌졸중 AI
384470.KQ|코어라인소프트|Coreline|ai|폐 CT AI
096530.KQ|씨젠|Seegene|ivd|분자진단 시약
137310.KS|에스디바이오센서|SD Biosensor;SD바이오센서|ivd glu|현장진단
206640.KQ|바디텍메드|Boditech|ivd|현장진단
099190.KQ|아이센스|i-SENS;아이센스|glu ivd|연속혈당측정기 케어센스 에어
041830.KQ|인바디|InBody|mon|체성분 측정
458870.KQ|씨어스|Seers;씨어스테크놀로지|mon ai|입원 환자 감시 씽크
041920.KQ|메디아나|Mediana|mon|환자감시장치
060280.KQ|큐렉소|Curexo|sur ort|인공관절 수술로봇
098460.KQ|고영|Koh Young;고영테크놀로지|sur|뇌수술 로봇(본업은 검사장비)
491000.KQ|리브스메드|LivsMed|sur|다관절 복강경 기구
226400.KQ|오스테오닉|Osteonic|ort|두개골·외상 나사
119610.KQ|인터로조|Interojo|eye|콘택트렌즈
065510.KQ|휴비츠|Huvitz|eye|안경점·안과 검사기
ISRG|인튜이티브 서지컬|Intuitive|sur|다빈치
MDT|메드트로닉|Medtronic|car sur|심장 절제·수술로봇 휴고
BSX|보스턴사이언티픽|Boston Scientific|car|부정맥 시술 파라펄스
EW|에드워즈|Edwards|car|인공 판막
ABT|애보트|Abbott|car glu ivd|혈당 센서·진단
SYK|스트라이커|Stryker|ort sur|인공관절 로봇 마코
ZBH|짐머바이오메트|Zimmer Biomet|ort|인공관절
GMED|글로버스메디컬|Globus Medical|ort|척추
GEHC|GE헬스케어|GE HealthCare|img|영상진단
DXCM|덱스컴|Dexcom;DexCom|glu|연속혈당측정기
PODD|인슐렛|Insulet|glu|붙이는 인슐린 펌프
TNDM|탠덤|Tandem|glu|인슐린 펌프
ALGN|얼라인|Align|den|투명 교정 인비절라인
NVST|엔비스타|Envista|den|치과 장비·임플란트
XRAY|덴츠플라이시로나|Dentsply|den|치과 장비
RMD|레즈메드|ResMed|mon|수면무호흡 양압기
BDX|벡톤디킨슨|Becton Dickinson|ivd|주사기·의료 소모품
TEM|템퍼스|Tempus|ai|암 유전자 데이터·AI
INMD|인모드|InMode|las|고주파 미용 장비
ALC|알콘|Alcon|eye|안과 수술·렌즈
COO|쿠퍼|CooperCompanies;CooperVision|eye|콘택트렌즈
SHL.DE|지멘스헬시니어스|Siemens Healthineers|img ivd|영상진단·진단
PHG|필립스|Philips|img mon|영상진단·환자감시
STMN.SW|스트라우만|Straumann|den|임플란트 1위
SN.L|스미스앤드네퓨|Smith & Nephew;Smith+Nephew|ort|영국, 정형외과·상처 치료
EL.PA|에실로룩소티카|EssilorLuxottica|eye|프랑스, 안경·렌즈 1위
7733.T|올림푸스|Olympus;オリンパス|sur|내시경
4543.T|테루모|Terumo;テルモ|car|카테터
6869.T|시스멕스|Sysmex;シスメックス|ivd|혈액 검사
7741.T|호야|HOYA|eye|렌즈·내시경
300760.SZ|민드레이|Mindray;迈瑞|mon ivd img pol|중국 최대 의료기기
688271.SS|유나이티드이미징|United Imaging;联影|img|중국 영상진단
7751.T|캐논|Canon;キヤノン|img|CT·MRI
4901.T|후지필름|Fujifilm;富士フイルム|img|MRI·내시경
216080.KQ|제테마|Jetema|inj|톡신·필러
042520.KQ|한스바이오메드|Hans Biomed|inj|스킨부스터 셀르디엠
099430.KQ|바이오플러스|BioPlus|inj|히알루론산 필러
BLCO|바슈롬|Bausch + Lomb;Bausch|eye|콘택트렌즈·안약
""")

CLAIMS = _claims("""
214150.KQ|las|해외 병원|sales|2026-12|3분기까지 매출이 2,757억원이다. 미용 의료기기 수출이 계속 늘었다.|https://www.newsis.com/view/NISX20261224_0003922967
336570.KQ|las|해외 병원|sales|2026-12|3분기까지 매출이 1,240억원이다.|https://www.newsis.com/view/NISX20261224_0003922967
214450.KQ|inj|해외 고객|sales|2026-11|3분기 매출 1,715억원(+26.7%), 영업이익 626억원. 리쥬란과 화장품 수출이 함께 늘었다.|https://dailypharm.com/user/news/344631
145020.KQ|inj|미국·중국|sales|2026-11|1~9월 매출이 3,521억원으로 15% 늘었다.|https://www.morningstar.com/news/pr-newswire/20261104cn88538/hugel-reports-q1-q3-net-sales-of-krw3521-billion-up-15-year-on-year
145720.KS|den|중국·러시아 등|sales|2026-11|3분기 매출 782억 7,900만원(+0.1%), 영업이익 159억 1,400만원(+27.6%). 다만 순손실 79억 5,800만원으로 적자가 됐다.|https://kormedi.com/2902821/
318060.KQ|den|레이|order|2026-08|자기보다 몸집이 큰 치과 영상 회사 레이의 지분 26.14%를 약 491억원에 사기로 했다.|https://www.mt.co.kr/article/2026081317170635370
228850.KQ|img|디텍터 고객|sales|2026-11|3분기 매출 358억 6,200만원(+22.2%), 영업이익 35억 1,400만원(+246.3%). 순손익은 적자다.|https://kormedi.com/2903502/
328130.KQ|ai|해외 병원|sales|2026-11|3분기 매출 222억원(+13%). 영업손실은 1년 전보다 절반으로 줄었다. 매출의 약 95%가 해외다.|https://dailypharm.com/user/news/344509
096530.KQ|ivd|유럽 검사실|sales|2026-11|3분기 매출 1,231억원, 영업이익 116억원(+21%)이다.|https://biz.sbs.co.kr/amp/article/20000344840
458870.KQ|mon|국내 병원|sales|2026-11|서버를 구하지 못해 입원 환자 감시 장치 공급이 밀리면서 3분기에 적자로 돌아섰다. 3분기까지 영업이익은 249억원이다.|https://biz.sbs.co.kr/amp/article/20000344659
060280.KQ|sur|퍼메디카(이탈리아)|order|2026-05|이탈리아 정형외과 회사 퍼메디카와 인공관절 수술로봇 공급 계약을 맺었다. 미국 FDA 허가와 유럽 인증도 받았다.|https://v.daum.net/v/20260513083319374
491000.KQ|sur|국내 병원|test|2026-10|수술로봇 스타크의 국내 허가를 연내에 받는 것이 목표다.|https://m.dailypharm.com/user/news/343517
226400.KQ|ort|해외 병원|sales|2026-11|3분기까지 매출이 398억원이다. 분기 수출이 국내 판매를 앞질렀다.|https://dailypharm.com/user/news/344633
ISRG|sur|병원|sales|2026-10|3분기 매출 약 30억 5,000만 달러로 22% 늘었다. 다빈치 수술 건수가 14% 늘었다.|https://www.morningstar.com/news/globe-newswire/9849716/intuitive-announces-third-quarter-earnings
MDT|car|병원|sales|2026-11|8~10월 매출이 약 93억 6,000만 달러(+4.5%)다. 부정맥 절제 사업이 58% 늘어 점유율을 빼앗고 있다.|https://www.medicaldevice-network.com/news/medtronic-reports-4-yoy-profit-rise-in-q2-yet-maintains-prior-fy27-outlook/
BSX|car|병원|sales|2026-10|3분기 매출 51억 3,800만 달러로 1.5% 느는 데 그쳤다. 4분기 매출은 1~3% 줄 것으로 봤다.|https://investingnews.com/boston-scientific-announces-results-for-third-quarter-2026/
EW|car|병원|sales|2026-11|3분기 매출이 17억 2,000만 달러로 10.5% 늘었고 한 해 전망을 올렸다.|https://www.medicaldevice-network.com/newsletters/edwards-lifesciences-raises-2026-outlook-after-q3-exceeds-growth-expectations/
SYK|ort|병원|sales|2026-10|3분기 매출이 7.7% 늘었지만 엉덩이·무릎 수술이 약해 한 해 전망을 6.5~7.0% 성장으로 낮췄다.|https://www.morningstar.com/news/globe-newswire/9856339/stryker-reports-third-quarter-2026-operating-results
GEHC|img|병원|sales|2026-10|3분기 매출이 7.2% 늘었고 수주잔고는 237억 달러다.|https://www.gehealthcare.com/en-us/about/newsroom/press-releases/ge-healthcare-reports-third-quarter-2026-financial-results
688271.SS|img|해외 병원|sales|2026-10|1~9월 매출이 19.43% 늘었고 해외 매출은 50.30% 늘었다.|https://meddeviceguide.com/press-releases/united-imaging-healthcare-reports-19-43-revenue-growth-in-q1-q3-2026-with-international-revenue-up-50-30-20261029cn84352
DXCM|glu|당뇨 환자|sales|2026-10|3분기 매출 약 13억 4,000만 달러로 11% 늘었다.|https://www.drugdeliverybusiness.com/dexcom-q3-earnings-top-forecasts-as-it-looks-ahead-to-type-2-coverage/
PODD|glu|당뇨 환자|sales|2026-11|3분기 매출 8억 4,200만 달러로 19.2% 늘었다.|https://biospace.com/press-releases/insulet-reports-third-quarter-2026-results
NVST|den|중국 유통사|sales|2026-11|3분기 매출은 3.2% 늘었지만 중국 대량 구매 입찰을 앞두고 유통사가 교정 재고를 줄였다.|https://quartr.com/events/envista-holdings-corporation-nvst-q3-2026_3sga10pi
300760.SZ|pol|중국 병원|sales|2026-10|1~9월 중국 매출이 1.28% 줄었다. 해외가 전체의 53%로 커졌다.|https://www.ad-hoc-news.de/boerse/news/nebenwerte/mindray-stock-q3-revenue-rises-4-89-as-profit-falls/70488924
""")

EXPORTS = _prices("""
las|미용|레이저 기기|9018902010|las
bty|미용|가정용·미용 기기|8543702020|las
fil|미용|보툴리눔 톡신|3002491000|inj
imp|치과|임플란트(의치 부품)|902129|den
dxr|치과|치과용 엑스선|902213|den
us|영상·진단|초음파 진단기|901812|img
xr|영상·진단|의료용 엑스선|902214|img
kit|영상·진단|진단 시약|3822|ivd
mon|병원|환자감시·검사기|901819|mon
cat|병원|주사기·카테터|901831 901832 901839|car
sut|병원|봉합사·지혈재|300610|sur
bnd|병원|반창고·상처 치료재|300510|mon
bed|병원|의료용 침대·수술대|940290|mon
mri|영상·진단|MRI|901813|img
xpt|영상·진단|엑스선 부품(디텍터 등)|902290|img
dnt|치과|치과 기기|901849|den
mas|미용|안마·물리치료기|901910|las
hea|병원|보청기|902140|mon
joi|병원|인공관절·골절 나사|902131 902110|ort
len|안과|콘택트렌즈|9001300000|eye
""")

PLANTS = (
    Plant("한국", "리브스메드 수술로봇 스타크 국내 허가", "491000.KQ", "2026년 말 목표", "확인 필요", "회사는 연내 허가를 목표로 했습니다. 결과는 아직 확인하지 못했습니다", "https://m.dailypharm.com/user/news/343517"),
    Plant("유럽", "의료기기 등록망에 인증서 올리기 마감", "", "2027년 5월 28일", "예정", "인증 기관이 옛 인증서까지 올려야 해서, 어느 제품이 인증을 잃었는지 드러납니다", "https://www.dnv.com/article/eudamed-mandatory-use-what-manufacturers-need-to-know/"),
    Plant("미국", "혈당 센서·인슐린 펌프 공공보험 입찰 결과", "DXCM", "2027년 늦여름~초가을", "예정", "낙찰 업체와 값을 발표하고 2028년 1월부터 적용합니다. 덱스콤·인슐렛 매출에 바로 닿습니다", "https://www.cms.gov/newsroom/fact-sheets/durable-medical-equipment-prosthetics-orthotics-supplies-competitive-bidding-program-updates"),
    Plant("유럽", "심장 판막·이식 기기의 옛 인증이 끝나는 날", "", "2027년 12월 31일", "규정", "이날까지 새 규정(MDR) 인증을 못 받으면 유럽에서 새로 팔 수 없습니다", "https://www.jamasoftware.com/requirements-management-guide/medical-devices/eu-mdr-compliance/"),
    Plant("미국", "의료기기 관세 조사 결론", "", None, "조사 중", "2025년 9월에 시작했고 2026년 10월 말까지 결론이 공개되지 않았습니다", "https://www.spscommerce.com/community/articles/section-232-medical-device-tariffs-the-investigation-that-never-closed"),
)

_W = r"의료기기|의료|병원|수술|임플란트|진단|환자|시술|미용|피부|치과|혈당|렌즈|로봇|medical|surg|patient|hospital|device|health|dental|implant|diagnos|glucose|insulin|clinical|cathet|procedure|医疗|醫療|手術|病院|診断"
TOPIC = Topic(
    key="ind_med", emoji="🩺", title="의료기기", short="의료기기", unit="분야", db="industry/med.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="의료기기",
    core=re.compile(_W + r"|리쥬란|톡신|필러|교정|초음파|디텍터|엑스선|판막|스텐트|심장|체성분", re.I),
    strong=re.compile(r"의료기기|수술\s*로봇|임플란트|체외진단|진단\s*(?:키트|시약)|초음파\s*진단|엑스선|디텍터|환자\s*감시|톡신|필러|콘택트렌즈|혈당", re.I),
    weak=re.compile(r"(?!)"), kinds=(("sur", r"수술\s*로봇"), ("den", r"임플란트|치과|교정"), ("ivd", r"체외진단|진단\s*(?:키트|시약)"), ("glu", r"혈당"), ("inj", r"톡신|필러|스킨부스터"), ("img", r"엑스선|디텍터|초음파\s*진단|CT|MRI"), ("mon", r"환자\s*감시"), ("eye", r"렌즈"), ("ort", r"정형|골절|인공관절"), ("las", r"레이저|고주파|미용")),
    what="**의료기기** 신제품 허가(FDA·CE·NMPA·식약처), 공급 계약, 수술·설치 건수, 대량 구매 입찰·관세·보험 수가, 분기 실적", skip="증권사 목표가·주가 등락·전시회 참가 알림은 빼십시오. 허가는 나라·등급을 적으십시오.", weak_word="용도 미상 계약")

MED = Industry(
    key="med", topic=TOPIC, bands=BANDS, page="ind_med.html", hint="클래시스, 수술로봇, 임플란트",
    lead="우리 회사들은 미용 장비·주사와 치과에서 세계 시장을 잡았습니다. 큰 병원 장비는 미국·독일 회사가 쥐고 있고, 수술로봇과 부정맥 시술에서 순위가 바뀌는 중입니다.",
    market=("2026년 1~10월 의료기기 수출은 약 52억 달러이고, 초음파와 레이저 장비가 두 자릿수로 늘었습니다(한국보건산업진흥원).", "https://m.dailypharm.com/user/news/345587"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|출시|설치|revenue|sales|net (?:income|profit)|operating (?:income|profit|loss)|launch|installed|売上|营收|營收",
          "order": r"허가를? ?(?:받|획득|승인)|승인|수주|계약|체결|인수|확정|시행|낙찰|approv|clear(?:ed|ance)|acquir|agree|sign|contract|獲批|获批|承認",
          "test": r"임상|심사|신청|재신청|제출|허가.{0,12}(?:목표|추진|예정)|(?:목표|추진|예정).{0,12}허가|파일럿|시범|trial|submit|application|review|pilot|試験|临床"},
    labels={"sales": "판매·실적", "order": "허가·계약", "test": "임상·심사", "plan": "계획", "": "근거 없음"},
    steps="sales=팔리거나 병원에 깔렸거나 분기 실적으로 나왔다, order=허가를 받았거나 공급·인수 계약을 맺었다, test=임상·허가 심사 중, plan=계획·전망",
    plants=PLANTS, plant_note="2027-01-01에 보도와 기관 발표로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("허가·정책 일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="무게(kg)로 나눈 값이라 장비 단가가 아니라 '무거운 장비와 가벼운 소모품의 비중'도 섞여 있습니다. 진단 시약은 유행병이 돌면 크게 흔들립니다.", fact="병원이 무엇을 사고, 어느 나라에서 허가가 났고, 소모품이 붙나")
