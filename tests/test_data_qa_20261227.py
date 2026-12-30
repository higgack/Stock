"""💬 자료 질문란 — 자료 고르기, 숫자 대조, 번호, 대체, 저장, API, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import timedelta

import pytest

from bot import data_qa as qa
from bot import data_qa_page as page


def _page(root, name: str, d: dict):
    f = root / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("<script id='data' type='application/json'>" + json.dumps(d, ensure_ascii=False).replace("</", "<\\/") + "</script>", encoding="utf-8")


@pytest.fixture
def box(tmp_path, monkeypatch):
    """화면들을 진짜 코드로 그려 놓은 보관함."""
    from bot import agents as ag
    from bot import agents_page as ap
    from bot import ai_layers as al
    from bot import chain_page as cp
    from bot import chain_map as cg
    from trade import export_flow as ef
    monkeypatch.setattr(qa, "root", lambda: tmp_path / "arch")
    monkeypatch.setattr(qa, "path", lambda: tmp_path / "qa.json")
    monkeypatch.setattr(qa, "of_stock", lambda ts: [])
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "ef.db")
    monkeypatch.setattr(cg.Chain, "db_path", lambda self: tmp_path / f"{self.T.key}.db")
    monkeypatch.setattr(cg.Chain, "num_path", lambda self: tmp_path / "num.db")
    monkeypatch.setattr(cg.Chain, "taiwan", lambda self: {})
    monkeypatch.setattr(cg, "_trade", lambda: (None, None))
    (tmp_path / "arch").mkdir()
    for no in (1, 2):
        t = al.BY_NO[no]
        (tmp_path / "arch" / f"ai_layer{no}.html").write_text(cp.render(cg.Chain(t.topic).payload(), t.topic, sub="", market=t.market, hint=""), encoding="utf-8")
    (tmp_path / "arch" / "agents.html").write_text(ap.render(ag.MAP.payload()), encoding="utf-8")
    st = [{"k": "mem", "g": "반도체", "name": "메모리", "desc": "D램", "v": 9_000_000, "yoy": 51.5, "mom": 2.0}, {"k": "passive", "g": "부품", "name": "수동부품", "desc": "MLCC", "v": 5_000_000, "yoy": 12.5, "mom": 1.0}]
    row = lambda c, n, k, e, s, v, y: [c, n, k, e, "L", 0, s, v, y, 1.0, y, 3, False, 1]                                  # noqa: E731
    _page(tmp_path / "arch", "tw_revenue.html", {"ym": "2026-11", "stages": st, "rows": [row("2327", "國巨", "야교", "YAGEO", 1, 1_500_000, 21.7), row("3529", "力旺", "이메모리", "eMemory", -1, 200_000, 8.0)],
                                                 "rel": {"r": "같은 제품"}, "ln": [{"t": "009150.KS", "n": "삼성전기", "m": "KR", "l": [["2327", "r", "MLCC", ""], ["@passive", "r", "MLCC", ""]]}], "pr": []})
    con = ef.connect()
    from trade.export_catalog import BY_NAME
    with con:
        for name, up in (("라면", 2), ("MLCC", 1)):
            for i in range(26):
                m = ef.add_months("2026-11", -i)
                con.execute("INSERT INTO item VALUES(?,?,?,?)", (BY_NAME[name].hs[0], m, 80_000_000 * (up if i < 12 else 1), 1000))
                con.execute("INSERT INTO country VALUES(?,?,?,?,?)", (BY_NAME[name].hs[0], m, "US", 40_000_000 * (up if i < 12 else 1), 10))
        con.execute("INSERT INTO country_name VALUES('US','미국')")
        con.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)", [("latest", "2026-11")])
    monkeypatch.setattr(ef, "latest", lambda c: "2026-11")
    con.close()
    return tmp_path


def _t(q):
    s, bad = qa.gather(q)
    return [x.title for x in s], s, bad


def test_words_drop_particles_and_common_words():
    w = qa.words("삼성전기는 대만 월매출로 보면 하닉이랑 비교해서 어떤가")
    assert "삼성전기" in w and "sk하이닉스" in w and "대만" not in w and "매출" not in w


@pytest.mark.parametrize("ws,name,want", [(["메모리"], "이메모리", 0), (["하이닉스"], "SK하이닉스", 1), (["전력"], "한국전력", 0), (["nvda"], "NVDA", 2), (["하나"], "하나마이크론", 0), (["에너지"], "탈렌 에너지", 0), (["카카오"], "카카오", 2), (["ls"], "LSEG", 0), (["삼성전기"], "삼성전기", 2)])
def test_company_names_are_not_caught_by_topic_words(ws, name, want):
    assert qa.co_hit(ws, name) == want


def test_the_named_things_come_first(box):
    t, s, bad = _t("대만 월매출로 보면 삼성전기는 어떤가")
    i = next(k for k, x in enumerate(t) if "삼성전기 연결" in x)
    assert i < 4 and "야교(2327): 15.0억 대만달러, 전년비 +21.7%" in "\n".join(s[i].lines) and "수동부품 단계 전년비 +12.5%" in "\n".join(s[i].lines)
    assert any("AI 2층 칩 · 삼성전기" in x for x in t) and any(x.startswith("메모리 사이클") for x in bad)
    t, s, _b = _t("라면 수출은 어디로 가나")
    assert t[0].startswith("한국 수출 ·") and any(x == "한국 수출 · 라면" for x in t[:2])
    x = next(x for x in s if x.title == "한국 수출 · 라면")
    assert "160.0백만 달러, 전년비 +100.0%" in x.lines[0] and "2026-11 160.0" in x.lines[1] and "미국 80.0백만 달러(+100.0%)" in x.lines[2] and x.link.startswith("trade/export_flow.html#item=")
    t, s, _b = _t("AI 데이터센터 전력에서 실제 매출이 나는 한국 회사")
    x = next(x for x in s if x.title == "AI 1층 에너지 · 요약")
    assert any("HD현대일렉트릭" in ln or "효성중공업" in ln for ln in x.lines)
    t, s, _b = _t("여러 AI 에이전트가 함께 쓰는 회사")
    assert "에이전트 겹침 · 여러 에이전트가 쓰는 회사" == t[0] and any("부킹홀딩스" in x for x in s[0].lines) and "에이전트 4개" in s[0].lines[0]


def test_a_broken_page_is_named_and_the_rest_answers(box):
    (box / "arch" / "tw_revenue.html").write_text("<script id='data' type='application/json'>{깨짐</script>", encoding="utf-8")
    t, _s, bad = _t("라면 수출")
    assert "대만 월매출(읽기 오류)" in bad and any("라면" in x for x in t)


def test_the_amount_given_is_bounded(box, monkeypatch):
    monkeypatch.setattr(qa, "MAX_CHARS", 1500)
    s, _ = qa.gather("라면 수출")
    assert s and sum(len(x) for i in s for x in i.lines) <= 1500 and any(i.title == "한국 수출 · 라면" for i in s)


SR = [qa.Src("한국 수출 · 라면", "trade/export_flow.html#item=1", "2026-11", ["라면: 160.0백만 달러, 전년비 +100.0%, 1,234.50"], 60), qa.Src("둘째", "b.html", "", ["x 26.3Q 2026-09"], 1)]


def _p(o, q="라면 어때 77"):
    return qa.parse(json.dumps(o, ensure_ascii=False), SR, q, qa.prompt_of(q, SR, [], None))


def test_the_answer_is_checked_against_what_was_given():
    a = _p({"answer": [{"t": "라면은 160백만 달러, +100% 늘었습니다. 1234.5 와 77 과 26년 9월.", "src": [1, 1, 9, True, "2"]}, {"t": "내년에는 345백만 달러가 됩니다."}], "missing": "전망", "next": ["나라별", 3, "", "b", "c", "d"]})
    assert a["odd"] == ["345"] and a["answer"][0]["src"] == [1] and a["answer"][1]["src"] == [] and list(a["srcs"]) == ["1"] and a["next"] == ["나라별", "b", "c"]
    assert _p({"answer": []}) is None and _p({"answer": "글"}) is None and qa.parse("형식 아님", SR, "", "") is None


def test_the_prompt_limits_the_ai_to_the_material():
    t = qa.prompt_of("q?", SR, ["소비 트렌드(아직 자료 없음)"], {"q": "앞 질문", "a": {"answer": [{"t": "앞 답"}]}})
    assert "이 안에서만" in t and "[1] 한국 수출 · 라면 (기준 2026-11)" in t and "소비 트렌드(아직 자료 없음)" in t and "앞 답" in t and "사라·팔라고 말하지" in t


def _ai(monkeypatch, claude=("", "한도 초과", ""), gemini=("", "키 없음"), ready=True):
    from bot import claude_sub
    from bot import expert_view as ev
    seen = {"g": 0}

    def ca(prompt, **k):
        seen["c"] = k
        return claude

    def ga(prompt, **k):
        seen["g"] += 1
        seen["gk"] = k
        return gemini
    monkeypatch.setattr(claude_sub, "ready", lambda: ready)
    monkeypatch.setattr(claude_sub, "ask", ca)
    monkeypatch.setattr(ev, "call_ai", ga)
    return seen


GOOD = json.dumps({"answer": [{"t": "라면이 늘었습니다.", "src": [1]}], "missing": "", "next": []}, ensure_ascii=False)


def test_the_subscription_answers_first_and_gemini_only_when_it_cannot(box, monkeypatch):
    seen = _ai(monkeypatch, claude=(GOOD, "", "sonnet"))
    i = qa.ask("라면 수출 어때", start=False)["id"]
    r = qa.answer(i, "라면 수출 어때")
    assert r["status"] == "done" and "구독" in r["engine"] and seen["g"] == 0 and seen["c"]["models"] == ("sonnet",) and not seen["c"].get("search")
    seen = _ai(monkeypatch, gemini=(GOOD, ""))
    r = qa.answer(i, "라면 수출 어때")
    assert r["status"] == "done" and "한도 초과" in r["engine"] and seen["gk"]["subsystem"] == "data_qa" and not seen["gk"].get("search")
    from bot.usage_tracker import AUX_COST_SUBSYSTEMS
    assert "data_qa" in AUX_COST_SUBSYSTEMS
    _ai(monkeypatch, claude=("엉뚱한 글", "", "sonnet"), gemini=("", "키 없음"))
    r = qa.answer(i, "라면 수출 어때")
    assert r["status"] == "fail" and r["why"] == "키 없음"


def test_questions_are_kept_and_limited(box, monkeypatch):
    assert not qa.ask("어")["ok"] and not qa.ask("가" * 501)["ok"]
    a, b = qa.ask("첫 질문입니다", start=False), qa.ask("둘째 질문입니다", start=False)
    assert qa.ask("첫 질문입니다", start=False) == {"ok": True, "id": a["id"], "dup": True} and "2개" in qa.ask("셋째 질문입니다", start=False)["error"]
    rows = qa.load()
    rows[0]["at"] = (qa.ev.now_kst() - timedelta(minutes=30)).isoformat()
    qa._save(rows)
    assert qa.stale(rows[0]) and qa.ask("셋째 질문입니다", start=False)["ok"]
    assert qa.delete(b["id"]) and not qa.delete(b["id"]) and len(qa.load()) == 2
    qa.path().write_text("{깨짐", encoding="utf-8")
    with pytest.raises(ValueError):
        qa.ask("넷째 질문입니다", start=False)
    assert qa.path().read_text(encoding="utf-8") == "{깨짐"                                 # 깨진 기록을 빈 목록으로 덮지 않는다


def test_the_list_is_safe_html(box, monkeypatch):
    _ai(monkeypatch, claude=(json.dumps({"answer": [{"t": "<b>999</b> 늘었습니다", "src": [1]}, {"t": "근거 없음"}], "missing": "전망", "next": ["확인"]}), "", "sonnet"))
    q = "<script>라면 수출"
    qa.answer(qa.ask(q, start=False)["id"], q)
    d = qa.api_list()
    assert d["running"] == 0 and "<script>" not in d["html"] and "&lt;script&gt;라면" in d["html"] and "<b>999" not in d["html"] and "그대로 찾지 못한 숫자: 999" in d["html"] and "자료 번호 없음" in d["html"] and "자료에 없는 것" in d["html"] and " open" in d["html"]
    used = {c for m in re.findall(r"""class=["']?([a-zA-Z][\w \-]*)""", d["html"] + page.render()) for c in m.split()}
    css = re.search(r"<style>(.*?)</style>", page.render(), re.S)[1]
    assert not {c for c in used if not re.search(rf"\.{re.escape(c)}(?![\w-])", css)}


def test_what_the_ai_wrote_is_escaped():
    x = "a < b & <img src=x>"
    h = qa.row_html({"id": "1", "at": "2026-12-26T00:00:00", "q": x, "status": "done", "engine": x, "bad": [x], "a": {"answer": [{"t": x, "src": []}], "missing": x, "next": [x], "srcs": {"1": [x, "a.html", x]}, "odd": [x]}})
    assert "<img" not in h and h.count("&lt;img") == 10


def test_the_server_takes_and_lists_questions(box, monkeypatch):
    import io
    from bot import dashboard_server as ds
    got = []

    class H:
        _reply_json = lambda self, c, d: got.append((c, d))                                 # noqa: E731
    h = H()
    monkeypatch.setattr(qa, "answer", lambda *a: None)

    def post(path, body):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        h.path, h.headers, h.rfile = path, {"Content-Length": str(len(b))}, io.BytesIO(b)
        cls._handle_data_qa_post(h)
        return got[-1]
    cls = next(c for c in vars(ds).values() if isinstance(c, type) and hasattr(c, "_handle_data_qa_post"))
    c, d = post("/api/data_ask", {"q": "라면 수출 어때"})
    assert c == 200 and d["ok"]
    cls._handle_data_qa_get(h)
    assert got[-1][1]["n"] == 1
    assert post("/api/data_qa_delete", {"id": d["id"]})[0] == 200 and post("/api/data_qa_delete", {"id": "x"})[0] == 400 and post("/api/data_ask", [1])[0] == 400 and post("/api/data_ask", b"")[0] == 400
    s = open(ds.__file__, encoding="utf-8").read()
    assert 'raw == "/api/data_qa"' in s and '("/api/data_ask", "/api/data_qa_delete")' in s


def test_the_page_sends_and_draws(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    (tmp_path / "t.js").write_text("""var E={},sent=[];function el(i){return E[i]=E[i]||{value:'',textContent:'',innerHTML:'',L:{},a:{},addEventListener:function(k,f){this.L[k]=f},getAttribute:function(k){return this.a[k]},setAttribute:function(k,v){this.a[k]=v},querySelectorAll:function(){return []},focus:function(){}}}
var D={},document={getElementById:el,addEventListener:function(k,f){D[k]=f}},confirm=function(){return true},fetch=function(u,o){sent.push([u,o.body]);return Promise.resolve({json:function(){return Promise.resolve(o.body?{ok:true}:{ok:true,html:'<b>목록</b>',running:0})}})};
""" + page.JS + """
setTimeout(function(){el('q').value=' 라면 ';el('send').L.click();setTimeout(function(){D.click({target:{closest:function(s){return s==='[data-del]'?{getAttribute:function(){return 'abc'}}:null}}});setTimeout(function(){console.log(JSON.stringify([sent,el('list').innerHTML,el('q').value,el('msg').textContent]));process.exit(0)},20)},20)},20);""", encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    sent, html, q, msg = json.loads(r.stdout)
    assert sent[0][0] == "api/data_qa" and ["api/data_ask", '{"q":"라면"}'] in sent and ["api/data_qa_delete", '{"id":"abc"}'] in sent and html == "<b>목록</b>" and q == "" and msg == "지웠습니다"


# ── 나머지 모든 화면 ─────────────────────────────────────────────────
PG = """<html><head><title>💧 유동성 보드</title><style>.a{} 삼성전기</style></head><body><div class='nav'><a>삼성전기 메뉴</a></div><h1>유동성</h1><p>기준 2026-12-24</p>
<details class='guide'><summary>읽는 법</summary>삼성전기 설명</details><script>var x='삼성전기';</script>
<table><thead><tr><th>종목</th><th>거래대금</th></tr></thead><tbody><tr><td>삼성전기 &amp; 우</td><td>1,234억</td></tr><tr><td>다른 회사</td><td>9억</td></tr></tbody></table>
<div class=card><h3>뉴스</h3><p>첫 줄</p><p>삼성전기가 새 공장을 짓는다</p><p>뒷줄</p></div></body></html>"""


def test_every_other_page_is_read_as_text(tmp_path, monkeypatch):
    from bot import page_text as pt
    monkeypatch.setenv("TRADE_DATA_DIR", str(tmp_path / "tr"))
    (tmp_path / "new_board.html").write_text(PG, encoding="utf-8")                          # 이름을 어디에도 등록하지 않은 새 화면
    (tmp_path / "portfolio.html").write_text(PG, encoding="utf-8")
    (tmp_path / "other.html").write_text("<title>x</title><p>관계없는 글 failure</p>", encoding="utf-8")
    (tmp_path / "tr" / "dashboard").mkdir(parents=True)
    (tmp_path / "tr" / "dashboard" / "index.html").write_text(PG, encoding="utf-8")
    got, bad = pt.search(tmp_path, ["삼성전기", "AI"], set(), set())
    assert [x["u"] for x in got] == ["new_board.html", "trade/index.html"] and not bad       # 개인 자산은 읽지 않고 'failure' 는 AI 가 아니다
    x = got[0]
    assert x["t"] == "유동성 보드" and x["at"] == "2026-12-24" and "종목 | 거래대금" in x["ls"] and "삼성전기 & 우 | 1,234억" in x["ls"] and "뉴스" in x["ls"] and "첫 줄" in x["ls"]
    assert not any("메뉴" in s or "설명" in s or "var x" in s or "9억" in s for s in x["ls"])
    got, _ = pt.search(tmp_path, [], {"new_board.html"}, set())
    assert got[0]["all"] and any("9억" in s for s in got[0]["ls"])                           # 화면을 통째로 물으면 앞에서부터
    t = iter([0, 99, 99, 99, 99])
    assert "시간 초과" in pt.search(tmp_path, ["삼성전기"], set(), set(), clock=lambda: next(t))[1][0]


def test_private_money_never_reaches_the_ai():
    from bot import page_text as pt
    assert {"portfolio.html", "budget.html"} <= pt.SKIP
    assert not {u for _rx, us in qa.WHOLE for u in us} & pt.SKIP


def test_a_question_in_plain_words_opens_the_right_page(box):
    (box / "arch" / "market_timing.html").write_text("<title>🚦 시장타이밍</title><h1>시장</h1><p>과열 점수 71</p>", encoding="utf-8")
    t, s, _b = _t("지금 장세는 과열인가")
    assert t[0] == "화면 · 시장타이밍" and "과열 점수 71" in s[0].lines and s[0].link == "market_timing.html"


def test_industries_are_a_source_and_only_when_asked(box):
    from bot import industry_page as ip
    from bot.industry import ALL
    ex = {"ym": "2026-11", "say": "요약 글", "ms": [], "rows": [{"k": "ram", "g": "먹는 것", "n": "라면", "p": "ram", "imp": 0, "u": [], "w": [], "now": 480.0, "d": 1, "y": 26.3, "q": 20.0, "c": 5.2, "pos": 90}]}
    for k in ("food", "fin"):
        c = ALL[k]
        (box / "arch" / c.Y.page).write_text(ip.render_one(c, c.payload(), None, ex if k == "food" else None), encoding="utf-8")
    t, s, bad = _t("삼양식품 라면은 어때")
    assert "산업 음식료·담배 · 삼양식품" in t and any("해외가 매출의 83.5%" in ln for x in s for ln in x.lines)
    x = next(x for x in s if x.title == "산업 음식료·담배 · 품목별 수출입")
    assert "라면: 최근 석 달 480.0백만 달러, 전년비 +26.3%(물량 +20.0%, 단가 +5.2%)" in x.lines
    assert not any("은행" in a for a in t) and not any("산업" in b for b in bad)              # 묻지 않은 산업은 자리를 쓰지 않고, 아직 없는 화면은 경고하지 않는다
    assert any(a.startswith("산업 은행·증권·보험") for a in _t("금융 배당은 어떤가")[0])


# ── 지식그래프 ───────────────────────────────────────────────────────
@pytest.fixture
def kg(tmp_path, monkeypatch):
    """Thesis 의 실제 표 모양(2026-12-26 `src/store/*.py` 에서 옮김)."""
    import sqlite3
    from datetime import date
    d = tmp_path / "th"
    (d / "notes").mkdir(parents=True)
    (d / "vault" / "SecondBrain" / "Wiki").mkdir(parents=True)
    (d / "alpha").mkdir()
    monkeypatch.setenv("TRADINGAGENTS_THESIS_DATA", str(d))
    day = date.today().isoformat()
    c = sqlite3.connect(d / "meta.db")
    c.executescript("CREATE TABLE documents(id TEXT PRIMARY KEY, source TEXT, type TEXT, title TEXT, summary TEXT, ingested_at TEXT);"
                    "CREATE VIRTUAL TABLE chunk_fts USING fts5(cid UNINDEXED, doc_id UNINDEXED, text, tokenize='trigram'); CREATE TABLE chunk_fts_map(cid TEXT PRIMARY KEY, rid INTEGER, doc_id TEXT);")
    for i, (src, t, sm, tx) in enumerate([("https://a.example/1", "하이브리드 본딩 정리", "요약 하나", "삼성전기와 하이브리드 본딩 장비 이야기"), ("file.pdf", "다른 글", "", "삼성전기 이야기만"), ("x", "무관", "", "아무 상관 없는 글")]):
        c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)", (str(i), src, "web", t, sm, f"{day}T01:00:00+00:00"))
        c.execute("INSERT INTO chunk_fts VALUES(?,?,?)", (f"c{i}", str(i), tx))
    c.commit()
    c = sqlite3.connect(d / "notes.db")
    c.execute("CREATE TABLE notes(id TEXT, title TEXT, source_ref TEXT, md_path TEXT, created TEXT)")
    c.execute("INSERT INTO notes VALUES('n1','본딩 노트','https://n.example','/app/data/notes/n1.md',?)", (day,))
    c.commit()
    (d / "notes" / "n1.md").write_text("하이브리드 본딩은 범프가 없다", encoding="utf-8")
    c = sqlite3.connect(d / "kg.db")
    c.executescript("CREATE TABLE edges(id INTEGER PRIMARY KEY, src TEXT, rel TEXT, dst TEXT, doc_id TEXT, confidence REAL, ts TEXT); CREATE TABLE entity_canon(norm_key TEXT PRIMARY KEY, canonical TEXT);")
    c.execute("INSERT INTO entity_canon VALUES('삼성전기','삼성전기')")
    c.execute("INSERT INTO edges VALUES(1,'삼성전기','supplies','엔비디아','0',.9,?)", (day,))
    c.execute("INSERT INTO edges VALUES(2,'삼성전기우선주','x','남의 것','0',.9,?)", (day,))
    c.commit()
    c = sqlite3.connect(d / "bookmarks.db")
    c.execute("CREATE TABLE links(url TEXT, title TEXT, tags TEXT, memo TEXT, category TEXT, created TEXT)")
    c.execute("INSERT INTO links VALUES('javascript:alert(1)','하이브리드 링크','','메모','반도체',?)", (day,))
    c.commit()
    (d / "vault" / "SecondBrain" / "Wiki" / "삼성전기.md").write_text("---\ntags: x\n---\n# 삼성전기\n[[MLCC|적층콘덴서]] 1위 [[자료 1]]", encoding="utf-8")
    (d / "vault" / "SecondBrain" / "Wiki" / "대주전자재료.md").write_text("남", encoding="utf-8")
    (d / "alpha" / "mentions_daily.csv").write_text(f"date,entity,docs,late_docs,edges,new_links,first_seen\n{day},삼성전기,7,0,1,1,\n2020-01-01,삼성전기,99,0,1,1,\n", encoding="utf-8")
    return d


def test_the_knowledge_graph_is_searched_and_left_untouched(kg):
    import hashlib
    from bot import qa_library as lib
    sig = lambda: {str(p.relative_to(kg)): hashlib.md5(p.read_bytes()).hexdigest() for p in kg.rglob("*") if p.is_file()}            # noqa: E731
    before = sig()
    got, bad = lib.search(["삼성전기", "하이브리드", "본딩"], ["삼성전기"])
    by = {}
    for x in got:
        by.setdefault(x["k"], []).append(x)
    assert [x["t"] for x in by["원문"]] == ["하이브리드 본딩 정리", "다른 글"] and by["원문"][0]["u"] == "https://a.example/1" and by["원문"][1]["u"] == ""       # 낱말이 많이 맞은 글부터
    assert "요약 하나" in by["원문"][0]["x"] and "장비 이야기" in by["원문"][0]["x"]
    assert "범프" in by["학습노트"][0]["x"] and by["위키"][0]["x"] == "# 삼성전기 적층콘덴서 1위 자료 1" and len(by["위키"]) == 1
    assert [x["x"] for x in by["관계"]] == ["삼성전기 — supplies → 엔비디아"]                  # 이름이 비슷한 남의 것은 싣지 않는다
    assert by["링크"][0]["u"] == "" and "최근 14일 7건, 그 앞 14일 0건" in by["언급 수"][0]["x"]
    assert "지난 Q&A(아직 없음)" in bad and sig() == before
    assert lib.search([], []) == ([], [])


def test_a_slow_index_is_cut_and_named(kg, monkeypatch):
    from bot import qa_library as lib

    def slow(*_a):
        raise TimeoutError
    got, bad = lib.search(["본딩"], [], (("Archive", slow), ("Note", lib.notes)))
    assert bad == ["Archive(시간 초과)"] and got
    monkeypatch.setattr(lib, "SECONDS", -1)
    con = lib._open("meta.db")
    with pytest.raises(Exception, match="interrupted"):
        con.execute("WITH RECURSIVE t(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM t WHERE i<9000000) SELECT count(*) FROM t").fetchone()


def test_the_answer_can_rest_on_the_graph_and_other_pages(box, kg, monkeypatch):
    (box / "arch" / "dart_feed.html").write_text(PG, encoding="utf-8")
    t, s, bad = _t("삼성전기 하이브리드 본딩은 어떤가")
    assert any(x.startswith("지식그래프 · 원문 · 하이브리드") for x in t) and any(x.startswith("지식그래프 · 관계") for x in t) and "화면 · 유동성 보드" in t and any(x.startswith("AI 2층 칩 · 삼성전기") for x in t)
    assert "지식그래프 지난 Q&A(아직 없음)" in bad
    monkeypatch.setitem(qa.SHARE, "lib", 300)
    s2, _ = qa.gather("삼성전기 하이브리드 본딩은 어떤가")
    assert sum(len(ln) for x in s2 if x.kind == "lib" for ln in x.lines) <= 300 and len(s2) < len(s)
    p = qa.prompt_of("q", s, [], None)
    assert "글 자료" in p and "의견" in p


def test_a_source_without_an_address_is_not_a_link():
    h = qa.row_html({"id": "1", "at": "2026-12-26T00:00:00", "q": "q", "status": "done", "find_sec": 7.2, "a": {"answer": [{"t": "글", "src": [1, 2]}], "missing": "", "next": [], "odd": [], "srcs": {"1": ["지식그래프 · 위키", "", ""], "2": ["원문", "https://a.example", ""]}}})
    assert "<span class='rf'" in h and "<span class='nl'" in h and "href=''" not in h and h.count("target='_blank'") == 2 and "자료 찾기 7초" in h


def test_results_and_targets_are_a_source(box, tmp_path, monkeypatch):
    from contextlib import closing
    from bot import earn_results as er
    from bot import targets as tg
    d = qa.ev.now_kst().date()
    monkeypatch.setenv("TRADINGAGENTS_EARN_DB", str(tmp_path / "er.db"))
    monkeypatch.setenv("TRADINGAGENTS_TARGETS_DB", str(tmp_path / "tg.db"))
    with closing(er.connect()) as con, con:
        con.execute("INSERT INTO rep(m,tk,d,name,op_e,op_a,p0,p1) VALUES('kr','009150',?,'삼성전기',5000,6910,100,110)", (d.isoformat(),))
    with closing(tg.connect()) as con, con:
        for i, f in enumerate(("가", "나", "다", "라")):
            for back, v in ((60, 100.), (5, 150.)):
                con.execute("INSERT INTO rep(m,tk,d,fk,firm,name,t) VALUES('kr','009150',?,?,?,?,?)", ((d - timedelta(days=back)).isoformat(), f, f, "삼성전기", v))
    t, s, _b = _t("삼성전기 목표가와 실적")
    a = next(x for x in s if x.title == "발표 결과 · 삼성전기")
    assert "상회, 영업이익 6,910억원(예상 5,000), 발표 뒤 주가 +10.0%" in a.lines[0]
    assert "평균 목표가 150" in next(x for x in s if x.title == "증권사 목표가 · 삼성전기").lines[0]
    assert "증권사 목표가 · 최근 30일 많이 바뀐 곳" in t and "발표 결과 · 최근 14일" in t


def test_it_stands_on_its_own_in_the_main_menu():
    from bot import chain_page as cp
    assert "ask.html" not in dict(cp.TABS) and "class='lay'" not in page.render()
    s = open("bot/dashboard.py", encoding="utf-8").read()
    assert s.count('href="ask.html"') == 2


def test_an_idle_database_in_someone_elses_folder_still_opens(tmp_path, monkeypatch):
    """아무도 안 열고 있는 WAL 파일은 폴더에 못 쓰면 읽기도 막힌다(2026-12-26 VM bookmarks.db). 쓰는 중이면 우회하지 않는다."""
    import sqlite3
    from bot import expert_library as el
    db = tmp_path / "b.db"
    c = sqlite3.connect(db)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE t(a)")
    c.execute("INSERT INTO t VALUES(7)")
    c.commit()
    c.close()
    real, seen = sqlite3.connect, []

    class Shut:
        def execute(self, *_a):
            raise sqlite3.OperationalError("attempt to write a readonly database")

        def close(self):
            pass
    monkeypatch.setattr(el.sqlite3, "connect", lambda u, **k: seen.append(u) or (real(u, **k) if "immutable" in u else Shut()))
    assert el._ro(db).execute("SELECT a FROM t").fetchone()["a"] == 7 and seen[1].endswith("?mode=ro&immutable=1")
    assert [p.name for p in tmp_path.iterdir()] == ["b.db"]
    (tmp_path / "b.db-wal").write_bytes(b"x")
    with pytest.raises(sqlite3.OperationalError):
        el._ro(db)
