"""/earnings 한국 화면이 KIND 원천 왕복(GET+POST 각 15초)에 막혀 나흘째 25초 안에
안 열렸다(2026-12-04 감사 `events:kr=29.1s`). 화면 경로는 낡은 캐시를 바로 주고
갱신은 뒤에서 하며, 원천이 답하지 않은 달을 '일정 없음' 으로 12시간 굽지 않는다."""
import json
import os
import threading
import time

import pytest
import requests

import bot.kind_ir_client as k
import bot.earnings_calendar as ec

_ROWS = [{"name": "삼성전자", "code": "005930", "date": "2026-12-10",
          "title": "IR", "time": ""}]


class _R:
    def __init__(self, code, content=b""):
        self.status_code, self.content = code, content


@pytest.fixture
def kind(monkeypatch, tmp_path):
    monkeypatch.setattr(k, "_CACHE", tmp_path)
    monkeypatch.setattr(k, "_inflight", set())
    state = {"post": [], "code": 200, "exc": None, "gate": None}

    class _S:
        def get(self, *a, **kw):
            return _R(200)

        def post(self, *a, **kw):
            state["post"].append(a)
            if state["gate"]:
                state["gate"].wait(5)
            if state["exc"]:
                raise state["exc"]
            return _R(state["code"], b"<html>x</html>")
    monkeypatch.setattr(requests, "Session", _S)
    monkeypatch.setattr(k, "parse_calendar", lambda text, y, m: list(_ROWS))
    return state


def _seed(tmp_path, rows, age):
    f = tmp_path / "2026-12_v2.json"
    f.write_text(json.dumps(rows, ensure_ascii=False))
    t = time.time() - age
    os.utime(f, (t, t))
    return f


def test_stale_cache_is_served_at_once_and_refreshed_behind(kind, tmp_path):
    old = [{"name": "옛", "code": "000660", "date": "2026-12-01"}]
    f = _seed(tmp_path, old, k._TTL + 60)
    kind["gate"] = threading.Event()               # 원천이 느린 상황
    t0 = time.monotonic()
    assert k.fetch_kind_ir_month(2026, 12, stale_ok=True) == old
    assert time.monotonic() - t0 < 1.0, "렌더가 원천 왕복을 기다렸다"
    kind["gate"].set()
    for th in threading.enumerate():
        if th.name == "kind-ir-2026-12":
            th.join(5)
    assert json.loads(f.read_text()) == _ROWS     # 뒤에서 갱신됐다
    assert len(kind["post"]) == 1


def test_without_stale_ok_expired_cache_is_refetched_in_line(kind, tmp_path):
    _seed(tmp_path, [{"name": "옛"}], k._TTL + 60)
    assert k.fetch_kind_ir_month(2026, 12) == _ROWS
    assert len(kind["post"]) == 1


def test_failure_is_not_cached_as_empty_month(kind, tmp_path):
    kind["exc"] = requests.Timeout("slow")
    assert k.fetch_kind_ir_month(2026, 12) == []
    assert not (tmp_path / "2026-12_v2.json").exists(), "실패를 '0건' 으로 구웠다"
    assert (tmp_path / "2026-12_v2.fail").exists()
    # 10분 안에는 다시 묻지 않는다 — 화면마다 30초를 또 기다리지 않게
    assert k.fetch_kind_ir_month(2026, 12) == []
    assert len(kind["post"]) == 1


def test_failure_keeps_old_value_and_http_error_is_failure(kind, tmp_path):
    old = [{"name": "옛"}]
    f = _seed(tmp_path, old, k._TTL + 60)
    kind["code"] = 503
    assert k.fetch_kind_ir_month(2026, 12) == old
    assert json.loads(f.read_text()) == old       # 낡은 값을 [] 로 덮지 않았다


def test_source_answering_zero_rows_is_cached(kind, tmp_path, monkeypatch):
    monkeypatch.setattr(k, "parse_calendar", lambda text, y, m: [])
    assert k.fetch_kind_ir_month(2026, 12) == []
    assert json.loads((tmp_path / "2026-12_v2.json").read_text()) == []
    assert not (tmp_path / "2026-12_v2.fail").exists()


def test_render_passes_stale_ok_and_splits_timing(monkeypatch):
    seen = {}

    def fake_kind(y, m, **kw):
        seen.update(kw)
        return list(_ROWS)
    monkeypatch.setattr(k, "fetch_kind_ir_month", fake_kind)
    html = ec.render_page(2026, 12, "kr")
    assert seen.get("stale_ok") is True
    m = html.split("<!-- render-timing ", 1)[1].split("-->", 1)[0]
    assert "events:kr:kind=" in m and "events:kr=" in m, m
    parts = dict(p.split("=") for p in m.split())
    total = float(parts.pop("total").rstrip("s"))
    assert abs(sum(float(v.rstrip("s")) for v in parts.values()) - total) < 0.2, m
