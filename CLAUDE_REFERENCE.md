# NOAH Stock Bot — 상세 레퍼런스 / 이력 (full archive)

> 활성 행동 규칙 요약은 **CLAUDE.md**. 이 파일은 기능 구현 로그·이력·상세 전량
> (원 CLAUDE.md 전문 보존, 2026-06-20 분리). 해당 영역 작업 전 관련 섹션 확인.

---

# NOAH Stock Bot — Project Notes for Claude

Operational rules for working in this repo. Apply to **every subproject** in
this repo (currently: `bot/` NOAH stock-bot, `trade/` Korea import/export bot).

## ⛔ trade/ (한국 수출입 봇) — 단일 브랜치 통합 (2026-06-11)

`trade/` 풀 코드는 **이 브랜치(메인 deploy, xqYf7)** 에서 관리한다. 옛
`claude/export-import-dashboard-zQsi2` 브랜치는 은퇴(전환 포인터 커밋만
남김 — 거기에 새 작업 금지). 운영 구조:
- VM 은 체크아웃 2개: `~/stock`(NOAH 봇) + `~/stock-trade`(trade 봇,
  자기 venv) — **둘 다 같은 repo·같은 브랜치(xqYf7)** 를 추적.
- trade 배포: `~/stock-trade/deploy/trade-auto-update.sh`(1분 폴링)가
  xqYf7 을 reset --hard 후 `trade/` 변경 시 trade-bot 재시작, trade-bot
  유닛 변경 시 `install-trade-units.sh` 자동 설치. NOAH 쪽 auto-update
  와 독립(서로 다른 체크아웃·서비스).
- trade 작업도 이 세션 플로우 그대로: gifted-bell 에서 수정 → PR →
  xqYf7 merge → 1분 내 양 봇 각자 배포. trade/ 변경 commit 도 본
  CLAUDE.md 규칙(검증·커밋 게이트) 동일 적용.

## Default workflow — 배치 적재 (사용자 정책 2026-06-12, 옛 review-first 대체)

사용자 시간 절약이 목적: "한꺼번에 니가 처리하는동안 내가 다른일하고,
너 처리하면 최종으로 보고". 요청은 묶어서 처리한다.

1. **평소 = 적재 모드**: 사용자가 명시적으로 커밋/배포/푸쉬라고 하지
   않으면, 요청을 **구현·검증까지 하되 배포(merge)는 안 한다**. 무리가
   없는 한 계속 쌓는다. **매 답변 끝에 `📦 누적: N개 파일` 표시**
   (N = base 브랜치 대비 미배포 변경 파일 수, `git diff --name-only
   origin/<base>` 기준).
2. **중간 응답 최소화**: 적재 확인 1~2줄 + 📦 카운트만. 요청마다 긴
   보고 금지 — 사용자를 기다리게 하지 말 것. 질문/리뷰만 있는 요청
   (코드 변경 없음)은 답변만 하고 적재 카운트 무변동.
3. **적재 내구성**: 컨테이너가 휘발성이므로 적재분은 dev 브랜치에
   `[배치 보류 — merge 금지]` prefix 커밋으로 체크포인트 + push 한다.
   merge 전엔 VM 에 절대 도달하지 않으므로 사용자 관점 '아직 커밋 안 된
   누적'과 동일하고, squash merge 가 어차피 1커밋으로 합친다. draft PR
   은 '[배치 보류]' 제목으로 보관 (auto-update 는 base 만 감시).
4. **"커밋해/푸시해/배포해" 한마디 = 일괄 flush**: 검증(syntax+회귀)
   → **배포 전 셀프 리뷰(아래 Pre-commit §7 — diff 재독·시그니처/
   타임존 가정 검증·배선 E2E·진입점 스모크)**
   → 잔여 작업 커밋 → PR 제목/본문 최종화 + ready → **squash merge
   1회** → 자동배포 → **최종 통합 보고** (변경/적용사항 표 + 사용자가
   화면에서 확인할 체크포인트 + `📦 누적: 0개`). merge 까지가 배포다
   (사용자 정책 2026-06-08) — draft 만 열어두고 멈추지 말고, "merge
   할까요?" 되묻지 말 것. VM auto-update 는 merge 된 base 브랜치만 감시.
5. **즉시 배포 예외 (무리가 없는 한의 경계)**: 라이브 장애(봇 다운·
   watchdog 재시작 루프·대시보드 500 등)는 그 fix 만 최소 분리해 즉시
   merge 판단 가능. 적재가 너무 커져 충돌·검증 부담이 생기면 중간
   flush 를 제안.
6. 변경은 항상 **generalized universal rule** (ticker-specific·one-off
   패치 금지 — 아래 UNIVERSAL CHANGES ONLY 섹션).

## ⛔ 과거 실수 기록 — 반복 금지 (사용자 정책 2026-06-08)

**모든 세션에서 이 섹션을 먼저 읽고 같은 실수 반복하지 말 것.**

1. **배포 = merge까지 (2026-06-08)**: draft PR 만 열고 멈추면 VM
   auto-update 가 감지 못함. PR ready → merge → auto-update 1분 내
   배포. "배포했습니다" 라고 말하기 전에 merge 확인 필수.
2. **watchdog 연동 확인 (2026-06-08)**: `deploy/watchdog.sh` 가
   `"bot starting"` 로그를 180초 윈도에서 찾아 startup skip 판단.
   startup 에 무거운 작업(dashboard regen 3-5분)을 추가하면 이 로그
   **이전에** 찍혀야 watchdog 이 false-restart 안 함. 봇 startup
   경로 변경 시 반드시 watchdog 시나리오 검증.
3. **URL 템플릿 이중 prefix (2026-06-08)**: `_SUBS_URL` 에 이미
   `CIK{cik}` 가 있는데 호출부에서 `f"CIK{cik}"` 로 또 붙여
   `CIKCIK...` 404. 템플릿 변수에 prefix 가 있는지 항상 확인.
4. **auto-update 브랜치 (2026-06-08)**: `auto-update.sh` 가 감시하는
   브랜치(`claude/stock-trading-automation-xqYf7`)에 merge 해야 배포.
   다른 브랜치에 push 하고 "배포됐다" 하면 안 됨.
5. **.env 오타 (2026-06-08)**: 사용자가 준 키를 등록할 때 오타(한글
   자모 `ㅋ` 혼입) 가능. 등록 후 `grep` 으로 확인 코드 항상 제공.
6. **봇 restart loop 중 알림 불가 (2026-06-08)**: watchdog 가 봇을
   반복 재시작하면 auto-update 알림도 안 옴 — 봇이 polling 못 하니까.
   이 상태에선 사용자에게 VM 수동 restart 안내 필요.
7. **텔레그램 HTML escape 누락 (2026-06-08)**: `부채비율<200` 의
   `<200` 이 텔레그램 HTML 파서에서 태그로 오인 → BadRequest.
   `parse_mode=HTML` 로 보내는 텍스트에 사용자 입력/조건식의
   `<`/`>` 가 포함되면 반드시 `&lt;`/`&gt;` escape 필수.
8. **f-string `{{` + `.replace` 불일치 (2026-06-08)**: f-string 안의
   `{{cards}}` 는 `{cards}` 로 변환됨. `.replace("{{cards}}", val)`
   은 이중 브레이스를 찾아 매칭 실패 → 리터럴 `{cards}` 노출.
   `.replace("{cards}", val)` 이어야 함.
9. **알림 '신규' 판정은 영구 seen-set 필수 (2026-06-11)**: #19 리스크
   알림이 휘발성 큐 파일 기준 '신규' 판정 → 봇 재시작(배포·watchdog·
   자정)마다 같은 알림 통째 재발송. 알림류는 반드시 영구 seen-set +
   첫 활성화 seed(blog/reddit watcher 패턴) + 날짜 가드. 또한 전 종목
   무차별 푸시는 스팸 — 알림은 관심종목 등 타겟 한정이 기본.
10. **전역 표기·연결 정책은 새 표면에 '자동' 적용 (2026-06-11, 사용자
   "미칠것 같아")**: (a) **모든 시간 표기 = 한국시간, 명시적 UTC+9 로
   계산** — `time.localtime()`/`fromtimestamp()` 등 서버 로컬타임 의존
   금지(우연히 맞는 것 ≠ 보장). (b) **데이터 위젯/페이지엔 '실제 적용
   시각 · 소스' 라벨** (캐시 mtime 또는 산출 시각 — 렌더 시각 아님).
   (c) **명령어 = 텔레그램·대시보드 단일 레지스트리**. 새 위젯·페이지·
   명령 추가 시 사용자가 말 안 해도 기본 적용 — 표면마다 반복 지적하게
   만든 것이 이날 최대 불만. 신규 surface 체크리스트: KST 명시? ts·소스
   라벨? 레지스트리 등록? help·대시보드 동기?
11. **'배포 완료' ≠ '사용자 화면에서 보임' (2026-06-11)**: 신고저 전량
   페이지네이션을 배포하고도 Finviz 1차가 죽어 폴백(S&P500 9/10)만
   보였고, 백필을 배포하고도 시총워밍 45초 예산·enrich 3일 윈도에 걸려
   카드가 비어 보였음. 기능 배포 보고 시 (a) 사용자가 화면에서 확인할
   체크포인트(출처 라벨·카운트·기준시각)를 함께 제시, (b) 화면이 기대와
   다르면 "배포됐다"로 끝내지 말고 소스→캐시→예산/윈도→렌더 전 경로를
   실데이터로 추적해 끊긴 지점을 특정해 보고. 부분 성공 단서(업종은
   Finviz 성공 vs 신고저만 실패)를 교차하면 원인이 좁혀진다.
12. **추측 보고 금지 + 재요청 프로토콜 (2026-06-12, 트레이드 히트맵
   '하루종일' — 사용자 "미칠것 같아", 막대한 시간낭비)**: 히트맵 미표시를
   3번에 걸쳐 추측으로 답함 ("재시작되면 보일 것"→"캐시 자정에 풀릴
   것"→"백필 돌고 있을 것") — 실제로는 ①sudoers 부재로 재시작 silent-
   skip ②스캔 출력 DEVNULL 로 사망 무흔적 ③**분할기(fetch_chapter_
   range)가 구현·테스트 완비인데 호출부만 raw fetch_chapter 사용** (관세청
   1년 초과 거부 → ok=0 fail=97 → 히트맵 영구 empty). 영구 규칙:
   (a) **검증 불가능하면 단정 보고 금지** — "~일 겁니다" 대신 사용자에게
       **정확한 확인 명령 1블록**(journal grep·파일 stat·DB count)을 요청
       하고 그 출력으로 판정. 샌드박스에서 VM 은 안 보인다.
   (b) **같은 증상 재요청(2회+) = 추측 단계 종료 신호** — 즉시 가시성
       (로그 파일화·상태 라벨·silent-except 경고)을 심어 배포하고, 사용자
       확인 명령으로 근본 원인을 특정할 때까지 "됐다" 보고 금지.
   (c) **배선 E2E 확인**: 헬퍼/가드를 만들었으면 "구현됐나"가 아니라
       "**호출부가 실제로 그걸 타나**"를 grep 으로 확인 (분할기·재시작
       권한·킥 로그 전부 이 클래스). 테스트는 호출부 배선까지 가드.
   (d) silent-fail(DEVNULL·except-pass) 은 디버깅 비용 폭증의 근원 —
       새 background 작업/렌더 경로에 절대 금지.

13. **UI '안 됨' 디버깅은 접속 URL/렌더 환경부터 — 코드 추측 전 (2026-06-18,
   trade 보고서 위젯 '네트워크 오류' 8회 추측, 사용자 격분)**: 기업/전체 보고서
   위젯이 '네트워크 오류'인 걸 credentials·서버재시작·venv·라우트 등 **8번 코드로
   헛짚다**, 사용자가 준 **접속 URL 한 줄**(http://…:8081/<token>/trade/)이 근본을
   즉시 가리켰다 — NOAH(8081)가 trade(8765) 리버스 프록시인데 `_trade_upstream_url`
   이 `/api/*` 를 `8765/dashboard/api`(404)로 보냄(미디어만 ROOT였음). 교훈:
   (a) **UI 버그는 브라우저 접속 URL**(포트·프록시·토큰경로)을 **맨 먼저** 물어라.
       `curl localhost:PORT` 가 200/401 이어도 브라우저는 프록시로 다른 경로를 탄다 —
       서버 정상 ≠ 브라우저 정상. 프록시(8081→8765) 구조를 늦게 인지한 게 최대 낭비.
   (b) **콘솔 DOM 측정 ≠ 화면**: 미국 더보기 `shown:40` 을 보고 '정상'이라 단정했으나
       사용자 화면은 여전 10. DOM 상태와 실제 렌더(스크린샷)를 교차 안 하면 오진.
   (c) **같은 증상 반복 호소(위젯·미국 더보기) = 추측 종료 신호**(실수 #12 재확인) —
       즉시 가시 정보(URL·캡처) 요청, '됐다/정상' 단정 금지.
   (d) **실수 기록 요구를 미루지 말 것** — 사용자가 'CLAUDE.md에 기록하라'를 여러 번
       말했는데 안 해서 격분. user-visible 변경처럼 실수도 같은 턴에 기록한다.

새 실수 발생 시 이 리스트에 날짜 + 한 줄 교훈 추가 의무.

## ⛔ UNIVERSAL CHANGES ONLY — every change applies to every market

**This is the single most important rule in this file. Read it first.**

Every change shipped to this codebase — prompt rule, polish step,
data-source integration, dashboard surface, helper module, schema,
configuration default — **applies universally to US + KR + JP (+
future CN/EU) by default**. Market-specific code is an exception
that requires explicit justification, not the default.

User confirmed this principle 2026-05-18: "모든 변경은 universal
변경임" — embed it permanently here so no future Claude session
backslides into ticker-specific or market-specific patches when a
universal rule would do.

Concretely:

1. **Default behavior**: when in doubt, make the rule apply to all
   markets. Even when surfaced by a single-market case (e.g. a 두산
   bug exposed by a KR analysis), the resulting commit should ship
   the fix in code paths that ALL markets traverse — not branch
   it behind `if market == "KR"`.

2. **Market-specific code requires a documented data-source reason**:
   - DART / EDINET / Naver / Kabutan / BoK ECOS / FRED / pykrx
     are external APIs only one market consumes — code touching
     them is naturally market-gated.
   - Korean / Japanese language output (RULE 9 chaebol, 백만 polish,
     RULE 11 JP keiretsu deferred) is a regional-output specialization,
     not a different evaluation rule.
   - Anything else — RULEs 1-8, PM discipline, beta labels, polish
     steps for unlabeled series, canonical 시가총액, Stop Loss
     formatting, dashboard accuracy criterion, outcome verdict text,
     auto_resolve gate, search box behavior, ETF benchmark display
     — is universal. No `if market ==` gate.

3. **Cross-market parity audit on every commit**: when adding any
   guard or rule, ask "does this apply to US + KR + JP equally?" If
   yes, no gate. If no, document WHY in the commit body. The
   commit 41068ca "universal guard symmetry: 6 gaps closed" is the
   canonical example — it found 6 US-side asymmetric weaknesses
   where KR had richer coverage (mandatory peer set, naming
   directive, RULE 10/11 etc.) and shipped equivalent US support
   in one commit.

4. **Commit message phrasing**: every commit body MUST contain the
   phrase "Rule applies to all analyses going forward" (or
   equivalent — "applies universal-by-default", "covers US + KR +
   JP", etc.). This is the structural enforcement of rule (1) —
   if the phrase doesn't fit, the change probably IS too
   market-specific and needs broadening before commit.

5. **Per-ticker review fixes are system-wide**: when the user
   shares a single analysis output (코미코 / Toyota / 두산 / JPM
   /etc.) and asks for review, the resulting fixes are ALWAYS
   universal — never ticker-specific. The ticker exposing the
   issue is cited in the commit body for traceability; the fix
   applies to every future analysis of every ticker that hits the
   same code path.

6. **What this looks like in practice — recent examples**:
   - 코미코 2026-05-17 surfaced 5 issues (corp action staleness,
     peer multiples missing, etc.). Commits c6eeef7 + 41068ca
     fixed all 5 universally — every market gets the corp-action
     HARD GUARD (KR DART scan + JP EDINET scan + universal yfinance
     .splits), every market gets pre-fetched peer multiples, every
     market gets the canonical 현재가/시가총액 directive.
   - Toyota 7203.T 2026-05-18 surfaced 6 (EDINET fabrication,
     market cap divergence, PM override discipline violation,
     4-digit comma break, Comps subject row, beta label). Commit
     1612993 fixed all 6 universally — Rule A DATA OFFLINE applies
     to KR + JP + future CN keys, canonical market cap uses
     market-aware currency rendering, PM discipline is code-enforced
     for every analysis regardless of market.
   - 두산 000150.KS 2026-05-18 surfaced 8 (백만 unit, Conglomerates
     peer set, chaebol RULE 9 skip, PM discipline silent no-op,
     부채비율 배 unit, etc.). Commit 7d6824c fixed all 8 with
     universal-default polish steps + PM discipline hardening
     applying to US/KR/JP, plus appropriately KR-specific guards
     (재벌, 백만) with documented reasons.

Without this principle the codebase would accrete N ticker-specific
shims instead of converging on robust universal rules. The bot is
consumed by many users (channel subscribers) and many tickers, but
the user only sees one analysis at a time — each review must produce
a fix that's seen by the next thousand analyses.

## Per-ticker reviews are SYSTEM-WIDE rule changes (legacy section header — see rule 5 above)

Same content as rule 5 above. Keep the section header so old links
into this file still resolve. Mechanics:

- A bug surfaced by a US ticker fixes the US + KR + JP + CN code
  path, not just the US one. Phase-3 markets will inherit the fix
  automatically.
- A KR-specific failure (DART field name, KRW unit) gets a KR
  branch; the existing US branch stays correct.
- A prompt-rule update (RULE 1-12, stance extraction, etc.) applies
  to every future analyst run, not just the case it was surfaced by.
- Commit messages MUST say "rule applies to all analyses going
  forward, surfaced by the {ticker} review" — not "fix for {ticker}".

This rule exists because the bot is consumed by many users (channel
subscribers) and many tickers, but the user only sees one analysis
at a time. Without this principle, the codebase would accrete N
ticker-specific shims instead of converging on robust universal rules.

## Per-ticker analysis verification framework

When the user shares an analysis output for review (KR/JP/TW/US — any
market), audit it against ALL seven axes below before listing issues.
Skipping an axis silently misses bugs that compound across markets.
User confirmed this framework 2026-05-18 ("이것도 클로드 엠디에 명시").

**Axis 1: 숫자 정확성 (numbers + system reflection)**
Check that every system guard fired correctly + data integrity holds:
- Canonical 현재가 / 시가총액 (Rule B): all sections cite the SAME value.
  Different analysts producing different 시총 for same stock is FORBIDDEN.
- PER / PSR / PBR / EV-EBITDA: cross-section consistency. News PER 29.5
  vs Fundamentals PER 30.43 for same stock = Rule E violation.
- 분기 합 vs 연간 sanity (RULE 8.1): sum of Q1-Q4 should be within
  ±10% of annual. >50x divergence = yfinance unit drop, OMIT corrupt row.
- 베타 라벨 (Rule F): "(90일, vs benchmark)" + "(5년 월간, vs S&P 500)"
  must be labeled distinctly so reader doesn't see two unlabeled betas.
- 4자리 콤마 strip + 백만 polish + 부채비율 % unit + Stop Loss 콤마 +
  통화 prefix (NT$/₩/¥/HK$/$) all applied at output layer.

**Axis 2: 글의 일관성 (text consistency across sections)**
- Same stock 다른 분석가 사이: 회사명 / 산업 / 시총 / multiples / 현재가
  / 베타 같은 facts가 일치해야. fabrication / paraphrase 차단.
- Peer 회사명: yfinance longName 그대로 사용. 2379.TW를 'ASE Tech'로
  부르고 다른 분석가는 'Realtek'으로 부르면 위반 (MediaTek 2454.TW
  2026-05-18 케이스).
- 5거래일 평가 윈도 vs 장기 12개월 narrative: 분석가가 horizon 일관성
  유지하는지. PM이 "5거래일에서는 ..." 명시하는지.
- past_outcomes에서 인용된 지난 추천이 현 분석의 thesis와 어긋나는지.

**Axis 3: 형식상 문제 (markdown + formatting)**
- 빈 표 헤더 ('| col1 | col2 |' + '|---|---|' followed by no data rows)
  자동 strip 필요. LLM이 표 시작 후 prose로 fallback한 패턴.
- Inline table merge ('|---|---|---| | row | val |' 한 줄로 합침) —
  newline 자동 삽입 필요.
- RULE 1 PERIOD LABELS: 'FY25 X | FY24 Y' 형식 강제, 연도 내림차순.
- 통화 + 단위 정합성: '주' (shares) vs '元/원' (currency) 혼합 금지.
  '약 X만 원 주' 같은 leak (MediaTek 2454.TW 2026-05-18 case).
- ADR 표기: TSMC↔TSM, UMC↔UMC 등 cross-listing은 명시는 OK,
  multiples 섞기 금지.

**Axis 4: 논리 구조 (logic + RULE adherence)**
- RULE 1~14 enforcement: 각 RULE이 발화해야 할 케이스에서 발화했는지.
  특히 RULE 10/11/12/14 dominant variable enforcement — 산업 변수
  모두 결론에 명시 의무 (TSMC '美 對中 수출규제' 누락 케이스).
- CORPORATE ACTION HARD GUARD: 감자/분할/병합 detected → 기술 지표
  분석 자동 차단 (text directive + polish banner).
- PM override discipline (Rule C): 분석가 다수와 PM 결정 방향이
  다르면 trigger (RSI>75/<25, 임박 catalyst, mismatch warning,
  data-availability HOLD) 명시 의무.
- DATA OFFLINE 가드 (Rule A): API 키 부재 시 LLM이 EDINET/MOPS/
  DART 형식 data fabrication 차단.
- HARD GUARD 본인 인지: 분석가가 corp action 인용하고도 MA/MACD/
  RSI 분석을 진행하는 패턴 (코미코/프로텍 케이스).

**Axis 5: 분석가 간 연결성 (cross-analyst flow)**
- 시장 → 감정 → 뉴스 → 펀더멘털 → Plan → Trader → PM 순서로 각
  분석이 앞 분석의 사실을 활용하는지. 끊김 / 모순 / 같은 facts에
  다른 해석을 다른 곳에 두면 위반.
- Stance bar (시장:보유·감정:매수·뉴스:매수·펀더멘털:보유) ↔ PM
  결정 (Overweight) 방향 일관성. 다수와 반대 방향이면 mismatch
  warning + Rule C trigger 명시.
- Trader가 Plan에서 받은 entry / stop / position을 그대로 활용하는지
  (자기 마음대로 변경 금지).

**Axis 6: 데이터 vs LLM fabrication 구분**
- 회사명 / 티커 / 날짜 / specific 수치가 yfinance / DART / MOPS /
  EDINET 출처와 일치하는지. 다음 항목 특히 의심:
  - Peer 회사명 (yfinance longName 비교)
  - 임원지분 / 내부자 명단 (raw 출력 수 vs LLM 표시 수)
  - 공시 dates + 사건 (DART/EDINET/MOPS 원본 vs 분석가 paraphrase)
  - 5%+ 대량보유 BlackRock / Vanguard 등 (specific % + 날짜)
  - 회계연도 EPS / 시총 (corp action 영향 시 LLM 자체 recalc 금지)
- "약 X백만 원" / "약 X만 원 주" 등 단위-통화 leak 패턴.

**Axis 7: 5거래일 horizon 적합성**
- 결론이 "장기 6-12개월 thesis" 가 아닌 "5거래일 가격 방향성" 관점
  인지. Bull/Bear 사이드 모두 5거래일 horizon 고려하는지.
- DCF / 밸류에이션 추정치는 reference로만, 5거래일 decision은
  momentum / catalyst / sector flow 기반.
- Buffett/Lynch (Bull persona) 가 "10년 보유" 관점 주장하면 PM이
  "5거래일 평가 horizon" reminder + adjust 의무.

---

When auditing, walk all 7 axes systematically. Don't skip — each axis
catches a distinct class of bug. Result format:
- ✅ "작동 확인된 부분" — list what's working per axis
- ❌ "발견된 문제" — list issues per axis with severity (Critical /
  Major / Minor)
- Proposed universal fixes for each ❌ — never ticker-specific
- Commit only on user's explicit "커밋" signal

## Pre-commit verification — mandatory

**Every change must be verified before the commit goes out.** No "ship and pray." Concretely, before staging:

1. **Syntax check** every Python file touched:
   ```bash
   python3 -c "import ast; ast.parse(open('<path>').read()); print('OK')"
   ```
2. **Logic check** any non-trivial pure function — write a quick smoke
   test inline (in a `python3 -c '...'` one-liner is fine) that exercises
   the happy path and one obvious edge case. Mirror the existing pattern
   in this repo: when stance extraction changed, the diff was validated
   with four input cases before the commit. Do the same for any new
   parser, classifier, mapper, or formatter.
3. **Length check** for `_HELP_TEXT` whenever it's touched — see Help
   text maintenance section below.
4. **Cross-file consistency check** when a rule moves between modules —
   `grep -rn` to confirm no orphaned references remain (e.g. when
   renaming RULE numbers or relocating a helper).
5. **Multi-step phase work** — ⚠️ **2026-09-06 대체됨**. 아래는 원문 보존이고
   현행 규칙은 `CLAUDE.md` §Pre-commit 5 다(항목별로 검증하되 한 턴에 끝까지
   간다 · 대기는 merge 게이트에서만 · 사용자가 순차 검증을 명시하면 그때는 기다림).
   2026-06-20 압축이 아래 한정어 둘("or no objection arrives" · "when the user
   asked for sequential validation")을 떨어뜨려, 2026-06-12 배치 적재 정책이
   이미 대체한 review-first 가 78일 동안 정지 규칙으로 살아남았다(#287).
   원문:
   after each item finishes, verify the
   item works in isolation (syntax + smoke test + help text if user-
   visible) BEFORE starting the next item in the sequence. Report the
   verification result to the user; only continue when they signal
   "OK / 다음" or no objection arrives. Don't batch four items into
   one commit when the user asked for sequential validation.
6. **Regression suite** (사용자 정책 2026-06-01): `tests/test_regression.
   py` 가 실제 surfaced 버그 클래스(`_strip_meta_commentary` catastrophic
   regex / dashboard `<details>` open-close 균형 / `_SECTOR_ETFS` dedup·
   한자·시장 누락 / screener post-process idempotency) 영구 차단. 매
   commit 전 실행 의무:
   ```bash
   make test
   # 또는 venv 직접: .venv/bin/python -m pytest tests/ -v
   ```
   VM 실 환경 ~37초 (bot.dashboard import 시 langgraph 등 무거운 의존성
   로드). 0.08초가 아닌 이유 인지. 새 회귀 패턴이 surfaced 되면
   `tests/test_regression.py` 에 영구 테스트로 추가 (ad-hoc smoke test 한
   번 쓰고 버리지 말 것). 본 슈트가 fail 하면 commit 금지 — 사용자/Claude
   무관. Makefile 도 `make syntax` (4 핵심 파일 ast.parse) / `make
   help-len` (_HELP_TEXT UTF-16 cap 확인) shortcut 제공.
7. **배포(merge/flush) 전 셀프 리뷰 — 의무 (사용자 2026-06-13 '같은 거
   두 번 하는 거 정말 힘들어')**: 테스트 green 만으로 merge 금지. flush
   직전 **base 대비 전체 diff 를 다시 읽고** 아래를 grep 으로 재확인:
   (a) **기존 함수 호출 가정 검증** — 새 코드가 부르는 기존 함수의 실제
       시그니처·반환형을 정의부에서 확인 (digest `open_db()` 인자 누락
       클래스 — 순수 단위테스트는 mock 이라 못 잡음).
   (b) **데이터 의미 검증** — 타임존(UTC↔KST)·단위(원/천원/백만원·$)·
       포맷(isoformat/substr)을 쓰는 비교/집계는 **실제 기록 포맷을
       기록부 코드에서 확인** 후 경계 케이스 테스트 동반 (digest
       `ingested_at` UTC 를 KST date 로 substr 비교하던 클래스 — KST
       하루 = UTC 전일 15시~당일 15시).
   (c) **호출부 배선 E2E** — 헬퍼/파라미터를 추가했으면 모든 호출부가
       실제로 그걸 타는지 grep (heatmap_html 인자 누락 → 5분 렌더 전부
       크래시 클래스, 실수 #12c).
   (d) **진입점 1회 실행** — 순수 함수 테스트와 별개로 실제 진입 경로
       (render/_build_html·스크립트 main·실 스키마 DB)를 기본값으로 한
       번 통과시키는 스모크 (NameError/ImportError 류는 이것만이 잡음).
   2026-06-13 digest 버그 2종(a·b)이 이 리뷰에서 배포 직전 적발된 것이
   제정 계기 — 리뷰 없이 나갔으면 '결산 0건' 으로 또 하루를 썼다.

Skipping verification is treated the same as skipping the explicit-
commit-request rule — never do it.

## Help text registration of changes — mandatory

**✅ 갱신 타이밍 — 같은 commit 자동 갱신 복원 (사용자 재확인
2026-06-11 오후):** 한때 '사용자 요청 시 일괄 갱신' override 가 있었으나
사용자가 같은 날 폐기 ("당연히 help 에도 자동 update 맞지? 내가 안말해도
하는거야"). 아래 '같은 commit 의무' 원칙이 그대로 유효 — user-visible
변경은 `_HELP_TEXT` 를 같은 commit 에서 갱신한다. **기능을 제거할 때도
help 의 해당 줄 제거 의무** (소송/리스크 알림 제거 시 §8 줄 잔존했던 것
같은 drift 방지). 4096 cap·압축·도메인 inline 금지 등 나머지 규칙 유효.

Whenever a change ships that is user-visible (new command, new data
source, new RULE, new analyst, new dashboard feature, removed
behavior, etc.), `_HELP_TEXT` MUST be updated in the SAME commit. The
help is pinned as a channel announcement; out-of-sync help is treated
as a public spec bug.

**Bottleneck Screener 변경도 동일 적용 (사용자 정책 2026-05-29):**
새로운 대시보드 surface · 새로운 가드 룰 · 새로운 outcome 지표 ·
새로운 trash/edit 기능 등 무엇이든 user-visible 인 screener 변경은
`_HELP_TEXT` section 1 (commands) + section 11 (대시보드) + section 12
(예정) 의 관련 줄을 동시에 갱신 의무. "이번에 생긴 변경도 help 에
넣어줘 — 앞으로 변경 있을 때마다 계속" — 사용자 강조 2026-05-29. 본
CLAUDE.md 의 'Bottleneck Screener — 운영 중' 섹션도 같은 commit 에서
함께 갱신해 다음 세션 Claude 가 현재 상태를 정확히 파악할 수 있게 할
것. The two surfaces it must keep current are spelled out under "Help
text maintenance" below (current-state sections 2-11 + '진행 중 / 예정'
section 12).

**⛔ Screener 도메인 목록은 `_HELP_TEXT` inline 금지 (사용자 정책
2026-05-29 후속):** Wave 1/2/3 + Wave ∞ 까지 도메인이 무한 확장될 예정
이므로 모든 도메인을 help text 에 나열하면 4096 UTF-16 cap 압박이
영구화 됨. 도메인 목록은 두 surface 에 자동 generation:

  1. **텔레그램 `/screener_list` 명령** — `bot.screener_themes.list_
     domains()` 결과를 형식화. `_format_screener_domains_list()` 단일
     helper, DM 핸들러 (`cmd_screener_list`) + 채널 핸들러 (channel
     post `screener_list`) 양쪽에서 호출.
  2. **대시보드 페이지** — `archive/screener_domains.html`,
     `regenerate_screener_index()` 가 `screener.html` 옆에 자동 생성.
     NOAH 메인 헤더 + screener.html nav 양쪽에서 링크.

새 도메인 추가 = `bot/screener_themes/<slug>.py` 모듈 1개 drop 만.
`_HELP_TEXT` 변경 불필요. 위 두 surface 가 registry 에서 즉시 auto-
update. `_HELP_TEXT` 섹션 1 은 "/screener [도메인] — 전체 도메인 →
/screener_list" 라인 1개만 유지, 도메인명 inline 금지.

이 규칙이 깨지면 (예: 다음 세션 Claude 가 새 도메인 추가하며 help text
에 `/screener xxx|yyy|zzz` 인라인 형태로 나열) cap 압박이 다시 시작되
므로 review 단계에서 반드시 차단할 것.

**If the new content cannot fit inside the 4096 UTF-16 cap after
reasonable prose compression, STOP and REPORT to the user.** Specifically:
- Try compressing existing sections first (bullets → inline phrases,
  prose → terse fragments).
- If still over the cap, surface the situation: "현재 help 길이 X UTF-16,
  추가 필요분 Y, 한도 4096. 압축 더 시도할지 / 어느 섹션을 줄일지 / 한도
  올리기 위해 다중 메시지로 분할할지 결정 요청." Do NOT silently drop a
  feature, do NOT silently split into multiple messages, do NOT commit
  with a too-long _HELP_TEXT. The default is to stop and ask.

## Dashboard surface registration of changes — mandatory (사용자 정책 2026-06-04)

user-visible 변경은 `_HELP_TEXT` **뿐 아니라 대시보드 표면도 같은
commit 에서** 갱신 의무. help 만 고치고 대시보드 설명을 방치하면 대시보드가
낡은/틀린 설명을 노출 → public spec 버그 (help 와 동급 취급). 사용자 강조
2026-06-04: "변경사항이 있다면 help 외 대시보드에도 업데이트가 필요" — 영구
규칙으로 박음.

대시보드 표면 = 사용자가 화면에서 읽는 모든 설명/라벨/범례:
- **차트**: legend (`_render_chart_section` 의 `chart-legend`) + `ℹ️ 차트
  보는 법` `<details>` 가이드 (`_CHART_JS` 근처) + 값 패널 항목명 + 축/
  series 라벨.
- **카드/페이지**: 카드 필드, outcome 컬럼 헤더(예: 1개월/3개월/6개월),
  페이지 헤더·nav 라벨, 범례.

규칙 (help-text 등록 규칙의 대시보드 확장):
1. 새 차트 지표/라인/값/토글 추가 → 차트 legend + `ℹ️ 차트 보는 법`
   가이드 **둘 다** 같은 commit 에서 갱신 (둘 중 하나만 고치면 불일치).
2. 새 대시보드 surface / 카드 필드 / outcome 컬럼 → 그 페이지의 헤더·
   설명·범례 동시 갱신.
3. **동작이 바뀌면 설명도 정확히** — 예: 라이브 현재가가 이상치 시 직전
   종가로 폴백하도록 바꾸면, 가이드의 '현재가' 설명도 그 폴백을 명시해
   사용자가 화면만 보고 오해하지 않게 (2026-06-04 라이브 가드 케이스).
4. commit body 에 "help + dashboard 동시 갱신" (또는 해당 surface 명시).

이 규칙은 차트뿐 아니라 모든 대시보드 표면에 universal 적용. 대시보드는
help 와 마찬가지로 public-facing spec 이므로 out-of-sync = 버그.

## 매크로/글로벌 스냅샷 카드 인벤토리 — canonical 순서 (2026-06-23 사용자 '기억해둬')

> 두 표면의 카드 종류·순서 = 사용자 지정 spec. 카드 추가/제거/이동 시 이 목록을
> 같은 commit 으로 갱신(out-of-sync = 버그). 새 카드는 소스(FRED/ECOS/naver) 코드를
> VM 에서 검증 후 추가(추측 코드 = 빈 카드, 2026-06-23 ECOS saga 교훈).

### A. Macro Snapshot (`bot/macro_snapshot.py` — `DOMESTIC` / `GLOBAL`)
- 카드 = `(key, label, unit, src, sid, decimals)`. src: ecos(BOK)·fred·yf(값=naver `_MACRO_NAVER`).
- ECOS 단위 변환은 `bot/bok_ecos_client.py` `_SERIES[*]["scale"]`(default 1.0).
- **국내 (10)**: 한국 기준금리(ecos base_rate) · 국고채 3년(kr3y) · 국고채 10년(kr10y) ·
  한국 CPI(cpi_idx) · USD/KRW(yf USDKRW=X) · 한국 수출(ecos export_amt 901Y118/T002 천$→억$) ·
  한국 수입(ecos import_amt 901Y118/T004) · 경상수지(ecos current_account 301Y017/SA000 백만$→억$) ·
  외환보유액(ecos fx_reserve 732Y001/99 천$→억$) · 한국 GDP(ecos kr_gdp 902Y015/KOR 분기%).
- **글로벌 (30)**: 달러인덱스(DXY, DX-Y.NYB — `_MACRO_NAVER` 미매핑, yf 폴백) · 미국 2Y(DGS2) ·
  미국 10Y(DGS10) · 미국 장단기금리차(T10Y2Y) · 미국 하이일드(BAMLH0A0HYM2) ·
  미국 CPI(CPIAUCSL) · 미국 PPI(PPIFIS Final Demand) · 미국 실업률(UNRATE) ·
  미국 GDP(A191RL1Q225SBEA 분기) · S&P 500 · NASDAQ · VIX · 필라델피아 반도체(SOX) ·
  WTI · 브렌트유 · 천연가스 · 금 · 은 · 구리 · 알루미늄 합금 · 니켈 · 옥수수 · 대두 ·
  소맥 · 돈육 · 커피 · 면화 · 비트코인 · 이더리움 · 솔라나.
  (미국 FFR 제거 2026-06-23. 미국 경기활동(CFNAI) 제거 + 달러인덱스 복원 2026-07-31.)

### B. 글로벌 시장 스냅샷 (`bot/market_overview.py` — `ALL_CARDS` 9 섹션 + `FRED_INDICATORS`)
별개 표면(홈 스냅샷). 카드 = `(label, "src:code")` — nvd/nvi/nvx/nvk/nv/nvc/nvf/nve = 네이버 경로.
1. **한국 & 아시아**: 코스피·코스닥·니케이225·상해종합·심천종합·홍콩항셍·대만가권·말레이시아 KLCI·인니 IDX종합·인도 Sensex
2. **주요 환율 (FX)**: 원/달러·엔/원(100엔)·유로/달러·파운드/달러·달러/위안·달러/HKD·대만달러/USD·루피/달러·호주달러/달러·스위스프랑/달러
3. **핵심 지표 (금리/경제)** `FRED_INDICATORS`: 미국채 2년·10년·30년·JOLTS·실업수당청구·GDP성장률(QoQ)·근원PCE물가(YoY)·소매판매(YoY)·CPI(YoY)·PPI(YoY, PPIACO)
4. **원자재 & 귀금속**: WTI·브렌트·두바이·천연가스·금·은·구리·알루미늄·니켈
5. **시장 심리 & 코인**: VIX·비트코인·이더리움·테더·USD코인·리플·솔라나·트론·도지코인
6. **미국 지수**: S&P500·나스닥종합·다우존스·다우운송·필라델피아반도체·XLF금융·XLV헬스케어·XLC커뮤니케이션·XLP필수소비
7. **미국 지수-2**: XLY임의소비·XLI산업재·XLE에너지·XLU유틸리티·IYR부동산·XLB소재
8. **미국 지수 선물 & 운송 (Futures)**: S&P500선물·다우선물·나스닥100선물·러셀2000선물·BDI건화물운임·중국컨테이너운임(CCFI)
9. **유럽 지수**: 유로스톡스50·독일DAX·영국FTSE100·프랑스CAC40·이탈리아FTSE MIB·네덜란드AEX

## Automation-first principle

**Every recurring operation MUST be automated** (cron / systemd timer /
asyncio task). The user runs operations alone and explicitly does not
want to ssh / paste shell commands when avoidable. Before proposing any
manual server step, ask: "can this be a cron job, systemd timer, asyncio
task, or in-process scheduler instead?" If a fix involves the operator
running a command more than once, the fix is wrong — re-design until the
runtime drives itself. Examples of what's already automated and the
pattern to follow:

- Bot lifecycle → systemd (`stock-bot.service`)
- Code updates → `stock-bot-update.service` polls git every 1 min and redeploys without manual intervention (was 2 min; tightened 2026-05-21 with SV automation rollout)
- Dashboard 서버 코드 자동 재배포 (2026-06-03) → `auto-update.sh` 가 매 deploy 시 `bot/dashboard_server.py` / `bot/dashboard.py` / `bot/archive.py` 변경을 diff 로 감지하면 `sudo -n systemctl restart stock-bot-dashboard` 자동 호출 (`restart_dashboard()` helper). 기본 auto-update 는 `stock-bot` 만 재시작하므로 대시보드 **서버-레이어** 변경(Cache-Control 헤더 / `/api` delete endpoint / regen import)은 그동안 수동 재시작이 필요했음 — 이제 자동. 권한은 `install.sh` 가 `/etc/sudoers.d/higgack-stock-restart` drop-in (`stock-bot` + `stock-bot-dashboard` restart NOPASSWD) 을 visudo -c 검증 후 idempotent 설치 → 사용자 sudoers 추가 단계 0 (기존 install.sh NOPASSWD 1줄이 self-extend). VM 직접 push (diff range 없음) 경로는 stateless 대시보드 재시작을 항상 동반. **주의**: Cache-Control no-cache 는 HTML/디렉토리 응답에만 적용 (정적 이미지·JSON 은 캐싱 유지). 브라우저에 이미 캐싱된 옛 HTML 은 최초 1회 강력 새로고침(Ctrl/Cmd+Shift+R) 필요, 이후 일반 새로고침으로 항상 최신.
- /ticker 상세 페이지 가격 차트 (2026-06-03, 사용자 요청 — 대시보드 주 소비) → `bot/chart_data.py` `build_price_chart(ticker)` 가 분석 종료 후 yfinance 1년 종가 + 10EMA/50SMA/200SMA 를 `_compute_technical_snapshot` **동일 계산식**으로 산출 (차트 MA = 본문 TECHNICAL SNAPSHOT SSoT 일치). `archive.py` SCHEMA_VERSION 2 로 `price_chart` 필드 저장 (parallel arrays: times/close/ema10/sma50/sma200, 통화·decimals 포함, ~11KB/분석, try/except 비치명적). `dashboard.py` `_render_detail` 이 `_render_chart_section` 으로 종가+3 MA 라인 차트 emit (lightweight-charts v4.2.0, 다크/라이트 테마 연동, JSON 은 `<script type=application/json>` 블록 — `</` defuse). 라이브러리는 `_ensure_chart_lib()` 가 regen 시 ARCHIVE_ROOT 에 1회 자동 다운로드 → **self-host (CDN 의존 제거, 오프라인 작동)**, 실패 시 텍스트만 graceful. **새 분석부터** 차트. **Phase 2 완료 (2026-06-03)**: (a) **entry/stop/target 수평선 마커** — `chart_data.parse_trade_levels(full_report, close_values)` 가 본문의 진입가/손절가/목표가(Entry Price·Stop Loss·Price Target + 한국어 변형) 파싱, **종가 series 대비 0.2x~5x 밴드 밖이면 drop** (비현실 오파싱이 잘못된 라인 그리는 risk 차단 — v1 제외 사유 해소). render-time 파싱(미저장)이라 파서 개선·백필 모두 즉시 반영. `_CHART_JS` 가 createPriceLine 으로 진입(보라)·손절(빨강)·목표(초록) dashed 라인. (b) **옛 기록 소급 백필** — `archive.backfill_price_charts()` 가 schema v1 기록에 price_chart 추가, **분석일 시점(as_of) 1년 윈도 fetch** (lookahead 없음·MA 가 그날 SNAPSHOT 일치). telegram_bot startup 에서 marker 파일(`.charts_backfilled`) gate 로 **1회만** 백그라운드 thread 실행 → 완료 후 regenerate_index. 비용 ₩0 (yfinance only). universal (전 시장). **Phase 3 — 일/주/월봉 + 기간 선택 (2026-06-04, on-demand)**: 상세 페이지 토글 버튼(일/주/월봉 · 6개월/1년/3년/5년/전체). 기본=저장된 1년 일봉(즉시·SSoT 일치·오프라인). 다른 조합 클릭 시 `dashboard_server.py` `/api/chart?ticker=&interval=&range=` GET (인증 gate, `_TICKER_RE` + interval/range 화이트리스트, `~/.tradingagents/chart_cache/` 1h 디스크 캐시) → `chart_data.fetch_chart_payload()` 가 yfinance fetch → `_CHART_JS` 가 chart.remove() 후 재렌더. 주/월봉은 MA 가 그 interval 기준 재계산(10wk/50wk/200wk — 일봉 기본만 본문 SSoT 일치, 의도된 동작). 마커는 가격 라인이라 모든 interval 재적용. 비용 ₩0 (yfinance only, 1h 캐시). **Phase 4 — 현재가/시점가 분리 (2026-06-04, 사용자 요청)**: 메인 라인을 분석일까지가 아닌 **오늘까지(현재가)** 로 변경 — `_CHART_JS` 의 `load()` 가 기본 뷰(1d/1y)도 `/api/chart` 로 to-today fetch (start 에서 저장된 payload 로 즉시 placeholder 렌더 후 교체). 우측 축 라벨 메인 series title `현재가`. **시점가**(분석일 종가) = stored payload 의 `as_of_close`(=close[-1], `_render_chart_section` 이 주입)를 회색 점선 priceLine(`시점가`)으로 항상 표시 — "그때 가격 ↔ 지금 가격" 복기 view. ⚠️ 기본 뷰가 to-today 라 차트 MA 는 더 이상 본문 TECHNICAL SNAPSHOT(분석일 기준)과 일치하지 않음 (시점가 라인이 분석 시점 표지). offline/서버 다운 시 placeholder(분석일까지) 유지 + status 에 실패 표시. **Phase 5 — 라벨 정리 + 보조지표 (2026-06-04, 사용자 요청)**: (a) 라벨 겹침 해소 — 이동평균(10EMA/50SMA/200SMA)+RSI+거래량 값은 차트 **오른쪽 바깥 패널**(`#chart-values`), 현재가/시점가/진입/손절/목표(분석 가격)는 차트 안 축 라벨(`axisLabelVisible`) 유지 (실제 가격 대비 분석가 위치 확인). 차트 높이 440. (b) **보조지표** — `_series_payload` 가 `rsi`(Wilder 14, 본문 SNAPSHOT SSoT 동일식)+`volume` 배열 추가. `_CHART_JS` 가 거래량을 가격 pane 하단 18% 히스토그램(상승 초록/하락 빨강, `priceScaleId:'vol'` overlay), RSI 를 **하단 별도 pane**(`#rsi-chart`, 120px, 70/30 기준선)로 emit, `syncTime()` 가 두 차트 시간축 동기화 (줌/팬 연동, `minimumWidth:72` 로 정렬). 주/월봉 전환 시 RSI/거래량도 그 interval 기준 재계산. 비용 ₩0. **차트 라벨/로고 (2026-06-04)**: 현재가/시점가만 차트 안 축 라벨로도 표시(우측 패널과 중복), 진입/손절/목표는 선만(겹침 방지). TradingView attribution 로고는 `layout.attributionLogo:false`(v4.2.0) 로 제거(모든 pane). 지표 기본 ON=이평선·거래량·RSI(캡처 기준). **새로고침 시 기본값 회귀 — 미영속(사용자 정책 2026-06-06): 페이지 안에서는 토글 자유, 새로고침하면 기존 디폴트(캔들·이평선·거래량·RSI ON / 볼린저·MACD·로그·공시 OFF)로 복귀. 봉·기간도 일봉·1년 하드코딩이라 같이 회귀.** **Phase 6 — 볼린저+MACD+캔들+토글 (2026-06-04, 사용자 "3개 다+캔들")**: `_series_payload` 가 볼린저(20,2σ: bb_u/bb_m/bb_l)+MACD(12,26,9: macd/macd_signal/macd_hist)+OHLC(open/high/low) 추가 — 볼린저·MACD 는 본문 SNAPSHOT SSoT 동일식. `_CHART_JS` 에 지표 on/off 토글 6종(캔들/이평선/볼린저/거래량/RSI/MACD), 토글 시 `lastData` 로 refetch 없이 재렌더. ⚠️ `noah_chart_ind_v1` localStorage 영속은 **2026-06-06 제거** — `loadInd()` 가 항상 IND_DEFAULT 반환 + 옛 키 removeItem, `saveInd()` no-op. 새로고침 시 기본값 회귀(위 Phase 5 정책). 캔들=`addCandlestickSeries`(OHLC 있을 때만, 없으면 라인). 볼린저=가격 overlay 점선 3선. MACD=하단 별도 pane(라인+시그널+히스토그램). `linkTimeScales([chart,rsi,macd])` 가 최대 3 pane 시간축 동기화. `subChart()`/`showSub()` 헬퍼. 기본 표시: 이평선·거래량·RSI ON, 캔들·볼린저·MACD OFF(클러터 방지, 사용자가 켜면 저장). v4 는 네이티브 pane 미지원이라 오실레이터=동기화 sub-chart, 실용 한계 2~3 pane. **Phase 7 — 장중 현재가 (~15분 지연, 2026-06-04)**: `chart_data.fetch_chart_payload` 가 yfinance `fast_info.last_price`(fallback lastPrice/regularMarketPrice, ~50ms, 무료·무키)를 payload `last_price` 필드로 추가(1d interval 만). 프론트가 series 마지막 봉을 라이브로 대체 — 라인은 마지막 점 value 교체, 캔들은 close + high/low 보정. MA 는 별도 사전 계산이라 흔들리지 않음(시각적 1봉만 갱신). 우측 패널 '현재가' 도 last_price 우선. 캐시 키 v2→v3 + TTL 1h→5min(yfinance 호출 12x↑, 단일 채널 audience 면 무료한도 ~2000/h 안전). KR(.KS/.KQ)은 yfinance 가 종종 EOD only → 해 없음(last close 와 같음). 라벨에 '~15분 지연·KR EOD 가능' 정직 표기. build_price_chart(snapshot, archive) 는 last_price 안 넣음(시점가 보존). **Phase 8 — 과거 추천 마커 + 로그스케일 + 크로스헤어 툴팁 (2026-06-04, 사용자 요청)**: (a) **과거 추천 마커** — `regenerate_index` 가 종목별 모든 분석(archive)의 판정(_RATING_RE)+5거래일 결과(resolved_lookup.raw)를 `_ticker_analysis_markers` 로 모아(한 번만, O(n²) 회피) `_render_detail`→`_render_chart_section` 으로 전달 → payload `analysis_markers` → `_CHART_JS` 가 `mainS.setMarkers` 로 ▲매수(초록 belowBar)/▼매도(빨강 aboveBar)/●보유(회색 circle) + '+8.3%' 결과 텍스트. 데이터 범위(firstT~lastT) 밖 필터. **우리만의 차별점 — 차트에 우리 track record 시각화**. (b) **로그 스케일** — `로그` 토글(ind.log, 미영속) → main 차트 rightPriceScale.mode 1, 긴 기간 % 비교. sub-pane 은 선형 유지. (c) **크로스헤어 툴팁** — crosshair mode 1(Magnet) + `subscribeCrosshairMove` → 커서 지점 날짜+종가+이평선+RSI+거래량 floating div(`.chart-tooltip`, pointer-events:none, lastData index 로 조회). 비용 ₩0. **Phase 9 — 공시 이벤트 마커 (2026-06-05, 사용자 요청, 전 시장·공시만)**: `bot/chart_events.py` `fetch_disclosure_events(ticker)` 가 시장별 무료 클라이언트(KR DART get_recent_disclosures / US EDGAR get_recent_8k / JP EDINET / TW MOPS / CN·HK AKShare)의 공시를 `{time,title,type,color}` 로 통일. `classify()` 다국어 키워드로 분류 + **화이트리스트 8종만 표시**(사용자 2026-06-05): 수주·계약(초록)/소송(초록 동색)/시설투자(파랑)/주주환원(보라, 배당·자기주식)/자본변동(주황, 증자·CB·감자)/M&A·지분(청록, 합병·영업양수도·타법인주식)/리스크(빨강, 상장폐지·거래정지·횡령배임)/최대주주변경(분홍). 그 외(실적·임원·Reg FD 등='other')는 `_SHOW_TYPES` 필터로 제외. 검사 순서 = 주주환원→소송→리스크→최대주주→M&A→시설투자→수주→자본변동(자기주식취득이 capex/mna 로 오분류 안 되게). **US EDGAR 8-K 는 축약 라벨**('Material Agreement'·'Unregistered Sales of Equity'·'Acquisition/Disposition'·'Change in Control'·'Exchange Delisting')이라 각 KW 에 축약형 포함(2026-06-05 버그 fix — 안 하면 US 8-K 가 거의 다 'other' 로 필터돼 마커 0). ⚠️ US 8-K 는 항목이 ~15종으로 넓어 매칭 마커가 KR DART(세밀한 공시명)보다 구조적으로 적음. **호재·악재 '판단' 안 함**(종류만 색). `_norm` 이 `url`(DART rcpNo·EDGAR 원문) 포함. `chart_data._series_payload(...,ticker=)` 가 보이는 날짜구간 필터해 payload `events` 주입(build_price_chart + fetch_chart_payload). `_CHART_JS` 가 추천 마커와 합쳐 `setMarkers`(작은 사각 belowBar, 텍스트 없음). **공시 내용은 floating 툴팁이 아니라 차트 아래 `#chart-disc` 패널**(마커 hover 시 종류·전체 제목·간단 설명·원문 링크, escTt HTML escape, 공시 없는 날 hover는 직전 표시 유지). `공시` 토글(ind.events **기본 OFF** — 선택 표시, 미영속·새로고침 시 OFF 회귀). **가독성 (2026-06-05, 최종)**: 사용자 의도 = 태그(현재가/시점가/RSI/MACD)를 **지우는 게 아니라 가격축 바깥 오른쪽 여백으로** 빼 캔들을 안 가리게. 원인 = lightweight-charts 가 축 라벨(이름+값)을 가격축 폭이 좁으면 플롯 안쪽으로 넘쳐 그림(series `title` 이 이름 라벨 생성). fix: 라벨 복원(`lastValueVisible:true`+title, 시점가 priceLine `axisLabelVisible:true`) + **rightPriceScale `minimumWidth` 72→130**(메인·sub 동일=시간축 정렬) → 라벨이 넓은 가격축 여백 안에 들어가 캔들 위로 안 넘침. `localization.priceFormatter`(만/억)로 메인 라벨 짧음('현재가 177.6만'). rightOffset 7 로 최근 캔들과 라벨 분리. 추천 마커 size 2. 별도 #chart-values 패널(이름+값 리스트)은 그대로 더 오른쪽에. **KR 구조화 요약 (2026-06-05, ₩0)**: `bot/dart_detail.py` `get_disclosure_summaries(stock_code)` 가 DART **주요사항보고서 주요정보** API(유상증자 piicDecsn / 자기주식취득 tsstkAqDecsn / 전환사채 cvbdIsDecsn / 합병 cmpMgDecsn)에서 핵심 숫자(증자금액·취득금액/수량·발행총액·합병비율)를 뽑아 {rcept_no: '한 줄'} 반환 + 배당은 정기보고서 alotMatter(주당배당금·시가배당률)를 '배당' 마커에 context('__DIVIDEND__'). chart_events KR 경로가 rcpNo 매칭해 event['summary'] 부착 → 차트 아래 패널이 종류설명 대신 요약 표시. LLM 0·무료·graceful(키/필드 부재 시 제목+원문 fallback). ⚠️ 배당·공급계약은 주요사항보고서가 아닌 거래소 수시공시라 구조화 숫자 제한(배당=연간 context, 공급계약=제목만). DART 구조화 필드명은 라이브 검증 필요(샌드박스 키 부재 — 후보 필드 다중 시도 + graceful). **공시 제목 한국어화 (2026-06-05)**: US 8-K 항목명은 고정 ~21종이라 `chart_events._US_8K_KR` 사전으로 ₩0 완역(분류는 영문 라벨로 먼저 확정 후 표시만 번역 — 순서 중요). CN/JP/TW 는 자유 텍스트라 `bot/chart_translate.py` `translate_titles_kr` 가 Gemini Flash 로 번역(영구 디스크 캐시 `chart_title_kr.json` → 제목당 1회·이후 ₩0, 배치 ≤40, graceful, usage.jsonl subsystem='chart_translate'→총합 포함·분석 버킷 폴딩). chart_events 가 CN/JP/TW 에서만 whitelist 필터+slice 후 번역(최종 마커만, 분류는 원문 CJK 로 이미 확정).
**커버리지 (2026-06-05 확장 — 차트 기간 span 을 fetch_disclosure_events(days=) 로 전달)**: KR·US = **차트 선택 기간 풀히스토리**(DART 페이지네이션 6p×100=600건 캡 / EDGAR submissions 1콜, 캡 ~11년), JP = **180일 캡**(EDINET 이 하루씩 호출하는 구조라 1년=365콜 = 첫 로딩 지연·차단 위험 → 리스크-프리 캡), TW/CN = **1년**(호출 1~2회로 싸나 무료 API 가 최근 위주 데이터). 비용 ₩0(LLM 0, 무료 API, 12h/영구 캐시). **기본 토글 OFF**(events:false — 사용자가 '공시' 버튼으로 선택). legend + `ℹ️ 보는 법` 가이드 동기. universal.
**Phase 10 — 헤드라인·OHLC 바·YTD·캡션 (2026-06-07, 레퍼런스 터미널 벤치마크 Tier 1)**: 상세 차트 상단에 (a) **헤드라인** `#chart-headline`(현재가 large + 기간 수익률[표시 구간 first→현재가, 절대+%] + 거래량), (b) **OHLC 상단바** `#chart-ohlc`(날짜·시고저종·일간등락·활성 이평선; 기본=마지막 봉, 크로스헤어 hover 시 그 봉으로, 이탈 시 복귀), (c) 차트 하단 **캡션** `#chart-caption`(범위·봉종류·봉 개수·날짜범위·Yahoo Finance). 기간 버튼에 **YTD**(연초 1/1→오늘) 추가 — `chart_data._VALID_PERIODS` + `dashboard_server._VALID_RANGES` 화이트리스트 + `fetch_chart_payload` ytd 분기(start=datetime(now.year,1,1)). `_CHART_JS` 에 `buildHeadline/buildOHLC/buildCaption` + `rangeLabel/intervalLabel` 헬퍼(기존 inline map 대체), render() 끝 + 크로스헤어에서 호출. 순수 프론트 + 화이트리스트 2줄, ₩0, universal(전 시장). legend + `ℹ️ 보는 법` 가이드 동기 갱신. **레전드 stale fix**: '(설정 저장됨)' → '(새로고침 시 기본값으로 회귀)' — Phase 6 미영속 전환(2026-06-06) 시 guide 만 갱신되고 legend 는 누락됐던 것 정정.

**Phase 11 — 일목균형표 · 이격도 (2026-07-31, 사용자 요청 '웹상에서 잘 검색해서 표준으로')**:
`bot/ichimoku.py` (신규, **pandas 없는 순수 함수** — elliott_fib 와 같은 이유: 신호 판정 로직이
있어 회귀 고정 필요 + 샌드박스 단위테스트 가능). 정석 웹 리서치(StockCharts ChartSchool ·
TradingView Pine 원문 · 楽天/マネックス証券 · 키움증권 기술적지표 가이드 · 알파스퀘어)와 대조.
- **일목균형표**: 전환 9 · 기준 26 · 선행2 52. 세 선은 **이동평균이 아니라 그 기간 고가·저가의
  한가운데**(Donchian midpoint, 당봉 포함) — `close.rolling(9).mean()` 로 쓰는 게 최다 오구현.
  선행1=(당봉 전환+기준)/2. **이격량은 소스가 갈린다**(TradingView 25봉 vs MT4/StockCharts 26봉;
  일본 원전 "당봉 포함 26번째"=25봉) → 사용자 대조 대상이 TradingView 라 `_SHIFT=25` 채택,
  상수로 노출. 반환 배열은 전부 `len+shift` 길이 = **선행스팬이 캔들 없는 미래까지** 이어짐
  (기존 index 에 그냥 shift 하면 투영 구간이 잘리는 게 오구현 1위). 후행스팬은 반대로 우측
  `shift`개가 None(정상). 최소 77봉(52+25) 미만이면 **아예 미제공**(반쪽 구름 금지).
  신호: 가격 vs 구름 / 구름색(양운·음운) / 전환-기준 크로스(+**크로스 난 그 봉**의 구름 대비
  위치로 강·중·약 등급) / 후행스팬 vs 과거가격 / **삼역호전(三役好転)·삼역역전** / 미래 구름
  전환(twist) 예정 봉수 / 종합 -4~+4. 파라미터는 **주봉·분봉에서도 고정**(현대 표준 관행).
- **이격도**: 한국 관행 `종가/이평×100`(**100 기준**) — 서구 Disparity Index 는 0 기준이라
  임계값 숫자가 다름(섞으면 '105'가 +105% 로 읽히는 대형 오독). 20일·60일. 과열/침체 밴드는
  **키움증권 가이드값**(20일 105/95 · 60일 110/90) 채택 — 국내 소스가 갈려(한경 계열은 국면별
  106/98 등) 화면 안내에 출처와 '절대 기준 아님' 명시. 추세장 함정 경고 필수.
- 배선: `chart_data._series_payload` → `payload["ichimoku"]`(자체 확장 시간축 포함) ·
  `payload["disparity"]`. 미래 축은 신규 `chart_data._future_times()` 가 생성 — **기존 times 와
  타입 일치 필수**(분봉=epoch 정수·그 외 날짜문자열), 일봉은 휴장일 반영 실제 세션
  (`market_calendar.future_sessions()` 신규, exchange_calendars 부재 시 주5일 근사 폴백).
  `_round` 는 isnan→**isfinite**(±inf 가 JSON 을 깨뜨림).
- 프론트: 버튼 `일목균형표`/`이격도`(**기본 OFF**, 양쪽 차트 화면). 구름 채우기는
  lightweight-charts 에 밴드 시리즈가 없어 **series primitive**(`attachPrimitive` +
  `useMediaCoordinateSpace`)로 캔버스 직접 폴리곤 fill, **봉마다** 양운/음운 판정(시리즈 단위로
  한 번만 정하면 twist 가 틀리게 칠해짐). primitive 미지원이면 선 5개만 남고 정상(graceful).
  이격도는 RSI/MACD 와 같은 하단 sub-pane(100 기준선 + 과열/침체 밴드). 툴팁은 **미래(투영)
  구간 hover 에서도** 구름 값을 보여주도록 early-return 완화(`idx<0 && ichiT<0` 일 때만 숨김).
  `#chart-ichi` 설명 패널 — 피보나치·엘리엇에서 '설명이 필요하다'는 지적을 받았으므로 이번엔
  처음부터 동봉. 캐시 v5→**v6**(페이로드 필드 추가).
- **독립 리뷰(`/code-review` 게이트)가 잡은 것** — 배포 전 수정: (a) 하위 pane 시간축 어긋남
  — lightweight-charts 논리 인덱스는 그 차트가 가진 시간점 순번이라 RSI(앞 14봉 결측)·MACD(26봉)
  가 이미 메인과 다른 봉을 가리켰고, 일목을 켜면 메인만 25봉 길어져 **오른쪽 끝까지** 틀어졌다
  → `padAxis()` 가 whitespace 데이터(`{time}`만)로 전 pane 에 같은 시간점을 깔아 인덱스 공간
  일치(기존 RSI/MACD 어긋남도 같이 해소). (b) 일목은 기본 OFF 라 **버튼 토글이 유일 진입로**인데
  그 경로는 preserve 재렌더(fitContent 생략)라 옛 범위를 복원 → 미래 구름이 화면 밖에 남음
  (실수#11 '배포완료 ≠ 화면에 보임') → `lastIchiOn` 추적해 켤 때 `to += shift`, 끌 때 `-= shift`.
  (c) `_cross_age` off-by-one — 크로스 **직전** 봉을 세어 `tk_at` 이 한 봉 전 구름 위치를 보고
  강·약 등급이 뒤집혔다 → `k-1`. (d) 일목/이격도가 한 `try` 에 묶여 한쪽 예외에 둘 다 소실 →
  분리 + `signal` 을 dict 리터럴 밖에서 선계산. (e) 이격도 기간이 JS 4곳 하드코딩 →
  `Object.keys` 순회 + `dispColor()` 폴백. (f) 테스트 결함 — `assert x in (None,) or True` 가
  **항상 참**(아무것도 검증 못 함), 일봉 미래축 테스트가 실제 캘린더 경로를 타 VM 에서만 깨질
  하드코딩(→ `ticker=None` 로 폴백 고정 + 캘린더 경로는 구조 검증).
- 검증: pandas 없는 샌드박스라 `bot/ichimoku.py` 는 직접 단위테스트, `_CHART_JS` 는 node 로
  실제 실행(스텁 DOM+lightweight-charts)해 시리즈 데이터·구름 폴리곤·패널·툴팁까지 확인.
  회귀는 `tests/test_regression.py::TestIchimokuDisparity20260731` (+`node --check` 로 53KB JS
  문법 상시 검증 — 파이썬 ast.parse 로는 JS 오타를 못 잡는다).
- Stale process recovery → `stock-bot-watchdog.service` restarts if main loop hangs 12 min. ⚠️ watchdog 는 180초 polling-hang(getUpdates 부재) + `.busy` marker(분석 중이면 12분까지 skip) 두 체크. **무거운 작업(Screener 5-10분, /ticker)은 반드시 `_busy_acquire()`/`_busy_release()` 로 감싸야** watchdog 가 실행 중 재시작해 작업을 살해하지 않음. 2026-06-01 Screener 가 busy marker 미사용으로 Hospitality & Leisure run 이 watchdog 재시작에 살해됨 → `_run_screener_and_send` 에 busy wrap 추가. 새 long-running 핸들러 추가 시 동일 패턴 필수.
- Memory pending-entry resolution → `_periodic_auto_resolve` asyncio task, 12 h cycle
- Daily dashboard regen → `_periodic_dashboard_refresh` asyncio task, 00:01 KST
- 대시보드 자동 신선 (사용자 2026-06-17 '모든 대시보드가 내가 안 들어가도 자기
  리프레쉬 주기로 갱신') — 표면별로 서버사이드 스케줄에 묶임, 방문 불요:
  • 홈(market.html) = `_periodic_market_refresh` 30초 · 무거운 52주(JP/HK/CN/TW
    +US) = **독립 `highlow-scan.timer`(:00/:15/:30/:45, 봇 배포·재시작과 무관 — 별
    프로세스 oneshot `bot.highlow_scan`)**, 장중 force·장밖 freeze. 슬롯 로직 단일
    소스 `bot/highlow_scan.py`(`_HL_SCAN_SLOTS`/`run_slot`/`_current_slot`+daemon
    join). in-process `_periodic_highlow_scan` 는 타이머 미설치 VM 폴백(타이머 활성
    시 `_highlow_timer_active()` 로 skip — 이중 스캔 방지). 사유: 옛 in-process
    asyncio 만이면 매 배포(봇 재시작)가 진행 중 스캔을 죽여 잦은 배포일에 14:00 류로
    멈춤(사용자 2026-06-19 '배포 중간에도 신고가 그대로 돌게').
  • **경량 동적 보드** = `_periodic_light_board_warm`(180초, env `LIGHT_BOARD_WARM_
    SEC`) — 무버(KR/JP/HK/CN/US)·KR 52주·장전후(US/KR)·NXT·테마/업종을 **render
    함수 호출('방문 시뮬')**로 그 페이지가 읽는 파일캐시를 채움(dashboard_server
    별프로세스지만 같은 파일캐시 cross-process). 시장시간+pause(naver/yf) 게이트,
    `_LIGHT_WARM_RUNNING` 가드. 무버 on-visit SWR=30초지만 서버워머는 네이버
    안티봇 부하 고려 180초(필요시 env 하향, 차단 시 /naverpause 로 워머도 자동 skip).
  • timer 구동(daily_byte·cheongyak·realestate·blog·reddit·dart_feed·portfolio·
    watchlist 30분) + 이벤트구동(분석/screener/업로드) + 00:01 일일 regen 이
    나머지 커버. portfolio/budget=업로드시 변동(라이브가 없어 intraday 무의미),
    GICS=분기·realestate=주간이 의도된 cadence(갭 아님).
- DART 공시 피드 → `dart-feed.timer` 1분(준실시간, 접수→카드 ~1.5분).
  매분 당일 3p 증분 + 시간당 4일 풀스캔 + 일일 콜버짓 15k 자가감속.
  enrich = 사이클당 8건(시간당 480) 점진 백필, 실패 쿨다운(30m/2h/12h),
  성공 항목은 INFO 로그에 회사명(접수번호) 병기. VM 1줄 진단:
  `cd ~/stock && .venv/bin/python -m bot.dart_feed --selftest`.
  **카테고리 정책 (사용자 2026-06-11, 하나씩 검토 중 — 임의 변경 금지)**:
  IR 은 상세 파싱(기업설명회 일시·장소·목적·대상·후원, 사용자 2026-06-13)
  + 캘린더 공급 유지(둘 겸용).
  지분공시는 **대량보유(majorstock) + 임원·주요주주 소유상황(elestock)
  둘 다 enrich** (사용자 2026-06-12 '지분공시도 다 파싱' — 옛 대량보유-
  only 폐기. elestock 100% 비율 환각 가드 유지, 소유상황 카드는 detail
  파싱된 것만 대시보드 노출 — 제목만 홍수 방지). 감사보고서 등 generic
  '보고서' 분류분은 구조화 소스 없어 제목만이 정상. 나머지 카테고리
  정밀화는 사용자가 순차 지시할 때만 변경. **배당 = 주주환원에서 분리된
  독립 카테고리** (사용자 2026-06-12; 공정공시 wrapper 의 주주환원정책/
  배당 본문은 `_fair_disclosure_category`+`_upgrade_category` 가 실적→
  주주환원/배당 승격 — 'KG 5사 왜 실적이야' fix). **칩 순서 = 사용자 지정
  고정**(전체·중요·미파싱·실적·계약·신규시설투자·주주환원·자금조달·배당·
  지분공시·리스크·소송·회사구조·자산양수도·조회공시·IR — `_DART_
  CATEGORIES`). 🔥 중요 **10규칙** (+배당 시가배당률 3%↑ 2026-06-13, +활동주의/
  경영권 분쟁 2026-07-04 사용자 승인 — open-proxy-mcp 검토 채택: 대량보유 보고사유·
  보유목적 '경영참가/경영권'(부정 '없' 라인 제외, 지분공시 한정) · 제목/파싱
  제목·사건의 '주주제안'/'주주총회소집허가'. 의결권대리행사권유는 회사 routine
  이라 제외): 소각·자사주 취득 **발행주식 3%↑만**
  (신도기연 1.21% 류 미발화), 상장폐지·실질심사·관리종목(지정우려/지정/해제, 2026-07-05) 항상('상장폐지시까지'
  기간 boilerplate 는 미발화 — 에코마케팅 병합/분할 기계적 정지 오발 fix),
  **유상증자 시총대비 5%↑**(FSC 시총, 정정 제외), **신규시설투자 자기자본
  15%↑**(20→15 + % 없는 '39.00' 표기 미발화 버그 fix, 2026-06-13), **손익구조 변동은 매출액
  +20%↑ OR 영업이익 +30%↑ OR 영업익 흑자전환**(증가만·적자전환 제외,
  And 아님 Or, 제목만으론 미발화 — detail 증감률 게이트, 사용자 2026-06-12).
  **파싱 배치 완료 (2026-06-12, 사용자 예시 ~37양식 12묶음 — '이제 파싱
  예제는 다 끝났어')**: 소송(제기/판결 + 기타경영사항 소송성 승격) ·
  리스크(거래정지/해제·불성실·실질심사·해산·회생·생산중단/재개·SPAC상폐)
  · 조회공시(요구/풍문해명/시황답변 — ' : ' 구분자·'오후 12:00까지' 시한
  변형 포함) · 공정공시(물량형 잠정실적·수시·장래계획) · 투자판단(제목
  기반 카테고리 승격) · 확인서/종료보고서/자산보관/투자설명서정정/특수
  관계인담보/감자/발행가액/합병/영업양수도/분할철회/최대주주변경/공개
  매수결과/대량보유 doc 폴백 등 — 전부 순수 `_*_lines(txt)` + 회귀
  테스트. **🔥 방향 분리 + 상·중 기준(사용자 2026-10-13 "상 중 우선순위 추가하고
  호재 악재 색 나눠줘")**: `significance_info` 가 (사유, 톤) 을 낸다 — 🔥호재
  금색 / 🚨악재 빨강 / ⚖️판단 보라(방향이 내용에 달린 것: 활동주의·최대주주 변경·
  공개매수 인수 측·제3자배정 증자·EB·유상감자·주식병합 — 지어내지 않는다).
  추가 기준: 잠정실적 영업익 전년동기 ±30%·흑자/적자 전환(연간 손익구조는 종전대로
  증가만) · CB/BW/EB 잠재희석(원문 '주식총수의 D%' 우선, 없으면 시총 5%) · 가액 조정 ·
  감사의견 비적정 · 횡령/배임 · 회생/부도/해산/파산 · 최대주주 변경 · 물적분할(철회=호재) ·
  공개매수(대상=호재) · 무상증자 1주당 0.5주↑ · 감자 · 주식병합 · 매매거래정지(병합·분할·
  중요내용·조회공시 등 기계적 정지·사유 미상은 제외) · 불성실공시법인. 관리종목 **해제**는
  호재로 갈랐다. 범례 문구는 `SIG_CRITERIA` 단일 출처, 필은 방향별 셋(`data-flag=
  "sig-<톤>"`, 카드엔 `sig` 도 같이 — 감사가 필 합과 대조), JS 필터는 토큰 매칭.
  ⚠️ 같은 작업에서 발각: 유상증자 5% 규칙이 원문 파서 카드(`용도:` 줄)를 못 읽어
  그 카드에선 한 번도 발화할 수 없었다 → `_rights_amount`(종속회사 증자는 제외).
  ⚠️ 독립 리뷰 반영(배포 전): ① 분기 잠정실적은 Form A 경로로 가는데 그 줄은 칸을
  **모양**으로 갈라 억원 표에서 금액·비율이 뒤바뀐다(−50억→+1,200억 흑자전환이 '−50%
  악재') → `_earnings_yoy_line` 이 **열 위치**(7칸·5칸)로 `영업이익(전년동기):` 한 줄을
  만들고 규칙 11 은 그 줄과 Form C 줄만 읽는다(옛 카드엔 그 줄이 없어 미발화 — 신규부터)
  ② 풍문·조회공시 제목('(부도설)에대한답변(부인)')은 사건이 아니다 — 리스크 키워드
  규칙에서 뺐고, 파싱 줄은 리스크·소송 카드의 사유·사건·결론만 본다 ③ 가액 조정·방식
  미확인 감자·시장경보 정지는 방향을 못 재 판단 ④ 방향 필끼리는 OR(`dfFlagMatch`).
  **카드 UI**: 🔥 중요(금색)/⚠️ 미파싱(파랑 점선) 색 구분 +
  카테고리와 **동시선택 필터**(AND 결합). `is_parse_target` = enrich·
  대시보드 단일 소스. **백필 v4**(`backfill_v4_once_if_needed`, marker
  `.dart_feed_backfilled_v4`, startup 1회): ①변경 파서(계약·자사주
  취득/처분)의 기존 detail 재추출 — **성공 시에만 교체**(실패=옛 detail
  유지·doc_fail 오염 0) ②doc_fail 캐시 클리어(신설 파서의 과거 실패분
  즉시 재시도 → run_once 14일 대기열이 8건/분 자연 드레인) ③당월
  재fetch(기타경영사항·투자판단 keep 신설분 소급 수집 + 전체 재분류).
  **잔여 미파싱 일괄 재추출 백필 (`backfill_unparsed_once_if_needed`, marker
  `.dart_unparsed_reextract_v1`, startup 1회, 2026-06-20)**: 파서가 나중 추가됐는데
  옛 항목이 generic detail(시가총액 줄)이라 — detail-부재만 채우는 `backfill_admin_
  issue`(`if detail: continue` 갭)·kw-한정 `reparse_details` 에 안 닿던 잔여 미파싱
  (관리종목·조회공시 등)을 전 카테고리에서 재추출. 미파싱 판정(`_has_meaningful_
  detail` = 시총/주요사업 줄 제외 후 남는 줄 有)과 동일 게이트로 골라 새 detail 에
  meaningful 줄 있을 때만 교체(회귀 0). 콜버짓 가드. 사용자 2026-06-20 '미파싱처리'.
  파서 작성 시 재사용할 클래스: 정정 래퍼 stale-value 는 findall[-1]
  (마지막 출현), 라벨-값 gap 은 greedy(이중 콜론 차단), 압축표기 stop
  은 `\d{1,2}\s*\.`(뒤 공백 불요), 날짜 vs 항번호 구분은 stop 에 라벨형
  한글 run 요구, 머리말 오캡처는 번호 라벨 필수로 차단.
  **coverage 감사 정리 + 보강후보 분류 (2026-06-13)**: (a) `--coverage-audit`
  의 '보강 후보'에서 발행·등록 서류(투자설명서/일괄신고/증권신고서 — 펀드
  투자설명서 동류)를 `_is_noncorp_doc` 로 분리해 '의도된 제외' 그룹으로
  (사용자 '펀드 투자설명서를 미파싱과 구분되게'). `_tally_drop` 도 동일 제외.
  (b) 기타-드롭되던 저빈도 실제 사건을 `_classify_report` 로 카테고리화 —
  벌금/과태료/과징금/중대재해→리스크(단 '소송/청구의소/제소/가처분'은 제외=
  소송 우선, chart_events 'risk' 가 먼저 잡는 과징금소송류는 그 단계서 처리),
  대표이사·대표집행임원·상호·본점소재지 변경/사외이사 선임해임/주식매수선택권
  →회사구조, 기업가치제고(밸류업)→주주환원. 제목 완결형이라 `_TITLE_ONLY_OK_KW`
  로 is_parse_target False(미파싱 색칠 제외) — 드롭→가시 카드화가 목표, 벌금액·
  스톡옵션 수량 구조화 detail 은 라이브 양식 확인 후 후속. 라이브 적발
  2 빈틈(대표이사(대표집행임원)변경 괄호형·재해발생 bare) 후속 fix.
  **최대주주등소유주식변동신고서(고빈도 36/3일) = 처리 완료 (라이브 5예시
  2026-06-13)**: report_nm '소유주식변동' ↔ doc 제목 '최대주주 등의 주식보유
  변동'(공정거래법) 불일치로 기존 '주식보유'+'변동' dispatch 가 못 잡던 것 —
  ①분류 지분공시 ②dispatch 에 '소유주식변동' 추가→기존 `_major_holding_
  change_lines` 라우팅 ③파서 broaden(관계열 계열회사 단일→친족/본인/임원/특수
  관계인 전체 + '-'=0 처리 → 희석·집중·전량처분 5예시 전부 파싱) ④`_equity_
  noise`(dashboard) 에 소유주식변동 추가 = 소유상황처럼 **detail 파싱된 것만
  노출**(미파싱 숨김 → 36/3일 홍수 방지). 파서 실패해도 게이트가 숨겨 무해.
  **변형/신규 양식 자율 대응 (사용자 2026-06-12 '조금 다른 건 니가
  판단해서')**: 예시 수집 단계 종료 — 이후 변형은 ①generic **번호 항목
  폴백** `_numbered_rows_lines`('N. 라벨 값' 행 발췌, 비정보 값 스킵,
  6줄 캡, `_extract_generic_document` 가 고정 라벨 부족 시 자동 시도 —
  전용 파서 실패/부재 유형도 카드에 핵심 줄 표시) + `_DOC_TEXT_MEM`
  (프로세스 내 원문 캐시 64 — 전용 파서가 fail 마킹해도 같은 시도 안
  에서 폴백이 본문 재사용) ②Claude 가 위 클래스 가이드로 **사용자 예시
  없이** 전용 파서를 판단 작성 (드롭 분포 `--coverage-audit` 로 후보
  탐지). 사용자에게 양식 더 요청하지 말 것.
- Journal log size → `SystemMaxUse=500M` in `journald.conf` (auto-trim)
- ⛔ **Standard View 폐기 완료** — 2026-06-09 #148 (타이머 7종 disable +
  nav/help 제거) → 2026-06-12 최종 정리: `standardview/` 소스 트리 삭제
  (git 이력 보존), `standardview-backend.service` disable (install.sh
  decommission 블록), `/sv_cost` 명령 + `/usage`·대시보드 sv_usage 합산
  reader + analyzer push hook + `bot/standardview_push.py`/`standardview_
  bridge.py` 제거, `/sites` 링크 제거. **재도입 금지 — 이 아래 과거 SV
  스케줄/audit 기록은 역사 보존용.** (dart_client 의 'StanLee5767/
  standardview 차용' 주석은 코드 출처 표기라 유지.)
- Stock-bot systemd units 자동 배포 (2026-05-29 신규 — SV 패턴 mirror)
  → `deploy/auto-update.sh` 가 매 1분 git pull 시 `deploy/*.{service,
  timer,sh}` 변경 감지하면 `sudo /home/higgack/stock/deploy/install.sh`
  자동 호출. install.sh 는 idempotent — stock-bot · dashboard · update
  timer · watchdog timer · screener-gics-check timer · trade-bot 전부
  re-install + daemon-reload + enable. 사용자 1회 setup:
  ```
  sudo visudo -f /etc/sudoers.d/higgack-stock-deploy
  # 다음 라인 추가:
  higgack ALL=(root) NOPASSWD: /home/higgack/stock/deploy/install.sh
  # 그리고 첫 실행:
  sudo /home/higgack/stock/deploy/install.sh
  ```
  이후 새 systemd unit 추가/변경 시도 SSH 진입 없이 push 만으로 1분
  내 적용. NOPASSWD 미설정 시 silent skip (legacy bot 호환).
- ~~Standard View 스케줄~~ (폐기 — 위 ⛔ 참조)
- Screener GICS 분기 점검 (2026-05-29 사용자 정책):
  • `screener-gics-check.timer` — 3·6·9·12월 5일 09:00 KST (4x/year, 사용자
    정책 2026-06-01 — 1일→5일 변경 사유: 한국이 미국 대비 시차 앞서므로
    1일 09:00 KST 면 미국 시장/공시 마감 데이터가 충분히 반영되지 않은
    시점. 5일이면 미국 4일 close 데이터까지 확보 → 분기 정리 안정.)
  • `bot/screener_gics_check.py` 가 Pro + web search 로 (a) S&P GICS /
    MSCI 공식 분류 변경 + (b) 신규 emerging industry trend (시총 $50B+
    pure-play 5+ 종목) 식별 → 기존 65 도메인과 비교 → 신규 후보만
    텔레그램 알림 → 사용자 직접 검증 후 모듈 add 결정
  • 비용 ~₩300/quarter (Pro web search 1 call) ≈ ₩1.2K/year
  • Raw 응답 audit log `~/.tradingagents/gics_check_audit.jsonl` 에
    저장 — 환각 의심 시 참조. Pro 의 false-positive tolerance 가 정책
    (놓치는 것보다 noise 가 나음). 사용자 직접 확인 정책 명시.
- 미국 레딧 게시물 분석 Watcher — t.me/insidertracking 채널의 '미국 레딧
  게시물 분석' 제목 메시지만 자동 forward+archive (사용자 요청 2026-06-03).
  `bot/reddit_insider_watch.py` — Telethon **userbot**(봇은 남의 채널 멤버
  불가 → 사용자 본인 계정 client) 1분 polling (`reddit-insider-watch.timer`,
  2026-06-04 5분→1분 단축 — 사용자 요청, ₩0·rate-limit 안전이라 부담 X)
  → 제목 매칭 + seen-set (msg_id) 중복 차단 + 첫 run 기존 메시지 seen 처리
  (폭주 방지, blog_watch mirror) → 우리 NOAH 채널 원본 그대로 forward + 
  `reddit_insider_archive/YYYY-MM-DD/HHMMSS_<msg_id>.json` 저장 →
  `reddit_insider.html` 대시보드 (Daily Byte 패턴: 월/일 collapse + 검색 +
  카드). **비용 ₩0** (LLM 가공 0 — 원본이 이미 한국어 + 구조화). 사전 준비:
  사용자 본인 계정으로 https://my.telegram.org 가입 → API_ID/API_HASH 발급,
  `.env` 에 `TG_USER_API_ID` + `TG_USER_API_HASH` + `TG_INSIDER_CHANNEL`
  (기본 'insidertracking') 추가, 첫 실행 시 본인 전화번호 + 인증코드 1회 입력
  (`~/.tradingagents/reddit_user.session` 저장 후 무인). nav '📨 미국 레딧'
  맨 끝, help §7 알림 + §9 대시보드 동기 추가.
- 자산관리 대시보드 (뱅크샐러드 export → portfolio.html) — 사용자 정책 2026-06-04.
  4개 증권사(NH/삼성/유안타/미래에셋 +메리츠)·예적금·부동산·동산·연금·대출·보험을
  뱅크샐러드 마이데이터 export(비번 zip)로 통합 표시 + 보유주식 NOAH 분석 연결.
  **봇 DM 안 씀(깨끗하게) — 입력은 'Noah의 RAG' 채널 watcher.** 파이프라인:
  • `bot/portfolio_parser.py` — 비번 zip(ZipCrypto, stdlib zipfile pwd, AES 아님)
    → '뱅샐현황' 시트 6섹션 파싱(1.고객정보=PII 의도적 제외). 총자산/순자산은
    export 가 summary 셀을 비워둬 **항목 합으로 산출**. pandas/openpyxl 불필요.
  • `bot/portfolio_resolve.py` — 종목 한글명→티커. 순서: 해외 alias → 국내 pykrx
    역맵 → KR ETF → **네이버 자동완성**(`resolve_via_naver`, ac.stock.naver.com →
    국내 KOSPI/KOSDAQ=.KS/.KQ + 해외 NASDAQ/NYSE=US 티커, 정확일치만·7일 캐시·
    graceful, 사용자 2026-06-20 '자동 분류 + 네이버로 국내도') → **yfinance Search**
    (`resolve_via_yfinance`, top EQUITY·국내 .KS/.KQ·미국거래소만 보수적, 사용자 '야후도')
    → 미매칭 '이름만 표시'. ⚠️ 자동 매칭 두 단(yfinance 검색 · `portfolio_auto_resolve` AI 번역)은 **신원 확인**을
    거친다(사용자 2026-10-14 "SK에코플랜트는 한국종목이야" — 국내 비상장이 미국 SKHY 로 붙었다): 미국 티커는 원천 이름이
    찾는 회사와 신원 낱말(`portfolio_resolve.same_company` — 3자 이상·일반 낱말 제외)을 공유할 때만, 한글 이름은
    yfinance 검색으로 미국 티커를 받지 않고, AI 는 티커와 영문 회사명을 같이 답하며 한국 회사(비상장 포함)는 null.
    옛 판이 구운 오매칭은 키·파일 판(`yf2:` · `portfolio_auto_aliases_v2.json`)으로 버린다 — 저장된 자산 기록은 다음
    업로드 때 다시 매칭된다.
    페르미=FRMI 등은 `_OVERSEAS_ALIAS` 큐레이션이 우선(운영자 확정). `bot/portfolio.py` — 집계
    모델+저장(~/.tradingagents/portfolio.json, atomic)+요약. `dashboard.
    _render_portfolio_page` → 풀 nav(메인 맨앞·단어 줄바꿈 방지)·순자산 헤더·
    자산배분 도넛(동산=자동차)·💹주식요약·증권사별 카드(국내/해외 비중·수익률 분포·
    TOP/WORST 와 등높이)·수익률 TOP/WORST(종목 중복제거)·보유 테이블(매칭 시 NOAH
    링크)·대출(한도/잔액/금리)·보험 표·🕒마지막 업데이트 시각.
    **증분 정책 (사용자 2026-06-04): '지난 업데이트 대비 순자산·주식평가 ±%' 는
    같은 업로드 날짜면 표시 안 함. 같은 날짜 재업로드는 마지막 것이 현재가 되고
    비교 기준(baseline)은 직전 '다른 날짜' 업로드 그대로 (ingest 가 KST 날짜로
    baseline 승계 관리).**
  • `bot/portfolio_watch.py` — Telethon **userbot**(reddit_insider 와 세션 공유 →
    추가 로그인 0) `portfolio-watch.timer` 2분 polling → `TG_RAG_CHANNEL`('Noah의
    RAG' 채널)의 .zip/.xlsx 문서 픽업 → ingest → 대시보드 갱신 → NOAH 채널 confirm.
    seen-set·첫 run seen 처리(reddit/blog mirror). 비용 ₩0(LLM 0, pykrx/yfinance만).
    nav 맨끝 '💼 자산', help §1, set_my_commands `/portfolio`(조회 전용).
  • .env: `BANKSALAD_ZIP_PW`(zip 비번) + `TG_RAG_CHANNEL`(@username 또는 -100…ID)
    + TG_USER_API_ID/HASH(reddit_insider 와 공유). **NOAH 판정/5거래일 성과
    오버레이 = 증분5 완료** (보유종목 ↔ 분석 아카이브 join, 차트 과거-추천 마커
    헬퍼 `_ticker_analysis_markers` 재사용, read-only·네트워크 0, 보유 테이블에
    'NOAH 판정' 컬럼=최신 분석 판정+해소 시 5거래일 결과). 보유표 **헤더 클릭
    정렬 + 증권사/검색/NOAH 필터**(2026-06-04, `_PF_TABLE_JS`, data-* raw 값).
    종목명·판정은 일반 텍스트색 링크(파란 기본색 제거), 판정은 방향색. 라이브
    가격(추정수량)은 357종목 fetch 비용/rate-limit 으로 보류(스냅샷 이미 최신).
    **'보유 종목' 카운트 = 고유 종목(증권사 중복 제외, 사용자 2026-06-05)** —
    같은 종목을 여러 증권사에 보유하면 export 행이 분리돼 단순 건수가 중복
    카운트. `portfolio._distinct_stock_keys`(매칭=ticker, 미매칭=종목명)로
    산출. build_model 이 `model['distinct_count']` 저장(텔레그램 요약 '주식
    N종목' 용), **대시보드는 렌더 시점에 holdings 로 재계산**(`_render_portfolio_
    page` 가 `_distinct_stock_keys(holdings)`) → 옛 저장 모델(필드 부재)도
    재업로드 없이 다음 regen 에 즉시 반영. 테이블 **행은 원본(증권사별 포지션)
    유지**(증권사 필터 보존)이라 헤더는 'N종목 · M건' 병기(M=건수≥N), note 에
    의미 명시. snapshot 종목수/holding_count(증분 baseline)는 포지션 건수로 그대로.
  • **가계부 (P2, 2026-06-04 완료)** — 같은 export 의 '2.현금흐름현황' 을
    `bot/budget.py` `build_budget_model` 로 월별 수입/지출/순저축/저축률 +
    카테고리 도넛 + 카테고리×월 매트릭스 모델링 → **별도 `budget.html`**
    (`dashboard._render_budget_page`, nav·help 에서 자산 다음). `portfolio.ingest`
    가 자산과 함께 `save_budget` + `regenerate_portfolio_index` 가
    `regenerate_budget_index` 동반 호출(같은 export 산물이라 항상 동기). 수입/지출
    분류는 카테고리명 키워드 추정(빗나가도 매트릭스는 원본 보존). 뱅샐 총계행이
    비어(0)면 카테고리 monthly 합이 canonical(finance 섹션과 동일 정책). PII
    (고객정보)는 파서가 제외.
- Watchlist 조건 알림 — `bot/watchlist.py` (vibe-trade heartbeat/trigger
  패턴 영감, 2026-06-04). `/watch TICKER rsi<30 price>950 >sma50 52whigh
  earnings foreignbuy …` → `watchlist-check.timer` 30분 간격 `check_all()`
  이 종목당 yfinance 1회(chart_data.fetch_chart_payload 재사용, **LLM 0·
  비용 ₩0**) fetch → 조건 평가 → **edge-trigger**(false→true 1회만, 스팸
  방지) → 등록한 chat_id 로 텔레그램 알림 + `/<TICKER>` 분석 권유. 조건:
  rsi</>N · price</>X · </>sma50/200 · 52whigh/low · earnings(D-5) · **KR
  수급 foreignbuy/foreignsell/instbuy/instsell**(pykrx 외인·기관 5일 순매수,
  .KS/.KQ 만, edge-trigger 가 "전환"을 잡음, creds 없으면 graceful skip).
  저장 `~/.tradingagents/watchlist.json`(atomic) + 알림 이력 `watchlist_
  alerts.jsonl`. **대시보드 `watchlist.html`**(활성 워치 테이블 + 알림 이력,
  읽기전용, nav 끝, regenerate_watchlist_index — check_all/startup/midnight/
  /watch·/unwatch 시 갱신). 명령 /watch · /watchlist · /unwatch(TICKER|id|
  all), set_my_commands 등록. help §1 예시 첨부. **실행 아님 — 알림만**(교육
  스탠스 유지). Fincept(C++/AGPL)·vibe-trade(TS/실거래)는 스코프 불일치라
  이 트리거 개념만 차용, 나머지(모델 티어링/불변 저널/라이브-데이터-only/
  페르소나)는 이미 보유 확인.
- 블로그 Watcher — 네이버 블로그 새 글 자동 포워드+아카이브 (2026-05-31~).
  `bot/blog_watch.py` `_BLOGS` **다중 블로그 (현재 4개)**: 변화하는 기업을
  찾아서(beatthemkt, categories=관심종목·기업탐방) · 필승(teasky0221, 전체) ·
  의교창(doctordk, 전체) · **천상천하(jkhan012, 전체, 사용자 2026-06-18)**.
  새 블로그 추가 = `_BLOGS` 항목 1개(자동 first-run seed·`/blog`·nav 자동 반영).
  RSS (rss.blog.naver.com/<id>.xml, 브라우저 UA+Referer) 30분 polling
  (`blog-watch.timer`) → 새 GUID 감지. **⛔ LLM 0 · 비용 ₩0 (요약 제거
  2026-06-11, 사용자 재확인 2026-06-18 '원문만·비용 안 드는 방식')** — 텔레그램
  push 는 `_push` 가 **제목 1줄 + 원문 링크만**(Flash·요약 절대 금지, 재도입
  하지 말 것), 본문은 `_fetch_post_text` 가 **HTML→텍스트 파싱만**(LLM 아님)
  해서 blog.html 아카이브 카드에 전문 표시. state(`blog_watch_state.json`)
  per-blog init 으로 첫 run 기존 글 seen 처리(폭주 방지). **대시보드 `blog.html`**
  (사용자 2026-06-11 — 옛 '대시보드 없음' 폐기): 레딧 페이지 mirror(월/일
  collapse + 검색 + 카드 = 제목·원문링크·**본문 파싱 전문**). `regenerate_blog_
  index` — 새 글 후 + startup + 자정 regen. **nav 노출 두 곳 고정: 홈
  (market.html) + NOAH 종목분석(index.html), '한국 수출입' 다음.** 다른 그룹
  nav 추가 금지. 비용 subsystem="blog" 매핑은 잔존하나 LLM 0 이라 항상 ₩0
  (합산 무해). 키 불필요. ⚠️ VM 네이버 접근은 되나 RSS 403 시 헤더/대체
  endpoint 점검 (news client 는 작동 중).
- 부동산 Byte — 아파트 실거래가 주간 브리프 (2026-05-31 사용자 요청,
  ticker·5거래일 완전 독립). `bot/realestate_client.py` (MOLIT 아파트 매매
  실거래 data.go.kr, 대표 10개 법정동) + `bot/realestate_brief.py` (Pro
  narrate: 지역 가격대·거래량·금리 연계·건설/부동산/은행 섹터 함의 중립).
  `realestate-byte.timer` 금 09:00 KST (R-ONE 주간동향 목 발표 후). 채널
  push + `realestate.html` 대시보드 (오늘/누적 비용·검색·🗑️) + subsystem=
  "realestate". **DATA_GO_KR_API_KEY 무료 키 필요** (data.go.kr 가입 →
  '국토교통부 아파트 실거래가' 활용신청 → .env). `realestate_key_ready()`
  gate 로 키 없으면 graceful skip. **DATA_GO_KR_API_KEY LIVE (2026-05-31)** —
  아파트 매매 + 전월세 + 오피스텔 + 연립다세대 실거래 모두 작동
  (브리프 ₩17.2, 인포그래픽 yes 확인). 7개 data.go.kr API 활용신청 완료
  (매매/전월세/오피스텔/연립/건축인허가/청약/통계리스트).
  **R-ONE 추세 통합 LIVE (2026-05-31)** — `bot/rone_client.py` (한국부동산원
  reb.or.kr 자체 OpenAPI, 별도 키 `REB_RONE_API_KEY` 발급 완료). R-ONE 은
  **주간 동향 미개방**(보도자료 only) → **월간 지역별 아파트 지수**(매매
  A_2024_00178 / 전세 A_2024_00182) 의 MoM/3M 추세를 실거래(개별 노이즈)
  대비 매끄러운 방향성 시그널로 brief 에 주입. 엔드포인트 `SttsApiTblData.do`
  (KOSIS 식 StatisticSearch.do 아님 — ERROR-310), 기간 필수
  (START/END_WRTTIME), 필드 WRTTIME_IDTFR_ID/CLS_NM/DTA_VAL. `realestate_
  trend()` (전국·수도권·지방·서울, 표당 1 fetch) → `build_trend_block`.
  probe: `python -m bot.rone_client` / 통계표 재탐색 `--tables`.
  **건축인허가 공급 파이프라인 LIVE (2026-05-31)** — `bot/buildperm_client.py`
  (건축HUB `apis.data.go.kr/1613000/ArchPmsHubService/getApBasisOulnInfo`,
  동일 DATA_GO_KR_API_KEY, sigunguCd+bjdongCd 필수). 필드 archPmsDay(허가일)
  /totArea(연면적)/hhldCnt(세대)/mainPurpsCdNm(주용도). `permits_for_region`
  가 archPmsDay 로 최근 N개월 주거 인허가 필터·집계, `permits_aggregate`
  (건물 단위 raw). ⚠️ **공급 band 는 건축HUB 가 아니라 R-ONE 전국 집계
  통계로 통합** (사용자 결정 2026-05-31): per-법정동 건축HUB 기본개요는
  희소·상업동 편향(역삼/서초=오피스, 주거 인허가 0)·hhldCnt 0 으로
  공급 추세 지표 부적합 판명. `buildperm_client.py` 는 코드 보관(향후 동
  단위 상세용), brief 비연결. **R-ONE 공급 통계 LIVE (2026-05-31)** —
  discovery 로 4 표 확인: 주택건설인허가실적 T235263129553687 / 주택착공
  실적 T233033129823134 / 미분양주택현황 T237973129847263 (+ 신규분양세대
  T244633134443498 은 0행, 미사용). 핵심: **지역이 cls_fullnm 첫 세그먼트**
  ("전국>합계(가구수기준)"·"서울>계"), GRP_NM 은 빈값. `_region_of` 가
  split('>')[0] 로 전국 추출, `supply_summary()` 가 인허가(합계 가구수기준)
  ·착공(총계)·미분양(계) 전국 최신·MoM·YoY 산출 → `build_supply_block`
  로 "📐 공급 파이프라인" band (단위 호). fetch_index 페이지네이션(8p×
  1000) 로 큰 표 truncation 방지 — 안 하면 옛날 1000행만 와 최근 잘림.
  시간축 3-band 완성: R-ONE 가격추세(현재 방향)·MOLIT 실거래(현재 거래)
  ·R-ONE 인허가/착공/미분양(미래 공급). probe `python -m bot.rone_client
  --supply` / 통계표 재탐색 `--tables`. 청약홈 분양정보+경쟁률은 별도
  surface(위).
  완전 미러링 (2026-05-31): Daily Byte 와 동등 — `realestate_infographic.py`
  (지역별 평균가/거래량 막대 + 평당가 matplotlib PNG, 사진 push + 카드
  임베드), `realestate_monthly.py` (매월 1일 09:00 `realestate-byte-monthly.
  timer` — 주간이 이미 weekly 라 Daily Byte 의 Weekly 에 대응하는 위계는
  monthly), `/realestate_cost` 명령(DM+채널) + /usage·메인 대시보드 cost
  subsystem '부동산'. 블로그는 subsystem '블로그' 로 cost 만 합산(전용 명령
  없음 — 사용자 정책상 채널 포워드 surface).
- 청약 Byte — 신규 아파트 분양 모집공고 daily 피드 (2026-05-31 사용자 요청,
  ticker·5거래일 독립). **부동산 Byte 와 별도 surface** — 분양 모집공고는
  매일 신규로 뜨고 청약 일정이 임박 이벤트라 주간 가격 브리프와 성격이
  다름 (사용자 정책 "청약은 Daily"). `bot/cheongyak_client.py` (청약홈
  **odcloud.kr** API — apis.data.go.kr 실거래가와 호출 방식 다름, page/
  perPage/JSON, 동일 DATA_GO_KR_API_KEY 공유. 엔드포인트 `getAPTLttotPblanc
  Detail`, 필드 HOUSE_NM/SUBSCRPT_AREA_CODE_NM/TOT_SUPLY_HSHLDCO/RCRIT_
  PBLANC_DE/RCEPT_BGNDE·ENDDE/PRZWNER_PRESNATN_DE/PBLANC_URL) + `bot/
  cheongyak_brief.py` (Pro 1-2줄 맥락 narrate + 단지 목록 구조화). seen-set
  (`cheongyak_seen.json`, PBLANC_NO) 중복 차단 + 최근 3일 내 신규만 push,
  신규 없으면 graceful skip(비용 0). `cheongyak-byte.timer` 평일 10:00 +
  14:00 KST 2회(사용자 2026-06-01 — 청약홈 오전·오후 갱신 대응, 같은 공고
  는 seen-set 으로 2회 push 안 됨).
  채널 push + **부동산 대시보드(realestate.html)에 합쳐서 표시**(🎟️ 카드 ·
  🗑️ `/api/cheongyak_delete`) + `/cheongyak_cost` 명령(DM+채널)
  ⚠️ 옛 `cheongyak.html` 단독 페이지는 제거(2026-08-20) — regenerate 가 이미
  realestate 로 리다이렉트만 해서 6월 이후 갱신이 멈춘 화석이었고, 같은 레코드를
  두 번 그릴 뿐이었다. 부동산 재생성 때 옛 파일을 unlink 한다.
  + /usage·메인 대시보드 cost subsystem '청약'. 인포그래픽 없음(피드 성격).
  nav 위치: Daily Byte 뒤(daily 그룹). **경쟁률(수요 측) LIVE (2026-05-31)** —
  별도 활용신청 (`한국부동산원_청약홈 청약접수 경쟁률 및 특별공급 신청현황`)
  승인 후 `ApplyhomeInfoCmpetRtSvc/v1/getAPTLttotPblancCmpet` 작동. raw 행은
  (해당지역/기타)×(1·2순위)로 분할 → `aggregate_competition_by_unit` 가
  단지·주택형 단위 합산(총접수/총공급 = 진짜 경쟁률, 미달 세대수 산출).
  `recent_competition_enriched` 가 PBLANC_NO 로 announcements 와 join 해
  단지명·지역 enrich. brief 본문에 [최근 마감 청약 경쟁률] 섹션 자동
  부록(미달 우선·경쟁률 내림차순 TOP 8). graceful skip — 경쟁률 미등록/
  비어있어도 신규 공고 push 는 정상.
- Daily Byte — 장 마감 후 KR 수급 브리프 (2026-05-29 사용자 요청):
  • `daily-byte.timer` — 평일(Mon-Fri) 19:00 KST(18:00 시도 후 원복 2026-06-13) oneshot → `bot/daily_
    kr_flow.py`. pykrx EOD 수급 (~17-18시 갱신) 안정 후 19:00 실행.
  • 설계: A=pykrx 단일(무료) · B=Pro+google_search grounding ON ·
    C=KOSPI+KOSDAQ 전체 net-buy 랭킹 · D=기존 NOAH 채널 push · E=구조화
    long-form · F=수급 중심 "주목 종목" 중립(BUY/SELL 권고 아님).
  • 원칙: **수치는 Python 이 pykrx 에서 정확 산출 (환각 0)** — 시장
    총평 (get_market_trading_value_by_investor) + per-stock 랭킹
    (get_market_net_purchases_of_equities, 외인/기관/연기금/투신/사모
    당일+5일누적) + 양→음 전환 감지. Pro 는 섹터 그룹핑 + 로테이션
    narrative + catalyst (web search) 만, 수치는 anchor copy.
  • 가드 재사용: audit 의 _strip_future_dated_citations + _strip_invalid_
    dates + markdown strip post-process. 미래 날짜 citation / 가공
    catalyst 차단.
  • 비용 ~₩70/일 (Pro 1 call) ≈ 월 ₩2K. 제목 "Daily Byte - YYYY.MM.DD"
    (거래일 자동). 데이터 부재(공휴일) 시 walk-back 4회 후 graceful skip.
  • ✅ **LIVE (2026-05-29)** — KRX_ID/KRX_PW 가 `.env` 에 로드됨. 수동
    검증 run 에서 `KRX 로그인 완료 (ID higgack)` → 수급 fetch → Pro 종합
    → 채널 push 확인 (₩29.7, 실데이터: 기관 +20,548억 등). 배경: KRX 가
    **2025-12-27 부터 'KRX Data Marketplace' 로그인 필수**로 전환 →
    pykrx≥1.2.8 가 KRX_ID/KRX_PW 인증. 같은 pykrx 를 쓰는 main /ticker KR
    수급(`pykrx_client.py`)도 이 creds 로 동시 부활 (외인/기관 flow · 시총
    fallback · 52주/SMA · 베타60m · 외인지분/공매도 추이).
    가드: `krx_login_ready()` preflight (creds 없으면 1회 경고 + clean
    skip) + `_quiet_pykrx_logging()` (내부 logging 버그 폭주 차단). creds
    제거 시 자동 graceful skip 으로 복귀.
  • 대시보드 (2026-05-29): `archive/daily_byte.html` — screener.html 패턴
    mirror (date-그룹 카드 + 검색창 scr-* + 🗑️ 휴지통 `/api/daily_byte_
    delete` + 기존 _THEME_JS light/dark + _SCREENER_CSS 재사용). 메인
    index.html nav 최상단 "📊 Daily Byte" 링크. `_save_daily_byte_archive`
    가 run 마다 `~/.tradingagents/daily_byte_archive/YYYY-MM-DD/HHMMSS_
    daily_byte[_weekly].json` 기록 → `regenerate_daily_byte_index()` (startup
    + 자정 periodic + delete 후). dashboard.py `_load/_render_daily_byte_*`.
  • Weekly 종합 **한·미 양국** (2026-05-29 KR → 2026-06-12 US 추가, 사용자
    '주간 한국 미국 다·같은 시간'): KR=`bot/daily_kr_weekly.py`(kind=
    "weekly") + US=`bot/us_market_weekly.py`(kind="us_weekly", 파일명
    `*_us_daily_byte_weekly.json`) — 각각 이번 주 자기 daily 아카이브만
    모아 Pro 종합 → push + 아카이브. KR 로더는 `us_daily_byte` 파일 제외
    (#280 이 같은 디렉토리 공유 — 안 하면 KR 주간에 US 브리프 혼입).
    타이머 `daily-byte-weekly.timer` + `daily-byte-weekly-us.timer` 둘 다
    **일 22:00 KST**. install.sh 등록. 대시보드 badge 📅 한국/미국 Weekly.
  • 비용 통합 (2026-05-29): `_log_daily_byte_usage` 가 **subsystem=
    "daily_byte"** 로 usage.jsonl 기록 (screener._log_usage 는 screener
    하드코딩이라 별도) + daily_byte_usage.jsonl. → 메인 대시보드 cost 카드
    총합 자동 합산 + subsystem 분포에 "Daily Byte" 행, `/usage` 분포 + 총합
    포함(분석에서 분리), `/daily_byte_cost` 전용 카드 (screener_cost mirror,
    DM+채널). help §1 명령 + §8 알림 갱신.
  • 내용 강화 (2026-05-29, 벤치마크 수준): `collect_flow_data` 가 (a) 20일
    누적(외인·기관), (b) breadth(외인+기관 합산 순매수종목 비율 %),
    (c) per-ticker 등락률(`_fetch_price_change`), (d) 시총(`_fetch_mcap_eok`)
    + net/시총 비중 추가. `build_data_summary` 가 행마다 등락률·시총·비중
    병기, 프롬프트는 당일/5일/20일 다중 시간축 가속 판단 + 시총대비 강한
    매집 + 5선 catalyst 의무화.
  • 인포그래픽 (2026-05-29): `bot/daily_byte_infographic.py` — matplotlib 로
    수급 데이터(정확값 직접 주입, 환각 0)를 전문 PNG 렌더 (헤더/주체별 막대/
    breadth/당일 TOP/경고). `generate()` 가 렌더 → `push_telegram_photo`
    (sendPhoto) 로 텍스트 브리프 앞에 사진 push. **한글 렌더는 VM 에
    NanumGothic 필요**: `sudo apt install -y fonts-nanum` (없으면 `_font_
    ready()` False → 인포그래픽만 skip, 텍스트 정상). 이모지는 NanumGothic
    미지원이라 컬러 탭으로 대체, 음수는 ASCII '-'(U+2212 미지원).
  • 인포그래픽 대시보드 임베드 (2026-05-29): PNG 를 대시보드가 서빙하는
    `archive/daily_byte_img/{date}_{HHMMSS}.png` 에 저장 → JSON `png` 필드
    (archive/ 상대경로) → `_render_daily_byte_page` 카드에 `<img>` 임베드
    (regex 검증 `^daily_byte_img/[\w.\-]+\.png$`). 텔레그램은 sendPhoto 로
    같은 PNG push. delete 시 `_handle_daily_byte_delete` 가 png 도 함께 unlink.
  • 폰트 자동 설치 (2026-05-29): `deploy/install.sh` 가 `fc-list | grep nanum`
    부재 시 `apt-get install -y fonts-nanum` + `fc-cache -f` (idempotent,
    `|| true`). auto-update 가 deploy/* 변경 감지 시 install.sh 자동 호출 →
    SSH 없이 폰트 설치. 실패해도 텍스트 브리프 정상.
  • 메인 대시보드 nav 순서 (사용자 2026-05-29): errors → Bottleneck Screener
    → 도메인 목록 → **Daily Byte** → 외부(SV/🇰🇷). help §10(대시보드)에 Daily
    Byte 링크+설명 추가, §9(트러블슈팅) 삭제로 4096 cap 확보(섹션 1~11 재번호,
    트러블슈팅 내용은 본 CLAUDE.md 보존).
  • 다듬기 (2026-05-29 실데이터 1차 review): (a) 인포그래픽 **landscape
    3-column** 재설계 (헤더 전폭+breadth 우측 / 시장수급·외국인TOP·기관TOP
    3열 / 경고 전폭) — 기존 세로형이 화면 반절만 채우던 것 해결. 대시보드
    `<img>` max-width 520px→100% (카드 full-width). (b) `_post_process` 가
    markdown 수평선(`---`/`***`/`___`) 줄 제거 + 연속 빈 줄 정리. (c) 프롬프트:
    굵게(`**`)는 헤더·핵심 수치만, catalyst·맥락 문장은 일반 텍스트.
  • ⚠️ **watchdog↔httpx 결합 (회귀 주의)**: `deploy/watchdog.sh` 는
    journald 의 `getUpdates` INFO 로그 유무로 polling 생존을 감지한다.
    토큰 누출 막겠다고 httpx 로거를 WARNING 으로 **억제하면 getUpdates
    로그가 사라져 watchdog 가 매 사이클 오탐 → 봇 무한 재시작**(2026-05-29
    실제 발생). 해결: telegram_bot 은 httpx 를 INFO 유지하되 `_TokenRedact
    Filter` 로 토큰 문자열만 마스킹 (getUpdates 보존 + 누출 차단). **앞으로
    httpx/httpcore 로거를 telegram_bot 에서 절대 억제하지 말 것.** (daily_kr_
    flow 는 oneshot·watchdog 무관이라 WARNING 억제 유지 OK.)
  • help §10 대시보드: 모든 URL 을 full bare URL 로 표기 (Telegram 자동
    하이퍼링크 → 클릭 가능 + 전체 주소 표시). Daily Byte 링크 포함. slack 112.
  • 다듬기 2차 (2026-05-29): (a) separator strip 정규식 확대 `^[^\w\n]*[-*_]
    {2,}[^\w\n]*$` — '--- / ---' 슬래시 혼합형까지 차단. `_render_daily_byte_
    page` 도 render 시점 strip (strip-fix 이전 아카이브된 옛 run 소급 정리).
    (b) 인포그래픽 dpi 124→150 (선명도), 대시보드 `<img>` max-width 100%→680px
    + margin auto (크기 축소 + 중앙 배치) — 사용자 '너무 크고 화질 별로'.
  • 비용 (2026-05-29 검토): Pro 1콜, ₩29.7→**₩53.4** (내용 강화로 output
    증가 — output $10/M 이 dominant, input enrich 는 $1.25/M 소액). 인포그래픽
    은 matplotlib 라 ₩0. 월 ~₩1.6K — Pro 유지가 품질-최적 (Flash 전환 시
    ~4x 절감되나 narrative/grounding 품질 저하, 일 1회 ₩53 는 무시 가능).

**Acceptable manual steps** (rare, one-time):
- Initial systemd unit installation
- Secret rotation (API keys leaked, etc.)
- Investigating an unknown failure

**Unacceptable as a recurring ask**: "ssh in and run X every time Y happens." If it recurs, it must be automated. When proposing a fix, prefer (in order):
1. In-process scheduler (asyncio task / APScheduler)
2. systemd timer / oneshot service
3. Cron entry
4. Manual command (only if 1-3 are infeasible and impact is one-time)

## Portfolio Manager override discipline

When the analyst stance bar shows **consistent** agreement — defined
as ALL the analysts that actually ran (i.e. weren't pre-skipped for
missing data) leaning the same way — the Portfolio Manager's verdict
MAY override to the opposite direction ONLY if at least one of these
triggers is named in the PM rationale:

- 5-day-horizon technical extreme: RSI > 75 (for Buy-reverse to
  Underweight) or RSI < 25 (for Sell-reverse to Overweight)
- Imminent specific catalyst: earnings within ±5 days, FOMC,
  guide cut, regulatory event
- Stance-vs-decision mismatch detector explicit warning text was
  visible to the PM in its prompt
- Data-availability HOLD per portfolio_manager.py guard

This rule covers ALL voter-count combinations, not just 4-of-4:
- 4-of-4 unanimous
- 3-of-4 with 1 abstain
- **2-of-2 with 2 abstain** (news / sentiment skipped — common for
  KR/JP low-coverage tickers; the smaller voter count does NOT
  lower the trigger bar)
- 3-of-3 with 1 abstain

Without ONE of those triggers documented, the PM defaults to
following the analyst direction: Buy / Overweight when analysts
lean buy, Hold when analysts lean hold (even a 2-of-2 partial Hold
counts), Sell / Underweight when analysts lean sell. This rule
exists because the bot was producing "analysts 합의 보유 → PM Sell
on a single technical indicator" patterns (현대모비스 / 호텔신라 /
한전 2026-05-17 cluster, **코미코 2026-05-17** with only 시장 +
펀더멘털 voters both Hold and PM flipped to Sell on RSI 55.36 /
'단기 모멘텀 약화'). Consistent analyst signals should not flip on
a single technical indicator or generic phrasing without explicit
justification.

**Corollary** — when build_instrument_context emits a CORPORATE
ACTION IN-FLIGHT (HARD GUARD), the standard technical triggers
(RSI / MACD / SMA) are invalid for the run and CANNOT be used as
override triggers; only the imminent-catalyst or data-availability
HOLD triggers apply.

**배너 정확성 (IBM 2026-06-02 review)** — Fix F/G 가 강제 HOLD 하면
(분석가 전원 합의 ↔ PM override + trigger 없음), 최종 등급은 PM 의견이
아닌 시스템 보정 결과다. 옛 배너 '⚠️ 트레이더 매수 → 최종 보유 (방향
상충 — PM이 트레이더와 다른 결론)' 는 오독을 부른다: IBM 은 PM=Overweight
+ Trader=Buy (둘 다 매수) 였으나 분석가 4명 전원 보유 + RSI≥75 sell-side
trigger 도 D-N일 임박 catalyst 도 PM rationale 에 없어 Fix F 가 HOLD 강제
한 케이스. PM 이 트레이더와 다른 결론을 낸 게 아니라 시스템이 양쪽을
모두 HOLD 로 보정한 것. `analyzer._format_summary` 가 `override_rating ==
"Hold"` 일 때 `_detect_discipline_forced_hold_banner` 로 분기해 '⚠️ 시스템
강제 보유 (PM override discipline): 분석가 전원 X 합의인데 PM Y override
시도 → trigger 미인용 자동 HOLD. PM·트레이더 의견이 아닌 시스템 보정 결과'
정확 배너 출력. enum lock(Overweight→BUY 무조건 매핑)은 거부 — discipline
자체가 현대모비스/호텔신라/코미코 클러스터 방지 정책이므로 우회 불가.

**배너 양 레이어 확장 (삼성전기 009150.KS 2026-06-04 review)** — 위 IBM fix 는
`override_rating == "Hold"` (analyzer Fix F/G 강제)만 덮었다. 그런데 discipline
은 **in-graph `_enforce_pm_override_discipline`(portfolio_manager.py)** 에서도
강제 가능 — 이 경로는 decision 을 이미 Hold 로 다운그레이드 + 센티넬
`[PM override discipline 자동 보정]` 을 thesis 에 주입한다. 009150 은 PM 1차
Overweight → in-graph 강제 Hold 였는데, decision rating 이 이미 Hold 라 analyzer
Fix F 가 `unanimous==final` 로 미발화 → `override_rating=None` → 옛 오해 배너로
누수(외부 리뷰어가 enum 버그로 오진 → 위험한 enum 하드코딩 제안). fix:
`analyzer._format_summary` 가 `override_rating=="Hold"` **또는 센티넬 present**
시 정확 배너로 라우팅 + `_detect_discipline_forced_hold_banner` 가 센티넬 노트의
'PM 1차 판단 (X)' 를 regex 파싱해 1차 등급 복원(없으면 'Hold override Hold'
무의미 출력). analyzer Fix F 경로(센티넬 없음)는 `_extract_rating` 로 직접 읽어
IBM 회귀 유지. enum lock 여전히 거부. Universal.

**기술 지표 SSoT 확장 (IBM 2026-06-02)** — `_compute_technical_snapshot`
이 RSI/MACD/볼린저만 SSoT 였고 10 EMA/50 SMA/200 SMA 는 별도 경로
(stockstats/alpha_vantage)라 시점 어긋남 → IBM 10 EMA 266 vs 현재가 325
(22% 격차) stale 출력. fix: 현재가 + 10 EMA + 50 SMA + 200 SMA 를 같은
yfinance close series(1y 윈도)에서 계산해 snapshot 에 함께 박고 '현재가
대비 %' 병기 + 글자단위 copy 강제. 매크로(`get_macro_context`)도 (market,
date) 단일 캐시지만 본문 재서술 시 paraphrase drift (IBM 뉴스 '10Y 4.51%'
vs 매크로 '4.45%') → SSoT 글자단위 copy directive 추가.

## Help text maintenance (`_HELP_TEXT` in `bot/telegram_bot.py`)

The help text is **pinned as a channel announcement**. Treat it as a public-facing spec.

**Whenever a feature changes that affects user-visible behavior, update `_HELP_TEXT` in the same commit.** Specifically watch for changes in:

- New / removed commands → section 1 (명령어)
- Pipeline stage changes (analyst count, model tiers, retry logic) → section 2 (분석 흐름)
- New pre-fetched data signals → section 4 (자동 데이터 소스)
- New fundamentals RULEs → section 7 (안정성), update "RULE 1~N" count
- New stability / quality guards → section 7
- Dashboard changes → section 11

**Constraints when editing:**

- **Single Telegram message** — total ≤ 4096 UTF-16 units. Verify with:
  ```python
  import re
  text = re.search(r'_HELP_TEXT\s*=\s*"""(.*?)"""', open('bot/telegram_bot.py').read(), re.DOTALL).group(1)
  print(len(text.encode('utf-16-le')) // 2)  # must be < 4096
  ```
- Headroom target: keep ≥ 200 units of slack so future additions fit
- If a new feature pushes over the limit, **compress existing prose** rather than skip the new feature. Bullets → inline-separated phrases; explanatory commentary → terse phrasing
- **All slash commands MUST stay** (`/start`, `/help`, `/usage`, `/NVDA` etc., `/compare`)
- Content must reflect the CURRENT model state — no aspirational or deprecated features

**The help text doubles as a public spec AND a public roadmap.** Two surfaces to keep current:

1. **Current state description** — sections 2-11 describe what the model
   does TODAY. Every time a user-visible behavior changes (new analyst,
   new RULE, new pre-fetch source, new quality guard, new dashboard
   feature, dropped feature), update the relevant section in the same
   commit. Stale text is a bug.
2. **"현재 진행 중 / 예정" section** — a final section listing every
   open multi-step initiative (e.g. Korean market support Phase N,
   pending data-source integrations, planned model upgrades). Update
   this section in the same commit that creates / closes a TODO. The
   user pins the help as a channel announcement, so this section
   functions as a publicly-visible roadmap. Never let it drift.

Both surfaces must fit inside the 4096 UTF-16 cap — keep them concise.

## Stance / RULE counting

When user-facing prose mentions "분석가 4명" or "RULE 1~N", verify against code before editing:
- Analyst count: search `add_node` calls in `TradingAgents/tradingagents/graph/setup.py`
- RULE count: `grep "^.*RULE [0-9]" TradingAgents/tradingagents/agents/analysts/fundamentals_analyst.py`

## /start and /help

Already share a single function (`cmd_help`) and a single constant (`_HELP_TEXT`). Don't fork them — preserve the structural sync.

## Secrets

The user has accidentally pasted API keys in chat multiple times. When discussing `.env`, **always** suggest:
- `cat ~/stock/.env | sed 's/=.*$/=***REDACTED***/'` for sharing
- Never echo or quote the user's real key values back
- Recommend revocation if a real key was exposed

### Dashboard 인증 — 기본 정책 (사용자 정책 2026-05-31)

**우리가 만드는 모든 대시보드는 HTTP Basic Auth 기본 적용.** 기본 사용자
ID = `higgack`, 비밀번호는 **`.env` 의 `DASHBOARD_PASSWORD` 에만 보관**
(literal 값을 코드·CLAUDE.md·git 어디에도 적지 말 것 — gitignored `.env`
전용). NOAH archive 서버(`bot/dashboard_server.py`)가 `DASHBOARD_USER` +
`DASHBOARD_PASSWORD` 둘 다 set 이면 모든 경로에 Basic Auth 강제 →
screener / daily_byte / realestate / cheongyak / 향후 추가 surface 가
**단일 서버·단일 자격증명으로 자동 일괄 보호** (대시보드는 전부 같은
ARCHIVE_ROOT 정적 서빙). 적용:
```
DASHBOARD_USER=higgack
DASHBOARD_PASSWORD=<.env 에만>
```
**Nav 구조 정책 (사용자 2026-06-09 갱신):** **market.html 이 전체
대시보드의 홈(hub)** 역할. 3개 그룹으로 나뉘며, 각 대시보드는 홈 +
자기 그룹 peers 에만 링크:
  - **Group 1 (자산)**: 💼 자산, 📒 가계부 — nav: 🌍 홈 + 그룹 peer
  - **Group 2 (분석)**: 🦉 NOAH 종목분석, 📊 Screener, 🗂️ 도메인 목록,
    🔔 워치리스트, 📨 미국 레딧, 📊 Daily Byte, 📈 Standard View,
    🇰🇷 한국 수출입 — nav: 🌍 홈 + 그룹 peers
  - **Group 3 (부동산)**: 🏠 부동산, 🎟️ 청약 — nav: 🌍 홈 + 그룹 peer
  - **market.html (홈)**: 전체 대시보드 링크 (그룹별 `|` 구분)
**새로 추가되는 대시보드는 해당 그룹의 nav 에만 추가** + market.html
홈 nav 에 추가. 갱신 지점: (a) `bot/dashboard.py` `_render_market_page`
nav (홈 풀 nav) + 해당 그룹 페이지들의 nav,
(b) `bot/telegram_bot.py` `_HELP_TEXT` §9.

**💰 비용 합산 정책 (사용자 2026-06-02):** 메인 NOAH 대시보드 비용 카드
(+ `/usage`)는 **nav 에 링크된 비용-발생 surface 전부의 cost 를 합산**해
총합을 표시하고, 각 surface 는 개별 비용을 자기 카드 / 전용 명령에서
표시. 현재 합산 대상 7개 subsystem (SV 제거 2026-06-12):
  - usage.jsonl (subsystem 태그): 분석 / Screener / Daily Byte / 청약 /
    부동산 / 블로그 — `_compute_stats` 가 subsystem 매핑으로 분리 합산.
  - ~~sv_usage.jsonl: Standard View~~ (폐기 2026-06-12 — reader 제거).
  - **한국 수출입(trade)**: 별도 repo(stock-trade) 의 usage.jsonl.
    경로 `$TRADE_DATA_DIR/usage.jsonl`, 미설정 시 `~/.trade/usage.jsonl`.
    그 repo 스키마를 우리가 100% 통제 못 하므로 **방어적 reader** —
    cost_usd / cost_krw 양쪽 + date(YYYY-MM-DD str) / ts(epoch) 양쪽
    tolerant. 파일 부재·다른 호스트 시 silent skip. 모델 분포 미상이라
    by_model 미합산(총합·subsystem 분포만). subsystem 키 "수출입".
  새 비용-발생 대시보드를 nav 에 추가하면 **반드시** (a) `_compute_stats`
  의 `_sub_keys` + 합산 루프 + `_render_stats_panel` 의 sub_parts 순서,
  (b) `telegram_bot.cmd_usage` 의 합산·분포 라인 두 곳을 동시 갱신.
  breakdown 은 `if m_usd > 0` 으로 이번 달 0 인 surface 는 숨김(compact).
  • **chart_translate (차트 공시 제목 CN/JP/TW→KR 번역)** 은 subsystem
    매핑에 없어 default **분석** 버킷으로 폴딩 (`_compute_stats` line
    ~443). 분석 차트 생성 시점(`save_analysis` 내 `build_price_chart`)에
    발생, 영구 캐시라 제목당 1회. 의도된 동작 — 차트 번역은 그 분석의
    부속 비용.

**🧾 개별 분석 비용 stamp (사용자 2026-06-05):** 상세 페이지 메타 라인
(`_render_detail`, "분석일 · 실행 시각 · 소요 · **비용: ₩X**")에 그 분석
1건의 Gemini 비용을 표기. `archive.save_analysis(started_at=)` 가
**build_price_chart(번역 발생) 직후** `usage_tracker.sum_analysis_cost_krw
(started_at)` 로 run 윈도 `[started_at, now]` 의 usage.jsonl 을 합산해
record `cost_krw` 로 저장 → 상세 페이지가 렌더. 합산 대상 = 분석 본체
호출(subsystem 없음) + **chart_translate**(이 분석 차트 번역, 사용자가
포함 요청). 제외 = screener/daily_byte/realestate/cheongyak/blog(별도 timer
프로세스에서 동시 실행 가능 → `_ANALYSIS_COST_SUBSYSTEMS` 화이트리스트로
차단). usage.jsonl **직접 합산**인 이유: 분석 본체는 langchain
`UsageCallback`, chart_translate 는 `_call_pro` 직접 기록이라 둘이 같은
파일에만 공통으로 떨어짐 — in-process accumulator 면 번역비를 놓침. busy
marker 가 /TICKER run 을 직렬화하므로 직전 run 호출(ts < started_at)은
윈도에 안 겹침. **옛 기록(이 기능 이전)은 cost_krw 부재 → 비용 라인
생략**(usage.jsonl 30일 회전이라 소급 불가, "앞으로" 만 표기). additive·
graceful (합산 실패해도 archive write 안 깨짐). universal — 전 시장 동일.

**⛔ 외부 사이트(우리가 운영하지 않는 third-party URL) surface 정책
(사용자 2026-06-01):** Standard View / 한국 수출입 처럼 우리가 같은 VM
에서 운영하는 보조 대시보드는 메인 nav `_external_links` 에 유지.
그 외 외부 third-party 사이트(Stockeasy / Jusikbot / aibottlenecks.app
/ analytics.blancwm.com / reports.blueming.net 등 사용자가 참고용으로
모아두는 링크)는 **오직 `/sites` 명령 (`bot/telegram_bot.py` `_SITES_
TEXT`) 한 곳에만 추가**. 메인 대시보드 nav `_external_links` 추가 금지
+ `_HELP_TEXT` §9 대시보드 절 추가 금지. 이유: 메인 nav 와 help 는
우리 시스템 surface 만 깔끔히 유지 (사용자가 nav 클릭으로 외부 사이트
가는 혼란 방지), 외부 참고 모음은 `/sites` 가 전담 단일 source. 새 외부
사이트 추가 시 `_SITES_TEXT` 의 `<li>` 줄 하나만 추가하면 끝 — 다른
파일/섹션 동기화 불필요.

**⛔ `_SITES_TEXT` 항목은 이모지 없이 plain text 만 (사용자 정책
2026-06-01):** 새 외부 사이트 추가 시 `📝` `📊` `🔗` 등 이모지 prefix
금지. 기존 항목 (Stockeasy / Stockhub / Jusikbot 등) 전부 plain text
형식 유지 중이며 일관성 보존이 사용자 명시 요청. anchor text 는 원본
사이트 이름 그대로 (필요 시 한국어 부제 병기 OK). 이 규칙은 향후 모든
외부 사이트 추가에 영구 적용.

.env 변경 후 `sudo systemctl restart dashboard` (env 는 import 시 1회 읽음).
**향후 별도 포트로 새 대시보드 서버를 만들면 동일하게 `DASHBOARD_USER`/
`DASHBOARD_PASSWORD` 를 읽어 같은 기본 자격증명으로 보호할 것** — 이것이
default. (SV·한국수출입 등 외부 앱은 자체 인증 env 보유.) ⚠️ 비번이
채팅에 노출되면 회전 권고.

## Gemini 백엔드 — AI Studio ↔ Vertex AI (env 토글, 2026-06-19)

사용자가 Google Gemini 를 **AI Studio(Gemini Developer API) → Vertex AI**
로 전환 (GCP project `gen-lang-client-0325676393`, region `us-central1`,
VM SA `roles/aiplatform.user` + ADC + `aiplatform.googleapis.com` 활성).
코드는 **단일 env 토글**로 두 백엔드를 오감 — `GOOGLE_GENAI_USE_VERTEXAI=
true` 면 전 봇이 Vertex(ADC, API 키 불요), 미설정/false 면 기존 AI Studio
(`GOOGLE_API_KEY`). 토글 off 가 기본이라 **안전한 롤백**(한 줄로 복구).

두 surface 가 따로:
1. **google-genai SDK** (`genai.Client`) — `bot/genai_factory.py` 가 단일
   factory. `make_client(api_key)` 가 vertex 면 `Client(vertexai=True,
   project, location)`, 아니면 `Client(api_key=)`. `effective_key()` 는
   vertex 모드에서 **truthy sentinel `"vertex-adc"`** 반환 → 전 봇의
   `if not api_key:` readiness 가드가 키 없이도 통과(ADC 인증이므로).
   적용: `screener._call_pro`(피드 11모듈 공용)·`screener_gics_check`·피드
   모듈 11개 guard. `gemini_cache_manager` 는 vertex 시 **명시적 캐싱 보류**
   (Vertex 캐시 규약 다름·cached_content bind 미검증, ~5% 비용↑ graceful).
2. **langchain Chat** (`ChatGoogleGenerativeAI`) — AI Studio 전용 패키지라
   Vertex 는 **별도 `langchain-google-vertexai`(ChatVertexAI)** 필요(신규
   의존성). `TradingAgents/.../google_client.py` 가 `_use_vertex()` 분기
   (`_get_vertex_llm`/`_get_aistudio_llm`, thinking_budget 매핑 공유 +
   구버전 reject 시 graceful fallback). 트레이드 봇은 `trade/llm_insights.
   make_chat()` 단일 factory (`_llm_ready()` 가드, company/period_report 공용).

VM 적용(1회): ① 양 venv 에 `pip install langchain-google-vertexai`
(`~/stock/.venv` + `~/stock-trade/.venv`) ② `.env` 에 `GOOGLE_GENAI_USE_
VERTEXAI=true` + `GOOGLE_CLOUD_PROJECT` + `GOOGLE_CLOUD_LOCATION=us-central1`
(GOOGLE_API_KEY 공백 가능) ③ 서비스 재시작 ④ probe:
`~/stock/.venv/bin/python3 -c "from google import genai; c=genai.Client(
vertexai=True,project='gen-lang-client-0325676393',location='us-central1');
print(c.models.generate_content(model='gemini-2.5-flash',contents='ok').text)"`
(client 를 변수로 — 체인 금지, 아래 운영 노트 참조).
회귀 테스트: `tests/test_regression.py::TestGenaiFactoryVertexToggle`(10).
⚠️ 비용: stock + 봇이 같은 GCP 크레딧 공유 → 결제 예산 알림 권장.

**VM 검증 (2026-06-19 실측, 토글 ON)**: 양 경로 라이브 확인 — screener/피드
`genai.Client(vertexai=True)`(stock venv) + 분석가·트레이드 `ChatVertexAI`(양
venv) 정상 응답. ⚠️ **genai.Client 는 반환값을 변수로 잡아 쓸 것** — 체인
(`genai.Client(...).models.generate_content(...)`)은 임시 Client 가 GC 되며
httpx transport 를 닫아 "Cannot send a request, as the client has been closed"
발생(우리 코드는 `client = make_client(...)` 변수형이라 무관 — make_client
docstring 참조). ⚠️ `ChatVertexAI` 는 langchain-google-vertexai 3.2 에서
**deprecated**(4.0 제거 예정, 대체 = langchain-google-genai 의 ChatGoogleGenerativeAI)
— 단 env-only Vertex 경로(GOOGLE_GENAI_USE_VERTEXAI + 키 없음)는 **빈 응답**이라
미신뢰 → 현행 ChatVertexAI 유지(후속 cleanup 보류). ⚠️ langchain-google-vertexai
설치가 google-cloud-aiplatform 를 끌어와 **protobuf 7→6 다운그레이드**(양 venv)
— Gemini 외 이상 동작 시 1순위 의심.

## 🔢 10년 재무 — TenQ 방식 개편 1단계 (2026-12-27)

사용자가 TenQ(개인이 만든 주식 분석 도구, 14쪽 소개) 화면을 주며 "이미 어느정도는 우리쪽에서도 하고 있는거야 … 우리쪽에 좀 부족한게 숫자쪽이랑 컨콜쪽". 일곱 걸음 = 일정 → 발표 → 컨콜 → 숫자 → 비교 → 흐름 → 기록.
- `bot/longfin.py`(수집·계산·검산) · `longfin_page.py`(종목 화면 '10년 재무' 탭) · `GET /api/longfin?ticker=`. 저장 `~/.tradingagents/longfin/<종목>.json` 12시간.
- 원천: 미국 SEC companyfacts · 한국 DART(`get_normalized_financials` 11년 + `get_quarterly_series` 16분기) · 대만 FinMind · 그 밖 야후. 공시 원본이 막히면 야후로, 사유를 표에.
- 규칙: 비율은 저장하지 않는다 · 계산값은 `*` · 기간마다 나중에 낸 값, 4분기 뺄셈만 처음 낸 값끼리 · 분할은 보고서를 낸 날 기준 · 표 아래에 검산 세 가지.
- 엔비디아 FY2016~2026 이 TenQ 화면의 숫자(매출·영업이익·EBITDA·순이익)와 일치. 엔비디아 FY2021 이전 설비투자처럼 표준 이름으로 내지 않은 칸은 비워 둔다.
- DART 계정 다섯(현금성자산·매출채권·장기차입금·배당금지급·감가상각비)을 `dart_client` 에 더해 재무 캐시 14판.

## 🎙️ 컨콜 — TenQ 방식 개편 2단계 (2026-12-26)
- `bot/calls.py`(원문·대조·정리·번역·내 자료·타이머) · `calls_page.py`(종목 화면 '컨콜' 탭 + `calls.html` 찾기) · `GET /api/calls` · `POST /api/calls_do`. 저장은 `~/.tradingagents/calls.db`(레포에 원문을 두지 않는다).
- 컨콜이 열린 날(`bot/call_day.py`, 2026-12-27): 원문 원천엔 날짜가 없어 원문 속 '오늘' 날짜 → SEC 실적 발표문(8-K 2.02·6-K)의 컨콜 안내 순으로 읽는다. 둘 다 없으면 발표일만 적고 컨콜 날로 부르지 않는다. 화면을 먼저 띄우고 뒤에서 찾으며, 타이머가 한 번에 40건씩 채운다.
- 미국 = Alpha Vantage `EARNINGS_CALL_TRANSCRIPT`(무료 하루 25건, 2010년부터, 공식 문서). 그 밖 = Thesis RAG·텔레그램·블로그를 읽기 전용으로 열어 회사 이름과 '컨콜' 이 400자 안에 있는 글.
- AI 는 `ai()` 하나: Claude 구독 → Gemini Flash. 번역은 누를 때만, 정리는 타이머가 하루 6건.
- 메인 메뉴에 새로 넣지 않았다(사용자 "대시보드가 너무 많이 생겼어") — 들어가는 길은 종목 화면 탭과 실적 캘린더.
- 같은 날 AI 묶음: `chain_page.TABS` 가 AI 5단 안의 탭 순서의 단일 출처. 메인에는 `ai_stack.html` 하나.


## 📊 실적 발표 결과 — TenQ 방식 개편 3단계 (2026-12-26)
- `bot/earn_results.py`(수집·판정·반응·카드) · `earn_results_page.py`(`earnings_results.html` + 종목 화면 '실적' 탭 맨 위 카드 + 실적 화면 넷이 같이 쓰는 탭 줄 `bar`) · `GET /api/earn_card`. 저장 `~/.tradingagents/earn_results.db`. 비용 0.
- 판정: 한국 영업이익(없으면 순이익) · 그 밖 EPS(없으면 매출), 화면 자릿수로 반올림해 견준다(`verdict` — 주간 달력의 ▲▼ 도 같은 함수). 예상이 적자·0 근처면 차이 %는 비운다.
- 한국: DART 저장분이 '누가 냈나', WISEreport 가 '예상·실제'. 발표일 ±5일이면 같은 발표로 본다. 매달 내는 회사의 월 실적과 정정 공시는 뺀다. 예상이 늦게 올라오면 열흘 동안 다시 본다.
- 반응 창: 장전 (전날→그날) · 장후 (그날→다음 거래일) · 모름 (전날→다음 거래일). 한국은 DART 가 시각을 주지 않아 늘 이틀. 시장 등락은 빼지 않는다.
- 메인 메뉴에 새로 넣지 않았다 — 들어가는 길은 실적 캘린더의 탭과 날짜 칸.

## 🎯 증권사 목표가 — TenQ 방식 개편 4단계 (2026-12-26)
- `bot/targets.py`(저장·셈) · `targets_page.py`(`targets.html` + 종목 화면 '리서치' 탭 맨 위 카드) · `GET /api/targets`(저장분만). 저장 `~/.tradingagents/targets.db`. 비용 0.
- 원천은 이미 받던 것: `market_overview` 의 날짜별 `kr_*.json`(네이버) · 야후 `upgrades_downgrades`(`targets.keep` 을 메인 위젯·종목 스냅샷이 부른다 — 새 호출 0) · 관심·보유 해외만 하루 한 번.
- 야후 목표가 칸(`currentPriceTarget`·`priorPriceTarget`)은 문서로 확인하지 못했다 — 있으면 쓰고 없으면 화면·감사가 '의견 변화만' 이라고 말한다.
- 미국 현재가: 나스닥 표가 막히면 목표가가 있는 종목만 야후 일봉으로 받고, 둘 다 안 되면 사유(HTTP 코드)를 남긴다. 점검은 야후 요청 제한을 사흘 넘게 하나도 못 받았을 때만 ❌ 로 센다(2026-12-26).
- 평균 = 증권사마다 180일 안의 마지막 하나 · 한 달 변화 = 같은 증권사끼리만 · 2.2배 넘게 벌어지면 '기준 바뀜'(분할).
- 들어가는 길: 실적 화면 탭 줄 · 메인 '최근 리서치 액션' 옆 링크 · 종목 화면. 메인 메뉴에는 넣지 않았다.

## ⚖️ 종목 비교 — TenQ 방식 개편 5단계 (2026-12-26)
- `bot/compare.py`(회사 한 곳의 숫자) · `compare_page.py`(`compare.html`, 정적 껍데기) · `GET /api/compare?ticker=`(화면이 회사마다 따로 부른다). 최대 5곳, 새 원천·AI 0.
- 배수는 원천 값을 섞지 않고 모든 회사를 같은 식(시가총액 ÷ 최근 네 분기)으로 만든다 — #32 가 막는 것은 한 열에 원천 값과 자체 계산이 섞이는 것이다. 통화가 다르면 원화를 거쳐 나누고, 환율을 못 받으면 비운다.
- 현재가·시총은 `build_live_quote` 의 `raw`(종목 화면과 같은 규칙) · 재무는 `longfin` · 목표가 `targets.card` · 발표 `earn_results.card`.
- 주소 `#t=A,B,C` 가 목록이고 `#add=A` 는 지난 목록에 더한다(종목 화면 '10년 재무' 의 링크).
- 주가와 매출 비교 그림은 '처음보다 몇 %' 를 **비율 축**(로그)에 그린다(사용자 2026-12-26). 금액 축이면 스무 배 오른 한 곳이 나머지를 바닥에 붙인다.

## 🗒️ 홈·기록 연결 — TenQ 방식 개편 6단계 (2026-12-26)
- `bot/notes.py`(노트 저장·연결·손볼 것) · `ticker_flow.py`(종목의 일곱 걸음 + 홈의 '오늘 챙길 것') · `notes_page.py`(`notes.html`, 종목 화면 '기록' 탭·걸음 줄, 홈 블록). 새 원천·AI·타이머 0 — 저장분만 읽는다.
- 저장 `~/.tradingagents/notes.db`(이 서버에만). 하루 첫 저장 전 `notes_backup/` 사본 14개 · 지운 노트 30일. 적을 때의 주가를 같이 남긴다.
- 연결은 글 속 `[[회사]]`·`#주제` 로만 만든다. 회사를 못 찾은 `[[이름]]` 은 주제로 둔다. 카드 메모(`memos.json`)는 읽기만 한다.
- 손볼 노트: 기한 3일 안 · 마지막 노트 뒤 새 실적(그 회사의 가장 최근 노트에만) · 외딴 노트.
- `GET /api/notes·note_docs·ticker_flow·my_day` · `POST /api/note_do`. 점검 `python -m bot.notes --check`.
- 종목 상세는 core→full 두 번 들어온다: 탭 내용은 두 번째에도 다시 그려야 하고(컨콜·실적·리서치가 '불러옵니다' 에 멈춰 있었다), 보던 탭은 걸음 줄 스크립트가 되살린다.
- 메인 메뉴에 새로 넣지 않았다 — 들어가는 길은 홈의 '오늘 챙길 것', 실적 화면 탭 줄, 종목 화면.
- '일정'·'곧 발표' 는 `earn_results.db` 의 `due` 표를 읽는다: 미국 = 나스닥·Finnhub 달력(이번 달·다음 달), 한국 = 메인 화면이 받아 둔 예정일 저장분, 일본·홍콩·대만·중국 = 야후. 하루 두 번(07:20·18:40).

## 🏭 산업분석 (2026-12-26)
- `industry.html`(모아 보기, 메인 메뉴 하나) + 산업마다 한 장. 석유화학·자동차·제약바이오·의료기기·화장품에 반도체 소부장·조선·방산우주·원전 ESS·전자부품·인터넷통신·금융·건설기계·철강비철·음식료·의류·유통여행·게임엔터를 더해 18개(사용자 2026-12-26), 에너지·2차전지 소재·반도체 칩·농업비료·물류철도·환경수처리를 더해 24개(2026-12-30) — 등록된 산업은 `industry_catalog.industries()`.
- 산업 더하기: `bot/industry_<이름>.py`(분야·회사·근거·단계 낱말·마진 품목·설비) → `industry_catalog.industries()` 한 줄, `SOON` 에서 빼기. 엔진·화면은 `chain_map`·`chain_page` 를 같이 쓴다.
- 원료 마진이 뜻있는 산업만 `margin`, 나머지는 `exports`(품목별 수출 — 최근 석 달 전년비를 물량·단가로 가른다, `industry.flows`). 코드 앞 `<` 는 수입.
- 2022년 품목번호 개정(2026-12-27): 새 번호는 `unit_price.OLD` 의 옛 번호에서 2015~2021년을 받아 잇는다. 품명으로 골라 이은 것은 두 해 금액비 0.7~1.4 일 때만, 안 맞으면 잇지 않고 `--check` 가 옛 번호의 10자리 품명을 찍는다. 번호는 같은데 담는 물건이 바뀐 것은 `MOVED` 문구로 알린다. 근거 = 세계관세기구 2022↔2017 연계표(일본 세관 게시본).
- 마진 = 관세청 수출단가 − 원료 수입단가(`trade/unit_price.py`, 2015년부터 월별, `export_flow.db` 의 `price` 표). 한 달 500톤 미만은 비운다. 수율·가공비가 빠진 값이라 방향과 과거 위치로만 읽는다.
- 회사 분기 숫자의 원천: 한국 DART · 미국 SEC · 대만 거래소 공시(`longfin.recent`/`pair`, 휴머노이드·AI 5단·메모리 사이클도 같다) · 그 밖은 야후. 야후는 분기 손익을 빈칸으로 주는 날이 잦다(서버 실측 2026-12-26).
- 회사 숫자는 매출 전년비 + 영업이익률(`~/.tradingagents/industry/num.db` 의 `op` 표). 대만은 월매출이라 이익률이 없다.
- `plants` 표는 산업마다 이름을 바꿔 쓴다(`plant_head`) — 설비 증감, 공장 변화, 허가·정책 일정. 회사가 없는 줄은 `tk` 를 비우면 눌리지 않는다.
- 단계 이름은 산업마다 다르다(석유화학 = 시행·실적 / 확정 / 협의·시운전 / 계획). 인용문에 그 단계의 말이 없으면 낮춘다(`says`).
- 은행·증권·보험(`Industry.net`)은 매출에 외환·파생 거래액이 섞여 순이익(지배주주)으로 견주고 이익률은 비운다. 수출이 없는 산업은 `no_export` 에 까닭을 적는다.
- 조사는 산업을 나눠 화~금요일, 한 번에 5개까지(사용자 2026-12-26 — 옛 수·목·토·일. 월요일은 AI 5단·전문가뷰라 비우고, 공급망 트래커가 있는 화·금은 4개). 첫 목록의 근거 34건은 검색으로 찾았고 원문은 서버가 대조한다.

## ⏱ 갱신 주기 조정 (2026-12-26, 사용자 엑셀 '내 결정')

부하를 줄이려고 화면별 갱신 주기를 사용자가 정했다. 옛 값 → 지금 값.

| 화면 | 옛 | 지금 | 손잡이 |
|---|---|---|---|
| 🌍 메인 · 🏯 ASIA | 30초 | 5분 | `telegram_bot.MARKET_REGEN_SEC` |
| 📋 DART 원문 재시도 | 5분 | 30분 | `dart-feed-backlog.timer` — 새 공시(`dart-feed.timer`)는 알림이 걸려 있어 1분 그대로 |
| 52주·급등락·상한가·테마·업종·장전장후·NXT | 3분 | 5분 | `LIGHT_BOARD_WARM_SEC` 기본값 |
| PPI·CPI·유동성·시장타이밍·Breadth·Bollinger·경제캘린더 | 3시간 | 6시간 | `_BOARD_REGEN_HOURS`(화면 문구도 같이) |
| 🔁 메모리 사이클 | 하루 4번 | 08:00 KST | `memory-cycle.timer`(소비 트렌드에서 분리) |
| 🛍️ 소비 트렌드 | 하루 4번(AI 는 주 1회, 요일 미정) | 자료 매일 08:30 KST · AI 새 후보 찾기 금 07:45 KST | `consumer-growth.timer` · `consumer-find.timer` |
| 💹 대만 월매출 | 매시 | 1~12일 매시 · 그 밖 07:12 KST | `tw-revenue.timer` |
| 🌏 수출입·나라별 보드 | 5분 | 10분 | `trade-bot-dashboard-refresh.timer` |
| 💼 자산·가계부 | 2분 | 10분 | `tg_poll_listener.PORTFOLIO_EVERY` · `portfolio-watch.timer` |

- FRED 이력 캐시(2.5시간)는 늘리지 않았다 — 늘리면 배포 재시작이 캐시를 물려받아 최대 11시간 묵은 값을 그린다.
- 방문했을 때 새로 받는 경로(화면을 열어 두면 30초마다 다시 묻는 장중 보드)는 바꾸지 않았다.

## 새 화면 한 번에 채우기 · 종목 비교 묶음 (2026-12-26 · 지금 104개)
- 종목 비교 묶음은 `bot/compare_sets.py`(분야 7개 · 묶음마다 2~5곳). 티커는 산업분석·AI 5단·휴머노이드·소비 트렌드 명부와 회귀로 대조하고, 명부 밖은 테스트에 하나씩 적는다.
- `bot/scripts/fill_all.py` — 무료 자료(대만 월매출·메모리·소비 무역·실적 발표·목표가) → `maps()` 25곳(산업 18 + AI 5단 5 + 휴머노이드 + 에이전트) AI 조사 → 소비 트렌드 새 후보. `chain_map` 의 하루 한 번 표시(`GAP`)를 같이 써 정기 실행과 겹쳐도 두 번 묻지 않는다.
- Claude 구독만(`claude_only` 가 `backup=False` 로 고정). 한도가 차면 5시간 5분 뒤 막힌 곳부터, 다섯 번까지. 03~09시는 쉰다(아침 브리핑 몫). 알림은 정기 실행만 보낸다.
- 뺀 것: 전문가뷰·공급망 트래커(12-25 에 이미 돌았고 비싸다) · 컨콜(Alpha Vantage 하루 횟수가 정해져 있어 매일 14:20 이 나눠 받는다).
- 시작은 `install.sh` 가 `first-fill.service` 를 한 번. 끝나면 `~/.tradingagents/first_fill.done`.

## 새 화면 최종 점검 — 얇은 분야 보강 · 상장이 끝난 회사 찾기 (2026-12-26)
- 사용자 "방금 보강한것처럼 … 요 일주일동안 새롭게 만든 여러개의 대시보드들을 점검하고 보강". 분야마다 회사 수를 세어 5곳 이하인 곳부터 채웠다. 이름과 코드가 검색에서 함께 확인된 곳만 넣었다.
- **상장이 끝난 회사**: 현대홈쇼핑(2026-06-30 현대지에프홀딩스와 주식교환 완료)·신세계푸드(2026-07-23 이마트 완전자회사)가 목록에 남아 있어 뺐다. 동양생명도 2026-08 상장폐지라 넣지 않았다. DART 이름 대조는 이런 곳을 못 잡는다(이름·코드가 DART 에 계속 남는다).
- 한국 수출 품목의 후보 회사(`trade/export_catalog.py`)는 이름만 적어 상장 목록에서 코드를 찾는다. 통합·개명·상장폐지된 이름(HD현대건설기계·HD현대인프라코어 → HD건설기계 2026-01, 효성첨단소재 → HS효성첨단소재, 동원F&B 2025-07 상장폐지 등)을 바로잡았다. 이쪽은 `cd ~/stock-trade && .venv/bin/python -m trade.factory_sites` 의 '상장 목록에 없는 후보' 줄이 말한다.
- `bot/listing.py` 가 새 화면들의 명부 전부를 `targets.db` 의 하루치 전 종목 종가(한국 KRX · 미국 나스닥 표)와 대조하고 `new_boards_audit` 의 '상장 여부' 줄이 말한다. 표가 덜 온 날은 판정하지 않는다. 거래정지 종목도 그 표에 없으므로 `sort_out` 이 KIS 종목 마스터(`kr_stock_flags`, 시세가 없는 한국 회사가 있을 때만 · 캐시에 안 씀)의 거래정지 표시로 가른다 — 정지는 남겨 두고, 마스터를 못 받으면 ❓(2026-12-27: 더존비즈온 2026-07-15 · 세아특수강 2026-02 상장폐지라 빼고 세아홀딩스를 넣음 · 대동·엔켐·크라우드웍스는 거래정지라 유지). 못 보는 것: 일본·유럽·대만·중국 종목, 미국 장외(다섯 글자 F·Y 끝).

## 📌 요청 묶음 (2026-12-30)
- **메모리 사이클**: 추이 버튼에 낸드 수출액·TSMC 월매출(`mc.TSMC`, 참고 신호 — 판정 제외) 추가. 현물가는 싣지 않는다 — 트렌드포스 약관(2026-12-30 확인)이 웹 크롤러 수집을 서면 동의 없이 금지한다. 화면에는 링크만.
- **네이버 검색 API 축소**(2027-01-25 16:00 KST): `naver_news_client.search` — 그 전엔 최신순 한 번, 그 뒤엔 정확도순 20건×3쪽을 받아 우리가 최신순으로 정렬. 최신순이 먼저 거절(400)돼도 같은 길. 보유종목 News 는 최근 이틀 기사가 없으면 구글 뉴스로 채운다.
- **산업분석 매출**: `Chain.pull_numbers` 가 공급계약 공시로 들어온 회사까지 묻고, `industry.fill` 이 날마다 25분 안에서 비었거나 엿새 넘은 회사를 채운다. 감사 판정은 우리 목록의 회사로만 하고 나라별 결측을 적는다.
- **감사**(`new_boards_audit`): 실패한 유닛은 저널의 사유 한 줄을 같이 적고, Claude 주간 한도는 풀리는 때와 많이 쓴 작업을 한 줄로 말한다(`claude_sub.limited`). 새로 넣어 첫 수집 전인 수출 품목은 멈춤과 가른다. 공장 위치를 한 번도 못 읽은 회사 비율도 잰다.
- **빅테크 설비투자**: `CAPEX_ABROAD`(중국 알리바바·텐센트·바이두 / 네이버·카카오·네비우스) — 달러는 오늘 환율, 전년비는 그 나라 돈, 분기 비공개 회사는 한 해 값. 미국 합계에 섞지 않는다.
- **유럽 업종 등락**: 스톡스 유럽 600 업종 ETF 19개(iShares, 독일 거래소) — `etf_sector_client` "EU". 같은 날 봉끼리만 줄 세우고, 못 받으면 사유를 남긴다. 나라별로 나누지 않는다(사용자).
- **실적 발표 결과**: 일본·대만·중국·홍콩 탭. `sync_asia_back` 이 회사마다 한 달에 한 번 야후 실적표에서 지난 60일을 채운다(한 번에 60곳).
- **컨콜 날짜**: 발표문에 시각만 있으면 발표일과 같은 날로 보고 그렇게 적는다(`call_day.clocked`). 찾기 화면은 못 찾은 까닭·발표일도 적는다.
- **품목**: 산업별 품목별 수출 131개 → 271개(석유화학은 마진과 함께), 한국 수출 목록 138개 → 191개. 새 번호는 하루 세 번 도는 수집기가 며칠에 걸쳐 채운다.

## 📌 추천 적용 (2026-12-30)
- **산업 여섯**: `bot/industry_{energy,cell,chip,agri,logi,env}.py`. 회사는 한국·미국·일본·중국·대만·홍콩(+유럽 몇 곳)이고 코드는 거래소 상장 목록·공개 종목 목록과 이름을 대조한 것만. 새 산업은 이미 있는 산업과 겹치지 않게 무엇을 어디서 보는지 파일 머리에 적었다.
- **조사 요일**(2026-12-30 다시 정함: 화~일 07:30 하루 넷, 차례는 `industry.ORDER`. 아래는 그 전 기록): 24개라 화~금 하루 6개(`industry.MAX_RUN`), 서비스 상한 12600초(25분×6 + 매출 채우기 25분). 산업마다 한 주에 한 번 묻는 것은 그대로다.
- **자동 요약 다섯**(`bot/data_digest_more.py`, 30분마다 도는 `watchlist-check` 안): `er` 내 종목 실적 발표(값이 들어온 뒤에만) · `tg` 목표가 큰 변경(내 종목 10%, 그 밖 25%) · `cx` 빅테크 설비투자 새 분기 · `cl` 정책 시행일 이레·하루 전 · `ct` 소비 트렌드 새 후보. 표시는 이름 목록, 23~07시는 쉰다. 조건 알림 화면에서 하나씩 끈다. AI 0·새 수집 0.
- **DART 색**(사용자가 추천안을 받아 바꿈): 시설투자 15% 는 호재→판단, 연간 매출 −20%·영업이익 −30%·적자전환은 악재, 매출과 이익이 반대면 판단, 공급계약 해지(매출 10%↑ 또는 비율 모름, 유동성공급 제외)는 악재. 옛 '증가만' 규칙(2026-06-12)은 대체됐다.
- **트렌드포스**: 자동 수집은 약관이 막아 링크만. D램 현물가는 하루 세 번, 낸드 현물가는 무료 화면이 주 1회꼴, 고정거래가는 월말(2026-12-30 확인).

## 🇪🇺 유럽 추가 (2026-12-30)
- 사용자 "유럽도 추가할수 있는건 해줘". 단일 출처 `bot/eu_universe.py`: 16개국 거래소 512종목(대형주 352)의 야후 코드·한글 이름·업종. 공개 목록(FinanceDatabase)에서 본국 상장분만 골랐고 이름은 손으로 적어 번역 비용이 없다.
- **원천을 야후로 한 까닭**: TradingView 스캐너가 나라별 업종 분류까지 주지만, 2026-11-30 에 TradingView 가 그 스캐너를 쓰던 공개 라이브러리(tvscreener)에 중단 요구를 보냈고 다른 라이브러리도 PyPI 에서 내려갔다. 그래서 쓰임을 늘리지 않았다. **섹터혼합·심리지도·섹터종목은 유럽을 넣지 않았다**(5개국이 같은 분류여야 비교가 된다). 이 세 화면이 이미 쓰는 것을 계속 쓸지는 사용자 결정.
- 넣은 곳: `/eumovers` 급등·급락 · `/eu52` 52주 신고저(일봉 한 번으로 둘 다, 유럽 장중 30분마다 `highlow-scan` 매시 15·45분) · 볼린저(대형주) · 시장타이밍(EXSA.DE) · 실적 일정(홈·달력, 6시간마다)·발표 결과 · 조건 스크리너 `eu` · 종목명 옆 등락률(`live_pct`, 저장분) · 자산·관심종목의 나라 구분 · 산업분석 회사 41곳.
- 규칙: 시장 코드 "EU" 는 이 목록을 쓰는 화면만 쓴다. `detect_market` 은 유럽 종목에 그대로 "US" 를 준다. 가격은 그 나라 통화(런던은 펜스), 거래대금·시총은 유로. 시총은 야후가 종목마다 따로 물어야 해서 급등락·신고저에는 뺐다. 휴장 판정은 독일 달력.
- 안 넣은 곳: PPI·CPI(미국 품목별) · Daily Byte(한·미) · 장전·장후·NXT(원천이 한·미만) · Breadth 전략·Alpha·모의투자(한·미 자료로 검증한 것). 목표가는 이미 '유럽·기타' 로 받는다.
- 주기는 미국과 같게(사용자 2026-12-30 "미국이랑 똑같이"): 신고저·급등락은 장중 30분마다(매시 15·45분), 실적 일정은 6시간. 미국 급등락의 30초는 네이버 순위라서인데 네이버에 유럽이 없어 30분으로 둔다.
- 점검: `python -m bot.eu_universe --check`(저장분) · `--probe`(야후를 한 번 받아 못 받는 코드를 댄다).

## 📑 분기실적분석 (2026-12-31)

사용자 2026-12-30: "Dart 옆에 분기실적분석 … 각 회사별 분기보고서를 기준으로 어떤 기업이 달라졌는지". 2026년 3분기 보고서부터.
- 수집 `bot/quarter_report.py`(DB `~/.tradingagents/quarter_report.db`, 나라마다 구운 `quarter_report_{KR…}.json`) · 화면 `bot/quarter_report_page.py` · API `/api/quarter_report?m=KR|id=KR:005930` · 타이머 `quarter-report` 매일 20:40 · 점검 `new_boards_audit.quarters`.
- 값은 (항목, 시작, 끝) 으로 저장하고 석 달 값은 볼 때 만든다(`flow`): 그대로 → 같은 시작의 누적 차 → 연간 − 앞 세 분기. 재료가 없으면 비운다. 반기만 내는 회사는 `step`=6 으로 직전 반기와 견준다.
- 한국: `list.json`(정기보고서 전 시장) → 회사당 재무 2 · 직원 3 · 원문 2(다음 분기부터는 1·1·1). 하루 6,000번 상한, 다른 수집과 합쳐 13,000번이면 멈춘다. `frmtrm_q_amount`(1년 전 석 달)가 같은 응답에 온다. 재고 종류는 합계가 재무상태표와 맞는 표·열만 쓴다(단위·열을 짐작하지 않는다). 시가총액·업종·시장은 낸 날의 KRX 업종 분류표(pykrx `get_market_sector_classifications`).
- 새 문장: 다섯 글자 토막의 절반 넘게 직전 보고서에 없던 것(숫자는 빼고 잰다) → 갈래 낱말로 추림. AI 0. 직전 보고서 글만 압축해 남긴다.
- 미국: SEC frames(표 하나에 전 회사) + 현금흐름은 회사별 companyconcept. 중국: 동방재부 `RPT_DMSK_FN_*`(누적). 일본·대만·홍콩·유럽: 야후, 큰 회사만.
- 시가총액 고르기: 나라 돈으로 구간을 나누고(`CAPS`, 한국 500조~1천억 미만 12칸) 회사가 있는 구간만 회사 수와 함께 보인다. 아래 묶음은 '이만큼 이상 모두'. 유럽 시가총액은 `world_sectors` 유럽 표(유로)에서 읽고, 나중에 온 값은 빈칸만 채운다.
- 시가총액은 가장 최근 마감일 값이다(사용자 2026-12-31 — 전에는 보고서를 낸 날·받은 날). 화면 자료를 만들 때 덧입힌다: 한국 = KRX(`pull_kr_caps`, 마감 1시간 뒤부터 하루 한 번, 1,500종목 미만이면 30분 뒤 다시), 나머지 = `world_sectors` 나라별 표. `quarter-live`(평일 07:00~20:38, 2분)와 20:40 수집이 새 날이 온 나라만 다시 만든다(`recap`).
- 엑셀은 브라우저가 만든다(`bot/xlsx_js.py`, 서버 호출 0). 지금 조건에 맞는 회사 전부 + 업종별 시트.
- '좋은 신호만 세 가지 이상'·'나쁜 신호 두 가지 이상' 은 신호처럼 고를 수 있다(`good3`·`bad2`, 판정은 `has` 한 곳).
- 미국 대상은 `us_all` — 등락 화면용 '가중 제외'(fx) 표시가 붙은 종목도 넣고 SEC 회사 번호로 하나만 남긴다. SEC 묶음표(frames)에 새 분기가 없는 회사는 야후가 채운다(닷새 간격): ASML 같은 해외 회사, 그리고 SEC 숫자 자료에 구멍이 난 회사(2026-12-31 실측 S&P 500 가운데 33곳 — 씨티·넥스트에라·듀크에너지·프로로지스). 한 회사가 왜 안 보이는지는 `--find AMAT`.
- 거래소·지수: `bot/index_members.py`(일주일에 한 번, 개수가 이상하면 앞의 목록 유지, 기본 목록 `bot/index_members.json`). 지수 회사는 순위와 상관없이 수집한다. 유럽은 스톡스 600 가운데 `eu_universe` 에 없던 회사도 넣는다.
- 확인: `python -m bot.quarter_report --check`(저장분) · `--why 005930`(한 회사를 지금 받아 단계마다).

## 🌍 소비 트렌드·에이전트 겹침의 한국·미국 밖 회사 (2026-12-31)

- `trend_catalog._MORE` 가 트렌드마다 유럽·일본·중국·홍콩·대만 회사를 더한다. 나라는 상장 접미로 가르되(`land`) 미국에만 상장한 외국 회사는 본국으로(`_AWAY`).
- 회사 전체 매출만 야후에서 받는다(`consumer_growth.sync_world`, 하루 15분, 회사마다 엿새에 한 번). 확인 `python -m bot.consumer_growth --world`.
- 하루 한 번 그리는 화면은 봇이 시작할 때도 다시 그린다(`telegram_bot._static_pages_regen`) — 배포한 표시가 다음 날까지 안 보이던 것(월별 수입액 숫자)의 원인.

### 분기실적분석 실시간(2026-12-31, 사용자 "빠른 Update 가 중요")
- `quarter-live.timer` → `live_kr`: 오늘 정기공시 목록 1콜 → 새 접수를 `live` 표에 세움 → 줄에 선 모두의 재무제표(`part="num"`) → 화면 굽기 → 직원·원문(`part="txt"`), 각각 시가총액 순.
- DART 재무제표 자료가 접수보다 늦게 열리면(얼마나 늦는지 미측정) 원문부터 싣고 10분마다 다시 묻는다. `--check` 의 '⚡ 실시간' 줄이 접수 확인 → 숫자 → 원문 시각을 적으니 그 간격으로 잰다.
- 정정 보고서는 새 접수라 다시 읽는다(낸 날은 처음 것). 매일 수집과는 `quarter_report.lock` 으로 겹치지 않는다. KRX 시총표는 6시간 재사용.
- 화면은 1분마다 `?at=KR` 로 자료가 바뀌었는지만 묻고, 바뀌면 표를 다시 받는다.

## 🇪🇺 국가별 심리지도·섹터혼합·섹터종목에 유럽, 목표가에 해외 (2026-12-31)
- 유럽 = `eu_universe` 대형주 512곳. `bot/eu_sectors.py` 가 야후 일봉을 `tv_scanner.scan` 과 같은 모양으로 바꾼다(유로 환산, 업종은 `MAP` 으로 TradingView 이름에 맞춤). TradingView 를 쓰지 않는다. 화면은 '대형주만' 이라고 밝힌다(`EU_NOTE`).
- 시가총액 = 종가 × 주식 수. 주식 수는 `~/.tradingagents/eu_shares.json` 에 석 달 보관, 한 번에 300곳씩 받아 80% 를 알아야 굽는다 → 처음 켠 날은 30분 뒤 두 번째 시도에서 완성된다.
- 일봉 한 번에 지난 날도 오므로 빈 세션을 채운다(`world_sectors._fill_eu`, 약 6주) — 다른 나라처럼 '놓치면 못 받음' 이 아니다.
- 섹터종목: 한·미 = 섹터 ETF 보유(`HOLD_MARKETS`), 일·대·중·유럽 = 섹터별 시가총액 상위 15(`world_sector_pages.top_by_cap`, 비중 칸 이름 '섹터 몫'). 한 주 원본을 메모에 붙들지 않고 상위 종목만 남긴다.
- '의약품: 주요' = TradingView `Pharmaceuticals: Major` 의 직역(자기 신약을 파는 회사) → 읽는 자리에서 '제약(신약·오리지널)' 로 고친다(`_LABEL_FIX`).
- 목표가 해외: 홍콩 = Eastmoney 증권사별 목표가, 중국 = Eastmoney 예측 최고·최저 평균, 일본·대만·유럽 = 야후 평균 목표가(3일마다, 표 `cons`). 증권사별 줄이 없는 나라는 상향·하향 수가 없다(`up`/`dn` = None).

## 🧭 Breadth 전략 — 일곱 나라 (2026-12-31)
- 나라·지수·섹터 표본은 `bot/breadth_sectors.py` 한 곳. 한국·미국 표본은 `market_timing._BREADTH_SECTORS`(시장타이밍 카드와 공유), 시장타이밍 카드도 일곱 나라(한·미 밖은 같은 저장분).
- 일본 NEXT FUNDS TOPIX-17(1617~1633) · 유럽 iShares 스톡스 유럽 600 섹터(EXV1~9·EXH1~9·EXI5, Xetra) · 중국 업종 ETF 16 — 야후. 종목명 대조는 VM 에서 `python -m bot.scripts.breadth_etf_probe --market JP|EU|CN_A`.
- 대만 = 거래소 업종지수 27(FinMind `TaiwanStockPrice`, 합친 지수 셋은 뺌). 무료 한도(402)에 걸리면 받은 것은 두고 못 받은 것만 다음에 묻는다.
- 홍콩 = 대표 종목 묶음 16섹터 동일비중 지수(`basket`) — 섹터 ETF 도 무료 업종지수 이력도 찾지 못했다. 회사는 항셍지수 구성 목록과 레포 목록에 있는 것만.
- 한국·미국 밖은 끝난 거래일까지만 쓰고 `~/.tradingagents/breadth_strategy/series_{나라}.json` 에 두어 하루 한 번만 받는다. 섹터를 1/4 넘게 못 받은 날은 월말 신호를 굳히지 않는다.
- 심리 지표는 한국 VKOSPI · 미국 F&G 만. 다른 나라 카드엔 싣지 않는다.

## 🌏 빠진 나라 채우기 (2026-12-31)
- 국가별 3보드에 홍콩: TradingView `hongkong`(기호 `HKEX:700` → `0700.HK`). 위안 창구(8로 시작하는 다섯 자리)는 뺀다. 재무를 위안으로 적는 본토 회사는 등락 가중에 **넣는다**(빼면 큰 은행이 다 빠진다).
- `market.detect_market` 은 유럽 접미(.DE 등)를 여전히 'US' 로 본다(분석 엔진 계약). 화면 쪽은 `eu_universe.is_eu` 로 가른다: `live_pct.market_of`='EU', `world_quote` 는 유럽을 네이버에 묻지 않음, 야후 .info 가 막히면 `eu_universe.quote`(대형주만).
- 분기실적 탭은 유럽에서 원래 동작했다(야후 손익, 미국 갈래).
- 새 보드·목록의 나라 누락은 `tests/test_all_lands_20261231.py::test_every_board_list_has_all_seven` 이 잡는다.
- 보유종목 News 의 하루치 표(`_PREV_MK`)엔 홍콩·유럽을 넣지 않았다 — 그 두 곳은 야후 일봉 경로가 이미 채운다.

## 🔎 하루치 점검에서 고친 것 (2027-01-01)

2026-12-30 에 배포한 것들을 실제 원천(SEC·동방재부)으로 다시 돌려 보고 찾았다.

- **홍콩 종목이 시가총액 1위 텐센트 다음 바로 AIA** — `tv_scanner` 가 모든 나라에 `is_primary` 를 걸어 주 상장이 상하이·런던·뉴욕인
  회사(알리바바·건설은행·공상은행·HSBC·차이나모바일)가 통째로 빠졌다. 홍콩은 그 조건을 걸지 않는다(`ALL_LISTED`). 대신 위안 창구(8xxxx)와
  시범 거래 미국 주식(433x)을 뺀다. 다른 나라는 `--probe` 가 뺀 큰 종목을 같이 찍는다(미국의 ADR 이 빠지는지는 재고 나서 정한다).
- **분기실적분석 미국**: SEC 묶음표(frames)는 달력 분기마다 회사당 한 줄이라 분기가 달력과 어긋나는 코스트코는 직전·1년 전이 비었다 →
  매출·순이익이 빈 회사만 회사별 이력으로 채운다(`fill_us`, 분기마다 한 번). 11~12월에 분기를 닫은 마이크론·코스트코는 이번 달력 분기를
  묻지 않아 석 달 늦었다. 설비투자 항목 이름이 다른 회사(릴리·버라이즌)와 '계속 영업' 이름을 쓰는 회사(AT&T)는 FCF 가 비었다. 전력회사 매출 이름도 더했다.
  은행처럼 원래 영업이익·설비투자 항목이 없는 회사는 그대로 빈칸이다.
- 미국 종목표에 해외 회사의 미국 상장분(TSM·ASML 등)과 같은 회사의 다른 주식(GOOG·BRK.B)을 넣었다. 등락 가중에서는 뺀다(두 번 세지 않게) — `tv_scanner.twins`.
  분기실적분석은 같은 회사를 두 번 싣지 않게 이 줄들을 건너뛴다. 중국 B주(900xxx·200xxx)는 뺀다.
- 홍콩·일본·대만·중국 큰 회사 400곳씩의 이름을 한글로 옮긴다(`world_sector_pages.ko_names`, 한 번 옮긴 이름은 저장).
- Breadth 일본은 업종 ETF 대신 JPX 목록의 TOPIX-17 업종마다 큰 회사 10곳을 같은 비중으로 묶는다(`breadth_sectors.japan`). 묶음을 못 만들면 그 업종만 ETF 로 돌아간다.
- 분기실적분석에 해석을 더했다(AI 비용 0, `quarter_report.signals`·`say`·`themes`·`record`): 성장이 빨라짐/느려짐(직전 분기의 1년 전 대비와 견줌) ·
  이익이 더 빨리 증가 · 팔아도 덜 남음 · 현금이 안 들어옴(은행·보험·증권 제외) · 2년 새 최대(기록 2년 이상만) · 회사마다 한 줄 해석 ·
  맨 위 '눈에 띄는 것' · 업종 지도(매출 증가율 × 이익률 변화) · 같은 업종 안 순위 · 여러 회사가 새로 적은 말 · 보고서 낸 날 고르기 · 재고가 몇 달치 매출인지.
  새 신호는 `SIGNS` 와 `signals` 를 같이 고친다. 한 줄 해석은 신호와 같은 값으로만 짓는다.
- 볼린저는 Breadth 처럼 나라별 한 줄 표 + 나라 단추로 하나씩 본다. 차트를 그린 뒤에 숨긴다(먼저 숨기면 폭이 0 이다).
- **Breadth 새 다섯 나라**: 지수를 못 받은 날 그 나라가 통째로 비었다 → 지난번 자료를 그 날짜 그대로 보이고, 대만은 야후 지수(^TWII)로 한 번 더 묻는다.
  시장타이밍·Breadth·점검이 잇따라 같은 것을 받던 것은 50분 안이면 저장분을 쓴다. 사흘 넘게 멈추면 `board_audit` 가 ❌.

## 🔁 배포 뒤 다시 검토해 고친 것 (2027-01-01)
- **상대 거래대금의 판(`world_sectors.UNI_VER`)** — 하루치 집계에 종목 고르는 규칙의 판을 적고 같은 판끼리만 견준다. 새 판 20일이 쌓이기 전엔 30일 평균 거래량 근사(화면이 '근사' 라고 적는다). 규칙을 또 바꾸면 이 숫자를 올린다.
- **미국 업종 등락** — 주 상장이 다른 나라인 회사는 통화와 무관하게 거래대금에만 넣는다(셸·아스트라제네카는 달러로 결산해 통화로는 안 걸러졌다). 규모 순위 30·100·500 자리도 차지하지 않는다. 홍콩은 시총이 홍콩달러로 온다(2026-12-31 실측: HSBC 시총÷종가 168억 주) → 달러·위안 결산 회사도 가중에 넣는다. 위안 창구(80941)와 B주는 `twins` 로 대표를 고르기 **전에** 뺀다 — 뒤에 빼면 차이나모바일·알리바바·CNOOC 가 가중에서 빠진다(같은 날 실측).
- **분기실적** — 현금 신호는 1년 전 현금흐름을 알 때만 · 재고 종류를 모르면 '완제품' 이라 하지 않는다 · 겹친 신호는 이익·매출·현금·재고처럼 갈래로 센다 · 홍콩 업종은 국가별 보드의 저장분에서 · 원래(영문) 이름으로도 찾는다 · '2년 새 최대' 에 필요한 11개 분기와 3개년을 처음 한 번 받는다.
- **SEC 거절(429)** — 20초·60초 쉬고 다시 묻고, 그래도 안 되면 받은 데까지 저장하고 다음 실행이 처음부터 다시 받는다. 회사별 현금흐름은 못 물어본 것을 '세 번 물음' 에 세지 않는다.
- **한글 이름 저장(`names_kr.json`)** — AI 답을 기다리는 사이 다른 작업이 저장했으면 다시 읽어 합친다.
- **공급망 관련 종목** — 회사 이름의 앞 두 낱말을 대조한다(General Motors 와 General Dynamics).

## 🔢 해외 회사 매출 전년비와 아침 감사 ❌ 6건 (2026-12-31)
- **`bot/abroad_quarters.py`** — 일본·유럽·중국·홍콩 회사의 최근 분기와 한 해 전 같은 분기. 산업분석·AI 5단·휴머노이드·에이전트가 같이 쓴다. 중국·홍콩은 동방재부 공시 집계(누적에서 앞 분기를 뺀다),
  막히면 야후. 야후에 한 해 전 칸이 없으면 `revenueGrowth` 를 쓰되 `mostRecentQuarter` 가 그 분기일 때만. 배포 전 실측: 우리 목록의 중국·홍콩 130곳 모두 전년비가 나옴. 일본·유럽은 샌드박스에서 야후가 막혀 못 쟀다.
- 홍콩은 `RPT_HKF10_FN_INCOME`(보고 통화)만 쓴다. `RPT_HKF10_FN_MAININDICATOR` 는 금액을 위안으로 바꿔 준다(통화 칸은 HKD 라고 적혀 있다).
- 반기 보고 회사의 이름표는 `2026-06H` → '26년 1~6월'(`bot.period`). 전에는 반기 숫자를 석 달이라고 적었다.
- 매출 채우기는 AI 조사보다 **먼저**, 월요일 화면들(휴머노이드·AI 5단·에이전트)까지 날마다. 전년비가 빈 회사는 다음 날 다시 묻는다.
- 유럽 주식 수: 새로 받은 곳이 있으면 `fill`(30분마다 이어 받기, 화면은 대기) · 하나도 못 받으면 `partial`(❌, 사유와 함께). 공장 위치·새 산업의 매출도 30시간 안에 진행이 있으면 ❌ 가 아니다.
- Claude 구독 줄은 한도 때문에 막힌 횟수(이미 풀림)와 그 밖의 실패(사유)를 갈라 적는다.
- 대유(290380)는 상장폐지 결정 무효 소송에서 져(2026-01 보도) 농업·비료·사료 목록에서 뺐다.

## 🔎 야후 오류 구분 · 다시 옮긴 발언의 날짜 (2026-12-31)
- `abroad_quarters.loud()`: 이 안에서는 yfinance 가 재무 표 오류를 숨기지 않는다. 해외 매출·분기보고서·소비재 수집이 쓴다. 분기보고서는 요청 제한이면 그 자리에서 멈추고 다음 실행이 잇는다.
- 전문가뷰: 기사에 말한 날이 없으면 줄에 `undated` 를 달고 정리 지시문이 '새 발언·태도 변화의 근거로 쓰지 말 것' 이라고 한다.
- `check_era`: 앞선 자리(국정감사·회의·결정문)의 말을 다시 옮긴 줄은 말한 날로 옮긴다(7일 넘게 앞설 때). 정책 결정자는 공식 자리 발언 목록을 같이 주고, 기사 줄을 한 번 더 본다(era 2).
- 보기: `python -m bot.expert_view --find 원점` — 그 낱말이 든 근거 줄과 출처(AI 0). 정책 표의 낱말에 '찬성·반대' 를 더했다(한은 이전에 반대인데 '관망' 으로 적혔다).

## 📦 yfinance 1.9.0 하한 (2026-12-31)
- 야후가 재무 항목을 새 코드로 옮기며 총매출·EPS·주식 수의 옛 이름에 값을 싣지 않는다(yfinance PR #3086·#3102). 1.9.0 미만은 그 줄만 조용히 빈다 — 미국 종목도 같다.
- 올리는 법: `cd ~/stock && .venv/bin/pip install -U 'yfinance>=1.9.0'` 뒤 `stock-bot`·`stock-bot-dashboard` 재시작. 매일 점검(`new_boards_audit` v6)이 판을 본다.
- 실측(12-31): 서버는 1.3.0 이었고 올린 뒤 도요타·도쿄일렉트론·SAP 매출이 왔다. 요약 자료(`.info`)는 429·401 로 막힐 수 있어 통화는 `abroad_quarters.money` 가 숫자에 실린 값으로 채운다. LVMH 는 분기 표가 비어 있다 — `python -m bot.abroad_quarters --raw MC.PA` 로 야후가 주는 이름·기간을 본다.
- 분기보고서: 새 분기의 매출이 비어 있으면 닷새 뒤 다시 묻는다(전에는 다음 분기까지 묻지 않았다).

### 분기실적분석 — 주가와 실적(2026-12-31, 사용자 "바라는건 숫자를 수집하는게 아니라 투자를 통해 이익을 보려는거야")
- `bot/quarter_price.py`: ① 등락 = 트레이딩뷰 전 종목 표(1·3·6개월·1년, 52주 고점), 나라마다 하루 한 번(`perf` 표). 유럽은 월말 값에서 만든다. ② 월말 값 3년치 = 한국 KRX(달마다 하루, 주식 수로 분할 보정 `adjust`),
  나머지 야후 월봉(한 번에 1,500곳, 큰 회사·지수 회사부터, 28일마다 다시). ③ 채점 `score` = 지난 분기마다 신호·숫자 다섯 묶음과 그 뒤 석 달 주가(분기 끝 두 달 뒤, 결산은 석 달 뒤에 샀다고 봄, 나라 가운데 회사 대비) → `quarter_report_score_{나라}.json`.
- 화면: '주가와 실적' 탭(덜 오름·함께 좋음·앞섬·함께 나쁨·싸짐 + 지도 + 채점), 다른 탭엔 주가 칸 하나, 업종 지도 세로축을 1년 주가로 바꿔 움직여 보기, 업종을 고르면 1년 주가 선, 회사를 열면 월말 주가와 분기 영업이익.
- 재고·원재료·직원 신호는 매출·이익과 같은 쪽일 때만 좋음/나쁨, 엇갈리면 방향 0('따져 볼 것'). 한국 지난 2년 매출·이익은 DART 다중회사 주요계정(`fill_kr`, 분기당 25번 안팎)으로 채운다 — 응답 모양은 서버에서 아직 재지 않았다.
- 좁혀 본 뒤에는 `#on` 막대의 '전체 보기'·✕ 와 브라우저 뒤로 가기로 돌아온다. 미국은 시가총액 하한을 없앴다(스팩은 뺌).
- `bot/cme_quotes.py`: CME 선물 13종은 트레이딩뷰(10분 지연) → 야후 일봉 → 사흘 안 마지막 값. 네이버 값이 없거나 등락 0 이면 바꿔 끼운다. 확인 `python -m bot.cme_quotes`.

### 분기실적분석 — 나라별 거래소·지수(2026-12-31, 사용자 "다른나라들도 할수 있는만큼")
- `bot/index_members.py`: 트레이딩뷰 스캐너의 지수 구성(`symbols.symbolset = SYML:거래소;지수`)으로 닛케이 225 · 항셍 · 항셍 중국기업 · 대만 50 · 러셀 1000/2000 · 필라델피아 반도체 · 유럽 나라별 지수를,
  동방재부로 중국 11종을, 일본거래소 상장 목록으로 토픽스와 도쿄 프라임·스탠더드·그로스를 받는다. 개수가 그 지수답지 않으면 앞의 목록을 쓴다.
- 위키백과의 항셍(85곳)·닛케이(223곳)는 낡아 있어 바꿨다(공식 95·225). 항셍 테크는 12-07 에 50종목이 됐는데 트레이딩뷰가 아직 30종목이라 repo 의 50종목(옛 30 + 공식 발표 20)을 쓴다.
- 유럽 회사 목록은 이제 지수에 드는 회사까지(`eu_names`, 펀드 제외) — 새로 들어온 회사 이름은 영문이다. 넣지 못한 것: 대만 중형 100, 창업판지수.

### 분기실적분석 — 한국 수집 순서(2026-12-31)
- `quick_kr`(다중회사 주요계정, 백 곳씩)로 매출·영업이익·순이익을 먼저 싣고 `fill_kr` 로 1년 전·직전 분기를 채운 뒤, `kr_one` 이 큰 회사부터 재고·현금·직원·원문을 읽는다. 원문은 `Ahead` 가 다섯 곳 앞까지 여섯 줄기로 미리 받는다.
- 수집은 20:40 과 02:40 두 번. 아직 원문을 안 읽은 회사는 `why = WAIT_TXT`.

### 외부 레포 검토 — anthropics/crypto-notes(2026-12-31)
Claude 가 쓴 암호학·계산복잡도 연구 노트 223편(양자내성 서명·키 교환, 증명, 벤치마크). 가상자산 시세·투자와 무관하고 원저자도 '다듬지 않은 노트, 보증 없음' 이라 적었다. 채택 없음.

## 🆕 넣을까요? — 화면을 계속 새것으로 (2026-12-31)
- 사용자: "새로운거 할만한게 있으면 물어보는 방식으로 업데이트 계속". `bot/ideas.py` 가 찾고(주 한 번, 질문 둘) 묻고 넣는다. 저장 `~/.tradingagents/ideas.json`(파일 잠금).
- 묻는 것: **새 업종**(산업분석 — 누르면 AI 가 분야·회사 목록을 만들고, 이름과 코드가 전 종목 표에서 함께 맞은 회사만 넣는다. 여덟 곳이 안 되면 넣지 않는다) · **새 분야**(주간 조사의 `new:` 칸) · **설명 바꾸기**(실험실·산업·AI 5단 등 70여 화면을 매주 12개씩) · **새 3D 모형**.
- 인용문이 원문에 글자 그대로 있는 것만 싣고, 사람이 누르기 전에는 화면이 안 바뀐다. 설명은 `fix` 가 바꿔 끼우며, 코드의 글이 그 뒤에 바뀌면 코드가 이긴다. 되돌리기 있음.
- 실행: `bot.industry --sync` 끝(07:30, 막히면 13:30). API `POST /api/idea` · `GET /api/idea_jobs`. 텔레그램 자동 요약 종류 `id`. 점검은 `new_boards_audit` 의 '넣을까요?' 줄.
- 화면에서 넣은 업종은 `industries()` 뒤에 붙고(`industry.refresh`), 조사 요일은 정해 둔 24개를 흔들지 않고 화요일부터 하나씩 붙는다. 품목별 수출은 이어지지 않는다.
- **나머지 목록 화면(2027-01-01, `bot/ideas_more.py`)**: 종목 비교 묶음 · 소비 트렌드 회사와 새 유행 · 대만 연결표와 공급망 단계 · 전문가 · 공급망 트래커 묶음과 검색어 · 한국 수출 품목 · 메모리 사이클 회사. 화면마다 두 주에 한 번 한 질문(한 실행에 둘)으로 '새로 넣을 것'과 '이제 틀린 것(빼기)'을 함께 묻는다.
- 목록 모듈은 `_BASE`(코드) + 넣은 것 − 뺀 것을 `refresh()` 로 **같은 객체에** 채운다 — `TRENDS`·`LINKS`·`STAGES`·`EXPERTS`·`BUCKETS`·`ITEMS`·`FIRMS` 를 import 한 쪽이 그대로 따라온다. 새 항목을 코드로 더할 땐 `_BASE` 쪽에 적는다.
- 뺀 화면: 블로그·외부 사이트(사용자가 직접 고른 구독) · 급등락·분기실적·DART(전 종목·전 공시라 목록이 저절로 바뀐다). PPI·CPI·유동성과 섹터 ETF·유럽 종목은 아래 절에서 넣었다.

## 🆕 넣을까요? — 숫자로 도는 화면 (2027-01-01)
사용자: "CPI, PPI, 유동성보드도 적용되는거지? 안되는것들은 없애고 새로운것은 추가하고 … ETF 들 새로 생기는것들 … 각 나라별로 … 볼린저밴드도 유효한 종목들 기반인가도 리뷰". 코드 `bot/ideas_data.py`(점검·검증·상자) + `bot/ideas_more.BOARDS` 의 `fred`·`etf`·`eu`.
- **두 갈래**: 새로 넣을 것은 AI 가 두 주에 한 번(원문 문장 + 우리 검증), **낡은 것은 AI 없이 한 주에 한 번 우리가 잰다**(`Board.auto` · `ideas_more.autos` · `at["auto_*"]`). 원천이 다섯에 하나 넘게 막히면 판정하지 않고 다음 날 다시 한다.
- `fred`: PPI·CPI·유동성 카탈로그(`fred_boards_catalog.refresh` 가 목록을 제자리에서 바꾼다). 새 지표는 FRED 에 번호가 있고 최근 석 달 안에 값이 있고 3년 치가 있어야 한다. 6개월(분기 12개월) 새 값이 없으면 빼자고 묻는다. 유동성 점수·순유동성 재료 10종은 묻지 않는다(`KEEP_FRED`). 줄의 `sub` 로 세 화면이 제 것만 보인다.
- `etf`: Breadth 전략·시장타이밍 시장 폭·국가별 섹터종목(한·미 보유 목록)·메인 유럽 업종 위젯이 `breadth_sectors.sectors` 하나를 읽는다. 새 ETF 는 시세 120일 이상, 원문에 종목코드, 이미 있는 것과 하루 등락 상관 0.97 미만, 같은 업종 이름 아님. 미국은 보유 목록을 SSGA 에서 받아 `XL*` 만. 홍콩은 섹터 묶음에 회사 추가. 일본(TOPIX-17)·대만(거래소 지수)은 저절로 바뀐다. 21일 새 값이 없으면 빼자고 묻는다.
- `eu`: 유럽 대형주 목록(`eu_universe.ALL`/`BIG`) — 볼린저·심리지도·섹터혼합·섹터종목·급등락·신고저. 트레이딩뷰 유럽 전 종목 시가총액 400위 안에서 없는 회사, 시세가 사라진 회사. 다른 나라 목록은 지수 구성종목·상장 목록을 스스로 다시 받는다. 볼린저 카드는 세지 못한 종목의 이름을 적는다(`left_note`).
- 단추를 누르면 저장된 화면에서 상자만 바꿔 끼우고(`repaint`, `<!--ideas-->` 표식) 표는 다음 갱신에 바뀐다. 휴머노이드·에이전트 화면에도 제 제안 상자를 달았다(기록은 AI 5단과 같다).
- 유럽 하루치: `eu_sectors.scan` 은 그날까지로 자른 뒤 판정하고, 주식 수는 트레이딩뷰에 한 번에 묻는다(빠진 것만 야후).
- 분기실적분석의 주가·실적 관계: 분기 끝 **앞** 6개월과 **뒤** 3개월의 등락(그 나라 가운데 회사 대비)이 이익 방향과 얼마나 맞았나를 따로 센다(`quarter_price.match`·`habit`). 네 이름표 = 먼저 / 뒤에 / 앞뒤로 함께 / 따로 노는 편.

## 🗂 연도별 접기 · 표 정렬 · 산업 주가 문단 · 메인 시세 점검 (2027-01-01)

- **연도별 접기** `bot/year_fold.YEAR_FOLD`(#1609 — 브라우저가 이웃한 달 묶음을 감싼다. 같은 스크립트가 Thesis 에도 있다). 공급망 트래커의 `sc-mo` 달 묶음도 여기 들어간다.
  전략 화면의 확정 신호 이력은 표라서 서버가 해마다 표를 나눈다.
- **거래일 달력** `bot/xcal_extra.EXTRA` — 라이브러리가 모르는 휴장일. 끝나기 열흘 전부터 `new_boards_audit` 가 알린다. 중국 2028년 것은 2027년 12월 하순 거래소 공지로 더한다.
- **표 정렬** `bot/table_sort` — 서버(`bot.dashboard_server`)가 내보내는 모든 HTML 에 스크립트 하나를 붙인다(저장된 화면 · 즉석 화면 · 수출입 중계). 자기 정렬이 있는 표,
  한 열에 단위가 섞인 표, 행이 합쳐진 표는 건드리지 않는다. 다시 그려진 표는 머리 글자로 찾아 정렬을 되살리고, '더 보기'가 있으면 다 펼친 뒤 정렬한다.
- **산업 주가 문단** `bot/industry_price` — 분기실적분석이 밤마다 굽는 파일만 읽는다(새 수집 0). 주가가 이익의 방향과 맞은 비율을 분기가 끝나기 전 여섯 달과 끝난 뒤 석 달로
  갈라, 실적과 어긋난 까닭을 그 버릇에 맞춰서만 말한다. 분기 수의 합이 40 이 안 되면 버릇을 말하지 않는다.
- **메인 시세 순서** — 네이버 → (멈췄거나 없으면) 트레이딩뷰 → 야후 일봉 → 사흘 안의 마지막 값. 알루미늄은 네이버 `AA` 가 거래 없는 합금이라 늘 런던 알루미늄(`LME:AH1!`)을 쓰고
  못 받으면 비운다. 두바이유는 네이버 등락이 0 인 날만 다음 달 선물. 팔라듐·달러지수는 트레이딩뷰가 먼저, 그다음 야후 일봉.
- **매크로 카드 단위** — 코인은 업비트 원화라 ₩(야후 달러로 떨어지면 $, 두 이력은 섞지 않는다), 곡물·돈육·면화 선물은 센트라 ¢.
- **오늘 챙길 것** — `due` 에 증권사 예상(EPS·매출)을 같이 저장하고, 목표가는 증권사별 '얼마에서 얼마로', 컨콜은 저장된 정리의 결론·전망 하나를 싣는다.

## 🗂 접힘·경제 캘린더 '넣을까요?' (2027-01-01)

- **연도 접기**(`bot/year_fold.py`): 바로 옆에 붙은 같은 연도의 달끼리만 묶는다. 스크리너처럼 한 화면에 목록이 둘이면 아래 목록의 달이 위 연도로 딸려 가던 것을 고쳤다. `data-yr-fold="closed"` 를 단 상자는 모두 접힌 채 시작한다(스크리너). 분기 GICS 점검은 달 묶음이 없어 서버가 연도 묶음을 그린다.
- **경제 캘린더**(`ideas_more.BOARDS["econ"]`): AI 는 FRED 지표 번호나 미국 회사만 낸다. 어느 발표 묶음인지는 `fred_client.fetch_series_release` 가 답하고, 정해진 주기(주·월·분기)·다음 발표일이 있어야 묻는다. 반영은 `econ_calendar.releases()`·`watchlist()` 가 읽는 시점에 겹친다. 일정이 여섯 달 동안 하나도 없는 지표는 우리가 재서 빼자고 묻는다(`econ_auto`, 셋 중 하나꼴로 비면 원천 장애로 보고 묻지 않는다). 한국·일본 지표는 연은이 발표 날짜를 주지 않아 넣지 못한다.
- **분기실적 지수별 회사 수**: 자료를 1분마다 다시 받을 때 고르는 칸을 다시 그리지 않았고, 한국 수집이 도중에 멈추면 화면 자료를 만들기 전에 끝났다. `qr.recap` 이 DB 회사 수와 화면 자료를 만들 때의 수(`n:KR`)를 견줘 다시 만든다.

## 공급계약 금액 대조·SEC 원문 (2027-01-01)

- `dart_feed._contract_amount`: 원문의 최근 매출액 × 비율과 세 배 넘게 다르면 원문에서 맞는 숫자를 찾고, 없으면 '약 …(매출액과 비율로 계산)'. 금액도 매출액도 없고 비율만 있으면 '유보'. 이미 잘못 구워진 카드(`_wrong_contract`)는 배포 뒤 첫 시작 때 200일치까지 한 번 다시 읽는다.
- `chain_map._agent`: SEC 는 이름을 밝힌 요청만 받아 `edgar_client` 의 이름을 같이 쓴다. 전에는 모두 403 이라 SEC 를 근거로 든 것이 '못 읽음' 이나 버림이 됐다.
- `--check` 가 마지막 조사에서 버린 까닭을 건수로 적는다(`scan_drop`).

## 외부 레포 검토 2027-01-01 (사용자 요청 — 31곳 + Monid MCP)
> README 는 31곳 모두, 소스·스킬 본문은 아래에 적은 곳만 읽었다. 저장소가 밝힌 벤치마크는 독립 검증이 아니다. 이미 본 것: OpenBB(2026-10-22 적용) ·
> akshare(사용 중) · Agent-Reach(python 레포에서 부적합 판정). 아직 아무것도 설치·배선하지 않았다 — 채택은 사용자 결정.

**후보(우리 쪽에서 잰 것)**
- **edgartools**(MIT): 8-K 첨부 99.1(실적 발표문)의 손익표를 그대로 읽는다 — C·MU·AMAT·NVDA 네 곳 시험, 모두 매출 행이 맞게 나왔다. 분기실적분석 미국은
  SEC 묶음표(10-Q·10-K 뒤에야 생김)라 늦다: 큰 회사 50곳의 실적 발표(8-K 2.02) → 보고서 제출 간격은 중앙값 1.5일 · 5일 이상 19곳 · 14일 이상 9곳(AMAT 29일,
  C 23일, NVDA 22일). 6.x 는 파이썬 3.11+ 이고 pyarrow 를 끌고 온다. 첨부 찾기는 `call_day._texts` 에 이미 있다.
- **서버 파이썬 3.10**: 2026-10-01 지원 종료(PEP 619). 3.10 에서 멈춘 판 — akshare 1.18.88(2026-08-13) · google-genai 2.33 · langgraph 1.2.25 · pandas 2.3.3 · numpy 2.2.6 · edgartools 5.62.1.
- **bombadil**(화면을 무작위로 눌러 오류를 찾는다): 우리 화면 3장에 40초씩 약 1,600번 동작 — 잡지 못한 자바스크립트 예외 0, 나온 위반은 시험 폴더에 없는 링크의 404 뿐.
  실행 옵션 `--headless --no-sandbox`, PATH 에 `google-chrome` 이름의 크롬이 있어야 한다.
- **poteto/verification-skill-example**: 화면마다 '무엇이 있나 · 어떻게 가나 · 어떻게 눌러 보나 · 함정' 네 칸의 확인 지도. 매번 새로 짜는 화면 확인 스크립트를 스킬로 굳힐 틀.
- **anthropics/financial-services** 스킬(earnings-preview · thesis-tracker): 발표 전 '볼 것 3~5개 · 세 시나리오 · 옵션이 말하는 예상 변동폭'. 예상 변동폭은 우리에게 없다(`options_client` 에 재료는 있다).
- **qlib · Vibe-Trading**: 프레임워크는 안 쓴다. 가져올 것은 알파랩 가설(실적 서프라이즈 뒤 흐름, 사전등록한 가격·거래량 팩터)과 ⭐ 가 약해졌는지 재는 감쇠 점검.
- **MinerU 4.5**: 전에 'GPU 성향' 으로 뺐는데 이제 CPU 용 작은 모델(약 400MB)이 있다. flash 단계는 한국어 PDF 6쪽에서 글자의 16%만 남겼다(도구 경고) — 지금의 pypdf 보다 낫지 않다.
  basic 단계는 모델 내려받기가 막혀 못 쟀다.
- **memray**: 메모리가 실제로 샐 때 쓸 진단 도구. 지금은 쓸 일이 없다.

**미채택**: brainmaxxing(CLAUDE.md 실수 기록 + 회귀가 같은 일을 한다) · how(explore-codebase 스킬과 겹침) · OpenResearch · WeKnora(Thesis RAG 와 겹침) · dtale · perspective ·
ArcticDB · csp · gs-quant(기관 고객 키 필요) · flint(Spark) · magic-trace(인텔 CPU 추적) · hardcaml · ternfs · python-training(입문 강의) · linkedin-skills · agent-sprite-forge · cinetic · orca ·
NOCA · Decepticon(허가받은 침투시험용, 운영 서버에 쓰지 않는다) · playwright(이미 사용).

**Monid MCP**(대화 세션 전용 커넥터 — 서버 봇은 못 쓴다. 가입 크레딧 $1, 검토에 쓴 돈 0): 무료로 되는 것 = X·레딧·유튜브 자막 검색(하루 200회), 웹 검색·본문 읽기.
유료 중 쓸모 = 특허·논문 검색(건당 $0.00015), 통관 기록(Tendata). 통관은 한국 반도체 장비에 안 맞는다: 한미반도체 2026년 하반기 수입 기록이 미국·대만·싱가포르·말레이시아 0건.
삼성SDI → 미국은 1,476건(품목 줄 수, 회사 이름 일치는 검증 안 함). 보유 종목·개인정보는 보내지 않는다. 유료 호출은 그때마다 사용자에게 묻는다.

## 🧪 실험실 — 3D 모형 (2026-12-26)
- 메인 메뉴 산업분석 오른쪽(사용자 2026-12-26 "단순히 AI 나 휴머로이드만 보는게 아니라 다른 산업까지 모두 포함"). `bot/lab.py`(AI·반도체 모형 다섯 + 회사 잇기) · `bot/lab_models.py`(산업 모형 19) · `bot/lab_more.py`(둘째 묶음 18 — 낸드·EUV·광모듈·데이터센터·OLED·하이브리드차·전투기·방공·위성·잠수함·변압기·풍력·ESS·연료전지·굴착기·수술로봇·임플란트·혈당기) · `lab_shape.py`(물체·색) · `lab_page.py`(`lab.html`). 비용 0: 새 원천·AI 호출이 없고 그리기는 보는 사람의 브라우저가 한다. 회사 매출은 산업분석이 돈 뒤 매일 다시 그린다.
- 부품 튜플의 넷째 칸은 그 부품만의 '볼 것'(이어진 분야의 문장이 다른 산업 이야기일 때만). 화면 차례는 `lab.grouped` 가 같은 묶음끼리 붙인다. 명부에 회사를 더할 때는 검색이나 저장소로 이름·코드가 함께 확인된 곳만 넣는다 — 2026-12-26 에 105줄을 더했고, 코드를 확인하지 못한 JTEKT·레플리젠·독일 머크·마이크로디지탈 등은 뺐다.
- 모형의 모양·설명은 손으로 고친다. 저절로 바뀌는 것은 회사 자료뿐이라 셋을 더했다(사용자 2026-12-26 "신제품이 생기거니하면 업그레이드되는건가?"): 부품마다 **새로 들어온 회사**(처음 명부에 그 분야로 없다가 조사·공시로 더해진 곳 — 이름을 지정한 부품에도 나온다)와 **최근 소식** 3건, 화면 맨 위의 **아직 모형에 없는 새 분야**(`unseen`).
- 은행·게임·유통처럼 눈에 보이는 구조가 없는 산업은 모형이 없다(화면이 그렇게 적는다).
- **화면에서 모형 넣기**(사용자 2026-12-31): 새 분야 옆 '3D 모형 만들기' → `bot/lab_custom.py` 가 Claude(구독, 못 쓰면 Gemini `chain_scan`)에게 웹 검색과 함께 물체 목록을 받아 검사하고(모양·크기·색·분야·회사 대조, 걸리면 이유를 붙여 한 번 고쳐 받음), 서버가 열어 본 근거 문서만 싣는다. 저장 `~/.tradingagents/lab_custom.json`, API `GET /api/lab_jobs` · `POST /api/lab_make` · `/api/lab_remove`. ✨ 표시·다시 그리기·지우기. 한 번에 하나, 45분이 지나면 멈춘 것으로 본다.
- 3D 라이브러리 three.js 0.170.0(MIT)은 `bot/vendor` 에 넣어 두고 처음 그릴 때 화면 폴더의 `vendor/` 로 복사한다(바깥 CDN 에 기대지 않는다).
- 모형을 더하려면 함수 하나를 `SCENES` 에 넣는다. 부품의 회사는 `"2:hbm"`·`"auto:bat"` 처럼 자료:분야 로 가리키고, 분야가 부품보다 넓으면 `"auto:pow=LG전자,SNT모티브"` 로 좁힌다(이름은 명부와 회귀가 대조). `flow` 는 단계를 넘기면 그 설비로 다가가는 공장, 카메라 거리는 화면이 모형 크기로 잰다. 사실을 말하는 문장은 `src` 의 공개 자료로 확인하고 적는다.

## 🆕 새 화면 점검 — `bot.scripts.new_boards_audit` (2026-12-26)
- 매일 08:00 결산에 들어가고 손으로도 같은 명령을 쓴다(읽기 전용, 원천·AI 호출 0). `BOARDS` 한 줄 = 이름·타이머·화면·상한 시간·자료 읽는 함수.
- 보는 것: 타이머가 켜져 있고 마지막 실행이 성공했나 · 마지막 확인이 상한 안인가 · 나와 있어야 할 달까지 왔나 · 화면 파일. 첫 실행 전·키 없음은 ❓.
- 새 화면을 만들면 여기에 한 줄 더한다. 숫자 하나하나의 대조는 각 모듈의 `--check` 가 한다.
- Claude 호출은 `brief_ai.ask_in_turn` 또는 `_turn` 안에서만(회귀가 전 모듈을 본다). 화면 질문은 60초, 나머지는 7분까지 차례를 기다린 뒤 Gemini.

## 💬 자료 질문란 (2026-12-27)

`bot/data_qa.py` · `data_qa_page.py` → `ask.html`(메인 메뉴 — 2026-12-26 AI 5단 안에서 꺼냄). 질문 → 코드가 자료에서 가까운 것을 골라 번호를 붙임 → Claude Sonnet(구독), 못 쓰면 Gemini Pro(`data_qa` 비용) → 번호·숫자를 다시 대조해 저장(`~/.tradingagents/data_qa.json`, 100개).
- 화면 자료를 읽는 까닭: 화면에 보이는 숫자와 답의 근거가 같아지고, 화면 서버가 수집 코드를 물고 들어가지 않는다(재시작 조건).
- 웹 검색 없음. 자료에 없으면 없다고 답한다. API 는 `GET /api/data_qa` · `POST /api/data_ask` · `/api/data_qa_delete`.
- 자료는 세 묶음(2026-12-26): ① 숫자를 구조째 읽는 화면 — `PAGES`(각 화면의 `<script id='data'>`, 한국 수출은 DB) · 산업분석 전부(`industry_catalog` 에서 파생) · 발표 결과·목표가·내 노트(DB) · 시세·공시·NOAH 분석 ② **나머지 모든 화면의 글** `bot/page_text.py` — archive 폴더와 수출입 폴더의 HTML 을 훑으므로 새 화면은 저절로 들어온다. 뺄 것만 `SKIP` 에 적는다(자산·가계부는 개인 금액이라 AI 에게 주지 않는다) ③ **지식그래프** `bot/qa_library.py` — Thesis `meta.db`(글자 색인, 최신 순)·`notes.db`·`kg.db`·`bookmarks.db`·`qna.db`·위키 폴더·언급 수 CSV + 채널 글·블로그. 전부 `mode=ro`.
- 글 묶음은 상한(`SHARE`)을 따로 둬 숫자를 밀어내지 않는다. 원문 색인은 백만 줄이 넘어 질의마다 20초에서 끊고 사유를 남긴다. 아무도 안 여는 WAL 파일(`bookmarks.db`)은 남의 폴더에서 읽기도 막혀, `-wal` 이 없을 때만 `immutable=1` 로 다시 연다(`expert_library._ro`). `python -m bot.qa_library 낱말 …` 이 원천마다 건수와 초를 찍는다(읽기 전용).
- '시장·금리·공시' 처럼 말로 물으면 `WHOLE` 이 그 화면을 앞에서부터 싣는다. 스크립트로 자료를 싣는 새 화면은 ② 에서 글이 안 보이므로 `of_*` 를 하나 더한다.

## 🕸️ AI 에이전트 겹침 (2026-12-27)

`bot/agents.py`(목록 + `Chain` 하위 클래스) · `agents_page.py` → `agents.html`. 회사마다 붙어 있는 서로 다른 에이전트를 센다. `humanoid.service` 의 세 번째 실행으로 매주 월 07:30(한도가 차면 13:30, 그때 막히면 Gemini).
- 단계의 뜻만 다르다: 쓰는 중·계약·제휴·시험·예정(`Agents.LABELS`·`grade`). 원문 대조·취소 규칙은 `bot.chain_map` 그대로.
- 근거 번호(`cid`)는 회사·역할·주소라, 한 글이 두 에이전트를 말하면 주소 끝에 `#이름` 을 붙여 나눈다.
- 연결은 매출이 아니다 — 화면 가이드에 적었다. DART 공시는 보지 않는다(이런 연결은 공급계약 공시에 나오지 않는다).

## 🔗 대만 ↔ 한국·미국 연결 (2026-12-27)

`bot/tw_links.py` → 대만 월매출 화면의 '한국·미국 연결' 탭과 회사·단계 상세의 '이 매출로 볼 종목'. 표는 사람이 적은 고정 목록이고 AI·새 수집은 없다. 점검은 `cd ~/stock && .venv/bin/python -m bot.tw_links_check`(근거 글이 열리는지·한국 종목명이 맞는지).
- 관계: 고객·지분·장기계약은 근거 주소 필수, 같은 제품은 거래가 있다는 뜻이 아니다.
- 상관: 최근 60달 전년비, 어긋남 −3~+3달을 **같은 달들**로 재고 36달이 안 되면 만들지 않는다. 가장 높은 어긋남은 일곱 개 중 고른 값이라 좋게 보인다(가이드에 적음).

## 🔁 메모리 사이클 한 장 (2026-12-27)

`bot/memory_cycle.py` · `memory_cycle_page.py` → `memory_cycle.html`. 이미 모으는 자료(관세청 확정·잠정, 대만 월매출)를 읽기만 하고, 새로 받는 것은 메모리 회사 여섯 곳의 분기 매출·영업이익·재고뿐(주 1회, `~/.tradingagents/memory_cycle.db`). AI·비용 0. `memory-cycle.timer` 로 하루 한 번 08:00 KST 에 다시 판정한다(2026-12-26, 옛 하루 네 번).
- **국면** = 전년비의 부호 × 최근 석 달 전년비가 그 앞 석 달보다 빨라졌나(±3%p 는 유지, 회사는 영업이익률 ±1%p). 확장·둔화·위축·회복. 판정 신호 8개 중 3분의 2가 모여야 이름을 붙인다.
- **한계**: 단가는 금액÷무게라 계약가가 아니고 HBM 비중이 늘어도 오른다. D램 현물가는 자동 수집이 허용되는 무료 원천을 찾지 못해 없다. 삼성전자는 전사 숫자라 판정에서 뺐다.
- 관세청 품목 키는 이름이 아니라 HS 코드다(`item(name)` 으로 찾는다).

## 🎂 AI 5단 (2026-12-27)

사용자: "각 층을 휴머노이드한것처럼 만들거야. 1~5층까지". 층 구분은 젠슨 황의 5-layer cake(에너지·칩·인프라·모델·응용)이고 에이전트는 5층이다. `bot/ai_layers.py`(층별 분야·상장사·첫 근거) · `ai_stack.py`(다섯 `Chain` + 설비투자 + 층 비교) · `ai_stack_page.py`.
- **공용 엔진**: 규칙(원문 대조·주간 조사·DART 계약·취소·새 분야)은 `bot/chain_map.py` 하나, 화면 틀은 `bot/chain_page.py` 하나다. 휴머노이드도 `Topic` 하나로 얹혀 있다 — 규칙을 바꾸면 여섯 화면이 같이 바뀐다.
- **회사 매출은 한 곳**(`~/.tradingagents/ai_stack/num.db`): 여러 층에 있는 회사를 한 번만 받는다. 층별 근거는 `ai_stack/layer{n}.db`.
- **층 비교**: 매출 전년비의 가운데값과 +20% 넘는 비중(5곳 미만이면 비움). `flow` 에 실행 날의 값을 적고 28일 넘게 지난 기록과 견준다 — 받은 회사 수가 15% 넘게 다르면 견주지 않는다(모집단이 바뀐 것을 흐름으로 읽게 된다).
- **설비투자**(2027-01-01 개편): 미국 20곳 세 묶음(하이퍼스케일러 · 그 밖의 빅테크 · AI 클라우드·데이터센터)과 미국 밖 열 지역. 목록은 `ai_layers.CAPEX_US`·`CAPEX_ABROAD`. 미국은 SEC 공시가 먼저고 트레이딩뷰에 더 새 분기가 있으면 그 값, 미국 밖은 트레이딩뷰 스캐너 한 번(`scan_tv`, 달러). 받는 때는 이 화면의 정기 수집(월요일 07:30, 막히면 13:30)과 같다 — 사용자 2027-01-01. 봇 시작 때는 한 번도 안 받았을 때만(`refresh_capex(first=True)`). 스캐너가 분기 0 을 주면 '분기를 안 낸다' 는 뜻이라 한 해 값을 쓴다. 리스 몫이 빠져 회사 발표와 다르다. 합계와 전년비는 두 해 분기 값이 다 있는 회사끼리만. 목록에 막 들어온 회사는 텔레그램에 새 분기로 알리지 않는다.
- **DART 용도**: 1층은 데이터센터와 전력 설비가 같이 적힌 계약만, 3층은 전력 설비가 적히지 않은 데이터센터 계약만 수주로 올린다. 나머지 관련 품목은 `관련 계약` 이고 알리지 않는다(건수가 많다).
- **AI 비용**: 층마다 한 번, Claude 구독(Sonnet, `brief_ai` 순번 잠금). 월요일 07:00 전문가뷰와 같은 다섯 시간 한도를 나눠 쓰므로 차면 13:30 이 이어서 하고, **그때도 막히면 Gemini 2.5 Pro(웹 검색)가 대신한다**(사용자 2026-12-26 "클로드 백업으로 제미니"). 아침에 바로 넘기지 않는 것은 기다리면 무료로 되기 때문이다. 요금은 `chain_scan` 으로 적혀 비용 카드의 '보조' 에 들어간다. 휴머노이드도 같다. 화면은 층 하나가 끝날 때마다 다시 그린다.
- 첫 근거는 웹 검색 요약으로 적었다 — `python -m bot.ai_stack --check` 가 원문 대조 결과를 층별로 찍는다. 한국어 원문은 근거에 적은 숫자가 원문에 있는지도 보고, 한국 종목은 코드와 DART 회사 이름을 맞춰 본다(둘 다 알리기만 한다).

## 🤖 휴머노이드 공급망 (2026-12-26)

`bot/humanoid_catalog.py`(부위 11 · 상장사 66 · 근거 35) · `humanoid.py`(엔진은 `chain_map.py`: 원문 대조·주간 조사·회사 매출) · `humanoid_page.py` → `humanoid.html`. 블로그의 3D 화면 대신 그림 위 부위 버튼과 표.
- **단계는 근거가 정한다**: 매출 발생 / 수주·계약 / 시제품·협의 / 개발·계획 / 후보(부품은 만들지만 납품 미확인). 1년 넘은 근거는 새 근거가 있으면 단계에 쓰지 않는다.
- **원문 대조**: 서버가 주소를 받아(https · 바깥 주소만) 회사 이름과 로봇 언급을 찾는다. 어긋나면 화면에서 빼고, 못 읽으면 '못 읽음' 으로 둔다(틀렸다는 뜻이 아니다). 첫 목록은 웹 검색 요약으로 적어 원문 대조가 처음 도는 것은 서버다.
- **주간 조사**: `claude_sub`(구독 한도)만. 인용문이 원문에 글자 그대로 있어야 받고, 단계도 인용문에 그 말이 있어야 유지한다(없으면 낮춘다). 한 번 받은 (회사·부위·주소)는 다시 받지 않는다.
- **숫자의 한계**: 매출 전년비는 회사 전체다. 부품 교역(HS)은 휴머노이드보다 훨씬 넓고, 소비재 평균에는 섞지 않는다(`Board.measure` 가 소비재 밖 품목은 여섯 달을 다 받았을 때만 답한다).
- **DART 공급계약**: 공시 피드 아카이브를 읽기만 한다(호출 0). '휴머노이드' 가 적힌 계약만 수주로 올리고 로봇이라고만 적혔으면 `rb`(단계 0). 정정은 마지막 공시만, 해지는 계약명(없으면 상대)이 한 건과 맞을 때만 그 계약을 끈다. 못 이으면 단계를 두고 확인하라고 적는다.
- **취소·축소**(`end`·`cut`): 주간 조사가 앞선 근거의 번호(`of`)를 대야 받는다. `end` 는 그 근거를 단계에서 빼고 `cut` 은 표시만 한다.
- **새 분야**: 부위에 없는 부품은 `new:이름` 으로 받아 '새 분야 후보' 로 보인다. 부위 승격은 사람이 `PARTS` 에 더한다.
- 새 근거는 수집기가 `data_digest.deliver` 로 개인 채팅에 보낸다(한국·미국 먼저).

## 🌍 글로벌 소비 트렌드 (2026-12-25)

사용자: "글로벌트렌드를 최대한 잡아내고 싶은거야. 최대한 신뢰할수 있는 데이터와 종류 그 특징, 관련회사들". `bot/trend_catalog.py`(품목 164 · 트렌드 57 · 회사·특징·주의) · `consumer_trends.py`(수집·판정·발굴) · 화면은 `consumer_growth.html` 의 첫 탭.
- **원천 실측**: UN Comtrade 공개 preview 는 키 없이 **월별도** 준다. 달은 하나씩, 품목·나라는 여러 개, 한 번에 500행. 연달아 부르면 429 라 2.5초 간격. 2026-12-25 에 21개국 대부분이 2026-09 까지, 중국·한국·프랑스는 몇 달 늦어 뺐다. 위키백과 조회수는 개발 환경에서 429(연락처 없는 요청) — 서버에서도 막히면 `.env` 의 `WIKIMEDIA_CONTACT` 로 연락처를 줄 수 있다. 미국 통계국 API 는 키가 있어야 한다. Eurostat 은 되지만 UN 과 겹쳐 안 쓴다.
- **판정**: 최근 석 달 ÷ 1년 전 같은 석 달, 두 기간을 모두 낸 나라만. 달러 가치·물가가 전 품목을 같이 밀어서 소비재 164개 평균과 견준다. 물량(무게)은 여섯 달 모두 적은 짝만. 한국산 비중 = 상대국 410 행.
- **한국 출신 유행**(K뷰티·K라면·K푸드·김)은 품목 전체가 아니라 각국이 사들인 한국산으로 판정한다. 2026-12-26 실측: 스킨케어 전체로 재면 '제자리' 인데 한국산은 +49.8%, 비중 16.4% → 22.2%. 관세청 한국 수출(`trade.export_flow`)도 품목이 겹치면 붙인다.
- **뺀 품목**: 851762(통신기기) — AI 서버용 장비가 섞여 석 달 845억 달러, 소비재 평균을 1.2% 에서 11.1% 로 끌어올렸다. 새 품목을 넣을 땐 금액이 튀는지 먼저 본다.
- **설명과 숫자의 분리**: 특징·주의·회사는 편집자가 적은 글이고 성장 판정에 쓰지 않는다. 품목이 트렌드보다 넓으면(`~`) 화면이 그렇게 적는다.
- **새 후보**: 주 1회 `claude_sub`(구독 한도) 웹 검색. 근거 2개 사이트 이상 · 상장사 1곳 이상이 아니면 버리고, 수입 통계가 붙기 전에는 '미확인'. 다른 유료 AI 로 넘어가지 않는다. 60일 지나면 내린다.
- **한계**: 두세 달 늦다. 자국 생산품(미국 탄산·외식)은 수입에 안 잡혀 회사 실적으로 본다.

## 🛍️ 소비재 성장 (2026-12-25)

블로그의 "요즘 유행하는 소비재"를 본뜬 화면. 실체는 검색량이 아니라 **분기 공시의 부문별 매출 성장률이 직전 분기보다 얼마나 빨라졌나**다. `bot/xbrl_segments.py`(원본 해석, 두 나라 공용) · `consumer_growth.py`(수집·점검) · `consumer_growth_page.py`(화면) · `consumer-growth.timer`.
- **원천**: 미국은 회사 전체 = companyconcept(실측: Five Below 2026-08~10 +25.4% 가 블로그 화면과 같다), 부문 = `Archives/…/{주문서}_htm.xml` 의 차원(axis=member). 한국은 `fnlttXbrl.xml` ZIP. **원본 해석은 규격대로 짰고 실물은 서버의 `--why FIVE` · `--check` 로 확인한다**(개발 환경에서는 두 원천 모두 막혔다).
- **규칙**: 한 축으로만 쪼갠 매출만 받는다. 성장률은 같은 보고서의 1년 전 칸과 견준다. 4분기 = 연간 − 앞 세 분기(날짜로 찾는다 — 12·12·12·16주 회사). 순위는 분기 매출 하한과 최신 분기 여부로 거른다.
- **한계**: 한국은 주석까지 XBRL 로 내는 회사만 부문이 나온다. 6-K·20-F 를 내는 해외 회사(On·버켄스탁)는 없다. 인수·이관을 가려내지 못해 화면이 그렇게 말한다.

## 🔔 조건 알림 (2026-12-25)

블로그의 "의견이 바뀔 조건"을 본떠 `/watch` 를 넓혔다(새 명령을 만들지 않았다). 저장·검사·발송은 `bot/watchlist.py`, 한 문장 해석과 지금 값은 `bot/watch_data.py`, 자동 요약은 `bot/data_digest.py`, 화면은 `bot/alerts_page.py`(`alerts.html` · `/api/watch*`).
- **조건**: 주가·PER·예상 PER·영업이익률(최근 분기) · 한국 수출·대만 월매출의 전년비와 연속 증감 · 메인 매크로 카드. AI 를 쓰지 않는다 — 규칙으로 못 알아들으면 되묻는다.
- **울림**: 처음 닿을 때 한 번. 시세는 1%, 비율은 1%p 벗어나야 다시 울린다. 값을 못 읽은 것은 변화로 세지 않는다.
- **자동 요약**: 대만 월매출은 `CORE` + 관심·보유 대만 종목 + 조건에 건 회사, 한국 수출은 확정치가 90% 넘게 찬 뒤 한 번. 받는 곳은 `/dart_alert on` 을 한 개인 채팅(보유 종목이 드러나므로 채널로 보내지 않는다).
- **울린 기록**(2026-12-27): 기본은 접힘(머리에 건수·최근 시각), 줄마다 지우기. 줄에 번호가 없어 내용 해시(`alert_id`)로 가리키고, 덧붙이기와 지우기는 같은 잠금을 쓴다. 워치리스트 화면(paper.html)의 이력은 다음 재생성 때 따라온다.
- **같이 고친 것**: 검사하는 몇 분 사이 등록·삭제한 것을 옛 목록으로 덮던 것(#436 과 같은 병)과, 전달에 실패한 알림을 '알렸다' 로 적던 것(#410).

## 💹 대만 월매출 (2026-12-25)

사용자 "최대한 많은 기업을 담을수 있게 해줘. 별도의 대시보드를 만들어서 메인에 이어줘". `bot/tw_revenue.py`(수집) · `tw_supply.py`(공급망 단계표) · `tw_revenue_page.py`(화면·API) · `tw-revenue.timer`(매시).
- **원천**(무료 · AI 0): TWSE·TPEx 공개 API 의 매월 영업수입 요약표 네 장(상장 `t187ap05_L` · 장외 `mopsfin_t187ap05_O` · 예비시장 `t187ap05_R` · 비상장 공개 `t187ap05_P`, 실측 2,665곳, 천 대만달러) — 최신 달 + 전월 + 작년 같은 달 + 누적 + 변동 사유. 과거는 FinMind `TaiwanStockMonthRevenue`(회사마다 한 번 · **원 단위** · `date` 는 발표하는 달) — 시간당 무료 한도라 매시 240콜, 처음 11시간쯤. **거래소 표는 회사별 속보가 아니라 한 달에 한 번 모아서 나온다**(11월치 네 장의 작성일이 전부 12-17). 발표 당일 값은 FinMind 가 회사마다 올린다(실측 폭스콘 12-05 · TSMC·ASE 12-10) → 새 달을 안 낸 회사를 확인(`pull_fresh` — 2026-12-26부터 매달 1~12일 매시, 그 밖은 하루 한 번). 거래소 값이 늘 이긴다(회사가 고친 값이 다음 달 표로 온다). 겹치는 달이 전부 크게 다르면 저장하지 않는다.
- **공시 시스템(MOPS)** 월별 파일은 자동 조회를 보안상 거부해(실측 307) 쓰지 않는다. 우회하지 말 것.
- **단계 합계**는 회사 전체 매출의 합이고 한 회사는 한 단계에만 넣는다. 증감은 두 달 다 있는 회사끼리만. 이력이 매출 기준 70% 미만인 달은 그리지 않는다.
- 한글 이름은 널리 쓰는 것만(`KO`), 나머지는 공식 영문 약칭 — 음역을 지어내지 않는다(초안에서 틀린 음역이 여럿 나왔다).
- **같이 고친 것**: 종목 상세·분석 자료의 'TW 월매출' 이 FinMind 원 단위 값을 `千元` 으로 적어 1,000배로 읽혔고, 발표 달을 매출 월로 적었다 → `억 대만달러` · `revenue_month()`.

## 🌏 한국 수출 화면 — 품목 · 나라 · 공장 지역 (2026-12-25)

사용자가 블로그의 화면(품목 하나를 골라 나라별·공장 지역별로 보는 것)을 보고 "나도 구현하고 싶다", "라면은 그냥 한개의 예일뿐이야"라고 해 전 품목용으로 만들었다.
- **원천**(전부 무료 · 관세청 · 키 `TRADE_DATA_GO_KR_KEY`): 품목별 `Itemtrade` · 품목별 국가별 `nitemtrade`(국가 코드를 비우면 전 국가) · 시군구별 품목별 `sigunguperprlstperacrs`(HS 6자리 + 시도 코드 둘 다 필수 · **천 달러** · 중량 없음 · 총계 행 없음). 앞의 둘은 총계 행과 합을 맞춰 보고, 지역은 같은 HS 6자리의 전국 금액과 견줘 0.6~1.15 밖이면 싣지 않는다.
- **목록**: `trade/export_catalog.py` 108품목 15업종. 목록 밖은 화면 검색(HS 4·6·10자리 · 공식 품명)이 그 자리에서 받는다(`export_flow.ensure`).
- **지역**: 신고서의 제조장소 우편번호 기준. 2026-07 개편(광주·전남 통합, 인천 중·동구/서구 분할)은 `trade/export_regions.region_id` 가 전년과 이어지는 묶음으로 옮긴다. 도는 시 단위로 합친다. 지도 `trade/data/kr_regions.json` 은 `trade/scripts/build_kr_regions.py` 가 통계청 2018 경계로 만든다.
- **회사**: 사업보고서 본문에서 공장 주소·공장 이름을 읽어(`trade/factory_sites.py`) 지역과 잇는 **추정**이다. 지역 금액은 회사 매출이 아니다 — 화면이 그렇게 적는다. 원천이 "제조장소" 라 해도 **본사 주소로 잡히기도 한다**(2026-12-25 화면: 초대형 변압기 1위 성남 = HD현대일렉트릭 본사 소재지, 공장은 울산). 손으로 적은 후보만으로는 이름이 안 붙는 지역이 남아, 전 상장사 기업개황(`listed.json`, 회사당 1콜·90일)에서 **같은 업종**(표준산업분류 앞 4자리 제조업) 상장사를 🔎 로 따로 표시한다. 추출 규칙을 고치면 코드 지문이 바뀌어 저절로 다시 읽는다.
- **수집**: `trade-bot-export-flow.timer` 하루 세 번. 새 달이 없으면 한 번 묻고 끝난다. 첫 수집은 약 6,000콜(하루 상한 안), 끊기면 이어 받는다.
- **LLM 0.** 질문란은 숫자가 실물로 확인된 뒤 붙이기로 했다.

## 트레이드 레퍼런스북 HS↔수출입 매칭 — 핀 + HS검색 (2026-06-19)

`trade/` 레퍼런스북·기업보고서의 HS↔MTI↔회사↔수출입 연계 정밀화 (회사·품목·
HS 어느 쪽으로 검색해도 같은 수출입 숫자로 수렴). 핵심:
- **`trade/mti_companies._THEME_MTI_PIN`** = catch-all HS6 과잉부착 해결.
  HS 는 **앞 6자리만 MTI 에 연결**(`mti_map.hs6_to_mti6`)되므로 `2106.90`
  ('기타조제식료품' → 음료·홍삼·효모·로얄제리 등 10+ MTI 분산) 같은 catch-all
  은 한 코드로도 무관 품목에 회사가 과잉부착됨. → 테마명 → **정확한 MTI6 핀**
  (operator 큐레이션). ⚠️ HS10 자릿수 정밀화는 **무효**(테마코드 다수가 실제
  HSK10 leaf 아님; `2106909099`=로얄제리 오착, 실데이터 검증). 현재 **5핀**:
  건기식→016900·가정용미용기기→829100·탈철기→729010·연마재→290090·카드프린터
  →813390. `build_rows`·`company_report` 공용 `theme_mti6(name, hs)` 가 핀
  우선, 없으면 HS6 자동해석. **새 과잉부착 = `_THEME_MTI_PIN` 한 줄 추가**
  (감사: `theme_mti6` 가 4+ MTI 뱉는 테마 = 후보).
- **카메라모듈** = `8529.90`(음향·LCD·OLED 혼재) → **`8517.79`**(스마트폰부품
  MTI 812820). 식이보충제·카메라 등 '실무 통관 분류 ≠ 이론 HS' 케이스.
- **HS코드 검색** = `company_report.gather` 가 HS 입력(점/대시·8~10자리; 6자리
  bare 는 주식코드라 제외, HS6 는 `8517.79` 점표기)을 `_hs_code_search` 로
  라우팅 → HS6→MTI6 품목별 수출입(YoY/MoM)+관련 상장사 (item-mode 렌더 재사용).
- 회귀: `trade/tests/test_company_report.py::test_hs_pin_and_hs_code_search` +
  `test_theme_hs_camera_and_hs_list`. 새 핀 추가 시 theme_mti6 회귀 동반.
- 상시: '🔍 미매칭 알림 후보' 패널(레퍼런스북)이 어느 품목에도 안 붙는 알림
  회사를 빈도순 노출 → 새 데이터 들어올 때 별칭/매핑 추가.
- **catch-all '기타' MTI 수출입 누락 해소 (2026-06-19 MLCC)**: `industry.
  aggregate_by_mti` 가 산업='기타'(CATCH_ALL) MTI 를 통째 제외 → 고정식축전기
  (MLCC=MTI 833310) 등 catch-all 품목이 `load_mti_stored(by_mti)` 에 없어 별칭
  검색 시 관련기업만 나오고 수출입 숫자 영구 누락. fix = `industry.load_mti_
  heatmap(conn)` 이 `customs_heatmap_leaf`(전 leaf, 기타 제외 없음)를 MTI6 로 묶어
  최신월 exp/imp + YoY·MoM(3-포인트라 ΔYoY/ΔMoM None, precomputed 'metrics')
  반환 → `company_report.gather` 가 `by_mti`/`by_imp` 결손분만 `setdefault` gap-fill
  (named-industry full-series 노드 보존). 기존 테마 HS→MTI→노드 경로가 자동으로
  실제 품목명·수출입 표시. universal(전 catch-all 별칭). `_item_matches` (2b)도
  `theme_mti6`(핀 존중)으로 통일. 결과 품목명 클릭 → 실제 품목명 재검색(dashboard
  rb 위젯 위임 핸들러 `data-rb-search`). 회귀 `CatchAllHeatmapFallbackTests`.
- **회사명 오타(타이포) 교정 = 단일 레지스트리 + 운영자 확인 (사용자 2026-06-19
  '타이포 교정 저장 + 앞으로 들어오는 것 처리')**: BeOn/텔레그램 알림의 회사명
  오타는 두 곳에 등재 — ① **매칭/표시** = `mti_companies._COMPANY_TYPO`(canon_
  company 가 _COMPANY_CANON 보다 먼저 적용 → chip·dedup·테마/노출 매칭 전부 정확
  표기로 수렴) ② **가격 해석** = `price_provider._NAME_ALIASES`. 현재 3건(에스테
  아이→에스티아이·SK바이오센서→SK바이오사이언스·메티바이오메드→메타바이오메드).
  ⚠️ **fuzzy 자동교정 금지**(오병합 위험) — forward 절차: '🔍 미매칭 알림 후보'
  패널이 새 오타 노출 → 운영자 확인 → 두 dict 에 1줄씩 추가. 회귀 `TypoAndAlias
  BatchTests`.
- **미매칭 후보 공백-결합 토큰 분리 (2026-06-20 'CNT 왜 계속 안없어져')**: `_clean_
  stocks` 는 쉼표만 쪼개 BeOn 1-space 결합('나노신소재 제이오')이 한 토큰으로 남아
  canon('나노신소재제이오')이 surfaced 와 영구 불일치 → CNT 등 미매칭 잔존. 회사 뷰
  (`_company_alert_items`)는 `split_names`로 쪼개 정상이었는데 `unmatched_candidates`
  만 안 쪼갰음 — 동일하게 `split_names` 적용('JYP Ent.' 마침표류는 통째 보존). 회귀
  `test_space_joined_companies_split`. ⚠️ 두 알림-소비 표면(회사 뷰·미매칭)은 항상
  같은 split/canon 파이프를 타야 한다.
- **미매칭 알림 후보 배치 매칭 (2026-06-19 Unmatched_Items_HS_Mapping.xlsx)**:
  29행 검토 → 기존 테마 회사 추가 5(골심지+경산제지·수산화리튬+이녹스리튬·MLCC+
  다이요유덴·천연가스+대성산업/SH에너지화학·변압기+KP일렉트릭) + 신규 테마 18(NCM·
  무수불산·ECH·포토레지스트·챔버부품·평판디스플레이·광섬유·태양광셀·SEM·SEM부품·
  EDS·이온빔·봉합바늘·캐뉼러·의료기기부분품·줄자·절삭공구·담배). 회사명은 운영자
  확인 표기 그대로(DATA INTEGRITY) — '+' 파편화 복합행은 메인장비 테마로 그룹핑.
- **기준표 = 공식 2026 무협 연계표와 100% 일치 검증 (2026-06-19)**: `trade/data/
  hsk_mti.tsv` 를 운영자 제공 `2026_MTIHSK_..vFF_260507.xlsx`(HSK-MTI 연계표 11,327행
  + MTI코드표 1,294 6단위 품목명)와 행 단위 대조 → HSK/MTI6/산업/품목명 **불일치 0**.
  2026 대규모 개편(반도체·일반기계·이차전지·디스플레이·바이오헬스·철강 코드개편, 연계표
  2,288행 재매핑·MTI 신규290/변경106/삭제251)도 이미 신코드로 반영(구코드 잔존 0).
  테마 74개 HS·핀 5개 전부 공식표에서 해석됨. tsv 갱신 시 이 vFF 파일이 원천.
- **품목별 정밀화 (2026-06-19 운영자 검토)**: ①CNT 도전재 = 파우더(2803.00→228900)
  +슬러리(3824.99) 둘 다 — 단 3824.99 는 농약원제/전해액 분산이라 `_THEME_MTI_PIN`
  으로 228900+290090(기타화학)만 핀. ②평판디스플레이 = 8524.11(LCD,837110) 아닌
  **8524.12(OLED,837120)** — 삼성디스플레이 TV LCD 철수·QD-OLED 집중.
- **DART 매출구성 보강 후보 = 각 품목에 추가 상장사 발굴 (2026-06-19 '더 많이 붙여')**:
  `dart_match.additional_candidates(inv, item_current, min_share=30.0)` 를 **전 품목**
  (미매핑뿐 아니라 이미 매핑된 것 포함)에 돌려 **현재 큐레이션에 없는** DART 매출구성
  매칭 회사를 추림(canon 표기변형 통일). ⚠️ **주력만**(사용자 2026-06-19 '진짜 주력인것만
  — 안맞는게 너무 많다'): 매칭 DART 제품의 **매출비중(share_pct) ≥ 30%** 인 회사만 —
  부수 세그먼트(한국주철관공업 소액 화장품 류) 노이즈 제거. share 미상·저비중 제외.
  너무 적으면 min_share 낮추고 노이즈 많으면 올림. **18일 자동(`trade-bot-
  dart-revenue.timer` = `dart_revenue --refresh`)** — 전수 인벤토리 갱신 직후 `dart_
  revenue._build_reinforce()` 가 갓 빌드된 인벤토리로 계산(사용자 2026-06-19 '18일에
  같이 자동') → `~/.trade/dart_reinforce_candidates.json` 적재 + 운영자 DM(`reference_
  book.reinforce_telegram` 상위 12). `reference_book` 가 그 JSON 읽어 '🧬 DART 보강
  후보' 패널(파랑, 접이식 — 미매칭 노랑과 색구분) 렌더(렌더는 캐시 read 만, 전품목×전
  상장사 매칭은 무거워 18일 전수갱신 + **매일 reparse-stale 타이머에서도 재계산** —
  사용자 2026-06-20 'VM 안돌려도': 인벤토리는 18일 갱신이나 큐레이션 변동·주력 기준
  변경은 매일 자동 반영, 수동 실행 불요). 패널은 **전수**(상위 N 아님) + 검색박스(rfq)·📥 CSV
  (rfcsv → DART_보강후보.csv)로 운영자 전수 검토(사용자 2026-06-19 '전체 확인'). DM 만
  상위 12 요약. **승인 전 후보**(자동 큐레이션 X — 오매핑이 신뢰 깎음;
  승인=`_MAP`/테마 추가하면 reference·report·heatmap-클릭 전 표면 자동 반영). curation_
  candidates(1·11·15·21일)는 **미매핑 전용**으로 환원(보강은 18일로 이동 — 느린 전품목
  매칭을 4회/월 안 돌림). 속도: `suggest_companies_for_items` 가 _canon(정규식)을 품목·
  제품당 1회만 선계산 → 핫루프 순수 문자열(전품목×전상장사 ~2초, 이전 수분). 즉시
  채우려면 VM `python -m trade.dart_revenue --refresh`. 회귀: `test_dart_match::test_
  additional_candidates_excludes_current` + `test_reference_book::test_reinforce_*`/
  `test_samsung_display_dedup`.
- **표기변형 중복 통합 (2026-06-19)**: `_MAP` OLED 의 모회사표기 '삼성디스플레이(삼성
  전자)' ↔ 테마/알림의 '삼성디스플레이' 가 OLED 행에 둘 다 떠 중복(타이포처럼 보임) →
  `_COMPANY_CANON['삼성디스플레이(삼성전자)']='삼성디스플레이'` 로 dedup·매칭 통합.
  이런 '같은 회사 다른 표기' 케이스 = _COMPANY_CANON, 순수 오타 = _COMPANY_TYPO.

## 레퍼런스북 관계후보 자동발굴 (kg-gen 패턴, 2026-06-24)

7개 RAG/KB/KG 라이브러리 검토(사용자 2026-06-23) 결론 = **kg-gen(stair-lab)** 의
핵심 아이디어만 cherry-pick(LLM 구조화추출 → (회사,관계,대상) 트리플 → dedup),
의존성(DSPy) 없이 기존 trade Gemini 인프라 재사용 → ₩0 추가 인프라. 나머지(kotaemon/
ApeRAG/AKB)는 인프라·라이선스 부담으로 skip, OpenKB vectorless RAG 는 후순위.
- **모듈** `trade/kg_candidates.py`. 관계 어휘 = 취급품목/테마/납품/고객/계열. 추출
  모델 = flash 기본(`KG_LLM_MODEL`/`--model` override). graceful(키없음/킬스위치/실패 → []).
- **블로그쪽 적재**(사용자 "트레이드 대시보드말고 블로그쪽" + "둘 다(페이지+채널)"):
  `bot/blog_watch.run()` 이 새 글 본문을 모아 `run_blog_extraction()` 후킹(자동화-first,
  blog-watch.timer 30분 편승 — 별도 타이머 없음). 새 글 없으면 no-op. 킬스위치
  `KG_CANDIDATES_ENABLED`(기본 on). 사이클당 콜 = min(새글수, 12, 일일상한).
- **승인 큐** = `~/.tradingagents/kg_candidates.csv`(gitignore → auto-update git 충돌
  회피, VM 영속). 헤더 회사/관계/대상/근거/출처/추출일/상태. 중복알림 방지=`_new_against_csv`.
- **알림** = 블로그 채널(`daily_kr_flow.push_telegram`, CHANNEL_CHAT_IDS) 1건/배치.
  **대시보드** = blog.html 상단 '🔗 관계후보' 섹션(`_render_kg_candidates_section`,
  상태 배지·등재분 숨김·범례).
- **이관**(운영자 승인분만, CLAUDE.md 정합): 큐에서 상태='승인'+관계='취급품목' 행 →
  `reinforce_approved.csv`(품목=대상, 회사=회사). `ingest_approved()` / CLI `--ingest`.
  ⛔ reinforce 는 repo 체크인 — dev/repo 컨텍스트서 실행·커밋·배포(VM 직접 실행 시 git
  충돌). 테마/납품 등은 자동등재 안 함(운영자 수동). 회귀 `test_kg_candidates`(11).
- **DART 소스 추가(2026-06-24)**: dart_feed 1분 사이클(`__main__` run_once 후)에서 새
  계약 공시(category=계약/제목 공급계약·단일판매·수주) **본문**(document.xml 산문)을
  `kg_candidates.run_extraction(label="DART공시")` 로 추출 — 표 파서·reinforce 가 못
  잡는 공급망(A→B 납품)·고객 관계 소스. seen-set(`~/.tradingagents/kg_dart_seen.json`,
  성공분만 확정·실패는 `_doc_fail_recent` 쿨다운 후 재시도)·사이클당 6건 cap·
  `_BUDGET_HARD` 예산가드·`_DOC_TEXT_MEM` 캐시히트 재사용. 블로그·DART 후보는 같은
  큐·대시보드·채널.
- **비용 surface — LLM 비용만(네트워크/공공 API 제외), 자식 카드 + 메인 합산
  (2026-06-24, 사용자 '각 대시보드 자기 비용카드 + 모두 메인 리포팅')**: kg = Gemini라
  ₩0 아님. **소스별 kind 태그**로 각 대시보드가 자기 비용만 표시(메인은 합산):
  · `trade.llm_usage`: `KG_KINDS=(kg_candidate,kg_blog,kg_dart)` · `is_kg()` ·
    `summary(kinds=/exclude_kinds=)` 필터. record kind = run_extraction(kind=) 인자.
  · 블로그 발굴 = `kind=kg_blog`(run_blog_extraction) → blog.html 카드
    (`_kg_candidate_cost_usd(kinds={kg_blog,kg_candidate})`, kg_candidate=레거시).
  · DART 발굴 = `kind=kg_dart`(dart_feed.extract_kg_candidates) → dart_feed.html 카드
    (`kinds={kg_dart}`).
  · 메인 `_compute_stats`: trade usage.jsonl 의 kind `startswith('kg')` → **'관계후보'
    버킷**(=블로그카드+DART카드 합), 그 외 → **'수출입'**(insight). `_render_stats_panel`
    월 합산 + `cmd_usage`('관계후보(kg)' 줄) 동시. kind 미기록 옛 레코드 → 수출입.
  · 수출입 대시보드(`trade/cost.py collect`)= `summary(exclude_kinds=KG_KINDS)` →
    insight 만(kg 제외, 헤더 💰 줄). **완전성 점검 결과**: 분석(index)·Screener·
    DailyByte·부동산·블로그·관계후보·수출입 7개 LLM surface 전부 자식 카드+메인 합산
    일치. 나머지(레딧·워치·페이퍼·청약뷰·market)는 LLM 0(무료). 네트워크/공공 API
    (DART·관세청·naver·FRED)는 비용 아님. **kg 비용 변경 시: kind 태그→집계 6곳 동기
    (_compute_stats/_render_stats_panel/cmd_usage/blog카드/dart카드/trade cost.py).**

## Daily 기관매수 — 페이지 · 개장일 아침 08:00 알림 (2026-10-12)

`bot/daily_inst.py` — KRX(pykrx) 종목별 기관합계 순매수 ÷ 시총, 시총 3구간(1조 이상 · 5천억~1조 ·
5천억 미만) × 순매수 강도 · 순매수 전환 · 5일 연속 TOP 10. 수집 규칙·갈래는 `docs/automation.md`
의 같은 행. 페이지 `daily_inst.html` 은 우리 디자인 토큰(`--bg/--card/--surface2/--border/--fg/
--muted/--accent`)의 **카드 표**로 그린다 — 머리줄(목록 이름 + 산식 부제 `LIST_SUB`) · 순위 열 ·
값 칸 뒤에 그 목록 1위 대비 막대(`--di-up`, 다크 `#f87171` — 숫자가 정본이고 막대는 보조).
사용자 2026-10-12 "비주얼을 우리꺼 기존거랑 맞춰" — 그 전엔 블로그처럼 검은 테두리 표였다.

**아침 알림**(`bot/daily_inst_alert.py`, 같은 15분 태스크 안에서 수집과 따로 감싼다 #315):
**KR 개장일(월~금) 아침** 08:00 KST 부터(사용자 2026-10-12 "월~금 08:00" — 보통 장 전이지만 재확인 대기면 09:00 까지 ·
봇이 늦게 뜨거나 전송을 다시 시도하면 12:00 까지 늦게 간다), 정규장이
끝난 마지막 KR 거래일(= 직전 거래일) 기록을 채널에 **한 번**(영구 seen-set `alert.json`, #9). 형식 = 대시보드 `daily_inst.html` 카드를 그대로 옮긴 PNG(사용자 2026-10-13 "대시보드처럼" — 옛 판은 블로그
「기관 순매수 테이블」 흑백 격자) — 머리(제목 · 기준일(요일) · 산식) · 구간 머리(파란 세로줄 + KRX 집계·순매수 종목 수) ·
구간마다 둥근 카드 셋(회색 머리줄 = 목록 이름 + 무엇을 고른 것인지) · 순위 · 종목 · 빨간 값과 그 표 1위 대비 막대 ·
빈 칸 사유는 화면과 같은 문장(`_na_reason`). 색은 대시보드 라이트 팔레트와 같은 값(그림은 테마를 못 따른다).
캡션은 사용자 형식 그대로 `기관 순매수 테이블 (YYYY.MM.DD 기준)`. 재확인 전 저녁 값이면(이튿날 07:00
이후 재확인도, 그 시각 뒤 수집도 아니면 — `daily_inst.is_settled`) 09:00 까지 기다리고 그 뒤엔 캡션 둘째
줄에 그렇게 적는다(#43). 그림을 못 그리면(한글 폰트 없음) 같은 표를 글자로, 사진 보내기가 실패해도
글자로. 보내기는 **채널마다** 따로 재고 `sent_chats` 에 적는다 — 한 채널이 실패해도 받은 채널엔 다시
안 보내고 실패한 채널만 다음 주기(하루 6회)에(독립 리뷰: 옛 판은 실패 채널 하나 때문에 받은 채널에
사진·글자를 6번씩 보냈다). 토큰·채널 설정이 없으면 '보내기 실패' 가 아니라 그 이름을 댄다(시도로 안
센다). 사진은 `daily_kr_flow.push_telegram_photo`(`filename=`·`chats=` 인자 — 보내는 경로 한 벌, #38).
⚠️ 못 보는 축: 사진이 전달됐는데 응답이 시간 초과로 끊기면 실패로 읽혀 글자판이 한 번 더 간다.
채널을 **나중에 더하면** 이미 다 보낸 날짜는 그 채널로 다시 안 간다(다음 날짜부터) · 일부 채널만 받은 날에
채널을 빼면 남은 채널이 다 받은 것으로 끝낸다(시도로 안 센다). 한 채널에서 예외가 나도 다른 채널의 성공은
남긴다. `--why` 는 '다음 주기에 다시' 를 **정말 다시 물을 때만**(그날이 지금 대상 · 상한 전) 적고, ① 은 어느
채널이든 받은 마지막 날이다.
요일 규칙(사용자 2026-10-12 "월~금 08:00"): 월 아침 = 금 기록 · 화 아침 = 월 기록 · 주말과 평일 휴장일
아침엔 안 보내고 그 기록은 다음 개장일 아침에 간다(한글날 금 → 월 아침에 목 기록). 개장일 판정은
`market_calendar.is_trading_day`(요일 규칙을 따로 두지 않는다) — 달력이 '모름' 이면 안 보내고 그렇게 말한다(#54).
(옛 규칙은 토 08:00 = 금 기록 · 월 아침 없음이었다.)
진단: `--why`(읽기 전용 — 마지막으로 보낸 날 · 지금 보낼 기록 · 한글 폰트 · 보낼 채널 수와 일부만 받은 날) ·
`--preview [날짜]`(그림만). CLI 는 봇이 쓰는 세 키(토큰·채널)만 `.env` 에서 채운다(#23).

## 국가별 섹터 3보드 — 섹터혼합 · 심리지도 · 섹터종목 (2026-10-12)

사용자 요청: 블로그(richyun0108/224438901868, 사용자 캡처로 정독 — 샌드박스는 블로그 접근 불가)의
3국 비교를 **한·미·일·대·중 5국**으로. 세 페이지 모두 Daily, 대시보드 nav(Bollinger 뒤 · 그 뒤 Market cap).
세 보드의 nav 는 세 보드 다음에 유동성 → 시장타이밍 → Breadth전략 → Bollinger(사용자 2026-10-12).

**원천 = TradingView 스캐너**(`bot/tv_scanner.py`, 키 없음 · 비공식 · 15분 지연). 다섯 나라가
**같은 FactSet 섹터·업종 분류(영문 키 동일)**라 나라 사이 업종을 한 행에 맞출 수 있다 — 이게 이
원천을 고른 이유다(나라별 원천 분류는 서로 안 맞는다). `options.lang="ko"` 로 `sector.tr`·
`industry.tr` 한국어 이름을 받는다. 보통주(+ADR/DR, 블로그 규약) · `is_primary` · 미국은
NYSE/NASDAQ/AMEX 만(OTC 제외). 원천이 모르는 선택 열은 400 이 열 이름을 지목하면 빼고 한 번 더
묻는다. ⚠️ 샌드박스에선 원천에 못 닿아 **실측 안 함** — VM 에서
`cd ~/stock && .venv/bin/python -m bot.world_sectors --probe`(아무것도 안 쓴다)로 잴 것.

**수집**(`bot/world_sectors.py`, 봇 15분 주기 태스크 `_periodic_world_sectors` — 세 페이지 재계산은
받음·실패·보유 목록·상태 줄이 바뀌었거나 60분이 지났을 때만, `maybe_regenerate`):
- 시장마다 "받을 세션" = exchange_calendars 의 장 마감 + 3시간(`READY_MIN`) ~ 다음 세션 **장전 거래
  전**(`window_end` = 개장 − 90분, 미국 − 330분: 프리마켓 04:00 ET). 원천은 '지금' 값만 주므로 창을
  놓치면 그 세션은 **다시 받을 수 없다**. 놓친 세션은 그 창의 마지막 실패를 `misses` 에 남겨 셋으로
  가른다 — 창 내내 `stale` 이면 '휴장 추정'(⚠️ · 달력에 없는 휴장 · XSHG 달력이 끝난 2027년 휴일) ·
  우리 실패(403·형식·일부만 받음·예외·봇 멈춤)면 `missed_fail`(❌ — 미국은 겨울에 08:00 감사가 보는
  세션이 늘 이미 놓친 직전 세션이라, ⚠️ 로 접으면 매일 깨져도 결산에 안 오른다) · 수집 시작 전 ⚠️.
  달력 밖 날짜는 평일 가정 + **현지 시간대**(서머타임 따름) 개장·마감.
- 원천 응답은 `totalCount` 와 대조한다(98% 미만 = `partial` 실패 · 쪽은 받은 만큼 뒤에서 이어
  묻는다 · 같은 기호 중복 제거). 굽기 전 검사: 같은 세션 값이 직전 저장분과 90% 넘게 같으면
  '원천이 아직 안 실음'(`stale` — 시장 전체 **와 거래소별**, 이틀 다 거래 없는 종목은 빼고 잰다) ·
  등락 0·거래대금 0 이 절반 넘으면 `reset` · 종목 수가 최근 저장분 중앙값의 70% 미만이면 `small`
  (다른 세션 둘도 같은 크기로 막혔으면 새 기준으로 받는다). 원천 호출~저장의 어떤 예외든 같은 실패
  경로(날짜·횟수·백오프). 실패는 30·60·120·180분 백오프. 저장 = `~/.tradingagents/world_sectors/snap/{M}/{날짜}.json.gz`
  (45일) + `.agg.json`(업종 합계 · 120일 · 이게 '저장됨' 표식). 섹터혼합 기록 = `records/`(180일,
  다섯 나라가 받음/휴장/휴장 추정/못 받음으로 확정된 날만 굳힌다 · `world_sectors.py` 소스 지문을
  찍어, 규칙이 바뀌면 업종 합계가 남아 있는 날은 다시 계산한다 — #18).

**정의**(각 페이지 ℹ️ 가이드가 같은 문장으로 밝힌다 — 블로그에 없는 부분은 우리가 정했다):
- 업종 등락 = 전일 시총 가중(지수 방식) · 상대 = 업종 − 시장(%p) · 주간 = 각자 복리 후 뺀다.
- 이긴 날 = 업종이 시장보다 강했던 날 수. 업종은 그 나라에 `MIN_N=3`종목 이상일 때만 '있다'.
- 섹터혼합: **2국 이상** 있는 업종만. 판정 = 주간 ±1.0%p · 하루 ±0.5%p → N국 공통 강세/약세 ·
  K국 강세/약세 · 엇갈림 · 뚜렷하지 않음(기본 숨김).
- 심리지도: 업종×요일, 6갈래 = 상대 등락(하루 ±1%p · 주간 ±2%p) × 상대 거래대금(1.1x · 1.05x).
  상대 거래대금 = (업종 거래대금 ÷ 직전 20세션 평균) ÷ 시장의 같은 비 — 저장 세션이 15개 미만이면
  30일 평균 거래량 × 종가로 근사(화면에 점선 테두리로 구별).
- 섹터종목: Breadth 전략 섹터 ETF(`market_timing._BREADTH_SECTORS` — 미국 SPDR 11 · 한국 KODEX 13)
  보유 비중 상위 15종목(`bot/etf_holdings.py` — 미국 SSGA 일일 엑셀 · 한국 KRX PDF, KRX 로그인 필요 ·
  실패하면 2시간마다 하루 4회까지 · 어떤 예외든 그 ETF 만 실패로 적고 다음 ETF 로 간다 · 비중이
  NaN·무한인 행은 뺀다). 종목 이름은 한글이 있는 쪽(KRX PDF 약칭 > TradingView 이름 — TradingView 한국 이름은 '삼성전자보통주'
  처럼 법인 전체명이라 약칭이 먼저다) — 심리지도
  종목 표도 같은 이름. 감사·`--why` 가 `etf_holdings.holdings_verdict` 로 보유 목록 없는 ETF 를 ❌.
  상승일 거래 = 오른 날 거래대금 ÷ 그 주 거래대금 · 거래 몫 = 종목 주간 거래대금 ÷ 시장 · 시총 증감
  = 시총 − 시총/(1+주간). 보유 목록은 오늘 것 하나를 두 주에 같이 쓴다(화면이 밝힌다).

**페이지**(`bot/world_sector_pages.py`): `sector_mix.html` · `sentiment_map.html` ·
`sector_stocks.html` + 나라별 종목 JSON `ws_{M}.json`(심리지도 칸 클릭 시 상대경로 지연 로드).
내용이 바뀔 때만 쓴다(생성 시각 제외 해시, #442). 상태 줄·`--why`·일일 감사(board_audit)가
`market_verdict` 하나를 쓴다(#35). 주 머리말 '이번 주' 는 오늘(KST)이 든 주일 때만(`week_tag`) ·
심리지도 칸은 주를 순서가 아니라 월요일 날짜로 찾는다(열어 둔 옛 페이지 대응) · 모르는 거래소 접두는
링크를 안 건다(#399) · 규모 구간 순위 = 그 주 첫 거래일 시총 · 주간 칸은 못 받은 날이 있으면
'k/n일 받음'. 차트보드 묶음 nav(`fred_boards._NAV`)에도 세 보드.

진단: `--why`(읽기 전용 — 마지막 줄은 다섯 나라를 **다 받았을 때만** ✅, 아직 수집 전이면 '⏳ 실패는
없음 — 수집 대기 …'; 창이 이미 지났는데 기록 전인 세션은 놓침 갈래로 말한다 · 2026-10-12 VM 실측: 상태 파일도
없는데 '✅ 다섯 나라 다 최신' 이었다) · `--probe [시장]`(원천만, 아무것도 안 씀) · `--run`(한 주기 + 재생성) ·
`python -m bot.etf_holdings --probe [XLK …]`(미국 SSGA 엑셀 머리행·첫 행 원문·버린 갈래).

⚠️ 미국 섹터종목 0행(2026-10-12 사용자 캡처: SPDR 11개 전부 '엑셀에 보유 종목 행이 없음'): 원인 후보 둘이
같은 증상을 낸다 — 섹터 칸 '-' 를 현금으로 읽던 필터(전 행을 버린다) · 파일이 적은 사용 범위가 머리행까지라
읽기 전용 모드가 그 아래를 안 읽음(샌드박스 재현). 둘 다 고쳤고(현금은 티커 `-`/`CASH_`·섹터 'Unassigned' 로만,
`reset_dimensions`), 비중이 '14.48%'·'1,234.5' 같은 글자로 와도 읽는다. ✅ VM 실측(2026-10-12 `--probe`,
지문 233a18a528): 11개 전부 머리행 `Name·Ticker·Identifier·SEDOL·Weight·Sector·Shares Held·Local Currency` 이고
**첫 행부터 섹터 칸이 '-'**(NVDA·BRK.B·XOM…) · 사용 범위 경고 없음 → 원인은 전자(섹터 '-' 필터)였다.
읽은 행 24~86 · 티커 없는 행 2~3개(현금 등)만 빠진다.
⚠️ 고친 판이 배포된 뒤에도 화면엔 옛 판의 실패('엑셀에 보유 종목 행이 없음', 사유 갈래 없음)가 남았다 —
실패하면 2시간 뒤에 다시 묻는 규칙이 **옛 코드가 쓴 실패**에도 그대로 걸려서다(18:52 실패 → 19:27 배포 →
다음 시도 20:52). 그래서 기록마다 그 판 코드 지문(`CODE_SIG` = `etf_holdings.py` sha1 앞 10자, import 시점)을
찍고, 지문이 다르거나 없는 실패(`prior_failure`)는 **다음 주기(15분)에 곧바로** 지금 코드로 다시 묻는다(하루
횟수도 새로 센다 · 하루 상한에 걸린 옛 실패도 풀린다). 화면(머리줄·표 본문)·`--why`·감사는 그 기록을 ❌ 가 아니라
⏳ '이전 판 코드가 남긴 실패 기록' 으로 말한다(`holdings_verdict` 갈래 `retry` · 목록이 있는 ETF 도 같다 · 지금 판의
실패가 있으면 ❌·⚠️ 가 머리이고 옛 판 수는 꼬리에, 실패 줄의 수는 목록이 없는 ETF 전부를 센다, #364·#365·#426·#45).
⚠️ 그 ⏳ 는 **지금 코드가 돌고 있을 때만** 참이다 — `--why` 는 별도 프로세스라 지문을 디스크로 재므로 배포 뒤 봇
재시작이 실패하면 옛 봇이 옛 지문으로 실패를 계속 써도 '다음 주기에 다시 묻는다' 로 보였다(독립 리뷰 · #380).
그래서 기한을 둔다(`prior_deadline_sec` = 배포 창 `code_freshness.GRACE_SEC` + 첫 바퀴 대기 120초 + 수집 상한
600초 + 주기 900초 × 2 = 62분 — 봇 쪽 두 값은 회귀가 소스에서 대조). 기준은 실패 시각이 아니라 **이 파일이 놓인 뒤
지난 시간**(mtime, #435) — 넘으면 ❌ '봇이 옛 코드로 돌거나 보유 목록 갱신이 멈춤'(목록이 있는 ETF 도 —
⚠️ '오늘 갱신 실패' 로 두면 봇이 멈췄다는 말이 요약에서 빠진다, 델타 리뷰). 그 시계는 이 파일이 바뀌는 배포가
이어지면 매번 다시 시작하므로 **직접 증거**를 같이 본다: 옛 지문의 실패가 코드가 놓인 뒤 배포 창이 닫히고 나서
쓰였으면(`tried_at` > mtime + `GRACE_SEC`) 옛 판 프로세스가 아직 도는 것이라 곧바로 ❌(`prior_state`). 못 보는 축(#274): 지문은
`etf_holdings.py` 만 잰다(한국 기준 거래일·상장 목록을 고친 배포는 재시도 간격대로) · 성공 기록의 지문은 아직
안 읽는다(같은 날 옛 판이 받은 목록은 이튿날 다시 받는다).
한국(KODEX)도 같은 계열이었다 — pykrx 는 KRX 가 ISIN 으로 준 코드를 `[3:9]` 로 잘라 원화예금(`KRD010010001`)이
`010010` 으로 와 '6자리 숫자' 규칙을 통과한다(pykrx 소스로 확인 · KRX 응답은 재지 못함). 종목 판정을 **KRX 상장
목록**(`kr_listed` — Daily 기관매수가 받아 둔 그날 또는 직전 7일 안 시가총액 목록(`daily_inst.cached_mcap`), 없으면
KRX 1콜, 못 구한 결과는 30분만 기억 · 날짜 10개까지)으로 바꿨고, 상장 목록에 없어 뺐는데 현금·선물처럼 안 보이고
비중이 1% 이상인 행은 로그로 남긴다(목록이 그 종목보다 오래됐거나 우선주 ISIN 이 잘려 코드가 어긋난 경우 — 재지 못함), 못 구하면 6자리 숫자 + 이름(현금·예금)으로 물러선다. 0행이면 '빈 표'(원천)와 '다 버림'(갈래별
수 · 대조한 목록)을 가른다.

## 👁️ 전문가뷰 — 전문가의 눈으로 본 지금 시장 + 질문란 (2026-12-24)

사용자: "전문가들이 '현재' 시장을 어떻게 보고 있는가를 참조하는 대시보드 … 한달잡고 가능한 다 모아서 일주일에 두번 업데이트 …
굳이 모든것에 출처를 따져서 보여줄필요없이 그것들을 종합한 의견을 최대한 자세히 풀어내면돼". Alpha-lab 과는 무관하다(nav 만 그 옆).

- 주기: 매주 월 07:00 KST(같은 날 사용자 "일주일에 한번만 하자. 매주 월요일 오전 7시로"). 질문란은 답이 나오면 접고 질문마다 비용을 적는다.
- 파일: `bot/expert_view.py`(수집·정리·텔레그램·`--check`·`--probe`) · `bot/expert_view_qa.py`(질문란, 대시보드 서버 프로세스에서 답) ·
  `bot/expert_view_page.py`(화면). 저장 `~/.tradingagents/expert_view/{<key>,qa_<key>}.json`. 비용 태그 `expert_view`.
- 전문가 추가 = `EXPERTS` 한 항목(동명이인·진행자 역할을 `identity` 에 적는다). 화면·텔레그램·질문란은 거기서 파생된다.
- 유튜브: 검색 화면으로 찾고(최근 31일) Gemini 가 영상 주소를 직접 듣는다. 읽은 영상은 저장분 재사용. **영상 화면(`/watch`)은 몇 번 열면
  확인 화면으로 돌려보낸다(실측)** — 제목·채널은 공개 oEmbed, 날짜는 검색의 'N일 전' 을 쓰고 차단을 우회하지 않는다.
- 드러켄밀러는 최근 한 달 영상 백여 개 중 본인 출연이 두어 개뿐이다(실측). `official` 채널만 본인 말로 읽고, 나머지는 '제3자 해설' 로 따로
  싣고(근거로 단정 금지), 이름을 서명처럼 끝에 붙인 영상("… | Stanley Druckenmiller", Macro Tradecraft 류 28개)은 사칭으로 보고 안 읽는다.
- 본인 발언이 한 달에 8줄 미만이면 100일까지 넓히고 화면이 그렇게 적는다(드러켄밀러의 최근 대담이 2026-11-17).
- 13F: 듀케인은 금액을 **천 달러**로 적는다(2023 년 뒤 원칙은 달러) — 주당 단가 가운데 값으로 가른다. 총액 $4.47B 가 외부 집계와 일치.
- 웹 검색(grounding)이 거절되면 검색 없이 다시 묻지 않는다 — 기억으로 발언을 지어낸다.
- 페르소나(사용자: "전문가 페르소나를 만드는거야. 헌데 그 사람도 뷰가 시장에 따라 바뀌니까 한달단위로 보는거고"): 정리의 `logic` 칸이 페르소나이고
  지난 것을 출발점으로 매번 다시 쓴다. 질문란은 그 페르소나로 1인칭 답을 하되 AI 라고 화면에 적고, 하지 않은 발언·매매는 지어내지 않는다.
- 롤링·비용(사용자 "새로나오는것만 하는거 맞지? … 우리 기존자료들(텔레그램, Stock, RAG 및 학습노트) 도 최대한 활용"): 새 본인 발언·공시·지시문
  변경이 없으면 정리(Pro, 가장 비싼 호출)를 다시 쓰지 않는다 — 옛 말이 창에서 빠진 것만으로는 안 쓴다(첫 판은 그때마다 다시 썼다). 13일이
  지나면 시장 변화를 반영해 다시 쓴다. 웹 검색은 지난 검색일 3일 전부터만, Flash 로. 다른 채널의 재업로드는 한 번만.
- `bot/expert_library.py` — 새로 읽기 전에 내 자료부터(전부 읽기 전용 · AI 0): Thesis `meta.db`(RAG 원문 조각)·`notes.db`(학습노트), 요약 봇
  `~/telegram-bot/**/msg_store`(채널·X 글 10일), 블로그 보관분. RAG 에 유튜브 자막이 있으면 소리 대신 그 글을 읽는다(한 시간 ≈ ₩180 → ₩15).
  실측(2026-06 백업본 문서 5.6만 건): 두 달치 윤지호 자료 30건 중 14건이 영상 자막, 검색 0.3초. 질문란은 그 종목·주제의 RAG 최근 요약도 본다.
- 최종 점검(2026-12-24)에서 고친 것: ① 정리에 넣는 줄이 220 이라 한 달치 중 **최근 13일만** 들어갔다 → 600 줄, 넘치면 옛것이 아니라 영상마다
  덜 중요한 줄부터 줄인다 ② RAG 에 늦게 저장한 옛 인터뷰를 저장한 날의 말로 읽었다 → 게시일을 묻는다 ③ 재료에 없는 숫자가 든 문장을 코드가
  찾아 그 문장만 AI 로 대조한다(없으면 호출 0) ④ 질문란이 NOAH 종목분석·DART 공시도 본다 ⑤ 기사 인용이 뒤쪽이면 잘렸다 → 이름 앞뒤 발췌
  ⑥ 질문란의 flash-lite(2027-01-28 종료) 제거. 내용 점검은 `--show`(정리·답 전문, AI 0).
- 읽기·점검도 Claude 먼저(2026-12-25, 사용자 "전문가 월요일에 말고 지금하자"): 기사 읽기·웹 찾기·대담 날짜·말한 시기·숫자 대조 다섯 자리가
  `ask_json` 하나를 지난다 — Sonnet 구독 → 막힘·형식 오류면 같은 요청을 쓰던 Gemini 가 받는다. 웹 찾기가 빈손이면 Gemini 에 한 번 더 묻는다
  (검색 실패와 구별이 안 된다). 전문가당 15분 · 연달아 2번 막히면 그 실행의 나머지는 Gemini. 차례는 `brief_ai._turn`(서버 전체에서 하나)이고
  정리 글도 이제 그 차례를 기다린다. 영상 듣기·질문란 종목 찾기는 Gemini. 누가 했는지는 `--check` 와 화면 '이번 수집에서 빠진 것' 이 말한다.
- 토큰 줄이기(2026-12-25, 사용자 "오퍼스로 전문가하니까 토큰사용이 엄청나네"): 정리 글과 질문란도 Sonnet(막히면 Gemini Pro) — Opus 를 쓰는 작업은 없다. 숫자 확인은
  한 달치 전체가 아니라 `near_lines`(공시·시장 숫자 + 문장마다 관련 발언 15줄)만 읽는다. Claude 호출마다 쓴 토큰을 `~/.tradingagents/claude_usage.jsonl`
  에 적는다 — `python -m bot.claude_sub --usage [일수]`(전체) · `expert_view --check` 끝(전문가뷰만). 다음 조정은 이 숫자로 한다.
- 첫 여섯 분 점검(2026-12-25 `--show`)에서 고친 것: ① 9~11월 초 대담이 늦게 올라와 '이번 달 말' 로 세어졌다 — 확인한 날(`talks`)·제목이 밝힌 방송일로
  옮긴다(`settle_dates`, AI 0) ② 본인 출연이 드문 두 분(드러켄밀러·막스)은 늘 100일을 본다(`rare` — ①만 고치면 핵심 대담이 창에서 빠진다) ③ 길이를
  모르는 재업로드가 두 번 세어졌다(`_again`) ④ RAG 가 잠긴 순간이면 20초 뒤 한 번 더 읽고 사유를 적는다 ⑤ 열 수 없는 영상은 사람 말로.
- 말한 시기 대조(`check_era`, 2026-12-24 `--show` 실측): 드러켄밀러의 몇 해 전 말('1880년대 이래 … 파산이 없다')이 최근 게시된 자료로 들어와
  이번 달 뷰에 실렸다. 게시일·저장일은 말한 날이 아니다 → 새 줄마다 한 번, 내용으로 시기를 물어 옛말은 날짜를 그 시기로 옮긴다(창에서 빠짐).
  확인한 줄은 `era` 표시로 다시 묻지 않는다. 못 보는 축: AI 가 모르는 대담이고 시기 단서도 없는 줄.
- 빌 애크먼(2026-12-24 추가, 첫 정리는 다음 정기 실행): 본인 출연이 잦아 `sparse` 가 아니다(기간 31일). 13F 는 옛 제출자
  0001336528 이 2026-06-30 분부터 통지(13F-NT)만 내고 모회사 PERSHING SQUARE INC.(0002026053)가 보유표를 낸다 — 제출자가 또 바뀌면
  `fetch_filing` 이 이번 수집의 빈칸에 적는다. 1위 33.5% 는 자기 회사 지분이라 `filing_note` 로 밝힌다.
- 하워드 막스·연준 의장(케빈 워시)·한국은행 총재(신현송) 추가(2026-12-24, 사용자 "FED 의장과 한국은행장은 무조건 포함 … 하워드 막스만 추가"): 두 총재는
  `policy` — 포지션·매매 판정 대신 정책 방향(완화↔긴축)·정책 변수·"투자자는 어떻게 읽어야 하나(AI 해석)" 로 정리하고, 질문란은 종목을 권하지 않고
  정책 환경으로 답한다. 회견이 6주 간격이라 늘 100일을 본다(`wide`). 같은 회견을 방송사 20여 곳이 올려(실측) 채널을 AP·한국은행 공식으로 좁히고 한 번에
  6개까지만 읽는다. 다른 방송의 단독 인터뷰는 웹 검색이 찾아 준 것만 읽는다(못 보는 축). **사람이 바뀌면 등록부를 고친다.** 오크트리 13F 는 회사 전체
  보유라 막스의 판단이 아니어서 싣지 않는다.
- 화면(2026-12-24, 사용자 "KR 과 해외를 나눠주고 … 전문가 하나를 놓고 클릭하면 밑으로"): 국내·해외 묶음마다 카드 줄, 누르면 그 줄 아래에 한 사람 것만(다시 누르면 접힘).
  질문 목록은 펼칠 때 받는다. `expert_view.html#<key>` 로 바로 펼칠 수 있다.
- 녹화일(`set_recorded`): AI 가 영상에서 읽은 연도는 자주 틀린다(이번 달 영상 9개를 2023년으로 읽어 최근 뷰에서 빠졌다). 게시일과 120일 안일 때만 믿고, 멀면
  월·일만 살리거나 게시일을 쓰며 `claimed` 로 표시해 웹 검색 대조(`talk_dates`)에 넘긴다. 이미 저장된 것은 `repair_dates` 가 다음 정리 때 되돌린다(재과금 없음).
- 토큰은 `python -m bot.claude_sub --set-token` 으로 넣는다 — 줄이 나뉜 붙여넣기를 잇고, 실제 답을 받은 토큰만 `.env` 에 저장한다(잘린 토큰이 저장돼 401, 2026-12-24).
- 질문란도 Claude 구독 먼저(웹 검색 도구만 켬, 4분 상한, 한 번에 하나), 안 되면 Gemini. 답마다 쓴 AI 를 적는다.
- 브리프도 Claude 먼저(2026-12-24, 사용자 "Gemini 줄이고 클로드를 사용하고 싶어"): 공급망 트래커 · 한국/미국 시황판 · 주간 시황 다섯 작업과
  부동산 주간·월간 · 청약(2026-12-26, 청약은 검색 없이 · 받은 공고가 하나라도 빠진 답은 버린다)이
  `bot/brief_ai.py` 하나로 글을 받는다 — Claude Sonnet(웹 검색, 7분 · Opus 를 쓰는 작업은 없다, 사용자 2026-12-25) → 형식 판정(`ok`) 실패·한도·미설치면 쓰던 Gemini Pro. Claude 편은 토큰·비용 0 이고
  원장에 적지 않으며, 기록의 `engine` 과 Daily Byte 카드가 쓴 AI 를 말한다. Claude 는 한 번에 하나(`~/.tradingagents/brief_ai.lock`).
- 정리 글은 Claude 구독으로(2026-12-24, 사용자 Pro 요금제 · "뷰정리만 옮겨줘"): `bot/claude_sub.py` 가 `claude -p` 를 도구·설정·CLAUDE.md 없이 한 번
  부른다. `.env` 의 `CLAUDE_CODE_OAUTH_TOKEN`(`claude setup-token`, 1년)과 `~/.local/bin/claude` 가 있을 때만. 로그인 실패·한도 초과·형식 오류면 Gemini 가
  쓰고 사유를 '이번 수집에서 빠진 것' 에 적는다. `--bare` 는 구독 로그인을 안 읽고, `ANTHROPIC_API_KEY` 가 있으면 그쪽이 먼저 쓰여 요금이 나가므로 자식
  환경에 넘기지 않는다. 실패해도 JSON 의 `subtype` 은 success 다 — `is_error` 로 본다(실측). 질문란·영상·기사는 Gemini 그대로. Pro 엔 API 크레딧이 없다.
- 전문가 추가 절차: 등록부 한 항목 → 유튜브 검색 실측으로 `official`(본인 출연 채널) 확인 → 13F 최신 분기 확인 → `--probe`.
- 대담 날짜 확인(`talk_dates`, 같은 날 두 번째 실측): 줄 단위 대조만으론 2024-11 노르웨이 국부펀드 대담 18줄이 '오늘' 말로, 2018·2015년 영상이
  일부 줄만 빠진 채 남았다. 대담마다 원래 날짜를 웹 검색으로 한 번 확인해(`st["talks"]`) 통째로 옮긴다. 최근으로 확인되면 되돌리고, 저장일만
  아는데 확인이 안 되면 뺀다. 옛말이 빠진 정리는 `tainted` 로 표시해 다음 정리에 넘기지 않는다(되먹임 차단). 상태는 `--show` 의 '본인 영상'.
- 정리 재료 상한 600줄: 실측 윤지호 329 · 드러켄밀러 59. 넘으면 건마다 24→2줄까지 줄여 300건까지는 한 건도 버리지 않는다.
- 행동 문장은 AI 가 `**` 로 표시하고 `bold_html` 이 화면·텔레그램에 굵게 낸다(표시 전에 쓴 정리는 '지금부터' 칸 전체).
- 질문란은 발언 전부 대신 질문과 닿은 것 우선 60줄만 넣는다(정리된 뷰는 통째로 들어간다).

## 보유종목 News — 보유 종목 뉴스 · 텔레그램 · Pros/Cons (2026-10-12)

사용자 요청: "자산 대시보드의 보유 종목마다 Daily 로 뉴스를 수집(텔레그램에 올라오는 내용 포함) + 그 뉴스의
내용을 Pros/Cons 두 관점으로". 메인 nav 🏯 ASIA 바로 **앞**(홈 hub · 종목분석 · 자산 페이지 nav — 사용자 2026-10-13 '옆'→'앞'). 이 페이지 자신의 위 nav 는 🌍 홈 · 💼 자산 · 🦉 종목분석 · 📋 DART 뿐이다(Daily Byte·🏯 ASIA 는 뺌 — 사용자 2026-10-14). 날짜 칸의 AI 비용은 원화(`_cost_krw` — 비용 카드와 같은 `usage_tracker.KRW_PER_USD`, 사용자 2026-10-14 · `--why` 진단 줄은 달러·토큰 그대로). 카드의 종목명 = 종목분석 링크, 옆 괄호 = 최신일 카드는 **기준 날 자산 기록 대비 장종료가 누적**(아래 '전일대비 금액' · 2026-10-14 부터), 지난 날 카드·판 종목은 **전날 등락률**(`prev_changes` — 「국가별 심리지도」가 받아 둔 TradingView 하루치를 디스크로만 읽는다 · 그 하루치가 아직 없거나 시장 원천이 없으면 `(—)` + 사유 툴팁 · 미국은 한국 시각 08:00 이후에 받으므로 07:00 첫 화면엔 비고 다음 재생성이 채운다 · 하루치가 없을 때의 사유는 국가별 보드의 `market_day_status` 갈래(대기/창 놓침/휴장/보관 밖)를 그대로 써서 '아직' 은 받을 창이 남았을 때만 · 표는 `_PREV_CACHE`(mtime 무효화, 상한 = 화면 날 × 시장 + 10 — 30일 재렌더가 매번 원본을 다시 풀지 않게)). 국가별 3보드 가이드의 '언제 갱신되나' = `world_sector_pages.when_line`(다음에 받을 세션의 마감+`READY_MIN` 을 KST 로 · 서머타임을 따른다). 국가별 보드의 종목 이름은 전부 종목분석 링크(사용자 2026-10-13) — 하루치 행은 `lookup_href`(TradingView 기호), 섹터종목에서 그 주 하루치에 없는 보유종목 행은 `holding_href(나라, 보유코드)`(KR 6자리 · US 티커 꼴만 — 현금 표기 등 그 나라 꼴이 아니면 평문, #400). 종목명 옆 괄호 = **실시간 등락률**(사용자 2026-10-13 "가능한 실시간으로") — `bot/live_pct.py`: 시세는 `chart_data` 와 같은 갈래(국내 `naver_quote` · 대만 `tw_quote` · 미·일·홍·중 `world_quote` — **정규장** 등락만, 시간외 제외(사용자 2026-06-16 정규장 기준) · 네이버 갈래는 `/naverpause` 를 따른다 · 국내 영숫자 코드·`.BJ` 는 묻지 않는다), `/api/live_pct?t=…` 는 메모리 표만 읽고(SWR, 요청 경로 네트워크 0) 낡은 티커(`FRESH_SEC`=60초)만 백그라운드 스레드(`WORKERS`=6)가 받는다 · 실패도 60초 기억 · 한 요청 `MAX_TICKERS`=400 · 6시간 안 물은 티커는 지운다. 화면 `LIVE_JS` 는 **보이는** `.js-live-pct[data-t]` 를 1분마다(대기 중이면 5초) 채우고 못 받은 칸은 서버 값을 그대로 둔다 — 국가별 표의 종목분석 링크가 있는 행만(정렬·칸 열기 뒤 `liveFill`). 보유종목 News 는 2026-10-14 부터 이 칸을 안 쓴다(장종료가 기준 — 아래 '전일대비 금액'). 테스트는 `lp._Thread` 별칭만 갈아끼운다(공용 `threading.Thread` 를 바꾸면 스레드풀까지 멈춘다, #439).

**종목**(`bot/holdings_news.universe`): 자산 대시보드와 **같은 기록**(`bot.portfolio.load()` =
`portfolio.json`, #38). 증권사가 달라도 티커가 같으면 한 종목(평가금액 합, 큰 순). 뺀 것 — ETF(자산
기록이 `etf_meta`/`etf_brand` 로 알아본 상품, 티커가 없어도 ETF 다)·티커 미확인 — 은 날짜 칸 맨 아래에
이름을 적는다(#43). **미국 ETF** 는 자산 기록이 alias·네이버(NYSE ARCA 도 받는다)·야후로 풀어 '미국 종목' 으로만
남긴다 — alias 표에 AIRR·DRAM 이 실제로 있다(독립 리뷰 2026-10-12. 이 자리에 있던 "해외 ETF 는 대개 티커 미확인으로
간다" 는 재지 않은 단언이었다, #165). 그래서 NASDAQ Trader 두 파일의 `ETF` 칸(`us_symbol_names.us_etf_symbols`,
7일 캐시 · 두 파일을 **다** 받았을 때만 굽는다 #280)으로 뺀다. 목록을 못 받은 날은 하루 칸이 "미국 ETF 목록을 못
받아 ETF 가 회사로 섞였을 수 있음" 이라고 적는다 — 다 못 받은 날은 낡은 캐시라도 쓰고(상장 ETF 는 천천히
바뀐다), 캐시도 없으면 **받은 한쪽 목록을 넘기지 않고 빈 목록**이다(일부를 넘기면 화면이 '목록을 받았다' 로 읽어
NYSE Arca ETF 가 말없이 회사로 섞인다 · 반영분 리뷰 2026-10-13). 캐시는 원자 교체로 쓴다. 일본·홍콩·대만 ETF 는
가를 목록이 없어 회사로 센다(못 보는 축).

**뉴스**(매일 `RUN_HOUR:RUN_MIN` = 07:00 KST 이후 한 번(사용자 2026-10-13 07:10→08:00 · 2026-10-15 08:00→07:00 "9시 개장에 촉박" · 15분 주기라 실제 시작은 07:00~07:15) · 창 = 직전 기록의 `window.until` − `WINDOW_OVERLAP_H`(6시간)
~ 지금, 처음은 24시간, 봇이 멈췄어도 최대 72시간). 겹치는 6시간은 입력이 늦게 닿기 때문이다 — 수신함은 2분 폴링에
reddit 감시와 세션을 나눠 밀리고 뉴스 캐시는 4시간까지 묵어, 07:14 글이 07:15 집계 뒤에 들어오면 어느 날에도 안
실렸다(독립 리뷰 실측). 겹친 구간의 이미 실린 항목은 앞선 기록 둘과 대조해 뺀다(`_seen_keys`).
- 국내: 네이버 검색 API(`naver_news_client`, 키 없으면 구글 뉴스) — **이름 검색**이라 제목·요약에 그 이름이
  낱말로 나온 기사만 남긴다(`find_mentions` — 앞뒤 낱말 경계 · 한글 조사 하나는 허용 · 영문 '&' 는 낱말로 본다
  · 두 글자 이하 **티커**만 `$` 요구, 두 글자 **이름**(KT·LS·CJ)은 아니다 · 조사 자리엔 '株'·'社' 도 — 한글일 때만
  보던 판은 그 둘이 죽어 있었다). 우선주는 본주 이름으로 찾는다. 자산 기록 이름이 **영문**인 국내 종목(NAVER·HYBE·
  S-Oil)은 DART 한글 이름(`with_ko` → `DartClient.news_search_name`, 종목분석 화면과 같은 처방 — 2026-06-08 NAVER
  0-news)으로 검색하고 이름 매칭·AI 머리('NAVER / 네이버')에도 쓴다. 하루 칸이 '한글명 확인 n/m' 을 센다. DART
  한글명이 **음역**인 회사('케이티'·'에이치엠엠')는 기사가 영문('KT'·'HMM')으로 쓰므로 영문 이름으로도 **같은 원천**에
  한 번 더 묻고(1순위가 구글로 갔으면 구글로) 링크로 중복을 빼 최근 순으로 합친다(반영분 리뷰 2026-10-13). 영문
  **이름**은 대문자·첫 글자 대문자 꼴도 같이 찾는다('S-Oil' ↔ 'S-OIL') — 첫 글자 대문자 꼴은 **네 글자 이상**만
  ('HMM' → 'Hmm' 은 감탄사라 텔레그램 잡담이 그 회사로 잡혔다) · 티커는 그대로만.
  종목분석과 **같은 인자**(28일·10건)로 불러 공용 캐시(4시간, 키 = 검색어+날짜)를 오염시키지 않는다.
- 해외: Yahoo Finance 종목 뉴스(`get_news(count=10)` — 옛 모양·새 `content{}` 모양 둘 다 읽는다), 못 받거나
  **0건이면** 구글 뉴스(미국은 `"{티커} stock"`, 그 밖은 이름 — 자산 기록의 **한글** 이름이면 한국어 locale 로
  묻는다. 일본 locale 로 '도요타' 를 물으면 늘 0건이다). 구글은 `fetch_news(empty_ok=True)` 로 불러 **0건(`[]`)과
  실패(`None`)를 가른다** — 옛 판은 0건도 '원천 실패' 로 세어 25% 판정에 섞였다(다른 호출부는 기본값 그대로). yfinance 1.7 은 깨진 응답을 예외 대신 빈 목록으로
  준다(`hide_exceptions`) — 둘 다 0건이면 yfinance 의 답(0건)으로 두고, 종목마다 원천이 준 원시 건수(`raw_n`)를
  남겨 **한 시장이 통째로 0건**이면 판정이 장애로 잡는다.
- 두 클라이언트가 항목에 `ts`(시각)를 싣게 했고(날짜만이면 창 경계가 하루 단위로 뭉개진다) 네이버는
  `naver_link`(네이버 호스팅 사본)를 따로 싣는다. 그 사본(n.news.naver.com)만 본문 앞 900자를 읽어 **AI 재료로만**
  넘긴다(종목당 2 · 실행당 200) — 저장본·화면엔 `body_chars` 만(재게시가 아니다). 아직 정리 안 된 종목의 본문은
  사이드카(`days/bodies_YYYY-MM-DD.json`, 주기가 이어서 정리하는 날에만 · 다 정리되면 지운다)가 다음 주기로 나른다
  — 본문이 수집 주기 메모리에만 있어 07:10 일시 오류 한 번이면 그날 전 종목이 본문 **없이** 정리됐는데 카드는
  '읽음' 이었다(반영분 리뷰 실측). 카드의 '본문 앞부분을 AI 가 읽음' 은 **실제로 보내 정리가 끝난 항목**에만
  (`body_used` — 길이 `body_chars` 가 아니라). 저작권 꼬리(ⓒ·Copyright·무단
  전재)는 `FOOT_MIN`(200자) 뒤에서만 자른다 — 맨 위 사진 출처('ⓒ 뉴스1 DB')에서 자르면 사진 설명 한 줄이 '읽음' 으로
  세졌다(합성 화면 실측). `BODY_MIN`(80자) 미만은 본문으로 세지 않는다. 프롬프트에서 본문은 항목 줄 상한과 **따로**
  붙는다(한 상한에 묶으면 900자 중 1/3 만 닿았다).
- 텔레그램 글은 그 종목이 나온 대목을 **가운데** 두고 자른다(`excerpt` — 앞에서부터 자르면 긴 머리말 뒤의 언급이
  통째로 잘려 AI 가 근거를 못 봤다).
- 같은 기사는 앞선 기록 **둘**과 대조해 다시 안 싣는다(날짜만 주는 원천의 창 겹침).

**텔레그램**: 'Noah의 RAG' 채널(Second Brain 이 학습하는 그 채널)을 `bot.portfolio_watch` 가 2분마다 이미
읽고 있었다(자산 zip 감시) — 거기서 **글** 메시지를 `~/.tradingagents/holdings_news/tg_inbox.jsonl`(14일) 에
남기게 했다. 추가 텔레그램 요청 0 · 엔티티 해석 요청 0(포워드 원 출처 채널 이름은 묻지 않는다 — #258
FloodWait, 포워드였는지만 남긴다). 처음 한 번만 최근 사흘 치(최근 300개 중)를 거슬러 담는다(`tg_seeded`,
실패해도 다시 안 한다). 종목 매칭은 이름·국내 코드·해외 티커가 낱말로 나온 글, AI 에는 그 대목만(`excerpt`).
다른 채널을 더하려면 그 채널을 읽는 경로가 따로 필요하다(지금은 RAG 채널 하나).

**Pros/Cons**: Gemini `gemini-2.5-flash-lite` 에 종목을 묶어(12000자 · 10종목) 보낸다. 규칙 — 그 항목에 쓰인
사실만 · 줄마다 근거 번호(`refs`) · Pros·Cons 와 `relevant` 는 같은 주제 목록(`INVEST_TOPICS` = 주가·실적·사업·
재무·지배구조·규제·소송·업황 — 두 규칙이 목록을 따로 들면 relevant 에서 빠진 근거를 단 줄이 `_clean_side` 에서
조용히 버려진다)에 닿는 것만 · 이름이 같은 다른 회사 **와 회사 이름만 나오고 투자와 무관한 소식**(그 이름을 단
스포츠 구단의 경기 결과·선수 기록, 연예·문화 행사 — 2026-10-13 두산우 카드에 야구 기사가 악재로 실렸다)은
`relevant` 에서 뺀다. 단 스포츠·연예·콘텐츠·게임이 **그 회사의 본업**(HYBE·MANU·TKO 류)이거나 회사의 수입·지출에
닿는 일(후원·마케팅 계약, 흥행 수입, 구단 매각·운영비)은 남긴다 — 그래서 키워드로 미리 거르지 않는다 · 매수/매도
권유·목표가·예측 금지. 정리 규칙(종목 칸을 뺀 프롬프트 틀)의 지문 `prompt_sig()` 를 정리한 종목에 `pv` 로 찍고,
주기는 **가장 최근 기록**의 'ok' 종목 중 지문이 다른 것을 대기로 되돌려 다시 정리한다(`requeue_stale` — 옛
Pros/Cons·relevant 를 지우고, 정리 뒤 사이드카에서 지워진 본문은 네이버 사본을 다시 읽는다 · 호출당
`MAX_BODY_PER_RUN` · 못 읽으면 본문 없이 가고 '읽음' 표시를 지운다 · AI 를 부르기 전에 저장). 가장 최근 기록만인
이유: 직전 기록까지 되돌리면 밤늦은 배포가 자정에 그날을 `_live_dates` 밖으로 밀어 옛 정리만 잃고 '마치지 못함'
으로 굳는다(독립 리뷰 재현) — 가장 최근 기록은 적어도 16시간 더 이어서 정리된다. AI 키가 없으면(`_llm_ready`)
되돌리지 않는다(지우면 멀쩡한 카드가 '키 미설정' 이 된다). 한 기록은 같은 지문으로 한 번만 되돌린다
(`requeued_for` — 판이 다른 두 프로세스가 겹치면 서로의 정리를 끝없이 되돌린다 · 못 보는 축: 옛 판으로 되돌린
배포는 그 지문이 목록에 이미 있어 다시 안 돈다). 저장 사유는 중립('AI 정리 기준이 바뀜')이고 '새 기준으로 다시
정리' 는 이어서 정리하는 날의 화면만 붙인다(#447). 되돌릴 때 옛 Pros/Cons 는 카드에서 지우되 `prev_pc` 에
보관한다 — 다시 정리가 거부로 끝나거나(3회) 그날 안에 차례가 안 오면 카드가 '⚠️ 새 기준으로 다시 정리하지 못해 옛
기준 정리를 보여 줍니다' 와 '(옛 기준)' 라벨로 보여 주고(필터·흐리게도 그 정리를 따른다), 판정 줄도 '뉴스만 표시'
라고 하지 않는다. 다시 정리가 성공하면 버린다. `--why` ④ 가 옛 기준 종목 수를 적는다(`requeue_note` — 정리된
종목이 0이면 '없음', '다시 정리' 는 그 기록이 다음 주기에도 가장 최근일 때만 약속한다: 집계 시각이 지났는데 오늘
기록이 없으면 다음 주기가 오늘을 모은다). 다시 정리한 비용은 그날 기록의 'AI N회 · $' 에 더해진다(실제로 그날 정리에 쓴 돈이다).
그 앞의 기록은 옛 정리 그대로다. 근거 번호가 없거나 `relevant` 밖이면 그 줄을 버리고 **몇 줄 버렸는지** 카드가 말한다(`dropped_lines` —
다 버리면 '가를 내용이 없음' 과 구별이 안 됐다). **무관 소식 확인**(사용자 2026-10-14 'A', 실수 #449): 규칙 5 를
넣은 프롬프트로 정리한 10-14 09:12 기록에서도 flash-lite 가 두산우 Cons 에 '야구팀 선수 부상' 을 남겨, 정리가 끝난
묶음에서 스포츠·연예 낱말(`OFFTOPIC_HINT` — 줄 글 + 그 줄 근거의 제목·요약, 본문 제외)이 있는 줄만 AI 에 한 번 더
묻는다(`check_offtopic` · `build_check_prompt` 도 `prompt_sig` 에 들어가 바꾸면 가장 최근 기록을 다시 정리한다).
낱말은 **후보만** 고르고 빼는 판정은 AI 가 한다(낱말로 바로 빼면 구단 매각·후원 계약 기사까지 빠진다, #146 —
그래서 '경기'·'부상' 은 경제 낱말과 겹쳐 목록에서 뺐다). keep=false 인 줄만 빼고(`offtopic_lines`, 카드가 수를
적는다), 그 줄만 근거로 쓰던 항목은 `relevant` 에서 빼 흐리게. 갈래: 일시 오류 → 후보가 있던 종목을 '대기' 로
되돌려 다음 주기에 정리부터 다시(확인 못 한 줄을 확인한 것처럼 남기지 않는다 · 시도로 안 센다 · 주기 멈춤) ·
거부·못 읽음·응답에 그 줄 없음 → 줄은 **남기고** 카드가 '⚠️ 다시 확인하지 못해 그대로 둠 — 사유' (모를 때 빼면
진짜 호재·악재가 사라진다). 확인 호출은 주기 상한(40)에 넣지 않는다(묶음당 많아야 2회 — 넣으면 정리한 묶음이
확인 없이 남는다) · 기록 `llm.checks` 로 따로 세고 비용은 같은 원장·카드(일자 메타 'AI N회(그중 무관 소식 확인 M회)').
한 주기 40회 상한(남으면 다음 15분 주기 '대기' — 오늘 먼저,
남은 상한으로 **직전 기록 하나**의 대기분도. 그보다 앞선 날의 대기는 다시 안 돌므로 카드가 '정리를 마치지 못함'
으로 적는다, `_live_dates`). AI 실패는 갈래로(`call_llm` → `_llm_fail_kind`): **일시 오류**(429·5xx·시간 초과·연결)는
시도로 세지 않고 그 주기를 바로 멈춘다(30분 장애가 그날 분석을 통째로 '실패' 로 굳히던 구멍) · **거부**(그 밖 4xx·
우리 쪽 오류)·못 읽음·빠짐은 시도로 센다(같은 종목 3번이면 그날은 뉴스만). 일시 오류는 **사유만** 저장하고
`retry` 표시를 단다 — '다음 주기에 다시' 는 그날이 아직 이어서 정리되는 날일 때만 화면(`_pending_reason`)이 붙인다
(저장해 두면 그날이 `_live_dates` 밖으로 나간 뒤에도 지킬 수 없는 약속이 남는다, 반영분 리뷰). JSON 설정을 빼고 다시 부르는 것은 그
설정이 400 으로 거부됐을 때만(옛 판은 모든 예외에 재시도해 장애 중 한 주기 80회를 두드렸다). 사유는 화면에 실리므로
키를 가린다 — **자르기 전에**(`_exc_msg` · 자른 뒤 가리면 경계에 걸린 키 앞 몇 글자가 남는다, #350). 원천·수집·주기
예외 사유도 같은 헬퍼. 키가 없으면 '뉴스만'(사유를 화면에). 비용은 `usage_tracker._append`(같은 파일·같은
잠금)로 usage.jsonl `subsystem=holdings_news` — 대시보드 비용 카드 '보유종목 News' 버킷 · `/usage` 줄 · 페이지
'오늘/이번 달/누적'. **누적** = 파일 합 + 30일 로테이션으로 빠진 이 보드 몫 — 로테이션 롤업(`usage_rollup.json`)에
`by_subsystem` 칸을 새로 둬 `rollup_cost_by_subsystem()` 으로 읽는다(파일 합만이면 '누적' 이 조용히 '최근 30일' 이
된다 · 이 칸이 생기기 전에 빠진 다른 보드의 비용은 총액에만 있다).

**전일대비 금액**(사용자 2026-10-14): 자산 기록엔 **수량이 없다**(뱅크샐러드 내보내기 = 평가금액·원금·수익률) — 금액은
'보유 평가금액 × 등락률' 추정이고 화면(툴팁·요약 아래 줄·가이드)이 그렇게 말한다(#165). 카드 = 등락률 옆 금액(`_prev_html`
`value` · 해외 최신일 카드는 `js-hn-amt` 재료로 `_PNL_JS` 가 환율만 곱해 다시 그린다). 요약 = 전체·국내·해외 세 칸
(`pnl_positions` — 자산 기록의 값을 매길 수 있는 보유 **전부**, ETF 포함 · 티커 없는 상품은 수·금액을 밝히고 뺌 /
`pnl_summary` — 등락률을 모르는 종목은 금액에도 분모에도 넣지 않는다, % = Σ금액 ÷ 등락률 아는 종목 평가금액 합).
**값은 장종료가**(사용자 2026-10-14 "실시간으로 가져오는게 부하가 많이 걸리면 기준을 장종료가격으로" — 코드상 열어 둔
화면 하나가 1분마다 보유 전 종목(그날 356) 시세를 서버에 묻고 서버는 60초보다 낡은 종목마다 원천을 한 번씩 두드린다 =
최대 약 350건/분(코드에서 센 상한 · VM 에서 잰 값은 아니다) · 사용자 캡처는 그 상태에서도 156종목 '미확인'). 서버가 15분 재생성 때 디스크 하루치로 굽고(네트워크 0) 화면은 **종목 시세를 묻지 않는다** — 해외 보유가
있으면 `api/live_pct?fx=1`(환율 값 풀 하나)만 **1시간마다** 묻고(사용자 2026-10-14 "1분말고 1시간으로 — 부하안가게") 국내만이면 한 건도 안 묻는다 — 서버는 값을 뒤에서만 받아 응답이 **직전** 받기의 값이므로, 응답이 비었거나 낡았으면(나이 > `FX_FRESH_SEC`) 그 주기에 **한 번만** 10초 뒤 다시 묻는다(안 그러면 늘 한 주기 낡고 밤새 안 연 아침엔 1시간 '미확인', 독립 리뷰 H1) · 카드 종가는 통화를 아는 시장만(국내 ₩ · `currency_of` 가 모르는 표기는 싣지 않는다). 요약 아래 칸은 '종가 기준
n/N종목'(서버·JS 가 `data-basis` 한 출처) · 카드 괄호 = `(종가 · 등락% · 금액)` — 종가는 등락을 낸 **같은** 경로의 끝 종가(`_card_px`: 하루치 `ROW` 의 close 칸 · Yahoo 봉 · 지난 날 카드는 그 하루치 · 사용자 2026-10-14 "실제 종가를 추가") · 맨 위 '시세 반영' 칸(`asof_line`)이 시장마다 **반영한 마지막 종가 날짜**를, 요약 아래 줄(`asof_wait_note`)이 아직 안
받은 세션을 적는다(2026-10-15 둘로 가름 · 시장마다 장 닫는 시각이 달라 한 칸에 다른 날의 종가가 섞인다 · 시장마다 **가장 이른** asof — 새 종목은
업로드 무렵 종가가 asof 라 늦은 쪽을 적으면 줄이 제 말을 뒤집는다 · 값을 못 센 시장은 날짜 대신 '—' — 적으면 그날 종가를
반영한 척하고 빼면 조용히 사라진다). 환율 표가 비면 서버가 '받는 중' 인지(`live_pct.fx_pending` → 응답 `fx_pending`)를
같이 말하고, 받는 중이면 화면은 갖고 있던 환율을 둔 채 5초 뒤 다시 묻는다(1분 = 12번까지 · 열어 둔 탭이 대시보드
재시작마다 '미확인' 이 되지 않게 — 받기를 마쳤는데 비면 그때 '환율 미확인' 이 사실). '받는 중' 은 재시작 뒤 **첫 시도가
끝나기 전**뿐이다(`fx_lookup` 은 묻는 때마다 60초보다 낡으면 새 시도를 띄우므로 시도마다 True 면 원천이 빨리 실패하는 날 화면이 '대기' 를 영원히
약속한다, 델타 리뷰 2026-10-14) · 12번 뒤에도 받는 중이면 갖고 있던 환율은 두고, 처음부터 없던 화면은 '미확인' 으로 그린다.
연결 실패면 1시간 뒤 다시 묻는다
(내려간 서버를 5초마다 두드리지 않게). 휴장 추정으로 등락 0 으로 센 세션은 카드 툴팁이 이름을 댄다(원천이 그 세션을 끝내 안 실은 경우도 같은
갈래라 그때는 그날 등락이 빠진다 — 재지 못함). ⚠️ 받을 창이 막 끝나고 다음 국가별 수집 주기(≤15분)가 놓침 사유를 적기
전엔 `market_day_status` 가 'missing' 이라 휴장 세션도 잠깐 '(—)' 다(독립 리뷰 2026-10-14 · 못 보는 축 · 자기 교정). 금액 표기 `hnAmt` ↔ `_signed_krw` 는 회귀가 값으로 대조. 요약 실패는 그 칸만
비운다(#315).
**하루치에 없는 종목 = Yahoo 일봉 종가**(독립 리뷰 2026-10-14 High): TradingView 하루치(`tv_scanner`)는 **보통주·DR 만**
싣는다(`type=stock`+`common` · `is_primary`) — ETF·우선주는 구조적으로 없고 홍콩은 하루치를 받지 않는다. 장종료가로 바꾸자
그 종목들이 '거래정지·신규상장' 이라는 틀린 사유로 영영 '(—)' 가 될 참이었다(옛 실시간 경로가 가려 주던 구멍 — 사용자
캡처의 '미확인 156' 중 얼마가 그것이었는지는 재지 않았다). 그 종목은 같은 식('기준 무렵 마지막 종가 → 같은 asof 세션
종가')을 Yahoo 일봉 종가 비로 센다: 받는 일은 봇 15분 주기 `refresh_closes`(`tick_and_render` 가 렌더 **앞**에 · 렌더와 같은
`pnl_context` 가 정한 종목·날짜만 · 이미 있으면 안 묻는다 · 못 받거나 그날 봉이 없으면 30분부터 두 배씩 최대 8시간 쉰다 —
쉬는 간격은 **그 목표 세션**의 실패만 센다(`for` · 목표가 넘어가면 처음부터) · 봉은 종가가 확정된 것(`sure` = 그 물음의
목표 세션까지 — 목표는 마감 뒤에만 정해진다)만 다음 물음에 남기고 그 뒤 봉은 다음 응답이 갈아 끼우거나 버린다(장중 봉이
종가로 남지 않게 · 응답이 짧아도 확정 종가는 남게) · 기준 세션 날 봉이 없으면 그 앞 7일 안의 봉만 쓴다 · 국내는 접미를 모르면 .KS 뒤 .KQ(한 번 받아 심볼을 배우면 다시 안 갈아 본다) · `/yfpause`
면 묻지 않고 카드가 그 사유를 말한다 · 판 종목 줄은 60일 뒤 버린다 — 물을 게 없는 주기에도)가 하고 `holdings_news/closes.json` 에 둔다 — 렌더는 디스크만.
그 세션 봉은 **세션이 끝나고 30분 뒤에 받은 것**만 쓴다(장중 봉을 종가로 굽지 않게). `auto_adjust=False`(배당·분할 소급
조정을 섞지 않은 그날 종가). 홍콩은 거래소 달력(XHKG)의 세션으로 같은 식을 센다(마감 30분 뒤부터) · 달력을 모르는
시장만 `no_close_why`. 카드 툴팁이 Yahoo 로 센 까닭을 갈래로 적는다(`_yahoo_reason` — 하루치를 받지 않는 시장 /
하루치를 놓친 세션 / 하루치에 없는 종목). 휴장 추정 세션엔 Yahoo 봉이 없으므로 종가 비는 그 앞 실제 세션까지 · 요약 아래
'아직 안 받은 종가' 줄(`asof_wait_note`)은 시장마다 그 종가를 받는 시각(`lag` — 하루치 3시간 · Yahoo 만 받는 시장 30분)을 쓴다.
**AI 응답에서 빠진 종목**(2026-10-16 일일 감사 ❌ 'Pros/Cons 실패 3종목 — AI 응답에 이 종목이 없음'): 판정 줄에 종목이
없고 응답에 무엇이 왔는지도 안 남아 '키를 바꿔 썼나 / 아예 뺐나' 를 못 갈랐다(#356·#82). 넷: ① 대조(`match_results`)가
정확한 key → `key=`·대소문자·공백을 걷은 key(`_norm_key` — 프롬프트 머리가 `### key=KR:005930` 이라 그 접두를 베낄 수
있다) → **묶음 안에서 하나뿐인** 티커 순(같은 티커가 시장만 달리 둘이면 받지 않는다, #46) ② 프롬프트 규칙 7 '하나도 빠뜨리지
말고 · 관련 항목이 없으면 빈 배열' (지문이 바뀌어 그날 기록은 한 번 다시 정리된다 — flash-lite 약 26회) ③ 빠지면 사유에
응답 key 원문(`missing_reason` — 앞 4개 + '외 N') ④ 판정 줄에 실패 종목 이름(앞 3개 + '외 N'). 그리고 `requeue_stale` 이
**실패로 굳은 종목**도 규칙 지문이 바뀌면 한 번 더 대기로 돌린다(실패가 옛 규칙 탓일 수 있다 · 보관본 `prev_pc` 는 둔다 ·
같은 지문으로는 한 기록에 한 번 · 실패에 그때의 지문 `fpv` 를 찍어 **같은 규칙으로 실패한 종목은 되돌리지 않는다** — 안 찍으면
다음 주기가 또 되돌려 호출이 두 배이고 카드가 '기준이 바뀜' 이라 거짓말한다, 독립 리뷰). 대조 세 단은 **앞 단이 이긴다**(뒤에 온
티커만의 빈 줄이 정확히 맞은 정리를 덮지 않게) · 티커 단은 응답 key 에 시장이 없거나 그 종목의 시장일 때만(`US:SAME` ≠
`KR:SAME`) · 빈 티커는 안 맞춘다 · 사유에 싣는 key 는 제어문자를 걷고 40자로 자른다(AI 가 쓴 글이 카드·결산 줄에 실린다). ⚠️ 이번 3종목이 어느 갈래였는지는 **재지 못했다**(VM 기록 미확인, #165) — 다음 실패는
사유가 응답 key 를 말한다.
**맨 위 날짜 칸 셋**(사용자 2026-10-15 "최신 기준일은 기준을 나눠야 — 오늘 자산을 업데이트 안 했지만 10-15 기준으로 주식
변동에 따라 변동"): 옛 '최신 기준일' 칸은 **뉴스를 모은 날**이었는데 자산 기준처럼 읽혔다(#34). 셋으로 가른다 — '뉴스 기준일 ·
전 기록일'(뉴스 기록 날짜) · '자산 기록(마지막 업로드)'(`_asset_upload_html` — `pnl_context` 의 `cur_ts`, 요약이 없으면 자산
기록을 직접 · 'MM-DD HH:MM · 오늘 업로드' / '· N일 전 · 오늘 업로드 없음' · 나이는 **날 단위만** — '몇 시간 전' 이면 15분
재생성마다 페이지가 바뀌어 #442 가 무너진다) · '시세 반영(마지막 종가)'(`asof_line` — 시장마다 반영한 마지막 종가 날짜,
옛 요약 아래 '반영한 마지막 종가' 줄에서 옮김 · 대기만 요약 아래에 남는다 #395). **요약 칸 이름 = 실제로 담은 세션 수**
(`pnl_span_head`, 사용자 2026-10-15 "4번은 니가 생각하기에 맞는 방향으로"): 기준이 '오늘보다 앞선 가장 최근 날짜의 마지막
업로드' 라 며칠 안 올렸거나 기준 업로드가 장 마감 전이면 칸에 두 세션 이상이 쌓인다 — 값은 그대로 두고 이름만 사실대로:
반영 세션이 모두 1 이면 '전일대비', 그 밖은 'MM-DD 기록 이후(N세션 | lo~hi세션 | 반영한 세션 없음)', 아무것도 못 셌으면
'MM-DD 기록 대비'. 세션 수 = `cum` 의 `sess`(휴장 추정 0 은 빼고 Yahoo 종가 비가 덮는 놓친 세션은 넣는다) · 기준 날 뒤 새로
생긴 종목(`newk`)은 기준이 달라 세지 않는다(그것뿐이면 센다) · 업로드 시각이 없는 기록(기준 = 지금 시각)은 옛 이름.
⚠️ 매일 아침 장 전에 올려도 저녁엔 '어제 기록 이후(2세션)' 이다 — 기준이 어제 아침 업로드라 어제·오늘 세션이 둘 다 쌓인다
(값이 원래 그랬다 · 이름이 그걸 드러낸 것).
**전일대비 기준 = KST 날짜**(사용자 2026-10-14 "자산대시보드 전번 업데이트 대비가 아니라 한국시간 전일 마지막 업데이트
대비" · "오늘 10/9 이고 그전 자산이 10/5 면 10/5 와 비교"): 자산 기록은 최신 1개 + `.bak` 뿐이라 `pnl_base` 가
`holdings_news/pnl_base.json` 장부에 **KST 날짜마다 그날 마지막 업로드**의 종목별 평가금액을 쌓는다(현재 기록 + `.bak`
을 매 렌더에 넣음 · 같은 날은 늦은 업로드가 이김 · 10일 보관). 기준 = 오늘보다 앞선 가장 최근 날짜. 앞선 날짜가 없으면
오늘 기록을 기준으로 하고 화면이 그렇게 말한다. 등락은 `cum_lookup` — 기준 업로드 **뒤에 마감한** 세션마다 TradingView
하루치의 종가 등락을 곱한 `ka`(= 기준 무렵 마지막 종가 → 받아 둔 마지막 종가) · `n` · `asof`(반영한 마지막 종가 세션 ·
곱한 세션이 없으면 기준 무렵 종가 세션) · `wait`(마감했지만 하루치를 아직 안 받은 세션 — 마감 `READY_MIN` 뒤 수집이라
그 사이 몇 시간은 **앞까지만** 센다. None 으로 두면 매일 그 몇 시간 시장 전체가 '미확인' 이 된다). 휴장 추정
(`market_day_status` 'holiday' — 원천 값이 직전 세션과 같았다)은 등락 0, 못 받은 세션('missing')은 None(지어내지 않음 ·
사유 `_prev_missing_why`). 요약·최신일 카드(`_cum_prev`)가 같은 재료(#38) · 지금 자산 기록에 없는 종목(판 종목)의 최신일
카드는 그날 기준 전날 하루 등락(`prev_changes`). 해외 원화 환율은 기준 업로드 뒤 1시간 안에 처음
본 기록에만 그때 환율 수준(`fx_levels_cached`, 디스크만)을 적어 '지금 수준 ÷ 기준 수준' — 없으면 오늘 하루 변동으로
폴백(가이드·툴팁이 '오늘 하루' 라 밝힌다 · 환율 수준은 업로드 무렵 값 풀일 때만 적는다). 기준 날 뒤 새로 생긴 종목은
지금 금액 + **그 기록 업로드 시각부터**의 누적(`cum_lookup(cur_ts)` · 기준 날부터 세면 들고 있지 않던 날의 손익을 지어낸다)
· 환율 수준도 그 기록의 것(행마다 `fb`). 하루치를 받지 않는 시장(홍콩)은 거래소 달력 세션으로 Yahoo 일봉 종가를 센다
(아래 '하루치에 없는 종목') — 거래소 달력을 모르는 시장만 `cum` 이 None → '(—)' + 사유(`no_close_why`) · 요약은
'미확인'. 장부 읽기 실패면 그 렌더는 쓰지 않는다 · 가장 최근 날은 오래돼도 남긴다.
독립 리뷰 2026-10-14(High 2 · Medium 6) 반영. ⚠️ 기준 업로드가 장중이면 그 세션 등락을
통째로 센다(업로드 시각 가격을 모른다 — 추정이라고 밝힌다).
**낮에 새로 생긴 보유**(사용자 2026-10-14): `tick` 이 오늘 기록이 있으면 `add_new_holdings` 로 기록에 없는 지금의 보유만
아침과 같은 창(`since_at` = 오늘 기록 창 시작)·규칙으로 모아 붙이고 같은 주기에 정리한다(한 주기 `MAX_ADD_PER_TICK`=20 ·
카드에 '자산 기록 변경 뒤 HH:MM 추가' · 판 종목은 남긴다 · 실패는 그 일만 건너뜀 #315).
**업종 대조**(사용자 2026-10-14 "종목코드에 따른 업종을 같이 명시하고 그거에 맞게 뉴스를" — 제우스 079370 반도체 장비
카드에 컴투스 신작 게임 '제우스' 기사): 업종 = 「국가별 심리지도」의 TradingView 하루치(`world_sectors` 스냅샷의
`industry` + 원천 한국어 라벨 `labels.ind`)에서 `industry_lookup` 이 읽는다(디스크만 · KR·US·JP·TW·CN · `_snap_tables` 가
전일 등락과 같은 캐시로 같이 푼다 · 기록 날짜 앞 거래일 하루치가 없으면 `IND_LOOKBACK`=5 거래일 앞까지). `analyze` 가
대기 종목에 `ind` 를 적고(모르면 비움 — 지어내지 않는다) 프롬프트 종목 머리에 '업종: …' + 규칙 5("이름만 같고 다른
사업을 다루는 항목은 넣지 않는다") · 무관 소식 확인도 업종을 받고 후보 낱말에 게임·콘텐츠(게임|MMORPG|RPG|구글 플레이|
앱스토어|웹툰|OTT — 게임체인저·치킨게임·제로섬 게임은 빼고 영문 약어는 낱말로만)를 더했다. ⚠️ 업종은 **동명 판별의 단서**이지
그 회사 사업의 범위가 아니다 — 같은 회사의 다른 사업부·자회사 소식은 업종과 달라도 남긴다(애플 앱스토어·소니 게임·네이버
웹툰을 지우지 않게, 독립 리뷰 2026-10-14 High). 업종 칸이 깨져도 전날 등락 표는 산다(#315). 카드는 렌더 때 읽은 업종이
이기고(적어 둔 값은 하루치가 없을 때 폴백) 룩백은 종목별로 가까운 날이 이긴다. 프롬프트 틀이 바뀌어 `prompt_sig` 가
달라지므로 가장 최근 기록이 다음 주기에 새 기준으로 다시 정리된다(`requeue_stale`). 카드 머리 '티커 · 업종' 은 렌더 때도
채운다(옛 기록 #270). ⚠️ 홍콩 등 하루치가 없는 시장은 업종이 비고 종전대로 이름만으로 판정한다.
**해외 = 원화 손익**(사용자 2026-10-14 "환율 반영 원화손익으로"): 원화 기준 등락 = (1+주가 등락)(1+원화 환율 전일대비)−1
(`krw_pct` ↔ `_PNL_JS` 의 `krw` 같은 식 · 통화 = `market.MARKET_CONFIG` · 국내엔 안 붙는다). 환율 = 네이버 원화 환율 목록
(`naver_marketindex.fetch_kr_fx` 의 `FX_<통화>KRW` — 매크로 원/달러 카드와 같은 값 풀)을 `fx_lookup`(요청 경로
무네트워크 SWR · `api/live_pct?fx=1`)으로 **화면이** 받는다. ⚠️ 서버 렌더는 환율을 굽지 않는다 — 장 중 계속
바뀌는 값을 구우면 15분 재생성마다 내용이 달라져 '내용이 같으면 안 쓴다'(#442)가 무너지고 '새 업데이트' 배너가 상시
켜진다(독립 리뷰 2026-10-14 High). 서버 칸은 '환율 대기 N'. 응답이 `fx` 를 실으면 화면 환율을 **통째로** 바꾼다(서버가
낡아서 버린 통화가 남지 않게) · 해외 원화 금액엔 '원화' 표식(괄호 %는 주가 등락이라 눈으로 나누면 안 맞는다, #33). 값 풀이 6시간보다 낡았거나 그 통화가
목록에 없으면 **지어내지 않고** 주가 등락만으로 세며 '환율 미확인 N' 으로 센다(#165). ⚠️ `FX_HKDKRW`·`FX_TWDKRW`·
`FX_CNYKRW` 가 그 목록에 있는지는 **재지 않았다**(USD·JPY 만 실측) — 없으면 화면이 '환율 미확인' 으로 말한다. 카드 %는
주가 등락 그대로라 금액 ÷ 평가금액과 다를 수 있다(툴팁이 두 등락을 적는다). 지난 날 카드는 그날 환율을 받아 두지 않아
현지통화 등락만이다(오늘 환율을 곱하면 다른 날의 등락이 된다 — 툴팁이 말한다). 두 등락의 날짜·시각이 다를 수 있다(미국
주가 간밤 · 환율 지금 · 주말·휴장엔 다른 날) — 추정치라고 화면이 밝힌다. ⚠️ 휴장 중 네이버 환율 전일대비가 며칠 고정되는지는
재지 않았다(값 풀 나이는 우리가 받은 시각이라 그 경우를 못 거른다, #274 못 보는 축).
**페이지**(`holdings_news.html`, 내용이 바뀔 때만 쓴다 #442): 최신일만 본문에 싣고 지난 날(최대 30일)은
`hn_d_YYYY-MM-DD.html` 조각을 펼칠 때 불러온다 — 보유 300여 종목이면 하루 칸이 약 0.7MB 라 30일을 한 페이지에
싣으면 약 21MB 다(2026-10-12 합성 기록으로 실측 · 종목분석 index 지난 달 조각과 같은 처방). 조각은 먼저 쓰고(새
페이지가 없는 조각을 가리키지 않게) 내용이 같으면 다시 안 쓰며(#271) 창 밖으로 밀려난 날은 지운다. 검색·필터는
불러온 날에만 걸리고 상태 줄이 '아직 안 연 날 N일' 을 적는다(펼치면 같이 걸러진다). 필터 없이 펼친 날은
불러온 뒤에도 열려 있다(기본 접힘으로 되돌리는 건 필터를 **지울 때만** — 옛 판은 불러오기 뒤의 `run()` 이 방금
펼친 날을 닫아 두 번 눌러야 열렸다). 봇은 기록을 최근 며칠만 읽는다(주기 3일 · 페이지 30일 · 감사 3일 — 보관
120일을 15분마다 통째로 읽으면 수 초·수백 MB 다), 보관 일수는 파일 이름으로 센다(`count_records`).

**판정**(`status_verdict` — 화면 상태 줄 · `--why` · board_audit 이 같이 쓴다, #35): ok(원천을 못 받은 종목이
있으면 그 수를 같이) · wait(`RUN_HOUR` 07:00 전 — 직전 주기 실패가 있으면 같이 적는다 · 집계 중) · pending(Pros/Cons 대기) ·
fail(집계 못 함 · 07:00 이 지났는데 마지막 주기가 `STALE_TICK_MIN`(45분) 넘게 전 · AI 정리 실패 · **원천 장애** —
`_outage`: 원천 전멸 / 못 받은 종목이 보유의 25% 이상이고 3종목 이상 / 한 시장(3종목 이상)이 통째로 실패 / 한 시장이
통째로 0건) · none(보유 종목 없음). 원천 장애는 대기보다 먼저 본다(대기가 오래 가면 장애가 안 보였다). 전멸만 잡던
옛 판은 국내 312종목이 다 실패하고 해외 67종목이 받은 날을 ✅ 로 찍었다(독립 리뷰 실측). `last_tick` 은 주기
**시작**에 남기고, 긴 수집 중에도 종목마다 `BEAT_SEC`(60초)에 한 번 다시 남긴다 — 시작에만 남기면 수집이
`STALE_TICK_MIN`(45분)을 넘는 날(원천이 느린 날 — 실제 길이는 재지 않았다)이 '봇 주기 멈춤' ❌ 로 읽힌다(반영분
리뷰). 정리(AI) 단계는 안 남긴다 — 그날 기록이 저장된 뒤엔 판정이 `last_tick` 을 보지 않는다(읽는 쪽이 없는 표시는
안 만든다, #291). 수집을 시작하면 지난 주기의 실패 사유를 지운다(남기면 정상 수집 내내 '오늘 집계 못 함' 이다).
국내 두 이름 검색의 두 번째 검색이 실패하면 1순위 결과로 가되 로그에 남기고, 구글로 두 번 물을 땐 `ALT_PACE` 만큼
쉰다. 본문 사이드카는 다시 읽은 기록을 저장할 때 메모리에 없는 본문을 파일에서 이어 받고, 파일을 못 읽으면 이번엔
덮지 않는다(멀쩡한 본문을 잃지 않게).

**재지 못한 것**(샌드박스는 원천에 못 닿는다, #165): 네이버 기사 화면의 `dic_area` 구조 · yfinance 뉴스의
지금 모양 · 실제 비용(추정 하루 ₩50~150 — 그날 뉴스가 있는 종목 수에 비례, 재지 않았다 · 페이지 머리가
오늘/이번 달/누적을 원장에서 실측으로 보여 준다). VM 에서
`cd ~/stock && .venv/bin/python -m bot.holdings_news --probe`(원천만 · 이 보드 기록·AI 없음 — 뉴스 클라이언트
공용 캐시는 쓴다)로 잰다. 본문 읽기는 실행마다 '본문 읽음 n/m' 으로 화면이 센다.
**못 보는 축**(#274): ① 네이버 결과는 최신 10건이라 기사가 많은 종목은 하루 중 마지막 몇 시간만 담긴다(화면
가이드가 밝힌다) ② 입력이 6시간보다 늦게 닿으면(그만큼 묵은 캐시·멈춘 수신함) 여전히 샌다 ③ 이름 검색이라 이름이
붙어 쓰인 기사('외인삼성전자')는 놓친다 ④ 텔레그램 포워드의 원 출처는 모른다 ⑤ 미국 밖 ETF 는 회사로 센다 ⑥ 일시
오류 판정은 예외의 `code`·클래스 이름으로 가른다 — 둘 다 없는 일시 장애는 '거부' 로 세져 3번이면 그날 '실패' 다.

## Multi-market expansion (US → KR → JP → TW → CN)

Phase tracking — what's done, what's blocking the next phase:

**Phase 0 — Infrastructure (done)**
- `bot/market.py` — `detect_market()` + `MARKET_CONFIG` (US/KR/JP/CN)
- `TICKER_RE` accepts numeric-start tickers (was the blocker for `005930.KS`)
- `_resolve_benchmark` picks KODEX sector ETFs for KR tickers
- `get_sector_relative_strength` uses KOSPI 200 as broad benchmark for KR

**Phase 1 — KR data sources (done)**
- `bot/dart_client.py` — DART OpenAPI thin wrapper (corp_code map cached 30d on disk, 공시 / 임원지분 / 실적 윈도)
- KR-tilted macro 9-series in `_MACRO_SERIES_KR` (USD/KRW · KOSPI · KOSDAQ · 美10Y · VIX · WTI · 구리 · CNY · JPY); `get_macro_for` routes by market
- KR consensus path: yfinance 1차 + `bot/fnguide_consensus.py` (FnGuide CompanyGuide HTML scrape) 2차 fallback; small-cap KOSDAQ degrades to "분석가 커버리지 없음" silently
- `build_instrument_context` injects DART block (최근 30일 공시 / 임원·주요주주 지분 top 5 / 다음 정기보고서 윈도) for KR tickers
- Currency rendering market-aware: ₩ whole-won for KR, $ for US

**Phase 2 — KR validation (in progress)**
- ✅ Validated: `/005930.KS` (SNG 2026-05-17), `/039030.KS` (이오테크닉스 2026-05-17). Fixes shipped from each run.
- Known yfinance KR data quality issues — list grows as we hit them, fix in code where possible, document workarounds otherwise:
  - **MUTUALFUND misclassification**: yfinance tagged 039030.KS as MUTUALFUND despite being a regular KOSDAQ company. Fix: in `build_instrument_context`, override `qt` to EQUITY for KR tickers when DART has the corp_name (DART corp_code only includes real corporations; ETFs/funds aren't in DART). KODEX/TIGER ETFs correctly fall through to the fund branch.
  - **Stock-split staleness in historical series**: yfinance occasionally serves an unadjusted historical price series alongside a split-adjusted current price (or vice versa), producing impossible-looking gaps like 039030.KS current ₩202,000 vs 50d SMA ₩445,660 (-55%). Fix: `build_instrument_context` flags any |current − fiftyDayAverage| / fiftyDayAverage > 0.40 with a sanity warning telling the market analyst to skip MA-based comparisons.
  - **Sparse coverage for small-cap KOSDAQ**: handled in Phase 1 — yfinance returns None for consensus fields and we silently degrade to '분석가 커버리지 없음'.
- Watch for additional KR failure modes: FnGuide page structure shifts, DART 429 / rate limits, currency unit drift in fundamentals tables.
- Update analyst-count / RULE-count if any KR-specific rule lands.

**Phase 3 — JP expansion (foundation shipped)**
- Ticker / classification: `bot/market.py` has `_JP_ENGLISH_ALIAS` (50+ romanized JP company names → `.T` tickers — TOYOTA→7203.T, SONY→6758.T, NINTENDO→7974.T, MUFG→8306.T, SOFTBANK→9984.T, …) + `_JP_INDUSTRY_PEERS` (30+ industries). `resolve_english_alias` / `resolve_peer_set` are market-aware.
- Sector strength: `_JP_INDUSTRY_OVERRIDES` maps yfinance industries to NEXT FUNDS TOPIX-17 ETFs (1617 식품 ~ 1633 부동산); `_JP_BROAD_FALLBACK = ("1306.T", "TOPIX (1306)")`.
- Macro: JP-tilted 9-series in `_MACRO_SERIES_JP` (USD/JPY · Nikkei 225 · TOPIX · 美 10Y · VIX · WTI · 구리 · USD/CNY · USD/KRW); `get_macro_for` dispatches by market.
- FRED client (`bot/fred_client.py`) — BoJ 정책금리 / JGB 10Y / JP CPI YoY via FRED's OECD/BoJ mirror; 12h disk cache; same shape as `bok_ecos_client`.
- EDINET client (`bot/edinet_client.py`) — daily document listing API, secCode filter (4-digit ticker + 0 checksum), surfaces 120/130/140/150/160/170/180/190/350/360 doc types (annual / quarterly / semi-annual / 임시 / 대량보유). Per-day disk cache (forever for past days, 12h for today). `next_earnings_window` infers JP fiscal-year-end 3/31 + 45/90-day filing windows.
- Kabutan consensus (`bot/kabutan_consensus.py`) — HTML scrape for target / rating (強気/中立/弱気 → 매수/보유/매도) / analyst count / last_report_date. Fallback path when yfinance is empty; mirrors `fnguide_consensus.py`.
- Kabutan news (`bot/kabutan_news.py`) — HTML scrape of `kabutan.jp/stock/news?code=NNNN`; year-implicit date resolution; 4h cache; same `{date, title, source, link, summary}` schema as `naver_news_client`.
- `build_instrument_context` injections (JP branch): JP naming directive (yfinance longName + ticker), JP currency directive (¥, 兆/億, 회계연도 3/31 인지, financialCurrency ≠ JPY 경고), EDINET 공시 / 5% 대량보유 / 분기 윈도 block, Kabutan 뉴스 block, FRED JP 매크로 block, J-REIT MUTUALFUND-misclass override.
- `get_market_signals_for` JP path: yfinance 1차 + Kabutan 2차 consensus fallback, last_report_date staleness warning shared with KR.
- `has_recent_news` JP fallback: Kabutan when yfinance .news returns 0 articles.
- `fundamentals_analyst.py` RULE 11 (JP INDUSTRY-SPECIFIC POLICY / MACRO VARIABLES — JP ONLY): 自動車·銀行·不動産·製薬·商社·반도체 장비·통신·철강·전력 9개 산업별 단일 매크로 변수 명시 의무. Keiretsu cross-holding rule deferred (current keiretsu coupling is weak vs KR chaebol).
- `analyzer._display_ticker` JP branch: prepend longName ("Toyota Motor Corporation / 7203.T") when available.
- Needs user-supplied: `EDINET_API_KEY` (free at https://disclosure2.edinet-fsa.go.jp/), `FRED_API_KEY` (free at https://fredaccount.stlouisfed.org/). Kabutan needs no key.
- Phase 3 validation: pending — `/7203.T` (Toyota), `/6758.T` (Sony), `/8306.T` (MUFG) will be the first three test cases once keys are loaded.

**Phase 4-TW — Taiwan expansion (foundation + clients + RULE 14 shipped)**
- User chose TW as Phase 4 priority 2026-05-18 after comparison vs CN:
  TW has no GFW / no geofence, yfinance US-quality coverage on large/
  mid-caps, official MOPS disclosure portal freely accessible, cleaner
  industry policy variables, ADR cross-listings (TSMC↔TSM etc.) for
  reader recognition. Expected analysis quality ~90% (JP-level), vs
  CN ~70%.
- Ticker / classification: `bot/market.py` has `_TW_ENGLISH_ALIAS`
  (60+ aliases — TSMC, MediaTek, HonHai / Foxconn, UMC, Quanta,
  Pegatron, Largan, Fubon, Cathay, Evergreen, AVC, Auras, Tripod,
  Unimicron, ASE, Powertech, AUO, Innolux, etc.) + `_TW_INDUSTRY_PEERS`
  (25 industries, tech-heavy). `MARKET_CONFIG['TW']` uses TWD / NT$
  / 0050.TW broad benchmark.
- Sector strength: `_TW_INDUSTRY_OVERRIDES` maps yfinance industries
  to Yuanta + Fubon TW sector ETFs (0053 electronics, 0055 financial,
  00891 semiconductor ESG, 0050 broad). `_TW_BROAD_FALLBACK = ('0050.TW',
  'TAIEX 50 (0050)')`.
- Macro: TW-tilted 9-series in `_MACRO_SERIES_TW` (USD/TWD · TAIEX
  ^TWII · 美 10Y · VIX · WTI · 구리 · USD/JPY · USD/CNY · SOXX) —
  SOXX included because TW market cap is ~60% TSMC + MediaTek + OSAT
  chain, all directly tied to the global semi cycle.
- FRED client extended with `_SERIES_TW`: CBC 重貼現率 + TW 10Y +
  TW CPI YoY via OECD mirror. Same FRED_API_KEY as JP.
- MOPS client (`bot/mops_client.py`) — TWSE/TPEx official disclosure
  portal. 重大訊息 + 內部人持股 + next-earnings window (TW fiscal-
  year-end 12/31). No API key. ROC date → Gregorian conversion.
- 鉅亨網 client (`bot/cnyes_client.py`) — TW's largest 繁體中文
  financial news portal, per-ticker tag pages. Same schema as Naver
  / Kabutan. No API key.
- `build_instrument_context` injections (TW branch): TW naming
  directive (longName + ticker, ADR cross-listing note), TW currency
  directive (TWD/NT$, 兆/億/万 元, financialCurrency mismatch warning),
  MOPS 重大訊息 / 內部人持股 / 次期 보고 윈도 block, 鉅亨網 뉴스
  block, FRED TW 매크로 block.
- `get_market_signals_for` TW path: yfinance only (no scrape fallback
  yet; cnyes consensus scrape would be Phase 4-TW-E expansion if
  yfinance proves insufficient for mid-cap TW names during validation).
- `has_recent_news` TW fallback: cnyes when yfinance .news returns 0.
- `fundamentals_analyst.py` RULE 14 (TW INDUSTRY-SPECIFIC POLICY /
  MACRO VARIABLES — TW ONLY): 14 industries with single dominant
  variable (半導體 Foundry → 美 對中 수출규제 + AI capex 사이클 +
  USD/TWD; IC 設計 → 5G/AI smartphone 사이클; OSAT → CoWoS capacity;
  EMS → iPhone + AI 서버; 散熱 → NVIDIA Blackwell 채택률; PCB →
  ABF substrate; 광학 → iPhone camera; 패널 → DSCC index + 한·중
  panel 가동률; 金融 → CBC 重貼現率 + 생보 USD/TWD 손익; 海運 →
  SCFI; 通信 → 5G ARPU; 石化 → 油價 + 中国 PE/PP 수요; 自動車 →
  Toyota brand + USD/TWD; Biotech → FDA + Medicare). ADR / .TW
  multiples mixing FORBIDDEN.
- `analyzer._display_ticker` TW branch: longName prefix ("Taiwan
  Semiconductor Manufacturing Company / 2330.TW").

**Phase 4-CN — China + HK expansion (Foundation shipped 2026-05-18)**

Phase 4-CN-A Foundation shipped 2026-05-18 — all 6 design decisions
(AKShare 전체 설치 lazy import, CN_A + HK 시장 분기, A주 default + HK
명시 dual-listing, STAR/ChiNext ±20% RULE 13 명시, 港股通 flow High
priority, RULE 13 13 산업 모두) user-ratified at recommended Option α
defaults. Foundation includes:
 • bot/market.py — MARKET_CONFIG['CN_A']/['HK'] 분리, detect_market
   .SS/.SZ/.BJ→CN_A + .HK→HK, detect_cn_sub_market() returning
   CN_A_MAIN/CN_A_STAR/CN_A_CHINEXT/CN_A_BJSE/HK_MAIN/HK_GEM (for
   RULE 13 ±limit reasoning), _CN_ENGLISH_ALIAS (~60 entries —
   Tencent/BABA/JD/BYD/CATL/SMIC/Moutai/4대은행/Internet VIE), peer
   set dicts _CN_A_INDUSTRY_PEERS + _HK_INDUSTRY_PEERS covering all
   13 RULE 13 industries (백주/은행/부동산/Internet VIE/半導體/EV/배터리/
   광전지/보험/통신/항공/석유철강/소비가전).
 • sector_strength_tools.py — _CN_A_INDUSTRY_OVERRIDES (国泰CES半导体/
   华宝中证银行/医疗/주류/汇添富 소비/国泰 신에너지차/易方达 신에너지/
   光伏/통신/부동산/에너지/강철/家电 ETFs), _HK_INDUSTRY_OVERRIDES
   (恒生科技 internet+semi+EV/HSCEI 은행+보험+石油+통신/HK property),
   broad fallbacks 510300.SS / 2800.HK.
 • macro_context_tools.py — _MACRO_SERIES_CN_A (9종: USD/CNY + CSI 300
   + HSI + 美10Y + VIX + WTI + 구리 + USD/JPY + USD/HKD), _MACRO_SERIES_HK
   (HKD peg + HSI + HSCEI + 美10Y + VIX + WTI + 구리 + USD/CNY + CSI 300).
 • bot/dashboard_server.py — _TICKER_RE 정규식이 첫 문자 [A-Z0-9]로 완화
   되어 CN/HK 숫자 시작 ticker 도 대시보드 URL 통과.
 • bot/telegram_bot.py 도움말 — 진행 중/예정 12 섹션의 중국 라인이
   "Foundation 가동" 표기로 업데이트.

Phase 4-CN-B AKShare client shipped 2026-05-18:
 • bot/akshare_client.py — lazy-import wrapper (~600 lines, AKShare
   ~200MB dep loaded only on first CN_A/HK analysis). 7 endpoint
   classes wrapped:
    - 공告: stock_zh_a_disclosure_announcement_cninfo (A주 巨潮资讯)
      + stock_zh_h_disclosure_em (HK 东方财富), 최근 30일 / 상위 8건
    - 主要 流通股东: stock_circulate_stock_holder (A주 top-10 분기갱신)
    - ST/*ST: stock_zh_a_st_em — 거래소 특별처리 분류 (HARD GUARD)
    - 停牌: stock_zh_a_stop_em — 거래정지 상태 (HARD GUARD, 차트 freeze)
    - 港股通 flow: stock_hsgt_north_net_flow_em + south_net_flow_em
      5거래일 净 매수 합계 (KR pykrx flow 등가물)
    - CN 매크로: macro_china_lpr + macro_china_cpi_monthly +
      macro_china_pmi/pmi_yearly (LPR 1Y/5Y + CPI YoY + 제조 PMI)
    - 东方财富 news: stock_news_em — 个股 中文 뉴스 (Naver/Kabutan/
      cnyes 등가물). HK 종목은 best-effort (Eastmoney HK 커버리지 lag).
   모든 endpoint 12h disk cache + AKShare ImportError graceful
   degradation. CN_A 5자리 SH/SZ/BJ prefix + HK 5자리 padded 변환.
 • agent_utils.py build_instrument_context: CN_A/HK branch 추가 —
   ST HARD GUARD banner + 停牌 HARD GUARD banner + AKShare 公告/홀더/
   윈도 block + 港股通 flow block + 东方财富 뉴스 block + CN 매크로
   block. _section_allowed gate 확장: eastmoney_news (시장+펀더멘털
   제외), hsgt_flow (시장만 포함), akshare_macro (감정 제외).
 • Rule A DATA OFFLINE: AKShare 미설치 시 anti-hallucination guard 가
   '公告 dates / 主要 流通股东 / 港股通 flow / LPR 절대 fabrication 금지'
   directive 주입.
 • has_recent_news: CN_A/HK fallback 가 AKShare Eastmoney 로 라우팅 —
   yfinance .news 비어있어도 中文 뉴스 fallback 작동.

Phase 4-CN-C RULE 13 + STAR/ChiNext + Dual-listing + VIE shipped 2026-05-18:
 • fundamentals_analyst.py — RULE 13 신설 (RULE 10 KR / RULE 11 JP /
   RULE 12 US / RULE 14 TW 와 동일 shape, 13 산업 단일 매크로 / 정책
   변수 명시 의무): 白酒 茅台 1499元 / 4대 国有 은행 LPR + 三道红线
   / 부동산 三道红线 + 首套房 LPR / Internet VIE 反독占 + 판호 + 美
   entity list + VIE 구조 자체 risk / 半導體 国産대체 美 BIS / EV
   정부 보조금 + 미·EU 관세 / 锂电池 锂가격 + IRA / 光伏 反倾销 +
   CBAM / 보험 国债 10Y + 港股通 southbound / 통신 5G ARPU + 美 SDN /
   항공 油价 + 春운 / 석유철강 双碳 限産 / 소비가전 美 관세 + 以旧
   换新. STAR/ChiNext 일일 한도 ±20% RULE 보강. ST/*ST + Dual-listing
   + Internet VIE 위험 + 港股통 flow dominant 변수 보강.
 • DOMINANT VARIABLE ENFORCEMENT 헤더: 'RULE 10/11/12/14' →
   'RULE 10/11/12/13/14' 로 확장.
 • build_instrument_context: detect_cn_sub_market() 호출 시 sub-board
   ±limit 인지 banner 자동 주입 — CN_A_STAR / CN_A_CHINEXT / CN_A_BJSE
   / HK_GEM 별 일일 한도 명시. 메인보드는 banner 없음 (기본값).

✅ Phase 4-CN-D validation — 완료 (fix#1~#11, commits 91427a9~925f926):
 CN/HK + TW/JP/KR 크로스-마켓 검증 포함. BYD/Tencent/현대차증권/
 노바렉스/LG생활건강 등 11개 fix batch 완료.
Rule applies to all analyses going forward — Foundation is universal-
by-default (every analyst sees CN_A/HK as separate first-class markets,
not as a "CN fallback"). Each Foundation file change covers US + KR +
JP + TW + CN_A + HK consistently.

**Phase 4-CN — original deferred design (preserved for follow-up commits)**
- After TW validation lands, start CN expansion. User-confirmed scope
  2026-05-18: HK + A주 대형, AKShare-based data clients, Tushare
  deferred. Expected quality ~70-75% (lower than TW due to GFW +
  weaker free API ecosystem + policy-shock event volatility).
- Same shape: market-specific benchmark mapping + data source adapters
- CSI 300 + Hang Seng sector mappings, AKShare for filings + news +
  consensus (no API key needed), FRED for LPR + CPI (same key as JP/TW).
- RULE 13 (CN INDUSTRY-SPECIFIC POLICY): 백주 / 4대 은행 / 부동산 /
  Internet VIE / 半導體 國産代替 / EV 補助金 / 锂电池 / 光伏 / 보험 /
  통신 / 항공 / 红筹 vs H-share vs ADR vs VIE structure 인지.
- Need user-supplied: none planned (AKShare key-less; FRED already
  registered). Tushare deferred unless AKShare reliability issues
  surface during validation.

## 실거래 실행 — 설계 + E0 페이퍼 엔진 (진행 중, 2026-06-05)

`docs/execution_architecture.md` (v0.1) — NOAH 분석 신호를 실제 주문으로
연결하는 안전 아키텍처·가드레일. 불변 7원칙(fail-closed·paper-first·
human-in-loop·하드 캡 코드강제·idempotency·kill-switch·분석≠실행 분리),
**멀티 브로커 시장별 라우터**(브로커=pluggable 어댑터, 나머지 계층 broker-
무관): KR=KIS(모의투자 ✅)·TW/EU=IBKR(유니버설·paper)·US/JP/HK/CN=KIS해외
또는 IBKR·Toss=오픈 후. ⚠️ 외국인 접근 규제(TW FINI·CN Stock Connect)는
ADR 우회. 단계 E0(페이퍼)→E1(shadow)→E2(live confirm)→E3(bounded).
⚠️ **현행 '알림만(교육)' 스탠스를 뒤집는 결정** — E2(실주문) 전 이
CLAUDE.md 정책 변경 + §12 결정(캡 수치·트리거·horizon)이 선결.

**E0 페이퍼 엔진 = 구현 완료 (리스크 0·돈 0).** `bot/paper_trading.py` —
모의 계좌(시작 ₩10M)·시장가 즉시 체결(glitch-guarded 현재가, chart_data
재사용)·KR(₩)+US($ FX환산)·포지션/평단/실현·미실현 P&L. 순수 ledger
math(`_apply_buy/_apply_sell`, idempotency key·weighted avg·FX-aware
realized)는 단위테스트. `/paper [buy|sell|close|reset]` 텔레그램 명령 +
`paper.html` 대시보드(nav 워치리스트 뒤 🧪) + startup regen. **실주문 없음**
— 나중에 이 위에 KIS/IBKR 어댑터가 '모의 체결→실주문' 교체로 얹힘. 지정가/
next-open PENDING·NOAH 자동신호 = E0.5b+ 증분.

**E0.5a Risk Gate = 완료.** `bot/risk_gate.py`(순수·broker-무관·단위테스트) —
주문 전 하드 캡 fail-closed: 거래당/종목당 비중·동시 종목 수·일일 실현손실
HALT + **kill-switch**(`~/.tradingagents/TRADING_HALT` 파일, 봇 밖에서도 touch
가능). **매수만 게이트, 매도/청산은 항상 허용(de-risk)**. `paper_trading._order`
가 매수 전 `check_order` 호출. `/paper halt`·`/paper resume` 로 kill-switch
토글, `/paper` 요약 + `paper.html` 에 게이트 상태/배너. ⚠️ 캡은 **페이퍼
프로파일**(거래당 60%/종목당 80%/10종목/일손실 30% — 테스트 안 막힘); 실거래
(E2) 전 §5 LIVE 값(2%/10%/5/3%)으로 조이고 LIVE 프로파일 분리. **같은 게이트가
실거래에도 재사용**.

**E0.5b NOAH 판정 → 자동 신호 = 완료.** `bot/paper_signals.py`(분석≠실행
분리 — analyzer 가 아니라 이 레이어가 신호를 주문으로 변환). `on_analysis
(ticker, rating)`: 매수(Buy/Overweight)→자본 5% 사이징 페이퍼 매수+진입 후
**5거래일 자동 청산**(market_calendar), 매도(Sell/Underweight)→보유 시 청산,
보유→무시. **기본 OFF**, `/paper auto on|off` 로 opt-in. 멱등 idem=auto:
{ticker}:{KST date}. Risk Gate 동일 적용. 배선: telegram 단일 분석 완료
직후(summary 전송 뒤) `on_analysis` 호출→알림 채널 전송(graceful, 분석
흐름 무영향). `paper_trading.buy_value`(금액 사이징)+`close_due_positions`
(5거래일 만기 청산, `_periodic_dashboard_refresh` 00:01 KST 에서 호출)+
`_set_horizon`. /paper 요약·paper.html 에 자동매매 ON/OFF + 포지션 🤖~청산일 배지.

**E0.5c 다듬기 = 완료.** (1) **horizon 청산 채널 알림** — `_periodic_dashboard_
refresh(application)` 가 close_due 청산분을 CHANNEL_CHAT_IDS 로 '🤖 자동청산
(5거래일 만기)' 전송(조용히 안 닫힘). (2) **사이징 설정** — `/paper auto size N`
(`paper_trading.set_auto_size`, 1~50% clamp, 계좌 `auto_size_pct` 저장, paper_
signals 가 읽음). (3) **성과 통계** — `paper_trading.trade_stats()`(청산 실현
기반 거래수·승률·평균), `/paper`·paper.html 에 '거래 N회·승률 X%' + 사이징
표시.

**E0.5d 다듬기 = 완료.** **자산 추이 equity 커브** — `paper_trading.snapshot_
equity()` 가 오늘(KST) 자산 1점을 `equity_history`(365 cap, 일별 dedupe)에
기록. `regenerate_paper_index`(매 페이퍼 액션)·reset(baseline)·자정 regen 이
호출 → paper.html 에 **인라인 SVG 폴리라인**(외부 라이브러리 0, 2점 이상일
때, 상승 초록/하락 빨강) + '시작 → 현재' 라인. 커브는 일별로 누적(오늘부터).
**DM 자동신호는 불요** — DM `/TICKER` 은 hint 만, 분석은 채널 전용(on_channel_
post)이라 기존 훅이 전 분석 커버.

**E0.5e 자동 안전성 + 라벨 명확화 = 완료 (AAPL 2026-06-06 review).** (a)
**라벨 명확화** — "🧭 투자 계획" → "**🧭 투자 계획 (리서치 매니저)**"(PM 아님!
외부 리뷰어가 리서치매니저를 PM으로 오독→'합산 파서 고장' 오진). divergence
배너도 "**PM(최종 결정권자)의 자체 판단 — 리서치 매니저·트레이더와 다른 결론**"
으로(섹션 regex `🧭\s*투자\s*계획\b` 는 prefix+\b 라 suffix 무해, dashboard dup
마커는 substring 라 무해). 코드 확인 결과 그 케이스 최종 Hold 는 **PM 의 진짜
결정**(시스템 강제 아님 — `_check_pm_override_required` None 반환), 배너 정확.
(b) **자동 컨빅션 게이트** — `paper_signals._is_contested(summary)` 가 요약에
'방향 상충/시스템 강제/PM OVERRIDE/자동 차단/다른 결론' 마커 있으면 contested
로 보고 **신규 자동매수 보류**(수동 확인 권장). 청산은 de-risk 라 진행(Risk
Gate 철학 동일).

**E0.5e+ 결정 체인 audit 로깅 = 완료 (추적성).** 각 자동매매(매수/보류/청산)
시 `paper_signals._extract_chain` 이 **RM 추천 / 트레이더 액션 / PM 최종 /
분석가 다수 / discipline 발화 / contested** 를 추출(RM·트레이더는 full report
섹션, 다수·banner 는 요약 카드 파싱) → `~/.tradingagents/paper/auto_audit.
jsonl` 에 `{ts,ticker,chain,outcome}` append + 알림 메시지에 compact 체인('RM
Overweight·Tr Buy·PM Hold·다수 보유') + `paper.html` '🤖 자동매매 결정 이력'
표(최근 10). 어느 매니저가 뭘 말했고 왜 그 결과가 났는지 영구 추적.

**E0.5f 지정가 주문(limit) = 완료.** `/paper buy TICKER 수량 @지정가` →
현재가가 조건(매수 ≤·매도 ≥) 미충족이면 `pending` 보관(체결 X), 충족이면
즉시 체결(지정가보다 유리/동일). `_periodic_paper_pending`(30분)가 fill_
pending() 으로 가격 도달 시 시장가 체결(Risk Gate 포함)+채널 알림+regen.
`/paper pending`(목록)·`/paper cancel id|TICKER|all`. `paper_trading.
_marketable`/`fill_pending`/`cancel_pending`/`list_pending`. paper.html 에
⏳ 지정가 대기 표. 멱등 idem 으로 중복 대기 차단. dynamic comps(mega-cap→
Mag-7)·라벨 명확화 별도 커밋. trader pct-only 는 기존 가드+auto live-price
로 안전 처리라 보류(프롬프트 변경 회귀 위험).

## 휴장일-인지 거래일 캘린더 (2026-06-05)

`bot/market_calendar.py` — `exchange_calendars`(무료·무키·전 시장
XNYS/XKRX/XTKS/XTAI/XSHG/XHKG)로 `add_trading_days`/`next_trading_day`/
`is_trading_day`. graceful None(라이브러리/시장 미지원). `auto_resolve`
의 `_fetch_returns`(5거래일)·`_fetch_returns_calendar`(N캘린더일) readiness
gate 가 'holding_days+3 캘린더일' 근사 대신 만기 세션 + `_SETTLE_BUFFER_
DAYS`(1) 로 공휴일까지 반영(윈도에 공휴일 끼면 일찍 발동해 부분 결과를
최종 기록하던 오발 차단). None 시 기존 휴리스틱 폴백(회귀 0). requirements
에 `exchange_calendars>=4.5`. 실측 VM 검증(샌드박스 pandas/lib 부재).
실행 서브시스템도 거래일 만기 계산에 재사용.

## Universal guard symmetry (US ↔ KR ↔ JP ↔ TW)

All structural guards added during KR/JP expansion now also cover US,
preventing US-side asymmetric weakness. Reflect this in any future
review:

- **종목별 실제 상·하한가로 glitch 임계 정밀화 (KR, 2026-06-05)** —
  price-glitch 가드가 KR 일일 한도를 하드코딩(±35%)하던 것을, KIS
  `get_current_price` 의 `stck_mxpr`(상한가)·`stck_llam`(하한가)로 정밀화.
  `price_sanity.exact_session_gap(prev_close, upper, lower)`(pure·0.35 캡
  밖 오파싱 방어) 가 정확한 일일 max 변동률 산출 → `agent_utils._compute_
  technical_snapshot` 이 KR 종목에 한해 `snapshot_gap_for_market`(0.35)
  대신 사용(전일종가=현재가/(1+등락률/100), KIS 실패 시 기본값 폴백).
  market-gated(소스가 KR/KIS) 이나 원칙(거래소 일일 한도 있으면 정확값)은
  universal. 실측 VM(KIS 키).
- **KR 차트 라이브 현재가 = KIS 실시간 우선 (2026-06-05)** —
  `chart_data._live_last_price` 가 KR 종목이면 `kis_client.get_realtime_
  price`(2분 캐시, 12h `get_current_price` 와 별개) 를 yfinance fast_info
  (~15분 지연·KR EOD) 보다 우선. 검증(직전 종가 대비) 통과 시 사용, 실패/
  비-KR/creds 부재 시 yfinance 폴백. 호출은 차트층 5분 + KIS 2분 캐시로
  이중 bound. 대시보드 차트 가이드도 동기 갱신. 1분봉 intraday 차트 후속.

- **호가 글리치 가드 전 대시보드 일괄 (2026-06-12, KLAC $2,411/$3.15T
  surfaced — 사용자 'KLA 같은 사례 안 나오게 모든 대시보드')** —
  `price_sanity.quote_glitch_gap(last, prev, 0.75)` 공유 프리미티브
  (순수·단위테스트): 직전 종가 대비 ±75% 초과 = yfinance 분할 미조정/
  stale 글리치 (대형주 일일 ±75% 는 무한도 시장에서도 비현실 → 진짜
  뉴스 갭 보존). 적용 지점: ①검색카드/상세(`stock_snapshot` — 가격→직전
  종가 교체 + 시총 재산출 + ⚠️ 표기) ②관심종목(`market_favorites._refresh`
  — 가격·시총) ③홈 live 등락(`market_overview` — daily 봉 폴백) ④미국
  Daily Byte(지수 snap 교체 + 무버 글리치 종목 제외) ⑤시총 fetch
  (`finviz_client._fetch_mcaps` — prev/last 비율 역보정, 신고저·무버
  카드 공용). 차트/분석 경로는 기존 가드(`last_close_is_glitch` 등) 유지.
  **2차 가드 (KLAC 잔존, 2026-06-12 밤)**: price·previousClose 가 **둘 다
  같은 미조정 기준**이면 상대비교 1차가 장님($2,411 vs $2,398 통과) —
  조정 일봉 히스토리 종가와 교차(±75%)해 교체. 적용: 검색카드/상세 +
  관심종목 + 홈 live(batch 일봉과 교차, 호출 0) + 미국 지수 snap +
  시총 fetch. 비슷한 케이스 전부 = 이 5표면 + 차트/무버(이미 히스토리
  기반이라 면역).
- **현재가 글리치 가드 (price-glitch HARD GUARD, 2026-06-04)** —
  `bot/price_sanity.py` (의존성 경량·순수·단위테스트 가능). yfinance 가 한
  종목의 한 시점 가격을 잘못된 분할/조정 기준·stale·junk 로 반환해 phantom
  폭락/급등을 만드는 클래스. 파크시스템스 140860.KS 2026-05-20 surfaced:
  분석·차트 둘 다 현재가 ₩163,700 (실제 ~₩280-300K, **52주 최저 ₩205,000
  미만 = 물리적 불가능**, 10EMA 대비 -43%) → 시장·펀더멘털·트레이더 전원이
  phantom 폭락 위에 Sell/Underweight 결론을 쌓음. 사용자 정책 2026-06-04:
  **교체(직전 정상 종가) 우선, 안 되면 차단·중립**. 적용 (전부 universal):
  - **분석 SSoT 교체** — `_compute_technical_snapshot` (agent_utils) 가
    `last_close_is_glitch` 로 마지막 일봉 종가가 직전 종가 중앙값 대비 시장
    일일 한도(KR/JP/CN/TW ±35%, 그 외 ±50%) 초과면 그 봉을 드롭 → 현재가·
    10EMA·50/200SMA·RSI·MACD·볼린저 전부 직전 정상 종가 기준 재계산 + 보정
    배너. 실제 한도 이동(KR ≤±30%)은 절대 안 드롭.
  - **값 블록 차단** — FACTUAL ANCHOR (`_build_factual_anchor`) 가
    `price_outlier_vs_refs` (현재가 < 52주 최저 / > 52주 최고, 또는 50d·
    200d MA 둘 다에서 > ±35%)로 outlier 감지 시 블록-레벨 ⛔ HARD 경고
    (기존 `_52w()` 인라인 ⚠️ 는 LLM 이 조용히 떼버려 무력화됐던 것 보강 —
    이번 케이스가 정확히 그 경로로 누수). 가격 파생 등락·괴리·valuation
    5거래일 dominant 인용 금지 directive.
  - **Comps 마스킹 (④, 티로보틱스 117730 2026-06-04 review)** — 같은
    `price_outlier_vs_refs` 로 현재가 suspect 시 MANDATORY COMPS 블록의
    **subject 행에 ⚠️ 데이터 격리 플래그**(PBR/PSR 등 가격파생 멀티플 신뢰성
    낮음, 절대값 매출/이익 위주 비교). 분석가가 행을 verbatim 복사하면 플래그
    도 함께 전파 → Comps 표에서도 일관되게 노출. ①②③ 후 frozen 케이스가
    드물어 impact 작지만 일관성 보강.
  - **차트(이미 배포 2026-06-04, `bot/chart_data._live_last_price`)** —
    라이브 ~15분 현재가가 시리즈 종가 대비 비현실이면 직전 종가로 폴백.
    셋이 같은 글리치 클래스를 분석·표시 양면에서 차단. ⚠️ no-limit 시장
    (US/EU/HK)은 진짜 뉴스 갭 보존을 위해 밴드가 느슨(2x/0.5x) — magnitude
    만으론 진짜 -40% 뉴스 갭과 글리치 구분 불가하므로, 분석 SSoT 의 series-
    median 교체 + 52주/MA outlier 검사가 1차 방어선.
- **freeze 가드 52주-레인지 게이트 (`should_hard_freeze_technicals`,
  2026-06-04)** — 30% SMA-gap HARD GUARD(`agent_utils` ~4150) 의 **오발**
  보강. split-staleness 는 현재가를 52주 레인지 밖으로 밀어내지만(글리치),
  진짜 하락/급등은 레인지 안이다. 티로보틱스 117730 2026-06-04 review:
  현재가 ₩11,280 ∈ 52주[₩9,820~₩30,900] 의 실제 -41% drawdown 인데
  shares×price↔marketCap divergence(비-가격축, suffix 오조회發 가능) 신호로
  HARD GUARD 가 발화해 기술분석 전체를 freeze. fix: price-axis 신호(split/
  거래정지/시장경보)면 항상 HARD, 그 외엔 현재가가 52주 안이면 SOFT 강등
  (marketCap divergence 는 valuation 데이터 lag 라 기술지표엔 무관). 140860
  류(현재가 < 52주 최저)는 outside-range 라 HARD 유지. `bot/price_sanity.py`
  순수 함수(단위테스트). Universal.
- **52주 범위 안 MA-대이격 ≠ 글리치 (`price_outlier_vs_refs` 정정, 삼성전기
  009150.KS 2026-06-04 review)** — 위 '값 블록 차단'·'Comps 마스킹'이 쓰는
  `price_outlier_vs_refs` 의 MA-이격 분기(50d·200d 둘 다 >±35%)가 **유효 52주
  범위 안에서도 발화**해, 진짜 포물선 급등/깊은 하락을 '데이터 이상'으로
  오발하던 것 차단. 009150: 시뮬 환경 실제 ~14배 급등(현재가 ₩1,716,000 ∈
  52주[₩122,800, ₩2,200,000], PER 162 = 진짜 froth)인데 MA +95%/+317% 이격
  으로 suspect 발화 → 정확한 데이터를 '신뢰성 낮음' 라벨해 진짜 고평가(froth)
  신호를 묻음. fix: MA-이격은 **유효 52주 ref(low+high 둘 다) 부재 시에만**
  발화(docstring 원래 의도 복원). 52주 범위 안이면 큰 MA-이격 = 진짜 강추세지
  글리치 아님 → '데이터 이상' 마스킹 안 함(분석가가 '과열/평균회귀 리스크'로
  정확히 서술). 52주 위반(140860 류)·단일봉(`last_close_is_glitch`)·52주 부재
  MA fallback 은 그대로 글리치 차단. ⚠️ **DATA INTEGRITY ABSOLUTE RULE** 교훈:
  외부 리뷰가 stale 실세계가(SEMCO ~17만원)로 실 시뮬값(₩1.716M)을 10x 글리치
  로 오인 → API/시뮬값이 정답, 사전지식이 stale(동국S&C 100130 precedent).
  magnitude 만으론 진짜 급등과 글리치 구분 불가 → in-range 는 신뢰가 default.
- **마크다운 표 구분선 자동 삽입 (`bot/md_tables.insert_table_separators`,
  2026-06-04)** — analyst LLM 이 GFM 표 헤더 다음 필수 구분선(`|---|---|`)을
  빼먹으면 표 전체가 raw `|...|` 텍스트로 깨지거나 텔레그램에서 bullet 로
  flatten 됨. 티로보틱스 117730 2026-06-04 raw 확인: `요약표\n| 지표 | 현재
  값 | 비고 |\n| 평균 | ... |` (구분선 없음). `analyzer._polish` 파이프라인
  (split-inline-tables 다음)에 스텝 추가 — 헤더 행 다음이 데이터 행인데
  구분선이 없으면 헤더 컬럼 수만큼 `|---|...|` 삽입. valid 표는 idempotent
  (무변경). 경량 모듈로 분리해 단위테스트. Universal — 전 분석 출력.
- **공시→뉴스 fallback (저커버리지 KR/JP/TW/CN/US, 2026-06-04)** — 뉴스 기사
  0건이어도 공식 공시(수주/계약/실적)가 있으면 그게 primary catalyst.
  티로보틱스 117730 2026-06-04: 북미 물류·AMR 수주가 **'공시로'** 나왔는데
  yfinance+Naver 기사 0건이라 news/sentiment 가 통째로 skip. fix: `has_recent_
  news` 가 뉴스 API 모두 비면 시장별 공시 클라이언트(KR DART / JP EDINET /
  TW MOPS / CN AKShare / **US EDGAR 8-K**)의 최근 14일 공시를 확인 → 있으면
  분석 진행(공시 블록은 build_instrument_context 가 분석가에 이미 ungated
  주입 → gate 만으로도 분석가가 공시를 봄). 뉴스 부재 시 "위 공시 블록을
  material news 로 활용하라" directive 는 KR/JP/TW/CN/US 5개 시장 전부에 주입
  (영문 무관 헤드라인 메우기·날조 금지). skip 메시지도 "+ 공시 0건"(KR DART /
  JP EDINET / TW MOPS / US SEC 8-K) 으로 정확히 갱신(공시까지 확인됐음 표기). 데이터
  소스가 시장별이라 market-gated(CLAUDE.md documented data-source 예외) —
  원칙(뉴스 부재 시 공식 공시 fallback)은 universal 5개 시장 전부. ⚠️ 품질
  차등: KR DART / TW MOPS 重大訊息 / US 8-K = timely material events(강함);
  JP EDINET = periodic(분기/연차)+大量保有 (timely 적시공시 TDnet 미포함 —
  Kabutan 이 1차로 timely 커버, EDINET 은 14일 내 실적 filing 보완); CN
  AKShare = dep 무거움·HK lag.
- **Trader Stop Loss 환각 배너 권장 stop (`_flag_trader_price_hallucination`,
  2026-06-04 ①-lite)** — 기존 2층 가드(trader.py 프롬프트 ±15% + Python
  백스톱)가 Entry/Stop/Target 이 현재가 ±tol 밖이면 ⚠️ 경고 + entry 권장
  범위를 emit. MRVL 2026-06-04: Trader 가 폭등 전 옛 주가(~$72, 52주 최저
  $61 부근)에 anchoring 해 $301 종목 Stop Loss $72(-76%) 출력 → 배너는
  정확히 발화했으나 stop 대안은 없었음. fix: Stop Loss 가 flagged 면 배너에
  롱(-5~8%)·숏(+5~8%) 권장 stop 밴드도 함께 제시(구체 fallback). warn-only
  유지(auto-correct 안 함 — 진짜 이동 가능성). 리뷰어의 %/ATR 재설계·요약
  표 JSON 락은 효용 대비 침습/리스크 과다로 채택 안 함(불릿 요약은 readable,
  117730 의 깨진 파이프 표와 다른 클래스). Universal — 전 시장.
- **SEC XBRL 권위 재무 (US authoritative financials, 2026-06-04)** —
  `bot/edgar_client.py` `get_key_financials(ticker)` 가 data.sec.gov
  `/api/xbrl/companyconcept` 에서 매출/순이익/EPS희석/영업현금흐름/자산/
  부채/자본/발행주식수 8개를 **실제 10-K/10-Q 원본**(us-gaap/dei)에서
  fetch (CIK 맵 24h + concept 12h 캐시, 무키, UA 헤더, 404=concept 부재로
  빈 캐시). metric 당 concept fallback 리스트(Revenue 4종 등 filer 별 태깅
  차이), 정정 공시는 max filed 선택, annual(FY/10-K) + 최근분기 병기.
  `format_xbrl_block` → `_prefetch_market_io` US 브랜치 병렬 task
  `edgar_xbrl` (지연 0, 8 HTTP·12h 캐시) → build_instrument_context 가
  **펀더멘털 분석가만**(market/social/news 는 `_ANALYST_CONTEXT_EXCLUDE`
  로 제외, cashflow/balance/ratios 와 동급) 주입. directive: "US 재무는
  SEC 원본 최우선 인용, yfinance 와 다르면 SEC 정본, 글자단위 사용".
  **이것이 US 의 DART/EDINET/MOPS 등가물** — KR/JP/TW 는 공식 공시 원본을
  쓰는데 US 만 yfinance 집계에 의존하던 비대칭 해소. **Phase 2 완료
  (2026-06-04)**: (a) **ADR/외국법인 20-F IFRS** — metric 당 us-gaap +
  ifrs-full concept fallback (Revenue/ProfitLoss/Equity 등), `_choose_unit`
  이 외화 단위(EUR/JPY/CNY) 자동 선택 + 표시, 연간 form 필터 10-K/20-F/40-F.
  (b) **yfinance divergence 자동 플래그** — 발행주식수(point-in-time 라
  깨끗이 비교 가능)만 robust 하게 대조: SEC vs yfinance 10%+ 차이 시 ⚠️
  "분할/stale 의심, SEC 우선"(injection 이 `_instrument_info.sharesOutstanding`
  전달). flow 지표(매출/순이익)는 TTM≠FY 노이즈라 자동 대조 미적용(의도).
- **MANDATORY COMPS PEER SET** — `_US_INDUSTRY_PEERS` (bot/market.py)
  with ~70 yfinance-industry rows covers S&P 500 mega/large + active
  mid-caps. `resolve_peer_set` dispatches by market: KR→`_KR_*`,
  JP→`_JP_*`, default→`_US_*`. Peer multiples pre-fetch (Rule C in
  agent_utils._fetch_peer_multiples) runs for any market once a peer
  set is returned.
- **CORPORATE ACTION HARD GUARD — 4-source** in build_instrument_context:
  (1) DART scan for 무상증자/주식분할/액면분할/주식병합/감자 (KR),
  (2) EDINET scan for 株式分割/株式無償割当/株式併合 (JP),
  (3) universal yfinance `.splits` ex-date scan (`_detect_yf_corp_action`,
  any market, 14-day lookback),
  (4) **FSC 권리일정 백업 (KR, `_detect_fsc_corp_action`, 2026-05-31)** —
  DART scan miss 시 금융위 권리일정(getRighExerReasSche_V2, KSD) 의
  rcdNm 이 증자/감자/분할/병합/교환 인 행 필터(정기 기준일·배당 제외),
  crno(fsc item_info)로 매핑. DART 키 부재/키워드 변형으로 놓친 케이스
  백업. All four emit the same "ban SMA/EMA/MACD/RSI/Bollinger" HARD
  GUARD body. US gets (3); KR gets (1)+(3)+(4); JP gets (2)+(3).
- **KRX-login-free 시세 백본 (FSC, `bot/fsc_client.py`, Phase 1 2026-05-31)** —
  pykrx 가 2025-12 KRX 유료화로 KRX_ID 의존 → creds 부재/장애 시 KR 시총·
  종가·거래량 dormant 였던 취약점 해소. `pykrx_client.get_kr_market_cap`
  이 None(creds 없음 OR 무데이터) 일 때 `fsc_client.latest_price`(금융위
  주식시세 getStockPriceInfo)로 자동 fallback — 동일 shape(market_cap=
  mrktTotAmt/close=clpr/volume=trqu/shares=lstgStCnt), `_source:"fsc"` 태그.
  FSC 는 T+1 지연이라 5거래일 horizon·시총 cross-check 무해. 무료·동일
  DATA_GO_KR_API_KEY·12h 디스크캐시. item_info 의 crno 는 향후 DART corp
  매핑 연결키. 시세/종목=공공누리 제한없음, 권리일정=2유형(출처표시+비상업,
  출처 KSD) — NOAH 비상업 OK.
- **FSC Phase 2 통합 (2026-05-31)** — `bot/fsc_client.py` 3개 신규 + 3지점
  통합 (전부 additive·try/except·12h 캐시·실패 시 블록 생략):
  (A) **증권상품시세 ETF/ETN** (GetSecuritiesProductInfoService 15094806,
  제한없음) `securities_product_quote` → 종가·NAV·**괴리율**·순자산·기초지수.
  build_instrument_context KR ETF/ETN 브랜치(B2)에 "공식 시세" 블록 주입
  (yfinance KR ETF 빈약 보완, KODEX200 괴리율 -0.06% 검증).
  (B+C) **금융투자협회 종합통계** (GetKofiaStatisticsInfoService 15094809,
  제한없음) `market_deposit`(투자자예탁금 invrDpsgAmt)·`margin_balance`
  (신용융자 crdTrFingWhl) → `market_liquidity_line` 한 줄(조 단위·WoW/MoM,
  LLM 에 raw 원 미노출=환각 방지). **시장 전체값→1 fetch 12h 캐시로 전 KR
  분석·Daily Byte 공유**(per-ticker 부담 0). 주입 2곳: Daily Byte 시장총평
  (build_data_summary) + KR equity build_instrument_context "KR 시장 유동성"
  블록(시장분석가가 retail 자금·레버리지 frame 으로 해석). 예탁금↑=대기매수,
  신용융자↑=레버리지 과열. 미통합 FSC API(배당/대차)는 Phase 4+.
- **FSC Phase 3 — 의무보호예수(lock-up) (2026-05-31)** — 단기 공급 overhang
  신호(우리 모델에 전무했던 gap). 금융위 주식발행정보 V3
  (GetStocIssuInfoService_V3/getLockUpRetuInfo_V3, basDt 필수+crno 필터).
  `fsc_client.lockup_releases(ticker)` → rsrnDt(반환일=해제일)·rsrnStckCnt
  (반환주식수)·afrsRsqtCnt(잔량)·사유. build_instrument_context KR equity
  브랜치에 "📌 의무보호예수 해제 예정" soft 배너(해제일 -7~+90일 윈도).
  corp-action HARD GUARD 와 별개 — 기술지표 무효화 X, 수급 압력만. additive·
  실패 시 생략. crno=item_info 연결(Phase 1). 유통주식수(같은 V3 주식발행현황
  op)는 후속.
- **FSC Phase 4 — 소액주주현황 + dilution 공시 (2026-05-31)** — 사용자
  "소액주주+CB/BW까지, 재벌 제외" 결정. 둘 다 crno 조회·KR equity context
  주입·additive·실패 시 생략.
  (소액주주) GetCGDiscInfoService/getCGSmamInfo → `minority_holders` —
  smamSthdRto(소액주주비율)·smamSthdCnt·whlSthdCnt·holdStckCnt. free
  float 근사 ("소액주주현황" 블록: 비율↑=유통물량 많음/변동성↑, 비율↓=
  최대주주 집중·품절 취약). 연/분기 공시라 정적.
  (dilution) GetDiscInfoService_V2 2 op → `dilution_events` — CB
  (getCbRighIssuDiscInfo_V2, cpbdCnvrStckCnt/cbCnvrPrc) + BW
  (getBwRighIssuDiscInfo_V2, prmrIssuStckCnt/bwrExertPrc). "📉 잠재 희석
  이벤트" 배너(기술지표 차단 X, 수급 경고만). ⚠️ **유상증자는 제외** —
  corp-action HARD GUARD 키워드(_KR_CORP_ACTION_KEYWORDS)에 '유상증자'
  이미 존재 → 중복 배너 방지(2026-05-31 review). CB/BW 는 corp-action
  키워드에 없는 별개 잠재희석이라 dilution_events 전담. 나머지 30 op(무상
  증자/감자/합병 등)은 corp-action·DART·뉴스 중복이라 미통합. probe:
  `--minor` / `--lockup`. ⚠️ 소액주주(getCGSmamInfo)는 `금융위원회_기업
  지배구조 공시정보` 활용신청 필요 — 미승인 시 null(graceful 생략).
- **소유구조 빈 결과 환각 차단** — KR branch (DART insider holdings empty
  → "임원지분 데이터 미수집" prose, no fabricated 공기업/정부 narrative),
  JP branch (EDINET 大量保有 + yfinance heldPercentInsiders both empty
  → "JP 소유구조 데이터 미수집" prose). US implicitly covered: yfinance
  heldPercentInsiders + heldPercentInstitutions are populated for almost
  all US large/mid-caps, so the no-data case is rare; no separate US
  directive needed.
- **RULE 12 (US INDUSTRY POLICY)** — fundamentals_analyst.py mirrors
  RULE 10 (KR) and RULE 11 (JP). 11 US industries with a single
  dominant policy / macro variable: Banks/FOMC, Oil/OPEC+, Biotech/FDA,
  Semis/CHIPS+對中 수출규제, Healthcare Plans/Medicare, Autos/IRA EV
  credit, Aerospace+Defense/DoD budget, REIT/Fed rate, Utilities/PUC,
  Telecom/5G capex+FCC, Tobacco-Alcohol/FDA-소비세, Travel-Lodging-
  Airlines/jet fuel+TSA.
- **US NAMING DIRECTIVE (soft)** — when yfinance longName differs from
  the ticker symbol meaningfully (SNDK/SanDisk, AVGO/Broadcom,
  GOOGL/Alphabet, BRK-B/Berkshire), the directive recommends
  '{Company} ({TICKER})' form on first mention. Soft (not MANDATORY)
  because most US tickers (AAPL, NVDA, TSLA) are recognizable bare.
- **Dashboard JP name display** — `bot/dashboard._ticker_display_name`
  (renamed from `_ticker_kr_name`, alias preserved) resolves KR via
  DART, JP via yfinance longName, US returns None. JP analyses in the
  card list now show "Toyota Motor Corporation / 7203.T" instead of
  bare "7203.T". Search filter's `data-name` attribute covers both KR
  and JP names automatically.
- **GBp (London pence) normalization** — `_instrument_info()` 단일
  지점에서 currency='GBp'/'GBX' 라벨 + heuristic fallback (.L suffix +
  px > 1000) 으로 pence→pounds 변환. cross-anchor check (Fix A/B/C/H)
  100x mismatch false-fire 차단. WEIR.L (Metals & Mining 2026-05-29 review)
  + BA.L (Space Launch 2026-05-29 review) surfaced. Commits `4254da0`,
  `1abf2bf`. Rule applies to all LSE 종목 universally.
- **EU dual-class (Wallenberg 패밀리 A/B + 독일 Vz/St)** — `_EU_DUAL_
  CLASS_TICKERS` set (Sweden 17쌍 + Denmark 4 + Norway 1 + Germany 9 Vz).
  Fix C (shares × price vs marketCap > 5%) auto-suppress for these
  tickers — yfinance 가 한 class shares 만 반환하지만 marketCap 은
  양 class 합산이라 구조적 mismatch. EPI-A.ST (Epiroc Class A) 2026-
  05-29 surfaced. Commit `4254da0`.
- **KR 우선주 false transitional (Samsung 005930 2026-05-31 review)** —
  보통주(005930)에 상장 우선주(005935)가 있으면 yfinance sharesOutstanding
  (보통주)×price vs marketCap(보통주+우선주 합산) 이 ~10% 괴리 → cross-
  anchor MC check 가 'corp action 의심/transitional' false fire → 전체
  리포트 기술지표 분석 보류 난장판. EU dual-class 와 동일 클래스 버그.
  `bot/market.has_kr_preferred_shares` 가 우선주 코드(끝자리 0→5/7/K)가
  pykrx 상장목록에 있으면 자동 감지 → skip_mc_check + info_lines(정보성,
  ⛔ HARD GUARD 미발화). 시총은 marketCap canonical, 기술지표 정상 진행.
  하드코딩 리스트 불필요(우선주 페어 자동 감지). 우선주 부재 종목은 진짜
  corp-action 정상 발화(보수적).
- **DART 임원지분 100% 환각 (Samsung 005930 2026-05-31 review)** — DART
  elestock 의 sp_stock_lmp_rate(특정증권 소유비율)가 가끔 100.0(본인
  보유분 비율=항상 100%)으로 와, 이를 회사 전체 지분율로 오인 → "이종민
  부사장 100% 지분" 같은 금융정보 파괴. dart_client 가 pct≥50% → None +
  pct_suspect 플래그, build_instrument_context 가 '회사 지분율 N/A (N주)'
  로 렌더 + "개인 보유분 비율 ≠ 회사 지분율" 가드. 시총 2,000조 회사 개인
  100% 보유 불가.
- **pykrx 5일 누적 수급 단위 혼동 (Samsung 005930 2026-05-31 review)** —
  LLM 이 5일 누적 +2조(기관)를 RULE 10 의 '당일 ±100억 noise' 기준에 잘못
  적용해 "2조 순매수 → 노이즈 수준" 모순 서술. format_flow_for_prompt 가
  ±1,000억 이상 누적은 Python 이 '강한 dominant 수급, 노이즈 아님' 가드
  라인 박음 (KIS 패턴 mirror) + '당일 아닌 5거래일 누적' 명시.
- **Nano-cap (<$50M USD) 경고 강화** — bot/screener.py 의 S 티어 유동성
  경고 directive 가 시총 segment 별 분리: Micro-cap ($50M-$300M) =
  기존 ⚠️ 메시지, Nano-cap (<$50M) = NANO-CAP LIQUIDITY WARNING (일일
  거래대금 <$1M, 호가 공백, 슬리피지 ±5%+, 기관 진입 사실상 불가).
  AQMS ($14M) 2026-05-29 Metals & Mining review surfaced. Commit
  `4254da0`.
- **RULE 11 半導體/化学 소재 카테고리** (JP) — fundamentals_analyst.py
  의 RULE 11 에 9 산업 (자동차/은행/부동산/제약/상사/반도체장비/통신/
  철강/전력) + 半導體 소재/化学 신설 (4063 신에쓰 / 3436 SUMCO / 6963
  ROHM / 4631 DIC / 7741 HOYA). 글로벌 wafer/포토레지스트/SiC/EUV 마스크
  substrate 점유율 dominant 종목. Dominant 변수: 美 對中 수출규제 BIS +
  AI capex sustainability + TSMC/Samsung wafer 발주 cycle + USD/JPY.
  4063.T 2026-05-29 review (USD/JPY 단일 변수만 단조 fire) surfaced.
  Commit `1721eeb`.

## Universal screener guards (Bottleneck Screener Pro 출력 검증)

Screener Pro Phase 4·5 출력은 NOAH /TICKER 와 별도 post-process pass
를 거친다. 2026-05-29 외부 리뷰 batch (EV / Quantum / Space Launch /
Metals & Mining) 가 surfaced 한 universal 결함을 prompt + Python 양면
에 fix:

- **FUTURE FABRICATION HARD GUARD** (prompt) — `bot/screener.py`. Pro
  가 시뮬레이션 시간 (2026) 과 학습 cutoff (2024-Q2) 사이 1-2년 갭을
  채우려 미래 실적/M&A/citation 가공하는 패턴 차단. 5 규칙:
  (a) 미래 실적 (매출/EPS/RPO/가이던스) fabricate 금지,
  (b) 미래 M&A/사업부 매각/인수 fabricate 금지,
  (c) sourced citation 날짜 ≤ 오늘 강제,
  (d) Catalyst+시기 구체 YYYY-MM-DD stamp 금지 (fuzzy window 만),
  (e) PAST event (IBM Condor / Switch 2) 의 FUTURE framing 차단.
  Quantum review 가 IONQ $64.7M Q1 2026 매출 + OXIG.L 2025-06 매각 +
  IBM 2027-2028 Condor 등 4건 fabrication surfaced. Commit `6f9d01a`.
- **Future-dated citation Python strip** — `_strip_future_dated_
  citations()` 가 'sourced: <pub>, YYYY-MM-DD' regex 매칭 후 date >
  today_kst 면 '⚠️ inferred — future-dated citation' 치환. egregious
  케이스 backstop (Pro 의 prompt 위반). Commit `6f9d01a`.
- **Transitional / corp action 의심 tag strip** — `_strip_
  transitional_tags()` 가 '(데이터 transitional)' / '(corp action 의심)'
  인라인 phrase strip. screener 는 공시 fetch 안 함 → 이 phrase 인용
  금지 (CLAUDE.md line 331-333). VOYG / 017960.KQ / BA.L (Space Launch
  2026-05-29) 위반 surfaced. Commit `1abf2bf`.
- **RULE 12-14 dominant variable enforcement (screener prompt)** —
  screener 도메인 종목 중 반도체 supply chain / EV / 방산 / 신재생 /
  제약 / 양자 / 금융 종목이 있으면 산업 dominant 정책/매크로 변수
  명시 의무. Quantum review 가 반도체 supply chain 8종 (FORM/CAMT/
  COHR/KEYS/WOLF/PLAB/LASR/Hamamatsu) 에 美 對中 수출규제 + CHIPS Act
  한 번도 cite 안 함 surfaced. Commit `6f9d01a`.
- **Sub-theme padding 자제** — 도메인 자체가 4 sub-theme 만 식별되면
  무리하게 5-6 째 만들지 말 것. Quantum PQC (Cisco/Cloudflare) catalyst
  '2030년대 초반 PQC 의무화' 가 6-24m thesis 윈도 밖 케이스. Commit
  `6f9d01a`.
- **MACD 글자 단위 copy 강제** (NOAH /ticker — `_compute_technical_
  snapshot`) — TECHNICAL SNAPSHOT 의 SINGLE SOURCE OF TRUTH 항목에
  글자 단위 copy 의무 추가. 4063.T review (시장 'Hist 7.476' vs 뉴스
  'Hist 7.986' 0.5 mismatch) surfaced. paraphrase / 반올림 금지.
  모든 분석가 같은 문자열 copy 의무. Commit `1721eeb`.
- **Calendar validator** (`_strip_invalid_dates`) — datetime.date(y,m,d)
  validate. 2026-02-29 (non-leap Feb 29) / 2025-04-31 / 2026-13-01
  같은 invalid 날짜 fabrication 자동 '⚠️ inferred — invalid date' 치환.
  Semiconductors review 2026-05-29 디아이 003160.KS '2026-02-29 공급
  계약' surfaced. Commit `7380b05`.
- **Single-ticker-per-row** (prompt) — Master Table 한 행 = 정확히 한
  ticker (또는 `(inferred)` + 단일 회사 OR 'no clean public name').
  '글로벌 파운드리 (TSMC, Tower Semi)' 같은 multi-ticker mixed 라벨
  금지. Commit `7380b05`.
- **KR suffix normalization** (`bot/market.normalize_kr_ticker_suffix`,
  2026-06-04 LIVE) — pykrx KOSPI/KOSDAQ ticker list (7d 디스크 캐시) 로
  잘못된 .KS↔.KQ suffix 자동 정정. **메인 분석 경로에 wire** — `analyzer.
  analyze()` 진입 즉시 교정해 모든 다운스트림(build_instrument_context /
  뉴스 / yfinance / KIS 시장구분 J·Q / 수급)이 올바른 장부 조회. 티로보틱스
  117730.KS → .KQ (2026-06-04 외부 review surfaced: KOSDAQ 종목을 .KS 로
  조회 → 시세·시총 불일치 + 뉴스 0건 + freeze 오발) + GST 083450.KS → .KQ
  (Hardware 2026-05-29). 순수 코어 `_correct_kr_suffix`(코드 집합 기반,
  단위테스트) + `_kr_market_code_sets`(pykrx + 캐시, creds/pykrx 부재 시
  빈 집합 → graceful no-op). screener 의 옛 "Commit pending" 의도를 main
  path 에서 완수. ⚠️ pykrx 가 KRX_ID/KRX_PW 필요 — 부재 시 정규화 skip
  (원본 유지), 잘못된 suffix 가 들어와도 크래시는 없음.
- **Local currency symbol** (`_fix_currency_symbols`) — ticker suffix
  → 통화 기호 state machine. TPRO.MI '$34.00' → '€34.00', 3231.TW
  '$161.00' → 'NT$161.00', SUBC.OL '$305.00' → 'kr305.00', MCE.AX
  '$0.39' → 'A$0.39', ITC.NS '$286.90' → '₹286.90' 자동 fix (Tobacco
  2026-05-31 surfaced — 인도 NS/BO 매핑 누락이었음). 정규식 `\$(\d[\d,]*\.\d{2})(?![a-zA-Z\d])`
  (괄호 선택 + 소수 2자리 의무 + 뒤 영문 없음 → '$1B'/'$8.4B' 시장사이징
  보존, 괄호 없는 prose '현재가 $305.00' 도 매칭 — Oil/Gas 2026-05-29
  surfaced 누수 해소). prompt 단에서도 의무화. Hardware + Oil/Gas review
  2026-05-29 surfaced.
- **DATA INTEGRITY ABSOLUTE RULE** (prompt) — 외부 API(yfinance/Finviz/
  KRX/DART/EDINET/MOPS/AKShare)가 반환한 ticker · company name · 시총 ·
  등락률 · 통화는 절대적 사실. "yfinance 상 'X' 로 표기되나 해당 코드는
  'Y'이므로 데이터 해석 주의" 같은 자의적 수정·경고문 절대 금지. Oil/Gas
  2026-05-29 review 100130.KQ 동국S&C 케이스 — LLM 사전지식(cutoff 2024-
  Q2)이 stale, KRX 공식이 맞았음. 원칙: API 가 맞다 · 사전지식이 stale
  하다. 정말 회사 정체성이 도메인과 어긋나면 OMIT (경고 부착 금지).
- **STALE QUARTERLY DATA** (prompt) — TODAY 기준 6mo+ 과거 quarterly
  데이터를 '최근' 부사와 함께 cite 금지. Vertiv '2025 Q3 (3 분기
  전) 수주 +60% 최근 보고' 위반 (Hardware review 2026-05-29) surfaced.
  Newer Q web verify 또는 'past data' 명시 의무. Commit pending.
- **현재가 출력 의무 + 로컬 통화 기호** (Phase 4·5 prompt) — 통화
  정규화 가드 추가 후 LLM 이 'safe-fallback' 으로 가격을 아예 적지
  않는 회피 기동 발생 (NPL/RegTech 2026-05-30 PRAA/CSGP/TEMN.SW/
  NCNO/BX 케이스). directive 추가: '가격 반영도'/'Valuation' 섹션
  서술 시 instrument context 의 canonical 현재가를 시장별 통화 기호
  ($/₩/¥/€/A$/kr/NT$/HK$) 와 함께 명시 의무. 백엔드 _fix_currency_
  symbols 가 후처리하므로 누락만 피하면 됨 — 회피 절대 금지.
- **회피성 문구 금지 — N/A·N/M 명시** (Phase 4·5 prompt) — Tobacco
  2026-05-31 surfaced (6969.HK·ISPR·PRGO 등 6종목이 '데이터 깊이 부족'
  회피문 사용, 멀티플 누락). directive: 멀티플 부재 시 'N/A' 또는 적자면
  'N/M (적자)' 명시, PER 부재 시 PSR/PBR 등 가용 지표로 대체 연산. 누락
  자체를 회피하지 말고 정확히 무엇이 N/A 인지 명시 → reader 가 '없음' vs
  '모름' 구분.
- **ADR 라벨링 정확성** (Phase 4·5 prompt) — Tobacco 2026-05-31 surfaced
  (PM 美 본사 법인 S&P500 구성을 'NYSE 상장 ADR' 로 오인). directive:
  미국 본사 법인 (SEC 1차 등록) → 'NYSE/NASDAQ 상장' (ADR 금지), 외국
  본사 법인 미국 상장 (BTI 영국·NVO 덴마크·TSM 대만·BABA 케이맨) →
  'NYSE/NASDAQ 상장 ADR' OK, non-US (.KS·.T·.HK·.L·.AS) → 해당 거래소
  명시. ticker 1차 상장 SEC 등록 유형 기준 (해외 사업 영위 여부 무관).
- **티어 비대칭 — 빈 티어 사유 명시** (Phase 4·5 prompt) — 한 layer
  의 L/M/S 중 누락이 있으면 빈칸 아닌 1줄 사유 명시 의무 ('S-tier
  부재 사유: 글로벌 oligopoly 구조 pure-play micro-cap 부재' 등).
  강제 채우기 lock 은 적용 X (가짜 종목 회피 정책 — defense·우라늄
  처럼 industry-wide 대형주 도메인은 S-tier 가 구조적으로 없음).
  reader 가 '찾기 귀찮음 vs 구조적 부재' 구분 가능. NPL/RegTech
  2026-05-30 surfaced.

The rule of thumb: when adding any structural guard going forward,
default to **universal** (no market gate) unless the guard depends on
a market-specific data source. Even then, prefer a universal helper
with market-aware branches over per-market parallel functions.

## KR quality enhancement roadmap (Step 2, 2026-05-19)

Step 1 (infra) shipped: F1-MVP Gemini caching + F2 Option 4 verify +
F3-light parallel prefetch. KR quality 강화 작업은 다음 순서로 진행
— API 키 필요한 항목은 final batch (위 TODO API-blocked section)
로 분리:

### ✅ Step 2A — 전체 완료 (2026-05-21 이전 세션):
 1. ✅ **B1** 5-day horizon enforcement — commit `3294cfd`
 2. ✅ **A2** KRX 시장경보 + 거래정지 detect (`bot/krx_alert_client.py`) — commit `c08c612`
 3. ✅ **B4** 시장경보 HARD GUARD inject in build_instrument_context — commit `c08c612`
 4. ✅ **D1** yfinance KR fallback (pykrx 시총·종가 + financialCurrency HARD GUARD + DART Rule G override) — commits `bfe9237`, `f72847c`
 5. ✅ **D2** USD/KRW 영향 자동 계산 (수출주 sensitivity) — commit `e0bede7`
 6. ✅ **A3** 한경 컨센서스 scrape (`bot/hk_consensus_client.py`) — commit `6d1714d`
 7. ✅ **B2** KR ETF analyzer 특화 (KODEX/TIGER metadata) — commit `c7e3f43`

### ✅ Step 2B — 완료 (2026-05-22):
 8. ✅ **A1** KIS Open API 7종 (`bot/kis_client.py`) — 현재가·외인flow·기관주체별·한도소진율·신용·프로그램·공매도
 9. ✅ **B3** RULE 10 KIS 수급 dominant variable 4종 추가 (외인±100억/연기금/한도95%/신용4%/공매도15%)

### ✅ Step 2C — 완료 (2026-05-29, commit `5946213`):
 10. ✅ RULE 10 KIS 수급 dominant variable 4종 추가:
    - 외인 한도소진율 ≥95% → ceiling impact (buy flow 무효)
    - 개인 5일 +100억 + 외인/기관 5일 -100억 → Retail 떠받침 (KR classic 약세)
    - 투신 5일 -50억 → 펀드 환매 leading indicator
    - 프로그램 비차익 ±200억 → 알고리즘 systematic flow dominant
 11. ✅ `format_kis_block` ⚠️ 자동 발화 (Python contrast 계산, LLM 누락 차단)
 RULE 10 KR 변수 총 8개 (Step 2B 4 + Step 2C 4). ₩0 비용 — 기존 fetch 활용.

Trigger to start Step 2B: KIS_APP_KEY + KIS_APP_SECRET 가 .env 에
로드된 후. 발급되기 전 까지 Step 2A 모두 완료 가능 — 병렬 가능
(user 가 KIS 등록 진행하는 동안 bot 은 Step 2A 코드 작업).

Rule applies to all analyses going forward — KR-specific 작업이지만
infra (D1 fallback / D2 환율 계산) 는 다른 시장 (JP/TW/CN 수출주)
에도 동일 패턴 적용 검토 가능. Universal-by-default 가 KR 우선
shipping 후 cross-market parity audit 으로 확장.


## 2026-05-29 모델 audit (cost / quality / robustness) — 3-tier 적용 중

전체 파이프라인 audit (3 병렬 agent + 직접 정독). 위험성 평가 포함, 3축
(문제점 / 개선 / 비용) 으로 분류. 1차 (위험 0, 고가치) → 2차 (견고성) →
3차 (정확성 hygiene) 순서 적용.

### ✅ 1차 — 완료 (위험 0, deterministic):
- **C1 [Critical]** `_extract_rating` (bot/analyzer.py) 가 고정 키워드
  우선순위 스캔 → PM thesis 에 'overweight/underweight' 단어 (특히
  override note 의 pre-correction rating) 있으면 카드에 반대 등급 표시
  + 메모리(`parse_rating`)와 split-brain. Fix: canonical `rating.
  parse_rating` (라벨 우선) 로 라우팅, None-on-absent 보존.
- **BUG1 [High cost]** Gemini 캐시 이중청구 — RM/Trader/PM 가
  `cached_content` bind **+** 같은 instrument_context inline 주입
  (research_manager:76 / trader:142 / portfolio_manager:499). context
  2회 전송 → 캐시 없을 때보다 비쌈. Fix: `cache_active` flag, 캐시
  bind 성공 시 inline context "" 로 (캐시 prefix 로 전달). ~5-12% 절감.
- **F1 [High latency]** `build_instrument_context` 분석당 8회 (캐시
  seed + 분석가 4 + 결정 3) + 분석가 tool-round 재진입마다 재실행, 매번
  ~20-task prefetch fan-out. Fix: `(ticker, analyst_id, KST-date)`
  memoize (`_INSTRUMENT_CONTEXT_CACHE`, 256 cap) + `clear_instrument_
  caches()` 를 trading_graph._run_graph 시작 시 호출 (run 간 fresh +
  F7 intraday staleness 동시 해결: `_INSTRUMENT_INFO_CACHE` /
  `_PEER_MULTIPLES_CACHE` 도 run 시작 시 clear). screener 는 clear
  안 함 (24h 캐시 철학 + Phase-3 intra-run reuse 이득).
- **BUG3 [observability]** `usage_tracker` 가 `cached_content_token_
  count` 미추적 → 캐시 효과 검증 불가. Fix: `_extract_token_usage`
  4-tuple (cached 추가), `estimate_cost_usd(... cached_tokens=0)` 가
  cached 75% 할인 (Gemini 캐시 input ~25% 청구), log 에 non-zero 시
  `cached_tokens` emit. BUG1 fix 검증 가능케 함.

### ✅ 2차 — 완료 (견고성, 위험 낮음):
- **M3** structured-output 실패 fallback 의 원시 `.content` (멀티파트 list
  → downstream parse_rating AttributeError) → `structured.py:72` +
  `portfolio_manager.py:611` 모두 `_content_to_str` 경유. (free-text 의
  override-discipline 은 analyzer Fix F/G 가 backstop — 의도적 유지.)
- **M4** 토론/리스크 5노드 (bull/bear/aggressive/neutral/conservative) bare
  `llm.invoke` → 503 하나가 전체 graph crash (분석가 4 리포트 폐기). →
  `safe_invoke_text(llm, prompt, label)` 헬퍼 (agent_utils) 로 통일:
  try/except → 한국어 placeholder degrade + `_content_to_str` 정규화.
  advisory 노드라 1턴 실패해도 PM 이 분석가 리포트로 합성 가능.
- **F3** DART `get_recent_disclosures` / `get_insider_holdings` 캐시 0 →
  KR 분석당 ~16-21 중복 HTTP (429 위험). → `_disk_cache_daily` 데코레이터
  (`(stock_code, args, today)` key, 12h, **truthy-only** 캐시 — transient
  실패 미pin). `next_earnings_window` 는 순수 날짜 계산 (네트워크 0) 라
  캐시 불요 — agent 가 over-flag, 직접 확인 정정.
- **F5** AKShare inline 호출 (`_instrument_info` CN_A overlay +
  `_fetch_peer_multiples` fallback) timeout 0 → `_call_with_timeout(fn,
  15s, label)` 헬퍼로 bound (throwaway thread + cancel_futures). "stuck
  >15min" 클래스를 /ticker 경로에서도 차단.
- **F6** options chain (`get_options_signals`) 캐시·timeout 0 →
  `(ticker, today)` 12h 디스크 캐시 wrapper (`_compute_options_signals`
  분리), non-None 만 캐시. IV/PCR intraday drift 는 5일 horizon 허용.

### ✅ 3차 — 완료 (정확성 hygiene):
- **m7** `_extract_stance` bare-keyword fallback 이 ASCII 'buy/sell/hold'
  를 word-boundary 없이 rfind → household / buyback / seller / threshold
  / stronghold substring 오매칭. `_match_positions` 헬퍼: ASCII 키워드는
  `\bkw\b` regex, 한국어는 plain rfind (false-friend 는 이미 ○○ mask).
  smoke: household/buyback/seller → "" , 'strong buy'/'hold' → 정상.
- **m8** auto-resolve readiness gate in-graph(trading_graph) +7 vs
  background(auto_resolve) +3 불일치 → 같은 entry 가 다른 actual_days 로
  해소 가능. in-graph 를 +3 으로 통일 (auto_resolve 의 JPM rationale 따름).
- **m9** sector ETF <2 closes 시 entry 영구 skip → 양쪽 _fetch_returns
  copy 에 SPY fallback (benchmark thin + != SPY 시 SPY 재조회). raw return
  은 unitless ratio 라 alpha 산술 정상 (broad-market 벤치, sector 관련성만
  ↓). 무한 block 보다 우월.

### ✅ audit 3-tier 전체 완료 (commits 5e45caf / de900a1 / e8cbc91).

### 🔬 M2 — 측정 인프라 완료, 데이터 대기 (위험 중간이라 측정-우선):
M2 (PM override 이중 레이어 충돌) 는 버그가 아니라 **정책 결정** — 분석가
만장일치 Buy + Trader Hold 시 최종이 뭐여야 하는가. 추측 통합 = quality
회귀 위험 (Trader 신중함 상실 / free-text 백스톱 상실 / Hold-rate 급변).
그래서 데이터로 결정하는 측정 인프라부터 구축 (Phase 0+1, 위험 0):
- **충돌 구조**: in-graph `_enforce_pm_override_discipline` 는 분석가 다수로
  PM 정렬 (Buy/Sell) ↔ analyzer Fix G 는 Trader=Hold 시 Hold 강제. 둘 다
  발화 시 in-graph 정렬을 Fix G 가 되돌림 (sentinel `[PM override discipline
  자동 보정]` + Fix 발화 = 충돌 signature).
- **Phase 0** (analyzer `_log_pm_override_conflict`): 충돌 케이스를
  `~/.tradingagents/pm_override_audit.jsonl` 에 기록. **동작 무변경** —
  override 는 현재대로 적용, 기록만.
- **Phase 1** (`bot/pm_override_audit.py`): state log (full_states_log_*)
  replay → 충돌 set → 메모리 resolved 5d return join → policyA(분석가
  우선, sentinel 시 Fix G skip) vs legacy(현행) 의 mean P&L / hit-rate /
  Hold-rate 비교. read-only. VM 에서 `.venv/bin/python -m bot.pm_override_
  audit` 실행.
- **결정 gate** (CLAUDE.md): policyA 채택은 (a) mean P&L ↑ (b) hit-rate ↑
  (c) |Hold-rate Δ| ≤ 5pp **3개 모두 충족 시에만**. 미충족 또는 충돌 희소
  시 현행 유지 (over-engineering 방지).
- **다음**: VM 에서 backtest 실행 → 결과 보고 → 정책 확정 → (채택 시)
  feature flag 뒤 Phase 2 shadow + Phase 3 gated rollout.

### ✅ M2 — 종결: 통합 불필요 (2026-05-29 backtest 데이터 결정)
VM backtest 결과 (실데이터 107 evaluated runs):
```
M2 conflicts : 0 (0.0% of runs)
Hold-rate    : legacy 53.3% = policyA 53.3% (Δ +0.0pp)
```
**107 분석 중 M2 충돌 0건** — in-graph 가 PM 을 분석가 다수로 정렬한 뒤
analyzer Fix F/G 가 Hold 로 되돌린 케이스가 실데이터에 존재하지 않음.
이유: in-graph discipline 발화 자체가 드물고, 발화해 Buy/Sell 정렬 시
Trader 도 대개 동의 (같은 research plan 참조) → Fix G 미발화. **결정:
M2 통합 구현 안 함** — 이론적 충돌이 실측 비존재, 추측 통합은 복잡도 +
회귀 위험만 추가. 측정-우선 원칙이 정확히 검증됨 (blind 통합 회피).
- Phase 0 instrumentation (`_log_pm_override_conflict`) + Phase 1
  backtest (`bot/pm_override_audit.py`) 는 **forward tripwire 로 유지** —
  PM 프롬프트 / discipline 로직 변경 후 M2 충돌이 새로 생기면 jsonl 에
  자동 포착, 분기 재실행으로 재확인. 비용 0 (충돌 시에만 write).
- baseline 데이터포인트: Hold-rate 53.3% (향후 PM 분포 회귀 감지 기준).

### ✅ SV audit — 완료 (2026-05-29, 3-agent + 직접 정독, 3-tier 적용)
SV (`standardview/`) 는 **Gemini 2.5 Flash** (call_claude_cli 는 misnomer,
2026-05-19 패치). LLM 비용 작음 → 핵심은 correctness/reliability. 1~3차
적용 완료 (commits 아래). screener 별도 audit 불필요 (/ticker 인프라 상속).

**1차 — correctness/reliability (위험 0):**
- C-A: news-brief stub/mock 6h 캐시 → outage 시 빈 placeholder serve (3
  agent 모두 지목, 2026-05-21 midnight 버그 root cause). degraded 시
  `_mnb_cache_set` skip.
- C-B: latest.html/md 비원자적 write → half-write read. `_atomic_write`
  (temp+os.replace) 4 지점.
- C-C: busy-marker 를 watchdog 만 set → 스케줄 run 에 sv-update/watchdog
  blind (double-kick + 중간 redeploy). daily_generator.main() 가 marker
  touch+finally unlink (main 본체 → _main_impl 분리).
- timeout 무시: call_claude_cli(timeout=N) 이 genai 에 미전달 → worker
  thread .result(timeout) 로 enforce.
- B5: _log_sv_usage endpoint 라벨 (call_claude_cli endpoint 파라미터 +
  daily 고볼륨 4 호출처).

**2차 — 견고성 (위험 낮음):**
- C-D: pusher freshness gate (latest.html >6h stale 시 push skip).
- M1: `&amp;amp;` regex 가 hex `&#x;` + named entity 미커버 → `(#x[0-9A-Fa-f]+
  |#\d+|[A-Za-z][A-Za-z0-9]{1,31})` 확장 (2 지점).
- M2: chunker hard-cut 이 태그 중간 split → tag-close '>' fallback +
  fallback POST 실패 시 raise 대신 continue (batch tail 보존).
- date cache-key: news-brief cache_key 에 `kst_date` → flush 의존 제거.

**3차 — latency/cost (위험 낮음):**
- 매크로 지표 fetch 병렬화 (15×8s 순차 → ThreadPool 8).
- Naver KO 뉴스 병렬화 (5×10s 순차 → ThreadPool, map 순서 보존 dedup).
- `_pool` 6→12 (daily run 중 interactive starve 방지).
- news-brief force_refresh True→False (date-key + degraded-skip + 6h TTL
  로 안전, watchdog re-kick double-spend 회피; macro 는 intraday FX
  freshness 위해 True 유지).

**미적용 (의도)**: 산업 8→1 batch (cost 최대지만 JSON 1개 실패 시 8개
손실 = M2-analog 품질 tradeoff, Flash 라 절감<위험) · cosmetic m1-m4
(label regex 오타/중복 정의/HTTP 200/weekly silent). NewsAPI 100/day cap
+ UTC/KST 불일치는 별도 검토 (정책/키 영역).

### ⏸ 신중 (위험 중간, A/B 검증 권장):
- M2 PM override 이중 레이어 (in-graph 분석가 다수 보정 ↔ analyzer
  Fix-G Trader 불일치 Hold 강제) 상반 정책 → 단일 지점 통합 필요.

### ✅ 이미 최적화됨 (건드리지 말 것):
분석가 thinking_budget=0, per-analyst context slicing (~25-30%↓),
Bear-skip + PM light-LLM 만장일치 단축, output cap (deep/decision 16384
/ quick 2000), signal_processing LLM 호출 0 (deterministic parse_rating),
screener 2-Pro + 병렬 fetch + 24h 캐시, 분석가 캐시 bind 제거 (model-
mismatch no-op 였음), 병렬 prefetch + 디스크 캐시 TTL 일관.

## 🚨 2026-08-09 모델 audit 후속 — Gemini 2.5 전면 퇴역 대응 (데드라인 있음)

사용자 요청("우리 모델에 최적화 꼼꼼히 검토") — WebSearch 외부조사(ai.google.dev/
Vertex 공식 가격표는 샌드박스 차단이라 3자 소스 교차확인) + 코드베이스 gemini-2.5-*
전 호출처 전수조사(에이전트, bot/ + trade/ + TradingAgents/).

### ⚠️ 데드라인 정정 (2026-09-22, 사용자가 붙인 **Google Cloud 공식 공지**)

아래 "2026-10-16 전면 종료"는 **3자 소스 추정이었고 공식 일정과 다르다**.
이 절 자체가 "착수 전 반드시 공식 가격표/일정으로 재검증" 이라고 적어 뒀고
(#12·#165), 그 재검증이 2026-09-22 에 이뤄졌다. **현행 일정은 이것이다:**

| 단계 | 날짜 | 무슨 일이 일어나나 |
|---|---|---|
| Phase 1 공개 지원 중단 | **2026-10-20** | **활성 프로젝트는 그대로 동작**(현행 가격·SLA 유지). 신규/비활성 프로젝트만 차단 — '비활성' = 2026-07-22~10-20 에 그 모델로 API 호출 0건 |
| Phase 2 종료 ① | **2027-01-28** | gemini-2.5-**flash-lite** 종료 |
| Phase 2 종료 ② | **2027-03-31** | gemini-2.5-**flash**/**pro** 종료 (데이터 레지던시 지역 중 **대한민국·브라질·프랑스 제외**) |
| Phase 2 종료 ③ | **2027-08-06** | 위 3개 지역의 flash/pro 종료 |

공지가 명시한 **영향받는 프로젝트**: `gen-lang-client-0325676393`(flash-lite·
flash·pro) · `gen-lang-client-0957886559`(flash). 앞엣것이 이 레포가 Vertex
전환 때 쓴 바로 그 프로젝트다(§Gemini 백엔드 — region `us-central1`).

**우리에게 실제로 걸리는 것**: 세 티어 전부를 매일 부르므로(분석 파이프라인·
스크리너·Daily Byte류·번역) 그 프로젝트는 '활성'으로 남을 가능성이 높고,
그러면 **2026-10-20 에는 아무 일도 일어나지 않는다**. 진짜 마감은
**2027-01-28(flash-lite) → 2027-03-31(flash·pro)** 이다. ⚠️ 단 '활성' 판정은
GCP 쪽 집계라 **우리가 잰 것이 아니다** — 콘솔에서 두 프로젝트의 모델별
호출 이력(2026-07-22~)을 확인해야 확정된다. 그리고 `gen-lang-client-
0957886559` 는 이 레포 어디에도 없다 — 사용자의 다른 프로젝트로 보이나
재지 않았다.

⚠️ 공지가 요구한 조치 중 **thought signature 회전**은 이 레포에 구현이
없다(`thought_signature`/`thoughtSignature` grep 0건). Gemini 3.x 로 옮길 때
분석 파이프라인이 langgraph `ToolNode` 로 **다중턴 함수호출**을 하므로 그
경로가 서명 왕복을 요구할 수 있다 — langchain 이 투명하게 처리하는지는
**재고 나서** 말할 것(#12·#79).

⚠️ 공지의 권장 이전 대상은 아래 표(3자 소스)와 다르다: flash-lite →
**3.1 Flash Lite / Gemma 4**, flash → **3.8/3.7/3.5 Flash · 3.5/3.1 Flash
Lite**, pro → **3.8/3.7/3.5 Flash**(권장 목록에 3.x **Pro** 가 없다).
가격은 이 세션에서도 재지 못했다(샌드박스 차단) — 착수 전 공식 표 확인.

### 데드라인 — 3자 소스 추정 (2026-08-09, **위 공식 공지로 대체됨**)
- ~~**gemini-2.5-pro / -flash / -flash-lite 전부 2026-10-16 서비스 종료 확정**~~
  (원래 6/17 예정이었다가 사용자 반발로 연기된 이력까지 GitHub changelog·
  benchr.org 등 복수 소스로 확인). 오늘(8/9) 기준 **68일 남음**.
- NOAH 는 이 3개 모델ID 에 전면 하드코딩 의존 — TradingAgents/ 분석 파이프라인
  (4분석가+5토론+3결정노드), bot/screener.py, 전 Daily Byte류(us_market_daily/
  daily_kr_flow/realestate_brief/cheongyak_brief), bot/chart_translate.py,
  bot/translate.py, bot/governance.py, bot/portfolio_auto_resolve.py,
  trade/llm_insights.py, trade/kg_candidates.py 전부 해당.

### 코드베이스 전수조사 — 티어별 분석 1회당 노드수 × 캐싱 여부
- **pro**: 결정 3노드(RM/Trader/PM, TradingAgents/…managers/) — 유일하게
  컨텍스트 캐싱 적용(`bot/gemini_cache_manager.py`, AI Studio 전용 — Vertex
  는 캐시 API 구조가 달라 명시적 early-return 으로 미지원). + 스크리너/전
  Daily Byte류/trade·llm_insights(전부 grounding, 캐싱 없음, 온디맨드/스케줄).
- **flash**: 4명 분석가(시장/감정/뉴스/펀더멘털, 분석 1회당 실호출 4건) +
  대시보드 번역·이름해석(chart_translate.py/translate.py/portfolio_auto_
  resolve.py) — 이쪽은 영구 파일캐시로 호출이 사실상 0 에 수렴, 실비용은
  분석가 4콜이 지배적.
- **flash-lite**: Bull/Bear 토론 2 + Risk 3인 토론 3 = 분석 1회당 5노드,
  **캐싱 전혀 없음**(원래 최저가 티어라 캐싱 불필요했던 설계) + 종목당
  일일 1회 기술분석 토론(technical_analysis.py, 파일캐시 있음).
- `GOOGLE_GENAI_USE_VERTEXAI` 토글은 실제 런타임 반영(문서용 아님) — 3곳
  독립구현(`bot/genai_factory.py`/`TradingAgents/…google_client.py`/
  `trade/llm_insights.py`). 같은 모델ID 면 AI Studio/Vertex 가격 동일(공식
  기준) — Vertex 는 컨텍스트캐시 미지원이라 전환해도 비용 우회책 안 됨.

### 신모델 가격 (3자 소스 교차확인 — 프리뷰/정식가 혼재로 소스간 편차 있음,
전환 전 공식 페이지(ai.google.dev/pricing) 재확인 필수 — 이 세션에선
샌드박스 차단으로 직접 검증 불가):

| 티어 | 현재(2.5) $입력/$출력(1M) | 최신 대체 후보 | 방향 |
|---|---|---|---|
| pro → Gemini 3.1 Pro(2026-02-19) | $1.25/$10.00 | 소스별 $1.00~2.00/$6~12 | 평평~개선 가능성 |
| flash → Gemini 3.6 Flash(2026-07-21, 3.5 대비 output 17%↓) | $0.30/$2.50 | ~$1.50/$7.50 | 약 5x/3x 상승 |
| flash-lite → Gemini 3.5 Flash-Lite(2026-07-21) | $0.10/$0.40 | ~$0.30/$2.50 | 약 3x/6x 상승 |

**핵심 시사점**: 비용 부담이 제일 큰 pro 티어(결정 3노드)는 전환 영향이
적은데, 정작 **분석 1회당 노드수가 제일 많은 flash-lite 토론 5노드(캐싱
0)**가 청구서에 가장 크게 찍힐 지점.

### 다음 세션 착수 시
1. **마감은 2027-01-28(flash-lite) → 2027-03-31(flash·pro)** — 위 정정 참조
   (옛 "10/16" 은 3자 소스 추정이었다). 2026-10-20 은 활성 프로젝트엔 무영향
   이므로 그날을 기준으로 급하게 옮길 이유가 없다. 다만 **활성 판정을 콘솔에서
   먼저 확인**할 것(2026-07-22~10-20 모델별 호출 이력) — 비활성으로 잡히면
   그 모델은 10/20 부터 **새로 못 쓴다**. 사전 테스트(구조화출력/thinking_budget
   신모델 호환성 + **thought signature 왕복 필요 여부 실측**, 회귀 6,200+ 전체).
2. flash-lite 토론 5노드에 컨텍스트 캐싱 확장 검토 — 가격 상승폭이 제일
   큰 지점을 구조적으로 상쇄 가능(현재 결정 3노드만 캐싱 적용된 인프라
   `bot/gemini_cache_manager.py` 재사용/확장).
3. Vertex 전환은 비용 우회책 아님(가격 동일 + 캐싱 손실) — 검토 불필요.
4. 착수 전 반드시 공식 가격표로 위 표 재검증(VM 은 네트워크 열려있어
   가능 — 이 세션은 3자 소스 교차확인까지만).

## TODO

- **부동산 Byte — 광주 대표구 ✅ 완료 (2026-08-08)**. 대전 유성구(30200)·
  세종시(36110)·광주 남구(12270) 전부 `bot/realestate_client.py` `_REGIONS`
  등록 완료. 광주는 2026-04-28/7-1 광주광역시+전라남도가
  "전남광주통합특별시"(전국 최초 광역통합)로 출범하며 舊 시도코드(29xxx)가
  전부 무효화(실측: 29155 및 인접 29150~29159 전부 0건) — 새 시도코드를
  이 세션 검색으로 못 찾아 최초 보류했으나, 사용자가 code.go.kr 원문에서
  확인해 제공(시도코드 12 신설, 기초단체가 전남 5개시 → 광주 5개구
  [동구12210·서구12240·남구12270·북구12300·광산구12330] → 전남 17개군
  순서로 재배정)한 코드를 VM 라이브 재조회로 검증(방림동·백운동·봉선동 등
  남구 관할동 일치, 5개구 전부 정상 응답) 후 확정. 남은 항목 없음.

- **리서치 액션 다국가 (JP/TW/CN/HK) — 보류 (사용자 2026-06-13 '리서치는
  우선 나중에 To do')**. 홈(market.html) '최근 리서치 액션' 은 현재 한국
  (Naver Finance 기업/산업/전략) + 미국(yfinance upgrades_downgrades)만.
  일본/대만/중국/홍콩 확장은 보류 — **소스 빈약**이 근본 제약: yfinance
  international analyst coverage 가 얇고(대형주만 산발적), Naver 같은
  통합 브로커 리포트 피드의 시장별 등가물이 불명확(JP=みんかぶ/Kabutan
  레이팅은 종목별·집계 피드 아님, TW=鉅亨網/MoneyDJ, CN=동방재부, HK=
  AAStocks — 무료·구조화·전시장 목록형 피드 후보를 먼저 검증해야 함).
  착수 시: 시장별 무료 피드 1개씩 검증(목록형·날짜·브로커·목표가 구조화
  여부) → 되는 것만 탭 추가(실적빌드처럼 graceful). 실적빌드(#330)와 달리
  yfinance .calendar 같은 단일 범용 소스가 없어 시장별 클라이언트 필요.

## 52주 신고가/신저가 정확도 점검 (2026-08-01 사용자 '제대로 잡아내고 있는지')

전 시장(US/JP/CN/HK/TW)이 `finviz_client._compute_highlow_from` 한 곳을 공유한다.
판정 기준 = **당일 intraday 고가/저가가 오늘 제외 251일 극값을 갱신**(장중 한 번
찍으면 종가 무관 — 시장 통용). 점검에서 나온 결함 5건 수정:

1. **JP/HK 유니버스가 조용히 축소돼 있었음(MAJOR·화면 증상의 주원인)** — 원래
   공식 상장목록 전종목(JPX 3,733 / HKEX ~2,600)이었는데 `fe766e3`(2026-07-29
   "Stabilize regression suite", Claude 아님)가 `HIGHLOW_USE_FULL_UNIVERSE` opt-in
   으로 바꿔 **기본값이 peer 102/51종목**이 됐다. "일본 신고가 1종목"의 정체.
   → 기본 ON 복원, 환경변수는 opt-out 으로만. fetch 실패 시 peer 폴백은 유지.
   이를 지키던 테스트(`test_full_market_session_aware_wired`)가 **문자열만 확인**해
   회귀를 못 잡았음 → 동작 기반 테스트 추가.
2. **정지·상장폐지 종목이 매일 신고저로 샘(MAJOR)** — `_proc` 에 **마지막 봉 날짜
   검사가 아예 없었다**. 1년 프레임이 몇 달 전에서 끝나는 종목의 그날 극값이 매일
   '오늘의 신고저'로 보고됐다. 이름 기반 `prune_non_stock` 은 CJK 종목명에 무발화라
   HK/JP/TW 를 못 걸렀다. → **최근 2세션 신선도 가드**(기준은 전 배치 공용 —
   배치별로 잡으면 정지 종목만 든 재시도 배치가 자기 기준을 만들어 뚫림).
3. **휴면 종목이 '비거래 제외' 가드를 통과(MAJOR)** — Volume 을 따로 `dropna` 해
   당일 거래량이 NaN 이면 **과거** 거래량을 집어왔다. 정작 그걸 막으려던
   `if not vol` 가드가 무력화됐고, 거래대금도 '오늘 종가 × 과거 거래량' 오표시.
   → 같은 행에서 읽기(NaN 이면 ValueError → 제외).
4. **컬럼별 개별 dropna 로 날짜 어긋남(MINOR)** — Close/High/Low 를 각각 dropna 해
   길이가 달라지면 `.iloc[-1]` 이 서로 다른 날짜를 가리킬 수 있었다.
   → 행 단위 `dropna(subset=["Close","High","Low"])` 로 정렬.
5. **아웃사이드 데이의 신저가가 숨겨짐(MINOR)** — `elif` 라 신고가·신저가를 같은 날
   찍은 종목은 신고가로만 잡혔다. → 독립 `if` 2개. (옛 테스트가 `elif` 를 문자열로
   못박아 **버그를 고정**하고 있었음 → 정정.)

검증: pandas/yfinance 로 `_compute_highlow_from` 을 실제 실행해 수정 전/후 비교 —
BEFORE 신저가=[정지종목, 휴면종목] / AFTER 신저가=[아웃사이드데이]만, 정상 신고가·
대조군은 불변. 회귀 3종 추가(`test_highlow_excludes_stale_and_dormant_tickers`,
`test_jp_hk_full_universe_is_the_default`, `test_universe_label_reflects_actual_scan`).
화면 라벨에 **실제 스캔 종목 수**를 찍어 커버리지(전종목인지 peer 폴백인지)를 노출.

⚠️ 미검증: JPX/HKEX 공식목록 fetch 는 샌드박스 프록시가 막아 VM 확인 필요. 실패해도
peer 폴백이라 회귀는 없고, 라벨의 종목 수로 어느 쪽인지 바로 판별 가능.

- **한국 52주 신고저 KIS 1콜 경로 — ✅ 이미 구현+VM검증 완료, 결론: 폐기
  (2026-08-09 재확인 — 아래는 stale 이었던 옛 기록을 정정)**. 과거 이 항목은
  "미구현·TR_ID 추정(`FHPST01890000`/`new-highlow`)"으로 적혀 있었으나 **틀린
  정보** — 실제로는 사용자가 2026-07-04 직접 구현+VM검증까지 완료한 상태였음:
  `kis_client.fetch_kr_new_highlow()`(정확한 TR_ID는 `FHPST01870000`, path는
  `/uapi/domestic-stock/v1/ranking/near-new-highlow` — 위에 적혀있던 890000/
  new-highlow 는 둘 다 오기였고 실제 호출하면 404) + `intl_highlow._compute_kr_kis()`
  로 배선까지 끝나 있었음. 단 `_compute_kr_kis()` 자체 docstring 에 **"레거시 —
  `_compute_kr_full` 로 대체, KIS 캡 ~30이 ETF/SPAC 에 잠식돼 실종목이 1~3개뿐"**
  이라 명시 — VM 검증 결과 KIS 신고저 순위 응답이 상한 30개 인근으로 잘려 오는데
  그 중 대부분이 ETF/ETN/SPAC 이라 실제 종목이 거의 안 남는 문제가 실측 확인됐고,
  그래서 현재 `/kr52` 는 의도적으로 전종목 pykrx 유니버스 + yfinance 당일 스캔
  (`_compute_kr_full`, KR/intl_highlow.py:226)으로 운영 중. `_compute_kr_kis()`
  함수 자체는 코드에 보존(미사용)만 되어 있음 — 재활성화 불필요, 재조사도 불필요.
  (교훈: TODO 문서가 실제 코드 상태보다 stale 해지면 다음 세션이 이미 끝난 조사를
  반복함 — REFERENCE 갱신 안 하고 "추정" 항목 방치 금지.)

- **해외주식 KIS 신규 함수 2종 — 원천만 추가, 라이브 미배선 (2026-08-09
  사용자 제공 공식문서)**. 위 국내 조사 중 사용자가 해외주식 문서 2건을
  직접 붙여넣어 review+구현: `kis_client.get_overseas_price_detail(ticker)`
  (HHDFS76200200, `/uapi/overseas-price/v1/quotations/price-detail` —
  PER/PBR/EPS/BPS/52주고저/시총 등, US/JP/HK/CN(SS/SZ) 지원·TW 미지원 —
  기존 `_overseas_excd_symb` 재사용) + `kis_client.fetch_overseas_new_highlow(excd,...)`
  (HHDFS76300000, `/uapi/overseas-stock/v1/ranking/new-highlow` — 거래소별
  신고/신저 랭킹). 필드명은 문서 그대로 매핑(추정 없음), 회귀 8종
  (`TestKisOverseasPriceDetailAndNewHighlow20260809`)으로 파싱 계약 고정.
  ⚠️ 둘 다 **VM 실호출 미검증** + 라이브 파이프라인(intl_highlow/agent_utils)
  **미배선** — 특히 `fetch_overseas_new_highlow` 는 국내 근접판(`_compute_kr_kis`)
  이 위 항목처럼 ETF/SPAC 캡 잠식으로 폐기된 전례가 있어 VM 에서 실종목
  비율 확인 전엔 배선 금지. `get_overseas_price_detail` 은 상대적으로 유망
  (KR D1 Phase 3 와 동일 패턴 — US/JP/HK/CN 펀더 fallback 원천 결측 메꿈)
  — 다음 세션: VM probe 로 실제 응답 확인 → 문제없으면 agent_utils.py 의
  yfinance `.info` PER/PBR/EPS/BPS/52주고저 결측 시 폴백으로 배선 검토.

  **VM 1블록 probe (바로 실행 가능 — 2026-08-09 미리 작성)**. 함수가 이미
  배포돼 있으므로 raw HTTP 가 아니라 함수를 직접 호출해 검증한다(`_get` 은
  실패 시 None 반환 + stderr 경고라, None 이면 로그를 같이 봐야 원인이 보임).
  ⚠️ bare `python -c` 는 `.env` 자동 로드 안 함 → `load_dotenv` 선행 필수
  (안 하면 creds 부재로 전부 None → "API 가 안 된다"고 오진, 실수기록 #12).
  ⚠️ 캐시가 살아있으면 옛 값을 볼 수 있어 `_cache_get` 을 무력화하고 실행.
  ```
  cd ~/stock && .venv/bin/python -c "
  import logging; logging.basicConfig(level=logging.WARNING)
  from dotenv import load_dotenv; from pathlib import Path
  load_dotenv(Path.home() / 'stock' / '.env')
  from bot import kis_client as k
  k._cache_get = lambda *a, **kw: None      # 캐시 우회(신선한 응답 강제)
  print('token:', bool(k._get_token()))
  # ① 현재가상세 — 시장별 1종목씩(US/JP/HK/CN)
  for t in ('AAPL', '7203.T', '0700.HK', '600519.SS'):
      d = k.KisClient().get_overseas_price_detail(t)
      if not d:
          print(f'{t}: None (위 WARNING 로그에 rt_cd/msg1 확인)'); continue
      print(f\"{t}: px={d['price']} per={d['per']} pbr={d['pbr']} \"
            f\"eps={d['eps']} 52h={d['high_52w']}({d['high_52w_date']}) \"
            f\"52l={d['low_52w']} mcap={d['market_cap']} cur={d['currency']}\")
  # ② 신고저 랭킹 — 실종목 비율이 관건(국내판 폐기 사유)
  for ex in ('NAS', 'NYS', 'TSE'):
      rows = k.fetch_overseas_new_highlow(ex, is_high=True)
      if rows is None:
          print(f'{ex}: None'); continue
      print(f'{ex}: {len(rows)}건 | 샘플:',
            [(r['symbol'], r['name'], r['price']) for r in rows[:8]])"
  ```
  판정 기준: ① 은 per/pbr/eps 가 **0 또는 빈값이 아닌 실제 값**으로 오는지가
  핵심(0 으로만 오면 yfinance fallback 으로서 가치 없음 → 배선 불가). 52주
  고저는 yfinance 값과 대조해 자릿수/통화 일치 확인. ② 는 **건수와 ETF/SPAC
  비율** — 국내판처럼 30건 캡에 ETF 가 대부분이면 폐기, 실종목이 충분하면
  `intl_highlow` 의 US/JP 경로 대체 후보로 검토(현재 yfinance 유니버스 스캔
  대비 콜 수가 압도적으로 적음). 추측 보고 금지 — probe 출력 없이 단정 금지.

## 📋 Standard View open issues (2026-05-21 session pickup)

User 2026-05-21 새벽 1-12시 세션에서 발견 + 진단 + patch + 검증
완료. 다음 세션 pickup 항목 정리.

### ✅ 2026-05-21 완료 — SV major work CLOSED

- **A**: `&amp;` / `&quot;` 이중 escape (15회 → 0). daily_generator
  최종 HTML write 직전 post-process `re.sub(r'&amp;(amp|quot|...);'
  → r'&\1;')`.
- **E**: 산업 호출 ThreadPoolExecutor(max_workers=4) 병렬화 (7-10분
  → 4분 10초). + news-brief retry sleep 10s/20s → 3s/6s.
- **B**: en_articles fallback (0 → 10). NewsAPI/GDELT rate-limit 시
  ko_articles 의 외신 source 자동 분리. + backend wait_for 20s→60s,
  NEWSAPI_KEY ↔ NEWS_API_KEY fallback.
- **C**: brief 중복 시각 검증 — user 2026-05-21 12시 확인, 문제 없음.
- **D**: PAT 등록 + push 성공.
- **F**: Live → canonical mirror (156cd5d, 5add8d0).
- **G**: sv-update.timer 가 canonical 변경 시 1분 내 LIVE rsync
  → 별도 통합 installer 불필요.
- **TimeoutStartSec=1200**: daily/hourly service timeout 10→20분.
- **bullet/numbered/label 가독성**: pusher md_to_tg_html 가 markdown
  bullet (`* X`) / numbered (`1. X`) / label (`VC:`, `PE:`, `CFO:` 등)
  모두 빈 줄 separator 추가.

### 🟢 SV 잔여 항목 — 다음 자동 push 시 시각 확인만

- 16:00 KST hourly push 캡쳐로 새 가독성 포맷 확인. 필요 시 fine-tune
  은 다음 세션 optional task.
- ✅ E-3 완료 (2026-05-27): news-brief 호출을 main() 시작 시 background
  thread 로 submit → macro-snapshot fetch + DOM swap 와 병렬 실행, section 3
  에서 future.result() 로 join. 두 독립 느린 호출 (analyze + news-brief)
  중첩 → ~10초 단축. 출력 무변경, retry 경로 보존. `_fetch_brief()` 헬퍼
  로 초기 호출 + retry 중복 제거.

각 fix 는 universal (모든 brief 출력 / 모든 분석 / 모든 시장) 패턴
으로 적용. Per-ticker / per-market 가드는 부재.

## Bottleneck Screener — 운영 중 (Phase β + Wave 1 LIVE · 2026-05-29)

**내용 강화 (2026-05-29 사용자 요청 — A+C)**:
- **A. MANDATORY QUANT EXTRACTION** (Phase 4·5 prompt) — 각 candidate 행
  에 5개 정량 신호 의무 추출: (1) 컨센서스 PT %upside + analyst 수 +
  recommendationKey, (2) Next earnings ±5일 (⚡), (3) Quarterly YoY 가속/
  둔화 라벨, (4) Peer multiples 대비 valuation % 위치, (5) insider/옵션
  IV 등 위치성 신호. 누락 시 'N/A' 명시(=low-coverage 그 자체 신호) 또는
  reject. build_instrument_context 가 이미 끌어오는 데이터를 LLM 이 묻어
  두던 것을 명시 노출 — 추가 fetch 0, 추가 비용 ~₩0 (input token 소액).
- **C. Past-outcomes memory feedback** — `_format_past_outcomes_for_domain
  (domain)` (screener.py): 같은 도메인의 screener_memory.md resolved 항목
  에서 1m/3m/6m mean·hit-rate·α 통계 자동 추출 → Phase 4·5 prompt 헤더에
  주입. self-correcting (LNG layer 6개월 +22% / hit 100% → 같은 layer
  재추천 강화, S-tier micro-cap 1m -15% → 신중). 표본 <2 시 빈 문자열
  (noise 회피). 통계 smoke 100% 정확.

**Outcome 측정 horizon (사용자 정책 2026-05-29)**: screener Top-3 picks 의
5/15/30d (trading days) outcome 컬럼은 **1개월/3개월/6개월 (캘린더)** 로
변경. screener 는 6-18M thesis 라 NOAH /ticker 5거래일과 별개 horizon.
`bot/auto_resolve.py:_fetch_returns_calendar(ticker, trade_date, calendar_
days)` — target = trade_date + N캘린더일, yfinance 가 영업일만 반환하므로
target 이 weekend/holiday 면 자동으로 **다음 영업일 close** 가 사용된다.
windows: pass1 = 30(1m) · pass2 = (90,180) = (3m,6m). gate +3 buffer.
대시보드: `<th>1개월</th><th>3개월</th><th>6개월</th>` + "1m resolved" 통계.
NOAH /ticker 의 `_fetch_returns` 는 5거래일 그대로 유지 (정책 분리).


**현재 가동 상태 (변경 시 본 섹션 즉시 업데이트 의무 — 사용자 정책
2026-05-29):**

- `/screener` (= `/screener bottleneck` 디폴트) 텔레그램 명령 LIVE.
  Theme registry 패키지 `bot/screener_themes/` 분리, **10 도메인 동시
  운영** (Wave 1 trend 5 + Wave 2-A Finviz sector 5). Python dict 기반.
  각 모듈은 top-level `THEME` dict export. Registry `__init__.py` 가
  `pkgutil.iter_modules` 로 자동 discover + import-time validate. 새
  도메인 추가 = 새 모듈 1 파일 drop, orchestrator 수정 0.

  **3-layer 도메인 모델** (2026-05-29 사용자 정식 분류 = 미국 GICS-like,
  Finviz 폐기): 각 모듈 THEME dict 에 `layer="L1_TREND"|"L2_SECTOR"|
  "L3_INDUSTRY"` 필드 명시. registry `list_domains()` 가 layer 포함
  반환. 대시보드 페이지 + `/screener_list` Telegram 출력 모두 layer
  별 그룹핑 (📈 L1 / 🏢 L2 / 🔬 L3).

  **L1 Trend themes (8, 좁은 cycle 베팅)**:
  - `bottleneck.py` — AI Data Center Buildout (별칭 ai · 데이터센터)
  - `ev.py` — EV & Battery (별칭 전기차 · 배터리 · 이차전지)
  - `defense.py` — Defense, Aerospace & Space (별칭 방산 · 우주)
  - `pharma.py` — Biotech & Pharma · GLP-1/CDMO/Biosimilar
  - `solar.py` — Solar, Wind, ESS & Grid (별칭 신재생 · 태양광)
  - `robot.py` — Robotics & Humanoid Buildout (별칭 로봇 · 휴머노이드 ·
    협동로봇 · 자동화 · optimus · 감속기)
  - `quantum.py` — Quantum Computing (별칭 양자 · 큐비트 · pqc). GICS
    check 2026-05-29 식별 → 사용자 add 결정 후 ship.
  - `carbon_capture.py` — Carbon Capture, Utilization & Storage (CCUS)
    (별칭 탄소포집 · ccs · dac · 블루수소). GICS check 2026-05-29 식별.

  **L2 Sector themes (11, 미국 GICS-like 공식 분류)** — domain 표기는
  "Industrials (산업재)" 형태 (영문 정식 + 한국어 보조). binding_layer_
  taxonomy 는 각 sector 의 L3 sub-industry 정식 명칭. 각 모듈 ~150-
  200 lines, regional_concentration 은 cross-market (US/KR/JP/TW/HK/CN/
  EU) 종목 분포 명시.
  - `industrials.py` — Industrials. L3 8: Aerospace & Defense / Airlines /
    Building Products / Electrical Equipment / Commercial & Professional
    Services / Machinery / Transportation & Logistics / Waste &
    Environmental Services
  - `healthcare.py` — Health Care. L3 3: Pharma & Biotech / Health Care
    Equipment & Supplies / Health Care Providers & Services
  - `financial.py` — Financials. L3 6: Banks / Capital Markets &
    Investment / Consumer Finance / Insurance / BDCs / Digital Assets &
    Cryptocurrency
  - `energy.py` — Energy. L3 2: Oil/Gas/Consumable Fuels / Energy
    Equipment & Services
  - `technology.py` — Technology. L3 4: Software / Hardware & Equipment /
    Semiconductors & Equipment / IT Services & Fintech
  - `basic_materials.py` — Basic Materials. L3 5: Chemicals / Construction
    Materials / Containers & Packaging / Metals & Mining / Forest & Paper
  - `communication.py` — Communication Services. L3 4: Interactive Media
    & Services / Entertainment / Gaming / Telecommunication Services
  - `consumer_cyclical.py` — Consumer Discretionary. L3 6: Automotive /
    Apparel Luxury / Hospitality & Leisure / Retail / Homebuilding /
    Education Services
  - `consumer_defensive.py` — Consumer Staples. L3 5: Beverages / Food
    Retailing / Food Products / Household & Personal / Tobacco
  - `real_estate.py` — Real Estate. L3 2: Real Estate Services / REITs
  - `utilities.py` — Utilities. L3 3: Electric & Multi-Utilities /
    Independent Power & Renewable / Gas & Water

  L1 ↔ L2 중복 허용 정책: `/screener defense` (L1 재무장 cycle niche) 와
  `/screener industrials` (L2 산업재 sector 전체) 양쪽 동작. 사용자가
  의도에 맞는 lens 선택. `/screener pharma` (L1 GLP-1/CDMO cycle) vs
  `/screener healthcare` (L2 헬스케어 전체) 도 동일 패턴.

  registry `_VALID_LAYERS = ("L1_TREND", "L2_SECTOR", "L3_INDUSTRY",
  "L4_SUBINDUSTRY", "AD_HOC")`. Layer 누락 → default `L1_TREND` (back-
  compat). `_validate()` 가 layer 값 + binding_layer_taxonomy/regional_
  concentration 최소 2개 (Energy/Real Estate L2 가 공식 L3 2개씩) 체크.

  **L4 Sub-industry themes (2026-06-14 — 전 GICS L4 comprehensive, 272개)**:
  각 L3 의 binding_layer 를 독립 lens 로 분리. **전 48 L3 커버**(사용자
  '실제 GICS L4 레벨 다 넣어'). 구성: (a) Semiconductors L4 8개 = **수작업
  고품질**(`semiconductors_memory`/`_foundry`/`_equipment`/`_logic_ai`/`_logic
  _mobile`/`_analog`/`_eda`/`_specialty`, 전용 별칭 dram/wfe/sic/npu...),
  (b) 나머지 47 L3 × binding_layer = 264개 = **`scripts/gen_l4_modules.py`
  자동 생성**(부모 L3 binding_layer_taxonomy + regional_concentration 재구조화,
  환각 0·실제 종목/카탈리스트 보존, 지역 그룹 split 으로 binding≥2). 새 L3
  추가/수정 시 `python -m scripts.gen_l4_modules` 재실행(idempotent, 자동생성
  마커 '자동 생성(부모 L3' 로 식별·교체, 수작업 semis 보존).
  slug = `<L3slug>_<세부>` (parent prefix 전역 unique). ⛔ **별칭 부모 L3 와
  충돌 금지** — registry first-wins(`semiconductors` 가 `semiconductors_memory`
  보다 먼저 claim) → 자동생성은 generic 토큰(big/diversified/group 등) 별칭화
  제외(junk 방지, 슬러그 직접 접근 기본). `/screener <부모별칭>`(반도체)=L3
  유지. ⛔ **L4 는 `set_my_commands` 메뉴 제외**(Telegram 100/scope cap —
  272개라 필수). 핸들러는 등록 → `/screener_<slug>` 명령 동작, 메뉴만 미노출.
  `/screener_list` 는 **L4 요약만**(272 전수 나열 시 6+ 메시지 스팸 →
  카운트+접근법), 전체 목록은 대시보드 `screener_domains.html`(🎯 `.l4` 파랑
  collapsible)이 전수 enumerate. 고가치 L4 는 semis 처럼 수작업 업그레이드
  가능(자동생성 마커 제거 후 hand-curate → 재생성 시 보존).

  **L3 Industry themes (48, 사용자 정식 분류 sub-industry 전체)** —
  Phase B 2026-05-29 ✅ 한 batch 로 전체 ship. 각 L3 모듈 ~100-150 줄,
  binding_layer_taxonomy = 좁고 깊은 niche sub-categories (L4 가 없으
  므로 L3 안에서 catalyst + regional 로 cover). slug 는 sector prefix
  없이 unique (`/screener_aerospace_defense`, `/screener_banks` 등 — 다른
  module 의 alias 와 conflict 시 slug self-mapping 우선).
  - Industrials (8 L3): aerospace_defense / airlines / building_products /
    electrical_equipment / commercial_services / machinery /
    transport_logistics / waste_management
  - Health Care (3): pharma_biotech / medical_equipment / healthcare_providers
  - Financials (6): banks / capital_markets / consumer_finance /
    insurance / bdc / digital_assets
  - Consumer Discretionary (6): automotive / apparel_luxury / hospitality
    / retail / homebuilding / education_services
  - Consumer Staples (5): beverages / food_retailing / food_products /
    household_personal / tobacco
  - Energy (2): oil_gas / energy_services
  - Basic Materials (5): chemicals / construction_materials / packaging /
    metals_mining / forest_paper
  - Real Estate (2): real_estate_services / reits
  - Utilities (3): electric_utility / ipp_renewable / gas_water
  - Communication Services (4): interactive_media / entertainment /
    gaming / telecom
  - Technology (4): software / hardware_storage / semiconductors /
    it_fintech

  대시보드 페이지 + Telegram `/screener_list` 모두 L1/L2/L3 layer 별
  그룹핑. 변경 이력은 footer 한 줄 (`📜 최근 변경 (ts) — 추가 ... → 총
  N개`) — 사용자 요청 "변경이력으로 남기지 말고 그냥 3-layer 기준" 반영.
- `/screener_cost` 텔레그램 명령 LIVE — 별도 비용 카드 (sv_cost 패턴).
- Phase β orchestration: Pro Phase 1·2 (JSON 후보) → ticker 검증 +
  yfinance mcap-based tier 강제 → Phase 3 build_instrument_context
  병렬 (120s hard timeout, hung-thread protection) → Pro Phase 4·5
  (web search grounding + 한국어 출력) → Top-3 JSON tail 추출.
- 트래킹 인프라:
  - 비용 → `~/.tradingagents/screener_usage.jsonl` (screener-specific) +
    `~/.tradingagents/usage.jsonl` (NOAH 통합, subsystem='screener').
    `/usage` 가 전체 surface(분석+Screener+Daily Byte+청약+부동산+블로그+
    SV+한국수출입) 합산 + subsystem 분포 표시.
  - 아카이브 → `~/.tradingagents/screener_archive/YYYY-MM-DD/HHMMSS_
    {slug}.json` (raw_output + binding_constraint + top3_section +
    bottom_line 섹션 분리 저장).
  - 메모리 로그 → `~/.tradingagents/memory/screener_memory.md` (NOAH
    `_TAG_RE` 호환 포맷, `auto_resolve.py` 가 5d→15d→30d outcome 자동
    채움).
  - 대시보드 → NOAH archive 의 `screener.html` (link in main index).
    각 run 카드: 도메인 헤더 (Wave 1 확장 시 EV/방산/바이오 등으로
    자동 교체) + 분석 collapsible (binding/Top-3/bottom_line) + Top-3
    mini-table (5/15/30d + α vs sector) + 🗑️.
  - 휴지통 → `/api/screener_delete` (date+filename POST, filename
    regex `^\d{6}_[a-zA-Z0-9_]{1,60}\.json$` path traversal guard).
- 가드:
  - TENSE DISCIPLINE (오늘 < 이전 사건 "전망" 금지)
  - CORP ACTION 환각 차단 (yfinance EPS/PER 누락 → "기업 분할 의심"
    소설 금지)
  - VALUATION DISTORTION (PER>100x cyclical bottom + PER N/M 적자 →
    PBR/Fwd EV/EBITDA 대체 지표 + 턴어라운드 stage 명시 의무)
  - Wildcard 금지 (날짜 `2026-01-_` → quarter `2026-Q1`)
  - DATA INTEGRITY (yfinance company_name mismatch 종목 OMIT)
  - Ticker scope 격리 (최종 본문 기준 reject 표시)
  - Ticker noise reject (2026-05-29 EV + defense review): `150M` /
    `800V` / `2026-H2` / `EBITDA` / `FEC` / `DLE` / `LFP` / `NCM` /
    `OLED` / `BMS` / `GLP` / `CRO` / `CDMO` / `AESA` / `AUKUS` /
    `ICBM` / `K9` / `K2` / `THAAD` / `SRM` / `HIMARS` / `JDAM` /
    `NGAD` / `LRHW` / `HACM` / `CoWoS` / `HBM3` / `HBM4` 등 도메인
    약어 + 숫자-LED 토큰 blacklist + regex 룰로 차단
  - TICKERS_USED_JSON tail (2026-05-29 defense review #5, 구조적
    해결): Phase 4·5 출력 끝에 Pro 가 본문 cite ticker 만 JSON 배열로
    별도 선언 → 검증 단의 primary source. regex 추출은 cross-check
    만 사용 (mismatch INFO 로그). Wave 2 도메인 추가 시도 blacklist
    의존 없이 noise 0 자동 유지.
  - TIER 분포 nudge + monitoring (2026-05-29 defense review #6 +
    pharma review 후속): Phase 1·2 프롬프트에 layer 별 S/M/L 모두 시도
    + 구조적 부재 layer 는 'tier_unavailable_reason' 명시 의무. Post-
    Pro 통계 2개 로그 — (a) 도메인 전체 `screener tier distribution
    [domain]: L=N M=N S=N` INFO, (b) per-theme `screener theme tier
    skew [domain / theme_name]: L=N M=N S=N — missing X` WARNING (2+
    행 있는 theme 에 한해). Pharma 2026-05-29 review 가 도메인 전체
    L=4/M=2/S=3 으로 OK 보였지만 'CDMO 탈중국' theme 만 보면 L=2/M=0
    /S=1 violation 캐치 못 한 것 fix. Block 안 함 — defense / 우라늄
    같이 industry-wide micro-cap 부재 케이스 차단 안 됨.
  - TENSE DISCIPLINE 강화 (2026-05-29 pharma review): 외부 source 의
    'YYYY 완공 목표' / 'YYYY 가동 개시' / 'YYYY 출시 예정' prose 중
    YYYY < 오늘 (target date 이미 지남) 인 경우 실제 가동 상태 web
    search 재검증 의무. 검증 실패 시 OMIT 또는 'YYYY 목표였으나 미확정'
    재작성. 'sourced 2026-05-29' source 가 fresh 라고 안전한 게 아님 —
    source 의 prose 가 stale target date 그대로 cite 한 경우 (300037.SZ
    Tinci '2025 완공 목표 건설 중' surfaced) blocked.
  - 도메인 변경 자동 기록 (사용자 정책 2026-05-29): `bot/screener_
    history.py` 가 매 `regenerate_screener_index()` 호출 시 registry
    snapshot 비교 → 차이 시 `~/.tradingagents/screener_domain_history.
    jsonl` append. `archive/screener_domains.html` 페이지 하단 '📜 변경
    이력' 섹션에 chronological 표시. 사용자가 help 에서 /screener_list
    클릭 → 페이지 진입 → 어느 도메인이 언제 추가됐는지 한눈에 확인.
  - `/screener_<slug>` 단일-탭 명령 (사용자 ref `/find_all`·`/papers_
    guide` 패턴 2026-05-29): `_register_dynamic_screener_handlers` 가
    boot 시 registered 도메인 모두에 대해 `screener_<slug>` 명령
    핸들러 등록 + `set_my_commands` 호출로 텔레그램 BotFather 측에도
    같은 list 등록 → 모든 클라이언트 (특히 mobile) 에서 messages body
    안의 `/screener_<slug>` 자동 hyperlink + autocomplete + menu 노출
    보장. 정적 9 (`/start /help /usage /sv_cost /screener_cost /screener
    _list /sites /screener /compare`) + 동적 N (도메인 수) = 자동.
    Telegram cap 100/scope — Wave 3 ~30 도메인까지 안전. 새 도메인
    추가 시 봇 재시작 (auto-deploy 1분) 후 텔레그램 측 명령 list 자동
    갱신. ⚠️ set_my_commands 호출 누락 시 mobile 클라이언트에서 모든
    `/cmd` 가 plain text 가 됨 (사용자 ref 2026-05-29 mobile UX 확인).
  - Liquidity 경고 (S-tier ~$100M micro-cap)
  - TIER 강제 (2026-05-29 EV review + 2026-05-31 Machinery review): Pro
    의 자체 분류를 Python mcap 기반 결과로 자동 치환 (Master Table 행 +
    Top-3 picks parenthetical + TOP_3_JSON tail). AMPX 등 모니터링 로그.
    **Machinery review 2개 보강**: (1) `_MT_TIER_ROW_RE` 에 본문 bullet
    '• X · TICKER' 형식 추가 — bullet 뒤는 '·' 아닌 공백이라 기존 bracket
    -only regex 가 058610.KQ(에스피지, $1.9B=M 인데 S 로 출력) prose 행을
    놓침. (2) `_override_tiers_from_mcap` 가 KR(.KS/.KQ) yfinance mcap
    None 시 FSC `latest_price.mrktTotAmt`(원→USD) fallback — KOSDAQ mcap
    누락으로 override 자체 미작동하던 케이스 해소.
  - 메타-코멘터리(핑계) strip (2026-05-31 Machinery review): `_strip_meta_
    commentary` — '데이터 미수집'/'현재가 확인 필요'/'데이터 깊이 부족'/
    '정량 데이터 추가 확인 필요' 등 데이터 부재 변명을 'N/A' 로 치환(정성
    catalyst 서술·web verify 권고는 보존). IFX.DE/SKF-B.ST/6472.T 에서
    남발 surfaced. 프롬프트 § 회피성 문구 금지 강화 + Python backstop.
  - CN A-share multiples 폴백 (2026-05-29 EV review): yfinance PER/PBR/
    PSR None 시 AKShare `stock_a_indicator_lg` 의 latest row 로 자동
    overlay (`_instrument_info` 단일 지점, downstream 전체 혜택)
  - Markdown 금지 (`**`, `*`, `##` literal noise 차단 — HTML 만)

**✅ 자유텍스트 도메인 — 완료 (2026-05-29, commits `1a0d15c` + `37138cd`):**
- `/screener <자유어>` — alias miss 자동 fallback, Pro Phase 0 가 30초
  내 theme dict 생성 (~₩50-80, google_search grounding).
- `bot/screener_freetext.py` 단일 모듈. fuzzy redirect (token coverage
  ≥0.7) → existing 도메인 자동 라우팅. 24h disk cache
  (`~/.tradingagents/freetext_themes/{sha256[:12]}.json`).
- REJECT 룰 — "주식 추천" / "좋은 종목" 같이 vague 입력은 Pro 가
  reject reason 반환.
- Daily soft cap 5회 — 초과 시 ⚠️ 비용 reminder (블록 X).
- Audit log `~/.tradingagents/freetext_audit.jsonl` — input · cache_key
  · cost · outcome.
- **자동 promotion** (`promote_to_module()`): 같은 자유어 5회+ 사용 시
  `bot/screener_themes/<slug>.py` 정식 모듈 자동 생성. Slug 우선순위:
  (1) ASCII alias → (2) domain ASCII 조각 → (3) `freetext_<hash[:8]>`.
  layer=AD_HOC 보존 (사용자 수동 reclassify). 다음 봇 재시작 후 registry
  자동 픽업 → /screener <slug> 정적 라우팅. Idempotent (os.path.exists
  guard).
- Telegram set_my_commands cap 100/scope — 현재 65 도메인 + 9 정적 +
  자유어 (dynamic 등록 안 됨, set_my_commands 노출 X) = 안전.

**✅ 24h 디스크 캐시 — 완료 (2026-05-29, commit `b953de2`):**
- `bot/screener_cache.py` 단일 모듈. ScreenerResult 를 `~/.tradingagents/
  screener_cache/{slug}_YYYY-MM-DD.json` 로 저장. KST 자정 만료.
- Cache key = canonical slug (resolve_slug 가 alias 통일 → `/screener
  AI 데이터센터` + `/screener bottleneck` 같은 cache 행 collapse).
  자유어는 freetext cache_key (sha256[:12]). 정적 + 자유어 모두 동일
  cache 인프라.
- `/screener {slug} fresh` flag = 캐시 무시 + 강제 재실행. case-
  insensitive, alias 우선.
- Header '💾 오늘 캐시' 표시 (hit 시). cost_krw / elapsed_sec 은 원본
  (첫 실행값) 그대로 보존.
- Audit `~/.tradingagents/screener_cache_audit.jsonl` (event='cache_
  hit' / 'cache_save').
- 보안: _SAFE_KEY_RE (`^[a-zA-Z0-9_-]{1,80}$`) path traversal 차단.

**다음 작업 — Sanity Check 만 남음:**
- 65 도메인 (6 L1 + 11 L2 + 48 L3) Sanity check — 각 L3 모듈을
  실제 `/screener_<slug>` 호출로 binding constraint quality + tier 분포
  + region coverage 검증. 우선순위 / 결함 발견 시 fix batch. 24h
  캐시 덕에 같은 도메인 반복 호출 시 ₩0 — sanity check 비용 절감.
- ~~AD_HOC layer 대시보드 display~~ ✅ 완료 (commit `2640c00`)
- ~~정적 도메인 24h 캐시~~ ✅ 완료 (commit `b953de2`)

## Bottleneck Screener — 설계 메모리 (origin 2026-05-28, kept for reference)

다종목 idea 발굴 모듈. 기존 NOAH `/ticker` 는 사용자 지정 단일 종목
deep dive — screener 는 그 funnel 의 top: **테마 → 후보 종목군 발굴**.
사용자 vision: AI bottleneck 도메인부터 시작해 **궁극적으로 전 산업
커버** (EV / 방산 / 바이오 / 신재생 / 럭셔리 / rare earth / 우라늄 ...
무제한 확장). 별도 명령·별도 파이프라인 — NOAH 메인 분석과 분리.

### 핵심 철학 (원본: 2026-05-28 Singularity Research 'ruthless bottleneck')

1. **Ruthless buy-side analyst persona** — 충성심·내러티브 무시, 수익만.
2. **Theory of Constraints (TOC)** — 공급망 한 단계가 binding, choke
   point owner 가 rent 독식. 모든 산업에 보편적 (어휘만 다름).
3. **Rerate focus** — 단순 earnings beat 가 아니라 multiple expansion;
   제약 해소 시 동일 폭의 de-rate 위험 동시 인지.
4. **Niche 2-3 layers down** — GPU·전력 같은 1차 헤드라인 X. Substrates
   / quick disconnects / vapor chambers / TIMs / busbars / 특수가스 /
   test-burn-in 같은 sub-layer.
5. **Global mandate** — US 편향 금지. KR/JP/TW + EU(독일·프랑스·스위스·
   네덜란드·북유럽) + CN A/H 적극 포함. 진짜 pure-play 들이 offshore.
6. **3티어 size** — ~$100M micro (가장 pure) / ~$1B mid / ~$10B 유동성.
   USD 환산 후 분류. clean public name 없으면 "no clean public name".

### 신호 무게 결정 (사용자 통찰 2026-05-28 — lagging 재무는 sanity only)

**Bottleneck rerating 은 forward signal 이 결정**. 재무제표는 lagging.
점수 배분:

- **Tier A — Catalyst 신호 (50%)**: 신제품·신기술 발표 (30-90일) /
  신규 고객·계약·qual 통과 / 경쟁사 stumble (recall·지연·미스) /
  정책 변경 (IRA·BIS·보조금·CBAM·관세) / 캐파 확장 + online date /
  sell-side PT·rating 변경 (30일 momentum).
- **Tier B — 실적 발표 Content (25%)**: forward guidance / 본인의
  constraint 인용 ("limited by X" → 한 단계 아래 진짜 수익자 표지) /
  backlog QoQ + RPO / 가격 인상 + 효력 시점 / utilization tightness.
  (= RULE 15 EARNINGS-CALL CONSTRAINT EXTRACTION 의 6개 신호 모두 활용)
- **Tier C — 시황 펄스 (15%)**: 30/90일 sector 상대 강도 / 옵션 IV
  (이벤트 임박) / 외인·기관·港股통 flow / 단기 모멘텀 / short interest.
- **Tier D — 재무 sanity (10%)**: 시총·PER·PSR (밸류에이션 baseline,
  "이미 priced in" 평가용) / 매출 YoY 가속·둔화 / 적자기업 의도된 투자
  vs 무너지는 모델 구분만.

→ Tier D 는 dominant 신호 아님. screener 출력 상단에 반드시 명시.

### 데이터 인프라 — 이미 모두 wired (재사용)

| Forward Signal | 데이터 소스 (구축 완료) |
|---|---|
| 신제품·M&A·material events | EDGAR 8-K (US, 2026-05-28 신규) / DART / EDINET / MOPS / AKShare 公告 |
| 회사별 뉴스·계약·가격 인상 | yfinance .news / Naver / Kabutan / cnyes / AKShare 东方财富 / NewsAPI / GDELT |
| 정책 변경 | RULE 12·13·14 의 산업별 dominant 변수 (fundamentals_analyst 내) |
| 캐파 확장 + 실적 transcript | 위 공시 + build_instrument_context 의 실적 윈도 |
| Sell-side revisions | 컨센서스 (yfinance + FnGuide + Kabutan + cnyes_consensus) — 30일 비교 추가 필요 |
| 시황 펄스 | sector_strength + risk_metrics + options_signals (US) + KRX flow (KR) |

→ screener 는 fetch 인프라 거의 새로 짤 게 없음. 후보 N개에 대해
`build_instrument_context` 병렬 호출하는 게 핵심.

### 6단계 Method (재정렬, 사용자 통찰 반영)

1. **Map the Stack** — 도메인 의존성 chain (hyperscaler → 말단 공급사),
   SPOF / 지리적 집중도 마킹.
2. **Locate Choke Point** — 공급자 집중도 + qual 시간 + switching cost
   점수화 (구조 점수, Tier 외 별도 15%).
3. **Extract FORWARD Signals** — Tier A·B·C 메인 비중. instrument
   context 병렬 호출 + 30일 sell-side delta 추가.
4. **Sanity-check Financials** — Tier D. 적자기업 의도된 투자 vs 망함만
   구분.
5. **Score "What's priced in"** — 현재 multiple vs 자기 5년 + 컨센
   PT 갭 + 30일 PT 변화 (= edge 측정).
6. **Catalyst + Kill Trigger** — 시기 + 선행지표 + 디레이팅 트리거
   (kill_trigger 필드, 2026-05-28 schemas.py 도입).

### 5-Phase Orchestrator (실행 흐름)

```
사용자: /screener bottleneck (또는 /screener <freetext>)
        ↓
Phase 1·2 (Gemini Pro + web search) — Theme & Candidate Discovery
        - 도메인 binding layer 4-6개 식별 (Map the Stack)
        - 각 layer × 3 size tier 후보 ticker 후보군 (Global)
        - 모든 ticker yfinance fetch 검증 — 가짜 ticker 즉시 reject
        ↓
Phase 3 (Flash, 병렬) — Forward Signal Extraction
        - 후보 종목별 build_instrument_context 호출
        - Tier A/B/C/D 신호 분리 추출
        - RULE 15 6개 신호 모두 추출
        ↓
Phase 4 (Pro) — Scoring
        - 5축: constraint severity / durability / supplier concentration
               / revenue exposure / what's priced in
        - 0-10 점, theme 내 + 전체 랭킹
        ↓
Phase 5 (Pro) — Master Table + Top-3 Narrative
        - master table (theme × tier × ticker × Tier A/B/C/D summary)
        - top-3 conviction + 접근 경로 (ADR/local/illiquid)
        - one-line bottom line
        - 출력 추론/팩트 분리 ("source" vs "inferred" 컬럼/태그)
        - disclaimer (6-18개월 thesis, 5거래일 트레이드 아님)
```

### Theme Registry (전 산업 확장의 핵심)

`bot/screener_themes/` 디렉토리에 산업별 YAML/JSON config.
공통 스키마:

```yaml
domain: "<도메인명>"
binding_layer_taxonomy:        # 4-6 layers
  - <layer 1>
  - <layer 2>
catalyst_types:                # 도메인 특정 catalyst
  - <catalyst kind>
data_sources:
  earnings: [<리딩 종목 list>]
  industry_reports: [<출처 list>]
regional_concentration:        # SPOF 지리적
  <layer>: <region/회사>
horizon: "<6-18 months 등>"
```

확장 로드맵:

| Wave | 도메인 | 우선순위 근거 |
|---|---|---|
| MVP α | AI Data Center | 원 프롬프트 검증 + 데이터 풍부 |
| Wave 1 | EV/배터리 · 신재생(solar/wind) · 방산/우주 | 데이터 풍부, regional concentration 명확 |
| Wave 2 | 바이오 (GLP-1/CDMO/CRO) · 헬스케어 · 진단 | 임상 단계 binary catalyst |
| Wave 3 | 럭셔리/소비재 cycle · 핀테크/결제망 · rare earth · 우라늄 · 농업 | 데이터 sparser, thematic gap 큼 |
| Wave ∞ | `/screener <freetext>` 자유 입력 — on-the-fly registry 생성 | 무제한 확장 |

### 비용·시간·아카이브

- 1회 실행 예상 비용: **~$0.25 (~₩330)** — Phase 1·4·5 Pro + Phase 3
  Flash 병렬 (~15종목)
- 소요 시간: **~3-5분** (Phase 3 병렬 + Pro 순차)
- 캐시: 같은 날 같은 도메인 24h TTL (`~/.tradingagents/screener_cache/`)
- 아카이브: dashboard 에 영구 저장 + URL link → 추천 추적·accuracy 측정
  - Wave β 이후: 분기마다 screener 추천 종목 6-18개월 후 성과 평가
    (NOAH 5거래일 평가와 별도 horizon 트랙)

### 위험·완화

| 위험 | 완화 |
|---|---|
| 환각 (가짜 ticker / catalyst) | 모든 ticker yfinance fetch 검증 필수, 실패 시 "no clean public name". 출처 link / publisher 필수 (RULE 15 + F7 NEWS FABRICATION 가드 재활용). |
| 5거래일 horizon 미스매치 | 매 출력에 disclaimer — "6-18개월 thesis, 5거래일 트레이드 아님". /TICKER deep dive 권유. |
| 데이터 sparse 도메인 (rare earth 등) | 도메인별 confidence score. Sparse 시 "데이터 한계, 추론 기반" 명시. |
| 비용 scaling | 도메인별 24h 캐시 + 사용자 명령 시만 trigger. 월 1-2회/도메인 가정 ₩30-50K. |
| PM Override Discipline | screener 는 idea generation, 최종 verdict 아님 — override 발화 안 함. /TICKER follow-up 시에만. |
| 법적 면책 | 매 출력에 "교육 목적 / 추천 아님" disclaimer 필수. |

### Phase α MVP 구현 (다음 세션 착수)

신규 파일:
- `bot/screener.py` — 5-phase orchestrator
- `bot/screener_themes.py` (또는 `screener_themes/*.yaml`) — registry
- `bot/screener_score.py` — 5축 scoring

기존 파일 수정:
- `bot/telegram_bot.py` — `cmd_screener` + `/screener` handler 등록 +
  `_HELP_TEXT` 12 섹션에 "screener Phase α 진행 중"
- `bot/dashboard.py` — screener archive 카드 + URL endpoint

MVP 범위:
- `/screener` (= `/screener bottleneck` 디폴트) AI Data Center 도메인만
- 5-phase 전체 작동, Tier A/B/C/D 정렬, master table 출력
- 텔레그램 분할 + dashboard 아카이브
- 다른 도메인은 Wave 1 별도 commit

### 보존 핵심 결정 (사용자 합의 2026-05-28)

1. ✅ 도메인 자유입력 (`/screener <freetext>`) — Wave ∞
2. ✅ 글로벌 web search 활용 (Option B) — Pro 에게 위임
3. ✅ Dashboard 아카이브 영구 저장 (Option B)
4. ✅ 24h 캐시 (Option A)
5. ✅ NOAH /ticker 연계 deep link (Option A)
6. ✅ Phase 3 Flash 병렬 / 나머지 Pro (Option B)

이 6개 + forward signal weighting + 6-step method 재정렬은 사용자
확인됨 — Phase α 구현 시 그대로 따를 것.

## 🔐 API-blocked tasks (deferred to final batch per user 2026-05-19)

User policy: tasks that require new external API keys / registration
are parked here and addressed AT THE END of all other infra work.
Reason: API registration often blocks (geofence / account approval
/ payment) and shouldn't gate the rest of the development. Each task
keeps a clear pickup state so the final batch is easy to resume.

These need new credentials BEFORE work can ship:

- **KRX Data Marketplace 로그인 (KRX_ID / KRX_PW) — ✅ loaded (2026-05-29)**.
  User registered + `.env` 에 KRX_ID/KRX_PW 추가, 검증 run 에서 `KRX 로그인
  완료` 확인. Daily Byte + main /ticker KR pykrx 수급 모두 LIVE. 이하 배경은
  기록 보존용. ⚠️ 노출된 KRX 비밀번호는 회전 권고 (채팅 노출).
  surfaced 2026-05-29 (Daily Byte 검증). KRX 가 **2025-12-27 부터**
  데이터 포털을 회원제 'KRX Data Marketplace' 로 전환하며 **로그인을
  필수**로 만들었다 (AI 봇 무단 수집 차단 목적; 데이터 조회는 여전히
  무료, Naver/Kakao 소셜 로그인 가능). pykrx (≥1.2.8, requirements 핀
  상향 완료) 는 `KRX_ID`/`KRX_PW` 환경변수로 인증한다.
  **영향 범위 (universal)**: pykrx 를 쓰는 **모든** 경로가 creds 없으면
  dormant — (a) Daily Byte 일일 수급 브리프 (`bot/daily_kr_flow.py`,
  현재 19:00 timer 가 매일 fire 하지만 creds 없어 graceful skip), (b)
  main `/ticker` 의 KR 수급/시총/52주/베타/외인지분/공매도 fallback
  (`bot/pykrx_client.py`) — SK Hynix 2026-05-29 리뷰의 'pykrx flow
  데이터 미수집' 이 바로 이것. KIS API 가 per-ticker 는 메꿔주지만
  시장 전체 종목 랭킹(Daily Byte)은 pykrx 가 유일.
  **코드는 ready**: `krx_login_ready()` gate (creds 미설정 시 1회 경고
  + None) + `_quiet_pykrx_logging()` (pykrx 내부 logging.info 버그 도배
  차단) shipped — creds 가 `.env` 에 들어오는 즉시 두 경로 자동 작동,
  코드 변경 0.
  Required: KRX Data Marketplace (data.krx.co.kr) 무료 가입 →
  `.env` 에 `KRX_ID` + `KRX_PW` 추가. 작업량 0 (코드 완료, 등록만).

- **KIS Open API (한국투자증권)** — KR 외인 지분 한도 / 신용잔고 /
  대차잔고 / 프로그램 매매 / 시장경보 종목 분류. KR 시장의 가장 큰
  비어있는 단기 수급 영역 — 5거래일 horizon 가격 동인의 핵심.
  Required: 한국투자증권 계좌 + KIS Developers portal 가입 →
  `KIS_APP_KEY` + `KIS_APP_SECRET` 발급 → `.env` 에 추가.
  Estimated work after keys arrive: 1.5일 (`bot/kis_client.py` +
  agent_utils 주입 + RULE 10 dominant 변수 보강).
  Blocks: B3 (외인 한도 RULE 10 변수). Recommend kicking off
  registration in parallel with non-API work.

- **EDINET API key — ✅ loaded (2026-05-27)**. User registered via
  ProtonVPN Japan paid tier (one-day refund path). Key format: 32-char
  hex UUID without dashes. Stored as `EDINET_API_KEY` in `~/stock/.env`.
  JP Phase 3 validation started: 8306.T (MUFG) confirmed EDINET 공시
  블록 실데이터 출력 (대량보유보고서 5/18·5/8 등). 사전 announcement
  scan + 5%+ 대량보유 변동 + next-earnings-window 전부 live.
  Remaining: /7203.T (Toyota) + /6758.T (Sony) validation runs.

- **FRED API key — loaded** (2026-05-18). User confirmed key is in
  `.env` (verified via redacted `cat ~/stock/.env | sed 's/=.*$/=***REDACTED***/'`
  output during MediaTek review session). JP macro block (BoJ 정책금리
  + JGB 10Y + JP CPI), TW macro (CBC 重貼現率 + TW 10Y + TW CPI), and
  the FRED slot of CN macro pathways all active. Single key drives all
  three markets. Resolved; preserved here as a status marker only — no
  further action needed.

- **Finnhub API key — ✅ loaded** (2026-06-08). `FINNHUB_API_KEY` in
  `.env`. US 전용: earnings surprise + analyst recommendation trends +
  insider sentiment (MSPR). 무료 60 req/min. `bot/finnhub_client.py`.
  `finnhub_key_ready()` gate — 키 없으면 graceful skip.

- **Alpha Vantage API key — ✅ loaded** (2026-06-08). `ALPHA_VANTAGE_API_KEY`
  in `.env`. 전 시장 universal: 뉴스 sentiment score (기사별 bullish/
  bearish/neutral 정량 점수). 무료 25 req/day + 12h 캐시. `bot/
  av_sentiment_client.py`. `av_key_ready()` gate.

- **Seibro/KSD 외국인보유 — ⏳ 활용신청 필요** (2026-06-08). 기존
  `DATA_GO_KR_API_KEY` 공유. `seibro_client.py` 가 사용하는 서비스 URL 은
  `https://apis.data.go.kr/1160100/service/GetStocSecuritiesInfoService/
  getStockForeignStat` 이다. data.go.kr 에서 이 operation 을 포함하는 정확한
  서비스명이 확인되지 않음 — '금융위원회_주식시세정보' (publicDataPk=15094808,
  `GetStockSecuritiesInfoService` **'k' 포함**) 의 하위 operation 가능성이
  있으나 문서상 4개 시세 op 만 기재. 코드의 `GetStoc` (**'k' 미포함**) 는
  구세대(15043xxx) API 패턴. 사용자가 data.go.kr Swagger UI 에서 '금융위원회_
  주식시세정보' 의 실제 operation 목록 확인 요망. `seibro_key_ready()` gate.
  KR 외국인 보유비율 + 한도소진율 (pykrx KRX-login-free fallback).
  `bot/seibro_client.py`.

- **Phase 4-CN-D validation cycle — ✅ 완료** (2026-05-21). fix#1~#11 (commits 91427a9~925f926), CN/HK + TW/JP/KR 크로스-마켓 검증 완료.
- **Phase 4-CN (China + HK expansion) — original deferred design,
  preserved**. User chose 2026-05-18 (Option γ) to ship CN AFTER the
  TW validation (Phase 4-TW-D) closes — sequential rollout avoids
  carrying two large in-flight rewrites at once. Re-reviewed CN
  scope at TW-level depth on 2026-05-18 (Option A) and captured
  preserved design notes here so the implementation starts from
  full context, not from the shallower v1 review.

  Design notes for the actual implementation:

  Sub-market structure (must split, not just '.SS/.SZ/.HK'):
   • 上海 메인보드 600/601/603/605.SS → ±10% 涨跌停
   • 上海 STAR 科創板 688.SS → **±20%** (등록제, 신상장 첫 5거래일 ±30%)
   • 深圳 메인보드 000/001.SZ → ±10%
   • 深圳 ChiNext 創業板 300/301.SZ → **±20%** (신상장 첫 5거래일 ±30%)
   • 北京 北交소 .BJ → ±30%, yfinance 커버리지 미약, 분석 보류
   • HK Main Board 0001-3999/6000-8999.HK → 无 涨跌停
   • HK GEM 8XXX.HK → 유동성 낮음, 분석 보류

  Required AKShare endpoints (~13):
   • Disclosure: stock_zh_a_disclosure_announcement_cninfo,
     stock_zh_a_disclosure_relation_cninfo, stock_zh_h_disclosure_em
   • News: stock_news_em, stock_news_main_cx
   • Ticker → name: stock_info_a_code_name, stock_hk_ggt_components_em
   • **港股通 flow (가장 critical, 이전 v1 리뷰 누락)**:
     stock_hsgt_north_net_flow_em, stock_hsgt_south_net_flow_em,
     stock_hsgt_individual_em (KR pykrx flow의 CN 등가물)
   • 매크로: macro_china_lpr, macro_china_mlf, macro_china_rrr,
     macro_china_cpi, macro_china_pmi
   • 상태: stock_zh_a_st_em (ST/*ST 분류), stock_zh_a_stop_em (停牌)
   • 펀더멘털: stock_a_indicator_lg, stock_circulate_stock_holder,
     stock_em_jgcg

  AKShare 우려:
   • ~50 패키지 의존성 (bs4 + tqdm + scipy + openpyxl + pyecharts
     등). bot/.venv에 추가 install ~200MB
   • IP-based rate limit (东方财富 / 同花顺 / 新浪) — 단일 분석에서
     endpoint 5-10 호출 시 403 가능. 12h cache로 보강 필요
   • 한국 IP에서 일부 endpoint 차단 (특히 stock_hsgt_* GFW 인접)
   • upstream 사이트 HTML 변경 시 1-2주 lag 후 패치

  통화 분리:
   • MARKET_CONFIG['CN_A']: CNY ¥, broad 510300.SS (CSI 300)
   • MARKET_CONFIG['HK']: HKD HK$, broad 2800.HK (Tracker Fund HK)
   • detect_market: .SS/.SZ → 'CN_A', .HK → 'HK'. 기존 'CN' 사용처
     검색 + 호환성 유지 필요
   • HK 본토 자회사 (Tencent, Alibaba 등): **거래 HKD, 재무 CNY**.
     yfinance financialCurrency mismatch HK > JP 빈도. Canonical
     시총 directive HKD 강제 + 재무 RMB 별도 인용 명시

  Sector ETFs:
   • HK broad: 2800.HK (Tracker Fund HK / HSI)
   • HK 중국기업: 3033.HK (HSCEI), 인터넷 KWEB (US)
   • A주 broad: 510300.SS (沪深300), 중형 510500.SS
   • A주 STAR: 588000.SS, ChiNext: 159915.SZ
   • A주 산업: 512760.SS 반도체, 512170.SS 의료, 512690.SS 백주,
     512800.SS 银行, 159805.SZ 자동차

  Regulatory vocabulary (RULE 13 작성용):
   反垄断 (SAMR) · 数据安全 (CAC) · 网络安전审查 · 双减 (Education) ·
   游戏판호 (NPC) · 三道红线 (Property) · 城投 부채 · 国家集成电路产业
   投资基金 (Big Fund) · 美 entity list / SDN · 美 IRA EV credit ·
   一带一路 · 双碳 (2030/2060) · 房贷 LPR · 国资 央企 통합

  RULE 13 (13 산업, RULE 14 TW 수준 깊이):
   1. 白酒: 600519 茅台, 000858 五粮液, 000568 泸州老窖 etc. →
      节日 수요 + 反腐 cycle + 茅台 1499元 정책
   2. 4大 国有 银行 + HSBC: 1398/0939/3988/1288.HK + 0005.HK → PBoC
      LPR + 三道红线 부실채권 + 城投 부채 + 资本충족율
   3. Property: 1109/0688/2007/2202/1813.HK + 600048.SS → 三道红线
      비율 + 一手房 매출 + 토지 经매 价格 + 首套房 LPR
   4. Internet VIE: 0700/9988/9618/3690/1024/9626/9888/9999.HK →
      반독占 罰款 + 数据 审查 + 게임 판호 + 美 entity list + VIE
      구조 자체 위험 (Cayman 법인 ↔ 본토 VIE 단절 risk)
   5. Semis: 688981.SS SMIC, 603501.SS 韦尔, 300782.SZ 卓胜微,
      688012.SS 中微, 0981.HK SMIC → 美 export ban + Big Fund +
      SMIC capacity (28nm/14nm/7nm) + 글로벌 AI 사이클
   6. EV: 002594.SZ + 1211.HK BYD, 9866 蔚来, 9868 小鹏, 2015
      理想, 3692 华夏 → 政府 补贴 + 出口 관세 (美 100%/EU 38%) +
      价格战 + 锂가
   7. Battery: 300750.SZ CATL, 300014 亿纬, 002460 赣锋 → EV
      demand + 锂矿가 + 美 IRA 영향 + 새로운 EU 보조금
   8. Solar: 601012 隆基, 600438 通威, 300274 阳光, 002129 TCL中环
      → 美/EU 反倾销 + 多晶硅가 + 분산형 보조금
   9. Insurance: 2318 平安, 1299 友邦 AIA, 1336 新华, 1339 人保 →
      国债 10Y + A주 시장 시세 + 重疾险 수요 + 港股通 southbound
  10. Telecom: 0941 中移동, 0728 中电信, 0762 中联通 → 5G capex 회수
      + ARPU + 国家 数字경제 + 美 SDN
  11. Airlines: 0753 国航, 0670 东方航, 1055 南方航, 0293 国泰 (HK)
      → 油가 + 国际线 회복 + 春运
  12. Petro + Steel: 0857 CNPC, 0386 Sinopec, 0883 CNOOC, 0347/0323
      鞍钢 → WTI/Brent + 国家 战略石油储备 + 房产/인프라 钢수요 +
      双碳 限産
  13. Consumer + Appliance: 600887 伊利, 000333 美的, 000651 格力,
      002241 歌尔 → 소비자 신뢰지수 + 价格战 + 美 가전 관세

  ST/*ST 처리 (이전 누락):
   • ST: 2년 연속 적자, 涨跌停 ±5% (RULE 6 자본잠식 연관)
   • *ST: 3년 연속 적자, 퇴출 위험
   • ST摘帽 (해제): 거래일 갭 +20% 흔함
   • 停牌: yfinance 미반영, AKShare stock_zh_a_stop_em 필요

  Dual-listing default 정책 (이전 미정):
   • BYD: 002594.SZ default, 1211.HK 명시
   • SMIC: 688981.SS default, 0981.HK 명시
   • ICBC: 1398.HK default (HK 더 liquid)
   • Sinopec: 0386.HK default
   • Tencent: 0700.HK default (본토 미상장)
   • Alibaba: 9988.HK default (본토 미상장 — VIE)

  영문 alias 60+ (이전 v1 8-10 → 60+ 확장):
   • Internet/Tech: TENCENT 0700, ALIBABA/BABA 9988, JD 9618,
     MEITUAN 3690, NIO 9866, XPENG/XPEV 9868, LIAUTO 2015,
     KUAISHOU 1024, BILIBILI 9626, NETEASE 9999, BAIDU 9888
   • 银行: ICBC 1398, CCB 0939, BOC 3988, ABC 1288, BOCOM 3328,
     HSBC 0005, STAN 2888, PINGAN 2318, AIA 1299
   • 통신/유틸: CHINAMOBILE 0941, CHINATELECOM 0728, POWERASSETS
     0006, CLP 0002
   • 항공/석유: AIRCHINA 0753, CATHAY 0293, SINOPEC 0386, CNPC
     0857, CNOOC 0883
   • A주 백주: MOUTAI 600519, WULIANGYE 000858, LUZHOU 000568,
     FENJIU 600809
   • EV/Battery: BYD 002594, CATL 300750, EVE 300014, GANFENG 002460
   • Tech: SMIC 688981, WILL-SEMI 603501, LONGI 601012, TONGWEI
     600438, SUNGROW 300274
   • Property: POLY 600048, VANKE 000002, COUNTRY-GARDEN 2007,
     CHINA-OVERSEAS 0688, CR-LAND 1109, EVERGRANDE 3333
   • 가전: MIDEA 000333, GREE 000651, YILI 600887

  6 User decisions (재검토 추천 — Option α):
   1. AKShare 설치 정책 → (a) 전체 설치 (~200MB, lazy import)
   2. 시장 분기 → (a) CN_A + HK 분리
   3. Dual-listing default → (a) A주 default + HK 명시 (case별 위)
   4. STAR/ChiNext ±20% 처리 → (a) RULE 13 텍스트 명시
   5. 港股통 flow priority → (a) High (KR pykrx 패턴 재사용)
   6. RULE 13 산업 범위 → (a) 13개 모두

  예상 작업량 (재산정):
   • 4-CN-A Foundation: ~1,000줄, 6-8h (TW 461 + 시장 분기 + dual)
   • 4-CN-B AKShare client: ~700줄, 5-6h (13 endpoints)
   • 4-CN-B HKEXnews + 港股통 flow: ~400줄, 3-4h (TW 추가)
   • 4-CN-C RULE 13 + ST 가드: ~300줄, 2h
   • 합계 ~2,400줄, 16-20h (TW의 1.8x)
   • 검증 사이클: 5-8 종목, TW와 유사 (2-3 review/fix cycle 예상)

- **Gemini Context Caching** — ✅ SHIPPED 2026-05-21 (commit 6ac0041),
  ⚠️ CORRECTED 2026-05-26. Cache 는 `model="gemini-2.5-pro"` 로 생성되며
  (gemini_cache_manager.py / trading_graph.py maybe_create_cache) **오직
  decision-tier (research_manager / trader / portfolio_manager, Pro) 에서만
  실제 작동** — live probe 2026-05-26 로 Pro 호출이 ~12K 토큰 cache hit
  확인. 분석가 4명은 Flash 라 Pro 캐시 바인딩이 **model-mismatch no-op**
  (Gemini API 가 모델 일치를 요구; langchain 이 mismatch 를 조용히 drop
  해 에러는 안 나지만 절감도 0). 따라서 이전의 "4 analysts input ~75%
  절감" 기술은 **사실이 아니었고**, 분석가 측 cached_content 바인딩은
  2026-05-26 제거됨 (절감 0 + future langchain 버전업 시 hard error 로
  돌변할 latent 위험 차단). Cache 미생성 시 자동 fallback. 분석가 input
  을 실제로 캐싱하려면 별도 Flash-model 캐시가 필요 (절감 ~5%, 미적용
  — 분석가 context 가 sliced→full 로 바뀌어 품질 무손실 보장 안 됨).

- **PM Option 4 propagation verification** (post Option B commit, 2026-
  05-18). Option 4 routes Portfolio Manager to a thinking_budget=2048
  variant of Gemini 2.5 Pro when the four analysts are unanimous on
  direction. The `thinking_budget_override` kwarg flows through
  `GoogleClient.get_llm()` into the `ChatGoogleGenerativeAI`
  constructor. Verify in production logs that the lighter LLM is
  actually invoked on consensus runs (look for the 'pm-budget:
  ... using light LLM' INFO log emitted from portfolio_manager.py).
  If `langchain_google_genai` ever changes how `thinking_budget` is
  consumed (e.g. moves it under model_kwargs or generation_config),
  the override path needs adjustment to keep landing on the API
  call. Quality regression detection: compare PM verdict distribution
  on the next 10-20 unanimous-consensus runs vs the pre-Option-B
  baseline; if Hold-rate or override-discipline triggers shift more
  than ~5pp, suspect the lighter budget is under-thinking and bump
  pm_consensus_thinking_budget back up.

## 외부 레포 검토 2026-10-18 (사용자 요청 — 5곳)
> 수치는 전부 각 저장소가 스스로 보고한 값이고 독립 검증은 없다. hippo-memory 페이지는 마지막 17,524자를 읽지 못했다.

| 저장소 | 정체 | 판정 |
|---|---|---|
| chrisryugj/kordoc (MIT, 4.22.10) | HWP 3.x/5.x·HWPX·HWPML·PDF·XLS(X)·DOCX·PPTX·이미지(OCR)→Markdown/JSON/RAG 청크. 라이브러리·CLI·MCP(17도구), Node 20+ | **조건부 채택**(개발 도구). 제품 의존성 금지 |
| kunchenguid/backpass (MIT) | 세션 기록→AGENTS.md/CLAUDE.md 수정안. 원문 인용 필수 · 서로 다른 세션 2개 이상 · 사람 승인 · 기본 5,000토큰 예산 | 도구 보류, 아이디어만 |
| tigerless-labs/agent-memory (MIT, 0.1.0) | Markdown 원본·SQLite 캐시, L0 색인→필요 시 전문, 삭제는 사람 확인, `valid_from`/`invalid_at` | 아이디어만 |
| kitfunso/hippo-memory (MIT) | 감쇠(반감기 365일)·회상 강화·신뢰도 4단계·충돌 탐지 | 미채택 |
| longkou1988/cnki-skills (MIT) | CNKI 검색·다운로드 브라우저 자동화 스킬 12개 | 레포 부적합 |

**미채택 이유(README 가 직접 말한 것)**: hippo-memory — 감쇠는 효과가 없었고 `sleep` 은 회상 정확도를 낮췄다고 스스로 적는다 ·
`ANTHROPIC_API_KEY` 가 있으면 `sleep` 이 메모리 텍스트를 Anthropic 으로 보낸다 · `hippo init` 이 훅과 매일 06:15 예약 작업을
설치한다. agent-memory — 세션 경계마다 자동으로 기억을 만든다(우리 원칙과 반대) · 벤치마크 52.9% 는 저자가 공개 점수와 직접
비교할 수 없다고 밝힌다. backpass — 세션 기록을 읽는데 우리 세션은 클라우드 컨테이너라 기록 위치를 못 재 봤고(#165) `acpx`·
인증된 하네스가 필요하며 비밀값은 '명백한 것'만 가린다(§Secrets). cnki-skills — 기관 로그인·구독이 필요하고 원본 인용 내보내기·
일괄 다운로드는 저자가 '검증 안 됨'이라 적었으며 이용약관 분석이 없다.

**차용한 아이디어와 우리 쪽 현황**(실측 2026-10-18): CLAUDE.md 310,479자(예산 상한 331,600) · 실수 항목 456개(접힘 89).
`claude_md_fold` 접기 대상 0개. `--relocate` 는 상한별로 150→0개, 300→15개(11,058자), 400→71개(97,701자), 440→80개
(103,875자) 를 옮길 수 있다(게이트: 번호 ≤ 상한 · 뒤 항목·색인이 2회 이상 인용). **300 까지만 적용**했다 — 400 은 상시 주입되는
규칙 본문 71개를 한 번에 빼는 일이라 사용자 결정으로 남긴다.
- backpass 의 "서로 다른 세션 2개 이상" 은 우리 이관 게이트의 "2회 이상 인용" 과 같은 생각이다 — 새로 만들 것이 없다.
- agent-memory 의 L0 색인 → 전문 구조는 `⇒ REFERENCE §실수 #N` 포인터와 같다.
- 미반영 후보: 사용자가 "이 항목은 유지" 라고 한 것을 다음 이관 제안에서 다시 올리지 않는 **거부 기억**(backpass). 필요해지면 그때.

**kordoc 시험 방법**(아직 안 했다): 실제 쓰는 PDF·HWP 3~5개(스캔 PDF 1개 포함)를 `npx kordoc <파일>` 로 변환해 표·각주·한글 깨짐을
눈으로 본다. 스캔 PDF 의 OCR 품질이 book-to-skill 관문(CLAUDE.md §개발 도구)을 풀지의 판정이다.

## 실수 상세 — CLAUDE.md 에서 접은 서사 (2026-09-06 지시서 감사)

CLAUDE.md 의 `## ⛔ 과거 실수` 는 매 턴 전량 주입된다. 항목 평균이 319자에서
1,090자로 자라 **1,200자 넘는 22개가 38,842자**(그 섹션의 20%)를 차지하는데,
그 22개가 받는 상호참조는 다 합쳐 35회뿐이었다(매번 되짚는 상위 14개 법칙은
5,979자로 312~354회). 그래서 **규칙 문장은 CLAUDE.md 에 남기고 서사·실측·독립
리뷰 지적만** 여기로 옮겼다 — 지운 것은 없다. 원문 그대로다.

⚠️ 이 파일은 자동 주입되지 않는다. CLAUDE.md 의 접힌 항목이 `→ REFERENCE §실수 N`
으로 가리키므로, 그 실패모드를 다시 건드릴 때 해당 절을 열 것.

### 실수 #24

24. **목록형 가드는 새 파일을 못 잡는다**(2026-08-18 env 헬퍼 재발): #23 을 고치며
    검사 대상 13개 파일을 **이름으로 열거**했는데, 목록 밖 `macro_snapshot._fred_monthly`
    는 여전히 raw `os.getenv` 라 봇 밖(크론·진단)에선 스파크라인이 조용히 사라졌다.
    가드는 **디렉터리 전체를 훑고 예외만 allowlist** 로 명시할 것 — 그렇게 바꾸자마자
    `naver_news_client`·`dashboard` 2건이 더 나왔다. 열거형 검사를 쓸 땐 "이 목록은
    누가 갱신하나"를 먼저 답할 것.

### 실수 #25

25. **능력은 이름이 아니라 실측으로 판정**(2026-08-18 한글 폰트): 인포그래픽이
    `NanumGothic.ttf` 경로 3개 + 이름에 "Nanum" 포함만 보고 "서버 한글 폰트
    미설치"로 단정해, Noto CJK 가 깔린 서버에서도 이미지를 통째로 포기했다(#24
    목록형 판정의 재발). 폰트 파일을 열어 **U+AC00 글리프 유무**로 바꿨다.
    ⚠️ 같이 배운 함정: matplotlib 동봉 `LastResortHE` 는 **모든** 코드포인트에
    글리프를 줘서 한글 검사만 하면 통과하는데 실제론 두부만 그린다 — 미할당
    코드포인트(U+0E5C·U+FFFFE)에도 글리프가 있으면 폴백 폰트로 보고 배제.
    "있다"를 묻는 검사에는 항상 **반대 증거**(없어야 할 것도 확인)를 같이 둘 것.

### 실수 #27

27. **형제 설정은 한쪽만 고치면 다른 쪽이 조용히 빈칸**(2026-08-19 경제캘린더
    실제치): 같은 FRED 릴리스를 보는 PCE·Core PCE 중 Core 에만 발표↔관측 시차가
    붙어 있어, PCE 는 45일 창에 ~60일 간격 관측이 **구조적으로** 못 들어와
    영구 빈칸이었다(#24 열거 누락의 설정판). 대응: 창 상한처럼 **정확도에
    기여하지 않는 경계는 넉넉하게**(상한 확대는 이미 잡히던 값을 못 바꾸고
    빈칸만 채운다 — 회귀로 고정), 그리고 형제 묶음은 이름 열거가 아니라
    **공통 키(릴리스)로 그룹핑해 설정 불일치를 테스트가 잡게** 할 것.

### 실수 #28

28. **과거 시점의 값은 '지금 받은 시계열'로 못 고른다**(2026-08-19 실제치
    빈티지): 창을 넓혀 빈칸은 채웠는데 CPI 7/14 발표(6월분)에 **그때는 없던**
    7월 관측이 붙어 8/12 발표와 같은 숫자가 됐다 — 인접 행이 같은 값이면
    빈티지 오염 신호다. 시차 창은 지표별 규약을 사람이 외우는 방식이라 매번
    틀린다(#24 의 재발) → **원천의 vintage 질의**로 바꿀 것(FRED/ALFRED
    `realtime_start=realtime_end=발표일`). 원천이 스스로 답하면 추정이 0 이다.
    일반화: "그때 무엇이 보였나"를 묻는 화면은 현재 스냅샷이 아니라 **시점
    질의**가 답이다.

### 실수 #29

29. **위치로 되짚은 기간 라벨은 시계열이 성기면 거짓말한다**(2026-08-20 MOVE
    창): `closes[-1-N]` 는 관측이 조밀할 때만 'N일 전'이다 — `^MOVE` 차트가
    07-17 에서 끊긴 뒤 08-18 한 점이 붙자 '전일'이 **32일 전** 값이 됐다.
    기간 라벨은 **날짜로 되짚고**, 기대 시점에서 허용오차를 넘으면 그 칸을
    생략할 것(빈칸이 틀린 라벨보다 낫다).

### 실수 #30

30. **테스트가 운영 캐시를 오염시킬 수 있다**(2026-08-20 board_audit 이 발각):
    `~/.tradingagents/cache/…/vol_move.json` 에 `{"value":369.0,"date":"d299"}`
    라는 **픽스처 값**이 들어 있었다 — VM 에서 커밋 전 `make test` 를 돌리면
    가짜 값이 last-good 캐시를 덮고, 원천이 실패하는 날 화면이 그걸 '저장분'
    으로 표시한다. 디스크 캐시를 쓰는 모듈은 `tests/conftest.py` autouse
    fixture 로 **일괄 격리**할 것(테스트마다 monkeypatch = 목록형 방어, #24).

### 실수 #31

31. **판정 규약은 시리즈가 아니라 '그룹'에 달아라**(2026-08-20 PPI/CPI 보드):
    지연 배지가 `macro_cadence.CADENCE` 등록분만 판정하는데 PPI 105종·CPI
    52종·ECOS 한국 물가가 **한 종목도 등록돼 있지 않아** 전부 '6개월 월수
    휴리스틱'으로 조용히 낡고 있었다. 105개를 열거하면 새 시리즈가 또 샌다
    (#24) → 보드 단위 **그룹 기본값**(BLS 월간 등) + 화면 id 와 규약 키가
    다르면 `cadence_id`. 회귀는 "카탈로그 전 행이 판정 가능한가"로 고정.

### 실수 #32

32. **비교표에는 자체계산을 넣지 말 것**(2026-08-20 동종업계 밸류에이션):
    소스가 KR 종목 PER/PBR 을 안 줘서 시총÷순이익·시총÷자본으로 채우고
    ＊ 로 구분 표시했는데, 사용자 "억지로 없는거 계산해서 넣지마. 더
    이상해져." 비교표는 한 열을 **세로로** 읽는 자리라 SK하이닉스 6.6＊
    옆에 TSMC 27.5(소스값)가 놓이는 순간 같은 열의 정의가 갈린다 —
    구분 표시를 해도 눈은 세로로 본다. **빈칸이 낫다**(원인: 표시로 해결
    가능하다고 본 것). 단일 회사 화면은 나란히 놓이지 않으므로 자체계산
    유지 — 규칙의 경계는 "**옆에 다른 출처가 놓이는가**"다.
    렌더에서 내리면 옛 아카이브까지 재수집 없이 정리된다(#18 의 반대 방향).

### 실수 #33

33. **나란히 놓인 칸은 산수가 맞아야 한다**(2026-08-20 관심종목 예상 PER):
    현재가·예상 EPS·예상 PER 을 한 행에 놓았는데 셋이 서로 다른 출처였다
    (네이버 실시간 / forwardEps→calendar 컨센서스 / yfinance forwardPE).
    미국 종목은 우연히 맞아 눈에 안 띄었고 **국내만** 어긋났다(삼성전자
    247,500÷14,227=17.4 인데 화면 3.7). 사용자가 눈으로 나눗셈해서 안 맞으면
    표가 거짓말이다 → 파생 칸은 **화면의 다른 칸에서 직접** 만들 것, 그리고
    그 계산은 재료가 확정된 **뒤에**(여기선 calendar 가 EPS 를 갈아끼운 뒤).
    신선도 감사로는 절대 안 잡힌다 — 값은 다 '최신'이었다.

### 실수 #34

34. **같은 이름, 다른 시리즈**(2026-08-20 PPI): 글로벌 스냅샷 'PPI'=PPIACO
    (8.27%) · 매크로 스냅샷 '미국 PPI'=PPIFIS(4.84%). 둘 다 맞는 값인데
    이름이 같아 사용자가 "한쪽이 틀렸다"고 읽었다. 여러 화면이 같은 주제를
    다루면 **라벨에 기준(시리즈/정의)을 박을 것**. 회귀는 "같은 주제어 +
    다른 시리즈면 라벨이 구분되는가"로 고정.

### 실수 #35

35. **감사 도구가 화면과 다른 경로를 보면 거짓 안심/거짓 경보를 준다**
    (2026-08-20 board_audit v3): 관심종목 검산에서 `get_favorites_with_prices()`
    를 그냥 불렀다가 **콜드 캐시**라 디스크 원본을 받아, 현재가는 None 인데
    PER 은 종목 담던 날 값이라 108행 전부 '❌ 불일치'로 오보했다. 프로브는
    **화면이 쓰는 그 경로**를 그대로 태울 것(SWR/캐시가 끼면 동기 계산 강제).
    같은 실행에서 드러난 진짜 버그: 콜드 로드가 옛 파생값을 '현재'로 내보내고
    있었다 — 휘발성 파생값은 디스크에서 읽을 때 지울 것.

### 실수 #37

37. **판정 임계값이 증상을 덮을 수 있다**(2026-08-20 지수 신선도): 사용자가
    "장 마감 6시간 지났는데 전일 기준"이라고 지적한 그 화면을 감사는
    '여유 1 ✅'로 통과시켰다. 더 나쁜 건 **재질의 자체가 3년 요청에서만**
    걸려 있어(시장타이밍은 1년 요청) 한 번도 안 탄 것 — 고쳤다고 믿은 로직이
    그 경로엔 배선조차 안 돼 있었다. 임계값을 넉넉히 잡을 땐 "이 값이 사용자
    민원을 통과시키는가"를 먼저 물을 것.

### 실수 #38

38. **같은 병이 화면마다 따로 산다**(2026-08-20 분기 시리즈 1M): 유동성
    보드의 "1M +0.00%" 를 고치고 나서 프로브를 돌리니 경제캘린더 ECI·GDP 의
    1M·3M 이 **같은 관측**을 가리키고 있었다 — 같은 결함인데 모듈이 달라
    따로 고쳐야 했다. 판정 로직은 `macro_cadence.median_month_gap` 처럼
    **단일 출처**로 두고 양쪽이 import 할 것(복제하면 두 화면 판정이 갈라진다).
    한 화면에서 버그를 고치면 **같은 계산을 하는 다른 화면을 즉시 grep** 할 것.

### 실수 #40

40. **'최신'은 '완결'과 다르다**(2026-08-20 장중 봉): 지연을 고치자 전 시장이
    기준일 08-20 인데 기대는 08-19 였고 감사는 그걸 **그냥 ✅** 로 찍었다 —
    오늘 장이 안 끝났는데 오늘 봉이 들어온 것(부분봉)이라 분산일·FTD·MA·
    Breadth 가 미확정 값으로 계산된다. 신선도 판정은 세 상태다:
    **지연 / 완결 / 장중 미확정** — 두 상태로만 보면 부분봉이 조용히 통과한다.
    같이 나온 함정: '오늘'을 KST 로 잡으면 **미국이 하루 앞선다**(한국 08-20
    05:00 = 뉴욕 08-19 16:00) → 시장 현지일로 계산할 것. 마감 판정은
    `market.MARKET_CONFIG['trading_hours']` 단일 출처 + zoneinfo(DST).

### 실수 #41

41. **감사는 여유(grace)로 사실을 덮지 말 것**(2026-08-20 TW 08-18): 실수 #37
    을 적어 놓고 **같은 턴에 재발**시켰다 — 여유 1 이 1거래일 지연을 '✅ 완결
    세션'으로 통과시켰고, 그게 사용자가 처음 지적한 바로 그 증상이었다.
    화면 배지는 여유를 쓰더라도 **진단 도구는 뒤처진 사실을 항상 말할 것**
    ('여유 내' 로 구분 표기). 그리고 판정을 스크립트에 인라인으로 두면 회귀가
    소스 문자열만 보게 되어 되돌리는 뮤테이션이 통과한다(#19) — **순수 함수로
    빼서 동작으로 고정**할 것(`board_audit.freshness_mark`).

### 실수 #42

42. **폴백이 가리고 있던 버그는 의존성이 깔리는 순간 터진다**(2026-08-20
    exchange_calendars): `add_trading_days` 는 **n≥0 전용**(앞방향 범위를
    `sessions[n]` 인덱싱)인데 내가 `-1` 을 넘겨 왔다. 캘린더가 없어 계속
    폴백을 타서 무증상이다가, 사용자가 `pip install` 하자 KR 이 **2026-09-07**
    (18일 미래)을 '마지막 완결 세션'으로 돌려줬다. 교훈 둘:
    (a) graceful 폴백은 **버그를 숨긴다** — 폴백 경로만 돌던 코드는 의존성을
        깔아 보고 검증할 것(설치 전후 둘 다).
    (b) 방향이 있는 헬퍼(`add_trading_days`)를 반대 방향으로 쓰지 말고
        전용 함수를 둘 것(`last_session_on_or_before`) — n=0 조차 앞방향
        의미라 휴일에 부르면 **미래**가 나온다.
    ⚠️ 그리고 휴일 분기는 **오늘이 거래일이면 테스트가 한 번도 안 탄다** —
    되돌리는 뮤테이션이 실제로 통과했다. 날짜를 고정해 강제로 태울 것.

### 실수 #43

43. **"이거 최신이야?" 에 화면이 답하지 못하면 그게 결함**(2026-08-20 시장타이밍
    카드): 시장 폭·매크로 레짐·크립토 카드엔 기준일이 **아예 없어** 사용자가
    매번 물어야 했다(규칙 10b 의 실제 위반 사례). 데이터 위젯은 기준일을 싣거나
    **'미기록'이라고 밝히기라도** 할 것 — 침묵이 최악이다. 같이 잡은 것:
    (a) 장중 값에 '종가' 라벨(VKOSPI 가 현지 10:26 에 "08-20 종가")
    (b) 원시 float 노출(`ATH 대비 -44.97084%`) — 표시용 포맷 헬퍼를 쓸 것.
    ⚠️ 렌더만 고치면 늘 '미기록'이다 — **수집기 배선까지** 회귀로 고정할 것.

### 실수 #45

45. **총계와 소계가 다른 모집단을 세면 사용자가 눈으로 잡는다**(2026-08-20
    DART 헤더): '전체' 필은 노이즈컷 **후**로 세는데 월/일 헤더는 아카이브
    원본 길이를 그대로 찍어, "8월 20일 62"라고 적힌 날에 카드는 그보다 적게
    떴다(초기 로드엔 JS 재계산도 안 돈다). 소계·총계·렌더는 **같은 리스트
    하나**(_vis)에서 파생시킬 것 — 두 번 세는 코드가 있으면 언젠가 갈라진다.
    같이 잡힌 것: 전부 숨겨진 날의 **빈 그룹**이 헤더만 남아 렌더되고 있었다.

### 실수 #46

46. **원본이 주는 식별자를 자체 카운터로 대체하지 말 것**(2026-08-20 Market
    cap 순위): 순위를 `len(rows)+1` 로 매겨서, 한 행이 파싱 실패로 스킵되면
    그 아래 전부가 **조용히 한 칸씩 밀린다**(화면은 1..100 으로 멀쩡해 보여
    영원히 안 보인다). 원본 셀(`rank-td`)을 읽고, 그 셀이 안 보이면 폴백을
    **로그로 알릴 것**(#42a). 같은 실행에서: '순수 1~4자리 정수 = 순위'
    휴리스틱이 정수 P/E 를 메트릭에서 통째로 지우고 있었다 — 위치·형태로
    추정하지 말고 **클래스로 식별**할 것.

### 실수 #47

47. **감사 도구의 계수 패턴 자체가 틀릴 수 있다**(2026-08-20 dart_mcap_audit):
    카드를 `<div class="df-card` 로 세다가 내부 `df-card-hd` 까지 잡아 정확히
    **2배**가 나왔고, 월 라벨 정규식은 `건` 을 빠뜨려 **0건 매칭 → 그냥 ✅**
    로 통과했다(#41 재발). 프로브는 (a) 픽스처로 **틀린 상태를 실제로
    재현**해 ❌ 가 뜨는 걸 본 뒤 믿고, (b) 대조 대상 파싱이 0건이면 '이상
    없음'이 아니라 **감사 실패(❌)** 로 찍을 것.

### 실수 #50

50. **감사가 단언하는 '계약'부터 틀릴 수 있다**(2026-08-20 DART 접수번호):
    "접수번호 앞 8자리 = 아카이브 파일 날짜"를 불변식으로 잡아 정상 데이터
    70건(21일치 12,930건 중)을 ❌ 로 찍었다 — 원천이 접수번호 날짜와 **공시
    일자(rcept_dt)를 다르게 주는** 건이 실재한다. 검사할 불변식은 내가 그럴듯
    하다고 생각한 규칙이 아니라 **수집기가 실제로 파일을 가르는 키**여야 한다
    (여기선 `it["date"]`). 감사에 새 단언을 넣기 전에 "이 규칙을 원천이
    보장하나, 아니면 내 가정인가"를 먼저 답할 것. 실수 #47 의 짝 — 그건 계수
    패턴이 틀린 경우, 이건 **판정 기준 자체**가 틀린 경우다.

### 실수 #51

51. **여러 스냅샷을 한 화면에 얹으면 기준시각도 스냅샷 단위로**(2026-08-20
    Market cap 6축): 축을 1.5초 간격으로 따로 긁는데 기준시각을 **분 단위**로
    찍어 여섯 탭이 같은 순간의 스냅샷처럼 보였다. 장이 열린 시장(KR·CN)
    종목은 탭마다 Today% 가 갈렸다(SK Hynix 11.19 vs 11.46). 초까지 찍고
    "축마다 따로 수집" 을 명시. 검산법도 같이 배웠다 — **같은 티커의 같은
    지표를 여러 축에서 대조**하면 외부 자료 없이 열의 의미 차이를 판정할 수
    있다(≤1%p 는 시차, 그 이상은 의미 차이).

### 실수 #52

52. **'마지막 항목' 시각만으론 조용한 것과 죽은 것을 구별 못 한다**
    (2026-08-20 부동산 '마지막 기록 08-17'): 며칠 조용하면 수집기가 죽은
    건지 정말 새 게 없는 건지 화면이 답을 못 했다 — 청약은 **신규 공고가
    0건이면 아카이브를 아예 안 남긴다**. 수집기가 원천을 성공적으로 읽을
    때마다 도장을 찍고(`bot/feed_health.mark`) 화면이 '마지막 점검'을 같이
    보여주게 했다. 회귀는 "화면이 참조하는 모든 피드에 지연 상한이 등록돼
    있는가"로 고정(#31 의 피드판 — 이름 열거는 새 피드를 못 잡는다).

### 실수 #53

53. **함수 이름이 살아 있다고 그 화면이 살아 있는 건 아니다**(2026-08-20
    청약 대시보드): `regenerate_cheongyak_index` 가 있고 startup·정기 루프가
    그걸 부르고 있길래 **살아 있는 페이지로 판정**하고 부동산 nav 에 링크까지
    붙였다. 정작 그 함수 본문은 `regenerate_realestate_index()` 로 넘기는
    한 줄이라 `cheongyak.html` 은 **6월 이후 한 번도 안 쓰였다**(화면엔 6월치
    '총 피드 2'가 그대로). 배선을 판정할 땐 호출 여부가 아니라 **본문이 그
    산출물을 실제로 쓰는지**까지 볼 것(실수 #25 "능력은 이름이 아니라 실측"의
    코드판). 재발 방지: 생성이 멈춘 화석 파일은 규율로 기억하지 말고 재생성
    경로에서 unlink 해 존재 자체를 없앨 것.

### 실수 #54

54. **감사 도구가 원천의 키 이름을 틀리면 그 섹션은 영원히 통과한다**
    (2026-08-20 board_audit 스냅샷 2종): 글로벌 스냅샷의 기준일은 원천이
    `time` 으로 주는데 감사는 `date`/`asof` 만 봤고, ❓ 분기가 "기준일이
    **있을 때만**" 이라 판정 불가가 조용히 ✅ 로 나갔다. 매크로 스냅샷은
    `domestic`/`global` 로 오는데 `indicators` 를 읽어 **한 번도 아무것도
    검사하지 않았다**(카드 0개 · 지연 0 · ✅). 실수 #47·#41 이 내 도구에서
    재발한 것 — 대응: (a) 키를 읽는 코드를 **순수 함수로 빼서** 픽스처로 값을
    확인하고 (b) 생산자 쪽 키도 같은 테스트에서 고정(한쪽만 바뀌면 다시 눈이
    먼다) (c) 대조 대상이 0건이면 ✅ 가 아니라 ❌. 새 감사 섹션을 쓸 때
    "이 키가 실제로 존재하나"를 **원천 코드로 확인**하고 시작할 것.

### 실수 #55

55. **설명을 쓰다 보면 코드와 어긋난 곳이 드러난다**(2026-08-20 레짐 카드):
    사용자가 "설명을 추가해줘" 해서 계산을 읽었더니 카드 note 가 지표쌍을
    **5개만** 적고 있었다(실제 투표는 6개, XLY-XLP 누락 — 화면은 '반영 지표
    6/6'이라 세어보면 안 맞는다). 크립토는 "가격·ATH낙폭 컴포넌트"라고 적었는데
    **가격은 점수에 안 들어간다**(추세 컴포넌트가 SMA50·SMA200 을 함께 요구하는데
    둘 다 None). 파생 숫자는 **어디서 나왔는지 카드에 산식으로** 적을 것
    (`= 100 + (ATH 대비 -45.0)` → 눈으로 검산됨, #33). 그리고 'Transitional'
    처럼 **판정 실패를 뜻하는 값**은 국면 이름과 나란히 놓지 말고 '판단보류'라고
    밝힐 것.
    ⚠️ 같이 배운 것: 카드 설명 회귀를 **페이지 전체 grep** 으로 쓰면 ℹ️ 가이드에
    같은 단어가 있어 **카드에서 지워도 통과한다**(뮤테이션 2개가 실제로 통과했다).
    표면별 문구 테스트는 그 **카드 하나를 잘라내서** 볼 것.

### 실수 #56

56. **프로브가 제품과 다른 순서로 돌면 통계가 통째로 거짓말한다**(2026-08-21
    생산능력 스윕): `production_for` 는 3MB 로 실패하면 40MB 로 올리는데
    프로브는 "판정이 원문미제공만 아니면" 곧장 break 해서, 앵커가 3MB 밖에
    있는 대형사를 **한 번도 다시 안 받았다** — 삼성전자·SK하이닉스가
    '섹션없음'(원천에 없음)으로 찍혔다. 실수 #35 의 재발이지만 이번엔 캐시가
    아니라 **재시도 사다리**가 달랐다. 그리고 미리보기 창(6000자)이 파서
    스캔창(40k)보다 좁아 "파서가 보고 버린 표"를 못 보여줬다 — 미지원 헤더가
    전부 `(단위 : …)` 캡션이던 이유. 프로브는 제품의 **루프 구조까지** 베낄
    것. 덧붙여 앵커 부재는 두 원인(절 없음 / 문서 잘림)을 구분해야 한다 —
    `diagnose(..., truncated=)` 없이 '없음'이라 말하면 원천에 있는 걸 없다고
    보고한다(#41 판정불가를 통과로 찍지 말 것의 반대편).

### 실수 #57

57. **점수 임계값을 낮출 땐 구조 게이트를 같이 달아라**(2026-08-21 능력만 표):
    "생산능력 하나만 있어도 가져와" 로 6→3 을 낮추자 `생산능력 산출근거 |
    월 25일` 같은 **한 줄짜리 각주 표**가 통과했다(옛 회귀가 잡았다).
    어구 목록을 늘리는 대신 **격자 모양**(행≥2, 셀≥행×3)으로 갈랐다 —
    목록형 판정은 목록 밖을 못 본다(#24). 임계값 완화 = 다른 축의 증거를
    같이 요구하는 것이지 그냥 문턱을 내리는 게 아니다.
    같이 잡은 것: 제목이 `🏭 생산능력 · 생산실적 · 가동률` 고정이라 가동률
    없는 표에도 가동률을 약속했다(#55) → 표에서 되뽑아 만든다. **폴백까지
    고칠 것** — "없으면 셋 다 적는다" 는 고치려던 거짓말을 폴백에 남긴다.

### 실수 #59

59. **옛 정의가 파일 뒤에 남으면 새 정의를 조용히 가린다**(2026-08-21 제품 표
    리팩터): 공용 선택기로 옮기며 새 `production_for`/`render_html` 을 앞에
    넣었는데 옛 블록을 안 지워서, **뒤엣것이 이겨** 새 코드가 한 줄도 안 돌았다.
    문법·import·헬퍼 테스트·소스 grep 단언 8개가 **전부 통과**했고, 옛
    시그니처가 `parse=` 를 몰라 실제 호출에서만 TypeError 가 났을 것이다
    (#20 의 재발 — 배선은 태워야 보인다). 재발 방지: AST 로 top-level 정의
    (def·class·모듈 상수, #74) 중복을 `bot/`·`trade/` **전수** 검사(이름 열거
    금지, #24 — `TestShadowedTopLevelDefs20260906`). 리팩터로 함수를 '옮겼으면'
    옮긴 게 맞는지 `grep -n "^def "` 로 한 번 볼 것.
    ⚠️ 같은 실행에서 배운 것 둘:
    (a) **뮤테이션이 통과하면 픽스처부터 의심**하라. '앵커 첫 출현만 본다'
        뮤테이션이 두 번 연속 통과했는데, 1차는 패딩이 스캔창보다 짧아 목차
        앵커의 창이 본문까지 덮었고, 2차는 **2차 앵커가 구해줘서** 였다.
        폴백이 있는 코드는 폴백을 빼고 1차 경로만 직접 못박아야 한다(#42a).
    (b) 함수 독스트링이 금지 대상 이름을 설명하면 grep 단언이 **주석을 잰다**
        — 소스 검사는 독스트링을 지우고 볼 것.

### 실수 #60

60. **줄 창(window)으로 재는 검사는 들여쓰기 한 단에 무너진다**(2026-08-21
    silent-fail 회귀): `_doc_fail_mark` 직전 **2줄**에 사유 로그가 있는지
    보던 검사가, 로그 호출이 3줄로 줄바꿈되자(캐시 분기를 넣어 한 단
    깊어진 것뿐) 멀쩡한 로그를 '조용한 실패'로 오보했다. 창을 넓히면 옆
    분기 로그가 잡혀 공허해진다(주석에 이미 그렇게 적혀 있었다) — 창이
    아니라 **구조**로 볼 것(AST 로 '마킹 바로 앞 형제 문장이 사유 로그').
    #59 의 AST 중복검사와 같은 처방. 그리고 이런 검사엔 "대조 대상이 0건
    이면 실패"(#54)를 반드시 같이 둘 것 — 마킹을 전부 지우는 뮤테이션이
    아니면 검사가 눈먼 걸 알 수 없다.

### 실수 #61

61. **`max_bytes` 같은 상한이 무엇을 줄이는지 확인할 것**(2026-08-21 원문
    재다운로드): `_fetch_doc_text(max_bytes=)` 는 HTTP 다운로드를 줄이지
    않고 **압축 해제량만** 줄인다 — 3MB→40MB '상한 escalation' 은 같은
    zip 을 통째로 한 번 더 받는 것이었고, 평문↔마크업 전환도 마찬가지였다
    (같은 문서 4가지 요청 = HTTP 4건). 대응: zip **바이트**를 접수번호로
    캐시(상한·모드 무관 공유) + 받은 길이가 상한에 안 닿았으면 **잘리지
    않은 것이므로 재시도 자체를 생략**. 일반화: 캐시 키를 나누기 전에
    "이 파라미터가 비용의 어느 단계를 줄이나"를 먼저 답할 것 — 키를 잘게
    나눌수록 비용이 주는 게 아니라 늘 수도 있다.
    같이 배운 것: 표마다 보고서를 따로 걸으면 같은 문서를 표 수만큼 다시
    받는다(8건→4건). 그리고 그 낭비는 **모듈 테스트가 못 잡는다** —
    `tables_rolling` 을 직접 부르는 테스트는 서버가 그걸 두 번 불러도
    통과했다. 호출 **횟수** 계약은 진입점을 태워 세야 한다(#20).

### 실수 #64

64. **바이트 예산을 문자 길이로 재면 판정이 한쪽으로만 기운다**(2026-08-21
    잘림 오판): `_fetch_doc_text(max_bytes=)` 는 **바이트** 예산인데 반환은
    태그·공백을 정규화한 **문자열**이라 언제나 더 짧다. `len(markup) >=
    cap*0.98` 로 잘림을 추정했더니 한글 문서는 3바이트/자라 **영원히
    '안 잘림'** — 40MB 재시도가 한 번도 안 돌아 대형사 15건이 '섹션없음'
    (원천에 없음)으로 찍혔다. 삼성전자 2,826k자/3,000k바이트=0.94배.
    고친 뒤 실측: 상한 300k·3M 둘 다 원천판정 잘림=True, 옛 추정=False.
    규칙: **상태는 아는 쪽이 말하게 하라** — 수집기가 예산 소진 여부를
    직접 기록(`_DOC_TRUNC`)하고 호출부는 그걸 읽는다. 단위가 다른 두 값을
    비교하는 임계값은 그 자체로 냄새다(#37 임계값이 증상을 덮는 것의 사촌).
    ⚠️ 같은 실행에서: 절 제목 폴백 앵커의 스캔창이 40k 라 '무관표만' 7건이
    13~21개 표를 보고도 최고점 0 이었다 — 정확 앵커와 **절 제목 앵커는 창
    크기가 달라야** 한다(하위 항목이 여럿이라 표가 한참 뒤에 온다).
    그리고 `diagnose` 가 창·앵커 규칙을 따로 적고 있어 넓히자 판정이
    화면과 갈라졌다 → 감사는 **화면이 쓰는 그 선택기**를 부를 것(#35).

### 실수 #65

65. **부분문자열 검사는 CSS 변수에 걸린다**(2026-08-21): "섹션이 자체
    `border:` 를 갖지 말 것" 회귀가 `--border:#2a3656` 이라는 **변수**를
    보고 멀쩡한 코드를 틀렸다고 했다. 선언의 **속성명**을 파싱해 볼 것
    (`--` 로 시작하면 변수). #24·#60 과 같은 처방 — 문자열이 아니라 구조로.

### 실수 #66

66. **비용 최적화가 조용히 커버리지를 깎는다**(2026-08-21 수주잔고): "안
    쓰는 회사가 다수니 최신 분기가 비면 즉시 중단"이라는 게이트가, DART 가
    **최신 접수건 문서를 안 주는** 경우(`status=014` 실측)에 나머지 4분기가
    다 있어도 회사 전체를 '미공시'로 만들었다. 옆에 있는 생산능력·제품 표는
    롤링(최신부터 거슬러 첫 성공)인데 여기만 1회였다 — **같은 성격의 항목은
    같은 규율**을 써야 하고, 다르면 그 이유가 주석에 있어야 한다.
    대응: 탐색 예산을 2로(회복 가능·비용 여전히 유계). 일반화: "없으면
    빨리 포기" 최적화를 넣을 땐 **'없다'의 근거가 한 번의 관측인지** 물을 것.
    ⚠️ 같이 배운 것: 그 비용 상한을 검증하는 테스트를 `_BACKLOG_PROBE_N`
    으로 쓰면 그 상수를 99로 올리는 뮤테이션이 **그대로 통과**한다(실측) —
    자기 상수로 자기를 검증하는 tautology. 상한은 **리터럴로** 못박을 것.
    그리고 감사·프로브도 화면과 같은 탐색 규율을 써야 통계가 안 갈라진다(#35).

### 실수 #67

67. **버전·제목 리터럴을 테스트에 박으면 bump 마다 무관한 빨간불**(2026-08-21):
    `assert "_PROBE_VER = 4" in src`, `assert "형식 스윕 v" in src` 가 도구를
    확장하자 둘 다 깨졌다 — 계약은 "시작 줄에 **버전을 찍는다**"(#21)이지
    특정 숫자·제목이 아니다. 배너 검사는 `"v{_PROBE_VER}" in src` 처럼
    **찍는 행위**를, 버전 요구는 `_pf._PROBE_VER >= N` 처럼 **하한**으로.

### 실수 #68

68. **테스트를 파일 끝에 붙이면 엉뚱한 클래스에 들어간다**(2026-08-21):
    `cat >>` 로 이어 붙인 `test_bottom_piece_is_skipped_when_empty` 가
    직전 클래스에 들어가 `self._payload()` 가 없는 채로 살았고, 내가 돌린
    `-k` 필터에 안 걸려 **한 번도 실행되지 않았다** — 그 사이 대응 뮤테이션
    (빈 조각 가드 제거)이 통과했다. 이어붙이기로 테스트를 추가했으면
    `-k` 없이 파일 전체를 한 번 돌려 **실제로 실행되는지** 확인할 것.
    일반화: 뮤테이션이 통과하면 "가드가 약한가"보다 먼저 "**그 테스트가
    돌긴 했나**"를 볼 것(#59a 픽스처 의심의 앞 단계).

### 실수 #71

71. **raw markup 을 훑는 앵커를 평문 정규식으로 쓰면 대형사가 통째로 샌다**
    (2026-08-21 스윕 v4): 표를 원본 구조 그대로 뜨려고 원문을 **태그 포함**
    으로 훑는데 앵커는 `생산\s*및\s*설비에?\s*관한\s*사항` 이었다. 제목이
    `생산 및 <SPAN>설비</SPAN>에 관한 사항` 이면 못 잡는다 — 삼성전자(893만자)
    ·SK하이닉스(925만자)·삼성바이오(834만자)가 **잘리지도 않았는데**
    '섹션없음'으로 찍혔고, 문서가 클수록(=대형사) 제목 서식 태그가 많아
    정확히 중요한 종목부터 빠졌다. 글자 사이에 `(?:<[^>]*>|\s){0,40}` 를
    허용해 해결. 규칙: **무엇을 상대로 매칭하는지**(평문/마크업)를 먼저 답할 것.
    ⚠️ 상한 `{0,40}` 은 필수다 — 무제한 `*` 로 바꾸자 9MB 문서에서 정규식이
    **영영 안 끝나** 테스트가 실패하는 대신 프로세스를 멈춰 세웠다. 시간
    단언은 멈추는 걸 못 잡으므로 상한은 **소스로** 못박을 것(#60 의 사촌).

### 실수 #73

73. **원천의 서식이 한 벌이라고 가정하지 말 것**(2026-08-21 생산 절 앵커):
    DART 「II. 사업의 내용」 목차가 두 벌이다 — 현행 표준 `3. 원재료 및
    생산설비`, 옛 보고서 `생산 및 설비에 관한 사항`. 구 서식만 알고 있어
    삼성전자·SK하이닉스·삼성바이오가 '섹션없음'으로 남았다.
    ⚠️ **진단을 두 번 틀렸다.** 처음엔 잘림(#64), 다음엔 태그(#71)로 봤는데
    둘 다 고쳐도 그대로였다. 결정적 단서는 스윕 표에 이미 있었다 — 같은
    문서에서 `주요 제품 및 서비스` 앵커는 **매칭됐다**(`제품` 표시). 같은
    문서에서 한 앵커는 되고 다른 앵커는 안 되면 원인은 문서(잘림·태그)가
    아니라 **그 앵커 자체**다. 커버리지 감사는 항목을 나란히 놓고 세야
    이런 대조가 보인다(#31 의 이유).
    대응: 앵커 후보를 `_PROD_SPECS` **단일 목록**으로 두고 순서대로 시도,
    결과에 어느 서식으로 잡혔는지 실어 스윕이 서식별로 집계하게 했다 —
    "어느 서식이 남았나"를 다음 라운드에 바로 볼 수 있다.

### 실수 #74

74. **원본의 서식을 그대로 따라가면 원본의 비일관성까지 따라간다**
    (2026-08-21 가동률 표 정렬): DART 표의 `ALIGN=RIGHT` 만 살렸더니
    **한 열 안에서 정렬이 갈렸다** — 한솔아이원스 실측: 같은 열의
    `44,727`(속성 있음)은 우측, `55.7%`(속성 없음)는 좌측이라 숫자를 눈으로
    따라갈 수 없었다. 원본이 스스로 일관되지 않으므로 **우리가 내용으로
    정한다**(숫자·머리행=가운데, 글자=좌측). 일반화: 원본 재현이 목적일 때도
    **표시 규약은 우리 것**이어야 한다 — 원본을 따르는 건 '값'이지 '정렬'이
    아니다(#32 '비교표에 자체계산 금지'의 반대편: 값은 원본, 서식은 우리).
    ⚠️ 같이 겪은 것: 새 정규식 이름 `_CELL_RE` 가 파일 **아래에 이미 있던**
    같은 이름과 충돌해 내 정의가 통째로 무시됐다(group(1) IndexError 로 즉시
    드러남). #59 의 짝 — 이번엔 옛 정의가 새것을 가린 게 아니라 **새 이름이
    기존 이름을 밟았다**. 모듈 상수도 AST 로 중복을 훑을 것.

### 실수 #75

75. **"~로 시작하는 게 하나라도 있나" 식 단언은 옆 칸이 대신 만족시킨다**
    (2026-08-21 헤더 현재가): 현재가가 **거래통화**로 찍히는지 보려고
    `any(t.startswith("HK$"))` 로 쟀는데, 같은 헤더의 **시가총액**이 이미
    HK$ 라 뮤테이션(현재가만 재무통화로)이 그대로 통과했다. 여러 값이 한
    화면에 있으면 단언은 **그 값 자체를 집어야** 한다.
    ⚠️ 같은 실행의 짝: 헤더 렌더 테스트는 payload 를 손으로 만들어 넘기므로
    `build_payload` 가 `price` 를 안 실어도 통과했다(#20 배선 사각). 반환
    dict 의 키를 AST 로 못박아 보완.
    그리고 옛 회귀가 `'_eok(mcap, payload.get("trade_currency") or cur)' in
    src` 라는 **소스 문자열**을 박아 뒀던 탓에, 같은 계약을 지키는 리팩터
    (`_tc` 로 묶기)에 깨졌다 — 동작 테스트로 교체(#19).

### 실수 #76

76. **점수로 표를 고르면 '한 줄짜리 제목 캡션'이 진짜 표를 이긴다**
    (2026-08-21 POSCO 가동률 화면이 제목만): `(2) 당해 사업연도의 가동률 |
    (단위 : 천톤)` 이라는 **1행 캡션 표**가 '가동률' 단어 하나로 10점을 받아
    stop_at 에 걸려 즉시 채택됐고, 바로 뒤의 실제 데이터 표는 영영 안 보였다.
    어구 점수가 아무리 높아도 **데이터 행이 없으면 데이터가 아니다** — 행
    수 같은 **구조 게이트**를 점수보다 먼저 둘 것(#57 의 반복: 문턱을 내리거나
    어구를 늘릴 땐 다른 축의 증거를 같이 요구한다). 화면에 '제목만' 뜨면
    파싱 실패가 아니라 **잘못된 표를 채택한 것**을 먼저 의심할 것.

### 실수 #78

78. **'정렬을 통일했다'는 열 축이 하나일 때만 참이다**(2026-08-21
    뉴파워프라즈마): #74 를 고치며 '숫자·머리행=가운데, 글자=좌측'으로
    정했는데, 머리행 `구분`(가운데) 아래 `생산능력`·`생산실적`·`기말재고`
    가 글자라 좌측으로 붙어 **같은 열의 머리와 몸통이 어긋났다** — 고치려던
    바로 그 증상이 축만 바꿔 재발한 것(#41 의 사촌). 사용자가 두 번 지시
    ("가운데정렬로 잘 좀"→"가동률표도 가운데 정렬로 잘 맞춰져")한 뒤에야
    전 셀 가운데로 갔다. 정렬 규칙을 **셀 내용**으로 정하면 한 열 안에
    내용이 섞이는 순간 갈라진다 — 표 단위로 하나만 정할 것. 회귀도
    "숫자가 가운데인가"가 아니라 **"이 표의 모든 셀이 같은가"**로.

### 실수 #79

79. **키가 없어 통째로 skip 되면 '빨라진 것'처럼 보인다**(2026-08-21 타이밍
    프로브): 차단기를 넣고 잰 `enrich KR 0.4s` 를 개선으로 읽을 뻔했는데,
    같은 실행 로그에 `fsc: DATA_GO_KR_API_KEY 미설정` 이 있었다 — 44.6초가
    0.4초가 된 게 아니라 **아예 안 부른 것**이다. 성능 프로브는 측정 전에
    자격증명 **출처**를 찍을 것(값 금지, #23). 일반화: 개선 수치를 보고할
    땐 "그 경로가 실제로 실행됐나"를 먼저 답할 것 — 비활성화는 언제나
    최적화보다 빠르다.

### 실수 #80

80. **후보를 '순서대로 시도'하는 선택기는 문턱을 낮추면 첫 후보에서
    멈춘다**(2026-08-21 감사와 화면이 갈라짐): `diagnose` 가 "왜 실패했나"
    를 알려고 `_pick_any(..., min_score=0, ...)` 로 물었는데, `_pick_any`
    는 **첫 앵커에서 하나라도 잡히면 반환**하므로 0점 미끼 표를 집고 멈춰
    뒤 앵커의 진짜 표를 영영 안 봤다. VM 스윕 실측: SK(034730) 가
    `무관표만` 인데 같은 원문에서 파서는 가동률까지 뽑고 있었다 — 감사가
    화면과 **다른 표**를 보고 통계를 낸 것(#35 의 재발이지만 이번엔 캐시도
    재시도 사다리도 아닌 **문턱**이 원인). 대응: 감사도 화면과 **같은
    문턱**으로 먼저 묻고, 실패 사유를 가를 때만 전수 스캔(`_scan_any`)을
    쓴다. 회귀는 개별 문자열이 아니라 **불변식**으로 — "화면에 실리는 판정
    ⇔ 파서가 채택한다". ⚠️ 같이 드러난 짝: 프로브 미리보기가 앵커 목록을
    **따로 적어** 두 앵커만 보고 창도 40k 로 고정한 탓에, 판정이 세 번째
    앵커에서 나온 종목은 '무관표만인데 (표 없음)'이라는 모순 출력이 됐다
    (#24 열거형의 재발). 감사의 모든 경로가 제품의 선택기 **하나**를 불러야
    한다.

### 실수 #82

82. **'없음'만 말하는 진단은 추측을 부른다**(2026-08-21 DATA_GO_KR 키):
    프로브가 "미설정"이라 했는데 VM 의 `.env` 에는 키 줄이 있었다 —
    `env_source` 가 '없음'까지만 말해 주니 그다음(파일을 못 찾았나 ·
    키가 없나 · 값이 비었나 · dotenv 미설치인가)을 사람이 짐작하게
    된다. 갈래를 말하는 `env_why` 를 두고 '없음'일 때만 붙여 찍는다.
    그리고 `.env` 폴백의 `except: pass` 를 로그로 바꿨다(#12). 값은
    절대 안 찍고 **길이**까지만 — 길이는 빈값·오타 판별에 필요하다.
    ⚠️ 부수: 그 사유를 적은 독스트링에 `KEY=` 가 들어가 시크릿 스캔이
    멀쩡한 코드를 물었다. `nosec` 로 덮지 말고 **문구를 바꿀 것**.

### 실수 #83

83. **어순이 반대인 형제 포맷은 이제 네 번째다**(2026-08-21 중국 수출
    종목별): 품목 파서 마커가 `N월 수출 중국` 인데 종목판은 `중국 수출`
    이라 관련성 필터를 통과 못 하고 **저장도 미매칭 알림도 없이** 드랍
    됐다 — 일본(08-16)·말레이시아(08-20)와 같은 사고. 새 나라의 종목판이
    뜨면 또 난다고 보는 게 맞다. 나쁜양파 소스 추가는 `badonion_sources.
    SOURCES` 1줄 + 모듈 1개가 전부이고 nav·재생성·백필은 전부 레지스트리
    에서 파생된다(그렇게 만들어 둔 덕에 이번엔 한 곳만 고쳤다).
    ⚠️ 같이 배운 것: 불릿(`- …`)을 **단어**로 가르면 안 된다. 코멘트가
    '매출'이라는 낱말을 품는 경우가 실재해(DELL "백로그의 매출 전환
    속도") 문장이 금액 칸에 앉는다 — **금액 토큰 유무**라는 구조로 가를 것.
    그리고 회사 간 값 누수 테스트는 **값이 적은 회사를 앞**에 둬야 한다.
    값이 많은 회사가 앞이면 구간 제한을 없애는 뮤테이션이 그대로 통과한다.

### 실수 #84

84. **같은 날 형제 방향이 오면 복제 대신 엔진을 나눠라**(2026-08-21 중국
    수출·수입 종목판): 수출 모듈을 머지한 **한 시간 뒤** "중국수입 7월
    기업도 있어. 수출건이랑 똑같이" 가 왔다. 마커 한 단어(`수출`↔`수입`)와
    금액 라벨만 다르고 문법·표·카드가 전부 같다 — 복제했으면 상관 계열
    처리·불릿 판정이 곧 갈라진다(실측: 복제로 만든 krs·jps·mys 가 이미
    조금씩 다르다). `cn_stock_flow` 공용 엔진 + 얇은 어댑터 2개로 갈랐고,
    레지스트리 입장에선 여전히 독립 소스 2개다(DB·페이지·라우팅 별개).
    ⚠️ 어댑터를 복사하면 **라벨이 수출로 남는다** — '수입인데 수출액'
    회귀를 반드시 둘 것(뮤테이션으로 실제 확인). 그리고 형제 페이지 링크는
    없으면 **비워라**: 억지로 걸면 404 다.

### 실수 #86

86. **파일 크기로 '비었다'를 판정하지 말 것**(2026-08-21 중국 종목판 오진):
    `cn_stock.db` 12288 바이트를 보고 "적재 실패"라고 보고했는데, 실제로는
    5행이 들어 있었다(SQLite 페이지 단위라 크기는 행 수를 안 말해 준다).
    같은 답변에서 `deploy/` 만 보고 "ingest 타이머가 없다"고도 단정했는데
    VM 엔 `trade-bot-dashboard-refresh` 가 5분마다 돌고 있었다 — **내가 볼
    수 있는 범위**를 전체로 착각한 것(실수 #12 '검증불가면 단정 금지'의
    재발). 둘 다 사용자가 명령을 한 번 더 돌려 준 덕에 드러났다.
    규칙: 상태를 물을 땐 **그 상태를 아는 쪽에 물어라** — 행 수는 `count(*)`,
    돌고 있는 유닛은 `systemctl`. 크기·파일 존재 같은 대리 지표로 단정 금지.

### 실수 #89

89. **레이아웃 상수를 계산식으로 바꾸면 리터럴을 읽던 회귀가 깨진다**
    (2026-08-21 FCF 단 추가): `H_CHART = ([\d.]+) if` 를 정규식으로 읽던
    테스트가, 높이가 조건부 합으로 바뀌자 "상수 이름이 바뀜"이라며 실패했다
    — 계약은 "차트가 타일보다 충분히 크다"이지 리터럴 대입이 아니다(#19).
    모듈 상수로 노출해 **값을 직접** 읽게 고쳤다. 이번 세션에만 같은 형태의
    소스-문자열 단언이 다섯 번 깨졌다(`combo((2.5, y`·`_PROBE_VER = 4`·
    `m.end() + dp._SCAN_WINDOW`·`best >= _MIN_SCORE`·이번 건) — **새 테스트에
    소스 문자열을 박기 전에 "이 표현이 바뀌어도 계약은 유지되나"를 먼저 물을 것**.
    ⚠️ 그리고 위 두 단의 높이는 `H_CHART` 가 아니라 **고정 상수**에서
    도출해야 한다 — H_CHART 에서 나누면 FCF 가 붙는 순간 위 두 단이 같이
    쪼그라든다(추가가 기존 화면을 바꾸면 안 된다).

### 실수 #90

90. **PNG 가독성은 '크기'와 '선명도' 두 축이고 손잡이가 다르다**
    (2026-08-21 성장동력 카드): 화면 CSS px = `pt/72 × 컨테이너폭 ÷ _FIG_W`
    라 **dpi 가 약분된다** — dpi 를 올려도 글자는 1px도 안 커지고 파일만
    무거워진다. 크기는 `_FIG_W`(좁힐수록 커짐), 선명도는 dpi 다.
    이번 건은 **선명도**가 원인이었다: 컨테이너 CSS 1100px 에 출력 1411px
    인데 사용자 캡처가 1801px(=고DPI) 이라 브라우저가 **확대**해 그렸다.
    dpi 144→216(2117px)으로 배율 2에서도 축소만 되게 했다.
    ⚠️ 크기를 같이 올리려면 절단폭과 한 쌍이다 — 8.5pt 로 30자는 카드 밖
    (VM 실측 100.2 vs 97.5)이라 **자르는 대신 두 줄로** 접었다. 옛 절단은
    LLM 이 쓴 근거를 화면에서 없애고 있었다(`…`).
    ⚠️ 그리고 샌드박스에서 한글 폭을 재려다 **DejaVu 두부**를 쟀다 —
    폰트가 없는 환경의 텍스트 실측은 무의미하다(실수 #25 의 재발).
    소스 주석에 남아 있던 VM 실측을 근거로 썼다.

### 실수 #91

91. **가드는 '재는 대상'을 틀리면 그냥 눈이 먼다**(2026-08-21 카드 잘림):
    "카드가 잘리나"를 **도화지**(`ylim`)로 쟀는데 도화지엔 +5.0 여유가 있어,
    높이 계산이 줄 수를 무시하는 뮤테이션이 **통과**했다. **상자 아래끝**
    (`2.5 + h`)으로 바꿔야 잡힌다(#47 계수 패턴 오류의 좌표판).
    ⚠️ 그러고도 한 번 더 통과했다 — 픽스처가 3항목이라 누락분(2.6)이 상자
    아래여백(6.55)에 흡수됐다. **정본 상한만큼** 넣고 전부 접히게 하자
    비로소 발화(#70c '실제로 깨지는 값까지 밀어 볼 것'). 뮤테이션이
    통과하면 순서대로 의심할 것: ① 그 테스트가 돌긴 했나(#68) ② 재는
    대상이 맞나 ③ 픽스처가 충분히 센가.

### 실수 #92

92. **'느리다'는 진단이 아니다 — 이미 고쳐 놓은 걸 또 고치려 들었다**
    (2026-08-21 enrich:KR): 19.1초를 보고 "9개 소스가 직렬"이라고 사용자에게
    말했는데, `_enrich_kr` 은 **2026-06-10에 이미 병렬화**돼 있었다(13블록
    ThreadPool). 같은 답변에서 수주잔고 파서를 "2종"이라 했는데 실제로는
    **10종**이었다. 둘 다 코드를 안 열고 말한 것이다(실수 #12).
    병렬이면 합이 아니라 **최대값 하나**가 벽시계다 — 그걸 짚으려면 task
    마다 이름이 있어야 하는데 없었다(#69). 계측을 심고 프로브가 내부
    분포를 내게 했다.
    ⚠️ 계측하며 진짜 결함이 나왔다: 풀이 8인데 task 가 12라 **두 물결**로
    돌아 벽시계가 `max(1차)+max(2차)` 였다. 풀 크기를 리터럴로 두면 task 를
    더할 때 조용히 물결이 생긴다 → `max_workers=len(tasks)` 로 고정.
    그리고 프로브의 '병렬최대'가 `kr:*` 를 안 걸러 **엉뚱한 항목**을 병목
    으로 보고할 뻔했다 — 판정을 순수 함수(`slowest_parallel`)로 빼서 값으로
    검증(#41).

### 실수 #93

93. **커버리지 숫자만으로 개선 여지를 말하지 말 것**(2026-08-21 수주잔고
    22%): 9/40 을 보고 "파서 형식이 부족하다"고 단정했는데, 그 22%가 원천
    부재(미공시)인지 파서 공백(형식미지원)인지 **알 수 있는 출력이 없었다**
    — 사유는 `_MISS_LOG` 에만 갔고 그마저 미공시류는 건너뛴다.
    `backlog_probe` 가 (값, 사유)를 반환하게 하고 프로브가 분포를 찍되
    **미공시류를 뺀 '개선 여지'** 를 따로 세게 했다. 숫자는 행동으로
    이어질 때만 쓸모가 있다.
    ⚠️ 함수를 (값)→(값,사유)로 바꾸자 **소스 문자열을 슬라이스하던 회귀
    2개**가 깨졌다 — 이번 세션 7·8번째다(#89 에 적은 그 패턴). 둘 다 스텁
    으로 태우는 동작 테스트로 교체했고, 그러자 '미스 기록 제거' 뮤테이션이
    비로소 잡혔다(옛 문자열 검사는 로직이 옮겨간 것만 알았지 기록 여부는
    한 번도 안 봤다).

### 실수 #95

95. **같은 함수의 캐시 버전을 세 번째로 안 올렸다**(2026-08-21 FCF):
    `get_normalized_financials` 는 7일 TTL 디스크 캐시(`qfinN_…`)를 쓰는데,
    CF 계정을 추가하고 **키를 안 올려** 최근 조회분이 CF 없는 옛 결과를
    그대로 서빙했다. 주석에 v4·v5 로 **같은 실패가 두 번** 적혀 있었는데도
    세 번째를 냈다 — 규율로는 못 막는다(실수 #18·#21b).
    ⚠️ 증상이 특이했다: **최근 기간만 ❌, 옛 기간은 ✅**(FY2023·FY2024·
    25.2Q 만 값). 두 종목에서 패턴이 **완전히 동일**해서 캐시가 범인임이
    드러났다 — 회사별로 갈리면 파서, 기간으로 갈리면 캐시다.
    대응 셋: (a) 키를 `_FIN_CACHE_VER` **상수 하나**에서 만든다(리터럴이면
    또 잊는다) (b) 파서가 내는 canonical 키 집합을 회귀가 고정 — 계정을
    더하면 테스트가 깨지고 고치려면 버전을 올려야 한다(#24 회피를 위해
    목록은 매핑에서 도출) (c) 프로브가 그 패턴을 **기계가 지목**하게 했다
    ("최근만 비었으면 캐시부터 의심").
    ⚠️ 같이 고친 것: 누적 dict 에 FCF 가 있으면 4분기 차분이 그걸 차분해
    남기는데, 같은 차분에서 구성요소가 `_src` 불일치로 None 이 될 수 있다
    — 화면엔 재료가 빈칸인데 FCF 만 숫자가 남는다(#33 검산 불일치).
    재료가 불완전하면 **남아 있던 FCF 도 지운다**.

### 실수 #96

96. **한 API 의 같은 필드가 표(sj_div)마다 의미가 다르다**(2026-08-21 분기
    FCF 가 누적): DART `thstrm_amount` 는 손익(IS)에선 '당기 3개월'인데
    현금흐름(CF)엔 3개월 개념이 없어 **누적**(연초~해당분기말)이다. 같은
    dict 에 담아 같이 다뤘더니 분기 FCF 가 통째로 누적으로 떴다 — 농심
    25.2Q 1,145 → 25.3Q 1,634 → 25.4Q 2,008 이고 **25.4Q 가 FY2025 와
    완전히 같았다**(SK 도 동일). 값이 다 '있어서' 신선도·재료 감사는 전부
    ✅ 였고, 화면은 "실적이 좋아지는 중"으로 읽혀 **틀린 줄도 모른다**.
    ⚠️ 캐시 버전(#95)을 고쳐 값이 **채워지자** 비로소 보였다 — 빈칸을
    채우는 fix 는 그다음 층의 오류를 드러내므로 채운 직후 값을 **검산**할 것.
    대응: (a) 계정 집합을 `_CUM_KEYS` 로 명시해 4분기 차분에서 빼고
    `_undo_cumulative_cf` 가 전 분기를 일괄 환산 (b) 직전 분기가 **바로 앞
    분기일 때만** 차분하고 아니면 비운다(#29 빈칸 > 틀린 라벨) (c) 창의
    가장 오래된 분기가 늘 빈칸이 되지 않게 **n+1 개**를 받아 기준으로 쓴다
    (#44a 경계값 요청 금지). 일반화: 한 응답에서 여러 표를 꺼낼 땐 필드
    의미가 표마다 같은지 **원천 문서로** 확인할 것 — "같은 필드니 같은
    의미"는 가정이다. 그리고 이런 오류는 **단조성 + 마지막분기≈연간**
    으로 기계가 잡는다(`bot.fcf.cumulative_smell`) — 시장마다 원천이
    다르므로(KR=DART · 그 외=yfinance) "여기서 고쳤으니 저기도" 대신 **잰다**.

### 실수 #97

97. **정렬의 판정 단위는 셀도 표도 아닌 '열'이다**(2026-08-21 디아이
    `주요 제품 및 서비스`): #74→#78 을 거치며 '전 셀 가운데'로 갔는데,
    품목처럼 **길이가 제각각인 긴 글** 열은 가운데로 두면 행마다 시작
    위치가 들쭉날쭉해 읽을 수 없다("이런식으로 정렬은 아니지 않아?").
    셀 내용으로 정하면 한 열 안에서 갈리고(#78), 표 하나로 정하면 긴 글
    열이 망가진다 — **열 단위**로 정하고 머리행도 그 열을 따른다.
    colspan 셀은 어느 한 열의 것이 아니므로 판정에서 빼고 가운데.
    같은 규칙의 세 번째 라운드 = 이런 건 규율이 아니라 판정 단위를
    바꿔야 끝난다.

### 실수 #99

99. **창을 안 맞춘 검산은 정상 데이터를 '어긋남'으로 오보한다**
    (2026-08-21 FCF 프로브): "최근 4분기 합 vs 최신 연간"으로 재서
    AAPL 38% · 7203.T 781% 를 ⚠️ 로 찍었다. 두 회사 다 결산월이 12월이
    아니라(9월·3월) 최근 4분기가 최신 연간과 **다른 기간**이었을 뿐이다
    — 창을 맞추자 7203.T 는 633,559−204,078−488,899+238,990 = 179,572 로
    연간과 **한 자리도 안 틀렸다**. 그 오보 때문에 "다른 나라도 누적일지
    모른다"고 보고할 뻔했다. 합을 비교할 땐 **두 창이 같은 기간인지**
    먼저 답하고, 못 맞추면 판정을 내지 말 것(#41 여유로 덮지 않기의 짝).
    부수 소득: 이 판정이 yfinance 분기 현금흐름은 **단일분기**임을 실측
    으로 확정했다 — 누적 오염은 DART(KR) 경로에만 있었다.

### 실수 #100

100. **차트 레이아웃은 '아래로도 뻗는다'를 알아야 한다**(2026-08-21 LG
    디스플레이): 기간 라벨을 기준선 바로 밑(y=170)에 **고정**해 둬서
    FCF·순이익이 음수인 분기마다 막대가 라벨을 덮었다. 막대는 위로만
    자란다는 가정이 좌표 리터럴에 박혀 있었던 것. 라벨 y 와 도화지 높이는
    **가장 깊은 음수 막대에서 파생**시킬 것 — 상수 두 개를 손으로 맞추면
    한쪽만 바뀐다(#38). 판정은 순수 함수로 빼서 값으로 고정(#41).

### 실수 #104

104. **느린 곳은 계측이 지목한 그 하나다 — 그리고 병렬화는 '루프를 안
    건드리는' 방식이 안전하다**(2026-08-21 `kr:dart.financials`):
    fsc 를 병렬로 갈라 21.3초→최대 6.5초로 줄이자 다음 병목이 드러났다 —
    `dart.financials` **중앙값 26.2초·최대 44.7초**. 원인은 파싱이 아니라
    DART 원자조회 ~20회를 직렬로 도는 것(분기 n+1 + 4분기마다 9개월누적
    보조 + CFS/OFS 프로브). 루프 자체를 병렬로 다시 쓰면 break·4분기 파생
    규칙이 조용히 바뀐다 → **같은 키를 미리 병렬로 받아 캐시에 넣고**
    본 루프는 그대로 뒀다(두 번째 호출은 디스크 캐시라 0초). 미리받기
    계획이 루프가 걷는 순서와 **같은지**를 회귀로 고정한다 — 다른 키를
    받으면 요청만 늘고 빨라지진 않는데 그것도 조용하다(#61).
    ⚠️ 동시성 검사는 **시간이 아니라 최대 동시 실행 수**로 잴 것. 그리고
    `>= 2` 로 두면 옆에서 도는 CFS/OFS 프로브 2개가 대신 만족시켜 미리받기를
    통째로 지우는 뮤테이션이 통과한다(실측, #75) — 창 크기만큼 요구할 것.

### 실수 #105

105. **감사가 파서와 다른 자리를 진단하면 '고칠 곳'을 잘못 짚는다**
    (2026-08-21 수주잔고 `(단위 : 사)`): 미수집 사유가 '단위없음 ·
    미지원단위 (단위 : 사)' 4건으로 나와 "단위를 더 지원하면 되겠네"로
    읽혔는데, `사`·`주`·`천개` 는 애초에 금액 단위가 아니고 **앞쪽 다른
    표**(협력사 수)의 캡션이었다. 파서들은 `finditer` 로 잔고 라벨 전
    출현을 훑는데 진단만 **첫 출현**을 봤다 — #80 의 재발이고, 이번엔
    문턱이 아니라 **범위**가 달랐다. 감사는 제품이 훑는 범위를 그대로
    훑을 것. 그리고 출현이 여럿이면 캡션을 **모아서** 말할 것(하나만
    말하면 원인을 잘못 지목한다).

### 실수 #107

107. **검산을 고쳤는데 커버리지가 그대로면 그 코드가 안 돈 것이다**
    (2026-08-21 수주잔고 재측정): 합계행 5값·4값을 부분열 항등식으로
    구제(#106)하고 다시 재니 **1/12 그대로**였다. 이유는 검산이 아니라
    그 **앞의 헤더 게이트** — `_parse_table` 은 잔고 라벨 앞 260자에
    시작잔고 라벨과 납품 라벨이 둘 다 있어야 표로 들어간다. 거기서 막히면
    검산 코드는 한 번도 안 돈다(#20 배선은 태워야 보인다).
    진단이 "합계행 5값" 이라고만 말해서 **검산 문제로 읽혔다** — 사유는
    파서가 **어느 관문에서** 막혔는지를 말해야 한다(헤더에 기초열 없음 /
    헤더에 납품열 없음 / 헤더는 통과·합계행 없음 / 헤더 통과·검산실패).
    같이 배운 것: 재측정이 사유 분포를 통째로 바꿔 놓았다(단위없음 6건 →
    0건, 전부 형식미지원). #105 의 범위 수정이 옳았다는 증거이자,
    **고친 뒤 다시 재지 않으면 무엇이 남았는지 모른다**는 증거다.

### 실수 #109

109. **범용 낱말을 라벨로 쓰면 '개선 여지' 숫자 자체가 거짓이 된다**
    (2026-08-21 수주잔고 `기말`): 미수집 8건을 "파서 개선 여지"로 보고했는데
    원문 발췌를 찍어 보니 **전부 수주와 무관한 표**였다 — 현금흐름표
    (`기말 현금및현금성자산`)·유형자산 증감(`기말장부가액`)·자기주식
    (`기말수량`)·채무보증(`기초 증감 기말`). `_BAL_LABELS` 의 `기말` 과
    `_OPEN_LABELS` 의 `기초` 는 DART 원문 어디에나 있다. 즉 그 종목들은
    **원천에 수주잔고 공시가 없는 것**이고, 고칠 게 없는 걸 고칠 것으로
    세어 다음 작업 목록이 통째로 틀렸다.
    대응: 범용 낱말로 잡힌 자리는 주변에 **수주 문맥**(수주·도급·계약잔액)이
    있어야 인정. 그리고 그 판정을 `_balance_matches` **공용 매처 하나**에
    두고 파서·진단이 같이 쓴다(한쪽만 좁히면 통계와 화면이 갈라진다, #105).
    회귀는 "라벨 목록을 직접 훑는 곳이 하나뿐인가"로 고정.
    ⚠️ 세 라운드가 걸렸다(#105 범위 → #107 관문 → #109 어휘). 매번 **원문
    발췌를 안 찍었기 때문**이다 — 사유 히스토그램은 '무엇이 많은가'까지만
    말하고 '그게 정말 그건가'는 원문만 답한다. 커버리지 진단은 처음부터
    **표본 원문을 같이 찍을 것**.

### 실수 #110

110. **한 요청을 빠르게 한 병렬화가 여러 요청에선 서로를 느리게 한다**
    (2026-08-21 "전보다 더 걸리는것 같아. 동시에 돌리는게 많아서 그런가?"):
    대시보드는 `ThreadingHTTPServer` 라 요청마다 스레드가 뜨는데, 거기에
    **요청마다 새 풀**을 만들면(#104 미리받기·fsc 일별 프로브·연간 3개년)
    바깥 원천으로 나가는 동시 요청이 그대로 곱해진다. 프로세스 전체에
    상한 하나(`bot.pool.map_bounded`, 기본 24)를 두는 게 맞다.
    ⚠️ **중첩 금지**: 공용 풀에서 도는 작업이 다시 공용 풀에 제출하고
    결과를 기다리면 슬롯끼리 기다려 **교착**한다. 공용 풀은 **말단 팬아웃
    전용**이고 `enrich:KR` 같은 상위 병렬은 자기 풀을 쓴다(회귀로 고정).
    ⚠️ 더 큰 잘못: 나는 **수집기**(`collect_stock_snapshot`)만 재 놓고
    "47초→10초" 라고 보고했는데, 사용자가 기다리는 건 `/api/chart` ·
    `/api/quote?full=1` **요청**이다 — 그 둘은 한 번도 안 재 봤다.
    재지 않은 것을 두고 빨라졌다고 말하면 안 된다(#79·#92 의 재발).
    `do_GET` 이 모든 요청의 소요시간을 `api-timing` 으로 남기게 했다.
    ⚠️ 그 회귀가 하마터면 눈이 멀 뻔했다 — **독스트링**에 `grep api-timing`
    이라고 적어 둔 탓에 로그 호출을 지우는 뮤테이션이 통과했다(#59b).

### 실수 #111

111. **커버리지가 낮은 게 파서 탓이라는 가정 자체가 틀릴 수 있다**
    (2026-08-21 수주잔고 최종): 원문 발췌를 붙이자 남은 '개선 여지 5건'
    중 셋이 **원문이 스스로 밝힌 미공시**였다 — 라온피플 "수주잔고는
    의미가 없다고 판단되어 기재하지 않습니다" · KINX "장기공급계약
    수주거래는 없습니다" · LG이노텍 "수주잔고 등 … 예측하고 관리하는 것은
    어려운 상황". 나머지 둘은 외화자산표·계약부채 주석(무관표)이었다.
    즉 **진짜 파서 개선 여지는 0** 이고, 8% 커버리지는 원천 부재다.
    일반화: 낮은 커버리지를 보면 '파서를 더 짜야겠다'로 가기 전에
    **표본 원문부터** 볼 것 — #109 와 같은 교훈을 한 라운드 만에 다시 썼다.
    (선언 문구는 회사마다 달라 어구를 늘려야 하지만, 그 정규식은 `diagnose`
    **분류 전용**이라 넓혀도 값이 죽지 않는다 — 파서는 그걸 안 본다.)

### 실수 #112

112. **한 계열로만 잡은 축은 다른 계열이 커지는 순간 폭주한다**
    (2026-08-21 USDE 수익성 추이): 막대 높이를 `abs(val)/max_val*120` 으로
    내면서 `max_val` 을 **매출 하나로만** 잡았다. 매출이 작고 손실·현금유출이
    큰 종목에서 비율이 수백 배가 되어 막대가 **수천 px** 로 뻗었고, 아래로
    뻗은 만큼 도화지도 같이 커졌다 — #100 에서 넣은 '가장 깊은 음수에서
    높이를 파생' 이 **증폭기**가 된 것이다. 축은 **그 그림에 그려지는 전
    계열**에서 정할 것. 그리고 파생 좌표에는 **상한**을 둘 것 — 스케일이
    또 틀려도 화면이 망가지느니 막대가 잘리는 쪽이 낫다.
    일반화: 파생값(#100 의 높이)을 넣을 때는 그 입력이 폭주할 수 있는지
    먼저 물을 것. 파생은 오류를 그대로 증폭한다.

### 실수 #113

113. **디스크 캐시는 '진행 중인 중복'을 못 막는다**(2026-08-21 `api-timing`
    실측): 같은 요청이 **같은 밀리초에 두 번** 들어오고 있었다 —
    `/api/quarterly USDE 10325ms` 와 `10327ms`, `/api/band 376300.KQ`
    2116/1982ms. 둘 다 바깥 원천을 각각 두드린다. 캐시는 **끝난 뒤에만**
    도와주므로 겹친 구간은 무방비다. 탭을 두 개 열어도 같은 일이 나므로
    막는 자리는 **서버**다(`bot.singleflight.once`) — 하나만 돌리고 결과를
    나눠 주되, 리더의 예외는 팔로워에게도 그대로 전달하고(한쪽만 성공한
    척하면 화면이 갈라진다) 리더가 걸릴 때를 대비해 대기 상한을 둔다.
    ⚠️ 그리고 이 계약의 테스트는 **겹치게 만들어야** 의미가 있다 — 즉시
    던지는 함수로 쓰면 세 스레드가 전부 리더가 되어 팔로워 경로가 한 번도
    안 타고, 그 경로를 망가뜨리는 뮤테이션이 통과한다(실측, #91c).
    같이 배운 것: 내가 최적화한 `enrich:KR`(6초)은 실측 목록에 **없었다**.
    실제 병목은 `/api/lookup_detail` 50초 · `/api/quarterly` 44초 ·
    `/api/chart` 39초다 — 재고 나서야 어디를 고칠지 알 수 있다(#110).

### 실수 #114

114. **감사가 실패하면 '마지막으로 본 것'이 남는다 — 그게 화면과 다른
    보고서일 수 있다**(2026-08-21 라온피플 300120): 제품표 원문을 찍게
    해 놓고 봤더니 화면은 **26.2Q** 인데 덤프는 **25.4Q** 였다. 생산 판정이
    끝내 실패하면 루프가 전 분기를 걷고 `markup` 이 **가장 오래된** 보고서로
    끝나기 때문이다. 그 상태로 값을 비교하면 "화면이 이상하다"를 엉뚱한
    원문으로 판정한다(#35 의 재발 — 이번엔 캐시도 문턱도 범위도 아닌
    **루프의 잔여 상태**가 원인). 감사가 무엇을 보고 말하는지 **출처를 같이
    찍을 것**(기준 분기·접수번호). 그리고 항목마다 성공 시점이 다르면
    **항목별로** 잡아 둘 것 — 공용 변수 하나를 나눠 쓰면 늦게 끝난 항목이
    앞 항목의 근거를 덮는다.

### 실수 #116

116. **장식용 데이터를 예산 없이 부르면 본 화면이 통째로 멈춘다**(2026-08-21
    차트 공시 마커): `/api/chart` 385초 중 `indicators` 가 380.451초인데 같은
    250봉의 순수 계산은 0.02초였다 — 전부 `fetch_disclosure_events` 의 바깥
    원천 I/O(DART list.json 페이지네이션 + 주요사항보고서 5종 + CN/JP/TW 제목
    번역)였고, 캐시가 **한 겹도 없었다**. 게다가 그 마커는 화면 **기본 OFF**
    다 — 아무도 안 보는 값 때문에 차트가 6분 넘게 멈춰 있었다. 대응 둘:
    (a) 12시간 디스크 캐시 (b) **예산**(8초) — 넘으면 이번 응답은 마커 없이
    내보내고 백그라운드가 캐시를 예열해 다음 요청이 곧바로 받는다.
    일반화: 본문이 아닌 값(마커·배지·요약)을 본 응답 경로에서 부를 땐
    **예산과 캐시를 같이** 달 것. 그리고 차트 payload 캐시(5분)가 있으니
    괜찮다고 보면 안 된다 — 캐시는 **끝난 뒤에만** 도와준다(#113).
    ⚠️ 캐시 키를 차트 기간마다 나누면 거의 안 맞는다(#61) — 비용은 창
    길이가 아니라 페이지 수가 정하므로 창은 시장별로 **고정**하고 호출부가
    보이는 구간으로 거른다. 빈 결과는 '원천에 없음'과 '원천 실패'를 구별
    못 하므로 **짧게만** 믿을 것(길게 믿으면 장애 한 번에 12시간 공백).
    ⚠️ 이 회귀를 sleep 으로 쓰면 단독으론 green 인데 전체 실행에선 red 다
    (실측). 예산 테스트는 시간이 아니라 **신호**(Event)로 잴 것. 그리고
    캐시 헬퍼는 호출 **시작 시점**에 묶이므로 스파이는 먼저 걸어야 한다.

### 실수 #117

117. **전역 dict 하나로 잰 단계 시간은 동시 요청에서 남의 값을 말한다**
    (2026-08-22 탭 3개): 사용자가 세 종목을 한꺼번에 열자 302430.KQ ·
    005880.KS · 294870.KS 수집이 같은 구간에 겹쳤는데, `_TIMING` 이 모듈
    전역 dict 하나라 `chart-timing` 한 줄이 **누구 것인지 알 수 없었다**.
    그 값으로 병목을 짚으면 엉뚱한 곳을 고친다(#35 의 계측판) — 옛
    `indicators=380.451s` 판독도 같은 위험을 안고 있었다. 스레드로컬은
    답이 아니다: `kr:*`·보조 6종은 **풀 워커 스레드**가 기록한다.
    **요청 키**(티커·차트키)로 가를 것(`bot/timing.Stages`) — 워커는 자기가
    무슨 종목을 재는지 안다. 그리고 로그를 **찍는 쪽과 재는 쪽이 같은 키
    생성 함수**를 써야 한다(리터럴을 손으로 적으면 갈려서 로그가 조용히
    사라진다 — 회귀를 AST 구조로 고정).
    ⚠️ 같이 배운 것: 이 세션에서만 **소스 문자열 단언이 아홉 번** 깨졌다
    (`_TIMING[f"kr:{name}"]` 등). 새 테스트에 소스 문자열을 박기 전에
    "이 표현이 바뀌어도 계약은 유지되나"를 먼저 물을 것(#19·#89).

### 실수 #118

118. **정렬 판정의 단위는 열 번호가 아니라 '슬롯'(시작열, span)이다**
    (2026-08-22 IPARK현대산업개발 294870.KS — 같은 증상 **네 번째**):
    `국내/해외` 하위열 때문에 품목 셀이 **전부 `colspan=2`** 였는데, 판정이
    `span != 1` 을 통째로 건너뛰어 그 열은 **한 칸도 안 세어지고** 기본값
    (가운데)으로 굳었다 — 긴 품목명이 행마다 들쭉날쭉. #78(셀→표) →
    #97(표→열) → #115(rowspan 열번호) → 여기. 단위를 고쳐도 **그 단위에서
    빠지는 케이스**가 남으면 같은 증상이 다시 난다.
    ⚠️ 그렇다고 걸친 셀을 전부 좌측으로 두면 `제품 및 상품 등 소 계
    (내부거래 조정 전)`(colspan=3) 같은 요약 라벨까지 좌측이 된다 —
    좌측정렬의 이유는 '같은 열에서 행마다 시작 위치가 어긋남'이므로
    **칸이 둘 이상인 슬롯에만** 적용한다(칸이 하나면 어긋날 상대가 없다).
    ⚠️ 그리고 화면을 못 보는 환경에서 이걸 특정한 방법: 스크린샷의 표
    **구조를 그대로 재구성**해 로컬에서 파서에 태웠다. 1차 재구성(품목이
    span=1)은 정상이 나왔고, 2차(품목이 전부 colspan)에서 재현됐다 —
    "화면이 이상하다"를 원문 없이 고치려 들지 말고 **구조 가설을 코드로
    태워** 가를 것(#12 추측보고 금지의 실행형).

### 실수 #119

119. **순수 CPU 작업이 한 프로세스 안에서 겹치면 남의 요청이 굶는다**
    (2026-08-22 `/api/quarterly` 288초): 계측이 지목한 건 I/O 가 아니었다 —
    `ind.basic`(순수 pandas)이 로컬 0.02초인데 VM 에서 **9.8초**,
    `ind.ichimoku+disparity` 가 **59.7초**였다. 같은 시각 `/api/quarterly`
    두 건이 288·213초로 돌며 **2.8M자 DART 원문을 정규식으로 훑고** 있었고,
    그게 GIL 을 붙잡아 옆 요청의 계산까지 세웠다. "느린 코드"를 찾으면
    안 보인다 — **누가 CPU 를 잡고 있나**를 물을 것.
    대응: `tables_rolling` 결과를 디스크 캐시(24h). 다운로드가 아니라
    **파싱**을 없애는 게 핵심이다(zip 바이트는 이미 캐시돼 있었다, #61
    "이 파라미터가 비용의 어느 단계를 줄이나").
    ⚠️ 캐시 키에 **파서 소스 지문**(모듈 sha1)을 넣었다 — 버전 상수를 손으로
    올리는 방식은 이 레포에서 **세 번** 실패했다(#18 아카이브 · #21b 파싱
    캐시 · #95 재무 캐시: v4·v5 실패를 주석에 적어 두고도 v6 을 잊었다).
    규율로 기억할 일을 **구조로** 옮길 것. 그리고 예외로 끝난 실행은
    캐시하지 말 것 — 원천 장애 한 번이 24시간 빈 표가 된다(#116 의 짝).

### 실수 #120

120. **첫 화면은 '기본 ON 인 것'만 계산해야 한다**(2026-08-22 종합 탭):
    사용자 "차트쪽 즉 종합탭은 그래도 다른것보다 빨리 나와야할것 같아.
    우선 첫화면이니까." VM 실측 CCJ `indicators=73.093s` 중
    `ind.ichimoku+disparity=59.73s` · `ind.events=3.276s` — **전부 화면
    기본 OFF** 다. 캔들·이평선·거래량 셋을 보려고 아무도 안 켠 계산을
    기다리고 있었다(#116 '장식용 값에 예산·캐시' 의 짝 — 이번엔 아예
    **첫 응답에서 빼는** 쪽). `?lite=1` 로 먼저 그리고 나머지는
    백그라운드로 받아 합친다.
    ⚠️ lite 는 **다른 payload** 다 — 캐시 파일·계측 키를 반드시 나눌 것.
    같은 파일에 섞으면 첫 화면이 lite 를 굽고 TTL 내내 오버레이를 켜도
    데이터가 없다. 그리고 아직 안 온 오버레이를 켰을 때 **왜 비었는지**
    화면이 말해야 한다('⏳ 보조지표 준비 중').
    ⚠️ 회귀에서 배운 것: `"loadRest(" in js` 는 **정의**에 걸려 호출을
    지우는 뮤테이션이 통과했다(실측) — 배선은 존재가 아니라 **호출**을
    세야 한다(정의 1 + 호출 1 = 최소 2). 그리고 이 세션에서 소스 문자열
    단언이 **열세 번** 깨졌다(캐시 키 정규식 3곳 · `if not for_storage:`
    등) — 순수 함수(`chart_cache_name`)로 빼서 값으로 볼 것(#19·#89).

### 실수 #122

122. **원천이 짧게 준 응답을 그대로 그리면 "가끔 이상한 차트"가 된다**
    (2026-08-22 두산테스나 131970.KS): 1년을 요청했는데 푸터가
    `25개 봉 · 2026-07-16 → 2026-08-21` — 같은 화면의 LG화학은 242개였다.
    야후는 심볼·시각에 따라 `start`/`end` 질의에 **앞부분이 잘린** 데이터를
    주고, 그때 **기간 키워드**(`period="1y"`)로 물으면 온전히 온다
    (2026-08-19 `^MOVE` 가 같은 증상이었는데 그때는 호출부 스위치만 만들고
    **차트 경로엔 안 걸었다** — 알고도 안 쓴 것이 재발의 원인).
    규칙: 원천 응답이 **요청한 범위에 크게 못 미치면** 다른 질의 방식으로
    한 번 더 묻고 **더 긴 쪽**을 쓴다. 판정은 봉 **개수**가 아니라 **날짜
    폭**으로(휴장·거래정지로 개수는 얼마든 적을 수 있다, #29). 그리고
    폴백은 **로그로 알릴 것** — 조용하면 "가끔 이상하다"로만 보인다(#42a).

### 실수 #123

123. **아는 것을 화면이 말하지 않으면 사용자가 물어야 한다**(2026-08-22
    LG화학 25.4Q "계정이 불일치한거 좀 봐줄수 있어?"): `_diff_quarter` 는
    **어느 계정끼리** 어긋났는지 이미 기록해 두는데(`_mismatched_accounts`,
    2026-08-18 CJ 때 바로 그 이유로 넣었다) 각주는 "DART 계정 불일치 가능"
    까지만 말했다. 그래서 이게 고칠 수 있는 건지(총액끼리 라벨만 다름)
    원천 한계인지(구성요소가 끼어듦) 사용자도 나도 못 갈랐다.
    수집해 둔 진단 정보는 **표시까지 배선**해야 의미가 있다(#43 의 짝).
    ⚠️ 같이 고친 것: 스냅샷 릴레이가 플래그 이름을 **열거**하고 있어
    `_mismatched_accounts` 가 조용히 빠지고 있었다 — 접두어로 훑는
    `relay_anomaly_fields` 로 바꿨다(#24 의 필드판).

### 실수 #124

124. **손으로 올리는 캐시 버전은 네 번째로 잊었다**(2026-08-22 LG화학
    각주): 각주에 계정쌍을 싣도록 고쳤는데(#123) 화면은 **옛 문구 그대로**
    였다 — PNG 캐시 키의 `_RENDER_VER = "v11"` 이 리터럴이라 bump 를 잊은
    것. #18(아카이브) · #21b(파싱 캐시) · #95(재무 캐시 — v4·v5 실패를
    주석에 적어 두고도 v6 을 잊었다) 에 이어 **네 번째**다. 같은 날 나는
    파서 캐시 두 곳(#1039·#1041)엔 소스 지문을 넣어 놓고 **렌더 캐시엔
    안 넣었다** — 규율은 이렇게 매번 진다.
    처방: 산출물 캐시 키에는 **그 산출물을 만드는 모듈의 소스 지문**을
    넣을 것(`_render_sig`). 재렌더 비용이 유계인지만 확인하면 된다
    (여기선 matplotlib 1회 ₩0, LLM 은 rcept_no 캐시라 재과금 없음).
    ⚠️ 회귀도 같이 바꿔야 한다 — `endswith(f"_{_RENDER_VER}.png")` 로
    재던 옛 테스트는 **손으로 bump 하는 규약으로 되돌아가도 통과**한다.

### 실수 #128

128. **직렬로 남은 구간은 '읽는 게 없으면' 겹칠 수 있다**(2026-08-22
    `/api/lookup_detail` 60~192초): 시장 enrichment 가 보조 6종 병렬 **뒤에
    직렬로** 돌고 있었고, 옛 주석이 그 사실을 적어 두고도 그대로 있었다.
    AST 로 확인하니 `_enrich_*` 는 **snap 에서 아무것도 읽지 않고 자기 시장
    키만 쓴다** — 별도 dict 에 받아 나중에 합치면 서로 기다릴 이유가 없다.
    겹치기의 **전제**(읽지 않음)를 회귀로 못박을 것 — 누가 읽기 시작하면
    그때 깨져야 한다. 그리고 합치는 자리는 `snap` **재바인딩(None strip) 뒤**
    여야 한다(앞이면 새 dict 에 안 실려 시장 데이터가 통째로 사라진다).
    ⚠️ 겹침 회귀를 **순서·시간**으로 쓰면 흔들린다(단독 green, 전체 실행
    red — 실측 2회). 양쪽이 서로가 도는 중임을 확인하는 **악수**(Event)로
    잴 것. "enrich 뒤에 뭔가 끝났다"류 단언은 **직렬이어도 통과**한다.
    ⚠️ 겹치기용 풀은 `shutdown(wait=False)` 를 **제출 직후**에 부를 것 —
    정리를 뒤에 두면 예외 경로에서 샌다(스레드 누수 회귀로 고정).
    ⚠️ 그리고 렌더처럼 **전역 락**으로 직렬화되는 구간은 '대기'와 '그리기'를
    나눠 재야 한다 — 합쳐 재면 남이 그리는 동안 기다린 걸 "그리기가 느리다"로
    오진한다(#92 의 계측판).

### 실수 #129

129. **값만 꺼내고 사유를 버리면 화면이 "없는 거야?"에 답을 못 한다**
    (2026-08-22 인텔리안테크 011200.KS 수주잔고): 26.2Q 하나만 뜨고 앞
    4분기가 비어 사용자가 물었다. `backlog_probe` 는 **왜** 못 냈는지 이미
    돌려주는데 얇은 래퍼 `backlog_for` 가 `[0]` 으로 값만 꺼내 던지고 있었다
    — #123 과 **같은 실수를 다른 함수에서** 반복한 것이다. 래퍼를 만들 땐
    "버리는 정보가 화면에 필요한가"를 먼저 물을 것.
    ⚠️ 그리고 각주가 사유를 **하나로 단정**하고 있었다("DART 가 원문을
    제공하지 않음") — 실제 사유는 분기마다 다르다(원문에 표 없음 / 형식
    미지원 / 명시적 미공시). 내 가정을 원천의 보장으로 쓰지 말 것(#50).

### 실수 #130

130. **스텁을 바꿨으면 되돌리는 이름도 바꿔라**(2026-08-22 회귀 8개 동시
    실패): `_fill_backlog` 의 내부 호출을 `backlog_for` → `backlog_probe`
    로 옮기며 옛 테스트의 스텁을 옮겼는데, `try/finally` 의 복원은
    `bl.backlog_for = orig` 그대로 두어 **스텁이 전역으로 샜다** — 뒤이은
    테스트 8개가 통째로 무너졌다(monkeypatch 가 아니라 손으로 대입한
    자리였다). 손대입 스텁은 **바꾼 그 이름**을 되돌릴 것, 그리고 가능하면
    `monkeypatch` 를 쓸 것.
    ⚠️ 같이 배운 것: 공용 풀의 **빈 슬롯에 기대는 동시성 단언은 전체 실행
    에서 오보한다**(실측 peak=1, cap=24 인데도). 배선 계약("남은 항목을 한
    번에 팬아웃에 넘긴다")으로 재고, 풀 자체의 동시성은 풀 테스트가 따로
    고정하게 할 것.

### 실수 #131

131. **"빈칸이 낫다"는 절반이다 — 왜 비었는지도 말해야 한다**(2026-08-22
    ASML "이거 맞는거야?" FCF 26.2Q 빈칸): 재료(OCF·CAPEX) 중 하나라도 없으면
    None 을 두는 건 옳다(CAPEX 없이 OCF 를 FCF 라 부르면 설비투자 큰 회사가
    부풀려진다). 그런데 화면이 **사유를 안 말해서** 사용자가 매번 물어야 했다
    — 같은 실수를 **세 번째** 반복했다(#123 계정 불일치 · #129 수주잔고 ·
    여기). 값을 비우는 코드를 쓸 때마다 **그 자리에서 사유를 같이 기록**할 것.
    ⚠️ 그리고 값 자체가 맞는지는 **감사 도구가 답하게** 할 것 — 샌드박스에선
    Yahoo 가 막혀 실물 대조가 불가능했다(추측 금지, #12). `fcf_audit` 은 그
    질문(재계산·교차출처·회계연도 정렬 분기합↔연간·누적냄새)을 위해 이미
    만들어 뒀다 — 물어보는 대신 돌리게 안내할 것.

### 실수 #135

135. **"매일 바뀌는 값"을 월 해상도 시계열의 마지막 점으로 보여주고 있었다**
    (2026-08-22 PER 밴드 요약, 사용자 "PER 은 주가에 따라 매일 바뀌잖아.
    그게 고려된거 맞지?"): 표의 마지막 행 주가는 EPS 기간에 붙은 **월봉**
    종가이고 KR 은 FnGuide 밴드를 **12시간 캐시**로 받는다 — 즉 화면의
    '최근 PER' 은 최대 한 달 낡은 값이었는데, 값이 다 '있어서' 아무 감사도
    안 걸렸다(#96 의 재발: 채워진 칸은 틀려도 조용하다). 시계열의 마지막
    점은 '현재'가 아니다 — **매일 바뀌는 파생값은 라이브 원천으로 다시
    만들고**, 못 받았으면 그렇게 밝힐 것(#43).
    ⚠️ 같이 지킨 것: PER 은 주가에 선형(PER = 주가 × k)인데 k 를 원천별로
    따로 적으면(비-KR 1÷TTM EPS · KR 최고배수÷밴드선) 두 벌이 되어 갈라진다
    — **표의 마지막 행**에서 `k = PER ÷ 주가` 로 만들면 현재 PER 이 정의상
    이력 행과 같은 기준이고 사용자가 눈으로 나눠 봐도 맞는다(#33·#38).
    ⚠️ 그리고 라이브 시세 검증에 `chart_data._validate_live_price` 의
    **일일밴드**(KR ±35%)를 그대로 쓰면 안 된다 — 기준이 월봉이라 정당한
    한 달 등락을 reject 한다. 가드의 밴드는 **기준값이 얼마나 낡았는지**에
    맞출 것(여기선 자릿수 사고만 거르는 0.2~5배).

### 실수 #136

136. **"한 번 더 물어본다"는 원천이 계속 같은 답을 주면 무력하다**
    (2026-08-22 인텍플러스 064290.KS — #122 의 재발): 1년을 요청했는데
    `25개 봉 · 07-16 → 08-21`. 08-22 에 넣은 **기간 키워드 재질의**는 실제로
    돌았고(스텁으로 호출 2회 확인) 야후가 **두 질의 모두** 잘라 주자 25봉을
    그대로 '1년' 라벨로 내보냈다. 우리에겐 네이버 일봉(키 불필요·차단 없음)이
    이미 있었는데 **야후가 빈 응답일 때만** 쓰고 있었다 — 잘렸지만 비지 않은
    응답이 그 폴백을 통째로 건너뛰게 했다. 규칙: 폴백 조건을 '실패'로 잡지
    말고 **'요구를 충족했나'**로 잡을 것(빈 응답은 미충족의 한 경우일 뿐이다).
    같은 방식으로 재질의도 '성공/실패'가 아니라 폭으로 판정한다.
    ⚠️ 그리고 폴백을 **자주 타게 만들면** 그 경로의 빈틈이 드러난다: 폴백
    payload 엔 라이브 현재가·52주 고저가가 안 붙어 오른쪽 패널이 조용히 비고,
    조기반환 지점에서 `decimals` 가 아직 바인딩되지 않아 클로저가
    UnboundLocalError 를 냈다(바깥 except 가 삼켜 **증상 없이** 폴백 품질만
    떨어졌다 — 회귀가 잡았다). 드문 경로를 상시 경로로 승격할 땐 그 경로가
    본 경로와 **같은 것을 채우는지** 먼저 확인할 것.
    ⚠️ 짝: 캡션이 출처를 `'Yahoo Finance'` 로 박아 두고 있어, 네이버로
    되돌아간 날에도 화면이 야후라고 말했다(#55). 폴백을 로그로만 알리면
    사용자는 영영 모른다(#42a) — payload 가 밝힌 원천을 화면이 따라야 한다.
    ⚠️ 뮤테이션 주의: 이 가드는 바깥(재질의 진입)·안쪽(폴백 진입) **둘이
    겹쳐** 있어 하나만 뒤집으면 다른 하나가 막는다. 둘 다 뒤집어야 발화하는
    것을 확인해야 테스트가 눈멀지 않았음을 안다(#91b '재는 대상이 맞나').

### 실수 #138

138. **산수가 전부 맞는데 값이 틀릴 수 있다 — 입력에 구멍이 있으면**
    (2026-08-22 MSFT PER 밴드, 사용자 "PER Band 가 좀 이상하지 않아? 밑에
    기간도 제대로 안나오고"): 이력 표 전 행이 `주가 ÷ TTM EPS = PER` ·
    `배수 × EPS = 적정가` · `현재가 × k = 현재 PER` 로 **완벽히 일관**했는데
    TTM EPS 자체가 15개월 합이었다. 원인은 EDGAR `companyconcept` 의 분기
    프레임이 **10-Q 에서만** 나온다는 것 — 회계연도 4분기는 10-Q 를 안 내고
    10-K 의 연간 수치에만 들어간다. MSFT(6월 결산)는 6월이 빠졌고, 12월
    결산이면 12월이 빠지므로 **미국 종목 전체**가 틀리고 있었다.
    사용자가 알아챈 단서는 값이 아니라 **기간의 간격**이었다(9→12→3→9월).
    교훈: 검산이 통과해도 **입력의 규칙성**(간격·개수·연속성)을 따로 볼 것 —
    파생값끼리의 일관성은 공통 입력이 틀리면 그대로 유지된다.
    대응 둘: (a) `연간 − 3분기 합` 으로 결산분기를 복원(DART 4분기와 같은
    규율) (b) 더 중요한 **구조적 방어** — TTM 은 **연속한 4분기일 때만**
    만든다. 복원에 실패해도 틀린 값 대신 빈칸이 된다(#29).
    검산법: **결산 시점 TTM == 연간 EPS** 여야 한다(실측 11.80·13.64 일치).
    ⚠️ 같이 고친 표시 결함 셋: 밴드는 전 구간(31개) 분포인데 바로 위 요약은
    5년(16개)이라 '5년 최저 22.20' 옆에 '최저 19.18' 이 놓였다 — 표마다
    **자기 창**을 밝히게 했다(#34). 이력 표는 31개 중 24개만 실으면서 말을
    안 했다(#45). 국내는 EPS/BPS 를 안 줘 분모 열 전체가 '—' 인 죽은 열이었다.
    ⚠️ 뮤테이션 4개가 통과했다 — 셋은 **옆 가드가 대신 막아서**(개수 가드를
    지우면 길이 가드가, 중복 가드를 지우면 개수 가드가 막는다), 하나는
    **네트워크가 필요한 배선**이라 단위테스트가 못 태워서. 그 가드만 무너지는
    픽스처로 바꾸고 배선은 AST 로 못박아야 발화한다(#91b).

### 실수 #139

139. **재무제표 통화 ≠ 거래 통화 — 배수를 만들 땐 매번 확인할 것**
    (2026-08-22 TSM PER 0.92x, 사용자 "PER 도 너무 낮고...제발 꼼꼼히 좀
    봐줘"): yfinance 가 주는 주당순이익이 **NT$327.35**(ADR 주당 = 보통주×5)
    인데 주가는 **US$302.33** 이라 그냥 나눠 0.92 가 나왔다(실제 ≈29).
    ADR(TSM·ASML·BABA…) 전반에 해당한다. 이 가드는 **동종비교표·분기실적에
    이미 있었는데**(`cur_mismatch` HARD GUARD) 새 모듈이 그걸 안 쓴 것 —
    새 배수 계산을 만들 때 "이 두 값이 같은 통화인가"를 먼저 답할 것.
    처방: 다르면 **그 시점 환율로 환산**한다(과거 PER 은 실제로 환율에
    의존했으므로 근사가 아니라 정의다 — 현재 환율 하나로 전 기간을 바꾸면
    #28 빈티지 오염). 환율을 못 받으면 **만들지 않는다**(#32).
    ⚠️ 야후 환율 심볼은 쌍에 따라 **한 방향만** 있다 — 정방향이 비면
    역방향을 받아 뒤집을 것.
    ⚠️ 2차 그물을 같이 둘 것: PER 중앙값이 1 미만이거나 500 초과면 단위·통화
    사고로 보고 거부한다(`implausible_reason`). 통화 가드가 1차지만 같은
    증상이 다른 경로로 또 온다(#54 대조 0건 금지의 값판).
    ⚠️ 뮤테이션 셋이 통과했다 — **픽스처가 눈멀어서**였다: (a) 헬퍼를 직접
    부르는 테스트는 배선 제거를 못 잡는다(#20) (b) `_monthly_closes` 를
    비우면 `for_ticker` 가 통화 블록 **전에** 반환해 스파이가 안 불린다
    (c) 밴드 5년 창은 **마지막 행** 기준이라 전 행이 5년 안에 몰린 픽스처
    에선 폴백 분기가 안 탄다. 뮤테이션이 통과하면 순서대로 의심할 것:
    ① 그 테스트가 돌긴 했나 ② 재는 대상이 맞나 ③ 픽스처가 충분히 센가(#91).
    ⚠️ 그리고 이 세션에서 `git checkout <file>` 로 미커밋 작업을 날렸다 —
    뮤테이션 복원은 **백업 파일**로만 할 것(`git checkout` 은 그날 작업 전체를
    HEAD 로 되돌린다).

### 실수 #141

141. **커버리지가 얇으면 '원천이 완제품을 주는지' 먼저 물을 것**
    (2026-08-22 TSMC 2330.TW 연 4점 밴드): yfinance 는 분기 손익을 4~5개,
    연간을 4개년만 준다 — 분기 TTM 은 1~2점이라 밴드 최소치(4점)를 못 넘고
    연간도 4점이라 '최고/최저'가 이름값을 못 했다. 그런데 레포에 이미 있던
    `finmind_client.fetch_per_pbr`(TaiwanStockPER)가 **일별 PER 을 완제품으로**
    준다 — 우리가 EPS 로 만들 필요가 없었다(월말 표본으로 4점 → 127점).
    재료를 모아 계산하기 전에 **원천이 그 값을 직접 주는지** 확인할 것(#134
    '완제품 원천이 없어 재료로 만든다'의 반대 사례 — 그때는 없었고 여기선
    있었다). 밴드 조립 규칙은 `assemble()` 단일 출처로 묶어 원천이 늘어도
    시장마다 정의가 갈리지 않게 했다(#38).
    ⚠️ 그 클라이언트의 캐시 키에 `days` 가 빠져 있었다 — 90일 조회가 먼저
    캐시를 채우면 3650일 조회가 90일치를 받아 간다(#61 의 반대 방향: 키를
    **덜** 나눠서 생긴 오염).
    ⚠️ 뮤테이션 하나가 통과했다: `for_ticker` 소스에 `tw_per_rows(` 가 있는지
    를 AST 로 봤는데, **게이트만 끄면 호출은 그대로 남는다**. 배선은 존재가
    아니라 **결과**(basis == "finmind")로 확인할 것(#120 '정의 1 + 호출 1' 의
    다음 단계 — 호출이 있어도 조건이 막으면 안 돈다).

### 실수 #143

143. **"원천이 안 준다"와 "내가 못 받는다"는 대조군으로만 갈린다**
    (2026-08-22 9984.T 일본 재무): yfinance 는 네트워크가 막히면 예외가
    아니라 **빈 프레임**을 돌려준다 — 샌드박스에서 9984.T 가 0열이길래
    "일본은 원천 미제공" 이라고 쓸 뻔했는데, **AAPL 도 0열**이었다(#86 의
    재발이지만 이번엔 파일 크기가 아니라 API 응답). 진단 도구에는 항상
    **대조군**을 넣고, 대조군이 죽으면 '미제공'이 아니라 **판정 불가**로
    찍을 것. 내가 만든 프로브가 그 함정을 그대로 갖고 있어 고쳤다.
    ⚠️ 그리고 그 프로브의 "제품 경로를 쓰는가" 회귀가 **예외 메시지 문자열**
    (`"per_band.for_ticker: 예외"`)에 걸려 뮤테이션이 통과했다 — 이름이
    소스에 있는지로 재지 말고 **AST 로 실제 호출**을 셀 것(#59b).
    ⚠️ 같이 고친 화면 결함: 밴드가 **아예 없을 때** 'PER 밴드 / PBR 밴드'
    제목만 남아 수집 실패로 읽혔다. 숨김 로직이 `draw()` 안에만 있어 데이터가
    없으면 아예 안 돌았다 — **빈 상태를 그리는 코드는 데이터가 없는 경로에도
    배선**해야 한다(#20 의 빈-상태판).

### 실수 #144

144. **2단계 로딩에서 '주소'를 2단계에만 실으면 1단계 화면이 통째로 죽는다**
    (2026-08-22 SIE.DE 밴드 탭에 원시 오류 `bad ticker`): `NOAH_TICKER` 는
    라이브 quote 뿐 아니라 **모든 지연 pane**(밴드·분기실적·기술지표)이 쓰는
    주소인데 `if (has_tabs and enrich)` 로 full 단계에만 방출했다. enrichment
    가 실패해 core 만 남으면 `tkr()` 이 빈 문자열이 되고 `/api/band?ticker=`
    가 400 을 돌려줬으며, 그 **서버 오류 문자열이 화면에 그대로** 떴다.
    티커는 core 에서도 아는 값이다 — 무거운 것만 뒤로 미루고 **식별자는 항상
    먼저** 실을 것. 그리고 클라이언트는 필수 인자가 없으면 **부르지 말고**
    사람 말로 상태를 적을 것(원시 API 오류 노출 금지, #43).
    ⚠️ 뮤테이션을 **엉뚱한 함수**에 걸어 한 번 통과했다 — 같은 이름의 블록이
    아카이브 렌더와 라이브 렌더 **두 곳**에 있었다(아카이브는 원래 정상).
    치환이 1건인지 세는 것만으론 부족하고 **어느 함수인지**를 봐야 한다.

### 실수 #146

146. **이상치를 '증상'으로 거르면 정당한 값까지 지운다 — 원인으로 걸러라**
    (2026-08-22 Yageo 2327.TW, 사용자 "최고PER 는 분기기준이 아니라 연도기준
    으로 설정되나?"): #142 에서 넣은 **IQR 3배 울타리**가 배수가 크다는 이유로
    걸러, 정당한 재평가 구간을 잘라 냈다 — 그 결과 **현재 PER(37.31)이 밴드
    최고(29.86)보다 높아졌다**. 밴드가 '지금'을 못 담으면 존재 이유가 없다.
    Yageo 의 EPS 는 오히려 최고치(중앙값의 1.3배)라 발산과 무관했다.
    판정을 **EPS 가 제 중앙값의 1/5 미만으로 무너졌는가**(발산의 진짜 원인)로
    바꿨다 — MKSI 1,073x 는 여전히 잡히고 Yageo 는 하나도 안 버린다.
    일반화: 가드를 넣을 땐 "내가 막으려는 게 원인인가 증상인가"를 먼저 답할
    것. 증상으로 막으면 그 증상을 정당하게 갖는 케이스가 같이 죽는다(#126
    '안전 가드를 동등 비교로 만들면 정당한 변형까지 막는다' 의 분포판).

### 실수 #147

147. **같은 병을 한 모듈에서 고치고 다른 모듈에 남겨 뒀다**(2026-08-22
    6488.TWO·6239.TW TTM): `per_band.ttm_eps_series` 에는 #138 로 **연속
    4분기 검사**를 넣었는데, `quarterly_infographic._ttm` 은 여전히 `qs[-4:]`
    를 그냥 더하고 있었다 — 원천에 25.3Q 가 없어 25.1Q·25.2Q·**25.4Q**·26.1Q
    를 합친 **5분기 합**을 'TTM' 이라 부르고 거기서 TTM PER·PSR 까지
    파생시켰다. 더 나쁜 건 화면이 그 결측을 **각주로 이미 말하고 있었다**는
    것이다(`missing_quarters`) — 탐지는 있는데 합산이 그걸 안 봤다.
    ⚠️ 한 화면에서 버그를 고치면 **같은 계산을 하는 다른 화면을 즉시 grep**
    할 것(#38 그대로) — 그리고 이미 있는 탐지 결과를 **소비하지 않는 코드**가
    있는지 볼 것. 판정은 `window_gaps` → `missing_quarters` 단일 출처로 묶었다.

### 실수 #148

148. **"원천이 안 준다"고 결론 내기 전에 '우리가 버린 건 아닌가'를 볼 것**
    (2026-08-22 JP 밴드, 프로브 v2 실측): 6758.T(Sony)는 yfinance 연간이
    **5열**인데 스냅샷이 `max_periods=4` 로 잘라 양수 EPS 가 3개뿐이었고,
    밴드 최소치(4점)를 못 넘어 화면이 비었다 — **원천 부족이 아니라 우리가
    버린 것**이었다. 그 4는 근거 주석도 없었고 `_df_to_rows` 기본값은 5였다.
    파이프라인은 원천 → 수집 → 정규화 → 렌더의 **모든 단계가 값을 줄일 수
    있다**. "없다"를 보고하기 전에 각 단계에서 몇 개가 남는지 세어 볼 것
    (프로브가 원시 열 수와 스냅샷 개수를 **나란히** 찍게 한 이유다).
    ⚠️ 같은 실행에서 확정된 것: 9984.T 분기는 2025-03-31 이 빠져 연속 4분기가
    아니고(#138 가드가 정상 작동), 7203.T 는 야후가 분기 EPS 를 5열 중 2개만
    채워 준다. **원천 결측·우리 절단·가드 작동은 서로 다른 원인**이고 화면에
    같은 '없음'으로 보이므로, 진단은 단계별 개수를 보여야 한다.

### 실수 #149

149. **'없음'은 한 단어인데 원인은 셋이다 — 진단은 단계별로 세야 한다**
    (2026-08-22 HK 0700/0522/0002.HK 분기실적): 화면의 '원천 미제공' 과
    '분기 재무 데이터 없음' 이 같은 말처럼 보이지만 갈래가 셋이다 —
    (a) 원천이 **열 자체를** 안 줌 (b) 열은 있는데 **그 항목**(Total Revenue
    등)이 없음 (c) 열·항목은 있는데 **우리 매핑**이 못 잡음. 열 수만 세는
    프로브로는 (b)(c)를 못 가른다. **항목별 채움 개수**를 찍고, 화면이 쓰는
    변환 함수(`series_from_yfinance`)를 그대로 태워야 셋이 갈린다.
    ⚠️ 프로브 관찰 목록이 화면 매핑(`_ITEM_CANDIDATES`)과 갈라지면 진단이
    엉뚱해진다 — 회귀로 "화면이 매핑하는 이름은 전부 프로브 관찰 목록에
    있는가"를 고정했다(#24 열거형이 갈라지는 것을 테스트가 잡게).
    ⚠️ JP 전용이던 프로브를 전 시장용으로 넓히며 **대안 원천 섹션을 시장으로
    게이트**했다 — HK 종목 출력에 EDINET 줄이 찍히면 그 자체가 거짓말이다(#34).
    이름도 `jp_fundamentals_probe` → `fundamentals_probe` 로 바꿨다(배너 문구
    포함 — 이름과 내용이 어긋나면 출력이 거짓말한다).

### 실수 #150

150. **이미 부르고 있던 API 가 이력을 통째로 주고 있었다**(2026-08-22 CN
    A주 PER 밴드): 스크리너가 쓰는 `akshare.stock_a_indicator_lg` 는 **일별
    PE/PB/PS 이력 전체**를 돌려주는데, `get_valuation` 이 `df.iloc[-1]` 로
    **마지막 한 줄만** 쓰고 나머지를 버리고 있었다 — 대만 FinMind 와 같은
    완제품 원천이 이미 배선돼 있었던 것이다. 새 원천을 찾기 전에 **이미 부르는
    호출이 무엇을 더 주는지** 먼저 볼 것(#141 의 다음 단계 — 그건 '원천이
    완제품을 주나', 이건 '우리가 그걸 다 쓰고 있나').
    ⚠️ 홍콩은 같은 함수의 커버리지 밖이라 **적용하지 않고 프로브에 실측
    섹션**을 뒀다(설치본에 어떤 함수가 있는지 `hasattr` 로 훑는다) — 이름을
    추측해 파서를 짜는 건 이 레포에서 반복 실패한 방식이다.
    ⚠️ 그리고 이 리팩터로 옛 회귀가 또 깨졌다(`"tw_per_rows(" in seg` — 디스패치
    테이블로 바꾸니 괄호가 사라졌다). **이 세션에서 소스 문자열 단언이 열
    번째**다(#19·#89·#117). 새 테스트에 소스 문자열을 박기 전에 "이 표현이
    바뀌어도 계약은 유지되나"를 먼저 물을 것.

### 실수 #151

151. **`__init__.py` 에 이름이 보인다고 그 함수가 있는 건 아니다 — 그리고 죽은
    이름 하나가 두 기능을 함께 재운다**(2026-08-22, #150 을 배포한 **바로 다음
    턴**에 사용자 프로브가 뒤집었다): 나는 #150 에서 "이미 부르고 있던 API 가
    이력을 다 준다"고 배포하고 사용자에게 "중국 지원됨"이라고 말했다. VM 실측은
    `module 'akshare' has no attribute 'stock_a_indicator_lg'` 였다 — 그 이름은
    설치본 v1.18.62 의 `__init__.py` 에 **changelog 문자열로만** 남아 있어
    `grep` 은 통과하고 `import` 는 실패한다(#25 '능력은 이름이 아니라 실측'의
    라이브러리판). 더 나쁜 건 그 이름에 **두 기능**이 걸려 있었다는 것이다 —
    새로 만든 PER 밴드뿐 아니라 **스크리너의 CN PER/PBR 폴백(`get_valuation`)도
    이미 죽어 있었고**, 아무도 알려주지 않았다(#42a). 교훈 셋:
    (a) 외부 라이브러리 함수를 쓸 땐 **호출 가능한지**(`hasattr`/실호출)로 재고,
        소스 grep 이나 문서로 판정하지 말 것. 배포 전에 **그 경로가 실제로
        실행됐나**를 먼저 답할 것(#79).
    (b) 라이브러리 이름에 기대는 대신 **원천 API 를 직접** 부르면 버전 드리프트가
        사라진다(바이두 股市通 → 래퍼는 폴백으로만). 그러자 홍콩까지 같은 코드로
        커버돼 야후가 HK 손익을 반기로만 주는 문제(#149)가 같이 풀렸다.
    (c) 사용자에게 "된다"고 말하기 전에 **실측 출력**을 볼 것 — 배선을 넣은 것과
        동작하는 것은 다르다(#20 의 외부의존판).
    ⚠️ 같은 턴에 소스 문자열 단언이 **또 세 개** 깨졌다(`"·자산·"`·
    `"PPI·CPI·유동성"`·`"<b>분기실적</b> 탭"`) — Help 문구를 다듬자 구분자에
    공백이 붙은 것뿐인데 멀쩡한 코드를 틀렸다고 했다. 열거를 **그룹 규칙**으로
    바꿨다(차트보드 그룹 안에 그 보드들이 있는가, #31).

### 실수 #152

152. **회사별 검색 API 가 없는 원천의 탐색은 본 응답 경로에 두지 말 것**
    (2026-08-22 EDINET): 일본 유가증권보고서를 찾으려면 일별 목록을 최대 430일
    훑어야 한다(회사 검색 API 가 없다) — 콜드 캐시면 수백 HTTP 라 밴드 탭이
    통째로 멈춘다. 그래서 캐시가 없으면 **빈 리스트를 즉시 주고**(호출부는
    yfinance 로 폴백) 백그라운드가 데운다(#116 그대로). 대신 비용이 유계인
    이유를 코드가 말해야 한다 — 여기선 **문서 한 부에 5기**가 들어 있어
    (「主要な経営指標等の推移」) 두 부면 10년이고, 일별 목록은 전 종목 공용이라
    두 번째 JP 종목부터 거의 공짜다.
    ⚠️ 빈 결과는 **캐시하지 않는다** — 원천 장애 한 번이 한 달 빈 표가 된다.
    ⚠️ EDINET CSV(`type=5`)는 **UTF-16 LE** 다. UTF-8 로 가정하면 전 행이 조용히
    깨진다 — 못 읽으면 빈 리스트가 아니라 **예외**를 올려 실패를 드러낸다.
    ⚠️ 일본은 2024년에 四半期報告書(140)를 폐지하고 半期報告書(160)로 바꿨다 —
    연도마다 주기가 다르므로 **분기 계열은 이 원천에서 만들지 않는다**(섞인
    주기를 'TTM' 이라 부르면 #147 재발). 연차만 낸다.

### 실수 #153

153. **분기 프레임이 없는 제출사가 있다 — '커버리지 없음'이 아니다**(2026-08-22
    NVMI/Nova Ltd): 화면이 관측 **4개 · 최근 3.0년**짜리 밴드를 그리고 있었다.
    원인은 EDGAR 커버리지 부재가 아니라 **20-F 제출사(외국 사모발행사)는 10-Q 를
    안 내서 분기 프레임이 통째로 없다**는 것 — 우리 US 경로는 `quarterly` 만 보고
    비면 곧장 yfinance 연간 4점으로 떨어졌다. EDGAR 는 **연간**을 10년 넘게 준다.
    이미 `eps_history` 가 `annual` 을 같이 돌려주고 있었는데 **호출부가 안 썼다**
    (#150 '우리가 그걸 다 쓰고 있나'의 재발). 프로브도 분기만 세고 있어 그 종목이
    '커버리지 없음'으로 보였다 — **원천이 주는 형태별로 따로 셀 것**(#149).

### 실수 #155

155. **필드가 따옴표로 감싸져 오면 컬럼 키가 통째로 어긋난다**(2026-08-22 EDINET
    CSV): 프로브가 `③ CSV 행: 2182행` 을 받아 놓고 `④ 아는 요소 매칭: 0종`
    이었다. 원인은 헤더에 그대로 찍혀 있었다 — `['"要素ID"', '"項目名"', …]`.
    EDINET CSV 는 **모든 필드를 큰따옴표로 감싸는데** 내가 탭으로만 쪼개
    키가 `"要素ID"` 가 됐고 `row.get("要素ID")` 가 전부 None 이었다. 구분자를
    직접 쪼개지 말고 `csv` 모듈에 맡길 것(따옴표 안의 탭·줄바꿈까지 처리한다).
    ⚠️ **픽스처가 원문 형식이 아니면 이 버그를 영영 못 잡는다** — 내 테스트는
    따옴표 없는 CSV 를 만들어 8개가 전부 green 이었다(#59a '뮤테이션이 통과하면
    픽스처부터 의심'의 앞 단계: 통과한 게 아니라 **틀린 것을 재현조차 안 했다**).
    픽스처는 원천이 실제로 보내는 바이트를 흉내낼 것.
    ⚠️ 그리고 진단이 "0종"이라고만 말해 **원천 부재처럼 읽혔다** — 매칭이 0이면
    원문 표본을 그대로 찍게 했다(#54 대조 0건은 통과가 아니라 실패 · #109).
    ✅ 같은 실행에서 확인된 것: #154 의 1년 창 탐색은 통했다(2건 15.4초), 그리고
    20-F 폴백도 통했다(NVMI `basis=edgar-a` 관측 4개 → **10개**).

### 실수 #156

156. **후보 목록에 넣기 전에 "그 항목이 정말 그 뜻인가"를 답할 것**(2026-08-22
    도요타 매출 4.2조엔): `OrdinaryIncomeLossSummaryOfBusinessResults`(経常利益)
    를 매출 후보에 넣었더니 도요타 매출이 **4.2조엔**으로 찍혔다(실제 ~48조).
    経常利益은 **이익 항목**이다. 게다가 같은 키에 후보를 여럿 두면서 우선순위를
    안 정해 두면 **파일에 나중에 오는 쪽이 이겨** 문서마다 값이 갈린다 — 후보
    목록은 순서가 곧 우선순위여야 하고 코드가 그걸 지켜야 한다.
    ⚠️ 같은 문서에서 **連結(IFRS)과 個別(JP GAAP)이 나란히** 온다. 提出会社
    블록은 정의가 다른 계열이라 한 행에 섞으면 매출·이익의 뜻이 갈린다(#32) —
    連結이 있으면 連結만 쓰고 그 항목에 連結이 없으면 **비운다**. 판정은
    컨텍스트 ID 접미 추측이 아니라 원천이 주는 `連結・個別` **컬럼**으로.
    ⚠️ 그리고 실제 EPS 요소는 `…EarningsLossPerShare…`(중간에 **Loss**)인데
    내 매핑엔 그게 빠져 EPS 가 0개였다 — **픽스처를 내가 지어낸 ID 로 만들면
    매핑이 틀려도 전부 green** 이다(#155 의 요소 ID 판). 픽스처는 프로브가 찍은
    원문 ID 를 복사해 올 것. 뮤테이션 2건이 픽스처가 눈이 멀어 통과했다(#91c).
    ⚠️ 진단 목록을 25종에서 **자른 탓에** IFRS 매출 ID 가 '외 2종' 안에 숨어
    한 라운드를 더 썼다 — 매핑을 넓히는 근거가 되는 목록은 자르지 말 것.

### 실수 #160

160. **보조 데이터를 별도 호출로 받으면 조용히 비고, 주 계산이 통째로 틀린다**
    (2026-08-22 LRCX 분할 환산): #158 을 고쳐 배포하고 "고쳤다"고 말했는데,
    감사 실측은 **여전히 14.3배** 튀었다. 원인은 `yf.Ticker(t).splits` 라는
    **두 번째 호출**이 빈 리스트를 돌려준 것 — 실패가 로그 debug 로만 남아
    환산이 한 번도 안 돌았다. `auto_adjust=False` 응답은 `Close` 와
    `Stock Splits` 를 **같이** 주므로 한 번에 받으면 두 기준이 정의상 어긋날 수
    없다. 규칙: 값 A 를 값 B 의 기준에 맞추는 코드는 **A 와 B 를 같은 응답에서**
    받을 것. (#79 '그 경로가 실제로 실행됐나'의 재발 — 배포 전에 실행 증거를
    안 봤다.)
    ⚠️ 그리고 가드가 **표를 통째로 비웠다** — LRCX·KLAC 이 빈 화면이 됐고
    그건 사용자에게 '수집 실패'로 보인다. 어긋난 건 경계 **이전** 구간이므로
    거기까지만 잘라내고 최근 구간은 보여줄 것(#29 '빈칸이 낫다'는 **값**에
    적용되지 **계열 전체**에 적용되는 게 아니다). 잘랐으면 말할 것(#43),
    잘라서 점이 모자라면 "이력 부족"이 아니라 **잘라낸 사유**를 말할 것(#131).
    ⚠️ 그리고 임계값 4배가 **정당한 성장까지 막았다**(NVMI 2016→2017 연간 EPS
    4.7배는 실적이다, #146). 한때 '관측 배수가 분할비율(2·3·10…)에 가까운가'로
    가르려 했는데 그건 **추측**이다 — 분할과 실적 변동이 곱해져 관측값은 정수가
    아니다(LRCX 실측 9.9·14.3인데 실제 분할은 10:1). 원인을 단정하지 말고
    **크기**로만 자르고 사유도 "기준이 갈릴 수 있습니다"로 적을 것.

### 실수 #161

161. **빈 목록을 영구 캐시하면 그 날은 영영 비어 보인다**(2026-08-22 EDINET
    소니): `_fetch_day` 가 "과거 날짜는 안 변한다"는 전제로 빈 결과까지 영원히
    믿었다. API 가 한 번 빈 응답을 주면 그 날의 문서는 영원히 없는 것이 되고,
    6758.T 가 201일을 훑고도 유가증권보고서 0건이었다(#119 의 EDINET 판).
    휴일은 정상적으로 비므로 **빈 결과는 짧게만** 믿는다.
    ⚠️ 진단도 갈라야 한다 — '빈 날 72일'은 주말 수와 비슷해 정상인지 이상인지
    알 수 없다. **평일**이 비었는지를 따로 세야 원천 오류·캐시 오염이 보인다.

### 실수 #162

162. **한 사건이 두 봉에 실려 오면 보정이 두 번 걸린다**(2026-08-22 AAPL
    0.74): 월봉 응답의 `Stock Splits` 가 4:1 분할을 **두 봉**에 실어 EPS 를
    4로 두 번 나눴다 — as-reported 11.91 이 2.98 이 아니라 **0.74** 가 됐고,
    LRCX 는 10:1 이 100 이 됐다. 과다적용은 미적용과 **똑같이 급변을 남기는데
    방향만 반대**라 눈으로는 구별이 안 되고, 내 가드는 그걸 '분할 미조정'으로
    읽어 멀쩡한 이력을 잘라냈다(LRCX 관측 4개). 처방 둘:
    (a) 같은 비율이 짧은 간격으로 두 번 나오면 **같은 사건**으로 묶는다.
    (b) 더 중요한 건 **결과를 재는 것** — 보정 뒤 인접 급변이 오히려 커지면
        되돌린다. 잘 맞은 보정은 반드시 급변을 줄인다. 원인(중복인가 누락인가)을
        추측하는 대신 **효과로 판정**하면 새로운 원인에도 자동으로 옳다.

### 실수 #165

165. **원천이 무엇을 쓰는지는 재서 말해야 한다 — 라벨을 추측으로 붙이면
    화면이 거짓말한다**(2026-08-22 KR 밴드 분모): 사용자가 "혹시 분기단위로
    하는 게 맞지 않을까? 실제 FnGuide 밴드차트는 어떻게 하는지 보고 리뷰해줘"
    라고 물어 화면 값으로 되짚었더니 EPS 가 **매달 +81~82 로 완벽히 선형**
    이었다(분기 확정 실적이면 3개월마다 계단이어야 한다). 즉 원천 밴드선의
    분모는 분기 확정치가 아니라 매달 갱신되는 값이다.
    ⚠️ 그런데 나는 **바로 전 라운드**(#164)에 근거 없이 "분기 실적 기준"
    이라고 라벨을 박았다 — 사용자 질문의 표현을 그대로 사실로 옮긴 것이다.
    같은 커밋에서 화면 문구를 고치면서 그 문구가 맞는지는 안 쟀다(#55 의
    재발이자 #12 추측보고 금지 위반).
    대응: 판정을 순수 함수(`per_band.eps_cadence`)로 두고 **화면 라벨·분모
    이름·감사 축이 전부 그 측정 결과에서 파생**되게 했다. 분모 이름도
    'TTM EPS' 라고 우기지 않는다 — KR 은 배수를 원천 밴드선에서 되뽑으므로
    분모가 무엇인지는 원천이 정한다.
    ⚠️ 그리고 이 라벨 테스트가 처음엔 **헬퍼만 직접 불러** 배선을 떼는
    뮤테이션 3건을 놓쳤다(#20) — payload·렌더·감사 축을 각각 결과로 확인해야
    발화한다. 부분문자열 단언도 사유 설명("분기 확정치가 **아니라**")에 걸려
    한 번 오작동했다 — **주장하는 라벨**(괄호 안)을 집을 것(#65).

### 실수 #166

166. **가드는 자기가 적용될 수 있는 자리에만 걸어야 한다**(2026-08-22 전 시장
    감사 첫 실행): 분할 기준 가드를 만들어 놓고 **적용 불가능한 경로에도**
    돌려 멀쩡한 종목을 죽였다. 한 번의 전 시장 스윕이 넷을 한꺼번에 드러냈다.
    (a) **정렬을 안 해서 '인접'이 인접이 아니었다** — 000660.KS 가
        `2024-12-31 → 2022-12-31` 로 2년을 건너뛴 비교에 걸려 표가 통째로
        비었다. 그리고 적자기(EPS≤0)를 걸러내면 그 자리에서 **인접을 끊어야**
        한다 — 안 끊으면 '무너졌다 회복'이 분할 불일치로 읽힌다.
    (b) **원천이 PER 을 직접 주는 경로**(FinMind·바이두·FnGuide)에서는 EPS 가
        우리가 나눠 만든 값이라 급변이 있어도 실적이다 — 0002.HK 가 그 이유로
        유일한 ❌ 였다. 분할 기준 불일치는 **우리가 나누는 자리에만** 성립한다.
    (c) **잘라내기는 '모를 때'의 안전망**이다 — 가격 응답에 `Stock Splits` 가
        같이 온 날은 분할 여부를 **아는** 것이므로(빈 리스트 = 분할 없음)
        남은 급변은 실적이다. 알면서 자르면 정당한 이력을 버린다.
    (d) **같은 종목의 두 계열이 다른 기준으로 끝날 수 있다** — EDGAR 분기는
        후속 보고서의 분할 소급조정분이 오는데(최신 접수분 채택) 연간은
        as-reported 라, AAPL 이 `TTM 11.87 vs 연간 2.98` 이 됐다. 그걸
        '분기 복원이 깨졌다'고 말하면 **거짓 사유**다 — 기준이 다르면 대조
        자체를 하지 않는다(판정 불가가 틀린 사유보다 낫다).
    ✅ 같은 실행에서 확인된 것: 사용자가 네이버 밴드차트(이오테크닉스)와 우리
    화면을 나란히 붙여 줬는데 **PER 10.7·26.7·42.6·58.6 · PBR 1.5·3.1·4.7·6.3
    네 배수가 전부 일치**했다 — 같은 원천(FnGuide)을 그대로 읽고 있다는 뜻이다.
    화면끼리 대조하면 외부 자료 없이도 판정할 수 있다(#51).

### 실수 #167

167. **복원한 값은 형제와 같은 급인지 재라 — 안 그러면 한 칸이 네 시점을
    오염시킨다**(2026-08-22 전 시장 감사 ❌ 3건이 전부 **회계연도말**):
    LRCX 2023-06-25 10.8배 · KLAC 2024-06-30 9.4배 · KLAC 2017-06-30
    결산검산. 결산분기는 10-Q 가 없어 `연간 − 3분기` 로 복원하는데, EDGAR
    **분기**는 후속 보고서의 분할 소급조정분이 오고(최신 접수분 채택)
    **연간**은 as-reported 라 두 계열의 스케일이 갈릴 수 있다 — 그걸 빼면
    복원값이 쓰레기가 된다(KLAC: 2.03 − 14.12 = **-12.09**). 그 한 분기가
    TTM 4개 시점을 연달아 오염시켜 톱니가 됐다(#159 의 진짜 원인).
    스케일이 갈렸는지 직접 알 방법은 없다 — 대신 **결과를 잰다**: 복원값이
    형제 분기 평균의 3배를 넘거나, 형제가 전부 양수인데 음수면 안 만든다.
    일반화: 다른 값에서 **빼서 만든 값**은 반드시 형제와 크기를 대조할 것.
    ⚠️ 같이 배운 것: 분위수를 **선형보간**으로 잡으면 중상·중하가 아무
    시점에도 없던 값이 된다 — 사용자가 "그 배수가 언제였나"를 물으면 답할 수
    없고, '관측 분포'라는 라벨과도 어긋난다. nearest-rank 로 바꿔 네 배수가
    전부 **실재한 관측**이 되게 했다. 붙일 시점이 없으면 **비운다**(가장
    가까운 걸 붙이면 우리가 지어낸 시점이다, #32).

### 실수 #169

169. **감사가 판정을 재계산하면 제품과 다른 기준선을 비교한다**(2026-08-22
    KLAC ❌ 결산검산): 제품은 분할 환산을 **되돌렸는데**(효과가 나빠져서, #162)
    감사는 연간 대조본을 따로 `adjust_eps_for_splits` 로 만들어 대조해, 제품이
    폐기하지도 않은 경로를 ❌ 로 찍었다 — #35 를 내 도구에서 또 어긴 것이다.
    제품이 `fiscal_check` 로 **자기 판정을 payload 에 싣고** 감사는 읽기만 한다.
    그리고 판정의 뜻도 갈랐다: 어긋남을 감지해 **분기 경로를 폐기했으면 ✅**,
    어긋났다고 해 놓고 그 경로를 화면에 실었으면 ❌(그게 배선 결함이다).

### 실수 #171

171. **'없는 게 맞다'와 '안 붙인 것'은 다르다 — 근사면 근사라고 밝히고 주라**
    (2026-08-23 KR 밴드 '그 시점' 3칸이 —): #167 에서 "가장 가까운 걸 붙이면
    우리가 지어낸 시점"이라며 정확일치만 인정했는데, KR 은 배수를 **원천이**
    주므로 우리 월말 관측과 겹칠 이유가 없어 최고·중상·중하가 **영구 빈칸**이
    됐다. 지어내기와 침묵 사이에 답이 있다 — 오차 2% 안쪽이면 주되 `approx`
    로 **화면이 근사라고 말한다**(≈). 일반화: 가드가 '못 만든다'로 끝나면
    그 자리가 영원히 비는지 먼저 물을 것.

### 실수 #176

176. **경로 분기를 핸들러 안에 인라인으로 두면 감사가 그걸 못 탄다**
    (2026-08-23 국내 밴드): 감사가 `per_band.for_ticker` 만 불러 국내 종목을
    `yf-a · 관측 4개` 로 판정하고 000660.KS 를 '밴드 없음'으로 찍었는데,
    화면은 FnGuide 밴드(**관측 49개**)를 그리고 있었다 — 국내 분기가
    `_handle_band_api` 본문에만 있었기 때문이다. #35('감사는 화면이 쓰는
    그 경로를') 를 지키려면 **그 경로가 함수로 존재**해야 한다. 분기를
    `band_source.resolve` 로 빼고 화면·감사가 둘 다 부르게 했고, 회귀는
    "양쪽이 그 해석기를 호출하는가 + 감사가 `for_ticker` 를 직접 부르지
    않는가"로 AST 에 고정했다. 감사 표본에 시장이 빠져 있으면 그 시장은
    영영 판정되지 않으므로(일본 2종목뿐이었다) 시장 커버리지도 회귀로 고정.

### 실수 #178

178. **가드가 매년 발동하면 계열이 영구히 멈춘다**(2026-08-23 KLAC): 결산분기
    복원을 폐기하면(#167) 그 해 TTM 4점이 빠지는데 **결산분기는 매년 오므로**
    한 번 걸린 계열은 다시는 회복하지 못한다. 이력이 2024-03-31 에서 끊긴 채
    현재 PER 96.08x 가 밴드 최고 36.48x 를 훌쩍 넘었는데, 산수·창·상식성이
    전부 ✅ 라 감사가 **그냥 통과**시켰다. 대응 둘: (a) 분기 계열이 연간보다
    크게 낡았으면 연간 경로로 내려가고 **화면이 그 사실을 말한다**(#43)
    (b) 감사에 **최신성** 축을 둔다 — '지금'을 못 담는 밴드는 존재 이유가
    없다(#146). 주기적으로 발동하는 가드를 넣을 땐 "이게 매번 걸리면 계열이
    어떻게 되나"를 먼저 물을 것.

### 실수 #180

180. **감사에 새 경로를 태우면 그 경로에서 축이 여전히 유효한지 다시 물을 것**
    (2026-08-23 감사 재점검): #176 으로 국내를 FnGuide 경로로 태우자마자
    산수 축이 **거짓 초록**을 냈다 — FnGuide 는 분모를 안 줘서 `eps` 가 전 행
    None 인데 "49/49 행에서 주가÷EPS=PER ✅" 라고 찍었다(#54 를 내 도구에서
    네 번째로 위반). 필터로 거른 뒤 세지 말고 **검산한 행 수를 세고, 0 이면
    ❓**. 같은 함정이 옆 축(분할)에도 있어 같이 막았다.
    ⚠️ 짝: PBR 표의 분모는 **BPS** 인데 화면·감사가 'EPS' 라고 적고 있었다
    (캡처: "PBR = 주가 ÷ 원천 EPS(매달 갱신)"). 지표별 분모 이름을
    `_DENOM_NAME` 한 곳에서 파생시키고 `eps_cadence(rows, denom)` 이 그걸
    받아 말한다 — 문구를 복제하면 한쪽만 고쳐진다(#38·#34).

### 실수 #181

181. **한 축에 여러 계열을 겹치면 큰 계열이 나머지를 지운다**(2026-08-23 수익성
    추이): 매출·영업이익·순이익·FCF 를 한 그림에 그리니 축이 매출로 잡혀
    나머지 셋이 바닥에 붙었다 — 사용자 "너무 헷갈려. 지표별로 나눠 달라".
    #112 에서 "축은 그 그림에 그려지는 전 계열에서 정한다"로 폭주는 막았지만,
    그건 **틀린 그림을 안전하게** 만든 것이지 읽히게 만든 건 아니었다.
    지표마다 **자기 축을 가진 작은 차트**로 나눈다.
    ⚠️ 대신 높이를 지표끼리 비교할 수 없게 되므로 **각 차트가 자기 축
    최대값을 밝혀야** 한다(#34) — 안 밝히면 "영업이익 막대가 매출만큼 크다"
    로 읽힌다. 그 축약은 표와 **같은 함수**를 써야 한다(#38, `compact_amount`).
    ⚠️ 그리고 값이 없는 기간은 0 짜리 막대를 그리지 말되(없는 사실) 조용히
    비우지도 말 것 — 빈칸은 '0' 으로 읽힌다(#43). '—' 를 찍는다.

### 실수 #182

182. **'낡음'은 결함이 아닐 수 있다 — 죄는 말하지 않는 것이다**(2026-08-23
    전 시장 감사 ❌ 1건, 소니 6758.T): FY2026 이 **순손실**이라 PER 이 정의되지
    않아 `per_series` 가 그 기간을 조용히 버렸고, 이력이 2025-03-31 에서 멈춘
    채 현재 PER 20.15x 가 그때 EPS 로 만들어졌다. 원천 사실이지만 화면이
    **한 마디도 안 했다**(#43·#131 빈칸이면 왜 비었는지도 말하라).
    값을 버리는 코드는 그 자리에서 사유를 기록하고(`loss_tail_reason`),
    감사는 **설명된 낡음(✅)과 조용한 낡음(❌)** 을 가른다 — 그래야 ❌ 가
    고칠 수 있는 것만 가리킨다.
    ⚠️ 같은 실행에서 나온 짝 둘: (a) `assemble` 이 싣는 `band_from/to` 를
    FnGuide 경로만 빠뜨려 국내가 '창 판정 불가'였다 — 한 payload 를 두 곳에서
    만들면 키가 갈린다(#38) (b) "현재 PER **또는** 실시간 시세 없음" 처럼
    갈래를 뭉뚱그린 사유는 다음 라운드를 낭비한다(#82) — 어느 것이 없는지
    이름을 대라.
    ⚠️ 그리고 편집 중 **같은 렌더 블록을 두 번** 넣어 화면에 사유가 두 줄로
    뜰 뻔했다(먼저 실행된 heredoc 이 이미 패치했는데 `count(old)==1` 만 보고
    또 넣었다). '있는지'만 보는 검사는 하나를 지워도 통과한다 — 렌더 블록은
    **몇 번 나오는지**로 고정할 것(#59·#120).

### 실수 #183

183. **한 사실에 두 경로를 두면 같은 화면 안에서 갈라진다**(2026-08-23 JBL):
    헤더는 $313.21 을 띄우는데 밴드 표만 "실시간 시세를 못 받았습니다" 라며
    마지막 **월봉** 364.56 으로 현재 PER 45.74x 를 만들었다 — 같은 화면의
    밸류에이션 탭은 39.20x 였다. `per_band.live_price` 가 전용 시세 호출만
    보고 실패하면 포기했기 때문이다. 스냅샷에 이미 `current_price` 가 있는데
    쓰지 않았다(#150 '우리가 그걸 다 쓰고 있나'). 전용 호출이 실패하면
    **화면이 이미 아는 값**으로 되돌아갈 것 — 단 폴백에도 같은 자릿수 가드를
    걸고(통화 뒤섞임·분할 미조정), 라이브가 있으면 라이브가 이긴다.
    ⚠️ 시그니처에 인자를 하나 더하면 **테스트 스텁 13개**가 한꺼번에 깨진다
    (`lambda t, ref=None: None`). 스텁은 `**kw` 로 열어 둘 것.

### 실수 #186

186. **탭이 다르면 분모도 다를 수 있다 — 이름이 같으면 사용자는 '한쪽이 틀렸다'고
    읽는다**(2026-08-23 SK텔레콤 "왜 현재 PER 가 안맞는거야? 두개의 탭에서?"):
    밸류에이션 탭 30.55x(= 102,200 ÷ TTM 실적 EPS 3,344.90) · 밴드차트 탭
    21.30x(= 102,200 ÷ FnGuide 가 쓰는 매달 갱신 EPS ≈ 4,798). **둘 다 맞는
    값**이고 각자 내부적으로는 검산도 된다 — #34 의 재발이지만 이번엔 같은
    지표가 **다른 탭**에 있어 나란히 놓이지 않는다는 점이 함정이었다(사용자는
    탭을 오가며 비교한다). 두 표면이 **서로를 가리키며** 분모를 밝히게 했다.
    ⚠️ 짝: `PER (선행) 16.04x` 인데 `EPS (선행)` 은 '—' — 화면의 분모로 눈으로
    나눠 볼 수 없는 행이다(#33). 소스 배수를 그대로 싣는 표라면, 화면의 EPS 로
    **검산되는지 재서** 안 되면 그렇게 밝힐 것(`현재가÷EPS = N` 을 같이 적는다).

### 실수 #187

187. **감사가 ❌ 0건이어도 로그에는 조용한 결함이 남아 있다**(2026-08-23 전 시장
    감사 통과 실행): 판정은 전부 ✅/❓ 였는데 같은 로그에 셋이 섞여 있었다.
    (a) `module 'akshare' has no attribute 'stock_zh_h_disclosure_em'` —
        #151 과 **같은 종류의 죽은 이름**이 다른 기능(HK 공시)에 또 있었고,
        `except AttributeError` 를 달아 뒀지만 `_fetch_with_retry` 가 예외를
        삼켜 그 분기가 한 번도 안 돌았다. 부르기 전에 `hasattr` 로 잴 것.
    (b) 그 로그의 '(after 2 retries)' 는 **상수**였다 — 실제로는 첫 시도에서
        끊긴 영구 실패다. 안 한 일을 했다고 말하는 로그는 다음 라운드를
        엉뚱한 데로 보낸다(#12 의 로그판) — 실제 시도 횟수를 찍을 것.
    (c) `krx_alert … 400 Bad Request … body=LOGOUT` ×6 — 파라미터 문제가
        아니라 **로그인 세션 문제**다(KRX 2025-12-27 로그인 필수). 이
        클라이언트는 로그인을 안 해 관리종목·거래정지 데이터가 **한 건도
        안 들어오고 있었다** — 사유를 'Bad Request' 로 적으면 payload 를
        고치려 든다(#82). 갈래를 이름으로 부를 것.
    일반화: 감사의 ❌ 만 보고 끝내지 말고 **같은 실행의 로그**를 훑을 것 —
    판정 축이 없는 기능은 로그에만 흔적을 남긴다.

### 실수 #188

188. **주식수는 EPS·BPS 의 분모다 — 헤더가 자기 산수를 못 맞추면 주당지표가
    통째로 밀린다**(2026-08-23 서희건설 035890.KQ, 사용자 "지표가 안맞어..난
    네이버(이게 FnGuide) 라서 이걸 제일 신뢰하는데"): 헤더가 `현재가 2,140 ·
    시가총액 4,442억 · 발행주식수 185.4M` 을 나란히 띄웠는데 4,442억 ÷ 185.4M
    = 2,396 이다 — **화면의 세 칸이 서로 안 맞았다**(#33). 네이버 상장주식수
    207,588,536 은 2,140 × 207,588,536 = 4,442억 으로 정확히 맞는다. 즉 시총·
    현재가가 맞고 yfinance `sharesOutstanding` 만 낡은 것이다(⚠️ **이 진단은
    #190 에서 뒤집혔다** — 캡처의 시총만 다른 원천이었고, 평소엔 시총·주식수가
    같이 낡아 항등식이 통과한다). 실측 대조:
    BPS 6,680.92 × 185.4M = 12,386억 vs FnGuide 5,856 × 207.59M = 12,156억
    (1.9% 차) — **자본총계는 사실상 같고 차이가 거의 전부 주식수**였다.
    ⚠️ `pykrx_client.get_kr_market_cap` 이 KRX 상장주식수(+FSC `lstgStCnt`
    폴백)를 이미 돌려주는데 **레포 전체에서 한 번도 안 불리고 있었다**(#150
    '우리가 그걸 다 쓰고 있나' 의 재발 — 정의만 있고 호출 0건).
    처방: 어느 원천이 옳은지 추측하지 말고 **항등식을 얼마나 만족하는가**로
    고른다(`bot/share_count.pick`, #162 효과로 판정). 판정은 3-상태이고
    재료가 없으면 통과가 아니라 **판정 불가**(#54). 못 고칠 때는 헤더가
    **어긋난 사실을 말한다**(#43) — 그러면 이미 구워진 아카이브도 재수집
    없이 정직해진다(#32 의 렌더판).
    ⚠️ 아직 안 끝났다: EPS 는 주식수만으로 설명이 안 된다(1,315.53 × 185.4M
    = 2,439억 vs FnGuide 539 × 207.59M = 1,119억, **2.18배**). 우리 DART
    재무는 연결 총액(비지배 포함)이고 FnGuide 는 지배주주 TTM 이라는 게
    유력하지만 **재기 전에는 가정이다**(#12) → `bot.scripts.kr_metrics_probe`
    가 우리 스냅샷·yfinance·KRX 등록·KRX 투자지표·네이버·밴드탭·DART 를
    나란히 찍고 각 줄마다 항등식을 검산한다(#51 같은 지표를 여러 축에서
    대조하면 외부 자료 없이 판정할 수 있다).
    ✅ 같이 배운 것(가드가 실제로 일했다): 판정을 `_enrich_kr` 안에 뒀더니
    #128 회귀("`_enrich_*` 는 snap 을 아무것도 안 읽는다")가 즉시 깨졌다 —
    그 전제로 보조 6종과 겹쳐 도는 구조라, 읽기 시작하면 겹치기가 조용히
    틀려진다. 시총·현재가를 읽는 단계는 **enrich 밖 공통 단계**
    (`_apply_share_count`)여야 한다. 전제를 회귀로 못박아 둔 값이 여기서
    돌아왔다.

### 실수 #189

189. **판정 사유를 계산해 놓고 라벨만 실으면 사용자는 라벨을 못 읽는다**
    (2026-08-23 밴드 '기준' 칩, 사용자 "이것도 이해가 잘 안가.. 특히 밴드차트
    설명"): `eps_cadence` 는 판정과 **사람이 읽는 사유**를 같이 돌려주는데
    화면은 `분모 = 매달 갱신 EPS(47/48 변동)` 라는 라벨만 싣고 사유를 버렸다
    — #123(계정 불일치) · #129(수주잔고) · #131(FCF 빈칸) 에 이은 **네 번째**
    같은 실수다. 값을 비우거나 판정을 요약하는 코드를 쓸 때마다 "버리는
    정보가 화면에 필요한가"를 그 자리에서 물을 것. 여기선 툴팁(ⓘ)으로 실었다.
    ⚠️ 같이 잡은 것 둘: (a) 그 칩 바로 위 주석이 "밴드 4선은 FnGuide 가 준
    값(**분기 실적 기준**)" 이라고 적고 있었다 — #165 가 실측으로 반증한
    바로 그 주장이 코드에 그대로 남아 다음 사람을 오도한다(설명 out-of-sync
    = 버그). (b) 사유 문구 자체가 "(선행 컨센서스·보간)" 이라고 **재지 않은
    귀속**을 괄호로 단정하고 있었다 — 우리가 잰 건 '매달 바뀐다'까지고
    무엇으로 갱신하는지는 FnGuide 만 안다(#165 의 재발을 그 항목의 산출물
    안에서 발견). 회귀는 문구 리터럴이 아니라 "사유가 라벨보다 길다 +
    payload→칩→title 로 실린다 + 안 잰 것을 주장하지 않는다"로 고정.

### 실수 #190

190. **항등식이 통과해도 두 값이 같은 낡은 기준 위에 있을 수 있다 —
    대조군 없는 자체검산은 눈이 먼다**(2026-08-23 서희건설 VM 실측이 #188 의
    내 진단을 뒤집었다): 캡처를 보고 "시총·현재가는 맞고 주식수만 낡았다"고
    단정해 `시가총액 ÷ 현재가 = 발행주식수` 가드를 배포했는데, VM 은
    `시총 3,967억 · 주식수 185,368,615 · 현재가 2,140` 이라 **항등식이 오차
    0.00% 로 통과**했다 — 진짜 시총은 4,442억(= 2,140 × 207,588,536)이고
    yfinance 는 **둘 다 같은 낡은 주식수 위**에 있었을 뿐이다. 즉 내 가드는
    그 종목을 **한 글자도 못 고쳤다**(#37 임계값이 증상을 덮는 것의 자체검산판,
    #143 대조군이 없으면 '없음'과 '못 받음'을 못 가르는 것과 같은 구조).
    처방: 자체검산(내부 일관성)과 **대조군**(외부 사실)은 다른 축이다 —
    거래소 등록 주식수를 축으로 두고, 교체하면 **시총도 같은 주식수 위로**
    재계산한다(안 하면 헤더가 다시 어긋난다). 시총 재계산은 등록 주식수가
    있을 때만 — 복수 클래스 상장은 한 클래스 주식수 × 주가 ≠ 전체 시총이다.
    실측 효과: BPS 6,680.92 → 5,965.80(FnGuide 5,856 과 1.9%, 남는 건
    비지배지분) · EPS 1,315.53 → 1,174.72.
    ⚠️ 같은 실행에서 드러난 것 셋:
    (a) 내 프로브가 **수집기만** 태워 EPS·BPS 가 전부 '—' 였다 — 국내는
        yfinance 가 fundamentals 를 404 로 주고 화면 값은 **렌더 단계**
        (`_derive_missing_multiples`)가 DART 로 만든다(#35 를 내 도구에서
        또 어겼다 — 이번엔 캐시도 문턱도 아닌 **단계**가 달랐다).
    (b) `stock_screener._fetch_kr_bulk` 가 pykrx 기본값(**KOSPI**)으로 불러
        **코스닥이 통째로 빠져 있었다**(실측 914종목). 스크리너 유니버스가
        조용히 반쪽이었다 — 라이브러리 기본값이 커버리지를 깎는 경우다.
    (c) EPS 2.18배 차이는 주식수로 설명이 안 되고 **한 분기**(2026.2Q
        1,502억 = 나머지 3분기 합의 1.6배)에 몰려 있다. 합만 찍는 진단은
        이걸 못 본다 — 분기별 값과 비중을 같이 찍을 것(#45).

### 실수 #193

193. **주당지표의 분자는 '지배주주 귀속분'이다**(2026-08-23 사용자가 FnGuide
    산식을 직접 제시): `EPS = (지배주주지분)당기순이익 × 1000 / 수정평균
    발행주식수(보통주+우선주)` · `BPS = (지배주주지분)자본총계 / 수정기말
    발행주식수(보통주+우선주, 자사주차감)` · `PER = 보통주수정주가(기말)/EPS`.
    우리는 DART 연결 **총액**(비지배 포함)으로 나눠 왔다 — 총액과 지배주주분이
    갈리는 회사에서 EPS 가 통째로 부푼다(서희건설 1,175 vs FnGuide 539).
    대응: `ifrs-full_ProfitLossAttributableToOwnersOfParent` ·
    `ifrs-full_EquityAttributableToOwnersOfParent` 를 canonical 로 추가하고
    주당지표가 그걸 먼저 쓴다. 원천이 안 주면 총액으로 떨어지되 **화면이
    어느 기준인지 밝힌다**(#43). 일반화: 사용자가 신뢰하는 화면의 **산식을
    구해서 그대로 따를 것** — 우리 정의가 '틀린' 게 아니라 **다른 것**이고,
    나란히 놓이는 순간 사용자는 한쪽이 틀렸다고 읽는다(#34).
    ⚠️ 계정을 늘렸으면 디스크 캐시 키를 **반드시** 올린다(v9→v10). 같은
    함수에서 v4·v5·v8 로 세 번 실패했고 회귀가 그걸 강제한다(#95).
    ⚠️ `지배기업 소유주지분` 은 손익계산서와 재무상태표에 **둘 다** 나온다 —
    이름 매칭은 계정과목에 순이익/자본이 함께 적힌 것만 등재하고, 제표 구분
    (`_IS_KEYS`/`_BS_KEYS`)을 2차 방어로 둔다(#34 같은 이름 다른 시리즈).
    ⚠️ `지배주주자본`은 **저량**이라 4분기 차분 금지(`_STOCK_KEYS`).

### 실수 #195

195. **값이 맞는데도 화면이 거짓말처럼 보일 수 있다 — 구성이 특이하면 말하라**
    (2026-08-23 서희건설 035890.KQ 결착, VM 프로브가 DART 원본으로 확정):
    우리 EPS 1,175 vs FnGuide 539 를 세 라운드 동안 '우리 버그'로 쫓았는데
    답은 **일회성 이익**이었다. 26.2Q 순이익 1,502억이 TTM 의 **62%** 이고
    그 분기 **영업이익(364억)의 4.1배**다(영업외이익 ~1,138억). 누적이 분기
    칸에 앉은 것도 아니다 — 반기 누적 1,695억 − 당기 1,502억 = 193억이
    우리 26.1Q 와 **정확히 일치**하고, FY2025 연간 1,206억도 분기합과 같다.
    즉 우리 분해는 옳고 FnGuide 가 그 분기를 아직 안 실었을 뿐이다.
    대응: 한 분기가 TTM 의 40% 를 넘으면 화면이 그 사실을 말한다
    (`_ttm_concentration`) — 값을 고치는 게 아니라 **구성을 밝히는** 것이다.
    ⚠️ 가설 둘이 실측으로 반증됐다: (a) 비지배지분 — 지배주주 비중이 매
    분기 97~102% 라 무관했다(#193 의 계정 추가는 옳지만 이 종목엔 영향 0)
    (b) 누적 오염(#96) — 원본이 당기/누적을 따로 주고 둘 다 맞았다.
    **가설을 코드로 태워 반증한 것이 진단의 전부**였다 — 원본을 안 찍었으면
    또 한 라운드를 '우리 버그'로 썼을 것이다(#109 표본 원문을 같이 찍을 것).
    ⚠️ 그리고 이번에도 `_derived_scope`·`_ttm_note` 를 계산해 놓고 프로브가
    안 찍고 있었다 — #123·#129·#131·#189 에 이은 **다섯 번째** 같은 실수다.

### 실수 #196

196. **비율의 분모 규약이 다르면 두 지표가 같은 방향으로 어긋난다**
    (2026-08-23 기아 000270.KS): 우리 ROE 12.3% · ROA 7.6% vs 네이버
    12.92 · 7.88 — **둘 다 낮은 쪽으로** 어긋난 게 단서였다(값이 제각각
    이면 계정 문제, 같은 방향이면 분모 규약, #51 여러 축 대조). FnGuide
    산식은 **평균 분모**다: `ROE = (지배주주지분)당기순이익 / ((지배주주
    지분)자본총계[당기]+[전기])/2`. 우리는 **기말**로 나눠 자본이 늘어나는
    회사에서 체계적으로 낮았다 — 코드 주석이 "평균을 쓰는 벤더도 있어
    소수점이 다를 수 있으나" 라고 **알면서 적어 두고** 방치했다.
    ⚠️ 분기 표만 고치면 기업 탭 연간 ROE 가 그대로 어긋난다 — 같은 계산을
    하는 화면을 즉시 grep 할 것(#38·#147). `apply_ttm_returns`(분기) ·
    `apply_annual_returns`(연간) 이 같은 규약을 쓰고, 전기를 못 구하면
    기말로 나누되 **그렇다고 말한다**(#43).
    ⚠️ 뮤테이션 둘이 픽스처가 약해 통과했다 — 분자 두 개(당기순이익 ·
    지배주주순이익)를 **같은 값**으로 두면 '지배주주 대신 총액' 변형이
    안 잡히고, 파서 검사를 **소스 문자열**로 쓰면 폴백 제거가 안 잡힌다
    (#91b·#91c). 값을 다르게 두고 파서를 실제로 태워야 발화한다.
    ⚠️ 그리고 ROE·ROA·ROIC 는 **국내 전용 화면**이다(DART 파생) — 다른
    시장엔 그 표 자체가 없다. "다른 나라도 검수" 의 답은 '고칠 게 없다'가
    아니라 '그 surface 가 없다' 였고, 그건 재 봐야 말할 수 있다.

### 실수 #198

198. **아카이브 스키마 버전을 손으로 안 올려 fix 가 화면에 한 글자도 안
    닿았다 — 이 레포에서 다섯 번째**(2026-08-23 기아 ROE): #196 으로 ROE 를
    평균 분모로 고쳐 배포했는데 화면은 **12.3% 그대로**였다(75,542억 ÷
    611,905억 = 12.35% = 정확히 기말 분모). `_KR_FIN_SCHEMA_VER` 를 안 올려
    `_e_kr_financials` 게이트가 아카이브에 구워진 값을 그대로 서빙한 것이다.
    그 게이트는 **바로 이 실패를 막으려고 만든 것**인데(#18) 내가 그 규율을
    또 어겼다 — #21b(파싱 캐시) · #95(재무 캐시 v4·v5) · #124(렌더 캐시)에
    이어 다섯 번째다.
    처방: 규율로 기억할 일을 **구조로** 옮긴다(#119) — `kr_fin_signature()`
    가 payload 를 만드는 모듈들(`stock_snapshot`·`dart_client`)의 **소스
    지문**을 내고, 게이트가 버전 숫자 **와** 지문을 함께 대조한다. 지문이
    바뀌면 다음 조회에서 자동으로 다시 수집된다(비용은 DART 7일 디스크
    캐시라 유계).
    ⚠️ 지문 테스트는 **소스에 반응하는지**까지 봐야 한다 — 상수를 돌려주는
    뮤테이션이 통과하면 가드가 눈이 먼 것이다(#91b).
    ⚠️ 같이 드러난 것: 그 표의 각주가 `출처: yfinance` 였다 — K-IFRS 재무
    요약은 **DART** 파생인데(#55 설명이 코드와 어긋나면 버그). 그리고 국내
    선행 PER 재료(네이버 추정 EPS)도 아카이브엔 없어 같은 자리에서 채운다 —
    **새 필드를 더할 때마다 '아카이브엔 없다'를 먼저 물을 것**.

### 실수 #199

199. **서버가 그린 값을 라이브 오버레이가 되돌린다**(2026-08-23 기아 선행
    PER): 국내 선행 PER 을 네이버 추정 EPS + 현재가로 다시 만들도록 고쳤는데
    화면엔 **5.50**(yfinance)이 그대로 떴다 — `/api/quote` 가 `data-q=
    "forwardPE"` 칸을 yfinance 값으로 덮고 있었다. 같은 지표에 **경로가 둘**
    이면 한쪽만 고쳐진다(#38·#183). 단서는 옆 칸이었다: `EPS (선행)` 은 우리
    값(21,895)이 살아 있었는데, yfinance 가 국내 forwardEps 를 안 줘서
    오버레이가 그 칸만 건너뛴 것이다 — **한 행의 두 칸이 다른 원천**이면
    경로가 갈렸다는 뜻이다.
    대응: 규칙을 순수 함수 하나(`kr_forward_from_naver`)에 두고 파생부와
    라이브 오버레이가 **둘 다** 부른다. 그리고 배수는 가격이 확정된 뒤
    블록에서 만든다(후행·PBR 과 같은 자리) — 앞에서 만들면 라이브 가격과
    어긋난다.
    ⚠️ 회귀는 "부르는 곳이 2곳" 으로 못박았다. 한쪽에 규칙을 복제하는
    뮤테이션이 그때 잡힌다.

### 실수 #200

200. **라벨을 풍부하게 만들면 그 라벨로 하던 동등 비교가 조용히 깨진다**
    (2026-08-23 같은 커밋): `net_basis` 에 TTM 창(`TTM 25.3Q~26.2Q`)을 붙이자
    `if net_basis == "TTM"` 이 거짓이 되어 **집중도 표기가 통째로 꺼졌다**
    (#195 에서 방금 만든 기능이다). 회귀가 잡았다. 문자열 동등 비교는 라벨이
    자라는 순간 깨진다 — 접두어·구조로 볼 것(#65·#60 과 같은 처방).
    ⚠️ 라벨에 창을 적은 이유도 남긴다: 사용자가 "후행은 우리는 이미 2Q 인데
    네이버는 1Q 야" 라고 짚었다 — 같은 'TTM' 이라는 이름으로 **다른 기간**을
    비교하게 된다(#99·#34). 이름만 같고 창이 다르면 그 자체가 결함이다.

### 실수 #201

201. **클래스를 쓰면서 CSS 를 안 정의하면 조용히 스타일이 빠진다**
    (2026-08-23 사용자 "너무 크잖아"): `.si-note` 는 정의가 **아예 없었고**,
    그걸 쓰는 10곳(밴드 출처·이상치 사유·TTM 집중도·PER 기준…)이 전부 본문
    크기로 떠서 표보다 각주가 커 보였다. 표 밑 각주들은 같은 스타일을
    **인라인으로** 적고 있어서 눈에 안 띄었다 — 한쪽은 클래스, 한쪽은
    인라인이면 클래스 쪽이 빈 채로 살아 있어도 아무도 모른다.
    처방: 클래스 하나로 통일하고 CSS 를 정의한다(한 곳을 고치면 열 곳이
    따라온다, #38). 회귀는 "그 클래스의 CSS 가 존재하고 크기·색을 지정하는가
    + 쓰는 곳이 여럿인가"로 고정 — 쓰는 곳이 하나로 줄면 가드가 무의미해진다.
    ⚠️ 샌드박스는 렌더를 못 보므로 이런 결함은 **사용자만 발견한다**(#14) —
    새 클래스를 만들 때 CSS 정의를 같은 커밋에 넣었는지 확인할 것.

### 실수 #202

202. **'분모가 다르다'고 말만 하면 안 통한다 — 숫자로 나란히 놓아라**
    (2026-08-23 기아, 사용자 "밸류에이션 탭과 밴드차트간에 차이가 이해가 안가.
    둘다 현재 주가를 기반으로 TTM 으로 하는데 왜 차이가 나지?"): 화면은
    "밸류에이션 탭은 TTM 실적 EPS 기준이라 값이 다릅니다" 라고 이미 적고
    있었는데도 세 번째 같은 질문이 왔다. 문장으로 '다르다'만 말하면 **얼마나·
    왜** 다른지 알 방법이 없기 때문이다.
    되짚어 보면 답이 바로 보인다 — 밴드 6.24x → 분모 **20,984**, 밸류에이션
    7.21x → **18,161**(우리 TTM 실적), 네이버 추정 21,895. 밴드 분모는 실적과
    추정 **사이 76% 지점**이라 우리가 잰 '매달 갱신·변화폭 일정'(#194 보간
    모양)과 정확히 들어맞는다.
    대응: 되짚은 분모를 `denom_now` 로 실어 **숫자로** 적고, 밸류에이션 탭이
    쓰는 분모는 **서버가 찍은 DOM 에서 JS 가 읽어** 나란히 놓는다(#48 JS 가
    문구를 만들지 말 것 · #33 눈으로 나눠 봤을 때 맞아야). 일반화: 두 화면이
    같은 이름의 지표를 다르게 내면 라벨을 다듬는 것으로는 끝나지 않는다 —
    **분모를 값으로 보여줘야** 사용자가 스스로 납득한다.
    ⚠️ PBR 은 분모가 BPS 다 — 비교 대상 셀도 `bookValue` 로 갈라야 한다(#34).

### 실수 #203

203. **라이브 오버레이가 '재계산도 못 한 배수'를 서버 파생값 위에 덮었다**
    (2026-08-23 슈프리마 236200.KQ — #199 의 본체): 화면이 `PER (후행) 3.48x`
    옆에 `EPS (후행) 7,514.88` 을 띄웠다. 56,100 ÷ 7,514.88 = **7.47** 이라
    **화면이 자기 산수를 못 맞췄다**(#33). PBR 0.62(실제 1.32) · PSR 1.24
    (실제 2.66)도 같았다.
    원인: `/api/quote` 는 `price / trailingEps` 로 배수를 다시 만드는데
    yfinance 가 국내 `trailingEps`·`bookValue` 를 **안 준다** → 재계산이
    안 되고, 그러면서 **자기 스냅샷 배수**를 그대로 실어 서버가 그린 DART
    파생값을 덮었다. 앞 라운드(#199)에서 선행 PER 만 고치고 **후행·PBR·PSR
    에 같은 구멍이 남아 있는지 안 봤다** — 한 화면에서 버그를 고치면 같은
    구조를 즉시 grep 할 것(#38·#147).
    규칙: **오버레이는 자기가 다시 계산한 배수만 보낸다.** 분모를 못 주면
    배수도 보내지 않는다(서버 값이 그대로 산다). PSR·EV/EBITDA 는 화면에
    분모 칸이 없어 애초에 재계산 불가라 아예 안 보낸다.
    ✅ 같은 실행에서 확인된 것: ROE(TTM) 네 분기가 FnGuide 와 **전부 일치**
    (13.5/12.8/13.0/19.3 vs 13.54/12.75/13.04/19.30) — #196 평균 분모 fix 가
    실제로 먹었다. 그리고 남은 EPS·BPS 소수점 차이는 **분모 규약**이었다:
    EPS 는 FnGuide 가 수정평균(역산 7,142,857 — 기말 6,974,311 ↔ 직전
    7,257,273 사이), BPS 는 자사주 차감(역산 6,859,105). 값이 틀린 게 아니라
    기준이 다른 것이라 화면이 그렇게 밝힌다(#34).
    ⚠️ 곁다리 둘: (a) 연간 ROE 각주가 `next(items)` 로 **가장 오래된 열**
    (전기가 없어 기말 분모)을 집어 표 전체를 "기말로 나눴습니다"로 설명했다
    — 최신 열로 적을 것 (b) 헤더가 `7.0M` 만 보여 줘 시가총액 ÷ 현재가
    검산을 눈으로 할 수 없었다 — 정확한 주식수를 같이 적는다.

### 실수 #204

204. **"우리가 맞나 네이버가 맞나" — 기준을 찾았다고 답이 아니다. 재야 한다**
    (2026-08-23 슈프리마 EPS·BPS): 나는 K-IFRS 1033 만 보고 "둘 다 네이버가
    맞다"고 답했다가 **프로브 출력에 뒤집혔다**. 실측 분모(지배주주순이익 ÷
    보고 EPS)가 답을 줬다 —
      · DART 보고 EPS 분모 ≈ 6.92~6.97M = 가중평균 **유통**주식수(자사주 제외)
        = **K-IFRS 1033 정의 그대로**
      · FnGuide EPS 분모 ≈ 그 분기 상장주식수(7,257,273 → 6,974,311)
        = 수정평균 **발행**주식수(자사주 **포함**) — 자기 산식에 그렇게 적혀
        있다(BPS 에만 '자사주차감'이 붙는다)
    즉 **EPS 는 DART/우리 쪽이 기준에 가깝고 네이버가 벤더 관례**다(내 첫
    답이 틀렸다). **BPS 는 네이버가 맞다** — 자사주는 유통주식이 아니고
    자본은 이미 취득원가만큼 차감돼 있어 분모에 넣으면 -1.6% 과소된다.
    ⚠️ 그리고 "보고 EPS 4분기 합으로 바꾸면 네이버와 맞겠다"는 가설도 실측이
    부정했다 — 합 7,543 vs 우리 7,523 vs 네이버 7,336 으로 **오히려 멀어진다**.
    바꿨으면 아무것도 안 고치고 코드만 복잡해졌을 것이다. 기준 문서를 찾은
    것과 **그 원천이 실제로 그걸 쓰는지**는 다른 문제다(#25 이름이 아니라 실측).
    · (옛 서술) EPS — 슈프리마는 7,257,273 → 6,974,311 로 283k주가 줄었다:
    · BPS — 자사주는 유통주식이 아니고 자본에 대한 청구권도 없다(자본은 이미
      취득원가만큼 차감돼 있다). 자사주를 분모에 넣으면 **-1.6% 과소**된다.
    우리 방식(기말 상장주식수)은 **화면의 다른 칸과 산수가 맞는다**는 장점이
    있어 틀린 값은 아니지만, 기준으로는 벤더 쪽이 옳다.
    ⚠️ 고칠 재료가 있는지 **재기 전에는 말하지 않는다**(#12): DART 는 보고된
    기본주당이익(`ifrs-full_BasicEarningsLossPerShare`)을 직접 주고 그건
    정의상 가중평균 기준이다 — 우리 canonical `EPS` 로 이미 잡히고 있다.
    다만 분기 EPS 가 당기(3개월)인지 누적인지 먼저 갈라야 합할 수 있다(#96)
    → 프로브가 당기/누적을 병기하고 4분기 합을 찍게 했다.
    ⚠️ 그 프로브 회귀가 처음엔 **소스 문자열**로 재서 출력을 지우는 뮤테이션이
    통과했다 — AST 로 "재무에서 EPS 를 읽는 대입 + 그 변수를 쓰는 print" 를
    확인해야 발화한다(#91b 재는 대상이 맞나).

### 실수 #212

212. **값이 티커와 정확히 같으면 그건 값이 아니다**(2026-08-23 쿠콘
    294570.KQ `목표가 ₩294,570 (+997.1%)`): 한경 컨센서스 행 파서가 '≥1000
    인 첫 정수'를 목표가로 집는데, 목표가가 빈 행에서 **6자리 종목코드**가
    잡혔다. 위치·형태로 추정하는 판정은 옆 칸이 같은 모양이면 진다(#46).
    파서에 티커를 넘겨 그 셀을 건너뛴다. ⚠️ 그리고 **오늘치 캐시가 옛 값을
    서빙**하므로 캐시 키에 파서 버전을 넣어야 고친 날 바로 반영된다(#21b —
    이 레포에서 여섯 번째). 같이 잡힌 것: 컨센서스 `src` 가 리터럴이라 한경
    폴백으로 내려온 결과에도 'Naver Finance' 라고 적고 있었다 — 같은 값을
    싣는 리서치 탭은 '한경 컨센서스' 라 **화면끼리 어긋난 게 단서**였다(#55).

### 실수 #215

215. **주석에 적힌 "원천과 맞는다"가 한 종목만 보고 쓴 것일 수 있다**
    (2026-08-23 FCF): `_attach_fcf` 주석이 "유형·무형 취득을 **둘을 더해야**
    FnGuide CAPEX 와 맞는다"고 단언하고 있었다. LG이노텍 011070.KS 실측은
    반대였다 — FnGuide FY2025 `OCF 13,314 − CAPEX 6,110 = FCF 7,204` 인데
    우리는 5,769 이고, 세 해 모두 차이가 **무형자산취득 크기**와 맞았다.
    사용자가 준 FnGuide 산식도 `CAPEX = 유형자산의증가` 다. 유형만 쓰면
    yfinance `Capital Expenditure` 와도 정의가 같아진다 — ⚠️ **이 뒷문장은
    #396 이 반증했다**(재지 않은 단언 · yfinance 는 무형을 묶는다).
    ⚠️ 사용자가 제안한 '처분액 차감'은 **하지 않는다** — 표준 FCF 의 CAPEX 는
    총 취득액이고, 순취득을 쓰면 자산을 판 해에 FCF 가 부풀려진다. 다만
    이 판정은 **유형자산취득 단독 값이 FnGuide CAPEX 와 같은가**로 확정되므로
    프로브가 구성요소를 전부 찍게 했다(#109 표본을 같이 찍을 것).

### 실수 #216

216. **파싱 결과 캐시에 버전이 없으면 같은 날 고친 게 안 보인다 — 일곱
    번째**(2026-08-23 `get_share_totals`): 발행주식수를 수권주식수에서 실제
    발행분으로 고쳐 배포했는데 **같은 날 프로브가 여전히 200,000,000** 을
    찍었다. `_disk_cache_daily` 가 (함수명·티커·날짜)로만 키를 만들어서다.
    #18(아카이브)·#21b(파싱)·#95(재무)·#124(렌더)·#198(스키마)·#212(한경)에
    이어 같은 병이다 — 규율로는 매번 진다. 데코레이터에 `@_cache_ver(n)` 를
    두어 **파서가 바뀐 함수만** 버전을 키에 싣게 했다.
    ⚠️ 그리고 이 실수는 **프로브 출력이 그대로였기 때문에** 잡혔다 — 고친 뒤
    출력이 한 글자도 안 변하면 캐시부터 의심할 것(#21b 그대로).
    ⚠️ 같이 잡은 프로브 결함 둘: (a) 분기 항목은 비율을 **평평하게** 싣는데
    `ratios` 중첩만 읽어 멀쩡한 ROE 를 `—` 로 오보했다 (b) TTM 을 **총액**
    으로만 찍어 화면(지배주주 귀속분)과 다른 EPS 를 말했다(POSCO 17,428 vs
    화면 17,004) — 프로브는 화면이 읽는 그 자리를 읽어야 한다(#35).

### 실수 #218

218. **원천이 분기마다 주지 않는 값을 '분기별로' 요구하면 그 기능은 영영
    안 돈다**(2026-08-24 수정평균 발행주식수): DART `stockTotqySttus` 는
    실측상 **사업보고서·반기보고서에만** 실린다(POSCO 005490.KS: 2026.06 ·
    2025.12 · 2025.06 만 옴 — 1Q·3Q 는 조회해도 빈 응답). TTM 창 네 분기를
    **정확 일치**로 요구했더니 평균이 한 번도 안 만들어지고 기말 상장주식수로
    떨어졌다(#171 가드가 '못 만든다'로 끝나면 그 자리가 영원히 빈다).
    주식수는 **사건이 있을 때만 바뀌는 계단 함수**이므로 각 분기말에 '그
    시점 이전의 가장 최근 관측'을 쓴다 — 추정이 아니라 마지막 사실이다.
    가장 오래된 분기 **앞에** 관측이 없으면 그때만 포기한다.
    ✅ 실측이 산식을 확정했다: POSCO 계단 평균 80,510,096 vs FnGuide 역산
    분모 80,507,495 (**+0.003%**), EPS 16,736.5 vs FnGuide **16,737**.
    ⚠️ 그리고 이건 #217 의 "분모 때문인지 분자 때문인지 모른다"를 **데이터로**
    끝냈다 — 발행주식수가 80,932,952 → 79,241,527 로 실제로 줄어 있었다.
    추측을 코드로 태워 재게 만든 것이 답을 줬다(#118).

### 실수 #222

222. **사용자가 규칙을 뒤집으면 옛 회귀도 같이 뒤집어야 한다**(2026-08-24
    선행 PER): 2026-08-23 에 "검산 불가한 배수는 비운다"(#206)로 정했는데
    사용자가 "한국에 경우에 우선을 네이버, 풀백은 야후로 해줘"로 바꿨다.
    빈칸보다 커버리지가 낫다는 판단이므로 그대로 따르되 **출처를 밝힌다**
    (`_forward_src` = 'yfinance 컨센서스 EPS'). 그리고 분기실적 카드도 같은
    사다리를 타야 탭마다 안 갈린다(#38).
    ⚠️ 옛 계약을 못박아 둔 테스트 4개가 깨졌다 — 지우지 말고 **새 계약으로
    다시 쓸 것**(무엇이 바뀌었고 왜인지 docstring 에 남긴다). 회귀가 깨지는
    건 계약이 바뀌었다는 신호지 테스트가 틀렸다는 뜻이 아니다.

### 실수 #224

224. **모집단이 다른 두 값을 한 화면에 두면 어느 쪽으로든 통일해야 한다**
    (2026-08-24 BYD 1211.HK, 사용자 "H주로"): yfinance 는 A주+H주 **전체
    시총**과 H주만의 **발행주식수**를 같이 준다. 헤더(네이버 H주 3,431억)와
    동종비교표(전 클래스 8,493억)가 같은 회사를 2.5배 다르게 적고 있었다.
    `listed_market_cap` 하나로 **거래되는 클래스**(현재가 × 발행주식수)로
    맞췄다 — 단일 클래스에서는 둘이 같아 **no-op** 이라 다른 시장은 영향이
    없다(시장 게이트 불필요).
    ⚠️ 국내는 **등록 주식수가 먼저다** — 자체검산은 어느 쪽이 낡았는지 모른다
    (#190). 거래소 원천이 있으면 이 재계산을 타지 않게 가드를 뒀고, 그
    가드는 픽스처가 **실제로 발동하는 값**이어야 검증된다(첫 픽스처는 오차가
    작아 분기를 못 태워 뮤테이션이 통과했다, #91c).

### 실수 #228

228. **계산해 둔 사유가 툴팁에만 있으면 없는 것과 같다**(2026-08-24 밴드
    '원천 EPS'): `band_basis_why` 를 칩의 `title=` 로만 실어 놓아, 캡션을
    읽은 사용자가 "원천 EPS 라는게 정확히 이해가 안가"를 다시 물었다 —
    #123(계정 불일치) · #129(수주잔고) · #131(FCF 빈칸) · #189(이 칩)에 이은
    **다섯 번째** 같은 실수다. 사유는 **보이는 줄**로 낼 것. 회귀도 이름이
    소스에 있는지로 재면 툴팁이 대신 만족시키므로(#75) `h+=` 로 화면에
    나가는지를 함수 본문(중괄호로 자른 것, #60·#174)에서 볼 것.

### 실수 #233

233. **렌더 캐시의 '배포 무효화' 기준이 파일 하나였다**(2026-08-24 사용자
    "이 코멘트는 뺴달라니까." — 지운 각주가 화면에 그대로): 코드엔 그 문구가
    **한 글자도 없었다**(grep 0건). `/lookup`·`/api/lookup_detail` 은 렌더된
    HTML 을 디스크에 SWR 캐시(30분 신선·24h stale)하는데, 배포 무효화를
    `bot/dashboard.py` **한 파일의 mtime** 으로 잡고 있었다 — 밴드 표가 사는
    `dashboard_server.py`, 새 모듈 `fin_trend.py`, 산식이 사는 `dart_client.py`
    를 고친 배포는 그 가드에 **안 걸린다**(#24 열거형 가드는 목록 밖을 못
    잡는다 · #21b 캐시가 fix 를 가린다 — 이 레포에서 일곱 번째 형태).
    디렉터리 전체를 훑는 `_max_py_mtime` 으로 바꾸고 두 캐시가 **같은 기준**을
    쓰게 했다(#38). 프로세스당 1회만 잰다(배포는 재시작을 동반한다).
    ⚠️ 그 회귀를 **실물 레포로 재면 눈이 먼다** — 마침 `dashboard.py` 가 가장
    최신이면 한 파일만 보는 뮤테이션이 그대로 통과한다(#91c). '다른 파일만
    최신인' 임시 디렉터리로 강제해야 발화한다.
    ⚠️ 그리고 "화면에 남아 있다"를 코드에서 지웠는지로만 답하면 안 된다 —
    **어느 표면이 옛 HTML 을 들고 있나**(렌더 캐시 / 아카이브 baked HTML /
    재시작 안 된 프로세스)가 갈래이고, 셋은 확인 명령이 다르다(#82 '없음'만
    말하는 진단 금지). 사용자가 두 번 말하게 만든 원인이 그것이다.

### 실수 #234

234. **'소스값이 있으면 덮지 않는다'가 화면을 거짓말하게 했다**(2026-08-24
    슈프리마 236200.KS "PER 후행 이상한데"): 현재가 56,100 · EPS 7,292.96 ·
    BPS 43,073.43 은 새로 만들어 놓고 **배수만 옛 값**이었다 — PER 3.59x는
    주가 26,182, PBR 0.61x는 26,275 기준이다(둘 다 옛 스냅샷 시세). 원칙
    (a) "소스값이 있으면 절대 덮어쓰지 않는다" 가 원인이었다.
    **화면에 분모가 있는 배수는 정의상 `분자 ÷ 분모` 여야 한다**(#33) —
    있으면 건너뛰는 게 아니라 **다시 만든다**(`_restate`). 이미 맞는 값은
    바뀌지 않으므로 no-op 이고, 갈아끼웠으면 옛 값을 `_restated` 로 남겨
    화면이 말한다(#43·#123·#129·#131·#189 에 이은 여섯 번째 같은 실수).
    ⚠️ 이건 신선도 감사로 안 잡힌다 — 값이 다 '있었고' 각 칸은 그럴듯했다.
    잡은 방법은 **화면 칸끼리 나눠 보기**다: 56,100÷7,292.96 = 7.69 ≠ 3.59.

### 실수 #235

235. **`or 0` 은 '없음'을 '0'으로 바꾼다**(2026-08-24 LS ELECTRIC 010120.KS
    연간 차트): `r.get("Total Revenue", 0) or 0` 라 야후가 안 채운 가장
    오래된 연간 열이 **0 짜리 막대**로 그려졌다 — 렌더러는 이미 None 을
    '—' 로 그리는 경로를 갖고 있었고(FCF 가 그렇게 동작한다) 그 경로를
    `or 0` 이 막고 있었다(#43·#181 빈칸은 '0'으로 읽힌다).
    ⚠️ 그리고 빈 열이 하나 섞이면 **실제로 보이는 해가 4개**가 된다 →
    연간을 한 해 더 받아(`max_periods=6`) 빈 열을 걷어낸다(#44a).
    ⚠️ 그 회귀의 첫 픽스처가 눈이 멀었다 — 6개를 받으면 빈 가장 오래된 열은
    `[-5:]` 슬라이스만으로도 잘려, 필터를 지우는 뮤테이션이 통과했다. 원천이
    **5개만 주는** 경우(실제 증상)로 강제해야 발화한다(#91c).

### 실수 #238

238. **`max(end, filed)` 는 '분기'를 보장하지 않는다**(2026-08-24 마이크론 MU,
    사용자 "SEC XBRL 재무의 최근 분기 숫자는 어디서 나온거야?"): 최근 분기
    매출 $78.96B 가 **연간 $37.38B 보다 컸다**. SEC companyconcept 는 같은
    `end` 에 3·6·9·12개월 팩트를 함께 담는데 기간 길이를 안 보고 골라 **누적
    팩트**를 분기라고 찍은 것이다(#96 한 응답의 같은 필드가 표마다 의미가
    다르다 — 그 XBRL 판). 80~100일짜리를 우선하고, 없으면 가장 짧은 것을
    쓰되 화면이 **실제 기간을 적는다**(`Form · 기간`, #43).
    ⚠️ 첫 픽스처가 눈이 멀었다 — 최신 `end` 에 3개월 팩트가 함께 있으면
    '가장 짧은 것' 폴백만으로도 분기가 뽑혀 게이트 제거가 통과했다. 최신
    `end` 에 **누적만** 있는 경우로 강제해야 발화한다(#91c).

### 실수 #241

241. **'분모가 화면에 없다'는 판정을 화면이 바뀌면 다시 물어야 한다**
    (2026-08-24 NC소프트 036570 PSR): #234 에서 PER·PBR 만 화면 분모로 다시
    만들고 PSR 은 '검산할 분모가 화면에 없다'며 소스값을 그대로 뒀다. 그런데
    같은 탭 **분기별 재무추이 표에 매출이 분기별로** 실려 있어 넷을 더하면
    검산된다 — 시총 4조 8,479억 ÷ TTM 매출 20,921억 = **2.32x** 인데 화면은
    **2.09x**(야후 제공값)였다. 표를 5분기로 늘리고(#231) 비-KR 까지 붙이면서
    화면이 바뀌었는데 그 판정을 다시 안 물은 것이다.
    ⚠️ 이 종목은 나머지가 **전부 맞았다** — 분기표 7행 × 4분기가 FnGuide 와
    한 자리도 안 틀렸고(FCF 포함), PER·PBR·선행 PER·배당수익률·52주 위치도
    검산이 맞았다. **한 칸만 틀린 화면은 전체가 맞아 보인다** — 항목을 하나씩
    나눠 봐야 나온다(#33 의 검산 규율이 실제로 잡아낸 사례).
    ⚠️ 비-KR 은 `rev` 가 None 이라 이 분기를 안 타고 소스값이 그대로 산다 —
    **시장 게이트 없이** 그렇게 된다(재료 유무가 곧 조건).

### 실수 #242

242. **`or 0` 이 비율 계산기에도 있었다 — '없음'이 0.0% 로 찍혔다**
    (2026-08-24 NVDA 연간 부채비율 네 해 모두 `0.0%`): 실제는 31.5%(부채
    $49.51B ÷ 자본 $157.29B)다. `calc_kr_financial_ratios` 가 `dbt =
    financials.get("부채총계") or 0` 이라 값이 없으면 `0/자본×100` = 0.0 을
    낸다 — 빈칸이면 '—' 로 보여야 한다(#235 의 비율판, 같은 병이 다른 모듈에
    또 있었다 #38·#147). 유동비율도 같았다.
    ⚠️ **진짜 0 은 살려야 한다** — 무차입 회사의 부채비율 0% 는 사실이다.
    그래서 `or 0` 을 지우는 게 아니라 **분자가 None 인지**로 가른다.
    ⚠️ 분모(자산·자본)는 0 이면 어차피 비율을 안 만들므로 `or 0` 이 안전하다 —
    같은 함수 안에서도 자리마다 판정이 다르다.

### 실수 #246

246. **'분기 길이 우선'은 그 길이가 옛 분기에만 있으면 거기 붙박이가 된다**
    (2026-08-24 LRCX SEC XBRL 표): 매출·순이익·EPS 는 `25-12-29~26-03-29`
    (FY2026 3분기)인데 **영업현금흐름만 `25-06-30~25-09-28`**(1분기)로 두
    분기 뒤처져 있었다. 대부분의 미국 제출사는 **현금흐름표를 누적(YTD)으로만**
    내므로 분기 길이 팩트가 회계연도 1분기에만 있고, #238 에서 넣은 '80~100일
    우선'이 전 팩트에서 그 하나를 찾아 `max(end)` 를 거기로 고정한다. 열
    헤더는 '최근 분기'라고 단정하는데 **열은 세로로 읽히므로** 행마다 '최근'이
    다르면 그 열의 정의가 갈린다(#32·#45). 값은 다 '있어서' 아무 감사도 안
    걸렸다. 대응: 같은 `start` 를 공유하는 두 누적을 빼서 그 분기를 복원한다
    (DART 4분기 차분·EDGAR 결산분기 복원과 **같은 규율**, #96) — 구조 가드는
    `start` 일치·`fy` 일치·결과 길이 80~100일, 그리고 **형제 크기 대조**(#167,
    원천이 분기로 준 팩트가 있으면 그 최대의 5배 초과는 거부). 원천이 그
    형태로 준 값이 아니므로 화면이 **복원했다고 밝힌다**(#43·#131).
    ⚠️ 같은 자리에서 **연간 쪽은 한 번도 안 봤다** — `fp == "FY"` 만 보면
    누적 팩트가 연간 칸에 앉을 수 있다(#238 은 '최근 분기'만 고쳤다).
    한 해 길이(350~380일)를 우선하되 없으면 그대로 둔다(#171 가드가 '못
    만든다'로 끝나면 그 자리가 영원히 빈다).
    ⚠️ 뮤테이션 둘이 픽스처·단언이 약해 통과했다: (a) 연간 가드는 한 해 길이
    팩트가 **마침 `end` 도 가장 늦어서** `max(end)` 만으로 뽑혔다 — 누적이 더
    늦게 끝나는 경우로 강제해야 발화한다(#91c) (b) `"복원" in html` 은 **각주가
    대신 만족**시켜 Form 열 라벨을 지워도 통과했다 — 그 셀이 만드는 문자열
    (`기간 · 복원`)을 집어야 한다(#75).

### 실수 #248

248. **오버레이가 분자를 갈아끼우면 파생값도 같이 갈아끼워야 한다 — 안 그러면
    오버레이가 불일치를 만든다**(2026-08-24 컴투스 078340.KS, 사용자 "왜 TTM
    PER 가 다른거야? … 왜 같은 이슈가 계속 나오는지 도무지 이해가 안 간다"):
    화면이 현재가 ₩31,750 · EPS 981.33 · BPS 84,138.18 을 띄우면서 PER 39.64x ·
    PBR 0.46x · PSR 0.73x 를 실었다. 세 배수를 각각 되짚으면 **전부 ₩38,900**
    (스냅샷 수집 시점 주가)이다 — 한 칸이 아니라 세 칸이 같은 값을 가리키면
    원인은 계산이 아니라 **분자 하나**다(#51 여러 축 대조). 서버 렌더는 그
    시점 기준으로 일관됐고, 라이브 오버레이가 가격·시총·52주 위치만 갈고
    배수는 안 갈아 **오버레이가 불일치를 만들었다**(#33).
    원인은 #203 의 규칙("분모를 못 주면 배수도 보내지 않는다 — 서버 값이
    그대로 산다")이 **yfinance `vals` 만 분모로 봤기** 때문이다. 국내는
    yfinance 가 EPS·BPS 를 안 주지만 **화면은 이미 DART 로 만든 분모를 그리고
    있다**(#183 전용 호출이 실패하면 화면이 이미 아는 값으로 되돌아갈 것) —
    포기가 아니라 화면의 분모를 쓰는 게 답이었다.
    대응: `live_multiples()` 가 스냅샷의 **분자만 라이브로 바꿔**
    `_derive_missing_multiples` 를 그대로 태운다 — 규칙을 복제하지 않으므로
    서버 렌더와 오버레이가 정의상 같은 규약이다(#38·#199). 불변식은
    "**화면의 분자 ÷ 화면의 분모 = 화면의 배수**" 하나(#33).
    ⚠️ 그리고 카드의 `TTM PER*`(31.11 = 시총 ÷ TTM 순이익)는 별표가 곧
    "배수를 못 받아 시총 기준으로 떨어졌다"는 신호였다 — **별표 유무가 두 탭이
    갈렸다는 조기 경보**다. 별표가 뜬 화면을 보면 그 경로에 배수가 왜 없는지
    먼저 물을 것.
    ⚠️ 옛 회귀가 "PSR 은 화면에 분모 칸이 없으니 보내지 말라"고 못박고 있었다.
    #241 로 분기 매출이 화면에 실리며 그 전제가 깨졌는데 회귀는 그대로였다 —
    **전제가 바뀐 계약은 지우지 말고 다시 쓸 것**(#222). 다시 쓸 때 핵심 계약
    ("재계산한 것만 보낸다")은 남기고 목록 포함 여부가 아니라 **게이트**를
    재도록 바꿨다(뮤테이션으로 옛 슈프리마 증상을 여전히 잡는지 확인).

### 실수 #249

249. **한 카드가 '오늘'을 두 개 쓰고 있었다**(2026-08-24 변동성 카드, 회귀가
    스스로 발각): 장중/종가 라벨은 `_market_today(market)`(시장 현지일)로
    판정하는데 지연 배지(`_vol_age_days`)는 **KST** 로 재고 있었다. 같은
    판정을 두 곳이 다른 출처로 하면 갈라지고(#38), '오늘'을 KST 로 잡으면
    미국이 하루 앞선다(#40). 그 결과 카드가 `08-20 장중` 이라고 써 놓고 바로
    아래 각주가 `2026-08-20 종가를 기준으로` 라고 적어 **자기 라벨을 뒤집었다**
    — 각주가 '종가'를 **하드코딩**하고 있었기 때문이다(#43a·#55 의 각주판).
    파생 라벨은 카드가 이미 계산한 `_kind` 를 **재사용**할 것.
    ⚠️ 이 결함은 **시간이 지나면서** 빨간불이 됐다 — 픽스처 날짜와 실제 오늘의
    간격이 지연 문턱을 넘는 날에야 각주가 뜬다. 날짜에 의존하는 테스트는
    "오늘이 언제냐에 따라 다른 코드가 도는가"를 먼저 물을 것(#42 휴일 분기의
    반대 방향 — 그건 안 타서 문제, 이건 나중에 타서 문제).
    ⚠️ 그리고 배선 뮤테이션(`_vol_age_days(date)` 로 되돌리기)이 **한 번
    통과했다** — 헬퍼를 직접 부르는 테스트와 그 헬퍼를 통째로 monkeypatch 하는
    렌더 테스트뿐이라 호출부의 **인자**를 아무도 안 봤다(#20). 스파이로
    "호출부가 시장을 넘기는가"를 재야 발화한다.

### 실수 #250

250. **판정 글자를 계수 라벨로 쓰면 감사가 제 결과를 결함으로 센다**
    (2026-08-26 일일 감사 `❌ 5건` → 실제 결함 1건): 관심종목 요약이
    `❌ 불일치 0` 을 찍는데 sweep 은 **❌ 든 줄을 결함으로** 세므로, 불일치가
    0건인 정상 결과가 결함으로 보고됐다(#47 계수 패턴 오류의 **생산부**판).
    같은 실행에서 신선도 **요약이 지연 항목을 다시 나열**해 같은 결함이 두
    번 세어졌다(#45) — 2건이 4건이 됐다. 요약은 **세기만** 하고 이름은 위
    표가 댄다.
    ⚠️ **소비부에서 고치려다 진짜 결함을 삼켰다.** `❌ … 0` 을 '계수 라벨'로
    보고 거르는 정규식을 넣었더니 `❌ 카드 0개`(대조 0건 = 결함, #54)까지
    걸러졌다 — 기존 회귀가 잡았다. **0 은 문맥에 따라 정상이기도 결함이기도
    하므로 문자열로는 못 가른다**(#65·#60 문자열이 아니라 구조로). 해법은
    생산부 하나뿐이다: 판정 글자는 판정에만 쓴다.
    ⚠️ 그리고 그 fix 를 설명하는 **주석이 소스 검사를 만족**시켜 회귀가
    눈이 멀 뻔했다 — 소스 검사는 주석을 지우고 볼 것(#59b).

### 실수 #251

251. **한 원천을 두 경로가 다른 상한으로 부르면 한쪽만 잘린다**(2026-08-26
    ECOS 한국 수출·수입이 한 달 뒤짐): 스냅샷 경로만 `/1/100/` 이고 시계열
    경로는 `/1/1000/` 이었다(#38). 한 표가 부가 차원을 함께 주면 100행은
    쉽게 넘고, 정렬 후 `rows[-1]` 을 최신이라 부르므로 **잘리는 쪽이 최신
    월**이라 카드가 조용히 뒤처진다. 더 나쁜 건 원천이 `list_total_count` 로
    총 건수를 주는데 **주석에만 있고 읽지 않았다** — #173 에 적어 둔 그
    실수를 다른 클라이언트에서 그대로 반복했다. 상한을 맞추고, 총 건수와
    받은 행 수가 다르면 **꼬리 페이지를 다시 받고 로그로 알린다**(#82 —
    그래야 다음 감사가 '원천 지연'과 '우리가 잘랐음'을 가른다).
    ⚠️ 캐시는 범인이 아니었다(키에 날짜가 들어가 12시간 TTL). **고친 뒤
    다시 재기 전에는 원인 확정이 아니다**(#79·#107) — 샌드박스는 네트워크가
    막혀 실측을 못 했고, 다음 감사 로그가 답한다.

### 실수 #252

252. **반환값의 모양을 확인 안 하고 확인 명령을 건넸다 — 그리고 그 출력이
    그럴듯했다**(2026-08-26 블로그 추가 검증): `_fetch_rss` 는 파싱 결과가
    아니라 **원문 XML 문자열**을 돌려주는데 `r[0]` · `len(r[1])` 로 읽는
    명령을 드렸다. 사용자 VM 출력은 `채널: <  · 항목: 1` — **문자열의 첫
    글자와 두 번째 글자 길이**다. 오류가 아니라 그럴듯한 숫자가 나와서
    하마터면 '피드가 깨졌다'로 진단할 뻔했다(#86 대리 지표로 단정 금지의
    반환형판). 손으로 조립한 진단은 **제품 코드로 검증되지 않는다** —
    반복되는 확인은 제품에 심을 것(§Automation-first). `bot.blog_watch
    --check <blogId>` 가 레지스트리 등록·RSS 도달·채널명·항목 수·초기화
    상태를 갈래로 말한다(#82), 항목 0이면 원문 표본을 같이 찍는다(#54·#109).
    ⚠️ 그 CLI 회귀가 처음엔 눈이 멀었다 — AST 로 "`check` 호출이 있나 +
    `'--check'` 문자열이 있나" 를 쟀는데 **게이트만 꺼도 호출 노드는 남고**
    문자열은 사용법 안내가 대신 만족시켰다(#141·#75). `main` 을 실제로
    태워 디스패치되는지 봐야 발화한다.
    ⚠️ 그리고 그 출력이 실제로 증명한 것은 있다 — `_fetch_rss` 는 200 이고
    `<item` 이 있을 때만 문자열을 돌려주므로 **피드는 정상 도달**이었다.
    틀린 프로브도 무엇을 증명하는지는 반환 조건을 읽어야 안다.

### 실수 #254

254. **헤더의 시총이 낡으면 그걸 분자로 쓰는 배수가 통째로 갈린다**
    (2026-08-27 NKE, 사용자 "왜 밸류에이션이랑 분기실적의 PSR 이 다른거야?
    …주가에 따라 바뀌는 지표는 돌리는 시점 주가로 모든 탭에서"): 헤더가
    현재가 $38.59 · 발행주식수 1,202,110,951 · 시총 **$57.25B** 를 나란히
    실었는데 곱은 $46.39B 다 — 시총만 **주가 $47.62 시절 야후 값**이었다
    (#33 나란히 놓인 칸은 산수가 맞아야 한다). 그 낡은 시총이 밸류에이션
    PSR 의 분자가 돼 1.23x, 카드는 `시총 = 현재가 × 주식수` 로 자체계산해
    1.00배 — **두 탭이 갈렸다**.
    ⚠️ 두 결함이 겹쳤다. 둘째는 **#241 의 'PSR 은 화면의 매출로 재계산'이
    KR 전용 배선**이었던 것 — 비-KR 은 `rev` 가 None 이라 소스값이 그대로
    살았다. #232 로 비-KR 도 분기 매출이 화면에 실리며 그 전제가 깨졌는데
    배선은 안 따라갔다(#248 과 **같은 형태**: 전제가 바뀐 규칙을 그 자리에서
    다시 묻지 않으면 한쪽 시장만 조용히 옛 동작으로 남는다).
    대응: (a) `price_consistent_mcap` — 시총이 현재가 × 발행주식수와 2%
    넘게 어긋나면 그 곱으로 재계산(tol 안쪽은 원천 존중 — 주식수 쪽이
    낡았을 수 있다, #190). 파생부와 **라이브 오버레이가 같은 헬퍼**를
    부른다(서버만 고치면 오버레이가 되돌린다, #199) (b) 비-KR TTM 매출은
    카드가 쓰는 **같은 시리즈**(`series_from_yfinance`)로 만든다 — 규칙을
    복제하면 또 갈린다(#38).
    ⚠️ 옛 회귀가 "어긋나면 **경고**를 띄운다"(#219)를 못박고 있었다. 이제는
    어긋나는 순간 **고치므로** 경고할 '어긋남'이 없다 — 지우지 말고 새 계약
    으로 다시 썼다(#222). 그리고 사유를 발행주식수 카드 **툴팁**에 두려다
    #228 을 재발시킬 뻔했다 — 바뀐 값은 시가총액이므로 **그 카드가 보이는
    줄로** 말한다(뮤테이션으로 툴팁 회귀가 잡히는 것 확인).

### 실수 #255

255. **오버레이 불변식이 '분석 이력 없는 종목'에서 조용히 no-op — 그리고 첫
    진단은 수치가 우연히 같은 다른 원인이었다**(2026-08-27 NKE 2차, 사용자
    "이거 맞는거야? …예전에 한번 돌려서 그게 Fix 된거라서 그런거야?"):
    헤더 시총이 $57.25B 인 채 각주만 "거래 클래스 기준 재계산" — 값이 자기
    각주를 뒤집었다. 오버레이의 `price_consistent_mcap` 이 주식수를 **분석
    아카이브에서만** 읽어(#35 화면과 다른 저장소) 검색으로만 본 종목은
    None → no-op → 야후 값이 서버의 재계산($46.39B)을 되덮었다. 폴백은
    같은 .info 응답의 sharesOutstanding(화면 발행주식수 카드와 같은 원천),
    단 KR 은 등록 주식수가 기준이라(#190) 폴백하지 않는다.
    ⚠️ #254 진단 정정: $57.25B 는 "주가 $47.62 시절 낡은 값"이 아니라 **전
    클래스(A+B) 모집단**이었다 — 47.62×1.202B(낡은가×상장주식수)와
    38.59×1.4835B(현재가×전체주식수)가 **같은 숫자**라 한 장으론 구별
    불가였고, 구글 캡처(같은 57.25B 가 현재가에 붙어 움직임)가 갈랐다.
    두 가설이 같은 수치를 내면 단정하지 말고 다른 표면의 관측으로 가를 것
    (#51). 처방은 어느 원인이든 같아(#224) 코드는 옳았고 틀린 서술이
    주석·독스트링 3곳에 복제돼 있었다(#55).
    ⚠️ 옛 회귀는 오버레이가 헬퍼를 **부르는지**(AST)만 봤다 — 빈 재료로
    부르면 no-op 인 걸 못 잡는다(#120 의 다음 단계: 정의→호출→**재료**).
    스텁 yfinance 로 `fmt["mcap"]` 값을 보는 동작 테스트로 보강했다.

### 실수 #257

257. **"고쳤다"의 대상이 화면 경로인지부터 — #251 의 fix 는 카드에 한 글자도
    안 닿았다**(2026-08-27 한국 수출/수입 카드 "원천이 지연인지 우리문제인지"):
    #251 은 절단 검사를 단일값 경로(`_fetch_indicator`)에 넣었는데, 카드
    (스파크라인·기준월)는 같은 파일의 **형제 함수 `fetch_series_points`** 를
    쓴다 — #35 의 재발이고, 형제가 같은 파일 안이라 더 안 보였다. 시리즈
    경로에 총건수 대조 + **페이지 전체** 이어받기(꼬리만으론 스파크라인이
    구멍난다) + 캐시 파일명 버전(#21b — 같은 날 배포를 옛 캐시가 가린다)을
    넣었다. ⚠️ 그래도 '원천 지연 vs 우리 절단'은 실측만 답한다(#12,
    샌드박스는 키·네트워크 없음) — `bok_ecos_client --check` 가 화면 경로의
    최신 월과 원시 총건수·월별 행수를 나란히 찍어 가른다(#252 반복 확인은
    제품에 심는다). 일반화: 한 원천을 부르는 형제 함수가 여럿이면 fix·감사·
    프로브의 대상이 **화면이 부르는 그 형제**인지 grep 으로 확정하고 시작할 것.
    ✅ VM 실측(같은 날)이 판정을 끝냈다: 총 12행 · 1쪽 수신 12행 · TIME 당
    1행 — **절단도 부가 차원도 없고 원천(ECOS 901Y118)이 202607 을 아직 안
    실은 것**이다. 즉 #251 의 "행 상한이 최신 월을 잘랐다"는 가설은 반증됐다
    — 창 13개월 × 1행 = 13행이라 옛 100행 상한도 애초에 안 걸렸다. 재지
    않고 상한을 범인으로 지목했던 것(#12 — #251 스스로 "고친 뒤 다시 재기
    전에는 원인 확정이 아니다"라고 적어 두었다). 절단 검사·페이지네이션은
    방어로 유지, 원천이 7월분을 올리면 12h 캐시 안에서 자동 반영된다.

### 실수 #259

259. **분할이 여러 번이면 기저 경계도 여러 개다 — 단일 경계 탐색은 통째로
    되돌리고, '아는 날엔 안 자른다'가 그 실패를 화면에 실었다**(2026-08-27
    NVDA "분할이 제대로 안먹힌것 같은데…우리 이거 이미 몇번 잡지 않았어?" +
    "중간에 없는 기간이 엄청 많네"): NVDA 는 2021 4:1 + 2024 10:1 이라
    EDGAR EPS 계열에 기저가 **셋**(×40·×10·×1) — 원천이 사건마다 소급조정
    범위가 다르다(#177 의 다중판). 단일 경계 탐색(#177)은 하나만 고칠 수
    있어 개선 폭 미달로 **전부 되돌려졌고**, 되돌림 뒤 잘라내기는 "분할을
    아는 날엔 안 자른다"(#166c)라 raw as-reported EPS 가 분할반영 주가 옆에
    그대로 실렸다 — 옛 PER 0.5~6(정답의 1/40)이 5년치, 값이 다 '있어서'
    아무 감사도 안 걸렸다(#96). 대응 셋:
    (a) 사건별 정합(`reconcile_eps_splits`) — 최신 사건부터 하나씩 자기
        경계를 찾고 곱이 자동 누적된다. 수락 규칙은 기존 그대로(#162
        효과로 판정).
    (b) 정합이 되돌려졌으면(reverted) **아는 날에도 자른다**(`should_trim`,
        #222 로 옛 계약 다시 씀) — 남은 급변은 실적이 아니라 미정합 기준이다.
    (c) 결산분기 재복원(`refill_fiscal_q4`) — edgar 쪽 복원은 as-reported
        단계라 분할 낀 해에 형제 가드(#167)로 폐기돼 그 해 TTM 4점이 빈다
        (#168 서명 — NVDA 는 두 번이라 2021·2023~24 공백). **기저를 맞춘
        뒤** 빠진 결산분기만 다시 채운다(형제 가드 재사용, #38).
    일반화: 가드가 실패를 '되돌림'으로 처리하면 그 실패 상태가 화면에
    그대로 가는지 물을 것 — 되돌림은 안전이 아니라 **미정합 상태의 채택**일
    수 있다. 그리고 같은 회사에 사건이 N번이면 처리기도 N번 돌아야 한다.
    ⚠️ 2차(같은 날 사용자 "그대로임."): 사건별 정합(a)도 NVDA 를 못 고쳤다
    — 측정 기반 수락(#162)은 **성장이 기저 차이를 정확히 상쇄하면 눈이
    먼다**. 2022년 ×10 기저 EPS(~0.59/분기)와 2024년 실제 EPS(~0.60)가
    같은 크기(그 사이 이익 10배 성장)라 인접 급변이 1.0배 → "고칠 게
    없다(noop)". #255(두 가설이 같은 수치)의 시계열판이다. 답은 측정이
    아니라 **원천의 사실**: EDGAR 팩트의 `filed`(제출일) — 분할 '전'에
    제출된 보고서는 그 분할을 알 수 없으므로 확실히 미조정이고, '후'
    제출분은 소급조정 의무(ASC 260)다. `adjust_eps_by_filed` 가 행별로
    "제출일 이후에 일어난 분할의 곱"으로 확정 환산하고, 측정 정합은
    filed 가 없는 경로의 안전망으로 남았다. 복원한 결산분기의 기저는
    그 연간 보고서의 제출일이다. 일반화: 측정으로 판정이 안 서는 자리에
    원천이 **시점 사실**(제출일·접수일)을 주고 있는지 먼저 뒤질 것 —
    버리고 있던 필드(filed)가 열쇠였다(#150 '우리가 그걸 다 쓰고 있나').
    ⚠️ 3차(--explain VM 프로브가 확정): filed 환산 **뒤에도** 측정 정합이
    FY2024 실적 점프(연 ~7배, 실제 AI 붐)를 '미정합(reverted)'으로 읽었고,
    should_trim(reverted) 가 연간 계열을 잘라 2021·2023 연간이 사라지자
    결산분기 복원 재료가 없어져 TTM 4행씩 공백이 남았다(프로브는 trim 을
    안 태워 복원 ✅ — 그 차이가 기제를 드러냈다). 대응: **기저가 사실로
    확정된 계열(`basis_established_by_filed`)에는 급변 휴리스틱(측정 정합·
    잘라내기)을 아예 태우지 않는다** — 남은 급변은 정의상 실적이다. 독립
    검증은 결산검산(TTM=연간, 같은 기간 대조라 성장 무관)이 맡는다.
    일반화: 사실 기반 판정이 이미 선 자리에 휴리스틱 안전망을 겹치면,
    안전망이 **정상 데이터를 파괴하는 쪽**으로 오발한다(#146 의 재발 —
    증상(급변)으로 막으면 그 증상을 정당하게 갖는 실적이 같이 죽는다).

### 실수 #260

260. **감사의 ❌ 는 '고칠 수 있는 것'만 가리켜야 한다 — 못 고칠 ❌ 가 매일
    오면 진짜 ❌ 를 가린다**(2026-08-28 일일 감사 "❌ 2건" = ECOS 한국
    수출/수입): 전날 VM 프로브가 **원천 미게시**로 확정한 바로 그 건인데
    (#257 — 총건수 = 수신건수 · TIME 당 1행이라 절단 없음) 감사는 '우리
    수집 실패'와 **같은 기호**를 썼다. #182 에 "❌ 가 고칠 수 있는 것만
    가리킨다"고 적어 두고도 신선도 축엔 적용하지 않은 것.
    대응: 판정을 순수 함수(`stale_verdict`)로 빼고 갈래를 나눈다(#82) —
    1주기 뒤짐 = **원천 공표 지연 ⚠️**(관측을 받았고 조회창도 그 기간을
    덮으므로 원천이 안 실은 것), 2주기 이상 = **❌ 유지**(시리즈 코드
    폐지·개편으로 죽은 계열을 보고 있을 수 있다 — #151·#27, 그건 우리가
    고칠 것). ⚠️ 어느 쪽이든 **뒤처진 사실과 폭은 그대로 말한다**(#41
    여유로 사실을 덮지 말 것) — 바뀌는 건 기호와 집계 버킷이지 사실이 아니다.
    ⚠️ 배선 회귀를 '선언·집계'로만 쓰면 **버킷 배분을 지우는 변형이 통과**
    한다(실측) — 그 버킷에 실제로 append 하는지까지 볼 것(#91b·#120).

### 실수 #261

261. **원천이 같은 보드의 레이아웃을 바꾼다 — 형제 중 하나만 옛 형식에 묶여
    있었다**(2026-08-28 나쁜양파 일본 종목별 7월분 미전달): 헤더가
    `이름 (티커) 일본 수출 Update` **1줄** → `이름 (티커)` / `일본 수출` /
    `26년 7월 Update` **3줄**로 바뀌었는데 일본 파서만 1줄 고정이라 통째로
    드랍됐다. 이 파서가 곧 리스너의 **관련성 필터**라 저장도 미매칭 알림도
    없는 조용한 유실이다(#83 의 다섯 번째 변주).
    ⚠️ 형제 대조가 원인을 확정했다 — 말레이시아·중국은 처음부터 **둘 다**
    받고, 한국은 반대로 3줄만 받는 **거울상 구멍**이 있었다(전수 회귀가
    잡았다). 어순·마커를 나라마다 따로 적으면 반드시 갈라진다(#27·#38).
    같은 템플릿 변경이 두 가지를 더 망가뜨렸는데 **사용자는 셋 다 못 본다**:
    (a) 새 지표(`동시상관`·`방향 일치율`)가 일본 **품목 슬롯**을 차지해
        카드에 `동시상관: 0.96` 이 품목으로 실렸다(형제는 이미 걸러냈다).
    (b) 각주 마커가 `*` → `-` 로 바뀌어 **네 보드(jps·mys·cns·cni)가 동시에**
        코멘트를 잃었다 — "합산하지 마라" 같은 해석 필수 경고가 사라진다.
    처방: 형식 계약을 **레지스트리 전수 회귀**로 못박는다(이름 열거는 다음
    나라를 못 잡는다, #24) — 종목 기준 소스는 ① 1줄·3줄 둘 다 수용 ② 지표
    줄이 품목 슬롯에 안 들어감 ③ 각주 마커 `*`·`-` 둘 다(공백 필수 — 강조
    표기 오탐 차단은 유지). 일반화: 외부 템플릿을 파싱하는 형제 소스가 여럿
    이면 "이 변주를 나머지도 받나"를 **재서** 답할 것.
    ⚠️ **관련성 필터가 버그면 어느 층도 자가회복하지 않는다**(같은 날 VM
    로그로 확정): 리스너와 6시간 백필이 **같은 파서**를 필터로 쓴다 —
    실측 `relevance filter: 0/49 units` (fix 전) → `8/33 units` (fix 후).
    나는 "백필은 필터 없이 전달하니 6시간 안에 알아서 회수된다"고 안내했는데
    **틀렸다**(코드의 후보 루프만 보고 그 뒤 필터 단계를 안 봤다, #12).
    그래서 파서를 고친 뒤엔 **백필을 손으로 한 번 돌려야** 회수된다 —
    그리고 백필 기본 창이 3일이라 **회수 시한이 3일**이다(그 밖은
    `--since` 명시). 파서 fix 를 배포할 때 회수까지가 한 세트다.

### 실수 #264

264. **화면이 '미파싱'이라고만 말해서 원인을 셋 중 무엇인지 못 갈랐다**
    (2026-08-30 DART 카드 3건 — 주권매매거래정지기간변경·최대주주변경·
    불성실공시법인지정): 캡처의 표 구조를 재구성해 파서에 태우니(#118)
    **셋 다 실제 결함이 나왔다** — ① 기간변경 양식엔 `_SUSPENSION_FIELDS`
    가 아는 라벨(정지사유·정지일시·해제일시)이 **하나도 없어** 0필드였고
    generic 폴백이 `주식병합: 관련 - 신주권…` 처럼 번호 항목을 라벨로 오독
    했다(#55) ② 라벨이 `최대주주**등**` 이라 이름이 `등 최영권` 으로 나왔고,
    사유는 다음 줄이 `-실권주…` 라 stop 앞의 `\s*` 가 하이픈을 못 넘어 통째로
    안 잡혔다(1줄만 남아 미파싱) ③ 코스닥 지정 표는 라벨이 맨 `유형`·`지정일`
    이고 누계가 `최근 1년간 … 부과벌점` 이라 벌점 하나만 건졌고, `내용` 의
    stop 이 맨 `지정` 이라 `내부결산시점 관리종목` 에서 잘려 **문장이 뜻을
    잃었다**. 원천이 한 벌 서식을 쓴다는 가정이 틀린 #73 의 공시판이다.
    ⚠️ 그런데 **화면이 미파싱인 이유는 아직 실측이 아니다** — 재구성본은
    수정 전에도 generic 폴백으로 줄이 나왔으므로, 카드가 빈 원인이 파서 갭인지
    원문 미수신인지 12h 쿨다운인지 콜 예산인지 이 출력만으론 못 가른다(#12).
    갈래마다 처방이 달라 `dart_feed --why <접수번호|회사명>` 을 제품에 심었다
    (#82·#252 반복 확인은 제품에 심는다) — 인터프리터·자격증명 출처·예산·
    쿨다운·원문 길이·전용/generic 결과를 갈래로 찍고, 빈손이면 **원문 표본**
    을 같이 찍는다(#109). 대조 0건은 ✅ 가 아니라 ❌(#54).
    ⚠️ 진단이 운영 상태를 바꾸면 안 된다 — 파서가 빈손이면 `_doc_fail_mark`
    가 **12h 쿨다운을 새로 심어** 다음 실수집을 막는다. 프로브 구간에서만
    무력화했다(#30 의 프로브판, 뮤테이션으로 확인).
    ⚠️ 뮤테이션 하나가 픽스처 때문에 통과했다 — '변경 **후**만 싣는다' 를
    실측 문서로 재려 했는데 그 문서는 변경전 조건이 변경후에도 그대로 들어
    있어(신주권 변경상장일 전일까지) 두 블록을 같이 읽어도 결과가 같았다.
    **두 블록이 실제로 다른** 픽스처를 따로 둬야 발화한다(#91c).
    ⚠️ 독립 리뷰가 넷을 더 잡았다(셀프리뷰 사각): (a) 누계벌점 패턴이
    지정예고 양식의 **한 행짜리** '최근 1년간 … 부과벌점' 을 벌점과 **둘 다**
    집어 같은 값이 두 줄이 됐다(하나는 라벨이 틀리다) — 당해 부과벌점 행이
    앞에 있을 때만 누계다 (b) 프로브의 쿨다운 무력화를 fetch **뒤**에 걸어
    `_fetch_doc_text` 가 심는 마크를 못 막았다 (c) 쿨다운으로 조회를 건너뛴
    것을 '원문 미수신(원천 문제)'으로 오보했다 — 처방이 정반대다 (d) 종료
    앵커를 정규식 창(400자) 안에 두어 변경후 블록이 길면 **매치가 통째로
    실패**해 정지기간만 조용히 빠졌다(2줄은 남아 미파싱으로도 안 잡힌다).
    ⚠️ 그 프로브가 **첫 실행에서 눈이 멀었다**(VM 실측): `❌ 아카이브 3일
    에서 '에스아이리소스' 를 못 찾았다` 한 줄뿐이라, 윈도가 좁은 건지 ·
    이름 표기가 다른 건지 · 아카이브 자체가 빈 건지 사용자가 명령을 다시
    조합해야 했다 — 내가 방금 적은 '갈래로 말하라'(#82)를 **0건 경로에는
    적용하지 않은 것**이다. 대응: 요청 윈도에 없으면 스스로 30일로 넓혀
    보고 **넓혔다고 밝히고**(Automation-first — 윈도를 사용자가 고르게 하지
    말 것), 그래도 0건이면 조회 건수·아카이브 날짜범위와 함께 갈래를 찍는다
    (빈 아카이브=수집 문제 / 이름 후보 제시 / 후보도 없으면 드롭 의심).
    ⚠️ 그리고 그 프로브가 **정렬 없이 5건만** 찍고 자른 사실도 말하지
    않았다(VM 2차 실측): 에스아이리소스 히트가 08-03~08-11 로 나와, 정작
    사용자가 물은 **08-28 건이 잘려** '그 공시는 아카이브에 없다'는 틀린
    인상을 줬다 — 상한에 정렬이 없으면 하필 최신이 버려지고, 총계와 표시분이
    다른데 말을 안 하면 사용자가 그걸 전체로 읽는다(#45). 최신순 정렬 +
    '매치 N건 — 최신 5건만 표시' 고지.
    ⚠️ 곁다리(같은 실행의 full suite 가 잡았다): `test_mark_stale_quarterly_
    freq_doubles_threshold` 가 나이를 **일수**(182일)로 만들어, 오늘이 며칠
    이냐에 따라 5개월도 6개월도 됐다 — 2026-08-30 에 red. 계약이 **개월**이면
    픽스처도 개월로 되짚을 것(#249 날짜 의존 테스트의 재발).

### 실수 #265

265. **'미파싱'의 진짜 원인은 파서가 아니라 원천이 원문을 안 주는 것이었다**
    (2026-08-30 VM 실측, #264 의 결말): `--why` 가 답을 줬다 —
    에스아이리소스 08-28 3건이 전부 `status=014 파일이 존재하지 않습니다`.
    거래소 소관 공시는 DART **뷰어**엔 본문이 멀쩡히 있는데 open API
    `document.xml` 만 없다. 즉 #264 에서 고친 파서 3종은 옳지만 그것만으로는
    이 카드가 안 채워진다 — **커버리지가 낮으면 파서를 더 짜기 전에 원문이
    도달하는지부터 물을 것**(#111 의 재발이자, 진단을 심어서 한 라운드에
    끝낸 사례). 대응 셋: (a) 014 를 **갈래로 기록**(`source_has_no_document`)
    — 네트워크 실패와 달리 영구적이라 파서 갭으로 세면 '개선 여지' 숫자가
    통째로 틀린다(#93) (b) 뷰어를 폴백으로 읽는다(카드가 이미 링크로 걸고
    있는 그 공개 페이지) (c) 그래도 없으면 카드가 **사유를 말한다**(#43).
    ⚠️ 독립 리뷰가 여섯을 잡았고 그중 둘은 치명적이었다: (i) 실제 뷰어
    페이지는 `function viewDoc(rcpNo, dcmNo, …)` **정의**를 담는데 인자가
    '비었나'로만 걸러 **파라미터 이름이 질의값**이 될 뻔했다 — 내 픽스처가
    `viewDoc(){}` 라 그 상태로도 green 이었다(#155 픽스처는 원천이 실제로
    보내는 모양대로). 접수번호가 숫자인 것으로 갈랐다. (ii) 사유 줄을
    `detail` 에 저장하면 멱등 가드가 그걸 **영원히 재생**해 나중에 DART 가
    파일을 올려도 카드가 안 바뀐다(#18) — 쿨다운 중에만 재사용하고 끝나면
    다시 묻는다. 나머지 넷: 뷰어 성공 후에도 '원천 미제공' 표시가 남음 ·
    마크업 요청에 평문을 줘 `<TABLE>` 을 못 찾게 함 · 재지 않은 잘림 여부를
    '안 잘림'으로 단정 · 계수에서 014 가 성공도 실패도 아닌데 어디에도 안
    잡힘.
    ⚠️ 그리고 내 변경이 **기존 silent-fail 가드를 red 로 만들었다** —
    '마킹 **바로 앞** 형제가 사유 로그' 라는 규칙이라, 로그와 마킹 사이에
    분기 하나가 끼자 멀쩡한 로그를 조용한 실패로 오보했다(#60 이 창을
    구조로 바꾼 그 검사의 다음 단계). 계약은 '이 마킹에 사유가 있는가'
    이지 '몇 번째 문장인가'가 아니다 — 같은 블록에서 그 마킹 **앞에**
    사유 로그가 있었는지로 바꾸고(마킹마다 소비), 로그를 통째로 지우는
    뮤테이션이 여전히 발화하는 것을 확인했다.

### 실수 #266

266. **채우는 fix 가 그다음 층 셋을 한꺼번에 드러냈다**(2026-08-30 뷰어 폴백
    성공 직후, #265 의 다음 층): 폴백은 통했다(1,307·2,249·2,503자 수신,
    전용 파서 3줄·7줄). 그런데 같은 출력이 셋을 더 보여 줬다 —
    (a) 뷰어 본문은 **스타일시트를 통째로 안고 온다**(`.xforms * {
        font-family: 돋움체;}`). 태그만 지우면 CSS **본문**이 남아 파서가
        그걸 문서로 본다 — 기타시장안내가 1,307자를 받고도 0줄이었다.
        `<style>`·`<script>` 는 태그 제거 **전에 블록째** 걷어낼 것.
    (b) `is_parse_target` 이 report_nm 의 **괄호 부기**까지 훑어
        `주권매매거래정지기간변경   (상장적격성 실질심사 대상(사유발생))`
        이 '상장적격성' 제목완결 예외에 걸렸다 — **원문이 와도 그 카드는
        영원히 빈칸**이다(enrich 루프가 건너뛴다). 예외의 뜻은 '이 제목이면
        본문이 필요 없다' 이지 '사유에 그 말이 있으면' 이 아니다. DART
        report_nm 은 `제목      (부기)` 형태이므로 **제목 부분으로만** 판정.
    (c) 파서를 고쳐 배포해도 **12h 쿨다운이 남아** 반나절 더 빈칸이다.
        손으로 비우는 규율은 이 레포에서 다섯 번 졌다(#18·#21b·#95·#124·
        #198) → 쿨다운 마크에 **파서 지문**을 실어 배포가 자동 무효화한다
        (#119 구조로 옮기기).
    ⚠️ 독립 리뷰가 그 지문의 부작용을 잡았다: **파일 전체 해시는 주석 한
    줄에도 전 쿨다운을 한꺼번에 푼다** — 이 파일은 실수 기록 주석이 많아
    실제로 자주 그렇게 된다. 독스트링·주석을 걷어낸 뒤 재도록(AST unparse)
    바꿨다. 그리고 `is_parse_target` 만 제목 규칙으로 바꾸면 `_tally_drop`·
    `coverage_audit` 은 여전히 부기를 훑어 **개선 후보가 '의도된 제외'로
    사라진다**(#35·#105 감사와 화면이 갈라진다) — 같은 헬퍼를 쓰게 하고
    회귀는 AST 로 "세 곳이 다 `_report_title` 을 부르는가"로 고정했다.

### 실수 #267

267. **파서를 고쳐도 옛 카드는 안 바뀐다 — 회수 경로가 marker 1회로 고정돼
    있었다**(2026-08-31 대시보드 미파싱 6건): `run_once` 는 최근 3일만 다시
    fetch 하므로 08-05·08-13·08-14 정지 공시는 `enrich_disclosures` 가 아예
    안 본다. 유일한 회수 경로인 미파싱 재추출 백필이 **marker 파일 존재
    여부**(수동 `_v2` bump)로 갈려 배포해도 안 돌았다 — #18·#21b·#95·#124·
    #198·#266c 에 이은 같은 실패다. 지문으로 바꿔 배포가 곧 재실행이 되게
    했다(#119). ⚠️ 독립 리뷰: **예산으로 중단된 실행이 지문을 남기면** 남은
    날짜가 그 배포에서 영영 안 돈다 — 중단이면 기록하지 않는다.
    ⚠️ 같이 잡은 것: 정지기간 종료조건을 `'…까지'` **어구**로 뽑아 문장이
    잘렸다(스코넥 실측: charset 이 괄호를 안 받아 `개선기간 종료(차기 …` 가
    `차기 …10일) 후` 로 시작하고, 번호가 앞을 끊어 `상장적격성` 이 `적격성`
    이 됐다 — 원본에 없는 자리에서 낱말이 갈렸다, #94). 원문이 번호로 가른
    **항목 단위**로 통째로 싣는다. 그리고 시작 날짜는 블록 **머리**에서만
    찾을 것 — 아무 데서나 찾으면 조건문 안의 날짜가 시작이 되고 그 앞이
    통째로 잘린다(독립 리뷰가 재현). 종료 앵커를 못 찾으면 잘린 조각을
    싣지 말고 **사유를 말한다**(#43).
    ⚠️ 이어서 VM 이 **또 다른 갈래**를 보여 줬다(노바렉스 20260827000811):
    `status=013 접수번호 오류`. 같은 날 001049 가 정상 수신되므로 정정본으로
    대체된 문서로 **보이지만 그건 추정**이라 화면 문구에 단정하지 않았다
    (#165) — 014 만 실측상 영구이므로 013 은 쿨다운도 짧게(2h) 잡아 다시
    묻는다. '원천이 원문을 안 준다'는 갈래가 하나가 아니다.
    ⚠️ 독립 리뷰가 셋 더 잡았다: (a) 정상 원문을 받아도 미제공 표시를
    **뷰어 폴백 분기에서만** 지워, 그 뒤의 진짜 파서 갭이 '원천 미제공'으로
    오라벨되고 계수도 갈렸다 (b) 013 을 영구로 다뤄 2h → 12h 억제 + 단정
    문구 (c) 첫 바이트 가드가 **BOM·선행 공백**을 못 넘어 014 를 놓치면
    뷰어 폴백이 통째로 안 돈다.
    ⚠️ 뮤테이션 자체가 **엉뚱한 곳을 쳤다** — 앵커를 `    if stop:` 로 주니
    들여쓰기가 깊은 `        if stop:` 의 부분문자열로 먼저 매치돼 다른 분기를
    껐고, 그래서 '통과'로 보였다. 뮤테이션이 통과하면 재는 대상뿐 아니라
    **뮤테이션이 실제로 그 자리를 쳤는지**도 볼 것(#91b 의 도구판).
    ⚠️ 그리고 이어붙이기로 테스트를 추가해 **또 엉뚱한 클래스에 들어갔다**
    (#68, 오늘 두 번째).

### 실수 #268

268. **감사가 제 출력을 결함으로 세고, 요약이 같은 결함을 다시 센다 — #250 을
    한 도구에만 적용했다**(2026-08-31 일일 감사 `❌ 19건`): 19건 중 14건이
    감사 도구의 오보였다. (a) `per_band_audit` 의 `총 ❌ 0건 — …` 이 결함으로
    세어졌다(판정 글자를 **계수 라벨**로 씀 — #250 그대로) (b)
    `liquidity_audit` 요약이 지연 7건을 **다시 나열**해 14건이 됐다(#45 총계와
    소계가 다른 모집단) (c) `fcf_audit` 결함 줄에 **종목이 없어** sweep 이 바로
    위 줄을 섹션으로 집었다(`[③ 두 화면이…] ① 재계산 ❌`) — 어느 종목인지
    모르면 고칠 수가 없다(#114).
    #250 은 "판정 글자는 판정에만 · 요약은 세기만" 을 `board_audit` 에만
    적용했다 — **한 화면에서 버그를 고치면 같은 계산을 하는 다른 화면을 즉시
    grep**(#38·#147). 재발 방지는 소비부가 아니라 생산부이고(0 은 문맥에 따라
    정상이기도 결함이기도 해 문자열로는 못 가른다), 가드는 `bot/scripts/
    *audit*.py` **디렉터리 전수**로 건다(#24).
    ⚠️ 그 가드가 켜자마자 **자기 설명을 물었다** — 규칙을 적은 독스트링에
    `총 ❌ 0건` 이 들어 있었다(#59b 소스 검사는 독스트링을 지우고 볼 것).
    ⚠️ 그리고 헬퍼(`mark_finding`)만 재는 테스트는 **배선을 떼는 변형을 못
    잡았다**(실측) — `say()` 가 그걸 부르는지 AST 로 같이 못박아야 발화한다(#20).

### 실수 #269

269. **관측 주기와 공표 주기는 다르다 — 일별 관측을 일별 공표로 규약했다**
    (2026-08-31 FRED 환율 7종): 감사가 매일 `❌ 지연(기대 08-24)` 을 냈는데
    실측은 `observation_end=2026-08-21 · last_updated=2026-08-24 15:16` —
    **원천이 정상**이었다. FRED H.10 은 월요일 16:15 ET 에 전주 금요일까지를
    한꺼번에 내므로 그 사이 6일은 최신 관측이 그대로다. 규약이 `("D", 3)` 이라
    릴리스 다음날부터 다음 릴리스까지 계속 오탐이었고, 고칠 수 없는 ❌ 가
    매일 오면 진짜 ❌ 를 가린다(#260). 시리즈를 등록할 때 **관측이 얼마나
    자주 찍히나**가 아니라 **원천이 얼마나 자주 내나**로 규약할 것.
    ⚠️ 감사가 답을 이미 갖고 있었다 — `↪ 원천 observation_end=… →
    **원천이 여기까지밖에 없다**(규약을 늘린다)`. 판정 옆에 원천 메타를 같이
    찍어 둔 덕에 '우리 수집 실패'와 한 번에 갈렸다(#143 대조군).
    ⚠️ lag 는 추측하지 말고 **주기에서 도출**할 것: 정상 시점(월요일 아침 =
    직전 주 금요일)이 통과하고 한 릴리스 결손이 잡히는 값을 회귀로 양쪽
    고정했다(5 + GRACE 4). 완화는 다른 축의 증거를 같이 요구하는 것이지
    문턱을 그냥 내리는 게 아니다(#57).
    ⚠️ 그리고 형제 7종을 하나씩 적으면 한쪽만 고쳐져 갈라진다(#27·#31) —
    `H10_SERIES` **릴리스 그룹**에서 파생시키고, 회귀가 "DEX* 는 전부 주간"
    을 강제한다(이름 열거는 다음 시리즈를 못 잡는다, #24).

### 실수 #270

270. **분류를 화면에서 파생시키면 백필이 공짜다 — 단, 파생 시점이 다른
    판정보다 앞서면 그 판정이 죽는다**(2026-08-31 상장폐지 칩 분리):
    사용자가 "상장폐지 관련을 리스크에서 따로 빼서 리스크 앞에 · 이전것까지
    모두 백필" 을 요청했다. `significance()` 가 렌더타임 순수 판정이라
    수집기(`_classify_report`)를 손대지 않고 **화면에서 파생**하면 옛 아카이브가
    자동으로 따라온다(#32 '렌더에서 내리면 재수집 없이 정리된다' 의 반대 방향
    — 재분류 백필 패스가 아예 불필요했다).
    ⚠️ 독립 리뷰가 셋을 잡았고 하나는 치명적이었다: (a) 카테고리 교체를
    **미파싱 계산보다 먼저** 두어 `is_parse_target` 이 새 이름을 몰라(=
    `_PARSE_CATS` 밖) ⚠️ 배지가 통째로 사라졌다 — 하필 #264~#267 의 그 정지
    공시들이고, 감사는 저장된 '리스크' 로 계속 세니 화면과 갈린다(#35).
    파생은 **다른 판정이 끝난 뒤**에 할 것. (b) `significance()` 는 [기재정정]을
    통째로 제외하는데 그걸 카테고리에도 쓰면 **같은 사건의 원공시와 정정이 두
    칩으로 쪼개진다** — 정정 제외는 🔥 배지 규칙이지 분류 규칙이 아니다.
    판정을 순수 술어(`is_delisting_related`)로 빼서 둘이 공유하게 했다(#38).
    (c) 빈 카테고리를 `""` 로 돌려줘 `data-cat=""` 빈 칩이 생기고 클릭하면
    필터가 전체로 리셋됐다 — 종전 폴백('기타')을 지킬 것.
    ⚠️ 그 술어를 빼고 보니 **'상장폐지시까지'(기간 boilerplate) 가드에 회귀가
    없었다**(뮤테이션으로 확인 — 지워도 전 스위트 green). 🔥 배지에만 걸려
    있을 땐 넘어갔지만 이제 칩 분류까지 좌우하므로 못박았다. 코드를 옮길 땐
    **옮기는 그 로직이 테스트로 덮여 있는지** 확인할 것.
    ⚠️ 같은 날 2차로 범위가 넓어졌다("상장폐지를 언급하는 소송 조회공시도
    새로 만든 곳으로") — 1차 문구가 '리스크에서 빼서' 라 리스크만 옮겼는데
    사용자가 그 경계를 옮긴 것이다. 옮겨 오는 칩을 `DELIST_FROM` **상수
    하나**가 정하게 해 두면 이런 변경이 한 줄이다(조건문에 흩어 적으면 다음
    변경에서 한쪽만 고쳐진다, #38). 옛 계약("리스크에서만")은 지우지 말고
    다시 쓴다(#222).
    ⚠️ 그리고 칩 순서 계약이 전체 목록을 리터럴로 박아 두어 사용자가 지시한
    삽입마다 깨졌다 — 계약은 "2026-06-12 상대 순서 유지"이지 "목록이 그때
    그대로"가 아니다. 삽입분을 빼면 원본이 복원되는지로 다시 썼다(#19·#222).

### 실수 #273

273. **CSS 정의 없는 클래스는 소스를 훑어선 못 잡는다 — 렌더 출력으로 재야
    한다**(2026-09-02 `js-` 훅 규약): #201 을 규율로 두고 1년을 지냈더니
    `.stat-num`/`.stat-lbl` 이 **레포 어디에도 정의 없이 33곳**에서 쓰이고
    있었다(포트폴리오·가계부·페이퍼·GICS 4화면). 같은 용도에 이름이 셋이었고
    (`.stat-v`/`.stat-l` · `.stat-value`/`.stat-label` · 이것) 셋째만 CSS 를
    못 받은 것이다. `.nav` 는 `_BASE_CSS` 계열(watchlist·screener_domains)에,
    `.muted` 는 paper 번들에 없었다. **값이 다 '있어서' 아무 감사도 안 걸렸다**
    — 샌드박스는 렌더를 못 보므로(#14) 사용자만 발견한다.
    소스 문자열 스캔(외부 lint 방식)은 이 레포에서 **오탐 71건**이다 —
    복합선택자(`.df-pill-sig.active{`) · JS 훅 · 스크레이퍼 선택자(`.rank-td`) ·
    테스트 픽스처가 전부 걸린다. 렌더 **출력**을 재면 정확하다(#35 화면이 쓰는
    그 경로). 단 `<style>` 만 보면 **JS 가 런타임 주입하는 CSS**(`.cmd-panel`
    5건)를 미정의로 오보하므로 출력 전체를 볼 것.
    ⚠️ CSS 가 없는 게 **정상**인 클래스가 실재한다(`querySelectorAll` 전용
    훅 — `mc-tab`·`mc-embed`). 그래서 가드가 성립하려면 예외를 **이름으로
    열거**하지 말고(#24) `js-` 접두로 **스스로 밝히게** 해야 한다. 면제를
    두면 우회 통로가 되므로 반대 증거도 같이 본다 — `js-` 인데 CSS 가 있으면
    실패, 아무 JS 도 안 쿼리하는 `js-` 도 실패(#25·#53).
    ⚠️ 훅 이름을 바꿀 땐 **감사·회귀의 계수 패턴도 같은 커밋에서** 바꿀 것 —
    `dart_mcap_audit` 이 `class="mc-tab"` 을 세고 있어 안 고쳤으면 0건을 세고
    조용히 통과했다(#47·#54).
    ⚠️ 첫 뮤테이션이 통과했다: `.nav{` 한 줄만 지웠는데 `.nav a{` 가 남아
    정의로 세어졌다 — 지우려면 **그 이름의 모든 선택자**를 지워야 발화한다
    (#91c 깨지는 값까지 밀어 볼 것).
    ⚠️ **빈 픽스처는 페이지 껍데기만 그린다**(독립 리뷰가 잡았다): 빈 gics 는
    초록인데 run 하나를 넣자 `run-*` **6개**가 드러났고, screener 에 아카이브를
    넣자 `cnt`·`cs-card`·`cs-day` 가 더 나왔다. paper 는 `rows`/`trades` 가
    없으면 조기 반환해 stat 타일을 통째로 안 그려, 옛 이름으로 되돌리는
    뮤테이션이 그대로 통과했다. 렌더 가드의 픽스처는 **카드·표·상세 블록이
    실제로 그려지는** 내용이어야 한다(#54·#91c).
    ⚠️ **정의가 있어도 캐스케이드에서 지면 화면은 그대로 깨져 있다**: paper 는
    `_SCREENER_CSS + _PF_CSS` 라 뒤에 오는 `.pf-tbl td`(0,1,1)가 일반
    `.muted`(0,1,0)를 이겨 표 셀의 muted 가 죽어 있었다. 커버리지 가드는
    '정의가 있다'까지만 본다 — 명시도 축은 따로 못박을 것.
    ⚠️ 그리고 그 명시도 테스트가 **내 CSS 주석을 셀렉터로 세어** 눈이 멀었다
    (`/* … #273 … */` 이 (1,3,2)로 최강). 정의 판정도 같은 구멍이었다 —
    CSS 를 재는 코드는 **주석을 지우고 볼 것**(#59b, 이번엔 소스가 아니라
    렌더 출력에서 났다).
    ⚠️ 가드가 **내 변경의 회귀도 잡았다**: `.muted` 를 `_PF_CSS` 로 옮기자
    같은 번들을 안 쓰는 screener 페이지가 그걸 잃었다. 규칙을 옮길 땐
    "지금 쓰는 곳이 전부 그 번들인가"를 먼저 답할 것(#38).

### 실수 #274

274. **이상 없음을 말하지 않는 진단은 '검사가 돌았다'를 증명하지 못한다**
    (2026-09-02 잠정 `--why` VM 실측): 표만 찍히고 ✅/⚠️ 가 **한 줄도 없었다**
    — 불변식이 돌아서 통과한 건지, 그 코드가 아예 안 탄 건지 사용자가 알 방법이
    없다. #272 에서 "좁게 잡으면 매달 경고가 떠 아무도 안 본다"며 **오탐**만
    막고 **침묵**은 안 막은 것이다(#41 감사는 사실을 항상 말할 것 · #43 침묵이
    최악 · #54 대조 0건은 통과가 아니다).
    대응: 통과도 한 줄로 말하고 **무엇을 쟀는지 실측값을 같이** 적는다
    (`D1→D2 2.59배[창 2.00]`) — 그래야 사용자가 눈으로 검산한다(#202).
    창이 하나뿐이면 ✅ 가 아니라 **판정 불가(❓)** 다.
    ⚠️ 일반화: 진단을 쓸 때 "이상이 없을 때 이 도구는 무엇을 출력하나"를
    먼저 답할 것. 빈 출력이 정답인 도구는 없다.
    ⚠️ 같이 드러난 것: 창 불변식(누적 단조·창 폭 비율)은 **한 달 안에서만**
    본다 — 전체 칸 자체가 어긋난 경우는 통과시킨다. 원천이 `amt[0]=전체 ·
    amt[1..10]=상위10` 을 같이 주므로 **구성요소와 대조**하면 갈린다(#51):
    상위10 합 > 전체는 불가능(하드 불변식)이고, 전체만 부풀면 상위10 **비중**이
    떨어지지만 전 품목이 고루 늘었으면 비중은 그대로다. 두 해를 나란히 찍는다.
    검사를 넣을 땐 "이 검사가 못 보는 축은 무엇인가"를 먼저 답할 것.
    ⚠️ **찍기만 하고 판정하지 않으면 침묵이 한 층 아래에서 재발한다**
    (독립 리뷰가 잡았다): 상위10 비중을 두 해 나란히 찍어 놓고 **판정을 안 해서**,
    이 항목이 근거로 든 바로 그 시나리오(전체만 1.69배 부풀림 · 비중 71%→42%)에
    `✅ 정상` 이 그대로 찍혔다. 값을 보여주는 것과 판정하는 것은 다르다 —
    ✅ 는 **무엇을 쟀고 얼마였는지**까지 말해야 한다.
    ⚠️ 같은 리뷰가 잡은 나머지: (a) ❓ 사유를 "창이 하나뿐"으로 **고정**해
    표에 3줄이 찍힌 뒤 자기 표를 뒤집었다(실제 조건은 '금액 있는 창 2개 미만')
    (b) `not amt[0]` 가드 때문에 **전체=0 인데 상위10 이 채워진 행**(가장 확실한
    손상)에서 검사가 통째로 안 돌았다 (c) 중복 decile 에서 표는 첫 행, 판정은
    마지막 행을 봐 실측배수가 눈검산과 어긋났다 (d) 표시 경로만 `amt` 부재를
    안 막아 **손상 데이터를 보려는 도구가 손상 데이터에서 먼저 죽었다**
    (e) 가장 직접적인 무료 불변식 `exp_item 전체 == exp_cnty 전체`(같은 총액,
    문턱 불필요)를 안 쓰고 있었다.
    ⚠️ 그리고 그 교차 대조에 **짝이 없을 때 ✅ 를 찍는** 버그를 내가 다시 냈다
    — 대조 0건은 통과가 아니다(#54). 검사를 추가할 때마다 "대조할 게 없으면
    무엇을 출력하나"를 같이 답할 것.
    ⚠️ 품목별 기여를 붙이며(사용자 요청) 리뷰가 또 여섯을 잡았다: (a) 총계가
    **줄어든 달**엔 기여율 부호가 뒤집혀 늘어난 품목이 '기여 -200%' 로 찍혔다
    — 방향(증가/감소)을 라벨이 말해야 한다 (b) 창 선택이 `_decile_amounts`
    (전체 0 은 건너뜀)와 갈려 손상된 창을 집어 **손상 경고보다 먼저** 표를
    찍었다(#38 단일 출처) (c) 작년 전체만 0 이고 항목은 채워진 경우 전 칸이
    '—' 로 조용히 비었다(#43) (d) 국가별 계열에 '품목별' 헤더(#34), 작년이
    없는데 '기여'를 약속 (e) `"기여" in out` 단언을 **헤더가 대신 만족**시켜
    그 칸을 지워도 통과했다(#75) (f) 슬롯 순서를 원천으로 확인한 계열은
    `imp_cnty` 뿐인데 이름을 사실처럼 적고 있었다 — `LABELS_VERIFIED` 로
    가르고 나머지는 '슬롯 순서 미검증'이라 밝힌다(#165·#50).

### 실수 #275

275. **히스토그램이 다음 라운드를 엉뚱한 데로 보낸다 — 진단이 파서와 다른
    창을 봤다**(2026-09-04 격주 수주잔고 리뷰 `미지원단위 (단위 : 사) 30건`):
    읽으면 "단위를 더 지원하면 30건이 풀린다" 인데, `사`(회사 수)를
    `_UNIT_MULT` 에 넣으면 **개수를 금액으로 읽는다**. 파서 `_unit_mult` 는
    캡션이 4000자보다 멀면 거부하는데 진단은 본문 **전체**를 역탐색해,
    파서가 거리 때문에 버린 캡션을 근거로 사유를 지었다 — 실측으로
    `(단위 : 백만원)`(우리가 **지원하는** 단위)을 '미지원단위' 라고 말했다.
    #105(범위)·#107(관문)·#109(어휘)·#111(원천 부재)에 이어 **같은 보고서가
    네 번째로 같은 함정**을 냈다: 창·범위·문턱·어휘 중 하나만 갈라도
    감사와 화면이 갈라진다(#35·#38 — 창을 `_CAP_WINDOW` 단일 상수로).
    대응: 갈래를 사실대로 나눈다(#82) — `금액캡션 멀다 N자(창 4000)`(표 경계
    문제) · `캡션 외화`(환율 필요) · `캡션 비금액`(그 라벨이 다른 표에 있다) ·
    `캡션 미지원`(정말 모르는 단위) · `캡션없음`. 처방이 다섯 다 다르다.
    ⚠️ 그리고 **진단 어휘를 바꾸면 이미 쌓인 기록이 다음 보고서를 지배한다** —
    옛 `미지원단위 (단위 : 사)` 줄이 최상단에 남아 이번 fix 가 화면에 한 글자도
    안 닿는다(#21b·#216 캐시가 fix 를 가리는 형태, dedup 이 JSON 한 줄 전체라
    옛 줄과 새 줄이 **둘 다** 남아 중복 계수까지 된다). 레코드에 어휘 판을
    찍고 옛 줄은 **세지 않되 몇 건인지 말한다**(#43). 판 번호는 손으로 올리지
    말고 **갈래 목록에서 파생**시킬 것(`_vocab_sig(_DETAIL_KINDS)`) — 손 bump 는
    이 레포에서 다섯 번 졌다(#119 규율을 구조로). 읽는 쪽·쓰는 쪽·CLI 가
    **같은 술어**(`is_current_vocab`)를 써야 통계가 안 갈린다(#35·#38).
    ⚠️ 독립 리뷰가 잡은 나머지: (a) far/near 갈래 판정이 갈려 far 를 전부
    '금액캡션' 이라 불러 '창을 넓혀라' 로 읽혔다 — `_cap_kind` 하나로 통일
    (b) `_FX_CAP_RE` 가 `불`·`엔`(억불·천엔)을 몰라 외화가 '미지원' 이 됐다
    (c) `_UNIT_RE` 의 lookahead 가 공백을 안 넘어 `(단위 : 백만 달러)` 를
    1e6(백만원)으로 읽었다 — **1,400배 오차**. ⚠️ 그 fix 가 곧바로 100만배
    버그를 낳았다: 띄어쓴 `백만 원` 에서 `백만` 이 lookahead 에 걸려 물러나자
    맨 `원` 이 잡혀 **1.0** 이 됐다 — 정규식에 띄어쓴 대안을 같이 넣고
    `_UNIT_MULT` 조회 전에 공백을 지울 것. 부정 lookahead 를 넣을 땐 "물러나면
    무엇이 대신 잡히나"를 먼저 답할 것.
    ⚠️⚠️ **그리고 그 lookahead 가 정상 캡션을 통째로 죽였다**(2차 독립 리뷰
    실측): 공백을 넘어 막자 `(단위 : 억원 기준)`·`(단위 : 백만원 미만 절사)`·
    `(단위 : 원 단위)` 가 전부 None 이 되어, 0.35조짜리 표가 파싱되던 것이
    `캡션 미지원` 으로 찍혔다 — **내가 없애려던 바로 그 오보를 새로 만든 것**
    이다(#146 재발: 증상(뒤에 글자가 온다)으로 막으면 그 증상을 정당하게 갖는
    케이스가 같이 죽는다). 원인으로 갈라야 한다 — **토큰에 `원` 이 있으면
    통화가 확정**이므로 뒤 낱말과 무관하고, 맨 스케일(`백만`·`천`)일 때만
    공백을 넘어 막는다. 가드를 좁힐 땐 "지금 통과하던 것 중 무엇이 같이
    죽나"를 **실측으로** 먼저 셀 것.
    ⚠️ 어휘 판은 **상세를 만드는 모든 코드**를 덮어야 한다 — 처음엔 캡션
    갈래만 넣었는데 단위를 **찾은** 행(히스토그램의 다수)은 전부 `_gate_stage`
    가 문구를 만든다. 그 문구를 바꿔도 판이 그대로면 옛 줄이 계속 지배한다.
    문구를 `_GATE_LABELS` 한 곳에 두고 판이 거기서 파생되게 했다(#38).
    ⚠️ 그리고 **prune 은 첫 쓰기에 끝난다** — 옛 줄을 지우면 격주 보고서가
    299건에서 몇 건으로 **조용히** 줄고 고지는 한 번도 안 뜬다. 걷어낸 수를
    묘비(`legacy_dropped`)로 남겨 30일 동안만 말하게 했다(#43 → #260).
    ⚠️ 깨진 줄을 '옛 어휘' 로 세면 **틀린 사유**를 말한다 — 어휘 판정과 파싱
    실패는 다른 갈래다(#82). 그리고 `picked` 를 루프 안에서 재대입해 목록 밖
    값이 오면 IndexError 였다(찾았을 때만 바꿀 것).
    ⚠️ 가까운 무관표 캡션이 **먼 금액 캡션**을 가렸다 — 후자가 고칠 수 있는
    사유(표 경계·창)이므로 먼저 말해야 한다(#260 ❌ 는 고칠 수 있는 것을
    가리켜야 한다). 여러 라벨 자리를 훑는 진단은 "가장 먼저 찾은 것"이 아니라
    **"가장 행동 가능한 것"** 을 머리에 둘 것.
    ⚠️ 같은 보고서가 `000660 ×10` 과 `000660.KS ×4` 를 **따로** 올렸다 —
    호출부마다 티커 표기가 달라 집계가 갈리고 '종목 N개' 도 부풀었다(#45).
    쓰기·읽기 **양쪽**에서 통일하되 국내 6자리+KS/KQ/KN 만 뗄 것(해외는 접미가
    시장을 가른다 — `7203.T` 를 떼면 다른 나라 코드와 충돌). 형제 CLI
    (`backlog_misses`)도 같은 헬퍼를 import 할 것 — 복제하면 감사와 화면이
    다른 수를 낸다.
    ⚠️ 뮤테이션이 **쓰기 정규화 사각**을 드러냈다: 읽기 테스트가 로그를
    직접 써서 `_log_miss` 를 한 번도 안 태웠고, 쓰기 정규화를 지워도 전
    테스트가 통과했다(#20). 그리고 그건 중복 기록 방지(`line in old`)까지
    무력화한다 — 같은 종목·분기가 두 줄로 쌓인다.
    ⚠️ **파서는 이 라운드에서 늘리지 않았다** — #111 이 "낮은 커버리지를
    보면 파서를 더 짜기 전에 표본 원문부터" 라고 적었고, 그 히스토그램이
    지금 틀렸다는 게 이번에 확인됐다. 진단을 고쳐 **다시 잰 뒤** 원문
    표본(`backlog_misses --ticker`)으로 판정한다.
    ⚠️ 같은 실행의 전체 회귀가 **무관한 시한폭탄**을 드러냈다: 블로그
    픽스처가 `Fri, 21 Aug 2026` 을 박아 두어 오늘(09-04)이 `_MAX_AGE_DAYS`
    (14일)를 넘자 멀쩡한 코드가 빨간불이 됐다(#249·#42 재발). 같은 형태가
    **네 클래스**에 있어 하나만 고치면 나머지 셋이 며칠 뒤 터진다(#24) —
    `_rss_pubdate()` 로 **오늘 기준 상대**로 바꿨다. 날짜가드 자체를 재는
    테스트는 일부러 옛 날짜를 쓰므로 그대로 뒀다(대조 0건 방지, #54).

### 실수 #276

276. **다섯 자리에서 조용히 None 을 돌려주는 함수 + "아직 없습니다" 카드 =
    며칠을 모른다**(2026-09-04 "한글 Daily byte 가 갑자기 며칠간 또 작동안한것
    같은데 이것 또 왜그런거야? 아 진짜 힘들다"): `daily_kr_flow.generate()` 는
    LLM 키 없음 · **KRX 로그인 없음** · 수급 데이터 없음 · Pro 호출 실패 · 빈
    응답 다섯 자리에서 None 을 돌려주고 `main()` 은 로그만 남긴다. 화면은 그
    사이 "Daily Byte 아카이브가 아직 없습니다" 한 줄이었다 — #52 가 바로 이
    구별('조용한 것 vs 죽은 것')을 위해 `feed_health` 를 만들어 놨는데 **Daily
    Byte 는 등록돼 있지 않았다**(blog·reddit·cheongyak·realestate 넷뿐).
    ⚠️ 그리고 그 문구는 **사실과 달랐다** — 카드 로더가 최근 **7개 날짜**만
    보므로 8일 넘게 멈추면 기록이 있는데도 '없다'고 단정한다(#43·#82).
    대응 셋: (a) 유닛 도장(`feed_health.mark`)을 KR·US 양쪽에 (b) 빈 카드는
    '한 번도 없음' / '마지막 N일 전 — 이후 멈춤' + 점검 시각으로 **갈라 말한다**
    (c) `daily_kr_flow --why` 가 인터프리터·자격증명 출처·휴장·KRX 실호출·
    아카이브(미국을 **대조군**으로)를 갈래로 찍는다(#82·#143·#252).
    ⚠️ **엔트리포인트를 파일 중간에 두면 그 아래 정의는 영영 안 닿는다** —
    `cat >>` 로 `why()` 를 덧붙였더니 `if __name__` 블록이 그 **위**에 있어
    `--why` 가 한 번도 실행될 수 없었다(#68 의 재발, 이번엔 클래스가 아니라
    모듈 레벨). 엔트리포인트는 항상 맨 끝.
    ⚠️ 독립 리뷰가 여덟을 잡았고 그중 넷이 **진단이 거짓말하는** 종류였다:
    (a) 판정 순서가 휴장보다 KRX 를 먼저 봐 **휴장일에 멀쩡한 자격증명을
        범인으로** 지목 (b) 프로브가 walk-back 없이 오늘만 조회해 장중·휴장에
        '조회 실패' 오보(#56 프로브는 제품의 루프 구조까지 베낄 것)
    (c) raw `GOOGLE_API_KEY` 를 봐 **Vertex 모드에서 '생성 불가'** 오보(제품은
        `genai_factory.effective_key()` 를 쓴다, #35) (d) `load_dotenv` 를 출처
        판정 **앞**에 둬 모든 키가 '환경변수' 로 찍혀 #23 의 출처 갈래가 통째로
        무력화. 나머지: 도장이 거래일 게이트 뒤라 **금요일 공휴일+주말 96h >
        상한 80h** 로 멀쩡한 타이머가 ⚠️ · 프로브가 화면 헬퍼를 복제 ·
        빈 카드 상태에서 30초마다 90개 디렉터리 재스캔(#271).
    ⚠️ 뮤테이션 둘이 처음에 통과했다: 하나는 **뮤테이션 자체가 no-op**
    이었고(#267 뮤테이션이 그 자리를 실제로 쳤는지 볼 것), 하나는 AST 로
    "호출이 있나"만 봐서 **게이트만 꺼도 통과**했다(#141) — 렌더 출력을 값으로
    봐야 발화한다. 그리고 `today` 를 늘 넘기는 픽스처 때문에 기본 인자 분기가
    한 번도 안 돌아 `_KST` 미정의를 **#210 가드가 대신** 잡았다(#91c).

### 실수 #277

277. **가이드에만 적은 '기준이 다름'은 사용자가 매번 묻는다 — 행이 말해야
    한다**(2026-09-04 "행 자체가 밝히게 해줘"): 유동성 보드는 최신값만 실시간
    으로 덮고 1M/3M/YoY·차트는 FRED 확정 히스토리를 쓴다. ℹ️ 가이드가 그걸
    정확히 적어 뒀는데도 사용자는 `₩1,351.1` 옆 `-3.99%` 를 가로로 읽고 물었다
    — 가이드는 표 밖에 있고 눈은 행을 읽는다(#202 '다르다'만 말하면 안 통한다).
    대응: 덮기 **전에** FRED 앵커를 남겨(`fred_date`) 기준일 칸이 "등락·차트
    기준 FRED 09-03" 을 적고, 상세엔 두 기준의 **값을 나란히**.
    ⚠️ **사유를 단정했다가 독립 리뷰에 잡혔다**: 스프레드 불일치를 "FRED 자체
    시리즈라서" 라고 적었는데 T10Y2Y 는 정의상 DGS10−DGS2 이고 **이 레포
    자신의 `macro_cadence` 가 "위 둘의 차"라고 적어 두고 있었다**. 진짜 원인은
    화면에 실린 값들의 **기준일이 다른 것**(10Y 실시간 · 2Y 하루 전)이다 —
    우리가 잰 것은 '어느 구성 행이 어떤 기준인가' 까지이므로 그것만 적는다
    (#165 재지 않은 귀속 금지 · #187b 틀린 사유가 헛걸음을 만든다).
    ⚠️ 그리고 **화면에 없는 구성요소를 가리키는 플래그는 조용한 no-op** 이다 —
    T10Y3M 의 `DGS3MO` 는 보드에 없어 판정이 영원히 안 돌았다. 대조할 게
    없으면 ✅ 가 아니라 애초에 달지 말 것(#54). 회귀도 id 를 **보드 횡단**으로
    합치면 남의 보드 id 가 통과한다(실측) — 같은 목록 안에서만 대조할 것.
    ⚠️ 그리고 **DOM 스텁이 `textContent`/`innerHTML` 을 한 칸으로 쓰면
    `esc()` 가 항등 함수**가 되어 이스케이프 회귀를 못 잡는다(#253 하네스의
    다음 단계). 실제 DOM 처럼 갈라 둘 것.
    ⚠️ 하네스가 제품 로직을 **재구현하면** 그 로직을 지워도 통과한다(#19) —
    실시간 스태시를 하네스에서 흉내 내던 것을 `fetch` 동기 스텁으로 바꿔
    **제품의 `liveFx()` 를 그대로 태웠다**. 그리고 열려 있는 상세가 그 틱에
    의존하는 행이면 같이 갱신해야 한다(표는 '기준일 다름', 상세는 옛 값 = 한
    화면이 두 말, #38).

### 실수 #278

278. **진단 도구를 심어 놓고 그 실행 명령을 틀리게 인쇄했다**(2026-09-04
    `~/stock/.venv/bin/python -m bot.daily_kr_flow --why` → `ModuleNotFoundError:
    No module named 'bot'`): `python -m` 은 **cwd 에서** 패키지를 찾으므로
    홈에서 돌리면 진단 자체가 안 뜬다. 레포 관례는 `cd ~/stock && .venv/bin/
    python -m …`(trade 는 `~/stock-trade`)이고 systemd 도 `WorkingDirectory=`
    를 준다 — 파일 맨 위 독스트링엔 그렇게 적혀 있는데 **내가 인쇄한 문구만**
    `cd` 를 빼먹었다. 사용자가 무음 원인을 확인하려던 그 한 턴을 날렸다.
    안내 문구를 다듬는 규율로는 또 진다(#191 같은 벽에 두 번) → **인쇄되는**
    실행 안내를 디렉터리 전수로 검사한다(#24). 켜자마자 5건을 잡았고 그중
    셋은 내 것이 아니었다(#87a 새 가드는 켜자마자 뭔가 잡는 게 정상).
    ⚠️ 검사 **범위**를 처음에 틀렸다: 문자열 상수를 전부 훑어 49건이 나왔는데
    대부분 독스트링의 `cd` 가 내 40자 창 밖에 있던 오탐이었다(#47 감사 도구의
    계수 패턴 자체가 틀릴 수 있다). 사용자가 실제로 보는 것은 `print(...)`
    이므로 거기로 좁히고, "대조 0건이면 실패"를 같이 뒀다(#54).
    ⚠️ **그리고 뮤테이션 복원을 `git checkout tests/…` 로 해 미커밋 테스트를
    통째로 날렸다** — #139 에 "뮤테이션 복원은 백업 파일로만" 이라고 적어 두고
    같은 실수를 냈다. 다행히 '복원 후' 실행이 0건으로 나와 바로 발각됐다:
    복원 뒤에는 **테스트가 실제로 도는지** 숫자로 확인할 것(#68).

### 실수 #279

279. **진단이 '휴장'으로 확정된 실패를 덮었다 — 그리고 답이 나온 뒤에도 계정을
    열 번 두드렸다**(2026-09-04 VM `--why` 실측, #276 의 다음 층): 출력은
    ④ 에서 `⚠️ KRX 비밀번호 변경이 필요합니다 / 오류 메시지: 패스워드 변경
    필요` 를 열 번 찍고 ⑤ 는 `한국 마지막 기록 2026-08-27(9일 전)` 인데,
    ⑥ 판정은 `⏸ 오늘은 휴장 — 이상 없음` 이었다. 휴장을 **가장 먼저** 보게
    한 건 독립 리뷰가 옳게 지적한 것(휴장일엔 수급이 정상적으로 빈다)인데,
    그 순서가 **휴장과 무관한 사실**(로그인 확정 실패·9일 공백)까지 덮었다
    — #41 을 적어 두고 내 도구에서 다시 어겼다(#260 ❌ 는 고칠 수 있는 것을
    가리켜야 한다). 휴장이 정당하게 설명하는 것은 **빈 수급 응답 하나**뿐이다.
    ⚠️ 그리고 사유를 갈래로 안 말했다: 프로브는 `전부 빈 응답 — 로그인
    만료/차단 의심` 이라고 **추측**했는데, 진짜 사유는 바로 위에 원문으로
    찍혀 있었다(#82·#187b). pykrx 는 우리 코드가 아니라 **라이브러리가
    stdout 으로** 사유를 찍으므로 그 원문을 잡아 갈래를 읽는다
    (`krx_login_verdict`) — `pw_change`(계정 잠김: 키를 고쳐도 안 풀린다) ·
    `bad_cred`(값 오류) · `env_unset`. 같은 실행에 둘 다 찍히므로 더
    **행동 가능한** 쪽이 이겨야 하고(#275), 아는 문구가 없으면 단정 대신
    **원문 표본**을 돌려준다(#109·#165).
    ⚠️ 확정 실패인데도 walk-back 4일 × 2시장을 그대로 돌아 실패 로그인을
    **열 번** 반복했다 — 답이 나온 뒤의 아홉 번은 계정만 두드린다. 반대로
    '조용한 빈 응답'은 제품처럼 4영업일까지 거슬러야 한다(#56): 재시도 중단
    조건은 '실패했나'가 아니라 **'더 물어서 답이 바뀌나'** 다.
    ⚠️ 곁다리 둘: (a) pykrx 는 **import 시점에** 로그인을 시도해 `KRX_ID
    또는 KRX_PW 환경 변수가 설정되지 않았습니다` 를 찍는데, `load_dotenv`
    前이라 키가 멀쩡해도 늘 나온다 — 그게 ① 위에 찍혀 바로 아래 ② 의 ✅ 와
    정면으로 모순됐다(사용자가 첫 줄을 원인으로 읽는다). (b) SV 토큰은
    `TELEGRAM_BOT_TOKEN` 의 폴백일 뿐인데 ❌ 로 찍어 무해한 줄로 눈을 끌었다.
    ⚠️ 뮤테이션 M1 이 통과했다 — 픽스처가 `sys.modules` 에 스텁을 꽂아
    `__import__` 가 **아무것도 실행하지 않았다**(찍히지도 않는 노이즈를
    '안 샌다'고 단언한 것, #91c). `find_spec` 으로 **실행 없이** 물어
    finder 가 이기게 해야 발화한다.
    ⚠️ 그리고 독립 리뷰가 **10건**을 더 잡았는데 절반이 '진단이 사실 아닌
    것을 단정' 하는 종류였다: (a) `kr_age` 2~3 이 ⑤ 는 ✅ 인데 ⑥ 은 '기록이
    없다' — 두 곳이 다른 상수를 봤다(#38) (b) ④ 가 '✅ 수신' 인데 버퍼에 남은
    옛 문구로 ⑥ 이 '로그인 실패가 원인' — **재료를 받았으면 로그인은 정의상
    됐다** (c) `td is None`(캘린더 판정 불가)을 거래일로 취급해 진짜 휴장을
    '자격증명 확인' 으로 보냈다 (d) '연휴(최대 3일)' 는 설·추석(4~6일
    비거래일)에 매년 오탐 → **놓친 거래일 수**로 재야 한다 (e) '타이머가 안
    돌았을 수 있다' 를 **안 재고** 적었다 — #276 에서 바로 그 구별을 위해
    심은 `feed_health` 도장을 안 읽고 있었다(#150·#165). (f) 힌트 목록이
    '실패·오류' 라 **아무 한글 오류**나 로그인 실패로 읽고 휴장·LLM 분기를
    덮었다 — 확정 갈래에서만 원인이라 말하고 재조회를 멈춘다.
    일반화: 진단의 **모든 문장**이 잰 것인지 물을 것. '없음'을 말하는 자리
    (#82)만이 아니라 **'있음'을 말하는 자리**도 근거가 필요하다.

### 실수 #280

280. **요청 경로에서 7페이지를 직렬로 받고 있었다 — 그리고 병렬화가 '부분
    스냅샷' 이라는 새 실패모드를 열었다**(2026-09-04 "업종별(시세) 여기는 …
    좀 많이 느려"): `/theme` 는 네이버 테마 1~7쪽을 **차례로** 받고(각 상한
    15초) 캐시는 장중 30초라, 대부분의 클릭이 콜드로 왕복 7번을 그대로
    기다렸다(#116 본 응답 경로의 무거운 값). 페이지끼리 의존이 없으므로 한
    물결(`map_bounded`)로 받고, 낡은 스냅샷은 즉시 주고 뒤에서 채운다(SWR).
    ⚠️ 그런데 **직렬 판의 `break` 가 사실은 가드였다** — 첫 실패에서 멈춰
    부분 결과를 안 만들었다. 병렬로 바꾸면 4쪽만 429 를 맞아도 나머지가
    합쳐져 **~170개를 완전본으로** 굽는다(독립 리뷰). 실패(`None`)와 빈
    페이지(`[]`)를 갈라 `partial` 을 싣고, 부분·빈 결과는 **캐시하지
    않는다**(#119). 일반화: 직렬 루프를 병렬로 바꿀 때 **`break` 가 무엇을
    막고 있었는지** 먼저 답할 것.
    ⚠️ 독립 리뷰가 다섯을 더 잡았다: (a) 콜드 경로가 결과를 무조건 캐시해
    전 페이지 실패 시 `{"themes": []}` 가 굳는데, `_session_fresh` 는 장
    마감 뒤 스냅샷을 무조건 fresh 로 보므로 **다음 개장까지 빈 화면이
    재시도 없이** 서빙된다 (b) 배경 갱신과 전경이 **다른 키**로 dedupe 해
    (`_BG_KEYS` vs single-flight) 창을 벗어난 요청이 겹치면 14건이 동시에
    나가고 두 writer 가 경합한다 (c) `write_text` 는 truncate 후 버퍼 쓰기라
    배경 writer 와 요청 reader 가 겹치면 **찢어진 JSON** 을 본다 →
    임시파일+`os.replace` (d) `Thread.start()` 가 던지면 `finally` 가 안 돌아
    그 키의 배경 갱신이 프로세스 수명 내내 죽는다 (e) SWR 창(10분)이 캐시
    TTL(30초)보다 넓어 **정상 조회의 대부분이 stale** 이라 '갱신 중' 배지가
    늘 켜진다 — 늘 뜨는 배지는 아무것도 안 재는 것과 같다(#25·#260). 잰
    나이로 게이트하고 그 값을 같이 적는다.
    ⚠️ 뮤테이션 넷이 통과했다. 둘은 **#130 을 그대로 재발**시킨 것 —
    공용 풀의 '최대 동시 실행 수' 와 스레드 3개 경합으로 잰 단언이 단독
    실행에선 green, **전체 실행에선 red** 였다(부하가 걸리면 리더가 팔로워
    보다 먼저 끝난다). 배선 계약(`map_bounded` 에 7개를 한 번에 넘긴다 ·
    그 키로 `once` 를 탄다)으로 다시 썼다. 나머지 둘은 독스트링의
    `os.replace` 가 소스 검사를 대신 만족시킨 것(#59b)과, SWR 분기가 먼저
    걸려 콜드 경로 폴백을 **한 번도 안 태운** 픽스처(#91c)였다.

### 실수 #281

281. **도장이 없다는 것과 타이머가 안 돌았다는 것은 다른 사실이다 — 그리고 내가
    준 확인 명령은 침묵할 수 있었다**(2026-09-05, #279 의 다음 층): `--why` 가
    `↪ 점검 도장이 없다 — 타이머가 아예 안 돌았을 수 있다` 를 찍었는데, 도장을
    찍는 `feed_health.mark("daily_byte_kr")` 자체가 **마지막 발화(09-04 19:00
    KST) 뒤에 배포**됐다. 즉 도장 부재는 타이머 실패의 증거가 아니었다 — #279
    에서 "안 재고 적으면 헛걸음을 만든다"고 적으며 넣은 그 줄이, 도장 하나만
    보고 **다시 안 잰 문장**이 된 것이다(#165·#187b). 상태는 **아는 쪽에
    묻는다**(#86): 발화 시각과 종료 상태는 systemd 가 안다 →
    `systemd_facts()`(읽기 전용 `systemctl show`) + 순수 `timer_verdict()` 가
    다섯 갈래로 말한다(못 물음 / 미설치 / 한 번도 발화 안 함 / 발화했는데 실패 /
    발화·정상종료). 마지막 갈래에서도 도장 부재의 원인은 **단정하지 않는다**
    (배포가 나중이었을 수도, 실행이 도장 앞에서 죽었을 수도 — 회귀가 그 단정을
    금지한다).
    ⚠️ 짝: 업종별 시세가 왜 느린지 확인하라고 준 `journalctl … | grep
    'naver_sector: themes'` 가 **세 번 다 빈 출력**이었다. 장 마감 뒤엔
    `_session_fresh` 가 마지막 마감 이후 스냅샷을 fresh 로 보므로 수집이 아예
    안 돌고, 그러면 **로그가 없는 게 정상**이다 — 그 침묵은 '배포 안 됨'·
    '재시작 안 됨'·'페이지를 안 눌렀음'과 구별되지 않는다(#274 이상 없음도
    말해야 한다). 확인 명령을 줄 때 **"이상이 없으면 이 명령이 무엇을
    출력하나"** 를 먼저 답할 것 — 빈 출력이 정답인 명령은 안내가 아니다.
    반복되는 확인은 제품에 심는다(#252) → `naver_sector_client --check` 가
    캐시 나이·신선 판정(화면이 쓰는 그 술어로, #35)·SWR 창 안팎을 갈래로 찍고,
    기본은 읽기 전용이라 진단이 운영 상태를 안 바꾼다(#264).
    ⚠️ 독립 리뷰가 **일곱**을 더 잡았고 절반이 같은 병의 다른 얼굴이었다:
    (a) **도장이 있으면** 무조건 현재형('타이머는 돌았다')으로 말하고 systemd
        조회를 통째로 건너뛰었다 — 도장은 실행 **시작**에 찍히므로 옛 도장은
        '지난주에 돌았다'는 뜻이다. 부재만 재고 **나이는 안 잰 것**(#165 의
        같은 실수를 반대편에서 반복). `feed_health.overdue` 로 상한과 대조한다.
    (b) `LoadState` 는 '유닛 파일이 파싱됐다' 까지만 말한다 — 중지·비활성
        타이머도 `loaded` 이고 `LastTriggerUSec` 는 `Persistent=true` 로 남아,
        **'재배포 뒤 조용히 멈춘 타이머'(이 도구의 존재 이유)가 정상으로
        보고**됐다. `ActiveState` 를 같이 물어야 갈린다. `Type=oneshot` 은
        실행 중에도 `Result=success` 라 `SubState` 없이는 '정상 종료' 오보.
    (c) `LoadState` 네 값(`not-found`/`masked`/`error`/`bad-setting`)에 처방
        하나를 붙여 **masked 에 `enable --now`** 를 시켰다(그 명령은 실패한다).
    (d) `--check` 가 **테마 0개인 fresh 캐시에 ✅** 를 찍었다 — 형제 가드
        (`_collect_and_store`)가 막으려던 바로 그 상태를 프로브가 축복(#54).
    (e) SWR 갈래를 **나이로만** 갈라, 쓸 저장분이 없어 동기 수집을 타는
        경우에 '즉시 응답'이라 말했다 — 화면과 **같은 조건**(`have_old`)으로.
    (f) 배경 갱신이 `once()` 결과를 **다시 `_cache_write`** 해서,
        `_collect_and_store` 가 "부분이라 안 굽는다"고 거부한 스냅샷을 그대로
        구웠다(#280 에서 넣은 가드가 우회됐다). 쓰기는 **단일 출처**(#38).
    (g) 배선 테스트가 **자기가 배선을 수행**하고 그 호출을 세어, 호출부의
        `timer=` 를 지워도 통과했다(#141 의 변종) — E2E 로 대체(#222).

### 실수 #282

282. **갈래를 맞게 짚어도 사유 원문을 안 실으면 라운드가 하나 더 든다**
    (2026-09-05 VM 실측, #281 의 다음 층 — 그리고 #281 이 실제로 일했다):
    새 판정이 `↪ 타이머는 발화했지만(마지막 Fri 2026-09-04 19:00:00 KST)
    서비스가 실패했다(Result=exit-code exit=1)` 를 냈다. **옛 판이었으면
    '점검 도장이 없다 — 타이머가 아예 안 돌았을 수 있다'** 로 운영자를
    타이머 설치 확인으로 보냈을 자리다(도장 부재는 mark 코드가 그 발화보다
    2시간 28분 뒤에 배포된 탓이라 무관한 사실이었다). systemd 에 물은 것이
    갈래를 바로잡았다.
    ⚠️ 그런데 거기서 끝나 **사유는 `journalctl` 로 사람이 따로 봐야 했다** —
    반복 확인은 제품에 심는다(#252·Automation-first). ⑦ 섹션이 저널 꼬리를
    직접 싣는다: 사유로 읽히는 줄만 고르되 **하나도 없으면 걸렀다고 하지 말고
    꼬리를 그대로** 준다(#187b 틀린 사유가 헛걸음을 만든다).
    ⚠️ 저널을 화면에 실을 땐 **비밀값 마스킹이 한 세트**다(§Secrets) —
    httpx 로거 억제(2026-05-29)는 *이 프로세스* 얘기이고 저널엔 옛 줄·다른
    유닛 줄이 남는다. 값은 안 찍고 자리만 남긴다(`redact`).
    ⚠️ 그리고 `journalctl` 은 빈 결과에 **`-- No entries --` 배너**를 준다 —
    그걸 내용으로 세면 '읽었다'가 거짓이 된다(#54). 권한 부족(저널 그룹 밖)도
    별도 갈래로 말한다(#82).
    ⚠️ **그 ⑦ 이 바로 다음 날 갈래를 뭉뚱그렸다**(2026-09-06): 09-04 줄이
    저널에서 사라지자 `저널에 이 유닛의 줄이 없다(로테이션·권한 확인)` 만
    찍었다 — 처방이 정반대인 둘(회전=손쓸 것 없음 / 권한=그룹 추가)을 한
    괄호에 넣은 것이다(#82 를 그 항목을 쓰면서 어겼다). 갈래는 **잴 수
    있다**: 유닛 없이 한 줄이라도 읽히면 권한은 있는 것이므로 이 유닛만
    빈 것은 보존기간이다(`journal_readable` 대조군, #143). 전날 같은 코드가
    그 저널을 읽었다는 사실이 곧 반증이었다.
    ⚠️⚠️ **그 대조군을 처음엔 엉뚱한 저널에 물었다**(독립 리뷰가 잡았다):
    `-u` 없이 `journalctl -n 1` 은 호출자 **자기 사용자 저널**이라
    systemd-journal 그룹 밖에서도 읽힌다 — 진짜 권한 문제에 '권한 문제
    아님' 을 찍었을 것이다(고치려던 그 오진을 새로 만든 셈, #146). 유닛이
    사는 **시스템 저널**(`--system`)을 겨냥해야 대조군이 성립한다.
    일반화: 대조군을 둘 땐 "이게 **그 대상**을 재나"를 먼저 답할 것(#91b).
    ⚠️ 같이 잡힌 둘: (a) rc=0 인데 줄이 0건인 것은 '비었다' 와 '못 읽는다'
    를 구별 못 하는데 그걸 **권한 확정**으로 매겼다 — 멀쩡히 빈 저널에 대고
    그룹 추가를 시킨다(확정 갈래는 원천이 권한이라고 말할 때뿐, #165).
    (b) 회전으로 **확정**된 자리에 "직접 볼 것"을 그대로 붙여 화면이 스스로를
    뒤집었다(같은 명령은 아무것도 안 보여준다) — 갈래를 계산해 놓고 표시에
    안 쓰면 #123·#129·#189 와 같은 실수다. 갈래(`journal_empty_kind`)를
    반환값에 실어 화면이 그걸 읽게 했다.
    ⚠️ 실패 줄엔 **서비스의 마지막 실행 시각**을 같이 적는다 — 타이머 발화와
    서비스 실행은 갈릴 수 있고(손으로 `systemctl start`), 저널을 맞춰 보려면
    그 시각이 필요하다(#114 감사는 무엇을 보고 말하는지 밝힐 것). 그리고
    ⑦ 은 **실패했을 때만** 붙인다 — 늘 뜨는 섹션은 아무것도 안 재는 것과
    같다(#25·#260).

### 실수 #283

283. **재료를 재는 진단은 '이제 되나'에 답하지 못한다 — 층이 다르다**
    (2026-09-05, #282 의 다음 층): ⑦ 저널이 09-04 19:06 실패를 원문으로
    확정했다(`KRX 로그인 실패: 자격 증명을 확인하세요` · `패스워드 변경
    필요` ×3 — 9일 공백의 원인이 이걸로 끝났다). 자격증명은 고쳐졌고 ④ 는
    **실호출**로 ✅ 다. 그런데 그건 **재료**까지고, 생성(LLM)·푸시 층은
    08-27 이후 한 번도 안 돌았다 — 그래서 "제대로 오는거야?"에 세 번째로
    '다음 거래일 저녁에 보세요' 라고 답할 뻔했다(#79 그 경로가 실제로
    실행됐나를 먼저 답할 것).
    대응: `--dry-run` — **푸시 없이** `generate()` 만 태운다. 거래일 게이트를
    일부러 건너뛰되 **건너뛴다고 말하고**(#43), 성공하면 비용·소요·본문
    길이를, 실패하면 None/예외를 **이름을 대서** 말한다(#12 예외를 삼키면
    다시 못 묻는다). 실패는 rc=1(#54).
    ⚠️ LLM 을 실제로 부르므로 **요금이 든다** — 그래서 자동 실행이 아니라
    사람이 부르는 플래그이고, 부르기 전에 그 사실을 찍는다(에이전트가 임의
    과금 유발 금지, §개발도구 Skill_Seekers 항의 원칙).
    ⚠️ 플래그가 둘이면 **순서가 계약**이다 — `--why`(읽기 전용·무료)가 먼저다.
    일반화: 파이프라인 진단을 만들 땐 "이게 **어느 층**까지 재나"를 먼저
    답하고, 답이 '재료까지'면 산출 층을 재는 짝을 같이 둘 것.
    ⚠️⚠️ **그리고 그 dry-run 이 운영 상태를 바꿨다**(같은 날 VM 실측):
    출력에 `dashboard: daily_byte.html regenerated (155 runs)` 가 찍혔다 —
    `generate()` 주석이 스스로 "push 와 무관하게 **항상 기록**" 이라고 적어
    뒀는데 내가 그걸 안 읽고 '푸시만 안 하면 read-only' 라고 봤다. 결과:
    텔레그램엔 안 간 브리프가 화면엔 있고, `--why` ⑤ 가 '마지막 기록
    2026-09-04' 로 **공백이 메워진 것처럼** 보고하게 됐다 — 진단이 **자기가
    읽을 신호를 오염**시킨 것이다(#30 의 진단판 · #264). 대응: `generate(*,
    archive=True)` 게이트로 진단은 아카이브도 인포그래픽 파일도 남기지 않고
    (임시 경로로 렌더해 '되는지'만 증명), **무엇을 안 쓰는지 화면이 말한다**.
    회귀는 AST 로 "저장 호출이 `if archive:` 안에 있고 그 밖엔 없다"(#59b
    주석이 대신 만족시키지 않게) + **기본값은 True**(정기 실행이 화면을
    채우는 경로라 그게 꺼지면 대시보드가 통째로 빈다).
    일반화: 기존 함수를 진단에 재사용할 땐 **그 함수가 무엇을 쓰는지 본문을
    읽고** 시작할 것 — '푸시 안 함'과 '아무것도 안 씀'은 다르다.

### 실수 #284

284. **'아무것도 안 쓴다'고 적어 놓고 비용은 쓰고 있었다**(2026-09-06, #283 의
    바로 다음 라운드): `--dry-run` 배너에 "아카이브·대시보드에도 **안 씁니다**"
    라고 적었는데, `generate()` 는 `_log_daily_byte_usage()` 로 실제 과금된
    비용을 daily_byte_usage.jsonl·usage.jsonl 에 남기고 **그 두 로그가 곧
    대시보드 비용 카드**다(§Help/Dashboard 비용합산). 동작은 옳다 — dry-run 은
    진짜 돈을 쓰므로(실측 ₩54.7) 장부에서 빼면 지출이 조용히 사라진다. 틀린 건
    **문구**이고, 그건 #283 을 고치며 내가 같은 커밋에서 적은 것이다(#55 설명이
    코드와 어긋나면 버그). 일반화: '안 쓴다'는 주장은 **무엇을 안 쓰는지**까지
    적어야 참이 된다 — 함수가 남기는 것을 전부 세어 보고 쓸 것(#283 의
    "그 함수가 무엇을 쓰는지 본문을 읽고" 가 한 층 더 있었다).
    ⚠️ 그리고 이 오염의 뒷정리는 화면이 이미 갖고 있었다 — 감사가 그 레코드를
    `ts 날짜 ≠ 폴더 날짜` ❌ 로 잡아냈고(폴더 09-04 · ts 09-05 = dry-run 이
    쓴 시각), 카드엔 🗑️ 삭제 API 가 이미 배선돼 있었다. **진단이 남긴
    흔적은 감사가 잡는다** — 그러라고 만든 축이 실제로 일했다(#87a).

### 실수 #286

_지시서가 자기 자신에 대해 거짓을 말한다 (2026-09-06)_

> CLAUDE.md §⛔ 과거 실수 #286 의 서사 전문. 규칙 절은 CLAUDE.md 에 남아 있다.

```
286. **지시서가 자기 자신에 대해 사실이 아닌 것을 말할 수 있다 — 그리고 그 거짓이
    가드를 건너뛰게 한다**(2026-09-06 지시서 감사, 8축 44건 → 적대적 검증 통과 9건):
    (a) #59 가 "AST 로 top-level def 중복을 **전수** 검사" 라고 적어 놨는데 실제 가드는
        `bot/dart_production.py` **한 파일**을 리터럴로 열고 있었다 — #24 와 같은 어휘라
        "레포 전체가 보호된다"로 읽혀 바로 뒤의 수동 `grep` 을 건너뛰게 만든다. 전수로
        넓히자 **즉시 둘**을 잡았다(`chart_data._LiteSkip` 이 두 번, `archive_template.
        _KST` 가 두 번 — #87a 새 가드는 켜자마자 뭔가 잡는 게 정상).
    (b) '완료' 정의가 `§Pre-commit **1~8** 전부` 였는데 항목은 1~9다(9번 '재현 테스트
        먼저'가 나중에 추가됐다) — **번호로 가리키면 목록이 자라도 안 따라온다**.
        범위는 번호가 아니라 이름·전칭으로 적을 것.
    (c) 게이트를 여는 낱말("라이브 장애")의 정의가 **주입되지 않는 파일**(REFERENCE)에만
        있었고, 두 지시서가 그 낱말에 서로 다른 면제를 걸고 있었다. 게이트 낱말은
        **읽히는 곳에** 정의를 두고 형제 문서와 대조할 것.
    (d) "MCP 불가 시 base 직접 push" 처럼 **자가 선언으로 열리는 예외**는 실측 증거를
        요구할 것(#25·#79) — 시도 없이 '불가' 로 판단하면 리뷰 없는 배포가 열린다.
    ⚠️ 그리고 손으로 센 서수가 실제로 어긋나 있었다(#195·#228 이 둘 다 '다섯', #216·
    #233 이 둘 다 '일곱') — 계수는 **§주제 색인**이 하고, "한 계열을 3개 이상 인용하는
    새 항목은 그 계열에 등재된다" 는 규칙을 회귀가 강제한다(#24 "이 목록은 누가
    갱신하나" 의 답 = 사람이 아니라 테스트, #119). 켜자마자 내가 손으로 쓴 색인에서
    **네 건**이 빠져 있었다.
    ⚠️ 그 규칙이 **이 항목(#286) 자신을 오탐**했다 — 캐시 계열 셋을 다른 이유로
    인용했을 뿐인데 계열원으로 봤다. 문턱을 올리거나 '`·` 나열' 로 좁히면 오탐은
    사라지지만 **원래 잡던 것도 같이 죽는다**(실측, #146·#275) → 감도는 두고 예외만
    명시(#24). 그리고 서사를 접자 인용 나열이 사라져 **규칙 감도가 같이 떨어졌다** —
    압축이 그 압축을 감시하는 신호를 깎을 수 있다. 이 가드는 **추가 방향만** 잡고
    색인에서 빼는 방향은 못 잡는다(#274 못 보는 축을 밝힐 것).
    ⚠️⚠️ **접기는 실제로 규칙을 잃었다**(2026-09-06 재검토): 서사만 접었다고 보고했고
    독립 리뷰의 토큰 중첩 대조도 통과했는데, 접기 전 원문에서 **명령형 절만 뽑아**
    다시 재니 #273('규칙을 다른 번들로 옮길 땐 지금 쓰는 곳이 전부 그 번들인가')·
    #277('실시간 틱이 오면 열려 있는 상세도 같이 갱신')이 통째로 빠져 있었다
    (#274·#275 도 한 절씩). 넷 다 복원했다. 교훈: **압축의 검수는 "무엇이 남았나"가
    아니라 "무엇이 사라졌나"를 원문에서 뽑아 물어야 한다** — 남은 글만 읽으면 잘
    읽히고, 그래서 잃은 걸 못 본다(#287 의 문장판).
    ⚠️ 다만 그 대조는 **자동 게이트로 못 쓴다** — 실측 오탐 7/11(규칙이 다른 낱말로
    살아 있으면 토큰이 안 겹친다). 늘 뜨는 가드는 아무것도 안 재는 것과 같으므로
    (#25·#260) 회귀로 만들지 않고 **접는 그 턴의 수동 점검**으로 둔다. 못박을 수
    없는 것은 못박지 않는다(규칙은 늘릴수록 약해진다).
    ⚠️ **요약본은 원본이 자라는 것을 모른다**(같은 감사의 (e) 회수분): Copilot 이
    자동 주입받는 유일한 문서는 `.github/copilot-instructions.md` 인데(378KB 짜리
    CLAUDE.md 는 자동 로드 안 됨) 거기 실수 발췌는 초기 항목에서 멈춰 있었고,
    스킬은 헤더에 `mirrors CLAUDE.md "⛔ 과거 실수"` 라고 **완결성을 주장**하고
    있었다 — 읽는 쪽은 거기 없는 실패모드를 **없는 것으로** 읽는다. 처방은 복제가
    아니다(그러면 예산 문제를 요약본 쪽에 새로 만든다): ① **발췌라고 밝히고**
    출처를 가리킬 것 ② **충돌하면 누가 이기는지** 적을 것(요약이 더 느슨해 보이면
    낡은 것이지 예외가 생긴 게 아니다 — 실제로 copilot 이 CLAUDE.md 에 없는 예외를
    열고 있었다) ③ 커버리지는 **원본 헤딩에서 파생해 대조**할 것(CLAUDE.md 가
    스스로 '⛔/의무'로 표시한 섹션 = 매니페스트, 새 섹션이 생기면 테스트가 잡는다).
    ⚠️⚠️ 그리고 독립 리뷰가 **내가 같은 턴에 쓴 '작동 확인' 테스트 둘이 전부
    tautology** 임을 실측으로 보였다 — 감시 대상을 부르지 않고 판정을 **인라인으로
    재구현**해서, 스캔 본문을 `return 999, []` 로 바꾸는 뮤테이션이 0.01초에
    통과했다. 독스트링은 "검사가 눈이 멀었는지 이 테스트가 가른다" 고 약속하고
    있었다. **fires 테스트는 반드시 제품 함수를 태울 것**(#19·#91b). 같이 잡힌 것:
    allowlist 는 항목을 넣는 것만으로 가드를 무음으로 만드므로 **크기를 단언**해
    늘리려면 테스트도 고치게 할 것(#24·#119) · allowlist 키를 **산문 라벨**로 두면
    라벨을 다듬는 순간 오탐이 살아나 **틀린 수정**을 지시한다(#19·#200) · 포인터
    가드는 **양방향**이어야 한다(한 방향만 보면 포인터를 지웠을 때 서사가 고아가
    된다) · **크기 상한을 현재값에 바싹 붙이면 안 된다**(여유 3일 = 며칠 뒤 무관한
    커밋을 막는 시한폭탄, #67·#275 — 증가율을 재서 창으로 잡을 것).
    ⚠️ 감사 하네스도 같은 병에 걸렸다: `ok.length > 0 && ok.every(v => !v.refuted)` 가
    검증자가 **전부 죽은** 항목(0표)을 '반증됨' 으로 세, 세션 한도로 끊긴 실행이
    "37건 반증" 으로 위장했다 — **대조 0건은 통과도 반증도 아니다**(#54 의 반대 방향).
    판정은 verified/refuted/**unjudged** 세 상태로 가를 것.
```

### 실수 #288

288. **화면이 산식을 좁혔는데 감사는 옛 산식을 그대로 적고 있었다**
    (2026-09-07 대시보드 감사 ❌ 098070.KQ 4분기 전부): `_attach_fcf` 는 #215 로
    CAPEX 를 **유형자산취득만**으로 좁혔는데 `fcf_audit.recompute_dart` 는
    `유형+무형` 을 그대로 더해, 정상 종목을 매일 ❌ 로 찍었다 — 차이가 정확히
    그 분기 무형자산취득이었다. 감사가 판정을 **재계산**하면 제품과 다른
    기준선을 비교한다(#169·#35). 산식은 `bot.fcf.dart_capex` **한 곳**에 두고
    화면·감사가 둘 다 부른다(#38).
    ⚠️ 규칙을 좁히는 커밋(#215)에서 **같은 산식을 적은 곳을 즉시 grep** 했어야
    한다 — 화면만 고치면 감사가 그날부터 거짓 경보를 낸다(#147).
    ⚠️ 배선 회귀를 소스 문자열로 쓰면 이 항목을 설명하는 **독스트링이 대신
    만족**시킨다(#59b) — AST 로 본문만 보고, `dart_capex` 호출까지 셀 것.

### 실수 #289

289. **요약 줄이 판정 글자를 다시 쓰면 같은 결함이 두 번 세어지고, 하필
    엉뚱한 축이 붙는다**(2026-09-07 결산): 098070.KQ 는 결함이 ① 재계산
    하나뿐인데 `[② 교차출처(DART ↔ yfinance)] 판정: ❌ 불일치 1건` 이 따로
    떴다 — 종목별 요약이 ❌ 를 재사용하고, `audit_sweep._findings` 는 **바로
    위 섹션 제목**을 붙이므로 멀쩡한 ② 가 지목됐다. #250(판정 글자는 판정에만)
    ·#268(요약은 세기만)을 `fcf_audit` 에는 적용하지 않았던 것(#38·#147).
    ⚠️ **설명 문구에 써도 세어진다** — 첫 fix 가 `불일치 1건 — 위 ❌ 줄 참조`
    였고 sweep 은 줄에 그 글자가 있으면 결함으로 센다. 회귀가 잡았다(#91b
    재는 대상이 맞나). 글리프는 **한 자도** 안 쓴다.

### 실수 #290

290. **숫자만 세는 원장은 처방이 정반대인 갈래를 못 가른다**(2026-09-06 결산
    `probe 오류 42회`): 타임아웃·원천장애는 기다리면 되고, 요청한도는 호출을
    줄이고, 인증·키는 키를 갈아야 한다 — 42 만 보면 운영자가 짐작한다(#82·#279).
    `_exc_detail` 은 사유를 만들 줄 **이미 알았지만 일 1회 알림에만** 쓰이고
    원장엔 안 남아 결산이 못 읽었다(계산해 둔 판정을 표시까지 배선하지 않으면
    없는 것과 같다 — #123·#129·#189·#228 에 이은 같은 병).
    ⚠️ 갈래는 **재서** 붙이고 모르는 예외는 클래스명 그대로 둔다(#165) —
    낯선 낱말이 결산에 뜨면 그 자체가 '새 실패모드' 신호다.
    ⚠️ 소계 합은 항상 총계와 같아야 한다 — 갈래를 모르는 건수(배포 이전 원장)는
    버리지 말고 `갈래미상` 으로 남긴다(#45).
    ⚠️ `resultCode` 는 **코드까지** 싣는다 — 22(요청한도)와 30(키 미등록)은 같은
    예외 클래스지만 처방이 다르다.

### 실수 #291

291. **거짓 ❌ 를 없앤 fix 가 그 자리를 거짓 ✅ 로 채웠다**(2026-09-07, #288 을
    배포하기 전 독립 리뷰가 잡았다): 감사 ①(DART 재계산)은 `get_quarterly_series`
    가 **반환 직전 `_attach_fcf` 로 채운 그 dict** 를 같은 재료·같은 식으로 다시
    계산해 대조한다 — 산식을 하나로 모으자 **구조상 영원히 일치**가 됐다(리뷰
    실측 2,000회 불일치 0건). 늘 ✅ 인 축은 판정이 아니라 거짓 안심이다(#54·#41).
    더 나쁜 건 내가 같은 커밋에서 "이 축은 tautology 가 아니다 — 캐시·차분
    결함을 여전히 잡는다" 는 **틀린 독스트링**을 적은 것이다(#55·#286 지시서가
    자기 자신에 대해 사실이 아닌 것을 말한다). 그 자리를 실제 실패모드(누적
    오염 #96)로 바꾸고, tautology 라는 사실 자체를 **재는 회귀**로 못박았다.
    ⚠️ 일반화: 두 경로를 **단일 출처로 합치면** 그 둘을 대조하던 검사는 죽는다
    — 합치기 전에 "이 대조가 여전히 무언가를 재나"를 먼저 답할 것.
    ⚠️ **원천이 예외를 재포장하면 갈래 분류가 통째로 도달 불가**다(#20·#141):
    `customs._http_get` 이 HTTPError 를 `CustomsAPIError(...) from exc` 로 감싸
    429·403·5xx 가 전부 '원천응답' 한 통에 담겼다 — 내 테스트는 `HTTPError` 를
    **직접 만들어** 재서 그 사각을 못 봤다(#155 픽스처는 원천이 실제로 보내는
    모양대로). `__cause__` 를 풀고, 회귀도 제품이 만드는 그 예외를 태운다.
    ⚠️ 그리고 **형제 화면 셋째**(`fcf_probe`)가 옛 산식에 남아, 제품이 정상적
    으로 비운 기간을 '배선 결함' 이라 지목하고 있었다 — 거짓 경보는 다음
    라운드를 없는 버그 사냥으로 보낸다(#38·#147·#109).
    ⚠️ 배선 회귀가 없으면 **헬퍼 테스트 37개가 전부 green 인 채** `main()` 이
    옛 인라인 문구로 되돌아간다(리뷰 실측). 같은 파일의 형제(`mark_finding`)는
    #268 에서 이미 AST 로 호출을 못박아 뒀다 — 새 가드는 **형제가 어떻게
    지켜지는지 보고 같은 수준으로** 맞출 것.
    ⚠️ 테스트에 **날짜를 리터럴로 박지 말 것** — 원장 prune(14일)이 그 키를
    지워 며칠 뒤 무관한 커밋에서 빨간불이 된다(#249·#286 시한폭탄).

### 실수 #297

_`or 0` 이 판정을 뒤집는다 (2026-09-07)_

> CLAUDE.md §⛔ 과거 실수 #297 의 서사 전문.

```
297. **결측값을 `or 0` 으로 읽어 판정 조건이 조용히 면제됐다 — 그것도 그
    지표의 정의였다**(2026-09-07 시장타이밍 FTD, 사용자 "분산일·FTD 가 제대로
    입력되는지 꼼꼼히 봐줘"): `vol_up = (row.volume or 0) > (prev_volume or 0)`
    이라 **직전 봉의 거래량이 없으면 0 으로 읽혀** 어떤 거래량이든 '증가' 가
    됐다. 거래량 증가는 팔로우스루데이의 **정의**인데 그게 면제된 것이다 —
    실측으로 거래량이 1000→500 으로 **줄었는데도** `FTD_CONFIRMED · 품질점수
    80`(최고 등급)이 나왔다. `or 0` 은 '없음'을 '0'으로 바꾼다(#235·#242 의
    비교판 — 그 둘은 표시가 0 이 됐고, 여기선 **판정이 뒤집혔다**).
    ⚠️ 재료가 없으면 조건을 **통과시키지도 탈락시키지도 말고 셀 것** —
    `vol_unknown_days`·`unjudged` 로 몇 세션을 판정 못 했는지 남기고 화면이
    말한다(#54 대조 0건은 통과가 아니다 · #43).
    ⚠️ 원인은 **우리 폴백이 만든 구멍**이었다: 야후가 하루 늦으면 `_quote_tail`
    이 네이버 종가를 `volume: None` 으로 붙인다. 그 봉 하나가 자기 세션뿐
    아니라 **다음 세션의 판정까지** 막는다(전일 거래량이 없으므로) — 폴백을
    넣을 땐 그 폴백이 **채우지 못하는 칸**이 무엇을 망가뜨리는지 물을 것(#42a
    폴백은 버그를 숨긴다).
    ⚠️ 같이 잡은 표시 결함 셋: (a) `🟢 FTD 확정` 을 **날짜 없이** 띄웠다 —
    탐색 창이 41봉이라 두 달 전 신호일 수 있는데 오늘 일처럼 읽힌다. `ftd_date`
    는 계산해 놓고 렌더가 안 썼다(#123·#129·#189·#228 계열) (b) `🟢 FTD 확정`
    과 `위험도 HIGH` 가 나란히 뜨는데 설명이 없었다 → **FTD 이후 분산일 개수**
    만 사실로 적는다(몇 개부터 '압박' 인지는 원본이 안 정한다 — 판정을 대신
    내리지 않는다, #165) (c) `품질점수` 가 **O'Neil 원본에 없는 우리 자체
    산식**인데 가이드에 한 줄도 없었다(#32·#55) → 산식을 적었다.
    ⚠️ 그리고 TW·CN_A·HK 는 지수가 아니라 **ETF**(0050.TW·510300.SS·2800.HK)라
    거래량이 그 펀드 것이다 — IBD 분산일의 '기관 매도' 해석이 성립하지 않는데
    US·KR·JP 와 같은 카드에 같은 라벨로 떴다(#34 라벨에 기준을 박을 것).
    ⚠️ 뮤테이션에서: 상태 가드(`state != FTD_CONFIRMED`)를 지우는 변형이
    통과했다 — 픽스처가 `ftd_date` **없는** dict 라 날짜 가드가 대신 만족시켰다
    (#91c 깨지는 값까지 밀어 볼 것). 그리고 렌더 배선은 헬퍼 테스트가 못 잡아
    별도 렌더 테스트가 필요했다(#20).
```

### 실수 #292

_판정 축을 버리면 요약이 추측을 부른다 (2026-09-07)_

> CLAUDE.md §⛔ 과거 실수 #292 의 서사 전문.

```
292. **판정을 세면서 '어느 축인지'를 버리면 요약이 추측을 부른다 — 그리고
    그걸 검사한 내 셀프리뷰가 동어반복이었다**(2026-09-07 "② 교차출처 ❌
    불일치 1건도 확인해줘"): ② 는 멀쩡했다(❌ 는 ① 재계산의 재진술, #289 —
    형식으로 확정: `화면 … ≠ 재계산 …` 은 DART ① 전용이고 ② 는
    `DART …억 vs yfinance …억 ❌ 차이 N%` 라는 다른 줄을 찍는다). 진짜로
    답이 없던 건 `(판정불가 1건)` 이었다 — `flag()` 가 카운터만 올리고 축
    이름을 버려, 어느 축이 ❓ 였는지 전체 로그를 열어야 했다(#82 갈래는
    이름으로 · #123·#129·#189·#228 계산해 둔 판정을 표시까지 배선).
    13개 호출 전부에 축을 달고 요약이 `판정불가 3건 — ②교차출처(분기)×2 ·
    ④검산` 이라고 말하게 했다.
    ⚠️ **틀린 라벨은 라벨이 없는 것보다 나쁘다** — DART 클라이언트가 아예
    없는 조기 반환에 `③payload` 를 달아, 운영자를 `get_quarterly_series`
    로 보낼 뻔했다(진짜 원인은 자격증명). 라벨을 붙일 땐 **그 자리의 화면
    줄이 말하는 것과 같은지** 하나씩 대조할 것(#187b 틀린 로그가 헛걸음을
    만든다).
    ⚠️⚠️ **새 테스트 5개가 전부 AST 모양 검사라 정작 이 변경의 핵심 배선이
    무가드였다**(독립 리뷰 실측): `flag()` 안의 `append` 두 줄을 지워도 전부
    green — 요약이 다시 `판정불가 1건` 으로 되돌아가는 바로 그 회귀다(#20).
    같은 형태로 **인자 순서 뒤바꿈**(main)·**반환 dict 값 뒤바꿈**도 통과했다
    (둘 다 두 버킷이 서로 뒤집혀 찍히는 '틀린 라벨'). 모양이 아니라 **결과**로
    재는 행동 테스트 하나가 셋을 한꺼번에 잡는다 — 형제(`test_tautology_is_
    real_not_asserted`)가 이미 그렇게 하고 있었는데 새 가드만 수준이 낮았다(#291).
    ⚠️ 그리고 축 이름을 요약에 **삽입**하게 만든 순간, 옛 `verdict_line` 의
    닫힌 리터럴 집합을 덮던 전수 ❌ 가드가 **무력화**됐다 — 300줄 떨어진 13개
    리터럴 중 하나에 ❌ 를 넣으면 #289 가 그대로 재발한다(실측). 값을 바깥에서
    **주입받게 바꾸면 그 값의 가드도 같이 옮겨야** 한다.
    ⚠️⚠️ 그 대조를 자동화한 내 스캐너가 **동어반복**이었다 — 라벨을 찾는
    역탐색 시작점이 `flag` 줄 **자신**이라 라벨이 자기를 매칭해 13개가 전부
    `OK` 로 나왔다. 시작점을 앞줄로 옮기고 `say(` 만 보게 하자 그 1건이
    비로소 드러났다(#286 fires 테스트는 제품 함수를 태울 것 · #91b 재는
    대상이 맞나 — **내 점검 도구에서 같은 날 재발**). 검사를 만들면 "틀린
    상태를 실제로 재현해 ❌ 가 뜨는지" 부터 볼 것(#47).
```

### 실수 #293

293. **'대조 0건은 통과가 아니다' 가드를 한 갈래에만 걸었고, 파 보니 그 축은
    애초에 자기 자신을 대조하고 있었다**(2026-09-07 `fcf_audit` ① yfinance 축):
    VM 실측 098070.KQ 가 `① 재계산 ✅ 전 기간 일치(0건)` — 현금흐름표 8행을
    받았는데 대조 0건인데도 통과로 찍혔다(#54). 2026-08-22 에 같은 축에 넣은
    가드는 `not yq and not ya`(스냅샷이 통째로 빈 경우) **하나만** 막고 있었다.
    ⚠️⚠️ 그런데 그 0건을 ❓ 로 바꾸는 fix 를 독립 리뷰에 걸었더니 **더 깊은
    결함**이 나왔다: 옛 루프는 원천이 직접 준 FCF 행을 **건너뛰고 파생분만**
    다시 계산했는데, 파생분의 `fcf_from_row` 는 정의상 `fcf_from_parts` 그
    자체라 **구조상 영원히 일치**했다(리뷰 실측 4,589행 비교·불일치 0건 ·
    CAPEX 를 흔든 대조군은 3,023건이라 검사가 눈먼 게 아니라 정말 같았다).
    `❌ 불일치` 가지는 **도달 불가능한 죽은 코드**였다. #291 이 **같은 날**
    DART 축에서 지운 tautology 가 yfinance 쌍둥이에 그대로 남아 있었던 것
    — **한 축을 고칠 땐 형제 축이 같은 병을 앓는지 먼저 grep** 할 것(#38·#147).
    대응: 대조 대상을 **원천이 직접 준 FCF ↔ 우리가 만든 `OCF−|CAPEX|`** 로
    바꿨다(입력이 서로 달라 실제로 잰다). 못 대는 행은 사유를 갈래로 적고 ❓.
    ⚠️ 재료가 0인 이유는 갈래가 여럿이고(못 받음 / 원천이 직접 안 줌 / 영업CF
    없음 / CAPEX 없음 / 분모 0) 처방이 다 다르다 — **사유를 적기 전에 그
    사유가 몇 갈래인지부터 셀 것**(#82). 첫 fix 는 둘로만 갈라 "재료가 아예
    없음" 이라 적었는데 CAPEX 만 없는 행도 거기 앉았다(#292 틀린 라벨은 라벨이
    없는 것보다 나쁘다). 문구는 화면 각주와 같은 `bot.fcf.missing_reason`
    에서 가져온다(복제하면 갈라진다, #38).
    ⚠️ **총계는 소계와 같은 리스트에서 파생시킬 것**(#45) — 총계를 `len(yq)
    + len(ya)` 로 따로 세니 연간 행을 빼먹는 변형이 회귀 23개를 **전부
    통과**했다(소계 8건에 총계 5행). 건너뛴 행을 행마다 한 줄씩 모아 그
    길이를 쓰면 갈라질 수가 없다. 픽스처엔 **연간 행을 반드시** 넣을 것(#91c).
    ⚠️ `✅` 문구도 '전 기간' 이라 적으면 건너뛴 행을 뺀 모집단을 전체인 것처럼
    말한다(#45) — 대조한 수와 제외한 수를 같이 적는다.
    ⚠️ ❓ 는 sweep 이 세지 않으므로(❌ 만 결함, ⚠️ 만 사람 확인 — 실측 확인)
    이 정직함은 알림 노이즈를 하나도 안 늘린다. **정직하게 만들면 시끄러워
    지나**를 먼저 재고 판단할 것(#25·#260).
    ⚠️ 회귀엔 **반대 증거**를 같이 둔다 — 잴 수 있는 행이 여전히 ✅ 와 건수를
    말하는지, 그리고 **실제로 어긋나면 ❌ 가 뜨는지**를 안 보면 축을 통째로
    ❓ 로 바꾸는 변형이 통과한다(#25·#47).
    ⚠️ 그리고 이 결함은 **감사의 ❌ 만 보고 끝냈으면 안 보였다** — 같은
    실행의 ✅ 줄을 읽다가 나왔다(#187 로그를 훑을 것의 판정줄판).

### 실수 #294

294. **'미설정' 이라고만 적은 경고가 바로 다음 줄의 '로그인 완료' 와 모순됐다**
    (2026-09-07 VM `fcf_audit` 로그, 사용자 "KRX 로그인 모순도 env_why 붙여서
    고쳐줘"): `pykrx: KRX_ID/KRX_PW 미설정` 바로 뒤에 라이브러리가 `KRX 로그인
    완료` 를 stdout 으로 찍었다 — 둘 중 무엇이 맞는지 출력만으론 못 가르고,
    갈래마다 처방이 **완전히 다르다**(파일 못 찾음=cwd / 키 없음=.env 추가 /
    값 비었음=값 확인 / dotenv 미설치=설치). '없음' 만 말하는 진단은 추측을
    부른다(#82·#279) → `env_diag(*names)` 가 **채워진 키는 빼고** 없는 키만
    갈래로 적는다(값은 안 찍고 길이까지만, §Secrets).
    ⚠️ **VM 모순의 원인은 아직 안 쟀다 — 그러니 단정하지 않는다**(#12·#165).
    후보 둘: (a) `env_key` 가 첫 조회 실패를 `_TRIED` 에 넣고 다시 안 읽어
    그 뒤 `.env` 가 읽히면 경고만 남는 경우 (b) 지연 `load_dotenv(~/stock/
    .env)`(daily_kr_weekly·rone_client·dashboard_server 등)가 **once-only**
    경고 발화 **뒤에** 도는 경우 — pykrx 는 `os.environ` 으로 인증하고
    `env_key` 는 성공했을 때만 주입하므로 (b)가 더 그럴듯하다. `env_diag` 는
    원인을 말하는 게 아니라 **지금 다시 읽어 재서** 갈래를 댄다("지금 다시
    읽으면 있다 — 첫 조회가 실패해 캐시됨 / 이 프로세스에서 아직 조회 전").
    '미설정' 이라고만 적으면 운영자가 이미 있는 키를 넣으러 간다(#187b).
    ⚠️ **같은 스캔이 두 곳에 복제돼 있었다** — `env_key`·`env_why` 가 각각
    `.env` 두 경로를 도는 루프를 갖고 있어 한쪽만 고치면 두 자리가 같은
    상태를 다르게 말한다(#38). `_dotenv_lookup` 하나로 합치고 회귀가
    **AST 로 호출 1회**를 못박는다(리터럴 `"dotenv_values(p)"` 를 세면 주석
    한 줄에 빨간불이고 변수명만 바꾼 복제는 통과한다, #19·#59b).
    ⚠️ 호출부가 사유를 **문자열에서 냄새 맡게 하지 말 것** — 오류 갈래는
    반환값에 구조로 실어야 문구를 다듬어도 `env_key` 의 silent-fail 로그가
    안 죽는다(#19·#12).
    ⚠️ 그 '스캔은 하나뿐' 회귀가 처음 빨간불을 냈을 때 **내 계수 패턴이
    틀린 줄 알았다** — 실제로는 코드가 정말 중복이었다(#47 의 반대 방향:
    가드가 맞고 코드가 틀린 경우도 있다). 오탐이라 부르기 전에 **무엇이
    두 번째로 잡혔는지** 볼 것.
    ⚠️⚠️ **함수를 합칠 땐 반환 조건부터 대조할 것** — 옛 `env_key` 는 값이
    falsy 면 다음 `.env` 경로로 계속 돌았는데, 공용 스캔은 '키는 있으나 값이
    비었다' 에서 **즉시 반환**하게 짜여 뒤 경로의 진짜 값을 못 볼 뻔했다
    (배포전 셀프리뷰가 잡음, §Pre-commit 7a). 합치기는 '같은 일을 한 곳에서'
    지 '같은 결과' 가 아니다 — 조건·순서·조기반환을 하나씩 맞춰 볼 것.
    ⚠️ 배선은 **결과로** 본다 — `krx_login_ready` 가 `env_diag` 를 부르는지
    AST 로 재면 게이트만 꺼도 통과한다(#141·#292). 실제 로그 레코드에 갈래가
    실리는지 caplog 로 확인하고, "정상 키는 안 적는다"는 반대 증거도 같이
    둔다(#25).
    ⚠️⚠️ **독립 리뷰가 잡은 Blocking — 새 테스트가 운영자의 진짜 `~/stock/
    .env` 를 읽고 있었다.** 하네스가 cwd 만 격리하고 `Path.home()` 을 안 막아
    `_dotenv_lookup` 의 둘째 경로가 실제 자격증명 파일이었다. 그래서 **이 fix
    가 지시하는 조치("`.env` 에 KRX_ID/KRX_PW 추가")를 운영자가 하는 순간**
    `make test` 가 5건 빨간불이 되고 §Pre-commit 6('fail 시 commit 금지')으로
    무관한 커밋 전부가 막힌다 — 성공 조건이 뇌관인 시한폭탄이다(#67·#249·
    #291). 실측으로 재현·확인했다(키 있으면 5 failed → 격리 후 8 passed).
    **파일 경로를 읽는 테스트는 cwd 뿐 아니라 `Path.home()` 도 막을 것.**
    그리고 전역 캐시는 `clear()` 가 아니라 `monkeypatch.setattr` 로 갈아끼워
    복원되게 할 것(#30·#130).
    ⚠️⚠️ **함수를 합치며 예외 범위가 좁아져 단일 게터가 던질 수 있게 됐다**
    (리뷰 High): 옛 `env_key` 는 `find_dotenv(usecwd=True)`·`Path.home()` 까지
    통째로 감싸 로그만 남기고 `""` 를 냈는데, 새 스캔은 import 와
    `dotenv_values` 만 감쌌다 — cwd 가 지워지면 FileNotFoundError, HOME 이
    없으면 RuntimeError 가 **호출부 47곳**으로 나간다. 특히 `daily_kr_flow`
    의 `except Exception: pass` 안에서 던지면 `return None` 게이트를 건너뛰어
    막으려던 pykrx 로그폭주가 열린다. **합칠 땐 조기반환뿐 아니라 `try` 의
    범위도 대조할 것**(회귀: `env_key` 는 어떤 경우에도 안 던진다).
    ⚠️ 배선 가드는 **이름 열거가 아니라 전수 불변식**으로 — 첫 판은 4곳 중
    하나만 덮여 나머지 셋을 동시에 지워도 green 이었다. `bot/` 를 훑어
    "자격증명 이름 + 미설정" 을 적는 함수엔 `env_diag`/`env_why` 가 있어야
    한다로 바꾸자 **켜자마자 넷째 자리**(대시보드 수급 표 각주)를 잡았다
    (#24·#87a). 그 가드가 처음엔 **별칭 import**(`env_diag as _env_diag`)를
    못 보고 멀쩡한 배선을 '없다'고 했고, `get_docstring(clean=True)` 가
    들여쓰기를 지워 **규칙을 설명하는 독스트링이 스스로 걸렸다**(#47·#59b).
    ⚠️ 그리고 "값을 안 찍는다" 테스트가 **동어반복**이었다 — 비밀값을
    *채워진* 키에 넣었는데 `env_diag` 는 채워진 키를 건너뛰므로 애초에 출력
    후보가 아니었고, `환경변수(길이 N)` → `{v}` 누출 뮤테이션이 그대로
    통과했다. 누출은 **갈래마다** 막을 것(#286·#292).
    뮤테이션 9종 fail-before 확인.

### 실수 #298

298. **한 라벨이 네 갈래를 대표하는데 화면엔 그 라벨뿐이었다**(2026-09-07
    Breadth 확정 이력, 사용자 "8월말에 왜 현금대기인지 안알려줘? 그리고 이거는
    역추세·추세·회복·비추세중에 어떤건거야?"): `CASH`(현금 대기)는 **네 갈래**
    로 도달한다 — ① 역추세인데 낙폭이 트랜치(−12%)에 못 미침 ② 회복인데 조건
    충족 섹터 없음 ③ 비추세·추세인데 RS>0 섹터 없음 ④ 판정 불가. 처방이 다
    다른데 표는 `현금 대기` 하나로 묶었고(#82·#34), **구간 열은 아예 없어서**
    그 달이 네 구간 중 무엇이었는지 화면으로는 알 수 없었다 — `regime` 은
    기록에 **있는데** 표가 안 썼다(#123·#129·#189·#228 계열).
    ⚠️ 처방은 렌더타임 파생이다 — 저장된 (구간·상태·DD)에서 사유를 만들면
    **옛 확정 기록도 그대로 따라온다**(#270 백필이 공짜). 모르는 조합엔
    지어내지 않는다(#165).
    ⚠️ 그 문자열은 HTML escape 를 거치므로 `**볼드**` 를 쓰면 별표가 화면에
    그대로 나온다(실측) — 사유 문구는 평문으로.
    ⚠️ 열을 하나 늘리자 **열 개수를 리터럴로 박은 회귀 둘**이 깨졌다
    (`hdr[:7]` · `== 7`) — 계약은 "숫자 헤더는 우측정렬 · 헤더 수 = 셀 수"
    이지 "열이 7개" 가 아니다(#19·#67). 헤더에서 파생시켜 다시 썼다(#222).
    ⚠️ 그리고 같은 편집 실수를 **한 세션에 두 번** 했다 — 헬퍼 문자열이 앵커로
    끝나는데 `s.replace(anchor, helper + anchor)` 를 써서 `def` 줄이 중복
    삽입됐다(`post_ftd_note`·`decide`). 문법 오류로 즉시 드러났지만, AST 중복
    정의 검사(#59)가 있는 레포에서 같은 실수를 반복한 것이다 — 함수를 삽입할
    땐 앵커를 **한 번만** 쓸 것.

### 실수 #299

299. **멱등 키가 너무 굵으면 원천이 늦은 날 굳은 값이 영영 안 고쳐진다**
    (2026-09-07 Breadth 8월 확정, `--why` VM 실측이 발각): 2026-08 확정이
    `asof=2026-08-28`(금)인데 그 달 마지막 거래일은 **08-31**(월)이었다 —
    09-01 에 기록될 때 야후 시계열에 08-31 이 아직 없었고, `append_signal`
    의 멱등 가드가 **`month` 만** 봐서 나중에 그 봉이 들어와도 다시 쓰지
    않았다(#18 구워진 데이터 · #122·#136 야후가 하루 늦는 그 문제).
    ⚠️ 무해한 사고가 아니다 — 같은 프로브 출력에서 08-24 는 `과거 리더
    놀림목`(50% 투자), 08-25~31 은 `현금 대기` 였다. **어느 날을 월말로
    잡느냐가 신호를 바꾸고**, 그 기록은 회복 후보 풀(Top3 이력)의 원천이라
    오염이 뒤로 전파된다.
    처방: 멱등 기준을 (월) → **(월, 기준일)** 로 좁혀 더 **늦은 종가**가
    오면 정정본을 덧쓰고, 읽는 쪽이 달마다 가장 늦은 것만 남긴다. 그리고
    화면이 **어느 종가로 확정했는지** 적는다 — 월만 적으면 이 사고가 다시
    안 보인다(#43).
    ⚠️ 일반화: 멱등 키를 정할 땐 "이 키가 같은데 **내용이 달라질 수 있나**"
    를 먼저 물을 것. 달라질 수 있으면 그 축을 키에 넣어야 한다.
    ⚠️ 그리고 이 결함은 **진단을 심었기 때문에** 보였다 — 사용자 질문에
    답하려고 만든 `--why` 의 ⑤(그 달 마지막 거래일들)가 확정일(08-28)보다
    뒤에 08-31 이 있다는 걸 나란히 보여줬다. 답만 내고 끝냈으면 못 봤다
    (#51 나란히 놔야 보인다 · #187 판정줄 말고 같은 실행의 다른 줄도 읽을 것).
    ⚠️ 뮤테이션에서 또: 루프의 스킵 조건(`have.get(월) >= d`)을 옛 `월 in
    have` 로 되돌리는 변형이 **회귀 65개를 전부 통과**했다 — 헬퍼
    (`append_signal`)만 재고 수집기를 안 태웠기 때문이다(#20).
    ⚠️⚠️ 그리고 배포전 셀프리뷰가 **내가 방금 배포한 것**에서 #201 재발을
    잡았다 — 각주에 `class='si-note'` 를 쓰면서 그 페이지 번들(`_BS_CSS`)에
    정의를 안 뒀다(대시보드에 같은 이름이 있어도 이 페이지는 그 번들을 안
    쓴다, #273). #273 이 만든 CSS 가드가 못 잡은 이유는 그 가드의 페이지
    목록이 **`bot/dashboard.py` 페이지만 열거**하고 있었기 때문이다(#24) —
    `bot/` 에서 `<!doctype` 을 그리는 모듈은 10개다. 두 페이지를 목록에
    넣고, "완결 페이지 모듈은 목록에 있거나 부채로 명시" 를 전수 가드로
    걸었다(켜자마자 `us_pages` 를 잡았다, #87a).
    ⚠️ 그 새 목록 항목이 **처음엔 눈이 멀었다** — 확정 이력이 빈 픽스처라
    각주 블록을 한 번도 안 그려, 정의를 지워도 통과했다(#91c. 그 파일
    독스트링이 "빈 픽스처는 껍데기만 그린다" 고 이미 경고하고 있었다).

### 실수 #301

301. **한 봉만 잇는 보강은 다음 장이 열리는 순간 영영 못 잇는다 — 그리고 그
    생략이 조용했다**(2026-09-08 "이건 왜 지연되는거야?" KR·JP 기준 09-04 ·
    기대 09-07): 야후가 지수 종가를 하루 늦게 주면 `_quote_tail` 이 시세 한
    봉을 덧붙이는데, 붙일 자격을 **'시세의 전일종가 == 야후 마지막 봉'** 으로
    본다. 그래서 다음 세션이 열리면 시세의 prev 가 옮겨가 정렬이 영원히 안
    맞고, 빠진 봉은 다시는 안 채워진다. 2026-08-20(#37)에 같은 증상을 고쳤는데
    같은 화면이 두 번 안 바뀐 것이다 — 그때는 여유(grace)가 증상을 덮었고
    이번엔 보강의 **사거리**가 짧았다.
    ⚠️ 더 나쁜 건 생략이 `log.info` 한 줄로도 갈래를 안 남긴 것이다("정렬
    불가로 보강 생략(장중 추정)" 이라고 **원인을 단정**했다 — 장중일 수도,
    2세션 뒤처진 것일 수도 있고 처방이 다르다, #82·#165). 판정을 순수 함수
    (`tail_diag`)로 빼 갈래를 이름으로 부르고, 화면·로그·진단이 **같은
    사유 함수**(`tail_reason`)를 쓴다(#35·#38).
    ⚠️ 같은 증상 2회+ 는 추측 종료다(#12) — 다음 패치 대신 `--why` 를 심어
    (§Automation-first·#252) 어느 갈래인지 **재고 나서** 고친다. 문턱을 못
    쟀는데 고치면 엉뚱한 관문을 손본다(#107·#146).

### 실수 #303

303. **감사는 다섯 번 다 잡고 있었다 — sweep 이 세지 않는 글자로 찍었을
    뿐이다**(2026-09-08 "메인대시보드에것들 Delay 되는게 없는지 봐줘. 이것만
    벌써 다섯번째"): `audit_sweep._findings` 는 `❌` 만 결함으로 세고 `warn` 은
    `⚠️` 만 센다. 그런데 `macro_staleness_audit` 은 **도달 실패 · 관측 없음 ·
    라벨 판독 실패**를 `❗` 로 찍고 있었다(5곳) — 재무부가 며칠을 못 닿아도
    일일 결산이 **한 글자도 말하지 않는다**. 그래서 매번 사용자가 화면을 눈으로
    보고 먼저 물었다. 도구는 눈이 안 멀었고 **집계 규약이 갈린 것**이다
    (#250 판정 글자는 판정에만 · #24 새 글자는 열거된 집계 밖 · #268 을 한
    도구에만 적용한 것의 재발).
    처방은 생산부다 — 그 다섯을 `❌`/`⚠️` 로 바꾸고, `bot/scripts/*audit*.py`
    **디렉터리 전수**로 "sweep 이 세지 않는 판정 글자 금지" 가드를 건다(독스트링·
    주석은 걷어내고 본다, #59b — 규칙을 설명하는 글이 스스로 걸린다).
    ⚠️ 그 가드는 **열거형**이라 새 이모지를 지어 쓰면 못 잡는다 — '판정 위치의
    이모지'는 구조로 갈릴 수가 없어 감도를 택했고, 못 보는 축을 독스트링에
    밝혔다(#274).
    ⚠️ VM 실측이 갈래를 확정했다: `no_curve` = 재무부 XML **read timeout 6/6**.
    같이 드러난 비용 결함 — 실패를 캐시하지 않아 렌더 경로가 시리즈 3종 ×
    달 2개 = **6회를 매번 타임아웃까지** 기다렸다(#116 예산과 캐시는 한 세트).
    실패는 **짧게만**(10분) 믿는다 — 길게 믿으면 원천 장애 한 번이 하루를
    비운다(#152·#161). 그리고 도달 실패는 갈래를 이름으로 말한다(timeout /
    http4xx / network — 처방이 정반대다, #82·#282). 기본 UA(`python-requests`)
    도 통제 가능한 축이라 먼저 맞췄다(원인 단정은 아니다, #12·#165).
    ⚠️ 그리고 그 감사가 판정을 **재구현**하고 있었다 — 제품의 `fresher_diag`
    를 태우고 '최선' 은 시장타이밍 `_expected_session` 을 쓰게 했다(#35·#38·#169).
    ✅ 같은 실행에서 확인: KR·JP 지수 지연(#301)은 **야후가 따라잡아 해소**
    됐다(09-07·09-08 수신) — 즉 그건 원천 지연이었고 `_quote_tail` 의 사거리
    문제는 구조적 결함으로 남아 있다(다음에 야후가 하루 빠지면 또 난다).

### 실수 #304

304. **'실시간이라 기준일이 없다'가 22장을 판정 불가로 만들었다**(2026-09-08
    매크로 스냅샷, 사용자 "매크로 22카드 기준일부터 봐줘"): 가격·원자재·코인·환율
    카드는 `asof=''` 로 **아무 기준도 안 실었고**(설계상 의도였다), board_audit 은
    매일 "❓ 기준일 미표기 22" 를 찍으며 스스로 "판정 자체를 못 한다 = 가장
    위험하다"고 적고 있었다. 위험은 실재였다 — 네이버 값 풀 4종(idx/com/coin/fx)과
    yf 월간 배치가 **실패하면 전부** `_cached(..., ttl=86400)` 로 떨어져 최대
    24시간 낡은 값을 아무 표시 없이 돌려준다(소스로 확인). 규칙 10b 위반이다.
    ⚠️ 그런데 원천 응답에 시각 필드가 있는지는 **재지 않았다** — 우리 코드는
    `closePrice` 만 읽는다. 그래서 추측 대신 **아는 쪽에 물었다**(#64·#86):
    값이 실제로 온 **캐시 파일의 mtime**(`finviz_client.cache_age_sec` →
    `naver_marketindex.value_age_sec`)이 곧 수집 시각이다. 라벨도 '기준'이 아니라
    **'값 수집'** — 우리가 잰 건 우리가 받아온 시각이지 거래소가 그 가격을 찍은
    시각이 아니다(#165 안 잰 것을 단정하지 말 것 · #34 한 접두사가 두 뜻을
    대표하면 한쪽은 거짓말).
    ⚠️ 문턱은 **그 값을 채우는 캐시의 주기에서** 정한다 — 처음엔 15분 하나로
    두었는데 yf 월간 배치(TTL 1시간)를 쓰는 DXY 가 한 시간 중 45분을 '지연'으로
    띄웠다(독립 리뷰가 배포 전 실측: 40분 → stale). 내 E2E 픽스처가 5분이라
    그 구간을 한 번도 안 태웠다(#91c). 늘 뜨는 배지는 아무것도 안 재는 것과
    같다(#25·#260).
    ⚠️ **병합 캐리오버는 파일 mtime 을 거짓말로 만든다** — 지수 풀은
    `{**known, **fetched}` 를 다시 써서 원천이 빠뜨린 코드까지 '방금 받은 것'이
    된다. 나이는 파일이 아니라 **값이 알아야** 하므로 이번에 실제로 받은 것에만
    도장(`_at`)을 찍는다(#64).
    ⚠️ 값의 출처는 **분기 이름이 아니라 값으로** 정할 것(`_val_tag`) — 같은
    분기 안에서도 네이버 값 풀/히스토리 폴백/yf 월간이 갈린다. 나이를 못 잰
    경로는 ✅ 가 아니라 **판정 불가**로 남기고 사유를 말한다(#54·#82).
    ⚠️ 감사 판정을 인라인으로 두면 태워볼 수 없다 — `_audit_macro_snapshot_rows`
    로 빼서 값으로 고정했다(#176·#19). 그리고 payload 스키마가 바뀌었으니 30초
    스냅샷 캐시 salt 를 같이 올렸다(#18·#95·#198).

### 실수 #305

305. **실시간 값에 기준이 없다고 침묵하면 감사가 `기준 —` 만 찍는다 — #304 의
    변동성판**(2026-09-08 VIX): `fetch_volatility_snapshot` 이 네이버 실시간
    경로에 `date=None` 을 실어 화면·감사가 매일 `vix 15.3 · 기준 —` 이었다.
    #304 가 매크로 22장에 만든 **값 수집 시각**(캐시 mtime) 규약을 그대로
    쓰면 되는 자리였다 — 새 규약을 만들 게 아니라 **선행 사례를 찾는 것**이
    먼저다(§작업 원칙). 라벨은 `macro_snapshot.live_asof` 한 곳에서 온다(#38).
    ⚠️ 판정을 감사에 인라인으로 두면 화면과 갈라진다 — `vol_asof_label` 로
    빼서 화면·감사가 **같은 함수**를 부른다(#35·#169·#176). 그리고 나이를
    **두 번째 호출**로 물으면 그 사이 갱신된 값의 나이를 옛 값에 붙인다(#160)
    — `_fetch_vix_naver` 가 값과 나이를 같은 응답에서 묶어 돌려준다.
    ⚠️ 반환형을 바꿀 땐 **실패 sentinel 을 유지**할 것 — `None` 을 그대로 둬서
    `lambda: None` 스텁 7개가 살았다(#183 시그니처를 바꾸면 스텁이 무너진다).

### 실수 #306

306. **형제 위젯 중 하나만 몇 시간 전 라벨을 달고 있으면 그건 폴백이다 —
    화면이 말하지 않으면 사용자가 묻는다**(2026-09-08 ASIA 대만 00:57 vs
    일·중·홍 13:11): `fetch_tw_sector_movers` 는 live 가 비면 4일 창 저장분을
    복원하는데 `source` 가 'TWSE 類股' 로 같아 **폴백인지 알 수 없었다**
    (#42a 폴백은 버그를 숨긴다 · #136 payload 가 밝힌 원천을 화면이 따라야
    한다). `stale`·`stale_min` 을 싣고 렌더가 `저장분 … (12시간 전) ⚠️` 로
    말한다. 나이는 라벨만 보여주지 말고 **숫자로**(#202).
    ⚠️ 형제가 넷인데 한쪽만 다른 시각을 달고 있는 것 자체가 신호다 — 화면
    칸끼리 대조하면 외부 자료 없이 판정할 수 있다(#51).

### 실수 #307

307. **`0건` 은 갈래가 셋인데 화면도 로그도 한 마디도 안 했다**(2026-09-08
    실적 캘린더 US): `🇺🇸 미국 실적 0건` 옆에 KR 은 562건인데, 원천 부재 ·
    키 미설정 · 호출 실패가 전부 같은 `0건` 이었다(#82·#43). `_fetch_us_month`
    는 `if not key: return []` 로 **조용히** 끝났다. `us_month()` 가 (행, 사유)
    를 돌려주고 화면이 사유를 적는다 — 값만 꺼내는 얇은 래퍼는 남기되 화면은
    전체를 쓴다(#129 래퍼를 만들 땐 버리는 정보가 화면에 필요한지 먼저).
    ⚠️⚠️ **그리고 여기서 내가 틀렸다** — "빈 응답을 6시간 캐시해 원천 장애가
    반나절 빈 달력이 된다"고 적고 TTL 을 10분으로 줄였는데, 독립 리뷰가 전제를
    뒤집었다: **장애는 애초에 캐시되지 않는다**(예외 경로가 쓰기 전에 빠진다).
    고칠 수 있는 실패모드가 없는데 정당하게 0건인 달만 상류 호출이 **36배**가
    됐다(요청마다 라이브로 그리는 no-cache 경로다). 1시간으로 되돌렸다.
    교훈: **"이 완화가 실제로 어느 경로를 고치나"를 코드로 짚고 나서** 문턱을
    건드릴 것 — 재지 않은 이득을 위해 비용을 늘리는 것이 가장 흔한 형태다
    (#61 "이 파라미터가 비용의 어느 단계를 줄이나"의 반대 방향).
    ⚠️ 방어용으로 넣은 `if market == "us"` 게이트는 **도달 불가능한 죽은
    코드**였고 뮤테이션이 그대로 통과했다(#291) — 지우고 그 불변식
    (`_us_reason` 은 us 분기에서만 설정)을 AST 로 못박았다.

### 실수 #310

310. **한 봉 보강의 사거리는 1세션이다 — 그걸 `misaligned` 로 뭉뚱그리고
    있었다**(2026-09-08 #301 의 구조 결함): 야후가 2세션 이상 뒤처지면 시세
    한 봉으로는 정의상 못 잇는데, 같은 갈래로 찍혀 '장중이라 못 붙였다'와
    구별되지 않았다(#82). `sessions_behind` 로 재서 `too_far_behind` 를 갈랐고,
    사거리 밖이면 **시세를 부르지도 않는다**(순손실 요청 금지).
    ⚠️ 진짜 fix 는 폴백 조건이었다 — 네이버 **일봉**(날짜를 갖고 온다)은
    '행 수가 모자랄 때'만 걸려 있어 이 경우 한 번도 안 탔다. 조건을
    **'요구를 충족했나'**(= 신선도)로 바꿨다(#136). 정상일 땐 추가 HTTP 0.
    ⚠️ 세션 격차 판정 불가는 **0 이 아니라 None** 이다 — 0 으로 두면
    캘린더 없는 환경에서 보강이 통째로 죽는다(#54).

### 실수 #311

311. **CSS 가드 밖 페이지 8개를 덮자마자 하나 잡혔다**(2026-09-08): 렌더
    함수가 자기 원천을 직접 부르는 모듈(earnings/econ/fred/intl/naver/tw/us/
    dashboard_server)은 픽스처를 만들기 번거로워 부채로 남아 있었다 — 원천만
    스텁하면 다 그려진다. 켜자마자 `naver_pages` 의 `.th-sort` 가 **CSS 정의
    없이** 쓰이는 게 잡혔다(#87a 새 가드는 뭔가 잡는 게 정상). 그건 JS 가
    런타임에 커서를 붙이는 **훅**이었으므로 `js-` 접두로 스스로 밝히게
    했다(#273). `dashboard_server` 의 검색실패 페이지는 핸들러 메서드 안에
    인라인이라 태울 수 없었다 → `render_search_error` 순수 함수로 뺐다(#176).
    ⚠️ 컬렉터가 빈 리스트를 돌려주면 가드는 조용히 통과한다 — **몇 개를
    그렸는지 세는 회귀**를 같이 둘 것(#54). 소형 자기완결 페이지의 하한
    면제는 **크기를 단언**해 늘리려면 테스트를 고치게 한다(#24·#286).
    ⚠️⚠️ 그리고 **픽스처가 약해 결함이 전체 실행에서만 드러났다** — 첫 판은
    단독 green / 전체 red 였고(#128·#130 의 냄새) 원인을 재 보니 테스트
    오염이 아니라 **진짜 결함**이었다: `highlow_render.ind_dist_line` 의
    `class="ind-dist"` 는 레포 전체 참조가 그 한 줄뿐인 죽은 이름이었고,
    앞선 테스트가 업종 캐시를 데운 실행에서만 그 블록이 그려져 잡혔다.
    픽스처에 `ind` 를 넣어 **항상 그려지게** 하자 5개 페이지에서 동시에
    발화했다(#91c 픽스처가 충분히 센가). 단독 green / 전체 red 를 보면
    "테스트 오염"으로 단정하지 말고 **무엇이 달라져서 그려졌나**를 먼저 물을 것.
    스타일이 전부 인라인인 조각은 클래스를 각 번들에 복제하는 대신
    **이름을 떼는 것**이 맞다(#38·#273 지금 쓰는 곳이 전부 그 번들인가).

### 실수 #312

312. **내가 심은 테스트가 운영 계정에 과금하고 비용 원장을 오염시킬 뻔했다**
    (2026-09-08 독립 리뷰 Blocking): #311 의 페이지 컬렉터가 렌더 중에
    `highlow_render._kick_name_fill` → `chart_translate.translate_names_kr(
    cache_only=False)` 를 킥한다 — VM 처럼 키가 있는 환경에서 `make test` 를
    돌리면 **실제로 과금되고** 그 비용이 운영 원장(usage.jsonl → 대시보드 비용
    카드)에 들어가며, 가짜 티커(TW1·0001)의 한글명이 names_kr.json 에 영구
    캐시된다(#30 테스트가 운영 캐시를 오염시킬 수 있다 · #284). 실측 HTTP 13건.
    게다가 그 daemon 스레드는 mock 이 풀린 **뒤까지 살아** 진짜 원천을 친다.
    처방: 컬렉터 안에서 원천을 전부 스텁하고 `requests`·`yfinance` 를 마지막
    그물로 막은 뒤, **호출 수 0 을 회귀로 못박는다**(#54 — 늘면 그때 빨간불).
    ⚠️ 그 회귀를 '번역이 불렸나'로만 재면 **눈이 먼다** — 번역은 daemon
    스레드에서 도니 단언이 먼저 끝난다(실측: 킥 스텁을 지워도 통과). 동기
    지점인 **킥 자체**를 재야 경합이 없다(#128 시간·순서로 재지 말 것).
    ⚠️ 일반화: 테스트가 렌더를 태울 땐 **그 렌더가 무엇을 킥하는지**를 먼저
    물을 것. '읽기만 한다'는 렌더 함수도 백그라운드로 쓰기를 시작할 수 있다.

### 실수 #313

313. **모양 검사는 "호출은 남기고 결과를 버리는" 변형을 못 잡는다 — 고치려던
    바로 그 증상이 안 잡혔다**(2026-09-08 독립 리뷰 High): board_audit 이
    `vol_asof_label` 을 **부르는지**만 AST 로 재고 있어, 그 반환을 무시하고
    `기준 —` 로 되돌리는 변형이 142 tests green 이었다(#141·#292 의 재발).
    판정 줄을 순수 함수(`_vol_card_line`)로 빼서 **결과 문자열**로 잰다(#176).
    같은 라운드에서 같은 병 하나 더: `for mod in want: assert import_module(mod)`
    는 항상 참이라 컬렉터에서 페이지를 지워도 통과했다 — 모듈↔페이지 매핑을
    단일 출처로 두고 **집합 차이**로 잰다.

### 실수 #315

315. **곁들이 하나가 본체를 지웠다 — 넓은 `try` 는 폴백까지 같이 삼킨다**
    (2026-09-08 독립 리뷰 Low #19, VIX 카드): `fetch_volatility_snapshot` 의 VIX
    블록은 히스토리·현재값·나이·과거창이 **한 `try`** 안이라 `_live_age_fields`/
    `live_asof` 의 모양이 어긋나기만 해도 카드가 통째로 사라졌다 — 바로 아래
    yfinance 폴백도 같은 try 라 함께 죽고 남는 건 debug 한 줄뿐이었다(#12
    silent-fail 금지 · #42a 폴백은 버그를 숨긴다). 단계마다 따로 감싸 **덜
    중요한 것만** 잃게 하고(값 > 나이 > 과거창), 못 붙인 자리엔 사유를 남겨
    감사가 '판정 불가'로 집게 한다(#43·#54·#82). 일반화: `try` 를 넓힐 땐 "이
    안에서 **덜 중요한 게 던지면 무엇이 같이 죽나**"를 먼저 답할 것.
    ⚠️ 같이 다시 쓴 옛 단언 셋(#222): (a) 순서 단언이 `href="lookup/2467.TT"`·
    `data-name` 에 걸려 별칭을 티커 **앞으로** 옮기는 변형이 통과했다(실측, #75)
    — 태그를 걷은 **보이는 텍스트**로 잴 것 (b) 그 단언은 공백까지 박은
    정규식이었다(#19) → 생성 JS 는 파서만이 아니라 **실행**까지 태운다(#253)
    (c) 지역 변수 이름(`rec`)을 AST 로 박으면 이름 리팩터에 깨지고, 정작 같은
    이름의 **다른 레코드**를 넘기는 변형은 통과한다 — **객체 동일성**으로.
    ⚠️ "도달 불가한 가드"는 **호출부가 하나일 때만** 참이다 — `sessions_behind`
    의 앞선봉(→0) 분기는 `_quote_tail` 에선 못 닿지만 `fetch_index_history`
    에선 장중 부분봉(#40)으로 닿는다. 지우기 전에 호출부를 세고, 남길 거면
    **닿는다는 것을 값으로 증명**할 것(#291 의 반대 방향).
    ⚠️⚠️ 그리고 **부정 기억의 전제를 내가 틀렸다**(같은 날 독립 리뷰가 반증):
    `_resolve_yf` 가 성공만 기억해 후보가 전부 빈 티커는 갱신마다 순손실 호출을
    냈길래 "'없다'는 **답**은 기억하고 예외('못 물었다')는 안 기억한다"로 갈랐는데
    — yfinance 는 `hide_exceptions` 기본값 때문에 read timeout·5xx 에도 **예외
    없이 빈 프레임**을 준다(라이브러리 스스로 "possibly delisted" 라고 적는다).
    즉 빈 답은 두 갈래를 **구별해 주지 않으므로**, 예외 유무로 갈라 영구 기억하면
    야후 30초 블립 하나가 그 티커를 프로세스 수명 내내 굳힌다(화면은 값이 빈 채로,
    로그 한 줄도 없이). 일반화: **갈래를 못 재면 갈랐다고 가정하지 말고**(#165)
    시간으로 만료시킬 것 — 그러면 어느 갈래든 스스로 회복한다. 그리고 만료 기억을
    쓰는 동안에도 그 사실을 말할 것(#43). 내 회귀도 `history()` 를 `[]` 로 스텁해
    **틀린 전제를 그대로 굳히고** 있었다 — 스텁이 곧 원천의 실패 모양이면 그
    테스트는 결함을 시멘트로 바른다(#155 픽스처는 원천이 실제로 보내는 모양대로).

### 실수 #316

316. **확인 명령의 '스코프'를 추측했다 — 레포가 답을 갖고 있었다**(2026-09-08
    BeOn 리스너): 상태를 물으려고 `systemctl --user status trade-bot-beon-listener`
    를 안내했는데 `Unit ... could not be found` 만 돌아왔다. 유닛 이름은 맞았고
    **스코프**가 틀렸다 — `deploy/trade-bot-beon-listener.service` 는
    `WantedBy=multi-user.target` · `User=higgack` 인 **시스템** 유닛이고 레포
    도구도 전부 `--user` 없이 부른다. 즉 답은 레포에 있었는데 안 열어 봤다
    (#86 상태는 아는 쪽에 물어라 · #12). 그리고 그 오답은 **'없다'처럼 보인다**
    — 운영자가 유닛을 다시 깔러 갈 수 있었다(#82 갈래는 이름으로).
    일반화: 확인 명령을 인쇄하기 전에 **경로·스코프·인터프리터를 원천(유닛
    파일·systemd·레포 관례)으로 확인**할 것. #278 이 `cd` 누락을 코드로
    막았지만 그 가드는 **소스에 인쇄되는 문구**만 본다 — 대화에 타이핑한
    명령은 못 잡는다(가드의 못 보는 축, #274).
    ⚠️ 그래서 규율 대신 제품에 심었다(§Automation-first·#252 — 같은 확인이
    두 번째였다): `trade.scripts.listen_beon --why` 가 유닛 상태를 갈래로
    말하고(미설치/마스크/재시작 루프/미인증 exit=78/멈춤/정상) FloodWait
    **잔여 시간까지** 잰다. 판정은 telethon 없이도 태울 수 있게
    `trade/listener_health.py` 순수 모듈로 뺐다(#176 — 판정을 진입점 안에
    두면 의존성 없는 환경에서 회귀가 통째로 스킵된다).
    ⚠️ 그리고 **로그 시각을 못 읽으면 남은 시간을 단정하지 않는다**(#165) —
    "곧 풀린다"를 지어내면 운영자가 기다리다 만다. `systemd_facts` 도
    `timer=None` 을 받게 했다: 없는 타이머를 물으면 rc!=0 으로 판정 불가가
    되고 그건 '멈췄다'와 구별되지 않는다(#54).

### 실수 #317

317. **비용 원장이 '공짜'라고 말할 수 있었다 — 단가표가 두 벌 + 모르는 모델은
    조용히 ₩0**(2026-09-08, `or 0` 계열 전수 스캔에서): 이 레포에서 세 번 사고를
    낸 계열(#235 표시 · #242 비율 · #297 판정 뒤집힘)을 AST 로 54건 훑어 '없음 →
    판정 완화·사실 날조' 인 것만 골라 실측했다. `risk_gate`(이미 `is not None` 로
    걸러 도달 불가)와 `customs_scan`(관세청이 미확정 월을 **0 으로 채워 보낸다** —
    주석대로 맞다)은 **결함이 아니었고**, 남은 둘이 진짜였다.
    (a) 단가표(`_PRICING`)와 산식이 `bot/usage_tracker` 와 `trade/llm_usage` 에
        **각각** 있었다. 오늘은 한 자리도 안 틀렸지만(실측) 메인 비용카드는
        **둘을 합산**하므로 단가를 한쪽만 고치는 날 화면이 조용히 틀린다(#38).
        표시 환율(`KRW_PER_USD`)의 "keep in sync" 주석도 규율이라 단일 출처로
        묶었다(#119).
        ⚠️⚠️ **그리고 여기서 내가 리뷰 지적을 재지 않고 받아들여 틀렸다**:
        리뷰가 "메인 카드 1330 vs `/usage` 1380 분기" 라고 해서 통일했는데,
        실측해 보니 둘은 **다른 일**을 한다 — 1330 은 레거시 `cost_krw` 가
        **기록될 때** 쓰인 환율(`cheongyak_brief` 등이 `cost_krw/_USD_TO_KRW`
        로 canonical USD 를 적는 그 상수)이라 되읽을 때도 그걸로 나눠야
        왕복이 정확하고, 1380 은 **화면 표시** 환산이다. 통일했으면 과거 합계가
        3.6% 틀어졌다. 되돌리고 `_LEGACY_KRW_WRITE_FX` 로 이름을 갈라 회귀로
        고정했다. 일반화: **리뷰 지적도 재고 나서 채택할 것**(#12·#165) —
        같은 숫자가 두 군데 있다고 항상 중복인 건 아니다(#34).
    (b) 단가표에 없는 모델은 **100만 토큰을 쓰고도 ₩0 · 로그 한 줄 없음**이었다.
        모델 id 는 실제로 바뀐다(2.5→3.0) — 그날 비용카드가 '공짜'라고 말하고
        값이 다 '있어서' 어떤 감사도 안 걸린다(#284). 단가를 지어낼 수는 없으므로
        (#32) 0 은 두되 **모델 이름을 대서** 알리고(모델당 1회 — 늘 뜨는 경고는
        아무것도 안 재는 것과 같다 #25·#260) 원장에 `unpriced` 표식을 남긴다.
    ⚠️⚠️ **표식을 쓰기만 하고 정작 큰 화면에선 아무도 안 읽고 있었다**(독립
    리뷰가 잡음): 드리프트가 일어나는 곳은 NOAH 본체(분석·Screener·DailyByte)
    인데 배선한 건 trade 쪽 두 줄뿐이었다 — 계산해 두고 안 실으면 없는 것과
    같다(#43·#123·#189·#228). 더 나쁜 건 **원장에 쓰는 곳이 13곳인데 표식을
    붙이는 곳은 둘**이라, 표식만 믿는 판정은 나머지 11곳과 옛 레코드를 통째로
    놓친다(#24). 그래서 판정을 **읽는 쪽이 단가표에 직접 대조**하게 바꿨다
    (`is_unpriced_record`) — 원천에 물으면 쓰는 곳이 몇 곳이든 안 샌다(#86).
    ⚠️ "단일 출처로 만들었다"도 **거짓이었다**: 같은 요율이 `_PRO_IN`·
    `_FLASH_OUT` 같은 리터럴로 `bot/` 12개 모듈에 더 있다. 한 커밋에 다 옮기기엔
    회귀 위험이 커서 **기계가 대조**하게 했고(요율이 갈리면 회귀가 전 사이트를
    가리킨다), 문구를 사실대로 고쳤다 — 가드가 재는 범위를 넘어서는 주장을
    독스트링에 적으면 다음 사람이 그걸 믿는다(#55·#286).
    ⚠️ 그리고 **두 경로를 합치면 그 둘을 대조하던 검사는 죽는다**(#291 그대로):
    `cost_usd ≡ estimate_cost_usd` 가 된 순간 그 비교 테스트는 요율을 두 배로
    만드는 뮤테이션도 통과했다. 합친 뒤 남는 계약은 **표의 값 자체**다.
    ⚠️ 수치 주장도 과장이었다 — 실측 정정: 최대 상대오차 1e-20 이 아니라
    **4.30e-16**(1 ULP)이고 `round(…,6)` 기준 60만 표본 중 **25,697건**이 갈린다.
    "값이 안 바뀐다"고 쓰기 전에 **저장 정밀도로** 재 볼 것.
    ⚠️ 일반화: `X or 0` 은 **비교·나눗셈에 쓰일 때** 위험하다. 스캔은 그 두
    문맥만 보면 되고(#24 전수), 걸린 것마다 "없음이 판정을 **완화**하나 **강화**
    하나"를 물으면 대부분 안전한 방향(임계 필터·버전 게이트)으로 갈린다.
    ⚠️ 픽스처를 손으로 만들어 포맷터가 쓰는 키를 빠뜨렸다(실측 KeyError) —
    원천이 실제로 내는 모양(`collect()`)을 그대로 쓸 것(#155).

### 실수 #318

318. **감사가 제 요약을 결함으로 세고, 못 고칠 지연을 ❌ 로 찍었다**
    (2026-09-09 일일 감사 `❌ 2건` — 사용자가 그대로 붙여 줘서 드러났다):
    둘 중 **하나가 요약 줄**이었다. `liquidity_audit.summary_lines` 독스트링은
    "**세기만 한다**"고 적고 #250 까지 인용해 놓고, 본문이
    `위 표의 ❌ 표시 항목을 볼 것` 이라 sweep 이 그 **설명 문구**까지 셌다 —
    #289 에 "설명 문구에 써도 세어진다 · 글리프는 한 자도 안 쓴다"고 적어 둔
    바로 그 함정을 이 파일에만 안 고쳤다(#38·#147 한 곳을 고치면 형제를 즉시 grep).
    ⚠️ 그리고 남은 하나(BAA10Y 1일 뒤짐)는 **우리가 고칠 게 없는 것**이었다:
    #260 의 갈래(1주기=원천 공표 지연 ⚠️ / 2주기+=우리 문제 ❌)를 `liquidity_audit`
    이 안 써서 매일 못 고칠 ❌ 를 냈다. 판정을 `macro_cadence` 단일 출처로 올리고
    두 감사가 같은 함수를 쓰게 했다(옛 import 경로는 살려 둔다, #222).
    ⚠️⚠️ 더 나쁜 것: 그 감사는 FRED 의 `observation_end` 를 **이미 받아 오면서**
    판정엔 안 쓰고 **출력만** 했다 — 갈래는 그 전에 주기 휴리스틱이 정했고, 그래서
    판정 줄과 근거 줄이 다른 얘기를 할 수 있었다(#123·#129·#189·#228·#292 에 이은
    같은 병). 원천이 스스로 답하면 추정이 0 이다(#86·#28) → `stale_bucket` 이
    **원천이 보고한 마지막 관측일**로 가른다: 원천에 더 새 게 없으면 몇 주기든
    ⚠️(우리가 고칠 게 없다), 원천이 앞서면 1주기여도 ❌(**우리 수집이 뒤처졌다** —
    휴리스틱이 조용히 넘기던 경우다). 못 물으면 단정 말고 폴백하되 **폴백했다고
    밝힌다**(#12·#165·#82). 어느 갈래든 뒤처진 사실과 폭은 그대로 말한다(#41).
    ⚠️ 메타는 **한 번만** 받아 판정과 근거 줄이 나눠 쓴다 — 두 번 물으면 그 사이
    갱신된 값의 나이를 옛 값에 붙인다(#160·#61).
    ⚠️ 뮤테이션 둘이 픽스처가 눈이 멀어 통과했다(#91c): 버킷을 합치는 변형은
    화면 글자가 안 변해 **세는 수**를 봐야 잡히고, 루프 잔여 상태(#114) 변형은
    전 항목이 지연이면 매번 덮여 **신선한 항목을 뒤에 둬야** 발화한다. 그리고
    그 신선 항목의 `unit` 을 실제 카탈로그(`"M USD"`, 공백 포함)와 다르게 적어
    단위 검사가 멀쩡한 값을 ❌ 로 찍어 테스트를 오염시켰다(#155).

### 실수 #319

319. **확인 명령의 따옴표를 손으로 조립했다가 멀쩡한 가드가 '거짓'이라고
    보고했다**(2026-09-09 단가 미등재 판정): 겹따옴표 `-c "…"` 안에 `'"'"'`
    를 썼는데 그 idiom 은 **홑따옴표 문자열 안에서만** 성립한다 — 키가
    `model` 이 아니라 `"model"` 이 되어 `rec.get("model")` 이 None 이고 판정이
    `False` 로 나왔다. 오류가 아니라 **그럴듯한 판정값**이라 하마터면 '가드가
    눈멀었다'로 없는 버그를 쫓을 뻔했다(#252 의 따옴표판). 값을 넘기는 확인은
    겹따옴표 `-c` 대신 **quoted heredoc**(`python3 - <<'PY'`)으로 줄 것 —
    escape 가 없어 조립 사고가 성립하지 않는다.
    ⚠️ 손으로 조립한 진단은 제품 코드로 검증되지 않는다. 모델 id 는 실제로
    드리프트하므로(2.5→3.0) 이 확인은 반복된다 → 명령을 건네는 것으로 턴을
    끝내지 말고 `--check` 를 같은 턴에 심을 것(#12·#252).
    ⚠️ 그 진단이 `load_records()` 를 부르면 **운영 원장을 다시 쓴다**(읽으면서
    로테이션 + 롤업 적산) — 진단이 자기가 읽을 신호를 오염시키면 안 되므로
    (#264·#283) 읽기 전용 스캔을 따로 뒀고, 회귀가 31일 전 레코드로 그 경로를
    실제로 태운다(#91c). 그리고 대조 0건은 ✅ 가 아니라 ❓ 다(#54).
    ⚠️⚠️ **그 `--check` 가 배포전 독립 리뷰에서 여섯 군데 걸렸고, 그중 하나는
    어제 배포분(#317)에 이미 들어 있던 것이었다**: 미등재 표본으로 **실제 모델
    id**(`gemini-3.0-pro`)를 썼기 때문에, 화면이 시키는 처방("_PRICING 에
    추가")을 이행하는 순간 회귀 9건이 빨간불이 되어 §Pre-commit 6 으로
    **무관한 커밋까지 전부 막힌다**(실측). 성공 조건이 뇌관인 시한폭탄이다
    (#294·#67·#249). 표본은 요율표에 실릴 수 없는 **합성 이름**이어야 하고,
    그 표본은 제품 상수 하나(`_UNPRICED_SAMPLE`)에서 온다 — 테스트마다
    복제하면 또 갈린다(#38). 일반화: 진단이 **처방을 인쇄**한다면 "그 처방을
    이행한 뒤에도 이 검증이 green 인가"를 회귀로 못박을 것.
    ⚠️ 같은 리뷰의 나머지: 원장 판정을 `not is_priced(m)` 로 재서 **화면이 쓰는
    술어**(`is_unpriced_record`)와 갈라져 비용카드가 과소집계 중인데 CLI 가
    초록불을 줬고(#35) · 읽다 끊긴 부분 통계를 완결인 척 ✅ 로 찍었고(#41·#54) ·
    `unknown`(기록 경로 폴백)에 이행 불가능한 처방을 달아 영구 ❌ 를 만들었다
    (#82·#260) · '파일 없음'과 '비어 있음'을 같은 문구로 적었다(#82).
    ⚠️⚠️ **그리고 심자마자 실제로 뭔가 잡았다**(VM 실측: 원장 6,849콜 중 12콜이
    `model="unknown"`). 그런데 그 갈래를 `--check` 에만 만들고 **화면 4곳**
    (비용카드·`/usage`·trade 2곳)은 그대로 '단가 미등재' 라고 적고 있었다 —
    `unknown` 은 `_PRICING` 에 넣을 수 있는 이름이 아니니 운영자를 요율표로
    보내는 **이행 불가능한 처방**이다(#34 한 라벨이 두 갈래를 대표하면 한쪽은
    거짓말). 한 화면을 고쳤으면 같은 것을 말하는 화면을 즉시 grep 할 것
    (#38·#147 — 이 항목 안에서 같은 실수를 한 라운드 만에 반복했다).
    판정은 `split_unpriced` 단일 출처로 두고(trade 는 호출부가 모델명을
    명시해 그 갈래가 구조상 안 생기므로 그대로 뒀다 — 잊은 게 아니라고
    독스트링에 적었다, #55). 그리고 갈래를 밝히기만 하면 "그래서 얼마나·
    언제냐"가 바로 온다 → 토큰 합과 KST 기간을 같이 싣는다(#202) — 안 실으면
    다음 라운드에 또 손으로 명령을 조립하게 되고, 그게 이 항목의 사고다.
    ⚠️⚠️ **그 갈래 분리가 배포전 독립 리뷰에서 넷 더 걸렸고, 첫째가 가장
    나빴다**: 갈래를 나누며 '실제 비용은 더 큼' 을 **요율 갭 쪽에만** 남겨,
    원장이 `unknown` 뿐인 VM 실제 모양(12콜)에서 그 경고가 **통째로 사라졌다**
    — 배지의 존재 이유가 카드가 '공짜'라고 말하는 걸 막는 것인데(#284) 갈래를
    나누다 그걸 잃었다. **두 갈래 모두 ₩0 으로 집계되므로 그 사실은 갈래와
    무관하다** — 갈려야 하는 건 **처방**이지 사실이 아니다(#82). 일반화:
    한 문구를 둘로 나눌 땐 "**두 갈래에 공통인 사실이 어느 한쪽에만 남지
    않는가**" 를 먼저 물을 것.
    ⚠️ 나머지 셋: `split_unpriced` 가 **model 이 빈 레코드를 어느 버킷에도
    안 넣어**(`is_unpriced_record` 는 이름이 있어야 True) CLI 의 `unrecorded`
    와 수가 갈렸고(#38 → `counts_as_unpriced` 단일 술어) · 레코드 하나의 `ts`
    가 숫자가 아니면 **스캔이 통째로 중단**돼 뒤의 진짜 요율 갭이 가려졌다
    (JSON 파싱 실패는 레코드 단위로 넘기는데 숫자 변환만 루프 전체를 죽였다,
    #315) · 배지가 **재지 않은 창**('원장 30일')을 적었다 — 로테이션은
    `/usage` 를 칠 때만 도는 유일한 경로라 파일은 그보다 길 수 있다(#165).
    그 창 라벨은 **하루에 두 번** 뒤집혔다('누적'→'30일'→창 주장 금지) —
    라벨을 고칠 때마다 "이건 우리가 잰 것인가"를 물었으면 한 번에 끝났다.

### 실수 #320

320. **진단이 아는 것을 화면이 모르면 사용자가 매번 물어야 한다 — 그리고 '왜
    그랬나' 는 원장이 이미 알고 있었다**(2026-09-09 `--check` v2 VM 실측:
    `모델 미기록('unknown') 12콜 · 토큰 182,714 · 2026-06-19 23:24 ~ 23:27
    KST`): CLI 는 그게 **82일 전 3분짜리 한 건**임을 아는데 비용카드·`/usage`
    는 `모델 미기록 12콜(현재 원장)` 뿐이라 **지금 진행 중인 문제로 읽힌다**.
    계산해 두고 표시에 안 배선한 것 — #123·#129·#189·#228·#292 계열이고,
    하필 그 계열을 고치던 커밋(#319)에서 냈다. 규칙: 진단과 화면이 **같은
    사실**을 말하면 진단이 든 더 풍부한 필드(구간·규모)를 화면에도 실을 것.
    ⚠️ 그리고 "12콜/3분/182,714토큰이면 종목분석 한 번처럼 **보인다**" 는
    추론이지 측정이 아니다(#12) — 레코드가 `subsystem` 을 들고 있고(분석
    경로는 **무태그**로 적힌다) 같은 구간의 이웃 호출도 원장에 있다. 짐작
    대신 **아는 쪽에 물어**(#86) `--check` 가 둘 다 찍게 했고, 창을 넓혔으면
    넓혔다고 밝힌다(#34).
    ⚠️ 이웃 스캔이 **실패**했는데 '이웃 없음' 이라 적으면 거짓이다 — 판정
    불가와 사실은 다른 말이다(#54·#82, 배포전 셀프리뷰가 잡았다). 상위 5종만
    적을 때도 **자른 사실**을 말한다(#45 나열 합 ≠ 총계). 그리고 '없음'은
    **창 안에서만** 사실이다 — 창 밖을 두고 '원장에 안 남았다' 고 적으면
    재지 않은 원인을 단정하는 것이다(#165, 독립 리뷰가 창 밖 형제로 재현).
    ⚠️ 수를 `"2" in txt` 로 재면 **`gemini-2.5-flash` 의 2** 가, `"1"` 은
    단가표의 `1.25` 가 대신 만족시킨다 — ×7·×99 뮤테이션이 통과했다(#75).
    계수 단언은 `"screener 1콜"` 처럼 **값을 집고** 그 줄만 잘라서 볼 것(#55).
    ⚠️ 문구를 두 화면에 각각 적으면 한쪽만 고쳐진다(#38·#147, 실제로 그랬다)
    → `unpriced_notes` 단일 출처로 올렸다. 그러자 아무도 안 읽는 stats 키
    둘이 생겼고 그걸 읽던 테스트는 **동어반복**이 된다(#291) → 키를 지우고
    화면 문구로 다시 썼다(#222).
    ⚠️ 그 다시 쓴 테스트에 "원장 레코드로 태운다"고 적어 놓고 코드는 여전히
    stats 를 **주입**하고 있었다(#55) — 설명을 고칠 땐 그 문장이 참인지
    코드로 확인할 것.

### 실수 #321

321. **감사가 원천을 다시 받으면 자기가 만든 장애를 보고한다 — 그리고 '읽기
    전용' 배너가 그 사실을 가린다**(2026-09-09 🔋 Bollinger 보드 배포전 독립
    리뷰): 새 감사 섹션이 매일 6시장 `build_market` 을 불러 ~1,800종목을
    야후에서 **다시** 받고 있었다. 3시간 보드가 이미 받아 저장한 값인데다,
    그 부하가 `yf_paused` 를 건드리면 감사가 **자기가 만든 ❌** 를 보고한다.
    감사가 물을 것은 "보드가 최신을 기록하고 있나"이고 그 답은 이미 파일에
    있다 — 보드가 멈추면 기준일이 굳어 판정이 잡는다(#35·#169 감사는 화면이
    쓰는 그 경로를, 여기선 화면이 **쓴 결과**를 읽는 것이 그 경로다).
    ⚠️ 같은 리뷰의 짝: `--why` 배너가 '읽기 전용'이라 적었는데 그 경로가
    시총·한글명 보강까지 타서 비-KR 은 **과금되는 LLM 번역**을 부를 수 있었다
    (#284·#312) — 그리고 내 회귀는 **시계열 파일만** 재서 눈이 멀었다(#313
    모양이 아니라 결과로). '안 쓴다'는 주장은 무엇을 안 쓰는지까지 적어야
    참이 되고, 그 주장마다 **호출 0 을 스파이로** 못박아야 한다.

### 실수 #322

322. **한 페이지에 '잠정/확정' 정의가 넷, 시각이 셋 — 그리고 진단은 다른 저장소를
    열고 있었다**(2026-09-09 "수출입 대시보드가 정말 문제가 많아. 전체적으로 다시
    점검"): 헤더=텔레그램 채널 · 🟢 박스=OpenAPI · 산업트렌드=달력(KST) · 전체
    보고서=달력(**서버 로컬** `date.today()`) — 같은 달을 15일 00~09시 KST 사이에
    두 표면이 다르게 불렀고(#38), 헤더 `갱신` 만 UTC 였다(규칙 10a). 🟢 박스는
    데이터 창(2026-08·전월)만 적고 **언제 받았는지**는 안 적어 수집기가 멈춘 날과
    정상인 날이 같아 보였다(#304·#43·#228 보이는 줄로). 가장 큰 섹션
    (`_load_industry_html` = 잠정 속보+산업트렌드)과 형제 페이지 4종 재생성은 bare
    `except` 로 단서 0 이었다 — 형제 `_load_heatmap_html` 은 이미 경고를 남기는데
    이쪽만 안 했다(#12·#38). 감사(`dashboard_audit`)는 그 어느 것도 세지 않아
    사용자가 매번 눈으로 먼저 잡았다(#303).
    ⚠️⚠️ 그리고 전날 심은 `--why` ⑧ 이 `customs.session(db)` 로 **store.db** 를
    열고 있었다 — customs_provisional 표는 customs.db 에 산다. 진단이 늘 '저장된
    잠정 신호 없음' 을 찍고 `ensure_schema` 가 store.db 에 빈 표까지 만들 뻔했다
    (#35·#169·#313 감사·프로브가 화면과 다른 경로 — 이번엔 **저장소**가 달랐다).
    대응: 사실 수집을 `header_facts` 한 함수로 빼 `--why` 와 감사 ⑦ 이 같은 것을
    보고(#176), ⑥ 은 화면 박스가 읽는 `load_fetched_at` 을 그대로 센다(#35).
    일반화: 새 진단을 만들면 "이게 **화면이 읽는 그 파일**을 여는가"를 경로까지
    확인할 것 — 함수 이름이 같아도 기본 인자가 다른 DB 를 가리킬 수 있다.

### 실수 #323

323. **공용 파일의 줄 수를 전용 DB 와 비교하면 판정이 영영 한 갈래에 고인다 —
    그리고 내가 그 오진을 사용자에게 그대로 전달했다**(2026-09-10 수출입 헤더):
    `--why` 가 `⑨ ingest — inbox 엔 DB 최신 이후 438줄이 있는데 DB 에 안 들어옴` 을
    찍어 dashboard-refresh 를 보게 했는데, VM systemd 로그는 그 서비스가 **매 사이클
    정상 종료**(전 패스 `status=0/SUCCESS`)였고 ingest 계정도 한 줄을 안 흘리고
    있었다 — 실측 `7,499(main) + 387(형제 DB) = 7,886(grouped)` 로 딱 맞는다.
    원인: `inbox.jsonl` 은 관세청 BeOn + 나쁜양파 15종 **공용**인데 `store.db` 는
    관세청 전용이라, 줄 수를 그냥 세면 다른 소스 트래픽이 늘 '안 들어간 줄' 로
    잡힌다(#45 총계와 소계가 다른 모집단). 진짜 상태는 `channel_quiet` 였다.
    대응: 갈래를 ingest 가 **실제로 쓰는 게이트**(`parser.parse_caption`)로 가르고
    (#35), 화면은 두 모집단을 나란히 찍는다(#45 둘 다 말할 것). 파서를 못 부르면
    폴백하되 폴백했다고 밝힌다(#12·#165).
    ⚠️ **그리고 나는 `activating/start` 스냅샷 하나를 보고 "서비스가 물려 있다"고
    사용자에게 단정했다** — 렌더가 3분 걸려 5분 주기의 절반을 차지하니 그 상태는
    **정상 실행 중**이었다. 순간 상태로 지속 상태를 말하지 말 것: `ActiveState` 는
    표본이고, 지속 여부는 `journalctl` 의 시작·종료 쌍이 답한다(#86 아는 쪽에 물어라).
    ⚠️ 픽스처가 눈이 멀 뻔했다 — 내가 **지어낸 캡션**이라 KR 표본도 파서가 None 을
    줘서, '필터가 걸렀다' 가 아니라 '아무것도 파싱 안 됐다' 로 통과할 뻔했다
    (#155·#91c). 픽스처가 실제로 두 모집단을 가르는지 **먼저 단언**하고, 반대 증거
    (진짜 ingest 지연은 여전히 잡히는가)를 같이 둘 것(#25·#47).
    ⚠️ 갈래를 맞게 뒤집어도 **사유 문구가 거짓이면 처방이 틀린다** — 파일이 439줄
    있는데 "파일 없음/빈 파일" 이라 적어 운영자를 경로 확인으로 보낼 뻔했다(#292).
    ⚠️⚠️ **배포 직후 실측이 한 겹을 더 벗겼다** — 관세청 모집단으로 갈랐더니 `21줄`
    이 남아 판정이 여전히 `ingest` 였는데, 같은 VM 의 ingest 카운터는 `inserted:0 ·
    already_present`(= 이미 있는 행)였다. inbox 의 `date` 는 **중계 시각**이고 DB 의
    `posted_at` 은 `forward_origin_date`(원 게시 시각)라 **시계가 다르다**: 08:47 글을
    08:59 에 전달받으면 시각 비교로는 '나중 줄' 이다. ingest 의 멱등 키는
    `(source_chat_id, source_message_id)` UNIQUE + DO NOTHING 이므로 **식별자로
    세야** 한다(#35). 일반화: '아직 처리 안 됨' 을 **시각으로 재지 말 것** — 두 시각이
    같은 시계인지부터 묻고, 아니면 제품의 멱등 키로 물어라.
    ⚠️ 그리고 `message_id` 가 없는 줄은 **식별 불가**지 미적재가 아니다 — 모르는 것을
    결함으로 세면 없는 결함을 만든다(#54). 따로 세어 화면이 밝힌다.
    ⚠️ 픽스처가 또 두 번 눈이 멀었다: (a) 손으로 짠 `INSERT OR IGNORE` 가 NOT NULL
    위반을 **조용히 삼켜** 아무것도 안 심었다 → 제품 삽입 경로(`alert_to_row` +
    `upsert_alert`)를 쓰고 **심겼는지 되읽어 단언**할 것 (b) stub 만 두고 alerts 표를
    비워 둔 앞선 픽스처는 이미 적재된 행을 '미적재' 로 만들었다(#155).
    ⚠️ `sqlite3.Connection` 은 C 불변 타입이라 메서드 monkeypatch 가 안 된다(실측
    TypeError) — 래퍼로 감쌀 것. 그리고 `header_facts` 는 `open_db` 를 **함수 안에서**
    import 하므로 모듈 속성이 아니라 **원천 모듈**을 갈아끼워야 한다.
    ⚠️ 판정이 확정된 뒤(`DB 에 없는 것 0건 · channel_quiet`) 같은 출력에서 두 가지가
    더 나왔다: (a) ④ 는 `inbox 최신 08-28`(전 소스)인데 ⑨ 는 `inbox 최신이 50일 전`
    (관세청)이라 **한 화면의 두 줄이 다른 말**을 했다 — 판정 문구는 자기가 쓴 모집단을
    이름으로 밝힐 것(#34) (b) 더 중요한 건, `trade.bot` 한 프로세스가 관세청 BeOn +
    나쁜양파 15종을 **같은 채널로** 받아 inbox 에 쓰는데 **16개 소스가 13일째 전부
    조용**했다는 사실이다. 그건 원천 채널이 아니라 중계 경로 신호인데 ⑦ 이 그 중계
    리스너(beon·badonion) 둘을 **아예 안 묻고** 있었다(#316 스코프를 추측하지 말 것).
    일반화: '한쪽이 조용하다' 를 말하기 전에 **그 파일에 쓰는 다른 소스들도 조용한지**
    볼 것 — 전부 조용하면 원천이 아니라 공용 경로다.
    ⚠️⚠️ 배포전 독립 리뷰가 **내가 '읽기 전용' 이라 적은 그 진단에서 쓰기를** 찾았다:
    `header_facts` ⑧ 이 존재 확인 없이 `customs.session()` 을 열어 customs.db 와
    스키마를 만들고 있었다(#264). 형제 둘(`_load_industry_html`·`audit_provisional`)은
    이미 `exists()` 로 막고 있었는데 새 코드만 안 했다(#38). 저자 테스트가 못 잡은
    이유는 둘 다 `customs.session` 을 monkeypatch 해 **진짜 open_db 가 한 번도 안
    돌았기** 때문이다(#20 스텁은 배선을 못 잰다) — 파일이 생기는지 **파일로** 볼 것.
    그리고 그렇게 생긴 빈 DB 는 다음 날부터 `수집 시각 미기록 ❌` 를 영원히 낸다:
    키(`TRADE_DATA_GO_KR_KEY`)가 없으면 수집이 **설계상** 안 도는데도 ❌ 였다(#260)
    → 키 유무로 갈라 ⚠️ 로 사실만 적고 결함으로 세지 않는다(#41 사실은 그대로).

### 실수 #324

324. **한 문구가 갈래 셋을 대표하면 사용자를 엉뚱한 데로 보낸다 — '수집 창 밖'**
    (2026-09-10 볼린저 KR·JP, 사용자 "한국, 일본 왜 9/9 가 수집밖이야? 이해가 안가네"):
    카드는 `기준일 2026-09-09 · 21종목`(저장분, 350/351 전수 스캔)인데 표 자리엔
    `2026-09-09 은 이번 수집 창 밖이라 종목 표를 만들지 못했습니다` 였다. **창은
    3개월이라 창 크기는 원인이 아닌데** 문구가 그쪽을 가리켰다(#292 틀린 라벨은
    라벨이 없는 것보다 나쁘다). 실제 갈래는 셋이고 처방이 다르다(#82): 이번 실행이
    그 날짜를 **잠정(미확정)** 으로 분류 / 이번 **원천 데이터에 그 날짜가 없음**
    (야후가 KR·JP 에서 하루 늦는 알려진 증상 #301·#310) / 그 둘이 아닌데 없음.
    대응: `rows_gap_reason` 순수 함수가 갈래를 이름으로 부르고 **숫자를 같이**
    적는다(이번 원천 최신 봉 · 기대 완결 세션) — 다음 주기 출력이 곧 측정이 된다.
    카드가 저장분(마지막 거래일)에서 온다는 것도 같이 밝힌다(#45 두 모집단).
    ⚠️ 배선이 무가드였다 — 렌더 테스트가 `rows_reason` 을 **손으로 넣어** 옛 문구로
    되돌리는 변형이 통과했다(#20). `build_market` 을 원천 스텁으로 **오프라인 E2E**
    로 태워(저장분엔 09-09, 원천은 09-08 까지) 그 상태를 재현해야 발화한다(#91c).
    ⚠️ 사유 문구에 `**볼드**` 를 쓰면 HTML escape 를 거쳐 별표가 그대로 찍힌다(#298).

### 실수 #325

325. **사유를 갈라 적는 것으로 끝냈다 — 사용자가 원한 건 표였다**(2026-09-10 볼린저
    KR·JP, #324 배포 직후 "그러면 이해가 안가는게 왜 돌파종목들이 안나오는거야?
    나와야지. 안그래?"): 카드·차트는 저장 시계열(마지막 거래일)에서 오는데 **표만
    저장하지 않고 이번 실행의 원천에서** 만들었다 — 원천이 하루 늦는 실행마다 카드는
    `21종목` 인데 표는 빈칸이었고, #324 는 그 빈칸에 붙는 문구만 정직하게 만들었다
    (#45 카드와 표가 다른 저장소 · #43 빈칸에 사유를 적는 것은 절반이다). 표도 최근
    5세션치를 저장(`rows_<M>.json`)하고, 이번 실행이 그 날짜를 못 만들면 저장분을
    **수집 시각과 함께** 보여 준다(#136 payload 가 밝힌 원천을 화면이 따른다).
    일반화: "왜 안 나와" 에 문구를 고치는 답을 내기 전에 **그 값을 만들 재료가 다른
    저장소에 이미 있는지** 물을 것 — 있으면 사유가 아니라 값을 보여 줘야 한다.
    ⚠️ 독립 리뷰(#324 diff): 호출부에서 `provisional`/`expected` 를 None 으로 바꿔도
    회귀 7개가 전부 green 이었다 — 헬퍼 테스트는 배선을 못 잰다(#20). 기대 세션이
    09-08 로 물러난 상태를 `build_market` 으로 재현해 갈래 (a) 가 **실재**함을 값으로
    고정했다. 그리고 창 슬라이스를 지우는 변형은 픽스처(72행)가 창(120)보다 짧아
    통과했다 — 창보다 **긴** 픽스처여야 발화한다(#91c).
    ⚠️ 페이지 전체 grep 은 ℹ️ 가이드의 같은 낱말(💾)이 대신 만족시켰다(#55 그대로) —
    배지 **요소**를 집는다.
    ✅ 같은 `--why` 실측이 갈래를 확정했다: 09-10 02:12 KST 야후 3개월 응답의 최신 봉이
    09-08 인데 저장분엔 09-09 가 live — **원천이 줬다가 자정 넘어 뺀 것**(#301·#310 의
    그 증상). 잠정 분류·부분 스캔·창 크기 전부 아님. 같은 출력에서 ② 네이버 지수
    구성종목이 `409 StockConflict "서비스하지 않는 지수"` 로 **원천이 스스로 선언**한
    채 매번 ❌ 였다 — 고칠 수 없는 ❌ 는 ⚠️ 로(#260), 판정은 본문 문자열이 아니라
    원천이 찍은 `code` 를 생산부가 구조로 남긴다(#19·#82, `_naver_declined` →
    `rung_mark`). 지수 **전부**가 선언했을 때만 단을 내린다(하나면 표기 문제일 수 있다).

### 실수 #328

328. **리뷰 에이전트가 파일을 뮤테이션하는 동안 커밋했다 — 그리고 `| tail` 이 빨간불을
    삼켰다**(2026-09-10 볼린저 체크포인트 `b9f324a`): 독립 리뷰가 `bot/bollinger.py` 를
    제자리에서 변형해 돌리는 창에 내가 `pytest … | tail -1 && git commit` 을 돌렸다. (a)
    파이프의 종료코드는 `tail` 것이라 `2 failed` 가 찍히고도 커밋이 갔고(#16 그대로 —
    "`&&` 로 묶어라" 의 앞에 `tail` 을 두면 묶은 게 아니다) (b) 그 순간 트리에 있던
    `if False:` 뮤테이션이 **HEAD 에 실려 push 됐다**(prune 이 no-op 인 판). 리뷰가 그걸
    잡았다. 규칙: 파일을 변형하는 리뷰·뮤테이션이 도는 동안은 **커밋하지 않는다**(끝나면
    `git status` 가 비었는지 · 백업 md5 와 같은지 먼저) · 검증 체인은 `pytest …; rc=$?` 로
    종료코드를 잡거나 `set -o pipefail` 없인 `| tail` 을 커밋 앞에 두지 말 것.

### 실수 #330

330. **예측해 둔 사고를 다섯 번째로 그대로 맞았다 — 그리고 엔진의 나라 리터럴이
    어댑터 한 줄 추가를 막고 있었다**(2026-09-10 나쁜양파 대만 수출 종목판 8월분
    미전달): #83 이 "새 나라의 종목판이 뜨면 또 난다"고 적었고, #84 가 그러라고
    `cn_stock_flow` 엔진을 만들어 뒀는데 그 엔진이 `중국` 을 **정규식·문구 5곳에
    리터럴**로 박고 있어 대만은 어댑터만으론 못 붙였다(§UNIVERSAL: 시장 게이트를
    문법 엔진 안에 두지 말 것). `Flow.country`(기본값 중국 — cns·cni 무변경)로
    올리고 `tw_stock_exports` 어댑터 + 레지스트리 1줄. 관련성 필터 = 파서라
    파서가 없으면 저장도 미매칭 알림도 없는 **조용한 유실**이다(#261) — 파서
    fix 배포는 백필 수동 회수까지가 한 세트(`backfill_badonion --since`).
    ⚠️ 스크린샷 4장을 파서에 태우자 **잠자던 결함**이 나왔다: 꼬리 도메인이
    `https://` 없이 맨 `badonion.co.kr` 로 오면 품목 슬롯에 앉았다 — 프로토콜이
    아니라 **도메인 모양**으로 거른다(#155 픽스처는 원천이 실제로 보내는
    모양대로). 파서 규칙이 바뀌었으니 `PARSE_VER` 를 올려 구운 행이 재파생
    되게 한다(#18).
    ⚠️ 같은 날 볼린저 TW 표의 `欣銓` — "신고저·급등락 보드와 **같은 캐시**"
    라는 독스트링이 거짓이었다(#55): `korean_names` 는 `names_kr.json`(티커 키)
    만 보는데 정작 대만 보드들은 `chart_title_kr.json`(원문명 키)로 번역한다.
    앞 캐시가 비면 뒤 캐시를 원문명으로 한 번 더 본다(둘 다 LLM 0). "같은
    X 를 쓴다"는 주장은 **키가 같은지**까지 확인해야 참이다(#34·#38). 진단
    (`--why ⑦`)은 어느 캐시가 비었는지 갈라 말하고 킥·LLM 을 열지 않는다(#312).
    ⚠️ 독립 리뷰가 첫 판에서 잡은 셋: (a) `--why ⑦` 이 `build_market(enrich=False)`
    행을 쟀는데 그 행엔 **name 이 없다** — 한자 0 으로 늘 ✅ 였다(#54 · 진단은 화면이
    보는 그 이름을 만들어 재야 한다 #35) (b) 엔진의 `country` **기본값**은 엔진 안의
    시장 리터럴과 같다 — 어댑터가 빠뜨리면 남의 나라 캡션을 삼킨다 → 필수 인자로
    (c) 2차 캐시로 풀린 이름을 워밍(과금)에 또 보냈다 — 풀린 티커는 킥에서 뺀다.

### 실수 #331

331. **넓은 except 가 '판정 불가' 를 '없음' 으로 굳혔고, 캐시 파일 한 바이트가 보드
    세 개를 비웠다**(2026-09-10 VM `--why TW` ⑦ `UnicodeDecodeError … position 432419`):
    `chart_title_kr.json` 에 0x8d 가 끼어 `read_text(utf-8)` 이 던졌는데 캐시 독자의
    except 는 JSONDecodeError·OSError 만 잡았다. 그 예외가 `translate_titles_kr` 을
    부르는 곳 전부로 나가 — 대만 급등락·52주 보드는 `enrich_for_panel` 의 넓은 except
    가 삼켜 **업종·시총·한글명이 통째로 빈칸**(사용자 캡처 그 증상)이 됐고 볼린저 2차
    캐시는 조용히 0건이었다(#315 곁들이 하나가 본체를 지운다 · #12 silent-fail). 처방:
    깨진 바이트는 걷어내고 나머지를 살리되 **경고로 남긴다** — 그래도 못 읽으면 {} 와
    경고(재과금을 운영자가 알아야 한다). 캐시 독자는 **어떤 바이트가 와도 안 던진다**를
    계약으로(회귀 4 · 뮤테이션 2).
    ⚠️ 같은 프로브가 **주석의 거짓**을 하나 더 잡았다: 上櫃 파서가 "업종이 번호로만 와
    번호→이름 표가 없다" 며 890종목을 통째로 스킵했는데, 上市 `產業別` 도 같은 MOPS
    2자리 코드이고 바로 아래 `_sector_kr` 이 `_INDUSTRY_CODE_KR`('33'=농업기술·'16'=
    관광·외식)로 이름을 만든다 — 영문 키(`SecuritiesCompanyCode`/`SecuritiesIndustryCode`)
    만 받으면 같은 경로다(#25 능력은 이름이 아니라 실측 · #55 주석이 코드와 어긋나면 버그).
    무버 60종목 중 33개 '어디에도 없는 코드' 가 그것이었다.
    ⚠️ 두 결함 다 **진단이 켜지자마자 잡혔다**(#87a) — ⑦ 이 캐시 읽기 실패를 ❌ 로
    찍었고 ④ 가 上櫃 0종목과 원문 2행을 나란히 찍었다. 출력에 '❌' 가 있으면 판정
    줄만 읽지 말고 **그 원문 예외 이름**을 볼 것(#187).

### 실수 #332

332. **여섯 번째 조용한 유실 — 그리고 드랍된 쪽을 보여주는 도구가 없었다**(2026-09-10
    TSMC 월매출 `badonion.co.kr/twse-revenue`): 같은 날 대만 수출 6건은 회수됐는데
    월매출 카드만 어느 파서도 안 받아 관련성 필터에서 드랍됐다(#83·#261·#330 계열).
    새 형식은 **늘 드랍된 쪽에 숨는데** 백필은 `N irrelevant skipped` 숫자만 찍어
    무엇이 버려졌는지 사람이 채널을 다시 열어야 했다(#82 숫자만 세는 원장). 처방 둘:
    (a) 새 소스 `twr`(`trade/tw_monthly_revenue.py`, 수출 문법이 아니라 엔진 재사용
    안 함 · 레지스트리 1줄 + `_FLOW_RANK["revenue"]`) (b) `backfill_badonion
    --show-irrelevant` 가 드랍 유닛의 캡션 머리 160자를 찍는다(읽기 전용).
    ⚠️ 파서 픽스처는 **스크린샷 재구성**이다(원문 마크다운 미확인 — 샌드박스는
    badonion.co.kr 도 막힌다). 관용 파싱(줄바꿈/`·`·`:` 유무·티커 괄호)으로 받되,
    배포 뒤 백필이 여전히 드랍하면 `--show-irrelevant` 원문으로 픽스처를 갈아끼울
    것(#155). "됐다"는 백필 실측 뒤에만(#79).

### 실수 #335

335. **원천이 막히면 위젯이 통째로 사라졌고, 형제 위젯은 "없습니다" 라고 거짓말했다**
    (2026-09-11 "갑자기 이거랑 똑같은 한국이 메인대시보드에서 없어졌어? 또 왜그런거야?"
    → "이것도 그러네"): 한국 업종 등락 TOP 10 은 빈 dict 면 렌더가 **빈 문자열**을
    돌려줘 위젯 자체가 없어졌고(사용자는 기능이 삭제된 줄 안다), 리서치 액션 KR 탭은
    "최근 리서치 액션이 없습니다" 라 적어 **원천 장애를 '새 게 없음' 으로** 말했다
    (#43 침묵이 최악 · #52 조용한 것과 죽은 것 · #82 갈래는 이름으로). 두 클라이언트
    모두 `_get` 이 정지·403·429·타임아웃·빈본문을 **`None` 하나로 뭉개** 로그조차
    갈래를 몰랐다. 대응: 갈래 어휘를 `bot/naver_diag.py` 한 곳에 두고(#38) 화면·로그·
    `/health`·`--check` 가 같은 문구를 쓰며, 빈 화면 대신 **마지막 산출본을 '저장분
    N시간 전 ⚠️' 로** 서빙한다(형제 TW 업종 위젯의 선행 사례 #306 그대로 · #136 폴백
    조건은 '실패' 가 아니라 '요구를 충족했나').
    ⚠️ **'네이버 장애' 로 단정할 뻔했다** — 같은 화면의 **미국** 업종 위젯은 정상
    이었고, 그건 `stock.naver.com`(JSON API)이고 죽은 둘은 `finance.naver.com`
    (HTML 스크래핑)이다. 한 원천의 **경로가 여럿이면 어느 경로인지** 먼저 가를 것
    (#143 대조군 · #51 나란히 놓고 보면 외부 자료 없이 판정된다). `/health` 가 그
    대조를 한 줄로 찍게 했고, 리서치 점검이 아예 없던 것도 같이 채웠다(#24).
    ⚠️ 그리고 `--check` 가 **테마 캐시만** 보고 업종 TOP 위젯은 한 줄도 말하지
    않았다 — 같은 모듈의 형제 캐시인데 점검 목록 밖이었다(#24). 확장하면서 끝의
    `return 0` 이 위에서 세운 rc 를 버리는 것도 드러났다(#123 계열의 종료코드판).

### 실수 #336

336. **`make test` 한 번이 바깥 원천에 409건을 내보내고 있었다 — 아무도 안 재서
    몰랐다**(2026-09-11 사용자 지적 "기존 테스트 5개는 그대로 두었습니다. 고칠까요?"
    → 실측은 **164개 테스트 · 409요청 · 22호스트**였다): stock.naver.com 84 ·
    sec.gov 70 · finance.naver.com 49 · **openapi.koreainvestment 인증 토큰 15**.
    남의 레이트리밋을 태우고 과금 경로를 밟고 운영 캐시를 오염시킨다(#30·#312 —
    그 둘이 개별 사례를 한 번씩 막았지만 **목록형 방어**라 새 테스트는 못 잡는다,
    #24). `tests/conftest.py` 가 두 전송 계층(requests + yfinance 1.6 의 curl_cffi)
    을 한 번에 막는다. 부작용 0: 이 샌드박스는 원래 전 요청이 프록시 403 이라
    3,786개가 이미 실패 경로를 견디고 있었고, 던지는 예외를 **원천 실패와 같은
    타입**(`ConnectionError`)으로 맞추면 호출부 계약이 안 바뀐다. 실행시간은
    364.7초 → 158.1초.
    ⚠️ **테스트별 fixture 로는 못 막는다** — 렌더가 띄운 daemon 스레드가 teardown
    **뒤에** 친다(164건 → 1건이 그 경로로 남았다, #312 그대로). 세션 스코프로
    한 번 걸고 **되돌리지 않는다**.
    ⚠️ 차단은 **조용하지 않아야** 한다 — 어느 테스트가 스텁을 빠뜨렸는지 예외
    문구가 말하고 `_BLOCKED` 에 남긴다(#43·#82). 단 그 목록·문구는 CI 로그에
    그대로 실리므로 **쿼리스트링을 뗀다**(키가 쿼리로 가는 원천이 여럿이다,
    §Secrets). 그 계약의 픽스처는 **키가 있는 URL** 이어야 한다 — 쿼리 없는
    URL 로 재면 strip 을 지우는 뮤테이션이 그대로 통과한다(실측, #91c).
    ⚠️ 회귀가 conftest 를 `import conftest` 로 집으면 ModuleNotFoundError 이고,
    경로로 새로 import 하면 **딴 인스턴스**라 `_BLOCKED` 기록 검사가 아무것도 안
    잰다 — 이미 로드된 그 모듈을 `__file__` 로 찾을 것(#35).
    ⚠️⚠️ **#24 를 고치는 fix 안에서 #24 를 냈다**(독립 리뷰가 배포 전 실측): 두
    패치는 `requests`·`curl_cffi` 라는 **이름 목록**이고 회귀가 그 목록을 그대로
    단언해, 세 번째 전송 계층이 들어와도 눈이 먼다 — `bot/` 엔 이미 httpx 20곳 ·
    `urllib.request` 8곳이 있고 `Session.send`·aiohttp·raw socket 은 애초에 못
    본다. 열거가 아닌 그물을 **소켓**(`socket.connect`, 루프백 예외)에 두고
    회귀는 그걸 재게 했다. 일반화: 가드를 짤 때 "이게 목록인가"를 먼저 물을 것.
    ⚠️ **비밀값은 쿼리스트링에만 있지 않다** — 이 레포는 텔레그램 토큰을 URL
    **경로**에 박는 호출부가 20곳이다(`/bot<id>:<token>/sendMessage`). `split("?")`
    로 자르면 그게 트레이스백·CI 로그에 그대로 실린다(§Secrets). 리다이렉션은
    문자열 자르기가 아니라 **구조**로(urlsplit + 조각 모양 판정, #65·#60).
    ⚠️ **"세션 스코프여야 한다" 를 세 곳에 적어 놓고 한 곳도 재지 않았다** —
    `monkeypatch.undo()` 는 스코프와 무관하게 복원하므로 그 테스트는 아무것도
    안 잰다. 리뷰가 함수 스코프 fixture 판으로 되돌려도 전부 green 임을 실측으로
    보였다(#165 주장과 측정은 다르다 · #286). 계약이 '되돌리지 않는다' 면
    **지금도 설치돼 있는가 + 복원 경로가 없는가**를 봐야 한다.
    ⚠️ 차단을 `tests/conftest.py` 에 두면 `pytest bot/tests`(선언된 testpath)가
    **무방비**다 — 지금 걸리는 건 수집 순서의 우연이다. 루트 `conftest.py` 로.
    ⚠️ `_BLOCKED` 를 **위치·개수**로 단언하면 흔들린다: 전 세션 604건 중 216건
    (36%)이 다른 스레드에서 들어온다(그 스레드들이 이 차단의 대상이다) —
    `_BLOCKED[before:]` 에 **포함**으로 볼 것(#128 순서로 재지 말 것).
    ⚠️ 그리고 이름으로 친 소켓 테스트는 DNS 가 `connect` 앞에서 먼저 실패해
    가드까지 못 간다(실측 `Errno -2`) — 리터럴 IP(RFC 5737)로 재야 **가드**를
    재는 것이다(#91b).

### 실수 #338

338. **'원천 구조 변경 의심' 의 진짜 뜻이 'SPA 로 갈아엎혔다' 였다 — 파서를
    고칠 문제가 아니었다**(2026-09-11 VM 실측, #335 의 다음 층): 업종 등락 TOP·
    리서치 세 목록이 전부 `200 인데 0건` 이었는데, 표본을 찍자 원인이 한 줄에
    드러났다 — `121,364B 응답에 <table 0건` · 스타일시트가 `.../pc/_next/st…`.
    **Next.js SPA** 라 서버 렌더 표가 통째로 없다. 앵커를 고치거나 정규식을
    넓히는 일이 아니고 **데이터를 어디서 받나**를 다시 정하는 일이다.
    ⚠️ 여기서 엔드포인트 **이름을 추측해 파서를 짜면 죽은 경로를 배포**한다
    (#151 그대로 — grep 은 통과하고 호출은 실패한다). 프로브가 **재기만** 한다:
    ① SPA 가 HTML 에 데이터를 실어 보내나(App Router `self.__next_f.push` —
    실려 있으면 새 엔드포인트가 필요 없다) ② 아니면 후보를 **실호출**해 상태·
    모양을 찍는다. 후보는 지어내지 말고 **레포가 이미 동작을 증명한 호스트**
    에서만 뽑는다(§작업 원칙 선행 사례 먼저 — CN·HK·JP 업종은 이미
    `stock.naver.com/api/foreign/market/{NAT}/upjong/list` 로 산다. 한국만
    HTML 스크래핑에 남아 있었고, 그래서 한국만 죽었다).
    ⚠️ 조각을 잇지 않고 첫 `__next_f` 조각만 보면 마커가 **경계에 걸려** 안
    잡힌다 — 이어 붙인 뒤에 볼 것(#64 재는 단위).
    ⚠️ 그리고 이 진단은 **#335 가 심은 `markup_sample` 이 없었으면 또 한 라운드**
    를 '파서 갭' 으로 썼다 — 원문 표본을 같이 찍는 의무가 실제로 일했다(#109).
    ✅ v1 VM 실측이 둘을 확정했다: 인라인은 **껍데기만**(`__next_f` 50k자에
    값 마커 0건 — 청크 참조뿐)이고, `stock.naver.com/api/domestic/market/
    upjong/list`(업종)·`m.stock.naver.com/api/research/company`(리서치)가
    **200 JSON** 이다(나머지 넷은 400/404).
    ⚠️⚠️ 그런데 **내 프로브가 키를 6개로 잘라** 날짜 필드가 보이지 않았다 —
    #156 에 "매핑을 넓히는 근거가 되는 목록은 자르지 말 것" 이라고 적어 놓고
    같은 짓을 했다. 진단 출력의 **자르는 자리**는 전부 "이걸로 다음 결정을
    하나" 를 먼저 물을 것. v2 는 전 키·표본 행을 통째로 찍는다.
    ⚠️ 그리고 20행이 **전부인지 페이지 크기인지 재기 전에는 랭킹을 만들지 말
    것** — 상위/하위 10은 전 업종을 봐야 맞다(#45 모집단). 무인자 호출을
    기준선으로 같이 둬야 비교가 성립한다(#143 대조군).

### 실수 #340

340. **SPA 전환을 고치며 배운 것 — 그리고 테스트가 `/nonexistent-xyz` 를 진짜로
    만들고 있었다**(2026-09-11, #338 의 결말): 실측이 경로를 확정해 업종은
    `stock.naver.com/api/domestic/market/upjong/list?pageSize=100`(79행),
    리서치는 `m.stock.naver.com/api/research/{company|industry|invest}`(각 20행)로
    갈아탔다. 규칙 넷:
    (a) **기본 페이지를 전수로 착각하지 말 것** — 무인자는 20행이고 그게 기본
        페이지 크기다. 20행으로 상위·하위 10을 매기면 화면이 조용히 틀린다(#45).
        `size`/`perPage`/`page` 는 안 먹고 `pageSize` 만 먹는다(실측). 20행이
        오면 값은 주되 **전 업종이 아니라고 말한다**(#43).
    (b) **기준시각은 원천이 찍은 것**(`thistime`)을 쓸 것 — 렌더 시각을 쓰면
        수집이 멈춘 날도 방금처럼 보인다(규칙 10b·#304).
    (c) **원천이 준 링크를 버리지 말 것** — 옛 `*_read.naver?nid=` 를 조립하면
        SPA 전환으로 죽은 주소라 사용자가 클릭해 빈 페이지를 본다. 응답의
        `endUrl` 이 이미 있었다(#150 우리가 그걸 다 쓰고 있나).
    (d) `_get2` 는 **euc-kr 강제 디코딩**이라 JSON 에 그대로 쓰면 한글이 깨진다
        — 같은 함수에 분기를 넣지 말고 `_get2_json` 을 따로 둘 것(갈래 어휘는
        공유, #38). 그리고 **빈 리스트는 실패가 아니다**(#54).
    ⚠️ **스텁은 제품이 실제로 부르는 그 함수를 겨눠야 한다** — 옛 테스트가
    `_get2`·`parse_groups` 를 스텁했는데 제품이 JSON 경로로 옮겨가 그 스텁이
    아무것도 안 막았고, **테스트가 진짜 네이버를 쳤다**(#312 차단 가드가 잡았다
    — 새 가드가 켜지자마자 일한 사례, #87a).
    ⚠️⚠️ 그리고 캐시 디렉터리를 `/nonexistent-xyz` 로 둔 테스트가 있었는데,
    쓰기 경로의 `mkdir(parents=True)` 가 **그 디렉터리를 실제로 만들어** 같은
    세션의 다음 테스트가 그 캐시를 읽고 엉뚱한 값을 받았다(#30 의 변종 —
    '없는 경로' 라는 이름이 안전을 보장하지 않는다). 임시 경로는 **`tmp_path`**
    로. 이름이 아니라 동작으로 판정할 것(#25).
    ⚠️ 진단(`--check`)도 같은 커밋에서 새 경로로 옮길 것 — 옛 경로를 계속 재면
    고친 뒤에도 영원히 ❌ 다(#35·#169).


### 실수 #341

341. **한 카드 안에서 환율이 세 벌로 섞여 있었다 — 라벨은 하나였다**(2026-09-11
    사용자 "환율을 모든게 해당통화/달러 기준으로 해줘. 지금은 일부는 아닌것 같은데"):
    KR·CN·HK·TW·IN·CH 는 `USD<CCY>`(1달러당)인데 EU 1.16 · GB 1.35 · AU 0.72 는
    시장 관례가 `EURUSD`(달러가 **분자**)라 "유로/달러" 라고 적어 놓고 **1유로당
    달러**를 보여 주고 있었고, JP 는 아예 달러 기준이 아니었다(엔/원 100엔).
    카드는 **세로로** 읽는 자리라 1,343 옆에 1.16 이 놓이는 순간 같은 열의 정의가
    갈린다(#32·#34). 값은 다 '맞아서' 아무 감사도 안 걸렸다(#96).
    ⚠️ 역수는 **퍼센트를 되계산**해야 한다 — X 가 r 만큼 변하면 1/X 는 `-r/(1+r)`
    다(EURUSD +0.5776% → -0.5743%, 단순 부호반전이 아니다). 그리고 원천이
    `USD<CCY>` 를 주면 **그걸 먼저** 쓴다(#32 자체계산은 원천이 없을 때만).
    ⚠️ **기준을 바꾸면 자릿수도 같이 물을 것** — 2자리 고정이라 1 미만이 된 유로가
    0.8571→0.8621(-0.57%)에도 둘 다 `0.86` 으로 찍혀, 옆 칸의 ▼0.57% 를 눈으로
    검산할 수 없었다(#33). 기준 변경은 **표시 규약의 전제**를 바꾼다.
    ⚠️ 같은 날 독립 리뷰가 잡은 셋(전부 '화면이 거짓을 말없이 내보내는' 계열):
    (a) 원천이 목록 대신 dict 를 주면 `len(...) if isinstance(list) else 0` 이 그걸
        **0건으로 세** '고칠 것 없음' 으로 보인다 — 계약 변경과 빈 목록은 처방이
        정반대다(#82). (b) 부분 페이지(전 79 중 20)는 **값이 다 있어서** 조용히
        틀린 랭킹이 된다 — 화면이 그 사실을 적고, **캐시에는 굽지 않는다**(#280·#45).
        '20 인가'만 묻는 검사는 원천이 40 을 주기 시작하면 눈이 먼다 → 하한(#24).
        (c) `--check --fetch` 가 SPA 로 죽은 옛 HTML 을 계속 재고 있었다 — 감사가
        화면과 다른 경로를 보면 고친 뒤에도 영원히 ❌ 다(#35).
    ⚠️ 그리고 같은 진단이 **형제 셋**을 더 드러냈다: 종목 탭만 고쳐 산업·전략 탭은
    사유를 계산해 놓고 버렸고(write-only, 원천이 막힌 날에도 "없습니다") · 업종맵
    빌드는 죽은 HTML 을 훑다 `if not groups: return` 으로 **조용히** 죽어 KR 업종
    칸이 빌 수 있었고 · `_get2_json` 이 두 클라이언트에 복제돼 이미 갈라져 있었다
    (한쪽만 'JSON 아님' 로그). 한 곳을 고치면 **형제를 즉시 grep**(#38·#147).
    ⚠️ 단위를 안 적은 사유가 거짓말을 했다 — `parse_reason` 이 `{n}B` 로 찍는데
    JSON 전환 뒤 호출부가 **행 수**를 넘겨 `원천 응답(20B)` 이 됐다(#34·#64).

### 실수 #342

342. **창을 다 못 채운 사실을 '실패' 칸에 적었더니 값이 있으면 사라졌다 — 그리고
    감사는 죽은 경로를 재고 있었다**(2026-09-11 독립 리뷰, 네이버 SPA 전환분):
    리서치 3탭은 30일·300행을 요청하는데 원천은 한 번에 20행만 준다. 그 절단을
    `_LAST_MARKET_FAIL["reason"]` 에 적었는데 그 칸은 **행이 있으면 비워지고**
    렌더도 **목록이 빌 때만** 읽어서, 화면이 20행을 30일치인 양 말없이 그렸다.
    절단은 실패가 아니라 **값과 같이 말할 사실**이다 — 채널을 따로 둘 것(#43·#45).
    ⚠️ 그리고 **캐시 히트 조기반환이 그 채널을 비웠다** — 재시작 뒤 1시간 동안
    잘린 캐시 행이 조용히 떴다. 값과 같이 가는 메타는 **캐시 경로에서도** 복원할 것
    (#18·#21b 의 메타판).
    ⚠️ `/health` 는 SPA 로 사라진 옛 HTML 마커를 단언하고 있었다 — 매일 못 고칠
    ❌ 에 더해 영향줄이 **이미 JSON 으로 옮겨간 위젯**을 지목했다(#35·#260). 감사는
    그 위젯이 **지금 부르는 경로**를 재고, 아직 HTML 인 것은 그렇게 이름을 댈 것.
    ⚠️ 같은 라운드의 넷: 사유가 행 수를 `20B` 라고 적었고(#34·#64 단위) ·
    `researchId` 없는 행 하나가 목록을 통째로 무너뜨렸고(빼고 **세어 말할 것**) ·
    원천이 준 상대 URL 이 `_abs_url` 없이 **우리 호스트**로 해석됐고 · detail 수율
    0 을 기록만 하고 화면에 안 실었다(#123·#129·#189·#228 계열의 여섯 번째).
    ⚠️⚠️ **그 fix 를 다시 리뷰에 걸자 같은 병이 한 층 위에 그대로 있었다** —
    캐시가 **둘**인데(이 모듈 12h · `market_overview` 10분) 안쪽만 고쳐, 재시작이
    마지막 수집 10분 안에 나면 세 탭이 여전히 조용했다. 그리고 절단 판정을
    **파싱 뒤 행 수**로 재고 있어, 못 읽은 행 하나가 20→19 로 내리면 경고가 통째로
    꺼졌다 — **목록을 짧게 만드는 바로 그 입력이 '짧다' 는 경고를 끄는** 구조다.
    규칙: 층이 여럿인 캐시는 **전부** grep 하고(#38·#147), 상한 판정은 원천이 준
    **원시 수**로 잴 것. 버린 행은 세어서 같이 말한다(#54).
    ⚠️ 날짜를 리터럴로 박은 새 테스트 넷이 창(`today()-days_back`) 밖으로 나가는
    날 빨간불이 되는 시한폭탄이었다 — 8일 뒤였다(#249·#291·#67). 픽스처 날짜는
    **시계에서 파생**시킬 것.

### 실수 #343

343. **값이 없으면 카드가 조용히 사라지고, 고친 것은 캐시가 가리고, 죽은 경로는
    '갱신 중' 이라고 거짓말했다 — 한 화면의 네 축이 같은 병이었다**(2026-09-12
    사용자 "카드가 하나 빠진걸 보니 팔라듐 업데이트안됐는데 + 한국업종별 시세는
    오늘 기준이 아니라 어제기준인데? … 리서치액션, 그전에는 한국은 **일주일치**
    긁어왔어"):
    (a) **팔라듐** — `_yf_monthly_batch` 의 캐시가 **파일명만으로** 키를 잡아,
        카드 목록에 `PA=F` 를 더해도 `{DX-Y.NYB: …}` 를 그대로 조기반환했다
        (#18·#21b·#95·#124·#198·#216·#233 에 이은 여덟 번째). 그리고 값이 없으면
        `if value is None: continue` 로 **카드가 통째로 사라져** 사용자는 기능이
        삭제된 줄 안다(#43 침묵이 최악). 손 bump 는 이 레포에서 다섯 번 졌으므로
        **요청 티커 집합으로 판정**한다(#119 규율을 구조로). 카드는 계속 안 그리되
        **뺐다는 사실과 갈래**를 말한다 — 미매핑 sid 는 대조군(달러인덱스)까지
        이름을 대야 '배치 전체 실패' 와 '심볼 문제' 가 갈린다(#82·#143).
    ⚠️ 같은 자리에서 **더 나쁜 것**을 찾았다: `_yf_close` 가 요청한 컬럼이 없으면
    `sub.iloc[:, 0]` 로 **첫 컬럼**을 돌려줬다. yf 전용 티커가 하나뿐일 때만 우연히
    안전했고, 팔라듐이 더해져 둘이 되자 **달러인덱스 값이 팔라듐 카드에 앉는다** —
    사라지는 것보다 나쁜 '조용히 틀린 카드' 다(#46·#33). 요청한 게 없으면 **없는
    것**이다. 티커를 하나 더하는 변경은 '배치가 몇 개일 때만 맞는 코드' 를 깨운다.
    (b) **리서치 20건** — SPA 전환 커밋이 옛 `for page in range(1, max_pages+1)`
        루프를 통째로 지워 KR 3탭이 하루치로 줄었다. 복원할 것은 옛 URL 이 아니라
        옛 **중단 조건**이고, 그걸 갈래 이름으로 부른다(`page_ignored`/`source_end`/
        `window_end`/`limit`/`max_pages`) — **`max_pages` 만 절단**이고 나머지는
        아무 말도 안 한다(#25·#260). 어떤 페이지 파라미터를 받는지는 **안 쟀으므로**
        (#12·#165) 하나를 박지 않고 `pageSize`→`page` 순으로 시도해 **결과로 판정**
        한다(첫 행이 같으면 파라미터가 무시된 것 — 행 수만 보면 못 가른다, #25).
    ⚠️ 절단 경고의 기준을 '한 응답이 상한에 닿았나' 로 두면 쪽을 잇는 순간 **영구
    오탐**이다(100행을 정상 수집해도 "한 번에 100건만"). 기준은 **'창을 다 못 덮고
    멈췄나'** 이고, 그 사실은 행 수에서 파생할 수 없으므로 **캐시에 같이 굽는다**
    (두 층 다 — #342 의 다음 층). 쪽을 합치면 '날짜 내림차순' 이 처음으로 부담을
    지므로 **정렬 뒤에 자른다**(독스트링이 약속만 하고 정렬은 한 번도 안 했다).
    행이 20→수백이 되면 상세(HTTP 1건/행)가 그만큼 곱해진다 — **예산을 같이**(#116).
    (c) **5탭** — 다섯 중 `/theme` **하나만** 죽은 HTML 이었다(나머지 넷은 JSON).
        그런데 그 탭의 라벨이 '업종별 시세(전체)' 이고 **업종 JSON 은 이미 살아
        있었다** — 새 원천을 찾을 게 아니라 이미 부르는 호출이 무엇을 더 주는지
        보는 자리다(#150·#141). 그리고 화면의 '갱신 중' 은 거짓이었다: 그 문구가
        뜨는 경로는 **동기 수집이 이미 끝나고 빈손**인 쪽이라 진행 중인 갱신이
        없다 — 기다리면 채워질 것처럼 읽혀 사용자가 새로고침할 때마다 죽은 7쪽을
        다시 긁는다(#25). 갈래는 수집기가 싣고 화면은 따른다(#35·#136).
    ⚠️ 부제를 **리터럴**로 적어 두면 32시간 낡은 스냅샷 위에서도 '장중 30초 캐시'
    라고 주장한다(#55) — 부제와 패널 제목이 **같은 판정값**에서 나와야 한다(#38).
    ⚠️ 그 탭이 조용히 낡은 이유가 감사에도 있었다: `/health` 의 테마 점검이 제품
    파서 대신 **부분문자열**(`"type=theme" in text`)을 봐서 셸이 그 글자를 담기만
    해도 ✅ 였다(#35·#75). 그리고 `/nxt`·`/krprepost` 의 원천은 점검 목록에 **한
    줄도 없었다**(#24). 영향 문구는 어느 페이지도 안 서빙하는 '상한가' 를 지목하고
    있었다 — **안 재는 기능을 영향으로 적지 말 것**(#292), 답은 문구를 지우는 게
    아니라 **재는 것**이다(업종맵을 점검 항목으로 올렸다).
    (d) **재킥** — `kr_industry_map` 의 in-flight 가드는 `finally` 에서 즉시 풀리고
        빌드가 0건이면 캐시도 안 써져, **렌더마다** 죽은 URL 로 스레드가 나갔다.
        실패에 **백오프**를 달고(#72 차단기) 사유를 **디스크에** 남긴다 — 모듈
        전역만 보면 `--check`(별도 프로세스)에서 항상 빈 문자열이라 그 줄이 한
        번도 안 찍혔다(#123 계열의 프로세스판).
    ⚠️ `_extract_rating` 의 `except: return None` 은 로그 한 줄도 안 남겨, 의존성이
    빠진 배포가 나가면 **모든 Rating 이 조용히 'N/A'** 가 된다(#12). 그리고 그
    침묵 때문에 같은 파일의 '없으면 None' 테스트 둘이 **tautology 로 green** 이었다
    (#291). 의무 게이트(`make test`)와 도구 기본값(`pytest`)이 **다른 슈트**를 돌아
    `bot/tests` 182건이 아무것도 막지 않고 있었다. ⚠️ 그런데 **합치면 깨진다** —
    `bot/tests/conftest.py` 가 `sys.modules` 에 mock 을 **모듈 레벨로** 꽂아
    같은 세션의 `tests/` 73건이 그 mock 을 진짜로 읽는다(실측, #30 의 세션판).
    게이트는 **별도 프로세스 둘**이고, 합치지 않는 이유를 pytest.ini 에 적었다
    — 안 적으면 다음 사람이 다시 합친다(#55). 범위를 넓힐 땐 "그 둘이 한
    프로세스에서 같이 설 수 있나"를 먼저 물을 것.
    ⚠️⚠️ **독립 리뷰가 배포 전에 7건을 더 잡았다** — 셀프리뷰 green + 뮤테이션
    14종 발화로도 안 잡힌 것들이고, 넷은 **내가 이번에 넣은 가드가 스스로
    망가지는** 형태였다: (a) 백오프 판정이 "이번 프로세스가 겪었으면 `time.time()`"
    을 돌려줘 `now−now=0` → **영원히 안 풀린다**(#178 — 가드가 매번 발동하면
    계열이 멈춘다. 시각은 **기록**이 말해야 한다) · 성공에도 시각을 찍으면 그게
    '마지막 실패' 로 읽히고, 예외 경로에 기록이 없으면 백오프가 아예 안 걸린다
    (b) 캐시 커버리지를 **요청 집합**으로 판정하면 **저장도 요청 집합**으로 해야
    한다 — 영구히 안 오는 심볼 하나가 캐시를 영원한 미스로 만들어 30초마다
    download 가 나간다(막으려던 60배 트래픽 그 자체) (c) **캐시 키를 나누는 축은
    결과를 바꾸는 인자 전부**여야 한다 — 감사가 `fetch_detail=False` 로 부르는데
    그 축이 키에 없어 **상세 없는 행을 공용 캐시에 구웠고**, 라이브 탭이 비면서
    거짓 경고까지 떴다(#61 의 반대 방향 — 덜 나눠서 생긴 오염) (d) 중간 쪽의
    429·타임아웃이 `rawp=0` 이라 '원천에 그게 전부' 로 분류돼 **창을 조용히
    잘랐다** — 두 갈래는 처방이 정반대다(#82·#136).
    ⚠️ 그리고 그 fix 의 회귀도 **처음엔 눈이 멀었다** — 백오프 테스트가 전역
    사유를 지우고 재서, 버그를 복원해도 통과했다(#91c 깨지는 값까지 밀어 볼 것).
    가드를 고쳤으면 **그 가드가 실제로 발화하던 상태**를 재현해 뮤테이션을 태울 것.
    ⚠️ 뮤테이션에서 또 배웠다: 순수 함수와 렌더만 재면 **배선을 떼는 변형을 못
    잡는다** — `dropped.append(...)` 를 `pass` 로 바꾼 변형이 141건을 전부 통과했다
    (#20, 수집기를 통째로 태우자 발화). 그리고 소스에 그 글자가 있는지로 재면
    **독스트링이 대신 만족**시킨다(#59b — '값 수집' 접두가 그랬다).

### 실수 #344

344. **별표는 목록 속성인데 목록 캐시를 태웠고, 규칙 표가 결과 카드와 모순돼
    보였다**(2026-09-11 관심종목 ★ · Breadth 두 표 — 사용자 "종목앞에 별표로
    중요표시해서 내가 선택할수 있게 해주고, 위쪽에 중요표시것만 선택해서 볼수있게
    필터같은거 만들어줘" · "위에 표랑 아래 표랑 전략이 다른데. 최종 투자비중이랑
    현금비중이랑. 어떤 로직이야?"):
    (a) `market_favorites._save` 는 **추가/삭제/순서변경** 뒤 `_FAV_CACHE` 를
        지우라고 만든 choke point 다(2026-06-16 '휴지통 작동 안 함'). 별표를 그
        경로로 쓰면 별 한 번에 **139종목 가격이 통째로 `—`** 가 됐다가 데몬이
        수십 초에 걸쳐 채운다 — 기능이 아니라 고장으로 보인다. 별표는 목록·순서를
        안 바꾸는 **표시 속성**이므로 `invalidate_cache=False` 로 쓰고, 읽는
        지점(`favorites_rows_with_as_of`)에서 **디스크 정본으로 덧입힌다**
        (`apply_stars`). 그러면 메모리 캐시(3분)·디스크 스냅샷(6시간) 어느 층이
        행을 주든 화면의 별표가 정본과 같다 — 이 레포에서 캐시가 fix 를 가린
        실패가 여섯 번(#18·#21b·#95·#124·#198·#216) 반복됐고 매번 규율로 졌으므로
        **구조로** 막는다(#119).
    ⚠️ 덧입히기는 **새 dict** 로 해야 한다 — `_FAV_CACHE` 가 들고 있는 dict 를
    제자리에서 고치면 별표가 캐시에 구워져 (a)의 요점이 사라진다.
    ⚠️ 별표 write 와 데몬의 `name_kr` 영속은 둘 다 디스크를 read-modify-write
    한다 — 그 **두 지점만** 같은 락 아래 둔다(사용자가 손으로 찍은 표시가 조용히
    사라지는 것은 창이 좁아도 허용할 수 없다, #295). `Lock.locked()` 로 풀면
    **남이 잡은 락**을 풀 수 있으므로 우리가 잡았는지를 따로 들고 있을 것.
    (b) Breadth 보드의 아래 표는 **구간별 규칙**(고정 문구)이고 위 stat-grid 는
        **오늘 그 규칙을 적용한 결과**다. 회복 구간 규칙은 '총 50%' 인데
        회복조건(현재가>MA120 · 6개월 RS>0 · 20일 고점 대비 −15~−5%) 셋을 다
        채운 과거 리더가 0개면 `decide` 가 기본값(0% · 현금 100%)을 그대로 낸다
        — 둘 다 맞는데 나란히 놓이면 사용자는 한쪽이 틀렸다고 읽는다(#33·#34).
        규칙 문구는 그대로 두고 **활성 행에만** `→ 이번 판정 N%` 를 덧붙인다
        (비활성 행은 오늘 적용되지 않았으므로 '이번 판정' 이라 부를 값이 없다, #165).
    (c) 그 질문의 답(`cash_reason`)은 **2026-09-07 에 이미 만들어 놓고**(#298)
        확정 이력 표에만 배선해, 정작 사용자가 보는 라이브 카드는 `투자 대상
        없음(현금)` 까지만 적고 있었다 — #123·#129·#189·#228·#234·#292 에 이은
        일곱 번째 '계산해 두고 표시에 안 배선' 이다.
    ⚠️ 카드 줄과 표 각주는 **클래스를 공유하지 않는다** — `.si-note` 는 `_BS_CSS`
    에서 `.bs-tbl .si-note` 로만 정의돼 있어 표 밖에서 쓰면 본문 크기로 뜬다
    (#201·#273 "지금 쓰는 곳이 전부 그 번들인가").
    (d) KR 카드의 심리지표를 CNN F&G → **VKOSPI**(KRX 산출·KIS 제공)로 바꿨다.
        시장 게이트를 렌더러에 흩지 않고 `_SENTIMENT_KIND` 레지스트리 한 줄로
        두고, 값은 시장타이밍 보드가 쓰는 `market_timing.fetch_vkospi_rows` 를
        그대로 재사용한다(지수코드·타당범위 가드·1시간 캐시가 거기 있다, #38).
    ⚠️ VKOSPI 를 못 받아도 **CNN F&G 로 내려가지 않는다** — 그건 사용자가 바로
    그 이유로 빼 달라고 한 값이라, 폴백하면 고치려던 거짓말이 되살아난다(#136).
    대신 **왜 없는지**를 그 자리에 적는다(#43·#82).
    ⚠️ 한 줄짜리 곁들이가 `_market_section` 안에서 던지면 **카드가 통째로**
    사라진다(#315) — `sentiment_text` 는 숫자가 아닌 값을 받아도 던지지 않고
    사유로 말한다.
    ⚠️ 회귀 쪽 교훈 둘: 정의부터 **창을 잘라** 재는 소스 검사가 또 무너졌다
    (`_save` 에 스위치와 사유 독스트링이 붙자 무효화 줄이 600자 창 밖으로 밀려
    멀쩡한 코드가 빨간불 — #60 의 네 번째). 계약은 "목록을 바꾸면 다음 조회가
    디스크를 본다" 이므로 세 진입점을 **태워서** 값으로 고정했다(#19·#222).
    그리고 표 맨 앞에 칸을 하나 더하자 `split("</td>")[0]` 로 셀을 집던 회귀가
    **남의 칸**을 재기 시작했다 — 셀은 위치가 아니라 **내용으로** 찾을 것(#46).
    ⚠️ 관심종목 행 JS 하네스는 `starBtn` 을 스텁해야 한다 — 시그니처가 늘면
    하네스도 **같은 커밋에서** 고칠 것(#183).
    ⚠️ **운영 디스크 캐시 오염은 함수 스코프 fixture 로 못 막는다** — 이 턴의
    게이트가 `test_backoff_actually_expires` 에서 **단독 green / 전체 red** 였고,
    파 보니 원인은 테스트 오염이 아니라 `make test` 가 운영 캐시
    `~/.tradingagents/cache/naver_sector/kr_industry_fail.json` 에 **실패 도장**을
    남기는 것이었다(#30). 그 도장은 15분 백오프의 근거라 **다음 운영 실행이
    업종맵을 안 만든다** — 테스트가 프로덕션 동작을 바꾼 것이다. 함수 스코프
    fixture 로는 못 막는다: 렌더가 띄운 **daemon 스레드**가 teardown 뒤에 쓴다
    (2026-09-11 네트워크 차단을 세션 스코프로 올린 것과 **같은 이유**이고, 같은
    증상으로 확인했다 — 클래스 단독 실행에선 안 나오고 여러 클래스를 이어 돌릴
    때만 파일이 생긴다). 루트 `conftest.py` 에서 **import 시점에 갈아끼우고
    되돌리지 않는다**.
    ⚠️ 그 리다이렉트 목록은 **완전하지 않다**(`bot/` 에 `~/.tradingagents` 아래를
    가리키는 모듈 상수가 131개 · AST 실측). 전부 갈아끼우려면 conftest 가 130개
    모듈을 import 해야 해 비용이 크다 — 그러니 "테스트는 운영 캐시를 못 만진다"고
    **주장하지 않는다**(#286 지시서가 자기 자신에 대해 거짓이면 다음 사람이
    가드를 건너뛴다). 회귀는 "상수가 지금 홈 밖을 가리키는가"로 **값을** 본다
    (`setattr` 이 오타로 아무 데도 안 걸리는 것을 이름 검사로는 못 잡는다, #25·#54).
    ⚠️ 전체 실행에서만 빨간불인 테스트를 보면 "테스트 오염" 으로 단정하지 말고
    **무엇이 달라져서 그랬나**를 먼저 물을 것(#311 그대로 — 이번에도 답은
    진짜 결함이었다).
    ⚠️⚠️ **독립 리뷰가 배포 전에 Blocking 1 · High 1 · 그 밖 7을 더 잡았다**
    (셀프리뷰 green + 뮤테이션 13종 발화로도 안 잡혔다):
    (e) **Blocking** — 락은 **전원이 참여할 때만** 상호배제다. 별표와 데몬
        둘만 걸고 "추가·삭제·순서는 사용자 클릭이라 서로 직렬" 이라고 주석에
        적었는데, `ThreadingHTTPServer` 는 `/api/favorite_add` 와
        `/api/favorite_star` 를 **다른 스레드**로 처리하고 `add_favorite` 는
        `_load()` 뒤 yfinance `.info`/`.calendar` 로 **수 초**를 쓴 다음 그
        낡은 목록을 저장한다 — 그 사이 찍은 별표가 사라지고(화면은 ★ 를
        칠했다가 60초 뒤 ☆ 로 되돌아간다, 오류 한 줄 없이), 반대로 별표
        쓰기가 방금 담은 종목을 지운다. 리뷰가 둘 다 **재현**했다. 처방:
        네트워크는 락 **밖**, 쓰기 직전 락 안에서 **다시 읽는다**(중복 검사도
        다시). 회귀는 넓은 창(느린 yf 스텁)을 쓰는 `add_favorite` 는 **두
        스레드로 값**을 재고, 서브밀리초인 `remove`/`reorder` 는 **AST 전수**
        ("`_save()` 는 `with _DISK_LOCK:` 안에서만")로 못박는다 — 그 가드가
        켜지자마자 `_cli_sort_saved` 를 잡았다(#87a).
        ⚠️ 주석이 자기 자신에 대해 거짓이면 다음 사람이 그대로 믿는다(#286).
    (f) **High** — `장중` 을 `종가` 라고 적었다. 시장타이밍 보드가 같은 원천
        (`fetch_vkospi_rows`)에 대해 이미 `vol_asof_label` 로 그 판정을 갖고
        있었는데(사용자 2026-08-20 "VKOSPI 가 현지 10:26 에 08-20 종가" 가
        그 함수를 만든 이유다) 리터럴로 복제해, **한 카드가 두 말**을 했다 —
        기준일 줄은 `🕒 장중(미확정)`, VKOSPI 는 `2026-09-11 종가`(#43a·#34·#38).
        3시간 주기 재생성은 KR 장중(09:00~15:30)에도 돈다. **그리고 내 테스트가
        `note == "2026-09-10 종가"` 라는 리터럴을 못박아 버그를 축복**하고
        있었다(#19) — 라벨은 `vol_asof_label` 과 같은지로 재고, 장중 케이스를
        따로 둔다.
    (g) 그 밖: 레지스트리 단일출처 AST 단언이 **아무것도 안 쟀다**(`Compare.left`
        가 하필 그 이름일 때만 봄 — 게이트를 흩는 변형 셋이 전부 통과, #291)
        → 레지스트리에 **합성 시장**을 넣어 규약을 태운다(#85) · `acquire()` +
        플래그는 그 둘 사이의 시그널에 락을 **영구히** 남긴다 → `with` ·
        재렌더 뒤 응답이 오면 리스너가 겹쳐 클릭당 POST 가 두 번(`isConnected`
        로 빠진다) · 정렬 안 되는 `<th>` 가 `.dtbl th` 어포던스(cursor·hover·
        `::after ↕`) 때문에 정렬되는 척했다 · 마지막 별을 지우면 필터만 남아
        **빈 표**가 됐다(나라 필터처럼 자동 해제) · 빈 VKOSPI 의 세 갈래
        (크리덴셜·빈 응답·**타당범위 밖**=지수코드 변경)를 한 문구로 뭉뚱그렸다
        (#82 — `vkospi_rows_with_reason` 으로 가르고 값만 쓰는 얇은 래퍼는
        남긴다, #129).

### 실수 #345

345. **감지기가 제 사건을 못 잡고, 사다리가 요구 대신 '아무거나'로 폴백하고,
    감사가 제 계약을 바꿨다**(2026-09-12 네이버 SPA — 사용자 "최근 리서치액션좀
    잘 좀 봐줘봐....목표가/투자의견 + 한국업종별 시세탭이랑...여기 원래 테마만
    있으면 돼. … 이거 여전히 최신꺼 못가져오는데...제발 제대로 좀 해줘" ·
    "관심종목 중요표시 오류나잖아.."):

**증상 셋과 원인**
- 테마 목록이 121,896B 를 받으면서 0행 → 34시간 낡은 스냅샷 서빙.
- 리서치 상세(목표가·투자의견)가 한 건도 안 읽힘.
- 관심종목 ★ 클릭 시 `중요표시 변경 실패` — **코드가 아니라 배포 문제**였다.
  VM 실측: `ExecMainStartTimestamp=01:37:43` vs `dashboard_server.py mtime=02:58`
  → 대시보드 프로세스가 80분 낡은 코드를 들고 있어 `/api/favorite_star` 가 404.
  `market.html` 은 `stock-bot` 이 굽고 `/api/*` 는 `stock-bot-dashboard` 가
  답하는데 `auto-update.sh` 가 후자를 `sudo -n systemctl restart` 로만 재시작한다.

**셀프리뷰가 잡은 것(6)**
1. `code_freshness._STARTED = time.time()` + 호출부의 **지연 import** → 배포 직후
   첫 요청이 시각을 찍어 `시작 > 소스 mtime` → 감지하려던 그 상태에서 `stale=False`.
   `/proc/self/stat`(22번 필드) + `/proc/stat` 의 `btime` 으로 실측하게 바꿨다.
2. 일시정지 중 사다리 전멸 → 탐색이 raw `requests` 로 정지된 호스트를 두드리고,
   '못 찾음' 메모가 6시간 냉각을 걸어 정지 해제 뒤에도 진짜 탐색을 막았다.
3. `_DETAIL_RUNGS` 모듈 전역 — 풀 워커 6개의 read-modify-write 로 수를 잃고,
   시장·산업·종목 세 화면의 건수를 한 통에 섞었다. 경로를 **행에** 싣도록 변경.
4. 프로브가 `collect_themes_json()` 을 3-튜플로 풀었는데 제품이 4개가 됨 →
   `ValueError` 가 `except` 에 삼켜져 멀쩡한 사다리가 '실행 실패' 로 찍혔다.
5. 테스트 스텁 3개가 이름이 바뀐 함수를 겨눠 실제 네이버로 샜다(conftest 가 잡음).
6. 경로 배지가 정상 경로에서도 늘 떴다.

**독립 리뷰가 잡은 것(요지)**
- **Blocking**: 소켓 테스트가 `_authorize()` 를 타는데 CLAUDE.md §Stance 가 VM
  `.env` 에 요구하는 `DASHBOARD_USER`/`PASSWORD` 가 있으면 401 → `make test` 가
  무관한 커밋에서 빨간불(#294). 실측 재현 후 harness 에서 인증을 끈다.
- **High**: 테마 사다리에 형제(`_UPJONG_DEFAULT_PAGE`/`_UPJONG_MIN_GROUPS`)의
  하한 가드가 없어, 원천이 `page` 를 무시하면 100개·`pageSize` 를 무시하면
  20개만 받고 `partial=False` 로 캐시에 구웠다(266개 중). 화면은 '전체 테마 N개'.
- **High**: 상세 사다리의 폴백 조건이 `tgt is not None or rating` — 부분 성공이
  **동작하는 폴백을 죽였다**. `and` 로 바꾸고 빠진 칸만 HTML 이 채우게 합쳤다.
- **High**: `/health` 의 테마 행을 `fetch_themes()` 로 바꾼 것이 (a) 캐시를 읽어
  34시간 낡은 스냅샷에 ✅ (b) 정지를 존중해 `/naverpause` 중에도 ✅ (c) 운영
  캐시에 쓰기 (d) `finance HTML` 버킷을 JSON 성공으로 채워 '`HTML 경로만 막힘`'
  영향 문구를 **영영 못 뜨게** 만들었다. raw 줄 + 스냅샷 줄 **두 줄**로 분리.
- **High**: `wrong_resource`·`_via` 스탬프가 헬퍼 테스트만 있어 **한 줄 삭제
  뮤테이션이 전 슈트를 통과**했다. 배선 E2E 로 보강(둘 다 발화 확인).
- **Medium**: 탐색이 청크에서 읽은 경로의 **호스트를 추측**해 `✅ 탐색됨` 으로
  메모했다 — 후보 × 검증된 두 호스트를 실호출해 값이 오는 것만 채택하게 변경.

**교훈**
- #35('감사는 화면이 쓰는 그 경로를')에는 **범위**가 있다 — 그 줄의 계약이
  '원천이 지금 답하나' 면 raw 여야 한다. 화면이 뭘 들고 있나는 별도 줄(#45).
- #136('폴백 조건은 요구 충족 여부')을 한 커밋 안에서 **한쪽에만** 적용했다.
  같은 규칙을 쓰는 자리를 그 커밋에서 전부 grep 할 것(#38·#147).
- 새 수집 경로엔 **형제의 가드를 그대로** 옮길 것.
- 진단은 반환 **모양**을 제품에서 파생시켜 대조할 것(#252).
- 테스트가 **레포가 요구하는 설정에서** 깨지면 시한폭탄이다(#294·#249·#291).


### 실수 #346

346. **이득 0인 파라미터가 400 을 불렀고, 화면은 그 400 대신 마지막 후보의
    404 를 적었고, 전멸한 사다리를 클릭마다 처음부터 다시 걸었다**
    (2026-09-12 테마 사다리 — 사용자 "+ 테마별 시세 들어가는데 시간이 꽤
    걸리는데 이건 양이 많아서 그런건가?"):

**실측(VM 프로브 v6)**
```
⑦ 테마 JSON 사다리
   · domestic/theme        ❌ 원천이 HTTP 400
   · domestic/theme(무접미) ❌ 원천이 HTTP 404
   · front-api/theme       ❌ 원천이 HTTP 404
⑨ 청크 2.8MB 에 테마 API 경로 0건
⑩ 테마 목록: ❌ 전멸 — 주소를 모른다
```
한 시간 전(v5) **같은 1순위 주소**가 100행을 줬다. 즉 주소는 살아 있고
우리 요청이 거부된 것이다.

**셋을 갈라 고쳤다**
1. **이득 0인 파라미터는 거절의 후보일 뿐이다.** v5 의 ④ 가 이 API 가족은
   `page` 를 **무시하고 `pageSize` 만** 듣는다고 확정했는데(업종
   `?page=2` → 첫 행 동일) 우리는 계속 `page` 를 얹고 있었다. 이득이 0인
   파라미터를 붙여 둘 이유가 없다 — **증명된 호출 모양**(업종
   `?pageSize=100`)을 그대로 쓰고, `page` 가 듣는 형제(리서치)를 위해
   2쪽부터만 얹는다(#61 이 파라미터가 비용의 어느 단계를 줄이나).
2. **여러 후보의 실패 중 '마지막' 을 적으면 처방이 틀린다.** 화면은
   `⚠️ 원천이 HTTP 404` 라고 말해 '주소가 사라졌다 → 새 주소를 찾아라'
   로 읽혔지만, 고칠 자리는 **우리 요청**이었다. `naver_diag.reason_rank`
   가 갈래를 순위로 매기고(0 일시정지 / 1 답했는데 거절·못 읽음 / 2 주소
   없음·못 닿음 / 3 판정 불가) `pick_theme_reason` 이 가장 행동 가능한
   것을 고른다. 같은 순위면 **앞 후보**가 이긴다 — 사다리 순서가 곧
   증명된 순서다(#275·#82).
3. **전멸한 결과는 캐시에 안 굽히므로(#280) 클릭마다 전부 다시 걷는다.**
   JSON 사다리(3후보 × 한도 3) + 죽은 옛 HTML 7쪽이 요청마다 순손실이었다
   — 사용자가 느낀 '느림'은 **데이터 양이 아니라 실패 재시도**다.
   `theme_fail.json` 에 사유·단 표시를 적고 **10분만** 믿는다(#152·#161·
   #303 실패는 짧게만).

**같이 지킨 것**
- 냉각은 **제품 경로에만**(`_collect_and_store`) — `--check`·프로브는
  `collect_themes` 를 직접 부르므로 재는 일이 막히지 않는다(#35 의 경계,
  #345c). `--check` ②-e 가 남은 냉각을 적어 ③ 실측과 화면이 왜 다른지
  운영자가 짐작하지 않게 한다(#82).
- **일시정지는 기록하지 않는다** — 원천이 죽은 게 아니라 우리가 안 물어본
  것이다(#79·#143·#345). 기억하면 정지를 푼 뒤에도 10분을 더 빈 화면으로
  산다. 판정은 `reason_rank == 0` 으로 재사용한다.
- 냉각 중엔 `refreshing` 을 **False** 로 — 배경을 띄워 봐야 즉시 빈손이다
  (#25 늘 뜨는 배지는 아무것도 안 재는 것과 같다 · #345).
- 화면이 **"직전 기록 · N분 M초 뒤 재시도"** 라고 밝힌다 — 이 사유는 지금
  잰 것이 아니다(#165 안 잰 것을 단정하지 말 것 · #43).
- 성공하면 기록을 지운다 · 냉각이 식으면 **반드시 다시 시도**한다(#178
  주기적으로 발동하는 가드는 계열을 영구히 멈출 수 있다 — 회귀가 반대
  증거로 고정).
- 단마다 **소요를 싣는다**(#69·#110 재지 않으면 '느리다'는 진단이 아니다).

**뮤테이션 6종 발화 확인**: 1쪽에 `page` 재부착 · `marks[-1]` 로 되돌리기 ·
냉각 단축회로 제거 · PAUSED 가드 제거 · `fetch_themes` 냉각 분기 제거 ·
화면 냉각 문구 제거.

**교훈**
- 원천이 무시하는 파라미터는 **무해하지 않다** — 이득이 0이면 지울 것.
  "지금 동작하니 그대로 두자"가 400 을 만나면 원인 후보가 하나 늘어난다.
- 실패가 캐시되지 않는 경로는 **재시도 비용이 요청마다 곱해진다**. '부분·빈
  결과를 굽지 않는다'(#280)와 '실패를 짧게 기억한다'(#303)는 **다른 축**이고
  둘 다 필요하다.
- 소요를 안 실으면 '느리다'의 원인을 사용자가 짐작한다 — 사용자는 '양'을
  의심했고 실제 원인은 **실패 재시도**였다.

### 실수 #347

347. **가설을 반만 적용해 고치려던 증상을 그대로 남겼다 — 그리고 그걸 지킨다는
    테스트가 눈이 멀어 있었다**(2026-09-12 #346 배포 전 독립 리뷰, High 2 · Medium 1):

**H1 — 가설이 참일 때의 경로를 끝까지 안 따라갔다**
#346 은 "같은 주소가 `page` 를 얹은 요청에 **400** 을 줬다" 를 가설로 세우고
**1쪽에서만** `page` 를 뺐다. 그런데 2쪽부터는 그대로 얹는다 — 즉 **가설이
참이면 2쪽이 반드시 400** 이고, 그 자리의 코드는
```python
if raw is None:
    return ((got, why, True, False) if got else (None, why, False, False))
                          #  ↑ saturated=False
```
라 한도 사다리(100→300→1000)가 **거기서 멈춘다**. 결과는 266개 중 **100개** ·
`partial=True` → `_collect_and_store` 가 캐시 거부 → **클릭마다 재수집**.
`themes` 가 비지 않으니 (c)의 냉각도 이 경로를 전혀 안 막는다 — 사용자가 신고한
'느림'이 **그대로 남는다**. 화면은 `전체 테마 100개` 라고 적고(#45), 그 파일의
주석이 스스로 "화면이 '전체 테마 100개' 라고 적고 순위가 조용히 틀린다" 고
경고하고 있었다.

리뷰 실측(시뮬레이터: `page` 붙으면 400 · `pageSize` 는 들음 · 266개):
```
요청 [{'pageSize':100},{'pageSize':100,'page':2}] → 100개 · partial=True
     ← pageSize=300 재질의 **없음**
렌더: h2 = "전체 테마 100개" · 사유 줄 비어 있음 · 1·2회차 모두 HTTP 2건(캐시 0)
```
처방: **1쪽이 상한까지 찼는데 2쪽을 못 받았으면 포화**다 — '목록 끝'이 아니라
더 있는데 못 받은 것이므로 한도를 올려 다시 묻는다(#136). 판정은 파싱 뒤 행
수가 아니라 **원천이 준 원시 수**(`n_first`)로(#342 — 못 읽은 행 하나가 경고를
끄면 안 된다).

**H2 — 픽스처가 '이미 정답인 순서'면 정렬을 지워도 통과한다**
`pick_theme_reason` 회귀 둘이 **첫 후보가 이미 가장 행동 가능한** 픽스처였다
(400 이 1순위 / 동순위). `sorted(fails, key=…)[0]` → `fails[0]` 뮤테이션이
**42개를 전부 통과**했다(리뷰 실측 — 다른 13종은 잡혔다). 그런데 현실 배치는
정확히 그 반대다: `rungs = [("탐색됨", memo)] + _THEME_API_RUNGS` 라 **옛 탐색
메모가 0단**이므로 0단 404 · 1단(증명된 주소) 400 이면 순위가 없을 때
`원천이 HTTP 404 (탐색됨)` — **고치려던 바로 그 오보**가 나온다.
→ 그 배치를 픽스처로 만들어 값으로 고정(#20·#141·#91c).

**M1 — 꼬리표를 한 경로에만 달면 지시서가 다른 경로에서 거짓이 된다**
냉각 안내("직전 기록 · N분 뒤 재시도")를 `theme_status` 안에만 뒀는데 그 함수는
`stale`(= 쓸 수 있는 저장분이 있을 때)에만 돈다. 새 배포·캐시 비움 상태에서
원천이 죽으면 2회차부터 **저장분 없는 빈 결과 + cooldown** 이 나오고, 그 payload
엔 `stale` 이 없어 화면이 **10분 전 기록을 방금 잰 것처럼** 적었다(#165·#43).
CLAUDE.md #346 이 그 문장을 약속으로 적어 뒀으므로 **지시서가 자기 자신에 대해
사실이 아닌 것을 말한 것**이다(#286). → `theme_reason_text` 한 함수로 빼서 두
경로가 같이 쓴다(#38).

**Low 4(전부 반영)**
- `_clear_theme_fail` 독스트링의 사유가 **성립하지 않았다** — `_cache_write` 가
  tmp+`os.replace` 라 재기록마다 mtime 이 새로 잡히고, 냉각 중엔 조기반환이라
  '살아 있는 메모 + 성공' 자체가 제품 경로에 없다(#291 계열 · 가드가 재는 범위를
  넘는 주장을 독스트링에 적지 말 것, #55·#286).
- 주석의 귀속이 틀렸다("리서치 형제를 위해 2쪽부터") — `_theme_fetch_one_size`
  를 부르는 곳은 테마 사다리와 탐색 검증뿐이고 리서치는 자기 페이징을 쓴다.
  틀린 근거는 H1 을 고칠 때 "리서치가 깨진다"는 헛걱정을 만든다(#55).
- `reason_rank` 표가 429·5xx 를 "우리 요청·파서를 고친다" 로 묶었다 — **정렬
  값은 옳고 처방 문구만 거짓**이다(#82·#292 틀린 라벨).
- 픽스처가 맨 `PAUSED` 를 썼는데 제품이 만드는 문자열은 라벨이 붙은 모양이다
  (#155) — 지금은 부분문자열 검사라 통과하지만 다음 리팩터를 못 잡는다.

**리뷰가 자기 계수 오류를 자백했다**: 첫 뮤테이션 실행에 `--timeout=300`
(pytest-timeout 미설치)을 붙여 **모든 뮤테이션이 rc≠0 = '잡힘'** 으로 보였다.
꼬리 출력이 빈 것을 보고 플래그를 빼고서야 H2 가 드러났다 — 감사 도구의 계수
패턴부터 의심할 것(#47).

**교훈**
- **가설을 세웠으면 그 가설이 참일 때의 경로를 끝까지 따라가라.** "X 가 원인이다"
  로 한 자리를 고치고 나면 "그럼 X 는 다른 어디에 아직 있나"를 같은 턴에 물어야
  한다 — 반만 적용한 가설은 증상을 못 고치면서 고쳤다는 인상만 준다.
- **픽스처가 '이미 정답인 순서'면 그 정렬 코드는 무보장이다.** 순위·우선순위를
  넣었으면 **순위가 실제로 순서를 바꾸는** 배치로 재라.
- **안내 문구를 넣은 경로가 그 상태의 유일한 경로인지** 확인할 것 — 아니면
  지시서에 적은 약속이 나머지 경로에서 거짓이 된다.

### 실수 #348

348. **예산을 두면 그 예산 밖은 영원히 빈칸인지 물을 것 — 재료가 안 바뀌는 값은
    캐시가 답이다**(2026-09-12 리서치 상세, 사용자 "투자의견이랑 목표가도
    안나오는것들 최대한 모두 나오게"):

**증상** 화면이 `목표가·투자의견은 최신 35건에만 붙였습니다(상세 수집 예산 40건 ·
나머지 260건은 빈칸)` 라고 적고 그 260건이 **매 주기 같은 260건**이었다.
2026-09-12 에 창을 일주일로 넓히자(쪽 이어받기) 행이 20 → 295 가 됐는데
`_DETAIL_BUDGET = 40` 은 그대로라, 41번째부터는 **몇 주기를 돌아도** 채워질 경로가
없었다. 예산 자체는 옳다(#116 본문이 아닌 값을 본 응답 경로에서 부를 땐 예산과
캐시를 같이) — 빠진 것은 **캐시** 쪽이다.

**처방 — 예산을 키우지 말고 '이미 읽은 것을 다시 안 읽게'**
발행된 리포트의 목표가·투자의견은 **안 바뀐다**(정정본은 새 `nid` 로 온다).
그래서 `research_detail.json` 에 nid 별로 적고, 예산은 **캐시 미스에만** 쓴다:
- 값이 **전부 있는** 배치라면 1주기 40 · 2주기 80 · 3주기 100% · 그 뒤 네트워크 0
  (회귀가 네 주기를 실제로 태워 값으로 고정).
- ⚠️⚠️ **그런데 '빈 결과' 를 한 통에 담으면 수렴하지 않는다**(독립 리뷰 2026-09-12
  Blocking, 실측): 실패 TTL(15분)이 수집 주기(`_MARKET_TTL_HOURS` 1시간)보다 짧아
  음성 캐시는 **다음 주기 전에 항상 만료**된다. 그래서 값이 없는 리포트(NOT RATED·
  탐방노트·상세 404)가 매 주기 날짜 상위 40건을 영구 점유하고 그 아래 행은 **한 번도
  시도되지 않는다** — 값 있는 75건이 아래쪽에 있는 배치에서 24주기 뒤에도 화면
  **0/295 · 시도 40/295 · 누적요청 960** 이었다(갈래를 나누면 75/295 · 시도 295/295 ·
  누적요청 295). 그 상태에서 화면의 `남은 220건은 다음 주기에 채웁니다` 는 **영원히
  지켜지지 않는 약속**이고(#165·#43), 비용도 '신규 몇 건' 이 아니라 80 HTTP/주기로
  옛 판과 같다.
- 그래서 **원천이 답했나**로 가른다(#82 — 같은 '빈 결과' 인데 처방이 반대다):
  값이 있다 → 30일 · **답했는데 값이 없다 → 30일**(그 리포트에 없는 것이다) ·
  **못 닿았다 → 15분**(원천 장애 한 번이 한 달 빈칸으로 굳으면 안 된다,
  #303·#161·#152). 코드에 두 경로가 이미 있었는데(`if not html:` = 못 닿음 ·
  마지막 반환 = 원천이 답했고 값이 없음) **같은 모양으로 저장**한 것이 원인이다.
- ⚠️ 단 '값이 없다' 는 **우리 파서의 판정**이다 — 원천이 서식을 바꾸면 전 행이
  '값 없음' 으로 30일 굳는다. 그래서 그 기록에만 `client_sig()`(모듈 소스 지문)를
  실어 **파서가 바뀌면 그 판정을 버린다**(#119·#233 — 손 bump 는 일곱 번 졌다).
  값이 **있는** 기록은 원천이 준 사실이므로 지문과 무관하게 산다.
- 캐시 쓰기는 **가장 아래 계층**(`_fetch_report_detail_via`)에 둔다 — 호출부가
  셋(시장·산업·개별종목)이라 한 곳에 둬야 세 화면이 안 갈린다(#38). 반환 지점이
  셋이므로 **셋 다** 적는다(한 곳만 적으면 폴백 경로가 매번 다시 친다).
- 디스크 쓰기는 워커가 아니라 **호출부가 한 번**(6스레드가 각자 쓰면 마지막이
  나머지를 덮는다) · tmp + `os.replace`(#280).
- 캐시 독자는 **어떤 바이트가 와도 안 던진다**(#331 — 던지면 그 맵을 읽는 화면
  셋이 통째로 빈다).

**화면 문구도 같이 고쳤다** — `최신 35건` 은 **무엇 중의 35 인지** 안 말한다(#45
모집단 · #82 갈래). 이제 `목표가·투자의견 35/295건(저장분 0 · 이번 수집 40 ·
예산 40건) — 남은 220건은 다음 주기에 채웁니다` 라, **다음 주기 출력이 곧
측정**이 된다(커버리지가 오르는 게 화면에 보인다). 예산이 남았는데도 못 채운
행은 갈래가 다르다("상세에 목표가·투자의견이 없는 리포트") — 처방이 정반대이므로
이름을 나눈다(#82).

⚠️ **테스트가 이 캐시를 오염시키면 운영이 한 달을 앓는다** — 30일 TTL 이라
가짜 nid 하나가 오래 산다. 격리는 **루트 `conftest.py` 의 import 시점
리다이렉트**(`_redirect_disk_caches`, 되돌리지 않는다)에 넣고 메모리 사본은
`tests/conftest.py` 에서 같이 비운다(파일만 돌려놓으면 이미 읽어 둔 맵이 다음
테스트로 샌다, #30·#344). 실제로 격리 전 실행에서 `저장분 1` 이 찍혀 오염이
관측됐다 — conftest 주석이 "오염을 관측하면 그 모듈을 여기 한 줄로 추가할 것"
이라고 적어 둔 그 경로다.
⚠️ **나는 그 리다이렉트를 틀린 파일에 넣고 지시서에 '세션' 이라고 적었다**(독립
리뷰 Medium-1) — 동작하는 기전은 루트 conftest 의 import 시점 교체이고, 내가 고친
`tests/conftest.py` 쪽은 **함수 스코프**라 daemon 스레드도 `make test` 의 두 번째
프로세스(`pytest bot/tests`)도 못 덮는다. 그 파일의 주석이 스스로 그렇게 적어 두고
있었다. 지시서가 자기 자신에 대해 거짓이면 다음 사람이 가드를 건너뛴다(#286).

**회귀가 눈이 멀었던 자리 셋**(독립 리뷰 High·Medium — 전부 뮤테이션 실측):
- **영속을 한 번도 안 쟀다** — 3주기를 **같은 프로세스**로 돌리니 `_DETAIL_MEM` 이
  이어져, `detail_cache_flush()` 두 호출을 **모두 지워도** 4건이 green 이었다.
  주기마다 메모리 사본을 비워 **재시작을 흉내 내야** 디스크 파일만으로 커버리지가
  오르는지 잰다(#20·#91c).
- **오늘 운영에서 유일하게 도는 경로가 무가드였다** — 픽스처의 JSON 단이 목표가·
  의견을 둘 다 줘서 조기반환만 타고 **옛 HTML 경로에 한 번도 안 닿았다**. 그 경로의
  `detail_cache_put` 을 `pass` 로 바꿔도 green. 픽스처는 **오늘 실제로 도는 경로**로
  짤 것(#155).
- **단일 종목 경로의 유일한 캐시 읽기**(`_fetch_report_detail_via` 첫 줄)도 무가드
  였다 — 시장 경로는 prefill 이 대신 읽어 준다.

**그리고 감사(`--check` ④)는 캐시를 우회한다** — 그 줄이 묻는 것은 "원천이 지금
답하나" 이므로, 30일 캐시를 읽으면 원천이 죽은 날에도 옛 값으로 ✅ 가 찍힌다
(#35 의 경계 · #321·#345c). `_fetch_report_detail_via(nid, use_cache=False)` 로
읽기·쓰기를 함께 끄면 진단이 운영 캐시를 건드리지도 않는다(#264·#283).

**tmp 파일 이름은 프로세스 상수면 안 된다**(독립 리뷰 L1, 실측 재현) —
`ThreadingHTTPServer` 에서 시장 경로와 종목 경로의 flush 가 겹치면 둘이 **같은 tmp**
를 쓰고 뒤엣것의 `os.replace` 가 ENOENT 로 죽어 그 flush 가 조용히 유실된다.
`threading.get_ident()` 로도 부족하다 — **끝난 스레드의 id 가 재사용**되어 6개 중
2개가 같은 이름을 받았다(#25 이름이 아니라 실측). flush 마다 늘어나는 번호로 가른다.

⚠️ **스텁은 원천 쪽에 건다** — 첫 회귀가 제품 함수(`_fetch_report_detail_via`)를
통째로 갈아끼워 그 안의 캐시 쓰기가 빠졌고, 커버리지가 안 늘어 **fix 가 틀린
것처럼** 보였다(#155·#20). 한 층 아래(`_detail_json`)를 스텁하자 계약이 섰다.

⚠️ **정렬이 끼면 입력 슬라이스로 재지 말 것** — 2주기가 1주기와 다른 nid 를
쳤는지 `rows[:40]` 과 대조했는데, 수집기는 날짜로 정렬한 뒤 자르므로 그건 다른
집합이다. **1주기가 실제로 친 집합**과 대조해야 잰다(#91b 재는 대상이 맞나).

**교훈**
- 예산을 넣을 땐 "예산 밖은 **언젠가** 채워지나, 아니면 영원히 빈칸인가"를 먼저
  물을 것(#171 가드가 '못 만든다'로 끝나면 그 자리가 영원히 비는지 — 그 예산판).
- **재료가 안 바뀌는 값**이면 답은 예산 확대가 아니라 캐시다 — 그러면 커버리지는
  시간이 해결하고 정상 상태 비용은 신규분뿐이다.
- 수량을 적는 화면은 **분모**를 같이 적을 것. 분모가 없으면 사용자도 나도 그 수가
  좋아지는지 나빠지는지 모른다.

### 실수 #349

349. **사다리의 한 단이 거절되면 이미 받은 값을 버리고 있었다 — 그리고 원천이
    적어 보낸 거절 사유를 버려 두 라운드를 추측으로 썼다**(2026-09-12 테마 400):
    `_theme_json_rung` 은 한도를 100→300→1000 으로 키우는데, 큰 한도가 거절되면
    `return None`("수신 실패는 크기를 바꿔도 같다")이라 **직전 한도로 받은 100행이
    통째로 사라졌다** — 그 단이 실패로 찍히고 뒤의 추측 후보 404 만 남아 화면은
    40시간 낡은 스냅샷에 '갱신 실패' 를 적는다. 폴백·재시도 조건은 '실패했나' 가
    아니라 **'요구를 충족했나'** 이고(#136·#345b), '없다' 고 말하기 전에 **우리가
    버린 건 아닌지** 먼저 물을 것(#148).
    ⚠️ 더 근본은 가시성이었다 — 공용 `get_json` 이 non-200 에서 **본문을 버리고**
    상태코드만 남겼다. 네이버는 거절할 때 스스로 이유를 적어 보내는데(#325 가
    볼린저에서 그걸 읽어 갈랐다) 그 선행 사례가 공용 경로엔 안 옮겨져 있어,
    `HTTP 400` 하나로 '주소가 죽었나·파라미터가 틀렸나·한도를 넘겼나' 가 안
    갈렸다(#82). 그래서 두 라운드를 파라미터 추측으로 썼다 — 같은 증상 2회+ 면
    다음 패치가 아니라 **가시성**이다(#12·#109 원문 표본을 같이 찍을 것).
    ⚠️ 그리고 캡처를 보고 "내 가설이 반증됐다"고 말할 뻔했다. 화면이 적은 사유의
    **형태**(`… (domestic/theme)` 라벨 괄호)는 그날 배포분만 만들 수 있고 커밋
    시각이 그걸 확정한다 — 무엇이 반증됐는지는 **재고 나서** 말할 것(#12·#165).
    ⚠️⚠️ 그리고 **이 fix 가 만든 냉각을 독립 리뷰가 배포 전에 되돌리게 했다**.
    "부분도 캐시에 안 굽히니 냉각을 걸어 싸게 만들자" 가 실측에서 새 실패모드
    둘을 냈다 — 저장분이 있으면 화면이 `100개(오늘)` ↔ `266개(어제)` 를 10분
    주기로 **오가고**(#45 모집단이 새로고침마다 바뀐다), 저장분이 없으면 캐시도
    냉각도 안 생겨 **수렴 지점이 없다**(#171). 게다가 전제부터 틀렸다: 부분은
    값을 돌려주므로 사다리가 1단에서 끝나고 죽은 옛 HTML 7쪽을 아예 안 걷는다
    — 비싼 건 전멸이지 부분이 아니다(#61 이 파라미터가 **비용의 어느 단계**를
    줄이나). 캐시·냉각을 손대기 전에 "그래서 이게 어느 경로를 고치나"를 코드로
    짚을 것(#307).
    ⚠️ 같은 리뷰가 셋을 더 잡았다: 실패 사유를 `한도가 거절됐습니다` 로 **단정**
    해 타임아웃·일시정지까지 '원천이 한도를 막는다' 로 읽혔고(#165 잰 것만
    적을 것), 새로 만든 본문 표본이 **비밀값 마스킹을 안 거쳤고**(형제
    `markup_sample` 은 거친다 — 공용 헬퍼만 빠지는 #38 의 전형), 13.6MB 오류
    페이지를 **자르기 전에 통째로 디코드**하고 있었다(#71 상한 없는 스캔).

### 실수 #350

350. **원천이 답을 적어 보냈는데 내 자르기가 그 숫자를 가렸고, 내 요약 문구가
    더 행동 가능한 사유를 덮었다**(2026-09-12 테마 400 VM 실측): #349 가 본문을
    싣게 하자 원천이 즉시 답했다 — `{"detailCode":"too_big", … "pageSize":
    ["Number must be less than or equal…` **zod 검증 오류**다. 그런데 표본을
    원문 그대로 120자에서 자른 탓에 **정확히 그 숫자 직전에서** 끊겨, 상한이
    100인지 200인지 모르는 채 한 라운드를 더 쓸 뻔했다(#156·#338 에 "자르는
    자리가 다음 결정을 가리지 않는가를 먼저 물을 것" 이라고 적어 놓고 또 밟았다).
    자르기 **전에 구조로 요약**하면 결정적 필드·값이 앞에 온다.
    ⚠️ 그리고 상한은 **추측해 이분 탐색할 일이 아니다** — 원천이 말한 값을 읽어
    그대로 다시 묻는다(#64·#86). 비교 대상은 방금 거절당한 크기가 아니라
    **성공한 가장 큰 한도**다(`max(tried)` 로 쓰면 상한이 늘 더 작아 재시도가
    한 번도 안 돈다 — 테스트가 잡았다, #91b).
    ⚠️⚠️ 더 아픈 것: 같은 실행에서 화면이 적은 사유가 `한도 300 요청이 실패`
    뿐이었다. **왜 100에서 멈췄나**(쪽이 안 먹는가 · 2쪽이 거절됐는가)가 진짜
    다음 수인데, #349 에서 내가 그 자리에 넣은 문구가 직전 한도의 사유를
    **덮어썼다**. 사유를 합칠 땐 **더 행동 가능한 쪽을 앞**에 두고 둘 다
    남길 것(#275·#292). 쪽 번호도 적는다 — 1쪽 실패와 2쪽 실패는 처방이
    다르다(#82).
    ⚠️ 그리고 '`page` 를 얹으면 400' 이라는 #346·#347 의 가설은 이 실측으로
    **반증**됐다(400 은 `pageSize` 상한이다). 가설로 지운 파라미터는 가설이
    깨지면 되돌려야 하므로, 그 판정 근거를 사유에 남겨 두는 것이 곧 안전망이다.
    ⚠️⚠️ **그런데 이 fix 가 운영 경로에서 한 번도 안 돌았다**(독립 리뷰
    Blocking): 전날 내가 "표본은 한 번만 만든다" 며 `get_json` 이 `body_sample`
    로 **이미 120자로 자른 문자열**을 `body=` 로 넘기게 해 둬, `error_brief` 의
    `json.loads` 가 늘 실패했다 — 그 상태로 신규 회귀 **12개가 전부 green**
    이었다(전부 `http_reason(body=원문바이트)` 를 손으로 부르거나 `_get2_json`
    을 스텁했다). 새 기능을 넣었으면 **제품 진입점을 통과하는 테스트 하나**를
    반드시 둘 것(#20·#79) — 중복 제거 최적화가 자료형을 바꾸면 그 아래 계층이
    조용히 죽는다.
    ⚠️ 같은 리뷰가 셋 더: 상한 정규식이 **필드를 안 가려** `page` 상한 5 를
    읽어 `pageSize=5` 로 재시도할 수 있었고(#46 위치로 추정하지 말 것) ·
    요약이 `body_sample` 의 태그·`<`/`>` 제거를 **우회**했으며(그 자리를 대신
    쓰는 함수는 같은 살균을 거쳐야 한다) · 마스킹이 **자르기 뒤**라 상한에서
    잘린 값이 8자 미만이 되어 패턴을 빠져나갔다(§Secrets — 마스킹이 먼저다).
    그리고 그 마스킹 회귀의 첫 픽스처는 값이 **통째로** 잘려 어느 순서든
    안 새는 바람에 뮤테이션이 통과했다 — 경계를 값 **한가운데**에 두어야
    발화한다(#91c).

### 실수 #351

351. **원천이 천장을 말해 줬다 — 그리고 그 값을 사다리 첫 단으로 올리자 두
    가지가 깨졌다**(2026-09-12 테마, #350 배포 뒤 VM 실측): `pageSize` **상한
    200** 이고 `page` 는 **무시**된다(가득 찬 쪽을 받았는데 새 행이 0). 즉 이
    엔드포인트의 천장은 266개 중 **200개**다. 사다리가 100→300(거절, 상한
    200 학습)→200 으로 스스로 찾아냈다 — #350 의 '원천이 말한 값으로 다시
    묻는다' 가 실제로 일했다.
    ⚠️ 그래서 첫 단을 200 으로 올렸더니 **둘이 깨졌다**: (a) 상한을 **안
    말하는** 원천이 첫 단을 거절하면 빈손으로 끝난다(#171) → 사유에서 상한을
    못 읽으면 **절반으로 물러나** 한 번 더 묻는다(추측이 아니라 "너무 크게
    물었으니 작게") (b) `pageSize` 를 받아들이면서도 쪽을 100개씩 끊어 주는
    원천에선 첫 쪽 100행을 **'목록 끝'으로 읽어** 통째로 잘린다 → 100 을
    첫 단으로 유지하고 200 을 뒤에 둔다. **상수 하나를 올리는 변경도 그
    상수를 전제하던 경로를 전부 따라가야** 한다(#347 가설을 반만 적용하지 말 것).
    ⚠️ 가드 둘이 **눈이 멀어 있었다** — '상한을 알면 더 큰 크기를 안 묻는다'
    와 '절반 물러나기' 둘 다 뮤테이션이 통과했다. 앞엣것은 실측 경로(상한
    200 = 마지막 단)에서 **영영 발화하지 않아서**, 뒤엣것은 그 상태를 재현한
    테스트가 없어서다 — 가드를 넣었으면 **그게 실제로 발화하는 경로**로 재고,
    발화할 수 없으면 그 가드는 없는 것이다(#91·#291).
    ⚠️ 그 테스트의 첫 픽스처도 실측과 달랐다: 2쪽에 **빈 배열**을 줬는데 실제
    네이버는 `page` 를 **무시해 같은 목록**을 준다 — 빈 쪽은 '목록 끝'으로
    읽혀 사다리가 거기서 멈췄고, 그래서 150행 경로를 한 번도 안 탔다(#155
    픽스처는 원천이 실제로 보내는 모양대로).
    ⚠️ 남은 66개를 받으려면 다른 파라미터가 필요한데 **이름을 지어내
    배선하면 죽은 경로를 배포한다**(#151·#345). zod 는 모르는 키를 조용히
    버리고(200) 아는 키의 잘못된 값은 이름으로 지목하므로, 일부러 틀린 값을
    넣어 **원천이 스키마를 말하게** 한다(`--probe-params`, 읽기 전용·캐시
    무변경). 측정이 먼저고 배선은 그다음이다(#64·#86·#12).
    ⚠️⚠️ 독립 리뷰가 **아홉**을 더 잡았고 셋이 심각했다: (a) 절반 물러나기가
    **사유를 안 봐** 타임아웃·429·404 에도 발화 — 한 단이 3회 요청(15초×3)이
    되고 한도 초과 원천을 즉시 더 두드린다. 재시도는 **원천이 '요청이
    잘못됐다'(4xx)고 말했을 때만**(#82) (b) 뒷단이 **더 짧게** 주면 앞단의
    `partial` 증거가 덮여 **100/130 이 '전체'로 캐시되고 ✅ 배지**가 붙는다 —
    100 을 첫 단에 둔 보호가 200 단에서 무효화된 것이다. `last` 는 **더 많이
    받았을 때만** 갈아끼운다(#45·#280) (c) 프로브의 키 매칭이 **부분문자열**
    이라 우리가 매 요청에 싣는 `pageSize` 오류가 후보 `page` 를 '있음'으로
    만들었다 — 지어내지 않으려고 만든 도구가 정확히 그 죄를 지었다. 토큰
    경계로(#46 위치·형태로 추정 금지).
    ⚠️ 나머지: 기준선 행 수를 재 놓고 **판정에 안 써서**(#123 계열) 원천이
    실제로 듣는 필터 키가 '무시됨' 으로 배제됐다(200 인데 행 수가 다르면
    듣는 것이다) · 일시정지를 '도달 실패' 로 단정(처방이 정반대, #279) ·
    한 건도 못 쟀는데 rc=0 (#54) · **`main` 을 태우는 회귀가 0건**이라
    광고한 CLI 가 죽은 채 배포될 수 있었다(#252) · 사다리 값이 바뀌며
    불필요하게 뺀 단언("완전본이면 사유가 비어 있다")을 되살렸다 —
    **계약을 다시 쓸 때 "이 단언이 새 값에서도 참인가"를 먼저 재 볼 것**
    (참이었다, #222) · 주석 첫 문단이 "첫 시도가 200" 이라 단정해 다음
    사람이 순서를 '고쳐' 절단을 되살릴 수 있었다(#55).

### 실수 #352

352. **원천의 오류 봉투가 두 벌이었고, 한 벌만 파싱해 결정적 텍스트를 또
    잘랐다**(2026-09-12 `--probe-params` VM 실측): 후보 12종 중 11개가 200
    (모르는 키는 조용히 버려진다)이고 **`sortType` 만 400** 이었는데, 그
    응답은 zod 봉투가 아니라 `result` 에 담긴 **RFC7807 problem+json**
    이었다 — `message` 만 파싱하던 `error_brief` 가 `Bad Request` 까지만
    남기고 상세를 통째로 버렸다(#350 과 **같은 병의 두 번째 봉투**).
    한 원천이 오류 모양을 하나만 쓴다고 가정하지 말 것(#73 서식이 한 벌이라
    가정하지 말 것의 오류판).
    ⚠️ 그리고 **차이 자체가 측정**이다 — `sortType` 은 이름을 지목당하지
    않았지만(봉투가 달라서) 같은 요청 모양에서 혼자 4xx 였다. 모르는 키는
    200 이 오므로 그 차이가 곧 '원천이 읽고 있다' 는 증거다. 단 5xx 는
    빼야 한다(일시적 장애와 구별되지 않는다, #165).
    ⚠️ 뮤테이션 둘이 **다른 경로로 만족돼** 통과했다: (a) `result` 파싱을
    지워도 **원문 문자열 폴백**이 같은 글자를 담아 단언이 통과했다 —
    구조화된 출력(`detail: …` 접두)을 집어야 그 경로를 잰다 (b) 배선
    테스트의 픽스처 본문이 **키 이름을 담고 있어** 이름매칭이 대신
    만족시켰다 — 실측의 잘린 응답처럼 **이름이 없는 본문**이어야 차이
    판정을 잰다(#75·#91b 재는 대상이 맞나).
    ⚠️ 아직 모르는 것: `sortType` 의 **허용값**. 다음 실행이 RFC7807 의
    `detail` 을 통째로 찍으므로 거기서 읽는다 — 값을 지어내 배선하지
    않는다(#345 탐색은 '찾음'을 '동작함'으로 렌더하지 말 것).
    ⚠️ 독립 리뷰가 배포 전 넷을 더 잡았다(전부 같은 계열 — **차이 판정을
    믿으려면 그 차이가 정말 이 키 때문인지**를 먼저 물어야 한다):
    (a) 4xx 를 통째로 '요청 모양 오류' 로 본 탓에 **429·401·403·404** 가
        '원천이 이 키를 읽고 거절함' 으로 찍혔다(실측: 429 하나로 12개 중
        9개). 처방이 정반대인 갈래를 한 통에 담지 말 것(#82) →
        `REQUEST_SHAPE_4XX = (400, 413, 414, 422)` 를 `naver_diag` 단일
        출처로 두고 사다리의 반감 게이트와 프로브가 **같은 상수**를 쓴다(#38).
    (b) 그래도 **여러 후보가 같은 상태로 거절되면 그건 키가 아니라 환경**
        이다 — '이 키에만' 이 거짓이 된다. 차이는 **혼자일 때만** 차이다
        (#45 모집단) → 후처리가 공유 상태를 '환경 변화 의심' 으로 내린다.
    (c) `detail` 은 구조화되지 않은 한 덩이라 한도 160 이면 **또 잘린다** —
        이 함수가 막으려던 바로 그 실패다(#156·#350). 300 으로 올리고
        **RFC7807 상세를 맨 앞에** 싣는다(자르기는 늘 꼬리를 먹는다).
    (d) 픽스처가 **비-raw 바이트 리터럴**이라 `\"` 가 `"` 로 접혀 JSON 이
        깨졌고, 그래서 그 테스트는 RFC7807 경로가 아니라 폴백을 태우고
        있었다(#155 픽스처는 원천이 실제로 보내는 바이트대로).
    ⚠️ 그리고 (c) 의 가드가 **처음엔 눈이 멀었다** — 머리말이 짧아 순서를
    바꿔도 꼬리가 300자 안에 들어왔다. 길이가 있는 머리말로 강제해야
    발화하고, 그 김에 "상세가 먼저" 라는 **순서 자체**도 못박았다(#91c).

### 실수 #353

353. **원천이 스키마를 적어 보냈다 — 그런데 '허용값을 안다'와 '천장을 넘는다'는
    다른 사실이다**(2026-09-12 `--probe-params` VM 실측): 일부러 틀린 값을 넣자
    원천이 `유효하지 않은 sortType: [__probe__]. 허용값: [changeRate, fallCnt,
    …, type]` 로 **14종을 스스로 선언**했다(#64·#86 상태는 아는 쪽에 묻는다 —
    #351 이 심은 측정이 그대로 일했다). 후보 12종 중 11종은 200(모르는 키는
    조용히 버려진다)이라 **우리가 물은 후보 12종 중에서는** 이 엔드포인트가
    읽는 것이 `pageSize` 와 `sortType` 둘뿐임도 같이 확정됐다(원천 스키마
    전체를 잰 적은 없다 — 잰 범위를 빼고 '확정' 이라 적으면 과대 진술이다,
    #165·#286 지시서가 자기 자신에 대해 사실 아닌 것을 말한다).
    ⚠️ 그런데 14종은 전부 **정렬 키**이고 offset·필터가 아니다. 즉 "정렬을
    섞으면 266개가 다 온다"는 아직 **추측**이다 — 정렬이 순서만 바꾸고 같은
    상위 200개를 주면 합집합은 한 종목도 안 자란다. 배선 전에 그걸 재는
    `--probe-sorts` 를 심었다(정렬마다 받아 **새로 들어온 식별자**를 센다).
    값을 지어내 배선하면 죽은 경로를 배포한다(#151·#345 탐색은 '찾음'을
    '동작함'으로 렌더하지 말 것 · #12·#79 그 경로가 실제로 실행됐나).
    ⚠️ 허용값 목록을 **어구로 찾지 말 것** — `허용값:` 은 이 원천의 한국어
    문구일 뿐이라 원천이 언어를 바꾸면 통째로 눈이 먼다(#24·#65 문자열이
    아니라 구조로). 괄호 목록 중 **우리가 보낸 미끼를 담은 것**을 빼고 가장
    긴 것을 고른다. 그리고 그 목록은 **우리가 적지 않는다** — 원천이 늘리면
    다음 실행이 저절로 본다(#24 열거형 가드는 새 항목을 못 잡는다).
    ⚠️⚠️ 독립 리뷰가 배포 전 **셋을 잡았고 첫째가 이 도구의 존재 이유를
    뒤집었다**: (a) `if not measured` 만 막아 **1종만 재고도** "정렬은 순서만
    바꿉니다 · 천장을 못 넘습니다" 를 단정했다 — 이 도구의 유일한 목적이
    배선 값어치 판정인데 값어치가 있는데도 포기시키는, 가장 위험한 방향의
    거짓말이다(#165 재지 않은 것 단정 금지 · #54 · #274 값을 보여주는 것과
    판정하는 것은 다르다). **'자란다' 는 부분 측정에서도 참이지만 '안
    자란다' 는 전수를 재야** 말할 수 있다 — 갈래를 넷으로 갈랐다(자란다 /
    0종 ❌ / 부분 ❓ / 전수 판정). 그리고 실패가 **같은 상태로 몰리면** 정렬
    탓이 아니라 환경이므로(형제 `probe_params` 가 429 하나로 9개를 오판한 그
    사고) 같은 후처리를 여기에도 뒀다(#38 형제에만 넣은 판정).
    (b) **키 규칙만 베끼면 모집단이 갈린다** — `theme_ids` 가 `parse_theme_json`
    과 같은 키를 쓰면서 그 함수가 **버리는 행**(이름·등락률 없음)을 셌다(실측
    같은 응답에서 44종 vs 3종). 커버리지가 부풀려지면 배선 결정이 화면이 못
    그리는 수 위에 선다 — 베끼지 말고 **그 함수를 태운다**(#35·#45·#38. 나는
    같은 줄에 "`theme_ids` 공용" 이라고 적어 놓고 복제하고 있었다, #55·#286).
    (c) **완성된 사유 문자열을 픽스처로 주면** `get_json → http_reason →
    error_brief → _sanitize(…,300)` 파이프라인을 한 번도 안 탄다(#155·#20) —
    실제 바이트로 돌리자 원천이 정렬 키를 **7개만 늘려도** 닫는 `]` 가 잘려
    목록이 통째로 사라지는 것이 드러났다(14종 읽힘 / 21종 0종). 그때 '거절되지
    않음' 이라 적으면 원천을 고치러 간다 — **우리가 잘랐다**는 갈래를 따로
    말한다(#82·#156·#350 자르는 자리가 다음 결정을 가리지 않는가).
    ⚠️ 그리고 새 가드 넷이 **발화 경로가 없었다**(리뷰 뮤테이션 실측): 미끼
    되읊기 필터(기본 미끼가 한 토큰이라 '항목 2개 미만' 가드가 늘 먼저 걸렀다)
    · '괄호 목록 중 가장 긴 것'(살아남는 목록이 늘 하나뿐) · `if not measured`
    (허용값 단계에서 조기 반환해 **한 번도 실행 안 됨**) · 상한 물러나기.
    가드를 넣었으면 **그게 실제로 발화하는 상태를 픽스처로 만들어** 태울 것
    (#91·#291 발화할 수 없는 가드는 없는 것이다).
    ⚠️ 물러나기는 **블라인드 이분이 아니라** 이 레포가 이미 쓰는 크기
    (`_THEME_PAGE_SIZES`)로 내려간다 — 1000→500→250 은 상한 200 밖이라 예산을
    다 쓰고도 못 닿는다(§작업 원칙 선행 사례 먼저). 그리고 상한은 **줄일 때만**
    상한이다(`if cap:` 만 보면 같은 크기를 계속 되묻는다).

### 실수 #354

354. **측정이 배선을 정했다 — 그리고 한 플래그에 두 사실을 담은 것이 전체
    실행에서만 터졌다**(2026-09-12 테마 정렬 합집합, #353 의 결말): `--probe-sorts`
    VM 실측이 "정렬을 섞으면 천장 너머가 보인다"를 확정했다(기준선 200 →
    합집합 **266**, `fallCnt` +56 · `leadingItem` +9 · `name` +1 · 나머지 11종 +0).
    그래서 수집이 정렬을 바꿔 한 번씩 더 묻고 합집합을 쓴다 — 그 전엔 화면이
    266개 중 200개를 '전체 테마'라고 적고(#45 모집단) `partial=True` 라 캐시도
    못 해 클릭마다 재수집했다. **재고 나서 배선한 것**이 이 라운드의 전부다
    (#12·#79·#151 값을 지어내 배선하면 죽은 경로를 배포한다).
    ⚠️⚠️ **`partial` 과 `lost` 는 다른 사실이다.** 훑기가 천장을 넘게 만들려면
    '쪽 무시'를 부분에서 빼야 했는데, 그 플래그는 **더 큰 크기가 같은 수를 줄 때
    사다리가 일찍 끝나는 경로에서 유일한 부분 증거**이기도 했다 — 플립하자
    100/130 이 완전본으로 구워졌고, 그건 **전체 실행에서만** 빨간불이었다
    (`-k` 필터로 돌린 형제 테스트들은 전부 green, #128·#311). 다섯째 값(`lost`
    = 정렬 훑기로도 못 메우는 손실: 쪽 요청 실패·쪽 상한)을 따로 두고, 훑기는
    `lost` 를 절대 덮지 못한다(#351b 뒷단의 성공이 앞단의 부분 증거를 지운 그
    사고). 한 플래그가 두 뜻을 겸하면 어느 쪽을 고쳐도 다른 쪽이 깨진다(#34).
    ⚠️ 완전본은 **훑기가 실제로 천장을 넘었을 때만** 말한다 — 훑기가 한 종목도
    못 늘렸다면 '총 개수가 그만큼'과 '원천이 정렬을 무시해 매번 같은 목록을
    자른다'가 구분되지 않는다(#165 잰 것만 · #341).
    ⚠️ 새 가드 **넷이 발화 경로 없이** 뮤테이션을 통과했다(#91·#291): 실측
    경로가 분기 A 로 끝나 **마지막 반환점의 배선**이 한 번도 안 걸렸고, `lost`
    는 다른 조건이 늘 먼저 참이라 두 갈래 다 안 걸렸다. 그리고 내가 `partial =
    partial or lost` 와 반환식의 `partial or lost` 를 **둘 다** 써 둬서 뮤테이션이
    **no-op 을 쳤다** — 통과하면 그 자리를 실제로 쳤는지도 볼 것(#267).
    ⚠️ 사유는 경고가 아니다 — `via` 가 페이지 **부제**에 그대로 실리므로 완전본
    수집에 사다리 경위("한도 1000 거절")를 붙이면 정상이 매번 경고로 읽힌다
    (#25·#260). 합산 사실만 화면에, 경위는 로그로(#43 버리지는 않는다).
    ⚠️ 정렬 목록은 열거형이라 원천이 이름을 바꾸면 눈이 먼다(#24) — 거절당한
    정렬은 **이름을 사유에 적어** 드리프트를 보이게 하고, 연속 실패·연속 0종이면
    멈춰 순손실을 막는다(#61·#346 느림의 원인은 양이 아니라 실패 재시도였다).
    ⚠️⚠️ **독립 리뷰가 배포 전 High 2 · Medium 3 · Low 6 을 잡았고 첫째가 이
    변경을 통째로 무효화하고 있었다**: (a) 쪽 요청 실패를 사유와 무관하게 손실로
    세어, 이 가족이 `page` 에 **400 을 주는 실측 거동**(바로 위 주석이 기록하고
    형제 픽스처가 재현한다)에서 266개를 다 모으고도 영원히 부분이라 캐시가 안
    생겼다 — 요청 모양 거절(4xx)은 천장이고 429·5xx·타임아웃이 손실이다(#82).
    **내 픽스처가 `page` 를 무시만 하고 400 을 안 줘서 그 세계를 한 번도 안
    태웠다**(#155 픽스처는 원천이 실제로 보내는 모양대로). (b) '아직도 자라는
    중' 가드가 무가드 (c) 배지를 `partial` 로 좁히자 **일부러 `partial=False` 로
    두고 사유만 남기는** 갈래(하한 미만·읽다 버린 행)가 ✅ 로 바뀌어 "못 읽어
    버렸습니다" 옆에 ✅ 가 놓였다 — 네 번째 값 `warn` 으로 갈랐다(#34·#43)
    (d) 훑기가 형제의 `wrong_resource` 가드·dict 언랩을 건너뛰어 업종 행이 테마
    목록에 섞이고 정상 응답이 '정렬 실패'로 찍혔다(#38 새 경로엔 형제의 가드를
    그대로 옮길 것) (e) 전경 경로인데 예산이 없었다(#116).
    ⚠️ 뮤테이션 둘이 **문법을 깨 무관 테스트를 빨갛게** 만들어 '잡혔다'처럼
    보였다 — 통과·실패 어느 쪽이든 그 자리를 실제로 쳤는지 볼 것(#267·#47).
    ⚠️ 예산 회귀를 `sleep` 으로 쓰자 **단독 green · 전체 실행 red** 였다(#128·
    #130) — **시계를 주입**해 결정적으로 만든다.
    ⚠️ **배포 뒤 사용자가 "클릭하면 들어가는게 여전히 느려"** — 화면 체크포인트
    (266개 · ✅)는 통과했는데 부제가 스스로 잰 값이 `21.7s` 였다. 신선도가
    아니라 **전경에서 수집을 기다리게 한 것**이 원인이다: SWR 창이 10분이라
    마지막 수집 후 10분이 지난 클릭은 저장분이 있는데도 동기 수집을 기다렸다.
    창을 KR 한 세션(6시간)으로 넓혀 **저장분을 즉시 주고 갱신은 뒤에서** 한다
    (화면은 '얼마나 낡았는지'를 이미 말한다, #116·#163). 캐시를 만들어 놓고
    **그 캐시가 사용자의 대기를 실제로 없애는지**는 따로 물을 것 — TTL·SWR·
    방문 간격이 어긋나면 캐시는 있어도 매 클릭이 전경이다.
    ⚠️ 그리고 이 라운드에 stop hook 이 "미커밋 변경을 커밋하라"고 두 번 요구
    했는데, 그때 워킹트리는 **리뷰·뮤테이션이 파일을 바꿔 둔 상태**였다. 트리
    md5 를 백업과 대조해 한 번은 막았고 한 번은 같은 내용임을 확인하고 커밋했다
    — #328 은 규율이 아니라 **커밋 직전 md5 대조**로 지킬 것.

### 실수 #355

355. **"둘 다 대비 확보"라고 적어만 두고 아무도 재지 않았다 — 라이트 모드가 1년 넘게
    AA 미달이었다**(2026-09-12 google-labs-code/design.md 검토에서 파생): `DESIGN.md`
    §4 가 "다크/라이트 둘 다 대비 확보(양쪽 토큰 정의 필수)"라고 **주장**하는데 그걸
    재는 코드가 없었다(#55 설명이 코드와 어긋나면 버그 · #25 '있다'를 묻는 검사에는
    반대 증거를 같이). 실측: 라이트 `--muted` 3.06:1 · `--pos` 3.54 · `--accent` 4.42 ·
    trade `--tone-export` **2.04** — `.si-note`(11px)·표(13~14px)로 실리는 기준시각·
    사유·등락 숫자가 전부 AA(4.5) 미달이었다. #43·#123·#129·#131·#189·#228 이 여섯 번
    싸워 "보이는 줄로 내라"고 올린 바로 그 정보다. 값이 다 '있어서' 어떤 감사도
    안 걸렸다(#96). 다크는 정상이라 **한쪽 테마만 틀린 것**도 눈에 안 띄었다.
    처방: 판정을 순수 모듈(`bot/css_contrast.py`)로 두고 회귀가 `bot/`·`trade/`
    **디렉터리 전수**로 잰다(#24·#176) — 켜자마자 22개 모듈 368쌍 중 **77쌍**
    (19개 모듈)을 잡았고(#87a),
    문서의 주장은 "회귀가 잰다"로 바꿨다. 토큰 값 교체 51건은 색조·채도를 유지한
    **최소 명도 이동**이다(디자인을 바꾸는 게 아니라 읽히게 만드는 것).
    ⚠️ **텍스트·표면 토큰을 이름으로 열거하면 반드시 샌다**(#24) — 손으로 적은 6개
    목록은 `--fg-soft`·`--pending`·`--item`·`--text-sub`·`--tone-*` 를 통째로 놓쳤고,
    `:root` 만 보면 `body.dark{}`(trade/dashboard)가, `--bg`/`--card` 만 표면으로
    보면 `--surface` 가 빠진다. 텍스트는 `color:var(--X)` **용법**에서, 표면은
    `body`/`.card` **선택자**에서 파생시킬 것. ⚠️ 단 그 선택자 파생은 오늘 레포에서
    **한 토큰도 기여하지 않는다**(이름 규약 셋이 전부 덮는다) — 즉 그 루프를 통째로
    지워도 회귀가 전부 green 이었고, 그 상태로 "선택자에서 파생한다"고 적으면 문서가
    자기 자신에 대해 거짓을 말하는 것이다(#286·#291 발화 경로 없는 가드는 가드가
    아니다). 합성 픽스처로 이름 밖 표면(`--page`)을 태워 경로를 살렸다.
    ⚠️⚠️ 그리고 **내 가드가 세 번 눈멀었고 전부 픽스처·뮤테이션이 잡았다**:
    (a) `"--text".endswith("-text")` 라 본문 토큰이 칩 전경으로 분류돼 검사 쌍이
        368→280 으로 줄었다 — 가장 중요한 토큰이 가장 먼저 눈먼다(#47 계수 패턴
        자체가 틀릴 수 있다). base 가 **진짜 토큰 이름인지** 요구해야 한다.
    (b) 선언 파서가 `([^;]+);` 라 **마지막 선언에 `;` 가 없으면** 그 줄을 버려
        팔레트가 '선언 2개'로 보이고 블록째 무검사가 됐다(#155 픽스처는 원천이
        실제로 내는 모양대로 — 합성 픽스처가 그걸 재현해 잡았다).
    (c) 칩 전경을 `-fg`+`-bg` 이름 규약으로만 보다 `--badge-text`↔`--badge` 를
        놓쳐 배지 글자색을 페이지 배경과 대조해 **1.00:1 오탐** 4건을 냈다(#50
        내 가정을 원천의 보장으로 착각). 접미 이름이 아니라 **짝 배경의 존재**로.
    ⚠️ 문턱을 `cc.failures(rows)` 기본값으로 재면 `AA_MIN` 을 1.0 으로 내리는
    뮤테이션이 통과한다 — **리터럴로** 못박을 것(#66 자기 상수로 자기를 검증하는
    tautology). 그리고 첫 M1 뮤테이션(색 되돌리기)이 '통과'로 보였는데 sed 가
    공백 때문에 **아무것도 안 친 것**이었다(#267 통과하면 그 자리를 실제로
    쳤는지부터 볼 것).
    ⚠️ 같이 넣은 둘째 가드 = **문서↔코드 드리프트**(`DESIGN.md` 색상표 ↔
    `bot/dashboard.py` 실값). 오늘 불일치는 0건이었지만 **양쪽이 갈라지는 걸 막는
    것이 아무것도 없었고**, 이번 커밋이 값을 11종 바꾸므로 그 순간 문서가 거짓이
    된다. 판정은 본 테스트와 fires 테스트가 **같은 함수**를 쓴다(#286 인라인
    재구현은 tautology).
    ⚠️ 이 검사가 **못 보는 축**(#274): 인라인 리터럴 색 · 비텍스트 대비(1.4.11 —
    `--border` 는 `--card` 대비 1.22:1 이지만 장식 구분선이라 **재지 않은 것을
    단정하지 않는다**, #165) · 칩 전경×자기 칩 배경 · 큰 글씨 예외(이 레포 본문은
    11~14px 라 전부 small text). 그리고 `--neu` 는 6곳에 선언돼 있는데
    `var(--neu)` 참조가 **0건**이었다 — 문서에 그렇게 적었다(#53 죽은 이름).
    ⚠️⚠️ **그리고 이 fix 자체가 다른 축을 악화시켰다**(독립 리뷰가 배포 전에 잡았다).
    활성 칩은 `background:var(--accent)` + **리터럴 흰 글씨**인데, 접근성을 위해 다크
    `--accent` 를 밝히자 그 흰 글씨가 **3.65 → 3.00** 으로 나빠졌다 — 접근성 커밋이
    접근성을 깎은 것이다. 한 토큰이 '어두운 배경 위 글자'(밝아야 함)와 '그 위에
    놓이는 글자'(어두워야 함)를 겸할 수 없다(#34 한 라벨이 두 계정을 대표하면 한쪽은
    반드시 거짓말) → `--accent-on` 전경 토큰을 두고(잉크는 테마를 짐작하지 않고
    **측정이 정한다**) 리터럴 `#fff` 19곳을 배선했다. 다크 2.53~3.65 → **5.26~7.41**.
    일반화: **대비를 고칠 땐 그 토큰이 배경으로도 쓰이는지 먼저 물을 것** — 한쪽을
    올리면 다른 쪽이 내려간다. 그리고 그 축을 가드로 못박아야 다음에 또 안 난다
    (`on_pairs` — 이름 열거가 아니라 선언된 `--X-on` 전수).
    ⚠️ 같은 리뷰가 셋 더: 드리프트 판정이 팔레트 블록 셋을 `.update()` 로 **합쳐**
    마지막 블록만 검사하고 있었고(#45 — Screener 팔레트가 문서와 갈라져도 통과),
    쌍 하한 250 이 **이 가드가 그물이라고 광고한 바로 그 붕괴**(368→280)를
    통과시켰으며(#25·#260 늘 통과하는 문턱은 안 재는 것과 같다), `_SELECTOR_OK` 가
    버린 팔레트 블록은 **어떤 가드도 못 본다**(0건인 지금 못박았다, #54).
    ⚠️ 리터럴이 나르는 글자는 **가드를 두지 않았다** — 문맥(어느 배경·어느 테마)을
    모르는 기계 검사는 오탐투성이다(실측 238건 중 217건이 '미달'로 나오는데 `#fff`
    은 칩 위 글씨이고 다크 리터럴은 다크 배경 위다, #47). 범위를 **숫자로** 밝히고
    (`DESIGN.md` §4) 등락 숫자(`--up`/`--down` 14개 모듈)와 `--fg-soft` 미정의
    폴백만 토큰으로 옮겼다 — 후자는 그 페이지 팔레트에 **없는 토큰**을 참조해 늘
    리터럴(2.62:1)로 떨어지고 있었다(#53 죽은 이름 · #273).

### 실수 #356

356. **판정 줄이 혼자서 행동 가능하지 않으면 결산은 같은 줄 셋이 된다 — 그리고
    이미 아는 사실과 어긋나는 사유를 적었다**(2026-09-13 일일 감사 `❌ 3건`):
    셋이 **글자까지 똑같았다**(`화면 2026-09-10 이 최선(2026-09-11)보다 뒤처졌고
    보강이 걸리지 않았다(no_overlap)`). 실제로는 DGS2·DGS10·DGS30 인데 판정 줄에
    **시리즈가 없어** 어느 만기가 문제인지 알 수 없고(#114·#292), `audit_sweep`
    은 ❌ 줄만 결산에 올리므로 **바로 윗줄이 들고 있던 갈래 근거**(조회 달 ·
    재무부 표에 실제로 있는 날)가 통째로 버려진다(#292·#320 요약이 사유를 버린다).
    그래서 원인 규명이 추측으로 시작될 수밖에 없었다.
    ⚠️ 그리고 감사가 `src` 를 **읽어 놓고 판정에 안 썼다** — `src == "UST"` 면
    보강은 이미 걸린 것이고 실패한 건 **재검증**이다. 그 상태에서 "보강이 걸리지
    않았다"고 적으면 운영자를 배선 확인으로 보낸다(#55 설명이 코드와 어긋나면
    버그 · #165 재지 않은 것을 단정하지 말 것 · #82 처방이 다르면 이름을 달리).
    일반화: **sweep·결산이 한 줄만 올리는 구조면 그 한 줄이 자족해야 한다** —
    "어느 대상인가 · 어느 갈래인가 · 근거 수치는 무엇인가" 셋이 그 줄에 있어야
    다음 수가 정해진다. 바로 위에 찍었다고 실린 것이 아니다(#45 두 모집단).
    ⚠️ 근본 원인(`no_overlap` 이 달 중순에 왜 나는가)은 **아직 재지 못했다** —
    샌드박스에서 treasury.gov 가 `ProxyError` 로 막혀 재현 불가다. 단정하지 않고
    (#12) 판정 줄이 다음 실행에서 스스로 답하게 만들었다(#82 다음 출력이 곧 측정).

### 실수 #359

359. **배포 drift 배너를 한 장에만 달아 형제 페이지는 침묵했다 — 사용자가
    같은 걸 두 번 물었다**(2026-09-13 테마 부제): 사용자가 `(fallCnt+56,
    leadingItem+9, …)` 를 빼 달라고 했고 고쳐 배포했는데(09-12 14:14 base),
    **25시간 뒤 같은 화면에 그대로** 있었다. 코드를 훑으니 그 문구를 만드는
    경로가 **한 곳도 없다**(`used` 를 join 하는 자리는 로그뿐) — 즉 화면을
    그린 건 옛 프로세스이고, `stock-bot-dashboard` 는 09-12 ★ 사고 때
    "재시작 권한이 없으면 봇만 갱신된다"고 내가 적어 둔 바로 그 유닛이다.
    그런데 그때 만든 `/api/build` 배너를 **메인 대시보드 한 장에만** 달아,
    테마 페이지는 "내가 옛 코드로 그려졌다"를 말할 방법이 없었다(#11
    '배포완료 ≠ 화면에 보임' · #43 침묵이 최악 · #38 복제·누락 둘 다 한쪽만
    고쳐진다). 배너를 `code_freshness.BANNER_JS` 단일 출처로 빼고
    `naver_pages._shell`(테마·신고저·급등락·NXT 2종)에 배선했다.
    ⚠️ **일반화: 진단 배너를 만들면 "이게 어느 화면에 뜨나"를 그 자리에서
    답할 것** — 한 장에만 있는 배너는 그 한 장의 증상만 설명한다. 사용자가
    같은 걸 두 번 물으면 다음 패치가 아니라 **가시성의 사각**을 볼 것(#12).
    ⚠️ 그리고 `fetch` 는 **상대경로**여야 한다(`api/build`) — 토큰 경로
    (`/t/<token>/theme`) 아래에서 절대경로로 적으면 토큰이 떨어져 404 다.
    ⚠️ 값 계약은 **값으로** 재라: 렌더 테스트는 `via` 를 미리 만들어 주는
    스텁이라 수집기를 안 태우고(#20), AST 테스트는 리팩터에 깨진다(#19) —
    기여 상세를 부제에 되살리는 뮤테이션을 실제로 잡은 것은 `_theme_sort_sweep`
    을 원천 스텁으로 태우는 테스트 하나뿐이었다(실측).
    ⚠️ **아직 재지 못한 것**: VM 프로세스가 실제로 옛 코드인지는 샌드박스에서
    확인할 수 없다 — 코드에 그 문구를 만드는 경로가 없다는 **연역**이다.
    `/api/build` 가 그걸 재고, 배너가 이제 그 페이지에서 말한다(#12·#165).

### 실수 #361

361. **'도달한다' 는 '맞는 것이다' 가 아니고, '못 받았다' 는 '원천에 없다' 가
    아니다**(2026-09-13 VM 실측 3건 — 사용자가 같은 명령을 두 번 돌려 갈렸다):
    (a) ⚠️ **이 항목은 다음 날 반증됐다 — 결론은 #362 를 볼 것**(채널 제목과
        필명이 다를 뿐 맞는 블로그였고, 대신 `hempt` 가 존재하지 않는다).
        남는 교훈은 "도달성 ≠ 정체성" 과 "안 잰 후보는 등록하지 않는다" 이고,
        **정체성 판정을 표시명으로 하면 안 된다**는 것이 #362 가 더한 것이다.
        **`hempty` 는 실재하지만 다른 사람의 블로그였다.** `--check hempty` 가
        RSS 50건을 정상 반환했는데 채널 제목이 **"테니스 슈즈"**(일상·운동기록)
        로, 사용자가 말한 "카가" 가 아니었다. 나는 원문 `[.../hempt](.../hempty)`
        에서 **href 가 완전한 쪽**이라고 보고 `hempty` 를 골랐는데 반대였다.
        그대로 뒀으면 무관한 개인 일상글이 NOAH 채널로 push 됐다 — 진단이
        `✅ RSS 응답`·`항목 50개` 까지만 보고 **내용이 맞는지는 안 봤다**
        (#25 능력은 이름이 아니라 실측 — 도달성은 정체성이 아니다). 남은 후보
        `hempt` 는 **안 쟀으므로 등록하지 않는다**(틀린 등록보다 빈 자리, #29·#32).
        ⚠️ 일반화: 식별자를 원문에서 고를 때 **두 후보가 다 실재할 수 있다** —
        도달 여부로는 못 가르고 **내용(채널 제목)으로** 갈라야 한다.
    (b) **그 달을 못 받은 것을 '원천 표에 없다' 로 찍고 있었다.** 1회차는
        `no_newer`(표 2026-09-01~09-11), 2회차는 `fetch 202609 failed(timeout)`
        → `curve_for` 가 직전 달로 폴백 → 8월 표만 남아 **`no_overlap`**.
        처방이 정반대다(재시도 vs 원천 결측·창 확대, #82·#143 대조군 없이
        '없음' 과 '못 받음' 을 가르지 말 것). **2026-09-13 아침 감사의
        `❌ 3건(no_overlap)` 이 바로 이것이었다** — #356 이 판정 줄에 심은
        '조회 달 · 표에 있는 날' 이 그 증거였고, 그게 없었으면 또 추측했다.
        `month_failed` 갈래를 갈랐다.
    (c) **대조가 실패한 실행에 `✅ 전부 최선까지 왔다` 를 찍고 있었다.** 화면
        값이 이미 최선이면 ✅ 가 나가는데, 그러면 "재무부를 못 받았다" 가 ✅ 에
        덮인다(#41 여유·우연으로 사실을 덮지 말 것). 오늘은 무해해도 내일은
        보강이 안 된다 — `⚠️ 대조 실패 N건` 을 따로 찍고 최종 ✅ 문장은 뺀다
        (rc 는 0 유지 — 사용자에겐 문제가 없다). ⚠️ **형제 표면도 같은 자리에
        같은 구멍이 있었다** — `macro_staleness_audit` 의 ✅ 분기도 대조 실패를
        덮고 있어 같은 커밋에서 같이 고쳤다(#38 한 화면에서 고쳤으면 형제를
        즉시 grep — 이 세션에서만 세 번째다).
    ⚠️ 셋 다 **사용자가 명령을 두 번 돌려서** 드러났다. 한 번만 봤으면 (b)(c)는
    영영 안 보였다 — 간헐적 실패는 **연속 실행으로 재현**할 것(#118).
    ⚠️⚠️ 그리고 **독립 리뷰가 배포 전 다섯을 더 잡았는데 넷이 "고치려던 그
    증상을 내 fix 가 그대로 남긴" 형태**였다: (a) 통지를 `✅ 최선` 분기 **밖**
    에 둬, 화면이 **뒤처진** 줄 바로 아래 "우연히 최선이었을 뿐"이 붙어 두 줄이
    서로 모순했고 `best` 를 못 구한 실행(= `_expected_session` 실패)에도 붙어
    **재지 않은 주장**이 됐다(#165) — 통지는 그 주장이 참일 수 있는 자리에만
    둔다 (b) 갈래를 `("no_curve","month_failed")` 로 **열거**해 `mismatch`·
    `no_overlap` 이 조용했다(#24) — 대조가 **성립하는** 쪽(ok·no_newer)이 닫힌
    집합이므로 **여집합**(`probe_failed`)으로 판정하고 두 표면이 그 단일 술어를
    쓴다(#35·#38. 각자 열거하면 오늘 고친 그 갈라짐이 그대로 재발한다)
    (c) `last_fail` 은 **모듈 전역**이라 이번 호출이 조회조차 안 한 달의 옛
    실패를 끌어와 `no_overlap` 을 `month_failed` 로 찍을 수 있었다 — 처방이
    정반대다(#82). `months`(= 이번에 시도한 달)에 있을 때만 믿는다
    (d) **`hempty` 를 잡아냈어야 할 탐지기 자체는 한 글자도 안 고쳤다** —
    `check()` 가 채널 제목을 **찍기만 하고** 등록 표시명과 대조하지 않아
    도달하지만 다른 블로그여도 rc=0 이었다. 위 (a)의 교훈을 항목 자체에
    적용하지 않은 것이다: **"이번에 겪은 실패를 다음에 기계가 잡는가"를
    항목마다 물을 것**(#119 규율로 기억할 일을 구조로).
    ⚠️ 그리고 (e) 는 **재서 안 고쳤다**: 이 ⚠️ 는 `audit_sweep` 의 warn 으로만
    세어지고 `report_text` 는 ❌ 가 없으면 빈 문자열이라 대조 실패만 있는 날의
    일일 결산이 조용하다(#303 한 층 위). ❌ 로 올리지 않은 이유 — 재무부 보강은
    FRED 보다 하루 앞선 값을 당기는 **보조** 경로라 실패해도 화면은 FRED 의
    최선까지 와 있고, 며칠 이어지면 같은 감사의 **신선도 축**(`stale_bucket`)이
    ❌ 로 잡는다. 여기서 ❌ 를 내면 일시적 타임아웃 한 번이 매일 못 고칠 ❌ 가
    되어 진짜 ❌ 를 가린다(#260·#25). **못 보는 축은 고치는 대신 적었다**(#274).

### 실수 #362

362. **판정 기준을 '사람이 부르는 이름' 으로 잡아 정상 항목을 지웠다 — 그리고
    그 오판을 실수 기록에 사실로 적었다**(2026-09-13, 사용자가 화면 캡처로 반증):
    #361a 에서 `--check hempty` 의 채널 제목 "테니스 슈즈" 가 사용자가 말한
    "카가" 와 달라 **'다른 사람의 블로그'** 로 단정하고 레지스트리에서 뺐다.
    실제로는 **"테니스 슈즈" 가 블로그 제목이고 "카가" 는 필명**이다(프로필
    `🧡 카가 / hempty` · 주식 관련 글). 그리고 "아직 안 쟀다" 며 남겨 둔 후보
    `hempt` 는 VM 실측에서 RSS 200 이지만 `<item>` 이 없다 = **존재하지 않는다**.
    즉 처음 고른 href 가 맞았고, 내가 고친 것이 아니라 **망가뜨린 것**이다.
    ⚠️ 두 축을 한 축으로 본 것이 원인이다 — **표시명(사람이 붙임)과 채널
    제목(원천이 실음)은 다른 축**이라 그 불일치로는 정체성을 판정할 수 없다
    (#165 재지 않은 것을 단정하지 말 것 · #34 한 라벨이 두 뜻을 대표하면
    한쪽은 반드시 거짓말). 같은 라운드에 내가 넣은 가드가 **정상 블로그를
    ❌ 로 찍는** 상태로 배포돼 있었다 — 증상이 아니라 원인으로 거를 것(#146).
    대응: 대조 기준을 **우리가 실측해 박아 둔 `channel`**(선택 키)로 바꾼다 —
    있으면 다를 때 ❌(blogId 드리프트·원천 제목 변경), 없으면 ✅ 도 ❌ 도 아닌
    **판정 불가**로 "`channel=` 을 박아 두라"고 말한다(#54·#43). 그래야 1차
    실수(도달만 보고 rc=0)도 안 재발하고 2차 실수(정상을 ❌)도 안 난다.
    ⚠️ **그리고 실수 기록에 '실측으로 확정' 이라 적을 땐 무엇을 쟀는지 그
    문장 안에서 셀 것** — 나는 채널 제목 하나를 재고 '다른 사람의 블로그' 라는
    **정체성**을 단정했다. 잰 것은 '제목이 다르다' 까지다(#286 지시서가 자기
    자신에 대해 사실 아닌 것을 말한다 · #12).
    ⚠️ 사용자 결정을 되돌릴 땐 **묻는 쪽이 싸다**(#222·#339) — 사용자가 준
    3건 중 하나를 실측 한 줄로 지웠고, 되살리는 데 한 라운드가 더 들었다.
    ⚠️ 같은 키 집합을 **형제 테스트 둘이 각자 열거**해 선택 키 하나에 무관한
    빨간불이 났다(#38·#24). 목록은 여전히 테스트에 리터럴로 두되(제품 상수에서
    파생하면 동어반복, #66) 뜻으로 보는 백스톱을 같이 뒀다.
    ✅ 같은 실행에서 확인된 것: #361c 의 재무부 fix 는 정상 경로에서 종전대로
    `no_newer` ✅ 3건 · `판정: ✅ 대조 3건 전부…` 를 찍었다(무해 확인). 다만
    **실패 경로는 이 실행이 안 태웠다** — 그건 다음 타임아웃 때 재는 것이다(#79).

### 실수 #363

363. **필터 축이 하나뿐이면 "카테고리로는 못 가르는 요구" 를 못 받는다 — 그리고
    축을 늘리면 기존 계수의 라벨이 조용히 거짓이 된다**(2026-09-13 블로그 제목 필터):
    사용자가 "카가는 결산글만 · 간동은 월별결산만" 을 요청했는데, 카가의 결산 글은
    카테고리가 **'일상'** 이라 기존 `categories` 축으로는 한 건도 못 가른다. 제목 축
    (`title_any`/`title_none`)을 **선택 키**로 더하고 카테고리 축과 **AND** 로 건다.
    ⚠️ 축을 더하자 `skipped_cat = len(new_items) - len(allowed)` 가 **제목 제외분까지
    세어** 로그가 '카테고리외 N' 이라는 틀린 라벨을 달게 됐다 — 소계는 각자 세고
    총계는 그 합이어야 한다(#45·#292 틀린 라벨은 라벨이 없는 것보다 나쁘다).
    **기존 파생식이 새 축을 흡수하지 않는지** 축을 더하는 그 자리에서 물을 것.
    ⚠️ 제외어 목록은 **잠정**이었고 — **실측이 하루 만에 그 판별어를 반증했다**.
    `--check ggbbvv` 가 50건 중 **32건 통과**를 찍었고 거기에 `운동 & 독서 결산
    (2/48)` 처럼 주식과 무관한 결산이 섞여 있었다. 주간 결산은 제외어가 잡았지만
    그 축으로는 **다른 종류의 결산**을 못 잡는다 — 필수어를 `결산` → **`투자
    결산`** 으로 좁히자 같은 10건에 10/10 정확해졌다(카테고리 축으로도 못
    가른다: 월별 결산이 사는 `2026년 투자` 엔 결산 아닌 글도 함께 있다).
    교훈: **제외 목록을 늘리는 것보다 필수어를 좁히는 쪽이 먼저다** — 제외는
    내가 상상한 종류만 막고, 필수어는 원하는 것 하나만 남긴다(#57 문턱을 건드릴
    땐 다른 축의 증거를 같이 요구하라의 어휘판 · #24 열거는 다음 항목을 못 잡는다).
    그리고 이 반증은 **`--check` 가 제목마다 판정을 찍게 해 둔 덕에** 한 라운드에
    드러났다 — 안 잰 것을 단정하는 대신 재는 장치를 같이 심은 것이 실제로
    일했다(#12·#82·#165). 같은 실행이 `channel` 기준(`개미의 투자 일상`)도 같이
    확보해 ❓ 판정 불가가 ✅ 로 닫혔다.
    ⚠️ 순수 함수(`title_gate`)만 재면 **배선을 떼는 변형을 못 잡는다**(#20) — 실제로
    `/blog` 꼬리표의 제목 축을 지우는 뮤테이션이 순수 테스트를 전부 통과했다. 수집기는
    통째로 태우고, `telegram` 미설치라 값으로 못 재는 렌더는 **AST 로 호출을** 본다
    (그게 이 검사가 못 보는 축이라고 적었다, #274·#176).
    ⚠️ **뮤테이션 앵커가 두 곳에 맞으면 아무것도 안 바뀐 채 '통과' 로 보인다** —
    `none_ = tuple(...)` 가 `title_gate` 와 `title_label` 둘에 있어 치환이 0건이었는데
    테스트는 green 이었다(#267 통과하면 그 자리를 실제로 쳤는지부터 볼 것). 치환
    건수를 세고 1이 아니면 멈출 것.
    ⚠️ 그리고 또 **소스 문자열 단언**이 깨졌다 — `"from bot.blog_watch import _BLOGS"
    in src` 가 import 를 여러 줄 괄호형으로 바꾸자 멀쩡한 코드를 틀렸다고 했다(#19).
    계약은 "레지스트리에서 자동 생성한다" 이지 표기가 아니다 → AST 로 다시 썼다.
    ⚠️ 사용자가 뺀 블로그(`bvmzzin1023`)를 못박는 자리는 **한 곳**이어야 한다 —
    두 테스트가 같은 사실을 단언하고 있어 한쪽만 고치면 빨간불이 남는다(#38).
    ⚠️⚠️ **독립 리뷰가 배포 전 7건을 잡았고 그중 하나는 `make test` 가 빨간불**
    이었다 — 내가 마지막 전체 실행 **뒤에** `--check` 블록을 더하고 다시 안 돌린
    것이다(§Pre-commit 6 은 커밋 전 의무인데 '조금 더 고치고' 사이에 빠졌다).
    **파일을 더 만졌으면 전체를 다시 돌린다** — 선택 실행은 그 선택 밖을 못 본다.
    나머지 여섯이 전부 이 파일에 이미 적힌 계열이었다:
    (a) **못 고칠 ❌ 를 새로 만들었다** — "이 RSS 창에서 필터 통과 0건" 을 rc=1 로
        냈는데, 간동의 월 1회 결산은 50건 창에서 **정상적으로** 밀려난다. 갈래가
        둘이고 처방이 정반대인데 한 기호로 뭉갠 것이다(#82·#260·#25). 사실만 적고
        판정은 사람에게 남긴다.
    (b) 그 0건 판정 때문에 **내 정체성 테스트의 픽스처가 엉뚱한 축을 재고 있었다**
        — 제목이 `"글"` 이라 `hempty`(결산만)에서 0건이 되어, 정체성이 아니라 제목
        축이 rc 를 정했다(#91b 재는 대상이 맞나).
    (c) ❓ 판정 불가 갈래의 대상을 **미등록 id** 로 잡아 `reg` 가 None → 그 분기가
        아예 안 돌았다 = **발화 경로 없는 가드**(#291). 게다가 그 id 는 같은 diff 가
        레지스트리에서 뺀 것이었다.
    (d) `--check` 의 제목 진단 블록 **전체가 무가드** — 통째로 지워도 green 이었다.
    (e) 모듈 독스트링이 아직 "키가 셋뿐이라 백필 opt-in 할 자리가 없다" 고 적고
        있었다 — 선택 키를 셋 더한 diff 안에서 그 문장이 거짓이 됐다(#55·#286).
        레지스트리 헤더에도 새 키 설명이 없어 다음 사람은 제목 축이 있는 줄 모른다.
    (f) ❓ 문구가 "이 값을 `channel` 에 박아라" 로만 읽혀 **틀린 blogId 를 영구히
        축복**할 수 있었다 — #362 가 정확히 그 시나리오다. "먼저 확인하고" 를 넣었다.
    (g) `_pass` 를 세어 놓고 출력에 안 썼다 — 또 #123 계열이다.

### 실수 #364

364. **진단이 어느 코드에서 나왔는지 말하지 않아, 고친 것이 안 먹은 것처럼
    보였다**(2026-09-13 `--check ggbbvv`): 판별어를 `결산` → `투자 결산` 으로
    좁혀 배포했는데 사용자가 돌린 출력이 **옛 라벨(`제목 결산`)·옛 통과 수**
    (32/50, `운동 & 독서 결산` ✅)였다. VM auto-update 가 아직 안 돈 것인데
    출력만 봐선 나도 사용자도 그걸 못 가려, 한 라운드를 '내 fix 가 틀렸나' 로
    쓸 뻔했다(#11 배포완료 ≠ 화면에 보임 · #21 진단에 버전 배너).
    `--check` 시작 줄에 **이 파일의 소스 지문**(sha1 앞 10자)과 등록 수를
    찍는다 — 배포 시각도, 손으로 올리는 버전도 아니다(손 bump 는 이 레포에서
    여섯 번 졌다, #119).
    ⚠️ **배너를 한 갈래에만 달 뻔했다** — 무인자 표(`--check`)도 `_BLOGS` 에서
    나오므로 낡은 체크아웃이면 등록 목록부터 옛것이다. 진입점에서 한 번 찍어
    두 갈래가 같은 배너를 쓴다(#359 "배너를 만들면 어느 화면에 뜨나를 그
    자리에서 답할 것" 을 적은 **바로 그 항목의 다음 라운드**에서 또 낼
    뻔했다 · #38).
    ⚠️ 지문을 **계산만 하고 안 찍으면** 없는 것과 같다(#123·#129·#189·#228
    계열) — 회귀는 헬퍼가 아니라 **진입점**(`main`)을 태워 두 갈래 출력에
    실리는지 값으로 본다(#20·#252). 못 구하면 조용히 비우지 말고 '지문불가'
    라고 말한다(#54·#43).
    ⚠️ 같이 박은 것: 너쟁이(`chcmg2022`) 채널 제목 실측. `hempty` 때와 달리
    blogId 가 **사용자가 준 URL 그대로**라 정체성이 출처로 확정되므로 바로
    박는다 — 박는 값은 정체성 주장이 아니라 **드리프트 기준선**이다(#362).
    옛 계약("안 쟀으니 박지 않는다")은 지우지 말고 다시 썼다(#222).
    ⚠️⚠️ **독립 리뷰가 배포 전 넷을 잡았고 셋이 "내가 이번에 넣은 가드가
    스스로 눈먼" 형태였다**(#343 과 같은 모양): (a) 계수 절반을
    `str(len(_BLOGS)) in b1` 로 재서 **지문이 `15` 를 품는 날**(리뷰가 지문을
    `263d15c463` 으로 만들어 재현 — 편집마다 해시가 다시 굴려지므로 30커밋에
    한 번쯤) `· 등록 N개` 를 통째로 지워도 통과했다(#75). 값을 집을 것
    (b) `지문불가` 갈래는 **발화 경로가 없어** `sig = ""` 로 바꿔도 전 슈트
    green — 빈 지문은 낡은 체크아웃과 신선한 것이 같은 글자를 내므로 #364 가
    그대로 재발한다(#291·#54) (c) '필터 없음' 을 `title_any` 만 단언해
    `title_none` 이 열려 있었다 — 요청 없는 제외 필터가 사용자 글을 조용히
    떨어뜨린다. **키 집합 전체**로 못박을 것.
    ⚠️ (d) 넷째는 **못 보는 축**이다(#274): 지문은 이 파일 하나를 잰다.
    `--check` 가 읽는 것이 전부 여기 살아서 오늘은 완전하지만, 판정을 순수
    모듈로 빼는 순간(#176 이 상습적으로 그렇게 한다) 배너는 출력을 만든 코드를
    안 덮는 지문을 계속 찍는다 — **침묵보다 나쁜 과대 주장**이다. 회귀로 그
    전제를 못박았다. ⚠️ 그 회귀의 첫 판이 **모듈 전체**를 재서 수집기 경로의
    `bot.daily_kr_flow`·`bot.dashboard` 를 잡아 멀쩡한 코드를 틀렸다고 했다 —
    `--check` 진입점에서 **실제 도달하는** 함수만 따라가야 한다(#91b).
    ⚠️ 같이 고친 것(리뷰가 "같은 도구라 적는다"며 짚은 선재 결함): 의존성이
    없는 인터프리터에서 `--check` 가 **원시 트레이스백**으로 죽어 '도달 실패'
    와 구별되지 않았다 — 갈래를 이름으로 말한다(#82·#12·#132).

### 실수 #365

365. **매일 읽는 결산에 코드 지문이 없어 '옛 실행'과 '내 fix 가 안 먹음'이
    같은 화면이었다**(2026-09-13 아침 감사 `❌ 3건`): 사용자가 붙여 준 판정
    줄 셋이 **글자까지 같고 시리즈명이 없었다** — 그건 #356 이 **그날
    14:44 에 배포하며 고친** 바로 그 증상이다(08:13 실행 = 배포 전 코드).
    두 설명을 다 재서 갈랐다(#360): 타임라인(08:13 < 14:44)과, 배포된
    코드를 `no_overlap` 상태로 **실제로 태워** 나오는 줄이
    `❌ DGS10(원천 FRED) … — 조회 달 202609, 표에 있는 날 0일` 로 다름을
    확인했다(코드를 읽는 건 연역이다, #12).
    ⚠️ 문제는 **그 재기 전까진 나도 사용자도 못 갈랐다**는 것이다. #364 가
    `--check` 에 지문을 심은 이유가 정확히 이것인데, **매일 아침 읽는
    결산엔 없었다** — #359("배너를 만들면 어느 화면에 뜨나를 그 자리에서
    답할 것")를 적고도 그 답을 결산에 안 적용한 것이다. 결산 헤더와
    `main()` 원문 **둘 다**에 지문을 싣는다(한 표면만 달면 그 표면의
    증상만 설명한다, #38).
    ⚠️ 지문은 **이 결산을 만든 코드**를 덮어야 한다(#364d 과대 주장 금지)
    — `audit_sweep` + 이번 패스가 돌린 감사 모듈 + 그 감사가 읽는 `bot.*`
    **한 단계**(판정 문구는 `treasury_yield_client.fresher_reason` 이
    만든다). **못 보는 축**: 두 단계 이상은 안 덮는다(#274).
    ⚠️⚠️ 그리고 **그 가드가 처음엔 눈이 멀었다** — `pathlib` 를 import 안
    해 `NameError` 가 `except Exception` 에 먹히고 **이름만 해싱한 상수**가
    나왔다(감사 모듈을 고쳐도 지문 불변, 실측). 새 지문을 만들면 **소스를
    바꿔 실제로 값이 변하는지** 먼저 잴 것(#91b·#198 과 같은 처방). 못 읽은
    소스가 있으면 조용히 덜 덮은 지문을 내지 말고 `?` 로 밝힌다(#54·#43).
    ⚠️ 뮤테이션에서 또: `main()` 출력 전체에 지문이 있는지로 재면 **결산
    헤더가 대신 만족**시켜 원문 배너를 지워도 통과한다(#75) — 그 줄
    하나(`# audit_sweep …`)를 잘라서 볼 것(#55).
    ✅ 같이 확인: `month_failed` 갈래(#361b)는 base 에 배포돼 있다 — 다음
    아침 결산이 타임아웃인지 진짜 결측인지 **스스로 말한다**(#82).
    ⚠️⚠️ **독립 리뷰가 배포 전 HIGH 둘을 잡았고 둘 다 "이 기능의 존재
    이유"를 무력화하고 있었다**:
    (a) **테스트가 추적 중인 레포 소스에 써서** `bot/treasury_yield_client.py`
        mtime 을 지금으로 밀었다(내용은 복원해도 mtime 은 아니다). 그러면
        `code_freshness.newest_source_mtime` 이 **돌고 있는 모든 프로세스를
        stale 로** 판정해 #359 가 심은 '옛 코드' 배너가 뜬다 — **배포 drift
        도구를 나르는 테스트가 거짓 drift 를 만든 것**(실측 lag 100,041초).
        게다가 write 와 `finally` 사이에 죽으면 `# mutate` 가 추적 파일에
        남아 flush 로 배포된다(#328). → 반응성은 **tmp 패키지**로 잰다.
        일반화: **테스트가 레포 파일에 쓰면 내용만이 아니라 mtime 도 부작용**
        이다 — 이 레포엔 mtime 을 읽는 가드가 둘 있다(drift · 렌더캐시 무효화).
    (b) `sweep() → 지문` **배선이 무가드**라 `audit_fingerprint([])` 로 바꿔도
        4,140개가 전부 green 이었다 — 새 테스트가 전부 헬퍼를 직접 부르거나
        `sweep` 을 통째로 monkeypatch 해서다(#20). 리뷰 실측: 배선을 떼면
        #356 배포 전후 지문이 **동일**(`bdd752ad49`) = 이 기능이 막으려던 그
        하나를 못 막는다. `_run_one` 만 스텁하고 `sweep()` 을 태워 고정.
    ⚠️ 그 밖에: 지문을 `ran` 으로 해싱해 **코드가 그대로여도 월요일**(주간 3종)
    에 값이 달라졌고 수동 실행과 영원히 안 맞았다 → **등록 전부** 기준으로
    (지문은 코드만의 함수여야 한다) · 배너가 `--daily` 에서도 "10종" 이라
    거짓말했다(#55) → 돈 개수를 사실대로 · 한 단계 스캔이 25개만 덮고 **63개를
    놓쳤다**(`naver_marketindex` 등 판정 문구를 만드는 모듈들) → **전이 폐포**
    154개·1.7초 · `startswith("bot")` 은 `boto3` 도 문다 → 패키지 경계로 ·
    `setdefault(k, _src(k))` 가 인자를 먼저 평가해 1.1MB 파일을 10번 읽었다.
    ⚠️ 그리고 **지문은 디스크를 잰다** — 배포 후 재시작이 실패하면 결산은 옛
    메모리 코드로 만들어지는데 지문은 새것을 찍어 **신호가 뒤집힌다**. 그래서
    배너가 `code_freshness.drift()` 로 **프로세스 축을 따로** 말한다(#45 둘은
    다른 사실이다).
    ⚠️⚠️ 그리고 그 폐포 수정은 **내 테스트가 잡았다** — tmp 패키지로 바꾸자
    `from botfp import dep` 가 안 따라가는 게 드러났고, 실제로
    `board_audit` 하나가 `from bot import X` 로 제품 모듈 10여 개를 끌어오는데
    옛 판은 `bot/__init__.py` 만 해싱하고 있었다(#87a 새 가드는 켜자마자
    뭔가 잡는 게 정상). **레포 파일을 안 건드리게 고친 것이 커버리지 구멍까지
    드러낸 것**이다.

### 실수 #366

366. **갈래를 가르는 fix 를 FRED 에만 넣어 비-FRED 는 영영 폴백이었다**
    (2026-09-13 유동성 보드 "지연건" — 한국 M2 · Japan Call Rate):
    #318 이 "원천이 스스로 보고한 마지막 관측일" 로 ⚠️(원천 미게시) 와
    ❌(우리 수집 실패) 를 갈랐는데, `_series_meta` 가 `":" in sid` 면 무조건
    None 이라 **ECOS·AK 는 그 판정을 한 번도 안 탔다**. 그래서 한국 M2 가
    뒤처져도 한국은행이 안 낸 것인지 우리가 못 받은 것인지 **아무 도구도
    답하지 못했다** — 처방이 정반대인데(기다림 vs 캐시·수집 경로 점검, #82).
    ⚠️ 재료는 **이미 있었다** — `bok_ecos_client.check()` 가 총 건수·1쪽
    수신·월별 행수로 '절단(우리 문제)' 과 '원천 최신' 을 이미 찍고 있었다.
    CLI 안에만 있어 감사가 못 불렀을 뿐이다(#150 우리가 이미 부르는 호출이
    답을 갖고 있나). 꺼내서 `series_meta()` 로 두고 **CLI 와 감사가 같은
    술어**를 쓴다(#35·#38 — 인라인으로 두면 둘이 갈라진다).
    ⚠️ **형식이 이 fix 의 급소다** — `stale_bucket` 은 `str(source_end) ==
    str(asof)` **문자열 동등 비교**라, ECOS 원문 `202606` 을 그대로 주면
    화면 `2026-06` 과 안 맞아 **전부 '우리 수집 실패' 로 조용히 오판**한다.
    `_format_time` 단일 출처로 정규화하고 회귀가 그 형식을 못박는다(#34·#64).
    ⚠️ 절단이면 **값을 주지 않는다** — 1쪽 최댓값이 원천의 끝이라는 보장이
    없으므로 주면 거짓말이다(#54·#165). 모르면 사유를 이름으로 말한다(#82).
    ⚠️ 매핑은 카탈로그의 `src`(`ecos:m2`)에서 파생시킨다 — sid(`ECOS:BASE`)와
    클라이언트 키(`base_rate`)가 달라 손으로 열거하면 새 시리즈가 샌다(#24).
    ⚠️⚠️ 그리고 뮤테이션이 **호출부를 안 재는 것**을 또 잡았다 — 테스트가
    `_series_meta("ECOS:M2", "ecos:m2")` 를 직접 불러, 호출부에서 `src` 인자를
    빼는 변형이 통과했다(#20, 이 세션 **세 번째**). 감사 본문은 원천을 받아야
    돌아 값으로 못 태우므로 AST 로 인자 수를 못박았고, 그게 **못 보는 축**
    (인자를 넘기되 엉뚱한 값을 넘기는 변형)임을 같이 적었다(#274).
    ⚠️ 보드 배지(⚠️지연)는 **공표규약 대비 지연**만 말한다 — 갈래 판정은
    감사에 있다. 화면 배지와 감사 판정이 답하는 질문이 다르다는 것을 보고에
    먼저 밝힐 것(사용자는 배지를 보고 "우리 문제냐"를 묻는다).
    ⚠️⚠️ 그리고 시그니처에 인자를 하나 더하자 **기존 회귀 7개가 한꺼번에
    깨졌다**(`lambda sid:` 스텁) — #183 이 "스텁은 `**kw` 로 열어 둘 것" 이라고
    적어 둔 그대로다. 더 나쁜 건 내가 `-k ecos_source_end` 로 좁혀 돌려
    **그 밖을 못 봤다**는 것이다(#363 리뷰가 "파일을 더 만졌으면 전체를 다시
    돌린다 — 선택 실행은 그 선택 밖을 못 본다" 고 적은 바로 그 함정).
    옛 계약("비-FRED 면 아무것도 안 묻는다")은 지우지 말고 다시 썼다 —
    지금 계약은 "**그 원천에** 묻는다" 이고 남는 보장(FRED 가 아닌 것에
    FRED 메타를 묻지 않는다)은 그대로 잰다(#222).
    ⚠️⚠️ **독립 리뷰가 배포 전 Blocking 1 · High 2 를 잡았고, Blocking 은 이
    fix 가 막으려던 오판을 그대로 냈다**: (a) `series_meta` 가 `_format_time`
    으로 `2026-06` 을 돌려줬는데 화면 `asof` 는 `fred_boards._ecos_iso` 를 거쳐
    `2026-06-01` 이라 문자열 동등비교가 **영영 안 맞아**, 지연된 월간 ECOS 행이
    전부 ❌(우리 수집 실패)가 됐다 — 실측으로 `late` 로 뒤집히는 것을 재현했다.
    형식을 맞추는 게 아니라 **대조 상대를 만든 그 함수로 포맷**해야 한다(#35·#38)
    → `series_meta` 는 **원문 TIME**(`observation_time`)만 돌려주고 포맷은
    호출부가 한다(감사=`_ecos_iso` · CLI=`_format_time`). 내 회귀가 이걸 놓친
    이유는 `asof` 를 **합성 문자열**(`"2026-06"`)로 박아 프로덕션이 내지 않는
    모양을 축복한 것이다(#155) — 지금은 `_ecos_iso("202606")` 로 만든다.
    (b) 진단이 질의를 **베껴 써서** m2 가 `cfg.get("item","")` = 빈 ITEM 으로
    조회됐다(m2 는 `item` 키가 없고 `item_name`+`alt_tables` 로만 풀린다) —
    표/아이템 해석을 `_table_item_candidates` 단일 출처로 빼 화면과 같은 질의를
    쓴다. 조회창도 `_ALT_LOOKBACK` 한 곳에서(950일 시리즈를 45일로 물으면 행 0).
    (c) 갈래 사유를 계산해 놓고 증거 줄에 안 실어 **절단(우리 문제)까지 '판정
    불가'** 로 읽혔다(#123 계열). ⚠️ 그 fix 의 첫 회귀가 소스 문자열이라
    **출력에서 빼는 변형이 통과**했다 — `stale_evidence_line` 순수 함수로 빼서
    값으로 재고 배선은 AST 로(#176·#291·#19).
    ⚠️ 그리고 `except Exception: return None` 이 스텁의 TypeError 를 먹어
    '원천 메타 조회 실패' 로 둔갑시켰다 — 사유를 찍는다(#12).

### 실수 #367

367. **형제 카드 중 하나만 다르게 동작했다 — 뿌리는 하나, 증상은 둘**
    (2026-09-13 팔라듐, 사용자 "다른것과 같은 방식으로 그대로 된거 맞어?
    리프레시되는 시간도 다르고, 직전은 또 안나오네."): PA=F 는 22장 중
    **유일하게** `_MACRO_NAVER` 매핑이 없다(등록 주석이 "네이버 코드가 있는지
    재지 않았다"고 스스로 밝힌 그대로, #165 — 그 자제는 옳았다). 그런데
    `change`(=직전)가 **네이버 분기에서만** 설정돼 미매핑 카드(팔라듐·DXY)는
    직전이 영영 안 떴고, 나이는 네이버 값 풀이 아니라 yf 배치 파일에서 재
    수집 시각이 형제와 달랐다. **한 원인이 두 증상으로 갈라져 보였다** —
    "이 카드만 다르다" 는 먼저 **무엇이 이 카드에만 없는지**를 물을 것(#51).
    ⚠️ `change` 만 채워도 화면은 그대로 빈칸이다 — 렌더는 1개월 카드에서
    `change_pct` 만 읽는데(`pct_style`) 그 파생이 **네이버 분기 바로 뒤**에
    있어 yf 폴백이 채운 값은 한 번도 안 걸렸다. 파생은 **재료가 다 정해진
    뒤**여야 한다(#95·#102a '순서에 기댄 안전' 의 재발 · #123 계열 — 계산해
    두고 표시까지 배선 안 하면 없는 것과 같다).
    ⚠️ 그리고 옛 판은 값만 **월간** 배치 끝점에서 뽑고 카드 차트·'1개월 전'은
    **일봉**에서 뽑아 한 카드가 두 계열을 섞고 있었다 — 값·차트·직전은 한
    계열에서(#33). 일봉이 결측일 때의 월간 꼬리 폴백은 **지우지 않는다**
    (지우면 그 카드가 통째로 사라진다, #148) — 다만 월봉 간격의 '직전' 은
    뜻이 달라 만들지 않고, 대신 원천 라벨이 'yf 월간' 이라 화면이 밝힌다.
    ⚠️ **수집 시각 차이는 고칠 것이 아니라 밝힐 것이다.** 원천이 다르면
    갱신 주기도 다르다(네이버 값 풀 TTL 30초 vs yf 배치 1시간) — 값을 억지로
    맞추는 대신 카드가 원천을 적는다(규칙 10b·#34·#43). 네이버 팔라듐 코드는
    **여전히 재지 않았으므로** 매핑을 달지 않는다(추측 매핑은 조용한 빈칸,
    #165). 재면 그때 더한다.
    ⚠️ 라벨과 캐시 파일을 두 곳에 나눠 적으면 새 태그가 한쪽에만 실린다 —
    `_VAL_TAG_INFO` 한 표에서 파생시키고, 회귀가 **수집기가 실제로 대입하는
    리터럴을 AST 로 훑어** 전수를 강제한다(#24·#38 — 이름 열거는 다음 태그를
    못 잡는다).
    ⚠️ 옛 계약 둘("DXY 값은 yf **월간** 배치 경로")은 지우지 말고 다시 썼다
    (#222). 그리고 두 캐시 파일의 나이를 픽스처에서 **다르게** 둬야 재는
    파일을 바꾸는 뮤테이션이 발화한다 — 같게 두면 눈이 먼다(#91b).
    ⚠️ 헬퍼(`value_src_label`)만 재면 배선을 떼는 변형을 못 잡는다(#20) —
    수집기를 태워 행을 보고, 그 행을 **렌더에 그대로 넣어** '직전' 과 원천
    라벨이 화면에 실리는지까지 본다. 반대 증거(발표지표 카드엔 원천 라벨이
    안 붙는다)도 같이 잰다(#25).
    ⚠️⚠️ **독립 리뷰가 배포 전 셋을 더 잡았다**: (a) 파생을 분기 밖으로
    옮기면서 **안 바뀐 쪽**(네이버 20장)을 아무도 안 쟀다 — 파생을 yf 태그로만
    게이트해 그 20장의 '직전' 을 통째로 없애도 4,148개가 전부 green 이었다.
    **코드를 분기 밖으로 옮길 땐 옮기지 않은 쪽을 먼저 못박을 것**(#91b).
    (b) `value_src_label("hist")` 는 payload 엔 실리는데 **화면 경로가 없었다**
    — 나이를 못 잰 카드는 '미기록' 분기로 가고 거기엔 라벨이 없었다(#291 발화
    경로 없는 가드). 그 줄에도 싣고 가이드 목록에 더했다. (c) 이 diff 가 주석
    셋을 거짓으로 만들었다(`chart_spark[-1] 하나뿐` 등) — 그중 하나는 #55 때문에
    **바로 그 드리프트를 막으려고 쓴 주석**이었다.
    ⚠️ payload 에 키를 더했으니 `_DEFS_VERSION` salt 를 같이 올린다 — 안
    올리면 2h 디스크 캐시가 옛 행을 그대로 서빙해 fix 가 화면에 한 글자도 안
    닿는다(#18·#21b·#95·#124·#198·#216·#304 — 이 레포에서 일곱 번째 형태.
    ⚠️ 그 캐시는 30초 TTL + 정의 해시 게이트다 — 첫 판에 '2h' 라 적었는데
    `_CACHE_TTL_SEC = 30` 이다. 지시서가 자기 자신에 대해 사실 아닌 것을
    말하지 말 것, #286).

### 실수 #370

370. **채널에 뜨는 캡션인데 받는 파서가 아예 없었다 — 일곱 번째 조용한 유실**
    (2026-09-16 한국 수출 종목별에 LS ELECTRIC 누락 · 한국 수입 회사별 페이지 부재):
    나쁜양파가 한국에도 **회사별 금액판**(`8월 수출 한국` / `▶️ 회사 — 품목` /
    `26년08월: $158.5M (+105.3% YoY) (+11.8% MoM)`)을 내는데 레지스트리엔 옛 문법
    (`HPSP (403870)` + 단가·상관, **금액 없음**)만 있었다. 관련성 필터가 곧
    파서라 저장도 미매칭 알림도 없이 드랍됐다 — #83(일본)·#261(일본 3줄 헤더)·
    #330(대만)·#332(TSMC 월매출)에 이은 같은 계열이고, 그 항목들이 "새 나라·새
    판이 뜨면 또 난다"고 적어 둔 그대로다. 수입 방향은 페이지 자체가 없었다.
    ⚠️ **두 문법을 한 파서로 합치려 들면 하나가 반드시 헐거워진다**(#73) —
    문법은 `trade/kr_company_flow.py` 공용 엔진에 두고 정체성(테이블·제목·링크)
    만 어댑터가 갖는다(#84 복제 대신 엔진을 나눠라). 수출분은 **기존 종목별
    페이지에 합치고**(사용자 결정) 수입분은 새 소스 `kri`.
    ⚠️ 합칠 땐 **키가 급소다** — 금액판엔 6자리 종목코드가 없어 합성키(`nm:회사`)
    를 쓰는데, 나중에 옛 판이 코드를 들고 오면 **같은 회사가 두 카드**가 된다
    (#45). `_resolve_code` 가 양방향으로 합치고(합성키 행을 코드로 승격 ·
    코드를 아는 회사면 그 코드로), 회귀가 **순서를 뒤집어도** 같은 결과임을 잰다.
    그리고 합성키가 화면에 코드로 새면 없는 종목코드를 있다고 말하는 것이다
    (#34·#43) — 카드의 코드 칸은 `\d{6}` 일 때만 그린다.
    ⚠️ ▶️ 줄에 **대시가 없으면 품목판**이다(회사가 아니다). 품목을 회사 칸에
    넣으면 화면이 스스로 거짓말하므로 받지 않고, 그런 캡션은 `--show-irrelevant`
    에 남아 다음 라운드가 잰다(#332·#77).
    ⚠️⚠️ **독립 리뷰가 배포 전 5건을 잡았고 셋이 "이 커밋이 고치려던 조용한
    유실을 새 문법에서 그대로 재현"** 하는 형태였다: (a) 값 정규식을 캡션
    **전체**에 돌려 한 메시지에 두 회사가 담기면 A 카드에 B 의 금액이 섞이고
    B 는 통째로 사라진다 — 형제 `cn_stock_flow` 가 jp_stock 실측으로 얻은
    '헤더 구간만 훑는다' 가드를 **새 엔진에 안 옮긴 것**이다(#38) (b) 월 줄이
    `$…M`+YoY+MoM 을 **순서대로 전부** 요구해 한 칸만 빠져도 파서가 None →
    관련성 필터가 캡션을 드랍(= 이 커밋이 고치려던 그 유실). 같은 모듈의 옛
    지표판은 "지표는 전부 선택"이라 규약이 형제끼리 갈려 있었다 — 금액만
    필수로 바꿨다 (c) 합성키 중복 제거가 이름을 **글자 그대로** 비교해
    `LS ELECTRIC Co., Ltd.`(금액판) ↔ `LS ELECTRIC`(옛 판)이 카드 둘이 된다.
    접은 이름으로 맞추되 **표시는 원문**이고(#74), 접기가 다른 회사를 합치지
    않는다는 반대 증거를 같이 둔다(#25·#146). 그리고 접기가 붙는 자리가
    **둘**(코드 조회·합성키 흡수)이라 한 방향만 태운 픽스처는 뮤테이션을
    통과했다(#91b).
    ⚠️ 나머지 둘은 **내 가드가 아무것도 안 재고 있던 것**이다: `PARSE_VER`
    리셋은 파서가 늘 다시 채우는 칸만 비워 통째로 지워도 전 슈트 green
    이었고(#291 — MoM 이 선택이 되며 비로소 발화 경로가 생겼다), 합친 수출
    테이블엔 `parse_ver` 컬럼이 **아예 없어** 판을 올려도 그쪽은 안 바뀐다
    (같은 엔진을 쓰는 두 보드의 규율이 갈렸다, #38).
    ⚠️ 픽스처는 **스크린샷 재구성**이다 — 배포 뒤 첫 실물 캡션으로 반드시
    대조할 것(#155·#334. 재구성이 실물과 세 군데 달랐던 전례가 있다).
    ⚠️⚠️ **형제 전수 계약의 선택기가 `basis=="company" and flow in
    ("export","import")` 였다** — 금액판은 회사·수출인데 상관 지표가 없으니
    그 선택이 멀쩡한 새 소스를 "4지표 미파싱"으로 찍었다(전체 게이트에서
    회귀 5건 빨간불). 한 축이 두 뜻을 대표하면 한쪽은 반드시 거짓말이다
    (#34) — 레지스트리에 **문법 축**(`grammars`)을 두고 계약이 그걸로
    고르게 했다. 선택 조건이 테스트 7곳에 복제돼 있었으므로
    `sources_with_grammar()` **단일 선택기**로 올렸다(#38·#24). 그리고
    선택 집합은 조용히 줄 수 있으므로 하한을 **리터럴로** 못박았다(#66·#54).
    일반화: 새 문법의 소스를 레지스트리에 넣을 땐 **기존 전수 계약이 그걸
    자기 것으로 아는지** 먼저 물을 것 — 축이 부족하면 축을 늘린다.
    ⚠️ 두 문법을 한 테이블에 합칠 땐 **키를 옮기는 문장**이 급소다 —
    `UPDATE OR REPLACE ... SET stock_code=?` 는 같은 달이 이미 있으면 그
    행을 **통째로 지운다**(옛 지표판만 아는 상관·분기매출이 조용히 사라진다).
    필드 보존 병합으로 바꿨다. ⚠️ 그런데 수집기로 태운 첫 두 픽스처가
    **눈이 멀었다**(OR REPLACE 로 되돌려도 통과) — 오늘의 ingest 순서로는
    그 충돌이 아예 안 나기 때문이다. 도달 경로가 없는 가드는 가드가
    아니므로(#291) 계약을 **헬퍼 수준**으로 못박고 "왜 수집기로는 못 태우나"
    를 테스트 독스트링에 적었다(#274 못 보는 축을 같이 답할 것).
    ⚠️⚠️ 그리고 그 5건을 고치고 나니 **`trade/tests` 1,227건이 게이트 밖**
    이었다 — 레지스트리 계약 4건(ingest 순서 핀 · 합성 Source · krs 파서
    동일성)이 빨간불인데 `make test` 는 green 이었다. 게이트 밖 트리의
    계약은 없는 것과 같다(#54). 세 트리를 별도 프로세스로 돌리게 하고,
    "`test_*.py` 를 담은 모든 트리가 게이트에 있는가"를 **파일 시스템에서
    파생**해 전수로 잰다(예외는 이유와 함께 allowlist, #24) — 켜자마자
    벤더 서브트리(`TradingAgents/tests`)를 잡았다(#87a).
    ⚠️ 그리고 페이지 전체 grep 으로 "수입 페이지가 수출이라 말하나"를 재면
    **형제 링크 라벨**(한국 수출 데이터(종목별))이 대신 만족시킨다 — 그건
    실재하는 남의 페이지 이름이라 정당하다. 표면별 단언은 그 **카드 격자만
    잘라서** 볼 것(#55·#75, 이 세션에서 실제로 빨간불이 났다).

### 실수 #371

371. **거래소마다 다른 창을 코드에 리터럴로 박아 두면 원천이 개편할 때 한쪽이
    조용히 틀린다**(2026-09-16 KRX 애프터마켓 신설): 네이버증권 공지 153 이
    2026 개편으로 **KRX 에도 애프터마켓 16:00~20:00** 을 열었는데, 우리 코드는
    'KR 시간외 = NXT' 이던 시절의 창(08:00~09:00 · 15:40~20:00)을
    `prepost_client` 안에 리터럴로 들고 있었다. 그 상태로 KRX 보드를 만들면
    KRX 가 NXT 창을 쓰거나 그 반대가 되고, **두 창이 20분 어긋나므로** 어느
    쪽이든 조용히 틀린다(#38). 창은 `bot/kr_session.py` 한 벌에 두고 출처
    (공지 153)를 그 표에 적었다 — 우리가 잰 게 아니므로 원천이 또 바꾸면
    이 표를 고쳐야 한다는 것도 같이 적는다(#165).
    ⚠️ **정렬 키·엔드포인트는 원천에게 배운다.** 거래량 상위 보드의
    `sortType` 은 이름을 추측해 배선하면 죽은 경로를 배포한다(#151·#345) —
    미끼 값을 보내 원천이 적어 보내는 허용값에서 고르고, 배운 키가 다시
    거절되면 **다시 배운다**(#24 목록을 우리가 들면 새 이름을 못 잡는다 ·
    #350·#353 에서 테마 보드가 같은 방식으로 상한 200 을 알아냈다).
    ⚠️ 그리고 **KRX 장후 보드는 만들지 않았다** — 네이버
    `overMarketPriceInfo` 가 어느 거래소의 체결인지는 2026-06(= NXT 뿐이던
    시절) 측정이라 지금은 **재지 않은 것**이다. 샌드박스는 네이버에 못 닿으므로
    (ProxyError 실측) `bot.scripts.kr_board_probe` 를 심어 **재고 나서** 배선
    한다(#12·#79 그 경로가 실제로 실행됐나). 프로브는 애프터마켓 창 안에서
    돌려야 의미가 있다.
    ⚠️ 탭을 하나 늘리자 **링크 수를 5 로 못박은 옛 단언**이 깨졌다 — 계약은
    "nav 레지스트리의 KR 탭 전부가 두 분기에 똑같이 실린다" 이지 개수가
    아니다(#19·#67·#85). 지우지 말고 레지스트리에서 파생하게 다시 썼다(#222).
    ⚠️ 그리고 사용자가 "백필까지 다 한건가?" 라고 물은 그 백필은 **안 돌았다**
    (`~/stock-trade/.venv` 에 telethon 미설치 → `ModuleNotFoundError`). 붙여
    준 출력에 그 예외가 있었는데도 '완료' 로 읽힐 뻔했다 — 사용자가 준 실행
    출력은 **끝줄만 보지 말고 예외를 먼저** 볼 것(#187 판정 줄 말고 같은
    실행의 다른 줄도 읽을 것).
    ⚠️⚠️ 그리고 그 백필 명령을 **플래그까지 지어내 인쇄했다** — 실제 CLI 는
    `--lookback-days N` 인데 `--days 3` 이라 적어 사용자가 telethon 을 깔고도
    `unrecognized arguments` 로 한 번 더 헛돌았다. #278(`cd` 누락)·#316(유닛
    스코프)에 이은 **세 번째**이고, 그 둘이 만든 가드는 **소스에 인쇄되는
    문구**만 보므로 대화에 타이핑한 명령은 못 잡는다(#274 못 보는 축).
    규칙: 확인 명령을 적기 전에 **그 파서·유닛 파일을 열어** 플래그·경로·
    스코프를 확인할 것 — 기억으로 적지 말 것(#12·#86 상태는 아는 쪽에).
    ⚠️ 같이 드러난 것: 새 프로브는 **dev 브랜치에만** 있는데 VM `~/stock` 은
    base 만 추적한다(#4) — `No module named bot.scripts.kr_board_probe`.
    진단 도구를 심어 놓고 "돌려 주세요" 라고 말하려면 **그게 VM 에 도달하는
    경로가 있는지**(= base 에 있나)를 먼저 답할 것. 적재 중이면 그 사실을
    같이 말한다(#11 배포완료 ≠ 화면에 보임의 진단판).
    ⚠️ **그리고 KRX 장후 보드는 결국 '재기 전에' 만들었다**(사용자 지시).
    답은 **라벨을 지어내지 않는 것**이었다 — NXT 보드와 같은 엔진·같은 원천
    (`overMarketPriceInfo`)을 쓰고 **창만** 거래소별로 가른 뒤, 그 블록이
    어느 거래소 체결인지는 **아직 재지 않았다**고 화면이 보이는 줄로 말한다
    (#43·#165·#34 — 겹치는 16:00~20:00 엔 두 보드가 같은 값일 수 있다).
    프로브가 답하면 그때 문구를 확정한다. 일반화: **못 잰 축이 있는 기능을
    요청받으면, 만들지 않는 것과 지어내는 것 사이에 '사실대로 적고 만드는'
    선택지가 있다** — 다만 그 문구가 화면에 실리는지 회귀로 못박을 것.
    ⚠️ venue 를 인자로 올릴 땐 **캐시 파일·상태 파일·재킥 잠금**을 같이 가를
    것 — 하나라도 공유하면 창이 다른 값이 서로를 덮거나(#45) 한쪽 스캔이
    다른 쪽을 영구히 막는다. 그리고 `lambda:` 스텁 4개가 한꺼번에 깨졌다
    (#183 스텁은 `**kw` 로 열어 둘 것).
    ⚠️ 문자열 치환으로 함수를 가를 땐 **치환 건수를 단언**할 것 — 앵커에
    `수급 보드` 를 `수집 보드` 로 잘못 적어 replace 가 **조용히 0건**이었고,
    그 상태로 `vn`·`is_krx` 를 참조해 NameError 가 났다(#182 '있는지'만 보는
    검사는 하나를 지워도 통과한다 · #267).
    ⚠️⚠️ **독립 리뷰가 배포 전 Blocking 1 · High 4 · Medium 5 · Low 7 을 잡았고,
    Blocking 은 "형제 보드를 하나 더 만들면 바깥 원천 부하가 2배가 된다" 였다**:
    `_one()` 은 거래소와 무관해 같은 네이버 시간외 블록을 보므로, 두 보드가
    각자 스캔하면 겹치는 16:00~20:00 동안 **같은 숫자를 얻으려고 호출이 곱절**
    이고 그게 `naver_paused()` 를 건드리면 **네이버 보드 전부가 죽는다**.
    `_shared_venues()` 로 한 번 스캔해 창이 열려 있고 **세션이 같은** 거래소에
    같이 쓴다(세션이 다르면 남의 값이다, #45). 일반화: **기존 수집기를 인자
    하나로 갈라 형제를 만들 땐 "이 스캔이 거래소와 무관한가"를 먼저 물을 것**
    — 무관하면 복제가 아니라 공유다(#61 이 파라미터가 비용의 어느 단계를 줄이나).
    ⚠️ 나머지가 전부 이 파일에 이미 있는 계열이었다: 필터 **뒤** 수가 요청 수를
    채우게 넉넉히 받을 것(#148 — 안 그러면 ETF 가 많은 랭킹에서 절반만 남는다) ·
    원천이 미끼를 **거절하지 않으면** 그 응답이 정상 목록이므로 버리지 말고
    `partial` 로 밝힐 것(#148·#280) · 배너·창 문구는 venue 에서 파생(리터럴
    'NXT' 가 KRX 보드에서 거짓말, #38·#55) · 창 라벨은 **수집기가 도는 그
    술어**와 같은 구간을 말할 것(`pre_close` 를 빼먹어 08:55 에 "이미 닫혔다"고
    했다, #55) · 일시정지는 실패가 아니라 **판정 보류**(#279·#345) · 모든 실패
    경로가 **같은 저장분 폴백**을 쓰고 💾 로 밝힐 것(#306·#335) · 부분·실패는
    캐시하지 않는다(#280) · 재학습은 **옛 키를 먼저 지운다**(죽은 키가 30일
    산다) · `Thread` 스텁은 stdlib 가 아니라 **모듈 로컬 별칭**에 걸 것(#30) ·
    `start()` 가 던지면 `finally` 가 안 돌아 그 venue 가 **영구 정지**한다.
    ⚠️ 폴링 주기를 서버 TTL 과 **같게** 두면 재집계가 2~4분으로 흔들린다 —
    형제(`/krprepost`)와 **같은 축**에 두는 것이 '똑같이' 의 뜻이다(#36·#38).

### 실수 #372

372. **진단이 답을 가져왔는데 그 답의 절반을 내 파서가 못 읽고, 나머지 절반은
    내 출력이 접어서 가렸다**(2026-09-16 `kr_board_probe` VM 실측):
    ② 는 원천이 스키마를 **적어 보냈는데**(`Invalid option: expected one of
    "marketValue"|"up"|…|"konex"` 12종) 진단이 `❌ 허용값을 못 읽었습니다` 로
    끝났다 — `allowed_values` 가 **괄호 목록**(`[a,b,c]`)만 보는데 이 가족은
    **파이프로 이은 따옴표 목록**을 준다. #73(서식이 한 벌이라 가정 금지)이
    #350(zod 배열)·#352(RFC7807)에 이어 **세 번째 봉투**로 재발했다 — 한
    원천의 오류 모양은 엔드포인트마다 다르다.
    ⚠️⚠️ 그리고 그 파서 공백이 **더 큰 것을 가리고 있었다**: 실측 허용값 12종에
    `volume` 이 든 이름이 **하나도 없다**. 즉 `pick_volume_sort`("이름에 volume
    이 든 것을 고른다")는 이 원천에서 **무엇도 못 고르는 발화 경로 없는
    코드**였다(#291). ⚠️ 첫 판에 나는 여기에 "보드는 H3 폴백(기본 정렬)으로
    떠 값이 다 있어서 멀쩡해 보였다(#96)" 고 적었는데 **틀렸다**(독립 리뷰가
    base 코드를 되돌려 실측): 미끼 요청은 400 으로 **거절**되므로 그 응답엔
    행이 없고(`rows == []`), H3 폴백은 설 자리가 없다 — 보드는 배포 첫날부터
    **빈 채로** 사유 한 줄("허용값에 거래량 정렬이 없습니다: marketValue, …")
    만 띄우고 있었다. 즉 #96(값이 있어서 조용히 틀림)이 아니라 **#43 이 제
    일을 한** 경우다: 화면이 사유를 적어 둔 덕에 프로브 한 번으로 갈렸다.
    ⚠️ 그리고 그 오기 자체가 이 파일의 죄다 — **실수 기록에 '실측' 이라고
    적을 땐 무엇을 쟀는지 그 문장 안에서 셀 것**(#286·#362 그대로. 나는
    코드를 읽어 연역한 것을 실측처럼 적었다, #12).
    ⚠️ 그렇다고 `quantTop` 을 이름만 보고 박으면 죽은 경로를 배포하는 그
    실수다(#46·#25·#151·#345) → **후보를 실제로 불러** 행이 거래량 내림차순인
    것을 고른다(`is_volume_desc`). 이름은 **시험 순서만** 정하고(예산 #116 안에
    `…Top` 랭킹 키가 들어오게) 판정은 실측이 한다. 하나도 확정 못 하면 무엇을
    시험했는지 말한다(#43·#82·#54).
    ⚠️⚠️ **④ 는 여전히 판정 불가이고, 그렇게 만든 것이 내 프로브다.** `_walk`
    가 dict·list 값을 `type(v).__name__` 으로 접어 `stockExchangeType = dict`
    로 찍었고, `integratedPriceInfo`("통합" = KRX+NXT 일 수 있는 바로 그 필드)는
    **이름 필터에도 안 걸려** 키 목록에만 있었다. 그래서 venue 축이 있는지
    없는지 **알 수 없는 출력**이 '없다' 처럼 읽혔다 — #156·#338·#350 에 세 번
    적어 둔 "자르는 자리가 다음 결정을 가리지 않는가" 를 내 도구에서 또 밟았고,
    하마터면 "원천이 거래소를 구별하지 않는다" 고 **재지 않은 것을 단정**할
    뻔했다(#165). 접지 않고 통째로 찍게 고쳤고, 화면 문구("아직 재지 않았다")는
    **그대로 둔다** — 아직 참이기 때문이다(→ #373(b) 에서 **절반이 확정**돼 문구를
    갱신했다. 남은 미측정은 체결 귀속뿐이다).
    ⚠️ 그리고 ② 가 실패하면 ③ 이 `if vals:` 로 조용히 빠지는데 마지막 줄은
    `②③ 이 정렬 키를 정합니다` 라고 **안 한 일을 주장**했다(#54·#286). 건너뛴
    사실을 그 자리에 적고 마지막 줄은 **돈 것만** 말한다.
    ⚠️ `_fetch` 에 `size` 를 더하자 `def _fake(sort, page)` 스텁 3개가 한꺼번에
    깨졌다 — 스텁은 `**kw` 로 열어 둘 것(#183, 이 세션 두 번째).
    ⚠️⚠️ **독립 리뷰가 배포 전 High 4 · Medium 4 · Low 6 을 잡았고, 그중 셋이
    "이 라운드에 내가 만든 상수·가드가 아무것도 안 재는" 형태였다**:
    (a) `is_volume_desc(min_rows=10)` 와 `_TRIAL_ROWS=30` 은 "시총순과 거래량순을
        갈라낸다" 는 **계약 전부를 나르는 상수**인데 발화 테스트가 없었다(실측:
        `min_rows 10→2` · `_TRIAL_ROWS 30→5` 둘 다 32개 전부 통과). 표본이 작으면
        시총 상위 몇 종목은 거래량도 우연히 내림차순이라 **어느 정렬이든 '거래량
        상위'로 보인다** — 그 상수를 바꾸면 깨지는 픽스처를 같이 둘 것(#91·#291).
    (b) 학습은 미끼1+후보6 = **7콜**인데 디스크 캐시는 끝난 뒤에만 도와주므로
        탭 N 개면 7N 콜이다 — `bot.singleflight.once` 로 하나만 배운다(#113).
        키는 `force` 로 가른다: 재학습을 부른 쪽은 **그 키가 거절당한 것을 본**
        쪽이라 일반 학습의 결과(디스크의 옛 키)를 공유하면 안 된다(#82).
    (c) 파이프 경로의 미끼 배제와 1항목 거부는 **발화 경로가 없었다**(#291) —
        괄호 경로는 실측 모양을 갖고 있으므로 한쪽만 열어 두면 갈라진다(#38).
        합성 픽스처를 두되 **합성이라고 적는다**(#155·#165).
    일반화: **진단이 ❌ 를 찍으면 원천을 의심하기 전에 그 ❌ 가 "원천이 안 준
    것" 인지 "내 파서가 못 읽은 것" 인지부터 가를 것** — 같은 출력의 뒷부분이
    이미 답을 담고 있었다(사유 줄엔 12종이 다 찍혀 있었고 목록 파서만 눈이
    멀었다, #187 판정 줄 말고 같은 실행의 다른 줄도 읽을 것).

### 실수 #373

373. **"안 된다"는 캡처를 받으면 그 캡처 시각과 배포 시각부터 대조할 것 — 그리고
    프로브가 답한 절반을 화면에 안 옮기면 그 측정은 없는 것이다**(2026-09-17
    거래량 보드 · 수입 보드 · ④ venue):
    (a) 거래량 보드 캡처는 `2026-09-16 22:46 기준`이고 그 화면이 적은 사유
        (`sortType: Invalid option: expected one of "marketValue"|…`)는 **#372 가
        기술한 옛 판의 증상 그대로**다. 커밋 시각이 그걸 확정한다 — #1272(보드
        신설, 옛 `pick_volume_sort`) 22:26 · #1273(파이프 봉투 파서 + 실측 판정)
        **23:35**. 즉 캡처는 fix 전 코드다(연역이 아니라 **시각 비교 = 측정**,
        #365 와 같은 형태). 같은 실행의 프로브(00:05, 새 코드)는 `quantTop 30행
        ✅ 거래량 내림차순`을 찍었다. **캡처를 받으면 배포 시각부터 볼 것** —
        안 그러면 이미 고친 것을 다시 고치러 간다(#92).
    (b) ④ 가 **드디어 답했다**(#372 가 접기를 고친 덕이다): 폴링 응답 전 키
        37개에 `KRX`/`NXT` 를 **이름으로 가르는 필드가 없고**(`stockExchangeType`
        은 코스피/코스닥 시장 구분 — `code: KS`·`startTime 0900`·`endTime 1530`),
        `integratedPriceInfo` 는 거래소 통합이 아니라 **본체 + 시간외 합산**이다
        (삼성전자·SK하이닉스의 거래량·거래대금 **네 쌍이 원 단위까지** 일치:
        11,438,019 + 4,948,352 = 16,386,371 등). ⚠️ 그래도 **거래소는 주장하지
        않는다** — 그 산수는 '본체' 가 KRX 정규장인지 KRX 전체인지 못 가르고
        두 가설이 **같은 수치**를 낸다(#255). 그래서 화면 문구는 **확정된 절반**
        (같은 블록을 본다)만 사실로 적고 나머지 절반(체결 귀속)은 미측정으로
        남긴다 — 측정이 답한 만큼만 옮기는 것이 #165 의 양쪽 날이다(재지 않은
        것을 단정하지도, **잰 것을 묵히지도** 말 것).
    (c) 수입 보드가 `0개 회사` 인데 `ingest_inbox` **자체**엔 어느 소스도 안
        받은 캡션을 볼 길이 없었다 — `counters["unparseable"]` **숫자로만**
        세고 있었다(#82). 새 형식은 늘 그 숫자 안에 숨는데(#83·#261·#330·
        #332·#370 — 일곱 번), 무엇이 버려졌는지 보려면 사람이 채널을 다시
        열어야 했다. `--show-unparsed` 로 머리(160자)를 찍는다 — 형제
        `backfill_badonion --show-irrelevant`(채널 쪽)와 **같은 시각 포맷**이라
        둘을 나란히 놓으면 "채널에 없나 / 받아는 왔는데 못 읽나" 가 갈린다
        (#143 대조군 · #38. 입력 타입이 달라 함수는 공유 못 한다).
        0건도 말한다(#274 빈 출력이 정답인 도구는 없다).
        ⚠️ **"로컬에 도구가 없었다" 는 거짓이다**(독립 리뷰가 잡았다) — 있던
        것은 `unstored_check`(일 1회 · 텔레그램 5건 샘플 · `eval_misses.jsonl`
        누적)뿐이라 **같은 실행에서 즉시** 볼 수가 없었다. 두 집합이 갈라지지
        않는 근거는 `_srcs.is_relevant` 단일 출처다(#38). 항상 주입되는 규칙
        파일에 "없었다" 를 남기면 다음 세션이 같은 조사를 다시 하거나 **세 번째
        중복 도구**를 만든다(#150 우리가 이미 부르는 호출이 답을 갖고 있나 ·
        §작업 원칙 선행 사례 먼저 · #286).
    ⚠️ `capsys` 로 CLI 로그를 재면 **아무것도 안 잡힌다** — 그 모듈은 import
    시점 `basicConfig` 로 **그때의 stderr** 에 핸들러를 묶으므로 나중에 갈아끼운
    capsys 를 안 본다(#91b 재는 대상이 맞나). `caplog` 로 잴 것.
    ⚠️ 경로 접두로 훑는 검사는 자식까지 잡는다 — 계약은 "그 축을 **본다**" 이지
    개수가 아니다(#19·#67 리터럴 개수를 박지 말 것).
    ⚠️⚠️ 독립 리뷰가 배포 전 Blocking 1 · High 5 · Medium 5 · Low 7 을 잡았고
    **여덟 뮤테이션이 통과**했다 — 전부 "새로 만든 것에 발화 경로가 없다"
    (#20·#291)의 변주다: 프로브의 두 print 를 통째로 지워도 4,256개가 green ·
    `_n` 의 콤마 파싱을 지워도 통과(픽스처가 셋 다 `…Raw` 를 들고 있었고 출력의
    콤마는 **포매터**가 만든다, #75·#155) · `or "krx" in …` 을 지워도 통과(반대
    증거가 `nxtPriceInfo` 하나뿐, #25) · `_row_head` 의 시각·자르기도 무가드.
    ⚠️ 그리고 **테스트가 운영 홈 상태를 읽고, 없으면 만들었다**(Blocking) —
    `trade.ignored._DEFAULT_DIR` 는 import 시점에 `~/.trade` 로 굳어 `setenv` 로
    못 막는데, 픽스처 msg_id 는 실재 가능한 값이라 운영자가 `/ignore 1000` 을
    치는 순간 무관한 커밋에서 게이트가 깨진다(리뷰가 실측 재현 · #30·#312·#344·
    #294 와 같은 시한폭탄). CLI 를 태우는 테스트는 **인자로 못 가리는 상태 경로**
    (ignore 목록·홈 캐시)까지 막았는지 물을 것.
    ⚠️ 미측정 절반은 **두 줄 모두**에 적을 것 — KRX 줄에만 달았더니 NXT 화면은
    제목·부제가 전부 NXT 인 데다 "실측상" 주장까지 달려 귀속이 해결된 것처럼
    읽혔다(#43·#34). 그리고 그 가드를 리터럴 두 개짜리 **denylist** 로 쓰면
    표현만 바꾼 주장("이 블록은 실측상 NXT 체결로 **확인됐습니다**")이 그대로
    통과한다(#19·#75).
    ⚠️ `_walk` 가 dict 만 재귀해 **리스트 안**의 venue 이름을 못 봤다 — 이름으로
    가르는 필드가 실제로 있는데 '없음' 이라 찍으면 그게 #165 이고, 같은 출력의
    위쪽 덤프와도 모순된다. 그리고 시간외 블록이 **안 붙은** 응답에서도 같은
    확신으로 '없음' 을 찍고 있었다 → 창 밖은 **판정 불가**(#41·#54).
    ⚠️ 진단 플래그의 help 가 #264 를 인용해 '읽기 전용' 처럼 읽혔다 —
    `ingest_inbox` 는 **적재 명령**이고 형제 `backfill_badonion --show-irrelevant`
    는 그래서 dry-run 을 강제한다. 형제와 같은 안전성을 약속하면 거짓이다(#286).
    그리고 상한·고지 없이 전부 찍으면 누적 수천 건이 journald 에 한 번에 실린다
    (#45 자른 사실을 말할 것).
    ⚠️ 리뷰가 통과시킨 여덟 중 **하나는 고치지 않았다** — `[] if flag else None`
    의 `else None` 은 관측 가능한 계약이 아니라 **메모리 최적화**라, 없는 계약을
    지어내 가드를 만드는 대신 테스트에 그렇게 적었다(#274·#165. 가드를 늘릴수록
    강해지는 게 아니다 — 아무것도 안 재는 가드가 늘어난다).

### 실수 #374

374. **영원히 안 오는 칸을 매번 각주로 설명했고, 감사는 화면과 다른 창으로 물었고,
    백필 로그는 레지스트리 전체를 나열했다 — 셋 다 "이 출력으로 다음 수가
    정해지나" 에서 진 것**(2026-09-17):
    (a) 거래량 보드가 고가·저가 두 칸을 **빈 채로 그려 놓고** "원천 목록이
        고가·저가를 주지 않아 두 칸은 비어 있습니다" 를 매번 적었다 — 늘 뜨는
        배지는 아무것도 안 재는 것과 같다(#25·#260). 사용자 "못가져오는거면
        아예 빼주고". 대신 **원천이 정말 안 주는지**를 재서
        (`hl_key_candidates`) 로그·`--why` 가 '원천이 안 준다' 와 '내 파서가
        이름을 모른다' 를 가른다(#372). ⚠️ 그 측정에서 **자동으로 값을 집으면
        안 된다** — `high52week`(52주 고가)를 오늘 고가로 읽으면 화면이
        거짓말한다(#34). 그리고 그 갈래를 ❌ 로 찍으면 영원히 안 꺼지는 경보다.
        업종은 새로 만들 게 아니라 형제 보드가 쓰는 맵을 그대로 썼다(#38·#150).
    (b) 일일 감사 `❌ PPI 원자재 (YoY) fred:PPIACO 관측 없음` — 그 한 마디가
        갈래 셋을 대표했다: 우리 조회 실패 / 원천에 그 창의 관측이 없음 /
        못 물어봤음(#82). 원천이 **스스로 보고하는** `observation_end` 를
        **우리가 요청한 창의 시작일과 대조**해 가른다(#86·#318·#366).
        같이 드러난 #35: 화면은 그 카드를 **730일 창**(`_fetch_fred_yoy`)으로
        받는데 그 분기가 `_fetch_all_fred` 안에 **인라인**이라 감사가 베낄 수
        없었다 — 경로는 **함수로 존재**해야 베낀다(#176).
        ⚠️ **PPIACO ❌ 의 원인은 아직 재지 못했다** — 그 창 차이(400 vs 730)는
        월간 시리즈·limit 15 에선 빈 결과를 낼 수 없으므로 **그게 원인이라는
        내 서술은 근거가 없었다**(독립 리뷰가 배포 전에 지적 · #12·#79·#165).
        남은 후보는 조회 실패나 키 반환 공백이고, 다음 결산이 그 갈래를
        스스로 말한다(#82 다음 출력이 곧 측정).
    (c) 백필 로그가 `9/402 units are [레지스트리 17종 전부]` 라 그 9건이 **어느
        소스**인지 말하지 않았다 — "한국 수입 회사별이 안 들어온다" 를 물어도
        '채널에 그런 글이 없었다' 와 '우리 파서가 떨어뜨렸다' 가 안 갈린다
        (#82·#143·#290 숫자만 세는 원장). 소스별 계수 + **0건 소스 이름**을
        찍는다(#54 대조 0건은 침묵이 아니다).
    ⚠️ 판정을 호출부에 두면 회귀가 통째로 스킵된다 — `backfill_badonion` 은
    telethon 없이는 import 도 안 된다. 레지스트리 모듈로 뺐다(#176).
    ⚠️ 뮤테이션에서 또: 냉각 되돌리기를 **컨텍스트 매니저만** 재서 `why()` 가
    그걸 두르는지 아무도 안 봤다(실측 통과, #20 — 이 세션 두 번째). 그리고
    0건 목록 단언을 **부분문자열**로 쓰자 '대만' 이 '대만 수출(종목별)' 에
    걸려 3 이 됐다(#75) — 라벨은 토큰으로 갈라 집합으로 잰다.
    ⚠️⚠️ **독립 리뷰가 배포 전 Blocking 1 · High 3 · Medium 4 · Low 7 을 잡았고,
    Blocking 은 이 커밋이 고치려던 것의 정반대를 하고 있었다**: `empty_diag` 가
    `observation_end` 를 **창과 대조하지 않고** 값이 있기만 하면 ⚠️(원천 미게시)
    를 돌려줬다 — FRED 조회 실패(429·타임아웃)가 '우리가 고칠 게 없다' 가 되고
    FRED 행에서 ❌ 가 **도달 불가**라 일일 결산이 조용해진다(`report_text` 는
    ❌ 가 없으면 빈 문자열이다). 게다가 원천이 오늘까지 데이터가 있다고 말하는데
    화면은 '없다' 고 적는 **거짓 진술**이다(#165·#292). **그리고 내 테스트가 그
    결함을 축복했다** — 픽스처 `2025-10-01` 이 창 **안**이라 정답이 `late` 인데
    `src_lag` 를 단언했다(#155·#91c). 문서 셋(독스트링·docs/tests.md·이 항목)이
    전부 "대조한다" 고 적고 코드만 안 했다(#55·#286).
    ⚠️ 그리고 **#35 를 고치다 반대편을 깼다** — 전 행을 YoY 디스패치로 보내자
    CPIAUCSL·PCEPILFE(두 화면에 다 있는 시리즈)가 **매크로 스냅샷** 표면에
    귀속되는데 그 화면은 `_fred_fetch_series(sid, 400)` 로 그린다. 선택기는
    **표면별**이어야 하고, 그걸 값으로 재려면 행 목록이 함수여야 한다(#176).
    일반화: **"화면이 쓰는 그 경로" 는 표면마다 다를 수 있다** — 한 시리즈가
    두 화면에 실리면 그 둘을 먼저 세고 시작할 것(#45).
    ⚠️ 나머지는 전부 **발화 경로 없는 가드**였다(#20·#291 — 리뷰 뮤테이션 실측):
    ③ 판정을 `", ".join(hl_keys)` 로 바꿔도 통과(단언이 키 이름이라 **목록 자체**가
    대신 만족, #75) · ④ 업종 섹션을 통째로 지워도 통과(그런데 `docs/tests.md` 는
    그걸 '✅ 자동' 이라 적었다, #286) · 지문을 상수로 바꿔도, '지문불가' 를 빈
    문자열로 바꿔도 통과(**형제 `blog_watch` 엔 지난 라운드 리뷰가 만든 그 테스트가
    있는데 옮겨 오지 않았다**, #38·#365) · `matching_keys` 를 첫 매치만으로 바꿔도
    통과(픽스처 캡션이 한 소스에만 걸린다 — 합성 소스 둘로 태워야 발화, #91c).
    ⚠️⚠️ **그리고 그 리뷰 fix 중 하나가 새 결함을 만들었고 배포전 셀프리뷰가
    잡았다**: 냉각 되돌리기(L5)를 `finally` 안의 `return` 으로 썼는데, 그건
    `@contextmanager` 에서 **본문 예외를 통째로 삼킨다**(실측 확인). 그래서
    같은 라운드에 넣은 `except ImportError` 갈래(M2)가 **도달 불가**가 되고
    `d` 가 미바인딩으로 남아 `NameError` — 고치려던 바로 그 '원시 트레이스백'
    증상이다(#291·#315). 되돌리기는 **함수로 빼고** `finally` 는 호출만 한다.
    일반화: `finally` 안의 `return`·`break`·`continue` 는 예외를 삼키므로,
    정리 코드를 거기 직접 쓸 땐 **조기 종료를 쓰지 말 것**.
    ⚠️ 그리고 그 M2 갈래엔 **테스트가 아예 없었다** — 리뷰가 지적한 것을 고치고
    그 자리에 발화 테스트를 안 두면 다음 리팩터가 조용히 되돌린다(#20·#291).

### 실수 #375

375. **우리 구현의 결과를 시장에 대한 사실처럼 적었다 — "겹치는 창엔 같은 값"**
    (2026-09-17, 사용자 "이 NXT 랑 KRX 애프터랑 안겹치는것도 많을텐데. NXT 에
    등록안된 기업들도 많기 때문에"): #373b 가 "응답에 시간외 블록이 하나뿐"
    이라고 실측한 뒤, 화면 각주를 `겹치는 16:00–20:00 엔 같은 값` 으로 적었다.
    그 문장은 **우리 코드에 대해서는 참**이다(두 보드가 같은 블록을 같은
    유니버스로 읽고 거래소로 거르지 않으니 정의상 같은 목록이 나온다) — 그런데
    화면에서는 **"두 시장의 시간외가 같다"** 로 읽힌다. NXT 거래 종목이 상장
    전체의 부분집합이라면 시장 사실은 오히려 다르므로, 우리 한계를 시장 사실로
    적은 것이다(#165 재지 않은 것을 단정하지 말 것 · #34 한 문장이 두 뜻을
    대표하면 한쪽은 반드시 거짓말).
    ⚠️ **일반화: 측정 결과를 화면에 옮길 땐 "이 문장은 무엇에 대한 주장인가"를
    먼저 답할 것** — 코드에 대한 주장(우리가 이렇게 읽는다)과 세계에 대한 주장
    (시장이 이렇다)은 같은 문장으로 적히고, 사용자는 후자로 읽는다. #373b 는
    "잰 것을 묵히지도 말 것" 이라며 측정 절반을 화면에 옮겼는데, **옮기면서
    주어가 바뀐 것**을 못 봤다.
    ⚠️ 그리고 **미측정 축이 하나 더 있었다** — 체결 귀속(#373b)만 못 잰 게
    아니라 **NXT 거래 종목 목록**도 안 받아 온다. 그래서 이 보드는 거래소로
    걸러진 목록이 아니고, 그 사실이 화면에 없었다(#43). 목록 원천은 이름을
    추측해 배선하면 죽은 경로가 되므로(#151·#345) 아직 안 붙인다.
    ⚠️ **필드로 못 가르는 것을 창이 가른다** — KRX 는 체결 창이 애프터마켓
    (16:00~20:00)뿐이라, NXT 전용 창(프리 08:00~09:00 · 15:40~16:00)에 붙는
    시간외 체결은 **정의상 NXT** 다. 그게 'NXT 거래 종목' 의 하한이고
    `kr_session.exclusive_venue` + `kr_board_probe ⑤` 가 그걸 잰다(하한이지
    목록이 아니라고 출력이 스스로 밝힌다, #54·#286). 갈래는 셋으로
    (exclusive/overlap/closed) — 처방이 다르다(#82).
    ⚠️ 그 판정은 거래소를 **열거하지 않는다**(#24) — 그런데 오늘 레지스트리가
    둘뿐이라 `("KRX","NXT")` 로 하드코딩해도 갈래 테스트가 전부 통과한다.
    합성 거래소를 끼워 **열거면 못 보는 상태**를 만들어야 발화한다(#91c·#291).

### 실수 #376

376. **"있으면 됐다" 로 판정한 자리 넷이 대만 이름을 한자로 굳혔다**
    (2026-09-17 급등락·신고저 캡처 `百達-KY`·`伊雲谷`·`昶瑞機電`·`佑全`·
    `長園科`·`三商電`·`隆中`, 그리고 19행은 티커 `3296.TW` 인데 이름줄이
    `3296.TWO | 승덕`): #330 이 볼린저에서 "캐시가 둘" 을 고쳤는데, 정작
    **번역을 캐시하는 쪽**은 그대로였다.
    (a) 백필이 `r["name"] = ke.get(e) or e` 로 **번역이 없어도** 이름을 채우고
        그 종목을 `miss` 에서 뺐다(`miss` 판정이 `not en.get(ticker)` 였다) —
        yfinance 가 TW 소형주에 中文 longName 을 주면 그 행은 中文 native 번역도
        안 타고 **영원히 한자**다. 렌더판(`_enrich_compute`)도 같은 코드라
        `_enrich_incomplete` 가 '다 찼다' 로 봐 백그라운드 워밍조차 안 걸렸다.
        판정은 '원천이 이름을 줬나' 가 아니라 **'번역이 됐나'** 다(#136).
    (b) 번역기가 `if kr:` 만 보고 **한자 그대로인 답**을 영구 캐시에 넣었다 —
        한 번 굳으면 다시는 안 고쳐진다(#18·#25 '있다' 만 묻는 검사는 눈이 먼다).
        `bollinger_board.has_han` 이라는 판정이 **이미 있었는데** 쓰는 곳이
        화면뿐이고 캐시 쓰는 쪽이 안 썼다(#150 우리가 그걸 다 쓰고 있나).
    (c) 모델이 입력 형식(`티커 | 현지명`)을 되읊은 답을 그대로 캐시했고,
        렌더의 `_strip_dup_ticker` 는 **그 행의 티커와 정확히 같을 때만** 벗겨
        접미사가 어긋난 되읊기(.TW vs .TWO)가 화면까지 샜다 — 19행이 그것이다.
    ⚠️ **거부만 넣으면 매 수집마다 다시 물어 비용이 샌다**(#348) — 실패를
    **프롬프트 지문**과 함께 기록해 같은 프롬프트로는 안 묻고, 프롬프트를 고치면
    지문이 바뀌어 저절로 재시도된다(#119 손 bump 는 여섯 번 졌다 · #171 가드가
    '못 만든다' 로 끝나면 그 자리가 영원히 비는지 먼저 물을 것).
    ⚠️ **거부의 짝은 프롬프트다** — 옛 프롬프트는 한자 음독만 금지하고 **대안을
    안 줘서** 통용 한글명이 없는 소형주에서 모델이 원문을 그대로 돌려줬다.
    "통용 한글명이 없으면 공식 영문명(로마자)" 이라는 퇴로를 열었다.
    ⚠️ 뮤테이션 8종 중 **하나가 통과**했다 — '모델 응답에 그 줄이 없다' 기록은
    거부 경로만 재는 테스트로는 **발화 경로가 없었다**(#291·#91). 줄을 빠뜨린
    응답을 픽스처로 만들어야 잡힌다. 그리고 첫 픽스처는 longName 과 native 가
    **같은 문자열**이라 1차 번역에서 끝나 (a) 를 재현조차 못 했다 — 실제 yfinance
    모양(더 긴 한자 법인명)으로 갈아야 발화한다(#155·#91c).

### 실수 #377

377. **라벨 좌표를 리터럴로 잡으면 부호가 바뀌는 순간 라벨이 막대 **안**에
    박힌다 — 그리고 '되는 것도 있어서' 데이터 문제로 읽힌다**(2026-09-17
    수출입 산업트렌드 YoY 성장률, 사용자 "숫자가 그래프에 가지잖아 … 되는게
    있게 안되는것도 있고"): `_yoy_bar_svg` 가 최신값 라벨 baseline 을
    `max(y(v) - 4, 9)` 한 줄로 잡고 있었다. `y(v)` 는 **양수 막대의 위끝**
    이지만 음수 막대에선 **아래끝**이라 라벨이 막대 안에 들어갔고, 양수라도
    `text-anchor="end"` 라 라벨이 왼쪽 옆 막대들을 덮으므로 그중 하나가 더
    높으면 가려졌다. 실측: 24개월 픽스처 6종 중 **5종이 겹쳤다**.
    ⚠️ **간헐적으로 보이는 것 자체가 단서였다** — 좌표가 데이터에 따라 달라지면
    "어떤 카드는 되고 어떤 카드는 안 된다"로 보인다(#14 CSS 추측 삽질의 반대
    방향: 이건 렌더 버그가 아니라 **좌표 파생 누락**이다). 처방은 #100(차트는
    아래로도 뻗는다)·#112(파생 좌표에는 상한을)와 같다 — 라벨 y 를 **막대
    상자에서** 파생시키고(제 부호 쪽을 먼저, 막히면 반대쪽, 그래도 막히면 전
    막대 위) 도화지 상·하한으로 자른다.
    ⚠️ 새 가드 둘이 뮤테이션을 통과했는데 **이유가 서로 달랐고 나는 둘 다
    '도달 불가'로 적었다**(독립 리뷰가 배포 전에 갈랐다). 축라벨 회피는
    호출부에서 **도달한다** — 20,000 차트를 쓸어 1건이 나왔고 그게 회귀
    픽스처가 됐다(#91c 픽스처가 충분히 센가). 상하한만 진짜 0/20,000 이라
    합성 기하로 태우고 그 사실을 적는다(#291·#274). **"도달 불가"는 재고
    나서 쓸 것** — 안 재고 쓰면 다음 사람이 그 가드를 지운다(#165·#286).
    같은 쓸기가 죽은 후보 하나(`_PAD_T - 3.0`, 값이 clamp 하한과 같은 9.0)와
    죽은 폴백(`or [own]`)도 0/20,000 으로 드러내 지웠다. 반올림 가드(SVG 는
    `{y:.0f}` 로 쓰므로 **반올림한 값으로** 판정해야 한다)도 처음엔 무가드
    였고 60,000 차트를 쓸어 3건을 찾아 태웠다 — **쓸기는 '도달 불가' 를
    증명하는 도구이자 픽스처를 찾는 도구다**.
    ⚠️ **폭 추정이 1.4~1.5배 좁으면 가드가 눈이 먼다** — 옛 `_est_w` 는
    ASCII 를 문자당 3.4 로 셌는데 9px sans 실제 advance 는 숫자 5.0 · `%`
    8.0 이다. 라벨이 `text-anchor="end"` 라 과소평가는 **왼쪽으로만** 빗나가
    왼쪽 막대가 판정에서 통째로 빠졌고, 파생 배치를 넣고도 프로덕션 형태
    3,000 차트에서 **78.3%** 가 겹쳐 있었다(실폭으로 재서야 보였다). 실폭
    표로 바꾸자 **0%**. 추정은 **넘치게** 잡을 것 — 과대평가는 라벨을 더
    밀 뿐이고 과소평가는 검사를 무력화한다(#91b 재는 대상이 맞나 · #64 재는
    단위). 그리고 이 표는 형제 선차트 셋이 같이 쓰므로 `_monthly_chart` 의
    **콜아웃↔축라벨 겹침 7.0%(633/9000)가 같은 커밋에서 0% 가 됐다** —
    한 곳을 고치면 형제를 즉시 grep(#38·#147), 그리고 그 효과도 재서 적을 것.
    ⚠️ 그 형제 선차트의 **콜아웃↔폴리라인** 겹침은 이번에 고치지 않았다 —
    실측 `_monthly_chart` 83.2% · `_ttm_chart` 39.1% · `_ttm_yoy_chart` 0%
    (`_place_labels` 후보가 서로와 축라벨만 피하고 선은 안 본다). 미루는
    근거는 **CSS 기제**다: `.ind-cl`·`.ind-cl-ma` 는 `paint-order:stroke ·
    stroke-width:3px` 라 좌우 1.5px 헤일로가 2.4px/2px 선을 덮는데, 막대는
    **면 채움**이라 같은 헤일로가 아무 일도 못 해 사용자가 본 그 증상이 됐다.
    ⚠️ 그 기제는 **CSS 를 읽어 세운 것이고 렌더로 재지 않았다**(샌드박스는
    렌더 불가, #14·#165) — 선차트에서도 같은 민원이 오면 그때는 미룰 근거가
    없다. 미루는 결정은 **숫자와 기제를 적어 두는 것까지가 한 세트**다.
    ⚠️ 아카이브는 **렌더된 HTML 을 동결**하므로(`industry_archive`) 과거 월
    스냅샷은 옛 위치 그대로다 — 코드를 고쳐도 안 바뀐다(#18). 새 스냅샷부터
    적용된다는 것을 보고에 한 줄 적을 것.
    ⚠️⚠️ 같은 커밋의 게이트가 **어제 내가 쓴 테스트**에서 빨간불이었다 —
    `test_scan_writes_to_its_own_venue_files` 가 실제 `now` 로 창을 판정해
    **매일 16:00~20:00 KST 에만** red 였다(KRX 체결 창이 NXT 창 안에 통째로
    들어가 그 시간엔 공유 저장이 정상 동작한다 — 즉 단언이 **운영 상시 경로
    에서 거짓**이었다). #249·#291·#342·#294·#67 에 이은 같은 시한폭탄이다:
    **창·날짜에 의존하는 테스트는 시계를 고정하고**, 시간대에 따라 계약이
    갈리면 **두 테스트로 나눌 것**(공유 없음 / 공유 있음, #45·#222).
    그리고 이건 `-k` 로 좁혀 돌렸으면 못 봤다 — 전체를 돌릴 것(#363·#366).

### 실수 #378

378. **형제 보드를 만들기 전에 "창이 부분집합인가"를 먼저 물을 것 — 부분집합이면
    그 보드는 한 행도 더 내놓지 못한다**(2026-09-17 KRX 장후 · 사용자 "두개가
    완전히 똑같다면 … 그냥 장후 하나로 가는것도 선택이니까"): 09-16 에 공지
    153(KRX 애프터마켓 신설)을 보고 `/krafter` 를 새로 만들었는데, 같은 커밋에서
    내가 적은 창 표가 답을 갖고 있었다 — KRX 체결 창(16:00–20:00)은 NXT 창
    (08:00–09:00 · 15:40–20:00)의 **진부분집합**이다. 거기에 네이버 시간외
    블록이 하나뿐이라(#373b) 두 보드는 **정의상 같은 목록**을 냈고, 고유 산출은
    하루 80분의 빈 화면과 **재지 않은 거래소 라벨**뿐이었다. 사용자가 "양쪽모두
    똑같네" 라고 할 때까지 그걸 기능으로 취급했다.
    ⚠️ 더 나쁜 건 **그 라벨이 원래 요청을 만족시킨 것처럼 보이게 했다**는 점이다
    — 블록이 NXT 전용이면 `/krafter` 는 NXT 데이터에 KRX 이름을 붙인 것이고,
    합산이면 두 보드가 같은 걸 두 번 그린 것이다. **두 가설 어느 쪽에서도 두
    보드는 틀리고 한 보드는 맞다** — 미측정 축이 있을 땐 "두 세계 모두에서 옳은
    선택" 을 찾을 것(#255 두 가설이 같은 수치를 내면 단정하지 말 것의 설계판).
    처방: 보드는 거래소를 고르지 않고 **두 창의 합집합**을 쓴다(`kr_session.
    union_*` — 오늘은 NXT 창과 같아 동작이 한 글자도 안 바뀌지만, 원천이 KRX
    창을 늘리면 거기서 조용히 빠지지 않는다). 라벨은 미국 `usprepost` 와 맞추고
    (사용자 "미국처럼"), 무엇을 재고 무엇을 안 쟀는지는 `venue_attribution_note`
    단일 출처가 **보이는 줄**로 말한다(#38·#43·#375).
    ⚠️ 제거는 **양방향**으로 못박을 것 — nav 만 지우면 라우트·워머가 살아 남의
    캐시를 계속 굽는다(§Help/Dashboard "제거 시 해당 줄도 제거" 에 강제 장치가
    없었다). 그리고 그 잔존 검사를 **소스 문자열 그대로** 쓰면 *왜 뺐는지 적은
    주석이 스스로 걸린다*(#59b — 실제로 첫 실행이 내 설명 주석 셋을 물었다).
    ⚠️ 옛 계약(거래소별 캐시 분리 · 공유 스캔 · KRX 전용 문구 · venue 별 락)은
    지우지 말고 **다시 쓸 것**(#222) — 남는 보장은 "스캔은 창당 한 번" ·
    "start() 실패가 보드를 영구 정지시키지 않는다" · "창은 단일 출처" 다.
    ⚠️ 그리고 합집합 가드는 **오늘 데이터로만 재면 눈이 먼다** — KRX ⊂ NXT 라
    `union_window_label()` 을 `window_label("NXT")` 로 바꾸는 뮤테이션이 그대로
    통과한다. 부분집합이 **아닌** 세계(KRX 창을 22:00 까지)를 합성해 태워야
    발화한다(#91c·#291). 같은 이유로 **독스트링에 적은 규약**("충돌하면 pre 가
    이긴다")도 오늘은 조건이 성립하지 않아 우선순위를 뒤집는 뮤테이션이
    통과했다 — 적어 둔 규약은 가드가 있어야 규약이다(#286).
    ⚠️⚠️ **보드를 합치며 옛 라벨 테스트 둘을 다시 쓰다가 축 하나를 떨어뜨렸다**
    — KRX 전용('장전 금지')·NXT 전용 라벨 테스트를 합치니 "패널 제목이 세션을
    따른다" 를 아무도 안 보게 됐고, 라벨을 '장전·장후' 로 **고정하는 뮤테이션이
    통과**했다(실측). 두 테스트를 하나로 합칠 땐 **양쪽이 재던 축을 세어 보고**
    남는 축이 여전히 전부 덮이는지 물을 것(#222 는 "다시 쓴다" 이지 "줄인다"
    가 아니다 · #20·#291).
    ⚠️⚠️ 그리고 **그 자리를 고치는 fix 가 옆 가드를 무력화했다**(독립 리뷰가
    배포 전에 잡았다): 실패 배너 둘째 줄을 '스냅샷 유무' 로 가르자, 빈 픽스처만
    쓰던 '배너가 거래소를 말하지 않는다' 가드가 **`else` 분기만** 보게 되어 행이
    있는 쪽에 'NXT' 를 되돌리는 뮤테이션이 통과했다. 한 줄을 분기로 쪼갤 땐
    **그 줄을 재던 가드가 어느 분기를 타는지** 물을 것 — 분기가 늘면 픽스처도
    늘어야 한다(#343·#91c). 같은 실행에서 **`_run` 의 `global` 이 무가드**임도
    드러났다: 형제 세 테스트가 전부 `_spawn` 을 스텁해 **`_run` 을 한 번도 안
    돌린다**(#20). set→bool 같은 **자료형 변경은 새 요구(`global`)를 만들고**,
    그 요구는 기존 테스트가 안 본다 — 스텁이 target 을 동기로 부르게 해 태울 것.

### 실수 #379

379. **그 창이 열려 있을 때만 가능한 측정을 운영자 손에 남겼다 — 스캔은 이미 그
    창에서 돌고 있었다**(2026-09-17 NXT 전용 창 하한, 사용자 "이것도 해줘"):
    시간외 체결의 거래소는 **필드로는** 못 가르지만(#373b) **창으로는** 갈린다
    — KRX 체결 창은 애프터(16–20)뿐이라 NXT 전용 창(08:00–09:00 · 15:40–16:00)의
    체결은 정의상 NXT 다. 그런데 그 측정을 `kr_board_probe ⑤`(4종목 표본)에만
    두어 **사람이 15:40 에 맞춰 쳐야** 답이 나왔다 — 잘못된 fix 다
    (§Automation-first·#252). 답은 이미 그 창에서 2분 주기로 ~200종목을 도는
    보드 스캔이 주워 담는 것이고(`bot/venue_universe.observe`), 추가 네트워크
    콜은 **0** 이다. 일반화: 측정이 시간 창에 갇혀 있으면 "그 창에서 이미 도는
    작업이 무엇인가"를 먼저 물을 것.
    ⚠️ **'그 창에서 읽었다' 는 '그 창에서 체결됐다' 가 아니다** — 네이버 시간외
    블록이 직전 세션 값을 들고 있으면 어제 16:00~20:00(KRX 일 수 있는) 체결을
    NXT 라 부르게 된다. 그래서 **체결 시각 자체**가 같은 전용 창 안인지를 같은
    술어로 다시 본다. 시각을 못 읽으면 세지 않고 **못 센 수를 말한다**(#54·#82),
    그리고 형식을 재지 않았으므로(`localTradedAt`) **원문 표본**을 같이 적어
    첫 실측이 그 가정을 스스로 반증하게 했다(#109·#165).
    ⚠️ 창을 화면·CLI 에 리터럴로 적으면 표와 갈라지므로 `kr_session.
    exclusive_spans` 가 **표에서 파생**한다(#38·#55) — 거래소를 열거하지 않아
    합성 거래소로 검증된다(#24). 그리고 `total: 0` 은 "아무것도 안 쌓였다"로
    읽히므로 **셀 수 있었을 때만** 싣는다(#54·#34).
    ⚠️ 보드 각주는 **한 글자도 안 고쳤다** — 하한은 '어느 종목이 NXT 에서
    거래되나' 를 말할 뿐 '이 블록이 누구 체결인가' 를 못 푼다. 쓸 수 없는 수를
    화면에 더하면 소음이다(#25·#260) · 잰 만큼만 옮긴다(#375).
    ⚠️⚠️ **독립 리뷰가 배포 전 Blocking 1 · High 4 · Medium 5 · Low 7 을 잡았고,
    Blocking 은 이 모듈이 "막는다"고 스스로 적은 그 유실을 재현했다**: `_load` 가
    **길이 0 파일을 '빈 상태'로** 봐 다음 쓰기가 누적을 통째로 덮었다(실측 4종목
    → 1종목). 길이 0 은 이론이 아니다 — 공용 `_cache_write` 가 `write_text`
    (truncate 후 쓰기)이고 그 창을 읽는 **두 번째 프로세스가 실재**한다(봇 워머 ·
    대시보드 방문). 대응: 원자 교체(tmp→`os.replace`) + 파일 락 + '없음/못읽음/OK'
    갈래(#82) + TTL 로 읽지 않기(만료와 파손을 같은 None 으로 접으면 정상 저장소가
    ❌ 로 오보된다, #260). 일반화: **누적 파일을 쓰는 코드는 "쓰다 만 파일을 읽으면
    어떻게 되나"를 먼저 답할 것** — 그리고 writer 가 하나라는 가정은 프로세스
    목록으로 확인할 것(`_KR_REFRESHING` 같은 모듈 전역은 프로세스 로컬이다).
    ⚠️ 그리고 **표본이 필요한 세계는 하나도 못 센 세계인데 거기서 한 줄도 안
    남겼다** — `ts_sample`·`scans` 를 `if hit:` 안에 둔 탓이다(리뷰 H2). 그 상태로
    화면은 `✅ 0종목 · 스캔 0회` 를 찍어 "쟀는데 없다"로 읽혔다(#54 정면 위반).
    못 센 건의 원문 표본을 갈래별로 남기고, 0종목은 ✅ 가 아니라 ❓ 로 찍는다.
    ⚠️ 뮤테이션 14개 중 **둘이 눈멀어 있었다**(#91 순서대로): (a) naive 시각을
    KST 로 읽는지를 `tzinfo` 로 쟀는데 UTC 로 읽고 환산하는 변형도 tzinfo 는
    KST 라 통과했다 — **결과 시각**을 집어야 잰다 (b) '한 스캔에서 같은 티커는
    한 번' 을 `counted == 1` 로 쟀는데 그건 dict 키라 중복 제거가 없어도 1 이다
    (#291·#373 최적화에 없는 계약을 지어내지 말 것) — 실제로 관측되는 계약
    (안 센 계수를 부풀리지 않는다)으로 다시 썼다.
    ⚠️ 리뷰가 찾은 뮤테이션 **일곱이 전부 통과**했고(내가 돌린 16종과 전부 다르다)
    그중 셋은 "오늘 표로는 발화할 수 없는" 것이었다 — 전용 창을 갖는 거래소가 오늘
    하나뿐이라 가드의 **거래소 절반**이 죽어 있었고(합성 거래소로 태워야 잡힌다,
    #91c·#378), 관측일 상한의 **자르는 방향**은 픽스처가 2일치라 못 쟀으며, 운영
    로그는 통째로 지워도 green 이었다(#20 — `caplog` 로 값을 잰다, #373).
    ⚠️ 그리고 창을 파생시키는 헬퍼를 **같은 커밋에서 만들어 놓고** 프로브의 옛
    리터럴을 안 고쳤다(#38·#55) — 규칙을 세운 커밋이 그 규칙을 자기 파일 안에서
    어기는 것이 이 레포의 반복 패턴이다(#359·#364).
    ⚠️ 그리고 프로브 독스트링의 "운영 캐시를 **읽지도 쓰지도** 않는다" 가 이
    커밋에서 거짓이 됐다(⑤ 가 누적분을 읽는다) — 같은 커밋에서 고쳤다(#55·#286).
    같은 검토에서 `naver_quote` 의 선재 거짓 주석 둘("KR 국내엔 이 필드 없음" ·
    체결시각이 "ET ISO")도 고쳤다 — 이번 변경이 그 필드에 새로 의존하므로.

### 실수 #380

380. **"기다리면 채워진다" 는 진단이 영영 안 채워지는 상태를 가리고 있었다**
    (2026-09-17 대만 한글명, 사용자 "최대한 한글화 한것 맞지? 5번은 넘게 이거
    돌리는듯하네"): 번역이 거부되면(`looks_translated` False) `translate_miss.json`
    에 **프롬프트 지문**과 함께 기록돼 같은 프롬프트로는 다시 묻지 않는다 —
    비용을 유계로 두려고 #348 에서 일부러 그렇게 만든 것이다. 그런데
    `bollinger --why ⑦` 은 갈래와 무관하게 "3시간 빌드의 LLM 번역이 채운다" 고
    적었다(#55). 그래서 사용자는 **기다리면 된다고 믿고 같은 화면을 다섯 번
    넘게 다시 돌렸다**. 사유는 이미 기록돼 있었는데 표시까지 배선하지 않은
    것이다(#123·#129·#189·#228·#292 계열 — 또).
    ⚠️ "왜 아직 한자인가" 는 갈래가 **넷**이고 처방이 전부 다르다(#82):
    거부(영구 — 프롬프트를 고쳐야 한다) / 재시도 예정(프롬프트가 바뀌어 다음
    빌드가 다시 묻는다) / 미시도(기다리면 된다) / **영문 폴백**(통용 한글명이
    없으면 영문이 낫다는 규약대로 — 결함이 아니다). 화면이 넷을 한 통에 담으면
    사용자는 고칠 수 있는 것과 없는 것을 구별할 수 없다.
    ⚠️ 일반화: **사용자가 같은 화면을 반복해 돌리면 다음 패치가 아니라
    가시성이다**(#12) — 그리고 "기다리면 된다" 고 말하는 문장을 쓸 땐 **정말
    그 경로가 다시 도는지** 코드로 확인할 것. 재시도를 막는 캐시·기록이 있으면
    그 문장은 거짓이다.
    ⚠️ 뮤테이션 18종 중 하나가 눈멀었다: 진단이 과금 경로를 여는지를
    `"cache_only=True" in src` 로 쟀는데 **옆 호출이 대신 만족**시켜 한 호출만
    과금으로 바꾸는 변형이 통과했다(#75) — 번역 호출 **전부**가 그 인자를
    받는지 AST 로 본다(이름 열거 금지 #24). 그리고 이 fix 를 설명하는 주석에
    옛 문구가 들어 있어 소스 검사가 **멀쩡한 코드를 틀렸다**고 했다(#59b — 또).
    ⚠️⚠️ **독립 리뷰가 배포 전 Blocking 1 · High 3 · Medium 4 · Low 5 를 잡았고,
    Blocking 은 내가 고친다던 그 거짓말을 한 층 위에서 재현하고 있었다**: 거부
    기록을 쓰는 관문이 **둘**인데(`translate_titles_kr` = 원문 문자열 키 +
    `_TITLE_PROMPT` 지문 · `translate_names_kr` = **티커** 키 + `_NAME_PROMPT`
    지문, 같은 파일에 쓴다) 내 `miss_diag` 는 하나만 봤다. 그래서 (a) 티커 관문에
    막힌 종목을 "아직 안 물었다 — 다음 빌드가 채운다" 로 말하고 (b) 운영자가 그
    관문 프롬프트를 고쳐 **제품은 이미 다시 묻는데** 진단은 "기다려도 안 바뀐다"
    고 했다(#364 그대로). 일반화: **같은 저장소에 쓰는 생산자가 몇인지 세고
    시작할 것** — 키·지문이 다르면 한쪽만 읽는 조회는 구조적으로 눈이 먼다(#38).
    ⚠️ High 도 같은 뿌리였다: 프로브가 화면의 해소 순서(longName 번역 → native
    번역 → 영문 폴백 → 티커 캐시) 중 **longName 을 아예 안 봐서**, 화면이 한글·
    영문으로 보여주는 행을 '한자 잔존' 으로 세고 ❌ 까지 올렸다(#35 — 진단은
    화면이 쓰는 그 경로를). 그리고 새 테스트가 운영 HOME 의 `translate_miss.json`
    을 읽고 **깨진 파일이면 정리본을 썼다** — 루트 conftest 의 캐시 리다이렉트
    목록이 그 파일을 안 덮고 있었다(#30·#312·#344, 그 주석이 "오염을 관측하면
    한 줄 추가할 것" 이라고 적어 둔 그대로 3줄 더했다).
    ⚠️ 리뷰가 찾은 통과 뮤테이션 **열** 중 절반이 "수를 안 집는" 형태였다 —
    계수 소계를 빼는 변형이 **거짓 ✅**(한자 행이 실재하는데 "한자로 남은 종목
    없음")를 만들었고, per-row 출력 루프를 통째로 지워도 green 이었다(⑥ 의 존재
    이유가 '종목별로' 인데). 문자열만 재고 **수를 안 재면** 요약이 조용히
    거짓말한다(#45·#20·#291).

### 실수 #382

382. **진단이 제품과 다른 캐시 파일을 재고 있었다 — 그리고 계수가 '값' 대신
    '갈래'를 세어 영문 11종목을 한글로 찍었다**(2026-09-17 `tw_enrich_probe` VM
    실측): 사용자가 "최대한 한글화 한것 맞지?" 로 돌린 그 한 출력에 셋이 겹쳐 있었다.
    (a) ② `업종 캐시 tw_industry_map.json 184.8시간 전 · 항목 0종목` — 제품 키는
        `_TW_IND_CACHE_KEY = "tw_industry_map_v2"` 다. 프로브는 **바로 위 줄에서
        TTL 을 제품 상수로 import 하면서 이름만 리터럴로 복제**해(#38) v2 rename 을
        못 따라갔고, 같은 실행의 ③(cache-only)은 업종 59/60 을 채우고 있었다 —
        화면은 멀쩡한데 진단만 거짓 ❌ 였다(#35·#53).
    (b) 그 ❌ 문구가 `곧 채워진다` 였다. `map_n == 0` 은 갈래가 여럿(파일 없음 /
        만료 / 살아 있는데 빈 맵 / **파손** / dict아님)이고 처방이 전부 다른데
        하나로 뭉갰다(#82 — 파손은 원천 수정이 아니라 그 파일 삭제다) —
        7.7일째 그대로인 파일에 "곧" 을 약속한 것이라 #380("'기다리면 된다' 는
        정말 그 경로가 다시 도는지 재고 말할 것")의 재발이다.
    (c) ⑥ 요약이 `한글 60 · 영문 0` 인데 목록엔 `KAI WEI TECHNOLOGY`·`Longzhong`·
        `U-CHEM` 등 **11종목이 로마자**였다. 계수를 **갈래**(어느 캐시가 풀었나)로
        세었기 때문이다 — 갈래는 '어디를 고칠지', 값은 '화면에 무엇이 보이나'라
        한 축이 둘을 대신할 수 없다(#45·#34·#91b). 하필 #376 이 "통용 한글명이
        없으면 영문" 이라는 퇴로를 연 직후라, 그 규약이 실제로 얼마나 쓰이는지를
        아무도 못 보고 있었다.
    ⚠️ 형제도 같았다 — `industry_kr_probe` 는 같은 죽은 이름을 **finviz 캐시 dir**
    로 읽어(twse dir 이 아니다) 대만 줄이 **영구히 "캐시 없음"** 이었다(#53·#260).
    한 곳을 고치면 형제를 즉시 grep(#38·#147).
    ⚠️ 그래서 이름 열거가 아니라 **전수 여집합**으로 가드를 걸었다(#24):
    `bot/scripts/**` 가 읽는 캐시 이름 중 제품 모듈 어디에서도 안 쓰이는 것.
    켜자마자 정확히 이 한 건을 잡았고(#87a), `pkey = f"enrich_mcap_{market}.json"`
    처럼 **변수를 거쳐** 만드는 정상 이름을 오보하지 않도록 대입을 따라간다 —
    안 그러면 가드가 시끄러워져 진짜를 가린다(#25·#260). **못 보는 축**: 런타임에
    조립하는 이름과 '맞는 파일을 열고 엉뚱한 키로 조회' 는 이 검사 밖이다(#274).
    ⚠️⚠️ **독립 리뷰가 배포 전 High 2 · Medium 4 · Low 4 를 잡았고, High 둘이
    "이번에 새로 만든 축이 각각 한 겹 얕은" 형태였다**(뮤테이션 4종 생존 실측):
    (a) **새 축에 값 수준 가드가 없었다.** ⑤ 가 의존하게 된 '업종 캐시 나이' 는
        (i) 프로브가 `ind_file = "tw_industry_map.json"` **평문 변수 한 줄**로 죽은
        이름을 되살려도 드리프트 스캔이 조용했고(스캔이 f-string 대입만 따라갔다),
        (ii) 호출부가 **시총 캐시 나이**를 넘겨도 배선 테스트가 kwarg **이름만**
        단언해 전 게이트가 통과했다. 즉 (a) 의 병이 (b) 가 새로 만든 축으로 그대로
        이사한 것이다. 처방은 값 테스트가 아니라 **구조**다(#119) — 나이·상태를
        `ind_cache_probe()` 한 helper 가 내고 판정은 **그 dict 말고 넘길 것이 없게**
        만든다(엉뚱한 값을 넘기는 변형이 표현 불가능해진다). 그리고 스캔은 평문
        대입과 `*.json` 상수를 **위치 무관**으로 모은다 — 이 레포 프로브의 지배적
        관용구는 튜플 상수 + 루프 변수라 호출 자리만 보면 한 이름도 안 보인다(#24).
    (b) **⑥ 계수를 한글 먼저 세면 혼합 값이 한글로 잡힌다.** `looks_translated` 는
        `百達-KY → 바이다-KY` 퇴로 때문에 **한글이 섞인 답을 의도적으로 수락**하므로
        `창루이機電` 같은 캐시 값이 합법이고 화면에 한자가 그대로 뜬다 — 그런데
        요약은 `한자 잔존 0 · ✅` 였다(리뷰 실측). 즉 (c) 가 죽이려던 그 거짓말이
        한 겹 아래 살아 있었다. 분류는 **한자 먼저**이고 혼합은 한자의 부분집합으로
        따로 세어 처방(프롬프트)을 댄다(#82·#45). 그리고 `not stuck` 제거의 전제는
        "value 가 한자다" 까지만 참이었다 — "그래서 계수만으로 ✅ 가 막힌다" 는
        한글-우선 분류에서 거짓이다(#286 지시서가 자기 자신에 대해 사실 아닌 것을
        말한다: docs 가 실제로 그렇게 적고 있었다).
    ⚠️ 나머지: 형제 프로브의 대만 줄은 **행동 테스트가 0건**이라 로더를 finviz dir
    로 되돌리는 변형이 통과했다(가드가 키 절반=import 만 봤다 — 원래 버그는 **dir
    도 키도** 틀린 것이었다, #20) · ③ 은 업종맵에 **읽기 전용이 아니다**(콜드면
    원천을 받아 쓴다) — 그 실행이 채웠는데 "다음 렌더가 받는다" 를 원인으로 적으면
    같은 실행이 반증한 원인이고 그건 `enrich_verdict` **독스트링이 금지한 그
    형태**였다(#55) · `_cached_stale` 은 모든 예외를 삼켜 파손(#331 에서 한 바이트가
    보드 셋을 비웠다)·dict아님·읽기 실패가 전부 같은 `0종목` 으로 보인다(그리고 list
    payload 는 호출부 `.get()` 에서 프로브를 죽인다 — 선재 결함) · 가드 실패 문구가
    **맞는** 리터럴에도 거짓 사유를 댔다(제품이 캐시 키를 모듈 상수로 두면 그 이름이
    제품 집합에 안 들어갔다, #292) · `assert len(calls) == 1` 은 계약이 아니라 개수를
    박은 것이다(required kwarg 가 이미 구조로 강제한다, #19·#67) · ⚠️ 바로 아래
    ✅ 는 '한자에 한정' 이라 문자적으로 참이어도 경고 아래 pass 로 읽힌다(#41).
    ⚠️ 그리고 ✅ 를 막는 조건에 갈래(`stuck`)를 같이 걸었는데 **뮤테이션이
    통과했다** — 거부·대기·미시도 갈래는 `not has_han(nm)` 검사를 먼저 지나
    value 가 정의상 한자라 그 조건이 **도달 불가**였다(#291). 지우고 그 전제를
    생산자를 태워 회귀로 못박았다(전제가 깨지면 그때 다시 넣는다) — 가드는 늘릴
    수록 강해지는 게 아니라 **아무것도 안 재는 가드가 늘어난다**(#373).

### 실수 #383

383. **scratch 스크립트 이름을 세션 간 재사용했더니 `&&` 단축 하나로 옛 뮤테이션
    스크립트가 지금 트리에 돌았다**(2026-09-17 배포 준비 중): `md5sum -c ... && cat >
    /tmp/.../mut2.py <<EOF … EOF` 다음 줄에 `python3 /tmp/.../mut2.py` 를 두었는데,
    앞의 `md5sum -c` 가 (뒤에서 돌던 복원이 끝나기 전이라) 실패해 **`cat` 이 건너뛰어
    졌고** 그 다음 줄은 그대로 실행됐다 — 즉 **이전 세션(#374)의 뮤테이션 스크립트**가
    오늘 트리의 `bot/fred_boards.py` 등을 변형·복원했다. 다행히 그 스크립트가 자기
    백업으로 되돌려 실손은 없었지만, 커밋 직전이었다면 #328(리뷰·뮤테이션이 도는 창에
    커밋)의 재발이다. 규칙 셋: (a) 파괴적 스크립트는 **파일을 쓴 그 명령과 한 체인**
    으로 묶을 것(`cat > f <<EOF … EOF` 와 `python3 f` 를 `&&` 로, #16 의 scratch 판)
    (b) scratch 이름에 **주제+타임스탬프**를 넣어 세션 간 재사용을 구조로 막을 것
    (c) 실행 전 `head -3` 로 그 파일이 **이번에 쓴 것**인지 확인. 그리고 이번에도
    커밋 직전 `md5sum -c` 대조가 방아쇠를 막았다 — #328 이 규율 대신 넣은 그 대조가
    실제로 일했다(#119).
    ⚠️ 같은 배치에서 뮤테이션 하나가 **치환 0건**인데 `45 passed` 라 '생존' 처럼
    보였다(쉘 따옴표 중첩이 앵커를 망가뜨렸다) — 통과·실패 어느 쪽이든 **그 자리를
    실제로 쳤는지** 먼저 볼 것(#267). 지금은 뮤테이터가 치환 건수를 세어 0이면
    '건너뜀' 이라고 스스로 말한다.

### 실수 #384

384. **한쪽 소스가 실패한 부분 맵을 완전본과 같은 파일·같은 TTL 로 24시간 구웠다**
    (2026-09-17 대만 업종, #382 를 배포한 직후 같은 프로브 출력이 드러냈다):
    `fetch_tw_industry_map` 은 上市+上櫃 를 한 dict 로 합쳐 `if out:` 로 쓰는데,
    독스트링이 "두 소스 중 하나만 성공해도 부분 반환(graceful)" 이라 적어 둔
    그대로 **上櫃 가 통째로 없는 맵**이 완전본과 구별 없이 구워졌다. VM 실측:
    캐시 1084종목 = ④ 의 上市 개수와 **정확히 같고** 上櫃 892 는 0 — 그래서
    上櫃 무버 30개가 렌더-세이프(캐시-only) 경로에서 전부 업종 '—' 였고, 이
    맵이 애초에 없애려던 **느린 yfinance 개별조회**가 대신 채우고 있었다
    (#280 부분을 완전본으로 굽지 말 것 · #45 한 파일이 두 모집단을 나른다).
    대응: 소스별 봉투(`{"by": {라벨: rows}, "fetched": …, "tried": …}`)로 나눠
    담고 **실패한 소스만** 15분 뒤 다시 시도한다 — 성공한 쪽은 안 두드리고
    (#61), 받은 적 있는 소스가 실패하면 그 행들을 **버리지 않는다**(#148).
    키를 v3 으로 올려 구워진 부분 맵이 배포 즉시 죽게 했다(#21b).
    ⚠️ **파일 mtime 은 데이터 나이가 아니다** — 실패한 소스의 재시도 시각만
    바뀌어도 파일은 새로 쓰인다. 나이는 소스별 `fetched` 가 말한다(#304·#64).
    ⚠️ **첫 실패에서 아무것도 안 남기면 쿨다운이 영영 안 걸린다** — 옛 `if out:`
    는 재시도 시각조차 기록하지 않아 원천이 죽은 동안 매 렌더가 다시 두드렸다.
    빈 봉투도 쓰되 `empty` 라는 **이름으로** 읽히게 해 통과로 오독되지 않게
    한다(#54). 그리고 만료 맵은 이제 **버리지 않는다** — 상장법인 기본자료는
    "하루 내 사실상 불변" 이라 낡은 값이 빈 값보다 낫고, 낡았다는 사실은
    이름이 말한다(#41 여유로 사실을 덮지 말 것).
    ⚠️ 그리고 ⑤ 판정이 이 상태를 **"맵이 낡았다"** 로 말하고 있었다 — 기다리라는
    뜻이 되는데 실제 처방은 그 소스 수집을 고치는 것이다(#82·#380). 더 나쁜 건
    "화면이 옛 맵을 읽는다" 가 **같은 실행의 ③ 측정과 모순**된 것이다(맵 30/60
    인데 화면은 59/60) — 맵 밖을 무엇이 채웠는지 안 적으면 사용자가 다시
    묻는다(#382b 의 이웃 갈래 · #43). 지금은 부분·낡음을 갈라 말하고 맵 밖을
    채운 경로를 이름으로 댄다.
    ⚠️ 판정을 제품(`industry_cache_state`)에 두고 프로브 둘이 **부르기만** 한다 —
    #382 에서 "이름을 제품 상수에서 만든다" 로 고쳤는데 그건 **이름만** 따라가므로
    payload 모양이 바뀌면 또 갈린다(실제로 같은 날 봉투로 바뀌며 옛 로더는
    `{"by": …}` 를 업종 맵으로 읽었을 것이다, #35·#38·#176).
    ⚠️ 옛 자리의 `stale` 갈래는 **도달 불가**가 됐다(맵이 비면 제품이 `empty` 를
    먼저 준다) — 지우고 만료 안내를 맵이 있는 갈래로 옮겼다(#291).
    ⚠️ 뮤테이션 14종 중 둘이 생존했다: '실패한 소스의 행을 유지한다' 는
    **암묵 동작**이라(그냥 `by[label]` 을 안 건드린다) 그 자리의 `elif` 는
    로그뿐이었고(`caplog` 로 재야 발화, #20·#373), 재읽기 병합의 '더 새 쪽'
    비교는 두 스레드가 **서로 다른 소스**만 가진 픽스처에선 한 번도 안
    태워졌다(같은 소스를 옛 타임스탬프로 든 경쟁자가 필요하다, #91c).
    ⚠️ 배포전 셀프리뷰가 **이 fix 가 새로 만드는 경쟁 조건**을 잡았다 — 렌더는
    요청마다 스레드인데(#110) 두 스레드가 빈 상태에서 출발해 각자 다른 소스만
    받아 오면 나중 쓰기가 앞의 소스를 지운다 = 고치려던 그 부분 맵이 **우리
    손으로** 다시 생긴다. 쓰기 직전에 다시 읽어 소스별로 더 새 쪽을 남긴다
    (#344). 소스를 쪼개는 변경은 "쪼갠 단위가 따로 쓰이면 서로를 덮나"를
    먼저 물을 것.
    ⚠️ **실패도 재시도 시각을 굽기 때문에** 개발기에서 프로브를 한 번 돌리면
    그 쿨다운이 회귀로 샌다 — `TestTwIndustryMapTpexEnglishKeys` 가 원천을
    못 타고 조용히 빈 맵을 받아 **전체 실행에서만** 빨간불이었다(#30·#312·
    #344). conftest 리다이렉트 목록에 한 줄 더했다(그 목록의 주석이 "오염을
    관측하면 한 줄 추가하라" 고 적어 둔 그대로). 쓰기를 늘리는 변경은 "이걸
    쓰는 테스트가 운영 상태를 읽나"를 같이 물을 것.
    ⚠️ 그리고 그 형제 계약을 나는 **못 봤다** — `-k` 로 좁혀 돌렸고 그 선택에
    'Tpex' 가 없었다(#363·#366 선택 실행은 그 선택 밖을 못 본다). 게이트가 잡았다.
    ⚠️⚠️ **독립 리뷰가 High 3 을 잡았고 셋째가 이 fix 의 비용을 뒤집었다**:
    쿨다운을 15분 **고정**으로 두면 원천이 오래 죽었을 때 렌더 경로의 바깥 요청이
    하루 1회(24h TTL)에서 **96회**가 된다 — 한 번에 최대 15초 블로킹이고
    singleflight·백그라운드 워머가 없다(#116 예산 · #110 요청마다 스레드).
    "실패는 짧게만 믿는다"(#303)와 "재시도도 유계여야 한다"(#116)는 **같이**
    지켜야 하는 것이고, 그 둘을 만나게 하는 것이 **지수 백오프**다(15m→30m→1h→
    2h→4h, 상한 6h → 하루 8~9회). 일반화: 캐시 TTL 을 재시도 간격으로 바꾸는
    변경은 "원천이 오래 죽으면 하루 몇 번인가"를 **세고 나서** 값을 정할 것.
    나머지 둘은 **가드가 아무것도 안 재던** 형태다 — 재시도 간격을 그 상수로
    검증해 tautology 였고(#66), `data_age` 의 `max`/`min` 은 두 픽스처가 **같은
    시각**을 써 구별되지 않았다(#91c 픽스처가 충분히 센가).
    ⚠️⚠️ 그리고 뮤테이션 하네스의 **`-x` 가 거짓 '잡힘' 을 만들었다** — 새로 쓴
    AST 가드가 `AttributeError` 로 **항상** 빨간불이었는데, `-x` 가 거기서 멈춰
    모든 뮤테이션이 "1 failed = 잡힘" 으로 보였다(전체 게이트가 잡았다). #267 은
    "통과하면 그 자리를 실제로 쳤는지 보라" 였는데 그 **반대편**도 있다:
    **실패했다고 그 뮤테이션이 잡힌 것은 아니다**. 하네스는 뮤테이션 전에
    베이스라인이 green 인지 먼저 재고(`-x` 를 쓰려면 더더욱), 실패한 테스트
    **이름**이 그 뮤테이션이 겨눈 것인지 볼 것.
    ⚠️ Medium 이하에서 배운 것 셋: (a) `_cache_write` 가 `write_text`(truncate 후
    쓰기)라 **내가 같은 항목에 인용한 #379**("쓰다 만 파일을 읽으면 어떻게 되나")를
    이 파일에선 안 물었다 — tmp+`os.replace` 로 바꿨다 (b) 프로브 ⑤ 가 ② 의
    스냅샷(= ③ 이 갱신하기 **전**)으로 판정해, 같은 실행이 이미 고친 상태를
    결함이라 말할 수 있었다(#114) (c) `_age_label(None)` 이 데이터 나이 자리에서도
    "파일 없음"을 찍었다 — `None` 의 뜻은 재는 대상마다 다르다(#34).
    ⚠️ 그리고 리뷰가 **안 만든 것**으로 남긴 L5("이 사실이 프로브까지만 가고
    화면엔 안 간다")를 사용자가 즉시 만들라고 했다("어 띄워주고") — 즉 **표시
    공백은 기록해 두는 것으로 끝나지 않는다**. `industry_source_note()` 단일
    출처가 문장을 내고 두 TW 부제가 싣는다(#38·#43·#359). 완전본이면 한 글자도
    안 붙이고(#25·#260), 문장은 **우리 맵에 대한 주장**까지만 한다(#375).
    ⚠️ 그 회귀가 첫 판의 실제 결함을 잡았다 — 마지막 시도 시각을 **전 소스의
    최신**으로 적어, 上櫃 가 30분째 못 들어오는데 上市 기준 `0분 전` 이라는
    거짓 안심이 됐다(#45). 빠진 것을 말할 땐 **그것의** 기록을 적을 것.
    ⚠️⚠️ **그 fix 를 `partial` 에만 적용했고, 독립 리뷰가 나머지 셋을 잡았다**
    (뮤테이션 14종 중 **6종 생존** 실측 — 배선은 잡혔고 **문구·계수 축이 뚫려
    있었다**): (a) `stale` 이 실패 기록 0건에도 "갱신이 실패하고 있습니다" 를
    찍었다 — `fails` 를 파싱해 payload 에 실어 놓고 문구가 안 읽었다(#123 계열).
    처방이 정반대인 두 세계(실패 중 / 아직 아무도 안 물어봄)를 한 문장이
    덮었다(#82·#165) (b) 지수 백오프(최대 6h)를 숨겨 "마지막 시도 30분 전" 이
    '곧 된다' 로 읽혔다 — 그리고 시도 기록이 **없는** 소스는 접미사가 통째로
    사라졌다(#43·#54·#380) (c) `stale`·`empty` 는 `data_age`(가장 낡은 소스)와
    `max(tried)`(가장 최근에 시도한 소스)를 나란히 적어 **두 모집단**이었다(#45).
    셋의 뿌리가 하나였다 — 같은 사실("언제 다시 시도하나")을 형제 프로브는
    소스별·백오프 포함으로 적고 화면은 한 숫자로 적어 **규약이 갈려 있었다**.
    `twse_client.retry_note` 하나로 올려 둘이 같이 부른다(#38·#35) — 내가 같은
    커밋의 `_ind_note` 독스트링에 "여기서 다시 쓰면 갈라진다" 고 적어 놓고
    갈라진 자리는 문장이 아니라 **그 하위 사실**이었다(#286).
    ⚠️ 나머지 생존 넷은 전부 **문구·계수 축**이다: 완전본 계약을 순수 함수
    (`== ""`)로만 재고 **부제가 한 글자도 안 얻는다**는 화면 축을 아무도 안
    봤고(그래서 `" · "` 를 항상 붙이는 변형이 통과, #20·#25), `_age_ko` 의
    None 가드를 지우면 `TypeError` 를 `_ind_note` 의 except 가 먹어 **경고가
    통째로 사라지는데**(이 델타가 막으려던 그 침묵) 그 갈래가 무가드였고,
    그 except 의 `log.warning` 도 무가드였다(이 함수는 어느 감사·프로브도
    안 부르므로 **그 한 줄이 유일한 흔적**이다, #12), 파일명은 f-string 바깥
    리터럴이 대신 만족시켰다(#75).
    ⚠️ 그리고 처방은 **읽는 사람이 할 수 있는 것**이어야 한다 — 파손 캐시에
    "그 파일 삭제" 를 적었는데 이 문장을 읽는 사람은 서버 파일을 못 지우는
    대시보드 방문자이고, 실측상 다음 갱신이 그대로 덮어쓴다(청중이 프로브와
    다르다, #82).
    ⚠️ 문서도 둘이 거짓이었다 — docs 표가 완전본 계약을 '✅ 자동' 이라 적었고
    (테스트보다 강한 주장, #286), "부제는 30초 갱신에 따라온다" 는 이 두
    페이지에서 **1시간·장중에만**이다(`live_refresh.SLOW`, #55). 렌더 비용도
    실측해 적었다 — `industry_cache_state` 9.3ms 중 8.4ms 가 이 함수가 안 쓰는
    `_merge_industry_by` 였다(이미 한국어인 값에 47키 prefix 루프를 2,000회).
    값 단위 메모로 없앴다(#61 이 파라미터가 비용의 어느 단계를 줄이나).

### 실수 #387

387. **히스토그램만 주는 보고서가 "이걸 붙여넣으면 고친다" 고 말하고 있었다**
    (2026-09-18 수주잔고 격주 리뷰): 사유·관문 계수만 싣고 원문이 없어 **같은
    보고서**가 범위(#105)·관문(#107)·어휘(#109)·창(#275) 넷을 연달아 오진하게
    만들었다. 네 번 다 처방은 "표본 원문을 같이 찍을 것" 이었는데 정작 보고서
    자체는 안 고쳤다 — `backlog_excerpt` 는 미스 시점에 이미 계산되는데
    `_log_miss` 가 그걸 버렸다(#123 계열: 계산해 두고 표시까지 배선 안 함).
    그래서 보고서를 받을 때마다 운영자가 `--ticker` 를 종목 수만큼 돌려야
    했다(§Automation-first: 운영자 반복명령을 요구하는 fix 는 잘못된 fix).
    규칙: **다음 수를 정하라고 내는 진단에는 그 수를 정할 근거가 같이 실려야
    한다** — 계수는 '무엇이 많은가' 까지만 말한다(#93).
    ⚠️ 발췌를 실을 땐 갈래를 **개수로 자르지 말 것**(예산이 남는데 조용히
    버리고 그 수가 '생략' 계수에 안 잡혀 "전부 봤다" 가 거짓이 된다, #45) ·
    신원에 **관측**(상세)을 넣지 말 것(#18) — 파서를 고치면 폐기된 원문이
    '고칠 유일한 근거' 로 남는다.

**증상** 격주 보고서(`bot.dart_backlog.review_text`, 짝수주 금 16:00 KST)가
`막힌 조회 18건 · 종목 10개` + 관문 히스토그램(`헤더에 기초·수주총액 열 없음
9건` 등)만 싣고 맨 끝에 "이 목록을 Claude 에게 그대로 붙여넣으면 파서를
확장합니다" 라고 적었다. 그 목록으로는 `헤더에 기초·수주총액 열 없음 9건` 이
파서가 이미 지원하는 잔고 단일열형(D형)인지 수주와 무관한 표인지 구별할 수
없었다.

**같은 보고서가 만든 네 번의 오진** #105 는 진단이 파서와 다른 범위를 훑어
지원하는 단위를 '미지원' 이라 말했다. #107 은 진단이 '합계행 5값' 이라 적었지만
실제로는 그 앞 헤더 게이트에서 막혀 검산 코드가 한 번도 안 돌았다. #109 는
`기말`·`기초` 가 DART 원문 어디에나 있어 수주와 무관한 표 8건을 '개선 여지' 로
셌다. #275 는 진단이 캡션을 본문 전체에서 역탐색해 파서가 거부하는 창 밖
캡션을 '미지원단위' 로 셌다. 네 항목 모두 원문 발췌를 같이 찍으라고 끝났는데,
그 문장을 진단 CLI 에만 넣고 보고서 자체에는 안 넣었다.

**고친 것** `_log_miss(..., excerpt=)` 가 발췌를 `ex` 로 400자까지 남기게 했고,
`excerpt_samples()` 단일 선택기를 보고서와 CLI 가 같이 쓰게 했다. 보고서는
`<`/`>`/`&` 를 escape 하고 보낼 메시지 전체를 재는 예산(4,000 u16) 안에서만
실었으며 자른 갈래 수를 적었다. 발췌 없는 줄은 사유별로 셌다 — `시계열이상`
은 `quarterly_infographic` 이 원문 없이 남기므로 "다음 조회부터 붙습니다" 가
거짓이었다. 그리고 `--refill` 이 발췌 없는 줄을 다시 조회해 되메우고 값이
나오면 그 줄을 지우게 했다. 원장은 파서 지문이 바뀌어도 안 비워지므로 지우는
쪽이 없으면 건수가 영영 부풀었다.

**독립 리뷰가 배포 전에 뒤집은 둘** 갈래를 `_EX_SAMPLE_N=6` 으로 조용히
잘랐다 — 실측 10갈래 중 6개만 뜨고 생략 문구가 없었으며 메시지는 1294/4096
으로 여유가 많았다. 갈래가 6을 넘는 건 예외가 아니라 기본값이었다(진단 문구에
캡션 원문과 `{gap}자` 가 박힌다). 그리고 예산을 따로 계산해 두면 그 식의
피연산자(머리말)를 빼는 변형이 안 잡혀 실제로 4,106 u16 가 나갔다. 4096 을
넘기면 텔레그램이 거절하고 그 예외는 `_periodic_backlog_review` 의
`log.exception` 에만 남아 보고서가 화면에서 통째로 사라졌다.

### 실수 #388

388. **허용값을 '어느 키의 것'인지 가리지 않고 배워 남의 목록을 우리 키로
    보냈다**(2026-09-18 거래량 상위 400 · 급등·급락 빈 화면): 원천이 한 응답에서
    `sortType`(리터럴 하나)과 `dividendSortType`(`rate|value`)을 함께 거절했는데
    `allowed_values` 가 **항목 수로만** 겨뤄 남의 목록을 배웠고, 그 값을 보내니
    영원히 400 이었다(#34·#352 의 재발 — 그때는 부분문자열, 여기선 키 무시).
    ⚠️ 키 귀속을 넣자 **옛 봉투가 통째로 () 가 됐다** — 봉투가 두 벌이면 키를
    찾는 자리도 둘이고(구간 머리 / 구간 **안**, #73), 구간 분해가 `·`·문두만
    경계로 봐 사유 접두(`… — 원천: `) 뒤의 **첫 키**도 놓쳤다. 그래서 원천이
    **지목한** 키를 "지목하지 않았습니다" 라고 말했다(#292). 손으로 적은 사유
    픽스처 열둘이 다 놓쳤다 — 접두를 붙이는 함수를 태워야 본다(#155·#20).
    ⚠️ 그리고 `fieldErrors[key]` 의 **첫 사유만** 남기고 나머지를 버리고 있었다
    — 자르기가 길이가 아니라 **인덱스**로 일어난 것이다(#156·#350).
    ⚠️ 급등·급락은 `_get_stocks` 가 일시정지·403·429·구조변경을 `None` 하나로
    뭉개 화면이 "(잠시 후 다시 시도)" 만 적었다 — 형제 위젯은 이미 사유를
    적는다(#82·#43·#38·#335).
    ⚠️ 토큰 경계 가드가 뮤테이션을 **두 번 통과**했다 — `dividendSortType` 은
    대문자 S 라 부분문자열로도 안 겹친다. 접두 형제(`sort`)로 태울 것(#91c).

### 실수 #390

390. **"다음 갱신에 나옵니다" 는 재지 않은 약속이었고 구조도 수렴하지 않았다**
    (2026-09-19 급등·급락·거래량 상위가 이틀째 `❌ 0행`): 폴백이 렌더 예산을 넘기면
    비우고 그 문장을 적었는데 (a) 참인지 **아무도 안 쟀고**(#380) (b) 참이어도 TTL 이
    지나면 **이미 받아 둔 종가를 버려** 또 비었고 (c) 일일 감사는 **매번 콜드
    프로세스**라 정의상 영원히 ❌ 였다(#260). 만료분은 **나이와 함께** 내고 갱신은
    뒤에서(SWR — 상한은 임의값이 아니라 **신선 경로가 받아들이는 기준일**에서 파생,
    #269) · 시도마다 **관측 기록**을 남겨 화면·감사가 약속 대신 사실을 말하게(#86·#82)
    · '예열 중' 은 **유예이지 면죄가 아니다**(#41). 콜드 비용의 대부분이 **캐시 없는
    헬퍼**였다(하루 한 번 바뀌는 값을 갱신마다 다시 받음 — #61·#119. 반쪽 맵은 굽지
    않는다 #280·#384). ⚠️ 누수를 **시간 단언**으로 막으려다 단독 green · 전체 red —
    #128 이 금지한 그것을 #312 를 인용한 같은 커밋에서 냈다(답은 구조다). ⚠️ 거절과
    '받아들여졌는데 빈 것' 은 다른 사실이고, 뭉치면 **가장 결정적인 증거가
    사라진다**(#82·#45·#292).

    실측 기록(2026-09-19):
    - 사용자가 붙인 일일 감사가 `❌ 급등·급락: 0행 … KRX 벌크 수집이 12초를 넘겨
      이번에는 비웠습니다 — 백그라운드가 받는 중이라 다음 갱신에 나옵니다` 였다.
      그 마지막 문장이 이 항목의 이름이 된 그 약속이었다.
    - 콜드 비용의 정체는 `bollinger_board._kis_master_rows` 였다. 공용 헬퍼라
      캐시가 없었고, 이름표(KOSPI·KOSDAQ 마스터 zip, 각 30초 상한)를 시도마다
      새로 받고 있었다. 갱신 주기가 10분이므로 산술상 하루 144번이다
      (⚠️ 이 경로엔 타이밍 계측이 없다 — 실측이 아니라 주기에서 나온
      계산이고, 그렇게 적는다: 재지 않은 것을 단정하지 않는다, #165).
    - 반쪽 맵 위험은 가상이 아니었다. 코스닥 zip 만 실패한 맵을 완전본으로
      구우면 코스닥 전 종목이 12시간 동안 접미사 없는 맨 6자리가 되어
      `/lookup/123456` 이 미국 심볼로 해석됐다.
    - 시간 단언 사고는 이랬다. 누수를 막겠다고 "마지막 쓰기 2회를 봤다" 를
      `finally` 에서 단언했더니 `-k` 로 좁힌 실행은 green 이고 전체 실행만
      red 였다. `#128` 이 그 실패모드를 적어 둔 항목인데, 그걸 인용한 커밋
      안에서 같은 형태를 다시 썼다.
    - VM 프로브 실측은 이랬다. `현행(대조군)`·`sortType 없음`·`파라미터 없음`·
      `category 없음` 넷이 HTTP 400 이었고 본문이 전부 동일했다
      (`sortType: Invalid input: expected "dividend" · dividendSortType:
      Invalid option: expected one of "rate"|"value"`). `dividend 갈래`
      (`sortType=dividend&dividendSortType=rate`)만 400 이 아니었고 0행이었다.
      옛 판정 문구는 그 다섯을 "전부 거절" 로 뭉쳐 적고 있었다.
    - 같은 실행에서 `integratedPriceInfo` 가 본체+시간외 합산임이 확정됐다
      (005930: 15,042,569 + 6,577,404 = 21,619,973, 세 종목 모두 원 단위 일치).
      거래소를 이름으로 가르는 필드는 그 응답에 없었다.

### 실수 #391

391. **기계 상세를 사용자 화면에 그대로 실었다 — 그리고 첫 fix 가 형제 가드를
    깨뜨렸다**(2026-09-19 급등·급락 부제에 zod 원문, 사용자 "굳이 대시보드에 나올
    필요가 없는 정보야"): 사유 한 줄은 **청중이 둘**이다(#45) — 운영자는 원문까지
    봐야 고칠 자리를 알고(#82·#109) 방문자는 "무엇으로 대체했고 기준일이 언제인가"면
    충분하다. 값은 그대로 두고 **화면만** 줄이되 **갈래 이름은 남긴다**(#43).
    ⚠️ 섞인 문자열은 **되가를 수 없다** — 절 구분자로 잘라내려다 원천 본문이 그
    글자를 담아 실패했고, 표본에서 지우자 그 경계로 키를 귀속시키던 #388 이
    깨졌다(실측). 잘라낼 자리는 surgery 가 아니라 **조립에서** 만든다(기계 상세를
    꼬리로, 회귀가 강제 — #119). ⚠️ 판정이 읽는 **생산부가 둘**이면 한쪽만 읽는
    가드는 실물을 못 본다(감사가 `HTTP 400 (12ms)` 를 '못 닿음' 으로, #38·#292).
    ⚠️ 못 고칠 ❌ 를 막으려던 유예가 **고칠 수 있는 것**을 가렸다(#41·#260 을 거꾸로).
    ⚠️ 회귀가 심는 임시 파일이 커밋에 실려 fresh checkout 이 빨간불 — 규율이 아니라
    `.gitignore` 로 막는다(#119·#328).

    무엇이 잘못됐나(전문):
    - 화면 문구가 `네이버 목록을 못 받아 KRX 벌크로 대체 — 원천이 HTTP 400 —
      원천: sortType: Invalid input: expected "dividend" · dividendSortType:
      Invalid option: expected one of "rate"|"value" (invalid_value,…)` 였다.
      앞 절은 사용자에게 필요한 사실이었고 뒤 절은 운영자용 원문이었다.
    - 첫 시도는 `_sanitize` 에서 표본의 `·` 를 `;` 로 바꾼 것이었다. `make test`
      가 5건을 잡았다. `naver_sector_client.allowed_values`(#388 이 만든 키
      귀속)가 바로 그 `·` 를 필드 경계로 쓰고 있었다. 그대로 배포했으면 #388 이
      고친 버그가 되살아났다.
    - 두 클라이언트가 조립 순서까지 갈려 있었다. 급등·급락은 사람 문장 뒤에,
      거래량 상위는 맨 앞에 기계 상세를 두고 있었다. `naver_diag.compose_reason`
      한 곳으로 모았고 `machine_detail_at` 으로 꼬리 계약을 쟀다.
    - 갈래까지 지우면 #82 를 거스르므로 `screen_gloss` 를 두었다. 400·422 는
      "원천이 우리 요청을 거절했습니다", 403 은 "원천이 우리 접근을 막았습니다",
      429 는 "원천 요청 한도를 넘었습니다" 로 갈래만 남겼다.

    독립 리뷰가 배포 전에 잡은 것(Blocking 1 · High 5 · Medium 8 · Low 6):
    - B1. `tests/_dupscan_probe_tmp.py` 가 커밋에 실려 있었다. 그 파일은
      `TestShadowedTopLevelDefs20260906` 이 실행 중에만 심고 `finally` 에서
      지우던 프로브였고, 그 창에 `git add` 가 겹쳤다. 리뷰가 fresh checkout 으로
      재 보니 첫 `make test` 가 중복 정의로 빨간불이었다. 그 실행이 tracked
      파일을 지워 워킹트리가 더러워졌다. `.gitignore` 에 `tests/_*_tmp.py` 를
      넣어 스테이징 자체를 막았다.
    - H1. 감사의 `endpoint_verdict` 는 `naver_diag.status_from` 으로 갈래를
      갈랐는데 그 정규식이 `원천이 HTTP (\d{3})` 였다. 감사가 받던 detail 은
      `source_health._naver_domestic` 이 만든 `HTTP 400 (12ms)` 라 한 번도 안
      읽혔다. 실물 400 이 도달 실패로 찍혔고 운영자가 갈 곳이 반대가 됐다.
      그리고 ⏸ 갈래는 그
      센티널을 아무도 만들지 않아 도달 불가였다. `_endpoint` 가 `naver_paused()`
      를 먼저 보게 고쳐 발화 경로를 줬고, 일시정지 중 원천을 두드리던 것도 같이
      멈췄다.
    - H2. SWR 경로가 `_kick()` 뒤에 `attempt_record()` 를 읽어 킥이 띄운 스레드의
      `started` 덮어쓰기와 경합했다. 리뷰 실측 20회 중 5회에서 직전 실패 사유가
      "받는 중" 에 가려졌다. 콜드 경로는 이미 제출 전에 읽고 있었다.
    - H3. 만료 경로가 `old["memo"]` 를 버렸다. 신선 경로는 그대로 내보내던
      경고였다. KIS 마스터가 0종목이라 티커가 맨 6자리가 된 배치가 경고 없이
      최대 `max_back` 일 재서빙됐다.
    - H4. 감사의 예열 유예가 자기 실행이 띄운 예열에도 적용됐다. `_WARM_MAX` 가
      정의상 발화할 수 없었다. 두 보드가 영구히 비어도 경고 표시와 rc=0 이라
      `audit_sweep.report_text` 가 빈 문자열을 냈고 일일 결산이 침묵했다.
      `_warming(since)` 로 이 실행 시작 이후에 시작된 것은 면죄에서 뺐다.
    - H5. `_kick` 의 `_bg` 를 어떤 테스트도 실행하지 않았다. 전부 `Thread` 스텁의
      `start()` 가 아무것도 안 했다. 그래서 `_guarded` 를 아예 안 부르는 변형,
      `write=False` 로 부르는 변형, 락을 `_guarded` 전에 푸는 변형이 전부
      통과했다.
    - M1. `stale_note` 의 상대 시각이 페이지 세션 캐시에 그대로 구워졌다. 몇
      시간 뒤에도 `11분 전에 받았습니다` 라고 적었다. 절대 시각으로 바꿨다.
    - M2. 성공 기록의 캐시 쓰기 진단과 시도 행 수가 행이 실린 화면에 붙었다.
    - M3. `_guarded` 의 `try` 가 호출까지 감쌌다. `fn` 안의 지연 import 가
      ImportError 를 내면 `_run_attempt` 를 한 번 더 돌려 바깥 원천을 두 번
      쳤다. 리뷰 실측이 `fetch attempts: 2` 였다. 독스트링은 그걸 막는다고
      적고 있었다.
    - M4. 킥에 백오프가 없어 죽은 KRX/KIS 를 렌더 주기로 계속 두드렸다.
      `retry_wait` 로 1분에서 1시간까지 지수 백오프를 걸었다.
    - M5~M8. 판정 분기 순서, `_volume` 의 warming 배선, `_stale_ok` 네 가드,
      이름표 캐시 읽기 쪽의 빈 맵 거부, 예외 경로의 기록, singleflight 키의
      `max_back` 이 전부 무가드였다.
    - L1·L2. 프로브에 도달 불가 분기가 있었다. 일반 분기가 `served_empty` 를
      버려 거절당하지 않은 모양이 있다는 사실을 빼먹었다.
    - L5·L6. "콜드 비용의 대부분" 과 "하루 144번" 은 계측이 아니라 주기에서 나온
      계산이었다. 예산 테스트에 벽시계 단언 하나가 남아 있었는데 독스트링은
      시간 단언을 구조로 바꿨다고만 적고 있었다.

    남은 미측정(#274) — 이 라운드에서 안 잰 축을 적어 둔다:
    - `screen_gloss` 가 모르는 모양에서는 원문을 그대로 냈다. 폴백이 없는 보드에
      새 갈래가 생기면 그때 화면에 원문이 실릴 수 있었다. 침묵보다 낫다고
      판단했고, 그런 갈래를 실제로 본 적은 없었다.
    - `_kick` 의 `stuck` 판정은 기록이 시작과 미완료를 말할 때만 섰다. 기록 없이
      락만 잡혀 있던 경우는 관측한 사실만 적게 뒀다.

### 실수 #392

392. **대조군이 시험 대상과 같은 값이었다 — "이미 동작을 증명한 호출" 이라 적은
    것이 그날 죽은 바로 그 값이다**(2026-09-19 "신고가 신저가는 네이버에서
    가져오는데 왜 이 두개는 못가져오는거야?"): 대조군이 시험 대상과 같으면
    '못 닿는다' 와 '이 값만 거절당한다' 가 같은 화면이 된다(#143·#91b) — 그래서
    프로브가 "새 주소를 찾아라" 를 냈는데 같은 주소가 52주 값으로는 행을 주고
    있었다(#292·#165).
    ⚠️ 두 설명이 같은 관측을 내면 단정 말고 **가르는 관측**을 만들 것(#255·#12).
    ⚠️ 반증이 **레포 안에 이미 있었다** — 있는 반증을 한 화면에 안 놓은
    것이다(#51·#150).
    ⚠️ 대조군 값은 **제품이 실제로 보내는 것**에서 파생시킬 것 — 리터럴을 두 군데
    적으면 갈린다(#38). 회귀가 수집기를 태워 URL 로 잰다(#20·#66).
    ⚠️ "행이 온다" 와 "이 두 보드가 **쓸 수 있다**" 는 다른 사실이다(#34). 대상이
    거절당한 실행에 rc=0 을 내면 "이상 없음" 으로 읽힌다(#54·#41).
    ⚠️ 같은 병이 **무인 경로**에 남아 있었다 — 일일 감사가 부르는 도달성 점검
    (`source_health._naver_domestic`)이 여전히 죽은 값을 찔렀다(#260). 그리고
    대상 사유를 `bool` 로 접으면 타임아웃·429·일시정지가 "이 값만 거절당한다"
    로 찍힌다 — 3-상태로 갈랐다(#82·#279).

    무엇이 잘못됐나(전문):
    - 세 보드가 같은 주소(`front-api/domestic/stock/list`)·같은 함수를 쓰고
      `sortType` 만 달랐다. /kr52 는 `high52week`, 급등·급락은 `up`, 거래량
      상위는 배운 키였다. 프로브 ① 의 대조군은 `up` 이었고, 그건 2026-09-18 에
      죽은 바로 그 값이었다.
    - 그래서 ① 이 400 을 받으면 "아래 0건은 판정 불가" 로 끝났고, ①-b 는
      "이 주소의 `sortType` 이 배당 한 갈래로 좁혀졌다 — 다음 측정은 새 주소를
      읽는 것" 을 냈다. 같은 주소가 52주 값으로 행을 주고 있다는 사실이 출력
      어디에도 없었다.
    - #389 의 추론("값마다 다른 사유가 안 오면 거절 대상은 그 값이 아니다")이
      그 대조군 위에 서 있었다. `up` 과 미끼가 같은 400 을 받는 것은 둘 다 이제
      무효값인 경우에도 똑같이 일어날 수 있는 일이었다. 두 설명이 같은 관측을
      냈는데 가르는 관측이 없었다.
    - 반증은 레포 안에 이미 있었다. `kr_volume_client.learn_fail_reason` 이
      "같은 주소가 다른 `sortType` 값으로는 행을 주므로 이 응답은 그 키의 스키마
      전체가 아니다" 라고 적어 두었다. 한 화면에 나란히 놓인 적이 없었다.
    - 고친 것은 넷이었다. ① 대조군을 `high52week`(= /kr52 가 보내는 값)로 바꾸고
      시험 대상 `up` 을 그 옆에 나란히 찍었다. `control_verdict` 순수 함수가
      갈래 넷(둘 다 행 / 대조군만 행 / 대상만 행 / 둘 다 0행)을 이름으로 말하게
      했다.
      ①-b `_SHAPES` 에 대조군 갈래를 넣어 원문이 같이 찍히게 했다. 시험 대상
      라벨 `현행(대조군)` 은 거짓이라 `현행(급등·급락)` 으로 바꿨다.
    - `shape_verdict` 는 "행이 온다" 를 "배선하면 된다" 로 옮기고 있었다. 52주·
      배당 갈래는 행을 줘도 급등·급락을 못 만드는데 둘 다 `ok` 에 담겼다.
      쓸 수 있는 갈래만 남기고, 대조군이 살아 있으면 "주소는 살아 있고 값 집합만
      좁혀졌다" 를 내게 했다.
    - 배선도 갈려 있었다. 대조군이 살아 있고 시험 대상만 거절당한 실행에서
      ①-b 가 건너뛰어졌고 rc 는 0 이었다. `_SUBJECT_OK` 를 ① 에서 재서 두 자리에
      실었고, 실행마다 초기화하게 했다.
    - 대조군 값이 제품과 갈리지 않게 회귀가 `fetch_kr_highlow` 를 태워 URL 에
      `sortType=high52week` 가 실리는지 보게 했다. 뮤테이션 9종이 전부 잡혔다.

    독립 리뷰가 배포 전에 잡은 것(5건 · 전부 실행으로 재현):
    - F1. `_section_control` 이 시험 대상의 사유(`sw`)를 재 놓고 버렸다.
      `control_verdict` 가 `bool` 만 받아서 타임아웃·429·일시정지가 "급등·급락이
      쓰는 값만 거절당합니다" 로 찍혔고 `main()` 이 rc=1 을 냈다. 독스트링이
      말한 `_SUBJECT_OK = None`("못 쟀다") 상태는 도달 불가였다. 형제
      `kr_boards_audit.endpoint_verdict` 는 이미 `REQUEST_SHAPE_4XX`·`PAUSED`
      로 갈래를 갈랐는데 프로브만 안 그랬다. `subject_state` 로 3-상태를
      만들었고, 일시정지면 ①-b 를 건너뛰고 rc 도 0 으로 뒀다.
    - F2. 무인 일일 감사가 부르는 `source_health._naver_domestic` 이 여전히
      `?sortType=up` 을 찔렀다. 프로브의 옛 대조군과 같은 결함이 사람이 안 보는
      경로에 남아 있었고, 매일 "주소가 거절한다" 를 내면서 같은 주소가 52주
      값으로 행을 주고 있었다. 정렬 키를 `naver_ranking_client` 단일 출처
      (`KR_HIGHLOW_SORT` 등)로 올리고 점검이 그걸 쓰게 했다. detail 에 어느
      값으로 쟀는지도 적었다.
    - F3. `usable` 이 2항목 denylist 라 `sortType 없음`·`파라미터 없음` 이
      "그 모양으로 배선하면 됩니다" 로 샜다. 정렬을 안 지정한 응답의 순서는
      우리가 잰 적이 없었다. `usable_labels()` 가 `_SHAPES` 에서
      파생하게 했고, 순서 미측정 갈래는 그렇게 말하게 했다.
    - F4. 대조군 생존 갈래가 사유도 행 수도 안 읽고 "나머지는 거절당했습니다"
      를 적었다. 타임아웃난 대상과 5행을 준 `dividend 갈래` 가 있으면 두 절이
      모두 거짓이었다. 거절·행·그 밖을 갈래로 나눠 사실만 적게 했다.
    - F5. 내 테스트가 `v.split("거절:")[1].split(")")[0]` 로 잘라 `52주
      갈래(대조군)` 안의 `)` 에서 끊겼다. 그래서 #292 가드가 `' 52주 갈래(대조군'`
      만 보고 있었고 `rejected=[전 라벨]` 뮤테이션도 통과했다. 거절 목록 전체를
      값으로 못박았다. 뮤테이션 11종이 전부 잡혔다.


### 실수 #393

393. **픽스처에 실재 식별자를 쓰면 그 라벨은 레포 안에서 사실이 된다 — 그리고
    나는 그 위에 없는 수수께끼를 세웠다**(2026-09-19 코스나인): 정리매매 뱃지
    픽스처에 `289080 = 코스나인` 이라 적었는데 실측은 **082660** 이었다. 안 잰
    라벨이 코드에 들어가면 다음 사람이 사실로 읽고, 나 자신도 되읽는다(#19 내
    픽스처를 내가 근거로 쓰는 것). 실제로 프로브 8종목에 `289080` 이 없자
    "코스나인은 정리매매가 아닌데 왜 -50%인가"를 **남은 질문으로 보고**했다 —
    셋 다 정리매매였고 그런 질문은 없었다. 단정을 피한 것(#165)이 오보는 막았지만
    **한 라운드를 없는 문제에 썼다**. 실재 식별자를 픽스처에 쓸 땐 잰 값만 쓰고,
    못 쟀으면 합성 코드를 쓸 것.
    ⚠️ 같은 실행이 내 **주석도 반증**했다: "갈래별 소계 합 = 총계" 라고 적었는데
    한 종목이 여러 갈래를 가져(정리매매는 대개 관리종목·거래정지) `8+119+183=310`
    vs 총계 `220` 이었다(#55·#286 — 코드 구조가 이미 dict 라 중복이 정의상 가능했다).
    나란히 놓인 수가 안 맞으면 사용자는 우리 버그로 읽으므로 **중복이라는 사실을
    화면이 적게** 했다(#33·#45).

### 실수 #394

**갱신자가 없는 곳의 TTL 은 신선도 가드가 아니라 삭제 타이머다**(2026-09-19
장전·장후 보드가 토요일에 빈칸): 저장분을 `ttl=86400` 으로 읽는데 이 보드는
**창 밖에서 재스캔을 아예 안 한다** — mtime 이 마지막 창에 얼어붙어 24h 뒤
죽고 **주말·연휴가 정의상 빈칸**이 된다(실측: 금 19:52 집계 → 토 19:52 폐기).
형제(movers·jp_stop)는 창 밖에서도 kick 해 같은 TTL 인데 구멍이 없다 —
범인은 **"재스캔 안 함 + TTL" 조합**이다. TTL 을 붙일 땐 "이 캐시를 **누가**
다시 쓰나 · 그가 안 도는 구간이 있나"를 먼저 물을 것(#171·#21b·#348·#384).
낡은 값이 빈 값보다 낫고 낡았다는 사실은 **보이는 줄**이 말한다(#41·#43).
⚠️ 라벨이 없던 이유는 **판정 함수 이름**이다 — `_prepost_fresh` 가 창 밖을
True 로 돌려줬는데 그 뜻은 "재스캔 불필요"지 "최신"이 아니다(#34).
⚠️ 나이를 **먼저 재고** 내용을 읽을 것 — 반대면 낡은 내용에 새 나이가 붙는다(#160).
⚠️ 문구는 두 화면이 단일 출처(#38·#147)이고 **우리 스냅샷에 대한 주장**이다(#375).
⚠️ 저장분이 **아예 없는 것**과 낡은 것은 다른 사실이다(#82).
⚠️ 같은 파일의 **상태 캐시**도 같은 조합이었다 — 첫 fix 가 그걸 놓쳐 실패
사실이 24h 뒤 사라지고 '다음 창에서 자동 갱신'이 지킬 수 없는 약속이 됐다(#380).


사용자는 토요일 22:5x KST 에 `/krprepost` 를 열고 "장전장후 시간대가 아니라면
가장 최종데이터를 그대로 남겨줘. 무슨 말인지 이해하지? 한국장전장후야. 지금
한국시간으로 토요일이니 금요일 장후데이터가 되겠지 현재기준으로는." 이라고
적었다. 화면에는 표 대신 `데이터가 없습니다` 안내와 창 시각만 떠 있었다.

원인을 코드로 읽어 단정하지 않고 먼저 재현했다. 금요일 19:52 집계 스냅샷을
27시간 전 mtime 으로 놓고 창 밖에서 `fetch_kr_prepost_movers()` 를 부르니
`up=0 down=0 ts=''` 였다. `_cached(_KR_PREPOST_CACHE, ttl=86400)` 이 금
19:52 + 24h = 토 19:52 에 그 파일을 만료시켰고, 사용자는 그 3시간 뒤에 본
것이었다.

`ttl=86400` 은 이 레포에 20곳 넘게 있는데 처음엔 그중 **둘**(저장분 리더)만
이렇게 됐다고 적었다. 배포 전 독립 리뷰가 **같은 파일의 상태 리더 둘**
(`prepost_status`·`kr_prepost_status`)도 같은 조합임을 짚었다 — 상태 도장은
`_compute_*` 안에서만 쓰였고 그건 창 안에서만 돌았다. 그래서 24h 뒤엔 실패
도장까지 사라져 파이프라인이 깨진 채 보드가 건강해 보였고, 이 커밋이 새로
붙인 "다음 창에서 자동 갱신됩니다"가 **지킬 수 없는 약속**이 됐다(#380).
넷 다 `_STORED_FOREVER` 로 고쳤다. 대신 `running` 도장은 나이로 만료시키게
했다(`scan_state`, 문턱은 재발동 백오프와 같은 값) — 스캔이 중간에 죽으면 그
도장이 영원히 '진행 중'이라고 말하는 문제를 리뷰가 같이 짚었다(#25). 형제
`finviz_client.fetch_us_movers` 와 `jp_stop.fetch_jp_stop` 은 창 밖에서도
`_kick*` 을 걸어 mtime 이 계속 갱신됐고, prepost 둘만 `if not in_win: pass`
로 재스캔을 아예 멈춰 mtime 이 마지막 창에 얼어붙었다. 그래서 같은 TTL 값이
한쪽에서만 삭제 타이머가 됐다. `ttl=86400` 전수를 손대는 것은 요청 범위 밖이라
건드리지 않았다.

고친 것을 순서대로 적었다.

- `_STORED_FOREVER = float("inf")` 를 두고 두 fetcher 가 저장분을 그 값으로
  읽게 했다. 회귀가 `_cached(ttl=)` 이 그 상수인지를 AST 로 보고, 연휴를
  흉내낸 7일 된 스냅샷도 서빙되는지를 값으로 쟀다.
- `_prepost_fresh`·`_kr_prepost_fresh` 를 `_prepost_live`·`_kr_prepost_live`
  로 갈랐다. 옛 함수는 창 밖을 True 로 돌려줬는데 그 True 의 뜻은 "재스캔할
  필요 없음" 이었지 "최신" 이 아니었고, 이름이 '신선' 이라 화면에서 최신으로
  읽혀 저장분에 아무 라벨도 안 붙었다. 새 함수는 창 안이면서 TTL 안일 때만
  True 였고, 재스캔 여부는 호출부가 `in_win` 으로 따로 봤다. 나이를 못
  재면(`age_sec is None`) 라이브라고 주장하지 않게 했다.
- payload 에 `stale`·`stale_min`·`in_window` 를 실었다. 키 이름은 형제
  위젯(`marketcap_client`·`naver_sector_client`·대시보드 TW 업종)이 쓰던 것을
  그대로 가져왔다.
- `prepost_client.stored_note(data, window)` 를 두어 US·KR 두 화면이 같은
  문구를 쓰게 했다. 나이 라벨은 `naver_diag.stale_label` 을 그대로 썼고,
  `in_window` 로 사유를 갈랐으며, 창 안일 때는 '다음 창' 꼬리를 안 붙였다.
  ⚠️ 대체됨 2026-09-20 — 사용자 요청으로 평상시 줄이 사라지고 실패 갈래만
  남았고 '왜 저장분인가' 사유 문구도 같이 사라졌다. 현행 동작은 아래
  §실수 #395 에 적었다.
- '데이터가 없습니다' 화면에 저장분조차 없다는 사실을 적었다.

순서 함정이 하나 있었다. `cache_age_sec` 를 `_cached` 뒤에 부르면 읽는 사이
백그라운드 재집계가 끼었을 때 낡은 내용에 새 나이가 붙어 라이브로 기울 수
있었고, 그건 고치려던 그 무라벨 상태였다. 나이를 먼저 재도록 순서를 바꾸자
반대로 저장분 쪽으로 안전하게 틀렸다.

화면에는 `💾 저장분 — 2026-09-18 19:52 집계 · 27시간 전 · 지금은 장전·장후
창 밖이라 마지막 집계를 그대로 보여줍니다` 와 다음 창 시각을 적은 꼬리가
한 줄로 실렸다. ⚠️ 대체됨 2026-09-20 — 그 줄이 부제와 같은 말을 한다는 사용자
지적으로 평상시엔 안 나가게 좁혀졌고, 현행 출력은 아래 §실수 #395 에 적었다.

검증은 재현 테스트를 먼저 쓰고 고치는 순서로 했다. 새 회귀 14건이 green
이었고 옛 코드에서 13건이 빨간불이었다. 뮤테이션 10종(만료 24h 되살리기 ·
stale 상수화 · stale_min 을 늘 None · 두 렌더의 저장분 줄 제거 · '다음 창'
꼬리 무조건 · 나이 미측정을 라이브로 · 꼬리 반환에서 라벨 떼기 · '저장분도
없습니다' 제거 · 창밖 사유 제거)이 전부 잡혔고, 베이스라인 green 확인과 치환
1건 단언과 md5 복원 확인을 같이 했다.

화면 단언에서 한 번 헛짚었다. 페이지 전체에서 `저장분` 을 찾으면 shell 의
`live_refresh` JS 주석(#360a 가 남긴 것)이 대신 만족시켰다. 단언을
`<div class="sm-note">` 칸 하나만 잘라서 보도록 고쳤다.

못 보는 축을 두 가지 적었다. 스냅샷이 몇 세션 뒤처졌는지는 재지 않았는데,
달력 기반 세션 격차 판정이 장전 창에서 상시 경고가 될 위험이 있어 넣지
않았다. 그리고 `ttl=86400` 을 쓰는 다른 20여 곳은 창 밖에서도 kick 하므로
같은 구멍이 없다고 보고 그대로 두었다.

### 실수 #395

**부제가 이미 말하는 사실을 본문에 또 적으면 정보가 아니라 소음이다**
(2026-09-20 장전·장후 저장분 줄, 사용자 "이 코멘트는 대시보드에 없어도 될것
같아. 당연한거니까"): #394 를 고치며 부제에 `💾 저장분(28시간 전) · 실시간
아님 · <창> · <기준시각>` 을 넣고 **본문에 같은 사실을 한 줄 더** 적었다 —
'왜 저장분인가'(창 밖이라)도 부제의 창 표기가 답한다. 줄을 더할 땐 **어느
칸이 이 사실을 이미 말하나**를 먼저 셀 것(#45 같은 모집단 · #25).
⚠️ 그렇다고 지우면 **같이 사라지는 갈래**가 있었다 — 실패 사실은 부제의
어느 칸도 말하지 않고, US 는 실패 배너가 `building` 분기 안이라 표가
있으면 도달 불가다. 지우지 말고 **좁힐 것**(#222).
⚠️ 음수 나이 가드는 **동어반복**이었다 — 원인은 빈 문자열이 아니라
`split("집계")[-1]` 이 꼬리의 '마지막 **집계** 시도' 를 집은 것이라 **base
에서도** 통과했다. 잰 자리가 틀린 가드는 줄을 되살려도 안 고쳐진다 —
**절을 잘라서** 볼 것(#55·#75·#91b·#291).
⚠️ 같은 화면 두 줄 위 배너가 `자동 재집계됩니다` 였다 — 회귀가 `자동 갱신`
을 금지해 놓고 **형제 표면의 동의어**는 아무도 안 봤다(#38·#147).
⚠️ 재작성이 축을 떨어뜨렸다 — 부정 단언으로 바꾸며 KR 의 창 인자·렌더 배선
둘이 무가드가 됐다(base 에선 잡혔다). #222 는 '다시 쓴다' 이지 '줄인다' 가
아니다(#378·#20·#313).


사용자가 `/krprepost` 캡처와 함께 그 한 줄을 그대로 붙여 놓고 "이 코멘트는
대시보드에 없어도 될것 같아. 당연한거니까" 라고 적었다. 그 줄은 전날 #394 가
붙인 것이었고, 같은 화면 부제가 이미 `💾 저장분(28시간 전) · 실시간 아님 ·
<창> · 2026-09-18 19:54 기준` 을 말하고 있었다.

통째로 지우지 않고 좁혔다. `stored_note` 는 `scan_state(status) != "failed"`
면 빈 문자열을 돌려주고, 실패 갈래에서만 한 줄을 냈다. 그 갈래를 남긴 근거는
둘이었다. 실패 사실은 부제의 어느 칸도 말하지 않았고, US 는 실패 배너가
`building` 분기 안이라 표가 있으면 도달할 수 없었다. 독립 리뷰가 그 두 번째
근거를 코드 추적과 렌더 둘로 확인해 줬다 — 행이 있으면 `최근 산출 실패` 가
html 에 없었고 행이 없을 때만 떴다.

꼬리 문구도 같이 바꿨다. `다음 창(…)에서 자동 갱신됩니다` 는 실패한 마당에
지킬 수 없는 약속이라(#380) `다시 시도합니다` 로 적었고, 시점은 창 판정이
있을 때만 적었다. 창 안이면 '이번 창', 창 밖이면 '다음 창(<창>)', 판정을 못
받았으면 아무 시점도 적지 않았다.

배포 전 독립 리뷰가 Blocking 0 · High 2 · Medium 4 · Low 4 를 냈고 전부
반영했다.

음수 나이 가드가 첫 High 였다. 내가 CLAUDE.md 와 docs 에 "빈 문자열이라
동어반복이 됐고 실패 갈래로 태워 되살렸다" 고 적었는데, 리뷰가 `-120분 전`
을 실제로 넣어 보니 고친 뒤에도 통과했다. 원인은 빈 문자열이 아니라
`note.split("집계")[-1]` 이었다 — 새 꼬리 `마지막 **집계** 시도가` 가 "집계"
를 품어 `[-1]` 이 실패 문장이 되고 나이는 `[1]` 에 살았다. 옛 사유 문구
`마지막 **집계**를 그대로` 도 같은 글자를 품었으므로 base 에서도 통과했고,
줄을 비우지 않게 만든 것으로는 고쳐지지 않았다. 나이 절 하나를
(`split(" 집계 · ")[1].split(".")[0]`) 잘라 보도록 고쳤다.

둘째 High 는 재작성이 떨어뜨린 축이었다. 옛 KR 페이지 테스트의
`assert "다음 창(" in hit[0]` 은 주석이 적은 그대로 창 인자 배선을 화면에서
재고 있었는데, 본문 줄이 없다는 부정 단언으로 다시 쓰면서 그 축이 사라졌다.
리뷰가 뮤테이션 둘을 돌려 확인했다 — 호출부에서 `win` 인자를 떼도, 호출은
남기고 `if False:` 로 결과를 버려도 46건이 전부 green 이었고 base 에서는 둘
다 잡혔다. KR 실패+행 경로를 렌더하는 E2E 를 새로 두어 두 축을 한꺼번에
복구했고, 형제 US 테스트에도 같은 단언을 더했다.

Medium 에서 가장 아팠던 것은 배너였다. KR 은 실패 배너가 `not up and not
down` 밖이라 행이 있어도 떴고, 그 배너가 `{창} 창에서 자동 재집계됩니다` 라고
적고 있었다. 새 테스트가 저장분 줄에서는 `자동 갱신` 을 두 곳에서 막아
놓고, 같은 화면 두 줄 위의 동의어는 아무도 안 봤다. 두 줄이 같은
함수에서 나오게 `retry_clause(in_window, window)` 를 단일 출처로 두었다.

낮은 등급에서는 낡은 독스트링 한 줄과 `window` 가 빈 경우의 빈 괄호, 그리고
US 부제의 기준시각 무가드를 고쳤다. `docs/tests.md` 의 '못 보는 축' 문단은
보상 신호를 "부제 나이 라벨과 `failed` 배너 둘" 이라 적고 있었는데 US 에서는
배너가 도달 불가라 절반이 거짓이었고, 같은 파일 위쪽 문단과 서로 다른 말을
하고 있었다. 그것도 같이 고쳤다.

고치지 않고 적어 둔 축이 하나 있다. 창 안이면서 저장분이고 스캔이 정상인
상태는 이제 아무 줄도 내지 않았다. KR 은 킥이 `running` 도장을 찍으면 다음
로드에서 파란 배너가 뜨지만 US 는 그 배너도 `building` 안이라 행이 있으면
뜨지 않았다. 사용자가 없애 달라고 한 것이 정확히 그 '당연한' 줄이었으므로
줄을 되살리지 않았고, 대신 그 사각을 `docs/tests.md` 에 적었다.

뮤테이션은 11종을 돌려 전부 잡혔다. 베이스라인 green 확인과 치환 건수 단언과
md5 복원 확인을 같이 했고, 치환이 1건이 아닌 앵커 둘은 건너뛴 사실을 출력이
스스로 말하게 한 뒤 앵커를 고쳐 다시 돌렸다.

### 실수 #396

**감사 ② 가 '정의 차이'를 매일 ❌ 로 찍고 있었다 — 8건이 전부 한 종목**
(2026-09-21 일일 감사 `739de2ec2a`, 181710.KS): 재료를 맞추니 8기간(분기
5·연간 3) 전부 `|yf CAPEX| = DART 유형 + 무형` 이고 `DART FCF − yf FCF =
무형` 이었다 — 값이 아니라 **CAPEX 정의**가 다르다. 우리가 고칠 것이
없고(산식은 사용자가 정한 FnGuide 기준 #215 · 원천은 무형을 따로 안 준다)
화면은 이미 두 탭이 서로를 가리키며 밝히는데(#102·#186), 못 고칠 ❌ 가
매일 오면 진짜 ❌ 를 가린다(#260) → **항등식이 설 때만** 설명하고 ✅,
잔차만 ❌(#106·#182). 차이의 크기는 그대로 찍는다(#41).
⚠️ 그 실측이 #215 가 덧붙인 "yfinance 와도 정의가 같아 시장 간 기준이
하나로 맞는다"를 **반증**했다 — 재지 않은 단언이었다(#165·#55). 같은
커밋에서 두 주석을 고쳤다. 가드는 문구 denylist 가 아니라 **측정**이다
(표현만 바꾸면 통과한다, #373·#274).
⚠️ 이 진단은 #356 이 ❌ 줄에 심은 **재료**가 없었으면 또 추측이었다.
⚠️ ❌ 를 내리는 근거가 "화면이 이미 말한다" 였는데 화면은 '다를 수 있다'
까지만 말했다 — 같은 커밋에서 두 탭이 사유를 대게 했다(#202·#209·#38).
⚠️ 분기·연간은 잘라서 잴 것 — 분기 재료를 지운 뮤테이션을 **연간 줄이
대신 만족**시켜(#75·#55·#91b) 통과했다.
→ REFERENCE §실수 #396


사용자가 2026-09-21 09:36 KST 일일 감사를 그대로 붙여 놓았다. 결함 8건에
경고 24건이었고 여덟 줄이 전부 `💵 FCF 정확도(3화면 교차) [② 교차출처(DART
↔ yfinance)] [181710.KS]` 였다. 차이는 25.2Q 8.09% · 25.3Q 2.93% · 25.4Q
4.07% · 26.1Q 2.03% · 26.2Q 8.98% · FY2025 8.88% · FY2024 94.07% · FY2023
17.92% 였다.

먼저 지문을 쟀다. 현재 트리의 `audit_fingerprint()` 가 `739de2ec2a` 로
헤더와 같았으므로 그 감사는 배포된 코드가 낸 것이었다. 직전 건
`613fd31136` 처럼 옛 코드가 아니었다. 같은 목록에 KR 네이버 보드 줄이 한
줄도 없었던 것도 그 실행이 확인해 준 사실이었다.

여덟 줄이 달고 있던 재료를 산수로 맞췄다. `DART FCF − yfinance FCF` 가
여덟 기간 모두 무형자산취득과 같았고 `|yfinance CAPEX|` 가 여덟 기간 모두
`DART 유형 + 무형` 과 같았다. 표시 반올림 0.1억 안쪽이었다. FY2024 의
94.07% 는 분모가 작아서 생긴 것이었다.

그 재료는 #356 이 심은 것이었다. 2026-09-14 에 `audit_sweep._findings` 가
결함 한 줄만 결산에 올린다는 이유로 재료를 같은 줄로 옮겨 놓지 않았다면
이번에도 종목별 프로브를 돌려야 했다.

원인이 정의 차이로 확정되자 갈래가 셋 나왔다. 제품 산식은 그대로 두었다.
`CAPEX = 유형자산의증가` 는 사용자가 신뢰 기준으로 제시한 FnGuide 산식이었고
#215 가 LG이노텍 세 해 실측으로 확정해 두었다. yfinance 쪽도 바꿀 수 없었다.
원천이 무형을 따로 주지 않으므로 묶인 CAPEX 를 풀 방법이 없었고, DART 무형을
빼서 맞추면 한 차트가 두 원천을 섞는 것이 됐다.

화면은 이미 정직했다. 밸류에이션 탭 각주가 `FCF = 영업활동현금흐름 −
CAPEX(유형자산 취득) · 출처 DART 현금흐름표 · FnGuide 산식과 같은 기준 —
무형자산 취득과 처분액은 넣지 않습니다` 를 적고 두 탭이 서로를 가리키고
있었다.

남은 것은 감사였다. `_mark` 에 설명 축을 더해 판정 글자를 한 곳에서 만들게
했고, `bundled_intangible` 과 `basis_note` 를 순수 함수로 두어 분기·연간 두
호출부가 같은 판정을 쓰게 했다. 설명은 조건부로 두었다. `|yf CAPEX|` 가
`유형 + 무형` 과 1% 안에서 같을 때만 그 무형 크기를 돌려주게 했고,
`DART FCF − 무형` 이 yfinance FCF 와 1% 안에서 같을 때만 판정이 뒤집히게
했다. 두 조건 중 하나라도 깨지면 종전대로 결함으로 남게 했다.

이 대조가 tautology 가 아닌 근거는 입력이 갈린다는 점이었다. 좌변은 DART
OCF·유형·무형이었고 우변은 yfinance OCF·CAPEX였다. 잔차가 0 이 되려면 두
OCF 가 같고 동시에 yfinance CAPEX 의 구성이 유형+무형이어야 했으므로, 옛
판보다 오히려 CAPEX 구성까지 더 재게 됐다.

통과 줄은 크기를 지운 자리가 아니었다. `차이 17.92% — CAPEX 정의차(yf CAPEX
3,512.4억 = 유형 3,179.2 + 무형 333.2) · 보정 후 0.00%` 처럼 원차와 구성과
잔차를 같이 적어 눈으로 검산되게 했다.

그 실측이 주석 둘을 반증했다. `bot/fcf.py` 와 `bot/dart_quarterly.py` 가
#215 에서 "이 정의는 yfinance `Capital Expenditure` 와도 같아 시장 간 정의가
하나로 맞는다" 고 덧붙여 놓았는데 재지 않은 단언이었다. 두 곳을 같은
커밋에서 고쳤다. 그 주장이 다시 적히는 것을 문구로 막지는 않았다. denylist
는 표현만 바꾸면 통과하므로 가드를 측정 쪽에 두었다. 새 E2E 가 두 정의를
실제로 가를 때만 통과하게 했다.

뮤테이션은 두 라운드로 16종을 돌렸다. 첫 라운드 10종에서 아홉이 바로 잡혔고 하나가 생존했다. 분기 호출부의
재료를 지우는 변형이었는데, 단언이 페이지 전체에서 `↳ DART OCF` 를 찾아
연간 줄이 대신 만족시켰다. 분기와 연간을 잘라서 각각 보도록 고치자 잡혔다.
픽스처도 두 번 손봤다. DART 쪽 `FCF` 를 손으로 넣었더니 `_attach_fcf` 가
산식을 정하는 실제 경로를 안 탔다. 무형 0 케이스는 CAPEX 를 유형+무형으로
둔 탓에 항등식 검사가 먼저 걸러 `not intan` 가드를 지워도 통과했다.

배포 전 독립 리뷰가 11건을 냈고 전부 반영했다.

가장 아픈 것은 사유 문구였다. 왼쪽 숫자를 `유형 + 무형` 으로 적고 라벨만
`yf CAPEX` 라 붙여 놓아, 등식이 구조상 항상 맞았고 원천 값과 다른 수가
화면에 실렸다. 리뷰가 504.9억을 500.0억으로 적는 경우를 제품 코드로
재현했다. 원천이 준 CAPEX 를 그대로 찍게 고쳤고, 항등식 허용치 안에서
일부러 어긋난 픽스처로 그 차이가 보이게 했다.

둘째는 근거였다. 결함 판정을 통과로 내리는 근거로 "화면이 이미 말한다" 를
들었는데, 두 각주는 '값이 다를 수 있습니다' 까지만 적고 원인도 크기도
말하지 않았다. 측정한 사실이 전체 로그에만 남게 되므로 같은 커밋에서
`bot.fcf.CAPEX_BASIS_NOTE` 단일 출처를 두어 두 탭이 사유를 적게 했다.

셋째는 반증된 문장이 남은 자리였다. `tests/test_regression.py` 의 계약
독스트링과 `bot/dart_client.py` 의 canonical 맵 주석과 CLAUDE.md·REFERENCE
의 #215 본문이 그대로였다. 네 곳을 같은 커밋에서 고쳤고 #215 에는 대체
표시를 달았다.

나머지는 픽스처와 죽은 코드였다. 잔차 문턱은 19.6% 짜리 픽스처 하나뿐이라
1%를 5%로 풀어도 전 슈트가 green 이었고, 2.27% 짜리를 더해 그 사이를
메웠다. 원천이 `Free Cash Flow` 를 같이 준다는 사실이 픽스처에 없어 제품이
실제로 가는 길을 안 탔다. `not both` 가드와 `or 0.0` 폴백은 도달 불가라
지웠다. 무형 계정명만 리터럴이라 `bot.fcf._DART_INTANGIBLE_KEY` 로 올렸다.
스냅샷 monkeypatch 절반이 `raising=False` 에 가려진 no-op 이었다.

뮤테이션을 둘째 라운드로 파일 셋에 걸쳐 다시 돌려 16종이 전부 잡혔다.

### 실수 #397

**전체 실행에서만 빨간불인 9건을 몇 주 동안 '선재 실패'로 넘겼다 —
되돌리지 않은 `sys.modules` 하나였다**(2026-09-21): 한 테스트가
`sys.modules["httpx"]` 를 직접 대입하고 복원하지 않아 뒤에서
`telegram`·`langgraph` 를 처음 import 하는 테스트가 `AttributeError` 로
죽었다 — `importorskip` 은 **ImportError 만** skip 하므로 그건 실패였고,
거짓 주석("telegram 이 없다")이 오진을 굳혔다(#55·#25).
**대조군이 같은 조건일 때만** base 대조가 참이다(#91b·#392).
규율로 네 번 졌으므로(#30·#312·#344·#384) 구조로 옮겼다(#119) — 루트
conftest 의 autouse fixture 가 세션 스냅샷 대비 ①모듈 아님 ②객체 교체
③가짜 빈 모듈 ④pop 후 미복원을 잡는다(이름 열거 없음 #24 = 의도된 mock
자동 면제).
⚠️ **`sys.modules` 복원만으론 부족** — 패키지 속성(`bot.dart_feed`)도
되돌릴 것.
⚠️ `__spec__ is None` 은 **레포 패키지 안에서만** 결함 — 밖은 C-확장이라
오탐이다("오직 `__main__`" 은 한 스냅샷을 전수로 적은 것, #286).
⚠️ `pytest_runtest_teardown` 훅에서 raise 금지(SetupState 가 정리를 못
마쳐 연쇄) · 계약은 결과로 잴 것 — fixture 독스트링(#59b·#250)이 내
단언을 스스로 만족시켰다.
→ REFERENCE §실수 #397


사용자가 #396 배포를 끝낸 뒤 "끝까지 다 잡아줘" 라고 했다. 대상은 배포
검증마다 따라다니던 `tests/` 9건이었다. 그 9건은 전체 실행에서만 빨간불
이었고 그 9개만 골라 돌리면 양쪽 다 통과했다.

트레이스백을 받자 아홉 줄이 한 뿌리로 모였다. 둘은
`AttributeError: 'types.SimpleNamespace' object has no attribute
'HTTPStatusError'`, 셋은 같은 객체의 `'Proxy'` 였고, 넷은 그 뒤 부분
초기화된 모듈이 남아 생긴 `KeyError: 'tradingagents.agents'` 와 usage
계열이었다. `sys.modules["httpx"]` 가 스텁으로 갈린 채였다.

전수 grep 이 `sys.modules[...]` 직접 대입 네 자리를 냈다.
`tests/test_dart_production.py` 의 `TestFscBreaker20260821._stub` 가
`SimpleNamespace(get=_get)` 를 꽂고 `finally` 에서는 `_FAIL` 만 비웠다.
`bot/fsc_client.py` 가 함수 안에서 `import httpx` 를 하므로 그 스텁은
실제로 먹었고 그대로 남았다. `tests/test_regression.py` 의
`_mock_news_clients` 는 진짜 `bot.naver_news_client` 와 `bot.kabutan_news`
를 가짜 모듈로 바꾸고 되돌리지 않았다. `bot.world_quote` 자리는
`finally` 에서 `pop` 해 원래 있던 진짜 모듈까지 지웠다.
`bot/tests/conftest.py` 의 MagicMock 은 별도 프로세스라 무관했다.

세 자리를 `monkeypatch.setitem`·`monkeypatch.setattr` 로 바꾸자 그 클래스
실행 뒤 `sys.modules.get("httpx")` 가 `None` 이 되었다. 원래 없던 상태로
정확히 돌아왔다. `bot.fsc_client.fsc_key_ready` 도 원본 함수였다.

루트 conftest 에 오염 감지를 넣었다. `pytest_sessionstart` 가 기준선을
뜨고, autouse fixture 가 각 teardown 에서 두 가지를 보게 했다. 세션 시작 뒤
새로 나타난 값이 모듈이 아니거나, 기준선에 있던 이름이 다른 객체로
바뀐 경우였다. 기준선을 세션 시작에 뜨기 때문에 `bot/tests/conftest.py` 가
모듈 레벨에서 꽂는 MagicMock 은 면제 목록 없이 자동으로 빠졌다.

첫 판은 `pytest_runtest_teardown` 훅에서 예외를 던졌다. 프로브를 돌리자
뒤 테스트가 `previous item was not torn down properly` 로 연쇄로 깨졌다.
autouse fixture 로 옮기자 오염 둘만 ERROR 가 되고 나머지 넷은 그대로
통과했다. autouse 는 요청형 fixture 보다 먼저 setup 되어 teardown 이
나중이라, monkeypatch 가 이미 되돌린 뒤를 봤다.

가드를 켜고 전체를 돌리자 9건이 2건이 되었고 통과 수가 4,720 에서
4,728 로 늘었다. 그동안 실패로 세어지던 것들이 실제로 실행된 결과였다.

남은 둘 중 하나는 가드가 새로 잡은 것이었다.
`TestDartInvestmentNoticeUnparsed20260917` 의 두 테스트가 `HOME` 을 tmp 로
바꾼 뒤 `bot.dart_feed` 를 `sys.modules` 에서 `pop` 하고 다시 import 했다.
그 자리에 tmp 경로로 상수를 구운 새 모듈 객체가 영구히 남았다. 전체 실행
로그의 `RuntimeWarning: 'bot.dart_feed' found in sys.modules after import
of package 'bot'` 가 그 흔적이었다. `monkeypatch.delitem` 으로 바꾸자
teardown 이 옛 객체를 되돌렸다.

다른 하나는 옛 회귀가 무너진 것이었다.
`test_production_disk_caches_are_redirected` 가
`src[src.index("def _redirect_disk_caches"):]` 로 파일 끝까지를 함수 본문
이라 보고 `yield` 를 찾았다. conftest 뒤에 무관한 fixture 가 하나 붙자
멀쩡한 코드를 틀렸다고 했다. AST 로 그 함수만 잘라 `Yield` 노드를 보게
고쳤다.

`importorskip("telegram")` 옆 주석 다섯 자리가 "샌드박스엔 없다" 라고
적고 있었다. 실측은 telegram·langgraph·httpx 가 전부 설치돼 있다는
것이었다. 그 거짓 주석이 몇 주 동안 오진을 굳혔다. `importorskip` 자체는
의존성 없는 환경의 안전망이라 남기고 문구만 사실로 바꿨다.

가드를 회귀로 고정했다. 루트 conftest 를 `-p conftest` 로 주입해 레포 밖
임시 파일을 돌리는 방식이라, 임시 테스트가 수집에 섞이지 않았다. 다섯
테스트가 직접 대입 적발, 모듈 교체 적발, monkeypatch 오탐 없음, 연쇄
붕괴 없음, 가드가 루트에 산다는 것을 각각 값으로 쟀다.

그 회귀를 쓰다 한 번 더 같은 병을 밟았다. 연쇄 붕괴 검사를
`"not torn down properly" not in out` 으로 썼는데, fixture 독스트링이 왜
훅이 아니라 fixture 인지 설명하며 그 문구를 인용하고 있었고 실패 출력에
독스트링이 통째로 실렸다. 단언이 자기 설명에 걸렸다. 주 계약을
결과로 옮기고 증상 이름은 `AssertionError:` 접두까지 집게 했다.

뮤테이션 네 종이 전부 잡혔다. 모듈 아닌 값 검사 제거, 객체 교체 검사
제거, autouse 끄기, 그리고 `_stub` 을 옛 직접 대입으로 되돌리기였다.
마지막 것이 ERROR 로 잡혔다. 이 가드가 있었다면 그 9건 사고는 애초에
나지 않았다. 복원 뒤 md5 가 원본과 같았다.

독립 리뷰가 배포 전에 네 구멍을 잡았다. 첫째는 기준선이 새로 나타난 모듈을
무조건 흡수한 것이었다. 손으로 만든 빈 `ModuleType` 이 레포 모듈 자리를
차지해도 보고되지 않았고, 흡수된 이름 때문에 다음 테스트가 범인으로
지목됐다. 둘째는 삭제가 안 보인 것이었다. `pop` 만 하고 되돌리지 않으면
기준선에는 남아 있는데 `sys.modules` 에는 없었고, 그 상태를 아무도 세지
않았다. 셋째는 패키지 속성이었다. `delitem` 뒤 다시 import 하면
`sys.modules["bot.dart_feed"]` 는 teardown 이 되돌렸지만 `bot` 패키지의
`dart_feed` 속성은 새 객체를 가리킨 채 남았고, `from bot import dart_feed`
가 옛 것을 봤다. 넷째는 내가 넣은 `_MOD_REPORTED` 였다. 한 번 보고한
이름을 다시 안 보게 만들어 두 번째 누출을 가렸고, 값을 더하는 것이 없어
지웠다.

빈 모듈 축을 `__spec__ is None` 으로 잡자 오탐이 쏟아졌다. 처음에는
`_cython_3_*` 와 `xml.parsers.expat.*` 와 `_openssl` 이 걸렸고, 디스크
소스 확인을 더한 뒤에도 `cryptography.hazmat.primitives.*` 가 걸렸다.
내가 "그런 모듈은 `__main__` 뿐" 이라고 적은 것은 한 스냅샷을 전수인 양
옮긴 것이었다. 축을 레포 최상위 패키지 안으로 좁히자 오탐이 사라졌고,
그 패키지 목록은 `__init__.py` 유무로 파일 시스템에서 파생시켰다. 실측
집합은 `bot`·`tests`·`trade` 였다.

`importlib.util.find_spec` 은 쓸 수 없었다. 그 함수는 `sys.modules` 를
먼저 보고, 캐시된 모듈의 `__spec__` 이 `None` 이면 `ValueError` 를
던졌다. 그것이 바로 재려던 상태였다. `PathFinder.find_spec` 으로
우회했다가 레포 경계 축으로 바꾸면서 통째로 걷어냈다.

뮤테이션 여덟 종을 다시 돌렸다. 일곱은 잡혔고 패키지 속성 복원을 지우는
여덟째가 살아남았다. 리뷰 지적으로 넣은 그 두 줄에 가드가 없었다.
하네스에 앞서 돌릴 노드를 받는 인자를 더하고, 제품 노드를 실제로 앞에
태운 뒤 `bot.dart_feed is sys.modules['bot.dart_feed']` 를 보는 테스트를
넣었다. 프로브가 그 복원 패턴을 스스로 흉내내면 제품에서 지워도 통과하기
때문에 흉내내지 않았다. 다시 돌리자 여덟 종이 전부 잡혔고, 여덟째에서
빨간불이 된 것은 새로 넣은 그 테스트 하나였다.

세 트리가 전부 통과했다. `tests/` 4,739 · `bot/tests` 183 ·
`trade/tests` 1,275 였다. 가드 회귀는 열 개였다.

### 실수 #398

**경계를 어구 열거로 되짚어 절반만 잘랐다 — 화면에 값 없는 라벨이 떴다**
(2026-09-21 거래량 상위 배너, "이것도 코멘트 확인해줘"): `public_reason` 이
마커 3개 열거로 경계를 **다시 추론**해 목록 밖 상세는 머리에 남고 목록 안
어구가 `원문: {…}` **안**에서 걸려 `원문: ·` 만 남았다(잘린 건 **63자뿐**).
`compose_reason` 은 경계를 **알면서 버리고** 있었다(#123 계열·#24).
**아는 쪽이 표식을 찍고 자르는 쪽은 읽기만 할 것**(#86).
⚠️ **무조건 찍으면 줄이는 것이 지우는 것이 된다** — 그 슬롯엔 덤프 없는 사람
문장도 온다(#395·#43). ⚠️ 상세가 **사람 문장 안**에 있는 생산부도 있다 — 이어
붙이면 사이의 사람 문장이 먹힌다. **이어 붙이지 말고 가를 것**(경계는 언제나
하나 · 잇는 자리가 여럿이면 **결합기 하나**로, #38).
⚠️⚠️ **한 갈래만 막고 끝냈다** — 같은 채널에 쓰는 생산부를 세지 않아 '행을
찾은' 경로의 메모·예외가 그대로 샜고 그 예외엔 **URL 속 토큰**이 있었다
(§Secrets 는 사유 채널에도). **한 채널을 고칠 땐 거기 쓰는 생산부를 전부 세고
시작할 것**. ⚠️ 머리 없는 조각도 **경계를 긋는다**(머리는 호출부가 댄다). ⚠️ **공백에 기대는 탐색은
진다** — `.strip()` 한 번에 표식이 안 잡혔다. 찾을 땐 공백 없는 **핵**으로(#65).
⚠️ 표본을 자르면 **자른 사실도**(#45).
→ REFERENCE §실수 #398


사용자가 거래량 상위 보드 캡처를 붙이고 "이것도 코멘트 확인해줘" 라고
했다. 배너 한 줄에 pykrx 함수명과 예외 클래스, zod 리터럴, 우리 내부
추론("판별 유니온의 한 갈래로 보이지만 그건 재지 않았습니다"), 그리고
값이 잘려 나간 `원문: ·` 라벨이 함께 떠 있었다.

연역 대신 재현했다. 제품 생산부로 그 사유를 다시 만들어 보니 541자였고
`machine_detail_at` 이 478 을 돌려줬다. 잘린 것은 63자였다. 남은 63자가
자르기의 전부였다. 그 541 은 첫 재구성의 총 길이였고 메모를 몇 줄 묶느냐에
따라 달라졌다 — 그래서 커밋된 회귀 픽스처로 다시 쟀고 옛 판 719자에서
경계가 656, 잘린 것은 똑같이 63자였다. 재현 못 하는 총 길이를 그대로
남겼으면 다음 사람이 그걸 기준으로 삼았다.

원인은 두 함수가 같은 경계를 서로 다르게 알고 있던 것이었다.
`compose_reason` 은 사람 문장과 기계 상세를 이어 붙이는 자리라 경계를
정확히 알았지만 ` · ` 로 이어 붙이고 그 지식을 버렸다. `public_reason`
은 `_MACHINE_MARKS` 세 어구로 그 경계를 되짚었다. 그 목록에 없는
`learn_fail_reason` 의 zod 해설은 머리에 남았고, 목록에 있는
`원천이 HTTP ` 는 하필 그 해설이 꼬리에 붙인 `원문: {…}` 안에서 걸렸다.
그래서 라벨만 남고 값이 잘렸다.

두 번째 덤프는 더 깊은 자리에 있었다. `_kr_bulk_rows_uncached` 가
`KRX 벌크가 6거래일에서 행을 못 냈습니다 — 20260917: get_market_price_
change_by_ticker 실패(IndexError) …` 를 만들어 상태 기록에 저장했고,
그 문자열이 `attempt_note` 와 `stale_note` 를 타고 보드 사유의 **사람
문장 안**으로 들어왔다. 꼬리만 자르는 어떤 방식으로도 닿지 않는
위치였다.

조립부가 경계를 찍게 했다. `_DETAIL_MARK` 를 `compose_reason` 이
삽입하고 `machine_detail_at` 이 그 자리를 돌려주게 했다. 표식이 여럿이면
가장 이른 것을 택하게 했더니 사람 문장 안에 끼워 넣은 벌크 상세가
조립부의 꼬리보다 먼저 잘렸다. 표식이 없는 사유는 옛 열거로 되짚게
남겨 뒀다. `http_reason` 하나만으로 만든 사유가 그 경로였다.

표식을 경계 **자리**에 두고 뒤쪽에 남긴 것은 첫 판과 달랐다. 첫 판은
표식 뒤를 시작점으로 돌려주고 자르는 쪽이 `endswith` 로 표식을
벗겼다. 그 한 줄을 지우면 `⟪상세⟫` 가 화면에 샜다. 경계 자리를
돌려주면 표식이 정의상 뒤쪽에 남아 그 분기 자체가 없어졌다.

`_bulk_fail_reason` 을 만들어 벌크 실패 사유를 사람 문장과 덤프로
갈랐다. 표본을 3건으로 자르는 옛 동작은 그대로 뒀고 자른 건수를
덧붙였다. 머리가 6거래일이라 적는데 몸통이 3건이면 나머지를 안 본
것으로 읽힐 수 있었다.

결과는 같은 회귀 픽스처에서 722자 중 175자였다. 화면에는 무엇으로 대체했는지, 기준일이
언제인지, 갱신을 누가 받는지, 지난 시도가 언제 어떻게 실패했는지,
그리고 원천이 우리 요청을 거절했다는 갈래만 남았다. 감사와 로그와
`--why` 가 읽는 전문은 그대로 두었다.

첫 판은 표식을 무조건 찍었다. 그 상태로 세 클래스만 골라 돌리자 전부
통과했다. 전체 게이트가 급등·급락 두 건을 빨간불로 냈다. `det` 슬롯에는
`http_reason` 의 덤프만 오는 것이 아니었다. `shape_reason` 과 `parse_reason`
이 만드는 덤프 없는 짧은 사람 문장도 같은 자리로 왔고, 그것이 통째로
잘려 화면이 다시 "(잠시 후 다시 시도)" 만 적었다. `naver_diag` 의 주석이
그 사실을 이미 적어 두고 있었는데 내가 읽지 않았다.

`carries_dump` 를 두어 덤프를 품은 것에만 경계를 긋게 했다. 판정은 표식이
이미 있거나 옛 열거 어구가 들어 있는 경우였다. 덤프인 줄 아는 생산부는
`mark_detail` 로 스스로 찍게 했다. `_bulk_fail_reason` 이 그 경우였다. 그
덤프에는 열거 어구가 없어 `carries_dump` 가 못 알아봤다.

전체 게이트가 같은 두 건을 또 빨간불로 냈다. 이번엔 `-k` 로는 재현되지
않았다. 프로브를 붙여 그 자리에서 상태를 찍자 원인이 내 표식이었다. 세션
앞쪽 테스트가 `KRX_ID` 를 넣어 두어 pykrx 가 소켓 가드까지 갔고
`ConnectionError` 로 끝나 `_bulk_fail_reason` 이 표식을 품은 memo 를 만들었다.
그 memo 는 `attempt_note` 를 타고 **사람 슬롯**으로 들어왔다. 조립부가 기계
상세를 그 뒤에 이어 붙이자 사이의 사람 문장이 가장 이른 표식 뒤로 밀렸고,
급등·급락의 `엔드포인트 계약 변경 의심` 이 화면에서 사라졌다. 혼자 돌리면
자격증명이 없어 네트워크까지 가지 않았고 표식 없는 memo 가 나왔다.

조립부를 이어 붙이기에서 **가르기**로 바꿨다. 각 조각을 표식에서 잘라 머리는
머리끼리 상세는 상세끼리 모으고 경계를 하나만 긋게 했다. 앞은 전부 사람이고
뒤는 전부 상세가 됐다. 세션 순서에 기대지 않도록 그 상태를 값으로 재현하는
회귀를 같이 뒀다.

뮤테이션을 다시 돌리자 둘이 살아남았다. 조립부의 구분자를 되돌리는 것과
머리 없이 표식을 찍는 것이었다. 첫째는 배너 픽스처에 벌크 표식이 더 앞에
있어 거기서 잘렸고, `http_reason` 모양은 옛 열거가 대신 잡았다. 열거가
눈머는 자리는 그 어구가 값 한가운데 있을 때뿐이었다. 벌크 층이 없는
픽스처를 따로 두자 발화했다. 둘째는 `mark_detail` 의 독스트링이 적어 둔
규약이었고 가드가 없었다. 한 줄로 못박았다. 열두 종이 전부 잡혔다.

뮤테이션 여덟 종이 전부 잡혔다. 구분자를 옛 ` · ` 로 되돌리는 것,
표식을 무시하는 것, 가장 늦은 표식을 택하는 것, 벌크 덤프를 사람
채널에 그대로 두는 것, 자른 건수를 빼는 것, 렌더가 `public_reason`
을 안 부르는 것, 갈래 이름을 안 붙이는 것, 표식 없는 사유를 통째로
비우는 것이었다. 렌더를 태우는 테스트가 없었으면 여섯째는 살아남았다.
그 여덟은 좁히기 전의 1차 배터리였다.

같은 실행에서 잰 것이 하나 더 있다. 그 배너가 말하는 pykrx 벌크 갱신은
6거래일에서 행을 못 냈다. 보드는 19시 56분 저장분을 계속 서빙하고
있었으므로 실패한 것은 갱신이었다. 원인은 재지 못했다. 샌드박스에서는
KRX 에 닿을 수 없었다.

배포 전 독립 리뷰가 셋을 더 잡았고 둘은 이 델타가 고치려던 그 누출이
다른 갈래에 그대로 남은 것이었다. 첫째는 행을 **찾은** 경로였다. 경계를
`_bulk_fail_reason`(전 거래일 실패)에만 그어 두었는데, 더 자주 도는 것은
행을 찾고 경고만 남은 경로였고 그 메모가 `stale_note` 를 타고 배너로
나갔다. 재현하니 `get_market_cap_by_ticker 실패(TypeError: …) · 종목명
미확보 12종목` 이 화면에 그대로 떴다. 둘째는 `_run_attempt` 의 예외
사유였다. 표식도 없고 `mask_secrets` 도 안 거쳐서, 재현한 배너에
`HTTPSConnectionPool(host='data.krx.co.kr' … /getJsonData.cmd?apikey=
SECRETTOKEN…)` 이 통째로 실렸다. 형제 사유 채널은 전부 마스킹을 거치는데
이 한 곳만 빠져 있었다. 셋째는 `compose_reason` 이 사람 조각만 가르고
기계 슬롯은 통째로 이어 붙이던 것이었다.

고치면서 두 가지가 더 드러났다. `mark_detail` 은 머리가 없으면 표식을
찍지 않았는데, 머리를 호출부가 대는 조각(`_kis_names` 의 why)이 그래서
그대로 샜다. 경계를 긋는 쪽을 구조로 바꾸고 화면을 비우지 않을 책임은
`public_reason` 으로 옮겼다. 그리고 표식을 앞뒤 공백까지 포함해 찾고
있었는데 `public_reason` 이 맨 앞에서 `.strip()` 을 하는 바람에 머리 없는
조각에서 경계가 통째로 안 잡혔다. 공백 없는 핵으로 찾게 바꾸자 잡혔다.

세 갈래를 각각 회귀로 못박았다. 메모 경로는 stub `stock` 으로 `_rows_on`
을 태워 화면까지 갔고, 예외 경로는 `_run_attempt` 를 실제로 태워 기록된
사유에 비밀값이 없는 것과 화면에 덤프가 없는 것을 같이 쟀다. 결합기는
표식을 품은 메모 뒤의 `지난 시도가 …` 가 살아남는 것으로 쟀다.


### 실수 #399

399. **딥링크는 '앵커가 붙었나'가 아니라 '그 주소가 목적지에서 해석되나'까지
    재야 한다**(2026-09-22 수출입 종목 딥링크): NOAH `resolve_name_to_ticker` 가
    무접미 6자리를 US 심볼로 떨어뜨려 `/lookup/005930` 이 미국 조회였다 — href
    만 보는 렌더 테스트는 초록이었다. 목적지 리졸버를 같은 커밋에서 고치고
    회귀가 그 해석을 **값으로** 잰다(못 푼 이름은 평문, #144·#43).
    ⚠️ 맨 숫자 티커는 **보드가 시장을 선언**할 때만 질의가 된다 — CN·TW 보드
    정규식이 A주 코드 모양을 받아 `600519`→`600519.KS`(남의 회사 화면)가 된다.
    위 리졸버 fix 가 그 자리를 죽은 링크에서 **틀린 링크**로 바꿨다(#34).
    ⚠️ 접두는 상대 `../lookup/` — 절대로 적으면 토큰이 떨어져 404 다(형제
    `../media/` 와 같은 자리, #38·#359).
    ⚠️ 테스트 스텁은 **리졸버 경계**에 건다 — 네 단 사다리 중 한 단만 갈면
    운영자 `~/.trade`·`_DIRECT_CODES` 한 줄이 단언을 뒤집는다(#30·#312·#344).
    ⚠️ `"sl-link" in html` 은 **스타일시트**가 대신 만족시킨다(#300·#75) ·
    헬퍼만 재면 배선을 떼는 변형이 통과한다(#20).
    ⚠️ 내 뮤테이션 8종 '전부 잡힘' 도 **집합이 좁으면 거짓 안심**이다 — 독립
    리뷰가 52종에서 9종 생존을 실측했고 전부 이번에 만든 축이었다(#291).
    → REFERENCE §실수 #399


수출입 대시보드의 나라별 종목 보드(말레이시아·일본·중국 수출/수입·대만
월매출·한국 수출/수입)와 회사별 탭, 모달 관련종목 칩, 레퍼런스북 관련상장사
— 종목 이름이 실리는 자리를 전부 NOAH `/lookup/` 으로 걸었다. 사용자 요청은
"종목제목을 클릭하면 캡쳐된 종목화면으로 … 종목이 있는 대시보드에 종목들은
모두 적용 … 회사별도 똑같이" 였다.

질의를 만드는 함수(`trade/stock_link.lookup_query`)는 지어내지 않고 커밋된 픽스처의
티커 모양을 세어 정했다. 보드 대부분이 미국 영문 심볼(TTMI·DELL·ASX·TXN·
LITE·COHU·PENG)이었고 맨 숫자는 KR 보드의 6자리(403870)와 JP 보드의
로컬코드(6857·285A)뿐이었다. 그래서 순서를 ① 접미사가 이미 있으면 그대로
② 영문만이면 그대로(미국) ③ 6자리면 그대로(KR) ④ 영문 별칭표에 이름이
있으면 이름(`Advantest → 6857.T` 실측) ⑤ JP 보드에 한해 로컬코드 + `.T`
⑥ 아니면 링크 없음, 으로 잡았다. 국내 회사명은
`price_provider.resolve_codes(fetch=False)` 로 페이지당 한 번 코드로
바꾸게 했고 외부 호출은 0 이었다.

그 과정에서 NOAH 쪽 잠복 결함이 드러났다. `/lookup/005930` 은 `_TICKER_RE`
를 통과해 `detect_market` 으로 갔는데 접미사가 없으면 US 가 기본이라 국내
6자리가 미국 종목으로 조회되고 있었다. 링크를 붙이기만 했으면 국내 전
종목이 죽은 링크였고, href 만 보는 렌더 테스트는 그대로 초록이었다. 목적지
리졸버를 같은 커밋에서 고쳐(6자리 → `normalize_kr_ticker_suffix` 가 KRX
목록으로 KS/KQ 판정) 회귀가 `403870 → 403870.KQ` 를 값으로 쟀다.

접두는 형제(`../media/`)가 하던 대로 따라갔다. trade HTML 은 미디어를 `../media/` 로
참조하고 NOAH 프록시(`_rewrite_trade_html`)가 토큰 포함 절대로 바꾸는데,
`../lookup/` 도 같은 자리에서 같이 바꾸게 해 토큰 경로·아카이브 깊이와
무관해졌다. trade 백엔드(:8765)에 직접 붙으면 `/lookup` 이 없다는 점은 못
보는 축으로 적어 뒀다(§Stance 상 NOAH 프록시가 정식 접근 경로였다).

뮤테이션에서 배운 것이 둘이었다. 회사별 뷰의 배선을 떼는 변형
(`stockHref(name)` → `''`)이 처음엔 통과했는데, node 하네스가
`renderSection` 을 직접 불렀기 때문이었다. `buildCompaniesView` 를 통째로
태우자 잡혔다. 그리고 레퍼런스북 테스트의 `assertNotIn("sl-link", html)` 은
스타일시트(`.sl-link{…}`)가 대신 만족시켜 링크가 하나도 없어도 빨간불이었다
— #300 에서 `df-badge-sig` 로 겪은 그것을 내 테스트에서 다시 냈다. 앵커
정규식으로 바꿨다.

전체 게이트가 옛 계약 둘을 잡았다. 뮤테이션은 `-k` 로 좁혀 돌려 그 밖을
못 봤다. `_stock_quotes_for` 의 반환 dict 가 `{p, c}` 뿐이라는 단언과
`"esc(s)+stockPx(s)" in _JS` 라는 소스 문자열 단언이었다. 둘 다 지우지 않고
다시 썼다 — 전자는 남는 보장(값 · 합성키를 코드로 싣지 않는다)을 유지했고, 후자는
`renderModalCard` 본문을 잘라 "칩이 이름+시세를 낸다" 는 계약으로 재작성했다.

레퍼런스북 미매칭·DART 보강 후보 두 패널은 링크를 붙이지 않았다. 앞은
아직 그 품목의 상장사로 확정되지 않은 후보이고 칩의 주 동작이 '반영'
버튼이었으며, 뒤는 셀이 회사명을 콤마로 이은 한 문자열이라 칩으로 쪼개면
그 셀의 textContent 를 읽는 CSV 경로가 바뀌기 때문이었다.

배포 전 독립 리뷰가 뮤테이션 52종을 돌려 9종 생존을 실측했다. 내가 돌린 8종은
전부 잡혔지만 그 집합이 좁았다. 생존분은 `local=` 배선 넷, 캡션 이름과 href 의
이스케이프 둘, payload 여분 키, 도쿄 코드 폭, 그리고 재키잉이었다. 리뷰는
`esc(text)` 를 벗긴 상태에서 칩에 원시 마크업이 실리는 것을 재현해 보였다.

가장 무거운 것은 테스트가 운영자 홈 상태를 읽는 것이었다. 회사별 보드와
레퍼런스북 테스트가 `price_provider` 의 네 단 사다리 중 `_load_krx_master`
한 단만 갈아끼우고 실제 `resolve_codes` 를 불렀다. 그래서 운영자의
`~/.trade/stock_overrides.json`, durable 캐시와 `TRADE_DATA_GO_KR_KEY`,
`_DIRECT_CODES` 한 줄 추가가 각각 단언을 뒤집었다. 세 트리거를 임시 홈으로
재현해 고치기 전 세 건이 빨간불이고 고친 뒤 전부 초록인 것을 확인했다. 스텁을
리졸버 경계로 올리자 `kr_codes` 자신의 계약은 그대로 탔다.

맨 숫자 티커의 시장 축도 리뷰가 짚었다. 중국·대만 보드의 티커 정규식이
A주 코드 모양을 받는데, 맨 6자리를 무조건 KR 로 본 탓에 `600519` 가
`600519.KS` 로 갔다. 같은 커밋이 NOAH 리졸버를 고친 탓에 그 자리는 죽은
링크에서 남의 회사 화면으로 바뀌어 있었다. `jp_local` 불리언을 `local`
문자열 한 축으로 합쳐 보드가 시장을 선언하게 했고, 선언이 없는 보드의
맨 숫자는 평문이 됐다.

이스케이프 두 자리는 제품 경로에서 no-op 이었다. `lookup_href` 와 `stockHref`
가 퍼센트 인코딩만 내보내므로 `esc(href)` 를 벗겨도 아무것도 안 깨졌다.
그래서 `linked_name` 과 `slLink` 를 직접 태워 재웠다 — 둘 다 아무 href 나 받는
공개 헬퍼라 속성값 이스케이프가 그 시그니처에 실린 약속이었다. 캡션에서 온
이름 쪽은 모달 칩 픽스처에 `<b>회사</b>&` 를 넣어 링크가 붙는 가지와 안 붙는
가지를 같이 쟀다.

작은 것 셋을 같이 손봤다. `bot/market.py` 머리말이 이 레포가 맨 6자리를 KR 로
안 본다고 적고 있어 `/lookup` 계층이 달라졌다는 문단을 덧붙였다. `kr_codes` 가
`resolve_codes` 의 strip 된 키를 그대로 내보내 앞뒤 공백이 붙은 이름을 넘긴
렌더러가 조용히 못 찾던 자리를 호출부 키로 되돌렸다. 회사별 섹션 부제
(`stocksSubtitle`)가 링크 없는 세 번째 표면인데 문서가 둘이라고 적고 있어
셋으로 고쳤다.

### 실수 #400

400. **'보드가 선언한다' 축을 만들 땐 선언할 수 없는 보드가 있는지 먼저 물을 것**
    (2026-09-22 혼합시장 딥링크 — #399 의 다음 층): 보드의 나라는 **교역
    상대국**이지 상장 시장이 아니다 — 말레이시아 보드에 `삼성SDI (006400)`,
    중국 보드에 `Taiyo Yuden (6976)` 이 실렸고 `local=` 만으로는 그 카드가
    영원히 평문이었다(#171). 실측 57장 중 3장 — **재기 전엔 '모두 적용'이
    참인지 몰랐다**(#12). 답은 추측이 아니라 **대조**다 — **거래소 목록**에 물어
    **이름·코드가 둘 다** 맞을 때만 붙일 것(#86·#25).
    ⚠️ **대조 오라클이 '값을 보여주는 경로'면 안 된다** — 시세 사다리는
    `_DIRECT_CODES` 로 상장사를 모회사로 바꾸므로(`코오롱플라스틱 → 120110`)
    신원에 쓰면 진짜 코드가 평문이 되고 대용 코드가 **남의 회사 화면**을 연다.
    한 표가 두 질문에 답하게 두지 말 것(#34·#55).
    ⚠️ **대조 수단이 없는 시장은 그대로 비울 것** — 별칭표에 이름을 하나씩
    더하는 건 종목별 패치다(§UNIVERSAL·#165).
    ⚠️ **새 의존을 넓히면 그 축의 테스트 격리도 같이 옮길 것**(#30·#312·#344·
    #384·#119). 배선을 넓히면 **전수로** 태울 것(#20·#291).
    ⚠️ 조회 **범위**는 결과가 아니라 인자로 잴 것(#91b) — 결과가 같으면 눈이 먼다.

배포 확인 중에 나왔다. 여섯 신호(양쪽 checkout sha · 프로세스·타이머 active ·
보드 HTML mtime · 앵커 수)가 전부 초록인데 카드 수와 링크 수를 세어 보니
`cn_stock 7/6` · `my_stock 8/6` 이었다. 사용자의 원 요청이 "종목이 있는
대시보드에 종목들은 모두 적용" 이었으므로 5% 를 조용히 넘기지 않고 재현
테스트부터 썼고(§Pre-commit 9), `삼성SDI (006400)` 을 말레이시아 보드에
`Taiyo Yuden (6976)` 을 중국 보드에 태우니 대조군 `PENG` 만 링크가 붙었다.

`lookup_query` 에 `kr_master` 축을 더했다. 세 번째 판정이 "보드가 `local="KR"`
로 선언했거나 KRX 목록이 이 이름을 이 코드로 푼다" 두 갈래가 됐고
`kr_confirms` 가 이름·코드 양쪽 일치를 요구했다. 마스터는 이미 mtime 키로
메모이즈돼 있어 보드 넷이 더 불러도 파일 읽기는 프로세스당 한 번이었고 렌더
경로는 `fetch=False` 라 외부 호출이 0 이었다. 맨 6자리 행의 이름만 묻도록
걸러 리졸버가 헛돌지 않게 했다.

뮤테이션 10종을 돌려 처음엔 M6(jp 배선)·M7(tw 배선) 둘이 생존했다. 네 보드에
같은 배선을 넣고 테스트는 둘에만 썼기 때문이었다. 두 보드의 캡션이 실제로 맨
6자리 티커를 뽑는지 먼저 쟀고 둘 다 뽑았으며, 케이스를 전수로 넓히자 열 개가
전부 잡혔다. 복원은 md5 로 대조했다.

일본 상장사 `Taiyo Yuden (6976)` 은 여전히 평문으로 남았다. 대조할 목록이 없고
별칭표에 이름을 하나씩 더하는 건 종목별 패치라 하지 않았다. 이 보드들에 한국
상장사가 얼마나 자주 오는지도 재지 않았고 오늘 실측이 3장이었다.

독립 리뷰가 배포 전에 오라클을 뒤집었다. 나는 "이미 로딩된 KRX 목록에 물어"
라고 적어 놓고 실제로는 `price_provider.resolve_codes` 를 배선했는데, 그 사다리
1단 `_DIRECT_CODES` 가 `코오롱플라스틱 → 120110`(코오롱인더스트리) 처럼 상장사를
모회사로 바꿔 놓았다. 소스 주석이 "138490 시세 미표시 — 운영자 확인" 이라고 그 의도를
밝히고 있었다. 마스터를 스텁해 재현하니 캡션이 진짜 코드 138490 을 들고 오면
대조가 어긋나 평문이 됐고, 대용 코드 120110 이면 확인을 통과해 남의 회사 화면이
열렸다. 오라클을 `_load_krx_master` + `_NAME_ALIASES` 로 바꾸자 양쪽이 고쳐졌다.
같은 리뷰가 잡은 나머지 넷은 죽은 분기, 세 보드의 무가드 필터, 네 보드에 그대로
붙여 넣어 말레이시아 보드에서 거짓이 된 주석, 계열이 아닌 색인 등재였다.
뮤테이션 8종을 다시 돌려 전부 잡았고 복원은 md5 로 대조했다.

### 실수 #401

401. **테스트의 자식 프로세스는 부모의 소켓 그물을 빠져나간다 — 그 그물이 "어느
    라이브러리든 걸린다"고 적고 있었다**(2026-09-22 일본 마스터 프로브, 리뷰 실측):
    자식으로 yfinance 를 부르자 `make test` 가 Yahoo ~6 · JPX 9 요청을 내보냈는데
    #336 의 루트 conftest 는 한 글자도 못 봤다(소켓 패치는 **이 프로세스**만
    덮는다). 테스트별 스텁은 목록형이라 다음을 못 잡으므로(#24) `PYTHONPATH` 맨
    앞에 같은 가드를 담은 `sitecustomize` 를 넣어 **어느 파이썬 자식이든** 걸리게
    했다(#119). 기존 것은 이어 실행한다. **못 보는 축**: 파이썬 아닌 자식과
    `-I`/`-E`/`-S`(#274).
    ⚠️ 그 체이닝 가드가 처음엔 눈이 멀었다 — `'sitecustomize' in sys.modules` 는
    **우리 것**이 들어와도 참이다(#91b). 차단 확인은 **리터럴 IP** 로(이름은 DNS
    실패를 '차단됨' 으로 읽는다).
    ⚠️ 짝 둘: 진단이 제품보다 **좁은 술어**를 복제하면 화면이 거는 것을 못 센다 —
    술어는 import 할 것(#35·#38) · 인코딩 사다리의 `errors="ignore"` 는 첫 후보를
    늘 '성공' 시켜 나머지를 죽인다(#136). 사다리 조건은 '실패했나' 가 아니라
    '요구를 충족했나' 이다.

사용자가 "일본 마스터, 첫번째 해줘" 라고 해 시작했다. 샌드박스는 yahoo·jpx 를
프록시가 둘 다 막아 외부를 한 줄도 못 쟀고, 그래서 배선 전에 재기만 하는 프로브를
먼저 심었다. 그 프로브가 자식 인터프리터로 yfinance 를 불렀다. 독립 리뷰가 배포
전에 그 자식이 `make test` 에서 실제로 Yahoo 약 6건 · JPX 9건을 낸다는 것을
실측해 잡았다. 루트 conftest 독스트링이 "소켓에서 막으면 어느 라이브러리든
걸린다" 고 단언하고 있었으므로 그 문장부터 거짓이었고 같은 커밋에서 고쳤다.
막는 방식은 `PYTHONPATH` 맨 앞에 같은 소켓 가드를 담은 `sitecustomize` 를 넣는
것이었고, 기존 `sitecustomize` 는 가리지 않고 이어 실행하게 했다.

첫 차단 확인은 호스트 이름을 써서 `Errno 97` 을 '차단됨' 으로 읽을 뻔했다.
리터럴 IP 로 바꾸자 비로소 가드 문구가 나왔다. 체이닝 가드는 뮤테이션이 생존해
두 번째 판에서야 실행한 경로를 값으로 남기게 고쳤다. 프로브 쪽 뮤테이션 19종과
conftest 쪽 4종은 전부 잡혔고 복원은 md5 로 대조했다.

리뷰가 같이 잡은 나머지 여덟은 제품보다 좁은 코드 모양, 삼켜진 DB 읽기 실패,
전부 실패한 단계를 '쟀다' 로 센 계수, 멀티바이트 CSV 절단, 상한 없는 일괄 조회,
상태코드를 안 본 표본 단계, 링크 정규식의 사각, 그리고 페이지 라벨로 표본을
중복 제거한 것이었다. 인코딩 사다리를 `errors="ignore"` 로 고친 첫 판은 내가
쓴 회귀가 다시 잡았다.

### 실수 #403

403. **사용자가 이미 본 캡션을 '원천 미게시'로 판정했다 — 반증이 레포에 있었다**
    (2026-09-24 kri): `kr_stock_imports` 독스트링이 사용자의 09-16 텔레칩스
    스크린샷을 적고 있는데, 09-22 dry-run 에 내 grep 0건으로 '원천 미게시 확정'
    을 보고했다. 도구는 **파서는 받는데 아직 안 받아 온 유닛**을 계수로만 셌고,
    그 줄의 라벨 `한국 수입(회사별)` 을 내 `grep '수입 한국'` 이 **어순**으로
    걸렀다(#83). 양성 대조 없는 0건은 판정이 아니다(#54·#91b) — 단정 전에 레포에
    있는 반증부터 볼 것(#392). 유력한 뿌리는 "파서 배포 = 백필 수동 회수"(#261)를
    사람 손에 둔 것이라 구조로 옮겼다(#119): 필터 코드 지문이 바뀌면 동기화가
    40일을 한 번 훑는다. 원인 갈래는 추측하지 않고 `--find`(어디로)·
    `diagnose_badonion`(왜)이 가른다. 새 진단을 만들기 전에 같은 일을 하는 형제
    도구부터 볼 것(#38) — `--find` 는 형제가 하던 일을 겹쳐 만들었고 둘의 세션
    복사 규약이 갈렸다. 재시도 상한은 **다시 물어서 답이 바뀌나**로 셀 것(#279) —
    FloodWait 을 세면 기다리면 풀릴 것을 포기하고, 진전을 한 실행의 포워드 수로
    재면 inbox 에 안 닿는 사본이 매 틱 진전처럼 보여 영영 안 센다. 자동 회수를
    연속 실패로 끊으면 뒤의 유닛은 한 번도 시도되지 않은 채 포기된다.

사용자가 "두번째도 해줘" 라고 해 다시 봤다. 09-22 에 나는 kri(한국 수입 회사별)
보드가 비어 있는 이유를 '원천 미게시' 로 확정했는데, 근거는 사용자가 돌린
`cd ~/stock-trade && .venv/bin/python -m trade.scripts.backfill_badonion --dry-run
--show-irrelevant --lookback-days 14 2>&1 | grep -E '▶️|수입 한국' | head` 가
0줄이었다는 것뿐이었다. 그런데 `trade/kr_stock_imports.py` 독스트링은 사용자가
2026-09-16 에 "현재는 8월부터 텔레칩스 하나야" 라며 첨부한 캡션 스크린샷을 적고
있었다 — 원천은 이미 냈다.

그 측정이 눈먼 이유는 둘이었다. 첫째, `--show-irrelevant` 는 드랍된 유닛과 이미
inbox 에 있는 유닛만 머리를 찍고, 파서는 받는데 아직 포워드되지 않은 유닛은
`relevance breakdown` 계수 줄로만 셌다. 둘째, 그 계수 줄의 라벨은 `한국 수입(회사별)`
인데 내가 준 grep 은 `수입 한국` 이라 어순이 반대였다. 같은 grep 에 수출 쪽 `▶️`
캡션도 한 줄 안 잡혔다는 것 자체가 필터가 눈멀었다는 신호였는데, 그걸 양성 대조로
쓰지 않았다.

유력한 뿌리는 따로 있었다. 관련성 필터가 곧 파서라 파서가 생기기 전 캡션은
리스너가 버렸다. 되찾는 길은 백필이었는데 6시간 동기화 타이머는 최근 3일만 봤다.
#261·#330 은 "파서 배포는 백필 수동 회수까지가 한 세트" 라고 적어 사람 손에
맡겼고, #370 배포 뒤 그 수동 단계는 telethon 미설치와 지어낸 `--days` 플래그로 두 번
실패했다(#371). 09-17 에도 백필이 돌았지만(`9/402`, #374) 그때는 소스별 계수가 없어
kri 캡션이 그 9건에 있었는지 알 수 없었다. 그래서 원인은 확정할 수 없었다 —
캡션이 파싱은 되는데 포워드된 적이 없었을 수도(이 변경이 회수한다), 실물 캡션을
kri 파서가 거부했을 수도(이 변경으로는 안 채워진다) 있었고, 09-22 의 grep 이 다른
이유로 비었을 수도 있었다(캡션이 14일 창 밖이었거나, 명령 오류가 `2>&1 | grep` 에
가려졌거나). 첫 판의 이 문단은 앞의 둘만 적어 '갈래는 끝까지 둘' 이라고 했는데,
2차 리뷰가 셋째 가능성을 짚었다. 그 빈 출력은 어느 쪽과도 모순되지 않았다.

고친 내용: `badonion_sources.relevance_fingerprint` 가 레지스트리에서 파생한 뿌리
(레지스트리 + 각 파서 모듈)에서 패키지 안 import 를 따라간 전이 폐포(실측 27개
모듈, 약 0.2초)를 독스트링을 걷어낸 AST 로 재게 했다. `sync_plan` 은 그 지문이
`~/.trade/badonion_sync_state.json` 의 기록과 다르면(또는 기록이 없으면) 40일 창을,
같으면 3일을 고르게 했다. 백필은 성공한 비 dry-run 실행에서만 기록하게 했고,
명시 창(`--since`·`--lookback-days`·`--to`)은 지금까지 40일을 덮을 때만 기록하게
했다. dry-run 이든 아니든 포워드할 유닛의 머리와 소스 이름도 찍게 했다.

독립 리뷰가 배포 전에 결함 여럿을 더 잡았고 전부 고쳤다. 포워드가 일부 실패한
회수도 기록하던 것을 막았다 — 일시 장애가 같은 경로로 와 캡션을 영영 잃을 수
있었다. 대신 같은 지문으로 3회째 실행에도 실패가 남으면 더 재시도하지 않고
기록하게 해 무한 재시도를 막았다. `--since` 와 `--lookback-days` 를 같이 주면 판정이
`--lookback-days` 를 먼저 봐 4일만 훑고도 기록하던 것을 백필과 같은 우선순위로
맞췄다. `--since ""` 가 TypeError 로 죽던 것, 명시 실행의 사유가 로그에 안 찍히던
것, 기록이 다른 모듈의 원자 쓰기를 빌려 쓰던 것도 고쳤다. 자동 회수는 한 번에
100유닛까지만 포워드하게 했다 — 새 파서가 너무 넓게 잡으면 40일치 무관 글이
비공개 채널에 쏟아질 수 있었다. 그리고 원인 갈래를 사람이 grep 으로 가르지 않게
`--find TEXT` 를 심었다: 캡션 전문에서 찾아 to-forward·irrelevant·already-in-inbox·
ignored·없음 중 어디인지 말하게 했다.

보류한 가설: kri 파서는 스크린샷 재구성이라 `▶️` 의 변형 선택자(U+FE0F)를
스크린샷으로는 확인할 수 없었다. 같은 채널의 품목판 파서 9개(cn·jp2·mx·my·ph·th·
tw·us_imports·us_ppi)가 같은 바이트로 실물 캡션을 운영 중 파싱하고 있었지만, 금액판은
대시 구분자와 한 줄 마커를 더 요구하는 다른 템플릿이라 그 증거는 간접적이었다.
그래서 파서를 바꾸지 않았고 판정은 `--find` 에 맡겼다.

두 번째 독립 리뷰(da4e430..abf8fa6)가 동작 결함 넷(P1·P2·P6·P11)과 사실과 어긋난
문구 셋(P12 · '영구 실패' 단정 · 후보 상한 알림의 '멈춘다'), 테스트가 못 잡는 뮤테이션
16종을 더 잡았다. `--find ""` 는 `bool("")` 이 거짓이라 dry-run 이 강제되지 않아
실제 동기화(포워드·기록)를 돌렸다 — 빈 값은 argparse 단계에서 거부하게 했다. 지문이
이미 기록된 뒤 명시 회수가 일부 실패하면 재시도 표식은 남았지만 다음 자동 동기화는
기록된 지문만 보고 3일로 돌아가, "다음 동기화가 다시 시도한다" 는 로그가 거짓이었다
— `sync_plan` 이 이 지문의 표식을 보면 지문이 같아도 40일을 다시 훑게 했고, 로그는
무엇을 다시 훑는지(최근 40일) 적게 했다. 상태 파일의 재시도 횟수가 숫자가 아니면
포워드를 끝낸 동기화가 `ValueError` 트레이스백으로 끝났다 — 횟수를 방어적으로 읽게
했고, 못 읽어도 '재시도가 남았다' 는 사실까지 버리지는 않게 했다. dry-run·`--find`
는 후보 상한에서 멈춰 찾은 결과를 한 줄도 못 찍고 '동기화 중단' 알림까지 보냈고,
dry-run 인데도 로그가 '성공하면 기록한다' 고 적었다 — 둘 다 고쳤다. 같은 원리로
dry-run 의 시작 실패가 폰에 '동기화 — 시작 실패' 를 보내던 것도(타이머 장애로
읽혔다) 배포전 셀프리뷰에서 찾아 막았다. 재시도 횟수는
유닛별이 아니라 실행별이라 3회째에 처음 실패한 유닛도 거기서 멈추는데, 로그가
그걸 '영구 실패' 로 단정했다 — '재시도 상한' 으로 바꿨다. 후보 상한 알림의 "한 번
돌리면 이 알림이 멈춘다" 도 그 명시 실행이 일부 실패하면 거짓이 되어 그 단서를
붙였다.

리뷰는 `--find` 가 형제 `diagnose_badonion` 과 겹친다는 것도 짚었다. 그 형제는 읽기
전용이고 세션 복사본으로 접속하며 원문 전체를 repr 로 찍었는데, `--find` 는 6시간
타이머가 쓰는 라이브 세션을 열었고, 대소문자를 가렸고, 파서 입력 `text` 만 봤고,
머리 160자만 찍었다. 그래서 `--find` 는 캡션이 어디로 갔는지까지만 말할 수 있었고
왜 버려졌는지는 말하지 못했다 — "`--find` 한 번이면 원인이 갈린다" 는 앞 라운드의
서술은 과대 주장이었다. dry-run 류는 형제처럼 세션 복사본으로 접속하게 했고, 찾기는
원문·마크다운 둘 다 대소문자 무시로 보게 했으며, irrelevant 에서 찾으면 형제 진단의
명령을 찍게 했다. 그 명령은 창 시작일이 아니라 첫 irrelevant 유닛의 날짜에서
시작하게 했다 — 형제는 `--since` 부터 `--limit`(기본 1000)개만 훑어, 넓은 창의
시작일을 주면 그 캡션에 닿기 전에 멈출 수 있었다. 찍는 플래그가 형제의 argparse 에
실제로 있는지는 회귀가 AST 로 쟀다(#371 에서 플래그를 지어내 사용자가 한 번 더
헛돌았다).

검증: 형제 `test_backfill_beon` 은 telethon 이 없으면 통째로 skip 이라 게이트에서
한 번도 안 돌았다. 그래서 가짜 telethon 을 monkeypatch 로만 꽂고 스크립트를
sys.modules 에 등록하지 않는 사설 모듈로 읽어 `main()` 을 태웠다. 리뷰에서 생존한
뮤테이션마다 E2E 를 더했고 #397 누수 가드는 조용했다. 내가 돌린 뮤테이션 45종(리뷰
반영분 20종 포함)은 전부 잡혔고, 리팩터 뒤 앞 라운드 18종을 다시 돌려 가드가 약해지지
않았음도 확인했다. 리뷰가 보고한 생존 9종 중 8종은 재현해 이제 잡히는 것을
확인했고, 남은 하나(해시 전 정렬 제거)는 순회 순서가 이미 결정적이라 동작 차이가
없었다. 2차 리뷰의 생존 16종에는 각각 그걸 잡는 픽스처를 더했다(갈래 사이에서
글이 뒤바뀌는 것, 머리 160자만 찾는 것, 앨범 첫 멤버만 보는 것, 원자 쓰기를 제자리
쓰기로 바꾸는 것 등). 새 동작까지 합친 뮤테이션 45종을 레포 복사본에서 다시
돌렸는데, 베이스라인이 green 인 것을 먼저 확인했고 치환이 정확히 1건인 것만
셌으며, 45종이 전부 잡혔다. 그 라운드에 `main()` 의 dry-run 계산을 중간 변수(`diag`)로
가르는 리팩터를 넣었는데, 형제 파일 `test_tw_monthly_revenue` 의 AST 계약("이 대입이
`show_irrelevant` 를 직접 본다")이 깨졌다 — #403 파일만 좁혀 돌려 못 봤고 전체 게이트가
잡았다(#363·#366). 동작은 같았지만 변수가 애초에 필요 없어 한 식으로 되돌렸고, 그 식에
닿는 뮤테이션 3종(`--find`·`--show-irrelevant` 강제 제거, 강제 로그 제거)을 더 돌려
잡히는 것을 확인했다.

아직 재지 않은 것은 텔레칩스 캡션의 실제 게시일과, 실물 캡션을 kri 파서가 받는지
였다. 그 판정은 배포 뒤 `--dry-run --since 2026-08-20 --find 텔레칩스` 가 어디로
갔는지(to-forward 면 파싱은 되는데 포워드된 적이 없던 갈래, irrelevant 면 파서가
거부한 갈래, 없음이면 창·게시일 쪽)를 말하고, irrelevant 면 그 출력이 찍는
`diagnose_badonion` 명령이 왜 버려졌는지를 찍게 남겼다.

세 번째 독립 리뷰(abf8fa6..1ecef2f)가 첫 리뷰 문단의 수렴 서술 하나를 반증했다.
첫 회수가 흩어진 실패로 rc 0 을 내 재시도 표식 1 이 남은 뒤 좋은 유닛은 inbox 로
들어갔고, 다음 틱의 후보에는 실패한 유닛만 연달아 남았다. 그 실패들이 연속 실패
상한에 걸려 `BackfillAborted`(rc 1)로 끝났는데, 그 경로는 `finish_recovery` 에 닿지
않아 횟수가 영영 1 이었다 — 6시간마다 40일을 다시 훑고 '❌ 백필 중단 … likely
systemic' 을 보냈다. 그래서 "무한 재시도를 막았다" 는 그 경로에서 거짓이었다(#171).
중단된 회수도 횟수에 세게 했고, 그 사유는 '포워드 실패 N건' 이 아니라 중단 사유로
적게 했다 — FloodWait 중단은 실패가 0건일 수 있었다(#292). 자동 회수 중의 중단
알림에는 'systemic' 이 단정이 아니라는 문장을 붙였다. 프로세스가 죽은 실행(타임아웃
kill)은 여전히 세지 못했다 — 그때도 포워드된 유닛은 inbox 로 들어가 다음 틱의
후보에서 빠졌다.

같은 리뷰가 낮은 결함 넷을 더 잡았다. 안내 명령이 `--grep -KY` 처럼 대시로 시작하는
검색어를 옵션처럼 넘겨 형제의 argparse 가 거부했다 — `--grep=` 로 붙여 썼다. 인증이
풀린 세션의 복사본에 `start()` 하면 전화번호 로그인을 물었고, 그 로그인은 실행 끝에
복사본과 함께 지워졌다 — 복사본은 접속만 하고 인증을 확인해 멈추게 했다. 원본
세션이 없을 때 백필은 조용히 라이브 경로를 썼고 형제는 경고한 뒤 복사본에 로그인해
지웠다 — 두 번째 라운드에 '형제처럼' 이라 적은 복사 규약은 그때 이미 둘로 갈려
있었다(#38). 이제 둘은 같은 함수(`_dry_run_session`·`tg_entities.start_client`)를
썼다. 갈래별로 찾은 수는 세어 놓고 쓰지 않았다 — 한 줄로 찍게 했다. 두 번째
라운드의 결함 수도 세 곳이 서로 달랐다(테스트 머리말의 5건 · 이 절의 '여섯' ·
커밋 본문의 8줄) — 이 절의 그 문장을 리뷰가 잡은 것과 셀프리뷰가 잡은 것으로
갈라 고쳐 적었다.

리뷰가 보고한 생존 뮤테이션 19종 중 동등한 둘과 관측할 수 없는 하나를 뺀 16종에
픽스처를 더했다. 안내 명령은 플래그 이름을 대조하는 데서 그치지 않고, 가짜 telethon
위에서 형제 진단의 `main()` 으로 그대로 실행해 레포 루트로 가는 `cd` · 운영 유닛
ExecStart 와 같은 venv · 가장 이른 irrelevant 날짜 · 대시로 시작하는 검색어까지 그
캡션에 닿는지 쟀다. 가짜 클라이언트는 telethon 처럼 접미가 없을 때만 `.session` 을
붙이게 했다 — 늘 붙이던 흉내는 한 변형을 '잡힌 것' 처럼 보이게 했다.

네 번째 독립 리뷰(c5380dd..9794b0d)가 세 번째 라운드의 그 수정이 너무 넓었다는 것을
보였다. 중단을 전부 세게 하자 긴 FloodWait 으로 첫 유닛에서 끊긴 실행도 한 번으로
셌고, 제한 창 하나에서 알림이 시키는 대로 세 번 다시 돌리는 것만으로 캡션 하나
시도하지 않고 지문을 기록해 회수를 포기했다 — 리뷰가 그걸 R2 로 재현했다. 텔레그램이
실행마다 몇 건만 보내 주고 제한을 걸면 매 실행이 조금씩 나아가는데도 3틱 만에
포기해, 남은 유닛은 한 번도 시도되지 않았다 — R8 이 그걸 재현했다. 포기 문구는
'permanent forward failure' · 'giving up on msgs' 로그 줄을 가리켰는데 FloodWait
중단엔 그 줄이 아예 없었다. 포기는 info 한 줄이라 조용했고, 중단 알림은 판정이 나기
전에 이 중단도 재시도 횟수에 센다고 적었다.

그래서 셈을 `recovery_attempt_counts` 로 갈랐다. 포워드를 끝낸 실행과 진전 없이
연속 실패로 끊긴 실행만 세게 했고, 긴 FloodWait 과 진전 있는 중단은 세지 않게 했다 —
앞의 것은 기다리면 풀렸고, 뒤의 것은 남은 유닛 수로 유계라고 봤다. 그 근거는 다섯
번째 리뷰가 반증했다. #279 에 적어 둔 '더
물어서 답이 바뀌나' 를 나는 이 셈에 적용하지 않았었다. 세지 않는 중단도 재시도 표식은
남기되 횟수는 그대로 두게 했다 — 지문이 이미 기록된 뒤 사람이 돌린 넓은 회수가
FloodWait 에 끊기면, 표식이 없을 때 다음 자동 동기화가 3일로 돌아가 못 보낸 캡션을
영영 잃을 수 있었다. 표식엔 그 실행이 중단이었는지를 싣게 했고, 사유가 '중단돼' 와
'실패가 남아' 를 가르게 했다 — 옛 표식엔 그 칸이 없어 둘 중 무엇인지 단정하지 않게
했다. 포기는 경고로 찍게 했고, 못 보낸 원본 msg id(20개까지, 넘으면 수)와 사람이
돌릴 명령(`cd ~/stock-trade && .backfill-venv/bin/python
trade/scripts/backfill_badonion.py --since <가장 이른 날>`)을 싣게 했다. 그 명령을 가짜
telethon 위에서 dry-run 으로 돌려 그 캡션들이 포워드 후보에 드는지 쟀다. 중단·완료 알림은 `run()` 이
보내지 않고 `main()` 이 판정(재시도 N/3 · 세지 않음 · 포기)을 붙여 한 번 보내게 했다.
판정 기록 자체가 실패하면 그 알림이 판정을 못 붙인 이유를 적게 했다.

같은 리뷰가 낮은 결함 둘을 더 잡았다. 시작 실패 알림이 고치는 법을 두 번 실었다 —
예외 원문을 200자에서 자른 것과, 사유 갈래가 돌려준 같은 원문이었다. 그리고 우리가
고칠 방법을 문장에 담아 던진 예외(세션 형식 · 복사본 미인증)도 트레이스백을 찍어,
dry-run 에서 무엇을 해야 하는지가 그 밑에 묻혔다. 그런 예외는 한 줄로만 남기고
알림엔 원문을 한 번만 싣게 했고, BeOn 동기화도 같은 헬퍼(`tg_entities.prescribed_failure`
· `startup_failure_text`)를 쓰게 했다. 예상 못 한 예외는 여전히 트레이스백을 남기게
했다.

L8 하나는 남겼다. 동기화 유닛의 `TimeoutStartSec=600` 과 FloodWait 상한
(`TRADE_MAX_FLOOD_WAIT_S` 600초)이 겹쳐, 실행 도중 수백 초짜리 FloodWait 을 기다리면
systemd 가 알림 없이 프로세스를 죽일 수 있었다. 이 배치 이전부터 있던 설정이었고,
죽은 실행은 `finish_recovery` 에 닿지 못해 셈도 표식도 남기지 않았다. 포워드된
유닛은 inbox 로 들어가 다음 틱 후보에서 빠졌다. 실행 예산을 스크립트가 알게 하는
수정은 유닛 파일을 바꿔야 해서 별도 작업으로 제안했다.

다섯 번째 독립 리뷰(9794b0d..9745aa2 — 네 번째 라운드 반영분)가 그 셈을 다시
반증했다. 진전 있는 중단을 세지 않게 한 근거는 '남은 유닛 수로 유계' 였는데, 리뷰
B 가 그 근거를 무너뜨렸다. 포워드된 사본이 inbox 에 닿지 않으면(출처를 알 수 없는
포워드 · 트레이드 봇 장애) 같은 유닛이 매 틱 다시 포워드돼 진전처럼 보였고, 그
중단은 영영 세어지지 않았다. 그러면 같은 캡션이 6시간마다 비공개 채널에 다시 들어갈
수 있었다. 리뷰 C 는 자동 회수가 연속 실패 다섯 건에서 끊기는 것을 짚었다. 실패
덩어리 뒤의 유닛은 한 번도 시도되지 않은 채 재시도 셈만 올라 포기됐고, 포기 알림은
그 유닛까지 '포워드 못 한 id' 한 목록에 섞어 실패한 것처럼 적었다.

그래서 자동 회수는 연속 실패로 끊지 않게 했다. 자동 회수는 유닛 상한(100) 안이라
연속 실패 가드가 막으려던 '수천 건을 조용히 갈아 넘기기' 가 없었고, 체계적 장애는
'전체 실패' 완료 알림과 재시도 상한이 잡았다. 사람이 연 창은 전처럼 연속 실패 다섯
건에서 끊게 두었다. 셈에서는 '진전' 갈래를 지웠다 — FloodWait 이 아닌 중단은 포워드
수와 무관하게 셌다. 포기 알림은 실패한 id 와 중단으로 시도 못 한 id 를 두 목록으로
갈라 적게 했다. 자동 회수가 연속 실패로 끊기지 않게 되면서 중단 알림에 붙이던
'systemic' 해명 문장도 지웠다.

같은 리뷰가 셋을 더 잡았다. `run()` 이 알림을 판정 뒤로 미룬 뒤 `finally` 의
disconnect 가 던지면 `run()` 이 예외로 끝나 그 알림이 통째로 사라졌다(E) — 끊기
실패는 경고로 남기고 rc 와 알림을 지키게 했다. 판정 기록이 실패했을 때(F) 로그와
알림은 '다음 동기화가 회수 창을 한 번 더 쓴다' 고 단정했는데, 지문이 이미 기록돼
있고 표식이 없으면 다음 창은 기본 3일이었다. 그 두 문장을 남은 기록에 따라 갈리는
두 갈래로 고쳐 적었다. 재시도 횟수를 읽는 두 곳(셈 · 사유 문구)은 서로 다른 판정을
써, `"0"` 을 셈에서는 0 으로 읽고 사유에서는 '못 읽었다' 고 적었다. 한 판정
(`_count_readable`)으로 모았다. 배포전 셀프리뷰가 하나를 더 찾았다. 네 번째 라운드가
판정을 완료 알림에 붙인 뒤로(L6) 한 통이 '영구실패로 스킵된 unit' 과 '다시 훑는다
(1/3)' 를 같이 적었다 — '영구' 를 뺐다.

### 실수 #404

404. **운영 venv 가 아닌 인터프리터로 한 번 연 것이 운영 세션 파일을 옛 판이 못 읽는
    형식으로 올렸다 — 그 생성자 실패는 알림 밖이었다**(2026-09-24 나쁜양파 동기화
    `too many values to unpack (expected 5)`): telethon 은 세션 SQLite 를 열 때 제
    형식으로 **올린다**(1.45.0 = v8) — 운영 `.backfill-venv`(1.36.0 = v7)는 그 파일을
    생성자에서 못 연다. 유력한 경로는 내가 09-22 에 건넨 `.venv/bin/python` 명령이다
    (그 venv 의 판은 아직 안 쟀다, #165). 상태 파일을 공유하는 의존성은 **판을
    고정하고 여는 쪽이 형식을 잴 것** — `guarded_client` 가 못 읽는 형식은 깔 판을
    말하며 막고, 운영 세션을 올리는 것은 **운영 venv 가 고정판일 때만** 허용한다.
    못 잰 운영 세션은 비운영 인터프리터에 닫을 것 — 핫 저널은 읽기 전용으로 못
    재도 telethon 은 열어 올린다. 판은 숫자로 비교할 것(`1.45` = `1.45.0`).
    ⚠️ 판을 '어느 venv 인가' 의 대용으로 쓰면 다른 venv 가 마침 같은 판일 때
    뚫린다 — 대용이 아니라 그 자체(인터프리터 경로)로 가를 것. 명령은 **그
    유닛의 ExecStart 인터프리터**로 건넬 것(#316·#371). 생성도 알림 `try` 안에 둘
    것(#12). 핀은 깔려야 효력이 있다 — 당시 자동 배포는 pip 를 안 돌았고, 2026-10-04
    #432 부터는 trade 배포마다 핀과 마커를 대조해 운영 venv 에 깐다.

사용자가 VM 에서 #403 의 첫 실물 대조 명령(`cd ~/stock-trade && .backfill-venv/bin/python
trade/scripts/backfill_badonion.py --dry-run --since 2026-08-20 --find 텔레칩스`)을
돌렸고, 세션 복사 로그 바로 뒤에서 `telethon/sessions/sqlite.py` 64줄의 `ValueError:
too many values to unpack (expected 5)` 로 끝났다. 사용자는 "이거 고친것 같은데" 라고
물었다. 트레이스백의 경로는 `.backfill-venv` 안이었고, 그 venv 는
`trade/scripts/requirements.txt` 의 고정판 telethon 1.36.0 으로 깔려 있었다 — 고쳐진
적은 없었다.

그 줄은 1.36.0 이 `sessions` 행을 다섯 칸으로 푸는 자리였다. 1.45.0 은 세션 DB
형식을 v8 로 올리며 `tmp_auth_key` 열을 더했고(`_upgrade_database` 가 v7 이면 `alter
table sessions add column tmp_auth_key blob` 을 돌렸다), 파일을 열 때 옛 형식이면
그 자리에서 올렸다. 그래서 더 새 telethon 이 한 번이라도 연 파일은 1.36.0 의
생성자에서 여섯 칸이 되어 죽었다. 샌드박스의 telethon 1.45.0 으로 v7 파일을 열어
v8 로 올라가는 것을 재현했다.

누가 올렸는지는 재지 못했다. 가장 유력한 경로는 09-22 에 내가 건넨 `cd ~/stock-trade
&& .venv/bin/python -m trade.scripts.backfill_badonion --dry-run --show-irrelevant
--lookback-days 14` 였다 — `.venv` 는 루트 `requirements.txt` 의 `telethon>=1.34` 로
상한 없이 깔렸고, 그 무렵 dry-run 은 복사본이 아니라 라이브 세션을 열었다. 운영 유닛
넷(`deploy/trade-bot-{badonion,beon}-{sync,listener}.service`)은 전부
`.backfill-venv` 로 돌았는데, 그 명령은 그걸 확인하지 않고 쓰였다. 이 경로가 맞다면
6시간 동기화는 09-22 부터 매 틱 생성자에서 죽었다 — 그 생성은 알림 `try` 밖이라
폰에는 아무것도 오지 않았다.

고친 것: `trade/tg_entities.py` 에 `guarded_client` 를 두어 세션 파일의 DB 형식(읽기
전용 `mode=ro`)과 설치된 telethon 의 형식을 생성 전에 재게 했다. 파일이 더 새 형식이면
막고 깔 판(`telethon==1.45.0`)을 문장에 담았고, 고정판이 아닌 telethon 이 운영(라이브)
세션을 올리려 하면 막았다. 고정판이 올리는 것(운영이 판을 올린 경우)과 복사본, 재지
못한 경우는 막지 않았다. 고정판은 1.45.0 으로 올렸고 그 출처는
`trade/scripts/requirements.txt` 한 곳으로 두었다. 동기화 두 스크립트는 생성을 알림
`try` 안으로 옮겼고, 리스너 둘은 형식 불일치를 알린 뒤 EX_CONFIG(78)로 끝나게 했다 —
유닛의 `RestartPreventExitStatus=78` 이 재시작 루프를 막았다. 진단 둘
(`diagnose_badonion`·`diagnose_dedup`)도 같은 가드를 거치게 했고, 트레이드 운영
코드에 `TelegramClient(...)` 직접 생성이 남지 않았는지는 회귀가 디렉터리 전수로 쟀다.

아직 재지 않은 것은 VM `.venv` 의 telethon 판과 세션 파일들의 실제 DB 버전이었다.
사용자에게 읽기 전용 측정 명령과, 운영 venv 에 고정판을 까는 명령(`cd ~/stock-trade
&& .backfill-venv/bin/pip install telethon==1.45.0`) 뒤 리스너 둘을 재시작하는 순서를
건넸다. 자동 배포(`deploy/trade-auto-update.sh`)는 pip 를 돌리지 않았으므로 이 커밋의
고정판은 그 설치가 있어야 효력이 있었다 — 설치 전에 이 코드가 배포되면 가드가 설치
명령과 함께 알리게 했다.

네 번째 독립 리뷰(M1)가 가드의 판별 기준 자체를 반증했다. 나는 '고정판이 아닌 판' 을
'운영 venv 가 아닌 인터프리터' 의 대용으로 썼다. 그런데 NOAH `.venv` 는 상한 없이
`telethon>=1.34` 로 깔리므로 마침 고정판과 같은 판(1.45.0)으로 풀릴 수 있었고, 그 venv
로 돈 실행은 판이 같으니 통과해 운영 세션을 v8 로 올렸다 — 리뷰가 실물 telethon 으로
그걸 재현했다. 핀은 `git pull` 로 움직였지만 운영 venv 는 사람이 pip 를 돌려야
움직였으므로, 그 사이 운영 유닛이 옛 판인 창에서 이 사고가 그대로 재발할 수 있었다.
판별을 인터프리터 경로(`sys.executable` 에 `/.backfill-venv/` 가 있나)로 바꿨다. 운영
venv 가 아니면 판이 무엇이든 운영 세션을 올리지 못하게 했고, 운영 venv 는 고정판일
때만 올리게 했다. 실물 telethon 을 고정판으로 둔 채 다른 venv 경로에서 v7 세션을 열어
안 올라가는 것을 재는 회귀를 뒀다.

같은 리뷰의 낮은 결함 셋도 고쳤다. 운영 venv 인데 판이 고정판이 아니면 옛 안내는 그
venv 로 돌리라는 말뿐이었다 — 이미 그 venv 에 있는 사람에게는 소용이 없었다. L1 로
고정판을 깔라고 말하게 했다. 핀을 못 읽으면 안내 문장이 `telethon None` 을 고정판처럼
적었다 — L2 로 고쳤다. 세션 파일을 못 읽거나(핫 저널 · 손상 · version 행 없음)
telethon 판을 못 재면 가드는 조용히 통과했다. L3 로 막지는 않되 경고 로그로 말하게
했다. 그리고 `mode=ro` 는 이 라운드에 처음으로 발화 경로를 얻었다. 쓰다 죽은
트랜잭션의 핫 저널을 자식 프로세스로 만들어, 측정이 그 저널을 되돌리지 않는지(파일
바이트와 `-journal` 이 그대로인지) 쟀다. 앞 라운드에서 그 뮤테이션을 '동등' 으로
분류한 것은 재지 않은 분류였다. 리스너 둘 · BeOn 동기화 · dedup 진단이 운영 세션을
`live=True` 로 재는지 스파이로 고정했다 — 옛 스텁은 그 인자를 무시했다.
`TelegramClient` 의 어떤 별칭·속성 참조도 `guarded_client` 의 첫 인자 밖으로 새지
않는지는, 우회 픽스처로 검사 자체를 잰 AST 검사가 보게 했다.

다섯 번째 독립 리뷰가 가드에서 둘을 더 잡았다. A: 핫 저널이 남은 운영 세션은 읽기
전용 측정으로 형식을 못 쟀는데, 옛 판은 '못 잼 → 경고하고 통과' 라 운영 venv 가 아닌
인터프리터도 그 파일을 열었다. telethon 은 열면서 저널을 되돌린 뒤 제 형식으로
올렸다 — 리뷰가 고정판과 같은 판의 비운영 venv 로 v7 세션이 v8 로 올라가는 것을
재현했다. 비운영 인터프리터가 못 잰 운영 세션을 열려 하면 막게 했고, 운영 venv 와
복사본, 파일이 없는 경우(첫 인증)는 전처럼 통과시켰다. 실물 telethon 으로 핫 저널이
남은 v7 세션을 만들어 가드가 파일과 저널을 건드리지 않는지 쟀다. 운영 venv 는 못 잰
세션을 여전히 경고만 하고 열었다 — 운영 venv 의 telethon 이 고정판이 아니면서 핫
저널이 남은 세션을 여는 조합은 이 가드가 막지 못했고, 그 조합은 재지 않았다.

D: 판을 문자열로 비교해, 핀을 `telethon==1.45` 로 적으면 고정판을 깐 운영
venv(`1.45.0`)가 '고정판이 아니다' 로 막히고 이미 깔린 판을 다시 깔라는 안내가
나왔다. 핀 파서는 그 모양을 받았으므로 실제로 열린 경로였다. 판은 숫자로 비교하게
했고(`1.45` = `1.45.0`), 숫자가 아닌 판(rc 등)은 문자열 그대로 두었다. 파일이 더
새 형식일 때의 안내 두 갈래(운영 venv · 비운영)도 같은 비교를 쓰게 했다. 리뷰가 남긴
생존 뮤테이션(다른 SQLite 의 version 칸 · 운영 venv 경로의 이웃 디렉터리 · 역슬래시
경로)에는 픽스처를 더했다. 동기화 E2E 는 가짜 세션 파일의 형식을 못 재므로, 픽스처의
인터프리터를 운영 venv 경로로 두어 운영이 실제로 도는 모양을 따르게 했다.

### 실수 #406

406. **'수신 0건' 을 '못 받았다' 로 읽었다 — 조용히 버리는 게이트가 있으면 0 은 두
    갈래다**(2026-09-25 나쁜양파 27건 회수): 백필은 `forwarded 27 of 27` 인데 32분 뒤
    inbox 는 그대로였고 trade-bot 저널의 `ingested` 는 0 이었다. 채널·출처 게이트가
    로그 없이 `return` 해 '받고 버렸다' 와 구별되지 않았다(07-11 에 같은 게이트가
    68건을 버렸을 때 목록만 넓히고 버림은 조용히 뒀다, #12). 버림은 사유와 함께 적고,
    그 판인지 시작 줄 표식(`drop_log=on`)으로 밝힐 것 — 옛 판의 '버림 0건' 은 증거가
    아니다(#54). 갈래(미가동·409·웹훅·수신 종류·관리자·게이트·inbox 경로)는 명령
    넷으로 맞추지 말고 `trade.bot_health` 가 가르고(#252), '보냈는데 못 받음' 은
    매시간 health 가 두 저널을 대조해 알린다. ⚠️ allowed_updates 는 비워 두면 마지막
    설정이 남는다 — 매 시작에 명시할 것(#38). 저널 명령을 건넬 땐 토큰을 가릴 것
    (§Secrets) — 가림 이전 판이 찍은 getUpdates 줄엔 토큰이 평문이다. ⚠️ 독립 리뷰:
    '받았다' 는 수신 줄 + 게이트 버림이다(되포워드엔 원래 출처가 붙어 버려진다 — 버림을
    누락으로 세면 거짓 알림) · 판정은 지금 프로세스의 줄로 · 처리 중 예외도 조용한 갈래다.
    ⚠️ 2차: 수 대조는 무관한 수신·버림이 손실을 덮는다 — 직접 증거(예외 줄)는 수와
    무관하게 판정해야 한다.

사용자가 40일 회수(동기화 07:48:52~07:49:09 · 27건)와 수동 재실행(07:49:47~07:50:14 ·
27건) 뒤 두 가지를 돌렸다. 08:21 의 백필 dry-run 은 `already ingested: 15790` 으로
회수 전과 같았고 텔레칩스 유닛을 여전히 `to-forward` 로 찍었다. 같은 창의 trade-bot
저널에서 `ingested msg=` 줄은 0 개였다.

나는 직전 답의 판정표에 "to-forward + 0 이면 봇이 못 받은 것" 이라고 적어 두었다. 그런데
`trade/bot.py` 의 `on_channel_post` 는 채널 게이트(`_allowed_channel`)와 출처 게이트
(`_origin_matches`)에서 로그 없이 `return` 했다 — 그 0 은 '못 받았다' 와 '받고 버렸다' 를
가르지 못했다. 같은 게이트는 2026-07-11 에 나쁜양파 포워드 68건을 조용히 버린 적이 있었고
그때는 출처 목록만 넓혔다. 그 기록은 `trade/tests/test_bot_origin.py` 독스트링에 있었다.
#405 가 '비동기로 쓰는 inbox 가 아직 못 따라잡았다' 로 적은 것도 같은 전제 위에 있었다 —
32분 뒤에도 0 이었으니 지연이 아니었다.

두 게이트가 버릴 때 사유를 적게 했다. 출처 게이트는 건마다 origin 종류·chat·username·허용
목록을 적었고, 채널 게이트는 채널마다 프로세스당 한 번 적었다. 봇 시작 줄에 `drop_log=on`
을 붙여 그 판인지 저널이 말하게 했다. `run_polling` 에는 `allowed_updates=Update.ALL_TYPES`
를 넘겼다. 비워 두면 텔레그램이 마지막 설정을 계속 쓰므로, 같은 토큰으로 누가 한 번
channel_post 를 뺀 목록을 보냈다면 재시작해도 채널 글이 오지 않았다 — NOAH 봇은 이미
그렇게 넘기고 있었다.

`trade/bot_health.py`(`cd ~/stock-trade && .venv/bin/python -m trade.bot_health`)를
만들었다. 유닛 상태, 텔레그램(getMe·getWebhookInfo·getChatMember·원천 getChat), 실행 중
설정(지금 PID 의 시작 줄), 저널 창(폴링 상태코드·수신·버림·409), 릴레이 포워드와 수신의
대조, inbox 원천별 마지막 수신을 한 번에 재어 갈래를 말하게 했다. getUpdates 는 부르지
않았다 — 돌고 있는 봇과 409 로 부딪히고, 여기서 받아 간 업데이트는 봇이 못 보기
때문이었다. 원천을 getChat 으로 물은 이유는 출처 게이트가 사용자명으로 대조하기
때문이었다 — 원천이 사용자명을 바꾸면 릴레이는 세션 캐시(숫자 ID)로 계속 포워드하는데
봇은 그 글을 전부 버리게 되어 있었다. 같은 대조(`delivery_check`)를
`trade.scripts.health_check` 가 매시간 돌려, 보낸 만큼 못 받았으면 알리게 했다. 같은
누락은 6시간에 한 번만 알리게 했다.

그러다 트레이드 봇 저널의 getUpdates 줄에 봇 토큰이 평문으로 있다는 것을 코드로 확인했다.
httpx 가 요청 URL 을 INFO 로 찍었고 NOAH 봇과 달리 가리는 필터가 없었다 — watchdog 가 바로
그 줄로 폴링 생존을 재었으니 줄은 실재했다. 그래서 진단의 모든 출력에서 토큰 리터럴과 토큰
모양을 지웠고, 리스너 판정이 권하는 명령도 `systemctl status`(저널 꼬리를 같이 찍는다)
대신 `systemctl show` 로 바꿨다.

아직 재지 않은 것은 봇이 그 27건을 받았는지 받고 버렸는지였다. 운영 중인 봇은 버림을 적지
않는 옛 판이라 저널로는 답이 안 나왔고, 배포 전 텔레그램 쪽 상태(웹훅·수신 종류·관리자·원천
사용자명)는 사용자가 읽기 전용 명령으로 재야 했다.

독립 리뷰(a814a77..6f407d9)가 진단 자체의 결함을 짚었다. 첫째로 대조가 '포워드 한 건 = 수신
줄 한 줄' 을 전제했는데, BeOn 은 AWAKE 플러스 같은 다른 채널의 글을 그대로 되포워드했고
텔레그램은 포워드의 포워드에도 원래 출처를 달았다. 봇은 그 글을 출처 게이트에서 버렸고, 버림을
'못 받음' 으로 센 대조는 매번 거짓 누락이 되었다. BeOn 동기화는 inbox 에 없는 글을 다시
포워드하므로, 캡션 무시 목록에 안 걸리는 되포워드는 동기화마다 다시 포워드되게 되어
있었다(코드로 확인한 것이고 운영에서 몇 번 그랬는지는 재지 않았다). 버림을 받음으로 세고, 릴레이 원천의 글을 버린 것만 따로
세어 알리게 했다. 원천이 사용자명을 바꿨을 때를 위해 릴레이가 접속 직후 찍는
`source(marked)=` 줄에서 원천 ID 를 배웠다.

둘째로 재시작 전 프로세스의 409·버림을 지금 판정에 섞었다. 판정은 MainPID 의 줄로 하고 그 전
것은 메모로 말하게 했다. 막 뜬 프로세스는 첫 폴링 전이라 멈춤과 같은 창만큼 봐 주었다. 셋째로
받은 글을 처리하다 예외가 나면 그 글은 수신 줄도 버림 줄도 없이 사라졌고, 에러 핸들러가 없어
PTB 기본 문구만 남았다. 봇에 에러 핸들러를 달아 핸들러 예외(메시지 번호 포함)와 폴링 오류를
한 줄 표식으로 가르게 했고, 수신 줄이 없는 번호의 예외는 누락의 원인으로 읽게 했다.

넷째로 백필 'done' 줄은 실행 끝에 찍히는데 봇 저널을 같은 창으로 읽어, 창 첫머리에서 끝난
실행의 수신을 못 셌다. 수신은 같은 PID 의 접속 줄부터 세고 봇 저널은 30분 앞부터 읽게 했다.
매시간 알림의 중복 방지 표식이 하나라 6시간 동안 다른 누락도 막혔으므로 누락마다 표식을 두었다.

비밀값 쪽에서는 NOAH 봇이 몇 달 전부터 httpx 로그의 토큰을 가리고 있었는데 트레이드 봇에는
그 선례가 옮겨지지 않았다. 포매터로 옮겨 트레이스백까지 가렸고, PTB 가 토큰 거절 예외 문구에
토큰을 싣는 경로(인터프리터가 직접 찍는 트레이스백)도 진입점에서 받아 같은 포매터를 거치게
했다. ⑦ 명령줄은 가린 뒤에 자르게 했고, `systemctl status trade-bot` 을 권하던 두 곳은 진단
명령으로 바꿨다. 리뷰가 남긴 생존 뮤테이션 13종에는 픽스처를 더했다 — 그중 셋(릴레이 로그
형식·로거 이름·유닛 목록)은 손으로 적은 픽스처가 형식 변경을 축복하던 것이라 소스와 `deploy/`
에서 파생하게 했다.

2차 독립 리뷰(6b005d9..e5b528a)가 넷을 더 짚었다. 첫째로 예외로 놓친 글(수신 줄이 없는
번호)을 누락이 보일 때만 ❌ 로 읽었는데, 수 대조는 번호로 짝을 짓지 않아 같은 창의 다른 글 —
아직 기다리는 새 포워드의 수신이나, 첫 리뷰 반영으로 받음에 넣은 남의 글 버림 — 이 그 손실을
덮었다. 리뷰 재현에서 진단은 통과 판정 옆에 '지금 대조엔 그 글로 빠진 것이 없다' 는 거짓 메모를
달았고 매시간 알림은 조용했다. 그 줄 자체가 증거이므로 수 대조와 무관하게 판정하게 했다. 봇이
예외 줄에 포워드 출처를 버림 줄과 같은 규약으로 싣게 했고, 진단은 릴레이 원천이면 ❌, 출처를
적지 않는 판의 줄이면 ❓, 직접 쓴 글·다른 출처면 메모로 말하게 했다. 매시간 알림도 그 글을
알리게 했다.

둘째로 재시작을 걸친 백필(배포가 봇을 재시작하는 동안 sync 가 돈 경우)에서, 사건은 끝 시각으로
'지금 몫' 에 넣고 수신은 재시작 뒤부터 세어 옛 프로세스가 받은 몫을 버렸다. 27건이 다 inbox 에
있는데 판정은 '텔레그램이 일부를 전달하지 않았다' 로 끝났다. 잰 시작(같은 PID 의 접속 줄)이
재시작 전이면 그 시작부터 두 프로세스의 수신을 같이 세게 했다. 다만 접속 줄이 창 밖이라 30분을
짐작한 시작은 경계를 넘지 않게 했다 — 처음엔 짐작도 넘게 짰다가, 재시작 전에 잃은 글이 지금
프로세스의 누락으로 둔갑하는 것을 기존 회귀가 잡았다.

셋째로 매시간 알림의 표식을 '창 안 첫 포워드' 로 만들어, 끊김이 이어지면 표식이 매시간 바뀌어
같은 포워드를 두 번씩 알렸다. 리뷰 재현에서는 12시간에 12통이었고 포워드마다 두 통이었다. 알린
사실(포워드 사건·버림·예외)마다 신원을 파일에 적고 다음 실행은 아직 안 알린 사건만으로 다시
대조하게 했고, 그러자 각 포워드가 정확히 한 알림에만 실렸다. 버림 때문에 나간 알림에 그 창의
포워드 사건까지 '알렸다' 로 적으면 기다리는 새 포워드의 수신이 잠시 덮은 누락이 영영 안
알려졌으므로, 포워드 사건은 누락을 알렸을 때만 적게 했다. 넷째로 수신을 세려고 30분 앞부터
읽은 봇 저널로 판정까지 해, 사용자가 `--since` 로 뺀 409 가 '지금' 의 ❌ 가 됐다. 저널을 두 번
읽어 판정은 사용자의 창으로, 넓힌 것은 수신 대조에만 쓰게 했다.

그 밖에 문서 둘이 코드와 달랐다. 봇의 로그 틀(`_LOG_FORMAT`)을 진단의 계약이라 적었지만 진단은
메시지 본문만 읽었고, '재시작 전 예외는 메모로 말한다' 고 적었지만 그런 메모가 없었다(이번에
더했다). 백필 'done' 사건엔 구조적으로 0 인 '마지막 포워드 뒤 수신' 수는 뺐다. 리뷰가 남긴 생존
뮤테이션(B07·B12·B13·B21·H01·V04·T07·KF02 등)에는 픽스처를 더했다 — KF02 는 가림 검사가 낱말
'sed' 를 부분문자열로 찾아 'used' 같은 낱말에 속던 것이었다. 반영분에 뮤테이션 50종을 태웠고
처음엔 셋이 살아남았다. 그중 하나는 치환이 코드를 바꾸지 않은 내 명세 실수였고, 둘은 픽스처가
눈이 멀어 있었다 — 짐작한 시작의 옛 사건이 옮겨 오는 경우와, 두 번 읽는 저널이 같은 줄을 돌려주는
가짜라 수신을 좁은 창으로 세도 통과한 경우였다. 픽스처를 더해 셋 다 잡았다.

### 실수 #419

419. **가드를 거는 import 가 다른 가드를 껐다 — 그리고 'TTL 이 같으면 함께 넘어간다' 는 재지 않은
    약속이었다**(2026-09-25 #417 독립 리뷰 M1·M2): 운영 캐시를 테스트 밖으로 돌리려고 루트 conftest 가 대상
    모듈을 **import** 하자 `bot.market_overview` 의 `import yfinance` 가 진짜 yfinance 를 먼저 올려
    `bot/tests` 의 모의(`if _mod not in sys.modules`)가 조용히 빠졌다 — 183건은 그대로 통과했다. 테스트
    인프라의 import 도 부작용이다: 대상이 **import 될 때** 건다(meta_path finder — 무거운 모듈 목록은 다음
    것을 놓친다, #24). 그리고 스파크·헤드라인이 같은 TTL 이라 '같은 재생성에서 함께 넘어간다' 고 적었는데
    두 사본의 나이는 따로 돌았다(다른 프로세스가 헤드라인만 갱신 · 한쪽만 실패하면 날짜가 바뀔 때까지) —
    리뷰 실측으로 헤드라인 2026-08 옆에 2026-07 창의 차트가 섰다. 두 값을 맞추는 건 수명이 아니라 **기간
    대조**다: 같은 주기 계열만 대조하고, 낡으면 다시 묻고, 못 닿으면 비운다(#33·#160). ⚠️ 재현 계수도
    틀렸다(16 실패 + 3 통과 ≠ 21, 그중 13건은 새 이름이 없어 난 AttributeError) — 합과 **실패 사유**까지
    셀 것(#45·#79).

### 실수 #421

421. **테스트의 운영 홈 오염을 '발견한 경로 목록'으로 막고 있었다 — 재 보니 90개 테스트가
    131가지를 쓰고 있었다**(2026-09-27 #417 후속): 가계부 갈아쓰기 · 모의투자 가짜 체결 ·
    `auto_audit.jsonl` 삭제 · 캐시 mtime 밀기(운영 TTL 연장). 목록 대신 구조로(#24·#119): 루트
    conftest 가 import 시점에 HOME 을 임시 디렉터리로 옮기고(모듈 상수가 따라온다 · `.env` 자동
    로드도 끈다) 그래도 실제 홈을 쓰면 감사 훅이 막는다. ⚠️ **막았다 ≠ 보였다** — 앱의
    `except Exception` 과 표준 라이브러리(`makedirs(exist_ok=True)`)가 그 예외를 삼킨다(실측) →
    기록해 두고 fixture 가 실패시킨다(#12·#315). 예외로 막는 가드는 "삼키는 호출부 앞에서 무엇이
    남나"를 물을 것. 자식은 같은 소스로(#38·#401) · 테스트 밖 쓰기는 세션 실패(#54) · 레포가 홈
    안이면(VM) 가장 긴 루트가 이긴다. ⚠️ 경로 판정은 정규화가 남기는 표기(`//x` 는 리눅스에서
    `/x`)와 예외의 다른 자리(`PYTHONPYCACHEPREFIX` 면 `.pyc` 가 `__pycache__` 밖)까지 잴 것.
    ⚠️ 스위치를 켰다 ≠ 꺼졌다 — 옛 python-dotenv 는 그 변수를 모른다(동작으로 잴 것, #25).
    ⚠️ E2E 가 #401 의 구멍도 잡았다 — 중첩 세션에선 두 자식 가드가 서로를 잇다 재귀해 손자
    프로세스의 가드가 0개였다.

측정(2026-09-27): 테스트마다 쓰기·삭제·이름변경·sqlite 연결을 기록하는 일회성 감사 훅(`sys.addaudithook`)
플러그인으로 세 트리를 돌렸다. (테스트, 이벤트, 경로) 131쌍 · 테스트 90개가 나왔다. `~/.tradingagents` 에선 가계부
`budget.json` 을 갈아 썼고(`.bak`·`.tmp` 이름변경, `TestEmptyHoldingsGuard` 2건), 모의투자 `paper/portfolio.json`·
`audit.jsonl` 에 가짜 체결을 남겼고(`TestE1KisTradingAdapter` 3건), `paper/auto_audit.jsonl` 에 줄을 더하거나
(`TestPaperAutoSignals` 3건) 지웠고(`TestPaperTrading::test_snapshot_equity_dedupes_by_date` 의 `pt.reset()`),
`dart_call_budget.json` 과 캐시 `kind_ir`·`krx_alert`·`twse_flow` 를 썼고, `fsc_cache` 의 KOFIA 사본 mtime 을 밀어
운영 TTL 을 늘렸다. `~/.trade` 에선 `run_ledger.json`·`.scan_notified.json`·`.scan_probe.json`(`CoverageGuardTests`)과
공유 페이지 `dashboard/share/2026-04.html`(`RefreshSignalsGateTests` 5건)을 썼고, 나머지 60여 건은 `hs_map`·`ignored`
의 `mkdir(exist_ok=True)` 였다. 전후 스냅샷(크기·mtime·inode)은 감사 훅 기록과 같은 파일만 가리켰다 — 자식·C 쓰기
누락은 없었다.

`_redirect_disk_caches`(17줄 목록 + 지연 finder)는 지웠고, 그 목록을 가리키던 안내("오염을 관측하면 한 줄 추가")도
같이 고쳤다(#286). `.env` 는 python-dotenv 1.2 의 공식 스위치 `PYTHON_DOTENV_DISABLED=1` 로 껐다 — `load_dotenv()` 만
꺼졌고 `dotenv_values` 는 그대로였다. 판정은 가장 긴 일치 루트로 갈랐다 — VM 은 레포(`~/stock`)가 홈 안이었고, 회귀의
가짜 홈은 허용 `/tmp` 안이었지만 더 길어서 보호됐다. 막은 쓰기는 `PermissionError`(운영체제가 거절할 때와 같은 타입)로
막고 기록했다. 앱의 `except Exception` 과 표준 라이브러리 `os.makedirs(exist_ok=True)`·`Path.mkdir(exist_ok=True)`(이미
있는 디렉터리)가 그 예외를 삼키는 것을 실측으로 봤다 — 테스트를 실패시킨 건 fixture 가 읽은 기록이었다. 테스트 창
밖(수집 시점 import·테스트 사이 스레드)의 기록은 세션 끝에서 따로 말하게 했고 종료 코드도 실패로 바꿨다. 자식은
sitecustomize 가 conftest 두 함수의 소스를 그대로 실행해 같은 가드를 걸었고, 중첩 pytest 세션은 바깥 세션이 심은 자식
가드를 꺼서 넘겨받았다(넘겨받지 않는 뮤테이션에선 기록이 바깥 파일에 적혀 안쪽 세션이 범인을 못 봤다). 비용은
matplotlib 폰트 캐시 재생성이 프로세스당 0.2초였고 `tests/` 전체는 269초였다.

E2E 가 옛 구멍 하나를 잡았다(#401 부터): 바깥·안쪽 세션의 자식 가드 디렉터리가 둘 다 `PYTHONPATH` 에 있으면
sitecustomize 가 서로를 `exec` 로 이어 실행하다 `RecursionError` 가 났고, `site.py` 가 그걸 삼켜 손자 프로세스엔
네트워크 가드까지 하나도 없었다. 중첩 세션의 손자에서만 나서 그전엔 아무도 못 봤다. 첫 줄 표식으로 우리 파일은
잇지 않게 고쳤다.

셀프리뷰가 구멍 하나를 더 찾았다: 홈이 심볼릭 링크(`/home/x` → `/data/x`)면 `Path.home().resolve()` 로 만든
실경로가 링크 표기 루트와의 문자열 비교를 빠져나갔다. 루트를 두 표기(abspath·realpath)로 두었고, 홈 안 레포는 링크
표기로도 허용했다 — 레포 루트는 `resolve()` 로 구해 실경로만 알았다. 경로마다 `realpath` 를 푸는 판은 모든 `open` 에
디렉터리 단계마다 lstat 을 붙여서 택하지 않았다. XDG 변수를 지우는 판정도 가드의 판정을 그대로 쓰게 바꿨다 — 홈 밖을
가리키는 `*_HOME` 은 그대로 뒀다.

리뷰를 기다리는 동안 구멍 둘을 더 쟀다. 운영자가 `PYTHONPYCACHEPREFIX` 를 실제 홈 안에 두면 `.pyc` 가
`__pycache__` 없는 경로로 왔고, 세션에서 모듈을 처음 import 한 테스트가(실측 1 passed · 1 error) 막힌 기록 때문에
실패했다. 가드가 그 접두 아래도 `__pycache__` 와 같은 인터프리터 캐시로 보게 했다. 그리고 `os.path.abspath` 는
선두 `//` 두 개를 그대로 남겨서 `//root/x` 가 `/root/x` 를 쓰면서 루트 비교를 빠져나갔다. 경로를 접어서 비교하게
했다 — 루트 쪽은 `realpath` 표기가 이미 `//` 를 접어서(3.10~3.13 실측) 같은 정규화를 해도 결과가 같았다.

독립 리뷰(`0beaf23`)는 Blocking 없이 Medium 셋과 Low 일곱을 냈고, 전부 다시 재서 반영했다. python-dotenv 1.0.1
에선 `PYTHON_DOTENV_DISABLED` 가 먹지 않아 중첩 세션의 `.env` 차단 테스트가 실패했는데, 이 세션을 재던 테스트는 변수만
봐서 통과했다. conftest 가 임시 `.env` 를 실제로 읽혀 보고 스위치를 모르는 판이면 `load_dotenv` 를 갈아 끼우게 했고, 자식
sitecustomize 에도 같은 소스로 실었다. 판정만 재던 회귀는 세션이 자식에게 넘기는 허용 목록을 보지 않아서 레포를 목록에서
빼도 통과했다 — 레포가 홈 안인 VM 모양에선 그 뮤테이션이 `.pytest_cache` 를 막아 빨간불이었다. 셸의 `TRADE_DATA_DIR` 이
실제 홈을 가리키면 trade/tests 99건이 빨간불이었고(쓰기는 막혔다), XDG 와 같은 판정을 `TRADE_*`·`TRADINGAGENTS_*` 에
걸었다. 환경을 지운 자식은 가드가 없었고, 세션이 보호·허용·기록 값을 sitecustomize 에 구워 두게 했다. 반영 뒤 실물 1.0.1 ·
실제 홈을 가리키는 `TRADE_DATA_DIR` · `HOME=/` 세 재현이 전부 통과했고, 뮤테이션 74종 중 등가 하나를 뺀 73종이 잡혔다.

결과: 세 트리가 전부 통과했다. 전후 스냅샷에서 실제 홈 변경은 0건이었다(이전 판은 17개 변경 · 2개 생성). 빈 임시
홈에서 깨지는 숨은 의존(앞 실행이 남긴 운영 상태에 기대던 테스트)은 없었다. 못 보는 축(#274)으로 남긴 것은 레포
체크아웃 안의 쓰기(VM 에선 운영 NOAH 체크아웃) · C 확장이 직접 여는 파일(sqlite 는 연결한 파일만 잡혔다 — `ATTACH DATABASE`·
`VACUUM INTO` 와 3.12 이하 `dbm` 은 못 봤다) · 감사 이벤트가 없는 `os.mkfifo`·`os.mknod` · `dir_fd` 상대 경로 · 파이썬이 아닌
자식과 `PYTHONPATH` 까지 지운 자식 · conftest 가 올라오기 전의 코드와 `unittest`·`--noconftest` 실행 · 세션이 끝난 뒤(atexit)
쓰기와 나중에 도는 플러그인의 세션 끝 쓰기 · 지킬 홈과 같은 자리의 레포·임시 디렉터리 · 실제 홈 읽기 · 홈 밖에 둔 링크를
거친 쓰기였다.

### 실수 #422

422. **'조회했음' 표시를 먼저 세우고 값을 나중에 채우는 1회 캐시는 병렬 호출자에게 빈 값을
    준다**(2026-09-28 `fcf_audit` VM 출력 — `KRX_ID/KRX_PW 미설정` 바로 뒤 `KRX 로그인 완료`):
    `env_key` 가 `_TRIED` 에 표시한 뒤 `.env` 를 읽어, 그 사이 같은 키를 물은 워커가 '조회했는데
    없었다' 로 읽었다(재현: 16스레드 중 15개 빈 값). 진단은 그걸 '첫 조회가 실패해 캐시됨' 이라
    **재지 않은 원인**으로 불렀다(#165·#187b). 확인·조회·대입은 **한 락 안에서**, 진단은 상태를
    **그 락 안에서** 읽는다. 같은 함수의 `_remember` 는 #416 이 잠갔는데 바로 위 표시는 안 봤다 —
    한 함수에 락을 걸 땐 그 함수의 다른 공유 상태도 셀 것. 형제 `dart_client` 도 같았다(#38·#147).
    ⚠️ '운영은 안 탄다' 를 `bot` 유닛만 보고 적었다 — `stock-trade/.env` 를 싣는 trade 대시보드
    (스레드 서버)가 이 경로를 탈 수 있다(독립 리뷰). 영향 범위는 그 경로를 부르는 **모든** 유닛으로 셀
    것(#24).
    ⚠️ 경합 테스트는 **락이 풀리는 순간**에 끼어들 것 — 조회 '도중' 끼어들기는 대입을 락 밖으로
    옮겨도 통과했다(GIL 때문에 20회 중 1회만 걸렸다 — 내 뮤테이션은 지연을 넣어 창을 넓혀서
    잡혔다. 뮤테이션은 실제 변형 **그대로**, #91c). 싱글턴은 마지막 대입만 재면(#91b) 옛
    판에서도 통과했다 — **호출자가 받은 것 전부**를 잰다.

2026-09-28 10:48 KST 에 #396(FCF 교차출처 ② 정의차) 확인용으로 드린 `python -m bot.scripts.fcf_audit
181710.KS` 가 VM 에서 ② 8줄을 전부 통과로 찍었는데, 같은 출력 위쪽에 `pykrx: KRX_ID/KRX_PW 미설정 —
KRX_PW: …/.env: 값 있음(길이 11) — 지금 다시 읽으면 있다(첫 조회가 실패해 캐시됨: 실행 cwd·.env 생성
시점 확인)` 이 찍혔고 바로 다음 줄에 pykrx 가 `KRX 로그인 시도 … KRX 로그인 완료` 를 찍었다. 같은
프로세스·같은 cwd·같은 파일이라 '첫 조회 실패' 가 설 자리가 없었다. pykrx 는 로그인하면서
`os.getenv("KRX_ID"/"KRX_PW")` 를 읽으므로 그 시점엔 환경에 값이 있었다. 즉 조회는 성공했고, 경고는
조회가 끝나기 전에 나왔다. 09-07(#294, 같은 `fcf_audit`)과 08-23(#191 '수집 시점에 로그인 전 … 뒤쪽에서는
로그인 성공')도 같은 모양이었는데, 그때는 각각 '첫 조회 실패 캐시(cwd·.env 생성 시점)' 와 '.env 로드
순서' 로 적었다. 둘 다 경합을 재지 않은 설명이었고, 그날 실행을 따로 재지는 못했다.

샌드박스에서 가짜 `.env`·가짜 HOME 으로 프로세스마다 새로 20회 쟀다. 16스레드를 배리어로 동시에
출발시켜 `krx_login_ready()` 를 부르자 20회 전부 16개 중 15개가 False 였고 경고가 15번 찍혔다. 1회
경고 플래그도 확인과 표시가 떨어져 있었다. 단일 스레드는 0건이었다. 형제도 같았다 —
`dart_client._dart_key_from_env_file` 은 16개 중 15개가 빈 값이었고(20회 중 19~20회), `get_dart()` 의
최종 싱글턴은 재현마다 20회 중 1~10회 키 없이 굳었고(스레드 전환 간격에 따라 달랐다),
`dart_feed._dart_api_key` 는 16개 중 14개가 None 이었다. `dart_feed` 는 `env_key` 를 먼저 부르므로
뿌리가 같았다. 키가 정말 없을 때 옛 판은 16스레드에 경고를 16번 냈고 고친 판은 1번 냈다. 고친 판은
네 재현 모두 20회 전부 0건이었다.

`python -m bot.…` 운영 유닛 18개는 전부 `EnvironmentFile=/home/higgack/stock/.env` 였고 봇 본체는
import 때 `load_dotenv()` 를 불렀다 — 환경이 먼저 차 있어 `env_key` 가 첫 분기에서 돌아갔다. 처음엔
여기까지만 보고 '운영은 안 탄다' 고 적었는데, 독립 리뷰가 trade 대시보드를 찾았다.
`trade-bot-dashboard` 는 `stock-trade/.env` 만 싣는 스레드 서버였고 회사 리포트가 `get_dart()` 를
불러, 그 파일에 DART 키가 없으면 `_dart_key_from_env_file` 이 `~/stock/.env` 를 읽었다. trade 코드의
안내 문구도 DART 키를 `~/stock/.env` 에서 찾으라고 적고 있었다. 재시작 뒤 첫 회사 리포트 요청 둘이
겹치면 옛 판은 키 없는 싱글턴을 프로세스 내내 굳힐 수 있었다. VM 의 `stock-trade/.env` 에 키가
있는지는 재지 못했다. DART 매출 수집 작업은 `~/stock/.env` 를 먼저 환경에 싣고 한 스레드로 돌아
이 경로를 타지 않았다. 사람이 돌리는 진단·프로브에서는 진 워커가 pykrx 조회를 건너뛰었고 DART 는
`인증키 누락` 이 됐고, 진단은 그걸 틀린 사유로 설명했다.

`env_keys._TRIED_LOCK`(RLock) 안에서 재확인·표시·조회·환경 대입을 한 번에 하게 했고, 기다린 호출이
앞 조회의 결과(환경)를 보게 했다. `env_diag` 는 `(환경, _TRIED)` 를 그 락 안에서 읽게 했다 — 읽기만
하므로(#30·#264) 진단이 재는 대상은 바뀌지 않았다. `pykrx_client` 의 1회 경고는 확인·표시를 락
하나로 묶었다. `dart_client._dart_key_from_env_file` 은 읽기 전체를 `_ENV_KEY_LOCK` 안으로 옮겼다.
전역 락 안에서 파일을 읽게 되어 다른 키의 첫 조회도 그동안 기다리게 됐는데, 키마다 한 번이고 로컬
디스크라 그대로 뒀다.

`tests/test_env_key_race_20260928.py` 에 처음 8건을 두었다. 조회 도중에 다른 스레드가 끼어들게
해서(조회 함수를 감싸 그 안에서 두 번째 호출을 띄웠다) 시간 경합에 기대지 않았고, 증상 쪽은
`test_log_redaction_20260925` 의 선례대로 배리어 16스레드와 스레드 전환 간격 1µs 를 썼다. 옛 코드(base
세 파일)로 돌리자 3회 전부 7건이 실패하고 1건이 통과했다 — 통과한 1건은 진짜 캐시된 실패가 여전히
이름으로 불리는지 보는 반대 증거였다. 첫 판의 뮤테이션 6종은 전부 잡혔는데, 그중 환경 대입을 락 해제
뒤로 옮긴 판은 대입 앞에 0.05초 지연을 넣어 창을 넓힌 것이었다. 첫 판의 싱글턴 테스트는
마지막에 대입된 싱글턴만 재서 옛 판에서도 통과했고, 호출자가 받은 것 전부를 재게 고쳤다.

독립 리뷰는 코드가 옳다고 봤지만 새 테스트가 못 잡는 변형 넷을 찾았다 — 지연 없이 환경 대입을
락 해제 뒤로 옮기기, `env_diag` 의 조회 여부를 늘 참으로 고정하기, `.env 폴백 실패` 경고 지우기, 조회 여부만
락 밖에서 읽기였다. 첫째는 조회 도중 끼어들기로는 20회 중 1회만 걸렸다. 메인 스레드가 GIL 을 쥔 채
대입까지 끝냈기 때문이었다. 락이 풀리는 순간 다른 스레드가 끝까지 도는 스파이(`_ReleaseSpy`)와
테스트 넷을 더해 넷 다 3회 모두 잡혔고, 처음 6종도 그대로 잡혔다. 워커 예외를 삼키던 테스트 헬퍼는
예외를 모아 단언하게 고쳤고, 기존 회귀 하나가 `KRX_ID` 를 세션에 남기던 것(실측 'realval')도
복원되게 고쳤다. 리뷰는 확인했다던 사유 하나도 바로잡았다 — '실패였다면 폴백 실패 경고가 찍혔어야
했다' 는 추론이었는데, `_dotenv_lookup` 은 파일 없음·키 없음·빈 값에 오류를 안 돌려줘서 그 경고는
원래 안 찍혔다.

이번에 고치지 않은 것도 있었다. `get_dart()` 는 동시 첫 호출에서 여전히 클라이언트를 둘 만들 수
있었다 — 둘 다 키가 있고 하나는 버려져 해가 없어서 잠그지 않았다. `dart_feed` 의 자체 `.env`
폴백(`_ENV_TRIED`)은 `env_key` 가 빈 값을 낸 뒤에만 도는 두 번째 읽기라 그대로 뒀다. 값 캐시는
`env_keys._TRIED`·`dart_client._ENV_KEY_TRIED`·`dart_feed._ENV_TRIED` 셋이 전부였고, 리뷰가 더 훑은
`*_WARNED` 여섯 곳과 `_RATING_IMPORT_WARNED` 는 키가 정말 없을 때 경고를 중복으로 낼 뿐이었다.

### 실수 #423

423. **배포는 디스크만 바꾼다 — 상시 프로세스의 재시작 조건이 그 import 폐포를 안 덮으면 옛 코드로
    돈다**(2026-09-28 #422 fix 뒤 trade 대시보드를 손으로 재시작): 조건이 `trade/*.py` 뿐이라 함수 안에서
    부르는 `bot.dart_client` 가 바뀐 배포에 재시작되지 않았다(#11). 상시 유닛 7개 중 넷이 같았다(#38).
    유닛은 `deploy/*.service` 에서 파생하고(#24) 조건이 폐포를 덮는지 회귀가 잰다 — 폐포는 자기 가족만
    함수 안 import 까지(남의 가족까지면 유닛마다 200여 파일), 리스너가 남의 가족으로 가는 간선은 사유와
    함께 끊고, 폐포보다 넓은 부류는 사유와 함께 선언한다. 메모리에 캐시되는 repo 데이터도 같이 건다.
    ⚠️ 재시작을 늘리면 **살아 있는지도** 볼 것 · 멈춰 둔 리스너는 되살리지 말 것(리스너 셋에 같은 가드).
    ⚠️ 한 파일을 두 설치기가 쓰면 **같은 줄을 같은 순서로** — 설치기가 자기 sudo 권한 줄을 지우고 있었고,
    설치기 호출을 무조건 통과시킨 가짜 sudo 가 그걸 가렸다(가짜는 진짜만큼 엄격할 것, #291).
    ⚠️ 빈도는 얕은 클론에서 세지 말 것(독립 리뷰). 소스로 재는 배선 회귀는 셸 동작을 못 본다 — 가짜
    sudo 로 돌리자 설치기가 바꿀 게 없으면 trade-bot 재시작 전에 끝나는 결함이 나왔다.

2026-09-28 #422 fix(aae6ea6 — `bot/env_keys.py`·`bot/dart_client.py`·`bot/pykrx_client.py`)를 배포한 뒤 사용자가
VM 에서 `sudo /bin/systemctl restart trade-bot-dashboard` 를 손으로 쳤다. trade 체크아웃의 auto-update 는 그 커밋을
받았는데(`merge-base --is-ancestor aae6ea6 HEAD` → 반영됨) 대시보드 재시작 조건이 `^trade/[^/]+\.py$` 뿐이었고, 그
커밋은 trade 파일을 하나도 안 바꿨다. 대시보드는 기업 리포트(`trade/company_report.py`)와 DART 매출
(`trade/dart_revenue.py`)에서 **함수 안에서** `bot.dart_client` 를 불러서 그 서버는 옛 경합 코드로 계속 돌았다.
2026-06-12 에 대시보드 조건을 `trade/*.py` 전체로 넓힌 이유와 같은 병이 한 층 옆(bot)에 남아 있었다.
`RuntimeMaxSec=86400` 이라 하루 안에는 저절로 풀렸겠지만, 그 하루는 '배포했는데 안 고쳐졌다' 로 보였다.

같은 질문을 상시 유닛 전부에 던졌다. `deploy/*.service` 중 oneshot 이 아닌 것은 7개였다 — 봇 둘(stock-bot ·
trade-bot, 게이트를 넘은 배포마다 무조건 재시작) · 대시보드 둘 · 리스너 셋이었다. 각 진입 모듈에서 import 를 AST 로
따라가 재시작 조건과 대조하자 넷이 새고 있었다. trade 대시보드는 bot 모듈 9개와 `trade/scripts` 의 4개(리포트·DART 매출
경로의 `customs_alert`·`probe_dart_revenue` 등)가 조건 밖이었다. BeOn 리스너는 스크립트 한 파일만 봐서 자기가 최상위에서 import 하는
`trade/tg_entities.py`(#258 FloodWait 처리) · `trade/listener_health.py` · 패키지 `__init__.py` 가 조건 밖이었다.
#411 에서 나쁜양파 리스너만 고치고 형제는 안 봤다. NOAH 대시보드는 `trade.kg_candidates` 등 trade 7개 ·
TradingAgents 41개 · bot 하위 패키지 2개(`bot/scripts/probe_progress.py` · `bot/screener_themes/`)가 조건 밖이었다.
DAJU 리스너(`bot.daju_watch`)는 재시작 조건이 **아예** 없었다. 파서(`bot/daju_parse.py`)가 바뀌어도 옛 파서로 새
형식 알림을 '무관 메시지' 로 버릴 수 있었고, 메시지마다 부르는 블로그 재생성(`bot.dashboard.regenerate_blog_index`)이
옛 렌더러로 blog.html 을 덮을 수 있었다. 최근 30일 base 142커밋 중 101개가 DAJU 의 폐포를 바꿨는데 그 프로세스에는 한
번도 안 실렸다.

폐포를 어디까지 따라갈지가 설계의 대부분이었다. 함수 안 import 까지 전부 따라가자 허브 셋(`bot.dashboard`·
`bot.market`·`bot.daily_kr_flow`)의 함수 안 import 때문에 유닛마다 bot 131~157 · TradingAgents 58(전부) 모듈이 됐다
(trade 유닛 넷은 131, NOAH 셋은 133·154·157). 그
판으로 조건을 만들었다면 모든 상시 프로세스가 모든 배포에 재시작했고, TradingAgents 만 바뀐 배포까지 trade 채널에
배포 알림이 갔을 판이었다 — 사용자가 2026-06-11 에 막은 그 알림이었다. 최상위 import 만 따라가면 aae6ea6 의
경로(함수 안의 `bot.dart_client`)를 놓쳤다. 그래서 **자기 가족**(진입 모듈이 사는 trade·bot·tradingagents)의 모듈은
함수 안까지, **남의 가족** 모듈은 최상위만 따라가기로 했다. 그 코드 경로는 이 유닛의 것이었고, 남의 헬퍼 하나를
부르는 유닛이 그 모듈의 다른 함수까지 부른다는 근거는 없었다. 이 판에서 trade 대시보드는 trade 68 · bot 9 모듈이었다.

정책은 유닛 종류마다 달랐다. 대시보드는 재시작해도 잃는 게 메모리 캐시뿐이라 닿는 가족 전체를 덮게 했다 — NOAH 대시보드의
2026-06-11 선례('bot/*.py 전체로 넓혀 클래스 자체 제거')를 따랐다. 리스너는 재시작마다 텔레그램 연결을 다시
맺으므로 폐포를 덮되, 다른 가족으로 가는 간선은 사유와 함께 끊을 수 있게 했다. 나쁜양파의 `trade/stock_link.py →
bot/market.py`(종목 링크 렌더, 리스너 경로가 안 부름 · #411 의 `bot_mods == {"bot/market.py"}` 를 옮긴 것)와 BeOn 의
`listen_beon.py → bot/daily_kr_flow.py`(`--why` 진단에서만 부름)가 그 둘이었다. 새 간선이 생기면 폐포가 조건 밖으로
나가 실패하게 해서 결정을 강제했다. DAJU 는 정적 폐포에 bot 최상위 192개 중 123개가 들어(블로그 재생성이 `bot.dashboard`
를 거쳤다) NOAH 대시보드와 같은 조건을 쓰게 했다 — 첫 판은 이것을 'bot 전부' 라 적었고 델타 리뷰가 재서 바로잡았다. 대신 **돌고 있을 때만** 재시작하게 했다 — 미설치·세션
미인증(exit 78)·운영자 중지 상태를 배포가 되살리지 않게 했다. 재시작하는 사이에 온 알림은 형제 trade 리스너와
달리 주기 sync 가 없어 놓칠 수 있었다. 최근 30일이면 136회 재시작이었고 그 공백의 길이는 재지 않았는데, 옛 코드가
새 형식을 영영 버리는 위험보다 작다고 보고 이쪽을 택했다.

`deploy/trade-auto-update.sh` 의 대시보드 조건에 `bot/*.py`·`trade/scripts/*.py` 를 더했고 BeOn 조건은 나쁜양파와
같게 했다. 셀프리뷰가 데이터 축을 하나 더 찾았다 — 첫 판의 음성 대조는 `trade/data/reinforce_approved.csv` 로는
재시작하지 않는다고 적었는데, 코드를 읽어 보니 `mti_companies._REINFORCE_APPROVED_CACHE` 가 그 CSV 를 메모리에
캐시하고 오버레이의 mtime 만 봤다. repo CSV 만 바뀐 배포에도 대시보드는 옛 목록을 쥐고 있었을 판이었고, 그
판정은 재지 않은 단정이었다. `trade/data/` 의 파일 4개는 전부 읽는 모듈 소스에 이름이 그대로 나왔으므로 폐포 모듈이
이름으로 가리키는 데이터를 조건에 걸게 했고, 두 대시보드(NOAH 쪽은 `trade/kg_candidates.py` 가 같은 CSV 를
읽었다)와 DAJU 의 조건에 `trade/data/` 를 더했다. 두 trade 리스너의 폐포가 읽는 repo 파일은 `trade/scripts/requirements.txt`
하나였고(`tg_entities.pinned_telethon` 이 부를 때마다 읽었다), 나머지는 `~/.trade` 였다. `deploy/auto-update.sh` 는 `DASHBOARD_CHANGED` 를 `CODE_CHANGED` 로 바꿔 trade 최상위·TradingAgents·bot
하위 패키지까지 넓혔고, 그 조건과 VM 직접 push 경로에서 `restart_daju_listener` 를 부르게 했다. `deploy/install.sh`
의 sudoers drop-in 에 `restart daju-listener` 줄을 더했다. 이 배포 자체가 `deploy/*.sh` 를 바꿔서 설치기가 drop-in 을
심게 돼 있었고, 이 배포를 처리하는 건 옛 스크립트라 새 조건은 다음 배포부터였다.

`tests/test_restart_closure_20260928.py` 30건을 두었다. 유닛 파생(정책 표와 양방향) · 폐포 덮기와 양성 대조(유닛마다
실제 실행 경로의 모듈) · 서버의 가족 전체 덮기 · 끊는 간선(실재·교차 가족·리스너만) · 음성 대조(테스트·문서·데이터·
주기 백필) · 배선(변수의 if 블록이 그 유닛을 재시작 · 직접 push 경로 · sudoers 줄) · 합성 패키지로 폐포 계산 자체를
쟀다. 옛 스크립트로 돌리자 trade 대시보드 폐포 중 13개와 데이터 4개가 조건 밖으로 나왔고 그 안에 aae6ea6 의 두 파일이 다 있었다.
뮤테이션 25종이 전부 겨냥한 테스트에서 잡혔다. #411 의 나쁜양파 폐포 회귀(`trade/tests/test_listen_badonion_vouch.py`)는
폐포 계산이 두 벌이 되지 않게(#38) 이 파일로 옮겼고, 그 단언(양성 대조 · 20개 이상 · 음성 대조 · bot 은 한 간선뿐)은
전부 여기로 왔다.

고치지 않은 것도 있었다. 동적 import(`importlib`·`__import__`)는 폐포에 안 잡혔다 — 대시보드와 DAJU 는 가족 전체를
덮어 같은 가족 안이면 무해했고, 두 trade 리스너의 폐포엔 없었다. 다른 가족 모듈의 함수 안 import 가 유닛이 덮지
않는 가족으로 번지는 경우도 못 봤다. 데이터 파일은 이름으로 찾으므로 이름을 조립해 읽는 모듈은 못 봤다.
재시작 뒤 생존 확인은 3초 창이라 그 뒤에 죽는 프로세스는 배포 알림에 안 잡혔다. 생존 확인은 기동만 봤다 — 재시작을 부른
모듈이 함수 안 import 면(trade 대시보드의 `bot.dart_client`, DAJU 의 `bot.dashboard`) 첫 요청·메시지 때 올라와서, 그 모듈이
깨져도 확인은 통과했다. trade-bot 게이트는
`trade/tests/` 만 바뀐 배포에도 봇을 재시작했다 — 이번 범위 밖이라 그대로 뒀다.

배포 전 독립 리뷰가 셋을 잡았다. 첫째로 문서의 재시작 빈도가 얕은 클론에서 센 값이었다. `git log --since=30.days`
가 shallow 경계에서 잘려 창이 18.4일이었고, 경계 커밋은 `git show --name-only` 에 전 파일을 추가한 커밋으로 잡혀 모든
수가 1씩 부풀었다. 경계를 넘도록 이력을 더 받고 창 시작 커밋의 부모가 있는지 확인한 뒤 커밋마다 부모와 diff 해
다시 셌다. 최근 30일(2026-08-31~09-28 KST) base 142커밋에서 trade 대시보드는 32→130회(폐포를 바꾼 커밋 62 · 옛
조건이 놓친 것 31), BeOn 은 3→31회(4 · 1), NOAH 대시보드는 114→136회(100 · 0), DAJU 는 0→136회(101 · 101)였다.
NOAH 대시보드는 이 창에서 놓친 배포가 없었다 — 폐포를 바꾼 100커밋이 전부 `bot/*.py` 도 바꿨다. BeOn 은 폐포를
바꾼 커밋이 4개뿐인데 31회 재시작하게 됐다. 나쁜양파(#411)와 같은 넓은 조건이라 정적 폐포가 못 보는 경로까지 덮었고,
재시작 사이 글은 2시간 주기 sync 가 회수했다.

둘째로 DAJU 는 재시작 뒤 살아 있는지 보지 않았다. 옛 판은 배포가 그 프로세스를 안 건드려 낡았지만 살아 있었는데, 새
판은 새 코드가 기동에서 죽으면 `Restart=on-failure` 로 조용히 다시 뜨기만 했을 판이었다. 3초 뒤 `is-active` 를 보고
알리게 했고, 실패 사유는 권한 부재와 재시작 자체의 실패로 갈랐다. 형제 trade 재시작(대시보드·리스너 둘)에도 같은
확인을 붙였다 — 이미 있던 `sleep 3` 한 번을 같이 썼다.

셋째로 배선 회귀가 소스 텍스트만 읽어서 리뷰가 만든 스크립트 뮤테이션 20종이 전부 통과했다. 주석을 매칭했고, if
블록이 else 가지까지 포함했고, 조건 변수의 재대입이나 diff 범위는 안 봤고, sudoers 는 인자를 잘라 비교하면서 두
설치기의 권한을 합집합으로 봤다. 두 스크립트를 임시 bare 저장소에서 가짜 sudo·systemctl 로 돌리는 하네스를 두고
재시작된 유닛이 예측과 같은 집합인지 보게 했다. 가짜 sudo 는 `-n` systemctl 을 설치기의 권한 줄과 글자 그대로
대조했다. 그 하네스가 첫 실행에서 운영 결함을 하나 찾았다. 설치기(`install-trade-units.sh`)는 바꿀 게 없으면 SUMMARY
줄 없이 끝났는데, trade 스크립트가 그 출력에서 SUMMARY 를 grep 하다 `set -eo pipefail` 로 trade-bot 재시작 전에 멈췄다.
다음 tick 은 LOCAL==REMOTE 라 다음 trade 관련 배포가 올 때까지 새 코드가 안 실릴 수 있었고, `|| true` 한 줄로 고쳤다. 리뷰 반영분은 뮤테이션
39종(리뷰가 옛 판에서 통과시킨 20종 포함)이 전부 겨냥한 테스트에서 잡혔다.

같은 리뷰가 작은 것들도 짚었다. `echo | grep -q` 는 pipefail 아래에서 목록이 파이프 버퍼를 넘으면 SIGPIPE 로 조건이
0 이 됐고(57KB 에서 10회 중 1회 · 190KB 에서 10회 전부), git 은 비ASCII 경로를 따옴표로 감쌌다. 변경 목록을 한 번 구해
here-string 으로 grep 하고 `core.quotePath=false` 를 붙였다. DAJU 실패 알림의 HTML 이스케이프를 bash 치환으로 쓰자
bash 5.2 의 patsub_replacement 가 `&lt;` 를 `<lt;` 로 만들어서 sed 로 바꿨다. 진입점이 아닌 모듈의 `__main__` 블록을
최상위로 세던 과대추정도 고쳤고, trade 대시보드의 bot 모듈은 12개가 아니라 9개였다.

배포 직전 델타 독립 리뷰(`cb01fe7..eabe181`)가 Medium 셋과 Low 열을 더 짚었다. 뮤테이션 35종 중 11종이 살아남았고
그중 넷은 문서가 '잡힌다' 고 적은 축이었다. 첫째로 두 trade 리스너에는 DAJU 의 '돌고 있을 때만' 가드가 없었다 — 멈춰 둔
리스너를 배포가 다시 켰고, 이 PR 이 붙인 생존 확인이 그때마다 '재시작 후 active 아님' 을 보냈을 판이었다. 같은 가드를
두 리스너에 옮겼다. 둘째로 `install-trade-units.sh` 는 자기 NOPASSWD 줄을 빼고 `higgack-trade-services` 를 덮어썼다.
한 번 돌고 나면 trade-auto-update.sh 가 `sudo -n` 으로 그 설치기를 못 불렀고, NOAH `install.sh` 가 넷째 줄을 되살릴 때까지
trade 유닛 변경 배포는 '설치 권한 없음' 으로 끝났다. 두 타이머 중 어느 쪽이 먼저 도는지는 커밋마다 우연이었다. 하네스의
가짜 sudo 는 systemctl 만 권한과 대조하고 설치기 호출은 무조건 통과시켜서 그 결함을 가렸다. 설치기가 install.sh 와 같은
네 줄을 같은 순서로 쓰게 했고(내용이 같아져 두 설치기가 파일을 번갈아 다시 쓰는 일도 없어졌다), 가짜 sudo 는 `-n` 명령
전부를 운영 경로로 되돌려 대조하게 했다. 레포가 쓰지 않는 운영자 1회 권한(NOAH 설치기를 root 로 부르는 줄)만 하네스에
따로 적었다. 셋째로 형제 셋의 생존 확인 중 BeOn 하나만 테스트가 태웠고 trade-bot 자체가 죽는 실패 알림은 비어 있었다.

Low 열도 반영했다. trade 형제와 설치기의 실패 알림은 원인과 상관없이 '권한 없음' 이라 적었는데, DAJU 처럼 권한 부재
(sudoers 를 다시 심는 명령)와 명령 자체의 실패(이스케이프한 원문)로 갈랐다. 권한 갈래는 sudo 의 영어 문구로 판정하므로
두 스크립트가 sudo 를 `LC_ALL=C` 로 부르게 했고, 하네스는 한국어 로캘로 돌아 그 접두가 빠지면 갈래가 틀어졌다. 설치기가
'no changes' 로 끝나면 알림이 '자동 설치 완료' 라 적던 것을 없앴다. NOAH 의 `deploy/` 변경 경로는 install.sh 로그가 `/tmp`
에 박혀 테스트가 피했는데, 경로를 `STOCK_INSTALL_LOG` 로 열고 실행 가능한 가짜 install.sh 를 커밋해 태웠다. 가짜 sleep·
`is-active` 가 sudo 와 한 사건 기록에 남아서 재시작 뒤 기다렸다가 확인하는 순서를 쟀다. 배포 스크립트가 하네스가 가로채는
명령을 절대 경로로 부르지 않는지, 하네스가 훅에서 물려받은 `GIT_*` 를 걷어내는지도 쟀다. 재시작 조건이 폐포보다 넓은
부류는 사유와 함께 선언하게 했다 — 리뷰가 BeOn 조건에 `bot/scripts` 를 더한 변형이 예측과 같이 넓어져 통과했었다. 델타
리뷰가 잰 바로는 DAJU 의 30일 136회 재시작 중 35회가 정적 폐포 밖 변경 때문이었고, 폐포 안 동적 import(`highlow_render`·
`screener_themes` 레지스트리·`audit_sweep`·`daily_kr_flow`)가 그 넓은 조건의 근거로 남았다. 반영분은 뮤테이션 46종(리뷰가
살려 보낸 11종 · 새 축 18종 · 옛 배터리 17종 재실행)이 전부 겨냥한 테스트에서 잡혔다.

### 실수 #426

426. **보고서가 이미 고친 표본을 '고칠 것' 으로 실었다 — 관측이 어느 파서에서 나왔는지
    몰랐고, 값이 나와도 그 줄을 지우는 경로가 없었다**(2026-10-02 수주잔고 격주 보고서):
    원장 줄에 파서 지문(import 시점)을 찍고, 값이 나오면 그 분기 줄을 지우고, 보고서는
    발송 직전에 옛 파서의 줄을 지금 파서로 다시 본다(#364·#365 · §Automation-first).
    표본은 고치기 전에 **배포된 파서**에 태울 것(#92).
    ⚠️ 표 끝은 `_cut_table` 하나가 정하고 모든 판정이 그걸 쓸 것(#38). 태그를 벗긴 표엔
    마침표가 없다 — `[^.]` 창은 표를 건너 각주까지 가니 분류 어구는 대상 자신에 묶을 것.
    ⚠️⚠️ 단위는 **그 표에 붙은 캡션**이 정한다 — 앞 표의 원화 캡션을 빌리지 말 것(6,000천USD
    → 60억원, #55). 같은 묶음(머리행 소캡션·연속 캡션)만 건너뛰고 묶음 밖 캡션이 하나라도
    있으면 빈칸 — 사이 표의 것인지 이 표의 것인지 글자로는 못 가른다(가르는 판정을 두 번
    만들어 두 번 다 틀린 숫자를 냈다).
    ⚠️ 항등식이 0 이하로 맞으면 원천 값이다 — 부분열 탐색으로 넘어가 다른 잔고를 지어내지
    말고, 그 판정은 파서와 같은 관문을 걸을 것(#35).
    ⚠️ 양성 픽스처는 재는 갈래 **하나만** 맞을 것 — 다른 갈래가 대신 맞으면 그 갈래를
    지워도 통과한다(#91b). 스텁은 운영이 낼 수 있는 값만 돌려줄 것 — `get_dart()` 는 키
    없이도 참이라 그 뒤 `if not dart` 는 base 19곳에서 도달 불가였다.

2026-10-02 격주 보고서는 수주잔고 미스 25건(종목 14개)을 다섯 갈래로 나눠 갈래마다 원문 발췌를 200자씩 한 건 실었다. 발췌를 base 파서와 고친 파서에 각각 태워 갈래마다 원인을 갈랐다. 391710(헤더에 기초·수주총액 열 없음, 9건)은 이미 고쳐진 관측이었다 — base 파서가 그 발췌를 4,015백만원으로 읽었고, 그 형태를 처음 읽게 한 4열 롤링 파서(PR 1285)는 09-19 03:42 에 배포됐다. 원장 줄의 '기록 09-19' 는 고친 날과 같은 날이라 날짜로는 배포 전후를 가를 수 없었다. 원장 줄을 지우는 경로는 발췌가 없는 줄만 다시 보는 `--refill` 하나뿐이었고, 차트 조회가 같은 분기에서 값을 내도 그 줄은 남았다.

078340(헤더에 기납품·매출 열 없음, 7건)은 진짜 결함이었다. 발췌는 투자부동산 변동표에서 시작해 다음 절 제목 `4. 매출 및 수` 에서 끊겨 있었다. 정기보고서의 표준 절 제목(`4. 매출 및 수주상황`)으로 이으면 base 파서가 관측된 갈래를 글자 그대로 냈다 — 표의 `반기말금액` 속 `기말` 이 120자 뒤 그 제목의 `수주` 를 문맥으로 빌려 잔고 라벨이 됐다. 발췌만 넣으면 옛 판도 `미공시` 를 냈고, 그래서 잘린 발췌 그대로 쓴 첫 재현은 옛 판에서도 통과했다.

091340(헤더 통과 · 합계행 0값 검산실패, 3건)의 표는 칸이 전부 `-` 인 빈 표였다. 옛 빈 표 판정은 합계 라벨 뒤 120자를 표 끝을 안 자르고 읽었고, 관문 진단(`_gate_stage`)은 같은 표를 잘라서 봤다. 발췌는 `- - 5. 위험` 에서 끊겨 있었고 발췌만 넣으면 옛 판도 빈 표로 봤다 — 다음 절의 번호 항목(`(1) …`)을 덧붙여야 관측된 갈래가 글자 그대로 나왔다. 실제 꼬리는 발췌 밖이라 재지 못했다. 실측 캡션은 `(단위 : )` 였는데, 09-18 픽스처는 'VM 실측 발췌 그대로' 라고 적어 놓고 그 캡션을 `(단위 : 백만원)` 으로 바꿔 두었다. 그 한 군데가, 같은 빈 표가 앞 표의 캡션을 빌리면 빈 표로 가고 못 빌리면 `단위없음` 으로 가는 갈림을 가렸다.

195870(헤더는 통과 · 합계행 없음, 2건)의 원문은 "수주총액, 기납품액 및 수주잔고에 대한 공개는 … 영업기밀에 해당되어 … 구체적 기재를 생략" 한다고 밝혔다. 사유가 길어 기존 미공시 어구의 30자 창을 넘었고, 그래서 base 진단은 그 선언을 못 알아보고 합계행을 찾았다.

000670(헤더 통과 · 합계행 3값 검산실패, 4건)의 캡션은 `(단위 : M/T, 천㎡, 천개 / 백만원)` 이었다. 맨 스케일 차단은 한글·영문만 봐서 `천㎡` 의 `천` 을 금액 단위로 읽었다 — base 의 `_unit_mult` 는 이 발췌에 1,000 을 돌려줬고 고친 판은 1,000,000(백만원)을 돌려줬다. 검산은 열 사이 항등식만 봐서 그 1,000배 차이는 검산 실패에 가려져 있었다. 09-18 실측 수치는 245,858 − 264,255 = −18,396 으로 항등식은 맞았지만 잔고가 음수였고, 그 수치가 합계행이었는지 품목 행이었는지는 기록이 말하지 않았다.

고치는 중에 갈래 밖의 결함이 하나 더 나왔다. 옛 `_unit_mult` 는 금액 캡션만 훑어 그중 가장 가까운 것을 썼고, 표 자기 캡션이 외화·수량·빈 캡션이면 그걸 건너뛰고 앞 표의 원화 캡션을 빌렸다. 재현에서 `(단위 : 천USD)` 표를 `(단위 : 백만원)` 매출 표 뒤에 두자 6,000천USD 가 60억원으로 읽혔다. 검산은 열 사이 항등식만 봐서 그 오답을 통과시켰고, `_UNIT_MULT` 위 주석은 "매칭되지 않으면 None 을 돌려 그 표를 통째로 버린다" 고 적고 있었다.

고친 것은 이랬다. 원장 줄에 파서 지문(`ps`)과 합계행 발췌(`exs`)를 실었고, 값이 나온 조회는 그 분기의 개선 여지 줄을 지웠다(`시계열이상` 은 남겼다). 격주 보고서는 발송 직전에 `refresh_misses` 가 옛 파서의 줄과 발췌 없는 줄을 지금 파서로 다시 봤다 — CLI `--refill` 과 같은 `refill_rows` 를 썼고 상한은 40건이었다. 옛 줄은 이번에 원문을 읽었을 때만 지웠고, 그건 09-18 독립 리뷰 B1 이 세운 규율이었다. 다시 못 본 줄은 보고서가 따로 셌고 발췌 머리줄에 '옛 파서' 를 붙였다. 일반 라벨의 뒤쪽 문맥과 빈 표 판정은 `_cut_table` 이 자른 표만 봤고, 빈 표 판정을 단위 판정보다 앞에 뒀다. `_unit_mult` 는 마지막 금액 캡션 뒤에 콜론 있는 캡션이 하나라도 있으면 None 을 돌려줬다. 캡션 차단은 CJK 호환 블록(U+3300–33FF)과 `%`·`‰` 를 같이 봤고, 같은 캡션 뒤쪽에 `원` 이 붙은 금액 단위가 있으면 그쪽을 썼다. `잔고0이하` 갈래는 파서와 같은 관문(시작·납품 열, 금액 단위, 합계행)을 걸었을 때만 나왔고 원장에 안 남았다. 원장 쓰기는 스레드 락과 프로세스별 임시 파일로 바꿨다 — 차트 한 장이 분기 넷을 병렬로 조회했고, 이제 성공한 조회도 원장을 고치게 됐다. `production_format_probe` 는 고칠 수 없는 사유 목록을 `NON_FIXABLE_REASONS` 에서 가져왔다.

재현 테스트 68건을 base 에 태우자 52건이 실패하고 16건이 통과했다 — 통과한 16건은 고친 뒤에도 그대로 참인 반대 증거와 '391710 은 base 파서가 이미 읽는다' 는 확인이었다. 뮤테이션 1차 36종에서 31종이 잡혔다. 살아남은 넷 중 셋(다른 자리를 무시하는 변형 · 관문을 지운 변형 · 0 을 빼는 변형)은 경계 테스트를 더해 2차에서 잡혔고, 나머지 하나는 `drop_fixable` 의 사전 확인을 지운 변형이라 결과가 같았다 — 비용 최적화였다. 건너뛴 1종(M08)은 편집기가 `㌀-㏿` 이스케이프를 실제 문자로 바꿔 앵커가 0건이었고, 이스케이프로 되돌린 뒤 2차에서 잡혔다. 2차 5종은 전부 잡혔다. 배포전 셀프리뷰에서는 새 '옛 파서 관측' 계수가 `시계열이상` 줄까지 세는 것을 찾았다 — 그 줄은 원문 없이 기록돼 재조회가 안 건드리는데, 경고는 `--refill` 이 갱신한다고 적었다. 재조회 대상과 계수가 같은 술어(`refetchable`)를 쓰게 고쳤고, 그 뮤테이션 3종도 잡혔다. 셀프리뷰가 하나를 더 찾았다. `get_dart()` 는 키가 없어도 클라이언트를 돌려줬고(`DartClient` 에 `__bool__` 이 없었다), 그래서 새 재조회의 '키 없음' 갈래와 CLI 여섯 서브커맨드의 같은 검사가 운영에서 한 번도 발화할 수 없었다. 첫 테스트는 `get_dart` 가 `None` 을 돌려주는 스텁으로 그 갈래를 태워 통과했었다. 키를 직접 보는 `dart_ready` 를 두고 재조회와 CLI 가 같이 쓰게 했고, 실물 `DartClient(api_key="")` 로 일곱 갈래를 태웠다. 같은 모양의 검사(`dart = get_dart()` 뒤 같은 함수의 `if not dart`)는 AST 로 세어 base 에 19곳이었고 이번에 CLI 여섯 곳을 고쳤다(새 재조회는 처음부터 `dart_ready` 를 썼다) — 나머지 13곳(대시보드·스냅샷·형제 프로브)은 범위 밖으로 남겼다. 첫 판 문서는 그 수를 'grep 19곳' 으로 적어, `dart=None` 을 인자로 받아 실제로 발화하는 검사(`quarterly_infographic`·`dart_production` 의 비-KR 경로)와 섞었다.

체크포인트(ac56296) 뒤 배포 전 독립 리뷰가 결함 넷과 문서 오류 여럿을 찾았다. 첫째, 새 영업기밀 갈래의 창은 `[^.]` 였는데 태그를 벗긴 표 본문에는 마침표가 없었다 — 머리행의 `수주잔고` 부터 표 밑 각주(`※ 고객사명은 영업비밀에 해당하여 기재를 생략하였습니다`)까지가 한 문장으로 이어졌고, 못 읽은 표가 `명시적미공시` 로 숨으면서 그 분기의 개선 여지 줄까지 지워졌다. 그 갈래를 `수주잔고(에 대한|의)? 공개·공시·기재` 에 묶었고, 195870 원문은 그대로 맞았다. 둘째, `_unit_mult` 는 금액 캡션과 라벨 사이의 콜론 캡션을 전부 자기 캡션으로 봤다 — 머리행 소캡션(`수량(단위 : 대)`), 연속 캡션(`(단위 : 백만원)(단위 : 대)`), 사이 표의 캡션(`판매경로 (단위 : %)`)이 base 가 맞게 읽던 표를 빈칸으로 만들었다. 귀속을 표 경계(숫자 행·합계·`※`·윗 절 제목)로 갈랐고, 금액 토큰 앞 창을 20자에서 40자로 넓혀 `(단위 : 중량-천톤, 면적-천㎡, 수량-천개, 금액-백만원)` 도 읽었다. 셋째, 재조회 루프의 사유 분리(` · `)·`원문미제공` 줄 지우기·예외 때의 보존·한 줄 지우기의 락, 빈 표 판정의 `-` 조건, 음수 판정의 관문 셋, 합계행 발췌의 자리·이스케이프·폭은 테스트가 없어 지워도 통과했다. 넷째, `합계없음` 판정만 안 잘린 원문을 봐서 사유 `형식미지원` 과 상세 `합계행 없음` 이 갈렸다.

리뷰는 base 부터 있던 결함도 하나 찾았다. 다 납품한 수량·금액 쌍(`합 계 5 1,000 5 1,000 0 0`)은 금액쌍 항등식이 잔고 0 으로 맞았는데, 파서가 거기서 멈추지 않고 부분열 탐색으로 넘어가 `[1,000, 5, 1,000]` 을 1% 안에서 맞춰 잔고 1,000(10억원)을 냈다. 표가 말하는 항등식이 0 이하로 맞으면 부분열 탐색을 안 하게 했고, 진단은 그 표를 `잔고0이하` 로 갈랐다. 그 밖에 지문은 처음 부를 때 쟀었다 — 배포가 파일을 바꾼 뒤 재시작에 실패한 프로세스가 새 지문을 찍을 수 있어 import 시점으로 옮겼다. 봇 태스크는 받을 사람(chat_id)을 재조회 뒤에 확인했었고, 그 확인을 앞으로 옮겼다. `production_format_probe` 는 판정이 바뀌었는데 판(11)을 안 올렸었고, 12 로 올렸다. 09-18 빈 표 픽스처는 실측 캡션 `(단위 : )` 로 되돌렸다.

비용도 쟀다. 합성 문서(잔고 라벨 41곳)의 미수집 경로는 400만 자에서 base 3.0초, 검토본 4.6초였다 — `_unit_mult` 가 라벨 자리마다 문서를 처음부터 다시 훑었고, 검토본은 그 호출을 늘렸다. 훑는 범위를 캡션 창(4,000자)과 여유 200자로 묶자 0.9초가 됐고, 1,200만 자에서는 8.3초·12.6초·2.3초였다. 테스트 슈트가 녹화한 파서 입력 184개에서 검토본과 고친 판의 판정은 `합계없음` 5건만 달랐다 — 한국항공우주 픽스처 넷은 설명문 속 `기말잔고` 자리라 잘린 표에 합계행이 없었고, 하나는 값이 나오는 표였다.

배포전 셀프리뷰가 하나를 더 찾았다. 새 아래 항목 판정(`_SUBITEM`)은 앞 글자를 안 봐서 머리행 각주 표식 `수주총액(주1)` 의 `1)` 에도 걸렸고, 같은 표의 소캡션 `수량(단위 : 대)` 이 자기 캡션이 돼 표가 빈칸이 됐다 — 검토본의 넓은 차단에도 있던 갈래였다. 앞이 공백일 때만 항목 머리로 봤다.

새 회귀 43건을 더해 111건이 됐다. base 에서는 78건이 실패했고 검토본에서는 18건이 실패했다 — 고친 결함 15건과, 영업기밀 갈래만 떼어 재는 예문 검사 3건이었다(검토본엔 그 갈래의 상수가 없었다). 뮤테이션 42종은 1차에서 39종이 잡혔다. 살아남은 둘(`의`·`공시` 를 지운 변형)은 양성 예문이 다른 갈래(`수주잔고 … 기재하지 않`)에도 맞아 그 자리를 재지 못한 탓이었고, 영업기밀 갈래에만 맞는 예문으로 바꾸자 잡혔다. 건너뛴 1종은 앵커가 두 정규식에 같이 있었고, 줄 전체로 앵커를 바꾸자 잡혔다. 셀프리뷰의 `_SUBITEM` 변형을 더한 43종이 최종 판에서 전부 잡혔다.

리뷰 반영분(e9a7fc4)을 배포하기 전 셀프리뷰가 결함을 하나 더 찾았다. 리뷰 M1 을 고친 판은 한 경계 판정(`_spans_tables`)을 두 자리에 같이 썼다 — 금액 캡션과 뒤 캡션이 한 묶음인지 가를 때와, 그 캡션과 라벨 사이에 다른 표가 끼었는지 가를 때였다. 뒤쪽 판정이 합계·`※`·윗 절 제목·문장 끝까지 '다른 표' 로 봐서, 자기 외화 캡션 바로 아래에 각주(`※ 환율 미적용`)·문장(`외화 계약 기준입니다.`)·아래 절 제목(`가. 국내`)·합계 머리칸(`구 분 국내 해외 합계`)이 오면 그 캡션을 사이 표의 것으로 넘기고 앞 표의 원화 캡션을 빌렸다 — 재현에서 5,000천USD 가 50억원으로 읽혔고, 검토본 ac56296 은 같은 입력에 빈칸을 냈다. 앞쪽 판정은 반대로 좁았다. 앞 표가 `해당사항 없음` 뿐이고 절 제목도 없으면 묶음이 안 끊겨 같은 오답이 나왔다. 두 판정으로 갈랐다 — 묶음 경계(`_group_break`)는 넓게(합계·`※`/`☞`·윗 절 제목·문장 끝·`없음`/`없습니다`·아래 항목·본문 칸 하나), 빌릴 근거(`_body_between`)는 좁게(본문 칸 둘 이상, 연도 꼴과 항목 번호 제외)로 했다. 빌리는 쪽만 틀린 숫자를 낼 수 있었으므로 틀릴 때 빈칸 쪽으로 틀리게 했다. 빈 칸 자리표시자는 행 리더(`_row_values`·`_runs`)와 같은 집합(`_DASHES`)을 쓰게 했고, 행 리더의 `―` 는 그때까지 재는 테스트가 없었다. 연도 꼴을 빼는 근거로 녹화 입력의 네 자리 이상 숫자를 쟀다 — 862개가 전부 콤마 묶음이었고 콤마 없는 네 자리는 0개였다. 연도 머리행 모양 자체는 실측 사례가 없었다.

그 판(커밋 전)에서 새 회귀 20건을 더해 131건이 됐다. e9a7fc4 에서는 10건이 실패했고 전부 빌리는 쪽의 오답 재현이었다. base 에서는 96건이 실패했다. 녹화 입력 184개에서 e9a7fc4 와 그 판의 판정(값·진단·상세·단위)은 한 건도 다르지 않았다. 뮤테이션 28종은 전부 잡혔고, 실패한 테스트는 모두 그 판정을 겨냥한 것이었다.

그 판을 커밋하기 전에 다시 독립 리뷰에 걸었고, 리뷰는 결함 일곱을 찾았다. 둘은 캡션 귀속이었고 base 부터 있던 오답이었다. 좁힌 판정(본문 칸 둘 이상)은 주석형 표의 자기 행을 사이 표로 읽었다 — 계약잔액 공시 표(`(단위 : 천USD)`)는 자기 행(`수주잔고, 기초 2,377 …`)이 라벨 `수주잔고, 기말` 보다 앞에 와서, 그 행들이 자기 외화 캡션을 사이 표의 것으로 만들고 앞 매출 표의 원화를 빌리게 했다(2,177천USD → 21.77억원). 넓힌 판정은 머리행뿐인 표를 못 끊었다 — 국내 표가 머리행(`구 분 수주총액 기납품액 수주잔고`)만 있고 곧바로 `[해외]`·`□ 해외`·`<해외>`·`○ 해외`·`(해외)`·`가) 해외`·`② 해외` 와 자기 외화 캡션이 오면 묶음이 이어져 그 캡션을 건너뛰었고, 6,000천USD 가 60억원이 됐다. 셋은 이번 PR 이 들여온 오답이었고 base 는 맞게 읽었다. e9a7fc4 는 금액 토큰 앞 창을 콜론 없는 `단위` 에도 40자로 넓혀, 산문(`판매 단위가 다른 품목은 … 천원 미만은 절사`)과 머리행(`품목 단위 수주수량 … 단가(천원)`)의 `천원` 을 캡션으로 읽었다 — 6,000백만원이 600만원이 됐다. 영업기밀 갈래는 다른 대상을 말하는 각주(`수주잔고의 공시와 관련하여 발주처명은 … 공개하지 않습니다`·`수주잔고 기재 기준: … 발주처는 영업기밀로 생략`)에도 맞아 표를 `명시적미공시` 로 숨겼다. 비고 열에 0 이 붙은 행(`1,000 (400) 600 0`)은 4열로 읽으면 더하는 열이 음수인 채 잔고 0 으로 맞았고, e9a7fc4 가 넣은 탐색 중단이 그걸 원천 값으로 보고 `잔고0이하` 를 냈다(base 는 600백만원). 남은 둘 가운데 하나는 base 부터 있던 갈림이었다 — `합계없음` 판정이 관문을 통과한 표만 보지 않아 관문 밖의 `합계` 가 사유와 상세를 갈랐다. 다른 하나는 테스트였다 — 봇 태스크 순서 회귀는 받을 사람 확인을 재조회 뒤로 옮겨도 통과했다.

가르는 판정을 두 번 만들어 두 번 다 틀린 숫자가 나왔으므로, 사이 표를 건너 빌리는 길 자체를 없앴다. `_unit_mult` 는 마지막 금액 캡션과 라벨 사이의 콜론 캡션 가운데 같은 묶음의 것(머리행 소캡션·연속 캡션)만 건너뛰었고, 묶음 밖 캡션이 하나라도 있으면 None 을 돌려줬다. 묶음 경계(`_group_break`)에는 합계·`※`/`☞`·윗 절 제목·문장 끝·`없음`/`없습니다`·아래 항목·본문 칸 하나에 더해 잔고 라벨(`수주잔`·`계약잔`·`기말잔`)을 넣어, 머리행뿐인 표도 그 라벨에서 묶음이 끊기게 했다. 빌릴 근거 판정(`_body_between`)과 그 부속(연도 꼴·항목 번호)은 지웠다. 사이 표를 건너 빌려야 읽히던 입력은 녹화 184개 가운데 0개였고, 리뷰가 모은 170개 가운데서는 리뷰가 만든 픽스처 둘(`판매경로 (단위 : %)` 사이 표)뿐이었다 — 그 둘은 이제 `단위없음` 으로 그 캡션을 지목했고, base 와 e9a7fc4 가 낸 60억원은 맞는 값이었을 수도 있었다. 금액 토큰 앞 40자 창은 콜론 뒤에만 남기고 콜론 없는 쪽은 base 의 20자로 되돌렸다. `_verify_exact` 는 원천 값으로 보고 멈추기 전에 더하는 열이 음수가 아닌지 봤고, 진단의 탐색 중단도 같은 판정을 썼다. 영업기밀 갈래는 `공개`·`공시`·`기재` 바로 뒤에 조사(는·가·를)가 올 때만 맞게 했다. 관문은 `_header_gated` 하나로 모아 파서·음수 판정·관문 진단·`합계없음` 판정이 같이 썼다. 봇 순서 회귀에는 받을 사람 확인 줄이 재조회 줄보다 앞인지 보는 AST 검사를 더했다.

새 회귀는 172건이 됐다(셀프리뷰 판 131건에서 사이 표 계약 3건을 다시 쓰고 리뷰 재현을 더했다). e9a7fc4 에서는 47건, 셀프리뷰 판에서는 35건, base 에서는 131건이 실패했다 — e9a7fc4 의 47건은 두 라운드가 고친 결함의 재현 44건과 다시 쓴 사이 표 계약 3건이었다. 녹화 입력 184개에서 e9a7fc4 와 고친 판의 판정(값·진단·상세·단위)은 한 건도 다르지 않았고, 리뷰의 녹화 입력 138개에서도 같았다. 뮤테이션 38종(잔고 라벨 경계 4 · 묶음 경계 조각 10 · 자리표시자 2 · 아래 항목 2 · 빈칸 반환 2 · 단위 창 3 · 항등식 부호·중단 4 · 영업기밀 조사·창 5 · 관문 4 · 훑는 범위 여유 1 · 봇 순서 1)은 전부 잡혔고, 실패한 테스트는 모두 그 판정을 겨냥한 것이었다.

배포 직전 셀프리뷰가 하나를 더 찾았다. 잔고 라벨 경계(`수주\s*잔`)가 같은 표 머리행의 수량 열 `수주잔량(단위 : 톤)` 에도 걸려 묶음을 끊었고, base 와 e9a7fc4 가 60억원으로 읽던 표가 빈칸이 됐다 — 사유도 `합계없음` 으로 적혔다(수주잔량 자리의 잘린 표에는 합계행이 없었다). 경계에서 `잔량` 을 뺐다. 첫 픽스처에는 띄어 쓴 `수주잔 량` 이 없어서 그 공백 허용을 지우는 뮤테이션이 살아남았고, 그 꼴을 더하자 잡혔다. 회귀는 178건이 됐고(새 6건은 e9a7fc4·셀프리뷰 판·base 에서 모두 통과했다), 실패 수는 e9a7fc4 47건 · 셀프리뷰 판 35건 · base 131건 그대로였다. 녹화 입력 184개에서 e9a7fc4 와의 차이는 여전히 0건이었다. 뮤테이션은 앞의 38종을 최종 판에서 다시 돌렸고, `잔량` 예외 넷과 예외를 잔고·잔액까지 넓히는 변형 하나를 더해 43종이 전부 잡혔다.

재지 못한 것도 남았다. 000670 4건이 전부 음수 잔고였는지는 재지 못했다. 391710·078340 갈래의 나머지 건은 표본이 갈래마다 한 건이라 같은 원인이었는지 몰랐다. 콜론 없는 비금액 캡션(`(단위 천USD)`)은 표 자기 캡션으로 안 잡혀 앞 표 캡션을 여전히 빌렸다(재현: 60억원). 머리행뿐인 앞 표의 머리행에 잔고 라벨이 없으면(`구분 매출액`) 묶음이 안 끊겨, 바로 뒤 표의 자기 외화 캡션을 건너뛰고 앞 표의 원화를 빌렸다(재현: 60억원, 실측 사례는 없었다). 빈칸 쪽으로 틀리는 갈래도 남았다 — 머리행에 연도(`구분 2026 2025`)·기수(`제 56 기`)·띄어 쓴 항목 표식(`(1)`·`1)`)·`국내 해외 합계` 열 묶음이 소캡션 앞에 오면 묶음이 끊겨 빈칸이 됐고(base 는 60억원으로 읽었고 e9a7fc4 부터 빈칸이었다), 앞 표의 원화 캡션밖에 없는 표가 머리행 소캡션만 가져도 빈칸이 됐다(실측 사례는 없었다). 영업기밀 갈래는 조사 뒤 절에서 대상이 바뀌는 문장(`수주잔고 공개는 계약금액 기준이며 발주처명은 영업비밀에 해당하여 생략`)에 여전히 맞았고, base 부터 있던 각주 오탐 둘(옛 미공시 어구가 맞은 것)도 그대로 남았다. 공개 어구가 수주잔고 바로 뒤에 안 오는 영업기밀 선언은 개선 여지로 남았다. 원장 쓰기는 프로세스 안에서만 직렬화됐다. 형제 모듈(`dart_production`·`edgar_eps`·`edinet_xbrl`)의 파싱 캐시 지문은 import 시점이 아니라 부를 때 쟀고, 이번에 안 고쳤다.

### 실수 #427

427. **19곳의 '키 없음' 갈래가 한 번도 발화할 수 없었다 — 객체가 있다는 것과 쓸 수 있다는
    것은 다른 사실이다**(2026-10-02 `get_dart()` 남은 13곳): 키가 없어도 클라이언트를
    돌려주고 `DartClient` 엔 `__bool__` 이 없어 그 뒤 `if not dart`·`dart is None` 은 늘
    거짓이었다 — 메서드가 각자 빈 값을 돌려줘 '정기보고서 미확인'·'원천에 없음' 으로
    읽혔다(#82·#25). 판정은 `dart_client.dart_ready` 하나로(#38), 회귀는 `bot/`·`trade/`
    전수 AST(#24 · 받은 이름의 부정 판정만 — 인자로 받은 이름은 못 보는 축).
    ⚠️ 긍정 분기(`if dart:` 뒤 메서드)는 막지 말 것 — `stock_code_to_name` 은 키 없이도
    디스크 캐시로 답한다. 가드를 바꾸기 전에 **그 뒤 경로가 키 없이 무엇을 할 수
    있었나**를 셀 것(진단 칸을 일찍 멈추게 했다가 되돌렸다).
    ⚠️ 키 없는 상태는 `None` 스텁이 아니라 **실물**(`DartClient("")`)로 재현할 것 —
    `None` 은 옛 판에서도 통과한다(#155). 단언은 그 칸의 결과로 잴 것(#75) — 옆
    프로브가 같은 메서드를 불러 기록 단언을 대신 만족시켰다.
    ⚠️ 키 부재로 **멈출 범위**도 물을 것 — 첫 판은 KR 한 종목 때문에 섞인 목록을 통째로
    멈췄다(독립 리뷰). 인자로 받는 자리도 호출부가 `get_dart()` 를 넘기면 같은 병이었다.

2026-10-02 #426 이 `dart_ready` 를 만들어 재조회와 CLI 여섯 곳에 쓰고, 같은 모양의 검사 13곳(대시보드 진단 한 칸 · 스냅샷 `collect_kr_financials` · 형제 프로브 11곳)을 범위 밖으로 남겼다. 사용자 요청으로 그 13곳을 같은 술어로 옮겼다. 술어는 `bot/dart_client.py` 로 옮겼고 `dart_backlog.dart_ready` 는 위임만 하게 했다. `fcf_probe` 의 검사는 모양이 달랐다(`dart is None and KR 포함`) — KR 이 있으면 dart 를 만드니 그 조건도 늘 거짓이었다. `collect_kr_financials` 는 키 없이 아무것도 못 받으므로(`get_normalized_financials` 가 키부터 본다) 일찍 돌려줘도 잃는 게 없었다. 대시보드 `/api/quote?debug=1` 의 `dart_name` 칸은 처음에 일찍 멈추게 고쳤다가 되돌렸다 — `stock_code_to_name` 은 키 없이도 corp_code 디스크 캐시로 답해, 멈추면 그 사실을 잃었다. 계속 조회하고 키 부재를 같은 칸에 적게 했다.

같은 이름의 긍정 분기(`if dart:` 뒤 메서드 호출, 12곳)는 그대로 뒀다 — 메서드가 키를 스스로 보고 빈 값을 줬고, 캐시로 답하는 것도 있었다. 클라이언트를 인자로 받는 `if not dart`(`backlog_probe`·`quarterly_infographic`·`fcf_audit`)도 그대로 뒀다 — 호출부가 `None` 을 넘길 수 있었다. 회귀(`tests/test_dart_ready_20261002.py`)는 `bot/`·`trade/` 의 커밋될 파일 전수에서 `get_dart()`/`DartClient()` 로 받은 이름의 부정 판정(`not X`·`X is None`·`X == None`)을 막았다 — 별칭 import 와 `IfExp`/`BoolOp` 안의 받기도 따라갔다. 기존 테스트 스텁 넷(`_NoDart`·`_Rec`·`_FakeDart`·`_Dart`)은 `api_key` 가 없어 새 술어에 막혔다 — 운영 클라이언트 모양으로 고쳤다. 뒤의 둘(`_FakeDart`·`_Dart`)은 첫 전체 실행에서 실패로 드러났다. 뮤테이션 21종이 전부 잡혔고, 그중 하나(진단 칸을 일찍 멈추게 되돌리는 변형)는 처음엔 살아남았다 — 옆 `_naver` 프로브가 같은 `stock_code_to_name` 을 불러 '캐시 조회를 탔다' 기록 단언을 대신 만족시켰다. 그 칸의 결과에 키가 실렸는지로 다시 썼다.

배포 전 독립 리뷰가 Medium 셋과 Low 셋을 찾았고 전부 반영했다. 첫째, 첫 판의 `fcf_probe` 는 키가 없으면 KR 한 종목 때문에 섞인 목록을 통째로 멈췄다 — 바로 위 주석이 그 반대를 적고 있었고, 기본 표본은 시장이 섞여 있었으며 KR 도 yfinance 경로는 키 없이 돌았다. 종목마다 KR 의 DART 경로만 판정 불가로 적고 끝에 rc=2 를 돌려주게 고쳤다. 둘째, 인자로 받는 `backlog_probe`·`fcf_audit.audit_one` 도 호출부가 KR 이면 늘 `get_dart()` 를 넘겨 같은 병이었다 — 키 없는 날 인포그래픽 경로가 원장에 `원문미제공` 을 남겼고, 감사는 주석이 이미 틀린 라벨이라고 적어 둔 `③payload` 축으로 셌다. 셋째, 클라이언트는 프로세스당 하나라 시작 뒤 `.env` 에 키를 넣으면 같은 응답의 env 칸은 키가 있다고 하는데 진단 칸은 '미설정' 이라 적었다 — 그 갈래는 재시작 필요로 적게 했다. 나머지는 대시보드 최대주주 블록의 도달 불가 `else` 로그, 스캐너의 사각(주석 달린 대입·`:=`·`None is`), 문자열을 세던 하한이었다. 뮤테이션은 반영분 11종을 더해 32종이 전부 잡혔고, 첫 전체 실행에서는 `api_key` 없는 감사 스텁 둘과 최대주주 렌더 스텁 하나가 더 드러나 고쳤다.

같은 날 #428 의 독립 리뷰가 위 둘째 항목의 운영 서술을 반증했다. `get_normalized_financials` 는 디스크 캐시보다 먼저 키를 봐, 키가 없으면 분기 시계열이 비었고 인포그래픽은 `backlog_probe` 에 닿기 전에 끝났다. 원장에 `원문미제공` 이 남은 운영 경로는 실측된 적이 없었다 — 그건 함수 계약의 결함이었다.

### 실수 #428

428. **'호출부가 None 을 넘길 수 있다'는 재지 않은 면죄였다 — 그리고 고친 결함의 영향도
    재지 않고 적었다**(2026-10-02 인자·속성·전역 사각): 인자로 받는 `if not dart` 4곳 중
    3곳엔 `None` 이 한 번도 안 왔다(호출 그래프 실측, #165). 클라이언트가 실려 올 수 있는
    인자는 부정 판정하지 말 것 — 키가 필요하면 `dart_ready`, 키 없이 되면(캐시) 긍정 분기.
    ⚠️ 키 검사는 캐시 **뒤**에 · 문서를 한 건도 못 읽은 빈손은 24시간 굽지 말고 30분만
    믿을 것(목록 조회 일시 실패도 0건이다 #280 · 아예 안 구우면 0건이 영구인 회사 —
    12월 결산이 아닌 제출창 — 가 탭마다 목록을 다시 걷는다, #303 · 델타 리뷰).
    ⚠️ 운영 영향은 **진입점에서** 잴 것 — '하루 동안 표 없음' 이라 적었는데 키가 없으면
    분기 시계열이 먼저 비어 그 함수에 닿지 않았다. 키가 없을 때 화면이 내는 것은 분기실적
    탭의 '소스 미제공' 문구였다(재현 확인 — 키 부재가 원천 부재로 읽힘, #82 · 독립 리뷰).
    ⚠️ 보관소(전역·`self.속성`·클로저)는 모든 바인딩이 클라이언트일 때만 운반자다
    (`_D = None` 은 살아 있는 검사). 새 축은 갈래마다 발화 픽스처를 둘 것(#91·#291) —
    독립 리뷰의 변형 31종이 살아남았다.

2026-10-02 사용자가 #427 회귀의 남은 사각 셋(속성에 담은 클라이언트 · 모듈 수준 바인딩 · 다른 함수로 넘긴 뒤의 판정)을 고쳐 달라고 했다. 고치기 전에 스크래치 스캐너로 레포를 먼저 쟀다. 속성·모듈 수준 바인딩은 0건이었고, 인자로 넘긴 뒤의 부정 판정이 4곳 나왔다(`dart_production.prefetch_tables`·`tables_rolling` · `quarterly_infographic._fill_backlog`·`_dart_name`). #427 은 인자로 받는 자리를 '호출부가 `None` 을 넘길 수 있어 정당하다' 고 적고 검사 밖에 뒀는데, 호출 그래프를 따라가 보니 앞의 셋엔 `None` 이 한 번도 오지 않았다 — 모두 KR 경로에서 `get_dart()` 를 받았다. `_dart_name` 만 비-KR 경로가 `None` 을 넘겼다.

재현 테스트를 먼저 썼고 넷이 실패했다. 키 없는 클라이언트를 직접 넘기자 `tables_rolling` 은 접수번호를 하나도 얻지 못한 채 `{}` 를 24시간 캐시에 썼고, `prefetch_tables` 는 데울 대상이 없는데 스레드를 띄웠다. `backlog_probe` 는 #427 이 넣은 키 검사가 캐시 조회보다 앞에 있어 받아 둔 수주잔고를 돌려주지 못했고 `_fill_backlog` 도 그랬다. #427 이 가드를 바꾸기 전에 그 뒤 경로가 키 없이 할 수 있는 일을 세라고 적은 바로 그 커밋이었다. 이 넷은 함수 계약의 결함이었다 — 첫 판의 문서는 '키를 넣고 재시작해도 하루 동안 표 없음' 이라는 운영 증상까지 적었는데, 그건 진입점까지 따라가 재지 않은 서술이었다.

스캐너는 스코프 단위로 다시 짰다 — 모듈·def·lambda·class 를 각각 보고, 함수 경계를 넘는 보관소(모듈 전역·`self.속성`·바깥 함수 이름)는 모든 바인딩이 클라이언트일 때만 운반자로 봤다. `get_dart` 자신이 `_singleton = None` 으로 시작하는 지연 초기화라, 그 `None` 판정을 잡으면 제품 코드부터 오탐이 났다. 인자는 호출 그래프를 고정점까지 전파했고(같은 모듈·import·모듈 별칭·`self.메서드`·생성자·`submit`·`Thread(target=…)`), 클라이언트를 돌려주는 함수의 반환값과 다른 모듈이 import 해 간 전역도 따라갔다. 레포 전수를 읽으면 8.8초가 걸렸다 — 공장 이름이 나오는 모듈에서 시작해 필요한 모듈만 읽게 바꿔 2초대로 줄였다.

고친 방식은 자리마다 달랐다. `tables_rolling`·`backlog_probe` 는 키 검사를 캐시 뒤로 옮겼고 키 없이 걸은 빈손은 캐시에 쓰지 않게 했다. `prefetch_tables` 는 `dart_ready` 로 막았다 — 데우는 일뿐이라 키 없이 할 일이 없었다. `_fill_backlog` 는 판정을 지웠다 — 키는 `backlog_probe` 가 캐시 뒤에서 봤다. `_dart_name` 은 긍정 분기(`if dart:`)로 바꿨다 — 키 없는 클라이언트도 디스크 캐시로 이름을 답했고, `dart_ready` 로 막으면 그 답을 잃었다. 대시보드 최대주주 블록의 키 없음 `else` 로그에도 테스트를 붙였다.

뮤테이션 53종 중 둘이 처음에 살아남았다. 하나는 운반 인자 수의 하한을 99 로 부풀리는 변형이었다 — 하한은 줄어드는 쪽만 쟀고, 0 으로 줄이는 변형은 잡혔다. 다른 하나는 같은 스코프의 줄 순서를 지우는 변형이었다 — 기본값 채우기 예외(`if not d: d = get_dart()`)가 '받기 전 판정' 픽스처를 대신 만족시켜, 그 픽스처가 줄 순서를 재지 않고 있었다. 받기 전에 판정하고 뒤에 받는 픽스처를 더하자 잡혔다.

배포 전 독립 리뷰가 첫 판의 운영 서술을 반증했다. `get_normalized_financials` 는 디스크 캐시보다 먼저 키를 봐, 키가 없으면 분기 시계열이 비었고 `build_payload` 는 `tables_rolling`·`_fill_backlog` 에 닿기 전에 `None` 을 돌려줬다 — 대시보드 `/api/quarterly` 도 그 결과가 있을 때만 제품·가동률 표 함수를 불렀다. '하루 동안 표 없음' 은 실측된 적이 없었다. 키가 없을 때 화면이 실제로 낸 것은 분기실적 탭의 '분기 재무 데이터 없음(소스 미제공 또는 미지원 시장)' 이었다 — 재현 테스트가 옛 판에서 그 문구를 받았다. 그 문구가 키 부재를 원천 부재로 말하고 있어, 국내 종목이면 키를 먼저 묻게 고쳤다.

같은 리뷰가 다섯을 더 찾았다. 키가 있어도 목록 조회(`list.json`, 캐시 없음)가 일시 실패하면 접수번호 0건의 `{}` 가 24시간 구워졌고, 문서를 한 건이라도 읽었을 때만 굽게 했다. 대시보드 계열회사 블록은 최대주주 블록과 같은 `if dart2:` 모양이라 키 부재가 'returned empty' 로 남았다 — 그 메서드는 키 검사가 디스크 캐시 앞이라 잃는 답이 없었다. 스캐너는 받지 않고 바로 부정하는 철자(`not get_dart()` · `mk() is None`)와 점이 둘인 모듈 경로(`pkg.h.D`)를 놓쳤고, 정적 메서드의 첫 인자를 self 로 건너뛰어 인자가 한 칸씩 밀렸다. 같은 이름을 거듭 다시 묶는 함수에서는 판정이 깊이마다 곱해져 줄이 둘 늘 때마다 두 배쯤 느려졌다(옛 판 실측 16줄 1.6초 · 30줄은 30초 안에 안 끝났다) — 판정을 메모하고 상한을 뒀다.

리뷰 변형 중 31종이 살아남았다(스캐너 27 · 제품 4). 키워드 전용 인자 · `nonlocal` · 클래스 본문 · 깊이 상한 · `trade/` 범위처럼 갈래가 있는데 그 갈래를 태우는 픽스처가 없던 자리였다. 갈래마다 픽스처와 동작 테스트를 더해 다시 돌리자 리뷰 스캐너 변형 73종 중 72종이 잡혔다 — 남은 하나는 그 코드 자체가 마지막 점에서 가르기로 바뀌어 사라졌다. 새로 넣은 메모에도 변형을 걸었는데 무효화 셋(운반 인자 · 공장 함수 · 새 모듈)과 열쇠의 깊이가 처음엔 살아남았다. 정의 순서와 처음 읽히는 모듈 집합을 조절해 낡은 메모가 실제로 답을 바꾸는 픽스처를 만들자 넷 다 잡혔다. 제품 생존 둘(`prefetch_tables` 두 조기 반환의 순서 · 키 없는 갈래의 `return {}` 와 `return out`)은 관측할 수 있는 차이가 없는 동치였다.

첫 전체 실행(`make test`)에서 한 건이 실패했다. 새 분기실적 테스트가 모듈 전역 렌더 계측에 AAPL 항목을 남겨, 같은 프로세스에서 뒤에 도는 `test_quarterly_stages_are_measured`('남의 값이 샌다')를 깼다 — 그 파일만 돌렸을 때는 둘 다 통과했다. 테스트마다 새 계측으로 갈아 끼우게 했고, 두 파일을 한 프로세스에서 함께 돌려 통과를 확인했다.

배포 신호 뒤 돌린 델타 독립 리뷰(4c37dd7..6a8d332)가 그 고침이 새 비용을 만든 것을 찾았다. 빈손을 아예 굽지 않자 0건이 영구인 회사 — 결산월이 12월이 아니라 `_periodic_report_window` 의 제출창이 안 맞는 회사 — 는 탭을 열 때마다 목록을 다시 걸었고, 미리받기 스레드와 핸들러가 같은 키를 각자 걸어 요청마다 목록 조회가 16회였다(장애 때는 요청마다 최대 약 80초). 코드 주석의 '분기 재무가 있으면 0건은 못 받은 것' 이라는 전제가 그 모집단에서 거짓이었다. 빈손 기록을 30분만 믿게 바꿨다 — 그 안에서는 핸들러도 미리받기도 다시 걷지 않았고, 지나면 다시 걸었다(재현 테스트가 고치기 전에 '짧은 기록 안인데 목록을 다시 걸었다' 로 실패했다).

같은 리뷰가 테스트 공백 셋을 더 찾았다. '원문 실패' 갈래(접수번호는 있는데 원문을 못 받음)와 '한 건이라도 읽었으면 24시간' 의 반대 증거가 없어 `read_any` 변형 둘이 살아남았고, 키가 있는 계열회사 표 렌더(운영 VM 이 타는 유일한 갈래)와 US 밖의 비-KR 시장도 재는 테스트가 없었다. 넷 다 테스트를 더해 잡았고, 30분 기록 갈래의 새 변형 8종도 전부 잡혔다. 최신 분기의 목록 조회만 실패하고 옛 분기 문서가 읽히면 옛 보고서의 표가 최신 분기 키로 24시간 구워지는 축은 이 PR 전부터의 동작이라 고치지 않았고, docs/tests.md 의 못 보는 축에 적었다.

### 실수 #429

429. **'못 보는 축' 으로 적어 둔 셋이 같은 병이었다 — 모르는 것을 아는 것처럼 굳히거나 말하지
    않았다**(2026-10-04 #428 후속): ① 빈손 판정이 '한 건도 못 읽었나' 만 봐서 최신 분기 목록을
    못 받은 결과가 24시간 구워졌다 — 못 물어본 곳은 **값과 함께** 나르고(#160) 하나라도 있으면
    30분만 믿는다(원천의 답 013·014 는 세지 않는다 — 다른 프로세스가 들은 답도 쿨다운 기록이
    나른다). ② 키 없을 때 사유는 분기실적 탭만 말했다(#43·#82) — 칸마다 '키 없이 빈손' 을 적고
    빈 칸에만 사유를 단다('수집 당시'·'지금' · 한 칸의 기록이 다른 칸을 탓하지 않는다 · '지금' 을
    굽는 렌더 캐시는 이름을 키 유무로 가를 것).
    ③ 스캐너가 다른 철자·else·컨테이너·클래스·상속을 못 봤고 깊이 6에서 끊겼다 — 순환 감지로
    바꿨다(최소 고정점 · 잠정 거짓은 순환의 뿌리에서 확정 — 뿌리만 메모하면 지수로 는다).
    ⚠️ 부정(갈래 하나라도)과 else(언제나)는 엄격의 방향이 반대다 — '언제나' 는 이름이 아니라
    **해석**으로 재고(장식도), 같은 이름의 사용자 함수·import 와 섞인 폴백·nonlocal·외부 쓰기·setattr
    가 그 약속을 깬다.
    부정의 부정은 긍정이다(독립 리뷰). ⚠️ 판정 순서가 집합 순회(해시 시드)에 기대면 순서 버그가
    실행마다 나타났다 사라진다 — 순회를 정렬한 뒤에야 반례가 재현됐다. ⚠️ 사각의 반대 증거가 옛
    판의 오탐 셋을 잡았다(#25) · 두 블록이 같은 표시를 세우면 한쪽을 지워도 통과한다(#91b).
    → REFERENCE §실수 #429

2026-10-04 사용자가 #428 의 docs/tests.md '못 보는 축' 에 남긴 셋을 순서대로 고쳐 배포까지 해 달라고 했다 — ① 부분 캐시(델타 리뷰 L4) ② 키가 없을 때 다른 DART 화면의 빈칸 사유 ③ 전수 회귀 스캐너가 따라가지 않던 코드 모양.

① 표 롤링(`tables_rolling`)의 빈손 판정은 '한 건이라도 읽었나' 만 봤다. 그래서 최신 분기의 목록 조회만 일시 실패하고 옛 분기 문서가 읽히면, 옛 보고서의 표가 최신 분기 키로 24시간 구워졌고 그 하루 동안 최신 보고서를 다시 찾지 않았다. 원인은 `find_periodic_reports` 가 '원천이 없다고 답함(status 013)' 과 '답을 못 들음(타임아웃·020·800 등)' 을 둘 다 `[]` 로 돌려준 데 있었다(#82). 반환형을 `PeriodicReports`(list 하위형 — 기존 호출부는 그대로였다)로 바꿨고, 못 들은 사유를 값과 같은 응답에 실었다(#160). 늦게 낸 정정본이 원본을 대신할 수 있어 후행 정정 조회의 실패도 실었다. 표 롤링은 걷는 동안 못 물어본 곳(목록 실패 · 원천이 '파일 없음' 이라 답하지 않은 원문 실패)을 분기 라벨과 함께 모았고, 하나라도 있으면 결과를 30분만 믿게 구웠다(`short="partial"`). 원천의 답(013·014)은 영구적이라 세지 않았다. 30분 상수는 수주잔고(`backlog_probe`)와 같이 쓰도록 `dart_client.PROVISIONAL_TTL_SEC` 하나로 올렸다(#38). 화면에는 채택된 표보다 앞서 못 물어본 곳만 적었다(`stale_note`) — 더 새 분기면 '26.2Q 보고서를', 같은 분기의 다른 접수본이면 '26.2Q의 다른 접수본(정정 등)을' 받지 못해 최신이 아닐 수 있다고 적었다. 못 받은 보고서에 그 표가 있었는지는 몰라 '아닐 수 있다' 까지만 적었다(#165). 재현 테스트가 고치기 전 판에서 실패했고(목록 실패 뒤 24시간 기록), 뮤테이션 24종이 전부 잡혔다.

② 키가 없을 때 빈칸의 사유를 말하던 화면은 분기실적 탭 하나뿐이었다(#428). 공시 탭·주주 탭(임원 지분·최대주주·계열회사)·기업 탭(DART 법인 칸·K-IFRS 재무 요약)·차트 공시 마커·성장 카드·DART 피드·trade 회사 리포트 매출표는 키가 없어도 '없음'·'미확보' 로 읽혀, 계정 문제가 원천 부재로 보였다(#43·#82). 문구는 `keyless_reason` 한 곳에서 만들게 했다(#38 — 분기실적 탭의 기존 문구도 거치게 했고 글자는 그대로였다). 스냅샷 수집은 DART 작업이 빈손이면서 키가 없을 때만 `kr.dart_keyless` 를 적게 했다 — 키 없이도 디스크 캐시로 답하는 메서드가 있어(#428) 받은 게 있으면 적지 않았다. 렌더는 빈 칸에만 사유를 달았고(값이 있는 칸은 나중의 키 있는 보강이 채웠을 수 있었다), 주주 탭은 한 줄로 모았다(#395). 스냅샷 기록만으로 말할 때는 '수집 당시', 그 렌더가 키 없이 물었을 때(라이브 최대주주·계열회사)는 '지금' 으로 갈랐다 — 키를 넣은 뒤 같은 화면을 다시 봐도 문장이 거짓이 되지 않게 했다(#165). 키가 생기면 기록된 빈 재무를 다시 받았고, 아직 없으면 기다렸으며, 기록 없는 빈칸은 받으러 가지 않았다. 뮤테이션 39종 중 37종이 처음에 잡혔다. 살아남은 둘은 최대주주·계열회사 블록이 각자 '지금' 표시를 세우는 줄을 지우는 변형이었다 — 테스트가 두 블록을 함께 태워, 한쪽을 지워도 다른 쪽이 표시를 대신 세웠다. 한 블록을 예외로 끊고 남은 블록만 태우는 픽스처를 더하자 둘 다 잡혔다(#91b).

③ 스캐너를 고치기 전에 레포부터 쟀다(#12). 새 모양(else 갈래·컨테이너·미뤄 부르기·묶음 인자·클래스 호출·상속) 중 운영 코드에 실재한 것은 기본값만 두는 IfExp(`x if dart else None`)뿐이었고(base 에 6곳 — 이 diff 가 같은 모양을 두 곳 더 만들었다는 것은 아래 리뷰 F8 이 짚었다), 그래서 이번 확장은 예방이었다. 축마다 갈래를 만들고 발화·반대 픽스처를 둘 다 뒀다. 다른 철자는 `_neg_operands` 가 드모르간(`not (d and x)` 의 각 항)·`bool()`·`is False`·`is not True` 를 풀게 했다. 컨테이너는 상수 칸 열쇠(`ctx['dart']`·`xs[0]`·`getattr(o, "d")`·`m.get("dart")`)를 뒀고, 지역은 앞선 리터럴의 그 칸을, 보관소는 그 칸에 쓰는 모든 스코프(global 선언 없이도 썼다)와 담는 쪽의 바인딩을 모두 보게 했다. 기본값을 준 `getattr(o, "d", None)` 은 '아직 없을 수 있다' 는 뜻이라 열쇠로 삼지 않았다. 미뤄 부르기는 표(`partial`·`to_thread`·실행기·이벤트 루프·`Thread` kwargs·`Timer`)로 따라갔다. `*args`·`**kwargs` 는 리터럴을 펼쳤고, 받은 묶음을 그대로 넘기면 그 칸을 옮겼으며(`*a` 의 i 번째 · `**kw` 의 이름), 받은 쪽이 `a[0]`·`kw['d']`·`kw.get('d')` 로 읽는 자리도 잡았다. 클래스로 부른 메서드는 첫 인자를 self 로, classmethod 는 cls 가 묶여 오는 것으로 봤다. 객체 메서드는 그 객체가 `C(...)` 인스턴스(지역 · `self.속성` · 타입 주석 인자)일 때 C 의 메서드로 봤다. 상속은 조상의 속성·메서드·`__init__` 를 봤고, 읽은 모듈의 자손이 그 속성을 다르게 채우면 살아 있는 판정으로 봤다. 긍정 판정의 else 갈래는 값이 언제나 클라이언트일 때만 죽은 검사로 봤다 — 지역 이름은 줄 순서와 무관하게 그 스코프의 모든 바인딩을 봤고(반복문의 뒷줄이 다음 바퀴에 닿았다), 인자는 부르는 쪽을 다 몰라 빼 뒀다. 깊이 상한 6 은 순환 감지로 바꿨다. 진행 중인 판정을 '아니다' 로 보고 끊었고(최소 고정점 — 끝까지 증명된 것만 참이었다), 참은 그 가정에 기대지 않아 바로 메모했고, 거짓은 자기보다 먼저 시작한 진행 중 판정을 건드렸으면 메모하지 않았다. 레포 실측은 훑은 파일 673 · 읽은 모듈 33(옛 판 32) · 판정 36,206회(옛 판 26,839) · 최대 사슬 깊이 4 · 1.9초 · 적중 0 이었다(아래 셀프리뷰 반영 뒤 수치).

옛 스캐너에 새 픽스처를 태우자 발화 70건 중 69건이 실패했다(통과한 1건은 '반복문 앞에 받은 클라이언트' 라 옛 판도 잡던 것을 핀으로 둔 것이었다). 반대 증거 셋은 옛 판에서 오탐이었다 — 자손이 속성을 `None` 으로 다시 채우는 클래스의 판정(같은 모듈 · 다른 모듈), 조건의 일부인 기본값 채우기(`if d is None or force: d = get_dart()`)였다. 사각을 덮으려고 둔 픽스처가 옛 판의 잘못된 경보까지 잡아냈다(#25). 넷째로 옛 판과 갈린 반대 증거(`def f(*a): a = get_dart()` 뒤 안쪽 함수의 `not a`)는 오탐을 고친 것이 아니라 의도해서 바꾼 동작이었다 — 옛 판은 묶음 인자를 바인딩으로 세지 않아 이 모양을 잡았고(안쪽 함수가 다시 묶은 뒤에만 불리면 맞는 경보였다), 안쪽 함수가 먼저 불리는 순서에선 오탐이었다. 흐름을 안 보므로 보통 인자와 같이 들어올 때의 바인딩을 세게 했다(보수적 — 놓치는 쪽이었다).

스캐너 뮤테이션 77종 중 72종이 처음에 잡혔다. 살아남은 다섯 중 셋은 픽스처가 그 갈래를 못 태운 것이었다 — 인자 제외(인자에 바인딩이 없으면 빈 증거라 어차피 거짓이었고, 뒤에서 다시 묶인 인자로 태웠다), 실행기에만 가는 키워드(받는 쪽에 그 이름의 인자가 있어야 차이가 났다), 다시 내보낸 이름(픽스처가 없었다)이었다. 나머지 둘(잠정 거짓을 메모 · 순환의 낮은 자리를 위로 안 올림)은 판정 순서가 맞아야만 드러나서, 스코프·바인딩을 뒤에서부터 훑는 순서를 이용해 x 를 판정하는 중에 B 를 묻고 B 가 다시 x 를 묻는 픽스처를 만들었다 — 그 거짓을 메모하면 x 가 참으로 끝난 뒤에도 B 가 거짓으로 남아 두 줄을 놓쳤다. 다섯 다 잡혔다.

배포전 셀프리뷰에서 스캐너를 직접 찔러 else 판정의 오탐 하나를 찾았다. 부정 판정 쪽은 갈래 하나라도 클라이언트를 돌려주는 함수를 공장으로 봤는데(`returns_client`), else 판정도 그 공장 표시를 그대로 써서 `get_dart() if k else None` 을 돌려주는 함수의 결과를 '언제나 클라이언트' 로 봤다. 그래서 그 값으로 한 긍정 판정의 else 갈래(키가 없을 때 로그를 남기는 갈래)를 죽은 검사로 잡았다 — 갈래 하나가 None 인 함수 · 끝으로 흘러 None 이 되는 함수 · 어느 return 이 None 인 함수 · 판정에서 바로 부른 경우 넷 다 그랬다. 그 함수의 모든 return 이 언제나 클라이언트이고 마지막 문장이 return·raise 일 때만 언제나로 보게 바꿨다(`surely_call`). 고치기 전 판은 새 반대 증거 넷 전부에서 오탐을 냈고, 감싼 함수·다시 감싼 함수·raise·바로 부르기의 발화 넷은 고치기 전후 모두 잡혔으며, 새 변형 7종은 전부 잡혔다. 레포 적중은 고치기 전후 모두 0 이었다(운영 코드엔 그런 감싼 함수가 없었다).

배포 전 독립 리뷰(503a3e7)가 여덟 가지를 찾았고, 배포 전에 전부 반영했다.

F1 — 차트 공시 마커의 키 없음 안내가 라이브 화면에 닿지 않았다. 사유는 payload 에 실었는데 라이브 화면이 저장본 위에 덮어쓰는 REST 칸 목록(`REST_KEYS`)에 그 키가 없었고, JS 가 이미 띄운 일반 안내를 사유로 바꾸지도 않았다. 목록에 넣고 일반 안내일 때만 사유로 갈아 끼우게 했다. 저장본은 '수집 당시' 로 적었고, 키가 돌아오면 저장본 사유가 사라지며 REST 가 실패하면 저장본 사유를 유지했다.

F2 — else 판정의 '언제나 클라이언트' 약속이 이름에 기대고 있었다. `get_dart` 라는 이름이면 사용자 함수·메서드·인자도 공장이었고(그 함수가 None 을 돌려줘도), 지역 이름은 자기 스코프의 대입만 봐서 `nonlocal`/`global` 로 다시 쓰는 안쪽 함수를 놓쳤으며, 클래스 밖 `c.d = None`·`setattr`·결과를 바꾸는 장식·날것의 `is True` 를 몰랐다. 부정 쪽은 `not not d`·`not d is None`·`not (x and not d)` 의 안쪽 `not d` 를 부정 판정으로 잡았다. 레포 적중은 0 이라 잠복해 있었다 — 그 게이트가 걸렸다면 살아 있는 코드를 고치거나 지우게 만드는 경보였다. 공장은 `bot.dart_client` 로 해석될 때만 공장으로 봤고(맨 이름은 픽스처 관례), 지역은 쓰는 쪽 전부를, 모듈 전역은 다른 모듈의 `모듈.D = …` 까지, `self.속성` 은 클래스 밖 쓰기와 `setattr`(상수 이름은 그 속성, 이름을 모르면 아무 속성이나)까지 봤다. 투명한 장식은 staticmethod·classmethod·lru_cache·cache 만 믿었다. `is True` 는 `bool()` 로 감쌌을 때만 긍정으로 봤다 — 객체는 True 가 아니어서, 그 else 는 클라이언트가 유일하게 닿는 갈래였다. 부정 아래 홀수 번 놓인 판정은 사슬의 뿌리에서 패리티를 세어 판정에서 뺐다. 갈래마다 발화·반대 픽스처를 뒀다 — 고친 판정이 진짜 공장(import·별칭·모듈 경로·DartClient·공장을 감싼 메서드·정적 메서드·lru_cache)과 진짜 부정(홀수 번 부정·긍정 비교의 부정)까지 놓쳤다면 그건 고친 게 아니라 끈 것이었다.

F2 테스트를 쓰다 같은 계열의 잠복 오탐 하나를 더 찾았다. 컨테이너 열쇠는 `ctx['d']` 와 `ctx.get('d')` 를 같은 열쇠로 봤는데, 리터럴에 그 칸이 없는 바인딩(`CTX = {}`)을 '이 칸을 안 채운다' 로 건너뛰었다. 칸으로 읽으면 KeyError 라 그 처리가 맞았지만 `.get` 은 기본값이 와서, 지연 초기화 `if CTX.get('d') is None: init()` 이 죽은 검사로 잡혔다(실측). `.get` 열쇠에 꼬리표를 달아 그 바인딩을 '실리지 않음' 으로 세게 했고, 기본값이 상수가 아닌 `.get` 도 열쇠로 봤다(옛 판은 그 경우 열쇠를 안 만들어 놓치기만 했다). 기본값 자체는 따라가지 않았다.

F3 — 키 없이 수집된 스냅샷을 키가 있는 프로세스가 열면, 보강이 렌더마다 재무를 다시 받았다. 재무가 원래 없는 회사면 결과가 빈손이라 기록이 안 지워졌고, 리뷰 실측으로 세 번 렌더에 재무 조회가 13·26·39회로 늘었다. 저장된 스냅샷은 렌더마다 디스크에서 새 사본으로 읽혀 dict 안 표시로는 막을 수 없었다. 키 있는 빈손을 프로세스 메모(티커별 6시간)에 남겼고, 같은 패스 세 번에 13회로 고정됐다. 찾은 재무와 예외는 기억하지 않았다.

F4 — '013·014 는 원천의 답이다' 는 그 답을 들은 프로세스 안에서만 참이었다. 배포 재시작 뒤나 다른 프로세스에서는 014 정정 접수본이 쿨다운에 걸려 DART 에 묻지도 않고 None 이 왔고, 그게 '못 받음' 으로 세어져 멀쩡한 표에 '다른 접수본을 받지 못해…' 경고와 짧은 기록이 붙었다(리뷰 재현). 쿨다운 기록에 그 코드를 함께 쓰고(`[만료, 파서 지문, 코드]`), `no_document_code` 가 메모리 다음 살아 있는 디스크 기록을 읽게 했다. 만료됐거나 파서 지문이 다른 기록은 세지 않았다.

F5 — 순환 감지가 순환의 뿌리만 메모하고 나머지는 닿을 때마다 다시 재서, 서로를 가리키는 전역 N개에 판정이 지수로 늘었다(N=18 이 35,363회 · N=22 는 예산 초과). 잠정 '아니다' 를 순환의 뿌리에서 한꺼번에 확정하게 바꿨다 — 남은 잠정은 모두 '아니다' 끼리만 기대어, 그 배정이 고정점이자 최소 고정점이었다. 참으로 끝난 판정은 그 아래 잠정(그 판정을 '아니다' 로 가정한 것)을 버렸다. 판정 횟수는 N 에 비례했고(실측 5N+5), 무작위 그래프 300개의 답이 최소 고정점과 같았다(해시 시드 10종에서 확인).

F6 — 형제 진단 둘(`backlog_misses` · `production_format_probe`)은 목록 조회 실패를 여전히 '원문 자체가 없다' 로 찍었다. 못 들은 것과 원천이 없다고 답한 것을 갈랐다.

F7 — 스냅샷 전체에 하나뿐인 키 없음 표시가 엉뚱한 칸을 탓했다. 키 없는 프로세스가 키 있게 수집된 스냅샷을 그리면, 회사에 재무가 원래 없어 빈 K-IFRS 칸까지 '수집 당시 키 없음' 이 됐다. 표시를 칸마다(법인·임원·공시·재무) 두고, 값은 '수집 당시'/'지금' 으로, 키 있는 렌더가 그 칸을 다시 물으면 지우게 했다. 표시는 평평한 키로 뒀다 — 수집 결과는 `setdefault`·`update` 로 합쳐져 중첩 dict 면 칸이 사라졌다.

F8 — 문서가 사실과 달랐다. 틀린 곳은 계수(258건 → 실측 266), 통과로 적힌 '부정의 부정은 긍정'(F2 전엔 거짓)과 차트 안내(F1 전엔 거짓), 다른 프로세스의 013·014, 통과로 적힌 '문구 단일 출처'(같은 리터럴을 인라인해도 출력이 같아 단일 출처 여부는 잴 수 없었다), 이번 diff 가 새로 만든 죽은 `else []` 두 곳이었다. 계수를 다시 쟀고, 거짓 통과 표시를 고쳤고, 두 곳을 긍정 분기로 바꿨고, 못 보는 축을 더했다.

리뷰 반영분에도 변형을 걸었다(F2·F5·`.get` 50종). 첫 판은 45종이 잡혔다. 살아남은 다섯 중 둘(부정 판정의 모듈 재바인딩 가림 · 셋째 모듈이 `pkg.h.D` 로 읽는 else 의 외부 쓰기)은 그 갈래를 태우는 픽스처가 없었다. 셋(순환의 뿌리에서 확정하지 않음 · 잠정으로 끝난 판정이 기대던 자리를 물려주지 않음 · 잠정에 닿은 판정이 자리를 낮추지 않음)은 순환의 드문 모양에서만 답이 갈렸다. 뒤의 둘은 무작위 그래프를 수만 개 돌려 반례를 찾았는데, 그 반례가 실행마다 나타났다 사라졌다 — 판정 순서가 `exported()` 의 집합 순회에 기대고 있어 해시 시드마다 어느 순환에 먼저 닿는지가 달랐다. 맞는 판정이라면 순서와 무관했을 텐데, 순서에 기댄 메모 버그가 그렇게 숨어 있었다. 순회를 정렬해 결정적으로 만든 뒤 반례를 다시 찾아 함수 6개·8개짜리로 줄였고 픽스처로 뒀다. 첫째는 고정점이 운반 인자를 새로 찾아 메모를 비울 때만 드러나서(잠정이 메모 비우기를 살아남는다) 스코프를 뒤에서부터 훑는 순서를 이용한 픽스처를 만들었다. 무작위 속성 테스트의 생성기도 후보 셋·바인딩 넷·전역 아홉까지 넓혔다(같은 300개에서 잡는 변형 셋이 각각 2건 → 14건).

리뷰가 남긴 생존 변형은 픽스처로 막았다 — S8(부정의 부정 항을 드모르간에서 빼는 검사는 동치가 아니었다: 기본값 채우기 판정의 대상이 하나로 남아야 채우기로 읽힌다) · S14(같은 이름의 지역 컨테이너에 쓴 것) · S31(`bool()` 로 감싼 True 비교) · S39(함수 자리 앞의 별표) · S43(대입식 else) · S49·S50(판정 뒤에 다시 묶은 바인딩) · K24(매출표가 있으면 사유를 싣지 않는다) · K25(넘긴 키가 환경변수보다 앞선다). S13 은 그 조건 자체를 지웠다(`.get` 은 기본값과 무관하게 열쇠다). K23·K32·K33·S44 는 출력이 같은 동치라 남겼다.

리뷰 반영 뒤 레포 실측은 훑은 파일 673 · 읽은 모듈 33 · 판정 36,877회 · 최대 사슬 깊이 6 · 2~3초 · 적중 0 이었고(해시 시드 1·7·42 에서 같았다 — 순회를 정렬했다), 남은 IfExp 는 base 의 6곳이었다. 서술을 쓰며 수치를 다시 재자 하나가 틀려 있었다 — 순환 판정 횟수를 5N+15 로 적었는데 실측은 5N+5 였다(테스트 독스트링·docs 까지 복제돼 있었다). 이 서술의 초안도 생성기 확장의 효과를 17건으로 적었다가(#286) 다시 재서 14건으로 고쳤다.

배포 전 전체 회귀(`make test`)가 셋을 더 잡았다. 하나는 K25 테스트에 쓴 가짜 키 리터럴(`api_key="k-…"`)을 시크릿 스캐너가 진짜 키로 읽은 것이었다 — #407 과 같은 모양이었고, 키를 조립해 고쳤다. 둘은 F6 이 `backlog_misses --ticker` 에 새로 import 한 `no_document_code` 를 기존 수주잔고 테스트(#426)의 가짜 `bot.dart_feed` 가 갖고 있지 않아 import 에서 죽은 것이었다(#155 — 가짜 모듈이 진짜 모듈의 이름을 다 갖고 있지 않았다). 셋 다 고친 파일만 골라 돌린 실행에서는 보이지 않았고 전체 게이트에서(#363) 드러났다.

배포 전 델타 독립 리뷰(리뷰 반영분 3e38587)는 Blocking·High 없이 Medium 하나·Low 넷·생존 변형 여섯을 남겼다. M1 은 else 판정이 공장 import 와 같은 스코프의 다른 바인딩(try/except 폴백 def·뒤의 재정의·lambda·`global` 로 다시 묶는 함수)을 보지 않고 import 의 해석을 그대로 믿은 것이었다 — 레포에는 0건이라 잠복이었고, 문서가 적은 '같은 이름의 사용자 함수는 해석으로 가른다' 가 절반만 참이었다. else 판정은 이름이 사는 스코프의 바인딩이 하나일 때만 해석을 믿게 했고(같은 import 를 두 갈래에 둔 것은 하나로 셌다), 부정 판정은 공장 import 가 한 갈래라도 있으면 공장으로 보게 해 공장 모듈을 같이 읽은 실행과 안 읽은 실행이 같은 답을 냈다(옛 판은 읽었을 때만 잡았다). L4 는 결과를 바꾸지 않는 장식을 이름으로 믿은 것이었다 — 내장이나 functools 로 해석될 때만 믿게 했다. L1 은 키 없이 그린 무거운 본문의 '지금 DART_API_KEY 없음' 문장이 `/api/quote` 디스크 캐시(4시간, 그 뒤엔 stale)에 남아 키를 넣고 재시작해도 나오던 것이었다 — 캐시 이름에 키 유무를 넣었고, 그 문장을 '저장되지 않는다' 고 적은 주석 둘을 고쳤다. 그 캐시 이름을 소스 문자열로 못박은 옛 회귀(#19)는 값으로 다시 썼다. L2 는 수주잔고 진단이 원천의 답 없이 실패한 원문을 '원문미제공' 으로 적은 것이었고(형제 프로브는 이미 '못받음' 으로 갈랐다), L3 는 선행 PER 재료가 재무가 있을 때만 쓰인다는 틀린 주석이었다. 생존 변형 여섯은 픽스처로 막았다. 그중 프로브 픽스처의 첫 판은 후보 둘을 한 분기에 뒀는데 그 프로브는 분기마다 첫 후보만 봐서, 지금 코드에서도 실패했다(#155 — 걸음이 실물과 달랐다). 스캐너 변형 8종과 제품 변형 13종이 모두 잡혔고, 레포 스캔 수치(673 파일 · 36,877회 · 깊이 6 · 적중 0)는 그대로였다.

### 실수 #430

430. **드물게만 타는 경로는 가짜로 태운 회귀만으론 모른다 — 운영 데이터로 매일 재자 첫 실행에
    결함 둘이 나왔다**(2026-10-04 #429 후속): 키 없는 격리 자식(`dart_gap_audit`)이 실제 진입점을
    태우자 ① 회사 목록 로더가 다운로드 실패를 **프로세스 수명 내내** 빈 목록으로 기억했고(#161 —
    10분 뒤 다시 묻고 만료 캐시를 쓴다, #384) ② trade 보고서가 그 빈 목록을 '미확보' 로 적었다(#82).
    같은 병 셋: 원천의 '없다' 와 수신 실패를 None 하나로 받아 둘 다 6시간 믿었고(사유를 같은 호출에
    싣는다, #160) · 본문이 기대는 키를 하나만 캐시 이름에 실었고(축 넷, #38) · 이름에 버전을 싣는
    캐시는 지우는 코드가 없어 쌓였다(남길지는 이름을 짓는 쪽이 판정). 진단 자식의 환경은 허용 목록(#24).
    ⚠️ '언제나' 판정을 최소 고정점으로 재면 서로 옮겨 담는 순환을 놓친다 — 바닥에 닿는 최대 고정점으로
    재고, 오라클이 없는 모양은 **차분 퍼징**으로 반례를 찾을 것(#91). (#291) 이득 없는 가드는 지운다.
    → REFERENCE §실수 #430

2026-10-04 사용자가 "계속 남은거 있다고 하지말고 할수 있는건 모두 다 끝내줘" 라고 했다 — #429 의 docs/tests.md '못 보는 축' 목록 전부와, #429 의 ①②(못 물어본 곳은 짧게만 굽는다 · 키 없으면 빈칸 사유)가 운영 데이터에서도 그렇게 되는지 재는 일, 그리고 시세·차트 캐시의 옛 파일이었다.

①② 를 재는 감사(`bot/scripts/dart_gap_audit.py`, 일일 sweep 등록)를 먼저 만들었다. 두 갈래는 일시 실패·키 부재 때만 타서 운영에선 볼 일이 없었다. 감사는 운영 캐시(표 롤링·수주잔고)를 읽기만 하고, API 키를 하나도 넘기지 않은 격리 자식(HOME·cwd 임시 · 환경은 허용 목록, #24 — 거부 목록은 다음 키 이름을 못 막는다)에서 운영 종목 하나를 실제 진입점(스냅샷 수집 · 종목 페이지 · 라이브 오버레이 · 분기실적 · 성장 카드 · 차트 마커 · DART 피드 · trade 회사 보고서)으로 태웠다. 첫 실행에서 결함 둘이 나왔다. 회사 목록(corpCode) 로더가 다운로드 실패를 프로세스 수명 내내 빈 목록으로 기억했다 — 싱글턴이라 일시 실패 한 번이 재시작 전까지 이름→코드 조회를 전부 죽였다(#161). 10분 뒤 다시 묻고, 만료된 디스크 캐시가 있으면 빈 목록 대신 그것을 쓰게 했다(#384 — 회사 목록은 천천히 바뀐다). trade 회사 보고서는 그 빈 목록 때문에 이름을 못 풀면 '미확보(비상장·해외·미발견)' 라고 적었다 — `corp_map_ready()` 로 갈라 키 없음 · 회사 목록 조회 실패를 사유로 적게 했다(#82). 감사가 화면에서 사유 문장을 찾을 때 쓰는 대상 문구는 화면이 쓰는 표(`KEYLESS_WHAT`)를 같이 쓰게 했다(#38 — 두 벌이면 한쪽만 고쳐져 감사가 눈이 먼다).

#429 가 남긴 제품 쪽 넷도 고쳤다. 키 있는 빈손 메모는 `get_normalized_financials` 가 원천의 '없다'(013)와 수신 실패를 같은 None 으로 줘서 일시 실패 한 번이 6시간 빈 재무였다 — 같은 호출에 사유를 싣게 했고(`why=`, #160), 원천이 답한 것만 6시간 · 나머지는 30분 믿게 했다. 법인 정보·임원 지분 칸은 키가 생겨도 다시 받지 않았다 — 수집기를 밖으로 빼(`collect_kr_company`·`collect_kr_insiders`) 재무·공시와 같은 길로 다시 받게 했다. 무거운 시세 본문 캐시 이름은 DART 키만 갈랐는데 그 본문은 KRX 로그인 · DATA_GO_KR · Finnhub 키에 따라서도 문장이 바뀌었다 — 축 넷을 이름에 싣고 판정은 렌더와 같은 술어를 쓰게 했다. 그리고 이름에 버전을 싣는 캐시(시세 · 차트 · DART 표 · 수주잔고)는 버전이 오르면 옛 이름 파일을 아무도 다시 열지 않는데 지우는 코드가 없어 종목마다 쌓였다 — 서버 시작 때 '핸들러가 그 파일을 아직 서빙할 수 있나' 하나로 가르는 정리 루틴을 뒀고, 공용 캐시 디렉터리는 이름을 짓는 모듈만 판정하게 했다 — `finviz_client.purge_expired` 는 기계만 갖고, 접두·수명은 주인이 넘기게 했다.

스캐너는 #429 목록을 넷으로 묶어 메웠다 — A 쓰기 축(다른 모듈의 쓰기 · `update`·`setdefault`·`pop`·`del`·`clear` · 식별자가 아닌 문자열 칸 · 음수·변수 칸 · 그 자리에서 부른 `globals()`·`vars()`·`__dict__`·`sys.modules`·`importlib` — 변수·인자에 담아 쓰는 형태는 못 본다), B 호출 축(`atexit.register`·`weakref.finalize`·`ExitStack.callback`·`sched` · 위치로 넘긴 `Thread` target · 변수로 넘긴 `args=` · 슬라이스·풀기 · lambda 공장 · property · await · 대상 모르는 메서드), C 흐름·클래스 축(같은 블록에서 닿는 정의 · 모듈 맨 위 마지막 바인딩 · 장식 별칭 · C3 MRO · 남의 클래스의 self 쓰기), D else 판정(칸·객체 속성·`or`/`and`·`d or 기본값` · 닫힌 세계 인자 · `.get` 기본값)와 보관소끼리 서로 옮겨 담는 순환이었다. 순환은 옛 판의 최소 고정점이면 바닥(공장 호출)에 닿는 순환도 증명되지 않아 놓쳤다 — 순환의 뿌리를 참으로 가정해 다시 재고, 가정한 참이 전부 다시 참일 때까지(자기 일관) 회차를 돌리고, 바닥에 닿지 않는 순환은 기각하는 E-게이트 최대 고정점으로 바꿨다. 무작위 보관소 그래프 28,000개에서 오라클(`_egated_gfp`)과 정확히 같았다. 펼친 dict 는 마지막 펼침 **뒤** 에 적은 칸을 확정으로 보게 했고(같은 열쇠는 마지막이 이긴다 — 옛 판은 첫 칸을 봤다), 그 칸이 펼침 앞에 있는 모양만 모른다로 남겼다. 남은 것은 정적으로 가를 수 없는 경계와 엄격 쪽 셋이었다 — 지연 초기화 보관소(의도) · 반복문 바퀴 수 · 실행 중에 정해지는 이름 · 칸 뒤의 펼침·상수 아닌 열쇠 · 열린 함수의 인자 else, 그리고 대상을 못 찾은 메서드 이름 · 변수에 담은 이름공간을 통한 쓰기 · 세터 인자로 오는 None(셋 다 오탐 쪽이라 걸리면 게이트가 빨개진다).

D 의 뮤테이션 34종 중 넷이 살아남았다. D28(`_is_carrier` 의 앞선 대입 판정이 참이면 나머지를 단락)은 무작위 보관소 그래프로는 못 태웠다 — 그 생성기에는 함수 안의 앞선 대입이 없었다. 앞선 대입 사슬을 섞는 생성기로 **원본과 변형의 차분**을 보자(오라클 없이) 3,000개 중 78개가 갈렸고, 줄여 보니 `G1 = None or G1` 이 G1 가정에만 기대 참이 되면 단락이 G1 의 다른 바인딩(G4 → G2 → 공장)이 주는 바닥을 못 모아 G3 가 바닥 없는 순환으로 기각됐다. 그 반례를 픽스처로 뒀다. D33(`.get` 기본값의 '빈 값이면 버린다' 검사)은 빈 기본값이 어느 판정에서도 클라이언트를 싣지 않아 지워도 전 슈트·레포 스캔·표적 사례가 같았다 — (#291) 같은 답을 두 번 막는 죽은 가드라 지웠다. D22(거짓의 기댐까지 올림)·D24(바깥 가정에 기댄 참도 확정)는 무작위 그래프 4,000 · 앞선 대입 차분 3,000 · 손으로 만든 중첩 순환에서 답을 바꾸는 입력을 못 찾았다 — 바깥 가정에 기댄 참은 거짓 가지에서만 생기고 그 가지는 첫 회차에 메모돼 마지막 회차엔 거의 남지 않았다. 도달 불가라고 재지는 않았으므로 방어로 남기고 그렇게 적었다(#377). 펼친 dict 변경의 변형 넷은 전부 잡혔다.

배포 전 독립 리뷰(32ab38b..3fe469a)는 Blocking·High 없이 Medium 둘·Low 여덟·Nit 하나를 남겼고 전부 반영했다. M1 — 회사 목록 다시 받기에 락이 없어, 재시도 창이 지나면 여러 스레드가 함께 받으러 갔고 늦게 실패한 쪽이 먼저 성공한 쪽의 새 목록을 자기가 들고 들어온 만료 캐시(또는 빈 목록)로 덮을 수 있었다 — 다시 받기를 프로세스 전역 락 안에 두고 락을 잡은 뒤 다시 확인하게 했다(순서는 이벤트로 맞춘 테스트, #128). M2 — 스캐너가 `{'d': get_dart(), k: None}` 처럼 상수가 아닌 열쇠가 뒤에 오는 dict 의 'd' 를 언제나 클라이언트로 봐 살아 있는 else 를 죽었다고 했다 — 펼침과 같은 갈래로 묶었다. L — 문서가 이름공간 쓰기를 실제보다 넓게 주장했다(그 자리에서 부른 식만 본다 — 변수에 담은 형태와 세터 인자로 오는 None 은 엄격 쪽으로 적었다) · 빈 재무 사유가 실제 목록 실패를 '회사 코드 없음' 으로 적었다(로더는 던지지 않고 빈 목록을 준다 — 빈 목록·만료 목록이면 목록 실패로 적게 했다) · 다시 받은 법인·임원 칸을 기억하지 않아 렌더마다 수집을 되풀이했다(임원 지분은 디스크 캐시가 없어 매번 동기 HTTP — 받은 값을 6시간 기억하게 했다) · 키 없는 프로세스는 만료 캐시를 영영 쥐었다(재시도 창마다 디스크를 다시 읽게 했다) · 실패 뒤 역방향 표를 다시 만드는 줄이 무가드였다 · 공용 캐시 정리의 stat→unlink 경합(대가는 캐시 미스 한 번이라 받아들이고 그렇게 적었다) · 감사 자식이 프록시·인증서 변수를 못 받아 프록시 호스트에서 원천을 탓했다(허용 목록에 더했다 — 키 이름은 여전히 안 넘어간다) · dict 가 아닌 만료 캐시가 로더 밖으로 던졌다.

### 실수 #432

432. **게이트 밖에 놓인 테스트 파일 하나가 4개 전부 빨간불인 채 제품 결함 둘을 숨기고
    있었다 — 트리를 세는 가드가 레포 최상위 파일을 이유 없이 면제했다**(2026-10-04
    `test_eson_integration.py`): 게이트 완전성 가드(#370)는 디렉터리 트리만 세어 최상위
    `test_*.py` 가 어느 실행에도 안 실렸다(#54). 최상위 테스트 파일은 따로 세어 막는다(#24).
    ⚠️ 같은 라운드의 짝(가운데 다섯은 독립 리뷰가 잡았다): 날짜를 저장 형식에서 잘라내지 말
    것 — UTC `[:10]` 이라 같은 KST 날의 글도 01시와 10시가 ±2일 창 판정을 다르게 받았다
    (바로잡자 실물에서 움직인 경계는 늦은 쪽이었다 — 인과는 재고 적을 것, #165) · 직렬화를
    고쳤으면 기대 문자열이 아니라 그 디코더로 왕복해 잴 것 · 변환기가 이미 있으면 새것도
    같은 대조 회귀에 넣을 것(#38) · 예산은 대기가 난 자리만이 아니라 **반복마다** 보고,
    라이브러리가 혼자 자는 대기도 남은 예산에 맞출 것 · diff 로 트리거한 설치는 한 번
    실패하면 다시 안 돈다 — 상태(마커)로 대조할 것 · 가드 대상을 '그 가드를 부르는 것' 으로
    고르면 빠뜨린 것이 빠진다(순환 — 위험의 모양으로 고를 것) · 붙이기 전에 그 이름을
    grep(#59) · bash `${v: -N}` 은 v 가 N 자보다 짧으면 빈 문자열이다.
    ⚠️ 배포 스크립트를 바꾼 배포는 옛 판이 끝까지 돈다 — reset 이 새 inode 를 만들고 bash 는
    옛 파일을 읽는다(실측) · 새 동작은 다음 배포부터라고 적는다.
    → REFERENCE §실수 #432

2026-10-04 사용자가 "할수 있는건 모두 다 끝내줘" 라고 했다 — 앞선 라운드들이 '못 보는 축' 이나 별도 과제로 남긴 것 중 코드로 닫을 수 있는 여섯(미국채 `--why` 헤더의 KST · 수출입 날짜의 KST · ingest 순서 · 루트 테스트 게이트 · 동기화 실행 예산 · pip 자동 설치)을 닫았다.

루트의 `test_eson_integration.py` 는 게이트 완전성 가드(#370)가 디렉터리 트리만 세어 어느 실행에도 안 실렸고, `tests/` 로 옮기자 4개가 전부 빨간불이었다. 그 안에 제품 결함 둘이 있었다 — 직렬화 머리줄이 f-string 이 아닌데 이중 중괄호를 써서 `{{` 가 그대로 나갔고, `decode_cell` 이 셀의 첫 글자가 아니라 셀 전체를 비교해 따옴표·괄호로 시작하는 셀을 못 풀었다. 첫 판은 기대 문자열만 맞췄는데, 독립 리뷰가 그 출력을 레포의 디코더에 넣자 머리줄에 `[N]` 이 없어 레코드가 통째로 빠졌고 `=` 가 든 문장은 스칼라로 읽혔다. 핸드오프 직렬화를 `bot.eson.encode_document` 로 바꿨고 테스트는 `decode_document` 왕복(탭·`=`·따옴표로 시작하는 값·None)으로 다시 썼다.

수출입 화면의 날짜는 UTC ISO 문자열의 `[:10]` 이라 UTC 날이었다. 첫 판의 서술은 'health 가 정상 발표를 미수신으로 알릴 수 있었다' 였는데, 그 근거는 발표 2일 전 새벽에 1~10일치가 올라오는 합성 픽스처뿐이었다. 독립 리뷰가 옛 판과 새 판을 나란히 재자 실물에서 움직인 경계는 반대쪽이었고, 이 서술을 쓰며 같은 측정을 다시 돌려 확인했다: 발표 당일 KST 07:00 글은 두 판 다 알리지 않았고, 발표 +3일 KST 01:00 글은 새 판만 알렸고(옛 판은 UTC 로 +2일이라 창 안으로 셌다), 같은 +3일의 KST 10:00 글은 두 판 다 알렸다. 옛 판은 같은 KST 날의 글을 시각대에 따라 다르게 판정했고, 바로잡은 판은 창의 양 끝을 KST 날로 맞췄다. 첫 판은 또 `kst_day` 를 'KST 변환은 이 한 곳(#38)' 이라 적었지만 trade 안에는 이미 변환기가 둘 있었다(`dashboard_audit._posted_date` · `daily_digest._kst_date_of`, 서로 대조하는 회귀가 있었다). 셋째를 그 대조 회귀에 넣었고, 못 읽는 값에서만 갈리는 차이(판정 도구 둘은 비우고 표시용 `kst_day` 는 원문을 돌려준다)도 거기 못박았다. 남은 UTC 절단 가운데 알림 카드의 `ingested_at` 과 미적재 알림의 수신 시각은 라벨 붙은 KST 로 바꿨고, 미디어 날짜 디렉터리처럼 UTC 여야 맞는 자리는 그대로 뒀다.

동기화 실행 예산은 첫 판에서 FloodWait 이 난 자리에서만 남은 예산을 봤다. 독립 리뷰가 그 사각 둘을 가짜 시계로 재현했다: 허용된 대기 뒤의 유닛 루프에는 예산 검사가 없어 재개가 510초 언저리면 남은 유닛이 600초를 넘겼고, telethon 은 `flood_sleep_threshold`(기본 60초) 이하의 FloodWait 을 스스로 자서 그 대기가 `except FloodWaitError` 에 오지 않았다. 유닛마다 남은 예산을 다시 보게 했고(`run_budget_spent` — 예산 소진은 '긴 FloodWait' 과 다른 갈래 `budget` 이라 재시도 셈에 넣지 않았다), 매 반복 앞에서 telethon 의 자동 대기 상한을 (재시도+2) × 상한 ≤ 남은 예산 − 여유 30초가 되게 낮췄다(`cap_flood_sleep`, 설치된 telethon 의 실물 클라이언트로도 쟀다). 훑기 단계에도 같은 두 겹(글마다 남은 예산 · 첫 페이지 요청 전과 글마다 상한)을 넣었고 — 셀프리뷰가 그 단계만 상한을 안 건드린 것을 찾았다 — 그 단계의 긴 FloodWait 도 알림 없이 죽던 갈래라 같은 중단 알림으로 끝나게 했다(dry-run 은 알리지 않았다). 가드의 대상도 바꿨다 — 첫 판은 '`flood_wait_overruns(` 를 부르는 스크립트' 를 대상으로 골라, 예산 호출을 빠뜨린 새 동기화가 대상에서 빠지는 순환이었다. 이제 FloodWaitError 를 잡아 기다리는 스크립트 × `Type=oneshot`+`TimeoutStartSec` 유닛을 대상으로 고르고, 예산을 빠뜨린 합성 동기화로 가드가 실제로 발화하는지 쟀다.

pip 자동 설치는 첫 판에서 핀 파일이 바뀐 배포에만 돌아, 한 번 실패하면 핀을 건드리지 않는 다음 배포들이 다시 부르지 않았다. 일시 실패 하나가 조용하고 영구적인 핀↔venv 불일치가 됐고, 문서는 그 상태를 #404 세션 형식 가드가 막는다고 적었지만 리뷰의 실측에서 그 가드는 설치판 ≠ 핀 · 세션 형식 = 설치판인 상태를 막지도 알리지도 않았다. 성공한 설치의 `requirements.txt` sha256 을 마커로 남겨 매 배포가 대조하게 했고, 실패 알림이 빠지던 두 갈래(trade-bot 재시작 실패 · 재시작 뒤 비활성)에도 설치 결과를 실었다. pip 는 `.env` 를 export 한 환경 대신 최소 환경(`env -i` + HOME·PATH·프록시·`PIP_*`)으로 돌렸고, 타임아웃(rc 124)에 이름을 붙였고, 오류 꼬리는 ASCII 만 남겨 C 로캘의 바이트 단위 자르기가 글자를 쪼개지 못하게 했다. 하네스의 PATH 에는 가짜 `sleep` 이 있어 타임아웃 테스트가 처음엔 아무것도 안 쟀고(`command -p sleep` 으로 고쳤다), `env -i` 는 가짜 pip 가 쓰던 상태 경로 변수까지 지워 그 경로를 가짜 pip 안에 굽게 했다.

ingest 순서는 같은 원 게시 시각이면 inbox 순서라고 네 곳에 적었지만 실제로는 '앨범 먼저 → 단독' 이었다(리뷰 실측). 단위 목록을 첫 행의 inbox 순서로 만들게 고쳐 서술이 참이 됐고, 시각을 못 읽는 단위를 가장 이르게 두는 계약은 자기 상수와 비교하던 동어반복 테스트를 실제 순서 단언으로 바꿨다. 루트 게이트 가드는 판정을 테스트 본문에서 `_gate_problems` 로 빼 발화 테스트가 같은 판정을 태우게 했고(옛 판은 단언을 꺼도 아무도 몰랐다), `.py` 접미 필터는 최상위 `test_plan.md` 픽스처로 따로 쟀다.

병합 직전 PR 본문의 'VM 에서 달라지는 것' 을 코드로 다시 확인하다 하나가 틀린 것을 찾았다 — '첫 trade 배포에서 pip 가 돈다' 고 적었는데, 자동 배포 유닛은 레포 안의 `deploy/trade-auto-update.sh` 를 직접 실행했고 그 스크립트가 도중에 `git reset --hard` 로 자기 파일을 바꿨다. 샌드박스에서 자기를 reset 하는 스크립트를 git 으로 재 보니 reset 은 파일을 새 inode 로 바꿨고, 돌고 있던 bash 는 열어 둔 옛 파일을 끝까지 읽어 첫 실행은 옛 판을, 둘째 실행은 새 판을 출력했다. 그래서 pip 자동 설치는 이 동작을 들여온 배포가 아니라 그다음 trade 관련 배포에서 처음 돈다고 본문을 고쳐 병합했고, 재시작 판정처럼 이 스크립트 안의 판정을 바꾼 배포도 옛 판정으로 처리됐다는 사실을 automation.md 의 두 배포 행(NOAH·trade)에 적었다.
