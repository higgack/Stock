"""🏦 은행·증권·보험 — 분야·상장사·첫 근거·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

매출에 외환·파생 거래액이 섞이는 업종이라 순이익으로 견준다(`Industry.net`). 수출 통계는 없다.
근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant

PARTS = _parts("""
bnk|은행·금융지주|예금을 받아 빌려주고 그 차이로 번다.|금리가 올라도 예금 이자가 더 오르면 남는 폭(순이자마진)이 준다. 못 받는 돈이 느는지 볼 것.|
reg|지방·인터넷은행|지역 은행과 지점 없는 은행.|지방 건설 대출 부실, 인터넷은행은 대출 규제 안에서 얼마나 크나.|
brk|증권|주식 중개 수수료와 자기 돈 굴리기.|하루 거래대금이 먼저다. 시장이 흔들리면 자기 돈 굴린 손실이 한꺼번에 난다.|
ast|자산운용·사모·벤처|돈을 맡아 굴리고 수수료를 받는 일.|ETF로 돈이 몰리는지, 상장이 다시 열리는지 볼 것.|
ins|생명보험|죽거나 아플 때 주는 보험과 연금.|금리가 오르면 숨통이 트인다. 가진 삼성전자 같은 주식 값에도 흔들린다.|
non|손해보험|자동차·건강·화재 보험.|자동차 보험은 사고율, 건강보험은 병원비가 이익을 정한다.|
crd|카드·결제|카드와 간편결제, 결제 대행.|수수료 인하와 연체율. 스테이블코인이 수수료를 줄일지 볼 것.|
coi|가상자산·스테이블코인|코인 거래소와 원화·달러 코인.|한국은 법이 아직 통과되지 않았다. 누가 발행할 수 있는지가 핵심이다.|
val|주주환원|배당과 자사주 소각.|순이익의 몇 %를 돌려주나. 자본비율 13%가 기준선이다.|
pol|금리·규제|기준금리, 대출 규제, 자본 규제.|한국은행은 2026년에 세 번 올렸다. 다음 결정일을 볼 것.|
""")
BANDS = (("빌려주는 곳", "bnk reg"), ("굴리는 곳", "brk ast"), ("위험을 맡는 곳", "ins non"), ("돈이 오가는 길", "crd coi"), ("판이 바뀌는 곳", "val pol"))

COS = _cos("""
105560.KS|KB금융|KB Financial|bnk val pol|국민은행
055550.KS|신한지주|Shinhan|bnk val|신한은행
086790.KS|하나금융지주|Hana Financial|bnk val|하나은행
316140.KS|우리금융지주|Woori|bnk val|우리은행
024110.KS|기업은행|Industrial Bank of Korea;IBK|bnk|중소기업 대출
138930.KS|BNK금융지주|BNK|reg|부산·경남은행
139130.KS|iM금융지주|iM Financial|reg|iM뱅크
175330.KS|JB금융지주|JB Financial|reg|전북·광주은행
323410.KS|카카오뱅크|KakaoBank|reg coi|인터넷은행
006800.KS|미래에셋증권|Mirae Asset|brk val|해외·투자
071050.KS|한국금융지주|Korea Investment|brk|한국투자증권
005940.KS|NH투자증권|NH Investment|brk|투자은행
016360.KS|삼성증권|Samsung Securities|brk|자산관리
039490.KS|키움증권|Kiwoom|brk|개인 거래 1위
003540.KS|대신증권|Daishin|brk|중개
030610.KS|교보증권|Kyobo|brk|중개
001500.KS|현대차증권|Hyundai Motor Securities|brk|중개
003530.KS|한화투자증권|Hanwha Investment|brk coi|두나무 지분
032830.KS|삼성생명|Samsung Life|ins val|생보 1위
088350.KS|한화생명|Hanwha Life|ins|생보
085620.KS|미래에셋생명|Mirae Asset Life|ins|변액
000810.KS|삼성화재|Samsung Fire|non val|손보 1위
005830.KS|DB손해보험|DB Insurance|non|손보
001450.KS|현대해상|Hyundai Marine|non|손보
138040.KS|메리츠금융지주|Meritz|non brk val|손보·증권
000370.KS|한화손해보험|Hanwha General|non|손보
003690.KS|코리안리|Korean Re|non|재보험
029780.KS|삼성카드|Samsung Card|crd|카드
377300.KS|카카오페이|Kakao Pay|crd coi|간편결제
060250.KQ|NHN KCP|NHN KCP|crd coi|결제 대행
234340.KQ|헥토파이낸셜|Hecto Financial|crd coi|결제 대행
030190.KS|NICE평가정보|NICE Information|crd|신용평가
041190.KQ|우리기술투자|Woori Technology Investment|ast coi|두나무 지분
027360.KQ|아주IB투자|Aju IB|ast|벤처투자
019550.KQ|SBI인베스트먼트|SBI Investment|ast|벤처투자
JPM|JP모건|JPMorgan|bnk brk|미국 1위
BAC|뱅크오브아메리카|Bank of America|bnk|미국 2위
WFC|웰스파고|Wells Fargo|bnk|미국 은행
C|씨티|Citigroup;Citi|bnk brk|글로벌 은행
GS|골드만삭스|Goldman Sachs|brk|투자은행
MS|모건스탠리|Morgan Stanley|brk ast|투자은행·자산관리
BLK|블랙록|BlackRock|ast|운용 1위
KKR|KKR|KKR|ast|사모펀드
SCHW|찰스슈왑|Schwab|brk|개인 증권
V|비자|Visa|crd|카드망
MA|마스터카드|Mastercard|crd|카드망
AXP|아메리칸익스프레스|American Express|crd|카드
PYPL|페이팔|PayPal|crd coi|결제
COIN|코인베이스|Coinbase|coi|코인 거래소
CRCL|서클|Circle|coi|달러 스테이블코인
HOOD|로빈후드|Robinhood|brk coi|개인 거래
BRK-B|버크셔해서웨이|Berkshire|non ast|보험·투자
PGR|프로그레시브|Progressive|non|자동차보험
8306.T|미쓰비시UFJ|MUFG;三菱UFJ|bnk|일본 1위
8316.T|미쓰이스미토모|Sumitomo Mitsui;三井住友|bnk|일본 2위
8766.T|도쿄해상|Tokio Marine;東京海上|non|손보
HSBA.L|HSBC|HSBC|bnk|아시아 은행
SAN.MC|산탄데르|Santander|bnk|스페인 최대 은행
ISP.MI|인테사산파올로|Intesa Sanpaolo|bnk val|이탈리아 최대 은행
DBK.DE|도이체방크|Deutsche Bank|bnk|독일 최대 은행
CS.PA|악사|AXA|ins non|프랑스 보험
MUV2.DE|뮌헨재보험|Munich Re|non|재보험 1위권
ADYEN.AS|아디옌|Adyen|crd|네덜란드 결제
BNP.PA|BNP파리바|BNP Paribas|bnk brk|유로존 1위
UBSG.SW|UBS|UBS|ast brk|자산관리
ALV.DE|알리안츠|Allianz|non ins|보험
601398.SS|공상은행|ICBC;工商银行|bnk|세계 최대 은행
2318.HK|핑안보험|Ping An;平安|ins|보험
006220.KS|제주은행|Jeju Bank|reg|지방은행
MET|메트라이프|MetLife|ins|미국 생명보험
PRU|푸르덴셜파이낸셜|Prudential Financial|ins|미국 생명보험·자산운용
""")

CLAIMS = _claims("""
105560.KS|bnk|가계·기업|sales|2026-10|3분기 순이익이 1조 9,075억원으로 직전 분기보다 4.3% 줄었다. 9월까지는 5조 7,921억원이다.|https://m.etoday.co.kr/news/view/2641876
055550.KS|bnk|가계·기업|sales|2026-10|3분기 순이익이 1조 5,846억원으로 직전 분기보다 12.9% 줄었다.|https://m.etoday.co.kr/news/view/2641876
316140.KS|bnk|가계·기업|sales|2026-10|3분기 순이익이 1조 492억원으로 두 분기 이어 1조원을 넘었다.|https://m.etoday.co.kr/news/view/2641876
105560.KS|val|주주|order|2026-10|3분기 배당을 한 주에 1,167원으로 정했다. 자본비율은 13.80%다.|https://www.issueedico.co.kr/news/article.html?no=38825
039490.KS|brk|개인 투자자|sales|2026-10|3분기 순이익이 2,385억원이다. 하루 거래대금이 직전 분기보다 36.2% 줄었다.|https://newsway.co.kr/news/view?ud=2026103010441965937
006800.KS|brk|투자 자산|sales|2026-11|3분기에 4,056억원 순손실을 냈다. 자기 돈으로 산 자산 값이 내렸다. 9월까지 합치면 2조 5,016억원 흑자다.|https://kr.investing.com/news/transcripts/article-93CH-2171668
071050.KS|brk|개인 투자자|sales|2026-11|한국투자증권 3분기 순이익이 2,818억원으로 56.7% 줄었다.|https://www.g-enews.com/article/Securities/2026/11/202611060855534738923c501012_1
032830.KS|ins|투자 자산|sales|2026-11|9월까지 순이익이 2조 6,859억원으로 26.9% 늘었다. 보험이 아니라 투자가 끌었다.|https://www.fnnews.com/news/202611121606004832
000810.KS|non|가입자|sales|2026-11|9월까지 순이익이 1조 8,655억원으로 4.6% 늘었다. 3분기만 보면 줄었다.|https://www.fnnews.com/news/202611121606004832
005830.KS|non|가입자|sales|2026-11|9월까지 순이익이 1조 5,605억원으로 10.5% 늘었다.|https://www.insnews.co.kr/news/articleView.html?idxno=93816
105560.KS|pol|한국은행|sales|2026-11|기준금리가 3.00%에서 3.25%로 올랐다. 2026년 들어 세 번째다.|https://www.segye.com/newsView/20261127506356
323410.KS|coi|금융당국|plan|2026-08|국민은행·토스뱅크와 함께 원화 스테이블코인 발행사 지분을 15% 넘게 가질 수 있게 해 달라고 건의했다. 법은 아직 통과되지 않았다.|https://www.jemin.com/news/articleView.html?idxno=854903
GS|brk|기관 투자자|sales|2026-10|3분기 매출이 187억 달러로 기대를 크게 넘었다. 주식 거래 수입이 72% 늘었다.|https://fortune.com/2026/10/15/what-jpmorgan-and-bofas-earnings-miss-and-goldmans-tk-blowout-quarter-say-about-the-state-of-the-economy/
JPM|bnk|가계·기업|sales|2026-10|3분기 순이익이 153억 달러로 6% 늘었지만 기대에는 못 미쳤다. 비용이 12% 늘었다.|https://www.cnbc.com/2026/10/13/bank-earnings-live-updates.html
BAC|bnk|가계·기업|sales|2026-10|3분기 순이익이 69억 3,000만 달러로 17% 줄었다. 규제 벌금 12억 달러가 들어갔다.|https://www.cnbc.com/2026/10/14/bank-of-america-bac-q3-2026-earnings.html
""")

PLANTS = (
    Plant("한국", "한국은행 기준금리 결정", "105560.KS", "1월 14일", "예정", "지금 3.25%. 위원들의 6개월 뒤 전망 가운데값은 3.50%"),
    Plant("한국", "디지털자산기본법(원화 스테이블코인) 처리", "323410.KS", "미정", "국회", "은행이 절반 넘게 가진 연합에만 허용할지가 쟁점입니다"),
    Plant("한국", "4대 금융지주 연간 실적과 배당 계획", "055550.KS", "2월", "예정", "해마다 2월 초에 발표합니다"),
)

_W = r"은행|금융|증권|보험|카드|결제|순이익|금리|대출|배당|자사주|거래대금|스테이블코인|가상자산|자산운용|bank|insur|broker|asset management|payment|card|stablecoin|crypto|loan|lending|interest rate|dividend|buyback|trading revenue|银行|保险|証券|銀行|保険"
TOPIC = Topic(
    key="ind_fin", emoji="🏦", title="은행·증권·보험", short="금융", unit="분야", db="industry/fin.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="금융", core=re.compile(_W + r"|NIM|CET1|K-?ICS|IMA|발행어음|연체|charge-off|deposit", re.I),
    strong=re.compile(r"스테이블코인|발행어음|결제\s*(?:서비스|대행|시스템)|가상자산", re.I), weak=re.compile(r"(?!)"),
    kinds=(("coi", r"스테이블코인|가상자산"), ("crd", r"결제|카드"), ("brk", r"발행어음|증권")),
    what="**은행·증권·보험** 분기 순이익, 배당·자사주 소각, 연체·충당금, 거래대금, 새 사업 인가(IMA·발행어음), 금리 결정, 가상자산·스테이블코인 법", skip="증권사 목표가·주가 등락·개별 금융상품 홍보는 빼십시오. 순이익은 분기인지 누적인지 밝히고, 법안은 발의·통과·시행을 가르십시오.", weak_word="용도 미상 계약")

FIN = Industry(
    key="fin", topic=TOPIC, bands=BANDS, page="ind_fin.html", hint="KB금융, 배당, 스테이블코인",
    lead="은행은 이자 폭이 줄어도 이익을 지켜 배당을 늘립니다. 증권은 거래가 줄고 투자 손실이 나 3분기에 크게 흔들렸습니다. 이 화면은 매출 대신 순이익으로 견줍니다.",
    market=("한국은행 기준금리는 2026년 11월 26일 3.25%로 올랐고, 다음 결정은 2027년 1월 14일입니다.", "https://www.segye.com/newsView/20261127506356"),
    says={"sales": r"순이익|순손실|영업이익|매출|수익|배당했|인상|인하|올랐|net income|profit|revenue|earnings|raised|純利益|净利润",
          "order": r"의결|결정|인가|승인|체결|계약|소각|인수|확정|배당|approve|acquir|licen[sc]e|authori[sz]|agree|declare",
          "test": r"심사|신청|협의|검토|추진|건의|시범|review|appl|negotiat|pilot|\bMOU\b"},
    labels={"sales": "실적", "order": "결정·인가", "test": "심사·협의", "plan": "계획·법안", "": "근거 없음"},
    steps="sales=분기 실적이 나왔거나 금리·규제가 시행됐다, order=이사회 의결·인가·계약으로 정해졌다, test=심사·협의·시범 중, plan=법안·건의·전망",
    plants=PLANTS, plant_note="2026-12-26에 확인했습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    net=True, no_export="금융은 물건을 수출하지 않아 품목별 수출 탭이 없습니다.", fact="이자 폭이 버티나, 못 받는 돈이 느나, 주주에게 얼마나 돌려주나")
