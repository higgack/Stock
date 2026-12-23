"""전체 리뷰(2026-12-23) — 시간대·비용 버킷·이벤트 루프 차단 회귀.

Rule applies to all analyses going forward / US+KR+JP 적용.
"""
from __future__ import annotations

import ast
import asyncio
import datetime as _dt
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

# ── ① 서버 로컬 시각(naive now/today/fromtimestamp) 래칫 ─────────────────────────────
# VM 로컬은 UTC 라 naive 시각은 KST 09시 전까지 하루 늦다(규칙 10a). 기존 자리는 시장·용도별로
# 판단이 갈려(미국 원천은 UTC 날짜가 오히려 맞다) 한꺼번에 바꾸지 않고 동결한다 — 새 자리는
# 명시 시간대를 쓰게 막고, 줄어들면 이 표도 같이 줄인다. 이름 열거가 아니라 bot/·trade/ 전수(#24).
_NAIVE_BASELINE = {
    'bot/akshare_client.py': 15,
    'bot/analyzer.py': 1,
    'bot/auto_resolve.py': 8,
    'bot/av_sentiment_client.py': 1,
    'bot/bok_ecos_client.py': 8,
    'bot/chart_data.py': 4,
    'bot/cnyes_client.py': 1,
    'bot/cnyes_consensus.py': 2,
    'bot/daju_watch.py': 1,
    'bot/dart_client.py': 10,
    'bot/dart_detail.py': 1,
    'bot/dart_quarterly.py': 1,
    'bot/earnings_calendar.py': 2,
    'bot/econ_calendar.py': 2,
    'bot/edgar_client.py': 4,
    'bot/edgar_eps.py': 1,
    'bot/edinet_client.py': 5,
    'bot/edinet_xbrl.py': 1,
    'bot/finmind_client.py': 12,
    'bot/finnhub_client.py': 3,
    'bot/fred_client.py': 5,
    'bot/gemini_cache_manager.py': 1,
    'bot/gics_decisions.py': 1,
    'bot/google_news_client.py': 1,
    'bot/hk_consensus_client.py': 2,
    'bot/hkex_connect_client.py': 2,
    'bot/intl_highlow.py': 1,
    'bot/jpx_flow_client.py': 1,
    'bot/kabutan_news.py': 1,
    'bot/kind_ir_client.py': 1,
    'bot/kis_client.py': 2,
    'bot/krx_alert_client.py': 1,
    'bot/macro_cadence.py': 1,
    'bot/macro_snapshot.py': 6,
    'bot/market_favorites.py': 3,
    'bot/market_overview.py': 13,
    'bot/mops_client.py': 4,
    'bot/naver_finance_client.py': 2,
    'bot/naver_marketindex.py': 1,
    'bot/naver_news_client.py': 2,
    'bot/naver_research_client.py': 8,
    'bot/naver_sector_client.py': 1,
    'bot/options_client.py': 2,
    'bot/portfolio_resolve.py': 2,
    'bot/pykrx_client.py': 20,
    'bot/quarterly_series.py': 1,
    'bot/scripts/backlog_format_probe.py': 1,
    'bot/scripts/backlog_format_probe2.py': 1,
    'bot/scripts/backlog_format_probe3.py': 1,
    'bot/scripts/backlog_format_probe4.py': 1,
    'bot/scripts/board_audit.py': 2,
    'bot/scripts/dart_gap_audit.py': 1,
    'bot/scripts/detail_gaps_probe.py': 2,
    'bot/scripts/econ_actual_probe.py': 1,
    'bot/scripts/edinet_probe.py': 1,
    'bot/scripts/fcf_audit.py': 2,
    'bot/scripts/fcf_probe.py': 1,
    'bot/scripts/fin_freshness_probe.py': 1,
    'bot/scripts/kr_flow_trend_probe.py': 3,
    'bot/scripts/macro_staleness_audit.py': 2,
    'bot/scripts/naver_rate_probe.py': 1,
    'bot/seibro_client.py': 4,
    'bot/stock_screener.py': 6,
    'bot/stock_snapshot.py': 1,
    'bot/telegram_bot.py': 2,
    'bot/treasury_yield_client.py': 3,
    'bot/twse_flow_client.py': 2,
    'bot/us_holders_client.py': 1,
    'trade/hs_lookup.py': 1,
    'trade/kg_candidates.py': 1,
    'trade/scripts/catalog_guard.py': 2,
    'trade/scripts/probe_dart_revenue.py': 1,
}


def _naive_counts() -> dict[str, int]:
    out: dict[str, int] = {}
    for p in sorted(list((ROOT / "bot").rglob("*.py")) + list((ROOT / "trade").rglob("*.py"))):
        rel = p.relative_to(ROOT).as_posix()
        if "/tests/" in rel:
            continue
        n = 0
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            f = node.func
            if f.attr not in ("now", "today", "fromtimestamp", "utcnow"):
                continue
            b = f.value
            bn = b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else "")
            if bn not in ("datetime", "date", "_dt", "dt", "_date"):
                continue
            if f.attr == "now" and (node.args or node.keywords):
                continue
            if f.attr == "fromtimestamp" and (len(node.args) > 1 or node.keywords):
                continue
            n += 1
        if n:
            out[rel] = n
    return out


def test_no_new_naive_server_local_time():
    grown = {k: (v, _NAIVE_BASELINE.get(k, 0)) for k, v in _naive_counts().items()
             if v > _NAIVE_BASELINE.get(k, 0)}
    assert not grown, (
        "서버 로컬 시각(naive)을 새로 쓴 파일 — KST 면 timezone(timedelta(hours=9)), 미국·UTC 원천이면 "
        f"timezone.utc 를 명시하세요(규칙 10a): {grown}")


def test_naive_ratchet_sees_a_new_site(tmp_path, monkeypatch):
    """반대 증거 — 가드가 실제로 세는지(#25). 제품 트리에 파일을 만들지 않고 셈 함수만 태운다."""
    src = "import datetime\nx = datetime.datetime.now()\ny = datetime.datetime.now(tz=None)\n"
    t = ast.parse(src)
    calls = [n for n in ast.walk(t) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "now"
             and not (n.args or n.keywords)]
    assert len(calls) == 1
    assert _naive_counts(), "베이스라인이 0 이 되면 이 가드를 래칫이 아니라 전면 금지로 바꿀 것"


# ── ② 모의투자 화면의 체결 시각은 KST ─────────────────────────────────────────────
def test_paper_trade_time_is_kst():
    from bot import dashboard as d
    ts = _dt.datetime(2026, 12, 23, 0, 30, tzinfo=_dt.timezone.utc).timestamp()   # = KST 09:30
    summ = {k: 0.0 for k in ("total_equity_krw", "cash_krw", "positions_value_krw",
                              "unrealized_pnl_krw", "realized_pnl_krw", "total_return_pct",
                              "initial_krw", "starting_krw")}
    html = d._render_paper_page({**summ, "rows": [], "trades": [
        {"ts": ts, "side": "buy", "ticker": "005930.KS", "qty": 1, "price": 1.0}]})
    assert "2026-12-23 09:30" in html
    assert "2026-12-23 00:30" not in html


# ── ③ 비용 버킷: 보조 호출이 '분석' 에 접히지 않는다 ────────────────────────────────
def test_aux_subsystems_get_their_own_cost_bucket(monkeypatch):
    from bot import dashboard as d
    from bot import usage_tracker as ut
    now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).timestamp()
    recs = [{"type": "llm_call", "ts": now, "model": "gemini-2.5-flash", "cost_usd": 1.0,
             "subsystem": s} for s in ut.AUX_COST_SUBSYSTEMS]
    recs.append({"type": "llm_call", "ts": now, "model": "gemini-2.5-pro", "cost_usd": 2.0})
    monkeypatch.setattr(d, "_read_usage_records", lambda *a, **k: recs)
    st = d._compute_stats([])
    by = st["month_cost_by_sub_usd"]
    assert by["보조"] == float(len(ut.AUX_COST_SUBSYSTEMS))
    assert by["분석"] == 2.0


# ── ④ 주기 루프가 동기 재생성·네트워크 작업을 이벤트 루프에서 돌리지 않는다 ─────────
_BLOCKING = {"run_reconcile"}
# 모의투자 장부를 고치는 호출은 일부러 루프에 둔다 — `/paper` 명령도 루프에서 같은 장부를 읽고-고쳐-쓰는데
# 잠금이 없어, 스레드로 옮기면 기록이 유실된다(#344). 그래서 이 가드도 그 둘을 막지 않는다.
_LEDGER_WRITERS = {"regenerate_paper_index"}


def _direct_calls(fn: ast.AsyncFunctionDef) -> list[str]:
    """중첩 def 밖에서 직접 부른 차단성 이름(to_thread 의 인자로 넘긴 것은 호출이 아니다)."""
    out: list[str] = []

    def walk(node):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(ch, ast.Call):
                f = ch.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                if (nm.startswith("regenerate_") and nm not in _LEDGER_WRITERS) or nm in _BLOCKING:
                    out.append(f"{nm}@{ch.lineno}")
            walk(ch)
    walk(fn)
    return out


def test_periodic_loops_do_not_block_event_loop():
    tree = ast.parse((ROOT / "bot" / "telegram_bot.py").read_text(encoding="utf-8"))
    fns = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)}
    for name in ("_periodic_dashboard_refresh", "_periodic_paper_pending"):
        assert name in fns, name
        bad = _direct_calls(fns[name])
        assert not bad, f"{name}: 이벤트 루프에서 직접 부르는 동기 작업 {bad} — asyncio.to_thread 로(실수 #2)"


def test_direct_call_detector_fires():
    """반대 증거(#25) — 직접 호출은 잡고, to_thread 인자·중첩 def 는 놓아준다."""
    t = ast.parse(
        "async def f():\n"
        "    regenerate_x()\n"
        "    await asyncio.to_thread(regenerate_y)\n"
        "    def inner():\n"
        "        regenerate_z()\n"
        "    run_reconcile()\n"
        "    regenerate_paper_index()\n")
    fn = t.body[0]
    got = _direct_calls(fn)
    assert [g.split("@")[0] for g in got] == ["regenerate_x", "run_reconcile"]
