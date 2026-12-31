"""FRED 보드 카탈로그 — PPI 투자신호(ppi.html)·글로벌 유동성(liquidity.html) 시리즈 정의.

원본: 사용자 업로드 bambooinvesting FRED_PPI / Global_Liquidity_v2 대시보드(2026-07-02)의
시리즈·해설을 시드로, (a) 관련주를 KR→US·JP·TW 멀티마켓 보강 (b) PPI 15종(조선·해운·
철도·공작기계·반도체장비·의약품·의료기기·원유·가스·타이어·자동차·트럭·항공·비료·식품)
(c) 유동성 8종(지준 WRESBAL·ECB자산·VIX·기대인플레·은행신용·기업대출·IORB·원달러) 확장.
전부 FRED 무료 시리즈(₩0). 데이터 fetch·지표계산·렌더는 bot/fred_boards.py.
카탈로그 수정 = 이 파일만 (렌더 자동 반영). Phase 2(BOK ECOS·중국 AKShare)는 REFERENCE.
"""

PPI_SERIES = [
    {'id': 'PCU3364133641', 'name': 'Aerospace Product & Parts Mfg', 'cat': 'Aerospace & Defense', 'stocks': '항공우주 — KR: 한화에어로스페이스·KAI / US: Boeing·Lockheed / JP: 미쓰비시중공업'},
    {'id': 'PCU336411336411', 'name': 'Aircraft Manufacturing (완제기)', 'cat': 'Aerospace & Defense', 'stocks': '항공기 — KR: KAI / US: Boeing·Lockheed / EU: Airbus'},
    {'id': 'WPSFD49405', 'name': 'Government Purchases - Defense', 'cat': 'Aerospace & Defense', 'stocks': '방산 — KR: 한화에어로스페이스·LIG넥스원 / US: RTX·Northrop / JP: 미쓰비시중공업'},
    {'id': 'PCU335911335911', 'name': 'Battery Manufacturing', 'cat': 'Battery & Storage', 'stocks': '배터리 — KR: 삼성SDI·LG에너지솔루션 / JP: 파나소닉 / CN: CATL / US: Tesla'},
    {'id': 'PCU3359133591', 'name': 'Storage Battery Mfg', 'cat': 'Battery & Storage', 'stocks': '축전지 — KR: 삼성SDI·LG에너지솔루션 / JP: 파나소닉·GS유아사'},
    {'id': 'PPIACO', 'name': 'All Commodities (Benchmark)', 'cat': 'Benchmark', 'stocks': 'PPI 전체 벤치마크'},
    {'id': 'PPIFIS', 'name': 'Final Demand (Benchmark)', 'cat': 'Benchmark', 'stocks': '최종수요 PPI 벤치마크'},
    {'id': 'PCUOMFGOMFG', 'name': 'Total Manufacturing', 'cat': 'Benchmark', 'stocks': '제조업 전체 PPI'},
    {'id': 'WPU061', 'name': 'Industrial Chemicals', 'cat': 'Chemical & Materials', 'stocks': '산업화학 — KR: 한화솔루션·SKC / US: Dow / JP: 미쓰비시케미컬'},
    {'id': 'PCU325211325211', 'name': 'Plastics Material & Resin Mfg', 'cat': 'Chemical & Materials', 'stocks': '플라스틱·수지 — KR: LG화학·롯데케미칼 / US: Dow·LyondellBasell'},
    {'id': 'PCU325212325212', 'name': 'Synthetic Rubber Mfg', 'cat': 'Chemical & Materials', 'stocks': '합성고무(타이어 원료) — KR: 금호석유화학 / JP: JSR·Zeon'},
    {'id': 'PCU326199326199A', 'name': 'Reinforced & Fiberglass Plastics', 'cat': 'Chemical & Materials', 'stocks': '강화플라스틱·유리섬유(LNG보냉재) — KR: 한국카본·동성화인텍 / US: Owens Corning'},
    {'id': 'PCU325325', 'name': 'Chemical Manufacturing', 'cat': 'Chemical & Materials', 'stocks': '화학 — KR: LG화학·한화솔루션 / US: Dow / JP: 신에츠화학'},
    {'id': 'PCU32733273', 'name': 'Cement & Concrete Product Mfg', 'cat': 'Construction & Infrastructure', 'stocks': '시멘트 — KR: 쌍용C&E·한일시멘트 / US: Vulcan·Martin Marietta'},
    {'id': 'WPUSI012011', 'name': 'Construction Materials', 'cat': 'Construction & Infrastructure', 'stocks': '건설자재 (건설 관련주)'},
    {'id': 'PCU541330541330', 'name': 'Engineering Services', 'cat': 'Construction & Infrastructure', 'stocks': '엔지니어링·설계 — KR: 삼성E&A·도화엔지니어링 / US: Jacobs·AECOM'},
    {'id': 'PCU3272132721', 'name': 'Glass & Glass Product Mfg', 'cat': 'Construction & Infrastructure', 'stocks': '유리 (KCC, 한글라스)'},
    {'id': 'PCU3353133531', 'name': 'Electrical Equipment Mfg', 'cat': 'Electrical & Power Infrastructure', 'stocks': '전기장비 (LS ELECTRIC, 효성중공업)'},
    {'id': 'WPU1175', 'name': 'Switchgear & Industrial Controls', 'cat': 'Electrical & Power Infrastructure', 'stocks': '스위치기어/산업제어장치'},
    {'id': 'PCU335311335311', 'name': 'Transformer Manufacturing', 'cat': 'Electrical & Power Infrastructure', 'stocks': '변압기 — KR: HD현대일렉트릭·LS ELECTRIC·효성중공업 / US: Eaton / JP: 히타치'},
    {'id': 'PCU335311335311P', 'name': 'Transformer Mfg - Primary Products', 'cat': 'Electrical & Power Infrastructure', 'stocks': '변압기 1차제품'},
    {'id': 'PCU335313335313', 'name': 'Switchgear & Switchboard Mfg', 'cat': 'Electrical & Power Infrastructure', 'stocks': '배전반·개폐기 — KR: LS ELECTRIC·효성중공업 / US: Eaton·Schneider'},
    {'id': 'WPU117409', 'name': 'Power & Distribution Transformers', 'cat': 'Electrical & Power Infrastructure', 'stocks': '전력변압기 (HD현대일렉트릭)'},
    {'id': 'PCU2211222112', 'name': 'Electric Power Transmission & Distribution', 'cat': 'Energy & Turbines', 'stocks': '전력 송배전 (한전, LS ELECTRIC)'},
    {'id': 'PCU333132333132', 'name': 'Oil & Gas Field Machinery Mfg', 'cat': 'Energy & Turbines', 'stocks': '유전장비 (에너지 관련주)'},
    {'id': 'PCU333611333611', 'name': 'Turbine & Generator Set Mfg', 'cat': 'Energy & Turbines', 'stocks': '터빈·발전기 — KR: 두산에너빌리티·효성중공업 / US: GE Vernova / JP: 미쓰비시중공업'},
    {'id': 'PCU333131333131', 'name': 'Mining Machinery & Equipment Mfg', 'cat': 'Heavy Machinery', 'stocks': '광산장비 — KR: 두산밥캣·HD현대인프라코어 / US: CAT / SE: Epiroc'},
    {'id': 'WPU112', 'name': 'Construction Machinery', 'cat': 'Heavy Machinery', 'stocks': '건설기계 — KR: 두산밥캣·HD현대건설기계 / US: CAT·Deere / JP: 코마츠'},
    {'id': 'PCU3339233339233', 'name': 'Overhead Cranes & Monorail Systems', 'cat': 'Heavy Machinery', 'stocks': '크레인·항만장비 — KR: 서호전기·두산에너빌리티 / FI: Konecranes'},
    {'id': 'PCU33323332', 'name': 'Industrial Machinery Mfg', 'cat': 'Heavy Machinery', 'stocks': '산업기계·자동화 상위 — KR: 에스에프에이·현대무벡스 / JP: Daifuku'},
    {'id': 'WPU1017', 'name': 'Steel Mill Products', 'cat': 'Metals & Materials', 'stocks': '철강제품 — KR: POSCO / US: Nucor·Steel Dynamics'},
    {'id': 'WPU1012', 'name': 'Iron & Steel Scrap', 'cat': 'Metals & Materials', 'stocks': '철스크랩(전기로 원가) — KR: 현대제철·대한제강·한국철강 / US: Nucor·CMC'},
    {'id': 'WPU101', 'name': 'Iron & Steel', 'cat': 'Metals & Materials', 'stocks': '철강 — KR: POSCO·현대제철 / US: Nucor / JP: 일본제철'},
    {'id': 'WPUSI019011', 'name': 'Copper & Copper Products', 'cat': 'Metals & Materials', 'stocks': '구리 — KR: LS·풍산 / US: Freeport / JP: 스미토모금속광산'},
    {'id': 'WPU102501', 'name': 'Aluminum Mill Shapes', 'cat': 'Metals & Materials', 'stocks': '알루미늄 — US: Alcoa / KR: 조일알미늄 / 노르스크히드로'},
    {'id': 'WPU102406', 'name': 'Secondary Precious Metals', 'cat': 'Metals & Materials', 'stocks': '귀금속 제련·리사이클 — KR: 고려아연·LS(LS MnM) / US: Sims'},
    {'id': 'WPU10260314', 'name': 'Copper Wire & Cable', 'cat': 'Metals & Materials', 'stocks': '전선 — KR: LS전선(LS)·대한전선 / IT: Prysmian'},
    {'id': 'PCU33443344', 'name': 'Semiconductor & Electronic Component Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '반도체·전자부품 — KR: 삼성전자·SK하이닉스 / TW: TSMC / JP: 무라타·교세라'},
    {'id': 'WPU1178', 'name': 'Electronic Components & Accessories', 'cat': 'Semiconductor & Electronics', 'stocks': '수동·전자부품 — KR: 삼성전기·LG이노텍 / JP: 무라타·TDK'},
    {'id': 'PCU334334', 'name': 'Computer & Electronic Product Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '컴퓨터·전자 — KR: 삼성전자·LG전자 / US: Apple·Dell / TW: 폭스콘'},
    {'id': 'PCU5182105182105', 'name': 'Data Center Hosting Services', 'cat': 'Semiconductor & Electronics', 'stocks': '데이터센터 호스팅 판가(AI 인프라) — US: Equinix·Digital Realty / KR: 삼성SDS·KT클라우드'},
    {'id': 'WPU3721', 'name': 'Wireless Telecom Services', 'cat': 'Telecom & Services', 'stocks': '무선통신 요금 — US: Verizon·T-Mobile / KR: SKT·KT·LG유플러스(요금 사이클 참고)'},
    {'id': 'PCU541810541810', 'name': 'Advertising Agencies', 'cat': 'Telecom & Services', 'stocks': '광고 — KR: 제일기획·이노션 / US: Omnicom / JP: 덴츠'},
    {'id': 'PCU523110523110201', 'name': 'Securities Dealer Transactions (Equity)', 'cat': 'Telecom & Services', 'stocks': '증권 딜러거래 판가 — KR: 미래에셋증권·키움증권 / US: Goldman·Morgan Stanley'},
    {'id': 'PCU334413334413', 'name': 'Semiconductor & Related Device Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '반도체소자 — KR: 삼성전자·SK하이닉스 / US: Micron·TI / TW: TSMC'},
    {'id': 'PCU336611336611', 'name': 'Ship & Boat Building', 'cat': 'Shipbuilding & Marine', 'stocks': '조선 — KR: HD한국조선해양·한화오션·삼성중공업 / JP: 미쓰비시중공업 / US: Huntington Ingalls'},
    {'id': 'PCU483111483111', 'name': 'Deep Sea Freight Transportation', 'cat': 'Shipbuilding & Marine', 'stocks': '해상운임 — KR: HMM·팬오션 / JP: NYK·MOL / US: Matson'},
    {'id': 'PCU336510336510', 'name': 'Railroad Rolling Stock Mfg', 'cat': 'Heavy Machinery', 'stocks': '철도차량 — KR: 현대로템 / US: Wabtec / JP: 가와사키중공업'},
    {'id': 'PCU333517333517', 'name': 'Machine Tool Manufacturing', 'cat': 'Heavy Machinery', 'stocks': '공작기계 — JP: 화낙·DMG모리 / TW: HIWIN / KR: 화천기공'},
    {'id': 'PCU333242333242', 'name': 'Semiconductor Machinery Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '반도체장비 — US: AMAT·Lam / JP: 도쿄일렉트론 / KR: 원익IPS·주성엔지니어링 / NL: ASML'},
    {'id': 'PCU325412325412', 'name': 'Pharmaceutical Preparation Mfg', 'cat': 'Healthcare', 'stocks': '의약품 — US: Pfizer·Merck / KR: 삼성바이오로직스·셀트리온 / JP: 다케다'},
    {'id': 'PCU622110622110', 'name': 'General Medical & Surgical Hospitals', 'cat': 'Healthcare', 'stocks': '병원 서비스 인플레(미국) — US: HCA·Tenet / KR 직접매핑 없음(의료비 사이클 참고)'},
    {'id': 'PCU339112339112', 'name': 'Surgical & Medical Instrument Mfg', 'cat': 'Healthcare', 'stocks': '의료기기 — US: Medtronic·Stryker / KR: 오스템임플란트 / JP: 올림푸스'},
    {'id': 'WPU0561', 'name': 'Crude Petroleum', 'cat': 'Energy & Turbines', 'stocks': '원유 — US: ExxonMobil·Chevron / KR: S-Oil / JP: INPEX'},
    {'id': 'WPU057203', 'name': 'Jet Fuel', 'cat': 'Energy & Turbines', 'stocks': '항공유(정유 크랙) — KR: S-Oil·SK이노베이션 / 비용측: 대한항공 / US: Valero'},
    {'id': 'WPU057303', 'name': 'No.2 Diesel Fuel', 'cat': 'Energy & Turbines', 'stocks': '경유(정유 크랙) — KR: S-Oil·GS / US: Valero·Phillips 66'},
    {'id': 'WPU0531', 'name': 'Natural Gas', 'cat': 'Energy & Turbines', 'stocks': '천연가스 — US: EQT / KR: 한국가스공사 / JP: INPEX'},
    {'id': 'PCU22121022121012', 'name': 'Natural Gas Distribution (Transport)', 'cat': 'Energy & Turbines', 'stocks': '가스 수송·배관 — KR: 한국가스공사 / US: Williams·Atmos'},
    {'id': 'WPU0543', 'name': 'Industrial Electric Power', 'cat': 'Energy & Turbines', 'stocks': '산업용 전력요금(데이터센터·제조 코스트) — KR: 한국전력 / US: IPP(Vistra·Constellation)'},
    {'id': 'PCU326211326211', 'name': 'Tire Manufacturing', 'cat': 'Auto & Transport', 'stocks': '타이어 — KR: 한국타이어 / JP: 브리지스톤 / US: Goodyear'},
    {'id': 'PCU336110336110', 'name': 'Automobile & Light Truck Mfg', 'cat': 'Auto & Transport', 'stocks': '자동차 — KR: 현대차·기아 / JP: 토요타·혼다 / US: GM·Ford'},
    {'id': 'PCU484121484121', 'name': 'General Freight Trucking (Long-Distance)', 'cat': 'Auto & Transport', 'stocks': '트럭운송(미 화물경기 선행) — US: Old Dominion·JB Hunt / KR: CJ대한통운'},
    {'id': 'PCU481111481111', 'name': 'Scheduled Passenger Air Transport', 'cat': 'Auto & Transport', 'stocks': '항공운송 — KR: 대한항공 / US: Delta·United / JP: ANA·JAL'},
    {'id': 'PCU481112481112', 'name': 'Scheduled Freight Air Transport', 'cat': 'Auto & Transport', 'stocks': '항공화물 — KR: 대한항공(카고)·아시아나 / US: FedEx·UPS·Atlas Air'},
    {'id': 'PCU482111482111', 'name': 'Line-Haul Railroads', 'cat': 'Auto & Transport', 'stocks': '철도운송(미 화물경기) — US: Union Pacific·CSX / 장비: Wabtec·현대로템'},
    {'id': 'WPU0652', 'name': 'Fertilizer Materials', 'cat': 'Chemical & Materials', 'stocks': '비료 — US: Mosaic·Nutrien / KR: 남해화학·조비'},
    {'id': 'WPU022', 'name': 'Processed Foods & Feeds (Meats)', 'cat': 'Food & Agriculture', 'stocks': '육류·식품 — US: Tyson / KR: 하림·CJ제일제당 / JP: 니혼햄'},
    {'id': 'PCU336412336412', 'name': 'Aircraft Engine & Engine Parts Mfg', 'cat': 'Aerospace & Defense', 'stocks': '항공엔진 — KR: 한화에어로스페이스 / US: GE Aerospace·RTX / JP: IHI'},
    {'id': 'PCU334412334412', 'name': 'Bare Printed Circuit Board Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': 'PCB — KR: 삼성전기·이수페타시스·대덕전자 / TW: Unimicron / JP: 이비덴'},
    {'id': 'PCU334418334418', 'name': 'Printed Circuit Assembly Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '기판조립(EMS) — US: Jabil·Celestica / TW: 폭스콘 / KR: 켐트로닉스'},
    {'id': 'PCU334220334220', 'name': 'Wireless Communications Equipment Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '통신장비 — KR: 삼성전자(네트워크)·에이스테크 / US: Cisco / SE: 에릭슨'},
    {'id': 'PCU334513334513', 'name': 'Industrial Process Instruments Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '산업계측 — US: Emerson·Honeywell / JP: 요코가와·키엔스'},
    {'id': 'PCU325414325414', 'name': 'Biological Product (exc. Diagnostic) Mfg', 'cat': 'Healthcare', 'stocks': '바이오의약품 — KR: 삼성바이오로직스·셀트리온 / US: Amgen·Regeneron'},
    {'id': 'PCU325413325413', 'name': 'In-Vitro Diagnostic Substance Mfg', 'cat': 'Healthcare', 'stocks': '체외진단 — KR: 에스디바이오센서·씨젠 / US: Abbott·Danaher'},
    {'id': 'PCU339114339114', 'name': 'Dental Equipment & Supplies Mfg', 'cat': 'Healthcare', 'stocks': '치과기자재 — KR: 오스템임플란트·덴티움 / US: Envista / CH: Straumann'},
    {'id': 'PCU325620325620', 'name': 'Toilet Preparation (Cosmetics) Mfg', 'cat': 'Consumer & Beauty', 'stocks': '화장품 — KR: 아모레퍼시픽·LG생활건강·코스맥스 / US: Estée Lauder / JP: 시세이도'},
    {'id': 'PCU3352233522', 'name': 'Major Household Appliance Mfg', 'cat': 'Consumer & Beauty', 'stocks': '가전 — KR: LG전자·삼성전자(DA) / US: Whirlpool'},
    {'id': 'PCU325611325611', 'name': 'Soap & Other Detergent Mfg', 'cat': 'Consumer & Beauty', 'stocks': '세제·생활용품 — KR: LG생활건강 / US: P&G·Colgate'},
    {'id': 'PCU312111312111', 'name': 'Soft Drink Manufacturing', 'cat': 'Consumer & Beauty', 'stocks': '음료 — KR: 롯데칠성·하이트진로 / US: Coca-Cola·PepsiCo'},
    {'id': 'PCU333415333415', 'name': 'AC, Heating & Commercial Refrigeration (HVAC)', 'cat': 'Machinery Components', 'stocks': 'HVAC — KR: LG전자·삼성전자 / US: Carrier·Trane / JP: 다이킨'},
    {'id': 'PCU333921333921', 'name': 'Elevator & Moving Stairway Mfg', 'cat': 'Machinery Components', 'stocks': '승강기 — KR: 현대엘리베이터 / US: Otis / FI: KONE'},
    {'id': 'PCU332991332991', 'name': 'Ball & Roller Bearing Mfg', 'cat': 'Machinery Components', 'stocks': '베어링 — JP: NSK·NTN / SE: SKF / KR: 베어링아트(현대위아)'},
    {'id': 'PCU333912333912', 'name': 'Air & Gas Compressor Mfg', 'cat': 'Machinery Components', 'stocks': '컴프레서 — US: Ingersoll Rand / KR: 한신기계 / SE: Atlas Copco'},
    {'id': 'PCU325120325120', 'name': 'Industrial Gas Manufacturing', 'cat': 'Machinery Components', 'stocks': '산업가스 — US: Air Products·Linde / KR: 원익머트리얼즈(특수가스)'},
    {'id': 'PCU324110324110', 'name': 'Petroleum Refineries', 'cat': 'Energy & Turbines', 'stocks': '정유 — KR: S-Oil·SK이노베이션·GS / US: Valero·Marathon'},
    {'id': 'PCU322211322211', 'name': 'Corrugated & Solid Fiber Box Mfg', 'cat': 'Packaging & Paper', 'stocks': '골판지·포장 — KR: 태림포장·아세아제지 / US: International Paper'},
    {'id': 'WPU0911', 'name': 'Wood Pulp', 'cat': 'Packaging & Paper', 'stocks': '펄프 — KR: 무림P&P / US: International Paper / BR: Suzano'},
    {'id': 'WPU081', 'name': 'Lumber', 'cat': 'Construction & Infrastructure', 'stocks': '목재 — US: Weyerhaeuser / KR: 한솔홈데코·동화기업'},
    {'id': 'PCU325320325320', 'name': 'Pesticide & Other Ag Chemical Mfg', 'cat': 'Chemical & Materials', 'stocks': '농약·작물보호 — KR: 팜한농(LG화학)·경농 / US: Corteva·FMC'},
    {'id': 'PCU325510325510', 'name': 'Paint & Coating Manufacturing', 'cat': 'Chemical & Materials', 'stocks': '페인트 — KR: KCC·노루페인트·삼화페인트 / US: Sherwin-Williams·PPG'},
    {'id': 'PCU322121322121', 'name': 'Paper Mills', 'cat': 'Packaging & Paper', 'stocks': '제지 — KR: 한솔제지·무림페이퍼 / US: International Paper'},
    {'id': 'PCU334511334511', 'name': 'Search, Detection & Navigation Instruments', 'cat': 'Aerospace & Defense', 'stocks': '방산전자·항법 — KR: LIG넥스원·한화시스템 / US: L3Harris·RTX / IL: Elbit'},
    {'id': 'PCU333111333111P', 'name': 'Farm Machinery & Equipment (Primary)', 'cat': 'Heavy Machinery', 'stocks': '농기계 — KR: 대동·TYM / US: Deere·AGCO / JP: 구보다'},
    {'id': 'PCU325411325411', 'name': 'Medicinal & Botanical Mfg (API)', 'cat': 'Healthcare', 'stocks': '원료의약품(API) — KR: 에스티팜·경보제약 / US: Catalent / JP: 후지필름(CDMO)'},
    {'id': 'PCU493110493110', 'name': 'General Warehousing & Storage', 'cat': 'Auto & Transport', 'stocks': '창고·물류 — KR: CJ대한통운·한진 / US: Prologis·GXO / JP: 니혼츠운'},
    # ── 4차 확장 10종(리서치 에이전트 발굴, 2026-07-24 '다 업데이트지속되는거면 모두 적용') ──
    {'id': 'PCU3344133344131', 'name': 'Semiconductor IC Packaging (OSAT)', 'cat': 'Semiconductor & Electronics', 'stocks': 'OSAT·반도체 후공정 — KR: 하나마이크론·SFA반도체 / US: Amkor / JP: 新光電気工業 / TW: ASE·矽格'},
    {'id': 'PCU313313', 'name': 'Textile Mills', 'cat': 'Textile & Apparel', 'stocks': '섬유 — KR: 효성첨단소재·코오롱인더스트리 / US: Unifi / JP: 東レ / TW: 儒鴻·聚陽'},
    {'id': 'PCU21222122', 'name': 'Metal Ore Mining', 'cat': 'Mining & Resources', 'stocks': '금속광업(배터리·철강 원료) — KR: 고려아연·풍산 / US: Freeport-McMoRan·Newmont / JP: 三菱マテリアル / TW: 中鋼'},
    {'id': 'PCU21212121', 'name': 'Coal Mining', 'cat': 'Mining & Resources', 'stocks': '석탄광업 — KR: 한국전력 / US: Peabody Energy·Arch Resources / JP: 電源開発(J-POWER)'},
    {'id': 'PCU339920339920', 'name': 'Sporting & Athletic Goods Mfg', 'cat': 'Consumer & Beauty', 'stocks': '스포츠용품 — KR: 볼빅·화승엔터프라이즈 / US: Callaway/Topgolf·Nike / JP: 스미토모고무·미즈노 / TW: 巨大機械(Giant)'},
    {'id': 'PCU312230312230', 'name': 'Tobacco Manufacturing', 'cat': 'Tobacco & Beverage', 'stocks': '담배 — KR: KT&G / US: Philip Morris·Altria / JP: Japan Tobacco'},
    {'id': 'PCU311615311615', 'name': 'Poultry Processing', 'cat': 'Food & Agriculture', 'stocks': '육계가공 — KR: 하림·마니커 / US: Tyson Foods·Pilgrim\'s Pride / JP: 日本ハム / TW: 大成長城'},
    {'id': 'PCU311511311511', 'name': 'Fluid Milk Manufacturing', 'cat': 'Food & Agriculture', 'stocks': '유제품 — KR: 매일유업·남양유업 / JP: 明治ホールディングス / TW: 統一企業'},
    {'id': 'PCU312140312140P', 'name': 'Distilleries - Primary Products', 'cat': 'Tobacco & Beverage', 'stocks': '증류주 — KR: 하이트진로 / US: Brown-Forman·Constellation Brands / JP: 산토리(음료부문 proxy) / TW: 台湾烟酒'},
    {'id': 'PCU3372133721', 'name': 'Office Furniture Mfg', 'cat': 'Furniture & Home', 'stocks': '사무가구 — KR: 현대리바트 / US: MillerKnoll·Steelcase / JP: 오카무라'},
    # ── 5차 확장(사용자 2026-12-06 "CPI 랑 PPI 랑 같이 비교 … 한쪽에만 있는 것도") — 2026-12-06 fredgraph 실측
    # (존재 · 최신 2026-10). 소매 마진 PPI 는 **판가가 아니라 소매 마진**(판매가 − 매입가)을 잰다(BLS 정의) — 유통주 직접 신호.
    {'id': 'PCU334111334111', 'name': 'Electronic Computer Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': 'PC·서버 제조 판가 — US: Dell·HP·Super Micro / CN: Lenovo / TW: Quanta·Wistron'},
    {'id': 'PCU334310334310', 'name': 'Audio & Video Equipment Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': 'TV·오디오 제조 판가 — KR: 삼성전자(VD)·LG전자(HE) / JP: ソニー / US: Sonos'},
    {'id': 'PCU334112334112', 'name': 'Computer Storage Device Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '스토리지(HDD·SSD) — US: Seagate·Western Digital·Pure Storage / KR: 삼성전자·SK하이닉스(SSD)'},
    {'id': 'PCU334118334118', 'name': 'Computer Terminal & Peripheral Equipment Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '주변기기(프린터·입력장치) — US: HP / CH: Logitech / JP: 캐논·세이코엡슨'},
    {'id': 'PCU334210334210', 'name': 'Telephone Apparatus Mfg', 'cat': 'Semiconductor & Electronics', 'stocks': '유선 통신기기(교환·라우터) — US: Cisco·Arista / KR: 다산네트웍스·유비쿼스'},
    {'id': 'PCU335210335210', 'name': 'Small Electrical Appliance Mfg', 'cat': 'Consumer & Beauty', 'stocks': '소형가전 — KR: 쿠쿠홈시스·SK매직 / US: SharkNinja·Helen of Troy / NL: Philips'},
    {'id': 'PCU311111311111', 'name': 'Dog & Cat Food Mfg', 'cat': 'Food & Agriculture', 'stocks': '펫푸드 제조 — US: Freshpet·General Mills(Blue Buffalo)·Colgate(Hill\'s) / CH: Nestlé Purina'},
    {'id': 'PCU311920311920', 'name': 'Coffee & Tea Mfg', 'cat': 'Food & Agriculture', 'stocks': '커피·차 가공 — US: J.M. Smucker·Keurig Dr Pepper / CH: Nestlé / KR: 동서'},
    {'id': 'PCU311812311812', 'name': 'Commercial Bakeries', 'cat': 'Food & Agriculture', 'stocks': '제빵 — US: Flowers Foods / MX: Grupo Bimbo / KR: SPC삼립'},
    {'id': 'PCU311919311919', 'name': 'Other Snack Food Mfg', 'cat': 'Food & Agriculture', 'stocks': '스낵 — US: PepsiCo(Frito-Lay)·Utz / KR: 오리온·농심·크라운해태 / JP: 카루비'},
    {'id': 'PCU311230311230', 'name': 'Breakfast Cereal Mfg', 'cat': 'Food & Agriculture', 'stocks': '시리얼 — US: General Mills·WK Kellogg / KR: 동서(포스트)'},
    {'id': 'PCU311352311352', 'name': 'Confectionery from Purchased Chocolate', 'cat': 'Food & Agriculture', 'stocks': '초콜릿 과자 — US: Hershey·Mondelez / CH: Lindt / KR: 롯데웰푸드·오리온'},
    {'id': 'PCU311225311225', 'name': 'Fats & Oils Refining and Blending', 'cat': 'Food & Agriculture', 'stocks': '식용유 정제 — US: Bunge·ADM / KR: CJ제일제당·사조대림'},
    {'id': 'PCU312120312120', 'name': 'Breweries', 'cat': 'Tobacco & Beverage', 'stocks': '맥주 — BE: AB InBev / US: Molson Coors·Constellation / KR: 하이트진로·롯데칠성 / JP: 아사히·기린'},
    {'id': 'PCU312130312130', 'name': 'Wineries', 'cat': 'Tobacco & Beverage', 'stocks': '와인 — US: Constellation Brands·Duckhorn / FR: LVMH(Moët Hennessy)'},
    {'id': 'PCU316210316210', 'name': 'Footwear Mfg', 'cat': 'Textile & Apparel', 'stocks': '신발 제조 — KR: 화승엔터프라이즈·창신INC(비상장) / US: Nike·Skechers·Deckers / TW: 豐泰·寶成'},
    {'id': 'PCU517311517311', 'name': 'Wired Telecommunications Carriers', 'cat': 'Telecom & Services', 'stocks': '유선·브로드밴드 요금 — US: Comcast·Charter·AT&T / KR: KT·SK브로드밴드(SK텔레콤)·LG유플러스'},
    {'id': 'PCU515210515210', 'name': 'Media Streaming, Social Networks & Content Providers', 'cat': 'Telecom & Services', 'stocks': '스트리밍·미디어 판가 — US: Netflix·Disney·Meta(광고 제외 콘텐츠) / KR: CJ ENM·스튜디오드래곤'},
    {'id': 'PCU5241265241261', 'name': 'Private Passenger Auto Insurance (Direct P&C)', 'cat': 'Telecom & Services', 'stocks': '자동차보험료 — US: Progressive·Allstate·Travelers / KR: 삼성화재·현대해상·DB손해보험 / JP: 도쿄해상'},
    {'id': 'PCU532111532111', 'name': 'Passenger Car Rental', 'cat': 'Auto & Transport', 'stocks': '렌터카 요금 — US: Hertz·Avis Budget / KR: 롯데렌탈·SK렌터카'},
    {'id': 'PCU721110721110', 'name': 'Hotels & Motels (exc. Casino Hotels)', 'cat': 'Leisure & Hospitality', 'stocks': '호텔 객실 판가 — US: Marriott·Hilton·Hyatt / KR: 호텔신라·롯데관광개발 / JP: 세이부HD'},
    {'id': 'PCU713940713940', 'name': 'Fitness & Recreational Sports Centers', 'cat': 'Leisure & Hospitality', 'stocks': '헬스·레저센터 요금 — US: Planet Fitness·Life Time / JP: 코나미(스포츠클럽)'},
    {'id': 'PCU441110441110', 'name': 'New Car Dealers (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '신차 딜러 마진 — US: AutoNation·Lithia·Penske / 완성차 재고·인센티브 사이클 참고(현대차·기아)'},
    {'id': 'PCU445110445110', 'name': 'Supermarkets & Grocery Stores (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '식료품 소매 마진 — US: Kroger·Albertsons·Walmart / KR: 이마트·롯데쇼핑(마트) / JP: 이온·세븐앤아이'},
    {'id': 'PCU446110446110', 'name': 'Pharmacies & Drug Retailers (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '약국 소매 마진 — US: CVS·Walgreens / JP: 웰시아·마츠키요코코카라'},
    {'id': 'PCU449210449210', 'name': 'Electronics & Appliance Retailers (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '가전 소매 마진 — US: Best Buy / KR: 롯데하이마트 / JP: 야마다·빅카메라'},
    {'id': 'PCU455110455110', 'name': 'Department Stores (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '백화점 마진 — US: Macy\'s·Nordstrom·Dillard\'s / KR: 현대백화점·신세계·롯데쇼핑 / JP: 미쓰코시이세탄'},
    {'id': 'PCU458110458110', 'name': 'Clothing & Accessories Retailers (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '의류 소매 마진 — US: TJX·Ross·Gap / JP: 패스트리테일링(유니클로) / KR: 신세계인터내셔날'},
    {'id': 'PCU457457', 'name': 'Gasoline Stations & Fuel Dealers (소매 마진)', 'cat': 'Retail Trade Margins', 'stocks': '주유소 마진 — US: Murphy USA·Casey\'s / KR: SK네트웍스·GS리테일(주유) / JP: ENEOS'},
]

# CPI 투자신호(cpi.html, 사용자 2026-07-24 'PPI 처럼 CPI 도') — 소비자물가
# 세부항목별. PPI 와 달리 '관련주' 방향이 항목마다 다름(예: 의료서비스 CPI
# 상승↔의료주 매출 증가, 유가 CPI 상승↔항공 원가부담) — stocks 필드에 방향
# 함께 명시(양면적인 항목은 stocks 텍스트에 '양면' 표기). 리서치 에이전트가
# WebSearch(fred.stlouisfed.org 직접 접근은 샌드박스서 프록시 차단) 2+소스
# 교차검증. 분기 시리즈(실질임금)는 월간 파이프라인과 주기 안 맞아 이번엔
# 제외(에이전트 권고 — 별도 콜아웃 카드로 추후 검토).
CPI_SERIES = [
    # ── Benchmark(헤드라인/근원 인플레 게이지 — 개별종목 매핑 없음) ──
    {'id': 'CPIAUCSL', 'name': 'CPI-U All Items (Headline)', 'cat': 'Benchmark', 'stocks': '헤드라인 CPI 벤치마크 — 서프라이즈가 Fed 금리경로·전자산 밸류에이션에 즉각 영향'},
    {'id': 'CPILFESL', 'name': 'CPI-U ex Food & Energy (Core)', 'cat': 'Benchmark', 'stocks': '근원 CPI 벤치마크 — Fed 정책 판단의 핵심 참고지표'},
    {'id': 'STICKCPIM157SFRBATL', 'name': 'Sticky Price CPI (Atlanta Fed)', 'cat': 'Benchmark', 'stocks': '가격경직 품목 기반 — 인플레 기대(persistence) 게이지, 성장주·장기채 민감도 참고'},
    {'id': 'FLEXCPIM157SFRBATL', 'name': 'Flexible Price CPI (Atlanta Fed)', 'cat': 'Benchmark', 'stocks': '가격변동 빈번 품목 기반 — 현재 경기상황 민감 선행 게이지'},
    {'id': 'MEDCPIM158SFRBCLE', 'name': 'Median CPI (Cleveland Fed)', 'cat': 'Benchmark', 'stocks': '중위값 기반 근원인플레 — Core CPI보다 추세포착력 우수하다는 클리블랜드 연은 연구'},
    {'id': 'TRMMEANCPIM158SFRBCLE', 'name': '16% Trimmed-Mean CPI (Cleveland Fed)', 'cat': 'Benchmark', 'stocks': '상하위 8%씩 절사 후 평균(Trimmed-Mean PCE 는 Dallas Fed 이나 이건 Cleveland Fed CPI판)'},
    # ── Food(소비자 식품가 — 전가력 보유 브랜드 긍정, 무전가력 유통·외식은 마진압박 양면) ──
    {'id': 'CPIUFDSL', 'name': 'CPI: Food', 'cat': 'Food & Agriculture', 'stocks': '식품 소비자가(양면) — 전가력 보유 가공식품사 긍정: KR: CJ제일제당·오뚜기 / US: General Mills·Kraft Heinz'},
    {'id': 'CUSR0000SAF11', 'name': 'CPI: Food at Home', 'cat': 'Food & Agriculture', 'stocks': '집밥 식료품가(양면) — 식품브랜드 긍정 vs 마트유통 마진압박: KR: CJ제일제당(긍정)·이마트·GS리테일(반대)'},
    {'id': 'CUSR0000SEFV', 'name': 'CPI: Food Away from Home', 'cat': 'Food & Agriculture', 'stocks': '외식 메뉴가격 전가력 — US: McDonald\'s·Darden Restaurants·Chipotle(동일점포매출 참고)'},
    {'id': 'CUSR0000SAF112', 'name': 'CPI: Meats, Poultry, Fish & Eggs', 'cat': 'Food & Agriculture', 'stocks': '축육 소비자가(양면) — KR: 하림·마니커 / US: Tyson Foods'},
    {'id': 'CUSR0000SAF111', 'name': 'CPI: Cereals & Bakery Products', 'cat': 'Food & Agriculture', 'stocks': '곡물·제빵 — KR: CJ제일제당·오뚜기 / US: General Mills·Kellanova'},
    {'id': 'CUSR0000SEFJ', 'name': 'CPI: Dairy & Related Products', 'cat': 'Food & Agriculture', 'stocks': '유제품 — KR: 매일유업·남양유업 / JP: 明治ホールディングス'},
    # ── Energy(업스트림·유틸리티 수혜, 항공·물류 등 사용자측은 반대 — 양면) ──
    {'id': 'CPIENGSL', 'name': 'CPI: Energy', 'cat': 'Energy & Utilities', 'stocks': '에너지 소비자가 종합(양면) — 정유·업스트림 긍정, 항공·물류 사용자측 비용부담은 반대'},
    {'id': 'CUSR0000SACE', 'name': 'CPI: Energy Commodities', 'cat': 'Energy & Utilities', 'stocks': '휘발유·연료유 소비자가 — KR: S-Oil·SK이노베이션(정유마진) / US: Valero·Marathon'},
    {'id': 'CUSR0000SETB01', 'name': 'CPI: Gasoline (All Types)', 'cat': 'Energy & Utilities', 'stocks': '휘발유 소매가(양면) — 정유 긍정: KR: S-Oil / US: Valero, 반대: 대한항공·CJ대한통운(비용부담)'},
    {'id': 'CUSR0000SEHF01', 'name': 'CPI: Electricity', 'cat': 'Energy & Utilities', 'stocks': '전기요금 — 유틸리티 수익성 긍정: US: NextEra·Duke Energy / KR: 한국전력(요금정산 구조 별도)'},
    {'id': 'CUSR0000SEHF02', 'name': 'CPI: Utility (Piped) Gas Service', 'cat': 'Energy & Utilities', 'stocks': '도시가스요금 — US: Atmos Energy·Southwest Gas / KR: 한국가스공사(요금연동 참고)'},
    {'id': 'CUSR0000SEHE', 'name': 'CPI: Fuel Oil & Other Fuels', 'cat': 'Energy & Utilities', 'stocks': '난방유 — US: Valero 등 정유사 크랙마진 참고'},
    {'id': 'CUSR0000SEHG', 'name': 'CPI: Water and Sewer and Trash Collection Services', 'cat': 'Energy & Utilities', 'stocks': '상하수도·쓰레기수거 요금 — US: American Water Works·Republic Services·Waste Management(KR·JP·TW 직접매핑 제한 — 지자체 직영 위주)'},
    # ── Shelter(임대료 상승 = 리츠·임대인 수혜, 가계 실질구매력엔 부담 — 양면) ──
    {'id': 'CUSR0000SAH1', 'name': 'CPI: Shelter', 'cat': 'Shelter & Real Estate', 'stocks': '주거비 종합(양면) — 임대 리츠 긍정: US: AvalonBay·Equity Residential, 가계 소비여력엔 반대 압박'},
    {'id': 'CUSR0000SEHA', 'name': 'CPI: Rent of Primary Residence', 'cat': 'Shelter & Real Estate', 'stocks': '실제임대료 — 주거 리츠·임대인 수혜: US: AvalonBay·Equity Residential·Invitation Homes'},
    {'id': 'CUSR0000SEHC', 'name': "CPI: Owners' Equivalent Rent", 'cat': 'Shelter & Real Estate', 'stocks': '귀속임대료(주택가치 대리지표) — 직접 종목매핑 약함, 주택시장 온도 참고용'},
    {'id': 'CUSR0000SEHB', 'name': 'CPI: Lodging Away from Home', 'cat': 'Shelter & Real Estate', 'stocks': '숙박비 — 호텔 리츠·운영사 긍정: US: Marriott·Hilton·Host Hotels / KR: 호텔신라(호텔부문)'},
    # ── Healthcare(의료비 상승 = 헬스케어·보험 매출 성장 tailwind 성격 강함) ──
    {'id': 'CPIMEDSL', 'name': 'CPI: Medical Care', 'cat': 'Healthcare', 'stocks': '의료비 종합 — 헬스케어 매출 성장 긍정: US: UnitedHealth·HCA Healthcare'},
    {'id': 'CUSR0000SAM1', 'name': 'CPI: Medical Care Commodities (Drugs)', 'cat': 'Healthcare', 'stocks': '의약품 소비자가 전가력 — US: Pfizer·Merck / KR: 유한양행·종근당'},
    {'id': 'CUSR0000SAM2', 'name': 'CPI: Medical Care Services', 'cat': 'Healthcare', 'stocks': '의료서비스 요금 — US: HCA Healthcare·UnitedHealth(Optum)'},
    {'id': 'CUSR0000SEMD', 'name': 'CPI: Hospital & Related Services', 'cat': 'Healthcare', 'stocks': '병원서비스 요금 — US: HCA Healthcare·Community Health Systems(KR 직접매핑 제한)'},
    {'id': 'CUSR0000SEMC', 'name': 'CPI: Professional (Physician/Dental/Eye Care) Services', 'cat': 'Healthcare', 'stocks': '전문의료서비스 요금 — US: UnitedHealth(Optum), 개원의 단일종목 매핑 어려워 광의 대체'},
    # ── Transportation(자동차 OEM·보험·정비 긍정, 항공은 운임 vs 유가 양면 주의) ──
    {'id': 'CPITRNSL', 'name': 'CPI: Transportation', 'cat': 'Auto & Transport', 'stocks': '교통비 종합 — 자동차·보험·정비 밸류체인 참고지표'},
    {'id': 'CUSR0000SETA01', 'name': 'CPI: New Vehicles', 'cat': 'Auto & Transport', 'stocks': '신차가격 전가력 — KR: 현대차·기아 / US: GM·Ford / JP: 토요타'},
    {'id': 'CUSR0000SETA02', 'name': 'CPI: Used Cars and Trucks', 'cat': 'Auto & Transport', 'stocks': '중고차가격 — US: CarMax·Carvana·KAR Global'},
    # SETE 재검증(2026-07-24 2차 감사): BLS 원천(download.bls.gov cu.series
    # 마스터파일)에 1985M01~2026M05 데이터로 직접 명시 확인(1차보다 확신 상향)
    # — 다만 FRED 미러 페이지 자체는 여전히 검색 미노출, 브라우저 직접확인 전까지
    # 유지하되 주시.
    {'id': 'CUSR0000SETC', 'name': 'CPI: Motor Vehicle Parts and Equipment', 'cat': 'Auto & Transport', 'stocks': '자동차부품(애프터마켓) 소비자가 — US: AutoZone·O\'Reilly Automotive(부품판매, SETD 정비공임과 구분) / KR: 현대모비스·에스엘 / JP: デンソー(Denso)'},
    {'id': 'CUSR0000SETD', 'name': 'CPI: Motor Vehicle Maintenance and Repair', 'cat': 'Auto & Transport', 'stocks': '정비·부품 요금 — US: AutoZone·O\'Reilly Automotive'},
    {'id': 'CUSR0000SETG01', 'name': 'CPI: Airline Fares', 'cat': 'Auto & Transport', 'stocks': '항공운임 전가력(양면) — US: Delta·United·Southwest / KR: 대한항공(PPI Jet Fuel 원가상승과는 반대방향)'},
    # ── Apparel/Recreation/Education&Comm/Beverages/Household/Personal Care ──
    {'id': 'CPIAPPSL', 'name': 'CPI: Apparel', 'cat': 'Apparel & Retail', 'stocks': '의류가격(양면) — 전가력 보유 브랜드 긍정: KR: F&F·한섬 / US: Ralph Lauren, 저가 SPA는 반대 압박'},
    {'id': 'CUSR0000SEAE', 'name': 'CPI: Footwear', 'cat': 'Apparel & Retail', 'stocks': '신발 소비자가(양면) — 브랜드 긍정: US: Nike·Deckers / KR: F&F·화승엔터프라이즈, OEM 생산 비용측: TW: 豐泰企業(Feng Tay, Nike·Adidas 위탁생산)'},
    {'id': 'CUSR0000SEAF', 'name': "CPI: Infants' and Toddlers' Apparel", 'cat': 'Apparel & Retail', 'stocks': '유아동복 소비자가 — KR: 아가방컴퍼니(013990) / US: Carter\'s / JP: 니시마츠야체인'},
    {'id': 'CUSR0000SAA1', 'name': "CPI: Men's and Boys' Apparel", 'cat': 'Apparel & Retail', 'stocks': '남성복 소비자가 전가력 — US: Ralph Lauren·PVH(Calvin Klein) / JP: 青山商事(Aoyama Trading, 8219) / KR: LF·한섬'},
    {'id': 'CUSR0000SAA2', 'name': "CPI: Women's and Girls' Apparel", 'cat': 'Apparel & Retail', 'stocks': '여성복 소비자가 전가력 — KR: 한섬·신세계인터내셔날 / US: Gap·Victoria\'s Secret'},
    {'id': 'CPIRECSL', 'name': 'CPI: Recreation', 'cat': 'Consumer & Leisure', 'stocks': '레저·미디어 요금전가력 — US: Disney·Live Nation / KR: 하이브·CJ ENM'},
    {'id': 'CUSR0000SERA', 'name': 'CPI: Video and Audio', 'cat': 'Electronics & Communication', 'stocks': '영상·음향 기기·서비스 소비자가 — KR: 삼성전자(VD)·LG전자(HE) / JP: ソニー(Sony) / US: Netflix·Sonos'},
    {'id': 'CUSR0000SERA02', 'name': 'CPI: Cable, Satellite, and Live Streaming TV Service', 'cat': 'Consumer & Leisure', 'stocks': '케이블·위성·스트리밍 요금 전가력 — US: Netflix·Disney / KR: CJ ENM·KT스카이라이프'},
    {'id': 'CUSR0000SEEE', 'name': 'CPI: Information Technology, Hardware and Services', 'cat': 'Electronics & Communication', 'stocks': 'IT 하드웨어·서비스 소비자가 — US: Apple·Dell·HP / KR: 삼성전자·LG전자 / TW: 華碩(ASUS)·宏碁(Acer)'},
    {'id': 'CUSR0000SERE01', 'name': 'CPI: Toys', 'cat': 'Consumer & Leisure', 'stocks': '완구 소비자가(양면) — US: Hasbro·Mattel / KR: 손오공·오로라월드 / JP: バンダイナムコ'},
    {'id': 'CPIEDUSL', 'name': 'CPI: Education and Communication', 'cat': 'Consumer & Leisure', 'stocks': '교육·통신 요금 — US: T-Mobile·Verizon(PPI 무선통신 원가와 보완, 중복 아님) / KR: 메가스터디교육'},
    {'id': 'CUSR0000SEEB', 'name': 'CPI: Tuition, Other School Fees, and Childcare', 'cat': 'Consumer & Leisure', 'stocks': '교육비·보육료(CPIEDUSL 대비 통신 제외 순수 교육·보육) — US: Bright Horizons Family Solutions(BFAM) / JP: JPホールディングス(2749, 어린이집 운영) / KR: 메가스터디교육·웅진씽크빅(사교육 참고)'},
    {'id': 'CUSR0000SAF116', 'name': 'CPI: Alcoholic Beverages', 'cat': 'Consumer & Leisure', 'stocks': '주류 소비자가 전가력 — KR: 하이트진로 / US: Constellation Brands·Brown-Forman'},
    {'id': 'CUSR0000SEGA', 'name': 'CPI: Tobacco and Smoking Products', 'cat': 'Consumer & Leisure', 'stocks': '담배 소비자가 전가력 — KR: KT&G / US: Philip Morris·Altria / JP: Japan Tobacco'},
    {'id': 'CUSR0000SAH3', 'name': 'CPI: Household Furnishings and Operations', 'cat': 'Consumer & Retail', 'stocks': '가구·가전 소매가 — KR: 현대리바트·한샘 / US: Williams-Sonoma·RH / JP: 니토리'},
    {'id': 'CUSR0000SAG1', 'name': 'CPI: Personal Care', 'cat': 'Consumer & Retail', 'stocks': '뷰티·퍼스널케어 전가력 — KR: 아모레퍼시픽·LG생활건강 / US: Estée Lauder·P&G / JP: 시세이도(PPI 화장품 생산원가와 보완)'},
    {'id': 'CUSR0000SS61031', 'name': 'CPI: Pet Food and Treats', 'cat': 'Consumer & Retail', 'stocks': '펫푸드 소비자가 — US: Freshpet·Chewy·Colgate-Palmolive(Hill\'s) / KR: 대주산업(003310, 펫푸드 OEM) / JP: ユニ・チャーム(Unicharm)'},
    # ── 3차 확장(사용자 2026-12-06 "CPI 에 전자제품을 추가 … 더 추가할 수 있는 건 더") ──
    # 전부 2026-12-06 fredgraph CSV 로 실측(존재 · 최신 2026-10 관측) — 이름 추측 등재 금지(#151).
    # ⚠️ TV·스마트폰·대형가전·소프트웨어 단품(BLS SERA01·SEEE04·SEHK01·SEEE02)은 BLS 엔 있지만 **FRED 에 없다**
    # (같은 날 fredgraph 404) — 넣으려면 BLS API 직접 연동이 필요하다. 아래 SERAC(영상·음향 기기)가 TV 를 품은 최소 단위.
    # 'CUUR' 접두는 계절조정 없는(NSA) 시리즈 — FRED 에 계절조정판이 없어 NSA 로 싣고 이름에 밝힌다(MoM 은 계절성 섞임).
    {'id': 'CUSR0000SERAC', 'name': 'CPI: Video and Audio Products (TV·오디오 기기)', 'cat': 'Electronics & Communication', 'stocks': 'TV·오디오 기기 소비자가(서비스 제외) — KR: 삼성전자(VD)·LG전자(HE) / JP: ソニー / US: Best Buy(소매)'},
    {'id': 'CUSR0000SEEE01', 'name': 'CPI: Personal Computers and Peripheral Equipment', 'cat': 'Electronics & Communication', 'stocks': 'PC·주변기기 소비자가 — US: Apple·Dell·HP / CN: Lenovo / KR: 삼성전자 / TW: ASUS·Acer'},
    {'id': 'CUSR0000SAE2', 'name': 'CPI: Communication', 'cat': 'Electronics & Communication', 'stocks': '통신(전화·인터넷·IT기기) 소비자가 — US: Verizon·T-Mobile·AT&T / KR: SK텔레콤·KT·LG유플러스'},
    {'id': 'CUSR0000SAE21', 'name': 'CPI: Information and Information Processing', 'cat': 'Electronics & Communication', 'stocks': '전화·인터넷 서비스+IT 기기 — US: Comcast·Charter·Verizon / KR: KT·SK브로드밴드(SK텔레콤)'},
    {'id': 'CUUR0000SEED', 'name': 'CPI: Telephone Services (NSA)', 'cat': 'Electronics & Communication', 'stocks': '무선·유선 전화요금 — US: T-Mobile·Verizon·AT&T / KR: SK텔레콤·KT·LG유플러스(요금 사이클 참고)'},
    {'id': 'CUSR0000SACL1E', 'name': 'CPI: Core Goods (Commodities less Food & Energy)', 'cat': 'Benchmark', 'stocks': '근원 상품 물가 — 관세·공급망·환율 전가 게이지(내구재 소매·수입 제조사 마진)'},
    {'id': 'CUSR0000SASLE', 'name': 'CPI: Core Services (Services less Energy Services)', 'cat': 'Benchmark', 'stocks': '근원 서비스 물가 — 임금 연동 인플레 게이지(Fed 의 끈적한 물가)'},
    {'id': 'CUSR0000SASL2RS', 'name': 'CPI: Services less Rent of Shelter (Supercore 근사)', 'cat': 'Benchmark', 'stocks': '주거 제외 서비스 물가(슈퍼코어 근사 — 에너지서비스 포함) — 임금·서비스 업종 가격결정력'},
    {'id': 'CUSR0000SAD', 'name': 'CPI: Durables', 'cat': 'Benchmark', 'stocks': '내구재 소비자가 — 자동차·가전·가구(관세·재고 사이클 게이지)'},
    {'id': 'CUSR0000SAF113', 'name': 'CPI: Fruits and Vegetables', 'cat': 'Food & Agriculture', 'stocks': '신선 청과 소비자가 — US: Fresh Del Monte·Calavo / KR: 이마트(신선식품 비중)'},
    {'id': 'CUSR0000SAF114', 'name': 'CPI: Nonalcoholic Beverages', 'cat': 'Food & Agriculture', 'stocks': '음료 소비자가 — KR: 롯데칠성·LG생활건강(음료) / US: Coca-Cola·PepsiCo·Keurig Dr Pepper'},
    {'id': 'CUSR0000SEFP01', 'name': 'CPI: Coffee', 'cat': 'Food & Agriculture', 'stocks': '가정용 커피 소비자가 — US: J.M. Smucker·Keurig Dr Pepper / CH: Nestlé / KR: 동서'},
    {'id': 'CUSR0000SEFR', 'name': 'CPI: Sugar and Sweets', 'cat': 'Food & Agriculture', 'stocks': '설탕·과자 소비자가 — US: Hershey·Mondelez / KR: 롯데웰푸드·오리온·크라운해태'},
    {'id': 'CUSR0000SEFS', 'name': 'CPI: Fats and Oils', 'cat': 'Food & Agriculture', 'stocks': '식용유지 소비자가 — US: Bunge·ADM / KR: CJ제일제당·사조대림·롯데웰푸드'},
    {'id': 'CUSR0000SEFW', 'name': 'CPI: Alcoholic Beverages at Home', 'cat': 'Consumer & Leisure', 'stocks': '가정용 주류 소비자가 — KR: 하이트진로·롯데칠성 / US: Constellation·Molson Coors / BE: AB InBev'},
    {'id': 'CUSR0000SEFX', 'name': 'CPI: Alcoholic Beverages away from Home', 'cat': 'Consumer & Leisure', 'stocks': '외식 주류(바·식당) 가격 — 외식·주점 업황 / US: Darden·Texas Roadhouse'},
    {'id': 'CUSR0000SS62031', 'name': 'CPI: Admission to Movies, Theaters, and Concerts', 'cat': 'Consumer & Leisure', 'stocks': '공연·영화 입장료 — US: Live Nation·AMC·Cinemark / KR: 하이브·JYP·CJ CGV'},
    {'id': 'CUSR0000SERF01', 'name': 'CPI: Club Membership & Participant Sports Fees (Gym)', 'cat': 'Consumer & Leisure', 'stocks': '헬스·스포츠클럽 요금 — US: Planet Fitness·Life Time / JP: 코나미(스포츠클럽)'},
    {'id': 'CUSR0000SERE03', 'name': 'CPI: Musical Instruments and Accessories', 'cat': 'Consumer & Leisure', 'stocks': '악기 소비자가 — JP: 야마하·롤랜드 / KR: 삼익악기'},
    {'id': 'CUSR0000SEEA', 'name': 'CPI: Educational Books and Supplies', 'cat': 'Consumer & Leisure', 'stocks': '교재·학용품 — US: Pearson·McGraw Hill / KR: 웅진씽크빅·모나미'},
    {'id': 'CUSR0000SAS4', 'name': 'CPI: Transportation Services', 'cat': 'Auto & Transport', 'stocks': '교통 서비스(자동차보험·정비·항공권·대중교통) — US: Progressive·Allstate / KR: 삼성화재·현대해상·DB손해보험'},
    {'id': 'CUUR0000SEGB', 'name': 'CPI: Personal Care Products (NSA)', 'cat': 'Consumer & Retail', 'stocks': '화장품·생활용품 소비자가 — KR: 아모레퍼시픽·LG생활건강 / US: P&G·Estée Lauder·Colgate'},
    {'id': 'CUUR0000SEGC', 'name': 'CPI: Personal Care Services (NSA)', 'cat': 'Consumer & Retail', 'stocks': '미용·이발 서비스 요금 — US: Regis·Ulta(살롱) / 임금 연동 서비스 물가 참고'},
]

# ⚠️ 제거(2026-08-20, 사용자 "2025년도 것도 있어…데이터를 못받아오는거면
# 그냥 없애줘"): `FDHBFIN`(외국인 보유 미 연방부채)은 **원천 공표가 ~170일
# 지연**이라(FRED 메타 `observation_end=2025-10-01` / `last_updated=2026-06-18`)
# 화면엔 언제나 반년~10개월 옛날 값이 떴다 — 우리 수집 문제가 아니라 원천의
# 일정이고, 그래서 고쳐도 절대 최신이 되지 않는다. '유동성 현황' 판단에 못
# 쓰는 값이 매번 유일하게 낡은 행으로 남아 혼선만 줬다. 되살리려면 이 줄을
# 참고해 `macro_cadence.CADENCE['FDHBFIN']` 과 함께 복원할 것.
LIQ_SERIES = [
    {'id': 'M2SL', 'name': 'US M2', 'category': 'M2/M3 통화량', 'unit': 'B USD', 'desc': '미국 M2 광의통화. 현금+요구불예금+저축+소액정기예금+MMF 등', 'interpret': '미국 M2는 경제 내 유동성의 총량을 측정하는 핵심 지표입니다. 미국은 2006년 M3 발표를 중단했으므로, M2가 사실상 가장 넓은 통화량 지표입니다.', 'how_to_read': 'YoY 증가율이 핵심입니다. M2 YoY > 0%이면 유동성 확장, < 0%이면 축소(역사적으로 매우 드뭄). 2020년 코로나 시기 YoY +25% 급증 후 2022-23년 사상 첫 마이너스를 기록했습니다. M2 증가 → 자산가격 상승 압력, M2 감소 → 자산가격 하락 압력.', 'kr_impact': 'US M2 확장은 글로벌 달러 유동성 증가 → 원/달러 안정 또는 원화 강세 → 외국인 자금 한국 유입 가능성 증가. KOSPI와 높은 상관관계.', 'is_rate': False},
    {'id': 'M1SL', 'name': 'US M1', 'category': 'M2/M3 통화량', 'unit': 'B USD', 'desc': '미국 M1 협의통화. 가장 유동적인 화폐(현금+당좌+기타요구불)', 'interpret': 'M1은 즉시 사용 가능한 가장 유동적인 통화량입니다. 2020년 5월 저축예금이 M1에 포함되면서 수준이 급변했습니다(정의 변경).', 'how_to_read': '정의 변경(2020.5) 이후 절대 수준보다는 이후 추세가 중요합니다. M1 감소는 즉시 사용 가능한 유동성 위축을 의미.', 'kr_impact': '미국 내 즉시 유동성 지표로, 소비·투자 즉각 반응. 한국 수출 수요와 간접 연결.', 'is_rate': False},
    {'id': 'RMFSL', 'name': '리테일 MMF 자산', 'category': 'M2/M3 통화량', 'unit': 'B USD', 'desc': '미국 개인 머니마켓펀드 자산 (H.6 월간)', 'interpret': '증시 대기자금이자 예금 대체재. 고금리기에 급팽창한 MMF 는 금리 인하 시 주식·채권으로 이동할 수 있는 드라이파우더입니다.', 'how_to_read': 'MMF 자산 감소 전환 + 금리 인하기 = 위험자산으로 자금 로테이션 신호. 지속 증가 = 현금 선호 유지.', 'kr_impact': '글로벌 대기자금의 위험자산 이동은 신흥국·KOSPI 외국인 수급에 후행 유입 경로.', 'is_rate': False},
    {'id': 'ECOS:M2', 'src': 'ecos:m2', 'name': '한국 M2 (광의통화, 평잔)', 'category': 'M2/M3 통화량', 'unit': '조원', 'desc': '한국은행 M2 평잔(원계열). 현금+요구불+수시입출식+정기예적금(2년미만)+시장형상품 등', 'interpret': '한국은행 공식 광의통화 M2 — 국내 유동성의 표준 지표입니다. (구 FRED OECD 시리즈가 2023-10 이후 중단되어 한국은행 ECOS 원천으로 대체, 2026-07-04)', 'how_to_read': 'YoY 증가율이 핵심. M2 증가 가속 → 부동산/주식 상승 압력, 둔화 → 유동성 위축. 2020-21년 급증 후 2022-23년 둔화 사이클 참조.', 'kr_impact': '한국 국내 유동성 직접 측정. M2 재확장은 KOSPI·부동산 모두에 긍정적. 한국은행 금리 인하 시 M2 확장 가속 기대.', 'is_rate': False},
    {'id': 'FEDFUNDS', 'name': 'Fed Funds Rate', 'category': '기준금리', 'unit': '%', 'desc': '미국 연방기금금리. 글로벌 유동성의 핵심 기준', 'interpret': 'Fed가 설정하는 단기 기준금리. 모든 금리의 기준점이며, 전 세계 자산가격에 가장 큰 영향을 미치는 단일 변수.', 'how_to_read': '인상 사이클: 유동성 긴축 → 위험자산 하락. 인하 사이클: 유동성 완화 → 위험자산 상승. 현재 수준뿐 아니라 방향(인상/동결/인하)과 속도가 핵심. 시장은 "다음 움직임"을 선반영.', 'kr_impact': 'Fed 인하 → 한미 금리차 축소 → 원화 강세 압력 → 외국인 순매수 증가. Fed 인상 → 반대 방향. 한국은행도 Fed 방향에 영향받음.', 'is_rate': True},
    {'id': 'ECBMRRFR', 'name': 'ECB Rate', 'category': '기준금리', 'unit': '%', 'desc': 'ECB 주요재융자금리 (Main Refinancing Operations Rate)', 'interpret': 'ECB의 기준금리. 유로존 은행이 ECB로부터 1주일간 자금을 차입하는 금리. 유로존 통화정책의 핵심.', 'how_to_read': 'ECB는 Fed와 독립적으로 움직이지만 종종 동조합니다. ECB 인하 → 유로화 약세/달러 강세 가능, 유로존 내 유동성 확장.', 'kr_impact': 'ECB 정책은 유로/원 환율과 유럽계 자금의 한국 투자에 영향. ECB-Fed 금리 격차는 글로벌 자금 흐름의 방향을 결정하는 요인.', 'is_rate': True},
    {'id': 'ECOS:BASE', 'src': 'ecos:base_rate', 'name': '한국은행 기준금리', 'category': '기준금리', 'unit': '%', 'desc': '한국은행 금융통화위원회가 결정하는 정책금리 (ECOS 722Y001 원천)', 'interpret': '한국 통화정책의 기준. (구 FRED IMF discount rate 시리즈는 값 갱신이 불안정해 한국은행 ECOS 원천으로 대체, 2026-07-04)', 'how_to_read': '인하 사이클 = 유동성 확장 → 주식·부동산 우호. 인상 사이클 = 긴축. 미국 Fed Funds 와의 격차(내외금리차)가 원/달러·외국인 수급에 직결.', 'kr_impact': '한국 시장 전체의 할인율. 기준금리 인하는 성장주·리츠·건설에 특히 우호적.', 'is_rate': True},
    {'id': 'IRSTCI01JPM156N', 'name': 'Japan Call Rate', 'category': '기준금리', 'unit': '%', 'desc': '일본 콜금리 (단기 은행간 금리, BOJ 정책금리 대용)', 'interpret': 'BOJ는 공식적으로 무담보 콜금리를 정책금리 목표로 운용. 2016년부터 마이너스 금리 정책을 시행했으나 2024년 해제.', 'how_to_read': 'BOJ의 금리 정상화 속도가 핵심. 급격한 인상 → 엔캐리 청산 → 글로벌 위험자산 급락 위험(2024년 8월 사례).', 'kr_impact': 'BOJ 금리 인상 → 엔캐리 청산 → 한국 포함 EM 자산에서 자금 이탈 가능. 엔화 강세 → 한국 수출 경쟁력 상대적 개선(일본 경쟁사 대비).', 'is_rate': True},
    {'id': 'AK:LPR1Y', 'src': 'ak:lpr1y', 'name': '중국 LPR 1년 (대출우대금리)', 'category': '기준금리', 'unit': '%', 'desc': '중국 인민은행 1년 만기 대출우대금리(LPR) — 사실상의 정책금리 (AKShare 원천)', 'interpret': '중국의 실질 기준금리. (구 FRED IMF discount rate 시리즈가 2025-06 이후 중단되어 인민은행 LPR/AKShare 로 대체, 2026-07-04)', 'how_to_read': 'LPR 인하 = 중국 경기부양 → 중국 수요 관련 섹터(화학·철강·기계) 우호. 동결 장기화 = 부양 제한.', 'kr_impact': '중국 부양은 한국 중국향 수출(화학·철강·화장품·기계)에 직접 호재. LPR 인하 사이클 진입 여부 주시.', 'is_rate': True},
    {'id': 'WALCL', 'name': 'Fed Total Assets', 'category': 'Fed 밸런스시트', 'unit': 'M USD', 'desc': 'Fed 총자산 (QE/QT 직접 측정)', 'interpret': 'Fed의 대차대조표 총자산. QE(양적완화) 시 국채/MBS 매입으로 증가, QT(양적긴축) 시 만기 상환으로 감소. 2020년 4T → 2022년 9T까지 증가 후 QT로 감소 중.', 'how_to_read': '절대 수준보다 변화 방향과 속도가 중요. QT 속도 감속(Taper)은 유동성 압박 완화 신호. QT 중단은 "사실상 완화" 시작. 재확장 시 강력한 유동성 공급.', 'kr_impact': 'Fed B/S 확장 → 달러 유동성 범람 → 한국 포함 글로벌 자산 상승. QT → 달러 유동성 흡수 → EM 자금 유출 압력.', 'is_rate': False},
    {'id': 'RRPONTSYD', 'name': 'ON RRP (Reverse Repo)', 'category': 'Fed 밸런스시트', 'unit': 'B USD', 'desc': 'Overnight Reverse Repo 잔고. MMF 등이 Fed에 예치한 금액', 'interpret': '역레포는 금융기관이 "남는 돈"을 Fed에 맡기는 창구. 잔고가 높으면 시스템에 과잉 유동성이 있다는 의미, 잔고 감소는 유동성이 시장으로 재유입되고 있다는 의미.', 'how_to_read': '2022년 2.5조 달러 정점 → 현재 거의 0으로 소진. 역레포 소진 = 시스템의 유동성 쿠션 소멸. 이후 추가 유동성 흡수(QT 등)는 시장에 직접적 충격. 핵심 모니터링 대상.', 'kr_impact': '역레포 소진 후 QT 지속 → 금융시장 스트레스 위험 증가 → 한국 포함 EM 변동성 확대 가능.', 'is_rate': False},
    {'id': 'WTREGEN', 'name': 'TGA (Treasury General Account)', 'category': 'Fed 밸런스시트', 'unit': 'M USD', 'desc': '미 재무부 일반계정 잔고 (Fed에 예치)', 'interpret': 'TGA는 미국 정부의 "당좌계좌". 정부가 국채를 발행하면 TGA 증가(시장에서 유동성 흡수), 정부가 지출하면 TGA 감소(시장에 유동성 공급).', 'how_to_read': 'Fed 순유동성 ≈ Fed 총자산 - TGA - 역레포. TGA 급증 → 시장 유동성 흡수(국채 대량발행 시기). TGA 급감 → 정부 지출 증가 → 유동성 공급. 부채한도 이슈 시 TGA 급변동.', 'kr_impact': 'TGA 감소 → 달러 유동성 공급 → 위험자산 상승 → 한국 시장에 간접적 호재.', 'is_rate': False},
    {'id': 'BOGMBASE', 'name': 'Monetary Base', 'category': 'Fed 밸런스시트', 'unit': 'B USD', 'desc': '본원통화 (Monetary Base). 화폐발행고+지급준비금', 'interpret': 'Fed가 직접 창출하는 "고출력 화폐". 시중은행의 신용창조의 기반. 본원통화 × 통화승수 ≈ M2.', 'how_to_read': '본원통화 증가는 Fed의 유동성 공급 의지를 직접 반영. 다만 통화승수(M2/MB)가 낮으면 본원통화 증가가 실물 유동성으로 전환되지 않을 수 있음.', 'kr_impact': '본원통화 확장은 궁극적으로 글로벌 달러 유동성 증가로 이어짐. 한국 포함 EM 자산에 장기적 호재.', 'is_rate': False},
    {'id': 'JPNASSETS', 'name': 'BOJ Total Assets', 'category': 'Fed 밸런스시트', 'unit': '100M JPY', 'desc': '일본은행(BOJ) 총자산', 'interpret': 'BOJ의 대차대조표. GDP 대비 세계 최대 규모(100% 이상). 주로 일본 국채(JGB)와 ETF로 구성.', 'how_to_read': 'BOJ 자산 증가 = 양적완화 지속 = 엔화 공급 확대. 자산 감소 또는 증가 둔화 = 정책 정상화 신호. YCC(수익률곡선통제) 정책 변경과 연동.', 'kr_impact': 'BOJ 완화 지속 → 엔화 약세 → 한국 수출 경쟁력 부담 (일본 경쟁사 가격우위). BOJ 긴축 전환 → 엔캐리 청산 → 단기 EM 충격 후 장기적 정상화.', 'is_rate': False},
    {'id': 'DGS10', 'name': '10Y Treasury', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '미국 10년물 국채 수익률', 'interpret': '세계에서 가장 중요한 금리. 장기 경제 성장·인플레이션 기대, 글로벌 안전자산 수요를 반영. 모든 장기 대출(모기지 등)의 벤치마크.', 'how_to_read': '상승 → 인플레 기대↑ or 성장 기대↑ or 재정적자 우려↑ or 기간 프리미엄↑. 하락 → 경기침체 우려 or 안전자산 수요↑. 4% 이상은 2007년 이후 고수준.', 'kr_impact': '미국 10년물 상승 → 한국 채권금리 동반 상승 → 한국 기업 자금조달 비용↑. 외국인 채권 투자에도 직접 영향.', 'is_rate': True},
    {'id': 'DGS30', 'name': '30Y Treasury', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '미국 30년 국채 수익률 — 초장기 금리·기간 프리미엄', 'interpret': '재정적자·국채 수급·장기 인플레 기대를 가장 순수하게 반영하는 초장기 금리입니다. 10Y 대비 가파르게 오르면 기간 프리미엄 확대(재정 우려) 신호.', 'how_to_read': '30Y 급등 + 10Y-30Y 스티프닝 = 국채 수급 부담·재정 우려 → 성장주·장기채 압박. 하락 = 장기 인플레 기대 안정.', 'kr_impact': '미 초장기 금리는 글로벌 할인율의 끝단 — 한국 성장주·바이오 밸류에이션과 국민연금 해외채 평가에 영향.', 'is_rate': True},
    {'id': 'ECOS:KR10Y', 'src': 'ecos:kr10y', 'name': '한국 국고채 10년', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '한국 국고채 10년물 시장금리 (한국은행 ECOS 817Y002, 일별)', 'interpret': '한국 장기금리의 기준. 미국 10Y 와의 스프레드(한미 금리차)가 원/달러·외국인 자금 흐름의 핵심 변수입니다.', 'how_to_read': '상승 = 성장/물가 기대 또는 수급 부담, 하락 = 경기 둔화 기대. 미 10Y 와 나란히 보면 한국 고유 요인(수급·재정)과 글로벌 요인을 분리할 수 있습니다.', 'kr_impact': '국고채 10Y 하락은 성장주·리츠·건설 우호, 급등은 밸류에이션 압박. 한미 역전폭 확대는 원화 약세 압력.', 'is_rate': True},
    {'id': 'DGS2', 'name': '2Y Treasury', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '미국 2년물 국채 수익률', 'interpret': '단기 금리 기대를 반영. Fed 정책 방향에 가장 민감. "시장이 예상하는 향후 2년간 평균 기준금리" 수준으로 해석.', 'how_to_read': '2년물 하락 → 시장이 Fed 인하를 기대. 2년물-Fed 금리 차이 = 시장의 인하 기대 강도. 2년물이 Fed 금리보다 크게 낮으면 공격적 인하 기대.', 'kr_impact': '2년물 하락은 달러 약세 전환 기대 → 원화 강세 → 한국 시장 외국인 매수 기대.', 'is_rate': True},
    {'id': 'T10Y2Y', 'derived_from': ['DGS10', 'DGS2'], 'derived_label': '10Y−2Y', 'name': '10Y-2Y Spread', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '장단기 금리차 (10년-2년). 수익률곡선의 기울기', 'interpret': '가장 유명한 경기침체 선행지표. 정상: 양수(장기>단기). 역전(음수): 역사적으로 모든 미국 경기침체 6~18개월 전에 발생.', 'how_to_read': '역전 → 경기침체 경고. 역전 후 재정상화(양수 복귀) → 침체가 "임박"했다는 더 긴급한 신호(Bear Steepening). 현재 양수 복귀 = 침체 위험 해소가 아니라 "침체 타이밍에 가까워짐"일 수 있음.', 'kr_impact': '미국 경기침체 → 한국 수출 급감 → KOSPI 하락. 다만 침체 대응 Fed 인하는 이후 한국 시장 반등의 촉매.', 'is_rate': True},
    {'id': 'T10Y3M', 'name': '10Y-3M Spread', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '10년-3개월 금리차. Fed가 선호하는 경기침체 선행지표', 'interpret': 'Fed 연구진이 10Y-2Y보다 더 신뢰하는 경기침체 예측 지표. 3개월물은 현재 Fed 금리를 거의 그대로 반영하므로 순수하게 "시장의 장기 전망 vs Fed 현재 스탠스"를 비교.', 'how_to_read': '10Y-2Y와 유사하게 해석하되, 더 직접적인 "Fed 정책 오류" 지표. 역전 지속 = Fed가 과도하게 긴축적이라는 시장 시그널.', 'kr_impact': '10Y-2Y와 동일한 메커니즘. 두 스프레드를 함께 보면 경기침체 확률 판단의 신뢰도↑.', 'is_rate': True},
    {'id': 'DFII10', 'name': '10Y Real Yield (TIPS)', 'category': '금리/수익률곡선', 'unit': '%', 'desc': '10년 실질금리 (TIPS). 명목금리 - 기대인플레이션', 'interpret': '인플레이션을 차감한 "진짜" 자금 비용. TIPS(물가연동국채) 수익률로 측정. 실질적인 긴축/완화 강도를 보여줌.', 'how_to_read': '실질금리 상승 → 실질 자금비용↑ → 성장주/장기자산에 부정적, 금에 부정적. 실질금리 하락 → 반대. 2% 이상은 매우 긴축적 수준.', 'kr_impact': '미국 실질금리↑ → 글로벌 할인율↑ → 한국 성장주(반도체, 바이오) 밸류에이션 하방 압력. 실질금리↓ → 성장주 리레이팅 기대.', 'is_rate': True},
    {'id': 'SOFR', 'name': 'SOFR', 'category': '금리/수익률곡선', 'unit': '%', 'desc': 'Secured Overnight Financing Rate. 담보부 익일물 금리', 'interpret': 'LIBOR를 대체한 새로운 글로벌 기준금리. 미국 국채 담보 레포 시장에서 형성. 약 1조 달러 이상의 일일 거래량으로 조작 위험이 낮음.', 'how_to_read': 'Fed 금리 목표범위 내에서 움직이는 것이 정상. 범위 이탈 → 자금시장 스트레스 신호. Fed 금리와 SOFR의 괴리 확대 주시.', 'kr_impact': 'SOFR 기반 금리는 한국 기업의 달러 차입 비용에 직접 영향. SOFR 하락 → 한국 기업 달러 조달 비용 감소.', 'is_rate': True},
    {'id': 'BAMLH0A0HYM2', 'name': 'US HY OAS', 'category': '신용스프레드', 'unit': '%', 'desc': 'ICE BofA 미국 하이일드 채권 OAS (Option-Adjusted Spread)', 'interpret': '투기등급(BB 이하) 회사채와 국채의 금리차. 시장의 리스크 선호/회피 심리를 가장 직접적으로 반영하는 지표.', 'how_to_read': '스프레드 축소(300bp 이하) → 극도의 낙관/리스크 온. 스프레드 확대(500bp+) → 리스크 오프/신용 위축. 600bp+ → 심각한 스트레스. 2020년 3월 1,000bp+. 역사적 평균 약 450bp.', 'kr_impact': 'HY 스프레드 확대 → 글로벌 위험자산 회피 → 한국 주식·채권 동반 외국인 매도. 스프레드 축소 → 한국 하이일드(건설, 중소형주) 반등 가능.', 'is_rate': True},
    {'id': 'BAMLC0A0CM', 'name': 'US IG OAS', 'category': '신용스프레드', 'unit': '%', 'desc': '미국 투자등급 회사채 OAS', 'interpret': '투자등급(BBB 이상) 회사채의 국채 대비 가산금리. HY보다 안정적이나, 극단적 스트레스 시 이 지표도 급등.', 'how_to_read': '80bp 이하 → 매우 타이트(낙관적). 150bp+ → 스트레스 징후. IG 스프레드가 움직이기 시작하면 HY보다 더 심각한 신호.', 'kr_impact': 'IG 스프레드 확대 → 한국 우량 기업의 달러 회사채 발행 비용↑. 삼성, SK 등 글로벌 채권 발행 기업에 직접 영향.', 'is_rate': True},
    {'id': 'BAMLH0A3HYC', 'name': 'CCC & Lower OAS', 'category': '신용스프레드', 'unit': '%', 'desc': 'CCC등급 이하 초고위험 채권 스프레드', 'interpret': '가장 위험한 채권의 스프레드. 부도 위험이 높은 기업들의 자금조달 환경을 보여줌. "탄광의 카나리아" 역할.', 'how_to_read': '1,000bp 이하 → 리스크 선호 극대. 1,500bp+ → 심각한 신용 경색. 이 스프레드가 먼저 확대되면 신용 위기의 초기 경보.', 'kr_impact': 'CCC 스프레드 급등 → 글로벌 신용 경색 → 한국 고레버리지 기업(건설, 해운)에 타격.', 'is_rate': True},
    {'id': 'BAMLEMHBHYCRPIOAS', 'name': 'EM HY OAS', 'category': '신용스프레드', 'unit': '%', 'desc': '이머징 마켓 하이일드 채권 스프레드', 'interpret': '신흥국 고위험 채권의 스프레드. EM 전체의 자금조달 환경과 투자자 신뢰도를 반영.', 'how_to_read': 'EM HY 스프레드 확대 → EM 전체에서 자금 이탈. 축소 → EM으로 자금 유입(수익률 추구). US HY와의 격차도 중요.', 'kr_impact': '한국은 EM으로 분류(MSCI EM). EM HY 스프레드 확대 시 한국도 동반 자금 유출 위험.', 'is_rate': True},
    {'id': 'BAA10Y', 'name': 'Baa-10Y Spread', 'category': '신용스프레드', 'unit': '%', 'desc': "Moody's Baa 등급 회사채 - 10년 국채 스프레드", 'interpret': '가장 오래된 신용스프레드 지표 중 하나. Baa는 투자등급 최하위로, "투자등급 유지 vs 투기등급 추락" 경계선의 리스크 프리미엄.', 'how_to_read': '200bp 이하 → 신용 환경 양호. 300bp+ → 신용 긴축 시작. 400bp+ → 심각한 스트레스. 2008년 600bp+.', 'kr_impact': '한국 BBB급 기업의 글로벌 차입 비용 방향성 가늠. 확대 시 한국 기업 해외 차입 어려워짐.', 'is_rate': True},
    {'id': 'STLFSI4', 'name': 'STL Financial Stress', 'category': '금융환경', 'unit': 'Index', 'desc': 'St. Louis Fed 금융스트레스지수', 'interpret': '18개 금융 변수를 결합한 복합 스트레스 지표. 금리, 스프레드, 변동성 등을 종합. 0 = 역사적 평균, 양수 = 평균 이상 스트레스.', 'how_to_read': '< 0: 정상/완화적. 0~1: 경미한 스트레스. > 1: 의미있는 스트레스. > 2: 심각한 위기(2008, 2020). 방향 변화(음→양 전환)에 주목.', 'kr_impact': '미국 금융 스트레스 → 글로벌 전이. 지수 급등 시 한국 CDS 스프레드 동반 상승, 외국인 매도 가속.', 'is_rate': True},
    {'id': 'NFCI', 'name': 'Chicago NFCI', 'category': '금융환경', 'unit': 'Index', 'desc': 'National Financial Conditions Index. 시카고 Fed 발표', 'interpret': '105개 금융 변수를 결합. 리스크, 신용, 레버리지 3개 하위지수로 구성. 0 = 역사적 평균. 양수 = 평균보다 긴축적.', 'how_to_read': '음수: 금융여건 완화적(유동성 풍부). 양수: 긴축적. -0.5 이하: 매우 완화적. +0.5 이상: 의미있는 긴축. STLFSI와 교차 확인 추천.', 'kr_impact': 'NFCI 완화 → 글로벌 캐리 트레이드 활성화 → 한국 포함 EM으로 자금 유입. NFCI 긴축 전환 → 반대 흐름.', 'is_rate': True},
    {'id': 'DTWEXBGS', 'name': 'US Dollar Index', 'category': '금융환경', 'unit': 'Index', 'desc': 'Fed 광의 달러인덱스 (26개 통화 가중)', 'interpret': '달러의 대외 가치. 주요 교역 상대국 통화 대비 달러의 가치를 가중평균. DXY(6개 통화)보다 포괄적.', 'how_to_read': '달러 강세(상승): 글로벌 유동성 긴축 효과. 달러 차입이 있는 EM에 부담. 달러 약세(하락): 글로벌 유동성 완화 효과. 원자재·EM 자산에 호재.', 'kr_impact': '달러 강세 → 원/달러↑ → 수출 가격 경쟁력은 개선되나 외국인 자금 유출·수입물가 상승. 달러 약세 → 외국인 유입·원화 강세. 한국 시장의 핵심 변수.', 'is_rate': True},
    {'id': 'M2V', 'name': 'M2 Velocity', 'category': '통화유통속도', 'unit': 'Ratio', 'freq': 'Q', 'desc': 'M2 유통속도 (GDP/M2). 화폐가 경제에서 얼마나 빨리 회전하는가', 'interpret': '통화량(M2)이 실제 경제활동(GDP)으로 얼마나 효율적으로 전환되는지 측정. 유통속도 하락은 "돈이 풀렸지만 경제에 잘 돌지 않는" 유동성 함정 가능성.', 'how_to_read': '장기 하락 추세. 1997년 2.2 → 2020년 1.1(사상 최저). 최근 소폭 반등 중. 유통속도 상승 = 같은 통화량으로 더 많은 경제활동 = 인플레 압력↑.', 'kr_impact': 'M2 유통속도 회복은 미국 내수 활성화 → 한국 대미 수출 수혜. 유통속도 급등 시 인플레 재점화 우려 → Fed 재긴축 리스크.', 'is_rate': True},
    {'id': 'M1V', 'name': 'M1 Velocity', 'category': '통화유통속도', 'unit': 'Ratio', 'freq': 'Q', 'desc': 'M1 유통속도 (GDP/M1)', 'interpret': '가장 유동적인 통화(M1)의 유통속도. M2V와 유사하게 해석하되, 2020년 M1 정의 변경으로 수준이 크게 낮아짐.', 'how_to_read': '정의 변경(2020.5) 이후 절대 수준 비교는 무의미. 이후 추세만 참고. 상승은 즉시 사용 가능한 유동성의 활용 증가를 의미.', 'kr_impact': 'M2V와 유사한 한국 영향. 미국 내수 활력의 또 다른 측면.', 'is_rate': True},
    {'id': 'WRESBAL', 'name': '은행 지급준비금 (Bank Reserves)', 'category': 'Fed 유동성', 'unit': 'M USD', 'is_rate': False, 'desc': '연준에 예치된 은행 지급준비금 총액. 순유동성의 직접 구성요소(원본 대시보드 누락 보완).', 'interpret': '감소가 빠르면 QT가 시장 유동성을 실제로 조이는 중. 3조$ 아래로 빠르게 하락 시 2019년式 자금경색 리스크.', 'how_to_read': '13주 변화율로 추세 판단 — 완만한 감소는 무해, 급감이 신호.', 'kr_impact': '글로벌 위험자산 유동성 → KOSPI 외국인 수급과 직결.'},
    {'id': 'WLCFLPCL', 'name': 'Fed 재할인창구 대출 (Primary Credit)', 'category': 'Fed 유동성', 'unit': 'M USD', 'desc': '연준 재할인창구 Primary Credit 잔액 (H.4.1 주간)', 'interpret': '은행이 연준에서 직접 빌리는 최후의 유동성 창구. 평시 거의 0, 급증 = 은행 시스템 스트레스(2023-03 SVB 사태 때 급증).', 'how_to_read': '수십억$ 수준 급증이 나오면 은행 유동성 경색 신호 — 지역은행·금융주 리스크 점검. 평시 낮은 수준 = 정상.', 'kr_impact': '미 은행 스트레스는 글로벌 신용경색으로 전이 — 한국 금융주·외화조달 코스트에 파급.', 'is_rate': False},
    {'id': 'ECBASSETSW', 'name': 'ECB 총자산', 'category': '글로벌 중앙은행', 'unit': 'M EUR', 'is_rate': False, 'desc': '유럽중앙은행 대차대조표 총자산. Fed·BOJ와 함께 3대 중앙은행 유동성 축.', 'interpret': '증가=QE(유동성 공급), 감소=QT. Fed·BOJ 자산과 합성해 글로벌 CB 유동성 방향 판단.', 'how_to_read': 'YoY 방향과 Fed·BOJ 동조 여부.', 'kr_impact': '3대 CB 동시 확장 국면 = 신흥국·KR 위험자산에 순풍.'},
    {'id': 'VIXCLS', 'name': 'VIX (변동성지수)', 'category': '리스크·스트레스', 'unit': 'pt', 'is_rate': False, 'desc': 'S&P500 옵션 내재변동성. 시장 공포·위험선호의 실시간 게이지.', 'interpret': '<15 안정(위험선호), 15~25 보통, >30 스트레스(위험회피).', 'how_to_read': '레벨 + 급등 여부. 유동성 풍부해도 VIX 급등이면 단기 위험.', 'kr_impact': 'VIX 급등일 = KOSPI 외국인 순매도 경향.'},
    {'id': 'CBBTCUSD', 'name': '비트코인 (Coinbase)', 'category': '리스크·스트레스', 'unit': 'USD', 'desc': '비트코인/달러 (Coinbase, FRED 일별)', 'interpret': '글로벌 잉여 유동성과 위험선호의 실시간 체감 지표. 순유동성·M2 확장기에 선행 상승하는 경향이 관찰됩니다.', 'how_to_read': '유동성 점수·순유동성과 같은 방향이면 추세 신뢰↑. BTC 급락 + HY 스프레드 확대 동반 = 위험자산 전반 경계.', 'kr_impact': '국내 개인 위험선호(코스닥·성장주 수급)와 상관. 크립토 관련주(두나무 비상장 프록시·거래소 지분 보유사)에 직접 영향.', 'is_rate': False},
    # 이더리움 — BTC 바로 아래, 같은 형식(사용자 2026-08-20). BTC 와 함께
    # 보면 알트/BTC 상대강도(위험선호의 심화 단계)까지 읽힌다.
    {'id': 'CBETHUSD', 'name': '이더리움 (Coinbase)', 'category': '리스크·스트레스', 'unit': 'USD', 'desc': '이더리움/달러 (Coinbase, FRED 일별)', 'interpret': '비트코인과 같은 잉여 유동성·위험선호 게이지이되, 알트코인 대표라 위험선호의 심화 단계를 반영 — ETH 가 BTC 를 아웃퍼폼하면 투기적 선호 확대 신호.', 'how_to_read': 'BTC 와 같은 방향이면 추세 신뢰↑. ETH 급락이 BTC 보다 깊으면 위험선호 후퇴의 초기 신호(고베타 자산부터 빠진다).', 'kr_impact': '국내 알트 거래 비중이 높아 개인 위험선호(코스닥·성장주 수급)와 상관 — BTC 항목과 동일 경로.', 'is_rate': False},
    {'id': 'T10YIE', 'name': '10Y 기대인플레 (Breakeven)', 'category': '금리·커브', 'unit': '%', 'is_rate': True, 'desc': '10년 국채-TIPS 스프레드 = 시장의 10년 기대인플레이션.', 'interpret': '2% 부근 안정이 이상적. 급락=디플레 우려(성장 둔화), 급등=인플레 재점화(긴축 리스크).', 'how_to_read': '방향 전환점에 주목 — 실질금리(DFII10)와 함께.', 'kr_impact': '기대인플레 급등 → Fed 매파 전환 → 원화 약세 압력.'},
    {'id': 'TOTBKCR', 'name': '美 은행 총신용 (Bank Credit)', 'category': '신용창조', 'unit': 'B USD', 'is_rate': False, 'desc': '미 상업은행 총신용(대출+증권). 중앙은행이 아닌 민간 신용창조 채널 — CB 유동성만 보던 사각 보완.', 'interpret': 'YoY 증가 = 민간 유동성 확장(경기 순풍). 위축은 신용경색 전조.', 'how_to_read': 'YoY 추세. M2와 방향 다르면 신용 채널 우선.', 'kr_impact': '미 은행 신용 위축기 = 글로벌 자금 회수 → KR 유출.'},
    {'id': 'BUSLOANS', 'name': '美 기업대출 (C&I Loans)', 'category': '신용창조', 'unit': 'B USD', 'is_rate': False, 'desc': '상공업 대출 잔액 — 기업 부문 신용 수요·공급의 온도계.', 'interpret': '증가 = 기업 투자 확장. 감소 = 침체 신호(역사적으로 리세션 선행·동행).', 'how_to_read': 'YoY 방향 전환점.', 'kr_impact': '미 기업 투자 사이클 → KR 수출(자본재·반도체) 수요.'},
    {'id': 'COMPOUT', 'name': '기업어음(CP) 발행잔액', 'category': '신용창조', 'unit': 'B USD', 'desc': '미국 CP 시장 발행잔액 (Fed 주간)', 'interpret': '기업 단기자금 시장의 온도계. 잔액 확대 = 단기 신용 원활, 급감 = 단기자금 경색(2008·2020 급감 사례).', 'how_to_read': '추세 확대 = 신용 정상. 수주 내 급감 = 단기자금 시장 스트레스 — HY 스프레드·재할인창구와 교차 확인.', 'kr_impact': '미 CP 경색은 한국 시중은행 외화 단기조달·국내 CP/전단채 시장 심리에 전이.', 'is_rate': False},
    {'id': 'DPSACBW027SBOG', 'name': '美 상업은행 총예금', 'category': '신용창조', 'unit': 'B USD', 'desc': '미국 상업은행 예금 총액 (H.8 주간)', 'interpret': '은행 시스템의 자금 기반. 예금 이탈(MMF로 이동)은 은행 대출여력 축소 → 신용 위축의 전조.', 'how_to_read': 'MMF 자산과 반대로 움직이면 예금→MMF 이동(금리 매력차). 완만한 증가 = 정상. 급감 = 뱅크런성 스트레스.', 'kr_impact': '미 은행 대출여력은 글로벌 신용 사이클의 코어 — 한국 수출기업 딜러금융·무역금융 여건과 연결.', 'is_rate': False},
    {'id': 'IORB', 'name': 'IORB (지준부리)', 'category': '금리·커브', 'unit': '%', 'is_rate': True, 'desc': '지급준비금 부리금리. EFFR-IORB 스프레드가 머니마켓 자금 압박의 조기 신호.', 'interpret': 'EFFR이 IORB 위로 뜨면 지준 부족 신호(2019년 레포 발작 전조 패턴).', 'how_to_read': 'FEDFUNDS-IORB 갭 축소/역전 감시.', 'kr_impact': '미 단기자금 경색 → 글로벌 달러 조달비용 상승 → KR 스왑시장 압박.'},
    {'id': 'DEXKOUS', 'name': '원/달러 환율', 'category': '환율', 'unit': 'KRW', 'is_rate': False, 'desc': 'USD/KRW — 최신값은 네이버 실시간(서울환시, 5분 갱신), 차트·기간지표(1M/3M/YoY)는 FRED(연준 H.10 뉴욕 정오·1영업일+ 지연) 히스토리 기준. 두 소스 시점이 달라 최신값과 차트 끝이 약간 다를 수 있음.', 'interpret': '급등(원화 약세) = 자금 유출·위험회피. 1,400 위 = 스트레스 구간.', 'how_to_read': '달러인덱스(DTWEXBGS)와 괴리 시 KR 고유 요인.', 'kr_impact': '환율 급등기 외국인 KOSPI 매도 가속 — 직접 지표.'},
    {'id': 'DEXJPUS', 'name': '엔/달러 환율', 'category': '환율', 'unit': '¥/$', 'desc': '일본 엔 대 미국 달러 (Fed H.10 일별)', 'interpret': '엔캐리 트레이드의 기준 환율. 엔 약세(상승) = 캐리 확대 → 글로벌 위험자산 우호, 급격한 엔 강세(하락) = 캐리 청산 → 위험자산 급락 트리거(2024-08 사례).', 'how_to_read': '완만한 상승 = 위험선호. 단기 급락(엔 급등) = 캐리 청산 경계 — VIX·HY 스프레드와 함께 보세요.', 'kr_impact': '엔 약세는 한국 수출(자동차·기계·조선)의 대일 가격경쟁력에 부정적. 엔캐리 청산은 KOSPI 외국인 수급 급변 요인.', 'is_rate': False},
    {'id': 'DEXCHUS', 'name': '위안/달러 환율', 'category': '환율', 'unit': '元/$', 'desc': '중국 위안 대 미국 달러 (Fed H.10 일별)', 'interpret': '중국 자본유출·수출경쟁력·인민은행 정책 스탠스의 종합 지표. 7.3 상회 지속 = 위안 약세 용인(수출 부양) 또는 자본유출 압력.', 'how_to_read': '위안 약세 가속 = 아시아 통화 동반 약세(원화 포함) 압력. 안정/강세 = 중국 부양 여력·자본 유입.', 'kr_impact': '원화는 위안의 프록시로 거래되는 경향 — 위안 약세는 원/달러 상승 압력. 중국 수요 섹터(화학·철강·화장품)와도 연동.', 'is_rate': False},
    {'id': 'DEXUSEU', 'name': '유로/달러 환율', 'category': '환율', 'unit': '$/€', 'desc': '미국 달러 대 유로 — DEXUSEU 는 1유로당 달러(Fed H.10 일별), 다른 환율행과 표기방향 반대(달러가 표시통화)라 상승=유로 강세.', 'interpret': '글로벌 위험선호·달러 약세축의 핵심 축. 상승(유로 강세=달러 약세) = 위험자산 우호·ECB 긴축/Fed 완화 기대.', 'how_to_read': '달러인덱스(DXY)와 역행 — DXY 절반 가까이가 EUR 비중.', 'kr_impact': '달러 약세 국면은 통상 원화 강세(원/달러 하락) 동반 — 외국인 KOSPI 순매수 우호적 환경.', 'is_rate': False},
    {'id': 'DEXUSUK', 'name': '파운드/달러 환율', 'category': '환율', 'unit': '$/£', 'desc': '미국 달러 대 영국 파운드 — DEXUSUK 는 1파운드당 달러(Fed H.10 일별), EUR 와 동일하게 달러가 표시통화(상승=파운드 강세).', 'interpret': 'BOE 통화정책·영국 재정 리스크의 온도계. 급락은 영국발 리스크(2022 길트 위기류) 신호.', 'how_to_read': 'EUR/USD 와 동조 이탈 시 영국 고유 요인(BOE·재정) 점검.', 'kr_impact': '직접 연동은 약하나 달러 전반 약세축의 일부로 원/달러에 간접 영향.', 'is_rate': False},
    {'id': 'DEXSZUS', 'name': '스위스프랑/달러 환율', 'category': '환율', 'unit': 'Fr/$', 'desc': '스위스 프랑 대 미국 달러 (Fed H.10 일별) — CHF 는 안전자산 통화, JPY/CNY 와 동일하게 외화가 표시통화(상승=프랑 약세).', 'interpret': '안전자산 수요의 대체 지표(엔과 유사). 프랑 급강세(하락) = 글로벌 리스크오프·안전자산 쏠림.', 'how_to_read': 'VIX 급등과 동반 급락(프랑 강세) 시 리스크오프 확인 지표로 활용.', 'kr_impact': '직접 연동은 약하나 글로벌 리스크오프 국면 공통신호 — VIX·엔캐리와 함께 보면 국면 판단 보강.', 'is_rate': False},
    # ── 3차 확장 5종(리서치 에이전트 발굴, 2026-07-24 '다 업데이트지속되는거면 모두 적용') ──
    # China M2(AKShare)는 후보에 있었으나 제외 — 동일 접근(AK:CNM2)이
    # 2026-07-04 라이브에서 원인불명 12개월+ stale 판정으로 이미 한 번
    # 삭제된 이력(LiqExpansion20260705Tests 참조) 재발 방지, 재검증 전 보류.
    {'id': 'EFFR', 'name': '실효 연방기금금리 (EFFR)', 'category': '기준금리', 'unit': '%', 'desc': '뉴욕 연은이 매 영업일 집계하는 실제 익일물 연방기금 거래금리(일간) — FEDFUNDS(월평균)의 일간 버전.', 'interpret': 'FEDFUNDS는 월평균이라 일간 자금시장 스트레스를 놓친다. EFFR은 매일 갱신되어 기존 IORB 항목이 감시하라는 "FEDFUNDS-IORB 갭"을 실제로는 일간 지표(EFFR)로 봐야 정확하다.', 'how_to_read': 'EFFR이 IORB 위로 뜨거나 갭이 좁아지면 지준 부족·레포 시장 압박 신호(2019년 9월 레포 발작 패턴). Fed 목표범위 상단 근접도 함께 확인.', 'kr_impact': '미 단기자금시장 경색은 글로벌 달러 조달비용 상승으로 전이 — 한국 시중은행 외화조달·스왑레이트에 즉각 영향.', 'is_rate': True},
    {'id': 'ECOS:FXRESERVE', 'src': 'ecos:fx_reserve', 'name': '한국 외환보유액', 'category': '글로벌 중앙은행', 'unit': '억$', 'desc': '한국은행 외환보유액 합계(월간, ECOS 732Y001 원천). 원화 방어력·환시개입 여력의 직접 지표.', 'interpret': '외환보유액은 한국은행이 원/달러 급변동 시 시장개입에 쓸 수 있는 실탄. 지속 감소는 개입 소진 또는 자본유출 압력을 시사.', 'how_to_read': 'YoY·MoM 감소가 가속되면 환율 방어 여력 축소 신호 — 원/달러(DEXKOUS) 급등기에 함께 보면 개입 여부 짐작 가능. 증가 추세는 경상수지 흑자·자본유입 우위.', 'kr_impact': '외환보유액 감소 지속 + 원화 약세 = 한국 매크로 리스크 프리미엄 상승 신호. 급감은 외국인 채권·주식 이탈과 동반되는 경향.', 'is_rate': False},

    # ── OECD 직접(SDMX) · IMF PortWatch — 2026-10-23 외부 레포(OpenBB) 검토 ④.
    # 패키지는 깔지 않고 주소·응답 형식만 가져왔다(`bot/global_sources.py`).
    # 점수(종합점수) 구성요소에는 넣지 않는다 — 참고 행이다.
    {'id': 'OECD:CLI:G20', 'src': 'oecd:cli:G20', 'name': 'OECD 경기선행지수 — G20', 'category': '경기 선행', 'unit': 'Index', 'desc': 'OECD 종합선행지수(CLI, 진폭조정, 100=장기추세). OECD SDMX DSD_STES@DF_CLI 직접 조회', 'interpret': '6~9개월 앞의 경기 국면을 미리 보여주도록 설계된 합성지수입니다. 100 위면 추세 이상, 아래면 추세 이하.', 'how_to_read': '수준(100 위/아래)과 방향(상승/하락)을 같이 봅니다. 100 아래에서 반등 = 회복 초기, 100 위에서 꺾임 = 둔화 초기.', 'kr_impact': '글로벌 선행지수 반등은 한국 수출(반도체·화학·기계) 회복에 선행하는 경향이 있습니다.', 'is_rate': False},
    {'id': 'OECD:CLI:KOR', 'src': 'oecd:cli:KOR', 'name': 'OECD 경기선행지수 — 한국', 'category': '경기 선행', 'unit': 'Index', 'desc': 'OECD 종합선행지수(CLI) 한국. OECD SDMX 직접 조회', 'interpret': '한국 경기의 6~9개월 선행 신호. 100=장기추세.', 'how_to_read': '100 아래에서 상승 전환 = 국내 경기 저점 통과 신호 후보. 하락 지속 = 둔화.', 'kr_impact': 'KOSPI 이익 사이클과 방향이 대체로 같이 갑니다 — 반등 국면은 경기민감주 우호.', 'is_rate': False},
    {'id': 'OECD:CLI:USA', 'src': 'oecd:cli:USA', 'name': 'OECD 경기선행지수 — 미국', 'category': '경기 선행', 'unit': 'Index', 'desc': 'OECD 종합선행지수(CLI) 미국. OECD SDMX 직접 조회', 'interpret': '미국 경기의 6~9개월 선행 신호. 100=장기추세.', 'how_to_read': '100 위에서 꺾이면 둔화 경고, 100 아래에서 반등하면 회복 신호.', 'kr_impact': '미국 수요 둔화는 한국 대미 수출(자동차·IT)에 시차를 두고 반영됩니다.', 'is_rate': False},
    {'id': 'OECD:LTR:JPN', 'src': 'oecd:lt_rate:JPN', 'name': '일본 장기금리(국채 10년, OECD)', 'category': '금리/수익률곡선', 'unit': '%', 'desc': 'OECD 주요경제지표(KEI) 장기금리 IRLT — 일본(월평균, 연 %). OECD SDMX 직접 조회', 'interpret': '일본 장기금리. 일본은행 정책 정상화(YCC 해제 이후)의 시장 반영도를 봅니다.', 'how_to_read': '상승 = 엔 캐리 축소·글로벌 장기금리 상승 압력. 월평균이라 일별 급변은 안 보입니다.', 'kr_impact': '일본 금리 급등은 엔 캐리 청산 → 글로벌 위험자산·원화에 변동성 요인.', 'is_rate': True},
    {'id': 'OECD:LTR:DEU', 'src': 'oecd:lt_rate:DEU', 'name': '독일 장기금리(국채 10년, OECD)', 'category': '금리/수익률곡선', 'unit': '%', 'desc': 'OECD 주요경제지표(KEI) 장기금리 IRLT — 독일(월평균, 연 %). OECD SDMX 직접 조회', 'interpret': '유로존 무위험 장기금리의 기준(분트).', 'how_to_read': '미 10Y 와의 격차가 벌어지면 달러 강세 압력. 월평균 값입니다.', 'kr_impact': '유럽 금리 방향은 유럽향 수출·ECB 정책 기대를 통해 간접 영향.', 'is_rate': True},
    {'id': 'PW:HORMUZ', 'src': 'pw:chokepoint6', 'name': '호르무즈 해협 통항', 'category': '글로벌 교역(해협 통항)', 'unit': '척/일(7일 평균)', 'desc': 'IMF PortWatch 일별 통항 선박 수(AIS 기반)의 7일 평균', 'interpret': '중동 원유·LNG 수송의 관문. 통항 급감은 공급 차질 신호입니다.', 'how_to_read': '평소 범위에서 크게 벗어난 감소를 봅니다. 1M 변화가 급락이면 지정학 이벤트 확인.', 'kr_impact': '한국 원유 수입의 대부분이 이 경로 — 차질은 정유·화학 원가와 무역수지에 직결.', 'is_rate': False},
    {'id': 'PW:MALACCA', 'src': 'pw:chokepoint5', 'name': '말라카 해협 통항', 'category': '글로벌 교역(해협 통항)', 'unit': '척/일(7일 평균)', 'desc': 'IMF PortWatch 일별 통항 선박 수(AIS 기반)의 7일 평균', 'interpret': '아시아-중동·유럽 교역의 최대 병목.', 'how_to_read': '추세적 증감은 아시아 역내·대유럽 물동량 변화를 반영합니다.', 'kr_impact': '한국 수출입 물동량·해운 운임과 같은 방향의 신호.', 'is_rate': False},
    {'id': 'PW:KOREA', 'src': 'pw:chokepoint12', 'name': '대한 해협 통항', 'category': '글로벌 교역(해협 통항)', 'unit': '척/일(7일 평균)', 'desc': 'IMF PortWatch 일별 통항 선박 수(AIS 기반)의 7일 평균', 'interpret': '한국·일본·중국 북부 항만을 오가는 물동량.', 'how_to_read': 'YoY 증감으로 동북아 교역 경기를 가늠합니다.', 'kr_impact': '부산항 중심 한국 컨테이너 물동량과 직접 연관.', 'is_rate': False},
    {'id': 'PW:BABELMANDEB', 'src': 'pw:chokepoint4', 'name': '바브엘만데브 해협 통항', 'category': '글로벌 교역(해협 통항)', 'unit': '척/일(7일 평균)', 'desc': 'IMF PortWatch 일별 통항 선박 수(AIS 기반)의 7일 평균', 'interpret': '홍해-수에즈 항로의 입구. 우회(희망봉) 여부를 보여줍니다.', 'how_to_read': '급감 = 홍해 우회 증가 → 운임·운송기간 상승.', 'kr_impact': '대유럽 수출 운송비·납기에 영향, 해운사 운임에는 우호.', 'is_rate': False},
    # 2026-11-12 제거(사용자 "업데이트안되는거면 지워줘"): `TRESEGCNM052N`(중국 외환보유액,
    # IMF IFS 경유)은 2026-11 화면에서 기준 2026-06 · ⚠️지연 — 원천(SAFE)은 매월 초에 내는데
    # FRED 사본은 5개월 뒤처져 있었다. FRED 가 갱신을 아예 멈췄는지는 재지 못했다(#165) —
    # 되살리려면 FRED `observation_end` 를 먼저 재고, `macro_cadence` 항목과 함께 복원할 것.
    {'id': 'ANFCI', 'name': '조정 금융여건지수 (ANFCI)', 'category': '금융환경', 'unit': 'Index', 'desc': '시카고 Fed NFCI에서 성장·인플레 국면과 무관한 순수 금융여건 성분만 분리한 버전(주간, NFCI와 동일 매주 수요일 발표).', 'interpret': 'NFCI는 경기 상황이 좋으면 자동으로 낮아지는 경향이 있어 "진짜 긴축"과 "경기 호조"를 구분하기 어렵다. ANFCI는 이 성분을 제거해 순수한 신용·유동성 긴축도만 남긴다.', 'how_to_read': 'NFCI와 ANFCI가 같은 방향이면 신호 신뢰도↑. 둘이 괴리(NFCI 완화, ANFCI 긴축 등)되면 경기 호조가 금융긴축을 가리고 있다는 뜻 — 실제 유동성 여건은 ANFCI 쪽에 가깝다.', 'kr_impact': 'NFCI와 동일한 글로벌 캐리트레이드·EM 자금흐름 경로. NFCI와 괴리 시 ANFCI를 우선 참고.', 'is_rate': True},
]


# ── 화면의 '넣을까요?' 에서 넣고 뺀 지표 ─────────────────────────────
_BASE = {"ppi": (PPI_SERIES, list(PPI_SERIES)), "cpi": (CPI_SERIES, list(CPI_SERIES)), "liq": (LIQ_SERIES, list(LIQ_SERIES))}


def refresh() -> None:
    """넣고 뺀 지표를 이 프로세스의 목록에 맞춘다 — 보드를 그릴 때마다 부른다."""
    from bot.ideas import more
    adds, no = more("fred")
    for b, (box, base) in _BASE.items():
        had = {s["id"] for s in base}
        box[:] = [s for s in (*base, *(d["s"] for d in adds if d["b"] == b and d["s"]["id"] not in had)) if s["id"] not in no]


refresh()
