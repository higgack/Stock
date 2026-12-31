"""표 머리를 눌러 정렬 — 모든 화면에 서버가 한 번에 붙인다(사용자 2027-01-01)."""
import http.client
import json
import shutil
import subprocess
import threading
from http.server import ThreadingHTTPServer

import pytest

from bot import table_sort as ts

node = pytest.mark.skipif(not shutil.which("node"), reason="node 없음")


def js(expr: str):
    r = subprocess.run(["node", "-e", ts.CORE + f"\nprocess.stdout.write(JSON.stringify({expr}))"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@node
@pytest.mark.parametrize("text,want", [
    ("+38.9%", 38.9), ("-2.2%", -2.2), ("−2.2%", -2.2), ("▼1.21%", -1.21), ("▲0.86%", 0.86), ("1조 2,345억", 1.2345e12), ("3,456억원", 3.456e11), ("$1.2B", 1.2e9), ("₩94,900", 94900),
    ("7,301.75", 7301.75), ("22", 22), ("13/118곳", 13 / 118), ("상위 16%", 84), ("하위 20%", 20), ("최고", 100), ("최저", 0), ("+10.5%p", 10.5), ("—", None), ("", None), ("2026-12-28", 20261228),
    ("26년 12월", 20261200), ("1/5 발표", 105), ("흑자전환", 1e17), ("적자전환", -1e17), ("15.2배", 15.2), ("1,234 (+3%)", 1234), ("$-3.5", -3.5), ("-$3.5", -3.5), ("120만톤", 1.2e6)])
def test_cells_become_numbers(text, want):
    got = js(f"tsVal({json.dumps(text)})")
    assert got == want or got == pytest.approx(want)


@node
def test_words_sort_as_words_and_blanks_go_last():
    assert js("(function(){var a=['나','—','가'],k=tsKeys(a);return tsOrder(k,1).map(function(i){return a[i]})})()") == ["가", "나", "—"]
    assert js("(function(){var a=['—','5%','-3%','20%'],k=tsKeys(a);return [tsOrder(k,-1),tsOrder(k,1)].map(function(o){return o.map(function(i){return a[i]})})})()") == [["20%", "5%", "-3%", "—"], ["-3%", "5%", "20%", "—"]]
    assert js("tsKeys(['005930 삼성전자','NVDA 엔비디아']).t") == "s"


@node
def test_a_column_of_mixed_units_is_left_alone_and_money_is_kept_by_currency():
    assert js("tsKeys(['1,000억','200억','12.3%','5.0%'])") is None              # 매출·이익률이 섞인 재무표의 분기 열
    assert js("(function(){var a=['$5','₩900','$7','₩100'],k=tsKeys(a);return tsOrder(k,-1).map(function(i){return a[i]})})()") == ["$7", "$5", "₩900", "₩100"]


@node
def test_the_script_parses(tmp_path):
    f = tmp_path / "a.js"
    f.write_text(ts.TAG.split("<script>")[1].split("</script>")[0], encoding="utf-8")
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_only_whole_pages_get_the_script_and_only_once():
    page = b"<!DOCTYPE html><html><body><table></table></body></html>"
    one = ts.inject(page)
    assert one.count(b"window.__tsort=1") == 1 and one.endswith(b"</body></html>") and ts.inject(one) == one
    assert ts.inject(b"<div><table></table></div>") == b"<div><table></table></div>"      # 탭 안에 끼우는 조각


@pytest.fixture
def server(tmp_path, monkeypatch):
    from bot import dashboard_server as ds
    (tmp_path / "a.html").write_text("<!DOCTYPE html><html><body>" + "<p>글</p>" * 300 + "</body></html>", encoding="utf-8")
    (tmp_path / "d.json").write_text('{"a":"<html>"}', encoding="utf-8")
    monkeypatch.setattr(ds, "_ARCHIVE_ROOT", tmp_path)
    monkeypatch.setattr(ds, "_TOKEN", "")
    monkeypatch.setattr(ds, "_AUTH_USER", "")
    monkeypatch.setattr(ds.DashboardHandler, "_handle_earnings", lambda self: (self.send_response(200), self.send_header("Content-Type", "text/html; charset=utf-8"), self.send_header("Content-Length", "26"), self.end_headers(), self.wfile.write(b"<html><body></body></html>")))
    s = ThreadingHTTPServer(("127.0.0.1", 0), ds.DashboardHandler)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def get(path, **h):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        c.request("GET", path, headers=h)
        r = c.getresponse()
        return r, r.read()
    yield get
    s.shutdown()


def test_saved_and_on_the_spot_pages_both_carry_it(server):
    import gzip
    r, b = server("/a.html", **{"Accept-Encoding": "gzip"})
    assert b"window.__tsort" in gzip.decompress(b) and int(r.headers["Content-Length"]) == len(b)
    r, b = server("/earnings")
    assert b"window.__tsort" in b and int(r.headers["Content-Length"]) == len(b)
    r, b = server("/d.json", **{"Accept-Encoding": "gzip"})
    assert b == b'{"a":"<html>"}'


def test_a_copy_the_browser_kept_from_before_this_process_is_sent_again(server):
    from email.utils import formatdate
    import time
    old = formatdate(time.time() - 86400 * 30, usegmt=True)
    from bot import dashboard_server as ds
    f = ds._ARCHIVE_ROOT / "a.html"
    import os
    os.utime(f, (time.time() - 86400 * 40,) * 2)
    r, _b = server("/a.html", **{"Accept-Encoding": "gzip", "If-Modified-Since": old})
    assert r.status == 200
    r, _b = server("/a.html", **{"Accept-Encoding": "gzip", "If-Modified-Since": formatdate(time.time() + 5, usegmt=True)})
    assert r.status == 304
