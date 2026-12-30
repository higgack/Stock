"""🏗️ 건설·건자재·기계 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
hou|주택·재개발|아파트를 지어 팔거나 재건축을 맡는 일.|지방에 안 팔린 집이 쌓였나. 공사비를 올려 받을 수 있나.|
pln|해외 플랜트|중동·미국의 공장·발전소를 짓는 일.|준공이 늦으면 손실이 한꺼번에 난다. 계약 금액보다 원가율을 볼 것.|
inf|토목·첨단공장|도로·철도와 반도체 공장·데이터센터.|반도체 공장 공사가 다시 시작되면 삼성물산·삼성E&A부터 는다.|
cem|시멘트·레미콘|콘크리트 재료.|아파트 착공이 줄면 출하가 준다. 석탄값과 값 인상을 볼 것.|
mat|건자재·인테리어|창호·바닥재·가구·페인트.|집을 사고팔아야 고친다. 거래량이 먼저 움직인다.|
elv|승강기·설비|엘리베이터와 건물 설비.|새 아파트보다 교체·유지보수가 꾸준하다.|
exc|건설기계|굴착기·로더와 그 엔진.|북미 재고와 신흥국 광산 수요. 미국 관세를 누가 내는지 볼 것.|
agr|농기계|트랙터·콤바인.|미국 소형 트랙터 수요가 금리를 탄다.|
dev|부동산 신탁·개발|땅을 맡아 개발하거나 빌려주는 회사.|책임준공 약속 때문에 떠안은 손실이 끝났는지 볼 것.|
pol|주택 정책·금리|공급 대책, 대출 규제, 기준금리.|규제가 풀리면 서울부터, 지방은 늦게 움직인다.|
""")
BANDS = (("짓는 일", "hou pln inf"), ("집에 들어가는 것", "cem mat elv"), ("기계", "exc agr"), ("땅과 정책", "dev pol"))

COS = _cos("""
000720.KS|현대건설|Hyundai E&C|hou pln inf pol|현대엔지니어링 모회사
047040.KS|대우건설|Daewoo E&C|hou pln|주택·해외
006360.KS|GS건설|GS E&C|hou pln|자이
375500.KS|DL이앤씨|DL E&C|hou pln|e편한세상
028260.KS|삼성물산|Samsung C&T|inf hou|반도체 공장·래미안
028050.KS|삼성E&A|Samsung E&A|pln inf|화공·첨단공장
294870.KS|IPARK현대산업개발|HDC Hyundai Development;HDC현대산업개발|hou dev|서울원 개발
035890.KQ|서희건설|Seohee|hou|지역주택조합
013580.KS|계룡건설|Kyeryong|hou inf|공공·주택
002990.KS|금호건설|Kumho E&C|hou inf|주택·토목
005960.KS|동부건설|Dongbu|hou inf|토목·주택
014790.KS|HL D&I|HL D&I|hou|주택
053690.KS|한미글로벌|HanmiGlobal|inf|건설 관리
010780.KS|아이에스동서|IS Dongseo|hou dev|개발·재활용
300720.KS|한일시멘트|Hanil Cement|cem|시멘트
183190.KS|아세아시멘트|Asia Cement|cem|시멘트
038500.KQ|삼표시멘트|Sampyo Cement|cem|시멘트
002380.KS|KCC|KCC|mat|페인트·창호·실리콘
108670.KS|LX하우시스|LX Hausys|mat|창호·바닥재
009240.KS|한샘|Hanssem|mat|가구
079430.KS|현대리바트|Hyundai Livart|mat|가구
025900.KQ|동화기업|Dongwha|mat|합판·바닥재
007210.KS|벽산|Byucksan|mat|단열재
109610.KQ|에스와이|SY|mat|샌드위치 패널
017800.KS|현대엘리베이터|Hyundai Elevator|elv|승강기 국내 1위
267270.KS|HD건설기계|HD Construction Equipment;HD현대건설기계;HD현대인프라코어|exc|굴착기·엔진
241560.KS|두산밥캣|Doosan Bobcat|exc|북미 소형장비
036890.KQ|진성티이씨|Jinsung TEC|exc|굴착기 부품
000490.KS|대동|Daedong|agr|트랙터
002900.KS|TYM|TYM|agr|트랙터
034830.KS|한국토지신탁|Korea Real Estate Investment|dev pol|부동산 신탁
012630.KS|HDC|HDC|dev|지주
CAT|캐터필러|Caterpillar|exc|건설기계 1위
DE|디어|Deere|agr exc|농기계 1위
URI|유나이티드렌탈스|United Rentals|exc|장비 대여
LEN|레나|Lennar|hou|미국 주택
DHI|D.R.호튼|D.R. Horton|hou|미국 최대 주택
VMC|벌컨머티리얼즈|Vulcan|cem|골재
CRH|CRH|CRH|cem|시멘트·골재
HD|홈디포|Home Depot|mat|집수리 유통
SHW|셔윈윌리엄스|Sherwin-Williams|mat|페인트
OTIS|오티스|Otis|elv|승강기 1위
FLR|플루어|Fluor|pln|플랜트
HOLN.SW|홀심|Holcim|cem|시멘트
VOLV-B.ST|볼보|Volvo|exc|트럭·건설기계
6301.T|코마쓰|Komatsu;コマツ|exc|건설기계 2위
6326.T|구보타|Kubota;クボタ|agr|농기계
1925.T|다이와하우스|Daiwa House;大和ハウス|hou dev|주택
1812.T|가지마|Kajima;鹿島|inf|종합건설
600031.SS|싼이|Sany;三一|exc|중국 건설기계
000425.SZ|쉬궁|XCMG;徐工|exc|중국 건설기계
600585.SS|안후이콘치|Anhui Conch;海螺水泥|cem|시멘트
KNEBV.HE|코네|KONE|elv|승강기
SCHP.SW|쉰들러|Schindler|elv|승강기
6501.T|히타치|Hitachi;日立|elv|승강기
6503.T|미쓰비시전기|Mitsubishi Electric;三菱電機|elv|승강기
039020.KQ|이건홀딩스|Eagon Holdings;이건창호|mat|이건창호 지주
008250.KS|이건산업|Eagon Industrial|mat|마루·합판
5201.T|AGC|AGC|mat|건축 유리
AGCO|AGCO|아그코|agr|펜트·매시퍼거슨 트랙터
CNH|CNH인더스트리얼|CNH Industrial|agr|뉴홀랜드·케이스 농기계
""")

CLAIMS = _claims("""
000720.KS|hou|조합·발주처|sales|2026-11|3분기 매출은 20.3% 줄었지만 영업이익은 2,217억원으로 114.2% 늘었다. 남는 공사가 많아졌다.|https://www.kukinews.com/article/view/kuk202611030059
047040.KS|hou|조합·발주처|sales|2026-11|3분기 영업이익이 1,832억원으로 223.7% 늘었다.|https://www.kukinews.com/article/view/kuk202611030059
006360.KS|hou|조합·발주처|sales|2026-11|3분기 매출 2조 7,442억원, 영업이익 955억원(-35.7%)이다. 주택 매출이 줄었다.|https://www.asiatime.co.kr/article/20261102500152
375500.KS|pln|에쓰오일(샤힌)|sales|2026-11|3분기 영업이익이 1,073억원으로 8.1% 줄었다. 샤힌 공사가 길어져 비용이 들었다.|https://www.sentv.co.kr/article/view/sentv202611020166
241560.KS|exc|북미 딜러·렌탈|sales|2026-10|3분기 매출 2조 4,635억원(+16.5%), 영업이익 1,674억원(+25.3%)이다. 북미 소형장비가 끌었다.|https://www.ddaily.co.kr/page/view/2026102916573817407
002380.KS|mat|건설·자동차|sales|2026-11|3분기 영업이익이 약 852억원으로 32.2% 줄었다. 비싸게 산 원료와 환율이 눌렀다.|https://www.g-enews.com/article/Securities/2026/11/20261105114746964944093b5d4e_1
108670.KS|mat|건설·집수리|sales|2026-11|3분기 영업이익이 84억원으로 62% 줄었다. 건자재는 4억원 적자다.|https://m.sedaily.com/article/20111352
028260.KS|inf|반도체 회사|sales|2026-11|삼성물산·IPARK현대산업개발은 웃고 GS건설·DL이앤씨는 줄어, 원가율이 실적을 갈랐다.|https://www.asiatime.co.kr/article/20261102500152
DE|agr|미국 농가·건설|sales|2026-08|5~7월 매출이 126억 달러로 5% 늘었다. 건설 장비가 18% 늘어 농기계 부진을 메웠다.|https://www.investing.com/news/transcripts/earnings-call-transcript-deere-beats-q3-2026-estimates-raises-outlook-93CH-4870160
000720.KS|pol|정부|plan|2026-11|10월 전국 안 팔린 집이 6만 7,412채다. 다 짓고도 안 팔린 집은 2만 7,545채이고 대부분 지방이다.|https://www.hankyung.com/article/202611307861i
""")

EXPORTS = _prices("""
exc|기계|굴착기·로더|8429|exc
fork|기계|지게차|8427|exc
prt|기계|건설기계 부품|843149|exc
tra|기계|트랙터|8701|agr
pmp|기계|펌프|8413|pln
val|기계|밸브|8481|pln
cmp|기계|압축기|841480|pln
mct|기계|머시닝센터·선반|8457 8458|exc
inj|기계|사출성형기|847710|exc
twc|기계|타워크레인|842620|exc
stu|건자재|철구조물|7308|pln
gls|건자재|유리섬유|7019|mat
gyp|건자재|석고보드|680911|mat
tle|수입|타일 수입|<690721|mat
ply|수입|합판 수입|<4412|mat
cem|건자재|시멘트|2523|cem
til|건자재|유리·창호용 판유리|7005|mat
pnt|건자재|페인트|3208 3209|mat
sil|건자재|실리콘|391000|mat
elv|건자재|승강기|842810|elv
""")

PLANTS = (
    Plant("한국", "11월 주택 통계(미분양·착공) 발표", "", "12월 말", "예정", "안 팔린 집이 6만 7천 채에서 줄었는지"),
    Plant("한국", "허가받고 착공 못 한 집 약 21만 9천 채", "", "2027년", "정부 지원 추진", "국토교통부 장관이 2026년 11월에 밝힌 숫자"),
    Plant("울산", "샤힌 석유화학 공사 마무리", "375500.KS", "2027년", "지연", "공사가 길어져 비용이 들고 있습니다"),
)

_W = r"건설|주택|아파트|분양|재건축|재개발|플랜트|시멘트|레미콘|건자재|창호|인테리어|가구|굴착기|건설기계|트랙터|농기계|승강기|엘리베이터|부동산|착공|construct|housing|home|builder|cement|excavator|machinery|tractor|equipment|infrastructure|real estate|elevator|建設|住宅|水泥|工程机械|挖掘机"
TOPIC = Topic(
    key="ind_build", emoji="🏗️", title="건설·건자재·기계", short="건설·기계", unit="분야", db="industry/build.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="건설·기계", core=re.compile(_W + r"|미분양|원가율|시공|도급|EPC|신탁|rental|dealer", re.I),
    strong=re.compile(r"공사|신축|재건축|재개발|정비사업|도급|시공|플랜트|굴착기|트랙터|승강기|레미콘|시멘트", re.I), weak=re.compile(r"(?!)"),
    kinds=(("hou", r"아파트|주택|재건축|재개발|정비사업|주상복합|오피스텔"), ("pln", r"플랜트|EPC|발전소|정유|석유화학"), ("inf", r"도로|철도|교량|터널|항만|데이터\s*센터|반도체|공장|물류센터"), ("exc", r"굴착기|건설기계|휠로더|엔진"), ("agr", r"트랙터|농기계"), ("elv", r"승강기|엘리베이터"), ("cem", r"시멘트|레미콘"), ("mat", r"창호|가구|자재"), ("hou", r"공사|신축|도급")),
    what="**건설·건자재·기계** 대형 수주·착공·계약 해지, 재건축 시공사 선정, 해외 플랜트 손익, 건설기계·건자재 실적, 주택 정책·미분양 통계", skip="증권사 목표가·주가 등락·개별 아파트 시세는 빼십시오. 수주는 상대·금액·기간을 적고, 우선협상과 본계약을 가르십시오.", weak_word="용도 미상 계약")

BUILD = Industry(
    key="build", topic=TOPIC, bands=BANDS, page="ind_build.html", hint="현대건설, 재건축, 굴착기",
    lead="비싸게 지은 공사가 끝나면서 매출은 줄어도 이익이 돌아오는 회사가 갈립니다. 집이 덜 팔려 건자재는 어렵고, 건설기계는 북미 덕에 버팁니다.",
    market=("2026년 10월 전국 미분양은 6만 7,412채, 다 짓고도 안 팔린 집은 2만 7,545채입니다(국토교통부).", "https://kfsnews.com/ko-kr/articles/3964960"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|분양|준공|판매|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|deliver|売上|営業利益|营收",
          "order": r"수주|계약|체결|선정|낙찰|착공|확정|시공사|order|contract|award|backlog|sign|受注|订单",
          "test": r"우선협상|입찰|협의|심의|인허가|양해각서|추진|bid|negotiat|permit|review|\bMOU\b"},
    labels={"sales": "실적·준공", "order": "수주·착공", "test": "입찰·협의", "plan": "계획·정책", "": "근거 없음"},
    steps="sales=지어 넘겼거나 분기 실적으로 나왔다, order=수주 계약·시공사 선정·착공했다, test=입찰·우선협상·인허가 중, plan=계획·정책·통계",
    plants=PLANTS, plant_note="2026-12-26에 보도로 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="건설 공사는 수출 통계에 잡히지 않아 기계와 자재만 보입니다. 두산밥캣은 미국·체코에서 만들어 대부분 여기 없습니다.", fact="남는 공사로 바뀌었나, 집이 팔리나, 북미가 장비를 계속 사나")
