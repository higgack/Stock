"""연구용 이력 적재 — 덮어쓰기라 지금 값만 남는 표면을 날짜별로 남긴다.

Alpha-lab 분석(research/alpha_lab)이 쓸 재료를 위해 사용자 2026-12-15 승인
("권장안 전부 진행"). 원천 파일을 **읽기만** 하고 복사본을
`~/.tradingagents/research_archive/<종류>/<키>.json.gz` 에 쌓는다.
제품 화면·캐시의 동작은 바꾸지 않는다 — 생성부를 고치지 않고 결과물을 떠 간다.

종류(키는 그 자료의 단위를 따른다 — 하루 안에 여러 번 돌면 같은 키를 덮어써
그날·그달·그주의 **마지막 상태**가 남는다):
  marketcap  시총 랭킹 6축(companiesmarketcap)        키 = KST 날짜
  theme      네이버 테마·업종 등락                     키 = KST 날짜
  heatmap    관세청 HS 품목 히트맵(customs_heatmap_leaf) 키 = 기준월(ref_ym)
  ws         주간 종목 스냅샷(archive/ws_<시장>.json)   키 = 그 주 월요일
  portfolio  자산 스냅샷(개인)                         키 = 내용이 바뀐 KST 날짜

⚠️ portfolio 는 개인 데이터다. 이 폴더는 VM 로컬이고 레포에는 절대 들어가지
않는다(레포는 공개). 이 모듈은 값을 로그에 찍지 않는다 — 건수·키·바이트만.

내용이 같으면 쓰지 않는다(#271 안 바뀌는 것을 다시 쓰지 않는다). 원천이 없거나
못 읽으면 그 종류만 건너뛰고 사유를 상태 파일에 남긴다(#43 · #315 곁들이 하나가
나머지를 지우지 않게).

진단: `cd ~/stock && .venv/bin/python -m bot.research_archive --check`
(읽기 전용 — 종류별 파일 수·키 범위·크기·마지막 실행 결과를 찍는다)."""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

VERSION = "research_archive v1 (2026-12-15)"
_KST = timezone(timedelta(hours=9))
KINDS = ("marketcap", "theme", "heatmap", "ws", "portfolio")
WS_MARKETS = ("US", "KR", "JP", "TW", "CN_A", "HK", "EU")


def root() -> Path:
    """적재 폴더. 호출 때마다 HOME 에서 계산 — 테스트의 HOME 격리를 그대로 따른다."""
    return Path.home() / ".tradingagents" / "research_archive"


def _trade_dir() -> Path:
    # bot/dashboard.py 의 trade 경로 규칙과 같다(TRADE_DATA_DIR 또는 ~/.trade).
    d = os.environ.get("TRADE_DATA_DIR", "").strip()
    return Path(d) if d else Path.home() / ".trade"


def _today(now: datetime | None) -> str:
    return (now or datetime.now(_KST)).astimezone(_KST).date().isoformat()


def _read_json(p: Path):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# ── 쓰기 ───────────────────────────────────────────────────────────────────────
def _canon(payload) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _existing_digest(path: Path) -> str | None:
    try:
        with gzip.open(path, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except Exception:                                          # noqa: BLE001
        return None


_KEY_RE = re.compile(r"[0-9A-Za-z_:-]{1,64}")


def write(kind: str, key: str, payload) -> str:
    """kind/key 로 payload 를 쓴다. 'wrote' | 'same'. 원자적 교체.
    키는 파일 이름이 되므로 모양을 확인한다(원천 값에 '/'·'..' 가 오면 쓰지 않는다)."""
    if not _KEY_RE.fullmatch(str(key)):
        raise ValueError(f"키 모양이 이상함: {key!r}")
    body = _canon(payload)
    d = root() / kind
    out = d / f"{key}.json.gz"
    if out.exists() and _existing_digest(out) == hashlib.sha1(body).hexdigest():
        return "same"
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f".{key}.tmp{os.getpid()}"
    try:
        with gzip.open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)
    return "wrote"


def _latest_digest(kind: str) -> str | None:
    d = root() / kind
    files = sorted(d.glob("*.json.gz")) if d.is_dir() else []
    return _existing_digest(files[-1]) if files else None


# ── 종류별 수집(원천 읽기 → (키, payload) 목록) ─────────────────────────────────
class Skip(Exception):
    """원천이 없거나 쓸 수 없음 — 사유를 상태에 남기고 그 종류만 건너뛴다."""


def _mtime_day(paths) -> str:
    """원천 파일이 **마지막으로 바뀐 날**(KST) — 적재 키. 실행 날짜로 키를 잡으면 아무도 화면을 안 연
    주말에 금요일 캐시가 토·일·월 세 날짜로 복제된다(독립 리뷰 2026-12-15 High)."""
    ts = max(p.stat().st_mtime for p in paths)
    return datetime.fromtimestamp(ts, _KST).date().isoformat()


def collect_marketcap(now=None):
    from bot.marketcap_client import EMBED_AXES, _cache_path
    axes, missing, paths = {}, [], []
    for axis, *_ in EMBED_AXES:
        p = _cache_path(axis)
        if not p.exists():
            missing.append(axis)
            continue
        axes[axis] = _read_json(p)
        paths.append(p)
    if not axes:
        raise Skip(f"캐시 파일 없음({', '.join(missing)})")
    return [(_mtime_day(paths), {"axes": axes, "missing": missing})]


def collect_theme(now=None):
    from bot.naver_sector_client import _CACHE_DIR
    out, missing, paths = {}, [], []
    for name in ("theme.json", "upjong.json"):
        p = _CACHE_DIR / name
        if p.exists():
            out[name[:-5]] = _read_json(p)
            paths.append(p)
        else:
            missing.append(name)
    if not out:
        raise Skip(f"캐시 파일 없음({', '.join(missing)})")
    key = _mtime_day(paths)
    # 부분 수집(원천 일부 실패) 결과가 같은 날의 완전본을 덮지 않게 한다(#280) — 테마·업종 **둘 다**
    # (실제로 partial 로 캐시되는 쪽은 업종이다, 독립 리뷰 2026-12-15).
    try:
        with gzip.open(root() / "theme" / f"{key}.json.gz", "rb") as f:
            old = json.loads(f.read())
    except Exception:                                          # noqa: BLE001
        old = {}
    for part in ("theme", "upjong"):
        new_p, old_p = out.get(part) or {}, old.get(part) or {}
        if new_p.get("partial") and old_p and not old_p.get("partial"):
            out[part] = old_p
            out.setdefault("note", [])
            out["note"].append(f"{part} 부분 수집이라 같은 날 완전본 유지")
    out["missing"] = missing
    return [(key, out)]


def collect_heatmap(now=None):
    db = _trade_dir() / "customs.db"
    if not db.exists():
        raise Skip(f"DB 없음({db})")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        try:
            rows = con.execute("SELECT * FROM customs_heatmap_leaf").fetchall()
        except sqlite3.OperationalError as exc:
            raise Skip(f"테이블 읽기 실패: {exc}") from exc
    finally:
        con.close()
    by_ym: dict[str, list] = {}
    for r in rows:
        d = dict(r)
        by_ym.setdefault(str(d.get("ref_ym") or ""), []).append(d)
    by_ym.pop("", None)
    if not by_ym:
        raise Skip("행 0건")
    for v in by_ym.values():
        v.sort(key=lambda d: str(d.get("hs_code") or ""))
    return [(ym, {"ref_ym": ym, "rows": v}) for ym, v in sorted(by_ym.items())]


def collect_ws(now=None):
    from bot.archive import ARCHIVE_ROOT
    out, missing = [], []
    for m in WS_MARKETS:
        p = ARCHIVE_ROOT / f"ws_{m}.json"
        if not p.exists():
            missing.append(m)
            continue
        js = _read_json(p)
        mons = sorted(str(w.get("monday")) for w in (js.get("weeks") or [])
                      if isinstance(w, dict) and w.get("monday"))
        if not mons:
            missing.append(f"{m}(weeks 없음)")
            continue
        out.append((f"{m}_{mons[-1]}", js))
    if not out:
        raise Skip(f"원천 없음({', '.join(missing)})")
    return out


def collect_portfolio(now=None):
    from bot.portfolio import PORTFOLIO_PATH
    if not PORTFOLIO_PATH.exists():
        raise Skip("portfolio.json 없음")
    js = _read_json(PORTFOLIO_PATH)
    # 바뀌었을 때만 남긴다 — 마지막 적재본과 같으면 같은 날 키를 만들지 않는다.
    if _latest_digest("portfolio") == hashlib.sha1(_canon(js)).hexdigest():
        return []
    return [(_today(now), js)]


COLLECTORS = {
    "marketcap": collect_marketcap,
    "theme": collect_theme,
    "heatmap": collect_heatmap,
    "ws": collect_ws,
    "portfolio": collect_portfolio,
}


# ── 실행 ───────────────────────────────────────────────────────────────────────
def run_once(now: datetime | None = None) -> dict:
    """종류마다 수집·쓰기. 종류별 결과 dict 를 상태 파일에도 남긴다."""
    now = now or datetime.now(_KST)
    result: dict[str, dict] = {}
    for kind in KINDS:
        try:
            items = COLLECTORS[kind](now)
            wrote = [k for k, p in items if write(kind, k, p) == "wrote"]
            result[kind] = {"ok": True, "keys": [k for k, _ in items], "wrote": wrote}
        except Skip as exc:
            result[kind] = {"ok": False, "reason": str(exc)}
        except Exception as exc:                               # noqa: BLE001
            result[kind] = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
            log.warning("research_archive %s 실패: %s", kind, exc)
    state = {"ver": VERSION, "at": now.astimezone(_KST).isoformat(timespec="seconds"),
             "result": result}
    try:
        root().mkdir(parents=True, exist_ok=True)
        tmp = root() / f"._state.tmp{os.getpid()}"
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, root() / "_state.json")
    except Exception as exc:                                   # noqa: BLE001
        log.warning("research_archive 상태 기록 실패: %s", exc)
    log.info("research_archive: %s", ", ".join(
        f"{k}={'+' + str(len(v['wrote'])) if v.get('ok') else 'skip'}"
        for k, v in result.items()))
    return result


def check() -> list[str]:
    """읽기 전용 요약 — 종류별 파일 수·키 범위·크기 + 마지막 실행 결과."""
    lines = [f"{VERSION} · python {sys.executable}", f"폴더 {root()}"]
    for kind in KINDS:
        d = root() / kind
        files = sorted(d.glob("*.json.gz")) if d.is_dir() else []
        if not files:
            lines.append(f"  {kind:<9} 0개 — 아직 쌓인 것 없음")
            continue
        size = sum(f.stat().st_size for f in files)
        keys = [f.name[:-8] for f in files]
        lines.append(f"  {kind:<9} {len(files)}개 · {keys[0]} ~ {keys[-1]} · {size / 1e6:.1f}MB")
    try:
        st = _read_json(root() / "_state.json")
        lines.append(f"마지막 실행 {st.get('at')} ({st.get('ver')})")
        for k, v in (st.get("result") or {}).items():
            if v.get("ok"):
                lines.append(f"  {k:<9} ✅ 키 {len(v.get('keys') or [])}개 · 이번에 씀 {len(v.get('wrote') or [])}개")
            else:
                lines.append(f"  {k:<9} ⚠️ 건너뜀 — {v.get('reason')}")
    except FileNotFoundError:
        lines.append("마지막 실행 기록 없음 — 봇이 아직 한 번도 돌리지 않았습니다(시작 2분 뒤 첫 실행)")
    except Exception as exc:                                   # noqa: BLE001
        lines.append(f"❓ 상태 파일을 못 읽음: {exc}")
    return lines


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        print("\n".join(check()))
    elif "--run" in sys.argv[1:]:
        logging.basicConfig(level=logging.INFO)
        print(json.dumps(run_once(), ensure_ascii=False, indent=1))
    else:
        print("사용: python -m bot.research_archive --check | --run")
