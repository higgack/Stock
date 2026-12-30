"""🛢️ 석유화학 — 분야·상장사·첫 근거·마진 품목·설비 변화(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Margin, Plant, _prices

PARTS = _parts("""
feed|원료(나프타·에탄·LPG)|석유화학의 원가를 정하는 것. 한국·일본은 원유에서 나온 나프타, 미국은 셰일가스의 에탄, 중국은 석탄과 에탄까지 섞어 쓴다.|나프타가 급히 오르면 비싸게 산 원료로 싸게 팔게 된다(역래깅). 떨어질 때는 반대로 한두 달 이익이 난다.|
ole|에틸렌·프로필렌(NCC)|나프타를 분해해 만드는 기초유분. 거의 모든 플라스틱의 출발점이고 공장이 가장 크다.|에틸렌에서 나프타 값을 뺀 마진이 톤당 250~300달러는 돼야 본전이라고 업계는 본다.|
aro|벤젠·PX·스티렌|나프타를 개질해 얻는 방향족. 스티로폼·합성섬유·플라스틱의 재료.|정유사가 휘발유로 돌리면 공급이 줄어 값이 뛴다. 중국 증설이 가장 심했던 품목이다.|
pe|폴리에틸렌·EVA|비닐·용기·전선 피복. EVA는 태양광 필름과 신발 밑창에 쓴다.|범용은 중국·중동·미국과 값으로 싸운다. 태양광용 EVA와 분리막용은 따로 볼 것.|
pp|폴리프로필렌|자동차 부품·포장재·의료용품.|중국이 프로판으로 직접 만드는 설비를 크게 늘렸다. 프로판 값도 함께 볼 것.|
pvc|PVC·가성소다|창틀·파이프·전선. 만들 때 가성소다가 함께 나온다.|건설 경기에 따라 움직인다. PVC가 나빠도 가성소다가 받쳐 주는지 볼 것.|
abs|ABS·PC|가전·자동차 겉면에 쓰는 단단한 플라스틱.|가전 교체 수요와 중국 자급률이 핵심이다.|
rub|합성고무·라텍스|타이어용 고무와 의료용 장갑 원료(NB라텍스).|부타디엔 값을 얼마나 넘기는지, 장갑 회사 재고가 줄었는지 볼 것.|
fib|화섬 원료(PTA·MEG·AN)|폴리에스터·아크릴 섬유와 페트병의 재료.|중국이 자급을 넘어 수출하는 품목이라 국내 회사는 줄이는 중이다.|
spec|고부가 소재|에폭시·석유수지·이소시아네이트·전자용 수지처럼 양은 적고 값이 비싼 제품.|업황이 나빠도 이익이 남는 자리. 매출에서 차지하는 비중이 늘고 있는지 볼 것.|
cut|감축·통합|설비를 멈추거나 회사를 합쳐 공급을 줄이는 움직임.|발표가 아니라 실제로 멈춘 날과 톤수를 볼 것. 남은 회사의 몫이 커진다.|
add|증설·신규 가동|새로 도는 공장. 공급과잉이 언제 풀릴지를 정한다.|시운전과 상업 가동은 다르다. 원료가 싼 새 공장이 오래된 공장을 밀어낸다.|
""")
BANDS = (("원료·기초유분", "feed ole aro"), ("수지·고무·섬유", "pe pp pvc abs rub fib"), ("이익이 남는 자리", "spec"), ("판이 바뀌는 곳", "cut add"))

COS = _cos("""
051910.KS|LG화학|LG Chem|ole pe pp pvc abs rub spec cut|국내 최대 석유화학, 배터리 소재 겸업
011170.KS|롯데케미칼|Lotte Chemical|ole aro pe pp fib cut|기초유분·범용 수지
009830.KS|한화솔루션|Hanwha Solutions|pvc pe spec cut|PVC·가성소다·PE, 태양광 겸업
000210.KS|DL|DL케미칼;DL Chemical|pe spec cut|DL케미칼(폴리부텐·크레이튼) 지주회사
011780.KS|금호석유화학|Kumho Petrochemical;금호석화|rub abs spec|합성고무·NB라텍스·페놀
006650.KS|대한유화|Korea Petrochemical|ole pe pp cut|NCC와 분리막용 PE
010950.KS|S-Oil|S-OIL;에쓰오일|ole aro pe add|샤힌 프로젝트로 석유화학 진출
096770.KS|SK이노베이션|SK Innovation;SK지오센트릭|ole aro pe cut|SK지오센트릭 모회사
078930.KS|GS|GS칼텍스;GS Caltex|ole aro cut|GS칼텍스 지주회사
267250.KS|HD현대|HD Hyundai;HD현대오일뱅크;HD현대케미칼|ole cut|H&L어드밴스드(대산 통합법인) 절반 보유
298000.KS|효성화학|Hyosung Chemical|pp|폴리프로필렌, 베트남 공장
018670.KS|SK가스|SK Gas|feed pp|프로판 수입과 프로필렌 제조
120110.KS|코오롱인더|Kolon Industries;코오롱인더스트리|spec|석유수지·전자용 수지·CPI 필름
004000.KS|롯데정밀화학|Lotte Fine Chemical|spec pvc|ECH·가성소다·셀룰로스
007690.KS|국도화학|Kukdo Chemical|spec|에폭시 수지
161000.KS|애경케미칼|Aekyung Chemical|spec|가소제·아라미드 원료
005950.KS|이수화학|ISU Chemical|spec|세제 원료(LAB)
011790.KS|SKC|SKC|spec|화학(PO)·동박·반도체 소재
285130.KS|SK케미칼|SK Chemicals|spec|투명 플라스틱(코폴리에스터)
145990.KS|삼양사|Samyang|abs spec|엔지니어링 플라스틱
025000.KS|KPX케미칼|KPX Chemical|spec|폴리우레탄 원료(PPG)
003240.KS|태광산업|Taekwang Industrial|fib|AN·PTA·화섬
298020.KS|효성티앤씨|Hyosung TNC|fib|스판덱스
104480.KQ|티케이케미칼|TK Chemical|fib|페트칩·스판덱스
456040.KS|OCI|OCI|aro spec|카본블랙·피치·과산화수소
014830.KS|유니드|Unid|pvc|가성칼륨
004430.KS|송원산업|Songwon|spec|플라스틱 산화방지제
DOW|다우|Dow|ole pe spec cut|세계 최대급 PE 회사
LYB|라이온델바젤|LyondellBasell|ole pe pp cut|PE·PP
WLK|웨스트레이크|Westlake|pvc pe cut|PVC·PE
OLN|올린|Olin|pvc spec|가성소다·에폭시
XOM|엑슨모빌|ExxonMobil;Exxon Mobil|ole pe add|정유·화학, 중국 후이저우 공장
CVX|셰브론|Chevron|ole pe add|셰브론필립스케미칼 절반 보유
PSX|필립스66|Phillips 66;Chevron Phillips;CPChem|ole pe add|셰브론필립스케미칼 절반 보유
EPD|엔터프라이즈 프로덕츠|Enterprise Products|feed|에탄 수송·수출
EMN|이스트만|Eastman|spec|특수 수지·첨가제
CE|셀라니즈|Celanese|spec|초산·엔지니어링 플라스틱
HUN|헌츠먼|Huntsman|spec|폴리우레탄
1301.TW|대만플라스틱(台塑)|台塑;Formosa Plastics|pvc pe pp|PVC·PE
1303.TW|난야(南亞)|南亞;Nan Ya|spec pvc fib|플라스틱 가공·전자 소재
1326.TW|대만화학(台化)|台化;Formosa Chemicals|aro fib abs|방향족·PTA
6505.TW|포모사석유화학(台塑化)|台塑化;台塑石化;Formosa Petrochemical|ole feed|정유·에틸렌
1304.TW|USI(台聚)|台聚;USI|pe|EVA·PE
4183.T|미쓰이화학|三井化学;Mitsui Chemicals|ole spec cut|기초유분·특수소재
4188.T|미쓰비시케미컬|三菱ケミカル;Mitsubishi Chemical|ole spec cut|종합화학
3407.T|아사히카세이|旭化成;Asahi Kasei|ole fib spec cut|화학·주택·의료
4005.T|스미토모화학|住友化学;Sumitomo Chemical|pp pe spec|석유화학·전자소재
5019.T|이데미쓰|出光;Idemitsu|ole aro cut|정유·기초유분
4042.T|도소|東ソー;Tosoh|pvc spec|염화비닐·이소시아네이트
4063.T|신에쓰화학|信越化学;Shin-Etsu|pvc|세계 1위 PVC, 웨이퍼
600309.SS|완화화학|万华;Wanhua|spec ole pvc add|세계 1위 MDI
600346.SS|헝리석화|恒力;Hengli|fib aro ole|PTA·정유
002493.SZ|룽성석화|荣盛;Rongsheng|aro ole fib|저장석화 모회사
600028.SS|시노펙|中国石化;Sinopec|ole pe pp add|중국 최대 정유·화학
002648.SZ|위성화학|卫星化学;Satellite Chemical|feed ole|에탄 분해
600989.SS|바오펑에너지|宝丰能源;Baofeng|ole pe pp add|석탄으로 만드는 올레핀
BAS.DE|바스프|BASF|ole spec add|세계 최대 화학 회사, 중국 잔장 단지
EVK.DE|에보닉|Evonik|spec|독일, 특수화학
SOLB.BR|솔베이|Solvay|spec|벨기에, 소다회·과산화수소
LXS.DE|랑세스|Lanxess|spec rub|독일, 특수화학·첨가제
AKZA.AS|악조노벨|Akzo Nobel;AkzoNobel|spec|네덜란드, 도료
008730.KS|율촌화학|Youlchon Chemical|spec|식품 포장 필름
014820.KS|동원시스템즈|Dongwon Systems|spec|식품 포장재
4205.T|니폰제온|Zeon Corp;日本ゼオン|rub|특수 합성고무
""")

CLAIMS = _claims("""
011170.KS|cut|한화솔루션·DL케미칼·여천NCC|order|2026-12|여수 사업을 떼어 여천NCC와 합치기로 이사회에서 의결했다. 줄이는 에틸렌은 연 139만톤이고, 합친 뒤에는 세 회사가 3분의 1씩 갖는다. 법원 인가와 기업결합 승인이 남아 있다.|https://www.newsway.co.kr/news/view?ud=2026121116321212191
009830.KS|cut|롯데케미칼·DL케미칼·여천NCC|order|2026-12|여천NCC 통합에 참여하면서 현금 2,725억원을 넣어 빚을 갚고, PE·석유수지 사업을 현물로 낸다.|https://www.polinews.co.kr/news/articleView.html?idxno=750653
000210.KS|cut|롯데케미칼·한화솔루션·여천NCC|order|2026-12|DL케미칼이 여천NCC 통합안을 의결했다. 현금 출자와 함께 PE 사업을 현물로 낸다.|https://biz.heraldcorp.com/article/10966028
011170.KS|cut|HD현대오일뱅크(H&L어드밴스드)|sales|2026-09|대산 공장을 HD현대케미칼과 합친 법인이 출범했다. 옛 롯데 대산 NCC 연 110만톤 설비를 3년간 멈춘다.|https://view.asiae.co.kr/article/2026090115460459838
267250.KS|cut|롯데케미칼(H&L어드밴스드)|sales|2026-09|HD현대오일뱅크와 롯데케미칼이 50%씩 가진 대산 통합법인이 출범했다. NCC 110만톤을 멈춘다.|https://view.asiae.co.kr/article/2026090115460459838
051910.KS|cut|GS칼텍스|test|2026-11|여수 NCC를 어떻게 줄이고 합칠지 연내 방향을 정하려고 협의하고 있다. 어느 공장을 닫을지는 공개되지 않았다.|https://biz.newdaily.co.kr/site/data/html/2026/11/16/2026111650108.html
078930.KS|cut|LG화학|test|2026-11|GS칼텍스가 LG화학과 여수 NCC 재편을 협의하고 있다. 합칠 사업과 자산 평가가 정해지지 않았다.|https://biz.newdaily.co.kr/site/data/html/2026/11/16/2026111650108.html
096770.KS|cut|대한유화·에쓰오일|test|2026-11|SK지오센트릭이 울산 설비 감축을 협의하고 있다. 샤힌을 감축 부담에 넣을지를 두고 이견이 있다.|https://biz.newdaily.co.kr/site/data/html/2026/11/16/2026111650108.html
006650.KS|cut|SK지오센트릭·에쓰오일|test|2026-11|울산 설비 감축을 협의하고 있으나 누가 얼마나 줄일지 정해지지 않았다.|https://biz.newdaily.co.kr/site/data/html/2026/11/16/2026111650108.html
010950.KS|add|자체 사업|test|2026-11|샤힌 프로젝트를 준공했다. 에틸렌 연 180만톤 설비이며 시운전을 거쳐 2027년에 상업 가동할 계획이다.|https://www.koreareport.co.kr/news/articleView.html?idxno=55147
051910.KS|ole|석유화학 부문|sales|2026-11|3분기 석유화학 부문 영업손실 1,756억원으로 적자로 돌아섰다. 비싸게 산 원료가 뒤늦게 반영됐다.|https://news.bizwatch.co.kr/article/industry/2026/11/09/0026
011170.KS|ole|회사 전체|sales|2026-11|3분기 영업손실 2,814억원. 직전 분기 1,101억원 흑자에서 돌아섰다.|https://news.bizwatch.co.kr/article/industry/2026/11/09/0026
009830.KS|pvc|케미칼 부문|sales|2026-11|3분기 케미칼 부문 영업손실 447억원. 회사 전체는 태양광 덕에 흑자였다.|https://news.bizwatch.co.kr/article/industry/2026/11/09/0026
011780.KS|rub|회사 전체|sales|2026-11|3분기 영업손실 208억원으로 적자 전환. NB라텍스도 적자로 돌아섰고 가동률은 75~80%다.|https://zdnet.co.kr/view/?no=20261106161508
006650.KS|pe|회사 전체|sales|2026-10|3분기 영업이익 448억원으로 1년 전보다 4.7% 늘었다. 국내 NCC 회사 가운데 드물게 흑자다.|https://www.chickstockfi.com/disclosures/20261029800641
120110.KS|spec|전자용 소재|sales|2026-11|3분기 영업이익 402억원(+66%). CPI 필름과 전자용 수지(mPPO) 판매가 늘었다.|https://view.asiae.co.kr/article/2026111116073039851
004000.KS|spec|회사 전체|sales|2026-10|3분기 영업이익 220억원으로 1년 전보다 20.3% 줄었다.|https://www.ajunews.com/view/20261029142303637
007690.KS|spec|회사 전체|sales|2026-10|3분기 매출은 24.1% 늘었지만 영업이익은 48억원으로 55.3% 줄었다.|https://www.chickstockfi.com/disclosures/20261016800456
005950.KS|spec|세제 원료 고객|sales|2026-11|3분기 영업이익 422억원(+563%). 중동 전쟁으로 세제 원료가 모자라 값이 뛰었다. 전쟁이 끝나면 되돌아갈 수 있다.|https://www.hankyung.com/article/2026111726871
161000.KS|spec|아라미드 섬유 회사|test|2026-12|아라미드 원료(TPC)를 고객사와 품질 시험하고 있다. 첫 매출 시점은 정해지지 않았다.|https://www.sisajournal-e.com/news/articleView.html?idxno=425450
000210.KS|spec|크레이튼 고객|sales|2026-11|자회사 크레이튼의 3분기 영업이익이 731억원으로 크게 늘었다.|https://www.insight.co.kr/news/580526
DOW|pe|포장·특수 플라스틱 부문|sales|2026-10|3분기 이 부문 영업이익이 5억 8,500만 달러로 1년 전(1억 9,900만 달러)의 약 3배다.|https://www.sec.gov/Archives/edgar/data/0001751788/000175178826000160/dow-20260930.htm
LYB|cut|AEQUITA|sales|2026-05|프랑스·독일·영국·스페인의 올레핀·폴리올레핀 공장 매각을 마쳤다.|https://www.hydrocarbonprocessing.com/news/2026/05/lyondellbasell-completes-sale-of-select-european-strategic-assessment-assets/
WLK|cut|자사 공장|order|2026-09|독일 쾰른 PVC 공장(연 3억 6,500만 파운드)을 닫기로 했다. 생산은 2027년 1분기에 끝난다.|https://www.stocktitan.net/sec-filings/WLK/8-k-westlake-corp-reports-material-event-c0f8ca69f407.html
PSX|add|카타르에너지|test|2026-12|셰브론필립스케미칼과 카타르에너지의 텍사스 에틸렌·PE 단지(에틸렌 연 208만톤)가 시운전에 들어갔다.|https://www.bicmagazine.com/departments/operations/cpchem-golden-triangle-polymers-facility-startup-phase/
EMN|spec|회사 전체|sales|2026-10|3분기 영업이익(EBIT)이 3억 500만 달러로 1년 전 1억 8,800만 달러에서 늘었다.|https://www.sec.gov/Archives/edgar/data/0000915389/000091538926000167/ex99_0120260930cctables.htm
CE|spec|회사 전체|sales|2026-11|3분기 매출 26억 달러로 1년 전보다 6% 늘었다.|https://www.sec.gov/Archives/edgar/data/1306830/000130683026000129/q320268-kex991.htm
1303.TW|spec|전자 소재 고객|sales|2026-10|3분기 주당순이익이 4.90대만달러로 분기 최대다. 전자 소재가 매출의 58.1%까지 커졌다.|https://finance.biggo.com/news/be935d8b-f11f-46f6-8e2f-21d410aaf145
1301.TW|pvc|회사 전체|sales|2026-10|3분기 본업에서 42.1억 대만달러 손실을 냈다. 원료 값은 높은데 제품 값에 넘기지 못했다.|https://news.cnyes.com/news/id/6628083
3407.T|cut|미쓰이화학·미쓰비시케미컬|order|2026-05|미즈시마 에틸렌 설비를 2030년까지 닫고 오사카로 합치기로 했다. 연 95만톤이 45만톤으로 준다.|https://cen.acs.org/articles/104/web/2026/05/Asahi-Kasei-sharply-scale-back.html
4188.T|cut|미쓰이화학·아사히카세이|order|2026-01|서일본 에틸렌 설비를 공동 회사로 합치기로 세 회사가 합의했다.|https://www.process-worldwide.com/japanese-chemical-groups-consolidate-ethylene-production-a-d81be27ed4a861dd2f8724e5178ac98e/
4183.T|cut|이데미쓰|order|2026-05|지바 에틸렌 생산을 미쓰이 설비로 모으고 이데미쓰 설비는 2027년 7월쯤 닫는다.|https://www.icis.com/explore/resources/news/2026/05/15/11207890/japan-speeds-up-petrochemical-consolidation-decarbonization-amid-oversupply/
600309.SS|spec|회사 전체|sales|2026-10|3분기 순이익 55.95억 위안(+84.4%). 화학 원료 값이 올라 제품 값도 따라 올랐다.|https://www.sohu.com/a/1093010501_121885030
BAS.DE|add|중국 고객|sales|2026-10|중국 잔장 단지의 가동을 늘려 석유화학 물량이 늘었다.|https://www.marketscreener.com/news/basf-strength-across-all-core-businesses-drives-basf-groupa-s-considerable-growth-in-ebitda-befor-ce785cd2d888f124
""")

EXPORTS = _prices("""
xgas|정유|휘발유 등 경질유|271012|feed
xdie|정유|경유·항공유 등|271019|feed
xbz|기초유분·중간원료|벤젠|290220|aro
xpx|기초유분·중간원료|파라자일렌(PX)|290243|aro
xsm|기초유분·중간원료|스티렌(SM)|290250|aro
xmeg|기초유분·중간원료|에틸렌글리콜(MEG)|290531|fib
xpta|기초유분·중간원료|테레프탈산(PTA)|291736|fib
xnao|기초유분·중간원료|가성소다|281512|pvc
xpe|합성수지·고무|폴리에틸렌 등|3901|pe
xpp|합성수지·고무|폴리프로필렌 등|3902|pp
xpvc|합성수지·고무|PVC|390410|pvc
xabs|합성수지·고무|ABS|390330|abs
xpc|합성수지·고무|폴리카보네이트(PC)|390740|abs
xepx|합성수지·고무|에폭시수지|390730|spec
xrub|합성수지·고무|합성고무|4002|rub
""")
MARGIN = Margin("나프타", ("imp", "2710124000"), "나프타 1톤 수입단가", _prices("""
c2|기초유분|에틸렌|2901210000|ole
c3|기초유분|프로필렌|2901220000|ole
bd|기초유분|부타디엔|2901241000|ole
bz|기초유분|벤젠|2902200000|aro
px|기초유분|PX(파라자일렌)|2902430000|aro
sm|기초유분|스티렌(SM)|2902500000|aro
ld|합성수지|LDPE|3901109000|pe
ll|합성수지|LLDPE|3901101000 3901400000|pe
hd|합성수지|HDPE|3901200000|pe
eva|합성수지|EVA|3901300000|pe
pp|합성수지|PP|3902100000|pp
cop|합성수지|PP 공중합체|3902300000|pp
pvc|합성수지|PVC|3904100000|pvc
abs|합성수지|ABS|3903300000|abs
pc|합성수지|PC(폴리카보네이트)|3907400000|abs
sbr|고무·라텍스|SBR(타이어용 고무)|4002190000|rub
br|고무·라텍스|BR(부타디엔 고무)|4002209000|rub
nbl|고무·라텍스|NB라텍스(장갑 원료)|4002510000|rub
epdm|고무·라텍스|EPDM|4002700000|rub
pta|화섬 원료|PTA|2917361000|fib
meg|화섬 원료|MEG(에틸렌글리콜)|2905310000|fib
an|화섬 원료|AN(아크릴로니트릴)|2926100000|fib
ep|고부가|에폭시 수지|3907301000 3907309000|spec
bpa|고부가|BPA(에폭시·PC 원료)|2907231000|spec
mdi|고부가|MDI|2929102000|spec
tdi|고부가|TDI|2929101000|spec
"""))

PLANTS = (
    Plant("대산", "옛 롯데케미칼 대산 NCC", "011170.KS", -110, "멈춤", "2026-09부터 3년. 통합법인 H&L어드밴스드"),
    Plant("여수", "여천NCC 2·3공장", "009830.KS", -139, "일부 멈춤", "3공장은 멈췄고 2공장은 시기가 정해지지 않음"),
    Plant("여수", "LG화학·GS칼텍스", "051910.KS", None, "협의 중", "LG화학 1공장(120만톤) 폐쇄가 거론됨. 회사가 확인하지 않음"),
    Plant("울산", "SK지오센트릭 NCC(66만톤)", "096770.KS", None, "협의 중", "폐쇄를 검토한다는 보도. 확정되지 않음"),
    Plant("울산", "에쓰오일 샤힌", "010950.KS", 180, "시운전", "2026-11 준공, 상업 가동은 2027년 계획"),
)

_W = r"석유화학|석화|에틸렌|프로필렌|나프타|\bNCC\b|크래커|합성고무|라텍스|에폭시|합성수지|petrochem|ethylene|olefin|polymer|cracker|naphtha|\bPVC\b|エチレン|石油化学|乙烯|石化|塑膠"
TOPIC = Topic(
    key="ind_petro", emoji="🛢️", title="석유화학", short="석유화학", unit="분야", db="industry/petro.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W + r"|화학|chemical|plastic|化学|化工|플라스틱|소재", re.I), about_word="석유화학",
    core=re.compile(_W + r"|폴리에틸렌|폴리프로필렌|\b(?:PE|PP|ABS|EVA|PTA|MDI|TDI)\b|가성소다|스페셜티|polyethylene|polypropylene|caustic", re.I),
    strong=re.compile(r"에틸렌|프로필렌|부타디엔|나프타|폴리에틸렌|폴리프로필렌|합성고무|라텍스|에폭시\s*수지|가성소다|석유화학\s*제품", re.I),
    weak=re.compile(r"(?!)"), kinds=(("rub", r"고무|라텍스"), ("spec", r"에폭시"), ("pvc", r"가성소다|PVC"), ("pp", r"폴리프로필렌"), ("pe", r"폴리에틸렌|EVA"), ("feed", r"나프타|프로판|에탄"), ("ole", r"에틸렌|프로필렌")),
    what="**석유화학** 설비 감축·통합·폐쇄·증설·가동, 사업 매각, 분기 실적(부문 영업이익)", skip="증권사 목표가·주가 등락 기사는 빼십시오.", weak_word="용도 미상 계약")

PETRO = Industry(
    key="petro", topic=TOPIC, bands=BANDS, page="ind_petro.html", hint="LG화학, 샤힌, 다우",
    lead="원료(나프타) 값과 제품 값의 차이가 이익을 정하고, 그 차이는 중국이 늘리는 설비와 한국·일본·유럽이 닫는 설비가 정합니다.",
    market=("정부와 업계는 국내 에틸렌 설비를 연 270만~370만톤 줄이기로 했고, 대산·여수에서 승인된 몫은 249만톤입니다(2026-11 보도).", "https://biz.newdaily.co.kr/site/data/html/2026/11/16/2026111650108.html"),
    says={"sales": r"출범|가동을? ?(?:시작|중단|멈)|멈췄|완료|마쳤|매각했|영업이익|영업손실|매출|순이익|completed|ceased|started production|operating (?:income|profit|loss)|EBIT|net (?:income|sales)|revenue|營業|净利|營收",
          "order": r"의결|승인|계약|확정|체결|결정|합의|approved|agree|sign|will (?:close|shut|cease)|decid|決定|合意",
          "test": r"협의|검토|시운전|논의|준공|시험|commission|start-?up|evaluat|negotiat|検討"},
    labels={"sales": "시행·실적", "order": "확정", "test": "협의·시운전", "plan": "계획", "": "근거 없음"},
    steps="sales=이미 했거나 분기 실적으로 나왔다(멈춤·가동·매각 완료), order=이사회 의결·계약·정부 승인으로 확정됐다, test=협의·검토·시운전, plan=계획·전망",
    margin=MARGIN, exports=EXPORTS, export_note="정유 제품은 유가가 오르면 물량이 그대로여도 금액이 늡니다. 물량과 단가를 갈라 보십시오.", plants=PLANTS, plant_note="연 에틸렌 생산능력(만톤). 2026-12-26에 보도로 확인한 것이고, 그 뒤 소식은 '최근 소식'에 쌓입니다.")
