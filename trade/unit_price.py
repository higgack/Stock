"""산업분석이 쓰는 단가 — 관세청 품목별 금액 ÷ 중량(월별, 2015년부터). 무료 API, AI 0.

수출 제품은 수출단가, 원료(나프타 등)는 수입단가. 무엇을 받을지는 `bot.industry` 의 목록이 정한다.
한국 수출(`trade.export_flow`)과 같은 DB·같은 하루 한도를 쓰고, 그 유닛이 하루 세 번 이어서 부른다 — 새 달이 나왔을 때만 받는다.

  cd ~/stock-trade && .venv/bin/python -m trade.unit_price --check
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sqlite3
import time
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from trade import export_flow as ef

log = logging.getLogger("trade.unit_price")
COL = {"exp": ("expDlr", "expWgt"), "imp": ("impDlr", "impWgt")}


class Old(NamedTuple):
    heads: tuple[str, ...]         # 2021년까지 쓰던 번호
    word: str                      # 옛 번호의 10자리 품명 가운데 이 말이 든 것만. 빈 칸이면 전부
    name: str                      # 화면에 적을 옛 번호


# 2022년 국제 품목분류 개정(HS 2022)으로 새로 생긴 번호 → 그 전 번호. 근거: 세계관세기구 2022↔2017 연계표(일본 세관 게시본).
# 품명으로 골라 이은 것은 2021년과 2022년 한 해 금액이 비슷할 때만 쓴다(`pull_old`).
CUT = "2021-12"
OLD = {
    "851713": Old(("851712",), "", "8517.12(일반 휴대폰 포함)"),
    "852589": Old(("852580",), "", "8525.80(카메라 전체)"),
    "880730": Old(("880330",), "", "8803.30"),
    "300241": Old(("300220",), "", "3002.20"),
    "8524": Old(("901380", "852990", "851770"), r"디스플레이|액정|유기발광|OLED|LCD|평판", "9013.80·8529.90·8517.70 가운데 화면"),
    "8541430000": Old(("854140",), r"모듈|module", "8541.40 가운데 모듈"),
    "3002491000": Old(("300290",), r"보툴리|botulin", "3002.90 가운데 보툴리눔 톡신"),
}
# 번호는 그대로인데 2022년에 담는 물건이 바뀐 품목 — 그 전과 바로 견주면 잘못 읽는다.
MOVED = {
    "8806": "22년 1월에 새로 생긴 번호입니다. 그 전에는 비행기 번호에 섞여 있어 잇지 않았습니다.",
    "240411": "22년 1월에 새로 생긴 번호입니다. 그 전에는 다른 담배 제품과 섞여 있어 잇지 않았습니다.",
    "852990": "22년 1월부터 화면 모듈이 새 번호(8524)로 옮겨 가, 그 전보다 적게 잡힙니다.",
    "851779": "22년 1월에 새로 생긴 번호입니다. 옛 번호(8517.70)에는 휴대폰 화면과 부품이 섞여 있어 잇지 않았습니다.",
    "300215": "22년 1월부터 진단키트가 진단 시약(3822)으로 옮겨 가, 그 전보다 적게 잡힙니다.",
    "3822": "22년 1월부터 진단키트가 면역물품(3002.15)에서 옮겨 와, 그 전보다 많게 잡힙니다.",
}


def connect(path: Path | None = None) -> sqlite3.Connection:
    con = ef.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS price(side TEXT, hs TEXT, ym TEXT, usd INTEGER, kg INTEGER, PRIMARY KEY(side, hs, ym)) WITHOUT ROWID")
    con.execute("CREATE TABLE IF NOT EXISTS old(hs TEXT PRIMARY KEY, sig TEXT, ok INTEGER, why TEXT, at TEXT, names TEXT)")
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
            if side == "exp" and a == ef.FIRST_YM:                  # 처음부터 다시 받으면 이어 둔 옛 값도 지워졌다 — 다시 잇는다
                con.execute("DELETE FROM old WHERE hs=?", (hs,))
            con.executemany("INSERT INTO price VALUES(?,?,?,?,?)", [(side, hs, m, u, k) for m, (u, k) in by.items() if m <= ym and u > 0 and k > 0])
            ef._mark(con, kind, hs, ym, True)
    finally:
        con.close()


def pull_old(hs: str, *, path: Path | None = None) -> str:
    """2021년까지의 값을 옛 번호에서 받아 잇는다. 이었으면 '', 안 이었으면 사유. 못 받으면 예외(다음에 다시 묻는다)."""
    o, by, names = OLD[hs], defaultdict(lambda: [0, 0]), defaultdict(int)
    for h in o.heads:
        for x, y in ef.windows(ef.FIRST_YM, CUT):
            for r in ef._checked("item", h, x, y, path):
                m, u, nm = ef._ym(r["year"]), ef._num(r.get("expDlr")), r.get("statKor") or ""
                hit = not o.word or bool(re.search(o.word, nm, re.I))
                if m[:4] == CUT[:4]:
                    names[f"{'○' if hit else '×'} {r.get('hsCode') or h} {nm}"] += u
                if hit:
                    by[m][0] += u
                    by[m][1] += ef._num(r.get("expWgt"))
    con = connect(path)
    try:
        was = sum(u for m, (u, _k) in by.items() if m[:4] == "2021")
        now = con.execute("SELECT SUM(usd) FROM price WHERE side='exp' AND hs=? AND ym BETWEEN '2022-01' AND '2022-12'", (hs,)).fetchone()[0] or 0
        lo, hi = (0.7, 1.4) if o.word else (0.4, 2.5)
        why = "" if now and lo <= was / now <= hi else f"옛 번호 2021년 {was / 1e6:,.0f}백만달러, 새 번호 2022년 {now / 1e6:,.0f}백만달러로 크기가 맞지 않음"
        with con:
            con.execute("DELETE FROM price WHERE side='exp' AND hs=? AND ym<=?", (hs, CUT))
            if not why:
                con.executemany("INSERT INTO price VALUES('exp',?,?,?,?)", [(hs, m, u, k) for m, (u, k) in by.items() if m <= CUT and u > 0 and k > 0])
            top = sorted(names.items(), key=lambda t: -t[1])[:12]
            con.execute("INSERT OR REPLACE INTO old VALUES(?,?,?,?,datetime('now'),?)", (hs, repr(o), int(not why), why, json.dumps(top, ensure_ascii=False)))
        return why
    finally:
        con.close()


def sync_old(codes: list[tuple[str, str]], *, path: Path | None = None, out=print) -> None:
    con = connect(path)
    try:
        done = dict(con.execute("SELECT hs, sig FROM old"))
        have = {h for (h,) in con.execute("SELECT DISTINCT hs FROM price WHERE side='exp' AND ym>'2022-12'")}
    finally:
        con.close()
    for hs in [h for s, h in codes if s == "exp" and h in OLD and h in have and done.get(h) != repr(OLD[h])]:
        try:
            why = pull_old(hs, path=path)
            out(f"옛 번호 {hs}: {why or '2015년부터 이었습니다'}")
        except Exception as exc:                                 # noqa: BLE001 — 다음 실행이 다시 묻는다
            log.warning("옛 번호 %s 실패 — %s", hs, exc)
            if isinstance(exc, ef.QuotaError):
                return


def memo(codes: list[tuple[str, str]], got: dict, *, path: Path | None = None) -> dict[str, str]:
    """{수출 품목: 화면에 적을 말} — 이어 붙였거나, 이을 수 없거나, 2022년에 담는 물건이 바뀐 것."""
    p, ok = path or ef.db_path(), {}
    if p.exists():
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=10)
        try:
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='old'").fetchone():
                ok = dict(con.execute("SELECT hs, ok FROM old"))
        finally:
            con.close()
    out = {}
    for s, h in codes:
        if s != "exp":
            continue
        if h in MOVED:
            out[h] = MOVED[h]
        elif ok.get(h):
            out[h] = f"21년 12월까지는 옛 품목번호 {OLD[h].name}의 값입니다. 22년에 번호가 바뀌어 이어 붙였습니다."
        elif min(got.get((s, h)) or {"": 0}) == "2022-01":
            out[h] = "22년 1월에 새로 생긴 품목번호라 그 전 값이 없습니다." + (" 옛 번호에는 다른 물건이 섞여 있어 잇지 않았습니다." if h in ok else "")
    return out


def sync(codes: list[tuple[str, str]], *, path: Path | None = None, out=print, budget_sec: float = 1500) -> int:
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
    bad, end = 0, time.time() + budget_sec
    for i, (s, h) in enumerate(todo):
        if time.time() > end:                                    # 유닛의 시간 상한 안에서 끝낸다 — 나머지는 다음 실행(하루 세 번)이 잇는다
            out(f"단가: 시간 예산을 다 써 {len(todo) - i}개는 다음 실행이 이어서 받습니다")
            break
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
    sync_old(codes, path=path, out=out)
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
    con = connect()
    try:
        done = {r[0]: r[1:] for r in con.execute("SELECT hs, ok, why, names FROM old")}
    finally:
        con.close()
    for h in [h for s, h in codes if s == "exp" and h in OLD]:
        ok, why, names = done.get(h) or (None, "아직 받지 않음 — 다음 실행이 받습니다", "[]")
        print(f"{'✅ 이음' if ok else '⏳' if ok is None else '⚠️ 안 이음'} 옛 번호 {h} ← {OLD[h].name}" + (f" · {why}" if why else ""))
        for nm, u in json.loads(names) if ok == 0 else []:
            print(f"     {nm} · 2021년 {u / 1e6:,.0f}백만달러")
    return int(n < len(codes))


if __name__ == "__main__":
    raise SystemExit(main())
