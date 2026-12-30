"""🛡️ 방산·우주 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
gun|자주포·다연장·탄약|K9 자주포, 천무 다연장로켓, 포탄·장약.|기본계약과 이행계약은 다르다. 이행계약이 맺어져야 매출이 된다.|
tnk|전차·장갑차|K2 전차, 레드백 장갑차.|현지에서 만드는 물량이 늘면 우리 공장 매출은 준다. 1차 납품이 끝난 뒤 빈자리를 볼 것.|
msl|미사일·방공|천궁-II 요격미사일, 패트리엇, 유도무기.|중동과 유럽 재고가 비어 만드는 속도가 곧 매출이다. 고체연료 모터가 병목이다.|
air|군용기·엔진|KF-21·FA-50 전투기, 항공 엔진.|수출 계약은 정치와 맞물려 자주 밀린다. 부품·정비 매출이 뒤를 받치는지 볼 것.|
sea|군함 전투체계|함정 레이더·지휘 통제·어뢰.|배 자체는 조선·해운에 있다. 여기는 배 안에 들어가는 무기와 전자장비다.|
ele|레이더·통신·전자전|다기능 레이더, 전술통신, 재밍.|전투기·방공 체계가 팔리면 따라간다. 해외 직접 수출이 있는지 볼 것.|
drn|드론·대드론|정찰·자폭 드론과 그걸 막는 레이저·재머.|시연과 양산 계약을 가를 것. 가격 경쟁이 심하다.|
lch|발사체|위성을 싣고 올라가는 로켓. 누리호, 팰컨9, 일렉트론.|몇 번 쐈고 몇 번 성공했나. 재사용이 되면 값이 크게 내린다.|
sat|위성 제작·영상|지구를 찍는 위성과 그 사진.|정부 사업과 해외 수출 비중. 위성 한 기가 늦으면 매출도 밀린다.|
com|위성통신·단말|저궤도 위성으로 하는 인터넷과 안테나.|스페이스X의 다음 세대 위성과 직접 통신이 판을 바꾼다. 단말 회사는 고객 한 곳에 기대는지 볼 것.|
prt|소재·부품·지상국|특수합금, 화약, 케이블, 지상 안테나.|스페이스X 같은 큰 고객에게 직접 파는지, 국내 방산만 보는지.|
bud|국방 예산·수출 정책|나라별 국방비, 유럽산 우선 구매, 평화 협상.|유럽이 유럽산을 먼저 사려 하면 우리 수출이 막힌다. 요청한 예산과 의회가 통과시킨 예산은 다르다.|
""")
BANDS = (("땅", "gun tnk"), ("하늘과 바다", "msl air sea"), ("전자·무인", "ele drn"), ("우주", "lch sat com prt"), ("판이 바뀌는 곳", "bud"))

COS = _cos("""
012450.KS|한화에어로스페이스|Hanwha Aerospace|gun tnk air lch msl bud|K9·천무·누리호 조립
272210.KS|한화시스템|Hanwha Systems|ele sea msl com|레이더·위성통신
064350.KS|현대로템|Hyundai Rotem|tnk|K2 전차·철도
079550.KS|LIG D&A|LIG Nex1;LIG넥스원;LIG디펜스|msl ele sea|천궁-II·유도무기(옛 LIG넥스원)
047810.KS|한국항공우주|Korea Aerospace Industries;KAI|air sat drn bud|KF-21·FA-50
103140.KS|풍산|Poongsan|gun|탄약·구리
000880.KS|한화|Hanwha Corp|gun|방산 지주
003570.KS|SNT다이내믹스|SNT Dynamics|tnk gun|변속기
064960.KS|SNT모티브|SNT Motiv|gun|소총·기관총
013810.KQ|스페코|Speco|sea|함정 장비
010820.KS|퍼스텍|Firstec|msl drn|유도무기 부품
005870.KS|휴니드|Huneed|ele|전술통신
065450.KQ|빅텍|Victek|ele|전자전
214430.KQ|아이쓰리시스템|i3system|ele msl|적외선 영상센서
099320.KQ|쎄트렉아이|Satrec Initiative|sat|소형 위성, 한화에어로 자회사
189300.KQ|인텔리안테크|Intellian|com|위성 안테나
451760.KQ|컨텍|Contec|prt sat|지상국
462350.KQ|이노스페이스|Innospace|lch|소형 발사체
211270.KQ|AP위성|AP Satellite|com sat|위성 단말·부품
361390.KQ|제노코|Genohco|prt sat|위성 부품, KAI 자회사
274090.KQ|켄코아에어로스페이스|Kencoa|prt air|항공·우주 부품
347700.KQ|스피어|Sphere|prt|발사체용 특수합금
295310.KQ|에이치브이엠|HVM|prt|특수합금
478340.KQ|나라스페이스테크놀로지|NARA Space|sat|초소형 위성
474170.KQ|루미르|Lumir|sat|레이더 위성
LMT|록히드마틴|Lockheed Martin|msl air bud|F-35·패트리엇 미사일
RTX|RTX|RTX;Raytheon|msl air ele|미사일·엔진
NOC|노스럽그러먼|Northrop Grumman|air msl sat|B-21·고체 로켓 모터
GD|제너럴다이내믹스|General Dynamics|tnk gun sea|에이브럼스·탄약
LHX|L3해리스|L3Harris|ele msl sat|통신·로켓 모터
BA|보잉|Boeing|air|전투기·급유기
KTOS|크라토스|Kratos|drn|무인 전투기
AVAV|에어로바이런먼트|AeroVironment|drn|자폭 드론
PLTR|팔란티어|Palantir|ele|전장 소프트웨어
SPCX|스페이스X|SpaceX|lch com|팰컨9·스타링크
RKLB|로켓랩|Rocket Lab|lch sat|일렉트론·위성
ASTS|AST스페이스모바일|AST SpaceMobile|com|휴대폰 직접 통신
PL|플래닛랩스|Planet Labs|sat|지구 관측
IRDM|이리듐|Iridium|com|위성통신
LUNR|인튜이티브머신스|Intuitive Machines|lch sat|달 착륙선
RHM.DE|라인메탈|Rheinmetall|tnk gun msl|독일 최대 방산
SAAB-B.ST|사브|Saab|air sea ele|그리펜·잠수함
BA.L|BAE시스템스|BAE Systems|sea air tnk|영국 최대 방산
HO.PA|탈레스|Thales|ele sat|레이더·위성
LDO.MI|레오나르도|Leonardo|air ele|헬기·전자
HAG.DE|헨졸트|Hensoldt|ele|레이더
AIR.PA|에어버스|Airbus|air sat|수송기·위성
KOG.OL|콩스베르그|Kongsberg|msl sea|방공·대함미사일
ETL.PA|유텔샛|Eutelsat|com|원웹 위성
7011.T|미쓰비시중공업|Mitsubishi Heavy;三菱重工|msl air lch|H3 로켓·미사일
7012.T|가와사키중공업|Kawasaki Heavy;川崎重工|air sea|초계기·잠수함
7013.T|IHI|IHI|air lch|항공 엔진·고체 로켓
6503.T|미쓰비시전기|Mitsubishi Electric;三菱電機|ele sat|레이더·위성
2634.TW|한상항공(AIDC)|AIDC;漢翔|air|대만 군용기
8033.TW|선더타이거|Thunder Tiger;雷虎|drn|대만 드론
484870.KS|엠앤씨솔루션|MNC Solution;MNC솔루션|tnk gun|포탑 구동·현수장치
011210.KS|현대위아|Hyundai Wia|gun|포신·화포(방산 사업을 현대로템에 넘기는 중)
077970.KS|STX엔진|STX Engine|tnk|자주포·전차 엔진
488900.KQ|비츠로넥스텍|Vitzro Nextech|lch|발사체 엔진 부품
067390.KQ|아스트|ASTK|air|여객기 뒷동체
221840.KQ|하이즈항공|HIZE Aero|air|날개·동체 구조물
003490.KS|대한항공|Korean Air|air|날개·동체 구조물·군용기 정비
SAF.PA|사프란|Safran|air|엔진·바퀴다리
GE|GE에어로스페이스|GE Aerospace|air|제트엔진
RR.L|롤스로이스|Rolls-Royce|air|제트엔진
HWM|하우멧|Howmet|prt|엔진 터빈 날개
HON|하니웰|Honeywell|ele|조종 계기·항법
RCAT|레드캣|Red Cat|drn|소형 정찰 드론
ONDS|온다스|Ondas|drn|자율 드론·대드론
UMAC|언유주얼머신스|Unusual Machines|drn|드론 부품
""")

CLAIMS = _claims("""
012450.KS|gun|각국 군|sales|2026-11|3분기 매출 6조 943억원, 영업이익 4,520억원으로 46.2% 줄었다. 네 회사 이익 감소의 대부분이 여기서 나왔다.|https://newsway.co.kr/news/view?ud=2026110913435054844
012450.KS|gun|폴란드·중동|sales|2026-11|3분기 지상방산 수출 매출이 5,936억원으로 1년 전의 절반이다.|https://www.ddaily.co.kr/page/view/2026110711405301779
012450.KS|bud|사우디아라비아|test|2026-12|지상방산 수주잔고가 두 분기 이어 줄었다. 사우디에서 약 15조원짜리 큰 수주에 도전하고 있다.|https://www.huffingtonpost.kr/article/263198
012450.KS|lch|우주항공청|order|2026-12|누리호 6차부터 순천 공장에서 조립한다. 12월 24~26일 바다와 땅으로 나르는 연습을 마쳤다.|https://supple.kr/news/cmwx831klr85dkwp8epw1ojqz
064350.KS|tnk|폴란드 등|sales|2026-11|3분기 영업이익이 2,471억원으로 11.0% 줄었다. 이익이 적은 국내 사업 비중이 커졌다.|https://newsway.co.kr/news/view?ud=2026110913435054844
047810.KS|air|공군·수출국|sales|2026-11|3분기 영업이익이 794억원으로 31.9% 늘어 네 회사 가운데 혼자 늘었다. KF-21 양산 납품이 이끌었다.|https://www.smartbizn.com/news/articleView.html?idxno=159634
047810.KS|bud|수출국|plan|2026-11|올해 새로 딴 일감이 2조 2,100억원으로 한 해 목표의 21.2%에 그쳤다.|https://newsway.co.kr/news/view?ud=2026110913435054844
079550.KS|msl|중동·한국군|sales|2026-11|3분기 영업이익이 676억원으로 24.6% 줄었다. 남은 일감은 24조 5,400억원이다.|https://newsway.co.kr/news/view?ud=2026110913435054844
099320.KQ|sat|정부·해외|sales|2026-10|3분기 매출 562억원, 영업이익 82억 3,900만원(+235.6%)이다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=710896
LMT|msl|미 국방부|sales|2026-10|3분기 매출이 207억 달러로 11% 늘었다. 패트리엇 미사일 다년 계약으로 남은 일감이 2,920억 달러까지 불었다.|https://pomegra.io/news/lockheed-martin-q3-2026-stock-jumps-9-on-record-backlog
RTX|msl|미 국방부|order|2026-10|방산 일감이 석 달 만에 1,190억 달러에서 1,640억 달러로 뛰었다. 토마호크·암람 미사일 계약이 대부분이다.|https://convexityos.com/blog/rtx-q3-2026-defense-backlog
RKLB|lch|정부·위성 회사|sales|2026-11|3분기 매출이 약 2억 6,780만 달러로 72.7% 늘었다. 큰 로켓 뉴트론의 첫 발사는 2027년으로 밀렸다.|https://sec-api.io/insights/rocket-lab-rklb-q3-2026-earnings-3-57bn-backlog-neutron-moved-to-2027-and-the-pending-iridium-deal-sec-filing-analysis
ASTS|com|통신사|sales|2026-11|3분기 매출이 약 4,230만 달러로 기대에 못 미쳤다. 한 해 1억 5,000만~2억 달러 전망은 그대로 뒀다.|https://www.tipranks.com/news/article/rocket-lab-vs-ast-spacemobile-which-space-stock-is-a-better-buy-after-q3-results
RHM.DE|gun|독일·유럽|sales|2026-11|9월 말 남은 일감이 780억 유로(1년 전 567억 유로)다. 매출은 38% 늘었다.|https://www.rheinmetall.com/en/media/news-watch/news/2026/11/2026-11-05-rheinmetall-news-quarterly-statement-q3
SAAB-B.ST|air|유럽·캐나다 등|order|2026-10|3분기 수주가 658억 크로나로 1년 전(209억 크로나)의 세 배를 넘었다. 남은 일감은 3,642억 크로나다.|https://www.airforce-technology.com/news/saab-q3-result-sweden/
7011.T|msl|일본 방위성|order|2026-11|4~9월 방산·우주 수주가 1,538억엔으로 1년 전 4,276억엔보다 크게 줄었다. 남은 일감은 약 3조 7,000억엔이다.|https://www.mhi.com/finance/library/result/pdf/fy20262q/presentation_summary.pdf
""")

EXPORTS = _prices("""
gun|땅|자주포·대포|930110|gun
rok|땅|로켓 발사기|9301200000|gun
tnk|땅|전차|8710001000|tnk
arm|땅|장갑차·전차 부품|8710002000 8710009000|tnk
amo|땅|탄약·미사일|930690|msl
wpn|땅|무기 부품|930591|gun
bul|땅|총탄|930630|gun
sgt|땅|조준경|901310|ele
uav|하늘·우주|무인기|8806|drn
hel|하늘·우주|헬기(2톤 초과)|880212|air
jet|하늘·우주|항공엔진 부품|841191|air
plane|하늘·우주|비행기(15톤 이하)|880230|air
par|하늘·우주|항공기 부품|880730|air
rad|하늘·우주|레이더|852610|ele
sat|하늘·우주|인공위성·발사체|880260|sat
""")

PLANTS = (
    Plant("미국", "로켓랩 뉴트론 첫 발사", "RKLB", "2027년", "연기", "2026년에서 밀렸습니다"),
    Plant("고흥", "누리호 6차 발사 — 순천에서 조립한 첫 로켓", "012450.KS", "하반기", "준비 중", "2026년 12월 이송 연습을 마쳤습니다"),
    Plant("세계", "한국 방산 해외 수주 후보 약 27조 7,000억원", "", "2027년", "입찰·협상", "추진 중인 사업을 모은 숫자이고 계약이 아닙니다"),
    Plant("일본", "5년 방위력 정비 계획 66조 3,000억엔", "7011.T", "2027년도", "각의 결정", "실제 지급은 절반 가까이가 2031년 뒤입니다"),
)

_W = r"방산|방위|국방|무기|전차|장갑차|자주포|미사일|유도무기|탄약|전투기|군용|레이더|위성|발사체|로켓|우주|드론|defen[cs]e|missile|munition|artillery|fighter|military|weapon|\btank\b|radar|satellite|rocket|launch|space|drone|防衛|軍|衛星|ロケット|航空"
TOPIC = Topic(
    key="ind_def", emoji="🛡️", title="방산·우주", short="방산·우주", unit="분야", db="industry/def.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="방산·우주",
    core=re.compile(_W + r"|K9|K2|천궁|천무|KF-?21|FA-?50|방위사업청|국방과학연구소|함정|지상국|안테나|특수합금|F-35|Pentagon|interceptor|backlog", re.I),
    strong=re.compile(r"방위사업청|국방과학연구소|자주포|전차|유도무기|탄약|천궁|천무|KF-?21|FA-?50|인공위성|발사체|누리호|전투기|방산|\bDAPA\b", re.I),
    weak=re.compile(r"(?!)"), kinds=(("lch", r"발사체|누리호|로켓\s*엔진"), ("com", r"위성\s*(?:통신|안테나|단말)"), ("sat", r"위성"), ("drn", r"드론|무인"), ("tnk", r"전차|장갑차|K2"), ("gun", r"자주포|K9|천무|탄약|포탄|장약"), ("msl", r"천궁|유도|미사일|요격"), ("air", r"전투기|KF|FA-?50|헬기|항공|엔진"), ("ele", r"레이더|통신|전자전|센서"), ("sea", r"함정|함|어뢰|잠수함"), ("prt", r"부품|합금|지상국")),
    what="**방산·우주** 무기 수출·이행계약, 방위사업청 계약, 미사일·탄약 증산, 발사·위성 계약과 결과, 각국 국방 예산·구매 정책, 분기 실적", skip="증권사 목표가·주가 등락은 빼십시오. 기본계약·우선협상과 돈이 정해진 이행계약을 가르고, 계약은 상대·금액·기간을 적으십시오.", weak_word="용도 미상 계약")

DEF = Industry(
    key="def", topic=TOPIC, bands=BANDS, page="ind_def.html", hint="한화에어로스페이스, 천무, 누리호",
    lead="1차 수출 물량을 넘긴 우리 방산은 이익이 줄었고, 다음 큰 계약이 비어 있습니다. 반대로 미국·유럽 회사는 미사일 주문이 몰려 일감이 사상 최대입니다.",
    market=("국내 방산 네 회사의 3분기 영업이익 합은 8,461억원으로 1년 전보다 33.2% 줄었습니다.", "https://newsway.co.kr/news/view?ud=2026110913435054844"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|납품|인도|발사 ?(?:성공|했)|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss|result)|deliver|launched|売上|受渡",
          "order": r"수주|계약|체결|확정|선정|낙찰|잔고|일감|order|booking|backlog|contract|award|sign|受注",
          "test": r"우선협상|협상|입찰|시험|시연|평가|도전|도입 ?검토|협의|bid|negotiat|demonstrat|test|trial|qualif|\bMOU\b"},
    labels={"sales": "납품·실적", "order": "수주·계약", "test": "입찰·시험", "plan": "계획", "": "근거 없음"},
    steps="sales=무기를 넘겼거나 분기 실적·발사 결과가 나왔다, order=이행계약·공급계약을 맺었거나 사업자로 뽑혔다, test=입찰·협상 중이거나 시험·시연했다, plan=계획·예산 요청·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 보도로 확인했고 자주 밀리는 일정입니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="무기는 넘기는 달에 몰아서 잡히고, 군사 비밀이라 통계에 늦게 실리거나 안 실리는 물량이 있을 수 있습니다. 방향만 보십시오.", fact="수출 일감이 다시 채워지나, 어디서 만들게 되나, 로켓이 제때 올라가나")
