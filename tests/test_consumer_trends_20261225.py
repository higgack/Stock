"""🌍 글로벌 소비 트렌드 — UN 수입 통계 수집·판정, 새 후보 거르기, 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import consumer_growth as cg
from bot import consumer_growth_page as page
from bot import consumer_trends as ct
from bot import trend_catalog as cat

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=ct.KST)
A, B, C = 842, 276, 392                       # 미국 · 독일 · 일본


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(cg, "db_path", lambda: tmp_path / "c.db")
    monkeypatch.setattr(ct, "PRODUCTS", tuple(cat.BY_HS[h] for h in ("090210", "090220", "330300", "950440")))
    return tmp_path


class UN:
    """값 = f(품목, 달, 나라) → (전체, 무게, 한국산)."""

    def __init__(self, f, ends=None):
        self.f, self.ends, self.asked, self.stamp = f, ends or {A: "2026-10", B: "2026-10", C: "2026-10"}, [], "r1"

    def released(self, ym):
        return {c: self.stamp for c, e in self.ends.items() if ym <= e}

    def rows(self, ym, hs, ccs):
        self.asked.append((ym, tuple(hs), tuple(ccs)))
        out = []
        for h in hs:
            for c in ccs:
                u, kg, kr = self.f(h, ym, c)
                out += [{"cmdCode": h, "reporterCode": c, "partnerCode": 0, "primaryValue": u, "netWgt": kg}, {"cmdCode": h, "reporterCode": c, "partnerCode": 410, "primaryValue": kr, "netWgt": None}]
        return out


def grow(h, ym, c):
    """녹차 +50%(물량 그대로), 향수 0%, 카드 −40%. 나머지 품목 0%."""
    new = ym >= "2026-01"
    g = {"090220": 1.5, "090210": 1.5, "950440": .6}.get(h, 1.0) if new else 1.0
    return 10e6 * g, 1e6, 2e6 * g if h == "330300" and not new else 1e6 * g


def pull(src, now=NOW):
    con = ct.connect()
    n = ct.pull(con, src, now=now, until=9e12)
    con.close()
    return n


def board():
    con = ct.connect()
    b = ct.Board(con)
    con.close()
    return b


# ── 목록 ─────────────────────────────────────────────────────────────
def test_the_catalogue_is_complete():
    assert len(cat.TRENDS) >= 50 and len(cat.PRODUCTS) > 150 and len(cat.BY_HS) == len(cat.PRODUCTS) and len(cat.BY_KEY) == len(cat.TRENDS)
    for t in cat.TRENDS:
        assert t.trait and t.risk and len(t.cos) >= 2 and all(h in cat.BY_HS for h in t.hs), t.key
        assert (t.fit in "=~" and t.fit) if t.hs else t.fit == "", t.key
        for n, tk, d in t.cos:
            assert re.fullmatch(r"[A-Z0-9&-]{1,10}(\.[A-Z]{1,3})?", tk) and d and len(n) <= 12 and "대신" not in n, (t.key, n)
    assert all(re.fullmatch(r"\d{6}", p.hs) and p.name for p in cat.PRODUCTS)


# ── 수집 ─────────────────────────────────────────────────────────────
def test_each_month_is_followed_by_the_year_before():
    o = ct.order(NOW)
    assert o[:4] == ["2026-11", "2025-11", "2026-10", "2025-10"] and len(o) == len(set(o)) and min(o) == ct.FIRST_YM


def test_months_are_read_once_and_revisions_again(db):
    s = UN(grow)
    assert pull(s) > 10
    s.asked.clear()
    assert pull(s) == 0 and not s.asked
    s.stamp = "r2"                                                    # 고쳐 냈다 → 최근 달만 다시
    pull(s)
    ms = {x[0] for x in s.asked}
    assert min(ms) == "2026-04" and max(ms) == "2026-10"


def test_a_late_country_is_added_without_asking_the_others(db):
    s = UN(grow, {A: "2026-10", B: "2026-09"})
    pull(s)
    s.asked.clear()
    s.ends[B] = "2026-10"
    pull(s)
    assert [(x[0], x[2]) for x in s.asked] == [("2026-10", (B,))]


def test_a_full_answer_is_split():
    seen = []

    class X(ct.Comtrade):
        def __init__(self):
            pass

        def _get(self, path, params):
            seen.append(params["reporterCode"])
            return [{}] * (500 if "," in params["reporterCode"] else 7)
    assert len(X().rows("2026-09", ["090210"], [A, B, C])) == 21 and seen[0].count(",") == 2


def test_the_source_error_and_limit_are_told_apart(monkeypatch):
    s = ct.Comtrade()
    monkeypatch.setattr(ct.time, "sleep", lambda *_: None)

    class R:
        status_code = 200

        def json(self):
            return {"error": "Maximum number of periods for preview is 1"}
    n = []
    s.s.get = lambda *a, **k: n.append(1) or R
    R.json = staticmethod(lambda: {"error": "Maximum number of periods for preview is 1"})
    with pytest.raises(RuntimeError) as e:
        s._get("x", {})
    assert "Maximum" in str(e.value) and not isinstance(e.value, cg.Blocked) and len(n) == 1
    R.status_code = 429
    with pytest.raises(cg.Blocked):
        s._get("x", {})
    assert len(n) == 4
    R.status_code = 404                                               # 다시 물어도 같은 답이면 한 번만
    with pytest.raises(cg.Blocked):
        s._get("x", {})
    assert len(n) == 5


# ── 판정 ─────────────────────────────────────────────────────────────
def test_growth_volume_breadth_and_korean_share(db):
    pull(UN(grow))
    b = board()
    m = b.measure(["090220"])
    assert b.end == "2026-10" and b.cs == {A, B, C}
    assert (m["g"], m["kg"], m["up"], m["of"], m["turn"], m["v"]) == (50.0, 0.0, 3, 3, 0.0, 135e6)
    p = b.measure(["330300"])
    assert (p["g"], p["kr"], p["krp"], p["krg"]) == (0.0, 10.0, 20.0, -50.0)
    assert b.base["g"] == 15.0 and [ct.verdict(b.measure([h]), 15.0) for h in ("090220", "330300", "950440")] == ["hot", "flat", "down"]
    assert len(m["ser"]) == len([x for x in ct.order(NOW) if x <= "2026-10"])


def test_korean_trends_are_judged_by_korean_goods(db, monkeypatch):
    """스킨케어 전체는 제자리인데 한국산만 두 배 — K뷰티를 '제자리' 로 적으면 안 된다."""
    f = lambda h, ym, c: (10e6, 1e6, 3e6 if ym >= "2026-01" else 1.5e6)                                    # noqa: E731
    pull(UN(f))
    b = board()
    a, k = b.measure(["330300"]), b.measure(["330300"], True)
    assert (a["g"], a["own"]) == (0.0, False) and (k["g"], k["own"], k["up"], k["kr"], k["krp"], k["kg"]) == (100.0, True, 3, 30.0, 15.0, None)
    assert ct.verdict(k, 0.0) == "hot" and k["ser"][-1][1] == 9.0 and cat.KOREAN <= set(cat.BY_KEY)


def test_a_country_that_has_not_reported_is_left_out_of_both_years(db):
    f = lambda h, ym, c: (10e6 if c != C else 5e6, 1e6, 0)                                      # noqa: E731
    pull(UN(f, {A: "2026-10", B: "2026-10", C: "2026-09"}))
    b = board()
    assert b.end == "2026-10" and b.cs == {A, B} and b.measure(["090220"])["g"] == 0.0


def test_a_year_ago_gap_drops_the_country(db):
    s = UN(lambda h, ym, c: (10e6 if c != C else 5e6, 1e6, 0))
    real = s.released
    s.released = lambda ym: {c: r for c, r in real(ym).items() if not (c == C and ym == "2025-09")}
    pull(s)
    b = board()
    assert b.end == "2026-10" and b.cs == {A, B}


def test_the_turn_compares_with_the_three_months_before(db):
    f = lambda h, ym, c: (10e6 * (1.6 if ym >= "2026-08" else 1.2 if ym >= "2026-05" else 1), None, 0)      # noqa: E731
    pull(UN(f))
    m = board().measure(["090220"])
    assert (m["g"], m["turn"], m["kg"]) == (60.0, 40.0, None)


def test_volume_needs_every_month_of_the_pair(db):
    """한 해만 무게를 적은 나라를 넣으면 물량이 갑자기 는 것처럼 보인다."""
    f = lambda h, ym, c: (10e6, None if c == C and ym < "2026-01" else 1e6, 0)                             # noqa: E731
    pull(UN(f))
    assert board().measure(["090220"])["kg"] == 0.0


def test_too_few_countries_move_the_base_month_back(db):
    pull(UN(grow, {A: "2026-10", B: "2026-08", C: "2026-08"}))
    assert board().end == "2026-08"


def test_a_half_read_month_is_not_counted_as_zero(db):
    s = UN(grow)
    con = ct.connect()
    ct.pull(con, s, now=NOW, until=9e12)
    con.execute("DELETE FROM done WHERE ym='2026-10' AND part='950440'")
    con.execute("DELETE FROM imp WHERE ym='2026-10' AND hs='950440'")
    con.commit()
    con.close()
    assert board().end == "2026-09"


@pytest.mark.parametrize("g,up,want", [(30, 7, "hot"), (30, 3, "up"), (9, 9, "up"), (5, 5, "flat"), (-1, 5, "flat"), (-6, 2, "down")])
def test_the_verdict_is_measured_against_the_average(g, up, want):
    assert ct.verdict({"g": g, "up": up, "of": 10}, 4) == want
    assert ct.verdict({"g": 3, "up": 9, "of": 10}, 12) == "flat" and ct.verdict(None, 4) == "" and ct.verdict({"g": g, "up": up, "of": 10, "kg": -5}, 4) == ("price" if want in ("hot", "up") else want) and ct.verdict({"g": 30, "up": 9, "of": 10}, 25) == "up"


# ── 한국 ─────────────────────────────────────────────────────────────
def test_most_trends_have_a_korean_and_a_us_company():
    kr = [t.name for t in cat.TRENDS if not any(ct.market(c[1]) == 0 for c in t.cos)]
    us = [t.name for t in cat.TRENDS if not any(ct.market(c[1]) == 1 for c in t.cos)]
    assert len(kr) <= 12 and len(us) <= 8, (kr, us)


def test_korean_exports_are_attached_by_product(db, tmp_path, monkeypatch):
    from trade import export_flow as ef
    p = tmp_path / "x.db"
    monkeypatch.setattr(ef, "db_path", lambda: p)
    con = ef.connect(p)
    with con:
        for ym in [cg.back("2026-11", i) for i in range(20)]:
            g = 1.3 if ym >= "2026-09" else 1.1 if ym >= "2026-06" else 1
            con.executemany("INSERT INTO item VALUES(?,?,?,?)", [("1902301010", ym, int(1e8 * g), 1), ("8542321010", ym, 10 ** 10, 1)])
    con.close()
    t = {t["k"]: t for t in ct.payload()["tr"]}
    assert t["kramen"]["kx"] == {"end": "2026-11", "v": 390000000, "g": 30.0, "turn": 20.0, "n": ["라면"]} and t["matcha"]["kx"] is None
    assert [ct.market(c[1]) for c in t["kbeauty"]["cos"]] == sorted(ct.market(c[1]) for c in t["kbeauty"]["cos"])
    p.write_bytes(b"broken" * 500)
    assert ct.payload()["tr"][0]["kx"] is None


# ── 새 후보 ──────────────────────────────────────────────────────────
GOOD = {"name": "버섯 커피", "trait": "카페인을 줄인다.", "risk": "효능 논란.", "hs": ["210112", "bad"], "cos": [["네슬레", "NESN.SW", "커피"], ["이상", "not a ticker", "x"]],
        "url": ["https://www.a.com/x", "https://b.org/y"]}


def test_only_backed_candidates_survive():
    bad = [dict(GOOD, name="하나", url=["https://www.a.com/x", "https://a.com/z"]), dict(GOOD, name="둘", cos=[]), dict(GOOD, name="말차"), dict(GOOD, name="셋", trait=""),
           dict(GOOD, name="넷", url=["javascript:alert(1)", "http://a.com/x"]), "글자"]
    got = ct.parse_scan("여기 있습니다\n" + json.dumps([GOOD] + bad, ensure_ascii=False) + "\n끝")
    assert [x["name"] for x in got] == ["버섯 커피"] and got[0]["hs"] == ["210112"] and [c[1] for c in got[0]["cos"]] == ["NESN.SW"]
    with pytest.raises(ValueError):
        ct.parse_scan("없습니다")


def test_the_weekly_search_runs_once_a_week_and_only_on_the_subscription(db):
    asked = []

    def ask(p, **k):
        asked.append((p, k))
        return json.dumps([GOOD], ensure_ascii=False), "", "sonnet"
    s = UN(grow)
    ct.sync(out=lambda *_: None, src=s, now=NOW, ask=ask, wiki_get=_wiki({}))
    ct.sync(out=lambda *_: None, src=s, now=NOW + timedelta(hours=6), ask=ask, wiki_get=_wiki({}))
    assert len(asked) == 1 and asked[0][1]["search"] and "말차" in asked[0][0]
    c = ct.payload()["cand"][0]
    assert c["n"] == "버섯 커피" and "210112" in {h for x in s.asked for h in x[1]} and c["m"]          # 후보 품목도 통계를 받아 붙인다
    ct.sync(out=lambda *_: None, src=s, now=NOW + timedelta(days=7), ask=lambda *a, **k: ("", "한도", ""), wiki_get=_wiki({}))
    assert "한도" in ct.payload()["why"]["scan"] and ct.payload()["cand"]
    ct.sync(out=lambda *_: None, src=s, now=NOW + timedelta(days=7, hours=6), ask=ask, wiki_get=_wiki({}))
    assert len(asked) == 2                                        # 아침에 막혔으면 같은 날 13:30 실행이 다시 묻는다
    ct.sync(out=lambda *_: None, src=s, now=NOW + timedelta(days=14), ask=ask, wiki_get=_wiki({}), find=False)
    assert len(asked) == 2                                        # 매일 받는 실행은 AI 를 부르지 않는다
    n = len(s.asked)
    ct.discover(out=lambda *_: None, now=NOW + timedelta(days=14), ask=ask)
    assert len(asked) == 3 and len(s.asked) == n                  # 금요일 실행은 AI 만 부른다
    src = open("bot/consumer_trends.py", encoding="utf-8").read()
    assert "genai" not in src and "gemini" not in src.lower()


# ── 관심 ─────────────────────────────────────────────────────────────
def _wiki(views, code=200):
    from urllib.parse import unquote

    def get(url, headers=None, timeout=0):
        t = unquote(url.split("/user/")[1].split("/")[0]).replace("_", " ")

        class R:
            status_code = code if t in views or code != 200 else 404

            @staticmethod
            def json():
                return {"items": [{"timestamp": m.replace("-", "") + "0100", "views": v} for m, v in views[t].items()]}
        return R
    return get


def test_interest_is_a_side_signal(db):
    ms = [cg.back("2026-11", i) for i in range(15)]
    ct.sync(out=lambda *_: None, src=UN(grow), now=NOW, ask=lambda *a, **k: ("[]", "", ""), wiki_get=_wiki({"Matcha": {m: 200 if m >= "2026-01" else 100 for m in ms}}))
    d = ct.payload()
    t = next(t for t in d["tr"] if t["k"] == "matcha")
    assert t["w"] == 100.0 and t["wym"] == "2026-11" and "제목을 못 찾은" in d["why"]["wiki"]
    ct.sync(out=lambda *_: None, src=UN(grow), now=NOW, ask=lambda *a, **k: ("[]", "", ""), wiki_get=_wiki({}, 429))
    d2 = ct.payload()
    assert "위키백과가 요청을 제한함" in d2["why"]["wiki"] and "55개 중 1개" in d2["why"]["wiki"] and next(t for t in d2["tr"] if t["k"] == "matcha")["s"] == t["s"] == "hot"


def test_wikipedia_is_waited_for_as_it_asks(db):
    """429 의 Retry-After 를 지키고, 기다린 합이 상한을 넘으면 멈췄다가 다음 실행이 남은 것부터 잇는다."""
    ok, asked, slept = _wiki({t.wiki: {"2026-11": 5} for t in ct.TRENDS if t.wiki}), [], []

    class Busy:
        status_code, headers = 429, {"retry-after": "4"}

    def twice(url, **k):
        asked.append(url)
        return Busy if len(asked) % 2 else ok(url)
    con = ct.connect()
    assert ct.pull_wiki(con, now=NOW, get=twice, sleep=slept.append) == ""
    n = sum(bool(t.wiki) for t in ct.TRENDS)
    assert con.execute("SELECT COUNT(DISTINCT title) FROM wiki").fetchone()[0] == n and slept.count(4) == n and slept.count(ct.WIKI_PACE) == n
    con.execute("DELETE FROM wiki")
    got = []

    def dries_up(url, **k):
        got.append(url)
        return ok(url) if len(got) <= 3 else Busy
    slept.clear()
    assert f"{n}개 중 3개" in ct.pull_wiki(con, now=NOW, get=dries_up, sleep=slept.append) and sum(x for x in slept if x == 4) <= ct.WIKI_WAIT
    got.clear()
    ct.pull_wiki(con, now=NOW, get=lambda u, **k: got.append(u) or ok(u), sleep=lambda _s: None)
    assert len(got) == n - 3
    con.close()


def test_a_blocked_source_keeps_what_was_read(db):
    pull(UN(grow))

    class Dead(UN):
        def released(self, ym):
            raise cg.Blocked("UN 무역통계가 답하지 않습니다(HTTP 429)")
    ct.sync(out=lambda *_: None, src=Dead(grow), now=NOW, ask=lambda *a, **k: ("[]", "", ""), wiki_get=_wiki({}))
    d = ct.payload()
    assert d["end"] == "2026-10" and "429" in d["why"]["trade"]


def test_company_growth_is_joined_by_ticker(db):
    con = cg.connect()
    with con:
        con.execute("INSERT INTO co VALUES('US:SBUX','US','SBUX','SBUX','외식','','')")
        for m, v, ax in (("", 9e9, "all"), ("X", 3e9, "geo")):
            con.execute("INSERT INTO q VALUES('US:SBUX',?,?,'2026-09','2026-07-01','2026-09-30',?,?,'','a')", (ax, m, v, v / (1.1 if ax == "all" else 1.3)))
        con.execute("INSERT INTO lab VALUES('US:SBUX','X','중국')")
    con.close()
    pull(UN(grow))
    t = next(t for t in ct.payload()["tr"] if t["k"] == "matcha")
    x = next(c for c in t["cos"] if c[1] == "SBUX")[3]
    assert x["y"] == 10.0 and x["seg"] == ["중국", 30.0]


def test_check_and_tickers_speak(db):
    out = []
    assert ct.check(out.append) == 2
    pull(UN(grow))
    assert ct.check(out.append) == 0 and any("기준 2026-10" in x for x in out)
    out.clear()
    assert ct.tickers(out.append, px=lambda tk: tk != "MNST") == 1 and "몬스터 MNST" in out[0]


# ── 화면 ─────────────────────────────────────────────────────────────
@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_browser_draws_trends(db, tmp_path):
    ct.sync(out=lambda *_: None, src=UN(grow), now=NOW, ask=lambda *a, **k: (json.dumps([dict(GOOD, hs=[], trait="<img src=x>")], ensure_ascii=False), "", ""), wiki_get=_wiki({}))
    d = page.payload()
    html = page.render(d)
    js = html[html.rindex("<script>") + 8:html.rindex("</script>")]

    def run(hash_="", extra="", data=None):
        h = tmp_path / "h.js"
        h.write_text("""
const els={},L={};function el(s){return els[s]||(els[s]={innerHTML:'',value:'',hidden:true,textContent:'',addEventListener(t,f){L[s+t]=f}})}
el('data').textContent=%s;global.location={hash:%s};global.window={addEventListener(t,f){L[t]=f},scrollTo(){}};
global.document={getElementById:el,querySelector:el,addEventListener(t,f){L[t]=f}};
%s
%s
console.log(JSON.stringify({main:el('#main').innerHTML,hits:el('#hits').innerHTML,hash:location.hash}));
""" % (json.dumps(json.dumps(data or d)), json.dumps(hash_), js, extra), encoding="utf-8")
        p = subprocess.run(["node", str(h)], capture_output=True, text=True, timeout=30)
        assert p.returncode == 0, p.stderr[-800:]
        return json.loads(p.stdout)
    m = run()["main"]
    assert "26년 8~10월" in m and m.index("<span>말차</span>") < m.index("<span>향수</span>") and "+50.0%" in m and "3/3개국 증가" in m
    assert "새 후보" in m and "미확인" in m and "<img" not in m
    i = next(n for n, t in enumerate(d["T"]["tr"]) if t["k"] == "matcha")
    det = run(f"#t={i}")["main"]
    assert "이토엔" in det and 'href="lookup/2593.T"' in det and "넓은 품목" in det and "<rect" in det and "가장 많이 늘린 나라" in det
    cand = run("#t=c0")["main"]
    assert 'href="https://b.org/y"' in cand and "<img" not in cand and "미확인" in cand
    click = "L.click({target:{closest:()=>({tagName:'BUTTON',hasAttribute:k=>k===%r,getAttribute:k=>k===%r?%r:%r})}});"
    pr = run(extra=click % ("data-t", "data-t", "pr", ""))["main"]
    assert "한국산 비중" in pr and pr.index("녹차(") < pr.index("향수") < pr.index("트레이딩 카드")
    dn = run(extra=click % ("data-f", "data-f", "s", "down"))["main"]
    assert "<span>트레이딩 카드</span>" in dn and "<span>말차</span>" not in dn and "새 후보" not in dn
    assert run(extra=click % ("data-tr", "data-tr", str(i), ""))["hash"] == f"t={i}"
    assert "말차" in run(extra="el('#q').value='이토엔';L['#qinput'].call(el('#q'));")["hits"]
    empty = dict(d, T=dict(d["T"], end="", base=None, pr=[], cand=[], tr=[dict(t, m=None, s="") for t in d["T"]["tr"]], why={"trade": "막힘"}))
    e = run(data=empty)["main"]
    assert "처음 받는 중" in e and "⚠️ 막힘" in e and "말차" in e
    used = {c for x in re.findall(r"class=[\"']([^\"']+)", html[html.index("<body>"):html.index("<script id=")] + m + det + cand + pr) for c in x.split()}
    css = html[:html.index("</style>")]
    assert not [c for c in used if f".{c}" not in css]


def test_a_broken_trend_side_does_not_take_the_page_down(db, monkeypatch):
    monkeypatch.setattr(ct, "payload", lambda: 1 / 0)
    assert "트렌드 계산 오류(ZeroDivisionError)" in page.render(page.payload())
