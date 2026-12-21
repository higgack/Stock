"""2026-12-21 VM traceback: 대시보드 /screener_electrical_equipment 의 첫 채널 메시지가
httpcore.ConnectTimeout(텔레그램 연결)으로 실패하자 요청 전체가 7초 만에 죽어
스크리너가 아예 안 돌았다. 진행 메시지 실패는 요청을 죽이지 않는다."""
import asyncio

import pytest


@pytest.fixture
def tb(monkeypatch):
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
    import bot.telegram_bot as tb

    async def nosleep(_s):
        return None
    monkeypatch.setattr(tb.asyncio, "sleep", nosleep)
    return tb


class _Bot:
    def __init__(self, fails, exc):
        self.fails, self.exc, self.sent, self.calls = fails, exc, [], 0

    async def send_message(self, **kw):
        self.calls += 1
        if self.calls <= self.fails:
            raise self.exc
        self.sent.append(kw["text"])


def test_transient_timeout_is_retried(tb):
    from telegram.error import TimedOut
    b = _Bot(1, TimedOut())
    assert asyncio.run(tb._channel_send_resilient(b, 1, "hi")) is True
    assert b.sent == ["hi"] and b.calls == 2


def test_persistent_timeout_returns_false_not_raise(tb):
    from telegram.error import TimedOut
    b = _Bot(99, TimedOut())
    assert asyncio.run(tb._channel_send_resilient(b, 1, "hi")) is False
    assert b.calls == 3


def test_bad_request_propagates_once(tb):
    from telegram.error import BadRequest
    b = _Bot(99, BadRequest("can't parse entities"))
    with pytest.raises(BadRequest):
        asyncio.run(tb._channel_send_resilient(b, 1, "<b>x"))
    assert b.calls == 1


def test_screener_still_runs_when_channel_unreachable(tb, monkeypatch):
    """E2E: 대시보드 콘솔 /screener_<slug> — 채널이 끝내 안 닿아도 스크리너는 돈다."""
    import bot.dashboard_requests as dr
    from telegram.error import TimedOut
    req = {"kind": "command", "query": "/screener_zz_x", "id": "ef" * 8}
    batches = [[req]]
    monkeypatch.setattr(dr, "take_all", lambda: batches.pop() if batches else [])
    monkeypatch.setattr(dr, "write_result", lambda i, p: None)
    monkeypatch.setattr(tb, "CHANNEL_CHAT_IDS", {123})
    ran = []

    async def resolve(send, q):
        await send("배너")
        return {"mode": "theme", "theme": {"domain": "x"}, "cache_key": "zz_x"}

    async def run(*, send, theme, cache_key, force_fresh=False):
        ran.append(cache_key)
    monkeypatch.setattr(tb, "_resolve_screener_target", resolve)
    monkeypatch.setattr(tb, "_run_screener_and_send", run)
    calls = []

    async def fake_sleep(sec):
        calls.append(sec)
        if calls.count(5) > 1:
            raise asyncio.CancelledError

    monkeypatch.setattr(tb.asyncio, "sleep", fake_sleep)

    class _App:
        bot = _Bot(99, TimedOut())
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tb._periodic_dashboard_requests(_App()))
    assert ran == ["zz_x"]
