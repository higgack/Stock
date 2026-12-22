"""야후(yfinance) 호출 계측 — 언제·어디서·몇 번 부르고 몇 번 429 를 받았나.

왜(사용자 2026-12-07 "야후호출시간도 조사해줘"): 결산 감사(FCF·PER 밴드)가 같은 아침에
`Too Many Requests` 로 막혔는데, 야후를 쓰는 모듈이 38개라 코드만 읽어서는 **언제 누가**
한도를 태우는지 답할 수 없다(#69 느린 곳을 고치려면 재는 것부터 · #12 추측 금지).

방식: `yfinance.data.YfData._make_request`(모든 야후 HTTP 요청이 지나는 한 곳)를 감싸
요청마다 (10분 구간 · 프로세스 · 호출한 우리 코드 · 엔드포인트 · 결과)를 센다. 메모리에서
세고 1분마다 `~/.tradingagents/yf_meter/YYYY-MM-DD.jsonl` 에 덧붙인다(여러 프로세스가 같은
파일에 한 줄씩 append — 줄이 짧아 섞이지 않는다). 14일 지난 파일은 지운다.

⚠️ 못 보는 축(#274): **성공한** 쿠키·crumb 요청의 수(그 HTTP 호출은 이 함수 밖이다) ·
yfinance 가 아닌 경로로 야후를 치는 코드. crumb 단계의 **실패**는 본 요청 안에서 올라오므로
센다 — 결과 라벨이 `429 crumb` 이다(2026-12-21, `failure_label`).
⚠️ 계측은 절대 요청을 바꾸지 않는다 — 감싼 함수의 반환·예외를 그대로 넘기고, 기록 실패는 삼킨다.

보기: `cd ~/stock && .venv/bin/python -m bot.yf_meter --report [--days 2]`
"""
from __future__ import annotations

import atexit
import json
import os
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

_KST = timezone(timedelta(hours=9))
_DIR_NAME = "yf_meter"
_FLUSH_SEC = 60
_KEEP_DAYS = 14
_REPO = Path(__file__).resolve().parent.parent

_lock = threading.Lock()
_counts: Counter = Counter()
_last_flush = time.time()
_installed = False


def _dir() -> Path:
    return Path.home() / ".tradingagents" / _DIR_NAME


def _proc() -> str:
    a = sys.argv[0] if sys.argv else ""
    try:
        p = Path(a).resolve()
        return str(p.relative_to(_REPO)) if _REPO in p.parents else (p.name or "?")
    except Exception:                                          # noqa: BLE001
        return Path(a).name or "?"


def kind_of(url: str) -> str:
    """엔드포인트 종류 — 경로에서 query 앞 두 마디(v8/finance/chart → finance/chart)."""
    u = str(url or "").split("?", 1)[0]
    parts = [p for p in u.split("/")[3:] if p]
    if parts and parts[0][:1] == "v" and parts[0][1:].isdigit():
        parts = parts[1:]
    return "/".join(parts[:2]) or "?"


_REL_CACHE: dict = {}


def _rel_of(fn: str):
    """파일 경로 → 레포 기준 상대경로(우리 코드가 아니면 None). 캐시 — 스레드 시작마다
    프레임을 거슬러 오르므로 `resolve()` 를 매번 부르면 비싸다."""
    if fn in _REL_CACHE:
        return _REL_CACHE[fn]
    try:
        rel = Path(fn).resolve().relative_to(_REPO)
        if not (rel.parts and rel.parts[0] in ("bot", "trade")) or rel.name == "yf_meter.py":
            rel = None
    except Exception:                                          # noqa: BLE001
        rel = None
    if len(_REL_CACHE) < 20000:
        _REL_CACHE[fn] = rel
    return rel


def _frame_caller(frame) -> str:
    f = frame
    while f is not None:
        rel = _rel_of(f.f_code.co_filename)
        if rel is not None:
            # 정의 줄을 붙인다 — 같은 파일에 같은 이름(`_one` 셋)이 있으면 이름만으론
            # 어느 것이 한도를 태우는지 못 가른다(2026-12-21 보고서 `market_overview.py:_one`).
            return f"{rel.as_posix()}:{f.f_code.co_name}@{f.f_code.co_firstlineno}"
        f = f.f_back
    return "?"


# 스택에 우리 코드가 없는 요청의 출처 — 그 일을 **띄운** 우리 코드(2026-12-21 사용자 "텔레그램
# 차트 요청 출처도"). 보고서 1위 `?(bot/telegram_bot.py) [finance/chart]` 하루 18만 건은
# yfinance 가 자기 스레드(`yf.download`)나 `asyncio.to_thread(tk.history)` 처럼 우리 함수가
# 아닌 호출을 워커에서 돌릴 때 생긴다 — 그 스레드의 스택엔 우리 프레임이 없다.
_TLS = threading.local()


class scope:
    """`with yf_meter.scope("JP"):` — 이 스레드(와 여기서 띄운 스레드)의 요청 출처에
    ' #JP' 를 붙인다. 한 함수가 시장마다 불리면 줄 번호만으론 어느 시장이 한도를
    태우는지 못 가른다(2026-12-22 보고서 `_compute_highlow_from@1196` 하루 31.7만 건)."""

    def __init__(self, label):
        self.label = str(label or "").strip() or None

    def __enter__(self):
        self._prev = getattr(_TLS, "scope", None)
        _TLS.scope = self.label
        return self

    def __exit__(self, *exc):
        _TLS.scope = self._prev
        return False


def caller_of(frame) -> str:
    """요청을 부른 **우리** 코드(bot/·trade/ 의 첫 프레임) — 'bot/x.py:func@줄'.
    스택에 없으면 그 일을 띄운 우리 코드 + ' ⇢스레드'(띄운 자리 — 실행 자리가 아니다).
    `scope` 안이면 ' #라벨' 을 붙인다(띄운 스레드는 띄운 자리의 라벨을 물려받는다)."""
    c = _frame_caller(frame)
    if c != "?":
        sc = getattr(_TLS, "scope", None)
        return f"{c} #{sc}" if sc else c
    origin = getattr(_TLS, "origin", None) or getattr(threading.current_thread(),
                                                      "_yfm_origin", None)
    return f"{origin} ⇢스레드" if origin else "?"


def _patch_threads() -> None:
    """`Thread.start`·`ThreadPoolExecutor.submit` 이 **띄운 자리**를 기록한다 — 한 번만.
    실패해도 계측만 빠지고 동작은 그대로다(던지지 않는다)."""
    import concurrent.futures as cf
    th_start = threading.Thread.start
    if not getattr(th_start, "_yf_meter", False):
        def start(self, *a, **kw):
            try:
                if getattr(self, "_yfm_origin", None) is None:
                    o = caller_of(sys._getframe(1))
                    self._yfm_origin = o.replace(" ⇢스레드", "") if o != "?" else None
            except Exception:                                  # noqa: BLE001
                pass
            return th_start(self, *a, **kw)
        start._yf_meter = True
        threading.Thread.start = start
    submit = cf.ThreadPoolExecutor.submit
    if not getattr(submit, "_yf_meter", False):
        def submit_w(self, fn, /, *a, **kw):
            try:
                o = caller_of(sys._getframe(1))
                o = o.replace(" ⇢스레드", "") if o != "?" else None
            except Exception:                                  # noqa: BLE001
                o = None
            if o is None:
                return submit(self, fn, *a, **kw)

            def run(*a2, **kw2):
                prev = getattr(_TLS, "origin", None)
                _TLS.origin = o
                try:
                    return fn(*a2, **kw2)
                finally:
                    _TLS.origin = prev
            return submit(self, run, *a, **kw)
        submit_w._yf_meter = True
        cf.ThreadPoolExecutor.submit = submit_w


def record(kind: str, result: str, caller: str, *, now: datetime | None = None,
           n: int = 1) -> None:
    """한 요청을 센다(순수 카운터 + 주기 flush). 절대 던지지 않는다."""
    global _last_flush
    try:
        t = (now or datetime.now(_KST)).astimezone(_KST)
        bucket = t.strftime("%Y-%m-%d %H:") + f"{t.minute // 10}0"
        with _lock:
            _counts[(bucket, _proc(), caller, kind, result)] += n
            due = time.time() - _last_flush >= _FLUSH_SEC
        if due:
            flush()
    except Exception:                                          # noqa: BLE001
        pass


def flush() -> int:
    """메모리 카운트를 날짜별 jsonl 에 덧붙인다 — 쓴 줄 수. 실패해도 던지지 않는다."""
    global _last_flush
    with _lock:
        items = list(_counts.items())
        _counts.clear()
        _last_flush = time.time()
    if not items:
        return 0
    n = 0
    try:
        d = _dir()
        d.mkdir(parents=True, exist_ok=True)
        by_day: dict[str, list[str]] = {}
        for (bucket, proc, caller, kind, result), c in items:
            by_day.setdefault(bucket[:10], []).append(json.dumps(
                {"t": bucket, "proc": proc, "caller": caller, "kind": kind,
                 "result": result, "n": c}, ensure_ascii=False))
        for day, lines in by_day.items():
            with open(d / f"{day}.jsonl", "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            n += len(lines)
        cutoff = (datetime.now(_KST) - timedelta(days=_KEEP_DAYS)).strftime("%Y-%m-%d")
        for p in d.glob("*.jsonl"):
            if p.stem < cutoff:
                p.unlink(missing_ok=True)
    except Exception:                                          # noqa: BLE001
        pass
    return n


# yfinance 가 본 요청 **전에** 쿠키·crumb 를 받는 함수들 — 이 안에서 난 예외는 엔드포인트가
# 아니라 인증 단계가 막힌 것이다(2026-12-21 VM 실측: quoteSummary 429 의 실제 자리는
# `_get_crumb_basic`). 처방이 다르므로(본 요청을 줄여도 crumb 가 막히면 그대로) 갈라 센다.
_AUTH_FRAMES = ("_get_cookie_and_crumb", "_get_crumb_basic", "_get_crumb_csrf",
                "_get_cookie_basic", "_get_cookie_csrf", "_get_cookie_and_crumb_basic")


def failure_label(exc: BaseException) -> str:
    """요청 실패 → 결과 라벨(순수). 429 는 막힌 단계를 붙인다: `429 crumb` / `429`."""
    name = type(exc).__name__
    rate = "RateLimit" in name or "Too Many" in str(exc)
    stage = ""
    tb = exc.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_name in _AUTH_FRAMES:
            stage = " crumb"
            break
        tb = tb.tb_next
    return ("429" if rate else f"예외 {name}") + stage


def _wrap(orig):
    def _make_request(self, url, *a, **kw):
        caller = "?"
        try:
            caller = caller_of(sys._getframe(1))
        except Exception:                                      # noqa: BLE001
            pass
        try:
            resp = orig(self, url, *a, **kw)
        except Exception as exc:
            record(kind_of(url), failure_label(exc), caller)
            raise
        record(kind_of(url), str(getattr(resp, "status_code", "?")), caller)
        return resp
    _make_request._yf_meter = True
    return _make_request


def _wrap_download(orig):
    """`yf.download` 호출을 **부른 우리 코드**로 센다 — 요청 자체는 yfinance 내부
    스레드에서 나가 호출 코드가 `?` 로 찍힌다(2026-12-21 보고서 1위 `?(bot/telegram_bot.py)
    [finance/chart]` 17.7만 건). 호출 횟수(`download`)와 종목 수(`download 종목`)를 따로 센다."""
    def download(tickers=None, *a, **kw):
        try:
            caller = caller_of(sys._getframe(1))
            t = tickers if tickers is not None else kw.get("tickers")
            if isinstance(t, str):
                nt = len([x for x in t.replace(",", " ").split() if x])
            else:
                nt = len(list(t or []))
            record("download", "호출", caller)
            record("download 종목", "호출", caller, n=max(nt, 1))
        except Exception:                                      # noqa: BLE001
            pass
        return orig(tickers, *a, **kw)
    download._yf_meter = True
    return download


def _patch_multi(mod) -> None:
    fn = getattr(mod, "download", None)
    if fn is not None and not getattr(fn, "_yf_meter", False):
        mod.download = _wrap_download(fn)


def _patch(mod) -> None:
    cls = getattr(mod, "YfData", None)
    fn = getattr(cls, "_make_request", None) if cls else None
    if fn is None or getattr(fn, "_yf_meter", False):
        return
    cls._make_request = _wrap(fn)


class _Finder:
    """`yfinance.data` 가 처음 import 될 때 감싼다 — 야후를 안 쓰는 프로세스엔 비용 0."""

    def find_spec(self, name, path=None, target=None):
        if name not in ("yfinance.data", "yfinance.multi"):
            return None
        import importlib.machinery as _m
        spec = _m.PathFinder.find_spec(name, path)
        if spec is None or spec.loader is None:
            return None
        loader = spec.loader
        orig_exec = loader.exec_module

        def exec_module(module):
            orig_exec(module)
            try:
                (_patch_multi if name == "yfinance.multi" else _patch)(module)
            except Exception:                                  # noqa: BLE001
                pass
        loader.exec_module = exec_module
        return spec


def install() -> None:
    """한 번만. 이미 import 됐으면 바로 감싸고, 아니면 import 될 때 감싼다."""
    global _installed
    if _installed or os.environ.get("NOAH_YF_METER") == "0":
        return
    _installed = True
    try:
        mod = sys.modules.get("yfinance.data")
        if mod is not None:
            _patch(mod)
            multi = sys.modules.get("yfinance.multi")
            if multi is not None:
                _patch_multi(multi)
                top = sys.modules.get("yfinance")
                if top is not None and not getattr(getattr(top, "download", None),
                                                   "_yf_meter", False):
                    top.download = multi.download
        else:
            sys.meta_path.insert(0, _Finder())
        _patch_threads()
        atexit.register(flush)
    except Exception:                                          # noqa: BLE001
        pass


# ── 보고 ──────────────────────────────────────────────────────────────

def load(days: int = 1, *, now: datetime | None = None) -> list[dict]:
    now = (now or datetime.now(_KST)).astimezone(_KST)
    out: list[dict] = []
    for i in range(days):
        p = _dir() / f"{(now - timedelta(days=i)).strftime('%Y-%m-%d')}.jsonl"
        try:
            for ln in p.read_text(encoding="utf-8").splitlines():
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
        except OSError:
            continue
    return out


def report_lines(rows: list[dict], top: int = 3) -> list[str]:
    """시간(KST)별 요청 수·429 수·상위 호출 코드 + 전체 상위 호출 코드."""
    if not rows:
        return ["기록 없음 — 계측이 배포된 뒤 야후 요청이 한 번도 없었거나 아직 1분 flush 전입니다."]
    by_hour: dict[str, Counter] = {}
    rl_hour: Counter = Counter()
    tot: Counter = Counter()
    rl_caller: Counter = Counter()
    rl_crumb = 0
    for r in rows:
        h = str(r.get("t", ""))[:13]
        n = int(r.get("n") or 0)
        cl = r.get("caller")
        # 호출 코드를 못 찾은 요청(yfinance 내부 스레드 — `yf.download` 의 병렬 요청)은
        # 그 프로세스라도 적는다. 2026-12-21 보고서의 1위 `? [finance/chart]` 30만 건이
        # 어디서 왔는지 아무도 답할 수 없었다(#82).
        if cl == "?":
            cl = f"?({r.get('proc') or '?'})"
        key = f"{cl} [{r.get('kind')}]"
        by_hour.setdefault(h, Counter())[key] += n
        tot[key] += n
        res = str(r.get("result") or "")
        if res.startswith("429"):        # `429` · `429 crumb`(인증 단계) — 라벨이 자라도 센다(#200)
            rl_hour[h] += n
            rl_caller[key] += n
            if res.endswith("crumb"):
                rl_crumb += n
    out = ["시각(KST)       요청   429  상위 호출 코드"]
    for h in sorted(by_hour):
        c = by_hour[h]
        tops = " · ".join(f"{k} {v}" for k, v in c.most_common(top))
        out.append(f"{h}시  {sum(c.values()):>5}  {rl_hour.get(h, 0):>4}  {tops}")
    out.append("")
    out.append(f"전체 요청 {sum(tot.values())}건 · 429 {sum(rl_hour.values())}건"
               + (f"(그중 인증 crumb 단계 {rl_crumb}건)" if rl_crumb else ""))
    out.append("요청 많은 순:")
    out += [f"  {v:>6}  {k}" for k, v in tot.most_common(12)]
    if rl_caller:
        out.append("429 받은 순:")
        out += [f"  {v:>6}  {k}" for k, v in rl_caller.most_common(8)]
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="야후(yfinance) 호출 계측 보고")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--days", type=int, default=1)
    a = ap.parse_args(argv)
    rows = load(max(1, a.days))
    print(f"# yf_meter · 최근 {a.days}일 · {_dir()}")
    print("\n".join(report_lines(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
