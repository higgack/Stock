"""🧠 반도체 설계·메모리·파운드리 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

공장에 장비·소재를 넣는 회사는 '반도체 장비·소재·부품' 에 있다. 여기는 칩을 설계하고, 찍고, 파는 회사다. 메모리 값의 흐름은 메모리 사이클 화면이 본다.
근거는 2026-12-30 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
dram|D램·HBM|잠깐 기억하는 메모리. 여러 장 쌓은 것이 HBM이다.|값이 언제까지 오르나. 새 공장이 도는 시점과 고객의 재고를 같이 볼 것.|
nand|낸드·SSD|전원을 꺼도 남는 메모리와 그것으로 만든 저장장치.|서버용 SSD가 끌고 스마트폰·PC용은 약하다.|
nor|노어·작은 메모리|부팅 코드 등을 담는 작은 메모리와 옛 규격 D램.|큰 회사가 옛 제품을 접으면 작은 회사가 값을 올린다.|
cpu|프로세서·GPU|계산을 맡는 칩.|AI용 매출이 몇 고객에 몰려 있는지 볼 것.|
asic|주문형 칩·설계 대행|고객이 원하는 칩을 대신 설계해 파운드리에 넘긴다.|설계비 매출과 양산 매출은 다르다. 양산으로 넘어갔는지 볼 것.|
ip|설계자산·설계 프로그램|칩 안에 넣는 설계 블록과 설계용 소프트웨어.|처음 받는 사용료와 팔릴 때마다 받는 수수료를 가를 것.|
fdy|첨단 파운드리|7나노보다 미세한 칩을 대신 찍는다.|수율과 큰 고객. 증설비가 이익을 먼저 깎는다.|
leg|성숙 공정 파운드리|전력칩·구동칩을 찍는 오래된 공정.|가동률이 90%를 넘으면 값을 올린다. 중국 증설이 값을 누른다.|
ddi|화면 구동칩|화면의 점을 켜고 끄는 칩.|스마트폰·TV가 안 팔리고 패널 회사가 값을 깎는다.|
ana|전력·아날로그|전기를 바꾸고 신호를 다루는 칩.|재고 조정이 끝났는지. AI 서버 전원이 새 수요다.|
mcu|차량용·MCU·센서|자동차와 가전에 들어가는 두뇌와 눈.|차 한 대에 들어가는 칩 값이 느는지 볼 것.|
con|컨트롤러·연결 칩|저장장치를 다루고 칩끼리 빠르게 잇는 칩.|고객 한 곳 비중이 크다. 다음 규격으로 넘어가는 시점을 볼 것.|
pol|수출통제·관세|미국의 대중국 통제와 반도체 관세.|중국 매출이 얼마나 되는지, 예외를 받았는지 볼 것.|
""")
BANDS = (("메모리", "dram nand nor con"), ("설계", "cpu asic ip"), ("대신 찍는 공장", "fdy leg"), ("쓰임새별 칩", "ddi ana mcu"), ("규제", "pol"))

COS = _cos("""
005930.KS|삼성전자|Samsung Electronics|dram nand fdy cpu|메모리·파운드리
000660.KS|SK하이닉스|SK hynix;SK Hynix|dram nand|HBM 1위
402340.KS|SK스퀘어|SK Square|dram|SK하이닉스 최대주주
000990.KS|DB하이텍|DB HiTek|leg|8인치 파운드리
108320.KS|LX세미콘|LX Semicon|ddi ana|화면 구동칩 1위
080220.KQ|제주반도체|Jeju Semiconductor|nor|저전력 작은 메모리
440110.KQ|파두|FADU|con|SSD 컨트롤러
054450.KQ|텔레칩스|Telechips|mcu cpu|차량용 칩
396270.KQ|넥스트칩|Nextchip|mcu|차량용 카메라 칩
102120.KQ|어보브반도체|ABOV Semiconductor|mcu|가전용 MCU
123860.KQ|아나패스|Anapass|ddi|화면 칩
094170.KQ|동운아나텍|Dongwoon Anatech|ana|카메라 구동칩
087600.KQ|픽셀플러스|Pixelplus|mcu|이미지 센서
452430.KQ|사피엔반도체|Sapien Semiconductors|ddi|마이크로 LED 구동칩
418420.KQ|라온텍|RaonTech|ddi|초소형 화면
389020.KQ|자람테크놀로지|Zaram Technology|con|통신 칩
052860.KQ|아이앤씨|I&C Technology|ana|통신·전력 칩
094360.KQ|칩스앤미디어|Chips&Media|ip|영상 설계자산
394280.KQ|오픈엣지테크놀로지|OpenEdges|ip|메모리 연결 설계자산
432720.KQ|퀄리타스반도체|Qualitas Semiconductor|ip|고속 연결 설계자산
399720.KQ|가온칩스|Gaonchips|asic|삼성 파운드리 설계 대행
200710.KQ|에이디테크놀로지|ADTechnology|asic|설계 대행
445090.KQ|에이직랜드|ASICLAND|asic|TSMC 설계 대행
490470.KQ|세미파이브|SEMIFIVE|asic|설계 플랫폼
045970.KQ|코아시아|CoAsia|asic|설계 대행·부품 유통
218410.KQ|RFHIC|RFHIC|ana|통신·방산용 전력칩
MU|마이크론|Micron|dram nand|미국 메모리
SNDK|샌디스크|Sandisk|nand|낸드
NVDA|엔비디아|NVIDIA;Nvidia|cpu con|AI 칩 1위
AMD|AMD|Advanced Micro Devices|cpu|프로세서·AI 칩
AVGO|브로드컴|Broadcom|asic con|주문형 AI 칩
MRVL|마벨|Marvell|asic con|주문형 칩·광통신
QCOM|퀄컴|Qualcomm|cpu|스마트폰 칩
INTC|인텔|Intel|cpu fdy|프로세서·파운드리
ARM|ARM|Arm Holdings|ip|프로세서 설계자산
AMS.SW|ams오스람|ams-OSRAM;ams OSRAM|ana mcu|오스트리아, 광센서·LED
NOD.OL|노르딕세미컨덕터|Nordic Semiconductor|con mcu|노르웨이, 블루투스 칩
MELE.BR|멜렉시스|Melexis|mcu ana|벨기에, 차량용 센서
SNPS|시놉시스|Synopsys|ip|설계 프로그램 1위
CDNS|케이던스|Cadence|ip|설계 프로그램
RMBS|램버스|Rambus|con ip|메모리 연결 칩
ALAB|아스테라랩스|Astera Labs|con|서버 연결 칩
CRDO|크레도|Credo|con|고속 연결 칩
TXN|텍사스인스트루먼트|Texas Instruments|ana|아날로그 1위
ADI|아날로그디바이스|Analog Devices|ana|아날로그
ON|온세미|onsemi;ON Semiconductor|ana mcu|전력칩·센서
MPWR|모놀리식파워|Monolithic Power|ana|서버 전원 칩
GFS|글로벌파운드리스|GlobalFoundries|leg|성숙 공정 파운드리
TSEM|타워세미컨덕터|Tower Semiconductor|leg|특수 공정 파운드리
285A.T|키옥시아|Kioxia;キオクシア|nand|일본 낸드
6723.T|르네사스|Renesas;ルネサス|mcu|차량용 MCU
6963.T|로옴|ROHM;ローム|ana|전력칩
6526.T|소시오넥스트|Socionext;ソシオネクスト|asic|주문형 칩
6758.T|소니그룹|Sony Group;ソニー|mcu|이미지 센서 1위
2330.TW|TSMC|Taiwan Semiconductor;台積電|fdy|파운드리 1위
2303.TW|UMC|United Microelectronics;聯電|leg|성숙 공정 파운드리
5347.TWO|뱅가드|Vanguard International Semiconductor;世界先進|leg|8인치 파운드리
6770.TW|파워칩|Powerchip;PSMC;力積電|leg nor|파운드리·메모리
2454.TW|미디어텍|MediaTek;聯發科|cpu asic|스마트폰 칩
2379.TW|리얼텍|Realtek;瑞昱|con|통신·소리 칩
3034.TW|노바텍|Novatek;聯詠|ddi|화면 구동칩
2408.TW|난야|Nanya Technology;南亞科|dram|대만 D램
2344.TW|윈본드|Winbond;華邦電|nor dram|노어·작은 D램
2337.TW|매크로닉스|Macronix;旺宏|nor|노어
8299.TWO|파이슨|Phison;群聯|con nand|SSD 컨트롤러
3661.TW|알칩|Alchip;世芯|asic|설계 대행
3443.TW|글로벌유니칩|Global Unichip;創意|asic|TSMC 계열 설계 대행
3529.TWO|이메모리|eMemory;力旺|ip|메모리 설계자산
688981.SS|SMIC|Semiconductor Manufacturing International;中芯国际|leg fdy pol|중국 파운드리 1위
603986.SS|기가디바이스|GigaDevice;兆易创新|nor mcu|노어·MCU
688256.SS|캠브리콘|Cambricon;寒武纪|cpu|중국 AI 칩
688041.SS|하이곤|Hygon;海光信息|cpu|중국 서버 칩
688008.SS|몬타지|Montage Technology;澜起科技|con|메모리 연결 칩
603501.SS|옴니비전|OmniVision;Will Semiconductor;豪威集团|mcu|이미지 센서
301308.SZ|롱시스|Longsys;江波龙|nand|저장장치
688521.SS|베리실리콘|VeriSilicon;芯原股份|ip asic|설계자산·설계 대행
0981.HK|SMIC(홍콩)|Semiconductor Manufacturing International;中芯國際|leg fdy|홍콩 상장
1347.HK|화훙반도체|Hua Hong;華虹半導體|leg|중국 성숙 공정
1385.HK|푸단마이크로|Shanghai Fudan Microelectronics;復旦微電|nor|보안칩·메모리
""")

CLAIMS = _claims("""
000660.KS|dram|AI 서버 회사|sales|2026-10|3분기 매출 104조 6,155억원, 영업이익 83조 3,338억원이다. 분기 매출이 처음 100조원을 넘었다.|https://news.skhynix.co.kr/q3-2026-business-results/
005930.KS|dram|AI 서버 회사|sales|2026-10|3분기 반도체 부문 매출 147조 1천억원, 영업이익 106조 5천억원이다. HBM4 판매를 크게 늘렸다.|https://news.samsung.com/kr/%EC%82%BC%EC%84%B1%EC%A0%84%EC%9E%90-2026%EB%85%84-3%EB%B6%84%EA%B8%B0-%EC%8B%A4%EC%A0%81-%EB%B0%9C%ED%91%9C
MU|dram|데이터센터|sales|2026-12|9~11월 분기 매출이 636억 달러로 1년 전의 4.7배다. 다음 분기는 680억 달러를 예상했다.|https://stockanalysis.com/news/mu-q1-fy2027-earnings-beat/
MU|nand|데이터센터|sales|2026-12|9~11월 분기 낸드 매출이 166억 달러로 가장 많다. 값이 20% 넘게 올랐다.|https://s25.q4cdn.com/621799436/files/doc_financials/2027/q1/Q1FY27-Prepared-Remarks.pdf
000990.KS|leg|전력칩 설계 회사|sales|2026-11|3분기 매출 4,034억원, 영업이익 900억원이다. 전력칩 주문이 많아 공장이 거의 다 돌았다.|https://newstomato.com/ReadNews.aspx?no=1320178
108320.KS|ddi|패널 회사|sales|2026-11|3분기 영업손실이 155억 6,400만원이다. 화면이 덜 팔리고 메모리값이 올라 값을 깎였다.|https://www.koreancenter.or.kr/news/articleView.html?idxno=1434063
688981.SS|leg|중국 설계 회사|sales|2026-12|3분기 매출이 31억 9천만 달러로 앞 분기보다 6.1% 늘어 파운드리 3위다.|https://www.techpowerup.com/355673/global-top-ten-foundry-revenue-rises-13-9-qoq-in-3q26
GFS|leg|광통신·차량용 칩 회사|sales|2026-12|3분기 매출이 23억 2천만 달러로 앞 분기보다 6.7% 늘었다. 데이터센터 광통신용이 늘었다.|https://www.techpowerup.com/355673/global-top-ten-foundry-revenue-rises-13-9-qoq-in-3q26
""")

EXPORTS = _prices("""
drm|메모리|D램|8542321010|dram
nnd|메모리|낸드(플래시)|8542321030|nand
mcp|메모리|여러 칩을 합친 메모리|8542323000|dram
ssd|메모리|SSD|8523511000|nand
prc|그 밖의 칩|프로세서·컨트롤러|854231|cpu
amp|그 밖의 칩|증폭기|854233|ana
oth|그 밖의 칩|그 밖의 집적회로|854239|ana
trn|그 밖의 칩|전력용 트랜지스터|854129|ana
""")

PLANTS = (
    Plant("한국", "삼성전자 4분기 실적과 주주환원안", "005930.KS", "2027년 1월", "예정", "남은 주주환원 계획을 1월 이사회에서 정한다는 보도가 있습니다"),
    Plant("미국 아이다호", "마이크론 새 D램 공장 첫 웨이퍼", "MU", "2027년 중반", "예정", "12월 17일 실적 발표에서 일정대로라고 했습니다. 뒤이은 공장은 2028년 말입니다", "https://www.benzinga.com/content/64279793/micron-technology-q1-2027-earnings-call-complete-transcript"),
    Plant("미국 텍사스", "삼성전자 테일러 2나노 양산", "005930.KS", "2027년", "목표", "여러 번 미뤄진 공장이라 날짜는 흔들릴 수 있습니다", "https://www.koreajoongangdaily.com/business/2027/12536884"),
)

_W = r"반도체|메모리|D램|디램|낸드|파운드리|팹리스|칩|웨이퍼|설계자산|\bHBM\d?\b|\bSSD\b|\bDDI\b|semiconductor|memory|DRAM|NAND|foundr|chip|wafer|fabless|processor|\bGPU\b|\bASIC\b|\bEDA\b|半導體|半导体|半導体|晶圓|晶圆|芯片|晶片|存储|記憶體|メモリ"
TOPIC = Topic(
    key="ind_chip", emoji="🧠", title="반도체 설계·메모리·파운드리", short="반도체 칩", unit="분야", db="industry/chip.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="반도체 칩", core=re.compile(_W + r"|가동률|수율|양산|테이프아웃|tape-?out|utili[sz]ation|yield", re.I),
    strong=re.compile(r"반도체|메모리|D램|낸드|파운드리|\bASIC\b|\bSoC\b|설계\s*용역|\bIP\b|컨트롤러|\bSSD\b|칩", re.I), weak=re.compile(r"(?!)"),
    kinds=(("con", r"컨트롤러|\bSSD\b"), ("ip", r"\bIP\b|라이선스|설계자산"), ("asic", r"\bASIC\b|\bSoC\b|설계\s*용역|주문형|턴키"), ("ddi", r"\bDDI\b|구동칩|디스플레이"), ("mcu", r"차량|\bMCU\b|센서"), ("ana", r"전력|아날로그|\bGaN\b|\bSiC\b"), ("nand", r"낸드"), ("nor", r"노어"), ("leg", r"파운드리"), ("dram", r"D램|메모리|\bHBM"), ("cpu", r"프로세서|반도체|칩")),
    what="**반도체 설계·메모리·파운드리** 메모리 고정가격과 HBM 공급, 주문형 칩 양산 계약, 설계자산 계약, 파운드리 가동률과 값 인상, 수출통제·관세", skip="장비·소재 주문은 다른 화면에서 봅니다. 증권사 목표가·주가 등락은 빼십시오. 설계 계약과 양산 계약을 가르고, 전망과 확정 실적을 가르십시오.", weak_word="용도 미상 계약")

CHIP = Industry(
    key="chip", topic=TOPIC, bands=BANDS, page="ind_chip.html", hint="파두, 파운드리, HBM",
    lead="메모리 회사는 역대 가장 많이 벌고, 메모리를 사서 쓰는 화면·가전 칩 회사는 눌립니다. 성숙 공정 파운드리는 AI 서버의 전원·광통신 칩 덕에 다시 찼습니다.",
    market=("2026년 3분기 세계 상위 10곳 파운드리 매출은 609억 달러로 앞 분기보다 13.9% 늘었습니다(트렌드포스).", "https://evertiq.com/news/2026-12-14-top-ten-foundries-revenue-reaches-record-609-billion"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|판매|출하|양산|revenue|sales|net (?:income|profit|loss)|profit|earnings|shipment|volume production|売上|営業利益|营收|營收|净利",
          "order": r"계약|체결|수주|공급|선정|contract|agreement|order|design win|supply|award|合同|订单",
          "test": r"시험|샘플|인증|테이프아웃|협의|양해각서|개발|sample|qualif|tape-?out|pilot|negotiat|\bMOU\b"},
    labels={"sales": "판매·양산", "order": "공급·설계 계약", "test": "시험·인증", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 양산해 팔고 있다, order=공급·설계 계약을 맺었다, test=샘플·인증·시험 생산 중, plan=계획·정책·전망",
    plants=PLANTS, plant_note="2027-01-01에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="국내에서 설계해 대만에서 찍은 칩은 우리 수출에 잡히지 않습니다.", fact="메모리값이 언제까지 오르나, 성숙 공정 공장이 계속 차 있나, 설계 회사가 양산 매출을 내나")
