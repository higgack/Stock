"""🔧 반도체 장비·소재·부품 — 분야·상장사·첫 근거·수출입 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

칩을 파는 회사의 실적은 AI 5단에 있다. 여기는 그 공장에 장비·소재·부품을 넣는 회사와, 주문의 출처인 공장 투자를 본다.
근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
fab|공장 투자|메모리·파운드리 회사가 공장을 짓고 장비를 사는 돈. 이 산업의 모든 주문이 여기서 나온다.|클린룸이 열리는 날이 장비가 들어가는 날이다. 발주 공시 → 반입 → 매출 순서로 6~12개월 걸린다.|
inf|공장 설비(가스·냉각·이송)|유해가스 처리, 온도 조절, 약품 공급 장치.|새 공장이 지어질 때 가장 먼저 주문이 나온다.|
lit|노광·마스크|빛으로 회로를 그리는 장비와 그 원판(마스크)·보호막(펠리클).|EUV 대수가 늘면 블랭크마스크·펠리클이 따라 팔린다. 국산 EUV 소재가 양산에 쓰이는지 볼 것.|
dep|증착·식각|얇은 막을 쌓고 깎는 장비. 층이 많아질수록 여러 번 쓴다.|D램 미세화와 낸드 적층 어느 쪽 투자인지. 고객이 한 곳에 몰려 있는지 볼 것.|
cln|세정·연마·열처리|씻고(세정) 갈고(CMP) 굽는(어닐링) 장비.|공정 수가 늘어 장비 수도 는다. 하이브리드 본딩은 표면을 아주 평평하게 갈아야 해 CMP가 중요해진다.|
ins|검사·계측|불량과 두께를 재는 장비.|칩을 쌓을수록 붙이기 전에 불량을 걸러야 해 검사 횟수가 는다.|
bond|본딩·후공정 장비|칩을 자르고 쌓고 붙이는 장비. HBM은 열로 누르는 TC 본더로 붙인다.|한 고객이 두세 회사에 나눠 주문한다. 수주 공시의 상대와 금액을 볼 것.|
hyb|하이브리드 본딩|돌기(범프) 없이 구리끼리 바로 붙이는 방법. 더 얇게 더 많이 쌓을 수 있다.|양산 라인에 쓰이는지, 시험 장비인지. 정렬 오차(100nm대인지)와 시간당 처리량이 갈림길이다.|
tst|테스트|완성된 칩에 신호를 넣어 보는 장비와 소켓·핀.|AI 칩은 테스트 시간이 길어 장비가 더 필요하다. 소켓은 쓰면 닳는 소모품이다.|
osat|후공정 외주|칩을 대신 쌓고 검사해 주는 회사.|어느 칩을 맡았는지, 고객이 직접 하려는지.|
sub|패키지 기판·유리기판|칩을 얹는 판. 유리기판은 다음 세대 후보다.|유리기판은 양산 시점이 계속 밀렸다. 고객 인증이 끝났는지부터 볼 것.|
mat|케미칼·감광액·전구체|회로를 그리고 씻고 쌓을 때 쓰는 약품.|장비와 달리 공장이 도는 만큼 팔린다. 가동률과 공정 수를 볼 것.|
gas|특수가스|식각·증착·레이저에 쓰는 가스.|네온·불소 원료가 어느 나라에서 오는지. 끊기면 값이 뛴다.|
waf|웨이퍼|칩의 바탕이 되는 실리콘 판.|300mm는 늘고 200mm 이하는 남는다. 장기계약 가격이 언제 바뀌는지 볼 것.|
prt|소모 부품|장비 안에서 닳는 석영·실리콘·SiC 부품과 그 세정·코팅.|공장 가동률이 오르면 바로 는다. 장비 투자가 줄 때 버티는 분야다.|
pol|수출통제·관세|미국의 대중국 장비 통제와 동맹국 참여 요구.|판매만 막는지, 이미 판 장비의 수리·소프트웨어까지 막는지.|
""")
BANDS = (("공장을 짓는 단계", "fab inf"), ("앞 공정 장비", "lit dep cln ins"), ("뒤 공정", "bond hyb tst osat sub"), ("공장이 도는 만큼 팔리는 것", "mat gas waf prt"), ("판이 바뀌는 곳", "pol"))

COS = _cos("""
005930.KS|삼성전자|Samsung Electronics|fab|평택 P5, 세메스 모회사
000660.KS|SK하이닉스|SK hynix;SK Hynix|fab hyb|청주 M15X·용인 Y1
MU|마이크론|Micron|fab|미국·싱가포르·일본 증설
2330.TW|TSMC|TSMC;台積電|fab hyb|파운드리 1위, SoIC
042700.KS|한미반도체|Hanmi Semiconductor;Hanmi|bond hyb pol|TC 본더
489790.KS|한화비전|Hanwha Vision;한화세미텍;Hanwha Semitech|bond hyb|한화세미텍 모회사
240810.KQ|원익IPS|Wonik IPS|dep|증착
036930.KQ|주성엔지니어링|Jusung|dep|원자층 증착
084370.KQ|유진테크|Eugene Technology|dep|저압 증착
095610.KQ|테스|TES|dep|플라스마 증착
319660.KQ|피에스케이|PSK|cln|감광액 제거
031980.KQ|피에스케이홀딩스|PSK Holdings|bond|리플로·디스컴
403870.KQ|HPSP|HPSP|cln|고압 수소 어닐링
281820.KS|케이씨텍|KCTech|cln mat|CMP 장비·슬러리
079370.KQ|제우스|Zeus|cln|세정
110990.KQ|디아이티|DIT|cln ins|레이저 어닐링
212710.KQ|아이에스티이|ISTE|cln|풉 세정
039030.KQ|이오테크닉스|EO Technics|cln bond|레이저 어닐링·마킹
140860.KQ|파크시스템스|Park Systems|ins|원자현미경
348210.KQ|넥스틴|Nextin|ins|패턴 검사
064290.KQ|인텍플러스|Intekplus|ins|패키지 외관 검사
098460.KQ|고영|Koh Young;고영테크놀로지|ins|3D 검사
101490.KQ|에스앤에스텍|S&S Tech|lit|블랭크마스크
036810.KQ|에프에스티|FST|lit inf|펠리클·칠러
089030.KQ|테크윙|Techwing|tst|핸들러·HBM 큐브프로버
003160.KS|디아이|DI Corp|tst|메모리 번인 검사
232140.KQ|와이씨|YC Corp|tst|메모리 웨이퍼 검사
092870.KQ|엑시콘|Exicon|tst|메모리·SSD 검사
058470.KQ|리노공업|LEENO|tst|검사 핀·소켓
095340.KQ|ISC|ISC|tst|실리콘 고무 소켓, SKC 자회사
131290.KQ|티에스이|TSE|tst|프로브카드·소켓
053610.KQ|프로텍|Protec|bond|디스펜서·레이저 본더
357780.KQ|솔브레인|Soulbrain|mat|식각액·전구체
005290.KQ|동진쎄미켐|Dongjin Semichem|mat|감광액
014680.KS|한솔케미칼|Hansol Chemical|mat|과산화수소·전구체
102710.KQ|이엔에프테크놀로지|ENF Technology|mat|식각액·신너
281740.KQ|레이크머티리얼즈|Lake Materials|mat|전구체
092070.KQ|디엔에프|DNF|mat|전구체
093370.KS|후성|Foosung|gas|식각·증착 가스
064760.KQ|티씨케이|Tokai Carbon Korea;TCK|prt|SiC 링
166090.KQ|하나머티리얼즈|Hana Materials|prt|실리콘 전극·링
074600.KQ|원익QnC|Wonik QnC|prt|석영 부품·세정
183300.KQ|코미코|KoMiCo|prt|세정·코팅
101160.KQ|월덱스|Worldex|prt|실리콘·석영 부품
083450.KQ|GST|Global Standard Technology;글로벌스탠다드테크놀로지|inf|가스 정화·칠러
036200.KQ|유니셈|Unisem|inf|가스 정화·칠러
039440.KQ|에스티아이|STI|inf|약품 공급·리플로
011790.KS|SKC|SKC;Absolics;앱솔릭스|sub|유리기판 앱솔릭스
009150.KS|삼성전기|Samsung Electro-Mechanics|sub|FC-BGA·유리기판
353200.KS|대덕전자|Daeduck|sub|FC-BGA
222800.KQ|심텍|Simmtech|sub|메모리 기판
161580.KQ|필옵틱스|Philoptics|sub|유리 구멍 가공
067310.KQ|하나마이크론|Hana Micron|osat|메모리 패키징
036540.KQ|SFA반도체|SFA Semicon|osat|메모리 패키징
131970.KQ|두산테스나|Doosan Tesna|osat tst|시스템 반도체 테스트
AMAT|어플라이드 머티리얼즈|Applied Materials|dep cln hyb pol|증착·CMP, 베시와 본딩 라인
LRCX|램리서치|Lam Research|dep pol|식각·증착
KLAC|KLA|KLA|ins pol|검사·계측 1위
ASML|ASML|ASML|lit pol|EUV 독점
TER|테라다인|Teradyne|tst|칩 검사기
ONTO|온토 이노베이션|Onto Innovation|ins|패키징 계측
CAMT|캠텍|Camtek|ins|패키징 검사
NVMI|노바|Nova|ins|계측
ENTG|엔테그리스|Entegris|mat|필터·약품
MKSI|MKS|MKS|prt|진공·플라스마 부품
AMKR|앰코|Amkor|osat|후공정 외주 2위
FORM|폼팩터|FormFactor|tst|프로브카드
COHU|코후|Cohu|tst|핸들러
BESI.AS|베시|Besi;BE Semiconductor|hyb bond|하이브리드 본더 1위
ASM.AS|ASM인터내셔널|ASM International|dep|원자층 증착 1위
SMHN.DE|쥐스마이크로텍|SUSS|hyb bond|임시 본딩·노광
WAF.DE|실트로닉|Siltronic|waf|웨이퍼
SOI.PA|소이텍|Soitec|waf|프랑스, SOI 웨이퍼 1위
AIXA.DE|엑시트론|Aixtron|dep|독일, 화합물반도체 증착 장비
VACN.SW|VAT그룹|VAT Group|prt|스위스, 진공 밸브 1위
COTN.SW|코멧|Comet|ins prt|스위스, X선 검사·플라즈마 전원
8035.T|도쿄일렉트론|Tokyo Electron;東京エレクトロン|dep cln hyb|도포·식각·본딩
6857.T|어드반테스트|Advantest;アドバンテスト|tst|칩 검사기 1위
6146.T|디스코|Disco;ディスコ|bond|자르고 가는 장비 1위
7735.T|스크린홀딩스|SCREEN;スクリーン|cln|세정 1위
6920.T|레이저텍|Lasertec;レーザーテック|ins lit|EUV 마스크 검사
6525.T|고쿠사이일렉트릭|Kokusai Electric|dep|배치 증착
7729.T|도쿄정밀|Tokyo Seimitsu;東京精密|ins tst|웨이퍼 프로버
6315.T|토와|TOWA|bond|몰딩
4063.T|신에쓰화학|Shin-Etsu;信越化学|waf mat|웨이퍼 1위·감광액
3436.T|섬코|SUMCO|waf|웨이퍼 2위
4186.T|도쿄오카공업|Tokyo Ohka;東京応化|mat|감광액 1위
4004.T|레조낙|Resonac;レゾナック|mat|HBM 접착 필름
4062.T|이비덴|Ibiden;イビデン|sub|AI 칩 기판
600584.SS|JCET|장전과기;长电科技|osat|중국 최대 후공정
6239.TW|파워텍|Powertech Technology;力成|osat|메모리 패키징·검사
3711.TW|ASE|ASE Technology;日月光|osat|후공정 외주 1위
6488.TWO|글로벌웨이퍼스|GlobalWafers;環球晶|waf|웨이퍼 3위
3131.TWO|GPTC(弘塑)|Grand Process;弘塑|cln bond|패키징 습식 장비
002371.SZ|나우라|NAURA;北方华创|dep cln pol|중국 최대 장비
688012.SS|AMEC(中微)|AMEC;中微公司|dep|중국 식각
104830.KQ|원익머트리얼즈|Wonik Materials|gas|식각·증착 가스
425040.KQ|티이엠씨|TEMC|gas|네온 등 희귀가스
LIN|린데|Linde|gas|산업가스 1위
APD|에어프로덕츠|Air Products|gas|산업가스
AI.PA|에어리퀴드|Air Liquide|gas|산업가스
4183.T|미쓰이화학|Mitsui Chemicals;三井化学|lit|EUV 펠리클
7741.T|호야|Hoya;HOYA|lit|블랭크마스크
5201.T|AGC|AGC|lit|블랭크마스크
7731.T|니콘|Nikon;ニコン|lit|노광 장비
7751.T|캐논|Canon;キヤノン|lit|노광·나노임프린트 장비
053080.KQ|케이엔솔|KNsol|inf|클린룸
045100.KQ|한양이엔지|Hanyang ENG|inf|약품·가스 공급 배관
""")

CLAIMS = _claims("""
000660.KS|fab|디아이티·멜콘·아이에스티이|order|2026-12|이달 용인 새 공장에 넣을 장비 602억원어치를 세 회사에 주문했다. 삼성전자 몫까지 합치면 12월 장비 계약은 14건, 3,623억원이다.|https://www.fnnews.com/news/202612220700461201
005930.KS|fab|국내 장비사|order|2026-12|SK하이닉스와 함께 12월에만 장비 3,623억원어치를 주문했다. 평택 P5에는 2027년에 장비가 들어간다.|https://www.starnewskorea.com/business-life/2026/12/22/2026122210460874210
000660.KS|hyb|베시·어플라이드|test|2026-11|16단 이상 HBM에 쓸 하이브리드 본더 첫 물량을 베시에 한꺼번에 주문하는 방안을 추진한다. 지금은 청주에서 베시와 한화세미텍 장비를 한 대씩 시험한다.|https://en.sedaily.com/business/2026/11/20/sk-hynix-plans-to-order-hybrid-bonders-for-next-hbm-from
BESI.AS|hyb|칩 회사 23곳|order|2026-10|3분기 수주가 3억 4,260만 유로다. 하이브리드 본딩 고객이 23곳, 누적 주문이 215대를 넘었다.|https://www.besi.com/investor-relations/press-releases/details/be-semiconductor-industries-nv-announces-q3-2026-results/
BESI.AS|bond|칩·후공정 회사|sales|2026-10|3분기 매출이 2억 8,340만 유로로 113.6% 늘었다.|https://www.gurufocus.com/news/9137691/be-semiconductor-industries-nv-besiy-q3-2026-earnings-call-highlights-revenue-more-than-doubles-as-hybrid-bonding-momentum-builds
042700.KS|bond|SK하이닉스·마이크론 등|sales|2026-10|3분기 매출 1,810억원, 영업이익 908억원(+33.9%)으로 이익률이 50%를 넘었다. 일부 장비 매출은 4분기로 밀렸다.|https://www.ddaily.co.kr/page/view/2026103009442678962
489790.KS|bond|SK하이닉스|order|2026-06|자회사 한화세미텍이 SK하이닉스에 HBM4용 TC 본더를 넣기로 했다. 한미반도체와 나눠 공급한다.|https://zdnet.co.kr/view/?no=20260610151635
240810.KQ|dep|삼성전자 등|sales|2026-11|3분기 매출 3,378억원(+25.8%), 영업이익 667억원(+142.0%)이다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=713896
036930.KQ|dep|SK하이닉스 등|sales|2026-11|3분기 영업이익이 176억 6,700만원으로 426.4% 늘었다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=712605
084370.KQ|dep|메모리 회사|sales|2026-11|3분기 매출 1,056억원(+69.4%), 영업이익 249억원(+380.3%)이다.|https://www.vegannews.co.kr/news/article.html?no=405489
403870.KQ|cln|파운드리·메모리 회사|sales|2026-11|3분기 매출 516억원, 영업이익 278억원(+84.3%)이다.|https://www.vegannews.co.kr/news/article.html?no=407904
140860.KQ|ins|칩 회사|sales|2026-11|3분기 영업이익이 121억원으로 39.7% 늘었지만 시장 기대에는 못 미쳤다.|https://m.news.nate.com/view/20261119n06499
003160.KS|tst|메모리 회사|sales|2026-11|3분기 매출 2,177억 2,000만원(+99.6%), 영업이익 593억 4,300만원(+493.1%)이다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=711734
089030.KQ|tst|메모리 회사|sales|2026-10|3분기 영업이익이 179억 9,400만원으로 153.04% 늘었다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=707037
095340.KQ|tst|AI 칩 회사|sales|2026-10|3분기 매출 718억원, 영업이익 218억원(+25.4%). 매출의 87%가 AI용이다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=710143
058470.KQ|tst|칩 회사|sales|2026-11|62일 파업으로 3분기 매출 827억원(-14.6%), 영업이익 394억원(-18.3%)에 그쳤다. 이익률은 47.7%다.|https://thevaluenews.co.kr/news/203595
357780.KQ|mat|삼성전자·SK하이닉스|sales|2026-11|3분기 매출 3,449억원(+43.0%), 영업이익 506억원(+47.2%)이다.|https://www.vegannews.co.kr/news/article.html?no=407972
005290.KQ|mat|칩 회사|sales|2026-11|3분기 영업이익이 약 610억원으로 51.2% 늘었다.|https://supple.kr/news/cmw09qnyhs7f5clgjfwsfrxw6
064760.KQ|prt|식각 장비 회사|sales|2026-10|3분기 매출 1,101억원(+38.95%), 영업이익 302억원(+35.0%)이다.|https://www.vegannews.co.kr/news/article.html?no=398430
074600.KQ|prt|칩·장비 회사|sales|2026-11|3분기 매출 2,836억 8,800만원(+23.2%), 영업이익 444억 2,600만원(+455.3%)이다.|https://www.digitaltoday.co.kr/disclosure/articleView.html?idxno=715282
011790.KS|sub|칩 회사|test|2026-12|유리기판은 고객 인증이 끝나지 않아 양산이 계속 밀렸다. 삼성전기·LG이노텍과 함께 2028년 양산을 겨냥한다.|https://kr.investing.com/news/stock-market-news/article-2219089
LRCX|dep|칩 회사|sales|2026-10|7~9월 매출이 약 82억 2,000만 달러이고 중국이 35%다.|https://voltgridnews.com/story/china-was-23-to-36-4-of-five-chip-tool-makers-latest-sales
AMAT|pol|중국 칩 회사|plan|2026-12|중국에 첨단 장비를 못 팔게 하는 법안이 미국 의회를 통과해 대통령 서명만 남았다. 장비 회사 주가가 크게 내렸다.|https://finance.yahoo.com/markets/stocks/articles/applied-materials-falls-6-despite-200944528.html
042700.KS|pol|중국 고객|plan|2026-12|미국 법안이 HBM용 TC·하이브리드 본더까지 통제 대상에 넣어, 우리 장비도 중국 판매와 수리가 막힐 수 있다.|https://dealsite.co.kr/articles/175213
TER|tst|AI 칩·메모리 회사|sales|2026-10|3분기 매출이 약 13억 달러로 70% 늘었다. 매출의 60%가 AI에서 나왔다.|https://www.gurufocus.com/news/9148478/teradyne-inc-ter-q3-2026-earnings-call-highlights-aidriven-revenue-tops-60-as-sales-surge-70-and-nongaap-eps-jumps-over-150
CAMT|ins|후공정 회사|sales|2026-11|3분기 매출이 1억 6,130만 달러로 28% 늘었다. 약 80%가 첨단 패키징이다.|https://www.tradingkey.com/news/earnings/262273909-
6857.T|tst|AI 칩 회사|sales|2026-10|7~9월 매출 4,777억엔(+81.7%), 영업이익 2,668억엔(+146.0%)으로 분기 최대다. 한 해 이익 전망을 9,670억엔으로 올렸다.|https://finance.biggo.com/news/JP_6857.T_2026-10-28
6920.T|ins|칩 회사|sales|2026-10|7~9월 영업이익이 158억엔으로 41% 줄었다. 대신 한 해 수주 전망은 올렸다.|https://tokyobrief.com/articles/lasertec-sales-profit-decline-fiscal-2026
3436.T|waf|칩 회사|sales|2026-08|4~6월에 300mm 웨이퍼를 역대 가장 많이 팔고도 영업손실을 냈다. 값을 5~10% 올려도 비용을 못 메운다고 했다.|https://finance.biggo.com/news/JP_3436.T_2026-08-07
002371.SZ|dep|중국 칩 회사|sales|2026-10|3분기 매출 113억 600만 위안으로 1.31% 느는 데 그쳤다. 순이익은 5.18% 늘었다.|https://finance.sina.com.cn/stock/relnews/cn/2026-11-10/doc-iniyhfqw9164221.shtml
""")

EXPORTS = _prices("""
fe|장비 수출|전공정 장비|848620|dep
be|장비 수출|조립·패키징 장비|848640|bond
par|장비 수출|장비 부품|848690|prt
tst|장비 수출|반도체 검사기|9030820000|tst
waf|소재 수출|웨이퍼|381800|waf
pr|소재 수출|감광액·현상액|370710 3707901010|mat
hf|소재 수출|고순도 불화수소|2811111000|mat
ife|수입(투자가 먼저 보이는 곳)|전공정 장비 수입|<848620|fab
ibe|수입(투자가 먼저 보이는 곳)|조립·패키징 장비 수입|<848640|hyb
met|장비 수출|웨이퍼 검사·계측기|903141|ins
dsp|장비 수출|디스플레이 제조장비|848630|dep
cer|소재 수출|공업용 세라믹|6909|prt
nf3|소재 수출|불소계 특수가스(NF3 등)|281290 282690|gas
msk|소재 수출|포토마스크 등|370500|lit
gas|수입(투자가 먼저 보이는 곳)|네온·크립톤·제논 수입|<2804292000 <2804293000 <2804294000|gas
""")

PLANTS = (
    Plant("미국", "대중국 반도체 장비 수출통제 패키지(MATCH 법 포함)", "", "서명 대기", "의회 통과", "2026년 12월 21일 하원 331 대 0. 동맹국도 같은 통제를 하라고 요구합니다"),
    Plant("용인", "SK하이닉스 첫 공장(Y1) 클린룸 개방·장비 반입", "000660.KS", "2월", "예상", "상반기 장비 주문의 출처"),
    Plant("평택", "삼성전자 P5 장비 반입", "005930.KS", "6~7월", "예상", "보도마다 시기가 조금씩 다릅니다"),
    Plant("세계", "장비 시장 2,400억 달러(2026년 1,820억 달러)", "", "2027년", "SEMI 전망", "2026년 12월 전망. 2025년 말 전망(1,560억 달러)보다 크게 올랐습니다"),
    Plant("한국", "유리기판 양산(SKC·삼성전기·LG이노텍)", "011790.KS", "2028년", "목표", "여러 번 미뤄진 일정입니다"),
)

_W = r"반도체|웨이퍼|HBM|D램|낸드|파운드리|노광|증착|식각|본더|본딩|패키징|semiconductor|wafer|\bchips?\b|lithograph|\bEUV\b|deposition|\betch|bonder|bonding|packaging|foundry|\bfab\b|半导体|半導體|半導体|晶圆|晶圓"
TOPIC = Topic(
    key="ind_semi", emoji="🔧", title="반도체 장비·소재·부품", short="반도체 소부장", unit="분야", db="industry/semi.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="반도체",
    core=re.compile(_W + r"|테스트\s*소켓|프로브|불화수소|감광액|전구체|석영|쿼츠|유리기판|칠러|스크러버|클린룸|tester|probe|photoresist|precursor|inspection|metrology|substrate", re.I),
    strong=re.compile(r"반도체|웨이퍼|\bHBM\b|본더|D램|낸드|\bDRAM\b|\bNAND\b", re.I),
    weak=re.compile(r"(?!)"), kinds=(("hyb", r"하이브리드\s*본"), ("bond", r"본더|본딩|패키징|후공정"), ("tst", r"검사|테스트|번인|프로브|핸들러"), ("cln", r"세정|CMP|어닐|열처리"), ("inf", r"스크러버|칠러|가스\s*(?:공급|정화)|약품\s*공급|CCSS"), ("mat", r"식각액|감광액|전구체|소재"), ("waf", r"웨이퍼\s*공급"), ("dep", r"장비")),
    what="**반도체 장비·소재·부품** 장비 발주·수주, 새 공장 일정, 하이브리드 본딩 시험·양산, 고객 인증, 수출통제, 분기 실적", skip="증권사 목표가·주가 등락·칩 가격 전망은 빼십시오. 수주는 상대·금액·납기를 적고, 시험 장비인지 양산 장비인지 가르십시오.", weak_word="용도 미상 계약")

SEMI = Industry(
    key="semi", topic=TOPIC, bands=BANDS, page="ind_semi.html", hint="한미반도체, 하이브리드 본딩, 용인",
    lead="메모리 회사가 새 공장을 서둘러 열면서 장비 주문이 다시 쏟아집니다. 앞 공정 장비가 먼저, 소재와 소모 부품은 공장이 돌기 시작한 뒤 따라옵니다.",
    market=("세계 반도체 장비 매출은 2026년 1,820억 달러(+35.1%)로 사상 최대이고, 2027년 2,400억 달러로 전망됩니다(SEMI, 2026년 12월).", "https://www.semi.org/en/semi-press-release/global-semiconductor-equipment-sales-projected-to-reach-a-record-of-279-billion-dollars-in-2028-semi-reports"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|납품|출하|양산 ?공급|revenue|sales|net (?:income|profit)|operating (?:income|profit|loss)|shipped|shipment|売上|営業利益|营收|营业收入|營收|出貨",
          "order": r"수주|발주|계약|체결|주문|채택|확정|양산 ?승인|order|booking|backlog|contract|adopt|受注|订单|訂單",
          "test": r"시험|평가|검증|인증|샘플|시제품|데모|파일럿|평가용|qualif|evaluat|sample|pilot|demo|trial|test(?:ing)?\b|認定|验证|驗證"},
    labels={"sales": "납품·실적", "order": "수주·확정", "test": "시험·인증", "plan": "계획·검토", "": "근거 없음"},
    steps="sales=납품했거나 분기 실적으로 나왔다, order=주문을 받았거나 공급이 확정됐다, test=고객이 장비·소재를 시험하거나 인증하는 중, plan=계획·법안·전망",
    plants=PLANTS, plant_note="2026-12-26에 보도와 SEMI 발표로 확인했습니다. 공장 일정은 앞당겨지거나 밀릴 수 있고, 결과는 '최근 소식'에 쌓입니다.", plant_head=("공장·정책 일정", "2027년에 장비 주문을 움직일 일정", "일정", "시기"),
    exports=EXPORTS, export_note="장비 수입은 공장 투자가 가장 먼저 보이는 숫자라 함께 싣고, 위 한 줄 요약에서는 뺐습니다. 무게로 나눈 단가는 비싼 장비가 섞인 달에 크게 튑니다.", fact="누가 공장을 짓고, 어느 장비가 양산에 뽑혔고, 소모품이 따라오나")
