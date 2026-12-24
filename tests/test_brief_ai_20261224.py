"""브리프 다섯 작업 — Claude 구독 먼저, 못 쓰면 Gemini(사용자 2026-12-24)."""
import ast
import json
from datetime import date
from pathlib import Path

import pytest

from bot import brief_ai, claude_sub
import bot.screener as scr

ROOT = Path(__file__).resolve().parents[1]
JOBS = ("supply_chain_tracker", "daily_kr_flow", "us_market_daily", "daily_kr_weekly", "us_market_weekly")
LONG = "📊 총평\n" + "가" * 500 + "\n🎯 결론"


@pytest.fixture
def ai(monkeypatch):
    """(기록, Claude 답 설정) — Gemini 는 늘 'G' 를 준다."""
    log = {"claude": [], "gemini": [], "reply": (LONG, "", "sonnet")}
    monkeypatch.setattr(claude_sub, "ready", lambda: True)

    def ask(prompt, **kw):
        log["claude"].append((prompt, kw))
        r = log["reply"]
        if isinstance(r, Exception):
            raise r
        return r

    def pro(key, prompt, enable_grounding=False, **kw):
        log["gemini"].append((key, prompt, enable_grounding, kw))
        return "G", 100, 50
    monkeypatch.setattr(claude_sub, "ask", ask)
    monkeypatch.setattr(scr, "_call_pro", pro)
    return log


def _w(**kw):
    return brief_ai.write("P", **{"api_key": "k", "ok": brief_ai.has_heads("📊", "🎯"), "label": "t", **kw})


def test_claude_first_costs_nothing(ai):
    assert _w() == (LONG, 0, 0, "Claude Sonnet")
    assert not ai["gemini"] and ai["claude"][0][1]["search"] is True


@pytest.mark.parametrize("reply", [("", "한도 초과", ""), ("짧은 글", "", "sonnet"), ("🎯" + "가" * 900, "", "sonnet"), RuntimeError("x")])
def test_falls_back_to_gemini_with_reason(ai, caplog, reply):
    ai["reply"] = reply
    with caplog.at_level("WARNING"):
        assert _w(thinking_budget=512) == ("G", 100, 50, brief_ai.GEMINI)
    assert ai["gemini"] == [("k", "P", True, {"thinking_budget": 512})]
    assert "Claude 대신 Gemini" in caplog.text


def test_not_ready_goes_straight_to_gemini(ai, monkeypatch):
    monkeypatch.setattr(claude_sub, "ready", lambda: False)
    assert _w()[3] == brief_ai.GEMINI and not ai["claude"]


def test_busy_claude_goes_to_gemini(ai, monkeypatch):
    monkeypatch.setattr(brief_ai, "WAIT_SEC", 0)
    with brief_ai._turn(0) as mine:
        assert mine is True
        assert _w()[3] == brief_ai.GEMINI and not ai["claude"]
    assert _w()[3] == "Claude Sonnet"                                # 풀리면 다시 Claude


def test_a_note_before_the_first_heading_is_not_published(ai):
    """Sonnet 이 본문 앞에 '발행 전 확인 필요' 메모를 붙였다(2026-12-24 실호출) — 텔레그램으로 그대로 나갈 글이다. 제목 한 줄은 된다."""
    ai["reply"] = ("⚠️ **발행 전 확인 필요:** " + "브리프 수치가 보도와 다릅니다. " * 10 + "\n\n" + LONG, "", "sonnet")
    assert _w()[3] == brief_ai.GEMINI
    ai["reply"] = ("2026.12.24(목) 한국 증시 데일리 브리프\n\n" + LONG, "", "sonnet")
    assert _w()[3] == "Claude Sonnet"


@pytest.mark.parametrize("answer", [{"result": LONG}, {"result": "You've hit your Sonnet limit", "is_error": True, "api_error_status": 429}])
def test_briefs_call_sonnet_once_and_never_opus(monkeypatch, tmp_path, answer):
    """실제 명령줄까지 — 요약은 Sonnet, 막히면 Opus 를 부르지 않고 바로 Gemini."""
    import sys
    exe, seen = tmp_path / "claude", tmp_path / "models"
    exe.write_text(f"""#!{sys.executable}
import sys
open({str(seen)!r}, "a").write(sys.argv[sys.argv.index("--model") + 1] + "\\n")
print({json.dumps(answer)!r})
""", encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setattr(claude_sub, "binary", lambda: str(exe))
    monkeypatch.setattr(claude_sub, "token", lambda: "tok-" + "x" * 30)
    monkeypatch.setattr(scr, "_call_pro", lambda *a, **k: ("G", 100, 50))
    assert _w()[3] == (brief_ai.GEMINI if answer.get("is_error") else "Claude Sonnet")
    assert seen.read_text().split() == ["sonnet"]


def test_sources_tail_is_removed_but_body_is_kept():
    assert brief_ai.trim("본문\n\nSources:\n- [a](http://a)") == "본문"
    assert brief_ai.trim("본문\n\n**Sources:**\n- [a](http://a)") == "본문"
    assert brief_ai.trim("Sources say\n- 항목") == "Sources say\n- 항목"


@pytest.mark.parametrize("job", JOBS)
def test_every_job_uses_the_shared_path(job):
    """Gemini 를 직접 부르는 옛 줄이 남으면 그 브리프만 요금이 계속 나간다."""
    names = [n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
             for n in ast.walk(ast.parse((ROOT / f"bot/{job}.py").read_text())) if isinstance(n, ast.Call)]
    assert "_call_pro" not in names and names.count("write") >= 1


def test_unit_time_limits_cover_the_worst_path():
    """차례 대기 + Claude 상한 + Gemini 두 번(5분 여유)보다 짧으면 systemd 가 Gemini 로 넘어가기 전에 죽인다."""
    need = brief_ai.WAIT_SEC + brief_ai.CLAUDE_SEC + 300
    for u in ("supply-chain-tracker", "daily-byte", "us-market-daily", "daily-byte-weekly", "daily-byte-weekly-us"):
        t = (ROOT / f"deploy/{u}.service").read_text()
        assert int(t.split("TimeoutStartSec=")[1].split()[0]) >= need, u


def _weekly(monkeypatch, tmp_path, kr):
    from bot import daily_kr_flow as k, daily_kr_weekly as w, us_market_daily as u, us_market_weekly as uw, dashboard
    monkeypatch.setattr(dashboard, "regenerate_daily_byte_index", lambda: None)
    logged = []
    m, logfn = (w, "_log_daily_byte_usage") if kr else (uw, "_log_usage")
    monkeypatch.setattr(m, logfn, lambda *a: logged.append(a))
    monkeypatch.setattr(m, "_effective_key", lambda: "k")
    monkeypatch.setattr(m, "_load_week_briefs", lambda: [{"date": "2026-12-21", "body": "B"}])
    monkeypatch.setattr(k, "_DAILY_BYTE_ARCHIVE_DIR", str(tmp_path))
    monkeypatch.setattr(u, "_ARCHIVE_DIR", str(tmp_path))
    monkeypatch.setattr(uw, "_ARCHIVE_DIR", str(tmp_path))
    out = m.generate()
    rec = json.loads(next(tmp_path.rglob("*weekly.json")).read_text())
    return out, rec, logged


@pytest.mark.parametrize("kr", [True, False])
def test_weekly_records_engine_and_no_charge(ai, monkeypatch, tmp_path, kr):
    (_, cost), rec, logged = _weekly(monkeypatch, tmp_path, kr)
    assert cost == 0 and rec["cost_krw"] == 0 and rec["engine"] == "Claude Sonnet" and not logged


@pytest.mark.parametrize("kr", [True, False])
def test_weekly_on_gemini_is_charged(ai, monkeypatch, tmp_path, kr):
    ai["reply"] = ("", "한도", "")
    (_, cost), rec, logged = _weekly(monkeypatch, tmp_path, kr)
    assert cost > 0 and rec["engine"] == "Gemini Pro" and logged[0][:2] == (100, 50)


def test_supply_chain_on_claude(ai, monkeypatch, tmp_path):
    from bot import daily_kr_flow as k, dashboard as dash, supply_chain_tracker as sc, us_market_daily as u
    T = date(2026, 12, 23)
    good = {"events": [{"date": "2026-12-22", "bucket": sc.BUCKETS[0]["key"], "type": "규제", "title": "제목", "summary": "s"}],
            "cliffs": [], "watching": ""}
    ai["reply"] = (json.dumps(good, ensure_ascii=False), "", "sonnet")
    logged = []
    monkeypatch.setattr(dash, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(dash, "regenerate_daily_byte_index", lambda: None)
    monkeypatch.setattr(u, "_ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setattr(u, "_log_usage", lambda *a: logged.append(a))
    monkeypatch.setattr(k, "_effective_key", lambda: "k")
    monkeypatch.setattr(sc, "today_kst", lambda: T)
    monkeypatch.setattr(sc, "save_store", lambda s: None)
    monkeypatch.setattr(sc, "load_store", lambda: {"events": [], "cliffs": [], "watching": ""})
    text, cost = sc.generate()
    rec = json.loads(next((tmp_path / "arch").rglob("*_supply_chain.json")).read_text())
    assert cost == 0 and rec["engine"] == "Claude Sonnet" and "새 기록 1건" in text and not logged
    html = sc.render_page({"events": [], "cliffs": [], "watching": ""}, T, runs=[rec])
    assert "마지막 수집: Claude Sonnet" in html
    ai["reply"] = ("JSON 이 아닌 글", "", "sonnet")                    # 형식이 깨지면 Gemini
    sc.generate()
    assert ai["gemini"][0][3] == {"thinking_budget": sc.THINKING_BUDGET}


def test_daily_byte_card_names_the_engine(tmp_path, monkeypatch):
    from bot import dashboard as dash
    r = {"ts": "2026-12-23T19:00:00+09:00", "date": "2026-12-23", "_date": "2026-12-23", "_filename": "a.json",
         "kind": "daily", "body": "본문", "cost_krw": 0, "elapsed_sec": 60, "engine": "Claude Sonnet"}
    assert "₩0.0 · Claude Sonnet · 60s" in dash._render_daily_byte_page([r])
    assert "₩0.0 · 60s" in dash._render_daily_byte_page([{k: v for k, v in r.items() if k != "engine"}])
