"""PER 밴드 — **전 시장 공통** 계산기(가격 이력 + EPS 이력 → 밴드·표).

⚠️ 왜 자체계산인가(2026-08-22 조사). 외국 종목의 PER 밴드를 **완제품으로**
주는 무료 원천이 없다:
  · Yahoo Finance  — `trailingPE`/`forwardPE` **현재값만**, 과거 시계열 없음
  · FnGuide BandChart — `cmp_cd` 가 6자리 국내 종목코드라 KR 전용
  · Finviz / Alpha Vantage — 현재값만
  · Seeking Alpha / macrotrends / fullratio / stockcircle 등 — 과거 PER 을
    보여주지만 API 가 아니라 화면이고, 유료·로그인·ToS 문제가 있다
재료(가격·EPS)는 우리가 이미 받고 있으므로 **여기서 만든다**.

⚠️ 자체계산이 허용되는 자리인가(#32). "비교표에 자체계산을 넣지 말 것"의
경계는 **옆에 다른 출처가 놓이는가**다. 이 표는 한 종목의 단독 화면이라
같은 열에 남의 출처가 오지 않는다 — 규칙의 경계 안이다. 대신 표에 산식과
출처를 박아 무엇을 보고 있는지 밝힌다(#55).

정의:
  PER(t) = 주가(t) ÷ TTM EPS(t)
  TTM EPS(t) = 그 시점 **직전 4개 분기** 희석 EPS 합(연간만 있으면 그 해 EPS)
  밴드 = 관측된 PER 분포의 최고/중상/중하/최저 배수. 각 배수 × 현재 TTM EPS
        = 그 배수에서의 적정주가(FnGuide 밴드차트와 같은 읽는 법).

⚠️ EPS 가 0 이하인 시점은 **PER 을 만들지 않는다** — 적자 구간의 PER 은
음수이거나 무한대로 튀어 밴드를 통째로 망가뜨린다(빈칸이 낫다).
"""

from __future__ import annotations

import logging

log = logging.getLogger("bot.per_band")

# 밴드 4선의 분위수. FnGuide 는 VAL1=최고 … VAL4=최저 네 선을 쓴다 —
# 같은 읽는 법을 유지해 KR/비-KR 화면이 갈라지지 않게 한다(#38).
_BAND_Q = ((1.00, "최고"), (0.75, "중상"), (0.25, "중하"), (0.00, "최저"))


def _f(v):
    """숫자만 통과. NaN·문자열·bool 은 None."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x != x else x


def _months_between(a: str, b: str) -> int | None:
    """'YYYY-MM' 기준 개월 차. 파싱 실패는 None."""
    try:
        return ((int(b[:4]) - int(a[:4])) * 12
                + (int(b[5:7]) - int(a[5:7])))
    except (ValueError, IndexError):
        return None


def ttm_eps_series(eps_rows: list | None) -> list[tuple[str, float]]:
    """[(기간, 분기EPS)] → [(기간, TTM EPS)]. 4분기가 모이는 시점부터.

    ⚠️ **기간 오름차순**을 강제한다 — 원천이 최신부터 주는 일이 잦은데
    그대로 굴리면 TTM 이 미래를 포함한다(조용히 틀린다).

    ⚠️ **연속한 4분기일 때만** 더한다(2026-08-22 MSFT 실측). 시계열에 구멍이
    있으면 '최근 4개 가용 분기'는 12개월이 아니다 — MSFT 는 결산분기(6월)가
    빠져 15개월을 더하고 있었고, 화면의 산수는 전부 맞는데 값만 틀렸다.
    구멍이 있으면 그 시점은 **만들지 않는다**(빈칸이 틀린 값보다 낫다, #29).
    """
    rows = [(str(p), _f(v)) for p, v in (eps_rows or [])]
    rows = [(p, v) for p, v in rows if p and v is not None]
    rows.sort(key=lambda x: x[0])
    out: list[tuple[str, float]] = []
    for i in range(3, len(rows)):
        win = rows[i - 3:i + 1]
        span = _months_between(win[0][0], win[-1][0])
        if span is None or not (8 <= span <= 10):   # 4분기 = 끝점 간 9개월
            log.debug("per_band: TTM 건너뜀(%s~%s = %s개월)",
                      win[0][0], win[-1][0], span)
            continue
        out.append((win[-1][0], sum(v for _p, v in win)))
    return out


_TTM_ANNUAL_TOL = 0.15      # 희석주식수 변동분 — 연간 EPS ≠ 분기합(정확히는)


def ttm_annual_mismatch(ttm_rows: list, annual_rows: list,
                        tol: float = _TTM_ANNUAL_TOL) -> str | None:
    """**결산 시점 TTM 은 연간 EPS 와 같아야 한다** — 아니면 사유, 맞으면 None.

    ⚠️ 2026-08-22 KLAC 실측: TTM EPS 가 2.03 → 3.63 → 5.51 → 9.24 → **3.04**
    로 **매 6월(회계연도말)마다 붕괴**했다. 회계연도 누적처럼 움직인 것인데,
    산수는 전부 맞아 보여(주가÷EPS=PER) 눈으로는 안 잡힌다. 원인은 결산분기
    복원(`연간 − 3분기`)이 어긋난 것이고, 그 결과가 4개 시점을 연달아 오염시켜
    톱니가 된다.

    #138 에 **검산법으로만** 적어 둔 걸 제품 가드로 옮긴다 — 규율로 기억하면
    매번 진다. 어긋나면 호출부가 분기 대신 **연간 EPS 경로**로 내려간다.
    """
    ann = {str(p)[:10]: v for p, v in (annual_rows or [])
           if v is not None and v > 0}
    if not ann:
        return None                     # 대조할 게 없으면 판정하지 않는다
    for period, ttm in (ttm_rows or []):
        a = ann.get(str(period)[:10])
        if a is None or ttm is None:
            continue                    # 겹치는 결산일이 없으면 판정하지 않는다
        if abs(ttm - a) / a > tol:
            return (f"{period} 결산 시점 TTM EPS {ttm:,.2f} 가 연간 EPS "
                    f"{a:,.2f} 와 어긋납니다 — 분기 복원이 깨진 것으로 보여 "
                    f"연간 기준으로 대체했습니다.")
    return None


# 밴드가 '지금'을 못 담으면 존재 이유가 없다(#146) — 분기 경로가 오래전에
# 멈췄으면 더 최신인 연간 경로로 내려간다. 400일이면 결산 주기 한 바퀴를
# 넉넉히 넘긴 것이다(연간 계열도 결산 직후엔 1년 가까이 낡는다).
_STALE_DAYS = 400


def last_period(rows: list | None) -> str | None:
    """값이 있는 마지막 기간(YYYY-MM-DD) — 없으면 None."""
    ps = [str(p)[:10] for p, v in (rows or []) if p and v]
    return max(ps) if ps else None


def staler_than(rows: list | None, other: list | None,
                days: int = _STALE_DAYS) -> str | None:
    """`rows` 가 `other` 보다 `days` 넘게 낡았으면 사유, 아니면 None."""
    a, b = last_period(rows), last_period(other)
    if not a or not b or b <= a:
        return None
    gap = _days_between(a, b)
    if gap is None or gap <= days:
        return None
    return (f"분기 TTM 이 {a} 에서 멈춰({b} 까지 있는) 연간 계열로 "
            f"내려갑니다 — 밴드가 '지금'을 담지 못하면 쓸모가 없습니다.")


def edgar_annual_reason(quarterly: list | None, ttm: list | None,
                        annual: list | None, mismatch: str | None = None) -> str:
    """EDGAR **연차** 경로로 내려간 사유 — 화면이 사실대로 말하게 하는 단일 출처.

    갈래가 셋이다: 분기 프레임 자체가 없음(20-F 제출사) / 결산검산 불일치 /
    분기 계열이 멈춤. 하나로 단정하면 거짓 사유가 된다(#50·#129).
    """
    if not quarterly:
        return "분기 프레임이 없어(20-F 등 분기 미제출) 연차 EPS 로 만들었습니다."
    if mismatch:
        return "결산검산이 어긋나 분기 경로를 폐기하고 연차 EPS 로 내려갔습니다."
    return (staler_than(ttm, annual)
            or "분기 경로로 밴드를 만들지 못해 연차 EPS 로 내려갔습니다.")


def ttm_annual_overlap(ttm_rows: list, annual_rows: list) -> int:
    """대조 가능한 결산일이 몇 개인가 — 0 이면 **판정 불가**다.

    ⚠️ `ttm_annual_mismatch` 는 대조할 게 없어도 None 을 준다(=어긋남 없음).
    그걸 그대로 '✅ 일치'로 옮기면 **대조 0건이 통과로 찍힌다**(#54) —
    20-F 제출사처럼 분기 프레임이 아예 없는 종목이 정확히 그 경우다.
    """
    ann = {str(p)[:10] for p, v in (annual_rows or []) if v is not None and v > 0}
    return sum(1 for p, v in (ttm_rows or [])
               if v is not None and str(p)[:10] in ann)


def implied_eps_series(rows: list | None) -> list[tuple[str, float]]:
    """표의 행에서 **원천이 쓴 EPS**를 되짚는다 — `주가 ÷ 배수`.

    KR 은 배수를 원천 밴드선에서 되뽑으므로, 그 역산이 곧 원천의 분모다.
    우리가 만든 값이 아니라 **원천이 무엇을 썼는지**를 재는 자다.
    """
    out = []
    for r in rows or []:
        p = r.get("period") if isinstance(r, dict) else None
        px = r.get("price") if isinstance(r, dict) else None
        m = r.get("per") if isinstance(r, dict) else None
        if p and px and m:
            out.append((str(p), px / m))
    out.sort()
    return out


def eps_cadence_stats(rows: list | None) -> tuple[int, int]:
    """(그대로인 구간 수, 전체 구간 수) — 판정과 **화면 문구가 같은 숫자**를
    쓰게 하는 단일 출처(#38). 표본이 모자라면 (0, 0)."""
    eps = implied_eps_series(rows)
    if len(eps) < 6:
        return 0, 0
    flat = steps = 0
    for (_p0, a), (_p1, b) in zip(eps, eps[1:]):
        if a <= 0:
            continue
        steps += 1
        if abs(b - a) / a < 0.002:
            flat += 1
    return flat, steps


def eps_cadence(rows: list | None, denom: str = "EPS") -> tuple[str | None, str]:
    """되짚은 EPS 가 **계단형(분기 실적)** 인가 **연속형(전망·보간)** 인가.

    ⚠️ 2026-08-22 사용자 질문("분기단위로 하는 게 맞지 않을까? 실제 FnGuide
    밴드차트는 어떻게 하는지 보고 리뷰해줘")에 답하려고 만들었다. 화면 값으로
    되짚으니 EPS 가 **매달 +81~82 로 완벽히 선형**이었다 — 분기 실적이면
    3개월마다 계단처럼 뛰어야 한다. 즉 원천 밴드선의 분모는 분기 확정치가
    아니라 **매달 갱신되는 값**이다 — 무엇으로 갱신하는지는 재지 않았으므로
    (원천만 안다) 여기서도 화면에서도 단정하지 않는다(#189b).

    나는 그 직전 라운드에 근거 없이 "분기 실적 기준" 이라고 라벨을 붙였다.
    **원천이 무엇을 쓰는지는 재서 말해야 한다** — 그래서 이 판정을 순수
    함수로 두고 화면·감사가 같이 쓴다(#38·#55).

    반환: ("계단형"|"연속형"|None, 사람이 읽는 설명)
    """
    flat, steps = eps_cadence_stats(rows)
    if not steps:
        return None, "표본 부족 — 판정 불가"
    share = flat / steps
    if share >= 0.5:
        return "계단형", (f"되짚은 {denom} 가 {flat}/{steps} 구간에서 그대로 "
                       f"— 분기 확정 실적이 그대로 유지되는 형태")
    return "연속형", (f"되짚은 {denom} 가 {steps - flat}/{steps} 구간에서 매번 "
                    f"바뀝니다. 분기 실적이면 3개월마다 계단처럼 뛰어야 하는데 "
                    f"매달 바뀌므로 분기 확정치가 아닙니다. "
                    + _delta_shape(rows))


def _delta_shape(rows: list | None) -> str:
    """**어떻게** 매달 바뀌는지 — 변화폭의 모양을 재서 말한다.

    사용자 2026-08-23 "원천 EPS 가 어떻게 매달 갱신되는거야? 이해가 안감".
    '매달 바뀐다'까지만 말하면 그다음을 사람이 짐작하게 된다(#82).

    변화폭이 **거의 일정**하면 분기 점 사이를 직선으로 이은(보간) 모양이고,
    들쭉날쭉하면 값 자체가 수시로 갱신되는 모양이다. ⚠️ 어느 쪽이든 우리가
    잰 것은 **모양**이지 원천의 방법이 아니다 — 단정하지 않는다(#165).
    """
    eps = implied_eps_series(rows)
    deltas = [b - a for (_p0, a), (_p1, b) in zip(eps, eps[1:])
              if a and b and abs(b - a) / abs(a) >= 0.002]
    if len(deltas) < 4:
        return "변화폭이 어떤 모양인지는 표본이 모자라 판정하지 않습니다."
    mean = sum(deltas) / len(deltas)
    if not mean:
        return "변화폭이 어떤 모양인지는 판정하지 않습니다."
    var = sum((d - mean) ** 2 for d in deltas) / len(deltas)
    cv = (var ** 0.5) / abs(mean)
    if cv <= 0.15:
        return (f"변화폭이 거의 일정합니다(평균 {mean:,.0f}, 편차 {cv * 100:.0f}%)"
                " — 분기 확정치 사이를 직선으로 이은 모양입니다. 원천이 방법을"
                " 밝히지 않아 단정하지는 않습니다.")
    return (f"변화폭이 들쭉날쭉합니다(평균 {mean:,.0f}, 편차 {cv * 100:.0f}%)"
            " — 값 자체가 수시로 갱신되는 모양입니다. 원천이 방법을 밝히지"
            " 않아 단정하지는 않습니다.")


def per_series(prices: list | None, eps_ttm: list | None
               ) -> list[tuple[str, float, float, float]]:
    """[(기간, 주가, TTM EPS, PER)] — EPS 기간마다 **그 시점 주가**로.

    `prices` = [(YYYY-MM-DD, 종가)] (오름차순 아니어도 됨).
    ⚠️ 주가는 그 기간 **이하의 마지막 관측**을 쓴다 — 미래 주가를 끌어오면
    과거 PER 이 실제로 존재하지 않았던 값이 된다(#28 빈티지 오염).
    """
    px = sorted(((str(d), _f(v)) for d, v in (prices or [])
                 if _f(v) is not None), key=lambda x: x[0])
    out = []
    for p, e in (eps_ttm or []):
        if not e or e <= 0:
            continue                      # 적자 구간은 PER 을 만들지 않는다
        prior = [v for d, v in px if d <= str(p)]
        if not prior:
            continue
        price = prior[-1]
        out.append((str(p), price, float(e), price / float(e)))
    return out


# 배수와 관측이 '같다'고 볼 오차 — 표시가 소수 2자리라 반올림 여유를 준다.
_AT_TOL = 0.01
# 원천이 배수를 **직접** 주는 경우(KR FnGuide 밴드선)엔 그 배수가 우리 월말
# 관측과 정확히 겹칠 이유가 없다 — 그래서 최고·중상·중하가 전부 '—' 였다
# (사용자 2026-08-22 "그 시점을 가져오는건 어려운거야?"). 가장 가까운 관측을
# **가깝다고 밝히고** 준다. 조용히 갖다 붙이면 지어낸 시점이 되지만(#32),
# 근사임을 화면이 말하면 사용자가 표에서 그 줄을 찾을 수 있다.
_AT_REL = 0.02


def band_period(rows: list | None, mult: float | None) -> dict | None:
    """그 배수가 **어느 시점 관측에서 나왔는지** — 없으면 None.

    반환: `{"at": "YYYY-MM-DD", "approx": bool}`. `approx=True` 면 정확히
    같은 관측이 아니라 **가장 가까운** 관측이다(화면이 그렇게 밝혀야 한다).

    사용자 2026-08-22: "그 배수에서의 주가 옆에 그 시점도 써줘. 밑에 있는
    기간에 나온거 말이야."

    ⚠️ **가장 가까운 관측을 아무거나 붙이지 않는다.** 분위수가 실제 관측과
    떨어져 있으면(원천이 배수를 직접 주는 KR 처럼) 그 시점은 우리가 지어낸
    것이 된다 — 오차 밖이면 **비운다**(#32 없는 걸 만들지 말 것).
    같은 배수가 여러 번 나오면 **가장 최근** 시점을 쓴다(사용자가 표에서
    찾을 때 최근 것이 눈에 먼저 들어온다).
    """
    if mult is None:
        return None
    best = None                       # 정확히 맞은 관측 중 가장 최근
    near = None                       # (오차, 기간) — 근사 후보
    for r in rows or []:
        if not r or len(r) < 4 or r[3] is None:
            continue
        p, obs = str(r[0])[:10], float(r[3])
        d = abs(round(obs, 2) - float(mult))
        if d <= _AT_TOL:
            if best is None or p > best:
                best = p
        elif float(mult) and d / abs(float(mult)) <= _AT_REL:
            if near is None or (d, p) < (near[0], near[1]):
                near = (d, p)
    if best:
        return {"at": best, "approx": False}
    if near:
        return {"at": near[1], "approx": True}
    return None


def _at_fields(found: dict | None) -> dict:
    """`band_period` 결과 → payload 키. 없으면 빈 값으로 **명시**한다."""
    return {"at": (found or {}).get("at"),
            "at_approx": bool((found or {}).get("approx"))}


def _without_outliers(rows: list, min_points: int) -> tuple[list, list]:
    """(밴드에 쓸 배수, 뺀 배수). 뺄 근거는 **분모가 무너진 구간**이다.

    ⚠️ PER 은 순이익이 0 에 가까워지면 **발산**한다(2026-08-22 MKSI: 최고
    1,073.25x — 중상 36.78x 의 29배). 한 점이 '최고'를 통째로 망가뜨리면
    밴드가 valuation 도구로 쓸모없다.

    ⚠️ **처음엔 IQR 3배 울타리로 걸렀는데 그건 원인이 아니라 증상이었다**
    (2026-08-22 Yageo 2327.TW): 배수가 크다는 이유로 걸러 정당한 재평가
    구간까지 잘랐고, 그 바람에 **현재 PER(37.31)이 밴드 최고(29.86)보다
    높아졌다** — 밴드가 '지금'을 못 담으면 존재 이유가 없다. Yageo 의 EPS 는
    오히려 최고치(중앙값의 1.3배)라 발산과는 무관했다.
    그래서 판정을 **EPS 가 제 중앙값 대비 얼마나 무너졌는가**로 바꾼다 —
    발산의 진짜 원인이다. 배수가 높아도 이익이 멀쩡하면 그건 관측이다.

    ⚠️ EPS 를 모르는 원천(KR FnGuide 는 밴드선만 준다)은 **판정하지 않는다**
    — 알 수 없는 걸 추정해 지우지 않는다. FnGuide 는 정의 불가 구간을 이미
    0 으로 보내고 우리가 그 행을 뺀다(#43 별도 경로).
    """
    vals = [r[3] for r in (rows or []) if r and r[3] is not None]
    epss = [r[2] for r in (rows or []) if r and r[3] is not None]
    if len(vals) < max(min_points, 4) or any(e is None or e <= 0 for e in epss):
        return sorted(vals), []
    med = sorted(epss)[len(epss) // 2]
    if med <= 0:
        return sorted(vals), []
    kept = [v for v, e in zip(vals, epss) if e >= med * _EPS_COLLAPSE]
    if len(kept) < min_points:           # 다 버리면 밴드가 없다 — 그대로 둔다
        return sorted(vals), []
    drop = [v for v, e in zip(vals, epss) if e < med * _EPS_COLLAPSE]
    return sorted(kept), sorted(drop)


# EPS 가 제 중앙값의 이 비율 밑으로 떨어지면 '분모 붕괴'로 본다. 1/5 은
# 분기 하나가 거의 이익을 못 낸 수준이라 그 시점 배수는 valuation 이 아니라
# 산술 결과다. 정상 재평가(2~3배)는 여기 안 걸린다.
_EPS_COLLAPSE = 0.2


def _quantile(sorted_vals: list[float], q: float) -> float:
    """분위수 — **실제 관측 하나**를 고른다(nearest-rank).

    표준편차가 아니라 관측 분포로 밴드를 잡는다.

    ⚠️ 선형보간을 쓰면 중상·중하가 **아무 시점에도 없던 값**이 된다. 사용자가
    "그 배수에서의 주가 옆에 그 시점도 써줘"(2026-08-22) 라고 했을 때 두 칸은
    영영 빈다 — 그리고 그건 '관측 분포'라는 라벨과도 어긋난다. 보간값을 붙여
    놓고 가장 가까운 시점을 적으면 그 시점은 우리가 지어낸 것이다(#32).
    그래서 **관측된 값 중 하나**를 고른다: 최고=최댓값 · 최저=최솟값 ·
    중상/중하=해당 순위의 관측.
    """
    if not sorted_vals:
        raise ValueError("empty")
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    idx = int(round(q * (n - 1)))
    return sorted_vals[max(0, min(n - 1, idx))]


def build(prices: list | None, eps_rows: list | None, *,
          annual: bool = False, min_points: int = 4,
          band_years: int = 5) -> dict | None:
    """가격·EPS 이력 → {"rows", "bands", "eps_now", "n"} 또는 None.

    `annual=True` 면 `eps_rows` 가 이미 **연간 EPS**라 TTM 합산을 건너뛴다.
    `min_points` 미만이면 **만들지 않는다** — 점 두세 개로 그린 밴드는
    '최고/최저'라는 이름값을 못 한다(빈칸이 틀린 라벨보다 낫다, #29).

    ⚠️ **밴드는 최근 `band_years` 년만** 본다(사용자 2026-08-22: "history 는
    10년으로 그대로놔두는데 PER BAND 는 5년치만 해줘. 10년으로 하니까 너무
    차이가 크네"). 이력(`rows`)은 전 구간 그대로 — 표와 차트는 길게 보고
    밴드만 좁힌다. 요약도 5년이라 이제 **두 창이 같아진다**(예전엔 요약
    '5년 최저 22.20' 옆에 밴드 '최저 19.18' 이 놓여 한쪽이 틀린 것처럼
    읽혔다, #34). 창은 **날짜로** 자른다 — 위치로 자르면 관측이 성길 때
    'N년'이 거짓말이 된다(#29).
    """
    if annual:
        ttm = [(str(p), _f(v)) for p, v in (eps_rows or [])]
        ttm = sorted([(p, v) for p, v in ttm if p and v is not None])
    else:
        ttm = ttm_eps_series(eps_rows)
    res = assemble(per_series(prices, ttm), min_points=min_points,
                   band_years=band_years)
    if res is not None:
        _why = loss_tail_reason(ttm, res.get("rows"))
        if _why:
            res["gap_note"] = _why
    return res


def loss_tail_reason(eps_rows: list | None, band_rows: list | None) -> str | None:
    """최신 EPS 기간이 **적자**라 밴드에서 빠졌으면 사유 — 아니면 None.

    ⚠️ 적자 구간은 PER 이 정의되지 않아 `per_series` 가 **조용히** 버린다.
    그러면 밴드가 옛 기간에서 끝나고 현재 PER 이 그때 EPS 로 만들어지는데,
    화면이 아무 말도 안 하면 사용자는 수집 실패로 읽는다(2026-08-23 소니
    실측: FY2026 순손실이라 이력이 2025-03-31 에서 멈췄고 화면은 그 사실을
    한 마디도 안 했다 — #43·#131 빈칸이면 **왜** 비었는지도 말할 것).
    """
    eps = sorted((str(p)[:10], v) for p, v in (eps_rows or []) if p)
    if not eps or not band_rows:
        return None
    last_p, last_v = eps[-1]
    last_row = str((band_rows[-1] or {}).get("period") or "")[:10]
    if not last_row or last_p <= last_row:
        return None
    if last_v is None or last_v > 0:
        return None
    return (f"최근 회계연도({last_p})는 적자라 PER 이 정의되지 않습니다 — "
            f"아래 배수·현재 PER 은 {last_row} 기준입니다.")


def assemble(rows: list | None, *, min_points: int = 4,
             band_years: int = 5) -> dict | None:
    """[(기간, 주가, EPS, 배수)] → 표 payload. **밴드·요약 조립의 단일 출처**.

    ⚠️ 원천마다 rows 를 만드는 법은 다르지만(EPS 합산 · 원천이 준 PER 그대로)
    거기서 밴드를 뽑는 규칙은 하나여야 한다 — 두 벌로 적으면 시장마다 밴드
    정의가 갈린다(#38).
    """
    rows = [r for r in (rows or []) if r and r[3] is not None]
    if len(rows) < min_points:
        return None
    cut = _ymd_minus_years(rows[-1][0][:10], band_years)
    win = [r for r in rows if r[0][:10] >= cut]
    if len(win) < min_points:            # 5년이 얇으면 전 구간으로 되돌린다
        win = rows
    kept, dropped = _without_outliers(win, min_points)
    vals = sorted(kept)
    eps_now = rows[-1][2]
    # ⚠️ '그 배수에서의 주가'는 **화면에 찍히는 배수**로 만든다. 원(raw)
    # 분위수로 만들면 사용자가 눈으로 곱했을 때 안 맞는다(22.73 × 10.2 =
    # 231.85 인데 231.8 로 찍힘) — 표가 거짓말하는 것이다(#33).
    bands = []
    for q, lab in _BAND_Q:
        m = round(_quantile(vals, q), 2)
        bands.append({"label": lab, "mult": m, "fair": round(m * eps_now, 2),
                      **_at_fields(band_period(win, m))})
    return {"rows": [{"period": p, "price": round(pr, 4),
                      "eps": round(e, 4), "per": round(v, 2)}
                     for p, pr, e, v in rows],
            "bands": bands, "eps_now": round(eps_now, 4), "n": len(rows),
            # 밴드가 실제로 본 창 — 화면이 라벨에 쓴다(#34 같은 주제어라도
            # 기준이 다르면 라벨로 구분). 이력 전체와 다를 수 있다.
            "band_n": len(vals), "band_from": win[0][0][:10],
            "band_to": win[-1][0][:10],
            # 밴드에서 뺀 이상치 — **왜** 뺐는지 화면이 말한다(#43).
            "band_dropped": dropped}


# ── 원천 조립 ────────────────────────────────────────────────────────────────
# 시장별로 **재료의 길이**가 다르다. 이름으로 분기하지 않고 표에서 고른다(#24).
#   US/ADR : EDGAR companyconcept (희석 EPS 10년) — 공식·무료·무키
#   그 외  : yfinance 분기 손익(8분기 ≈ TTM 5점) + 연간(4년)
# 어느 재료를 썼는지는 **결과에 실어** 화면이 밝히게 한다(#43 기준 미표기 금지).
_SRC_LABEL = {
    "edgar": "SEC EDGAR(희석 EPS) · 가격 yfinance",
    # ⚠️ 라벨에 **원인을 단정하지 않는다** — 2026-08-23 KLAC 실측: 출처가
    # "20-F 등 분기 미제출" 이라고 적혀 있었는데 KLAC 은 10-Q 를 낸다(분기
    # 계열이 멈춰서 내려간 것이다). 사유는 `path_note` 가 사실대로 말한다(#55).
    "edgar-a": "SEC EDGAR(연차 희석 EPS) · 가격 yfinance",
    "finmind": "FinMind TaiwanStockPER(일별 PER, 월말 표본) · 가격 yfinance",
    "baidu": "바이두 股市通(일별 PER, 월말 표본) · 가격 yfinance",
    "edinet": "EDINET 유가증권보고서(주요 경영지표 추이·연차 EPS) · 가격 yfinance",
    "yf-q": "yfinance 분기 손익(TTM) · 가격 yfinance",
    "yf-a": "yfinance 연간 손익 · 가격 yfinance",
}


def _price_history(ticker: str, years: int
                   ) -> tuple[list[tuple[str, float]], list[tuple[str, float]],
                              bool]:
    """(월봉 종가, 분할 이력) — **한 번의 호출**에서 같이 받는다.

    ⚠️ 분할을 별도 호출(`Ticker.splits`)로 받았더니 VM 실측에서 **빈 리스트**가
    와서 환산이 통째로 안 돌았다(2026-08-22 LRCX 연간 EPS 가 여전히 14.3배
    튀었다) — 조용히 실패하는 두 번째 호출에 기대면 안 된다. `auto_adjust=False`
    응답은 `Close`(분할반영·배당미반영)와 `Stock Splits` 를 **같이** 주므로
    둘의 기준이 정의상 어긋날 수 없다.
    """
    try:
        import yfinance as yf
        h = yf.Ticker(ticker).history(
            period="max" if years >= 10 else "5y",
            interval="1mo", auto_adjust=False)
        if h is not None and len(h) and "Close" in h.columns:
            px = [(str(i)[:10], float(v)) for i, v in h["Close"].items()
                  if v == v and v is not None and float(v) > 0]
            sp = []
            if "Stock Splits" in h.columns:
                for i, v in h["Stock Splits"].items():
                    try:
                        r = float(v)
                    except (TypeError, ValueError):
                        continue
                    if r > 0 and abs(r - 1.0) > 1e-9:
                        sp.append((str(i)[:10], r))
                sp.sort()
            if px:
                # 세 번째 값 = **분할 정보를 아는가**. 이 응답에는 `Stock
                # Splits` 열이 같이 오므로, 빈 리스트는 "못 받았다"가 아니라
                # "분할이 없었다" 는 뜻이다. 폴백 경로는 알 수 없다.
                return px, sp, ("Stock Splits" in h.columns)
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: yfinance 월봉(미조정) 실패 %s: %s", ticker, exc)
    try:
        from bot.chart_data import fetch_chart_payload
        pay = fetch_chart_payload(ticker, interval="1mo",
                                  period="max" if years >= 10 else "5y",
                                  lite=True) or {}
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: 가격 이력 실패 %s: %s", ticker, exc)
        return [], [], False
    ts, cl = pay.get("times") or [], pay.get("close") or []
    return ([(str(t), float(c)) for t, c in zip(ts, cl) if c is not None],
            [], False)


def _monthly_closes(ticker: str, years: int) -> list[tuple[str, float]]:
    """월봉 종가 [(YYYY-MM-DD, close)] — **분할반영·배당미반영**(Yahoo `Close`).

    ⚠️ 차트 경로(`fetch_chart_payload`)는 `auto_adjust=True` 라 **배당까지**
    소급 조정한다. PER 은 "그때 실제로 거래된 가격 ÷ 그때 보고된 EPS" 이므로
    배당 조정된 옛 주가를 쓰면 **옛 PER 이 체계적으로 낮게** 나온다.
    """
    return _price_history(ticker, years)[0]


# ── 주식분할 정합 ────────────────────────────────────────────────────
# ⚠️ 2026-08-22 LRCX 실측: 주가는 51.46 → 62.58 로 연속인데 TTM EPS 만
# 35.91 → 3.32 로 **10.8배** 급락해 옛 PER 이 1.43 로 찍혔다(정상은 14.3).
# Yahoo 종가는 **항상 분할반영**인데 EDGAR·EDINET·야후 손익의 EPS 는
# **as-reported** 라서 분할 시점을 경계로 두 계열의 기준이 갈린 것이다.
# 나란히 놓이는 두 값은 같은 기준이어야 한다(#33 의 분할판).
_EPS_BREAK = 5.0          # 인접 기간 EPS 가 이 배수 이상 튀면 기준 불일치 의심
_GAP_BREAK = 1.6          # 인접 기간 간격이 계열 표준의 이 배수를 넘으면 '인접' 아님


def typical_gap_days(periods) -> int | None:
    """계열의 표준 간격(일, 중앙값). 점이 2개 미만이면 None."""
    ps = sorted(str(p)[:10] for p in periods if p)
    gaps = [g for g in (_days_between(a, b) for a, b in zip(ps, ps[1:])) if g]
    if not gaps:
        return None
    gaps.sort()
    return gaps[len(gaps) // 2]


def split_factors(ticker: str) -> list[tuple[str, float]]:
    """[(YYYY-MM-DD, 분할비율)] — 실패하면 빈 리스트(호출부가 판단한다)."""
    try:
        import yfinance as yf
        sp = yf.Ticker(ticker).splits
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: 분할 이력 실패 %s: %s", ticker, exc)
        return []
    out = []
    try:
        for idx, val in sp.items():
            r = float(val)
            if r > 0 and abs(r - 1.0) > 1e-9:
                out.append((str(idx)[:10], r))
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: 분할 파싱 실패 %s: %s", ticker, exc)
        return []
    out.sort()
    return out


def dedupe_splits(splits: list, within_days: int = 75) -> list:
    """같은 분할이 여러 봉에 실려 오는 걸 하나로 묶는다.

    ⚠️ 2026-08-22 실측: 월봉 응답의 `Stock Splits` 가 한 분할을 **두 봉**에
    실어 AAPL 이 4로 두 번 나뉘었다(as-reported 11.91 → 0.74, 정답 2.98).
    LRCX 도 10:1 이 100 이 됐다. 같은 비율이 짧은 간격으로 두 번 나오면
    같은 사건이다 — 실제로 같은 비율의 분할을 두 달 안에 두 번 하는 회사는
    없다.
    """
    out: list[tuple[str, float]] = []
    for d, r in sorted(splits or []):
        dup = False
        for pd_, pr in out:
            if abs(pr - r) < 1e-9 and _days_between(pd_, d) is not None \
                    and _days_between(pd_, d) <= within_days:
                dup = True
                break
        if not dup:
            out.append((d, r))
    return out


def _days_between(a: str, b: str) -> int | None:
    import datetime as _dt
    try:
        da = _dt.date.fromisoformat(str(a)[:10])
        db = _dt.date.fromisoformat(str(b)[:10])
    except Exception:                                          # noqa: BLE001
        return None
    return abs((db - da).days)


def _max_adjacent_jump(rows: list) -> float:
    """인접 기간 EPS 의 최대 배수 — 환산이 **좋아졌는지** 재는 자다."""
    worst, prev = 1.0, None
    for _p, v in sorted(rows or []):
        if v is None or v <= 0:
            prev = None
            continue
        if prev:
            worst = max(worst, max(prev, v) / min(prev, v))
        prev = v
    return worst


# 경계 탐색을 시작할 최소 급변(이 아래면 기준이 갈린 흔적이 없다)과,
# 그 결과를 인정할 개선 폭. 기준이 실제로 갈렸으면 개선이 극적이다
# (LRCX 실측 12.4배 → 1.2배) — 어중간한 개선은 실적 변동을 깎은 것이다.
_BREAK_MIN = 3.0
_BREAK_GAIN = 0.5


def cum_split_factors(splits: list) -> list:
    """뒤에서부터 곱한 **누적 분할비율** 후보 — 분할이 여러 번이면 여러 개."""
    out, f = [], 1.0
    for _d, r in reversed(dedupe_splits(splits)):
        f *= r
        if abs(f - 1.0) > 1e-9:
            out.append(round(f, 6))
    return sorted(set(out))


def _scaled_prefix(rows: list, i: int, f: float) -> list:
    return [(p, (v / f) if v is not None else v) for p, v in rows[:i]] \
        + list(rows[i:])


def _one_split_pass(srt: list, d: str, r: float) -> tuple[list, str]:
    """분할 사건 하나(d, r)에 대한 정합 — (rows, outcome).

    outcome: "uniform"(전 구간이 분할 전 — 늘 옳다) · "dated"(날짜 기준으로
    급변 감소) · "boundary"(경계 탐색으로 정합) · "noop"(이 사건과 무관) ·
    "reverted"(급변이 있는데 이 비율로 못 고침 — 미정합).

    ⚠️ 어느 쪽이든 **결과를 재서** 고른다(#162). 잘 맞은 환산은 반드시 급변을
    줄인다 — 과다적용(같은 분할 두 번, AAPL 0.74)도 미적용과 똑같이 급변을
    남기고 방향만 반대라 눈으로는 구별이 안 된다.
    """
    base = _max_adjacent_jump(srt)
    dated, facs = [], []
    for period, eps in srt:
        f = r if d > period else 1.0
        facs.append(f)
        dated.append((period, (eps / f) if (eps is not None and f) else eps))
    # 균일 스케일(모든 행이 분할 전)은 인접 비율을 하나도 안 바꾼다 — 급변
    # 지표로는 잴 수 없고, 분할이 관측 구간 **밖**이라는 뜻이라 늘 옳다.
    # 관측 1개뿐이어도 여기로 온다.
    if len(set(facs)) == 1:
        if abs(facs[0] - 1.0) > 1e-9:
            return dated, "uniform"
        return srt, "noop"              # 전 구간이 분할 후 — 손댈 것 없음
    # 분할이 구간 **안**이면 지표가 말을 한다 — 급변이 줄면 맞은 것이다.
    if _max_adjacent_jump(dated) < base:
        return dated, "dated"
    # 날짜 기준이 못 고쳤다 = 원천이 이 사건을 **일부 기간만** 소급조정한
    # 것이다(LRCX 실측 — 후속 10-Q 의 소급조정분이 최신 접수분으로 채택돼
    # 경계가 분할일과 다르다). 기준이 갈리는 자리를 모르므로 **찾는다** —
    # 여기서만 개선 폭을 요구한다(원천이 알려준 사실이 아니라 추정이므로).
    best, best_j = None, base
    if base >= _BREAK_MIN:
        for i in range(1, len(srt)):
            cand = _scaled_prefix(srt, i, r)
            j = _max_adjacent_jump(cand)
            if j < best_j:
                best, best_j = cand, j
    if best is not None and best_j <= base * _BREAK_GAIN:
        return best, "boundary"
    if base < _BREAK_MIN:
        return srt, "noop"              # 기준이 갈린 흔적 자체가 없다
    return srt, "reverted"


def reconcile_eps_splits(rows: list, splits: list) -> tuple[list, dict]:
    """as-reported EPS 를 주가와 같은 기준(분할반영)으로 — (rows, status).

    status = {"applied": bool, "reverted": bool, "how": [사건별 기록]}.

    ⚠️ 분할 사건을 **최신부터 하나씩** 정합한다(2026-08-27 NVDA 실측, #259):
    원천(EDGAR)은 사건마다 소급조정 범위가 달라 기저 경계가 **사건 수만큼**
    생긴다 — NVDA 는 2021 4:1 + 2024 10:1 로 세 기저(×40 · ×10 · ×1)였다.
    옛 단일 경계 탐색은 하나만 고칠 수 있어 개선 폭 미달로 통째로 되돌려
    졌고, 옛 구간 PER 이 ~40배 작게(0.5~6) **조용히** 화면에 남았다.
    사건별 패스는 각자 자기 경계를 찾고, 곱이 자동으로 누적된다.
    """
    if not rows or not splits:
        return rows, {"applied": False, "reverted": False, "how": []}
    srt = sorted((str(p)[:10], v) for p, v in rows if p)
    how: list[str] = []
    reverted = False
    for d, r in reversed(dedupe_splits(splits)):
        srt2, oc = _one_split_pass(srt, str(d)[:10], r)
        if oc == "reverted":
            reverted = True
            log.warning("per_band: 분할 %s ÷%g 정합 실패 — 급변이 남아 "
                        "이 사건은 되돌림", d, r)
            continue
        if oc != "noop":
            how.append(f"{d}·÷{r:g}({oc})")
            srt = srt2
    if how:
        log.info("per_band: 분할 기준 환산 — %s (잔여 급변 %.1f배)",
                 " · ".join(how), _max_adjacent_jump(srt))
    return srt, {"applied": bool(how), "reverted": reverted, "how": how}


def adjust_eps_for_splits(rows: list, splits: list) -> list:
    """(하위호환 래퍼) — `reconcile_eps_splits` 의 rows 만. 옛 호출부·테스트
    계약 보존용(#222) — 상태가 필요한 곳은 reconcile 을 직접 쓴다."""
    return reconcile_eps_splits(rows, splits)[0]


def adjust_eps_by_filed(rows: list, filed: dict, splits: list) -> tuple[list, bool]:
    """(rows, changed) — **제출일 기준 확정 환산**(#259 2차, 2026-08-27 NVDA).

    분할 '전'에 제출된 보고서의 주당값은 그 분할을 알 수 없으므로 **확실히
    미조정**이고(사실), '후' 제출분은 소급조정된다(ASC 260 의무). 그래서
    각 행의 환산 배수 = 그 행의 제출일 **이후에** 일어난 분할비율의 곱.

    ⚠️ 왜 측정(#162)만으론 안 되나: 급변 지표는 **성장이 기저 차이를 정확히
    상쇄하면 눈이 먼다** — NVDA 실측: 2022년 ×10 기저 EPS(~0.59/분기)와
    2024년 실제 EPS(~0.60)가 같은 크기(그 사이 이익 10배 성장)라 인접 급변이
    1.0배 → 측정 정합이 "고칠 게 없다(noop)"로 판정했고, raw 기저 PER
    0.5~6 이 화면에 그대로 남았다. 제출일 판정은 그 상쇄와 무관하다.

    filed 정보가 없는 행은 그대로 둔다 — 뒤따르는 측정 정합이 안전망이다.
    """
    if not rows or not splits or not filed:
        return rows, False
    ded = dedupe_splits(splits)
    out, changed = [], False
    for p, v in rows:
        f = 1.0
        fd = filed.get(str(p)[:10])
        if fd:
            for d, r in ded:
                if str(d)[:10] > str(fd)[:10]:
                    f *= r
        if abs(f - 1.0) > 1e-9 and v is not None:
            out.append((p, v / f))
            changed = True
        else:
            out.append((p, v))
    if changed:
        log.info("per_band: 제출일 기준 분할 환산 적용(%d행 중 일부)", len(out))
    return out, changed


def basis_established_by_filed(rows: list, filed: dict) -> bool:
    """전 행의 기저가 **제출일(사실)로 확정**됐는가.

    참이면 측정 정합(reconcile)·잘라내기(trim) 같은 **급변 휴리스틱을 아예
    태우지 않는다** — 기저가 사실로 정해졌으니 남은 급변은 정의상 실적이다.

    ⚠️ 왜(#259 3차, 2026-08-27 NVDA VM 프로브): 제출일 확정 환산 뒤에도
    측정 정합이 FY2024 실적 점프(연 ~7배, 실제 AI 붐)를 '미정합(reverted)'
    으로 읽었고, should_trim(reverted) 가 연간 계열을 잘라 2021·2023 연간이
    사라지자 결산분기 복원 재료가 없어져 TTM 4행씩 공백이 남았다. 측정
    휴리스틱은 실적 폭발과 기저 불일치를 구별하지 못한다 — 독립 검증은
    결산검산(TTM=연간, **같은 기간** 대조라 성장 무관)이 맡는다.
    """
    if not rows or not filed:
        return False
    return all(str(p)[:10] in filed for p, _v in rows)


def should_trim(*, splits_known: bool, reverted: bool) -> bool:
    """잘라내기(trim_at_eps_break)를 적용할 것인가.

    잘라내기는 원래 '분할을 **모를 때**의 안전망'이었다(#166c — 아는 날의
    급변은 실적). 2026-08-27 NVDA 가 반례를 냈다: 분할을 **알아도** 정합이
    실패로 되돌려지면 남은 급변은 실적이 아니라 **미정합 기준**이고, 안
    자르면 raw as-reported EPS 가 분할반영 주가와 나란히 화면에 간다
    (PER 0.5~6 이 5년치 — 값이 다 '있어서' 아무 감사도 안 걸렸다, #96)."""
    return (not splits_known) or reverted


def refill_fiscal_q4(q_rows: list, a_rows: list,
                     trace: list | None = None) -> list:
    """분할 정합 **후** 결산분기 재복원 — 연간 − 직전 3분기 (오름차순 반환).

    ⚠️ 왜(2026-08-27 NVDA, #259): edgar_eps 는 as-reported 단계에서 결산분기
    를 복원하는데, 분할 소급조정이 분기에만 걸린 해에는 연간(as-reported) −
    3분기(조정) 가 쓰레기가 되어 형제 가드(#167)가 폐기한다 — 그 해 TTM
    4점이 통째로 빈다(#168 LRCX 서명). NVDA 는 분할이 두 번이라 2021 ·
    2023~24 가 **8~12점** 비었고, 사용자가 "중간에 없는 기간이 엄청 많네"
    로 발견했다. 기저를 맞춘 뒤에는 같은 복원이 성립하므로, **빠진 결산
    분기만** 다시 채운다(이미 있는 기간은 손대지 않는다).

    가드: 직전 3분기가 연속(첫·끝 5~7개월)이고 연간 끝에 붙어 있으며(마지막
    형제와 2~4개월), 복원값이 형제와 같은 급일 때만(#167 `_plausible_q4`
    재사용 — 판정을 복제하면 두 화면이 갈린다, #38).
    """
    if not a_rows:
        return q_rows

    def _t(msg):
        if trace is not None:
            trace.append(msg)

    qs = sorted((str(p)[:10], v) for p, v in (q_rows or [])
                if p and v is not None)
    have = {p for p, _v in qs}
    out = list(qs)
    from bot.edgar_eps import _plausible_q4
    for a_end, a_val in sorted((str(p)[:10], v) for p, v in a_rows
                               if p and v is not None):
        if a_end in have:
            continue
        sibs = [(p, v) for p, v in qs
                if p < a_end and (_days_between(p, a_end) or 9999) <= 290]
        if len(sibs) != 3:
            _t(f"{a_end}: 형제 분기 {len(sibs)}개(3개 필요) — 건너뜀")
            continue
        span = _months_between(sibs[0][0], sibs[-1][0])
        if span is None or not (5 <= span <= 7):
            _t(f"{a_end}: 형제 3분기 간격 {span}개월(5~7 필요) — 건너뜀")
            continue
        tail = _months_between(sibs[-1][0], a_end)
        if tail is None or not (2 <= tail <= 4):
            _t(f"{a_end}: 마지막 형제와 {tail}개월(2~4 필요) — 건너뜀")
            continue
        q4 = a_val - sum(v for _p, v in sibs)
        if not _plausible_q4(q4, [v for _p, v in sibs]):
            _t(f"{a_end}: 복원값 {q4:.4f} 이 형제({[round(v, 4) for _p, v in sibs]})"
               f"와 급이 안 맞아 폐기 — 연간 {a_val:.4f}")
            continue
        _t(f"{a_end}: 복원 ✅ {q4:.4f} (연간 {a_val:.4f} − 형제 3분기)")
        out.append((a_end, q4))
        have.add(a_end)
    return sorted(out)


def eps_break_reason(rows: list) -> str | None:
    """설명되지 않는 EPS 급변이 있으면 사유, 없으면 None(감사·표시용)."""
    return trim_at_eps_break(rows)[1]


def trim_at_eps_break(rows: list) -> tuple[list, str | None]:
    """설명되지 않는 EPS 급변이 보이면 **그 앞쪽만 잘라내고** 남은 구간을 준다.

    ⚠️ 표를 통째로 비우면 사용자에게는 '수집 실패'로 보인다 — 실제로 그렇게
    했다가 LRCX·KLAC 이 빈 화면이 됐다(2026-08-22 감사 실측). 어긋난 건
    **경계 이전 구간**이므로 거기까지만 버린다.

    ⚠️ **관측 배수로 분할비율을 맞히려 하지 않는다.** 분할과 실적 변동이 곱해져
    관측값은 정수가 아니다(LRCX 실측 9.9·14.3 — 실제 분할은 10:1). 비율 맞히기는
    추측이므로, 원인을 단정하지 않고 **크기**로만 자른다. 문턱은 5배 —
    NVMI 는 2016→2017 에 연간 EPS 가 4.7배 늘었고 그건 실적이다(#146 정당한
    변형까지 막지 말 것).
    """
    # ⚠️ **정렬이 먼저다.** 원천이 최신부터 주는 일이 잦은데 그대로 훑으면
    # '인접'이 인접이 아니다 — 2026-08-22 실측에서 000660.KS 가
    # `2024-12-31 → 2022-12-31` 로 **2년을 건너뛴 비교**에 걸려 표가 통째로
    # 비었다(그 사이 2023 은 적자라 걸러졌다).
    # ⚠️ 걸러낸 자리에서 **인접을 끊는다**. 적자기(EPS≤0)를 빼고 나면 2년
    # 떨어진 두 기가 '인접'이 되는데, 그 사이 실적이 무너졌다 회복한 것을
    # 분할 기준 불일치로 읽는다 — 2026-08-22 000660.KS 가 그래서 통째로
    # 비었다(2023 적자를 사이에 두고 8.8배).
    clean = sorted((str(p), v) for p, v in (rows or []) if p)
    med = typical_gap_days([p for p, _ in clean])
    cut, why, prev = None, None, None
    for period, eps in clean:
        if eps is None or eps <= 0:
            prev = None
            continue
        # ⚠️ **간격이 벌어진 자리에서도 인접을 끊는다.** 걸러낸 값만 끊으면
        # 계열 자체에 뚫린 구멍을 못 본다 — 2026-08-22 LRCX 실측에서
        # `2023-03-26 → 2024-06-30` 이 '인접'으로 비교돼 표가 잘렸는데, 그 둘은
        # **15개월** 떨어져 있었다(결산분기 복원을 폐기하니 연속 4분기 규칙이
        # 그 해 TTM 을 통째로 뺐다). 15개월 사이의 EPS 변동은 실적이다.
        if prev is not None and med:
            _g = _days_between(prev[0], period)
            if _g and _g > med * _GAP_BREAK:
                prev = (period, eps)
                continue
        if prev is not None:
            hi, lo = max(prev[1], eps), min(prev[1], eps)
            if lo > 0 and hi / lo >= _EPS_BREAK:
                cut, why = period, (
                    f"{prev[0]} → {period} 사이 EPS 가 {hi / lo:.1f}배 튀어 "
                    f"그 이전 구간은 뺐습니다 — 주가는 분할반영인데 원천 EPS 는 "
                    f"보고 당시 값이라 기준이 갈릴 수 있습니다.")
        prev = (period, eps)
    if cut is None:
        return rows or [], None
    return [(p, v) for p, v in (rows or []) if str(p) >= str(cut)], why


def _eps_rows_from_snapshot(snap: dict | None, kind: str) -> list:
    """스냅샷 손익계산서에서 EPS 행 — 추가 호출 0(이미 수집돼 있다)."""
    rows = (((snap or {}).get("financials") or {})
            .get("income_statement") or {}).get(kind) or []
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        v = r.get("Diluted EPS")
        if v is None:
            v = r.get("Basic EPS")
        if v is not None:
            out.append((str(r.get("period", ""))[:10], v))
    return out


def for_ticker(ticker: str, snap: dict | None = None,
               years: int = 10) -> tuple[dict | None, str | None]:
    """티커 → (PER 밴드 payload, 사유). 재료가 모자라면 (None, 사유).

    반환에 `source`(사람이 읽는 출처 문구)와 `basis`(edgar|yf-q|yf-a)를 싣는다.

    ⚠️ **사유를 같이 돌려준다** — 값만 꺼내고 사유를 버리면 화면이 "없는 거야?"
    에 답을 못 한다(#129 에서 같은 실수를 수주잔고에서 했다).
    """
    tk = (ticker or "").upper()
    try:
        from bot.market import detect_market
        mkt = detect_market(tk)
    except Exception:                                          # noqa: BLE001
        mkt = "US"
    px, _sp, _splits_known = _price_history(tk, years)
    if not px:
        return None, "가격 이력을 받지 못했습니다."
    # 재무제표 통화 ≠ 거래 통화면 그 시점 환율로 EPS 를 환산한다(위 §통화 정합).
    fx_note, fx = None, None
    try:
        from bot.stock_snapshot import norm_cur as _nc
    except Exception:                                          # noqa: BLE001
        _nc = lambda c: (c or "").strip().upper()              # noqa: E731
    _fin = _nc((snap or {}).get("financial_currency"))
    _trd = _nc((snap or {}).get("currency"))
    if _fin and _trd and _fin != _trd:
        fx = _fx_monthly(_fin, _trd, years)
        if not fx:
            return None, (f"재무제표는 {_fin}, 주가는 {_trd} 로 통화가 달라"
                          f" 환율이 필요한데 받지 못했습니다 — 통화가 섞인"
                          f" 배수는 만들지 않습니다.")
        fx_note = f"EPS {_fin}→{_trd} 환산(그 시점 환율)"

    def _pack(res, basis):
        if not res:
            return None
        # ⚠️ 우리가 못 본 단위·통화 사고를 잡는 2차 그물 — TSM 은 통화 가드가
        # 1차지만, 같은 증상이 다른 경로로 또 올 수 있다(#54 대조 0건 금지).
        bad = implausible_reason(res.get("rows"))
        if bad:
            log.warning("per_band: %s 배수 비정상 — %s", tk, bad)
            _pack.reason = bad
            return None
        res["source"] = _SRC_LABEL[basis] + (f" · {fx_note}" if fx_note else "")
        res["basis"] = basis
        # 화면이 라벨을 이 값에서 만든다 — 빠지면 렌더 기본값에 기대게 되고,
        # 그 기본값이 언젠가 바뀌면 조용히 잘못된 지표명이 찍힌다(#55).
        res["kind"] = "PER"
        res["market"] = mkt
        res["years"] = years
        # 현재 PER 은 **라이브 시세**로(사용자 2026-08-22 "PER 은 주가에 따라
        # 매일 바뀌잖아"). 마지막 행의 주가는 월봉이라 최대 한 달 낡았다.
        res["price_now"] = live_price(
            tk, (res.get("rows") or [{}])[-1].get("price"),
            hint=(snap or {}).get("current_price"))
        res["summary"] = summary(res.get("rows"), years=5,
                                 price_now=res["price_now"])
        # 밴드 **차트**도 같은 rows 에서 만든다(사용자 2026-08-22 "외국종목도
        # PER 밴드차트 만들수 있으면 만들어줘"). 표와 한 재료라 갈라질 수 없다.
        res["chart"] = chart_block(res, px)
        res["csym"] = currency_symbol(tk)
        # 잘라낸 이유는 **화면이 말해야** 한다(#43) — 조용히 짧아지면 사용자는
        # 원천이 안 준 것으로 읽는다.
        if _conv.note:
            res["trim_note"] = _conv.note
        # 결산검산은 **제품이 판정한다** — 감사가 따로 재계산하면 다른 기준선을
        # 대조하게 되고(#35), 2026-08-22 KLAC 이 그래서 감사에서만 ❌ 였다.
        if _pack.fiscal:
            res["fiscal_check"] = _pack.fiscal
        # 경로를 바꿨으면 **화면이 말한다** — 조용히 다른 계열로 내려가면
        # 사용자는 왜 점이 적은지 알 수 없다(#43).
        if _pack.path_note:
            res["path_note"] = _pack.path_note
        return res

    _pack.reason = None

    # 주가(분할반영)와 EPS(as-reported)의 기준을 맞춘다 — 이걸 안 하면 분할
    # 시점을 경계로 PER 이 분할비율만큼 틀린다(2026-08-22 LRCX 실측).
    # 가격과 **같은 응답**에서 온 분할을 쓴다(별도 호출은 조용히 빈다).
    _splits = _sp if _splits_known else (_sp or split_factors(tk))

    def _conv(rows, *, reported_eps: bool = True, filed: dict | None = None):
        """통화가 다르면 환산하고, **주식분할 기준을 주가에 맞춘다**.

        ⚠️ `reported_eps=False` 는 원천이 **PER 을 직접 주는** 경로다
        (FinMind·바이두). 거기서 되짚은 EPS 는 우리가 나눠 만든 값이라
        급변이 있어도 그건 **실적**이지 기준 불일치가 아니다 — 2026-08-22
        실측에서 0002.HK 가 그 이유로 ❌ 였다. 분할·잘라내기를 적용하지 않는다.

        ⚠️ 분할 정보를 **아는 날**(가격 응답에 `Stock Splits` 가 같이 온 경우)
        에는 잘라내지 않는다. 그때 남은 급변은 실적이다 — 000660.KS 는 2023
        적자기를 사이에 두고 8.8배가 났는데 그건 분할이 아니다. 잘라내기는
        **모를 때의 안전망**이다.
        """
        if not reported_eps:
            return convert_eps(rows, fx) if fx else rows
        # ① 제출일 기준 **확정** 환산(EDGAR — filed 를 아는 경로만) →
        # ② 측정 기반 정합(#162)은 filed 가 **없는** 경로의 안전망으로만.
        rows, _det = adjust_eps_by_filed(rows, filed or {}, _splits)
        # ⚠️ 제출일은 '언제 냈나' 만 말한다 — 기저를 확정하려면 **분할 이력도** 알아야
        # 한다(2026-12-07 결산 ❌ KLAC: 야후 429 로 월봉이 차트 폴백(분할 칸 없음)으로
        # 오고 별도 분할 조회도 빈 손이라 2026-06 10:1 분할을 몰랐는데, 제출일만으로
        # '확정' 이라 보고 FY2023 24.15(미조정) → FY2024 2.03(소급조정)을 그대로 실었다).
        # 분할을 모르면 확정이 아니다 — 아래 측정 정합·잘라내기 안전망을 태운다.
        if (_splits_known or _splits) and basis_established_by_filed(rows, filed or {}):
            # 기저가 사실로 확정됐다 — 남은 급변은 실적이다. 측정 정합이
            # 그걸 '미정합'으로 읽어 잘라내면 정당한 이력이 사라진다(#259
            # 3차: 실적 7배 점프 → 연간 잘림 → 결산분기 복원 재료 소실).
            _conv.applied.append(bool(_det))
            return convert_eps(rows, fx) if fx else rows
        rows, _st = reconcile_eps_splits(rows, _splits)
        # 이 계열에 분할 환산이 **실제로 걸렸는지** 기록한다 — 두 계열이 서로
        # 다른 기준으로 끝나면 둘을 대조할 수 없다(아래 결산검산).
        _conv.applied.append(bool(_det or _st["applied"]))
        # 아는 날에도 **정합이 되돌려졌으면** 자른다(#259 NVDA) — 남은 급변은
        # '설명된 실적'이 아니라 미정합 기준이라, 안 자르면 raw EPS 가 분할
        # 반영 주가 옆에 조용히 실린다. 잘랐으면 화면이 말한다(#43).
        if should_trim(splits_known=_splits_known,
                       reverted=_st["reverted"]):
            rows, note = trim_at_eps_break(rows)
            if note:
                log.warning("per_band: %s %s", tk, note)
                _conv.note = note
        return convert_eps(rows, fx) if fx else rows

    _conv.note = None
    _conv.applied = []
    _pack.fiscal = None
    _pack.path_note = None

    if mkt == "US":
        try:
            from bot.edgar_eps import eps_history
            h = eps_history(tk, years=years) or {}
        except Exception as exc:                               # noqa: BLE001
            log.debug("per_band: EDGAR 실패 %s: %s", tk, exc)
            h = {}
        _conv.applied = []
        _q = _conv(h.get("quarterly"), filed=h.get("q_filed"))
        _a = _conv(h.get("annual"), filed=h.get("a_filed"))
        # 분할 정합 **후** 빠진 결산분기 재복원(#259) — edgar_eps 의 복원은
        # as-reported 단계라 분할 낀 해에 형제 가드로 폐기돼 TTM 4점씩 빈다.
        _q = refill_fiscal_q4(_q, _a)
        # ⚠️ 두 계열이 **다른 기준**으로 끝나면 대조 자체가 성립하지 않는다.
        # 2026-08-22 AAPL 실측: EDGAR 분기는 후속 보고서에서 분할 소급조정된
        # 값이 오는데(최신 접수분을 쓰므로) 연간은 as-reported 라, 한쪽만
        # 환산이 걸려 TTM 11.87 vs 연간 2.98 이 됐다. 그걸 '분기 복원이
        # 깨졌다'고 말하면 거짓이다 — 판정을 **하지 않는다**(#54 판정 불가는
        # 통과가 아니지만, 틀린 사유를 말하는 것보다는 낫다).
        _bad = None
        _ttm = ttm_eps_series(_q)
        if len(set(_conv.applied)) > 1:
            log.info("per_band: %s 분기·연간 계열의 분할 기준이 달라 "
                     "결산검산을 건너뜀", tk)
            _pack.fiscal = ("skipped", "분기·연간 계열의 분할 기준이 달라 "
                                       "대조하지 않음")
        else:
            _bad = ttm_annual_mismatch(_ttm, _a)
            _ov = ttm_annual_overlap(_ttm, _a)
            if _bad:
                _pack.fiscal = ("mismatch", _bad)
            elif not _ov:
                # 대조 0건은 통과가 아니다(#54) — 20-F 제출사는 분기 프레임이
                # 아예 없어 겹치는 결산일이 하나도 없다.
                _pack.fiscal = ("none", "겹치는 결산일이 0개 — 대조 불가")
            else:
                _pack.fiscal = ("ok", f"결산 시점 {_ov}개와 일치")
        # ⚠️ 어긋나지 않았어도 **너무 낡았으면** 쓰지 않는다(2026-08-23 KLAC:
        # 결산분기 복원을 폐기하면 그 해 TTM 4점이 통째로 빠지는데, 결산분기는
        # 매년 오므로 계열이 **영구히 멈춘다** — 이력이 2024-03-31 에서 끊긴
        # 채 현재 PER 96.08x 가 밴드 최고 36.48x 를 훌쩍 넘었다).
        _stale = None if _bad else staler_than(_ttm, _a)
        if _stale:
            log.warning("per_band: %s %s", tk, _stale)
        if _bad or _stale:
            if _bad:
                log.warning("per_band: %s 분기 경로 폐기 — %s", tk, _bad)
        else:
            got = _pack(build(px, _q), "edgar")
            if got:
                return got, None
        # ⚠️ **20-F 제출사는 분기 프레임이 아예 없다**(2026-08-22 NVMI/Nova Ltd
        # — 이스라엘 법인). 분기 프레임은 10-Q 에서만 나오므로 외국 사모발행사
        # (foreign private issuer)는 분기가 0개이고, 그러면 yfinance 연간 4점
        # 으로 떨어져 '최고/최저'가 이름값을 못 했다. EDGAR 는 **연간**을 10년
        # 넘게 주므로 그걸 먼저 쓴다 — 10-K 제출사도 이 경로가 더 길다.
        # 연차로 내려가는 사유는 **경우마다 다르다** — 라벨이 하나로 단정하면
        # 거짓말이 된다(2026-08-23 KLAC: 10-Q 를 내는데 '분기 미제출'이라 적혔다).
        _pack.path_note = edgar_annual_reason(h.get("quarterly"), _ttm, _a, _bad)
        got = _pack(build(px, _a, annual=True), "edgar-a")
        if got:
            return got, None
    if mkt == "JP":
        # 야후는 JP 연간 손익을 4~5열밖에 안 준다(2026-08-22 프로브 실측) —
        # 유가증권보고서 한 부가 **5기**를 담으므로 두 부면 10년이다.
        # 실패하면 아래 yfinance 폴백으로 그대로 흘러간다.
        try:
            from bot.edinet_xbrl import eps_rows as _ed_eps
            e = _ed_eps(tk, years=years)
        except Exception as exc:                               # noqa: BLE001
            log.debug("per_band: EDINET 실패 %s: %s", tk, exc)
            e = []
        got = _pack(build(px, _conv(e), annual=True), "edinet")
        if got:
            return got, None
    # 원천이 PER 을 **직접** 주는 시장 — 우리가 EPS 로 만들 필요가 없다.
    _direct = {"TW": (tw_per_rows, "finmind"),
               "CN_A": (baidu_per_rows, "baidu"),
               "HK": (baidu_per_rows, "baidu")}
    if mkt in _direct:
        _fn, _basis = _direct[mkt]
        got = _pack(assemble(_fn(tk, px, years)), _basis)
        if got:
            return got, None
    # 폴백 — 분기(TTM) 먼저, 그것도 모자라면 연간.
    q = _eps_rows_from_snapshot(snap, "quarterly")
    got = _pack(build(px, _conv(q)), "yf-q")
    if got:
        return got, None
    a = _eps_rows_from_snapshot(snap, "annual")
    got = _pack(build(px, _conv(a), annual=True), "yf-a")
    if got:
        return got, None
    # 잘라낸 뒤 점이 모자라 못 만든 경우엔 **잘라낸 사유**를 말해야 한다 —
    # "EPS 이력이 부족" 이라고만 하면 원천이 안 준 것으로 읽힌다(#129·#131).
    if _conv.note:
        return None, (_conv.note + " 남은 구간이 밴드 최소치(4점)에 못 미쳐 "
                                   "표를 만들지 못했습니다.")
    return None, (_pack.reason
                  or "EPS 이력이 부족해 PER 밴드를 만들지 못했습니다.")


# ── 요약(최근 N년 평균·최저·최고 + 현재 PER) ────────────────────────────────
# 사용자 2026-08-22: "5년 평균과 최저점, 최고점을 추가해줘. 여기 위에 …
# 그리고 PER 은 주가에 따라 매일 바뀌잖아. 그게 고려된거 맞지?"
#
# ⚠️ **안 되고 있었다.** 표의 마지막 행은 EPS 기간(분기)에 붙은 **월봉** 종가라
# 최대 한 달 낡았고, KR 은 FnGuide 밴드를 12시간 캐시로 받는다. 그래서 현재
# PER 은 **라이브 시세**로 다시 만든다 — 못 받으면 마지막 관측으로 되돌아가되
# 어느 쪽인지 `per_now_basis` 로 밝힌다(침묵이 최악, #43).
#
# ⚠️ PER 은 주가에 **선형**이다(PER = 주가 × k). 원천별로 k 를 따로 적을 수도
# 있지만(비-KR 1÷TTM EPS · KR 최고배수÷밴드선) 그러면 두 벌이 되어 언젠가
# 갈라진다 — **표의 마지막 행**에서 `k = PER ÷ 주가` 로 만든다(#33 파생 칸은
# 화면의 다른 칸에서, #38 산식은 한 곳). 그러면 현재 PER 이 정의상 이력 행과
# 같은 기준이고, 사용자가 눈으로 나눠 봐도 맞는다.


def _ymd_minus_years(ymd: str, years: int) -> str:
    """'YYYY-MM-DD' − N년. 2/29 는 2/28 로 내린다."""
    y, m, d = (int(x) for x in ymd[:10].split("-"))
    y -= years
    if m == 2 and d == 29:
        d = 28
    return f"{y:04d}-{m:02d}-{d:02d}"


def summary(rows: list | None, *, years: int = 5,
            price_now=None) -> dict | None:
    """PER 이력 → {"avg","min","max","n","from","to","span_years",
    "per_now","per_now_basis"} 또는 None(관측 부족).

    ⚠️ 창은 **날짜로** 자른다 — 위치(`rows[-60:]`)로 자르면 관측이 성길 때
    '5년'이 거짓말이 된다(#29). 실제로 걸린 구간을 `from`/`to` 로 돌려주고
    화면이 그걸 라벨로 쓴다(요청한 5년보다 짧으면 짧다고 적힌다).
    """
    pts, px_by_period = [], {}
    for r in (rows or []):
        if not isinstance(r, dict):
            continue
        p, v = str(r.get("period") or "")[:10], _f(r.get("per"))
        if len(p) == 10 and v is not None and v > 0:
            pts.append((p, v))
            px_by_period[p] = _f(r.get("price"))
    if not pts:
        return None
    # ⚠️ 원천이 최신부터 줄 수 있다 — **정렬한 뒤**의 마지막이 최신이다
    # (문서 순서의 마지막을 쓰면 조용히 옛 행을 '현재'로 삼는다).
    pts.sort()
    last_per = pts[-1][1]
    last_px = px_by_period.get(pts[-1][0])
    cut = _ymd_minus_years(pts[-1][0], years)
    win = [(p, v) for p, v in pts if p >= cut]
    if len(win) < 4:                 # 점 두세 개짜리 '평균'은 이름값을 못 한다
        return None
    vals = [v for _p, v in win]
    y0, y1 = win[0][0], win[-1][0]
    span = (int(y1[:4]) - int(y0[:4])) + (int(y1[5:7]) - int(y0[5:7])) / 12.0
    # PER = 주가 × k. k 는 **표의 마지막 행**에서 직접 만든다 — 원천별로 따로
    # 적으면(비-KR 1÷EPS · KR 최고배수÷밴드선) 언젠가 갈라지고, 사용자가 눈으로
    # 나눠 봤을 때 이력 행과 안 맞는다(#33·#38).
    k = (last_per / last_px) if (last_px and last_px > 0 and last_per) else None
    px = _f(price_now)
    if k and k > 0 and px and px > 0:
        per_now, basis = round(px * k, 2), "live"
    else:
        per_now, basis = round(win[-1][1], 2), "last"
    return {"avg": round(sum(vals) / len(vals), 2),
            "min": round(min(vals), 2), "max": round(max(vals), 2),
            "n": len(win), "from": y0, "to": y1,
            "span_years": round(span, 1), "want_years": years,
            "per_now": per_now, "per_now_basis": basis,
            "price_now": round(px, 2) if basis == "live" else None}


def live_price(ticker: str, last_obs=None, hint=None) -> float | None:
    """현재가(실시간). 실패·이상치면 None → 표가 마지막 관측으로 되돌아간다.

    ⚠️ 검증 기준(`last_obs`)이 **월봉**이라 최대 한 달 낡았다. 그래서
    `chart_data._validate_live_price` 의 일일밴드(KR ±35%)를 그대로 쓰면
    정당한 한 달 등락을 reject 한다 — 여기서 거를 대상은 일일 글리치가 아니라
    **통화 뒤섞임·분할 미조정** 같은 자릿수 사고이므로 0.2~5배로 넓게 본다.
    """
    try:
        from bot.market import detect_market
        mkt = detect_market(ticker)
    except Exception:                                          # noqa: BLE001
        mkt = "US"
    def _ok(v):
        """자릿수 사고만 거른다 — 기준(월봉)이 낡아 일일밴드는 못 쓴다."""
        v = _f(v)
        if v is None or v <= 0:
            return None
        ref = _f(last_obs)
        if ref and ref > 0 and not (0.2 <= v / ref <= 5.0):
            log.warning("per_band: 현재가 이상치 %s: %s (마지막 관측 %s) — 무시",
                        ticker, v, ref)
            return None
        return v

    q = None
    try:
        if mkt == "KR":
            from bot.naver_quote import fetch_kr_quote as _q
        elif mkt == "TW":
            from bot.tw_quote import fetch_tw_quote as _q
        else:
            from bot.world_quote import fetch_world_quote as _q
        q = _q(ticker)
    except Exception as exc:                                   # noqa: BLE001
        # ⚠️ **화면이 이미 아는 값으로 되돌아간다**(2026-08-23 JBL 실측:
        # 헤더는 $313.21 을 띄우는데 밴드만 "실시간 시세를 못 받았습니다" 라며
        # 마지막 월봉 364.56 으로 현재 PER 45.74x 를 만들었다 — 같은 화면의
        # 밸류에이션 탭은 39.20x 였다). 한 사실에 두 경로를 두면 갈라진다(#38).
        log.debug("per_band: 현재가 실패 %s: %s — 스냅샷으로 폴백", ticker, exc)
        return _ok(hint)
    # 응답이 비었거나 이상치여도 화면이 아는 값이 있으면 그걸 쓴다.
    return _ok((q or {}).get("price")) or _ok(hint)


# ── 밴드 **차트** (사용자 2026-08-22 "외국종목도 PER 밴드차트 만들수 있으면") ──
# FnGuide 는 KR 만 밴드선을 준다. 비-KR 은 재료(주가·TTM EPS)가 이미 표에 있고
# 밴드선의 정의가 곧 `배수 × 그 시점 EPS` 이므로 **표에서 그대로 만든다** —
# 표와 차트가 같은 rows 에서 나오므로 둘이 갈라질 수 없다(#38).
#
# ⚠️ 화면의 `drawBand` 가 FnGuide 모양을 그대로 먹으므로 **그 모양으로** 낸다
# (렌더러를 두 벌로 만들면 축·색·갭 규약이 갈라진다). PBR 은 하지 않는다 —
# BPS 이력을 안 받고 있고, 사용자가 "PBR 은 안해도 돼" 라고 했다.


def _ms(ymd: str) -> int | None:
    """'YYYY-MM-DD' → epoch ms(UTC). drawBand 가 ms 축을 쓴다."""
    import datetime as _dt
    try:
        d = _dt.date(int(ymd[:4]), int(ymd[5:7]), int(ymd[8:10]))
    except (ValueError, IndexError):
        return None
    return int(_dt.datetime(d.year, d.month, d.day,
                            tzinfo=_dt.timezone.utc).timestamp() * 1000)


def chart_block(tbl: dict | None, prices: list | None = None) -> dict | None:
    """표 payload(+월봉 가격) → FnGuide 모양 밴드차트 블록. 재료가 없으면 None.

    밴드선(t) = 배수 × TTM EPS(t) = '그 배수였다면 그때 주가가 얼마'.

    ⚠️ `prices`(월봉)를 주면 **가격을 그 해상도로** 그린다. 표의 rows 만 쓰면
    EPS 기간마다 한 점이라 10년이 40점뿐이고, 분기 사이 등락이 통째로 사라진다
    (FnGuide 는 월 해상도다 — 같은 화면에서 국내만 촘촘하면 안 된다).
    그 시점 EPS 는 **직전 확정 분기**를 계단으로 쓴다 — 미래 EPS 를 끌어오면
    그때 존재하지 않던 밴드가 된다(#28 빈티지 오염).

    ⚠️ EPS ≤ 0 인 시점은 **선을 잇지 않는다**(None) — 적자 구간의 PER 은 음수·
    발산이라 0 으로 이으면 축이 통째로 망가진다(FnGuide 도 그 구간을 0 으로
    보내고 화면이 갭 처리한다 — 같은 규약을 지킨다).
    """
    rows = (tbl or {}).get("rows") or []
    bands = (tbl or {}).get("bands") or []
    if len(rows) < 4 or len(bands) < 4:
        return None
    # 표의 rows 가 곧 TTM EPS 시계열이다(기간 → 그 기간의 TTM EPS).
    ttm = sorted((str(r.get("period") or "")[:10], _f(r.get("eps")))
                 for r in rows if str(r.get("period") or ""))
    src = ([(str(d)[:10], _f(v)) for d, v in prices] if prices
           else [(str(r.get("period") or "")[:10], _f(r.get("price")))
                 for r in rows])
    # 첫 EPS 기간보다 앞선 주가는 **버린다** — 밴드가 없는 구간이 길게 붙으면
    # 정작 볼 구간이 오른쪽 끝으로 짜부라진다(가격 이력이 EPS 보다 길다).
    first = ttm[0][0] if ttm else ""
    pts = []
    for d, px in sorted(src):
        ms = _ms(d)
        if ms is None or px is None or d < first:
            continue
        e = None
        for p, v in ttm:                # 직전 확정 분기(계단)
            if p > d:
                break
            e = v
        pts.append((ms, px, e))
    if len(pts) < 4:
        return None
    mult = [_f(b.get("mult")) for b in bands[:4]]
    if not any(m for m in mult):
        return None
    return {"mult": [m or 0.0 for m in mult],
            "price": [[ms, px] for ms, px, _e in pts],
            "bands": [[[ms, (round(m * e, 4) if (m and e and e > 0) else None)]
                       for ms, _px, e in pts] for m in mult]}


def currency_symbol(ticker: str) -> str:
    """밴드차트 y축 통화 기호. 시장 설정 **단일 출처**에서 읽는다(#38) —
    화면에 '₩' 를 박아 두면 해외 종목 축이 원화로 거짓말한다."""
    try:
        from bot.market import MARKET_CONFIG, detect_market
        return MARKET_CONFIG[detect_market(ticker)].get("currency_symbol") or "$"
    except Exception:                                          # noqa: BLE001
        return "$"


# ── 통화 정합 (사용자 2026-08-22 TSM "PER 도 너무 낮고") ─────────────────────
# ⚠️ **재무제표 통화 ≠ 거래 통화**인 종목이 있다. TSM 실측: yfinance 가 주는
# 주당순이익이 NT$327.35(ADR 주당, 보통주×5)인데 주가는 US$302.33 이라 그냥
# 나누면 PER 0.92 가 나왔다 — 실제로는 ≈28 이다. ADR(TSM·ASML·BABA…) 에서
# 흔하고, 화면은 "너무 낮다"로만 보인다(#34 의 통화판, #88 부호 규약의 사촌).
#
# 처방: 두 통화가 다르면 **그 시점 환율로 EPS 를 환산**한다(과거 PER 은 실제로
# 환율에 의존했으므로 이게 근사가 아니라 정의다). 환율을 못 받으면 밴드를
# **만들지 않는다** — 통화가 섞인 배수는 빈칸보다 나쁘다(#32).
#
# ⚠️ 거래통화를 접미사로 **추정**한 경우엔 비교하지 않는다 — 미등록 접미사가
# USD 로 떨어져 멀쩡한 종목을 막는다(대시보드 동종비교의 같은 교훈).


def _fx_one(sym: str, years: int) -> list[tuple[str, float]]:
    """한 환율 심볼의 월 종가. 실패는 빈 리스트."""
    try:
        from bot.chart_data import fetch_chart_payload
        pay = fetch_chart_payload(sym, interval="1mo",
                                  period="max" if years >= 10 else "5y",
                                  lite=True) or {}
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: 환율 실패 %s: %s", sym, exc)
        return []
    ts, cl = pay.get("times") or [], pay.get("close") or []
    return sorted((str(t)[:10], float(c)) for t, c in zip(ts, cl)
                  if c is not None and float(c) > 0)


def _fx_monthly(from_cur: str, to_cur: str, years: int) -> list[tuple[str, float]]:
    """[(YYYY-MM-DD, from→to 환율)] 월 해상도. 실패는 빈 리스트.

    ⚠️ 야후는 쌍에 따라 **한 방향만** 있다(`USDTWD=X` 는 있는데 `TWDUSD=X`
    는 비는 식). 정방향이 비면 **역방향을 받아 뒤집는다** — 한 방향만 보고
    포기하면 멀쩡한 종목이 통째로 밴드를 잃는다. 폴백은 로그로 알린다(#42a).
    """
    if not from_cur or not to_cur or from_cur == to_cur:
        return []
    fwd = _fx_one(f"{from_cur}{to_cur}=X", years)
    if fwd:
        return fwd
    inv = _fx_one(f"{to_cur}{from_cur}=X", years)
    if inv:
        log.info("per_band: 환율 역방향 사용 %s%s=X → 역수", to_cur, from_cur)
        return [(d, 1.0 / r) for d, r in inv if r]
    return []


def convert_eps(eps_rows: list | None, fx: list | None) -> list:
    """EPS 행을 **그 기간의 환율**로 환산. 환율이 없는 기간은 **버린다**.

    ⚠️ 현재 환율 하나로 전 기간을 환산하면 과거 PER 이 그때 존재하지 않던
    값이 된다(#28 빈티지 오염). 기간 **이하의 마지막** 환율을 쓴다.
    """
    rates = sorted((str(d)[:10], _f(v)) for d, v in (fx or [])
                   if _f(v) and _f(v) > 0)
    if not rates:
        return []
    out = []
    for p, v in (eps_rows or []):
        d, val = str(p)[:10], _f(v)
        if not d or val is None:
            continue
        prior = [r for dd, r in rates if dd <= d]
        if not prior:
            continue                     # 그 시점 환율을 모른다 — 버린다
        out.append((d, val * prior[-1]))
    return out


# PER 이 이 범위를 벗어나면 **단위·통화 사고**로 본다. 정상 기업의 PER 이
# 1배 미만이거나 500배를 넘는 일은 드물고, 그런 값이 밴드에 섞이면 최고·최저가
# 통째로 망가진다. 통화 가드가 1차, 이건 우리가 못 본 실패모드를 잡는 2차다.
_PER_SANE = (1.0, 500.0)


def implausible_reason(rows: list | None) -> str | None:
    """PER 시리즈가 단위·통화 사고로 보이면 사유, 아니면 None."""
    vals = sorted(v for v in ((_f(r.get("per")) if isinstance(r, dict) else None)
                              for r in (rows or [])) if v is not None)
    if not vals:
        return None
    med = vals[len(vals) // 2]
    if med < _PER_SANE[0]:
        return (f"계산된 PER 중앙값이 {med:.2f} 배로 비정상입니다 — 주가와 "
                f"주당순이익의 단위·통화가 어긋난 것으로 보여 표시하지 않습니다.")
    if med > _PER_SANE[1]:
        return (f"계산된 PER 중앙값이 {med:,.0f} 배로 비정상입니다 — 주가와 "
                f"주당순이익의 단위·통화가 어긋난 것으로 보여 표시하지 않습니다.")
    return None


# ── 대만: 원천이 PER 을 **직접** 준다 (사용자 2026-08-22 TSMC) ───────────────
# ⚠️ 사용자 "기간이 짧은건 야후때문에 어쩔수 없는거야? 그리고 분기로는 안되는
# 거야? 연단위밖에 안돼?" — yfinance 는 분기 손익을 4~5개만 줘서 TTM 이 1~2점
# 뿐이라 밴드 최소치(4점)를 못 넘고, 연간도 4개년뿐이다. 그래서 TSMC 가 연 4점
# 짜리 밴드였다.
# 대만은 FinMind `TaiwanStockPER` 가 **일별 PER/PBR** 을 준다(무료·무키) —
# 우리가 EPS 로 만들 필요 없이 원천이 완제품을 준다. 월말로 추려 쓴다.
# ⚠️ EPS 칸은 `주가 ÷ PER` 로 되짚는다 — 화면의 다른 칸에서 파생시켜야
# 사용자가 눈으로 나눠 봐도 맞는다(#33).


def _month_end_samples(rows: list) -> list[tuple[str, float]]:
    """[(YYYY-MM-DD, 값)] → 달마다 **마지막 관측** 하나. 일별을 월로 추린다."""
    by_month: dict[str, tuple[str, float]] = {}
    for d, v in sorted(rows):
        by_month[str(d)[:7]] = (str(d)[:10], float(v))
    return [by_month[m] for m in sorted(by_month)]


def rows_from_per_history(pts: list | None, prices: list | None) -> list:
    """[(YYYY-MM-DD, PER)] + 월봉 주가 → [(기간, 주가, EPS, PER)].

    **원천이 PER 을 직접 주는 시장의 공용 조립기**(대만 FinMind · 중국
    AKShare). 시장마다 복제하면 표본 추리기·주가 조인 규약이 갈라진다(#38).

    주가는 **우리 월봉**에서 그 시점 이하 마지막 관측을 쓴다(#28) — 두 원천을
    섞되 EPS 를 `주가 ÷ PER` 로 되짚어 화면 세 칸이 서로 맞게 한다(#33).
    """
    pts = [(str(d)[:10], _f(v)) for d, v in (pts or [])]
    pts = [(d, v) for d, v in pts if len(d) == 10 and v is not None and v > 0]
    if not pts:
        return []
    px = sorted((str(d)[:10], _f(v)) for d, v in (prices or [])
                if _f(v) and _f(v) > 0)
    out = []
    for d, per in _month_end_samples(pts):
        prior = [v for dd, v in px if dd <= d]
        if not prior:
            continue
        price = prior[-1]
        out.append((d, price, round(price / per, 4), round(per, 2)))
    return out


def tw_per_rows(ticker: str, prices: list | None, years: int = 10) -> list:
    """대만 — FinMind `TaiwanStockPER` 일별 PER."""
    try:
        from bot.finmind_client import fetch_per_pbr
        raw = fetch_per_pbr(ticker, days=365 * years + 40) or []
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: FinMind PER 실패 %s: %s", ticker, exc)
        return []
    pts = [(r.get("date"), r.get("PER")) for r in raw if isinstance(r, dict)]
    return rows_from_per_history(pts, prices)


def baidu_per_rows(ticker: str, prices: list | None, years: int = 10) -> list:
    """중국 A주·홍콩 — 바이두 股市通 일별 PER 을 월말 표본으로.

    ⚠️ 홍콩이 이 경로를 특히 필요로 한다: 야후가 HK 손익을 **반기**로만 줘서
    분기 TTM EPS 가 안 만들어지고(2026-08-22 프로브: Total Revenue 5열 중 1개
    채움), 연간 4점으로는 밴드가 이름값을 못 한다.

    ⚠️ 원천을 **직접** 부른다 — 옛 판은 `akshare.stock_a_indicator_lg` 에
    기대 있었는데 설치본 v1.18.62 엔 그 이름이 없어 조용히 0행이었다(#151).
    재료를 모아 계산하기 전에 **원천이 그 값을 직접 주는지** 확인할 것(#141).
    """
    try:
        from bot.akshare_client import get_akshare
        raw = get_akshare().per_history(ticker, years=years) or []
    except Exception as exc:                                   # noqa: BLE001
        log.debug("per_band: 바이두 PER 실패 %s: %s", ticker, exc)
        return []
    return rows_from_per_history(raw, prices)

# ── EPS 파이프라인 진단 CLI (2026-08-27, NVDA 결산분기 공백 추적 #259) ──────
_EXPLAIN_VER = 1


def explain(ticker: str) -> None:
    """US(EDGAR) 밴드 EPS 파이프라인을 단계별로 찍는다 — 화면과 **같은
    함수들**을 같은 순서로 태운다(#35). '없는 기간'이 어느 관문(원천 부재 /
    복원 폐기 / 연속성)에서 생겼는지 사유를 말한다(#82·#149 단계별 계수)."""
    import sys
    print(f"per_band explain v{_EXPLAIN_VER} · 인터프리터 {sys.executable}")
    tk = (ticker or "").upper()
    from bot.edgar_eps import eps_history
    h = eps_history(tk, years=10) or {}
    q0, a0 = h.get("quarterly") or [], h.get("annual") or []
    qf, af = h.get("q_filed") or {}, h.get("a_filed") or {}
    print(f"① EDGAR: 분기 {len(q0)}개 · 연간 {len(a0)}개 · "
          f"filed 맵 q={len(qf)}/a={len(af)} (tag={h.get('tag')})")
    if not q0 and not a0:
        print("   원천 0건 — CIK/커버리지부터 의심")
        return
    closes, sp, known = _price_history(tk, 10)
    print(f"② 분할: {'응답에 포함' if known else '별도 조회'} → "
          + (" · ".join(f"{d} {r:g}:1" for d, r in dedupe_splits(sp))
             if sp else "없음"))
    q1, det_q = adjust_eps_by_filed(q0, qf, sp)
    a1, det_a = adjust_eps_by_filed(a0, af, sp)
    print(f"③ 제출일 확정 환산: 분기 {'적용' if det_q else '변화 없음'} · "
          f"연간 {'적용' if det_a else '변화 없음'}")
    # 화면(_conv)과 같은 분기 — 기저가 사실로 확정됐으면 측정 정합·잘라내기
    # 를 태우지 않는다(#259 3차, #35 프로브는 화면 경로 그대로).
    if basis_established_by_filed(q1, qf) and basis_established_by_filed(a1, af):
        q2, a2 = q1, a1
        print("④ 측정 정합: 생략 — 전 행의 기저가 제출일로 확정됨"
              "(남은 급변은 실적)")
    else:
        q2, st_q = reconcile_eps_splits(q1, sp)
        a2, st_a = reconcile_eps_splits(a1, sp)
        print(f"④ 측정 정합: 분기 {st_q} · 연간 {st_a}")
    tr: list = []
    q3 = refill_fiscal_q4(q2, a2, trace=tr)
    print(f"⑤ 결산분기 재복원: {len(q2)} → {len(q3)}개 분기")
    for line in tr:
        print(f"   · {line}")
    # 연간에 있는데 분기에 끝내 없는 결산일 = 화면 공백의 뿌리
    qset = {str(pp)[:10] for pp, _v in q3}
    holes = [str(pp)[:10] for pp, _v in a2 if str(pp)[:10] not in qset]
    if holes:
        print(f"   ⚠️ 여전히 빠진 결산분기: {holes}")
    ttm = ttm_eps_series(q3)
    print(f"⑥ TTM: {len(ttm)}개 (분기 {len(q3)}개 − 3 기대 "
          f"{max(0, len(q3) - 3)}개)")
    prev = None
    for pp, _v in ttm:
        if prev is not None:
            g = _months_between(prev, pp)
            if g is not None and g > 4:
                print(f"   ⚠️ TTM 공백: {prev} → {pp} ({g}개월)")
        prev = pp
    if ttm:
        print(f"   범위 {ttm[0][0]} ~ {ttm[-1][0]} · 최신 TTM {ttm[-1][1]:.4f}")


def _main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="PER 밴드 EPS 파이프라인 점검")
    ap.add_argument("--explain", metavar="TICKER",
                    help="US(EDGAR) EPS 단계별 진단(예: --explain NVDA)")
    a = ap.parse_args(argv)
    if a.explain:
        explain(a.explain)
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(_main())
