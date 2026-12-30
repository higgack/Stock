"""전략 공급망·정책 통제 트래커(Daily Byte 갈래, 화·금 08:30 — 사용자 2026-12-26)."""
import json
from datetime import date

from bot import supply_chain_tracker as sc

T = date(2026, 12, 23)


def _raw(**kw):
    base = {"events": [
        {"date": "2026-12-22", "bucket": "semis", "type": "정책·규제", "title": "BIS Entity List 47곳 추가",
         "source": "InsideTrade", "region": "미국", "summary": "요약", "tags": ["BIS"], "url": "https://x.example/a?utm=1"},
        {"date": "2026-12-25", "bucket": "semis", "type": "뉴스·보도", "title": "미래 기사", "url": "https://x/b"},
        {"date": "2026-12-21", "bucket": "모르는버킷", "type": "뉴스·보도", "title": "버킷 없음"},
        {"date": "2026-12-20", "bucket": "핵심광물·영구자석", "type": "이상한유형", "title": "LS전선 영구자석 공장",
         "url": "javascript:alert(1)"}],
        "cliffs": [{"date": "2027-01-01", "title": "DFARS 확대", "body": "b", "source": "DFARS", "url": "https://d"},
                   {"date": "2026-12-01", "title": "지난 일정"}],
        "watching": "BIOSECURE 명단"}
    base.update(kw)
    return "```json\n" + json.dumps(base, ensure_ascii=False) + "\n```"


def test_parse_filters_future_unknown_and_unsafe_urls():
    got = sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1))
    titles = [e["title"] for e in got["events"]]
    assert titles == ["BIS Entity List 47곳 추가", "LS전선 영구자석 공장"]     # 미래·모르는 버킷 제외
    ls = got["events"][1]
    assert ls["bucket"] == "minerals" and ls["type"] == "뉴스·보도" and ls["url"] == ""   # 이름→키, javascript: 차단
    assert [c["title"] for c in got["cliffs"]] == ["DFARS 확대"]                       # 지난 절벽 제외
    assert sc.parse_ai("그냥 글", T, oldest=T) is None


def test_parse_drops_events_older_than_window():
    got = sc.parse_ai(_raw(), T, oldest=date(2026, 12, 21))
    assert [e["title"] for e in got["events"]] == ["BIS Entity List 47곳 추가"]


def test_merge_dedups_by_url_and_title_and_keeps_cliffs_when_answer_empty():
    store = {"events": [], "cliffs": [], "watching": ""}
    got = sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1))
    assert len(sc.merge(store, got, T)) == 2
    again = sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1))
    again["events"][0]["url"] = "https://x.example/a"          # 쿼리만 다른 같은 기사
    assert sc.merge(store, again, T) == []
    assert len(store["events"]) == 2
    sc.merge(store, {"events": [], "cliffs": []}, date(2026, 12, 24))
    assert [c["title"] for c in store["cliffs"]] == ["DFARS 확대"]                    # 답이 비면 남은 일정 유지
    sc.merge(store, {"events": [], "cliffs": []}, date(2027, 1, 2))
    assert store["cliffs"] == []                                                       # 지나면 빠진다


def test_store_read_failure_refuses_overwrite(tmp_path):
    p = tmp_path / "events.json"
    p.write_text("{깨짐", encoding="utf-8")
    st = sc.load_store(p)
    assert st.get("_read_failed")
    sc.save_store(st, p)
    assert p.read_text(encoding="utf-8") == "{깨짐"


def test_render_and_telegram(monkeypatch):
    store = {"events": [], "cliffs": [], "watching": "w"}
    added = sc.merge(store, sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1)), T)
    html = sc.render_page(store, T, new_keys={sc.event_key(added[0])})
    assert "D-9" in html and "BIS Entity List 47곳 추가" in html and "NEW" in html and "지켜보는 중" in html
    assert "반도체 소재·장비 통제" in html and "<svg" in html
    txt = sc.telegram_text(store, added, T)
    assert "새 기록 2건" in txt and "D-9" in txt and "supply_chain.html" in txt


def test_generate_end_to_end(monkeypatch, tmp_path):
    import bot.daily_kr_flow as k
    import bot.screener as scr
    import bot.us_market_daily as u
    from bot import dashboard as dash
    monkeypatch.setattr(sc, "STORE", tmp_path / "events.json")
    monkeypatch.setattr(dash, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(u, "_ARCHIVE_DIR", str(tmp_path / "arch"))
    monkeypatch.setattr(u, "_log_usage", lambda *a: None)
    monkeypatch.setattr(k, "_effective_key", lambda: "x")
    monkeypatch.setattr(dash, "regenerate_daily_byte_index", lambda: None)
    monkeypatch.setattr(sc, "today_kst", lambda: T)
    seen = {}

    def fake(key, prompt, enable_grounding=False, thinking_budget=None):
        seen["p"] = prompt
        seen["tb"] = thinking_budget
        return _raw(), 1000, 2000
    monkeypatch.setattr(scr, "_call_pro", fake)
    text, cost = sc.generate()
    assert "2026-11-23 ~ 2026-12-23" in seen["p"]                 # 첫 실행 = 30일
    assert (tmp_path / "supply_chain.html").exists() and "새 기록 2건" in text
    rec = json.loads(next((tmp_path / "arch").rglob("*_supply_chain.json")).read_text())
    assert rec["kind"] == "supply_chain" and rec["new"] == 2
    st = sc.load_store()                                       # 빈 묶음이 남아 있으면 그 묶음만 30일 창(2026-12-30)
    st["events"] += [{"date": "2026-12-22", "bucket": b, "title": b} for b in sc.empty_buckets(st)]
    sc.save_store(st)
    sc.generate()
    assert "2026-12-15 ~ 2026-12-23" in seen["p"] and "BIS Entity List" in seen["p"]
    assert seen["tb"] == sc.THINKING_BUDGET                     # 사고 토큰 상한(비용 절감)   # 다음부턴 3일 + 중복 목록


def test_weekly_kr_ignores_supply_chain(monkeypatch, tmp_path):
    from bot import daily_kr_weekly as w
    d = tmp_path / "2026-12-22"
    d.mkdir()
    (d / "080000_supply_chain.json").write_text(json.dumps({"kind": "supply_chain", "body": "SC"}))
    (d / "190000_daily_byte.json").write_text(json.dumps({"kind": "daily", "body": "KR"}))
    monkeypatch.setattr(w, "_DAILY_BYTE_ARCHIVE_DIR", str(tmp_path))
    monkeypatch.setattr(w, "_week_dates", lambda: ["2026-12-22"])
    assert [r["body"] for r in w._load_week_briefs()] == ["KR"]


def test_cliffs_are_unioned_and_new_badge_survives_rerender():
    store = {"events": [], "cliffs": [], "watching": ""}
    sc.merge(store, sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1)), T)
    other = {"events": [], "cliffs": [{"date": "2027-01-09", "title": "USTR 301 제외 만료", "body": "", "source": "", "url": ""}]}
    sc.merge(store, other, date(2026, 12, 24))
    assert [c["title"] for c in store["cliffs"]] == ["DFARS 확대", "USTR 301 제외 만료"]
    html = sc.render_page(store, T)                    # new_keys 없이(자정·목록 재생성)
    assert html.count('class="sc-new"') == 2
    assert 'class="sc-new"' not in sc.render_page(store, date(2026, 12, 24))


def test_home_has_three_cards_supply_chain_in_middle(monkeypatch, tmp_path):
    from bot import dashboard as dash
    monkeypatch.setattr(sc, "STORE", tmp_path / "events.json")
    monkeypatch.setattr(sc, "today_kst", lambda: T)
    monkeypatch.setattr(dash, "_load_latest_market_daily", lambda a, k: None)
    empty = dash._render_market_daily_cards()
    assert empty.count('class="md-card"') == 3 and "아직 수집한 기록이 없습니다" in empty
    store = {"events": [], "cliffs": [], "watching": ""}
    sc.merge(store, sc.parse_ai(_raw(), T, oldest=date(2026, 12, 1)), T)
    sc.save_store(store)
    html = dash._render_market_daily_cards()
    kr, mid, us = html.index("한국 Daily Byte"), html.index("공급망·정책 트래커"), html.index("미국 Daily Byte")
    assert kr < mid < us
    assert "새 기록 2건(오늘)" in html and "D-9" in html and 'href="supply_chain.html"' in html


def test_known_list_only_near_window():
    store = {"events": [{"date": "2026-11-01", "title": "오래된 기사", "bucket": "bio"},
                        {"date": "2026-12-15", "title": "최근 기사", "bucket": "bio"}], "cliffs": [], "watching": ""}
    p, _ = sc.build_prompt(store, T)
    assert "최근 기사" in p and "오래된 기사" not in p


def test_tracker_and_board_pages_share_the_daily_byte_nav():
    """공급망 트래커·시황판 페이지의 nav 는 Daily Byte 목록과 같은 줄(홈·종목분석·기관매수) + Daily Byte(사용자 2026-12-23)."""
    import re
    from bot import dashboard, daily_byte_board as b
    from datetime import date
    page = sc.render_page({"events": [], "cliffs": []}, date(2026, 12, 23))
    board = b._page("t", "<p>x</p>")
    for html, pre in ((page, ""), (board, "../")):
        nav = re.search(r'<div class="nav">(.*?)</div>', html).group(1)
        for href in ("market.html", "index.html", "daily_inst.html", "daily_byte.html"):
            assert f'href="{pre}{href}"' in nav, (href, nav)


def test_page_shows_cost_three_windows_from_supply_chain_runs():
    """공급망 대시보드 비용 칸(사용자 2026-12-23 "다른것처럼 비용부분") — 오늘/이번 달/누적(KST) 3창,
    다른 kind(KR·US 시황판) 비용은 섞이지 않는다."""
    from datetime import date
    from bot import supply_chain_tracker as sc
    runs = [
        {"kind": "supply_chain", "date": "2026-12-23", "ts": "2026-12-23T08:31:00+09:00", "cost_krw": 120.4},
        {"kind": "supply_chain", "date": "2026-12-02", "ts": "2026-12-02T08:31:00+09:00", "cost_krw": 100},
        {"kind": "supply_chain", "date": "2026-11-30", "ts": "2026-11-30T08:31:00+09:00", "cost_krw": 50},
        {"kind": "kr_board", "date": "2026-12-23", "ts": "2026-12-23T19:00:00+09:00", "cost_krw": 9999},
    ]
    cs = sc.cost_stats(runs, date(2026, 12, 23))
    assert (round(cs["today"], 1), round(cs["month"], 1), round(cs["total"], 1), cs["n"]) == (120.4, 220.4, 270.4, 3)
    html = sc.render_page({"events": [], "cliffs": []}, date(2026, 12, 23), runs=runs)
    assert "₩120</div><div class=\"stat-l\">오늘 비용" in html
    assert "₩220</div><div class=\"stat-l\">이번 달" in html
    assert "₩270</div><div class=\"stat-l\">누적 비용" in html
    assert "2026-12-23 08:31" in html and "9,999" not in html
    # 기록을 못 읽으면 ₩0 이 아니라 사유
    miss = sc.render_page({"events": [], "cliffs": []}, date(2026, 12, 23), runs=None)
    assert "실행 기록을 읽지 못해" in miss and "오늘 비용" not in miss


def test_regenerate_page_wires_runs(monkeypatch, tmp_path):
    from bot import supply_chain_tracker as sc
    import bot.dashboard as d
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(sc, "_load_runs", lambda: [
        {"kind": "supply_chain", "date": sc.today_kst().isoformat(), "ts": "x", "cost_krw": 77}])
    sc.regenerate_page({"events": [], "cliffs": []})
    assert "₩77</div><div class=\"stat-l\">오늘 비용" in (tmp_path / sc.PAGE).read_text(encoding="utf-8")


def test_the_search_window_covers_the_longest_gap_between_runs():
    """검색 창은 타이머의 요일에서 나온다 — 한 번 거르거나 실패해도 그 사이 보도를 놓치지 않는다."""
    import re
    from pathlib import Path
    from bot import supply_chain_tracker as sc
    t = (Path(sc.__file__).parents[1] / "deploy" / "supply-chain-tracker.timer").read_text(encoding="utf-8")
    d = [("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").index(x) for x in re.search(r"OnCalendar=([\w,]+) \*-\*-\* 08:30:00 Asia/Seoul", t)[1].split(",")]
    assert d == [1, 4] and "매일" not in t
    k = sorted(d + [x + 7 for x in d] + [x + 14 for x in d])
    assert sc.RUN_DAYS > max(b - a for a, b in zip(k, k[2:], strict=False))


def test_article_numbers_in_the_query_are_not_the_same_article():
    from bot.supply_chain_tracker import event_key as k
    a = "https://www.korea.kr/briefing/pressReleaseView.do?newsId="
    assert k({"url": a + "1"}) != k({"url": a + "2"})
    assert k({"url": a + "1&utm_source=x"}) == k({"url": a + "1#top"}) and k({"url": "https://a.b/c/?utm_medium=z"}) == k({"url": "https://A.b/c"})
