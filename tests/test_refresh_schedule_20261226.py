"""화면별 갱신 주기 — 사용자가 엑셀 '내 결정' 칸에서 정한 값(2026-12-26, 부하 절감)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _read(p: str) -> str:
    return (ROOT / p).read_text("utf-8")


def _when(unit: str) -> list[str]:
    return re.findall(r"^(On\w+=.*)$", _read(f"deploy/{unit}.timer"), re.M)


@pytest.mark.parametrize("unit,want", [
    ("dart-feed", ["OnUnitActiveSec=1min"]),                     # 새 공시는 알림이 걸려 있어 그대로
    ("dart-feed-backlog", ["OnUnitActiveSec=30min"]),
    ("memory-cycle", ["OnCalendar=*-*-* 08:00:00 Asia/Seoul"]),
    ("consumer-growth", ["OnCalendar=*-*-* 08:30:00 Asia/Seoul"]),
    ("consumer-find", ["OnCalendar=Fri *-*-* 07:45:00 Asia/Seoul", "OnCalendar=Fri *-*-* 13:30:00 Asia/Seoul"]),
    ("tw-revenue", ["OnCalendar=*-*-01..12 *:12:00 Asia/Seoul", "OnCalendar=*-*-13..31 07:12:00 Asia/Seoul"]),
    ("trade-bot-dashboard-refresh", ["OnUnitActiveSec=10min"]),
    ("portfolio-watch", ["OnUnitActiveSec=10min"]),
])
def test_timers(unit, want):
    assert [x for x in _when(unit) if not x.startswith("OnBootSec")] == want


def test_every_new_timer_is_installed_and_enabled():
    ins = _read("deploy/install.sh")
    for u in ("memory-cycle", "consumer-find"):
        assert ins.count(f"{u}.timer") == 2 and f"{u}.service" in ins


def test_the_daily_run_collects_and_only_friday_asks_the_ai(monkeypatch):
    from bot import consumer_growth as cg, consumer_growth_page as page, consumer_trends as ct
    got = []
    monkeypatch.setattr(page, "regenerate", lambda: got.append("draw"))
    monkeypatch.setattr(cg, "sync", lambda **k: got.append("firms"))
    monkeypatch.setattr(ct, "sync", lambda **k: got.append(("trade", k["find"])))
    assert cg.main(["--sync"]) == 0 and ("trade", False) in got and "firms" in got
    got.clear()
    monkeypatch.setattr(ct, "discover", lambda **k: got.append("ai"))
    assert ct.main(["--find"]) == 0 and got == ["ai", "draw"]
    assert "-m bot.consumer_trends --find" in _read("deploy/consumer-find.service")


def test_in_process_loops():
    tb = _read("bot/telegram_bot.py")
    assert re.search(r"^MARKET_REGEN_SEC = 300\b", tb, re.M) and "asyncio.sleep(MARKET_REGEN_SEC)" in tb
    assert '"LIGHT_BOARD_WARM_SEC", "300"' in tb
    assert re.search(r"^_BOARD_REGEN_HOURS = 6\b", tb, re.M)
    from bot import tg_poll_listener as tl
    assert (tl.REDDIT_EVERY, tl.PORTFOLIO_EVERY) == (60, 600)


def test_a_live_card_is_not_called_late_between_two_redraws():
    from bot import macro_snapshot as ms
    assert ms._LIVE_STALE_SEC >= 2 * 300                         # 5분 재생성 사이에 '지연' 이 뜨지 않게


def test_board_pages_say_the_real_period():
    for f in ("fred_boards", "econ_calendar", "breadth_strategy", "market_timing", "bollinger_board"):
        s = _read(f"bot/{f}.py")
        assert "6시간 주기" in s and "3시간 주기" not in s, f


def test_the_board_audit_allows_the_new_gap():
    from bot.scripts import new_boards_audit as a
    got = {b.page: (b.timer, b.cap_h) for b in a.BOARDS}
    assert got["memory_cycle.html"] == ("memory-cycle", 30) and got["consumer_growth.html"] == ("consumer-growth", 30)
