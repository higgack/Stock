"""새 화면 점검(`bot.scripts.new_boards_audit`)과 Claude 순번 — 2026-12-26 일주일치 검토에서 나온 것."""
from __future__ import annotations

import ast
import json
import sqlite3
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bot.scripts import new_boards_audit as A

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 26, 12, 0, tzinfo=A.KST)
LIVE = {"ok": True, "t_LoadState": "loaded", "t_ActiveState": "active", "t_LastTriggerUSec": "Fri 2026-12-25", "t_NextElapseUSecRealtime": "Mon 2026-12-28 07:30",
        "s_Result": "success", "s_ExecMainStatus": "0", "s_ActiveState": "inactive"}


def _j(probe, *, page=True, **facts):
    return A.judge(A.Board("화면", "unit", "x.html", 10, probe), NOW, facts=lambda *_a: LIVE | facts, page=lambda _p: page)


def test_all_four_checks_must_pass():
    ok = lambda now: (now - timedelta(hours=9), "사실", [])                                  # noqa: E731
    assert _j(ok) == ("✅", "화면 — 사실 · 다음 실행 Mon 2026-12-28 07:30")
    for g, s, want in (
        (*_j(lambda n: (n - timedelta(hours=11), "사실", [])), "11시간째 갱신이 없습니다(상한 10시간)"),
        (*_j(lambda n: (None, "사실", [])), "마지막 확인 시각이 없습니다"),
        (*_j(lambda n: (n, "사실", ["표가 비었습니다"])), "표가 비었습니다"),
        (*_j(ok, page=False), "x.html"),
        (*_j(ok, t_ActiveState="inactive"), "enable --now unit.timer"),
        (*_j(ok, t_LoadState="not-found"), "꺼져 있습니다"),
        (*_j(ok, s_Result="exit-code", s_ExecMainStatus="1"), "journalctl -u unit"),
        (*_j(lambda n: 1 / 0), "ZeroDivisionError")):
        assert g == "❌" and want in s, (g, s)


def test_not_yet_run_is_not_a_failure():
    def none(_now):
        raise FileNotFoundError
    g, s = _j(none, t_LastTriggerUSec="n/a")
    assert g == "❓" and "첫 실행 전" in s
    assert _j(lambda n: (n, "사실", []), ok=False)[0] == "❓"                                # 물어보지 못한 것은 정상도 고장도 아니다

    def key(_now):
        raise LookupError("KEY 가 .env 에 없습니다")
    assert _j(key) == ("❓", "화면 — KEY 가 .env 에 없습니다 · 다음 실행 Mon 2026-12-28 07:30")


def test_every_unit_and_page_exists():
    units = {p.stem for p in (ROOT / "deploy").glob("*.timer")}
    assert {b.timer for b in A.BOARDS if b.timer} <= units
    src = "".join(p.read_text(encoding="utf-8") for p in [*(ROOT / "bot").glob("*.py"), *(ROOT / "trade").glob("*.py")])
    for b in A.BOARDS:
        assert not b.page or f'"{b.page.rpartition("/")[2]}"' in src, b


def test_taiwan_is_late_only_after_the_deadline(tmp_path, monkeypatch):
    from bot import tw_revenue as tr
    monkeypatch.setattr(tr, "db_path", lambda: tmp_path / "t.db")
    with pytest.raises(FileNotFoundError):
        A.taiwan(NOW)
    con = sqlite3.connect(tmp_path / "t.db")
    con.execute("CREATE TABLE hist(code TEXT, ok INTEGER)")
    con.commit()
    con.close()
    meta = {f"at_{m}": NOW.isoformat() for m in tr.MARKETS}
    monkeypatch.setattr(tr, "meta", lambda _c, k: meta.get(k, ""))
    monkeypatch.setattr(tr, "load", lambda _c: ({}, {}))
    monkeypatch.setattr(tr, "newest", lambda _c: "2026-11")
    monkeypatch.setattr(tr, "progress", lambda *_a: {"n": 9, "of": 10, "w": .95})
    assert A.taiwan(NOW)[2] == []
    assert A.taiwan(datetime(2027, 1, 12, tzinfo=A.KST))[2] == []                             # 아직 낼 때가 아니다
    assert "2026-12 매출이 매출 비중 0%" in A.taiwan(datetime(2027, 1, 13, tzinfo=A.KST))[2][0]
    monkeypatch.setattr(tr, "progress", lambda *_a: {"n": 5, "of": 10, "w": .5})
    meta["why_L"] = "HTTP 500"
    assert A.taiwan(NOW)[2] == ["상장 표: HTTP 500", "2026-11 매출이 매출 비중 50%까지만 찼습니다"]
    del meta["at_O"]
    assert A.taiwan(NOW)[0] is None


def test_consumer_reads_the_real_tables(tmp_path, monkeypatch):
    from bot import consumer_growth as cg
    from bot import consumer_trends as ct
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    a, b = cg.connect(), ct.connect()
    with a, b:
        a.execute("INSERT INTO meta VALUES('at', '2026-12-26T06:40+09:00')")
        a.execute("INSERT INTO meta VALUES('dead', 'KR DART 하루 사용한도')")
        a.execute("INSERT INTO q VALUES('US:NKE','biz','x','2026-08','','',1,1,'','a')")
        a.execute("INSERT INTO q VALUES('KR:a','all','','2026-08','','',1,1,'','a')")
        b.execute("INSERT INTO meta VALUES('at', '2026-12-26T00:40+09:00')")
    a.close()
    b.close()
    at, _s, bad = A.consumer(NOW)
    assert at.hour == 0 and bad[0] == "회사 실적: KR DART 하루 사용한도" and "한국 회사의" in bad[1] and "모자라" in bad[2] and len(bad) == 3
    for end, late in (("2026-05", False), ("2026-04", True)):
        monkeypatch.setattr(ct, "Board", lambda _c, end=end: type("B", (), {"end": end}))
        assert any("멈췄습니다" in x for x in A.consumer(NOW)[2]) == late


def test_claude_line(tmp_path, monkeypatch):
    from bot import claude_sub as cs
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "l.jsonl")
    monkeypatch.setattr(cs, "ready", lambda: False)
    assert A.claude_line()[0] == "❌"
    monkeypatch.setattr(cs, "ready", lambda: True)
    assert A.claude_line()[0] == "❓"
    t = 1_000_000
    rows = [{"ts": t - 3 * 86400, "ok": False}] * 5 + [{"ts": t - 5, "ok": False}, {"ts": t - 4, "ok": True}]
    (tmp_path / "l.jsonl").write_text("깨진 줄\n" + "\n".join(map(json.dumps, rows)), encoding="utf-8")
    assert A.claude_line(t) == ("✅", "Claude 구독 — 최근 이틀 2번 가운데 1번 성공 · 그 밖의 실패 1번: 사유 기록 없음 1번")
    with (tmp_path / "l.jsonl").open("a") as f:
        f.write("\n" + json.dumps({"ts": t, "ok": False}))
    assert A.claude_line(t)[0] == "❌"


# ── Claude 는 서버에서 한 번에 하나 ──────────────────────────────────────
def test_every_caller_waits_for_the_shared_turn():
    """`claude_sub.ask` 를 부르는 함수는 모두 같은 파일 잠금(`_turn`) 안에 있다 — 대시보드와 타이머는 서로 다른 프로세스다."""
    n = 0
    for p in [*(ROOT / "bot").rglob("*.py"), *(ROOT / "trade").rglob("*.py")]:
        if p.name == "claude_sub.py" or "tests" in p.parts:
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        inside = {(x.lineno, x.col_offset) for w in ast.walk(tree) if isinstance(w, ast.With) and any("_turn" in ast.dump(i.context_expr) for i in w.items) for x in ast.walk(w) if isinstance(x, ast.Attribute)}
        for x in ast.walk(tree):
            if isinstance(x, ast.Attribute) and x.attr == "ask" and getattr(x.value, "id", "") == "claude_sub":
                assert (x.lineno, x.col_offset) in inside, f"{p.name}:{x.lineno} — brief_ai.ask_in_turn 을 쓰십시오"
                n += 1
    assert n >= 4


def test_another_process_holding_the_turn_sends_us_to_the_backup(tmp_path, monkeypatch):
    from bot import brief_ai, claude_sub
    monkeypatch.setenv("HOME", str(tmp_path))
    called = []
    monkeypatch.setattr(claude_sub, "ask", lambda p, **k: called.append((p, k)) or ("답", "", "sonnet"))
    code = textwrap.dedent("""
        import sys
        from bot import brief_ai
        with brief_ai._turn(0) as m:
            print(m, flush=True)
            sys.stdin.readline()
    """)
    import os
    pr = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, HOME=str(tmp_path)))
    try:
        assert pr.stdout.readline().strip() == "True"
        assert brief_ai.ask_in_turn("p", wait=0, system="s") == ("", brief_ai.BUSY, "") and not called
    finally:
        pr.communicate("\n", timeout=20)
    assert brief_ai.ask_in_turn("p", wait=0, system="s") == ("답", "", "sonnet") and called == [("p", {"system": "s"})]
    monkeypatch.setattr(claude_sub, "ask", lambda *_a, **_k: 1 / 0)
    assert "ZeroDivisionError" in brief_ai.ask_in_turn("p", wait=0)[1]


# ── 갓 낸 보고서의 XBRL ──────────────────────────────────────────────
def test_a_fresh_report_without_xbrl_is_asked_again(tmp_path, monkeypatch):
    from bot import consumer_growth as cg
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    monkeypatch.setattr(cg, "universe", lambda: [("KR", "가나", "식품")])

    class Src:
        def ident(self, _k):
            return "1", "000001"

        def docs(self, _c):
            return [{"acc": "new", "form": "11014", "filed": "20261120"}, {"acc": "old", "form": "11012", "filed": "20260814"}]

        def total(self, _c):
            return []

        def read(self, _c, _d):
            return b"", {}
    cg.sync(src={"KR": Src}, now=datetime(2026, 11, 21, tzinfo=cg.KST), out=lambda _s: None)
    con = cg.connect()
    assert dict(con.execute("SELECT acc, ok FROM doc")) == {"new": 0, "old": 1}
    cg.sync(src={"KR": Src}, now=datetime(2026, 12, 21, tzinfo=cg.KST), out=lambda _s: None)
    assert dict(con.execute("SELECT acc, ok FROM doc")) == {"new": 1, "old": 1}
    con.close()
