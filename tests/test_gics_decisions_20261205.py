"""분기 GICS 후보 — 대시보드 항목별 채택·거부·보류 (사용자 2026-12-05).

배경: 페이지가 '사용자 검증 후 모듈 add 결정' 이라고만 적고 결정을 받을 수단이
없었다 — 미결정 수(12)가 영영 줄지 않았다. 결정은 slug 단위로 저장하고, 채택은
모듈 생성이 아니라 결정 기록이라는 사실을 화면이 말한다.
"""
import io
import json
import shutil
import subprocess

import pytest

import bot.gics_decisions as gd
from bot import dashboard as d


@pytest.fixture
def store(tmp_path, monkeypatch):
    p = tmp_path / "gics_decisions.json"
    monkeypatch.setattr(gd, "_path", lambda: p)
    return p


def _run(ts, trends):
    return {"ts": ts, "cost_krw": 55, "report": {
        "window_start": "2026-09-04", "window_end": "2026-12-05",
        "summary": "s", "official_gics_changes": [],
        "emerging_trends": trends}}


def _trend(slug, name="X"):
    return {"name": name, "korean_name": "엑스", "suggested_slug": slug,
            "suggested_layer": "L1_TREND", "key_tickers": ["AAA"],
            "estimated_market_cap_usd_billion": 9, "rationale": "r"}


def _stat(html, label):
    i = html.index(label)
    head = html[:i]
    j = head.rindex('<div class="stat-v">') + len('<div class="stat-v">')
    return head[j:head.index("</div>", j)]


class TestStore:
    def test_roundtrip_and_clear(self, store):
        gd.set_decision("Food_Cultivated_Meat", "adopt", "Cultivated")
        assert gd.load()["food_cultivated_meat"]["decision"] == "adopt"
        gd.set_decision("food_cultivated_meat", "reject")
        assert gd.load()["food_cultivated_meat"]["decision"] == "reject"
        gd.set_decision("food_cultivated_meat", "clear")
        assert gd.load() == {}

    @pytest.mark.parametrize("slug,dec", [("../x", "adopt"), ("", "adopt"),
                                          ("ok_slug", "delete")])
    def test_rejects_bad_input(self, store, slug, dec):
        with pytest.raises(ValueError):
            gd.set_decision(slug, dec)
        assert not store.exists()

    def test_corrupt_file_reads_empty_with_warning(self, store, caplog):
        store.write_text("{", encoding="utf-8")
        assert gd.load() == {}
        assert any("읽기 실패" in r.message for r in caplog.records)


    def test_corrupt_file_is_backed_up_not_lost_on_write(self, store):
        store.write_text("{broken", encoding="utf-8")
        out = gd.set_decision("zz_a", "adopt")
        assert "note" in out
        baks = list(store.parent.glob(store.name + ".corrupt-*"))
        assert len(baks) == 1 and baks[0].read_text(encoding="utf-8") == "{broken"
        assert gd.load()["zz_a"]["decision"] == "adopt"

    def test_empty_dict_file_is_not_treated_as_corrupt(self, store):
        store.write_text("{}", encoding="utf-8")
        out = gd.set_decision("zz_a", "hold")
        assert "note" not in out
        assert not list(store.parent.glob(store.name + ".corrupt-*"))


class TestPage:
    def test_undecided_items_get_buttons_and_dupes_count_once(self, store):
        runs = [_run("2026-12-05T09:00", [_trend("zz_new_a"), _trend("zz_new_b")]),
                _run("2026-09-05T09:00", [_trend("zz_new_a")])]
        html = d._render_gics_candidates_page(runs)
        assert _stat(html, "⏳ 미결정 후보") == "2"
        assert _stat(html, "🛠 채택 · 반영 대기") == "0"
        assert html.count('data-slug="zz_new_a" data-dec="adopt"') == 2
        assert "api/gics_decision" in html

    def test_decision_changes_badge_count_and_buttons(self, store):
        gd.set_decision("zz_new_a", "adopt")
        gd.set_decision("zz_new_b", "reject")
        html = d._render_gics_candidates_page(
            [_run("2026-12-05T09:00", [_trend("zz_new_a"), _trend("zz_new_b")])])
        assert _stat(html, "⏳ 미결정 후보") == "0"
        assert _stat(html, "🛠 채택 · 반영 대기") == "1"
        # 2026-12-21 계약 변경 — 채택은 이제 봇이 도메인을 자동 생성해 반영한다
        # (사용자 "채택하면 반영되고 대시보드로 반영되었다고 바뀌게"). 그 전엔
        # '모듈 추가 대기' 가 영영 남았다(9건). 대기 문구가 자동이라는 사실을 말한다.
        assert "🛠 채택 — 도메인 자동 생성 대기" in html
        assert "❌ 거부</span>" in html
        # 현재 상태 버튼은 숨기고 되돌리기를 준다
        assert 'data-slug="zz_new_a" data-dec="adopt"' not in html
        assert 'data-slug="zz_new_a" data-dec="clear"' in html

    def test_registered_module_is_hidden_from_list_but_named(self, store):
        """사용자 2026-12-05 '채택되면 반영되고 여기서는 사라지게' — 모듈이
        레지스트리에 있으면 카드를 그리지 않되, 뺀 사실은 한 줄로 남긴다."""
        from bot.screener_themes import list_domains
        slug = list_domains()[0]["slug"]
        gd.set_decision(slug, "reject")  # 모듈이 있으면 결정보다 사실이 이긴다
        html = d._render_gics_candidates_page(
            [_run("2026-12-05T09:00", [_trend(slug, "Reflected"),
                                       _trend("zz_new_a", "Open")])])
        assert f'data-slug="{slug}"' not in html
        assert "<b>Reflected</b>" not in html          # 카드 없음
        assert "<b>Open</b>" in html                   # 남은 후보는 그대로
        assert "반영돼 목록에서 뺀 후보 1건" in html and f"<code>{slug}</code>" in html
        assert "신규 trend 1 · 반영 1" in html
        assert _stat(html, "⏳ 미결정 후보") == "1"

    def test_crispr_candidate_is_reflected(self, store):
        """2026-12-05 채택분 — 제안 slug 그대로 모듈이 있어 목록에서 빠진다."""
        html = d._render_gics_candidates_page([_run("2026-12-05T09:00", [
            _trend("pharma_biotech_crispr_diagnostics", "CRISPR-based Diagnostics")])])
        assert "<b>CRISPR-based Diagnostics</b>" not in html
        assert "반영돼 목록에서 뺀 후보 1건" in html

    def test_missing_slug_says_why_no_buttons(self, store):
        html = d._render_gics_candidates_page(
            [_run("2026-12-05T09:00", [_trend("")])])
        assert "결정을 저장할 수 없습니다" in html
        assert "data-dec=" not in html

    def test_inline_js_parses(self, store):
        node = shutil.which("node")
        if not node:
            pytest.skip("node 없음")
        r = subprocess.run([node, "--check", "-"], input=d._GICS_DECISION_JS
                           .replace("<script>", "").replace("</script>", ""),
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


class _FakeHandler:
    def __init__(self, body: dict):
        raw = json.dumps(body).encode()
        self.headers = {"Content-Length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.out = None

    def _json_ok(self, obj):
        self.out = obj


class TestEndpoint:
    def _call(self, body):
        from bot.dashboard_server import DashboardHandler
        h = _FakeHandler(body)
        DashboardHandler._handle_gics_decision_post(h)
        return h.out

    def test_saves_and_regenerates(self, store, monkeypatch):
        calls = []
        monkeypatch.setattr(d, "regenerate_gics_candidates_index",
                            lambda: calls.append(1) or True)
        out = self._call({"slug": "zz_new_a", "decision": "hold", "name": "A"})
        assert out["ok"] is True and calls == [1]
        assert gd.load()["zz_new_a"]["decision"] == "hold"

    def test_regen_failure_is_reported(self, store, monkeypatch):
        monkeypatch.setattr(d, "regenerate_gics_candidates_index", lambda: False)
        out = self._call({"slug": "zz_new_a", "decision": "adopt"})
        assert out["ok"] is False and "페이지 갱신 실패" in out["error"]
        assert gd.load()["zz_new_a"]["decision"] == "adopt"

    def test_bad_input_not_saved(self, store):
        out = self._call({"slug": "../etc", "decision": "adopt"})
        assert out["ok"] is False and not store.exists()

    def test_route_wired(self):
        import inspect
        from bot.dashboard_server import DashboardHandler
        assert '"/api/gics_decision"' in inspect.getsource(DashboardHandler.do_POST)
