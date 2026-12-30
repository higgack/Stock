"""대시보드 전수 감사 — 보드 4종 + 홈 표면 6종(신선도·검산·교차일관성).

사용자 2026-08-20: "한국 PPI 는 여전히 6월인데 제대로 제때 받아오는지 꼼꼼히
확인해주고 … CPI, PPI, 유동성, 시장타이밍 모두 제대로 작동하는지 다시 꼼꼼히."

`liquidity_audit` 은 유동성 보드 **단위·배치**에 특화돼 있다. 이건 네 보드를
**같은 잣대**(bot/macro_cadence 공표규약)로 한 화면에서 세는 감사다 —
화면 배지와 완전히 같은 판정 경로를 태우므로 둘이 갈라질 수 없다.

각 행마다:
  · 기준일(관측기간) · 기대 관측기간 · 지연 여부
  · 규약이 없어 판정 자체를 못 하는 행(가장 위험 — 조용히 낡는다)

    cd ~/stock && .venv/bin/python -m bot.scripts.board_audit
    cd ~/stock && .venv/bin/python -m bot.scripts.board_audit ppi      # 한 보드만
    cd ~/stock && .venv/bin/python -m bot.scripts.board_audit --all    # 정상행까지 전부
    cd ~/stock && .venv/bin/python -m bot.scripts.board_audit home     # 홈 표면만

v3(사용자 2026-08-20 "글로벌 스냅샷·매크로 스냅샷·시장유동성·다가오는 실적·
최근 리서치액션·관심종목 모두 하나씩 꼼꼼히"): 신선도만으로는 못 잡는 두
부류를 추가했다.
  · **검산** — 화면에 나란히 놓인 숫자끼리 산수가 맞는가.
    (실측: 관심종목 예상 PER 이 현재가÷예상 EPS 와 안 맞았다 — 삼성전자
     247,500÷14,227=17.4 인데 화면은 3.7. 미국 종목은 맞고 국내만 틀려서
     눈으로는 안 보였다.)
  · **교차일관성** — 같은 이름의 지표가 두 화면에서 다른 값인가.
    (실측: PPI 가 글로벌 8.27%(PPIACO) vs 매크로 4.84%(PPIFIS) — 서로 다른
     시리즈를 같은 이름으로 부르고 있었다.)

읽기 전용 · LLM 0 · ₩0.
"""
from __future__ import annotations

import sys

_PROBE_VER = 9   # 9 = 관심종목 목록 파일을 못 읽음을 ❌ 로(결산에 실린다) · 8 = 스냅샷 2개 섹션이 엉뚱한 키를 읽어 늘 통과하던 것 fix


def _p(*a):
    print(*a, flush=True)


def _verdict(row, default):
    """화면 배지와 **같은 경로** — macro_cadence.judge."""
    from bot.macro_cadence import judge
    sid = str(row.get("cadence_id") or row.get("id") or "")
    return sid, judge(sid, str(row.get("latest_date") or ""), default=default)


def _audit_rows(title, rows, default, show_all):
    from bot.macro_cadence import CADENCE
    _p("")
    _p(f"── {title} — {len(rows)}행")
    if not rows:
        _p("   ❌ 0행 — 로더가 아무것도 못 받았다(키·네트워크·원천 확인)")
        return
    late, nojudge, ok = [], [], 0
    for r in rows:
        sid, j = _verdict(r, default)
        if j is None:
            nojudge.append((sid, r))
            continue
        if j["stale"]:
            late.append((sid, r, j))
        else:
            ok += 1
    _p(f"   ✅ 정상 {ok} · ⚠️ 지연 {len(late)} · ❓ 규약없음 {len(nojudge)}")
    for sid, r, j in late:
        _p(f"   ⚠️ {r.get('name','?')[:38]:38} {sid[:22]:22} "
           f"기준 {r.get('latest_date','—')} · 기대 {j['expected']} "
           f"· {j['behind']}기 지연 · {j['why']}")
    for sid, r in nojudge:
        _p(f"   ❓ {r.get('name','?')[:38]:38} {sid[:22]:22} "
           f"기준 {r.get('latest_date','—')} — 공표규약 미등록(조용히 낡을 수 있음)")
    if show_all:
        for r in rows:
            sid, j = _verdict(r, default)
            if j and not j["stale"]:
                _p(f"   ✅ {r.get('name','?')[:38]:38} {sid[:22]:22} "
                   f"기준 {r.get('latest_date','—')} · 기대 {j['expected']}")
    _p(f"   (개별 규약 등록분 {sum(1 for r in rows if str(r.get('cadence_id') or r.get('id') or '') in CADENCE)}행"
       f" · 나머지는 보드 그룹 기본값 {default[0] if default else '없음'}"
       f"{'/' + str(default[1]) + '일' if default else ''})")


def fred_row_asof(data: dict | None) -> str:
    """글로벌 스냅샷 FRED 행의 기준일.

    ⚠️ 원천(`market_overview._fred_fetch_series` · `_fetch_fred_yoy`)은 이 값을
    **`time`** 키로 준다. 감사가 `date`/`asof` 만 보던 탓에 10행 전부 '기준 —'
    으로 찍혔고, 더 나쁘게는 '기준일이 있어야만' ❓ 를 띄우는 분기라 **판정
    불가가 그냥 ✅ 로 통과**했다(2026-08-20 — 실수 #47 이 내 도구에서 재발).
    """
    d = data or {}
    return str(d.get("time") or d.get("date") or d.get("asof") or "")[:10]


def macro_rows(data: dict | None) -> list[dict]:
    """매크로 스냅샷의 카드 행 — `fetch_macro_snapshot()` 은 `domestic` 과
    `global` 두 리스트로 준다(`indicators` 키는 존재한 적이 없다). 감사가 그걸
    읽는 바람에 이 섹션은 **한 번도 아무것도 검사하지 않았다**."""
    d = data or {}
    return list(d.get("domestic") or []) + list(d.get("global") or [])


def _audit_macro_snapshot_rows(rows: list[dict]) -> None:
    """매크로 카드 판정 한 덩어리 — 인라인으로 두면 회귀가 소스 문자열만
    보게 되고, 감사가 화면과 같은 판정을 쓰는지 태워볼 수 없다(#176·#19).

    ⚠️ 실시간 가격 카드는 '관측 기간'이 없다 — **값 수집 시각**으로 판정한다.
    2026-09-08 까지 이 22장(가격·원자재·코인·환율)은 아무 기준도 안 실어 전부
    "❓ 기준일 미표기" 였다. 이 섹션이 스스로 "판정 자체를 못 한다 = 가장
    위험하다"고 적는 바로 그 상태이고, 네이버 값 풀·yf 배치는 실패하면 최대
    24시간 낡은 값을 조용히 돌려준다(#43·#52·#163). 이제 나이가 실려
    지연이면 ⚠️ 로 뜨고, 그건 sweep 이 센다(#250·#303).
    """
    late = [r for r in rows if r.get("asof_stale")]
    live = [r for r in rows if r.get("asof_kind") == "live"]
    noasof = [r for r in rows if not r.get("asof")]
    _p(f"   카드 {len(rows)}개 · ⚠️ 지연 {len(late)} · 실시간(값 수집) "
       f"{len(live)} · 기준 미표기 {len(noasof)}")
    if not rows:
        _p("   ❌ 카드 0개 — 감사가 스냅샷을 못 읽었다(대조 실패, 이상 없음 아님)")
    for r in late:
        _pre = "값 수집" if r.get("asof_kind") == "live" else "기준"
        _age = r.get("value_age_min")
        _p(f"   ⚠️ {str(r.get('label', '?'))[:24]:24} {_pre} {r.get('asof', '—')}"
           + (f" ({_age}분 전)" if isinstance(_age, int) else ""))
    for r in noasof:
        # 실시간 카드가 여기 남으면 값 풀의 나이를 **못 잰** 것이다(히스토리
        # 폴백 등) — '없음'이 아니라 왜 못 쟀는지를 갈래로 말한다(#82).
        # ⚠️ 사유를 감사가 **지어내면 안 된다** — 수집기가 잰 갈래를 그대로
        # 옮긴다(#82·#292 틀린 라벨은 라벨이 없는 것보다 나쁘다).
        _why = ("값 수집 시각 미측정 — "
                + str(r.get("value_age_why") or "사유 미기록")
                if r.get("asof_kind") == "live" else "기준일 미표기")
        _p(f"   ❓ {str(r.get('label', '?'))[:24]:24} {_why}")


def freshness_mark(n_rows: int, latest: str | None, expected: str | None,
                   behind: int | None, grace: int, closed: bool | None) -> str:
    """기준일 판정 한 줄 — **순수 함수**(동작 테스트용).

    ⚠️ 이 판정을 스크립트 안에 인라인으로 두었더니 회귀가 소스 문자열만
    보게 되어, '여유 내 지연을 다시 ✅ 로' 되돌리는 뮤테이션이 **통과**했다
    (실수 #19: 소스 단언은 틀린 값을 축복한다). 값이 걸린 곳은 동작으로
    고정한다.

    세 상태 + 여유 구분:
      ❌ 0행 · 🕒 장중 미확정 봉 · ⚠️ 지연(여유 내/밖) · ✅ 완결 세션
    여유 안이라도 **뒤처진 사실은 말한다** — v6 이 TW 08-18(마지막 완결
    08-19)을 여유 1 에 걸려 ✅ 로 통과시켰다(사용자가 처음 지적한 증상).
    """
    if not n_rows:
        return "❌ 0행"
    if latest and expected and latest > expected:
        if closed is False:
            return f"🕒 장중 미확정 봉({latest}) — 마지막 완결 세션은 {expected}"
        return f"⚠️ 기준일이 기대보다 미래({latest} > {expected}) — 확인 필요"
    if behind:
        if behind > grace:
            return f"⚠️ {behind}거래일 지연"
        return f"⚠️ {behind}거래일 지연(여유 내 — 배지는 안 뜸)"
    return "✅ 완결 세션"


def _audit_favorites() -> None:
    """⑥ 관심종목 — **검산**: 예상 PER = 현재가 ÷ 예상 EPS.

    섹션을 함수로 뺀 것은 태워 볼 수 있게 하려는 것이다(#176 경로는 함수로 존재해야
    베낀다) — 목록 파일을 못 읽은 갈래가 일일 결산에 실리는지를 값으로 잰다.
    """
    _p("")
    _p("── 관심종목 (검산: 예상 PER = 현재가 ÷ 예상 EPS)")
    try:
        from bot import market_favorites as mf
        # ⚠️ v3 는 `get_favorites_with_prices()` 를 그냥 불렀다가 **콜드 캐시**
        # 라 디스크 원본을 받았다 — 현재가는 None 인데 PER 은 종목 담던 날의
        # 값이 남아 108행 전부 '❌ 불일치' 로 오보했다(2026-08-20). 프로브는
        # 화면과 **같은 값**을 봐야 하므로 갱신을 동기로 돌린다.
        favs = mf._compute_favorites_with_prices()
        bad, ok, blank, noprice = [], 0, 0, 0
        for f in favs:
            px, eps, per = (f.get("current_price"), f.get("eps_estimate"),
                            f.get("per"))
            if px is None:
                noprice += 1          # 가격을 못 받은 종목 — 검산 대상 아님
                continue
            if per is None:
                blank += 1            # EPS 없음 → PER 빈칸(정상 동작)
                continue
            if not eps:
                bad.append((f, per, None))
                continue
            calc = px / eps
            if abs(calc - per) <= max(0.02 * abs(per), 0.05):
                ok += 1
            else:
                bad.append((f, per, calc))
        # ⚠️ **판정 글자를 계수 라벨로 쓰지 말 것.** 옛 줄은 불일치가 0건
        # 이어도 `❌ 불일치 0` 을 찍어, ❌ 줄을 결함으로 세는 sweep 이
        # 멀쩡한 결과를 결함으로 보고했다(2026-08-26 실측 — #47 계수 패턴
        # 오류의 생산부판). 라벨에서 글자를 빼고, 줄 앞에 **실제 판정**을 둔다.
        _p(f"   {'❌' if bad else '✅'} {len(favs)}종목 · 검산통과 {ok}"
           f" · 불일치 {len(bad)} · PER 빈칸(EPS 없음) {blank}"
           f" · 가격 미수신 {noprice}")
        if noprice:
            _p(f"      ↪ 가격 미수신 {noprice}건은 상장폐지·심볼 오류 후보 —"
               f" 아래 목록 참고")
            for f in [x for x in favs if x.get("current_price") is None][:8]:
                _p(f"      · {str(f.get('name_kr') or f.get('name'))[:18]:18} "
                   f"{f.get('ticker','')}")
        for f, per, calc in bad[:12]:
            _p(f"   ❌ {str(f.get('name_kr') or f.get('name'))[:16]:16} "
               f"{f.get('ticker',''):12} 화면 PER {per:.2f} · "
               f"현재가 {f.get('current_price')} ÷ EPS {f.get('eps_estimate')} = "
               f"{f'{calc:.2f}' if calc else '계산불가(EPS 0/없음)'}")
    except Exception as exc:                                   # noqa: BLE001
        # 목록 파일을 못 읽은 것은 일시 장애가 아니라 **사람이 고쳐야 하는 결함**이다
        # — ❌ 로 찍어야 일일 결산(sweep 은 ❌ 줄만 센다)이 말한다. 옛 줄 '조회 실패
        # …' 는 결산에 안 실려 무음이었다(델타 리뷰 2026-10-06 L4 · #303). 줄은
        # 혼자서 무엇인지 말한다(#356).
        try:
            from bot.market_favorites import FavoritesUnreadable as _fu
        except Exception:                                      # noqa: BLE001
            _fu = ()
        if isinstance(exc, _fu):
            _p(f"   ❌ 관심종목 — {exc.reason}")
        else:
            _p(f"   조회 실패 {type(exc).__name__}: {exc}")


def _audit_home_surfaces(show_all):
    """홈 대시보드 6종 — 신선도 + **검산** + **교차일관성**."""
    _p("")
    _p("══ 홈 표면 6종 ══")

    # ① 글로벌 시장 스냅샷 — FRED 지표 라벨↔시리즈, 값 유무
    _p("")
    _p("── 글로벌 시장 스냅샷 (핵심 지표)")
    try:
        import bot.market_overview as mo
        from bot.macro_cadence import judge
        rows = mo._fetch_all_fred()
        empty = 0
        for r in rows:
            d = r.get("data") or {}
            sid = r.get("series_id") or ""
            asof = fred_row_asof(d)
            if not d:
                empty += 1
            j = judge(sid, asof) if asof else None
            mark = ("❌ 값 없음" if not d else
                    # 기준일이 없으면 신선도를 **판정할 수 없다** — 조용히 ✅ 로
                    # 넘기면 낡은 값이 영원히 안 보인다(실수 #41).
                    "❓ 기준일 없음(판정 불가)" if not asof else
                    "⚠️ 지연" if j and j["stale"] else
                    "❓ 규약없음" if j is None else "✅")
            _p(f"   {str(r.get('label',''))[:22]:22} {sid:22} "
               f"기준 {asof or '—':10} 값 {str(d.get('value', '—'))[:10]:>10} {mark}")
        if empty:
            _p(f"   ❌ 값이 안 온 지표 {empty}개 — 키·원천 확인")
        if not rows:
            _p("   ❌ 지표 0행 — 감사가 원천을 못 읽었다(대조 실패, 이상 없음 아님)")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")

    # ② 매크로 스냅샷 — 카드별 기준일 + 지연배지 + 기간 시작 라벨
    _p("")
    _p("── 매크로 스냅샷 (카드)")
    try:
        from bot.macro_snapshot import fetch_macro_snapshot
        data = fetch_macro_snapshot()
        rows = macro_rows(data)
        _audit_macro_snapshot_rows(rows)
        # 기간 시작 라벨이 **날짜**인가(어림 '12개월 전' 은 검산이 안 된다)
        fred_rows = [r for r in rows if r.get("period_start") is not None]
        vague = [r for r in fred_rows if not r.get("period_start_asof")
                 and r.get("spark_span") == "12개월"]
        _p(f"   기간 시작 라벨: 날짜 표기 {len(fred_rows) - len(vague)}"
           f" · 어림('N개월 전') {len(vague)}")
        # **평평한 시계열** — 값이 한 번도 안 변하면 원천이 멈춘 것이다.
        flat = [r for r in rows
                if (r.get("spark") or []) and len(set(
                    v for v in r["spark"] if v is not None)) == 1]
        if flat:
            _p(f"   ⚠️ 값이 전혀 안 변하는 카드 {len(flat)}개 — 원천 정지 의심:")
            for r in flat:
                _p(f"      {r.get('label','?')[:24]:24} {r.get('value')} "
                   f"({len(r.get('spark') or [])}점 전부 동일)")
        if show_all:
            for r in rows:
                _p(f"   ✅ {r.get('label','?')[:24]:24} {r.get('value')} "
                   f"· 기준 {r.get('asof','—')}")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")

    # ③ 시장유동성 — 예탁금/신용(금투협) 기준일
    _p("")
    _p("── 시장유동성 (투자자 예탁금·신용)")
    try:
        from bot import fsc_client
        dep = fsc_client.market_deposit()
        asof = (dep or {}).get("date") or (dep or {}).get("basDt") or ""
        from datetime import date, datetime, timedelta
        age = None
        if asof:
            try:
                d = datetime.strptime(str(asof)[:10].replace(".", "-"),
                                      "%Y-%m-%d").date()
                age = (date.today() - d).days
            except ValueError:
                pass
        _p(f"   예탁금 기준일 {asof or '—'}"
           f"{f' ({age}일 전)' if age is not None else ''}"
           f"{'  ⚠️ 금투협은 통상 T+1~2 — 5일 넘으면 확인' if age and age > 5 else ''}")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")

    # ④ 다가오는 실적
    _p("")
    _p("── 다가오는 실적")
    try:
        from datetime import date
        from bot import earnings_calendar as ec
        t = date.today()
        for mkt in ("kr", "us"):
            rows = ec.kr_month(t.year, t.month) if mkt == "kr" else []
            fut = sorted(r for r in (x.get("date", "") for x in rows) if r >= t.isoformat())
            _p(f"   {mkt.upper():3} 이번달 {len(rows):>4}건 · 오늘 이후 {len(fut)}건"
               f" · 가장 가까운 {fut[0] if fut else '—'}")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")

    # ⑤ 최근 리서치 액션
    _p("")
    _p("── 최근 리서치 액션")
    try:
        from bot import naver_research_client as nrc
        # ⚠️ 화면과 **같은 인자**여야 한다 — 캐시 키가 (days_back, limit) 을
        # 포함하므로 기본값(14·25)으로 부르면 감사가 화면이 안 보는 **다른
        # 파일**을 재고, 상세 수집까지 따로 돈다(#35·#264 진단이 비용·운영
        # 상태를 만들지 않는다). 화면은 `market_overview` 가 30일·300건으로 부른다.
        items = nrc.fetch_recent_research_market(limit=300, days_back=30,
                                                 fetch_detail=False)
        dates = sorted({str(i.get("date", ""))[:10] for i in items if i.get("date")})
        _p(f"   {len(items)}건 · 최신 {dates[-1] if dates else '—'}"
           f" · 가장 오래된 {dates[0] if dates else '—'}")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")

    # ⑥ 관심종목 — **검산**: 예상 PER = 현재가 ÷ 예상 EPS(`_audit_favorites`)
    _audit_favorites()

    # ⑦ 교차일관성 — 같은 이름의 지표가 두 화면에서 다른 값인가
    _p("")
    _p("── 교차일관성 (같은 이름 지표가 화면마다 다른가)")
    try:
        import re as _re
        mo_src = open("bot/market_overview.py", encoding="utf-8").read()
        ms_src = open("bot/macro_snapshot.py", encoding="utf-8").read()
        # 라벨은 **한글/공백/괄호**를 포함한 표기이고 시리즈 id 는 대문자·숫자다.
        # v3 초안은 둘을 구분 못 해 `'CPIAUCSL' = PPIACO` 라는 유령 행을 냈다.
        mo_ids = {lbl: sid for lbl, sid in _re.findall(
            r'\("([^"]*(?:PPI|CPI|PCE)[^"]*)",\s*"([A-Z0-9]+)"', mo_src)
            if not _re.fullmatch(r"[A-Z0-9]+", lbl)}
        ms_ids = dict((m[1], m[0]) for m in _re.findall(
            r'\("[a-z_]+",\s*"([^"]+)",\s*"[^"]*",\s*"fred",\s*"([A-Z0-9]+)"', ms_src))
        def _topic(lbl):
            for t in ("PPI", "CPI", "PCE"):
                if t in lbl.upper():
                    return t
            return ""

        def _qualifier(lbl, topic):
            """주제어·시장접두어·(YoY) 를 뺀 나머지 = 구분자."""
            out = _re.sub(r"\(YoY\)|미국|글로벌|US\b", "", lbl)
            return _re.sub(r"[\s()]+", "", out.replace(topic, ""))

        for lbl, sid in mo_ids.items():
            topic = _topic(lbl)
            twin = ms_ids.get(sid)
            rivals = [(s, l) for s, l in ms_ids.items()
                      if s != sid and _topic(l) == topic]
            if twin:
                _p(f"   ✅ '{lbl}' = {sid} — 매크로도 같은 시리즈")
                continue
            if not rivals:
                _p(f"   ✅ '{lbl}' = {sid} — 매크로엔 같은 주제 지표 없음")
                continue
            rs, rl = rivals[0]
            # 두 화면이 **다른 시리즈**를 쓰는 건 문제가 아니다. 문제는
            # 라벨만 보고 구분이 안 되는 것 — 그때만 경고한다.
            if _qualifier(lbl, topic) and _qualifier(rl, topic):
                _p(f"   ✅ '{lbl}'({sid}) vs 매크로 '{rl}'({rs}) — 라벨로 구분됨")
            else:
                _p(f"   ⚠️ '{lbl}'({sid}) vs 매크로 '{rl}'({rs}) — **같은 이름,"
                   f" 다른 시리즈**라 한쪽이 틀린 것처럼 보인다. 라벨에 기준을"
                   f" 넣을 것")
    except Exception as exc:                                   # noqa: BLE001
        _p(f"   조회 실패 {type(exc).__name__}: {exc}")


def _daily_inst_line(records=None, state=None, now=None) -> str:
    """Daily 기관매수 판정 한 줄 — **화면과 같은 함수**(`status_verdict`)를 쓰고
    저장된 기록만 읽는다(감사가 KRX 를 다시 받으면 자기가 만든 장애를 보고한다,
    #321). 갈래 → 판정 글자: ok ✅ · wait ⚠️(집계 대기 — 원천이 아직) · degraded ⚠️
    (최신이지만 지난 날 하나가 실패해 늦추는 중이거나 수집이 멈춤) · behind/none ❌
    (받아야 할 거래일 기록이 없다 — KRX 가 휴장으로 답한 날은 이미 뺐다) · unknown ❓
    (판정 불가). 기준은 '자료 없음' 카드를 뺀 마지막 기록이다. 순수 함수라 값으로 잰다(#41)."""
    try:
        from bot import daily_inst as di
        recs = di.load_records() if records is None else records
        st = di.load_state() if state is None else state
        kind, line = di.status_verdict(di.latest_real(recs), now, st)
    except Exception as exc:                                   # noqa: BLE001
        return f"   ❓ 조회 실패 {type(exc).__name__}: {exc}"
    mark = {"ok": "✅", "wait": "⚠️", "degraded": "⚠️", "behind": "❌",
            "none": "❌"}.get(kind, "❓")
    text = line.lstrip("✅⏳⚠️❓ ").strip()
    n_real = sum(1 for r in recs if not r.get("nodata"))
    return f"   {mark} 기록 {n_real}거래일 · {text}"


def _holdings_news_line(records=None, state=None, now=None) -> str:
    """🗞️ 보유종목 News 판정 한 줄 — **화면과 같은 함수**(`holdings_news.status_verdict`)로 저장된
    기록만 읽는다(감사가 원천·AI 를 다시 부르면 비용과 자기 장애를 만든다, #321). 갈래 → 글자:
    ok ✅ · wait ⚠️(오늘 집계 시각 전·집계 중) · pending ⚠️(Pros/Cons 대기 — AI 키 없음 포함, 키는
    사람이 넣는다) · fail ❌(집계 못 함·봇 주기 멈춤·원천 장애 — 전멸·25% 이상·한 시장 통째 실패·0건 — ·AI
    정리 실패) · none ❓(보유 종목 없음)."""
    try:
        from bot import holdings_news as hn
        recs = hn.load_records(limit=3) if records is None else records     # 판정엔 최근 며칠이면 된다
        n = hn.count_records() if records is None else len(records)
        st = hn.load_state() if state is None else state
        kind, line = hn.status_verdict(recs, now, st)
    except Exception as exc:                                   # noqa: BLE001
        return f"   ❓ 조회 실패 {type(exc).__name__}: {exc}"
    mark = {"ok": "✅", "wait": "⚠️", "pending": "⚠️", "fail": "❌"}.get(kind, "❓")
    return f"   {mark} 기록 {n}일 · {line}"


def _world_sectors_lines(state=None, now=None) -> list[str]:
    """국가별 섹터 3보드 — 나라마다 한 줄, **화면 상태 줄과 같은 함수**(`market_verdict`)로
    저장된 상태만 읽는다(원천을 다시 부르지 않는다, #321). 원천이 아직 그 세션을 안 실은
    것·휴장 추정·수집 시작 전은 ⚠️(우리가 지금 고칠 수 없다, #260), 수집 실패와 **우리 실패로
    창을 놓친 것**은 ❌. 섹터종목 ETF 보유 목록 줄도 같이(`etf_holdings.holdings_verdict`)."""
    try:
        from bot import world_sectors as ws
        st = ws.load_state() if state is None else state
        out = []
        for m in ws.MARKETS:
            kind, line = ws.market_verdict(m, st, now)
            out.append(f"   {ws.VERDICT_MARK.get(kind, '❓')} {m} {line}")
    except Exception as exc:                                   # noqa: BLE001
        return [f"   ❓ 조회 실패 {type(exc).__name__}: {exc}"]
    # 섹터종목의 ETF 보유 목록 — 목록이 없는 ETF 는 그 칸이 영영 빈다(KRX 로그인 없음 등, #303).
    # 수집 줄과 따로 잰다: 한쪽이 실패해도 다른 쪽은 찍는다.
    try:
        from bot import etf_holdings as eh
        now_ = ws._now(now)
        for m in ws.HOLD_MARKETS:
            kind, line = eh.holdings_verdict(m, now_)
            out.append(f"   {ws.VERDICT_MARK.get(kind, '❓')} {m} 섹터 ETF 보유 목록 — {line}")
    except Exception as exc:                                   # noqa: BLE001
        out.append(f"   ❓ 섹터 ETF 보유 목록 조회 실패 {type(exc).__name__}: {exc}")
    return out


def _vol_card_line(key: str, rec: dict) -> str:
    """변동성 카드 한 줄 — **순수 함수**라 회귀가 값으로 잰다(#176·#41).

    ⚠️ 인라인으로 두면 "이 함수를 부르는가" 라는 모양 검사밖에 못 걸고,
    호출을 남겨 두고 결과를 무시하는 변형이 통과한다(독립 리뷰 2026-09-08
    실측 — 고치려던 `vix … 기준 —` 이 안 잡혔다, #292).

    실시간 값은 종가가 아니라 '기준일' 이 없다 — `기준 —` 로만 찍으면 판정
    불가와 구별되지 않는다(#54·#304). 판정은 **제품의 그 함수**에서 온다
    (#35·#169) — 여기서 재구현하면 화면과 갈라진다.
    """
    from bot import market_timing as mt
    age = mt._vol_age_days(rec.get("date"), rec.get("market"))
    wins = ", ".join(k for k, v in (rec.get("history") or {}).items()
                     if v is not None) or "없음"
    st = mt.vol_asof_label(rec)
    mark = {"unmeasured": " ❌", "stale": " ⚠️", "missing": " ❌"}.get(
        st["verdict"], "")
    stamp = (st["label"] or "기준 미표기") + mark
    return (f"   {key:8} {rec['value']:.1f} · {stamp}"
            f"{f' ({age}일 전)' if age is not None else ''} · "
            f"소스 {rec.get('source') or '—'}"
            f"{' · **캐시**' if rec.get('from_cache') else ''} · 창 [{wins}]")


def main() -> int:
    args = [a for a in sys.argv[1:]]
    show_all = "--all" in args
    want = {a for a in args if not a.startswith("--")}
    from bot import fred_boards as fb
    from bot.macro_cadence import BLS_MONTHLY, GRACE_DAYS
    from bot.env_keys import env_key

    _p(f"board_audit v{_PROBE_VER} · 공표규약 여유 {GRACE_DAYS}일")
    # 실수 #23 — 프로브는 .env 를 안 읽는다. 어느 키가 살아 있는지 먼저.
    # ⚠️ 키 **이름을 틀리면** 있는 키를 '없음'으로 오보한다(v1 이 정확히
    # 그랬다: 실제 이름은 `BOK_ECOS_API_KEY` 인데 `ECOS_API_KEY` 로 물어
    # "❌ 없음" 을 찍었고, 정작 한국 행은 멀쩡히 14/12행 들어왔다).
    # 이름을 손으로 적지 말고 **클라이언트가 쓰는 그대로** 가져온다.
    import re as _re
    keys = ["FRED_API_KEY"]
    try:
        _src = open("bot/bok_ecos_client.py", encoding="utf-8").read()
        keys += sorted(set(_re.findall(r'_env_key\("([A-Z0-9_]+)"\)', _src)))
    except OSError:
        keys.append("BOK_ECOS_API_KEY")
    for k in keys:
        _p(f"   {k}: {'있음' if env_key(k) else '❌ 없음 — 해당 보드는 0행이 된다'}")

    if not want or "ppi" in want:
        rows, _margins, dropped = fb._load_ppi()
        us = [r for r in rows if not str(r.get("id", "")).startswith("ECOS:")]
        kr = [r for r in rows if str(r.get("id", "")).startswith("ECOS:")]
        _audit_rows("PPI 보드 · 미국(FRED/BLS)", us, BLS_MONTHLY, show_all)
        _audit_rows("PPI 보드 · 한국(ECOS)", kr, fb._KR_PPI_CADENCE, show_all)
        if dropped:
            _p(f"   제외 {len(dropped)}종: {', '.join(dropped[:6])}"
               f"{' …' if len(dropped) > 6 else ''}")

    if not want or "cpi" in want:
        rows, dropped = fb._load_cpi()
        us = [r for r in rows if not str(r.get("id", "")).startswith("ECOS:")]
        kr = [r for r in rows if str(r.get("id", "")).startswith("ECOS:")]
        _audit_rows("CPI 보드 · 미국(FRED/BLS)", us, BLS_MONTHLY, show_all)
        _audit_rows("CPI 보드 · 한국(ECOS)", kr, fb._KR_CPI_CADENCE, show_all)
        if dropped:
            _p(f"   제외 {len(dropped)}종: {', '.join(dropped[:6])}"
               f"{' …' if len(dropped) > 6 else ''}")

    if not want or "liq" in want:
        rows, _derived, _score = fb._load_liq()
        _audit_rows("유동성 보드", rows, None, show_all)

    if not want or "timing" in want:
        _p("")
        _p("── 시장타이밍 보드 — 지수 기준일 vs 기대 거래일")
        try:
            import bot.market_calendar as _mc
            _cal_ok = _mc._calendar("KR") is not None
        except Exception:                                      # noqa: BLE001
            _cal_ok = False
        _p(f"   휴장일 캘린더(exchange_calendars): "
           f"{'사용 가능 — 정확 판정' if _cal_ok else '❌ 미설치 — 주중 근사(여유 +1)'}"
           f"{'' if _cal_ok else '  → pip install exchange_calendars 로 정밀해진다'}")
        from bot import market_timing as mt
        for mkt, indices in mt.MARKET_INDICES.items():
            ticker, name = indices[0]
            rows = mt.fetch_index_history(ticker, days=120)
            latest = rows[-1]["date"] if rows else None
            exp, grace = mt._expected_session(mkt)
            behind = (mt._sessions_between(mkt, latest, exp)
                      if latest and exp and latest < exp else 0)
            # 네이버 보강이 가능한 지수인지도 함께 — 뒤처졌는데 대체 소스가
            # 없으면 그 시장은 **구조적으로** 최신이 될 수 없다(사용자
            # 2026-08-20 "난 모두 나라다 가장 최신으로 하는걸 원해").
            # 2026-08-20: ETF 도 시세 클라이언트(tw_quote/world_quote)로
            # 보강된다 — '대체 소스 없음' 은 더 이상 사실이 아니다.
            alt = ("네이버 지수 보강" if ticker.upper() in mt._NAVER_INDEX_FOR
                   else "시세 보강" if mt._quote_tail_supported(ticker)
                   else "보강 불가")
            # ⚠️ v5 는 '기대보다 **미래**인 기준일'도 그냥 ✅ 로 찍었다 —
            # 그건 장중 미확정 봉이라 분산일·FTD·MA 가 부분봉으로 계산된다.
            # 완결/장중을 구분해서 말한다(사용자 2026-08-20: 전 시장이
            # 08-20 인데 기대는 08-19 였다).
            _closed = mt._market_closed_today(mkt)
            mark = freshness_mark(len(rows), latest, exp, behind, grace, _closed)
            _p(f"   {mkt:5} {name[:16]:16} {ticker:10} {len(rows):>4}행 · "
               f"기준 {latest or '—'} · 마지막 완결 {exp}"
               f" · 현지 {'마감' if _closed else '장중/개장전' if _closed is False else '?'}"
               f" {mark}  [{alt}]")
        _p("")
        _p("── Breadth 전략 보드 — 시장별 기준일")
        try:
            from bot import breadth_strategy as bs
            from bot.breadth_sectors import MARKETS as _BM
            for mkt in _BM:
                d = bs.build_market(mkt)
                asof = (d or {}).get("asof")
                exp, grace = mt._expected_session(mkt)
                behind = (mt._sessions_between(mkt, asof, exp)
                          if asof and exp and asof < exp else 0)
                # ⚠️ 기준일이 **비었는데 ✅** 를 찍으면 거짓 안심이다.
                if not asof:
                    mark = "❌ 기준일 없음(수집 실패)"
                elif exp and asof > exp:
                    mark = f"🕒 장중 미확정 봉 — 마지막 완결 세션은 {exp}"
                elif behind and behind > grace:
                    # 한국·미국 밖은 지수를 못 받으면 지난번 것을 그대로 보인다 — 오래 이어지면 고칠 일이다
                    mark = (f"❌ Breadth 전략 {mkt} 자료가 {asof}에서 {behind}거래일째 멈춤" if behind >= grace + 3
                            else f"⚠️ {behind}거래일 지연")
                else:
                    mark = "✅ 완결 세션"
                _p(f"   {mkt:5} 기준 {asof or '—'} · 마지막 완결 {exp} {mark}")
        except Exception as exc:                               # noqa: BLE001
            _p(f"   조회 실패 {type(exc).__name__}: {exc}")

        _p("")
        _p("── 🔋 Bollinger 보드 — 시장별 기준일")
        # Breadth 섹션과 **같은 마킹 규칙**을 쓴다(복제하면 두 보드의 판정이
        # 갈라진다, #38). 대조 대상이 0건이면 ✅ 가 아니라 ❌ 다(#54).
        # ⚠️ **저장된 시계열을 읽는다** — 여기서 `build_market` 을 부르면 매일
        # 6시장 ~1,800종목을 야후에서 다시 받아, 3시간 보드가 이미 받아 둔 것을
        # 중복 지불하고 `yf_paused` 를 건드려 **감사가 자기가 만든 ❌ 를**
        # 보고할 수 있다(독립 리뷰 2026-09-09). 감사가 물을 것은 "보드가 최신을
        # 기록하고 있나"이고 그 답은 파일에 있다 — 보드가 멈추면 기준일이
        # 그대로 굳어 아래 판정이 잡는다.
        try:
            from bot import bollinger_board as bb
            from bot.bollinger import series_rows
            seen = 0
            for mkt in bb.MARKETS:
                rows = series_rows(bb.load_series(mkt))
                asof = rows[-1]["date"] if rows else None
                cnt = rows[-1].get("count") if rows else None
                exp, grace = mt._expected_session(mkt)
                behind = (mt._sessions_between(mkt, asof, exp)
                          if asof and exp and asof < exp else 0)
                if not rows:
                    mark = "❌ 시계열 없음(보드가 한 번도 기록 못 했다)"
                elif not asof:
                    mark = "❌ 기준일 없음(수집 실패)"
                elif exp and asof > exp:
                    mark = f"🕒 장중 미확정 봉 — 마지막 완결 세션은 {exp}"
                elif behind and behind > grace:
                    mark = f"⚠️ {behind}거래일 지연"
                else:
                    mark = "✅ 완결 세션"
                    seen += 1
                _p(f"   {mkt:5} 기준 {asof or '—'} · 마지막 완결 {exp}"
                   f" · 돌파 {cnt if cnt is not None else '—'}종목"
                   f" · 이력 {len(rows)}세션 {mark}")
            if not seen:
                _p("   ❌ 완결 기준일이 하나도 없다 — 보드가 통째로 비어 있다")
        except Exception as exc:                               # noqa: BLE001
            _p(f"   조회 실패 {type(exc).__name__}: {exc}")

        _p("")
        _p("── 🏦 Daily 기관매수 — 기준일")
        _p(_daily_inst_line())

        _p("")
        _p("── 🗞️ 보유종목 News — 오늘 집계·Pros/Cons")
        _p(_holdings_news_line())

        _p("")
        _p("── 🌐 국가별 섹터(섹터혼합·심리지도·섹터종목) — 나라별 수집")
        for _ln in _world_sectors_lines():
            _p(_ln)

        _p("")
        _p("── 시장타이밍 보드 — 변동성 카드")
        snap = mt.fetch_volatility_snapshot()
        for key in ("vix", "vkospi", "move"):
            rec = snap.get(key)
            if not rec:
                _p(f"   {key:8} ❌ 없음 → 카드 생략")
                continue
            _p(_vol_card_line(key, rec))

    if not want or "home" in want:
        _audit_home_surfaces(show_all)

    _p("")
    _p("읽는 법: ⚠️ 지연 = 원천 공표일정 대비 뒤처짐(우리 수집 또는 원천 지연).")
    _p("        ❓ 규약없음 = **판정 자체를 못 한다** — 가장 위험하다(조용히 낡는다).")
    _p("           macro_cadence.CADENCE 에 등록하거나 보드 그룹 기본값을 줄 것.")
    _p("        변동성 '창' 이 비면 시계열이 성겨 날짜 되짚기가 실패한 것(값은 유효).")
    _p("        🕒 장중 미확정 봉 = 오늘 장이 아직 안 끝났는데 오늘 날짜 봉이")
    _p("           들어온 것. 값이 틀린 게 아니라 **확정 전**이라 분산일·FTD·")
    _p("           MA·Breadth 가 부분봉으로 계산된다 — 마감 뒤 사이클에 확정된다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
