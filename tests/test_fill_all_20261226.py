"""새로 만든 화면 한 번에 채우기(사용자 2026-12-26)."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bot import chain_map as cm, industry as ind
from bot.scripts import fill_all as f

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 27, 0, 30, tzinfo=f.KST)


@pytest.fixture
def two(tmp_path, monkeypatch):
    got = []
    for k in ("semi", "bio"):
        c = ind.ALL[k]
        monkeypatch.setattr(c, "db_path", lambda k=k: tmp_path / f"{k}.db")
        monkeypatch.setattr(c, "num_path", lambda k=k: tmp_path / "num.db")
        got.append((k, c, {"items": [], "get": lambda u: "", "num": lambda t: (_ for _ in ()).throw(LookupError("x"))}))
        monkeypatch.setattr(c, "CLAIMS", ())
    return got


def _go(two, monkeypatch, replies):
    said, asked, slept, t = [], [], [], [NOW]

    def ask(prompt, *, system, label, backup):
        asked.append((label, backup))
        r = replies.pop(0) if replies else ("[]", "", "Claude")
        return r
    monkeypatch.setattr(cm, "ask_ai", ask)

    def sleep(s):
        slept.append(s)
        t[0] += timedelta(seconds=s)
    left = f.survey(said.append, two, redraw=lambda: None, sleep=sleep, clock=lambda: t[0])
    return left, said, asked, slept


def test_each_board_is_asked_once_and_never_on_paid_ai(two, monkeypatch):
    monkeypatch.setitem(globals(), "NOW", NOW.replace(hour=15))                      # 13시가 넘으면 정기 실행은 유료 백업을 켠다
    left, _s, asked, slept = _go(two, monkeypatch, [])
    assert left == [] and [a[0] for a in asked] == ["ind_semi_scan", "ind_bio_scan"] and not any(b for _l, b in asked) and not slept
    left, said, asked, _ = _go(two, monkeypatch, [])
    assert left == [] and not asked and all("이미 했습니다" in s for s in said)      # 다시 켜도 두 번 묻지 않는다


def test_a_full_limit_waits_and_resumes_from_the_same_board(two, monkeypatch):
    monkeypatch.setattr(f, "QUIET", (0, 0))
    left, said, asked, slept = _go(two, monkeypatch, [("", "You've hit your Sonnet limit", "")])
    assert left == [] and slept == [f.WAIT_SEC] and [a[0] for a in asked] == ["ind_semi_scan", "ind_semi_scan", "ind_bio_scan"]
    assert any("한도가 찼습니다" in s for s in said) and timedelta(seconds=f.WAIT_SEC) > cm.RETRY


def test_it_gives_up_after_a_day_and_says_what_is_left(two, monkeypatch):
    monkeypatch.setattr(f, "QUIET", (0, 0))
    left, _s, _a, slept = _go(two, monkeypatch, [("", "한도 초과", "")] * 20)
    assert left == ["semi", "bio"] and len(slept) == f.ROUNDS


def test_it_rests_before_the_morning_brief(two, monkeypatch):
    monkeypatch.setitem(globals(), "NOW", NOW.replace(hour=4, minute=0))
    left, said, asked, slept = _go(two, monkeypatch, [])
    assert not left and slept == [5 * 3600 + 1] and "09:00까지" in said[0] and len(asked) == 2


def test_another_failure_does_not_wait(two, monkeypatch):
    left, _s, asked, slept = _go(two, monkeypatch, [("글이 깨짐", "답을 읽지 못함", "")])
    assert not left and not slept and len(asked) == 2


def test_every_board_is_covered():
    names = [n for n, _c, _k in f.maps()]
    assert len(names) == len(set(names)) == len(ind.ALL) + 5 + 2
    assert dict((n, k) for n, _c, k in f.maps())["에이전트 겹침"] == {"items": []}


def test_only_contract_filings_are_kept(monkeypatch):
    import bot.dart_feed as df
    monkeypatch.setattr(df, "load_archive", lambda d: [{"report_nm": "단일판매ㆍ공급계약체결"}, {"report_nm": "분기보고서"}])
    assert f.contracts(3) == [{"report_nm": "단일판매ㆍ공급계약체결"}] * 3


def test_deploy_starts_it_once():
    ins = (ROOT / "deploy/install.sh").read_text("utf-8")
    assert "first-fill.service \\" in ins and "first_fill.done ]; then" in ins and "start --no-block first-fill.service" in ins
    s = (ROOT / "deploy/first-fill.service").read_text("utf-8")
    assert "-m bot.scripts.fill_all" in s and int(s.split("TimeoutStartSec=")[1].split()[0]) > f.ROUNDS * f.WAIT_SEC
    assert json.dumps(f.FREE) and all((ROOT / (m.replace(".", "/") + ".py")).is_file() for m in f.FREE)
