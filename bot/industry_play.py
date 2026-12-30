"""🎮 게임·엔터·콘텐츠 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
mob|모바일·온라인 게임|다운로드는 공짜, 아이템으로 번다.|오래된 게임이 버티는지, 새 게임이 첫 달 뒤에도 남는지 볼 것.|
pcg|PC·콘솔 게임|한 번에 파는 대작.|출시일이 밀리는지, 확장팩과 온라인으로 이어지는지 볼 것.|
plt|플랫폼·게임기|게임을 파는 가게와 기계.|앱 마켓 수수료 30%가 내려가면 게임사 이익이 는다.|
idl|음악 기획사|가수를 키워 음반·공연·상품으로 번다.|큰 그룹이 언제 활동하고 쉬는지. 신인이 뒤를 잇는지 볼 것.|
tour|공연·투어|표값과 굿즈.|관객 수와 남는 폭. 장비·인건비가 많이 들어 매출만큼 안 남는다.|
fan|팬 플랫폼|가수와 채팅하고 물건을 사는 앱.|돈 내는 사람이 느나.|
drm|드라마·영화|만들어서 방송사와 넷플릭스에 판다.|편수보다 편당 이익. 넷플릭스가 덜 사면 바로 준다.|
ott|OTT·방송|구독료와 광고로 번다.|광고 요금제, 스포츠 중계권, 티빙·웨이브 합치기.|
cin|극장|영화관.|관객이 돌아오는지, 특별관 비중.|
ani|웹툰·애니·캐릭터|만화 원작과 캐릭터 상품.|한 작품에 기대는지, 해외 상품 매출이 느나.|
adv|광고|광고를 만들고 대신 집행.|계열사 물량과 디지털 비중.|
pol|규제·중국|한한령, 게임 판호, 확률형 아이템 규제.|중국 공연과 판호가 실제로 열리는지 볼 것.|
""")
BANDS = (("게임", "mob pcg plt"), ("음악", "idl tour fan"), ("영상", "drm ott cin ani"), ("광고와 규제", "adv pol"))

COS = _cos("""
259960.KS|크래프톤|Krafton|pcg mob|배틀그라운드
251270.KS|넷마블|Netmarble|mob|모바일
036570.KS|NC|NCSOFT;엔씨소프트;엔씨|mob pcg|리니지·아이온2
263750.KQ|펄어비스|Pearl Abyss|pcg|붉은사막
293490.KQ|카카오게임즈|Kakao Games|mob|모바일
462870.KS|시프트업|Shift Up|mob pcg|니케·스텔라블레이드
225570.KQ|넥슨게임즈|Nexon Games|mob pcg|블루아카이브
112040.KQ|위메이드|Wemade|mob pol|미르
078340.KS|컴투스|Com2uS|mob|서머너즈워
194480.KQ|데브시스터즈|Devsisters|mob|쿠키런
095660.KQ|네오위즈|Neowiz|pcg mob|P의 거짓
069080.KQ|웹젠|Webzen|mob|뮤
181710.KS|NHN|NHN|mob|웹보드·결제
352820.KS|하이브|HYBE|idl tour fan|방탄소년단·위버스
041510.KQ|에스엠|SM Entertainment;SM|idl tour|에스파·NCT
035900.KQ|JYP Ent.|JYP|idl tour|스트레이키즈·트와이스
122870.KQ|와이지엔터테인먼트|YG Entertainment;YG|idl tour|블랙핑크
376300.KQ|디어유|DearU|fan|버블
035760.KQ|CJ ENM|CJ ENM|drm ott idl|티빙·음악
253450.KQ|스튜디오드래곤|Studio Dragon|drm|드라마 제작
036420.KS|콘텐트리중앙|ContentreeJoongAng|drm cin|SLL·메가박스
034120.KS|SBS|SBS|ott drm|방송
160550.KQ|NEW|Next Entertainment World|drm|영화 배급
241840.KQ|에이스토리|AStory|drm|드라마 제작
408900.KQ|스튜디오미르|Studio Mir|ani|애니메이션
419530.KQ|SAMG엔터|SAMG|ani|캐치! 티니핑
207760.KQ|미스터블루|Mr. Blue|ani|웹툰
067160.KQ|SOOP|SOOP;아프리카TV|ott|개인 방송
079160.KS|CJ CGV|CJ CGV|cin|극장
030000.KS|제일기획|Cheil|adv|삼성 광고
214320.KS|이노션|Innocean|adv|현대차 광고
NFLX|넷플릭스|Netflix|ott drm|구독 1위
DIS|디즈니|Disney|ott drm ani|영화·놀이공원
SPOT|스포티파이|Spotify|fan|음악 구독
TTWO|테이크투|Take-Two|pcg|GTA
RBLX|로블록스|Roblox|plt|게임 플랫폼
U|유니티|Unity|plt|게임 엔진
LYV|라이브네이션|Live Nation|tour|공연 1위
WMG|워너뮤직|Warner Music|idl|음반
APP|앱러빈|AppLovin|adv|게임 광고
3659.T|넥슨|Nexon;ネクソン|mob pcg|메이플·던파
7974.T|닌텐도|Nintendo;任天堂|plt pcg|스위치2
6758.T|소니|Sony;ソニー|plt idl|플레이스테이션·음악
9766.T|코나미|Konami;コナミ|pcg mob|게임
9697.T|캡콤|Capcom;カプコン|pcg|몬스터헌터
7832.T|반다이남코|Bandai Namco;バンダイナムコ|ani pcg|건담·게임
0700.HK|텐센트|Tencent;腾讯;騰訊|mob pol ott|세계 최대 게임사
9999.HK|넷이즈|NetEase;网易;網易|mob pcg|게임
UMG.AS|유니버설뮤직|Universal Music|idl|음반 1위
UBI.PA|유비소프트|Ubisoft|pcg|어쌔신크리드
CDR.WA|CD프로젝트|CD Projekt|pcg|폴란드, 위쳐·사이버펑크
089600.KQ|KT나스미디어|나스미디어;Nasmedia|adv|온라인 광고 대행
OMC|옴니콤|Omnicom|adv|세계 최대 광고 그룹(인터퍼블릭 합병)
PUB.PA|퍼블리시스|Publicis|adv|프랑스 광고 그룹
4324.T|덴쓰|Dentsu|adv|일본 최대 광고 그룹
263720.KQ|디앤씨미디어|D&C Media|ani|웹소설·웹툰 제작
WBTN|웹툰엔터테인먼트|WEBTOON Entertainment|ani|네이버웹툰
8136.T|산리오|Sanrio|ani|헬로키티
CNK|시네마크|Cinemark|cin|미국 극장
AMC|AMC엔터테인먼트|AMC Entertainment|cin|세계 최대 극장
""")

CLAIMS = _claims("""
3659.T|mob|한국·중국 이용자|sales|2026-11|3분기 매출 1조 2,312억원, 영업이익 3,718억원으로 업계 1위를 되찾았다. 메이플스토리와 FC가 끌었다.|https://zdnet.co.kr/view/?no=20261113110551
036570.KS|mob|한국·대만 이용자|sales|2026-11|3분기 영업이익이 1,196억원으로 흑자로 돌아섰다. 매출은 90.7% 늘었다. 리니지 클래식과 아이온2 덕이다.|https://zdnet.co.kr/view/?no=20261113110551
259960.KS|pcg|전 세계 이용자|sales|2026-11|3분기 매출은 9,714억원으로 늘었지만 영업이익은 2,250억원으로 35.5% 줄었다. 새 게임 제작비가 들었다.|https://www.techm.kr/news/articleView.html?idxno=157293
251270.KS|mob|전 세계 이용자|sales|2026-11|3분기 영업이익이 504억원으로 44.6% 줄었다. 새 게임 효과가 빠졌다.|https://www.techm.kr/news/articleView.html?idxno=157293
263750.KQ|pcg|전 세계 이용자|sales|2026-11|3분기 매출 1,015억원, 영업이익 207억원이다. 붉은사막 스위치2판을 내년 상반기에 준비한다.|https://www.techm.kr/news/articleView.html?idxno=157293
352820.KS|tour|방탄소년단 팬|sales|2026-11|3분기 매출 1조 5,257억원, 영업이익 1,885억원으로 분기 최대다. 공연 매출만 7,268억원이다.|https://zdnet.co.kr/view/?no=20261103160814
041510.KQ|idl|팬|sales|2026-11|3분기 매출 2,911억원(-10%), 영업이익 355억원(-26%)이다. 새 음반이 적었다.|https://www.mydaily.co.kr/page/view/2026110514511208301
035900.KQ|idl|팬|sales|2026-11|네 기획사 3분기 매출이 2조 2,410억원인데 하이브가 68%를 차지했다. JYP는 역대 최대 매출을 냈다.|https://view.asiae.co.kr/article/2026111200193349592
253450.KQ|drm|넷플릭스·일본·동남아|sales|2026-11|3분기 매출 1,590억원(+16.5%), 영업이익 151억원(+44.4%)이다. 해외 매출이 35% 늘었다.|https://zdnet.co.kr/view/?no=20261105134909
035760.KQ|ott|시청자·광고주|sales|2026-11|3분기 영업이익이 221억원으로 25.5% 늘었고 방송·티빙 쪽이 흑자로 돌아섰다. 순손실은 250억원이다.|https://www.ddaily.co.kr/page/view/2026110514301632511
TTWO|pcg|전 세계 이용자|sales|2026-11|11월 19일 GTA VI를 냈다. 첫날 판매액이 약 38억 달러라고 밝혔다.|https://jokingjoystick.com/news/gta-vi/gta-vi-sales-numbers-explained-why-32-5-million-pre-release-units-3-79-billion-on-day-one-and-third-party-estimates-do-not-add-up/
NFLX|ott|구독자|sales|2026-10|3분기 영업이익이 37% 늘었다. 광고 매출 전망은 낮췄다.|https://247wallst.com/cards/netflix-q3-2026-earnings-nflx-01m5deq0f119rjb4fjrht5sjde
""")

EXPORTS = _prices("""
alb|보이는 물건|음반(CD)·영상 디스크|852349|idl
toy|보이는 물건|완구·캐릭터 인형|9503|ani
prt|보이는 물건|포스터·사진·포토카드|491191|fan
bok|보이는 물건|책|4901|ani
crd|보이는 물건|카드 게임|950440|ani
ear|보이는 물건|이어폰·헤드폰|851830|plt
spt|보이는 물건|운동·골프 용품|9506|fan
str|보이는 물건|기타 등 현악기|9202|fan
con|수입|게임기 수입|<950450|plt
""")

PLANTS = (
    Plant("미국", "테이크투 실적 — GTA VI가 처음 들어가는 분기", "TTWO", "2월", "예정", "회사는 10~12월 판매를 33억 5,000만~35억 달러로 잡았습니다"),
    Plant("한국", "펄어비스 붉은사막 스위치2판", "263750.KQ", "상반기", "준비 중", "회사가 11월에 밝힌 계획"),
    Plant("미국", "GTA VI PC판", "TTWO", "미정", "발표 전", "1분기 출시설이 있지만 회사가 확인하지 않았습니다"),
)

_W = r"게임|신작|엔터|음반|공연|투어|콘서트|아이돌|드라마|영화|콘텐츠|OTT|웹툰|애니|극장|광고|팬|방송|game|gaming|concert|tour|album|music|streaming|film|movie|drama|anime|content|subscriber|entertainment|ゲーム|游戏|遊戲|音楽"
TOPIC = Topic(
    key="ind_play", emoji="🎮", title="게임·엔터·콘텐츠", short="게임·엔터", unit="분야", db="industry/play.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="게임·엔터", core=re.compile(_W + r"|판호|한한령|티빙|웨이브|위버스|console|launch|box office", re.I),
    strong=re.compile(r"게임|드라마|영화|음반|공연|콘텐츠|방송|웹툰|퍼블리싱|애니메이션", re.I), weak=re.compile(r"(?!)"),
    kinds=(("mob", r"게임|퍼블리싱"), ("tour", r"공연|콘서트"), ("idl", r"음반|음원|아티스트"), ("drm", r"드라마|영화|제작"), ("ani", r"웹툰|애니|캐릭터"), ("ott", r"방송|중계|OTT"), ("adv", r"광고")),
    what="**게임·엔터·콘텐츠** 새 게임 출시·성과·연기, 투어 규모와 음반 판매, 드라마·영화 공급계약, OTT 합병·요금제, 중국 판호·공연 재개, 분기 실적", skip="증권사 목표가·주가 등락·연예인 사생활은 빼십시오. 게임은 출시일과 지역을, 투어는 도시·회차를, 계약은 상대와 금액을 적으십시오.", weak_word="용도 미상 계약")

PLAY = Industry(
    key="play", topic=TOPIC, bands=BANDS, page="ind_play.html", hint="크래프톤, 하이브, 넷플릭스",
    lead="한 작품, 한 그룹이 한 해를 정하는 산업입니다. 음악은 방탄소년단이 돌아온 하이브로 쏠렸고, 게임은 오래된 이름을 가진 회사가 이겼습니다.",
    market=("네 기획사의 3분기 매출은 2조 2,410억원이고 하이브가 68%를 차지했습니다.", "https://view.asiae.co.kr/article/2026111200193349592"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|순손실|판매|출시(?:했|한|됐)|관객|흥행|냈다|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|profit|sold|launched|released|売上|営業利益|营收|收入",
          "order": r"계약|체결|편성|확정|인수|합병|공급|판호|승인|contract|agree|acquir|merge|approve|licen[sc]|sign",
          "test": r"테스트|시범|사전예약|협의|심사|추진|beta|test|pre-?order|review|negotiat|\bMOU\b"},
    labels={"sales": "출시·실적", "order": "계약·확정", "test": "시험·심사", "plan": "계획", "": "근거 없음"},
    steps="sales=출시·공연했거나 분기 실적으로 나왔다, order=공급계약·합병·판호가 정해졌다, test=시험 서비스·사전예약·심사 중, plan=계획·전망",
    plants=PLANTS, plant_note="2027년 날짜입니다. 2026-12-26에 확인했고 출시는 자주 밀립니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="게임·음원·드라마는 통관을 거치지 않아 여기 없습니다. 보이는 것은 음반과 상품뿐이라 산업 전체의 수출이 아닙니다.", fact="다음 작품이 언제 나오나, 한 작품에 얼마나 기대나")
