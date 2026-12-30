"""🌐 인터넷·통신·소프트웨어 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

AI 칩·모델은 AI 5단에 있다. 여기는 그 위에서 사람과 회사에 서비스를 파는 곳을 본다.
근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
plt|포털·메신저·광고|검색과 채팅에 광고를 붙여 번다.|AI가 답을 바로 주면 검색 광고가 줄어든다. 광고 단가와 체류 시간을 볼 것.|
agt|AI 비서·에이전트|사람 대신 예약·결제·업무를 하는 AI.|돈을 내는 이용자가 있는지, 시범인지 가를 것.|
pay|커머스·핀테크 플랫폼|쇼핑·결제로 이어지는 서비스.|거래액이 느는지, 수수료 규제가 오는지 볼 것.|
tel|이동통신|휴대폰·인터넷 요금.|가입자가 옮기는지, 해킹 보상 같은 일회성 비용이 빠지는지 볼 것.|
idc|데이터센터·클라우드|서버를 모아 빌려주는 일.|전기를 확보했나. 누가 몇 년 쓰기로 계약했나.|
neq|통신장비·광케이블|기지국·광모듈·광섬유.|통신사 투자보다 데이터센터 연결 수요가 크다.|
sit|IT서비스(시스템 구축)|회사 전산을 만들고 관리하는 일.|계열사 일감 비중과 외부 AI 사업 수주.|
sas|기업용 소프트웨어|회사가 다달이 돈 내고 쓰는 프로그램.|AI가 사람 수를 줄이면 사람 수대로 받는 요금이 흔들린다.|
sec|보안|해킹을 막는 프로그램과 관제.|사고가 나고 규제가 생기면 예산이 는다. 정부·금융 수주를 볼 것.|
pol|규제·독자 AI|플랫폼 규제, 지도 반출, 나라가 미는 독자 AI 모델.|정부 사업에 뽑혔는지와 실제 받는 돈.|
""")
BANDS = (("사람이 쓰는 서비스", "plt agt pay"), ("깔아 둔 망", "tel idc neq"), ("회사가 사는 서비스", "sit sas sec"), ("판이 바뀌는 곳", "pol"))

COS = _cos("""
035420.KS|NAVER|Naver;네이버|plt agt pay pol idc|검색·커머스·클라우드
035720.KS|카카오|Kakao|plt agt pay|카카오톡
017670.KS|SK텔레콤|SK Telecom;SKT|tel idc pol|이동통신 1위
030200.KS|KT|KT|tel idc sit|유선·기업 AI
032640.KS|LG유플러스|LG Uplus|tel idc|이동통신
018260.KS|삼성에스디에스|Samsung SDS;삼성SDS|sit idc sas|클라우드·물류
064400.KS|LG씨엔에스|LG CNS|sit idc|AI·클라우드 구축
307950.KS|현대오토에버|Hyundai AutoEver|sit|현대차 IT
022100.KS|포스코DX|POSCO DX|sit|공장 자동화
286940.KS|롯데이노베이트|Lotte Innovate|sit|롯데 IT
030520.KQ|한글과컴퓨터|Hancom|sas agt|문서 프로그램
058970.KQ|엠로|Emro|sas|구매 관리
304100.KQ|솔트룩스|Saltlux|agt pol|AI
402030.KQ|코난테크놀로지|Konan|agt pol|AI
047560.KQ|이스트소프트|ESTsoft|agt|AI 휴먼
042000.KQ|카페24|Cafe24|pay|쇼핑몰 제작
053800.KQ|안랩|AhnLab|sec|보안
263860.KQ|지니언스|Genians|sec|접속 보안
150900.KQ|파수|Fasoo|sec|문서 보안
093320.KQ|케이아이엔엑스|KINX|idc|인터넷 연동·데이터센터
079940.KQ|가비아|Gabia|idc|호스팅
218410.KQ|RFHIC|RFHIC|neq|질화갈륨 증폭기
032500.KQ|케이엠더블유|KMW|neq|기지국 안테나
050890.KQ|쏠리드|Solid|neq|중계기
138080.KQ|오이솔루션|OE Solutions|neq|광모듈
010170.KQ|대한광통신|Taihan Fiberoptics|neq|광섬유
MSFT|마이크로소프트|Microsoft|sas idc agt|오피스·애저
GOOGL|알파벳|Alphabet;Google|plt agt idc|구글
META|메타|Meta|plt agt|인스타그램
CRM|세일즈포스|Salesforce|sas agt|고객 관리
NOW|서비스나우|ServiceNow|sas agt|업무 자동화
ORCL|오라클|Oracle|sas idc|데이터베이스·클라우드
ADBE|어도비|Adobe|sas|디자인
INTU|인튜이트|Intuit|sas|세무·회계
WDAY|워크데이|Workday|sas|인사
SNOW|스노우플레이크|Snowflake|sas|데이터
DDOG|데이터독|Datadog|sas|시스템 감시
SHOP|쇼피파이|Shopify|pay|쇼핑몰
PANW|팔로알토네트웍스|Palo Alto Networks|sec|보안 1위
CRWD|크라우드스트라이크|CrowdStrike|sec|단말 보안
ZS|지스케일러|Zscaler|sec|클라우드 보안
NET|클라우드플레어|Cloudflare|sec idc|접속망
FTNT|포티넷|Fortinet|sec|방화벽
TMUS|T모바일|T-Mobile|tel|미국 이동통신
VZ|버라이즌|Verizon|tel|미국 이동통신
T|AT&T|AT&T|tel|미국 이동통신
CSCO|시스코|Cisco|neq sec|네트워크 장비
CIEN|시에나|Ciena|neq|광통신 장비
9984.T|소프트뱅크그룹|SoftBank Group;ソフトバンク|agt idc|AI 투자
9432.T|NTT|NTT|tel idc|일본 통신 1위
9433.T|KDDI|KDDI|tel idc|일본 통신
6702.T|후지쯔|Fujitsu;富士通|sit|IT서비스
6701.T|NEC|NEC|sit sec|IT서비스
SAP.DE|SAP|SAP|sas|경영 프로그램
ERIC-B.ST|에릭슨|Ericsson|neq|기지국
NOKIA.HE|노키아|Nokia|neq|통신·광장비
DTE.DE|도이치텔레콤|Deutsche Telekom|tel|유럽 통신
9988.HK|알리바바|Alibaba;阿里巴巴|pay idc agt|쇼핑·클라우드
9888.HK|바이두|Baidu;百度|plt agt|검색·AI
3690.HK|메이투안|Meituan;美团;美團|pay|배달
2412.TW|중화텔레콤|Chunghwa Telecom;中華電|tel|대만 통신
088800.KQ|에이스테크|Ace Technologies;Ace Tech|neq|기지국 안테나
073490.KQ|이노와이어리스|Innowireless|neq|스몰셀·통신 시험장비
""")

CLAIMS = _claims("""
035420.KS|plt|광고주·판매자|sales|2026-11|3분기 매출은 3조 4,724억원으로 10.7% 늘었지만 영업이익은 4,513억원으로 20.9% 줄었다. AI 장비와 중계권에 돈이 들었다.|https://www.techm.kr/news/articleView.html?idxno=157280
035420.KS|agt|개인 이용자|plan|2026-11|사람 대신 일을 하는 개인용 AI 비서 앱을 올해 안에 내겠다고 밝혔다.|https://zdnet.co.kr/view/?no=20261112182533
035720.KS|plt|광고주·판매자|sales|2026-11|3분기 매출 2조 867억원(+6%), 영업이익 2,403억원(+7%)이다. 카카오톡 화면 광고가 35% 늘었다.|https://www.techm.kr/news/articleView.html?idxno=157280
017670.KS|tel|가입자|sales|2026-11|3분기 영업이익이 5,523억원이다. 해킹 보상으로 484억원까지 줄었던 작년에서 돌아왔다.|https://www.mydaily.co.kr/page/view/2026111011312005523
030200.KS|tel|가입자·기업|sales|2026-11|3분기 영업이익이 5,053억원으로 6.1% 줄었다. 작년에는 부동산 분양 이익이 있었다.|https://www.mydaily.co.kr/page/view/2026111011312005523
032640.KS|idc|데이터센터 고객|sales|2026-11|3분기 AI 데이터센터 매출이 1,317억원으로 27.7% 늘었다.|https://www.newsinside.kr/news/articleView.html?idxno=5046149
018260.KS|sit|삼성 계열·외부 기업|sales|2026-10|3분기 매출 3조 7,725억원(+11.2%), 영업이익 2,410억원(+3.7%)이다. 클라우드가 18% 늘었다.|https://newsway.co.kr/news/view?ud=2026102910325609128
064400.KS|sit|금융·공공|sales|2026-10|3분기 매출 1조 6,643억원(+9.3%), 영업이익 1,382억원(+15.0%)이다.|https://www.econovill.com/news/articleView.html?idxno=755461
PANW|sec|기업·정부|plan|2026-12|2026년 소프트웨어 주식 가운데 보안만 크게 올랐다. 업무용 프로그램 회사는 AI가 대신할까 봐 크게 내렸다.|https://finance.yahoo.com/technology/articles/cybersecurity-cloud-software-shine-mixed-055942124.html
CRM|agt|기업 고객|plan|2026-12|한 해 주가가 41% 내렸다. AI 비서가 사람 수대로 받는 요금을 흔들 것이라는 걱정 때문이다.|https://finance.yahoo.com/technology/articles/cybersecurity-cloud-software-shine-mixed-055942124.html
""")

EXPORTS = _prices("""
net|통신장비|통신장비(기지국·공유기·스위치)|851762|neq
prt|통신장비|통신장비 부품|851779|neq
fib|통신장비|광섬유 케이블|8544700000|neq
ant|통신장비|안테나|852910|neq
srv|데이터센터|서버 등 처리장치|847150|idc
svi|데이터센터|서버 등 처리장치 수입|<847150|idc
stb|통신장비|셋톱박스|852871|neq
""")

PLANTS = (
    Plant("한국", "네이버 개인용 AI 비서 앱", "035420.KS", "연말~연초", "출시 예고", "회사가 11월에 '올해 안'이라고 밝혔습니다"),
    Plant("한국", "KT 대형 데이터센터·네트워크 수주 매출 반영", "030200.KS", "2026년 4분기부터", "진행", "3분기까지 기업 수주가 20% 넘게 늘었습니다"),
    Plant("한국", "카카오 AI 사업 손익분기", "035720.KS", "2028년", "목표", "그때까지는 광고·쇼핑이 비용을 댑니다"),
)

_W = r"인터넷|통신|소프트웨어|클라우드|데이터\s*센터|플랫폼|검색|광고|메신저|보안|해킹|가입자|에이전트|인공지능|\bAI\b|IT\s*서비스|광케이블|기지국|software|cloud|internet|telecom|wireless|broadband|subscriber|cyber|security|platform|search|\bSaaS\b|network|データ|通信|软件|軟體|云"
TOPIC = Topic(
    key="ind_net", emoji="🌐", title="인터넷·통신·소프트웨어", short="인터넷·통신", unit="분야", db="industry/net.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="인터넷·통신·소프트웨어", core=re.compile(_W + r"|시스템\s*구축|전산|차세대|5G|6G|subscription|ARR|fiber|optical", re.I),
    strong=re.compile(r"시스템\s*(?:구축|통합|개발)|클라우드|데이터\s*센터|소프트웨어|정보보호|보안|광케이블|통신장비|차세대|유지\s*보수", re.I), weak=re.compile(r"(?!)"),
    kinds=(("sec", r"보안|정보보호"), ("idc", r"데이터\s*센터|클라우드|호스팅"), ("neq", r"광케이블|통신장비|기지국|중계기|안테나"), ("agt", r"인공지능|AI"), ("sit", r"시스템|차세대|구축|유지\s*보수"), ("sas", r"소프트웨어|라이선스")),
    what="**인터넷·통신·소프트웨어** AI 비서 출시와 유료 이용자, 데이터센터 계약·전력 확보, 해킹 사고와 제재, 플랫폼 규제, 공공·금융 시스템 수주, 분기 실적", skip="증권사 목표가·주가 등락·단순 업무협약 홍보는 빼십시오. AI 서비스는 시범인지 유료인지, 데이터센터는 규모(MW)와 기간을 적으십시오.", weak_word="용도 미상 계약")

NETCO = Industry(
    key="net", topic=TOPIC, bands=BANDS, page="ind_net.html", hint="네이버, 데이터센터, 보안",
    lead="AI에 돈을 쓰는 쪽은 매출이 늘어도 이익이 줄고, 통신사는 사고 비용이 빠지며 돌아왔습니다. 소프트웨어는 보안만 오르고 업무용은 AI에 밀릴까 걱정을 삽니다.",
    market=("통신 3사의 3분기 영업이익은 1조 3,552억원으로 81.1% 늘었습니다. 작년의 해킹 보상·희망퇴직 비용이 빠진 효과가 큽니다.", "https://www.mydaily.co.kr/page/view/2026111011312005523"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|유료|출시(?:했|한|됐)|가입자|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|ARR|launched|売上|営業利益|营收|營收",
          "order": r"수주|계약|체결|선정|낙찰|확정|인수|착공|contract|award|sign|acquir|select|受注|订单",
          "test": r"시범|베타|협의|심사|검증|추진|pilot|beta|trial|review|negotiat|\bMOU\b"},
    labels={"sales": "서비스·실적", "order": "수주·확정", "test": "시범·심사", "plan": "계획·전망", "": "근거 없음"},
    steps="sales=돈을 받고 서비스하거나 분기 실적으로 나왔다, order=수주·장기 계약·인수가 정해졌다, test=시범 서비스·심사 중, plan=계획·전망",
    plants=PLANTS, plant_note="2026-12-26에 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="서비스는 통관을 거치지 않아 장비만 보입니다. 통신장비에는 외국 회사가 한국에서 만들어 내보낸 물건도 들어갑니다.", fact="AI에 쓴 돈이 돌아오나, 데이터센터를 누가 쓰기로 했나")
