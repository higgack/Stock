# CLAUDE.md 룰 ↔ 테스트 커버리지 매핑

> pm-ai-shipping 스킬의 "intended vs implemented" 감사 패턴 채택(2026-07-26) —
> CLAUDE.md 가 강제하는 룰이 실제로 (a) 자동 테스트로 검증되는지 (b) 관례/수동 리뷰로만
> 강제되는지 (c) 검증 자체가 안 되는지 한 표로 추적. 신규 룰 추가 시 이 표 갱신(같은 커밋).
> "추측보고 금지" 원칙을 이 문서 자체에도 적용 — 확인 못 한 항목은 "미확인"으로 명시,
> 있다고 단정하지 않는다.

## 방법론 노트 — 왜 RULE 1-15 는 대부분 "관례로만"인가

`RULE 1-15`(`TradingAgents/tradingagents/agents/analysts/fundamentals_analyst.py`)는
분석가 LLM 에게 주는 **프롬프트 지시문**(예: "RULE 1 — 기간 라벨은 연도 내림차순",
"RULE 7 — 5거래일 horizon 명시 판정 필수")이지 결정론적 코드 로직이 아니다. LLM 이
매번 지시를 정확히 따르는지는 pytest 로 단정할 수 없어(같은 프롬프트도 출력이 매번
다를 수 있음), 실제 검증은 CLAUDE.md "Per-ticker 분석 검증 7축"(숫자정확성·글일관성·
형식·논리·분석가연결·데이터vs환각·5거래일horizon)의 **수동/에이전트 리뷰**가 담당한다.
이건 설계 의도이지 커버리지 공백이 아니다 — 다만 프롬프트 문구 자체가 소스에 실재하는지
(grep 가능한지)는 회귀 테스트로 고정할 수 있고, 실제로 일부는 그렇게 돼 있다.

## RULE 1-15 (`fundamentals_analyst.py`)

| RULE | 내용(요약) | 자동 테스트 | 비고 |
|---|---|---|---|
| 1 | 기간 라벨 연도 내림차순 + 콤마 스타일 | 미확인 | 프롬프트 텍스트, 7축 리뷰 §3(형식)에서 수동 검증 |
| 2 / 2.0.1 / 2.1 | 실제 peer 비교, 실제 티커만 | 미확인 | 7축 §2(글일관성)·§6(데이터vs환각) |
| 3 | DCF 시나리오 수치 형식 | 미확인 | 7축 §1(숫자정확성) — DCF 는 reference 전용(§7) |
| 4 | Point-in-time 정확성 | 미확인 | 7축 §6 |
| 5 | 다운스트림 헤더 재발행 금지 | 미확인 | 형식 규칙, grep 가능하나 미테스트 |
| 6 | 음수 장부가치(P/B) 처리 | 미확인 | |
| 7 | 명시적 판정 필수(5거래일 horizon) | 미확인 | 7축 §7 — 결론이 장기 thesis 아닌지 |
| 8 / 8.1 / 8.2 | 분기 현금흐름·분기합 vs 연간 정합성·PER null 설명 | 미확인 | 7축 §1 "분기합 ±10% vs 연간" 이 이 룰의 실행판 |
| 9 | 재벌집단 리스크(KR 전용) | 미확인 | |
| 10-14 | 산업별 정책/매크로 dominant 변수(KR/JP/US/CN/TW) | 미확인 | universal-market 원칙 자체(코드 게이트)는 별도 |
| 15 | 실적콜 제약 추출(universal) | 미확인 | |

## Corp-action HARD GUARD (`bot/analyzer.py`)

| 대상 | 함수 | 자동 테스트 | 비고 |
|---|---|---|---|
| HARD GUARD 위반 감지·경고 삽입(감자/분할 언급 시 기술지표 인용 차단) | `_hard_guard_warn` (analyzer.py:2140) | **없음** — grep 결과 `tests/test_regression.py` 내 "HARD GUARD" 매치 2건은 전부 **다른 가드**(현재가 데이터 이상 HARD GUARD)에 대한 것이지 corp-action 가드가 아님 | 갭. corp action 키워드(감자완료/무상증자/주식분할 등) 검출 후 실제로 경고가 삽입되는지 직접 검증하는 테스트 부재 |

## 분석가 stance 추출 (`bot/analyzer.py::_extract_stance`)

| 대상 | 자동 테스트 | 비고 |
|---|---|---|
| `<<STANCE:BUY\|HOLD\|SELL>>` sentinel(2026-07-26 신규, Pass -1 최우선) | ✅ `TestStanceSentinel20260726` (7개) | 각 방향·대소문자무관·마지막occurrence우선·프로즈와 충돌시 sentinel 승·sentinel 부재 시 폴백 무변화·형식오류 무시·배선(4 분석가 전부 `get_analyst_directive()` 호출) 검증 |
| 정규식/키워드 다단계 폴백(Pass 0-3 — 인용등급 중화·false-friend 중화·conclusion-zone 우선 등, 각각 실제 프로덕션 회귀로 도입됨: 009450.KS/9988.HK/2382.TW/ALAB/300750.SZ 등 코드 주석 참조) | **없음** | 이번 배치 전까지 이 함수 전체가 **자동 테스트 0건**이었음(순수 결정론적 Python 함수인데도) — 발견 자체가 이 문서의 존재 이유. sentinel 도입으로 향후 신규 분석은 대부분 Pass -1 에서 끝나 폴백 의존도가 줄지만, 폴백 코드 자체의 회귀 고정은 여전히 갭 |

## PM override discipline (`bot/analyzer.py`)

| 대상 | 함수 | 자동 테스트 | 비고 |
|---|---|---|---|
| 강제-HOLD 배너 문구·라우팅(in-graph 센티넬 + override_rating 이중경로) | `_detect_discipline_forced_hold_banner` | ✅ `TestPMOverrideDisciplineBanner` (3개) | 배선 존재·오해문구 미사용·1차등급 복원 파싱 검증 |
| PM 원문 등급 마스킹(강제 HOLD 시 비-Hold 등급 취소선) | `_mask_overridden_pm_rating` | ✅ `TestPmOverrideRatingMask` (4개+) | ast 로 함수 추출 후 exec — yfinance 의존 모듈 통 import 없이 유닛테스트 |
| **override 트리거 자체**(RSI≥75/≤25, ±5일 임박 catalyst, data-availability HOLD 판정 로직) | `_has_pm_override_trigger`, `_check_pm_override_required` (analyzer.py:882, 943) | **없음** | 갭 — 위 두 항목은 트리거가 이미 있다고 가정한 뒤의 **표시 레이어**만 검증. 트리거 판정 자체(예: RSI 74.9 는 트리거 안 됨, 75.0 은 됨 같은 경계값)는 미검증 |

## 리스크게이트 (`bot/risk_gate.py`, 참고 — 2026-07-26 배치에서 강화)

| 대상 | 자동 테스트 | 비고 |
|---|---|---|
| 일일/주간/월간 손실한도, 연속손실 쿨다운, 복수매매 차단, `side=="sell"` 조기허용 | ✅ `TestRiskGateExpansion20260726` 외 다수 | 이 파일은 이번 배치에서 신규 게이트 추가 시 전부 테스트 동반 — RULE 1-15/override 트리거와 달리 결정론적 코드라 pytest 로 경계값까지 고정 가능했던 사례 |

## 지시서 자체의 룰 (`tests/test_docs_consistency.py`, 2026-09-12 접기 도구 추가)

| 룰 | 검증 | 테스트 |
|---|---|---|
| CLAUDE.md 는 매 턴 주입되므로 예산 안 | ✅ 자동 | `test_injected_rules_file_stays_within_budget`(330,000자 — 넘으면 접을 게 남았는지까지 말한다) |
| 접기는 **과거 사건 보고만** 버린다(규칙 문장 유실 금지, #287) | ✅ 자동 | `test_folding_only_drops_incident_narrative` — REFERENCE 사본에서 **독립 구현**으로 다시 뽑아 대조(제품 함수를 부르면 동어반복, #292) |
| `N. ` 로 시작하는 줄은 전부 제 항목 | ✅ 자동 | `test_every_numbered_line_parses_as_its_own_entry`(#23 유실 사고의 회귀) |
| 접기가 계열 색인의 인용 코퍼스를 깎지 않는다 | ✅ 자동 | `test_folding_does_not_thin_the_citation_corpus` |
| 오래된 항목이 안 접힌 채 쌓이지 않는다 | ✅ 자동 | `test_old_entries_are_folded_not_left_to_grow`(20개 초과 시 실패 + 실행 명령 인쇄) |
| 손 접기 예외는 레거시 39건뿐 | ✅ 자동 | `test_hand_fold_allowlist_stays_small_and_resolves`(크기 단언) |
| 접기 도구의 단위 계약(전문 사본·멱등·창·표시폭·번호 순서) | ✅ 자동 | `tests/test_regression.py::TestClaudeMdFold20260912` 7건 |

## 네이버 경유 위젯 — 사다리·가시성 (2026-09-12, #349)

| 룰 | 검증 | 테스트 |
|---|---|---|
| 큰 한도가 거절돼도 **직전 한도로 받은 행을 버리지 않는다**(#136·#148) | ✅ 자동 | `TestThemeSizeRejectionKeepsRows20260912::test_larger_limit_rejected_keeps_the_smaller_limits_rows` (+ 반대 증거: 첫 한도부터 실패하면 실패로 보고) |
| 부분은 **냉각으로 기억하지 않는다**(모집단이 오가지 않는다·수렴한다) · 일시정지도 기억하지 않는다(#79) | ✅ 자동 | `…::test_partial_is_not_remembered_and_stays_consistent` · `…::test_paused_partial_is_still_not_remembered` |
| 부분이 싼 **이유**(1단에서 끝나고 옛 HTML 7쪽을 안 걷는다, #61) | ✅ 자동 | `…::test_partial_walk_stops_at_the_first_rung`(호출 수·HTML 미주행을 값으로) |
| 실패 사유는 원인을 **단정하지 않는다**(#165) | ✅ 자동 | `…::test_larger_limit_rejected_keeps_the_smaller_limits_rows`('거절' 어휘 금지 단언) |
| 상한을 알면 **더 큰 크기를 안 묻는다** · 상한을 안 말하면 **절반으로 물러난다**(#171) | ✅ 자동 | `TestParamSchemaProbe20260912::test_known_cap_stops_the_ladder` · `…::test_unexplained_rejection_halves_instead_of_giving_up` |
| 오류 봉투가 **두 벌**(zod `message` · RFC7807 `result`) — 둘 다 파싱한다(#73) | ✅ 자동 | `TestSecondErrorEnvelopeShape20260912` 4건(구조화 출력·형제 봉투 무손상·차이 판정·배선) |
| **차이 자체가 측정** — 같은 요청에서 이 키만 4xx 면 있음(5xx 제외, #165) | ✅ 자동 | `…::test_status_differential_is_itself_the_measurement` |
| 절반 물러나기는 **4xx(크기 거절)일 때만** — 타임아웃·429·404·일시정지엔 안 한다 | ✅ 자동 | `…::test_halving_only_on_size_rejections` |
| 뒷단이 더 짧게 주면 **앞단의 부분 증거가 남는다**(완전본으로 캐시 금지) | ✅ 자동 | `…::test_shorter_later_size_does_not_erase_partial_evidence` |
| 키 매칭은 **토큰 경계** · 행 수 변화 = 있음 · 일시정지 ≠ 도달 실패 · 0건이면 실패 고지 | ✅ 자동 | `…::test_page_candidate_is_not_matched_inside_pagesize` 외 3건 |
| 광고한 CLI 플래그가 **실제로 디스패치**된다(#252) | ✅ 자동 | `…::test_cli_flag_actually_dispatches`(main 을 태운다) |
| 파라미터 이름은 **지어내지 않고 원천에 묻는다**(읽기 전용·후보 전수·갈래 셋) | ✅ 자동 | `…::test_three_verdicts_are_distinguished` · `…::test_probe_is_read_only_and_covers_every_candidate` |
| 그 요약이 **제품 진입점(`get_json`)을 통과**한다(중복제거 최적화가 자료형을 바꿔 기능이 죽었다, #20·#79) | ✅ 자동 | `TestZodBriefSurvivesRealGetJson20260912::test_cap_survives_the_real_call_path` |
| 상한은 **`pageSize` 것만** 읽는다(`page` 상한에 납치되지 않는다) | ✅ 자동 | `…::test_page_bound_does_not_hijack_the_pagesize_cap` |
| 요약도 태그·`<`/`>` 제거를 거치고 **마스킹이 자르기보다 먼저**(§Secrets) | ✅ 자동 | `…::test_brief_is_sanitized_and_masked`(경계가 값 한가운데) |
| 네이버 zod 오류 봉투는 **자르기 전에 구조로 요약**(결정적 숫자가 잘리지 않는다, #156) | ✅ 자동 | `TestNaverZodErrorIsReadable20260912` 3건(실측 바이트 픽스처 · 상한 읽기 · 비-JSON 폴백) |
| 한도는 추측이 아니라 **원천이 말한 값**으로 재시도(비교 대상 = 성공한 최대 한도) | ✅ 자동 | `TestThemeLadderUsesDeclaredCap20260912::test_rejected_size_retries_at_the_declared_cap` |
| 사유를 합칠 땐 **더 행동 가능한 쪽이 앞**이고 둘 다 남는다 · 실패한 쪽 번호를 적는다(#275·#82) | ✅ 자동 | `…::test_prior_reason_is_not_overwritten_by_the_cap_rejection` · `…::test_failing_page_number_is_named` |
| non-200 에서 **원천이 적어 보낸 거절 사유**를 사유에 싣는다(#325·#82) — 단 비밀값 마스킹·HTML 안전·euc-kr 까지 | ✅ 자동 | `TestNaverErrorBodyIsCaptured20260912` 5건(왕복 `reason_rank`·HTML 안전·마스킹 단일 출처·euc-kr·`get_json` 배선) |
| '요청 모양 오류' 4xx 는 **(400·413·414·422) 만** — 429·401·403·404 는 키 존재의 증거가 아니다(#82) | ✅ 자동 | `TestSecondErrorEnvelopeShape20260912::test_rate_limit_and_auth_are_not_presence` |
| 여러 후보가 **같은 상태**로 거절되면 키가 아니라 **환경 변화**로 내린다(#45·#165) | ✅ 자동 | `…::test_shared_status_is_environment_not_a_key`(프로브 전체를 태운다) |
| RFC7807 `detail` 은 **맨 앞에** 싣고 한도는 300 — 자르기는 늘 꼬리를 먹는다(#156·#350) | ✅ 자동 | `…::test_long_rfc7807_detail_is_not_truncated_away`(머리말 길이로 순서를 강제) |
| `message` 와 `result` 가 같은 문구면 **두 번 싣지 않는다** | ✅ 자동 | `…::test_string_result_is_not_duplicated` |
| 허용값 목록은 **어구가 아니라 구조로** 읽고(미끼 되읊기 제외·문장 배제·비-미끼 괄호가 둘이면 긴 쪽) 우리가 열거하지 않는다(#24·#65) | ✅ 자동 | `TestSortCoverageProbe20260912::test_allowed_values_reads_the_real_rejection` 외 3건(실측 바이트 픽스처·#91 발화 확인) |
| 허용값을 못 읽은 것이 **우리가 잘라서**면 '거절되지 않음' 이라 말하지 않는다 — 갈래가 다르면 처방도 다르다(#82·#156·#350) | ✅ 자동 | `…::test_truncated_list_is_not_called_unreadable`(실제 바이트로 `_sanitize` 파이프라인을 태운다) |
| 합집합 커버리지는 **화면이 그리는 행**만 센다 — 키만 베끼면 모집단이 갈린다(#35·#45·#38) | ✅ 자동 | `…::test_theme_ids_count_only_what_the_screen_draws`(`parse_theme_json` 위임 + 반대 증거) |
| 정렬이 **순서만 바꾸는지 천장을 넘는지**를 재서 말한다 — 배선 전에 측정(#12·#79·#351) | ✅ 자동 | `…::test_union_growth_is_reported_when_sorts_differ` · `…::test_order_only_sorts_are_called_out` |
| **일부만 재고 '천장을 못 넘는다'고 단정하지 않는다** — '자란다'만 부분 측정에서 참(#165·#54·#274) · 실패가 같은 상태로 몰리면 환경(#45) | ✅ 자동 | `…::test_partial_measurement_never_claims_the_ceiling` 외 3건(0종 ❌ · 부분 ❓ · 부분이어도 성장은 단정) |
| 첫 크기가 거절되면 **원천이 말한 상한**으로 다시 묻고(#350) 상한을 안 적으면 **레포가 이미 쓰는 더 작은 크기**로(#351·§작업 원칙) · 상한은 **줄일 때만** 상한(#91) · 읽기 전용(#264) | ✅ 자동 | `…::test_declared_cap_is_used_when_the_first_size_is_rejected` 외 4건(캐시 디렉터리 비었음 단언 포함) |
| 광고한 `--probe-sorts` 가 **실제로 디스패치**된다(#252) | ✅ 자동 | `…::test_cli_flag_actually_dispatches`(main 을 태운다) |
| 정렬을 섞어 **한 요청 천장 너머**를 모은다 — 실측 200→266개이고 완전본이면 캐시된다(#353) | ✅ 자동 | `TestThemeSortSweep20260912::test_sorts_recover_the_whole_universe_and_it_is_cached`(수집기 E2E + 캐시 파일) |
| 훑기가 **한 종목도 못 늘리면** 완전본이라 말하지 않는다(#165·#341) | ✅ 자동 | `…::test_barren_sort_sweep_is_not_called_complete` |
| `partial`(완전본 금지)과 `lost`(훑기로 못 메움)는 **다른 사실** — 훑기의 성공이 손실을 못 덮는다(#351b) | ✅ 자동 | `…::test_ladder_data_loss_is_not_erased_by_a_clean_sweep` · `…::test_page_cap_loss_is_not_erased_either` |
| 훑기는 **이긴 단의 크기**로 묻고 `page` 를 안 얹는다 · 연속 0종·연속 실패면 멈춘다(#61) | ✅ 자동 | `…::test_sweep_asks_with_the_winning_page_size` 외 3건 |
| 거절당한 정렬은 **이름을 사유에** 적고 캐시를 막는다(열거형 드리프트 가시화, #24·#43) | ✅ 자동 | `…::test_failed_sort_names_the_value_and_blocks_caching` |
| 완전본 수집은 부제에 **경고를 띄우지 않는다**(사다리 경위는 로그로, #25·#260) | ✅ 자동 | `…::test_sorts_recover_…`(`via` 에 ⚠️·'한도' 없음) |
| 쪽 요청 **4xx 거절은 천장**(훑기가 넘는다)이고 429·5xx 는 손실이다(#82) | ✅ 자동 | `…::test_page_rejected_with_4xx_is_a_ceiling_not_a_loss` · `…::test_ladder_data_loss_is_not_erased_by_a_clean_sweep` |
| 마지막 정렬이 **아직 새 항목을 주면** 완전본이 아니다(#280·#341) | ✅ 자동 | `…::test_still_growing_union_is_never_called_complete` |
| `partial=False` 인데 사유가 있는 갈래(하한 미만·버린 행)도 **⚠️ 로 표시**(#34·#43) | ✅ 자동 | `…::test_anomaly_without_partial_still_warns`(네 번째 값 `warn`) |
| 훑기도 형제의 **`wrong_resource` 가드·dict 언랩**을 쓴다(#38·#96) | ✅ 자동 | `…::test_sweep_refuses_a_different_resource` · `…::test_sort_response_wrapped_in_a_dict_is_accepted` |
| 훑기는 **전경 경로 예산**(8초)에서 멈추고, 탐색 검증은 훑지 않는다(#116·#61) | ✅ 자동 | `…::test_sweep_stops_at_its_time_budget`(시계 주입) · `…::test_discovery_validation_does_not_sweep`(진입점을 태운다) |
| 여러 정렬이 **같은 상태**로 거절되면 환경 변화로 말한다(#45·#82) | ✅ 자동 | `…::test_same_status_on_many_sorts_reads_as_environment` |
| 부제에서 뺀 사다리 경위는 **로그로 남긴다** · 죽은 가드 둘은 실제로 태운다(#43·#291) | ✅ 자동 | `…::test_complete_path_logs_the_ladder_story` · `…::test_dead_guards_actually_guard` |
| 저장분이 있으면 **전경에서 수집을 기다리지 않는다**(SWR = KR 한 세션, #116·#163) | ✅ 자동 | `…::test_a_stale_snapshot_is_served_without_making_the_user_wait` |
| 정렬 기여 상세는 부제가 아니라 **로그**에(사용자 2026-09-12 · #43·#222) | ✅ 자동 | `…::test_sort_contribution_goes_to_the_log_not_the_subtitle` |
| 팔레트 전 토큰이 페이지 표면 대비 **WCAG AA 4.5:1** 이상(#355·#96) | ✅ 자동 | `TestPaletteContrastAndDesignDrift20260912::test_every_palette_meets_wcag_aa` |
| 대비 가드가 **실제로 발화**한다 + 반대 증거(#47·#25) | ✅ 자동 | `…::test_contrast_guard_fires_on_a_low_contrast_palette` |
| 텍스트 토큰은 **이름 열거가 아니라 용법**에서 파생(#24) | ✅ 자동 | `…::test_text_tokens_come_from_usage_not_a_hand_list` |
| 칩 전경(짝 배경 보유)은 페이지 표면과 대조하지 않는다 — 오탐 금지(#50) | ✅ 자동 | `…::test_chip_foregrounds_are_not_paired_with_page_surfaces` |
| `body.dark{}` 처럼 `:root` 밖 팔레트도 스캔(#24) | ✅ 자동 | `…::test_dark_variants_on_non_root_selectors_are_scanned` |
| `--text` 가 `-text` 접미로 칩 전경 오인되지 않는다(#47) | ✅ 자동 | `…::test_body_text_token_is_not_mistaken_for_a_chip_foreground` |
| `;` 없는 마지막 선언도 파싱 — 블록째 무검사 금지(#155·#54) | ✅ 자동 | `…::test_last_declaration_without_a_semicolon_is_parsed` |
| 모든 팔레트 블록에 표면이 하나는 있다(#54) | ✅ 자동 | `…::test_every_palette_block_has_a_surface` |
| `DESIGN.md` 색상표 = `bot/dashboard.py` 실값(#55 문서↔코드 드리프트) | ✅ 자동 | `…::test_design_md_palette_matches_dashboard_css` |
| 드리프트 판정이 발화한다 — 본 테스트와 **같은 함수**로(#286) | ✅ 자동 | `…::test_drift_guard_fires_when_the_doc_lies` |
| 재무부 판정 줄이 **시리즈·갈래 근거**를 실어 셋이 구별된다(#356·#114·#292) | ✅ 자동 | `TestFlowTrendDiagnosis20260818::test_treasury_verdict_names_the_series_and_carries_its_reason` |
| `src=UST` 면 '보강이 걸리지 않았다'고 적지 않는다(#356·#55·#165) | ✅ 자동 | `…::test_treasury_verdict_does_not_claim_enrichment_never_ran` |
| 블로그 2026-09-13 3건 등록(표시명·전체 글) | ✅ 자동 | `TestBlogWatchMultiBlog::test_blogs_config_has_the_20260913_batch` |
| `/blog` 카테고리 꼬리표가 str 을 낱글자로 쪼개지 않는다(#357·#34) | ✅ 자동 | `…::test_category_label_does_not_split_a_string_into_letters` |
| 그 꼬리표를 렌더가 **단일 출처로 부르고 쓴다**(#20·#120) | ✅ 자동 | `…::test_blog_list_renders_the_label_through_the_single_source` |
| drift 배너가 **단일 출처** + 형제 페이지(`_shell`)에도 실린다(#359·#38) | ✅ 자동 | `TestBlogWatchMultiBlog::test_drift_banner_is_a_single_source_on_sibling_pages` |
| 테마 부제에 정렬 기여 상세(`fallCnt+56` 류)가 없다 — 렌더(#359) | ✅ 자동 | `…::test_theme_subtitle_has_no_per_sort_breakdown` |
| 기여 상세는 **로그로** 간다 — 버리지 않는다(#43) | ✅ 자동 | `…::test_sort_contributions_go_to_the_log_not_the_note` |
| 그 계약을 **값으로** 잰다 — 수집기를 통째로 태워(#19·#20) | ✅ 자동 | `…::test_sweep_note_carries_no_breakdown_measured_by_value` |
| 신선도 부제가 표와 **같이** 갱신된다(`#live-sub`, #360a·#43) | ✅ 자동 | `TestBlogWatchMultiBlog::test_freshness_subtitle_refreshes_with_the_data_it_describes` |
| drift 배너가 **세 shell 전부**에 있다(#360b·#38) | ✅ 자동 | `…::test_drift_banner_is_on_every_page_shell` |
| 배너가 **못 보는 축**이 코드에 적혀 있다(#360c·#274) | ✅ 자동 | `…::test_banner_blind_spot_is_written_down` |
| 블로그 RSS 도달 이력 — '한 번도 안 돎' ≠ '실패'(#360d·#54) | ✅ 자동 | `…::test_blog_rss_health_separates_never_ran_from_failure` |
| 그 달을 **못 받은 것**을 '원천 표에 없다' 로 찍지 않는다(#361b·#82) | ✅ 자동 | `TestFlowTrendDiagnosis20260818::test_month_fetch_failure_is_not_called_missing_from_the_source` |
| 대조 실패를 `✅ 전부 최선` 이 덮지 않는다(#361c·#41) | ✅ 자동 | `…::test_why_does_not_bury_a_failed_probe_under_a_green_verdict` |
| **감사도** 같은 자리에서 덮지 않는다(#361c·#38 형제) | ✅ 자동 | `…::test_audit_also_reports_a_failed_probe_under_a_green_line` |
| 실측으로 반증된 blogId 는 빠지고, 안 잰 후보는 안 넣는다(#361a·#12) | ✅ 자동 | `…::test_blog_registry_drops_the_measured_wrong_id` |
| 대조 실패 통지는 **그 주장이 참일 수 있는 자리**에만(#361 리뷰 a·#165) | ✅ 자동 | `…::test_probe_failure_notice_only_speaks_where_it_can_be_true` |
| '대조 실패' 는 열거가 아니라 **여집합**이고 두 표면이 같은 술어(#361 리뷰 b·#24·#38) | ✅ 자동 | `…::test_failed_comparison_is_a_complement_not_a_list` |
| 그 술어가 **감사에 배선**돼 `mismatch` 도 잡힌다(#361 리뷰 b·#20) | ✅ 자동 | `…::test_audit_calls_a_mismatch_a_failed_comparison_too` |
| 전역 `last_fail` 은 **이번에 조회한 달**일 때만 믿는다(#361 리뷰 c·#82) | ✅ 자동 | `…::test_month_failed_needs_the_month_to_have_been_queried` |
| 정체성 대조는 **실측 `channel`** 기준 · 없으면 판정 불가(#362·#54·#165) | ✅ 자동 | `…::test_check_measures_identity_against_the_recorded_channel` |
| 필명 블로그(`hempty`)는 등재 · 실측 반증된 `hempt` 는 미등재(#362·#222) | ✅ 자동 | `…::test_blog_registry_keeps_the_pen_name_blog` |
| 제목 축 필터가 사유까지 돌려준다(#363·#123 계열) | ✅ 자동 | `…::test_title_gate_filters_by_title_and_says_why` |
| 그 게이트가 **수집기에 배선**돼 제외분도 seen 처리(#363·#20) | ✅ 자동 | `…::test_collector_applies_the_title_gate_and_counts_it_apart` |
| 카테고리외·제목외 계수가 서로의 라벨을 빌리지 않는다(#363·#292·#45) | ✅ 자동 | `…::test_skip_counters_do_not_borrow_each_others_label` |
| `/blog` 꼬리표가 **두 축**을 다 부른다(#363·#20·#274 AST) | ✅ 자동 | `TestBlogWatchMultiBlog::test_blog_command_wired` |
| `--check` 제목 판정이 제목마다 찍히고 0건은 ❌ 가 아니다(#363·#260) | ✅ 자동 | `…::test_check_shows_the_title_verdict_per_item` |
| `--check` 가 **어느 코드가 돌았는지** 말한다 — 소스 지문(#364·#21·#119) | ✅ 자동 | `…::test_check_banner_says_which_code_ran` |
| 그 배너가 **두 갈래**(무인자 표·개별 진단) 모두에 실린다(#364·#359·#38·#20) | ✅ 자동 | `…::test_check_banner_says_which_code_ran` |
| 너쟁이 채널은 **실측값**으로 박고 요청 없는 필터는 없다(#364·#222) | ✅ 자동 | `TestBlogWatchMultiBlog::test_blogs_config_has_the_20260913_batch` |
| 지문을 못 구하면 **'지문불가'라고 말한다** — 침묵 금지(#364·#291·#54) | ✅ 자동 | `…::test_banner_says_it_cannot_read_the_fingerprint` |
| `--check` 경로가 다른 `bot.*` 를 안 읽는다 = 지문이 전부를 덮는다(#364·#274) | ✅ 자동 | `…::test_check_banner_covers_everything_check_reads` |
| 의존성 부재를 '도달 실패'가 아니라 **갈래로** 말한다(#364·#82·#132) | ✅ 자동 | `…::test_check_names_the_dependency_branch` |
| 아침 결산이 **어느 코드에서 나왔는지** 말한다 — 두 표면 모두(#365·#359·#38) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| 그 지문이 감사 모듈·**한 단계 의존** 변경에 반응한다(#365·#91b·#364d) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| 못 읽은 소스가 있으면 `?` 로 밝힌다 — 조용한 부분 지문 금지(#365·#54) | ✅ 자동 | `…::test_audit_fingerprint_marks_partial_coverage` |
| `sweep()` 이 싣는 지문이 **진짜 지문**이다 — 배선(#365·#20) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| 지문이 **주기에 안 흔들린다**(월요일 주간 감사 포함해도 동일, #365) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| 배너가 **돈 개수를 사실대로** 적는다(`7/10종`, #365·#55) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| 반응성 측정이 **레포 파일을 안 건드린다**(mtime 부작용 금지, #365·#328) | ✅ 자동 | `…::test_audit_digest_says_which_code_ran` |
| `--check` 가 **모듈 레벨**에서도 다른 `bot.*` 를 안 읽는다(#365·#286) | ✅ 자동 | `…::test_check_banner_covers_everything_check_reads` |
| ECOS 원천 최신월이 **화면 asof 형식**으로 온다 — 형식 어긋나면 전부 오판(#366·#34) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 절단이면 값 대신 **사유**를 준다(1쪽 최댓값 ≠ 원천 끝, #366·#54) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 감사가 `ecos:` 를 그 함수로 보내고 **호출부가 `src` 를 넘긴다**(#366·#20) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 표면 파생이 **이름 규약 밖**에서도 돈다(오늘 기여 0 — 픽스처로 경로를 태운다, #291·#286) | ✅ 자동 | `…::test_page_surface_is_derived_from_body_selector_not_only_names` |
| 칩 배경 위 글씨 `--X-on` × `--X` 가 AA 이상 — 전 모듈 전수(#34·#274) | ✅ 자동 | `…::test_accent_on_pairs_meet_wcag_aa` |
| 그 가드가 발화한다 + 짝 없는 `--X-on` 은 재지 않는다(#25·#47) | ✅ 자동 | `…::test_on_pair_guard_fires_and_needs_a_real_partner` |
| `--accent-on` 을 페이지 배경과 대조하지 않는다 — 오탐 금지(#50) | ✅ 자동 | `…::test_accent_on_is_not_measured_against_the_page_background` |
| `_SELECTOR_OK` 가 버린 팔레트 블록 0건 — 버려지면 어떤 가드도 못 본다(#54) | ✅ 자동 | `…::test_no_palette_block_is_silently_rejected` |
| 태그 표가 **전수**다 — 수집기가 대입하는 리터럴 ⊆ `_VAL_TAG_INFO`(#367·#24·#38) | ✅ 자동 | `…::test_every_tag_the_collector_assigns_is_in_the_one_table` |
| 원천 라벨은 **모르는 태그를 지어내지 않는다**(#367·#165) | ✅ 자동 | `…::test_source_label_is_pure_and_admits_what_it_does_not_know` |
| 네이버 미매핑 카드가 `change`/`change_pct` 를 싣는다 — 파생 **위치**까지(#367·#123) | ✅ 자동 | `…::test_naver_unmapped_card_now_carries_its_previous_value` |
| 값·차트 끝점이 **같은 계열**이다(#367·#33) | ✅ 자동 | `…::test_naver_unmapped_card_now_carries_its_previous_value` |
| 카드가 **어느 원천**이 채웠는지 말한다 + 발표지표엔 안 붙인다(#367·#34·#25) | ✅ 자동 | `…::test_the_card_says_which_source_filled_it` |
| 나이를 **값이 온 그 캐시 파일**에서 잰다(월간↔일봉 혼동 금지, #367·#35) | ✅ 자동 | `…::test_age_is_measured_on_the_file_that_actually_filled_the_value` |
| 일봉 결측 시 **월간 꼬리 폴백이 살아 있다**(#367·#148) | ✅ 자동 | `…::test_monthly_tail_still_rescues_a_card_with_no_daily_bars` |
| ℹ️ 가이드가 카드와 같은 말을 한다(설명 out-of-sync = 버그, #367·#55) | ✅ 자동 | `…::test_guide_explains_the_differing_collection_times` |
| ECOS 메타가 **화면 asof 모양**으로 대조된다(`_ecos_iso`, #366·B1·#35) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 진단이 화면과 **같은 표/아이템 후보**로 질의한다(빈 ITEM 금지, #366·H1) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 감사가 화면과 **같은 조회창**을 넘긴다(`_ALT_LOOKBACK`, #366·#35) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 절단 사유가 증거 줄에 **값으로** 실린다 + 배선(#366·H2·#176·#291) | ✅ 자동 | `…::test_ecos_source_end_splits_the_two_verdicts` |
| 파생을 옮겨도 **네이버 20장의 직전**은 그대로(#367·M1·#91b) | ✅ 자동 | `…::test_naver_unmapped_card_now_carries_its_previous_value` |
| 나이 '미기록' 카드에도 원천 라벨이 실린다(#367·L1·#291) | ✅ 자동 | `…::test_the_card_says_which_source_filled_it` |
| 장단기금리차도 재무부 값으로 당긴다 — 만기만 보강하면 10Y−2Y 가 카드와 안 맞는다(#368·#33) | ✅ 자동 | `…::test_treasury_overrides_fred_only_when_it_checks_out` |
| 파생 스프레드는 **재료가 둘 다** 있을 때만 · 역전은 보존(#368·#88·#29) | ✅ 자동 | `…::TestTreasurySpreadAndRetry20260914::test_spread_needs_both_legs_and_keeps_inversion` |
| 곡선이 스프레드를 싣고 겹치는 날 검산이 여전히 문다(#368·#20) | ✅ 자동 | `…::test_curve_carries_the_spread_and_the_overlap_guard_still_bites` |
| 일별 캐시 집합은 `macro_cadence` 표에서 파생(#368·#24·#38) | ✅ 자동 | `…::test_daily_cache_set_comes_from_the_cadence_table` |
| 재시도는 **답이 바뀔 갈래**에만 — 4xx 제외(#368·#82·#279) | ✅ 자동 | `…::test_retry_is_only_for_kinds_that_can_change_their_answer` |
| 렌더 1회 · 배치만 재시도, 4xx 는 즉시 중단(#368·#116·#128) | ✅ 자동 | `…::test_render_asks_once_and_batch_retries_then_stops_on_4xx` |
| 진단은 실패 캐시를 안 믿고 성공 캐시는 존중(#368·#35·#54) | ✅ 자동 | `…::test_diagnostics_do_not_trust_a_stale_failure_cache` |
| 배치 표면 둘이 `attempts` 를 **인자로** 넘긴다(#368·#20·#141) | ✅ 자동 | `…::test_batch_surfaces_actually_pass_attempts` |
| 네이버 프로브 판정은 3-상태 — 한쪽을 못 재면 ✅ 도 ❌ 도 아니다(#368·#54·#143) | ✅ 자동 | `…::test_naver_probe_verdict_never_says_ok_without_both_sides` |
| 프로브 배너 지문이 **제 소스에 반응**한다(#368·#364·#91b) | ✅ 자동 | `…::test_naver_probe_banner_reacts_to_its_own_source` |
| 합리성 가드는 **같은 날**끼리 — 시장 필드가 끊긴 구간에 통째 드롭 금지(#369·#45) | ✅ 자동 | `…::TestCreditSplitWhyAndDateAlignment20260914::test_a_partially_filled_latest_row_no_longer_drops_everything` |
| 빈 결과는 갈래를 이름으로(키·냉각·요청실패·0건·필드미발견·가드)(#369·#82) | ✅ 자동 | `…::test_every_empty_result_names_its_branch` |
| 빈 결과는 **짧게만** 믿는다 — 성공은 1시간 그대로(#369·#152·#303) | ✅ 자동 | `…::test_empty_results_are_believed_only_briefly` |
| 값만 필요한 자리용 얇은 래퍼 유지(#369·#129) | ✅ 자동 | `…::test_thin_wrapper_still_returns_only_the_value` |
| 사유가 릴레이되고 카드가 **사라지는 대신 말한다**(#369·#20·#43·#335) | ✅ 자동 | `…::test_reason_is_relayed_and_the_card_speaks_instead_of_vanishing` |
| 각주 클래스는 **그 페이지 번들**에 정의돼 있다(#369·#201·#273·#299) | ✅ 자동 | `…::test_the_note_uses_a_class_this_page_bundle_defines` |
| FCF ❌ 줄이 재료를 **같은 줄에** 싣는다(분기·연간 둘 다)(#369·#356·#38) | ✅ 자동 | `…::TestFcfFindingLineCarriesMaterials20260914::test_materials_ride_on_the_finding_line_not_the_next_one` |
| 커밋된 판 대비 **조용히 사라진** 공개 심볼을 센다(§Pre-commit 7e·#210) | ✅ 자동 | `…::TestPublicSurfaceCheck20260916::test_guard_fires_on_a_silently_deleted_public_symbol` |
| 커밋된 판 대비 **줄어든 `def test_`** 를 센다(§Pre-commit 7e) | ✅ 자동 | `…::TestPublicSurfaceCheck20260916::test_guard_fires_on_a_dropped_test` |
| 기준이 **둘**(base·HEAD)이다 — base 만 보면 신규 심볼 삭제가 조용하다 | ✅ 자동 | `…::test_both_baselines_are_scanned` |
| 테스트 **이름 변경**·private 변동은 소음이라 세지 않는다(#25·#260) | ✅ 자동 | `…::test_renaming_a_test_is_not_a_finding` · `…::test_private_churn_is_not_a_finding` |
| `public_surface_check` **진입점**이 두 기준을 다 찍는다(#20·#54) | ✅ 자동 | `…::test_the_entry_point_reports_both_baselines` |
| base 기준은 **merge-base** 다 — 공용 base 가 앞서가도 오탐 없음 | ✅ 자동 | `…::test_base_baseline_uses_the_merge_base` |
| 중복 정의 스캔이 **모든 스코프**(클래스 본문 포함)를 본다(#59·#68) | ✅ 자동 | `…::TestShadowedTopLevelDefs20260906::test_guard_also_fires_inside_a_class_body` |
| 중복 정의 스캔 범위에 **`tests/`** 가 들어 있다(#24·#91b) | ✅ 자동 | `…::test_the_scan_actually_covers_the_test_tree` |
| if/else 폴백의 같은 이름은 오탐이 아니다(#25·#260) | ✅ 자동 | `…::test_if_else_branches_defining_the_same_name_are_not_flagged` |
| §Help "제거 시 해당 줄도 제거" — HELP_TEXT 에만 있는 **은퇴 명령** 금지 | ✅ 자동 | `…::TestCpiBoardWiring20260724::test_help_text_has_no_retired_commands` |
| 두 파티 방향이 **다른 추출**을 쓴다(합치면 한쪽이 눈먼다)(#47) | ✅ 자동 | `…::test_both_help_parity_directions_use_different_extraction` |
| 한국 회사별 금액판 파서가 회사·품목·**전 개월**을 읽는다(#370·#83) | ✅ 자동 | `…::TestKoreaCompanyFlowBoards20260916::test_flow_parser_reads_company_item_and_every_month` |
| 방향 마커가 수출↔수입을 가른다 — 남의 DB 로 안 들어간다(#370·#83) | ✅ 자동 | `…::test_direction_marker_keeps_the_two_boards_apart` |
| 마커 세 낱말은 **한 줄** 안에 있어야 한다(줄 넘으면 남의 글이 샌다) | ✅ 자동 | `…::test_marker_words_must_be_on_one_line` |
| 한 캡션에 두 회사면 **헤더 구간만** 훑는다(#38 형제 가드 이식) | ✅ 자동 | `…::test_two_companies_in_one_caption_do_not_bleed` |
| YoY·MoM 은 선택 — 한 칸이 없다고 캡션을 드랍하지 않는다(#83·#43) | ✅ 자동 | `…::test_missing_yoy_or_mom_still_stores_the_amount` |
| 회사명 표기가 갈려도 카드가 둘이 되지 않는다(양방향·반대 증거)(#45·#146) | ✅ 자동 | `…::test_company_name_spelling_does_not_split_the_card` |
| `PARSE_VER` 리셋이 **실제로 칸을 비운다**(옛 회귀는 무가드였다, #291) | ✅ 자동 | `…::test_parse_ver_bump_clears_a_field_the_new_parse_leaves_empty` |
| 합친 수출판도 `parse_ver` 을 싣는다 — 옛 지표판 칸은 안 건드린다 | ✅ 자동 | `…::test_export_board_also_carries_the_parser_version` |
| 레지스트리에서 **한 캡션의 주인은 하나**(SOURCES 순서 = 폴백 순서) | ✅ 자동 | `…::test_exactly_one_registry_source_claims_each_caption` |
| ▶️ 줄에 대시가 없으면 품목판 — 품목을 회사 칸에 넣지 않는다(#34·#77) | ✅ 자동 | `…::test_item_only_caption_is_not_stored_as_a_company` |
| 수출 금액판이 **기존 종목별 페이지**에 실린다(사용자 2026-09-16 결정) | ✅ 자동 | `…::test_export_rows_land_on_the_existing_page` |
| 합성키(`nm:`)가 같은 회사를 두 카드로 쪼개지 않는다(양방향)(#45) | ✅ 자동 | `…::test_synthetic_key_never_duplicates_a_company_card` |
| 합성키 흡수는 **병합**이다 — `OR REPLACE` 는 옛 판 값을 지운다(#45·#291) | ✅ 자동 | `…::test_absorbing_a_synthetic_key_merges_instead_of_replacing` |
| 금액판엔 상관·단가가 없다 — 없는 것을 지어내지 않는다(#32·#43) | ✅ 자동 | `…::test_flow_rows_do_not_fabricate_correlation_fields` |
| 수입 페이지 **카드**가 수출이라고 말하지 않는다(#55·#34) | ✅ 자동 | `…::test_import_page_speaks_its_own_direction` |
| 빈 수입 페이지도 렌더된다 — nav 404 차단 | ✅ 자동 | `…::test_empty_import_page_still_renders` |
| `PARSE_VER` 를 올리면 구운 행이 **다시 파생**된다(#18·#21b) | ✅ 자동 | `…::test_parse_ver_bump_rederives_baked_rows` |
| nav 순서가 새 소스를 **형제 옆**에 놓는다(레지스트리 파생) | ✅ 자동 | `…::test_registry_places_the_new_source_next_to_its_sibling` |
| 모든 소스가 **캡션 문법**을 밝힌다 — 안 밝히면 형제 계약 밖(#370·#24·#54) | ✅ 자동 | `…::test_every_source_declares_its_caption_grammar` |
| 상관 4지표 계약의 **대상 집합이 조용히 줄지 않는다**(하한 리터럴, #66) | ✅ 자동 | `…::test_the_corr_contract_scope_cannot_silently_shrink` |
| `test_*.py` 를 담은 **모든 트리**가 `make test` 안에 있다(#370·#24·#54) — 트리는 **커밋될 파일**(git 추적 + add 전 새 파일, 무시 목록 밖)에서 센다: 디스크 전체를 훑던 옛 판은 무시된 서브에이전트 worktree(`.claude/worktrees/…`, 레포 사본)를 게이트 밖 트리로 세 리뷰가 도는 동안 거짓 빨간불이었다(#412) | ✅ 자동 | `…::test_every_test_tree_is_inside_the_commit_gate` · `…::test_the_gate_scope_is_what_git_would_commit`(임시 저장소 — 무시·가상환경은 빼고 추적·add 전 새 트리는 센다 · **레포 최상위의 `test_*.py` 는 트리가 아니라 따로 세어 게이트 가드가 막는다** — 옛 판은 조용히 면제해 `test_eson_integration.py` 가 게이트 밖에서 4개 전부 빨간불이었다(2026-10-04 · `tests/` 로 옮기며 제품 결함 둘 — 직렬화 머리줄 이중 중괄호 · 따옴표 셀 디코드 — 을 고침, 회귀 `tests/test_eson_integration.py`) · 이름은 파일명으로 가르고 깊이는 따로 본다(전체 경로 `startswith` 면 깊이 조건을 지우는 변형이 살아남았다) · 하위 트리는 상위가 덮는다 — 단 **'/' 경계로만**(형제 접두 `tests_e2e` 는 `tests` 에 안 접힌다) · `.py` 가 아닌 `test_*` 는 트리가 아니다 · 임시 저장소의 git 은 바깥 `GIT_*` 환경을 물려받지 않는다(훅·`rebase --exec` 가 넘긴 인덱스를 고치지 않는다 — 흉내 낸 바깥 인덱스가 안 생기는지 잰다) · 뮤테이션 9종 전부 잡힘) |

### 거래량 상위 보드 + KRX/NXT 세션 창 (2026-09-16, 실수 #371)
`tests/test_regression.py::TestKrVolumeAndSessions20260916`

| 계약 | 상태 | 테스트 |
|---|---|---|
| 공지 153 창이 **단일 출처** — KRX 애프터 16:00, NXT 15:40(20분 차) | ✅ 자동 | `…::test_notice153_windows_are_the_single_source` |
| KRX 엔 프리마켓이 없다 — 없는 것을 있는 척하지 않는다(#43) | ✅ 자동 | 〃 |
| NXT 보드 창이 옛 리터럴과 **동작 동일** + 소스에 리터럴 잔존 금지(AST, #38) | ✅ 자동 | `…::test_nxt_board_windows_come_from_the_single_source` |
| 거래량 정렬 키는 **거래대금이 아니다**(#34·#221) | ✅ 자동 | `…::test_volume_sort_key_is_learned_not_invented` |
| 정렬 키를 **원천에게 배우고** 디스크에 적어 재요청을 안 쏜다(#350·#353) | ✅ 자동 | `…::test_learn_sort_type_asks_the_origin_and_caches` |
| 허용값에 거래량이 없으면 빈 화면이 아니라 **사유**(#43·#82) | ✅ 자동 | `…::test_origin_without_a_volume_sort_says_so_instead_of_emptying` |
| 배운 키가 400 이면 **다시 배운다**(#24 — 원천 enum 드리프트) | ✅ 자동 | `…::test_rejected_learned_key_is_relearned` |
| 고가·저가가 안 오면 **말한다**, 오면 조용하다(#43·#25·#260) | ✅ 자동 | `…::test_missing_high_low_is_stated_not_silently_blank` |
| 네이버 칼럼 8종 + 사유가 **보이는 줄**(#228) | ✅ 자동 | `…::test_page_draws_naver_columns_and_shows_the_reason` |
| nav 순서 = 거래량 상위 → 시간외 보드(단일 출처·폴백 동일) | ✅ 자동 | `…::test_nav_order_puts_volume_before_the_nxt_movers_board` |
| 라우트·no-cache·라이브 폴링 배선(#20) | ✅ 자동 | `…::test_route_and_live_polling_are_wired` |
| 서버 TTL < 화면 폴링 주기(#36 — 아니면 '2분 갱신' 이 거짓) | ✅ 자동 | `…::test_volume_cache_ttl_is_shorter_than_the_poll_interval` |
| 네이버증권은 **nav 전용**이고 그 축이 조용히 커지지 않는다 | ✅ 자동 | `…::test_naver_stock_is_nav_only` |
| KR 자식 링크 수 = nav 레지스트리 탭 수(옛 `== 5` 스냅샷 대체, #222) | ✅ 자동 | `TestNaverWidgetSilence20260911::test_reason_branch_keeps_the_child_page_links` |

⚠️ 못 보는 축(#274): **시간외 블록의 체결 귀속**은 여전히 미측정이다 —
네이버 `overMarketPriceInfo` 가 어느 거래소 체결인지 모른다. 단 "시간외 블록이
하나뿐이고 응답에 거래소를 **이름으로** 가르는 필드가 없다"는 2026-09-17 프로브
실측으로 확정됐다 → 아래 §venue 축 실측 절. 화면은 그 절반만 사실로 적는다.
그래서 2026-09-17 에 거래소별 두 보드를 **한 장으로 합쳤다**(실수 #378) —
KRX 창이 NXT 창의 진부분집합이라 KRX 보드는 한 행도 더 내놓을 수 없었다.

### KR 시간외 보드 — 거래소 중립 한 장 (2026-09-17, 실수 #378)
`tests/test_regression.py::TestKrOverBoardMerged20260917`

2026-09-16 에 공지 153(KRX 애프터마켓 신설)을 보고 `/krafter`(KRX)·`/krprepost`
(NXT) 두 장을 뒀는데, 창 표를 보면 KRX 창(16:00–20:00)이 NXT 창(08:00–09:00 ·
15:40–20:00)의 **진부분집합**이고 네이버 시간외 블록은 하나뿐이다(#373b) — 두
보드는 정의상 같은 목록을 냈고, 화면에선 그게 "두 시장의 시간외가 같다"는 시장
주장으로 읽혔다(#375). 사용자 2026-09-17 "합치기로 하자 … 미국처럼 장후로".

| 계약 | 상태 | 테스트 |
|---|---|---|
| 합집합 창이 **어느 거래소 창이든** 덮는다(5분 격자 전수·이름 열거 금지, #24·#171) | ✅ 자동 | `…::test_union_window_covers_every_venue_window` |
| 오늘은 합집합 = NXT 창 → 이 변경은 **동작을 안 바꾼다**(값으로 못박음) | ✅ 자동 | `…::test_union_window_is_todays_nxt_window_and_says_so` |
| 부분집합이 **아닌** 세계에서 합집합이 실제로 넓어진다(#91c 발화 경로) | ✅ 자동 | `…::test_union_window_widens_when_a_venue_widens` |
| 합집합 세션이 pre/post 를 말한다(`pre_close` 포함) | ✅ 자동 | `…::test_union_session_names_pre_and_post` |
| 수집기를 태워 **캐시 1 + 상태 1** 에 쓰고 옛 거래소 파일은 안 만든다(#20·#53) | ✅ 자동 | `…::test_scan_writes_one_cache_and_one_status` |
| 스캔은 한 번에 하나(stampede, #113) | ✅ 자동 | `…::test_only_one_scan_runs_at_a_time` |
| `start()` 가 던져도 플래그가 안 선다 — 영구 정지 금지(#280) | ✅ 자동 | `…::test_kick_releases_the_flag_when_the_thread_cannot_start` |
| 화면이 **재지 않은 귀속**을 보이는 줄로 밝힌다(#43·#165·#228) | ✅ 자동 | `…::test_page_states_what_it_is_actually_measuring` |
| 제목·부제·패널 제목이 **거래소를 주장하지 않는다**(#375·#55 표면별) | ✅ 자동 | `…::test_page_never_claims_a_venue` |
| 부제 창이 `kr_session` 합집합 단일 출처에서 온다(#55·#38) | ✅ 자동 | `…::test_page_says_both_windows_in_its_subtitle` |
| 집계 실패 배너도 거래소를 말하지 않는다(#91b 배너 블록만 잘라서) | ✅ 자동 | `…::test_banner_does_not_name_a_venue` |
| 실패 배너가 **없는 스냅샷**을 '아래에 있다' 고 말하지 않는다(#55·#43 · 반대 증거 포함) | ✅ 자동 | `…::test_banner_does_not_promise_a_snapshot_that_is_not_there` |
| 패널 제목 세션 라벨이 원천 세션을 따른다(pre→장전 · post→장후 · 미상→둘 다) | ✅ 자동 | `…::test_panel_titles_follow_the_session` |
| `union_session` 의 "충돌 시 pre 가 이긴다" 규약(합성 거래소로 실제 발화, #291) | ✅ 자동 | `…::test_pre_wins_when_two_venues_disagree` |
| `union_session` 이 거래소를 **열거하지 않는다**(합성 거래소 전용 창으로 발화, #24·#291) | ✅ 자동 | `…::test_union_session_is_derived_not_enumerated` |
| 한 구간이 두 국면에 걸치면 '시간외' 라고만 적는다(독스트링 규약을 가드로, #286) | ✅ 자동 | `…::test_a_span_covering_both_phases_is_named_시간외` |
| `_run` 의 `global` — 스캔이 끝나면 플래그가 내려간다(정상·예외 두 분기, #280) | ✅ 자동 | `…::test_the_flag_is_released_after_the_scan_finishes` · `…::test_the_flag_is_released_when_the_scan_raises` |
| 배너가 거래소를 말하지 않는다 — **스냅샷 유무 × 실패/진행 4분기 전부**(#343) | ✅ 자동 | `…::test_banner_does_not_name_a_venue` |
| 워머 게이트도 수집기와 **같은 술어**(`union_extended_window`)에서 온다(#38·#24) | ✅ 자동 | `…::test_route_and_polling_are_wired` |
| 폴링 기본값을 리터럴로 안 박고 `live_refresh` 에서 파생해 서버 TTL 과 비교(#66·#36) | ✅ 자동 | 〃 |
| KRX 보드가 **모든 표면에서** 사라졌다 — 렌더러·헬퍼·nav·라우트·폴링·워머(#286 양방향) | ✅ 자동 | `…::test_the_krx_board_is_gone_everywhere` |
| 탭 라벨이 **미국 보드와 같다**(사용자 "미국처럼") + 거래량 상위 뒤 순서 유지 | ✅ 자동 | `…::test_nav_has_one_after_hours_tab_named_like_the_us_board` |
| 라우트·no-cache·폴링·워머 배선 + `_HELP_TEXT` 에 사라진 탭이 없다(#20·§Help) | ✅ 자동 | `…::test_route_and_polling_are_wired` |

⚠️ 못 보는 축(#274): **네이버 시간외 블록의 체결 귀속**(KRX인가 NXT인가)은
여전히 미측정이다. 2026-09-17 프로브가 답한 것은 **절반**(같은 블록을 본다)이고
그건 화면 문구에 반영됐다 → 아래 §venue 축 실측 절. 화면은 남은 절반을
**보이는 줄**로 밝힌다(#43·#165) — 라벨을 지어내지 않는다. 그리고 "KRX 창이
NXT 창의 부분집합" 은 **원천이 밝힌 창**(공지 153)에서 나온 연역이지 우리가
체결을 잰 것이 아니다 — 원천이 창을 바꾸면 이 근거도 같이 바뀐다(#165).
⚠️ 거래소별 두 보드 시절의 계약(캐시 분리·공유 스캔·KRX 전용 문구)은 지운
것이 아니라 **다시 쓴 것**이다(#222) — 어느 것이 왜 바뀌었는지는 위 테스트
독스트링에 남아 있다.

### KR 보드 독립 리뷰 반영분 (2026-09-16, 실수 #371)
`tests/test_regression.py::TestKrBoardsReviewFixes20260916`

| 계약 | 상태 | 테스트 |
|---|---|---|
| B1 스캔 경로가 **하나**이고 보드를 읽어도 또 스캔하지 않는다(#61·#113·#222) | ✅ 자동 | `…::test_one_scan_path_means_no_double_polling` |
| H2 필터 **전에** 넉넉히 받아 요청한 수를 채운다 + 제외 수를 말한다(#148·#45) | ✅ 자동 | `…::test_volume_board_overfetches_so_the_filter_does_not_shrink_it` |
| H3 원천이 sortType 을 검증 안 하면 **미끼 응답 행을 쓰고** partial 로 밝힌다 | ✅ 자동 | `…::test_probe_rows_are_used_instead_of_a_blank_board` |
| H4/M6 배너·부제의 창이 **단일 출처**에서 온다(리터럴 금지, #38·#55·#222) | ✅ 자동 | `…::test_banner_and_subtitle_come_from_the_single_source` |
| H5 창 문구가 프리마켓 08:00–09:00 을 **안 잘라먹는다**(#43) | ✅ 자동 | `…::test_window_label_matches_the_scanner_window` |
| M7 네이버 일시정지는 실패가 아니라 **판정 보류**(#279·#345) | ✅ 자동 | `…::test_health_row_is_registered_and_pause_is_not_a_failure` |
| M8 원천이 막히면 **직전 저장분**을 💾 로 밝혀 내보낸다(#306·#335) | ✅ 자동 | `…::test_fetch_failure_falls_back_to_the_snapshot_and_says_so` |
| M9 부분·실패 결과는 **캐시하지 않는다** + 사유를 모아 잇는다(#280·#207) | ✅ 자동 | `…::test_partial_scan_is_not_cached_and_names_its_own_reason` |
| L14 칼럼 순서가 네이버와 같다(거래량·거래대금 → 고가·저가) | ✅ 자동 | `TestKrVolumeAndSessions20260916::test_page_draws_naver_columns_and_shows_the_reason` |
| L15 거래대금·체결강도 류를 거래량 정렬로 고르지 않는다(#34) | ✅ 자동 | `…::test_volume_sort_rejects_lookalike_keys` |
| L16 재학습은 **옛 키를 먼저 지운다**(죽은 키가 30일 살아남지 않게) | ✅ 자동 | `…::test_relearn_clears_the_dead_key` |
| L17 시간외 보드 폴링(30초)이 서버 재집계 TTL(120초)보다 짧다(#36) | ✅ 자동 | `TestKrOverBoardMerged20260917::test_route_and_polling_are_wired` |
| L18 킥 스텁은 stdlib 가 아니라 모듈 로컬 `_spawn` 에(#30) + 스레드 시작 실패가 보드를 영구 잠그지 않는다 | ✅ 자동 | `…::test_failed_thread_start_does_not_wedge_the_venue` |

### KR 보드 프로브 실측 반영 (2026-09-16, 실수 #372)
`tests/test_regression.py::TestKrBoardProbeMeasured20260916`

| 계약 | 상태 | 테스트 |
|---|---|---|
| 오류 봉투 **세 번째 형태**(파이프 따옴표 목록)를 읽고 옛 괄호 목록도 유지(#73·#350·#352·#222) | ✅ 자동 | `…::test_third_error_envelope_is_read` |
| 실측 허용값에 `volume` 이름이 **없다** — 이름 기반 판정은 발화 경로가 없다(#291) | ✅ 자동 | `…::test_no_allowed_value_contains_volume` |
| 시험 예산(#116) 안에 랭킹 키(`…Top`) 셋이 들어온다 | ✅ 자동 | `…::test_ranking_candidates_fit_the_trial_budget` |
| 정렬 키는 **실호출 실측**으로 고른다 — 이름만으론 채택 금지(#46·#25·#151) | ✅ 자동 | `TestKrVolumeAndSessions20260916::test_name_alone_never_decides_the_sort_key` |
| 프로브가 dict·list 값을 **접지 않는다**(#156·#338·#350 자르는 자리가 결정을 가림) | ✅ 자동 | `…::test_probe_does_not_fold_dict_values` |
| 섹션을 건너뛰면 **건너뛴 사실을 적고** 마지막 줄은 돈 것만 말한다(#54·#286) | ✅ 자동 | `…::test_probe_says_when_it_skipped_a_section` |
| 학습 실패는 **10분만** 믿고(#303·#152) 남은 시간을 말한다(#202) | ✅ 자동 | `…::test_repeated_failures_are_cooled_down_not_retried_every_render` · `…::test_cooldown_note_says_remaining_not_the_cap` |
| 확정하면 냉각을 푼다 — 영구 정지 금지(#178) | ✅ 자동 | `…::test_successful_relearn_clears_the_cooldown` |
| 일시정지(rank 0)는 실패가 아니라 **판정 보류** — 도장을 안 찍는다(#79·#143·#345) | ✅ 자동 | `…::test_a_transient_failure_is_named_and_not_mistaken_for_no_volume_sort` |
| **M2** 5행으로는 시총순과 거래량순이 안 갈린다 — `min_rows` 발화(#91·#291) | ✅ 자동 | `…::test_five_rows_cannot_decide_volume_order` |
| **M2** 짝: `_TRIAL_ROWS ≥ 판정 하한` + `size=` 배선(#20·#171) | ✅ 자동 | `…::test_trial_asks_for_enough_rows_to_decide` |
| **M4** 동시 학습은 하나만 — 탭 N 개가 7N 콜을 쏘지 않는다(#113) | ✅ 자동 | `…::test_concurrent_learns_run_the_body_once` |
| 파이프 경로의 미끼 배제·1항목 거부에 **발화 경로**를 준다(#291·#38) | ✅ 자동 | `…::test_piped_list_that_echoes_our_junk_is_not_the_allowed_list` · `…::test_piped_pair_with_a_blank_side_is_not_a_list` |

⚠️ 못 보는 축(#274): **KRX/NXT 체결 귀속은 여전히 미측정**이다. 단 2026-09-16
실측이 못 본 축 유무(`stockExchangeType`·`integratedPriceInfo` 가 접혀 찍혔다)는
프로브를 고친 뒤 2026-09-17 실행이 답했다 → 아래 §venue 축 실측 절. 화면 문구는
그 절반을 반영해 갱신됐다(같은 블록 = 사실 · 체결 귀속 = 미측정).

### venue 축 실측 · 미파싱 캡션 가시화 (2026-09-17, 실수 #373)
`tests/test_regression.py::TestVenueAxisAndUnparsed20260917`

| 계약 | 상태 | 테스트 |
|---|---|---|
| `통합 = 본체 + 시간외` 항등식(실측 원 단위) — 어긋나면 ❌, 블록 없으면 판정 불가(#54) | ✅ 자동 | `…::test_integrated_is_regular_plus_after_hours` · `…::test_composition_check_fires_when_the_identity_breaks` |
| 이 응답엔 거래소를 **이름으로** 가르는 필드가 없다 + 있으면 잡힌다(#25 반대 증거) | ✅ 자동 | `…::test_response_has_no_venue_named_field` |
| 화면은 **확정된 절반**(같은 블록)만 적고 거래소는 주장하지 않는다(#165·#222) | ✅ 자동 | `…::test_screen_states_the_measured_half_and_claims_no_venue` |
| 그 줄이 **렌더까지** 실린다 — 헬퍼만 재면 배선을 못 잡는다(#20) | ✅ 자동 | `…::test_the_note_reaches_the_rendered_page` |
| 어느 소스도 안 받은 캡션을 **머리까지** 찍는다(#82·#332) · 0건도 말한다(#274) | ✅ 자동 | `…::test_unparsed_captions_are_named_not_just_counted` · `…::test_zero_unparsed_still_says_zero` |
| **B1** 테스트가 운영 `~/.trade/ignored.txt` 를 읽지·만들지 않는다(#30·#294) | ✅ 자동 | `…::_isolate_ignore_list`(두 CLI 테스트가 호출) |
| **H1** ④ 의 두 줄이 **찍히는지**까지 — 순수 테스트만으론 print 삭제가 통과(#20·#313) | ✅ 자동 | `…::test_section_venue_prints_the_axis_and_the_composition` |
| **M4** 창 밖(시간외 블록 없음)은 '없음' 이 아니라 **판정 불가**(#41·#54) | ✅ 자동 | `…::test_outside_the_window_the_axis_is_unjudged_not_absent` |
| **L6** 구성 검산 ❌ 가 마지막 줄·rc 에 실린다(#123 계열) | ✅ 자동 | `…::test_composition_mismatch_reaches_the_summary_and_rc` |
| **M1** `_n` 콤마 경로에 발화 경로 — 출력의 콤마는 포매터가 만든다(#75·#291) | ✅ 자동 | `…::test_comma_only_payload_is_parsed` |
| **L1·M2** 반대 증거는 KRX·NXT **둘 다** + 리스트 중첩(#25) | ✅ 자동 | `…::test_response_has_no_venue_named_field` |
| **L2·M3** 머리 160자 자르기 + 형제와 **같은 시각 포맷**(`… UTC · msg N ·`) | ✅ 자동 | `…::test_long_caption_head_is_cut` |
| **L3** 플래그 off 면 조용하고 적재 계수는 그대로(#291) | ✅ 자동 | `…::test_flag_off_keeps_quiet_and_does_not_change_ingest` |
| **H5** 미측정 절반을 **두 줄 모두** + 거래소 주장 금지는 denylist 가 아니다(#19·#75) | ✅ 자동 | `…::test_screen_states_the_measured_half_and_claims_no_venue` |

⚠️ 못 보는 축(#274): **시간외 블록의 체결 귀속은 여전히 미측정**이다. 산수
(`본체 + 시간외 = 통합`)는 '본체' 가 KRX 정규장인지 KRX 전체인지 못 가르고 두
가설이 같은 수치를 낸다(#255). 다른 엔드포인트도 안 쟀다 — `venue_axis_paths`
는 **이름**으로만 보므로 값으로만 가르는 필드(`marketSessionType: "NXT_AFTER"`
류)가 있으면 놓친다(리스트 중첩은 `_walk` 가 재귀하므로 본다).
그리고 `--show-unparsed` 는 **`unparseable` 분기만** 본다 — 형제 파서가 먼저
가져간 캡션과 `ingest` 가 조용히 `stored=False` 로 끝난 건은 이 플래그에도
`unstored_check` 에도 안 잡힌다(다음 라운드가 낭비되지 않게 help 에도 적었다).

## 거래량 보드 칸·업종 + FRED 선택기 + 백필 소스별 계수 (2026-09-17, #374)

| 계약 | 상태 | 테스트 |
|---|---|---|
| 원천이 고가·저가를 안 주면 **칸 자체가 사라진다**(각주 아님, #25·#260) | ✅ 자동 | `tests/test_regression.py::TestKrVolumeIndustryAndHl20260917::test_high_low_columns_vanish_when_the_source_does_not_give_them` |
| '원천이 안 준다' 와 '내 파서가 이름을 모른다' 를 가른다(#372) · 52주 류는 ❌ 아님(#34·#260) | ✅ 자동 | `…::test_hl_verdict_splits_source_gap_from_parser_gap` · `…::test_hl_key_candidates_marks_the_names_we_do_not_read` |
| 업종은 형제 보드와 **같은 맵**(#38) + 분포 줄 + 빈 사유는 보이는 줄(#43) | ✅ 자동 | `…::test_industry_column_and_distribution_are_wired` · `…::test_empty_industry_says_why_on_a_visible_line` |
| 부제가 업종 **출처**를 말한다(규칙 10b) | ✅ 자동 | `…::test_subtitle_names_the_industry_source` |
| `--why` 가 배너·②③④ 를 **찍는다**(#20·#364) · 행 0 이면 rc=1(#54) | ✅ 자동 | `…::test_why_prints_the_verdicts_and_the_fingerprint` · `…::test_why_returns_one_when_there_are_no_rows` |
| ③ 은 키 이름이 아니라 **갈래 문구**를 찍는다(#75·#313) | ✅ 자동 | `…::test_why_prints_the_verdict_itself_not_just_the_key_names` |
| ④ 업종 섹션이 실제로 찍힌다(붙은 수 · 0이면 사유) — 리뷰 H3 실측 무가드였다 | ✅ 자동 | `…::test_why_reports_the_industry_section` |
| 지문이 **소스에 반응**하고, 못 구하면 '지문불가' 라고 말한다(#291·#365) | ✅ 자동 | `…::test_banner_fingerprint_reacts_and_says_when_it_cannot` |
| 의존성 없는 인터프리터는 **갈래로** 말하고 원시 트레이스백으로 죽지 않는다(#82·#132) | ✅ 자동 | `test_why_names_the_dependency_branch_instead_of_dying` — 수집을 `ImportError` 로 태워 rc=1 과 처방 문구를 값으로 본다 |
| 냉각 되돌리기가 **본문 예외를 삼키지 않는다**(#291·#315) | ✅ 자동 | `test_cooldown_restore_does_not_swallow_the_body_exception` — `finally` 안의 `return` 이 위 갈래를 도달 불가로 만들었던 그 자리(배포전 셀프리뷰 실측) |
| 진단이 **새 학습 냉각을 심지 않는다** — 내용·mtime 둘 다(#264·#283) + `why()` 가 두르는지(#20) | ✅ 자동 | `…::test_why_does_not_plant_a_new_learn_cooldown` |
| 각주에 마크다운 볼드 금지 — 화면은 escape 한다(#298) | ✅ 자동 | `…::test_notes_carry_no_markdown_bold` |
| YoY 카드 4종은 **화면과 같은 창**(730일)으로 재어진다(#35·#176) | ✅ 자동 | `…::TestFredIndicatorSelector20260917::test_yoy_cards_take_the_yoy_path` · `…::test_audit_asks_the_same_selector` |
| `_fetch_all_fred` 배선은 결과로 본다(#20·#141) | ✅ 자동 | `…::test_fetch_all_fred_uses_the_shared_selector` |
| '관측 없음' 갈래 셋을 `observation_end` **와 요청 창의 시작일 대조**로 가른다(#82·#86·#260) | ✅ 자동 | `…::test_empty_observation_splits_source_gap_from_ours` · `…::test_audit_wires_empty_diag_into_the_buckets` |
| 행마다 **그 표면의 화면이 쓰는 선택기**(매크로=spot · 글로벌=YoY 디스패치)(#35·#45) | ✅ 자동 | `…::test_audit_asks_each_surface_with_its_own_selector`(값으로 — `audit_rows`) |
| 백필이 **소스별 계수 + 0건 소스 이름**을 찍는다(#82·#54·#290) · 0건 줄은 **두 갈래를 대칭으로**(#165) | ✅ 자동 | `trade/tests/test_badonion_sources.py::TestRelevanceBreakdown20260917`(4건) |
| `matching_keys` 는 **받는 소스 전부**를 돌려준다 — 합성 소스 둘로 발화(#45·#91c) | ✅ 자동 | `…::test_matching_keys_returns_every_source_that_takes_it` |

⚠️ 못 보는 축(#274): (a) `hl_key_candidates` 는 **이름에 high/low 가 든 키**만 본다 —
원천이 `dayRange` 처럼 다른 이름으로 주면 '원천이 안 준다' 로 찍힌다(그 판정을
`--why` 가 사람에게 보여주는 이유다). (b) 업종 백필의 **실제 커버리지**(몇 종목에
붙나)는 샌드박스에서 못 잰다 — 네이버가 막힌다. `--why ④` 가 VM 에서 답한다.
(c) `empty_diag` 의 `src_lag` 갈래가 **계열 중단인지 그냥 공표 지연인지**는 안
가른다 — 둘 다 "우리가 고칠 게 없다" 까지만 참이고, 카탈로그를 바꾸는 것은
그 사실을 재고 나서 할 일이다(#165). (d) 백필 계수는 `--show-irrelevant` 의
드랍 목록과 **다른 모집단**이다(관련 유닛만 센다). (e) 업종은 **전 행이 빌
때만** 사유를 적는다 — 부분 커버리지는 빈칸이 조용하고, `kr_industry_map()` 은
TTL 이 지나도 옛 맵을 서빙한다(형제 보드와 공유하는 선재 결함, #43·#163).
(f) `fetch_series_meta` 는 캐시가 없고 타임아웃 10초라, FRED 전면 장애면
감사에 최대 `관측 없음 행 수 × 10초` 가 붙는다(#116 — 오늘 그 행은 0건).

## 다음 우선순위 (갭 메우기 후보)
1. `_hard_guard_warn` — 감자/분할 키워드 존재 시 실제로 경고 텍스트가 삽입되는지 직접 단위테스트.
2. `_has_pm_override_trigger`/`_check_pm_override_required` — RSI 경계값(74.9/75.0/25.0/25.1), catalyst
   D-day 경계, data-availability 케이스별 순수 유닛테스트.
3. RULE 1-15 는 근본적으로 LLM 출력 검증이라 pytest 화가 부적합 — 대신 "프롬프트 텍스트가 여전히
   소스에 있는지"(orphan 참조 방지, §Pre-commit 4) 만이라도 grep 회귀로 고정하는 게 현실적 다음 단계.
4. `_extract_stance` Pass 0-3 폴백(정규식/키워드) — sentinel 도입(2026-07-26) 이후에도 구버전
   아카이브·sentinel 미준수 케이스의 안전망이라 여전히 살아있는 코드. 코드 주석에 인용된 실제
   회귀 티커(009450.KS/9988.HK/2382.TW/ALAB/300750.SZ)별로 최소 1개씩 순수 유닛테스트 고정 권장.

## NXT/KRX 겹침 문구 + 전용 창 하한 (2026-09-17, #375)

사용자 "이 NXT 랑 KRX 애프터랑 안겹치는것도 많을텐데. NXT 에 등록안된 기업들도
많기 때문에" — 화면이 **우리 구현의 결과**("겹치는 창엔 같은 값")를 시장 사실처럼
적고 있었고, 미측정 축이 하나 더 있었다(NXT 거래 종목 목록 미수신).

⚠️ 2026-09-17 에 **보드를 합치면서 이 계약이 한 번 더 바뀌었다**(#378·#222) —
"두 보드가 같은 목록을 낸다" 는 문장 자체가 사라졌으므로 남는 보장은 **거래소를
주장하지 않는다**는 것이다. 창은 `kr_session` 합집합 단일 출처에서 온다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 겹침은 **우리 한계**로 적고 "엔 같은 값"(시장 단정)은 금지 | ✅ 자동 | `test_overlap_is_stated_as_our_limit_not_a_market_fact` |
| 거래소 무필터 · 귀속 미측정 · 창은 단일 출처 | ✅ 자동 | 같은 테스트 |
| 체결 귀속은 여전히 미측정이라고 말한다 | ✅ 자동 | `test_screen_states_the_measured_half_and_claims_no_venue`(#373 계약 유지) |
| 각주가 렌더 페이지에 실린다(배선, #20) | ✅ 자동 | `test_the_note_reaches_the_rendered_page` |
| 전용 창 판정 3갈래(exclusive/overlap/closed) | ✅ 자동 | `test_exclusive_venue_splits_the_three_branches` |
| 그 판정이 거래소를 **열거하지 않는다**(#24) | ✅ 자동 | `test_exclusive_venue_is_derived_not_enumerated` — 합성 거래소로 발화(#91c) |
| 프로브 ⑤ 판정 4갈래가 서로 다른 문장 | ✅ 자동 | `test_probe_nxt_lower_bound_names_every_branch` |
| ⑤ 가 `main` 에서 **불린다** + 판정을 찍는다 | ✅ 자동 | `test_probe_main_runs_the_nxt_universe_section`(AST) |

**이 검사들이 못 보는 축**(#274):
- (a) **NXT 거래 종목 목록 자체는 아무도 안 잰다** — 원천을 아직 안 쟀으므로
  보드를 거래소로 거르지 못한다. 화면이 그 사실을 말하는 것까지가 이 라운드다.
- (b) 전용 창 하한은 **원천이 밝힌 창**(네이버 공지 153) 위에 선 연역이다 —
  원천이 창을 또 바꾸면 `kr_session` 표와 함께 이 판정도 틀린다(#165).
- (c) ⑤ 의 실제 호출 경로(네트워크)는 값으로 못 태운다 — AST 로 호출만 센다.
  인자를 넘기되 엉뚱한 값을 넘기는 변형은 이 검사 밖이다(#366 과 같은 축).
- (d) 표본이 3종목이라 "전용 창인데 체결 0" 은 NXT 미거래의 증거가 아니다
  (그래서 ❌ 가 아니라 ❓ 로 찍는다, #54). ⚠️ 그리고 이 프로브 한 방은 **그 창에
  사람이 맞춰 쳐야** 답한다 — 그래서 같은 날 자동 누적을 심었다(아래 절, #379).

## 전용 창 하한 **자동** 누적 (2026-09-17, #379)

사용자 "이것도 해줘". 위 절의 측정은 **그 창이 열려 있을 때만** 할 수 있는데
프로브는 사람이 15:40 에 맞춰 쳐야 답한다 — 잘못된 fix 다(§Automation-first·#252).
시간외 보드 스캔이 **이미 그 창에서** 2분 주기로 ~200종목을 돌고 있으므로
(`prepost_client._compute_kr_prepost`) 거기서 주워 담는다(`bot/venue_universe.py`,
추가 네트워크 콜 0). 워머가 5분마다 그 창에서 보드를 데우므로 사람이 안 들어와도
쌓인다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 전용 창을 **표에서 파생**한다(리터럴 금지, #38·#55) + 거래소 미열거(#24) | ✅ 자동 | `test_exclusive_spans_are_derived_not_enumerated` — 합성 거래소 ZZZ 로 발화(#91c) |
| 전용 창이 없으면 그렇게 말한다(#43) | ✅ 자동 | `test_exclusive_label_says_every_span_and_says_none_when_there_is_none` |
| 겹치는 창·창 밖에서는 **세지도 저장하지도** 않는다 | ✅ 자동 | `test_nothing_is_counted_when_the_windows_overlap` · `…_outside_any_window` |
| 못 센 실행에 `total: 0` 을 적지 않는다(#54·#34) | ✅ 자동 | `test_total_is_absent_when_nothing_could_be_counted` |
| **낡은 블록 가드** — 체결 **시각**도 전용 창 안이어야 센다 | ✅ 자동 | `test_a_stale_print_is_not_attributed_to_this_window` |
| 시각을 못 읽으면 세지 않고 **못 센 수를 말한다**(#54·#82·#123) | ✅ 자동 | `test_a_print_with_no_timestamp_is_counted_as_unmeasured_not_as_nxt` |
| 가드 기준은 '오늘' 이 아니라 '전용 창' 이다 | ✅ 자동 | `test_a_print_from_todays_pre_window_still_counts_in_the_after_window` |
| 시각 파서가 두 형태를 읽고 **모르면 None**(추측 금지) | ✅ 자동 | `test_parse_ts_reads_the_shapes_we_might_get_and_gives_up_loudly` |
| 형식 가정을 반증할 **원문 표본**을 남긴다(#109·#165) | ✅ 자동 | `test_the_raw_timestamp_sample_is_kept_so_the_assumption_can_be_refuted` |
| 스캔·날짜를 누적한다 | ✅ 자동 | `test_the_store_accumulates_across_scans_and_days` |
| 한 스캔의 중복이 **안 센 계수를 부풀리지 않는다** | ✅ 자동 | `test_a_ticker_seen_twice_in_one_scan_counts_once` |
| 상한으로 버렸으면 **말한다**(#45) | ✅ 자동 | `test_the_cap_is_spoken_not_silent` |
| 언제나 **하한**이라고 적는다(목록 주장 금지, #165) | ✅ 자동 | `test_it_always_says_it_is_a_lower_bound` |
| 빈 상태가 사유와 창을 말한다 | ✅ 자동 | `test_the_empty_state_says_why_and_where_from_the_window_table` |
| 스캔이 관측에 **체결시각까지** 넘긴다(#20·#366) + payload 계약 불변 | ✅ 자동 | `test_the_scan_hands_the_observation_the_execution_timestamp` |
| 스캔이 저장소를 **실제로 채운다**(스파이가 아니라 결과, #313) | ✅ 자동 | `test_the_scan_actually_fills_the_store_in_an_exclusive_window` |
| 관측이 던져도 **보드는 나간다**(곁들이, #315) | ✅ 자동 | `test_the_observation_never_breaks_the_board` |
| 프로브 ⑤ 가 누적분을 **읽어 찍는다** | ✅ 자동 | `test_the_probe_prints_the_accumulated_lower_bound` |
| 누적 파일을 못 읽으면 **덮어쓰지 않는다**(기록 유실 방지, #331 의 쓰는 쪽) | ✅ 자동 | `test_a_broken_store_is_not_silently_overwritten` |
| **길이 0** 도 '빈 상태' 가 아니다(쓰다 만 것 — #280 truncate 창·크래시) | ✅ 자동 | `test_a_zero_length_store_is_not_treated_as_empty`(리뷰 B1 실측: 4종목→1종목 리셋) |
| '못 읽음' 을 '빈 상태' 로 접지 않는다(갈래는 이름으로, #82) | ✅ 자동 | `test_an_unreadable_store_is_never_reported_as_empty` |
| 쓰기는 **원자 교체**(tmp→`os.replace`) — reader 가 찢어진 파일을 안 본다 | ✅ 자동 | `test_the_write_replaces_the_file_instead_of_truncating_it`(열린 핸들이 옛 내용을 본다) |
| 가드는 시각뿐 아니라 **거래소**도 못박는다 | ✅ 자동 | `test_the_guard_also_pins_the_venue_not_just_the_time` — 합성 거래소로 발화(리뷰 H1·#91c) |
| 하나도 못 센 실행도 **스캔 사실과 원문 표본**을 남긴다(#54·#109) | ✅ 자동 | `test_the_unmeasured_run_keeps_the_sample_that_could_refute_it` — 0종목엔 ✅ 금지 |
| 관측일은 **체결 시각**에서 온다(스캔일 아님 — 평일 공휴일 구멍도 닫힌다) | ✅ 자동 | `test_the_date_comes_from_the_execution_not_the_scan` |
| 관측일 상한은 **최신**을 남긴다 | ✅ 자동 | `test_the_dates_cap_keeps_the_newest_not_the_oldest`(리뷰 M3) |
| 이미 아는 티커는 `new` 가 아니다 | ✅ 자동 | `test_a_ticker_seen_twice_in_one_scan_counts_once` |
| 운영 로그가 **수를 싣는다**(유일한 가시 창, #20) | ✅ 자동 | `test_the_log_line_carries_the_numbers` — `caplog`(#373) |
| 프로브가 전용 창을 **표에서 읽는다**(리터럴 금지) | ✅ 자동 | `test_the_probe_reads_the_window_from_the_table_not_a_literal`(리뷰 M1) |
| 그 장애를 '아직 안 쌓임' 으로 위장하지 않는다(#54·#82) | ✅ 자동 | `test_a_broken_store_is_reported_not_shown_as_empty` |
| CLI 가 실행 안내(#278)와 같은 줄을 찍는다 | ✅ 자동 | `test_the_cli_prints_the_run_hint_and_the_lines` |

모두 `tests/test_regression.py::TestVenueExclusiveWindowLowerBound20260917`.
뮤테이션 16종(내가 돌린 것) + 독립 리뷰가 찾은 7종 + 리뷰 fix 를 되돌리는 6종이 전부 발화한다. 처음엔 눈먼 가드가 **아홉**이었다(내 둘 + 리뷰 일곱) — §CLAUDE.md #379.

**이 검사들이 못 보는 축**(#274):
- (a) `localTradedAt` 의 **실제 형식을 재지 않았다** — naive 면 KST 로 읽는다는
  가정 위에 선다. 첫 실측이 `ts_sample` 로 그 가정을 반증할 수 있게 해 뒀고,
  가정이 틀리면 `undated`/`outside` 수가 대신 커진다(#82 다음 출력이 곧 측정).
- (b) 창이 열려도 **스캔이 돌아야** 쌓인다 — 워머(5분)나 방문이 없거나
  `/naverpause` 중이면 그 창은 통째로 빈다. `scans` 는 (리뷰 H2 fix 로) 한 건도
  못 센 스캔에도 오르므로 '안 돌았다' 와 '돌았는데 0건' 이 구별된다.
- (b2) 쓰는 프로세스가 **둘**이다(봇 워머 · 대시보드 방문). 파일 락으로 lost
  update 를 막지만 `fcntl` 이 없는 플랫폼에선 락 없이 진행한다(로그로 밝힌다) —
  그때는 드물게 한 스캔의 계수가 유실될 수 있다(하한 자체는 다음 스캔이 줍는다).
- (c) 하한은 **귀속을 풀지 않는다** — '이 블록이 KRX 체결인가' 는 여전히 미측정
  이라 보드 각주는 그대로다(#375).
- (d) 유니버스가 '정규장 무버 ~200종목' 이라 전 상장이 아니다.

## 구워진 번역 캐시의 되읊기 접두 (2026-09-17, #381)

위 진단(#380)을 VM 에서 돌리자 캐시 값 자체가 오염돼 있었다 — `1709.TW | 호팍스`
(~20/60건) · `9. 레트로닉스`(번호 접두) · `3296.TWO | 승덕`. `clean_answer` 는
**쓰기 경로**에만 있었고 번호 접두는 패턴에 아예 없었다. 벗기기를 **읽는 경계**로
옮겨 구워진 값도 렌더타임에 따라오게 했다(#18·#270).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 번호 접두(`9. `·`2) `)를 벗긴다 | ✅ 자동 | `test_clean_answer_strips_a_numbered_prefix` |
| 번호 뒤 **공백을 요구**한다(`3.5인치` 를 안 자른다, #146) | ✅ 자동 | `test_a_number_without_a_space_is_left_alone` |
| 되읊기가 겹쳐도(`9. 1709.TW \| 호팍스`) 벗긴다 | ✅ 자동 | `test_clean_answer_strips_a_numbered_prefix` |
| **구워진 캐시**를 읽을 때 벗긴다(제목 관문) | ✅ 자동 | `test_the_baked_cache_is_cleaned_on_read` |
| 티커 관문도 같은 규율(#38 — 안 하면 화면마다 이름이 다르다) | ✅ 자동 | `test_the_ticker_gate_is_cleaned_too` |
| 벗겨서 비거나 번호 찌꺼기·원문 그대로면 **없는 것으로**(#54·#171) | ✅ 자동 | `test_a_value_that_is_only_an_echo_is_treated_as_missing` |
| 프로브가 **어느 캐시**가 풀었는지 적는다(#82) | ✅ 자동 | `test_the_probe_says_which_cache_resolved_it` |
| 버린 구운 값을 **다시 한 번 묻는다**(안 그러면 영구 빈칸 #171) | ✅ 자동 | `test_a_dropped_baked_value_is_asked_again_exactly_once`(리뷰 Blocking) |
| 또 junk 면 miss 로 남아 **두 번째부터는 안 묻는다**(수렴 #348) | ✅ 자동 | 같은 테스트 |
| 더 **행동 가능한** 사유가 남는다(폴백이 안 덮는다, #275·#109) | ✅ 자동 | 같은 테스트 |
| **쓰기 관문 = 읽기 관문**(갈리면 영구 stuck, #38) | ✅ 자동 | `test_the_write_gate_matches_the_read_gate` |
| names 관문도 같은 수렴(형제 비대칭 금지 #38) | ✅ 자동 | `test_the_names_gate_converges_the_same_way` |
| 버린 값은 **키 자체가 없다**(`{tk: ""}` 는 '해소됨'으로 읽힌다, #136) | ✅ 자동 | `test_the_ticker_gate_is_cleaned_too` |
| `clean_answer` 는 **멱등**(렌더가 한 번 더 적용한다, 리뷰 H2) | ✅ 자동 | `test_clean_answer_is_idempotent` |
| 번호는 **배치 줄 번호 범위**일 때만 벗긴다(연도·큰 수 보호) | ✅ 자동 | `test_the_number_must_look_like_a_batch_index`(리뷰 M3·M4) |
| 숫자로 시작하는 **실제 상호**는 안 자른다(#146) | ✅ 자동 | `test_real_company_names_survive` |
| ⑥ 이 **값이 값다운가**를 잰다(새 모양의 되읊기, #119) | ✅ 자동 | `test_the_verdict_flags_a_value_that_is_not_a_name`(리뷰 M2) |
| 관심종목의 **영속된 되읊기**도 재해석한다(#38·#18) | ✅ 자동 | `test_a_persisted_echo_in_favorites_is_reinterpreted`(리뷰 M5) |

모두 `tests/test_regression.py::TestCachedTranslationEchoPrefix20260917`. 뮤테이션
7종 + 리뷰 fix 되돌리기 16종 전부 발화(넷은 처음에 눈멀어 다시 썼다 — 형제 관문
미측정 둘 · 부분문자열이 대신 만족 둘).

**이 검사들이 못 보는 축**(#274):
- (a) **번역이 맞는 이름인지**는 안 잰다 — `6870.TW 騰雲 → 레트로닉스` 가 맞는
  회사명인지 확인할 원천이 없다(미측정, #165).
- (b) 정화는 **읽을 때** 한다 — 디스크 파일은 다음 쓰기가 덮을 때까지 오염된
  채다. 이제 그 쓰기는 온다(버린 값이 `todo` 에 들어가므로).
- (c) 되읊기의 **다른 모양**(따옴표·괄호 접두 등)은 안 막는다 — 대신 ⑥ 의 값
  온전성 축이 **보이게** 한다(막는 것과 보이는 것은 다르다).
- (d) 이 캐시는 회사명뿐 아니라 **공시 제목**도 담는다(`chart_events`·
  `market_overview`). 번호 벗기기는 `_MAX_BATCH` 이하만 하지만, 제목이 정말
  `N. ` 로 시작하면(N ≤ 40) 그 번호는 잘린다 — 관측된 적은 없다.
- (e) 값을 **복사해 영속**하는 표면은 읽는 경계를 안 탄다 — 관심종목은 재해석
  게이트를 넓혔지만, 볼린저 `rows_<M>.json` 의 옛 세션 행은 창(5세션)이 밀릴
  때까지 옛 값이다(#325).
- (f) `translate_names_en`/`translate_industries_en` 은 같은 프롬프트 모양인데
  정화가 **없다** — 오늘은 호출부가 0건이라 피해가 없다(§작업 원칙 죽은 경로).

## 대만 한글명 — "왜 아직 한자인가" 를 종목별로 (2026-09-17, #380)

사용자 "최대한 한글화 한것 맞지? 5번은 넘게 이거 돌리는듯하네". 거부된 번역은
`translate_miss.json` 에 **프롬프트 지문**과 함께 남아 같은 프롬프트로는 다시 묻지
않는데(#348 비용 유계), 진단은 갈래와 무관하게 "3시간 빌드의 LLM 번역이 채운다" 고
말해 왔다(#55) — 그래서 기다려도 안 바뀌고 같은 화면을 다시 돌리게 된다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| `miss_diag` 가 **이 프롬프트로 재시도하나**를 말한다 | ✅ 자동 | `test_miss_diag_tells_whether_this_prompt_would_retry` |
| 기록이 없는 것을 지어내지 않는다 · 진단이 기록을 **안 건드린다**(#264) | ✅ 자동 | 같은 테스트 |
| 지문은 **인자로 준 프롬프트**에서 뜬다(#38) | ✅ 자동 | `test_miss_diag_reads_the_prompt_it_is_asked_about` |
| 갈래를 이름으로(거부/재시도/미시도/영문/이름미확인/세 캐시) | ✅ 자동 | `test_every_branch_gets_its_own_sentence` |
| **관문이 둘**이다 — 이름 키(titles)·티커 키(names), 지문도 다르다 | ✅ 자동 | `test_the_two_gates_have_different_keys_and_different_prompts`(리뷰 B1) |
| 다른 관문에 막힌 종목을 '아직 안 물었다' 로 말하지 않는다 | ✅ 자동 | `test_a_name_blocked_by_the_other_gate_is_not_called_never_asked` |
| 한 관문이라도 다시 물으면 "다시 묻는다"(#82) | ✅ 자동 | `test_one_gate_still_retrying_means_it_can_still_change` |
| 화면처럼 **longName 을 먼저** 본다(캐시만 · yfinance 0) | ✅ 자동 | `test_the_longname_path_is_measured_like_the_screen` · `test_the_name_section_feeds_the_longname_cache_into_the_branches`(배선, #20) |
| 요약의 **수**를 집는다(소계를 빼면 거짓 ✅ 가 된다) | ✅ 자동 | `test_the_counts_are_not_just_labels`(리뷰 H3 R2) |
| 종목별 줄이 실제로 찍힌다(⑥ 의 존재 이유) | ✅ 자동 | `test_the_name_section_prints_a_line_per_ticker_and_the_counts`(리뷰 H3 R9) |
| 거부 사유에 **지문**을 적는다(#364) | ✅ 자동 | `test_a_name_blocked_by_the_other_gate_is_not_called_never_asked` |
| 몇 번 기다릴지 — 한 빌드 `_MAX_BATCH` 개 상한을 적는다 | ✅ 자동 | `test_the_verdict_separates_permanent_from_waitable`(리뷰 L4) |
| 총계·소계가 **같은 모집단**(#45) + 자른 사실을 말한다 | ✅ 자동 | `test_the_why_counts_every_stuck_name_not_just_the_first_eight` · `test_the_why_says_how_many_rejected_names_it_did_not_list`(리뷰 M2) |
| 볼린저 ⑦ 도 관문 둘을 본다 | ✅ 자동 | `test_the_why_reads_both_gates` |
| 어느 **캐시**가 풀었는지 구분(캐시가 둘이던 사고 #330) | ✅ 자동 | `test_the_ticker_cache_wins_over_the_title_cache` |
| 판정이 **영구**와 **기다리면 됨**을 가른다(#82·#260) | ✅ 자동 | `test_the_verdict_separates_permanent_from_waitable` |
| 한자가 남아 있으면 ✅ 를 찍지 않는다 | ✅ 자동 | `test_the_verdict_says_ok_only_when_no_han_is_left` |
| 대조 0행은 ✅ 가 아니다(#54) | ✅ 자동 | `test_zero_rows_is_not_a_pass` |
| `name_diag` 가 miss 기록을 **싣는다**(#123 계열) | ✅ 자동 | `test_name_diag_carries_the_miss_record` |
| `--why ⑦` 이 거부 건에 "다음 빌드가 채운다" 를 **안 적는다** | ✅ 자동 | `test_the_why_stops_promising_the_next_build_for_a_rejected_name` |
| 기록을 못 읽으면 **판정 불가**라고 말한다 | ✅ 자동 | `test_the_why_says_it_cannot_judge_when_the_record_is_unreadable` |
| 한자가 없으면 줄을 안 만든다(늘 뜨는 경고 금지 #25·#260) | ✅ 자동 | `test_no_stuck_name_means_no_line` |
| `_why` 배선 + 옛 무조건 문구 제거(주석 걷어내고, #59b) | ✅ 자동 | `test_the_why_section_is_wired_to_the_branch_helper` |
| 프로브 ⑥ 배선 + **모든** 번역 호출이 `cache_only=True`(#312·#321) | ✅ 자동 | `test_the_probe_section_is_wired` — 부분문자열로 재면 옆 호출이 만족시킨다(#75, 실측) |
| 인자 모드의 코드를 **영문 폴백으로 오분류하지 않는다**(#35·#292) | ✅ 자동 | `test_the_argument_mode_name_is_not_mistaken_for_an_english_fallback` — 배포전 셀프리뷰가 잡았다 |
| 진단이 **돈을 안 쓴다** + ⑥ 이 캐시를 실제로 조회한다(반대 증거 #25·#291) | ✅ 자동 | `TestTwEnrichProbe20260910::test_default_run_never_translates_never_slow_never_network` — 옛 계약(번역 함수 호출 0)을 #222 로 다시 썼다 |

모두 `tests/test_regression.py::TestTwKoreanNameStuckDiag20260917`(프로브 `main` 을 태우는 셋은 `TestTwEnrichProbe20260910`). 내가 돌린 뮤테이션 18종 + **독립 리뷰가 찾은 통과 뮤테이션 10종** + 리뷰 fix 되돌리기 18종이 지금은 전부 발화한다 — 커버리지 주장이 아니라 그때까지 재 본 목록이다(#286).

**이 검사들이 못 보는 축**(#274):
- (a) **모델이 왜 거부했는지**는 안 잰다 — 기록엔 답 24자만 남는다. 프롬프트를
  고치는 결정은 그 표본을 사람이 보고 한다.
- (b) longName 은 **영구 캐시에 있는 것만** 본다(`allow_slow=False`) — 캐시에
  없는 티커는 화면(백그라운드 enrich)이 나중에 채울 수 있고 ⑥ 은 그때까지
  한자로 센다. 과소가 아니라 **과대** 방향이므로 ❌ 가 없으면 화면도 깨끗하다.
- (c) 갈래는 **원천 native 명 + 캐시**로 정한다 — 렌더가 또 다른 경로로 이름을
  바꾸면(오늘은 longName·native·티커 셋이 전부다) 이 표와 갈린다.
- (d) `miss_diag` 는 LLM·네트워크를 안 쓰고 기록을 **의미상** 바꾸지 않지만,
  파일이 깨진 UTF-8 이면 공용 캐시 독자가 정리본을 쓴다(#331·#284, 리뷰 M1).
- (e) `latin` 갈래(원천 이름이 애초에 라틴)는 TWSE/TPEx 가 中文만 주므로 **무인자
  경로에선 발화한 적이 없다** — 인자 모드·다른 원천에 대비한 갈래다(#291 미측정).

## 대만 종목명 한글화 — 번역 판정·실패 기록 (2026-09-17, #376)

사용자 "대만 급등급락이랑 신고가에 한글화 안된것들 처리해줘" — `百達-KY`·
`昶瑞機電`·`三商電` 이 한자 그대로였고, 19행은 `3296.TW` 인데 이름줄이
`3296.TWO | 승덕` 이었다. 원인은 넷 다 "있으면 됐다" 판정(#25).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 되읊은 `티커 \| ` 접두를 벗긴다 | ✅ 자동 | `test_clean_answer_strips_an_echoed_ticker` |
| 한자 그대로인 답은 번역이 아니다 | ✅ 자동 | `test_han_answer_is_not_accepted_as_a_translation` |
| 멀쩡한 답은 그대로 캐시(반대 증거, #25) | ✅ 자동 | `test_translator_caches_a_real_translation` |
| 거부한 항목을 다시 묻지 않는다 + 프롬프트 바뀌면 재시도 | ✅ 자동 | `test_translator_records_the_miss_so_it_stops_repaying` |
| **응답에 없던 줄**도 기록한다 | ✅ 자동 | `test_a_line_the_model_never_answered_is_also_recorded` — 뮤테이션 M3 가 이 테스트 전엔 통과했다(#291) |
| 백필이 번역 실패 시 native 로 내려간다 | ✅ 자동 | `test_tw_backfill_falls_through_to_the_native_name`(수집기 E2E, #20) |
| 둘 다 실패면 한자보다 영문 | ✅ 자동 | `test_tw_backfill_prefers_english_over_han` |
| 렌더가 접미사 어긋난 되읊기를 벗긴다 | ✅ 자동 | `test_render_strips_a_suffix_drifted_echo` |
| 한자뿐이면 `name_kr` 을 비워 워밍이 걸리게 | ✅ 자동 | `test_enrich_leaves_untranslated_open_for_warming` |

**이 검사들이 못 보는 축**(#274):
- (a) **모델이 실제로 무엇을 돌려주는지는 안 쟀다** — 샌드박스는 LLM 을 못
  부른다. 프롬프트에 "통용 한글명이 없으면 공식 영문명" 퇴로를 열었지만 그게
  `百達-KY` 를 실제로 풀지는 **다음 VM 수집이 답한다**(#12·#79·#82).
- (b) **이미 굳은 캐시는 이 변경이 못 고친다**(#18) — `names_kr.json`·
  `chart_title_kr.json` 에 한자로 들어간 항목은 그대로다. 렌더의 되읊기 벗기기만
  소급 적용된다. 지우고 다시 받으려면 그 키를 손으로 빼야 한다.
- (c) 실패 기록은 **프롬프트 지문**에만 묶인다 — 모델·모델 버전이 바뀌어도
  지문은 그대로라 재시도가 없다.

## 산업트렌드 YoY 라벨 위치 (2026-09-17, #377)

사용자 "숫자가 그래프에 가지잖아. 이런거 위치를 조정해서 보여지게 해줘.
되는게 있게 안되는것도 있고 그러네" — `_yoy_bar_svg` 가 최신값 라벨 baseline 을
`max(y(v) - 4, 9)` 리터럴로 잡았다. `y(v)` 는 음수 막대에선 **아래끝**이라
라벨이 막대 안에 박혔고, 양수라도 왼쪽 옆 막대가 더 높으면 가려졌다.
실측: 24개월 픽스처 6종 중 **5종이 겹쳤다**(옛 판).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 라벨이 어떤 막대에도 겹치지 않는다(6종) | ✅ 자동 | `test_label_never_sits_on_a_bar` — M1(옛 리터럴)에서 5/6 발화 |
| 라벨이 도화지 안에 남는다(#100·#112 상한) | ✅ 자동 | `test_label_stays_inside_the_canvas` |
| X축 날짜 라벨과 안 겹친다 | ✅ 자동 | `test_label_does_not_collide_with_the_date_axis` |
| y 가 **막대 상자에서 파생**된다(부호·이웃 높이에 반응) | ✅ 자동 | `test_placement_is_derived_from_the_bar_boxes` — M1·M2 발화 |
| 점유된 자리가 있으면 물러난다 | ✅ 자동 | `test_bar_label_y_flips_when_a_text_box_already_sits_there` + `test_axis_label_avoidance_fires_from_the_real_chart`(호출부) |
| 상·하한이 도화지를 지킨다 | ✅ 자동(합성 기하) | `test_bar_label_y_clamps_inside_the_canvas` |
| `_est_w` 가 9px sans 실폭보다 **좁지 않다** | ✅ 자동 | `test_est_w_is_not_narrower_than_the_rendered_text` — 독립 대조표(#66 동어반복 회피) |
| 겹침 판정이 **반올림한 y**(SVG 에 실리는 값)로 돈다 | ✅ 자동 | `test_rounding_is_applied_before_the_overlap_check` — 60,000 차트를 쓸어 찾은 픽스처(3건) |

**이 검사들이 못 보는 축**(#274):
- (a) **상·하한만** 합성 기하로 태운다 — 20,000 차트를 쓸어 호출부에서
  0번 걸렸다. 축라벨 회피는 **도달한다**(같은 쓸기에서 1건, 그게
  `test_axis_label_avoidance_fires_from_the_real_chart` 픽스처다). 처음엔
  둘 다 '도달 불가' 로 적었는데 재 보니 아니었다 — **"도달 불가"는 재고
  나서 쓸 것**(#291·#165). 같은 쓸기가 죽은 후보 `_PAD_T - 3.0`(값이 clamp
  하한과 같은 9.0)과 죽은 폴백 `or [own]` 도 0/20,000 으로 드러내 지웠다.
- (b) **실제 렌더 폭**은 안 잰다 — `_est_w` 는 근사이고 샌드박스는 브라우저가
  없다(#14). 다만 옛 판의 문자당 3.4 는 9px sans 실폭(숫자 5.0 · `%` 8.0)의
  1/1.5 라 가드가 눈이 멀어 있었다(파생 배치를 넣고도 3,000 차트 **78.3%**
  겹침 → 실폭 표로 바꿔 **0%**). 대조표는 테스트가 따로 들고 있다.
- (c) **아카이브는 렌더된 HTML 을 동결**하므로(`industry_archive`) 과거 월
  스냅샷은 옛 위치 그대로다 — 새 스냅샷부터 적용된다(#18).
- (d) 형제 선차트(`_monthly_chart`·`_ttm_chart`·`_ttm_yoy_chart`)의
  **콜아웃↔폴리라인** 겹침은 이번에 고치지 않았다(실측 83.2% · 39.1% · 0%).
  `_place_labels` 후보가 서로와 축라벨만 피하고 선은 안 본다. 미루는 근거는
  CSS 기제다 — `.ind-cl`·`.ind-cl-ma` 의 `paint-order:stroke · stroke-width:3px`
  헤일로(좌우 1.5px)가 2.4px/2px 선을 덮는데, 막대는 **면 채움**이라 같은
  헤일로가 아무 일도 못 했다. ⚠️ 그 기제는 **CSS 를 읽어 세운 것이고 렌더로
  재지 않았다**(#165) — 선차트에서도 민원이 오면 미룰 근거가 없다.
  ✅ 반면 `_est_w` 수정은 형제에도 그대로 듣는다: `_monthly_chart` 의
  **콜아웃↔축라벨 겹침 7.0%(633/9000) → 0%**(옛 폭으로 렌더한 것과 대조).

## NXT 거래소 축 파라미터 후보 (2026-09-17, #377 같은 커밋)

사용자 결정 대기였던 "NXT 종목만으로 거르려면 목록 원천이 필요" 를 **재는**
자리다(`kr_board_probe` ⑥). 이름을 지어내 배선하면 죽은 경로를 배포하므로
(#151·#345) zod 에 일부러 틀린 값을 넣어 원천이 스스로 말하게 한다(#64·#86).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 후보마다 실호출하고 이름을 전부 찍는다(#156 자르지 않는다) | ✅ 자동 | `test_probe_venue_param_section_measures_instead_of_guessing` |
| `main` 이 실제로 부른다 | ✅ 자동(AST) | `test_probe_venue_param_section_is_wired_into_main` — M5 발화 |
| 한 건도 못 재면 ❌(‘후보에 없다’ 로 단정 금지) | ✅ 자동 | `test_probe_venue_param_section_says_it_measured_nothing` — M7 이 이 테스트 전엔 통과했다(#291) |
| 같은 상태 공유 보정이 **한 함수**(형제 복제 금지, #38) | ✅ 자동 | `test_shared_status_demotion_is_one_function_not_two` — M6 발화 |
| 원천이 밝힌 허용값을 그대로 찍는다 | ✅ 자동 | `test_probe_venue_param_section_prints_what_the_source_declared` |
| 대조군이 죽으면 '판정 불가' 라고 먼저 말한다(#143) | ✅ 자동 | `test_probe_venue_param_section_flags_a_dead_control_group` |
| 같은 상태가 여럿이면 '환경 의심' 으로 내린다 | ✅ 자동 | `test_probe_venue_param_section_demotes_a_shared_status` |
| 200·0행을 '도달 실패' 로 찍지 않는다 | ✅ 자동 | `test_probe_venue_param_section_reads_200_with_zero_rows` |
| 하나도 없으면 물은 수·잰 수를 둘 다 적는다(#45) | ✅ 자동 | `test_probe_venue_param_section_says_none_in_schema` |
| 읽기 전용 — 캐시·냉각을 안 건드린다 | ✅ 자동 | `test_probe_venue_param_section_writes_nothing` |
| 판정 불가가 연속 3개면 **멈추고 건너뛴 것을 말한다**(#279·#346·#354) | ✅ 자동 | `test_sweep_stops_after_a_run_of_unjudgeable_failures` · `test_both_param_sweeps_stop_and_say_what_they_skipped`(형제 둘 다) · `test_sweep_says_nothing_when_it_asked_every_candidate`(늘 뜨는 경고 금지, #25·#260) |

**못 보는 축**(#274): 후보 이름 9종은 **우리가 적은 것**이라 원천이 쓰는
이름이 그 밖일 수 있다(#24) — ④ 의 전 키 덤프가 짝이다. 그리고 '있음' 이
떠도 그 키로 **목록이 실제로 줄어드는지**는 그다음 측정이 답한다.

**같은 커밋에서 잡은 시한폭탄**(2026-09-16 당시): 그때의
`test_scan_writes_to_its_own_venue_files` 가 실제 `now` 로 창을 판정해 **매일
16:00~20:00 KST 에만** 빨간불이었다 — KRX 체결 창은 NXT 창 안에 통째로
들어가므로 그 시간엔 공유 저장(리뷰 B1)이 정상 동작하고, 단언 "NXT 캐시를
덮어썼다" 가 **운영 상시 경로에서 거짓**이 된다. 창 판정을 시계에서 떼어내고
계약을 둘로 나눴다(당시의 `test_overlapping_windows_share_one_scan_into_two_files`,
M8 발화 확인).
⚠️ 두 테스트 다 **2026-09-17 보드 합침(#378)으로 사라졌다** — 남는 보장은
§KR 시간외 보드 절의 `test_scan_writes_one_cache_and_one_status` ·
`test_one_scan_path_means_no_double_polling` 이고, 창 판정을 시계에서
떼어내는 규율은 `_kr_scan_env` 가 그대로 든다(#222 지운 것이 아니라 다시 쓴 것).
⚠️ `docs/tests.md` 가 **인용한 테스트 이름이 실재하는지 검사하는 가드는
없다**(#274 못 보는 축) — 그래서 이런 이름은 조용히 썩는다. 지울 땐 인용처를
같이 볼 것.

## 진단이 제품과 같은 캐시를 보는가 (2026-09-17 · 실수 #382)

`tw_enrich_probe` 가 업종 캐시를 `tw_industry_map`(옛 이름)으로 읽고 있었다 —
제품은 그때 `_TW_IND_CACHE_KEY = "tw_industry_map_v2"` 였다(지금은 `…_v3`
— 아래 §부분 캐시 절에서 봉투로 바뀌며 다시 올렸다). 프로브는 바로 위 줄에서
TTL 을 제품 상수로 import 하면서 **이름만 리터럴로 복제**해(#38) rename 을 못
따라갔고, ② 가 `항목 0종목` · ⑤ 가 거짓 ❌ `곧 채워진다` 를 7.7일째 찍었다.
같은 실행의 ③(cache-only)은 업종 59/60 을 채우고 있었다(화면은 멀쩡, #35·#53).

| 계약 | 상태 | 테스트 |
|---|---|---|
| `bot/scripts/**` 가 읽는 캐시 이름이 제품 집합 밖이면 실패(이름 열거 아님, #24) | ✅ 자동 | `test_no_script_reads_a_cache_name_the_product_never_writes` |
| 프로브 둘이 캐시 이름을 **스스로 만들지 않는다**(제품 판정 함수를 부른다, #176) | ✅ 자동 | `test_tw_probes_do_not_build_the_industry_cache_name_themselves` |
| ② 가 **제품이 쓰는 그 파일**을 재고, 옛 이름만 있으면 '없다' 다(값으로) | ✅ 자동 | `TestTwIndCacheProbeMeasuresTheProductFile20260917::test_it_reads_the_product_key_not_the_pre_v2_name` |
| 형제 프로브의 대만 로더가 **twse dir** 을 읽는다 + finviz dir 은 안 읽는다(#25) | ✅ 자동 | `TestIndustryKrProbeTwLoaderReadsTheTwseDir20260917` |
| 그 스캔이 실제로 드리프트를 잡는다 + 고치면 조용해진다(#291·#25) | ✅ 자동 | `test_the_scan_fires_on_a_renamed_product_key` |
| 수집 분기마다 발화 경로가 있다(CACHE_DIR BinOp · 평문 변수 · 튜플+루프) | ✅ 자동 | `test_the_scan_fires_on_each_way_scripts_name_a_cache` |
| `pkey = f"enrich_mcap_{market}.json"` 류 정상 이름을 오보하지 않는다(#25·#260) | ✅ 자동 | `test_variable_fstring_keys_are_not_reported_as_drift` |
| 제품이 캐시 키를 **모듈 상수**로 두면 그 이름은 드리프트가 아니다(#292) | ✅ 자동 | `test_a_module_constant_key_in_the_product_is_not_drift` |
| `map_n == 0` 을 상태별로 가른다(없음/판정불가/파손/dict아님/봉투아님/빈 맵, #82) | ✅ 자동 | `TestTwIndustryMapVerdictBranches20260917` 4건 |
| 파손·dict아님을 '빈 dict' 라 단정하지 않고 처방(파일 삭제)을 댄다(#331·#165) | ✅ 자동 | `test_corrupt_and_wrong_type_are_not_called_an_empty_dict` |
| 같은 실행(③)이 채웠으면 ❌ '캐시 파일이 없다' 로 적지 않는다(#55·#79) | ✅ 자동 | `test_same_run_refill_is_not_reported_as_a_missing_cache` |
| 재지 않은 '곧 채워진다' 를 어느 갈래에서도 약속하지 않는다(#380·#165) | ✅ 자동 | `test_verdict_never_promises_soon_without_measuring` |
| 판정에 `ind_cache_probe()` **그 결과**를 넘긴다(이름만 맞는 다른 값 금지, #91b) | ✅ 자동 | `test_probe_passes_the_cache_probe_result_into_the_verdict` |

**못 보는 축**(#274): 이 스캔은 **이름**만 본다 — 모듈 안의 `이름 = "…"` ·
`이름 = f"…"` 대입과 `*.json` 문자열 상수(경로·URL 제외)를 위치 무관으로 모으지만,
런타임에 조립하는 이름(`"_".join(...)`·하위 dir `cache_dir / f"…"`)과 **맞는
파일을 열고도 엉뚱한 키로 조회**하는 경우는 밖이다. 대상은 `bot/` 뿐이다 —
`trade/scripts` 는 스크립트 전용 캐시(`resolve_check` 등)를 자기가 쓰고 자기가
읽어 여집합 규칙으로는 전부 오탐이 된다(실측 5건, #25·#260).

## 부분 캐시를 완전본으로 굽지 않는가 (2026-09-17 · 실수 #384)

#382 를 배포한 직후 같은 프로브 출력이 한 층 아래를 드러냈다 — 업종 캐시
**1084종목 = ④ 의 上市 개수와 정확히 같고** 上櫃 892 는 0. `fetch_tw_industry_map`
이 두 소스를 한 dict 로 합쳐 `if out:` 로 쓰는데, 한쪽이 실패한 부분 맵이
완전본과 **같은 파일·같은 24h TTL** 로 구워지고 무엇이 빠졌는지 아무 데도
안 남았다(#280·#45). 그 사이 上櫃 무버 30개는 이 맵이 애초에 없애려던 느린
yfinance 개별조회가 채우고 있었다.

| 계약 | 상태 | 테스트 |
|---|---|---|
| 한 소스가 실패하면 `partial` + 빠진 소스 **이름**을 남긴다(완전본으로 안 굽는다) | ✅ 자동 | `test_a_failed_source_is_not_baked_as_a_complete_map` |
| 쿨다운 안에선 아무것도 안 두드리고, 지나면 **실패한 소스만** 다시 시도(#61·#303) | ✅ 자동 | `test_only_the_failed_source_is_retried_and_only_after_the_cooldown` |
| 받은 적 있는 소스가 실패해도 그 행을 **버리지 않는다** + 로그로 말한다(#148·#12) | ✅ 자동 | `test_a_source_that_fails_later_keeps_its_previous_rows` |
| 만료 맵도 버리지 않는다(원천이 다 죽어도 화면이 빈칸이 되지 않는다, #148·#42a) | ✅ 자동 | `test_an_expired_map_is_served_even_when_the_refetch_fails` |
| 첫 **전멸**에서도 재시도 시각을 남긴다(빈 봉투는 `empty` 라는 이름, #54·#303) | ✅ 자동 | `test_the_first_total_failure_still_records_the_attempt` |
| `force=True` 는 TTL·쿨다운 둘 다 무시한다 | ✅ 자동 | `test_force_ignores_both_the_ttl_and_the_cooldown` |
| 동시 렌더 두 스레드가 서로 다른 소스만 받아도 **한쪽을 지우지 않는다**(#110·#344) | ✅ 자동 | `test_a_concurrent_writer_does_not_lose_the_other_source` |
| 그 재읽기는 **더 새 쪽**을 남긴다(무조건 남의 것 채택 금지, #91b) | ✅ 자동 | `test_the_reread_keeps_the_newer_rows_not_the_last_write` |
| 나이는 **소스별 `fetched`** 가 말한다 — 파일 mtime 은 재시도로도 바뀐다(#304) | ✅ 자동 | `test_expired_map_is_called_stale_but_not_thrown_away` |
| 봉투가 아닌 dict(옛 형식·손편집)를 '빈 맵' 으로 접지 않는다(#82) | ✅ 자동 | `test_states_are_measured_not_folded_into_empty` |
| ⑤ 가 '부분' 과 '낡음' 을 갈라 말한다(처방이 다르다, #82·#380) | ✅ 자동 | `test_main_prints_a_verdict_derived_from_what_it_measured` · `test_a_complete_but_old_map_is_called_old_not_partial` |
| ⑤ 가 **맵 밖을 무엇이 채웠는지** 댄다(같은 실행의 ③ 과 모순 금지, #382b·#43) | ✅ 자동 | `test_the_verdict_names_what_filled_beyond_the_map` |
| ② 가 소스별로 찍는다(한 줄로 합치면 '한쪽 없음' 이 '조금 낡음' 으로 보인다) | ✅ 자동 | `test_main_prints_a_verdict_derived_from_what_it_measured` |
| 캐시 저장 모양이 소스별 봉투다(병합 결과는 그대로) | ✅ 자동 | `test_fetch_tw_industry_map_merges_both_sources_and_caches` |
| 읽기(렌더) 경로는 **쿨다운 안에서만** 캐시를 다시 쓰지 않는다 | ✅ 자동 | `test_cached_numeric_codes_are_healed` |
| 재시도 간격이 리터럴로 못박혀 있고 연속 실패면 배로, 6h 에서 멎는다(#66·#116) | ✅ 자동 | `test_the_retry_interval_is_pinned_by_literals_not_by_itself` |
| 계속 실패하는 소스는 백오프에 걸리고, **성공하면 단이 지워진다**(#72) | ✅ 자동 | `test_a_source_that_keeps_failing_backs_off` · `test_a_failure_raises_the_backoff_step` |
| 남의 시도 시각을 채택하면 그 시도의 **실패 단**도 같이 온다(#45) | ✅ 자동 | `test_the_concurrent_tried_merge_carries_that_attempts_result` |
| 모르는 라벨은 봉투에서 걷어낸다(소스 목록이 바뀌면 옛 라벨이 영원히 남는다, #24) | ✅ 자동 | `test_unknown_labels_are_pruned_on_write` |
| 쓰다 만 파일을 '빈 상태' 로 읽지 않는다 + 우리 쓰기는 **원자 교체**(#379) | ✅ 자동 | `test_a_partially_written_file_is_not_read_as_empty` · `test_cache_write_uses_atomic_replace` |
| 나이는 **가장 낡은 소스**가 말한다(min 이면 만료가 숨는다, #91c) | ✅ 자동 | `test_expired_map_is_called_stale_but_not_thrown_away` |
| 부분이면서 만료면 **부분**이 이름이 된다(처방이 더 행동 가능하다, #275) | ✅ 자동 | `test_partial_beats_stale_when_both_are_true` |
| 손편집·찢어진 파일의 이상값이 정상 소스를 영구 '없음' 으로 만들지 않는다 | ✅ 자동 | `test_foreign_input_does_not_become_a_permanent_missing_source` |
| ⑤ 는 ② 가 아니라 **③ 뒤의 스냅샷**으로 판정한다(#114 루프의 잔여 상태) | ✅ 자동 | `test_probe_passes_the_cache_probe_result_into_the_verdict` |
| '언제 다시 시도하나' 는 약속이 아니라 **기록된 사실**로 적는다(#380·#165) | ✅ 자동 | `test_the_retry_note_states_recorded_facts_not_a_promise` |
| `not_envelope` 갈래가 옛 형식이라고 이름을 대고 파일 삭제를 처방한다(#291) | ✅ 자동 | `test_the_not_envelope_arm_names_the_old_format` |
| 제품이 내는 상태 갈래 전부가 위 회귀 목록에 등재돼 있다(#24) | ✅ 자동 | `test_every_state_the_product_assigns_is_covered_here` |
| ~~conftest 리다이렉트는 선언한 전 대상이 실제로 걸린다~~ → 2026-09-27 목록을 **HOME 격리**로 바꿨다(실수 #421): 세션 HOME 은 실제 홈 밖이고 홈 경로를 import 시점에 굳히는 모듈이 그 아래다 | ✅ 자동 | `test_production_disk_caches_are_redirected`(다시 썼다, #222) |

⚠️ 뮤테이션 14종 중 둘이 생존했다 — '실패한 소스의 행을 유지한다' 는 **암묵
동작**이라(그냥 `by[label]` 을 안 건드린다) 그 자리의 `elif` 는 로그뿐이었다.
`caplog` 로 재야 발화한다(#20·#373). 그리고 재읽기 병합의 **더 새 쪽** 비교는
두 스레드가 서로 다른 소스만 가진 픽스처에선 한 번도 안 태워진다 — 같은 소스를
옛 타임스탬프로 들고 있는 경쟁자를 만들어야 발화한다(#91c).

⚠️ 그리고 이 변경은 **쓰기를 늘린다**(실패도 재시도 시각을 굽는다) — 개발기에서
프로브를 한 번 돌리면 그 쿨다운이 회귀로 새어 `TestTwIndustryMapTpexEnglishKeys`
가 원천을 못 타고 조용히 빈 맵을 받았다(**전체 실행에서만** 빨간불, #30·#312·#344).
루트 `conftest.py` 리다이렉트 목록에 `bot.twse_client._CACHE_DIR` 을 더했고, 그
테스트 자신도 `tmp_path` 를 써 순서에 기대지 않는다.

⚠️ **독립 리뷰(2026-09-17)가 잡은 축**: (a) `_TW_IND_RETRY_SEC` 을 **아무도
못박지 않아** 테스트가 그 상수로 그 상수를 검증하고 있었다(#66) (b) `data_age`
의 `max` 와 `min` 이 구별되지 않았다 — 두 픽스처가 **같은 시각**을 썼다(#91c)
(c) 15분 고정 쿨다운은 원천이 오래 죽었을 때 렌더 경로의 바깥 요청을 하루
1회에서 **96회**로 늘린다(한 번에 최대 15초 블로킹, singleflight·백그라운드
워머 없음 — #116 예산 · #110 요청마다 스레드). 지수 백오프(15m→30m→1h→2h→4h,
상한 6h)로 **하루 8~9회**로 유계가 됐고, 두 상수는 리터럴로 못박혔다.

**못 보는 축**(#274): 이 계약들은 캐시 **경계**만 잰다 — 원천이 필드명을 바꿔
`_fetch_one_industry_source` 가 `{}` 를 주는 경우와 원천이 진짜로 비어 있는
경우는 여기서 안 갈린다(그건 ④ 가 원문 표본으로 말한다, #109). 그리고 15분
쿨다운이 **적절한 값인지**는 재지 않았다 — 원천 복구 시간을 측정한 적이
없다(#165). **동시 버스트**도 안 잰다: 백오프는 *한 스레드가 반복해서* 두드리는
것을 막지만, 콜드 캐시에 요청 N개가 동시에 들어오면 singleflight 가 없어 N번
나간다(#113) — 오늘은 첫 성공이 24h TTL 을 채우므로 그 창이 짧다. 그리고
`test_a_partially_written_file_is_not_read_as_empty` 는 쓰기가 **끝난 뒤**를
보므로 원자성 자체가 아니라 그 결과만 잰다 — 원자성은 AST 로 못박는다.

### 그 사실이 화면까지 가는가 (2026-09-17 · 사용자 "어 띄워주고")

리뷰 L5 의 공백을 닫았다 — `twse_client.industry_source_note()` **단일 출처**가
문장을 내고 대만 급등락·52주 **부제**가 그걸 싣는다(#38·#43).

| 계약 | 상태 | 테스트 |
|---|---|---|
| 완전본이면 **한 글자도 안 붙는다**(늘 뜨는 배지 금지, #25·#260) | ✅ 자동 | `test_complete_map_says_nothing` |
| 부분이면 **빠진 소스 이름**과 그 소스의 마지막 시도를 적는다(#43·#45) | ✅ 자동 | `test_partial_names_the_missing_source_and_the_last_attempt` |
| 쓸 수 없는 갈래(없음/손상/옛형식/빈맵)를 **이름으로** 가른다(#82) | ✅ 자동 | `test_unusable_map_names_the_branch_not_one_lumped_phrase` |
| 만료는 "갱신이 실패하고 있다" 로 말한다 | ✅ 자동 | `test_stale_says_the_refresh_is_failing` |
| **두 TW 페이지 모두** 싣고 형제 JP 페이지엔 안 붙는다(#359·#34) | ✅ 자동 | `test_both_tw_panels_carry_it_and_kr_does_not` |
| 상태 조회가 던져도 페이지는 산다(#315) | ✅ 자동 | `test_a_broken_state_read_does_not_kill_the_page` |
| 그 실패가 **로그로 남는다**(유일한 흔적 — 감사·프로브가 이 함수를 안 부른다) | ✅ 자동 | `test_a_broken_state_read_is_logged_not_just_swallowed` |
| 완전본이면 **부제가 한 글자도 안 얻는다**(빈 문자열이 아니라 화면 축) | ✅ 자동 | `test_a_complete_map_adds_nothing_to_the_subtitle` |
| 낡음은 **실패 기록이 있을 때만** 실패라 말한다(재지 않은 인과 금지) | ✅ 자동 | `test_stale_does_not_claim_a_failure_it_did_not_measure` |
| `data_age` 미기록 갈래가 문장을 얻는다(가드가 죽으면 경고가 사라진다) | ✅ 자동 | `test_stale_without_a_fetch_timestamp_says_so` |
| 다음 재시도까지의 **백오프**를 적는다(마지막 시도만 적으면 '곧 된다'로 읽힌다) | ✅ 자동 | `test_partial_states_the_backoff_not_just_the_last_attempt` |
| 시도 기록이 없는 소스도 **침묵하지 않는다** | ✅ 자동 | `test_a_missing_source_with_no_attempt_record_is_not_silent` |
| 제품이 내는 모든 '쓸 수 없음' 상태에 **자기 문구**가 있다(#24) | ✅ 자동 | `test_every_unusable_state_has_its_own_phrase` |
| 부제는 **본문을 만든 뒤** 조립된다 — 그 실행이 채운 캐시를 본다(#114) | ✅ 자동 | `test_the_note_is_built_after_the_body_not_before` |

⚠️ 회귀가 실제 결함 하나를 잡았다 — 첫 판의 `_tried_suffix` 가 **전 소스의 가장
최근 시도**를 적어, 上櫃 가 30분째 못 들어오는데 上市 기준으로 `0분 전` 이라는
거짓 안심을 냈다(#45 두 모집단). 빠진 소스를 말할 땐 **그 소스의** 기록을 적는다.

⚠️ 뮤테이션 13종 전부 발화(독립 리뷰가 첫 판에서 **6종 생존**을 실측했다 — 배선은 잡혔고 문구·계수 축이 뚫려 있었다). 그중 하나(`stale` 침묵)는 첫 시도가 `"" or (…)` 라
**아무것도 안 바꾼 no-op** 이었고 그 상태로 '생존' 처럼 보였다 — 통과·실패 어느
쪽이든 그 자리를 실제로 쳤는지 볼 것(#267·#384).

**못 보는 축**(#274): 이 문장은 **우리 맵에 대한 주장**까지다(#375) — "그 종목에
업종이 없다" 가 아니다. 맵 밖은 느린 yfinance 개별조회가 채우므로 실제로 몇 개가
비는지는 이 문장이 말하지 않는다(그건 `tw_enrich_probe ③` 이 센다). 그리고 부제는
`#live-sub` 라 표와 같이 갈아끼워지지만 **이 두 페이지는 `live_refresh.SLOW` 라
1시간 주기**이고 `isOpen()` 이 TW 를 평일 KST 10:00–14:40 으로 잡는다 — 장 밖에서는
사용자가 새로고침할 때까지 문장이 안 바뀐다(첫 판은 여기에 '30초 갱신' 이라고 적었다,
#55·#286). 그리고 `industry_cache_state()` 를 렌더당 1회 더 읽는다(웜 캐시 기준 순증
1회) — 값 단위 메모로 9.3ms → 1ms 대로 줄였지만 0 은 아니다(#116).
같은 화면의 `업종 분포` 줄(`highlow_render.ind_dist_line`)은 **여전히 모집단을 안
밝힌다** — 업종이 빈 행을 조용히 버리고 분모 없이 집계하므로 上櫃 가 빠진 날 그
분포는 上市 편향 표본이다(#45). 이 문장은 빈 칸의 사유만 말하고 그 집계는 손대지
않았다(독립 리뷰 2026-09-17 M7 — 미조치).

## ⑥ 한글명 계수는 갈래가 아니라 값으로 (2026-09-17 · 실수 #382)

VM 실측에서 무버 60종목이 전부 `티커 캐시가 풂 → …` 였는데 그중 11종목이
로마자(`KAI WEI TECHNOLOGY`·`Longzhong`·`U-CHEM` …)인데도 요약이 `한글 60 ·
영문 0` 이었다. 갈래는 '어느 관문이 풀었나'(= 어디를 고칠지)이고 계수는 '화면에
무엇이 보이나'라 한 축이 둘을 대신할 수 없다(#45·#34·#91b). #376 이 "통용
한글명이 없으면 영문" 퇴로를 연 직후라 그 규약이 얼마나 쓰이는지 아무도 못 봤다.

| 계약 | 상태 | 테스트 |
|---|---|---|
| 캐시가 풀어 준 로마자 값은 영문으로 센다 + 규약대로임을 말한다(#43) | ✅ 자동 | `test_latin_value_from_cache_counts_as_english_not_korean` |
| 캐시가 원문을 그대로 주면 '한자 잔존' 이고 ✅ 가 아니다(#54·#376b) | ✅ 자동 | `test_han_value_from_cache_is_counted_as_han_not_korean` |
| 혼합(한글+한자) 값은 **한자로** 세고 ✅ 를 막는다 + 처방이 프롬프트라고 말한다 | ✅ 자동 | `test_mixed_script_value_counts_as_han_and_blocks_the_pass` |
| 혼합은 한자의 부분집합 — 소계 합이 총계와 같다(#45) | ✅ 자동 | `test_mixed_count_is_a_subset_of_han_not_a_fourth_bucket` |
| 거부·대기·미시도 갈래는 value 가 정의상 한자다(전제 고정) | ✅ 자동 | `test_stuck_branches_always_carry_a_han_value` |
| ⚠️ 바로 아래에 ✅ 를 붙이지 않는다(#41) | ✅ 자동 | `test_pass_line_is_not_printed_under_a_warning` |
| 수상한 값 판정은 라벨이 아니라 **값**을 읽는다(#46·#19) | ✅ 자동 | `test_suspicious_values_read_the_value_not_the_label` |
| `name_rows_diag` 가 해소된 값을 싣는다(배선, #20) | ✅ 자동 | `test_rows_carry_the_resolved_value` |

⚠️ ✅ 를 막는 조건에 갈래(`stuck`)를 같이 걸었다가 **뮤테이션이 통과**해 지웠다
— 그 갈래들은 `not has_han(nm)` 검사를 먼저 지나므로 도달 불가였다(#291).
위 세 번째 줄이 그 **전제**(value 가 한자다)를 생산자로 태워 지킨다.
⚠️ 다만 전제는 거기까지다 — "그래서 계수만으로 ✅ 가 막힌다" 는 **한글을 먼저
세면 거짓**이었다(혼합 값이 '한글' 로 잡혀 `한자 잔존 0 · ✅`). 그래서 분류를
**한자 먼저**로 두고 그 순서 자체를 위 두 줄이 값으로 잰다(#91b).

**못 보는 축**(#274): 계수는 스크립트(한글/한자/그 밖)만 본다 — 값이 *맞는
회사명인지* 는 재지 않는다(그건 `suspicious_values` 가 모양으로만 거른다).

### DART 「투자유의안내」 미파싱 — 값 창·부분문자열 (2026-09-17, 실수 #385)
`tests/test_regression.py::TestDartInvestmentNoticeUnparsed20260917`

| 계약 | 상태 | 테스트 |
|---|---|---|
| generic 값 창이 긴 본문 행(`2. 내용`)을 **드랍하지 않는다** — 한 줄 길이는 종전대로 60자 | ✅ 자동 | `test_the_body_row_is_not_dropped_for_being_long` |
| 이미 구워진 1줄 카드에 **회수 경로**가 있다 + 줄이 줄면 교체 안 함(리뷰 H1) | ✅ 자동 | `test_a_baked_one_line_card_is_re_extracted` · `test_a_shorter_re_extraction_does_not_replace` |
| 시총 접두는 **단일 상수** — 미파싱 판정과 중복 방지가 같은 것을 본다(리뷰 M2) | ✅ 자동 | `test_the_mcap_prefixes_have_one_source` |
| 화면 경로 E2E — 배지·`df-mcap` 분류·시총 부착 셋을 렌더로(리뷰 H3) | ✅ 자동 | `TestDartCardFormats::test_dashboard_no_eq_prefix_and_mcap_attach` |
| 원문에서 뽑은 줄은 '시가총액' 을 품어도 **의미있는 파싱**이다 | ✅ 자동 | `test_a_parsed_line_mentioning_mcap_is_meaningful` |
| 우리가 붙인 보강 줄(`시가총액: … / 현재가: …`·`주요사업:`)은 여전히 빠진다(#155 생산부 모양) | ✅ 자동 | `test_the_enrichment_line_is_still_excluded` |
| 화면 경로 — detail 이 있으면 ⚠️미파싱 배지가 안 붙는다 | ✅ 자동 | `test_the_card_no_longer_shows_detail_and_the_badge_together` |
| 옛 부분문자열 리터럴이 두 파일에 재등장하지 않는다(#38 — **소스 검사**) | ✅ 자동 | `test_every_meaningful_filter_goes_through_the_one_predicate` |
| 옛 계약(보강 줄만 있으면 미파싱)은 지우지 않고 **다시 썼다**(#222) | ✅ 자동 | `TestDartFeedBackfill::test_meaningful_detail_gate` |

⚠️ 같은 부분문자열이 **세 곳**에서 같은 병이었다 — 미파싱 배지 · `df-mcap`
스타일(정당한 제목 줄이 리스트 뷰의 muted 시총 슬롯에 앉았다) · 시총 줄 중복
방지(그 카드에만 시총/현재가가 영영 안 붙는다). 가드는 두 파일에서 `"시가총액"
in`/`not in` 부분문자열 판정 자체를 금지한다(독스트링·주석은 걷어내고 본다, #59b).

**못 보는 축**(#274): 값 창 800·`max_lines` 8 이 *다른* 양식의 generic 추출을
어떻게 바꾸는지는 회귀 픽스처 범위에서만 잰다(실서버 전 양식 스윕은 없다).
독립 리뷰가 잰 **방향성**(레포 문자열 1,512건 코퍼스 — 생산 분포 아님): 창을
넓히면 generic 이 0건→≥1건이 되는 텍스트 64건(4.2%)이라 **'미파싱/파싱' 경계가
전 피드 규모로 이동**하고, 새로 생긴 줄 일부는 표 덤프의 오분할 라벨이다. 그리고
값이 **800자도 넘는** 행은 여전히 조용히 드랍된다(4000 으로 넓히면 +11행) —
드랍은 로그도 안 남긴다(#42a). `max_lines` 6→8 은 그 창이 밀어내던 꼬리 정보 행
(합성 스윕 46.1%)을 0% 로 되돌린 것이고, 대신 카드가 최대 2줄 길어진다.
그리고 티케이지애강 022220 「공개매수에관한의견표명서」(detail 0줄)는 이 fix 와
**다른 갈래**다 — 파서 갭인지 원문 미수신(`status=014`)인지는
`cd ~/stock && .venv/bin/python -m bot.dart_feed --why 티케이지애강` 이
답한다(#264·#265 — 조회 키는 **접수번호 또는 회사명**이지 종목코드가 아니다).

### 연계표 정합 가드 — 고아의 **출처**를 가른다 (2026-09-18, 실수 #386)
`trade/tests/test_reference_book.py::CatalogGuardTests`

| 계약 | 상태 | 테스트 |
|---|---|---|
| repo 큐레이션 CSV 키는 카탈로그에 전부 있다 — 운영 HOME 격리 후(#30·#294) | ✅ 자동 | `test_curation_keys_in_catalog` |
| `scan()` 이 고아를 repo/오버레이로 가르고 둘은 **배타·전수**(#45) — 수집기 E2E(#20) | ✅ 자동 | `test_scan_splits_orphans_by_source` |
| 큐레이션 CSV 를 못 읽으면 한쪽으로 분류하지 말고 **판정 불가**(#54·#291 발화 경로) | ✅ 자동 | `test_scan_marks_source_unknown_when_curation_csv_is_unreadable` |
| '반영' 적재분만 고아면 **연계표 rename 처방을 안 적는다**(#292 틀린 라벨) | ✅ 자동 | `test_message_overlay_orphans_do_not_blame_the_linkage_table` |
| 큐레이션 CSV 고아면 종전 처방(키 교정)만 적는다(#82 갈래마다 처방) | ✅ 자동 | `test_message_repo_orphans_ask_for_key_correction` |
| 출처 불명이면 머리줄에 **모르는 수를 안 적는다** | ✅ 자동 | `test_message_marks_unknown_source_instead_of_guessing` |
| 목록은 30개에서 자르고 **자른 수를 말한다** + 키를 escape 한다(규칙 7) | ✅ 자동 | `test_message_truncates_long_lists_and_says_how_many_it_cut` |

⚠️ 불릿 단언은 `_bullet()` 로 **그 한 줄만 잘라서** 잰다 — 메시지 전체에서 재면
머리줄(`reinforce 456품목(큐레이션 CSV 166 + …)`)·처방줄이 불릿 단언을 대신
만족시켜 뮤테이션이 통과한다(#55·#75, 독립 리뷰 실측 3종).

**못 보는 축**(#274): `_notify` 의 전송 실패 로그는 값으로 재지 않는다(curl 을
태우지 않는다). 그리고 출처 분류의 정확성은 **repo CSV 를 읽을 수 있을 때만**
참이다 — 못 읽으면 판정 불가로 빠지지, 오버레이 쪽으로 분류되지 않는다.

### 수주잔고 파서 — 첫 실물 라운드 (2026-09-18, 발췌가 실제로 일했다)
`tests/test_regression.py::TestBacklogRollingTable20260918`

발췌를 싣자 **첫 라운드에서 형태가 갈렸다** — 9건이 한 형태(4열 롤링)로 묶였고
나머지 7건은 원문을 더 봐야 한다(아래 ⚠️). 두 수의 합을 '전부' 라고 적지
않는다 — 보고서의 총계와 이 소계는 다른 모집단이다(#45). 픽스처는 VM 실측
발췌 그대로다(#155).

| 계약 | 상태 | 테스트 |
|---|---|---|
| 4열 롤링 표(`전기말·신규계약·매출인식·당반기말`)를 받는다 — 391710 실측 | ✅ 자동 | `test_rolling_four_column_table_is_parsed` |
| 항등식(기초+신규−인식=기말)이 **유일한 열 배정 가드**(#106) | ✅ 자동 | `test_a_rolling_row_that_fails_the_identity_is_refused` |
| 합계행이 있으면 그 행만 — 부문 행과 같이 더하면 두 배 | ✅ 자동 | `test_rolling_total_row_is_not_double_counted` |
| 합계행이 없으면 검산 통과 행의 기말을 **합한다** | ✅ 자동 | `test_rows_without_a_total_are_summed` |
| 4열 아닌 줄은 건너뛴다(안 그러면 파서가 통째로 죽고 조용히 미수집) | ✅ 자동 | `test_rows_that_are_not_four_columns_are_skipped` |
| 기말 ≤ 0 은 안 받는다 | ✅ 자동 | `test_a_non_positive_closing_balance_is_refused` |
| 인식 열이 헤더에 없으면 안 집는다(#57·#76) | ✅ 자동 | `test_a_table_without_an_opening_column_is_not_taken` |
| **시작 열**이 없으면 안 집는다 — 머리는 3열인데 행이 4값인 표(= 엉뚱한 표를 읽는 중) | ✅ 자동 | `TestBacklogReviewFollowups20260918::test_rolling_table_requires_an_opening_column` |
| 원천이 **빈 표**(전부 `-`)를 내면 파서 개선 여지가 아니다(#93·#111) | ✅ 자동 | `test_an_empty_backlog_table_is_not_a_parser_gap` |
| 값이 있는 표는 여전히 개선 여지다 — 반대 증거(#25·#146) | ✅ 자동 | `test_a_table_with_numbers_is_still_a_parser_gap` |
| 새 형식을 더해도 옛 형식이 안 깨진다(#59·#80 선택기 순서) | ✅ 자동 | `test_existing_formats_still_parse` |

⚠️ **표본은 갈래마다 1건이다.** 9건을 한 형태로 묶은 건 발췌 하나의 근거이고,
나머지 8건이 같은 형태인지는 다음 보고서가 말한다 — 표본 하나로 "갈래를 다
고쳤다" 고 말하지 않는다(#111·#165).

⚠️ 남은 7건은 **원문을 더 봐야 한다**: 000670(영풍) 4건은 `수주총액·기납품액·
수주잔고` 각각에 수량/금액 2단 헤더가 붙은 6열 표이고 잔고가 **음수**다(실측
245,858 − 264,255 = −18,396). 078340·144960 3건은 발췌에 `매출실적` 만
보여 원천 부재일 수 있다. 결정적인 `합 계` 행이 발췌 창 밖이라 `_EXCERPT_CAP`
을 600 으로 넓혔다(#156·#350 자르는 자리가 다음 결정을 가리면 안 된다).

### 수주잔고 격주 보고서 — **원문 발췌**를 싣는다 (2026-09-18)
`tests/test_regression.py::TestBacklogMissExcerpt20260918`

2026-09-18 보고서가 `형식미지원 18건` + 관문 히스토그램만 주고 "이 목록을
Claude 에게 그대로 붙여넣으면 파서를 확장합니다" 라고 적었다. 그런데 **같은
보고서**가 범위(#105)·관문(#107)·어휘(#109)·창(#275) 넷을 연달아 오진하게
만든 이유가 '원문이 없어서' 이고, #111 은 "낮은 커버리지를 보면 파서를 더
짜기 전에 **표본 원문부터** 볼 것" 으로 끝난다. `backlog_excerpt` 는 이미
미스 시점에 계산되는데 `_log_miss` 가 그걸 버려, 보고서를 받을 때마다
운영자가 `--ticker` 를 종목 수만큼 돌려야 했다(§Automation-first).

| 계약 | 상태 | 테스트 |
|---|---|---|
| `_log_miss` 가 발췌를 `ex` 로 남긴다 — 상한은 있되 헤더를 안 자른다(#156·#350) | ✅ 자동 | `test_log_miss_persists_the_excerpt` |
| 필드를 더해도 같은 미스가 **두 줄로 안 쌓인다** — 신원은 필드로(#45) | ✅ 자동 | `test_adding_the_excerpt_does_not_double_count_an_existing_miss` |
| 파서를 고친 뒤 재조회하면 **새 관측이 옛 발췌를 대체**하고, 사유가 다르면 따로 남는다(#18) | ✅ 자동 | `test_a_reparsed_miss_replaces_the_stale_excerpt` |
| `backlog_probe` 가 계산한 발췌를 **기록에 넘긴다**(#20 배선) | ✅ 자동 | `test_probe_hands_the_excerpt_to_the_log` |
| 보고서가 갈래마다 1건을 싣고 `<`/`>`/`&` 를 escape · 발췌 없는 갈래는 **블록이 없다** · 앞 200자만 싣고 그 사실을 말한다 | ✅ 자동 | `test_report_shows_one_excerpt_per_kind_and_escapes_it` |
| 상세 히스토그램 줄도 escape 한다 — 한 메시지에서 한쪽만 raw 면 `<` 하나에 보고서가 통째로 안 간다(규칙 7·#38) | ✅ 자동 | `test_detail_histogram_is_escaped_too` |
| 발췌 없는 줄은 **사유별로 세어** 말하고(원인 단정 금지, #82·#165) 0 이면 침묵(#25·#260) | ✅ 자동 | `test_report_says_how_many_rows_have_no_excerpt` |
| 예산은 **보낼 메시지 전체**(머리말·생략줄·꼬리말 포함)를 잰다 | ✅ 자동 | `test_budget_counts_the_whole_message_it_will_send` |
| 갈래 **개수로는 안 자른다** — 예산이 남으면 전부 싣는다(#45) | ✅ 자동 | `test_report_does_not_cap_kinds_when_the_budget_allows` |
| 예산이 자른 갈래 수를 사실대로 말한다(#45) | ✅ 자동 | `test_report_stays_within_the_telegram_limit` |
| 발췌 블록이 **기록 날짜**(KST 명시계산, 규칙 10a)를 적는다 — 옛 관측인지 구별(#43·#114) | ✅ 자동 | `test_excerpt_block_says_when_it_was_recorded` |
| 원장은 tmp+`os.replace` 로 갈아끼운다 — truncate 쓰기는 읽는 쪽에 찢긴 파일을 준다(#379·#384) | ✅ 자동 | `test_ledger_is_replaced_atomically` |
| 인쇄되는 명령은 **그대로 붙여넣어 돈다**(#278) + `&&` escape(규칙 7) | ✅ 자동 | `test_printed_commands_are_runnable_as_is` |
| 공개 선택기가 묘비를 안 세고, 길이는 UTF-16 으로 잰다 | ✅ 자동 | `test_public_selectors_skip_tombstones_and_count_utf16` |
| CLI 가 보고서와 **같은 선택기**로 같은 발췌를 **전부**, 큰 갈래부터 찍는다(#38) | ✅ 자동 | `test_cli_prints_the_same_excerpts_the_report_shows` |
| `--refill` 이 발췌 없는 줄만, **신원으로 중복 없이** 고른다(#61) | ✅ 자동 | `test_refill_targets_are_deduped_and_exclude_rows_that_have_one` |
| 되메워 **값이 나오면 그 줄을 지운다** — 안 지우면 '막힌 조회 N건' 이 영원히 부푼다(#45) | ✅ 자동 | `test_drop_miss_removes_only_that_row` · `test_refill_fills_excerpts_and_drops_resolved_rows` |
| 상한으로 자른 사실·키 없음(rc=1)을 말한다(#45·#54·#82) | ✅ 자동 | `test_refill_says_what_it_did_not_do` |
| `시계열이상` 사유는 **단일 출처**라 되메우기가 그 신호를 안 지운다(#38) | ✅ 자동 | `test_series_anomaly_reason_has_one_source` |
| 모든 경로가 **코드 지문**을 먼저 찍고, 모르는 플래그는 거절한다(rc=2) | ✅ 자동 | `test_cli_says_which_build_it_is_and_rejects_unknown_flags` |
| 지문이 **출력을 만드는 두 파일**을 덮고 소스가 바뀌면 값이 바뀐다(#364·#286) | ✅ 자동 | `test_build_fingerprint_covers_the_sources_that_make_the_output` |
| `make test` 가 **운영 미스 원장**을 안 건드린다 — 2026-09-27 부터 목록이 아니라 HOME 격리 + 실제 홈 쓰기 가드(실수 #421 · #30·#312·#344) | ✅ 자동 | `test_production_disk_caches_are_redirected` · `tests/test_home_isolation_20260927.py` |
| 되메우기는 **원문을 읽었을 때만** 옛 줄을 지운다 — 조회 실패·원문 미수신은 보존 | ✅ 자동 | `test_refill_keeps_the_old_row_when_it_could_not_read_the_document` |
| 되메우기가 **캐시를 우회**한다(#35) — 캐시 히트면 새 줄이 안 써진다 | ✅ 자동 | `test_refill_bypasses_the_parse_cache` |
| 원문 없는 줄은 **뒤로 밀고 따로 센다**(상한 선점 금지, #171) | ✅ 자동 | `test_refill_puts_rows_without_a_document_last_and_counts_them_apart` |
| 상한은 **문구가 아니라 호출 수**로 지켜진다(#313·#66) | ✅ 자동 | `test_refill_cap_is_enforced_by_behaviour_not_just_the_wording` |
| `--refill <비정수·음수·0>` 을 갈래로 거절(#82·#132) | ✅ 자동 | `test_refill_rejects_a_bad_cap_and_says_why` |
| 아는 플래그인데 **인자가 모자라도** 거절 — 옛 판은 조용히 요약을 찍었다 | ✅ 자동 | `test_known_flags_with_missing_arguments_are_rejected` |
| 되메울 게 없으면 **왜 없는지**(옛 어휘) 말한다(#38·#82) | ✅ 자동 | `test_refill_says_when_only_legacy_rows_remain` |
| 발췌가 **하나도 없어도** 메시지가 한도 안이고 줄인 사실을 말한다 | ✅ 자동 | `test_report_fits_even_when_no_excerpt_exists` |

⚠️ 2026-09-18 독립 리뷰가 잡은 두 축이 여기 들어 있다. (a) 옛 판은 갈래를
`_EX_SAMPLE_N=6` 으로 **조용히** 잘랐다 — 실측 10갈래 → 6개 표시, 생략 문구
없음, 메시지는 1294/4096 으로 여유 만만이었다. 갈래가 6을 넘는 건 예외가
아니라 기본값이다(`_far_msg` 가 캡션 원문과 `{gap}자` 를 detail 에 박는다).
(b) 예산을 따로 계산해 두면 그 식의 피연산자(머리말)를 빼는 변형이 안 잡히고
실제로 **4,106 u16** 가 나갔다 — 이제 `trial` 이 보낼 메시지 전체를 재고,
테스트는 4096 이 아니라 **`_DM_LIMIT`** 으로 재며 잘린 뒤 남는 여유가 한
블록보다 작은지까지 본다(안 그러면 40~90 u16 과소평가가 슬랙에 흡수된다).

⚠️ `html.escape` 는 기본이 `quote=True` 라 `'` → `&#x27;`(**6배**)다. 최악
픽스처는 `<`(4배)가 아니라 따옴표다.

⚠️ CLI 계약은 **출력으로** 잰다 — 호출 여부(AST)로만 재면 `if False:` 로
게이트만 끄는 변형이 통과한다(#141, 실측 SURVIVED 1건 → 출력 단언으로 교체).
정렬 계약도 **크기 순서와 이름 순서가 어긋나는** 픽스처여야 발화한다(#91c).

⚠️ 뮤테이션이 문법을 깨면 전 테스트가 빨간불이라 '잡힘' 처럼 보인다 —
실측 1건(`sorted(...)` 앵커가 `):` 를 삼켰다). 통과·실패 어느 쪽이든 그
자리를 실제로 쳤는지 볼 것(#267).

⚠️ 2026-09-18 실측 — 배포 **전에** `--refill` 을 안내했더니 VM 의 옛
체크아웃이 그 플래그를 무시하고 `summarize()` 로 떨어져, 출력이 옛 판과 한
글자도 다르지 않았다(#371 "진단 도구를 심어 놓고 돌려 달라고 말하려면 그게
VM 에 도달하는 경로가 있는지부터 답할 것" 의 재발). 그래서 모든 경로가
**코드 지문**을 먼저 찍고 모르는 플래그는 rc=2 로 거절한다 — 옛 판에는 배너
자체가 없으므로 그 부재가 곧 신호다(#11·#364).

⚠️ `--refill` 은 이 스크립트의 **유일한 쓰기 경로**다(원장에 발췌를 되메운다)
— 모듈 독스트링의 "읽기 전용" 을 전체에 대한 주장으로 두면 거짓이 된다(#55·#286).
발췌 없는 줄은 그 종목·분기를 누군가 다시 열 때까지 영원히 근거가 없고 격주
보고서는 2주에 한 번이므로, 운영자가 한 번에 되메울 수 있어야 한다
(§Automation-first). 사유가 달라지면 옛 줄은 **방금 다시 재서 반증된 관측**
이므로 지운다.

⚠️⚠️ 2026-09-18 **2차 독립 리뷰가 배포를 막았다**(Blocking 1). 첫 판의
`--refill` 은 "사유가 달라졌으면 옛 줄을 지운다" 였는데, `backlog_probe` 는
자기 예외를 삼켜 `오류:…` 를 돌려주고(그 경로에선 새 줄이 **안** 써진다)
DART 일일한도는 예외 없이 빈 문서를 준다. 그래서 장애 한 번이 게이트 분류를
지웠다 — 실측 원장 3줄 → **0줄**, 화면은 그동안 "되메움 3건 · 이제 발췌를 볼
수 있다". 이제 프로브가 `doc_len` 으로 "이번에 읽었나" 를 싣고, 읽었을 때만
옛 줄이 물러난다. 갈래는 되메움 / 원문 여전히 없음 / 조회 실패 셋으로 나뉜다.

⚠️ 2026-09-18 배포전 스모크가 잡은 것 — `make test` 가 `backlog_probe` 를
태우면서 운영 원장(`~/.tradingagents/backlog_misses.jsonl`)에 **가짜 티커**를
남기고 있었다(`X`·`005930` 이 픽스처 본문 "수주잔고 없음" 과 함께). 그 원장이
곧 격주 DM 이라 운영자는 그걸 진짜 미스로 읽고 없는 버그를 쫓는다 — 발췌를
싣게 된 이번 변경이 그 오염을 '파서를 고칠 유일한 근거' 로 **승격**시켜 더
나빠졌다. 루트 `conftest.py` 의 import 시점 리다이렉트에 한 줄 더했다(함수
스코프 fixture 로는 daemon 스레드·`pytest bot/tests` 프로세스를 못 덮는다).

**못 보는 축**(#274): 발췌 **내용이 파서를 고치기에 충분한가**는 기계가
못 잰다 — 창(앞 120 + 뒤 240)이 헤더를 담는지는 실제 원문에서만 확인된다.
원자 교체 단언은 **구조**만 재지 동시 쓰기의 read-modify-write 유실(선재)은
재지 않는다. 그리고 발췌가 없는 갈래는 둘이다 — `형식미지원` 류는 발췌
도입 전에 쌓인 줄이라 그 종목·분기를 **다시 조회할 때**(24h 캐시 만료 후)
붙지만, `시계열이상`(`quarterly_infographic` 이 조립된 시계열만 보고 남긴다)은
**원문 없이** 기록되므로 영원히 없다. 그래서 문구가 원인을 단정하지 않고
사유를 이름으로 센다(#55·#82·#165).

### 거래량 상위·급등급락 — 허용값 키 귀속 · 사유 채널 (2026-09-18)
`tests/test_regression.py::TestSortKeyAttribution20260918` ·
`TestFieldErrorsKeepEveryMessage20260918` · `TestVolumeLearnFailBranches20260918` ·
`TestMoversPageStatesTheReason20260918`

| 계약 | 상태 | 테스트 |
|---|---|---|
| 남의 키(`dividendSortType`)에 붙은 목록을 `sortType` 으로 배우지 않는다(#34) | ✅ 자동 | `test_other_keys_list_is_not_learned_as_ours` |
| 옛 봉투(키가 구간 **안**)도 여전히 읽힌다 — 키 귀속이 테마 보드 경로를 죽였다(#73) | ✅ 자동 | `test_old_bracket_envelope_still_resolves_for_the_key` |
| 키 매칭은 **토큰 경계** — 접두 형제(`sort` ⊂ `sortType`)로 태운다(#46·#91b) | ✅ 자동 | `test_key_match_is_token_bounded_not_substring` |
| `fieldErrors[key]` 의 **모든** 사유를 남기고 열거를 앞세운다(#156·#350) | ✅ 자동 | `TestFieldErrorsKeepEveryMessage20260918` 5건 |
| 학습 실패 사유가 갈래 넷을 **이름으로** 말한다(#82) | ✅ 자동 | `TestVolumeLearnFailBranches20260918` 4건 |
| 배선 — 학습이 남의 키 값을 후보로 **불러 보지 않는다**(#20) | ✅ 자동 | `test_learner_does_not_send_another_keys_values` |
| 급등·급락 빈 화면이 일시정지·HTTP·구조변경을 **갈래로** 적는다(#43·#82) | ✅ 자동 | `TestMoversPageStatesTheReason20260918` 3건 |
| 사유는 HTML escape 를 거친다(규칙 7) | ✅ 자동 | `test_reason_is_escaped` |
| **부분 수신은 실패가 아니다** — 2쪽에서 끊겨도 사유를 안 싣는다(#25·#260) | ✅ 자동 | `test_partial_page_is_not_reported_as_failure` |
| 사유가 여럿이면 **가장 행동 가능한** 것을 싣는다(#275) | ✅ 자동 | `test_movers_reason_prefers_the_actionable_one` |
| 성공 실행엔 사유가 안 실린다(반대 증거, #25) | ✅ 자동 | `test_success_carries_no_reason` |
| 사유 **접두**(`… — 원천: `) 뒤의 첫 키도 구간 머리다 — 아니면 지목한 키를 '안 했다'고 말한다(#292) | ✅ 자동 | `test_the_first_key_head_survives_the_reason_prefix` |
| 배선 — 학습 실패 문구가 **리터럴 갈래**를 말한다(부재가 아니라, #82·#20) | ✅ 자동 | `test_volume_learner_names_the_literal_branch_not_absence` |

⚠️ 토큰 경계 가드는 **두 번 뮤테이션을 통과했다** — `dividendSortType` 은
대문자 `S` 라 부분문자열로 바꿔도 `sortType` 과 안 겹치고, 구간 **머리**로만
재는 픽스처는 본문 매칭 경로를 아예 안 탄다. 접두가 같은 형제(`sort`)와 키가
구간 안에 있는 옛 봉투, 둘 다 있어야 발화한다(#91c).

⚠️ 그리고 **손으로 적은 사유 픽스처 열둘이 전부 눈이 멀어 있었다** — 제품의
사유는 `http_reason` 이 앞에 `원천이 HTTP 400 — 원천: ` 을 붙여 만드는데,
구간 분해가 `·`·문두만 경계로 봐서 그 **첫 키**를 통째로 놓쳤다. 옛 봉투는
허용값이 0종이 되고(테마 커버리지 계약 5건이 빨간불로 잡았다) 새 봉투는
원천이 지목한 키를 "지목하지 않았습니다" 라고 말했다. 사유 픽스처는 **그
접두를 붙이는 함수를 태워** 만들 것(#155·#20).


#### 독립 리뷰 후속 (2026-09-18, 같은 날 2차)
`tests/test_regression.py::TestReasonChannelFollowups20260918` ·
`TestBacklogReviewFollowups20260918`

리뷰가 뮤테이션 38종 중 **13종 생존**을 실측했다 — 값은 흐르는데 그 값을 쓰는
자리(화면 문구·폴백 라벨·프로브 인자)를 아무도 안 잰 형태다(#20·#291).

| 계약 | 상태 | 테스트 |
|---|---|---|
| 사유가 **통째로** 잘리면 '우리가 잘랐다' 로 말한다 — 원천 탓 금지(#54·#165) | ✅ 자동 | `test_a_fully_truncated_reason_is_blamed_on_us_not_the_source` |
| 온전한 사유엔 '잘렸다' 를 안 붙인다(반대 증거, #25·#260) | ✅ 자동 | `test_an_intact_reason_is_not_called_truncated` |
| 같은 키가 두 번 오면 **이어 붙인다** — 목록이 실린 뒤엣것을 버리지 않는다(#45) | ✅ 자동 | `test_the_same_key_twice_keeps_the_segment_that_has_the_list` |
| `isSuccess=false` 는 원천이 적어 보낸 문구를 그대로 싣는다(#325) | ✅ 자동 | `test_isSuccess_false_carries_the_sources_own_wording` |
| 비-dict 응답은 **계약 변경**으로 이름 붙인다(#82) | ✅ 자동 | `test_a_non_dict_response_is_named_as_a_contract_change` |
| 행을 받았는데 전부 걸러지면 **우리 필터**를 지목한다 — 0건과 다른 갈래(#82·#292) | ✅ 자동 | `test_all_rows_filtered_out_points_at_our_filter_not_the_source` · `test_zero_rows_from_the_source_is_named_separately` |
| 저장분 폴백이 **왜** 낡았는지 같이 적는다(#43·#306) | ✅ 자동 | `test_stale_fallback_still_states_why_it_is_stale` |
| 렌더 경로 예외 문구도 마스킹을 거친다(§Secrets) | ✅ 자동 | `test_render_path_exception_is_masked` |
| 리터럴 갈래 문구가 **반대 증거**를 같이 적는다 — 같은 주소가 다른 값으로는 행을 준다(#165·#292) | ✅ 자동 | `test_the_literal_branch_states_the_counter_evidence` |
| 프로브가 **우리 키로** 허용값을 읽는다 — 남의 목록을 후보로 적지 않는다(#35·#352) | ✅ 자동 | `test_probe_reads_the_allowed_values_with_our_key` · `test_probe_venue_section_attributes_the_list_to_the_probed_key` |
| 각주 붙은 합계행(`합 계 (*) - 10,000 …`)은 여전히 **파서 갭**이다(#93·#111) | ✅ 자동 | `test_a_total_row_with_footnote_and_dashes_is_still_a_parser_gap` |
| 미공시류로 재분류되면 **이미 쌓인 개선 여지 줄**을 지운다(§Automation-first) | ✅ 자동 | `test_reclassifying_to_undisclosed_clears_the_old_fixable_line` |
| 그 정리는 신원(종목·연도·보고서)으로만 — 남의 줄을 안 지운다(#45) | ✅ 자동 | `test_reclassification_does_not_touch_other_tickers_or_quarters` |
| 롤링 검산은 **형제 항등식**을 그대로 부른다 — 괄호 음수 인식을 받는다(#38) | ✅ 자동 | `test_rolling_check_accepts_parenthesised_negative_recognition` |
| 발췌 창이 `합 계` 행에 닿는다 — 리터럴이 아니라 동작으로(#19·#156) | ✅ 자동 | `test_excerpt_window_reaches_the_total_row` |

⚠️ **픽스처를 두 번 고쳐야 발화한 가드가 둘이다**(#91c): 시작 열 요구는 행이
3값이면 `_roll_ok` 의 `len == 4` 가 대신 막아 '머리 3열 · 행 4값' 픽스처가
필요했고, 프로브 키 귀속은 **키를 아무도 안 지목한** 봉투에선 `key=` 가
무의미해 다른 키를 지목하는 봉투가 필요했다.

**못 보는 축**(#274): (a) `expected_literal` 의 파이프 목록 가드는 유일한
호출부(`learn_fail_reason`)가 `allowed_values` 가 이미 `()` 를 낸 뒤에만 도는
탓에 **발화 경로가 없다** — 방어용으로만 남긴다(#291·#373). (b) 키 귀속은
`k: v` 부분이 하나라도 있으면 **귀속 없는 열거를 버린다** — 원천이 키 이름을
안 적기 시작하면 테마 프로브가 조용히 0종이 된다(의도한 #32 맞교환이고
`learn_fail_reason` 이 그 사실을 말하지만, 그게 이 축의 한계다). (c)
`size_cap_from` 의 `_LE_RE` 창(200자)은 열거를 앞세운 뒤 긴 사유가 앞에 오면
상한을 못 읽는다 — 오늘 봉투는 필드당 사유가 하나라 잠복이다. (d)
`_parse_rolling` 은 `_balance_matches` 의 **수주 문맥 게이트**(#109)를 안 거치고
`_parse_xbrl` 보다 먼저 시도된다 — 신원·단위·헤더 3토큰을 다 요구하지만 우선순위
변경의 표본은 하나다.

**못 보는 축**(#274): (a) 한 구간이 우리 키와 남의 키를 **함께** 담고 그
구간에 남의 목록만 있으면 `_key_scope` 는 못 가른다 — 실측 봉투 둘은 그
모양이 아니다. (b) 거래량 보드가 **왜** 그 봉투를 받게 됐는지(원천 스키마가
유니온으로 바뀌었나 · `fieldErrors` 둘째 사유를 우리가 버렸나)는 아직 재지
못했다. 두 fix 가 어느 쪽이든 다음 VM 실행이 사유로 답한다(#82·#165). (c) 사유
채널은 **급등·급락에만** 배선했다 — 52주 신고저·상한가 보드는 여전히
`_get_stocks`(값만)를 쓰므로 빈 화면이 갈래를 말하지 않는다.

### 정리매매 뱃지 — 랭킹 보드가 "왜 ±30% 밖인가"에 답한다 (2026-09-19)

사용자 질문: "코스나인이나, 원풍물산 코다코같은건 맞는거야? 이거 정리매매
종목이야? 30% 가 상하한룰로 알고 있는데." 화면은 `1원 · -50.00%` 만 적고
있었다 — 값은 KRX 가 준 그대로라 행마다 산수도 맞고(#33) 값이 다 '있어서'
어떤 감사도 안 걸렸는데(#96), 화면이 답을 못 해 사용자가 물어야 알았다(#43).

원천은 **새로 찾지 않았다**. 이 레포가 볼린저 유니버스용으로 이미 받는 KIS
마스터(공개 zip·인증 불필요)의 컬럼 목록에 `정리매매`·`거래정지`·`관리종목`
이 들어 있었고 `_kis_master_rows` 가 그 여섯 칸만 남기고 버리고 있었다 —
"이미 부르는 호출이 무엇을 더 주나"(#150·§작업 원칙)를 먼저 물은 자리다.

| 축 | 테스트 | 왜 |
|---|---|---|
| 책마다 다른 컬럼명 | `test_master_carries_the_risk_columns_for_both_books` | KOSPI `정리매매` ↔ KOSDAQ `정리매매 여부` — 한쪽만 맞으면 그 시장이 영영 뱃지를 못 받는다(#27·#34) |
| 덧붙인 키 | `test_existing_callers_are_untouched` | `risk_raw` 는 추가다 — 유니버스 빌드가 바뀌면 안 된다 |
| 독스트링 ↔ 코드 | `test_field_slice_raises_value_error_not_key_error` | `list.index` 는 ValueError 인데 독스트링이 오래 KeyError 라 적고 있었다(#55) |
| 드리프트를 말한다 | `test_a_missing_risk_column_is_counted_not_silent` | 조용히 빠지면 뱃지가 영영 안 붙는데 아무도 모른다(#43·#54) |
| 3-상태 | `test_parse_flag_is_three_state` · `test_unknown_encoding_is_counted_with_a_raw_sample` | 인코딩을 **재지 않았다** — 모름을 False 로 접으면 '정상'과 구별되지 않는다(#54·#82·#165) |
| 반쪽 금지 | `test_a_half_map_is_never_baked` · `test_zero_rows_is_not_a_clean_map` | 코스닥 zip 만 실패한 맵을 구우면 12시간 동안 뱃지가 없다(#280·#384) |
| 배선(값으로) | `test_the_badge_reaches_the_rendered_row` · `test_both_boards_the_user_named_get_it` | 순수 함수만 재면 배선을 떼는 변형을 못 잡는다(#20) |
| 안 그리는 것 | `test_unknown_is_never_drawn_as_a_badge` · `test_only_the_key_that_waives_the_price_limit_is_badged` | 모름을 '정리매매'라 적으면 거짓말이고(#165), 관리종목·거래정지는 ±30% 를 면제하지 않는다(#25·#260) |
| 범례 | `test_the_legend_appears_only_when_a_badge_was_drawn` · `..._age_label_reads_as_a_time_not_a_blank` | 늘 있는 각주는 아무것도 안 재는 것과 같다(#25·#260) |
| 비용 | `test_non_kr_boards_never_pay_for_the_lookup` · `test_the_lookup_is_once_per_panel_not_per_row` | 행마다 부르면 30행이면 캐시를 30번 읽는다(#113·#61) |
| 렌더-세이프 | `test_render_path_never_downloads` · `test_a_cold_cache_kicks_the_background_warm` | 콜드면 zip 2개 × 30초 상한이다 — 렌더가 기다리면 화면 블록(#116·#312) |
| 워밍 | `test_the_warm_dedup_is_per_source_not_global` · `..._never_parks_the_source_forever` | `start()` 가 던지면 그 원천이 영구 정지한다(#371) |
| 파손 내성 | `test_a_torn_or_junk_cache_never_raises` | 한 바이트가 보드 셋을 비운 적이 있다(#331) |
| 표면 | `test_badge_css_travels_with_the_panel` · `test_the_badge_passes_aa_in_both_themes` | 페이지 번들의 `.sm-note` 를 빌리면 그 번들을 안 쓰는 보드에서 미정의(#273). 채움형은 다크 3.68:1 로 AA 미달(#355) |
| CLI | `test_run_hint_includes_cd` · `test_the_cli_dispatches_why` | 광고한 CLI 가 죽은 채 배포될 수 있다(#252·#278·#351) |

뮤테이션 14종 전부 잡힘(0 통과) — 복원은 백업 파일 + md5 대조(#358).

**못 보는 축**(#274): (a) **플래그 값의 인코딩을 재지 않았다** — 샌드박스에서
KIS 마스터에 도달할 수 없다. Y/N·0/1 을 둘 다 받고 그 밖은 '모름'으로 세어
`--why` 가 표본과 함께 말한다. 첫 VM 실행이 이 가정을 스스로 반증한다(#82·#165).
(b) **이 세 종목이 실제로 정리매매인지도 재지 않았다** — 같은 이유다. 뱃지는
KIS 가 그렇다고 말할 때만 뜬다. (c) 뱃지는 `stock_panel` 안에서 붙으므로
`_RISK_SOURCES` 에 원천이 있는 시장의 **모든** 보드(52주·장전장후·NXT 포함)에
같이 나간다 — 사용자가 짚은 둘만 고르려면 게이트를 **더** 넣어야 해서
그러지 않았다(§UNIVERSAL). (d) 뱃지 키는 정리매매 하나다. `거래정지`·
`관리종목` 은 같은 파싱에서 공짜로 와 맵에는 실리지만 그리지 않는다 —
그 둘은 ±30% 를 면제하지 않으므로 사용자가 물은 질문의 답이 아니다.

#### 독립 리뷰가 배포 전에 잡은 것 (2026-09-19 · 5건 · 전부 실행으로 재현)

| # | 무엇이 | 왜 나쁜가 | 고친 뒤 축 |
|---|---|---|---|
| F1 | `why()` 의 ② '원천' 이 12시간 캐시에 걸려 **캐시를 원천이라 불렀다**(원천 호출 0, rc=0) | ① 과 ② 가 같은 것을 읽으면 대조군이 성립하지 않는다 — 바로 #392 가 고친 그 병을 내 진단이 그대로 냈다(#143) | `snapshot(force=True)` · `test_the_probe_source_section_actually_hits_the_source` |
| F2 | `_collect` 이 성공 경로에서 원천 note 를 버려 **'상태 컬럼 미발견' 이 어디에도 안 닿았다** | KIS 가 컬럼명을 바꾸면 빈 맵이 12시간 구워지고 화면은 '오늘 해당 종목 없음' 이라고 거짓을 말한다(#43·#54) | `test_a_column_rename_is_never_read_as_zero_stocks` |
| F3 | 실패에 **도장을 안 남겨** 렌더마다 KIS zip 2개를 다시 받았다(실측 5렌더 = 10다운로드) | `/highlow` 는 `no-cache` + 30초 폴링이다 — 원천이 죽은 하루가 곧 연속 다운로드 루프(#116·#303·#384) | 지수 백오프 15분→6시간 · `test_a_dead_source_backs_off_instead_of_looping` · `test_backoff_grows_and_is_capped` |
| F4 | 원천 불가가 '해당 종목 없음' 과 **글자 하나 안 다르게** 보였다 | 이 기능이 없애려던 그 침묵이 그대로 돌아온다(#43·#45) | `snapshot.state` 를 렌더까지 · `test_an_unavailable_source_is_never_silent` |
| F5 | 킥이 `_fetching_pages` 에서만 막혀 다른 KR 렌더 테스트가 daemon 을 띄웠다 | 형제의 `_cache_write` 패치 안에 착지하면 **단독 green / 전체 red**(#30·#128·#312) | 픽스처(`_cache`)가 구조로 막는다 · `test_the_fixture_blocks_the_background_kick` |

뮤테이션 F1~F5 + 백오프·낡은 맵까지 11종 전부 잡힘(0 통과).

**여기서 새로 못 보는 축**(#274): (e) F5 의 경합은 **결정적으로 재현할 수
없다** — 스레드가 형제 테스트의 패치 창 안에 착지해야 터진다. 그래서 축이
구조 검사(픽스처가 킥을 막는가) 하나뿐이고, 그게 이 가드의 한계다.
(f) 백오프 간격이 **적절한지**는 재지 않았다 — "원천이 오래 죽으면 하루 몇
번인가"를 세어 정한 값(6시간 상한 → 하루 8~9회)이지 실측이 아니다(#384 와
같은 근거). (g) `stale` 을 계속 서빙하는 상한이 없다 — 원천이 며칠 죽으면
며칠 된 플래그를 뱃지로 그린다. 상장 상태는 하루 단위로 바뀌므로 낡은 값이
빈 값보다 낫다는 판단이고(#41), 며칠이 지나면 잘못된 뱃지가 될 수 있다.

#### 첫 VM 실측이 답한 것과, 그 출력이 못 답한 것 (2026-09-19)

배포 직후 `bot.kr_stock_flags --why` VM 실측:

```
② 원천 — ✅ 3,940종목 · 플래그 있는 종목 220 · kospi 2,583행 · kosdaq 1,823행
③ 정리매매 — ✅ 8종목: 006380, 008290, 046070, 082660, 084180, 121850, 465320, 472220
④ 모름 — ✅ 0건(전 행이 Y/N 또는 0/1 로 읽혔습니다)
```

**재지 않고 3-상태로 둔 것이 실측으로 닫혔다** — 인코딩은 Y/N 또는 0/1 이고
모름 0건이다(#165 재지 않은 것을 단정하지 않은 것이 옳았고, #82 갈래를 남겨
둔 덕에 한 번에 확인됐다).

**그런데 그 출력으로는 사용자 질문에 답이 안 된다.** ③ 이 **코드만** 찍어서
"008290 이 원풍물산 맞나"를 사용자가 따로 찾아야 했다. `_kis_master_rows` 는
이름을 **이미 주는데** 진단이 버리고 있었다 — F2(원천 note 버림)와 같은
자리이고 #123·#129·#189·#228·#292 에 이은 계열이다. 그리고 `플래그 있는
종목 220` 은 정리매매·거래정지·관리종목을 한 수로 뭉갠 것이라 무엇이 몇인지
알 수 없었다(#45).

⚠️ 레포로는 코드↔이름을 풀 수 없다 — 그 코드들이 나오는 곳은 **내가 쓴
테스트 픽스처와 독스트링뿐**이다. 내 가정을 내가 되읽는 것이라 근거가 아니다
(#19 소스 문자열로 자기 값을 축복하는 것 · #66).

| 축 | 테스트 |
|---|---|
| ③ 이 코드와 이름을 같은 줄에 · ② 가 갈래별로 센다 | `test_the_probe_names_the_stocks_it_lists` |
| 코드가 회사명인 척하지 않는다(`(이름 미확보)`) | `test_a_name_we_could_not_get_is_never_invented` |
| 모름은 소계에 안 들어가되 **사실은 말한다** | `test_unreadable_rows_are_never_counted_as_confirmed` |
| 소계 합 ≠ 총계(한 종목이 여러 갈래) — 그 차이를 화면이 말한다 | `test_overlapping_flags_are_reconciled_on_screen` |
| `names` 키는 **네 경로 모두** 싣는다(독스트링 계약) | `test_every_path_carries_the_names_key` |
| 이름은 **진단 전용** — 캐시에 안 굽는다(스키마 불변 → 배포가 12시간 무효화를 유발하지 않는다) | `test_names_are_diagnostic_only_and_never_baked` |

##### 두 번째 독립 리뷰가 또 6건을 잡았다 (2026-09-19)

첫 판의 "뮤테이션 6종 전부 잡힘" 은 **내가 고른 6종**에 대해서만 참이었다 —
리뷰가 같은 diff 에 6종을 더 태우자 전부 살아남았다. 계수는 커버리지가
아니다(#286 지시서가 자기 자신에 대해 사실 아닌 것을 말한다).

| # | 무엇이 | 왜 나쁜가 |
|---|---|---|
| G1 | `_kis_master_rows` 는 이름이 비면 **코드**를 넣는다(`head[21:].strip() or code`) — 그걸 그대로 실어 `008290  008290` 이 찍혔다 | **코드가 회사명인 척**한다(#34·#165). 그리고 `(이름 미확보)` 갈래는 **도달 불가**였다(#291) — 그걸 '덮는다'던 내 테스트는 `force=True` 가 낼 수 없는 상태를 스텁했다 |
| G2 | 갈래별 소계가 `is True` 만 세서 모름이 **어느 소계에도 안 들어갔다** | 인코딩 드리프트한 날 `정리매매 0` 옆에 `플래그 있는 종목 220` 이 붙어 원천이 0종목처럼 읽힌다(#45) |
| G3 | 그 `is True` 계약이 무가드 | 모름을 '확인된 정리매매' 로 세는 변형이 통과 |
| G4 | "`names` 는 네 경로 모두 싣는다" 는 독스트링 약속이 **무가드** | 키가 빠지면 KeyError 를 렌더 except 가 삼켜 **엉뚱한 이유로** 뱃지가 사라진다(#54·#55) |
| G5 | `snapshot()` 독스트링 반환 키 목록에 `names` 누락 | #55 드리프트 |
| G6 | 이 문서가 "뮤테이션 6종 전부 잡힘" 이라 적고 `(이름 미확보)` 를 덮인 축으로 열거 | 둘 다 거짓이었다(#286) |

⚠️ **그리고 그 fix 의 첫 뮤테이션에서 3종이 또 살아남았고 셋 다 내
테스트 결함이었다**(#91 ①돌긴 했나 ②재는 대상이 맞나 ③픽스처가 센가):
(a) `is not None` 은 **모름도 `None`** 이라 no-op 이었다 — 의미 있는 변형은
`k in v` 이고 그걸로 다시 쟀다 (b) 실패 경로 단언이 앞 단계가 심은 캐시에
걸려 **그 경로를 한 번도 안 탔다**(`force=True` 누락, #91b) (c)
`"names" in __doc__` 을 **뒤 설명 문장이 대신 만족**시켜 반환 키 목록에서
빼도 통과했다(#75) — 그 줄 하나를 잘라서 본다(#55).
정정 후 재측정: **G1·G2·G3'·G4a·G4b·G4c·G5 전부 잡힘**.

⚠️⚠️ **F5 가 경고한 경합이 실제로 났다.** `test_a_torn_or_junk_cache_never_raises`
는 `self._cache` 를 안 쓰므로(일부러 쓰레기를 심는다) 킥이 안 막혀, daemon 이
`tmp_path` 에 백오프 도장을 써서 새 단언(`_read_envelope() == {}`)이 **단독
green / 전체 red** 가 됐다(#128). 킥을 손으로 막아 해소하고 **10회 반복
실행**으로 확인했다 — 한 번 green 은 경합의 증거가 아니다.

**여기서도 못 보는 축**(#274): (h) 8종목이 **어느 회사인지**는 이 레포가
자체적으로 확인할 수 없다 — 다음 VM 실행이 이름과 함께 찍는다. (i) 정리매매가
**아닌데** ±30% 를 넘은 종목의 사유는 이 진단이 답하지 않는다(변경상장·
재상장 등 다른 예외). 필요하면 종목코드 단건 조회 축을 따로 둬야 한다.

---

## 장전·장후 저장분 (`TestPrepostStoredSnapshot20260919`, 27건)

사용자 2026-09-19(토 22:5x KST) "장전장후 시간대가 아니라면 가장 최종데이터를
그대로 남겨줘 … 금요일 장후데이터가 되겠지" — 화면은 `데이터가 없습니다` 였다.
원인은 `ttl=86400` 인데, 이 보드는 **창 밖에서 재스캔을 안 하므로** 파일 mtime
이 얼어붙고 24h 뒤 캐시가 죽어 **주말·연휴가 정의상 빈칸**이 된다(#394).

| 축 | 무엇을 재나 |
|---|---|
| ① 만료 없음 | 27h(KR)·30h(US)·7일 된 저장분이 **버려지지 않는다** + `_cached(ttl=)` 이 `_STORED_FOREVER` 인지 AST 로 |
| ② 저장분 아님 | 저장분이 **아예 없으면** `stale=False`·`stale_min=None` — 낡은 것과 없는 것은 다른 사실(#82) |
| ③ 라이브 | 창 안 + TTL 안이면 라벨이 **안 붙는다**(#25 늘 뜨는 배지 금지) |
| ④ 창 안·뒤처짐 | 스캔이 멀쩡하면 본문 줄이 **없고**, 실패면 '다음 창' 이 아니라 '이번 창' 이라 적는다(#55) |
| ⑤ 문구 단일 출처 | 두 렌더가 `stored_note` 를 부르는지 AST + 나이를 숫자로(#202) + 재시도 시점은 창 판정이 있을 때만(#165, 창 라벨이 비면 빈 괄호 대신 침묵) + **정상 경로에선 빈 문자열**(사용자 2026-09-20) + 배너·줄이 `retry_clause` **한 함수**에서 나온다 |
| ⑥ 화면 E2E | 표가 그려지고 **부제**가 `💾 저장분(N시간 전)`·기준시각을 말한다(KR·US **둘 다**) + 평상시 본문 `sm-note` 엔 되풀이 줄이 **없다** + **실패+행** 경로는 두 페이지가 줄을 내고 그 줄이 `다음 창(<창>)` 을 싣는다(창 인자 배선) + `.sm-note` CSS 정의(#201·#273) |
| ⑦ 옛 이름 | `_*_prepost_fresh` 가 되살아나지 않는다(창 밖을 '신선'이라 부르던 그 이름, #34) |
| ⑧ 재스캔 | 창 **안** + 뒤처짐이면 저장분을 주되 `_kick_*` 이 **걸린다**(보드가 저장분에 영원히 얼지 않는다) + 창 밖이면 안 건다(#25 반대 증거) |
| ⑨ 상태도 만료 없음 | 26h 된 `failed` 도장이 **살아 있고**(상태 파일), `stored_note` 가 **그때만** 한 줄을 낸다 — `자동 갱신`·`자동 재집계` 는 줄에도 **KR 배너에도** 금지어이고 '다시 시도합니다' 만(#380·#375) + 기계 상세는 그 줄에 안 샌다(#391) |
| ⑩ `running` 만료 | 죽은 스캔의 도장이 '진행 중'을 영원히 말하지 않는다(순수 함수 **와** 두 화면, #20) + 방금 찍힌 도장이면 뜬다 |
| ⑪ 없음 ↔ 못 읽음 | 쓰다 만 파일(#379)은 `stored_unreadable=True` 이고 화면 문구가 갈린다 — KR·US **둘 다**(#38) |
| ⑫ 나이 순서·부호 | 내용을 읽는 사이 재집계가 끝나도 '라이브'로 안 뒤집힌다(#160) + mtime 이 미래면 음수 나이를 안 찍는다(#34) |

뮤테이션 **34종 전부 잡힘**(만료 24h 되살리기[저장분·상태] · 창안 단락 제거 ·
나이/내용 순서 뒤집기 · `running` 만료 제거 · 실패 꼬리 제거 · `unreadable`
갈래 제거 · `freshness_label` 상수화 · `stale_min` 음수 허용 · 두 페이지의
부제·빈페이지 문구 하드코딩 · 두 페이지의 `running` 술어 복귀 · 저장분 줄
배선 제거 · 백오프 리터럴 복귀 · **평상시 줄 되살리기**[조기반환 제거] ·
실패 사실 제거 · 창 안인데 '다음 창' 이라 말하기 · 창 판정 미상인데 시점 단정 ·
나이·기준시각 떼기 · **독립 리뷰 뒤 11종**[KR·US 호출부의 창 인자 누락 ·
KR 호출 남기고 결과 버림 · `retry_clause` 의 window 가드 제거 · KR 배너 retry
절 제거 · KR 배너 옛 약속(`자동 재집계`) 복귀 · US 부제 기준시각 제거 ·
`stale_min` 음수 허용]). 베이스라인 green 확인 + 치환 건수 단언 + md5
복원 확인을 같이 했다(#328·#358·#383). 옛 코드에서는 14건 중 13건이
빨간불이었다(재현 먼저, §Pre-commit 9).

⚠️ **첫 판의 뮤테이션 10종은 이 축들을 안 봤다** — 창안 단락·나이 순서·상태
만료는 독립 리뷰가 각각 506개 전부 통과하는 변형으로 짚었다. 그중 창안 단락
변형(`stale is not None`)은 **이 커밋의 목적을 정반대로** 뒤집는다(보드가 저장분에
영원히 언다). 가드를 넣었으면 그게 실제로 발화하는 경로로 재야 한다(#91·#291).

⚠️ **2026-09-20 사용자가 본문 줄을 뺐다** — "이 코멘트는 대시보드에 없어도
될것 같아. 당연한거니까." 부제가 이미 `💾 저장분(28시간 전) · 실시간 아님 ·
<창> · <기준시각>` 을 말하므로 본문의 같은 문장은 소음이다(#25·#45). **지우지
않고 좁혔다**: `stored_note` 는 마지막 집계가 **실패**했을 때만 한 줄을 낸다.
그 갈래를 남긴 근거는 둘이다 — (a) 실패 사실은 부제의 어느 칸도 말하지 않고
그때 "자동 갱신된다"는 지킬 수 없는 약속이다(#380·#43) (b) US 는 빨간 실패
배너가 `building` 분기 **안**이라 표가 있으면 도달 불가라서 이 줄이 유일한
통로다(2026-09-19 독립 리뷰 H2). 옛 계약 6건은 지우지 않고 **새 계약으로 다시
썼다**(#222) — 남는 보장(나이는 숫자 · 창 안에서 '다음 창' 금지 · 안 잰 시점
단정 금지 · 기계 상세 누출 금지)은 그대로 재고, 나이·기준시각 보장은 **부제로
자리를 옮겨** 잰다. ⚠️ 그 과정에서 음수 나이 테스트가 **동어반복이 됐다**(줄이
빈 문자열이면 `"".split()` 에 `-` 가 없다) — 줄이 실제로 뜨는 실패 갈래로
태워 되살렸다(#291).

⚠️⚠️ **배포전 독립 리뷰가 Blocking 0 · High 2 · Medium 4 · Low 4 를 냈고 전부
반영했다**(2026-09-20). 둘이 이 표에 직접 걸린다. (a) **음수 나이 가드가 고친
뒤에도 동어반복**이었다 — `note.split("집계")[-1]` 이 새 꼬리의 `마지막 **집계**
시도가` 를 집어 나이가 `[1]` 에 살았고, 옛 사유 문구도 "집계" 를 품어 **base
에서도** 통과했다(리뷰가 `-120분 전` 으로 재현). 즉 #395 가 처음 적은 원인
진단이 틀렸고 지금은 나이 절 하나를 잘라 본다(#55·#75·#91b). (b) **재작성이
축 둘을 떨어뜨렸다** — 옛 KR 테스트의 `assert "다음 창(" in hit[0]` 이 창 인자
배선을 화면에서 재고 있었는데 부정 단언으로 바꾸며 사라져, 호출부 인자 누락과
`if False:` 결과 버림이 둘 다 통과했다(base 에선 잡혔다, #222 는 '줄인다' 가
아니다 · #378·#20·#313). KR 실패+행 E2E 를 새로 두어 한꺼번에 복구했다.
그리고 같은 화면 두 줄 위 **KR 배너**가 `자동 재집계됩니다` 라고 적고 있었다 —
줄에서 금지한 약속의 동의어라 `retry_clause` 단일 출처로 합쳤다(#38·#147).

⚠️ **단언 함정(실측)**: 페이지 전체에서 `저장분` 을 찾으면 shell 의
`live_refresh` **JS 주석**(#360a)이 대신 만족시킨다 — `<div class="sm-note">`
칸 하나를 잘라서 본다(#55·#75·#91b).

⚠️ **`grep` 으로 '다른 호출부 없음' 을 판정하다 두 라운드에 걸쳐 셋을 놓쳤다** —
① `head -25` 에 `TestUsPrepost::test_prepost_fresh` 가 잘려 안 보였고 ②
`prepost_client._CACHE_DIR` 패턴이 **별칭으로 patch 하는**(`monkeypatch.setattr(pp,
"_CACHE_DIR", …)`) 픽스처 둘을 못 봤다. 둘 다 `-k` 선택 실행에선 green 이었고
**전체 게이트**가 잡았다(#363·#366 선택 실행은 그 선택 밖을 못 본다). 자르는
자리·좁히는 패턴이 다음 결정을 가리지 않는지 먼저 물을 것(#156·#338·#350 —
같은 함정 네 번째·다섯 번째). 옛 계약은 지우지 않고 **새 계약으로 다시
썼다**(#222): `prepost_client._CACHE_DIR` 는 아무것도 리다이렉트하지 않는 죽은
이름이라 제품에서 지웠고(#53), 회귀가 `not hasattr(...)` 로 부활을 막는다.

**못 보는 축**(#274): (a) 스냅샷이 **몇 세션 뒤처졌는지**는 재지 않는다 —
신호는 **부제**의 "N일 전" 나이 라벨과, 실패 시 KR=배너·US=`stored_note` 줄이다
(⚠️ 첫 판은 그 둘째를 "`failed` 배너" 라고 적었는데 **US 에선 거짓**이다 —
배너가 `building` 분기 안이라 표가 있으면 도달 불가이고, 그게 이 커밋이 실패
갈래를 남긴 근거다. 한 문서가 두 말을 하고 있었다, #55·#286). 달력 기반 세션
격차 판정은 장전 창에서 상시 경고가 될 위험이 있어 안 넣었다.
⚠️ (a2) **"창 안 + 저장분 + 스캔 정상"** 은 이제 아무 줄도 안 낸다 — 처방이
다른 "창 밖 + 저장분"(다음 창까지 안 바뀐다)과 같은 침묵이 됐다(#82, 독립 리뷰
M2). KR 은 킥이 `running` 도장을 찍으면 다음 로드에서 파란 배너로 부분
자가회복하지만 **US 는 `running` 배너도 `building` 안**이라 행이 있으면 안 뜬다.
사용자가 빼 달라고 한 것이 정확히 그 '당연한' 줄이라 되살리지 않았다 — 고치려면
US 배너를 `building` 밖으로 빼는 별도 변경이고, 그러면 실패 갈래의 근거 (b) 도
같이 다시 물어야 한다. ⚠️ 첫 판은 그 `failed`
배너를 보상 신호로 적어 놓고 **정작 배너가 24h 뒤 사라지게** 두고 있었다
(상태 리더도 `ttl=86400` 이었다) — 지금은 상태도 만료 없이 읽으므로 그 문장이
참이다. (b) `ttl=86400` 을 쓰는 **이 파일 밖** 20여 곳은 그대로다 — 그쪽은 창
밖에서도 kick 하므로 mtime 이 갱신돼 같은 구멍이 없다(형제 `fetch_us_movers`·
`fetch_jp_stop` 으로 확인). "재스캔 안 함 + TTL" 조합이 또 생기면 같은 사고가
난다. 전수로 재는 가드는 없다 — '누가 이 캐시를 다시 쓰나'는 호출 그래프
질문이라 기계로 세려면 오탐이 크다. (c) `running` 만료 문턱(30분)이 백오프와
같은 값인지는 AST 로 보지만, **그 값이 옳은지**는 재지 않는다.

---

## #396 — FCF 교차출처 ② 가 '정의 차이'를 결함으로 찍었다 (2026-09-21)

**증상** 일일 감사(`코드 739de2ec2a`)의 ❌ 8건이 전부 `181710.KS` 의
`② 교차출처(DART ↔ yfinance)` 였다(분기 5 · 연간 3).

**측정** ❌ 줄이 달고 있던 재료(#356)를 산수로 맞추자 8기간 전부:

| | |
|---|---|
| `\|yfinance CAPEX\|` | `= DART 유형자산취득 + 무형자산취득` |
| `DART FCF − yfinance FCF` | `= 무형자산취득` |

표시 반올림 0.1억 안쪽. 즉 값이 아니라 **CAPEX 정의**가 갈렸다 — 제품은
FnGuide 기준(유형만, #215 사용자 결정)이고 yfinance 는 무형을 묶는다.
FY2024 의 94.07% 는 분모(−9.9억)가 작아 생긴 것이다.

**고친 것**

| 자리 | 무엇 |
|---|---|
| `fcf_audit.bundled_intangible` | `\|yfCAPEX\| = 유형+무형` **항등식이 설 때만** 무형 크기를 돌려준다(#106) |
| `fcf_audit.basis_note` | **원차가 허용치를 넘을 때만** 재고, `DART FCF − 무형` 이 yfinance FCF 와 `_GAP_OK` 안이면 (설명됨, 사유) — 정상 행에 문구가 붙으면 소음이다(#25·#260) |
| `fcf_audit._mark` | 설명 축 추가 — 허용치를 넘어도 ✅ 이고 **차이 크기는 그대로** 찍는다(#41·#182) |
| 분기·연간 호출부 | 같은 판정을 쓴다 — 한쪽만 고치면 연간 ❌ 만 남는다(#38·#147) |
| `fcf_audit._AUDIT_VER` | 3→4 · 배너가 새 축(CAPEX 구성 항등식)을 말한다 — 판정 의미가 바뀌면 판을 올린다(#21) |
| `bot/fcf.py`·`bot/dart_quarterly.py` | #215 가 덧붙인 "yfinance 와도 정의가 같다" 를 실측으로 정정(#165·#55) |

**왜 ✅ 인가** 우리가 고칠 것이 없다 — 산식은 사용자가 정한 FnGuide 기준이고
원천은 무형을 따로 주지 않는다. 화면은 이미 두 탭이 서로를 가리키며 원천·산식을
밝힌다(#102·#186·#220). 못 고칠 ❌ 가 매일 오면 진짜 ❌ 를 가린다(#260·#182).

**왜 tautology 가 아닌가**(#291·#293) 좌변 입력은 DART(OCF·유형·무형), 우변은
yfinance(OCF·CAPEX)다. 잔차가 0 이 되려면 두 OCF 가 같고 **동시에** yfinance
CAPEX 구성이 유형+무형이어야 하므로 옛 판보다 CAPEX 구성까지 더 잰다.

**회귀** `TestFcfCapexBasisGap20260921` 14건 — 순수 판정 10(반대 증거 포함) +
`audit_one` E2E 3 + 화면 각주 1. 뮤테이션 **두 라운드 16종** 전부 잡힘(파일 셋에
걸쳐 · 베이스라인 green·치환 건수 단언·md5 복원 확인). ⚠️ M10(분기 call site 의
재료 제거)이 **처음엔 생존**했다 — `"↳ DART OCF" in body` 를 **연간 줄이 대신
만족**시켰다(#75). 분기·연간을 잘라서 각각 본다(#55). ⚠️ 픽스처는 셋: DART `FCF`
를 손으로 넣으면 `_attach_fcf` 가 산식을 정하는 실제 경로를 안 타고(#155), 무형 0
케이스는 **항등식이 서는** CAPEX 라야 `not intan` 가드가 발화하며(#91c), yfinance
행에 `Free Cash Flow` 가 없으면 제품이 실제로 가는 길(`fcf_from_row` 가 원천 직접
값을 먼저 쓴다)을 한 번도 안 탄다(독립 리뷰, #79).

**독립 리뷰 11건**(전부 반영) — 셋이 이 델타의 핵심을 무력화하고 있었다:
(a) 사유의 왼쪽 숫자가 `유형 + 무형`(전부 DART 파생)인데 라벨은 `yf CAPEX` 라
등식이 **구조상 항상 맞았다**(리뷰 실측: 504.9억을 500.0억으로) — 원천 CAPEX 를
그대로 찍고 항등식 허용치 안에서 어긋난 픽스처로 잰다(#292·#202·#91c)
(b) ❌ 를 내리는 근거였던 "화면이 이미 말한다" 가 **과대 주장**이었다(각주는 '값이
다를 수 있습니다' 까지만) — `bot.fcf.CAPEX_BASIS_NOTE` 단일 출처를 두 탭이 싣고,
반대 증거(비-KR 탭엔 안 붙는다)까지 값으로 잰다(#38·#25)
(c) 반증된 문장이 **네 곳**에 더 있었다 — `test_fcf_needs_capex_in_the_dart_path`
계약 독스트링(#222 로 다시 씀) · `dart_client._DART_CODE_MAP` 위 '둘을 합산해야'
주석 · CLAUDE.md·REFERENCE 의 #215 본문(대체 표시, #287).
나머지: 잔차 문턱이 19.6% 픽스처 하나뿐이라 1%→5% 완화가 전 슈트를 통과했고(2.27%
픽스처로 메움, #372a) · `not both` 가드와 `or 0.0` 폴백은 **도달 불가**(#291) ·
무형 계정명만 리터럴이라 `_DART_INTANGIBLE_KEY` 로 올림(#214) · `fa` 에 없는
이름을 `raising=False` 로 patch 해 절반이 조용한 no-op(#25).

**못 보는 축**(#274): (a) 주석이 다시 "정의가 같다" 고 적는 것은 **막지 않는다**
— 문구 denylist 는 표현만 바꾸면 통과하므로(#373) 가드를 측정 쪽에 뒀다. 새
E2E 가 두 정의를 실제로 가를 때만 통과한다. (b) 이 면제는 **DART↔yfinance 축
하나**다. `|yfCAPEX|` 가 유형도 무형도 아닌 제3의 구성일 때는 항등식이 안 서서
종전대로 ❌ 다 — 그게 옳지만, 그런 원천이 나오면 갈래 이름이 하나 더 필요하다.
(c) 이 종목 말고 몇 종목이 같은 정의차를 갖는지는 재지 않았다 — 감사 표본이
도는 대로 다음 실행이 스스로 말한다(#82).

## #397 — `sys.modules` 오염 가드 (2026-09-21)

**증상**: `tests/` 전체 실행이 **9건 빨간불**인데 그 9건만 골라 돌리면 green.
배포 때마다 base 와 대조해 "같으니 무관" 으로 넘기며 몇 주를 보냈다.

**원인 하나**: `tests/test_dart_production.py::TestFscBreaker20260821._stub` 가
`sys.modules["httpx"]` 를 `SimpleNamespace` 로 **직접 대입**하고 복원하지 않았다
(`finally` 는 `_FAIL` 만 비웠다). 알파벳순으로 그 파일이 앞이라, 뒤에서
`telegram`·`langgraph` 를 **처음** import 하는 테스트가 전부
`AttributeError: … has no attribute 'Proxy'/'HTTPStatusError'` 로 죽었다.
`importorskip` 은 **ImportError 만** skip 하므로 그게 skip 이 아니라 **실패**였고,
`importorskip("telegram")` 옆의 "샌드박스엔 없다" 라는 **거짓 주석**(실측:
telegram·langgraph·httpx 모두 설치돼 있다)이 그 오진을 굳혔다(#55·#25).

| 자리 | 무엇 |
|---|---|
| `test_dart_production.py::TestFscBreaker20260821._stub` | `monkeypatch.setitem/setattr` — httpx·`_FAIL`·`fsc_key_ready`·`_env_key` |
| `test_regression.py::_mock_news_clients` | 진짜 뉴스 클라이언트를 **영구 대체**하던 것 → `monkeypatch.setitem` |
| `test_regression.py` `bot.world_quote` | `finally: pop` 이 원래 있던 진짜 모듈까지 지웠다 → `MonkeyPatch.context()` |
| `TestDartInvestmentNoticeUnparsed20260917` ×2 | `bot.dart_feed` pop+import 가 **tmp HOME 으로 구운 모듈**을 남겼다 → `monkeypatch.delitem` + **패키지 속성** `monkeypatch.setattr(bot, "dart_feed", …)` |
| `conftest.py` | `pytest_sessionstart` 기준선 + autouse fixture 오염 감지 |
| `importorskip("telegram")` ×5 | 거짓 주석 정정(안전망 자체는 유지, #139) |

**가드 설계** — 이름을 **열거하지 않는다**(#24). 세션 시작 스냅샷 대비 네 축:
① 새로 나타난 값이 **모듈이 아니다**(SimpleNamespace·MagicMock) ② 기준선에 있던
이름이 **다른 객체로 교체**됐다 ③ 손으로 만든 **빈 `ModuleType`**(`__spec__ is
None`)이 **레포 패키지** 자리를 차지했다 ④ 기준선에 있던 이름이 `sys.modules`
에서 **사라졌다**(`pop` 후 미복원). 기준선을 `pytest_sessionstart` 에 뜨므로
`bot/tests/conftest.py` 가 모듈 레벨에서 꽂는 MagicMock 은 **자동 면제**다(면제
목록을 손으로 적으면 반드시 새 항목을 놓친다).

**가드 자신의 경쟁**(2026-09-25 `make test` 실측): 가드가 살아 있는 `sys.modules` 를
`list(now.items())` 로 순회하는 사이 테스트가 띄운 백그라운드 스레드가 import 해
`dictionary changed size during iteration` — **가드가** `TestIntlHighLow52` 를 error 로
만들었다(앞선 두 실행은 통과 = 타이밍 경쟁). `sys.modules.copy()`(C 에서 한 번에 복사)
를 순회하게 고쳤다. 회귀는 시간·스레드가 아니라 순회 **도중에** 크기가 바뀌는 가짜
사전으로 결정적으로 재현한다(#128) — 옛 판에서 실패함을 확인했다
(`test_regression.py::TestSysModulesLeakGuard20260921::test_the_guard_snapshots_sys_modules_instead_of_iterating_it_live`).

⚠️ **③ 은 레포 패키지 안에서만 결함이다.** `__spec__ is None` 을 전역에 걸면
정상 C-확장·lazy 모듈이 줄줄이 걸린다(실측 오탐: `_cython_3_*` ·
`xml.parsers.expat.*` · `_openssl` · 디스크 소스 확인을 더한 뒤에도
`cryptography.hazmat.primitives.*`). 내가 "그런 모듈은 `__main__` 뿐" 이라고
적은 것은 **한 스냅샷을 전수인 양** 옮긴 것이었다(#286·#25). 경계는
`bot`·`tests`·`trade` — 이름을 적지 않고 **`__init__.py` 유무로 파일
시스템에서 파생**시킨다(#24).

⚠️ `importlib.util.find_spec` 으로는 못 잰다 — 그 함수는 `sys.modules` 를 먼저
보고 캐시된 모듈의 `__spec__` 이 `None` 이면 `ValueError` 를 던진다. 그게 바로
재려는 그 상태다(`PathFinder.find_spec` 으로 우회했다가 레포 경계 축으로
바꾸면서 통째로 걷어냈다).

⚠️ **`pytest_runtest_teardown` 훅에서 raise 하면 안 된다** — pytest 의 SetupState
가 정리를 못 마쳐 뒤 테스트가 `previous item was not torn down properly` 로 연쇄로
깨진다(실측). autouse fixture 는 요청형보다 **먼저** setup 되므로 teardown 이
나중이라, `monkeypatch` 복원을 오염으로 오인하지도 않는다.

**검증**: `tests/` 4,720 passed + 9 failed → **4,739 passed + 0 failed** ·
`bot/tests` 183 · `trade/tests` 1,275. 뮤테이션 **8종 전부 잡힘**(축 4개 · autouse ·
레포패키지 파생 · `_stub` 직접대입 되돌리기 · 패키지속성 복원 제거) — 특히
**`_stub` 을 옛 직접 대입으로 되돌리는 변형이 ERROR 로 잡혔다**(이 가드가 있었다면
그 9건 사고는 애초에 나지 않았다는 뜻). 회귀 **10건**은 루트 conftest 를
`-p conftest` 로 주입해 **레포 밖** 임시 파일을 서브프로세스로 돌린다(임시 테스트가
수집에 섞이지 않는다, #383) — 적발·범인 지목·오탐 없음·연쇄 없음·가드 위치를 각각
값으로 잰다.

⚠️ **패키지 속성 복원은 리뷰 지적으로 넣은 두 줄인데 무가드였다**(M8 생존, #291).
프로브가 그 복원 패턴을 **스스로 흉내내면** 제품에서 지워도 통과하므로(#19),
하네스에 "앞서 돌릴 노드" 인자를 더해 **제품 노드를 실제로 앞에 태운 뒤**
`bot.dart_feed is sys.modules['bot.dart_feed']` 를 본다. 재실행에서 M8 이 잡혔고,
빨간불이 된 것은 새로 넣은 그 테스트 하나였다(#267·#384 — 빨간불이 곧 '잡힘'은
아니므로 **실패한 테스트 이름**까지 확인).

⚠️ 그 회귀를 쓰다 **같은 병을 한 번 더 밟았다**: 연쇄 검사를
`"not torn down properly" not in out` 으로 썼는데 fixture **독스트링**이 왜 훅이
아니라 fixture 인지 설명하며 그 문구를 인용하고 있었고, 실패 출력에 독스트링이
통째로 실린다(#59b·#250·#268). 주 계약을 **결과**(뒤 테스트가 돌았나)로 옮기고
증상 이름은 `AssertionError:` 접두까지 집는다.

⚠️ 같이 드러난 옛 결함: `test_production_disk_caches_are_redirected` 가
`src[src.index("def _redirect_disk_caches"):]` 로 **파일 끝까지**를 함수 본문이라
보고 `yield` 를 찾았다 — conftest 뒤에 무관한 fixture 가 붙자 멀쩡한 코드를
틀렸다고 했다(#60·#174). AST 로 그 함수만 잘라 `Yield` 노드를 본다.

**못 보는 축**(#274): (a) `importlib.reload` 는 **같은 객체를 제자리 재실행**하므로
객체 동일성이 안 바뀌어 이 가드가 못 본다 — 모듈 전역 상태는 바뀐 채 남는다(레포에
6자리). (b) conftest import 시점에 **이미** 오염된 것은 기준선에 편입되어 면제된다.
(c) 보고 뒤 기준선을 **현재 값으로 갱신**하므로 같은 이름은 한 테스트당 한 번만
보고된다 — 첫 범인이 정확히 지목되고 **두 번째 누출도 그다음 테스트에서 잡힌다**
(옛 판의 `_MOD_REPORTED` 는 이름 단위로 영구 침묵시켜 두 번째 누출을 가렸다 —
독립 리뷰 지적으로 삭제). (d) `__spec__` 축은 **레포 패키지 밖**을 안 본다 —
서드파티끼리 서로를 가짜로 덮는 경우는 여기서 안 걸린다(오탐 비용이 그 감도보다
크다, #25·#260).

⚠️ **가드를 더 얹으려다 뺐다**: 배선 테스트에 "프로브가 실제로 돌았나" 마커
파일과 대소문자 무시 오류 검사를 얹었는데, 뮤테이션으로 재니 **발화 경로가
없었다**(실측 M10 생존). 제품 노드가 사라지면 pytest 가 `no tests ran` 을 내
기존 `"passed" in out` 이 잡고, 프로브 수집 실패는 `-q` 요약에 **소문자**
`1 error` 로 나오며(대문자 `ERROR: not found` 는 앞 경우뿐이다), 임시 파일이
수집에서 빠지면 같은 하네스를 쓰는 나머지 9건이 먼저 깨진다. 되돌리고 그
측정을 코드 주석에 남겼다 — 가드는 늘릴수록 강해지지 않는다(#291·#373).

## #398 — 사유 한 줄의 경계를 **조립부가 찍는다** (2026-09-21)

**증상**(사용자 캡처, 거래량 상위 `/krvolume`): ℹ️ 배너 한 줄에 pykrx 함수명·
예외 클래스(`get_market_price_change_by_ticker 실패(IndexError)`), zod 리터럴
(`expected "dividend"`), 우리 내부 추론("판별 유니온의 한 갈래로 보이지만 그건
재지 않았습니다"), 그리고 **값이 잘려 나간 라벨**(`원문: ·`)이 그대로 떴다.
#391 이 급등·급락에서 고친 그 증상인데 이 보드엔 안 닿았다.

**재현이 먼저**(§Pre-commit 9): 제품 생산부로 그 사유를 다시 만들자 **잘린 것은
63자뿐**이었다(회귀 픽스처 실측: 옛 판 719자 · `machine_detail_at` = **656**).
⚠️ 총 길이는 재구성한 메모 묶음에 따라 달라지므로(첫 재현은 541자였다) 이 문서의
수치는 전부 **커밋된 회귀 픽스처**(`TestVolumeBannerAudience20260921._reason`)로
다시 잰 것이다 — 재현 못 하는 수를 적으면 다음 사람이 그걸 기준으로 삼는다(#286·#362).

**원인 둘**:

| # | 자리 | 무엇 |
|---|---|---|
| 1 | `naver_diag.public_reason` | 경계를 `_MACHINE_MARKS` **세 어구로 되짚었다**(#24). 목록 밖 상세(zod 해설)는 머리에 남고, 목록 안 `원천이 HTTP ` 가 하필 그 해설의 꼬리 `원문: {…}` **안**에서 걸려 라벨만 남았다(#54·#292) |
| 2 | `kr_bulk_rank._kr_bulk_rows_uncached` | 덤프가 **사람 문장 안**에 있었다 — 상태 기록 → `attempt_note` → `stale_note` 를 타고 들어오므로 꼬리만 자르는 어떤 방식으로도 못 닿는다 |

**설계** — `compose_reason` 은 경계를 **알면서 버리고** 있었다(#123 계열).
아는 쪽이 적는다(#86):

- `naver_diag._DETAIL_MARK = " ⟪상세⟫ "` — `mark_detail` 이 **유일하게** 찍고,
  `compose_reason` 은 **덤프를 품은 기계 상세에만**(`carries_dump`) 그걸 부른다.
- `compose_reason` 은 **이어 붙이지 않고 가른다** — 조각마다 표식에서 잘라
  머리는 머리끼리·상세는 상세끼리 모으고 경계를 **하나만** 긋는다.
- `machine_detail_at` 은 표식이 있으면 **그 자리**를 돌려준다. 표식이 여럿이면
  **가장 이른 것**이 이긴다(사람 문장 안에 끼운 벌크 상세가 꼬리보다 앞선다).
  표식이 없는 사유(`http_reason` 하나짜리)는 옛 열거로 되짚는다 — 하위 호환.
- `kr_bulk_rank._bulk_fail_reason(days, tried)` — 사람 문장(`KRX 벌크가 N거래일
  에서 행을 못 냈습니다`) + 경계 뒤 함수·예외 덤프. 표본 3건을 자르면서
  **자른 건수**(`외 N건`)를 말한다(#45). `compose_reason` 이 아니라
  `mark_detail` 을 직접 부른다 — 이 덤프엔 `_MACHINE_MARKS` 어구가 없어
  `carries_dump` 가 못 알아본다(덤프인 줄 아는 쪽이 긋는다, #86).

⚠️⚠️ **첫 판은 표식을 무조건 찍어 급등·급락을 다시 침묵시켰다.** `det` 슬롯엔
`http_reason` 의 덤프만 오는 게 아니라 `shape_reason`·`parse_reason` 이 만드는
**덤프 없는 짧은 사람 문장**("… 엔드포인트 계약 변경 의심(우리가 고칠 것)")도
온다 — 무조건 자르면 그 갈래가 통째로 사라진다(#395 지우지 말고 좁힐 것 · #43).
세 클래스만 `-k` 로 돌렸을 땐 전부 green 이었고 **전체 게이트**가
`TestMoversPageStatesTheReason20260918` 두 건으로 잡았다(#363·#366 선택 실행은
그 선택 밖을 못 본다).

⚠️ **표식을 경계 '자리'에 두고 뒤쪽에 남긴 이유**: 첫 판은 표식 **뒤**를
시작점으로 돌려주고 자르는 쪽이 `endswith` 로 벗겼다. 그 한 줄을 지우는 변형이
`⟪상세⟫` 를 화면에 흘린다 — 분기 자체를 없애는 쪽이 구조다(#119).

⚠️ **사적 문자라 원천 본문이 이걸 담을 일은 없고**, 설령 담아도 그 표본은 언제나
기계 슬롯(= 실제 경계보다 뒤)이라 **더 자르는** 쪽이지 새는 쪽이 아니다.

**결과**: 같은 픽스처로 **722자 → 175자**. 화면에 남는 것 = 무엇으로 대체했나 · 기준일 ·
갱신 주체 · 지난 시도의 실패 시각 · `원천이 우리 요청을 거절했습니다`(갈래).
감사·로그·`--why` 는 전문 그대로(#45 청중이 둘).

⚠️⚠️ **둘째 판은 조립부가 이어 붙여 사람 문장을 먹었다.** 벌크 실패 사유는
표식을 품은 채 `attempt_note` 를 타고 **사람 슬롯**으로 들어오는데, 기계 상세를
그 뒤에 이어 붙이자 사이의 사람 문장이 '가장 이른 표식' 뒤로 밀려 통째로
잘렸다(급등·급락의 `엔드포인트 계약 변경 의심` 이 사라졌다). **이번엔 `-k` 로
재현되지 않았다** — 세션 앞쪽 테스트가 `KRX_ID` 를 넣어 둬야 pykrx 가 소켓
가드(#336)까지 가서 `ConnectionError` 로 끝나고, 그래야 표식을 품은 memo 가
만들어진다(#128·#311 단독 green · 전체 red). 프로브 플러그인으로 그 자리의
상태를 찍어 확정했고(#118 가설을 코드로 태울 것), 회귀는 그 상태를 **값으로**
재현해 세션 순서에 기대지 않는다(#20·#91c).

⚠️⚠️ **배포 전 독립 리뷰가 같은 누출을 다른 갈래에서 둘 더 찾았다.** 경계를
`_bulk_fail_reason`(전 거래일 실패)에만 그어, ① 행을 **찾은** 경로의 메모
(`_rows_on` pykrx 덤프 · `_kis_names` KIS 덤프)와 ② `_run_attempt` 의 예외 사유가
그대로 배너에 실렸다 — ②는 `mask_secrets` 도 안 거쳐 **URL 속 토큰**이 공개
화면에 떴다(§Secrets · 형제 사유 채널은 전부 마스킹을 거치는데 이 한 곳만).
**한 채널을 고칠 땐 거기 쓰는 생산부를 전부 세고 시작할 것**(#38·#45).

| 자리 | 고침 |
|---|---|
| `_rows_on` | `_note(m, dev=True)` — 방문자 문장과 운영자 덤프를 **생산 시점에** 가른다 |
| `_kis_names` | why 는 전부 운영자(방문자 결과는 `_rows_on` 이 적는다) → 머리 없는 상세 |
| `_run_attempt` | `mask_secrets` + `mark_detail("수집 중 예외가 났습니다", …)` |
| `stale_note` · `compose_reason` · 메모 합치기 | `naver_diag.join_notes` **한 결합기** — `" · ".join` 이면 표식 뒤의 사람 문장이 먹힌다 |

⚠️ 고치다 둘이 더 드러났다: `mark_detail` 이 **머리가 없으면 표식을 안 찍어**
머리를 호출부가 대는 조각이 그대로 샜다(전제 변경 #222 — 긋는 것은 구조이고
화면을 안 비울 책임은 `public_reason` 이 진다). 그리고 표식을 **앞뒤 공백까지**
찾는 바람에 `public_reason` 첫 줄의 `.strip()` 한 번에 경계가 통째로 안 잡혔다 —
`_MARK_CORE`(공백 없는 핵)로 찾는다(#65 문자열이 아니라 구조로).

**검증**: `TestVolumeBannerAudience20260921` 12건 + 기존
`TestPublicReason20260919` 8건 + `TestMoversPageStatesTheReason20260918` 8건.
뮤테이션 **13종 잡힘 · 1종은 앵커 소멸로 건너뜀**(#267·#383 치환 0건을
'생존' 으로 세지 않는다 — 그 축은 M14 가 덮는다) — 구분자 되돌리기 · 표식 무시 · `min`→`max` · 벌크
덤프를 사람 채널에 · `외 N건` 제거 · **렌더가 `public_reason` 을 안 부름** ·
갈래 이름 제거 · 표식 없는 사유를 통째로 비움 · `carries_dump` 늘 True ·
늘 False · `mark_detail` 이 표식 대신 ` · ` · 머리 없이 표식.

⚠️ 1차 배터리에서 **둘이 살아남았고 이유가 서로 달랐다**(#91 순서대로):
(a) 구분자 되돌리기는 배너 픽스처에 벌크 표식이 **더 앞**에 있어 거기서 잘렸고,
`http_reason` 모양은 옛 열거가 대신 잡았다 — 열거가 눈머는 자리는 그 어구가
`원문: {…}` **안**에 있을 때뿐이라 **벌크 층 없는 픽스처**를 따로 둬야 발화한다
(#75 옆 픽스처가 대신 만족시킨다) (b) '머리 없으면 표식 안 찍음' 은
`mark_detail` **독스트링이 적어 둔 규약**인데 가드가 없었다(#286·#291).
그리고 렌더를 태우는 테스트가 없었으면 여섯째도 살아남았다(#20).

⚠️ **이 가드가 못 보는 축**(#274): 표식을 쓰는 곳은 `mark_detail` 하나지만
**부르는 곳**은 둘이다(`compose_reason` 조건부 · `_bulk_fail_reason` 직접).
세 번째 생산부가 생겨 열거 어구 없는 덤프를 사람 문장 안에 넣고 `mark_detail`
을 안 부르면 그건 화면에 그대로 실리고, 여기서 빨간불이 나지 않는다 — 즉
`carries_dump` 의 열거 절반은 **여전히 열거**다(#24). 그리고 `naver_sector_
client`·`naver_research_client` 의 `reason` 은 `compose_reason` 을 안 쓰므로 이
경계 규약 밖이다(그 화면들은 원래 덤프를 안 싣는다).

⚠️ **같은 실행이 잰 것 하나 더 — 원인은 재지 못했다**: 그 배너가 말하는 pykrx
벌크 갱신이 **6거래일에서** 행을 못 냈다(`get_market_price_change_by_ticker`
`IndexError`). 보드는 19:56 저장분을 계속 서빙하므로 **실패한 것은 갱신**이다.
샌드박스는 KRX 에 닿을 수 없어 원인은 단정하지 않는다(#12·#165) — 다음 VM
실행의 `--why` 출력이 갈래를 말한다(#82).

## #399 — 종목 딥링크 (`trade/tests/test_stock_link.py`, 43건 + 회귀 5건)

사용자 2026-09-22 "종목제목을 클릭하면 캡쳐된 종목화면으로 … 종목이 있는
대시보드에 종목들은 모두 적용 … 회사별도 똑같이". 거는 자리가 열한 곳이라
규칙을 `trade/stock_link.py` **한 곳**에 두고 각 표면이 그걸 부른다(#38).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 질의 규칙 | 규칙마다 **그 규칙을 지우면 깨지는** 값 하나씩(#91) | `QueryRuleTests` 12건 |
| ①-b 시장 선언 | 맨 숫자 티커는 **보드가 선언한 시장**에서만 질의가 된다(#34) | `…::test_bare_six_digits_only_on_a_board_that_declares_kr` · `…::test_tokyo_code_width_is_exactly_four` · `BoardRenderTests::test_bare_numeric_tickers_do_not_borrow_another_market` |
| ①-c 이스케이프 | 캡션에서 온 이름·아무 href 나 받는 헬퍼 둘 다(#291) | `…::test_linked_name_escapes_the_href_too` · `DashboardModalStocksTests::test_caption_names_are_escaped_in_both_branches` · `…::test_sllink_escapes_the_href_attribute` |
| ② 보드 E2E | 파서·DB·렌더를 **통째로** 태워 href 값을 본다(#20) | `BoardRenderTests` 8보드 |
| ③ 회사별 탭 | `buildCompaniesView` 를 node 로 **실행**(#253) | `DashboardCompanyViewTests` |
| ④ 모달 칩 | `renderModalCard` 실행 — 이름만 링크, 시세 칩은 그대로 | `DashboardModalStocksTests` |
| ⑤ 레퍼런스북 | `render_page` 통째 + 페이지당 1회 해석(#113) | `ReferenceBookTests` 6건 |
| ⑧ 리졸버 격리 | 스텁을 **경계**(`resolve_codes`)에 걸어 운영자 홈 상태를 안 본다(#30) | `_stub_resolver` 를 쓰는 `BoardRenderTests`·`ReferenceBookTests` |
| ⑥ 프록시 계약 | trade 접두 ↔ NOAH 프록시 접두가 **같은 값**(#38) | `ProxyContractTests` |
| ⑦ 목적지 리졸버 | `/lookup/005930` 이 KR 로 해석되나(KS/KQ 판정 포함) | `tests/test_regression.py::TestTradeStockDeepLink20260922` |

⚠️ **뮤테이션에서 배운 것.** 내가 돌린 8종은 전부 잡혔지만 **그 집합이 너무
좁았다** — 독립 리뷰가 52종을 돌려 **9종 생존**을 실측했다(2026-09-22). 생존분은
전부 "이번에 새로 만든 축에 발화 경로가 없다"(#20·#291)의 변주다: `local=`
배선 넷(제거·뒤집기·게이트 제거 ×2) · `esc(text)`/`esc(href)` 둘(캡션에서 온
이름의 **유일한** 관문인데 벗겨도 전 슈트 통과 — 리뷰가 원시 마크업 주입을
재현했다) · payload 여분 키 · 도쿄 코드 폭 · 재키잉. 열 개를 전부 잡게 고쳤고
**한 번은 치환 0건으로 '건너뜀'** 이었다(앵커 들여쓰기가 틀렸다 — #267 통과·
건너뜀 어느 쪽이든 그 자리를 실제로 쳤는지 먼저 본다).
1차에서 **`stockHref` 6자리 가드**가 살아남았다 — 서버가 이미 합성키를
거르므로 그 가드에 **도달하는 픽스처가 없었다**(#291). `s:"nm:회사"` 를
실은 payload 로 렌더를 태워 발화시켰다(#139 2차 그물).

⚠️ **못 보는 축**(#274): trade 백엔드(:8765)에 직접 붙으면 `/lookup` 이
없다 — 상대 접두를 절대로 바꾸는 것은 NOAH 프록시이고, §Stance 상 그쪽이
정식 접근 경로다. 그리고 링크가 **실제로 열리는지**(NOAH 가 그 티커를
그리는지)는 여기서 안 잰다 — 리졸버 해석까지가 이 슈트의 범위다.

⚠️ 붙이지 않은 자리 **셋**: 레퍼런스북 **미매칭 후보**(아직 그 품목의 상장사로
확정되지 않았고 칩의 주 동작이 '반영' 버튼) · **DART 보강 후보**(셀이 회사명을
콤마로 이은 한 문자열이라 칩으로 쪼개면 그 셀 textContent 를 읽는 CSV 경로가
바뀐다) · 회사별 섹션 **부제**(`stocksSubtitle` — `관련종목: A · B 외 3개` 는
잘린 요약 줄이고, **같은 종목이 바로 아래 모달 칩에서 링크된다**). 셋 다 값이
아니라 **범위** 판단이므로 여기 적어 둔다(#43). 처음에 '둘' 이라 적어 부제를
빠뜨렸다 — 독립 리뷰가 잡았다(#45 총계와 소계가 다른 모집단을 세면 갈라진다).

⚠️ **못 보는 축 하나 더**(#274): `esc(href)`·`_html.escape(href)` 는 오늘의
유일한 생산자(`lookup_href`·`stockHref`)가 퍼센트 인코딩만 내보내므로 **제품
경로에서는 no-op** 이다. 그래서 두 헬퍼(`linked_name`·`slLink`)를 **직접**
태워 계약을 잰다 — 시그니처가 "아무 href 나 받는다" 인 이상 그 계약은 실재하고,
도달 경로 없는 가드는 가드가 아니다(#291·#373 없는 계약을 지어내지도 말 것).

## #400 — 혼합시장 보드의 한국 상장사 (`trade/tests/test_stock_link.py`)

#399 의 `local=` 은 **보드가 선언하는** 축인데, 보드의 나라는 교역 상대국이지
상장 시장이 아니다 — 말레이시아 보드에 `삼성SDI (006400)`, 중국 보드에
`Taiyo Yuden (6976)` 이 온다(2026-09-22 실측 57장 중 3장이 미링크).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ⑨ 거래소 대조 | **이름·코드가 둘 다** 맞을 때만 링크(#25) — 코드 불일치 · 이름 부재 · 마스터 부재 셋을 전부 음성으로 | `BoardRenderTests::test_mixed_market_board_links_a_korean_listing_when_the_exchange_confirms` |
| ⑨-c 오라클 | 신원은 **거래소 목록**이 답한다 — 시세 사다리(`resolve_codes`)를 **일부러 살려 두고** 결과가 마스터 값인지 본다 | `QueryRuleTests::test_the_identity_oracle_is_the_exchange_list_not_the_price_ladder` |
| ⑨-d 이름 정규화 | 표기 변형(`Sk하이닉스`)·내부 `\xa0`·내부 공백을 마스터 키와 맞춘다 | `::test_kr_codes_answers_with_the_caller_s_own_key` |
| ⑨-b 전시장 | 그 케이스를 **네 보드 전수**(my·cn·jp·twr)로 — 배선을 한 곳만 떼는 변형이 나머지를 통과한다(#291 실측 M6·M7 생존) | 같은 테스트의 `boards` 루프 |
| ⑩ 대조 수단 부재 | 일본 코드는 KRX 축에 닿지 않는다 = 확인 축이 KR 전용(#165 지어내지 않는다) | `::test_a_tokyo_code_outside_the_japan_board_stays_plain` |
| ⑪ 조회 범위·횟수 | 맨 6자리 행만, 페이지당 1회 — **네 보드 전수**, 결과가 아니라 **인자**로(#61·#113·#91b) | `::test_mixed_board_asks_the_exchange_only_about_bare_six_digit_rows` |
| ⑫ 리졸버 격리 | `setUp` 이 **클래스 전체**를 경계 격리하는가 — 모양이 아니라 결과로(#313) | `::test_the_resolver_is_boundary_isolated_in_this_class` |

⚠️ **왜 `setUp` 인가.** 보드 넷이 리졸버를 타게 되면서 이 클래스의 **모든**
테스트가 운영자 `~/.trade` 상태를 읽게 됐다 — `_render` 헬퍼에만 넣으면
`render_html` 을 직접 부르는 테스트(일본 보드)가 샌다. 규율로 네 번 진
자리라 클래스 진입점에 둔다(#30·#312·#344·#384·#399·#119).

⚠️ **못 보는 축**(#274): 다른 시장 회사가 KRX 상장사와 이름이 **정확히** 같고
캡션 코드까지 그 KRX 코드와 같으면 통과한다. 6자리·이름 **동시 완전일치**라
관측된 적은 없지만 재지 않았으므로 없다고 하지 않는다(#165). 그리고 이
보드들에 한국 상장사가 얼마나 자주 오는지도 안 쟀다 — 오늘 실측이 3장이다.

⚠️ **오라클을 왜 바꿨나**(독립 리뷰 2026-09-22 Blocking). 처음엔 `kr_codes` 가
`price_provider.resolve_codes` 를 탔다 — 그 사다리 1단 `_DIRECT_CODES` 가
`코오롱플라스틱 → 120110`(코오롱인더스트리) 처럼 상장사를 **모회사로** 바꾼다.
시세엔 옳은 대용이지만 신원엔 양방향으로 틀린다(실측): 캡션이 진짜 코드
138490 이면 대조가 어긋나 멀쩡한 상장사가 평문이 되고, 대용 코드 120110 이면
확인을 통과해 **남의 회사 분석 화면**이 열린다. 지금은 `_load_krx_master` +
`_NAME_ALIASES`(표기 변형이라 신원을 안 바꾼다)만 본다. 운영자 `/map` 은
의도(신원 ↔ 시세대용)를 가를 수 없어 보지 않는다(#165).

⚠️ 테스트 스텁도 **신원 경계**(`_stub_master`)로 옮겼고 시세 사다리는 같이
막는다 — 오라클을 되돌리는 변형이 운영자 홈 상태로 우연히 통과하는 길을
없앤다(#139 2차 그물). 뮤테이션 8종 전부 CAUGHT.

## #401 — 일본 마스터 프로브 + 자식 프로세스 그물 (`trade/tests/test_jp_master_probe.py` 33건 · `tests/test_regression.py` 2건)

#400 이 남긴 자리 — 일본 상장사는 대조할 목록이 없어 평문이다. 어떤 원천이
**코드→이름**을 주는지 **재기만** 하는 프로브를 먼저 심었다(#151·#345 이름을
추측해 배선하면 죽은 경로를 배포한다). 샌드박스는 yahoo·jpx 를 프록시가 막아
외부를 한 줄도 못 재므로 판정은 VM 실행이 한다.

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 제품 술어 | 코드 모양을 **복제하지 않고 import** 한다 — 제품은 `285A` 를 링크하는데 `^\d{4}$` 를 복제하면 못 센다(#35·#38) | `BoardScanTests::test_scan_uses_the_product_code_shape_not_a_narrower_copy` |
| ② 보드 전수 | 표 이름을 박지 않고 `sqlite_master` 에서 고른다(#24) | `::test_scan_reads_every_company_board_not_one_hardcoded_table` |
| ③ 읽기 실패 | 삼키면 '보드에 없다' 와 '못 읽었다' 가 같은 화면이 된다(#82·#143) | `::test_an_unreadable_board_is_reported_not_swallowed` |
| ④ 시장 선언 | `local="XX"` 를 **AST 키워드 인자**로 — 소스 문자열은 독스트링이 대신 만족시킨다(#59b) | `DeclaringMarketTests::test_a_docstring_mentioning_local_does_not_count_as_a_declaration` |
| ⑤ 계수 정직성 | 전부 실패한 단계를 '쟀다' 로 세면 rc 가 거짓 ✅ 가 된다(#54) | `EntrypointTests::test_a_successful_step_four_adds_exactly_one_measured_step` · `::test_rc_is_one_when_nothing_could_be_measured` |
| ⑥ 자른 사실 | 상한에 걸리면 **몇 개를 뺐는지** 말한다(#45) | `::test_the_cap_says_how_many_it_left_out` |
| ⑦ HTTP vs 파싱 | 403 을 '표본 파싱 불가' 라 적으면 원천을 고치러 간다(#82) | `::test_step_six_blames_http_not_parsing_when_the_file_is_not_200` |
| ⑧ 표본 범위 | 후보 페이지마다 하나씩 — 日 한 쪽만 보면 "영문 목록이 있나"가 안 닫힌다(#143·#156) | `::test_step_six_samples_one_file_per_candidate_page` |
| ⑨ 쓰기 경계 | DB **내용·mtime** 불변. SQLite 곁파일(`-shm`/`-wal`)은 예외로 **명시**한다(#264·#286) | `::test_the_probe_leaves_every_db_byte_and_mtime_untouched` |
| ⑩ 자식 그물 | 루트 conftest 의 소켓 패치는 **이 프로세스만** 덮는다 — 자식도 막히는가(리터럴 IP 로) | `tests/test_regression.py::TestNoOutboundHttpInTests20260911::test_child_processes_are_blocked_too` |
| ⑪ 과잉 차단 금지 | 루프백은 통과 · 기존 `sitecustomize` 를 **가리지 않는다** — 실행한 경로를 **값으로**(#25·#91b) | `::test_child_guard_keeps_loopback_and_the_original_sitecustomize` |

⚠️ **왜 값으로 재나(⑪).** 첫 판은 `'sitecustomize' in sys.modules` 로 쟀는데
**우리 것**이 들어와도 참이라 체이닝을 지워도 통과했다(뮤테이션 생존 실측).
자식이 실행한 원본 경로를 `sitecustomize.ORIGINAL` 로 남겨 그 값을 본다.

⚠️ **못 보는 축**(#274): 파이썬이 아닌 자식(curl·git), `-I`/`-E`/`-S` 로 띄운
파이썬, 그리고 `env=` 를 직접 조립해 넘기는 호출은 `PYTHONPATH`·`site` 를 안
읽어 ⑩ 의 그물 밖이다. 그리고 프로브의
지문(`banner`)은 v2 에선 **이 파일 하나**를 쟀다 — v3 에서 ⑦ 의 판정이 제품
모듈로 가며 범위를 같이 넓혔다(아래 JPX 마스터 절 ⑪).

## JPX 상장 마스터 — 혼합 보드의 도쿄 상장사 딥링크 (`trade/tests/test_jpx_master.py` 37건 · `test_stock_link.py` +9 · `test_jp_master_probe.py` +9)

`jp_master_probe` v2 VM 실측(2026-09-23)으로 원천을 골랐다: JPX 영문
「その他統計資料」 `data_e.xlsx`(`Local Code` · `Name (English)` · `Effective Date`).
④ yfinance 도 12/12 이름을 줬지만 종목마다 1콜이고 트레이드 venv 엔 없다(②).
`build_jpx_codes --if-stale` 가 **제 유닛**(`trade-bot-jpx-codes`, 6시간 점검)에서
주 1회 `~/.trade/jpx_codes.json` 을 만들고, 혼합 보드(cns·cni·tws·mys)는
`stock_link.jp_names` → `jp_confirms` 로 **코드와 이름이 둘 다** 맞을 때만
`<코드>.T` 링크를 건다(4자리는 대만 코드와 모양이 같다, #34).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① Excel 모양 | 공유 문자열 · rels 가 가리키는 **비기본 시트**(옆에 미끼 `sheet1.xml`) | `ParserTests::test_the_sheet_is_the_one_the_workbook_points_at` |
| ② 후리가나 | 일본 Excel 의 `<rPh>` 읽기가 이름에 안 붙는다 — 공유·인라인 **둘 다** | `::test_furigana_runs_do_not_leak_into_the_name` · `::test_inline_strings_written_as_runs_are_read` |
| ③ 셀 모양 | 리치 텍스트 런 · openpyxl 의 inlineStr · 깨진 XML 은 이름 붙은 `FetchError`(#82) | `::test_rich_text_runs_are_joined` · `::test_inline_strings_as_openpyxl_writes_them` · `::test_broken_sheet_xml_is_a_named_fetch_error` |
| ④ 기준일 | **가장 늦은** `Effective Date` — 전 행 같은 날 픽스처로는 안 잡혔다(M8 생존, #91c) | `::test_effective_date_is_the_latest_row_not_the_first` |
| ⑤ 파일 고르기 | 변경분(`jyoujyou(updated)_e.xlsx`)을 전 목록으로 집지 않는다(#45) | `FetchTests::test_the_updates_file_is_not_mistaken_for_the_full_list` |
| ⑥ 폴백 고지 | 페이지에서 못 찾으면 실측 주소로 가되 **그렇다고 말한다**(#42a) | `::test_missing_link_falls_back_to_the_measured_url_and_says_so` |
| ⑦ 시간 예산 | 소켓 타임아웃은 끊긴 시간만 잰다 — 흘러오는 몸통을 **총 30초**에서 끊는다 · 크기 상한 · HTTP 오류는 상태로(#116) | `HttpBudgetTests::*` |
| ⑧ 빌더 안전 | 하한(#280) · 실패 뒤 6시간 쉼 후 재시도(#303·#178) · **시도 전** '시도 중' 기록(강제 종료도 쉬게) · 쓰기 실패는 실제 사유로 덮는다 · **쓸 수 없는** 신선 파일은 재빌드(#25) · 어떤 예외든 rc 0 + 경고(#116·#12) | `BuilderTests::*` |
| ⑨ 배선 | **제 유닛·타이머**(refresh 와 시간 예산을 안 나눈다, #116) · 설치 직후 첫 실행(`OnActiveSec`) · 트레이드 venv · **표준 라이브러리만** import(전수, #24) | `DeployWiringTests::*` |
| ⑩ 확인 규칙 | 법인형태를 떼고 **같거나** 실측한 `holdings` 꼬리만 더 붙음 — `Tokyo`≠`Tokyo Electron`, `SoftBank Corp.`≠`SoftBank Group`, 캡션이 더 김, 글자 단위, 재지 않은 약어 | `QueryRuleTests::test_jp_confirms_prefix_rule` · `::test_name_tokens_keep_group_and_holdings` |
| ⑪ 키·가시성 | 키는 정규화한 코드(`'6976 '` 행) · 목록을 못 불러 평문이 되면 **경고 한 번** — KRX 형제도(#12·#38) | `::test_jp_names_keys_are_normalized_codes` · `::test_a_failing_identity_list_is_logged_not_silent` · `::test_a_failing_krx_list_is_logged_too` |
| ⑫ 네 보드 E2E | cns·cni·tws·mys — 확인/이름 불일치/코드 불일치/목록 없음, 그리고 페이지당 1회 | `BoardRenderTests::test_mixed_market_board_links_a_tokyo_listing_when_the_jpx_list_confirms` · `::test_the_jpx_list_is_read_once_per_page` |
| ⑬ TWSE 월매출 제외 | 발행사가 전부 대만 상장이라 도쿄 확인은 **틀린 링크만** 낼 수 있다 — 목록을 열지도 않는다(데이터 소스 사유) | `::test_the_twse_revenue_board_never_asks_the_jpx_list` |
| ⑭ 프로브 ⑦ | 마스터로 **제품 규칙 그대로**(#35) · 대조 0건은 잰 것이 아니다(#54) · 못 읽은 파일을 '안 돌았다' 로 말하지 않는다 · 지문이 판정 모듈까지 덮는다(#364) | `StepSevenTests::*` · `FingerprintScopeTests::*` |

⚠️ **픽스처는 재구성이다**(#155·#334): Excel 모양 xlsx 는 OOXML 명세로 만든
것이고, 목록 값의 대소문자·법인형태(`TAIYO YUDEN CO.,LTD.`)는 JPX 실측 행
(`KYOKUYO CO.,LTD.`)의 모양을 따랐다. 실물 첫 대조는 VM 빌드 로그(`버림 N`)와
프로브 ⑦ 이 한다.
⚠️ **못 보는 축**(#274): 다른 거래소 회사가 **같은 4자리**를 쓰고 법인형태를 뗀
영문명까지 도쿄 회사와 같으면 통과한다(관측 없음, 재지 않음). JPX 는 월 1회
갱신이라 그 사이 신규 상장은 평문이다(틀린 링크가 아니라 없는 링크).

## #403 — 파서가 생기기 전에 버려진 캡션의 자동 회수 (`trade/tests/test_badonion_sources.py::TestSyncRecoveryWindow20260924` 31건 · `trade/tests/test_backfill_badonion_sync.py` 71건 — 그중 #404 몫 7건 · 2026-09-24 5차 리뷰 뒤 실측)

사용자가 2026-09-16 채널에서 본 한국 수입 회사별 캡션(텔레칩스)이 09-24 까지
보드에 없었다. 관련성 필터 = 파서라 파서 배포 전 캡션은 리스너가 버리고, 6시간
동기화는 최근 3일만 본다. 나는 09-22 에 그걸 '원천 미게시' 로 오판했다 — dry-run
이 **파서는 받는데 아직 inbox 에 없는 유닛**을 계수로만 셌기 때문이다. 원인 갈래
(포워드된 적 없음 / 파서가 실물을 거부 / 창·게시일)는 배포 뒤
`--dry-run --since 2026-08-20 --find 텔레칩스` 가 **어디로** 갔는지 말하고, irrelevant
면 그 출력이 찍는 `diagnose_badonion --since … --grep …` 이 **왜** 버려졌는지 찍는다
(2차 리뷰 — `--find` 하나로 원인이 갈린다는 첫 판 서술은 과대 주장이었다).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 창 판정 | 기록 없음·지문 변경 → 40일(`record=True`) · 같은 지문 → 3일 · 회수 한 번 뒤 기본 창으로 수렴(#171) · 3/40/3회/100유닛은 **고른 값**이라 리터럴로(#66) | `TestSyncRecoveryWindow20260924::test_first_run_without_a_record_scans_the_recovery_window` · `::test_recovery_happens_once_then_settles_to_the_default` · `::test_default_and_recovery_windows_are_the_chosen_contract` |
| ② 사유 | 기록이 없으면 '바뀌었다' 를 주장하지 않는다(#165) · 못 읽은 기록은 갈래를 이름으로(#82) · 지문을 못 재면 판정 불가라고 말하고 기록하지 않는다(#54) | `::test_an_unreadable_record_is_named_and_not_trusted` · `::test_an_unknown_fingerprint_is_said_and_never_recorded` |
| ③ 명시 창 | `--since`·`--lookback-days`(0 포함)·`--to` 는 그 창 그대로 · 둘 다 주면 **`--since` 가 이긴다**(백필과 같은 우선순위, 리뷰 M2) · 지금까지 40일을 **덮을 때만** 성공 뒤 기록(#171) · 안 덮는 창엔 지문도 안 잰다 · 시계는 주입(#249) | `::test_an_explicit_narrow_window_neither_recovers_nor_records` · `::test_an_explicit_window_that_covers_the_recovery_window_records` · `::test_since_wins_over_lookback_like_the_backfill_does` · `::test_the_plan_computes_the_real_fingerprint_when_not_given` |
| ④ 지문 범위 | **전이 폐포**(어댑터 → 엔진 → 두 단계 아래, #365) · 무관 모듈은 안 흔든다 · 상대 import · `import a.b` 문 · 패키지 `__init__.py` 코드 · 뿌리 누락·문법 오류면 "" (#364) · 뿌리는 레지스트리에서 파생(#24) | `::test_the_fingerprint_follows_imports_transitively` · `::test_relative_imports_are_followed` · `::test_plain_import_statements_are_followed` · `::test_package_init_code_is_covered` · `::test_a_missing_or_broken_module_means_no_fingerprint` · `::test_roots_are_derived_from_the_registry` |
| ⑤ 설명만 고친 배포 | 주석·독스트링 변경은 지문을 안 바꾼다 — 코드 변경은 바꾼다(#266) | `::test_the_fingerprint_ignores_comments_and_docstrings` |
| ⑥ 포워드할 유닛 줄 | 어느 소스가 받는지 레지스트리 순서로 · 앨범의 캡션 없는 멤버 · 무관 캡션은 `(없음)` | `::test_unit_labels_names_every_source_in_registry_order` |
| ⑦ 일부 실패한 회수 | 포워드가 실패한 회수는 기록 안 함(일시 장애도 같은 경로, 리뷰 M1) · 옛 지문 보존 → 다음 틱이 다시 40일 · 사유가 **실제 횟수**를 말한다(2차 S17) · 같은 지문 3회째 실행에도 남으면 기록 — 실행별로 세므로 '영구 실패' 로 단정하지 않고 '재시도 상한' 이라 말하며, 호출부가 준 **못 보낸 id·수동 명령**을 싣는다(4차 리뷰 M2 — 옛 판이 가리킨 로그 줄 둘은 FloodWait 중단엔 없었다, #292·#371) · 재시도가 남은 실행엔 싣지 않는다 · 지문이 바뀌면 횟수 새로 · **지문이 이미 기록돼 있어도** 이 지문의 재시도 표식이 있으면 40일을 다시 연다 — 다른 지문의 표식으론 안 연다(2차 P2) · 옛 지문의 표식만 남으면 그 갈래를 이름으로(#82) · 횟수가 깨져도(`"x"`·null·Infinity·음수·배열) 안 던지고 **재시도 사실은 버리지 않는다**(2차 P6) · 교체가 실패하면 옛 기록이 한 바이트도 안 바뀐다 — 원자성을 **잰다**(2차 S11; 옛 테스트는 .tmp 잔존만 봤다) · 다른 모듈 안 빌림(리뷰 L3) · **3차 리뷰**: 포워드 **도중 중단된** 회수도 횟수에 센다 — 사유는 '포워드 실패 N건' 이 아니라 중단 사유(FloodWait 중단은 실패 0건일 수 있다, #292) → **4차 리뷰 M2**: 긴 FloodWait 중단은 표식만 남기고 안 센다(저장 횟수가 상한 이상이어도 포기 안 함 · 그 뒤 센 실행은 이어서 센다, #279) → **5차 리뷰 B**: 4차 반영분이 같이 안 세던 '진전 있는 중단' 을 센다 — 포워드된 사본이 inbox 에 안 닿으면 같은 유닛을 매 틱 다시 보내며 영영 안 셌다(그 인자를 지웠다 — 되살리면 TypeError) · 표식에 중단 여부를 싣고 사유가 '중단돼'·'실패가 남아'·옛 표식(단정 안 함)과 센 적 없는 0·못 읽은 횟수를 가른다 — 셈과 사유가 **같은 판정**(`_count_readable`)으로 읽는다(5차 리뷰 — 옛 판은 `"0"` 을 셈에선 0 으로, 사유에선 '못 읽었다' 로 읽었다 · bool 은 못 읽은 값) · 기록 모양이 다르면(`relevance_fp` 가 문자열 아님 · `retry` 가 dict 아님) '형식이 다르다' 고 말하고 옛 지문·재시도로 읽지 않는다(S11·S29) | `::test_an_aborted_run_is_counted_and_named_by_its_reason` · `::test_a_foreign_shaped_record_is_named_not_quoted` · `::test_a_partly_failed_recovery_is_retried_a_bounded_number_of_times` · `::test_retries_count_per_fingerprint_and_a_clean_run_records_at_once` · `::test_a_retry_marker_reopens_the_window_even_when_the_fp_is_recorded` · `::test_a_stale_marker_of_another_fingerprint_is_named` · `::test_a_broken_retry_count_neither_crashes_nor_drops_the_retry` · `::test_a_failed_replace_leaves_the_old_state_intact` · `::test_the_state_write_is_atomic_and_needs_no_other_module` · `::test_the_give_up_message_carries_what_was_not_forwarded` · `::test_which_runs_count_toward_the_retry_limit` · `::test_an_uncounted_abort_keeps_the_retry_but_not_the_count` · `::test_the_retry_reason_says_how_the_last_run_ended` |
| ⑧ 자동 회수 상한 | 자동 회수만 100유닛에서 멈추고 알린다 — 명시 창은 상한 밖(리뷰 L5) | `::test_only_the_automatic_recovery_is_marked_as_one` |
| ⑨ `main()` E2E | 가짜 telethon(monkeypatch)·사설 모듈로 **실제 `main()`** 을 태운다: 첫 실행 40일 회수 + 기록(+ 기록했다는 로그) → 둘째 실행 3일(20일 전 캡션에 안 닿음) · dry-run·`--show-irrelevant` 단독은 **기록·포워드 없음**(#264) · 시작 실패·후보 상한(rc 2)은 기록 안 함 + 알림이 멈추는 법을 적음 · 일부 포워드 실패 → 재시도 2회 뒤 3회째 기록 · 좁은 명시 창(`--since`·`--to`·둘 다)·`--lookback-days 0` 은 기록 안 함 · `--since ""` 는 기본 창(리뷰 L1) · 40일을 덮는 명시 창은 기록 · 자동 회수 상한과 명시 창(알림의 명시 실행 안내가 회수 창 일수인지, 2차 B32) · 기록 쓰기 실패는 경고 + rc 0 — OSError 밖의 예외도(2차 P6) — 판정 뒤로 미룬 알림은 그래도 가고 판정을 못 붙인 이유를 적는다(4차 리뷰 뒤 셀프리뷰, #43) · 지문이 바뀌면 다시 회수 · **2차 리뷰**: 빈 `--find`(`""`·공백)는 접속 전에 거부(P1 — 옛 판은 실제 동기화) · 지문이 기록된 뒤 명시 회수가 일부 실패하면 다음 자동 실행이 40일을 다시 훑는다(P2) · dry-run 은 후보 상한·회수 상한에서 멈추지도 알리지도 않고, 시작 실패도 폰에 알리지 않는다(P11·B5b — 타이머 장애로 읽힌다, #82) · dry-run 로그는 '기록한다' 를 약속하지 않는다(P12) · 상한은 '넘으면'(B4) · 사람이 명시한 창의 중단 알림엔 '자동 회수' 안내가 없다(B6) · `--to ""` 는 기본 창(B18) · 회수 상한 알림의 라벨은 HTML 이스케이프(B23, 실수 #7) · dry-run 류는 라이브 세션의 **복사본**으로 접속하고 끝나면 지운다 — 원본이 없거나 복사가 실패하면 라이브 경로 + 경고(가짜 클라이언트가 세션 파일을 실제로 건드려 반대 증거까지 잰다, #25) · **3차 리뷰**: 첫 회수가 흩어진 실패로 rc 0 → 남은 실패만 연달아 와도 상한 안에 기록된다(Medium 재현 — 옛 판은 6시간마다 40일 재스캔 + 중단 알림이 끝없이 · 5차 리뷰부터 자동 회수는 연속 실패로 끊지 않고 rc 0 으로 끝까지 시도한다) · 후보 상한 알림은 도중 중단 중 **긴 FloodWait 만** 안 센다고 적는다(4·5차) · 인증이 풀린 **복사본에는 로그인하지 않는다**(L2 — 라이브는 로그인 흐름) · 원본이 없으면 경로·cwd 를 경고(L3) · 복사본 접속 줄은 어느 파일인지(B06) · 형제 `diagnose_badonion` 도 **같은 함수**로 복사하고, 인증이 풀린 복사본에선 처방과 함께 rc 1 (트레이스백 아님, #38) · 상한과 **같은** 수는 넘은 게 아니다(B16·B43) · dry-run 단서는 기록을 약속할 때만(B34·B35) · `--find` 단독도 dry-run 강제를 말한다(B37) · dry-run 시작 실패의 **판정 줄**이 갈래를 말한다 — 트레이스백 줄이 아니라(B44) · **4차 리뷰**: FloodWait 중단을 몇 번 해도 회수를 포기하지 않고 풀리면 전부 보낸다(R2) · 실행마다 조금씩 나아가다 FloodWait 에 끊기는 회수는 포기하지 않는다(R8 — FloodWait 을 안 세는 규약이 지킨다) · 사람이 연 창이 연속 실패로 끊긴 3회째에 포기하면 그 줄이 '중단' 이라 말하고 **실패한** id 와 **시도 못 한** id 를 갈라(5차 리뷰 C) 명령과 함께 싣고, 그 명령을 **dry-run 으로** 돌려 그 캡션들이 포워드 후보에 드는지 잰다 — 날짜를 서로 다른 날로 벌려 가장 이른 날인지 잰다(S04·#91c) · 포기는 경고 · 알림은 실행당 **한 번**, 판정(N/3·세지 않음·포기)을 붙여서(L6) · 자동 회수의 중단 알림엔 '같은 명령으로 재실행' 이 없다(판정이 말한다) · FloodWait 중단 알림엔 'systemic' 해명이 없다(5차 리뷰에서 그 해명 자체를 지웠다 — 자동 회수가 연속 실패로 끊지 않는다) · 지문이 기록된 뒤의 명시 회수가 FloodWait 에 끊기면 다음 자동 동기화가 이어 받는다 · `run()` → `main()` stats 계약(FloodWait 은 그 유닛부터, 연속 실패는 다음 유닛부터 못 보낸 것) · 두 목록은 각각 20개에서 자르고 나머지 수를 말한다 — 딱 20개면 '외 0건' 을 안 붙인다(#45) · 처방 예외의 시작 실패는 처방을 한 번만 싣고(L4) 트레이스백 없이 저널에 한 줄 남긴다 — 예상 못 한 예외는 여전히 트레이스백(L5·반대 증거) · 형제 진단은 원본이 없으면 라이브 경로로 로그인한다(D02) · **5차 리뷰**: 자동 회수는 연속 실패로 끊지 않는다 — 실패 덩어리 뒤의 유닛도 같은 실행에서 시도하고, 포기할 때는 실제로 실패한 것만 적는다(C 재현) · 포워드된 사본이 inbox 에 끝내 안 닿아도 재시도 상한 안에서 멈추고 다시 보낸 횟수도 유계다(B 재현) · 사람이 연 창은 여전히 연속 실패에서 끊는다(반대 증거) · `finally` 의 disconnect 가 던져도 rc 와 미룬 알림을 지킨다(E) · 기록 쓰기가 실패하면 다음 창을 단정하지 않는다 — 로그·알림이 같은 두 갈래 문장이다(F) · 완료 알림은 스킵된 유닛을 '영구실패' 로 단정하지 않는다 — 재시도 판정(N/3)이 같은 통에 붙는다(배포전 셀프리뷰 — L6 이 판정을 붙인 뒤 한 통이 두 말을 했다, #165) | `trade/tests/test_backfill_badonion_sync.py::*` |
| ⑩ `--find` | 캡션 **전문**에서 찾아 to-forward·irrelevant·already-in-inbox·ignored 네 갈래를 한 번에 — 갈래마다 **어느 글**이 실렸는지까지(2차 B8·B9) · 한 유닛은 한 갈래에 한 번(B16) · 찾았으면 '없다' 줄이 없다(B30) · 없으면 창과 **훑은 수**(후보 수가 아니다)를 정확히(B15 — 무시 목록 글·`--to` 뒤 글로 픽스처를 세게, #91c) · 머리 160자 너머도(B10) · 원문 `raw_text` 와 `text` 둘 다 대소문자 무시(형제 `diagnose_badonion._matches` 와 같은 규약) · 앨범 모든 멤버(B27) · 어느 갈래에서 찾았든 '없다' 고 안 한다(B29) · irrelevant 면 형제 진단 명령을 찍되 **가장 이른 irrelevant 유닛의 날짜**부터(그 도구는 `--since` 부터 1000개만 훑는다 — 3차 B22), 셸 인용, 플래그는 형제 argparse 에 실제로 있는 것만(AST, #371) · **3차 리뷰**: 안내 명령을 형제 `main()` 으로 **그대로 실행**해 그 캡션을 찍는지 잰다 — `cd ~/stock-trade &&` · 운영 유닛 ExecStart 와 같은 venv · 대시로 시작하는 검색어는 `--grep=-KY` 로 붙인다(L1·B45~47) · 무시 목록·inbox 에서만 찾았으면 안내 없음(B23) · 링크 엔티티처럼 `text` 에만 있는 글자(B09) · 두 텍스트의 이음매에서 생긴 낱말은 안 찾는다(B10) · 갈래별 수를 한 줄로(L4) · 읽기 전용 | `test_backfill_badonion_sync.py::test_find_names_where_each_caption_went` · `::test_find_reads_past_the_head_and_both_texts_case_insensitively` · `::test_find_searches_every_album_member` · `::test_a_hit_in_any_branch_is_not_reported_as_missing` · `::test_a_miss_names_the_exact_window_and_how_many_it_read` · `::test_find_points_at_the_sibling_that_says_why_a_caption_was_dropped` · `::test_the_pointer_is_a_command_that_runs_and_reaches_the_caption` · `::test_the_pointer_starts_at_the_earliest_dropped_caption` · `::test_no_pointer_when_the_filter_dropped_nothing` · `::test_find_sees_what_only_the_markdown_text_carries` · `::test_find_does_not_match_across_the_seam_of_the_two_texts` |

⚠️ **못 보는 축**(#274): 지문은 **디스크의 코드**를 잰다 — 실제로 캡션을 받는지(파서
의미)는 안 잰다. 그래서 필터가 쓰는 모듈 **어디든**(렌더·시세 조회 포함) 바뀐 배포도
40일 스캔을 한 번 부른다(값싸다: 채널 히스토리 몇 쪽, 포워드는 새로 걸리는 것만).
파이썬 마이너 버전을 올려도 `ast.dump` 모양이 바뀌어 회수가 한 번 더 돈다(무해).
반대로 파서가 **같은 코드로 다른 캡션을 받게 되는 경우**(외부 데이터 변화)는 지문이
안 바뀌어 회수가 안 걸린다 — 그때는 `--since` 로 사람이 연다. E2E 의 kri 캡션은
스크린샷 재구성이다(#155). 포워드 실패의 일시/영구는 갈라 재지 않는다 — 횟수로
묶는다(예외 이름 열거는 새 오류를 못 잡는다, #24). 세션 복사본 테스트의 가짜
클라이언트는 세션 파일을 **덧쓰는 흉내**만 낸다(로그인도 파일 쓰기로 흉내) — 진짜
SQLite 잠금 경합은 재지 않는다. 형제 `diagnose_badonion` 은 같은 가짜 telethon 위에서
실제로 태운다(3차 리뷰 — 옛 판은 플래그 **존재**만 AST 로 쟀다). 다만 진짜 telethon 의
`iter_messages`(limit·reverse) 동작은 가짜의 흉내다. 수렴은 끝낸 실행과 FloodWait 이
아닌 중단을 센다 — 긴 FloodWait 중단만 세지 않는다. 프로세스가 죽은 실행(systemd 타임아웃
kill — 유닛 `TimeoutStartSec=600` 과 FloodWait 상한 600초가 겹친다, 4차 리뷰 L8 미반영)은
`finish_recovery` 에 닿지 못해 셈도 표식도 남기지 않는다 — 기록 전의 자동 회수면 다음 틱이
다시 넓게 훑지만, 지문이 이미 기록된 뒤의 명시 회수가 죽으면 다음 자동 동기화는 기본 창으로
돌아간다. FloodWait 중단이 끝없이 반복되지 않는다는 근거(제한은 풀린다)는 재지 않은
가정이다 — 텔레그램이 매 틱 긴 제한을 거는 동안엔 6시간마다 중단 알림이 온다(조용하지는
않다). 자동 회수는 연속 실패로 끊지 않으므로 체계적 장애(쓰기 권한 등)에서도 한 실행이
최대 100유닛을 전부 시도한다 — 그 비용은 유닛 상한이 묶고, 장애는 '전체 실패' 완료 알림과
재시도 상한이 잡는다.

## #404 — 세션 형식 가드: 옛 telethon 이 새 형식 세션을 생성자에서 조용히 못 열었다 (`trade/tests/test_tg_session_format.py` 35건 · `trade/tests/test_backfill_badonion_sync.py` 7건 · 2026-09-24 5차 리뷰 뒤 실측)

VM 실측(2026-09-24): 운영 `.backfill-venv`(telethon 1.36.0 = 세션 DB v7)가 v8 로 올라간
`.badonion-session` 을 열다 `TelegramClient(...)` **생성자**에서 `too many values to unpack
(expected 5)` 로 죽었다 — 생성이 알림 `try` 밖이라 6시간 동기화는 트레이스백으로만 끝났다.
더 새 telethon(상한 없는 `.venv`)이 한 번 연 것이 유력한 경로다(그 판은 아직 안 쟀다).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 형식 측정 | 세션 DB 버전을 **읽기 전용**(`mode=ro`)으로 · 없는 파일·쓰레기·빈 파일·**version 행이 없는 표**는 None · **핫 저널을 되돌리지 않는다** — 자식 프로세스로 쓰다 죽은 트랜잭션을 만들어 파일 바이트·`-journal` 이 그대로인지 잰다(4차 리뷰 T05·T06) · `.session` 이름의 **다른** SQLite 는 version 칸이 정수가 아니어도 던지지 않고 못 잰 사유를 말한다(5차 리뷰 T05) · 설치된 telethon 판·형식은 가정이 아니라 측정 | `test_tg_session_format.py::test_the_session_version_is_read_read_only` · `::test_a_missing_or_foreign_file_is_not_a_version` · `::test_an_empty_version_table_is_not_a_version` · `::test_a_foreign_version_table_is_not_a_version` · `::test_measuring_never_rolls_back_a_hot_journal` · `::test_the_installed_telethon_format_is_measured_not_assumed` |
| ② 고정판 | 핀의 단일 출처는 운영 venv 를 까는 `trade/scripts/requirements.txt` · 실제 핀이 VM 에서 본 형식(v8)을 읽는다 | `::test_the_pin_is_read_from_the_file_the_production_venv_installs` · `::test_the_pin_reads_the_session_format_we_found_on_the_vm` |
| ③ 판정 | 파일 형식 > 라이브러리 형식이면 막고 **깔 판**을 말한다 — 운영 venv 면 그 venv 에 고정판을(L1 — 이미 있는 사람에게 '그 venv 로 돌려라' 는 처방이 아니다), 아니면 운영 venv 를, 고정판도 못 읽으면 핀을 올리라고, 핀을 못 읽으면 `None` 을 고정판처럼 적지 않는다(L2) · **운영** 세션을 올리는 것은 **운영 venv 가 고정판일 때만** — 운영 venv 가 아니면 판이 같아도 막는다(4차 리뷰 M1 · 판별은 판이 아니라 인터프리터 경로) · 복사본은 허용 · 같거나 못 재면 막지 않되 **경고로 말한다**(L3 — 파일 못 읽음·telethon 판 못 잼·운영 venv 인데 핀 없음) · 파일이 없으면(첫 인증) 조용히(#54 는 '말하라' 이지 '멈추라' 가 아니다) · **5차 리뷰 A**: 단 **못 잰 운영 세션**(핫 저널 등)을 **운영 venv 가 아닌** 인터프리터가 열려 하면 막는다 — 운영 venv·복사본·파일 없음은 그대로 통과 · **5차 리뷰 D**: 판은 숫자로 비교한다 — 핀 `1.45` 와 설치판 `1.45.0` 은 같은 판이라 운영 venv 는 올리기를 허용하고, 처방 두 갈래(운영·비운영) 다 이미 깔린 판을 다시 깔라고 하지 않는다 · 숫자가 아닌 판(rc 등)은 문자열 그대로(모르면 다르다) · 운영 venv 판별은 경로의 디렉터리 이름 **전체**(`.backfill-venv-old` 는 운영 아님 · 역슬래시 경로도, T10·T11) | `::test_a_session_newer_than_this_telethon_names_the_fix` · `::test_only_the_production_venv_on_the_pin_may_upgrade_a_live_session` · `::test_matching_or_unmeasurable_formats_never_block_but_say_so` · `::test_an_unmeasurable_live_session_is_closed_to_foreign_interpreters` · `::test_releases_compare_by_number_not_by_spelling` · `::test_a_short_pin_lets_the_production_venv_upgrade` · `::test_the_production_venv_is_recognised_by_its_path_segment` |
| ④ 생성 | 막히면 클라이언트를 **만들지 않는다** · 통과면 인자를 그대로 넘긴다 · 알림 사유는 처방 문장 그대로 · 시작 실패 알림 본문은 처방을 **한 번만**(200자에서 잘라 한 번 더 싣지 않는다, 4차 리뷰 L4) | `::test_the_guard_refuses_before_building_and_passes_through_otherwise` · `::test_the_failure_note_carries_the_prescription` · `::test_the_failure_text_says_a_prescription_once` |
| ⑤ 메커니즘 | 실물 telethon 이 v7 파일을 열면 제 형식으로 올린다 — 가정이 아니라 사고의 메커니즘 · 실물 telethon 을 **고정판으로 둔 채** 운영 venv 가 아닌 경로에서 v7 운영 세션을 가드로 열면 안 올라간다(4차 리뷰 M1 재현 — 옛 판은 판이 같아 통과했다) · **핫 저널이 남은** v7 운영 세션을 비운영 venv 가 가드로 열면 못 잰 채 막히고 파일·저널이 그대로다(5차 리뷰 A 재현 — 옛 판은 '못 잼 → 통과' 라 v8 로 올렸다) | `::test_a_newer_telethon_upgrades_an_old_session_on_open` · `::test_a_same_version_foreign_venv_cannot_upgrade_the_live_session_for_real` · `::test_a_hot_journal_does_not_let_a_foreign_venv_upgrade_the_session_for_real` |
| ⑥ 배선 전수 | 트레이드 운영 코드에서 `TelegramClient` 의 **어떤 별칭·속성 참조도** `guarded_client` 첫 인자 밖으로 안 샌다(디렉터리 전수, #24 — 우회 픽스처로 검사 자체를 잰다, 4차 리뷰) · 가드가 말하는 venv 가 telethon 유닛 ExecStart 의 venv | `::test_the_client_guard_scan_catches_every_evasion` · `::test_no_production_code_builds_a_telegram_client_directly` · `::test_every_telethon_unit_runs_the_venv_the_guard_names` |
| ⑦ 리스너 | 형식 불일치는 알리고 **EX_CONFIG(78)** 로 끝나 재시작 루프를 막는다(두 리스너) · `--auth` 도 가드를 거친다 · 운영 세션을 `live=True` 로 잰다(스파이 — 옛 스텁은 그 인자를 무시해 복사본처럼 재도 통과했다, 4차 리뷰 T19·L03·N02) | `::test_a_listener_with_an_unreadable_session_stops_cleanly_and_says_why` · `::test_interactive_auth_also_goes_through_the_guard` · `::test_a_listener_measures_its_session_as_live` |
| ⑧ 동기화 | 생성자가 던져도 알림 `try` 안(시작 실패 알림 + rc 1, 기록 없음) · dry-run 은 알리지 않는다 · 가드는 **생성 전에** 돈다 · 라이브 경로만 live 로 잰다(형제 진단도, BeOn 동기화·dedup 진단은 운영 세션을 live 로 — E03·Q02) · 처방 예외는 처방을 한 번만 싣고 트레이스백 없이 저널에 한 줄(L4·L5) · BeOn 동기화도 같은 규약 · 동기화 E2E 픽스처는 인터프리터를 **운영 venv 경로**로 둔다 — 가짜 세션 파일은 형식을 못 재므로, 비운영이면 A 가 그 파일을 막는다(픽스처는 운영이 실제로 도는 모양대로, #155) | `test_backfill_badonion_sync.py::test_a_session_this_telethon_cannot_open_pages_instead_of_dying_silently · `::test_a_dry_run_that_cannot_open_the_session_logs_but_does_not_page` · `::test_the_format_guard_runs_before_the_client_is_built` · `::test_only_the_live_session_is_guarded_as_live` · `::test_the_sibling_diagnose_tool_guards_the_live_path_as_live` · `::test_a_prescribed_startup_failure_says_the_prescription_once` · `::test_a_prescribed_startup_failure_logs_no_traceback` · `test_tg_session_format.py::test_the_beon_backfill_pages_on_a_session_it_cannot_open` · `::test_the_beon_backfill_logs_a_prescribed_failure_without_a_traceback` · `::test_the_beon_backfill_measures_its_session_as_live` · `::test_the_dedup_diagnostic_measures_the_live_session_as_live` |
| ⑨ 복사본 로그인 | 복사본(dry-run·진단)은 인증이 풀렸으면 로그인하지 않고 멈춘다 — 라이브는 로그인 흐름을 탄다(처음 인증하는 유일한 길) | `test_tg_session_format.py::test_a_session_copy_is_never_logged_into` |

⚠️ **못 보는 축**(#274): 핀이 **운영 venv 에 깔렸는지**는 안 잰다 — 2026-10-04(#432)
부터는 trade 배포마다 자동 배포(`deploy/trade-auto-update.sh`)가 핀과 설치 마커를 대조해
운영 venv 에 깔고(이 동작을 들여온 배포는 옛 스크립트가 끝까지 돌아 그다음 배포부터)
(그 전엔 pip 를 돌리지 않았다), 설치가 실패했거나 손으로 다른 판을 깐 경우엔 가드가
설치 명령과 함께 알린다. ⑤ 의 세 테스트만 실물 telethon 이고(없는 환경이면 skip) 나머지는 가짜
모듈 위라 진짜 생성자·잠금은 안 잰다. 운영 venv 판별은 **경로 이름**(`/.backfill-venv/`)
이다 — 같은 이름의 다른 디렉터리에서 돌리면 운영으로 본다(그 이름은 운영 유닛만
쓴다는 가정 · ⑥ 이 유닛 ExecStart 와 대조한다). 파이썬이 아닌 자식이나 다른 라이브러리의 상태 파일은 이 가드 밖이다.
형식 측정의 `mode=ro` 는 **핫 저널**(쓰다 죽은 트랜잭션의 `-journal`)이 있을 때만
관측 차이가 난다 — 읽기·쓰기 연결이면 측정이 그 저널을 되돌려 파일을 바꾼다. 3차 라운드엔
회귀가 그 상태를 만들지 않아 `mode=ro` 를 지우는 뮤테이션이 생존했고, 나는 그걸 '동등' 으로
분류했다 — 재지 않은 분류였다(4차 리뷰). 이제 ① 이 핫 저널을 만들어 잰다. **A 는 비운영 인터프리터에서만 막는다** — 운영 venv 는 못 잰
운영 세션을 여전히 경고하고 연다(운영을 멈추지 않는다). 그래서 운영 venv 의 telethon 이
고정판이 **아니면서** 핫 저널이 남은 세션을 여는 조합은 이 가드가 못 막는다 — 그 조합은
재지 않았다(핀이 깔렸는지 안 재는 것과 같은 축이다).

## #406 — '수신 0건' 은 두 갈래다: 봇이 못 받았나, 받고 버렸나 (`trade/tests/test_bot_health.py` 122건 · `trade/tests/test_bot_drop_log.py` 17건 · 2026-09-25)

VM 실측(2026-09-25): 40일 회수가 `forwarded 27 of 27` 인데 32분 뒤에도 inbox 는 그대로였고
trade-bot 저널의 `ingested` 는 0 이었다. 채널·출처 게이트가 로그 없이 버려 그 0 은 '못
받았다' 와 '받고 버렸다' 를 가르지 못했다(원인은 아직 안 쟀다 — 운영 봇이 옛 판이다).
그 뒤 독립 리뷰(a814a77..6f407d9)가 진단 자체의 결함 넷(H1·H2·M1·M2)과 비밀값 넷(M3a~d)·
알림 키(M4)·문서(M5)·Low 여섯·생존 뮤테이션 13종을 짚었다 — 아래 ⑪~⑯ 이 그 반영이다.
2차 독립 리뷰(6b005d9..e5b528a)는 넷을 더 짚었다 — 수 대조가 무관한 수신·버림에 덮여 예외로
놓친 글을 ✅ 로 보냈고(H1), 재시작을 걸친 백필의 옛 프로세스 몫을 버렸고(M2), 매시간 표식이
창을 따라 바뀌어 같은 포워드를 두 번씩 알렸고(L4), 수신용으로 넓힌 저널로 판정까지 했다(L5).
④·⑤·⑧·⑪~⑮ 를 고쳐 적고 ⑰ 을 더했다.
배포 직전 3차 독립 리뷰(e5b528a..abf0836)는 Blocking·High 없이 Medium 넷을 짚었다 — 다른 출처
포워드 버림을 '게이트가 제 일을 한 것' 으로 **단정**했고(M2: 나쁜양파가 재게시한 관련 글도 같은
모양으로 온다), 예외 ❌ 가 스스로 처방한 재포워드로 안 풀렸고(M1: 새 번호), 손으로 돌린 백필이
안 잡히는 메모가 같은 처방을 되풀이하게 했고(M3), 전달 실패한 알림을 '알렸다' 로 기록했다(M4).
Low 로는 원자적 쓰기·번호 상한·재시작 전 예외 필터가 무가드였다(L3·L4) — ④·⑤·⑧·⑫·⑭·⑰ 에 더했다.

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 버림 기록 | 출처 게이트는 건마다 사유(origin 종류·chat·username·허용 목록), 채널 게이트는 채널마다 한 번 · **핸들러를 태워** 잰다(헬퍼만 재면 배선을 떼도 통과, #20) · 받은 글은 버림으로 안 적는다(반대 증거) · 진단 파서가 그 줄의 **필드**(종류·chat·username)까지 읽는다 | `test_bot_drop_log.py::OriginDropLogTests` · `::ChannelDropLogTests` |
| ② 생산자↔소비자 | 봇이 **실제로 찍은 레코드**를 봇의 **실제 포매터**(`_TokenRedactFormatter(_LOG_FORMAT)`)로 저널 줄로 만들어 진단 파서에 태운다 · 봇 시작 줄은 소스의 log.info 형식을 AST 로 꺼내 채운다 · 릴레이 넷의 포워드·접속 줄은 **로깅 형식(`basicConfig(format=…)`)·로거 이름(`getLogger(…)`)·메시지 형식을 전부 소스에서** 꺼낸다(옛 판은 형식·로거 이름을 손으로 적어 구분자·이름 변경이 살아남았다 — 리뷰 P01·P03, #19·#155) | `test_bot_drop_log.py::DropLogIsReadByBotHealthTests` · `test_bot_health.py::test_start_line_parser_reads_the_real_bot_format` · `::test_start_line_old_build_and_unreadable_sets` · `::test_relay_forward_parser_reads_every_real_relay_format` · `::test_relay_run_start_comes_from_the_same_pid_connect_line` |
| ③ 수신 종류·에러 핸들러 | `run_polling` 이 allowed_updates 를 **명시**하고 에러 핸들러를 건다 — `main()` 을 가짜 Application 으로 태워 인자·등록을 본다 | `test_bot_drop_log.py::AllowedUpdatesTests` |
| ④ 대조 | 받음 = 수신 줄 + 출처 게이트 버림(아래 ⑪) · ok · total · partial · 기다릴 만큼 안 지남 · 시각 못 읽음(판정 불가) · 여러 사건이 섞이면 **가장 이른 시작**부터 센다 · 경계(시작과 같은 시각의 수신 · 딱 grace 만큼 지난 포워드) · 사건이 스스로 아는 시작(접속 줄)부터 센다(30분보다 긴 실행 — 2차 리뷰 B07) · 진단의 판정은 **지금 프로세스의 몫**으로만 하고 그 전 누락은 ⚠️ 메모 — 다시 포워드해 받으면 사라진다 · 끝이 재시작과 같은 시각이면 지금 몫(경계 — V04) · **재시작을 걸친 실행**은 잰 시작부터 두 프로세스의 수신을 같이 센다(2차 리뷰 M2 재현: 27건이 다 inbox 에 있는데 '텔레그램이 안 줬다' 로 끝났다) · 30분 **짐작한** 시작은 재시작을 넘지 않는다(재시작 전 누락이 지금 누락으로 둔갑한다) · 그 전 누락 메모는 손으로 돌린 백필이 '포워드' 수에 안 든다는 것과 어느 갈래인지 보는 명령(`FIND_CMD`)을 말한다 — 다시 포워드한 뒤에도 메모가 그대로 남아 같은 처방을 되풀이하게 했다(3차 리뷰 M3) | `test_bot_health.py::test_delivery_gap_branches` · `::test_delivery_gap_counts_ingest_before_a_backfill_done_line` · `::test_delivery_gap_counts_from_the_earliest_start_among_mixed_forwards` · `::test_delivery_gap_counts_from_the_events_own_start` · `::test_delivery_gap_boundaries` · `::test_split_at_restart_boundary_measured_start_guess_and_moved_events` · `::test_backfill_straddling_a_restart_counts_both_processes` · `::test_losses_before_the_running_process_are_a_note_not_the_verdict` · `::test_pre_restart_shortfall_note_says_manual_backfills_are_invisible` |
| ⑤ 판정 | 원인마다 ❌ 한 줄(미가동·401·웹훅·수신 종류·관리자·409·폴링 멈춤·릴레이 목적지의 채널 버림·릴레이 포워드의 출처 버림 — 이름 **또는** ID(inbox·getChat·릴레이 접속 줄)로 알아본다 · 허용 채널·출처 목록·inbox 경로·원천 사용자명 변경) · 일부 누락도 ❌ 이고 받은 수·빠진 수를 숫자로(옛 '마지막 포워드 뒤 수신' 은 백필 'done' 사건엔 구조적으로 0 이라 뺐다 — 2차 리뷰 L8) · 못 잰 것은 ❓(rc 2, ✅ 안 찍음) · 원인 없이 증상만 있으면 **남은 사실대로** 말한다(전부/일부 · 버림이 있었나 · 표식 없는 예외 · 짐작한 시작) · 다른 채널·직접 쓴 글의 버림은 ⚠️ 메모('제 일') · **다른 출처 포워드**의 버림도 ⚠️(rc 0)지만 '제 일' 이라 단정하지 않고 출처 이름과 가르는 명령을 댄다(3차 리뷰 M2 — 나쁜양파의 재게시면 손실이다) · 그 명령의 인터프리터·플래그는 동기화 유닛·argparse 에서 잰다 · 번호 목록은 8개에서 자르고 자른 수를 말한다(L4) · 대기 업데이트 메모 · 409 면 이 서버의 다른 프로세스를 짚는다 · 창 안 시작이 잦으면 메모 | `::test_each_cause_is_a_red_line` · `::test_what_we_could_not_measure_is_not_green` · `::test_origin_accepts_mirrors_the_bot_gate` · `::test_unexplained_gap_says_which_branch_is_left` · `::test_unexplained_partial_with_third_party_drops_does_not_claim_no_drops` · `::test_partial_gap_is_a_red_symptom_with_the_numbers` · `::test_all_good_is_green` · `::test_benign_drops_are_notes_not_failures` · `::test_unexplained_gap_with_unmeasured_conditions_says_measure_first` · `::test_source_checks_are_skipped_when_telegram_is_unreachable` · `::test_running_as_root_does_not_compare_inbox_paths` · `::test_relay_drop_is_recognised_by_inbox_id_even_when_telegram_is_unreachable` · `::test_relay_drop_is_recognised_by_the_getchat_id_when_the_inbox_has_none` · `::test_pending_updates_409_where_and_inbox_24h_count` · `::test_restart_count_note_when_the_bot_keeps_starting` · `::test_other_origin_drops_are_not_called_benign_and_say_how_to_tell` · `::test_find_cmd_uses_the_sync_units_interpreter_and_real_flags` · `::test_msgs_caps_the_list_and_says_how_many_were_cut` |
| ⑥ 읽기 전용·비밀값 | getUpdates 거부 · 오류 문구의 토큰 제거 · 웹훅 URL 은 호스트만 · 텔레그램엔 목록 안 메서드만(머리말도 그 목록에서 — `getChat` 은 `getChatMember` 의 부분문자열이라 포함 검사로는 빠져도 통과했다, #75) · 전달 오류 문구도 가린다 · 저널 실패 문구도 가린다 | `::test_tg_call_refuses_get_updates` · `::test_tg_call_scrubs_the_token_from_errors` · `::test_journal_facts_counts_polls_ingest_drops_and_hides_the_token` · `::test_webhook_url_path_never_reaches_the_output` · `::test_telegram_facts_asks_only_read_only_methods` · `::test_read_journal_names_each_branch` · `::test_render_details_low_findings` |
| ⑦ 수집 배선 | 시작 줄은 **지금 PID** 의 것(창 안에 없으면 `_PID=` 로 찾는다 · 상한까지만 읽는다 · 줄은 있는데 형식을 못 읽으면 그렇게 말한다) · systemd 에 못 물었으면 'PID 없음' 으로 단정하지 않는다 · 읽히는데 0줄 = 빈 사실 · 권한 없음 = 판정 불가 · 두 저널을 대조해 gap 을 싣는다 · 자기 자신과 지금 봇은 '다른 프로세스' 가 아니다 · `.env` 가 환경변수보다 먼저 · root 표식 | `::test_collect_uses_the_running_pid_start_line_and_falls_back_to_pid_lookup` · `::test_find_start_line_reads_the_head_and_terminates` · `::test_find_start_line_stops_at_the_cap_and_names_an_unparseable_line` · `::test_running_err_says_systemd_was_not_asked` · `::test_collect_rotated_journal_is_an_empty_fact_not_unreadable` · `::test_collect_wires_the_gap_from_both_journals` · `::test_collect_excludes_itself_and_the_running_bot_from_other_processes` · `::test_trade_env_prefers_the_env_file_and_flags_root` · `::test_inbox_facts_per_source` · `::test_delivery_check_relay_journal_unreadable_is_unknown` |
| ⑧ 매시간 알림 | 누락이면 알린다(일부 누락 포함) · **릴레이 원천의** 버림·예외로 놓친 글도 알리되 다른 출처의 버림은 무음 · 같은 **사실**은 한 번(아래 ⑰ — 옛 판의 누락마다 표식은 **같은 릴레이**의 새 누락을 못 가르고도 두 릴레이 픽스처로 통과했다, 2차 리뷰 B21) · 진짜 `delivery_check` 를 가짜 저널로 태워 기록 파일 배선까지 잰다 · ok·none·unknown 은 무음(저널을 못 읽으면 경고 로그) · 시각을 못 읽은 포워드가 있어도 예외·버림 알림은 나간다 · 신호가 던지면 rc 1 + 트레이스백(BeOn 사이클 신호는 2026-11-29 은퇴) · 매시간 경로는 저널 둘과 레포의 릴레이 선언만 본다 · 알린 사실은 **전달된 뒤에만** 기록한다(3차 리뷰 M4 재현: 429 인데 기록돼 다시 안 알렸다) — `_notify` 는 ok:true 일 때만 True(건너뜀·거절·예외는 False) · 예외 문구는 안 찍는다(TimeoutExpired 는 토큰이 든 명령줄을 싣는다) | `::test_health_check_alerts_once_on_a_gap` · `::test_health_check_alerts_a_new_gap_even_right_after_another` · `::test_health_check_alerts_relay_gate_drops_but_not_third_party` · `::test_health_check_is_quiet_unless_a_gap` · `::test_health_check_undated_forwards_do_not_swallow_other_alerts` · `::test_health_check_main_fails_loudly` · `::test_health_check_no_longer_has_the_beon_cycle_alert`(2026-11-29 BeOn 사이클 알림 은퇴) · `::test_delivery_check_reads_journals_only` · `::test_hourly_alert_is_recorded_only_when_delivered` · `::test_notify_reports_delivery_and_never_logs_the_command` |
| ⑨ 릴레이 전수 | 릴레이 원천은 `SOURCE_USERNAME` 에서 — `forward_messages` 를 **호출**하는 스크립트는 전부 그 상수를 둔다 · `RELAY_UNITS` 는 `deploy/*.service` 중 그 스크립트를 띄우는 유닛과 **양방향**으로 같다(하나를 빼도 통과했다 — 리뷰 Q01) | `::test_every_forwarding_script_declares_source_username` · `::test_relay_units_match_the_deploy_units_that_run_relay_scripts` |
| ⑩ 리스너 판정 일반화 | 유닛 이름은 인자에서 · `systemctl status` 를 권하지 않는다 · 세션 없는 유닛의 exit 78 은 재인증이 아니다 · `systemd_facts(extra=…)` | `::test_listener_verdict_for_trade_bot_names_the_right_unit` · `::test_exit_78_is_not_reauth_for_a_unit_without_a_session` · `::test_systemd_facts_extra_properties` |
| ⑪ 버림 = 받음(리뷰 H2) | BeOn 은 다른 채널(AWAKE 플러스 등)의 글을 되포워드하고 텔레그램은 원래 출처를 단다 — 봇이 그 글을 버린 것을 '못 받음' 으로 세면 매번 거짓 누락이다. 버린 포워드는 받음으로 세고(직접 쓴 글은 포워드가 아니라 안 센다 — 옛 판이 '도달 불가' 로 지웠던 `type != "none"` 조건이 여기서 다시 필요해졌다) · 대조 창 앞의 버림으로 지금 누락을 가리지 않는다 · 릴레이 원천의 버림은 판정·매시간 알림이 **버림 줄에서** 따로 센다(이미 알린 버림은 다시 안 알린다) · 수집기·매시간 경로를 통째로 태운다 | `::test_gate_drops_are_received_not_lost` · `::test_forward_drops_classifies_relay_by_name_or_id_and_skips_direct_posts` · `::test_third_party_origin_drops_through_collect_are_not_a_gap` · `::test_delivery_check_classifies_relay_drops_by_name_and_by_journal_id` |
| ⑫ 지금 프로세스(리뷰 H1) | 409·폴링·버림·예외 판정은 **MainPID 의 줄**로 — 재시작 전 프로세스의 것은 ⚠️ 메모(예외로 놓친 글 메모는 2차 리뷰 L6 이 '독스트링만 약속하고 없다' 고 짚어 더했다 · 그 메모에 다른 출처 글의 예외는 안 든다 — 무가드였다, 3차 리뷰 L4) · 대조군: 같은 줄이 지금 프로세스 것이면 ❌ · 막 뜬 프로세스는 첫 폴링 전이라 멈춤과 같은 창만큼 봐 준다(대조군: 오래 떠 있는데 0회면 ❌) | `::test_verdict_judges_the_running_process_and_notes_the_previous_one` · `::test_losses_to_exceptions_before_the_restart_are_a_note` · `::test_a_just_started_process_is_not_called_stalled_before_its_first_poll` · `::test_pre_restart_exceptions_of_other_origin_posts_are_not_called_lost_relay_data` |
| ⑬ 창 경계(리뷰 M1) | 백필의 수신은 같은 PID 의 접속 줄(`source(marked)=`)부터 센다 — 그 줄이 창 밖이면 짐작하고 표시한다 · 리스너는 포워드 시각 − 30초 · 매시간 경로는 봇 저널을 30분 앞부터 읽는다(리뷰 재현: 창 첫머리에 끝난 실행을 누락으로 알렸다) · 진단은 봇 저널을 **두 번** 읽는다 — 판정은 사용자의 `--since` 창, 수신 대조는 30분 앞부터(2차 리뷰 L5 재현: 창으로 뺀 07:45 의 409 가 '지금' 의 ❌ 가 됐다 · 모르는 꼴이나 넓혀 읽기 실패는 같은 창으로 세고 머리말에 밝힌다) · 매시간 알림도 예외·버림은 **창 안**의 것만 · 봇 수신을 실제로 센다(리뷰 N01) | `::test_relay_run_start_comes_from_the_same_pid_connect_line` · `::test_delivery_check_reads_the_bot_journal_earlier_than_the_relay_window` · `::test_widen_since_moves_back_only_forms_it_understands` · `::test_collect_reads_the_bot_journal_with_the_widened_window` · `::test_judgment_uses_the_since_window_and_receipts_use_the_wide_one` · `::test_collect_counts_receipts_before_since_for_a_run_that_ended_inside_it` · `::test_hourly_alerts_only_facts_inside_its_window` |
| ⑭ 처리 중 예외(리뷰 M2 · 2차 H1) | 봇 에러 핸들러가 핸들러 예외(업데이트 종류·메시지 번호·**포워드 출처** — 버림 줄과 같은 규약)와 폴링 오류를 한 줄 표식으로 가르고 트레이스백을 남긴다 — 그 줄 형식을 **소스에서** 꺼내 진단 파서로 읽는다 · 수신 줄이 없는 번호의 예외는 손실의 **직접 증거** — 수 대조(gap)와 **무관하게** 릴레이 원천 ❌ · 출처를 적지 않는 판 ❓ · 직접 쓴 글·다른 출처 ⚠️(2차 리뷰 재현: 남의 글 버림·기다리는 새 포워드의 수신이 덮어 ✅ 에 '빠진 것이 없다' 메모 · 매시간 무음) · 기록된 번호의 예외는 메모 · 채널 글이 아닌 업데이트(DM)의 예외는 대조 밖(B12) · 표식 없는 옛 판 예외는 **대조 창 안**의 것만 원인을 못 짚은 갈래에서 '표본부터'(B13) · 다시 포워드한 글은 **새 번호**라 그 ❌ 는 줄이 창에 남는 동안 안 풀린다 — ❌ 줄이 그 사실과 `--since` 로 좁히는 법을 말한다(3차 리뷰 M1 재현) | `test_bot_drop_log.py::ErrorHandlerTests` · `test_bot_health.py::test_handler_exceptions_in_the_gap_window_are_the_cause` · `::test_journal_facts_reads_exception_kinds_and_ingested_ids` · `::test_exception_line_from_the_bot_source_parses_with_its_origin` · `::test_a_masked_loss_is_red_and_alerted_once` · `::test_dm_exception_is_not_a_lost_channel_post` · `::test_unlabeled_exception_outside_the_gap_window_is_not_blamed` · `::test_exception_red_line_says_reforwarded_posts_get_new_ids` |
| ⑮ 비밀값(리뷰 M3) | 봇 로그의 토큰을 **포매터**에서 가린다(메시지·URL 객체 인자·트레이스백 — 필터와 달리 공유 레코드를 안 바꾼다) · 가린 뒤에도 watchdog 이 세는 'getUpdates' 와 진단의 폴링 파서는 산다 · **별도 프로세스**로 import 해 운영의 루트 핸들러가 가리는 그것인지 잰다 · 잡히지 않은 예외(토큰 거절 문구)도 진입점이 받아 같은 포매터로 · ⑦ 명령줄은 가린 **뒤** 자른다(토큰이 자르는 경계에 걸친 픽스처 — 첫 판은 잘린 조각이 6자라 눈멀었다) · 인터프리터가 실행하는 명령만 봇으로 센다(`vim trade/bot.py` 등은 아니다) · 한 줄에 토큰이 둘이면 둘 다 가린다(2차 리뷰 T07) · `systemctl status trade-bot` 권고 금지(디렉터리 전수 · 독스트링 제외) · `journalctl` 권고엔 **토큰 모양을 지우는 sed** 가 붙어 있어야 한다(낱말 'sed' 를 부분문자열로 찾던 옛 검사는 'used' 에 속았다 — 2차 리뷰 KF02) | `test_bot_drop_log.py::TokenRedactionTests` · `::EntrypointTests` · `test_bot_health.py::test_other_bot_processes_scrubs_before_truncating_and_needs_an_interpreter` · `::test_other_bot_processes_ignores_itself_and_siblings` · `::test_no_trade_code_recommends_systemctl_status_for_the_bot_unit` |
| ⑯ rc | `main` 이 판정의 rc(1·2)를 그대로 돌려준다 — 늘 0 이면 셸 `&&` 가 ❌·❓ 에서도 재포워드를 돌린다 · 버림을 적지 않는 **옛 판**이 돌면 증상이 없어도 ❓(rc 2) — ⚠️ 메모(rc 0)였을 땐 배포 직후 `bot_health && 백필` 이 재시작 **전** 옛 봇에 다시 포워드를 흘렸다(실수 #409) · 같은 사실의 새 판은 ✅ rc 0(반대 증거) · `main` 종료코드까지 태운다 · 증상이 있으면 옛 판 ❓ 는 더 구체적인 한 줄이 대신하되(#395) 다른 ❓ 가 있으면 둘 다 남는다 | `::test_main_returns_the_verdict_rc` · `::test_main_prints_every_section_and_returns_the_verdict_rc` · `::test_old_build_is_undecidable_even_without_a_gap` · `::test_old_build_with_a_gap_and_another_unknown_keeps_both` |
| ⑰ 알림은 사실마다 한 번(2차 리뷰 L4) | 알린 사실(포워드 사건·버림·예외로 놓친 글)의 신원을 `delivery-alerted.json` 에 적고 다음 실행은 **아직 안 알린 사건만으로** 다시 대조한다 — 끊김이 이어지면 새로 빠진 포워드만 알리고 각 포워드는 **정확히 한 알림**에만 실린다(리뷰 재현: 옛 표식은 창 안 첫 포워드라 매시간 바뀌어 포워드마다 두 통) · 포워드 사건은 **누락을 알렸을 때만** 적는다(버림 때문에 나간 알림에 같이 적으면 기다리는 새 포워드의 수신이 잠시 덮은 누락이 영영 안 알려진다) · 2일 지난 기록은 읽을 때 빼고 다음 쓰기에서 사라진다 · 쓰기는 원자적(교체가 실패하면 옛 기록이 그대로 · 임시 파일 이름에 PID — 3차 리뷰 L3: 문서만 주장하고 무가드였다) · 못 읽으면 빈 기록 + 경고 | `::test_a_sustained_outage_alerts_each_forward_exactly_once` · `::test_hourly_marks_forwards_only_when_the_alert_is_about_them` · `::test_health_check_alert_record_prunes_and_survives_garbage` · `::test_delivery_check_classifies_relay_drops_by_name_and_by_journal_id` · `::test_save_alerted_is_atomic_and_per_process` |

뮤테이션(이번 라운드 68종 — 리뷰가 남긴 생존 13종의 재현 포함): 67종이 잡혔다. 첫 실행에서
셋이 살아남았고 셋 다 **테스트가 엉뚱한 것을 재던** 경우였다 — 대조가 정상인 픽스처라 예외
판정까지 안 갔고(M2b), `getChat` 이 `getChatMember` 의 부분문자열이었고(L7), 명령줄 픽스처의
토큰이 `KEY=` 꼴이라 다른 패턴이 자르기와 무관하게 가렸다(M3a). 픽스처를 고쳐 잡았다. 남은
하나(60자에서 자른 뒤 가리기)는 두 픽스처 모두 60자 안에 토큰 조각이 없어 **누설이 없는**
변형이다 — 실제 한도(160자)에서 같은 변형은 잡힌다. 하네스는 `-x` 없이 돌리고 실패한 테스트
이름을 기록했으며(#384), 백업은 green 뒤 떴고 복원은 md5 로 확인했다(#358).

2차 리뷰 반영분 뮤테이션(50종): 처음에 셋이 살아남았다. 하나는 치환이 코드를 **바꾸지 않은**
내 명세 실수였고(빈 문자열을 앞에 붙였을 뿐 — 통과하면 그 자리를 실제로 쳤는지부터, #267),
둘은 픽스처가 눈이 멀어 있었다 — 짐작한 시작의 옛 사건이 옮겨 오는 경우를 안 태웠고(N17),
`_collect` 가짜가 두 번의 읽기에 같은 줄을 돌려줘 수신을 좁은 창으로 세도 통과했다(N20, #91b).
픽스처를 더해 셋 다 잡았다(50/50). 리뷰 표의 P01(`-c` 를 플래그로)은 동등 변형이고, T08
(`_LOG_FORMAT` 구분자)은 주석이 없는 계약을 주장하던 것이라 주석을 고쳐 해당 없음이 됐다 —
진단은 메시지 본문만 읽는다.

#409 반영분 뮤테이션(7종 — 옛 판을 다시 메모로 · 증상 갈래의 '다른 못 잰 조건' 에 옛 판을
넣기/아예 안 보기 · 대신한 뒤 안 지우기 · `main` 이 ❓ 를 0 으로 · 옛 판 판정 끄기 · 시작 줄
표식 무시): 7종 전부 잡혔다. 새 테스트 둘은 고치기 **전** 코드에서 실패함을 먼저 확인했다
(§Pre-commit 9). 그 전엔 증상이 없는 옛 판을 재는 테스트가 **하나도 없었다** — 증상이 있는
옛 판만 쟀다(#20·#291).

3차 리뷰 반영분 뮤테이션(12종 — 다른 출처 메모를 옛 단정으로 · `FIND_CMD` 플래그 바꾸기 · 예외 ❌ 의
'새 번호' 문구 빼기 · 재시작 전 메모의 '손으로 돌린 백필' 빼기 · 전달 실패에도 기록 · 거절을
전달로 · 예외 문구 그대로 찍기 · 비원자적 쓰기 · 임시 파일 이름에서 PID 빼기 · 번호 상한 없애기 ·
재시작 전 예외 메모에 다른 출처 넣기 · 건너뜀을 전달로): 12종 전부 **겨냥한 그 테스트**가 잡았다
(`-x` 없이 · 실패 테스트 이름 기록 · green 뒤 백업 · md5 복원 확인). 리뷰가 남긴 생존 5종 중 셋
(M25·M28·M33)은 위 테스트로 잡히고, 둘(M22·M23 — 사실 신원에서 번호·시각 빼기)은 번호가 유일하고
같은 초의 사실은 함께 알려져 **관측 가능한 차이가 없는** 변형이라 가드를 만들지 않았다(#373).

⚠️ **못 보는 축**(#274): 텔레그램 쪽 사실(웹훅·수신 종류·관리자·원천 사용자명)은 **가짜
응답 위**에서만 잰다 — 실물 Bot API 는 VM 에서 첫 실행이 잰다. 손으로 돌린 백필은 저널에
안 남아 대조에 안 잡힌다(systemd 유닛 실행만 센다). 백필의 접속 줄이 창 밖이면 시작을
짐작한다(30분) — 판정 줄이 그렇다고 밝힌다. 채널 게이트 버림은 채널마다 한 번만 적혀 **건수로
못 센다**. 운영 봇이 옛 판이면 게이트 버림·예외 표식이 저널에 안 남는다 — 진단이 그 사실을
말한다. 재시작 전 누락 메모는 **수로** 센다(어느 글인지 모른다). 수 대조는 번호로 짝을 짓지
않는다 — 같은 창의 다른 글(운영자가 직접 포워드한 글·손으로 돌린 백필·기다리는 중인 새 포워드)의
수신·버림이 **예외 없는** 손실(텔레그램이 안 준 글)을 덮을 수 있다(예외로 끝난 글은 그 줄이
증거라 이 한계 밖이다). 끊김이 이어지면 매시간 새로 빠진 포워드를 알린다 — 12시간 끊김이면
12통이지만 같은 포워드는 한 통에만 실린다. 매시간 알림은 재시작 전후를
**가르지 않고**, 원천이 사용자명을 바꿨는데 창 안에 그 릴레이의 접속 줄이 없으면 그 버림을
릴레이 것으로 못 알아본다(받음으로만 센다 — 진단은 inbox·getChat 으로 잡는다). 토큰 가림은
**이 판부터** 찍는 줄에만 걸린다 — 가리기 전 줄은 저널 보존기간 동안 평문으로 남는다.

## #407 — 시크릿 스캐너의 범위는 '커밋될 것' (`tests/test_no_secrets_committed.py` 2건 · 2026-09-25)

`git ls-files`(추적 파일)만 보던 스캐너가 아직 `git add` 안 한 새 파일을 못 봐서, 새 테스트의
가짜 토큰 리터럴이 커밋 전 `make test` 를 통과했다. 이제 추적 파일 + 무시 목록 밖 새 파일을
본다. 새 파일 중 **가상환경**(조상 디렉터리에 `pyvenv.cfg`) 안의 것은 뺀다 — 운영
`.backfill-venv/` 는 무시 목록 밖이라 그대로면 그 site-packages 의 예시 키가 게이트를 빨갛게
만든다(이름 열거가 아니라 구조, #24). 추적 중인 파일은 가상환경 안이어도 본다(이미 커밋된
것이다).

| 축 | 계약 | 테스트 |
|---|---|---|
| 범위 | **임시 저장소**에서: 추적 파일 + add 전 새 파일은 보고 · 무시 목록 · 최상위·하위 가상환경의 새 파일은 안 본다 · 가상환경이라도 추적 중이면 본다(반대 증거, #25) — 레포 트리엔 안 쓴다(#365) · 임시 저장소의 git 은 바깥 `GIT_*` 환경을 물려받지 않는다(배포 전 독립 리뷰 L2 — 훅이 넘긴 인덱스를 고쳤다) | `::test_scope_is_what_would_be_committed` |

뮤테이션 5종(추적만 · 가상환경 안 뺌 · 무시 목록 안 따름 · 추적 파일까지 가상환경으로 뺌 ·
최상위만 가상환경 판정)이 전부 잡혔다 — 마지막 것은 첫 픽스처(최상위 가상환경뿐)에서 살아남아
하위 가상환경 픽스처를 더했다(#91c).

## #411 — 재게시 글은 원래 출처로 온다: 릴레이가 그 글을 보증한다 (`trade/tests/test_relay_origins.py` 34건 · `test_listen_badonion_vouch.py` 9건(재시작 폐포 1건은 #423 공용 회귀로 이전해 지금 8건) · `test_backfill_badonion_sync.py` +9 · `test_bot_drop_log.py` +5 · `test_bot_health.py` +18 · 2026-09-25 배포 전 독립 리뷰까지 반영한 뒤 실측)

VM 실측(2026-09-25 `trade.bot_health`): 봇은 40일 회수 27건을 **다 받았고** 출처 게이트가
`다른 출처 포워드 27: -1003901069327` 로 버렸다 — 나쁜양파가 다른 채널에서 퍼 온 글이라
텔레그램이 원래 출처를 달았다(#406 이 심은 버림 줄이 답했다). 채널을 `.env` 에 더하지 않고
릴레이가 포워드 **전에** (원래 채널, 원래 글번호)를 `trade/relay_origins.py` 에 적고 봇이 그 짝만
받는다 — 채널 단위로 열면 BeOn 이 같은 채널의 무관 글을 되포워드할 때 그것까지 받는다.

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 보증 기록 | 없으면 정상(사유 "") · 빈 파일·깨진 JSON·비UTF-8·목록 뿌리·`chats` 없음·모르는 판·디렉터리 자리는 **안 던지고** 사유를 돌려준다(#331 — 봇 게이트가 부른다) · 못 읽은 항목만 빼고 나머지는 살려 그 수를 말한다 · 시간대 없는 시각은 None · 처음 보증한 시각·릴레이를 지킨다(진단이 '보증 **뒤의** 버림' 을 가르는 기준) · 제목은 채널 단위 · 안 바뀌면 안 쓴다(쓰기 횟수로 잰다 — inode 는 지우고 다시 만든 파일이 같은 번호를 받아 눈이 멀었다, 뮤테이션 R2) · 보증할 것이 없으면 디렉터리도 안 만든다 · `KEEP_DAYS` 지난 보증은 쓸 때 걷어낸다(경계는 남긴다) · 못 읽은 파일 위에 쓰면 경고하고 새로 쓴다 · 쓰기 실패는 **던진다**(부르는 쪽이 포워드하지 않는다) · 원자적 교체(교체가 실패하면 원본 그대로 · **임시 파일도 안 남는다**) · 임시 파일 이름에 PID · **락을 잡은 뒤에** 다시 읽어 합친다(락 순간에 다른 쓰기가 끝난 상태를 결정적으로 만든다 — 시간·스레드 금지, #128) · 실제 프로세스 둘이 30건씩 번갈아 써도 60건 · 락을 못 걸면 진행하되 경고 · 락 대기는 **상한**이 있다(쥔 채 멈춘 프로세스가 리스너 이벤트 루프를 세우면 안 된다 — 스레드로 돌려 끝나는지 잰다) · 깊게 중첩된 JSON(`RecursionError`)도 안 던지고 형식 오류다 · **일시적 읽기 실패·모르는 판이면 덮어쓰지 않고 던진다**(옛 판은 EIO 한 번에 봇이 아직 안 받은 보증을 지웠다 — 깨진 기록만 새로 쓴다) · 판은 **구조보다 먼저** 본다(`chats` 가 없는 새 판을 '깨졌다' 로 읽어 덮어쓰지 않는다) · 판 표시(`v`)가 **없는** 파일은 우리가 쓴 적 없는 모양이라 깨진 것으로 새로 쓴다(모르는 판으로 두면 보증이 영영 막힌다) | `test_relay_origins.py` 전부 |
| ② 재게시 판정 | `fwd_from.from_id` 가 **채널**이고 `channel_post` 가 있을 때만 — 원천 채널 자신의 글은 보증할 것이 없고 개인 계정·출처를 숨긴 포워드·번호 없는 포워드는 센다 · 키는 **부르는 쪽의** `get_peer_id`(백필 중복 제거 키와 같은 함수, #38) · 그 함수가 못 읽으면 지어내지 않고 센다 · 제목 조회가 던져도 안 죽는다 | `::test_repost_pairs_takes_only_channel_origins_and_counts_the_rest` · `::test_repost_pairs_uses_the_callers_peer_id` · `::test_a_title_lookup_that_raises_is_not_fatal` |
| ③ 백필 배선 | 가짜 클라이언트의 포워드가 불리는 **순간** 보증 기록에 그 글이 있다(앨범은 멤버 전부) · 원천 채널 자신의 글은 파일을 안 만든다 · dry-run 은 보증도 안 쓴다(#264) — 대신 `to-forward`·`find` 줄이 원래 출처를 말한다 · 보증을 못 쓰면 그 유닛만 포워드하지 않고 알림이 삭제·포워드 실패와 **갈라** 센다(#82) · 둘이 섞여도 각자 센다 · 사람이 연 창의 연속 실패 중단 사유가 보증 실패를 이름으로 대되 **그 연속 구간 안의** 것만 센다(보증 실패만 이어졌으면 '포워드 실패' 라 부르지 않는다 · 사이의 성공이 구간을 끊는다) · 보증할 수 없는 포워드는 옛 동작 그대로 포워드하고 봇이 버린다고 적는다 | `test_backfill_badonion_sync.py::test_a_repost_is_vouched_before_it_is_forwarded` · `::test_an_album_vouches_every_repost_member_before_the_one_forward` · `::test_a_native_post_writes_no_vouch` · `::test_a_dry_run_names_the_repost_origin_but_vouches_nothing` · `::test_a_repost_that_cannot_be_vouched_is_not_forwarded` · `::test_a_forward_failure_and_a_vouch_failure_are_counted_apart` · `::test_consecutive_vouch_failures_abort_and_name_the_cause` · `::test_the_abort_reason_counts_only_the_vouch_failures_in_the_streak` · `::test_an_unvouchable_forward_is_named_and_forwarded_as_before` |
| ④ 리스너 배선 | 리스너를 **실제 이벤트로** 태운다(가짜 클라이언트가 핸들러를 받아 두고 글을 흘린다) — 단일·앨범 모두 포워드 순간 보증돼 있다 · 원천 글은 보증 없이 · 무관한 재게시는 보증도 포워드도 안 한다 · 보증을 못 쓰면 큐에 안 넣고 알리며(같은 사유는 **전달이 확인되면** 프로세스당 한 번 — 건마다는 로그 · 못 간 알림은 '알렸다' 로 적지 않고 `_VOUCH_ALERT_RETRY_S` 뒤 같은 사유가 다시 나면 다시 알린다 · 전달은 텔레그램 응답의 `ok` 로 잰다, `curl -s` 는 429 에도 종료코드 0) 같은 흐름의 다른 글은 간다 · 보증할 수 없는 포워드는 옛 동작 · 리스너 재시작 트리거(`deploy/trade-auto-update.sh`)가 리스너의 `trade.*` import **폐포 전부**를 덮는다(소스에서 폐포를 따라가 잰다 — 진입점이 실행하는 **위 패키지의 `__init__.py`** 포함 · 옛 트리거 `listen_badonion.py` 만으로 되돌리면 실패함을 확인 · 폐포 밖 파일·NOAH 쪽으론 재시작하지 않는다 — 이 회귀는 상시 유닛 전부 공용으로 옮겼다, #423) | `test_listen_badonion_vouch.py` 전부 · 재시작 트리거는 `tests/test_restart_closure_20260928.py` |
| ⑤ 봇 게이트 | 핸들러를 태운다 — 보증된 그 글은 받고 `accepted … reason=relay_vouch` 줄을 남긴다 · **같은 채널의 다른 글**은 버린다(글 단위 — 채널 단위로 열리는 변형을 잡는다) · 못 읽은 기록이면 버리고 건마다 `vouch=unreadable`, 사유 경고는 한 번 · 목록·BeOn 머리글로 받는 글은 파일을 안 읽고 원래 채널이 없는 글은 `vouch=n/a` · 시작 줄에 `relay_vouch=on` · 버림 줄은 원래 글번호·`vouch=`·줄 끝 `origin_title` 을 싣는다 · 봇 데이터 디렉터리는 테스트 임시 경로(운영 `~/.trade` 를 안 읽는다, #373) | `test_bot_drop_log.py::RelayVouchGateTests` · `::OriginDropLogTests` |
| ⑥ 생산자↔소비자 | 버림·수신 줄을 봇 소스의 **실제 형식**으로 채워 진단이 읽는다 — 제목에 따옴표·가짜 칸(`vouch=…`)이 섞여도 안 뒤틀린다 · **분류는 봇이 쓴 칸까지만** 본다 — 채널 제목(남이 쓴 글)에 수신 줄·정상 폴링·수용 줄·버림 줄 문구가, 예외 문구에 수신 줄 문구가 들어 있어도 다른 사실이 되지 않는다 · 옛 줄은 새 칸이 None · 봇이 실제로 찍은 레코드를 실제 포매터로(보증 수용 줄 포함) · 예외 줄도 원래 글번호를 싣는다 | `test_bot_health.py::test_drop_and_accept_lines_from_the_bot_source_parse_every_new_field` · `::test_a_channel_title_cannot_become_another_journal_fact` · `test_bot_drop_log.py::DropLogIsReadByBotHealthTests` · `::ErrorHandlerTests` · `test_bot_health.py::test_exception_line_from_the_bot_source_parses_with_its_origin` |
| ⑦ 진단 판정 | 보증 **뒤의** 버림 = ❌(처방: 보증 기록·데이터 디렉터리 — .env 아님) — 단 **그 뒤** 같은 원래 글의 수용 줄이 있으면 받은 것이라 메모(같은 초·다른 글은 회복이 아니다 — 안 풀면 고친 뒤에도 `&&` 가 막힌다) · 보증 **전의** 버림 = ⚠️(보증 수용 줄로 다시 받았는지까지 · 누가 포워드했는지는 단정하지 않는다) · 저널 시각은 초로 잘린다(같은 초는 '전') · 모르면 None · 원천 이름 버림이 먼저 · 보증을 모르는 판 봇은 ❓(rc 2 — `&&` 를 막는다) · 더 옛 판은 그 ❓ 하나만 · 못 읽은 보증 기록은 ⚠️(❓ 면 그 기록을 새로 쓸 재포워드를 막는다) · ③ 에 보증 받음/모름 · ④ 에 보증 수용 수 · 보증 기록 한 줄 · 수집기가 봇과 같은 디렉터리에서 같은 함수로 읽는다(#35) · 다른 출처 메모는 옛 처방(.env 에 채널 더하기)을 권하지 않는다 | `test_bot_health.py::test_vouch_order_is_by_time_with_the_journals_one_second_grain` · `::test_a_drop_after_the_vouch_is_red_with_the_bots_own_reason` · `::test_a_vouched_drop_that_came_back_later_is_a_note_not_red` · `::test_an_accept_of_the_same_number_in_another_channel_does_not_heal`(글번호는 채널마다 따로 — 다른 채널의 같은 번호는 회복이 아니다) · `::test_a_healed_drop_now_does_not_hide_the_previous_process_relay_drop`(치유된 버림은 ❌ 가 아니므로 재시작 전 프로세스의 릴레이 버림 메모를 가리지 않고, 그 메모는 재시작 전 몫만 센다) · `::test_a_drop_before_the_vouch_is_a_note_that_says_whether_it_came_back` · `::test_a_bot_that_does_not_know_vouches_blocks_the_reforward_chain` · `::test_an_unreadable_vouch_record_is_a_note_not_a_block` · `::test_render_names_the_vouch_state_and_the_accepted_count` · `::test_collect_reads_the_vouch_record_where_the_bot_does` · `::test_other_origin_drops_are_not_called_benign_and_say_how_to_tell` · `::test_start_line_parser_reads_the_real_bot_format` · `::test_an_exception_on_a_vouched_repost_is_a_lost_relay_post`(보증된 재게시 글을 예외로 놓치면 버림과 **같은 규칙**으로 릴레이 글의 손실 ❌) · `::test_the_deployed_bot_lets_the_reforward_chain_through`(배포 **직후**엔 옛 프로세스가 버린 27건이 창에 있어도 rc 0 — 막으면 그 글을 돌려받을 재포워드가 영영 안 나간다 · 대조군: 옛 판이 돌면 rc 2) |
| ⑧ 매시간 알림 | `health_check` 가 봇과 같은 데이터 디렉터리의 보증 기록을 넘긴다 — 보증 뒤의 버림은 알리고(처방 .env 아님), 기록이 없으면 같은 버림은 무음(#260) · 그 뒤 같은 원래 글을 받았으면 안 알린다(판정과 같은 규칙) · 기록을 못 읽으면 그렇다고 경고하고 나머지 대조는 그대로 한다 · 한 번만 · 테스트는 `DATA_DIR` 을 임시로(운영 기록을 읽으면 무관한 판정이 바뀐다, #373) | `test_bot_health.py::test_the_hourly_check_alerts_a_dropped_vouched_repost_with_its_own_advice` · `::test_the_hourly_check_skips_a_vouched_drop_that_came_back` · `::test_the_hourly_check_does_not_heal_with_another_channels_same_number` · `::test_the_hourly_check_says_when_it_cannot_read_the_vouch_record` |

⚠️ 못 보는 축(#274): 원래 출처가 **개인 계정**이거나 원문이 출처를 숨기면 채널 글번호가
없어 보증하지 못한다(릴레이가 세고 봇은 계속 버린다) · 봇과 릴레이가 **다른 호스트**로 갈리면
봇도 봇 호스트의 진단도 기록을 못 봐 '보증 없는 다른 출처' ⚠️ 메모로만 남는다(알림 없음 — 지원하는
배치가 아니다: 백필의 중복 제거도 같은 호스트의 inbox 를 읽는다. 같은 호스트에서 봇만 다른 데이터
디렉터리를 쓰면 ③ 의 inbox 경로 불일치 ❌ 가 잡는다 — 독립 리뷰 #411 L4 가 옛 문구의 '❌ 로 말한다'를
반증했다) · 보증하기 **전의** 판이 포워드한
재게시 글의 버림은 매시간 알림에 안 잡힌다(보증 없는 다른 출처와 같은 모양이다 — 진단 메모가
가르는 명령을 건넨다).

뮤테이션 41종(보증 기록 R 9 · 백필 B 7 · 리스너 L 6 · 봇 게이트 G 7 · 진단 H 12) 첫 실행에서
40종이 잡혔고 둘이 **겨냥한 테스트를 비껴갔다**: R2(안 바뀌어도 늘 쓴다)는 inode 비교가 눈이
멀어 **살았고**(→ 쓰기 횟수), H2(예외 쪽이 보증을 무시)는 헬퍼 테스트만 잡아 판정 배선이
무가드였다(→ 판정 수준 테스트). 둘 다 고친 뒤 다시 돌려 겨냥한 테스트가 잡음을 확인했다(#91).
따로 둘: 재시작 트리거를 옛 규칙으로 되돌리면 폐포 테스트가 실패하고, 다른 출처 버림을 릴레이
글로 세는 변형은 배포 직후 사슬 테스트가 잡는다.

**독립 리뷰(80c0e6c..26d8b7c, 사본 worktree)**: Blocking·High 없음 · Low 7건 전부 반영(위 표의 굵은
항목) · 리뷰 뮤테이션 48종 중 생존 2종(HC2 매시간 기록 못 읽음 경고 · RO7 임시 파일 PID)은 테스트를
더해 잡았다. 반영분 뮤테이션 — `bot_health` 8종(꼬리 안 뗌 · exc 꼬리 안 뗌 · 회복 판정 늘 거짓 · 같은
초도 회복 · 글번호 안 봄 · 매시간/판정에서 회복 안 거름 · 회복 메모 없음) · `relay_origins` 7종
(`RecursionError` 못 잡음 · 읽기 실패·모르는 판도 덮어씀 · 임시 파일 안 치움 · PID 없음 · 락 무한 대기 ·
상한 무시)이 전부 잡혔다. 재시작 규칙은 폐포보다 넓다(`trade/*.py` — 지난 한 달 base 커밋 66개 실측:
옛 규칙 1회 → 새 규칙 15회, 9일) — 재시작은 몇 초라 그 사이 올라온 글은 주기 sync 가 회수한다.

## #413 — 한국 수출·수입 카드 원천을 관세청으로 (`tests/test_customs_trade_20260925.py` 69건 — 16건은 #416 절 · 2026-09-25)

카드의 공표 규약은 '관세청 통관 확정 익월 15일 전후' 인데 원천은 그 확정치를 **재게시**하는
ECOS(901Y118)였다. VM 캐시 30개를 날짜별로 잰 결과 ECOS 는 7월분을 2026-09-03(관측월 종료
+34일)에야 실어 매달 열흘가량 ⚠ 지연이 떴다(사용자 "관세청으로 바꿔줘 원천을"). 원천을
`bot/customs_trade_client.py`(data.go.kr 15102108 `getNewtradeList`)로 옮기고 ECOS 는 **계열 통째**
폴백이다. 같은 날 카드의 '12개월 전' 이 실제로는 11개월 전(스파크라인 첫 관측)이었던 것도
기간 라벨(`period_start_asof`)로 바꿨다 — ECOS 카드 전부 같이(#38).
처음엔 경로 대소문자·조회기간 상한·쪽 크기를 재지 못해 형제 선례로 좁혔는데, 같은 날 VM 프로브가
답했다(실수 #415): 경로는 `Newtrade`(대문자) 하나 — 소문자는 **HTTP 400 + resultCode 12** · 조회기간은
**1년 이내**(13개월 창 → 200 + resultCode 99 '조회기간은 1년이내') · body 엔 `items` 뿐(쪽 크기 칸 없음)
· 금액은 USD 원값 · **진행 중인 달도 부분 누계로 준다**(그래서 지난달분이 익월 1일부터 오고, 확정인
익월 15일 전후까지는 **잠정**이다 — 카드가 `관세청 잠정` 으로 적는다). 그 결과 경로 사다리를 걷어내고
(죽은 후보 삭제), 비-200 본문의 결과코드로 갈래를 정하고, 99 를 일시 오류에서 뺐다.

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 파싱 | 달 모양(`YYYY.MM`·`YYYY-MM`·`YYYYMM`)만 받고 '총계' 등은 건너뛴다 · 오류 봉투 **두 벌**(서비스 `resultCode` · 게이트웨이 `cmmMsgHeader`, #352) · 결과코드가 갈래를 정한다 — 03(NODATA)은 오류가 아니라 **빈 창**, 22(한도)·05(시간초과)는 기다리면 풀리고(조회 실패), 10·11·30 은 우리가 고칠 것(응답 오류, #82) · XML·JSON 둘 다 | `::test_norm_ym_takes_only_month_shapes` · `::test_parse_reads_fields_and_skips_non_month_rows` · `::test_parse_names_both_error_envelopes` · `::test_result_codes_split_no_data_transient_and_ours` · `::test_parse_accepts_json_with_either_item_shape` |
| ② 수집기 | 창은 6개월씩('총계' 까지 7행 — data.go.kr 기본 쪽 크기에 안 잘린다, #280 · 실측 상한 1년 안) · 경로는 실측한 **하나**(`Newtrade`) — 소문자 후보는 되살아나지 않는다(#222 옛 사다리 계약을 다시 썼다) · 창마다 한 번, 키를 싣는다 · 한 창이 실패하면 멈춘다 · HTTP 429·5xx 는 조회 실패, 4xx 는 응답 오류 — 단 **본문에 결과코드가 있으면 그 코드가 갈래를 정한다**(실측 400 + 12 → '경로 없음', 원천 문장과 물은 경로를 싣는다, #82·#352) · 99('조회기간 1년이내')는 기다려도 안 풀리는 **우리 것**(응답 오류, #260 거꾸로) · 404 면 물은 경로 이름 · 당월은 버린다(#40 — 실측 부분 누계 숫자 그대로 끼워도 달 단위로 한 번 센다) · **금액 0 인 달은 미확정**이라 값이 아니고 버린 수를 센다(전부 0 이면 '행 없음' + 그 사유) · 한 칸만 0 이면 그 카드에서만 빠진다 · 03 을 받은 창이 있어도 앞 창들의 값은 산다 · 키가 없으면 원천을 부르지 않는다 · 사유에서 키를 가린다(§Secrets) · 여러 줄 오류 본문은 **한 줄로** 접는다(결산은 ❌ 줄 하나만 올린다, #356) · 실패는 10분만 기억하고 `--check` 는 기억을 건너뛴다 · 성공은 6시간 캐시, `--check` 는 읽지도 쓰지도 않는다(#264) · 깨진 캐시는 미스(#331) | `::test_windows_split_into_chunks_that_fit_a_default_page` · `::test_only_the_measured_path_is_asked` · `::test_every_window_asks_the_one_path_with_the_key` · `::test_a_failed_window_stops_the_run` · `::test_status_kinds_split_transient_from_ours` · `::test_a_no_service_code_is_path_missing_whatever_the_status` · `::test_status_reason_reads_the_body_code` · `::test_a_result_code_outside_the_header_still_decides` · `::test_code_99_is_ours_not_a_wait` · `::test_a_404_names_the_path` · `::test_only_complete_months_inside_the_window_are_kept` · `::test_the_measured_current_month_row_is_dropped` · `::test_zero_prefilled_unconfirmed_months_are_not_values` · `::test_a_zero_in_one_field_is_not_a_value_for_that_card` · `::test_a_no_data_window_is_empty_not_a_failure` · `::test_missing_key_never_calls_the_source` · `::test_a_multiline_error_body_becomes_one_line` · `::test_the_key_never_appears_in_a_failure_reason` · `::test_a_failure_is_remembered_briefly_but_check_bypasses_it` · `::test_success_is_cached_and_check_neither_reads_nor_writes_it` · `::test_a_broken_cache_file_is_a_miss_not_a_crash` |
| ③ 카드 계열 | 겹치는 달 비 중앙값으로 단위를 검산(3-상태 — 겹치는 달이 없으면 판정 불가지 불일치가 아니다, #54) · 일치하면 관세청 · 못 쟀으면 관세청을 쓰되 `verified=None` 으로 **못 쟀다고** 남긴다 · 1000배 어긋나면 **ECOS 계열 통째**(#240·#139) · 원천 실패는 갈래를 적어 폴백 · 결과코드 22 는 '조회 실패' 갈래 · 둘 다 비면 빈 계열 + 사유 · 관세청 모듈이 던지고 ECOS 도 비면 원천 칸을 비운다('ECOS 로 그렸다' 는 거짓) | `::test_cross_check_three_states` · `::test_card_uses_customs_when_ecos_agrees` · `::test_a_unit_mismatch_falls_back_to_the_whole_ecos_series` · `::test_a_source_failure_falls_back_and_says_which_kind` · `::test_customs_is_used_when_ecos_cannot_check_it` · `::test_a_transient_result_code_is_a_wait_not_ours` · `::test_both_sources_empty_is_an_empty_series_with_a_reason` · `::test_customs_series_exception_path_names_no_source_when_ecos_is_empty` |
| ④ 화면 배선 | 수집기를 통째로 태운다(#20) — 값·기준(`YYYY-MM · 관세청`)·시작 기간·지연 배지 없음 · 폴백하면 기준 줄이 `ECOS(관세청 응답 오류)` 로 말한다 · ECOS 카드(경상수지 등)도 시작 기간을 싣는다 · 렌더가 `2025-09 대비` 를 찍고 '12개월 전' 을 안 찍는다 · 확정 공표일(익월 15일) 당일까지의 최신 달은 `관세청 잠정`(해를 넘기는 12월 포함 · ECOS 폴백엔 안 붙는다) — 날짜를 고정해 두 갈래를 다 태운다(#42) | `::test_macro_card_draws_customs_with_its_start_period` · `::test_macro_card_says_when_it_fell_back_to_ecos` · `::test_every_ecos_card_names_its_start_period_too` · `::test_the_card_prints_the_start_period_not_twelve_months_ago` · `::test_provisional_until_the_confirm_day` · `::test_card_note_says_provisional_only_for_customs` · `::test_macro_card_marks_the_provisional_month` |
| ⑤ 감사 | 화면과 같은 함수(`ms._customs_series`)로 묻는다(#35) · 폴백 줄은 갈래로 기호를 가른다(조회 실패 ⚠️ · 나머지 ❌, #260) · 폴백한 원천의 지연은 폴백과 같은 원인이라 **한 번만** 센다(#45·#250) · 두 원천 다 비어 카드가 빠지면 갈래와 무관하게 ❌ **한 줄**에 관세청 사유를 싣고 ⚪ 줄을 덧붙이지 않는다 · 감사 행에 관세청 카드가 들어 있다 | `::test_fallback_line_marks_transient_and_ours_apart` · `::test_audit_rows_include_the_customs_cards` · `::test_a_fallback_and_its_staleness_count_once` · `::test_an_empty_card_is_counted_once_even_when_the_cause_is_transient` |
| ⑥ 진단 CLI | `--check` 를 진입점으로 태운다(#252) — 코드 지문·인터프리터 배너 · 두 계열 원천 · rc(0 관세청 · 1 폴백) · 창마다 받은 달 행 수와 **빠진 달 이름**(쪽 잘림인지 미확정인지는 읽는 쪽이 가른다) · 단위를 못 잰 채 관세청을 쓰면 ✅ 가 아니라 ❓ 단위 미대조 · 키를 안 찍는다 · 운영 캐시를 안 쓴다 · 최신 달이 확정 전이면 카드와 같은 판정으로 '잠정' 이라 적는다(날짜 고정, #35) | `::test_check_cli_reports_the_source_and_exits_by_it` · `::test_check_cli_says_when_the_latest_month_is_provisional` |

⚠️ 못 보는 축(#274): 픽스처는 VM 프로브가 **파싱해서 찍은 칸**을 재현한 것이다(원문 바이트는 없다 —
소문자 경로의 400 본문이 서비스 봉투였는지 게이트웨이 봉투였는지 몰라 둘 다 재현한다). 6개월 창이
잘리지 않는지 · 지난달분이 익월 1일 몇 시부터 온전한지는 VM 의 `--check` 출력이 답한다. 단위가 틀리면 ECOS 대조가 막아 카드는 ECOS 로 남고
`단위 불일치` 로 말한다(조용히 틀린 값을 올리지 않는다). 매크로 스냅샷은 30초 주기 갱신 루프가
부르므로 캐시가 빈 주기엔 그 루프가 관세청 창 3개를 차례로 기다린다 —
요청마다 상한 10초, 성공은 6시간 캐시, 실패는 첫 실패에서 멈추고 10분 기억한다.

뮤테이션 29종(경로 사다리 · 당월 · 단위 불일치 수용 · 0 달 유지 · 칸별 0 · 03 오류화 · 22 비일시화 ·
시작 기간 배선 · 빈 카드 continue · 폴백 지연 이중 계수 · 예외 경로 원천 칸 · 진단의 캐시 쓰기 · 키
가림 · 게이트웨이 봉투 · 429/5xx · 실패 기억 · 창 크기 · 빠진 달 출력 · 빈 카드 줄 · 기준 줄 원천 ·
경로 순서 · 허용 오차 · 미확정 계수 · 미대조를 ✅ 로 · 사유 한 줄 · 12 사다리 · 12 를 일반 오류로 ·
verified 늘 참 · 시도한 경로 이름)이 전부 겨냥한 테스트에 잡혔고 복원 md5 가 일치했다. 키 가림
뮤테이션은 사유를 한 줄로 접으며 앵커가 바뀌어 하네스가 '건너뜀'으로 스스로 말했고, 새 앵커로
다시 겨냥해 잡혔다(#267 그 자리를 실제로 쳤나).

## #415 — '느린 카드' 5종 점검: 분기 표기 · FRED 헤드라인 캐시 · 첫 등장 기록 (`tests/test_slow_cards_20260925.py` 22건 — 7건은 #416 절 · 2026-09-25)

사용자가 경상수지·외환보유액·한국 GDP·미국 근원PCE·미국 GDP 를 '느린 것들' 로 짚었다. 공표 규약
(`macro_cadence`)으로 재면 다섯 다 **뒤처지지 않았다**(2026-09-25 판정 뒤짐 0) — 느려 보인 원인은
표시였다: 미국 GDP 가 분기인데 FRED 관측일(분기 **첫날** 2026-04-01)을 월로 잘라 '기준 2026-04
(5개월 전)' · '2023-07 대비' 로 적었고(같은 화면의 한국 GDP 는 '2026 Q2 (3개월 전)', #38), 분기 카드
칩이 '12개월' 이었다(12분기다). 그리고 FRED 월간·분기 헤드라인 캐시가 24시간이라, 30초마다 새로
받는 스파크와 공표일에 다른 기간을 말했다(#33). '원천이 늦게 싣나, 우리가 늦게 받나' 는 반복되는
질문이라(#413 에서 한 번, 이번에 또) `macro_staleness_audit --history` 로 제품에 심었다(#252).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 분기 판정·라벨 | FRED 분기 관측일 → `YYYYQn`(못 읽으면 원문 그대로) · 분기 판정의 단일 출처는 공표 규약(`CADENCE` freq Q, #38·#24) · 경과는 분기 **말**부터(첫날로 세면 늘 2개월 부풀려진다 — 오늘이 언제든) | `::test_as_quarter_reads_fred_quarter_start_dates` · `::test_quarterly_ids_come_from_the_cadence_table` · `::test_the_quarter_label_counts_lag_from_quarter_end` |
| ② 화면 배선 | 수집기를 통째로 태운다(#20) — 미국 GDP 가 `2026 Q2` · 분기 말 경과 · `2023 Q3 대비` · `12분기` · 창 첫 분기의 값 · FRED 에 분기를 **분기 주기로** 묻는다(월로 물으면 400) · 한국 GDP(ECOS)도 같은 칩 · 반대 증거로 월간 카드(근원PCE)는 `12개월`·`YYYY-MM` 그대로(#25) · 렌더가 칩·`… 대비`·`(3개월 전)` 을 찍는다 | `::test_us_gdp_card_speaks_in_quarters` · `::test_korea_gdp_card_gets_the_same_quarter_chip` · `::test_monthly_cards_keep_their_month_labels` · `::test_the_card_renders_the_quarter_chip_and_start` |
| ③ FRED 헤드라인 캐시 | 월간·분기도 1시간(옛 24시간 — 그때 스파크는 캐시 없이 30초마다 불렀다. 지금은 같은 TTL 함수를 쓴다 — 아래 'FRED 스파크 캐시' 절) · 1시간 지난 같은 날 사본은 다시 묻고 새 사본은 재사용 · FRED 가 막히거나 빈 응답이면 **같은 날 사본**을 준다(#394 — TTL 을 줄이는 짝) · 옛 버전 사본은 안 믿는다(#18) | `::test_monthly_headline_cache_is_short_and_shared_with_the_spark`(옛 이름 `…because_the_spark_is_not_cached` — 전제가 뒤집혀 다시 썼다, #222) · `::test_fred_failure_serves_the_same_day_copy_not_nothing` · `tests/test_regression.py::…::test_daily_rate_series_are_not_cached_for_a_day`(옛 계약 `≥12h` 를 다시 썼다, #222) |
| ④ `--history` | 새 기간을 **처음 본 날**만 남기고 · 기록 시작 전부터 있던 기간은 '모른다'(#54) · 못 읽은 파일은 '없었다' 의 증거가 아니다 · 규약 +유예 안이면 ✅, 빨라도 늦으면 ⚠️(최소 N일), 기록이 비어 못 가르면 ❓(#165) · 이름이 겹치는 다른 계열 파일(`PCEPILFE2`·`kr_gdp_extra`)이 안 섞인다 · 이벤트성은 판정 안 함 · 관세청 카드는 **ECOS 대조본** 기록이라고 밝힌다(#34) · 매일 감사(`main([])`)는 이걸 안 돌린다(사람이 부르는 플래그, #283) · 진입점이 인자를 넘긴다(#252 — 서브프로세스로 태운다) · rc 는 기록을 잰 계열이 하나라도 있으면 0, 0개면 1(대조 0건은 통과가 아니다, #54) · 끝줄이 `기록을 잰 계열 M/N개` 를 센다 | `::test_first_seen_marks_what_it_cannot_know` · `::test_history_reports_first_seen_against_the_cadence` · `::test_history_does_not_claim_across_a_gap` · `::test_history_is_a_flag_and_the_daily_sweep_does_not_run_it` · `::test_history_cli_entrypoint_passes_argv` · `::test_history_rc_is_zero_once_anything_was_measured` |

⚠️ 못 보는 축(#274): 캐시 파일 날짜는 서버 로컬 날짜이고 내용은 **그날 마지막 수집본**이라 첫 등장은
하루 오차가 있다. ECOS 한국 GDP 가 국제비교 표(902Y015)라 한은 속보보다 늦게 실리는지는 이 도구의
VM 출력이 답한다 — 재기 전에는 원천을 바꾸지 않는다(#151·#345).

뮤테이션 29종(관세청 9 · 매크로 스냅샷 6 · FRED 캐시 4 · `--history` 10)이 전부 겨냥한 테스트에
잡혔고 복원 md5 가 일치했다. 처음엔 하나(FRED 캐시 파일명 정규식을 느슨하게)가 살아남았다 —
glob 의 `{sid}_` 가 이미 다른 계열을 막아 정규식이 따로 가르는 경우가 없었다(#291 발화 경로 없는
가드). 이름을 구조로 잘라 가운데가 날짜인지만 보게 하고, 날짜가 아닌 이름(`PCEPILFE_backup.json`)
픽스처로 그 검사가 실제로 발화하게 했다.

## #416 — 배포 전 독립 리뷰 반영: 비밀값 로그 가림 · 달 누락 · 단위 미대조 · 형제 화면 (`tests/test_log_redaction_20260925.py` 17건 + 관세청 16건 + 느린 카드 7건 · 2026-09-25)

`2a0b3da..217aace` 독립 리뷰가 High 1 · Medium 6 · Low 13 을 냈다(Blocking 0). High 는 비밀값이었다 —
관세청 클라이언트는 **사유 문자열**에서 키를 지웠지만 httpx 가 매 요청 URL 을 INFO 로 찍어
(`HTTP Request: GET …?serviceKey=…`) 6시간마다 봇 저널로 갔고, 옛 테스트는 사유만 재서 통과했다(#54).
FRED(`raise_for_status` 예외 문구의 URL 속 `api_key=`)·ECOS(경로 속 키)도 같았다. 키를 건네는 단일
헬퍼(`bot.env_keys.env_key`)가 값을 기억하고 **레코드 팩토리 하나**가 모든 로그 레코드에서 가린다 —
로거마다 필터를 다는 목록은 다음 클라이언트를 못 잡는다(#24). 로그 레벨은 안 건드린다(#2 watchdog).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 비밀값 로그 가림(H1·L12) | `env_key` 가 건넨 값(16자 이상)을 두 반환 경로(환경·`.env`) 모두 기억 · 모든 로거의 메시지에서 원문·퍼센트 인코딩(대·소문자)·`quote` 모양을 가림 · httpx 가 **스스로 찍는** 요청 줄을 전송 계층 스텁으로 실제 경로로 태우고 그 줄이 실제로 찍혔음도 본다(#20·#54) · 이미 인코딩된 키(`%`)는 URL 에 그대로 실려 그대로 가려진다 · 트레이스백(`log.exception`)도 · FRED 실패 로그 배선 · 비밀값 없는 레코드는 `msg`·`args` 까지 그대로(가림이 다른 로깅을 안 바꾼다) · 16자 미만은 기억 안 함 · 팩토리는 한 겹 | `tests/test_log_redaction_20260925.py` 첫 10건 |
| ② 관세청 클라이언트(M1·M4·M5·L1~L3·L6·L7) | 본문은 **자르기 전에** 가린다 — 키가 160·60자 경계에 걸쳐도, 다른 인코딩으로 되읊은 `serviceKey=` 가 5자만 남아도(#350) · **가운데·앞이 빈 계열은 완전본이 아니다** — 굽지 않고 `달 누락` 으로 ECOS 통째 폴백, 꼬리(아직 안 나온 최신 달)만 빈 건 정상(#280·#25) · ECOS 와 대조 못 한 날 카드가 `· ECOS 대조 못 함`, 대조된 날은 안 붙는다(#54·#25) · `SCALE`(USD→억$)·`RATIO_TOL`(3% — 5% 거부·2% 수용)을 리터럴로(#66) · `_http_get` 의 파라미터 이름·창·인코딩 키 분기 · 관세청 모듈의 예외는 `내부 오류`(❌, 옛 `조회 실패` 계약을 다시 썼다 #222) · 카드가 빠질 때 두 원천 이름 · 폴백 경고는 (계열, 갈래)마다 한 번 | `tests/test_customs_trade_20260925.py::test_the_body_is_masked_before_it_is_cut` · `::test_a_hole_in_the_middle_is_not_a_complete_series` · `::test_a_leading_hole_is_a_hole_too` · `::test_the_card_says_when_the_unit_was_not_cross_checked` · `::test_scale_is_usd_to_eok_literally` · `::test_the_ratio_tolerance_is_three_percent` · `::test_http_get_sends_the_window_and_the_key` · `::test_customs_series_exception_path_names_no_source_when_ecos_is_empty` · `::test_drop_reason_names_both_sources_for_customs` · `::test_the_fallback_warning_is_said_once_per_kind` · `::test_cadence_stale_covers_customs_like_ecos` |
| ③ 감사 버킷(M1·L5) | 단위 미대조는 ⚠️ 줄 · **일시 상태** 버킷(관세청 조회 실패·ECOS 대조 불가 — '원천 공표 지연' 과 다른 사실, #34·#292) · 폴백이 아니므로 관세청 계열의 지연은 따로 ❌ 로 센다(#45) · 처방 줄엔 판정 글자가 없다(#289) | `::test_fallback_line_marks_transient_and_ours_apart` · `::test_an_unchecked_unit_is_a_wait_and_the_staleness_still_counts` · `::test_a_transient_fallback_is_a_wait_not_a_publication_delay` |
| ④ 형제 화면·FRED(M2·M3·M6·L9·L11·L13·L7) | 글로벌 스냅샷 '핵심 지표' 도 분기 계열을 `2026 Q2` 로(한 픽스처에서 두 표면이 같은 말, #38) · YoY 경로도 헤드라인과 같은 TTL·같은 날 사본·실패 기억이고 실패가 조용하지 않다(#12) · FRED 실패는 10분 기억 — 만료되면 다시 묻고 성공하면 지운다(#178), 기억은 **캐시 파일** 단위라 다른 캐시 디렉터리는 남의 실패를 안 물려받는다(#30) · ECOS·관세청 칩은 그린 점 수(`7개월`) · 헤드라인 칩 0 은 `변동 없음`('전월 동일' 은 재지 않은 비교였다) · `--history` 의 관세청 행은 ECOS 재게시 지연을 경고 글자 없이 · 규약+유예 **당일**은 규약 안(`hi <= limit`) | `tests/test_slow_cards_20260925.py::test_the_global_fred_card_speaks_in_quarters_too` · `::test_the_yoy_path_shares_the_ttl_the_stale_copy_and_the_memory` · `::test_a_fred_failure_is_remembered_briefly` · `::test_the_ecos_chip_counts_what_was_drawn` · `::test_a_zero_span_change_says_no_change_not_previous_month` · `::test_history_reports_first_seen_against_the_cadence` · `::test_the_history_boundary_is_inclusive` |

**2차 독립 리뷰(`217aace..ef33923`)** — Blocking·High 0 · Medium 3 · Low 9 · 생존 뮤테이션 9종. 반영:

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ⑤ 가림의 구멍(M1·M2·L1·L2·L3) | `DartClient` 가 자체 규약(자체 .env 폴백·빈 문자열='키 없음')으로 읽은 키를 `remember_secret` 으로 등록 — 안 하면 `crtfc_key=` 가 든 예외 URL 이 샌다(환경·인자 두 경로) · **실제 키 길이**(ECOS 20자 영숫자·FRED 32자 hex)와 경계(15 안 기억·16 기억) — 80자 픽스처만으론 하한을 21·33 으로 올려도 통과했다 · 인코딩 키의 풀린 모양 · 한 레코드에 여러 번 나온 키 전부 · `stack_info` · 동시 등록에 락(배리어로 **동시에** 출발시켜야 락을 지운 변형이 잡힌다 — 첫 판은 차례로 띄워 경합이 안 생겼다, #91c) · 포맷이 깨진 호출이 `Arguments: (…)` 로 stderr 에 찍는 인자도 가림 | `tests/test_log_redaction_20260925.py::test_realistic_key_lengths_are_hidden_and_the_threshold_is_sixteen` · `::test_the_decoded_form_of_an_encoded_key_is_hidden` · `::test_every_occurrence_in_one_record_is_hidden` · `::test_stack_info_is_hidden` · `::test_concurrent_remembers_do_not_lose_a_key` · `::test_a_malformed_log_call_does_not_print_the_key_to_stderr` · `::test_dart_client_registers_the_key_it_reads_itself` |
| ⑥ 관세청·감사·FRED(M3·L3·L4·L7) | 다른 대·소문자 인코딩으로 되읊은 `serviceKey=` 는 사유 전체의 패턴 가림만 막는다 · 빈 달은 **카드(계열)마다** — 수입만 빈 가운데 달도 `달 누락` · `--check` 는 갈래 이름이 머리(`② ❌ 달 누락 —`, '행 없음' 이 아니다) · 원천 공표 지연 처방 줄에 판정 글자가 없다(결산은 ⚠️ 를 **글자 수**로 센다, #289) · 빈 FRED 답도 기억(헤드라인·YoY) · YoY 성공은 자기 기억을 지운다 | `tests/test_customs_trade_20260925.py::test_the_param_pattern_is_masked_in_reasons_too` · `::test_a_hole_in_one_card_only_is_still_a_hole` · `::test_check_names_the_hole_kind_not_no_rows` · `::test_the_publication_delay_note_carries_no_countable_glyph` · `tests/test_slow_cards_20260925.py::test_an_empty_fred_answer_is_remembered_and_a_yoy_success_clears_it` |

⚠️ 못 보는 축(#274): 16자 미만 비밀값(짧은 비밀번호 — 흔한 글자를 가리는 오탐의 대가) · `print()` 출력
(진단은 `redact()` 를 거치면 같은 규칙이 된다) · 로깅을 거치지 않는 stderr 트레이스백(잡히지 않은 예외를
`sys.excepthook`·`http.server` 가 직접 찍는 것) · `env_key` 로도 `remember_secret` 으로도 등록되지 않은
값(텔레그램 토큰은 `telegram_bot._TokenRedactFilter` 가 가린다) · 원천·라이브러리가 **다른 대·소문자**
인코딩으로 다시 찍은 키(소문자 hex 로 저장된 인코딩 키를 requests 가 대문자로 바꾸는 경우 등 — data.go.kr
키는 대문자라 드물다) · `sys.modules` 에서 지우고 다시 import 한 `bot.env_keys`(설치된 팩토리는 옛 모듈을
읽는다 — 테스트에서만 생긴다) · 이 레포 밖 프로세스(`trade/` 는 urllib 이라 요청 URL 을 INFO 로 안 찍고
자체 가림 헬퍼가 있다). FRED **스파크**(`macro_snapshot._fred_monthly`)의 캐시·실패 기억은 이 절에선
헤드라인 절반만 고쳤고, 스파크는 아래 'FRED 스파크 캐시' 절에서 같은 규약으로 옮겼다. 관세청 지난달분이 익월
1일 몇 시부터 온전한지는 여전히 `--check` 가 잰다(리뷰 L10 — 재기 전엔 TTL 을 안 바꾼다, #307).

뮤테이션 40종(가림 10 · 관세청 11 · 매크로 스냅샷 5 · 대시보드 2 · FRED 7 · 감사 5 — 리뷰 때 살아남은 10종
포함)이 전부 **겨냥한 테스트**에 잡혔고 복원 md5 가 일치했다. 2차 반영분 15종(락·하한 21/33·풀린 모양·
첫 등장만·stack_info·깨진 포맷·DART 등록·계열별 빈 달·`--check` 라벨·사유 패턴·처방 줄 글자·빈 답 기억
×2·YoY 기억 지우기)도 전부 잡혔다 — 락 제거만 첫 판 테스트를 통과해 배리어로 고쳤고, 락 없이 5번 돌려
5번 다 실패함을 확인했다. 두 가림 층(자르기 전 · 사유 전체)이 겹쳐
한 층만 끄면 다른 층이 대신 막았으므로, 되읊은 조각이 5자만 남는 모양(뒤 층은 8자 이상만 본다)으로
앞 층만 막는 자리를 만들었다(#91c). 실패 기억 테스트는 캐시 디렉터리를 **바꿔서** 재야 '계열 이름으로
기억' 변형이 잡힌다.


## #417 — FRED 스파크 캐시(2차 리뷰 L6) + 테스트의 운영 홈 오염 실측 (`tests/test_fred_spark_cache_20260925.py` 22건 · 느린 카드 1건 다시 씀 · `runpy` 테스트 1건 격리 · 2026-09-25)

PR #1304 2차 리뷰 L6: 같은 카드의 헤드라인(`market_overview._fred_fetch_series`)은 1시간 캐시·같은 날 사본·10분
실패 기억을 갖는데 스파크(`macro_snapshot._fred_monthly`)는 셋 다 없어, 30초 재생성마다 FRED 카드 9장을 새로
물었고(정상일 때 시리즈당 시간 120회) FRED 가 막히면 재생성마다 12초 × 9 를 줄지어 기다렸다. 이제 스파크가
**같은 TTL 함수**(`_fred_ttl_h` — 헤드라인·YoY 의 인라인 식도 이리로 옮겼다, #38)와 **같은 실패 기억**
(`_fred_fail`, 키 = 캐시 파일 경로)을 쓴다. 사본은 `snapshot.json` 옆(`macro_snapshot._CACHE_DIR/fred_spark/`)에
둔다 — 스냅샷을 짓는 회귀가 이미 테스트마다 갈아 끼우는 디렉터리라 격리가 구조로 따라온다(#30·#119).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 캐시 | TTL 안이면 다시 묻지 않고 창 첫 관측 라벨도 사본에서 되살린다 · TTL 은 헤드라인과 **같은 함수**(상수를 바꾸면 스파크도 따라온다 · 일별 카드는 일별 TTL) · 세 경로(헤드라인·YoY·스파크)가 실제로 그 함수를 부른다(스파이, #20) · 캐시 키에 주기·길이(#61) | `::test_the_spark_is_cached_and_not_asked_again_within_the_ttl` · `::test_the_spark_reads_the_same_ttl_function_as_the_headline` · `::test_the_headline_yoy_and_spark_all_consult_the_shared_ttl` · `::test_the_cache_key_carries_frequency_and_length` |
| ② 실패 | 실패하면 같은 날 사본 + 그 창의 라벨(#394) · 10분 창 안은 다시 묻지 않고 풀리면 다시 묻는다(#178) · 빈 답은 굽지 않고·곧바로 다시 묻지 않고·조용하지 않다(#280·#12) · 빈 답에도 같은 날 사본 · 성공하면 기억을 지운다 · 다른 캐시 디렉터리는 남의 실패를 안 물려받는다(#30) · 사본이 없으면 빈 스파크 + **라벨도 없다**(라벨은 값과 같이 다닌다 — `_SparkVals.start`, 아래 리뷰 반영 L7) | `::test_a_failure_serves_the_same_day_copy_and_is_remembered_for_ten_minutes` · `::test_an_empty_answer_is_neither_cached_nor_asked_every_cycle` · `::test_an_empty_answer_still_serves_the_same_day_copy` · `::test_success_clears_the_failure_memory` · `::test_another_cache_dir_does_not_inherit_the_failure` · `::test_no_copy_means_an_empty_spark_and_no_start_label` |
| ③ 믿을 수 없는 사본·쓰기 | 못 읽음·dict 아님·옛 판·빈 값·숫자 아님·관측일 없음·값과 관측일 길이 불일치·빈 관측일 → 신선해도 다시 묻고, 막혀도 주지 않는다(#18·#331) · 쓰기는 통째로 갈아 끼운다(#379) — 실패해도 값은 화면에 가고 반쪽 사본·임시파일이 안 남고 조용하지 않다 · 같은 프로세스의 두 스레드가 동시에 써도 임시파일이 갈리고 이름에 **pid 도** 실린다(`Barrier` 로 둘 다 살려 둔 채 잰다 — 스레드 id 는 프로세스가 달라도 같을 수 있다) · 실패 로그에 키가 안 샌다(#416) · 키가 없으면 묻지 않는다 | `::test_a_copy_we_cannot_trust_is_not_served`(8) · `::test_a_failed_cache_write_is_not_fatal_and_leaves_no_debris` · `::test_two_threads_writing_the_same_copy_use_separate_temp_files` · `::test_the_failure_log_does_not_leak_the_key` · `::test_no_key_asks_nothing` |
| ④ 화면 배선 | 수집기를 통째로 두 번 태운다(#20) — 첫 재생성은 FRED 카드마다 한 번, 두 번째(스냅샷 캐시 만료)는 **0번**이고 카드의 스파크·`… 대비` 라벨은 사본에서 그대로 | `::test_the_snapshot_rebuild_does_not_ask_fred_again` |
| ⑤ 테스트 격리 | 스냅샷 경로 셋(`macro_snapshot._CACHE_DIR` · `market_overview._CACHE_DIR` · `fear_greed_client._CACHE`)이 테스트 중 홈 밖이다 — 선언을 소스에서 파생하는 기존 회귀는 **지운** 줄을 못 본다(선언과 적용이 같이 사라진다) | `::test_the_snapshot_caches_are_isolated_from_the_operator_home` · `tests/test_regression.py::…::test_production_disk_caches_are_redirected` |

재현(§Pre-commit 9, 독립 리뷰 L4a 가 다시 쟀다): 이 절의 파일(22건)을 base(`af57db1`) 코드에 태우면 **수집 단계에서**
에러다(매개변수가 새 상수 `_FRED_SPARK_CACHE_VER` 를 읽는다). 새 이름을 심(shim)으로 주면 19건 실패 · 3건 통과이고,
실패 19건 중 13건은 새 헬퍼 이름이 없어 난 AttributeError 라 **동작 재현이 아니다**(12 × `_fred_spark_cache_file` ·
1 × `_fred_ttl_h`) — 동작을 재현한 건 나머지 6건(캐시·TTL·실패 기억·재생성 E2E)이다. 통과한 3건은 반대 증거(다른
디렉터리·키 가림·키 없음)라 옛 판에서도 참이다. ⚠️ 옛 문구 "첫 판 21건 … 16건 실패 … 통과 3건" 은 **합이 21이
안 됐다** — 재현을 셀 땐 합과 **실패 사유**까지 볼 것(#45·#79).

오염 실측: 테스트마다 `~/.tradingagents` 의 파일 mtime 을 비교하는 일회성 pytest 플러그인으로 세 트리를 돌렸다 —
`tests/` 의 **14개 테스트가 9개 파일**을 썼고(`bot/tests`·`trade/tests` 는 0) 그중 하나는 바로 전 배치의 내
테스트(`test_customs_trade_20260925.py` → `fear_greed.json` 실패 도장)였다. 스냅샷 경로 셋(빈 `snapshot.json` ·
`yf_batch_snapshot.json` · `fear_greed.json`)을 루트 conftest 에서 격리했다 — 그런데 격리 뒤 `make test` 에서도
홈 `snapshot.json` 이 또 써졌다: `runpy.run_module("bot.macro_snapshot")` 은 모듈을 **새 네임스페이스**로 다시
실행해 리다이렉트가 안 닿는다(`TestFrozenValueAndTickerAlias20260908::test_macro_why_is_dispatched_and_reports_zero_as_failure`
— HOME 을 임시 경로로 돌렸다). 두 조치 뒤 재실행에서 스냅샷 경로 쓰기는 0건이고, 남은 10개 테스트·6개 파일(가계부
`budget.json` · 모의투자 `paper/*` · DART 호출 예산)과 '홈에 쓰면 실패' 가드는 후속 과제다. 독립 리뷰가 프로세스
안 감사 훅으로 **2개를 더** 찾았다 — mtime 비교로는 안 보이는 삭제·생성 후 삭제다:
`TestPaperTrading::test_snapshot_equity_dedupes_by_date` 가 운영 `paper/auto_audit.jsonl` 을 **지운다**(`pt.reset()` 이
`_HOME/auto_audit.jsonl` 을 unlink — `_HOME` 이 안 갈린다) · `TestShareCountIdentity::test_dart_daily_cache_key_carries_the_parser_version`
은 `cache/dart_get_share_totals_TESTCODE__v2_<날짜>.json` 을 만들었다 지운다. 그리고 `trade/tests` 는 운영 `~/.trade/`
에 32번 쓴다(`run_ledger.json` · `.scan_notified.json` · `.scan_probe.json` · `dashboard/share/…`). 전부 후속 과제에 실었다. ⚠️ 첫 판은 진단
출력을 **경로별로 중복을 걸러** 보여 작성자를 7개로 셌다 — 두 번째 작성자(`runpy` 테스트)가 그 필터에 가려졌다(#45).

⚠️ 못 보는 축(#274): ~~헤드라인과 스파크는 같은 TTL 이라 같은 재생성에서 함께 넘어가지만, 한쪽만 실패하면 실패
기억(10분) 동안 두 절반이 다른 기간을 말할 수 있다~~ — **틀린 주장이었다**(독립 리뷰 M2): 두 사본의 나이는 따로 돌고
(다른 프로세스가 헤드라인 파일만 새로 받는다) 한쪽만 계속 실패하면 같은 날 사본이 **날짜가 바뀔 때까지** 산다. 아래
'리뷰 반영' 절이 기간 대조로 고쳤다 · 캐시 날짜는 서버 로컬 날짜(헤드라인과 같은 규약)라 날짜가
바뀐 직후 원천이 막히면 같은 날 사본이 없어 스파크가 빈다 · 실패 기억은 프로세스 메모리라 봇·대시보드가 각자
한 번씩 묻는다 · 오염 진단은 `~/.tradingagents` 만 봤다(`~/.trade` 등은 안 쟀다) · `runpy` 처럼 모듈을 새로
실행하는 테스트는 리다이렉트가 안 닿는다 — 지금은 그 테스트 하나를 HOME 으로 막았고, 구조적 그물은 후속 과제다.

뮤테이션 27종(스파크 캐시 21 · 공용 TTL 3 · conftest 격리 3)이 전부 겨냥한 테스트에 잡혔고 복원 md5 가 일치했다.
`runpy` 테스트의 HOME 격리는 테스트로 못박지 않았다 — 지우면 다시 홈에 쓸 뿐 어느 단언도 안 깨진다(구조적
그물은 위 후속 과제의 '홈에 쓰면 실패' 가드다, #274).

## #418 — `--history` 표기·계수: 기간 칸을 카드 표기로 · 같은 날 여러 사본을 하루로 (`tests/test_slow_cards_20260925.py` 2건 + 옛 1건 다시 씀 · 2026-09-26)

2026-09-26 VM 출력(`macro_staleness_audit --history`)이 드러냈다. 국고채 10년은 매크로 카드(400일)와 유동성
보드(950일)가 **조회 길이가 다른** ECOS 사본을 매일 하나씩 만들어 '캐시 62일치'(31일 구간)로 셌고, 같은 날 두
사본의 최신 기간이 갈리면 `직전 기록` 이 같은 날이 돼 하한이 상한을 넘었다 — 규약+여유 **당일**에 처음 본 기간이
'⚠️ 늦게 실렸다' 로 뒤집힌다(재현 테스트가 그대로 보였다). 그리고 FRED 월·분기 행은 원문(`2026-04-01`)이라
옆의 '기간 종료 +N일'(분기 말 06-30 기준)을 표시된 기간으로 검산할 수 없었다(#33).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 기간 칸 = 카드 표기 | FRED 분기 `2026 Q2` · 월 `2026-07` · 일별 날짜 그대로 · ECOS 월 `2026-07` — 카드 헤드라인과 같은 함수(`_fmt_asof`, 분기는 `_as_quarter` 경유, #38) · 원문이 안 남는다 | `::test_history_labels_the_period_like_the_card` · `::test_history_reports_first_seen_against_the_cadence`(옛 원문 라벨 단언을 다시 썼다, #222) |
| ② 날짜로 센다·같은 날은 하루로 | '캐시 N일치' 는 날짜 수 · 같은 날 여러 사본은 그날 본 **가장 새** 기간으로 합치고 `직전 기록` 은 앞선 날 · 한도 당일(+5)이 ✅ · 못 읽은 파일만 있는 날은 직전 기록이 되지 않는다 | `::test_history_counts_days_not_files_and_collapses_same_day_copies` |

재현: 두 새 테스트 모두 수정 전 코드에서 실패했다(두 번째는 `20260915 … (기간 종료 +5일) ⚠️ 규약보다 최소 5일
늦게 실렸다` 를 그대로 냈다). 진단 배너 `_PROBE_VER` 를 5 로 올렸다 — 옛 출력(`캐시 62일치`·원문 기간)과 새
출력을 배너로 가른다(#21).

뮤테이션 6종(같은 날 합치기 제거 · 파일 수로 셈 · 기간 칸 원문 · 분기 변환 제거 · 일별을 월로 · 같은 날 가장
옛 기간)이 전부 겨냥한 테스트에 잡혔고 복원 md5 가 일치했다.

## #419 — #417·#418 독립 리뷰 반영: 두 절반의 기간 대조 · 지연 리다이렉트 · 짧은 답 · 사본 정리 (`tests/test_fred_spark_cache_20260925.py` +14 · `tests/test_slow_cards_20260925.py` +3 · `tests/test_regression.py` +1 · 2026-09-25)

독립 리뷰(af57db1..8179025 · ..10830ef): Blocking·High 없음, Medium 2 · Low 8 · 생존 뮤테이션 8(동등 1 포함).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 두 절반의 기간(M2) | 월간·분기 계열은 스파크를 헤드라인 관측일과 **대조**한다(`_spark_until` — 주기는 `CADENCE` 단일 출처): 헤드라인이 더 새 기간이면 TTL 안의 사본도 **다시 묻고** · 못 닿으면 **비운다**(옛 판의 실패 동작 — 칩도 없다) · 로그는 '옛 사본을 준다' 가 아니라 '낡아 비운다' · 실패 기억 창 안의 재생성도 섞지 않는다(리뷰 실측은 거기서 세 번 섞였다) · 스파크가 **앞서면** 헤드라인 기간까지 자른다 · 방금 받은 답도 뒤면 비우고 10분 동안 다시 묻지 않는다 · 일별 계열은 대조하지 않는다(헤드라인=일별 스팟 · 스파크=월평균) | `::test_a_spark_older_than_the_headline_is_asked_again_even_within_the_ttl` · `::test_a_stale_spark_is_dropped_rather_than_mixed_with_a_newer_headline` · `::test_a_spark_ahead_of_the_headline_is_cut_to_the_headline_period` · `::test_a_fresh_answer_still_behind_the_headline_is_dropped_and_not_asked_every_cycle` |
| ② 짧은 답·칩(L1) | 짧은 답이 같은 날 더 긴 사본(같은 기간까지 닿는)을 덮지 않고 10분 동안 다시 묻지 않는다(#280) · 더 긴 사본이 없거나 낡았으면 짧은 답을 쓴다 · FRED 월간 칩은 **그린 점 수**(`N개월`, 옛 판은 늘 '12개월') · 그래서 칩이 '1개월' 이 되는 날에도 발표지표 카드는 %로 안 뒤집힌다(`pct_style` 은 칩 문자열이 아니라 **카드 종류** src yf 로, #34 — ECOS 칩도 같은 잠복 결함이었다) | `::test_a_short_answer_does_not_replace_a_longer_same_day_copy` · `::test_a_short_answer_that_is_newer_or_alone_is_used_and_counted` · `::test_a_one_point_spark_does_not_turn_an_indicator_card_into_a_percent_card` |
| ③ 정리·견고함(L6·L2) | 어제 이전 사본을 쓰기 전에 지운다(다른 계열·길이·접두가 같은 계열·남의 임시파일은 안 건드린다) · `market_overview` 를 못 올려도 스냅샷이 선다(같은 TTL·실패 기억 없음·한 번 경고) · `_build` 에서 스파크 예외가 스냅샷을 죽이지 않는다 | `::test_old_day_copies_are_pruned_but_not_other_series_or_temp_files` · `::test_the_snapshot_survives_without_market_overview` · `::test_a_spark_exception_does_not_kill_the_snapshot` |
| ④ 생존 뮤테이션(M25·M20·M30·O05·X04·X05) | 실패 기억보다 **신선한 사본이 먼저**(다른 프로세스가 방금 쓴 사본) · 임시파일 이름의 pid · 실패 기억 경로도 창 라벨을 준다 · 실패 기억 창 60~600초 · 읽기에 **넘기는 TTL** 이 헤드라인 TTL 과 정확히 같다(스파이) | `::test_a_fresh_copy_is_served_even_while_the_failure_is_remembered` · `::test_two_threads_writing_the_same_copy_use_separate_temp_files` · `::test_a_failure_serves_the_same_day_copy_and_is_remembered_for_ten_minutes` · `::test_the_failure_memory_is_short` · `::test_the_spark_reads_its_cache_with_exactly_the_headline_ttl` |
| ⑤ `--why` 라인 나이(L3) | 평평한 FRED 카드를 스파크 사본 나이로 가른다(사본 없음 ❓ · TTL 안 ✅ · 넘김 ⚠️ rc 1) · 문턱은 **그 캐시의 TTL**(TTL 을 바꿔야 어느 쪽을 읽는지 갈린다) | `::test_why_measures_the_fred_line_age` |
| ⑥ 루트 conftest(M1·L8) | 새 인터프리터에서 루트 conftest 를 실행하면 `bot`·`trade` 모듈이 **하나도** 안 올라오고, 이어 `bot/tests/conftest.py` 의 모의가 **전부** 선다 · 대상은 import 될 때 걸린다 · 임시 캐시 루트는 프로세스가 끝나면 지워진다 | `tests/test_regression.py::TestNoOutboundHttpInTests20260911::test_root_conftest_preloads_nothing_bot_tests_mock` · `::test_production_disk_caches_are_redirected`(import 뒤에 대조하게 다시 썼다, #222) |
| ⑦ `--history` Low | 헤더 '캐시 N일치' 는 기간을 **읽은** 날만 · 못 읽은 날 수와 날짜로 합친 사본 수를 밝힌다 · 전부 못 읽었으면 ❓ · 기간 칸의 날짜 표기는 **카드 목록**(`_DAILY_CADENCE_KEYS`)이 정한다(두 목록을 일부러 갈라 배선을 잰다) | `tests/test_slow_cards_20260925.py::test_history_header_counts_only_days_it_could_read_and_says_what_it_merged` · `::test_history_period_label_follows_the_cards_own_daily_list` · `::test_history_passes_the_card_key_to_the_label` |

L5: 전역 `os.replace` 를 가는 두 테스트가 **이 스파크 경로만** 붙잡게 했다(다른 테스트의 렌더 daemon 스레드가 깨진
`replace` 를 밟거나 `Barrier` 에 끼지 않게). L7: 창 라벨을 모듈 전역(`_FRED_SPARK_START`)에서 값(`_SparkVals`)으로
옮겼다 — list 라 호출부·직렬화·스텁이 그대로 산다. 시그니처에 `until=` 을 더해 `lambda sid, months=12:` 스텁 4개를
`**kw` 로 열었고(#183), 배선 회귀의 소스 문자열 단언(`"_fred_monthly(sid)"`)을 AST 로 다시 썼다(#19).

⚠️ 못 보는 축(#274): 스파크를 비운 **사유는 로그에만** 있다 — 카드엔 차트·칩이 없을 뿐 '왜' 를 말하는 칸이 없다
(옛 판의 스파크 실패도 같았다 — #43 의 선재 부채). 매크로 가이드(ℹ️)에 한 줄을 더하려 했으나 그 가이드는 사용자가
항목 수를 묶어 둔 자리다(2026-08-18 "설명이 계속 rolling 되는데 적절하지 않다" — `<li>` ≤ 4 회귀가 잡았다) · 일별·주간 계열은 대조하지 않는다 · `runpy` 처럼 로더의
`exec_module` 을 안 거치는 실행은 지연 리다이렉트도 안 닿는다(그 테스트는 HOME 으로 막았다).

뮤테이션 34종(conftest 4 · 스파크 23 · `--history` 6 · `pct_style` 판정 1)이 전부 겨냥한 테스트에 잡혔고 복원 md5 가 일치했다.

## #420 — 배포로 설명되는 봇 재시작은 경고하지 않는다 · 크래시는 systemd 가 말한다 (`trade/tests/test_bot_health.py` +17 · `tests/test_regression.py` 날짜 1 · 2026-09-26)

VM 실측(2026-09-26 `trade.bot_health`): 24시간 창에 봇 시작 4회 = base merge 4회(80c0e6c·2a0b3da·af57db1·88944f2
— `~/stock-trade` 는 같은 base 를 추적해 merge 마다 trade-bot 을 재시작한다)인데 `NRestarts=0` 이어도 매번 "창 안에서
봇이 4번 시작했다 … 반복해 죽는다" ⚠️ 가 떴다. 크래시는 systemd 가(죽은 봇을 Restart= 로 다시 띄울 때만 `Scheduled
restart job` 줄), 배포는 봇 체크아웃의 reflog 가 안다(#86).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 재현 | 시작 4회가 전부 배포 직후(merge → 타이머 틱 → reset 의 **실측 간격 74~124초**)면 ⚠️ 가 없다 · ④ 줄이 `시작 4회(전부 배포 직후)` 로 사실을 말한다(#43) · 창은 실측 최대 간격을 덮고 그 밖·배포 전의 시작은 설명하지 않는다 | `::test_starts_explained_by_deploys_do_not_warn` · `::test_the_slack_covers_the_measured_reset_to_start_gap` |
| ② 크래시 | systemd 자동 재시작 줄이 앞선 시작은 배포 직후여도 크래시(새 판이 곧바로 죽는 루프) · 한 번이라도, reflog 를 못 읽어도 말한다 · 크래시 줄은 직전 시작 뒤·이 시작까지에만 속한다 · 줄머리 앵커라 봇 줄에 실린 같은 문구는 크래시가 아니다 · ④ 줄 `(배포 직후 N · 크래시 N · 그 밖 N)` | `::test_crash_restarts_warn_even_right_after_a_deploy` · `::test_one_crash_is_named_even_with_few_starts_and_without_the_reflog` · `::test_attribute_starts_crash_needs_a_line_between_the_previous_start_and_this_one` · `::test_a_crash_line_cannot_be_forged_by_a_bot_line` |
| ③ 그 밖 재시작 | 설치기+auto-update 의 **이중 재시작**은 한 배포로 설명된다(독립 리뷰 #2) · 크래시도 배포도 아닌 재시작은 두 번부터 말하고(한 번은 수동일 수 있다) **최근** 시각을 보이고 생략 수를 밝힌다 · 원인 후보에 수동·watchdog·재부팅 · reflog 가 창 도중부터거나 비었으면 '대조하지 못했다' 고 말한다 · 창 안의 시작만 판정한다(넓힌 저널 아님) | `::test_one_deploy_can_explain_the_installers_double_restart` · `::test_unexplained_restarts_are_named_newest_first_and_counted` · `::test_a_single_unexplained_restart_is_not_a_warning` · `::test_reflog_coverage_starting_inside_the_window_is_said` · `::test_only_window_starts_are_attributed` |
| ④ 판정 불가 | reflog 를 못 읽으면(root 로 돌려 dubious ownership · git 없음 · 저장소 아님) 옛 경고를 사유와 함께 · ④ 줄에 체크아웃과 사유 · git 의 여러 줄 오류는 **첫 줄만**(판정 문장이 두 줄로 쪼개지지 않게) · 저장소가 아니면 빈 목록이 아니라 None · 절대 안 던진다 | `::test_unreadable_deploy_record_keeps_the_old_warning_with_the_reason` · `::test_read_deploys_keeps_only_the_first_stderr_line` · `::test_read_deploys_never_raises` |
| ⑤ 생산자·배선 | 임시 저장소에서 **실제 git** 으로 commit·`reset --hard` 를 만들어 reflog 를 읽는다(#155) · `collect` 가 봇 유닛의 **WorkingDirectory** 체크아웃을 읽고(systemd 에 묻는다) 못 물으면 이 모듈의 체크아웃 · 다른 `collect` 테스트는 배포 기록을 비워 둔다 | `::test_read_deploys_parses_a_real_git_reflog` · `::test_collect_reads_the_reflog_of_the_bots_own_checkout` · `::test_collect_asks_systemd_for_the_working_directory` |
| ⑥ 날짜 시한폭탄 | 블로그 수집 테스트의 pubDate 를 시계에서 파생(리터럴 09-12 가 오늘 `_MAX_AGE_DAYS` 14일을 채워 base 도 빨간불이었다, #249·#291·#342) | `tests/test_regression.py::TestFlowTrendDiagnosis20260818::test_collector_applies_the_title_gate_and_counts_it_apart` |

⚠️ 못 보는 축(#274): 봇 코드가 안 바뀐 갱신(문서·NOAH 만 바뀐 merge — 재시작 없이 `reset --hard` 만 한다) 직후
5분 안에 수동·watchdog 으로 뜬 시작도 배포로 센다(크래시는 systemd 줄로 따로 가르므로 해당 없음) · 재부팅 뒤 시작은
설명하지 않는다(경고 문구가 원인 후보로 댄다).

독립 리뷰(1차 체크포인트 d05a403): Blocking·High 없음, Medium 4 · Low 5 · 생존 뮤테이션 11(동등 4) — 전부 반영.
반영 뒤 뮤테이션 20종(창 30초 · 하한 · 크래시 무시 · 크래시 경계 · 앵커 제거 · 크래시 경고 제거 · 문턱 1 · 경고 안 함 ·
오래된 시각 · 생략 수 · 대조 못 함 · stderr 통째 · ④ 섞임 꼬리 · ④ 못 읽음 꼬리 · 넓힌 저널 · 작업 디렉터리 무시 ·
작업 디렉터리 안 물음 · 크래시 안 넘김 · 예외 여러 줄 · 크래시를 설명으로)이 전부 겨냥한 테스트에 잡혔고 복원 md5 가
일치했다.

## #421 — 테스트는 실제 홈을 못 건드린다: HOME 격리 + 쓰기 가드 (`tests/test_home_isolation_20260927.py` 21건 · 옛 회귀 3건 다시 씀 · 2026-09-27)

#417 이 후속 과제로 남긴 것(나머지 오염 테스트 · '홈에 쓰면 실패' 가드)을 닫았다. 감사 훅으로 세 트리를 재자 **90개
테스트가 운영 디렉터리에 131가지** 쓰기를 했다(가계부·모의투자 가짜 체결·`auto_audit.jsonl` 삭제·캐시 mtime 밀기 ·
`~/.trade` 원장). 캐시 상수를 하나씩 옮기던 목록 대신 루트 conftest 가 **HOME 을 세션 임시 디렉터리로** 옮기고(`.env`
자동 로드도 끈다 · 실제 홈을 가리키는 경로 지정 변수도 지운다) 그래도 실제 홈을 쓰면 **막고 그 테스트를 실패시킨다**.

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 판정(순수) | 쓰기 계열 이벤트 전부(열기·삭제·이름변경 **양쪽**·mkdir·rmdir·rmtree(3.10 의 **1인자** 모양 포함)·utime·chmod·chown·truncate·link(**원본**도 — 홈 안 파일에 홈 밖 이름을 붙이면 그 이름으로 쓴 게 홈에 닿는다)·symlink·setxattr·removexattr·sqlite(`file://localhost`·빈 권한·3.10 의 bytes·`%HH`·`#` 조각)·bytes·PathLike·선두 `//` 표기·`O_RDONLY|O_TRUNC`) · 막지 않는 것(읽기·fd·dir_fd 상대 — cwd 를 홈으로 옮겨 이벤트마다 **dir_fd 자리**(remove·rmdir 1 · mkdir 2 · utime 3)를 지우면 걸리게 · `.pyc` 와 `__pycache__` 디렉터리 자체 · `PYTHONPYCACHEPREFIX` 접두 아래 · 메모리·읽기전용·immutable·빈 이름 sqlite · 다른 권한의 URI · 모르는 이벤트) · **가장 긴 루트**(홈 안 레포 허용 · 형제 체크아웃 보호 · 접두어만 같은 형제 무관 · 같은 길이면 허용 · `/` 는 보호도 허용도 안 됨) · 심볼릭 링크 홈은 **두 표기 모두** · `PermissionError` + 기록 먼저 · 기록이 실패해도 막는다 · 지킬 홈 = 바깥 세션 값(없으면 `$HOME`) + 계정 홈은 **늘** · 내보낼 목록에 `/` 없음 · 자식 기록 파일은 **완결된 줄만** · 자식 줄은 **띄운 테스트**를 말한다 · 범인 줄은 레포 `.venv` 안 줄을 건너뛴다 · 레포가 읽는 경로 지정 변수(`…_DIR`·`…_PATH`·`…_HOME`·`…_FILE`)는 **전부** 세션 시작 대조 대상(이름공간 목록이 새 변수를 놓치면 걸린다, #24) | `::test_writes_under_the_real_home_are_named` · `::test_reads_and_unplaceable_paths_pass` · `::test_a_relocated_pycache_prefix_is_the_interpreters_cache` · `::test_the_longest_matching_root_decides` · `::test_a_symlinked_home_is_guarded_in_both_spellings` · `::test_the_hook_records_then_raises_the_os_error_type` · `::test_a_failing_record_still_blocks` · `::test_real_homes_prefers_what_the_outer_session_said` · `::test_the_session_allows_the_repo_and_temp_even_inside_a_protected_home` · `::test_blame_skips_frames_inside_the_repo_venv` · `::test_a_child_line_names_the_test_that_spawned_it` · `::test_every_path_env_var_the_repo_reads_is_checked_at_session_start` · `::test_child_log_reads_only_complete_lines` |
| ② 진짜 연산 | 실제 인터프리터에서 `pathlib`·`os`·`shutil`·`sqlite3` 18가지 연산(선두 `//` 로 여는 쓰기 포함)을 가짜 실제 홈에 건다 — 연산마다 기록 ≥1 · 전부 막힘, 단 `os.makedirs(exist_ok=True)` 는 **표준 라이브러리가 예외를 삼킨다**(그래서 fixture 가 기록을 읽어야 한다) · 홈은 한 글자도 안 바뀐다 · 읽기와 홈 파생 경로는 통과(#155 이벤트 모양을 손으로 짓지 않는다) · `-X pycache_prefix` 를 가짜 실제 홈 안에 두고 가드가 걸린 뒤 모듈을 처음 import 해도 기록 0건·`.pyc` 는 실제로 써지고 같은 홈의 다른 쓰기는 막힌다 · ⚠️ 회귀는 **지금 인터프리터 하나**만 잰다 — CPython 3.10·3.11·3.12·3.13 에서 같은 연산(+`tempfile.mkstemp`)과 setxattr·removexattr·link·sqlite URI 의 이벤트 모양을 한 번씩 쟀다(2026-09-27 일회성 실측, 자동 아님 · 3.10 만 sqlite 경로가 bytes, rmtree 인자가 하나) | `::test_real_operations_are_blocked_in_a_real_interpreter` · `::test_a_pycache_prefix_inside_the_home_does_not_fail_imports` |
| ③ 중첩 pytest | 예외를 **삼킨** 쓰기·삭제·자식 쓰기·**환경을 지운 자식**(`env={…}` — 세션이 sitecustomize 에 구운 값으로 지킨다)의 쓰기가 그 테스트를 error 로 만들고 호출 **줄**(`파일:줄`)을, 자식 줄은 그 자식을 **띄운 테스트**를 지목한다 · 창 밖 쓰기(수집 시점 프로세스·**자식** · 마지막 테스트 **뒤** 프로세스·자식)는 세션 끝 절에**만** 나오고 이미 지목된 쓰기는 거기 다시 안 나온다(이중 보고 없음) · 종료 코드는 **1**(TESTS_FAILED) · 홈 파생 경로·tmp_path·경로 지정 변수(`XDG_*_HOME`·`TRADE_*`·`TRADINGAGENTS_*` 중 가드가 막을 **절대경로**만 지운다 — 홈 밖·상대경로·`XDG_RUNTIME_DIR` 는 둔다)·`.env` 차단은 통과 · 가짜 홈 무변 · 바깥 자식 가드는 넘겨받는다 · 안쪽 세션이 끝나면 `noah-test-*` 임시 디렉터리가 남지 않는다 | `::test_a_nested_session_fails_the_culprits_and_keeps_the_home` · `::test_a_write_outside_every_test_window_fails_the_session` |
| ④ 이 세션 | HOME = conftest 가 만든 임시 디렉터리(지킬 홈 밖) · `.env` 는 **변수가 아니라 동작으로**(`load_dotenv` 가 `False` 이고 값이 안 들어온다) · 지킬 홈 쓰기는 막는 판정(쓰지 않고 판정만) · 자식 가드가 conftest 두 함수의 **소스 그대로**(#38) · 가드 디렉터리 둘이 경로에 있어도 서로를 잇지 않는다(옛 판은 재귀로 가드 0개, #401 부터) | `::test_this_session_runs_with_a_temp_home_and_dotenv_off` · `::test_the_child_guard_runs_the_same_source` · `::test_two_guard_layers_do_not_chain_into_each_other` |
| ⑤ 옛 python-dotenv | `PYTHON_DOTENV_DISABLED` 를 모르는 판(1.0.1·1.1.1 — `trade/requirements.txt` 가 1.0.1 을 고정한다)이면 conftest 가 **동작으로** 재서 `load_dotenv` 를 갈아 끼우고 자식 sitecustomize 에도 같은 소스로 싣는다 · 같은 프로세스에서 conftest 를 한 번 더 올려도(중첩 세션) 'native' 로 잘못 읽지 않는다 · 반대 증거: 대역은 정말 스위치를 모른다 · 실물 1.0.1 설치본을 경로 맨 앞에 두고 이 파일 전체를 돌려 통과(일회성 실측 — 옛 판에선 `test_dotenv_is_off` 가 실패했다) | `::test_an_old_dotenv_without_the_switch_is_turned_off_here_and_in_children` |
| ⑥ 옛 계약 다시 씀(#222) | 목록 선언 대조 → 세션 HOME 이 실제 홈 밖 + 홈 경로를 import 시점에 굳히는 모듈(옛 목록 **밖**의 `bot.paper_trading` 포함)이 그 임시 홈 아래 + 격리는 fixture 가 아니다 · 새 인터프리터에서 루트 conftest 가 레포 모듈을 안 올리고 모듈 상수가 **그 프로세스의** 임시 홈 아래이며 끝나면 지워진다 · 스냅샷 경로 셋은 **실제 홈** 밖(비교 대상이 `Path.home()` 이 아니다) · 지킬 홈 목록은 바깥 값만이 아니라 계정 홈도 담는다 | `tests/test_regression.py::TestNoOutboundHttpInTests20260911::test_production_disk_caches_are_redirected` · `::test_root_conftest_preloads_nothing_bot_tests_mock` · `tests/test_fred_spark_cache_20260925.py::test_the_snapshot_caches_are_isolated_from_the_operator_home` · `::test_real_homes_prefers_what_the_outer_session_said` |

재현(§Pre-commit 9): 옛 conftest 에선 ③ E2E 의 세 테스트가 전부 통과(=가드 없음)였고, 새 conftest 의 첫 판에선
`test_child_write` 만 통과했다 — 그게 위 ④ 마지막 줄의 재귀였다(`PYTHONPATH` 에 가드 두 벌을 두는 독립 재현으로
`RecursionError` 확인). 전체 실행 전후 스냅샷: 실제 홈 변경 0건(옛 판 17 변경 · 2 생성).

⚠️ 리뷰를 기다리며 재서 찾은 둘(2026-09-27): (a) 운영자가 `PYTHONPYCACHEPREFIX` 를 실제 홈 안에 두면 `.pyc` 가
`__pycache__` 없는 경로로 와서, 세션에서 모듈을 처음 import 한 테스트가 **거짓 실패**했다(실측 `1 passed, 1 error`)
— 예외 규칙을 `__pycache__` 한 표기로만 적은 탓이다(#24) (b) `os.path.abspath('//root/x')` 는 `//root/x` 를 남겨
실제 홈 쓰기가 루트 비교를 **빠져나갔다**(실측 판정 `None`). 둘 다 가드 함수 안에서 고쳐 자식 가드도 같은 소스로 따라온다(#38).

⚠️ **독립 리뷰(2026-09-27, `0beaf23`)가 잡은 것** — Blocking 없음, Medium 셋, Low 일곱. 전부 다시 재고 반영했다.
(M1) `.env` 스위치는 python-dotenv **1.2 부터만** 먹는다 — 실물 1.0.1 을 경로 맨 앞에 두자 중첩 세션의 `test_dotenv_is_off`
가 실패했고, ④ 는 **변수만** 봐서 통과했다(#25 능력은 이름이 아니라 실측) → 동작으로 재서 갈아 끼우고(자식 포함) ④ 를
동작으로 바꿨다. (M2) 판정 규칙만 재던 회귀는 **세션이 넘기는 허용 목록**을 안 봐서 레포·tmp 를 빼거나 목록을 안
내보내도 통과했다 — VM 모양(레포가 지킬 홈 안)에선 `.pytest_cache` 가 막혀 빨간불이다(#20 배선은 태워야 보인다).
(M3) 셸의 `TRADE_DATA_DIR` 이 실제 홈을 가리키면 trade/tests 99건이 빨간불이었다(쓰기는 막혔다) → XDG 와 같은 판정을
레포 이름공간(`TRADE_*`·`TRADINGAGENTS_*`)에 걸었다 — 이름공간 목록은 회귀가 레포 코드를 훑어 전수로 대조한다(#24).
Low: 환경을 지운 자식(`env={…}`)은 가드가 **없었다**(굽힌 값으로 지킨다) · 백그라운드 자식의 쓰기가 엉뚱한 테스트
탓이 됐다(띄운 테스트를 적는다) · `__pycache__` 디렉터리를 **만드는** 것이 막혔다 · 컨테이너 `HOME=/` 가 빨간불이었다
(내보낼 목록에서 `/` 를 뺀다) · 셸에 낡은 바깥 값이 남으면 계정 홈이 빠졌다(늘 더한다) · 문서에 없던 우회(하드 링크
원본 · setxattr/removexattr · `file://localhost`·`%HH` URI — 막았다 / `ATTACH`·`VACUUM INTO` · mkfifo·mknod · 3.12 이하
`dbm` — 못 보는 축에 적었다) · 생존 뮤테이션 20종(목록·창 밖 경로·이중 보고·종료 코드 값·dir_fd 자리·sqlite 예외·
`O_TRUNC`·3.10 rmtree 모양·`.venv` 제외·자식 기록 필드·`_HOME` 접미·기록 디렉터리 정리). 리뷰의 VM 모양 시뮬레이션
(레포가 지킬 홈 안)에선 세 트리가 전부 통과했다. 반영 뒤 재측정: 실물 1.0.1 로 이 파일 21건 통과 · `TRADE_DATA_DIR`
을 실제 홈으로 둔 trade/tests 1,775건 통과(그 경로엔 아무것도 안 생김) · `HOME=/` 통과.

뮤테이션 74종(처음 34종 — HOME 안 옮김 · 훅 설치 안 함 · fixture 가 실패 안 시킴 · 자식 가드 설치 안 함 · 바깥 자식 가드 안
넘겨받음 · 짧은 루트가 이김 · dir_fd 건너뛰기 삭제 · pycache 건너뛰기 삭제 · 읽기도 쓰기로 · sqlite ro 허용 삭제 · 경로 변수
안 지움 · dotenv 안 끔 · 세션 끝 침묵 · 레포 밖 호출 줄 · dir_fd -1 도 상대로 · 이름변경 대상 안 봄 · 기록 실패가 막기를 막음 ·
반쪽 줄도 읽음 · 계정 홈 안 봄 · 우리 가드도 이어 실행 · 자식 훅 설치 생략 · fixture 가 자식 기록 안 읽음 · `/` 도 보호 · 같은
길이면 보호가 이김 · 기록 없이 막기만 · 실경로 표기 안 봄 · 링크 표기 레포 허용 안 함 · 경로 변수를 판정 없이 전부 지움 · 선두
`//` 안 접음 · pycache 접두 무시 · 접두 형제까지 제외 · 접두 정규화 안 함 · 경로 정규화 안 함 · 루트 정규화 안 함 / 리뷰가
실측한 생존 19종(위 리뷰 절 — `busy` 재진입 방지는 관측 가능한 계약이 없어 뺐다) / 이번 반영분 21종 — 옛 dotenv 안 갈아
끼움 · 자식에 패치 안 실음 · 패치가 스위치 무시 · 프로브가 늘 native · 굽힌 보호 루트·기록 파일·값 안 씀(셋) · 자식 줄에 띄운
테스트 안 씀 · 하드 링크 원본 안 봄 · setxattr·removexattr 뺌(둘) · sqlite `//권한`·`%HH`·`#` 처리 뺌(셋) · `__pycache__`
디렉터리 자체 안 면제 · `/` 를 보호 목록에 남김 · 바깥 값이 있으면 계정 홈 뺌 · 이름공간 하나 빠짐 · 상대경로도 대조 · 갈아
끼운 판을 native 로 읽음 · XDG 규칙 통째로 뺌) 중 **73종**이 겨냥한 테스트에 잡혔고 복원 md5 가 일치했다. 남은 하나(루트
정규화 안 함)는 **등가 뮤테이션**이다 — 루트는 `realpath` 표기도 같이 넣는데 그게 `//` 를 이미 접는다(3.10~3.13 실측, 없는
경로 포함). 정규화 규칙을 한 벌로 두려고 코드는 그대로 뒀다.
⚠️ 첫 판엔 둘이 살아남았다 — '호출 줄' 단언을 pytest 노드 이름(`…py::test_x`)이 대신 만족시켰고(#75, 그 기록 줄만
잘라서 본다), `/` 제외는 접두어 검사가 `"//"` 가 되는 우연 때문에 **발화 경로가 없었다**(#291 — 판정을 고쳐 제외가
실제로 일하게 했다). 리뷰 전 판엔 리뷰가 20종을 살려 냈다 — 셋은 '세션이 실제로 넘기는 값'을 안 재서(#20), 하나(`busy`)는
관측 가능한 계약이 없어서, 나머지는 픽스처가 그 자리를 한 번도 안 태워서였다(#291·#91c).

⚠️ 못 보는 축(#274): 레포 체크아웃 안의 쓰기(VM 에선 운영 NOAH 체크아웃) · C 확장이 직접 여는 파일(sqlite 는 **연결한
파일만** — `ATTACH DATABASE`·`VACUUM INTO` 가 여는 파일과 3.12 이하 `dbm` 은 못 본다) · 감사 이벤트가 없는 연산(`os.mkfifo`·
`os.mknod`) · `dir_fd` 상대 경로 · 홈 **밖**에 둔 링크를 거쳐 홈 안에 쓰기(심볼릭 링크와 세션 **전부터** 있던 하드 링크 —
경로마다 `realpath` 를 풀지 않는다: 모든 `open` 에 디렉터리 단계마다 lstat 이 붙는다. 루트 쪽만 두 표기로 둔다) · 파이썬이
아닌 자식과 `PYTHONPATH` 까지 지운 자식(`clear=True` 창에서 띄운 자식 포함) · 이 conftest 가 import 되기 **전**의 코드
(진입점 플러그인)와 `python -m unittest`·`--noconftest` 실행 · 세션이 끝난 뒤(atexit) 쓰기와 우리보다 나중에 도는
플러그인의 `pytest_sessionfinish` 쓰기(막히지만 보고되지 않는다) · 지킬 홈이 레포·임시 디렉터리와 **같은** 자리
(`TMPDIR=$HOME` — 같은 길이면 허용이 이긴다) · 이 이름공간 밖의 서드파티 경로 변수(`MPLCONFIGDIR` 등 — 셸이 실제 홈을
가리키게 두면 막혀서 빨간불이 될 수 있다 · 재지 않았다, 안전은 가드가 지킨다) · 실제 홈 **읽기** · 가드 훅의 재진입 방지(`busy`)는 관측 가능한
계약이 없어 뮤테이션에서 뺐다.

## #422 — 키 조회 경합: 병렬 워커가 같은 키를 동시에 물으면 빈 값을 받았다 (`tests/test_env_key_race_20260928.py` 12건 · 기존 회귀 1건 누수 수정 · 2026-09-28)

`fcf_audit 181710.KS` VM 출력에 `pykrx: KRX_ID/KRX_PW 미설정 — … 첫 조회가 실패해 캐시됨` 바로 뒤 `KRX 로그인 완료` 가
찍혔다(09-07 #294 와 같은 모양 — 그날 실행은 따로 재지 못했다). 원인은 `env_key` 가 `_TRIED` 에 **먼저 표시**하고
`.env` 를 읽은 것 — 그 사이 같은 키를 물은 워커가 '조회했는데 없었다' 로 읽었다. 샌드박스 재현(가짜 `.env`,
16스레드 동시 · 새 프로세스 20회): 20회 전부 15/16 빈 판정 · 경고 15번. 형제 `dart_client._dart_key_from_env_file`
15/16 빈 값(20회 중 19~20회) · `get_dart()` 최종 싱글턴 키 없음 재현마다 20회 중 1~10회(스레드 전환 간격에 따라
다르다) · `dart_feed._dart_api_key` 14/16 None. 고친 판은 넷 다 20회 전부 0.
`bot` 모듈 운영 유닛 18개는 `EnvironmentFile`·`load_dotenv` 로 환경이 먼저 차 이 경로에 안 온다. ⚠️ 그러나 trade
대시보드(`trade-bot-dashboard` — 스레드 서버, `stock-trade/.env` 만 싣는다)는 회사 리포트에서 `get_dart()` 를 부르고,
그 파일에 DART 키가 없으면 `_dart_key_from_env_file` 이 `~/stock/.env` 를 읽어 **운영에서도** 이 경로를 탈 수 있다(독립
리뷰 M-2 — VM 의 `stock-trade/.env` 에 키가 있는지는 재지 않았다). 첫 판은 '사람이 돌리는 진단·프로브에서만 난다'
고 적었다(#24 영향 범위는 그 경로를 부르는 **모든** 유닛으로 셀 것).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 결정적 끼어들기 | 첫 조회 **도중에** 같은 키를 문 호출이 값을 받는다 — 조회 함수를 감싸 그 안에서 두 번째 호출을 띄운다(시간 경합에 기대지 않음, #128. 0.5초 대기는 옛 판을 잡는 속도에만 쓰인다) | `::test_a_caller_that_cuts_in_during_the_lookup_gets_the_value` |
| ② 락이 풀리는 순간 | 대기자가 락을 얻는 **순간** 값이 이미 환경에 있다 — `_ReleaseSpy` 가 `_TRIED_LOCK` 을 감싸, 이 테스트 스레드가 처음 락을 풀 때 다른 스레드가 `env_key` 를 끝까지 돈다. ⚠️ ① 은 환경 대입을 락 밖으로 옮겨도 통과했다 — 메인 스레드가 GIL 을 쥔 채 대입까지 끝내 20회 중 1회만 걸렸다(독립 리뷰 M-1) | `::test_the_value_is_in_the_environment_before_the_lock_is_released` |
| ③ 진단의 사유 | 조회 중인 키를 `env_diag` 가 '첫 조회가 실패해 캐시됨' 으로 부르지 않는다(락 안에서 상태를 읽고 끝나기를 기다린다) · `(환경, _TRIED)` 를 **한 번의** 락 안에서 읽는다 — 진단이 락을 푸는 순간 조회가 끝까지 돌아도 오진하지 않는다(L-6, `_ReleaseSpy`) · 아직 아무도 안 물은 키는 '아직 조회 전'(M-3 — 이 갈래를 단언하는 테스트가 레포에 0건이었다) · ⚠️ 반대 증거: **끝난** 조회의 실패가 캐시된 경우는 여전히 그 이름으로 부른다(#25) | `::test_diag_does_not_call_an_inflight_lookup_a_cached_failure` · `::test_diag_reads_both_facts_in_one_hold` · `::test_diag_before_any_lookup_says_not_yet_looked_up` · `::test_a_real_cached_failure_is_still_named` |
| ④ 조회 오류 로그 | `.env 폴백 실패` 경고는 이번에 락 밖으로 옮겼는데 지워도 잡는 테스트가 0건이었다(M-3) — `caplog` 로 문구를 값으로 잰다(삼키면 '키가 있는데 미설정' 의 원인이 묻힌다, #12) | `::test_a_lookup_error_is_logged_not_swallowed` |
| ⑤ VM 증상 | 배리어 16스레드 + 전환 간격 1µs(선례 `test_log_redaction_20260925`)로 `krx_login_ready()` 를 동시에 — 키가 `.env` 에 있으면 전부 True · '미설정' 경고 0 | `::test_parallel_krx_gate_sees_keys_that_are_in_the_env_file` |
| ⑥ '최초 1회' 경고 | 키가 정말 없으면 16스레드 전부 False 이되 경고는 **1번**(옛 판 16번) | `::test_missing_keys_warn_once_under_concurrency` |
| ⑦ DART 형제 | `dart_client` 자체 `.env` 읽기의 끼어들기(결정적) · `get_dart()` 를 동시에 부른 **호출자 전부**가 키 있는 클라이언트를 받는다(5회 반복) · `dart_feed._dart_api_key` 16스레드 전부 키 | `::test_dart_key_reader_cut_in_gets_the_key` · `::test_get_dart_never_hands_out_a_keyless_client` · `::test_dart_feed_key_under_concurrency` |

재현(§Pre-commit 9): base 의 세 파일(`env_keys`·`pykrx_client`·`dart_client`)로 첫 판 8건을 돌리면 3회 전부 **7건
실패 · 1건 통과**(통과한 것은 ③ 의 반대 증거). 뮤테이션: 첫 판 6종(락 안 재확인 제거 · 조회를 락 밖으로 · 환경
대입을 락 해제 뒤로 · 진단을 락 밖에서 · 1회 경고 락 제거 · DART 읽기 락 제거) 전부 잡힘. ⚠️ 그중 '환경 대입을 락 해제
뒤로' 는 **대입 앞에 0.05초 지연을 넣은 판**이라 잡혔다 — 지연이 창을 넓혀 테스트가 실제보다 세 보였다. 독립 리뷰가
**지연 없는** 같은 변형(① 로는 20회 중 1회)과 셋을 더 찾았다(`env_diag` 의 조회 여부를 늘 참으로 · `.env 폴백 실패` 경고
삭제 · 조회 여부만 락 밖에서 읽기) — ②·③·④ 에 더한 4건으로 넷 다 3회 모두 잡히고, 첫 6종도 그대로 잡힌다. 실패한
테스트도 각각 겨냥한 그것이었다. 뮤테이션은 실제로 일어날 변형 **그대로** 넣을 것 — 지연·확대를 넣으면 가드가 눈이
멀었는지 가릴 수 없다(#91c).
⚠️ 첫 판의 싱글턴 테스트는 **마지막에 대입된 싱글턴**만 재서 옛 판에서도 통과했다(키를 읽는 첫 생성이 가장 늦게
끝나 마지막에 대입되면 싱글턴은 멀쩡해 보인다 — 그 사이 끼어든 호출은 이미 키 없는 클라이언트를 받아 갔다). 호출자가
받은 것 전부를 재게 고쳤다(#91b).
⚠️ 테스트 헬퍼는 워커 예외를 **삼키지 않고 모아** 단언한다(L-5) — 삼키면 결과 목록이 짧아져 실패 문구가 `빈 판정
0/16` 처럼 원인과 무관한 말을 한다. 그리고 기존 회귀 `TestEnvDiagNamesTheBranch20260907::test_empty_in_first_env_does_not_hide_the_second`
가 `KRX_ID` 를 세션에 남겼다 — 없던 키에 `delenv(raising=False)` 만 하면 원상태가 기록되지 않아 `env_key` 가 채운 값이
뒤 테스트로 샌다(실측 'realval'). `setenv`→`delenv` 로 기록을 남기고 `_TRIED` 도 `monkeypatch.setattr` 로 갈아
끼운다(L-7, #30·#130).

못 보는 축(#274): `get_dart()` 의 동시 첫 호출은 여전히 클라이언트를 둘 만들 수 있다(둘 다 키가 있고 하나는 버려진다 —
잠그지 않았다) · `dart_feed` 의 두 번째 `.env` 폴백(`_ENV_TRIED`)은 `env_key` 가 빈 값을 낸 뒤에만 닿아 그대로 뒀다 ·
`_ReleaseSpy` 는 테스트 스레드의 **첫** 락 해제만 본다 — `env_key` 가 락을 여러 번 잡도록 바뀌면 그 뒤의 해제는 안 잰다 ·
스트레스형(⑤⑥ 와 ⑦ 의 뒤 둘)은 옛 판을 잡는 힘이 스케줄에 달렸다(샌드박스 20/20 · 고친 판에선 결과가 흔들리지 않는다) ·
값 캐시는 `env_keys._TRIED`·`dart_client._ENV_KEY_TRIED`·`dart_feed._ENV_TRIED` 셋이 전부이고, 리뷰가 더 훑은 `*_WARNED`
여섯 곳과 `_RATING_IMPORT_WARNED` 는 키가 정말 없을 때 경고를 중복으로 낼 뿐이라 그대로 뒀다 · 전역 락 안에서 파일을 읽어
다른 키의 첫 조회도 그동안 기다린다(L-4 — 키마다 한 번이고 로컬 디스크라 재지 않았다).

## #423 — 배포는 디스크만 바꾼다: 상시 프로세스의 재시작 조건이 그 import 폐포를 덮는다 (`tests/test_restart_closure_20260928.py` 70건 · 옛 #411 폐포 회귀 1건 이전 · 배포 전 독립 리뷰 두 번 반영 · 2026-09-28)

#422 fix(aae6ea6 — `bot/env_keys.py`·`bot/dart_client.py`)가 base 에 들어간 뒤에도 trade 대시보드는 재시작되지
않아 사용자가 손으로 재시작했다 — 재시작 조건이 `trade/*.py` 뿐이었는데 대시보드는 기업 리포트에서 **함수 안에서**
`bot.dart_client` 를 부른다. 상시 유닛(`deploy/*.service` 중 oneshot 이 아닌 7개)을 전부 재 보니 넷이 같은 병이었다:
trade 대시보드(bot 9 · `trade/scripts` 4 모듈 밖 · 메모리에 캐시하는 `trade/data/` 도 밖 — `mti_companies._REINFORCE_APPROVED_CACHE` 는 오버레이 mtime 만 보고 repo CSV 변경은 안 본다) · BeOn 리스너(자기가 최상위에서 import 하는 `trade/tg_entities.py`·
`trade/listener_health.py`·패키지 `__init__.py` 밖 — #411 을 형제에 안 옮김) · NOAH 대시보드(trade 7 · TradingAgents 41 ·
bot 하위 패키지 2 · `trade/data` 1 밖) · DAJU 리스너(재시작 규칙이 **아예** 없었다).

| 축 | 무엇을 재나 | 테스트 |
|---|---|---|
| ① 유닛 파생 | 상시 유닛은 `deploy/*.service` 에서 파생한다(#24) — 정책 표에 없는 상시 유닛이 생기면 실패(재시작 규칙을 정하라는 뜻), 없어진 유닛의 정책도 실패 · 유닛이 도는 체크아웃(`WorkingDirectory`)이 정책 표가 가리키는 스크립트의 체크아웃(`REPO` 기본값)과 같다(손으로 적은 매핑의 대조, 리뷰 L8) | `::test_every_long_running_unit_has_a_restart_policy` · `::test_unit_runs_from_the_checkout_its_restart_script_updates` (유닛 7) |
| ② 폐포 덮기 | 유닛의 import 폐포 전부가 **실효** 재시작 조건에 걸린다(trade 쪽은 `TRADE_RELEVANT` 게이트 ∧ 규칙) · 양성 대조 — trade 대시보드 폐포에 `bot/dart_client.py`(aae6ea6 경로) · BeOn 에 `tg_entities`·`listener_health`·위 패키지 `__init__` · 나쁜양파에 보증·필터·파서(20개 이상, #411 에서 이전) · NOAH 대시보드에 `trade/kg_candidates.py`·TradingAgents · DAJU 에 파서·`bot/dashboard.py` · 폐포 모듈이 **이름으로 가리키는 repo 데이터**(`trade/data/**` — 4개 전부 이름이 읽는 모듈 소스에 나온다)도 걸린다(양성 대조: 두 대시보드가 `reinforce_approved.csv` 를 읽는다) · 서버(대시보드)는 닿는 **가족 전체**(trade·bot 최상위와 그 `data/`, tradingagents 전부)를 덮는다 — NOAH 2026-06-11 선례 · 그 '가족 전체' 에 `data/` 가 실제로 들어 있다(오늘은 이름 탐지가 같은 4개를 덮어 이것만 빼면 위가 통과한다, 리뷰 H4) | `::test_restart_condition_covers_the_import_closure` (유닛 7) · `::test_family_files_cover_the_family_data_dir` |
| ③ 끊는 간선 | 리스너만 다른 가족으로 가는 간선을 **사유와 함께** 끊는다(나쁜양파 `trade/stock_link.py → bot/market.py` · BeOn `listen_beon.py → bot/daily_kr_flow.py` = `--why` 진단 전용) · 사유가 가리키는 간선이 실제로 있어야 한다(낡은 사유는 실패) · 같은 가족 안 간선은 못 끊는다 · 서버·봇은 끊지 않는다 | `::test_cut_edges_are_real_cross_family_and_listener_only` |
| ④ 음성 대조 · 넓은 부류 | 조건부 유닛은 테스트(`*/tests/`)·문서로 재시작하지 않는다 · **두 trade 리스너**는 주기 백필 스크립트·`bot/market.py` 로도 안 한다(DAJU 는 폐포에 `bot/market.py` 가 있어 재시작이 맞다 — 델타 리뷰 L②) · 조건이 폐포(서버는 닿는 가족 전체)보다 **넓은** 부류는 `_BROAD` 에 사유와 함께 선언한다 — 커밋될 파일 전수에서 `조건에 걸림 − (폐포 ∪ 선언)` 이 비어야 하고, 아무것도 덮지 않는 선언도 실패한다(델타 리뷰 L① B10: 하네스의 예측은 같은 정규식에서 나와 조건을 넓히는 변형은 예측도 같이 넓어져 통과했다) | `::test_restart_condition_ignores_what_no_process_imports` · `::test_restart_condition_is_no_broader_than_the_closure_and_declared_classes` (조건부 유닛 5) |
| ⑤ 배선(소스) | 각 조건 변수의 `if` 블록 **then 가지**가 그 유닛을 재시작한다(직접 또는 블록이 부르는 함수를 거쳐 · 주석 줄은 빼고 · 같은 들여쓰기의 `else`/`elif` 에서 끊는다) · 조건 변수는 계산하는 곳에서만 대입된다(재대입 금지) · VM 직접 push 경로(diff 없음)도 조건부 NOAH 유닛 전부를 재시작 · `sudo -n` systemctl 명령 **전체**(인자까지)가 그 drop-in 을 쓰는 설치기 **모두**의 NOPASSWD 줄(주석 아님 · 사용자 higgack)과 글자 그대로 같다 — `install.sh` 와 `install-trade-units.sh` 가 같은 파일을 번갈아 써서 마지막에 쓴 쪽만 남는다(리뷰 L6) · 같은 drop-in 을 쓰는 설치기는 **같은 줄을 같은 순서로** 쓴다(델타 리뷰 M② — 옛 `install-trade-units.sh` 는 자기 NOPASSWD 줄을 빼고 덮어써, 한 번 돌고 나면 trade-auto-update.sh 가 그 설치기를 못 불렀다) · trade 설치기를 부르는 권한도 실효 권한에 남는다 · 헬퍼 자체의 계약(주석 무시 · else 제외 · `_SUDO_N` 이 `.service` 접미·`--no-block`·`try-restart` 까지 명령 전체를 잡는다 — 델타 리뷰 C8)을 합성 스크립트로 · 두 배포 스크립트가 하네스가 가로채는 명령(sudo·systemctl·sleep·curl)을 **절대 경로로 부르지 않는다**(부르면 VM 의 `make test` 가 진짜 유닛을 재시작한다 — 델타 리뷰 L⑧, 반대 증거 포함) | `::test_restart_condition_is_wired_to_that_unit` · `::test_restart_condition_variable_is_assigned_only_where_it_is_computed` · `::test_vm_direct_push_restarts_every_conditional_noah_unit` · `::test_every_best_effort_restart_is_granted_by_every_writer_of_its_drop_in` · `::test_sudoers_parser_is_not_blind` · `::test_every_writer_of_a_drop_in_writes_the_same_lines` · `::test_wiring_helpers_ignore_comments_and_else_branches` · `::test_deploy_scripts_call_faked_commands_through_path` |
| ⑥ 배선(동작) | 두 스크립트를 임시 bare origin + 배포 체크아웃에서 **실제로 돌린다** — 가짜 `sudo`(`-n` 명령 **전부**를 ⑤ 의 실효 권한 + 운영자 1회 권한 `_OPERATOR_GRANTS` 와 글자 그대로 대조하되 임시 저장소 경로는 그 스크립트의 운영 체크아웃 경로로 되돌린다 — 옛 판은 systemctl 만 대조하고 설치기 호출은 무조건 통과시켜 설치기가 자기 권한 줄을 지우는 결함을 가렸다, 델타 리뷰 M② · 거절 문구는 로캘을 따른다: 하네스를 한국어 로캘로 돌려 `LC_ALL=C` 가 빠지면 갈래가 틀어진다, L⑤)·`systemctl`(유닛 상태)·`sleep`·`curl`(알림 본문 기록), 가짜 sleep·`is-active` 는 sudo 와 같은 사건 기록에 남아 **순서**를 잰다(L⑦), 운영 경로는 `STOCK_*`·`TRADE_*` 환경 변수로 갈아 끼우고(기본값이 운영 경로 · install.sh 로그도 `STOCK_INSTALL_LOG` 로, L⑥) 부모가 물려준 `GIT_*` 는 걷어낸다(L⑧) · 표본 변경마다 재시작된 유닛 = `_covered` 예측이고 **재시작한 유닛마다 `sleep` 을 거친 생존 확인이 뒤따른다**(유닛마다 재시작·비재시작 표본이 다 있다 · 한글 파일 이름 = git 이 따옴표를 씌우는 경로) · 체크아웃이 새 커밋으로 반영됐다 · VM 직접 push 는 NOAH 유닛 전부 · 할 일 없는 tick 은 기록 0건 · DAJU 네 갈래(비활성이면 되살리지 않음 · 권한 부재 · 기동에서 죽음 · 재시작 실패 원문을 HTML 이스케이프) · **두 trade 리스너도 돌고 있을 때만** 재시작한다(멈춰 둔 리스너를 켜지 않고 경보도 안 붙인다 — 델타 리뷰 M①, 재시작하지 않은 비활성 유닛은 생존 확인 대상도 아니다 B6) · trade 형제 **셋** 각각이 재시작 뒤 죽으면 배포 알림에 이름이 실리고 trade-bot 자체가 죽은 실패 알림에도 실린다(M③) · 형제 실패는 권한 부재(sudoers 재설치 명령)/재시작 실패(이스케이프한 원문·저널 명령)로 갈린다(L④) · 설치기가 바꿀 게 없어도(SUMMARY 없음) 멈추지 않고 알림엔 아무것도 안 붙이며, 요약도 'no changes' 도 아닌 출력은 '자동 설치 완료' 라 우기지 않는다(L③) · 설치기를 못 부르면(권한 부재/설치기 실패) 갈래를 말하고 trade-bot 은 재시작한다 · NOAH `deploy/` 변경은 install.sh 를 부르고(조건의 here-string 모양도 잰다 — A7) 권한이 없으면 실패를 알리며, 대시보드 재시작 권한이 없으면 같은 설치기로 자가 치유한다(L⑥) · 훅이 물려준 `GIT_DIR` 이 있어도 미끼 저장소를 건드리지 않는다(L⑧) | `::test_script_restarts_exactly_the_predicted_units` (noah·trade) · `::test_noah_vm_direct_push_restarts_every_noah_unit_and_an_idle_tick_restarts_none` · `::test_harness_ignores_git_env_inherited_from_a_hook` · `::test_trade_idle_tick_restarts_nothing` · `::test_daju_restart_outcomes_are_told_apart` · `::test_trade_listener_that_is_not_running_is_left_alone` (리스너 2) · `::test_trade_restarted_unit_that_dies_is_named_in_the_deploy_message` (형제 3) · `::test_trade_bot_death_carries_the_dead_siblings_into_the_failure_notice` · `::test_trade_sibling_restart_failures_are_told_apart` (형제 3) · `::test_trade_deploy_survives_an_installer_that_changed_nothing` · `::test_trade_installer_that_cannot_run_says_why` · `::test_noah_deploy_change_runs_the_installer` |
| ⑦ 폐포 규칙 자체 | 합성 패키지로 — 자기 가족의 함수 안 import 와 상대 import 는 따라가고, 위 패키지 `__init__` 을 세고, 다른 가족 모듈은 최상위만(함수 안은 안 따라감) · `if __name__ == "__main__":` 블록은 진입점에서만 세고 그 else 가지는 import 때 센다(리뷰 L4 — `bot/dart_feed.py` 의 CLI 블록이 trade 대시보드 폐포에 3개를 넣고 있었다) · 끊은 간선은 그 아래를 통째로 뺀다 | `::test_closure_follows_own_family_lazy_imports_but_only_top_level_of_others` |

재현(§Pre-commit 9): 옛 스크립트로 돌리자 trade 대시보드 폐포 중 13개와 데이터 4개가 조건 밖으로 나왔고 그 안에 aae6ea6 이 바꾼
`bot/dart_client.py`·`bot/env_keys.py` 가 둘 다 있었다. ⑥ 은 첫 실행에서 **운영 결함**을 하나 재현했다 — 설치기가 바꿀 게 없으면
SUMMARY 줄 없이 끝나는데 trade 스크립트가 그 출력을 grep 하다 `set -eo pipefail` 로 trade-bot 재시작 전에 멈췄다(`|| true` 로
고친 뒤 옛 줄로 되돌리면 전용 회귀가 실패함을 확인).

뮤테이션: 첫 판 25종(스크립트 16 · 폐포 규칙 5 · 데이터 4)에 더해 리뷰 반영분 39종을 돌렸다 — 리뷰가 옛 판을 통과시킨 스크립트 뮤테이션 20종(가드 반전 · 함수 첫 줄 `return 0` · 조건 재대입 · 호출을 else 로 · diff 범위 `"$REMOTE" "$REMOTE"` · 직접 push 호출을 실패 가지로 · `.service` 접미 · `try-restart` · 완료 직후 `exit 0` · 다른 유닛 상태 보기 · 매 tick 무조건 재시작 · 호출을 주석으로 · 권한 줄 주석·다른 사용자·다른 설치기로 옮김 · 게이트 반전 · 대시보드 조건 비우기 · `--no-block` · 대시보드 블록에서 리스너 재시작 · diff 에서 bot 제외)과 헬퍼 H4(`_family_files` 에서 `data/` 빼기), 새 가드 18종(DAJU 생존 확인·실패 갈래·이스케이프·quotePath·here-string 모양 · trade 사망 알림 셋·SUMMARY `|| true`·quotePath · `__main__` 제외 셋 · 권한 파서 둘 · 주석/else 헬퍼 둘 · 유닛→스크립트 매핑)이 **전부 겨냥한 테스트에서** 잡혔다(실패한 테스트 이름까지 대조, `-x` 없이 · 복원은 녹색 백업 + md5). 델타 리뷰 반영분은 46종 — 델타 리뷰가 살려 보낸 11종(DAJU `sleep 3` 제거 · `DEPLOY_CHANGED` 를 파이프 grep 으로 · `DEPLOY_CHANGED` 고정 · 대시보드·나쁜양파를 재시작 목록에서 빼기 · 실패 알림에서 `DEAD_NOTE` 빼기 · trade `sleep 3` 제거 · 확인 루프를 고정 목록으로 · BeOn 조건에 `bot/scripts` 추가 · `_SUDO_N` 좁히기 · install.sh 에서 설치기 권한 줄 빼기), 새 축 18종(리스너 가드 제거 둘·다른 유닛 보기 · 설치기 자기 줄 빼기·순서 바꾸기 · 'no changes' 문구 둘 · 실패 갈래 셋 · `LC_ALL=C` 빼기 다섯 · 절대 경로 호출 · `GIT_*` 물려받기 · 넓은 부류 선언 빼기), 옛 배터리 17종 재실행 — 이 전부 겨냥한 테스트에서 잡혔다.

최근 30일 실측(2026-08-31~09-28 KST, base first-parent 142커밋 — 커밋마다 부모와 `git diff --name-only`, 창 시작 커밋의 부모가
있는지 먼저 확인했다): trade 대시보드 재시작 32→130회(폐포를 바꾼 커밋 62 · 옛 조건이 놓친 것 31) · BeOn 3→31회(4 · 1) · 나쁜양파
31회 그대로(14) · NOAH 대시보드 114→136회(100 · 0 — 이 창에선 폐포를 바꾼 커밋이 전부 `bot/*.py` 도 바꿨다) · DAJU 0→136회
(101 · 101).

⚠️ 폐포 규칙의 근거: 자기 가족은 함수 안 import 까지(그 코드 경로는 이 유닛의 것 — aae6ea6 이 그 경로였다), 남의 가족은
최상위만(다른 가족의 헬퍼 하나를 부르는 유닛이 그 모듈의 다른 함수까지 부른다는 근거가 없다). 다 따라가면 허브 셋
(`bot.dashboard`·`bot.market`·`bot.daily_kr_flow`) 때문에 유닛마다 bot 131~157 · TradingAgents 58(전부) 모듈이 된다(실측 —
trade 유닛 넷은 131, NOAH 셋은 133·154·157) —
그 판으로 규칙을 만들면 모든 상시 프로세스가 모든 배포에 재시작한다.

못 보는 축(#274): 동적 import(`importlib`·`__import__` — 대시보드와 DAJU 는 가족 전체를 덮어 같은 가족 안이면 무해하고,
두 trade 리스너의 폐포엔 지금 없다, 실측) · 다른 가족 모듈의 **함수 안** import 가 실제 경로에 있는 경우(유닛이 덮는 가족 안에
머물면 무해 — 덮지 않는 가족으로 번지면 못 본다 · 리스너는 그 간선을 끊을 때 적는 사유가 그 판단이다) ·
파일 **이름을 소스에 안 적고** 조립해 읽는 repo 데이터(`_data_read_by` 는 `trade/data`·`bot/data` 를 이름으로 찾는다 — 서버는
가족의 `data/` 전체를 덮어 무해 · 두 trade 리스너의 폐포가 읽는 repo 파일은 `trade/scripts/requirements.txt` 하나이고
`tg_entities.pinned_telethon` 이 부를 때마다 읽어 캐시하지 않는다, 실측) · 진짜 systemd 의 시간(재시작 뒤 생존 확인은 3초 창 —
그 뒤에 죽는 프로세스는 배포 알림에 안 잡힌다) · 생존 확인이 보는 것은 **기동**뿐이다(재시작을 부른 모듈이 함수 안 import 면 —
trade 대시보드의 `bot.dart_client`, DAJU 의 `bot.dashboard` — 첫 요청·메시지 때 올라와, 그 모듈이 깨져도 확인은 통과한다, 델타
리뷰 L⑨) · `-n` 없는 sudo(stock-bot·trade-bot 재시작)는 레포가 쓰지 않는 운영자 권한에 기댄다(SETUP.md 의 `stock-bot` 줄 —
trade-bot 줄은 레포에 적힌 곳이 없다) — 가짜 sudo 는 대조하지 않고, 없으면 "배포 실패" 알림이 나가 조용하지는 않다 ·
진짜 sudoers 의 의미(가짜 sudo 는 권한 줄을 글자 그대로만 대조한다) ·
DAJU 는 **돌고 있을 때만** 재시작한다 — 재시작 사이에 온 알림은 백필 경로가 없어 놓칠 수 있다(형제 trade 리스너는
주기 sync 가 회수한다).

⚠️ 셀프리뷰가 잡은 것: 첫 판은 음성 대조에 `trade/data/reinforce_approved.csv` 를 넣어 '데이터로 재시작하면 소음' 이라고
**재지 않고 단정**했다(#165) — 코드를 읽으니 그 CSV 는 메모리에 캐시되고 repo 파일의 변경은 안 본다. 그대로 뒀으면 회귀가
실재하는 낡음을 축복했다(#19). 데이터 축을 측정으로 바꿨다.

⚠️ 독립 리뷰가 잡은 것: (H1) 첫 판의 재시작 빈도는 **얕은 클론**에서 센 값이었다 — `git log --since=30.days` 가 shallow
경계에서 잘려 창이 18.4일이었고, 경계 커밋은 `git show --name-only` 에 전 파일을 추가한 커밋으로 잡혀 모든 수가 1씩
부풀었다(위 수치는 다시 센 것). (M1) DAJU 는 재시작 뒤 살아 있는지 안 봤다 — 옛 판은 배포가 안 건드려 낡았지만 살아 있었고,
새 판은 새 코드가 기동에서 죽으면 `Restart=on-failure` 로 조용히 다시 뜰 뿐이었다(형제 trade 재시작 셋에도 같은 확인을
붙였다 — 이미 있던 `sleep 3` 을 같이 쓴다). (M2) ⑤ 가 소스 텍스트만 읽어 스크립트 뮤테이션 20종이 전부 통과했다 → ⑥.
(L2·L3·L5) `echo | grep -q` 는 pipefail 아래 목록이 파이프 버퍼를 넘으면 SIGPIPE 로 조건이 0 이 된다(실측 57KB 에서 10회 중 1회 ·
190KB 에서 전부 — here-string 은 전부 잡았다) · git 은 비ASCII 경로를 따옴표로 감싼다 · 실패 알림이 모든 실패를 '권한 부재' 로
적었다. 그 이스케이프를 bash 치환으로 쓰자 bash 5.2 의 patsub_replacement 가 `&lt;` 를 `<lt;` 로 만들어 sed 로 바꿨다(실측).

⚠️ 델타 독립 리뷰(`cb01fe7..eabe181`)가 잡은 것: (M①) 두 trade 리스너에 DAJU 의 '돌고 있을 때만' 가드가 없어, 멈춰 둔
리스너를 배포가 다시 켜고 새 생존 확인이 그때마다 경보를 붙였을 판이었다 — 같은 가드를 옮겼다(#38). (M②) `install-trade-units.sh`
가 자기 NOPASSWD 줄을 빼고 같은 drop-in 을 덮어써, 한 번 돌고 나면 trade 배포가 그 설치기를 못 불렀다(NOAH `install.sh` 가
되살릴 때까지 · 두 타이머의 순서는 우연) — 그런데 하네스의 가짜 sudo 가 설치기 호출을 무조건 통과시켜 **이 결함을 가렸다**
(#291 — 가짜가 진짜보다 관대하면 그 차이만큼 눈이 먼다). 두 설치기가 같은 줄을 같은 순서로 쓰고, 가짜 sudo 는 `-n` 명령
전부를 대조한다. (M③) trade 형제 셋 중 BeOn 사망만 태워 나머지 둘의 재시작 목록 줄과 실패 알림의 `DEAD_NOTE` 가 무가드였다.
(Low) 실패 갈래를 형제·설치기에 옮김 · `LC_ALL=C` · 'no changes' 를 '자동 설치 완료' 라 적던 것 · NOAH `deploy/` 경로 ·
sleep 순서 · 절대 경로 가드 · `GIT_*` · 넓은 부류 선언 · `_SUDO_N` 반대 증거 · 문서 수치(유닛마다 bot 131~157 · DAJU 정적 폐포
bot 최상위 123/192 — 첫 판은 'bot 전부' 라 적었다 · 리뷰 실측 30일 136회 중 35회가 정적 폐포 밖 변경).

## 수출입 형제 링크 NEW — 원천이 최근 5일 안에 새 데이터를 게시한 페이지 (`trade/tests/test_link_new.py` 63건 · `test_badonion_sources` 소스 문자열 단언 2건 다시 씀 · 2026-09-30)

사용자 "수출입에 여기 대시보드쪽에 업데이트가 되는것이 있으면 5일간 New 라는 표시가 있어서 체크해야한다는걸 내가
알아볼수 있게해줘" — 수출입 대시보드 상단 형제 링크 줄(고정 3개 + 나쁜양파 레지스트리 17개)에 NEW 를 붙인다.
기준은 **원천의 원 게시 시각**(`posted_at` — ingest_inbox 가 `forward_origin_date` 를 싣는다)이고, 창은 KST 달력일로
게시일 포함 5일(`trade.link_new.NEW_DAYS`)이다. 같은 대시보드 알림 카드의 NEW(`isAlertNew`)와 **같은 축**(posted_at)·같은
날짜(KST 달력일)이지만 창과 판정 자리는 다르다(카드는 서버가 `kst_day` 로 바꿔 실은 날을 브라우저의 KST 오늘과 비교해 7일 —
2026-10-04 까지는 posted_at 문자열의 앞 10자, 즉 **UTC 날**이라 KST 00~09시 글이 하루 일찍 찍혔다, 아래 '수출입 날짜 KST' 절).
`updated_at` 은 매 upsert(재포워드·재파싱 포함)마다 지금 시각으로 바뀌어 기준이 될 수 없다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 창은 KST 달력일 · 게시일 = 1일째 · 6일째엔 꺼진다 — 헬퍼와 **렌더 경로 둘 다**(렌더에 시각을 넣어 5일째 23:59 / 6일째 00:00 KST 를 E2E 로) | ✅ 자동 | `test_is_new_counts_kst_calendar_days_including_post_day` · `test_render_window_boundary_with_an_injected_clock` |
| 시간대 없는 시각(now·posted_at·먼 미래 거르기의 기준 셋 다)은 UTC — 호스트 로컬 시간대가 아니다(규칙 10a). 호스트 시간대를 **POSIX 문자열**로 바꿔 잰다(tzdata 없는 호스트에서도 동작 · 바뀐 오프셋을 재서 확인) | ✅ 자동 | `test_naive_now_is_utc_not_the_host_local_zone` · `test_parse_ts_naive_is_utc_not_the_host_local_zone` · `test_far_future_limit_reads_a_naive_now_as_utc` |
| 렌더의 기본 시계는 `link_new.now_utc()`(시간대가 붙은 UTC) — 렌더가 제 시계를 따로 읽으면 KST 호스트에서 배지가 9시간 일찍 꺼진다. 넣은 시각은 DB 원천과 아카이브 원천의 먼 미래 거르기에도 쓰인다(한 렌더에 시계는 하나) | ✅ 자동 | `test_now_utc_is_aware_utc_whatever_the_host_zone` · `test_render_reads_the_link_new_clock_when_now_is_not_given` · `test_latest_for_passes_the_clock_to_both_kinds_of_source` · 경계 E2E 의 `early` |
| 가이드 문구의 'N일' 과 배지 창이 같은 상수를 **호출 시점에** 읽는다 | ✅ 자동 | `test_default_window_is_read_at_call_time` · `test_guide_and_badge_read_the_same_window` |
| 툴팁 = 마지막 게시 시각(KST) · 게시일 포함 N일 — AI 보고서 아카이브는 '새 보고서 저장 · 저장일 포함'(가이드와 같은 말) | ✅ 자동 | `test_badge_html_shows_kst_post_time_in_tooltip` · `test_badge_html_words_follow_the_source` · `test_archive_badge_tooltip_says_saved_not_posted` |
| 게시 시각은 **파싱해** 비교하고 가장 늦은 것을 고른다(문자열 MAX 는 오프셋이 섞이면 틀린다 · 아카이브도 여러 건 중 최댓값) | ✅ 자동 | `test_latest_posted_at_parses_instead_of_string_max` · `test_latest_report_ts_picks_the_latest_of_many` |
| 판정할 수 없는 값(ISO 가 아닌 값 · KST 로 못 옮기는 달력 끝 0001·9999년)은 빼고 **몇 건인지 경고** — 그런 값 한 행이 렌더 전체를 OverflowError 로 멈췄다. 빈 값(None·'')은 '없음' 이라 안 센다 | ✅ 자동 | `test_parse_ts_rejects_values_kst_cannot_hold` · `test_latest_posted_at_warns_about_values_it_cannot_judge` · `test_latest_report_ts_skips_lines_that_are_not_records` |
| 극단값이 페이지의 **유일한** 게시여도 렌더는 그려지고, 값은 배지 단계의 안전망이 아니라 **읽는 자리**에서 걸러지고 말해진다 · 정상 행과 함께면 정상 행이 이긴다 | ✅ 자동(E2E) | `test_an_extreme_posted_at_alone_is_dropped_where_it_is_read` · `test_an_extreme_posted_at_does_not_break_the_dashboard` |
| 지금보다 1일(`FUTURE_SLACK`) 넘게 미래인 값은 원 게시 시각이 아니다 — 빼고 몇 건·가장 늦은 값을 경고. 여유의 **크기**는 리터럴로(9·23시간은 받고 25시간은 뺀다) · 경계는 받는다 | ✅ 자동 | `test_latest_posted_at_skips_far_future_values_and_says_so` · `test_future_slack_keeps_a_timezone_slip_and_drops_a_day_ahead` · `test_far_future_limit_reads_the_link_new_clock_by_default` |
| 읽기 전용 — DB 가 없으면 만들지 않고 경고도 안 남긴다 · 연결이 실제로 쓰기를 거절한다(`mode=ro`) | ✅ 자동 | `test_latest_posted_at_missing_file_is_none_and_not_created` · `test_latest_posted_at_opens_the_db_read_only` |
| 못 읽는 DB 는 그 링크만 판정하지 않고 경고를 남긴다(#12) · WAL 쓰기 연결이 열려 있어도 읽힌다 | ✅ 자동 | `test_latest_posted_at_corrupt_file_warns_and_returns_none` · `test_latest_posted_at_reads_while_a_wal_writer_is_open` |
| 렌더 경로 배선 — 게시가 창 안인 페이지에만 NEW(대만·비온·AI 보고서 아카이브 ✓ · 30일 전 중국 · 레퍼런스북 ✗), 배지는 붙은 모든 링크에서 라벨 뒤·화살표 앞 | ✅ 자동(E2E) | `test_render_puts_new_only_on_recently_posted_pages` — 픽스처는 제품 삽입 경로(`upsert_*`·`record`), 게시 시각은 지금 시계에서 파생 |
| 판정 원천이 있는 **모든** 링크가 새 게시가 있으면 배지를 받는다(고정 링크는 `_FIXED_LINKS` 표에서 만든다) · 링크 줄의 순서·구분자는 손글씨 앵커 때와 같다(고정 링크 순서는 리터럴) | ✅ 자동(E2E) | `test_every_judged_link_gets_its_badge_right_before_the_arrow` · `test_link_row_order_and_separators_are_unchanged` |
| 링크 줄의 모든 href 가 판정 원천을 갖는다 · 판정하지 않는 링크는 `reference.html` 하나(크기 고정) · 판정 원천 표의 오타는 직접 불러 잡는다 | ✅ 자동 | `test_every_link_in_the_row_has_a_declared_new_source` — 렌더된 링크 줄 = `_link_latest()` 키 집합(#24) |
| NEW 는 곁들이 — 조회든 **배지 생성**이든 한 링크가 던져도 그 링크만 배지를 잃고 대시보드·나머지 링크는 그대로, 사유는 경고로(#315·#12) | ✅ 자동(E2E) | `test_one_failing_link_does_not_break_the_dashboard` · `test_a_failing_badge_does_not_break_the_dashboard` |
| AI 보고서 아카이브 jsonl 에 dict 가 아닌 줄(리스트·문자열)이 섞여도 건너뛴다 — `load_runs` 는 JSON 이기만 하면 싣는다 | ✅ 자동 | `test_latest_report_ts_skips_lines_that_are_not_records` |
| **ingest 가 원 게시 시각(`forward_origin_date`)을 받은 시각(`date`)보다 먼저 쓴다** — 화면 가이드의 "다시 받거나 다시 파싱해도 켜지지 않는다" 는 이것 하나에 기댄다. 세 경로(나쁜양파·비온·한국 알림)를 `_ingest_group` 으로 태우고, 빈 원 게시 시각은 '없음', 둘 다 없으면 빈 문자열 | ✅ 자동(E2E) | `test_ingest_stores_the_original_post_time_not_the_receive_time`(3경로) · `test_posted_at_treats_an_empty_origin_as_missing` |
| 받은 시각으로 떨어진 글 수(`posted_at_from_date`)가 ingest counters 로그에 **항상**(0 이어도) 실린다 — inbox 전체를 매번 다시 돌아 누적이 아니라 지금 수이고, 신호는 늘어나는 것 | ✅ 자동(E2E, `main`) | `test_ingest_falls_back_to_the_receive_time_and_counts_it` · `test_ingest_main_logs_the_fallback_count_even_when_zero` |
| NEW 배지 셋(링크·카드·섹션)이 한 토큰(`--new`/`--new-on`)을 쓰고 흰/검 글씨 대비가 AA(라이트 5.38 · 다크 6.16) · 배지 면이 카드·페이지 배경과 비텍스트 3:1 이상(다크 `#d70015` 는 2.59 였다) | ✅ 자동 | `test_new_badge_css_is_defined_and_meets_aa` — 문턱은 리터럴(#66·#355) |

뮤테이션: 첫 판 24종이 전부 잡혔다(첫 실행에서 둘이 살아남아 고쳤다 — DB **여는** 단계의 실패 분기는 sqlite 가 비-DB 파일도
connect 에선 안 던져 한 번도 안 탔고(#291), naive now 변형은 샌드박스 로컬 시간대가 UTC 라 티가 안 났다). 셀프리뷰가
하나를 더 찾았다 — 판정 하나가 예외를 던지면 **대시보드 렌더 전체**가 죽었다(링크마다 따로 감쌌다). 독립 리뷰(뮤테이션
50종 중 7종이 실제 공백)가 그 격리가 **조회에만** 걸려 배지 생성 단계가 밖에 있다는 것, 화면 가이드가 약속한 전제
(ingest 우선순위)를 지키는 테스트가 없다는 것, 먼 미래 값·호스트 시간대·렌더 시계·고정 링크 위치를 아무도 안 잰다는
것을 잡았다 — 반영 후 45종이 전부 잡혔다. 반영분만 본 delta 리뷰(51종 중 11종 생존)가 또 셋을 잡았다: 판정할 수 없는
값을 **조용히** 버리고 있었고(지시서 #424 는 "몇 건인지 말한다" 고 약속했다), 극단값을 정상 행과 **함께** 심은 E2E 는 그
값을 최댓값으로 못 만들어 0001 경우를 아무것도 안 쟀고(#91c), 여유 상수를 테스트가 그대로 읽어 **크기**를 못 박았다(#66
— 9시간만 재면 12시간 여유도 통과해 23시간을 더했다). 반영 후 28종(리뷰 생존 11 + 새 코드 6 + 옛 가드 재확인 11)이 전부
겨냥한 테스트에서 잡혔다(`-x` 없이 · 베이스라인 초록 확인 후 · 복원은 녹색 백업 + md5).

**이 검사들이 못 보는 축**(#274):
- (a) **회수(백필)된 옛 글** — 놓쳤던 글을 나중에 받아도 게시 시각이 5일보다 오래됐으면 NEW 가 안 붙는다. 자동 회수는
  평소 최근 3일을 훑지만, 관련성 필터가 바뀐 배포 뒤엔 40일을 한 번 훑는다(#403) — 그때 들어온 글은 페이지에 새 행이
  생겨도 조용하다.
- (b) **재게시 글** — 나쁜양파가 다른 채널의 글을 재게시하면(#411) posted_at 은 재게시 시각이 아니라 원래 채널의 게시
  시각이다. 재게시가 며칠 늦으면 NEW 가 짧게 붙거나 안 붙는다(그 지연은 재지 않았다). 화면 가이드에 적었다.
- (c) ~~ingest 처리 순서~~ — **2026-10-04 해결**(아래 '수출입 날짜 KST · ingest 순서' 절). 옛 판은 inbox 를 앨범 먼저 ·
  단독 글 나중(도착 순서가 아니다)으로 돌아, 같은 (키, 월)을 옛 글이 나중에 쓰면 — 회수로 늦게 들어왔거나, 옛 글이 단독이고
  새 글이 앨범일 때 — 그 행의 posted_at·값이 옛 것으로 돌아갔다(delta 리뷰가 두 번째 경로를 실측). 지금은 단위를 **원 게시
  시각 순**으로 돈다(안정 정렬 — 같은 시각끼리는 inbox 순서).
- (d) **레퍼런스북**은 판정하지 않는다 — 원천이 '게시'하는 데이터가 아니라 연계표·큐레이션 참조표라 게시 시각이 없다.
  미매칭 후보 큐(`kg_candidates.csv`)는 첫 등록 **날짜**(`추출일` — `write_candidates_csv` 가 서버 로컬
  `datetime.now()` 로 적는다, 시각·시간대 없음)를 남기지만 쓰지 않았다: 블로그·DART 자동발굴 후보와 한 큐라 출처
  (`미매칭자동발굴`)로 걸러야 하고, 시간대 없는 날짜를 KST 창에 맞추려면 서버 시간대를 가정해야 하며(규칙 10a),
  뜻도 '새 데이터가 게시됐다'가 아니라 '검토할 후보가 생겼다'다.
- (e) **AI 보고서 아카이브**의 NEW 는 원천의 게시가 아니라 **새 유료 보고서가 저장됐다**는 뜻이다(`render_llm` 이
  성공할 때만 쌓인다 — 대시보드의 유료 보고서 요청(`mode=llm`)이나 CLI `--llm`. 채널 발송은 LLM 을 따로 불러
  아카이브에 안 남고, 부르는 타이머도 없다) — 가이드와 툴팁이 그렇게 밝힌다.
- (f) 배지는 렌더 시각으로 판정한다 — 대시보드가 10분마다 다시 그려지므로 NEW 가 붙고 떨어지는 것도 그 주기를 따르고,
  렌더가 멈추면 배지도 그 자리에 멈춘다(헤더의 렌더 시각이 그걸 말한다). 툴팁은 NEW 배지에만 있어, NEW 가 없는
  링크의 마지막 게시 시각은 화면에서 안 보이고 터치 기기는 툴팁을 안 보여준다. 판정할 수 없는 값·먼 미래 값 경고는
  그 값이 DB 에 남아 있는 동안 렌더마다(10분마다) 한 줄씩 찍힌다 — 고칠 때까지 사라지지 않는 것이 의도다.
- (g) WAL DB 는 읽기 전용으로 열어도 `-shm`·`-wal` 사이드카가 생기고 닫은 뒤에도 남는다(독립 리뷰 실측) — DB 파일
  자체는 안 바뀐다.

## #425 — 달을 키로 박은 미국채 테스트는 시계를 묶는다 (`tests/test_regression.py` 새 3건 · 기존 10건에 시계 묶음 · 1건에 갈래 단언 · 2026-10-01 · 배포 전 독립 리뷰 반영)

수출입 NEW 배포 게이트(`make test`)가 이번 변경과 무관한 `test_treasury_curve_spans_month_boundary` 하나에 막혔다 — 픽스처는
2026-09 곡선을 **달 키**로 박았는데 `bot/treasury_yield_client.py` 는 물어볼 달을 `date.today()` 로 고른다(`curve_for`·
`fetch_daily_curve`·`last_fail`). 미국채 모듈의 `date.today()` 만 강제로 옮기는 pytest 플러그인으로 관련 테스트 46건(선택자:
본문 AST 에 `treasury` · `fresher_diag` · `curve_for` · `fetch_daily_curve` · `fresher_than` · `last_fail` · `month_failed` ·
`macro_staleness_audit` · `_ust_stub` 중 하나가 나오는 테스트 함수 — 이번에 새로 넣은 3건을 더해 49건)을 여러 날짜에 돌렸다:
2026-09-08 전부 통과 · 10-01 1건 · 11-02 부터 6건(`_ust_stub` 사용 3 · `TestFlowTrendDiagnosis20260818` 의 202609 실패 스텁 3).
그리고 빨간불이 안 나는 쪽이 하나 더 있었다 — `test_why_does_not_bury_a_failed_probe_under_a_green_verdict` 는 11월부터
`month_failed` 대신 `no_overlap` 을 타고도 단언이 두 갈래 모두 '대조 실패' 라서 초록이었다(#91b — 10월엔 `curve_for` 가 직전
달로 아직 202609 를 물어 갈래가 안 바뀐다, 독립 리뷰가 실측으로 정정).

기존 10건의 내역: 실제로 미래에 깨질 7건(빨간불 6 + 조용히 갈래를 바꾸던 1) · 지난 달(2026-07·08)에만 시계에 기대던 1건
(`test_month_failed_needs_the_month_to_have_been_queried`) · **시계를 아예 안 읽는데** 가드가 달 리터럴을 보고 요구한 2건
(`fresher_diag` 를 통째로 스텁한 `test_treasury_verdict_names_the_series_and_carries_its_reason` · 달을 인자로 넘기는
`test_diagnostics_do_not_trust_a_stale_failure_cache` — 묶어도 무해하고, 주석이 그렇다고 말한다).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 미국채 클라이언트를 건드리는 테스트(본문이 `treasury_yield_client` 를 import·참조 · **모듈 맨 위**에서 import 한 그 모듈의 별칭·이름을 씀 · `_ust_stub` 를 부름)가 `YYYYMM` 리터럴을 **키·비교의 직접 피연산자**(딕셔너리 키 · 첨자 · 비교식, 묶음 표시 포함)로 쓰면 시계를 묶는다(`_freeze_ust_today` 또는 `_ust_stub`). 세 테스트 트리 전수 — 세 트리를 실제로 읽었는지 센다 · 대조 0건이면 실패(하한 5, 지금 11) | ✅ 자동 | `test_treasury_month_fixtures_freeze_the_clock` |
| 가드가 실제로 문다 — 비교·딕셔너리 키·첨자·묶음 소속 각각 · 맨 위 import 네 모양(별칭 · `from … import 이름` · `from bot import 모듈` · 별칭 없는 `import bot.…` 의 속성) · 본문 안 `from bot.treasury_yield_client import 이름` · 2027 년 달 · 클래스 메서드는 클래스 이름까지 · 묶었으면 면죄(헬퍼 둘) · 반대 증거: 달을 **호출 인자로** 넘기면(비교식 안이어도) 시계와 무관하다 · 미국채를 안 건드리면 대상이 아니다 · 남의 '트레저리'(자사주 `treasury_shares`)와 KRX 코드 모양 `200710` 은 대상이 아니다 · 맨 위에서 다른 모듈을 import 한 별칭도 아니다 · 달이 아닌 값(`202613`·`2026-09`)은 달 키가 아니다 | ✅ 자동 | `test_treasury_month_fixture_guard_fires` — 본 테스트와 같은 함수(#286) |
| 묶음이 이름뿐이 아니다 — 제품이 달을 고르는 그 경로(`curve_for` 의 첫 조회 달)가 묶인 날을 보고, `date` 의 나머지 동작은 그대로이며, `_ust_stub` 도 **넘긴 날로** 묶고(다른 테스트가 안 쓰는 날로 잰다), 테스트가 끝나면 묶기 전의 `date` 로 돌아온다 | ✅ 자동 | `test_freeze_ust_today_really_moves_the_products_clock` |
| 재려던 갈래를 못박는다 — 위 초록 테스트에 `month_failed` 단언을 더했다(시계를 안 묶은 옛 판은 11월부터 이 단언에서 실패) | ✅ 자동 | `TestFlowTrendDiagnosis20260818::test_why_does_not_bury_a_failed_probe_under_a_green_verdict` |

검증: 같은 플러그인으로 49건을 2026-08-03 · 10-01 · 10-31 · 11-02 · 12-31 · 2027-01-04 · 02-01 · 03-01 · 2030-07-15 에 돌려 전부
통과. 뮤테이션: 20종 — 묶음 무력화(헬퍼·`_ust_stub` 각각) · 되돌리지 않는 묶음 · `_ust_stub` 가 `today` 를 무시 · 가드가 비교/딕셔너리 키/첨자/묶음 소속을 안 봄(넷) · 호출 인자 안의 달까지 셈 · 늘 '묶었다' · 감지 끔 · 기존 테스트 하나에서 묶음 제거 ·
맨 위 import 해석 끔 · 속성/본문 `from … import`/본문 import 별칭 규칙 각각 끔 · 2026 년만 달로 · 세 트리를 한 트리로 · '트레저리' 낱말로 넓힘 · 맨 위 아무 import 나 셈 — 이 전부 겨냥한 테스트에서 잡혔다 (`-x` 없이 · 녹색 백업 + md5 복원). 하한 단언 하나만 지우는 변형은 단독으로는 살아남는다 — 하한은
감지가 눈멀 때만 무는 그물이고, '감지 끔' 변형에서 실제로 물었다(리뷰도 같은 결과).

배포 전 독립 리뷰(읽기 전용, ff17702): Blocking·High 없음 · Medium 1 · Low 5 — 반영: 맨 위 import 사각(M1) · 못 보는 축 문서화(L2)
· 무해한 묶음 두 곳의 주석과 '트레저리' 오탐 부류 — 감지를 이 모듈로 좁혔다(L3) · '10월부터' → '11월부터'(L4) · 발화 공백(2027 달 ·
`from … import` · 속성 · `_ust_stub` 의 `today` · 세 트리 범위, L5) · 46/49 선택자 명시(L6). 리뷰가 제안한 '헬퍼를 `tests/conftest.py`
로' 는 하지 않았다 — 감지를 이 모듈로 좁혀 다른 트리의 오탐 경로가 사라졌고, 지금 그 시계를 쓰는 테스트는 이 파일에만 있다.

**이 검사가 못 보는 축**(#274):
- (a) 미국채 모듈을 안 부르고 바깥 함수(`macro_staleness_audit._treasury_status` · `market_overview._fred_fetch_series` 등)로만
  타면서 달 키 응답을 심는 테스트 — 감지를 이 모듈로 좁히며 이 축이 넓어졌다(대신 남의 '트레저리' 오탐이 사라졌다).
- (b) 키를 함수 인자로 심는 모양(`monkeypatch.setitem(ty._FAIL, "202609", …)`) · 변수에 담은 달(`SEP = "202609"; ym == SEP`) ·
  f-string 으로 만든 달.
- (c) 테스트 함수 **밖**의 헬퍼·픽스처·모듈 수준 딕셔너리에 박은 달.
- (d) 묶음을 제품 호출 **뒤에** 부른 테스트 — 있기만 하면 묶었다고 센다.
- (e) **미국채 밖 모듈**의 같은 병 — 이 가드는 이 모듈의 시계만 본다. 날짜를 옮기는 플러그인도 이 모듈의 `date` 만 옮겼다.
- (f) 제품 쪽 — `_why` 의 `오늘(KST)` 은 서버 로컬 `date.today()` 라 UTC 서버에선 KST 자정~09시 사이 하루 전 날짜를 찍는다
  (규칙 10a). 이번 배포 범위 밖이라 별도 과제로 남겼다.

## #426 — 수주잔고 격주 보고서 5갈래: 이미 고친 표본 · 다음 절 제목 · 표 끝 너머 · 영업기밀 · 혼합 단위 캡션 + 앞 표 캡션 빌리기 (`tests/test_backlog_review_20261002.py` 178건 · `tests/test_regression.py` 계약 2건 다시 씀 · 2026-10-02 · 배포 전 독립 리뷰 · 배포전 셀프리뷰 · 2차 독립 리뷰 반영)

2026-10-02 보고서(미스 25건 · 종목 14개 · 갈래 5개, 갈래마다 원문 발췌 200자 1건)의 발췌를 **base 파서와 고친 파서**에 각각 태워
원인을 갈랐다(#92 이미 고친 것을 또 고치지 않게). 391710 은 이미 고쳐진 관측(base 파서가 4,015백만원으로 읽는다 — 09-19 03:42
배포의 4열 롤링 파서)이었고 나머지 넷은 진짜 결함이었다. 그 과정에서 갈래 밖의 **조용한 오답** 하나(외화 표가 앞 표의 원화 캡션을
빌린다 — 재현 6,000천USD → 60억원)가 나왔다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 391710 표본은 지금 파서가 읽는다(이미 고쳐진 관측 — base 에서도 통과하는 확인) | ✅ 자동 | `TestStaleObservations::test_the_sample_parses_with_the_current_parser` |
| 값이 나온 조회는 그 분기의 개선 여지 줄만 지운다 · 반증 못 하는 줄(`시계열이상` · 다른 분기)은 남긴다 | ✅ 자동 | `TestStaleObservations::test_a_success_clears_the_stale_miss_row` · `…keeps_rows_it_does_not_refute` |
| 원장 줄에 파서 지문(`ps`) · 보고서가 옛 파서 줄을 세고 · 재조회 대상에 옛 파서 줄(발췌가 있어도) · 캐시를 안 타는 프로브 경로(`out=`)의 성공도 해소 줄을 지운다 | ✅ 자동 | `TestStaleObservations` 4건(`…carry_the_parser_fingerprint` · `…which_rows_an_older_parser_saw` · `…include_rows_an_older_parser_saw` · `…uncached_probe_path_also_clears_it`) |
| 지문은 **import 시점**의 소스 — import 뒤 파일이 바뀌어도(배포 후 재시작 실패) 지문은 돌고 있는 코드의 것 · 레포 파일이 아니라 사본을 import 해 잰다(#365) | ✅ 자동 | `TestFingerprintIsTakenAtImport` 1건 |
| '옛 파서 관측' 계수는 다시 받을 원문이 있는 줄만(`refetchable` — 재조회 대상과 같은 술어) — `시계열이상` 을 세면 경고가 "`--refill` 이 갱신" 이라는 지킬 수 없는 처방을 단다(#380) · 같은 원장의 파싱 미스는 여전히 센다 | ✅ 자동 | `TestStaleObservations::test_series_anomaly_rows_are_not_called_stale` |
| 일반 라벨 `기말` 의 뒤쪽 문맥은 표 안에서만 — 다음 절 제목 `4. 매출 및 수주상황` 의 `수주` 를 못 빌린다 · 표 안의 문맥은 그대로 센다 | ✅ 자동 | `TestGenericLabelStopsAtTheTableEnd` 2건 |
| 빈 표 판정은 `_cut_table` 이 자른 표만 · 단위 판정보다 먼저(캡션이 `(단위 : )` 여도 빈 표) · 값이 찬 표는 여전히 개선 여지 | ✅ 자동 | `TestEmptyTableReadsOnlyTheTable` 4건 |
| 빈 표는 **모든** 자리가 빈 표일 때만 미공시(본사 빈 표 + 종속 못 읽은 표 = 개선 여지) · 합계 라벨 뒤에 값도 `-` 도 없으면 빈 표가 아니다 | ✅ 자동 | `TestOneEmptyTableDoesNotHideAnother` 2건 |
| `합계없음` 도 잘린 표에서 — 다음 절의 `합계` 가 사유를 `형식미지원` 으로 만들어 상세(`합계행 없음`)와 갈리지 않는다 · **관문을 통과한 표만** 본다 — 관문 밖의 `합계` 도 사유를 다시 가르지 않는다(2차 리뷰 L3, base 부터 있던 갈림 · 관문은 `_header_gated` 하나를 파서·음수 판정·관문 진단·`합계없음` 판정이 같이 쓴다) | ✅ 자동 | `TestTheTotalRowIsLookedUpInTheTable` 2건 |
| 영업기밀 생략 선언은 `명시적미공시` · 옛 개선 여지 줄 삭제 · 다른 문장의 영업기밀 언급만으로는 안 내린다 · **공개 대상이 수주잔고 자신**일 때만(표 밑 각주가 고객사명·발주처·프로젝트명을 영업비밀이라 해도 못 읽은 표는 개선 여지) · 조사·명사·기밀/비밀·영업상·동사 갈래마다 **영업기밀 갈래에만** 맞는 예문 · 창은 유계 · `공개`·`공시`·`기재` **바로 뒤에 조사(는·가·를)** 가 올 때만(2차 리뷰 M2 — `수주잔고의 공시와 관련하여 발주처명은 … 공개하지 않습니다`·`수주잔고 기재 기준: … 발주처는 영업기밀로 생략` 은 개선 여지, base 와 같다) · 조사 셋은 각각 그것 하나만 맞는 예문 · 영업기밀 뒤 동사 창 60자(먼 동사는 안 센다) | ✅ 자동 | `TestTradeSecretNonDisclosure` 15건 |
| 혼합 캡션의 금액 단위는 `원` 토큰(뒤의 `원` 이 맨 스케일을 이긴다 — 띄어 쓴 `백만 원` · 사이가 먼 것 · `(단위 : 백만, 천원)` 은 천원. 실측 캡션이 요구한 게 아닌 **의미 규칙**이다) · 그 `원` 은 캡션 **안**에서만 찾는다 · 금액 캡션은 그대로 · 기호가 붙은 스케일(`천㎡`·`백만㎥`·`천㎏`·`백만%`·`천‰`)은 금액이 아님 · 영풍 표는 백만원 | ✅ 자동 | `TestMixedUnitCaption` 19건 |
| 항등식은 맞는데 잔고 ≤0 → `잔고0이하`(원장에 안 남고 옛 줄 삭제) · 항등식이 깨지거나 · 다른 자리가 못 읽히거나 · 파서 관문 밖이면 여전히 개선 여지(관문 셋을 **하나씩** — 시작 열 · 납품 열 · 금액 단위) · 0 도 같은 갈래 · 6열(수량·금액) 합계행 · 건수 열이 낀 5값은 파서와 같은 부분열 탐색으로 · 금액쌍 항등식이 0 으로 맞으면 부분열 탐색으로 넘어가 잔고를 지어내지 않는다(리뷰 L8, base 부터 있던 결함) · 단 **더하는 열이 음수인** 항등식은 원천 값이 아니다 — 비고 열 0 이 붙은 `1,000 (400) 600 0` 은 탐색을 멈추지 않고 600백만원(2차 리뷰 L1, L8 이 들여온 오답 · base 와 같다) · 부호가 그럴듯한 0 항등식(`1,000 0 1,000 0`)은 여전히 멈춘다 · 3열은 기초, 4열은 기초·증가가 더하는 열 | ✅ 자동 | `TestNonPositiveBalance` 15건 |
| 표 자기 캡션이 외화·수량·빈 칸이면 앞 표의 원화 캡션을 빌리지 않는다 · 진단이 그 캡션을 지목 · 자기 원화 캡션은 그대로 · 콜론 없는 낱말(`단위당`)은 캡션 아님 · **같은 묶음의 캡션만 건너뛴다**(v3, 2차 리뷰 반영): 머리행 소캡션(붙여 쓴 것 · 띄어 쓴 `수량 (단위 : 대)`) · 연속 캡션 · 천원+건수 · `(주1)`·`(1)` 표식은 막지 않는다 · **묶음 밖 캡션이 하나라도 있으면 빈칸** — 사이 표를 건너 빌리지 않는다(`판매경로 (단위 : %)` 사이 표 3종[숫자 · `-` · `―`]은 `단위없음` 으로 그 캡션을 지목 — 옛 계약 '사이 표의 캡션은 막지 않는다' 를 다시 씀, #222) · 묶음 경계: 합계 · `※`/`☞` · `가.`/`1.` 제목 · 문장 끝(`.(단위` 포함) · `없음`/`없습니다` · 아래 항목(`(1) 국내`·`1)해외`, 앞이 공백·문두일 때만 — `수주총액(주1)`·`(1)` 은 아님) · 본문 칸 하나(숫자 · `-` · `―` · 연도 꼴) · **잔고 라벨**(`수주잔`·`계약잔`·`기말잔` — 머리행뿐인 국내 표 뒤 `[해외]`·`□`·`<>`·`○`·`()`·`가)`·`②` 표식 7종 × 머리행 3종, 2차 리뷰 H1d) · 주석형 표의 자기 행 뒤 라벨(`수주잔고, 기말`)은 빌리지 않는다(천USD·대·빈 캡션 → 빈칸, 원화 캡션이면 그대로 2,177백만원 — 2차 리뷰 H1a) · 금액 토큰 앞 창 40자는 **콜론 뒤만**(`(단위 : 중량-천톤, 면적-천㎡, 수량-천개, 금액-백만원)`) · 콜론 없는 `단위` 는 base 의 20자(산문·머리행의 먼 `천원` 을 안 집는다, 2차 리뷰 M1) · 창 가장자리에 걸친 캡션도 읽는다(훑는 범위 여유) · 잔고 라벨 경계에서 `잔량`(수량 열)은 뺀다 — 같은 표 머리행의 `수주잔량(단위 : 톤)`·띄어 쓴 `수주잔 량` 소캡션은 묶음을 안 끊는다(배포 직전 셀프리뷰 재현: base·e9a7fc4 의 60억원이 빈칸·사유 `합계없음` 이 됐다 — 라벨 꼴 셋을 `_unit_mult` 로 각각) · 갈래마다 그것 **하나뿐인** 픽스처 | ✅ 자동 | `TestCaptionIsNotBorrowedAcrossTables` 80건 |
| 빈 칸 자리표시자(`-`·`―`)는 묶음 경계의 본문 칸과 행 리더(`_row_values`·`_runs`)가 **같은 집합**(`_DASHES`) — 행 리더의 `―` 는 그동안 재는 테스트가 없었다(숫자 **사이**에 둬야 잰다, #91c) | ✅ 자동 | `TestPlaceholderSetIsShared` 1건 |
| 발송 전 재조회 — 지금 읽히는 옛 줄은 보고서에서 빠진다 · 할 게 없으면 원천 0회 · 키 없으면 '못 했다' 를 싣는다 · 재조회가 죽어도 보고서는 나간다 · 상한 40 과 남은 수 · 봇 태스크가 재조회 뒤 보낸다(별칭 import 로 요약만 보내는 변형도 걸린다 · **받을 사람을 재조회 앞에서** 본다 — 확인 줄이 재조회 줄보다 앞인지 AST 로, 2차 리뷰 L4) · CLI `--refill` 과 같은 상한 · 사유가 그대로면 줄을 지우지 않고 지금 지문으로 갈아 끼운다(` · ` 분리) · `원문미제공` 줄이 값을 내면 그 줄도 지운다 · 조회가 던지면 옛 줄을 지우지 않는다 · 건너뛴 사유는 HTML 이스케이프 | ✅ 자동 | `TestRefreshBeforeTheReport` 11건 |
| 합계행 발췌(머리 창 밖이어도 · 표 끝에서 잘림 · 머리 발췌와 **같은 자리**) · 원장(`exs`)에 폭 상한으로 · 보고서에 이스케이프해 실림 · `--ticker` 가 실패 분기의 원문·합계행을 찍음 | ✅ 자동 | `TestTotalRowExcerpt` 6건 |
| 원장 쓰기는 스레드 락(진행 중인 쓰기를 기다림 — 분기 지우기도 한 줄 지우기도) · 임시 파일은 프로세스별 | ✅ 자동 | `TestLedgerWritesAreSerialized` 3건 |
| 표본은 지금 파서의 것을 먼저 · CLI 요약이 '옛 파서'·합계행을 찍는다 | ✅ 자동 | `TestSamplesPreferTheCurrentParser` 2건 |
| 형제 `production_format_probe` 는 고칠 수 없는 사유를 단일 출처(`NON_FIXABLE_REASONS`)에서 | ✅ 자동 | `TestSiblingSweepUsesTheSameList` 1건 |
| 키가 없으면 **키가 없다고** 말한다 — `get_dart()` 는 키가 없어도 클라이언트를 돌려주므로(`__bool__` 없음) 키를 직접 보는 `dart_ready` 로 판정 · 발송 전 재조회와 CLI 여섯 서브커맨드(`--refill`·`--ticker`·`--doc`·`--list`·`--explain`·`--sweep`)가 같은 술어 · rc=1 · 원문을 받으러 가지 않음 · 실물 `DartClient(api_key="")` 로 태움(첫 판의 `get_dart → None` 스텁은 운영에서 나올 수 없는 값이었다, #155) | ✅ 자동 | `TestRefreshBeforeTheReport::test_without_a_key_the_report_says_it_could_not_refresh` · `…::test_every_cli_subcommand_says_a_missing_key` 6건 |
| 재조회 대상 — 옛 계약("발췌가 있으면 대상 아님")을 다시 씀: 발췌가 있어도 **옛 파서**의 줄이면 대상(#222) | ✅ 자동 | `tests/test_regression.py::…test_refill_targets_are_deduped_and_exclude_rows_that_have_one` |
| 09-18 빈 표 픽스처를 **실측 캡션 `(단위 : )`** 으로 되돌림('VM 실측 발췌 그대로' 라 적고 캡션을 바꿔 둔 것, #155) — 값이 찬 변형은 `단위없음`, 금액 캡션을 달면 `형식미지원` | ✅ 자동 | `tests/test_regression.py::TestBacklogRollingTable20260918` 2건 |

검증: 새 68건을 **base 에 그대로 태우면 52건 실패 · 16건 통과**(실측 — 통과 16건은 고친 뒤에도 참인 반대 증거와 '391710 은 base
파서가 이미 읽는다' 는 확인이다). 078340 의 첫 재현은 보고서의 잘린 발췌(`4. 매출 및 수`) 그대로라 옛 판도 통과했다 — 표준 절
제목으로 이은 픽스처로 다시 썼다(#91c). 091340 은 발췌만으로는 옛 판도 빈 표로 본다(실측) — 다음 절 번호 항목을 덧붙여야 관측된
갈래가 글자 그대로 나온다(재현은 가설의 지지, #165). 뮤테이션 1차 36종: 31종 잡힘 · 생존 4(M05 다른 자리 무시 · M06 관문 제거 ·
M07 0 제외 → 경계 테스트 3건을 더해 2차에서 잡힘 · M35 `drop_fixable` 사전 확인 제거 = 비용 최적화라 결과 불변) · 건너뜀 1(M08 —
편집기가 `㌀-㏿` 이스케이프를 실제 문자로 바꿔 앵커 0건, 이스케이프로 되돌린 뒤 2차에서 잡힘). 2차 5종(M05·M06·M07·
M08·M08b) 전부 잡힘. 배포전 셀프리뷰가 찾은 `refetchable` 의 3종(경고 계수 · 재조회 대상 · 술어 자체)과 `dart_ready` 의 3종(술어를 옛 `bool(dart)` 로 · 재조회만 되돌림 · CLI 한 곳만 되돌림)도 전부 잡힘. 녹색 백업 + md5 복원 · `-x` 없이(#384).

**배포 전 독립 리뷰(02dda44..ac56296) 반영** — 새 43건을 더해 111건. **base 에서 78건 실패 · 검토본(ac56296)에서 18건 실패**
(실측 — 검토본의 18건 = 고친 결함 15건[영업기밀 각주 3 · 캡션 귀속 8 · 지문 시점 1 · 잔고 0 쌍 1 · 봇 순서 1 · 합계 사유 1] +
영업기밀 갈래만 떼어 재는 예문 검사 3건[검토본엔 `_TRADE_SECRET_PAT` 이 없다]). 테스트 슈트가 녹화한 파서 입력 184개에서 검토본→고친 판
판정 차이는 `합계없음` 5건뿐(한국항공우주 픽스처 4건은 설명문 속 `기말잔고` 자리라 잘린 표에 합계행이 없다 · 1건은 값이 나오는 표),
base→고친 판은 29건(리뷰가 확인한 24건 + 그 5건). 미수집 경로 비용(합성 문서, 잔고 라벨 41곳): 400만 자 base 3.0초 · 검토본 4.6초 ·
고친 판 0.9초 · 1,200만 자 8.3 · 12.6 · 2.3초 — `_unit_mult` 가 라벨마다 문서를 처음부터 훑던 것을 창+여유로 묶었다.
뮤테이션 43종(영업기밀 8 · 캡션 귀속 12 · 단위 4 · L8·L3·L1·L5 · 리뷰 생존 15): 1차 39 잡힘 · 생존 2(`의`·`공시` 를 지운 변형 —
양성 예문이 다른 갈래 `수주잔고 … 기재하지 않` 에도 맞아 그 자리를 재지 못했다, #91b → 영업기밀 갈래에만 맞는 예문으로 바꾸고
그 사실을 테스트가 단언) · 건너뜀 1(앵커가 `_TABLE_END`·`_TABLE_BREAK` 두 곳에 같이 있었다 → 줄 전체로). 배포전 셀프리뷰가
`_SUBITEM` 이 머리행 각주 표식(`수주총액(주1)`)의 `1)` 에도 걸려 같은 표의 소캡션을 자기 캡션으로 만드는 것을 찾았다(검토본에도 있던
과잉 차단) → 앞이 공백일 때만 항목 머리 · 그 뮤테이션도 잡힘. **최종 판 43종 전부 잡힘**(영업기밀 갈래를 상수로 뺀 뒤 다시 돌림).
녹색 백업 + md5 복원 · `-x` 없이.

**배포전 셀프리뷰(e9a7fc4) 반영** — 리뷰 M1 을 고친 판은 한 경계 판정(옛 `_spans_tables`)을 **양쪽**에 썼다: 금액 캡션과 뒤 캡션이 한 묶음인가(①)와, 그 캡션과 라벨 사이에 다른 표가 있나(②). ② 가 넓으면 자기 외화 캡션 아래의 각주·문장·절 제목·합계 머리칸을 '사이 표' 로 읽어 앞 표의 원화를 빌린다(재현 5,000천USD → 50억원, 검토본 ac56296 은 빈칸) · ① 이 좁으면 앞 표가 `해당사항 없음` 뿐이고 절 제목도 없을 때 묶음을 못 끊어 같은 결과다. 두 판정으로 갈라 ① 은 넓게 · ② 는 좁게(틀릴 때 빈칸 쪽으로) 했다. 새 20건을 더해 131건 — **e9a7fc4 에서 10건 실패**(전부 빌리는 쪽의 오답 재현) · base 에서 96건 실패(실측). 녹화 입력 184개에서 e9a7fc4 → 고친 판 판정 차이 **0**(parse·진단·상세·단위 전부), base → 고친 판 29건 그대로. 연도 꼴 배제의 근거로 녹화 입력의 네 자리 이상 숫자를 쟀다 — 862개 전부 콤마 묶음, 콤마 없는 네 자리 0개(연도 머리행 모양 자체는 실측 사례가 없고, ② 를 좁히는 쪽이 빈칸 쪽이라 뺐다). 뮤테이션 28종(① 갈래 11 · ② 문턱·연도 3 · 자리표시자·항목 번호·연도 정규식 4 · 두 판정의 배선 5 · 행 리더 2 · `_SUBITEM`·`_LIST_MARK` 괄호 3) **전부 잡힘**, 실패한 테스트는 모두 그 판정을 겨냥한 것 · 녹색 백업 + md5 복원 · `-x` 없이.

**2차 독립 리뷰(셀프리뷰 판, 커밋 전) 반영** — 리뷰가 결함 일곱을 찾았다. 캡션 귀속 둘은 base 부터 있던 오답이었다: H1a 좁힌 판정(본문 칸 둘 이상)이 주석형 표(`(단위 : 천USD)` 계약잔액 공시)의 자기 행을 사이 표로 읽어 앞 매출 표의 원화를 빌렸다(2,177천USD → 21.77억원) · H1d 넓힌 판정이 머리행뿐인 국내 표 뒤 `[해외]`·`□ 해외`·`가) 해외` 등 표식과 자기 외화 캡션을 한 묶음으로 봐 그 캡션을 건너뛰었다(6,000천USD → 60억원). 셋은 이번 PR 이 들여온 오답이었고 base 는 맞게 읽었다: M1 e9a7fc4 의 40자 창이 콜론 없는 `단위` 에도 걸려 산문·머리행의 먼 `천원` 을 캡션으로 읽었다(60억원 → 600만원) · M2 영업기밀 갈래가 다른 대상의 각주에 맞아 표를 `명시적미공시` 로 숨겼다 · L1 비고 열 0 이 붙은 행(`1,000 (400) 600 0`)이 더하는 열 음수인 채 잔고 0 으로 맞아 L8 중단이 `잔고0이하` 를 냈다(base 600백만원). 나머지 둘: L3 `합계없음` 판정이 관문 밖 `합계` 를 봤다(base 부터) · L4 봇 순서 회귀가 받을 사람 확인을 재조회 뒤로 옮겨도 통과했다. **가르는 판정을 두 번 만들어 두 번 다 틀린 숫자가 나왔으므로 사이 표를 건너 빌리는 길을 없앴다**(v3) — 같은 묶음만 건너뛰고 묶음 밖 캡션이 있으면 빈칸, 묶음 경계에 잔고 라벨을 더했다. 사이 표를 건너 빌려야 읽히던 입력은 녹화 184개 중 **0개**, 리뷰가 모은 170개 중 리뷰 픽스처 **2개**(`판매경로 (단위 : %)` 사이 표 — 이제 `단위없음` 으로 그 캡션 지목, base·e9a7fc4 의 60억원이 맞았을 수 있는 자리를 빈칸으로 바꾼 것이 이 결정의 비용) · 리뷰의 다른 녹화 138개에서는 e9a7fc4 → 고친 판 차이 0. 새 41건을 더해(사이 표 계약 3건 다시 씀) **172건 — e9a7fc4 에서 47건 · 셀프리뷰 판에서 35건 · base 에서 131건 실패**(실측 — e9a7fc4 의 47건 = 두 라운드가 고친 결함의 재현 44 + 다시 쓴 계약 3). 녹화 입력 184개에서 e9a7fc4 → 고친 판 판정 차이 **0**(parse·진단·상세·단위), ac56296 → 5(`합계없음`), base → 29 그대로. 뮤테이션 38종(잔고 라벨 경계 4 · 묶음 경계 조각 10 · 자리표시자 2 · 아래 항목 2 · 빈칸 반환 2 · 단위 창 3 · 항등식 부호·중단 4 · 영업기밀 조사·창 5 · 관문 4 · 훑는 범위 여유 1 · 봇 순서 1) **전부 잡힘**, 실패한 테스트는 모두 그 판정을 겨냥한 것 · 녹색 기준선 + md5 복원 · `-x` 없이. **배포 직전 셀프리뷰**가 하나를 더 찾았다 — 잔고 라벨 경계가 같은 표의 수량 열 `수주잔량(단위 : 톤)` 소캡션에도 걸려 base 가 60억원으로 읽던 표를 빈칸·`합계없음` 으로 만들었다 → `잔량` 을 경계에서 뺐다(첫 픽스처엔 띄어 쓴 `수주잔 량` 이 없어 공백 허용을 지우는 뮤테이션 J4 가 살아남았고, 그 꼴을 더해 잡음). **최종 178건 — e9a7fc4 47 · 셀프리뷰 판 35 · base 131 실패**(새 6건은 셋 다 통과) · 녹화 입력 184개 e9a7fc4 차이 0 · 뮤테이션 **43종 전부 잡힘**(앞 38종 최종 판 재실행 + `잔량` 예외 4 + 예외를 잔고·잔액까지 넓히는 변형 1).

**이 검사가 못 보는 축**(#274):
- (a) 000670 의 4건이 **전부** 음수 잔고인지는 재지 않았다 — 09-18 실측 수치(245,858 − 264,255 = −18,396)가 합계행인지 품목
  행인지도 기록이 말하지 않는다. 판정을 진단에 심어 다음 관측이 줄마다 스스로 말하게 했다(`잔고0이하` 이면 원장에서 빠지고, 여전히
  `형식미지원` 이면 합계행 발췌 `exs` 가 같이 실린다).
- (b) 091340 의 실제 꼬리는 보고서 발췌(`… - - 5. 위험` 에서 끝남) 밖이라 재지 않았다 — 덧붙인 번호 항목으로만 관측된 갈래가
  재현된다. 078340 도 발췌 뒤를 정기보고서 표준 절 제목으로 이었다(측정이 아니라 표준).
- (c) 표본 밖 20건(391710 갈래의 8건 · 078340 갈래의 6건 등)은 표본이 1건씩이라 같은 원인인지 모른다 — 발송 전 재조회가 지금
  파서로 다시 본 뒤의 다음 보고서가 말한다.
- (d) 콜론 없는 비금액 캡션(`(단위 천USD)`)은 표 자기 캡션으로 안 잡혀 앞 표 캡션을 여전히 빌린다(실측: 1,000,000). 산문의
  `단위…원`(예: `단위당 원가는 1,000원`)이 금액 캡션 `원` 으로 잡히는 것도 그대로다(선재 — 정규식으로 재현만 했고 실물 사례는
  재지 않았다).
- (e) 원장 쓰기는 **프로세스 안**에서만 직렬화된다 — 대시보드와 봇이 같은 순간에 쓰면 한쪽 갱신이 유실될 수 있다(임시 파일은
  프로세스별이라 섞인 파일은 안 생긴다).
- (f) `drop_fixable` 의 '종목이 원장에 없으면 바로 돌아간다' 는 비용 최적화라 동작 테스트가 재지 않는다(M35 — 지워도 결과가 같다).
- (g) 재조회는 캐시를 우회해 원문을 다시 받는다 — 격주 1회 최대 40건(정기보고서 1건씩, 최대 40MB). 상한 밖은 다음 회차다. 그리고
  파서 지문은 `bot/dart_backlog.py` **파일 전체**의 해시라 주석만 바꿔도 모든 줄이 '옛 파서' 가 되고 그 회차의 재조회가 상한까지
  돈다 — 파싱 캐시(`_bl_key`)와 같은 지문이라 둘이 함께 무효가 되는 것은 의도된 결합이다.
- (h) 같은 모양의 죽은 키 검사(`dart = get_dart()` 뒤 같은 함수의 `if not dart`)는 **AST 로 세어** base 에 19곳이었고
  이번에 `backlog_misses` 6곳만 고쳤다(발송 전 재조회는 처음부터 `dart_ready` 로 썼다). 나머지 13곳(대시보드 2 ·
  `stock_snapshot` · 형제 프로브 10)은 범위 밖이다. `dart=None` 을 **인자로** 받는 `if not dart`(`quarterly_infographic` ·
  `dart_production`, 비-KR 경로)는 도달 가능한 별개의 검사다(첫 판 문서는 이 둘을 'grep 19곳' 으로 섞었다) — 특히
  `bot/stock_snapshot.py` 는 #198 소스 지문이 걸려 있어 고치면 KR 재무 아카이브가 다음 조회에 재수집된다(별도 과제).
- (i) 캡션 귀속은 **같은 묶음만 건너뛰고 묶음 밖이면 빈칸**이다(v3, 2차 리뷰 이후). 남은 사각: 머리행뿐인 앞 표의 머리행에 잔고 라벨이 없으면(`구분 매출액` 뒤 `[해외] (단위 : 천USD)`) 묶음이 안 끊겨 자기 외화 캡션을 건너뛰고 빌린다(재현 60억원, 실측 사례는 없다) · 빈칸 쪽 오류(e9a7fc4 부터, base 는 60억원): 머리행에 연도(`구분 2026 2025`)·기수(`제 56 기`)·띄어 쓴 항목 표식(`(1)`·`1)`)·`국내 해외 합계` 열 묶음이 소캡션 앞에 오면 빈칸 · 앞 표의 원화 캡션밖에 없는 표가 머리행 소캡션(`수량(단위 : 대)`)만 가져도 빈칸(실측 사례는 없다) · `가)`·`①` 꼴 항목 머리는 아래 항목으로 못 본다(잔고 라벨·본문 칸이 있을 때만 끊긴다 — 둘 다 없으면 위 첫 사각) · 사이 표를 건너 빌리던 입력은 이제 `단위없음` 이다(위 비용).
- (j) 영업기밀 갈래는 `수주잔고(에 대한|의)? 공개·공시·기재` + 조사(는·가·를)로 묶었다 — "수주잔고는 영업비밀이므로 공개하지 않습니다" 처럼
  공개 어구가 바로 뒤에 안 오거나 조사가 없는 선언은 **개선 여지로 남는다**(숨기는 쪽보다 안전한 방향, #385). 조사 뒤 절에서 대상이
  바뀌는 문장(`수주잔고 공개는 계약금액 기준이며 발주처명은 영업비밀에 해당하여 생략`)은 여전히 맞고, base 부터 있던 각주 오탐 둘(옛 미공시
  어구 — `수주잔고 기재 시 개별 고객사명은 영업비밀에 해당하여 기재를 생략` 등)도 그대로다. 창 상한은 앞쪽(공개→영업기밀)과 뒤쪽(영업기밀→동사)
  둘 다 잰다.
- (k) `_unit_mult` 의 훑는 범위는 창(4,000자) + 여유 200자다 — 매치 길이가 수십 자라는 전제는 `_fetch_doc_text` 가 공백을
  접는다는 사실에 기댄다. 여유는 창 가장자리에 걸친 캡션 픽스처가 잰다(2차 리뷰 반영분 — 그전엔 무가드였다).
- (l) 형제 모듈의 파싱 캐시 지문(`dart_production` 은 처음 부를 때 · `edgar_eps`·`edinet_xbrl` 은 부를 때마다 디스크에서)은
  이번에 안 고쳤다 — 재시작에 실패한 프로세스가 새 지문 키에 옛 결과를 굽는 경로가 그 모듈들에 남아 있다(범위 밖).

## #427 — `get_dart()` 뒤의 `if not dart` 는 키 부재를 못 잡는다: 남은 13곳 (`tests/test_dart_ready_20261002.py` 36건 · `tests/test_regression.py` 스텁 7개에 `api_key` · 2026-10-02 · 배포 전 독립 리뷰 반영)

`get_dart()` 는 키가 없어도 `DartClient` 를 돌려주고 그 클래스엔 `__bool__` 이 없다 — 그 뒤 같은 함수의 `if not dart`·`dart is None` 은
늘 거짓이었다. #426 이 술어 `dart_ready` 를 만들어 6곳을 고쳤고, 남은 13곳(대시보드 진단 1 · `collect_kr_financials` 1 · 형제 프로브 11)을
같은 술어로 옮겼다. 술어는 `bot/dart_client.py` 한 곳이고 `dart_backlog.dart_ready` 는 위임이다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 술어는 키로 판정한다(`None`·키 없는 실물 → 거짓 · 키 있으면 참) · 실물 클래스는 키가 없어도 참이다(이 회귀의 전제) · 옛 이름은 위임한다 | ✅ 자동 | `TestDartReadyPredicate` |
| 키 없는 **실물** 클라이언트를 넣으면 진입점마다 키 부재를 말하고 공개 메서드를 하나도 안 부른다 — `backlog_format_probe` 1~4 · `detail_gaps_probe` 2곳 · `kr_metrics_probe._dart_raw` · `kr_revenue_probe` · `production_format_probe` · `fcf_probe`(KR) · `collect_kr_financials` | ✅ 자동 | `TestKeylessEntryPoints` |
| `fcf_probe` 는 키가 없어도 통째로 멈추지 않는다 — 섞인 목록의 모든 종목이 yfinance 경로를 타고(KR 포함), KR 의 DART 경로만 '판정 불가', rc=2 | ✅ 자동 | `test_fcf_probe_kr_needs_key` |
| 인자로 받는 자리도 호출부가 `get_dart()` 를 넘기면 같은 병이다 — `backlog_probe` 는 키 없으면 `(None, 'DART없음')` 이고 원장에 `원문미제공` 을 안 남긴다 · `fcf_audit.audit_one` 은 `③payload` 가 아니라 `DART경로(키 없음)` 축으로 센다 | ✅ 자동 | `TestKeylessParameterGuards` |
| 반대 증거 — 비-KR 만이면 `fcf_probe` 는 DART 를 만들지도 묻지도 않는다 | ✅ 자동 | `test_fcf_probe_non_kr_runs_without_dart` |
| 대시보드 진단 `dart_name` 칸은 키가 없어도 멈추지 않고(캐시 조회 결과 키가 그 칸에 실린다) 키 부재를 같은 칸에 적는다 — 같은 응답의 env 칸이 키 있음이면 '미설정' 이 아니라 '재시작 필요' 다(클라이언트는 프로세스당 하나) | ✅ 자동 | `TestDetailDiagnoseDartName` · `TestDiagnoseRestartHint` |
| `bot/`·`trade/` 커밋될 파일 전수(테스트 트리 제외)에서 `get_dart()`/`DartClient()` 로 받은 이름을 부정 판정하지 않는다 — 훑은 파일 > 300 · 스캐너가 **실제로 받은** 자리 ≥ 20(문자열 계수는 주석이 대신 채운다 — 대조 0건은 실패) | ✅ 자동 | `test_repo_has_no_negative_guard_on_get_dart` |
| 그 스캐너가 실제로 문다(`not X` · `X is None` · `None is X` · `X == None` · `IfExp` 안의 받기 · 속성 호출 · `as` 별칭 · `BoolOp` 안 · 주석 달린 대입 · `:=`) — 그리고 허용한다(`dart_ready` · 긍정 분기 · 인자로 받은 이름 · 받기 **전** 판정 · 중첩 함수의 같은 이름) | ✅ 자동 | `test_scanner_fires` · `test_scanner_spares` — 본 테스트와 같은 함수(#286) |

뮤테이션 32종(술어를 객체 유무로 · 위임 대신 복제 · 진단 칸 키 부재 문구 끔 · 진단 칸 조기 반환 · 13곳 각각 옛 검사로 · `fcf_probe` 의
옛 조건·비-KR 에도 생성·통째로 멈춤·KR DART 경로 계속·rc 0 · `fcf_audit`·`backlog_probe` 의 옛 `not dart` · 재시작 안내 갈래 고정 둘 ·
스캐너의 별칭/`is None`/`None is`/줄 순서/중첩/`IfExp`/주석 대입/`:=`/받은 자리 계수 규칙 각각 끔)이 전부 잡혔다(녹색 백업 + md5 복원).
진단 칸 조기 반환 변형은 처음엔 살아남았다 — 옆 `_naver` 프로브가 같은 `stock_code_to_name` 을 불러 기록 단언을 대신 만족시켰다(#75).
그 칸의 결과로 다시 썼다.

배포 전 독립 리뷰(읽기 전용): Blocking·High 없음 · Medium 3 · Low 3 — 전부 반영. M1 첫 판의 `fcf_probe` 는 KR 한 종목에 키가 없으면
섞인 목록을 **통째로** 멈췄다(바로 위 주석이 금지한 바로 그것) · M2 인자로 받는 `backlog_probe`·`fcf_audit` 도 호출부가 늘
`get_dart()` 를 넘겨 같은 병이었다(`원문미제공` 원장 오기 · `③payload` 오보) · M3 키를 시작 뒤 `.env` 에 넣으면 '미설정' 이 거짓이다 ·
L4 대시보드 최대주주 블록의 `else` 로그가 도달 불가 · L5 스캐너 사각(주석 대입·`:=`·`None is`) · L6 하한이 문자열을 셌다.
→ #428 독립 리뷰가 M2 의 운영 서술을 반증했다 — 키가 없으면 `get_normalized_financials` 가 디스크 캐시보다 먼저 키를 봐 분기
시계열이 비고, 인포그래픽은 `backlog_probe` 에 닿지 않는다. `원문미제공` 원장 오기는 함수 계약의 결함이었다(실측된 운영 증상 아님).

**이 검사가 못 보는 축**(#274):
- (a) 클라이언트를 **인자로 받는** 함수의 판정 — 스캐너 밖이다. `backlog_probe`·`fcf_audit` 은 손으로 `dart_ready` 로 옮겼고 동작
  테스트가 있지만, `quarterly_infographic` 의 둘(`_dart_name`·수주잔고 조회)은 긍정 쪽이라 그대로 두었다(뒤의 `backlog_probe` 가 키를 본다).
  → **#428 이 덮었다.** 그리고 이 줄은 틀렸었다 — 그 둘은 긍정 쪽이 아니라 `if not dart` 였고, `dart_production` 의 둘은 아예 안 셌다.
- (b) 긍정 분기(`if dart:` 뒤 메서드, 11곳) — 허용한다. 메서드가 키를 스스로 보고, 캐시로 답하는 것이 있다. 대시보드 최대주주 블록은
  `else` 로그를 살리려고 `dart_ready` 로 바꿨다 — 렌더 테스트(`TestHoldersTab20260818`)는 키 있는 갈래만 타고, 키 없는 `else` 로그는 안 탄다.
  → #428 `TestMajorShareholdersKeyless` 가 그 `else` 갈래를 탄다.
- (c) 함수 **밖**(모듈 수준)에서 받은 이름 · 속성 대상(`self.dart = get_dart()`) · 다른 함수로 넘긴 뒤의 판정 · `getattr(mod, "get_dart")()`
  처럼 이름이 안 보이는 호출 · 다시 묶은 이름(`d = get_dart(); d = None; if d is None`)은 오탐이다(첫 묶음을 기억한다).
  → 모듈 수준·속성·다른 함수로 넘긴 뒤는 #428 이 덮었다(남은 축은 #428 절).
- (d) `fin_freshness_probe.probe` 는 스냅샷 수집(네트워크)을 먼저 해서 동작 테스트가 없다 — 그 자리는 전수 AST 만 지킨다.

## #428 — 인자·속성·전역으로 흘러간 클라이언트의 부정 판정 · 키 검사는 캐시 뒤 · 키 없을 때 화면이 사유를 말한다 (`tests/test_dart_ready_20261002.py` 145건(+109) · 2026-10-02 · 배포 전 독립 리뷰 2회 반영)

#427 의 스캐너는 `get_dart()` 를 받은 **같은 함수** 안만 봤다. 사각 셋(속성 · 모듈 수준 · 다른 함수로 넘긴 뒤)을 스크래치 스캐너로 먼저
쟀더니 속성·모듈 수준은 0건, 인자로 넘긴 뒤의 부정 판정은 4곳(`dart_production.prefetch_tables`·`tables_rolling` ·
`quarterly_infographic._fill_backlog`·`_dart_name`)이었다. 앞의 셋엔 `None` 이 한 번도 안 왔다(호출 그래프 실측). 재현 테스트가 고치기
전에 넷 실패했다 — 키 없는 실물을 **직접 넘기면** `tables_rolling` 은 `{}` 를 24시간 캐시에 구웠고, `backlog_probe`(#427 이 키 검사를
캐시 앞에 둠)와 `_fill_backlog` 는 받아 둔 수주잔고를 돌려주지 못했고, `prefetch_tables` 는 헛스레드를 띄웠다.

⚠️ **이 넷은 함수 계약의 결함이다 — 운영 증상이 아니었다**(독립 리뷰 H1). 첫 판의 이 절은 '키를 넣고 재시작해도 하루 동안 표 없음' 이라
적었는데, 진입점까지 따라가면 `get_normalized_financials` 가 디스크 캐시보다 먼저 키를 봐 키가 없으면 분기 시계열이 비고, `build_payload`
가 그 함수들에 닿기 전에 `None` 을 낸다. 키가 없을 때 화면이 실제로 내는 것은 분기실적 탭의 '분기 재무 데이터 없음(소스 미제공 또는 미지원
시장)' 이었다(재현 테스트가 옛 판에서 그 문구를 받았다) — 키 부재가 원천 부재로 읽혔다(#82). 그 문구와, 같은 모양이던 대시보드 계열회사 블록을 고쳤다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 인자로 받는 함수 — 키 없는 **실물**이 넘어오면 받아 둔 캐시는 낸다(`backlog_probe` · `_fill_backlog` · `tables_rolling`) · 키 없이 걸은 빈손을 캐시에 굽지 않고 로그를 남긴다(`tables_rolling`) · 데울 게 없으면 스레드를 안 띄운다(`prefetch_tables`) | ✅ 자동 | `TestKeylessCallees` — 재현 먼저(고치기 전 4건 실패) |
| 키가 있어도 문서를 한 건도 못 읽었으면(목록 조회 일시 실패 → 접수번호 0건 · 원문 실패) `tables_rolling` 은 빈손을 **30분만** 믿게 굽고 '읽은 문서 0건' 을 로그에 적는다 — 그 안에서는 핸들러도 미리받기(`prefetch_tables`)도 다시 걷지 않고, 지나면 다시 걷는다(24시간 구우면 일시 실패가 하루를 비우고, 아예 안 구우면 0건이 영구인 회사 — 12월 결산이 아닌 제출창 — 가 탭마다 목록을 16회 다시 걸었다, 델타 리뷰 M1) · 반대 증거: 한 건이라도 **읽었으면** 표가 없어도 24시간 굽는다(마지막 문서만 보고 판정하면 30분마다 같은 원문을 다시 훑는다) | ✅ 자동 | `test_tables_rolling_keyed_but_read_nothing_bakes_short`(재현 먼저 — 고치기 전 '짧은 기록 안인데 목록을 다시 걸었다') · `test_tables_rolling_unreadable_document_bakes_short` · `test_tables_rolling_any_read_document_bakes_long` · `test_tables_rolling_read_document_without_table_is_cached` |
| 반대 증거 — `_dart_name` 은 `dart_ready` 로 막지 않는다(키 없이 디스크 캐시로 이름을 답한다) · 비-KR 은 `None` 을 받고, 그건 정상 경로라 실패 로그를 안 남긴다 | ✅ 자동 | `test_dart_name_keyless_still_reads_cache` · `test_dart_name_none_is_a_normal_path_not_a_failure` |
| 분기실적 탭이 비었을 때 — 국내 종목 + 키 없음이면 'DART_API_KEY 없음' 을 말한다 · 반대 증거: 키가 있는데 비었으면 종전 문구 · 비-KR(US·JP·HK·TW·CN_A 다섯 시장)은 DART 를 묻지도 않는다 | ✅ 자동 | `TestQuarterlyEmptyReason` — 재현 먼저 · 모듈 전역 렌더 계측은 테스트마다 새것(첫 `make test` 에서 AAPL 항목이 새어 `test_quarterly_stages_are_measured` 를 깼다) |
| 대시보드 최대주주·계열회사 블록 — 키가 없으면 메서드를 부르지 않고 사유를 로그에 적는다(두 메서드 다 키 검사가 디스크 캐시 **앞**이라 키 없이 답할 게 없다 — 긍정 분기를 허용하는 근거가 메서드마다 서는지 볼 것) · 반대 증거: 키가 있으면 계열회사 표를 그린다(운영 VM 이 타는 유일한 갈래 — 델타 리뷰 L2) | ✅ 자동 | `TestMajorShareholdersKeyless` 3건 — 계열회사는 재현 먼저 |
| 전수 회귀가 **흘러간 자리**까지 본다 — 속성(같은 메서드 줄 순서 · 클래스 전체 · 클래스 본문 대입 · 생성자 주입 · lambda 안) · 모듈 전역(모듈 본문 · `global` 만으로 채운 전역 · `if __name__`) · 클로저·lambda(두 겹 안쪽 · 클래스 본문이 읽는 바깥 이름 · 키워드 전용 인자) · 인자(호출 그래프 고정점: 같은 모듈 · import · 함수 안 import · 모듈 별칭 · `self.메서드`(정적 메서드는 첫 인자를 안 건너뛴다) · 메서드 안의 맨 이름 호출은 모듈 함수 · 생성자 · `submit`(키워드 포함) · `Thread(target=…, args=튜플/리스트)` · 키워드 · 키워드 전용 · 중계 함수) · 클라이언트를 돌려주는 함수의 반환값(세 모듈에 걸친 두 겹 포함) · 다른 모듈이 import 해 간 함수·전역(점이 둘인 경로 `pkg.h.D` 포함) · 이름을 옮겨 담기(일곱 이름 사슬 — 깊이 상한 6 에 정확히 닿는다) · `or` 로 받기 · 받지 않고 바로 부정(`not get_dart()` · `get_dart() is None` · `mk() is None`) · 판정 뒤 **다른 이름**을 채우는 것은 기본값 채우기가 아니다 | ✅ 자동 | `test_scanner_fires` · `test_scanner_fires_across_scopes` · `test_scanner_fires_across_modules` |
| 허용 — 지연 초기화 보관소(`None` 바인딩이 섞인 모듈 전역·클래스 본문·`self.속성`·클로저 · `nonlocal` 로 `None` 을 넣는 쪽) · 남의 함수의 `nonlocal` 은 이 보관소가 아니다 · 기본값 채우기(`if not d: d = get_dart()` — 넘겨받아도, 주석 달린 대입도, 채우는 값이 클라이언트일 때만) · 받기 **전** 판정 · 아무도 클라이언트를 안 넘기는 인자 · 다른 위치 인자(정적 메서드 포함) · 가려진 이름(인자 · 안쪽 import · 같은 이름 def) · `global` 선언한 안쪽은 바깥 함수 이름을 안 본다 · 별표 뒤 위치 · 다른 객체의 같은 속성 · 메서드가 아닌 함수·정적 메서드의 첫 인자 속성 · 클래스 본문 이름(메서드에선 안 보인다) · 인자를 그대로 돌려주는 함수(키워드 전용 포함) · 다른 모듈의 같은 이름 · 무엇이 담겼는지 모르는 바인딩(for·튜플 풀기) · `dart_ready(get_dart())` · 클라이언트 속성의 속성 | ✅ 자동 | `test_scanner_spares` · `test_scanner_spares_across_modules` |
| 레포 하한 — 훑은 파일 > 300 · 받는 자리 ≥ 20 · 인자로 실려 간 자리 ≥ 15 · 클로저·전역으로 읽는 자리 ≥ 3(실측 45·21·7) · `trade/` 모듈을 실제로 읽었다 · 읽은 모듈 ≤ 전체의 1/5(실측 32/673 — 전수를 다 읽으면 결과는 같고 3배 느리다) | ✅ 자동 | `test_repo_has_no_negative_guard_on_get_dart` |
| 판정이 줄 수에 비례한다 — 같은 이름을 30번 다시 묶는 함수에서 판정 ≤ 1,000회(메모 · 실측 241) · 판정 상한(`_EVAL_BUDGET` 200,000 · 레포 실측 26,839)을 넘으면 계속 도는 대신 멈추고 실패한다(메모 없던 옛 판 실측: 16줄 1.6초 · 30줄은 30초 안에 안 끝났다) | ✅ 자동 | `test_scanner_rebinding_stays_linear` · `test_scanner_budget_stops_instead_of_spinning` |

뮤테이션(녹색 백업 + md5 복원). 1차 53종 중 52종이 잡혔다. 배포 전 독립 리뷰가 자기 변형을 돌려 **31종의 생존**을 찾았다(결과가 남은 84종 중 · 스캐너
27 · 제품 4) — 키워드 전용 인자 · `nonlocal` · `global` 선언 · 클래스 본문 · 메서드 안의 맨 이름 호출 · 메서드가 아닌 함수의 첫 인자 · 깊이 상한 ·
`Thread` 의 리스트 `args` · `global` 로만 채운 전역 · 두 겹 공장 · 다른 이름 채우기 · 주석 대입 채우기 · import·def 가림 · 두 겹 클로저 ·
`submit` 키워드 · `trade/` 범위 · 필요한 모듈만 읽기 · 키 없음 로그 · `_dart_name(None)` 이 정상 경로라는 것 — 갈래마다 픽스처를 더했다
(#91·#291). 다시 돌린 결과: 리뷰 스캐너 변형 73종 중 72종이 잡혔다(5종은 코드 모양이 바뀌어 다시 썼고, 1종(`self.a.b` 사슬 금지)은 그
코드가 마지막 점에서 가르기로 바뀌어 사라졌다 — 그 자리의 변형(첫 점에서 가르기)은 잡힌다). 이번에 넣은 축의 새 변형 17종 중 15종이
잡혔다 — 메모 무효화 셋(운반 인자 · 공장 함수 · 새 모듈)과 메모 열쇠의 깊이는 처음엔 살아남아, 정의 순서·첫 모듈 집합으로 낡은 메모가
실제로 문제가 되는 픽스처를 만들어 잡았다. 남은 둘은 동치다 — 점이 든 base 를 메서드 판정에서 빼는 가드(인자 이름엔 점이 없어
`method_of` 가 이미 None — 가드를 지웠다) · 판정 상한 상수(메모가 깨졌을 때만 의미가 있고, 상한이 실제로 멈추는지는 상한을 3으로 낮춰
잰다). 제품 변형 11종(빈손 굽기 게이트·`read_any`·로그 · 계열회사 옛 `if dart2:`·사유 로그 · 분기실적 문구 넷 · 키 없음 로그 ·
`_dart_name` 의 `if True`)은 전부 잡혔다. 리뷰의 제품 생존 둘(`prefetch_tables` 두 조기 반환의 순서 · 키 없는 갈래의 `return {}` 와
`return out`)은 관측할 수 있는 차이가 없는 동치다. 위 '제품 변형 11종 전부' 는 그 11종에 한해 참이었다 — 배포 신호 뒤 델타 독립
리뷰(4c37dd7..6a8d332)가 제품 22종 · 스캐너 23종을 돌려 9종의 생존을 찾았고, 그중 넷이 실제 공백이었다(`read_any = True` ·
`read_any = bool(markup)` · 키 있는 계열회사 표를 끄는 `and False` · 비-KR 판정을 `== "US"` 로 좁히기). 넷 다 테스트를 더해 잡았고,
나머지 다섯은 동치다(`except` 좁히기 · 중복 `.upper()` · 판정 상한 상수 · 경계값 `>`/`>=` · 깊이 상한을 늘리는 쪽). 같은 리뷰가 찾은
30분 빈손 기록(M1)의 새 변형 8종(기록 안 함 · 24시간으로 기록 · 나이 검사 제거 · 부호 뒤집기 · 표식 누락 · 상한 24시간/1분 ·
미리받기의 `is not None` → 참거짓)도 전부 잡혔다.

**이 검사가 못 보는 축**(#274):
- 함수 경계를 넘는 보관소에 클라이언트가 아닌 바인딩이 **하나라도** 있으면(`_D = None` 지연 초기화) 그 판정은 살아 있는 검사로 보고
  넘긴다 — `get_dart` 자신이 그 모양이라 잡으면 제품 코드부터 오탐이다.
- → **#429 가 덮었다**(남은 축은 #429 절). 클래스 밖에서 쓰는 `obj.속성` · 상속 · `Cls.method(...)` 처럼 클래스로 부르는 메서드 · `getattr`·dict·리스트에 담은 클라이언트 ·
  `*args`·`**kwargs` 로 넘기기 · `functools.partial`·콜백 등록(실행기 `submit`·`Thread(target=…)` 만 따라간다) · `self.메서드` 가 아닌
  객체 메서드 호출.
- → **#429 가 덮었다.** 다른 철자(`not (d and x)` · `bool(d) is False`) · 긍정 판정의 `else` 갈래 · 반복문에서 받기 전 줄의 판정(두 번째 바퀴엔 받은 뒤다 — #429 실측: 첫 바퀴는 받기 전 값을 보므로 살아 있는 판정이고, 앞선 클라이언트가 있으면 줄 순서 규칙이 이미 잡는다).
- 오탐 쪽: 같은 스코프에서 다시 묶은 이름(`d = get_dart(); d = None; if d is None`)은 첫 묶음을 기억해 잡는다(줄 순서만 보고 덮어쓴 것은
  안 본다 — 실측으로 잡힌다).
- → **#429 가 덮었다**(순환 감지 — 깊이 상한이 없다). 깊이 상한 6 — 이름을 일곱 번 이상 옮겨 담은 사슬 · 일곱 모듈 이상 거쳐 import 한 전역은 놓친다(실측: 여섯까지 잡는다).
- → **#429 가 덮었다.** 부분 굽기(이 PR 전부터의 동작) — 빈손 판정은 '한 건도 못 읽었나' 만 보므로, 최신 분기의 목록 조회만 일시 실패하고 옛 분기 문서가
  읽히면 옛 보고서의 표가 **최신 분기 키**로 24시간 구워진다(`basis_label` 이 어느 보고서의 표인지는 적는다 — 델타 리뷰 L4).
- → **#429 가 덮었다.** 키 없을 때 화면이 **빈칸의 사유**를 말하는지는 분기실적 탭 한 곳만 잰다 — 다른 DART 화면은 #43 축(이번 범위 밖).

## #429 — #428 이 남긴 '못 보는 축' 셋: 부분 캐시 · 키 없을 때 빈칸 사유 · 스캐너 사각 (`tests/test_dart_blindspots_20261004.py` 104건 · `tests/test_dart_ready_20261002.py` 363건(+218) · `trade/tests/test_company_report.py` +5 · 2026-10-04 · 배포 전 독립 리뷰 F1~F8 · 델타 리뷰 M1·L1~L4·생존 변형 6 반영)

#428 절의 '이 검사가 못 보는 축' 중 셋을 순서대로 고쳤다(사용자 2026-10-04 "3개 모두 순서대로 고쳐주고").

### ① 부분 캐시 — 못 물어본 곳이 있으면 짧게만 굽는다

| 계약 | 강제 | 테스트 |
|---|---|---|
| `find_periodic_reports` 는 목록의 답을 **못 들었으면** 그 사실을 값과 같은 응답에 싣는다(`PeriodicReports.failed` — 구간 조회 예외 · 013 이 아닌 status · 후행 정정 조회의 실패·이상 status). 013(조회된 데이터 없음)은 원천의 답이라 실패가 아니다 · 답한 목록엔 사유가 없다 · `list_failure` 는 제 타입만 읽는다(가짜 대역은 None) | ✅ 자동 | `TestPeriodicReportsFailure` 10건 |
| 표 롤링 — 어느 분기라도 목록을 못 물어봤거나 원문을 일시적으로 못 받았으면(원천이 '파일 없음' 013·014 라 답한 것은 세지 않는다) 결과를 `PROVISIONAL_TTL_SEC`(30분)만 믿는다(`short="partial"`) · 깨끗하게 걸었으면 24시간 · 로그가 못 물어본 곳을 이름으로 댄다 | ✅ 자동 | `TestTablesRollingPartial` 9건(재현 먼저 — 고치기 전 '목록 실패 뒤 24시간 기록') |
| 화면 — 채택된 표보다 **앞서** 못 물어본 곳만 그 표를 의심케 한다(`stale_note` · 표가 정해진 뒤의 미스는 말하지 않는다) · 더 새 분기면 '26.2Q 보고서를', 같은 분기 다른 접수본이면 '26.2Q의 다른 접수본(정정 등)을' · 라벨 없는 미스는 '일부 보고서' · '최신이 아닐 수 있다' 까지만(#165) | ✅ 자동 | `TestStaleNote` 6건 · `test_screen_says_which_report_was_not_fetched` · `test_same_quarter_correction_is_named_as_such` |
| 수주잔고(`backlog_probe`)도 같다 — 앞 후보 원문 일시 실패 · 목록 실패면 읽은 답도 짧게 굽는다 · 원천의 '파일 없음' 은 답이다 · 30분 상수는 `dart_client.PROVISIONAL_TTL_SEC` 하나(#38) | ✅ 자동 | `TestBacklogProvisional` 5건 |
| 원천의 답(013·014)은 **다른 프로세스에서도** 답이다(리뷰 F4 — 옛 판은 그 답을 들은 프로세스 메모리에만 있어, 배포 재시작 뒤엔 쿨다운에 걸린 014 접수본이 '못 받음' 으로 세어져 멀쩡한 표에 경고와 짧은 기록이 붙었다) — 쿨다운 기록에 코드를 싣고(`[만료, 파서 지문, 코드]`) `no_document_code` 가 메모리 → 살아 있는 디스크 기록 순으로 읽는다(이 프로세스가 방금 들은 답이 먼저 — 델타 리뷰 생존 변형) · 만료·파서 지문이 다른 기록은 세지 않는다 · 표 롤링·수주잔고 둘 다 · 피드 보강도 그 답을 쿨다운과 함께 쓴다(들은 013 은 013 · 2시간 — 014 로 덮지 않는다) | ✅ 자동 | `TestNoDocAcrossProcesses` 8건 |
| 형제 진단(`backlog_misses` · `production_format_probe`)도 목록 실패를 '원문 없음' 과 가른다(리뷰 F6) — 못 들음 ❓ · 원천이 없다고 답함 ❌ · 후보 표시 '원천 미제공(014)'/'못 받음' · 스윕 사유 `목록조회실패:…` · 원천의 답 없이 실패한 원문도 '원문미제공' 이 아니라 '원문못받음'(분기별 요약 · 스윕 · `--explain` — 한 후보만 답이 없어도 · 델타 리뷰 L2 · 옛 판은 후보 줄 '못 받음' 두 줄 아래 요약이 '원문미제공') · 목록 일부를 못 받아도 읽은 원문이 있으면 그 원문의 판정 · 부분 목록 경고 · 프로브는 옛 분기 원문을 읽었으면 '못받음' 이 아니다 | ✅ 자동 | `TestSiblingDiagnosticsReadListFailure` 9건 |

### ② 키 없을 때 화면이 빈칸의 사유를 말한다

| 계약 | 강제 | 테스트 |
|---|---|---|
| 문구 — `dart_client.keyless_reason(what, at_collection=…)` 가 만들고 분기실적 탭의 글자도 같다. ⚠️ **단일 출처 여부 자체는 못 잰다** — 같은 리터럴을 인라인해도 출력이 같다(리뷰 K23 동치 · 옛 표는 '단일 출처 ✅' 라 적었다) | ✅ 자동(글자만) | `test_wording_is_one_source` · `test_quarterly_tab_uses_the_same_source` |
| 스냅샷 수집 — DART 작업(법인 정보 · 임원 지분 · 공시)과 재무 수집기는 **빈손 + 키 없음** 일 때만 **그 칸의** 기록 `kr.dart_keyless_<company·insiders·disclosures·financials>` 를 적는다(키 없이 캐시로 답한 것 · 키가 있는데 빈손은 적지 않는다) · 작업마다 배선 · 기록은 평평한 키다 — 수집 결과가 `setdefault`·`update` 로 합쳐져 중첩 dict 면 칸이 사라진다 · 값은 '수집 당시'(collection) / '지금'(now — 이 렌더가 세우고 스냅샷엔 저장하지 않는다 · 그 본문을 굽는 시세 캐시는 아래 행) · 한 칸의 기록이 다른 칸을 탓하지 않는다(리뷰 F7 — 옛 판은 스냅샷 전체에 하나라, 키 없는 프로세스가 키 있게 수집된 스냅샷을 그리면 재무가 원래 없는 회사의 K-IFRS 칸까지 '수집 당시 키 없음' 이 됐다) · 키 있는 렌더가 그 칸을 다시 물으면 지운다 | ✅ 자동 | `test_note_marks_only_an_empty_keyless_answer` · `test_each_dart_task_records_keyless`(3) · `test_snapshot_collection_records_keyless` · `test_keyed_collection_records_nothing` · `test_financials_collector_records_keyless` · `TestKeylessScope` 5건 |
| 렌더 — **빈 칸에만** 사유(DART 법인 칸 · K-IFRS 재무 요약 · 공시 탭 · 주주 탭은 한 줄로, #395) · 값이 있는 칸은 조용하다 · 스냅샷 기록만이면 '수집 당시', 이 렌더가 지금 키 없이 물었으면(라이브 최대주주·계열회사) '지금' — 둘 중 **한쪽만** 키 없이 물어도 '지금' · 배치 렌더는 라이브 표를 안 묻는다 · 기록 없으면 키 탓을 지어내지 않는다 | ✅ 자동 | `test_live_keyless_page_says_why_in_every_empty_dart_section` · `test_one_live_table_alone_still_says_now`(2) · `test_batch_page_says_at_collection_only` · `test_no_record_no_reason` · `test_present_data_keeps_its_section_quiet` · `test_present_financials_keep_the_kifrs_slot_quiet` |
| 보강 — 키 없이 빈 공시는 기록 · 키 있는데 빈손은 기록 안 함 · 기록된 빈 재무는 키가 생기면 다시 받고 아직 없으면 기다린다 · 기록 없는 빈칸은 받으러 가지 않는다 · 키 있게 다시 받았는데 빈손이면 프로세스 메모(`_KR_FIN_KEYED_EMPTY`, 티커별 6시간)에 남겨 렌더마다 다시 받지 않는다(리뷰 F3 실측: 옛 판 세 번 렌더에 재무 조회 13·26·39회 → 13회 고정 — 저장된 스냅샷은 렌더마다 디스크에서 새 사본으로 읽혀 dict 안 표시로는 못 막았다) · 찾은 재무·예외는 기억하지 않는다 · 키 있는 빈손 화면은 키를 탓하지 않는다 · 재무가 **있는데** 스키마만 낡아 다시 받은 빈손은 기억하지 않고 아래 보강도 받는다(델타 리뷰 생존 변형) | ✅ 자동 | `test_enrichment_records_keyless_disclosures` · `test_enrichment_keyed_empty_records_nothing` · `test_keyless_snapshot_financials_are_fetched_once_key_returns` · `test_keyless_snapshot_financials_wait_while_still_keyless` · `TestKeylessRecollectMemo` 7건 |
| 무거운 시세 본문 캐시(`/api/quote?full=1`, 4시간 + 그 뒤 stale) — 이름이 렌더러 버전과 **DART 키 유무**를 싣는다(`dashboard_server._quote_cache_name`) · 키가 생기면 첫 조회가 새로 그리고, 같은 키 상태면 캐시가 그대로 산다(델타 리뷰 L1 — 옛 판은 키를 넣고 재시작해도 '지금 DART_API_KEY 없음' 본문을 4시간 넘게 서빙했고, 신선 캐시 반환이 `force` 보다 먼저라 수동 🔄 도 못 우회했다) | ✅ 자동 | `TestQuoteCacheSplitsByKey` 3건(핸들러를 통째로 태운다) · `test_render_version_busts_the_full_quote_cache`(다시 씀 — 옛 판은 이름 조립 소스 문자열을 단언했다, #19) |
| 성장 카드 · 차트 공시 마커(KR + 키 없음 + 마커 0 일 때만 · 사유가 **라이브 화면에 닿는다** — 라이브가 저장본 위에 덮는 REST 칸 목록(`REST_KEYS`)에 `events_note` 를 두고, 이미 띄운 일반 안내를 사유로 갈아 끼운다 · 저장본은 '수집 당시' · 키가 돌아오면 저장본 사유가 사라지고 REST 가 실패하면 저장본 사유를 유지한다 · 공시 상세가 안내에 지워지지 않는다. 리뷰 F1 — 옛 판은 payload 에만 실려 실제 로드 순서에선 안내가 안 바뀌었다) · DART 피드 배너(키 있으면 조용) · trade 회사 리포트 매출표(키 우선순위 `dart_key` 하나) | ✅ 자동 | `test_growth_card_*`(2) · `test_chart_note_*`(3) · `test_chart_storage_note_says_at_collection` · `test_chart_live_lookup_shows_keyless_note` · `test_chart_archive_*`(2) · `test_chart_rest_failure_keeps_archive_note` · `test_chart_event_detail_not_wiped_by_note`(라이브 쪽 여섯은 node 로 실제 JS 를 태운다 — node 가 없으면 skip) · `test_feed_page_*`(2) · `KeylessProductsReasonTests20261004` 5건(매출표가 있으면 사유를 싣지 않는다 · 넘긴 키가 환경변수보다 앞선다 — 리뷰 K24·K25 생존 변형) |

### ③ 스캐너 — #428 이 못 본 모양

레포를 먼저 쟀다 — 새 모양 중 운영 코드에 실재하는 것은 기본값만 두는 IfExp(`x if dart else None`, 넘긴다)뿐이었다. 이번 확장은 예방이다. 리뷰 F8 이 그 IfExp 중 둘이 **이 diff 가 새로 만든** 죽은 `else []` 임을 짚어(`stock_snapshot` 임원 지분 · `dashboard` 보강 ⑧ 공시 — 이 시리즈가 지우는 바로 그 모양) 긍정 분기로 바꿨다 — 남은 IfExp 6곳(레포 실측: 훑은 파일 673 · 읽은 모듈 33 · 판정 36,877회 · 최대 사슬 깊이 6 · 2~3초 · 적중 0).

| 축 | 강제 | 테스트 |
|---|---|---|
| 다른 철자 — 드모르간(`not (d and x)`·`not (x or d)` · 중첩) · `not bool(d)` · `bool(d) is False`/`== False`/`is not True`/`!= True` · `d is False` · 부정 아래 **홀수 번** 놓인 판정만 부정이다(`not not d` · `not d is None` · `not (x and not d)` · `not (not d or x)` 는 긍정 — 사슬의 뿌리에서 패리티를 센다 · 옛 표는 '부정의 부정은 긍정 ✅' 라 적었지만 리뷰 F2 실측으로 안쪽 `not d` 를 잡고 있었다) · 긍정 비교의 부정(`not (d is not None)`)은 부정 | ✅ 자동 | `test_scanner_fires_on_former_blind_spots` · `TestScannerTrustAndCycles::test_spares_what_the_promise_cannot_cover` · `::test_fires_on_the_real_shapes` |
| 긍정 판정의 else 갈래 — 값이 **언제나** 클라이언트면 죽은 갈래(If · IfExp · `elif` · `is not None` · 공장 직접 · 모듈 전역 · `self.속성` · 다른 모듈 전역 · 언제나 클라이언트를 돌려주는 함수 — 감싼 함수 · 다시 감싼 함수 · 못 주면 raise · 판정에서 바로 부르기) · 반대 증거: 기본값만 두는 갈래(대입·`pass`·`continue`·`return []`) · 클라이언트가 아닐 수 있는 값(`get_dart() if k else None` · 반복문 뒷줄의 `None` · 지연 초기화 전역) · 클라이언트가 아닐 수 있는 값을 돌려주는 함수(갈래 하나가 None · 끝으로 흘러 None · 어느 return 이 None · 바로 부르기 — 부정 판정 쪽에선 공장이지만 else 판정엔 '언제나' 가 아니다 · `surely_call`, 배포전 셀프리뷰가 찾은 오탐) · 인자(뒤에서 다시 묶여도) | ✅ 자동 | 같음 · `test_scanner_spares_former_blind_spot_lookalikes` |
| 컨테이너 — 상수 칸(`ctx['dart']` · `xs[0]` · `dict(dart=…)` · `SimpleNamespace(dart=…)` · `getattr(o, "d")` · `m.get("dart")`) · 지역은 앞선 리터럴의 그 칸, 보관소는 그 칸에 쓰는 모든 스코프 + 담는 쪽의 바인딩 · 반대 증거: 기본값 있는 getattr(지연 초기화) · 없는 칸 · None 칸 · 펼친 dict · 범위 밖 칸 · 그 칸에 None 을 쓰는 스코프 · 모르는 값으로 다시 묶은 보관소 · 인자로 받은 dict | ✅ 자동 | 같음 |
| `.get` 은 없는 칸에 **기본값이 온다** — 칸 열쇠와 가르는 꼬리표(`?`)를 달아, 그 칸이 없는 리터럴 바인딩(`CTX = {}`)을 '실리지 않음' 으로 센다(지연 초기화 `if CTX.get('d') is None: init()` 은 살아 있다 — 옛 판 오탐, 2026-10-04 F2 테스트 중 발견) · 칸 열쇠(`CTX['d']`)는 그 바인딩을 건너뛴다(읽으면 KeyError — 채워진 뒤에만 닿는다) · 기본값이 상수가 아닌 `.get` 도 열쇠다(옛 판은 열쇠를 안 만들어 놓치기만 했다) · `**kwargs` 의 `.get` · 기본값 채우기(`if ctx.get('d') is None: ctx['d'] = …`) · 같은 스코프에서 먼저 쓴 칸 | ✅ 자동 | `TestScannerTrustAndCycles` 의 같은 두 테스트 |
| else 판정의 '언제나' 약속(리뷰 F2 — 옛 판은 이름으로 대신했다) — 공장은 `bot.dart_client` 로 **해석될 때만**(import · 이름 별칭 · 모듈 별칭 · 모듈 경로 · `DartClient` · 맨 이름은 픽스처 관례) · 같은 이름의 사용자 함수·메서드·인자·모듈 재바인딩은 그 대상으로 가른다(부정 판정도 인자·지역으로 가린 이름은 공장이 아니다) · 지역 이름은 `nonlocal`/`global` 로 쓰는 안쪽 함수까지(몇 겹이든 — 다른 함수의 같은 이름은 막지 않는다) · 모듈 전역은 다른 모듈의 `모듈.D = …` 까지(그 모듈도 읽는다 — 다른 모듈 속성은 막지 않는다) · `self.속성` 은 클래스 밖 쓰기(인스턴스 · 모르는 객체)·상수 `setattr`·이름 모르는 `setattr` 까지(아는 남의 클래스 인스턴스는 막지 않는다) · 같은 스코프에서 import 와 다른 바인딩(try/except 폴백 def · 뒤의 재정의 · lambda · `global` 로 다시 묶는 함수)이 섞인 이름은 해석을 믿지 않는다 — 공장도 도우미도(델타 리뷰 M1 — 옛 판은 import 를 먼저 보고 그 해석을 그대로 믿었다 · 같은 import 를 두 갈래에 둔 것은 한 바인딩) · 결과를 바꿀 수 있는 장식은 믿지 않는다(투명: 다시 묶지 않은 내장 staticmethod·classmethod · functools 에서 온 lru_cache·cache — 이름이 아니라 해석, 델타 리뷰 L4) · 제너레이터는 공장이 아니다 · 날것의 `is True`/`== True` 는 긍정이 아니다(객체는 True 가 아니라 else 가 유일하게 사는 갈래 — `bool()` 로 감싸야 긍정) | ✅ 자동 | `TestScannerTrustAndCycles::test_spares_what_the_promise_cannot_cover` · `::test_fires_on_the_real_shapes` · `::test_spares_module_global_written_from_another_module`(2) · `::test_fires_when_another_module_writes_an_unrelated_module` · `::test_mixed_binding_with_the_factory_module_read` |
| 부정 판정 — 공장 import 가 바인딩에 **한 갈래라도** 있으면 같은 스코프에 폴백·재정의가 섞여도 공장으로 본다(갈래 하나라도: import 가 성공하는 갈래에선 키 없는 클라이언트가 와 `not d` 가 그 갈래의 '키 없음' 을 못 잡는다 — 고칠 곳은 `dart_ready`, `None` 도 받는다) · 공장 모듈을 같이 읽든 안 읽든 같은 답(델타 리뷰 M1 — 옛 판은 읽었을 때만 잡았다) | ✅ 자동 | `::test_fires_on_the_real_shapes` · `::test_mixed_binding_with_the_factory_module_read` |
| 미뤄 부르기 — `partial`·`to_thread`·`run_in_executor`·`call_soon`·`Thread(kwargs=)`·`Timer`(위치) · 반대 증거: 다른 자리 · 실행기에만 가는 키워드(`context=`) | ✅ 자동 | 같음 |
| `*args`·`**kwargs` — 넘기기 · 리터럴 펼치기(`*[…]`·`**{…}`·`**dict(…)`) · 받은 쪽의 칸(`a[0]`·`kw.get('d')`) · 반대 증거: 다시 묶은 묶음 · 다른 칸 · 앞 인자로 밀린 자리 · 모르는 별표 뒤 · 묶음 칸을 돌려주는 함수는 공장이 아니다 · 묶음을 다시 묶어도 들어올 때의 바인딩(보수적 — 옛 판은 잡았다, 아래) | ✅ 자동 | 같음 |
| 클래스 — 클래스로 부른 메서드(첫 인자가 self) · classmethod · 객체 메서드(`C()` 인스턴스 · `self.h = H()` · 타입 주석 인자) · 상속(조상의 속성·메서드·`__init__`) · 클래스 밖 객체 속성(지역 인스턴스 · 모듈 인스턴스 · 타입 주석·문자열 주석 인자 · 클로저가 읽는 주석 인자) · 반대 증거: 자손이 None 을 넣는다(같은 모듈 · 다른 모듈) · 지연 초기화 · `Optional[C]` · 클래스로 부르면 첫 인자가 self · 정적 메서드 · 타입 모르는 객체 | ✅ 자동 | 같음 · `test_scanner_fires_across_modules_on_former_blind_spots` · `test_scanner_spares_across_modules_on_former_blind_spots` |
| 다른 모듈 — 조상 모듈(공장 이름이 없어도 상속하는 클래스의 모듈을 읽는다) · 인스턴스 속성·객체 칸(그 클래스·객체 이름을 내보내 읽게 한다) · 모듈 경로·import 한 클래스로 부른 메서드 · 다시 내보낸 이름 · 다른 모듈 전역의 else 갈래 · 여덟 모듈 import 사슬 | ✅ 자동 | `test_scanner_fires_across_modules_on_former_blind_spots` 10건 |
| 깊이 상한 → 순환 감지 — 서른 번 옮겨 담아도 잡는다 · 순환은 '아니다'(최소 고정점) · 가정에 기댄 거짓은 메모하지 않는다(판정 순서를 맞춘 픽스처로 잰다) · 순환의 잠정 거짓은 **뿌리에서 한꺼번에 확정**하고 참으로 끝난 판정은 그 아래 잠정을 버린다(리뷰 F5 — 옛 판은 뿌리만 메모해 서로를 가리키는 전역 N개에 판정이 지수로 늘었다: N=18 이 35,363회 · N=22 예산 초과) · 무작위 그래프 300개의 답이 최소 고정점과 같다(시드 고정 · 해시 시드 10종에서 확인) · 리뷰의 순환 모양이 N 에 비례한다(실측 5N+5) · 사슬 상한 400 은 넘으면 실패한다(조용히 접지 않는다) | ✅ 자동 | `test_scanner_cycles_terminate_without_depth_cap` · `test_scanner_provisional_false_is_not_memoized` · `test_scanner_stack_limit_stops_instead_of_folding` · `test_scanner_rebinding_stays_linear`(30줄 = 64회) · `TestScannerTrustAndCycles::test_cycles_reach_the_least_fixpoint` · `::test_cycle_evals_stay_linear`(N=10·22·40) |
| 반복문 — 앞선 클라이언트가 있으면 받기 전 줄도 잡는다(옛 판도 잡던 것을 핀으로) · 첫 바퀴가 받기 전 값을 보면 살아 있는 판정 | ✅ 자동 | 같음 |

옛 스캐너에 새 픽스처를 태우자 발화 70건 중 69건이 실패했다(통과한 1건이 위 반복문 핀). 반대 증거 셋은 옛 판에서 **오탐**이었다 — 자손이 속성을 `None` 으로 다시 채우는 클래스(같은 모듈 · 다른 모듈), 조건의 일부인 기본값 채우기(`if d is None or force:`). 넷째(`def f(*a): a = get_dart()` 뒤 안쪽 함수의 `not a`)는 옛 판이 잡던 것을 **의도해서 바꿨다** — 옛 판은 묶음 인자를 바인딩으로 세지 않았는데, 안쪽 함수가 다시 묶기보다 먼저 불리는 순서에선 그게 오탐이다. 흐름을 안 보므로 보통 인자와 같이 센다(보수적).

뮤테이션(녹색 백업 + md5 복원): ① 24종 전부 잡힘. ② 39종 중 37종 → 최대주주·계열회사가 **각자** '지금' 표시를 세우는 두 줄(K16·K16b)은 두 블록을 함께 태우면 한쪽이 다른 쪽을 대신 채워 살아남았다 — 한 블록을 예외로 끊는 픽스처로 39/39. ③ 77종 중 72종 → 살아남은 다섯(인자 제외 · 실행기에만 가는 키워드 · 다시 내보낸 이름 · 잠정 거짓 메모 · 순환의 낮은 자리 전파)에 픽스처 넷을 더해 77/77. 배포전 셀프리뷰가 찾은 else 판정 오탐(위 표)의 고침에 새 변형 7종 — 전부 잡힘(고치기 전 판은 새 반대 증거 넷 전부에서 오탐). 인자 제외는 인자에 바인딩이 없으면 빈 증거라 어차피 거짓이어서, 뒤에서 다시 묶인 인자로 태웠다. 잠정 거짓 둘은 판정 **순서**가 맞아야만 드러나 스코프·바인딩을 뒤에서부터 훑는 순서를 쓰는 픽스처를 만들었다. 리뷰 반영분(F2·F5·`.get`)에 변형 50종 — 첫 판 45종 잡힘. 살아남은 다섯 중 둘(부정 판정의 모듈 재바인딩 가림 · 셋째 모듈이 `pkg.h.D` 로 읽는 else 의 외부 쓰기)은 그 갈래를 태우는 픽스처가 없었고, 셋(뿌리에서 확정 안 함 · 잠정으로 끝난 판정이 기대던 자리를 안 물려줌 · 잠정에 닿은 판정이 자리를 안 낮춤)은 순환의 드문 모양에서만 답이 갈렸다. 뒤의 둘은 무작위 그래프 수만 개에서 반례가 나왔는데 **실행마다 나타났다 사라졌다** — 판정 순서가 `exported()` 의 집합 순회(해시 시드)에 기대고 있었다. 순회를 정렬해 결정적으로 만든 뒤 반례를 함수 6·8개로 줄여 픽스처로 두자 50/50(첫째는 고정점이 메모를 비울 때만 드러나 그 순서를 쓰는 픽스처를 만들었다). 속성 테스트 생성기도 후보 셋·바인딩 넷·전역 아홉까지 넓혔다(같은 300개에서 순환 변형 셋이 각각 2건 → 14건 갈림). 델타 리뷰 반영분 — 스캐너 변형 8종(섞인 바인딩 판정 끄기·두 갈래 import 를 섞인 것으로·부정 판정의 공장 import 무시·내장 장식 늘 투명·functools 출처 무시·속성 장식 모듈 무시·가드 제거·이름 기반 장식 복귀) · 제품 변형 7종(키 태그 상수·핸들러 옛 이름·`any`→`all`·늘 원문미제공·요약/스윕/`--explain` 옛 판정) · 리뷰 생존 변형 6종(R1~R6) 전부 잡힘(첫 프로브 픽스처는 후보 둘을 한 분기에 둬 그 프로브의 걸음 — 분기마다 첫 후보만 — 과 달랐다, #155). 리뷰가 남긴 생존 변형도 막았다 — S8(부정의 부정 항을 드모르간에서 빼는 검사는 동치가 아니었다: 기본값 채우기 판정의 대상이 하나로 남아야 채우기로 읽힌다) · S14 · S31 · S39 · S43 · S49 · S50 · K24 · K25. S13 은 조건 자체를 지웠다(`.get` 은 기본값과 무관하게 열쇠). 동치로 남긴 것: K23(같은 리터럴 인라인) · K32·K33(특수문자 없는 문구의 escape) · S44(`_entry` 의 타입 비교 — 칸 열쇠가 식별자 문자열·정수라 같은 값이면 같은 타입).

**이 검사가 못 보는 축 — #429 뒤에 남은 것**(#274) — ⚠️ 2026-10-04 #430 이 아래 목록을 메웠다(스캐너 A~D · 제품 쪽 넷). 지금 남은 것은 #430 절의 '못 보는 축' 이다 — 아래는 #429 시점의 기록으로 둔다:
- 함수 경계를 넘는 보관소에 클라이언트가 아닌 바인딩이 하나라도 있으면(`_D = None` 지연 초기화) 살아 있는 검사로 본다 — `get_dart` 자신이 그 모양이다.
- 타입 주석 없는 인자의 속성(`def f(o): o.d`) · `Optional[C]`·`C | None` 주석 — 어느 객체인지 모른다.
- 다른 모듈이 그 객체의 칸·속성을 쓰는 것(`import m; m.CTX['d'] = None`) — 보관소 규칙이 그 쓰기를 못 봐 **오탐** 쪽이다.
- 컨테이너를 바꾸는 메서드(`update`·`setdefault`·`append`) · 펼친 dict(모른다로 본다) · 식별자가 아닌 문자열 칸 · 음수·변수 칸.
- 표에 없는 콜백 등록(`atexit.register` 등) · 위치로 넘긴 `Thread` target · 이름으로 넘긴 `args=` · 슬라이스·풀기로 옮긴 `*args`.
- 여러 조상(다이아몬드)의 메서드 순서는 왼쪽 우선 깊이 우선으로 근사한다 · 자손은 **읽은 모듈** 안에서만 찾는다(조상 이름을 쓰는 모듈은 읽힌다).
- else 판정은 칸·객체 속성·`d or 기본값` 을 보지 않고, 인자의 else 도 보지 않는다(부르는 쪽을 다 모른다).
- 보관소끼리 서로 옮겨 담는 순환(`A = B` · `B = A`)은 증명되지 않아 넘긴다(최소 고정점 — 놓치는 쪽).
- 반복문에서 몇 번째 바퀴인지로 막은 판정(`if i > 0 and not d`).
- 오탐 쪽: 같은 스코프에서 다시 묶은 이름(`d = get_dart(); d = None; if d is None`)은 첫 묶음을 기억해 잡는다(엄격 — 고칠 곳은 늘 `dart_ready`). 공장 이름도 같다 — import 뒤에 재정의해 공장이 아니게 된 이름도 부정 판정은 잡는다.
- 놓치는 쪽: else 판정은 흐름을 안 본다 — import 보다 **먼저** 둔 같은 이름 정의도 섞인 바인딩으로 봐 import 가 이겨도 잡지 않는다. 투명 장식의 별칭(`from functools import cache as lru_cache`)은 투명으로 안 본다.
- 오탐 쪽: **부정 판정**은 대상을 모르는 메서드(`cfg.get_dart()`)를 여전히 이름으로 공장으로 본다 — else 판정만 해석으로 바꿨다(F2). 걸리면 그 판정을 `dart_ready` 로 바꾸면 된다.
- lambda 에 담은 공장(`mk = lambda: get_dart()`) · `property` 로 읽는 클라이언트 · `await mk()`(await 를 풀지 않는다) — 따라가지 않는다.
- `vars()`·`__dict__`·`sys.modules`·`importlib` 로 얻은 객체를 통한 쓰기 — else 판정은 이름 모르는 `setattr` 만 '아무 속성이나' 로 본다. 모르는 객체의 `o.D = …` 는 모듈 전역을 막지 않는다(모듈 객체를 그렇게 얻는 일은 드물다고 본다).
- else 판정에서 가족 밖 클래스가 **자기 메서드에서** 같은 이름 속성을 쓰면(`class Other: self.d = None`) 막는 쪽으로 본다(보수적 — 놓치는 쪽).
- `.get` 의 기본값은 따라가지 않는다 — 없는 칸은 '실리지 않음' 으로만 센다(`CTX.get('d', get_dart())` 의 기본값이 클라이언트여도).
- 제품 쪽(② ①): 배포 전 코드가 쓴 쿨다운 기록(코드 칸 없음)은 만료(30분)까지 014 를 답으로 못 읽는다 · 키 있는 빈손 메모는 6시간이라 그 사이 일시 실패였어도 다시 묻지 않는다(재시작하면 풀린다) · 법인·임원 칸은 키가 생겨도 보강이 다시 받지 않는다(재수집 전까지 '수집 당시' 가 남는다 — 재무·공시만 보강이 다시 묻는다) · 시세 본문 캐시는 DART 키 유무만 가른다 — 다른 환경 상태(다른 원천 키 · 원천 장애)에 기대는 문장은 그 이름이 모른다.

## #430 — #429 의 '못 보는 축' 전부 + ①② 운영 실측 + 이름에 버전을 싣는 캐시 정리 (`tests/test_dart_gap_20261004.py` 52건 · `tests/test_dart_reask_20261004.py` 32건 · `tests/test_cache_purge_20261004.py` 36건 · `tests/test_dart_blindspots_20261004.py` 110건(+6) · `tests/test_dart_ready_20261002.py` 614건(+251) · `trade/tests/test_company_report.py` +7 · 2026-10-04)

사용자 2026-10-04 "계속 남은거 있다고 하지말고 할수 있는건 모두 다 끝내줘".

### ① #429 의 ①② 를 운영 데이터로 매일 잰다 — `bot/scripts/dart_gap_audit.py`(일일 sweep)

| 계약 | 강제 | 테스트 |
|---|---|---|
| ① 운영 캐시 실측(읽기만 · 네트워크 0) — 표 롤링 24시간 기록에 '최신이 아닐 수 있다' 표가 섞였나 · 짧은 기록에 시각·갈래가 빠졌나 · 읽는 쪽(`_tables_cached`·`_bl_cached`)이 수명 규칙대로 읽나 · 실제 짧은 기록을 표본과 함께 · 수명 경계 ±초는 판정하지 않는다 | ✅ 자동 | `TestCacheSection` 8건 |
| ② 키 없는 격리 자식 — HOME·cwd 임시 · 환경은 **허용 목록**(API 키는 이름이 무엇이든 안 넘어간다, #24) · `PYTHONPATH` 는 부모 것을 잇는다(#401) · 실제 진입점(스냅샷 · 종목 페이지 · 라이브 오버레이 · 분기실적 · 성장 카드 · 차트 마커 · 피드 · trade 보고서)을 태워 네 칸의 기록과 사유 문장을 잰다 · 라이브가 사유를 지우지 않나 · 대조군(키 있는 운영 렌더엔 그 문장이 없다 · 최근 키 없이 그린 기록) | ✅ 자동 | `TestJudgeChild` 9 · `TestJudgeControl` 3 · `TestControlPickers` 3 · `TestChildIsolation` 3 · `TestChildRunOffline`(실제로 자식을 띄워 오프라인으로 태운다) · `TestChildWiring` 2 · `TestMain` 3 |
| 사유 문장 판정은 화면이 쓰는 문장 틀·대상 표(`keyless_sentence_spans`·`KEYLESS_WHAT`) 하나로 — 태그가 끼면 한 문장이 아니다 · `html.escape` 는 틀의 글자를 안 바꾼다 | ✅ 자동 | `TestKeylessSentenceMatcher` 6건 |
| 감사가 처음 찾은 결함 둘 — 회사 목록 로더가 다운로드 실패를 프로세스 수명 내내 빈 목록으로 기억(재현 먼저) → 10분 뒤 다시 묻고(`_CORPCODE_RETRY_SEC`) 만료 캐시가 있으면 그것을 쓴다(키 없음 · 실패 둘 다) · 키가 없으면 재시도하지 않는다 · 목록을 갈아 끼우면 역방향 표를 버린다 · `corp_map_ready()` | ✅ 자동 | `TestCorpMapLoader` 7건 |
| 배포 전 독립 리뷰 반영 — 회사 목록 다시 받기는 프로세스 전역 락 안에서만, 락을 잡은 뒤 다시 확인(앞 스레드가 받았으면 원천을 안 부른다 · 순서는 이벤트로) · 다운로드는 락 안에서 · 키 없는 프로세스도 재시도 창마다 디스크를 다시 읽는다(원천은 안 부른다) · 실패 재시도가 만료 캐시로 역방향 표를 다시 만든다 · dict 가 아닌 만료 캐시는 던지지 않는다 · 감사 자식이 프록시·인증서 변수를 받는다(이름에 KEY·TOKEN·SECRET·PASS 가 든 것은 목록에 없다) | ✅ 자동 | `TestCorpMapLoader::test_reload_rechecks_under_the_lock` · `::test_download_happens_under_the_lock` · `::test_keyless_rereads_disk_after_window` · `::test_failed_retry_rebuilds_reverse_map_from_stale_cache` · `::test_non_dict_expired_cache_does_not_crash` · `TestChildIsolation::test_proxy_and_ca_pass_through` |
| trade 회사 보고서 — 이름을 못 풀었을 때 '미확보(비상장·해외·미발견)' 대신 사유(키 없음 · 회사 목록 조회 실패) · 목록이 있는데 못 찾으면 옛 문구 · 6자리 코드는 목록을 탓하지 않는다 · 목록 상태를 못 물으면 탓하지 않는다(#165) · 사유는 텔레그램까지 escape 되어 간다 | ✅ 자동 | `TestCompanyListProbeFailure` · `trade/tests/test_company_report.py` +7 |

### ② #429 가 남긴 제품 쪽 넷

| 계약 | 강제 | 테스트 |
|---|---|---|
| 빈 재무의 **사유**를 같은 호출에 싣는다(`get_normalized_financials(why=)` — 키 없음 · 티커 형식 · 회사 목록 실패 · 회사 코드 없음 · 수신 실패 · `status=…` · 계정 없음) · 사유를 바라지 않는 옛 호출 모양은 그대로(대역·래퍼가 안 깨진다) · 키 있는 빈손 메모는 **모든** 사유가 원천의 답(`FIN_EMPTY_ANSWERED`)일 때만 6시간, 하나라도 실패·사유 모름이면 30분 · 목록이 비었거나 만료 목록에 없으면 '회사 코드 없음' 이 아니라 목록 실패(로더는 던지지 않는다 — 독립 리뷰) | ✅ 자동 | `TestFinancialsWhy` 14 · `TestCollectFinancialsWhy` 3 · `test_memo_length_follows_the_reason` · `test_mixed_reasons_are_not_trusted_long` |
| 키가 생기면 법인 정보·임원 지분 칸도 다시 받는다(`collect_kr_company`·`collect_kr_insiders` 를 밖으로 뺐다 — 스냅샷 경로도 같은 함수) · 받으면 값을 싣고 기록을 지운다 · 키로 물었는데 빈손이면 30분 기억하고 기록은 지운다(키는 더는 사유가 아니다) · 키가 여전히 없으면 묻지 않는다 · 예외는 기억하지 않는다 · 받은 값은 6시간 기억해 다시 싣는다(저장본은 기록을 그대로 들고 와 렌더마다 수집을 되풀이했다 — 독립 리뷰) | ✅ 자동 | `TestReaskCompanyInsiders` 11 · `TestCollectorsKeepTheSnapshotPath` 4 |
| 무거운 시세 본문 캐시 이름이 본문이 기대는 **환경 축 넷**(DART · KRX 로그인 · DATA_GO_KR · Finnhub)을 싣는다 — 판정은 렌더와 같은 술어 · 판정이 던지면 `x`(어느 본문과도 섞지 않는다, 경고) · 정리 루틴은 그 표에서 꼬리 문법을 파생 | ✅ 자동 | `TestQuoteEnvAxes` 12건 |
| 이름에 버전을 싣는 캐시의 옛 파일 정리 — 서버 시작 때(`_startup_cache_purge`) 핸들러가 그 파일을 아직 서빙할 수 있나 하나로: 시세 FULL(지금 이름)은 stale 서빙이라 남김 · LIGHT 와 차트는 수명 안만 · 그 밖의 이름(옛 버전·옛 규약)은 지움 · '지금 이름' 은 이름을 짓는 함수의 조각에서 파생(#337) · 공용 캐시 디렉터리의 DART 표·수주잔고는 이름을 짓는 모듈이 그 수명으로만 가른다(`purge_expired` 는 기계만) · 한 캐시의 실패가 다른 캐시를 막지 않고 기동도 막지 않는다 · 지우지 못한 파일은 경고 | ✅ 자동 | `TestQuotePurge` 7 · `TestChartPurge` · `TestPurgeBoundaries` 5 · `TestHandlerAndPurgeAgree` 5(핸들러와 정리를 **같은 나이**로 태워 같은 답) · `TestOwnerPurges` 4 · `TestPurgeExpired` 2 |

### ③ 스캐너 — #429 목록을 넷으로 묶어 메웠다

| 축 | 강제 | 테스트 |
|---|---|---|
| A 쓰기 — 다른 모듈의 쓰기(`import m; m.CTX['d'] = None` · `m.o.d = None`) · `update`·`setdefault`·`pop`·`del`·`clear`·`__setitem__` · 식별자가 아닌 문자열 칸 · 음수·변수 칸 · `globals()`·`vars()`·`__dict__`·`sys.modules`·`importlib` 를 **그 자리에서** 부른 식을 통한 쓰기(`globals()['G'] = None` 등 — 그 객체를 변수·인자에 담아 쓰는 형태는 아래 '못 보는 축') | ✅ 자동 | `TestScannerWrites` 63건 |
| B 호출 — `atexit.register`·`weakref.finalize`·`ExitStack.callback`·`sched` · 위치로 넘긴 `Thread` target · 변수로 넘긴 `args=` · `*args` 슬라이스(`[1:]`·`[::2]`)·풀기 · lambda 공장 · property 게터 · `await` · 대상 모르는 메서드 해석 | ✅ 자동 | `TestScannerCalls` 62건 |
| C 흐름·클래스 — 같은 블록에서 그 줄에 닿는 정의 · 모듈 맨 위 마지막 바인딩 · 투명 장식의 별칭 · C3 MRO(다이아몬드) · 남의 클래스가 자기 메서드에서 쓰는 같은 이름 속성 | ✅ 자동 | `TestScannerFlowAndClasses` 73건 |
| D else 판정 — `A or B`(한 항이라도)·`A and B`(모든 항) · 판정 밖 `d or 기본값` 의 꼬리 · 지역 컨테이너 칸·지역 인스턴스 속성(새어 나가지 않을 때만) · `.get(k, 기본값)`(부정·else 둘 다 — 기본값이 클라이언트면 없는 칸도 실린다) · 닫힌 세계 인자(함수 안에서 정의해 곧바로 부르는 데에만 쓴 함수 · 장식·재바인딩·별표 없음) · 펼친 dict 는 마지막 펼침 **뒤** 의 칸만 확정 · 같은 열쇠는 마지막이 이긴다 | ✅ 자동 | `TestScannerElseAndCycles` 47건 |
| 보관소끼리 서로 옮겨 담는 순환 — E-게이트 최대 고정점(순환의 뿌리를 참으로 가정해 다시 재고 가정한 참이 전부 다시 참일 때까지 회차를 돌린다 · 바닥(공장 호출)에 닿지 않는 순환은 기각 · 바깥 가정에 기대면 바깥 재기로 미룬다) · 무작위 보관소 그래프 600개의 답이 오라클 `_egated_gfp` 와 같고 최소 고정점을 포함하며 최대 고정점에서만 서는 전역이 100개 이상 섞였다(스트레스로 28,000개 확인) · 앞선 대입이 가정에만 기대도 나머지 규칙의 바닥을 모은다(D28 반례) | ✅ 자동 | `TestScannerElseAndCycles` 의 순환 픽스처 · 무작위 오라클 테스트 |

뮤테이션(녹색 백업 + md5 복원): A·B·C 는 각 그룹 반영 때 생존 변형마다 픽스처를 더해 전부 잡았다. D 34종 — 첫 판에서 D10·D11·D15 는 반대 증거 픽스처가 공장 이름을 안 담아 스캐너가 그 모듈을 **읽지도 않은** 빈 픽스처였다(#291) — import 를 붙이고 `built` 를 단언하자 잡혔다. D28(앞선 대입 단락)은 무작위 보관소 그래프에 함수 안 앞선 대입이 없어 못 태웠다 — 그 모양을 섞는 생성기로 **원본 대 변형 차분**을 보자(오라클 없이) 3,000개 중 78개가 갈렸고, 함수 둘로 줄인 반례를 픽스처로 뒀다. D33(`.get` 의 빈 기본값을 버리는 검사)은 빈 기본값이 어느 판정에서도 클라이언트를 싣지 않아 동치 — 검사를 지웠다. D22(거짓의 기댐까지 올림)·D24(바깥 가정에 기댄 참도 확정)는 무작위 4,000 · 앞선 대입 차분 3,000 · 손으로 만든 중첩 순환에서 답을 바꾸는 입력을 못 찾았다 — 도달 불가라고 재지는 않아 방어로 두고 코드에 적었다(#377). 펼친 dict 변경의 변형 4종 · 감사(`dart_gap_audit`)·정리 루틴·환경 축의 변형은 각 반영 때 전부 잡혔다. 레포 실측: 읽은 모듈 34 · 판정 39,876회 · 최대 사슬 깊이 5 · 4.4초 · 적중 0.

**이 검사가 못 보는 축 — #430 뒤에 남은 것**(#274) — 정적으로 가를 수 없는 경계다:
- 보관소에 클라이언트가 아닌 바인딩이 하나라도 있으면(`_D = None` 지연 초기화) 살아 있는 검사로 본다 — **의도**다(`get_dart` 자신이 그 모양이고, 값을 담기 전에 읽히는 순서는 실행이 정한다).
- 반복문에서 몇 번째 바퀴인지로 막은 판정(`if i > 0 and not d`) — 값이 아니라 실행 횟수에 달렸다.
- 실행 중에 정해지는 이름(`getattr(o, name)` 의 변수 이름 · 변수로 고른 모듈) — 읽기는 모른다로 본다(쓰기는 위 오탐 쪽 — 그 쓰기를 못 본다).
- 칸 **뒤** 에 펼침·상수가 아닌 열쇠가 오는 dict(`{'d': X, **a}` · `{'d': X, k: None}`) — 덮였을지 모른다(독립 리뷰가 상수 아닌 열쇠의 오탐을 잡아 같은 갈래로 묶었다).
- 오탐 쪽(엄격 — 걸리면 게이트가 빨개진다): 이름공간 객체를 **변수·인자에 담아** 쓰는 쓰기(`g = globals(); g['G'] = None` · `reset(globals())` · `ns = sys.modules[__name__].__dict__` · `mod = importlib.import_module(…); mod.G = None` · 모듈을 인자로 넘겨 쓰기 · `exec('G = None', globals())`)는 쓰기로 안 본다(독립 리뷰 실측) · 세터의 **인자**로 들어오는 None(`def setd(p): global G; G = p` 를 `setd(None)`·`setd(get_dart())` 로 부름)은 부정 판정에서 인자 규칙('갈래 하나라도')을 따라 잡는다 — 직접 `G = None` 은 살아 있는 검사로 보는데 인자로 오면 갈린다. 걸리면 그 판정을 `dart_ready` 로 바꾸면 된다.
- 인자의 else 는 닫힌 세계에서만 — 열린 함수는 부르는 곳을 다 모른다.
- 오탐 쪽(엄격): 대상을 못 찾은 메서드 이름(`x.get_dart()`)은 부정 판정에서 이름으로 공장으로 본다 · 같은 스코프에서 다시 묶은 이름은 첫 묶음을 기억해 잡는다 — 걸리면 그 판정을 `dart_ready` 로 바꾸면 된다.
- 순환 판정의 방어 둘(D22·D24)은 답을 바꾸는 입력을 못 찾았다 — 발화 경로가 있는지 증명하지 않았다.
- 제품 쪽: `dart_gap_audit` ① 은 **이미 구워진 기록**만 본다(못 물어본 결과를 24시간으로 굽고 화면엔 `stale_note` 도 안 단, 두 결함이 겹친 경우는 안 보인다) · ② 는 한 종목·한 시점이고 그 종목에 원래 없는 칸은 판정 불가 · 비-KR 은 DART 를 안 써서 안 잰다 · 배포 전 코드가 쓴 쿨다운 기록(코드 칸 없음)은 만료(30분)까지 014 를 답으로 못 읽는다(한 번 지나면 사라진다) · 시세 캐시 이름은 **키 유무**만 가른다 — 원천 장애 같은 일시 상태에 기대는 문장은 그 이름이 모른다(그건 SWR 갱신이 다시 그린다).

## #432 — 남은 결함 여섯: 수출입 날짜 KST · ingest 순서 · 루트 테스트 게이트 · 동기화 실행 예산 · pip 자동 설치 · 미국채 헤더 (`trade/tests/test_link_new.py` +7 · `trade/tests/test_dashboard.py` +6 · `trade/tests/test_sync_deadline.py` 13 · `trade/tests/test_backfill_badonion_sync.py` +8 · `trade/tests/test_unstored_check.py` +1 · `tests/test_restart_closure_20260928.py` +9 · `tests/test_eson_integration.py` 5(루트에서 옮겨 다시 씀) · `tests/test_regression.py` +2 · 옛 2건 다시 씀 · 대조·게이트 가드 3건 확장 · 2026-10-04)

사용자 "할수 있는건 모두 다 끝내줘" — 앞선 라운드들이 '못 보는 축' 이나 별도 과제로 남긴 것 중 코드로 닫을 수 있는 여섯을 닫았다. 체크포인트 뒤 독립 리뷰(Medium 3 · Low 10 · 생존 뮤테이션 8/55)를 전부 반영했다 — 아래 행의 '첫 판' 은 리뷰 전 판이다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 미국채 `--why` 헤더의 '오늘(KST)' 는 **KST 로 계산한** 날 — 옛 판은 `date.today()`(서버 로컬)를 그 라벨 아래 찍어 UTC 서버의 KST 00~09시엔 어제가 나왔다(규칙 10a). 호스트의 오늘(UTC 09-30)과 시계(UTC 20:00 = KST 10-01 05:00)가 **갈리는** 순간으로 잰다(같으면 옛 판도 통과, #91c) | ✅ 자동 | `test_treasury_why_header_prints_the_kst_date_not_the_host_date` |
| 수출입 날짜를 **KST 달력일**로 — `link_new.kst_day`·`kst_stamp` 에서: 알림 카드 payload `posted_at`(7일 NEW·🆕 신규 칩·헤더 '채널 최신 발표 MM-DD (N일 전)' 줄이 이 날을 브라우저의 KST 오늘과 비교) · 헤더의 월별 계수·발표 대조·판정 칸(파서가 없을 때의 폴백 모집단 포함) · `inbox_silence_notes` · `--why` 시각 넷(라벨 `KST`) · (매시간 health 의 사이클 공백 대조 — 2026-11-29 은퇴) · CSV 내보내기·`/api/alerts.json` 의 `ingested_at`(첫 판은 한 행에 KST `posted_at` 과 UTC 원문 `ingested_at` 이 섞였다, 리뷰 L2) · 미적재 알림 샘플 줄의 수신 시각(L10). trade 안에는 변환기가 이미 둘 있었다(`dashboard_audit._posted_date` · `daily_digest._kst_date_of`, 서로 대조하는 회귀가 있었다) — 첫 판은 `kst_day` 를 'KST 변환은 이 한 곳(#38)' 이라 적었으나 셋째였다(L6). 셋째를 그 대조 회귀에 넣고, 못 읽는 값에서만 갈리는 차이(판정 도구 둘은 비우고 표시용 `kst_day` 는 원문을 돌려준다, #43)를 거기 못박았다. 끝의 `Z` 도 `+00:00` 으로 읽는다(3.11 미만 `fromisoformat` 은 못 읽는다 — 이 샌드박스는 3.11 이라 그 갈래는 재지 못한다). **효과는 재서 적었다**(리뷰 L5): `posted_at` 은 UTC ISO 라 `[:10]` 은 UTC 날이었고, 같은 KST 날의 글도 01시와 10시가 ±2일 창 판정을 다르게 받았다. 옛 판·새 판을 health `check_cycle_gap` 에 나란히 태운 실측 — 발표 당일 KST 07:00 = 둘 다 알림 없음 · 발표 +3일 KST 01:00 = **새 판만** 미수신 알림(옛 판은 UTC +2일이라 창 안으로 셌다) · 같은 날 KST 10:00 = 둘 다 알림. 실물에서 움직인 경계는 늦은 쪽이다. 첫 판의 '정상 발표를 미수신으로 알릴 수 있었다' 는 발표 2일 전 새벽 게시라는 합성 픽스처만 근거였다(#165). 못 읽는 값은 옛 동작(앞 10·16자) 그대로(#43) | ✅ 자동 | `test_kst_day_and_stamp_convert_offsets_and_keep_unreadable_values` · `TestAlertPostedDateIsKst::test_payload_date_is_the_kst_calendar_day` · `test_payload_ingested_at_is_a_labelled_kst_stamp` · `test_header_facts_count_and_match_by_kst_day` · `test_verdict_fallback_population_uses_the_kst_day`(파서를 못 부르는 폴백 갈래 — 리뷰 생존 뮤테이션 B8b) · ~~`test_health_cycle_gap_matches_publications_by_kst_day`~~(2026-11-29 BeOn 사이클 알림 은퇴와 함께 삭제) · `test_inbox_newest_and_why_lines_use_kst`(`--why` 줄을 **하나씩 잘라** 단언 — 통째로 재면 형제 줄이 대신 만족시켰다, #75) · `TestFormatAlertKstStamp::test_sample_line_shows_the_received_time_in_kst` · `TestTradeSourceSilence20260910::test_posted_date_uses_the_same_kst_rule_as_daily_digest`(셋째 변환기 대조로 확장) · 옛 `TestTradeWholeInboxSilence20260910::test_whole_inbox_silence_is_reported_separately` 를 다시 씀(#222) — 시간대 없는 `T16:36` 을 UTC 날(13일째)로 못박고 있어 **전체 회귀에서만** 빨간불이었다(선택 실행은 trade 트리만 돌았다, #363). 운영 형식(UTC aware)으로 같은 날(06:36 → 13일째)과 다음 KST 날(16:36 → 12일째 · 마지막 08-29)을 둘 다 잰다 — 옛 동작으로 되돌리면 빨간불(뮤테이션 확인) |
| ingest 가 단위를 **원 게시 시각 순**으로 돈다(`_unit_time` — 저장할 `posted_at` 과 같은 규칙: 원 게시 시각이 먼저, 없거나 비면 받은 시각 · 대표 글은 첫 캡션 글 · 못 읽으면 가장 이르게). 형제 DB 는 (키, 월) 필드 보존 병합이라 나중에 쓴 쪽이 이기는데, 옛 판은 inbox 순서(앨범 먼저)로 돌아 '옛 단독 글 + 새 앨범' · 늦게 회수된 옛 글이 새 글의 `posted_at`·값을 덮었다(2026-09-30 delta 리뷰 실측 · 위 NEW 절 (c)). 같은 시각은 **inbox 순서** — 첫 판은 그렇게 네 곳에 적어 놓고 단위 목록을 '앨범 먼저 → 단독' 으로 만들어 서술이 거짓이었다(리뷰 L1). 목록을 각 단위의 첫 행 순서로 만들어 서술을 참으로 바꿨다. 더 새 정정본은 여전히 이긴다 · 매 실행 inbox 전체를 다시 돌므로 배포 다음 실행에 저절로 맞춰진다 | ✅ 자동(E2E, `main`) | `test_an_older_single_post_does_not_overwrite_a_newer_album` · `test_a_late_recovered_old_post_does_not_overwrite_the_newer_one` · `test_a_newer_correction_still_wins` · `test_unit_time_is_the_posted_at_the_unit_will_store`(합성 앨범 — 앨범은 원래 한 시각을 공유해 '첫 행' 과 '첫 캡션 행' 을 실물로는 못 가른다고 테스트에 적었다) · `test_same_posted_time_keeps_the_inbox_order`(단독 글이 inbox 앞 · 앨범이 뒤) · `test_an_unreadable_time_is_processed_first`(첫 판의 테스트는 `_EARLIEST` 를 자기 상수와 비교해 `datetime.max` 로 바꿔도 통과했다 — 리뷰 생존 뮤테이션 F2 · 이제 처리 **순서**를 잰다) |
| 레포 **최상위**의 `test_*.py` 는 어느 게이트에도 안 실린다 — 따로 세어 막는다(예외 0개 · 이유와 함께만). `test_eson_integration.py` 가 그렇게 게이트 밖에서 4개 전부 빨간불이었고 그 안에 제품 결함 둘이 숨어 있었다: 직렬화 머리줄의 **이중 중괄호**(`'plan{{…}}'` — f-string 이 아닌데 이스케이프를 써서 `{{` 가 그대로 나갔다) · `decode_cell` 이 셀의 **첫 글자**가 아니라 셀 전체를 비교해 따옴표·괄호로 시작하는 셀을 못 풀었다. 첫 판은 기대 문자열만 맞췄고 그 출력은 레포의 디코더로 읽히지 않았다(머리줄에 `[N]` 이 없어 레코드가 통째로 빠지고 `=` 든 문장은 스칼라로 읽혔다, 리뷰 L3) → 핸드오프 직렬화를 `bot.eson.encode_document` 로 바꾸고 `decode_document` **왕복**으로 잰다. 게이트 판정은 `_gate_problems` 한 함수 — 레포 전수 회귀와 발화 회귀가 같은 판정을 쓴다(첫 판은 단언을 꺼도 통과했다, 리뷰 C1) | ✅ 자동 | `tests/test_eson_integration.py` 5건(왕복: 탭·`=`·따옴표로 시작하는 값·None) · `TestKoreaCompanyFlowBoards20260916::test_every_test_tree_is_inside_the_commit_gate`(문제 목록 = `[]`) · `…::test_the_gate_guard_fires_on_a_root_test_file_and_an_uncovered_tree`(임시 저장소의 최상위 `test_top.py` · 게이트 밖 트리 `new/` 가 문제로 잡힌다 + 반대 증거: 이유와 함께 면제하면 그 문장이 사라지고, 덮인 트리·최상위 `.md` 는 문제가 아니다) · `…::test_the_gate_scope_is_what_git_would_commit`(최상위 `test_plan.md` 를 더해 `.py` 접미 필터를 따로 잰다 — 첫 판의 픽스처는 그 파일이 하위 디렉터리에 있어 깊이 조건이 대신 걸렀다, 리뷰 C3) |
| 동기화(나쁜양파·BeOn)는 유닛 `TimeoutStartSec=600` 보다 먼저 **알림과 함께** 끝난다 — 유닛이 `TRADE_SYNC_DEADLINE_S=540` 을 넘기고(여유 30초는 알림·기록 몫), 변수가 없으면 예산 없음(사람이 여는 넓은 백필은 제한하지 않는다). 세 겹: ① 포워드 중 FloodWait 대기가 남은 예산을 넘으면 기다리지 않는다(`flood_wait_overruns`) ② **유닛마다** 남은 예산을 다시 본다(`run_budget_spent` — 첫 판은 대기가 난 자리만 봐서 허용한 대기 뒤 나머지 루프가 600초를 넘겼다, 리뷰 M1a 가짜 시계 재현) ③ 매 반복 앞에서 telethon 의 자동 대기 상한(`flood_sleep_threshold`, 기본 60초)을 (재시도+2) × 상한 ≤ 남은 예산 − 30초가 되게 낮춘다(`cap_flood_sleep` — 그 이하 FloodWait 은 telethon 이 `except FloodWaitError` 에 안 오고 혼자 잤다, M1b). 훑기(`iter_messages`) 단계도 같은 두 겹 — 글마다 남은 예산을 보고, 상한은 첫 페이지 요청 **전에**(그 요청은 첫 글보다 먼저 나간다) 그리고 글마다 맞춘다(셀프리뷰가 찾은 사각: 훑기는 상한을 안 건드려 기본값 60초 × 재시도+2 가 예산 밖에서 잘 수 있었다). 그 단계의 긴 FloodWait 도 같은 중단 알림(dry-run 은 알리지 않는다 · 옛 판은 트레이스백으로 죽었다). 예산 소진은 '긴 FloodWait' 과 다른 갈래 `budget`(제목 '실행 예산 소진')이고 둘 다 재시도 셈에 안 들어간다. 옛 판은 `TRADE_MAX_FLOOD_WAIT_S`(600초)까지 기다리다 oneshot 타임아웃에 **알림 없이** 죽었다(#12) | ✅ 자동 | `test_no_budget_means_no_abort` · `test_budget_boundary_includes_the_margin`(경계 110/111초 · 표시 `남은 0s` 리터럴, 리뷰 D10·D11) · `test_run_budget_spent_boundary_is_the_margin` · `test_cap_flood_sleep_fits_every_retry_into_the_budget` · `test_cap_flood_sleep_against_the_installed_telethon`(실물 `TelegramClient`) · `test_every_flood_waiting_sync_unit_carries_a_budget_below_its_timeout`(대상은 **FloodWait 을 기다렸다 다시 하는 스크립트 × `Type=oneshot` 유닛**에서 파생하고 세 호출을 다 단언 — 첫 판은 '`flood_wait_overruns(` 를 부르는 스크립트' 를 대상으로 골라, 예산을 빠뜨린 새 동기화가 대상에서 빠지는 순환이었다, M3) · `test_the_budget_guard_finds_a_new_sync_that_forgot_its_budget`(합성 저장소로 발화 + 반대 증거: 바로 끝나는 핸들러·리스너는 대상이 아니다) · `test_beon_forward_aborts_before_a_wait_that_would_outlive_the_unit`(실물 `FloodWaitError`) · `test_beon_forward_loop_rechecks_the_budget_after_an_allowed_wait` · `test_beon_caps_telethons_own_flood_sleep_to_the_budget` · `test_beon_scan_flood_wait_aborts_with_a_note_and_dry_run_stays_quiet` · `test_a_flood_wait_that_would_outlive_the_unit_aborts_with_a_note`(rc 1 · 101초 sleep 없음 · 사유에 '실행 예산' · `retry.count == 0` · 반대 증거: 예산이 넉넉하면 한 번 기다리고 rc 0) · `test_the_forward_loop_rechecks_the_budget_after_an_allowed_wait`(가짜 시계 · 유닛 80 · 100초에 FloodWait 400초 → 501초에 재개해 510초 안에 멈춘다) · `test_a_budget_stop_is_not_named_a_flood_wait` · `test_telethon_does_not_silently_sleep_past_the_budget` · `test_the_scan_stops_when_the_budget_runs_out`(글 하나 10초 → 520초째 멈춤 · 제목 '실행 예산 소진' · 재시도 셈 0) · `test_the_scan_keeps_telethons_own_flood_sleep_inside_the_budget`(300초 시작 → 첫 글 상한 30 · 글마다 준다) · `test_beon_scan_stops_when_the_budget_runs_out` · `test_beon_scan_keeps_telethons_own_flood_sleep_inside_the_budget` · `test_a_long_flood_wait_during_the_scan_aborts_with_a_note` · `test_a_long_flood_wait_during_a_dry_run_scan_does_not_notify` |
| trade 자동 배포가 운영 venv(`.backfill-venv`)를 핀(`trade/scripts/requirements.txt`)에 맞춘다 — 판정은 **상태**: 마지막 성공 설치의 sha256 마커(`.backfill-venv/.trade-requirements.sha256`)가 지금 핀과 다르면 trade-bot·리스너 재시작 **전에** `pip install -r`(#404 의 "핀은 깔려야 효력이 있다" 를 사람 손에서 뺐다 — Automation-first). 첫 판은 diff(핀이 바뀐 배포)로 트리거해 한 번 실패하면 핀을 안 건드리는 다음 배포들이 다시 부르지 않았고, 그 상태를 #404 세션 형식 가드가 막는다던 문서도 거짓이었다(설치판 ≠ 핀 · 세션 형식 = 설치판이면 가드는 막지도 알리지도 않는다 — 리뷰 M2 실측) · 성공하면 마커를 쓰고(못 쓰면 '다음 배포가 다시 깐다' 를 알림) 리스너 조건에 핀 파일을 더해 새 패키지를 다시 읽게 한다 · 실패해도 배포는 계속하고 알림이 사유(타임아웃이면 `N초 안에 안 끝나 멈췄다(timeout)`, 아니면 종료 코드)·오류 꼬리(ASCII 만 · 200자 · HTML 이스케이프 · 비면 '출력 없음')·손으로 돌릴 명령을 적는다 — trade-bot 재시작 실패·재시작 뒤 비활성 알림에도 실린다(첫 판은 두 갈래에서 빠졌다) · pip 는 `.env` 를 export 한 환경 대신 **최소 환경**(`env -i` + HOME·PATH·프록시·`PIP_*`, `LC_ALL=C` — 소스 배포판 빌드가 토큰을 못 보게, L9) · `timeout ${TRADE_PIP_TIMEOUT_S:-600}`(이 유닛은 oneshot 이라 시작 타임아웃이 없어 매달린 pip 가 다음 배포를 막는다) · venv 가 없으면 핀이 바뀐 배포에서만 그렇게 적는다(재시작 폐포 하네스의 `_BROAD` 에 사유와 함께) | ✅ 자동(가짜 pip·sudo 로 스크립트 실행) | `test_trade_pin_change_installs_into_the_prod_venv_before_the_listeners_restart`(순서 + 마커) · `test_trade_pin_install_failure_keeps_the_deploy_and_says_what_to_run` · `test_trade_failed_install_is_retried_by_the_next_deploy_until_it_succeeds`(실패 → 핀과 무관한 다음 배포가 다시 시도 → 성공 뒤엔 안 부른다) · `test_trade_pin_change_without_a_prod_venv_says_so`(반대 증거: `requirements.txt.bak` 은 핀이 아니다 — 줄 전체 대조, 리뷰 E10) · `test_trade_unrelated_change_does_not_run_pip_when_the_venv_matches`(옛 `…does_not_run_pip` 를 상태 기준으로 다시 씀) · `test_trade_pin_install_runs_with_a_minimal_environment`(토큰 변수 없음 · `PIP_*` 통과) · `test_trade_pin_install_timeout_is_named`(실물 `timeout` + `command -p sleep` — 하네스 PATH 의 가짜 `sleep` 은 즉시 끝나 첫 판의 이 테스트가 아무것도 안 쟀다) · `test_trade_pin_install_tail_is_ascii` · `test_trade_deploy_failure_notices_carry_the_pin_install_outcome` |

뮤테이션(녹색 백업 + md5 복원 · 겨냥한 테스트 이름 확인): 체크포인트 판 40종 전부 잡혔다 — 날짜 KST·미국채 13종(첫 실행에서 M9 `--why` inbox 시각 줄이 살아남았다: 단언이 출력 전체를 봐 **형제 줄**이 대신 만족시켰다 → 줄마다 잘라 단언) · 루트 게이트·ESON 6종(MC2 가 살아남았다: 전체 경로에 `startswith("test_")` 를 걸어 깊이 조건이 군더더기가 됐다 → 파일명으로 가르고 깊이는 따로) · 실행 예산 8종 · pip 자동 설치 8종 · ingest 순서 5종(MF4 가 살아남았다: 픽스처의 앨범이 한 시각을 공유해 '첫 행' 과 '첫 캡션 행' 이 같았다 → 대표 글 계약을 합성 앨범으로 따로 잰다, #91c). 독립 리뷰는 55종 중 8종이 살아남았다고 보고했고(F2·B8b·C3·C1·E1·E2·E10·D10) 전부 테스트로 막았다(행의 '리뷰' 표기). 반영분은 각 새 테스트를 고치기 전 판에 태워 실패를 먼저 확인했고(실행 예산 나쁜양파 5 · BeOn 3 · pip 의 재시도 테스트 · F2 · L1 2 · L3), pip 블록 12종 · 게이트 C1/C3 4종 · 훑기 예산 9종(나쁜양파·BeOn 각각 예산 검사·첫 페이지 전 상한·글마다 상한·제목, 나쁜양파 재시도 갈래) 뮤테이션이 전부 잡혔다.

**이 검사들이 못 보는 축**(#274):
- 실행 예산은 **우리가 아는 대기**만 줄인다 — 네트워크가 멈춘 요청(응답 없는 연결)의 시간은 telethon 의 요청 타임아웃이 정하고 예산이 줄이지 않는다. 그 상한과 정상 실행이 600초에 얼마나 가까운지는 재지 않았다.
- 상한은 **글과 글 사이**에서 맞춘다 — 한 페이지 요청 안의 재시도는 직전에 맞춘 상한을 쓴다. (재시도+2) × 상한 ≤ 남은 예산 − 여유 라 그 요청 하나의 자동 대기는 예산 안이지만, 재시도 횟수가 설치판의 기본값(5)과 다르면 그 가정이 깨진다 — `test_cap_flood_sleep_against_the_installed_telethon` 이 설치본의 값을 잰다.
- 예산의 기준 시각은 스크립트 **import 시점**(`_RUN_T0`)이다 — 유닛 시작부터 import 까지의 몇 초는 여유 30초가 덮는다고 보고 따로 재지 않는다.
- 상시 리스너·봇은 예산 가드의 대상이 아니다 — `Type=oneshot` 이 아니라 시작 타임아웃이 죽이지 않고, FloodWait 을 기다리는 것이 그 프로세스의 정상 동작이다.
- pip 자동 설치는 **마커**를 믿는다 — 마커가 맞는데 손으로 venv 를 바꾼 경우(다른 판을 깐 경우)는 못 본다. 그때 운영 세션을 올리려는 비고정판은 #404 의 세션 형식 가드가 막지만, 설치판만 어긋나고 세션 형식이 그대로인 상태는 그 가드도 못 본다(리뷰 M2 실측).
- `kst_day` 의 끝 `Z` 처리는 3.11 미만에서만 발화한다 — 이 샌드박스(3.11)에선 그 갈래를 재지 못했고 운영 인터프리터의 판도 재지 않았다.
- ingest 순서는 **원 게시 시각**이 맞다는 전제 위에 있다 — 재게시 글(#411)은 원래 채널의 시각으로 정렬된다. 시각이 같은 서로 다른 글(같은 초)은 inbox 순서를 따른다.


## #433 — KIS 수급 4종: 공식 샘플 필드 · 날짜로 가르는 잠정 · 금액 단위 · 단일 수집 함수 · 시장 분류 코드 · 일일 실측 감사 (`tests/test_kis_flow_20261004.py` 112 · 2026-10-04 · 체크포인트 뒤 독립 리뷰 · 델타 리뷰 반영)

'KIS 를 켤지는 사용자 결정' 으로 보고하려다 재 보니 전제가 틀렸다 — 같은 네 메서드를 분석 파이프라인(`agent_utils`)이 이미 게이트 없이 부르고 있었고, 그 메서드들이 KIS 공식 샘플(github.com/koreainvestment/open-trading-api `examples_llm/domestic_stock/*/chk_*.py` COLUMN_MAPPING)과 **다른 필드 이름**을 읽고 있었다. 체크포인트(수급 캐시 판 2) 뒤 독립 리뷰가 다시 셋을 뒤집었다 — 분석의 다른 두 자리는 `KisClient` 에 **없는** `get_price` 를 불러 KIS 폴백이 한 번도 안 돌았고(스캐너가 묶지 않은 체인 `get_kis().x()` 를 못 봤다), '값이 비었거나 0 인 행 = 미제공' 규칙은 거래가 0 인 확정일(정지일·프로그램 매매가 없던 날)을 버려 9거래일 구간을 '5거래일' 이라 불렀고, 금액 단위는 화면에 싣지도 않는 행까지 섞어 쟀다. 수급 캐시 판 3 은 미제공을 **날짜로** 가른다. 그 뒤 델타 리뷰가 다시 열 가지를 잡았다 — 신용·공매도는 빈 행을 '최신' 으로 골라 None 만 든 값을 12시간 구웠고(M1), 하루 끝 뒤 오늘 행이 **아예 없는** 응답을 확정으로 구웠으며(M2), 같은 날짜가 값이 다르게 두 번 오거나 달력상 거래일이 아닌 날짜가 오면 그대로 'N거래일' 에 셌다(M3). 펀더멘털 분석가의 RULE 10 보강은 그 분석가가 **받지도 않는** KIS 수치를 '명시 의무' 로 요구하고 있었고(M4 — `kis_supply` 는 펀더멘털 컨텍스트에서 빠져 있다), 스캐너는 람다·컴프리헨션 안의 묶인 인스턴스 호출을 못 봤다(M5). 감사는 J 의 일시 장애를 '거절' 로 불렀다(H1).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 투자자(FHKST01010900)는 공식 이름으로 읽는다 — 개인 `prsn_*`(옛 `indv_*` 는 응답에 없다) · 기관 세부(`pnsn_*` 등)는 이 TR 에 **없어** 싣지 않는다. 행은 **날짜로** 정렬한다(원천 순서에 기대지 않는다) | ✅ 자동 | `test_investor_reads_official_fields_by_date_and_pends_only_todays_row`(옛 이름에 **다른 값**의 미끼를 둔다 — 옛 이름으로 되돌리면 값이 바뀐다) · `test_missing_official_field_is_reported_once_and_audit_mode_is_silent` |
| **미제공은 날짜로** 가른다(4 TR 공통 `_split_rows`) — 오늘(KST) 행은 KRX 의 그날 마지막 거래 국면(`kr_session.VENUES["KRX"]` 의 `after_close` 시작 = 20:00)이 끝나기 전엔 **잠정**, 끝난 뒤에도 그 지표가 비었거나 0 이면 잠정(원천이 아직 안 채웠는지 정말 0 인지 오늘은 못 가른다), 오늘보다 뒤 날짜도 잠정. **지난 날짜는 확정이고 그날의 0 은 0** 이다 — 판 2 는 거래 0 인 확정일을 버렸다(리뷰 H2 — 판 = 수급 캐시 판). 하루 끝 **정각**(20:00)이면 끝난 것이다. 하루 끝 뒤인데 오늘(거래일) 행이 **아예 없어도** 잠정으로 센다 — 안 세면 그 응답이 12시간 구워져 밤새 어제 값이 '최신' 이다(델타 리뷰 M2 · 달력을 못 쓰면 보수적으로 세고 그렇다고 적는다). **쓰지 않는 행**(`dropped`·`dropped_note`): 지난 날짜가 값이 다르게 두 번 온 날(같은 값이면 하나로 — 오늘이면 잠정) · 달력상 거래일이 아닌 날(M3 · 달력을 못 쓰면 대조를 건너뛴다). 잠정·쓰지 않은 행은 수와 사유를 화면·프롬프트가 적는다. 값이 통째로 빈 행은 '최신' 을 고를 때 건너뛰고 `blank` 로 센다 — 신용·공매도도 같다(M1). 신용잔고는 **저량**이라 최신부터 0 이 셋 이하로 이어지고 그 뒤에 잔고가 있으면 그 0 을 자리표시로 보고 쓰지 않는다(넷 이상이면 진짜 0 · 처음부터 0 이면 0 — 원천이 지난 날을 0 으로 채우는지는 재지 않은 방어 규칙). 공매도 수량은 흐름이라 0 은 0 | ✅ 자동 | `test_zero_trade_confirmed_day_counts_as_zero_not_as_missing` · `test_todays_row_after_day_end_is_used_when_it_has_trades` · `test_day_end_comes_from_kr_session_single_source` · `test_future_dated_row_is_pending` · `test_blank_rows_are_skipped_for_latest_and_counted` · `test_credit_and_short_skip_todays_placeholder_row` · `test_program_partial_today_is_pending_and_latest_is_by_date` · `test_program_zero_day_counts_and_empty_cells_refuse_the_window` · `test_absent_today_row_after_day_end_is_pending` · `test_day_end_boundary_is_inclusive_at_twenty`(19:59·20:00) · `test_duplicate_dates_collapse_or_are_dropped` · `test_non_session_row_is_dropped_and_kept_without_a_calendar` · `test_credit_short_blank_rows_are_skipped_and_why_empty_names_the_case` · `test_credit_zero_balance_head_is_a_placeholder_up_to_three_days`(경계 3·4) |
| `latest` = 가장 최근 값이 있는 확정일 하루(수량 주·금액 원) · `window` = 그날부터 확정 5행의 금액 합 — 한 칸이라도 비면 합을 만들지 않고 이유를 말한다(#99). 확정 행 사이에 **XKRX 거래일이 빠지면**(`market_calendar.sessions_between`) 합을 거부하고 빠진 날을 적는다 — 사유는 '원천 누락이거나 달력이 모르는 휴장일' 로 중립이다(달력이 임시 휴장을 늦게 알 수 있다, 델타 리뷰 L7). `sessions_between` 은 빈 리스트(거래일이 정말 없음)와 None(잴 수 없음)을 가른다 — 뒤집힌 구간도 빈 리스트다. 창 라벨은 달력이 빈틈 없음을 확인했을 때만 'N거래일', 달력이 없으면 '최근 N개 영업일 행'(재지 않은 것을 주장하지 않는다, #165) | ✅ 자동 | `test_window_refuses_a_partial_sum` · `test_window_refuses_when_the_source_skips_a_trading_day` · `test_window_label_without_a_calendar_does_not_claim_trading_days` · `test_sessions_between_contract` |
| 금액 단위는 **응답 자체의 항등식**으로 잰다(`_calibrate_unit` — 총 매수·매도 수량×종가 ≈ 대금×단위, 후보 ×1·×1천·×1만·×100만·×1억, 비가 0.5~2배 창 · 표본 3분의 2 합의). 표본은 **화면에 싣는 행**(최신일부터 창 5행)만이고(`_unit_for`), 행마다 그 행 표본의 **중앙** 비로 대조해(한 칸만 어긋난 행을 통째로 버리지 않는다) 고른 단위와 맞지 않는 행이 있으면 그 행이 최신일이면 그날 금액을, 창 안이면 창 합을 싣지 않는다(리뷰 M2 · 투자자·프로그램 둘 다). 못 재면 금액은 None 이고 사유를 화면·프롬프트가 적는다(지어내지 않는다) — 옛 판은 만원이라 가정했고 '당일' 칸은 **수량(주)** 을 만원으로 읽어 억원으로 실었다. 0 은 단위가 필요 없다(`_won(0, None) == 0`) | ✅ 자동 | `test_unit_calibration_finds_each_candidate`(후보 5종) · `test_unit_calibration_refuses_rather_than_guesses`(표본 부족·반반·경계 1.9/0.5 받음·2.5/0.4 거절·0/음수/None) · `test_unit_agreement_window_and_two_thirds_are_locked`(합의 창·3분의 2 를 바꾸면 깨지는 픽스처 — 6 개는 단위에, 4 개는 5배에) · `test_unit_is_measured_on_displayed_rows_and_checked_per_row` · `test_unit_unknown_keeps_quantities_and_drops_amounts` · `test_zero_amount_needs_no_unit` · `test_unit_per_row_check_uses_the_median_not_the_minimum` · `test_program_latest_amount_is_withheld_when_its_row_disagrees` |
| 신용(FHPST04760000): 대주 잔고 = `whol_stln_rmnd_stcn`(옛 `stln_rmnd_qty` 는 없다) · 최신 **확정** `deal_date` · 결제일자는 공식 [필수]라 **오늘(KST) 먼저, 행이 없으면 빈 값** · 공매도(FHPST04830000): `output2` 의 최신 확정 영업일 · 프로그램: **일별 TR(FHPPG04650201)** 의 전체 합계 순매수(옛 판은 체결 TR 에 공식 목록에 없는 `pgtr_*` 로 차익·비차익을 읽었다 — 이 TR 은 그 구분이 없다) · `output` 이 dict 하나로 와도 행으로 읽고 8자리 숫자가 아닌 날짜는 버린다 | ✅ 자동 | `test_credit_reads_official_names_and_latest_confirmed_deal_date` · `test_credit_tries_today_first_then_blank`(시계 고정) · `test_short_sale_reads_output2_latest` · `test_program_daily_reads_whole_sum_and_no_arbitrage_split` · `test_rows_of_accepts_a_single_dict_and_dated_drops_bad_dates` · `test_each_method_calls_the_official_tr` |
| 실패는 **이름으로** 남는다(`_get_ex` → `kind`·`status`·`msg`: http4xx·http5xx·timeout·network·json·rt_cd) — 감사가 404 를 '주소 없음' 으로 부른다(리뷰 M5). HTTP 오류 본문의 업무 코드·메시지(`msg_cd`·`msg1`, 120자)를 사유에 싣는다 — 5xx 로 온 업무 오류가 '원천 장애' 와 같은 모양이 되지 않게(델타 리뷰 L3 · KIS 가 업무 오류를 5xx 로 주는지는 재지 않았다). 토큰 발급 실패는 60초 동안 다시 묻지 않는다(종목마다 토큰 POST 를 반복하지 않게) | ✅ 자동 | `test_get_ex_names_the_failure` · `test_get_ex_names_transport_failures` · `test_token_failure_is_not_retried_within_the_cooldown` · `test_http_error_message_carries_the_business_code` |
| 시장 분류 코드는 코스닥도 **J** — 공식 샘플은 TR 마다 이 칸을 다르게 적는다(투자자 `J:KRX, NX:NXT` · 신용·공매도 `J: 주식` · 프로그램 `J:KRX,NX:NXT,UN:통합`). 샘플 전체에서 이 칸의 `Q` 는 등락률 순위 TR 에서 **ETF** 를 뜻할 뿐이고, 코스피/코스닥 구분(K/Q)은 다른 칸(`fid_mrkt_cls_code`)이다 — 옛 판은 이 칸에 `Q` 를 보냈다 | ✅ 자동 · 원천이 J 를 받는지는 감사 ⑤ | `test_market_code_is_J_for_kosdaq_too` |
| 수급 캐시(4종 공통)는 **판이 이름에 있고**(`{prefix}_v3_{code}.json` — 옛 파일을 읽지 않는다, #21b) 판이 맞아야 쓰며, 12시간 · 잠정이 있던 응답 1시간 · 확정 행이 없던 답(`none`) 30분만 믿고, **가장 최근 KRX 하루 끝 이전에 쓴 파일은 버린다**(장 마감 뒤 채워진 값을 밤까지 못 보지 않게). 시각은 전부 주입 시계(`_now_kst`)로 잰다. 전송 실패는 굽지 않는다. 48시간 넘은 수급 파일(옛 이름 포함)은 프로세스당 한 번 지운다 | ✅ 자동(4종 파라미터화) | `test_flow_cache_rules_hold_for_all_four` · `test_pending_cache_lives_one_hour_and_none_thirty_minutes` · `test_flow_cache_purges_two_day_old_flow_files_once` |
| 원천 장애가 수집을 붙잡지 않는다 — TR 마다 차단기(전송 실패 http5xx·timeout·network 만 셈 · 2회면 300초 열림 · 성공하면 닫힘 · 4xx·rt_cd 는 안 셈) · 수집 한 번의 예산 25초(TR **사이**에서 재는 소프트 예산 — 넘으면 나머지는 묻지 않고 그렇다고 적는다. 한 TR 은 10초 타임아웃까지 걸릴 수 있어 최악은 ~35초) | ✅ 자동 | `test_breaker_opens_after_two_transport_failures_and_closes_on_success` · `test_collect_budget_skips_the_rest_and_says_so` |
| 수급 탭(`dashboard`)과 스냅샷(`stock_snapshot`)은 **같은 함수** `collect_kis_flow` 를 쓴다 — 옛 두 사본이 둘 다 `KisClient` 에 없는 `_ready()` 를 불러 AttributeError 가 DEBUG 에 삼켜졌다(KIS 칸이 한 번도 안 채워짐). 키가 없으면 호출 0 · 네 칸 모두 사유(`kis_why`) · 한 조회의 실패가 나머지를 지우지 않고 그 칸의 사유를 남긴다(#315) · 저장분에 pykrx 추세만 있어도(현재 판 KIS 값이 없으면) 다시 받는다(리뷰 L2) | ✅ 자동(두 호출부 E2E) | `test_collect_without_keys_says_why_and_asks_nothing` · `test_collect_isolates_one_failure_and_records_why` · `test_snapshot_enrich_fills_kis_flow`(`_enrich_kr` 를 그대로 태운다) · `test_detail_enrichment_fills_kis_flow_even_when_stored_flow_has_only_trends` · `test_detail_enrichment_does_not_refetch_present_kis_or_pykrx_trends`(수집 함수를 직접 잰다 — 캐시가 원천 호출을 가려 호출 수로는 안 보인다 · pykrx 추세는 수급 칸이 아예 없을 때만) · `test_no_call_site_reaches_for_a_missing_ready_method` |
| 화면은 판이 맞는 것만 그리고 **파서가 만든 숫자 그대로** 적는다(`fmt_eok` 소수 둘째 자리 — 프롬프트와 같은 함수 · 반올림해 0 이 되는 금액은 색을 칠하지 않는다) · 날짜·단위를 적는다(`{날짜} 수량` · `{날짜} 금액` · `{창 라벨} 누적 from~to` · 억) · 기관 세부·차익/비차익·'대차잔고' 칸은 없다(대주잔고로) · 금액 단위를 못 재면 그 사유 · 프로그램은 금액이 없으면 수량 행과 사유 · 확정 전인 날·쓰지 않은 행·빈 행·창 합 거부 사유(투자자·프로그램·신용·공매도 각자) · 금액 단위 사유는 금액 칸이 **하나라도 빌 때만**(0 은 단위 없이도 0 이라 그린다 — 정지 종목의 0.00억 옆에 '싣지 않았다' 를 적으면 모순, 델타 리뷰 L4) · 수량 0 은 '0주' 로 부호·색 없이(L5) · 신용·공매도 행은 **자기** 기준일 · KIS 칸이 빈 이유(`kis_why`, 수집 시점 · HTML escape) · 옛 모양은 그리지 않는다 | ✅ 자동 | `test_flow_pane_values_are_locked_to_the_parsed_numbers` · `test_flow_pane_does_not_color_amounts_that_round_to_zero` · `test_flow_pane_skips_old_shapes` · `test_flow_pane_says_why_amounts_are_missing` · `test_flow_pane_says_why_kis_cells_are_empty` · `test_flow_pane_program_without_unit_shows_quantity_and_why` · `test_zero_quantity_is_unsigned_and_uncolored` · `test_unit_note_appears_only_when_an_amount_is_missing`(화면·프롬프트) · `test_flow_pane_notes_blank_pending_dropped_and_window`(프로그램 각주는 프로그램 절만 그려 잰다) · `test_flow_pane_credit_and_short_rows_show_their_own_dates` · `test_flow_pane_escapes_the_kis_why_reason` |
| 분석 프롬프트 블록(`format_kis_block`)은 줄마다 기준일 · 창 라벨을 그대로 · RULE 10 경계를 **원 단위**(100억 = 1e10원)로 · 합을 안 만든 이유·확정 전인 날·쓰지 않은 행을 적는다(투자자·프로그램·신용) · RULE 10 noise 는 ±100억 **미만**(정확히 100억은 인용 가능 · 개인 떠받침은 정확히 ±100억에서 선다) · 옛 모양은 싣지 않는다 · 프로그램은 '전체 합계 — 차익·비차익 구분 없음' · 가이드(`KIS_INTERP_GUIDE`)는 데이터가 받쳐 주지 못하는 주장을 하지 않는다(옛 '한도소진율 fetch 완료' · 연기금·투신·비차익 규칙 삭제) | ✅ 자동 | `test_prompt_block_dates_units_and_rule10_in_won` · `test_prompt_block_uses_the_window_label_and_says_why_a_sum_is_missing` · `test_prompt_block_retail_support_pattern` · `test_prompt_block_without_unit_says_so` · `test_prompt_block_program_without_unit_says_so` · `test_prompt_block_skips_old_shapes` · `test_prompt_block_program_credit_short` · `test_guide_makes_no_claims_the_data_cannot_back` · `test_rule10_noise_boundary_is_exactly_100_eok` · `test_prompt_block_program_pending_and_dropped_lines` |
| 분석가 프롬프트의 RULE 10 보강은 **어느 블록이 실제로 찍는 수치만**, 그리고 **그 분석가에게 실제로 가는 블록의 수치만** 요구한다 — 줄마다 그 수치를 찍는 블록을 대응 표(`_RULE10_SOURCES`, **닫힌 세계**: 표에 없는 머리의 새 줄은 실패)로 못박고, 라벨은 공식 필드 픽스처를 파서·포매터에 통째로 태운 **실제 출력의 한 줄**에서 찾으며, 그 블록의 섹션(`_RULE10_SECTIONS`)이 그 분석가에게 주입되는지 **제품 라우팅**(`agent_utils._section_allowed`)으로 잰다. 2026-10-04 델타 리뷰 M4: 펀더멘털 프롬프트의 KIS 규칙 넷(외인 5거래일 · 신용잔고율 · 공매도 비율 · 개인 떠받침)은 `kis_supply` 가 펀더멘털 컨텍스트에서 빠져 있어(`_ANALYST_CONTEXT_EXCLUDE`) 한 번도 데이터를 본 적이 없었고, 받지 않은 수치로 '수급 이상 없음' 한 줄을 늘 쓰게 만들었다 — 넷은 그 블록의 해석 가이드(`KIS_INTERP_GUIDE`)와 함께 시장 분석가·매니저·트레이더·PM 에게 가므로 펀더멘털에선 뺐고, 남은 규칙은 SEIBro 한도소진율과 '주입된 블록에 없는 수치를 쓰지 말 것' · '수급 방향을 판단하거나 수급 이상 없음이라고 쓰지 말 것' 이다. 그 절이 하는 **배선 주장**(이 분석가에겐 KIS·KRX 수급 블록이 안 가고, 시장 분석가와 analyst_id 없는 호출자에게 간다 · 옮긴 넷이 가이드에 있다)도 제품 라우팅과 가이드 문구로 잰다 — 라우팅이 바뀌면 프롬프트가 거짓말을 하게 된다. 같은 병의 형제: 분석가 공통 지시와 펀더멘털 프롬프트의 '5거래일 지배 변수 후보 (c) 단기 수급' 은 **그 수치가 그 프롬프트의 블록에 실렸을 때만** 고를 수 있다(펀더멘털·뉴스·감정 분석가는 거래소·KIS 수급 블록을 받지 않는다 — 분석가 패키지 전수 AST) | ✅ 자동 | `test_rule10_kis_rules_cite_only_numbers_some_block_prints`(문단은 AST 상수에서 읽는다 — 인접 문자열 리터럴이 상수 하나로 합쳐진다 · 추출 0줄이면 실패 · 주입 블록은 제품 라우팅으로) · `test_rule10_contract_fires`(표 밖 줄 · 블록이 라벨을 안 찍음 · 낱말이 다른 줄에 흩어짐 · **그 분석가에게 안 가는 블록** · 정상 줄 통과) · `test_rule10_prompt_routing_claims_are_true` · `test_short_term_flow_candidate_is_conditional_on_injected_numbers`(후보 목록 3곳 전부 · 0곳이면 실패) |
| 실제 응답 모양은 매일 운영에서 잰다 — `bot.scripts.kis_flow_audit`(daily, 감사 판 3): 4 TR 의 응답·기대 필드·금액 단위·최신 확정일 · **순매수 = 매수 − 매도** 대조(다른 뜻의 필드를 잡으면 깨진다) · 신용 결제일자 오늘/빈값(한쪽만 실패하면 정보 줄, 둘 다면 두 사유를 **그 한 줄에**) · 코스닥 J·Q — **거절**(rt_cd·4xx)이거나 원천이 **답했는데** J 로는 현재가가 빈 때(rt_cd 0 · `empty` — 그 코드로 값이 안 나온다는 관측이다. 옛 판은 이걸 '원천이 답하지 않음 — ok' 로 적고 보류했다)만 ❌ 이고 타임아웃·5xx·토큰으로 J 를 못 잰 날은 ⚠️ 판정 보류(델타 리뷰 H1 — Q 가 우연히 받아진 날 '`_mkt_div` 를 되돌려라' 를 처방하면 현재가·실시간·분봉·일봉까지 같이 되돌린다) · 404 는 '주소 없음' · 최신 확정일이 마지막으로 끝난 거래일보다 **10거래일 이상** 뒤면 ❌(✅ 줄에도 몇 거래일 전인지 싣는다, L8) · 신용 두 시도는 제품이 실제로 쓰는 응답(파서가 값을 만든 첫 응답)의 결함만 ❌ 로 남긴다(L1) · 순 = 매수 − 매도 대조는 **확정 행** 최근 5행 전부 · 금액은 0.1% 까지 · 표본이 1개면 ⚠️(판정 보류). 요청은 **제품의 빌더**(`flow_request`·`FLOW_TRS`)로 만들고 판정은 제품 파서를 `warn=False` 로(제품의 경고 예산을 쓰지 않는다) · 수급 캐시·차단기를 거치지 않는다(지금 원천을 잰다) · 판정 줄마다 **종목과 축**이 붙고 정보 줄은 `   · ` 로 시작해 결산이 섹션 제목으로 오인하지 않는다(리뷰 M4) · 전송 실패가 2회 연속이면 남은 조회를 건너뛰고 몇 개를, **어느 조회부터** 실패해 건너뛰었는지 별도 절(`── 원천 장애`)의 ❌ 한 줄로 말한다(결산이 마지막 종목 절에 붙이지 않게, L2) | ✅ 자동 | `test_audit_tr_verdict_branches` · `test_audit_net_identity_catches_a_field_that_means_something_else` · `test_audit_credit_verdict_single_and_double_failure` · `test_audit_market_code_verdict` · `test_audit_why_names_a_404` · `test_audit_main_reports_missing_keys` · `test_audit_main_end_to_end`(캐시 무변경 · J 거절이면 rc 1 · 호출 12회) · `test_audit_does_not_spend_the_products_warning_budget` · `test_audit_uses_the_product_request_builder` · `test_audit_findings_carry_the_ticker_and_the_right_axis` · `test_audit_stops_after_consecutive_transport_failures`(성공이 연속 계수를 지운다) · `test_audit_is_registered_daily` · `test_audit_credit_verdict_keeps_the_defect_of_the_response_the_product_uses` · `test_audit_market_code_does_not_call_a_transient_j_failure_a_rejection`(6 갈래) · `test_audit_flags_a_stale_latest_date_from_ten_sessions`(경계 9·10) · `test_audit_thin_sample_with_exactly_one_is_a_hold` · `test_audit_net_identity_skips_todays_pending_row_and_checks_older_rows` |
| 레포 클래스의 인스턴스에서 **그 클래스에 없는 메서드**를 부르는 자리 0개 — 레포 전수 AST(같은 함수의 `x = Cls()`·반환 주석이 레포 클래스인 공장 · 기반 클래스 포함 · `self.x` 속성 포함 · 그 함수 안의 **람다·컴프리헨션·중첩 함수까지** — 분석 경로 KIS 선조회가 `_kis = get_kis()` 뒤 `lambda: _kis.get_x(t)` 모양이다, 델타 리뷰 M5 · 안쪽에서 같은 이름이 다시 묶이면(인자·대입·컴프리헨션 대상·중첩 def·class 이름·안쪽 함수의 `global` 선언·match 포착) 판정하지 않는다 · 중첩 **클래스** 본문엔 들어가지 않으므로 그 안의 묶임(메서드 인자 등)이 바깥 판정을 가리지도 않는다) + **묶지 않은 체인**(`get_kis().x()` · `Cls().x()` · `모듈.공장().x()` · 별칭·`import … as`·지역 import · 람다·컴프리헨션 · 스코프 사슬: 인자·대입·중첩 정의·컴프리헨션 대상·match 포착이 가리면 판정하지 않고, 클래스 본문의 이름은 메서드를 가리지 않는다) | ✅ 자동 | `test_no_calls_to_methods_missing_on_repo_class_instances`(고치기 전 트리에서 `kis._ready()` 두 곳을, 판 2 트리에서 `get_kis().get_price()` 두 곳을 잡음) · `test_missing_method_scanner_fires_and_spares`(발화 16 — 람다·컴프리헨션·중첩 def 안의 묶인 인스턴스 3 · 중첩 클래스 곁의 바깥 호출 1(그 메서드 인자가 가리지 않는다) 포함 · 상속·속성 callable·`__getattr__`·루프 재바인딩·지역 import·가림 5종(인자·대입·중첩 정의·컴프리헨션 대상·match 포착)·안쪽 재바인딩 10종(람다 인자·컴프리헨션 대상·중첩 def 인자·중첩 대입·같은 이름 def·class·nonlocal 대입·안쪽 `global` 선언·match 포착 셋 `as`·`*`·`**`)·모르는 내장은 면제 · 리뷰의 뮤테이션 `get_short_salez`(agent_utils 람다 안)를 잡는 것을 확인) |

뮤테이션(녹색 백업 + md5 복원 · 베이스라인 green 먼저 · 겨냥한 테스트 이름 확인): 판 2 의 32종 + RULE 10 대응 6종에 이어, 판 3 은 실제 변형 **74종 전부** 잡혔다(그 밖에 하네스 자기검사 1종 — 일부러 없는 앵커라 '건너뜀' 이 기대값). 첫 실행에서 셋이 살아남았다: 단위 합의 창을 넓히는 변형(M06 — 픽스처의 중앙값이 후보에 안 떨어져 창 밖 표본이 없었다 → 6 개는 단위에, 4 개는 5배에) · 키 없을 때 사유를 지우는 변형(N24 — `{} or X` 라 no-op 이었다, 변형부터 고쳤다) · 감사의 연속 실패 계수 초기화를 지우는 변형(N39 — 픽스처가 연속 2회에 닿지 못했다 → 투자자 실패 → 신용 오늘 성공 → 신용 빈값 실패로 5회 호출). 독립 리뷰가 판 2 에서 살려 둔 16종(M06·M07b·M13·M14·M49·M53·M23·M32·M37·M38·M42·M43·M45·M46·M50·M51)은 전부 판 3 의 픽스처에서 잡힌다. 델타 리뷰 반영분은 64종을 돌렸다 — 델타 리뷰가 살려 보낸 20종(K01 하루 끝 정각 · K09 단위 대조를 중앙 비 대신 첫 표본 · K11 창 단위 · K31 판 검사 · K36 noise 경계 · K52 프롬프트 잠정 줄 · D02 0주 색 · D03 빈 행 사유 · D04·D05 프로그램 잠정·창 사유 · D06·D07 신용·공매도 기준일 · D08 사유 escape · D11 pykrx 게이트 · A01 단위 표본 하나 · A02 확정 행만 항등식 대조 · A03 대조 행 수 · A04 신용 두 시도 모두 실패 · A07 항등식 허용 오차 · C01 빈 구간 달력), 이번 라운드 제품 수정 되돌리기 34종(하루 끝 뒤 오늘 행 부재 셋 · 같은 날 두 행·비거래일 넷 · 신용 빈 행·0 자리표시 다섯 · 빈 행 사유 둘 · HTTP 본문 업무 코드 둘 · 0주 · 단위 각주 둘 · 쓰지 않은 행·빈 행 표시 일곱 · 감사 정체 판정 넷 · J 일시 장애 · 신용 강등 · 원천 장애 절 둘), M4 일곱(펀더멘털에 KIS 규칙 되돌리기 · 섹션 라우팅 셋 · 가이드 기준 · '(c)' 조건 · '수급 이상 없음' 금지) · M5 셋(람다·컴프리헨션 안 · 안쪽 재바인딩 · 중첩 클래스 본문). 첫 실행에서 62종이 잡히고 둘이 살아남았다 — 프로그램 절의 '쓰지 않은 행' 각주를 지우는 변형(DR7 — 그 각주를 단언하는 테스트가 없었다 → 프로그램만 그린 절에 일요일 행을 넣어 잰다) · 스캐너가 중첩 클래스 본문까지 내려가게 하는 변형(M5c — 그걸로 결과가 바뀌는 픽스처가 없었다 → 그 메서드 인자가 바깥 판정을 가리지 않는 발화 픽스처). 둘을 고치다 지난 라운드에 '중복' 으로 잘못 지운 `global` 규칙(안쪽 함수의 `global` 은 모듈 이름을 가리켜, 대입 없이 읽기만 해도 바깥 묶임으로 판정하면 오탐이다 — 실수 #434)을 되살리고 match 포착 규칙을 더해 그 변형 6종(G1 · P1a·P1b·P2 포착 세 모양 · P3·P4 두 스캐너의 호출 자리)을 넣었고, 마지막 전수 실행에서 **70종 전부** 겨냥한 테스트에서 잡혔다. 그 뒤 배포전 셀프리뷰가 감사 ⑤ 의 결함 하나를 더 찾았다 — 원천이 답했는데(rt_cd 0) J 로는 현재가가 빈 응답을 '원천이 답하지 않음 — ok' 로 적고 판정을 보류했다(`_get_ex` 는 성공이면 사유가 비어 `why_of` 가 kind 이름 `ok` 를 돌려준다). 판정 함수가 그 응답을 관측(`empty`)으로 정규화하게 고치고, 되돌리기 3종(E1 `empty` 를 거절 갈래에서 빼기 · E2 J 정규화 · E3 Q 정규화)과 같은 파일을 겨눈 13종(A01·A02·A03·A04·A07 · L8a~d · H1a · L1a · L2a·L2b)을 다시 돌려 **16종 전부** 겨냥한 테스트에서 잡혔다 — 합계 73종.

**이 검사들이 못 보는 축**(#274):
- 픽스처의 **값은 합성**이다 — 실제 응답의 행 수·순서·금액 단위·당일 행 모양은 개발 샌드박스에서 KIS 에 닿지 못해 재지 않았다. 그래서 단위를 가정하지 않고 응답마다 재며, 실제 모양은 `kis_flow_audit` 가 운영에서 매일 잰다. 단 감사는 **08:00(장 전)** 에 돌아 오늘 행을 볼 수 없다 — 잠정 판정(20:00 경계)이 실물에서 맞는지는 **어느 코드도 재지 않는다**(20:00 뒤에 감사를 수동으로 돌려야 보인다).
- 감사는 **이상이 없으면 결산에 아무것도 안 올린다**(✅·정보 줄은 결산 밖) — 조용한 결산은 '전부 통과' 와 '감사가 안 돌았다' 를 못 가른다(감사 등록은 `test_audit_is_registered_daily` 가 지키고, 돌았는지는 sweep 원문의 배너가 말한다).
- 필드 이름의 근거는 공식 샘플의 COLUMN_MAPPING 이다 — 샘플과 실제 응답이 다르면 감사의 '기대한 필드가 없습니다' ❌ 가 그날 알린다.
- 금액 단위는 **화면에 싣는 행**에서만 잰다 — 그보다 옛 행의 단위가 다르면 안 보인다(그 행은 화면에 안 실리니 해가 없다는 판단이다).
- XKRX 달력은 `exchange_calendars` 의 것이다 — 임시 휴장일을 달력이 늦게 알면(실측: 2026-06-03 지방선거일을 거래일로 본다) 그날을 '빠진 거래일' 로 보아 창 합을 거부한다(틀린 합 대신 빈칸 쪽으로 틀린다 — 그래서 사유 문구는 '원천 누락이거나 달력이 모르는 휴장일' 로 중립이다). 거꾸로 달력이 거래일을 휴장으로 알면 그날 행을 '쓰지 않은 행' 으로 버린다.
- 신용잔고 0 자리표시 규칙(셋 이하)은 **방어 규칙**이다 — 원천이 지난 날을 0 으로 채워 주는지는 재지 않았다. 신용 불가 종목이 막 잔고 0 으로 바뀐 첫 사흘은 직전 잔고로 보인다(그 사실을 '쓰지 않은 행' 이 적는다).
- 시장 코드 J 는 수급 4종만이 아니라 같은 `_mkt_div` 를 쓰는 **현재가·실시간·분봉·일봉** 조회에도 적용된다 — 원천이 코스닥에 J 를 받는지는 감사 ⑤ 의 첫 실행이 답한다(공식 샘플엔 Q 가 어디에도 없고, 2026-06-13 랭킹 TR 실측은 J 가 코스닥을 포함함을 보였다 — 수급 TR 에서 잰 것은 아니다).
- 전수 가드는 **같은 함수 안에서 만든 인스턴스**(그 안의 람다·컴프리헨션·중첩 함수 포함)와 **반환 주석이 있는 공장의 체인**만 본다 — 인자로 받은 인스턴스·속성/컨테이너에 담긴 인스턴스·반환 주석이 없는 공장 · 중첩 **클래스**의 메서드가 바깥 인스턴스를 부르는 모양 · 안쪽에서 같은 이름을 다시 묶은 함수의 바깥 호출(그 이름을 통째로 판정하지 않는다)은 판정하지 않는다(오탐 없음을 골랐다). 오탐 쪽 예외 하나 — 3.12 의 `type` 별칭·타입 매개변수는 묶임으로 세지 않는다(이 레포 인터프리터 3.11 엔 그 문법이 없어 픽스처로 못 잰다, #291).
- RULE 10 대응 표는 **펀더멘털 프롬프트의 RULE 10 보강 문단**만 본다 — 다른 분석가·PM 프롬프트의 문구와 `KIS_INTERP_GUIDE` 의 줄은 대응 표 밖이다(가이드는 위 금지 목록·배선 주장 테스트가 따로 본다). '그 블록이 그 라벨을 찍고 그 분석가에게 간다' 까지 잰다 — LLM 이 그 규칙을 실제로 따르는지는 안 잰다. '(c) 단기 수급' 조건은 문구가 있는지까지다(분석가가 수치 없이 (c) 를 고르지 않는지는 LLM 출력을 봐야 안다).
- 시장 분석가는 KRX(pykrx) 블록과 KIS 블록을 **둘 다** 받는다 — 같은 외인·기관·개인 순매수가 두 원천에서 다른 기준일·창으로 실릴 수 있고, 어느 쪽을 인용해야 하는지는 각 블록의 기준일 표기에 맡긴다(두 블록의 일치는 재지 않는다).

## #435 — 배포 drift 배너: 유예는 '놓친 첫 변경 뒤 지난 시간' · 범위는 재시작 조건과 같게 · 문구는 두 간격을 따로 (`tests/test_regression.py::TestDeployDriftIsVisible20260912` +14 · `tests/test_restart_closure_20260928.py` +1 · 옛 2건 다시 씀 · 계약 3건 확장 · 2026-10-05)

사용자 "재시작됐어. 타이밍 문제야." — #1318 배포 직후 메인 대시보드에 '이 프로세스는 옛 코드입니다 — `bot/` 소스가 4시간 전에 갱신됐는데…' 가 떴고, 대시보드는 곧 `auto-update.sh` 가 스스로 재시작했다. 유예(180초)를 `소스 mtime − 프로세스 시작` 으로 재고 있어, 배포 창(git reset 뒤 stock-bot 정지를 기다리는 동안 대시보드는 **지난 배포**의 프로세스)에서 그 값은 몇 시간이 되어 유예를 늘 넘었다. 옛 테스트도 '프로세스가 소스 변경 직전에 떴다' 는 실제 흐름에 없는 순서를 픽스처로 썼다. 옛 코드에서 재현 픽스처는 `stale=True` 와 정확히 그 문구를 냈다(실측).

배포 전 독립 리뷰가 그 고침의 다음 층을 잡았다(Blocking·High 없음): 기준점을 **가장 최근** 변경으로 잡아 20분 안쪽으로 이어지는 배포마다 유예가 다시 시작됐고(base 커밋 기준 연속 쌍 285 중 91 이 20분 미만 — 배포는 도는 동안 들어온 커밋을 한 번에 실으므로 실제 배포 쌍은 그보다 적다. 재시작이 계속 실패하면 최장 약 97분 침묵), 측정 범위는 `bot/` 최상위뿐이라 `trade`·`TradingAgents`·`bot/scripts` 만 바뀐 배포의 재시작 실패는 끝내 못 잡았으며(선재 결함), 창 상한 테스트는 숫자만 읽는 근사라 실제 상한을 늘려도 통과했다. 그 반영분에 대한 델타 리뷰(역시 Blocking·High 없음)는 고침 자체가 아니라 **그 고침을 지키는 테스트의 사각**을 잡았다 — 첫 놓친 변경이 스캔 순서·알파벳 순서 모두 첫째인 `bot/a.py` 라 정렬·범위·시차 변형이 다 통과했고, 기본 루트가 어디로 돌아가도 아무 테스트도 몰랐다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 유예는 이 프로세스가 **놓친 첫 변경**(시작보다 1초 넘게 새 mtime 중 가장 이른 것) 뒤 지난 시간으로 잰다 — 배포 창 안의 옛 코드는 `pending`(침묵, 처방 없음), 창이 지나도 재시작이 안 됐을 때만 `stale`(배너·재시작 처방) · 신선하면 둘 다 거짓 | ✅ 자동 | `test_deploy_window_is_not_reported_as_stale_20261005`(재현) · `test_deploy_order_grace_does_not_become_an_always_on_badge`(옛 계약을 다시 씀) |
| 20분 안쪽으로 이어지는 배포가 유예를 다시 시작하지 않는다 — 놓친 첫 변경을 스캔 순서·알파벳 순서로 **뒤**인 `trade/` 에, 둘째를 `bot/` 에 두고 시차를 90분으로(시간 단위로 뭉개지지 않게): 첫 배포 21분 뒤면 둘째 배포가 6분 전이어도 `stale`·기준점 `trade/k.py`·'90분 먼저 시작' · 19분 뒤면 아직 `pending` · 임시 레포 루트로 **진짜 스캔** | ✅ 자동 | `test_burst_deploys_do_not_restart_the_grace_20261005`(재현 — 옛 코드는 `pending`) |
| 기준점도 절단 여유를 지킨다 — 시작 0.5초 뒤 mtime 은 놓친 변경이 아니다 | ✅ 자동 | `test_anchor_ignores_changes_within_the_truncation_slack_20261005` |
| 재는 범위 = 자동 배포가 대시보드를 다시 띄우는 조건(`auto-update.sh` CODE_CHANGED)의 .py 갈래 — `bot`·`bot/scripts`·`trade` 바로 아래와 `TradingAgents/tradingagents` 하위 · 조건 밖 디렉터리·`__pycache__` 는 세지 않는다 · 가운데 디렉터리가 없어도 뒤 디렉터리를 본다 · 조건 안이라도 배포가 아닌 쓰기가 바꾸는 갈래(`SCAN_EXCLUDED` — 데이터 `trade/data/` · 봇이 실행 중에 테마 모듈을 쓰는 `bot/screener_themes/`)는 넣지 않고 그 목록의 크기를 단언한다 · **기본 인자**로 잰 스캔이 정규식과 git 목록에서 파생한 집합과 같다(누가 정규식에 디렉터리를 더하면 빨간불) · 기본 루트가 레포 루트이고 실제 레포에서 판정 가능하다 | ✅ 자동 | `test_newest_source_mtime_scans_the_directory_not_a_name_list`(옛 계약을 다시 씀 — 인자가 레포 루트) · `test_default_scan_reads_the_real_repo_20261005` · `test_restart_closure_20260928.py::test_drift_banner_scans_exactly_the_dashboard_restart_condition` |
| 유예 값(20분)은 창의 **경로 상한**(현재 1043초)에서 나온다 — git reset 다음 줄부터 대시보드 재시작 줄까지의 notify 호출 수 × notify 의 curl 상한(`-m`·`--max-time`) + sleep(접미 s/m/h/d·인자 합산) + 두 유닛의 정지 상한(`TimeoutStopSec`·`TimeoutSec`, systemd 시간 단위, 나중 줄이 이긴다, 없으면 90초). 그 합이 유예를 넘으면 빨간불(지금 여유 157초 — 하나가 늘어도 여유 안이면 통과). 상한 없음(`infinity`·0)·못 읽는 값·상한 없는 curl·변수 sleep 은 통과가 아니라 실패 · 창 경계(시작=reset 다음 줄, 끝=대시보드 재시작 줄)는 합성 스크립트로 못박는다 | ✅ 자동 | `test_grace_covers_the_auto_update_restart_window` · `test_window_bound_reads_units_and_counts_calls_20261005`(발화 — 1차 리뷰가 살린 다섯 변형과 유예 1012 가 전부 빨간불) · `test_window_helper_counts_only_inside_the_window_20261005` |
| 문구가 두 간격을 **따로** 적는다 — '`파일` 등 코드가 N 전에 갱신' 은 놓친 첫 변경 뒤 경과, '그보다 M 먼저 시작' 은 그 변경과 시작의 시차 · 유예 문장은 가정('자동 배포라면 재시작이 끝났을 20분이 지났습니다' — VM 직접 편집처럼 배포가 아닌 drift 에 원인을 단정하지 않는다) · 옛 판의 뒤섞인 문구('4시간 전에 갱신')가 다시 나오지 않는다 | ✅ 자동 | `test_note_names_both_intervals_separately_20261005` · `test_burst_deploys_do_not_restart_the_grace_20261005`(파일 이름·시차) · `test_build_api_relays_the_real_verdict_not_a_constant` |
| 1분 미만의 시차는 **초**로 적는다 — 문턱이 시차 1초라 1분 미만도 `stale` 에 닿는데, 분으로 내리면 '그보다 0분 먼저 시작' 이 된다(배포 전 셀프리뷰가 재현) · 1분부터는 종전대로 분 | ✅ 자동 | `test_sub_minute_lag_is_not_written_as_zero_minutes_20261005` |
| btime 정수 초 절단(최대 1초) 안의 어긋남은 옛 코드가 아니다 — 정확히 1초는 절단 안(엄격한 `>`), 1.5초는 넘는다 · 유예도 정확히 20분인 순간은 아직 `pending` | ✅ 자동 | `test_clock_slack_absorbs_btime_truncation` · `test_grace_boundary_is_strict_20261005` |
| 판정 불가(`measurable=False`)는 '신선' 도 '대기 중' 도 아니다 — `stale`·`pending` 둘 다 거짓이고 사유(`why`)를 싣는다: 소스를 못 읽음 · mtime 이 지금보다 **미래**(1초를 넘으면 — 몇 초라도; 옛 판은 `age<0` 이라 유예가 끝날 때까지 '대기 중' 이었다), 스캔 경로에선 **어느 파일인지** 댄다 · 판정 불가 dict 에 `stale` 이 서 있어도 note 가 처방을 지어내지 않는다 | ✅ 자동 | `test_unmeasurable_is_not_reported_as_fresh` · `test_future_mtime_is_unmeasurable_not_pending_20261005` |
| `/api/build` 가 `pending`·`why` 와 **기준점**(`first_new`·`first_path`)·`age_sec`·`grace_sec` 를 싣는다(정수) — `newest` 는 최신 변경이라 pending 이 언제 stale 이 되는지 못 센다 · `pending` 일 때 `stale` 은 거짓이다(배너는 침묵 — 이 칸들은 JSON 을 직접 조회하는 사람에게만 말한다) | ✅ 자동 | `test_build_endpoint_is_routed_and_answers` · `test_build_api_relays_the_real_verdict_not_a_constant` |
| `audit_sweep` CLI 는 자동 재시작 대상이 아니라 유예를 보지 않는다(`run_note`) — 판정 불가는 사유와 함께 · `stale` 이든 `pending` 이든 '이 프로세스가 뜬 N 뒤 `파일` 등 코드가 바뀌었습니다(M 전) — 이 결과의 일부는 바뀌기 전 코드로 만들어졌을 수 있습니다'(감사는 모듈을 실행 중에 하나씩 import 하므로 단정하지 않는다) · 실행 뒤 안 바뀌었으면 침묵 · 판정이 던지면 예외 이름을 댄다 | ✅ 자동 | `test_audit_cli_reports_code_that_changed_mid_run_20261005`(재현 — 옛 코드는 침묵) · `test_run_note_speaks_for_every_branch_20261005` |

뮤테이션: 1차 9종(유예를 다시 `lag` 로 · 절단 여유 제거·확대 · 문구에 `lag` 를 '전에' 로 · 유예 180초 · `pending` 상수 · 서버 `pending` 상수 · 유예 문장 제거 · `age` 를 시차로) **전부** 잡혔다. 1차 리뷰 반영분 29종 중 27종이 겨냥한 테스트에서 잡혔고 생존 2종은 고쳤다(아무도 안 쓰는 주입 인자 `first_new` 삭제 · note 의 판정 불가 가드 고정). 델타 리뷰가 살린 23종(lag 를 최신에서 · 없는 디렉터리에서 스캔 중단 · 기준점 필터가 여유 무시 · 미래 여유 100초 · `run_note` 판정 불가 빈 문자열·사유 생략·괄호를 시차로·pending 만·'일부는' 절 제거 · `first_new` 항상 None · `drift` 스캔을 `bot/` 로 · 기본 루트 `bot/` · 정렬 없이 스캔 순서·알파벳 첫 파일 · 미래 사유 파일 이름 생략 · `main` 예외 경로 침묵 · API `first_new`/`age_sec` 정수 변환 제거·`first_path` 제거 · 창 헬퍼의 창 시작·끝·시간값 첫 토큰만·sleep 첫 인자만)은 테스트를 보강한 뒤 **전부** 잡혔다. API 의 `why` 문자열 변환은 drift 가 늘 문자열을 줘 아무것도 재지 않는 방어라 지웠다(#291). 녹색 백업 + md5 복원.

못 보는 축:
- `trade/data/`·`bot/screener_themes/` 만 바뀐 배포에서 대시보드 재시작이 실패하면 이 배너는 못 잡는다 — 그 둘은 배포가 아닌 쓰기(운영자의 데이터 재생성 · 봇의 테마 모듈 승격)도 바꾸므로 재지 않는다. 운영 코드에서 실행 중에 .py 를 쓰는 곳은 `screener_freetext.promote_to_module` 하나였다(2026-10-05 grep · 델타 리뷰 재확인) — 새로 생기면 그 디렉터리도 빼야 한다.
- deploy/ 가 바뀐 배포의 `install.sh` 와, 재시작 권한이 없을 때의 self-heal(install.sh 가 대시보드를 `try-restart`) 실행 시간은 상한이 없다 — 리뷰 분석으로 self-heal 경로 최악 약 1110초라 여유가 작다. install.sh 가 그 줄에 닿기 전에 20분을 넘기면 배너가 뜬다.
- VM 의 systemd drop-in·`DefaultTimeoutStopSec` 이 90초와 다르면 레포만 읽는 상한 계산이 못 본다. systemd 는 SIGKILL 단계에서도 같은 상한을 다시 기다리는 것으로 아는데 재지 않았다 — D 상태 프로세스가 있으면 봇 정지가 최악 두 배가 될 수 있다.
- VM 에서 직접 고치고 push 하는 경로(LOCAL==REMOTE)는 창이 **첫 편집부터** push·타이머 발화·재시작까지다 — 편집이 20분을 넘기면 그 사이에 재시작 처방이 뜬다(델타 리뷰 시뮬레이션: 5분마다 편집하는 40분 세션에서 첫 편집 20분 뒤부터). 기준점을 놓친 첫 변경으로 잡아 연속 배포를 잡는 대가이고, 그 프로세스가 디스크와 다른 코드를 들고 있는 것은 사실이다.
- mtime 으로 재므로 내용이 같은 재작성도 옛 코드로 센다(예: 문서만 바뀐 배포의 git reset 이 VM 의 로컬 편집을 되돌림 — 그 배포는 대시보드를 재시작하지 않는다).
- 유예 안(놓친 첫 변경 뒤 최대 20분)에는 진짜 실패(재시작 권한 부재 등)도 배너가 침묵한다 — 그 실패는 `auto-update.sh` 의 텔레그램 알림('⚠️ 대시보드 재시작 실패')이 말하지만, `.env` 에 텔레그램 키가 없으면 `notify` 가 조용히 끝나 그 알림도 없다.
- 배포가 봇 활성 확인(3초)에서 실패해 끝나면, 다음 실행은 소스가 이미 최신(LOCAL==REMOTE)이라 봇 시작 시각만 보고 대시보드는 다시 안 본다 — 그 대시보드는 유예 뒤 이 배너가 잡고, 그때 재시작 처방은 정당하다.
- 봇 프로세스 안에서 만드는 일일 결산(`report_text`)에는 이 프로세스 축이 없다 — 봇은 배포마다 무조건 재시작되고 그 실패는 '❌ 배포 실패' 알림이 말한다.
- 이 고침을 싣는 **첫 배포**의 창에서는 아직 옛 프로세스가 옛 판정(180초 유예·`lag` 기준)으로 답하므로 거짓 배너가 한 번 더 뜰 수 있다 — 새 동작은 대시보드가 새 코드로 재시작한 뒤(그다음 배포 창)부터다(#432 와 같은 꼴).


## #436 — 관심종목 ✕ 가 안 먹는다: 가격 갱신이 지운 종목을 되살렸다 · 쓰기 응답을 버렸다 · 못 읽은 목록을 빈 목록으로 접었다 (`tests/test_favorites_refresh_race_20261006.py` 87 · `tests/test_regression.py` 옛 4건 다시 씀 · 별표 하네스 1곳 갱신 · `_load` 스텁 10곳·`get_favorites` 스텁 1곳 `**kw` · 2026-10-06)

사용자 "여기 관심종목을 삭제하고 싶은데 또 갑자기 버튼이 안먹혀...왜 이러는거야?" — SFA 행(219종목, 저장일 2026-10-06, 값이 전부 `—`)의 ✕ 를 hover 한 캡처(캡처의 사실은 마우스가 ✕ 위에 있었다는 데까지 — 클릭이 버튼에 닿았다는 것은 추론). 가격 갱신(`_compute_favorites_with_prices`)은 **시작할 때** 디스크 목록을 읽고 종목마다 바깥 원천을 부른 뒤 **끝날 때** 그 목록을 통째로 `_FAV_CACHE` 에 올린다. 그 사이 ✕ 를 누르면 `_save` 가 캐시를 비우지만(2026-06-16 '휴지통 작동 안 함' 의 fix), 갱신이 끝나며 **삭제 전 목록**을 다시 올려 지운 종목이 캐시 수명(3분)과 다음 갱신 시간 동안 되살아났다. 그 동안 ✕ 는 디스크에 이미 없어 `remove_favorite` 가 False 를 주고 캐시도 안 비워 화면이 그대로였고, 화면 JS 는 응답을 버리고 다시 읽기만 해 그 사실을 한 마디도 안 했다. 같은 경합이 **추가**(새 종목이 사라짐)·**순서 변경**(되돌아감)에도 있었다. 옛 코드에서 재현 4건이 전부 실패했다(실측) — 단 운영에서 이 경로가 실제로 났는지는 재지 않았다(삭제가 로그를 안 남겨 재료가 없었다 — 이번에 심었다). 독립 리뷰(격리 사본)는 Blocking·High 없이 Medium 1(요청 쪽 무가드)·Low 8 을 냈고, L7(쓰기마다 전 종목 갱신 재킥)만 빼고 반영했다. 그 반영분(54b1f8c..60248b6)의 델타 독립 리뷰는 Blocking·High 없이 Medium 3·Low 7 을 냈고 전부 반영했다 — M1 목록으로 **상태를 고치는** 소비자(DART 공시 알림)가 못 읽은 목록을 빈 집합으로 읽어 그 사이 공시를 삼켰다 · M2 화면 목록 읽기가 비JSON 본문(실서버 401 은 text/plain)에서 공용 판정을 아예 안 탔다 · M3 오류 문장 규칙이 핸들러마다 갈렸고 쓰기 실패가 tmp 의 서버 경로를 화면에 실었다 · L1 정리 CLI 가 목록이 아닌 JSON 을 '정상 JSON 인데 비어 있다' 로 찍었다 · L2 '못 읽음' 을 빈 목록으로 접었을 때 파일을 덮는 것은 **담기**뿐이고 삭제·별표·순서는 조용한 no-op 이었다(사용자가 본 '✕ 무반응' 과 같은 증상 — 그 경로였는지는 재지 않았다) · L3 디렉터리 권한(EACCES)이면 `exists()` 가 원시 예외를 던져 판정을 건너뛰었다 · L4 감사가 못 읽음을 결산에 안 싣는 줄로 찍었다 · L5 같은 키의 중복 행에서 별표가 첫 행만 고쳐 영영 안 먹었다 · L6 열지 못한 갈래(권한)에도 '백업에서 복구' 를 처방했다 · L7 다시 읽기 실패 뒤 옛 개수가 남았다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 갱신 **도중** 지운 종목은 갱신이 끝난 뒤에도 화면에 안 돌아온다 — 값(가격)은 방금 끝난 갱신에서 그대로 · 두 번째 ✕ 는 디스크에 없어 False 지만 화면에도 없다 · 갱신 도중 **담은** 종목은 사라지지 않고 값이 빈 채로 보이며 갱신을 다시 건다 · 갱신 도중 바꾼 **순서**가 안 되돌아간다 — 갱신을 이벤트로 붙잡아 시간 경합에 기대지 않는다 | ✅ 자동 | `TestDeleteSurvivesAnInflightRefresh` 4건(재현 — 옛 코드 전부 실패) |
| 읽는 시점의 규약(`overlay_derived`, 순수): 결과의 구성·순서는 디스크 그대로(캐시에만 있는 행은 버리고, 캐시에 없는 행은 콜드 — 담던 날 PER 을 '현재' 로 안 냄) · 저장가격·별표 같은 정본 칸은 디스크가 이긴다 · 지웠다 다시 담은 종목은 새 `saved_*` 를 쓰고 캐시에 없는 휘발성 칸은 디스크의 옛 값이 아니라 빈칸 · `name_kr` 은 캐시가 빈 값이면 디스크 것 · `next_earnings` 는 갱신이 고친 값 · 대소문자·공백 무시 · 입력을 고치지 않는다 | ✅ 자동 | `TestDiskIsCanonicalAtRead` 의 `test_overlay_*`·`test_readded_*`·`test_name_kr_*`·`test_next_earnings_*`·`test_match_ignores_*` |
| 배선: 신선한 캐시면 갱신을 안 건다(야후 버스트 방지)·캐시에 없는 종목이 있으면 건다 · 스테일 캐시 경로도 같은 규약 · 재시작 직후 스냅샷 경로도 같은 규약이고 기준시각(`as_of`)은 스냅샷 값을 받은 행에만(그 판정도 화면 키 `_tkey`) · 캐시도 스냅샷도 없는 **첫 로드**는 이름만 — 담던 날 PER·시총·현재가를 '현재' 로 안 낸다(`return list(disk)` 로 되돌리는 변형을 독립 리뷰가 찾았다 — L1) | ✅ 자동 | `test_fresh_cache_kicks_a_refresh_only_when_rows_are_missing` · `test_stale_cache_is_reconciled_too` · `test_snapshot_path_stamps_only_rows_it_actually_filled` · `TestColdAndKeyWiring` 의 `test_cold_path_*`·`test_snapshot_absent_row_*` · `test_regression.py::TestFavoritesFastInfoGuard::test_favorites_price_cache_short_circuit`(옛 계약 `is sentinel` — 캐시 객체를 통째로 돌려주는 바로 그 동작 — 을 다시 씀) |
| 덧입히는 칸 목록(`_DERIVED_FIELDS`)이 갱신 본문이 `f["…"] =` 로 쓰는 키 **전부**를 덮는다(AST) — 갱신이 새 칸을 만들면서 목록에 안 적으면 그 칸만 조용히 빈다 · 합성 소스에 새 칸을 더하면 걸린다(같은 판정 함수) | ✅ 자동 | `test_every_field_the_refresh_writes_is_overlaid` · `test_written_key_guard_fires_on_a_new_field` |
| 서버 `/api/favorite_remove`: 지움 → `{"ok": True}` · 목록에 없음 → `{"ok": False, "reason": "not_found"}`(**error 없음** — 실패가 아니라 이미 그 상태) · 빈 티커·예외 → `error` · 갈래를 로그로(`favorite_remove: 'SFA' → 삭제`/`→ 목록에 없음` — `%r` 라 티커 모양 검사가 없는 이 경로에서 줄바꿈으로 로그 줄을 위조하지 못한다, L6) · 추가·삭제·순서·별표가 같은 티커 키(`_tkey` — 대소문자·앞뒤 공백 무시)를 쓰고 빈 키는 아무것도 안 건드린다 · 같은 종목을 두 탭이 동시에 담아도 한 줄(락 안 재검사) · 이미 담긴 종목은 바깥 원천을 부르기 **전에** 멈춘다 | ✅ 자동 | `TestRemoveEndpoint` 3건 · `TestColdAndKeyWiring::test_duplicate_add_does_not_call_the_source` |
| 별표 응답의 정본 판정이 덧입히기와 **같은 키** — `is_starred`(`_star_map` + `_tkey`). 디스크 `"SFA "`(공백 붙음)에 별을 켜면 응답도 ★ 이고 화면 행에도 ★ 가 덧입혀진다(옛 응답은 `.upper()` 비교라 ☆ 를 줘 화면이 되돌렸다, L4) · 목록에 없는 티커는 `changed:false, starred:false` | ✅ 자동 | `TestStarKey` 2건 |
| **못 읽은 목록은 빈 목록이 아니다**(L5): `_load(strict=True)` 가 깨진 JSON·목록이 아닌 값·dict 아닌 항목(**몇 번째인지** — 옛 문구 '목록 모양이 아닙니다(list)' 는 목록을 두고 목록이 아니라 했다)을 `FavoritesUnreadable` 로 올린다 · 처방은 **갈래가 정한다**(델타 L6): 내용이 깨졌으면 '고치거나 백업이 있으면 되돌리라', 열지 못했으면(권한·경로) '데이터는 그대로일 수 있다 — 권한·경로를 먼저' (되돌리라고 하면 최근 변경을 잃는 처방이 된다) · 디렉터리 권한(EACCES)이면 `exists()` 조차 던지므로 먼저 묻지 않는다(델타 L3b) · UTF-8 이 아닌 바이트(`read_text` 의 UnicodeDecodeError)는 **내용** 갈래다 — 열기 갈래로 보내면 '권한·경로를 먼저' 라는 틀린 처방이 붙는다(배포전 셀프리뷰) · 편집기가 붙인 BOM 은 못 읽음이 아니다(읽고 쓴다) · 파일이 **없으면** 빈 목록(정상) · 관대한 읽기(`strict=False`)는 빈 목록을 주되 **그 사유를 담은** 경고를 남긴다 · OSError 사유에 서버 경로를 싣지 않는다 · 쓰기 4종(삭제·별표·순서·담기)은 멈추고 파일을 한 바이트도 안 바꾸며, 담기는 바깥 원천을 부르기 **전에** 멈추고 락 안 재검사도 막는다(옛 판은 빈 목록 위에 써서 남은 목록을 통째로 지웠다) · 화면 GET 은 신선 캐시가 있어도 `ok:false` + 사유(사람 문장 그대로) — 그 밖 예외도 이름을 단다 · 갱신은 던지고 캐시·스냅샷을 덮지 않는다(빈 목록으로 진행하면 감사가 '0종목 ✅' 를 찍는다) | ✅ 자동 | `TestUnreadableListIsNotEmpty` 18건 |
| 오류 문장 규칙이 **한 곳**(`market_favorites.error_text`, 델타 M3·L3 · #38): 못 읽은 목록은 사람 문장 그대로 · OSError 는 `종류: 사유` 만(서버 경로 없음) · 그 밖은 `종류: 내용`(300자) · 판정은 `isinstance`(`.reason` 덕타이핑은 UnicodeDecodeError 의 reason 까지 집는다) · API 다섯(조회·담기·삭제·순서·별표)이 같은 문장을 싣는다 — 못 읽은 목록 위의 쓰기 넷이 **조회와 같은 사유**를 주고 파일은 그대로 · 실제 디스크 가득(`_save` 의 ENOSPC)이 경로 없이 화면에 닿는다 · 규칙 모듈을 못 부르면 핸들러가 종류와 내용만 싣는다 | ✅ 자동 | `TestErrorTextIsOneRule` 7건 · `TestRemoveEndpoint::test_removed_vs_not_found_vs_error`(`OSError: disk full`) · `TestUnreadableListIsNotEmpty::test_other_get_failures_are_named_too` |
| 별표는 같은 키의 행 **전부**를 고친다(델타 L5 — 첫 행만 고치면 읽는 쪽 `_star_map` 이 뒤 행을 보고 ☆ 를 답해 화면이 되돌린다) · '바뀌지 않음' 은 모든 행이 이미 그 값일 때만(그때는 쓰지 않는다) | ✅ 자동 | `TestStarReachesEveryDuplicateRow` 2건 |
| 정리 CLI(`--sort-saved`)는 갈래를 `_load(strict=True)` 에서 받아 옮긴다(델타 L1 — 따로 분류하던 옛 판은 목록이 아닌 JSON 을 '정상 JSON 인데 비어 있다' 로 찍었다) · 못 읽으면 rc 1 · 쓰지 않고 백업도 안 만든다 · 빈 목록(정상 JSON)과 파일 없음은 따로 이름을 댄다 | ✅ 자동 | `TestCliNamesTheBranch` 4건 · `test_regression.py::TestNewFavoriteGoesOnTop20260907::test_sort_cli_names_why_the_list_is_empty`(옛 '못 읽는다'·'복구' 문구 단언을 새 계약으로 다시 씀) |
| 감사(`board_audit` ⑥ → `_audit_favorites` 로 빼 태울 수 있게, #176): 목록 파일을 못 읽음은 `❌ 관심종목 — 사유` 한 줄로 결산(`audit_sweep._findings`)에 **정확히 1건** 실린다(델타 L4 — 옛 줄 '조회 실패 …' 는 결산에 안 실렸다) · 그 밖 일시 오류는 결산에 안 오르는 줄 그대로(못 고칠 ❌ 가 매일 오지 않게, #260) | ✅ 자동 | `TestAuditCountsAnUnreadableList` 2건 · `test_regression.py::TestAuditCountsRealDefectsOnly20260826::test_favorites_line_uses_the_glyph_as_a_verdict`(재는 함수를 옮겨 다시 씀) |
| DART 공시 알림(델타 M1): 목록을 못 읽으면 `fav_kr_codes()` 가 빈 집합이 아니라 **None** — 그 폴은 상태를 한 바이트도 안 고치고 `([], chat_id)` · 경고는 사유별로 한 시간에 한 번 · 목록이 돌아오면 그 사이 온 공시를 **보낸다**(옛 판은 `codes` 를 [] 로 덮어 복구 뒤 전 종목을 '새로 담긴 종목' seed 로 삼켰다) · 못 읽는 동안 `enable` 은 켜지 않고 상태를 안 쓰며 사유(화면과 같은 문장)를 돌려준다 · `status` 는 개수 대신 '모름'(None)+사유 — chat_id 는 그대로(결산·보고서가 수신자로 쓴다) · 진짜 빈 목록은 0 · `/dart_alert on` 은 '켜지 못했습니다 — 사유' · `/dart_alert` 는 '대상: KR 관심종목 확인 불가 — 사유' | ✅ 자동 | `TestDartAlertsSkipAnUnreadableList` 3건 · `TestDartAlertCommandSaysWhy` 1건(제품 핸들러를 가짜 update 로) · `test_regression.py::TestDartFavAlerts`(스텁이 `strict` 를 받게 `**kw`) |
| `_save` 의 tmp 이름이 프로세스·쓰기마다 다르고(`pid` + 순번 — 스레드 id 는 재사용돼 못 쓴다, `naver_research_client.detail_cache_flush` 와 같은 규약) 남지 않는다 · `replace` 가 실패하면 tmp 를 지우고 옛 목록은 그대로(옛 상수 이름은 봇·대시보드 두 프로세스가 같은 파일을 썼다 — 리뷰 (b)) | ✅ 자동 | `TestSaveTmpIsPerWrite` 2건 |
| 화면(JS 를 제품 그대로, 응답을 실제로 돌려주는 fetch): ✕ 는 요청 중 버튼을 잠그고(렌더된 버튼을 실제로 눌러 배선까지) 성공하면 다시 읽고 조용하다 · `error` 없는 ok:false 는 실패가 아니다(다시 읽은 목록에 없으면 조용) · 다시 읽은 목록에 **그대로 있으면** '삭제 실패 — … 그대로 있습니다' 를 말하고 버튼을 푼다 · 서버 거절(error)·401·403·404(API 이름·HTTP 404)·500(비JSON)·4xx·5xx 인데 본문이 JSON(error 없으면 상태가, 있으면 그 사유)·네트워크를 각자 이름으로 말하고 실패면 다시 읽지 않는다 · 순서: 더 갈 데 없음(ok:false)은 조용, 거절은 '순서 변경 실패 — 사유' · 별표도 **같은 판정**(404 → API 이름·HTTP 404·재시작) · **요청 쪽**도 잰다(M1 — 하네스가 URL 만 적어 본문·메서드를 바꾸는 변형 5종이 통과했다): 삭제 `POST {ticker}` · 순서 `POST {ticker, direction}` · 별표 `POST {ticker, starred: 원하는 값}`, 별표 성공은 조용 · **목록 읽기**도 같은 판정(`favReplyError`): 서버가 못 읽었다(ok:false)를 빈 목록 안내로 그리지 않고(진짜 빈 목록은 여전히 안내) 서버가 실어 보낸 사유를 이스케이프해 말하며, 401 은 인증 만료 — 실서버 401 은 **text/plain** 이라 본문 파싱 실패를 null 로 받아 판정을 탄다(델타 M2 — 옛 판은 거기서 던져 판정을 안 탔다), 5xx 는 본문이 JSON(ok:true)이어도 목록으로 그리지 않는다 · 목록 API 의 404 는 쓰기의 '옛 코드라 재시작' 처방을 빌리지 않고 상태만 말한다(#165) · 200 인데 JSON 이 아니면 'JSON 아님 · HTTP 200'(쓰기도 같다 — 'HTTP 200 으로 답했다' 는 성공처럼 읽힌다, #34) · 네트워크 오류는 서버가 한 말이 없으니 사유를 안 붙인다 · 다시 읽기가 실패하면 옛 개수를 지운다(델타 L7) | ✅ 자동 | `TestWriteRepliesAreRead` 25건 · `test_regression.py::TestDeployDriftIsVisible20260912` 별표 하네스(갈래 판정이 공용 `favPost`·`favReplyError`·`favNetMsg` 로 옮겨 가 하네스가 그 셋을 같이 싣게 갱신 — 계약은 그대로) |

뮤테이션 52종이 **전부** 잡혔다 — 첫 패스 24종(신선·스테일 캐시를 통째로 반환 · 짝 있는 행의 콜드 비우기 제거 · `name_kr` 빈 값 가드 제거 · 캐시에 없는 종목의 갱신 킥 제거 · 티커 키에서 strip 제거 · 서버 옛 응답 · 서버 로그 제거 · 삭제 JS 가 응답을 버림 · '그대로 있음' 검사 제거 · 목록 읽기 ok:false 를 빈 목록으로 · 버튼 잠금 제거 · 404·401/403 갈래 제거 · 순서 JS 가 응답을 버림 · 별표 ok:false 침묵 · 클릭이 버튼을 안 넘김 · 삭제·별표·순서의 빈 키 가드 제거 · 덧입히는 칸에서 `next_earnings` 제거 · 스냅샷 기준시각을 전 행에 · 추가의 락 안 중복 재검사 제거 · 덧입히기가 입력을 고침 — 살아남은 2종(클릭 배선 · 락 안 재검사)은 렌더된 ✕ 를 실제로 누르는 하네스와 두 스레드 동시 추가 테스트를 더해 잡았다) · 쓰기 응답 ≥400 판정 제거 1종 · 독립 리뷰가 찾은 생존 5종(삭제 본문 `{}` · 메서드 GET · 순서 방향 누락 · 별표 `starred: !want` · 삭제 `'X'+ticker`) · 리뷰 반영분 22종(콜드 `return list(disk)` · 스냅샷 `absent` 의 `_tkey` 제거 · `_star_map` 의 strip 제거 · 별표 응답 옛 `.upper()` 비교 · 관대한 읽기로 되돌림 7곳[삭제·별표·순서·담기 네트워크 전·담기 락 안·화면 GET·갱신] · dict 항목 검사 제거 · OSError 경로 노출 · 관대한 읽기 침묵 · 서버 사유 버림 · 로그 `%s` · tmp 상수 이름 · tmp 정리 제거 · JS 이스케이프 항등 · JS 사유 버림 · 목록 읽기의 `st >= 400` 제거 · 담기의 네트워크 전 중복 검사 제거 — 첫 패스 생존 3종[담기 네트워크 전 관대한 읽기 · 목록 읽기 `st >= 400` · 네트워크 전 중복 검사]은 원천 호출 스파이와 502 픽스처를 더해 잡았다). 실패한 테스트 **이름**이 그 뮤테이션이 겨눈 것인지 대조했다(#384). 베이스라인 green 을 먼저 확인하고, 녹색 백업 + md5/`cmp` 복원. 델타 리뷰 반영분은 31종을 돌렸다 — 읽기 다섯(BOM 을 `utf-8` 로 · `exists()` 선검사 · 열기 갈래에 내용 처방 · 섞인 항목 위치 대신 첫 칸 · 관대한 읽기 경고에서 사유 뺌) · 오류 문장 규칙 여섯(`error_text` 의 OSError·못 읽음 갈래 삭제 · 일반 예외를 `str(exc)` 로 · 길이 상한 삭제 · 핸들러 폴백을 `str(exc)` 로 · 핸들러가 규칙 우회) · 중복 행 별표 둘(첫 행만 · `all`→`any`) · DART 알림 여섯(관대한 읽기 · 폴 가드 삭제 · 경고 매번 · `enable` 가드 삭제 · `status` 의 모름을 0 으로 · 옛 사유 문장) · `/dart_alert` 둘(켜기 실패 블록 삭제 · '확인 불가' 표기 삭제) · 감사 둘(못 읽음을 ❌ 로 안 찍음 · 모든 예외를 ❌ 로) · 정리 CLI 관대한 읽기 · 화면 JS 여섯(목록 읽기의 비JSON 미포착 · 목록 API 404 에 쓰기 처방 · 'JSON 아님' 갈래 삭제 · 옛 판정 순서 `!d || st >= 400` · 실패 뒤 옛 개수 유지 · 네트워크 메시지를 서버 사유로) · `get_favorites` 가 `strict` 무시 — **31종 전부** 겨냥한 테스트에서 잡혔다(베이스라인 green 먼저 · 실패한 테스트 이름 대조 · 녹색 백업 + md5 복원). 그 뒤 배포전 셀프리뷰가 찾은 깨진 바이트 갈래(UnicodeDecodeError 를 열기 갈래로 되돌리는 변형) 1종도 겨냥한 테스트(`test_undecodable_bytes_are_a_content_problem`)에서 잡혔다 — 고치기 전 판에서 그 테스트가 먼저 실패하는 것을 확인했다.

리뷰의 생존 변형 중 셋은 **무해·경계**라 픽스처를 안 만들었다(없는 계약을 지어 가드를 늘리지 않는다, #373): 덧입히기가 캐시에 같은 티커가 두 줄일 때 뒤엣것을 쓰는 변형(같은 티커는 같은 갱신 값이다) · `(now - cache_ts) >= _FAV_TTL` 의 `>` (정확히 TTL 순간 한 번의 차이) · JS '그대로 있음' 비교를 정확 일치로(넘기는 티커가 직전 GET 의 디스크 티커 그대로라 철자가 갈릴 경로가 없다).

못 보는 축:
- **다른 프로세스**의 쓰기 경합: 봇 프로세스의 5분 갱신도 `name_kr` 백필로 디스크를 다시 쓴다. `_DISK_LOCK` 은 프로세스 안에서만 상호배제라 대시보드 프로세스의 삭제와 봇 프로세스의 백필이 같은 순간에 겹치면 디스크에서 지운 종목이 되살아날 수 있다(창은 백필 블록의 읽기~쓰기 사이 — 리뷰가 합성 219행으로 잰 평균 5ms · 백필은 바뀐 한글명이 있을 때만 쓴다). 이번엔 tmp 이름 충돌만 막았고 프로세스 간 잠금(flock)은 넣지 않았다. 이번 고침은 메모리 캐시 경로(창 = 갱신 전체)를 막는다.
- 쓰기마다 캐시를 비워 전 종목 갱신을 다시 건다(독립 리뷰 L7) — 구성·순서는 이제 덧입히기가 보장하므로 정합성엔 필요 없고 비용만 남았다. 줄이는 것은 별도 과제로 남겼다(`_save` 독스트링이 그렇게 말한다).
- '못 읽음' 판정은 읽기 오류·파싱·모양까지다 — 모양이 맞는 **다른** 목록(예: 옛 백업으로 바뀐 파일)은 가리지 못한다.
- 종목 페이지의 '⭐ 저장' 버튼은 목록 파일을 못 읽어 거절돼도 '⭐ 실패' 만 적는다(사유는 서버 로그) — 이번 범위 밖.
- 목록 읽기의 **네트워크** 실패는 사유 없이 '불러올 수 없습니다' 만 적는다(서버가 한 말이 없다 — 비JSON·HTTP 상태·서버 사유는 이름을 댄다). 화면의 '그대로 있음' 검사도 다시 읽은 목록 기준이라 다시 읽기 자체가 실패하면 별도 경고는 안 띄운다.
- 사용자가 본 '✕ 무반응' 의 원인 후보는 **둘**이다 — 이 절의 경합(재현 4건)과, 목록 파일을 못 읽었을 때 옛 판의 조용한 no-op(델타 L2). 둘 다 같은 화면을 내고 운영에서 어느 쪽이었는지는 재지 않았다(삭제 로그가 없었다 — 이제 남는다). 지금은 둘 다 막혔다.
- DART 알림의 '목록을 못 읽어 이번 폴을 건너뛴다' 경고는 사유별 **한 시간에 한 번**이다(75초 폴마다 쌓이지 않게, #317) — 그 사이 반복은 로그에 안 남는다. 사유는 `/dart_alert` 가 늘 말한다.
- `_save` 의 tmp(`market_favorites.<pid>.<n>.tmp`)는 쓰기와 `replace` 사이에 프로세스가 **강제 종료**(SIGKILL)되면 남는다 — 정리 루틴은 없다(예외 경로는 지운다).
- 목록 파일을 못 읽을 때 마지막으로 읽은 목록을 **읽기 전용으로** 보여 주는 것과 L7(쓰기마다 전 종목 갱신 재킥)을 줄이는 것은 설계 결정이라 하지 않았다 — 지금 화면은 목록 대신 사유를 말한다.
- 목록 파일이 깨진 동안 봇의 5분 갱신은 매번 예외(트레이스백)를 로그에 남긴다 — 고칠 때까지 알려야 하는 결함이라 의도한 소란이다.
- 60초 폴이 다시 그리면 정렬·페이지가 1페이지로 돌아가는 것은 그대로다(선재 동작 — 별표 토글은 이를 피하려 그 칸만 고친다).

## #438 — 업종맵 킥: 백오프 판정을 잠금 안에서 다시 읽는다 (`tests/test_regression.py::TestPalladiumAndResearchPaging20260912` 새 1건 · 기존 1건의 대기 상한 · 2026-10-06)

#436 최종 회귀(세 트리 나란히)에서 남의 테스트 `test_industry_map_backs_off_after_a_failed_build` 가 빌드 2회('원문 7자')로 빨간불이었다 — 같은 테스트를 단독으로 300회 돌리면(부하 유무 교대) 한 번도 안 났다. '플레이크' 로 넘기지 않고(#408) 순서를 사건으로 맞물리자 결정적으로 재현됐다(#128): `kr_industry_map()` 은 백오프 판정(`_kr_ind_fail_state`)을 **잠금 밖에서만** 읽고 잠금 안에서는 in-flight 플래그만 봤다. 빌드는 실패 기록을 쓴 **뒤에** 잠금 안에서 플래그를 내리는데, 그 둘 사이에 판정을 읽은 렌더는 '기록 없음' 이라는 낡은 판정을 들고 잠금에 들어가 내려간 플래그를 보고 **두 번째 빌드**를 띄웠다 — #422(확인·조회·대입은 한 잠금 안에서)와 같은 병이다. 그 창을 연 것은 부하가 아니라 **앞 테스트가 프로세스 전체의 `time.sleep` 을 no-op 으로 바꿔 둔 것**이었다(아래 #439 — 2초 대기 루프가 0초 만에 끝나 빌드 도중에 계수를 시작했다). 초판은 이걸 '2초 상한이 부하 큰 실행에서 창을 열었다' 고 재지 않고 적었다. 운영에서도 같은 순서가 나면 빌드 실패 순간에 겹친 렌더가 죽은 URL 로 한 번 더 나간다(백오프가 막으려던 비용 — 운영에서 실제로 났는지는 재지 않았다).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 백오프 판정은 `_kr_ind_backing_off()` 한 곳(#38) — 잠금 밖 빠른 길과 잠금 **안** 재판정이 같은 함수를 쓴다 · 빌드가 원천 호출 안에서 멈춘 동안 두 번째 렌더가 판정을 읽은 **직후** 빌드를 끝까지 보내고(실패 기록·플래그 내림) 렌더를 계속시켜도 빌드는 1회 · 그 순서를 시간이 아니라 이벤트로 만든다(스텁 `_get` 이 `release` 를 기다리고, 판정 스파이가 메인 스레드에서 그걸 풀고 상태 변화를 기다린 뒤 낡은 값을 돌려준다 — 잠금 안에서만 읽는 구조여도 교착 없이 같은 순서) | ✅ 자동 | `test_industry_map_backoff_holds_when_a_render_races_the_failing_build`(고치기 전 판에서 실패 확인) |
| 원래 테스트(실패 뒤 백오프)는 빌드가 **끝날 때까지** 기다린다(상한 30초 · 정상이면 ms) — 시작 전에 앞 테스트가 띄운 빌드 스레드가 끝나길 기다린다(그 스레드가 이 테스트의 스텁을 부르거나 이 테스트의 디렉터리에 기록을 쓰면 계수가 흔들린다). ⚠️ 이 대기는 `time.sleep` 이 진짜일 때만 대기다 — #439 가 그 전제를 지킨다 | ✅ 자동 | `test_industry_map_backs_off_after_a_failed_build` |

뮤테이션: 잠금 안 재판정(`and not _kr_ind_backing_off()`)을 지우면 새 테스트가 빨간불(`calls` 2건) — 녹색 백업 + md5 복원. 관련 12건(업종맵·백오프 만료·성공 기록 삭제·빌드 예외 백오프·KR 급등락 사유) 그대로 통과.

못 보는 축:
- 같은 모양의 형제는 고치지 않았다(후속 과제): 테마 탐색 냉각(`_maybe_discover_theme` — 냉각 메모를 `_BG_LOCK` 밖에서 읽는다) · `_refresh_async`(호출부가 낡음 판정을 잠금 밖에서 한다) · `kr_industry_map` 의 `Thread.start()` 가 던지면 플래그가 `True` 로 남아 그 프로세스에선 다시 안 뜬다(#280 의 형태).
- `_cache_write` 가 모든 예외를 삼켜, 실패 기록 쓰기가 실패하면 `_kr_ind_fail_record` 의 '백오프가 안 걸린다' 경고는 도달 불가다 — 그때 백오프도 안 걸린다(디스크 기록이 시각을 말하므로). 이번 범위 밖.
- 테스트 전후로 남는 빌드 스레드는 시작 시 30초까지 기다릴 뿐 강제로 끊지 않는다.

## #439 — 사본 모듈 경유 `m.time.sleep = …` 가 프로세스 전체 `time.sleep` 을 영구 no-op 으로 (`tests/test_regression.py` 2곳 · 2026-10-06)

#438 을 고친 뒤 최종 회귀(세 트리)에서 업종맵 테스트 2건이 **다시** 빨간불이었다 — 이번엔 '킥 뒤 30초를 기다려도 플래그가 안 내려간다' 와 '빌드가 실패 기록을 안 남겼다'. 단독·클래스 단독(33건)은 통과했다. `-o faulthandler_timeout=25` 로 다시 돌렸는데 덤프가 **한 줄도 안 찍혔다** — 원인을 그 도구로 단정하지 않고(#165) 테스트 시작·끝과 12초 뒤에 전 스레드 스택·플래그·잠금을 찍는 스크래치 플러그인(레포 밖)으로 다시 쟀다. 결과: 두 테스트의 호출 구간이 **4ms·5ms** — 30초 대기 루프(`1500 × time.sleep(0.02)`)가 0초 만에 끝난 것이고, faulthandler 가 침묵한 것도 테스트가 타임아웃까지 가지도 않아서였다. 범인은 `TestDartFeedBackfill`·`TestDartCardFormats` 두 클래스의 `_load()` 였다: `spec_from_file_location` 으로 `bot/dart_feed.py` 사본 `m` 을 띄우고 `m.time.sleep = lambda s: None` 을 **직접 대입** — `m` 은 사본이지만 `m.time` 은 공용 `time` 모듈이라 그 뒤 프로세스 전체의 `time.sleep` 이 영구히 no-op 이 됐다(되돌리는 코드가 없었다). 같은 파일의 다른 두 곳(72803·72857행 부근)은 이미 `monkeypatch.setattr(m.time, "sleep", …)` 로 써 있었다 — 같은 모양이 둘은 맞고 둘은 틀렸다(#38).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 사본 모듈의 `time.sleep` 은 `monkeypatch.setattr(m.time, "sleep", …)` 로 바꾸고 teardown 에서 되돌린다(두 클래스의 `_load`) | 🟡 간접(인과 확인: `TestDartFeedBackfill`·`TestDartCardFormats`·업종맵 클래스를 그 순서로 돌리면 고친 판은 59건 통과, 한 곳에 직접 대입을 되살리면 업종맵 2건이 빨간불 — 녹색 백업 + md5 복원. 직접 가드는 아래 못 보는 축) | `test_industry_map_backs_off_after_a_failed_build` · `test_industry_map_backoff_holds_when_a_render_races_the_failing_build` |

못 보는 축:
- 표준 모듈 **속성** 교체를 잡는 구조 가드는 없다 — #397 의 `sys.modules` 가드는 모듈 객체 교체만 본다. 세션 기준선과 테스트 뒤를 identity 로 비교하는 가드를 재 보면(로드된 표준 모듈 200개 · 호출 가능 속성 4,195개 · 비교 0.5ms/테스트) 비용은 싸지만, pytest 가 **단계마다** 갈아 끼우는 훅(`threading.excepthook`·`sys.unraisablehook`·`warnings` 의 표시 함수)이 teardown 시점엔 기준선과 달라 단순 비교는 오탐이다 — 후속 과제로 남겼다.
- 다른 공용 모듈 속성(`requests.get` 등)을 직접 대입하는 테스트는 이번에 훑은 범위(`tests/`·`bot/tests`·`trade/tests` 의 `X.time|os|threading|socket|…|requests.Y =` 직접 대입)에선 전부 `finally` 로 되돌리고 있었다 — 그 밖의 모양(`setattr(mod, name, …)` 동적 대입 등)은 훑지 않았다.

## #440 — DART 헤더 '⚠️ 지연': 거래일 자정~첫 공시 사이 매일 뜨던 거짓 경보 · 사유를 보이는 줄로 · 감사도 같은 기준 (`tests/test_dart_lag_badge_20261008.py` 35 · 2026-10-08)

사용자 2026-10-08 00:50 화면이 `최신 공시 2026-10-07(286건) ⚠️ 지연` 이었다. 옛 판(`_render_dart_feed_page` 인라인)은 기준을 '오늘 이하 마지막 KR 거래일' 로만 잡아, 거래일(목) 00:50 에 아직 한 건도 없는 목요일 공시를 요구했다 — 거래일마다 자정부터 그날 첫 공시가 수집될 때까지 뜬다(#25·#260). 고치기 전에 옛 코드를 같은 시각·같은 데이터로 태워 그 줄이 그대로 재현됨을 확인했다(스크래치, 시계 주입). 판정은 순수 함수 `_dart_lag_html(asof, now)` 로 빼고 렌더가 `now=` 를 받게 했다(#176). 같은 경로를 태우는 일일 감사(`dart_mcap_audit` ⑦)도 같이 바뀐다(#35) — 그 줄의 설명 문구만 새 기준으로 고쳤다.

| 계약 | 강제 | 테스트 |
|---|---|---|
| 거래일 00:50(최신 = 전 거래일)은 지연이 아니다 — 사용자 화면 그대로 | ✅ 자동 | `test_dawn_on_a_trading_day_is_not_a_lag` |
| 정규장 마감 **전**엔 직전 거래일까지면 충분 · 마감 **시각부터** 오늘을 요구한다(15:29 / 15:30 경계) | ✅ 자동 | `test_before_close_the_previous_session_is_enough` · `test_after_close_today_is_required_and_said_visibly` |
| 무엇이 늦었는지를 **보이는 글자**가 말한다(툴팁을 걷어내고 잰다, #228) — 마감 뒤엔 `오늘(날짜) 정규장 마감(시각)`, 그 밖엔 `거래일 날짜` | ✅ 자동 | 위 둘 · `test_a_missing_completed_session_is_named` |
| 휴장일·주말을 건너도 기준은 마지막 거래일(월 08:00 ← 목, 한글날 금 정오 ← 목) | ✅ 자동 | `test_monday_dawn_after_a_holiday_and_weekend` · `test_on_a_holiday_the_last_session_is_the_reference` |
| 달력이 없으면 판정 불가 — 배지를 붙이지 않는다(#54) · 빈 아카이브엔 배지 없음 | ✅ 자동 | `test_no_calendar_means_no_claim` · `test_no_items_at_all_draws_no_badge` |
| UTC 시각이 들어와도 KST 날짜·시각으로 판정(규칙 10a) | ✅ 자동 | `test_a_utc_clock_is_judged_in_kst` |
| 마감 경계는 `kr_session` 표에서 온다(`regular_close`) — 대시보드에 리터럴 금지(#38) | ✅ 자동 | `test_the_close_boundary_comes_from_the_session_table` · `test_regular_close_reads_each_venue_table` |

뮤테이션 5종 전부 발화(녹색 백업 + md5 복원): 진행 중 갈래 제거(6 실패) · 경계 리터럴(1) · 사유를 툴팁에만(5) · KST 정규화 제거(1) · `<` → `<=`(2).

**독립 리뷰 반영(같은 날)** — 일일 감사 `dart_mcap_audit` 의 '창 결측 거래일' 이 옛 규칙(결측일 중 거래일 전부)을 따로 들고 있어, 화면만 고치면 거래일 자정~첫 공시 사이 결산에 같은 거짓 ❌ 가 남았다(#38·#147). 기준일을 `kr_session.last_closed_session(now, venue)` 한 곳으로 옮겨 배지와 감사가 같이 부르고, 감사는 같은 시각(`_now()`)을 렌더에도 넘긴다. 같이: 휴장일 툴팁이 '오늘 거래일은 마감 전까지 진행 중' 이라 적던 거짓 · 배지·키 없음 줄의 리터럴 `#f5a623`(라이트 대비 1.91:1, #355) → `var(--pending)` · '페이지 생성' 이 UTC 시각을 그대로 찍던 것(10a).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 기준일 표: 00:50·15:29 → 직전 거래일 · 15:30·16:00 → 오늘 · 휴장일·토·월 새벽 → 마지막 거래일 | ✅ 자동 | `test_last_closed_session`(7) |
| 시각은 KST 로(UTC aware 변환 · naive 는 KST — **호스트를 UTC 로 고정**하고 naive 08:00 을 잰다, 15:30 표본은 UTC 로 읽어도 휴일이라 같은 답이 나와 눈이 멀었다) · 경계는 **그 거래소** 표(NXT 15:20) · 달력 없으면 None | ✅ 자동 | `test_last_closed_session_reads_the_clock_in_kst` · `test_a_naive_clock_is_kst_even_on_a_utc_host` · `…_uses_the_venue_table` · `…_without_a_calendar_claims_nothing` |
| 툴팁 사유가 갈래마다 사실: 거래일 마감 전(진행 중) · 휴장일('거래일이 아닙니다', '진행 중' 금지) · 마감 뒤 | ✅ 자동 | `test_tooltip_on_a_trading_day_names_the_session_in_progress` · `…_on_a_holiday_does_not_claim_a_session_in_progress` · `…_after_close_says_today_ended` |
| 배지·키 없음 줄은 `var(--pending)`(리터럴 금지) · 그 토큰은 팔레트 블록마다 글자가 실제로 놓이는 `--bg` 와 `--card` 둘 다 대비 AA 이상 · 같은 감사가 보는 Market cap 의 '최신 수집 실패' 두 줄도 같은 토큰 | ✅ 자동 | `test_badge_colour_is_the_palette_token_that_passes_aa` · `test_marketcap_stale_warnings_use_the_same_token` |
| '페이지 생성' 도 KST | ✅ 자동 | `test_page_stamp_is_written_in_kst` |
| 감사 창 판정: 마감 전 오늘은 '아직 요구하지 않는 거래일' · 마감 뒤엔 결측 · 지난 구멍은 그대로 · 휴일 제외(비거래일 수를 **정확히** 센다 — `>=` 로 재면 구멍을 비거래일로 세는 변형이 통과했다) · 달력 없으면 안 가른다 · 판정이 터지면 '캘린더 미설치' 가 아니라 예외 유형을 적는다(#82) | ✅ 자동 | `test_audit_does_not_require_today_before_close` · `…_requires_today_after_close` · `…_still_names_a_past_hole_and_skips_holidays` · `…_without_a_calendar_does_not_split` · `test_audit_names_a_judgement_failure_instead_of_blaming_the_install` |
| 배선: `audit_dart()` 를 통째로 태워 창 줄과 배지 줄이 **같은 시각**으로 같은 결론(실제 오늘과 안 겹치는 2027-03 으로) | ✅ 자동 | `test_audit_window_line_and_badge_line_agree`(08시·16시) |
| 달력 스텁은 한국 시장을 물을 때만 답한다 | ✅ 자동 | `_last_session` 의 단언 |

뮤테이션 12종 전부 발화(녹색 백업 + md5 복원): 마감 전 갈래 제거(14) · 헬퍼 KST 정규화 제거(1) · venue 무시(1) · 배지가 자체 기준 계산(8) · 휴장일 툴팁 갈래 제거(1) · 배지 색 리터럴(1) · 키 없음 색 리터럴(1) · 페이지 생성 KST 제거(1) · 감사 렌더에 now 안 넘김(1) · 감사가 진행 중 거래일을 결측으로(2) · 감사 자체 기준(2) · 감사 실제 시계(2). 반영분 리뷰 뒤 6종 더(전부 발화): 구멍을 비거래일로 셈(1) · naive 를 호스트 로컬로(1) · 판정 실패 미기록(1) · 판정 실패 갈래 제거(1) · Market cap 리터럴 둘(각 1).

못 보는 축:
- 마감(15:30)은 DART 접수 시각을 **잰 값이 아니다** — 정규장이 끝날 때까지 공시가 한 건도 없는 거래일은 사실상 없다는 넉넉한 경계다(#165). 그 대가로 '오늘 오전부터 수집이 죽은 것' 은 마감 뒤에야 뜬다.
- 날짜만 잰다 — '그날 일부만 받고 수집이 죽은 것' 은 못 잡는다(최신 접수일이 그날이면 정상으로 보인다). 수집기 생존 도장(`feed_health`)은 DART 피드에 없다(이번 범위 밖).
- 감사 창 판정은 30일 창의 **파일 유무**만 본다 — 파일은 있는데 그날 일부만 받은 구멍은 이 줄도 못 본다(위와 같은 축).
- '그날 공시 0건' 은 **보이는**(노이즈컷 통과) 카드 기준이다 — 원본은 있는데 전부 숨겨진 날도 0건으로 센다.

## #441 — 미국 수출(종목별·나쁜양파): 받는 파서가 없던 여덟 번째 조용한 유실 · 엔진의 나라 리터럴과 KRX 전용 신원 규칙을 `Flow` 로 (`trade/tests/test_us_stock_exports.py` 27 · `trade/tests/test_badonion_sources.py` 순서 핀·캡션 픽스처 · 2026-10-08)

사용자 2026-10-08 캡처: `🇺🇸 8월 수출 미국` / `▶️ Everpure, Inc. — FlashBlade 데이터 저장시스템, FlashArray 올플래시 스토리지` / `26년08월: $489.9M (+173.9% YoY) (-7.0% MoM)` + 최근 추이 + `#P`. 한국 회사별 금액판(#370)과 같은 문법인데 받는 파서가 없어 관련성 필터에서 **조용히** 드랍됐다(#83·#261·#330·#332·#370 계열). 엔진(`kr_company_flow`)을 나라만 바꿔 쓰려 하자 엔진이 화면 문구에 '한국' 을, 카드 딥링크에 KRX 이름 대조(`kr_codes`)를 박고 있었다 — `Flow.unit`(회사/종목)·`Flow.link`(`kr_name`/`hashtag`, 기본값 없음 · 모르는 값은 `ValueError`)로 올렸다. 미국은 캡션의 해시태그 심볼(`#P` = Everpure 의 NYSE 심볼 — Pure Storage 가 이름을 바꾸고 2026-04-17 부터 PSTG → P)을 **렌더 때 원문에서** 다시 읽는다(#270 — 규칙을 고치면 받은 행이 따라온다). 새 소스 `uss` 는 레지스트리 한 줄이고 nav·관련성 필터·ingest·형제 링크·NEW 배지가 전부 거기서 파생된다(미국이 3페이지가 되어 nav 에서 일본 다음으로 오른다 — 사용자 2026-08-20 규약의 결과).

| 계약 | 강제 | 테스트 |
|---|---|---|
| 봇 평문(`post.caption`)·리스너 마크다운(`**`·`[글](url)`) 두 모양이 같은 행으로 파싱되고, 그 캡션을 받는 소스는 `uss` **하나** | ✅ 자동 | `test_both_wire_shapes_parse_to_the_same_rows` · `test_only_this_source_claims_it` · `test_each_caption_claimed_by_exactly_one_parser`(레지스트리) |
| 이웃 캡션(`수출 한국`·`수입 미국`)은 안 받는다 · 대시 없는 ▶️(품목판)는 거절 · 금액만 필수(YoY·MoM 선택) | ✅ 자동 | `test_neighbouring_captions_are_not_claimed` · `test_an_item_board_without_a_company_dash_is_refused` · `test_amount_is_required_but_yoy_mom_are_not` |
| 해시태그 심볼: 한 종류일 때만 · 대문자 · URL 조각·한글 태그·긴 토큰은 심볼이 아니다 · 둘째 회사 구간의 심볼을 첫 회사에 달지 않는다 | ✅ 자동 | `HashtagSymbolTests` 4건 |
| 출처 판정(독립 리뷰): 태그 앞이 공백·태그뿐인 줄만(라벨 줄 `관련기업: #NTAP` · 값 줄 끝 태그는 거절) · 이름 태그(`#Pure Storage`·`#AIR LIQUIDE`)는 심볼이 아니다 · 숫자 태그 거절 · 글자에 붙은 태그(`#AAPL#MSFT`·`#P,`)는 잘라 읽지 않는다 · **받은 태그가 있는 줄에 다른 라틴 태그가 있으면 목록 — 고르지 않는다**(후보를 빼기만 하면 `#NTAP, #DELL, #HPE` 가 HPE 로 줄었다 — 반영분 리뷰 실측) · 문장 끝 마침표는 심볼이 아니다(`#P.` → P, `#BRK.B` 는 그대로) · 판정은 줄당 한 번 훑는다(**선형** — 붙은 태그 26개 줄과 받히는 태그 20,000개 줄을 둘 다 1초 안에 잰다. 첫 판의 정규식은 `#a`×22 에 0.43초로 지수, 둘째 판은 태그마다 앞부분을 다시 갈라 태그 16,000개 11.9초였다) · 실측 모양(`#P` 한 줄 · `#P 🔗 …`)은 받는다 | ✅ 자동 | `ProvenanceTests` 9건 |
| 심볼이 없으면 이름을 넘겨 NOAH 별칭표가 푸는 이름만 링크(경계 `_alias_hit` 스텁) + 반대 증거(모르는 이름은 평문) | ✅ 자동 | `test_without_a_symbol_the_noah_alias_name_still_links` |
| 금액판 Flow 의 나라 = 그 소스의 나라 · 형제 링크는 같은 나라 페이지(레지스트리 전수, 하한 3) | ✅ 자동 | `test_every_amount_flow_says_the_country_of_its_source_and_sibling` |
| trade `--why`·침묵 관찰 줄의 나쁜양파 소스 수는 레지스트리에서 센다(리터럴 '15종' 이 18종 시절에도 찍혔다) | ✅ 자동 | `test_why_prints_both_populations` · `test_whole_inbox_silence_is_reported_separately`(`tests/test_regression.py`) |
| 렌더: 카드 제목이 `../lookup/P` · 부제·빈 페이지·꼬리말이 `미국`·`종목` 으로 말하고 `한국` 이 한 글자도 없다 · 형제 링크 `us.html` | ✅ 자동 | `test_ingest_then_render_links_the_symbol_and_says_the_country` · `test_empty_page_still_renders_in_its_own_words` |
| 심볼이 없거나 원문의 첫 회사가 그 행의 회사가 아니면 **평문**(지어내지 않는다, #165) | ✅ 자동 | `test_no_symbol_means_no_link` · `test_a_symbol_from_another_company_raw_text_is_not_used` |
| 해시태그 흐름은 KRX 목록을 **묻지 않는다** + 반대 증거: 한국 수입은 여전히 KRX 이름 대조로 건다 | ✅ 자동 | `test_the_hashtag_flow_never_asks_the_krx_master` |
| 엔진에 나라 리터럴이 없다 — 합성 나라(`가상국`)로 빈·찬 페이지를 태운다 · 모르는 `link` 값은 즉시 실패 | ✅ 자동 | `test_the_engine_carries_no_country_literal` · `test_an_unknown_link_rule_fails_loudly` |
| ingest 폴백 순서 핀에 `uss`(kri 뒤) · 전 소스 계약(빈 DB 렌더의 as-of 꼬리말 · nav↔h1 이모지 · 축 선언)이 새 소스까지 전수 | ✅ 자동 | `test_order_is_the_ingest_fallback_contract` · `TestSiblingAsofAndFace20260820` · `TestNavOrderRule20260820` |

뮤테이션 전부 발화(녹색 백업 + md5 복원): 라벨 줄 가드 제거(2) · 이름 태그 가드 제거(1) · 판정을 옛 정규식으로 되돌림(지수 역추적 — 6.9초 뒤 실패, 1) · 태그마다 앞부분 재분할(41초 걸려 실패, 1) · 같은 줄 목록 거부권 제거(3) · 마침표 떼기 제거(1) · 붙은 태그를 잘라 읽음(2) · 별칭용 이름 안 넘김(1) · 형제를 남의 나라 페이지로(2) · 소스 수 리터럴(2) · 침묵 줄 리터럴·조사(각 2·1).

백필: 코드 변경 없음 — 레지스트리에 소스를 더하면 관련성 필터 지문(레지스트리·`us_stock_exports`·엔진 폐포)이 바뀌어 다음 동기화(6시간 타이머)가 최근 40일을 한 번 훑어 회수한다(#403 · 상한 100유닛). 사용자가 말한 '이틀' 은 그 창 안이다.

못 보는 축:
- 픽스처는 **스크린샷 재구성**이다 — 실물 바이트(특히 해시태그 줄·링크 모양)는 배포 뒤 첫 실물로 대조할 것(#155·#334). 해시태그가 둘 이상이거나 없으면 링크가 없다(평문).
- 해시태그가 ▶️ 회사의 심볼이라는 것은 첫 캡션 한 장(`#P` = Everpure 의 NYSE 심볼, 회사 보도자료로 확인)의 모양에 기댄다 — 라벨 줄·이름 태그는 출처 판정이 거르지만, **홀로 선 테마 태그**(`#AI` 한 줄)는 심볼과 모양이 같아 못 가른다(그때 심볼이 하나뿐이면 테마가 링크가 된다).
- 미국 품목(HS) 기준 **수출** 페이지는 없다 — 대시 없는 `수출 미국` 캡션은 여전히 드랍되고 `backfill_badonion --show-irrelevant` 에 남는다(#332).

## 🌏 한국 수출 — 품목·나라·공장 지역 (`trade/tests/test_export_flow.py`)

가짜 원천(`trade/tests/fake_customs.py`)은 2026-12-25 VM 실측 응답 모양(총계 행 · 천 달러 · 쉼표 · `-0`)을 그대로 흉내 낸다. 네트워크 0.

| 계약 | 테스트 |
|---|---|
| 목록의 HS 코드가 실재하고 두 품목이 같은 코드를 세지 않는다 | `test_every_catalog_prefix_exists_and_nothing_is_counted_twice` |
| 행정구역 개편(인천·광주·전남·군위)과 특별자치도 이름이 한 지역으로 이어진다 | `test_region_names_land_on_one_id_across_reorganisations` · `test_region_amounts_are_thousand_dollars_…` |
| 지역 합이 전국 금액과 안 맞으면(0.6~1.15 밖) 싣지 않는다 | `test_regions_are_hidden_when_they_do_not_add_up` |
| 응답이 잘리면 총계와 맞을 때까지 기간을 쪼갠다 | `test_a_truncated_answer_is_split_until_it_adds_up` |
| 새 달이 나오기 전엔 다시 묻지 않고, 나오면 최근 12개월만 · 하루 상한에서 멈추고 이어 받는다 | `test_nothing_is_asked_again_…` · `test_the_daily_cap_…` |
| 목록 밖 품목은 뒤에서 한 번만 받는다 · 모르는 코드는 문장으로 답한다 | `test_an_item_outside_the_catalog_…` · `test_an_unknown_code_…` |
| 본사·연구소 주소를 공장으로 세지 않는다 · 잠깐 실패가 알던 공장을 지우지 않는다 | `test_factories_are_read_and_offices_are_not` · `test_a_brief_failure_…` |
| 화면이 품목·나라·회사·검색·빈칸 사유를 그린다(node 로 실행) · 쓰는 클래스는 전부 CSS 가 있다 | `test_the_browser_*` · `test_page_ships_data_map_and_every_class_it_uses` |

못 보는 것: 실제 사업보고서에서 공장 위치를 얼마나 맞히는지(`python -m trade.factory_sites --why 회사` 로 잰다) · 실제 원천의 지역 합 비율(`python -m trade.export_flow --check`).

## 💹 대만 월매출 (`tests/test_tw_revenue_20261225.py`)

| 계약 | 테스트 |
|---|---|
| 한 회사는 한 단계에만 · 비교할 한국 품목이 실재한다 | `test_each_company_sits_in_one_stage_…` |
| 잘린 응답을 전 회사로 받지 않는다 · 한 시장이 실패해도 나머지는 살고 화면이 말한다 | `test_a_truncated_table_…` · `test_one_market_down_…` |
| 거래소의 고친 값이 과거 원천을 이긴다 · 단위가 다르면 저장하지 않는다 | `test_the_exchange_restatement_…` · `test_history_in_the_wrong_unit_…` |
| 무료 한도에서 멈추고 이어 받는다 · 발표 기간에만 매시 묻는다 | `test_the_free_quota_…` · `test_the_exchange_table_is_asked_hourly_only_when_it_is_due` |
| 증감은 두 달 다 있는 회사끼리 · 큰 회사가 빠진 달은 그리지 않는다 · 빠진 달은 빈자리 | `test_growth_…` · `test_a_month_missing_…` · `test_a_gap_…` |
| 이력이 없으면 연속·최고를 말하지 않는다 | `test_streak_and_record_…` · `test_order_unlisted_and_unknown_streaks` |
| 네 탭·회사·단계 화면을 node 로 실제 실행해 본다 | `test_every_tab_…` · `test_company_view_…` · `test_stage_view_…` |
| 종목 상세의 단위(억 대만달러)와 매출 월 | `test_stock_detail_says_hundred_millions_…` |

못 보는 것: 단계 분류가 알맞은지(사람이 정한 표다) · 명부에서 빠진 회사(`python -m bot.tw_revenue --check` 가 말한다).

## 🔔 조건 알림 (`tests/test_cond_alerts_20261225.py`)

| 계약 | 테스트 |
|---|---|
| 한 문장을 조건으로 · 못 알아들으면 지어내지 않고 말한다 | `test_a_sentence_…` · `test_what_it_cannot_understand_…` |
| 발표가 덜 찬 달로 판정하지 않는다 · 빠진 달에서 연속이 끊긴다 | `test_a_stage_is_judged_…` · `test_a_missing_month_…` |
| 닿을 때 한 번, 벗어났다 다시 닿으면 또 한 번 · 값이 없는 것은 변화가 아니다 | `test_it_rings_once_…` · `test_a_missing_value_…` |
| 전달된 뒤에만 알렸다고 적는다 | `test_an_undelivered_…` · `test_symbol_alerts_also_…` |
| 검사하는 사이 바꾼 목록을 되돌리지 않는다 · 깨진 파일을 빈 목록으로 덮지 않는다 | `test_a_change_made_while_checking_…` · `test_a_broken_file_…` |
| 자동 요약: 처음엔 기준점만 · 자료가 찬 뒤 한 번 · 보유·관심이 맨 위 | `test_first_run_…` · `test_stage_turns_…` · `test_export_digest_…` |

## 🛍️ 소비재 성장 (`tests/test_consumer_growth_20261225.py`)

| 계약 | 테스트 |
|---|---|
| 한 축으로만 쪼갠 매출만 · 별도·내부거래 제외 · 축마다 계정 하나 | `test_only_one_dimension_…` · `test_the_account_is_chosen_…` · `test_korean_original_…` |
| 같은 보고서의 1년 전과 견준다 · 나중 보고서가 옛 전년비를 지우지 않는다 | `test_a_quarter_is_paired_…` · `test_a_later_report_…` |
| 4분기 = 연간 − 앞 세 분기, 빠진 분기·부문 개편이면 만들지 않는다 | `test_the_fourth_quarter_…` · `test_uneven_quarters_…` · `test_a_reshuffled_year_…` |
| 보고서는 한 번만 읽고 실패만 다시 · 막히면 멈추고 다른 나라는 계속 | `test_a_report_is_read_once_…` · `test_a_blocked_source_…` |
| 인증키가 오류 문구에 안 실린다 | `test_the_dart_key_never_…` |

못 보는 것: 실제 SEC·DART 원본(개발 환경에서 막혀 규격대로 만든 표본이다) — 서버의 `python -m bot.consumer_growth --why FIVE` 로 본다.

## 🌍 글로벌 소비 트렌드 (`tests/test_consumer_trends_20261225.py`)

| 계약 | 테스트 |
|---|---|
| 덜 받은 달·늦게 내는 나라가 '감소' 로 읽히지 않는다 | `test_a_half_read_month_…` · `test_a_country_that_has_not_reported_…` · `test_a_year_ago_gap_…` · `test_too_few_countries_…` |
| 판정은 소비재 평균과 견준다 · 물량은 짝이 맞는 것만 | `test_the_verdict_…` · `test_volume_needs_…` |
| 고쳐 낸 달만 다시 받고 500행 잘림은 나눠 묻는다 | `test_months_are_read_once_…` · `test_a_full_answer_is_split` |
| 새 후보는 근거 두 곳·상장사가 있어야 · 주 1회 · 구독 한도만 | `test_only_backed_…` · `test_the_weekly_search_…` |
| 관심도는 판정에 안 쓴다 · 한쪽이 깨져도 화면은 나온다 | `test_interest_is_a_side_signal` · `test_a_broken_trend_side_…` |

못 보는 것: 회사 티커가 지금도 거래되는지 — `python -m bot.consumer_trends --tickers` 로 본다.

## 🔢 10년 재무 (`tests/test_longfin_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 분기 단독·누적 어느 쪽으로 내도 같은 분기 값 · 우리가 뺀 값만 `*` | `test_quarters_are_made_…` |
| 최근 열두 달 합을 회계연도로 읽지 않는다 · 법인이 바뀐 옛 해는 남긴다 | `test_twelve_month_…` · `test_years_reported_…` |
| 분할은 그 전에 낸 보고서에만 | `test_splits_reach_…` |
| 고쳐 낸 연간에서 고치기 전 분기를 빼지 않는다 | `test_a_renamed_line_…` |
| 한국 순이익은 한 종류로만, 어느 쪽인지 말한다 | `test_korea_uses_…` |
| 원천이 막히면 옛 저장분 또는 야후 + 사유 | `test_saved_tables_…` · `test_a_blocked_…` |

실측(2026-12-26): 미국 12종의 SEC 원본으로 검산. 못 보는 것: 한국 계정 이름이 회사마다 다른 경우 — 서버에서 `python -m bot.longfin <종목>`.

## 💬 자료 질문란 (`tests/test_data_qa_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 이름이 나온 회사·품목이 먼저 온다 · 산업 낱말이 남의 회사를 부르지 않는다 | `test_the_named_things_…` · `test_company_names_…` |
| 화면 하나가 깨져도 이름을 대고 나머지로 답한다 · 주는 양에 상한 | `test_a_broken_page_…` · `test_the_amount_…` |
| 답의 번호와 숫자를 준 자료와 다시 맞춘다 | `test_the_answer_is_checked_…` |
| 구독이 먼저, 못 쓸 때만 Gemini | `test_the_subscription_answers_…` |
| 깨진 기록을 빈 목록으로 덮지 않는다 | `test_questions_are_kept_…` |
| 등록하지 않은 새 화면도 글로 읽힌다 · 메뉴·가이드·스크립트는 빼고 표 머리를 함께 | `test_every_other_page_…` |
| 자산·가계부는 AI 에게 가지 않는다 | `test_private_money_…` |
| 묻지 않은 산업은 자리를 쓰지 않는다 | `test_industries_are_a_source_…` |
| 지식그래프는 한 글자도 안 바뀐다 · 이름이 비슷한 남의 관계는 안 싣는다 · 느리면 끊고 이름을 댄다 | `test_the_knowledge_graph_…` · `test_a_slow_index_…` |
| 글이 숫자를 밀어내지 않게 묶음마다 상한 | `test_the_answer_can_rest_…` |

못 보는 것: 실제 AI 답의 질과 운영 색인(백만 줄)의 속도 — 서버에서 `python -m bot.qa_library 삼성전기 HBM`.

## 🕸️ 에이전트 겹침 (`tests/test_agents_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 여러 이름(오픈AI·ChatGPT)을 에이전트 하나로 모으고 비공개는 세지 않는다 | `test_agent_names_are_joined` |
| 서로 다른 에이전트만 세고, 중단된 연결과 자기 에이전트는 뺀다 | `test_overlap_counts_…` |
| '쓰는 중' 은 인용문이 말할 때만 · 다른 주제의 단계 뜻은 그대로 | `test_in_use_needs_…` · `test_other_topics_…` |
| 주간 조사도 원문 대조를 거친다 · 공시는 읽지 않는다 | `test_the_weekly_scan_…` · `test_the_run_reads_no_filings` |

못 보는 것: 첫 목록의 원문이 실제로 열리는지 — 서버에서 `python -m bot.agents --check`.

## 🔗 대만 ↔ 한국·미국 연결 (`tests/test_tw_links_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 거래 관계(고객·지분·장기계약)는 근거 주소가 있어야 한다 · 종목마다 이름 하나 | `test_the_table_is_well_formed` |
| 먼저 움직인 달을 찾고, 모든 어긋남을 같은 달들로 잰다 | `test_the_lag_is_found` · `test_every_lag_…` |
| 탭·검색·회사와 단계 상세에서 이어진 종목이 나온다 | `test_the_tab_…` · `test_a_company_and_a_stage_…` · `test_a_korean_name_…` |
| 상관을 못 재도 화면은 나온다 | `test_a_broken_side_table_…` |

## 🔁 메모리 사이클 (`tests/test_memory_cycle_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 국면은 높이(전년비 부호)와 방향(석 달 전과의 차)만으로 | `test_the_phase_is_…` |
| 한 달이라도 비면 판정하지 않는다 · 3분의 2가 모여야 이름을 붙인다 | `test_a_missing_month_…` · `test_the_verdict_…` |
| 지난 구간은 두 달 끊김을 잇고 짧은 것을 뺀다 | `test_past_upturns_…` |
| 결산월이 달라도 1년 전 분기를 찾는다 · 못 받은 회사만 이튿날 다시 | `test_company_phase_…` |
| 원천 하나가 막혀도 나머지는 나오고 사유를 적는다 | `test_one_source_down_…` |
| 실제 저장소(관세청·대만·잠정치)를 읽는다 | `test_the_real_stores_…` |
| 국면이 바뀔 때만 알린다 | `test_an_alert_only_…` |

## 🎂 AI 5단 (`tests/test_ai_stack_20261227.py`)

| 계약 | 테스트 |
|---|---|
| 다섯 층 목록이 빈틈없고, 그림의 단이 분야를 빠짐없이 담는다 | `test_every_layer_…` |
| 조사 지시문에 채우지 않은 자리가 없다 | `test_the_prompt_…` |
| 데이터센터 전력 계약은 1층에만, 용도 미상은 단계를 올리지 않는다 | `test_a_contract_lands_…` |
| 가운데값은 5곳부터, 4주 전과는 같은 모집단일 때만 견준다 | `test_the_middle_…` · `test_flow_…` |
| 설비투자는 1년 전 같은 분기와, 합계는 두 해가 다 있는 회사끼리 | `test_capex_…` |
| 한 층이 실패해도 나머지는 돌고, 못 한 조사는 오후에 잇는다 | `test_one_broken_layer_…` · `test_the_afternoon_…` |
| 첫 화면 근거는 한국·미국만 · 회사 매출은 한 곳에만 | `test_the_front_page_…` · `test_revenue_is_kept_…` |
| Gemini 는 오후에 Claude 가 막혔을 때만 · 비용 표식 · 임시 주소 풀기 | `test_gemini_steps_in_…` · `test_the_backup_order_…` · `test_a_temporary_…` |
| 숫자·종목 이름 대조 | `test_numbers_are_checked_…` · `test_a_code_pointing_…` |
| 알림은 한 통, 층별로 어디까지 알렸는지 기억한다 | `test_the_digest_…` |
| 첫 월요일 전에도 화면이 있다 | `test_the_pages_exist_…` |
| 화면이 실제로 눌린다(node) | `test_the_layer_page_…` |

못 보는 것: 첫 목록의 원문·티커가 실제로 열리는지 — 서버에서 `python -m bot.ai_stack --check`.

## 🏭 산업분석 (`tests/test_industry_20261226.py`)

| 계약 | 테스트 |
|---|---|
| 산업 목록이 분야·단계·품목 코드를 다 갖춘다 | `test_every_industry_list_…` |
| 수입단가는 수입 합계로 검산하고, 새 달만 받는다 | `test_unit_price_…` · `test_a_blocked_…` |
| 마진은 같은 달 원료와 뺀다 · 거래가 적은 달은 비운다 | `test_margin_is_…` · `test_a_month_with_…` · `test_codes_of_…` |
| 문장이 좁아진 것을 넓어졌다고 하지 않는다 | `test_the_sentence_…` |
| 수출 증감을 물량과 단가로 가르고, 새 달을 못 받은 품목을 감소로 읽지 않는다 | `test_growth_is_…` · `test_a_product_missing_…` · `test_a_young_…` |
| 이익률은 같은 분기끼리, 옛 이익률이 새 매출 옆에 남지 않는다 | `test_operating_…` · `test_quarters_…` · `test_the_pulse_…` |
| 산업은 네 요일로 나눠 한 번에 5개까지, 남은 것은 다음 날 | `test_the_industries_are_split_over_two_days` |
| 은행·증권·보험은 매출 대신 지배주주 순이익 — 두 분기의 급을 맞춘다 | `test_financials_are_compared_by_net_income` |
| 조사는 그 산업의 요일·처음·밀렸을 때만 | `test_it_researches_…` |
| 화면이 실제로 눌린다(node), 다른 화면의 문구는 그대로 | `test_the_page_…` · `test_the_other_…` |

못 보는 것: 관세청 단가와 원문이 실제로 오는지 — 서버에서 `python -m bot.industry --check`, `python -m trade.unit_price --check`.

## 🧾 회사 분기 원천·새 화면 점검 (`tests/test_official_quarters_20261226.py`)

| 계약 | 테스트 |
|---|---|
| 미국·대만 회사의 분기는 공시 원본에서, 한 해 전 분기가 없으면 비운다 | `test_us_and_…` · `test_a_missing_…` |
| 못 받은 회사는 다음 실행에 다시 묻는다 | `test_a_failed_…` |
| 점검이 화면이 실제로 있는 폴더와 시각 칸을 본다 | `test_the_audit_…` |
| 홈의 '오늘 챙길 것' 은 접힌 채 열리고, 이제 채워 넣은 지난 컨콜을 새 컨콜이라 하지 않는다 | `test_home_…` · `test_old_calls_…` |

## 🤖 휴머노이드 공급망 (`tests/test_humanoid_20261226.py`)

| 계약 | 테스트 |
|---|---|
| 목록의 근거가 부위·단계·주소를 다 갖춘다 | `test_the_catalogue_…` |
| 원문에 없는 회사·인용문은 받지 않고, 단계는 인용문만큼만 | `test_a_claim_needs_…` · `test_the_stage_…` |
| 서버 안쪽 주소는 부르지 않는다 | `test_only_public_…` |
| 못 읽은 것과 어긋난 것을 가른다 | `test_unreadable_is_not_wrong` |
| 덜 받은 부품 교역이 급증으로 읽히지 않는다 | `test_a_half_pulled_part_…` |
| 회사 매출은 같은 분기끼리 · 실패해도 옛 값이 남는다 | `test_growth_…` · `test_a_failed_pull_…` |
| 새 근거만 한 번 알린다 | `test_the_digest_…` |

못 보는 것: 첫 목록의 원문이 실제로 열리는지 — 서버에서 `python -m bot.humanoid --check`.

| 추가 계약(2026-12-26) | 테스트 |
|---|---|
| 본업 계약은 섞지 않고, 로봇이라고만 적힌 계약은 단계를 올리지 않는다 | `test_only_robot_…` · `test_a_cancelled_…` |
| 해지가 어느 계약인지 못 이으면 단계를 두고 확인하라고 적는다 | `test_an_unmatched_…` |
| 정정은 한 줄로 합치고 줄어든 금액을 표시한다 | `test_a_correction_…` |
| 취소 소식은 앞선 근거를 대야 받는다 | `test_a_news_cancellation_…` |
| 새 분야는 기존 부위와 겹치지 않을 때만 | `test_a_new_part_…` |

## 🎙️ 컨콜 (`tests/test_calls_20261226.py`)
- 원문 받기: 종목 표기(BRK-B→BRK.B) · 토막은 '아직 없음' · 원천 안내문 네 갈래(하루 한도·너무 빠름·유료·키) · 안내문 속 키가 화면에 안 나온다 · 24시간 횟수.
- 분기: 회계분기 이름·마감일·다음 분기 기한 · 원문이 스스로 말하는 분기와 다르면 경고.
- 정확성: 한국어·영어 숫자 대조(64억 달러 = $6.4 billion) · 없는 번호를 댄 줄은 버림 · 작은 정수는 딴 발언을 근거로 삼지 않음 · 번역의 바뀐 숫자 표시 · 토막마다 저장해 이어 하기.
- 내 자료: 회사 이름과 컨콜이 가까이 있는 글만 · 발표 철(마감 뒤 5~95일) · 0건은 받은 것으로 세지 않음.
- 타이머: 최신 먼저, 화면 몫 8건 남기기, 정리는 새 컨콜만.
못 보는 것: 원천의 분기 이름 규칙(회계연도인지)은 공개 예제(IBM)로만 쟀다 — 결산월이 다른 회사는 화면의 경고로 확인한다.

## 🔢 해외 회사 매출 전년비 (`tests/test_abroad_quarters_20261231.py`)
- 누적에서 석 달 만들기 · 반기는 여섯 달이라고 적기(파이썬·JS 같은 답) · 통화나 길이가 다르면 짝짓지 않기 · 야후 증가율은 같은 분기일 때만 · 막히면 야후로.
- 채우기가 AI 조사보다 먼저 · 빈 전년비는 다음 날 다시 · 유럽 주식 수 '채우는 중' 과 '실패' · 감사가 '첫 수집 전' 과 '멈춤' 을 가르는지 · 한도 실패와 그 밖의 실패.
못 보는 것: 야후가 일본·유럽 회사에 실제로 무엇을 주는지(서버에서 `python -m bot.abroad_quarters`).

## 🧪 실험실 (`tests/test_lab_20261226.py`)
- 물체마다 부품이 있고 부품마다 물체가 있다 · 부품이 가리키는 분야와 이름 적은 회사가 산업분석·AI 5단·휴머노이드 명부에 실제로 있다 · 단계가 부르는 부품이 그 단계에 보인다.
- 설명과 모형의 일치: 하이브리드 본딩 5단계는 절연막만 닿고 구리는 떨어져 있으며 6단계에서 구리가 닿는다 · 랙은 컴퓨트 18·스위치 9·전원 8단.
- 실험실 부품에 그 부품을 만들지 않는 회사가 섞이지 않는지, 적어 둔 회사 이름이 자료에 있는지
- 하이브리드 본딩과 HBM 관통 구멍(TSV)은 단계마다 그 일을 하는 회사만 나온다(전공정 장비 전체를 잇지 않는다) · 부품마다 볼 것이 다르다.
- 회사는 근거 자료의 순서 그대로, 매출이 두 곳 미만이면 가운데값을 말하지 않는다 · 3D 라이브러리는 한 번만 복사 · 인라인 모듈 문법(`node --check`) · 카메라가 재는 모형 크기(누운 원통) · 새로 들어온 회사·최근 소식·새 분야 안내(화면 코드가 그린 글까지).
못 보는 것: 실제로 어떻게 보이는지(브라우저 화면 확인은 손으로 했다).
