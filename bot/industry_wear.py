"""👟 의류·신발·섬유 — 분야·상장사·첫 근거·수출 품목·일정(사람이 찾아 적은 첫 목록, 규칙은 `bot.chain_map`).

근거는 2026-12-26 웹 검색으로 찾았고 원문 전체를 읽은 것은 아니다 — 서버가 원문을 받아 회사 이름·주제·숫자를 대조한다.
"""
from __future__ import annotations

import re

from bot.ai_layers import _claims, _cos, _parts
from bot.humanoid_catalog import Topic
from bot.industry_catalog import Industry, Plant, _prices

PARTS = _parts("""
oem|옷 만드는 공장(OEM)|나이키·노스페이스 옷을 대신 만드는 회사. 공장은 동남아에 있다.|브랜드가 재고를 줄이면 주문이 먼저 준다. 미국 관세를 누가 내는지 볼 것.|
sho|신발 만드는 공장|아디다스·나이키 신발을 대신 만드는 회사.|고객 한 곳 비중과 공장이 도는 정도.|
spo|스포츠·야외 브랜드|운동화와 운동복.|나이키가 내준 자리를 누가 가져가나. 할인 없이 파는지 볼 것.|
fas|패션 브랜드|옷을 기획해 파는 회사.|중국 매장 재고와 국내 소비.|
spa|대량 패션(SPA)|유니클로·자라처럼 빨리 싸게 파는 곳.|명품을 줄인 손님이 이리로 온다.|
lux|명품|가방·보석·시계.|중국 손님이 돌아오나. 값을 더 올릴 수 있나.|
spx|스판덱스·화학섬유|늘어나는 실과 나일론·폴리에스터.|중국이 공장을 더 짓는지 멈추는지가 값을 정한다.|
ind|산업용 섬유(타이어코드·아라미드)|타이어 속 실과 방탄 섬유.|타이어 회사 재고와 전기차용 비중.|
tex|원단·염색|천을 짜고 물들이는 회사.|주문이 동남아로 넘어가 국내 공장이 준다.|
trd|관세·원산지|미국 상호관세와 원산지 규정.|베트남·방글라데시·인도네시아 세율.|
""")
BANDS = (("만드는 곳", "oem sho"), ("이름을 파는 곳", "spo fas spa lux"), ("실과 천", "spx ind tex"), ("판이 바뀌는 곳", "trd"))

COS = _cos("""
111770.KS|영원무역|Youngone|oem trd|노스페이스·룰루레몬 생산
009970.KS|영원무역홀딩스|Youngone Holdings|oem fas|노스페이스 국내
105630.KS|한세실업|Hansae|oem trd|갭·타깃 옷 생산
194370.KS|제이에스코퍼레이션|JS Corporation|oem|핸드백·의류
004060.KS|SG세계물산|SG Segye|oem|의류
241590.KS|화승엔터프라이즈|Hwaseung Enterprise|sho|아디다스 신발
035150.KS|백산|Baiksan|sho tex|신발용 합성가죽
383220.KS|F&F|F&F|fas spo|MLB·디스커버리
081660.KS|미스토홀딩스|Misto;휠라홀딩스;Fila|spo|휠라·골프공 아쿠쉬네트
093050.KS|LF|LF|fas|패션
020000.KS|한섬|Handsome|fas|타임·마인
031430.KS|신세계인터내셔날|Shinsegae International|fas|수입 패션·화장품
120110.KS|코오롱인더|Kolon Industries|ind fas|타이어코드·아라미드·패션
036620.KQ|감성코퍼레이션|Gamsung|spo|스노우피크 어패럴
298540.KQ|더네이쳐홀딩스|Nature Holdings|spo|내셔널지오그래픽
337930.KQ|브랜드엑스코퍼레이션|Brand X;젝시믹스;Xexymix|spo|젝시믹스
110790.KQ|크리스에프앤씨|Creas F&C|spo|골프 옷
069640.KS|한세엠케이|Hansae MK|fas|아동복
298020.KS|효성티앤씨|Hyosung TNC|spx|스판덱스 1위
298050.KS|HS효성첨단소재|HS Hyosung Advanced Materials|ind|타이어코드 1위
003240.KS|태광산업|Taekwang|spx|스판덱스·아크릴
079980.KS|휴비스|Huvis|spx|폴리에스터
000050.KS|경방|Kyungbang|tex|면실·부동산
NKE|나이키|Nike|spo sho|스포츠 1위
LULU|룰루레몬|Lululemon|spo|요가복
DECK|데커스|Deckers|spo|호카·어그
ONON|온홀딩|On Holding|spo|러닝화
AS|아머스포츠|Amer Sports|spo|아크테릭스
RL|랄프로렌|Ralph Lauren|fas|패션
TPR|태피스트리|Tapestry|lux|코치
VFC|VF|VF Corp|spo|노스페이스·반스
GAP|갭|Gap|spa|대량 패션
TJX|TJX|TJX|spa|할인 의류
COLM|컬럼비아|Columbia|spo|야외 의류
9983.T|패스트리테일링|Fast Retailing;Uniqlo;ファーストリテイリング|spa|유니클로
7936.T|아식스|Asics;アシックス|spo|러닝화
3402.T|도레이|Toray;東レ|ind spx|섬유·탄소섬유
9910.TW|펑타이|Feng Tay;豐泰|sho|나이키 신발
9904.TW|파우첸|Pou Chen;寶成|sho|신발 1위
1476.TW|에클랏|Eclat;儒鴻|oem tex|룰루레몬 원단
1477.TW|마칼롯|Makalot;聚陽|oem|의류 생산
2020.HK|안타|Anta;安踏|spo|중국 스포츠 1위
2331.HK|리닝|Li Ning;李寧|spo|중국 스포츠
2313.HK|선저우|Shenzhou;申洲|oem|나이키·유니클로 생산
002064.SZ|화펑케미칼|Huafon;华峰|spx|스판덱스
ITX.MC|인디텍스|Inditex;Zara|spa|자라
HM-B.ST|H&M|H&M|spa|대량 패션
MC.PA|LVMH|LVMH|lux|루이비통
RMS.PA|에르메스|Hermes;Hermès|lux|명품
KER.PA|케링|Kering;Gucci|lux|구찌
CFR.SW|리치몬트|Richemont;Cartier|lux|까르띠에
ADS.DE|아디다스|Adidas|spo sho|스포츠 2위
PUM.DE|푸마|Puma|spo|스포츠
003200.KS|일신방직|Ilshin Spinning|tex|면사·원단
003610.KS|방림|Pangrim|tex|염색·가공 직물
3401.T|데이진|Teijin|ind|아라미드·산업용 섬유
""")

CLAIMS = _claims("""
111770.KS|oem|노스페이스·룰루레몬 등|sales|2026-11|3분기 매출 1조 2,163억원(+1%), 영업이익 1,990억원(+10%)이다. 자전거 사업 적자가 줄었다.|https://www.businesspost.co.kr/BP?command=article_view&num=452119
105630.KS|oem|미국 유통사|sales|2026-11|3분기 영업이익이 2억 4,730만원으로 99.3% 줄었다. 못 받을 돈을 비용으로 잡고 환율도 나빴다.|https://supple.kr/news/cmweo2om25gdval9pvj4bbku7
241590.KS|sho|아디다스 등|sales|2026-11|3분기 영업이익이 약 37억원으로 늘었지만 매출은 4.2% 줄고 순손실 175억원을 냈다.|https://www.vegannews.co.kr/news/article.html?no=405729
383220.KS|fas|중국·한국 소비자|sales|2026-11|3분기 영업이익이 1,084억원으로 15.3% 줄었다. 중국 매장에 쌓인 옷을 줄이려고 덜 보냈다.|https://www.hankooki.com/news/articleView.html?idxno=348618
081660.KS|spo|전 세계|sales|2026-11|3분기 매출 1조 1,254억원(+3.4%), 영업이익 1,280억원(-3%)이다.|https://www.hankooki.com/news/articleView.html?idxno=348618
020000.KS|fas|국내 소비자|sales|2026-11|3분기 영업이익이 75억 7,400만원으로 206.1% 늘었다.|https://www.vegannews.co.kr/news/article.html?no=399710
031430.KS|fas|국내 소비자|sales|2026-11|3분기 영업이익 51억원으로 흑자로 돌아섰다. 매출은 16.6% 늘었다.|https://www.datanews.co.kr/news/article.html?no=147667
298020.KS|spx|의류 원단 회사|sales|2026-10|3분기 영업이익이 1,102억원으로 97% 늘었다. 직전 분기보다는 42% 줄었다.|https://supple.kr/news/cmvut9lcutboc13pame1qgx1x
NKE|spo|전 세계|sales|2026-12|9~11월 매출이 110억 2,000만 달러로 11% 줄었다. 중국은 29% 줄었다.|https://ad-hoc-news.de/boerse/news/unternehmensnachrichten/nike-s-turnaround-test-full-price-sales-faster-supply-chains-and-a-sell-call-that-looks-past-fiscal/70699669
ITX.MC|spa|전 세계|sales|2026-12|아홉 달 매출이 305억 유로로 8.4% 늘었다. 회사 값이 LVMH를 넘어섰다.|https://fashionequityfirm.substack.com/p/mass-market-just-passed-luxury
""")

EXPORTS = _prices("""
knt|옷·신발|니트 옷|6109 6110|fas
wov|옷·신발|직물 옷|6203 6204|fas
sho|옷·신발|신발|6402 6403 6404|sho
bag|옷·신발|가방|4202|lux
und|옷·신발|속옷|6107 6108|oem
soc|옷·신발|양말·스타킹|6115|oem
hat|옷·신발|모자|6505|oem
glo|옷·신발|장갑|6116|spo
gla|옷·신발|안경테·선글라스|9003 9004|fas
shp|옷·신발|신발 부품|6406|sho
ara|실·천|아라미드|540211|ind
sta|실·천|합성 솜(단섬유)|5503|spx
non|실·천|부직포|5603|ind
coa|실·천|코팅 원단·인조가죽|5903|tex
spx|실·천|합성 실(스판덱스·나일론 등)|5402|spx
tco|실·천|타이어코드|5902|ind
kfb|실·천|니트 원단|6004 6006|tex
wfb|실·천|합성 원단|5407|tex
""")

PLANTS = (
    Plant("미국", "나이키 다음 분기 실적", "NKE", "3월", "예정", "매출이 줄어드는 폭이 좁아지는지. 만드는 회사 주문이 뒤따릅니다"),
    Plant("중국", "스판덱스 새 공장 가동이 끝나는지", "298020.KS", "2027년", "증권사 전망", "증설이 끝나면 값이 오를 수 있습니다"),
)

_W = r"패션|의류|옷|신발|운동화|섬유|원단|스판덱스|타이어코드|아라미드|브랜드|명품|스포츠웨어|apparel|footwear|fashion|sneaker|clothing|textile|spandex|luxury|sportswear|garment|brand|服装|服飾|鞋|纺织|紡織|アパレル|衣料"
TOPIC = Topic(
    key="ind_wear", emoji="👟", title="의류·신발·섬유", short="의류·섬유", unit="분야", db="industry/wear.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(_W, re.I), about_word="의류·신발·섬유", core=re.compile(_W + r"|OEM|재고|바이어|매장|inventory|wholesale|direct-to-consumer", re.I),
    strong=re.compile(r"의류|신발|섬유|원단|타이어코드|스판덱스|아라미드", re.I), weak=re.compile(r"(?!)"),
    kinds=(("ind", r"타이어코드|아라미드"), ("spx", r"스판덱스|나일론|폴리에스터"), ("sho", r"신발"), ("oem", r"의류\s*(?:생산|제조)|OEM"), ("fas", r"의류|브랜드"), ("tex", r"원단|염색|섬유")),
    what="**의류·신발·섬유** 분기 실적, 브랜드 재고와 주문, 생산 회사 고객 변화, 스판덱스·타이어코드 증설과 값, 미국 관세율, 중국 매장", skip="증권사 목표가·주가 등락·신상품 홍보는 빼십시오. 주문은 고객과 증감을, 증설은 나라와 능력을 적으십시오.", weak_word="용도 미상 계약")

WEAR = Industry(
    key="wear", topic=TOPIC, bands=BANDS, page="ind_wear.html", hint="영원무역, 나이키, 스판덱스",
    lead="나이키가 줄어든 자리를 작은 러닝화와 싼 옷이 나눠 갖습니다. 대신 만들어 주는 회사는 어느 고객을 잡았느냐로 성적이 갈렸습니다.",
    market=("나이키의 2026년 9~11월 매출은 110억 2,000만 달러로 11% 줄었고 중국은 29% 줄었습니다.", "https://ad-hoc-news.de/boerse/news/unternehmensnachrichten/nike-s-turnaround-test-full-price-sales-faster-supply-chains-and-a-sell-call-that-looks-past-fiscal/70699669"),
    says={"sales": r"매출|영업이익|영업손실|영업익|순이익|순손실|판매|출하|revenue|sales|net (?:income|profit|loss)|operating (?:income|profit|loss)|fell|rose|売上|営業利益|营收|營收",
          "order": r"수주|계약|체결|인수|증설|착공|준공|확정|order|contract|acquir|expand|sign|受注|订单|訂單",
          "test": r"협의|시험|검토|추진|negotiat|trial|review|pilot|\bMOU\b"},
    labels={"sales": "판매·실적", "order": "계약·증설", "test": "협의·시험", "plan": "계획·전망", "": "근거 없음"},
    steps="sales=팔렸거나 분기 실적으로 나왔다, order=생산 계약·인수·증설이 정해졌다, test=협의·시험 중, plan=계획·전망",
    plants=PLANTS, plant_note="2027년 일정입니다. 2026-12-26에 확인했고 바뀔 수 있습니다. 결과는 '최근 소식'에 쌓입니다.", plant_head=("일정", "2027년에 지켜볼 일정", "일정", "시기"),
    exports=EXPORTS, export_note="영원무역·한세실업은 방글라데시·베트남 공장에서 바로 미국으로 보내 여기 잡히지 않습니다. 옷·신발 수출은 K-브랜드가 한국에서 내보낸 물량에 가깝습니다.", fact="브랜드 재고가 줄었나, 주문이 어느 공장으로 가나")
