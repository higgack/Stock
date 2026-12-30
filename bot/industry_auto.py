"""🚗 자동차·전기차 — 분야·상장사·첫 근거·수출 품목·공장 변화(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
oem|완성차|차를 설계해 조립하고 파는 회사. 이익은 판매 대수보다 어떤 차를 얼마에 파느냐가 정한다.|대당 판매가와 할인(인센티브), 재고 일수를 볼 것. 관세와 환율이 분기 이익을 크게 흔든다.|
hev|하이브리드|엔진과 모터를 함께 쓰는 차. 전기차 보조금이 사라진 미국에서 빈자리를 채우고 있다.|전기차보다 이익이 좋다. 전용 변속기·모터 공급이 판매를 못 따라가는지 볼 것.|
ev|전기차|배터리와 모터만으로 달리는 차.|판매량보다 대당 손익을 볼 것. 유럽은 탄소 규제, 중국은 값 경쟁, 미국은 보조금 폐지로 방향이 다르다.|
bat|배터리|전기차 원가의 3분의 1 안팎을 차지하는 부품.|전기차용 가동률이 낮아 에너지저장장치(ESS)로 돌리고 있다. 이익에서 미국 세액공제가 얼마인지 갈라 볼 것.|
mat|배터리 소재|양극재·음극재·분리막·전해액·동박.|리튬 값이 내리면 비싸게 산 재고에서 손실이 난다. 중국산을 막는 규정이 수주를 만든다.|
pow|모터·전력부품|구동모터·인버터·감속기·전력반도체.|완성차가 직접 만들기 시작한 부품이다. 외부 공급 몫이 줄지 않는지 볼 것.|
chg|충전|충전기와 충전소 운영.|설치 대수보다 충전기 한 대가 하루에 파는 전기가 이익을 정한다.|
brk|제동·조향·현가|브레이크·운전대·서스펜션. 전선으로 움직이는 방식으로 바뀌고 있다.|전자식 제동·조향은 자율주행의 전제다. 현대차그룹 밖 수주가 느는지 볼 것.|
the|열관리|배터리와 실내 온도를 맞추는 장치. 전기차에서 대당 매출이 내연기관의 2~3배다.|전기차 판매가 줄면 투자비 부담이 먼저 온다.|
body|차체·램프·내장|차체·램프·시트·내장재.|완성차 생산량을 그대로 따라간다. 해외 공장 가동률을 볼 것.|
tire|타이어|신차용과 교체용. 이익은 교체용이 만든다.|18인치 이상 비중과 원재료(고무·카본블랙) 값, 미국 관세를 볼 것.|
adas|자율주행·센서|카메라·레이더·라이다·주행 컴퓨터와 로보택시.|시험 주행과 요금을 받는 운행은 다르다. 몇 대가, 몇 도시에서 돈을 받는지 볼 것.|
sdv|차량 소프트웨어·반도체|차를 휴대폰처럼 업데이트하게 하는 운영체제와 칩, 전장.|차값에 얹어 받는지, 구독 매출로 따로 잡히는지 볼 것.|
loc|현지 생산·관세|관세를 피해 파는 나라에서 만드는 움직임.|공장이 언제 돌기 시작하고 국내 수출이 얼마나 줄어드는지 함께 볼 것.|
""")
BANDS = (("완성차", "oem hev ev"), ("전기차 부품", "bat mat pow chg"), ("모든 차에 들어가는 부품", "brk the body tire"), ("판이 바뀌는 곳", "adas sdv loc"))

COS = _cos("""
005380.KS|현대차|Hyundai Motor;현대자동차|oem hev ev adas loc|세계 3위 그룹의 주력
000270.KS|기아|Kia|oem hev ev loc|SUV·전기차·목적기반차(PBV)
003620.KS|KG모빌리티|KG Mobility|oem hev|옛 쌍용차
012330.KS|현대모비스|Hyundai Mobis;모비스|brk pow body adas|모듈·전장·A/S 부품
011210.KS|현대위아|Hyundai Wia|pow the|엔진·구동·열관리
204320.KS|HL만도|HL Mando;만도|brk adas|제동·조향·자율주행 부품
018880.KS|한온시스템|Hanon Systems|the|열관리 세계 2위권
161390.KS|한국타이어앤테크놀로지|Hankook;한국타이어|tire the|타이어, 한온시스템 모회사
073240.KS|금호타이어|Kumho Tire|tire|타이어
002350.KS|넥센타이어|Nexen Tire|tire|타이어
005850.KS|에스엘|SL Corp|body|램프·전동화 부품
015750.KQ|성우하이텍|Sungwoo Hitech|body|차체·배터리 케이스
010690.KS|화신|Hwashin|body brk|섀시·차체
200880.KS|서연이화|Seoyon E-Hwa|body|도어·시트 내장
023800.KS|인지컨트롤스|Inzi Controls|the bat|냉각·배터리 모듈 부품
064960.KS|SNT모티브|SNT Motiv|pow|구동모터
373220.KS|LG에너지솔루션|LG Energy Solution;LG엔솔|bat|배터리 세계 3위권
006400.KS|삼성SDI|Samsung SDI|bat|각형·원통형 배터리
096770.KS|SK이노베이션|SK Innovation;SK온;SK On|bat|SK온 모회사
247540.KQ|에코프로비엠|EcoPro BM|mat|하이니켈 양극재
003670.KS|포스코퓨처엠|POSCO Future M|mat|양극재·음극재
066970.KS|엘앤에프|L&F|mat|양극재, LFP 진출
005070.KS|코스모신소재|Cosmo AM&T|mat|양극재
361610.KS|SK아이이테크놀로지|SK IE Technology;SKIET|mat|분리막
020150.KS|롯데에너지머티리얼즈|Lotte Energy Materials|mat|동박
348370.KQ|엔켐|Enchem|mat|전해액
307950.KS|현대오토에버|Hyundai AutoEver|sdv|차량 소프트웨어·IT
066570.KS|LG전자|LG Electronics|sdv pow|전장(VS)·구동모터 합작
011070.KS|LG이노텍|LG Innotek|adas|카메라·센서
009150.KS|삼성전기|Samsung Electro-Mechanics|adas|전장용 MLCC·카메라
054450.KQ|텔레칩스|Telechips|sdv|차량용 칩
396270.KQ|넥스트칩|Nextchip|adas|차량용 영상 칩
424960.KQ|스마트레이더시스템|Smart Radar System|adas|4D 레이더
464080.KQ|에스오에스랩|SOS Lab|adas|라이다
118990.KQ|모트렉스|Motrex|sdv|차량 화면·전장
286940.KS|롯데이노베이트|Lotte Innovate;이브이시스|chg|충전기 회사(이브이시스) 모회사
TSLA|테슬라|Tesla|ev adas|전기차·로보택시
GM|GM|General Motors|oem ev loc|미국 1위 완성차
F|포드|Ford|oem hev ev|픽업·상용차·하이브리드
STLA|스텔란티스|Stellantis|oem|지프·램·푸조
RIVN|리비안|Rivian|ev sdv|전기 SUV·픽업
LCID|루시드|Lucid|ev|고급 전기차
GOOGL|알파벳(웨이모)|Waymo;Alphabet|adas|로보택시 웨이모
MBLY|모빌아이|Mobileye|adas|주행 보조 칩
APTV|앱티브|Aptiv|sdv adas|차량 전장 구조
BWA|보그워너|BorgWarner|pow|구동계
LEA|리어|Lear|body|시트
ALV|오토리브|Autoliv|body|에어백·안전벨트
ON|온세미|onsemi;ON Semiconductor|pow|전력반도체
NXPI|NXP|NXP Semiconductors|sdv|차량용 반도체
GT|굿이어|Goodyear|tire|타이어
CHPT|차지포인트|ChargePoint|chg|충전기
EVGO|이브이고|EVgo|chg|급속 충전소
ALB|앨버말|Albemarle|mat|리튬
7203.T|도요타|Toyota;トヨタ|oem hev|세계 1위, 하이브리드
7267.T|혼다|Honda;ホンダ|oem hev ev|이륜차·하이브리드
7201.T|닛산|Nissan;日産|oem ev|구조조정 중
6902.T|덴소|Denso;デンソー|the adas pow|도요타 계열 부품
6752.T|파나소닉|Panasonic;パナソニック|bat|테슬라용 배터리
5108.T|브리지스톤|Bridgestone;ブリヂストン|tire|타이어
6723.T|르네사스|Renesas;ルネサス|sdv|차량용 반도체
2308.TW|델타전자(台達電)|Delta Electronics;台達|pow chg|구동 전력부품·충전기
1536.TW|호타(和大)|Hota;和大|pow|감속기·기어
2317.TW|폭스콘(鴻海)|Hon Hai;Foxconn;鴻海|ev|전기차 위탁 생산
002594.SZ|BYD|BYD;比亚迪|ev bat loc|전기차 세계 1위권
0175.HK|지리자동차|Geely;吉利|ev oem loc|볼보·지커 계열
300750.SZ|CATL|CATL;宁德时代|bat|배터리 세계 1위
9868.HK|샤오펑|XPeng;Xpeng;小鹏|ev adas|전기차·자율주행
9866.HK|니오|Nio;NIO;蔚来|ev|고급 전기차
2015.HK|리오토|Li Auto;理想|ev hev|주행거리 연장형
9863.HK|립모터|Leapmotor;零跑|ev|중저가 전기차
1810.HK|샤오미|Xiaomi;小米|ev|전기차 진출
9660.HK|호라이즌로보틱스|Horizon Robotics;地平线|adas|자율주행 칩
VOW3.DE|폭스바겐|Volkswagen;VW|oem ev|유럽 1위 완성차
BMW.DE|BMW|BMW|oem ev|고급차
MBG.DE|메르세데스벤츠|Mercedes|oem ev|고급차
CON.DE|콘티넨탈|Continental|tire|타이어
FR.PA|발레오|Valeo|adas pow|센서·전동화 부품
IFX.DE|인피니언|Infineon|pow sdv|차량용 반도체 1위
078600.KQ|대주전자재료|Daejoo Electronic Materials|mat|실리콘 음극재
093370.KS|후성|Foosung|mat|전해질
278280.KQ|천보|Chunbo|mat|전해질 첨가제
357780.KQ|솔브레인|Soulbrain|mat|전해액
393890.KQ|더블유씨피|WCP|mat|분리막
014820.KS|동원시스템즈|Dongwon Systems|mat|양극박·원통형 캔
091580.KQ|상신이디피|Sangsin EDP|mat|배터리 캔
243840.KQ|신흥에스이씨|Shinheung SEC|mat|배터리 뚜껑 부품
3407.T|아사히카세이|Asahi Kasei;旭化成|mat|분리막
002812.SZ|창신신소재(恩捷)|Yunnan Energy;恩捷股份|mat|분리막
603659.SS|푸타이라이(璞泰來)|Putailai;璞泰来|mat|음극재
002709.SZ|톈츠머티리얼즈(天賜)|Tinci;天赐材料|mat|전해액
041650.KS|상신브레이크|Sangsin Brake|brk|브레이크 마찰재
000430.KS|대원강업|Daewon Kang Up|brk|차량용 스프링
BRE.MI|브렘보|Brembo|brk|브레이크
7276.T|고이토제작소|Koito;小糸|body|램프 1위
6923.T|스탠리전기|Stanley Electric;スタンレー電気|body|램프
FRVIA.PA|포르비아|Forvia;Faurecia;Hella|body|시트·램프
ADNT|애디언트|Adient|body|시트
MGA|마그나|Magna International|body|차체·시트
3116.T|도요타방직|Toyota Boshoku;トヨタ紡織|body|시트·내장
301358.SZ|후난위넝|Hunan Yuneng;湖南裕能|mat|LFP 양극재
""")

CLAIMS = _claims("""
005380.KS|oem|회사 전체|sales|2026-10|3분기 영업이익 2조 6,772억원으로 1년 전보다 5.5% 늘었다. 1년 전은 미국 관세 25%로 이익이 크게 깎인 때였다.|https://www.koreancenter.or.kr/news/articleView.html?idxno=1431896
005380.KS|ev|국내·해외 고객|sales|2026-12|울산에 전기차 전용공장을 준공했다. 연 20만대를 만들 수 있고 첫 차는 제네시스 GV90이다.|https://www.koreancenter.or.kr/news/articleView.html?idxno=1448984
005380.KS|adas|광주 실증도시|order|2026-12|기아와 함께 광주 자율주행 실증도시에 실증차 200대를 공급하기로 협약했다.|https://www.insight.co.kr/news/586624
005380.KS|oem|미국 고객|sales|2026-12|11월 미국 판매가 6만 6,226대로 1년 전보다 11% 줄었다. 아이오닉 5·6·9가 모두 줄었다.|https://www.koreadaily.com/article/20261202011243387
000270.KS|oem|회사 전체|sales|2026-10|3분기 영업이익 1조 8,183억원으로 24.3% 늘었지만 시장 예상보다 25.5% 적었다.|https://inews24.com/view/2020924
000270.KS|hev|미국 고객|sales|2026-10|3분기 하이브리드·전기차 판매가 30만대로 47% 늘었다. 미국 하이브리드 점유율이 10.6%로 올랐다.|https://inews24.com/view/2021025
000270.KS|hev|미국 고객|sales|2026-12|11월 미국 하이브리드 판매가 2만 3,697대로 1년 전보다 50% 늘었다.|https://www.koreadaily.com/article/20261202011243387
012330.KS|brk|회사 전체|sales|2026-10|3분기 영업이익 9,141억원(+17.2%). 모듈·핵심부품도 335억원 흑자로 돌아섰지만 이익 대부분은 A/S 부품에서 나온다.|https://byline.network/2026/10/7348274924324329/
204320.KS|brk|회사 전체|sales|2026-10|3분기 영업이익이 515억원으로 45.3% 줄고 425억원 순손실을 냈다. 현대차·기아의 국내 생산이 줄어든 탓이다.|https://dealsite.co.kr/articles/171786
018880.KS|the|회사 전체|sales|2026-11|3분기 영업이익 1,206억원으로 26.6% 늘었다. 매출은 1.8% 줄고 순손실 1,422억원이다.|https://www.heraldk.com/article/2026110421315489784
161390.KS|tire|회사 전체|sales|2026-11|3분기 연결 매출 5조 4,650억원, 영업이익 5,988억원.|https://biz.sbs.co.kr/amp/article/20000344780
373220.KS|bat|북미 ESS 고객|sales|2026-10|3분기 영업이익 7,560억원으로 25.7% 늘었다. 북미 에너지저장장치 출하가 늘어난 덕이다.|https://www.koreadaily.com/article/20261029012618330
373220.KS|bat|메르세데스벤츠|order|2026-04|벤츠와 맺은 전기차 배터리 계약이 LFP부터 46시리즈까지 모두 25조원 규모로 늘었다.|https://www.mt.co.kr/industry/2026/04/28/2026042215162612064
006400.KS|bat|ESS·데이터센터 고객|sales|2026-10|3분기 영업이익 4,078억원으로 흑자로 돌아섰다. ESS 60GWh를 수주했고 미국에서 LFP 생산을 시작한다.|https://ceoscoredaily.com/page/view/2026102916094621163
006400.KS|bat|메르세데스벤츠|order|2026-04|벤츠와 여러 해에 걸친 하이니켈 배터리 공급 계약을 맺었다.|https://www.heraldk.com/article/2026041922000051325
247540.KQ|mat|ESS·공구 고객|sales|2026-11|3분기 영업이익 약 120억원. 전기차용은 줄었지만 ESS용 매출이 173% 늘어 일곱 분기째 흑자다.|https://www.ddaily.co.kr/page/view/2026110510033532272
003670.KS|mat|포스코 등|sales|2026-11|3분기 영업이익 821억원으로 23.2% 늘었다. 고객사 보상금 같은 일회성 이익이 섞여 있다.|https://biz.sbs.co.kr/amp/article/20000343872
066970.KS|mat|회사 전체|sales|2026-11|3분기 영업손실 265억원으로 적자 전환. 환율과 원재료 값이 크게 내린 탓이라고 밝혔다.|https://www.heraldk.com/article/2026110423522473897
TSLA|ev|회사 전체|sales|2026-10|3분기 48만 6,532대를 인도했다. 영업이익은 7억 1,800만 달러로 56% 줄어 이익률이 2.6%다.|https://electrek.co/2026/10/21/tesla-tsla-q3-2026-financial-results/
TSLA|adas|로보택시 승객|sales|2026-10|오스틴에서 사이버캡 로보택시 운행을 시작했다.|https://driveteslacanada.ca/news/tesla-q3-2026-earnings-results/
GOOGL|adas|미국 15개 도시 승객|sales|2026-12|웨이모가 미국 15개 도시에서 로보택시 7,000대 넘게 운행한다. 목표였던 8,000대에는 못 미쳤다.|https://thenextweb.com/news/waymo-7000-robotaxis-15-us-cities-2026-review
F|ev|전기차 부문|sales|2026-10|3분기 전기차 부문에서 10억 5,800만 달러 손실을 냈다. 1년 전보다 3억 5,200만 달러 줄었다.|https://www.sec.gov/Archives/edgar/data/0000037996/000003799626000191/f-20260930.htm
GM|loc|미국 관세|sales|2026-10|미국 전기차 세액공제가 끝나 전기차 판매가 줄었고, 관세로 약 25억 달러를 부담하고 있다.|https://www.gpb.org/news/2026/10/29/tariffs-diesel-and-computer-chips-are-driving-costs-for-automakers
RIVN|ev|개인·아마존|sales|2026-10|3분기 매출이 38% 늘었다. 새 SUV R2가 가장 많이 팔렸고 올해 인도 목표를 6만 7,000~7만대로 올렸다.|https://www.just-auto.com/news/rivian-raises-2026-guidance-q3-revenue-growth/
MBLY|adas|완성차 회사|sales|2026-10|3분기 매출 4억 9,200만 달러로 1년 전보다 2% 줄었다.|https://autonews.gasgoo.com/articles/market-industry/mobileye-q3-fy2026-revenue-edges-down-2-yoy-to-492-million-2117455559707742209
APTV|sdv|완성차·비자동차 고객|order|2026-11|3분기에 약 40억 달러를 새로 수주했다. 매출은 분기 최대인 약 32억 달러다.|https://www.thestockobserver.com/2026/11/03/what-aptiv-aptv-said-on-its-q3-earnings-call.html
7203.T|hev|회사 전체|sales|2026-11|7~9월 영업이익이 1조 1,300억엔으로 늘어 한 해 전망을 3조 9,000억엔으로 올렸다.|https://www.just-auto.com/news/toyota-raises-annual-profit-forecast/
7267.T|ev|회사 전체|sales|2026-11|상반기 순이익이 66% 늘었지만 전기차 관련 손실이 4,848억엔이다. 이익은 이륜차가 떠받쳤다.|https://ny1.com/nyc/all-boroughs/ap-top-news/2026/11/10/honda-reports-robust-results-on-the-back-of-healthy-motorcycle-sales
7201.T|oem|회사 전체|sales|2026-11|상반기 영업이익 800억엔으로 흑자로 돌아섰다. 올해 세계 판매 전망은 낮췄다.|https://theevreport.com/nissan-first-half-fy2026-results
002594.SZ|ev|해외 고객|sales|2026-12|11월 50만 170대를 팔아 2024년 12월 이후 가장 많다. 수출은 17만 2,834대로 31% 늘고 중국 판매는 6% 줄었다.|https://cnevpost.com/2026/12/01/byd-nev-sales-nov-2026/
002594.SZ|loc|유럽 고객|test|2026-02|헝가리 세게드 공장에서 승용차 시험 생산을 시작했다.|https://www.electrive.com/2026/02/02/byd-begins-trial-production-of-passenger-cars-in-hungary/
0175.HK|ev|해외 고객|sales|2026-12|11월 31만 2,237대를 팔았다. 수출은 155% 늘어난 10만 7,295대이고 중국 판매는 24% 줄었다.|https://cnevpost.com/2026/12/01/geely-auto-sales-nov-2026/
300750.SZ|bat|회사 전체|sales|2026-10|3분기 매출은 58.6% 늘었지만 순이익은 14.5% 늘어 이익률이 낮아졌다.|https://cnevpost.com/2026/10/20/catl-q3-2026-earnings/
9868.HK|ev|회사 전체|sales|2026-11|3분기 매출이 203억 8,000만 위안으로 두 배가 됐고 매출총이익률이 처음 20%를 넘었다.|https://en.jiemian.com/article/13720255.html
VOW3.DE|oem|회사 전체|sales|2026-10|1~9월 영업이익이 약 1억 유로로 1년 전 54억 유로에서 급감했다. 일회성 비용을 빼면 88억 유로다.|https://www.volkswagen-group.com/en/press-releases/volkswagen-group-nine-month-results-underline-urgent-need-for-action-20799
BMW.DE|oem|회사 전체|sales|2026-11|3분기 이익이 줄었고 올해 자동차 부문 이익률 전망을 -0.5~0.5%로 낮췄다.|https://www.rttnews.com/3709236/bmw-group-q3-profit-deliveries-drop-cuts-fy26-automotive-segment-ebit-margin.aspx?type=qf
""")

EXPORTS = _prices("""
ice|완성차|내연기관차|870321 870322 870323 870324 870331 870332 870333|oem
hev|완성차|하이브리드차|870340 870350 870360 870370|hev
ev|완성차|전기차|870380|ev
evi|완성차|전기차 수입(테슬라·BYD 등)|<870380|ev
bev|배터리|전기차용 배터리|8507602000|bat
ess|배터리|ESS용 배터리|8507603000|bat
brk|부품|제동장치|870830|brk
gear|부품|변속기|870840|pow
sus|부품|서스펜션|870880|brk
steer|부품|조향장치|870894|brk
body|부품|차체 부품|870829|body
etc|부품|그 밖의 부품|870899|body
trk|완성차|화물차|870421|oem
bus|완성차|버스|8702|oem
bpt|배터리|배터리 부품|850790|bat
eng|부품|가솔린 엔진|840734|pow
air|부품|에어백|870895|body
lmp|부품|램프|851220|body
whl|부품|휠|870870|body
wir|부품|와이어링 하네스|854430|pow
hvc|부품|차량용 에어컨|841520|the
tire|타이어|승용차 타이어|401110|tire
tbr|타이어|버스·화물차 타이어|401120|tire
""")

PLANTS = (
    Plant("울산", "현대차 전기차 전용공장", "005380.KS", 20, "준공", "2026-12 준공. 제네시스 GV90부터 생산"),
    Plant("화성", "기아 이보 플랜트(목적기반차)", "000270.KS", 25, "일부 가동", "동쪽 공장은 준공, 서쪽 공장(약 15만대)은 2027년 가동 예정"),
    Plant("미국 조지아", "현대차그룹 메타플랜트", "005380.KS", 30, "하이브리드 전환", "전기차 전용으로 지었다가 하이브리드도 함께 생산"),
    Plant("헝가리 세게드", "BYD 유럽 공장", "002594.SZ", 20, "시험 생산", "2026-02 시험 생산 시작. 여러 해에 걸쳐 20만대까지 늘릴 계획"),
)

_W = r"자동차|완성차|전기차|하이브리드|배터리|타이어|자율주행|로보택시|양극재|vehicle|\bcars?\b|automak|automotive|electric vehicle|\bEVs?\b|\bNEVs?\b|hybrid|battery|batteries|robotaxi|\btires?\b|自動車|汽车|汽車|电动|電動車|电池|電池|新能源"
TOPIC = Topic(
    key="ind_auto", emoji="🚗", title="자동차·전기차", short="자동차", unit="분야", db="industry/auto.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W + r"|\bauto\b|모빌리티|차량|전장|driver|deliveries", re.I), about_word="자동차",
    core=re.compile(_W + r"|차량용|제동|조향|열관리|램프|라이다|레이더|driver.assist|\bADAS\b", re.I),
    strong=re.compile(r"전기차|하이브리드|자동차|차량용|완성차|양극재|타이어|자율주행|충전기|구동모터", re.I),
    weak=re.compile(r"(?!)"), kinds=(("mat", r"양극재|음극재|분리막|동박|전해액"), ("bat", r"배터리|2차전지|이차전지"), ("tire", r"타이어"), ("chg", r"충전"), ("adas", r"자율주행|라이다|레이더|카메라"), ("pow", r"모터|인버터|감속기|구동"), ("brk", r"제동|조향|브레이크|현가"), ("the", r"열관리|공조|냉각"), ("body", r"램프|차체|시트|내장"), ("ev", r"전기차"), ("oem", r"자동차|차량")),
    what="**자동차·전기차** 부품·배터리 수주와 계약, 공장 가동·전환, 관세 대응, 로보택시 운행, 분기 실적", skip="증권사 목표가·주가 등락·신차 시승 기사는 빼십시오.", weak_word="용도 미상 계약")

AUTO = Industry(
    key="auto", topic=TOPIC, bands=BANDS, page="ind_auto.html", hint="현대차, 하이브리드, 테슬라",
    lead="미국은 보조금이 사라진 전기차 자리를 하이브리드가 채우고, 중국은 남는 차를 수출로 밀어냅니다. 우리 회사들의 이익은 하이브리드 비중과 관세, 현지 생산이 정합니다.",
    market=("2026년 11월 자동차 수출은 62억 3,000만 달러로 2.8% 줄었지만, 전기차 수출은 47.5%, 하이브리드는 11.3% 늘었습니다(산업통상부).", "https://eiec.kdi.re.kr/policy/materialView.do?num=291584"),
    says={"sales": r"영업이익|영업손실|영업익|매출|순이익|판매|준공|가동을? ?시작|운행|인도|흑자|적자|sold|sales|deliver|revenue|operating (?:income|profit|loss|result)|net (?:income|profit)|EBIT|launched|began|started|销量|营收|净利|営業利益|販売",
          "order": r"수주|공급 ?계약|계약|협약|체결|선정|확정|의결|award|contract|agree|sign|order|booking|select|订单|受注",
          "test": r"시험|시범|실증|검토|협의|양산 ?준비|trial|pilot|test|evaluat|negotiat|试"},
    labels={"sales": "판매·실적", "order": "수주·확정", "test": "시험·협의", "plan": "계획", "": "근거 없음"},
    steps="sales=이미 팔거나 가동하거나 분기 실적으로 나왔다, order=수주·공급 계약·협약·이사회 의결로 확정됐다, test=시험 생산·시범 운행·협의, plan=계획·전망",
    plants=PLANTS, plant_note="한 해 생산능력(만대). 2026-12-26에 보도로 확인한 것이고, 그 뒤 소식은 '최근 소식'에 쌓입니다.", plant_head=("공장 변화", "새로 짓거나 바꾸는 공장", "공장", "만대/년"),
    exports=EXPORTS, export_note="전기차 수입은 비교용입니다. 하이브리드에는 플러그인 하이브리드가 들어 있습니다.", fact="무엇이 팔리고, 물량이 는 것인가 값이 오른 것인가, 어디서 만드나")
