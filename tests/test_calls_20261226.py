"""🎙️ 컨콜 — 원문 받기·횟수·번호 대조·내 자료 찾기(사용자 2026-12-26)."""
import json
import re
import sqlite3
import time
from datetime import date, datetime

import pytest

from bot import calls as c
from bot import calls_page as page
from bot import env_keys

NOW = datetime(2026, 12, 26, 14, 0, tzinfo=c.KST)
TALKS = [("Operator", "Operator", "Welcome to the third quarter of fiscal 2026 call."), ("Ann Lee", "CEO", "Revenue was $6.4 billion, up 9%. We expect capex of $1.2 billion. " + "x " * 900),
         ("Operator", "Operator", "Our next question comes from Ben Kim with Melius Research."), ("Ben Kim", "Analyst", "What about HBM pricing? " + "y " * 200), ("Ann Lee", "CEO", "Pricing is firm. Backlog is 1,250 units.")]


def body(ts=TALKS):
    return {"symbol": "ACME", "transcript": [{"speaker": a, "title": b, "content": t} for a, b, t in ts]}


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "db_path", lambda: tmp_path / "c.db")
    monkeypatch.setattr(env_keys, "env_key", lambda k: "SECRETKEY")
    monkeypatch.setattr(env_keys, "env_ready", lambda *k: True)
    monkeypatch.setattr(c, "fiscal_now", lambda tk: ("2026Q3", "2026-09-30"))
    c._JOBS.clear()
    x = c.connect()
    yield x
    x.close()


def test_a_transcript_is_stored_with_firms_and_its_own_quarter(con):
    asked = []
    assert c.fetch(con, "BRK-B", "2026Q3", "2026-09-30", get=lambda p: asked.append(p) or body()) == 5
    assert asked[0]["symbol"] == "BRK.B" and asked[0]["quarter"] == "2026Q3"
    ts = c.turns(con, "BRK-B", "2026Q3", "av")
    assert [t["i"] for t in ts] == [1, 2, 3, 4, 5] and ts[3]["firm"] == "Melius Research" and ts[3]["an"] and ts[0]["op"]
    assert con.execute("SELECT said FROM call").fetchone()[0] == "2026Q3" and c.left(con) == c.CAP - 1


def test_a_stub_is_not_kept_as_a_whole_call(con):
    """빈 답·토막은 '아직 없음' — 받은 것으로 굳히면 다시 안 묻는다."""
    for d in ({}, {"transcript": []}, body([("A", "CEO", "short")])):
        assert c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: d) == 0
    assert con.execute("SELECT count(*) FROM call").fetchone()[0] == 0 and con.execute("SELECT n FROM miss").fetchone()[0] == 3


@pytest.mark.parametrize("msg,exc,word", [
    ("We have detected your API key as SECRETKEY and our standard API rate limit is 25 requests per day.", c.Limit, "횟수"),
    ("This is a premium endpoint.", LookupError, "유료"), ("the parameter apikey is invalid or missing: api key", LookupError, "키")])
def test_the_source_message_is_told_apart_and_never_shows_the_key(con, msg, exc, word):
    with pytest.raises(exc) as e:
        c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: {"Information": msg}, sleep=lambda s: None)
    assert word in str(e.value) and "SECRETKEY" not in str(e.value)
    assert (c.left(con) == 0) == (exc is c.Limit)


def test_too_fast_is_retried_once_not_taken_as_the_daily_limit(con):
    seq = [{"Information": "Please consider spreading out your free API requests more sparingly (1 request per second). ... (25 requests per day)"}, body()]
    assert c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: seq.pop(0), sleep=lambda s: None) == 5


def test_the_daily_allowance_comes_back_after_a_day(con):
    con.executemany("INSERT INTO req VALUES(?)", [(1000.0,)] * c.CAP)
    assert c.left(con, 1000 + 3600) == 0 and c.left(con, 1000 + 86401) == c.CAP
    con.execute("INSERT INTO kv VALUES('full', '1000')")
    assert c.left(con, 1000 + 86401) == c.CAP


def test_which_quarters_to_look_for():
    assert [q for q, _e in c.wanted("2026Q3", "2026-09-30", date(2026, 12, 26))] == ["2026Q3", "2026Q2", "2026Q1", "2025Q4"]
    assert c.wanted("2026Q3", "2026-09-30", date(2027, 1, 14))[0][0] == "2026Q3"
    assert c.wanted("2026Q3", "2026-09-30", date(2027, 1, 15))[0] == ("2026Q4", "2026-12-31")
    assert c.shift("2026-11-30", 1) == "2027-02-28" and c.shift("2026-08-31", -1) == "2026-05-31" and c.shift("2026-09-27", 1) == "2026-12-27"
    assert c._calendar(date(2027, 1, 5)) == ("2026Q4", "2026-12-31") and c._calendar(date(2026, 12, 26)) == ("2026Q3", "2026-09-30")


def test_numbers_are_matched_across_korean_and_english():
    vs = {1: c.values("Revenue was $6.4 billion, up 9%."), 2: c.values("Free cash flow of $1.95 billion; 1,250 units"), 3: c.values("매출 1조 2,000억원")}
    g = lambda t, *s: c.ground({"t": t, "src": list(s)}, vs)                          # noqa: E731
    assert g("매출이 64억 달러로 9% 늘었다", 1) == {"t": "매출이 64억 달러로 9% 늘었다", "src": [1], "odd": []}
    assert g("매출이 74억 달러였다", 1)["odd"] == ["74억"] and g("성장률은 47%였다", 1)["odd"] == ["47%"]
    assert g("현금흐름은 19억 5,000만 달러였다", 1)["src"] == [1, 2]                      # 다른 발언에 있으면 번호를 더한다
    assert g("매출 1조 2,000억원", 3)["odd"] == [] and g("매출 1조 3,000억원", 3)["odd"] == ["1조 3,000억"]
    assert g("9%라고 했다", 2)["odd"] == ["9%"]                                         # 작은 숫자는 우연히 있을 수 있어 딴 발언을 근거로 삼지 않는다
    assert g("2027년 3분기에 두 가지를 하고 10%대 중반을 본다", 1)["odd"] == []
    assert g("없는 번호", 9) is None and g("번호 없음") is None


def brief(**k):
    d = {"lead": "매출이 64억 달러로 늘었다", "mood": {"t": "단호했다", "k": "자신 있음", "src": [5]}, "points": [{"t": "매출이 9% 늘었다", "src": [2]}] * 3, "guide": [{"t": "투자 12억 달러", "src": [2]}],
         "risk": [], "topics": [{"t": "HBM", "src": [4]}], "diff": [], "qa": [{"who": "Ben Kim(Melius)", "t": "가격을 물었다", "src": [4, 5]}]}
    return json.dumps(d | k, ensure_ascii=False)


def test_a_brief_without_sources_is_refused(con):
    c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: body())
    ts = c.turns(con, "ACME", "2026Q3", "av")
    b = c.parse_brief("```json\n" + brief() + "\n```", ts)
    assert b["qa"][0]["who"] == "Ben Kim(Melius)" and b["mood"]["k"] == "자신 있음" and b["lead_odd"] == []
    assert c.parse_brief(brief(points=[{"t": "근거 없음", "src": [99]}] * 5), ts) is None
    assert c.parse_brief(brief(lead="매출이 99억 달러"), ts)["lead_odd"] == ["99억"]
    assert c.parse_brief("모르겠습니다", ts) is None and c.parse_brief(brief(mood={"t": "x", "k": "환희", "src": [5]}), ts)["mood"] is None


def test_the_brief_is_compared_with_the_quarter_before(con, monkeypatch):
    asked = []
    monkeypatch.setattr(c, "ai", lambda p, check, m, **k: (asked.append(p) or check(brief()), "", "Claude Sonnet(구독)"))
    for q in ("2026Q2", "2026Q3"):
        c.fetch(con, "ACME", q, "2026-09-30", get=lambda p: body())
        assert c.make_brief(con, "ACME", q, "av") == ""
    assert "지난 분기 정리" not in asked[0] and "지난 분기 정리" in asked[1] and "[2] Ann Lee (CEO)" in asked[1] and "[3]" not in asked[1].split("자료:")[1]
    c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: body())
    assert con.execute("SELECT count(*) FROM brief WHERE q='2026Q3'").fetchone()[0] == 0        # 원문이 바뀌면 옛 번호의 정리는 버린다


def test_translation_resumes_and_flags_changed_numbers(con, monkeypatch):
    c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: body())
    monkeypatch.setattr(c, "CHUNK", 300)
    n = []

    def ai(prompt, check, meter, *, claude=True):
        n.append(claude)
        if len(n) == 3:
            return None, "한도", "Gemini Flash — x"
        ids = re.findall(r"^\[(\d+)\] ", prompt, re.M)
        return check(json.dumps({i: "매출은 74억 달러입니다. " + "가" * 900 for i in ids})), "", "Gemini Flash — x"
    monkeypatch.setattr(c, "ai", ai)
    assert c.translate(con, "ACME", "2026Q3") == "한도" and n == [True, False, False]          # 한 번 막히면 토막마다 다시 기다리지 않는다
    done = {i for (i,) in con.execute("SELECT i FROM turn WHERE ko IS NOT NULL")}
    assert done and len(done) < 5 and con.execute("SELECT max(odd) FROM turn").fetchone()[0] == 1
    assert c.translate(con, "ACME", "2026Q3") == "" and con.execute("SELECT count(*) FROM turn WHERE ko IS NULL").fetchone()[0] == 0
    assert c.parse_ko(json.dumps({"1": "짧음"}), [{"i": 1, "en": "x" * 500}]) is None              # 요약해 버린 번역은 받지 않는다


def test_the_tab_fetches_the_newest_call_once(con):
    asked = []
    get = lambda p: asked.append(p["quarter"]) or (body() if p["quarter"] == "2026Q2" else {})   # noqa: E731
    v = c.view("ACME", now=NOW, get=get)
    assert asked == ["2026Q3", "2026Q2"] and v["q"] == "2026Q2" and v["ql"] == "FY2026 2분기" and "FY2026 3분기" in v["warn"] and len(v["ts"]) == 5
    c.view("ACME", now=NOW, get=get)
    assert asked == ["2026Q3", "2026Q2"]                                                       # 방금 없던 분기를 열 때마다 묻지 않는다
    v = c.view("ACME", "2026Q3", now=NOW, get=get)
    assert asked[-1] == "2026Q3" and "아직 올라오지" in v["why"] and v["ts"] == []
    n = len(asked)
    c.view("ACME", "2019Q1", now=NOW, get=get)
    assert len(asked) == n                                                                     # 목록에 없는 분기로 횟수를 쓰지 않는다


def test_buttons_refuse_strange_requests(con):
    for p in ({"ticker": "A' OR 1", "q": "2026Q3", "src": "av", "do": "brief"}, {"ticker": "ACME", "q": "2026", "src": "av", "do": "ko"}, {"ticker": "005930.KS", "q": "2026Q3", "src": "lib", "do": "ko"}, {"ticker": "ACME", "q": "2026Q3", "src": "av", "do": "rm"}):
        assert not c.act(p)["ok"]


def test_a_job_runs_once_and_tells_its_failure(con):
    import threading
    gate, runs = threading.Event(), []
    f = lambda x: runs.append(1) or gate.wait(5) and "안 됨"                                    # noqa: E731
    assert c.job("brief", "ACME", "2026Q3", "av", f)["ok"] and c.job("brief", "ACME", "2026Q3", "av", f)["ok"]
    gate.set()
    for _ in range(100):
        if c._JOBS[("brief", "ACME", "2026Q3", "av")]["st"] == "done":
            break
        time.sleep(0.02)
    assert len(runs) == 1 and c._JOBS[("brief", "ACME", "2026Q3", "av")]["why"] == "안 됨"


# ── 내 자료 ──────────────────────────────────────────────────────────
@pytest.fixture
def lib(tmp_path, monkeypatch, con):
    from bot import expert_library as el
    monkeypatch.setattr(el, "thesis_data", lambda: tmp_path)
    monkeypatch.setattr(el, "_channels", lambda n, s: [])
    monkeypatch.setattr(el, "_blogs", lambda n, s: [])
    monkeypatch.setattr(c, "names_of", lambda tk: ["가나전자"])
    db = sqlite3.connect(tmp_path / "meta.db")
    db.executescript("CREATE TABLE documents(id TEXT PRIMARY KEY, source TEXT, type TEXT, title TEXT, summary TEXT, ingested_at TEXT);"
                     "CREATE VIRTUAL TABLE chunk_fts USING fts5(cid UNINDEXED, doc_id UNINDEXED, text, tokenize='trigram');CREATE TABLE chunk_fts_map(cid TEXT, rid INTEGER, doc_id TEXT);")

    def add(i, title, text, day, src="https://t.me/a/1"):
        db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (i, src, "tg", title, "", day + "T03:00:00+00:00"))
        r = db.execute("INSERT INTO chunk_fts(cid, doc_id, text) VALUES(?,?,?)", (i, i, text)).lastrowid
        db.execute("INSERT INTO chunk_fts_map VALUES(?,?,?)", (i, r, i))
        db.commit()
    add("a", "3Q26 정리", "가나전자 컨콜 요약: 메모리 가격 상승, 감산 계획 없음", "2026-10-30")
    add("b", "시장 이야기", "가나전자 주가가 올랐다" + " 다른 말" * 300 + " 마바화학 컨콜 요약", "2026-10-30")
    add("c", "옛 컨콜", "가나전자 컨콜 2분기", "2026-07-30")
    add("d", "가나전자 컨퍼런스콜 Q&A", "질의응답 정리", "2026-11-02", "/data/x.pdf")
    yield add
    db.close()


def test_only_call_writing_about_this_company_in_season(lib, con):
    v = c.view("000000.KS", now=NOW)
    assert v["src"] == "lib" and v["q"] == "2026Q3" and [t["title"] for t in v["ts"]] == ["2026-11-02", "2026-10-30"] and "감산 계획 없음" in v["ts"][1]["en"]
    assert v["ts"][0]["url"] == "" and v["ts"][1]["url"].startswith("https://") and v["ql"] == "2026년 3분기"


def test_an_empty_season_is_not_mistaken_for_the_latest(lib, con):
    """새 분기에 글이 아직 없으면 지난 분기를 보여 준다 — 두 번째 열 때도."""
    later = datetime(2027, 1, 20, 14, 0, tzinfo=c.KST)
    assert c.view("000000.KS", now=later)["q"] == "2026Q3" and c.view("000000.KS", now=later)["q"] == "2026Q3"
    lib("e", "4Q", "가나전자 컨콜 4분기 정리", "2027-01-29")
    assert "찾지 못했습니다" in c.view("000000.KS", "2026Q4", "lib", now=later)["why"]
    assert c.act({"ticker": "000000.KS", "q": "2026Q4", "src": "lib", "do": "again"})["ok"] and len(c.view("000000.KS", "2026Q4", "lib", now=later)["ts"]) == 1


def test_the_shelf_finds_a_word_and_links_to_the_line(con):
    c.fetch(con, "ACME", "2026Q3", "2026-09-30", get=lambda p: body())
    r = c.shelf("hbm")["rows"]
    assert len(r) == 1 and r[0]["hits"][0]["i"] == 4 and "HBM pricing" in r[0]["hits"][0]["t"] and r[0]["h"] == 1
    assert c.shelf("100%")["rows"] == [] and c.shelf("")["n"] == 1


# ── 타이머 ───────────────────────────────────────────────────────────
def test_the_daily_run_takes_newest_first_and_leaves_some_for_the_screen(con, monkeypatch):
    monkeypatch.setattr(c, "targets", lambda: ["AAA", "BBB"])
    monkeypatch.setattr(c, "make_brief", lambda con, tk, q, src: made.append((tk, q)) or "")
    made, asked = [], []
    con.executemany("INSERT INTO req VALUES(?)", [(time.time(),)] * (c.CAP - c.KEEP - 3))
    con.commit()
    assert c.sync(NOW, get=lambda p: asked.append((p["symbol"], p["quarter"])) or body(), sleep=lambda s: None, out=lambda *a: None) == 0
    assert asked == [("AAA", "2026Q3"), ("BBB", "2026Q3"), ("AAA", "2026Q2")] and c.left(con) == c.KEEP
    assert made == [("AAA", "2026Q3"), ("BBB", "2026Q3")]


def test_without_a_key_nothing_is_asked(con, monkeypatch):
    monkeypatch.setattr(env_keys, "env_ready", lambda *k: False)
    said = []
    assert c.sync(NOW, get=lambda p: 1 / 0, out=said.append) == 0 and c.KEY in said[0]


def test_only_us_names_go_to_the_transcript_source(monkeypatch):
    from bot import market_favorites as mf
    from bot import portfolio
    monkeypatch.setattr(mf, "get_favorites", lambda: [{"ticker": "MU"}, {"ticker": "005930.KS"}, {"ticker": "NVDA", "starred": True}, {"ticker": "BRK-B"}])
    monkeypatch.setattr(portfolio, "load", lambda: {"holdings": [{"ticker": "AVGO", "matched": True}, {"ticker": "??", "matched": False}]})
    assert c.targets() == ["NVDA", "AVGO", "MU", "BRK-B"]


def test_the_tab_and_the_search_page_are_wired():
    from bot import dashboard
    src = open(dashboard.__file__, encoding="utf-8").read()
    assert 'data-pane="si-calls">컨콜</button>' in src and "_calls_pane()" in src
    for h in (page.pane(), page.render()):
        assert set(re.findall(r'class=["\']([a-z][\w -]*)["\']', re.sub(r"<script>.*?</script>", "", h, flags=re.S))) and "None" not in h
    used = {x for k in re.findall(r'class="([^"\'+]+)', page.JS) for x in k.split() if x.startswith("cl-")}
    assert used and not [x for x in used if f".{x}" not in page.CSS and x not in ("cl-no",)]
    from bot.earn_results_page import bar                        # 실적 화면 넷이 같은 탭 줄을 쓴다
    assert "href='calls.html'" in bar("earnings") and "aria-current=page" in page.render() and "'#calls'" in page.JS


# ── 컨콜이 열린 날(사용자 2026-12-27) ───────────────────────────────────
@pytest.mark.parametrize("text,want", [
    ("<p>The Company's management team will conduct a conference call at 8:00 a.m. Eastern Time on October 29, 2026.</p>", "2026-10-29"),
    ("Company Inc. will host a conference call today at 5:00 p.m. ET to discuss results.", "2026-10-28"),
    ("A live webcast begins at 2:00 p.m. PT on Thursday, Oct. 29. A replay of the conference call will be available until November 5, 2026.", "2026-10-29"),
    ("A replay of the webcast will be available through November 5, 2026.", ""),
    ("Conference Call Details. Date: Friday, October 30, 2026. Time: 9 a.m.", "2026-10-30"),
    ("Results for the quarter ended September 30, 2026. The dividend is payable on November 2, 2026.", ""),
    ("Acme Corp. today announced results and will host a webcast.", ""),
    ("On Thursday, October 29, 2026, Acme will hold a conference call to review results released on October 28, 2026.", "2026-10-29"),
    ("The company will hold a conference call to discuss results for the quarter ended September 30, 2026 on October 29, 2026.", "2026-10-29")])
def test_the_call_day_is_read_from_the_release(text, want):
    from bot import call_day as cd
    assert cd.announced("SAN JOSE, Calif. – October 28, 2026 – " + text, date(2026, 10, 28)) == want


def test_the_call_day_is_never_guessed_from_the_release_day():
    from bot import call_day as cd
    ts = [{"en": "Welcome. Statements speak only as of today, October 29, 2026. "}]
    seen = []
    fs = lambda tk, lo, hi: seen.append((lo, hi)) or ("1", [("a", date(2026, 10, 28), "d.htm", True)])     # noqa: E731
    d = cd.find("SIMO", ts, "2026-09-30", filings=fs, texts=lambda *a: 1 / 0)
    assert (d["day"], d["rel"], d["how"]) == ("2026-10-29", "2026-10-28", "원문에 적힌 날짜")
    d = cd.find("SIMO", [{"en": "Results for the quarter ended September 30, 2026. Yesterday's release, dated October 28, 2026."}], "2026-09-30", filings=fs, texts=lambda *a: ["no call here"])
    assert d["day"] == "" and d["rel"] == "2026-10-28" and "없습니다" in d["why"] and not d.get("retry")
    d = cd.find("SIMO", [], "2026-09-30", filings=fs, texts=lambda *a: ["", "We will host a webcast on October 29, 2026."])
    assert d["day"] == "2026-10-29" and "발표문" in d["how"]

    def down(*a):
        raise OSError("x")
    assert cd.find("SIMO", [], "2026-09-30", filings=down)["retry"] == 1


def test_only_result_filings_in_the_window_are_read(monkeypatch):
    from bot import call_day as cd
    from bot import edgar_client as ec
    rec = {"form": ["8-K", "8-K", "6-K", "8-K"], "filingDate": ["2026-10-30", "2026-10-28", "2026-10-20", "2026-07-28"], "accessionNumber": list("abcd"), "primaryDocument": ["x"] * 4, "items": ["5.02", "2.02,9.01", "", "2.02"]}
    monkeypatch.setattr(ec, "_ticker_to_cik", lambda t: "0000000001")
    monkeypatch.setattr(ec, "_submissions", lambda c: {"filings": {"recent": rec}})
    assert [x[0] for x in cd._filings("X", *cd.window("2026-09-30"))[1]] == ["b", "c"]

    class R:
        def __init__(self, t):
            self.text = t

        def json(self):
            return {"directory": {"item": [{"name": n} for n in ("a-index.htm", "R1.htm", "x.htm", "ex99-1.htm", "logo.jpg")]}}
    asked = []
    monkeypatch.setattr(ec, "_get", lambda u, timeout=20: asked.append(u.rsplit("/", 1)[1]) or R(u))
    cd._texts("0000000001", "1-2", "x.htm")
    assert asked == ["index.json", "ex99-1.htm", "x.htm"]


def test_the_tab_finds_the_day_behind_and_keeps_it(con, monkeypatch):
    from bot import call_day as cd
    n = []
    monkeypatch.setattr(cd, "find", lambda tk, ts, end: n.append((tk, len(ts), end)) or {"day": "2026-10-29", "how": "원문에 적힌 날짜", "rel": "2026-10-28", "why": ""})
    v = c.view("ACME", now=NOW, get=lambda p: body())
    assert v["held"] == {} and "day" in v["jobs"]
    for _ in range(100):
        if c.held(con, "ACME", "2026Q3"):
            break
        time.sleep(.02)
    v = c.view("ACME", now=NOW, get=lambda p: body())
    assert v["held"]["day"] == "2026-10-29" and n == [("ACME", 5, "2026-09-30")] and c.shelf()["rows"][0]["day"] == "2026-10-29"


def test_a_missing_day_is_asked_again_only_when_it_may_change():
    now = datetime(2027, 1, 5, tzinfo=c.KST).timestamp()
    h = {"day": "", "retry": 0, "at": now - 86400}
    assert c.day_due(h | {"at": c.RULE_AT - 86400}, "2025-09-30", now)      # 옛 규칙으로 못 찾은 것은 새 규칙으로 한 번 더
    assert c.day_due({}, "2020-03-31", now) and c.day_due(h, "2026-09-30", now) and not c.day_due(h, "2025-09-30", now)
    assert c.day_due(h | {"retry": 1}, "2025-09-30", now) and not c.day_due(h | {"at": now}, "2026-09-30", now) and not c.day_due(h | {"day": "x"}, "2026-09-30", now)
