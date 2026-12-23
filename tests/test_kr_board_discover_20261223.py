"""kr_board_probe ⑦ — 옛 종목 목록 주소가 404 일 때 SPA 청크에서 새 주소를 찾아 실호출(2026-12-23)."""
from bot.scripts import kr_board_probe as kb


def test_candidates_keep_domestic_stock_routes_only():
    paths = ["/api/stockSecurity/rankings/v2/domestic/stocks", "/front-api/domestic/stock/list",
             "/api/foreign/market/USA/up", "/api/domestic/market/{t}/rank", "/api/domestic/notice",
             "/api/stockSecurity/rankings/v2/domestic/stocks"]
    assert kb.stock_route_candidates(paths) == ["/api/stockSecurity/rankings/v2/domestic/stocks"]


def test_verdict_three_states():
    assert kb.route_verdict([]).startswith("❓")
    assert kb.route_verdict([("u1", 0, "HTTP 400"), ("u2", 30, "")]).startswith("✅ 종목 행을 주는 주소: u2")
    assert kb.route_verdict([("u1", 0, "HTTP 404")]).startswith("❌ 후보 1개")


def test_section_tries_found_route_and_stops_on_rows(monkeypatch, capsys):
    from bot import naver_spa_discover as disc
    monkeypatch.setattr(disc, "discover", lambda page, **kw: (
        ["/api/stockSecurity/rankings/v2/domestic/stocks", "/api/domestic/notice"], ""))
    asked = []

    def fake_get(url, **params):
        asked.append((url, params))
        if params.get("sortType"):
            return None, "HTTP 400 — 원천: category: Invalid enum value"
        return {"result": {"stocks": [{"name": "a"}] * 5}}, ""
    monkeypatch.setattr(kb, "_get", fake_get)
    kb._section_discover()
    out = capsys.readouterr().out
    assert "✅ https://finance.naver.com/api/stockSecurity/rankings/v2/domestic/stocks → 5행" in out
    assert "✅ 종목 행을 주는 주소" in out
    assert not any("notice" in u for u, _ in asked)                  # 후보 아닌 경로는 안 두드린다
    first = [p for u, p in asked if u.startswith("https://finance.naver.com/")]
    assert len(first) == 2                                          # 400 → 다음 모양, 행이 오면 멈춤


def test_main_runs_discover_only_when_old_route_fails(monkeypatch):
    ran = []
    monkeypatch.setattr(kb, "_banner", lambda: True)
    monkeypatch.setattr(kb, "_section_shape", lambda: None)
    monkeypatch.setattr(kb, "_section_sorts", lambda: [])
    for f in ("_section_venue", "_section_nxt_universe", "_section_venue_params"):
        monkeypatch.setattr(kb, f, lambda: None)
    monkeypatch.setattr(kb, "_section_discover", lambda: ran.append(1))

    def ctrl(ok):
        def _c():
            kb._SUBJECT_OK = ok
            return True
        return _c
    monkeypatch.setattr(kb, "_section_control", ctrl(True))
    kb.main()
    assert ran == []
    monkeypatch.setattr(kb, "_section_control", ctrl(False))
    kb.main()
    assert ran == [1]


def test_section_caps_live_calls(monkeypatch, capsys):
    from bot import naver_spa_discover as disc
    many = [f"/api/domestic/rank/r{i}" for i in range(40)]
    monkeypatch.setattr(disc, "discover", lambda page, **kw: (many, ""))
    urls = set()
    monkeypatch.setattr(kb, "_get", lambda url, **p: (urls.add(url), (None, "HTTP 404"))[1])
    kb._section_discover()
    assert len(urls) == kb._TRY_CAP                                   # 원천을 두드리는 수는 유계
