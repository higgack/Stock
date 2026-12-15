# Alpha-lab 연구 로그 (사용자와 함께 데이터를 보는 칸)

사용자 2026-12-14: "내가 구축해논 여러 데이터를 보고 나 스스로만 생각하지 않고 너랑 같이
분석하며 Insight 를 얻고 싶은거야." — 종목분석과 무관하게, 레포가 쌓은 데이터로 질문에 답한다.
방법론은 morganstanley/MSML `projects/alpha-lab`(1b349ff)에서 빌렸고 패키지 자체는 쓰지 않는다.

## 진행 방식
1. 사용자 질문 → 2. 데이터로 잰다 → 3. 반증 시도(미래정보·누수·시간순서는 **맥락 없는 독립
Critic** 이 감사 · 표본·기준선) → 4. `insights.md` 에 질문·근거·한계·다음 질문을 번호로 남긴다.
표본이 적은 결과는 **FLAGGED** 로 적고 근거로 쓰지 않는다.

## 데이터 접근 (a) — VM 읽기 전용 스냅샷
1단계: 무엇이 몇 건·몇 달치 있는지 지도를 찍는다(값은 안 찍는다).
`cd ~/stock && .venv/bin/python -m bot.scripts.alpha_data_inventory | tee /tmp/alpha_inventory.txt`
2단계: 그 지도를 보고 내보낼 범위를 정해 스냅샷 경로를 만든다(개인 데이터 — 포트폴리오·가계부 — 제외).

## 개인 데이터 (사용자 2026-12-15 "개인데이터도 해줘")
포트폴리오·보유종목·가계부·모의투자도 분석 대상이다. ⚠️ 이 레포는 **공개**(GitHub visibility public, 2026-12-15 확인)라
개인 데이터의 **값·종목명·금액·결과**는 이 디렉터리나 커밋에 남기지 않는다 — 분석 결과는 대화로만 전달하고, 로그에는
"I-NNN 개인 데이터 분석 수행(결과 비공개)" 처럼 사실만 적는다. 연구 스크립트도 개인 값을 stdout 으로만 내고 파일로 쓰지 않는다.

## 이력 적재 (사용자 2026-12-15 "권장안 전부 진행")
덮어쓰기라 지금 값만 남던 표면을 봇이 1시간마다 VM 로컬 `~/.tradingagents/research_archive/` 에 날짜별로 떠 둔다
(`bot/research_archive.py`): 시총 랭킹 6축 · 테마/업종(일별) · 관세청 HS 히트맵(기준월별) · 주간 종목 스냅샷(주별) ·
자산 스냅샷(바뀔 때만 — 개인, 레포 밖). 확인: `cd ~/stock && .venv/bin/python -m bot.research_archive --check`.

## 캠페인: 언급 급증 → 이후 수익률 (사용자 2026-12-15)
thesis 봇의 `~/Thesis/data/alpha/mentions_daily.csv`·`coverage.csv`·`checks.json`(읽기만) × 내 유니버스(보유 ∪ 관심종목).
러너 `bot/alpha_mentions.py` — MSML alpha-lab 과 같은 파일 배치(`experiments.db`·`adapter/manifest.json`·
`playbook.md`·`output/04_milestone_NNN.md`)를 워크스페이스 `~/alpha_mentions` 에 쓴다(thesis 대시보드가 읽는다). 자율
에이전트(`run.py`)는 쓰지 않는 결정적 러너이고, 봇이 하루 한 번 돌린다. Critic 체크리스트 C1~C7 은 러너 docstring 과
`critic_checks` 에 있다. 확인: `cd ~/stock && .venv/bin/python -m bot.alpha_mentions check`.
유니버스는 **보유**·**관심**을 나눠 돈다(사용자 2026-12-15) — 실험 7개 × 2 = 14행. 보유는 매수일 기록이 없어 사후 유니버스(낙관 편향),
관심은 편입일(saved_date) 이후 날만 쓴다. 둘 다인 종목은 양쪽에 들어간다.

## 이벤트 스터디 캠페인 (사용자 2026-12-15 "1에서 6까지")
`bot/alpha_events.py` — 공통 엔진(다음 거래일 시가 진입 · 시장 지수 대비 · 날짜 단위 t · 왕복 비용 · 유의 = |t|≥3·날짜≥30·기간 일관) +
캠페인 레지스트리. 결과는 `~/alpha_campaigns/<이름>/`(MSML 배치). ① `dart_events` — DART 공시 🔥 톤·분류별. ② `research_targets` — 같은 증권사 직전 목표가 대비 상향·하향. ③ `kg_propagation` — thesis KG(`~/Thesis/data/kg.db`, 읽기 전용)로 엮인 유니버스 종목이 ±5% 움직인 뒤 전파(그날까지 알려진 관계만).
④ `inst_persistence` — Daily 기관매수 기록의 강도·전환·5일 연속 TOP 10(구간별·전체) vs 대조군 순매도 강도 하위 10(원자료가 남은 최근 45일만).
⑤ `mention_contrarian` — 사전등록 2026-12-15: 언급 수준·신규 연결 단면 상위 10% 는 음(−), 하위 10% 는 양(+). 등록 전 자료는 가설을 낳은 탐색 표본이라 판정은 "확인(등록 후)" 묶음으로만 합니다.
⑥ `export_yoy` — 나쁜양파 종목별 수출(`~/.trade/kr_stock.db`, 읽기 전용). 사건일 = 게시 시각(KST, 시장이 처음 안 날). 묶음 = YoY ≥ +20% / 0~+20% / < 0 + 전체. 월 1건이라 표본이 느리게 쌓입니다(FLAGGED 가 정상).

**판정 기준(2026-12-16)**: 묶음의 유의는 "시장 대비" 가 아니라 **"전체 대비"**(같은 날 그 캠페인의 모든 사건 평균을 뺀 값)로 판정합니다. 첫 VM 실행에서 20일 초과수익이 거의 모든 묶음에서 +3~7% 라 묶음과 무관한 치우침이 실려 있었습니다. 사건 하나는 ±50% 로 자르고(시세 오류 한 건이 평균을 +100% 로 만들었음), 시세는 `~/alpha_campaigns/_bars/` 에 저장해 요청 제한으로 못 받은 종목을 다음 실행이 먼저 이어 받습니다.
