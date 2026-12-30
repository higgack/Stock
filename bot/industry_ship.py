"""🚢 조선·해운 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
lng|LNG·가스 운반선|영하 163도 액화가스를 나르는 배. 우리 조선소가 가장 비싸게 파는 배.|미국·카타르 가스 사업이 확정되면 배 주문이 따라온다. 중국이 값을 낮춰 들어오는지 볼 것.|
con|컨테이너선|큰 화주와 선사가 주문하는 대형 배.|선사가 돈을 많이 번 뒤 주문이 몰린다. 2027년부터 새 배가 한꺼번에 나온다.|
tnk|유조선·제품선|원유와 석유제품을 나르는 배.|낡은 배 교체와 제재로 묶인 배가 수요를 만든다.|
off|해양·FLNG|바다 위에서 가스를 뽑아 바로 액화하는 설비.|한 건이 수조원이라 계약 시점에 따라 한 해 수주가 갈린다.|
nav|군함·잠수함|구축함·잠수함·상륙함과 그 정비.|정치가 결정한다. 우선협상과 계약은 다르다.|
usa|미국 현지 조선|미국 조선소를 사거나 지어 미국 배를 만드는 일(마스가).|미국 법이 외국 조선소의 군함 건조를 막고 있다. 실제 계약 척수와 이익이 남는지 볼 것.|
eng|엔진|배의 심장. 가스와 기름을 함께 쓰는 엔진(이중연료) 비중이 커진다.|배보다 1년 먼저 인도된다. 발전용 엔진으로 데이터센터 수요도 생겼다.|
eqp|기자재·보냉재|LNG 탱크를 감싸는 단열재, 배관, 갑판 블록.|조선소 수주 1~2년 뒤 매출이 된다. 큰 조선소 서너 곳에 매여 있다.|
svc|정비·개조·디지털|인도한 배의 부품 교체, 친환경 개조, 운항 소프트웨어.|배가 팔린 뒤 20년 동안 돈이 나온다. 이익률이 가장 높다.|
box|해운|컨테이너·벌크·유조선으로 짐을 나르는 회사.|운임이 이익의 거의 전부다. 새 배가 늘고 수에즈 길이 열리면 운임이 내린다.|
stl|후판(배 만드는 철판)|배 값의 약 5분의 1을 차지하는 두꺼운 철판.|조선사와 철강사가 반년마다 값을 정한다. 중국산 관세가 변수다.|
reg|환경 규제·선가|국제해사기구 탄소 규제와 새 배 가격 지수.|규제가 밀리면 친환경 배 교체도 늦어진다. 선가 지수의 방향을 볼 것.|
""")
BANDS = (("무엇을 짓나", "lng con tnk off nav"), ("어디서 버나", "usa eng eqp svc"), ("배를 쓰는 쪽과 재료", "box stl"), ("판이 바뀌는 곳", "reg"))

COS = _cos("""
009540.KS|HD한국조선해양|HD Korea Shipbuilding;HD KSOE|lng con tnk eng usa|세계 1위 조선 지주
329180.KS|HD현대중공업|HD Hyundai Heavy|lng con nav eng|울산 조선소·엔진(옛 HD현대미포 합병)
267250.KS|HD현대|HD Hyundai|usa svc|그룹 지주
443060.KS|HD현대마린솔루션|HD Hyundai Marine Solution|svc|정비·부품·개조
071970.KS|HD현대마린엔진|HD Hyundai Marine Engine|eng|선박 엔진(옛 STX중공업)
042660.KS|한화오션|Hanwha Ocean|lng nav usa|잠수함·LNG선, 필리조선소
010140.KS|삼성중공업|Samsung Heavy|lng off con|FLNG 1위
097230.KS|HJ중공업|HJ Shipbuilding|con nav usa|중형선·미 군함 정비
439260.KS|대한조선|Daehan Shipbuilding|tnk|중형 유조선
082740.KS|한화엔진|Hanwha Engine|eng|저속 엔진
077970.KS|STX엔진|STX Engine|eng nav|중속·방산 엔진
017960.KS|한국카본|Hankuk Carbon|eqp|LNG 보냉재
033500.KQ|동성화인텍|Dongsung Finetec|eqp|LNG 보냉재
014620.KQ|성광벤드|Sung Kwang Bend|eqp|배관 이음쇠
023160.KQ|태광|Taekwang|eqp|배관 이음쇠
075580.KS|세진중공업|Sejin Heavy|eqp|갑판 구조물·탱크
100840.KS|SNT에너지|SNT Energy|eqp|공랭식 열교환기
101930.KQ|인화정공|Inhwa Precision|eng|엔진 부품
013030.KQ|하이록코리아|Hy-Lok|eqp|계장용 밸브
011200.KS|HMM|HMM|box con|컨테이너 국내 1위
028670.KS|팬오션|Pan Ocean|box|벌크
086280.KS|현대글로비스|Hyundai Glovis|box|자동차 운반선
005880.KS|대한해운|Korea Line|box lng|벌크·LNG 운송
044450.KS|KSS해운|KSS Line|box|가스 운송
005490.KS|POSCO홀딩스|POSCO|stl|후판
004020.KS|현대제철|Hyundai Steel|stl|후판
001230.KS|동국홀딩스|Dongkuk|stl|동국제강 지주
GD|제너럴다이내믹스|General Dynamics|nav|미 잠수함·구축함
HII|헌팅턴 잉걸스|Huntington Ingalls;HII|nav usa|미 항모·잠수함
MATX|맷슨|Matson|box usa|미국 연안 해운
ZIM|짐|ZIM|box|이스라엘 컨테이너
FRO|프론트라인|Frontline|tnk box|유조선
GLNG|골라LNG|Golar|off|FLNG
FLNG|플렉스LNG|Flex LNG|lng box|LNG선 임대
LNG|셰니에르|Cheniere|lng|미국 LNG 수출 1위
MAERSK-B.CO|머스크|Maersk|box con|세계 2위 컨테이너
HLAG.DE|하파그로이드|Hapag-Lloyd|box con|세계 5위 컨테이너
WRT1V.HE|바르질라|Wärtsilä;Wartsila|eng svc|중속 엔진·발전
7011.T|미쓰비시중공업|Mitsubishi Heavy;三菱重工|nav off|호위함·가스 설비
7003.T|미쓰이E&S|Mitsui E&S;三井E&S|eng|선박 엔진·항만 크레인
7014.T|나무라조선|Namura;名村造船|tnk|벌크·유조선
9101.T|일본우선|NYK;Nippon Yusen;日本郵船|box lng|종합 해운
9104.T|상선미쓰이|Mitsui O.S.K.;MOL;商船三井|box lng|LNG 운송 세계 최대급
9107.T|가와사키기선|Kawasaki Kisen;K Line;川崎汽船|box|종합 해운
600150.SS|중국선박(CSSC)|CSSC;中国船舶|lng con tnk reg|세계 최대 조선 그룹
0317.HK|CSSC해양방무|CSSC Offshore;中船防务|con nav|군함·컨테이너선
601919.SS|코스코해운|COSCO;中远海控|box con|중국 최대 컨테이너
2603.TW|에버그린|Evergreen;長榮|box con|대만 컨테이너
2609.TW|양밍|Yang Ming;陽明|box|대만 컨테이너
064820.KQ|케이프|Cape Industries|eng|엔진 실린더라이너
014940.KQ|오리엔탈정공|Oriental Precision|eqp|데크하우스·선박 크레인
0008Z0.KQ|에스엔시스|S&SYS;SNSYS|eqp svc|배전반·평형수·운항제어
092460.KQ|한라IMS|Hanla IMS|eqp svc|선박 계측·제어
105740.KQ|디케이락|DK-Lok|eqp|배관 이음쇠·밸브
086670.KQ|비엠티|BMT Co|eqp|배관 이음쇠·밸브
382900.KQ|범한퓨얼셀|Bumhan Fuel Cell|nav|잠수함 연료전지
272210.KS|한화시스템|Hanwha Systems|nav|함정 전투체계
079550.KS|LIG D&A|LIG Nex1;LIG넥스원|nav|소나·어뢰
100090.KS|SK오션플랜트|SK Oceanplant|off nav|해상풍력 하부구조물·호위함
KOG.OL|콩스베르그|Kongsberg|svc|선박 자동화·항해
DHT|DHT홀딩스|DHT Holdings|tnk|초대형 유조선
INSW|인터내셔널시웨이즈|International Seaways|tnk|원유·제품 운반선
STNG|스콜피오탱커스|Scorpio Tankers|tnk|석유제품 운반선
TRMD|토름|TORM plc|tnk|석유제품 운반선
SBMO.AS|SBM오프쇼어|SBM Offshore|off|바다 위 원유 생산설비(FPSO)
6269.T|모덱|MODEC|off|바다 위 원유 생산설비(FPSO)
""")

CLAIMS = _claims("""
009540.KS|lng|선주|sales|2026-10|3분기 매출 8조 2,862억원, 영업이익 1조 4,472억원(+37.3%)이다. 비쌀 때 받은 LNG선이 매출로 잡히고 있다.|https://www.g-enews.com/article/Industry/2026/10/20261028135639399524debea800_1
009540.KS|con|선주|order|2026-10|3분기까지 176척, 191억 달러를 수주해 한 해 목표를 이미 넘겼다.|https://www.inthenews.co.kr/news/article.html?no=93659
329180.KS|lng|선주|sales|2026-10|3분기 영업이익이 8,992억원으로 61.3% 늘었다.|https://news.bizwatch.co.kr/article/industry/2026/10/29/0042
042660.KS|lng|선주|sales|2026-10|3분기 매출 3조 4,139억원(+12.9%), 영업이익 4,857억원(+67.6%)이다.|https://www.mydaily.co.kr/page/view/2026103009384428123
010140.KS|lng|선주|sales|2026-10|3분기 매출 3조 1,504억원, 영업이익 3,384억원으로 이익률이 10.7%다.|https://www.mydaily.co.kr/page/view/2026103009384428123
042660.KS|usa|미 해군|order|2026-11|한화필리조선소가 미 해군 중형상륙함 1척을 약 2억 6,900만 달러에 따냈다. 추가 3척을 지을 수 있는 조건이 붙었다.|https://m.news.nate.com/view/20261102n00287
267250.KS|usa|키윗(미국)|plan|2026-10|미국 건설사 키윗과 합작해 미국에 새 조선소를 짓는다. 2027년 착공, 2029년 가동이 목표다.|https://www.khan.co.kr/article/202610251702001
042660.KS|nav|캐나다 해군|plan|2026-07|최대 60조원 규모의 캐나다 잠수함 사업에서 독일 TKMS에 밀려 탈락했다. TKMS 협상이 깨질 때만 다시 기회가 있다.|https://www.ddaily.co.kr/page/view/2026070705580904557
071970.KS|eng|조선소|sales|2026-10|3분기 매출 2,114억원(+93.7%), 영업이익 약 603억원(+197.2%)이다. 이중연료 엔진 비중이 20%로 커졌다.|https://www.srtimes.kr/news/articleView.html?idxno=216140
077970.KS|eng|조선소·방산|sales|2026-11|3분기 매출이 2,118억원으로 10.3% 늘었지만 영업이익은 10.2% 줄었다.|https://www.vegannews.co.kr/news/article.html?no=406074
075580.KS|eqp|HD현대 계열|sales|2026-11|3분기 영업이익이 151억원으로 24.8% 늘었다. 매출은 7.6% 줄었다.|https://www.vegannews.co.kr/news/article.html?no=406096
011200.KS|box|화주|sales|2026-11|컨테이너 운임이 올라 3분기 영업이익이 1조 3,946억원이다.|https://www.ddaily.co.kr/page/view/2026111215575571892
028670.KS|box|화주|sales|2026-11|3분기 매출 2조 973억원, 영업이익 1,974억원(+57.7%)이다.|https://www.monthlymaritimekorea.com/news/articleView.html?idxno=58215
600150.SS|reg|세계 선주|sales|2026-12|11월 세계 선박 수주의 81%를 중국이 가져갔다. 한국은 14%로 올해 가장 낮았다.|https://www.ddaily.co.kr/page/view/2026120417332778841
""")

EXPORTS = _prices("""
gas|완성선|탱커(LNG선·유조선)|890120|lng
car|완성선|화물선(컨테이너선 등)|890190|con
off|완성선|시추·생산 설비|890520 890590|off
war|완성선|군함|8906100000|nav
eng|엔진·부품|선박용 디젤엔진|840810|eng
ep|엔진·부품|대형 선박 엔진 부품|8409998030|svc
pro|엔진·부품|프로펠러|848710|eqp
gen|엔진·부품|대형 발전기 세트|850213|eng
nav|엔진·부품|항해 장비|852691|eqp
anc|엔진·부품|닻|731600|eqp
tug|완성선|예인선|890400|off
plt|재료|두꺼운 철판(후판)|720851 720852|stl
""")

PLANTS = (
    Plant("미국", "한화필리조선소 — 미 해군 상륙함 건조 시작", "042660.KS", "4분기", "계약 완료", "1척 확정, 3척은 미 해군이 고를 수 있는 조건"),
    Plant("미국", "HD현대·키윗 합작 조선소 착공", "267250.KS", "2027년", "계획", "2029년 가동 목표, 투자 금액은 밝히지 않았습니다"),
    Plant("국제해사기구", "선박 탄소 규제 새 협상", "", "4월", "협상", "2026년 12월 회의에서 표결하지 못했습니다. 이르면 2027년 10월 표결"),
    Plant("세계", "수에즈 운하 복귀와 새 컨테이너선 대량 인도", "011200.KS", "2027년", "운임 하락 요인", "HMM 스스로 운임 하락을 걱정하는 이유입니다"),
)

_W = r"조선|선박|해운|LNG|컨테이너선|유조선|잠수함|군함|함정|선주|선가|운임|해양플랜트|벌크선|ship|vessel|naval|\bNavy\b|submarine|tanker|freight|carrier|maritime|FLNG|造船|船舶|海运|海運|航运"
TOPIC = Topic(
    key="ind_ship", emoji="🚢", title="조선·해운", short="조선·해운", unit="분야", db="industry/ship.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="조선·해운",
    core=re.compile(_W + r"|엔진|보냉재|후판|블록|\bCGT\b|\bTEU\b|\bMRO\b|engine|dual.?fuel|charter|dry ?dock", re.I),
    strong=re.compile(r"선박|조선|LNG\s*운반선|컨테이너선|유조선|원유\s*운반선|가스\s*운반선|\bFLNG\b|잠수함|함정|보냉재|선박용?\s*엔진", re.I),
    weak=re.compile(r"(?!)"), kinds=(("off", r"FLNG|해양\s*(?:설비|플랜트)|부유식"), ("nav", r"잠수함|함정|군함|구축함|호위함"), ("eqp", r"보냉재|기자재|블록|탱크"), ("eng", r"엔진"), ("lng", r"LNG|가스\s*운반선|LPG|암모니아"), ("con", r"컨테이너선"), ("tnk", r"유조선|원유|석유제품|PC선|VLCC"), ("box", r"운송|용선"), ("con", r"선박|선$")),
    what="**조선·해운** 선박 수주·인도, 해군 함정·정비 계약, 미국 현지 조선, 엔진·기자재 공급계약, 선가·운임·환경 규제, 분기 실적", skip="증권사 목표가·주가 등락은 빼십시오. 수주는 선종·척수·금액·인도 시기를 적고, 의향서와 계약을 가르십시오.", weak_word="용도 미상 계약")

SHIP = Industry(
    key="ship", topic=TOPIC, bands=BANDS, page="ind_ship.html", hint="HD현대중공업, LNG선, 군함",
    lead="비쌀 때 받아 둔 LNG선이 매출이 되면서 이익이 가장 좋은 때입니다. 하지만 새 주문은 중국이 열에 여덟을 가져가, 우리는 비싼 배와 미국 군함에서 길을 찾습니다.",
    market=("2026년 1~11월 세계 선박 수주에서 한국은 1,289만 CGT(+26%)로 14%, 중국은 7,093만 CGT(+94%)로 78%를 가져갔습니다(클락슨리서치).", "https://view.asiae.co.kr/article/2026120415374276475"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|인도(?:했|한|하|됐)|운임|점유율|revenue|sales|net (?:income|profit)|operating (?:income|profit|loss)|EBIT|deliver|売上|营收|營收",
          "order": r"수주|계약|체결|발주|확정|낙찰|인수|order|contract|award|sign|acquir|受注|订单|訂單",
          "test": r"우선협상|협상|입찰|의향서|건조의향|협의|시운전|negotiat|bid|letter of intent|\bLOI\b|\bMOU\b|trial"},
    labels={"sales": "인도·실적", "order": "수주·계약", "test": "입찰·협상", "plan": "계획", "": "근거 없음"},
    steps="sales=배를 넘겼거나 운송·분기 실적으로 나왔다, order=수주·공급·건조 계약을 맺었다, test=입찰·협상 중이거나 의향서만 있다, plan=계획·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="배는 넘기는 달에 한꺼번에 수출로 잡혀 달마다 크게 흔들립니다. 석 달 합도 큰 배 몇 척에 좌우됩니다. LNG선과 유조선은 같은 품목이라 가를 수 없습니다.", fact="비싼 배가 얼마나 남았고, 새 주문이 어디로 가고, 배가 넘어간 뒤 누가 버나")
