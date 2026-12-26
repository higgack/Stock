"""🤖 휴머노이드 — 부위, 관련 상장사, 납품·계약 근거(사람이 찾아 적은 첫 목록). 매주 새 근거는 `bot.humanoid` 가 더한다.

단계는 **근거가 말하는 만큼만** 적는다. 근거가 없는 회사는 '후보'(그 부품을 만들지만 휴머노이드 납품은 확인되지 않음)다.
근거는 2026-12-26 에 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름과 로봇 언급을 대조하고 그 결과를 화면에 적는다.
"""
from __future__ import annotations

import re
from typing import NamedTuple

STAGES = {"sales": "매출 발생", "order": "수주·계약", "test": "시제품·협의", "plan": "개발·계획", "": "후보",
          "rb": "로봇 계약", "cut": "축소·지연", "end": "취소·해지"}
RANK = {"sales": 4, "order": 3, "test": 2, "plan": 1, "": 0, "rb": 0, "cut": 0, "end": 0}     # 0 = 회사 단계를 올리지 않는다


class Part(NamedTuple):
    key: str
    name: str
    x: int                  # 그림 위 자리
    y: int
    what: str
    watch: str              # 투자에서 볼 점
    hs: tuple[str, ...]     # 각국 수입 통계로 볼 품목(전부 휴머노이드보다 넓다)


PARTS = (
    Part("maker", "완성 로봇", 110, 24, "로봇을 설계·조립해 파는 회사. 판매 대수가 부품 전체의 수요를 정한다.", "발표한 목표가 아니라 고객에게 넘긴 대수를 볼 것.", ("842870",)),
    Part("eye", "눈 — 카메라·라이다", 110, 58, "여러 대의 카메라와 거리 센서로 주변을 본다. 스마트폰·자동차 부품사가 그대로 들어온다.", "대당 카메라 수와 단가. 자동차용과 같은 생산선을 쓰면 이익이 빨리 난다.", ()),
    Part("ai", "두뇌 — AI 칩·학습 자료", 110, 118, "몸 안에서 실시간으로 판단하는 칩과, 동작을 가르치는 데이터·소프트웨어.", "칩은 소수 회사가 쥐고 있다. 학습 자료는 아직 시험 계약이 많다.", ()),
    Part("batt", "배터리", 110, 170, "2~4시간 움직일 전기를 작은 몸통에 담는다. 순간 출력이 큰 원통형이 주로 쓰인다.", "대당 용량이 전기차의 수십 분의 1이라, 대수가 크게 늘기 전에는 매출 비중이 작다.", ("850760",)),
    Part("act", "관절 구동기(액추에이터)", 62, 104, "모터·감속기·제어기를 한 덩어리로 묶은 관절. 한 대에 20~40개가 들어가고 원가에서 가장 크다.", "완성 로봇 회사가 직접 만들려는 부분이라 설계까지 맡는지, 조립만 맡는지가 갈린다.", ()),
    Part("red", "감속기", 44, 168, "모터의 빠른 회전을 힘으로 바꾼다. 얇은 하모닉(파동) 방식과 튼튼한 유성 방식이 나뉜다.", "값이 비싸 유성 방식으로 바꾸려는 움직임이 있다. 일본 독점이 중국·한국·대만으로 풀리는 중이다.", ("848340",)),
    Part("motor", "모터·자석", 158, 104, "틀 없는 토크 모터와 손가락용 초소형 모터. 힘은 희토류 자석에서 나온다.", "중국이 자석 수출을 조이면 값과 납기가 함께 흔들린다.", ("850131", "850151", "850511")),
    Part("sense", "힘·촉각·위치 센서", 176, 168, "관절에 걸리는 힘과 손끝의 감촉, 회전 각도를 잰다.", "표준이 없어 회사마다 방식이 다르다. 시제품 단계가 많다.", ()),
    Part("hand", "로봇 손", 36, 236, "손가락마다 초소형 모터·나사·힘줄이 들어가 가장 만들기 어렵다.", "수명이 짧아 교체 수요가 생길 수 있다. 설계가 자주 바뀌어 납품사도 바뀐다.", ()),
    Part("screw", "볼·롤러 스크류", 84, 292, "회전을 미는 힘으로 바꿔 허벅지·종아리를 움직인다. 유성 롤러 스크류는 연삭 기계가 병목이다.", "공작기계·반도체 장비용과 같은 회사라 본업 경기와 섞인다.", ("848340",)),
    Part("brg", "베어링", 136, 366, "관절마다 들어가는 얇은 교차 롤러 베어링.", "단가가 낮아 휴머노이드만으로 실적이 바뀌기 어렵다.", ("848210",)),
)
BY_PART = {p.key: p for p in PARTS}


class Co(NamedTuple):
    tk: str
    name: str
    en: str                 # 원문에서 찾을 다른 이름('|' 로 여럿)
    parts: tuple[str, ...]
    what: str


_C = """
437730.KQ|삼현|Samhyun|act|모터·감속기·제어기 일체형 구동기
108490.KQ|로보티즈|ROBOTIS|act|소형 구동기와 자체 휴머노이드
012330.KS|현대모비스|Hyundai Mobis;Mobis|act|아틀라스용 구동기
204320.KS|HL만도|Mando|act|자동차 조향 기술 기반 구동기
066570.KS|LG전자|LG Electronics|act maker|구동기 '악시움'과 가정용 로봇
160190.KQ|하이젠알앤엠|Higen|motor act|서보 모터·구동기
389500.KQ|에스비비테크|SBB Tech|red|하모닉 감속기
058610.KQ|에스피지|SPG|red act|감속기·소형 구동기
059270.KQ|해성티피씨|Haesung TPC|red|사이클로이드 감속기
101170.KQ|우림피티에스|Woorim|red|정밀 기어·감속기
012200.KS|계양전기|Keyang|motor|소형 모터
277810.KQ|레인보우로보틱스|Rainbow Robotics|maker act|삼성전자 자회사 로봇 회사
005930.KS|삼성전자|Samsung|maker|공장용 휴머노이드 개발
005380.KS|현대차|Hyundai Motor;현대자동차|maker|보스턴다이나믹스 최대주주
454910.KS|두산로보틱스|Doosan Robotics|maker|협동로봇
348340.KQ|뉴로메카|Neuromeka|maker|협동로봇
011070.KS|LG이노텍|LG Innotek|eye|로봇용 카메라·센싱 부품
009150.KS|삼성전기|Samsung Electro-Mechanics|eye|휴머노이드용 카메라 모듈
475400.KQ|씨메스|CMES|eye ai|로봇 눈·판단 소프트웨어
464080.KQ|에스오에스랩|SOS LAB|eye|고정형 라이다
373220.KS|LG에너지솔루션|LG Energy Solution;LG엔솔|batt|원통형 배터리
006400.KS|삼성SDI|Samsung SDI|batt|로봇 전용 배터리 공동 개발
307180.KQ|아이엘|IL Science;아이엘사이언스|hand|중국 로봇 손 국내 독점 공급
267250.KS|HD현대|HD Hyundai|hand maker|HD현대로보틱스 모회사
TSLA|테슬라|Tesla|maker|옵티머스
AGLT|어질리티 로보틱스|Agility Robotics|maker|물류용 휴머노이드 '디지트'
NVDA|엔비디아|NVIDIA|ai|로봇용 AI 칩·기반 모델
QCOM|퀄컴|Qualcomm|ai|로봇용 저전력 칩
AMBA|암바렐라|Ambarella|ai eye|영상 AI 칩
MBLY|모빌아이|Mobileye|ai maker|자율주행 기술의 로봇 확장
INOD|이노데이터|Innodata|ai|로봇 학습 자료
INDI|인디 세미컨덕터|indie Semiconductor|eye sense|로봇용 센서 칩
HSAI|허사이|Hesai|eye|라이다
OUST|아우스터|Ouster|eye|라이다
APTV|앱티브|Aptiv|sense|센서·배선
ALGM|알레그로 마이크로|Allegro|sense motor|전류·위치 센서
NOVT|노반타|Novanta|sense motor|힘 센서·정밀 모터
ALNT|얼라이언트|Allient|motor|틀 없는 모터
RRX|리걸 렉스노드|Regal Rexnord|motor red|모터·감속기
TKR|팀켄|Timken|brg red|베어링·정밀 감속기
MP|MP 머티리얼즈|MP Materials|motor|희토류 자석
TER|테러다인|Teradyne|maker|협동로봇 유니버설 로봇
2049.TW|하이윈(上銀)|上銀;Hiwin;HIWIN|screw red|볼 스크류·직선 가이드·하모닉
1597.TW|cpc(直得)|直得|screw|초소형 직선 가이드
1536.TW|호타(和大)|和大;Hota|red|정밀 기어·감속기
2464.TW|미를(盟立)|盟立;Mirle|red act|감속기·관절 모듈
4583.TW|에이펙스(台灣精銳)|台灣精銳;Apex Dynamics|red|유성 감속기
4576.TW|하이윈 마이크로|大銀微系統;Hiwin Mikrosystem|motor|토크 모터
4430.TW|야오이(耀億)|耀億;Yao I|hand|로봇 힘줄용 와이어
2308.TW|델타전자|台達電;Delta Electronics|motor|서보·전원
2317.TW|폭스콘(훙하이)|鴻海;Foxconn;Hon Hai|maker|로봇 위탁생산
2359.TW|솔로몬|所羅門;Solomon|ai eye|3차원 비전
6324.T|하모닉드라이브|ハーモニック;Harmonic Drive|red|하모닉 감속기 원조
6268.T|나브테스코|ナブテスコ;Nabtesco|red|대형 관절 감속기
6481.T|THK|THK|screw|직선 가이드·볼 스크류
6471.T|일본정공(NSK)|日本精工;NSK|brg screw|베어링·볼 스크류
6594.T|니덱|ニデック;Nidec|motor red|모터
6506.T|야스카와전기|安川;Yaskawa|motor maker|서보·산업용 로봇
688836.SS|유니트리|Unitree;宇树|maker|판매 대수 상위 휴머노이드
9880.HK|유비테크|UBTech;UBTECH;优必选|maker|공장용 휴머노이드 '워커'
9868.HK|샤오펑|XPeng;小鹏|maker|휴머노이드 '아이언'
002050.SZ|산화즈쿵|Sanhua;三花|act|직선 구동기
601689.SS|퉈푸그룹|Tuopu;拓普|act|구동기 조립
688017.SS|리더드라이브|Leaderdrive;Leader Harmonious;绿的谐波|red|중국 하모닉 감속기
2498.HK|로보센스|RoboSense;速腾|eye|라이다
SHA0.DE|셰플러|Schaeffler|act brg screw|구동기·베어링
030530.KQ|원익홀딩스|Wonik Holdings;Wonik Robotics;원익로보틱스|hand|로봇 손 '알레그로 핸드'
300750.SZ|CATL|CATL;宁德时代|batt|세계 1위 배터리
6752.T|파나소닉|Panasonic;パナソニック|batt|원통형 배터리
SKF-B.ST|SKF|SKF|brg|베어링
6472.T|NTN|NTN|brg|베어링
TEL|TE 커넥티비티|TE Connectivity|sense|센서·커넥터
"""
COS = tuple(Co(t, n, e, tuple(p.split()), w) for t, n, e, p, w in (ln.split("|") for ln in _C.strip().splitlines()))
BY_TK = {c.tk: c for c in COS}


class Claim(NamedTuple):
    tk: str
    part: str
    who: str                # 고객 또는 상대
    stage: str
    ym: str                 # 근거가 나온 달
    text: str
    url: str
    of: str = ""            # 취소·축소 소식이 가리키는 앞선 근거의 번호


class Topic(NamedTuple):
    key: str
    emoji: str
    title: str
    short: str               # 문장 속 이름 — "휴머노이드 소식이 아님"
    unit: str                # 나누는 칸의 이름 — 부위 / 분야
    db: str                  # ~/.tradingagents 아래 파일
    parts: tuple[Part, ...]
    cos: tuple[Co, ...]
    claims: tuple[Claim, ...]
    about: re.Pattern        # 원문에 있어야 할 말(느슨)
    about_word: str
    core: re.Pattern         # 새 근거의 인용문·원문에 있어야 할 말(엄격)
    strong: re.Pattern       # 공시에 이것이 적힌 계약만 단계를 올린다
    weak: re.Pattern         # 목록 회사의 관련 품목 계약 — 용도 미상
    kinds: tuple[tuple[str, str], ...]
    what: str                # AI 에게 찾으라고 할 것
    skip: str                # 빼라고 할 것
    weak_word: str           # 용도 미상 계약의 이름표
    quiet_weak: bool = False # 용도 미상 계약은 알림에서 뺀다(건수가 많은 주제)


_L = """
437730.KQ|act|북미 휴머노이드 회사(비공개)|order|2026-09|관절 구동기 양산 물량을 수주했다. 12월 첫 공급 예정이며 물량과 금액은 비공개다.|https://zdnet.co.kr/view/?no=20260921094734
389500.KQ|red|국내 로봇 제조사|order|2026-07|휴머노이드용 정밀 감속기 공급 계약. 정정 공시 기준 약 22.8억원으로 2025년 매출의 31.7%다.|https://www.chickstockfi.com/disclosures/20260728900574
108490.KQ|act|여러 로봇 회사|sales|2026-11|2026년 3분기까지 구동기 약 33만 개를 출하했고 주문이 생산을 앞선다. 휴머노이드가 아닌 로봇용도 들어 있다.|https://zdnet.co.kr/view/?no=20261118172907
012330.KS|act|보스턴다이나믹스|test|2026-07|아틀라스용 구동기 시제품을 생산한다. 실제 양산 공급은 2028년으로 예상된다.|https://www.etoday.co.kr/news/view/2642142
204320.KS|act|북미 고객사|plan|2026-12|2027년 미국 생산라인, 2028년 매출을 목표로 수주 활동을 시작한다.|https://thetracker.co.kr/View.aspx?No=4327090
058610.KQ|red|북미 고객사|test|2026-11|감속기·구동기 표본을 공급하며 협의 중이다. 수주는 확정되지 않았다.|https://www.incheonilbo.com/news/articleView.html?idxno=1338679
277810.KQ|maker|삼성전자|sales|2026-11|2026년 3분기까지 삼성전자 관련 매출이 118억원으로 2025년 한 해(104억원)를 넘었다. 휴머노이드가 아닌 로봇이 섞여 있다.|https://m.news.nate.com/view/20261123n05153
005930.KS|maker|자사 공장|plan|2026-12|2027년 하반기 제조·물류 현장에 투입하는 계획이 보도됐다.|https://www.datasom.co.kr/news/articleView.html?idxno=211076
005380.KS|maker|그룹 공장|plan|2026-08|아틀라스 관절 시제품 생산에 들어갔고 2028년 미국 공장 투입을 준비한다.|https://news.tf.co.kr/read/economy/2347297.htm
011070.KS|eye|보스턴다이나믹스 등|sales|2026-08|로봇용 센싱 부품을 양산해 연 수백억원대 매출이 난다고 회사가 밝혔다. 비전 시스템은 보스턴다이나믹스와 공동 개발한다.|https://www.etoday.co.kr/news/view/2644724
009150.KS|eye|북미 고객사|sales|2026-08|3분기부터 휴머노이드용 카메라 모듈을 양산 공급한다는 보도. 고객 이름은 공개되지 않았다.|https://www.etoday.co.kr/news/view/2644724
475400.KQ|eye|레인보우로보틱스|plan|2026-11|휴머노이드의 눈과 두뇌를 함께 개발하기로 했다.|https://www.datatooza.com/article/202611301007247950661c44de84_80
373220.KS|batt|테슬라·현대차|test|2026-02|두 회사 로봇에 배터리를 공급한다는 보도. 회사가 확인하지 않았고 매체마다 내용이 다르다.|https://www.livebiz.today/news/articleView.html?idxno=200655
006400.KS|batt|현대차·기아|plan|2025-02|로봇 전용 배터리를 함께 개발하기로 했다. 아틀라스 탑재 보도도 있으나 회사 확인은 없다.|https://v.daum.net/v/4rh5lnWAWa
307180.KQ|hand|자이노바(중국)|order|2026-11|중국 로봇 손 회사 제품의 국내 독점 공급 계약. 만드는 것이 아니라 들여와 파는 계약이다.|https://www.hankyung.com/article/202611234083i
267250.KS|hand|에이딘로보틱스|plan|2026-09|촉각 센서 회사에 130억원을 투자해 다섯 손가락 로봇 손을 공동 개발한다.|https://www.fetv.co.kr/news/articleView.html?idxno=310031
TSLA|maker|자사 공장|plan|2026-10|분기 보고서에 대량 생산을 준비 중이라고 적었다. 외부 고객에게 넘긴 대수는 없다.|https://www.sec.gov/Archives/edgar/data/0001318605/000162828026066775/tsla-20260930.htm
AGLT|maker|물류·제조 고객|order|2026-11|차세대 디지트에 3억 달러 넘는 다년 주문을 확보했다고 공시했다. 성능 등 조건이 붙어 있다.|https://www.sec.gov/Archives/edgar/data/0002074973/000143774926040038/ex_1059412.htm
NVDA|ai|어질리티 로보틱스|test|2026-11|산업용 휴머노이드 안전 플랫폼(Halos)의 첫 협력사로 어질리티가 참여한다.|https://www.sec.gov/Archives/edgar/data/0002074973/000143774926040038/ex_1059412.htm
MBLY|ai|자체 사업|plan|2026-01|자율주행 기술을 휴머노이드로 넓히겠다고 밝혔다.|https://www.sec.gov/Archives/edgar/data/1910139/000110465926005578/tm263599d1_ex99-1.htm
INOD|ai|로봇 연구소들|test|2026-11|휴머노이드 학습 자료를 시험 공급 중. 성공하면 2027년 매출 약 700만 달러로 회사가 추산했다.|https://www.sec.gov/Archives/edgar/data/0000903651/000110465926123324/tm2628333d1_ex99-1.htm
INDI|eye|애지봇·유니트리·피규어|order|2026-11|세 회사에 센서 칩이 채택됐다. 일부 로봇은 대당 100달러 넘는 부품이 들어간다고 회사가 밝혔다.|https://6ix.com/event/indie-semiconductor-inc-indi-q3-2026-earnings-call
HSAI|eye|여러 휴머노이드 회사|order|2026-08|휴머노이드 회사들에서 주문을 받았다고 실적 자료에 적었다.|https://www.sec.gov/Archives/edgar/data/0001861737/000110465926098050/tm2623467d1_ex99-2.htm
ALGM|sense|중국 대형 휴머노이드 회사들|order|2026-07|전류 센서가 채택됐다고 실적 발표에서 밝혔다.|https://earningscalls.dev/blog/humanoid-robots-are-a-supplier-story
2049.TW|screw|미국 휴머노이드 회사|order|2026-11|소형 볼 스크류·직선 가이드를 소량 출하했다. 유성 롤러 스크류는 연말 양산 목표이고 손 부위는 따내지 못했다.|https://finance.biggo.com/news/TW_2049.TW_2026-11-10
1536.TW|red|테슬라·앱트로닉|test|2026-08|두 회사 로봇의 감속기 공급망에 들어갔다고 알려졌다. 1분기까지 회사는 적자다.|https://www.pocket.tw/school/articles/6763/
4430.TW|hand|미국 고객사|test|2026-08|로봇 힘줄용 와이어 시험 주문을 받았다. 2027년 최대 500만 달러를 예상한다고 회사가 밝혔다.|https://finance.biggo.com/news/TW_4430.TW_2026-08-18
6324.T|red|북미 휴머노이드 회사 등|order|2026-11|AI 로봇용 주문이 이어지고, 북미 고객 한 곳은 2026년 생산을 2025년의 약 3배로 늘릴 계획이라고 설명했다.|https://finance.biggo.jp/quote/6324.T/earnings-call/JP_6324.T_2026-11-19
688836.SS|maker|연구·교육·상업 고객|sales|2026-10|3분기 매출 6.65억 위안(+69.9%). 대수는 공개하지 않았고 네발 로봇 매출이 섞여 있다.|https://humanoid4rent.com/en/blog/humanoid-robot-deliveries-reported-q3-2026
9880.HK|maker|제조 공장|sales|2026-08|상반기 실물 크기 휴머노이드 921대를 팔았다.|https://humanoid4rent.com/en/blog/humanoid-robot-deliveries-reported-q3-2026
002050.SZ|act|테슬라|test|2026-09|양산 협력사 인증을 받았다는 보도. 테슬라는 공급사를 공개하지 않았고 주문 금액은 매체마다 다르다.|https://www.allthings-elon.com/articles/tesla-optimus-china-suppliers-mass-production-2026-09-21
601689.SS|act|테슬라|test|2026-09|양산 협력사 인증을 받았다는 보도. 테슬라는 공급사를 공개하지 않았다.|https://www.allthings-elon.com/articles/tesla-optimus-china-suppliers-mass-production-2026-09-21
SHA0.DE|act|휴머노이드(영국)|order|2026-05|2031년까지 바퀴형 로봇 관절 구동기의 절반 이상을 공급하는 계약.|https://thehumanoid.ai/humanoid-secures-landmark-deal-with-schaeffler-to-deploy-thousands-of-humanoid-robots/
SHA0.DE|act|중국 고객 두 곳 등|order|2026-10|휴머노이드 수주잔고가 약 4억 유로로 늘었다.|https://quartr.com/events/schaeffler-ag-sha0-q3-2026-tu_3Y5EpV4z
SHA0.DE|act|헥사곤 로보틱스|order|2026-04|회전 구동기를 공급하고 그 로봇을 자사 공장에 들인다.|https://www.schaeffler.com/en/media/press-releases/press-releases-detail.jsp?id=88184987
"""
CLAIMS = tuple(Claim(*ln.split("|")) for ln in _L.strip().splitlines())

# 시장 크기 — 조사회사 추정치라 '추정' 이라고 적는다
MARKET = ("전 세계 출하: 2026년 3분기 1만 6천 대 이상, 올해 누적 3만 8천 대 이상(카운터포인트 추정). 애지봇 28.8% · 유니트리 26.1% · 유비테크 19.8%.",
          "https://specslib.com/en/news/counterpoint-q3-2026-humanoid-shipments-top-16000-agibot-leads/")
