"""산업분석이 쓰는 단가 — 관세청 품목별 금액 ÷ 중량(월별, 2015년부터). 무료 API, AI 0.

수출 제품은 수출단가, 원료(나프타 등)는 수입단가. 무엇을 받을지는 `bot.industry` 의 목록이 정한다.
한국 수출(`trade.export_flow`)과 같은 DB·같은 하루 한도를 쓰고, 그 유닛이 하루 세 번 이어서 부른다 — 새 달이 나왔을 때만 받는다.

  cd ~/stock-trade && .venv/bin/python -m trade.unit_price --check
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
from collections import defaultdict
from pathlib import Path

from trade import export_flow as ef

log = logging.getLogger("trade.unit_price")
COL = {"exp": ("expDlr", "expWgt"), "imp": ("impDlr", "impWgt")}


def connect(path: Path | None = None) -> sqlite3.Connection:
    con = ef.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS price(side TEXT, hs TEXT, ym TEXT, usd INTEGER, kg INTEGER, PRIMARY KEY(side, hs, ym)) WITHOUT ROWID")
    return con


def pull(side: str, hs: str, ym: str, *, path: Path | None = None) -> None:
    con = connect(path)
    kind = "price_" + side
    try:
        had = ef.pulled(con, kind, hs)
        a = ef.add_months(ym, 1 - ef.REFRESH) if had.get("ok") and had.get("ym", "") >= ef.add_months(ym, -2) else ef.FIRST_YM
        usd, kg = COL[side]
        by: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for x, y in ef.windows(a, ym):
            for r in ef._checked("item", hs, x, y, path, usd):
                c = by[ef._ym(r["year"])]
                c[0] += ef._num(r.get(usd))
                c[1] += ef._num(r.get(kg))
        with con:
            con.execute("DELETE FROM price WHERE side=? AND hs=? AND ym>=?", (side, hs, a))
            con.executemany("INSERT INTO price VALUES(?,?,?,?,?)", [(side, hs, m, u, k) for m, (u, k) in by.items() if m <= ym and u > 0 and k > 0])
            ef._mark(con, kind, hs, ym, True)
    finally:
        con.close()


def sync(codes: list[tuple[str, str]], *, path: Path | None = None, out=print) -> int:
    """모자란 것만. 한 품목이 막혀도 나머지는 받는다. 못 받은 수를 돌려준다."""
    con = connect(path)
    try:
        ym = ef.latest(con)
        if not ym:
            out("단가: 확정된 최신 달을 아직 모릅니다 — 한국 수출 수집이 먼저 돌아야 합니다")
            return 1
        todo = [(s, h) for s, h in codes if not ef.fresh(con, "price_" + s, h, ym)]
    finally:
        con.close()
    bad = 0
    for s, h in todo:
        try:
            pull(s, h, ym, path=path)
        except ef.QuotaError as exc:
            out(f"단가: {exc}")
            return bad + 1
        except Exception as exc:                                 # noqa: BLE001 — 한 품목이 나머지를 막지 않게
            bad += 1
            log.warning("단가 %s %s 실패 — %s", s, h, exc)
            con = connect(path)
            try:
                with con:
                    ef._mark(con, "price_" + s, h, ef.pulled(con, "price_" + s, h).get("ym", ""), False, str(exc))
            finally:
                con.close()
    out(f"단가: {ym} 기준 · 받을 것 {len(todo)}개 중 실패 {bad}개")
    return bad


def read(codes: list[tuple[str, str]], *, path: Path | None = None) -> dict[tuple[str, str], dict[str, tuple[int, int]]]:
    """{(쪽, 품목): {달: (달러, kg)}} — 읽기 전용. 아직 받은 것이 없으면 빈 것."""
    p = path or ef.db_path()
    if not p.exists():
        return {}
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='price'").fetchone():
            return {}
        return {(s, h): {m: (u, k) for m, u, k in con.execute("SELECT ym, usd, kg FROM price WHERE side=? AND hs=? ORDER BY ym", (s, h))} for s, h in codes}
    finally:
        con.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="산업분석 단가")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    from bot.industry_catalog import price_codes
    codes = price_codes()
    if a.sync:
        return int(sync(codes) > 0)
    got = read(codes)
    n = 0
    for (s, h), v in ((c, got.get(c) or {}) for c in codes):
        m = max(v, default="")
        n += bool(m)
        print(f"{'✅' if m else '❌'} {'수입' if s == 'imp' else '수출'} {h} · {len(v)}개월 · 최근 {m or '없음'}" + (f" · 톤당 {v[m][0] / v[m][1] * 1000:,.0f}달러" if m else ""))
    print(f"{n}/{len(codes)}품목")
    return int(n < len(codes))


if __name__ == "__main__":
    raise SystemExit(main())
