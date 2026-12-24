"""Gemini thinking 토큰 기록 + 상한 (사용자 2026-12-05 "A+B+F 해주고 Daily Byte KR/US·주간는
놔두고 부동산이랑 청약만 바꿔줘").

배경: 11월 GCP 청구서와 우리 원장을 대조하니, 직접 google-genai 를 부르는 경로가 출력 토큰을
`candidates_token_count` 로만 적어 thinking 토큰(출력 요금으로 청구)이 원장에서 빠져 있었다.
- F: 청구 기준 출력 = 보이는 출력 + thinking (`usage_tracker.genai_tokens` 한 곳).
- A: 번역·이름 해석(Flash) thinking 0.
- B: 부동산·청약(Pro) thinking 상한 4096. Daily Byte KR/US·주간·스크리너는 상한 없음 그대로.
"""
import ast
import types
from pathlib import Path

import pytest

import bot.screener as sc
from bot import usage_tracker as ut

ROOT = Path(__file__).resolve().parent.parent


def _resp(text="ok", pt=100, ct=20, th=None):
    um = types.SimpleNamespace(prompt_token_count=pt, candidates_token_count=ct)
    if th is not None:
        um.thoughts_token_count = th
    return types.SimpleNamespace(text=text, usage_metadata=um)


class TestGenaiTokens:
    def test_output_includes_thoughts(self):
        assert ut.genai_tokens(_resp(pt=100, ct=20, th=300)) == (100, 320)

    def test_no_thoughts_field_is_visible_output_only(self):
        assert ut.genai_tokens(_resp(pt=100, ct=20)) == (100, 20)

    def test_missing_or_broken_metadata_is_zero(self):
        assert ut.genai_tokens(types.SimpleNamespace(text="x")) == (0, 0)
        bad = types.SimpleNamespace(usage_metadata=types.SimpleNamespace(
            prompt_token_count=None, candidates_token_count="x", thoughts_token_count=5))
        assert ut.genai_tokens(bad) == (0, 5)


class _Models:
    def __init__(self, errs=()):
        self.errs, self.calls = list(errs), []

    def generate_content(self, model, contents, config=None):
        self.calls.append(config)
        if self.errs:
            raise self.errs.pop(0)
        return _resp(th=700)


@pytest.fixture
def models(monkeypatch):
    import bot.genai_factory as gf
    m = _Models()
    monkeypatch.setattr(gf, "make_client", lambda *a, **k: types.SimpleNamespace(models=m))
    return m


def _budget(cfg):
    tc = getattr(cfg, "thinking_config", None) if cfg is not None else None
    return getattr(tc, "thinking_budget", None)


class TestCallPro:
    def test_returns_billed_output_with_thinking(self, models):
        assert sc._call_pro("k", "p", enable_grounding=False) == ("ok", 100, 720)

    def test_no_budget_keeps_old_call_shape(self, models):
        """None = 기존 호출자(Daily Byte·스크리너) 그대로 — config 없이 부른다."""
        sc._call_pro("k", "p", enable_grounding=False)
        assert models.calls == [None]

    def test_flash_budget_zero_turns_thinking_off(self, models):
        sc._call_pro("k", "p", model="gemini-2.5-flash", enable_grounding=False,
                     thinking_budget=0)
        assert _budget(models.calls[0]) == 0

    def test_pro_budget_is_capped_and_floor_is_128(self, models):
        sc._call_pro("k", "p", enable_grounding=False, thinking_budget=4096)
        sc._call_pro("k", "p", enable_grounding=False, thinking_budget=0)
        assert [_budget(c) for c in models.calls] == [4096, 128]

    def test_grounded_call_carries_budget_and_retry_keeps_it(self, monkeypatch):
        """grounding 이 거절돼 grounding 없이 다시 부를 때도 상한이 풀리면 안 된다."""
        import bot.genai_factory as gf
        m = _Models(errs=[RuntimeError("tool rejected")])
        monkeypatch.setattr(gf, "make_client", lambda *a, **k: types.SimpleNamespace(models=m))
        sc._call_pro("k", "p", enable_grounding=True, thinking_budget=4096)
        assert len(m.calls) == 2
        assert m.calls[0].tools and _budget(m.calls[0]) == 4096
        assert not getattr(m.calls[1], "tools", None) and _budget(m.calls[1]) == 4096


def _call_pro_budgets(rel: str) -> list:
    """파일 안 `_call_pro(...)` 호출마다 thinking_budget 인자의 이름(없으면 None)."""
    tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        # 2026-12-24 — 브리프는 `brief_ai.write`(Claude 먼저, 못 쓰면 `_call_pro`)를 거친다. 상한 인자는 그대로 넘어간다.
        if isinstance(node, ast.Call) and (getattr(node.func, "id", None) == "_call_pro"
                                           or ast.unparse(node.func) == "brief_ai.write"):
            kw = {k.arg: k.value for k in node.keywords}
            v = kw.get("thinking_budget")
            out.append(getattr(v, "id", None) if v is not None else None)
    return out


class TestWiring:
    def test_values(self):
        assert sc.TRANSLATE_THINKING == 0
        assert sc.REALESTATE_PRO_THINKING == 4096

    @pytest.mark.parametrize("rel,n", [("bot/chart_translate.py", 4), ("bot/translate.py", 2),
                                       ("bot/portfolio_auto_resolve.py", 1)])
    def test_translation_calls_turn_thinking_off(self, rel, n):
        assert _call_pro_budgets(rel) == ["TRANSLATE_THINKING"] * n

    @pytest.mark.parametrize("rel", ["bot/realestate_brief.py", "bot/realestate_monthly.py",
                                     "bot/cheongyak_brief.py"])
    def test_realestate_and_cheongyak_are_capped(self, rel):
        assert _call_pro_budgets(rel) == ["REALESTATE_PRO_THINKING"]

    @pytest.mark.parametrize("rel", ["bot/daily_kr_flow.py", "bot/us_market_daily.py",
                                     "bot/daily_kr_weekly.py", "bot/us_market_weekly.py",
                                     "bot/screener.py"])
    def test_daily_byte_weekly_and_screener_untouched(self, rel):
        """사용자 결정: Daily Byte KR/US·주간은 놔둔다(상한 없음)."""
        got = _call_pro_budgets(rel)
        assert got and all(b is None for b in got)


class TestDirectCallersRecordThinking:
    def test_holdings_news_output_includes_thinking(self, monkeypatch):
        import bot.genai_factory as gf
        import bot.holdings_news as hn
        m = _Models()
        monkeypatch.setattr(gf, "effective_key", lambda: "k" * 20)
        monkeypatch.setattr(gf, "make_client", lambda *a, **k: types.SimpleNamespace(models=m))
        text, pt, ot, why, kind = hn.call_llm("p")
        assert (pt, ot, why) == (100, 720, "")

    @pytest.mark.parametrize("rel", ["bot/holdings_news.py", "bot/technical_analysis.py",
                                     "bot/dart_growth_risk.py", "bot/screener_gics_check.py",
                                     "bot/screener.py"])
    def test_no_direct_candidates_only_count(self, rel):
        """출력을 candidates_token_count 만으로 적는 옛 계산이 남아 있지 않다."""
        assert "candidates_token_count" not in (ROOT / rel).read_text(encoding="utf-8")


class TestCallbackRawGenaiUsage:
    """콜백 폴백이 원시 genai 키(usage_metadata dict)만 받을 때도 thinking 을 출력에
    넣는다 — `genai_tokens` 와 같은 규칙(독립 리뷰 2026-12-05). langchain 이
    output_tokens 를 주면 그 값을 그대로 쓴다(이미 thinking 포함, 4.2.x 실측)."""

    @staticmethod
    def _llm_result(usage):
        gen = types.SimpleNamespace(generation_info={"usage_metadata": usage}, message=None)
        return types.SimpleNamespace(llm_output={"model_name": "gemini-2.5-pro"},
                                     generations=[[gen]])

    def test_raw_keys_include_thoughts(self):
        r = self._llm_result({"prompt_token_count": 100, "candidates_token_count": 20,
                              "thoughts_token_count": 700})
        assert ut._extract_token_usage(r)[1:3] == (100, 720)

    def test_langchain_output_tokens_win(self):
        r = self._llm_result({"input_tokens": 100, "output_tokens": 720,
                              "candidates_token_count": 20, "thoughts_token_count": 700})
        assert ut._extract_token_usage(r)[1:3] == (100, 720)
