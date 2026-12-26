"""부동산(주간·월간)·청약 브리프도 Claude 구독 먼저, 못 쓰면 Gemini(사용자 2026-12-26 "1번 2번 같이 시작")."""
import ast
import json
from pathlib import Path

import pytest

from bot import brief_ai, claude_sub, dashboard, feed_health
import bot.screener as scr

ROOT = Path(__file__).resolve().parents[1]
JOBS = {"realestate_brief": "realestate-byte", "realestate_monthly": "realestate-byte-monthly", "cheongyak_brief": "cheongyak-byte"}
RE = "🏠 총평\n" + "가" * 500 + "\n🎯 결론"
ANN = [{"pblanc_no": "1", "name": "래미안 원", "notice_date": "2026-12-26"}, {"pblanc_no": "2", "name": "힐스테이트 투", "notice_date": "2026-12-26"}]
CH = "신규 2건\n**래미안 원** 100세대\n힐스테이트투 200세대\n본 피드는 청약홈 공공데이터 관찰 (교육·정보 목적), 청약 권유 아님"


@pytest.fixture
def ai(monkeypatch):
    log = {"claude": [], "gemini": [], "reply": RE}
    monkeypatch.setattr(claude_sub, "ready", lambda: True)
    monkeypatch.setattr(claude_sub, "ask", lambda p, **k: (log["claude"].append(k), (log["reply"], "" if log["reply"] else "한도", "sonnet"))[1])
    monkeypatch.setattr(scr, "_call_pro", lambda key, p, enable_grounding=False, **k: (log["gemini"].append((enable_grounding, k)), ("G", 100, 50))[1])
    monkeypatch.setattr(dashboard, "regenerate_realestate_index", lambda: None)
    monkeypatch.setattr(feed_health, "mark", lambda *_a: None)
    return log


def _run(job, monkeypatch, tmp_path):
    from bot import cheongyak_brief as c, cheongyak_client as cc, realestate_brief as r, realestate_client as rc, realestate_monthly as m, rone_client
    import bot.realestate_infographic as ri
    bills = []
    for mod in (r, c):
        monkeypatch.setattr(mod, "_ARCHIVE_DIR", str(tmp_path))
        monkeypatch.setattr(mod, "_log_usage", lambda *a: bills.append(a))
        monkeypatch.setattr(mod, "_effective_key", lambda: "k")
    monkeypatch.setattr(m, "_effective_key", lambda: "k")
    if job == "realestate_brief":
        monkeypatch.setattr(rc, "realestate_key_ready", lambda: True)
        monkeypatch.setattr(rc, "collect_realestate_data", lambda: {"ymd": "202612", "regions": [1]})
        monkeypatch.setattr(rone_client, "rone_key_ready", lambda: False)
        monkeypatch.setattr(r, "build_summary", lambda d: "S")
        monkeypatch.setattr(ri, "render_infographic", lambda *a: None)
        out = r.generate()
    elif job == "realestate_monthly":
        monkeypatch.setattr(m, "_this_month_briefs", lambda: [{"date": "2026-12-25", "body": "B"}])
        out = m.generate()
    else:
        monkeypatch.setattr(cc, "cheongyak_key_ready", lambda: True)
        monkeypatch.setattr(cc, "recent_announcements", lambda **k: ANN)
        monkeypatch.setattr(cc, "recent_competition_enriched", lambda **k: [])
        monkeypatch.setattr(c, "_load_seen", lambda: (set(), True))
        monkeypatch.setattr(c, "_save_seen", lambda s: None)
        monkeypatch.setattr(c, "_within_recent", lambda *a: True)
        out = c.generate()
    return out, json.loads(next(tmp_path.rglob("*.json")).read_text("utf-8")), bills


@pytest.mark.parametrize("job", JOBS)
def test_claude_writes_for_free_and_the_record_says_so(job, ai, monkeypatch, tmp_path):
    ai["reply"] = CH if job == "cheongyak_brief" else RE
    out, rec, bills = _run(job, monkeypatch, tmp_path)
    assert out[1] == 0 and rec["cost_krw"] == 0 and rec["engine"] == "Claude Sonnet" and not bills and not ai["gemini"]
    assert ai["claude"][0]["search"] is (job != "cheongyak_brief")


@pytest.mark.parametrize("job", JOBS)
def test_gemini_takes_over_with_the_same_settings(job, ai, monkeypatch, tmp_path):
    ai["reply"] = ""
    out, rec, bills = _run(job, monkeypatch, tmp_path)
    assert out[1] > 0 and rec["engine"] == "Gemini Pro" and bills[0][:2] == (100, 50)
    assert ai["gemini"] == [(job != "cheongyak_brief", {"thinking_budget": scr.REALESTATE_PRO_THINKING})]


def test_a_missing_listing_is_not_published(ai, monkeypatch, tmp_path):
    """이미 본 공고는 다시 안 나온다 — 하나라도 빠진 답이면 Gemini 로 다시 받는다."""
    ai["reply"] = CH.replace("힐스테이트투 200세대\n", "")
    assert _run("cheongyak_brief", monkeypatch, tmp_path)[1]["engine"] == "Gemini Pro"


@pytest.mark.parametrize("job,unit", JOBS.items())
def test_wiring(job, unit):
    names = [getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(ast.parse((ROOT / f"bot/{job}.py").read_text("utf-8"))) if isinstance(n, ast.Call)]
    assert "_call_pro" not in names and names.count("write") >= 1
    t = (ROOT / f"deploy/{unit}.service").read_text("utf-8")
    assert int(t.split("TimeoutStartSec=")[1].split()[0]) >= brief_ai.WAIT_SEC + brief_ai.CLAUDE_SEC + 300


def test_the_page_names_the_engine():
    r = {"ts": "2026-12-25T09:00:00+09:00", "date": "2026-12-25", "_date": "2026-12-25", "_filename": "a.json", "kind": "weekly", "body": "본문", "cost_krw": 0, "engine": "Claude Sonnet"}
    assert "₩0.0 · Claude Sonnet" in dashboard._render_realestate_page([r])
    assert "Claude" not in dashboard._render_realestate_page([{k: v for k, v in r.items() if k != "engine"}]).split("<details class=\"day")[-1]
