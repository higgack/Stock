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


def test_it_waits_only_until_the_time_the_message_gives(two, monkeypatch):
    monkeypatch.setattr(f, "QUIET", (0, 0))
    monkeypatch.setitem(globals(), "NOW", NOW.replace(hour=22, minute=40))
    left, said, asked, slept = _go(two, monkeypatch, [("", "sonnet: You've hit your 5-hour limit · resets 11:20pm (Asia/Seoul) (HTTP 429)", "")])
    assert left == [] and slept == [42 * 60] and [a[0] for a in asked] == ["ind_semi_scan", "ind_semi_scan", "ind_bio_scan"]      # 네 시간 안이어도 다시 묻는다
    assert any("23:22에 semi부터" in s for s in said)


@pytest.mark.parametrize("said,h,want", [("resets 11:20pm (Asia/Seoul)", 22, (27, 23, 20)), ("resets 1am (Asia/Seoul)", 23, (28, 1, 0)), ("resets 12:10am (Asia/Seoul)", 23, (28, 0, 10)),
                                         ("resets 11:20pm (Asia/Seoul)", 23.5, (27, 23, 30)), ("resets Dec 30, 3pm (Asia/Seoul)", 22, (30, 15, 0)), ("resets 3pm (UTC)", 22, None), ("limit", 22, None)])
def test_the_reset_time_is_read(said, h, want):
    t = f.resets_at(said, NOW.replace(hour=int(h), minute=int(h % 1 * 60)))
    assert (t and (t.day, t.hour, t.minute)) == want


def test_a_weekly_limit_is_not_waited_for(two, monkeypatch):
    left, said, _a, slept = _go(two, monkeypatch, [("", "You've hit your weekly limit · resets Dec 30, 3pm (Asia/Seoul)", "")])
    assert left == ["semi", "bio"] and not slept and any("주간 한도" in s for s in said)


def test_check_says_when_it_resumes(two, monkeypatch, tmp_path):
    import fcntl
    monkeypatch.setattr(f, "_home", lambda: tmp_path)
    monkeypatch.setattr(f, "maps", lambda: two)
    said = []
    f.check(said.append)
    assert "돌고 있지 않습니다" in said[-1] and said[-1].endswith("남은 곳: semi, bio")
    f._waiting(NOW, "bio")
    with (tmp_path / "fill_all.lock").open("a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        f.check(said.append)
    assert "도는 중 — 12-27 00:30까지 기다렸다가 bio부터" in said[-1]
    f._waiting(None)
    assert not (tmp_path / "fill_all.wait").exists()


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
    assert left == ["semi"] and not slept and len(asked) == 2                        # 12-27 까지는 빈 목록이라 24/25 를 '모두 채웠다' 고 했다
    assert any("⚠️ semi — 이번에 못 했습니다" in x and "답을 읽지 못함" in x for x in _s)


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
