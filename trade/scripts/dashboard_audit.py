"""수출입(trade) 대시보드 전수 감사 — 화면 vs store.db 대조 + 생성물 무결성.

사용자 2026-08-20: "Trade 도 감사만들어줘" — NOAH 쪽 감사(bot/audit_sweep)와
같은 원칙이되, trade 는 **별도 체크아웃(~/stock-trade)·별도 데이터(~/.trade)**
에서 돌므로 여기(trade/scripts) 전용 진입점 + 전용 타이머로 돈다.

원칙(루트 CLAUDE.md 실수기록 준용):
  · 화면이 쓰는 **그 로더**(store.stats / list_all_alerts dedup / 아카이브
    load_runs)로 재계산해 화면 숫자와 대조한다(#35).
  · 대조 대상 파싱이 0건이면 '이상 없음'이 아니라 **감사 실패(❌)**(#47).
  · 여유(grace)로 사실을 덮지 않는다 — 뒤처짐은 항상 말한다(#41).

보는 것:
  ① index.html 헤더 vs store.db — 총/최신/수출/수입/잠정/확정/품목 7개 숫자
  ② 갱신 신선도 — 10분 재렌더 주기(trade-bot-dashboard-refresh.timer) 대비
  ③ 참조 파일 무결성 — lazy 패널·nav 형제 페이지가 실재하고 비어있지 않은가
     (regen 실패는 WARNING 로그뿐이라 끝상태는 아무도 안 본다 — 여기서 본다)
  ④ 아카이브 카운트 — report/industry 아카이브 '총 N건' vs jsonl 로더
  ⑤ 미파싱 백로그 — eval_misses.jsonl 이 비어있지 않으면 헤더에 백로그 줄

실행(수동 · VM trade 체크아웃):
    cd ~/stock-trade && .venv/bin/python -m trade.scripts.dashboard_audit
자동: trade-bot-dashboard-audit.timer (매일 08:10 KST) — ❌ 있을 때만
텔레그램(health_check 와 같은 _notify · 무음 규율).

읽기 전용 · LLM 0 · ₩0.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trade.bot_health import USAGE as BOT_HEALTH_CMD

_PROBE_VER = 2   # 2026-09-10 ⑧ 원천 침묵(잠정 기한 · 소스별 마지막 게시 vs 평소 간격)
_KST = timezone(timedelta(hours=9))
_OK, _NG, _WARN = "✅", "❌", "⚠️"

# 10분 재렌더(trade-bot-dashboard-refresh.timer, 2026-12-26 5분→10분) — 여유 3배.
_INDEX_MAX_AGE_MIN = 30

# nav 형제 페이지(dashboard.main 이 **매 렌더 보장** — 404 방지 정책).
# badonion 소스 페이지는 레지스트리에서 동적으로 보탠다(#24: 열거 고정 금지).
# ⚠️ lazy 패널(industry_panel/heatmap/industry_csv/alerts_history)은 여기 아님 —
# 데이터가 없으면 렌더러가 **인라인 폴백**하고 파일도 참조도 안 만든다. E2E
# 픽스처(빈 customs.db)에서 이 감사가 그걸 ❌ 로 오보했다 → index.html 이
# 실제로 참조(data-src / fetch)할 때만 요구한다(#50: 내 가정이 아니라 렌더러의
# 실제 계약을 검사).
_SIBLINGS_STATIC = (
    "jp.html", "reference.html",
    "industry_archive.html", "report_archive.html",
)

# index.html 의 lazy 참조 세 형태(원천 코드로 확인 — #50):
#   · <main … data-src="X.html">              (industry/heatmap 탭)
#   · const HISTORY_SRC="X.json"              (모달 히스토리; 빈문자 = 인라인)
#   · const INDUSTRY_CSV_SRC="X.html"         (산업 CSV; 빈문자 = 인라인)
_REF_RE = re.compile(
    r'data-src="([a-zA-Z0-9_.\-]+)"'
    r'|const (?:HISTORY_SRC|INDUSTRY_CSV_SRC)="([a-zA-Z0-9_.\-]+)"')


def _p(*a):
    print(*a, flush=True)


def _mark(ok, warn=False):
    return _WARN if warn else (_OK if ok else _NG)


def _data_dir() -> Path:
    return Path(os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade")


def parse_header(html: str) -> dict | None:
    """index.html 헤더의 7개 숫자 + 갱신시각. 파싱 실패 = None(호출부가 ❌).

    갱신시각은 2026-09-09 부터 **KST 표기**(`갱신 2026-09-09 21:40 KST`, 규칙
    10a — 그 전엔 이 페이지만 UTC 였다). 옛 렌더(UTC)도 배포 직후 10분 동안은
    살아 있으므로 둘 다 받고 `updated` 에 접미를 그대로 남긴다 — 비교하는 쪽이
    접미로 타임존을 정한다. 처음 쓴 정규식은 숫자·기호만 받아 'UTC' 글자에서
    통째로 미매칭됐다 — 픽스처를 실제 렌더 문자열로 안 만들었으면 이 감사는
    영원히 '파싱 0건 ❌'만 찍었을 것이다(#54)."""
    m = re.search(
        r"갱신 ([0-9 :.\-]+ (?:UTC|KST)) · 총 ([\d,]+)건 \(최신 ([\d,]+)개\) · "
        r"수출 ([\d,]+) / 수입 ([\d,]+) · 잠정 ([\d,]+) / 확정 ([\d,]+) · "
        r"품목 ([\d,]+)", html)
    if not m:
        return None
    g = [x.replace(",", "") for x in m.groups()]
    return {"updated": g[0].strip(), "total": int(g[1]), "latest": int(g[2]),
            "export": int(g[3]), "import": int(g[4]), "prelim": int(g[5]),
            "final": int(g[6]), "items": int(g[7])}


def latest_count(all_alerts: list[dict]) -> int:
    """dedup_key 당 1개 — dashboard.render_html 과 **같은 규칙**(첫 등장 채택;
    list_all_alerts 의 정렬이 최신 우선을 보장). 규칙을 여기 복제하지 않고
    갯수만 세므로 정렬 세부가 바뀌어도 카운트 계약은 유지된다."""
    seen: set[str] = set()
    for a in all_alerts:
        seen.add(a.get("dedup_key") or "")
    return len(seen)


def audit_index(dash_dir: Path, db_path: Path) -> list[str]:
    bad: list[str] = []
    _p("\n" + "=" * 72)
    _p("① index.html 헤더 vs store.db")
    _p("=" * 72)
    fp = dash_dir / "index.html"
    if not fp.exists():
        bad.append("index.html 미존재")
        _p(f"{_NG} index.html 미존재 — {fp}")
        return bad
    html = fp.read_text(encoding="utf-8")
    hdr = parse_header(html)
    if hdr is None:
        bad.append("index.html 헤더 파싱 0건(감사 패턴 어긋남 — 검증 불가)")
        _p(f"{_NG} 헤더 파싱 0건 — 렌더 형식이 바뀌었으면 이 감사도 같이 고칠 것")
        return bad
    from trade.store import list_all_alerts, open_db, stats
    conn = open_db(db_path)
    try:
        s = stats(conn)
        alerts = list_all_alerts(conn)
    finally:
        conn.close()
    checks = [
        ("총", hdr["total"], s.get("total", 0)),
        ("최신", hdr["latest"], latest_count(alerts)),
        ("수출", hdr["export"], s.get("by_direction", {}).get("export", 0)),
        ("수입", hdr["import"], s.get("by_direction", {}).get("import", 0)),
        ("잠정", hdr["prelim"], s.get("by_status", {}).get("preliminary", 0)),
        ("확정", hdr["final"], s.get("by_status", {}).get("final", 0)),
        ("품목", hdr["items"], s.get("distinct_items", 0)),
    ]
    for name, shown, real in checks:
        ok = shown == real
        _p(f"{_mark(ok)} {name}: 화면 {shown:,} = store {real:,}")
        if not ok:
            bad.append(f"index 헤더 {name}: 화면 {shown:,} ≠ store {real:,}")
    # visible-count: '최신 M / M 표시 중'
    m = re.search(r'id="visible-count">([\d,]+)</span> / ([\d,]+) 표시 중', html)
    if m:
        a, b = (int(x.replace(",", "")) for x in m.groups())
        ok = a == b == hdr["latest"]
        _p(f"{_mark(ok)} 표시 카운트 {a}/{b} = 최신 {hdr['latest']}")
        if not ok:
            bad.append(f"표시 카운트 {a}/{b} ≠ 최신 {hdr['latest']}")
    else:
        bad.append("visible-count 파싱 0건")
        _p(f"{_NG} visible-count 파싱 0건")
    # ② 신선도 — 갱신시각(KST)
    _p("")
    _p("② 갱신 신선도 (10분 재렌더 주기)")
    try:
        # 접미(KST/UTC)가 타임존을 정한다 — 가정하면 9시간 오차(규칙 10a).
        tz = _KST if hdr["updated"].endswith("KST") else timezone.utc
        upd = datetime.strptime(hdr["updated"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=tz)
        age_min = (datetime.now(timezone.utc) - upd).total_seconds() / 60
        ok = age_min <= _INDEX_MAX_AGE_MIN
        _p(f"{_mark(ok)} 갱신 {hdr['updated']} — {age_min:.0f}분 전 "
           f"(상한 {_INDEX_MAX_AGE_MIN}분)")
        if not ok:
            bad.append(f"index.html 이 {age_min:.0f}분째 미갱신 — "
                       "trade-bot-dashboard-refresh.timer 확인")
    except ValueError:
        bad.append(f"갱신시각 파싱 실패: {hdr['updated']!r}")
        _p(f"{_NG} 갱신시각 파싱 실패: {hdr['updated']!r}")
    return bad


def audit_siblings(dash_dir: Path) -> list[str]:
    bad: list[str] = []
    _p("\n" + "=" * 72)
    _p("③ 참조 파일 무결성 (lazy 패널 · nav 형제 페이지)")
    _p("=" * 72)
    names = list(_SIBLINGS_STATIC)
    try:
        from trade import badonion_sources
        names += [s.html_file for s in badonion_sources.SOURCES if s.html_file]
    except Exception as exc:                                  # noqa: BLE001
        bad.append(f"badonion_sources 로드 실패: {exc}")
        _p(f"{_NG} badonion_sources 로드 실패: {exc}")
    # lazy 산출물 — index.html 이 실제로 참조하는 것만(인라인 폴백이면 참조 없음)
    idx = dash_dir / "index.html"
    if idx.exists():
        html = idx.read_text(encoding="utf-8")
        refs = sorted({a or b for a, b in _REF_RE.findall(html) if (a or b)})
        _p(f"   (index.html 참조 lazy 산출물 {len(refs)}개: {refs})")
        names += refs
    for n in names:
        fp = dash_dir / n
        if not fp.exists():
            bad.append(f"{n} 미존재(nav/lazy 404)")
            _p(f"{_NG} {n} 미존재 — nav 링크/lazy fetch 가 404")
        elif fp.stat().st_size == 0:
            bad.append(f"{n} 0바이트")
            _p(f"{_NG} {n} 0바이트")
        else:
            # 존재+비어있지 않음만으론 **살아있는지** 모른다(2026-08-20 전수
            # 감사 — cheongyak.html 화석이 그 상태로 두 달을 살았다, 실수 #53).
            # 나쁜양파 형제 페이지는 asof_footer 가 '페이지 생성 …KST' 를
            # 찍으므로, 그 줄이 없거나(구버전/렌더 경로 이탈) 생성시각이
            # 24h 를 넘으면(재생성 10분 주기가 멈춤) ❌.
            note = sibling_staleness(
                fp.read_text(encoding="utf-8", errors="replace"), n,
                datetime.now(_KST),
                datetime.fromtimestamp(fp.stat().st_mtime, _KST))
            if note:
                bad.append(note)
                _p(f"{_NG} {note}")
            else:
                _p(f"{_OK} {n} ({fp.stat().st_size / 1024:.0f} KB)")
    return bad


# asof_footer 가 찍는 줄: "… · 페이지 생성 2026-08-20 18:14 KST"
_ASOF_RE = re.compile(r"페이지 생성 (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) KST")
# footer 의무 대상 — 나쁜양파 형제 + jp.html(비온). 정적 아카이브 3종은
# 항목별 날짜·총계가 이미 있고 생성 주기가 달라 제외(report/industry 는
# ④가 '총 N건 vs 로더'로 따로 검산). lazy 조각(패널·CSV·JSON)은 이름이
# 아니라 `_is_standalone_page` 로 갈려 mtime 규칙을 탄다.
_ASOF_EXEMPT = ("reference.html", "industry_archive.html",
                "report_archive.html")


def _is_standalone_page(text: str) -> bool:
    """독립 페이지인가(= footer 를 찍는 대상인가). 이름 열거가 아니라 **구조**로
    판정한다 — 새 lazy 조각이 생겨도 목록을 갱신할 사람이 없다(#24)."""
    return bool(re.search(r"(?i)<!doctype\s+html|<html[\s>]", text[:2000]))


def sibling_staleness(html: str, name: str, now_kst: datetime,
                      mtime: datetime | None = None) -> str | None:
    """None = 정상. 문자열 = ❌ 사유. 순수 함수 — 판정을 스크립트에 인라인으로
    두면 회귀가 소스 문자열만 보게 된다(실수 #41/#19 — 동작으로 고정).

    ⚠️ 2026-08-21 이 감사가 **정상 산출물 4건을 ❌ 로 오보**했다
    (`alerts_history.json`·`heatmap_panel.html`·`industry_csv.html`·
    `industry_panel.html`). 넷 다 index.html 에서 떼어낸 **lazy 조각**이라
    독립 페이지가 아니고, 생성부는 footer 를 찍은 적이 없다 — 내가 그럴듯
    하다고 생각한 규칙을 원천이 보장하는 규칙으로 착각한 것(실수 #50).
    조각을 그냥 면제하면 화석을 놓치므로(#41 '여유로 사실을 덮지 말 것'),
    같은 실패모드를 **파일 mtime** 으로 본다 — 조각은 index.html 과 한
    사이클에 다시 써지므로 24h 넘게 안 바뀌었으면 재생성이 멈춘 것이다."""
    if name in _ASOF_EXEMPT:
        return None
    if not _is_standalone_page(html):
        if mtime is None:
            # 대조 대상이 없으면 ✅ 가 아니라 ❌ 다(#54 — 판정불가를 통과로
            # 찍으면 그 섹션은 영원히 눈이 먼다).
            return f"{name} 조각 신선도 판정 불가(mtime 미전달)"
        age_h = (now_kst - mtime).total_seconds() / 3600
        if age_h > 24:
            return (f"{name} 파일이 {age_h:.0f}h 전에 마지막 기록 — lazy 조각 "
                    f"재생성이 멈춘 것(화석)")
        return None
    m = _ASOF_RE.search(html)
    if not m:
        return f"{name} as-of 줄 없음(구버전 렌더 또는 footer 배선 이탈)"
    try:
        gen = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(
            tzinfo=_KST)
    except ValueError:
        return f"{name} as-of 시각 파싱 실패: {m.group(1)!r}"
    age_h = (now_kst - gen).total_seconds() / 3600
    if age_h > 24:
        return (f"{name} 페이지 생성 {age_h:.0f}h 전 — 10분 주기 재생성이 "
                f"멈춘 것(화석)")
    return None


def audit_archives(dash_dir: Path) -> list[str]:
    bad: list[str] = []
    _p("\n" + "=" * 72)
    _p("④ 아카이브 '총 N건' vs 로더")
    _p("=" * 72)
    for name, mod_name in (("report_archive.html", "trade.report_archive"),
                           ("industry_archive.html", "trade.industry_archive")):
        fp = dash_dir / name
        if not fp.exists():
            continue        # ③ 에서 이미 ❌
        html = fp.read_text(encoding="utf-8")
        m = re.search(r'id="scr-status"[^>]*>총 ([\d,]+)건', html)
        if not m:
            bad.append(f"{name} 상태줄 파싱 0건")
            _p(f"{_NG} {name} 상태줄 파싱 0건(검증 불가)")
            continue
        shown = int(m.group(1).replace(",", ""))
        mod = __import__(mod_name, fromlist=["load_runs"])
        real = len(mod.load_runs())
        ok = shown == real
        _p(f"{_mark(ok)} {name}: 화면 {shown} = 로더 {real}")
        if not ok:
            bad.append(f"{name}: 화면 {shown} ≠ 로더 {real} — regen 누락 의심")
    return bad


def audit_backlog(dash_dir: Path) -> list[str]:
    bad: list[str] = []
    _p("\n" + "=" * 72)
    _p("⑤ 미파싱 백로그(eval_misses) ↔ 헤더 표기")
    _p("=" * 72)
    misses = _data_dir() / "eval_misses.jsonl"
    raw = 0
    if misses.exists():
        raw = sum(1 for ln in misses.read_text(encoding="utf-8").splitlines()
                  if ln.strip())
    # ⚠️ 2026-08-21 이 섹션이 정상 화면을 ❌ 로 오보했다("53건인데 헤더에
    # 표기 없음"). 감사는 **원본 줄 수**를 세는데 렌더러는 IGNORED 캡션·JP
    # 수출 캡션·운영자 /ignore 한 msg_id 를 빼고 센다 — 총계와 소계가 다른
    # 모집단을 세면 언젠가 갈라진다(실수 #45). 화면이 쓰는 그 함수를 그대로
    # 태운다(#35: 프로브는 화면의 경로를 걷는다).
    shown_n, err = 0, ""
    try:
        from trade.dashboard import _load_eval_miss_summary
        shown_n = (_load_eval_miss_summary(misses) or {}).get("count") or 0
    except Exception as exc:                                  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    fp = dash_dir / "index.html"
    html = fp.read_text(encoding="utf-8") if fp.exists() else ""
    has_line = "미파싱 백로그" in html
    if err:
        # 대조 대상을 못 만들면 ✅ 가 아니라 ❌ 다(#54).
        bad.append(f"백로그 집계 함수 호출 실패 — 검증 불가: {err}")
        _p(f"{_NG} 백로그 집계 함수 호출 실패({err}) — 판정 불가")
    elif shown_n and not has_line:
        bad.append(f"미파싱 백로그 {shown_n}건인데 헤더에 표기 없음")
        _p(f"{_NG} 백로그 {shown_n}건인데 헤더 표기 없음(#43 — 화면이 침묵)")
    elif has_line and not shown_n:
        bad.append("헤더에 백로그 줄이 있는데 집계는 0건")
        _p(f"{_NG} 헤더엔 백로그 줄이 있는데 집계 0건(화면이 낡음)")
    else:
        _p(f"{_mark(True)} 백로그 표기대상 {shown_n}건"
           f"(원본 {raw}줄 중 제외 {raw - shown_n}) · "
           f"헤더 {'있음' if has_line else '없음(0건이라 정상)'}")
    return bad


# ⑥ 잠정 수집 신선도 · ⑦ 헤더 갈래 — 2026-09-09 사용자 "수출입 대시보드가 정말
# 문제가 많아": 채널 알림이 7/21 에 멈춰 헤더가 50일 낡았는데 감사는 ①~⑤ 어디서도
# 세지 않았고, 🟢 잠정 박스는 데이터 창만 적어 수집기가 멈춰도 똑같아 보였다.
# 둘 다 사람이 눈으로 먼저 잡았다(#43·#52·#303 감사가 안 세는 것은 없는 것과 같다).
def audit_provisional(customs_db: Path, *, key_present: bool | None = None) -> list[str]:
    """OpenAPI 잠정 수집 시각 — 화면 🟢 박스가 읽는 그 값(`load_fetched_at`, #35).
    없거나 문턱(`_FETCH_STALE_H`)을 넘으면 ❌ — 단 **키가 없으면 ❌ 가 아니다**.

    `fetch_provisional.run()` 은 `TRADE_DATA_GO_KR_KEY` 가 없으면 조용히 0 을
    돌려주는 게 **설계된 동작**이라(그 모듈 독스트링), 키를 안 넣은 환경에서 ❌ 를
    내면 운영자가 손쓸 수 없는 경고가 매일 온다(#260 못 고칠 ❌ 는 진짜 ❌ 를
    가린다). 그런 자리는 ⚠️ 로 사실만 말한다(#41 뒤처진 사실은 그대로).
    `key_present=None` 이면 환경에서 읽는다(`main()` 이 먼저 load_dotenv, #23)."""
    import os
    from trade import customs, customs_provisional as cp
    if key_present is None:
        key_present = bool(os.environ.get("TRADE_DATA_GO_KR_KEY"))
    bad: list[str] = []
    _p("\n" + "=" * 72)
    _p("⑥ 잠정 수집 신선도 (OpenAPI · 🟢 박스가 읽는 customs.db)")
    _p("=" * 72)
    if not Path(customs_db).exists():
        if not key_present:
            _p(f"{_WARN} {customs_db} 없음 · TRADE_DATA_GO_KR_KEY 미설정 — 잠정 수집 미구성")
            return []
        _p(f"{_NG} {customs_db} 없음")
        return [f"customs.db 없음({customs_db}) — 잠정 박스·산업트렌드가 통째로 빈다"]
    with customs.session(customs_db) as conn:
        fetched = cp.load_fetched_at(conn)
    txt, stale = cp.prov_fetch_note(fetched)
    if stale and not key_present:
        # 키가 없으면 수집 자체가 설계상 안 돈다 — 사실은 적되 결함으로 세지 않는다.
        _p(f"{_WARN} {txt} · TRADE_DATA_GO_KR_KEY 미설정 — 수집이 설계상 안 돈다")
        return []
    _p(f"{_mark(not stale)} {txt}")
    if stale:
        bad.append(f"잠정 수집 정지: {txt}")
    return bad


# 갈래 → (감사 기호, 처방). ok 만 ✅ · channel_quiet 는 원천이 조용한 것이라 ⚠️
# (우리가 고칠 게 없다 — #260 못 고칠 ❌ 는 진짜 ❌ 를 가린다) · 나머지는 ❌.
_BRANCH_MARK = {
    "ok": ("✅", ""),
    "channel_quiet": ("⚠️", "리스너는 살아 있고 채널이 조용 — 채널 상태·trade-bot 로그 확인"),
    # `systemctl status` 는 저널 꼬리를 같이 찍어 옛 판의 평문 토큰이 샌다(실수 #406 리뷰 M3c)
    "listener": ("❌", BOT_HEALTH_CMD),
    "ingest": ("❌", "trade-bot-dashboard-refresh.timer / ingest_inbox 로그"),
    "parser": ("❌", "unstored_check 백로그(eval_misses.jsonl)로 파서 맞춤"),
    "unknown": ("⚠️", "cd ~/stock-trade && .venv/bin/python -m trade.dashboard --why"),
}


def audit_header_branch(store_db: Path, data_dir: Path) -> list[str]:
    """헤더 '현재 잠정/확정' 이 왜 그 값인지 — `--why` 와 **같은 사실 수집기**
    (`trade.dashboard.header_facts`)를 태운다. 판정을 여기 복제하지 않는다(#38·#169)."""
    from trade.dashboard import header_facts
    bad: list[str] = []
    _p("\n" + "=" * 72)
    # 2026-10-12 부터 헤더는 관세청(OpenAPI 잠정·월간 확정) 기준이다 — 이 축은 **채널
    # 알림 경로**(카드 피드)를 잰다. 채널 줄은 관세청 데이터가 없을 때의 폴백뿐이다.
    _p("⑦ 채널 알림 경로 (헤더는 관세청 기준 · 채널은 폴백 · trade.dashboard --why 와 같은 판정)")
    _p("=" * 72)
    f = header_facts(store_db, data_dir)
    v = f.get("verdict") or {}
    branch = v.get("branch") or "unknown"
    mark, remedy = _BRANCH_MARK.get(branch, _BRANCH_MARK["unknown"])
    miss = f.get("missing") or []
    _p(f"{mark} 판정 {branch} — {v.get('reason', '')}"
       + (f" · 누락 발표 {len(miss)}건(최근 {miss[-1][0]} {miss[-1][1]})" if miss else ""))
    if remedy:
        _p(f"   처방: {remedy}")
    if mark == _NG:
        bad.append(f"채널 알림 경로 {branch}: {v.get('reason', '')} — {remedy}")
    return bad


# ── ⑧ 원천 침묵 — "원천이 조용히 멈추는" 신호(사용자 2026-09-10 "나중에 신호가 나오면
# 알려줘" — 나쁜양파 공지 "증권가가 매달 보던 그 수출 데이터, 9월 1일부터 사라집니다").
# ⑥·②·⑦ 은 전부 **우리 쪽**(수집이 돌았나·페이지가 재생성되나·채널 전체가 조용한가)이라
# 원천이 새 달을 안 내거나 한 소스만 카드가 끊기면 셋을 다 통과한다(#52 조용한 것과
# 죽은 것). 판정은 순수 함수 둘 — 감사·회귀가 같은 값을 본다(#41·#176). 우리가 고칠
# 게 없는 사실이므로 ⚠️(#260) — 단 사람이 알아야 하는 신호라 알림에는 싣는다.
_PROV_GRACE_BDAYS = 3       # 관세청 발표일(1·11·21일) 뒤 여유 **영업일**(주말·휴일 무관 #279·#314)
                            # — 실측 아님(OpenAPI 가 보도자료보다 늦는 시차 미측정, #165)
_SILENCE_MIN_DAYS = 45      # 이보다 짧은 침묵은 묻지 않는다(월간 카드가 흔하다)
_SILENCE_GAP_MULT = 2.0     # 평소 게시 간격 중앙값의 몇 배를 넘으면 침묵인가
_SILENCE_MIN_DATES = 4      # 간격을 잴 최소 게시일 수 — 미만은 판정 불가(#54)
_DECILE_KO = {"D1": "1~10일", "D2": "1~20일", "FULL": "전체"}


def _business_days_since(start, end) -> int:
    """`start` 뒤 `end` 까지의 한국 **영업일** 수(start 제외 · end 포함). 거래일 캘린더
    (`bot.market_calendar`, XKRX)가 있으면 휴일까지 세고, 없으면 주말만 뺀다 —
    달력일로 세면 연휴마다 오탐이다(#279 '연휴 최대 3일' 가정 · #314 단위 불일치)."""
    if end <= start:
        return 0
    try:
        from bot.market_calendar import sessions_behind
        n = sessions_behind("KR", start.isoformat(), end.isoformat())
        if n is not None:
            return int(n)
    except Exception:                                     # noqa: BLE001
        pass
    d, n = start, 0
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def provisional_expected(today) -> tuple[str, str, int]:
    """오늘(KST 날짜) 기준 **이미 나왔어야 할** 가장 최근 (ym, decile, 발표일).
    관세청 잠정: 매월 1일 전월 전체 · 11일 당월 1~10 · 21일 당월 1~20(customs_provisional
    독스트링). 발표일 뒤 `_PROV_GRACE_BDAYS` 영업일이 지나야 '나왔어야 한다' 고 본다."""
    from datetime import date
    y, m = today.year, today.month
    cur = f"{y:04d}-{m:02d}"
    pm_y, pm_m = (y - 1, 12) if m == 1 else (y, m - 1)
    prev = f"{pm_y:04d}-{pm_m:02d}"
    g = _PROV_GRACE_BDAYS
    if _business_days_since(date(y, m, 21), today) >= g:
        return cur, "D2", 21
    if _business_days_since(date(y, m, 11), today) >= g:
        return cur, "D1", 11
    if _business_days_since(date(y, m, 1), today) >= g:
        return prev, "FULL", 1
    return prev, "D2", 21


def provisional_silence(rows_by_kind: dict, today) -> tuple[str | None, dict]:
    """(⚠️ 문구 | None, 근거). 저장 시계열이 없으면 문구 없이 근거에 '판정 불가'."""
    # 창의 유무는 화면이 쓰는 그 선택기(`_decile_amounts` — 전체금액 0 인 행은 화면도
    # 안 그린다)로 센다 — 행 존재로 세면 감사 ✅ 인데 화면은 빈칸일 수 있다(#35).
    from trade.customs_provisional import _DECILE_ORDER, _decile_amounts
    keys = set()
    for rows in (rows_by_kind or {}).values():
        rows = rows or []
        for ym in {r.get("ym") for r in rows if r.get("ym")}:
            keys |= {(ym, dec) for dec in _decile_amounts(rows, ym)}
    if not keys:
        return None, {"reason": "저장된 잠정 시계열 없음 — 판정 불가"}
    latest = max(keys, key=lambda k: (k[0], _DECILE_ORDER.get(k[1], 0)))
    ym, dec, due = provisional_expected(today)
    info = {"expected": (ym, dec), "latest": latest, "due_day": due}
    if (ym, dec) in keys:
        return None, info
    when = "익월 1일" if dec == "FULL" else f"당월 {due}일"
    return (f"관세청 잠정 {ym} {_DECILE_KO.get(dec, dec)} 창이 아직 없음 — 발표 {when} + "
            f"여유 {_PROV_GRACE_BDAYS}영업일 경과 · "
            f"저장 최신 {latest[0]} {_DECILE_KO.get(latest[1], latest[1])} — 원천 미게시? "
            "(⑥ 수집이 정상이면 원천 쪽 — 나쁜양파 공지 '국내 수출입 9/1 비공개 전환' 과 대조)",
            info)


# 원천이 활동을 멈춘 소스 — 침묵을 ⚠️ 로 세지 않는다(사유는 줄에 그대로 싣는다, #43).
_RETIRED_SOURCES = {
    "관세청 BeOn 알림(store.db)": "원천(BeOn) 활동 중단으로 판단(사용자 2026-12-09)",
}


_IRREGULAR_REASON = "나쁜양파 비정기 게시(게시자 재량 — 사용자 2026-12-14)"


def source_silence(dates, today) -> tuple[str | None, dict]:
    """소스 하나의 게시일 목록 → (⚠️ 문구 | None, 근거). 상한은 그 소스의 **평소 간격**
    (중앙값 × `_SILENCE_GAP_MULT`, 최소 `_SILENCE_MIN_DAYS`)에서 나온다 — 소스마다
    주기를 손으로 적으면 새 소스가 샌다(#24·#31). 게시일이 `_SILENCE_MIN_DATES` 미만이면
    판정 불가(#54)."""
    import statistics
    ds = sorted({d for d in dates if d})
    if len(ds) < _SILENCE_MIN_DATES:
        return None, {"reason": f"게시일 {len(ds)}개 — 간격 판정 불가", "n": len(ds)}
    gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
    gaps = [g for g in gaps if g > 0] or [1]
    med = float(statistics.median(gaps))
    thr = max(float(_SILENCE_MIN_DAYS), med * _SILENCE_GAP_MULT)
    age = (today - ds[-1]).days
    info = {"last": ds[-1].isoformat(), "age": age, "median_gap": med,
            "threshold": thr, "n": len(ds)}
    if age > thr:
        return (f"마지막 게시 {ds[-1]}({age}일 전) · 평소 간격 중앙값 {med:.0f}일 · "
                f"상한 {thr:.0f}일 — 원천 게시 중단?"), info
    return None, info


def _posted_date(v):
    """posted_at(ISO, 보통 UTC) → KST 날짜. 못 읽으면 None. 규칙은 `daily_digest.
    _kst_date_of` 와 같다(naive = UTC) — 두 도구가 '마지막 게시' 날짜를 다르게 매기면
    안 된다(#38). 그 모듈은 import 시 `load_dotenv()` 를 타서 여기서 import 하지
    않고 회귀가 두 함수의 값을 대조한다."""
    if not v:
        return None
    s = str(v).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_KST).date()


def _posted_dates_ro(db_path: Path) -> list:
    """DB 의 `posted_at` 열을 가진 **모든 표**에서 게시일을 모은다 — 읽기 전용(#264 진단은
    운영 상태를 바꾸지 않는다: `open_db` 는 스키마를 만들 수 있어 쓰지 않는다). 표 이름을
    열거하지 않는다(#24 — 소스마다 표 이름이 다르다)."""
    import sqlite3
    out = []
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]
        for t in tables:
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{t}")')]
            if "posted_at" not in cols:
                continue
            for (v,) in conn.execute(f'SELECT DISTINCT posted_at FROM "{t}"'):
                d = _posted_date(v)
                if d:
                    out.append(d)
    finally:
        conn.close()
    return out


def _provisional_rows_ro(db_path: Path) -> dict | None:
    """customs.db 의 저장 잠정 시계열 {kind: rows} — **읽기 전용**. 표가 없으면 None
    (판정 불가), 못 읽으면 sqlite3.Error 가 그대로 올라온다. `customs.session`·
    `cp.load_rows` 는 스키마를 만들고 예외를 삼켜 '읽기 실패' 가 '없음' 으로 보인다
    (#264 진단은 운영 상태를 바꾸지 않는다 · #12 silent-fail · #323 header_facts 가
    같은 함정을 밟았다)."""
    import json as _json
    import sqlite3
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        has = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                           "AND name='customs_provisional'").fetchone()
        if not has:
            return None
        cols = [r[1] for r in conn.execute('PRAGMA table_info("customs_provisional")')]
        if "series_json" not in cols:
            return {}
        out: dict = {}
        for kind, payload in conn.execute("SELECT kind, series_json FROM customs_provisional"):
            if not payload:
                continue
            try:
                out[kind] = _json.loads(payload)
            except ValueError:
                continue
        return out
    finally:
        conn.close()


def audit_source_silence(data_dir: Path, today=None) -> tuple[list[str], list[str]]:
    """⑧ 원천 침묵 → (❌ 목록, ⚠️ 목록). 읽기 전용 — 없는 DB·표·열을 만들지 않는다."""
    import sqlite3
    today = today or datetime.now(_KST).date()
    bad: list[str] = []
    warn: list[str] = []
    _p("\n" + "=" * 72)
    _p(f"⑧ 원천 침묵 (마지막 게시 vs 평소 간격 · 잠정 기한) · 오늘 {today} KST")
    _p("=" * 72)
    # (a) 관세청 잠정 — 기한이 정해진 원천
    cdb = Path(data_dir) / "customs.db"
    if not cdb.exists():
        _p(f"{_WARN} customs.db 없음 — 잠정 기한 판정 불가(⑥ 참조)")
    else:
        try:
            rows = _provisional_rows_ro(cdb)
        except sqlite3.Error as exc:
            bad.append(f"잠정 시계열 읽기 실패: {type(exc).__name__}: {exc}")
            _p(f"{_NG} 잠정 시계열 읽기 실패: {type(exc).__name__}: {exc}")
            rows = None
        else:
            if rows is None:
                _p(f"{_WARN} customs_provisional 표 없음 — 잠정 기한 판정 불가(아직 수집 전)")
        if rows is not None:
            txt, info = provisional_silence(rows, today)
            if txt:
                warn.append(txt)
                _p(f"{_WARN} {txt}")
            elif info.get("reason"):
                _p(f"{_WARN} {info['reason']}")
            else:
                ym, dec = info["expected"]
                _p(f"{_OK} 관세청 잠정: 기대 {ym} {_DECILE_KO.get(dec, dec)} 창 있음 · "
                   f"저장 최신 {info['latest'][0]} {_DECILE_KO.get(info['latest'][1], info['latest'][1])}")
    # (b) 관세청 BeOn 알림(store.db) + (c) 나쁜양파 소스별 — 게시 간격은 자기 이력에서
    sources = [("관세청 BeOn 알림(store.db)", Path(data_dir) / "store.db")]
    # BeOn 은 원천이 활동을 멈췄다(사용자 2026-12-09 — 07-22 뒤 게시 없음). 못 고칠 침묵을 매일
    # ⚠️ 로 보내면 진짜 경고를 가린다(#260) — 사실은 ℹ️ 로 남기고 알림에서 뺀다. 다시 게시하면
    # 평소처럼 ✅ 줄이 나온다.
    # 나쁜양파 보드는 게시자가 올리고 싶을 때 올리는 **비정기** 원천이다(사용자 2026-12-14 —
    # 미국 수입 68일 침묵에 ⚠️). 평소 간격으로 '중단' 을 물을 근거가 없고 우리가 고칠 것도
    # 없다(#260) — 레지스트리 전체를 ℹ️ 로 남기고 알림에서 뺀다(이름 열거 금지, #24).
    retired = dict(_RETIRED_SOURCES)
    try:
        from trade import badonion_sources
        for s in badonion_sources.SOURCES:
            sources.append((s.label, Path(data_dir) / s.db_file))
            retired[s.label] = _IRREGULAR_REASON
    except Exception as exc:                              # noqa: BLE001
        bad.append(f"badonion_sources 로드 실패: {exc}")
        _p(f"{_NG} badonion_sources 로드 실패: {exc}")
    judged = 0
    for label, db in sources:
        if not db.exists():
            _p(f"{_WARN} {label}: {db.name} 없음 — 판정 불가(아직 한 건도 없거나 미구성)")
            continue
        try:
            dates = _posted_dates_ro(db)
        except sqlite3.Error as exc:
            bad.append(f"{label}: {db.name} 읽기 실패 — {exc}")
            _p(f"{_NG} {label}: {db.name} 읽기 실패 — {exc}")
            continue
        txt, info = source_silence(dates, today)
        judged += 1
        if txt and label in retired:
            _p(f"ℹ️ {label}: {txt} — {retired[label]} · 알림 안 함")
        elif txt:
            warn.append(f"{label}: {txt}")
            _p(f"{_WARN} {label}: {txt}")
        elif info.get("reason"):
            _p(f"{_WARN} {label}: {info['reason']}")
        else:
            _p(f"{_OK} {label}: 마지막 게시 {info['last']}({info['age']}일 전) · "
               f"평소 간격 {info['median_gap']:.0f}일 · 상한 {info['threshold']:.0f}일")
    if judged == 0:
        _p(f"{_WARN} 판정한 소스 0개 — 대조 대상 없음(#54)")
    if warn:
        _p("   ↪ 소스 전부가 조용하면 원천이 아니라 중계 경로다(⑦ channel_quiet 와 대조)")
    return bad, warn


def run_audit_full() -> tuple[list[str], list[str]]:
    """(❌ 목록, ⚠️ 목록). ⚠️ 는 우리가 고칠 게 없는 사실(원천 침묵) — 결함으로 세지
    않되 알림에는 싣는다(사용자 2026-09-10 "신호가 나오면 알려줘")."""
    data = _data_dir()
    bad = run_audit()
    warn: list[str] = []
    try:
        b2, warn = audit_source_silence(data)
        bad += b2
    except Exception as exc:                              # noqa: BLE001
        import traceback
        traceback.print_exc()
        bad.append(f"audit_source_silence 예외: {type(exc).__name__}: {exc}")
    return bad, warn


def run_audit() -> list[str]:
    data = _data_dir()
    dash_dir = data / "dashboard"
    db_path = data / "store.db"
    _p(f"=== trade dashboard_audit v{_PROBE_VER} · "
       f"{datetime.now(_KST).strftime('%Y-%m-%d %H:%M:%S')} KST · "
       f"data={data} ===")
    bad: list[str] = []
    for fn, args in ((audit_index, (dash_dir, db_path)),
                     (audit_siblings, (dash_dir,)),
                     (audit_archives, (dash_dir,)),
                     (audit_backlog, (dash_dir,)),
                     (audit_provisional, (data / "customs.db",)),
                     (audit_header_branch, (db_path, data))):
        try:
            bad += fn(*args)
        except Exception as exc:                              # noqa: BLE001
            import traceback
            traceback.print_exc()
            bad.append(f"{fn.__name__} 예외: {type(exc).__name__}: {exc}")
    return bad


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass
    bad, warn = run_audit_full()
    _p("\n" + "=" * 72)
    if not bad and not warn:
        _p("✅ ❌ 0건 · ⚠️ 0건 — 알림 없음(무음)")
        return 0
    if bad:
        _p(f"❌ {len(bad)}건:")
        for b in bad:
            _p(f"  • {b}")
    if warn:
        _p(f"⚠️ {len(warn)}건(원천 침묵 — 우리가 고칠 것은 없고 사람이 알아야 할 신호):")
        for w in warn:
            _p(f"  • {w}")
    if "--notify" in argv:
        # health_check 와 같은 전송 경로(설정 없으면 조용히 skip — dev 안전).
        from trade.scripts.health_check import _notify
        _notify(notify_text(bad, warn))
    return 1 if bad else 0


_TG_BUDGET = 3900          # 텔레그램 sendMessage 4096자 — 넘으면 400 이고 통째로 안 온다
_TG_LINE_MAX = 300


def notify_text(bad: list[str], warn: list[str]) -> str:
    """알림 본문 — 4096자 예산 안(넘으면 텔레그램이 400 을 주고 **아무것도 안 온다** —
    신호가 필요한 날일수록 줄이 많다). 줄은 `_TG_LINE_MAX` 로 자르고 예산이 다하면
    '… 외 N줄' 로 끊는다(#45 자른 사실을 말한다)."""
    head = f"🔍 <b>수출입 대시보드 감사</b> · ❌ {len(bad)}건 · ⚠️ {len(warn)}건"
    items = [f"• {b}" for b in bad] + [f"⚠️ {w}" for w in warn]
    tail = "… 외 {n}줄 (VM: python -m trade.scripts.dashboard_audit)"
    out, used = [head], len(head)
    for i, ln in enumerate(items):
        ln = ln if len(ln) <= _TG_LINE_MAX else ln[:_TG_LINE_MAX - 1] + "…"
        if used + 1 + len(ln) + 1 + len(tail) + 3 > _TG_BUDGET:
            out.append(tail.format(n=len(items) - i))
            break
        out.append(ln)
        used += 1 + len(ln)
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
