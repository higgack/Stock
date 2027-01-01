"""🎂 AI 5단 — 에너지 · 칩 · 인프라 · 모델 · 응용. 층마다 분야·상장사·첫 근거 목록(사람이 찾아 적은 것, 규칙은 `bot.chain_map`).

층 구분은 젠슨 황의 'AI 5단 케이크'(2026-01 다보스 · 2026-03 NVIDIA 글)를 따른다. 에이전트는 돈을 내고 쓰는 쪽이므로 5층(응용)에 둔다.
근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문에서 회사 이름과 주제를 대조하고 그 결과를 화면에 적는다.
한 회사가 여러 층에 있을 수 있다(엔비디아·마이크로소프트·네이버). 매출 전년비는 회사 전체 숫자다.
"""
from __future__ import annotations

import re
from typing import NamedTuple

from bot.humanoid_catalog import Claim, Co, Part, Topic


class Layer(NamedTuple):
    no: int
    topic: Topic
    bands: tuple[tuple[str, str], ...]      # 그림의 단: (이름, 분야 키들)
    lead: str
    market: tuple[str, str]                 # (시장 크기 문장, 출처)


def _parts(s: str) -> tuple[Part, ...]:
    out = []
    for ln in s.strip().splitlines():
        k, n, what, watch, hs = ln.split("|")
        out.append(Part(k, n, 0, 0, what, watch, tuple(hs.split())))
    return tuple(out)


def _cos(s: str) -> tuple[Co, ...]:
    return tuple(Co(t, n, e, tuple(p.split()), w) for t, n, e, p, w in (ln.split("|") for ln in s.strip().splitlines()))


def _claims(s: str) -> tuple[Claim, ...]:
    return tuple(Claim(*ln.split("|")) for ln in s.strip().splitlines())


_AI = r"\bA\.?I\b|인공지능|artificial intelligence|人工智|人工知能|데이터\s*센터|data\s?cent(?:er|re)|資料中心|数据中心|データセンター|hyperscal"
_POWER = r"변압기|전력|발전|배전|차단기|무정전|\bUPS\b|\bESS\b|배터리|가스터빈|연료전지|케이블|전선"

# ── 1층 에너지 ────────────────────────────────────────────────────────
_P1 = _parts("""
gas|가스터빈|데이터센터가 가장 빨리 살 수 있는 큰 전원. 만드는 회사가 세계에 몇 곳뿐이다.|납기가 몇 년씩 밀려 있다. 새 공장보다 값과 유지보수 매출이 먼저 는다.|841182
nuke|원자력·소형원전|날씨와 상관없이 24시간 돌아 데이터센터가 가장 원하는 전원.|지금 매출은 기존 원전의 장기 전력 판매다. 소형원전은 2030년대라 계약과 매출을 구분할 것.|
fuel|현장 발전(연료전지·엔진)|전력망을 기다리지 않고 데이터센터 옆에서 바로 만드는 전기.|빠른 납기가 무기다. 전력망이 풀리면 수요가 줄 수 있다.|850213
util|발전사·전력 판매|데이터센터와 10~20년짜리 전력 계약을 맺는 회사.|계약 단가와 시작 연도. 발표와 첫 매출 사이가 몇 년이다.|
renew|재생에너지|태양광·풍력. 빅테크가 약속한 무탄소 전력을 채운다.|정책과 금리에 크게 흔들린다.|
fuelg|연료(우라늄·천연가스)|발전소가 쓰는 연료와 가스관.|발전 방식 경쟁과 상관없이 수요가 는다. 대신 원자재 값에 묶인다.|284420
grid|송전·전력망 건설|발전소와 데이터센터를 잇는 송전선과 변전소 공사.|인허가와 인력이 병목이다. 수주잔고가 몇 년치인지 볼 것.|
trafo|변압기|전압을 바꾸는 장비. 초고압은 만들 수 있는 회사가 적고 납기가 길다.|수주잔고와 이익률. 증설이 한꺼번에 끝나는 때가 고비다.|850423 850422
cable|전선·케이블|초고압 전력선과 데이터센터 안 배전선.|구리 값이 매출을 부풀린다. 이익으로 볼 것.|854449
swg|배전반·차단기|데이터센터 안에서 전기를 나누고 끊는 장비.|서버 전력이 커질수록 대당 금액이 는다. 직류 배전으로 바뀌는 흐름을 볼 것.|853720
ess|저장장치·배터리|순간 전력 변화를 받아 주고 정전에 대비한다.|전기차 배터리 부진을 메우는 자리다. 보조금 몫과 실제 이익을 나눠 볼 것.|850760
""")
_C1 = _cos("""
034020.KS|두산에너빌리티|Doosan Enerbility|gas nuke|대형 가스터빈·원전 주기기
267260.KS|HD현대일렉트릭|HD Hyundai Electric;현대일렉트릭|trafo swg|초고압 변압기·배전기기
298040.KS|효성중공업|Hyosung Heavy|trafo swg|초고압 변압기·차단기
010120.KS|LS일렉트릭|LS ELECTRIC;LS Electric|swg trafo ess|배전반·변압기
033100.KQ|제룡전기|Cheryong|trafo|배전 변압기
103590.KS|일진전기|Iljin Electric|trafo cable|변압기·전선
062040.KS|산일전기|Sanil Electric|trafo|특수 변압기
006260.KS|LS|LS Cable;LS전선|cable|LS전선·LS일렉트릭 지주회사
001440.KS|대한전선|Taihan|cable|초고압 케이블
000500.KS|가온전선|Gaon Cable|cable|전력선·배전선
015760.KS|한국전력|KEPCO|util grid|국내 전력 판매·송전
052690.KS|한전기술|KEPCO E&C|nuke|원전 설계
051600.KS|한전KPS|KEPCO KPS|nuke|발전소 정비
083650.KQ|비에이치아이|BHI|gas nuke|가스 복합발전 배열회수보일러
100840.KS|SNT에너지|SNT Energy|gas|배열회수보일러·냉각기
336260.KS|두산퓨얼셀|Doosan Fuel Cell|fuel|발전용 연료전지
082740.KS|한화엔진|Hanwha Engine|fuel|대형 엔진
329180.KS|HD현대중공업|HD Hyundai Heavy|fuel|발전용 엔진
112610.KS|씨에스윈드|CS Wind|renew|풍력 타워
009830.KS|한화솔루션|Hanwha Solutions;Qcells|renew|미국 태양광 생산
373220.KS|LG에너지솔루션|LG Energy Solution;LG엔솔|ess|북미 저장장치 생산
006400.KS|삼성SDI|Samsung SDI|ess|저장장치·서버 비상전원 배터리
178320.KQ|서진시스템|Seojin System|ess|저장장치 부품·조립
475150.KS|SK이터닉스|SK Eternix|ess renew|저장장치·재생에너지 사업
000720.KS|현대건설|Hyundai E&C;Hyundai Engineering|nuke|원전 시공
028260.KS|삼성물산|Samsung C&T|nuke renew|원전·발전소 시공
GEV|GE 버노바|GE Vernova|gas trafo grid nuke|가스터빈·전력망 장비
BE|블룸에너지|Bloom Energy|fuel|데이터센터용 연료전지
CAT|캐터필러|Caterpillar|fuel gas|발전용 엔진·소형 터빈
CMI|커민스|Cummins|fuel|비상 발전기
GNRC|제너락|Generac|fuel|비상 발전기
CEG|콘스텔레이션 에너지|Constellation Energy;Constellation|nuke util|미국 최대 원전 회사
VST|비스트라|Vistra|nuke util|원전·가스 발전
TLN|탈렌 에너지|Talen|nuke util|서스퀘해나 원전
NRG|NRG 에너지|NRG|util gas|발전·전력 소매
OKLO|오클로|Oklo|nuke|소형원전 개발
SMR|뉴스케일|NuScale|nuke|소형원전 설계
BWXT|BWX 테크놀로지스|BWX;BWXT|nuke|원자로 부품
NEE|넥스트에라 에너지|NextEra|renew util|재생에너지·가스 발전
FSLR|퍼스트솔라|First Solar|renew|미국산 태양광
CCJ|카메코|Cameco|fuelg nuke|우라늄
LEU|센트러스 에너지|Centrus|fuelg|농축 우라늄
EQT|EQT|EQT Corp|fuelg|천연가스 생산
WMB|윌리엄스|Williams|fuelg gas|가스관·현장 발전
KMI|킨더모건|Kinder Morgan|fuelg|가스관
ETN|이튼|Eaton|swg trafo|배전 장비·무정전 장치
HUBB|허벨|Hubbell|swg grid|전력망·배전 부품
POWL|파월 인더스트리|Powell|swg|맞춤 배전반
PWR|콴타서비스|Quanta Services|grid|송전 공사
MYRG|MYR 그룹|MYR Group|grid|송전·전기 공사
FLNC|플루언스 에너지|Fluence|ess|저장장치 구축
TSLA|테슬라|Tesla|ess|메가팩 저장장치
ENR.DE|지멘스에너지|Siemens Energy|gas trafo grid|가스터빈·송전 장비
SU.PA|슈나이더 일렉트릭|Schneider|swg|배전·데이터센터 전력
ABBN.SW|ABB|ABB|swg|배전·차단기
PRY.MI|프리즈미안|Prysmian|cable|초고압 케이블
7011.T|미쓰비시중공업|三菱重工;Mitsubishi Heavy|gas nuke|대형 가스터빈
6501.T|히타치|日立;Hitachi|trafo grid|변압기·송전
6503.T|미쓰비시전기|三菱電機;Mitsubishi Electric|swg|배전·차단기
5802.T|스미토모전기|住友電気;Sumitomo Electric|cable|전선·광케이블
1519.TW|화청전기(華城)|華城;Fortune Electric|trafo|미국향 변압기
1513.TW|중흥전기(中興電)|中興電;Chung-Hsin|swg|차단기
1503.TW|스린전기(士林電機)|士林電機;士電;Shihlin|trafo swg|변압기·배전
382900.KQ|범한퓨얼셀|Bumhan Fuel Cell|fuel|건물·잠수함 연료전지
FCEL|퓨얼셀에너지|FuelCell Energy|fuel|연료전지 발전
PLUG|플러그파워|Plug Power|fuel|수소 연료전지
NXE|넥스젠|NexGen Energy|fuelg|캐나다 우라늄 광산(개발 중)
DUK|듀크에너지|Duke Energy|util|미국 원전·전력
SO|서던컴퍼니|Southern Company|util|미국 원전·전력
""")
_L1 = _claims("""
298040.KS|trafo|미국 빅테크 두 곳(비공개)|order|2026-09|AI 데이터센터에 들어갈 초고압 변압기 3,865억원 공급 계약. 납품은 2028년 8월과 2029년 2월까지다.|https://www.etoday.co.kr/news/view/2634638
267260.KS|swg|글로벌 빅테크(비공개)|order|2026-07|북미 데이터센터용 배전·전력기기 장기 공급 기본계약. 한도 1조 1,212억원이며 확정 수주액이 아니다.|https://www.insight.co.kr/news/561275
010120.KS|trafo|미국 AI 데이터센터|order|2026-09|초고압 변압기 1,812억원 공급 계약. 2030년까지 변전소 9곳에 나눠 납품한다.|https://www.thedailymoney.com/news/articleView.html?idxno=1145899
034020.KS|gas|미국 빅테크(비공개)|order|2026-03|380MW급 가스터빈 7기 공급 계약. 2029년 5월부터 매달 1기씩 보낸다. 상대가 xAI라는 것은 업계 추정이다.|https://v.daum.net/v/20260308151508856
373220.KS|ess|글로벌 빅테크(비공개)|order|2026-11|빅테크와 저장장치 직접 공급 계약을 처음 맺었다. 금액은 공개되지 않았다.|https://www.newsway.co.kr/news/view?ud=2026110316103067567
006400.KS|ess|북미 데이터센터 등|sales|2026-10|AI 데이터센터 수요로 저장장치와 서버 비상전원 배터리 판매가 늘었다.|https://www.sidae.com/article/2026102914012381525
GEV|gas|전력회사·데이터센터|sales|2026-10|3분기 수주 293억 달러(+96%), 수주잔고 1,970억 달러. 고객 대부분은 데이터센터가 아니라 일반 전력회사다.|https://www.sec.gov/Archives/edgar/data/0001996810/000199681026000162/gevpressrelease3q26.htm
BE|fuel|데이터센터 등|sales|2026-10|3분기 매출 12.4억 달러(+138%)로 분기 최대. 연간 전망을 44~46억 달러로 올렸다.|https://www.sec.gov/Archives/edgar/data/0001664703/000162828026066890/ex991_q326financialresults.htm
CAT|fuel|데이터센터|sales|2026-10|수주잔고가 약 780억 달러로 1년 전의 두 배에 가깝다. 대형 엔진 주문을 2029년분까지 받고 있다.|https://www.utilitydive.com/news/caterpillar-posts-highest-sales-quarter-ever-data-centers-q3-2026/873586/
VST|nuke|메타|order|2026-01|20년 전력 판매 계약 2.6GW. 가동 원전의 공급은 2026년 말부터 시작한다.|https://www.utilitydive.com/news/meta-nuclear-deal-oklo-vistra-terrapower-ai-data-centers/809215/
VST|nuke|아마존·X에너지|plan|2026-12|비버밸리 원전 옆에 소형원전 12기를 짓는 개발 협약. 타당성이 확인된 뒤에야 구매 계약을 맺는다.|https://www.sec.gov/Archives/edgar/data/0001692819/000114036126048913/ef20088225_ex99-1.htm
OKLO|nuke|메타|plan|2026-01|오하이오 1.2GW 단지를 함께 추진한다. 아직 상업 운전하는 원자로가 없다.|https://www.utilitydive.com/news/meta-nuclear-deal-oklo-vistra-terrapower-ai-data-centers/809215/
TLN|nuke|아마존|order|2025-06|서스퀘해나 원전 전기 1.92GW를 17년 동안 공급하는 계약.|https://enkiai.com/nuclear/aws-data-center-talen-energy/
ETN|swg|데이터센터 등|sales|2026-12|3분기 매출이 사상 최대이고 전기 사업 주문과 수주잔고가 늘었다. 데이터센터 몫은 따로 밝히지 않았다.|https://www.fool.com/investing/2026/12/20/didn-t-get-anthropic-shares-at-usd74-3-industrial-stocks-that-get-paid-every-time-it-spends-a-dollar-on-data-centers/
""")

# ── 2층 칩 ───────────────────────────────────────────────────────────
_P2 = _parts("""
gpu|AI 연산칩|학습과 추론을 맡는 칩. 이 층의 값 대부분이 여기서 정해진다.|고객이 직접 만드는 맞춤칩이 얼마나 가져가는지 볼 것.|854231
asic|맞춤칩|구글·메타·앤트로픽처럼 큰 고객이 자기 일에 맞춰 만드는 칩.|고객이 몇 곳뿐이라 한 곳의 계획 변경이 크다.|
eda|설계 도구·설계자산|칩을 그리는 소프트웨어와 부품 설계도.|칩 종류가 늘수록 팔린다. 수출 규제에 민감하다.|
hbm|HBM·메모리|연산칩 옆에 쌓는 고속 메모리와 서버용 메모리.|장기 공급 계약의 물량과 값. 값이 오르는 국면의 끝을 가장 먼저 볼 것.|854232
fab|파운드리|설계한 칩을 대신 만드는 공장.|최첨단은 사실상 한 회사다. 2등 회사는 수율과 고객 이름이 핵심.|
pkg|첨단 패키징|연산칩과 메모리를 한 판 위에 붙이는 공정. 몇 년째 병목이다.|증설 속도와 외주 비중.|
sub|반도체 기판|칩과 메인보드를 잇는 고층 기판.|유리섬유 같은 소재가 모자라면 함께 막힌다.|
eqp|전공정 장비|웨이퍼 위에 회로를 만드는 장비.|메모리 회사의 증설 계획에 따라 움직인다.|848620
bond|접합·절단 장비|칩을 쌓고 붙이고 자르는 장비. 하이브리드 본딩이 다음 전환점.|고객 한두 곳에 매출이 몰린다. 새 공정이 늦어지면 교체도 늦다.|
test|검사 장비·소켓|완성된 칩을 걸러 낸다. 칩이 비쌀수록 검사가 길어진다.|소모품(소켓) 비중이 높을수록 매출이 꾸준하다.|
mat|소재·웨이퍼|웨이퍼·특수 가스·연마재.|가동률이 오르면 바로 늘지만 단가 협상력은 약하다.|381800
""")
_C2 = _cos("""
000660.KS|SK하이닉스|SK hynix;SK Hynix|hbm|HBM 1위
005930.KS|삼성전자|Samsung|hbm fab|메모리·파운드리
042700.KS|한미반도체|Hanmi Semiconductor|bond|열압착 본더
489790.KS|한화비전|Hanwha Vision;한화세미텍;Hanwha Semitech|bond|자회사 한화세미텍이 본더 생산
089030.KQ|테크윙|Techwing|test|메모리 검사 핸들러
058470.KQ|리노공업|Leeno|test|검사용 핀·소켓
095340.KQ|ISC|ISC|test|실리콘 러버 소켓
232140.KQ|와이씨|YC Corp|test|메모리 웨이퍼 검사
003160.KS|디아이|DI Corp|test|번인 검사
140860.KQ|파크시스템스|Park Systems|test|원자현미경 계측
240810.KQ|원익IPS|Wonik IPS|eqp|증착·식각
036930.KQ|주성엔지니어링|Jusung|eqp|원자층 증착
084370.KQ|유진테크|Eugene Tech|eqp|박막 증착
319660.KQ|피에스케이|PSK|eqp|감광막 제거
031980.KQ|피에스케이홀딩스|PSK Holdings|bond|패키징용 리플로·세정
403870.KQ|HPSP|HPSP|eqp|고압 수소 어닐링
039030.KQ|이오테크닉스|EO Technics|bond eqp|레이저 어닐링·절단
357780.KQ|솔브레인|Soulbrain|mat|식각액·연마재
005290.KQ|동진쎄미켐|Dongjin|mat|감광액
014680.KS|한솔케미칼|Hansol Chemical|mat|과산화수소·전구체
353200.KS|대덕전자|Daeduck|sub|반도체 기판
009150.KS|삼성전기|Samsung Electro-Mechanics|sub|서버용 고층 기판
222800.KQ|심텍|Simmtech|sub|메모리 기판
067310.KQ|하나마이크론|Hana Micron|pkg|패키징·검사 외주
036540.KQ|SFA반도체|SFA Semicon|pkg|패키징 외주
399720.KQ|가온칩스|GAONCHIPS|asic|삼성 파운드리 설계 협력
200710.KQ|에이디테크놀로지|ADTechnology|asic|맞춤칩 설계 협력
394280.KQ|오픈엣지테크놀로지|OPENEDGES|eda|메모리 연결 설계자산
432720.KQ|퀄리타스반도체|Qualitas|eda|고속 연결 설계자산
NVDA|엔비디아|NVIDIA|gpu|AI 연산칩 1위
AMD|AMD|Advanced Micro Devices|gpu|인스팅트 연산칩
INTC|인텔|Intel|gpu fab|서버 CPU·파운드리
AVGO|브로드컴|Broadcom|asic|맞춤칩·연결칩
MRVL|마벨|Marvell|asic|맞춤칩·광 연결칩
ALAB|아스테라 랩스|Astera Labs|asic|서버 안 연결칩
QCOM|퀄컴|Qualcomm|gpu|기기용·추론용 칩
ARM|Arm|Arm Holdings|eda|CPU 설계자산
SNPS|시높시스|Synopsys|eda|설계 소프트웨어
CDNS|케이던스|Cadence|eda|설계 소프트웨어
MU|마이크론|Micron|hbm|HBM·D램·낸드
SNDK|샌디스크|Sandisk|hbm|낸드 저장장치
AMAT|어플라이드 머티리얼즈|Applied Materials|eqp|증착·패키징 장비
LRCX|램리서치|Lam Research|eqp|식각·증착
KLAC|KLA|KLA|test|공정 검사
TER|테라다인|Teradyne|test|칩 검사 장비
ONTO|온토 이노베이션|Onto Innovation|test|패키징 검사
FORM|폼팩터|FormFactor|test|프로브 카드
AMKR|앰코|Amkor|pkg|패키징 외주
KLIC|쿨리케앤소파|Kulicke|bond|본더
ENTG|엔테그리스|Entegris|mat|공정 소재
ASML.AS|ASML|ASML|eqp|극자외선 노광기
ASM.AS|ASM 인터내셔널|ASM International|eqp|원자층 증착
BESI.AS|베시|BE Semiconductor;Besi|bond|하이브리드 본더
8035.T|도쿄일렉트론|東京エレクトロン;Tokyo Electron|eqp|도포·식각
6857.T|어드반테스트|アドバンテスト;Advantest|test|AI 칩 검사 장비
6146.T|디스코|ディスコ;Disco|bond|절단·연마
7735.T|스크린|SCREEN|eqp|세정
4063.T|신에쓰화학|信越化学;Shin-Etsu|mat|웨이퍼
4062.T|이비덴|イビデン;Ibiden|sub|AI 칩용 기판
2330.TW|TSMC|台積電;Taiwan Semiconductor|fab pkg|파운드리·패키징 1위
3711.TW|ASE|日月光;ASE Technology|pkg|패키징 외주 1위
2454.TW|미디어텍|聯發科;MediaTek|asic|맞춤칩 진출
3661.TW|알칩|世芯;Alchip|asic|맞춤칩 설계
3443.TW|GUC|創意;Global Unichip|asic|맞춤칩 설계
3037.TW|유니마이크론|欣興;Unimicron|sub|고층 기판
2408.TW|난야테크|南亞科;Nanya|hbm|D램
0981.HK|SMIC|SMIC;中芯|fab|중국 파운드리
688256.SS|캠브리콘|Cambricon;寒武纪|gpu|중국 AI칩
688041.SS|하이곤|Hygon;海光|gpu|중국 서버용 CPU·AI칩
600584.SS|JCET|장전과기;长电科技|pkg|중국 최대 후공정
6239.TW|파워텍|Powertech;力成|pkg|메모리 패키징·검사
8046.TW|난야PCB|Nan Ya PCB;南電|sub|AI칩용 패키지 기판
3189.TW|킨서스|Kinsus;景碩|sub|AI칩용 패키지 기판
""")
_L2 = _claims("""
000660.KS|hbm|엔비디아 등|sales|2026-10|3분기 매출 104.6조원으로 분기 첫 100조원. HBM4 양산 출하를 시작했고 2027~28년 생산능력의 절반 이상을 장기 계약으로 채웠다.|https://news.skhynix.co.kr/q3-2026-business-results/
005930.KS|hbm|대형 고객사들|sales|2026-10|HBM4 매출이 전 분기의 세 배를 넘었고 HBM 매출의 약 60%다. 2027년 HBM 물량은 다 팔렸다.|https://www.hankyung.com/article/2026102944281
005930.KS|fab|테슬라|order|2026-12|AI5·AI6 칩을 2나노로 만든다. 미국 테일러 공장 생산은 2027년 하반기부터라 매출은 그 뒤다.|https://www.asiatime.co.kr/article/20261211500135
005930.KS|fab|앤트로픽|test|2026-07|앤트로픽 AI 칩을 2나노로 만들 준비에 들어갔다는 보도. 회사가 확정하지 않았다.|https://www.hankyung.com/article/2026070349191
042700.KS|bond|삼성전기|order|2026-10|AI 반도체 기판용 장비 245억원 공급 계약. 기간은 2027년 12월까지다.|https://newspim.com/news/view/20261006000277
NVDA|gpu|클라우드 회사들|sales|2026-11|8~10월 매출 1,158억 달러(+103%), 데이터센터가 1,076억 달러. 베라 루빈 출하를 시작했다.|https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-third-quarter-fiscal-2027
AVGO|asic|구글·앤트로픽·오픈AI·메타|sales|2026-12|8~10월 AI 칩 매출 223억 달러(+245%). 2027 회계연도 AI 매출 전망을 1,250억 달러로 올렸다. 두 고객의 칩 임대를 보증하는 부담이 있다.|https://news.sulat.com/2026/12/14/broadcom-custom-ai-chips/
MRVL|asic|구글 등|sales|2026-12|분기 매출 31.6억 달러로 사상 최대. 구글 맞춤칩 설계에 새로 들어갔다.|https://finance.yahoo.com/technology/articles/marvell-drops-8-raising-guidance-121531277.html
AMD|gpu|오픈AI 등|order|2026-12|AI 연구소들이 발표한 연산 계약 가운데 AMD 칩이 8GW(약 18%)로 집계됐다(JP모건).|https://longbridge.com/en/news/309753143
MU|hbm|엔비디아 등|order|2026-12|2027년 HBM 물량을 값과 수량까지 정해 다 팔았다고 밝혔다.|https://convergedigest.com/micron-2027-hbm-sold-out-memory-constraints-2028/
2330.TW|fab|엔비디아·애플 등|sales|2026-10|3분기 매출 467억 달러. AI와 서버를 담은 고성능 부문이 약 68%다.|https://www.sec.gov/Archives/edgar/data/0001046179/000104617926000726/a3q26e_withguidancexfinal.htm
2330.TW|pkg|엔비디아·브로드컴 등|sales|2026-10|AI 칩용 패키징(CoWoS) 물량이 2027년까지 예약됐다고 알려졌다.|https://startupfortune.com/tsmc-is-set-to-post-a-sixth-straight-record-quarter-on-ai-chip-demand/
ASML.AS|eqp|칩 제조사들|sales|2026-10|3분기 매출 117억 유로(+56%)로 사상 최대. 고객이 원하는 만큼 다 만들지 못한다고 밝혔다.|https://www.stocktitan.net/articles/asml-q3-2026-earnings-ai-chip-machine-demand
""")

# ── 3층 인프라 ────────────────────────────────────────────────────────
_P3 = _parts("""
cloud|대형 클라우드|데이터센터를 지어 빌려주는 가장 큰 손. 이 회사들의 투자가 1~3층 매출이다.|투자 증가율이 꺾이는 때. 감가상각이 이익을 누르는 속도.|
neo|AI 전문 클라우드|연산칩만 모아 빌려주는 신생 회사.|빚으로 짓는다. 수주잔고보다 실제 가동과 이자 부담을 볼 것.|
dc|데이터센터 건설·임대|땅·전기·건물을 갖추고 빌려준다.|전기를 확보한 땅이 자산이다. 전력 연결 날짜를 볼 것.|
server|AI 서버 조립|칩을 받아 서버와 랙으로 만든다.|매출은 크게 늘지만 이익률이 얇다.|847150 847180
pcb|서버 기판·수동부품|고층 회로기판과 적층세라믹콘덴서.|AI 서버 한 대에 들어가는 양이 일반 서버의 몇 배다.|853400 853224
conn|커넥터·랙 부품|고속 케이블·커넥터·랙 구조물.|구리에서 광으로 바뀌는 시점이 위험이자 기회다.|854442
stor|저장장치|학습 자료와 결과를 담는 하드디스크·저장 시스템.|공급사가 적어 값이 오를 때 이익이 크게 는다.|
net|네트워크 장비|수만 개 칩을 하나로 묶는 스위치.|엔비디아가 자기 장비를 같이 팔아 경쟁이 세다.|851762
opt|광통신|칩 사이를 빛으로 잇는다. 스위치 안으로 들어오는 중이다.|기술이 바뀌는 때라 승자가 달라질 수 있다.|854470
power|서버 전원|들어온 전기를 칩이 쓰는 전압으로 바꾼다.|800V 직류로 바뀌면 부품 구성이 달라진다.|850440
cool|냉각|공기로는 모자라 액체로 식힌다.|한 번 들어가면 유지보수가 따라온다. 증설 비용으로 이익률이 눌리는지 볼 것.|841869
""")
_C3 = _cos("""
066570.KS|LG전자|LG Electronics|cool|데이터센터 칠러
009150.KS|삼성전기|Samsung Electro-Mechanics|pcb|서버용 적층세라믹콘덴서
007660.KS|이수페타시스|Isu Petasys;ISU PETASYS|pcb|초고다층 기판
000150.KS|두산|Doosan|pcb|동박적층판(전자BG)
007810.KS|코리아써키트|Korea Circuit|pcb|회로기판
356860.KQ|티엘비|TLB|pcb|메모리 모듈 기판
018260.KS|삼성SDS|Samsung SDS;삼성에스디에스|cloud dc|기업 클라우드·데이터센터
064400.KS|LG씨엔에스|LG CNS;LG씨엔에스|dc cloud|데이터센터 구축·운영
017670.KS|SK텔레콤|SK Telecom;SKT|dc|AI 데이터센터
030200.KS|KT|KT Corp;케이티|dc cloud|데이터센터·클라우드
032640.KS|LG유플러스|LG Uplus|dc|데이터센터 임대
035420.KS|네이버|NAVER;Naver|cloud|네이버클라우드
093320.KQ|케이아이엔엑스|KINX|dc|데이터센터 임대
083450.KQ|GST|Global Standard Technology|cool|액침·칠러
053080.KQ|케이엔솔|KNSOL|cool|공조·액침냉각
010170.KQ|대한광통신|Taihan Fiberoptics|opt|광섬유
138080.KQ|오이솔루션|OE Solutions|opt|광송수신기
MSFT|마이크로소프트|Microsoft|cloud|애저
GOOGL|알파벳|Alphabet;Google|cloud|구글 클라우드
AMZN|아마존|Amazon|cloud|AWS
ORCL|오라클|Oracle|cloud|오라클 클라우드
META|메타|Meta Platforms;Meta|cloud|자체 데이터센터
CRWV|코어위브|CoreWeave|neo|AI 전문 클라우드
NBIS|네비우스|Nebius|neo|AI 전문 클라우드
IREN|아이렌|IREN|neo dc|채굴에서 AI 클라우드로 전환
APLD|어플라이드 디지털|Applied Digital|dc|AI 데이터센터 임대
WULF|테라울프|TeraWulf|dc|AI 데이터센터 임대
CIFR|사이퍼|Cipher|dc|AI 데이터센터 임대
EQIX|에퀴닉스|Equinix|dc|데이터센터 리츠
DLR|디지털 리얼티|Digital Realty|dc|데이터센터 리츠
FIX|컴포트시스템즈|Comfort Systems|dc|데이터센터 설비 공사
EME|엠코 그룹|EMCOR|dc|전기·기계 공사
DELL|델|Dell|server|AI 서버
HPE|HPE|Hewlett Packard Enterprise|server net|서버·네트워크
SMCI|슈퍼마이크로|Super Micro;Supermicro|server|AI 서버
JBL|자빌|Jabil|server|위탁 생산
CLS|셀레스티카|Celestica|server net|맞춤 서버·스위치
FLEX|플렉스|Flex Ltd|server power|위탁 생산·전원
ANET|아리스타|Arista|net|데이터센터 스위치
CSCO|시스코|Cisco|net|네트워크 장비
CRDO|크레도|Credo|conn net|고속 케이블
APH|암페놀|Amphenol|conn|커넥터
TEL|TE 커넥티비티|TE Connectivity|conn|커넥터
LITE|루멘텀|Lumentum|opt|레이저·광 스위치
COHR|코히런트|Coherent|opt|광 송수신기
AAOI|어플라이드 옵토|Applied Optoelectronics|opt|광 송수신기
CIEN|시에나|Ciena|opt|광 전송 장비
GLW|코닝|Corning|opt|광섬유
VRT|버티브|Vertiv|cool power|냉각·전원
MOD|모다인|Modine|cool|데이터센터 냉각
TT|트레인|Trane|cool|칠러
NVT|엔벤트|nVent|cool|액체 냉각 부품
AAON|에이온|AAON|cool|공조·액체 냉각
MPWR|모놀리식 파워|Monolithic Power|power|전력 반도체
VICR|바이코|Vicor|power|전원 모듈
STX|시게이트|Seagate|stor|하드디스크
WDC|웨스턴디지털|Western Digital|stor|하드디스크
P|에버퓨어(옛 퓨어스토리지)|Everpure;Pure Storage|stor|플래시 저장 시스템
5803.T|후지쿠라|フジクラ;Fujikura|opt|광섬유·커넥터
6981.T|무라타|村田;Murata|pcb|적층세라믹콘덴서
6367.T|다이킨|ダイキン;Daikin|cool|칠러
9984.T|소프트뱅크그룹|ソフトバンク;SoftBank|dc|스타게이트 투자
2317.TW|폭스콘(훙하이)|鴻海;Foxconn;Hon Hai|server|AI 서버 최대 조립사
2382.TW|콴타|廣達;Quanta|server|AI 서버
3231.TW|위스트론|緯創;Wistron|server|AI 서버
6669.TW|위윈|緯穎;Wiwynn|server|클라우드용 맞춤 서버
2308.TW|델타일렉트로닉스|台達電;Delta Electronics|power cool|서버 전원·냉각
2301.TW|라이트온|光寶;Lite-On|power|서버 전원
3017.TW|AVC|奇鋐;Asia Vital|cool|액체 냉각판
3324.TWO|오라스|雙鴻;Auras|cool|액체 냉각판
2383.TW|엘리트머티리얼(EMC)|台光電;Elite Material|pcb|동박적층판
2368.TW|골드서킷(金像電)|金像電;Gold Circuit|pcb|서버 기판
2059.TW|킹슬라이드|川湖;King Slide|conn|서버 레일
2345.TW|액톤|智邦;Accton|net|맞춤 스위치
300308.SZ|이노라이트|Innolight;中际旭创|opt|광 송수신기
SNDK|샌디스크|Sandisk;SanDisk|stor|낸드·SSD
005930.KS|삼성전자|Samsung Electronics|stor|서버 SSD
000660.KS|SK하이닉스|SK hynix;Solidigm|stor|서버 SSD(솔리다임)
NTAP|넷앱|NetApp|stor|저장장치
3665.TW|비즈링크|BizLink;貿聯|conn|서버용 고속 케이블
3533.TW|로테스|LOTES;嘉澤|conn|서버 소켓·커넥터
""")
_L3 = _claims("""
066570.KS|cool|에어컨트롤콘셉트(북미)|order|2026-10|북미 AI 데이터센터 5GW 냉각을 나눠 공급하는 장기 계약. 미국에 칠러 공장을 짓는다.|https://www.webeconomy.co.kr/news/articleView.html?idxno=2325131
066570.KS|cool|AI 데이터센터들|order|2026-10|냉각 사업 누적 수주가 3조원을 넘었다. 한 분기 만에 2.4조원 넘게 늘었다.|https://m.news.nate.com/view/20261028n26068
009150.KS|pcb|글로벌 대형 기업(비공개)|order|2026-11|AI 서버용 적층세라믹콘덴서 약 8,793억원 공급 계약. 기간은 2026년 12월부터 1년이다.|https://www.smartbizn.com/news/articleView.html?idxno=158045
007660.KS|pcb|자체 증설|plan|2026-11|대구에 초고다층 기판 공장을 짓는 5,000억원 투자협약. 시설투자 공시 전이라 금액은 바뀔 수 있다.|https://www.vlsi.kr/ko/supply-chain-check-2026-11-03-ko/
064400.KS|dc|데이터센터 고객|sales|2026-10|3분기 AI·클라우드 매출 9,615억원(+9.3%). 삼송 AI 데이터센터 구축·운영이 이끌었다.|https://www.ddaily.co.kr/page/view/2026103015275815795
018260.KS|cloud|기업 고객|sales|2026-10|3분기 클라우드 매출 7,961억원(+18%). 별도 기준 이익은 줄었다.|https://zdnet.co.kr/view/?no=20261030170347
017670.KS|dc|기업 고객|sales|2026-11|3분기 AI 데이터센터 매출 1,261억원(전년비 +6.2%, 전 분기비 −7.4%).|https://newsway.co.kr/news/view?ud=2026110417321939373
MSFT|cloud|기업·AI 회사|sales|2026-11|3분기 애저 매출이 48% 늘었다.|https://www.globenewswire.com/news-release/2026/11/18/3405919/0/en/cloud-computing-market-to-reach-usd-5-946-84-billion-by-2035-as-ai-workloads-drive-record-growth-and-backlogs-at-aws-microsoft-google-and-oracle.html
GOOGL|cloud|기업·AI 회사|sales|2026-11|3분기 구글 클라우드 매출 307억 달러로 두 배 넘게 늘었고 수주잔고는 5,610억 달러다.|https://www.globenewswire.com/news-release/2026/11/18/3405919/0/en/cloud-computing-market-to-reach-usd-5-946-84-billion-by-2035-as-ai-workloads-drive-record-growth-and-backlogs-at-aws-microsoft-google-and-oracle.html
AMZN|cloud|기업·AI 회사|sales|2026-11|3분기 AWS 매출 460억 달러(+39%), 수주잔고 5,780억 달러다.|https://www.globenewswire.com/news-release/2026/11/18/3405919/0/en/cloud-computing-market-to-reach-usd-5-946-84-billion-by-2035-as-ai-workloads-drive-record-growth-and-backlogs-at-aws-microsoft-google-and-oracle.html
ORCL|cloud|AI 회사 등|order|2026-11|수주잔고 6,640억 달러. AI 말고 데이터베이스·업무 소프트웨어 계약도 들어 있다.|https://www.globenewswire.com/news-release/2026/11/18/3405919/0/en/cloud-computing-market-to-reach-usd-5-946-84-billion-by-2035-as-ai-workloads-drive-record-growth-and-backlogs-at-aws-microsoft-google-and-oracle.html
CRWV|neo|AI 회사·빅테크|sales|2026-11|수주잔고 1,325억 달러(+138%). 차입금도 크게 늘어 이자 부담을 같이 봐야 한다.|https://www.sec.gov/Archives/edgar/data/0001769628/000176962826000461/coreweave3q26earningspress.htm
NBIS|neo|마이크로소프트|order|2026-11|마이크로소프트 물량을 짓고 있으나 뉴저지 전력 연결이 늦어 납품이 밀렸다.|https://www.kucoin.com/news/flash/new-cloud-big-three-q3-earnings-reveal-delivery-challenges-despite-strong-demand
DELL|server|기업·AI 클라우드|sales|2026-11|8~10월 AI 서버 주문 602억 달러, 수주잔고 1,323억 달러로 사상 최대다.|https://247wallst.com/investing/2026/11/25/super-micro-falls-7-despite-dells-record-ai-server-backlog-dell-drops-7-as-barclays-cuts-target-to-344-hewlett-packard-enterprise-slides-4/
SMCI|server|AI 클라우드 등|order|2026-08|새 주문이 600억 달러를 넘었다고 밝혔다.|https://finance.biggo.com/news/f9502ae8-1626-4ab8-9a52-22978de70c34
LITE|opt|클라우드·장비 회사|sales|2026-08|AI 수요로 7~9월 매출 전망 중간값을 12.5억 달러로 제시했다.|https://www.sec.gov/Archives/edgar/data/0001633978/000162828026055726/lite_ex991xq4fy26.htm
VRT|cool|데이터센터|sales|2026-10|3분기 매출 43억 달러(+61%). 주문이 두 배 넘게 늘었지만 금액은 더 이상 공개하지 않는다.|https://ceoeconomy.com/article/vertiv-q3-2026-orders-double
MOD|cool|데이터센터|sales|2026-11|데이터센터 매출 4.4억 달러(+95%). 매출총이익률은 4.7%p 떨어졌다.|https://voltgridnews.com/story/data-center-cooling-q3-aaon-basx-sales-218-modine-unit-95
TT|cool|데이터센터 등|sales|2026-11|3분기 매출 67.6억 달러(+18%), 수주잔고 125억 달러(+73%).|https://hashflops.io/research/data-center-thermal-electrical-leaders/
2317.TW|server|엔비디아·클라우드 회사|sales|2026-11|3분기 매출 3.03조 대만달러(+47%).|https://www.moneyweekly.com.tw/ArticleData/Info/article/261773/
2382.TW|server|클라우드 회사|sales|2026-10|3분기 매출이 처음 1.1조 대만달러를 넘었다. 베라 루빈 서버는 2027년 1분기에 본격 출하한다.|https://statementdog.com/news/17848
""")

# ── 4층 모델 ─────────────────────────────────────────────────────────
_P4 = _parts("""
front|최첨단 모델|가장 똑똑한 범용 모델을 만드는 몇 곳. 비상장(오픈AI·xAI)은 상장 투자사로 간접 투자한다.|연환산 매출은 회사마다 계산법이 다르다. 연산 비용을 뺀 이익을 볼 것.|
open|공개 모델|누구나 받아 쓰는 모델. 값을 끌어내린다.|모델 자체보다 클라우드·칩을 팔기 위한 경우가 많다.|
kor|한국·지역 모델|자국어와 보안 때문에 나라마다 키우는 모델.|정부 사업비와 실제 고객 매출을 구분할 것.|
dev|기기 안 모델|휴대폰·자동차에서 직접 도는 작은 모델과 압축 기술.|칩 회사의 채택 여부가 매출을 정한다.|
media|음성·영상 모델|목소리·영상·음악을 만들고 알아듣는 모델.|저작권 소송과 대형 모델의 흡수가 위험이다.|
sci|과학·산업 모델|신약·날씨·로봇처럼 한 분야에 맞춘 모델.|논문 성과가 매출로 바뀌는 데 오래 걸린다.|
data|학습 데이터|모델을 가르치는 자료를 모으고 다듬는다.|고객이 몇 곳뿐이고 자동화로 단가가 내려간다.|
tool|데이터·운영 도구|모델에 기업 자료를 잇고 돌아가는지 지켜보는 소프트웨어.|사용량 과금이라 AI 사용이 늘면 바로 매출이 된다.|
""")
_C4 = _cos("""
035420.KS|네이버|NAVER;Naver|kor|하이퍼클로바X
035720.KS|카카오|Kakao|kor dev|카나나 모델
017670.KS|SK텔레콤|SK Telecom;SKT|kor|에이닷엑스 모델
003550.KS|LG|LG AI;엑사원;EXAONE|kor|LG AI연구원 엑사원
030200.KS|KT|KT Corp;케이티|kor|믿음 모델
304100.KQ|솔트룩스|Saltlux|kor data|루시아 모델
402030.KQ|코난테크놀로지|Konan Technology|kor|코난 LLM
377480.KQ|마음AI|Maum.AI|media kor|음성·산업 모델
108860.KQ|셀바스AI|SELVAS AI|media|음성 인식·합성
300080.KQ|플리토|Flitto|data|언어 데이터
355390.KQ|크라우드웍스|Crowdworks|data|학습 데이터
486990.KQ|노타|Nota|dev|모델 압축
ANT|앤트로픽|Anthropic|front|클로드
GOOGL|알파벳|Alphabet;Google|front media sci|제미나이
MSFT|마이크로소프트|Microsoft|front|오픈AI 지분·자체 모델
META|메타|Meta Platforms;Meta|open front|라마 등
NVDA|엔비디아|NVIDIA|open sci|네모트론·산업 모델
AMZN|아마존|Amazon|front|노바·앤트로픽 지분
AAPL|애플|Apple|dev|기기 안 모델
INOD|이노데이터|Innodata|data|학습 데이터
RDDT|레딧|Reddit|data|대화 자료 사용 계약
SNOW|스노우플레이크|Snowflake|tool|기업 데이터
DDOG|데이터독|Datadog|tool|운영 감시
MDB|몽고DB|MongoDB|tool|데이터베이스
NET|클라우드플레어|Cloudflare|tool|추론·연결망
ESTC|엘라스틱|Elastic|tool|검색·벡터 저장
9984.T|소프트뱅크그룹|ソフトバンク;SoftBank|front|오픈AI 지분
9432.T|NTT|NTT;日本電信電話|kor|쓰즈미 모델
9988.HK|알리바바|Alibaba;阿里巴巴|open|큐원
9888.HK|바이두|Baidu;百度|front|어니
0700.HK|텐센트|Tencent;腾讯|open|훈위안
2513.HK|즈푸AI|Zhipu;智谱|open|GLM 모델
0100.HK|미니맥스|MiniMax|open media|영상·언어 모델
""")
_L4 = _claims("""
ANT|front|기업·개발자|sales|2026-11|10월 말 기준 연환산 매출 810억 달러라고 상장 서류에 적었다. 연환산은 최근 매출을 1년으로 늘린 값이다.|https://www.tikr.com/blog/openai-stalled-near-50-billion-anthropics-run-rate-was-81-billion-and-its-stock-fell-anyway
017670.KS|kor|정부 독자 AI 모델 사업|test|2026-08|2차 평가를 통과해 세 팀 안에 들었다. 2027년 초 두 팀을 뽑는다.|https://view.asiae.co.kr/article/2026081812373144065
003550.KS|kor|정부 독자 AI 모델 사업|test|2026-08|LG AI연구원이 2차 평가를 통과했다. 지주회사 실적에 미치는 몫은 작다.|https://view.asiae.co.kr/article/2026081812122580686
SNOW|tool|기업 고객|sales|2026-12|8~10월 매출 17.4억 달러. 제품 매출 증가율이 45%로 네 분기 연속 빨라졌고 AI 에이전트 제품이 이끌었다.|https://www.benzinga.com/analyst-stock-ratings/price-target/26/12/63852686/snowflake-posts-solid-q3-beat-driven-by-ai-agents-signs-record-3-year-contract
DDOG|tool|AI 회사 850곳|sales|2026-11|3분기 매출 12억 달러(+35%). 4분기 전망은 25~26% 증가로 낮아졌다.|https://247wallst.com/investing/2026/11/04/datadog-tumbles-11-despite-earnings-beat-as-soft-revenue-outlook-weighs-mongodb-slides-3-snowflake-dips/
INOD|data|AI 연구소들|test|2026-11|로봇 학습 자료를 시험 공급하고 있다. 성공하면 2027년 매출 약 700만 달러로 회사가 추산했다.|https://www.sec.gov/Archives/edgar/data/0000903651/000110465926123324/tm2628333d1_ex99-1.htm
""")

# ── 5층 응용 ─────────────────────────────────────────────────────────
_P5 = _parts("""
agw|업무 에이전트|구매·회계·인사 같은 사무를 스스로 처리하는 소프트웨어.|좌석 수로 받던 요금이 일한 양으로 바뀐다. 기존 매출을 깎아 먹는지 볼 것.|
agc|코딩 에이전트|프로그램을 대신 짜는 에이전트. 가장 먼저 큰 매출이 난 분야.|모델 회사가 직접 팔아 중간 회사의 몫이 줄 수 있다.|
ags|고객응대·쇼핑 에이전트|상담·예약·구매를 대신한다.|상담 인력을 얼마나 줄였는지가 실제 효과다.|
sec|에이전트 보안|에이전트에게 신분과 권한을 주고 이상한 행동을 막는다.|에이전트가 늘수록 꼭 필요하다. 아직 전체 매출의 일부다.|
ana|기업 AI 플랫폼|회사 자료 위에서 판단을 돕는 시스템.|도입 상담에서 유료 전환까지 걸리는 시간.|
fin|금융·업종 특화|회계·대출·법률처럼 규칙이 많은 업무.|규제와 책임 문제로 속도가 느리다.|
def|국방·공공|감시·지휘·무인 체계.|예산 일정에 묶이고 계약이 크다.|
ad|광고·추천|AI가 가장 먼저 돈이 된 응용. 광고 효율을 높인다.|광고 경기와 AI 효과를 나눠 볼 것.|
con|콘텐츠·교육·게임|만드는 비용을 줄이고 개인에 맞춘다.|누구나 만들 수 있게 되면 값이 내려간다.|
med|의료·신약|영상 판독·진단·후보 물질 찾기.|허가와 보험 적용이 매출의 문이다.|
auto|자율주행|로보택시와 운전 보조.|운행 대수보다 유료 탑승과 대당 손익을 볼 것.|
robot|로봇·휴머노이드|몸을 가진 AI. 부품별 자료는 휴머노이드 화면에 있다.|시연과 납품을 구분할 것.|842870
""")
_C5 = _cos("""
018260.KS|삼성SDS|Samsung SDS;삼성에스디에스|agw|기업용 에이전트 플랫폼
064400.KS|LG씨엔에스|LG CNS|agw|금융·제조 AI 전환
058970.KQ|엠로|Emro|agw|구매 업무 에이전트
030520.KQ|한글과컴퓨터|Hancom;한컴|agw|문서 AI
041020.KQ|폴라리스오피스|Polaris Office|agw|문서 AI
304100.KQ|솔트룩스|Saltlux|agw|기업·공공 에이전트
035420.KS|네이버|NAVER;Naver|ags ad|쇼핑·검색 에이전트
035720.KS|카카오|Kakao|ags|카카오톡 에이전트
053800.KQ|안랩|AhnLab|sec|보안
263860.KQ|지니언스|Genians|sec|접근 제어
328130.KQ|루닛|Lunit|med|암 영상 판독
338220.KQ|뷰노|VUNO|med|심정지 예측
458870.KQ|씨어스테크놀로지|Seers Technology|med|환자 모니터링
315640.KQ|딥노이드|DEEPNOID|med|영상 판독
475040.KQ|스트라드비젼|STRADVISION|auto|운전 보조 인식 소프트웨어
005380.KS|현대차|Hyundai Motor;현대자동차|auto robot|자율주행·로봇
277810.KQ|레인보우로보틱스|Rainbow Robotics|robot|휴머노이드
079550.KS|LIG넥스원|LIG|def|유도무기·무인 체계
259960.KS|크래프톤|KRAFTON|con|게임 속 AI 캐릭터
CRM|세일즈포스|Salesforce|agw ags|에이전트포스
NOW|서비스나우|ServiceNow|agw|업무 흐름 에이전트
MSFT|마이크로소프트|Microsoft|agw agc|코파일럿
WDAY|워크데이|Workday|agw|인사·재무 에이전트
PATH|유아이패스|UiPath|agw|업무 자동화
ANT|앤트로픽|Anthropic|agc|클로드 코드
GTLB|깃랩|GitLab|agc|개발 도구
TEAM|아틀라시안|Atlassian|agc agw|협업·개발 도구
HUBS|허브스팟|HubSpot|ags|영업·상담 에이전트
TWLO|트윌리오|Twilio|ags|음성·문자 연결
FIVN|파이브나인|Five9|ags|콜센터
SOUN|사운드하운드|SoundHound|ags|음성 주문·상담
SHOP|쇼피파이|Shopify|ags|에이전트 쇼핑 연결
OKTA|옥타|Okta|sec|에이전트 신분 관리
CRWD|크라우드스트라이크|CrowdStrike|sec|보안
PANW|팔로알토 네트웍스|Palo Alto Networks|sec|보안
ZS|지스케일러|Zscaler|sec|접근 보안
PLTR|팔란티어|Palantir|ana def|기업·정부 AI
IBM|IBM|IBM|ana|기업 AI 구축
AI|C3 AI|C3.ai;C3 AI|ana|산업용 AI
SAP.DE|SAP|SAP|agw|업무 소프트웨어
INTU|인튜이트|Intuit|fin|세무·회계
UPST|업스타트|Upstart|fin|대출 심사
BBAI|빅베어AI|BigBear.ai;BigBear|def|국방 분석
APP|앱러빈|AppLovin|ad|광고 엔진
META|메타|Meta Platforms;Meta|ad|광고 추천
GOOGL|알파벳|Alphabet;Google;Waymo|ad auto|광고·웨이모
U|유니티|Unity|ad con|게임 엔진·광고
ADBE|어도비|Adobe|con|이미지·영상 제작
DUOL|듀오링고|Duolingo|con|언어 학습
TEM|템퍼스 AI|Tempus|med|유전체·의료 데이터
RXRX|리커전|Recursion|med|신약 찾기
SDGR|슈뢰딩거|Schrodinger;Schrödinger|med|분자 설계
TSLA|테슬라|Tesla|auto robot|로보택시·옵티머스
PONY|포니AI|Pony.ai;Pony AI|auto|로보택시
WRD|위라이드|WeRide|auto|로보택시
AUR|오로라|Aurora|auto|자율주행 트럭
MBLY|모빌아이|Mobileye|auto|운전 보조
AGLT|어질리티 로보틱스|Agility Robotics|robot|물류 휴머노이드
""")
_L5 = _claims("""
CRM|agw|기업 고객|sales|2026-12|8~10월 매출 116억 달러(+13%), AI 관련 예약이 180% 늘었다. 전 분기에 15억 달러라던 에이전트 연 매출은 이번에 공개하지 않았다.|https://www.businesswire.com/news/home/20261202602810/en/Salesforce-Delivers-Record-Third-Quarter-Fiscal-2027-Results
NOW|agw|기업 고객|order|2026-11|올해 AI 신규 계약 목표를 17억 달러로 올렸다. 매출이 아니라 계약 기준이다.|https://fourweekmba.com/saas-to-ai-agents-tracker/
058970.KQ|agw|GS칼텍스 등|order|2026-12|구매 업무 에이전트 구축을 따냈다. AI 사업이 6건에서 약 17건으로 늘고 수주잔고는 826억원이다.|https://news.nate.com/view/20261221n06947
ANT|agc|개발자·기업|sales|2026-02|클로드 코드 연환산 매출이 25억 달러를 넘었다고 밝혔다.|https://www.mindstudio.ai/blog/claude-code-2-5-billion-annualized-revenue-terminal-tool
MSFT|agc|개발자|sales|2026-04|깃허브 코파일럿 유료 사용자가 470만 명(+75%)이다. 매출은 따로 공개하지 않는다.|https://presenc.ai/research/ai-coding-agent-market-2026
035420.KS|ags|자사 이용자|plan|2026-11|대신 일을 처리하는 개인형 에이전트 앱을 준비하고 있다. AI 투자로 3분기 영업이익은 20.9% 줄었다.|https://zdnet.co.kr/view/?no=20261112182533
035720.KS|ags|자사 이용자|plan|2026-11|카카오톡 에이전트를 실제로 일을 처리하는 쪽으로 바꾼다고 밝혔다.|https://zdnet.co.kr/view/?no=20261112182533
CRWD|sec|기업 고객|sales|2026-11|전체 연 반복 매출 62.6억 달러(+27%). AI·에이전트 보안 제품이 1억 달러를 넘었다.|https://longbridge.com/en/topics/45437932
PANW|sec|기업 800곳|sales|2026-08|AI 보안 제품의 연 반복 매출이 출시 네 분기 만에 1억 달러를 넘었다.|https://finance.yahoo.com/markets/stocks/articles/zacks-analyst-blog-highlights-crowdstrike-122700582.html
OKTA|sec|기업 고객|order|2026-08|에이전트 신분 관리 제품 계약이 수십 건이고 일부는 100만 달러를 넘는다.|https://finance.yahoo.com/technology/ai/articles/oktas-agent-identity-platform-capture-131000033.html
PLTR|ana|미국 기업·정부|sales|2026-11|3분기 매출 23.1억 달러(+96%). 미국 기업 매출이 9.8억 달러로 정부 매출을 처음 넘었다.|https://sec-api.io/insights/palantir-pltr-q3-2026-earnings-us-commercial-overtakes-us-government-sec-filing-analysis
APP|ad|광고주|sales|2026-11|3분기 매출 약 21.8억 달러(+55%). AI 광고 엔진이 설치당 매출을 끌어올렸다.|https://koreainvestinsights.substack.com/p/applovins-revenue-rose-55-on-2-more
U|ad|게임 회사|sales|2026-11|3분기 매출 약 6.2억 달러(+32%). AI 광고 '벡터' 매출이 두 배 넘게 늘었다.|https://koreainvestinsights.substack.com/p/applovins-revenue-rose-55-on-2-more
TEM|med|병원·제약사|sales|2026-11|3분기 매출 4.1억 달러(+23%). 순손실이 8,000만 달러에서 1,490만 달러로 줄었다.|https://investors.tempus.com/news/news-details/2026/Tempus-Reports-Third-Quarter-2026-Results/default.aspx
328130.KQ|med|해외 병원·검진 기관|sales|2026-11|3분기 매출 222억원(+13%). 해외 비중이 95%이고 영업손실은 절반으로 줄었다.|https://www.businesspost.co.kr/BP?command=article_view&num=451842
PONY|auto|탑승객·협력사|sales|2026-11|로보택시 서비스 매출이 165% 늘었다. 9월 말 2,768대를 운행한다.|https://www.sec.gov/Archives/edgar/data/0001969302/000110465926129308/tm2629888d1_ex99-1.htm
WRD|auto|탑승객·협력사|sales|2026-11|3분기 매출 3.2억 위안(+88%). 로보택시 매출이 처음 1억 위안을 넘었다.|https://avmarketstrategist.substack.com/p/ponyai-vs-weride-q3-2026-earnings
AGLT|robot|물류·제조 고객|order|2026-11|차세대 디지트에 3억 달러 넘는 다년 주문을 확보했다. 성능 등 조건이 붙어 있다.|https://www.sec.gov/Archives/edgar/data/0002074973/000143774926040038/ex_1059412.htm
""")


def _t(no: int, name: str, emoji: str, parts, cos, claims, *, about: str, word: str, core: str, strong: str, weak: str, kinds, what: str, skip: str) -> Topic:
    return Topic(key=f"ai{no}", emoji=emoji, title=f"AI {no}층 · {name}", short=f"AI {name}", unit="분야", db=f"ai_stack/layer{no}.db", parts=parts, cos=cos, claims=claims,
                 about=re.compile(about, re.I), about_word=word, core=re.compile(core, re.I), strong=re.compile(strong, re.I | re.S), weak=re.compile(weak, re.I), kinds=kinds,
                 what=what, skip=skip, weak_word="관련 계약", quiet_weak=True)


_KR_FIRST = "목표주가·추천 글, 이름에만 AI가 들어간 회사는 빼십시오."
LAYERS: tuple[Layer, ...] = (
    Layer(1, _t(1, "에너지", "⚡", _P1, _C1, _L1, about=_AI, word="AI·데이터센터", core=_AI,
                strong=rf"(?=.*(?:데이터\s*센터|data\s?center))(?=.*(?:{_POWER}))", weak=r"변압기|차단기|배전|개폐기|전력기기|가스\s*터빈|원자력|원전|연료전지|발전용|케이블|에너지저장|\bESS\b|배열회수",
                kinds=(("trafo", r"변압기|리액터"), ("swg", r"배전|차단기|개폐"), ("gas", r"가스\s*터빈|배열회수|복합"), ("nuke", r"원자력|원전"), ("fuel", r"연료전지|엔진"), ("cable", r"케이블|전선"), ("ess", r"저장|ESS|배터리")),
                what="**AI 데이터센터용 전력**(가스터빈·원전 전력계약·연료전지·변압기·배전반·케이블·저장장치) 수주·계약·매출·착공", skip="데이터센터와 상관없는 일반 전력 사업은 빼십시오. " + _KR_FIRST),
          (("만들기", "gas nuke fuel util renew fuelg"), ("보내기", "grid trafo cable"), ("데이터센터 앞", "swg ess")),
          "전기가 없으면 위층이 돌지 않는다. 계약에서 매출까지 몇 년이 걸리는 층이다.",
          ("국내 전력기기 3사가 2026년 3분기에 딴 북미 데이터센터 설비 수주는 약 1.8조원(언론 집계).", "https://www.thedailymoney.com/news/articleView.html?idxno=1145899")),
    Layer(2, _t(2, "칩", "🧠", _P2, _C2, _L2, about=_AI + r"|\bHBM|\bGPU|반도체|semiconductor|半導體|半导体|半導体", word="AI·반도체", core=_AI + r"|\bHBM|\bGPU|CoWoS|accelerator|가속기|하이브리드\s*본딩|hybrid bond",
                strong=r"HBM|AI\s*(?:반도체|가속기|칩)|\bNPU\b|\bGPU\b", weak=r"반도체|본더|웨이퍼|식각|증착|검사\s*장비|테스트\s*핸들러",
                kinds=(("bond", r"본더|본딩|리플로|MSVP|절단"), ("test", r"검사|테스트|핸들러|소켓|프로브"), ("eqp", r"증착|식각|세정|제조\s*장비|반도체\s*장비"), ("sub", r"기판|PCB"), ("asic", r"설계|SoC|ASIC"), ("mat", r"소재|웨이퍼|가스")),
                what="**AI 칩과 HBM**(연산칩·맞춤칩·메모리·파운드리·패키징·장비·검사·기판) 수주·공급 계약·양산·매출", skip="AI와 상관없는 자동차·가전용 칩 소식은 빼십시오. " + _KR_FIRST),
          (("설계", "gpu asic eda"), ("만들기", "hbm fab pkg sub"), ("장비·소재", "eqp bond test mat")),
          "지금 이익이 가장 두꺼운 층이다. 공급이 모자라 값이 오르는 국면이 언제 풀리는지가 핵심이다.",
          ("HBM 매출 점유율(2026년 2분기, 카운터포인트 추정): SK하이닉스 50% · 삼성전자 33% · 마이크론 18%.", "https://siliconanalysts.com/tools/hbm-analysis")),
    Layer(3, _t(3, "인프라", "🏗️", _P3, _C3, _L3, about=_AI + r"|cloud|클라우드|서버|server|伺服器", word="AI·클라우드", core=_AI,
                strong=rf"^(?!.*(?:{_POWER})).*(?:데이터\s*센터|data\s?center|AI\s*서버|\bGPU\b)", weak=r"서버|클라우드|데이터\s*센터|냉각|칠러|액침|광모듈|광케이블|광섬유|인쇄회로|\bPCB\b|\bMLCC\b|적층세라믹",
                kinds=(("cool", r"냉각|칠러|액침|공조"), ("server", r"서버|GPU"), ("opt", r"광"), ("pcb", r"PCB|인쇄회로|MLCC|적층세라믹|동박"), ("dc", r"데이터\s*센터|구축|신축"), ("cloud", r"클라우드")),
                what="**AI 데이터센터 인프라**(클라우드·AI 전문 클라우드·서버·네트워크·광통신·냉각·전원·기판·저장장치·건설) 계약·수주잔고·매출·설비투자", skip="변압기·발전 같은 전력 설비는 다른 층이니 빼십시오. " + _KR_FIRST),
          (("빌려주기", "cloud neo dc"), ("서버 안", "server pcb conn stor"), ("잇기", "net opt"), ("전기·열", "power cool")),
          "빅테크의 투자가 아래 세 층의 매출이 된다. 이 투자가 줄면 모두 같이 준다.",
          ("2026년 설비투자 계획: 아마존 약 2,200억 · 알파벳 1,950~2,050억 · 마이크로소프트 약 1,700억 · 메타 1,350~1,450억 달러.", "https://betafinch.com/blog/big-tech-capex-q3-2026-2027-outlook")),
    Layer(4, _t(4, "모델", "🧬", _P4, _C4, _L4, about=_AI + r"|LLM|언어모델|language model|大模型", word="AI", core=_AI + r"|LLM|언어모델|language model|大模型",
                strong=r"파운데이션\s*모델|\bLLM\b|초거대|언어\s*모델|학습용?\s*데이터", weak=r"인공지능|\bAI\b|음성인식|데이터\s*(?:구축|가공)",
                kinds=(("data", r"데이터"), ("media", r"음성|영상"), ("dev", r"온디바이스|경량"), ("kor", r"모델|LLM|초거대")),
                what="**AI 모델 회사**의 매출·유료 고객·라이선스 계약·정부 사업 선정과 학습 데이터·모델 운영 도구 매출", skip="성능 시험 점수와 새 모델 출시만의 소식은 빼십시오. " + _KR_FIRST),
          (("모델", "front open kor media sci dev"), ("재료·도구", "data tool")),
          "경쟁이 가장 세고 비용도 가장 큰 층이다. 매출이 빠르게 늘어도 이익은 따로 봐야 한다.",
          ("연환산 매출: 앤트로픽 약 810억 달러(2026년 10월 말) · 오픈AI 약 500억 달러(11월 말). 두 회사의 계산법이 달라 바로 견줄 수 없다.", "https://www.tikr.com/blog/openai-stalled-near-50-billion-anthropics-run-rate-was-81-billion-and-its-stock-fell-anyway")),
    Layer(5, _t(5, "응용·에이전트", "🤝", _P5, _C5, _L5, about=_AI + r"|agent|에이전트|autonomous|자율주행|robot|로봇|automation|자동화", word="AI·에이전트", core=_AI + r"|agentic|에이전트|robotaxi|로보택시|자율주행|autonomous|humanoid|휴머노이드",
                strong=r"AI\s*(?:에이전트|솔루션|플랫폼|서비스|시스템)|인공지능\s*(?:에이전트|솔루션|플랫폼|서비스|시스템)|에이전틱", weak=r"인공지능|\bAI\b|자율주행|챗봇|자동화",
                kinds=(("agw", r"업무|구매|ERP|에이전트|행정"), ("ags", r"상담|챗봇|콜센터"), ("sec", r"보안|인증"), ("med", r"의료|병원|판독|진단"), ("auto", r"자율주행"), ("def", r"국방|군|방위|감시"), ("con", r"교육|콘텐츠|게임"), ("ana", r"플랫폼|분석")),
                what="**AI 에이전트와 AI 응용**(업무·코딩·고객응대 에이전트, 에이전트 보안, 기업 AI, 광고, 의료, 자율주행) 유료 매출·도입 계약·고객 수. 에이전트 소식을 가장 먼저", skip="출시·제휴 발표만 있고 돈을 내는 고객이 없는 소식은 plan 으로 적거나 빼십시오. 휴머노이드 부품은 다른 화면에 있으니 빼십시오. " + _KR_FIRST),
          (("AI 에이전트", "agw agc ags sec"), ("기업·공공", "ana fin def"), ("소비자", "ad con"), ("현실 세계", "med auto robot")),
          "젠슨 황은 경제적 이익이 결국 이 층에서 난다고 본다. 아래층 투자가 정당한지도 여기서 갈린다.",
          ("기업용 코딩 에이전트 시장은 2026년 4월 기준 연 98~110억 달러(가트너 추정).", "https://newmarketpitch.com/blogs/news/ai-code-assistant-market-size")),
)
BY_NO = {y.no: y for y in LAYERS}
# 빅테크 설비투자 — (묶음, ((종목, 이름, 트레이딩뷰 기호)…)). 2027-01-01 에 하나하나 물어 이름과 값이 오는 곳만 적었다.
CAPEX_US = (
    ("하이퍼스케일러", (("MSFT", "마이크로소프트", "NASDAQ:MSFT"), ("GOOGL", "알파벳", "NASDAQ:GOOGL"), ("AMZN", "아마존", "NASDAQ:AMZN"), ("META", "메타", "NASDAQ:META"), ("ORCL", "오라클", "NYSE:ORCL"))),
    ("그 밖의 빅테크", (("SPCX", "스페이스X", "NASDAQ:SPCX"), ("TSLA", "테슬라", "NASDAQ:TSLA"), ("NVDA", "엔비디아", "NASDAQ:NVDA"), ("AAPL", "애플", "NASDAQ:AAPL"), ("AKAM", "아카마이", "NASDAQ:AKAM"), ("IBM", "IBM", "NYSE:IBM"))),
    ("AI 클라우드·데이터센터", (("CRWV", "코어위브", "NASDAQ:CRWV"), ("APLD", "어플라이드디지털", "NASDAQ:APLD"), ("EQIX", "에퀴닉스", "NASDAQ:EQIX"), ("CIFR", "사이퍼", "NASDAQ:CIFR"), ("DLR", "디지털리얼티", "NYSE:DLR"), ("WULF", "테라울프", "NASDAQ:WULF"),
                          ("CORZ", "코어사이언티픽", "NASDAQ:CORZ"), ("GLXY", "갤럭시디지털", "NASDAQ:GLXY"), ("HUT", "헛8", "NASDAQ:HUT"))))
CAPEX = tuple((t, n) for _g, xs in CAPEX_US for t, n, _s in xs)
# 미국을 뺀 모든 지역(사용자 2027-01-01 "남미나 중동같은 곳도 다 포함 … 미국제외한 모든곳"). 클라우드 빅테크가 따로 없는 나라는 데이터센터를 짓는 통신사를 넣었다.
# 소프트뱅크(9434)와 티모바일US 는 모회사(소프트뱅크그룹·도이치텔레콤) 숫자에 들어 있어 따로 적지 않는다.
CAPEX_ABROAD = (
    ("중국", (("9988.HK", "알리바바", "HKEX:9988"), ("0700.HK", "텐센트", "HKEX:700"), ("9888.HK", "바이두", "HKEX:9888"), ("9618.HK", "징둥", "HKEX:9618"), ("0941.HK", "차이나모바일", "HKEX:941"), ("0728.HK", "차이나텔레콤", "HKEX:728"), ("0762.HK", "차이나유니콤", "HKEX:762"),
             ("GDS", "GDS(데이터센터)", "NASDAQ:GDS"), ("KC", "킹소프트클라우드", "NASDAQ:KC"))),
    ("한국", (("035420.KS", "네이버", "KRX:035420"), ("035720.KS", "카카오", "KRX:035720"), ("018260.KS", "삼성SDS", "KRX:018260"), ("030200.KS", "KT", "KRX:030200"), ("017670.KS", "SK텔레콤", "KRX:017670"), ("032640.KS", "LG유플러스", "KRX:032640"))),
    ("일본", (("9984.T", "소프트뱅크그룹", "TSE:9984"), ("9432.T", "NTT", "TSE:9432"), ("9433.T", "KDDI", "TSE:9433"), ("4755.T", "라쿠텐", "TSE:4755"), ("3778.T", "사쿠라인터넷", "TSE:3778"))),
    ("대만·동남아", (("2412.TW", "중화텔레콤", "TWSE:2412"), ("Z74.SI", "싱텔", "SGX:Z74"), ("SE", "씨(Sea)", "NYSE:SE"), ("6742.KL", "YTL파워", "MYX:YTLPOWR"), ("DCII.JK", "DCI인도네시아", "IDX:DCII"))),
    ("인도·호주", (("RELIANCE.NS", "릴라이언스", "NSE:RELIANCE"), ("BHARTIARTL.NS", "바르티에어텔", "NSE:BHARTIARTL"), ("IREN", "아이렌", "NASDAQ:IREN"), ("NXT.AX", "넥스트DC", "ASX:NXT"))),
    ("유럽", (("NBIS", "네비우스", "NASDAQ:NBIS"), ("DTE.DE", "도이치텔레콤", "XETR:DTE"), ("ORA.PA", "오랑주", "EURONEXT:ORA"), ("BT-A.L", "BT", "LSE:BT.A"), ("SAP.DE", "SAP", "XETR:SAP"), ("OVH.PA", "OVH클라우드", "EURONEXT:OVH"))),
    ("중동·튀르키예", (("7010.SR", "사우디텔레콤(stc)", "TADAWUL:7010"), ("EAND.AE", "이앤(e&)", "ADX:ETISALAT"), ("DU.AE", "두(du)", "DFM:DU"), ("ORDS.QA", "오레두", "QSE:ORDS"), ("TKC", "투르크셀", "NYSE:TKC"), ("BEZQ.TA", "베제크", "TASE:BEZQ"))),
    ("중남미", (("AMX", "아메리카모빌", "NYSE:AMX"), ("VIV", "텔레포니카브라질", "NYSE:VIV"), ("MELI", "메르카도리브레", "NASDAQ:MELI"))),
    ("아프리카", (("MTN.JO", "MTN", "JSE:MTN"), ("VOD.JO", "보다콤", "JSE:VOD"), ("ETEL.CA", "텔레콤이집트", "EGX:ETEL"))),
    ("캐나다", (("BCE", "벨캐나다", "TSX:BCE"),)))
