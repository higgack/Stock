"""채택한 GICS 후보를 스크리너 도메인으로 자동 반영 (사용자 2026-12-21).

사용자 "내가 클릭해서 채택을 하면 그것이 반영되고 대시보드로 반영되었다고 바뀌게".
옛 판은 '채택' 이 결정 기록뿐이라 모듈을 사람이 써야 했고, 아무도 그 사실을
알리지 않아 카드가 '모듈 추가 대기' 로 영영 남았다(2026-12-21 9건).

흐름:
  ① 대시보드에서 ✅ 채택 → `gics_decisions` 에 기록 + 봇에 `gics_build` 요청.
  ② 봇이 자유어 스크리너와 **같은 Phase 0**(`screener_freetext.resolve_freetext`)
     로 THEME 을 만든다 — 같은 프롬프트·검증·비용 원장(₩50~80/건).
  ③ 결과를 `~/.tradingagents/screener_themes_generated/<slug>.json` 에 쓰면
     레지스트리(`screener_themes._discover`)가 다음 조회에서 읽어 들인다 →
     카드가 '✅ 채택됨' 으로 바뀌고 `/screener <slug>` 로 돌릴 수 있다.

코드 체크아웃(`bot/screener_themes/*.py`)에 쓰지 않는 이유: 배포의
`git reset --hard` 가 같은 이름 파일을 덮고, 레포에 없는 .py 는 리뷰 밖 코드다.
JSON 은 실행되지 않는 데이터라 검증(`_validate`)만 통과하면 된다.

자유어 경로가 '기존 도메인과 같다' 고 판정하면(같은 후보를 다른 slug 로 두 번
채택한 경우 등) 새로 만들지 않고 그 도메인으로 반영됐다고 기록한다 — 화면이
어느 도메인인지 이름을 댄다(#43). 실패는 사유와 함께 6시간 뒤 다시 시도한다(#303).
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

RETRY_SEC = 6 * 3600      # 실패 뒤 다시 묻는 간격 — 장애 중 매 주기 Pro 비용을 막는다
MAX_PER_RUN = 5           # 한 번에 만드는 수 상한(건당 ~₩50-80 · ~30초)
_LOCK = threading.Lock()
_KST = datetime.timezone(datetime.timedelta(hours=9))


def gen_dir() -> Path:
    return Path.home() / ".tradingagents" / "screener_themes_generated"


def _status_path() -> Path:
    return Path.home() / ".tradingagents" / "gics_build_status.json"


def load_status() -> dict:
    """{slug: {"state": built|redirect|failed|building, "ts", ...}}. 못 읽으면 {}."""
    p = _status_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as exc:
        log.warning("gics_build: 상태 파일 읽기 실패(%s)", exc)
        return {}
    return data if isinstance(data, dict) else {}


def _save_status(st: dict) -> None:
    p = _status_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _set_status(slug: str, rec: dict) -> None:
    with _LOCK:
        st = load_status()
        st[slug] = {**rec, "ts": datetime.datetime.now(_KST).isoformat(timespec="seconds"),
                    "at": time.time()}
        _save_status(st)


def candidate_info(slug: str) -> dict:
    """분기 점검 기록에서 그 slug 의 가장 최근 후보 항목(name·korean_name·layer)."""
    p = Path.home() / ".tradingagents" / "gics_check_audit.jsonl"
    found: dict = {}
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
    except Exception:
        return found
    for line in lines:
        try:
            rep = (json.loads(line) or {}).get("report") or {}
        except Exception:
            continue
        for it in (rep.get("official_gics_changes") or []) + (rep.get("emerging_trends") or []):
            if str(it.get("suggested_slug") or "").strip().lower() == slug:
                found = it  # 뒤의 줄(더 최근 분기)이 이긴다
    return found


def _registry_slugs() -> set[str]:
    from bot.screener_themes import list_domains
    return {d["slug"] for d in list_domains()}


def pending(now: float | None = None) -> list[tuple[str, str]]:
    """채택 결정인데 아직 반영 안 된 (slug, name). 실패 뒤 RETRY_SEC 안이면 뺀다."""
    from bot.gics_decisions import load as load_decisions
    now = time.time() if now is None else now
    have = _registry_slugs()
    st = load_status()
    out = []
    for slug, rec in sorted(load_decisions().items()):
        if rec.get("decision") != "adopt" or slug in have:
            continue
        s = st.get(slug) or {}
        if s.get("state") == "redirect" and s.get("target") in have:
            continue
        if s.get("state") == "failed" and now - float(s.get("at") or 0) < RETRY_SEC:
            continue
        if s.get("state") == "building" and now - float(s.get("at") or 0) < 1800:
            continue  # 다른 프로세스·실행이 만드는 중
        out.append((slug, str(rec.get("name") or "")))
    return out


def build_one(slug: str, name: str = "") -> dict:
    """한 후보를 반영한다. 반환 = 기록한 상태 dict."""
    from bot.screener_freetext import resolve_freetext
    from bot.screener_themes import _VALID_LAYERS, _validate, refresh_generated
    info = candidate_info(slug)
    text = str(info.get("name") or name or slug.replace("_", " ")).strip()
    _set_status(slug, {"state": "building", "input": text})
    try:
        theme, err, cost, cached = resolve_freetext(text)
    except Exception as exc:  # 네트워크·SDK — 사유를 남기고 다음 주기에 다시
        log.exception("gics_build: %s 생성 실패", slug)
        rec = {"state": "failed", "input": text,
               "reason": f"{exc.__class__.__name__}: {str(exc)[:200]}"}
        _set_status(slug, rec)
        return rec
    if err and err.startswith("__REDIRECT__:"):
        target = err[len("__REDIRECT__:"):]
        rec = {"state": "redirect", "input": text, "target": target}
        _set_status(slug, rec)
        log.info("gics_build: %s → 기존 도메인 %s 로 반영", slug, target)
        return rec
    if theme is None:
        rec = {"state": "failed", "input": text, "reason": (err or "Phase 0 결과 없음")[:300],
               "cost_krw": round(cost or 0, 1)}
        _set_status(slug, rec)
        return rec
    theme = dict(theme)
    layer = str(info.get("suggested_layer") or "").strip()
    if layer in _VALID_LAYERS:
        theme["layer"] = layer
    aliases = [a for a in (theme.get("aliases") or []) if isinstance(a, str)]
    for extra in (info.get("name"), info.get("korean_name")):
        if extra and str(extra).strip().lower() not in {a.lower() for a in aliases}:
            aliases.append(str(extra).strip())
    theme["aliases"] = aliases
    theme["generated"] = {"source": "gics_adopt", "input": text,
                          "ts": datetime.datetime.now(_KST).isoformat(timespec="seconds")}
    try:
        _validate(slug, theme)
    except ValueError as exc:
        rec = {"state": "failed", "input": text, "reason": f"형식 검증 실패: {exc}",
               "cost_krw": round(cost or 0, 1)}
        _set_status(slug, rec)
        return rec
    d = gen_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{slug}.json.tmp"
    tmp.write_text(json.dumps(theme, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, d / f"{slug}.json")
    refresh_generated()
    rec = {"state": "built", "input": text, "domain": theme.get("domain"),
           "cost_krw": round(cost or 0, 1), "cached": bool(cached)}
    _set_status(slug, rec)
    log.info("gics_build: %s 반영(%s, ₩%.1f)", slug, theme.get("domain"), cost or 0)
    return rec


_BUILD_LOCK = threading.Lock()
_BUILDING_FRESH_SEC = 1800  # 이보다 오래된 'building' 은 죽은 실행의 흔적으로 본다


def _building_now(slug: str, now: float) -> bool:
    s = load_status().get(slug) or {}
    return s.get("state") == "building" and now - float(s.get("at") or 0) < _BUILDING_FRESH_SEC


def build_pending(only: str | None = None, *, limit: int = MAX_PER_RUN) -> list[tuple[str, dict]]:
    """대기 중인 채택 후보를 반영한다(only 가 있으면 그 slug 만 — 실패 간격 무시).

    한 프로세스 안에서 한 번에 하나만 돈다 — 1시간 주기와 대시보드 클릭이 겹치면
    같은 후보를 두 번 만들어 Pro 비용이 두 번 나간다(독립 리뷰). 다른 실행이
    돌고 있으면 기다리지 않고 비워서 돌려준다(그 실행이 반영한다)."""
    if not _BUILD_LOCK.acquire(blocking=False):
        log.info("gics_build: 다른 반영 실행 중 — 건너뜀(only=%s)", only)
        return []
    try:
        return _build_pending_locked(only, limit)
    finally:
        _BUILD_LOCK.release()


def _build_pending_locked(only, limit):
    if only:
        from bot.gics_decisions import load as load_decisions
        rec = load_decisions().get(only) or {}
        if (rec.get("decision") != "adopt" or only in _registry_slugs()
                or _building_now(only, time.time())):
            return []
        todo = [(only, str(rec.get("name") or ""))]
    else:
        todo = pending()[:limit]
    return [(slug, build_one(slug, name)) for slug, name in todo]


def summary_line(slug: str, rec: dict) -> str:
    st = rec.get("state")
    if st == "built":
        return f"✅ {slug} — 도메인 '{rec.get('domain')}' 생성 (₩{rec.get('cost_krw', 0)})"
    if st == "redirect":
        return f"✅ {slug} — 기존 도메인 '{rec.get('target')}' 와 같아 그쪽으로 반영"
    return f"⚠️ {slug} — 반영 실패: {rec.get('reason', '?')} (6시간 뒤 다시 시도)"
