"""Alpha-lab 데이터 지도 — VM 에 쌓인 데이터셋의 건수·기간·컬럼을 찍는다(읽기 전용).

사용자 2026-12-14: "내가 구축해논 여러 데이터를 보고 … 너랑 같이 분석하며 Insight
를 얻고 싶은거야" → 접근 방식 (a) VM 읽기 전용 스냅샷. 무엇을 내보낼지 정하려면
먼저 **무엇이 몇 건·몇 달치 있는지**를 재야 한다(#12 — 레포 코드로는 파일 이름만
알고 이력 길이는 모른다).

계약:
  · 읽기 전용 — SQLite 는 `mode=ro` URI 로 열고, 어떤 파일도 쓰지 않는다(#264·#283).
  · **값은 찍지 않는다** — 테이블·키 이름, 건수, 날짜 범위, 크기, mtime 만. 날짜로
    보이는 값(YYYY-MM[-DD] · YYYYMMDD)만 범위로 낸다(§Secrets — 출력이 레포로 온다).
  · 대상은 이름 목록이 아니라 **데이터 디렉터리 전수**(#24). 파일이 많은 캐시
    디렉터리는 요약 1줄 + 최신 몇 개만(자른 사실과 건수를 같이 적는다, #45).
  · 못 읽은 파일은 사유와 함께 ❓ — 건너뛰었다고 말한다(#54).

실행(VM):
  cd ~/stock && .venv/bin/python -m bot.scripts.alpha_data_inventory | tee /tmp/alpha_inventory.txt
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

VERSION = "alpha_data_inventory v4 (2026-12-15)"
KST = timezone(timedelta(hours=9))
SUFFIXES = {".db", ".sqlite", ".jsonl", ".json", ".csv"}
DIR_DETAIL_CAP = 40        # 이보다 파일이 많은 디렉터리는 요약 + 최신 몇 개만
DIR_NEWEST = 5
PATTERN_CAP = 60           # 붐비는 디렉터리에서 상세로 보여 줄 '파일명 패턴' 수 상한
_NAME_DATE = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{8})")


def name_pattern(name: str) -> str:
    """파일명의 숫자 덩어리를 # 로 — 날짜·티커코드만 다른 스냅샷을 한 계열로 묶는다."""
    return re.sub(r"\d+", "#", name)


def name_dates(names) -> str:
    """파일명에 박힌 날짜의 범위 — 일별 스냅샷 캐시가 몇 날치 쌓였는지(내용이 아니라 이름)."""
    ds = sorted(_norm_date(m.group(1)) for n in names for m in [_NAME_DATE.search(n)] if m)
    return f"파일명 날짜 {ds[0]} ~ {ds[-1]} ({len(ds)}개)" if ds else ""
PARSE_MAX_BYTES = 64 * 1024 * 1024   # 이보다 큰 JSON 은 구조를 안 읽는다(크기만)
_DATE_RE = re.compile(r"^(\d{4}-\d{2}(-\d{2})?|\d{8})([T ].*)?$")


def _is_date(v) -> bool:
    return isinstance(v, str) and bool(_DATE_RE.match(v.strip()))


def _norm_date(v: str) -> str:
    s = v.strip()
    if re.match(r"^\d{8}$", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s[:19]


def _date_key(rec: dict) -> str | None:
    """레코드에서 날짜처럼 보이는 첫 키. 이름 열거가 아니라 **값 모양**으로 고른다."""
    for k, v in rec.items():
        if _is_date(v):
            return k
    return None


def _range_of(recs: list[dict]) -> str:
    """dict 레코드들의 날짜 범위 — 키는 첫 레코드에서 고르고 전 레코드에서 잰다."""
    first = next((r for r in recs if isinstance(r, dict)), None)
    if not first:
        return ""
    k = _date_key(first)
    if not k:
        return "날짜 키 없음"
    vals = [_norm_date(r[k]) for r in recs if isinstance(r, dict) and _is_date(r.get(k))]
    if not vals:
        return f"{k}: 값 없음"
    return f"{k}: {min(vals)} ~ {max(vals)} ({len(vals)}건)"


_SCHEMA_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def _keys(rec: dict, n: int = 10) -> str:
    """키 이름 샘플. 키가 스키마 이름(소문자 snake)일 때만 찍는다.

    v3 까지는 무조건 앞 n 개를 찍어, 키 자체가 데이터인 dict(종목명·티커·코드를
    키로 쓰는 개인 파일 — 보유 종목 종가·별칭)에서 그 값이 화면에 나왔다(2026-12-15
    VM 출력). 데이터 키는 값이므로 개수만 말한다 — 시장·파일 이름 열거 없이 모양으로
    가른다(#24)."""
    ks = list(rec.keys())
    if not ks:
        return "(없음)"
    if not all(isinstance(k, str) and _SCHEMA_KEY_RE.match(k) for k in ks[:n]):
        return f"(데이터 키 {len(ks):,}개 — 이름 숨김)"
    more = f" 외 {len(ks) - n}" if len(ks) > n else ""
    return ",".join(ks[:n]) + more


def describe_sqlite(path: Path) -> list[str]:
    out = []
    uri = f"file:{path}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=5)
    except Exception as e:                                     # noqa: BLE001
        return [f"❓ 열기 실패: {type(e).__name__}"]
    try:
        tabs = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        if not tabs:
            return ["(테이블 0개)"]
        for t in tabs:
            q = '"' + t.replace('"', '""') + '"'
            try:
                cols = [r[1] for r in con.execute(f"PRAGMA table_info({q})")]
                n = con.execute(f"SELECT COUNT(*) FROM {q}").fetchone()[0]
            except Exception as e:                             # noqa: BLE001
                out.append(f"  · {t}: ❓ {type(e).__name__}")
                continue
            rng = ""
            if n:
                row = con.execute(f"SELECT * FROM {q} LIMIT 1").fetchone()
                for c, v in zip(cols, row):
                    if _is_date(v):
                        qc = '"' + c.replace('"', '""') + '"'
                        lo, hi = con.execute(
                            f"SELECT MIN({qc}), MAX({qc}) FROM {q}").fetchone()
                        rng = f" · {c}: {_norm_date(str(lo))} ~ {_norm_date(str(hi))}"
                        break
            more = f" 외 {len(cols) - 12}" if len(cols) > 12 else ""
            out.append(f"  · {t}: {n:,}행{rng} · 컬럼 {','.join(cols[:12])}{more}")
    finally:
        con.close()
    return out


def describe_jsonl(path: Path) -> list[str]:
    recs, bad = [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    recs.append(json.loads(line))
                except Exception:                              # noqa: BLE001
                    bad += 1
    except Exception as e:                                     # noqa: BLE001
        return [f"❓ 읽기 실패: {type(e).__name__}"]
    last = next((r for r in reversed(recs) if isinstance(r, dict)), None)
    s = f"{len(recs):,}줄" + (f" (파싱 실패 {bad})" if bad else "")
    if last:
        s += f" · {_range_of(recs)} · 키 {_keys(last)}"
    return [s]


def describe_json(path: Path) -> list[str]:
    if path.stat().st_size > PARSE_MAX_BYTES:
        return [f"(>{PARSE_MAX_BYTES // 2**20}MB — 구조 안 읽음)"]
    try:
        obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:                                     # noqa: BLE001
        return [f"❓ 파싱 실패: {type(e).__name__}"]
    if isinstance(obj, list):
        s = f"list {len(obj):,}개"
        if obj and isinstance(obj[0], dict):
            s += f" · {_range_of(obj)} · 키 {_keys(obj[0])}"
        return [s]
    if isinstance(obj, dict):
        s = f"dict 키 {len(obj):,}개"
        dk = [k for k in obj if _is_date(k)]
        if dk:
            s += f" · 날짜 키 {_norm_date(min(dk))} ~ {_norm_date(max(dk))} ({len(dk)}개)"
        else:
            s += f" · {_keys(obj, 8)}"
        # 흔한 모양: {"rows": [...]} / {"series": [...]} — 가장 긴 리스트 값의 범위
        lists = [(k, v) for k, v in obj.items() if isinstance(v, list) and v]
        if lists:
            k, v = max(lists, key=lambda kv: len(kv[1]))
            if isinstance(v[0], dict):
                s += f" · [{k}] {len(v):,}개 {_range_of(v)}"
        return [s]
    return [type(obj).__name__]


def describe_csv(path: Path) -> list[str]:
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            head = f.readline().strip()
            n = sum(1 for _ in f)
    except Exception as e:                                     # noqa: BLE001
        return [f"❓ 읽기 실패: {type(e).__name__}"]
    cols = head.split(",")
    more = f" 외 {len(cols) - 12}" if len(cols) > 12 else ""
    return [f"{n:,}행 · 컬럼 {','.join(cols[:12])}{more}"]


_DESCRIBE = {".db": describe_sqlite, ".sqlite": describe_sqlite,
             ".jsonl": describe_jsonl, ".json": describe_json, ".csv": describe_csv}


def _meta(path: Path) -> str:
    st = path.stat()
    mt = datetime.fromtimestamp(st.st_mtime, KST).strftime("%Y-%m-%d %H:%M")
    size = st.st_size
    sz = f"{size / 2**20:.1f}MB" if size >= 2**20 else f"{size / 1024:.0f}KB"
    return f"{sz} · 수정 {mt} KST"


def _describe(path: Path) -> list[str]:
    try:
        return _DESCRIBE[path.suffix.lower()](path)
    except Exception as e:                                     # noqa: BLE001
        return [f"❓ {type(e).__name__}"]


def inventory(roots: list[Path]) -> list[str]:
    lines: list[str] = []
    for root in roots:
        lines.append(f"\n══ {root}")
        if not root.is_dir():
            lines.append("  (디렉터리 없음)")
            continue
        by_dir: dict[Path, list[Path]] = {}
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames
                                 if not d.startswith(".") and d != "__pycache__")
            files = [Path(dirpath) / f for f in filenames
                     if Path(f).suffix.lower() in SUFFIXES]
            if files:
                by_dir[Path(dirpath)] = files
        for d in sorted(by_dir):
            files = sorted(by_dir[d], key=lambda p: p.stat().st_mtime, reverse=True)
            rel = d.relative_to(root)
            if len(files) > DIR_DETAIL_CAP:
                sfx = Counter(p.suffix.lower() for p in files)
                tot = sum(p.stat().st_size for p in files) / 2**20
                # DB 는 데이터셋 본체라 묶지 않는다 — v1 은 ~/.trade 의 store.db·customs.db 를
                # '최신 5개' 밖으로 밀어 정작 핵심 표를 안 보였다(VM 실측 2026-12-14).
                # v3(사용자 2026-12-15 "CPI, PPI 도 있고 엄청많잖아"): v2 는 '최신 5개' 로 잘라
                # bok_ecos·fred·dart 같은 캐시에서 kr_cpi·kr_ppi 등 계열 대부분이 안 보였다.
                # 이제 파일명 패턴(숫자→#)별로 묶어 계열마다 최신 1개를 상세하고 개수·날짜 범위를 적는다.
                dbs = [p for p in files if p.suffix.lower() in (".db", ".sqlite")]
                groups: dict = {}
                for p in files:
                    if p not in dbs:
                        groups.setdefault(name_pattern(p.name), []).append(p)   # mtime 내림차순 유지
                order = sorted(groups, key=lambda k: -groups[k][0].stat().st_mtime)
                shown = order[:PATTERN_CAP]
                more = f" · 패턴 {len(order) - len(shown)}개 생략(오래된 순)" if len(order) > len(shown) else ""
                lines.append(f"── {rel}/ : 파일 {len(files):,}개 ({dict(sfx)}) · 합계 {tot:.1f}MB — "
                             f"DB {len(dbs)}개 전부 + 파일명 패턴 {len(order)}개별 최신 1개 상세{more}")
                for p in sorted(dbs):
                    desc = _describe(p)
                    lines.append(f"  {p.name} · {_meta(p)} · {desc[0]}")
                    lines.extend("    " + x for x in desc[1:])
                for k in sorted(shown):
                    g = groups[k]
                    desc = _describe(g[0])
                    nd = name_dates(x.name for x in g)
                    lines.append(f"  [{k}] ×{len(g)}{(' · ' + nd) if nd else ''} · 최신 {g[0].name} · "
                                 f"{_meta(g[0])} · {desc[0]}")
                    lines.extend("    " + x for x in desc[1:])
                continue
            else:
                lines.append(f"── {rel}/")
            for p in sorted(files):
                desc = _describe(p)
                lines.append(f"  {p.name} · {_meta(p)} · {desc[0]}")
                lines.extend("    " + x for x in desc[1:])
    return lines


def default_roots() -> list[Path]:
    home = Path.home()
    roots = [home / ".tradingagents", home / ".trade"]
    td = os.environ.get("TRADE_DATA_DIR")
    if td and Path(td) not in roots:
        roots.append(Path(td))
    return roots


def main(argv: list[str] | None = None) -> int:
    from bot.scripts.probe_progress import stream_stdout
    stream_stdout()
    args = argv if argv is not None else sys.argv[1:]
    roots = [Path(a).expanduser() for a in args] or default_roots()
    print(f"{VERSION} · {datetime.now(KST):%Y-%m-%d %H:%M} KST · python {sys.executable}")
    print("읽기 전용 — 값은 찍지 않고 이름·건수·날짜 범위·크기만 찍습니다.")
    lines = inventory(roots)
    for ln in lines:
        print(ln)
    n = sum(1 for ln in lines if " · 수정 " in ln)
    bad = sum(1 for ln in lines if "❓" in ln)
    print(f"\n✅ 완료 — 상세 {n}개 파일 · 못 읽음 ❓ {bad}건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
