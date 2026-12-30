"""🕸️ AI 에이전트 겹침 — 이름 맞추기, 겹침 세기, 단계 낮추기, 조사 문구, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime

import pytest

from bot import agents as ag
from bot import agents_page as page
from bot import chain_map as cg

NOW = datetime(2026, 12, 28, 7, 30, tzinfo=cg.KST)


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(ag.Agents, "db_path", lambda self: tmp_path / "a.db")
    monkeypatch.setattr(ag.Agents, "num_path", lambda self: tmp_path / "n.db")
    monkeypatch.setattr(ag.Agents, "taiwan", lambda self: {})
    return tmp_path


def test_the_list_is_well_formed():
    tk, parts = {c.tk for c in ag.COS}, {p.key for p in ag.PARTS}
    for c in ag.CLAIMS:
        assert c.tk in tk and c.part in parts and c.url.startswith("https://") and re.fullmatch(r"20\d\d-[01]\d", c.ym), c
        assert ag.agents_of(c.who) == [c.who] and ag.BY_NAME[c.who].owner != c.tk, c          # 상대는 목록의 이름 하나, 자기 에이전트는 적지 않는다
        assert c.stage in ("sales", "order", "test", "plan")
    assert len({ag.cid(c) for c in ag.CLAIMS}) == len(ag.CLAIMS) >= 55


@pytest.mark.parametrize("who,want", [("OpenAI ChatGPT", ["챗GPT"]), ("Claude (앤트로픽)", ["클로드"]), ("챗GPT·제미나이", ["챗GPT", "제미나이"]), ("Manus", ["Manus"]), ("비공개", []), ("", []),
                                      ("시리즈 A 투자사", ["시리즈 A 투자사"]), ("카카오 카나나", ["카카오 AI"])])
def test_agent_names_are_joined(who, want):
    assert ag.agents_of(who) == want


@pytest.mark.parametrize("q,stage,want", [("The app is now available in ChatGPT.", "sales", "sales"), ("The companies signed an agreement.", "sales", "order"), ("They plan to work on it.", "sales", "plan"),
                                          ("A pilot will begin.", "sales", "test"), ("Now available to all.", "plan", "plan"), ("올리브영을 연동했다", "sales", "sales")])
def test_in_use_needs_words_that_say_so(q, stage, want):
    assert ag.grade(q, stage) == want


def _c(t, *cl):
    return {"t": t, "n": t, "m": "US", "w": "", "p": [], "num": None, "c": [{"p": "shop", "who": w, "s": s, "ym": ym, "x": "", "u": "", "ok": 1, "q": "", "old": False} | k for w, s, ym, k in cl]}


def test_overlap_counts_distinct_living_agents():
    d = {"cos": [_c("AAA", ("챗GPT", "plan", "2026-01", {}), ("오픈AI", "sales", "2026-05", {}), ("클로드", "order", "2026-02", {}), ("그록", "sales", "2026-02", {"gone": ["end", "2026-03", "", ""]})),
                 _c("GOOGL", ("제미나이", "sales", "2026-01", {}), ("클로드", "order", "2026-01", {"gone": ["cut", "2026-02", "", ""]})),
                 _c("BBB", ("비공개", "sales", "2026-01", {})), _c("CCC", ("챗GPT·클로드·제미나이", "sales", "2026-01", {})), _c("DDD", ("챗GPT", "end", "2026-01", {}))]}
    o = ag.overlap(d)
    assert [(x["t"], len(x["a"]), x["live"]) for x in o] == [("CCC", 3, 3), ("AAA", 2, 1), ("GOOGL", 1, 0)]
    a = dict(o[1]["a"])
    assert a["챗GPT"]["ym"] == "2026-05" and list(a) == ["챗GPT", "클로드"]                    # 같은 에이전트는 하나로, 가장 앞선 근거로


ART = "https://news.example/a"
QUOTE = "Shopify is now available inside Perplexity for every shopper."


def test_the_weekly_scan_uses_the_same_checks(box, monkeypatch):
    seen = {}

    def ask(prompt, **k):
        seen["p"] = prompt
        row = {"tk": "SHOP", "name": "쇼피파이", "en": "Shopify", "part": "shop", "who": "Perplexity", "stage": "sales", "ym": "2026-12", "text": "퍼플렉시티에서 상품을 산다.", "quote": QUOTE, "url": ART}
        return json.dumps([row, row | {"quote": "Shopify was chosen by every agent in the world.", "url": ART + "2"}]), "", "Claude"
    monkeypatch.setattr(cg, "landing", lambda u: u)
    con = ag.MAP.connect()
    assert "새 근거 1건" in (s := ag.MAP.scan(con, now=NOW, ask=ask, get=lambda u: "AI agent shopping " * 20 + QUOTE)) and "1건 버림" in s
    p = seen["p"]
    assert "챗GPT(오픈AI)" in p and "이용자가 지금 쓸 수 있다" in p and "쓰는 중" in p and "매출이 이미 난다" not in p and '"new"' in p and "BKNG" in p
    shop = next(x for x in ag.overlap(ag.MAP.payload(NOW)) if x["t"] == "SHOP")
    assert "퍼플렉시티" in dict(shop["a"]) and len(shop["a"]) == 4
    t, _m = ag.MAP.digest(con, "2026-01-01")
    assert "[쓰는 중]" in t and "에이전트 겹침 새 소식" in t
    con.close()


def test_other_topics_keep_their_own_words():
    from bot.humanoid import MAP
    assert MAP.stage("sales") == "매출 발생" and MAP.grade("signed", "sales") == "order" and ag.MAP.stage("sales") == "쓰는 중"


def test_the_run_reads_no_filings(box):
    out = []
    ag.MAP.sync(out=out.append, now=NOW, get=lambda u: "AI agent " * 50 + " ".join(c.en for c in ag.COS), num=lambda t: ("26.3Q", 1.0, "USD", 5.0, "x"), ask=lambda *a, **k: ("[]", "", "Claude"), items=[])
    assert "새 공급계약 공시 0건" in out[0] and "새 근거 0건" in out[0]
    d = ag.MAP.payload(NOW)
    assert d["bad"] == 0 and next(c for c in d["cos"] if c["t"] == "UBER")["num"][3] == 5.0


def _run(h: str, tmp, tail: str = "", hash_: str = "") -> str:
    if not shutil.which("node"):
        pytest.skip("node 없음")
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    (tmp / "t.js").write_text("""var L={},main={},document={getElementById:function(i){return i==='data'?{textContent:%s}:main},addEventListener:function(k,f){L[k]=f}},window={addEventListener:function(){},scrollTo:function(){}},location={hash:%s},history={};
function tap(k,v){L.click({target:{closest:function(s){return s==='[data-k]'?{getAttribute:function(a){return a==='data-k'?k:v}}:null}}})}
%s
%s;console.log(main.innerHTML);""" % (json.dumps(data), json.dumps(hash_), page.JS, tail), encoding="utf-8")
    r = subprocess.run(["node", str(tmp / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "undefined" not in r.stdout and "NaN" not in r.stdout
    return r.stdout


def test_the_page_works(box):
    h = page.render(ag.MAP.payload(NOW))
    assert "가장 많이 겹치는 곳은 런던증권거래소그룹, 부킹홀딩스(4개)" in h and "None" not in h
    o = _run(h, box, "tap('tab','co')")
    assert o.index("부킹홀딩스") < o.index("우버") < o.index("GS리테일") and "쓰는 중 4" in o and "비자" not in o
    kr = _run(h, box, "tap('tab','co');tap('m','KR')")
    assert "카카오" in kr and "부킹홀딩스" not in kr
    jp = _run(h, box, "tap('tab','co');tap('m','JP')")
    assert "메루카리" in jp and "트립닷컴" not in jp and all(f">{n}</button>" in o for n in ("유럽", "일본", "중국", "홍콩", "대만", "그 밖"))
    pay = _run(h, box, "tap('tab','co');L.change({target:{id:'p',value:'pay'}})")
    assert "페이팔" in pay and "우버" not in pay
    a = _run(h, box)                                                      # 처음 화면은 에이전트별(사용자 2026-12-30)
    assert a.index("에이전트별") < a.index("회사별")
    assert "챗GPT" in a and f"오픈AI · {len({c.tk for c in ag.CLAIMS if c.who == '챗GPT'})}곳" in a and "부킹홀딩스 <small>여행" in a
    one = _run(h, box, hash_="#c=BKNG")
    assert "종목 조회" in one and one.count('class="row"') == 4 and "1년 넘은 소식" in one and "원문 대조 전" in one
    used = {c for m in re.findall(r"""class=["']([a-zA-Z][\w \-]*)["']""", h + o + a + one) for c in m.split()}
    css = re.search(r"<style>(.*?)</style>", h, re.S)[1]
    assert not {c for c in used if not re.search(rf"\.{re.escape(c)}(?![\w-])", css)}
