"""📱 디스플레이·전자부품 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
oled|OLED 패널|스스로 빛을 내는 화면. 스마트폰·TV·노트북에 쓴다.|아이폰에 몇 %를 넣는지. 중국 회사가 같은 자리에 들어오는지 볼 것.|
lcd|LCD 패널|뒤에서 불을 비추는 화면. 이제 중국이 값을 정한다.|중국 공장이 가동을 줄이면 값이 오른다.|
dmt|디스플레이 소재|빛을 내는 유기물, 접히는 유리, 필름.|패널이 새 구조로 바뀔 때 소재가 갈린다. 고객이 몇 곳인지 볼 것.|
deq|디스플레이 장비|패널 공장에 들어가는 증착기·레이저 장비.|8.6세대 새 공장 발주가 몇 번 나오나. 한 번 나오고 끝나는 매출이다.|
mlc|MLCC·수동부품|전기를 담았다 내보내는 쌀알 크기 부품. 모든 전자제품에 들어간다.|AI 서버는 비싼 대용량을 많이 쓴다. 값이 오르는지, 공장이 꽉 찼는지 볼 것.|
sub|반도체 기판(FC-BGA)|칩과 메인보드를 잇는 판.|AI 서버용인지 PC용인지에 따라 이익이 크게 다르다.|
pcb|메인보드·네트워크 기판(MLB)|수십 층을 쌓은 회로판과 그 원판(CCL).|AI 서버와 스위치에 쓰인다. 고객 승인과 증설 속도를 볼 것.|
cfl|구리 포일·전자소재|회로와 배터리에 쓰는 얇은 구리막.|AI 서버용 저손실 포일로 옮겨 가는지 볼 것.|
cam|카메라 모듈·센서|스마트폰과 자동차의 눈.|애플 한 곳에 기대는지, 환율에 이익이 흔들리는지 볼 것.|
fpc|연성기판·접는 부품|휘어지는 회로와 폴더블 경첩.|폴더블이 몇 대 팔리나. 애플이 들어오면 판이 커진다.|
set|완제품(폰·TV·가전)|부품을 사는 쪽.|메모리 값이 올라 폰 값이 오르고 덜 팔리는지 볼 것.|
""")
BANDS = (("화면", "oled lcd dmt deq"), ("AI 서버가 끄는 부품", "mlc sub pcb cfl"), ("스마트폰이 끄는 부품", "cam fpc"), ("사는 쪽", "set"))

COS = _cos("""
034220.KS|LG디스플레이|LG Display|oled lcd|아이폰·TV OLED
005930.KS|삼성전자|Samsung Electronics;Samsung Display|oled set|삼성디스플레이 모회사
066570.KS|LG전자|LG Electronics|set|TV·가전
009150.KS|삼성전기|Samsung Electro-Mechanics|mlc sub cam|MLCC·FC-BGA
011070.KS|LG이노텍|LG Innotek|cam sub|아이폰 카메라
353200.KS|대덕전자|Daeduck|sub pcb|반도체·네트워크 기판
007660.KS|이수페타시스|Isu Petasys|pcb|AI 서버 고다층 기판
222800.KQ|심텍|Simmtech|sub|메모리 기판
356860.KQ|티엘비|TLB|pcb|메모리 모듈 기판
007810.KS|코리아써키트|Korea Circuit|pcb sub|기판
000150.KS|두산|Doosan|pcb|AI 서버용 CCL
090460.KS|비에이치|BH|fpc|아이폰 연성기판
051370.KQ|인터플렉스|Interflex|fpc|연성기판
060720.KQ|KH바텍|KH Vatec|fpc|폴더블 경첩
441270.KQ|파인엠텍|Fine M-Tec|fpc|폴더블 내장 힌지
148150.KQ|세경하이테크|SK Hi-Tech|fpc dmt|폴더블 필름
178920.KS|PI첨단소재|PI Advanced Materials|fpc dmt|폴리이미드 필름
213420.KQ|덕산네오룩스|Duksan Neolux|dmt|OLED 소재
317330.KQ|덕산테코피아|Duksan Techopia|dmt|OLED 중간체
272290.KQ|이녹스첨단소재|INNOX|dmt|OLED 필름
265520.KQ|AP시스템|AP Systems|deq|레이저 결정화
171090.KQ|선익시스템|Sunic System|deq|증착기
083930.KQ|아바코|Avaco|deq|디스플레이·배터리 장비
056190.KQ|에스에프에이|SFA|deq|물류 장비
001820.KS|삼화콘덴서|Samwha Capacitor|mlc|콘덴서
009470.KS|삼화전기|Samwha Electric|mlc|전해콘덴서
078600.KQ|대주전자재료|Daejoo|mlc cfl|전자재료
005070.KS|코스모신소재|Cosmo AM&T|mlc|MLCC용 필름
020150.KS|롯데에너지머티리얼즈|Lotte Energy Materials|cfl|구리 포일
336370.KS|솔루스첨단소재|Solus|cfl dmt|구리 포일·OLED 소재
097520.KS|엠씨넥스|MCNEX|cam|카메라 모듈
091700.KQ|파트론|Partron|cam|카메라·센서
192650.KS|드림텍|Dreamtech|cam|센서 모듈
033240.KS|자화전자|Jahwa|cam|손떨림 보정
046890.KQ|서울반도체|Seoul Semiconductor|dmt|LED
AAPL|애플|Apple|set|아이폰
GLW|코닝|Corning|dmt|유리·광섬유
OLED|유니버설디스플레이|Universal Display|dmt|OLED 소재 특허
APH|암페놀|Amphenol|pcb|커넥터
TTMI|TTM테크놀로지스|TTM|pcb|서버·방산 기판
VSH|비셰이|Vishay|mlc|수동부품
6981.T|무라타|Murata;村田|mlc|MLCC 1위
6762.T|TDK|TDK|mlc|배터리·센서
6976.T|타이요유덴|Taiyo Yuden;太陽誘電|mlc|MLCC
4062.T|이비덴|Ibiden;イビデン|sub|AI 칩 기판
6758.T|소니|Sony;ソニー|cam set|이미지 센서
6740.T|재팬디스플레이|Japan Display|lcd|패널
3037.TW|유니마이크론|Unimicron;欣興|sub pcb|기판
2327.TW|야교|Yageo;國巨|mlc|수동부품
2368.TW|골드서킷|Gold Circuit;金像電|pcb|서버 기판
2383.TW|EMC(台光電)|Elite Material;台光電|pcb|CCL
3008.TW|라간|Largan;大立光|cam|렌즈
2409.TW|AUO|AUO;友達|lcd|패널
000725.SZ|BOE|BOE;京东方|oled lcd|중국 최대 패널
000100.SZ|TCL테크|TCL;TCL科技|lcd oled|CSOT 모회사
002475.SZ|럭스쉐어|Luxshare;立讯|set|애플 조립
1810.HK|샤오미|Xiaomi;小米|set|스마트폰
161580.KQ|필옵틱스|Philoptics|deq|레이저 가공
255440.KQ|야스|YAS|deq|OLED 증착원
5201.T|AGC|AGC|dmt|덮개 유리·기판 유리
5706.T|미쓰이금속|Mitsui Kinzoku;三井金属|cfl|얇은 전해 구리 포일
""")

CLAIMS = _claims("""
009150.KS|mlc|AI 서버 회사|sales|2026-10|3분기 매출 3조 7,633억원(+30%), 영업이익 6,910억원(+165%)으로 분기 최대다. MLCC 매출이 36% 늘었고 값도 올랐다.|https://www.thebigdata.co.kr/view.php?ud=2026102813505190440ecbf9426b_23
009150.KS|sub|AI 가속기·네트워크 회사|order|2026-12|AI 서버용 기판 공장에 6조 7,800억원을 들인다. 세종에 4조 2,700억원, 베트남에 2조 5,100억원이다.|https://www.smartbizn.com/news/articleView.html?idxno=163337
011070.KS|cam|애플|sales|2026-10|3분기 매출이 처음 6조원을 넘었지만 영업이익은 948억원으로 53.4% 줄었다. 원화가 갑자기 비싸진 탓이다.|https://www.asiatime.co.kr/article/20261028500332
011070.KS|sub|반도체 회사|order|2026-12|반도체 기판에 약 3조원을 투자한다. 지금은 PC용 기판에 머물러 있다.|https://www.smartbizn.com/news/articleView.html?idxno=163337
353200.KS|sub|반도체·AI 서버 회사|sales|2026-10|3분기 영업이익이 878억 7,100만원으로 259.4% 늘었다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=711448
007660.KS|pcb|AI 서버 회사|order|2026-11|대구에 고다층 기판 7공장을 짓는 5,000억원 투자협약을 맺었다.|https://www.vlsi.kr/ko/supply-chain-check-2026-11-03-ko/
034220.KS|oled|애플 등|sales|2026-10|3분기 매출 6조 2,770억원, 영업이익 2,506억원이다. 직전 분기 적자에서 벗어났지만 1년 전보다 42% 줄었다.|https://dealsite.co.kr/articles/171146
213420.KQ|dmt|패널 회사|sales|2026-11|3분기 영업이익이 239억 6,200만원으로 36.9% 늘었다. 새 OLED 소재가 양산에 들어갔다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=712888
272290.KQ|dmt|패널 회사|sales|2026-11|3분기 영업이익이 약 73억원으로 64.6% 줄고 순손실을 냈다.|https://news.jkn.co.kr/post/1070176
178920.KS|fpc|스마트폰 부품사|sales|2026-10|3분기 매출은 18.8% 줄었는데 영업이익은 125억원으로 약 8% 늘었다. 스마트폰 수요가 둔했다.|https://zdnet.co.kr/view/?no=20261028080537
6981.T|mlc|AI 서버 회사|order|2026-10|콘덴서 생산을 두 배로 늘리려고 1조엔을 들인다. 새 공장은 2028년에 돈다.|https://theinference.org/article/murata-s-shares-fell-7-7-even-as-it-pledged-1-trillion-for-capacitor-capacity-that-lands-in-2028
""")

EXPORTS = _prices("""
pan|화면|디스플레이 모듈(OLED·LCD)|8524|oled
dpt|화면|디스플레이 부품|852990|dmt
pol|화면|편광판|9001200000|lcd
mlc|부품|MLCC|8532240000|mlc
pcb|부품|인쇄회로기판|853400|pcb
cam|부품|카메라|852589|cam
foi|부품|구리 포일|7410|cfl
ind|부품|인덕터·코일|850450|mlc
con|부품|커넥터·소켓|853669|pcb
xtl|부품|수정진동자·필터|854160|cam
spk|부품|스피커|851829|set
deq|장비|디스플레이 제조장비|848630|deq
pho|완제품|스마트폰|851713|set
tv|완제품|TV|852872|set
""")

PLANTS = (
    Plant("세종·베트남", "삼성전기 AI 서버용 기판 공장 증설", "009150.KS", "6.78조원", "투자 결정", "세종 4조 2,700억원, 베트남 2조 5,100억원"),
    Plant("대구", "이수페타시스 7공장(고다층 기판)", "007660.KS", "5,000억원", "협약", "대구국가산업단지"),
    Plant("한국", "LG이노텍 반도체 기판 투자", "011070.KS", "약 3조원", "투자 결정", "2026년 12월 발표"),
    Plant("일본", "무라타 콘덴서 증설", "6981.T", "1조엔", "발표", "2028년 가동"),
)

_W = r"디스플레이|OLED|LCD|패널|MLCC|콘덴서|기판|PCB|카메라\s*모듈|스마트폰|폴더블|동박|전자부품|FPCB|CCL|display|panel|capacitor|substrate|printed circuit|circuit board|smartphone|foldable|iPhone|component|camera|FC-?BGA|\bABF\b|\bHDI\b|패키지|载板|載板|显示|面板|電子|被動|コンデンサ|部品"
TOPIC = Topic(
    key="ind_parts", emoji="📱", title="디스플레이·전자부품", short="전자부품", unit="분야", db="industry/parts.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="디스플레이·전자부품", core=re.compile(_W + r"|증착|힌지|센서|가전|\bTV\b|package|hinge|sensor", re.I),
    strong=re.compile(r"디스플레이|\bOLED\b|\bMLCC\b|인쇄회로|\bPCB\b|카메라\s*모듈|동박|패널", re.I), weak=re.compile(r"(?!)"),
    kinds=(("deq", r"장비|제조라인"), ("sub", r"FC-?BGA|패키지\s*기판|반도체\s*기판"), ("pcb", r"PCB|인쇄회로|기판|CCL"), ("mlc", r"MLCC|콘덴서"), ("cfl", r"동박"), ("cam", r"카메라|센서"), ("fpc", r"FPCB|연성|힌지|폴더블"), ("dmt", r"소재|필름|발광"), ("oled", r"OLED|패널|디스플레이")),
    what="**디스플레이·전자부품** 분기 실적, 새 공장·증설 결정, 고객 승인·공급계약, 부품 가격 인상, 새 스마트폰·폴더블 부품 채택", skip="증권사 목표가·주가 등락은 빼십시오. 채택은 어느 제품의 어느 부품인지, 증설은 금액과 가동 시기를 적으십시오.", weak_word="용도 미상 계약")

PARTSCO = Industry(
    key="parts", topic=TOPIC, bands=BANDS, page="ind_parts.html", hint="삼성전기, MLCC, OLED",
    lead="같은 부품 회사라도 AI 서버에 들어가면 이익이 두세 배로 뛰고, 스마트폰에만 기대면 제자리입니다. 화면은 중국이 따라와 이익이 얇아졌습니다.",
    market=("삼성전기의 AI 서버용 MLCC와 기판이 늘어 3분기 영업이익이 165% 늘었고, LG이노텍은 환율에 53.4% 줄었습니다.", "https://www.thebigdata.co.kr/view.php?ud=2026102813505190440ecbf9426b_23"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|순손실|출하|양산|납품|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|ship|売上|営業利益|营收|營收",
          "order": r"수주|계약|체결|채택|투자 ?(?:한다|결정|협약)|증설|확정|승인|투자한다|투입|order|contract|adopt|invest|expand|pledg|award|受注|订单|訂單",
          "test": r"시험|평가|인증|샘플|시제품|협의|검증|qualif|sample|test|trial|evaluat|認証|验证"},
    labels={"sales": "납품·실적", "order": "투자·확정", "test": "시험·인증", "plan": "계획", "": "근거 없음"},
    steps="sales=납품·양산했거나 분기 실적으로 나왔다, order=공급계약·투자 결정·채택이 정해졌다, test=고객 시험·인증 중, plan=계획·전망",
    plants=PLANTS, plant_note="2026년에 발표된 증설입니다. 금액은 여러 해에 나눠 씁니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("증설", "부품 공장 증설", "공장", "규모"),
    exports=EXPORTS, export_note="삼성·LG는 베트남·멕시코에서도 만들어 팔아, 여기 보이는 것은 한국에서 나간 물량뿐입니다.", fact="AI 서버에 들어가나, 아이폰 자리를 지키나, 중국이 어디까지 왔나")
