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

## 캠페인: 언급 급증 → 이후 수익률 (`mentions/`, 사용자 2026-12-15)
thesis 봇의 `~/Thesis/data/alpha/{mentions_daily,coverage}.csv`(읽기만)를 관심종목 유니버스에
매핑해 MSML alpha-lab 워크스페이스 `~/alpha_mentions` 를 준비한다. 결과는 thesis 대시보드가 읽는다
(alpha-lab `serve.py` 에는 연결하지 않는다).
1. 준비(입력이 없으면 adapter·config·유니버스까지만, 생기면 다시):
   `cd ~/stock && .venv/bin/python research/alpha_lab/mentions/prepare.py --alpha-lab-dir <…/MSML/projects/alpha-lab>`
2. 수동 별칭: `~/alpha_mentions/mapping/manual_aliases.csv` (entity,ticker — ticker `-` 는 버림),
   못 맞춘 상위는 `mapping/unmatched_top.csv`. 고친 뒤 1 을 다시.
3. 실행: `cd <…/MSML/projects/alpha-lab> && python run.py --config ~/alpha_mentions/campaign_config.json --workspace ~/alpha_mentions`
규칙(t+1 시가 진입 · gap/low=NaN · before 제외 · 학습구간만 fit · 기간분할 유지)은
`mentions/adapter/phase2_critic.md`·`domain_knowledge.md` 에 있고, 패널이 앞의 둘을 미리 지킨다.
