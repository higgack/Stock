"""AI 조사 답 읽기(사용자 2026-12-27 "오류를 수정해줘" — 디스플레이·전자부품만 '답을 읽지 못함')."""
from datetime import datetime, timedelta

import pytest

from bot import chain_map as cm, claude_sub, consumer_trends as ct, industry as ind

A = '{"tk":"A","text":"x","url":"https://a.example/1"}'
NOW = datetime(2026, 12, 27, 14, 0, tzinfo=cm.KST)


@pytest.mark.parametrize("text", [f"조사 결과[1]입니다.\n[{A}]", f"[{A}]\n출처: [LG](https://b.example)", f"```json\n[{A}]\n```", f"[{A},]", A, f"[1] 먼저\n[{A}"])
def test_extra_words_around_the_answer_do_not_lose_it(text):
    assert [x["tk"] for x in cm.rows_of(text)] == ["A"]


def test_one_broken_item_does_not_lose_the_others():
    bad = '{"tk":"B","quote":"The CEO said "OLED demand is strong" today.","text":"줄\n바꿈","url":"https://b.example/2","of":""}'
    xs = cm.rows_of(f"[{A},{bad},{A}]")
    assert [x["tk"] for x in xs] == ["A", "B", "A"]
    assert xs[1]["quote"] == 'The CEO said "OLED demand is strong" today.' and xs[1]["url"] == "https://b.example/2"


def test_nothing_found_and_not_an_answer_are_told_apart():
    assert cm.rows_of("[]") == [] == cm.rows_of("[]\n(근거 [2] 부족)")
    assert cm.rows_of("새 소식이 없습니다[1].") is None and cm.rows_of("") is None and cm.rows_of("{깨짐") is None


def test_consumer_candidates_use_the_same_reader():
    x = '{"name":"시험 유행","trait":"초록 차","risk":"가격","hs":[],"cos":[["이토엔","2593.T","차"]],"url":["https://a.example/1","https://b.example/2"]}'
    assert [c["name"] for c in ct.parse_scan(f"결과[1]\n[{x}]\n출처 [2]")] == ["시험 유행"]
    with pytest.raises(ValueError):
        ct.parse_scan("찾지 못했습니다")


def _claude(monkeypatch, *replies):
    calls, left = [], list(replies)
    monkeypatch.setattr(claude_sub, "ready", lambda: True)
    monkeypatch.setattr(claude_sub, "ask", lambda p, **k: calls.append((p, k)) or left.pop(0))
    return calls


def test_prose_is_reshaped_without_searching_again(monkeypatch):
    calls = _claude(monkeypatch, ("LG이노텍이 A 를 수주했습니다.", "", "sonnet"), (f"[{A}]", "", "sonnet"))
    text, why, by = cm.ask_ai("찾으십시오.\n형식: [{...}]", system="s", label="x", backup=False)
    assert (text, why, by) == (f"[{A}]", "", "Claude") and len(calls) == 2
    assert not calls[1][1].get("search") and "LG이노텍이 A 를 수주했습니다." in calls[1][0] and "형식: [{...}]" in calls[1][0]


def test_a_good_answer_or_a_full_limit_is_asked_once(monkeypatch):
    calls = _claude(monkeypatch, ("[]", "", "sonnet"))
    assert cm.ask_ai("p", system="s", label="x", backup=False)[2] == "Claude" and len(calls) == 1
    calls = _claude(monkeypatch, ("", "usage limit", ""))
    assert cm.ask_ai("p", system="s", label="x", backup=False) == ("", "usage limit", "") and len(calls) == 1


def test_an_unread_answer_is_retried_on_the_next_run_but_a_limit_still_waits(tmp_path, monkeypatch):
    c = ind.ALL["semi"]
    monkeypatch.setattr(c, "db_path", lambda: tmp_path / "x.db")
    asked = []

    def ask(why):
        return lambda *a, **k: asked.append(why) or ("", why, "")
    con = c.connect()
    try:
        c.scan(con, now=NOW, ask=ask(cm.UNREAD))
        c.scan(con, now=NOW + timedelta(minutes=5), ask=ask("usage limit"))
        assert asked == [cm.UNREAD, "usage limit"]
        assert c.scan(con, now=NOW + timedelta(minutes=10), ask=ask("again")) == "" and len(asked) == 2
    finally:
        con.close()
