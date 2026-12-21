"""2026-12-21 VM 로그: `Command screener_aerospace_defense_commercial_aviation_oem is not a valid
bot command` 하나에 루프 전체가 멈춰 숏컷 340개 중 1개만 등록됐다."""
import pytest


def test_long_slug_skipped_rest_registered(monkeypatch):
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
    import bot.telegram_bot as tb
    import bot.screener_themes as st
    monkeypatch.setattr(st, "list_domains", lambda: [
        {"slug": "aerospace_defense"},
        {"slug": "aerospace_defense_commercial_aviation_oem"},
        {"slug": "electrical_equipment"}])

    class _App:
        def __init__(self):
            self.names = []

        def add_handler(self, h):
            self.names.extend(sorted(h.commands))
    app = _App()
    tb._register_dynamic_screener_handlers(app)
    assert app.names == ["screener_aerospace_defense", "screener_electrical_equipment"]
