"""전문가뷰 — 내 자료(RAG·학습노트·텔레그램·블로그) 먼저 쓰기와 롤링(새것만 읽기) 계약(2026-12-24)."""
import gzip
import json
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from bot import expert_library as lib
from bot import expert_view as ev

TODAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 15, 0, tzinfo=ev._KST)
V = "a" * 11


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Thesis 봇이 만드는 모양 그대로의 DB(스키마는 thesis `src/store/meta.py`·`src/notes/store.py`)."""
    data = tmp_path / "Thesis" / "data"
    (data / "notes").mkdir(parents=True)
    monkeypatch.setenv("TRADINGAGENTS_THESIS_DATA", str(data))
    monkeypatch.setenv("TRADINGAGENTS_SUMMARY_BOT_DIR", str(tmp_path / "telegram-bot"))
    monkeypatch.setattr(lib.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(ev, "DIR", tmp_path / "ev")
    monkeypatch.setattr(ev, "now_kst", lambda: NOW)
    con = sqlite3.connect(data / "meta.db")
    con.executescript("CREATE TABLE documents(id TEXT PRIMARY KEY, source TEXT, type TEXT, title TEXT, summary TEXT, obsidian_path TEXT, ingested_at TEXT);"
                      "CREATE VIRTUAL TABLE chunk_fts USING fts5(cid UNINDEXED, doc_id UNINDEXED, text, tokenize='trigram');"
                      "CREATE TABLE chunk_fts_map(cid TEXT PRIMARY KEY, rid INTEGER, doc_id TEXT);")
    rows = [("d1", f"https://www.youtube.com/watch?v={V}", "금리를 봐야 하는 이유 윤지호 경제평론가", "요약", "2026-12-20T16:30:00", ["윤지호: 현금 30%를 든다. ", "이어지는 말. " * 1500, "맨 끝의 결론"]),
            ("d2", "tg-msg:1:x", "증시 단상", "이름은 본문에만", "2026-12-10T01:00:00", ["2026.12.09 대담에서 윤지호 평론가는 관망이라고 했다."]),
            ("d3", "tg-msg:2:x", "윤지호 옛글", "s", "2026-12-15T01:00:00", ["2026.05.22 / 윤지호 옛 대담"]),
            ("d4", "https://n/1", "무관한 글", "s", "2026-12-15T01:00:00", ["다른 사람"]),
            ("d5", "tg-msg:3:x", "삼성전자 실적 점검", "메모리 이익 전망이 내려갔다. " * 6, "2026-12-22T01:00:00", ["본문"])]
    for i, src, t, s, at, chunks in rows:
        con.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?)", (i, src, "text", t, s, None, at))
        for k, c in enumerate(chunks):
            cur = con.execute("INSERT INTO chunk_fts(cid, doc_id, text) VALUES(?,?,?)", (f"{i}-{k}", i, c))
            con.execute("INSERT INTO chunk_fts_map VALUES(?,?,?)", (f"{i}-{k}", cur.lastrowid, i))
    con.commit()
    con.close()
    con = sqlite3.connect(data / "notes.db")
    con.execute("CREATE TABLE notes(id TEXT, title TEXT, source_ref TEXT, md_path TEXT, created TEXT)")
    con.execute("INSERT INTO notes VALUES('n1','투자 원칙','https://b.example/x','/app/data/notes/n1.md','2026-12-18T09:00:00+09:00')")
    con.commit()
    con.close()
    (data / "notes" / "n1.md").write_text("# 투자 원칙\n윤지호는 FCF 만이 사실이라고 했다.", encoding="utf-8")
    ms = tmp_path / "telegram-bot" / "msg_store"
    ms.mkdir(parents=True)
    with gzip.open(ms / "tg_202612230000_202612240000.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"complete": True, "records": [
            {"folder": "증권", "text": "윤지호 평론가 방송 정리. " + "비추세 시장에서는 기다린다. " * 6, "link": "https://t.me/c/1", "ts": "2026-12-23T10:00:00"},
            {"folder": "증권", "text": "무관 " * 40, "link": "https://t.me/c/2", "ts": "2026-12-23T10:00:00"}]}, f)
    (ms / "tg_202612220000_202612230000.json.gz").write_bytes(b"broken")
    return data


def test_find_reads_every_store_and_never_writes(home):
    before = {p.name: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    docs, cnt, why = lib.find(["윤지호"], "2026-11-23")
    assert cnt == {"학습노트": 1, "RAG": 2, "텔레그램·X": 1} and why == ["블로그: FileNotFoundError"]
    by = {d["key"]: d for d in docs}
    assert by["rag:d1"]["date"] == "2026-12-21" and by["rag:d1"]["approx"]            # UTC 저장 → KST 날짜
    assert "현금 30%" in by["rag:d1"]["body"] and "맨 끝의 결론" in by["rag:d1"]["body"]                # 자막은 자르지 않는다
    assert by["rag:d2"]["date"] == "2026-12-09" and not by["rag:d2"]["approx"]         # 본문에만 이름 + 글머리 날짜
    assert "rag:d3" not in by and "rag:d4" not in by                                    # 늦게 저장한 5월 대담은 최근 뷰가 아니다
    assert by["note:n1"]["url"] == "https://b.example/x"
    assert {p.name: p.read_bytes() for p in home.rglob("*") if p.is_file()} == before


def test_missing_stores_only_say_why(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADINGAGENTS_THESIS_DATA", str(tmp_path / "none"))
    monkeypatch.setenv("TRADINGAGENTS_SUMMARY_BOT_DIR", str(tmp_path / "none"))
    monkeypatch.setattr(lib.Path, "home", lambda: tmp_path)
    docs, cnt, why = lib.find(["윤지호"], "2026-11-23")
    assert docs == [] and cnt == {} and len(why) == 4 and lib.topic_lines(["삼성전자"], "2026-11-01") == []


def test_excerpt_and_topic_lines(home):
    t = "가" * 6000 + "윤지호 핵심" + "나" * 9000
    x = lib.excerpt(t, ["윤지호"], 3000)
    assert "윤지호 핵심" in x and len(x) <= 3000
    ln = lib.topic_lines(["삼성전자", ""], "2026-11-01")
    assert len(ln) == 1 and "삼성전자 실적 점검" in ln[0] and "이익 전망" in ln[0]


@pytest.fixture
def wired(home, monkeypatch):
    S = {"video": [], "news": [], "view": 0, "since": [], "yt": []}
    monkeypatch.setattr(ev, "yt_search", lambda q, lang: (list(S["yt"]), ""))
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "영상", "channel": "채널"})

    def video(ex, v, m):
        S["video"].append(v["id"])
        S.setdefault("text", {})[v["id"]] = v.get("text")
        return {"status": "ok", "title": v.get("title") or "영상", "channel": "채널", "date": "2026-12-14", "sec": v.get("sec"),
                "points": [{"t": "", "kind": "전망", "asset": "반도체", "text": f"말 {v['id'][0]}", "quote": ""}]}
    monkeypatch.setattr(ev, "read_video", video)
    monkeypatch.setattr(ev, "fetch_news", lambda ex, t: ([], []))
    monkeypatch.setattr(ev, "web_points", lambda ex, t, m, since=None: (S["since"].append(since), ([], [], ""))[1])
    monkeypatch.setattr(ev, "market_lines", lambda *a: [])

    def ai(p, **k):
        if "옛 대담을 최근에" in p:
            return '{"old": []}', ""
        if "아래 기사들에서" in p:
            S["news"].append(p)
            n = p.count("\n\n[")
            pts = [{"i": i, "said": "", "kind": "포지션", "asset": "현금", "text": f"글 {i} 말 {j} {len(S['news'])}", "quote": ""} for i in range(n) for j in range(3)]
            return json.dumps({"points": pts}, ensure_ascii=False), ""
        S["view"] += 1
        return json.dumps({"headline": "h", "stance": 0, "summary": "s", "market": "m", "logic": "l"}), ""
    monkeypatch.setattr(ev, "call_ai", ai)
    return S


def _v(i, title, days="3일 전", sec=1800):
    return {"id": i * 11, "title": title, "channel": "c", "rel": days, "sec": sec, "snip": ""}


def test_library_transcript_replaces_listening(wired, monkeypatch):
    """RAG 에 자막이 있는 영상은 소리를 듣지 않고 그 글을 읽는다. 짧은 메모뿐이면 듣는다."""
    wired["yt"] = [_v("a", "금리를 봐야 하는 이유 윤지호 경제평론가"), _v("b", "윤지호 새 영상")]
    ex = ev.expert("yoon_jiho")
    r = ev.update_expert(ex, NOW)
    assert "맨 끝의 결론" in wired["text"][V] and wired["text"]["b" * 11] is None and wired["video"].count(V) == 1
    assert r["library"]["videos"] == 1 and r["library"]["lines"] == 9
    assert {"RAG", "학습노트", "텔레그램"} <= {e["src"] for e in ev.load("yoon_jiho")["evidence"]}
    items, vids, _, _ = ev.library_items(ex, {"videos": {}}, TODAY, [dict(_v("a", "긴 영상", sec=20000), days=3)])
    assert vids == [] and V not in str([i["link"] for i in items])
    st = {"videos": {V: {"status": "fail", "tries": ev.MAX_VIDEO_TRIES}}}             # 계속 실패한 것은 매번 다시 시도하지 않는다
    assert ev.library_items(ex, st, TODAY, [])[1] == [] and len(ev.library_items(ex, {"videos": {V: {"status": "fail", "tries": 1}}}, TODAY, [])[1]) == 1


def test_read_video_uses_given_text(home, monkeypatch):
    monkeypatch.setattr(ev, "yt_meta", lambda v, **k: {"title": "t", "channel": "c"})
    monkeypatch.setattr("bot.youtube_transcript.fetch_youtube_transcript", lambda *a, **k: pytest.fail("자막을 다시 받음"))
    monkeypatch.setattr(ev, "_ask_video", lambda *a: pytest.fail("소리를 들음"))
    monkeypatch.setattr(ev, "call_ai", lambda p, **k: ('{"points":[{"text":"말"}]}', "") if "맨 끝" in p else ("", "x"))
    r = ev.read_video(ev.expert("yoon_jiho"), {"id": V, "days": 2, "text": "가 " * 500 + "맨 끝"}, ev.Meter())
    assert r["status"] == "ok" and r["via"] == "내 RAG 자막"


def test_rolling_second_run_reads_only_new(wired):
    """두 번째 정리: 읽은 것은 다시 안 읽고, 옛 말이 창에서 빠져도 새 말이 없으면 정리를 다시 쓰지 않는다."""
    ex = ev.expert("yoon_jiho")
    wired["yt"] = [_v("b", "윤지호 하나")]
    ev.update_expert(ex, NOW)
    st = ev.load("yoon_jiho")
    ev.add_evidence(st, [{"date": "2026-11-24", "src": "뉴스", "text": "곧 창에서 빠질 말", "url": "https://old"}], TODAY)
    st["views"][-1]["ids"] = [e["id"] for e in ev.window(st, TODAY)[0]]
    ev.save("yoon_jiho", st)
    n = (len(wired["video"]), len(wired["news"]), wired["view"])
    later = NOW + timedelta(days=4)
    r = ev.update_expert(ex, later)
    assert r["same"] and (len(wired["video"]), len(wired["news"]), wired["view"]) == n
    assert wired["since"] == [None, TODAY - timedelta(days=ev.WEB_OVERLAP)]
    assert not any("곧 창에서" in e["text"] for e in ev.window(ev.load("yoon_jiho"), later.date())[0])
    wired["yt"].append(_v("c", "윤지호 둘"))                                      # 새 영상 하나 → 그것만 읽고 정리를 새로 쓴다
    ev.update_expert(ex, later)
    assert wired["video"][n[0]:] == ["c" * 11] and wired["view"] == n[2] + 1
    ev.update_expert(ex, later + timedelta(days=ev.VIEW_MAX_AGE))                # 오래되면 시장 변화를 반영해 다시
    assert wired["view"] == n[2] + 2


def test_reuploads_and_hosted_shows_are_limited(wired):
    ex = ev.expert("yoon_jiho")
    t = "자금난에 중단되는 AI데이터센터 젠슨황 나비효과 어디까지 윤지호의 경제쇼"
    wired["yt"] = [_v("b", t), _v("c", t, sec=1860), _v("d", t, sec=300)] + [_v(c, f"초대손님 {c} 대담 아주 긴 제목 하나｜윤지호의 경제쇼") for c in "efghij"]
    ev.update_expert(ex, NOW)
    got = [i[0] for i in wired["video"] if i not in ("SOREYIUFP8g", V)]
    assert len(got) == ev.MAX_HOSTED_FIRST and "c" not in got
    assert ev.same_talk(_v("b", t), _v("c", t, sec=1860)) and not ev.same_talk(_v("b", "짧음"), _v("c", "짧음"))


def test_question_material_prefers_topic(home):
    st = ev.load("yoon_jiho")
    ev.add_evidence(st, [{"date": "2026-12-23", "src": "뉴스", "text": f"잡담 {i}", "url": f"https://n/{i}"} for i in range(90)]
                    + [{"date": "2026-12-01", "src": "뉴스", "asset": "반도체", "text": "메모리는 기다린다", "url": "https://m"}], TODAY)
    m = ev.material(st, TODAY, limit=20, terms=["반도체"])
    assert "메모리는 기다린다" in m and m.count("잡담") == 19 and ev.material(st, TODAY).count("잡담") == 90
