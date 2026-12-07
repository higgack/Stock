"""야후 호출 계측(bot/yf_meter.py) — 사용자 2026-12-07 "야후호출시간도 조사해줘"."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import bot.yf_meter as m

KST = timezone(timedelta(hours=9))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    m._counts.clear()
    return tmp_path


def test_kind_of_strips_version_and_query():
    assert m.kind_of("https://query2.finance.yahoo.com/v8/finance/chart/AAPL?x=1") == "finance/chart"
    assert m.kind_of("https://query2.finance.yahoo.com/v10/finance/quoteSummary/BDX") == "finance/quoteSummary"
    assert m.kind_of("") == "?"


def test_installed_wrapper_counts_and_passes_through(home):
    """실물 yfinance 의 감싼 함수 — 반환·예외는 그대로, 결과는 센다(배선은 태워야 보인다, #20)."""
    import bot  # noqa: F401  — __init__ 가 설치
    import yfinance.data as d
    assert getattr(d.YfData._make_request, "_yf_meter", False)

    class _Resp:
        status_code = 200

    wrapped = m._wrap(lambda self, url, *a, **k: _Resp())
    r = wrapped(None, "https://x/v8/finance/chart/A")
    assert isinstance(r, _Resp)

    class YFRateLimitError(Exception):
        pass

    def _boom(self, url, *a, **k):
        raise YFRateLimitError("Too Many Requests")
    with pytest.raises(YFRateLimitError):
        m._wrap(_boom)(None, "https://x/v10/finance/quoteSummary/B")
    keys = {(k[3], k[4]): v for k, v in m._counts.items()}
    assert keys[("finance/chart", "200")] == 1
    assert keys[("finance/quoteSummary", "429")] == 1
    callers = {k[2] for k in m._counts}
    assert all(c.startswith("tests/") is False for c in callers)   # 우리 코드(bot/·trade/)만 이름을 단다


def test_caller_is_our_first_frame(home):
    from bot import finviz_client as fc   # 아무 bot 모듈 — 그 안에서 부른 것처럼

    def _inner():
        import sys
        return m.caller_of(sys._getframe(0))
    code = compile("def _probe(f):\n    return f()\n", fc.__file__, "exec")
    ns: dict = {}
    exec(code, ns)
    assert ns["_probe"](_inner) == "bot/finviz_client.py:_probe"


def test_flush_and_report_by_hour(home):
    t = datetime(2026, 12, 7, 9, 23, tzinfo=KST)
    for _ in range(3):
        m.record("finance/quoteSummary", "429", "bot/stock_snapshot.py:_collect", now=t)
    m.record("finance/chart", "200", "bot/finviz_client.py:scan", now=t + timedelta(hours=1))
    assert m.flush() == 2
    rows = m.load(1, now=t)
    out = "\n".join(m.report_lines(rows))
    assert "2026-12-07 09시      3     3" in out
    assert "2026-12-07 10시      1     0" in out
    assert "429 받은 순:" in out and "bot/stock_snapshot.py:_collect [finance/quoteSummary]" in out
    assert (home / ".tradingagents" / "yf_meter" / "2026-12-07.jsonl").exists()


def test_report_says_when_empty(home):
    assert "기록 없음" in m.report_lines([])[0]


def test_old_files_are_pruned(home):
    d = home / ".tradingagents" / "yf_meter"
    d.mkdir(parents=True)
    (d / "2000-01-01.jsonl").write_text("{}\n")
    m.record("finance/chart", "200", "?")
    m.flush()
    assert not (d / "2000-01-01.jsonl").exists()
