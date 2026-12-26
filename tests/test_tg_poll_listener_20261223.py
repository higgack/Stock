"""레딧·자산 상시 리스너(2026-12-23) — 한 연결로 두 수집기를 주기마다 부르고, 인증이 없으면 78 로 물러난다."""
import asyncio
import ast
import pathlib

import pytest

import bot.tg_poll_listener as L


class _Client:
    def __init__(self, authorized=True):
        self.authorized = authorized
        self.connected = False
        self.disconnects = 0

    async def connect(self):
        self.connected = True

    async def is_user_authorized(self):
        return self.authorized

    def is_connected(self):
        return self.connected

    async def disconnect(self):
        self.disconnects += 1
        self.connected = False


def _patch(monkeypatch, client, calls, *, reddit_rc=0, pf_rc=0):
    async def fake_connect():
        await client.connect()
        if not client.authorized:
            return None, L.EXIT_CONFIG
        return client, 0
    monkeypatch.setattr(L, "_connect", fake_connect)
    import bot.reddit_insider_watch as R
    import bot.portfolio_watch as P

    async def r(c):
        calls.append(("reddit", c)); return reddit_rc

    async def p(c):
        calls.append(("portfolio", c)); return pf_rc
    monkeypatch.setattr(R, "_run_async", r)
    monkeypatch.setattr(P, "_run_async", p)
    monkeypatch.setattr(P, "_rematch", lambda: calls.append(("rematch", None)))
    monkeypatch.setattr(L, "_mark", lambda: calls.append(("mark", None)))


class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    async def sleep(self, s):
        self.t += s


def test_one_connection_drives_both_collectors_at_their_own_pace(monkeypatch):
    client, calls, clk = _Client(), [], _Clock()
    _patch(monkeypatch, client, calls)
    rc = asyncio.run(L.run_forever(clock=clk, sleep=clk.sleep, max_ticks=21))
    assert rc == 0
    names = [n for n, _ in calls if n in ("reddit", "portfolio")]
    # 20분(틱 21개·60초 간격): 레딧 매 분 21회, 자산 10분마다 3회(0·600·1200초)
    assert names.count("reddit") == 21 and names.count("portfolio") == 3, names
    assert all(c is client for n, c in calls if n in ("reddit", "portfolio")), "같은 연결을 넘겨야 한다"
    assert client.disconnects == 1, "끝날 때 한 번만 끊는다(수집마다 끊지 않는다)"
    assert ("rematch", None) in calls


def test_unauthorized_session_exits_78_without_collecting(monkeypatch):
    client, calls, clk = _Client(authorized=False), [], _Clock()
    _patch(monkeypatch, client, calls)
    assert asyncio.run(L.run_forever(clock=clk, sleep=clk.sleep, max_ticks=3)) == L.EXIT_CONFIG
    assert not [c for c in calls if c[0] in ("reddit", "portfolio")]


def test_stall_exits_1_so_systemd_restarts(monkeypatch):
    client, calls, clk = _Client(), [], _Clock()
    _patch(monkeypatch, client, calls, reddit_rc=1, pf_rc=1)
    rc = asyncio.run(L.run_forever(clock=clk, sleep=clk.sleep, max_ticks=100))
    assert rc == 1
    assert clk.t - 1000.0 > L.STALL_SEC
    assert ("mark", None) not in calls


def test_one_collector_raising_does_not_stop_the_other(monkeypatch):
    client, calls, clk = _Client(), [], _Clock()
    _patch(monkeypatch, client, calls)
    import bot.reddit_insider_watch as R

    async def boom(c):
        raise RuntimeError("x")
    monkeypatch.setattr(R, "_run_async", boom)
    assert asyncio.run(L.run_forever(clock=clk, sleep=clk.sleep, max_ticks=11)) == 0
    assert [n for n, _ in calls].count("portfolio") == 2
    assert ("mark", None) in calls


@pytest.mark.parametrize("mod", ["bot.reddit_insider_watch", "bot.portfolio_watch"])
def test_collector_does_not_disconnect_a_borrowed_client(mod):
    """수집기가 받은 클라이언트를 끊으면 리스너 연결이 매 분 끊긴다 — 끊기는 자기가 만든 것만."""
    src = pathlib.Path(mod.replace(".", "/") + ".py").read_text(encoding="utf-8")
    fn = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_run_async")
    assert fn.args.args and fn.args.args[0].arg == "client"
    for node in ast.walk(fn):
        if (isinstance(node, ast.Await) and isinstance(node.value, ast.Call)
                and getattr(node.value.func, "attr", "") == "disconnect"):
            parent = next(p for p in ast.walk(fn) if isinstance(p, ast.If) and node in ast.walk(p))
            assert isinstance(parent.test, ast.Name) and parent.test.id == "own"


@pytest.mark.parametrize("unit", ["reddit-insider-watch", "portfolio-watch"])
def test_timers_stay_as_fallback_and_skip_while_listener_runs(unit):
    svc = pathlib.Path(f"deploy/{unit}.service").read_text(encoding="utf-8")
    assert "ExecCondition=/bin/sh -c '! /bin/systemctl is-active --quiet tg-poll-listener.service'" in svc
    assert pathlib.Path(f"deploy/{unit}.timer").exists()


def test_listener_unit_does_not_respawn_on_config_exit():
    svc = pathlib.Path("deploy/tg-poll-listener.service").read_text(encoding="utf-8")
    assert f"RestartPreventExitStatus={L.EXIT_CONFIG}" in svc and "Restart=on-failure" in svc
    assert "bot.tg_poll_listener" in svc


def test_waits_for_running_fallback_oneshot_before_connecting(monkeypatch):
    """재시작 틈에 돈 폴백 oneshot 과 겹치지 않게 — 끝날 때까지 기다린 뒤 접속(리뷰 2026-12-23)."""
    states = [["reddit-insider-watch.service"], ["reddit-insider-watch.service"], []]
    monkeypatch.setattr(L, "_fallback_running", lambda: states.pop(0))
    clk = _Clock()
    asyncio.run(L._wait_for_fallback(sleep=clk.sleep, clock=clk))
    assert states == [] and clk.t == 1006.0


def test_wait_for_fallback_gives_up_after_cap(monkeypatch):
    monkeypatch.setattr(L, "_fallback_running", lambda: ["portfolio-watch.service"])
    clk = _Clock()
    asyncio.run(L._wait_for_fallback(sleep=clk.sleep, clock=clk))
    assert L.FALLBACK_WAIT_SEC < clk.t - 1000.0 <= L.FALLBACK_WAIT_SEC + 3


def test_constructor_failure_is_a_retryable_connect_failure(monkeypatch):
    """세션 SQLite 가 잠기면 생성자에서 던진다 — 트레이스백 크래시가 아니라 (None, 1) 로."""
    import sys, types
    tel = types.ModuleType("telethon")

    class _Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("database is locked")
    tel.TelegramClient = _Boom
    monkeypatch.setitem(sys.modules, "telethon", tel)
    monkeypatch.setenv("TG_USER_API_ID", "123")
    monkeypatch.setenv("TG_USER_API_HASH", "h")
    async def _nowait(**k):
        return None
    monkeypatch.setattr(L, "_wait_for_fallback", _nowait)
    assert asyncio.run(L._connect()) == (None, 1)


def test_connect_waits_for_fallback_first(monkeypatch):
    import sys, types
    order = []
    tel = types.ModuleType("telethon")

    class _C:
        def __init__(self, *a, **k):
            order.append("construct")
        async def connect(self):
            order.append("connect")
        async def is_user_authorized(self):
            return True
    tel.TelegramClient = _C
    monkeypatch.setitem(sys.modules, "telethon", tel)
    monkeypatch.setenv("TG_USER_API_ID", "123")
    monkeypatch.setenv("TG_USER_API_HASH", "h")
    async def _w(**k):
        order.append("wait")
    monkeypatch.setattr(L, "_wait_for_fallback", _w)
    c, why = asyncio.run(L._connect())
    assert why == 0 and order == ["wait", "construct", "connect"]
