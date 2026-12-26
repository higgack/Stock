"""🔔 조건 알림 — 한 문장 조건 · 울림/재무장 · 자동 요약 · 화면. 네트워크 0."""
from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timedelta

import pytest

from bot import alerts_page as page
from bot import data_digest as dd
from bot import tw_revenue as tr
from bot import watch_data as wd
from bot import watchlist as wl
from bot.tw_supply import STAGES
from trade import export_flow as ef
from trade.export_catalog import ITEMS

NOW = datetime(2027, 1, 10, 21, 0, tzinfo=wd.KST)


@pytest.fixture
def box(tmp_path, monkeypatch):
    """감시 파일 · 두 DB · 요약 상태를 임시로, 보낸 글은 목록으로."""
    sent = []
    monkeypatch.setattr(wl, "WATCHLIST_PATH", tmp_path / "w" / "watchlist.json")
    monkeypatch.setattr(wl, "ALERTS_PATH", tmp_path / "w" / "alerts.jsonl")
    monkeypatch.setattr(dd, "STATE", tmp_path / "w" / "digest.json")
    monkeypatch.setattr(tr, "db_path", lambda: tmp_path / "tw.db")
    monkeypatch.setattr(ef, "db_path", lambda: tmp_path / "ex.db")
    monkeypatch.setattr(dd, "chat", lambda: "77")
    monkeypatch.setattr("bot.dashboard.regenerate_watchlist_index", lambda: None)
    monkeypatch.setattr("bot.dashboard.resolve_name_to_ticker", lambda q: {"SK하이닉스": "000660.KS", "삼성전자": "005930.KS"}.get(q))
    monkeypatch.setattr(wl, "_push", lambda to, text: sent.append((str(to), text)) or True)
    return sent


# ── 알아듣기 ─────────────────────────────────────────────────────────
@pytest.mark.parametrize("say, metric, key, op, value", [
    ("SK하이닉스 영업이익률 70% 아래", "opm", "000660.KS", "<", 70),
    ("SK하이닉스 영업이익률이 70% 아래로 내려가면 알려줘", "opm", "000660.KS", "<", 70),
    ("D램 수출 증가율 100% 아래", "ex", "8542321010", "<", 100),
    ("서버 조립 월매출 증가율 10% 이하", "tw", "s:server", "<", 10),
    ("대만 파운드리 매출 -5% 미만", "tw", "s:fab", "<", -5),
    ("2330 월매출 증가율 10% 넘으면", "tw", "c:2330", ">", 10),
    ("삼성전자 주가 10만원 위", "price", "005930.KS", ">", 100000),
    ("NVDA 예상 PER 25배 아래", "fper", "NVDA", "<", 25),
    ("환율이 1,500원을 넘으면", "macro", "usdkrw", ">", 1500),
    ("금 4000 위", "macro", "gold", ">", 4000),
])
def test_a_sentence_becomes_a_condition(box, say, metric, key, op, value):
    c = wd.parse(say)
    assert (c["kind"], c["metric"], c["key"], c["op"], c["value"]) == ("level", metric, key, op, value)


def test_a_streak_sentence(box):
    c = wd.parse("서버·PC 조립 월매출 2개월 연속 감소")
    assert (c["kind"], c["key"], c["op"], c["value"]) == ("streak", "s:server", "<", 2) and c["text"].endswith("2개월 연속 감소")
    assert wd.parse("D램 수출 3개월 연속 늘면")["op"] == ">"


@pytest.mark.parametrize("say, why", [("변압기 수출 10% 아래", "여럿"), ("삼성전자 10% 위", "무엇이"), ("없는품목 수출 5% 아래", "못 찾"), ("아무말", "알아듣지"),
                                      ("모르는회사 주가 5 위", "종목을 찾지"), ("D램 수출 1개월 연속 감소", "2~24")])
def test_what_it_cannot_understand_is_said_not_guessed(box, say, why):
    with pytest.raises(wd.Unknown, match=why):
        wd.parse(say)


# ── 값 읽기 ──────────────────────────────────────────────────────────
def _tw(growth: dict[str, float], months=30, last="2026-12", stage="server", at="2027-01-10T20:00+09:00", skip=(), base=lambda i: 1_000_000):
    """단계 회사들의 월매출 — growth 는 {달: 전년비%}(없으면 +10)."""
    con = tr.connect()
    codes = next(s.codes for s in STAGES if s.key == stage)
    with con:
        for i, c in enumerate(codes):
            con.execute("INSERT OR REPLACE INTO co VALUES(?,?,?,?,?)", (c, c, f"EN{c}", "L", ""))
            for k in range(months, -1, -1):
                m = tr.add_months(last, -k)
                g, py = growth.get(m, 10), tr.add_months(m, -12)
                old = con.execute("SELECT v FROM rev WHERE code=? AND ym=?", (c, py)).fetchone()
                if m == last and c in skip:
                    continue
                con.execute("INSERT OR REPLACE INTO rev VALUES(?,?,?,'o')", (c, m, int((old[0] if old else base(i)) * (1 + g / 100) if old else base(i))))
                con.execute("INSERT OR IGNORE INTO seen VALUES(?,?,?)", (c, m, at if m == last else ""))
    con.close()
    return codes


def test_a_stage_is_judged_only_when_the_month_is_mostly_in(box):
    _tw({"2026-12": -20, "2026-11": -10})
    lvl, stk = wd.parse("서버·PC 조립 월매출 증가율 0% 아래"), wd.parse("서버·PC 조립 월매출 2개월 연속 감소")
    v, ym = wd.current(lvl)
    assert ym == "2026-12" and v == pytest.approx(-20, abs=.2) and wd.current(stk) == (-2.0, "2026-12") and wd.met(stk, -2.0)
    con = tr.connect()
    with con:
        con.execute("DELETE FROM rev WHERE ym='2026-12' AND code IN ('2317','2382','3231','6669')")
    con.close()
    assert wd.current(lvl)[1] == "2026-11" and wd.current(stk)[0] == -1.0


def test_macro_reads_the_card_the_main_page_shows(box, tmp_path, monkeypatch):
    import os
    from bot import macro_snapshot as ms
    monkeypatch.setattr(ms, "_CACHE_DIR", tmp_path)
    c = wd.parse("환율 1500 위")
    with pytest.raises(wd.NoValue):
        wd.current(c)
    f = tmp_path / "snapshot.json"
    f.write_text(json.dumps({"domestic": [{"key": "usdkrw", "value": 1512.3, "asof": "12.25"}], "global": []}))
    assert wd.current(c) == (1512.3, "12.25")
    os.utime(f, (1, 1))
    with pytest.raises(wd.NoValue, match="시간 전"):
        wd.current(c)


def test_operating_margin_uses_the_latest_quarter_and_is_not_asked_every_half_hour(box, monkeypatch):
    calls = []
    monkeypatch.setattr("bot.dart_client.get_dart", lambda: object())
    monkeypatch.setattr("bot.dart_client.dart_ready", lambda d: True)
    monkeypatch.setattr("bot.dart_quarterly.get_quarterly_series", lambda d, t, n=6: calls.append(t) or [
        {"label": "26.2Q", "ratios": {"영업이익률": 79.7}}, {"label": "26.3Q", "ratios": {"영업이익률": 68.24}}])
    w = {"data": wd.parse("SK하이닉스 영업이익률 70% 아래")}
    w["state"] = wd.check(w, NOW)
    assert (w["state"]["v"], w["state"]["asof"]) == (68.2, "26.3Q") and w["state"]["fired"]
    wd.check(w, NOW + timedelta(hours=1))
    assert calls == ["000660.KS"]
    wd.check(w, NOW + timedelta(hours=13))
    assert len(calls) == 2


# ── 울림 ─────────────────────────────────────────────────────────────
def _values(monkeypatch, vals):
    it = iter(vals)

    def cur(c):
        v = next(it)
        if v is None:
            raise wd.NoValue("시세를 받지 못했습니다")
        return float(v), "지금"
    monkeypatch.setattr(wd, "current", cur)


def test_it_rings_once_on_touch_and_again_after_leaving(box, monkeypatch):
    _values(monkeypatch, [110, 105, 99, 98, 100.5, 99, 102, 99])
    wl.add_sentence("NVDA 주가 100 아래", 5)
    n = []
    for _ in range(7):
        wl.check_all()
        n.append(len(box))
    assert n == [0, 1, 1, 1, 1, 1, 2]                               # 100.5 는 1% 안이라 재무장하지 않는다
    assert box[0][0] == "5" and "등록 때 110" in box[0][1] and "/NVDA" in box[0][1]
    assert len(wl.load_alerts()) == 2


def test_already_inside_says_so_and_does_not_ring(box, monkeypatch):
    _values(monkeypatch, [90, 91])
    w = wl.add_sentence("NVDA 주가 100 아래", 5)
    assert "이미 조건 안" in wd.added_text(w)
    wl.check_all()
    assert box == []


def test_a_missing_value_is_not_a_change(box, monkeypatch):
    _values(monkeypatch, [90, None, 90])
    wl.add_sentence("NVDA 주가 100 아래", 5)
    wl.check_all()
    st = wl.all_watches()[0]["state"]
    assert st["why"] == "시세를 받지 못했습니다" and st["v"] == 90 and st["fired"]
    wl.check_all()
    assert box == [] and wl.all_watches()[0]["state"]["why"] == ""


def test_an_undelivered_alert_is_tried_again(box, monkeypatch):
    _values(monkeypatch, [110, 99, 99])
    wl.add_sentence("NVDA 주가 100 아래", 5)
    ok = wl._push
    monkeypatch.setattr(wl, "_push", lambda *a: False)
    wl.check_all()
    assert not wl.all_watches()[0]["state"]["fired"] and wl.load_alerts() == []
    monkeypatch.setattr(wl, "_push", ok)
    wl.check_all()
    assert len(box) == 1


def test_symbol_alerts_also_wait_for_delivery(box, monkeypatch):
    monkeypatch.setattr(wl, "evaluate", lambda t, c: {"rsi<30": (True, "RSI 25")})
    wl.add_watch("NVDA", 5, ["rsi<30"])
    ok = wl._push
    monkeypatch.setattr(wl, "_push", lambda *a: False)
    assert wl.check_all() == 0 and wl.all_watches()[0]["fired"] == {}
    monkeypatch.setattr(wl, "_push", ok)
    assert wl.check_all() == 1 and wl.check_all() == 0


def test_a_change_made_while_checking_survives(box, monkeypatch):
    """검사는 몇 분 걸린다 — 그 사이 지운 것을 되살리거나 새로 건 것을 지우면 안 된다."""
    monkeypatch.setattr(wd, "current", lambda c: (110.0, "지금"))
    a = wl.add_sentence("NVDA 주가 100 아래", 5)
    wl.add_watch("AAPL", 5, ["rsi<30"])

    def slow(t, c):
        wl.remove_watch(5, a["id"])
        wl.add_sentence("MSFT 주가 100 아래", 5)
        return {"rsi<30": (False, "")}
    monkeypatch.setattr(wl, "evaluate", slow)
    wl.check_all()
    assert sorted(w["conditions"][0] for w in wl.all_watches()) == ["MSFT 주가 100 아래", "rsi<30"]


def test_a_broken_file_is_not_replaced_by_an_empty_list(box, monkeypatch):
    monkeypatch.setattr(wd, "current", lambda c: (1.0, "지금"))
    wl.WATCHLIST_PATH.parent.mkdir(parents=True)
    wl.WATCHLIST_PATH.write_text("[{broken")
    with pytest.raises(ValueError):
        wl.add_sentence("NVDA 주가 100 아래", 5)
    assert wl.WATCHLIST_PATH.read_text() == "[{broken"


def test_the_command_takes_both_forms(box, monkeypatch):
    monkeypatch.setattr(wd, "current", lambda c: (110.0, "지금"))
    assert "NVDA" in wl.register(["nvda", "rsi<30", "junk"], 5) and "<code>rsi&lt;30</code>" in wl.register(["NVDA", "rsi<30"], 5)
    assert "감시를 시작했습니다" in wl.register("NVDA 주가 100 아래".split(), 5)
    with pytest.raises(ValueError, match="이미 감시 중"):
        wl.register("NVDA 주가 100 아래".split(), 5)
    out = wl.lines(wl.list_watches(5))
    assert "지금 110" in out and "rsi&lt;30" in out and wl.remove_watch(5, "") == 0
    src = open("bot/telegram_bot.py", encoding="utf-8").read()
    assert src.count("asyncio.to_thread(register") == 2


# ── 자동 요약 ────────────────────────────────────────────────────────
def test_first_run_only_marks_and_new_announcements_are_sent_once(box):
    _tw({}, last="2026-11")
    assert dd.run(now=NOW, watches=[], own={}) == [] and box == []
    _tw({"2026-12": 30}, months=36)
    assert dd.run(now=NOW, watches=[], own={}) == ["tw"]
    text = box[0][1]
    assert box[0][0] == "77" and "폭스콘(훙하이)</b> 12월" in text and "전년비 +30.0%" in text and "이후 최고" in text
    assert "2356" not in text and "인벤텍" not in text                      # 고른 회사만
    assert dd.run(now=NOW, watches=[], own={}) == []


def test_an_undelivered_digest_is_sent_next_time(box):
    _tw({}, last="2026-11")
    dd.run(now=NOW, watches=[], own={})
    _tw({"2026-12": 30}, months=36)
    assert dd.run(now=NOW, watches=[], own={}, push=lambda *a: False) == []
    assert dd.run(now=NOW, watches=[], own={}) == ["tw"]


def test_favorites_and_conditions_widen_the_company_list(box):
    got = dd.tw_codes({"2356.TW": "", "AAPL": ""}, [{"data": {"metric": "tw", "key": "c:2324"}}, {"data": {"metric": "tw", "key": "s:fab"}}])
    assert got[:2] == ["2356", "2324"] and "2330" in got and "AAPL" not in got


def test_old_announcements_and_switched_off_digests_stay_quiet(box):
    _tw({}, last="2026-11")
    dd.run(now=NOW, watches=[], own={})
    dd.set_on("tw", False)
    _tw({"2026-12": 30}, months=36)
    assert dd.run(now=NOW, watches=[], own={}) == [] and dd.load_state()["tw"]["2317"] == "2026-12"      # 꺼도 기준점은 따라간다
    dd.set_on("tw", True)
    assert dd.run(now=NOW, watches=[], own={}) == []
    st = dd.load_state()
    st["tw"]["2317"] = "2026-11"
    dd.save_state(st)
    assert dd.run(now=NOW + timedelta(days=9), watches=[], own={}) == []


def test_stage_turns_come_once_after_the_month_is_in(box):
    for s in STAGES:
        _tw({}, last="2026-11", stage=s.key)
    dd.run(now=NOW, watches=[], own={})
    for n, s in enumerate(STAGES):
        _tw({"2026-12": -9 if s.key == "server" else -2 if s.key == "fab" else 40 if s.key == "cooling" else 12}, stage=s.key, at="", months=36)
        if n == 5:
            assert dd.run(now=NOW, watches=[], own={}) == []
    assert dd.run(now=NOW, watches=[], own={}) == ["stage"]
    t = box[0][1]
    assert re.search(r"빨라진 곳</b>\n• 냉각 전년비 \+10\.\d% → \+40", t) and re.search(r"꺾인 곳</b>\n• 서버·PC 조립 전년비 \+10\.\d% → -9", t) and "파운드리 전년비" in t and "팹리스" not in t      # 폭이 작아도 부호가 바뀌면 싣는다
    assert dd.run(now=NOW, watches=[], own={}) == []


def _exports(ym, special, n=None):
    con = ef.connect()
    with con:
        con.execute("INSERT OR REPLACE INTO meta VALUES('latest',?)", (ym,))
        for it in ITEMS[:n]:
            for k in range(40, -1, -1):
                m = ef.add_months(ym, -k)
                v = special.get((it.name, m), 50_000_000 if m < "2025-12" else 60_000_000)
                con.execute("INSERT OR REPLACE INTO item(hs, ym, usd, kg) VALUES(?,?,?,1)", (it.hs[0], m, v))
    con.close()


def test_export_digest_puts_my_companies_first(box):
    _exports("2026-10", {})
    assert dd.run(now=NOW, watches=[], own={}) == []
    sp = {("D램", "2026-11"): 200_000_000, ("라면", "2026-11"): 20_000_000, ("동박", "2026-11"): 90_000_000}
    _exports("2026-11", sp, n=50)
    assert dd.run(now=NOW, watches=[], own={"000660.KS": "SK하이닉스"}) == []       # 품목이 덜 찼다
    _exports("2026-11", sp)
    assert dd.run(now=NOW, watches=[], own={"000660.KS": "SK하이닉스"}) == ["ex"]
    t = box[0][1]
    top = t.index("보유·관심종목")
    assert top < t.index("• D램 2.00억$ · 전년비 +300.0%(전달 +20.0%)") < t.index("역대 최대") < t.index("동박") and t.count("• D램 2.00억$") == 1
    assert "• 라면" in t[t.index("꺾인 품목"):]
    assert dd.run(now=NOW, watches=[], own={}) == []


def test_no_chat_means_nothing_is_sent_or_marked(box, monkeypatch):
    monkeypatch.setattr(dd, "chat", lambda: "")
    _tw({})
    assert dd.run(now=NOW, watches=[], own={}) == [] and dd.load_state() == {}


# ── 화면·API ─────────────────────────────────────────────────────────
def test_the_api_adds_lists_and_removes(box, monkeypatch):
    monkeypatch.setattr(wd, "current", lambda c: (90.0, "지금"))
    d = page.api_post("/api/watch_add", {"text": "NVDA 주가 100 아래"})
    assert d["ok"] and "<" not in d["msg"] and "이미 조건 안" in d["msg"]
    wl.add_watch("AAPL", 9, ["rsi<30"])
    got = page.api_list()
    assert [r["text"] for r in got["rows"]] == ["NVDA 주가 100 아래", "AAPL rsi<30"] and got["rows"][0]["now"] == "90" and got["rows"][0]["hit"]
    assert all(page.api_post("/api/watch_del", {"id": r["id"]})["ok"] for r in got["rows"]) and not page.api_list()["rows"]
    assert not page.api_post("/api/watch_del", {"id": ""})["ok"]
    page.api_post("/api/watch_auto", {"kind": "ex", "on": False})
    assert [a["on"] for a in page.api_list()["auto"]] == [k != "ex" for k in dd.KINDS]
    with pytest.raises(ValueError):
        page.api_post("/api/watch_auto", {"kind": "x", "on": True})
    monkeypatch.setattr(dd, "chat", lambda: "")
    assert "/dart_alert on" in page.api_post("/api/watch_add", {"text": "NVDA 주가 100 아래"})["why"]


def test_one_alert_record_can_be_removed(box):
    for i in range(3):
        wl._log_alert("LRCX", 77, [f"h{i}"])
    with wl.ALERTS_PATH.open("a", encoding="utf-8") as f:
        f.write("{깨진 줄\n")
    got = page.api_list()
    assert [h["text"] for h in got["hist"]] == ["LRCX h2", "LRCX h1", "LRCX h0"] and got["hist_n"] == 3
    mid = got["hist"][1]["id"]
    assert page.api_post("/api/watch_hist_del", {"id": mid}) == {"ok": True}
    assert [h["text"] for h in page.api_list()["hist"]] == ["LRCX h2", "LRCX h0"]
    assert "{깨진 줄" in wl.ALERTS_PATH.read_text(encoding="utf-8")                                 # 못 읽은 줄은 그대로
    before = wl.ALERTS_PATH.read_bytes()
    assert "이미" in page.api_post("/api/watch_hist_del", {"id": mid})["why"] and not page.api_post("/api/watch_hist_del", {})["ok"]
    assert wl.ALERTS_PATH.read_bytes() == before


def test_a_record_added_while_one_is_removed_is_kept(box, monkeypatch):
    """지우는 동안 타이머가 덧붙인 줄이 사라지지 않는다 — 덧붙이기는 지우기가 끝날 때까지 기다린다."""
    import threading
    wl._log_alert("A", 1, ["x"])
    key, t, real = wl.alert_id(wl.load_alerts()[0]), [], wl.alert_id

    def slow(rec):
        if not t:
            t.append(threading.Thread(target=wl._log_alert, args=("B", 1, ["y"])))
            t[0].start()
            t[0].join(0.3)                                                                      # 잠금이 없으면 이 사이 덧붙고, 곧 옛 목록에 덮인다
        return real(rec)
    monkeypatch.setattr(wl, "alert_id", slow)
    assert wl.remove_alert(key) == 1
    t[0].join(5)
    assert [a["ticker"] for a in wl.load_alerts()] == ["B"]


def test_the_server_answers_with_the_reason(box):
    import io
    from bot.dashboard_server import DashboardHandler as H
    out = []

    class F:
        path = "/api/watch_add"
        _handle_watch = H._handle_watch

        def __init__(self, body):
            self.headers, self.rfile = {"Content-Length": str(len(body))}, io.BytesIO(body)

        def _reply_json(self, code, d):
            out.append((code, d))
    F(json.dumps({"text": "아무말"}).encode())._handle_watch("/api/watch_add")
    F(b"[1]")._handle_watch("/api/watch_add")
    F(b"")._handle_watch(None)
    assert "알아듣지" in out[0][1]["why"] and "형식" in out[1][1]["why"] and out[2][1]["ok"]
    src = open("bot/dashboard_server.py", encoding="utf-8").read()
    assert 'raw == "/api/watch"' in src and '"/api/watch_add", "/api/watch_del", "/api/watch_auto", "/api/watch_hist_del"' in src


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_the_browser_draws_escapes_and_posts(box, tmp_path):
    data = {"ok": True, "rows": [{"id": "a1", "text": "<b>x", "now": "90", "hit": True, "sub": "s"}, {"id": "b2", "text": "y", "now": "—", "hit": False, "sub": "s"}],
            "auto": [{"k": "tw", "name": "대만", "on": True}, {"k": "ex", "name": "수출", "on": False}], "hist_n": 41, "hist": [{"id": "h<1", "at": "t", "text": "울림"}], "chat": "채팅 없음"}
    html = page.render()
    js = html[html.rindex("<script>") + 8:html.rindex("</script>")]
    h = tmp_path / "h.js"
    h.write_text("""
const D=%s,els={},calls=[],L={};
function el(s){return els[s]||(els[s]={innerHTML:'',textContent:'',value:'',hidden:true,disabled:false,focus(){},addEventListener(t,f){L[s+t]=f}})}
global.document={querySelector:el,addEventListener(t,f){L[t]=f}};global.confirm=()=>true;
global.fetch=(p,o)=>{calls.push([p,o.method||'GET',o.body||'']);return Promise.resolve({json:()=>Promise.resolve(p=='api/watch'?D:{ok:p!='api/watch_auto',msg:'걸었습니다',why:'사유'})})};
%s
(async()=>{const w=()=>new Promise(r=>setTimeout(r,5));await w();
el('#al-in').value=' 환율 1500 위 ';L['#al-formsubmit']({preventDefault(){}});await w();const m1=el('#al-msg').textContent,v=el('#al-in').value;
L.click({target:{closest:s=>s=='[data-del]'?{getAttribute:()=>'a1'}:null}});await w();
L.click({target:{closest:s=>s=='[data-hdel]'?{getAttribute:()=>'h1'}:null}});await w();
L.change({target:{checked:true,getAttribute:()=>'ex'}});await w();
console.log(JSON.stringify({list:el('#al-list').innerHTML,auto:el('#al-auto').innerHTML,hist:el('#al-hist').innerHTML,chat:el('#al-chat'),hn:el('#al-hn').textContent,m1,v,m2:el('#al-msg').textContent,calls,busy:el('#al-go').disabled}))})();
""" % (json.dumps(data), js), encoding="utf-8")
    p = subprocess.run(["node", str(h)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr[-800:]
    g = json.loads(p.stdout)
    assert "&lt;b&gt;x" in g["list"] and "<b>x" not in g["list"] and g["list"].count("닿음") == 1 and g["auto"].count("checked") == 1 and "울림" in g["hist"]
    assert g["chat"]["textContent"] == "채팅 없음" and not g["chat"]["hidden"] and (g["m1"], g["v"], g["m2"], g["busy"]) == ("걸었습니다", "", "사유", False)
    assert ["api/watch_add", "POST", '{"text":"환율 1500 위"}'] in g["calls"] and ["api/watch_del", "POST", '{"id":"a1"}'] in g["calls"]
    assert ["api/watch_hist_del", "POST", '{"id":"h1"}'] in g["calls"] and 'data-hdel="h&lt;1"' in g["hist"]
    assert g["hn"] == "41건 · 최근 t · 최근 1건만 표시"
    assert re.search(r"<details class='al-box al-fold'><summary>울린 기록", html)                     # 기본은 접힘(open 없음)
    assert ["api/watch_auto", "POST", '{"kind":"ex","on":true}'] in g["calls"]
    used = {c for m in re.findall(r"class=[\"']([^\"']+)", html[html.index("<body>"):] + "".join(g[k] for k in ("list", "auto", "hist"))) for c in m.split()}
    css = html[:html.index("</style>")]
    assert not [c for c in used if c.startswith("al-") and f".{c}" not in css]


def test_the_page_is_linked_and_rebuilt():
    src = open("bot/dashboard.py", encoding="utf-8").read()
    assert len(re.findall(r'<a href="tw_revenue.html">💹 대만 월매출</a>[^<]*<a href="consumer_growth.html">🛍️ 소비 트렌드</a>[^<]*<a href="ai_stack.html">🎂 AI 5단</a>[^<]*<a href="industry.html">🏭 산업분석</a>[^<]*<a href="lab.html">🧪 실험실</a>[^<]*<a href="alerts.html">🔔 조건 알림</a>', src)) == 2
    assert not re.findall(r'href="(?:humanoid|agents|memory_cycle)\.html"', src)          # 메인에는 AI 5단 하나 — 나머지는 그 안의 탭(자료 질문은 2026-12-26 메인으로 꺼냄)
    bot = open("bot/telegram_bot.py", encoding="utf-8").read()
    assert bot.count("regenerate_alerts_index") >= 4
    assert "from bot.data_digest import run" in open("bot/watchlist.py", encoding="utf-8").read()


def test_a_missing_month_breaks_a_streak(box):
    _tw({"2026-12": -20, "2026-11": -10, "2026-10": -5})
    con = tr.connect()
    with con:
        con.execute("DELETE FROM rev WHERE ym='2026-11'")
    con.close()
    assert wd.current(wd.parse("서버·PC 조립 월매출 2개월 연속 감소"))[0] == -1.0
    assert wd.current(wd.parse("폭스콘 월매출 2개월 연속 감소"))[0] == -1.0


def test_the_time_it_first_touched_is_kept(box, monkeypatch):
    monkeypatch.setattr(wd, "current", lambda c: (90.0, "지금"))
    w = {"data": wd.parse("NVDA 주가 100 아래")}
    w["state"] = wd.check(w, NOW)
    assert wd.check(w, NOW + timedelta(hours=5))["fired"] == NOW.isoformat(timespec="minutes")


def test_switching_off_while_it_sends_is_kept(box):
    _tw({}, last="2026-11")
    dd.run(now=NOW, watches=[], own={})
    _tw({"2026-12": 30}, months=36)
    assert dd.run(now=NOW, watches=[], own={}, push=lambda *a: dd.set_on("ex", False) or True) == ["tw"]
    assert dd.load_state()["off"] == ["ex"]
