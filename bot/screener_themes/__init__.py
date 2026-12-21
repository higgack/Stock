"""Bottleneck Screener theme registry — Wave 1 (5 domains).

Each domain lives in its own module (bot/screener_themes/<slug>.py) as a
top-level ``THEME`` dict with five required keys:

  - ``domain`` (str)                — display name surfaced to Telegram + dashboard
  - ``horizon`` (str)               — e.g. "6-18 months"; used by Pro for tense / kill-trigger
  - ``binding_layer_taxonomy`` (list[str]) — 4-8 niche sub-layers (Theory of Constraints)
  - ``catalyst_types`` (list[str])  — 5-7 leading-signal categories (Tier A weight)
  - ``regional_concentration`` (dict[str, str]) — SPOF map: layer → "REGION (Ticker NAME / Ticker NAME)"

Optionally:
  - ``aliases`` (list[str])         — extra strings that route to this theme via /screener

Resolution order in ``resolve()``:
  1) exact slug match (filename without ``.py``, lowercased)
  2) ``aliases`` exact match (lowercased)
  3) fuzzy: substring match against slug or aliases (only when unambiguous —
     two hits → return None so the user sees an error rather than the wrong theme)

Adding a new theme = drop a new module here. No edits to bot/screener.py or
bot/telegram_bot.py needed — the registry auto-discovers via pkgutil. This
keeps Wave 2/3/∞ domain additions structural (one file per theme), not
sprinkled across the orchestrator.

A registry-level smoke test on import validates each module's THEME shape
so a typo (e.g. ``bindng_layer_taxonomy``) fails fast at startup, not three
minutes into a Pro call.
"""

from __future__ import annotations

import importlib
import json
import logging
import os
import pkgutil
import re
import threading
from pathlib import Path
from typing import Optional

log = logging.getLogger("bot.screener_themes")

# Slugs are derived from filenames at import time below. Aliases populate
# the lookup table once. Both maps are lowercased keys for case-insensitive
# /screener input ('/screener EV' == '/screener ev' == '/screener 전기차').
_THEMES: dict[str, dict] = {}
_ALIAS_TO_SLUG: dict[str, str] = {}
_PY_DONE = False
# 레지스트리 읽기·쓰기 잠금 — 채택 자동 생성(`refresh_generated`)이 작업 스레드에서
# dict 를 바꾸는 동안 다른 스레드가 순회하면 RuntimeError 가 난다(독립 리뷰).
_REG_LOCK = threading.RLock()
# 채택한 GICS 후보가 자동 생성한 도메인(`bot/gics_build`, 사용자 2026-12-21).
# 코드가 아니라 데이터(JSON)라 ~/.tradingagents 에 두고, 다른 프로세스
# (대시보드 서버)가 쓴 파일도 다음 조회에서 보이게 디렉터리 서명을 대조한다.
_GEN_SLUGS: set[str] = set()
_GEN_SIG: tuple | None = None
_GEN_SLUG_RE = re.compile(r"^[a-z0-9_]{1,80}$")


_REQUIRED_KEYS = (
    "domain",
    "horizon",
    "binding_layer_taxonomy",
    "catalyst_types",
    "regional_concentration",
)

# 3-layer 도메인 모델 (2026-05-29 사용자 정식 분류 = 미국 GICS-like):
#  - L1_TREND   : cross-cutting cycle 베팅, 공식 sector 분류 외 (AI DC /
#                 EV / 방산 / 바이오 cycle / 신재생 / 로봇 등).
#  - L2_SECTOR  : 11 공식 sector (Industrials / Health Care / Financials
#                 / Consumer Discretionary / Consumer Staples / Energy /
#                 Basic Materials / Real Estate / Utilities / Communication
#                 Services / Technology).
#  - L3_INDUSTRY: 각 L2 아래 sub-industry (예: Industrials → Aerospace
#                 & Defense / Airlines / Building Products ...).
#  - L4_SUBINDUSTRY: 각 L3 아래 세부 sub-industry (2026-06-14 신설 — GICS
#                 sub-industry 깊이). 예: Semiconductors → Memory / Foundry /
#                 Equipment / EDA / Logic AI ... L3 의 binding_layer 가
#                 독립 lens 로 분리. slug = `<L3slug>_<세부>` (parent prefix).
#  - AD_HOC     : `/screener <자유어>` Phase 0 즉석 생성 도메인. 캐시
#                 24h, audit log, 정식 모듈 promote 는 user 수동. 2026-
#                 05-29 신설.
# Layer 표기 누락은 default L1_TREND 로 fallback (back-compat).
_VALID_LAYERS = ("L1_TREND", "L2_SECTOR", "L3_INDUSTRY", "L4_SUBINDUSTRY",
                 "AD_HOC")

# ⚠️ 옛 `_L4_DOMAIN_KO`(272줄) 를 여기서 제거했다(2026-08-18). 그 표는 L4 만
# 덮었고 값도 `Railroads(Transportation & Logistics)` 처럼 괄호 안이 부모
# **영문**이라 형식이 네 갈래로 갈려 있었다. 표시 라벨은 전 계층 하나의
# 레지스트리 `bot/screener_domain_labels` 로 통일 — 사용자 2026-08-18
# "L1~L4 를 영어 (한글) 형식으로 통일".

def _validate(slug: str, theme: dict) -> None:
    """Fail-fast import-time check. Catches typos in dict keys before they
    cost 3 minutes of Pro latency. Layer taxonomy lower bound is 3 so the
    Pro has enough niche signal to surface 4-6 sub-themes."""
    for k in _REQUIRED_KEYS:
        if k not in theme:
            raise ValueError(f"theme '{slug}' missing required key: {k}")
    # Min 2 layers (Energy + Real Estate L2 in user's official taxonomy
    # each have only 2 L3 sub-industries — Oil/Gas + Energy Equipment;
    # Real Estate Services + REITs). 2026-05-29 user taxonomy update
    # relaxed from min 3 to accommodate the official sector structure.
    if not isinstance(theme["binding_layer_taxonomy"], list) or len(theme["binding_layer_taxonomy"]) < 2:
        raise ValueError(f"theme '{slug}' binding_layer_taxonomy must be a list of ≥2 layers")
    if not isinstance(theme["catalyst_types"], list) or len(theme["catalyst_types"]) < 3:
        raise ValueError(f"theme '{slug}' catalyst_types must be a list of ≥3 catalysts")
    # Min 2 SPOF entries — Energy/Real Estate L2 each have 2 L3 sub-
    # industries and a matching 2-entry regional map. Relaxed alongside
    # binding_layer_taxonomy 2026-05-29.
    if not isinstance(theme["regional_concentration"], dict) or len(theme["regional_concentration"]) < 2:
        raise ValueError(f"theme '{slug}' regional_concentration must be a dict of ≥2 SPOF entries")
    layer = theme.get("layer")
    if layer is not None and layer not in _VALID_LAYERS:
        raise ValueError(
            f"theme '{slug}' layer={layer!r} not in {_VALID_LAYERS}"
        )


def _discover() -> None:
    """Walk the package, import each submodule, register its THEME dict.
    Idempotent — re-running on hot-reload is safe (dict overwrite).
    Submodules without a top-level THEME are skipped (the registry helpers
    themselves live alongside theme files)."""
    global _PY_DONE
    if _PY_DONE:
        refresh_generated(force=False)
        return  # already discovered
    _PY_DONE = True
    pkg = importlib.import_module(__name__)
    for finder, mod_name, is_pkg in pkgutil.iter_modules(pkg.__path__):
        if is_pkg or mod_name.startswith("_"):
            continue
        full_name = f"{__name__}.{mod_name}"
        try:
            mod = importlib.import_module(full_name)
        except Exception as exc:
            log.exception("screener_themes: failed to import %s: %s", full_name, exc)
            continue
        theme = getattr(mod, "THEME", None)
        if not isinstance(theme, dict):
            continue
        slug = mod_name.lower()
        try:
            _validate(slug, theme)
        except ValueError as exc:
            log.error("screener_themes: skipping invalid theme '%s': %s", slug, exc)
            continue
        _THEMES[slug] = theme
        _ALIAS_TO_SLUG[slug] = slug
        for alias in theme.get("aliases", []) or []:
            a = str(alias).strip().lower()
            if a and a not in _ALIAS_TO_SLUG:
                _ALIAS_TO_SLUG[a] = slug
    log.info("screener_themes: discovered %d themes — %s",
             len(_THEMES), ", ".join(sorted(_THEMES)))
    refresh_generated(force=True)


def _gen_dir() -> Path:
    return Path.home() / ".tradingagents" / "screener_themes_generated"


def _gen_signature() -> tuple | None:
    """생성 도메인 디렉터리의 (이름, mtime) — 바뀌었을 때만 다시 읽는다.
    디렉터리가 없으면 () · 읽기 오류면 None(직전 상태 유지)."""
    try:
        with os.scandir(_gen_dir()) as it:
            return tuple(sorted((e.name, e.stat().st_mtime_ns) for e in it
                                if e.name.endswith(".json") and not e.name.startswith(".")))
    except FileNotFoundError:
        return ()
    except OSError as exc:
        log.warning("screener_themes: 생성 도메인 디렉터리 읽기 실패 — %s", exc)
        return None


def refresh_generated(*, force: bool = True) -> None:
    """채택 자동 생성 도메인(JSON)을 레지스트리에 다시 싣는다. 코드 모듈과
    slug 가 겹치면 코드가 이긴다 · 형식이 틀린 파일은 사유와 함께 건너뛴다."""
    global _GEN_SIG
    if not _PY_DONE:
        _discover()  # 코드 모듈이 먼저 — 여기서 refresh_generated 가 다시 불린다
        return
    sig = _gen_signature()
    if sig is None or (not force and sig == _GEN_SIG):
        return
    with _REG_LOCK:
        _reload_generated(sig)


def _reload_generated(sig: tuple) -> None:
    global _GEN_SIG
    for slug in _GEN_SLUGS:
        _THEMES.pop(slug, None)
        for a in [a for a, s in _ALIAS_TO_SLUG.items() if s == slug]:
            _ALIAS_TO_SLUG.pop(a, None)
    _GEN_SLUGS.clear()
    for name, _mt in sig:
        slug = name[:-5].lower()
        if not _GEN_SLUG_RE.match(slug) or slug in _THEMES:
            continue
        try:
            theme = json.loads((_gen_dir() / name).read_text(encoding="utf-8"))
            if not isinstance(theme, dict):
                raise ValueError("dict 아님")
            _validate(slug, theme)
        except Exception as exc:
            log.error("screener_themes: 생성 도메인 '%s' 건너뜀: %s", slug, exc)
            continue
        _THEMES[slug] = theme
        _GEN_SLUGS.add(slug)
        _ALIAS_TO_SLUG.setdefault(slug, slug)
        for alias in theme.get("aliases", []) or []:
            a = str(alias).strip().lower()
            if a and a not in _ALIAS_TO_SLUG:
                _ALIAS_TO_SLUG[a] = slug
    _GEN_SIG = sig


def generated_slugs() -> set[str]:
    """채택 자동 생성으로 들어온 slug — 화면이 '자동 생성' 이라고 밝힐 때 쓴다."""
    _discover()
    with _REG_LOCK:
        return set(_GEN_SLUGS)


def resolve(name: str) -> Optional[dict]:
    """Look up a theme by slug or alias (case-insensitive). Returns the
    theme dict or None when no theme matches. Substring fuzzy match is
    deliberately conservative — two ambiguous hits return None so the
    user gets an error + domain list rather than a wrong-domain run."""
    _discover()
    if not name:
        name = "bottleneck"
    key = name.strip().lower()
    with _REG_LOCK:
        slug = _ALIAS_TO_SLUG.get(key)
        if slug:
            return _THEMES.get(slug)
        # Conservative substring fallback — only succeeds when exactly one
        # alias/slug contains the query.
        hits = [s for k, s in _ALIAS_TO_SLUG.items() if key in k]
        uniq = set(hits)
        if len(uniq) == 1:
            return _THEMES.get(next(iter(uniq)))
        return None


def resolve_slug(name: str) -> Optional[str]:
    """Same resolution rules as ``resolve()`` but returns the canonical
    slug instead of the theme dict. Used by ``bot.screener_cache`` so
    alias inputs ('/screener AI 데이터센터', '/screener ai_datacenter') 가
    같은 cache 행 (bottleneck) 으로 collapse 된다."""
    _discover()
    if not name:
        name = "bottleneck"
    key = name.strip().lower()
    with _REG_LOCK:
        slug = _ALIAS_TO_SLUG.get(key)
        if slug:
            return slug
        hits = [s for k, s in _ALIAS_TO_SLUG.items() if key in k]
    uniq = set(hits)
    if len(uniq) == 1:
        return next(iter(uniq))
    return None


def list_domains() -> list[dict]:
    """Return a list of ``{"slug", "domain", "aliases"}`` for each
    registered theme, sorted by slug. Used by /screener error messages
    and by _HELP_TEXT generation to keep the public domain list synced
    with the registry without hand-editing."""
    _discover()
    out = []
    with _REG_LOCK:
        snapshot = dict(_THEMES)
    for slug in sorted(snapshot):
        theme = snapshot[slug]
        # 표시 라벨 = `영문 (한글)` 단일 규약(전 계층). 원본 THEME["domain"]
        # 은 프롬프트·아카이브가 쓰므로 건드리지 않는다.
        from bot.screener_domain_labels import display_domain
        domain = display_domain(slug, theme.get("domain", slug))
        out.append({
            "slug": slug,
            "domain": domain,
            "aliases": list(theme.get("aliases", []) or []),
            "layer": theme.get("layer", "L1_TREND"),
        })
    return out


def available_summary() -> str:
    """One-line user-facing summary of registered domains for error
    messages: '/screener {bottleneck | ev | defense | pharma | solar}'."""
    _discover()
    return "/screener {" + " | ".join(sorted(_THEMES)) + "}"
