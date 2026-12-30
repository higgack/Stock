"""공급망 트래커 보강(사용자 2026-12-30) — 새 묶음 셋 · 관련 종목 · 거르기 · 원문 주소 확인."""
import json
import re
from collections import Counter
from datetime import date

from bot import supply_chain_tracker as sc

T = date(2026, 12, 30)


def _ev(**kw):
    return {"date": "2026-12-29", "bucket": "trade", "type": "정책·규제", "title": "232조 관세 확대", "source": "USTR", "region": "미국",
            "summary": "요약", "tags": ["관세"], "url": "https://ustr.example/a", **kw}


def _got(*evs):
    return sc.parse_ai(json.dumps({"events": list(evs)}, ensure_ascii=False), T, oldest=date(2026, 11, 30))["events"]


def test_new_buckets_are_seeded_with_30_days_and_old_ones_keep_8():
    store = {"events": [{"date": "2026-12-28", "bucket": k, "title": k} for k in ("minerals", "semis", "defense", "energy", "bio")], "cliffs": []}
    fresh = sc.empty_buckets(store)
    assert fresh == ["battery", "trade", "shipping"]
    p, oldest = sc.build_prompt(store, T)
    assert oldest == date(2026, 11, 30) and "battery, trade, shipping)에만" in p and "2026-12-22 이후 것만" in p and "minerals|semis" in p
    evs = [_ev(date="2026-12-05"), _ev(date="2026-12-05", bucket="semis"), _ev(bucket="semis")]
    assert [(e["bucket"], e["date"]) for e in sc.in_window(evs, fresh, T)] == [("trade", "2026-12-05"), ("semis", "2026-12-29")]
    store["events"] += [{"date": "2026-12-28", "bucket": k, "title": k} for k in fresh]
    p, oldest = sc.build_prompt(store, T)
    assert oldest == date(2026, 12, 22) and "에만 씁니다" not in p


def test_stock_fields_are_cleaned():
    e = _got(_ev(impact="상", so_what="<b>오른다</b>", stocks=[
        {"name": "현대차", "code": "005380.KS", "effect": "부담"}, {"name": "현대차", "code": "005380"},
        {"name": "Nucor Corp", "code": "nue", "effect": "대박"}, {"name": "이상", "code": "\"><script>"}, "글", {"code": "X"}]))[0]
    assert e["impact"] == "상" and e["so_what"] == "오른다"
    assert e["stocks"] == [{"name": "현대차", "code": "005380", "effect": "부담"}, {"name": "Nucor Corp", "code": "NUE", "effect": ""},
                           {"name": "이상", "code": "", "effect": ""}]
    bad = _got(_ev(impact="최상", stocks="없음"))[0]
    assert bad["impact"] == "" and bad["stocks"] == []


def test_codes_that_do_not_match_the_name_are_dropped():
    evs = _got(_ev(stocks=[{"name": "LS ELECTRIC", "code": "010120"}, {"name": "삼성전자", "code": "000660"}, {"name": "Toyota", "code": "7203.T"},
                           {"name": "Nucor", "code": "NUE"}, {"name": "Intel", "code": "NUE"}]))
    n = sc.check_stocks(evs, {"010120": "엘에스일렉트릭", "000660": "SK하이닉스"}.get, {"NUE": "Nucor Corporation"})
    assert n == 3 and [x["code"] for x in evs[0]["stocks"]] == ["010120", "", "", "NUE", ""]
    evs = _got(_ev(stocks=[{"name": "삼성전자", "code": "005930"}]))
    sc.check_stocks(evs)                                       # 대조할 표가 없으면 코드를 믿지 않는다
    assert evs[0]["stocks"][0]["code"] == ""


class _R:
    def __init__(self, code, to=""):
        self.status_code, self.headers, self.is_redirect = code, {"location": to}, bool(to)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_link_state_tells_gone_from_unknown_and_never_calls_inside(monkeypatch):
    import requests
    from bot import chain_map
    pages = {"https://a.example/ok": _R(200), "https://a.example/gone": _R(404), "https://a.example/wall": _R(403),
             "https://a.example/move": _R(302, "https://a.example/ok"), "https://a.example/in": _R(302, "https://10.0.0.1/x")}
    called = []

    def pub(u):
        if "10.0.0.1" in u:
            raise chain_map.Unreadable("바깥 주소가 아닙니다")
        if "none" in u:
            raise chain_map.Unreadable("주소를 찾지 못했습니다")
    monkeypatch.setattr(chain_map, "_public", pub)
    monkeypatch.setattr(requests, "get", lambda u, **k: called.append(u) or pages[u])
    got = {k: sc.link_state(f"https://a.example/{k}") for k in ("ok", "gone", "wall", "move", "in", "none")}
    assert got == {"ok": "ok", "gone": "dead", "wall": "", "move": "ok", "in": "", "none": "dead"} and not any("10.0" in u for u in called)
    rows = [{"url": "https://a.example/gone"}, {"url": ""}]
    sc.check_links(rows)
    assert rows == [{"url": "https://a.example/gone", "link": "dead"}, {"url": ""}]


def test_page_shows_stocks_filters_and_dead_links():
    a = _got(_ev(impact="상", so_what="원가가 오른다", stocks=[{"name": "현대차", "code": "005380", "effect": "부담"}]))[0] | {"link": "dead"}
    old = {"date": "2026-12-10", "bucket": "semis", "type": "뉴스·보도", "title": "옛 기록", "source": "s", "region": "한국", "summary": "x"}
    st = {"events": [a, old], "cliffs": []}
    h = sc.render_page(st, T, runs=[], mine={"005380"})
    assert "8개 버킷" in h and '⭐ <a href="lookup/005380">현대차</a>' in h and "주소가 열리지 않음" in h and "그래서</b> · 원가가" in h
    assert len(re.findall(r'<div class="sc-ev"[^>]* data-m>', h)) == 1 and 'id="sc-me"' in h and h.count('data-i="상"') == 1
    h = sc.render_page(st, T, runs=[])
    assert 'id="sc-me">' not in h and "⭐ <a" not in h           # 관심종목을 못 읽으면 칸도 없다
    assert sc.stock_counts([a, a], T) == [("현대차", "005380", 2, Counter({"부담": 2}))] and sc.stock_counts([a], date(2027, 3, 1)) == []


def test_channel_message_puts_big_ones_first_and_never_says_what_i_own():
    a, b = _got(_ev(title="작은 일", url="https://x.example/1", impact="하"), _ev(title="큰 일", url="https://x.example/2", impact="상",
                stocks=[{"name": "현대차", "code": "005380", "effect": "부담"}]))
    t = sc.telegram_text({"events": [a, b], "cliffs": []}, [a, b], T)
    assert t.index("큰 일") < t.index("작은 일") and "🔺" in t and "⭐" not in t


def test_verify_uses_the_real_name_tables(monkeypatch):
    from bot import dart_client, us_symbol_names as un

    class D:
        stock_code_to_name = staticmethod({"005380": "현대자동차", "005930": "삼성전자"}.get)
    monkeypatch.setattr(dart_client, "get_dart", lambda: D)
    monkeypatch.setattr(un, "us_symbol_names", lambda: {"NUE": "Nucor Corporation"})
    evs = _got(_ev(stocks=[{"name": "삼성전자", "code": "005930"}, {"name": "Nucor", "code": "NUE"}]))
    sc._verify_stocks(evs)
    assert [x["code"] for x in evs[0]["stocks"]] == ["005930", "NUE"]
    monkeypatch.setattr(dart_client, "get_dart", lambda: 1 / 0)
    sc._verify_stocks(evs)
    assert [x["code"] for x in evs[0]["stocks"]] == ["", ""]     # 대조가 깨지면 코드를 믿지 않는다
