"""유럽 상장사 공통 목록과 시세 — 급등락·52주 신고저·볼린저·실적·스크리너·시장타이밍이 같이 쓴다(사용자 2026-12-30 "유럽도 추가할수 있는건 해줘").

목록: 공개 종목 목록(FinanceDatabase, 2026-12)에서 본국 거래소의 대형주를 고르고, 반도체·산업 목록에 이미 있던 유럽 회사와 업종별 대표주를 더했다.
      같은 회사의 다른 나라 상장분(프랑크푸르트의 애플 같은 것)은 넣지 않았다. 한글 이름과 업종은 이 파일에 적어 두어 번역 비용이 없다.
시세: 야후 일봉 한 번으로 급등락과 52주 신고저를 같이 만든다. 거래대금은 유로로 바꾼다(런던은 펜스로 거래돼 100으로 나눈다).
시장 이름 "EU" 는 이 목록을 쓰는 화면에서만 쓴다 — `bot.market.detect_market` 은 종전대로 유럽 종목을 "US" 로 돌려준다(그 값에 기대는 곳이 많다).
"""
from __future__ import annotations

import argparse
import logging
import sys
import threading
import time

log = logging.getLogger("bot.eu_universe")

# 접미사 → (나라, 국기, 거래 통화). GBp = 펜스.
SUFFIX = {
    "DE": ("독일", "🇩🇪", "EUR"), "PA": ("프랑스", "🇫🇷", "EUR"), "AS": ("네덜란드", "🇳🇱", "EUR"), "L": ("영국", "🇬🇧", "GBp"), "SW": ("스위스", "🇨🇭", "CHF"),
    "MI": ("이탈리아", "🇮🇹", "EUR"), "MC": ("스페인", "🇪🇸", "EUR"), "ST": ("스웨덴", "🇸🇪", "SEK"), "CO": ("덴마크", "🇩🇰", "DKK"), "OL": ("노르웨이", "🇳🇴", "NOK"),
    "HE": ("핀란드", "🇫🇮", "EUR"), "BR": ("벨기에", "🇧🇪", "EUR"), "LS": ("포르투갈", "🇵🇹", "EUR"), "VI": ("오스트리아", "🇦🇹", "EUR"), "IR": ("아일랜드", "🇮🇪", "EUR"), "WA": ("폴란드", "🇵🇱", "PLN"),
}
CUR_KO = {"EUR": "유로", "GBp": "펜스", "CHF": "스위스프랑", "SEK": "스웨덴크로나", "DKK": "덴마크크로네", "NOK": "노르웨이크로네", "PLN": "즈워티"}

# 야후 종목코드|한글 이름|업종. 앞 묶음 = 대형주, 뒤 묶음 = 업종별로 더한 회사.
_BIG = """
EXPN.L|익스페리언|전문 서비스;ALE.WA|알레그로|전문 유통;HAL.AS|HAL홀딩|증권·자산운용;VSURE.ST|베리슈어|전문 서비스;VIG.VI|비엔나보험그룹|보험;SPM.MI|사이펨|건설·엔지니어링
III.L|3i그룹|증권·자산운용;ABBN.SW|ABB|전기장비;ABN.AS|ABN암로|은행;ANA.MC|악시오나|건설·엔지니어링;AC.PA|아코르|호텔·레저;ACS.MC|ACS|건설·엔지니어링;ADS.DE|아디다스|의류·명품;ADM.L|애드미럴|보험
ADYEN.AS|아디옌|결제·특수금융;AGN.AS|에이곤|보험;AENA.MC|아에나(공항)|교통 인프라;ADP.PA|파리공항공단|교통 인프라;AGS.BR|아게아스|보험;A5G.IR|AIB그룹|은행;AIR.PA|에어버스|항공우주·방산;AAF.L|에어텔아프리카|통신
AKER.OL|아케르|유전 서비스;AKRBP.OL|아케르BP|석유·가스;AKZA.AS|악조노벨|화학;ALC.SW|알콘|의료기기;ALFA.ST|알파라발|기계;ALV.DE|알리안츠|보험;AMS.MC|아마데우스IT|IT 서비스;AMRZ.SW|암라이즈|건자재
AMUN.PA|아문디|증권·자산운용;AAL.L|앵글로아메리칸|광업·금속;ABI.BR|AB인베브|음료;ANTO.L|안토파가스타|광업·금속;MAERSK-B.CO|머스크|해운;MT.AS|아르셀로미탈|광업·금속;ASM.AS|ASM인터내셔널|반도체·장비
ASML.AS|ASML|반도체·장비;ASRNL.AS|ASR네덜란드|보험;ASSA-B.ST|아사아블로이|건축 제품;G.MI|제네랄리|보험;ABF.L|어소시에이티드브리티시푸즈|식품;AZN.L|아스트라제네카|제약;ATCO-A.ST|아틀라스콥코|기계;AV.L|아비바|보험
CS.PA|악사|보험;BA.L|BAE시스템스|항공우주·방산;BMED.MI|방카메디올라눔|은행;BMPS.MI|몬테데이파스키은행|은행;BBVA.MC|BBVA|은행;BAMI.MI|방코BPM|은행;BCP.LS|밀레니엄BCP|은행;SAB.MC|사바델은행|은행
SAN.MC|산탄데르|은행;BKT.MC|방킨테르|은행;BIRG.IR|아일랜드은행|은행;PEO.WA|페카오은행|은행;BCVN.SW|보주은행|은행;BARC.L|바클레이스|은행;BAS.DE|바스프|화학;BG.VI|BAWAG|은행;BAYN.DE|바이엘|제약
BMW.DE|BMW|자동차;BEZ.L|비즐리|보험;BEI.DE|바이어스도르프|화장품·개인용품;BEAN.SW|벨리모|건축 제품;BESI.AS|베시|반도체·장비;BIM.PA|비오메리으|의료기기;BNP.PA|BNP파리바|은행;BOL.ST|볼리덴|광업·금속
BOL.PA|볼로레|엔터·게임;EN.PA|부이그|건설·엔지니어링;BPE.MI|BPER은행|은행;BP.L|BP|석유·가스;BATS.L|브리티시아메리칸토바코|담배;BT-A.L|BT그룹|통신;BNZL.L|번즐|산업재 유통·임대;BVI.PA|뷰로베리타스|전문 서비스
CABK.MC|카이샤은행|은행;CAP.PA|캡제미니|IT 서비스;CA.PA|까르푸|식료품 유통;CLNX.MC|셀넥스(통신탑)|통신;LISN.SW|린트|식품;CDI.PA|크리스찬디올|의류·명품;CCEP.L|코카콜라유로퍼시픽|음료;CCH.L|코카콜라HBC|음료
COLO-B.CO|콜로플라스트|의료기기;CBK.DE|코메르츠방크|은행;SGO.PA|생고뱅|건축 제품;CFR.SW|리치몬트|의류·명품;ML.PA|미쉐린|자동차 부품;CPG.L|컴패스그룹|호텔·레저;CON.DE|콘티넨탈|자동차 부품;ACA.PA|크레디아그리콜|은행
CVC.AS|CVC캐피털|증권·자산운용;DTG.DE|다임러트럭|기계;BN.PA|다논|식품;DANSKE.CO|단스케은행|은행;AM.PA|다쏘항공|항공우주·방산;DSY.PA|다쏘시스템|소프트웨어;DHER.DE|딜리버리히어로|종합·온라인 유통
DEMANT.CO|디만트(보청기)|의료기기;DBK.DE|도이체방크|은행;DB1.DE|도이체뵈르제|증권·자산운용;LHA.DE|루프트한자|항공사;DTE.DE|도이치텔레콤|통신;DHL.DE|DHL|물류;DGE.L|디아지오|음료;DPLM.L|디플로마|산업재 유통·임대
DNB.OL|DNB은행|은행;P911.DE|포르쉐AG|자동차;DSFIR.AS|DSM피르메니히|화학;DSV.CO|DSV|물류;DWS.DE|DWS|증권·자산운용;EDP.LS|EDP|종합 유틸리티;EDPR.LS|EDP리뉴어블스|발전·재생에너지
FGR.PA|에파주|건설·엔지니어링;ELI.BR|엘리아(송전)|전력;EMSN.SW|엠스케미|화학;EBK.DE|EnBW|종합 유틸리티;EDV.L|인데버마이닝|광업·금속;ELE.MC|엔데사|전력;ENEL.MI|에넬|종합 유틸리티;ENGI.PA|엔지|종합 유틸리티
ENI.MI|에니|석유·가스;EOAN.DE|이온|종합 유틸리티;EPI-A.ST|에피록|기계;EQT.ST|EQT|증권·자산운용;EQNR.OL|에퀴노르|석유·가스;EBS.VI|에르스테그룹|은행;EBP.WA|에르스테은행폴란드|은행;EL.PA|에실로룩소티카|의료기기
ESSITY-B.ST|에시티|생활용품;ERF.PA|유로핀즈|생명과학 장비;ENX.PA|유로넥스트|증권·자산운용;EVO.ST|에볼루션|호텔·레저;EVK.DE|에보닉|화학;EXO.AS|엑소르|증권·자산운용;RACE.MI|페라리|자동차;FER.MC|페로비알|교통 인프라
FBK.MI|피네코은행|은행;FORTUM.HE|포르툼|발전·재생에너지;FRE.DE|프레제니우스|의료 서비스;FME.DE|프레제니우스메디컬케어|의료 서비스;GALD.SW|갈더마|제약;GALP.LS|갈프|석유·가스;G1A.DE|GEA|기계;GEBN.SW|게베리트|건축 제품
GMAB.CO|젠맙|바이오;GET.PA|겟링크(해저터널)|철도·육상운송;GIVN.SW|지보단|화학;GJF.OL|옌시디게보험|보험;GLEN.L|글렌코어|광업·금속;GSK.L|GSK|제약;HLN.L|헤일리온|제약;HLMA.L|할마|복합기업;HNR1.DE|하노버재보험|보험
HLAG.DE|하파그로이드|해운;HEI.DE|하이델베르크머티리얼즈|건자재;HEIA.AS|하이네켄|음료;HBAN.SW|헬베티아발로이즈|보험;HEN3.DE|헨켈|생활용품;HAG.DE|헨졸트|항공우주·방산;RMS.PA|에르메스|의류·명품;HEXA-B.ST|헥사곤|전자부품·계측
HM-B.ST|H&M|의류·명품;HOT.DE|호흐티프|건설·엔지니어링;HOLN.SW|홀심|건자재;HSBA.L|HSBC|은행;IBE.MC|이베르드롤라|종합 유틸리티;IMB.L|임페리얼브랜즈|담배;IDR.MC|인드라|IT 서비스;ITX.MC|인디텍스|전문 유통
INDU-C.ST|인더스트리배르덴|증권·자산운용;IFX.DE|인피니언|반도체·장비;INF.L|인포마|미디어;ING.WA|ING은행폴란드|은행;INGA.AS|ING|은행;IHG.L|인터컨티넨탈호텔|호텔·레저;IAG.MC|IAG(영국항공)|항공사
ITRK.L|인터텍|전문 서비스;ISP.MI|인테사산파올로|은행;LATO-B.ST|라투르|증권·자산운용;INVE-B.ST|인베스터AB|증권·자산운용;IPN.PA|입센|제약;JMT.LS|제로니무마르팅스|식료품 유통;BAER.SW|율리우스베어|은행;KBC.BR|KBC|은행
KER.PA|케링|의류·명품;KRZ.IR|케리그룹|식품;KESKOB.HE|케스코|식료품 유통;KGH.WA|KGHM(구리)|광업·금속;KRX.IR|킹스팬|건축 제품;LI.PA|클레피에르|리츠;KBX.DE|크노르브렘제|기계;KNEBV.HE|코네|기계
KOG.OL|콩스베르그|항공우주·방산;AD.AS|아홀드델헤이즈|식료품 유통;KPN.AS|KPN|통신;PHIA.AS|필립스|의료기기;KNIN.SW|퀴네앤드나겔|물류;AI.PA|에어리퀴드|화학;LGEN.L|리걸앤드제너럴|보험;LR.PA|르그랑|전기장비
LUND-B.ST|룬드베리|증권·자산운용;LDO.MI|레오나르도|항공우주·방산;LIFCO-B.ST|리프코|복합기업;LLOY.L|로이즈뱅킹|은행;LOGN.SW|로지텍|컴퓨터·하드웨어;LSEG.L|런던증권거래소|증권·자산운용;LONN.SW|론자|생명과학 장비
OR.PA|로레알|화장품·개인용품;LOTB.BR|로투스베이커리|식품;LPP.WA|LPP|의류·명품;MC.PA|LVMH|의류·명품;MICC.AS|매그넘아이스크림|식품;MAP.MC|마프레|보험;MKS.L|막스앤드스펜서|종합·온라인 유통;MBK.WA|엠뱅크|은행
MB.MI|메디오방카|은행;MBG.DE|메르세데스벤츠|자동차;MRK.DE|머크KGaA|제약;METSO.HE|메초|기계;MONC.MI|몽클레르|의류·명품;MOWI.OL|모위(연어)|식품;MTX.DE|MTU에어로엔진스|항공우주·방산;MUV2.DE|뮌헨재보험|보험
NG.L|내셔널그리드|전력;NTGY.MC|나투르지|가스;NWG.L|냇웨스트|은행;NESTE.HE|네스테|석유·가스;NESN.SW|네슬레|식품;NXT.L|넥스트|전문 유통;NN.AS|NN그룹|보험;NOKIA.HE|노키아|통신장비;NDA-FI.HE|노르디아은행|은행
NHY.OL|노르스크하이드로|광업·금속;NOVN.SW|노바티스|제약;NSIS-B.CO|노보네시스|화학;NOVO-B.CO|노보노디스크|제약;OMV.VI|OMV|석유·가스;ORA.PA|오랑주|통신;PGHN.SW|파트너스그룹|증권·자산운용;PSON.L|피어슨|소비자 서비스
RI.PA|페르노리카|음료;PKN.WA|오를렌|석유·가스;PST.MI|포스테이탈리아네|물류;PKO.WA|PKO은행|은행;PZU.WA|PZU보험|보험;PRX.AS|프로서스|인터넷 서비스;PRU.L|프루덴셜|보험;PRY.MI|프리즈미안|전기장비;PUB.PA|퍼블리시스|미디어
PUIG.MC|푸이그|화장품·개인용품;RBI.VI|라이파이젠은행|은행;RKT.L|레킷|생활용품;REL.L|렐릭스|전문 서비스;REP.MC|렙솔|석유·가스;RXL.PA|렉셀|산업재 유통·임대;RHM.DE|라인메탈|항공우주·방산;RIO.L|리오틴토|광업·금속
RR.L|롤스로이스|항공우주·방산;ORSTED.CO|오스테드|발전·재생에너지;RWE.DE|RWE|종합 유틸리티;RYA.IR|라이언에어|항공사;SAAB-B.ST|사브|항공우주·방산;SAF.PA|사프란|항공우주·방산;SGE.L|세이지|소프트웨어;SAMPO.HE|삼포|보험
SDZ.SW|산도스|제약;SAND.ST|샌드빅|기계;SAN.PA|사노피|제약;SAP.DE|SAP|소프트웨어;DIM.PA|싸토리우스스테딤|생명과학 장비;SU.PA|슈나이더|전기장비;SDR.L|슈로더|증권·자산운용;SGRO.L|세그로|리츠;SVT.L|세번트렌트|수도
SHEL.L|쉘|석유·가스;SIE.DE|지멘스|기계;ENR.DE|지멘스에너지|전기장비;SHL.DE|지멘스헬시니어스|의료기기;SIKA.SW|시카|화학;SEB-A.ST|SEB은행|은행;SKA-B.ST|스칸스카|건설·엔지니어링;SKF-B.ST|SKF|기계
SN.L|스미스앤드네퓨|의료기기;SMIN.L|스미스그룹|기계;SRG.MI|스남(가스망)|가스;GLE.PA|소시에테제네랄|은행;SOON.SW|소노바(보청기)|의료기기;SSAB-A.ST|SSAB|광업·금속;SSE.L|SSE|종합 유틸리티;STAN.L|스탠다드차타드|은행
STMPA.PA|ST마이크로|반도체·장비;STR.VI|스트라바크|건설·엔지니어링;STMN.SW|스트라우만|의료기기;SHB-A.ST|한델스방켄|은행;UHR.SW|스와치그룹|의류·명품;SWED-A.ST|스웨드뱅크|은행;SOBI.ST|소비(희귀약)|제약
SCMN.SW|스위스콤|통신;SLHN.SW|스위스라이프|보험;SPSN.SW|스위스프라임사이트|부동산;SREN.SW|스위스리|보험;SY1.DE|심라이즈|화학;TLX.DE|탈란크스|보험;TPRO.MI|테크노프로브|반도체·장비;TEL2-B.ST|텔레2|통신
TIT.MI|텔레콤이탈리아|통신;ERIC-B.ST|에릭슨|통신장비;TEF.MC|텔레포니카|통신;TEL.OL|텔레노르|통신;TELIA.ST|텔리아|통신;TEN.MI|테나리스|유전 서비스;TRN.MI|테르나(송전)|전력;TSCO.L|테스코|식료품 유통
HO.PA|탈레스|항공우주·방산;TTE.PA|토탈에너지스|석유·가스;8TRA.DE|트라톤|기계;TRYG.CO|트뤼그보험|보험;UBSG.SW|UBS|은행;UCB.BR|UCB|바이오;URW.PA|유니베일로담코|리츠;UCG.MI|유니크레딧|은행;ULVR.L|유니레버|생활용품
UN0.DE|유니퍼|전력;UNI.MI|유니폴|보험;UU.L|유나이티드유틸리티스|수도;UMG.AS|유니버설뮤직|엔터·게임;UPM.HE|UPM|제지·목재;VACN.SW|VAT그룹|기계;VIE.PA|베올리아|종합 유틸리티;VER.VI|페어분트|전력
VWS.CO|베스타스|전기장비;DG.PA|빈치|건설·엔지니어링;VOD.L|보다폰|통신;VOW3.DE|폭스바겐|자동차;VOLV-B.ST|볼보|기계;VNA.DE|보노비아|부동산;VAR.OL|보르에네르기|석유·가스;WISE.L|와이즈|결제·특수금융
WKL.AS|볼터스클루버|전문 서비스;WRT1V.HE|바르질라|기계;YAR.OL|야라|화학;ZURN.SW|취리히보험|보험;SGSN.SW|SGS|전문 서비스;ARGX.BR|아르젠엑스|바이오;STLAM.MI|스텔란티스|자동차;FRES.L|프레스니요|광업·금속
SUBC.OL|서브시7|유전 서비스;FRO.OL|프론트라인|석유·가스;ROG.SW|로슈|제약;SRT3.DE|싸토리우스|생명과학 장비;SCHP.SW|쉰들러|기계;BHP.L|BHP|광업·금속;CARL-B.CO|칼스버그|음료;ORNBV.HE|오리온|제약
"""
_MORE = """
SOI.PA|소이텍|반도체·장비;AIXA.DE|엑시트론|반도체·장비;WAF.DE|실트로닉|반도체·장비;AMS.SW|ams오스람|반도체·장비;SMHN.DE|쥐스마이크로텍|반도체·장비;MELE.BR|멜렉시스|반도체·장비;NOD.OL|노르딕세미컨덕터|반도체·장비
XFAB.PA|X-FAB|반도체·장비;TECN.SW|테칸|의료기기;INRN.SW|인터롤|기계;COTN.SW|코멧|전자부품·계측;ELG.DE|엘모스|반도체·장비;SOLB.BR|솔베이|화학;UMI.BR|유미코어|화학;RNO.PA|르노|자동차;ALO.PA|알스톰|기계
VK.PA|발루렉|광업·금속;AF.PA|에어프랑스KLM|항공사;TEP.PA|텔레퍼포먼스|전문 서비스;WLN.PA|월드라인|소프트웨어;EDEN.PA|에덴레드|결제·특수금융;SW.PA|소덱소|전문 서비스;ALSN.SW|알소|전자부품·계측;PUM.DE|푸마|의류·명품
ZAL.DE|잘란도|종합·온라인 유통;BNR.DE|브렌타크|화학;LXS.DE|랑세스|화학;SDF.DE|K+S|화학;TKA.DE|티센크루프|건축 제품;HFG.DE|헬로프레시|종합·온라인 유통;NEM.DE|네메첵|소프트웨어;RAA.DE|라치오날|기계
G24.DE|스카우트24|인터넷 서비스;EVD.DE|CTS이벤팀|엔터·게임;KGX.DE|키온|기계;NDX1.DE|노르덱스|기계;SGL.DE|SGL카본|화학;JEN.DE|예놉틱|전자부품·계측;PSN.L|퍼시몬|가정용 내구재;BTRW.L|배럿레드로|가정용 내구재
TW.L|테일러윔피|가정용 내구재;WTB.L|위트브레드|호텔·레저;EZJ.L|이지젯|항공사;RTO.L|렌토킬|전문 서비스;CRDA.L|크로다|화학;SPX.L|스파이렉스|기계;MNDI.L|몬디|제지·목재;JMAT.L|존슨매티|화학;ITV.L|ITV|미디어
BRBY.L|버버리|의류·명품;SBRY.L|세인즈버리|식료품 유통;KGF.L|킹피셔|전문 유통;WEIR.L|위어그룹|기계;IMI.L|IMI|기계;ROR.L|로토크|기계;MRO.L|멜로즈|항공우주·방산;BAB.L|밥콕인터내셔널|건설·엔지니어링;QQ.L|키네틱|항공우주·방산
ICG.L|ICG|증권·자산운용;HIK.L|히크마|제약;AUTO.L|오토트레이더|인터넷 서비스;RMV.L|라이트무브|인터넷 서비스;OCDO.L|오카도|식료품 유통;MNG.L|M&G|증권·자산운용;LAND.L|랜드시큐리티스|리츠;BLND.L|브리티시랜드|리츠
ALLFG.AS|올펀즈|증권·자산운용;IMCD.AS|IMCD|화학;RAND.AS|란드스타트|전문 서비스;BFIT.AS|베이직핏|호텔·레저;SBMO.AS|SBM오프쇼어|유전 서비스;VPK.AS|보팍|석유·가스;WDP.BR|WDP|리츠;COLR.BR|콜루이트|식료품 유통
SYENS.BR|시엔스코|화학;ACKB.BR|아커만스|건설·엔지니어링;DIE.BR|디테렌|전문 유통;LIGHT.AS|시그니파이|전기장비;AALB.AS|알버츠|기계;GRF.MC|그리폴스|제약;ROVI.MC|로비제약|제약;ACX.MC|아세리녹스|광업·금속
ENG.MC|에나가스|가스;RED.MC|레데이아(송전)|전력;MRL.MC|메를린프로퍼티스|리츠;COL.MC|콜로니알|리츠;FDR.MC|플루이드라|기계;SLR.MC|솔라리아|발전·재생에너지;NEXI.MI|넥시|소프트웨어;AMP.MI|앰플리폰|의료기기
DIA.MI|디아소린|바이오;INW.MI|INWIT(통신탑)|통신;PIRC.MI|피렐리|자동차 부품;BC.MI|브루넬로쿠치넬리|의류·명품;CPR.MI|캄파리|음료;HER.MI|헤라|종합 유틸리티;A2A.MI|A2A|종합 유틸리티;IG.MI|이탈가스|가스
BZU.MI|부치|건자재;SFER.MI|페라가모|의류·명품;NIBE-B.ST|니베|건축 제품;BEIJ-B.ST|베이예르|산업재 유통·임대;TREL-B.ST|트렐레보리|기계;SAGA-B.ST|사가크스|부동산;SECU-B.ST|시큐리타스|기업 서비스
ALIV-SDB.ST|오토리브|자동차 부품;HUSQ-B.ST|허스크바나|기계;GETI-B.ST|게틴게|의료기기;ELUX-B.ST|일렉트로룩스|가정용 내구재;KINV-B.ST|신네비크|증권·자산운용;CAST.ST|카스텔룸|부동산;EMBRAC-B.ST|엠브레이서|엔터·게임
SINCH.ST|신치|통신;NEL.OL|넬(수소)|기계;TOM.OL|톰라|기업 서비스;SALM.OL|살마르(연어)|식품;STB.OL|스토어브랜드|증권·자산운용;KID.OL|키드|전문 유통;STERV.HE|스토라엔소|제지·목재;HUH1V.HE|후타마키|포장재
ELISA.HE|엘리사|통신;KCR.HE|코네크레인스|기계;TIETO.HE|티에토|IT 서비스;GN.CO|GN스토어노르드|의료기기;JYSK.CO|유스케은행|은행;ROCK-B.CO|록울|건축 제품;RBREW.CO|로열유니브루|음료;AMBU-B.CO|암부|의료기기
BAVA.CO|바바리안노르딕|바이오;ISS.CO|ISS|전문 서비스;NETC.CO|넷컴퍼니|IT 서비스;PNDORA.CO|판도라|의류·명품;CDR.WA|CD프로젝트|엔터·게임;DNP.WA|디노폴스카|식료품 유통;ANDR.VI|안드리츠|기계
VOE.VI|푀스트알피네|광업·금속;WIE.VI|비너베르거|건자재;LNZ.VI|렌칭|화학;GF.SW|게오르그피셔|기계;SUN.SW|술처|기계;CLN.SW|클라리언트|화학;AVOL.SW|아볼타|전문 유통;TEMN.SW|테메노스|소프트웨어;BARN.SW|바리칼레보|식품
BCHN.SW|부르크하르트|기계;DKSH.SW|DKSH|전문 서비스;GL9.IR|글란비아|식품;BWY.L|벨웨이|가정용 내구재;NOS.LS|NOS|통신;SEM.LS|세마파|제지·목재;NVG.LS|나비게이터|제지·목재;CTT.LS|포르투갈우편|물류
SHA0.DE|셰플러|자동차 부품;FR.PA|발레오|자동차 부품;BRE.MI|브렘보|자동차 부품;FRVIA.PA|포르비아|자동차 부품;ETL.PA|유텔샛|통신;NEX.PA|넥상스|전기장비;KAP.L|카자톰프롬|광업·금속;UBI.PA|유비소프트|엔터·게임
"""


def _parse(text: str) -> dict[str, tuple[str, str]]:
    return {a: (b, c) for a, b, c in (x.split("|") for ln in text.split("\n") for x in ln.split(";") if x.strip())}


BIG = _parse(_BIG)
ALL = {**BIG, **_parse(_MORE)}
_BIG0, _ALL0 = dict(BIG), dict(ALL)


def refresh() -> None:
    """화면의 '넣을까요?' 에서 넣고 뺀 회사를 이 프로세스의 목록에 맞춘다."""
    from bot.ideas import more
    adds, no = more("eu")
    new = {d["tk"]: (d["n"], d["i"]) for d in adds if d["tk"] not in _ALL0}
    for box, base in ((BIG, _BIG0), (ALL, _ALL0)):
        want = {t: v for t, v in {**base, **new}.items() if t not in no}
        if box != want:
            for t in [t for t in box if t not in want]:
                box.pop(t)
            box.update(want)


refresh()
HL_CACHE, MV_CACHE, PX_CACHE = "highlow_eu_v1.json", "eu_movers_v1.json", "eu_px_v1.json"
TOP = 30
_lock = threading.Lock()


def is_eu(tk) -> bool:
    """유럽 거래소 종목인가 — 접미사로만 본다(목록에 없는 회사도 유럽이다)."""
    a, dot, s = str(tk or "").upper().rpartition(".")
    return bool(a and dot and s in SUFFIX)


def cur_of(tk: str) -> str:
    return SUFFIX[str(tk).upper().rpartition(".")[2]][2]


def names() -> dict[str, str]:
    return {t: n for t, (n, _i) in ALL.items()}


def eur_rate(cur: str, pool: dict | None = None) -> float | None:
    """그 통화 1단위가 몇 유로인지. 환율을 못 받으면 None(지어내지 않는다)."""
    if cur == "EUR":
        return 1.0
    from bot.market_overview import fx_per_dollar
    if pool is None:
        from bot.naver_marketindex import fetch_world_fx
        pool = fetch_world_fx()
    e, c = fx_per_dollar(pool or {}, "EUR"), fx_per_dollar(pool or {}, "GBP" if cur == "GBp" else cur)
    return e["close"] / c["close"] / (100 if cur == "GBp" else 1) if e and c else None


def _download(tks: list[str]) -> tuple[dict, int]:
    """{종목: 1년 일봉}, 실패한 묶음 수."""
    import yfinance as yf
    out, fail = {}, 0
    for size, todo in ((120, tks), (40, None)):                  # 한 번에 받다 빠진 종목은 작은 묶음으로 한 번 더
        todo = [t for t in tks if t not in out] if todo is None else todo
        for i in range(0, len(todo), size):
            part = todo[i:i + size]
            try:
                df = yf.download(part, period="1y", interval="1d", group_by="ticker", threads=True, progress=False, auto_adjust=False)
            except Exception as exc:                             # noqa: BLE001 — 한 묶음이 나머지를 막지 않게
                log.warning("eu: 일봉 묶음 실패 — %s", exc)
                fail += 1
                continue
            if df is None or df.empty:
                fail += 1
                continue
            multi = getattr(df.columns, "nlevels", 1) > 1
            have = set(df.columns.get_level_values(0)) if multi else set(part[:1])
            for t in part:
                if t in have:
                    x = (df[t] if multi else df).dropna(subset=["Close", "High", "Low"])
                    if len(x) >= 20:
                        out[t] = x
            time.sleep(0.2)
    return out, fail


def build(px: dict, *, rate=None) -> dict:
    """일봉 → 급등락·52주 신고저(순수). 가장 최근 거래일의 봉이 있는 종목만 본다(그날 쉰 나라의 옛 값을 오늘로 세지 않게)."""
    dates: dict[str, int] = {}
    for x in px.values():
        d = str(x.index[-1])[:10]
        dates[d] = dates.get(d, 0) + 1
    day = max((d for d, n in dates.items() if n >= len(px) * 0.1), default="")
    rates: dict[str, float | None] = {}
    rows, high, low = [], [], []
    for t, x in px.items():
        if str(x.index[-1])[:10] != day or not (x["Volume"].iloc[-1] > 0):
            continue
        c, p = float(x["Close"].iloc[-1]), float(x["Close"].iloc[-2])
        pct = round((c / p - 1) * 100, 2) if p > 0 else None
        if pct is None or abs(pct) > 75:                         # 분할이 덜 반영된 봉
            continue
        cur = cur_of(t)
        if cur not in rates:
            rates[cur] = (rate or eur_rate)(cur)
        vol = int(x["Volume"].iloc[-1])
        n, ind = ALL.get(t, (t, ""))
        r = {"ticker": t, "name": f"{SUFFIX[t.rpartition('.')[2]][1]} {n}" + ("" if cur == "EUR" else f" · {CUR_KO[cur]}"), "price": round(c, 2), "pct": pct, "vol": vol,
             "value": round(c * vol * rates[cur] / 1e8, 4) if rates[cur] else None, "mcap": None, "ind": ind}
        rows.append(r)
        if float(x["High"].iloc[-1]) >= float(x["High"].iloc[:-1].max()):
            high.append(r)
        if float(x["Low"].iloc[-1]) <= float(x["Low"].iloc[:-1].min()):
            low.append(dict(r))
    val = lambda r: -(r["value"] or 0)                           # noqa: E731
    return {"day": day, "n": len(rows), "no_fx": sorted(c for c, v in rates.items() if not v), "high": sorted(high, key=val), "low": sorted(low, key=val),
            "px": {r["ticker"]: [r["price"], r["pct"]] for r in rows},
            "up": sorted((r for r in rows if r["pct"] > 0), key=lambda r: -r["pct"])[:TOP], "down": sorted((r for r in rows if r["pct"] < 0), key=lambda r: r["pct"])[:TOP]}


def compute() -> dict:
    """한 번 받아 두 화면의 저장분을 같이 쓴다. 두 화면이 거의 동시에 부르면 뒤의 것은 방금 받은 것을 쓴다."""
    from bot.finviz_client import _cached
    with _lock:
        return _cached(HL_CACHE, ttl=600) or _compute()


def _compute() -> dict:
    from bot.finviz_client import _cache_write, _cached, _now_label, yf_paused
    refresh()
    if yf_paused():
        return _cached(HL_CACHE, ttl=7 * 86400) or {}
    px, fail = _download(list(ALL))
    if len(px) < len(ALL) * 0.5:                                 # 절반도 못 받으면 옛 저장분을 덮지 않는다
        raise RuntimeError(f"유럽 {len(ALL)}종목 중 {len(px)}종목만 받음(실패한 묶음 {fail})")
    b = build(px)
    src = f"유럽 주요 {b['n']:,}종목(야후 일봉) · {b['day'][5:]} 장" + (f" · {'·'.join(CUR_KO[c] for c in b['no_fx'])} 환율을 못 받아 거래대금 일부가 비었습니다" if b["no_fx"] else "")
    ts = _now_label()
    hl = {"high": b["high"], "low": b["low"], "ts": ts, "source": src, "universe": len(ALL), "scanned": b["n"], "batch_fail": fail}
    _cache_write(HL_CACHE, hl)
    _cache_write(MV_CACHE, {"up": b["up"], "down": b["down"], "ts": ts, "source": src})
    _cache_write(PX_CACHE, {"day": b["day"], "px": b["px"]})
    return hl


def quote(tk: str) -> dict | None:
    """저장해 둔 시세 {price, pct, ts} — 종목명 옆 등락률이 쓴다(원천을 부르지 않는다). 나흘 넘게 묵으면 싣지 않는다."""
    from bot.finviz_client import _cached
    d = _cached(PX_CACHE, ttl=4 * 86400) or {}
    p = (d.get("px") or {}).get(str(tk).upper())
    return {"price": p[0], "pct": p[1], "ts": d.get("day")} if p else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="유럽 종목 목록·시세")
    ap.add_argument("--check", action="store_true", help="저장된 결과만 본다(원천을 부르지 않는다)")
    ap.add_argument("--probe", action="store_true", help="야후에서 한 번 받아 본다(저장하지 않는다)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(f"# eu_universe · {sys.executable} · 목록 {len(ALL)}종목(대형주 {len(BIG)})")
    if a.probe:
        px, fail = _download(list(ALL))
        b = build(px)
        gone = [f"{t} {ALL[t][0]}" for t in ALL if t not in px]
        print(f"{'✅' if len(px) >= len(ALL) * 0.9 else '⚠️'} 받음 {len(px)}/{len(ALL)} · 실패한 묶음 {fail} · {b['day']} 장 {b['n']}종목 · 신고가 {len(b['high'])} · 신저가 {len(b['low'])}")
        print("   못 받은 종목: " + (", ".join(gone[:40]) + (f" 외 {len(gone) - 40}" if len(gone) > 40 else "") or "없음"))
        print("   환율 없음: " + (", ".join(b["no_fx"]) or "없음"))
        return 0
    from bot.finviz_client import _cached
    rc = 0
    for nm, f, k in (("52주 신고저", HL_CACHE, ("high", "low")), ("급등·급락", MV_CACHE, ("up", "down"))):
        d = _cached(f, ttl=30 * 86400)
        if not d:
            print(f"❓ {nm}: 아직 저장된 결과가 없습니다 — 유럽 장이 열리는 시간(한국 16~17시부터)에 화면을 열거나 매시 15·45분 수집을 기다리면 채워집니다")
            rc = 2
            continue
        print(f"✅ {nm}: {d.get('ts')} · {d.get('source')} · {len(d[k[0]])}/{len(d[k[1]])}종목")
    return rc


if __name__ == "__main__":
    sys.exit(main())
