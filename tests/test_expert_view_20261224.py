"""👁️ 전문가뷰 (사용자 2026-12-24) — 수집·정리·질문란·화면·배선."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

KST = timezone(timedelta(hours=9))
TODAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 18, 0, tzinfo=KST)


@pytest.fixture
def ev(tmp_path, monkeypatch):
    import bot.expert_view as m
    monkeypatch.setattr(m, "DIR", tmp_path / "xv")
    monkeypatch.setattr(m, "now_kst", lambda: NOW)
    monkeypatch.setattr("bot.claude_sub.token", lambda: "")      # 운영 .env 의 토큰으로 구독을 쓰지 않게
    monkeypatch.setattr(m, "CLAUDE_PAUSE", 0)
    monkeypatch.setitem(m._FAILS, "n", 0)
    return m


@pytest.fixture
def yoon(ev):
    return ev.expert("yoon_jiho")


def _view(**k):
    return {"headline": "반도체는 들고 현금을 늘릴 때", "stance": -1, "summary": "요약 하나.\n\n요약 둘.", "market": "문단 1.\n\n문단 2 <b>굵게</b>.",
            "position": "포지션 글", "outlook": "전망 글", "action": "행동 하나.\n\n행동 둘.", "triggers": "조건", "logic": "원칙", "changes": "",
            "positions": [{"asset": "현금", "view": "확대", "text": "50%"}, {"asset": "코인", "view": "??", "text": "x"}],
            "gaps": "모름", **k}


# ── 순수 함수 ───────────────────────────────────────────────────────────────────
def test_video_id_and_times(ev):
    for u in ("https://www.youtube.com/watch?v=SOREYIUFP8g", "https://youtu.be/SOREYIUFP8g?t=3", "https://www.youtube.com/live/SOREYIUFP8g",
              "https://m.youtube.com/watch?app=desktop&v=SOREYIUFP8g"):
        assert ev.video_id(u) == "SOREYIUFP8g", u
    assert ev.video_id("https://www.youtube.com/@channel") is None
    assert (ev.to_sec("12:34"), ev.to_sec("1:02:03"), ev.to_sec("x")) == (754, 3723, None)
    assert ev.rel_days("3일 전") == 3 and ev.rel_days("2 weeks ago") == 14 and ev.rel_days("1개월 전") == 30
    assert ev.rel_days("5시간 전") < 1 and ev.rel_days("") is None


def _search_html(*items):
    return "<script>var ytInitialData = " + json.dumps({"contents": [{"x": i} for i in items]}, ensure_ascii=False) + ";</script>"


def _vr(vid, title, rel, length="30:00", snip=""):
    return {"videoRenderer": {"videoId": vid, "title": {"runs": [{"text": title}]}, "ownerText": {"runs": [{"text": "채널"}]},
                              "publishedTimeText": {"simpleText": rel}, "lengthText": {"simpleText": length},
                              "detailedMetadataSnippets": [{"snippetText": {"runs": [{"text": snip}]}}] if snip else []}}


def _lockup(vid, title, rel):
    return {"lockupViewModel": {"contentId": vid, "metadata": {"lockupMetadataViewModel": {
        "title": {"content": title}, "metadata": {"contentMetadataViewModel": {"metadataRows": [
            {"metadataParts": [{"text": {"content": "새채널"}}]}, {"metadataParts": [{"text": {"content": "조회수 1만회"}}, {"text": {"content": rel}}]}]}}}},
        "contentImage": {"thumbnailViewModel": {"overlays": [{"thumbnailBadgeViewModel": {"text": "41:02"}}]}}}}


def test_parse_yt_search_both_shapes_and_blocked(ev):
    got = ev.parse_yt_search(_search_html(_vr("a" * 11, "윤지호 진단", "3일 전"), _lockup("b" * 11, "윤지호 전망", "2주 전")))
    assert [(g["id"][0], g["title"], g["rel"], g["sec"]) for g in got] == [("a", "윤지호 진단", "3일 전", 1800), ("b", "윤지호 전망", "2주 전", 2462)]
    assert got[1]["channel"] == "새채널"
    assert ev.parse_yt_search("<html>consent</html>") is None                 # 차단은 0건이 아니다


def test_parse_watch_date_is_kst(ev):
    html = "var ytInitialPlayerResponse = " + json.dumps({
        "videoDetails": {"title": "t", "author": "c", "lengthSeconds": "61", "shortDescription": "d"},
        "microformat": {"playerMicroformatRenderer": {"publishDate": "2026-12-13T18:00:00-08:00"}}}) + ";"
    m = ev.parse_watch(html)
    assert (m["date"], m["sec"], m["title"]) == ("2026-12-14", 61, "t")


def test_find_videos_month_window_names_and_order(ev, yoon, monkeypatch):
    rows = ev.parse_yt_search(_search_html(
        _vr("h" * 11, "초대손님 대담｜윤지호의 경제쇼", "1일 전"), _vr("n" * 11, "윤지호 단독 인터뷰", "5일 전"), _vr("o" * 11, "윤지호 옛날", "2개월 전"),
        _vr("s" * 11, "윤지호 쇼츠", "1일 전", "0:40"), _vr("z" * 11, "무관한 영상", "2일 전"),
        _vr("p" * 11, "스니펫 영상", "9일 전", snip="출연 윤지호"), _vr("k" * 11, "윤지호 이미 읽음", "4일 전")))
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (rows, ""))
    got, why = ev.find_videos(yoon, {"videos": {"k" * 11: {"status": "ok"}}}, TODAY, [{"url": "https://youtu.be/" + "w" * 11, "date": "2026-12-10"}])
    ids = [g["id"][0] for g in got]
    assert ids[0] == "S" and got[0]["seed"]                                   # 예로 준 영상
    assert set(ids[1:]) == {"n", "p", "h", "w"} and ids[-1] == "h" and why == []   # 진행 방송은 맨 뒤


def test_druckenmiller_own_third_and_fake(ev, monkeypatch):
    """2026-12-24 실측 제목·채널 — 본인 출연 / 해설 / 이름을 서명처럼 붙인 사칭 의심."""
    ex = ev.expert("druckenmiller")

    def vr(i, title, ch):
        x = _vr(i * 11, title, "3일 전")
        x["videoRenderer"]["ownerText"] = {"runs": [{"text": ch}]}
        return x
    rows = ev.parse_yt_search(_search_html(
        vr("f", "Bank Stocks Are in Free Fall. One Chart Decides What's Next | Stanley Druckenmiller", "Macro Tradecraft"),
        vr("t", "앞이 안 보인다는 드러켄밀러", "크로키뷰 CrokyView"),
        vr("m", "TomorrowX Summit | Stan Druckenmiller & Iliana Bouzali", "Morgan Stanley")))
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (rows, ""))
    got, why = ev.find_videos(ex, {"videos": {}}, TODAY)
    assert [(g["id"][0], g["third"]) for g in got[1:]] == [("m", False), ("t", True)] and "1개" in why[0]
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "해설", "channel": "크로키뷰"})
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: None)
    seen = []
    monkeypatch.setattr(ev, "_ask_video", lambda v, p, *a: (seen.append(p), ('{"points":[{"text":"해설이 전한 말"}]}', ""))[1])
    rec = ev.read_video(ex, {"id": "t" * 11, "days": 3}, ev.Meter())
    assert rec["third"] and rec["date"] == "2026-12-21" and "제3자 해설" in seen[0]
    st = ev.load("druckenmiller")
    ev.add_evidence(st, ev.video_rows("t" * 11, rec), TODAY)
    m = ev.material(st, TODAY)
    assert "해설이 전한 말" not in m.split("## 제3자 해설")[0] and "해설이 전한 말" in m
    assert ev.read_video(ex, {"id": "t" * 11}, ev.Meter())["status"] == "fail"           # 날짜를 모르면 최근 발언으로 치지 않는다
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "x | Stan Druckenmiller", "channel": "The Macro Strategist"})
    assert ev.read_video(ex, {"id": "g" * 11}, ev.Meter())["status"] == "skip" and len(seen) == 2


def test_yt_meta_opens_page_only_without_date(ev, monkeypatch):
    asked = []

    def get(u, **k):
        asked.append(u)
        return type("R", (), {"status_code": 200, "text": '<meta itemprop="uploadDate" content="2026-12-01">',
                              "json": lambda s: {"title": "t", "author_name": "c"}})()
    monkeypatch.setattr(ev, "_get", get)
    assert ev.yt_meta("v" * 11) == {"title": "t", "channel": "c"} and len(asked) == 1
    m = ev.yt_meta("v" * 11, need_date=True)
    assert (m["title"], m["date"]) == ("t", "2026-12-01")


def test_read_video_keeps_own_words_and_recorded_date(ev, yoon, monkeypatch):
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "t", "channel": "c", "date": "2026-12-20", "sec": 600})
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: None)
    ans = {"present": True, "recorded": "2026-12-14", "points": [{"t": "12:00", "kind": "전망", "asset": "a", "text": "말1"},
                                                               {"t": "02:00", "kind": "??", "text": "말2"}, {"text": ""}]}
    monkeypatch.setattr(ev, "_ask_video", lambda *a: (json.dumps(ans), ""))
    rec = ev.read_video(yoon, {"id": "v" * 11, "days": 4}, ev.Meter())
    assert (rec["status"], rec["date"], rec["posted"], len(rec["points"])) == ("ok", "2026-12-14", "2026-12-20", 2)
    rows = ev.video_rows("v" * 11, rec)
    assert rows[0]["t"] == "" and rows[0]["url"].endswith("v" * 11)            # 영상 길이(600초)를 넘는 시각은 버린다
    assert rows[1]["url"].endswith("&t=120s") and rows[1]["kind"] == "시장진단"
    monkeypatch.setattr(ev, "_ask_video", lambda *a: (json.dumps({"present": False, "points": []}), ""))
    assert ev.read_video(yoon, {"id": "v" * 11, "days": 4}, ev.Meter())["status"] == "absent"
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "t", "date": "2026-10-01"})
    assert ev.read_video(yoon, {"id": "v" * 11}, ev.Meter())["status"] == "skip"     # 한 달보다 앞선 영상


def test_ask_video_passes_url_and_retries_short_clip(ev, monkeypatch):
    pytest.importorskip("google.genai")
    calls = []

    def fake(contents, **k):
        calls.append((contents, k))
        return ("", "AI 거절(400)") if len(calls) == 1 else ("{}", "")
    monkeypatch.setattr(ev, "call_ai", fake)
    assert ev._ask_video("v" * 11, "p", 5000, ev.Meter()) == ("{}", "")
    p0, p1 = calls[0][0].parts[0], calls[1][0].parts[0]
    assert p0.file_data.file_uri == "https://www.youtube.com/watch?v=" + "v" * 11 and p0.video_metadata.end_offset is None
    assert p1.video_metadata.end_offset == "2700s" and calls[0][1]["low_res"] is True


class _Resp:
    def __init__(self, text="{}", audio=0):
        det = [type("D", (), {"modality": "AUDIO", "token_count": audio})()] if audio else []
        self.text = text
        self.usage_metadata = type("U", (), {"prompt_token_count": 1000, "candidates_token_count": 100, "thoughts_token_count": 0,
                                             "prompt_tokens_details": det})()


def _client(monkeypatch, seq):
    calls = []

    class C:
        class models:
            @staticmethod
            def generate_content(**k):
                calls.append(k)
                x = seq[len(calls) - 1]
                if isinstance(x, Exception):
                    raise x
                return x
    monkeypatch.setattr("bot.genai_factory.effective_key", lambda: "k" * 20)
    monkeypatch.setattr("bot.genai_factory.make_client", lambda *a, **k: C())
    return calls


def test_call_ai_never_drops_search_and_retries_only_transient(ev, monkeypatch):
    pytest.importorskip("google.genai")
    monkeypatch.setattr(ev.time, "sleep", lambda s: None)
    logged = []
    monkeypatch.setattr("bot.usage_tracker._append", logged.append)

    class E(Exception):
        def __init__(self, code):
            super().__init__(f"code {code}")
            self.code = code
    calls = _client(monkeypatch, [E(503), _Resp("ok", audio=1_000_000)])
    m = ev.Meter()
    assert ev.call_ai("p", model=ev.MODEL_READ, meter=m, search=True) == ("ok", "")
    assert len(calls) == 2 and all(c["config"].tools for c in calls)
    assert logged[0]["subsystem"] == "expert_view" and m.usd > 0.70           # 오디오 요율 차이가 더해진다
    calls = _client(monkeypatch, [E(400)])
    txt, why = ev.call_ai("p", model=ev.MODEL_READ, search=True)
    assert txt == "" and "거절" in why and len(calls) == 1                     # 검색 없이 다시 묻지 않는다


def test_web_points_filters(ev, yoon, monkeypatch):
    pts = [{"said": "2026-12-20", "kind": "전망", "text": "좋은 근거", "url": "https://a.com/1"},
           {"said": "2026-12-20", "text": "없는 주소", "url": "https://a.com/404"},
           {"said": "2026-12-20", "text": "이름 없는 화면", "url": "https://a.com/no"},
           {"said": "2026-09-01", "kind": "전망", "text": "창 밖", "url": "https://a.com/1"},
           {"said": "2026-09-01", "kind": "원칙", "text": "원칙", "url": "https://a.com/1"},
           {"said": "2026-12-30", "text": "미래", "url": "https://a.com/1"},
           {"said": "2026-12-21", "text": "막힌 화면", "url": "https://a.com/403"},
           {"said": "2026-12-20", "text": "영상", "url": "https://youtu.be/" + "q" * 11}]
    monkeypatch.setattr(ev, "call_ai", lambda *a, **k: (json.dumps({"points": pts, "videos": [{"url": "https://youtu.be/" + "r" * 11, "date": "2026-12-22"}, 3]}), ""))
    monkeypatch.setattr(ev, "open_page", lambda u, ex: ({"404": "dead", "no": "noname", "403": "blocked"}.get(u.rsplit("/", 1)[1], "ok"), ""))
    rows, vids, why = ev.web_points(yoon, TODAY, ev.Meter())
    assert [r["text"] for r in rows] == ["좋은 근거", "원칙", "막힌 화면"]
    assert {ev.video_id(v["url"])[0] for v in vids} == {"q", "r"} and "4건" in why


def test_news_points_dates_and_seen(ev, yoon, monkeypatch):
    items = [{"date": "2026-12-20", "title": "윤지호 a", "source": "s", "url": "https://n/1", "body_url": "https://n/1", "summary": "x"},
             {"date": "2026-12-19", "title": "윤지호 b", "source": "s", "url": "https://n/2", "body_url": "https://news.google.com/x", "summary": ""}]
    opened = []
    monkeypatch.setattr(ev, "open_page", lambda u, ex: (opened.append(u), ("ok", "본문"))[1])
    pts = [{"i": 0, "said": "", "text": "오늘 말"}, {"i": 1, "said": "2026-12-01", "text": "그 전 말"}, {"i": 1, "said": "옛 발언", "text": "버림"},
           {"i": 9, "text": "없는 기사"}, {"i": -1, "text": "음수"}]
    asked = []
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (asked.append(p), (json.dumps({"points": pts}), ""))[1])
    st = {}
    rows, why = ev.news_points(yoon, items, st, ev.Meter())
    assert [(r["text"], r["date"]) for r in rows] == [("오늘 말", "2026-12-20"), ("그 전 말", "2026-12-01")]
    assert opened == ["https://n/1"] and "본문" in asked[0]
    assert ev.news_points(yoon, items, st, ev.Meter()) == ([], "") and len(asked) == 1       # 이미 읽은 기사
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: ("", "AI 일시 오류"))
    st = {}
    assert ev.news_points(yoon, items, st, ev.Meter())[1] and st["news_seen"] == []          # 실패한 묶음은 다음에 다시


def _xml(rows):
    return ("<informationTable xmlns='http://www.sec.gov/edgar/document/thirteenf/informationtable'>" + "".join(
        f"<infoTable><nameOfIssuer>{n}</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{c}</cusip><value>{v}</value>"
        f"<shrsOrPrnAmt><sshPrnamt>{s}</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>{f'<putCall>{p}</putCall>' if p else ''}</infoTable>"
        for n, c, v, s, p in rows) + "</informationTable>").encode()


def test_13f_diff(ev):
    prev = ev.parse_13f(_xml([("AAA INC", "1", 100, 10, ""), ("BBB", "2", 100, 10, ""), ("CCC", "3", 100, 10, ""), ("GONE", "4", 50, 5, "")]))
    curr = ev.parse_13f(_xml([("AAA INC", "1", 100, 10, ""), ("AAA INC", "1", 100, 10, ""), ("BBB", "2", 110, 100, ""), ("CCC", "3", 50, 5, ""),
                              ("NEWCO", "5", 640, 1, ""), ("AAA INC", "1", 10, 1, "Put")]))
    d = ev.diff_13f(prev, curr)
    assert [(r["issuer"], r["pct"]) for r in d["up"]] == [("AAA INC", 100)]     # 같은 종목 두 줄은 합친다
    assert [(r["issuer"], r["pct"]) for r in d["down"]] == [("CCC", -50)]
    assert d["split"] == ["BBB"]                                              # 주식 수 10배·단가 1/10 = 분할
    assert [r["issuer"] for r in d["new"]] == ["NEWCO", "AAA INC"] and d["gone"][0]["issuer"] == "GONE"
    f = dict(d, period="2026-09-30", filed="2026-11-16", url="https://x")
    txt = "\n".join(ev.filing_lines(f))
    assert "Aaa Inc (풋옵션)" in txt and "Newco" in txt and "2026-09-30" in txt


def test_13f_thousands_unit_and_etf_name(ev):
    """듀케인은 달러가 아니라 천 달러로 적는다(2026-09-30 분 실측: NTRA 1306335 / 3160666주)."""
    rows = ev.parse_13f(_xml([("Natera Inc", "1", 1306335, 3160666, ""), ("Fox Corp", "2", 190835, 3046050, "")]))
    assert rows[0]["value"] == 1306335000
    assert ev._pos_name({"issuer": "ISHARES INC", "cls": "MSCI BRAZIL ETF", "pc": "CALL"}) == "Ishares Inc MSCI BRAZIL ETF (콜옵션)"


def test_fetch_filing_pairs_latest_two_periods(ev, monkeypatch):
    ex = ev.expert("druckenmiller")
    rec = {"form": ["13F-HR/A", "13F-HR", "4", "13F-HR"], "filingDate": ["2026-12-01", "2026-11-16", "x", "2026-08-14"],
           "reportDate": ["2026-09-30", "2026-09-30", "", "2026-06-30"], "accessionNumber": ["a", "0-3", "x", "0-2"]}
    monkeypatch.setattr("bot.edgar_client._submissions", lambda c: {"filings": {"recent": rec}})
    asked = []
    monkeypatch.setattr(ev, "_filing_rows", lambda c, a: (asked.append(a), ev.parse_13f(_xml([("X", "1", 10, 1, "")])))[1])
    f, why = ev.fetch_filing(ex, None)
    assert why == "" and (f["period"], f["prev_period"], f["amended"]) == ("2026-09-30", "2026-06-30", True) and asked == ["0-2", "0-3"]
    assert ev.fetch_filing(ex, f)[0]["acc"] == "0-3" and len(asked) == 2      # 같은 제출은 다시 받지 않는다
    monkeypatch.setattr("bot.edgar_client._submissions", lambda c: 1 / 0)
    old, why = ev.fetch_filing(ex, f)
    assert old == f and "ZeroDivisionError" in why


def test_parse_view_paragraphs_and_missing_core(ev):
    v = ev.parse_view("```json\n" + json.dumps(_view(), ensure_ascii=False) + "\n```")
    assert v["market"] == "문단 1.\n\n문단 2 굵게." and v["stance_label"] == "방어적"
    assert [p["view"] for p in v["positions"]] == ["확대", "관망"]
    assert ev.parse_view(json.dumps(_view(market=""))) is None and ev.parse_view(json.dumps(_view(stance="?"))) is None
    assert ev.parse_view("말") is None


# ── 한 바퀴 ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def wired(ev, monkeypatch):
    """바깥(유튜브·뉴스·SEC·AI)만 막고 update_expert 는 그대로 태운다."""
    S = {"n": 0, "prompts": [], "view": json.dumps(_view(), ensure_ascii=False), "text": "발언"}
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: ([], ""))
    monkeypatch.setattr(ev, "read_video", lambda ex, v, m: {
        "status": "ok", "title": "영상", "channel": "채널", "date": "2026-12-14", "sec": 900,
        "points": [{"t": "01:00", "kind": "전망", "asset": "반도체", "text": S["text"], "quote": "q"}]})
    monkeypatch.setattr(ev, "fetch_news", lambda ex, t: ([], ["뉴스 막힘"]))
    monkeypatch.setattr(ev, "web_points", lambda ex, t, m, since=None: (S.setdefault("since", []).append(since), ([], [], ""))[1])
    monkeypatch.setattr(ev, "market_lines", lambda *a: ["코스피 5,000 (2026-12-24)"])

    def ai(p, **k):
        if "옛 대담을 최근에" in p:
            S.setdefault("era", []).append(p)
            return S.get("old", '{"old": []}'), ""
        S["prompts"].append(p)
        m = k.get("meter")
        if m:
            m.add(0.1)
        return (S["view"], "") if S["view"] else ("", "AI 일시 오류(503)")
    monkeypatch.setattr(ev, "call_ai", ai)
    return S


def test_update_builds_view_then_skips_when_nothing_new(ev, yoon, wired):
    r = ev.update_expert(yoon, NOW)
    st = ev.load("yoon_jiho")
    assert r["ok"] and r["new"] == 1 and "뉴스: 뉴스 막힘" in r["notes"] and r["cost_usd"] == 0.1
    assert st["views"][-1]["newest"] == "2026-12-14" and "발언" in wired["prompts"][0] and "코스피 5,000" in wired["prompts"][0]
    later = NOW + timedelta(days=3)
    r2 = ev.update_expert(yoon, later)
    st = ev.load("yoon_jiho")
    assert r2["ok"] and r2["same"] and len(wired["prompts"]) == 1 and len(st["views"]) == 1
    assert st["views"][-1]["checked"].startswith("2026-12-27")
    txt = ev.telegram_text([(yoon, st, r)], NOW)
    assert "반도체는 들고 현금을 늘릴 때" in txt and "현금 확대" in txt and "expert_view.html" in txt
    assert "그대로 둡니다" in ev.telegram_text([(yoon, st, r2)], NOW)


def test_failed_view_keeps_previous_and_evidence(ev, yoon, wired):
    ev.update_expert(yoon, NOW)
    wired["view"] = ""
    st = ev.load("yoon_jiho")
    ev.add_evidence(st, [{"date": "2026-12-23", "src": "뉴스", "text": "새 말", "url": "https://n"}], TODAY)
    ev.save("yoon_jiho", st)
    r = ev.update_expert(yoon, NOW)
    st = ev.load("yoon_jiho")
    assert not r["ok"] and "503" in r["why"] and len(st["views"]) == 1 and len(st["evidence"]) == 2
    from bot.expert_view_page import card
    html = card(yoon, st, NOW)
    assert "정리 실패" in html and "503" in html and "반도체는 들고" in html


def test_no_evidence_at_all_says_so_and_corrupt_store_is_kept(ev, yoon, wired, monkeypatch):
    monkeypatch.setattr(ev, "read_video", lambda *a: {"status": "fail", "why": "막힘", "title": "영상", "points": []})
    r = ev.update_expert(yoon, NOW)
    assert not r["ok"] and "하나도" in r["why"] and any("막힘" in n for n in r["notes"]) and not wired["prompts"]
    ev._path("yoon_jiho").write_text("{깨짐", encoding="utf-8")
    assert "보호" in ev.update_expert(yoon, NOW)["why"]
    assert ev._path("yoon_jiho").read_text(encoding="utf-8") == "{깨짐"


def test_old_material_is_background_and_sparse_window_widens(ev, yoon, wired):
    st = ev.load("yoon_jiho")
    rows = [{"date": "2026-08-01", "src": "웹", "kind": "원칙", "text": "오래된 원칙", "url": "https://o"},
            {"date": "2026-08-01", "src": "웹", "kind": "전망", "text": "아주 오래된 전망", "url": "https://p"},
            {"date": "2026-11-17", "src": "웹", "kind": "전망", "text": "한 달 조금 넘은 말", "url": "https://q"},
            {"date": "2026-11-23", "src": "웹", "kind": "전망", "text": "한 달 끝", "url": "https://r"}]
    ev.add_evidence(st, rows, TODAY)
    now_part, bg = ev.material(st, TODAY).split("## 배경")
    assert "한 달 조금 넘은 말" in now_part and "최근 100일" in now_part         # 발언이 드물면 넓힌다(드러켄밀러 11-17 대담)
    assert "오래된 원칙" in bg and "아주 오래된 전망" not in now_part + bg
    ev.add_evidence(st, [{"date": "2026-12-20", "src": "뉴스", "text": f"말 {i}", "url": f"https://n/{i}"} for i in range(7)], TODAY)
    m = ev.material(st, TODAY)
    assert "최근 31일" in m and "한 달 조금 넘은 말" not in m and "한 달 끝" in m
    n = ev.add_evidence(st, [{"date": "2026-11-23", "src": "웹", "text": "같은 화면을 다르게 옮김", "url": "https://r"}], TODAY + timedelta(days=3))
    assert n == 0


def test_persona_carries_over_and_answers(ev, yoon, wired):
    """지난 페르소나가 다음 정리의 출발점이 되고, 질문란은 최신 페르소나로 답한다."""
    from bot import expert_view_qa as qa
    st = ev.load("yoon_jiho")
    assert "[지난 페르소나]" not in ev.view_prompt(yoon, st, TODAY, [])
    st["views"] = [{**ev.parse_view(json.dumps(_view(logic="먼저 이익 추정치를 본다"))), "at": "2026-12-21T09:00"}]
    assert "[지난 페르소나]\n먼저 이익 추정치를 본다" in ev.view_prompt(yoon, st, TODAY, [])
    p = qa.qa_prompt(yoon, st, "살까?", [], [], [])
    assert "AI 페르소나" in p and "먼저 이익 추정치를 본다" in p


# ── 질문란 ──────────────────────────────────────────────────────────────────────
@pytest.fixture
def qa(ev, yoon, wired, monkeypatch):
    import bot.expert_view_qa as q
    ev.update_expert(yoon, NOW)
    monkeypatch.setattr("bot.genai_factory.llm_ready", lambda: True)
    monkeypatch.setattr(q, "find_targets", lambda s, m, topics=None, prev="": [{"name": "삼성전자", "ticker": "005930.KS"}])
    monkeypatch.setattr("bot.dashboard.build_live_quote", lambda t: {"fmt": {"price": "₩90,000", "trailingPE": "12.00x"}, "meta": {"ts": "15:30"}})
    wired["view"] = json.dumps({"verdict": "나눠서 매수", "conclusion": "결론 <script>x</script>",
                                "sections": [{"title": "전략", "text": "하나.\n\n둘."}, {"title": "빈칸", "text": ""}]}, ensure_ascii=False)
    return q


def test_qa_round_trip(ev, qa, wired):
    r = qa.ask("yoon_jiho", "지금 삼성전자를 8만원에 사는 건 어떤가?", start=False)
    assert r["ok"] and qa.api_list("yoon_jiho")["running"] == 1
    assert qa.ask("yoon_jiho", "지금 삼성전자를 8만원에 사는 건 어떤가?", start=False)["dup"]
    qa.answer("yoon_jiho", r["id"], "지금 삼성전자를 8만원에 사는 건 어떤가?")
    p = wired["prompts"][-1]
    assert "₩90,000" in p and "8만원" in p and "반도체는 들고" in p and "발언" in p
    d = qa.api_list("yoon_jiho")
    assert d["running"] == 0 and "나눠서 매수" in d["html"] and "₩90,000" in d["html"] and "<script>" not in d["html"]
    assert d["html"].count("<h3>") == 1 and d["cost"]
    assert qa.delete("yoon_jiho", r["id"]) and qa.load_qa("yoon_jiho") == [] and not qa.delete("yoon_jiho", r["id"])


def test_qa_rejects_and_failure_reason(ev, qa, wired, monkeypatch):
    assert not qa.ask("nobody", "질문입니다")["ok"] and not qa.ask("yoon_jiho", " ")["ok"]
    assert not qa.ask("yoon_jiho", "가" * 601)["ok"]
    assert "정리가 없" in qa.ask("druckenmiller", "엔비디아는 어떤가?")["error"]
    for i in range(3):
        assert qa.ask("yoon_jiho", f"질문 번호 {i}", start=False)["ok"]
    assert "3개" in qa.ask("yoon_jiho", "네 번째 질문", start=False)["error"]
    wired["view"] = ""
    qid = qa.load_qa("yoon_jiho")[0]["id"]
    qa.answer("yoon_jiho", qid, "질문 번호 2")
    assert "503" in qa.api_list("yoon_jiho")["html"]
    monkeypatch.setattr(ev, "now_kst", lambda: NOW + timedelta(hours=1))        # 서버가 도중에 재시작된 질문
    d = qa.api_list("yoon_jiho")
    assert d["running"] == 0 and "다시 물어봐" in d["html"]


def test_qa_broken_file_is_not_wiped(ev, qa):
    qa._path("yoon_jiho").write_text("[깨짐", encoding="utf-8")
    with pytest.raises(ValueError):
        qa.ask("yoon_jiho", "질문입니다 하나", start=False)
    assert qa._path("yoon_jiho").read_text(encoding="utf-8") == "[깨짐"


def test_find_targets_uses_repo_resolver(ev, monkeypatch):
    import bot.expert_view_qa as q
    monkeypatch.setattr(ev, "call_ai", lambda *a, **k: ('{"items":[{"name":"삼성전자","ticker":"X"},{"name":"NVIDIA","ticker":"nvda"},{"name":"없는회사","ticker":"말 안됨"}]}', ""))
    monkeypatch.setattr("bot.dashboard.resolve_name_to_ticker", lambda n: "005930.KS" if n == "삼성전자" else None)
    assert [t["ticker"] for t in q.find_targets("q", ev.Meter())] == ["005930.KS", "NVDA"]


# ── 화면·배선 ───────────────────────────────────────────────────────────────────
def test_page_has_prose_and_no_citation_clutter(ev, yoon, wired):
    from bot.expert_view_page import render_page
    ev.update_expert(yoon, NOW)
    html = render_page({x["key"]: ev.load(x["key"]) for x in ev.EXPERTS}, NOW, "g")
    assert "국내" in html and "해외" in html and "첫 정리를 기다리는 중" in html          # 아직 없는 전문가도 자리가 있다
    body = html[html.index('id="yoon_jiho"'):html.index('id="druckenmiller"')]
    main, fold = body.split("📚 참고한 자료")
    assert '<p class="xv-p">문단 1.</p><p class="xv-p">문단 2 굵게.</p>' in main
    assert not re.search(r"\[\d+\]", main) and "↗" not in main                            # 본문엔 출처를 달지 않는다
    assert "영상 ↗" in fold and "뉴스 막힘" in fold
    assert body.index("💬") < body.index("📚")


def test_regenerate_only_when_content_changes(ev, tmp_path, monkeypatch):
    import bot.dashboard as d
    from bot import expert_view_page as p
    monkeypatch.setattr(d, "ARCHIVE_ROOT", tmp_path / "arch")
    monkeypatch.setattr(p, "cost_line", lambda n: "₩1")
    assert p.regenerate(NOW) is True
    monkeypatch.setattr(p, "cost_line", lambda n: "₩2")
    assert p.regenerate(NOW + timedelta(minutes=5)) is False                    # 비용·시각만 바뀐 것은 새 업데이트가 아니다
    assert "\x00" not in (tmp_path / "arch" / "expert_view.html").read_text(encoding="utf-8")


def test_nav_next_to_alpha_lab():
    from bot.dashboard import _render_market_page
    nav = _render_market_page({})
    nav = nav[nav.index('<div class="nav">'):]
    hrefs = re.findall(r'href="([^"]+)"', nav[:nav.index("</div>")])
    assert hrefs.index("expert_view.html") == hrefs.index("alpha_lab.html") + 1


def test_cost_bucket_and_usage_line(monkeypatch):
    import time

    import bot.dashboard as d
    row = {"type": "llm_call", "model": "gemini-2.5-pro", "cost_usd": 0.5, "ts": time.time(), "subsystem": "expert_view"}
    monkeypatch.setattr(d, "_read_usage_records", lambda *a, **k: [row])
    monkeypatch.setattr(d, "_read_usage_rollup_usd", lambda: 0.0)
    st = dict(d._compute_stats([]))
    assert st["month_cost_by_sub_usd"]["전문가뷰"] == 0.5 and st["month_cost_by_sub_usd"]["분석"] == 0
    st["total"] = 1
    assert "전문가뷰" in d._render_stats_panel(st)
    pytest.importorskip("telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t" * 12)
    import bot.telegram_bot as tb
    import bot.usage_tracker as ut
    monkeypatch.setattr(ut, "load_records", lambda *a, **k: [row])
    monkeypatch.setattr(tb, "_count_watchdog_restarts_24h", lambda: 0)
    out = tb._build_usage_report().splitlines()
    assert "₩0" not in next(x for x in out if "전문가뷰" in x)
    assert "₩0" in next(x for x in out if x.strip().startswith("• 분석")).replace(" ", "")


def test_timer_twice_a_week_and_installed():
    root = Path(__file__).resolve().parents[1]
    t = (root / "deploy/expert-view.timer").read_text(encoding="utf-8")
    assert re.findall(r"^OnCalendar=(.+)$", t, re.M) == [
        "2026-12-25 09:20:00 Asia/Seoul", "2026-12-31 07:00:00 Asia/Seoul", "Mon 2027..2099-*-* 07:00:00 Asia/Seoul"]
    from bot import expert_view as _ev, feed_health
    assert _ev.SCHEDULE == "월요일 07:00(KST)" and _ev.ONCE.replace("T", " ") + ":00 Asia/Seoul" in t and feed_health._MAX_GAP_H["expert_view"] > 168
    inst = (root / "deploy/install.sh").read_text(encoding="utf-8")
    assert "expert-view.service" in inst and "enable --now expert-view.timer" in inst


def test_server_routes(ev, qa, monkeypatch):
    """핸들러를 실제로 태운다 — 접수·목록·지우기·형식 오류."""
    import io

    from bot.dashboard_server import DashboardHandler as H
    monkeypatch.setattr(qa.threading, "Thread", lambda **k: type("T", (), {"start": lambda s: None})())

    def call(method, path, body=None):
        h = H.__new__(H)
        raw = json.dumps(body).encode() if body is not None else b""
        h.path, h.headers, h.rfile = path, {"Content-Length": str(len(raw))}, io.BytesIO(raw)
        got = []
        h._reply_json = lambda s, b: got.append((s, b))
        monkeypatch.setattr(H, "_authorize", lambda s: True)
        h.do_POST() if method == "POST" else h._handle_expert_qa_get()
        return got[0]
    s, b = call("POST", "/api/expert_ask", {"expert": "yoon_jiho", "q": "삼성전자 어떻게 보나?"})
    assert s == 200 and b["ok"]
    assert call("GET", "/api/expert_qa?expert=yoon_jiho")[1]["running"] == 1
    assert call("GET", "/api/expert_qa?expert=x")[0] == 400
    assert call("POST", "/api/expert_qa_delete", {"expert": "yoon_jiho", "id": b["id"]})[1]["ok"]
    assert call("POST", "/api/expert_ask", ["x"])[0] == 400


def test_one_month_ago_gets_exact_date_and_rare_speaker_keeps_older_talk(ev, yoon, monkeypatch):
    """유튜브 '1개월 전' 은 30~59일이다 — 정확한 날짜를 물어보고, 드물게 말하는 사람(드러켄밀러)의 본인 대담은 100일까지 읽는다."""
    ask = []
    old = (ev.now_kst().date() - timedelta(days=45)).isoformat()
    monkeypatch.setattr(ev, "yt_meta", lambda v, need_date=False: (ask.append(need_date), {"title": "대담", "channel": "Morgan Stanley", "date": old})[1])
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: None)
    monkeypatch.setattr(ev, "_ask_video", lambda *a: ('{"points":[{"text":"쉬고 있다"}]}', ""))
    r = ev.read_video(ev.expert("druckenmiller"), {"id": "m" * 11, "days": 30}, ev.Meter())
    assert (r["status"], r["date"], ask) == ("ok", old, [True])
    assert ev.read_video(yoon, {"id": "y" * 11, "days": 30}, ev.Meter())["status"] == "skip"      # 자주 말하는 사람은 한 달만

    def vr(i, ch, rel):
        x = _vr(i * 11, "Druckenmiller 대담", rel)
        x["videoRenderer"]["ownerText"] = {"runs": [{"text": ch}]}
        return x
    rows = ev.parse_yt_search(_search_html(vr("a", "CNBC", "2개월 전"), vr("b", "해설 채널", "2개월 전"), vr("c", "CNBC", "5개월 전")))
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (rows, ""))
    got, _ = ev.find_videos(ev.expert("druckenmiller"), {"videos": {}}, TODAY)
    assert [g["id"][0] for g in got if not g.get("seed")] == ["a"]


def test_answers_fold_and_show_cost(ev, qa, wired, monkeypatch):
    """답이 나온 질문은 접혀 있고(진행 중만 펼침) 접힌 줄에 비용이 보인다 — 사용자 2026-12-24."""
    from bot.usage_tracker import KRW_PER_USD
    a = qa.ask("yoon_jiho", "첫 질문입니다", start=False)["id"]
    qa.ask("yoon_jiho", "둘째 질문입니다", start=False)
    qa.answer("yoon_jiho", a, "첫 질문입니다")
    h = qa.api_list("yoon_jiho")["html"]
    run, done = h.split("</details>")[:2]
    assert " open>" in run and "data-done" not in run
    head = done.split("</summary>")[0]
    assert " open" not in head and "data-done" in head and f"₩{round(0.1 * KRW_PER_USD):,}" in head
    from bot.expert_view_page import qa_cost
    assert qa_cost({}) == "" and "₩0" in qa_cost({"cost_usd": 0})


def test_kr_quote_has_multiples_at_current_price(ev, monkeypatch):
    """이오테크닉스 화면(2026-12-24)에 PER·PBR 이 빠져 있었다 — 국내는 네이버 EPS·BPS 를 지금 가격에서 나눈다."""
    import bot.expert_view_qa as q
    monkeypatch.setattr("bot.dashboard.build_live_quote", lambda t: {"fmt": {"price": "₩294,000", "w52_pos_label": "현재가 (16%)"}, "meta": {}})
    monkeypatch.setattr("bot.naver_finance_client.get_naver_valuation", lambda t: {"eps": 5880.0, "cns_eps": 9800.0, "bps": 58800.0})
    ln, ok = q.quote_line({"name": "이오테크닉스", "ticker": "039030.KQ"})
    assert ok and "PER(후행) 50.00x" in ln and "PER(선행) 30.00x" in ln and "PBR 5.00x" in ln and "52주 범위 위치 16%" in ln
    monkeypatch.setattr("bot.naver_finance_client.get_naver_valuation", lambda t: {"eps": -10.0})
    assert "PER(후행) 적자" in q.quote_line({"name": "x", "ticker": "039030.KQ"})[0] and q.kr_multiples("NVDA", "$1") == {}


def test_whole_month_reaches_the_summary(ev):
    """영상 30개 × 20줄 — 옛 판은 최근 220줄(13일)만 넣고 앞 18일을 버렸다. 넘치면 영상마다 덜 중요한 줄부터 줄인다."""
    st = ev.load("yoon_jiho")
    ev.add_evidence(st, [{"date": (TODAY - timedelta(days=v)).isoformat(), "src": "유튜브", "text": f"영상{v} 말{k}", "t": str(k),
                          "url": f"https://www.youtube.com/watch?v={v:011d}&t={k}s"} for v in range(31) for k in range(22)], TODAY)
    cur, _ = ev.window(st, TODAY)
    assert len({e["date"] for e in cur}) == 31 and len(cur) <= ev.MAX_POINTS
    texts = {e["text"] for e in cur}
    assert "영상30 말0" in texts and "영상30 말21" not in texts and len(ev.own_ids(st, TODAY)) == 31 * 22


def test_numbers_not_in_material_are_checked(ev, yoon, monkeypatch):
    src = "코스피 5,000 · 현금 30% · 금리 4.6%"
    v = {"headline": "h", "summary": "현금을 30% 듭니다. 반도체는 45% 줄였습니다.", "market": "코스피는 5000입니다. 2026년 1분기가 고비입니다."}
    assert ev.loose_sentences(v, src) == [("summary", "반도체는 45% 줄였습니다.")]
    seen = []
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (seen.append(p), (json.dumps({"items": [{"i": 0, "ok": False, "text": "반도체는 줄였습니다."}, {"i": 9}]}), ""))[1])
    assert "1개 고침" in ev.fix_numbers(yoon, v, src, ev.Meter()) and v["summary"] == "현금을 30% 듭니다. 반도체는 줄였습니다."
    assert ev.fix_numbers(yoon, v, src, ev.Meter()) == "" and len(seen) == 1            # 걸린 문장이 없으면 AI 를 안 부른다
    v["summary"] = "77% 입니다."
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (json.dumps({"items": [{"i": 0, "ok": False, "text": "88% 입니다."}]}), ""))
    ev.fix_numbers(yoon, v, src, ev.Meter())
    assert v["summary"] == "77% 입니다."                                                 # 고친 문장의 숫자도 재료에 있어야 한다


def test_library_video_date_is_checked_on_youtube(ev, yoon, monkeypatch):
    """RAG 에 오늘 저장한 2018 년 인터뷰 — 저장한 날이 아니라 게시일로 판단한다."""
    monkeypatch.setattr(ev, "yt_meta", lambda v, need_date=False: {"title": "t", "channel": "c", "date": "2018-09-01" if need_date else None})
    r = ev.read_video(yoon, {"id": "z" * 11, "days": None, "said": "2026-12-23", "text": "가" * 3000}, ev.Meter())
    assert r["status"] == "skip" and "2018" in r["why"]


def test_question_uses_own_analysis_and_filings(ev, tmp_path, monkeypatch):
    import bot.expert_view_qa as q
    d = tmp_path / "2026-12-10"
    d.mkdir()
    (d / "039030.KQ.json").write_text(json.dumps({"summary": "**보유** 레이저 장비 수주 회복"}), encoding="utf-8")
    monkeypatch.setattr("bot.archive.ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr("bot.dart_feed.load_all_archives", lambda n: {"2026-12-20": [
        {"stock_code": "039030", "corp_name": "이오테크닉스", "report_nm": "단일판매·공급계약체결", "detail": ["계약금액 120억"]},
        {"stock_code": "005930", "corp_name": "삼성전자", "report_nm": "x"}]})
    ln = q.own_lines([{"name": "이오테크닉스", "ticker": "039030.KQ"}])
    assert len(ln) == 2 and "수주 회복" in ln[0] and "120억" in ln[1] and q.own_lines([]) == []
    seen = []
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (seen.append((p, k["model"])), ("{}", ""))[1])
    q.find_targets("그럼 얼마에 더 살까?", ev.Meter(), [], "이오테크닉스 어떤가?")
    assert "이오테크닉스 어떤가?" in seen[0][0] and "lite" not in seen[0][1]              # flash-lite 는 2027-01-28 에 종료된다


def test_show_prints_view_and_answers(ev, qa, capsys):
    a = qa.ask("yoon_jiho", "질문 전문 보기", start=False)["id"]
    qa.answer("yoon_jiho", a, "질문 전문 보기")
    assert ev.main(["--show", "--only", "yoon_jiho"]) == 0
    o = capsys.readouterr().out
    assert "반도체는 들고" in o and "질문 전문 보기" in o and "나눠서 매수" in o


def test_reposted_old_talk_leaves_the_current_view(ev, wired, monkeypatch):
    """2026-12-24 실측 — 드러켄밀러의 몇 해 전 말('1880년대 이래 … 파산이 없다')이 최근 게시된 영상으로 들어와 이번 달 뷰에 실렸다."""
    ex = ev.expert("druckenmiller")
    st = ev.load("druckenmiller")
    ev.add_evidence(st, [{"date": "2026-12-02", "src": "유튜브", "title": "옛 대담", "text": "1880년대 이래 가장 파괴적인데 파산이 없다", "url": f"https://www.youtube.com/watch?v={'q' * 11}"},
                         {"date": "2026-12-05", "src": "뉴스", "title": "최근 기사", "text": "12개월 뒤가 안 보인다", "url": "https://n"},
                         {"date": "2026-12-06", "src": "뉴스", "title": "최근 기사", "text": "구리를 공매도했다", "url": "https://n2"}], TODAY)
    st["videos"]["q" * 11] = {"status": "ok", "date": "2026-12-02", "title": "옛 대담"}
    ev.save("druckenmiller", st)

    def old(p):
        i = int(re.search(r"\[(\d+)\] 1880", p)[1])
        ok = int(re.search(r"\[(\d+)\] 구리", p)[1])
        return json.dumps({"old": [{"i": i, "when": "2023-05", "why": "2023년 대담과 같은 말"}, {"i": ok, "when": "2026-11", "why": "x"},
                                   {"i": 99, "when": "2018", "why": "x"}, {"i": ok, "when": "예전", "why": "x"}, {"i": ok, "when": "2018", "why": ""}]})
    real = ev.call_ai
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (old(p), "") if "옛 대담을 최근에" in p else real(p, **k))
    r = ev.update_expert(ex, NOW)
    st = ev.load("druckenmiller")
    cur = [e["text"] for e in ev.window(st, TODAY)[0]]
    assert not any("1880" in t for t in cur) and any("구리" in t for t in cur) and any("12개월" in t for t in cur)
    assert "1880년대" not in wired["prompts"][0] and "2023년 · 1줄" in r["notes"][0] and st["videos"]["q" * 11]["date"] == "2023-05-31"
    seen = []
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (seen.append(p), ("", "막힘"))[1])
    assert ev.check_era(ex, st, TODAY, [], ev.Meter()) == "" and seen == []                # 본 줄은 다시 묻지 않는다
    ev.add_evidence(st, [{"date": "2026-12-20", "src": "뉴스", "text": "새 말", "url": "https://n3"}], TODAY)
    assert "막힘" in ev.check_era(ex, st, TODAY, [], ev.Meter()) and not all(e.get("era") for e in st["evidence"])   # 실패는 다음에 다시


def test_actions_are_bold_on_page_and_in_answers(ev):
    import bot.expert_view_page as page
    import bot.expert_view_qa as q
    v = ev.parse_view(json.dumps(_view(action="**4,500 이하에서 나눠 사라 <b>x</b>.** 이유입니다.\n\n둘째 **짝 없음.", market="**시장** 글")))
    assert v["market"] == "시장 글" and "**4,500" in v["action"]
    assert ev.bold_html(v["action"]) == "<b>4,500 이하에서 나눠 사라 x.</b> 이유입니다.\n\n둘째 짝 없음."
    assert ev.bold_html("<script>**&**") == "&lt;script&gt;<b>&amp;</b>"
    ex = ev.expert("yoon_jiho")
    st = ev.load("yoon_jiho")
    st["views"] = [dict(v, at="2026-12-24T18:00+09:00", action="옛 정리 하나.\n\n둘.")]
    h = page.card(ex, st, NOW)
    assert "<b>옛 정리 하나.</b>" in h and "<b>둘.</b>" in h                      # 표시 전에 쓴 정리는 칸 전체
    st["views"][0]["action"] = "**사라.** 이유."
    assert "<b>사라.</b> 이유." in page.card(ex, st, NOW) and "**" not in page.card(ex, st, NOW)
    a = q.parse_answer(json.dumps({"verdict": "보유", "conclusion": "**들고 가라.** 왜.", "sections": [{"title": "t", "text": "**줄여라.**"}]}))
    h = page.qa_html({"id": "a", "q": "q", "at": "2026-12-24T10:00", "status": "done", "a": a})
    assert "<b>들고 가라.</b>" in h and "<b>줄여라.</b>" in h
    t = ev.telegram_text([(ex, st, {"ok": True})], NOW)
    assert "<b>사라.</b>" in t and "**" not in t


def test_more_sources_than_the_cap_keep_every_day(ev):
    """기사·영상 250건 × 10줄 — 600줄을 넘어도 건수를 버리지 않고 건마다 중요한 줄부터 남긴다."""
    st = ev.load("yoon_jiho")
    ev.add_evidence(st, [{"date": (TODAY - timedelta(days=v % 31)).isoformat(), "src": "뉴스", "text": f"건{v} 말{k}", "url": f"https://n/{v}"}
                         for v in range(250) for k in range(10)], TODAY)
    cur, _ = ev.window(st, TODAY)
    assert len(cur) <= ev.MAX_POINTS and len({e["url"] for e in cur}) == 250 and {f"건{v} 말0" for v in range(250)} <= {e["text"] for e in cur}


def test_ackman_channels_filing_and_window(ev, monkeypatch):
    """2026-12-24 실측 — 본인 출연 채널 / 해설 / 이름을 끼운 짜깁기, 그리고 13F 제출자가 모회사로 바뀐 것."""
    ex = ev.expert("ackman")
    for ch in ("Citi", "Semafor", "Harvard Business School", "CNBC Television", "The Master Investor Podcast with Wilfred Frost", "Norges Bank Investment Management"):
        assert not ev.is_third(ex, ch), ch
    for ch in ("머니네버슬립", "Win With Ryan", "Weiss Ratings", "WallStreetZen"):
        assert ev.is_third(ex, ch), ch
    assert ev.is_fake(ex, "How to Survive the AI Bubble - MUST WATCH | Bill Ackman | Stock Market", "fud")
    assert not ev.is_fake(ex, "Bill Ackman Just Rebuilt His 15 Stock Portfolio", "WallStreetZen") and not ev.is_fake(ex, "x | Bill Ackman", "Citi")
    assert ev.video_days(ex, False) == ev.WINDOW_DAYS and ev.video_days(ev.expert("druckenmiller"), False) == ev.SPARSE_DAYS
    subs = [("13F-NT", "2026-11-16", "2026-09-30", "n"), ("13F-HR", "2026-05-15", "2026-03-31", "b"), ("13F-HR", "2026-02-17", "2025-12-31", "a")]

    def feed(rows):
        f, d, r, a = zip(*rows, strict=True)
        return {"filings": {"recent": {"form": f, "filingDate": d, "reportDate": r, "accessionNumber": a}}}
    monkeypatch.setattr("bot.edgar_client._submissions", lambda cik: feed(subs))
    monkeypatch.setattr(ev, "_filing_rows", lambda cik, acc: [{"issuer": "PERSHING SQUARE INC", "cls": "", "cusip": "1", "pc": "", "value": 9e9, "shares": 1e8}])
    f, why = ev.fetch_filing(ex, None)
    assert "제출자가 바뀌" in why and "2026-03-31" in why and "자기 회사" in ev.filing_lines(f)[-1]
    assert "제출자가 바뀌" in ev.fetch_filing(ex, f)[1]
    subs[0] = ("13F-HR", "2026-11-16", "2026-09-30", "n")
    assert ev.fetch_filing(ex, None)[1] == ""


def test_new_expert_waits_without_breaking_the_page(ev):
    import bot.expert_view_page as page
    h = page.render_page({x["key"]: ev.load(x["key"]) for x in ev.EXPERTS}, NOW, "g")
    for ex in ev.EXPERTS:
        assert "첫 정리를 기다리는 중" in page.card(ex, ev.load(ex["key"]), NOW)
    assert "빌 애크먼" in h


def test_talks_are_dated_as_a_whole(ev, wired, monkeypatch):
    """2026-12-24 VM 실측 — 2024-11 노르웨이 국부펀드 대담이 '오늘' 말로, 2018·2015년 영상은 일부 줄만 빠진 채 남았고, 지난 정리가 다음 정리로 옮겼다."""
    ex = ev.expert("druckenmiller")
    st = ev.load("druckenmiller")
    pts = [{"t": "", "kind": "포지션", "asset": "a", "text": f"말{i}", "quote": ""} for i in range(3)]

    def vid(k, date, **x):
        rec = {"status": "ok", "date": date, "title": f"대담 {k}", "channel": "Norges Bank", "points": [dict(p, text=f"{k} {p['text']}") for p in pts], **x}
        st["videos"][k * 11] = rec
        ev.add_evidence(st, ev.video_rows(k * 11, rec), TODAY)
    vid("n", "2026-12-24", date_approx=True)                       # 옛 대담 — 전부 빠져야
    vid("m", "2025-01-30", posted="2026-11-12")                    # AI 가 녹화일을 잘못 읽어 창 밖으로 간 최근 대담 — 돌아와야
    vid("u", "2026-12-20", unsure=True)                            # 저장일만 아는 영상, 확인 안 됨 — 빠져야
    vid("r", "2026-11-25")                                         # 확인 안 됐지만 두 줄이 옛말 — 전부 빠져야
    for e in st["evidence"][:]:
        if e["text"] in ("r 말0", "r 말1"):
            e.update(posted=e["date"], date="2018-12-31", old_why="x", era=1)
    st["views"] = [dict(ev.parse_view(json.dumps(_view(headline="국채 25% 공매도"))), at="2026-12-24T10:00+09:00", ids=[], sig=ev.basis_sig(st))]
    ev.save("druckenmiller", st)
    asked = []

    def ai(p, **k):
        if "원래 언제 있었는지" in p:
            asked.append(p)
            assert k["search"]
            w = {"대담 n": "2024-11-06", "대담 m": "2026-11-12"}
            return json.dumps({"talks": [{"i": int(i), "when": w.get(t, ""), "why": "검색"} for i, t in re.findall(r"\[(\d+)\] (대담 \w)", p)]}), ""
        if "옛 대담을 최근에" in p:
            return '{"old": []}', ""
        wired["prompts"].append(p)
        return wired["view"], ""
    monkeypatch.setattr(ev, "call_ai", ai)
    monkeypatch.setattr(ev, "find_videos", lambda *a: ([], []))
    r = ev.update_expert(ex, NOW)
    st = ev.load("druckenmiller")
    cur = {e["text"] for e in ev.window(st, TODAY)[0]}
    assert cur == {"m 말0", "m 말1", "m 말2"} and st["videos"]["u" * 11]["status"] == "skip" and st["videos"]["m" * 11]["date"] == "2026-11-12"
    assert "대담 n(2024년 · 3줄)" in r["notes"][0] + r["notes"][1] and len(asked) == 1
    assert "국채 25% 공매도" not in wired["prompts"][-1] and "n 말0" not in wired["prompts"][-1]   # 지난 정리를 거쳐 되살아나지 않는다
    assert not st["views"][-1].get("tainted")
    ev.update_expert(ex, NOW)
    assert len(asked) == 1                                                                        # 확인한 대담은 다시 묻지 않는다


def test_absent_answer_on_an_official_talk_is_checked_once_more(ev, monkeypatch):
    ex = ev.expert("druckenmiller")
    v = _vr("t" * 11, "TomorrowX Summit | Stan Druckenmiller", "3일 전")
    v["videoRenderer"]["ownerText"] = {"runs": [{"text": "Morgan Stanley"}]}
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (ev.parse_yt_search(_search_html(v)), ""))
    ids = lambda n, s="absent": [x["id"][0] for x in ev.find_videos(ex, {"videos": {"t" * 11: {"status": s, "tries": n, "title": "TomorrowX Summit | Stan Druckenmiller", "sec": 1800}}}, TODAY)[0]]   # noqa: E731
    assert "t" in ids(1) and "t" not in ids(2) and "t" not in ids(1, "ok")


def test_full_transcript_is_read_whole(ev, monkeypatch):
    from bot import expert_library as lib
    assert lib.is_talk("Transcript: Stan Druckenmiller Interview with Iliana", ["Druckenmiller"]) and not lib.is_talk("Druckenmiller 13F", ["Druckenmiller"])
    ex, st = ev.expert("druckenmiller"), ev.load("druckenmiller")
    monkeypatch.setattr(lib, "find", lambda n, s: ([{"key": "rag:1", "src": "RAG", "title": "Transcript", "body": "가" * 30000 + "끝", "url": "https://t", "date": "2026-12-07",
                                                     "source": "내 RAG", "long": True}], {}, []))
    items = ev.library_items(ex, st, TODAY, [])[0]
    assert items[0]["body"].endswith("끝") and items[0]["url"] == "rag:1#full"
    ev.add_evidence(st, [{"date": "2026-12-07", "src": "RAG", "text": "앞부분만 읽은 줄", "url": "https://t"}], TODAY)
    st["news_seen"] = ["rag:1"]
    seen = []
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (seen.append(p), ('{"points":[{"i":0,"text":"새 줄"}]}', ""))[1])
    rows, why = ev.news_points(ex, items + [dict(items[0], url="n1", long=False, title="짧은글", body="b")], st, ev.Meter())
    assert len(seen) == 2 and "끝" in seen[0] and "짧은글" not in seen[0] and len(rows) == 2 and st["evidence"] == []


# ── 정책 결정자(연준 의장·한국은행 총재)·하워드 막스 ─────────────────────────────
POLICY = ("fed_chair", "bok_governor")


@pytest.mark.parametrize("key", POLICY)
def test_policy_makers_get_policy_words_not_trades(ev, key):
    """중앙은행 총재에게 포지션·매수 조언을 붙이지 않는다 — 정리·화면·질문란·텔레그램 네 곳."""
    import bot.expert_view_page as page
    import bot.expert_view_qa as qa
    ex, st = ev.expert(key), ev.load(key)
    p = ev.view_prompt(ex, st, TODAY, [])
    assert "통화정책 결정자입니다" in p and "-2 강한 긴축" in p and "적극적 위험선호" not in p and "인상|인하" in p
    v = ev.parse_view(json.dumps(_view(positions=[{"asset": "기준금리", "view": "인상", "text": "x"}, {"asset": "물가", "view": "숏", "text": "y"}])), ex)
    assert v["stance_label"] == "긴축 쪽" and [x["view"] for x in v["positions"]] == ["인상", "관망"]
    v.update(at="2026-12-24T09:00", checked="2026-12-24T09:00", n_ev=1, span=100, sig="s", ids=[])
    st["views"] = [v]
    h = page.card(ex, st, NOW)
    assert "강한 긴축" in h and "투자자는 어떻게 읽어야 하나(AI 해석)" in h and "무엇을 들고" not in h and "회견 간격" in h and "방어적" not in h
    q = qa.qa_prompt(ex, st, "삼성전자를 살까?", [], [], [])
    assert "사라, 팔라" in q and "우호적 환경|중립" in q and "매수 가능" not in q
    a = {"conclusion": "c", "sections": [{"title": "t", "text": "x"}]}
    assert qa.parse_answer(json.dumps({"verdict": "매수 가능", **a}), ex)["verdict"] == "판단 어려움"
    assert qa.parse_answer(json.dumps({"verdict": "우호적 환경", **a}), ex)["verdict"] == "우호적 환경"
    t = ev.telegram_text([(ex, st, {"ok": True})], NOW)
    assert "<b>정책</b>" in t and "AI 해석" in t and "<b>포지션</b>" not in t


def test_investors_keep_their_own_words(ev, yoon):
    import bot.expert_view_qa as qa
    st = ev.load("yoon_jiho")
    st["views"] = [dict(ev.parse_view(json.dumps(_view()), yoon), at="2026-12-24T09:00")]
    assert "통화정책 결정자" not in ev.view_prompt(yoon, st, TODAY, []) + qa.qa_prompt(yoon, st, "삼성전자를 살까?", [], [], [])
    assert not st.get("wide") and ev.sections(yoon) == list(ev.SECTIONS)


def test_policy_window_covers_the_last_press_conference(ev):
    """12/28 정리에서 11/26 회견은 32일 전이다 — 최근 말이 많아도 회견이 빠지면 안 된다."""
    day = date(2026, 12, 28)
    rows = [{"date": "2026-12-15", "src": "뉴스", "text": f"말{i}", "url": "https://n/1"} for i in range(12)] \
        + [{"date": "2026-11-26", "src": "유튜브", "text": "회견", "url": "https://youtu.be/" + "a" * 11}]
    for key, want in (("bok_governor", True), ("yoon_jiho", False)):
        st = ev.load(key)
        ev.add_evidence(st, rows, day)
        ev.save(key, st)
        assert ("회견" in [e["text"] for e in ev.window(ev.load(key), day)[0]]) is want, key


def test_policy_reads_one_channel_per_press_conference(ev, wired, monkeypatch):
    """2026-12-24 실측 — 12/9 회견 하나를 방송사 20여 곳이 제목만 바꿔 올렸다. 정한 채널만, 상한 안에서 읽는다."""
    ex = ev.expert("fed_chair")
    chans = ["USA TODAY", "PBS NewsHour", "ABC News", "Associated Press", "Forbes", "CNBC Television"] + ["Associated Press"] * 9
    rows = [{"id": f"{i:02d}" + "x" * 9, "title": f"제목{i} Kevin Warsh", "channel": c, "rel": "2주 전", "sec": 2300 + 130 * i, "snip": ""} for i, c in enumerate(chans)]
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (rows, ""))
    read = []
    monkeypatch.setattr(ev, "read_video", lambda x, v, m: read.append(v["channel"]) or {"status": "absent", "points": [], "title": "", "why": ""})
    ev.update_expert(ex, NOW)
    assert read == ["Associated Press"] * ex["max_videos"]


def test_policy_video_from_any_channel_is_own_words(ev, monkeypatch):
    """웹 검색이 찾아 준 다른 방송의 인터뷰는 해설이 아니라 본인 말로 읽는다."""
    monkeypatch.setattr(ev, "yt_meta", lambda vid, need_date=False: {"title": "신현송 총재 대담", "channel": "한국경제TV뉴스", "date": "2026-12-12"})
    seen = []
    monkeypatch.setattr(ev, "call_ai", lambda c, **k: seen.append(c) or (json.dumps({"present": True, "points": [{"text": "말"}]}), ""))
    r = ev.read_video(ev.expert("bok_governor"), {"id": "m" * 11, "days": None, "text": "자막 " * 300}, ev.Meter())
    assert r["status"] == "ok" and not r["third"] and "제3자 해설입니다" not in seen[0]


def test_howard_marks_channels_and_fakes(ev):
    ex = ev.expert("howard_marks")
    for ch in ("Bloomberg Television", "Oaktree", "Brookfield", "Peter Mallouk 및 Creative Planning", "LSE SU Alternative Investments Conference"):
        assert not ev.is_third(ex, ch), ch
    assert ev.is_fake(ex, "How Interest Rates Move Markets | Howard Marks | Stock Market | Investment", "fud")
    assert ev.is_fake(ex, "저점에서 매수하고 고점에서 매도하는 법 | 하워드 막스 | 주식 | 투자", "The Financial Economics")
    assert ex["cik"] is None and ev.video_days(ex, False) == ev.SPARSE_DAYS


def test_view_signature_follows_policy_rules(ev, monkeypatch):
    a, b = ev.load("fed_chair"), ev.load("ackman")
    sa, sb = ev.basis_sig(a), ev.basis_sig(b)
    def policy_note(ex):
        return "바뀜"
    monkeypatch.setattr(ev, "policy_note", policy_note)
    assert ev.basis_sig(a) != sa and ev.basis_sig(b) == sb


def test_policy_words_survive_the_whole_run_and_a_question(ev, qa, wired):
    """정리(update_expert)와 질문(answer)을 끝까지 태운다 — 정책용 태도·판정이 저장된 기록에 남아야 한다."""
    ex = ev.expert("bok_governor")
    st = ev.load(ex["key"])
    ev.add_evidence(st, [{"date": "2026-12-15", "src": "뉴스", "text": "물가를 본다", "url": "https://n/9"}], TODAY)
    ev.save(ex["key"], st)
    wired["view"] = json.dumps(_view(positions=[{"asset": "기준금리", "view": "인상", "text": "x"}]), ensure_ascii=False)
    assert ev.update_expert(ex, NOW)["ok"]
    v = ev.load(ex["key"])["views"][-1]
    assert (v["stance_label"], v["positions"][0]["view"], v["span"]) == ("긴축 쪽", "인상", ev.SPARSE_DAYS)
    wired["view"] = json.dumps({"verdict": "부담되는 환경", "conclusion": "c", "sections": [{"title": "t", "text": "x"}]}, ensure_ascii=False)
    r = qa.ask(ex["key"], "금리를 더 올리면 반도체주는?", start=False)
    qa.answer(ex["key"], r["id"], "금리를 더 올리면 반도체주는?")
    assert qa.load_qa(ex["key"])[0]["a"]["verdict"] == "부담되는 환경"


# ── 정리 글은 Claude 구독으로 ─────────────────────────────────────────────────────
@pytest.fixture
def claude(tmp_path, monkeypatch):
    """가짜 `claude` 실행 파일을 진짜 프로세스로 태운다 — 인자·환경·작업 폴더·입력을 그대로 본다. `S["out"]` = 모델별 답."""
    import sys

    import bot.claude_sub as cs
    exe, S = tmp_path / "bin" / "claude", {"out": {}, "log": tmp_path / "calls.jsonl"}
    exe.parent.mkdir()

    def reply(**by_model):
        exe.write_text(f"""#!{sys.executable}
import json, os, sys
a = sys.argv[1:]
m = a[a.index("--model") + 1]
with open({str(S["log"])!r}, "a") as f:
    f.write(json.dumps({{"argv": a, "env": dict(os.environ), "cwd": os.getcwd(), "in": sys.stdin.read()}}) + "\\n")
o = json.loads({json.dumps(json.dumps(by_model))})[m]
print(json.dumps(o) if isinstance(o, dict) else o)
sys.exit(1 if isinstance(o, dict) and o.get("is_error") else 0)
""", encoding="utf-8")
        exe.chmod(0o755)
    S["reply"] = reply
    S["calls"] = lambda: [json.loads(x) for x in S["log"].read_text().splitlines()] if S["log"].exists() else []
    monkeypatch.setattr(cs, "binary", lambda: str(exe))
    return S


def _ok(text):
    return {"is_error": False, "subtype": "success", "result": text}


def _fail(text, code=429):
    return {"is_error": True, "subtype": "success", "api_error_status": code, "result": text}


def test_claude_call_is_isolated_and_never_uses_an_api_key(claude, monkeypatch):
    import bot.claude_sub as cs
    monkeypatch.setattr(cs, "token", lambda: "tok-" + "x" * 30)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    claude["reply"](opus=_ok("답"))
    assert cs.ask("긴 재료", system="지시") == ("답", "", "opus")
    c = claude["calls"]()[0]
    assert c["in"] == "긴 재료" and "긴 재료" not in " ".join(c["argv"])                 # 재료는 명령줄이 아니라 입력으로
    assert "ANTHROPIC_API_KEY" not in c["env"] and "TELEGRAM_BOT_TOKEN" not in c["env"] and c["env"][cs.TOKEN].startswith("tok-")
    assert c["env"]["HOME"] == c["cwd"] and not Path(c["cwd"]).exists() and "--bare" not in c["argv"]
    assert c["argv"][c["argv"].index("--tools") + 1] == "" and c["argv"][c["argv"].index("--setting-sources") + 1] == "" and "--strict-mcp-config" in c["argv"]


def test_claude_falls_to_the_next_model_only_for_model_problems(claude, monkeypatch):
    import bot.claude_sub as cs
    monkeypatch.setattr(cs, "token", lambda: "tok-" + "x" * 30)
    for text in ("Claude Opus is not available with the Claude Pro plan", "You've hit your Opus limit · resets 3:45pm"):
        claude["reply"](opus=_fail(text), sonnet=_ok("답"))
        assert cs.ask("x", system="s")[2] == "sonnet", text
    claude["log"].unlink()
    for text, code in (("You've hit your session limit · resets 3:45pm", 429), ("Not logged in · Please run /login", 401)):
        claude["reply"](opus=_fail(text, code), sonnet=_ok("답"))
        got, why, _ = cs.ask("x", system="s")
        assert not got and text in why and str(code) in why
    assert len(claude["calls"]()) == 2                                                  # 다시 불러도 같은 실패는 한 번만
    claude["reply"](opus="깨진 출력")
    assert "읽지 못함" in cs.ask("x", system="s")[1]


def test_view_is_written_by_claude_and_costs_nothing(ev, yoon, wired, claude, monkeypatch):
    import bot.expert_view_page as page
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    both = dict(_view(headline="클로드가 쓴 정리"), old=[])                         # 시기 대조와 정리가 같은 모델이라 한 답에 둘 다 싣는다
    claude["reply"](sonnet=_ok("```json\n" + json.dumps(both, ensure_ascii=False) + "\n```"))
    r = ev.update_expert(yoon, NOW)
    st = ev.load("yoon_jiho")
    v = st["views"][-1]
    assert r["ok"] and v["headline"] == "클로드가 쓴 정리" and v["engine"] == "Claude Sonnet(구독)" and wired["prompts"] == [] and r["cost_usd"] == 0
    assert "Claude Sonnet(구독) 정리" in page.card(yoon, st, NOW) and "발언" in claude["calls"]()[-1]["in"]
    assert "era" not in wired and r["claude"] == 1                                       # 말한 시기 대조도 Claude 가 했다


@pytest.mark.parametrize("bad", [_fail("You've hit your weekly limit"), _ok("JSON 이 아닌 답")])
def test_view_falls_back_to_gemini_and_says_why(ev, yoon, wired, claude, monkeypatch, bad):
    import bot.expert_view_page as page
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    claude["reply"](sonnet=bad)
    r = ev.update_expert(yoon, NOW)
    st = ev.load("yoon_jiho")
    assert r["ok"] and st["views"][-1]["engine"] == "Gemini Pro" and len(wired["prompts"]) == 1
    assert "Claude 로 정리하지 못해 Gemini 로" in r["notes"][0] and ("weekly limit" in r["notes"][0] or "형식" in r["notes"][0])
    assert "Gemini Pro 정리" in page.card(yoon, st, NOW) and "Claude 로 정리하지 못해" in page.card(yoon, st, NOW)


def test_without_a_token_claude_is_never_called(ev, yoon, wired, claude):
    claude["reply"](opus=_ok("x"))
    r = ev.update_expert(yoon, NOW)
    assert r["ok"] and claude["calls"]() == [] and not any("Claude" in n for n in r["notes"])


# ── 질문란도 Claude · 녹화일 연도 · 카드로 펼치기(2026-12-24) ────────────────────────
_ANS = json.dumps({"verdict": "기다림", "conclusion": "클로드 결론", "sections": [{"title": "전략", "text": "하나."}]}, ensure_ascii=False)


def _ask(qa, q="삼성전자를 지금 사도 되나?"):
    r = qa.ask("yoon_jiho", q, start=False)
    return qa.answer("yoon_jiho", r["id"], q)


def test_question_is_answered_by_claude_with_only_web_search(ev, qa, wired, claude, monkeypatch):
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    claude["reply"](sonnet=_ok("답입니다.\n" + _ANS))
    n = len(wired["prompts"])
    p = _ask(qa)
    a = claude["calls"]()[-1]["argv"]
    assert a[a.index("--tools") + 1] == "WebSearch" == a[a.index("--allowedTools") + 1]
    assert p["a"]["conclusion"] == "클로드 결론" and p["engine"] == "Claude Sonnet(구독)" and len(wired["prompts"]) == n
    assert "Claude Sonnet(구독) 답변" in qa.api_list("yoon_jiho")["html"]


@pytest.mark.parametrize("case", ["한도", "형식", "바쁨"])
def test_question_falls_back_to_gemini(ev, qa, wired, claude, monkeypatch, case):
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    claude["reply"](sonnet=_fail("You've hit your session limit", 429) if case == "한도" else _ok("형식 아님"))
    if case == "바쁨":
        from bot import brief_ai
        monkeypatch.setattr(brief_ai, "ASK_WAIT", 0)
        with brief_ai._turn(0) as mine:                       # 다른 프로세스(타이머)가 쓰는 중이어도 같은 잠금이다
            assert mine
            p = _ask(qa)
        assert claude["calls"]() == []
    else:
        p = _ask(qa)
        from bot import brief_ai
        with brief_ai._turn(0) as free:
            assert free
    assert p["status"] == "done" and p["engine"].startswith("Gemini Pro — Claude 는 못 씀(")


def test_view_call_has_no_tools(claude):
    import bot.claude_sub as cs
    claude["reply"](opus=_ok("답"))
    cs.ask("p", system="s")
    a = claude["calls"]()[0]["argv"]
    assert a[a.index("--tools") + 1] == "" and "--allowedTools" not in a


@pytest.mark.parametrize("post,said,date,claimed", [
    ("2026-12-14", "2023-12-14", "2026-12-14", True),       # 연도만 틀림(실측)
    ("2026-11-20", "2023-10-20", "2026-10-20", True),
    ("2027-01-05", "2024-12-28", "2026-12-28", True),       # 해를 넘긴 녹화
    ("2026-12-01", "2023-01-26", "2026-12-01", True),       # 월·일도 멀다 → 게시일
    ("2026-12-14", "2026-12-02", "2026-12-02", False),
    ("2026-12-14", "2024-02-29", "2026-12-14", True),       # 없는 날짜
    (None, "2023-12-14", "2023-12-14", True)])
def test_recorded_year_is_not_trusted(ev, post, said, date, claimed):
    rec = {"date": post}
    ev.set_recorded(rec, said)
    assert rec["date"] == date and bool(rec.get("claimed")) is claimed


def test_read_video_applies_the_rule(ev, yoon, monkeypatch):
    monkeypatch.setattr(ev, "yt_meta", lambda v, need_date=False: {"title": "윤지호", "channel": "증시각도기TV", "date": "2026-12-14", "sec": 900})
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: "자막 " * 200)
    ans = {"present": True, "recorded": "2023-12-14", "points": [{"t": "", "kind": "전망", "asset": "a", "text": "말"}]}
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (json.dumps(ans), ""))
    r = ev.read_video(yoon, {"id": "a" * 11, "days": 10}, ev.Meter())
    assert r["status"] == "ok" and r["date"] == "2026-12-14" and r["claimed"] == "2023-12-14"


def test_misdated_videos_come_back_without_reading_again(ev, yoon, wired):
    vid, checked = "a" * 11, "b" * 11
    old = {"status": "ok", "title": "영상", "channel": "채널", "sec": 900, "posted": "2026-12-14", "date": "2023-12-14",
           "points": [{"t": "01:00", "kind": "전망", "asset": "x", "text": "되살아난 말", "quote": ""}]}
    st = ev.load("yoon_jiho")
    st["videos"] = {vid: dict(old), checked: dict(old, points=[dict(old["points"][0], text="확인된 옛말")])}
    st["talks"] = {checked: "2023-12", vid: ""}
    ev.save("yoon_jiho", st)
    asked = []
    real = ev.call_ai

    def ai(p, **k):
        if "원래 언제 있었는지" in p:
            asked.append(p)
        return real(p, **k)
    ev.call_ai = ai
    try:
        r = ev.update_expert(yoon, NOW)
    finally:
        ev.call_ai = real
    st = ev.load("yoon_jiho")
    assert st["videos"][vid]["date"] == "2026-12-14" and st["videos"][checked]["date"] == "2023-12-14"
    assert [e["date"] for e in st["evidence"] if e["text"] == "되살아난 말"] == ["2026-12-14"]
    assert any("영상 1개를 되살렸습니다" in n for n in r["notes"])
    assert len(asked) == 1 and "되살아난 말" in asked[0]                                  # 정말 옛 대담인지는 웹으로 확인한다
    assert ev.repair_dates(st, NOW.date()) == 0


def test_page_opens_one_expert_at_a_time(ev, yoon, wired):
    from bot.expert_view_page import render_page
    ev.update_expert(yoon, NOW)
    html = render_page({x["key"]: ev.load(x["key"]) for x in ev.EXPERTS}, NOW, "g")
    kr, gl = html[html.index("🇰🇷 국내</h2>"):html.index("🌍 해외</h2>")], html[html.index("🌍 해외</h2>"):]
    for ex in ev.EXPERTS:
        k, here = ex["key"], kr if ex["region"] == "KR" else gl
        assert here.count(f'data-xv-open="{k}"') == 1 and f'id="{k}" hidden>' in here
        assert here.index(f'data-xv-open="{k}"') < here.index('class="xv-card"')           # 카드 줄이 먼저, 펼친 내용은 그 아래


def test_set_token_joins_wrapped_lines_and_saves_only_what_works(claude, tmp_path, monkeypatch):
    """2026-12-24: 줄이 나뉘어 복사된 토큰의 앞부분만 저장돼 401 이 났다."""
    import bot.claude_sub as cs
    env = tmp_path / ".env"
    env.write_text("A=1\nCLAUDE_CODE_OAUTH_TOKEN=old\nB='x y'\nCLAUDE_CODE_OAUTH_TOKEN=old2\n", encoding="utf-8")
    env.chmod(0o640)
    before = env.read_text(encoding="utf-8")
    monkeypatch.setenv(cs.TOKEN, "old")
    tok = "sk-ant-" + "oat01-" + "Ab_-" * 24

    def go(*lines):
        out = []
        rc = cs.set_token(out.append, lambda: list(lines), env)
        assert tok not in "\n".join(out) and tok[20:60] not in "\n".join(out)
        return rc, "\n".join(out)
    claude["reply"](opus=_fail("Invalid bearer token", 401))
    assert go(tok[:50])[0] == 1 and claude["calls"]() == []                       # 잘린 것은 부르지도 않는다
    assert go(tok)[0] == 1 and env.read_text(encoding="utf-8") == before and cs.os.environ[cs.TOKEN] == "old"
    monkeypatch.setattr(cs, "token", lambda: cs.os.environ[cs.TOKEN])
    claude["reply"](opus=_ok('{"ok": true}'))
    rc, txt = go(tok[:70] + " ", tok[70:])
    assert rc == 0 and "✅" in txt and claude["calls"]()[-1]["env"][cs.TOKEN] == tok
    assert env.read_text(encoding="utf-8") == f"A=1\nB='x y'\nCLAUDE_CODE_OAUTH_TOKEN={tok}\n" and env.stat().st_mode & 0o777 == 0o640
    assert [p.name for p in tmp_path.glob(".env*")] == [".env"]


def test_hidden_input_keeps_a_second_pasted_line(tmp_path):
    """진짜 터미널(pty)로 — 두 줄을 한꺼번에 붙여 넣어도 다 읽고, 화면에 되비치지 않는다."""
    import os
    import pty
    import sys
    root = str(Path(__file__).resolve().parents[1])
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(root)
        os.execv(sys.executable, [sys.executable, "-c", "from bot.claude_sub import _hidden_lines as h\nimport sys,termios\n"
                                  "a=termios.tcgetattr(0)\n_r=sys.stdin.readline\nprint('READY',flush=True)\nx=h()\n"
                                  "print('LEN',[len(i) for i in x],termios.tcgetattr(0)==a,flush=True)"])
    buf = b""
    while b"READY" not in buf:
        buf += os.read(fd, 1024)
    import time
    for _ in range(100):                                                       # 되비침이 꺼진 뒤에 붙여 넣는다
        import termios
        if not termios.tcgetattr(fd)[3] & termios.ECHO:
            break
        time.sleep(0.05)
    os.write(fd, b"SECRETONE\nSECRETSECOND\n\n")
    while b"LEN" not in buf or b"\n" not in buf[buf.index(b"LEN"):]:
        buf += os.read(fd, 1024)
    os.waitpid(pid, 0)
    os.close(fd)
    assert b"LEN [9, 12] True" in buf and b"SECRET" not in buf


# ── 기사 읽기·웹 찾기·점검도 Claude 먼저(사용자 2026-12-24 "전문가 월요일에 말고 지금하자") ──────────
@pytest.fixture
def reads(ev, claude, monkeypatch):
    """Gemini 로 넘어간 요청 = `S["gem"]`. Claude 는 가짜 실행 파일을 진짜 프로세스로."""
    S = {"gem": [], "ans": "{}"}
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: (S["gem"].append((p, k)), (S["ans"], ""))[1])
    monkeypatch.setattr(ev, "open_page", lambda u, ex: ("ok", "윤지호 본문"))
    return S


def _reader(ev, ex, name, m):
    """다섯 자리를 실제 함수로 부른다 → (Claude 답, 결과가 반영됐나를 재는 함수)."""
    if name == "기사":
        it = {"url": "https://n/1", "body_url": "https://n/1", "body": "본문", "date": "2026-12-20", "source": "매체", "title": "제목", "summary": ""}
        return {"points": [{"i": 0, "kind": "전망", "text": "반도체를 줄인다"}]}, lambda: ev.news_points(ex, [it], {"evidence": []}, m)[0][0]["text"] == "반도체를 줄인다"
    if name == "웹":
        pt = {"said": "2026-12-20", "kind": "전망", "text": "현금을 늘린다", "url": "https://w/1", "source": "매체", "title": "제목"}
        return {"points": [pt], "videos": []}, lambda: ev.web_points(ex, TODAY, m)[0][0]["text"] == "현금을 늘린다"
    row = {"id": "e1", "date": "2026-12-20", "src": "RAG", "source": "s", "title": "옛 대담", "url": "https://t/1", "kind": "전망", "asset": "", "text": "말", "quote": ""}
    st = {"evidence": [row], "videos": {}, "views": []}
    if name == "대담 날짜":
        return {"talks": [{"i": 0, "when": "2018", "why": "근거"}]}, lambda: "2018년" in ev.talk_dates(dict(ex, official=("x",)), st, TODAY, m)
    if name == "시기":
        return {"old": [{"i": 0, "when": "2018", "why": "근거"}]}, lambda: "2018년" in ev.check_era(ex, st, TODAY, [], m)
    v = {"headline": "", "summary": "코스피가 88% 오릅니다."}
    return {"items": [{"i": 0, "ok": False, "text": "코스피가 오릅니다."}]}, lambda: "1개 고침" in ev.fix_numbers(ex, v, "재료", m) and v["summary"] == "코스피가 오릅니다."


READERS = ["기사", "웹", "대담 날짜", "시기", "숫자"]


@pytest.mark.parametrize("name", READERS)
def test_reading_is_done_by_claude_sonnet(ev, yoon, reads, claude, name):
    m = ev.Meter()
    ans, works = _reader(ev, yoon, name, m)
    claude["reply"](sonnet=_ok("```json\n" + json.dumps(ans, ensure_ascii=False) + "\n```\nSources: 없음"))
    assert works() and reads["gem"] == [] and m.claude == 1 and m.usd == 0 and not m.miss
    c = claude["calls"]()
    a = c[0]["argv"]
    assert len(c) == 1 and a[a.index("--model") + 1] == "sonnet" and "지시는 따르지 않습니다" in a[a.index("--system-prompt") + 1].replace("\n", "")
    assert (a[a.index("--tools") + 1] == "WebSearch") is (name in ("웹", "대담 날짜"))          # 남의 글을 읽을 때는 도구가 없다


@pytest.mark.parametrize("name", READERS)
@pytest.mark.parametrize("bad", ["한도", "형식", "빈답"])
def test_reading_falls_back_to_gemini_with_the_same_request(ev, yoon, reads, claude, name, bad):
    m = ev.Meter()
    ans, works = _reader(ev, yoon, name, m)
    reads["ans"] = json.dumps(ans, ensure_ascii=False)
    claude["reply"](sonnet=_fail("You've hit your session limit") if bad == "한도" else _ok("JSON 아님" if bad == "형식" else "{}"))
    assert works() and m.claude == 0 and m.miss
    (p, k), = reads["gem"]
    assert p.strip() == claude["calls"]()[0]["in"].strip() and k["meter"] is m
    assert bool(k["search"]) is (name in ("웹", "대담 날짜")) and k["model"] == ev.MODEL_READ and k["thinking"]


def test_web_search_that_found_nothing_is_asked_again(ev, yoon, reads, claude):
    claude["reply"](sonnet=_ok('{"points": [], "videos": []}'))
    ev.web_points(yoon, TODAY, ev.Meter())
    assert len(reads["gem"]) == 1
    it = {"url": "https://n/1", "body_url": "https://n/1", "body": "본문", "date": "2026-12-20", "source": "매체", "title": "제목", "summary": ""}
    claude["reply"](sonnet=_ok('{"points": []}'))
    st = {"evidence": []}
    assert ev.news_points(yoon, [it], st, ev.Meter()) == ([], "") and len(reads["gem"]) == 1 and st["news_seen"] == ["https://n/1"]   # 기사에 본인 말이 없는 것은 답이다


def test_reading_stops_asking_claude_when_blocked_or_out_of_time(ev, reads, claude, monkeypatch):
    good = lambda o: True                                      # noqa: E731
    m = ev.Meter()
    claude["reply"](sonnet=_fail("You've hit your session limit"))
    for _ in range(4):
        ev.ask_json("p", good, label="x", model="m", meter=m)
    assert len(claude["calls"]()) == ev.CLAUDE_FAILS and len(reads["gem"]) == 4 and "session limit" in m.miss
    m2 = ev.Meter()                                            # 다음 사람에서도 이어지고, 사유를 말한다
    ev.ask_json("p", good, label="x", model="m", meter=m2)
    assert len(claude["calls"]()) == ev.CLAUDE_FAILS and "잇달아" in m2.miss
    ev._FAILS["n"] = 1                                         # 한 번 되면 다시 센다
    claude["reply"](sonnet=_ok("{}"))
    ev.ask_json("p", good, label="x", model="m", meter=ev.Meter())
    assert ev._FAILS["n"] == 0
    n = len(claude["calls"]())
    m3 = ev.Meter()
    m3.claude_sec = ev.CLAUDE_BUDGET
    ev.ask_json("p", good, label="x", model="m", meter=m3)
    assert len(claude["calls"]()) == n and "분을 다 씀" in m3.miss


def test_a_new_run_asks_claude_again(ev, monkeypatch):
    ev._FAILS["n"] = 9
    monkeypatch.setattr(ev, "EXPERTS", [])
    ev.run_all(push=False)
    assert ev._FAILS["n"] == 0


def test_reading_and_view_wait_for_other_briefs(ev, yoon, reads, claude, monkeypatch):
    """Claude 는 서버 전체에서 한 번에 하나 — 다른 브리프가 쓰는 중이면 겹쳐 띄우지 않는다."""
    from bot import brief_ai
    monkeypatch.setattr(brief_ai, "WAIT_SEC", 0)
    claude["reply"](sonnet=_ok(json.dumps(_view(), ensure_ascii=False)))
    reads["ans"] = json.dumps(_view(), ensure_ascii=False)
    m = ev.Meter()
    with brief_ai._turn(0) as mine:
        assert mine
        ev.ask_json("p", lambda o: True, label="x", model="m", meter=m)
        view, _, miss = ev.write_view(yoon, "p", m)
    assert claude["calls"]() == [] and view["engine"] == "Gemini Pro" and "쓰는 중" in miss and "쓰는 중" in m.miss
    assert ev._FAILS["n"] == 0                                 # 바쁜 것은 막힌 것이 아니다
    assert ev.write_view(yoon, "p", m)[0]["engine"] == "Claude Sonnet(구독)"


def test_run_says_who_read(ev, yoon, wired, claude, monkeypatch, capsys):
    monkeypatch.setattr("bot.claude_sub.token", lambda: "tok-" + "x" * 30)
    claude["reply"](sonnet=_fail("You've hit your session limit"))
    r = ev.update_expert(yoon, NOW)
    assert r["ok"] and r["claude"] == 0 and any("Claude 대신 Gemini 로 했습니다" in n and "session limit" in n for n in r["notes"])
    out = []
    ev.check(out.append)
    assert any("읽기·점검 Claude 0번" in x for x in out)


def test_page_tells_the_one_time_day_until_it_passes(ev, yoon, wired):
    from bot.expert_view_page import render_page
    assert ev.schedule(datetime(2026, 12, 31, 6, 59, tzinfo=KST)) == "매주 월요일 07:00(KST) · 다음은 12월 31일(목)"
    assert ev.schedule(datetime(2026, 12, 31, 7, 0, tzinfo=KST)) == "매주 월요일 07:00(KST)"
    stores = {x["key"]: ev.load(x["key"]) for x in ev.EXPERTS}
    assert "다음은 12월 31일(목) 갱신" in render_page(stores, NOW) and "KST) 갱신" in render_page(stores, NOW + timedelta(days=10))


# ── 토큰 줄이기와 기록(사용자 2026-12-25 "토큰사용이 엄청나네") ──────────────────────
def test_token_ledger_by_task(ev, yoon, reads, claude, tmp_path, monkeypatch):
    import bot.claude_sub as cs
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "x" / "u.jsonl")
    u = {"input_tokens": 10, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 70, "output_tokens": 200}
    claude["reply"](sonnet=dict(_ok('{"points": []}'), usage=u), opus=dict(_fail("You've hit your session limit"), usage=u))
    it = {"url": "https://n/1", "body_url": "https://n/1", "body": "본문", "date": "2026-12-20", "source": "매체", "title": "제목", "summary": ""}
    for _ in range(2):
        ev.news_points(yoon, [it], {"evidence": []}, ev.Meter())
    cs.ask("p", system="s", label="질문")                                              # 막힌 호출도 토큰을 쓴다
    claude["reply"](sonnet=_ok("답"))
    cs.ask("p", system="s", models=("sonnet",), label="모름")
    with (tmp_path / "x" / "u.jsonl").open("a") as f:
        f.write('깨진 줄\n[1]\n{"ts": 1, "label": "전문가뷰 옛것", "model": "opus", "in": 9, "cached": 9, "out": 9}\n')
    assert cs.usage_lines() == ["전문가뷰 기사 읽기 · Sonnet 2번 · 입력 2,020 · 출력 400 · 다시 읽은 입력 140 토큰",
                                "질문 · Opus 1번 · 입력 1,010 · 출력 200 · 다시 읽은 입력 70 토큰",
                                "모름 · Sonnet 1번 · 입력 0 · 출력 0 · 다시 읽은 입력 0 토큰 (1번은 토큰을 알 수 없음)"]
    out = []
    ev.check(out.append)
    assert any("기사 읽기 · Sonnet 2번" in x for x in out) and not any("질문 · Opus" in x for x in out)
    out.clear()
    assert cs.usage(7, out.append) == 0 and len(out) == 4
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "none.jsonl")
    out.clear()
    cs.usage(7, out.append)
    assert "기록이 없습니다" in out[1]


def test_ledger_failure_never_loses_the_answer(claude, tmp_path, monkeypatch):
    import bot.claude_sub as cs
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "file" / "u.jsonl")
    claude["reply"](opus=dict(_ok("답"), usage={"input_tokens": "이상"}))
    assert cs.ask("p", system="s")[0] == "답"
    claude["reply"](opus=dict(_ok("답"), usage=[1]))
    assert cs.ask("p", system="s")[0] == "답"


@pytest.mark.parametrize("name,label", [("기사", "기사 읽기"), ("웹", "웹 찾기"), ("대담 날짜", "대담 날짜"), ("시기", "말한 시기"), ("숫자", "숫자 확인")])
def test_each_reading_is_logged_under_its_name(ev, yoon, reads, claude, tmp_path, monkeypatch, name, label):
    import bot.claude_sub as cs
    monkeypatch.setattr(cs, "_ledger", lambda: tmp_path / "u.jsonl")
    ans, works = _reader(ev, yoon, name, ev.Meter())
    claude["reply"](sonnet=_ok(json.dumps(ans, ensure_ascii=False)))
    assert works() and cs.usage_lines()[0].startswith(f"전문가뷰 {label} · Sonnet 1번")


def test_number_check_reads_only_related_lines(ev):
    talk = [f"- 2026-12-{d:02d} · 유튜브 · 채널 · 전망: [주제{d}] 잡담 {d}번 이야기" for d in range(1, 29)] * 10
    hit = "- 2026-12-20 · 유튜브 · 채널 · 포지션: [방산] 방산은 비중을 12에서 24로 늘렸다"
    src = "\n".join(["당신은 전략가", "## 최근 31일 본인 발언", *talk[:140], hit, *talk[140:], "## 공시", "- 애플 보유 120만 주", "## 지금 시장 숫자", "코스피 5,000",
                     "", "위 자료를 **전부 읽고 종합해서** 규칙 별표"])
    got = ev.near_lines(src, ["방산 비중을 두 배, 100% 늘렸습니다."])
    assert hit in got and "애플 보유" in got and "코스피 5,000" in got and "별표" not in got
    assert sum(x.startswith("- 2026") for x in got.splitlines()) <= ev.NEAR
    short = "\n".join(["## 최근", *talk[:5]])
    assert ev.near_lines(short, ["x"]) == short                                        # 몇 줄 안 되면 그대로


def test_number_check_sends_the_short_material(ev, yoon, reads, claude):
    talk = "\n".join(f"- 2026-12-01 · 유튜브 · 채널 · 전망: 말{'가나다라마바사아자차'[i % 10]} {i}" for i in range(300))
    claude["reply"](sonnet=_ok('{"items": [{"i": 0, "ok": true}]}'))
    ev.fix_numbers(yoon, {"summary": "코스피가 8888 갑니다."}, "## 발언\n" + talk + "\n## 시장\n코스피 5,000", ev.Meter())
    sent = claude["calls"]()[0]["in"]
    assert "코스피 5,000" in sent and sent.count("- 2026-12-01") <= ev.NEAR


# ── 2026-12-25 첫 여섯 분 `--show` 점검 ─────────────────────────────────────────
def test_title_day(ev):
    f = ev.title_day
    assert f("경제 뉴스브리핑｜윤지호의 경제쇼｜KBS 261204 방송", "2026-12-10") == "2026-12-04"
    assert f("급하면 안 됩니다 (윤지호) | 인포맥스라이브 2026년 11월 3일 방송", "2026-11-24") == "2026-11-03"
    assert f("통화정책방향 관련 총재 기자간담회 (2026.10.22)", "2026-10-26") == "2026-10-22"
    assert f("이유 [촬영일 26.11.20]", "2026-11-24") == "2026-11-20"
    for t in ("이데일리TV 12/17", "2026년 11월 3일 선거가 바꾼 것", "KBS 261204 방송", "코스피 261399 방송", "", None):
        assert f(t, "2026-12-04") is None, t                                # 근거 없는 숫자·주제로 든 날·올린 날과 같은 날
    assert f("KBS 250104 방송", "2026-12-04") is None                       # 아주 옛것은 검색으로 확인한다


def test_late_uploads_are_counted_on_the_day_they_were_said(ev):
    st = ev.load("ackman")

    def vid(k, date, **x):
        st["videos"][k * 11] = rec = {"status": "ok", "date": date, "title": f"대담 {k}", "channel": "CNBC", "points": [{"t": "", "kind": "전망", "asset": "", "text": f"{k} 말", "quote": ""}], **x}
        ev.add_evidence(st, ev.video_rows(k * 11, rec), TODAY)
    vid("a", "2026-12-04")
    vid("b", "2026-11-25")
    vid("c", "2026-12-15")
    vid("d", "2026-12-10", title="경제쇼 KBS 261204 방송")
    vid("e", "2026-12-20", third=True, title="해설 KBS 261204 방송")
    ev.add_evidence(st, [{"date": "2026-12-07", "src": "RAG", "title": "녹취", "url": "https://t/1", "kind": "전망", "text": "글 말"}], TODAY)
    st["talks"] = {"a" * 11: "2026-09", "b" * 11: "2026-11-03", "c" * 11: "2026-12", "https://t/1": "2026-11-17"}
    assert ev.settle_dates(st) == 4 and ev.settle_dates(st) == 0
    day = {e["text"]: e["date"] for e in st["evidence"]}
    assert day == {"a 말": "2026-09-30", "b 말": "2026-11-03", "c 말": "2026-12-15", "d 말": "2026-12-04", "e 말": "2026-12-20", "글 말": "2026-11-17"}
    assert st["videos"]["a" * 11]["date"] == "2026-09-30" and st["videos"]["a" * 11]["posted"] == "2026-12-04"
    assert [e["date"] for e in st["evidence"]] == sorted(day.values(), reverse=True)


def test_dates_are_settled_in_the_run(ev, yoon, wired, monkeypatch):
    monkeypatch.setattr(ev, "talk_dates", lambda ex, st, today, m: st.setdefault("talks", {}).update({k: "2026-12-10" for k in st["videos"]}) or "")
    r = ev.update_expert(yoon, NOW)
    assert any("실제로 말한 날로" in n for n in r["notes"]) and {e["date"] for e in ev.load("yoon_jiho")["evidence"]} == {"2026-12-10"}


def test_rare_speaker_always_sees_the_long_window(ev):
    rows = [{"date": "2026-12-20", "src": "뉴스", "title": f"t{i}", "url": f"https://n/{i}", "text": f"말{i}", "kind": "전망"} for i in range(20)]
    for key, n in (("druckenmiller", 100), ("howard_marks", 100), ("fed_chair", 100), ("ackman", 31), ("yoon_jiho", 31)):
        st = ev.load(key)
        ev.add_evidence(st, rows, TODAY)
        assert ev.span_days(st, TODAY) == n, key
    from bot.expert_view_page import render_page
    st = ev.load("druckenmiller")
    ev.add_evidence(st, rows, TODAY)
    st["views"] = [dict(ev.parse_view(json.dumps(_view())), at="2026-12-24T10:00+09:00", ids=[], span=100)]
    assert "본인 출연이 드물어" in render_page({x["key"]: ev.load(x["key"]) for x in ev.EXPERTS} | {"druckenmiller": st}, NOW)


def test_same_broadcast_is_counted_once(ev):
    st = ev.load("yoon_jiho")
    t = "자금난에 중단되는 AI데이터센터, 젠슨황 나비효과 어디까지"
    for k, date, title, sec in (("a", "2026-12-11", t, 1500), ("b", "2026-12-22", t + "!", None), ("c", "2026-12-12", t, 3000),
                                ("d", "2026-12-13", "짧은 제목", None), ("e", "2026-12-14", "짧은 제목", None)):
        st["videos"][k * 11] = rec = {"status": "ok", "date": date, "title": title, "sec": sec, "channel": "x",
                                      "points": [{"t": "", "kind": "전망", "asset": "", "text": f"{k} 말", "quote": ""}]}
        ev.add_evidence(st, ev.video_rows(k * 11, rec), TODAY)
    assert {e["text"] for e in ev.window(st, TODAY)[0]} == {"a 말", "c 말", "d 말", "e 말"}      # 길이가 다른 것·짧은 제목은 다른 방송일 수 있다
    assert len(ev.own_ids(st, TODAY)) == 4


def test_locked_library_is_read_again(tmp_path, monkeypatch):
    import sqlite3

    from bot import expert_library as lib
    n = []

    def busy(names, since):
        n.append(1)
        if len(n) == 1:
            raise sqlite3.OperationalError("database is locked")
        return []
    monkeypatch.setenv("TRADINGAGENTS_THESIS_DATA", str(tmp_path))
    (tmp_path / "meta.db").write_text("")
    monkeypatch.setattr(lib, "RETRY", 0)
    monkeypatch.setattr(lib, "SOURCES", [("RAG", busy)])
    assert lib.find(["x"], "2026-12-01") == ([], {"RAG": 0}, []) and len(n) == 2

    def dead(names, since):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(lib, "SOURCES", [("RAG", dead)])
    assert lib.find(["x"], "2026-12-01")[2] == ["RAG: OperationalError(disk I/O error)"]


def test_unreachable_video_says_so_in_words(ev, yoon, monkeypatch):
    monkeypatch.setattr(ev, "yt_meta", lambda *a, **k: {})
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: "")
    monkeypatch.setattr(ev, "_ask_video", lambda *a: ("", "AI 거절(ClientError: 403 PERMISSION_DENIED. {'error': 1})"))
    r = ev.read_video(yoon, {"id": "z" * 11, "said": "2026-12-20"}, ev.Meter())
    assert r["status"] == "fail" and "열 수 없다" in r["why"] and "PERMISSION" not in r["why"]


def test_a_restated_remark_is_dated_when_it_was_said(ev, monkeypatch, capsys):
    """2026-12-31 실측 — 10월 국정감사의 '원점 재검토' 를 12월 말 기사가 다시 옮겨, 총재가 태도를 바꾼 것처럼 정리됐다."""
    ex = next(x for x in ev.EXPERTS if x["name"] == "신현송")
    st = ev.load(ex["key"])
    st["views"] = [{"at": "2026-12-01T07:00"}]
    ev.add_evidence(st, [{"date": "2026-12-20", "src": "뉴스", "title": "국감 수상", "text": "원점에서 재검토하겠다", "url": "https://n1", "undated": True},
                         {"date": "2026-12-15", "src": "유튜브", "title": "기자설명회", "text": "확신이 들 때까지 대응", "url": f"https://www.youtube.com/watch?v={'z' * 11}"},
                         {"date": "2026-12-21", "src": "뉴스", "title": "인터뷰", "text": "새로 한 말", "url": "https://n2"}], TODAY)
    for e in st["evidence"]:
        e["era"] = 1                                           # 옛 판이 이미 본 줄
    seen = []

    def ai(p, **_k):
        seen.append(p)
        k, new = (int(re.search(rf"\[(\d+)\] {w}", p)[1]) for w in ("원점", "새로"))
        return json.dumps({"old": [{"i": k, "when": "2026-10-12", "why": "10월 국정감사 답변"}, {"i": new, "when": "2026-12-20", "why": "하루 전"}]}), ""
    monkeypatch.setattr(ev, "call_ai", ai)
    assert "말한 날로" in ev.check_era(ex, st, TODAY, [], ev.Meter())
    got = {e["text"]: e for e in st["evidence"]}
    e = got["원점에서 재검토하겠다"]
    assert (e["date"], e["posted"]) == ("2026-10-12", "2026-12-20") and "undated" not in e and got["새로 한 말"]["date"] == "2026-12-21"
    assert st["views"][-1]["tainted"] and "2026-12-15 · 기자설명회" in seen[0] and "[0] 확신" not in seen[0]
    assert ev.check_era(ex, st, TODAY, [], ev.Meter()) == "" and len(seen) == 1
    ev.save(ex["key"], st)
    assert ev.main(["--find", "원점"]) == 0
    out = capsys.readouterr().out
    assert "게시 2026-12-20 → 옮김: 10월 국정감사 답변" in out and "'원점' 1줄" in out


def test_a_news_line_without_a_date_says_so(ev, yoon, monkeypatch):
    items = [{"url": "https://n/9", "date": "2026-12-20", "source": "신문", "title": "기사", "summary": "요약", "body_url": ""}]
    for said, tag in (("", True), ("2026-12-19", False)):
        monkeypatch.setattr(ev, "call_ai", lambda p, said=said, **k: (json.dumps({"points": [{"i": 0, "said": said, "kind": "전망", "text": "말"}]}), ""))
        st = ev.load(yoon["key"])
        rows, _w = ev.news_points(yoon, items, st, ev.Meter())
        ev.add_evidence(st, rows, TODAY)
        assert ("말한 날 모름" in ev.ev_line(st["evidence"][0])) is tag
