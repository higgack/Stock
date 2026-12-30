# 자동화 인벤토리

> CLAUDE.md "Automation-first" 원칙(반복작업은 전부 cron/systemd timer/asyncio task)의
> 실제 현황 스냅샷. pm-ai-shipping 스킬의 `automation.md` 패턴 채택(2026-07-26) —
> 트리거/오너/승인게이트/kill-switch 를 한 표로 추적. 신규 자동화 추가 시 이 표에 한 줄
> 추가(같은 커밋). 상세 이력·설계 배경 = `CLAUDE_REFERENCE.md` §Automation-first.

## In-process asyncio task (bot/telegram_bot.py, 봇 프로세스 안에서 실행)

| 태스크 | 주기 | 담당 함수 | 하는 일 | Kill-switch / 승인게이트 |
|---|---|---|---|---|
| 지정가 체결 확인 + 씨시스 sync | 30분 | `_periodic_paper_pending` | E0.5d 지정가 도달 시 체결(RiskGate 통과 필요) + KIS 잔고 reconcile + 트레이드 씨시스 MFE/MAE·청산 감지 | `risk_gate.halt_active()`(TRADING_HALT 파일) — 매수만 차단, 매도/청산은 항상 허용 |
| 메모리 pending 항목 정산 | 12시간 | `_periodic_auto_resolve` | 분석 판정의 5거래일 결과 자동 채점(재분석 없이도 정확도 통계 누적) | 없음(읽기 전용 채점) |
| market.html·asia.html 재생성 | 5분(2026-12-26, 옛 30초) | `_periodic_market_refresh` | 홈 대시보드 실시간 신선도 — 2026-12-23 부터 market·asia.html 은 **내용이 바뀔 때만** 쓴다(디스크 쓰기 절감 · 업데이트 배너 오판 방지) | 없음 |
| AI 비용 급증 알림 | 1시간(깨어 확인) | `_periodic_cost_alert` → `usage_tracker.cost_anomaly` | 오늘(KST) LLM 비용이 직전 7일 평균의 3배 이상이고 ₩3,000 이상이면 DART 공시알림 수신자에게 하루 한 번 알림(상위 subsystem 포함 · NOAH usage.jsonl 기준) | 직전 7일 기록이 없으면 판정 안 함 · 보낸 날은 `cost_alert_state.json` |
| 신고저/급등락/상한가 pre-warm | 매일 07:30·16:30 KST | `_periodic_highlow_prewarm` | 첫 방문자 대기 0 위해 캐시 미리 채움 | `/yfpause` `/naverpause` 로 소스별 일시정지 |
| 신고저 슬롯 스캔(in-process 폴백) | 15분 슬롯 | `_periodic_highlow_scan` | `highlow-scan.timer`(별도 프로세스)가 활성이면 자동 skip(이중스캔 방지) | 위와 동일 + 타이머 활성 감지 가드 |
| 경량 동적 보드 워머 | 5분(2026-12-26, 옛 3분 · `LIGHT_BOARD_WARM_SEC`) | `_periodic_light_board_warm` | 무버·KR52주·장전후·NXT·테마 페이지 렌더 호출(방문 시뮬)로 파일캐시 채움 | 장시간+pause 게이트, `_LIGHT_WARM_RUNNING` 재진입 가드 |
| └ 전용 창 하한 누적 | 위 워머에 얹힘(콜 0) | `venue_universe.observe` | KR 시간외 스캔이 **거래소 전용 창**(NXT 08:00–09:00 · 15:40–16:00)에서 본 종목을 하한으로 누적 — 그 창이 열려 있을 때만 가능한 측정이라 사람 손에 두지 않는다(#379) | `kr_session.exclusive_venue` 게이트 + 체결시각 재검증, 실패해도 보드 무영향. ⚠️ **쓰는 프로세스가 둘**(봇 워머 · 대시보드 방문) — 파일 락 + 원자 교체로 lost update 차단 |
| 카드 알람 발송 | 60초 | `_periodic_reminders` | 예약 시각 도달 알람 텔레그램 발송, 미확인 시 다음날 재발송 | `CHANNEL_CHAT_IDS` 미설정 시 스킵 |
| 대시보드 분석/실행 요청 스풀 | 5초 | `_periodic_dashboard_requests` | 대시보드 버튼 클릭 → 텔레그램 채널과 동일 실행 경로 | `CHANNEL_CHAT_IDS` 미설정 시 요청 소비만(게시 안 함) |
| 관심종목 DART 알림 | 75초 | `_periodic_dart_fav_alerts` | `dart-feed.timer`(별도 프로세스) 아카이브를 스캔해 신규만 알림 | 영구 seen-set(중복 알림 차단) |
| marketcap.html 재생성 | 3시간 | `_periodic_marketcap` | 글로벌 시총 순위 갱신 | 없음 |
| 연구용 이력 적재 | 1시간 | `_periodic_research_archive` | 시총 랭킹·테마/업종·HS 히트맵·주간 스냅샷·자산을 `~/.tradingagents/research_archive/` 에 날짜별 보관(Alpha-lab) | 없음 — `python -m bot.research_archive --check` |
| Alpha-lab 언급 급증 캠페인 | 하루 1회(07시 이후) | `_periodic_alpha_mentions` | thesis 언급량 CSV(읽기만) × 내 유니버스 → walk-forward 검증, `~/alpha_mentions` 에 experiments.db·manifest·playbook·마일스톤 | 입력 없으면 설계·별칭표만 — `python -m bot.alpha_mentions check` |
| └ Alpha-lab 이벤트 스터디(①~) | 같은 태스크(언급 캠페인 뒤) | `bot.alpha_events.run_all` | 캠페인 레지스트리(① DART 공시 …)의 사건 → 다음 거래일 시가 진입 · 시장 대비 초과수익을 `~/alpha_campaigns/<이름>` 에 같은 배치로 | 한 캠페인 실패가 나머지를 막지 않음 — `python -m bot.alpha_events check` |
| FRED 계열 보드 재생성 | 6시간 | `_periodic_fred_boards` | PPI/CPI/유동성/시장타이밍/Breadth전략/Bollinger/경제캘린더 동시 갱신(각 try 분리, 한쪽 실패해도 나머지 진행) | `FRED_API_KEY` 부재 시 해당 보드만 graceful 빈 상태 |
| Daily 기관매수 수집 | 15분(깨어 확인만 — 실제 수집은 거래일 20:30 이후·이튿날 07:00 재확인) | `_periodic_daily_inst` → `bot.daily_inst.tick_and_render` | KRX(pykrx) 종목별 기관합계 순매수 ÷ 시총 — 시총 3구간 × 강도·전환·5일 연속 TOP 10 을 거래일마다 기록하고 `daily_inst.html` 을 **내용이 바뀔 때만** 다시 쓴다(15분마다 같은 페이지를 쓰면 열어 둔 화면에 업데이트 배너가 상시 뜬다). 최근 10거래일이 비면 스스로 메운다 · 순매수가 비면 같은 날 시가총액을 대조군으로 물어 갈래를 가른다: 시총 전부 0 = KRX 가 휴장으로 답함(거래일에서 뺀다) · 시총은 옴 = 기준일이면 집계 대기(15분 고정 재시도, 최대 16회), 지난 날이면 그날만 늦추고, 3회 이상·첫 실패 뒤 12시간·더 나중 날짜가 지금 답할 때만(캐시면 그 날을 다시 묻는다, 2콜) "KRX 자료 없음" 카드(지난 거래일이 여럿 비면 그 주기에 순매수를 받은 날이 있거나 캐시된 가장 나중 날이 지금 답할 때만 계속 메우고, 아니면 원천 장애로 본다 · 그 카드·휴장 표식은 창 안에 있는 동안 24시간마다 다시 묻고, 오면 이웃 기록까지 제자리에서 다시 만든다 — 그 의무는 표식을 지우기 전에 상태에 저장하고, 못 만들면 옛 기록을 두고 그 재구성만 늦춘다) · 시총도 빔 = KRX 무응답(전체 백오프) · 시총 90% 미만은 굽지도 캐시하지도 않는다 · 이튿날 07:00 이후 한 번 더 받아 바뀐 종목 수를 기록 | KRX_ID/KRX_PW 없으면 수집 안 함(사유를 화면에) · 전체 실패 백오프 15분→최대 3시간 · 한 주기 KRX 호출 상한 24 · KRX 요청 기본 timeout (10, 60)초 · 봇·`--run` 은 파일 잠금으로 한 번에 하나 · 한 주기 기다림 상한 600초(넘으면 다음 주기는 수집을 건너뛰고 재생성만 — 화면이 "수집이 끝나지 않음" 을 말한다) · 진단 `python -m bot.daily_inst --why`(읽기 전용)·`--probe [날짜]`(받아 보기만) |
| Daily 기관매수 아침 알림 | 15분(같은 태스크 — 수집 뒤에 판정만, 보낼 때만 네트워크) | `_periodic_daily_inst` → `bot.daily_inst_alert.maybe_alert` | **KR 개장일(월~금) 아침** 08:00 KST 부터(사용자 2026-10-12 — 보통 장 전이지만 재확인 대기면 09:00 까지 · 봇이 늦게 뜨거나 전송을 다시 시도하면 12:00 까지 늦게 간다), 정규장이 끝난 마지막 KR 거래일(`kr_session.last_closed_session` = 직전 거래일) 기록을 채널(`CHANNEL_CHAT_IDS`)에 **한 번** 보낸다(월 아침 = 금 기록 · 주말·평일 휴장일 아침엔 안 보내고 다음 개장일 아침에 · 개장일 판정은 거래소 달력 — 없으면 안 보냄) — 대시보드 카드 형식 PNG(사용자 2026-10-13 — 시총 3구간 × 강도·전환·5일 연속 TOP 10 · 순위·빨간 값·1위 대비 막대 · 빈 칸 사유는 화면과 같은 문장) + 캡션 `기관 순매수 테이블 (YYYY.MM.DD 기준)`. 표는 대시보드와 같은 기록에서 온다. 이튿날 07:00 재확인 전 값이면 09:00 까지 기다리고, 그 뒤엔 저녁 값으로 보내며 캡션이 그렇게 말한다 · 보낸 날짜·채널은 `~/.tradingagents/daily_inst/alert.json` 에 영구 기록(채널마다 따로 — 받은 채널엔 두 번 안 보낸다 · 60일 보관) | 12:00 이 지나면 그날은 안 보낸다(밤에 봇이 다시 떠서 뒤늦게 쏘지 않게) · 실패는 보냄으로 안 적고 다음 주기에 다시(하루 6회) · 한글 폰트가 없거나 사진 보내기가 실패하면 같은 표를 글자로 · 한 번 180초 상한 · 진단 `python -m bot.daily_inst_alert --why`(읽기 전용)·`--preview [날짜]`(그림만, 안 보낸다) |
| 국가별 섹터 수집(섹터혼합·심리지도·섹터종목) | 15분(깨어 확인만 — 실제 수집은 시장마다 세션 마감 3시간 뒤 ~ 다음 세션 장전 거래 전 한 번) | `_periodic_world_sectors` → `bot.world_sectors.tick_and_render` | TradingView 스캐너로 한·미·일·대·중 전 종목 하루치(등락·거래대금·시총·FactSet 섹터/업종)를 받아 `~/.tradingagents/world_sectors/snap/` 에 원자료(gz 45일)·집계(120일)를 남기고 `sector_mix.html`·`sentiment_map.html`·`sector_stocks.html` 과 나라별 종목 JSON(`ws_{시장}.json`, 칸을 누를 때 받는다)을 **내용이 바뀔 때만** 다시 쓴다(다시 그리는 계산도 받음·실패·보유 목록 변화·나라별 상태 줄 변화가 있거나 60분이 지났을 때만 — 그 주의 하루치 원본을 나라마다 다시 읽기 때문) · 직전 세션과 값이 90% 넘게 같으면(원천이 아직 안 실음·달력에 없는 휴장) 굽지 않고 30분→3시간 다시 묻는다 · 원천 응답이 totalCount 의 98% 미만이면 일부만 받은 것으로 굽지 않는다 · 다음 세션 장전 거래(개장 90분 전 · 미국 프리마켓 04:00 ET)가 시작되면 그 세션은 다시 받을 수 없어 '수집 못 함'(창 내내 원천 값이 직전과 같았으면 '휴장 추정', 우리 실패로 놓쳤으면 감사 ❌)으로 남는다 · 섹터혼합 기준일은 다섯 나라가 다 받았거나 휴장이거나 창이 지나면 굳혀 180일 보관 · 섹터종목의 ETF 보유 상위 15종목(미국 State Street 일일 엑셀 · 한국 KRX ETF 구성종목)은 하루 한 번(실패하면 2시간마다 하루 4회까지 다시 묻고, 화면이 다음 시도 시각을 적는다 · 실패 기록엔 그 판 코드 지문 `CODE_SIG` 를 찍어, 배포로 `etf_holdings.py` 가 바뀌면 옛 판의 실패는 다음 주기에 곧바로 지금 코드로 다시 묻는다 — 화면·`--why`·감사는 ⏳ '이전 판 코드가 남긴 실패 기록', 그 파일이 놓인 지 약 62분(배포 창 + 첫 바퀴 + 수집 상한 + 주기 둘)이 지나도 그대로이거나 배포 창이 닫힌 뒤에도 옛 판이 실패를 쓰면 ❌ '봇이 옛 코드로 돌거나 갱신이 멈춤'(목록이 있는 ETF 도) · 다른 파일(한국 기준 거래일·상장 목록)을 고친 배포는 지문을 안 바꾼다) · 미국 엑셀이 0행이면 읽은 행 수와 버린 갈래(티커 없음·현금·비중 못 읽음)를 사유로 적는다 — `python -m bot.etf_holdings --probe [XLK …]`(받아 보기만)가 머리행·첫 행 원문을 찍는다 · 한국 KODEX 는 KRX 상장 목록(Daily 기관매수 시가총액 목록 재사용, 없으면 KRX 1콜)에 있는 코드만 종목으로 센다 | TradingView 는 비공식 엔드포인트(키 없음·15분 지연) · 실패는 시장마다 사유를 화면 상태 줄에 · KRX ETF 구성종목은 KRX_ID/KRX_PW 필요 · 봇·`--run` 은 파일 잠금으로 한 번에 하나 · 한 주기 기다림 상한 600초 · 진단 `python -m bot.world_sectors --why`(읽기 전용)·`--probe [시장]`(받아 보기만) |
| 보유종목 News 수집·Pros/Cons | 15분(깨어 확인만 — 실제 수집은 매일 07:00 KST 이후(15분 주기라 07:00~07:15 사이 시작 · 사용자 2026-10-15 08:00→07:00) 하루 한 번, AI 정리는 남은 종목만 이어서) | `_periodic_holdings_news` → `bot.holdings_news.tick_and_render` | 💼 자산 대시보드와 같은 보유 기록(`portfolio.json`)의 종목(ETF — 국내는 자산 기록 판정·미국은 NASDAQ Trader ETF 칸 — ·티커 미확인 제외, 화면이 이름을 적는다)마다 직전 집계 6시간 전부터(늦게 닿은 입력 — 이미 실린 건 뺀다, 최대 72시간) 뉴스를 모은다 — 국내 네이버 검색(키 없으면 구글 뉴스, 제목·요약에 그 이름이 낱말로 나온 기사만 · 영문 이름 종목은 DART 한글 이름으로) · 해외 Yahoo Finance 종목 뉴스(못 받거나 0건이면 구글 뉴스) · 텔레그램 'Noah의 RAG' 채널 글(`portfolio_watch` 가 남긴 수신함에서 이름·코드·티커가 낱말로 나온 글). 종목당 뉴스 4 · 텔레그램 4건, 네이버가 호스팅한 기사는 본문 앞부분을 AI 재료로만 읽는다(종목당 2 · 실행당 200, 화면·저장엔 안 싣는다). Gemini flash-lite 가 그 항목에 쓰인 사실만 근거로 Pros/Cons 각 3줄 — 근거 번호가 없거나 틀린 줄은 버린다. 한 주기 AI 40회 상한(남으면 다음 주기 — 직전 날 대기분도 이어서) · AI 일시 오류(429·5xx·시간 초과)는 실패로 세지 않고 다음 주기 · 같은 종목이 답을 받고도 3번 못 쓰면 그날은 뉴스만. `holdings_news.html` 은 내용이 바뀔 때만 쓴다(최신일만 본문 · 지난 날은 `hn_d_YYYY-MM-DD.html` 조각을 펼칠 때 불러온다 — 바뀐 조각만 쓰고 창 밖 조각은 지운다) · 비용은 usage.jsonl `subsystem=holdings_news`(비용 카드·`/usage` 버킷) · 렌더 **앞**에 `refresh_closes` 가 TradingView 하루치에 없는 보유(ETF·우선주·홍콩)의 Yahoo 일봉 종가를 받아 `closes.json` 에 둔다(필요한 종목·날짜만 · 있으면 안 묻는다 · 실패는 그 목표 세션 기준으로 30분부터 두 배씩 최대 8시간 · 판 종목 줄은 60일 뒤 버림) | AI 키(GOOGLE_API_KEY) 없으면 Pros/Cons 없이 뉴스만(화면이 그렇게 적는다) · 네이버 검색 키 없으면 국내도 구글 뉴스 · `/yfpause`·`/naverpause` 를 따른다 · 봇·`--run` 은 파일 잠금으로 한 번에 하나 · 한 주기 기다림 상한 1800초 · 진단 `python -m bot.holdings_news --why`(읽기 전용)·`--probe [티커…]`(원천만 — 이 보드 기록·AI 없음) |
| 종목명 옆 실시간 등락(국가별 종목 표 — 보유종목 News 는 2026-10-14 부터 장종료가 기준이라 종목 시세를 안 묻고 해외 보유가 있을 때 `?fx=1` 환율만 1시간 — 사용자 2026-10-14) | 화면을 연 동안 60초(받을 게 남았으면 5초) | `/api/live_pct?t=…` → `bot.live_pct.lookup` | 요청 경로는 메모리 표만 읽고(네트워크 0) 60초보다 낡은 티커만 백그라운드 스레드(동시 6)가 받는다 — 국내 네이버 · 대만 TWSE · 미·일·홍·중 네이버 해외(`chart_data` 와 같은 갈래). 한 요청 400티커 · 6시간 안 물은 티커는 지운다 | 못 받은 종목은 서버가 그린 값이 남는다 · 실패도 60초 기억 |
| 자정 대시보드 전체 재생성 | 매일 00:01 KST | `_periodic_dashboard_refresh` | index.html 등 일일 전면 재생성 | 없음 |
| 대시보드 감사 sweep | 매일 08:00 KST(월요일은 weekly 포함) | `_periodic_audit_sweep` → `bot.audit_sweep` | 등록된 감사(`AUDITS`)를 차례로 돌려 ❌ 가 있을 때만 결산 알림 — 2026-12-26 `🆕 새 화면 갱신 상태`(`bot.scripts.new_boards_audit`, daily) 등록: 2026-12 에 만든 화면 열다섯과 Claude 구독의 타이머·마지막 확인·자료가 와 있어야 할 달·화면 파일(원천·AI 호출 없음) · 2026-12-08 `🔌 외부 API 주소·키 상태`(`bot.scripts.endpoint_audit`, daily) 등록: 레포가 부르는 키 필요 원천(data.go.kr 금융위·관세청·국토부·청약홈·trade 수출입, DART·ECOS·FRED·EDINET·Finnhub·Alpha Vantage·네이버 오픈API·R-ONE·SEC)을 클라이언트 상수 주소로 한 번씩 물어 미등록·만료·주소 없음·한도·장애·키 미설정을 가르고, data.go.kr 이 '미등록'·404 면 `_V2`/`_V3` 버전 주소를 실호출해 새 주소를 적는다(수집이 자동 전환하는 클라이언트는 참고, 아니면 ❌ 코드 반영 필요) · 2026-11-11 `🩺 전 화면 경고 문구`(`bot.scripts.page_health_audit`, daily) 등록: 아카이브 루트의 생성 페이지 전부와 그 링크의 서버 렌더 화면(대시보드 서버에 직접 물음)이 스스로 적은 `저장분 (N일 전)`·`⚠️` 를 읽어, 저장분 96시간 이상은 그날 · 값이 빈 화면은 이튿날 · 그 밖의 경고는 나흘째에 ❌(이후 7일마다 한 번) — 새 화면은 등록 없이 덮인다 · 2026-10-04 `🧾 DART 못 물어본 곳 · 키 없음 사유`(`bot.scripts.dart_gap_audit`, daily) 등록: 운영 캐시(표 롤링·수주잔고) 실측 + API 키를 하나도 안 넘긴 격리 자식으로 실제 수집·렌더를 태워 #429 의 두 갈래가 운영 데이터에서도 서는지 잰다(#430) · 같은 날 `🏦 KIS 수급 응답 모양`(`bot.scripts.kis_flow_audit`, daily) 등록: KIS 수급 4종(투자자·신용·공매도·프로그램 일별)이 공식 샘플의 필드 이름으로 실제로 오는지 · 금액 단위가 응답의 항등식으로 잡히는지 · 순매수 = 매수 − 매도가 서는지(확정 행 최근 5행) · 최신 확정일이 마지막으로 끝난 거래일보다 몇 거래일 뒤인지(10거래일 이상이면 ❌ — 원천이 멈췄거나 옛 행을 고른다) · 코스닥 종목에 시장 분류 코드 J(제품이 쓰는 값)와 Q(옛 판)를 나란히 물어 원천이 어느 쪽을 받는지 — J 를 **거절**(rt_cd·4xx)했거나 답은 했는데 J 로는 현재가가 비었을 때만 ❌, 타임아웃·5xx 로 못 쟀으면 ⚠️ 판정 보류(#433 — 개발 샌드박스는 KIS 에 못 닿아 이 가정들을 운영에서만 잴 수 있다 · 08:00 장 전에 돌아 오늘 행은 못 본다) | 깨끗한 날은 무음 · 자식은 HOME·cwd 임시 디렉터리(운영 캐시를 안 읽고 안 쓴다) · 환경 허용 목록 · KIS 감사는 수급 캐시를 읽지도 쓰지도 않고 차단기도 거치지 않고 원천을 직접 묻는다(원천 호출 12회 — 코스피 종목 5 · 코스닥 종목 7(J·Q 대조 2 포함) · 토큰 캐시만 제품과 공유 · 요청은 제품의 빌더로) · 전송 실패가 2회 연속이면 남은 조회를 건너뛰고 몇 개를 건너뛰었는지와 **어느 조회부터** 실패했는지를 별도 절(`── 원천 장애`)의 ❌ 한 줄로 말한다(원천 장애 날 12번을 다 두드리지 않게 · 결산이 마지막 종목 절에 붙이지 않게) · 신용 두 시도(결제일자 오늘·빈값)는 제품이 실제로 쓰는 응답의 결함만 ❌ 로 남긴다 |

> **서버 기동 1회** — `bot.dashboard_server` 가 요청을 받기 전에 `_startup_cache_purge` 를 돈다(#430): `quote_cache`·`chart_cache` 에서 핸들러가 다시 열 수 없는 이름(옛 렌더러·payload 버전 · 옛 키 꼬리 규약)과 수명이 지나 서빙되지 않는 파일만 지우고(시세 FULL 은 stale 로 서빙하므로 남긴다), 공용 캐시 디렉터리의 DART 표·수주잔고는 이름을 짓는 모듈의 정리 함수(`dart_production.purge_dead_tables`·`dart_backlog.purge_dead_backlog`)가 그 수명으로만 가른다. 지운 수·남긴 수는 info, 지우지 못한 파일은 경고. 배포마다 대시보드가 재시작하므로(#423) 따로 타이머를 두지 않는다.

## systemd timer — bot/ (VM `~/stock`)

| Timer | 주기 | 실행 | 하는 일 |
|---|---|---|---|
| `dart-feed.timer` | 1분(OnUnitActiveSec) | `bot.dart_feed` | DART 공시 준실시간 수집(당일 3p 증분+시간당 4일 풀스캔) |
| `dart-feed-backlog.timer` | 30분(2026-12-26, 옛 5분 — 새 공시는 `dart-feed.timer` 가 1분마다 그대로) | `bot.dart_feed --backfill-pending` | 미파싱 항목 점진 백필 |
| `highlow-scan.timer` | 매시 00/15/30/45 | `bot.highlow_scan` | 52주 신고저 슬롯 스캔(봇 재배포와 무관하게 독립 프로세스) |
| `trend-precompute.timer` | 평일 16:30 KST | `bot.screener_precompute` | Minervini 추세템플릿(KR 시총상위) 캐시 워밍 |
| `daily-byte.timer` | 평일 19:00 KST | `bot.daily_kr_flow` | 한국 수급 Daily Byte |
| `daily-byte-weekly.timer` / `-us.timer` | 일 22:00 KST | `bot.daily_kr_weekly` / `bot.us_market_weekly` | 주간 요약(한/미) |
| `us-market-daily.timer` | 평일 08:00 KST | `bot.us_market_daily` | 미국 마감 시황판(2026-12-23 개편) |
| `supply-chain-tracker.timer` | 화·금 08:30 KST | `bot.supply_chain_tracker` | 전략 공급망·정책 통제 트래커 — 5개 버킷 키워드로 웹 검색(Claude 구독 먼저 → 못 쓰면 Gemini Pro) → 새 기록 누적(`~/.tradingagents/supply_chain/events.json`) → `supply_chain.html` + Daily Byte 목록 카드 + 채널 푸시 |
| `tw-revenue.timer` | 매달 1~12일 매시 12분 · 13일부터 하루 한 번 07:12 KST(2026-12-26) | `bot.tw_revenue --sync` | 🇹🇼 대만 월매출 — 회사별 새 발표(FinMind — 아직 안 낸 회사만, 공급망·큰 회사 먼저) + 거래소 공개 API 네 시장(한 달에 한 번 나오는 표, 하루 한 번 확인) + 과거 매출, 합쳐서 한 번에 240콜 → `tw_revenue.html`. 무료 · AI 0. 점검 `python -m bot.tw_revenue --check` |
| `expert-view.timer` | 월 07:00 KST(2027-01-04 부터 · 그 전은 2026-12-25 09:20, 12-31 목 07:00 한 번씩) | `bot.expert_view` | 👁️ 전문가뷰 — 전문가별 최근 31일 유튜브·뉴스·웹·13F 수집(`~/.tradingagents/expert_view/<key>.json`) → Claude 구독(`bot.claude_sub`, 안 되면 Gemini Pro) 종합 해설 → `expert_view.html` + 채널 푸시. 질문란은 대시보드 서버(`/api/expert_ask`)가 답한다(Claude 구독 먼저, 안 되면 Gemini). 진단 `--check`(저장 상태)·`--show`(정리·답 전문)·`--probe`(원천 응답, AI 0) |
| `cheongyak-byte.timer` | 평일 10·14시 KST | `bot.cheongyak_brief` | 청약 피드 — Claude 구독 먼저, 못 쓰면 Gemini |
| `realestate-byte.timer` | 금 09:00 KST | `bot.realestate_brief` | 부동산 주간 — Claude 구독 먼저, 못 쓰면 Gemini |
| `realestate-byte-monthly.timer` | 매월 1일 09:00 KST | `bot.realestate_monthly` | 부동산 월간 — Claude 구독 먼저, 못 쓰면 Gemini |
| `screener-gics-check.timer` | 분기(3/6/9/12월 5일 09:00) | `bot.screener_gics_check` | GICS 분류 정합성 점검 |
| `blog-watch.timer` | 30분 | `bot.blog_watch` | 감시 블로그 신규글 수집 |
| `reddit-insider-watch.timer` | 1분 | `bot.reddit_insider_watch` | 레딧 인사이더 감시 · `tg-poll-listener` 가 돌면 건너뜀(폴백) |
| `portfolio-watch.timer` | 10분(2026-12-26, 옛 2분) | `bot.portfolio_watch` | 업로드 포트폴리오 변동 감시 · 같은 'Noah의 RAG' 채널의 **글**을 🗞️ 보유종목 News 수신함(`~/.tradingagents/holdings_news/tg_inbox.jsonl`, 14일)에 남긴다 — 이미 받은 메시지만 쓰므로 텔레그램 요청 추가 0(처음 한 번만 최근 사흘 치를 거슬러 담는다) |
| `memory-cycle.timer` | 하루 한 번 08:00 KST | `bot.memory_cycle --sync` | 🔁 메모리 사이클 — 받아 둔 수출·대만 자료로 국면 판정 → `memory_cycle.html`. 회사 분기 실적만 주 1회 새로 받는다. 무료 · AI 0 |
| `consumer-find.timer` | 매주 금요일 07:45 KST(13:30 은 아침에 못 했을 때만) | `bot.consumer_trends --find` | 🛍️ 소비 트렌드 새 후보 찾기 — Claude 구독 한도만 쓰고, 막혀도 유료 AI 로 넘어가지 않는다 |
| `consumer-growth.timer` | 매일 08:30 KST(2026-12-26, 옛 하루 4번) | `bot.consumer_growth --sync` | 🛍️ 소비 트렌드 — UN Comtrade 월별 수입(21개국 × 164품목)으로 트렌드 57개 판정 + SEC·DART 원본의 부문 매출 → `consumer_growth.html`. 새로 나오거나 고쳐진 것만 받는다. 무료 · AI 0 |
| `humanoid.timer` | 매주 월 07:30 KST 전체 · 13:30 은 구독 한도로 못 한 AI 조사만(그때도 막히면 Gemini) | `bot.humanoid --sync` → `bot.ai_stack --sync` → `bot.agents --sync` | 🎂 AI 5단(다섯 층 + 빅테크 설비투자 → `ai_stack.html` · `ai_layer1~5.html`)과 🤖 휴머노이드 공급망 — 받아 둔 DART 공시에서 로봇 공급계약·해지 고르기 · 근거 원문 대조 · 회사 매출(DART·Yahoo·대만 월매출) → `humanoid.html`. 새 근거 찾기만 Claude 구독 한도 |
| `industry.timer` | 매일 07:30 KST 화면 · 화~일요일은 산업을 넷씩 조사(밀린 것까지 한 번에 6개까지, 13:30 은 구독 한도로 못 한 AI 조사만) | `bot.industry --sync` | 🏭 산업분석(`industry.html` · `ind_*.html`) — 산업마다 제품 마진(관세청 단가는 `trade-bot-export-flow` 가 `trade.unit_price --sync` 로 받아 둔다)·회사 매출과 영업이익률·공시·새 소식(Claude 구독, 산업마다 주 1회) · 끝나면 🧪 실험실(`lab.html`, 같은 자료를 3D 모형에)도 다시 그린다 |
| `first-fill.service` | 배포 때 한 번(타이머 없음 — `~/.tradingagents/first_fill.done` 이 있으면 시작하지 않는다) | `bot.scripts.fill_all` | 새로 만든 화면을 한 번에 채우기: 무료 자료 5종 → 지도 25개 AI 조사 → 소비 트렌드 새 후보. Claude 구독만 쓰고 한도가 차면 5시간 뒤 이음, 03~09시는 쉼 |
| `calls.timer` | 매일 14:20 KST | `bot.calls --sync` | 🎙️ 컨콜 — 관심·보유 미국 종목의 원문(Alpha Vantage 무료 하루 25건 중 17건까지, 8건은 화면에서 누를 몫) → 새 컨콜 하루 6건까지 정리 → 종목 화면 '컨콜' 탭 · `calls.html`. 키 `ALPHAVANTAGE_API_KEY` 가 없으면 아무것도 하지 않는다. 정리는 Claude 구독 한도, 막히면 Gemini Flash. 점검 `python -m bot.calls --check` |
| `earn-results.timer` | 매일 07:20·18:40 KST | `bot.earn_results --sync` | 📊 실적 발표 결과 — 미국 Finnhub(예상·실제) · 한국 DART 잠정실적 저장분 + WISEreport 예상 · 아시아 야후 → 발표 전후 종가(KRX 하루치 표·야후 일봉) → `earnings_results.html`·달력의 상회·하회·종목 화면 '실적' 탭 카드. AI 0. 점검 `python -m bot.earn_results --check` |
| `targets.timer` | 매일 07:40·12:10·18:50 KST | `bot.targets --sync` | 🎯 증권사 목표가 — 네이버 종목 리포트(메인 화면이 날마다 남긴 목록)와 야후 증권사별 의견 이력(메인·종목 화면이 받은 표 + 관심·보유 하루 한 번) → 같은 증권사의 앞 목표가와 견줌 → `targets.html`·종목 화면 '리서치' 탭 카드. AI 0. 점검 `python -m bot.targets --check` |
| `quarter-report.timer` | 매일 20:40 KST | `bot.quarter_report --sync` | 📑 분기실적분석 — 한국 DART 정기보고서(하루 6,000번까지, 시가총액 순 이어받기)·KRX 업종표 · 미국 SEC frames · 중국 공시 집계 · 일본·대만·홍콩·유럽 야후(260곳씩). AI 0 |
| `watchlist-check.timer` | 30분 | `bot.watchlist` | 조건 알림(기호 조건 + 한 문장 조건) 체크 → 이어서 자동 요약(`bot.data_digest` — 대만 월매출 발표·공급망 변화·한국 수출 확정치) |
| `stock-bot-update.timer` | 1분 | `deploy/auto-update.sh` | git 폴링 → 코드 변경 시 재배포(base 브랜치만 감시, **squash merge = 배포**) · 봇은 가져온 변경마다 재시작 · 대시보드·DAJU 리스너는 그 프로세스가 import 하는 코드(`bot/*.py` · `bot/scripts/`·`bot/screener_themes/` · `trade/*.py` · `trade/data/` · `TradingAgents/tradingagents/**`)가 바뀐 배포에서 재시작(#423 — 옛 조건은 대시보드 `bot/*.py` 뿐 · DAJU 는 **돌고 있을 때만**: 미설치·세션 미인증·중지 상태를 되살리지 않는다 · 재시작 뒤 3초에 살아 있는지 보고 아니면 알린다 · 실패 알림은 권한 부재/재시작 실패를 가른다(sudo 는 `LC_ALL=C` — 권한 문구가 번역되면 갈래가 틀어진다) · `deploy/` 가 바뀐 배포는 install.sh 를 부르고 출력은 `STOCK_INSTALL_LOG`(기본 `/tmp/stock-bot-install.log`)에 남긴다 · 재시작 사이의 알림은 백필이 없어 놓칠 수 있다 · 최근 30일 142배포 실측: 대시보드 114→136회 · DAJU 0→136회) · ⚠️ 이 스크립트를 바꾼 배포는 옛 판이 끝까지 처리한다(`trade-bot-update` 행과 같은 이유 — 유닛이 레포 안의 이 파일을 직접 실행하고 `git reset --hard` 가 파일을 새 inode 로 바꾼다). 새 판정은 그다음 배포부터다 |
| `stock-bot-watchdog.timer` | 1분 | `deploy/watchdog.sh` | 12분 무응답 시 봇 재시작(180초 polling-hang + `.busy` marker 이중 체크 — 무거운 작업은 `_busy_acquire`/`_busy_release` 필수) |

## systemd timer — trade/ (VM `~/stock-trade`, 독립 체크아웃)

| Timer | 주기 | 실행 | 하는 일 |
|---|---|---|---|
| `trade-bot-update.timer` | 1분 | `deploy/trade-auto-update.sh` | 같은 base 브랜치 추적, 독립 재배포 · 상시 프로세스는 자기가 import 하는 코드가 바뀐 배포에서 재시작한다(#411·#423 — 대시보드 = `trade/*.py`·`trade/scripts/*.py`·`trade/data/`(메모리 캐시)·`bot/*.py` · 나쁜양파·BeOn 리스너 = 자기 스크립트·`trade/scripts/__init__.py`·`trade/*.py`, bot 은 리스너 경로가 부르지 않아 조건 밖 · 옛 조건은 대시보드 `trade/*.py` 뿐 · BeOn 스크립트 한 파일뿐이라 #422 fix(`bot/dart_client`) 뒤 대시보드를 손으로 재시작했다) · 두 리스너는 **돌고 있을 때만** 재시작한다(미설치·세션 미인증·운영자 중지 상태를 되살리지 않는다 — NOAH DAJU 와 같은 가드) · 재시작한 형제 유닛이 3초 뒤 살아 있지 않으면 배포 알림에 그 이름을 적는다(trade-bot 자체가 죽은 실패 알림에도) · 형제·설치기 실패 알림은 권한 부재(sudoers 재설치 명령)와 명령 자체의 실패(원문)를 가른다(sudo 는 `LC_ALL=C`) · 설치기가 바꿀 게 없어도(SUMMARY 없음) 멈추지 않고 알림에도 안 붙인다 · 설치기(`install-trade-units.sh`)는 NOAH `install.sh` 와 **같은 sudoers 줄을 같은 순서로** 쓴다 — 옛 판은 자기 권한 줄을 빼고 덮어써, 한 번 돌고 나면 다음 유닛 변경 배포에서 설치기를 못 불렀다(#423 델타 리뷰 M②) · 폐포가 조건에 걸리는지 `tests/test_restart_closure_20260928.py` 가 소스에서 재고, 두 스크립트를 가짜 sudo·systemctl 로 실제로 돌려 재시작 집합을 대조한다(유닛은 `deploy/*.service` 에서 파생) · ⚠️ 조건은 폐포보다 넓다 — 최근 30일 base 142커밋 실측: 대시보드 재시작 32→130회(폐포를 바꾼 커밋 62) · BeOn 3→31회(4) · 나쁜양파 31회(14, 이번에 안 바뀜) — 리스너가 재시작하는 사이 올라온 글은 주기 sync 가 회수) · 운영 venv(`.backfill-venv`)를 Telethon 핀(`trade/scripts/requirements.txt`)에 맞춘다 — 마지막 성공 설치의 sha256 마커(`.backfill-venv/.trade-requirements.sha256`)가 지금 핀과 다르면 trade-bot·리스너 재시작 **전에** `pip install -r`(2026-10-04 · **상태** 기준이라 한 번 실패해도 다음 배포가 다시 시도한다 — 첫 판은 핀이 바뀐 배포에서만 돌아 실패가 영구 불일치가 됐다 · 최소 환경(`env -i` + HOME·PATH·프록시·`PIP_*`)으로 돌려 `.env` 토큰을 넘기지 않는다 · 상한 `TRADE_PIP_TIMEOUT_S`(기본 600초 — 이 유닛은 oneshot 이라 시작 타임아웃이 없다) · 실패해도 배포는 계속하고 알림(trade-bot 재시작 실패·비활성 알림 포함)이 사유(타임아웃 / 종료 코드)·ASCII 오류 꼬리·손으로 돌릴 명령을 적는다 · venv 가 없으면 핀이 바뀐 배포에서만 그렇게 적는다 · 깔면 리스너 조건에 핀 파일이 들어가 새 패키지를 다시 읽는다 · 옛 판은 핀을 git 으로만 옮겨 pip 를 사람이 돌려야 했다, #404·#432) · ⚠️ 이 스크립트를 바꾼 배포는 **옛 판이 끝까지 처리한다** — 유닛이 레포 안의 이 파일을 직접 실행하고 도중의 `git reset --hard` 가 파일을 새 inode 로 바꾸므로 돌고 있는 bash 는 옛 파일을 읽는다(샌드박스 git 으로 실측). 새 판정(재시작 규칙·pip)은 그다음 trade 배포부터다 |
| `trade-bot-watchdog.timer` | 1분 | `deploy/trade-watchdog.sh` | 무응답 재시작 |
| `trade-bot-customs-probe.timer` | 10분 | `trade.scripts.scan_customs --if-changed` | 관세청 변경 감지 스캔 |
| `trade-bot-prov-fetch.timer` | 월 1-3/11-13/21-23일 30분 | `trade.scripts.fetch_provisional` | 잠정치 수집(발표 몰린 기간 집중) |
| `trade-bot-daily-digest.timer` | 매일 00:03 KST | `trade.scripts.daily_digest` | 일일 다이제스트 |
| `trade-bot-jpx-codes.timer` | 6시간 점검(설치 3분 뒤 첫 실행) | `trade.scripts.build_jpx_codes --if-stale` | JPX 상장 코드→영문명 마스터(`~/.trade/jpx_codes.json`) — 혼합 보드 도쿄 딥링크의 신원 확인. 실제 다운로드는 주 1회·실패(또는 끝나지 못한 시도) 뒤 6시간 쉼·요청마다 총 30초 상한. dashboard-refresh 와 **분리**(시간 예산을 나눠 쓰지 않는다, #116) |
| `trade-bot-dart-revenue.timer` | 매월 18일 05:00 KST | `trade.dart_revenue --refresh` | DART 매출 데이터 갱신 |
| `trade-bot-dart-reparse.timer` | 매일 04:30 KST | `trade.dart_revenue --reparse-stale --budget 1000` | 실패분 재파싱(예산 캡) |
| `trade-bot-catalog-guard.timer` | 매월 18일 09:00 KST | `trade.scripts.catalog_guard` | HS↔회사 매칭 카탈로그 정합성 가드 |
| `trade-bot-curation.timer` | 매월 1/11/15/21일 18:00 KST | `trade.scripts.curation_candidates` | 큐레이션 후보 생성(운영자 확인 대기) |
| `trade-bot-badonion-sync.timer` | 6시간 | `trade/scripts/backfill_badonion.py` | 배도니언 소스 백필 동기화 — 기본 최근 3일. 관련성 필터(= 레지스트리 파서) 코드 지문이 마지막 성공 기록과 다르면 **40일 1회**(파서가 생기기 전에 리스너가 버린 캡션 회수, #403) · 기록 `~/.trade/badonion_sync_state.json` · 포워드가 일부 실패하거나 도중에 중단되면 기록 대신 재시도 표식을 남기고 다음 자동 동기화가 최근 40일을 다시 훑는다(지문이 이미 기록돼 있어도) — 자동 회수는 연속 실패로 끊지 않고 끝까지 시도하며, 도중 중단은 **긴 FloodWait·실행 예산 소진만** 표식만 남기고 안 센다(기다리면 풀린다 · 남은 유닛은 다음 동기화가 잇는다) · 센 실행 3회째엔 기록하고 **실패한** 원본 msg id 와 **중단으로 시도 못 한** id 를 갈라 사람이 돌릴 명령과 함께 경고·알림으로 · 중단·완료 알림은 이 판정을 붙여 한 번 간다 · 프로세스가 죽은 실행은 셈도 표식도 남기지 않는다 · 자동 회수는 100유닛 상한 · 포워드할 유닛은 머리·소스 이름을 로그로 찍는다 · 캡션 하나가 **어디로** 갔는지는 `--dry-run --since YYYY-MM-DD --find TEXT`(원문·마크다운, 대소문자 무시 — `--since` 없으면 기본 창(평소 3일)만 본다), **왜** 버려졌는지는 그 출력이 찍는 `diagnose_badonion --grep` · dry-run 류는 라이브 세션이 있으면 그 복사본으로 접속해 타이머와 잠금 경합하지 않고(없거나 복사가 실패하면 라이브 경로 + 경고 · 인증이 풀린 복사본엔 로그인하지 않고 멈춘다), 후보 상한에서도 멈추지 않으며, 시작 실패도 폰에 알리지 않는다(타이머 장애로 읽힌다) · 클라이언트는 세션 형식 가드를 거친다(#404 — 못 읽는 형식이면 생성 전에 멈추고 깔 판을 알린다 · 운영 세션을 새 형식으로 올리는 것은 운영 venv(`.backfill-venv`)가 고정판일 때만 — 다른 인터프리터는 판이 같아도 막고, 형식을 못 잰 운영 세션도 막는다. 고정판 = `trade/scripts/requirements.txt` — 핀이 바뀐 배포가 운영 venv 에 깐다(2026-10-04 부터, `trade-bot-update` 행)) · 유닛이 실행 예산 `TRADE_SYNC_DEADLINE_S=540`(< `TimeoutStartSec=600`, 회귀가 대조)을 넘겨 systemd 타임아웃 **전에** 알림과 함께 끝낸다 — FloodWait 대기가 남은 예산을 넘으면 기다리지 않고 '긴 FloodWait' 중단 · 훑기는 글마다, 포워드는 유닛마다 남은 예산을 다시 봐 바닥나면 '실행 예산 소진' 중단 · telethon 이 혼자 자는 짧은 FloodWait 의 상한도 남은 예산에 맞춘다(둘 다 알림 · 재시도 미산정 — 옛 판은 `TRADE_MAX_FLOOD_WAIT_S`(600초)까지 기다리다 systemd 에 **알림 없이** 죽었다, #432 · BeOn 동기화도 같은 규약) · 재게시 글(나쁜양파가 다른 채널에서 퍼 온 글)은 포워드 **전에** (원래 채널, 원래 글번호)를 `~/.trade/relay_origins.json` 에 보증한다(#411 — 봇은 원래 출처로 받으므로 보증이 없으면 버린다 · 보증을 못 쓰면 그 유닛은 포워드하지 않고 완료 알림이 삭제·포워드 실패와 **갈라** 센다 · `to-forward`·`find` 줄이 원래 출처를 찍는다) |
| `trade-bot-dashboard-refresh.timer` | 10분(2026-12-26, 옛 5분) | `ingest_inbox`→`purge_ignored`→`fetch_provisional --if-stale`→`build_krx_codes --if-stale`→`fetch_quotes`→`trade.dashboard`→`resolve_check --if-due` | **inbox.jsonl → DB → 화면**. 나쁜양파/BeOn 데이터가 대시보드에 오르는 유일한 경로 |
| `trade-bot-unstored-check.timer` | 매일 00:00 KST | `trade.scripts.unstored_check` | 캡션이 store 에 안 들어간 건 감지 → 텔레그램(성공 시 무음) |
| `trade-bot-health.timer` | 1시간 | `trade.scripts.health_check` | **수신 누락**(BeOn 사이클 갭 알림은 2026-11-29 은퇴 — 원천이 발표를 멈춤, 사용자 요청)(#406 — 릴레이 유닛 저널의 `forwarded N` 과 trade-bot 저널의 받음(`ingested` + 출처 게이트 버림)을 최근 2시간 대조해(봇 저널은 30분 앞부터) 보낸 만큼 못 받았거나 **릴레이 원천의** 글을 게이트에서 버렸거나 채널 글을 처리하다 **예외로 놓쳤으면**(수신 줄 없는 번호 — 수와 무관한 직접 증거, 2차 리뷰 H1) 알림 · 릴레이가 **보증한** 재게시 글을 보증 뒤에 버린 것도 알린다(#411 — 보증 기록 `~/.trade/relay_origins.json` 을 봇과 같은 데이터 디렉터리에서 읽는다 · 처방은 .env 가 아니라 보증 기록·데이터 디렉터리) · 보증 없는 다른 출처 포워드의 버림은 무음(BeOn 이 되포워드한 남의 글이 대부분 — ⚠️ 그래서 보증하기 **전의** 판이 포워드한 재게시 글의 버림은 알림엔 안 잡힌다, 진단 메모가 출처·건수와 가르는 명령을 적는다 · 3차 리뷰 M2) · 같은 **사실**은 한 번(**전달된** 알림의 포워드 사건·버림·예외 신원만 `~/.trade/.health-markers/delivery-alerted.json` 에 적는다 — 전달 실패는 다음 실행이 다시 알린다, 3차 리뷰 M4 · 다음 실행은 아직 안 알린 사건만 대조 — 끊김이 이어지면 새로 빠진 포워드만 알린다 · 2일 지난 기록은 지운다, 2차 리뷰 L4) · 저널을 못 읽으면 판정 불가 경고 로그만) — 원인 가르기는 `cd ~/stock-trade && .venv/bin/python -m trade.bot_health`(읽기 전용 · getUpdates 안 부름 · 토큰 안 찍음) |
| `trade-bot-customs-fetch.timer` | 4×/일(UTC 00:30·04:30·08:30·16:30) | `fetch_customs`→`customs_alert`→`scan_customs`→`industry_report --store`→`refresh_signals`→`fetch_provisional`→`trade.dashboard` | 관세청 확정치 수집·급변 스캔·산업 집계 · `customs_alert` 는 HS부호 참조 파일(`~/.trade/hs_codes.xlsx`)이 공공데이터포털 15049722 페이지가 이름에 적는 최신 개정판(`관세청_HS부호_YYYYMMDD`)보다 앞선 판일 때만 운영자 DM(파일이 바뀌면 그때의 포털 최신판으로 기록 · 포털을 못 읽으면 1월 1일 달력 기준이고 사유를 적는다 · 30일 안 재알림 없음) — 판정만 보기 `python -m trade.scripts.customs_alert --hs-check`(읽기 전용) |
| `trade-bot-export-flow.timer` | 하루 3회 KST 10:20·14:20·18:20(설치 2분 뒤 첫 실행) | `trade.export_flow --sync`→`trade.unit_price --sync`(🏭 산업분석 단가)→`trade.factory_sites --sync`→`trade.export_flow_page` | 🌏 한국 수출 — 관세청 품목·나라·시군구 확정치(새 달이 나온 날과 모자란 것만) + 상장사 공장 위치(DART 사업보고서). 점검 `python -m trade.export_flow --check` · 회사 하나 `python -m trade.factory_sites --why 삼양식품` |
| `trade-bot-backup.timer` | 매일 03:00 KST | `trade/scripts/backup_store.sh` | store.db 일일 스냅샷 |
| `trade-bot-dashboard-audit.timer` | 매일 08:10 KST | `trade.scripts.dashboard_audit --notify` | 대시보드 표면 감사 + 유닛 드리프트 점검 → 텔레그램 |

## 상시구동 리스너 (Telethon userbot, timer 아님 — Restart=on-failure 데몬)

> 2026-08-02 감사에서 발견: 아래 5개 중 `daju-listener` 는 이번 세션에 추가하며
> 이 표 갱신을 빠뜨렸고(자동화 원칙 위반), `trade-bot-beon-listener` +
> `trade-bot-beon-sync.{service,timer}` 는 코드(`daily_digest.py`·
> `listen_beon.py`·`trade-auto-update.sh`)가 전부 이름으로 참조하는데도
> **`deploy/` 에 파일 자체가 없었다**(VM 에 수동 설치만 되고 repo 미반영 추정).
> 형제 유닛(badonion) 패턴으로 재구성했으나, VM 실제 유닛과 대조 확인 필요
> (`systemctl cat trade-bot-beon-listener`).
>
> **2026-08-21 같은 사고 재발** — VM 에서 도는데 `deploy/` 에 없던 유닛이
> **5쌍** 더 있었다: `dashboard-refresh`·`unstored-check`·`health`·
> `customs-fetch`·`backup`. 그중 `dashboard-refresh` 는 inbox→DB→화면의
> **유일한 경로**이고 `unstored-check` 는 그게 멈춘 걸 알려줄 안전망이라,
> `install-trade-units.sh` 로 VM 을 재구축하면 데이터가 조용히 안 오르고
> 그 사실도 안 알려지는 상태가 된다. VM 실물(`systemctl cat`)을 그대로
> 복제해 위 표에 등재했다.
> 재발 방지는 규율이 아니라 **자동 점검**이다 —
> `trade.scripts.unit_drift_check` 가 `dashboard-audit` 틱마다 VM 유닛과
> `deploy/` 를 대조해 한쪽에만 있는 걸 보고한다.

| 서비스 | 소스 | 하는 일 | Kill-switch |
|---|---|---|---|
| `daju-listener.service` | `bot.daju_watch` | DAJU(다주) 실적 예정 알림 실시간 포워드 → 블로그 대시보드 아카이브 · 배포: `deploy/auto-update.sh` 가 상시 코드 변경 시 **돌고 있을 때만** 재시작하고 3초 뒤 살아 있는지 본다(#423 — 옛 판은 배포가 한 번도 재시작하지 않아 파서·블로그 렌더러가 옛 코드였다) | 세션 미인증(exit 78) → RestartPreventExitStatus 로 hot-loop 방지 |
| `tg-poll-listener.service` | `bot.tg_poll_listener` | 레딧(1분)·자산(10분) 수집을 **한 번 접속한 채로** 같은 연결로 돈다(2026-12-23 — 옛 oneshot 이 매번 접속·인증하던 것 대체). `reddit-insider-watch`·`portfolio-watch` 타이머는 유지: 유닛 `ExecCondition` 이 리스너가 active 면 건너뛰고 멈추면 이어받는다. 15분간 수집 성공이 없으면 exit 1 → 재시작. 배포: 돌고 있을 때만 재시작 | 세션 미인증·키 없음(exit 78) → RestartPreventExitStatus, 타이머가 이어받음 |
| `trade-bot-beon-listener.service` | `trade.scripts.listen_beon` | BeOn_BeClear(대만·중국·일본 수출통계) 실시간 forward | 위와 동일 패턴 + 세션 형식 불일치도 알리고 exit 78(#404) |
| `trade-bot-beon-sync.timer`(2h) | `trade.scripts.backfill_beon` | 리스너 다운타임 안전망(--lookback-days 2 기본) | 없음(idempotent 재스캔) · 세션 형식 불일치는 생성 전에 멈추고 알린다(#404) · 실행 예산(`TRADE_SYNC_DEADLINE_S`) 안에서 알림과 함께 끝낸다 — 넘길 FloodWait 은 기다리지 않고, 훑기·포워드 모두 글·유닛마다 예산을 다시 보며, telethon 자동 대기 상한도 남은 예산에 맞춘다(#432) |
| `trade-bot-badonion-listener.service` | `trade.scripts.listen_badonion` | 나쁜양파(태국·말련·필리핀·멕시코 등) 실시간 forward — 재게시 글은 큐에 넣기 **전에** 원래 출처를 보증(#411 · 못 쓰면 큐에 안 넣고 알림 — 같은 사유는 **전달이 확인되면** 프로세스당 한 번, 못 간 알림은 10분 뒤 같은 사유가 다시 나면 다시 — → 주기 sync 가 회수) | 세션 미인증·세션 형식 불일치(exit 78, #404) |
| `trade-bot-badonion-sync.timer`(6h) | `trade/scripts/backfill_badonion.py` | 위 안전망 + 파서 배포 뒤 40일 회수(#403) | 없음(성공해야 기록 — 시작 실패·상한 중단이면 다음 틱이 다시 넓게 훑는다 · 포워드 일부 실패나 도중 중단은 재시도 표식으로 다시 훑고 센 실행 3회째엔 기록 + 실패·미시도 id·수동 명령 알림 — 자동 회수는 연속 실패로 끊지 않고, 긴 FloodWait·실행 예산 소진 중단·죽은 실행은 안 센다 · 예산을 넘길 FloodWait 은 긴 FloodWait 중단, 예산이 바닥나면 예산 소진 중단, #432) · 세션 형식 불일치는 생성 전에 멈추고 알린다(#404) |

## 자동화가 **아닌** 것 — 회귀가 방아쇠인 도구 (2026-09-12)

| 도구 | 무엇 | 방아쇠 | 왜 타이머가 아닌가 |
|---|---|---|---|
| `bot/scripts/claude_md_fold.py` (`make fold`) | CLAUDE.md 오래된 실수 항목의 **과거 사건 보고**를 CLAUDE_REFERENCE.md 로 옮긴다(규칙 문장은 원문 그대로 남음) | `make test` 의 `test_old_entries_are_folded_not_left_to_grow`(접을 차례 20개 초과 시 실패) · 예산 가드(330,000자) | 무인 실행이 **지시서를 스스로 고쳐 커밋**하게 두면 안 된다 — 리뷰 없는 규칙 변경이 된다. 사람이 `--apply` 하고 회귀가 계약을 본다 |

⚠️ 이 도구는 **예산 문제를 풀지 못한다**(실측): 안전한 접기의 절감은 −3,028자이고
증가율은 ≈6,500자/일이다. 접기는 옛 항목의 서사를 걷어낼 뿐이고 증가의 주동력은
매일 들어오는 새 항목이다 — 상한이 다시 걸리면 상한을 올릴 게 아니라 **새 항목
크기 정책**을 사용자에게 물어야 한다(그 판단이 `tests/test_docs_consistency.py`
예산 가드 독스트링에 적혀 있다).

## 원칙 위반 시 재설계 규칙
운영자가 같은 명령을 두 번 이상 반복 실행해야 하는 fix 는 잘못된 fix — 우선순위
in-process scheduler > systemd timer > cron > (일회성만) 수동. 새 반복작업 추가 = 이 표에
한 줄 + 실제 자동화 메커니즘 구현이 같은 커밋.

- **수주잔고 파서 리뷰** (`_periodic_backlog_review`, telegram_bot) — 격주 금요일 16:00 KST. `dart_backlog._MISS_LOG` 에 쌓인 '파서가 값을 못 낸 사유'를 요약해 텔레그램 발송. **새 미스가 없으면 무음**(격주 무음 알림은 곧 무시된다). 격주 판정은 ISO 주차 짝수 + 금요일 + 16시 — 상태 파일 없이 시각만으로 결정돼 봇 재시작에 흔들리지 않는다. 수신자는 DART 공시알림 chat_id 재사용.
