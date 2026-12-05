"""분기 GICS / 신규 산업 후보의 사용자 결정 저장소 (사용자 2026-12-05).

`bot/screener_gics_check.py` 가 분기마다 후보를 내면 사용자가 대시보드
(`gics_candidates.html`)에서 항목별로 채택·거부·보류를 누른다. 결정은
제안 slug 단위다 — 같은 후보가 다음 분기에 다시 나오면 같은 결정을 따른다.

'채택' 은 **모듈을 만들어 주지 않는다**. 스크리너 도메인 모듈은 종목 큐레이션이
필요한 코드라, 채택은 "이 후보를 모듈로 만들기로 했다" 는 결정 기록이고 모듈이
레지스트리(`screener_themes.list_domains`)에 들어오면 화면이 '✅ 채택됨' 으로
바뀐다. 화면이 그 사실을 말한다(#43).
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import re
import threading
from pathlib import Path

log = logging.getLogger(__name__)

DECISIONS = ("adopt", "reject", "hold")
_SLUG_RE = re.compile(r"^[a-z0-9_]{1,80}$")
_LOCK = threading.Lock()


def _path() -> Path:
    return Path.home() / ".tradingagents" / "gics_decisions.json"


def norm_slug(slug) -> str:
    return str(slug or "").strip().lower()


def valid_slug(slug) -> bool:
    return bool(_SLUG_RE.match(norm_slug(slug)))


def load() -> dict:
    """{slug: {"decision", "name", "ts"}}. 파일이 없거나 깨졌으면 {} — 깨진 경우는
    경고를 남긴다(조용히 '결정 없음' 으로 읽히면 안 된다, #331)."""
    p = _path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("gics_decisions: 읽기 실패(%s) — 결정 없음으로 표시", exc)
        return {}
    if not isinstance(data, dict):
        log.warning("gics_decisions: dict 아님(%s) — 결정 없음으로 표시",
                    type(data).__name__)
        return {}
    return {k: v for k, v in data.items()
            if isinstance(v, dict) and v.get("decision") in DECISIONS}


def set_decision(slug, decision, name: str = "") -> dict:
    """결정을 저장한다. decision 이 "clear" 면 지운다(미정으로 되돌림).
    반환 {"ok", "slug", "decision"} · 잘못된 입력은 ValueError."""
    s = norm_slug(slug)
    if not _SLUG_RE.match(s):
        raise ValueError(f"invalid slug: {slug!r}")
    if decision not in DECISIONS and decision != "clear":
        raise ValueError(f"invalid decision: {decision!r}")
    note = ""
    with _LOCK:
        p = _path()
        cur = load()
        if p.exists() and not cur:
            # 읽지 못한(깨진·dict 아님) 원본을 빈 dict 로 덮으면 지난 결정이 전부
            # 영구히 사라진다 — 덮기 전에 옆에 떠 둔다(독립 리뷰 2026-12-05).
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                broken = not isinstance(raw, dict)
            except Exception:
                broken = True
            if broken:
                bak = p.with_name(p.name + ".corrupt-"
                                  + datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
                os.replace(p, bak)
                note = f"기존 결정 파일을 읽을 수 없어 {bak.name} 로 옮기고 새로 저장"
                log.warning("gics_decisions: %s", note)
        if decision == "clear":
            cur.pop(s, None)
        else:
            kst = datetime.timezone(datetime.timedelta(hours=9))
            cur[s] = {"decision": decision, "name": str(name or "")[:200],
                      "ts": datetime.datetime.now(kst).isoformat(timespec="seconds")}
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, p)
    log.info("gics_decisions: %s → %s", s, decision)
    out = {"ok": True, "slug": s, "decision": decision}
    if note:
        out["note"] = note
    return out
