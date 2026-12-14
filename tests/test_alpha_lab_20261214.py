"""Alpha-lab 적용분(사용자 2026-12-14) — 빈 교훈 거르기 · PM 성적표 블록 · 워크포워드 · 페이지.

픽스처는 제품 쓰기 경로(`store_decision` → `batch_update_with_outcomes`)로 심는다(#155).
"""
from __future__ import annotations

import ast
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from tradingagents.agents.utils.memory import (
    AUTO_RESOLVED_REFLECTION, TradingMemoryLog, is_auto_reflection,
)
import bot.alpha_playbook as ap

ROOT = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 12, 1)


def _log(tmp_path, rows):
    """rows = [(date, ticker, rating, alpha_fraction, reflection)] — 전부 해소된 기록."""
    mem = TradingMemoryLog({"memory_log_path": str(tmp_path / "mem.md")})
    for d, t, r, _a, _ref in rows:
        mem.store_decision(t, d, f"Final rating: {r}")
    mem.batch_update_with_outcomes([
        {"ticker": t, "trade_date": d, "raw_return": a, "alpha_return": a,
         "holding_days": 5, "reflection": ref} for d, t, r, a, ref in rows])
    return mem


def _days(n):
    return (AS_OF - timedelta(days=n)).isoformat()


# ── ① 빈 교훈 거르기 ──────────────────────────────────────────────────────────

def test_auto_reflection_is_recognised_including_old_variants():
    assert is_auto_reflection(AUTO_RESOLVED_REFLECTION)
    assert is_auto_reflection("  (자동 해소 — 옛 문구)")
    assert not is_auto_reflection("Momentum faded after earnings.")
    assert not is_auto_reflection("") and not is_auto_reflection(None)


def test_auto_resolve_writes_the_single_source_constant():
    import bot.auto_resolve as ar
    assert ar._AUTO_RESOLVED_REFLECTION == AUTO_RESOLVED_REFLECTION


def test_cross_lessons_skip_placeholders_and_reach_real_ones(tmp_path):
    rows = [(_days(40), "MSFT", "Buy", 0.03, "Real lesson: guidance mattered."),
            (_days(30), "NVDA", "Buy", 0.01, AUTO_RESOLVED_REFLECTION),
            (_days(20), "AMD", "Sell", -0.02, AUTO_RESOLVED_REFLECTION),
            (_days(10), "TSLA", "Buy", -0.05, AUTO_RESOLVED_REFLECTION)]
    ctx = _log(tmp_path, rows).get_past_context("AAPL", n_cross=3)
    assert "자동 해소" not in ctx
    # 고정 문구 셋을 건너뛰고 더 오래된 실제 교훈에 닿는다(옛 판은 최근 3건 = 고정 문구 셋)
    assert "Real lesson: guidance mattered." in ctx
    assert "NVDA" not in ctx and "TSLA" not in ctx


def test_same_ticker_keeps_numbers_but_drops_placeholder_text(tmp_path):
    rows = [(_days(20), "AAPL", "Buy", 0.04, AUTO_RESOLVED_REFLECTION)]
    ctx = _log(tmp_path, rows).get_past_context("AAPL")
    assert "AAPL" in ctx and "+4.0%" in ctx          # 수익률 숫자는 남는다
    assert "REFLECTION" not in ctx and "자동 해소" not in ctx


# ── ② PM 성적표 블록 ──────────────────────────────────────────────────────────

def _many(n, *, rating="Buy", alpha=0.05, start=20, ticker="T"):
    return [(_days(start + i % 60), f"{ticker}{i}", rating, alpha, "x") for i in range(n)]


def test_small_sample_gives_no_rate_and_says_so(tmp_path):
    mem = _log(tmp_path, _many(5))
    blk = ap.pm_block(mem.load_entries(), "AAPL", AS_OF)
    assert "insufficient sample (5 graded < 30)" in blk
    assert "hit rate" not in blk


def test_enough_sample_gives_rate_and_cites_misses(tmp_path):
    rows = _many(24) + _many(8, alpha=-0.05, ticker="M")
    mem = _log(tmp_path, rows)
    blk = ap.pm_block(mem.load_entries(), "AAPL", AS_OF)
    assert "US buy: hit 24 / miss 8 (hit rate 75%" in blk
    assert re.search(r"recent misses: M\d+ \d{4}-\d{2}-\d{2} alpha -5\.0%p", blk)


def test_records_inside_settle_window_are_not_counted(tmp_path):
    """미래정보 차단 — 기준일 SETTLE_DAYS 안쪽 기록은 기준일에 채점이 끝났을 수 없다."""
    rows = _many(30) + [(_days(ap.SETTLE_DAYS - 1), "LATE", "Buy", -0.09, "x")]
    blk = ap.pm_block(_log(tmp_path, rows).load_entries(), "AAPL", AS_OF)
    assert "hit 30 / miss 0" in blk and "LATE" not in blk


def test_market_bucket_is_the_tickers_market(tmp_path):
    rows = _many(30, ticker="K") + [(_days(25), "005930.KS", "Buy", 0.05, "x")]
    blk = ap.pm_block(_log(tmp_path, rows).load_entries(), "000660.KS", AS_OF)
    assert "- KR buy: insufficient sample (1 graded" in blk
    assert "- all markets buy: hit 31 / miss 0" in blk


def test_no_records_no_block(tmp_path):
    assert ap.pm_block([], "AAPL", AS_OF) == ""


def test_propagate_appends_block_to_pm_context():
    """배선 — _run_graph(propagate 본체)가 pm_block 을 불러 past_context 에 잇는다(그래프 실행은 무겁다)."""
    src = (ROOT / "TradingAgents/tradingagents/graph/trading_graph.py").read_text()
    fn = next(n for n in ast.walk(ast.parse(src))
              if isinstance(n, ast.FunctionDef) and n.name == "_run_graph")
    body = ast.get_source_segment(src, fn)
    i_ctx = body.index("get_past_context(")
    i_blk = body.index("pm_block(")
    i_state = body.index("create_initial_state(")
    assert i_ctx < i_blk < i_state
    assert "past_context = f\"{past_context}\\n\\n{_block}\"" in body


# ── ③ 워크포워드 ─────────────────────────────────────────────────────────────

def test_walk_forward_train_window_never_sees_the_test_month(tmp_path):
    rows = [("2026-09-05", f"A{i}", "Buy", 0.05, "x") for i in range(30)]
    rows += [("2026-10-03", f"B{i}", "Buy", -0.05, "x") for i in range(6)]
    wf = ap.walk_forward(_log(tmp_path, rows).load_entries(), date(2026, 12, 14))
    octo = next(w for w in wf if w["month"] == "2026-10")
    assert (octo["train_n"], octo["train_rate"]) == (30, 1.0)      # 10월 기록은 학습에 없다
    assert (octo["test_n"], octo["test_rate"]) == (6, 0.0)
    assert octo["qualified"]
    assert all(w["month"] != "2026-12" for w in wf)                 # 아직 채점 중인 달은 빠진다


def test_walk_forward_verdict_undecided_without_enough_sample():
    kind, line = ap.wf_verdict([{"month": "2026-10", "train_n": 4, "train_rate": .5,
                                 "test_n": 2, "test_rate": 1.0, "qualified": False}])
    assert kind == "undecided" and "4건" in line


def test_walk_forward_verdict_compares_with_coinflip_baseline():
    wf = [{"month": "m", "train_n": 40, "train_rate": .8, "test_n": 10, "test_rate": .8,
           "qualified": True}]
    kind, line = ap.wf_verdict(wf)
    assert kind == "ok" and line.startswith("✅") and "오차 0.0%" in line
    wf[0]["train_rate"] = .2
    assert ap.wf_verdict(wf)[1].startswith("ℹ️")


# ── ④ 페이지 ─────────────────────────────────────────────────────────────────

def test_page_classes_are_all_defined(tmp_path):
    mem = _log(tmp_path, _many(32) + [(_days(20), "X", "Buy", 0.01, AUTO_RESOLVED_REFLECTION)])
    html = ap.render_page(mem.load_entries(), AS_OF, "gen")
    used = set()
    for cl in re.findall(r"class=['\"]?([\w\s-]+)", html):
        used |= set(cl.split())
    css = re.sub(r"/\*.*?\*/", "", "".join(re.findall(r"<style>(.*?)</style>", html, re.S)), flags=re.S)
    undefined = {c for c in used if not re.search(r"\." + re.escape(c) + r"(?![\w-])", css)}
    assert not undefined, undefined
    assert "<title>Alpha-lab</title>" in html and 'href="market.html"' in html
    assert "⚠" not in html                       # 고정 문구가 page_health 경보가 되지 않게(#470)
    assert "그중 자동 채점 고정 문구(PM 에게 안 보냄)</td><td>1<" in html


def test_regenerate_writes_only_when_content_changes(tmp_path, monkeypatch):
    import bot.dashboard as d
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    assert ap.regenerate(entries=[]) is True
    assert (tmp_path / "alpha_lab.html").exists()
    assert ap.regenerate(entries=[]) is False


def test_hub_nav_links_alpha_lab():
    from bot.dashboard import _render_market_page
    nav = _render_market_page({})
    nav = nav[nav.index('<div class="nav">'):]
    nav = nav[:nav.index("</div>")]
    hrefs = re.findall(r'href="([^"]+)"', nav)
    assert hrefs.index("alpha_lab.html") == hrefs.index("index.html") + 1


def test_regenerate_index_also_regenerates_alpha_lab(tmp_path, monkeypatch):
    import bot.dashboard as d
    calls = []
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(ap, "regenerate", lambda **kw: calls.append(1) or True)
    d.regenerate_index()
    assert calls == [1]


def test_bare_six_digit_code_is_korea_not_us(tmp_path):
    rows = [(_days(20), "005930", "Buy", 0.05, "x")]
    g = ap.graded(_log(tmp_path, rows).load_entries())
    assert g[0]["market"] == "KR"
