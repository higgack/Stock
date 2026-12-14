"""FCF 정확도 감사 — 값이 맞는가 · 세 화면이 같은 값을 보는가.

읽기 전용·LLM 0·₩0. **전 시장**.

⚠️ 왜 필요한가(사용자 2026-08-21): "FCF 를 제대로 계산 or 가져오고 있는지,
이를 제대로 재무재표탭과 분기실적탭에 반영하고 있는지 … 이건 숫자를 내가
판단하기 어려운 영역이라서". 사람이 눈으로 못 재는 값은 **기계가 재야 한다**.

FCF 는 한 종목에 대해 **세 화면**에 실린다:
  · 밸류에이션 탭 분기·연간 재무추이 표 — KR 은 DART 현금흐름표
  · 재무제표 탭 수익성 추이 차트     — 전 시장 yfinance 현금흐름표
  · 분기실적 탭 인포그래픽 FCF 차트  — KR=DART · 그 외=yfinance
원천이 둘이라 **정의 차이로 값이 갈릴 수 있다**(#34 같은 이름 다른 시리즈).
그걸 가정하지 않고 **잰다**.

검사 다섯:
  ① 재계산  — 화면 값이 그 화면의 재료로 다시 계산한 값과 같은가
  ② 교차출처 — 같은 기간의 DART FCF 와 yfinance FCF 차이(KR)
  ③ 표면일치 — 인포그래픽과 밸류에이션 표가 같은 payload 를 보는가
  ④ 검산    — 회계연도에 맞춘 분기 4개 합 == 연간(#99 창 정렬)
  ⑤ 누적냄새 — 단조 증가 + 마지막 분기 ≈ 연간

⚠️ 프로브는 **화면이 쓰는 그 경로**를 그대로 부른다 — 재구현하면 제품과
다른 걸 잰다(#35). 그래서 값 수집은 전부 제품 함수 호출이다.

사용:
    cd ~/stock && .venv/bin/python -m bot.scripts.fcf_audit 004370.KS AAPL 7203.T
    # 인자 없으면 관심종목에서 시장을 섞어 몇 개
"""

from __future__ import annotations

import argparse
import sys
import time as _time

_AUDIT_VER = 5
# 스냅샷이 빈 응답(None)이면 한 번 더 묻기 전 기다리는 초 — 대량 조회의 레이트리밋을
# '죽은 데이터' 로 오보하지 않게(#21). 그래도 비면 판정 불가로 두고, 종목 다수가
# 비는 날만 원천 차단으로 ❌ 를 올린다(`snapshot_block_line`).
_SNAP_RETRY_SEC = 20.0
_GAP_OK = 1.0        # 교차출처 허용 차이(%) — 정의가 같으면 소수점까지 맞는다
_SUM_OK = 5.0        # 분기합 vs 연간 허용 차이(%)
_BASIS_OK = 1.0      # CAPEX 구성 항등식(|yfCAPEX| = 유형+무형) 허용 차이(%)


def _pct(a, b) -> float | None:
    """|a−b| / |b| × 100. b 가 0/None 이면 None(판정불가)."""
    if a is None or b is None or not b:
        return None
    return abs(a - b) / abs(b) * 100.0


def _axis_tally(axes) -> str:
    """축 이름 목록 → `②교차출처(분기)×2 · ④검산` (빈도순). 순수."""
    from collections import Counter
    # ⚠️ `str(a)` — 축이 str 이 아니면 join 이 TypeError 를 던지고,
    # `main()` 은 이걸 `audit_one` 의 try/except **밖**에서 부르므로 종목
    # 하나 때문에 주간 FCF 감사가 통째로 죽는다(독립 리뷰 실측).
    return " · ".join(f"{a}×{n}" if n > 1 else str(a)
                      for a, n in Counter(axes or []).most_common())


def verdict_line(bad: int, unknown: int, bad_axes=None,
                 unknown_axes=None) -> str:
    """종목 하나의 **요약** 한 줄. 순수 — 값으로 고정한다(#41).

    ⚠️ ❌ 글리프를 **한 자도** 쓰지 않는다(설명 문구에도). 이 줄은 위
    판정들의 **재진술**이고, 결함은 이미
    `① 재계산 ❌ …` 처럼 이름과 함께 나갔다. 여기에 ❌ 를 또 쓰면
    `audit_sweep._findings` 가 같은 결함을 두 번 세고(#45 총계와 소계가
    다른 모집단), 하필 **직전 섹션 제목**이 붙어 엉뚱한 축을 지목한다 —
    2026-09-07 결산 실측: 098070.KQ 는 결함이 ① 재계산 하나뿐인데
    `[② 교차출처(DART ↔ yfinance)] 판정: ❌ 불일치 1건` 이 따로 떴다.
    요약은 **세기만** 하고 이름은 위 줄이 댄다(#250 · #268).
    """
    if not bad and not unknown:
        return "✅ 이상 없음"
    # ⚠️ 건수만 말하면 "어느 축이?" 를 사람이 전체 로그를 열어 찾아야 한다
    # — 갈래마다 처방이 다르다(#82).
    # ⚠️ **못 보는 축**(#274): 이 줄은 ❌ 를 안 쓰므로(하드 제약, #289)
    # `audit_sweep._findings` 가 ❌ 줄만 수집하는 알림 경로에는 **실리지
    # 않는다**. 축 이름은 로그를 여는 사람에게만 닿는다 — 알림에 실으려고
    # 여기에 ❌ 를 넣으면 #289 가 그대로 재발한다.
    u = _axis_tally(unknown_axes)
    if not bad:
        return f"❓ 판정불가 {unknown}건" + (f" — {u}" if u else "")
    tail = f" (판정불가 {unknown}건{f' — {u}' if u else ''})" if unknown else ""
    b = _axis_tally(bad_axes)
    return (f"불일치 {bad}건{f' — {b}' if b else ''} — 위 결함 줄 참조{tail}")


def _mark(gap: float | None, tol: float, explained: str = "") -> str:
    """차이 → 판정 글자. `explained` 가 있으면 허용치를 넘어도 ✅ 이고
    **사유를 그 줄에 붙인다** — 설명된 차이와 조용한 차이를 가른다(#182).

    ⚠️ 차이의 **크기는 그대로 찍는다**. 설명이 붙었다고 사실을 지우면
    여유로 사실을 덮는 것이다(#41)."""
    if gap is None:
        return "❓ 판정불가"
    ok = gap <= tol or bool(explained)
    return ("✅" if ok else "❌") + f" 차이 {gap:.2f}%" + explained


def q_end(year: int, quarter: int) -> str:
    """DART 분기 → 달력 분기말(yfinance period 와 맞추기 위한 키).

    ⚠️ 12월 결산이 아닌 회사는 이 매핑이 틀린다 — 그래서 **맞는 기간이
    없으면 비교를 건너뛴다**(억지로 맞추면 #99 의 오보가 된다)."""
    return {1: f"{year}-03-31", 2: f"{year}-06-30",
            3: f"{year}-09-30", 4: f"{year}-12-31"}.get(quarter, "")


_Q_BACK = {"03-31": ("12-31", -1), "06-30": ("03-31", 0),
           "09-30": ("06-30", 0), "12-31": ("09-30", 0)}


def prev_quarter_end(period: str) -> str | None:
    """분기말 → **직전 분기말**. 형식을 모르면 None(추정하지 않는다)."""
    if len(period) != 10 or period[4] != "-":
        return None
    md = _Q_BACK.get(period[5:])
    if not md:
        return None
    try:
        y = int(period[:4])
    except ValueError:
        return None
    return f"{y + md[1]}-{md[0]}"


def missing_for_window(annual_period: str, have: set) -> list[str]:
    """그 회계연도 4분기 중 **원천이 안 준 분기**. 못 세면 빈 리스트.

    ⚠️ '검산 생략'만 말하면 원인을 사람이 짐작하게 된다(#82 '없음'만 말하는
    진단은 추측을 부른다) — 어느 분기가 비었는지 이름으로 말한다."""
    out, p = [], annual_period
    for _ in range(4):
        if p is None:
            return []
        if p not in have:
            out.append(p)
        p = prev_quarter_end(p)
    return out


def bundled_intangible(dart_fin: dict | None, yf_row: dict | None):
    """yfinance `CAPEX` 가 **묶어 온** 무형자산취득 크기(못 재면 None).

    2026-09-21 일일 감사가 181710.KS 를 8기간(분기 5·연간 3) 전부 ❌ 로
    찍었는데, 재료를 맞춰 보니 여덟 줄 모두
    `|yf CAPEX| = DART 유형 + 무형` 이고 `DART FCF − yf FCF = 무형` 이었다.
    즉 값이 틀린 게 아니라 **CAPEX 정의가 다르다** — 제품은 FnGuide 기준
    (유형만, #215 사용자 결정)이고 yfinance 는 무형을 묶는다.

    ⚠️ 뜻을 추측하지 않는다 — **항등식이 설 때만** 그 무형 크기를 돌려준다
    (#106). 무형이 0 이거나 재료가 없으면 None 이라, '묶였는지 모르는' 경우는
    설명되지 않고 종전대로 ❌ 로 남는다(#165 재지 않은 것을 사유로 쓰지 말 것).
    """
    from bot.fcf import _CAPEX_NAMES, _first, dart_capex, dart_intangible
    tang = dart_capex(dart_fin)
    intan = dart_intangible(dart_fin)          # 계정명은 `bot.fcf` 상수가 쥔다
    cap = _first(yf_row or {}, _CAPEX_NAMES)
    if tang is None or intan is None or cap is None or not intan:
        return None
    both = tang + intan                        # `tang`·`intan` 둘 다 ≥ 0 이고
    if abs(abs(cap) - both) > _BASIS_OK / 100.0 * both:   # intan > 0 이라 both > 0
        return None
    return intan


def basis_note(dart_fin: dict | None, yf_row: dict | None, v, y):
    """교차출처 차이가 **CAPEX 정의차로 전부 설명되나** → (설명됨, 문구).

    ⚠️ 이건 tautology 가 아니다(#291·#293) — 좌변 재료는 DART(OCF·유형·무형)
    이고 우변은 yfinance(OCF·CAPEX)다. 잔차가 0 이 되려면 두 OCF 가 같고
    **동시에** yfinance CAPEX 의 구성이 유형+무형이어야 하므로, 옛 판보다
    오히려 더 많은 것을 잰다(CAPEX 구성까지).

    ⚠️ 설명이 서면 ✅ 다 — 이 차이는 우리가 고칠 수 있는 것이 아니고(산식은
    사용자가 정한 FnGuide 기준이며 yfinance 는 무형을 따로 주지 않는다),
    못 고칠 ❌ 가 매일 오면 진짜 ❌ 를 가린다(#260·#182). 화면은 이미 두 탭이
    서로를 가리키며 원천과 산식을 밝힌다(#102·#186·#220).
    """
    g = _pct(v, y)
    if g is None or g <= _GAP_OK:
        # 설명할 차이가 없다 — 정상 행마다 문구가 붙으면 소음이다(#25·#260).
        return False, ""
    ig = bundled_intangible(dart_fin, yf_row)
    if ig is None:
        return False, ""
    r = _pct(v - ig, y)
    if r is None or r > _GAP_OK:
        return False, ""
    # ⚠️ 유형은 **제품이 쓰는 그 값**(`dart_capex`)을 적는다 — 여기서 계정을
    # 다시 고르면 화면과 갈린다(#38·#215 가 고친 그 갈라짐).
    # ⚠️ 왼쪽 숫자는 **원천이 준 yfinance CAPEX** 다. 첫 판은 `유형 + 무형`
    # (전부 DART 파생)을 적고 라벨만 "yf CAPEX" 라 붙여, 등식이 구조상 항상
    # 맞아 **아무것도 검산되지 않았다**(독립 리뷰 실측: 504.9억을 500.0억이라
    # 적었다). 틀린 라벨은 라벨이 없는 것보다 나쁘다(#292·#202·#33).
    from bot.fcf import _CAPEX_NAMES, _first, dart_capex
    tang = dart_capex(dart_fin)
    cap = abs(_first(yf_row or {}, _CAPEX_NAMES))
    return True, (f" — CAPEX 정의차(yf CAPEX {cap / 1e8:,.1f}억 ≈ "
                  f"유형 {tang / 1e8:,.1f} + 무형 {ig / 1e8:,.1f}) · "
                  f"보정 후 {r:.2f}%")


def _materials(dart_fin: dict, yf_row: dict) -> str:
    """불일치 기간의 **재료를 나란히** — 어느 구성요소가 다른지 한 줄로.

    ⚠️ "2.75% 차이"만 찍으면 다음에 뭘 볼지 사람이 짐작하게 된다(#93 숫자는
    행동으로 이어질 때만 쓸모가 있다). 무형자산취득이 원인인지, 원천이 FCF
    를 직접 준 것인지, 연도별 정정(restatement)인지가 여기서 갈린다.
    """
    from bot.fcf import _CAPEX_NAMES, _FCF_NAMES, _OCF_NAMES, _first

    def _e(v):
        return "—" if v is None else f"{float(v) / 1e8:,.1f}억"
    d = (f"DART OCF {_e(dart_fin.get('영업활동현금흐름'))} · "
         f"유형 {_e(dart_fin.get('유형자산취득'))} · "
         f"무형 {_e(dart_fin.get('무형자산취득'))}")
    direct = _first(yf_row, _FCF_NAMES)
    y = (f"yfinance OCF {_e(_first(yf_row, _OCF_NAMES))} · "
         f"CAPEX {_e(_first(yf_row, _CAPEX_NAMES))}"
         + (f" · FCF직접 {_e(direct)}" if direct is not None else ""))
    return "↳ " + d + "  ||  " + y


def recompute_dart(fin: dict) -> float | None:
    """DART 재료로 FCF 를 **다시** 계산 — 화면 값과 대조용.

    ⚠️ CAPEX 선택은 `bot.fcf.dart_capex` **단일 출처**를 부른다. 예전엔 여기서
    `유형+무형` 을 더했는데 #215 가 화면을 `유형만` 으로 좁힌 뒤 감사만 옛
    산식에 남아, 정상 종목 098070.KQ 를 4분기 전부 ❌ 로 찍었다(차이가 정확히
    그 분기 무형자산취득, 2026-09-07). 감사가 산식을 **재구현**하면 제품과
    다른 기준선을 비교한다(#169·#35).

    ⚠️ **감사 축으로는 쓰지 않는다.** `get_quarterly_series` 가 반환 직전에
    `_attach_fcf` 로 같은 재료·같은 식으로 그 dict 를 채우므로, 그 결과를
    이 함수로 다시 계산해 대조하면 **구조상 영원히 일치**한다(2026-09-07
    독립 리뷰 실측). 남은 용도는 **원본 재료에서 직접** 만들어 보는
    진단(`scripts.fcf_probe`)이다 — 거기선 화면 dict 가 아니라 DART 계정을
    받으므로 tautology 가 아니다."""
    from bot.fcf import dart_capex, fcf_from_parts
    capex = dart_capex(fin)
    if capex is None:
        return None
    return fcf_from_parts(fin.get("영업활동현금흐름"), capex)


def _yf_rows(snap: dict, kind: str) -> list[tuple[str, dict]]:
    cf = ((snap or {}).get("financials") or {}).get("cash_flow") or {}
    rs = [r for r in (cf.get(kind) or []) if isinstance(r, dict)]
    return sorted(((str(r.get("period", ""))[:10], r) for r in rs),
                  key=lambda x: x[0])


def no_cf_reason(snap: dict | None) -> str | None:
    """현금흐름표 행이 0일 때 **스냅샷 자체는 받았나**를 가른다.

    시세(현재가)가 안 왔으면 수집이 실패한 것이라 None(= ❌ 갈래).
    시세가 왔으면 원천이 표를 안 준 것이므로 그 사실을 문장으로 돌려준다.
    """
    snap = snap or {}
    price = snap.get("current_price")
    if not price:
        return None
    fins = snap.get("financials") or {}
    ftd = snap.get("first_trade_date") or ""
    px = f"{price:,}" if isinstance(price, (int, float)) else str(price)
    fact = f"스냅샷은 받음(현재가 {px}" + (f" · 상장 {ftd}" if ftd else "") + ")"
    if not fins:
        return f"원천(야후)이 재무제표를 아직 주지 않음 — {fact} · 신규 상장이면 첫 정기보고서 전일 수 있다"
    return f"손익·재무상태표는 왔는데 현금흐름표만 원천에 없음 — {fact}"


def yf_info_probe(tk: str) -> str:
    """빈 스냅샷 한 종목을 야후에 직접 물어 갈래를 한 문장으로(판정 근거 = 원문, #82).

    `.info` 만 막혔는지(일봉은 온다), 야후 전체가 막혔는지(일봉도 0행), 예외인지를 가른다.
    처방이 다르다 — `.info` 만이면 yfinance 판·야후 쿠키 문제, 전체면 IP 차단·레이트리밋.
    """
    try:
        import yfinance as yf
    except Exception as exc:                                   # noqa: BLE001
        return f"직접 확인 불가: yfinance import 실패 {type(exc).__name__}"
    ver = getattr(yf, "__version__", "?")
    t = yf.Ticker(tk)
    try:
        info = t.info or {}
        info_s = ("빈 응답" if not info else
                  f"키 {len(info)}개 · quoteType {info.get('quoteType')!r}")
    except Exception as exc:                                   # noqa: BLE001
        info_s = f"예외 {type(exc).__name__}: {str(exc)[:90]}"
    try:
        n = len(t.history(period="5d"))
        hist_s = f"일봉 {n}행"
    except Exception as exc:                                   # noqa: BLE001
        n, hist_s = None, f"일봉 예외 {type(exc).__name__}: {str(exc)[:60]}"
    if n:
        why = "→ 일봉은 오고 .info 만 비었다(야후 종목정보 경로·yfinance 판 문제)"
    elif n == 0:
        why = "→ 일봉도 0행 — 야후 전체가 막혔을 수 있다(IP 차단·레이트리밋)"
    else:
        why = "→ 일봉 조회도 예외 — 야후 접속 자체를 확인"
    return f"직접 확인({tk}): yfinance {ver} · .info {info_s} · {hist_s} {why}"


def snapshot_block_line(empty: list, n: int) -> str:
    """종목 다수가 빈 스냅샷이면 원천 차단 ❌ 한 줄(아니면 빈 문자열).

    종목 하나의 빈 응답은 판정 불가(❓)지만, 절반 넘게 비면 원천이 막힌 것이라
    화면 전체가 같은 빈칸이다 — 그건 고칠 대상이다(#54·#260). 대상 종목을 줄에
    싣는다(#356).
    """
    if n <= 0 or len(empty) < 2 or len(empty) * 2 <= n:
        return ""
    return (f"[yfinance] ❌ 스냅샷 빈 응답 {len(empty)}/{n}종목 — 원천 차단·레이트리밋 의심"
            f"({', '.join(empty[:8])}{' …' if len(empty) > 8 else ''})")


def mark_finding(tk: str, line: str) -> str:
    """결함(❌) 줄에 종목을 붙인다. 이미 있거나 결함이 아니면 그대로."""
    if "❌" not in line or tk in line:
        return line
    return f"[{tk}] {line}"


def audit_one(tk: str, dart, years: int = 3) -> dict:
    """한 종목 감사 → {"lines", "bad", "unknown", "bad_axes", "unknown_axes"}.

    `*_axes` 는 그 카운터를 올린 **축 이름**이라 `len(bad_axes) == bad` 가
    항상 참이다(같은 분기에서 함께 올린다 — 총계와 소계가 다른 모집단을
    세면 갈라진다, #45).
    """
    from bot.fcf import cumulative_smell, fcf_from_row
    from bot.market import detect_market
    from bot.scripts.fcf_probe import fiscal_window
    from bot.stock_snapshot import collect_stock_snapshot

    mkt = detect_market(tk.upper()) or "?"
    out: list[str] = []
    bad = unknown = 0
    bad_axes: list[str] = []
    unknown_axes: list[str] = []

    def say(s):
        # ⚠️ 결함 줄엔 **어느 종목인지** 붙인다 — 안 붙이면 sweep 이 바로 위
        # 줄을 섹션으로 집어 `[③ 두 화면이…] ① 재계산 ❌` 처럼 종목이 없는
        # 보고가 된다(2026-08-31 실측). 감사는 무엇을 보고 말하는지 출처를
        # 같이 찍어야 한다(#114).
        out.append(mark_finding(tk, s))

    def flag(ok: bool | None, axis: str):
        """축 판정 하나를 집계 — **어느 축인지 같이 남긴다**.

        ⚠️ 예전엔 카운터만 올려서 요약이 `판정불가 1건` 이라고만 말했고,
        어느 축이 판정 불가였는지는 전체 로그를 따로 열어야 알 수 있었다
        (2026-09-07 사용자 질문: "② 교차출처 ❌ 불일치 1건도 확인해줘").
        갈래마다 처방이 다르므로 이름을 대야 한다(#82) — 계산해 둔 판정을
        표시까지 배선하지 않으면 없는 것과 같다(#123·#129·#189·#228).
        """
        nonlocal bad, unknown
        if ok is None:
            unknown += 1
            unknown_axes.append(axis)
        elif not ok:
            bad += 1
            bad_axes.append(axis)

    say(f"── {tk}  [{mkt}]")
    snap = collect_stock_snapshot(tk, use_cache=False)
    snap_empty = False
    # 네이버 폴백 스냅샷(`info_source_note`)도 야후 `.info` 빈 응답이다 — 재무표가
    # 없어 '신규 상장' 사유로 읽히고 원천 차단 계수에서 빠지지 않게 같은 갈래로 센다.
    if snap is None or snap.get("info_source_note"):
        # ⚠️ 2026-11-23 결산 ❌ 4건(BDX·0162D0.KQ·2914.T·3443.TW)이 전부 이 갈래였다 —
        # `.info` 가 빈 응답이면 수집기가 None 을 준다. 필수 모듈 누락은 배너가 이미
        # 막으므로(#132) 남는 원인은 원천의 빈 응답이다 — 한 번 더 묻는다(#21).
        _time.sleep(_SNAP_RETRY_SEC)
        snap = collect_stock_snapshot(tk, use_cache=False)
        snap_empty = snap is None or bool(snap.get("info_source_note"))
    snap = snap or {}
    yq, ya = _yf_rows(snap, "quarterly"), _yf_rows(snap, "annual")

    # ── 재무제표 탭(전 시장 공통) — 화면이 쓰는 그 행에서 그대로 뽑는다
    say("  [재무제표 탭] yfinance 현금흐름표")
    yq_fcf = {p: fcf_from_row(r) for p, r in yq}
    ya_fcf = {p: fcf_from_row(r) for p, r in ya}
    for p, v in list(ya_fcf.items())[-years:]:
        say(f"     연 {p}  " + (f"{v:,.0f}" if v is not None else "— 재료없음"))
    for p, v in list(yq_fcf.items())[-5:]:
        say(f"     분 {p}  " + (f"{v:,.0f}" if v is not None else "— 재료없음"))
    # ① 재계산 — **원천이 직접 준 FCF** 를 우리가 재료로 만든 `OCF−|CAPEX|`
    # 와 대조한다. 두 값이 서로 **다른 입력**에서 오므로 이 축은 실제로
    # 무언가를 잰다.
    # ⚠️ 옛 판은 정반대였다 — 직접 제공분을 건너뛰고 **파생분만** 다시
    # 계산했는데, 파생분의 `fcf_from_row` 는 정의상 `fcf_from_parts` 그
    # 자체라 영원히 일치했다(독립 리뷰 실측: 4,589행 비교 · 불일치 0건,
    # CAPEX 를 흔든 대조군은 3,023건 → 검사가 눈먼 게 아니라 **구조상
    # 같았다**). #291 이 같은 날 DART 축에서 지운 tautology 가 yfinance
    # 쌍둥이에 그대로 남아 있었다 — 두 경로를 합치거나 파생값을 대조할
    # 땐 "이 대조가 여전히 무언가를 재나"를 먼저 답할 것(#54·#291).
    from bot.fcf import _CAPEX_NAMES, _FCF_NAMES, _OCF_NAMES, _first
    from bot.fcf import fcf_from_parts as _parts
    from bot.fcf import missing_reason as _why_row
    _re_bad: list[str] = []
    # ⚠️ 건너뛴 행을 **행마다 한 줄씩** 모은다 — 총계를 이 리스트에서
    # 파생시키면 소계와 총계가 갈릴 수 없다(#45). 사유 문구는 화면 각주와
    # 같은 `bot.fcf.missing_reason` 에서 온다(복제하면 갈라진다, #38).
    _skips: list[str] = []
    _re_n = 0
    for p, r in yq + ya:
        # 원천이 준 FCF 를 빼고 물으면 **재료만으로 만들 수 있나**를 답한다
        why = _why_row({k: v for k, v in r.items() if k not in _FCF_NAMES})
        if why:
            _skips.append(f"재료 부족 — {why}")
            continue
        direct = _first(r, _FCF_NAMES)
        if direct is None:
            _skips.append("원천이 FCF 를 직접 주지 않음(우리가 만든 값뿐이라"
                          " 대조 상대가 없다)")
            continue
        _p = _parts(_first(r, _OCF_NAMES), _first(r, _CAPEX_NAMES))
        g = _pct(float(direct), _p)
        if g is None:
            # ⚠️ 분모가 0 이면 비율이 없다 — 그걸 `_re_n` 에 세면 판정
            # 불가가 조용히 통과가 된다(#54). 세지 말고 사유로 남긴다.
            _skips.append("OCF−|CAPEX| 가 0 이라 비율 대조 불가")
            continue
        _re_n += 1
        if g > _GAP_OK:
            _re_bad.append(f"{p} {g:.2f}%")
    # ⚠️ **대조 0건은 통과가 아니다**(#54). 2026-08-22 실측: VM 에서 venv
    # 밖 인터프리터로 돌려 yfinance 가 없자 스냅샷이 통째로 비었는데
    # `① 재계산 ✅ 전 기간 일치` 가 찍혔다 — 감사가 거짓 안심을 준 것.
    if snap_empty:
        # 원천이 그 종목에 빈 응답을 두 번 준 것이다 — 우리가 고칠 것이 없는 ❌ 가
        # 매일 오면 진짜 ❌ 를 가린다(#260). 종목 다수가 비는 날(원천 차단)은
        # `main` 이 한 줄로 ❌ 를 올린다(#54 — 판정 불가를 통과로 굽지 않는다).
        say(f"     ① 재계산 ❓ 대조 대상 없음 — yfinance 스냅샷이 빈 응답"
            f"({_SNAP_RETRY_SEC:.0f}초 뒤 다시 물어도 빈 응답 · 필수 모듈은 배너에서 확인됨)")
        flag(None, "①재계산(yf)")
    elif not yq and not ya and no_cf_reason(snap) is None:
        _keys = ", ".join(sorted(snap)[:8]) or "없음"
        say("     ① 재계산 ❌ 대조 0건 — 스냅샷은 왔는데 현재가·현금흐름표가 둘 다 없다"
            f"(받은 칸: {_keys})")
        flag(False, "①재계산(yf)")
    elif not yq and not ya:
        # ⚠️ 스냅샷은 받았는데(시세가 온다) 원천이 현금흐름표를 안 준 경우다
        # — 신규 상장사는 첫 정기보고서 전이라 원천에 표 자체가 없다
        # (2026-11-16 결산 ❌ 0162D0.KQ 동원파츠). 우리가 고칠 것이 없는
        # ❌ 가 매일 오면 진짜 ❌ 를 가리므로(#260) 판정 불가로 두고
        # 사실(시세·상장일)을 같은 줄에 싣는다(#356). 수집 실패는 위 ❌ 그대로.
        say(f"     ① 재계산 ❓ 대조 대상 없음 — {no_cf_reason(snap)}")
        flag(None, "①재계산(yf)")
    elif not _re_n:
        # ⚠️ 행은 받았는데 **한 건도 대조하지 않은** 경우다. 2026-09-07 VM
        # 실측(098070.KQ)에서 옛 판이 이 자리를 `✅ 전 기간 일치(0건)` 이라
        # 찍었다 — 아무것도 안 잰 자리가 통과로 보고된 것이다(#54).
        # 사유는 뭉뚱그리지 말고 **갈래로** 적는다(#82·#292).
        say(f"     ① 재계산 ❓ 대조 대상 없음 — 받은 {len(_skips)}행: "
            f"{_axis_tally(_skips)}")
        flag(None, "①재계산(yf)")
    else:
        # ⚠️ '전 기간' 이라 적으면 **건너뛴 행을 뺀 모집단**을 전체인 것처럼
        # 말한다(#45) — 대조한 수와 제외한 수를 같이 적는다.
        say("     ① 재계산 "
            + (f"✅ 원천 FCF ↔ OCF−|CAPEX| 일치 {_re_n}건"
               if not _re_bad else f"❌ 불일치 {_re_bad}")
            + (f" · 대조 제외 {len(_skips)}행" if _skips else ""))
        flag(not _re_bad, "①재계산(yf)")
    # ④ 검산(회계연도 정렬)
    win = fiscal_window(list(yq_fcf.items()), list(ya_fcf.items()))
    if win:
        fy, vals, a = win
        g = _pct(sum(vals), a)
        say(f"     ④ {fy} 분기합 {sum(vals):,.0f} vs 연간 {a:,.0f} "
            + _mark(g, _SUM_OK))
        flag(None if g is None else g <= _SUM_OK, "④검산")
    else:
        _last_a = next((p for p, v in reversed(list(ya_fcf.items()))
                        if v is not None), "")
        _miss = missing_for_window(_last_a, {p for p, v in yq_fcf.items()
                                             if v is not None})
        say("     ④ ❓ 검산 생략 — "
            + (f"FY말 {_last_a} 창에서 원천이 안 준 분기: "
               f"{', '.join(_miss)}" if _miss
               else "연간 기준일과 맞는 분기 시계열이 없다")
            + " (yfinance 는 분기 현금흐름을 5개 안팎만 준다)")
        flag(None, "④검산")
    # ⑤ 누적냄새 — ⚠️ 판정에 쓸 값이 없으면 **✅ 가 아니다**(#54).
    # `cumulative_smell` 은 값 3개 미만이면 None(판단보류)을 주는데, 그걸
    # "냄새 없음"으로 찍으면 데이터가 통째로 빈 종목이 통과한다.
    _sm_vals = [v for _p, v in list(yq_fcf.items())[-4:] if v is not None]
    if len(_sm_vals) < 3:
        say(f"     ⑤ ❓ 판정 불가 — 분기 FCF 가 {len(_sm_vals)}개뿐"
            "(3개 이상 있어야 누적 여부를 가른다)")
        flag(None, "⑤누적냄새(yf)")
    else:
        sm = cumulative_smell(
            [v for _p, v in list(yq_fcf.items())[-4:]],
            next((v for _p, v in reversed(list(ya_fcf.items()))
                  if v is not None), None))
        say("     ⑤ " + (f"❌ 누적 오염 의심: {sm}"
                         if sm else f"✅ 누적 냄새 없음({len(_sm_vals)}분기)"))
        flag(not sm, "⑤누적냄새(yf)")

    from bot.dart_client import dart_ready
    # ⚠️ `not dart` 가 아니다 — 호출부는 KR 이면 늘 `get_dart()` 를 넘기고
    # 그건 키가 없어도 참이라, 키 없는 날 아래 ③payload 로 오보했다(#427).
    if mkt != "KR" or not dart_ready(dart):
        # 비-KR 은 인포그래픽도 같은 yfinance 현금흐름을 쓴다 — 원천이
        # 하나뿐이라 교차출처 비교 대상이 없다(그 사실을 말한다, #82).
        say("  [분기실적 탭] 비-KR 은 재무제표 탭과 **같은 원천**"
            "(yfinance) — 교차출처 검사 대상 없음"
            if mkt != "KR" else "  ❓ DART_API_KEY 없음 — KR 경로 판정 불가")
        if mkt == "KR":
            # ⚠️ 여기는 ③ payload 축이 아니다 — DART 클라이언트가 **아예
            # 없어** KR 경로 전체를 못 탄 것이다. `③payload` 라고 적으면
            # 운영자를 `get_quarterly_series` 로 보내는데 진짜 원인은
            # 자격증명이다. 틀린 라벨은 라벨이 없는 것보다 나쁘다(#82·#187b).
            flag(None, "DART경로(키 없음)")
        return {"lines": out, "bad": bad, "unknown": unknown,
            "bad_axes": bad_axes, "unknown_axes": unknown_axes,
            "snap_empty": snap_empty}

    # ── 밸류에이션 탭 · 분기실적 탭(KR) — 둘 다 이 시계열 하나를 본다
    from bot.dart_quarterly import get_quarterly_series
    qs = get_quarterly_series(dart, tk, n=5) or []
    say("  [밸류에이션 탭 · 분기실적 탭] DART 현금흐름표")
    say("     ③ 두 화면이 같은 payload(get_quarterly_series)를 본다 ✅"
        if qs else "     ③ ❓ 분기 시계열 없음")
    if not qs:
        flag(None, "③payload")
        return {"lines": out, "bad": bad, "unknown": unknown,
            "bad_axes": bad_axes, "unknown_axes": unknown_axes,
            "snap_empty": snap_empty}
    # ① 누적 오염(DART 분기) — 이 경로가 실제로 앓았던 병이다(#96: DART
    # 현금흐름은 연초부터의 **누적**이라 그대로 실으면 분기 칸에 누적이
    # 앉는다. 농심 25.4Q 가 FY2025 와 완전히 같았다).
    #
    # ⚠️ 예전엔 여기서 화면 dict 를 `recompute_dart` 로 **다시 계산**해
    # 대조했다. 그건 구조상 **영원히 일치**한다 — `get_quarterly_series` 는
    # 반환 직전에 `_attach_fcf` 로 그 dict 의 FCF 를 같은 재료·같은 식으로
    # 만들어 넣기 때문이다(2026-09-07 독립 리뷰가 2,000회 시행으로 실측,
    # 불일치 0건). 늘 ✅ 를 찍는 축은 판정이 아니라 **거짓 안심**이다
    # (#54 대조 0건은 통과가 아니다 · #41 여유로 사실을 덮지 말 것).
    # 그래서 재계산이 아니라 **시계열 모양**을 본다 — 화면이 만든 값
    # 그대로를 읽으므로 감사가 제품을 재구현하지도 않는다(#169·#35).
    _q_fcf = [(q.get("financials") or {}).get("FCF") for q in qs]
    for q, v in zip(qs, _q_fcf):
        say(f"     {q.get('label', '?'):<7} "
            + (f"{v / 1e8:,.0f}억" if v is not None else "— 재료없음"))
    import datetime as _dt0
    _ann = ((dart.get_normalized_financials(tk, year=_dt0.date.today().year - 1)
             or {}).get("financials") or {}).get("FCF")
    _vals = [v for v in _q_fcf if v is not None]
    if len(_vals) < 3 or _ann is None:
        # ⚠️ 재료가 모자라면 ✅ 가 아니라 **판정 불가**다(#54·#41).
        say(f"     ① 누적오염 ❓ 판정 불가 — 분기 {len(_vals)}개"
            f"(3개 필요) · 연간 {'있음' if _ann is not None else '없음'}")
        flag(None, "①누적오염(DART)")
    else:
        _sm = cumulative_smell(_vals, _ann)
        say("     ① 누적오염 " + (f"❌ {_sm}" if _sm
                                else f"✅ 없음({len(_vals)}분기 · 연간 대조)"))
        flag(not _sm, "①누적오염(DART)")
    # ② 교차출처 — 같은 기간의 DART 값과 yfinance 값
    say("     ② 교차출처(DART ↔ yfinance)")
    _yqd, _yad = dict(yq), dict(ya)
    seen = 0
    for q in qs:
        v = (q.get("financials") or {}).get("FCF")
        p = q_end(q.get("year") or 0, q.get("quarter") or 0)
        y = yq_fcf.get(p)
        if v is None or y is None:
            continue
        seen += 1
        g = _pct(v, y)
        # ⚠️ 재료를 **같은 줄에** 싣는다(2026-09-14). 옛 판은 다음 줄에
        # 찍었는데, `audit_sweep._findings` 는 ❌ **한 줄만** 결산에 올리므로
        # 일일 결산이 `DART 24.8억 vs yfinance 22.7억 ❌ 차이 9.42%` 까지만
        # 말하고 **어느 구성요소가 갈렸는지는 버렸다** — 그러면 원인 규명이
        # 추측으로 시작된다(#356 한 줄만 올리는 구조면 그 줄이 자족해야
        # 한다 · #93 숫자는 행동으로 이어질 때만 쓸모가 있다).
        _fin, _row = q.get("financials") or {}, _yqd.get(p) or {}
        _expl, _why = basis_note(_fin, _row, v, y)
        _bad = (not _expl) and g is not None and g > _GAP_OK
        say(f"        {q.get('label')} ({p})  DART {v / 1e8:,.1f}억 vs "
            f"yfinance {y / 1e8:,.1f}억  " + _mark(g, _GAP_OK, _why)
            + ("  " + _materials(_fin, _row) if _bad else ""))
        flag(None if g is None else (_expl or g <= _GAP_OK), "②교차출처(분기)")
    if not seen and not yq:
        # yfinance 쪽 분기표가 아예 없으면 기간 키를 맞춰 볼 상대가 없다 — 그 사유는
        # ① 줄이 이미 말한다. 같은 결측을 ❌ 로 한 번 더 세지 않는다(#289).
        say("        ❓ 대조 상대 없음 — yfinance 분기 현금흐름표가 없다(① 줄 참조)"
            f" · DART 분기 {sum(1 for q in qs if (q.get('financials') or {}).get('FCF') is not None)}개")
        flag(None, "②교차출처(분기)")
    elif not seen:
        # ⚠️ 대조 대상이 0건이면 '이상 없음'이 아니라 판정 실패다(#54).
        say("        ❌ 대조된 기간이 0건 — 기간 키가 안 맞는다"
            "(12월 결산이 아니거나 원천이 그 분기를 안 준다)")
        flag(False, "②교차출처(분기)")
    # 연간도 같은 방식으로
    import datetime as _dt
    yr = _dt.date.today().year
    for y0 in range(yr - 1, yr - 1 - years, -1):
        fin = ((dart.get_normalized_financials(tk, year=y0) or {})
               .get("financials") or {})
        v = fin.get("FCF")
        if v is None:
            continue
        p = f"{y0}-12-31"
        a = ya_fcf.get(p)
        if a is None:
            continue
        g = _pct(v, a)
        # 분기와 **같은 규약** — 형제를 안 고치면 연간 ❌ 만 재료 없이 나간다(#38).
        _row = _yad.get(p) or {}
        _expl, _why = basis_note(fin, _row, v, a)
        _bad = (not _expl) and g is not None and g > _GAP_OK
        say(f"        FY{y0} ({p})  DART {v / 1e8:,.1f}억 vs "
            f"yfinance {a / 1e8:,.1f}억  " + _mark(g, _GAP_OK, _why)
            + ("  " + _materials(fin, _row) if _bad else ""))
        flag(None if g is None else (_expl or g <= _GAP_OK), "②교차출처(연간)")
    return {"lines": out, "bad": bad, "unknown": unknown,
            "bad_axes": bad_axes, "unknown_axes": unknown_axes,
            "snap_empty": snap_empty}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FCF 정확도 감사(전 시장)")
    ap.add_argument("tickers", nargs="*")
    ap.add_argument("--limit", type=int, default=4)
    ap.add_argument("--years", type=int, default=3)
    args = ap.parse_args(argv)

    from bot.dart_client import _FIN_CACHE_VER, get_dart
    from bot.env_keys import env_source
    from bot.market import detect_market
    from bot.scripts.fcf_probe import _universe
    from bot.scripts.probe_progress import fmt_eta, stream_stdout
    stream_stdout()
    _t0 = _time.time()
    print(f"=== FCF 정확도 감사 v{_AUDIT_VER} (재무캐시 v{_FIN_CACHE_VER}) ===")
    print("① 재계산  ② 교차출처(DART↔yfinance)  ③ 표면일치  "
          "④ 분기합↔연간  ⑤ 누적냄새")
    print(f"허용 차이: 교차출처 {_GAP_OK}% · 검산 {_SUM_OK}% · "
          f"CAPEX 구성 항등식 {_BASIS_OK}%"
          " (교차출처 차이가 무형자산취득으로 전부 설명되면 ✅ · #396)")
    print(f"자격증명 DART_API_KEY={env_source('DART_API_KEY') or '없음'}")
    # ⚠️ **어느 파이썬으로 도는지 찍는다.** 2026-08-22 실측: venv 밖에서
    # 돌려 `yfinance` 가 없자 스냅샷이 통째로 비었는데 감사는 ✅ 를 찍었다
    # — 진단 도구가 제품과 **다른 환경**에서 돌면 결과가 거짓이 된다
    # (#23 '.env 를 안 읽는다' 의 인터프리터판).
    import sys as _sys
    print(f"인터프리터 {_sys.executable}")
    _missing = [m for m in ("yfinance",)
                if __import__("importlib.util", fromlist=["util"])
                .find_spec(m) is None]
    if _missing:
        print(f"❌ 필수 모듈 없음: {', '.join(_missing)} — 봇과 **같은**"
              " 인터프리터로 돌릴 것:")
        print("   cd ~/stock && .venv/bin/python -m bot.scripts.fcf_audit ASML")
        return 2
    print()

    tickers = args.tickers or _universe(args.limit)
    if not tickers:
        print("❌ 대상 없음")
        return 1
    dart = get_dart() if any(detect_market(t.upper()) == "KR"
                             for t in tickers) else None
    print(f"대상 {len(tickers)}종목 · 종목당 스냅샷을 새로 받는다 — "
          f"예상 {len(tickers) * 0.3:.0f}~{len(tickers) * 1.0:.0f}분")
    print("⚠️ `| tail` 로 받으면 끝날 때까지 한 줄도 안 보인다 — "
          "`| tee /tmp/fcf.log`\n")
    tot_bad = tot_unknown = 0
    empty: list[str] = []
    for _i, tk in enumerate(tickers, 1):
        try:
            r = audit_one(tk, dart, years=args.years)
        except Exception as exc:                               # noqa: BLE001
            print(f"── {tk}  ❌ 감사 실패 {type(exc).__name__}: {exc}\n")
            tot_bad += 1
            continue
        print("\n".join(r["lines"]))
        # ⚠️ py3.11 f-string 은 표현식 안에서 줄바꿈을 못 한다 — 먼저 만든다.
        _v = verdict_line(r["bad"], r["unknown"],
                          r.get("bad_axes"), r.get("unknown_axes"))
        print(f"  판정: {_v}"
              + f"  {fmt_eta(_i, len(tickers), _t0)}\n")
        tot_bad += r["bad"]
        tot_unknown += r["unknown"]
        if r.get("snap_empty"):
            empty.append(tk)
    _blk = snapshot_block_line(empty, len(tickers))
    if _blk:
        # 결산은 이 한 줄만 올린다 — '왜 비었나' 를 같은 줄에 싣는다(#356 · 2026-11-23·12-07
        # 두 번 연속 4/4 였는데 줄이 원인을 말하지 않았다).
        _blk += " · " + yf_info_probe(empty[0])
        # 전 종목에 대한 사실이라 제목을 따로 단다 — 안 달면 결산이 직전 종목의 ⑤
        # 줄을 섹션으로 붙인다(2026-12-14 실측, #292 틀린 라벨).
        print("── 원천 상태(전 종목)")
        print(_blk)
        tot_bad += 1
    print("=" * 60)
    print(f"종합: 불일치 {tot_bad}건 · 판정불가 {tot_unknown}건 "
          f"/ 종목 {len(tickers)}개")
    # ⚠️ 판정불가를 통과로 찍지 않는다(#41). 종료코드로도 갈라 준다.
    return 2 if tot_bad else (3 if tot_unknown else 0)


if __name__ == "__main__":
    sys.exit(main())
