"""🤖 휴머노이드 공급망 — 원문 대조, 새 근거 거르기, 회사 숫자, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import consumer_growth as cg
from bot import consumer_trends as ct
from bot import chain_map as cm
from bot.humanoid import MAP as hm
from bot import humanoid_page as page
from bot import trend_catalog as cat
from bot.humanoid_catalog import BY_PART, BY_TK, CLAIMS, COS, PARTS, STAGES

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=cm.KST)
PAD = " 본문을 채우는 문장입니다." * 40
Q = "삼현은 북미 휴머노이드 회사와 구동기 공급 계약을 체결했다고 밝혔다."
X = {"tk": "437730.KQ", "name": "삼현", "en": "삼현", "part": "act", "who": "북미 회사", "stage": "order", "ym": "2026-12", "text": "휴머노이드 구동기 공급 계약.", "quote": Q, "url": "https://news.example/1"}


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(hm, "db_path", lambda: tmp_path / "h.db")
    monkeypatch.setattr(hm, "num_path", lambda: tmp_path / "num.db")
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    c = hm.connect()
    yield c
    c.close()


def nums():
    return hm.num_connect()


def test_the_catalogue_is_complete():
    assert len(COS) == len(BY_TK) and all(set(c.parts) <= set(BY_PART) and c.parts for c in COS)
    for c in CLAIMS:
        assert c.part in BY_TK[c.tk].parts and c.stage in STAGES and c.stage and c.url.startswith("https://") and re.fullmatch(r"20\d\d-\d\d", c.ym) and c.text.endswith("."), c
    assert len({cm.cid(c) for c in CLAIMS}) == len(CLAIMS)
    assert {p for c in COS for p in c.parts} == set(BY_PART)
    assert all(0 < p.x < 220 and 0 < p.y < 410 for p in PARTS)


def test_a_claim_needs_the_page_to_say_it():
    ok = lambda u: Q + PAD                                                       # noqa: E731
    c, q, co = hm.accept(X, get=ok, now=NOW)
    assert (c.tk, c.stage, q, co) == ("437730.KQ", "order", Q, BY_TK["437730.KQ"])
    for change, page_text, why in (({}, "다른 회사의 휴머노이드 이야기" + PAD, "회사 이름"), ({}, "삼현 실적" + PAD, "로봇"), ({}, "삼현은 휴머노이드 구동기를 만든다." + PAD, "인용한 문장"),
                                   ({"ym": "2026-01"}, Q + PAD, "최근"), ({"ym": "2027-03"}, Q + PAD, "최근"), ({"part": "wing"}, Q + PAD, "형식"), ({"stage": "bought"}, Q + PAD, "형식"), ({"quote": "짧다"}, Q + PAD, "인용문"),
                                   ({"text": "협동로봇 공급.", "quote": "삼현은 협동로봇 구동기 공급 계약을 체결했다고 밝혔다."}, "삼현은 협동로봇 구동기 공급 계약을 체결했다고 밝혔다." + PAD, "휴머노이드 소식")):
        with pytest.raises(ValueError, match=why):
            hm.accept({**X, **change}, get=lambda u, t=page_text: t, now=NOW)

    def dead(u):
        raise cm.Unreadable("HTTP 403")
    with pytest.raises(ValueError, match="못 읽음"):
        hm.accept(X, get=dead, now=NOW)


def test_the_stage_never_exceeds_the_quote():
    assert cm.grade("We have shipped 10,000 units and booked revenue", "sales") == "sales"
    assert cm.grade("signed a supply agreement", "sales") == "order"
    assert cm.grade("sent samples for evaluation", "order") == "test"
    assert cm.grade("plans to enter the market", "sales") == "plan"
    assert cm.grade("We have shipped 10,000 units", "plan") == "plan"


def test_only_public_https_pages_are_read(monkeypatch):
    ip = {"a": "127.0.0.1"}
    monkeypatch.setattr(cm.socket, "getaddrinfo", lambda h, p, **k: [(0, 0, 0, "", (ip["a"], p))])
    for bad in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
        ip["a"] = bad
        with pytest.raises(cm.Unreadable):
            cm._public("https://x.example/")
    ip["a"] = "8.8.8.8"
    cm._public("https://x.example/")
    for u in ("http://x.example/", "https://x.example:8080/", "https://u@x.example/", "file:///etc/passwd"):
        with pytest.raises(cm.Unreadable):
            cm._public(u)


def test_a_redirect_is_checked_again(monkeypatch):
    import requests
    monkeypatch.setattr(cm.socket, "getaddrinfo", lambda h, p, **k: [(0, 0, 0, "", ("10.0.0.1" if h == "in" else "8.8.8.8", p))])

    class R:
        def __init__(self, **k):
            self.__dict__.update({"is_redirect": False, "status_code": 200, "headers": {"content-type": "text/html; charset=utf-8"}, "encoding": "utf-8"}, **k)

        def close(self):
            pass

        def iter_content(self, n):
            yield "<p>삼현 &amp; 로봇</p><script>x</script>".encode()
    asked = []
    monkeypatch.setattr(requests, "get", lambda u, **k: asked.append(u) or (R(is_redirect=True, headers={"location": "https://in/"}) if "go" in u else R()))
    with pytest.raises(cm.Unreadable, match="바깥"):
        cm.fetch("https://go.example/")
    assert asked == ["https://go.example/"]
    assert cm.fetch("https://ok.example/").split() == ["삼현", "&", "로봇"]


def test_unreadable_is_not_wrong(con, monkeypatch):
    three = CLAIMS[:3]
    monkeypatch.setattr(hm, "CLAIMS", three)

    def get(u):
        if u == three[0].url:
            return " ".join(cm.names(BY_TK[three[0].tk])) + " 로봇" + PAD
        if u == three[1].url:
            return "엉뚱한 글" + PAD
        raise cm.Unreadable("HTTP 403")
    assert hm.verify(con, now=NOW, get=get, until=9e12) == 3
    by = {c["t"]: c for c in hm.payload(NOW)["cos"]}
    assert [x["ok"] for x in by[three[0].tk]["c"]] == [1] and by[three[1].tk]["c"] == [] and [x["ok"] for x in by[three[2].tk]["c"]] == [2]
    assert by[three[1].tk]["s"] == ""                                             # 근거가 빠지면 '후보' 로 내려간다
    assert hm.verify(con, now=NOW + timedelta(hours=3), get=get, until=9e12) == 0
    assert hm.verify(con, now=NOW + timedelta(days=7), get=get, until=9e12) == 2   # 맞은 것은 다시 묻지 않는다


def test_the_weekly_search_uses_the_plan_and_keeps_only_checked(con):
    calls = []

    def ask(p, **k):
        calls.append(k)
        return "결과: " + json.dumps([X, {**X, "tk": "ABC", "name": "가짜", "en": "Fake Co"}, "깨진 것"]), "", "m"
    assert "새 근거 1건" in hm.scan(con, now=NOW, ask=ask, get=lambda u: Q + PAD)
    assert calls[0]["label"] == "humanoid_scan" and calls[0]["backup"] is False      # 오전에는 요금 드는 백업을 부르지 않는다
    assert hm.scan(con, now=NOW + timedelta(hours=3), ask=ask, get=lambda u: Q + PAD) == "" and len(calls) == 1
    hm.scan(con, now=NOW + timedelta(days=7), ask=ask, get=lambda u: Q + PAD)
    assert con.execute("SELECT COUNT(*) FROM claim").fetchone()[0] == 1            # 같은 근거를 두 번 넣지 않는다
    assert any(x["q"] == Q and x["ok"] == 1 for x in next(c for c in hm.payload(NOW)["cos"] if c["t"] == X["tk"])["c"])
    con.execute("DELETE FROM meta")
    assert "못했습니다" in hm.scan(con, now=NOW, ask=lambda p, **k: ("", "한도", ""), get=None)
    assert hm.scan(con, now=NOW + timedelta(hours=3), ask=ask, get=None) == ""     # 실패 직후 되풀이하지 않는다
    assert "새 근거" in hm.scan(con, now=NOW + timedelta(hours=6), ask=ask, get=lambda u: Q + PAD)   # 오후 실행이 다시 한다


def doc(i, rn="단일판매ㆍ공급계약체결", code="437730", name="휴머노이드 로봇용 액추에이터 공급", who="북미 로봇사", amt="50억원 (매출액대비 12%)", more=(), **k):
    return {"rcept_no": i, "report_nm": rn, "stock_code": code, "corp_name": "회사", "date": i[:8], "detail": [*more, *([f"계약: {name}"] if name else []), *([f"계약금액: {amt}"] if amt else []), *([f"계약상대: {who}"] if who else [])], **k}


def co_of(t):
    return next((c for c in hm.payload(NOW)["cos"] if c["t"] == t), None)


def test_only_robot_supply_contracts_are_taken():
    c = hm.contract
    assert c(doc("20261220000001"))["kind"] == "order" and c(doc("20261220000001"))["part"] == "act"
    r = c(doc("20261220000002", code="011070", name="로봇용 카메라 모듈 공급"))
    assert (r["kind"], r["tk"], r["part"]) == ("rb", "011070.KS", "eye") and "공시에 없습니다" in r["text"]
    assert c(doc("20261220000003", code="011070", name="스마트폰 카메라 모듈", who="북미 고객")) is None        # 본업 계약은 섞지 않는다
    assert c(doc("20261220000004", code="999990", name="로봇 물류 시스템")) is None              # 목록 밖은 휴머노이드라고 적힌 것만
    assert c(doc("20261220000005", code="999990", name="휴머노이드 감속기"))["part"] == "red"
    assert c(doc("20261220000006", rn="유동성공급계약의체결")) is None and c(doc("20261220000007", rn="최대주주변경")) is None


def test_a_cancelled_contract_loses_its_stage(con, monkeypatch):
    monkeypatch.setattr(hm, "CLAIMS", ())
    a = doc("20261220000001")
    hm.pull_dart(con, now=NOW, items=[a, doc("20260801000001", code="011070", name="로봇용 카메라")])
    assert co_of("437730.KQ")["s"] == "order" and co_of("011070.KS")["s"] == ""                # 로봇이라고만 적힌 계약은 단계를 올리지 않는다
    assert [x["at"] for x in hm.contracts(con)] == [NOW.isoformat(timespec="minutes"), ""]        # 옛 공시는 알리지 않는다
    hm.pull_dart(con, now=NOW, items=[a, doc("20261224000009", rn="단일판매ㆍ공급계약해지")])
    t = co_of("437730.KQ")
    assert t["s"] == "" and [x.get("gone", [""])[0] for x in t["c"] if x["s"] == "order"] == ["end"]
    text, _m = hm.digest(con, "0")
    assert "취소·해지" in text


def test_an_unmatched_cancellation_changes_nothing(con, monkeypatch):
    monkeypatch.setattr(hm, "CLAIMS", ())
    hm.pull_dart(con, now=NOW, items=[doc("20261220000001"), doc("20261224000009", rn="단일판매ㆍ공급계약해지", name="협동로봇 공급", who="다른 곳")])
    t = co_of("437730.KQ")
    assert t["s"] == "order" and "원문을 확인" in next(x["x"] for x in t["c"] if x["s"] == "end")


def test_a_company_outside_the_list_gets_its_real_market(con, monkeypatch):
    monkeypatch.setattr("bot.market.normalize_kr_ticker_suffix", lambda t: t.replace(".KS", ".KQ"))
    hm.pull_dart(con, now=NOW, items=[doc("20261220000001", code="123450", corp_name2="x")])
    assert co_of("123450.KQ")["n"] == "회사" and co_of("123450.KQ")["s"] == "order"


def test_a_correction_replaces_the_first_filing(con, monkeypatch):
    monkeypatch.setattr(hm, "CLAIMS", ())
    fix = doc("20261224000009", rn="[기재정정]단일판매ㆍ공급계약체결", amt="30억원", more=["정정(26-12-24): 계약금액 50억원 → 30억원 (-40%)"])
    hm.pull_dart(con, now=NOW, items=[doc("20261220000001"), fix])
    t = co_of("437730.KQ")
    assert len(t["c"]) == 1 and "30억원" in t["c"][0]["x"] and t["c"][0]["gone"][0] == "cut" and t["s"] == "order"
    assert hm.pull_dart(con, now=NOW, items=[{**fix, "detail": [*fix["detail"], "기간: 2027-01-01 ~ 2027-12-31"]}]) == 0
    assert "기간 2027-01-01" in co_of("437730.KQ")["c"][0]["x"]                   # 나중에 채워진 상세도 반영한다


def test_late_details_are_picked_up(con, monkeypatch):
    bare = doc("20261225000001", name="", who="", amt="")
    assert hm.pull_dart(con, now=NOW, items=[bare]) == 0 and hm.pull_dart(con, now=NOW, items=[doc("20261225000001")]) == 1


def test_a_news_cancellation_must_name_the_claim():
    old = CLAIMS[0]
    q = "삼현은 북미 휴머노이드 회사와의 구동기 공급 계약이 해지됐다고 밝혔다."
    x = {**X, "stage": "end", "quote": q, "of": cm.cid(old)}
    known = {cm.cid(old): old}
    c, _q, _co = hm.accept(x, get=lambda u: q + PAD, now=NOW, known=known)
    assert (c.stage, c.of, c.part) == ("end", cm.cid(old), old.part)
    with pytest.raises(ValueError, match="가리키는"):
        hm.accept({**x, "of": "nope"}, get=lambda u: q + PAD, now=NOW, known=known)
    with pytest.raises(ValueError, match="가리키는"):
        hm.accept({**x, "tk": "TSLA"}, get=lambda u: q + PAD, now=NOW, known=known)
    with pytest.raises(ValueError, match="취소"):
        hm.accept({**x, "quote": Q}, get=lambda u: Q + PAD, now=NOW, known=known)
    with pytest.raises(ValueError, match="오래된"):
        hm.accept({**x, "ym": "2026-09"}, get=lambda u: q + PAD, now=NOW, known={cm.cid(old): old._replace(ym="2026-10")} | {cm.cid(old): old._replace(ym="2026-10")})


def test_an_end_beats_a_later_delay(con, monkeypatch):
    from bot.humanoid_catalog import Claim
    a = Claim("TSLA", "maker", "a", "order", "2026-06", "계약.", "https://a/1")
    monkeypatch.setattr(hm, "CLAIMS", (a, Claim("TSLA", "maker", "a", "end", "2026-10", "취소.", "https://a/2", cm.cid(a)), Claim("TSLA", "maker", "a", "cut", "2026-11", "지연.", "https://a/3", cm.cid(a))))
    t = co_of("TSLA")
    assert t["s"] == "" and next(x for x in t["c"] if x["s"] == "order")["gone"][0] == "end"


def test_a_new_part_becomes_a_candidate(con):
    x = {**X, "part": "new", "newpart": "인공 피부", "newwhy": "손과 몸을 덮어 충격과 온도를 느끼게 한다."}
    assert "새 근거 1건" in hm.scan(con, now=NOW, ask=lambda p, **k: (json.dumps([x, {**x, "newpart": "감속기"}, {**x, "newpart": "Skin"}, {**x, "newwhy": ""}]), "", ""), get=lambda u: Q + PAD)
    d = hm.payload(NOW)
    assert [(n["n"], n["w"]) for n in d["new"]] == [("인공 피부", x["newwhy"])]
    assert "new:인공 피부" in next(c for c in d["cos"] if c["t"] == X["tk"])["p"]
    assert "인공 피부" in hm.scan_prompt([c for c, _q, _a, _c in hm.claims(con)], "2026-12-26")


def test_a_failed_revenue_is_asked_again_next_run(con, monkeypatch):
    monkeypatch.setattr(hm, "BY_TK", {"TSLA": BY_TK["TSLA"]})
    monkeypatch.setattr(hm, "claims", lambda c: [])

    def dead(t):
        raise LookupError("막힘")
    hm.pull_numbers(nums(), con, now=NOW, get=dead, until=9e12)
    assert hm.pull_numbers(nums(), con, now=NOW + timedelta(hours=3), get=dead, until=9e12) == 0
    assert hm.pull_numbers(nums(), con, now=NOW + timedelta(days=7), get=dead, until=9e12) == 1


def test_it_runs_once_a_week():
    t = open("deploy/humanoid.timer", encoding="utf-8").read()
    assert re.findall(r"^On\w+=.*$", t, re.M) == ["OnCalendar=Mon *-*-* 07:30:00 Asia/Seoul", "OnCalendar=Mon *-*-* 13:30:00 Asia/Seoul"]      # 오후는 못 한 AI 조사만 잇는다


def test_growth_compares_the_same_quarter(monkeypatch):
    import bot.dart_client as dc
    import bot.dart_quarterly as dq
    q = lambda y, n, v: {"label": f"{y % 100}.{n}Q", "year": y, "quarter": n, "financials": {"매출": v}}     # noqa: E731
    monkeypatch.setattr(dc, "get_dart", lambda: object())
    monkeypatch.setattr(dc, "dart_ready", lambda d: True)
    monkeypatch.setattr(dq, "get_quarterly_series", lambda d, t, n: [q(2025, 3, 100.0), q(2025, 4, 999.0), q(2026, 3, 150.0)])
    assert cm.revenue("437730.KQ") == ("26.3Q", 150.0, "KRW", 50.0, "DART")
    monkeypatch.setattr(dq, "get_quarterly_series", lambda d, t, n: [q(2025, 4, 999.0), q(2026, 3, 150.0)])
    assert cm.revenue("437730.KQ")[3] is None


def test_dart_series_uses_the_key_we_read():
    from bot.dart_client import _DART_CODE_MAP
    assert _DART_CODE_MAP["ifrs-full_Revenue"] == "매출"


def test_a_failed_pull_keeps_the_old_number(con, monkeypatch):
    monkeypatch.setattr(hm, "BY_TK", {"TSLA": BY_TK["TSLA"]})
    monkeypatch.setattr(hm, "claims", lambda c: [])
    assert hm.pull_numbers(nums(), con, now=NOW, get=lambda t: ("2026-09", 5e9, "USD", 12.0, "Yahoo"), until=9e12) == 1
    assert hm.pull_numbers(nums(), con, now=NOW, get=None, until=9e12) == 0

    def dead(t):
        raise LookupError("막힘")
    hm.pull_numbers(nums(), con, now=NOW + timedelta(days=7), get=dead, until=9e12)
    assert nums().execute("SELECT v, y, why FROM num").fetchone() == (5e9, 12.0, "LookupError: 막힘")


def test_an_old_claim_does_not_set_the_stage(con, monkeypatch):
    from bot.humanoid_catalog import Claim
    monkeypatch.setattr(hm, "CLAIMS", (Claim("TSLA", "maker", "a", "sales", "2025-01", "옛것.", "https://a/1"), Claim("TSLA", "maker", "b", "plan", "2026-11", "새것.", "https://a/2")))
    t = next(c for c in hm.payload(NOW)["cos"] if c["t"] == "TSLA")
    assert t["s"] == "plan" and [x["old"] for x in t["c"]] == [False, True]


def test_a_half_pulled_part_is_not_a_boom(con, monkeypatch):
    """소비재 밖 품목은 여섯 달을 다 받기 전에는 답하지 않는다 — 빈 달이 0 으로 읽히면 가짜 급증이 된다."""
    monkeypatch.setattr(ct, "PRODUCTS", tuple(cat.BY_HS[h] for h in ("090210", "330300")))
    assert not {h for p in PARTS for h in p.hs} & set(cat.BY_HS)                   # 소비재 평균에 섞이지 않는다
    c = ct.connect()
    try:
        assert {"848340", "842870"} <= set(ct.codes(c))
        need = [cg.back("2026-09", o) for o in (0, 1, 2, 12, 13, 14)]
        for cc in (842, 276, 392):
            for m in need:
                for h in cat.BY_HS:
                    c.execute("INSERT INTO done(ym, cc, part) VALUES(?,?,?)", (m, cc, h))
                for h in ("848340", "842870"):
                    if h == "842870" and m == need[-1] and cc == 392:
                        continue
                    c.execute("INSERT INTO done(ym, cc, part) VALUES(?,?,?)", (m, cc, h))
                    c.execute("INSERT INTO imp(hs, ym, cc, usd, kg, kr) VALUES(?,?,?,?,?,?)", (h, m, cc, 5e8, 1e6, 0))
        c.commit()
        b = ct.Board(c)
    finally:
        c.close()
    assert b.end == "2026-09"
    assert b.measure(("848340",))["g"] == 0 and b.measure(("842870",)) is None


def test_the_digest_sends_only_new_claims(con):
    assert hm.digest(con, "") == ("", "0")
    hm.scan(con, now=NOW, ask=lambda p, **k: (json.dumps([X]), "", ""), get=lambda u: Q + PAD)
    text, mark = hm.digest(con, "0")
    assert "삼현" in text and "수주·계약" in text and hm.digest(con, mark) == ("", mark)


def test_an_undelivered_digest_is_sent_again(con, tmp_path, monkeypatch):
    from bot import data_digest as dd
    monkeypatch.setattr(dd, "STATE", tmp_path / "s.json")
    monkeypatch.setattr(dd, "chat", lambda: "1")
    sent = []
    assert dd.deliver("hm", lambda d: hm.digest(con, d), push=lambda c, t: sent.append(t) or True) is False and dd.load_state()["hm"] == "0"
    hm.scan(con, now=NOW, ask=lambda p, **k: (json.dumps([X]), "", ""), get=lambda u: Q + PAD)
    assert dd.deliver("hm", lambda d: hm.digest(con, d), push=lambda c, t: False) is False and dd.load_state()["hm"] == "0"
    assert dd.deliver("hm", lambda d: hm.digest(con, d), push=lambda c, t: sent.append(t) or True) and len(sent) == 1
    assert not dd.deliver("hm", lambda d: hm.digest(con, d), push=lambda c, t: sent.append(t) or True) and len(sent) == 1
    dd.set_on("hm", False)
    con.execute("UPDATE claim SET at='2027-01-01T00:00+09:00'")
    assert not dd.deliver("hm", lambda d: hm.digest(con, d), push=lambda c, t: sent.append(t) or True) and len(sent) == 1 and dd.load_state()["hm"].startswith("2027")


def test_check_says_why(con, monkeypatch, capsys):
    monkeypatch.setattr(hm, "CLAIMS", CLAIMS[:1])
    hm.verify(con, now=NOW, get=lambda u: "엉뚱한 글" + PAD, until=9e12)
    assert hm.check() == 1
    o = capsys.readouterr().out
    assert "어긋남 1" in o and CLAIMS[0].url in o


def test_the_page_draws_every_view(con, tmp_path):
    x = {**X, "part": "new", "newpart": "인공 피부", "newwhy": "손과 몸을 덮어 충격과 온도를 느끼게 한다."}
    hm.scan(con, now=NOW, ask=lambda p, **k: (json.dumps([x]), "", ""), get=lambda u: Q + PAD)
    hm.pull_dart(con, now=NOW, items=[doc("20261220000001", code="101170"), doc("20261224000009", code="101170", rn="단일판매ㆍ공급계약해지")])
    h = page.render(hm.payload(NOW))
    assert "</script><script>" in h and h.count("<script id='data'") == 1
    if not shutil.which("node"):
        pytest.skip("node 없음")
    data = re.search(r"<script id='data' type='application/json'>(.*?)</script>", h, re.S)[1]
    (tmp_path / "t.js").write_text("""
var L={},E={},doc={getElementById:function(){return {textContent:%s}},addEventListener:function(k,f){L[k]=f},querySelector:function(s){return E[s]||(E[s]={innerHTML:'',value:'',addEventListener:function(k,f){L[s+k]=f}})}};
var document=doc,window={addEventListener:function(){},scrollTo:function(){}},location={hash:''};
%s
function hit(a,v){L.click({target:{closest:function(){return {tagName:'BUTTON',hasAttribute:function(x){return x===a},getAttribute:function(x){return x==='data-v'?v:v}}}}});return E['#main'].innerHTML}
var o={home:E['#main'].innerHTML,skin:hit('data-p','new:인공 피부'),act:hit('data-p','act'),co:hit('data-t','co'),news:hit('data-t','new')};
location.hash='#c=SHA0.DE';route();o.one=E['#main'].innerHTML;location.hash='#c=TKR';route();o.none=E['#main'].innerHTML;location.hash='#c=101170.KQ';route();o.gone=E['#main'].innerHTML;
console.log(JSON.stringify(o));""" % (json.dumps(data), page.JS), encoding="utf-8")
    r = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["home"].count("<g class=\"h") == len(PARTS) and "관절 구동기" in o["home"]
    assert o["act"].index("로보티즈") < o["act"].index("삼현") < o["act"].index("현대모비스") < o["act"].index("하이젠알앤엠")     # 단계 순
    assert f"{len(COS)}곳" in o["co"] and f"근거 {len(CLAIMS) + 3}건" in o["news"]
    assert "인공 피부" in o["home"] and "삼현" in o["skin"] and "충격과 온도" in o["skin"]
    assert 'class="off"' in o["gone"] and "해지 공시가 나왔습니다" in o["gone"] and "DART 공시" in o["gone"]
    assert o["one"].count('class="cl"') == 3 and "확인된 근거가 없습니다" in o["none"]
