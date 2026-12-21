"""GICS 채택 → 스크리너 도메인 자동 반영 (사용자 2026-12-21).

배경: '채택' 이 결정 기록뿐이라 모듈을 사람이 써야 했고, 아무도 알리지 않아
9건이 '🛠 채택 결정 — 모듈 추가 대기' 로 남았다. 사용자 "내가 클릭해서 채택을
하면 그것이 반영되고 대시보드로 반영되었다고 바뀌게 만들어줘".
"""
import io
import json
import time

import pytest

import bot.gics_build as gb
import bot.gics_decisions as gd
import bot.screener_themes as st
from bot import dashboard as d


def _theme(domain="배양육 (Cultivated Meat)"):
    return {"domain": domain, "layer": "AD_HOC", "horizon": "12-24 months",
            "aliases": ["cultivated meat", "배양육"],
            "binding_layer_taxonomy": ["세포주 (Upside Foods)", "배양기 (Sartorius SRT.DE)",
                                       "성장인자 (Merck MRK)"],
            "catalyst_types": ["FDA 승인", "원가 $/kg", "배양기 capa", "규제 EU", "투자 라운드"],
            "regional_concentration": {"세포주": "US", "배양기": "DE (SRT.DE)",
                                       "성장인자": "US (MRK)"}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """결정·상태·생성 디렉터리를 tmp 로 · 레지스트리 생성분을 매 테스트 비운다."""
    monkeypatch.setattr(gd, "_path", lambda: tmp_path / "gics_decisions.json")
    monkeypatch.setattr(gb, "_status_path", lambda: tmp_path / "gics_build_status.json")
    monkeypatch.setattr(gb, "gen_dir", lambda: tmp_path / "gen")
    monkeypatch.setattr(st, "_gen_dir", lambda: tmp_path / "gen")
    monkeypatch.setattr(gb, "candidate_info", lambda slug: _info.get(slug, {}))
    st.refresh_generated(force=True)
    yield tmp_path
    monkeypatch.undo()
    st.refresh_generated(force=True)


_info = {"zz_cultivated_meat": {"name": "Cultivated Meat & Seafood", "korean_name": "배양육",
                                "suggested_layer": "L1_TREND"}}


def _stub_freetext(monkeypatch, ret):
    import bot.screener_freetext as sf
    calls = []

    def fake(text):
        calls.append(text)
        return ret(text) if callable(ret) else ret
    monkeypatch.setattr(sf, "resolve_freetext", fake)
    return calls


class TestRegistry:
    def test_generated_json_registers_and_other_process_write_is_seen(self, env):
        assert "zz_gen_a" not in {x["slug"] for x in st.list_domains()}
        (env / "gen").mkdir()
        (env / "gen" / "zz_gen_a.json").write_text(json.dumps(_theme()), encoding="utf-8")
        # 디스커버리가 이미 끝난 뒤 다른 프로세스가 쓴 파일도 다음 조회에 보인다
        assert "zz_gen_a" in {x["slug"] for x in st.list_domains()}
        assert st.resolve("zz_gen_a")["domain"].startswith("배양육")
        assert "zz_gen_a" in st.generated_slugs()
        (env / "gen" / "zz_gen_a.json").unlink()
        assert "zz_gen_a" not in {x["slug"] for x in st.list_domains()}

    def test_invalid_and_code_slug_collision_skipped(self, env):
        code_slug = st.list_domains()[0]["slug"]
        code_domain = st.resolve(code_slug)["domain"]
        (env / "gen").mkdir()
        (env / "gen" / f"{code_slug}.json").write_text(json.dumps(_theme("X")), encoding="utf-8")
        (env / "gen" / "zz_bad.json").write_text(json.dumps({"domain": "x"}), encoding="utf-8")
        (env / "gen" / "zz_broken.json").write_text("{", encoding="utf-8")
        slugs = {x["slug"] for x in st.list_domains()}
        assert "zz_bad" not in slugs and "zz_broken" not in slugs
        assert st.resolve(code_slug)["domain"] == code_domain   # 코드 모듈이 이긴다
        assert code_slug not in st.generated_slugs()


class TestBuild:
    def test_adopt_builds_domain_with_candidate_layer(self, env, monkeypatch):
        gd.set_decision("zz_cultivated_meat", "adopt", "Cultivated Meat & Seafood")
        calls = _stub_freetext(monkeypatch, (_theme(), None, 62.0, False))
        res = gb.build_pending()
        assert calls == ["Cultivated Meat & Seafood"]
        assert res[0][1]["state"] == "built"
        th = json.loads((env / "gen" / "zz_cultivated_meat.json").read_text(encoding="utf-8"))
        assert th["layer"] == "L1_TREND" and th["generated"]["source"] == "gics_adopt"
        assert "Cultivated Meat & Seafood" in th["aliases"]
        assert "zz_cultivated_meat" in {x["slug"] for x in st.list_domains()}
        assert gb.pending() == []                     # 반영됐으니 다시 안 만든다
        assert "생성" in gb.summary_line(*res[0])

    def test_redirect_to_existing_domain_is_reflected_not_rebuilt(self, env, monkeypatch):
        code_slug = st.list_domains()[0]["slug"]
        gd.set_decision("zz_dupe", "adopt", "Dupe")
        _stub_freetext(monkeypatch, (None, f"__REDIRECT__:{code_slug}", 0.0, False))
        res = gb.build_pending()
        assert res[0][1] == {**res[0][1], "state": "redirect", "target": code_slug}
        assert not (env / "gen" / "zz_dupe.json").exists()
        assert gb.pending() == []

    def test_failure_records_reason_and_backs_off(self, env, monkeypatch):
        gd.set_decision("zz_fail", "adopt", "Fail")
        _stub_freetext(monkeypatch, (None, "REJECT: 입력 vague", 55.0, False))
        res = gb.build_pending()
        assert res[0][1]["state"] == "failed" and "vague" in res[0][1]["reason"]
        assert gb.pending() == []                                 # 6시간 안엔 안 묻는다
        assert gb.pending(now=time.time() + gb.RETRY_SEC + 1) == [("zz_fail", "Fail")]
        # 지정 요청(대시보드 클릭)은 간격을 무시하고 다시 묻는다
        _stub_freetext(monkeypatch, (_theme(), None, 60.0, False))
        assert gb.build_pending(only="zz_fail")[0][1]["state"] == "built"

    def test_exception_is_failure_not_crash(self, env, monkeypatch):
        gd.set_decision("zz_boom", "adopt")
        def boom(text):
            raise TimeoutError("read timed out")
        import bot.screener_freetext as sf
        monkeypatch.setattr(sf, "resolve_freetext", boom)
        rec = gb.build_one("zz_boom")
        assert rec["state"] == "failed" and "TimeoutError" in rec["reason"]

    def test_non_adopt_and_only_unknown_do_nothing(self, env, monkeypatch):
        gd.set_decision("zz_hold", "hold")
        calls = _stub_freetext(monkeypatch, (_theme(), None, 1.0, False))
        assert gb.build_pending() == [] and gb.build_pending(only="zz_hold") == []
        assert calls == []


def _run(slug, name="Cultivated Meat & Seafood"):
    return {"ts": "2026-12-05T09:00", "cost_krw": 55, "report": {
        "window_start": "2026-09-04", "window_end": "2026-12-05", "summary": "s",
        "official_gics_changes": [],
        "emerging_trends": [{"name": name, "korean_name": "배양육", "suggested_slug": slug,
                             "suggested_layer": "L1_TREND", "key_tickers": ["AAA"],
                             "estimated_market_cap_usd_billion": 9, "rationale": "r"}]}}


class TestPage:
    def test_adopt_then_built_flips_to_reflected(self, env, monkeypatch):
        gd.set_decision("zz_cultivated_meat", "adopt")
        html = d._render_gics_candidates_page([_run("zz_cultivated_meat")])
        assert "도메인 자동 생성 대기" in html
        _stub_freetext(monkeypatch, (_theme(), None, 62.0, False))
        gb.build_pending()
        html = d._render_gics_candidates_page([_run("zz_cultivated_meat")])
        assert "<b>Cultivated Meat &amp; Seafood</b>" not in html      # 카드는 빠지고
        assert "반영돼 목록에서 뺀 후보 1건" in html                     # 반영 사실은 남는다

    def test_failed_shows_reason_and_next_try(self, env, monkeypatch):
        gd.set_decision("zz_cultivated_meat", "adopt")
        _stub_freetext(monkeypatch, (None, "Phase 0 Pro 호출 실패: 429", 0.0, False))
        gb.build_pending()
        html = d._render_gics_candidates_page([_run("zz_cultivated_meat")])
        assert "도메인 생성 실패: Phase 0 Pro 호출 실패: 429" in html
        assert "다음 자동 시도" in html
        assert 'data-slug="zz_cultivated_meat" data-dec="adopt"' not in html  # 이미 채택

    def test_redirect_names_target_domain(self, env, monkeypatch):
        code_slug = st.list_domains()[0]["slug"]
        gd.set_decision("zz_dupe", "adopt")
        _stub_freetext(monkeypatch, (None, f"__REDIRECT__:{code_slug}", 0.0, False))
        gb.build_pending()
        html = d._render_gics_candidates_page([_run("zz_dupe", "Dupe")])
        assert "<b>Dupe</b>" not in html and "반영돼 목록에서 뺀 후보 1건" in html

    def test_stale_building_falls_back_to_waiting(self, env):
        gd.set_decision("zz_cultivated_meat", "adopt")
        gb._set_status("zz_cultivated_meat", {"state": "building"})
        assert "도메인 생성 중" in d._render_gics_candidates_page([_run("zz_cultivated_meat")])
        st_ = gb.load_status()
        st_["zz_cultivated_meat"]["at"] = time.time() - 3600       # 프로세스가 죽은 채 남음
        gb._save_status(st_)
        assert "도메인 자동 생성 대기" in d._render_gics_candidates_page([_run("zz_cultivated_meat")])


class _FakeHandler:
    def __init__(self, body):
        raw = json.dumps(body).encode()
        self.headers = {"Content-Length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.out = None

    def _json_ok(self, obj):
        self.out = obj


class TestWiring:
    def test_adopt_click_queues_bot_build(self, env, monkeypatch):
        import bot.dashboard_requests as dr
        from bot.dashboard_server import DashboardHandler
        subs = []
        monkeypatch.setattr(dr, "submit", lambda k, q: subs.append((k, q)) or {"ok": True})
        monkeypatch.setattr(d, "regenerate_gics_candidates_index", lambda: True)
        for dec in ("hold", "adopt"):
            h = _FakeHandler({"slug": "zz_cultivated_meat", "decision": dec})
            DashboardHandler._handle_gics_decision_post(h)
        assert subs == [("gics_build", "zz_cultivated_meat")]          # 채택만
        assert h.out["build_queued"] is True

    def test_spool_accepts_gics_build(self, tmp_path, monkeypatch):
        import bot.dashboard_requests as dr
        monkeypatch.setattr(dr, "SPOOL_DIR", tmp_path)
        assert dr.submit("gics_build", "zz_x")["ok"] is True
        assert dr.submit("gics_build", "")["ok"] is False
        assert [r["kind"] for r in dr.take_all()] == ["gics_build"]

    def test_bot_poller_and_periodic_wired(self, monkeypatch):
        pytest.importorskip("telegram")
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
        import ast
        import inspect
        import bot.telegram_bot as tb
        src = inspect.getsource(tb._periodic_dashboard_requests)
        assert 'kind == "gics_build"' in src and "_gics_build_and_report" in src
        tree = ast.parse(inspect.getsource(tb))
        called = {n.func.id for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert "_periodic_gics_build" in called

    def test_report_regenerates_pages_and_posts(self, env, monkeypatch):
        pytest.importorskip("telegram")
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
        import asyncio
        import bot.telegram_bot as tb
        regen = []
        monkeypatch.setattr(d, "regenerate_gics_candidates_index", lambda: regen.append("g") or True)
        monkeypatch.setattr(d, "regenerate_screener_index", lambda: regen.append("s"))
        gd.set_decision("zz_cultivated_meat", "adopt")
        _stub_freetext(monkeypatch, (_theme(), None, 62.0, False))
        sent = []

        class _Bot:
            async def send_message(self, **kw):
                sent.append(kw["text"])
        res = asyncio.run(tb._gics_build_and_report(_Bot(), 1))
        assert res and regen == ["g", "s"] and "zz_cultivated_meat" in sent[0]
        sent.clear(); regen.clear()
        assert asyncio.run(tb._gics_build_and_report(_Bot(), 1)) == []   # 할 게 없으면 조용
        assert sent == [] and regen == []


class TestDashboardRequestFailureIsSpoken:
    """2026-12-21 VM: /screener_electrical_equipment 가 7초 만에 예외로 끝났는데
    패널은 '실행 시작 · ~3-5분' 그대로였고 채널은 조용했다 — 무엇이 터졌는지 말한다."""

    def test_exception_reaches_panel_and_channel(self, monkeypatch):
        pytest.importorskip("telegram")
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
        import asyncio
        import bot.dashboard_requests as dr
        import bot.telegram_bot as tb
        req = {"kind": "command", "query": "/screener_zz_x", "id": "ab" * 8}
        batches = [[req]]
        monkeypatch.setattr(dr, "take_all", lambda: batches.pop() if batches else [])
        results = {}
        monkeypatch.setattr(dr, "write_result", lambda i, p: results.__setitem__(i, p))
        monkeypatch.setattr(tb, "CHANNEL_CHAT_IDS", {123})

        async def boom(send, q):
            raise KeyError("theme_missing")
        monkeypatch.setattr(tb, "_resolve_screener_target", boom)
        sleeps = []

        async def fake_sleep(sec):
            sleeps.append(sec)
            if len(sleeps) > 2:
                raise asyncio.CancelledError
        monkeypatch.setattr(tb.asyncio, "sleep", fake_sleep)
        sent = []

        class _Bot:
            async def send_message(self, **kw):
                sent.append(kw["text"])

        class _App:
            bot = _Bot()
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(tb._periodic_dashboard_requests(_App()))
        assert "KeyError" in results[req["id"]]["lines"][0]
        assert any("대시보드 요청 실패" in t and "KeyError" in t for t in sent)
