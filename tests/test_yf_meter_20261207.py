"""야후 호출 계측(bot/yf_meter.py) — 사용자 2026-12-07 "야후호출시간도 조사해줘"."""
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import bot.yf_meter as m

KST = timezone(timedelta(hours=9))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    m._counts.clear()
    # 마지막 저장이 60초 전이면 첫 기록이 계수를 비운다 — 앞 테스트들의 소요 시간에 기대지 않게 시계를 맞춘다(2026-12-24 전체 실행 실패).
    monkeypatch.setattr(m, "_last_flush", time.time())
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
    # 2026-12-21: 정의 줄이 붙는다 — 같은 이름의 함수 셋(`_one`)을 가른다.
    assert ns["_probe"](_inner) == "bot/finviz_client.py:_probe@1"


def test_flush_and_report_by_hour(home):
    # 날짜를 박지 말 것 — flush 가 실제 시계로 보관 기한(_KEEP_DAYS) 밖 파일을 지워서,
    # 2026-12-07 고정 픽스처는 12-22 부터 방금 쓴 파일이 지워져 빨간불이었다(#425).
    t = (datetime.now(KST) - timedelta(days=1)).replace(hour=9, minute=23,
                                                        second=0, microsecond=0)
    day = t.strftime("%Y-%m-%d")
    for _ in range(3):
        m.record("finance/quoteSummary", "429", "bot/stock_snapshot.py:_collect", now=t)
    m.record("finance/chart", "200", "bot/finviz_client.py:scan", now=t + timedelta(hours=1))
    assert m.flush() == 2
    rows = m.load(1, now=t)
    out = "\n".join(m.report_lines(rows))
    assert f"{day} 09시      3     3" in out
    assert f"{day} 10시      1     0" in out
    assert "429 받은 순:" in out and "bot/stock_snapshot.py:_collect [finance/quoteSummary]" in out
    assert (home / ".tradingagents" / "yf_meter" / f"{day}.jsonl").exists()


def test_report_says_when_empty(home):
    assert "기록 없음" in m.report_lines([])[0]


def test_old_files_are_pruned(home):
    d = home / ".tradingagents" / "yf_meter"
    d.mkdir(parents=True)
    (d / "2000-01-01.jsonl").write_text("{}\n")
    m.record("finance/chart", "200", "?")
    m.flush()
    assert not (d / "2000-01-01.jsonl").exists()


# ── 2026-12-21: 429 가 막힌 단계(crumb)를 가른다 ─────────────────────────────
def _raise_from(fn_name: str, exc: BaseException):
    """그 이름의 함수 안에서 던진 예외 — traceback 에 그 프레임이 실린다."""
    ns: dict = {}
    exec(f"def {fn_name}(e):\n    raise e\n", ns)
    try:
        ns[fn_name](exc)
    except BaseException as caught:                            # noqa: BLE001
        return caught
    raise AssertionError("not raised")


def test_failure_label_names_crumb_stage():
    from bot import yf_meter as m
    from yfinance.exceptions import YFRateLimitError
    assert m.failure_label(_raise_from("_get_crumb_basic", YFRateLimitError())) == "429 crumb"
    assert m.failure_label(_raise_from("fetch_quote", YFRateLimitError())) == "429"
    assert m.failure_label(_raise_from("_get_cookie_basic", ValueError("x"))) == "예외 ValueError crumb"
    assert m.failure_label(_raise_from("other", ValueError("x"))) == "예외 ValueError"


def test_report_counts_crumb_429_with_total():
    from bot import yf_meter as m
    rows = [{"t": "2026-12-21 06:30", "caller": "bot/stock_snapshot.py:_c", "kind": "finance/quoteSummary",
             "result": "429 crumb", "n": 3},
            {"t": "2026-12-21 06:30", "caller": "bot/x.py:f", "kind": "finance/chart", "result": "429", "n": 2},
            {"t": "2026-12-21 06:30", "caller": "bot/x.py:f", "kind": "finance/chart", "result": "200", "n": 5}]
    out = "\n".join(m.report_lines(rows))
    assert "429 5건(그중 인증 crumb 단계 3건)" in out
    line = next(l for l in out.splitlines() if l.startswith("2026-12-21 06시"))
    assert line.split()[3] == "5"          # 시간 줄의 429 칸도 crumb 를 센다


def test_unknown_caller_names_its_process():
    """호출 코드를 못 찾은 요청(yfinance 내부 스레드)은 프로세스라도 적는다."""
    rows = [{"t": "2026-12-21 10:00", "proc": "bot/highlow_scan.py", "caller": "?",
             "kind": "finance/chart", "result": "200", "n": 5}]
    out = "\n".join(m.report_lines(rows))
    assert "?(bot/highlow_scan.py) [finance/chart]" in out


def test_download_counted_under_our_caller(home, monkeypatch):
    """`yf.download` 요청은 yfinance 내부 스레드라 `?` 로 찍힌다 — 부른 코드로 따로 센다."""
    calls = []
    wrapped = m._wrap_download(lambda tickers=None, *a, **k: calls.append(tickers) or "df")
    assert wrapped(["AAA", "BBB", "CCC"], period="5d") == "df" and calls == [["AAA", "BBB", "CCC"]]
    wrapped("AAA BBB")
    m.flush()
    from datetime import datetime as _dt
    out = "\n".join(m.report_lines(m.load(1, now=_dt.now(KST))))
    assert "[download]" in out and "[download 종목]" in out
    rows = m.load(1, now=_dt.now(KST))
    assert sum(r["n"] for r in rows if r["kind"] == "download") == 2
    assert sum(r["n"] for r in rows if r["kind"] == "download 종목") == 5


# ── 스레드 출처(2026-12-21 사용자 "텔레그램 차트 요청 출처도") ─────────────────
def _fake_bot_fn(src: str, name: str):
    """레포 `bot/` 아래 파일에서 정의된 것처럼 보이는 함수(프레임 출처 판정용)."""
    import sys as _sys
    from bot import yf_meter as ym
    fn_path = str(ym._REPO / "bot" / "zz_fake_launcher.py")
    ns = {"threading": __import__("threading"), "cf": __import__("concurrent.futures").futures,
          "ym": ym, "sys": _sys}
    exec(compile(src, fn_path, "exec"), ns)
    return ns[name]


_LAUNCH_SRC = """
def launch_thread(probe):
    t = threading.Thread(target=probe)
    t.start(); t.join()

def launch_pool(probe):
    with cf.ThreadPoolExecutor(1) as p:
        p.submit(probe).result()
"""


def _probe(box):
    """우리 코드가 아닌 곳(tests/)의 호출 — yfinance 내부 스레드처럼 스택에 bot 프레임이 없다."""
    import sys as _sys
    import bot.yf_meter as ym
    return lambda: box.append(ym.caller_of(_sys._getframe()))


def test_thread_started_from_our_code_names_the_launcher():
    import bot.yf_meter as ym
    ym._patch_threads()
    box: list = []
    _fake_bot_fn(_LAUNCH_SRC, "launch_thread")(_probe(box))
    assert box == ["bot/zz_fake_launcher.py:launch_thread@2 ⇢스레드"]


def test_pool_submit_of_foreign_callable_names_the_submitter():
    import bot.yf_meter as ym
    ym._patch_threads()
    box: list = []
    _fake_bot_fn(_LAUNCH_SRC, "launch_pool")(_probe(box))
    assert box == ["bot/zz_fake_launcher.py:launch_pool@6 ⇢스레드"]


def test_unattributed_still_question_mark_and_origin_does_not_leak():
    import concurrent.futures as cf
    import sys as _sys
    import bot.yf_meter as ym
    ym._patch_threads()
    with cf.ThreadPoolExecutor(1) as p:
        got = p.submit(lambda: ym.caller_of(_sys._getframe())).result()
    assert got == "?"                     # 띄운 자리도 우리 코드가 아니면 그대로 '?'
    assert getattr(ym._TLS, "origin", None) is None


def test_patch_is_idempotent():
    import concurrent.futures as cf
    import threading
    import bot.yf_meter as ym
    ym._patch_threads()
    s1, t1 = cf.ThreadPoolExecutor.submit, threading.Thread.start
    ym._patch_threads()
    assert cf.ThreadPoolExecutor.submit is s1 and threading.Thread.start is t1


def test_asyncio_to_thread_names_the_awaiting_coroutine():
    """`await asyncio.to_thread(tk.history)` — 봇 코루틴이 남의 함수를 워커로 보내는 꼴."""
    import asyncio
    import bot.yf_meter as ym
    ym._patch_threads()
    src = "import asyncio\nasync def launch_async(probe):\n    await asyncio.to_thread(probe)\n"
    box: list = []
    asyncio.run(_fake_bot_fn(src, "launch_async")(_probe(box)))
    assert box == ["bot/zz_fake_launcher.py:launch_async@2 ⇢스레드"]


def test_reused_worker_takes_origin_from_each_submit_not_thread_creator():
    """기본 실행기 워커는 한 번 뜨면 재사용된다 — 출처는 스레드를 **만든** 자리가 아니라
    그 일을 **제출한** 자리여야 한다(아니면 처음 띄운 코드가 이후 모든 요청을 뒤집어쓴다)."""
    import concurrent.futures as cf
    import bot.yf_meter as ym
    ym._patch_threads()
    src = "def submit_from_bot(pool, probe):\n    pool.submit(probe).result()\n"
    box: list = []
    with cf.ThreadPoolExecutor(1) as pool:
        pool.submit(lambda: None).result()          # 워커를 우리 코드 밖에서 먼저 띄운다
        _fake_bot_fn(src, "submit_from_bot")(pool, _probe(box))
    assert box == ["bot/zz_fake_launcher.py:submit_from_bot@1 ⇢스레드"]


def test_scope_labels_direct_and_thread_requests_and_does_not_leak():
    """2026-12-22 보고서: `_compute_highlow_from@1196` 하루 31.7만 건이 시장 구분 없이 한 줄 —
    `scope` 라벨이 직접 요청·그 자리에서 띄운 스레드(yf.download 워커) 양쪽에 붙어야 한다."""
    import sys as _sys
    import bot.yf_meter as ym
    ym._patch_threads()
    src = ("import bot.yf_meter as ym\n"
           "def scan(probe, box, sys):\n"
           "    with ym.scope('JP'):\n"
           "        box.append(ym.caller_of(sys._getframe()))\n"
           "        import threading\n"
           "        t = threading.Thread(target=probe)\n"
           "        t.start(); t.join()\n"
           "    box.append(ym.caller_of(sys._getframe()))\n")
    box: list = []
    _fake_bot_fn(src, "scan")(_probe(box), box, _sys)
    assert box == ["bot/zz_fake_launcher.py:scan@2 #JP",
                   "bot/zz_fake_launcher.py:scan@2 #JP ⇢스레드",
                   "bot/zz_fake_launcher.py:scan@2"]          # 블록을 나가면 라벨 없음
    assert getattr(ym._TLS, "scope", None) is None


def test_highlow_scan_passes_market_tag_to_meter_scope(monkeypatch):
    """배선: `_compute_highlow_from`·`_compute_movers_from` 이 시장 인자로 scope 를 연다."""
    import bot.finviz_client as fc
    import bot.yf_meter as ym
    seen: list = []
    monkeypatch.setattr(fc, "_compute_highlow_from_body",
                        lambda *a, **k: seen.append(getattr(ym._TLS, "scope", None)) or {})
    monkeypatch.setattr(fc, "_compute_movers_from_body",
                        lambda *a, **k: seen.append(getattr(ym._TLS, "scope", None)) or {})
    fc._compute_highlow_from([], {}, "x.json", "s", "HK")
    fc._compute_movers_from([], {}, "y.json", "s", "TW")
    assert seen == ["HK", "TW"]
    assert getattr(ym._TLS, "scope", None) is None
