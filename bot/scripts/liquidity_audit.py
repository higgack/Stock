"""유동성 대시보드 전 항목 점검 — 배치·단위·신선도.

사용자 2026-08-19: "유동성대시보드에 있는 항목들 모두 확인해서 제대로
배치되었는지, 최신의 데이터를 제대로 그때그때 불러오는지도 다 점검."

세 가지를 한 화면에서 본다:
  ① **배치** — 분류(category)와 단위 표기
  ② **단위** — 화면 표기값이 상식 범위 안인지. TGA 가 `$963.95T`(실제
     $963.95B, 1000배)로 떠 있었다 — FRED `WTREGEN` 이 백만$ 인데 카탈로그가
     십억$ 로 잡고 있었다. 같은 실수를 눈이 아니라 범위로 잡는다.
  ③ **신선도** — `bot/macro_cadence` 규약 대비 지연 여부.

    cd ~/stock && .venv/bin/python -m bot.scripts.liquidity_audit

읽기 전용 · LLM 0 · ₩0.
"""
from __future__ import annotations

import sys

_PROBE_VER = 6

# 표기 단위 → 배수(화면 JS `UM` 과 같은 규약).
_MULT = {"M USD": 1e6, "B USD": 1e9, "M EUR": 1e6, "100M JPY": 1e8}

# ⚠️ **상식 범위**(화면 표기 기준, 절대값). 단위를 틀리면 1000배로 벗어나므로
# 넉넉히 잡아도 잡힌다. 여기 없는 항목은 범위 검사를 하지 않는다(추측 금지).
_SANE = {
    "M2SL": (1e13, 5e13, "M2 는 10~50조 달러"),
    "M1SL": (5e12, 4e13, "M1 은 5~40조 달러"),
    "RMFSL": (5e11, 1e13, "리테일 MMF 는 0.5~10조 달러"),
    "WALCL": (2e12, 1.2e13, "Fed 총자산은 2~12조 달러"),
    "WTREGEN": (2e10, 3e12, "TGA 는 200억~3조 달러"),
    "WRESBAL": (5e11, 5e12, "지준잔고는 0.5~5조 달러"),
    "RRPONTSYD": (0, 3e12, "ON RRP 는 0~3조 달러"),
    "BOGMBASE": (2e12, 1e13, "본원통화는 2~10조 달러"),
    "TOTBKCR": (5e12, 3e13, "상업은행 총자산은 5~30조 달러"),
    "BUSLOANS": (1e12, 5e12, "상업·산업대출은 1~5조 달러"),
    "DPSACBW027SBOG": (5e12, 3e13, "은행 예금은 5~30조 달러"),
}


_NO_META = object()   # '지연 아님' 과 '메타 못 받음'을 가르는 sentinel


def _p(*a):
    print(*a, flush=True)


def _fmt(v: float, unit: str) -> str:
    """화면 JS 와 같은 규약으로 사람이 읽는 문자열."""
    a = v * _MULT.get(unit, 1.0)
    for lim, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(a) >= lim:
            return f"{a / lim:,.2f}{suf}"
    return f"{a:,.1f}"


def _series_meta(sid: str, src: str = ""):
    """원천이 스스로 보고한 **마지막 관측일** 메타. 못 물으면 None.

    ⚠️ 옛 판은 `":" in sid` 면 무조건 None 이라 **비-FRED 는 갈래를 못 갈랐다**
    — 한국 M2 가 3개월 뒤처져도 한국은행이 안 낸 것인지 우리가 못 받은
    것인지 아무 도구도 답하지 못했다(실수 #366). `src` 는 카탈로그가 이미
    싣고 있으므로 매핑을 손으로 열거하지 않는다(#24).
    """
    if src.startswith("ecos:"):
        try:
            from bot.bok_ecos_client import series_meta
            from bot.fred_boards import _ALT_LOOKBACK, _ecos_iso
            m = series_meta(src.split(":", 1)[1],
                            lookback_days=_ALT_LOOKBACK.get(src))
            if not m:
                return None
            # ⚠️⚠️ 포맷은 **대조 상대를 만든 함수**로 한다 — `stale_bucket` 은
            # `str(source_end) == str(asof)` 문자열 동등 비교이고, 화면 asof 는
            # `_alt_history` 가 `_ecos_iso` 로 만든다(`202606` → `2026-06-01`).
            # 첫 판은 `_format_time` 의 `2026-06` 을 넘겨 **월간 ECOS 전 행이
            # '우리 수집 실패(❌)' 로 뒤집혔다**(독립 리뷰 실측) — 이 fix 가
            # 막으려던 바로 그 오판이다(#35·#38·#260).
            _t = m.get("observation_time")
            return {**m, "observation_end": _ecos_iso(_t) if _t else None}
        except Exception as exc:                               # noqa: BLE001
            # silent-fail 금지(#12) — 조용히 None 을 내면 시그니처 변경 같은
            # 우리 버그가 '원천 메타 조회 실패' 로 둔갑한다(실측: 스텁 하나가
            # TypeError 를 내 전 ECOS 행이 폴백으로 떨어졌다).
            _p(f"       ↪ ECOS 메타 조회 예외: {type(exc).__name__}: {exc}")
            return None
    if ":" in sid:                      # AK: 등 아직 안 푼 비-FRED 소스
        return None
    try:
        from bot.fred_client import fetch_series_meta
        return fetch_series_meta(sid)
    except Exception:                                          # noqa: BLE001
        return None


def _hist_cache_mtime(sid: str):
    """보드·감사가 방금 읽은 FRED 히스토리 캐시의 저장 시각(UTC aware). 없으면 None."""
    from datetime import datetime, timezone
    try:
        from bot.fred_client import _CACHE_DIR
        fs = sorted(_CACHE_DIR.glob(f"hist_{sid}_*.json"),
                    key=lambda p: p.stat().st_mtime)
        return (datetime.fromtimestamp(fs[-1].stat().st_mtime, timezone.utc)
                if fs else None)
    except Exception:                                          # noqa: BLE001
        return None


def _parse_last_updated(raw):
    """FRED `last_updated`(예: '2026-11-30 15:16:02-06') → aware datetime. 못 읽으면 None."""
    import re
    from datetime import datetime
    s = str(raw or "").strip()
    if re.search(r"[+-]\d{2}$", s):
        s += ":00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    return d if d.tzinfo else None


def updated_after_cache(meta, cache_at) -> bool:
    """원천이 **우리 캐시를 받은 뒤에** 갱신됐나 — 그렇다면 '원천엔 더 새 게 있다'는
    보드 갱신 주기(TTL) 안의 정상 시차다(2026-12-01 BAA10Y: 원천이 감사 몇 시간 전에
    갱신돼 거짓 ❌). 캐시 뒤에 받고도 없으면 그건 우리 문제다(❌ 유지).

    ⚠️ 다시 받지 않는다 — 진단이 보드가 읽는 캐시를 덮어쓰면 자기가 재는 상태를
    바꾸고(#264·#283), 보드가 실제로 보여 주는 값 대신 새 값을 판정하게 된다.
    재료(갱신 시각·캐시 시각) 중 하나라도 없으면 False(=옛 판정 그대로, #54).
    """
    lu = _parse_last_updated((meta or {}).get("last_updated"))
    return bool(lu and cache_at and lu > cache_at)


def stale_evidence_line(meta: dict) -> str:
    """원천 메타의 **근거 한 줄** — 판정은 이미 끝났고 여기선 재료만 보인다.

    ⚠️ 갈래 사유(`why`)를 계산해 놓고 버리면 운영자는 '판정 불가' 만 본다 —
    **절단(우리 문제)까지 'None' 으로 읽힌다**(#123·#129·#189·#228 계열,
    독립 리뷰 2026-09-13 지적).

    ⚠️ 인라인으로 두면 회귀가 소스 문자열밖에 못 재고, 사유를 출력에서
    빼는 변형이 그대로 통과한다(실측 R4) — 순수 함수로 빼서 **값**으로
    고정한다(#176·#291·#19).
    """
    oe = meta.get("observation_end")
    why = str(meta.get("why") or "").strip()
    lu = str(meta.get("last_updated") or "?")[:19]
    return (f"원천 observation_end={oe or '판정 불가'}"
            + (f" — {why}" if not oe and why else "")
            + f" · last_updated={lu}")


def summary_lines(bad_unit, late, no_rule, src_lag=()) -> list:
    """요약 줄. ⚠️ **세기만 한다** — 이름은 위 표가 이미 댔다.

    옛 코드는 지연 항목을 다시 나열해 같은 결함이 두 번 세어졌다(2026-08-31
    실측: 지연 7건이 sweep 에서 14건). 총계와 소계가 다른 모집단을 세면
    갈라진다(#45·#250).
    """
    out = [f"── 요약: 단위 의심 {len(bad_unit)} · 지연 {len(late)} · "
           f"규약 없음 {len(no_rule)} · 원천 공표 지연 {len(src_lag)}"]
    if bad_unit or late:
        # ⚠️ 판정 글자(❌·⚠️)를 **설명 문구로도** 쓰지 않는다 — sweep 은 줄에
        # 그 글자가 있으면 결함으로 센다. 2026-09-09 실측: 감사가 `❌ 2건`
        # 이라 했는데 하나가 이 줄이었다(#289 그대로 — 위 독스트링이 '세기만
        # 한다'고 적어 놓고 본문이 글리프를 썼다).
        out.append(f"   위 표의 표시된 항목을 볼 것(단위 {len(bad_unit)} · "
                   f"지연 {len(late)})")
    return out


def main() -> int:
    from bot.fred_boards_catalog import LIQ_SERIES
    from bot.macro_cadence import CADENCE, judge, stale_bucket
    _p(f"liquidity_audit v{_PROBE_VER} · 항목 {len(LIQ_SERIES)}개")

    # 화면이 쓰는 **그 로더**로 받는다(별도 경로를 만들면 화면과 어긋난다).
    # ⚠️ 보드와 **같은 함수**(`_liq_history` — 같은 TTL)로 읽는다. 따로 부르던
    # 옛 판은 기본 TTL 5h 로 읽어, 보드라면 이미 버렸을 캐시를 새로 물은 원천
    # 메타와 비교했다(2026-12-01 BAA10Y 거짓 ❌, #35·#38).
    try:
        from bot.fred_boards import _liq_history
        hist = {}
        for s in LIQ_SERIES:
            try:
                hist[s["id"]] = _liq_history(s)
            except Exception as exc:                           # noqa: BLE001
                _p(f"   {s['id']}: 수집 실패 {type(exc).__name__}: {exc}")
                hist[s["id"]] = []
    except Exception as exc:                                   # noqa: BLE001
        hist = None
        _p(f"⚠️ 로더 import 실패({type(exc).__name__}) — 배치·규약만 점검")

    # ⚠️ `src_lag` 는 **못 고치는** 갈래(원천 미게시)라 결함 집계와 분리한다
    #    — 매일 오는 못 고칠 ❌ 는 진짜 ❌ 를 가린다(#182·#260).
    bad_unit, late, no_rule, src_lag = [], [], [], []
    for s in LIQ_SERIES:
        sid, unit = s["id"], s.get("unit", "")
        cat = s.get("category", "—")
        # ⚠️ 반복마다 리셋 — 앞 항목의 메타가 다음 항목의 근거로 새면 감사가
        # 엉뚱한 원문으로 판정한다(#114 루프의 잔여 상태).
        _stale_meta = _NO_META
        pts = (hist or {}).get(sid) or []
        latest = pts[-1] if pts else None
        val = latest[1] if latest else None
        asof = latest[0] if latest else ""

        # ③ 신선도
        if sid not in CADENCE:
            verdict = "⚪ 규약 없음"
            no_rule.append(sid)
        elif not asof:
            verdict = "⚪ 값 없음(수집 실패·키 없음)"
        else:
            j = judge(sid, asof)
            if j is None or j["freq"] == "E":
                verdict = "⚪ 이벤트성"
            elif j["stale"]:
                # ⚠️ 갈래는 **원천이 스스로 보고한 마지막 관측일**이 정한다
                # — 주기 휴리스틱만 쓰면 '원천 미게시'와 '우리 수집 실패'가
                # 같은 기호가 된다(#86·#82). 메타는 **여기서 한 번만** 받고
                # 아래 ↪ 줄이 그걸 재사용한다(두 번 물으면 그 사이 갱신된
                # 값의 나이를 옛 값에 붙인다, #160·#61).
                _stale_meta = _series_meta(sid, s.get("src") or "")
                _oe = (_stale_meta or {}).get("observation_end")
                # ⚠️ 원천은 지금 물었는데 히스토리는 최대 TTL 만큼 묵은 캐시라,
                # 원천이 갱신된 직후엔 같은 시각의 두 값이 아니다(#160). 원천의
                # `last_updated` 가 캐시 저장 시각보다 뒤면 주기 안의 시차(⚠️).
                bucket, verdict = stale_bucket(j, source_end=_oe, asof=asof)
                _cache_at = (_hist_cache_mtime(sid)
                             if bucket == "late" and not s.get("src") else None)
                if bucket == "late" and updated_after_cache(_stale_meta, _cache_at):
                    bucket = "src_lag"
                    verdict = (f"⚠️ 원천이 우리 캐시 뒤에 갱신 — {j['expected']} 까지 "
                               f"나왔어야 함 · 원천엔 {_oe} 까지 있으나 캐시는 "
                               f"{_cache_at:%Y-%m-%d %H:%M} UTC 에 받음(보드 갱신 주기 "
                               f"안의 시차 — 다음 주기에도 남으면 결함으로 판정)")
                if bucket == "late":
                    late.append(f"{sid} {asof}")
                else:
                    src_lag.append(f"{sid} {asof}")
            else:
                verdict = "✅ 최신"

        # ② 단위 상식 범위
        umsg = ""
        if val is not None and sid in _SANE:
            lo, hi, why = _SANE[sid]
            scaled = abs(val * _MULT.get(unit, 1.0))
            if not (lo <= scaled <= hi):
                umsg = f"  ❌ 단위 의심({why}) — 표기 {_fmt(val, unit)}"
                bad_unit.append(f"{sid} {_fmt(val, unit)} ({why})")

        _p(f"  {sid:20} {cat:12} {unit:9} "
           f"{(_fmt(val, unit) if val is not None else '—'):>12} "
           f"{asof:10} {verdict}{umsg}")
        # ⚠️ 문제 있는 항목은 **판단 재료를 그 자리에** 남긴다 — 다음 턴에
        # 또 물어보지 않아도 되게(실수 #12: 확인 명령 왕복 줄이기).
        if umsg:
            _p(f"       ↪ 원시값 {val:,} · 배수 {_MULT.get(unit, 1):g} "
               f"(원시가 다른 단위면 카탈로그 unit 을 고쳐야 한다)")
        if _stale_meta is not _NO_META:
            _p(f"       ↪ 최근 관측 {[d for d, _v in pts[-4:]]}")
            # ⚠️ 위 판정이 **이미 이 메타로** 갈렸다 — 여기선 근거만 보인다.
            # 예전엔 갈래를 주기로 정해 놓고 이 줄만 사실을 말해, 화면과
            # 판정이 다른 얘기를 했다(#123·#189·#228 계산해 두고 안 쓰기).
            if _stale_meta is None:
                _p("       ↪ 원천 메타 조회 실패(키 부재·네트워크) — 주기 "
                   "규약으로 폴백했다(단정 아님, #12)")
            else:
                _p("       ↪ " + stale_evidence_line(_stale_meta))

    _p("")
    for _ln in summary_lines(bad_unit, late, no_rule, src_lag):
        _p(_ln)
    return 0


if __name__ == "__main__":
    sys.exit(main())
