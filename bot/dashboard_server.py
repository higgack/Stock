"""Dashboard HTTP server with archive-entry deletion support.

Drop-in replacement for `python3 -m http.server` that adds a single
POST /api/delete endpoint so the dashboard can render a 🗑️ button next
to each analysis card. GET requests serve the archive directory
exactly like the stdlib server did.

Two-layer authentication (both optional via env vars, disabled when
the corresponding var is unset):
  * URL path token: env `DASHBOARD_TOKEN`. When set, every request must
    start with `/<token>/...`; anything else returns 404. Mirrors the
    Second Brain dashboard's URL-token convention so a casual scanner
    hitting the server's public IP sees nothing.
  * HTTP Basic Auth: env `DASHBOARD_USER` + `DASHBOARD_PASSWORD`. When
    both are set, the server requires a matching `Authorization: Basic`
    header on every request, returning 401 + WWW-Authenticate otherwise.

Both layers must pass when configured. Either layer alone is plenty
weak against a sustained attack; the combination keeps a curious
passerby out without depending on TLS.

Wire protocol (after auth):
  POST /api/delete  body: {"date": "YYYY-MM-DD", "ticker": "NVDA"}
                    → 200 {"ok": true,  "deleted": [".json", ".html"]}
                    → 400 {"ok": false, "error": "..."}

Side effects of a successful delete:
  * removes archive/<date>/<ticker>.json and <ticker>.html
  * triggers regenerate_index() so index.html / errors.html refresh
    immediately (no need to wait for the next analysis or bot startup)

Path traversal is blocked by validating date and ticker against strict
regexes BEFORE constructing the filesystem path. The archive directory
itself is held as an absolute resolved Path; any computed file path
must be a child of it (Path.resolve + relative_to check) or the request
is rejected.

Run with:
    python3 -m bot.dashboard_server [--port 8081] [--bind 0.0.0.0]
"""

from __future__ import annotations

import argparse
import base64
import gzip
import json
import logging
import os
import re
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from secrets import compare_digest

from bot.archive import ARCHIVE_ROOT
# ⚠️ **모듈 최상단**에서 import 한다 — `code_freshness` 는 import 시각을
# 프로세스 시작의 폴백으로 쓰므로(리눅스 `/proc` 을 못 읽는 환경), 핸들러
# 안에서만 지연 import 하면 배포 직후 첫 요청이 시각을 찍어 **감지하려던
# 바로 그 상태에서 'fresh'** 라고 답한다(자기검토 2026-09-12 · #91b).
from bot import code_freshness as _code_freshness  # noqa: F401
from bot import table_sort
from bot.dashboard import regenerate_index

log = logging.getLogger("bot.dashboard_server")

# Load .env from the repo root regardless of CWD. Path is absolute
# (parent.parent of this module) so a wrong WorkingDirectory can't
# silently break auth. We collect a status string here (no log calls
# yet — logging isn't configured at module import time) and emit it
# in main() once basicConfig has run.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_DOTENV_STATUS: str
try:
    from dotenv import load_dotenv
    _env_path = _REPO_ROOT / ".env"
    if _env_path.exists():
        load_dotenv(_env_path, override=False)
        _DOTENV_STATUS = f"loaded {_env_path}"
    else:
        _DOTENV_STATUS = f"{_env_path} not found"
except ImportError:
    _DOTENV_STATUS = (
        "python-dotenv not installed — "
        "credentials must come from systemd EnvironmentFile="
    )

# Strict input validation. Date matches the YYYY-MM-DD form the analyzer
# writes; ticker matches the same charset bot.telegram_bot.TICKER_RE
# allows plus uppercase enforcement (archive filenames are written in
# uppercase by bot.archive.save_analysis).
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,9}$")
_ARCHIVE_ROOT = ARCHIVE_ROOT.resolve()
# 우리 대시보드 루트 페이지명 — trade 프록시 밑으로 흡수된 상대링크 탈출용.
_OUR_ROOT_PAGES = frozenset((
    "market.html", "asia.html", "index.html", "screener.html", "screener_domains.html",
    "dart_feed.html", "watchlist.html", "daily_byte.html", "portfolio.html",
    "budget.html", "paper.html", "reddit_insider.html", "realestate.html",
    "gics_candidates.html", "errors.html",
))

_TOKEN = (os.getenv("DASHBOARD_TOKEN") or "").strip()
_AUTH_USER = (os.getenv("DASHBOARD_USER") or "").strip()
_AUTH_PASSWORD = (os.getenv("DASHBOARD_PASSWORD") or "").strip()
_AUTH_REALM = "NOAH stock dashboard"

# ── gzip 압축(전송량 5~10x↓, 사용자 2026-06-28 '대시보드 느려'). 큰 HTML/JS/JSON
#    무압축 전송이 주 병목 — trade 서버 패턴 미러. 정적 서빙 + /trade 프록시 응답 적용.
_GZIP_MIN_BYTES = 1024
_GZIP_MIME_PREFIXES = ("text/html", "text/css", "application/javascript",
                       "text/javascript", "application/json", "image/svg+xml",
                       "text/plain")


def render_search_error(query: str) -> str:
    """검색 실패 안내 페이지 — 핸들러 **밖**의 순수 함수.

    HTTP 핸들러 메서드 안에 인라인으로 두면 렌더를 태워볼 수 없어 CSS 가드
    (미정의 클래스·명시도) 밖에 남는다(#176·#273). 순수 함수라 값으로 잰다.
    """
    import html as _h
    q_esc = _h.escape(query)
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>검색 결과 없음</title>'
        '<style>body{font-family:system-ui;background:#0d1117;color:#c9d1d9;'
        'display:flex;justify-content:center;align-items:center;min-height:100vh;margin:0}'
        '.box{text-align:center;max-width:400px;padding:40px}'
        'h2{font-size:20px;margin-bottom:12px}'
        'p{color:#8b949e;font-size:14px;line-height:1.6}'
        'a{color:#58a6ff;text-decoration:none}'
        'a:hover{text-decoration:underline}'
        '.q{color:#f0883e;font-weight:600}'
        '</style></head><body><div class="box">'
        f'<h2>검색 결과 없음</h2>'
        f'<p><span class="q">"{q_esc}"</span>에 해당하는 종목을 찾지 못했습니다.</p>'
        '<p>티커(NVDA, 005930.KS)를 직접 입력하거나<br>'
        '한국 종목명(삼성전자, LG에너지솔루션)을 정확히 입력해 주세요.</p>'
        # 신규 상장사는 회사 목록 갱신(하루 1회) 전엔 이름으로 안 잡힌다 — 사실과
        # 우회로를 같이 말한다(#43 · 사용자 2026-11-12 동원파츠).
        '<p>신규 상장 종목은 회사 목록이 <b>하루 한 번</b> 갱신된 뒤 이름으로 '
        '검색됩니다 — 그 전엔 종목코드(예: 0162D0)로 검색해 주세요.</p>'
        '<p><a href="market.html">← 홈으로 돌아가기</a></p>'
        '</div></body></html>'
    )


def _render_note() -> str:
    """분기 인포그래픽 이미지가 없을 때의 **진짜 이유** 한 문장."""
    try:
        from bot.korean_font import diagnose, find_font
        if not find_font():
            return diagnose()
        return "이미지 렌더 실패 — 표로 표시합니다(폰트는 정상)."
    except Exception as exc:                       # noqa: BLE001
        return f"이미지 렌더 실패({type(exc).__name__}) — 표로 표시합니다."


class _CapturingWFile:
    """SimpleHTTPRequestHandler 가 쓰는 헤더+바디를 버퍼링 → 핸들러 종료 후
    Content-Type 검사·gzip 적용."""

    def __init__(self) -> None:
        self._buf = BytesIO()

    def write(self, data) -> int:
        return self._buf.write(data)

    def flush(self) -> None:
        pass

    def split(self):
        raw = self._buf.getvalue()
        sep = raw.find(b"\r\n\r\n")
        if sep == -1:
            return raw, b""
        return raw[: sep + 4], raw[sep + 4:]


def _pick_content_type(header_bytes: bytes):
    for line in header_bytes.split(b"\r\n"):
        if line.lower().startswith(b"content-type:"):
            return (line.split(b":", 1)[1].strip()
                    .decode("latin-1", errors="replace").split(";", 1)[0]
                    .strip().lower())
    return None


_BORN = time.time()


def _older_than_process(since: str | None) -> bool:
    if not since:
        return False
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(since).timestamp() < _BORN
    except (TypeError, ValueError):
        return True


def _patch_headers(header_bytes: bytes, *, content_length, add: dict) -> bytes:
    """캡처된 헤더 blob 재작성 — Content-Length 교체 + add 헤더 추가(중복 제거)."""
    out = []
    add_lower = {k.lower() for k in add}
    for line in header_bytes.split(b"\r\n"):
        if not line:
            continue
        if b":" in line:
            lname = line.partition(b":")[0].decode("ascii", "replace").lower()
            if lname == "content-length" and content_length is not None:
                continue
            if lname in add_lower:
                continue
        out.append(line)
    if content_length is not None:
        out.append(f"Content-Length: {content_length}".encode("ascii"))
    for k, v in add.items():
        out.append(f"{k}: {v}".encode("latin-1", "replace"))
    return b"\r\n".join(out) + b"\r\n\r\n"

# ── lookup_detail stale-while-revalidate (종목분석 지연로딩 재방문 즉시화) ──
# 무거운 detail(collect_stock_snapshot 의 yfinance 직렬 호출 + 동종비교 최대
# 8콜 + 시장 enrichment)은 첫 cold 렌더만 ~10-30초. 그 후엔 디스크 캐시를
# 즉시 서빙하고, 만료분은 백그라운드 1회 재렌더해 다음 방문을 신선하게 유지
# (사용자 2026-06-10 '아직도 느린데'). render_lookup_detail 을 그대로 재사용
# 하므로 새 데이터-경로 코드 0 · stock_snapshot 무수정 · graceful.
import threading as _threading

_LOOKUP_DETAIL_FRESH_SEC = 1800     # 30분: 그냥 즉시 서빙
_LOOKUP_DETAIL_STALE_SEC = 86400    # 24h: stale 즉시 서빙 + 백그라운드 갱신
_LOOKUP_REFRESH_LOCK = _threading.Lock()
_LOOKUP_REFRESHING: set[str] = set()


def _atomic_write_bytes(path, data: bytes) -> None:
    """temp+os.replace 로 캐시 파일을 원자적으로 기록(반쯤 쓰인 파일 read 방지)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except Exception:
            pass


def _max_py_mtime(dirpath) -> float:
    """디렉터리 안 `*.py` 의 **가장 최근 수정시각**. 못 읽으면 0.0.

    ⚠️ 이름을 열거하지 않는다 — 목록형 가드는 목록 밖 파일을 못 잡는다(#24).
    """
    import os as _os
    newest = 0.0
    try:
        with _os.scandir(dirpath) as it:
            for e in it:
                if e.is_file() and e.name.endswith(".py"):
                    try:
                        newest = max(newest, e.stat().st_mtime)
                    except OSError:
                        pass
    except OSError:
        return 0.0
    return newest


_RENDER_CODE_MTIME: float | None = None


def _render_code_mtime() -> float:
    """렌더 캐시의 **배포 무효화 기준시각** — bot 패키지 전체에서 잰다.

    ⚠️ 옛 판은 `bot/dashboard.py` **한 파일**의 mtime 만 봤다(사용자
    2026-08-24 "이 코멘트는 뺴달라니까" — 지운 각주가 화면에 남아 있었다).
    밴드 표가 사는 `dashboard_server.py`, 새 재무추이 모듈 `fin_trend.py`,
    산식이 사는 `dart_client.py` 를 고쳐도 캐시가 살아남아 최대 24시간 옛
    HTML 을 서빙한다 — #24(열거형 가드는 목록 밖을 못 잡는다) 그대로다.

    ⚠️ 프로세스당 **한 번만** 잰다. 배포는 서버 재시작을 동반하므로 그때
    다시 재고, 요청마다 180개 파일을 stat 하면 그 자체가 비용이다.
    """
    global _RENDER_CODE_MTIME
    if _RENDER_CODE_MTIME is None:
        from pathlib import Path as _P
        try:
            import bot.dashboard as _dmod
            _RENDER_CODE_MTIME = _max_py_mtime(_P(_dmod.__file__).parent)
        except Exception:                                      # noqa: BLE001
            _RENDER_CODE_MTIME = 0.0
    return _RENDER_CODE_MTIME


def _kick_lookup_detail_refresh(ticker: str, cache_f, enrich: bool = True) -> None:
    """stale 캐시를 백그라운드에서 1회 재렌더(동시 중복 방지). 실패해도 기존
    stale 캐시는 그대로 → 다음 방문이 다시 시도. 요청 경로를 막지 않음."""
    _key = f"{ticker}:{'full' if enrich else 'core'}"
    with _LOOKUP_REFRESH_LOCK:
        if _key in _LOOKUP_REFRESHING:
            return
        _LOOKUP_REFRESHING.add(_key)

    def _work():
        try:
            import time as _t
            from bot.dashboard import render_lookup_detail
            _t0 = _t.time()
            html = render_lookup_detail(ticker, enrich=enrich)
            # 백그라운드 재렌더도 같은 줄을 남긴다 — 여기만 조용하면 재방문
            # 경로의 비용이 영원히 안 보인다(#54 대조 0건은 통과가 아니다).
            try:
                import bot.stock_snapshot as _ss
                _st = _ss.last_timing(ticker)
                log.info("detail-timing %s phase=%s(bg) render=%.3fs %s",
                         ticker, "full" if enrich else "core", _t.time() - _t0,
                         " ".join(f"{k}={v}s" for k, v in _st.items())
                         or "(스냅샷 캐시 히트 — 단계 없음)")
            except Exception:                                  # noqa: BLE001
                pass
            if html:
                _atomic_write_bytes(cache_f, html.encode("utf-8"))
        except Exception as exc:
            log.debug("lookup_detail refresh %s: %s", ticker, exc)
        finally:
            with _LOOKUP_REFRESH_LOCK:
                _LOOKUP_REFRESHING.discard(_key)

    try:
        _threading.Thread(target=_work, daemon=True).start()
    except Exception:
        pass


def _trade_upstream_url(base: str, sub: str) -> str:
    """trade 프록시(/trade[/...]) 업스트림 URL.

    미디어(/media/...)는 trade 백엔드 ROOT(8765/media/...)에 있다 —
    /dashboard/ 의 자식이 아니라 형제. 그래서 /trade/media/... 는 base(기본
    …/dashboard)가 아니라 백엔드 루트로 보내야 8765/media/ 에 닿는다(안 그러면
    8765/dashboard/media → 404 → 카드 이미지 회색, 사용자 2026-06-15). **/api/**
    도 동일 — trade 백엔드의 보고서 API(/api/company_report·/api/period_report)는
    ROOT(8765/api/...)라, base(…/dashboard) 아래로 보내면 8765/dashboard/api → 404
    → 기업/전체 보고서 위젯 '네트워크 오류'(사용자 2026-06-18). 그 외는 base 아래로."""
    if sub.startswith("/media/") or sub.startswith("/api/"):
        from urllib.parse import urlsplit
        p = urlsplit(base)
        return f"{p.scheme}://{p.netloc}" + sub
    return base.rstrip("/") + sub


def _rewrite_trade_html(body: bytes, token: str) -> bytes:
    """프록시된 trade HTML/CSS/JS 본문 경로 보정:

    - 절대 /dashboard/ → /trade/ (마운트 정렬).
    - 상대 ../media/ → /<token>/trade/media/ (토큰 포함 절대). trade HTML 은
      미디어를 상대 ../media/ 로 참조하는데, /trade/ 프록시 마운트 아래선 ../ 가
      /<token>/media/(NOAH 루트 → 404)로 탈출해 카드가 회색이 된다(사용자
      2026-06-15). 토큰 포함 절대로 바꾸면 트레일링슬래시 무관하게 /trade/media/
      로 해석되고 토큰 보존 → _trade_upstream_url 가 8765/media/ 로 매핑해 200
      JPEG. 8765 직접 접속(원본 ../media/)은 프록시를 안 거쳐 그대로 정상."""
    body = body.replace(b"/dashboard/", b"/trade/")
    mpfx = (f"/{token}".encode() if token else b"") + b"/trade/media/"
    body = body.replace(b"../media/", mpfx)
    # 상대 ../lookup/ → /<token>/lookup/ (NOAH 루트). 수출입 종목카드 제목이
    # NOAH 종목분석 화면으로 가는 딥링크(사용자 2026-09-22) — trade 백엔드는
    # NOAH 토큰을 모르므로 media 와 **같은 규칙**으로 여기서 절대화한다.
    # 절대경로로 적어 두면 토큰이 떨어져 404 이고(#359), 상대로 두면 동결
    # 아카이브처럼 한 단계 아래 페이지에서 깊이가 어긋난다 — 그래서 토큰 포함
    # 절대로 바꾼다(트레일링슬래시·깊이 무관).
    lpfx = (f"/{token}".encode() if token else b"") + b"/lookup/"
    return body.replace(b"../lookup/", lpfx)


# ── 유동성 보드 실시간 오버레이 소스 ──────────────────────────────────
# 환율(_FX_SOURCE)과 같은 패턴의 확장(사용자 2026-08-20 "VIX 나 코인도
# 환율처럼") — FRED 는 1영업일 지연 종가라, 실시간 소스가 있는 시리즈만
# 클라 JS 가 5분마다 최신값·기준일을 덮는다(기간지표 1M/3M/YoY·차트는
# FRED 히스토리 유지 — 두 정의를 섞지 않는 기존 규약).
#   vix    → 네이버 world index .VIX (메인 대시보드·시장타이밍과 canonical
#            동일 소스 — 2026-07-26 'VIX 가 화면마다 다름' 재발 방지)
#   btcusd/ethusd → yfinance BTC-USD/ETH-USD. ⚠️ 네이버 코인은 **업비트
#            원화**라 FRED CBBTCUSD(USD) 옆에 두면 통화가 충돌(#34) —
#            USD 를 주는 yfinance 를 쓴다(크립토는 24/7 실시간 호가).
#   dgs10/dgs30 → yfinance ^TNX/^TYX(CBOE 국채수익률 지수). ⚠️ 야후가
#            수익률(4.23) 또는 ×10 지수(42.3) 어느 스케일로 주는지 원천마다
#            달라 **클라 JS 가 FRED 값과 대조해 스케일을 판정**하고, 정규화
#            후에도 FRED 와 ±25% 넘게 어긋나면 버린다(빈칸>틀린값). 2Y 는
#            야후 무지수·선물뿐이라 제외, 스프레드는 파생이라 제외(#32),
#            DXY 는 FRED 광범위지수와 **다른 시리즈**라 제외(#34).
_LIVE_SOURCE = {"vix": ("nvidx", ".VIX"),
                "btcusd": ("yf", "BTC-USD"),
                "ethusd": ("yf", "ETH-USD"),
                "dgs10": ("yf", "^TNX"),
                "dgs30": ("yf", "^TYX")}
_live_cache: dict = {}          # {key: (ts, payload)} — 30초 in-process
_LIVE_TTL_S = 30


def live_quote(key: str) -> dict:
    """{rate, change, pct, src} 또는 {} — 실패 시 클라가 FRED 값 유지(graceful).
    naver 30초 캐시는 클라이언트 내장, yfinance 는 여기 30초 캐시."""
    import time as _t
    kind, code = _LIVE_SOURCE[key]
    c = _live_cache.get(key)
    if c and _t.time() - c[0] < _LIVE_TTL_S:
        return c[1]
    out: dict = {}
    try:
        if kind == "nvidx":
            from bot.naver_marketindex import fetch_world_indices
            rec = (fetch_world_indices((code,)) or {}).get(code) or {}
            if rec.get("close") is not None:
                out = {"rate": rec["close"], "change": rec.get("change"),
                       "pct": rec.get("pct"), "src": "네이버 실시간"}
        elif kind == "yf":
            import yfinance as yf
            fi = yf.Ticker(code).fast_info
            last = getattr(fi, "last_price", None)
            prev = getattr(fi, "previous_close", None)
            if last:
                chg = (last - prev) if prev else None
                pct = (chg / prev * 100.0) if (chg is not None and prev) else None
                out = {"rate": float(last),
                       "change": (round(chg, 2) if chg is not None else None),
                       "pct": (round(pct, 2) if pct is not None else None),
                       "src": "yfinance 실시간"}
    except Exception as exc:                                   # noqa: BLE001
        log.warning("live_quote(%s): %s", key, exc)
    _live_cache[key] = (_t.time(), out)
    return out


def _wrap_style() -> str:
    """분기실적 탭 전체를 감쌀 다크 컨테이너 스타일. 실패해도 화면은 살아야
    하므로 빈 문자열로 폴백(그때는 조각별 배경만 보인다)."""
    try:
        from bot.dart_production import qwrap_style
        return qwrap_style()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("wrap_style: %s", exc)
        return ""


# 차트 payload 디스크 캐시 파일명. **순수 함수로 빼 둔다** — 회귀가 소스
# 문자열을 슬라이스하면 같은 계약을 지키는 리팩터에 깨진다(#19).
_CHART_CACHE_VER = 6
# 차트 캐시 수명(초) — last_price 가 장중 갱신되도록 5분. 만료된 파일은 다시
# 읽히지 않는다(stale 서빙이 없다). 핸들러와 `_purge_dead_caches` 가 같이 읽는다(#38).
_CHART_TTL = 300


def _chart_cache_suffix(lite: bool = False) -> str:
    """버전·lite 꼬리 — 이름 규약의 단일 출처(`chart_cache_name`·정리 루틴, #38)."""
    return f"_v{_CHART_CACHE_VER}" + ("_lite" if lite else "") + ".json"


def chart_cache_name(safe: str, interval: str, rng: str,
                     lite: bool = False) -> str:
    """payload 모양이 바뀌면 `_CHART_CACHE_VER` 를 올려 옛 캐시를 무시한다.

    ⚠️ `lite`(기본 OFF 오버레이 생략)는 **다른 payload** 라 파일도 따로다 —
    같은 파일에 섞으면 첫 화면이 lite 를 굽고 그 뒤 TTL 내내 오버레이를
    켜도 데이터가 없다.
    """
    return f"{safe}_{interval}_{rng}" + _chart_cache_suffix(lite)


def _production_html(ticker: str, payload: dict) -> str:
    """분기실적 탭의 주요 제품 + 생산능력·가동률 표 HTML. 부재는 ""(섹션 생략).

    분기 시계열의 최신 보고서부터 거슬러 표가 있는 첫 보고서를 쓴다 —
    새 보고서가 나오면 자동 롤링(dart_production.production_rolling)."""
    try:
        from bot.market import detect_market
        if detect_market(ticker) != "KR":
            return ""                      # 원천이 DART 라 KR 전용
        qs = payload.get("quarters") or []
        if not qs:
            return ""
        from bot.dart_client import get_dart
        from bot.dart_production import (render_html, render_products_html,
                                         tables_rolling)
        # ⚠️ 보고서를 **한 번만** 걷는다. 표마다 따로 걸으면 같은 문서를 표
        # 수만큼 다시 받고, 표가 없는 종목(스윕 실측상 다수)에서는 그게
        # 분기수×상한수×표수로 곱해진다(2026-08-21 실측 8건 → 2건).
        got = tables_rolling(get_dart(), ticker, qs)
        # 사용자 2026-08-21 "가동률 표 위에" — 주요 제품 표가 먼저.
        return (render_products_html(got.get("products"))
                + render_html(got.get("production")))
    except Exception as exc:                                   # noqa: BLE001
        log.debug("production_html(%s): %s", ticker, exc)
        return ""


def _f_pos(v) -> bool:
    """양수인 숫자인가. FnGuide 는 '정의 불가'를 0 으로 보낸다 — 0 은 값이 아니다."""
    try:
        return float(v) > 0
    except (TypeError, ValueError):
        return False


def _fnguide_ratio_rows(block: dict | None) -> tuple[list, dict]:
    """FnGuide 한 지표(PER 또는 PBR) 블록 → ([행], 최고밴드선 map).

    ⚠️ PER·PBR 은 밴드선만 다르고 **주가 시계열은 하나**이며 되뽑는 식도 같다
    — 두 벌로 적으면 한쪽만 고쳐져 갈라진다(#38). 여기 한 곳에서만 만든다.
    행의 비율 값은 키 이름을 `per` 로 통일한다(요약·렌더가 그 키를 본다) —
    PBR 행에서도 `per` 는 '그 지표의 배수'라는 뜻이다.

    ⚠️ FnGuide 의 x축은 **월말 버킷**이라 진행 중인 달도 그 달 마지막 날로
    찍혀 온다(사용자 2026-08-22: "아직 2026.08.31 이 안됐는데 해당 월
    마지막날로 그냥 넣은거야?"). 오지 않은 날짜를 관측일로 적으면 표가
    거짓말한다 — **오늘(KST)로 잘라** 적는다. 값 자체는 원천 것 그대로다.
    """
    mult = (block or {}).get("mult") or []
    price = (block or {}).get("price") or []
    bands = (block or {}).get("bands") or []
    if len(mult) < 4 or not price or not bands:
        return [], {}
    import datetime as _dt
    # 서버 로컬타임 의존 금지 — KST 로 명시 계산(CLAUDE.md 규칙 10a).
    _today = _dt.datetime.now(
        _dt.timezone(_dt.timedelta(hours=9))).strftime("%Y-%m-%d")
    top = {int(x[0]): x[1] for x in (bands[0] or []) if x and x[1] is not None}
    rows = []
    for x in price:
        if not x or x[1] is None:
            continue                       # 미래 구간(전망)은 주가가 없다
        b = top.get(int(x[0]))
        if not b:
            continue
        d = _dt.datetime.utcfromtimestamp(int(x[0]) / 1000).strftime("%Y-%m-%d")
        d = min(d, _today)                 # 월말 버킷 → 오지 않은 날짜 금지
        rows.append({"period": d, "price": round(float(x[1]), 2),
                     "eps": None, "per": round(mult[0] * float(x[1]) / b, 2)})
    return (rows, top) if len(rows) >= 4 else ([], top)


# PBR 의 분모는 **BPS** 다 — 지표마다 이름이 다르다(#34 같은 주제어에 다른
# 시리즈면 라벨로 구분). 2026-08-23 실측: PBR 표가 "PBR = 주가 ÷ 원천
# EPS(매달 갱신)" 라고 적고 있었다.
_DENOM_NAME = {"PER": "EPS", "PBR": "BPS"}


def _denom_now(rows: list | None):
    """현재 배수를 만든 **분모** — 원천 밴드선에서 되짚는다.

    현재 PER 은 `라이브 주가 × k`(k = 마지막 관측의 PER ÷ 주가)로 만든다.
    그러면 분모는 정의상 `마지막 관측 주가 ÷ 마지막 관측 PER` 이다.
    """
    from bot.per_band import implied_eps_series
    ser = implied_eps_series(rows)
    return round(ser[-1][1], 2) if ser else None


def _kr_band_basis_note(rows: list, kind: str = "PER") -> str:
    """밴드 4선의 기준을 **측정해서**, 짧게 말한다(추측 금지 · 근거 숫자 유지).

    ⚠️ 옛 문구는 판정과 그 근거를 두 번 적어 두 줄이 넘었다(사용자 2026-08-23
    "첫번째 Remark 를 좀 더 다듬어줘. 간결하고 깔끔하게"). 줄인 건 **말**이지
    근거가 아니다 — 몇/몇 구간인지는 그대로 싣는다(#55 파생 판정은 산식을).
    """
    from bot.per_band import eps_cadence, eps_cadence_stats
    d = _DENOM_NAME.get(kind, "EPS")
    cad, _why = eps_cadence(rows, d)
    flat, steps = eps_cadence_stats(rows)
    tail = " · 요약은 우리 월말 관측 분포"
    if cad == "계단형":
        return f"FnGuide 밴드선 · 분모 = 분기 확정 {d}({flat}/{steps} 유지){tail}"
    if cad == "연속형":
        return (f"FnGuide 밴드선 · 분모 = 매달 갱신 {d}"
                f"({steps - flat}/{steps} 변동){tail}")
    return f"FnGuide 밴드선 · 분모 = 원천 {d}(표본 부족으로 미판정){tail}"


def _kr_band_basis_why(rows: list, kind: str = "PER") -> str:
    """그 판정을 **왜** 그렇게 내렸는지 — 이미 계산해 둔 사유를 버리지 않는다.

    ⚠️ `eps_cadence` 는 사람이 읽는 설명을 같이 돌려주는데 화면은 짧은 라벨만
    싣고 그걸 버리고 있었다(#123 계정 불일치 · #129 수주잔고 에 이은 세 번째).
    사용자 2026-08-23 "이것도 이해가 잘 안가.. 특히 밴드차트 설명" — 라벨만
    보면 '매달 갱신 EPS' 가 무슨 뜻인지 알 방법이 없다.
    """
    from bot.per_band import eps_cadence
    _cad, why = eps_cadence(rows, _DENOM_NAME.get(kind, "EPS"))
    return why


def _kr_denom_label(rows: list, kind: str = "PER") -> str:
    """분모 이름 — 원천이 계단형이면 확정치, 아니면 그렇게 안 우긴다.

    ⚠️ PER 의 분모는 EPS, PBR 의 분모는 **BPS** 다 — 2026-08-23 실측에서
    PBR 표가 "PBR = 주가 ÷ 원천 EPS(매달 갱신)" 라고 적고 있었다(#34).
    """
    from bot.per_band import eps_cadence
    d = _DENOM_NAME.get(kind, "EPS")
    cad, _why = eps_cadence(rows, d)
    if cad == "계단형":
        return f"분기 확정 {d}"
    if cad == "연속형":
        return f"원천 {d}(매달 갱신)"
    return f"원천 {d}"


def _fnguide_ratio_table(block: dict | None, *, kind: str, px_now) -> dict | None:
    """FnGuide 한 지표 블록 → 표 payload(요약 + 밴드 4선 + 이력). 자체계산 0.

    ⚠️ 값은 FnGuide 가 준 것을 그대로 되뽑는다 — 우리가 다시 계산하면 같은
    탭의 차트와 표가 갈라진다(#38 산식은 한 곳). 주가 시계열의 각 시점에서
    그 시점 밴드선(최고 배수)의 비율로 그때의 배수를 되짚는다:
        배수(t) = 최고배수 × 주가(t) / 최고밴드선(t)
    (밴드선은 '그 배수에서의 적정주가'이므로 비율이 곧 배수다.)

    '그 배수에서의 주가' 도 같은 정의를 **마지막 관측 시점**에 적용한 것이다:
        적정주가(배수) = 배수 × 분모(마지막 관측)      [분모 = 주가 ÷ 배수]
    전망 구간의 밴드선을 쓰면 캡션이 적는 분모와 갈린다(아래 ⚠️).
    """
    mult = (block or {}).get("mult") or []
    rows, _top = _fnguide_ratio_rows(block)
    if not rows:
        return None
    from bot.per_band import summary as _sm
    labels = ("최고", "중상", "중하", "최저")
    last_obs = rows[-1]["price"]
    # ⚠️ '그 배수에서의 주가' 는 **화면의 다른 칸에서** 만든다(#33) —
    # 옛 판은 `top.get(price[-1][0])` 로 **원본 price 배열의 마지막 원소**를
    # 봤는데, 전망 구간은 주가가 None 이어도 **밴드선은 값이 있다**. 그래서
    # 적정주가가 전망 끝 EPS 로 만들어져 캡션이 적는 분모와 갈렸다.
    # 실측(와이지-원 019210.KQ, 2026-08-24): 캡션 분모 2,253 인데 적정주가는
    # 3,038 기준이라 **최저 4.80x → 14,582** 가 현재가 14,600 과 거의 같았다
    # — 같은 표의 현재 PER 은 6.48x 이므로 표가 자기 산수를 못 맞춘 것이다.
    # 밴드선(t) = 배수 × 분모(t) 이므로 마지막 **관측** 분모를 쓰면 값은
    # 정의상 원천 밴드선 그대로이고, 사용자가 눈으로 곱해 검산할 수 있다.
    _dn = _denom_now(rows)
    # ⚠️ FnGuide 는 **정의 불가**(적자 등)인 배수를 0 으로 채워 보낸다 —
    # 차트는 이미 그 선을 안 그리는데(`mult<=0` 제외) 표만 `0.00x · 0.00` 을
    # 찍고 있었다(사용자 캡처의 '최저 0.00x'). 0 은 값이 아니라 '없음'이므로
    # 행을 **뺀다**(빈칸이 틀린 숫자보다 낫다) — 대신 뺐다는 사실을 말한다(#43).
    # 그 배수가 **실제로 있었던 시점**(사용자 2026-08-22). KR 은 배수를 원천이
    # 주므로 우리 월말 관측과 딱 맞지 않을 수 있다 — 그때는 비운다(#32).
    from bot.per_band import band_period as _bp, _at_fields as _atf
    _obs = [(r["period"], r["price"], None, r["per"]) for r in rows]
    _bands = [{"label": labels[i], "mult": round(float(mult[i]), 2),
               "fair": (round(float(mult[i]) * _dn, 2) if _dn else None),
               **_atf(_bp(_obs, round(float(mult[i]), 2)))}
              for i in range(4) if _f_pos(mult[i])]
    _dropped = [labels[i] for i in range(4) if not _f_pos(mult[i])]
    return {"rows": rows, "kind": kind,
            "bands": _bands,
            "bands_note": ("원천이 " + "·".join(_dropped) + " 배수를 주지 않아"
                           " 제외했습니다(적자 등으로 정의 불가)."
                           if _dropped else None),
            # ⚠️ 이제 적정주가 = 배수 × 이 분모다 — 칩이 그 산식을 적고
            # 사용자가 눈으로 곱해 볼 수 있어야 한다(#33·#134).
            "eps_now": _dn, "n": len(rows), "price_now": px_now or last_obs,
            # ⚠️ 사용자 2026-08-23 "밸류에이션 탭과 밴드차트간에 차이가 이해가
            # 안가. 둘다 현재 주가를 기반으로 TTM 으로 하는데 왜 차이가 나지?"
            # — '분모가 다르다'고 말만 해선 안 통한다. 되짚은 분모를 **숫자로**
            # 실어 화면에서 직접 비교하게 한다(#33 눈으로 나눠 봤을 때 맞아야).
            # 기아 실측: 밴드 6.24x → 분모 20,984 · 밸류에이션 7.21x → 18,161.
            "denom_now": _denom_now(rows),
            # 밴드 창 — 비-KR 은 `assemble` 이 싣는데 여기만 빠져 있어 감사가
            # "밴드 창 라벨 없음 — 판정 불가"로 찍었다(2026-08-23 실측).
            # FnGuide 는 관측 전 구간에 밴드선을 주므로 창 = 이력 전체다.
            "band_n": len(rows), "band_from": str(rows[0]["period"])[:10],
            "band_to": str(rows[-1]["period"])[:10],
            # ⚠️ 밴드 4선은 **FnGuide 가 준 값**이지 우리 월말 관측 분포가
            # 아니다 — 화면이 '관측 N개 분포'라고 적으면 거짓말이다(#55).
            # ⚠️⚠️ 그리고 그 기준을 **재서** 말한다. 2026-08-22 에 나는 근거
            # 없이 "분기 실적 기준" 이라고 적었는데, 화면 값으로 되짚으니
            # EPS 가 매달 +81~82 로 **선형**이었다(분기 확정치면 계단이어야
            # 한다). 원천이 무엇을 쓰는지는 추측이 아니라 측정이다.
            "band_basis": _kr_band_basis_note(rows, kind),
            "band_basis_why": _kr_band_basis_why(rows, kind),
            "denom_label": _kr_denom_label(rows, kind),
            "summary": _sm(rows, years=5, price_now=px_now),
            # ⚠️ 밸류에이션 탭의 PER 과 **분모가 다르다** — 이름이 같으면
            # 사용자는 "한쪽이 틀렸다"고 읽는다(#34, 2026-08-23 SK텔레콤
            # 30.55x vs 21.30x). 두 표면 모두 자기 기준을 밝힌다.
            "source": ("FnGuide 밴드차트(네이버 임베드) — 차트와 같은 값 · "
                       "밸류에이션 탭은 TTM 실적 EPS 기준이라 값이 다릅니다"),
            "basis": "fnguide", "market": "KR"}


def _kr_band_tables(band: dict | None,
                    ticker: str = "") -> tuple[dict | None, dict | None]:
    """FnGuide 밴드 payload → (PER 표, PBR 표). 현재가는 **1콜만**.

    ⚠️ PBR 은 사용자 2026-08-22 "PBR 밴드도 같은 요약을 추가해줘. 이건 한국만
    하면 돼" — FnGuide 가 KR 만 밴드선을 주므로 해외는 원천이 없다. 없는 걸
    자체계산으로 메우지 않는다.

    ⚠️ `ticker` 를 주면 **현재가 1콜**이 붙는다(요약의 현재 배수). 밴드 자체는
    월 해상도 + 12h 캐시라 그것 없이는 오늘 움직임이 반영되지 않는다. 두 표가
    **같은 현재가**를 써야 한다 — 따로 부르면 장중에 두 요약이 갈라진다.

    ⚠️ **한쪽이 없다고 다른 쪽을 죽이지 말 것**(2026-08-22 SKC 011790.KS 실측):
    적자 기업은 FnGuide 가 PER 밴드선을 0(정의 불가)으로 보내 PER 행이 안
    만들어지는데, 옛 코드는 그때 **PBR 표까지 통째로** None 으로 돌려줬다 —
    화면의 PBR 차트는 멀쩡한데 표만 사라져 "왜 안 나와?"가 됐다.
    """
    per_b = (band or {}).get("per") or {}
    pbr_b = (band or {}).get("pbr") or {}
    # 현재가 기준은 **어느 쪽이든 행이 있는 블록**에서 잡는다(주가 시계열은
    # 어차피 하나다) — PER 이 비었다고 PBR 요약까지 현재가를 잃으면 안 된다.
    ref = (_fnguide_ratio_rows(per_b)[0] or _fnguide_ratio_rows(pbr_b)[0])
    if not ref:
        return None, None
    from bot.per_band import live_price as _lp
    px_now = _lp(ticker, ref[-1]["price"]) if ticker else None
    per_t = _fnguide_ratio_table(per_b, kind="PER", px_now=px_now)
    pbr_t = _fnguide_ratio_table(pbr_b, kind="PBR", px_now=px_now)
    _attach_roe(per_t, pbr_t)
    return per_t, pbr_t


def _attach_roe(per_t: dict | None, pbr_t: dict | None) -> None:
    """PBR 표에 ROE 열을 붙인다 — 사용자 2026-08-23 "한국기업에 한해서 여기
    PBR 옆에 ROE 를 붙여줄수 있어?".

    ROE = PBR ÷ PER 이다(둘 다 같은 주가로 나눈 값이라 주가가 약분된다:
    (P/B) ÷ (P/E) = E/B). 즉 **자체 추정이 아니라 원천 두 값의 항등식**이고,
    분모(EPS)가 원천의 것이므로 ROE 도 원천 기준을 그대로 따른다.

    ⚠️ 기간으로 **조인**한다 — 위치로 매기면 한쪽이 한 달 덜 올 때 전 행이
    밀린다(#88). 그리고 PER 이 없는 달(적자 등)은 **비운다**(#32).
    """
    if not per_t or not pbr_t:
        return
    per_by = {str(r.get("period"))[:10]: r.get("per")
              for r in (per_t.get("rows") or [])}
    n = 0
    for r in pbr_t.get("rows") or []:
        e = per_by.get(str(r.get("period"))[:10])
        b = r.get("per")
        if e and b and e > 0:
            r["roe"] = round(b / e * 100.0, 2)
            n += 1
    if n:
        pbr_t["roe_note"] = "ROE = PBR ÷ PER × 100 (같은 시점 · 원천 두 값)"


def _kr_per_table(band: dict | None, ticker: str = "") -> dict | None:
    """PER 표만(호환용 얇은 래퍼)."""
    return _kr_band_tables(band, ticker)[0]


# `/api/quote` 디스크 캐시 수명(초) — 핸들러와 `_purge_dead_caches` 가 같이 읽는다
# (#38). FULL 은 만료 뒤에도 stale 로 서빙하고 뒤에서 새로 그린다(SWR) — 그래서
# FULL 의 만료는 'stale 표시' 의 기준이지 '못 쓰는 파일' 의 기준이 아니다. LIGHT
# 는 만료되면 다시 읽히지 않는다.
_QUOTE_TTL = {"full": 14400, "light": 300}
# `/api/quote` 무거운 본문이 기대는 **환경 상태** — 축마다 (꼬리 글자, 술어 이름).
# 본문이 그 상태에 따라 문장·표를 바꾼다: DART 키 없음 사유(공시·법인·임원 칸) ·
# KRX 로그인 자격증명 미설정 사유(수급 다기간추이) · 외국인보유(DATA_GO_KR, SEIBRO) ·
# 내부자 심리·추천 추이(Finnhub). 상태가 바뀌면 이름이 바뀌어 첫 조회가 새로 그린다
# — 옛 판은 DART 하나만 갈라, 다른 키를 넣어도 본문이 4시간(그 뒤엔 stale 로 뒤에서
# 갱신될 때까지) '미설정' 을 말했다(실수 #430). 판정은 렌더와 **같은 술어**다
# (`_quote_axis_ready`, #38). 정리 루틴은 이 표에서 꼬리 문법을 파생한다(`_QUOTE_TAG_RE`).
# ⚠️ 축을 더할 때: 그 상태에 따라 본문이 갈리는 렌더 자리를 먼저 찾고(`dashboard`
# 의 `*_ready()` 호출), 여기 한 줄 + `_quote_axis_ready` 한 갈래를 더한다.
_QUOTE_ENV_AXES = (("k", "dart"), ("r", "krx"), ("s", "seibro"), ("f", "finnhub"))
# 꼬리 문법 — 축마다 1(있음) · 0(없음) · x(판정 실패, 어느 본문과도 섞지 않는다).
# 정리 루틴이 '지금 규약의 이름' 을 가를 때 쓴다 — 키 상태가 되돌아가면 그쪽 본문이
# 다시 읽히므로 모든 조합이 산다.
_QUOTE_TAG_RE = "".join(f"{c}[01x]" for c, _n in _QUOTE_ENV_AXES)


def _quote_name(safe: str, kind: str, tag: str) -> str:
    """이름 규약의 단일 출처(`_quote_cache_name`·정리 루틴·감사, #38)."""
    from bot.dashboard import _RENDER_VER
    return f"{safe}_{kind}_v{_RENDER_VER}_{tag}.json"


def _quote_parse(name: str) -> tuple[str, str, str] | None:
    """`_quote_name` 이 지은 **지금 규약의** 이름 → (safe, kind, tag). 아니면 None.

    패턴을 따로 적지 않고 `_quote_name` 에 자리표시를 넣어 조각을 얻는다 — 규약이
    바뀌면 여기도 따라 바뀐다(#337 패턴을 손으로 적으면 멀쩡한 캐시를 지운다)."""
    holes = ("\x00", "\x01", "\x02")
    pieces = re.split("[\x00\x01\x02]", _quote_name(*holes))
    if len(pieces) != 4:
        return None
    pat = ("^" + re.escape(pieces[0]) + "(?P<safe>.+)" + re.escape(pieces[1])
           + "(?P<kind>" + "|".join(map(re.escape, _QUOTE_TTL)) + ")"
           + re.escape(pieces[2]) + "(?P<tag>" + _QUOTE_TAG_RE + ")"
           + re.escape(pieces[3]) + "$")
    m = re.match(pat, name)
    return (m["safe"], m["kind"], m["tag"]) if m else None


def _quote_tag_axis(tag: str, letter: str) -> str | None:
    """꼬리에서 한 축의 값(`"1"`·`"0"`·`"x"`) — 그 축이 없으면 None. 값 글자와 축
    글자는 겹치지 않는다(`_QUOTE_TAG_RE`)."""
    i = tag.find(letter)
    return tag[i + 1] if 0 <= i < len(tag) - 1 else None


def _quote_axis_ready(name: str) -> bool:
    """축 하나의 상태 — 렌더가 그 자리에서 쓰는 술어 그대로(#38)."""
    if name == "dart":
        from bot.dart_client import dart_ready, get_dart
        return dart_ready(get_dart())
    if name == "krx":
        from bot.pykrx_client import krx_login_ready
        return krx_login_ready()
    if name == "seibro":
        from bot.seibro_client import seibro_key_ready
        return seibro_key_ready()
    if name == "finnhub":
        from bot.finnhub_client import finnhub_key_ready
        return finnhub_key_ready()
    raise ValueError(f"알 수 없는 시세 캐시 축: {name!r}")


def _quote_env_tag() -> str:
    """지금 환경의 꼬리(`k1r0s1f1` 꼴). 판정이 던진 축은 `x` — 경고를 남긴다."""
    out = []
    for letter, name in _QUOTE_ENV_AXES:
        try:
            v = "1" if _quote_axis_ready(name) else "0"
        except Exception as exc:                               # noqa: BLE001
            log.warning("quote cache: %s 키 상태 판정 실패 — %s", name, exc)
            v = "x"
        out.append(letter + v)
    return "".join(out)


def _quote_cache_name(safe: str, kind: str) -> str:
    """`/api/quote` 디스크 캐시 파일 이름.

    ⚠️ 렌더러 버전(`dashboard._RENDER_VER` 단일 출처)이 들어간다 — 렌더러를
    고치고 버전을 안 올리면 stale-while-revalidate 가 옛 HTML 을 무기한
    서빙한다(TTL 만료도 소용없다, 2026-08-17 실측).

    ⚠️ **환경 상태**(키 유무)도 들어간다 — `_QUOTE_ENV_AXES`. 실수 #429 델타 리뷰
    L1 이 DART 키로 처음 갈랐다: 키 없이 그린 무거운 본문은 공시 탭이 '지금
    DART_API_KEY 없음' 을 말하는데, 그 본문이 4시간(그 뒤엔 stale) 남아 키를 넣고
    재시작해도 거짓 문장이 계속 나왔다 — 신선 캐시 반환이 `force` 보다 먼저라 수동
    🔄 도 못 우회했다. 실수 #430 이 같은 병을 다른 키(KRX·DATA_GO_KR·Finnhub)에서도
    막았다. 판정은 렌더와 같은 술어(#38). 전 시장 공통이다 — 상태가 바뀔 때 한 번
    다시 그릴 뿐이고, 어느 시장 본문이 그 문장을 담는지 여기서 가르지 않는다.
    """
    return _quote_name(safe, kind, _quote_env_tag())


def _purge_dead_caches(root: Path, *, now: float | None = None) -> dict:
    """`/api/quote`·`/api/chart` 디스크 캐시에서 **다시 읽힐 길이 없는 파일**만 지운다.

    두 캐시는 이름에 버전(렌더러·payload)을 싣는다 — 버전이 오르거나 이름 규약이
    바뀌면(실수 #429 의 키 꼬리) 옛 이름 파일은 어느 핸들러도 다시 열지 않는데,
    지우는 코드가 없어 종목마다 영영 쌓였다(실수 #430). 남기는 기준은 '핸들러가
    그 파일을 아직 서빙할 수 있나' 하나다:

      · quote FULL(지금 이름)  — 만료돼도 stale 로 서빙하므로 남긴다(SWR)
      · quote LIGHT(지금 이름) — `_QUOTE_TTL['light']` 안만 남긴다
      · chart(지금 이름)       — `_CHART_TTL` 안만 남긴다(stale 서빙이 없다)
      · 그 밖의 이름           — 지운다(옛 버전·옛 규약 — 다시 열 이름이 아니다)

    '지금 이름' 은 이름을 만드는 함수의 조각(`_quote_name`·`_chart_cache_suffix`)
    에서 파생한다 — 패턴을 따로 적으면 규약이 바뀔 때 멀쩡한 캐시를 지운다(#337).
    `*.json` 만 본다. 서버 시작(요청을 받기 전)에 돌아 쓰는 중인 파일과 겹치지
    않는다. 결과는 디렉터리별 (지움, 남김, 실패) 수다 — 실패는 호출부가 알린다.
    """
    import time as _time
    now = _time.time() if now is None else now
    chart_cur = (_chart_cache_suffix(False), _chart_cache_suffix(True))

    def _keep_quote(name: str, age: float) -> bool:
        got = _quote_parse(name)
        if got is None:
            return False
        kind = got[1]
        return kind == "full" or age < _QUOTE_TTL[kind]

    def _keep_chart(name: str, age: float) -> bool:
        return name.endswith(chart_cur) and age < _CHART_TTL

    def _sweep(sub: str, keep) -> tuple[int, int, int]:
        d = root / sub
        removed = kept = failed = 0
        if not d.is_dir():
            return (0, 0, 0)
        for f in d.glob("*.json"):
            try:
                age = now - f.stat().st_mtime
                if keep(f.name, age):
                    kept += 1
                    continue
                f.unlink()
                removed += 1
            except OSError:
                failed += 1
        return (removed, kept, failed)

    return {"quote_cache": _sweep("quote_cache", _keep_quote),
            "chart_cache": _sweep("chart_cache", _keep_chart)}


def _owner_purges() -> tuple:
    """이름을 짓는 모듈이 정리 규칙을 갖는 캐시 — (표시명, 정리 함수 가져오기).

    공용 캐시 디렉터리(`finviz_client._CACHE_DIR`)는 수십 개 모듈이 같이 쓰고
    어떤 파일은 이력으로 읽힌다 — 죽은 파일을 판정할 수 있는 것은 그 이름을 짓고
    읽는 모듈뿐이다(#38). DART 표·수주잔고는 이름에 파서 지문을 싣는 #430 의
    형제다. ⚠️ 이 디렉터리는 봇 프로세스도 쓴다 — 위 두 캐시와 달리 '쓰는 중인
    파일과 겹치지 않는다' 가 보장되지 않는다(경합의 대가는 캐시 미스 한 번,
    `finviz_client.purge_expired`)."""
    def _tables():
        from bot.dart_production import purge_dead_tables
        return purge_dead_tables

    def _backlog():
        from bot.dart_backlog import purge_dead_backlog
        return purge_dead_backlog
    return (("dart_tables", _tables), ("dart_backlog", _backlog))


def _startup_cache_purge(root: Path) -> dict | None:
    """서버 시작 때 `_purge_dead_caches` 와 `_owner_purges` 를 돌리고 결과를 남긴다.

    지운 수·남긴 수는 info, 지우지 못한 파일은 경고, 정리 자체가 던지면 경고 —
    조용히 삼키지 않는다(#12). 정리가 실패해도 서버 기동은 막지 않고, 한 캐시의
    실패가 다른 캐시의 정리를 막지 않는다(캐시는 곁들이다, #315). 남은 수는 다음
    재시작이 다시 센다.
    """
    try:
        res = _purge_dead_caches(root)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("디스크 캐시 정리 실패 — %s", exc)
        res = {}
    for name, get in _owner_purges():
        try:
            res[name] = get()()
        except Exception as exc:                               # noqa: BLE001
            log.warning("디스크 캐시 정리(%s) 실패 — %s", name, exc)
    if not res:
        return None
    log.info("디스크 캐시 정리: %s", " · ".join(
        f"{k} 지움 {r} · 남김 {kept}" for k, (r, kept, _f) in res.items()))
    failed = {k: v[2] for k, v in res.items() if v[2]}
    if failed:
        log.warning("디스크 캐시 정리: 지우지 못한 파일 %s — 권한·잠금 확인", failed)
    return res


def _fav_error_text(exc: BaseException) -> str:
    """관심종목 API 의 오류를 화면 문장으로 — 조회·담기·삭제·순서·별표가 같이 쓰고,
    규칙 자체는 `market_favorites.error_text` 한 곳에 있다(DART 알림도 그것을 쓴다,
    #38 · 독립 델타 리뷰 2026-10-06 M3·L3). 그 모듈을 못 부르면(ImportError 등)
    종류와 내용만 싣는다 — 그때의 예외는 경로를 싣는 OSError 가 아니다."""
    try:
        from bot.market_favorites import error_text
    except Exception:                                          # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"[:300]
    return error_text(exc)


class DashboardHandler(SimpleHTTPRequestHandler):
    """Serves the archive directory; adds POST /api/delete + optional
    URL-token and Basic-Auth gating."""

    def __init__(self, *args, **kwargs):
        # `directory` keyword wires up SimpleHTTPRequestHandler's static
        # serving to the archive root regardless of CWD.
        super().__init__(*args, directory=str(_ARCHIVE_ROOT), **kwargs)

    def log_message(self, fmt, *args):
        # Route stdlib's per-request log through our own logger so it
        # picks up systemd's journal formatting / log levels.
        log.info("%s - %s", self.address_string(), fmt % args)

    # ── Auth helpers ──────────────────────────────────────────────────
    def _strip_token_or_404(self) -> bool:
        """If DASHBOARD_TOKEN is set, require `/<token>` prefix. Strips
        the prefix from self.path so SimpleHTTPRequestHandler serves the
        right file. Returns True on success, sends 404 and returns False
        when the prefix is missing or wrong."""
        if not _TOKEN:
            return True
        # Accept `/<token>/` and `/<token>/<rest>`. The no-trailing-slash
        # form `/<token>` gets a 301 redirect to `/<token>/` so relative
        # URLs in the page (e.g. `fetch('api/delete')`) resolve against
        # the right base — otherwise the browser treats the page as
        # being at `/` and POSTs to `/api/delete`, missing the token
        # prefix and getting a 404. Anything else → 404 with no body
        # so a scanner can't tell whether tokens exist at all.
        candidate = f"/{_TOKEN}"
        if self.path == candidate:
            self.send_response(301)
            self.send_header("Location", candidate + "/")
            self.end_headers()
            return False
        if self.path == candidate + "/":
            self.path = "/"
            return True
        if self.path.startswith(candidate + "/"):
            self.path = self.path[len(candidate):]
            return True
        self.send_error(404, "Not Found")
        return False

    def _check_basic_auth_or_401(self) -> bool:
        """If credentials are configured, require a matching
        `Authorization: Basic` header. Returns True on success;
        on failure sends 401 + WWW-Authenticate and returns False."""
        if not (_AUTH_USER and _AUTH_PASSWORD):
            return True
        header = self.headers.get("Authorization", "")
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[6:]).decode("utf-8", "replace")
                user, _, password = decoded.partition(":")
                if (
                    compare_digest(user, _AUTH_USER)
                    and compare_digest(password, _AUTH_PASSWORD)
                ):
                    return True
            except Exception:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", f'Basic realm="{_AUTH_REALM}"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Authentication required\n")
        return False

    def _authorize(self) -> bool:
        return self._strip_token_or_404() and self._check_basic_auth_or_401()

    def end_headers(self):
        # ⚠️ `parse_request()` 가 실패하면(잘린 요청·포트스캔·비HTTP 바이트)
        # `send_error()` → `end_headers()` 가 **`self.path` 가 바인딩되기
        # 전에** 불린다 — 2026-09-05 저널 실측:
        #   AttributeError: 'DashboardHandler' object has no attribute 'path'
        # 그 스레드만 죽고 서버는 살지만, 저널이 traceback 으로 덮여 **진짜
        # 오류를 찾을 때 눈이 먼다**(#12 silent-fail 의 반대 — 소음이 신호를
        # 가린다). 없으면 캐시 헤더를 붙일 대상이 없는 것이므로 빈 경로로 본다.
        path_lower = getattr(self, "path", "").lower().split("?")[0]
        # on-demand HTML 페이지도 no-cache — 안 하면 옛 페이지가 브라우저에
        # 캐시돼 stale(예: 신고가→상한가 변경이 안 보이던 문제, 2026-06-10).
        # .json 도 no-cache — analysis_csv.json 등 regen 산출물이 브라우저
        # 휴리스틱 캐시로 stale 되는 것 방지(성능 2026-07-03 CSV 외부화 동반).
        if (path_lower.endswith((".html", "/", ".json")) or path_lower == ""
                or path_lower in ("/earnings", "/earnings_week", "/theme", "/highlow",
                                  "/usindustry", "/ushighlow", "/usmovers",
                                  "/usprepost",
                                  "/twhighlow", "/tw52",
                                  "/jp52", "/hk52", "/kr52", "/cn52", "/eu52",
                                  "/hkmovers", "/jpmovers", "/cnmovers", "/eumovers",
                                  "/jphighlow", "/nxt", "/krprepost",
                                  "/krvolume")
                or path_lower.startswith("/lookup/")
                or path_lower == "/trade" or path_lower.startswith("/trade/")):
            # /trade* — 프록시는 매 요청 trade 백엔드로 fresh fetch(서버 캐시
            # 0)지만, no-cache 가 없으면 브라우저가 옛 HTML 을 캐시해 갱신이
            # 안 보임 → 항상 revalidate (사용자 2026-06-11 '업데이트 실시간?').
            self.send_header("Cache-Control", "no-cache, must-revalidate")
        elif path_lower.endswith((".js", ".css")):
            # 벤더 라이브러리(lightweight-charts ~250KB·chart.umd ~205KB)는
            # 버전 고정 파일 — 매 방문 Last-Modified 재검증(304 왕복)도 저사양/
            # 고지연에서 체감됨 → 7일 캐시(성능 감사 2026-07-03). 라이브러리
            # 교체 시 파일명이 같아도 7일 내 자연 만료 + regen 은 서버측이라 무관.
            self.send_header("Cache-Control", "public, max-age=604800")
        super().end_headers()

    # ── Request handlers ─────────────────────────────────────────────
    def do_GET(self):
        """모든 GET 의 **실제 소요시간**을 남긴다.

        ⚠️ 왜(사용자 2026-08-21 "여전히 꽤 오래걸리는데... 전보다 더 걸리는것
        같아"): 우리가 계측해 온 것은 `collect_stock_snapshot`(수집기)이지
        **사용자가 기다리는 요청**이 아니다. 화면이 기다리는 건 `/api/chart`
        와 `/api/quote?full=1` 인데 그 둘은 한 번도 안 재 봤다 — 재지 않은
        것을 두고 빨라졌다/느려졌다 말할 수 없다(#79·#92).
        `journalctl -u <unit> | grep api-timing` 으로 본다.
        """
        import time as _t
        _t0 = _t.time()
        try:
            if self._is_page():
                return self._with_sort()
            return self._do_GET_routed()
        finally:
            _ms = (_t.time() - _t0) * 1000.0
            try:
                _r = self.path.split("?", 1)[0]
                if _r.startswith("/api/") or _ms >= 1000:
                    import urllib.parse as _up
                    _q = _up.parse_qs(_up.urlparse(self.path).query)
                    _tag = " ".join(
                        f"{k}={(_q.get(k) or [''])[0]}"
                        for k in ("ticker", "interval", "range", "full")
                        if _q.get(k))
                    log.info("api-timing %s %s %.0fms", _r, _tag, _ms)
            except Exception:                                  # noqa: BLE001
                pass          # 계측이 응답을 막으면 안 된다

    def _is_page(self) -> bool:
        """그 자리에서 그리는 화면(/earnings·/lookup/… 등) — API·수출입 중계·파일이 아닌 경로."""
        r = self.path.split("?", 1)[0]
        if _TOKEN and r.startswith(f"/{_TOKEN}/"):
            r = r[len(_TOKEN) + 1:]
        return r.startswith("/lookup/") or ("." not in r and not r.endswith("/") and not r.startswith(("/api/", "/trade")))

    def _with_sort(self) -> None:
        """즉석 화면의 응답을 받아 표 정렬 스크립트를 붙여 내보낸다."""
        orig, buf = self.wfile, _CapturingWFile()
        self.wfile = buf
        try:
            self._do_GET_routed()
        finally:
            self.wfile = orig
            head, body = buf.split()
            if body and _pick_content_type(head) == "text/html":
                body = table_sort.inject(body)
                head = _patch_headers(head, content_length=len(body), add={})
            orig.write(head + body)

    def _do_GET_routed(self):
        if not self._authorize():
            return
        # /api/build — 이 **프로세스**가 디스크 코드보다 낡았는지(배포 drift).
        # `market.html` 은 봇 프로세스가 굽고 `/api/*` 는 이 프로세스가 답한다 —
        # 두 유닛이 따로 재시작되므로 **새 HTML + 옛 API** 조합이 실재한다
        # (2026-09-12 관심종목 ★: 열은 그려지는데 누르면 '변경 실패'. 옛
        # 서버엔 `/api/favorite_star` 라우트가 아예 없어 404 였다). 화면이
        # 그걸 갈래로 말하려면 서버가 자기 상태를 답해야 한다(#82·#11).
        if self.path.split("?", 1)[0] == "/api/build":
            return self._handle_build_api()
        # /api/chart?ticker=..&interval=1d|1wk|1mo&range=1mo|3mo|6mo|ytd|1y|3y|5y|max
        # On-demand timeframe fetch for the detail-page price chart. The
        # token prefix is already stripped by _authorize() above.
        if self.path.split("?", 1)[0] == "/api/chart":
            return self._handle_chart_api()
        # /api/band?ticker=..  — FnGuide PER/PBR 밴드차트(KR 전용), 탭 lazy fetch.
        if self.path.split("?", 1)[0] == "/api/band":
            return self._handle_band_api()
        # /api/technical?ticker=..[&run=1] — 기술 분석 탭. 지표(무료) + run=1 시
        # 강세/약세 토론(Gemini 1콜, cost-gated, 캐시). 탭 클릭/실행버튼 lazy fetch.
        if self.path.split("?", 1)[0] == "/api/technical":
            return self._handle_technical_api()
        # /api/vlab?ticker=.. — 가치평가 랩 탭(결정적 DCF·역DCF·몬테카를로·
        # 풋볼필드). 무료·LLM 0. 탭 클릭 lazy fetch.
        if self.path.split("?", 1)[0] == "/api/vlab":
            return self._handle_vlab_api()
        # /api/longfin?ticker=.. — 10년 재무 탭(공시 원본, 무과금)
        if self.path.split("?", 1)[0] == "/api/longfin":
            return self._handle_longfin_api()
        # /api/quarterly?ticker=..[&run=1] — 분기실적 탭(KR). DART 분기 숫자·
        # 인포그래픽(무료) + run=1 시 성장동력/리스크 요약(Gemini 1콜, 분기당
        # 1회 캐시). technical 과 동일 비용 게이트.
        if self.path.split("?", 1)[0] == "/api/quarterly":
            return self._handle_quarterly_api()
        # /api/usdkrw · usdjpy · usdcny · usdeur · usdgbp · usdchf — 환율
        # 실시간(네이버 marketindex, 30초 캐시 내장). 유동성 보드가 FRED
        # DEX*(1영업일 지연) 최신값을 실시간으로 덮는 용(사용자 2026-07-02
        # '환율은 네이버같은곳에서 실시간으로', 2026-07-14 엔·위안 1차 +
        # 유로·파운드·스위스프랑 2차 확장 — 대만달러는 FRED 미수록이라 히스토리
        # 없이 추가했으나 사용자 요청으로 제외).
        _fx_route = self.path.split("?", 1)[0]
        if _fx_route.startswith("/api/") and _fx_route[5:] in self._FX_SOURCE:
            return self._handle_fx_api(_fx_route[5:])
        # /api/vix · btcusd · ethusd — 유동성 보드 실시간 오버레이 확장
        # (환율과 같은 패턴, live_quote 참조).
        if _fx_route.startswith("/api/") and _fx_route[5:] in _LIVE_SOURCE:
            self._json_ok(live_quote(_fx_route[5:]))
            return
        # /api/quote?ticker=..[&full=1]  — live numbers for the detail page.
        # LIGHT (default): price-derived multiples + consensus + 52주 + 이평
        # (yfinance .info, KR KIS-first). FULL: re-snapshot heavy panes.
        if self.path.split("?", 1)[0] == "/api/quote":
            return self._handle_quote_api()
        # /api/live_pct?t=A,B — 종목명 옆 실시간 등락(보유종목 News · 국가별 종목 표). 네트워크 0(SWR).
        if self.path.split("?", 1)[0] == "/api/live_pct":
            return self._handle_live_pct()
        # /api/command_result?id=<hex> — 대시보드 명령 콘솔 결과 폴링.
        if self.path.split("?", 1)[0] == "/api/command_result":
            return self._handle_command_result()
        # /earnings — monthly earnings calendar page (Finnhub).
        raw = self.path.split("?", 1)[0]
        if raw == "/earnings":
            return self._handle_earnings()
        # /earnings_week — 주간 어닝 캘린더(미국, 사용자 2026-10-28).
        if raw == "/earnings_week":
            return self._handle_earnings_week()
        # /theme · /highlow — 테마별 시세 · 상한가/하한가 (Naver, on-demand)
        if raw in ("/theme", "/highlow"):
            return self._handle_naver_page(raw)
        # /usindustry · /ushighlow · /usmovers · /usprepost — 미국 업종별 시세 · 52주
        # 신고가/신저가 · 급등급락 TOP30 (KR 미러 — 사용자 2026-06-10/12)
        if raw in ("/usindustry", "/ushighlow", "/usmovers", "/usprepost"):
            return self._handle_us_page(raw)
        # /twhighlow — 대만 상한가/하한가 (TWSE) · /tw52 — 52주 신고가/신저가
        # (yfinance 유니버스 백그라운드, 사용자 2026-06-13 Phase 2)
        if raw in ("/twhighlow", "/tw52"):
            return self._handle_tw_page(raw)
        # /jp52 /hk52 /kr52 /cn52 — JP/HK/KR/CN 52주 신고가/신저가
        # (CN 재도입 2026-06-17 '중국도 같은 방식으로', peer-only·슬롯 :30)
        if raw in ("/jp52", "/hk52", "/kr52", "/cn52", "/eu52"):
            return self._handle_intl_page(raw)
        # /hkmovers /jpmovers /cnmovers — JP/CN/HK 급등·급락 (네이버 worldstock +
        # yfinance 업종, 미국 미러, 사용자 2026-06-13 '중국·홍콩·일본은 미국따라')
        if raw in ("/hkmovers", "/jpmovers", "/cnmovers", "/eumovers"):
            return self._handle_intl_movers(
                {"/hkmovers": "HK", "/jpmovers": "JP", "/cnmovers": "CN_A", "/eumovers": "EU"}[raw])
        # /nxt — KR NXT 장전·장후 외국인·기관 수급 (네이버 trendForeignOrg, 2026-06-14)
        if raw == "/nxt":
            return self._handle_simple_page(
                "bot.nxt_pages", "render_nxt_page")
        # /krprepost — KR 장전·장후 시간외(단일가) 가격 급등·급락 TOP30 (네이버
        # overMarketPriceInfo, 2026-06-16). NXT 수급(/nxt)과 별개 — 이건 '가격'.
        # ⚠️ 2026-09-17: 거래소별로 잠깐 두었던 `/krafter`(KRX 장후)를 **뺐다**
        # — 시간외 블록이 하나뿐이라 두 경로가 같은 목록을 냈다(#373b·#375).
        if raw == "/krprepost":
            return self._handle_simple_page(
                "bot.intl_pages", "render_kr_prepost_page")
        # /krvolume — KR 거래량 상위 (네이버 실시간 랭킹 형식, 2026-09-16).
        if raw == "/krvolume":
            return self._handle_simple_page(
                "bot.naver_pages", "render_kr_volume_page")
        # /jphighlow — 일본 상한가/하한가 (구 경로, jpmovers 로 대체 — 캐시 링크 호환)
        if raw == "/jphighlow":            return self._handle_jp_stop()
        # /trade[/...] — 한국 수출입(trade) 대시보드 리버스 프록시
        if raw == "/trade" or raw.startswith("/trade/"):
            return self._handle_trade_proxy()
        # /lookup/<TICKER> — lightweight stock overview page (on-demand).
        if raw.startswith("/lookup/"):
            return self._handle_lookup()
        # /api/lookup_detail — 지연로딩: lookup shell 이 비동기로 받는 무거운 detail
        if raw == "/api/lookup_detail":
            return self._handle_lookup_detail()
        if raw.startswith("/api/search"):
            return self._handle_search_api()
        if raw == "/api/favorites":
            return self._handle_favorites_get()
        if raw == "/api/important":
            return self._handle_important_get()
        if raw == "/api/calls":
            return self._handle_calls_get()
        if raw == "/api/earn_card":
            return self._handle_earn_card()
        if raw in ("/api/notes", "/api/note_docs", "/api/ticker_flow", "/api/my_day"):
            return self._handle_notes(raw)
        if raw == "/api/compare":
            return self._handle_compare()
        if raw == "/api/targets":
            return self._handle_targets()
        if raw == "/api/idea_jobs":
            return self._handle_idea()
        if raw == "/api/lab_jobs":
            return self._handle_lab()
        if raw == "/api/data_qa":
            return self._handle_data_qa_get()
        if raw == "/api/expert_qa":
            return self._handle_expert_qa_get()
        if raw == "/api/tw_revenue":
            return self._handle_tw_revenue()
        if raw == "/api/quarter_report":
            return self._handle_quarter_report()
        if raw == "/api/watch":
            return self._handle_watch(None)
        return self._serve_static_with_gzip("GET")

    def do_HEAD(self):
        if not self._authorize():
            return
        return self._serve_static_with_gzip("HEAD")

    def _serve_static_with_gzip(self, method: str) -> None:
        """정적 파일 서빙 + gzip(전송량 5~10x↓, GET 만). no-cache 는 end_headers
        오버라이드가 이미 주입하므로 여기선 Content-Encoding/Vary 만 추가. HEAD·
        gzip 미지원·소형·비대상 MIME 는 무압축 pass-through(동작 동일). HEAD 는 본문이
        없고 GET 과 Content-Length 불일치를 피하려 항상 pass-through(압축 안 함)."""
        if method == "HEAD" or "gzip" not in self.headers.get("Accept-Encoding", ""):
            return super().do_HEAD() if method == "HEAD" else super().do_GET()
        # 스크립트를 붙이는 쪽(이 코드)이 바뀌면 파일이 그대로여도 다시 보내야 한다 — 브라우저가 들고 있는 옛 판에 "안 바뀜" 이라 답하지 않는다
        if self.path.split("?", 1)[0].endswith((".html", "/")) and _older_than_process(self.headers.get("If-Modified-Since")):
            del self.headers["If-Modified-Since"]
        orig = self.wfile
        buf = _CapturingWFile()
        self.wfile = buf
        try:
            super().do_GET()
        finally:
            self.wfile = orig
        header_bytes, body = buf.split()
        mime = _pick_content_type(header_bytes)
        if mime == "text/html" and body:
            body = table_sort.inject(body)
            header_bytes = _patch_headers(header_bytes, content_length=len(body), add={})
        gzippable = (mime is not None
                     and any(mime.startswith(p) for p in _GZIP_MIME_PREFIXES)
                     and len(body) >= _GZIP_MIN_BYTES)
        if gzippable:
            gz = gzip.compress(body)
            orig.write(_patch_headers(
                header_bytes, content_length=len(gz),
                add={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"}) + gz)
        else:
            orig.write(header_bytes + body)

    def do_POST(self):
        if not self._authorize():
            return
        if self.path == "/api/important":
            return self._handle_important_post()
        if self.path == "/api/memo":
            return self._handle_memo_post()
        if self.path == "/api/reminder":
            return self._handle_reminder_post()
        if self.path == "/api/vc_suppress":
            return self._handle_vc_suppress_post()
        if self.path == "/api/gics_decision":
            return self._handle_gics_decision_post()
        if self.path == "/api/favorite_add":
            return self._handle_favorite_add()
        if self.path == "/api/favorite_remove":
            return self._handle_favorite_remove()
        if self.path == "/api/favorite_reorder":
            return self._handle_favorite_reorder()
        if self.path == "/api/favorite_star":
            return self._handle_favorite_star()
        if self.path == "/api/screener_delete":
            return self._handle_screener_delete()
        if self.path == "/api/daily_byte_delete":
            return self._handle_daily_byte_delete()
        if self.path == "/api/blog_delete":
            return self._handle_blog_delete()
        if self.path == "/api/kg_approve":
            return self._handle_kg_approve(all_pending=False)
        if self.path == "/api/kg_approve_all":
            return self._handle_kg_approve(all_pending=True)
        if self.path == "/api/realestate_delete":
            return self._handle_simple_delete(
                "realestate_archive", r"^\d{6}_[a-zA-Z0-9_]{1,40}\.json$",
                "regenerate_realestate_index")
        if self.path == "/api/cheongyak_delete":
            # 청약 기록은 부동산 대시보드에 실린다(단독 페이지 제거, 2026-08-20).
            return self._handle_simple_delete(
                "cheongyak_archive", r"^\d{6}_[a-zA-Z0-9_]{1,40}\.json$",
                "regenerate_realestate_index")
        if self.path == "/api/screen_delete":
            return self._handle_simple_delete(
                "screen_archive", r"^\d{6}_[a-f0-9]{1,20}\.json$",
                "regenerate_screen_index")
        if self.path == "/api/portfolio_send":
            return self._handle_portfolio_send()
        if self.path == "/api/run":
            return self._handle_run()
        if self.path == "/api/calls_do":
            return self._handle_calls_post()
        if self.path == "/api/note_do":
            return self._handle_notes(None)
        if self.path == "/api/idea":
            return self._handle_idea()
        if self.path in ("/api/lab_make", "/api/lab_remove"):
            return self._handle_lab()
        if self.path in ("/api/data_ask", "/api/data_qa_delete"):
            return self._handle_data_qa_post()
        if self.path in ("/api/expert_ask", "/api/expert_qa_delete"):
            return self._handle_expert_post()
        if self.path in ("/api/watch_add", "/api/watch_del", "/api/watch_auto", "/api/watch_hist_del"):
            return self._handle_watch(self.path)
        if self.path != "/api/delete":
            self.send_error(404, "Not Found")
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            date = payload.get("date") or ""
            ticker = (payload.get("ticker") or "").upper()
            if not _DATE_RE.match(date):
                raise ValueError(f"invalid date: {date!r}")
            if not _TICKER_RE.match(ticker):
                raise ValueError(f"invalid ticker: {ticker!r}")

            day_dir = (_ARCHIVE_ROOT / date).resolve()
            # Path traversal guard: day_dir MUST be a direct child of the
            # archive root after resolve(). A crafted "date" like
            # "../../etc" would have been rejected by _DATE_RE already,
            # but the resolve()+relative_to() check is the belt+suspenders.
            try:
                day_dir.relative_to(_ARCHIVE_ROOT)
            except ValueError:
                raise ValueError("path escape attempt")

            deleted: list[str] = []
            for ext in (".json", ".html"):
                f = day_dir / f"{ticker}{ext}"
                if f.exists() and f.is_file():
                    f.unlink()
                    deleted.append(f.name)

            if not deleted:
                raise ValueError(f"no archive entry for {date}/{ticker}")

            # Refresh index / errors / detail listings so the deleted
            # card disappears on the next page load (and the stats
            # cards / accuracy denominator rebuild without it).
            try:
                regenerate_index()
            except Exception as exc:
                log.warning("delete: regen failed (file removal still applied): %s", exc)

            log.info("delete: %s/%s removed (%s)", date, ticker, ", ".join(deleted))
            self._reply_json(200, {"ok": True, "deleted": deleted})
        except ValueError as exc:
            log.warning("delete: bad request — %s", exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("delete: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_simple_delete(self, subdir: str, filename_re: str,
                              regen_fn: str | tuple[str, ...]) -> None:
        """Generic per-run JSON archive delete under ~/.tradingagents/<subdir>/
        YYYY-MM-DD/<filename>. Validates date + filename (path-traversal
        guard) then unlinks + calls bot.dashboard.<regen_fn>(). Used by
        /api/realestate_delete (and future archive surfaces).

        regen_fn 은 **여러 개**일 수 있다 — 같은 레코드를 두 화면이 읽으면
        하나만 다시 그렸을 때 다른 쪽에 지운 카드가 남는다(실수 #27)."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            date = payload.get("date") or ""
            filename = payload.get("filename") or ""
            if not _DATE_RE.match(date):
                raise ValueError(f"invalid date: {date!r}")
            import re as _re_g
            if not _re_g.match(filename_re, filename):
                raise ValueError(f"invalid filename: {filename!r}")
            from pathlib import Path as _P
            archive_root = _P.home() / ".tradingagents" / subdir
            date_dir = (archive_root / date).resolve()
            try:
                date_dir.relative_to(archive_root.resolve())
            except ValueError:
                raise ValueError("path escape attempt")
            target = date_dir / filename
            if not target.exists() or not target.is_file():
                raise ValueError(f"no entry for {date}/{filename}")
            target.unlink()
            try:
                import importlib
                _dash = importlib.import_module("bot.dashboard")
                for _fn in ((regen_fn,) if isinstance(regen_fn, str) else regen_fn):
                    getattr(_dash, _fn)()
            except Exception as exc:
                log.warning("%s: regen failed (file removed): %s", regen_fn, exc)
            log.info("simple_delete[%s]: %s/%s removed", subdir, date, filename)
            self._reply_json(200, {"ok": True, "deleted": [filename]})
        except ValueError as exc:
            log.warning("simple_delete[%s]: bad request — %s", subdir, exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("simple_delete[%s]: unexpected failure", subdir)
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_screener_delete(self) -> None:
        """POST /api/screener_delete body: {"date": "YYYY-MM-DD",
        "filename": "HHMMSS_slug.json"}. Removes the archive JSON file
        and regenerates screener.html. Mirror of /api/delete but for the
        per-run JSON archive at ~/.tradingagents/screener_archive/."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            date = payload.get("date") or ""
            filename = payload.get("filename") or ""
            if not _DATE_RE.match(date):
                raise ValueError(f"invalid date: {date!r}")
            # Filename must match HHMMSS_<slug>.json — path traversal guard.
            import re as _re_scr
            if not _re_scr.match(r"^\d{6}_[a-zA-Z0-9_]{1,60}\.json$", filename):
                raise ValueError(f"invalid filename: {filename!r}")

            from pathlib import Path as _P
            archive_root = _P.home() / ".tradingagents" / "screener_archive"
            date_dir = (archive_root / date).resolve()
            try:
                date_dir.relative_to(archive_root.resolve())
            except ValueError:
                raise ValueError("path escape attempt")

            target = date_dir / filename
            if not target.exists() or not target.is_file():
                raise ValueError(f"no screener entry for {date}/{filename}")
            target.unlink()

            # Regen screener.html so the deleted card disappears.
            try:
                from bot.dashboard import regenerate_screener_index
                regenerate_screener_index()
            except Exception as exc:
                log.warning("screener_delete: regen failed (file removal still applied): %s", exc)

            log.info("screener_delete: %s/%s removed", date, filename)
            self._reply_json(200, {"ok": True, "deleted": [filename]})
        except ValueError as exc:
            log.warning("screener_delete: bad request — %s", exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("screener_delete: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_blog_delete(self) -> None:
        """POST /api/blog_delete {date, filename} — 블로그 아카이브 글 삭제
        + blog.html 재생성 (daily_byte_delete mirror, 사용자 2026-06-11)."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            date = payload.get("date") or ""
            filename = payload.get("filename") or ""
            if not _DATE_RE.match(date):
                raise ValueError(f"invalid date: {date!r}")
            import re as _re_bl
            if not _re_bl.match(r"^\d{6}_[0-9a-f]{4,16}\.json$", filename):
                raise ValueError(f"invalid filename: {filename!r}")
            from pathlib import Path as _P
            archive_root = _P.home() / ".tradingagents" / "blog_archive"
            date_dir = (archive_root / date).resolve()
            try:
                date_dir.relative_to(archive_root.resolve())
            except ValueError:
                raise ValueError("path escape attempt")
            target = date_dir / filename
            if not target.exists() or not target.is_file():
                raise ValueError(f"no blog entry for {date}/{filename}")
            target.unlink()
            try:
                from bot.dashboard import regenerate_blog_index
                regenerate_blog_index()
            except Exception as exc:
                log.warning("blog_delete: regen failed (file removed): %s", exc)
            log.info("blog_delete: %s/%s removed", date, filename)
            self._reply_json(200, {"ok": True, "deleted": [filename]})
        except ValueError as exc:
            log.warning("blog_delete: bad request — %s", exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("blog_delete: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_kg_approve(self, *, all_pending: bool) -> None:
        """POST /api/kg_approve {company,relation,target} (개별반영) ·
        /api/kg_approve_all {} (전체반영) — 관계후보 승인(런타임, 커밋 불요).
        취급품목 → 런타임 reinforce 오버레이(수출입 레퍼런스북 즉시 병합) + 큐 '등재',
        그 외 → '승인'. blog.html 재생성. (사용자 2026-06-24 대시보드 반영 버튼)."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length < 0 or length > 2048:
                raise ValueError("oversized request body")
            payload = json.loads(self.rfile.read(length)) if length else {}
            from trade import kg_candidates as _kg
            if all_pending:
                res = _kg.approve_candidates(all_pending=True)
            else:
                co = str(payload.get("company") or "").strip()
                rel = str(payload.get("relation") or "").strip()
                tgt = str(payload.get("target") or "").strip()
                if not (co and rel and tgt):
                    raise ValueError("company/relation/target required")
                res = _kg.approve_candidates(keys=[(co, rel, tgt)])
            try:
                from bot.dashboard import (regenerate_blog_index,
                                           regenerate_valuechain_index)
                regenerate_blog_index()
                regenerate_valuechain_index()
            except Exception as exc:
                log.warning("kg_approve: dashboard regen failed: %s", exc)
            log.info("kg_approve: all=%s → %s", all_pending, res)
            self._reply_json(200, {"ok": True, **res})
        except ValueError as exc:
            log.warning("kg_approve: bad request — %s", exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("kg_approve: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_daily_byte_delete(self) -> None:
        """POST /api/daily_byte_delete body: {"date": "YYYY-MM-DD",
        "filename": "HHMMSS_daily_byte.json"}. Removes the archive JSON and
        regenerates daily_byte.html. Mirror of /api/screener_delete."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            date = payload.get("date") or ""
            filename = payload.get("filename") or ""
            if not _DATE_RE.match(date):
                raise ValueError(f"invalid date: {date!r}")
            import re as _re_db
            if not _re_db.match(r"^\d{6}_[a-zA-Z0-9_]{1,60}\.json$", filename):
                raise ValueError(f"invalid filename: {filename!r}")

            from pathlib import Path as _P
            archive_root = _P.home() / ".tradingagents" / "daily_byte_archive"
            date_dir = (archive_root / date).resolve()
            try:
                date_dir.relative_to(archive_root.resolve())
            except ValueError:
                raise ValueError("path escape attempt")

            target = date_dir / filename
            if not target.exists() or not target.is_file():
                raise ValueError(f"no daily_byte entry for {date}/{filename}")
            # 임베드 인포그래픽 PNG 도 함께 삭제 (orphan 방지). JSON 의 png
            # 상대경로(archive/ 기준)를 읽어 검증 후 unlink.
            try:
                rec = json.loads(target.read_text(encoding="utf-8"))
                png_rel = (rec.get("png") or "").strip()
                if _re_db.match(r"^daily_byte_img/[\w.\-]+\.png$", png_rel):
                    png_file = (_ARCHIVE_ROOT / png_rel).resolve()
                    if png_file.relative_to(_ARCHIVE_ROOT.resolve()) and png_file.is_file():
                        png_file.unlink()
            except Exception as exc:
                log.warning("daily_byte_delete: png cleanup skipped: %s", exc)
            target.unlink()

            try:
                from bot.dashboard import regenerate_daily_byte_index
                regenerate_daily_byte_index()
            except Exception as exc:
                log.warning("daily_byte_delete: regen failed (file removal still applied): %s", exc)

            log.info("daily_byte_delete: %s/%s removed", date, filename)
            self._reply_json(200, {"ok": True, "deleted": [filename]})
        except ValueError as exc:
            log.warning("daily_byte_delete: bad request — %s", exc)
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("daily_byte_delete: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_band_api(self) -> None:
        """FnGuide PER/PBR 밴드차트 데이터(KR 전용). 모듈이 12h 디스크 캐시하므로
        여기선 검증·위임만. Read-only GET — _authorize() 게이트 통과분."""
        import urllib.parse as _uparse
        try:
            qs = _uparse.urlparse(self.path).query
            ticker = (_uparse.parse_qs(qs).get("ticker", [""])[0] or "").strip().upper()
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return
            from bot.singleflight import once as _once
            # ⚠️ 비-KR 은 FnGuide 가 못 준다(`cmp_cd` 가 6자리 국내코드) —
            # 예전엔 여기서 그냥 돌아섰다. 이제 **자체 PER 밴드**(가격 이력 ×
            # EPS 이력)를 만들어 표 + **차트**로 준다(사용자 2026-08-22 "차트
            # 아니라 표도 괜찮아" → "외국종목도 PER 밴드차트 만들수 있으면").
            # 미국은 EDGAR 10년, 그 외는 yfinance. PBR 은 BPS 이력이 없어 안
            # 만든다(사용자 "PBR 은 안해도 돼").
            # ⚠️ 어느 원천을 쓰는지는 `band_source.resolve` **한 곳**이 정한다
            # — 여기 인라인으로 두면 감사가 화면과 다른 경로를 재게 된다
            # (2026-08-23 실측: 감사가 국내를 `yf-a 관측 4개` 로 판정, 화면은
            # FnGuide 관측 49개, #35).
            from bot.band_source import is_kr as _is_kr, resolve as _resolve
            if not _is_kr(ticker):
                snap = None
                try:
                    import bot.stock_snapshot as _ss
                    snap = _ss.collect_stock_snapshot(ticker)
                except Exception as exc:                       # noqa: BLE001
                    log.debug("band_api: 스냅샷 생략 %s: %s", ticker, exc)
                _got = _once(f"perband:{ticker}",
                             lambda: _resolve(ticker, snap))
                tbl, why = _got.get("per"), _got.get("why")
                if not tbl:
                    # **왜** 없는지 말한다 — 침묵이 최악이다(#43). 사유는
                    # 경우마다 다르므로 하나로 단정하지 않는다(#50·#129).
                    self._reply_json(200, {
                        "ok": False,
                        "error": why or "PER 밴드를 만들 재료가 부족합니다."})
                    return
                # 차트는 표와 **같은 rows** 에서 나온다 — 갈라질 수 없다(#38).
                ch = tbl.get("chart")
                self._reply_json(200, {
                    "ok": True, "per_table": tbl,
                    "band": ({"per": ch, "pbr": None,
                              "csym": tbl.get("csym") or "$"} if ch else None)})
                return
            # 같은 티커의 밴드 요청이 동시에 두 번 들어온다(2026-08-21 실측:
            # 376300.KQ 2116ms / 1982ms 동시). 하나만 돌린다 — 원본 밴드와
            # 표를 **한 비행**으로 묶는다(예전엔 키가 둘이라 따로 돌았다).
            _got = _once(f"perband:{ticker}", lambda: _resolve(ticker))
            data = _got.get("raw")
            if not data:
                self._reply_json(200, {"ok": False,
                                       "error": _got.get("why") or "no data"})
                return
            # ⚠️ KR 도 밴드 **차트만** 주고 표는 없었다 — 사용자 2026-08-22
            # "한국꺼도 Band 만 만들지말고 같은 탭에 표도" → PBR 도 같은 구성
            # 으로 PER 밑에. FnGuide 가 준 밴드선·주가를 그대로 되뽑으므로
            # 자체계산은 없고, 현재 배수용 **현재가 1콜**만 붙는다.
            # 표에도 라이브 시세가 붙으므로(현재 배수) 동시 요청을 하나로
            # 묶는다 — 밴드 payload 는 12h 캐시라 표만 두 번 도는 걸 막는다.
            _t = (_got.get("per"), _got.get("pbr"))
            # ⚠️ y축 통화는 **payload 에 실어** 보낸다 — 화면 기본값('₩')에
            # 기대면 그 기본값이 바뀌는 날 국내 축이 조용히 틀린다(#55).
            from bot.per_band import currency_symbol as _cs
            self._reply_json(200, {
                "ok": True, "band": {**data, "csym": _cs(ticker)},
                "per_table": _t[0], "pbr_table": _t[1]})
        except Exception as exc:
            log.warning("band_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "internal"})

    def _handle_quarterly_api(self) -> None:
        """분기실적 탭(KR 전용). ?ticker= → DART 분기 숫자 + 인포그래픽 PNG
        (무료). &run=1 → 성장동력/리스크 요약(Gemini 1콜, 분기 보고서 단위
        캐시라 같은 분기 재조회는 무과금). Read-only GET — _authorize() 게이트
        통과분. _handle_technical_api 패턴 mirror."""
        import time
        import urllib.parse as _uparse
        try:
            qs = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            ticker = (qs.get("ticker", [""])[0] or "").strip().upper()
            run = qs.get("run", ["0"])[0] == "1"
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return
            from bot.market import detect_market as _dm
            from bot.quarterly_infographic import SUPPORTED_MARKETS as _SM
            _mkt = _dm(ticker)
            if _mkt not in _SM:
                self._reply_json(200, {"ok": False,
                                       "error": "분기 손익 데이터 미지원 시장"})
                return
            # 시총·PER 은 **이미 수집된 스냅샷이 있을 때만** 사용한다.
            # collect_stock_snapshot 은 cold 면 yfinance 직렬 수집으로 10~30초가
            # 걸려(이 파일 상단 주석 참조) 무료 탭-오픈 경로를 막는다 —
            # 120초 in-process 캐시가 warm 일 때만 읽고(상세 페이지를 방금
            # 렌더했으면 warm), cold 면 건너뛴다(스냅샷 전용 필드인
            # forwardEps 만 '—'로 빠질 뿐 분기 숫자·차트·시총은 정상).
            # ⚠️ 옛 게이트에 있던 `run` 항은 뺐다 — 성장동력·리스크가 탭
            # 열자마자 자동 실행되도록 바뀌어(사용자 2026-08-16) run 이 늘
            # 1 이라, 그대로 두면 모든 탭-오픈이 cold 수집 10~30초를 탄다.
            # 시총·주가는 이제 quarterly_infographic 이 라이브로 직접 받는다.
            snap = None
            _t_snap0 = time.time()
            try:
                import bot.stock_snapshot as _ss
                with _ss._SNAP_CACHE_LOCK:
                    ent = _ss._SNAP_CACHE.get(ticker)
                    warm = bool(ent and (time.time() - ent[0]) < _ss._SNAP_CACHE_TTL)
                # 비-KR 은 스냅샷이 **유일한 데이터 소스**(yfinance 분기 손익)라
                # warm 게이트가 곧 '데이터 없음'이 된다 → 항상 수집한다.
                if warm or _mkt != "KR":
                    snap = _ss.collect_stock_snapshot(ticker)
            except Exception as exc:
                log.debug("quarterly_api: snapshot skipped — %s", exc)
            _t_snap = time.time() - _t_snap0
            from bot import quarterly_infographic as _qi
            from bot.singleflight import once as _once
            _t0 = time.time()
            # ⚠️ 같은 티커의 분기실적 요청이 **같은 밀리초에 두 번** 들어온다
            # (2026-08-21 실측: USDE 10325ms / 10327ms). DART 조회·렌더가
            # 통째로 두 번 돈다 — 하나만 돌리고 결과를 나눠 준다.
            # LLM 실행 여부(run)가 다르면 다른 작업이므로 키에 포함한다.
            res = _once(f"quarterly:{ticker}:{int(bool(run))}",
                        lambda: _qi.get_or_render(ticker, snap, run_llm=run))
            # 이번 실행 비용 — 종목분석(archive 의 cost_krw 스탬프)과 동일
            # 방식·동일 sink(usage.jsonl). 무료 경로(run=0)는 LLM 콜이 없어
            # 0 이 정상. 사용자 2026-08-16 '할때마다 얼마인지'.
            run_cost_krw = 0
            try:
                from bot.usage_tracker import sum_subsystem_cost_krw
                run_cost_krw = sum_subsystem_cost_krw(
                    "quarterly_infographic", _t0)
            except Exception as exc:
                log.debug("quarterly_api: cost stamp skipped — %s", exc)
            if not res.get("ok"):
                # ⚠️ 실패해도 **어디서 시간이 갔는지**는 남겨야 한다 —
                # 조용히 끝나면 실패한 요청만 영원히 미계측이다(#54).
                try:
                    _qk = _qi.timing_key(ticker, run)
                    _qi._RENDER_TIMING.set(_qk, "h.snapshot", _t_snap)
                    _s2 = _qi.last_render_timing(ticker, run)
                    if _s2:
                        log.info("quarterly-timing %s %s (실패)", ticker,
                                 " ".join(f"{k}={v}s" for k, v in _s2.items()))
                except Exception:                              # noqa: BLE001
                    pass
                res = dict(res)
                res["cost_krw"] = run_cost_krw
                self._reply_json(200, res)
                return
            payload = res.get("payload") or {}
            img = res.get("image")
            # 📦 제품 표 + 🏭 가동률 표 — **핸들러가 직접 하는 일**이라
            # `get_or_render` 밖이다. 2026-08-22 실측: quarterly-timing 이
            # total=58.4s 인데 요청은 115초였고, 그 57초가 무엇인지 로그가
            # 답하지 못했다(#44 '기준 미기록'의 계측판).
            _t_ph = time.time()
            _prod_html = _production_html(ticker, payload)
            _t_ph = time.time() - _t_ph
            try:      # ⚠️ `_RENDER_TIMING.start` 가 렌더 시작에 지우므로
                      # 핸들러 단계는 **끝난 뒤에** 심는다(#69)
                _qk = _qi.timing_key(ticker, run)
                _qi._RENDER_TIMING.set(_qk, "h.snapshot", _t_snap)
                _qi._RENDER_TIMING.set(_qk, "h.production_html", _t_ph)
                _st = _qi.last_render_timing(ticker, run)
                if _st:
                    log.info("quarterly-timing %s %s", ticker,
                             " ".join(f"{k}={v}s" for k, v in _st.items()))
            except Exception:                                  # noqa: BLE001
                pass
            out = {
                "ok": True,
                # 아카이브 루트가 정적 서빙되므로 상대경로만 넘기면 된다
                # (프런트가 NOAH_BASE 를 붙임). 렌더 실패 시 None → 표 폴백.
                # ?v=mtime — AI 카드 생성 후 같은 파일명으로 다시 그리므로,
                # 캐시 버스터가 없으면 브라우저가 생성 전 이미지를 계속
                # 보여준다(유료 실행이 반영 안 된 것처럼 보임).
                "image_url": (f"quarterly_infographic_img/{Path(img).name}"
                              f"?v={int(Path(img).stat().st_mtime)}"
                              if img else None),
                "table_html": ("" if img else _qi.table_html(payload)),
                # 이미지가 없으면 **왜** 없는지 화면이 말해야 한다 — 옛 문구는
                # 무조건 "서버 한글 폰트 미설치" 라 폰트가 멀쩡한데 다른 이유로
                # 실패한 경우까지 오진했다(사용자 2026-08-18 LPK.DE).
                "render_note": ("" if img else _render_note()),
                # 📦 주요 제품 및 서비스 + 🏭 생산능력·생산실적·가동률 표.
                # DART 정기보고서 본문 표를 원본 구조 그대로. KR 전용(원천이
                # DART), 없으면 빈 문자열이라 프런트가 섹션을 통째로 생략한다.
                "production_html": _prod_html,
                # 하단 조각(수주잔고·재고자산·TTM) = **별도 PNG**(2026-08-21).
                # 사용자 배치: [지표·차트] → 제품 표 → 가동률 표 →
                # [수주잔고·재고자산] → [성장동력 카드] → 출처·면책(HTML).
                # 표가 이 조각 위로 와야 해서 본 이미지를 둘로 나눴다.
                "image_bottom_url": (
                    f"quarterly_infographic_img/{Path(_ib).name}"
                    f"?v={int(Path(_ib).stat().st_mtime)}"
                    if (_ib := res.get("image_bottom")) else None),
                # 출처·면책 줄 = **HTML 최하단**(2026-08-21). PNG 안에 두면
                # 카드 조각보다 위로 올라가 면책이 마지막이 아니게 된다.
                "provenance": list(_qi.provenance_line(payload)),
                # 전체를 엮는 하나의 다크 컨테이너 스타일(사용자 2026-08-21
                # "중간에 흰색부분없이 하나의 검정테두리로 전체를 엮어줘").
                # 색은 인포그래픽 팔레트 단일 출처에서 온다(#38).
                "wrap_style": _wrap_style(),
                # 성장동력·리스크 카드 = **별도 PNG**(사용자 2026-08-20).
                "cards_image_url": (
                    f"quarterly_infographic_img/{Path(_ci).name}"
                    f"?v={int(Path(_ci).stat().st_mtime)}"
                    if (_ci := res.get("cards_image")) else None),
                "growth_risk": payload.get("growth_risk") or {"ok": False},
                "latest": (payload.get("quarters") or [{}])[-1].get("label"),
                "cached": res.get("cached"),
                # 성장동력·리스크는 DART 원문 전용 — 비-KR 은 프런트가
                # 버튼을 아예 숨긴다(누를 수 없는 버튼 노출 금지).
                "llm_supported": bool(payload.get("llm_supported")),
                "source_label": payload.get("source_label") or "",
                "cost_krw": run_cost_krw,
            }
            self._reply_json(200, out)
        except Exception as exc:
            log.warning("quarterly_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "internal"})

    def _handle_longfin_api(self) -> None:
        import urllib.parse as _uparse
        ticker = (_uparse.parse_qs(_uparse.urlparse(self.path).query).get("ticker", [""])[0] or "").strip().upper()
        if not _TICKER_RE.match(ticker):
            return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
        try:
            from bot.longfin_page import api
            from bot.singleflight import once
            self._reply_json(200, once(f"longfin:{ticker}", lambda: api(ticker)))
        except Exception as exc:
            log.warning("longfin_api: %s 실패", ticker, exc_info=True)
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_vlab_api(self) -> None:
        """가치평가 랩 탭. ?ticker= → {"ok", "html"}. 읽기 전용 GET.

        재료는 상세 페이지와 같은 스냅샷(`collect_stock_snapshot`, 120초 캐시 —
        상세를 방금 열었으면 warm)이고, 국내 EPS 는 밸류에이션 탭과 같은
        파생(`_derive_missing_multiples`)을 태운다(#239 같은 값은 같은 파생으로)."""
        import urllib.parse as _uparse
        try:
            qs = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            ticker = (qs.get("ticker", [""])[0] or "").strip().upper()
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return
            from bot.singleflight import once as _once
            from bot import valuation_lab as _vl

            def _build():
                import bot.stock_snapshot as _ss
                snap = _ss.collect_stock_snapshot(ticker)
                # 야후가 비어 네이버로 채운 스냅샷이면 그 사실을 계산 위에 밝힌다(#43)
                from html import escape as _esc
                stored_note = (f"ℹ️ {snap['info_source_note']}"
                               if snap and snap.get("info_source_note") else "")
                if not snap:
                    # 상세 페이지의 다른 탭과 같은 사다리 — 야후가 실패하면 직전
                    # 분석 스냅샷으로 폴백한다(build_live_quote 와 같은 순서, #38).
                    why = _ss.last_failure(ticker) or "사유 미기록"
                    from bot.dashboard import _load_stored_stock_info_dated as _lsd
                    from html import escape as _esc
                    snap, sdate = _lsd(ticker)
                    if not snap:
                        return {"ok": False, "error": (
                            f"종목 스냅샷을 받지 못했습니다 — {why}. 폴백할 저장 분석"
                            " 스냅샷도 없습니다(이 종목을 분석한 기록이 없음)")}
                    stored_note = (
                        f"⚠️ 실시간 스냅샷을 받지 못해({why}) 저장된 분석 스냅샷"
                        f"({sdate or '날짜 미상'}) 기준으로 계산했습니다 — 현재가·"
                        "재무가 그 시점 값입니다.")
                try:
                    from bot.dashboard import _derive_missing_multiples as _dmm
                    snap = _dmm(snap)
                except Exception as exc:                       # noqa: BLE001
                    log.debug("vlab_api: 파생 지표 건너뜀 %s: %s", ticker, exc)
                from datetime import datetime, timedelta, timezone
                now = datetime.now(timezone(timedelta(hours=9))).strftime(
                    "%Y-%m-%d %H:%M KST")
                try:
                    payload = _vl.build(snap, ticker)
                    html = _vl.render_html(payload, computed_at=now)
                    if stored_note:
                        html = (f'<div class="si-note">'
                                f"{_esc(stored_note)}</div>" + html)
                except Exception as exc:                       # noqa: BLE001
                    # 재료 모양이 예상과 다르면 사람 말로 갈래를 준다(#82).
                    log.warning("vlab_api: %s 계산 실패 — %s: %s", ticker,
                                type(exc).__name__, exc)
                    return {"ok": False, "error": "재무 스냅샷의 형식이 예상과 달라"
                            f" 계산하지 못했습니다({type(exc).__name__})"}
                return {"ok": True, "html": html}
            self._reply_json(200, _once(f"vlab:{ticker}", _build))
        except Exception as exc:
            log.warning("vlab_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "서버 오류 — 로그 확인"})

    def _handle_technical_api(self) -> None:
        """기술 분석 탭. ?ticker= → 검증 지표 세트(무료). &run=1 → 강세/약세 토론
        (Gemini 1콜, cost-gated, 티커+KST날짜 캐시). run 없으면 오늘 캐시분만 동봉
        (재과금 없음). Read-only GET — _authorize() 게이트 통과분."""
        import urllib.parse as _uparse
        try:
            qs = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            ticker = (qs.get("ticker", [""])[0] or "").strip().upper()
            run = qs.get("run", ["0"])[0] == "1"
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return
            from bot import technical_analysis as _ta
            ind = _ta.compute_indicators(ticker)
            if not ind:
                self._reply_json(200, {"ok": False, "error": "지표 데이터 없음"})
                return
            debate = _ta.run_debate(ticker, ind) if run else _ta.cached_debate(ticker)
            self._reply_json(200, {"ok": True, "indicators": ind, "debate": debate})
        except Exception as exc:
            log.warning("technical_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "internal"})

    def _handle_chart_api(self) -> None:
        """Serve an on-demand chart payload for a ticker / interval / range.
        Validates inputs, 1h disk-caches per (ticker, interval, range), and
        fetches via yfinance (free). Read-only GET — gated by _authorize()."""
        import time
        import urllib.parse as _uparse

        _VALID_INTERVALS = {"5m", "15m", "30m", "1h", "1d", "1wk", "1mo"}
        _VALID_RANGES = {"1d", "1wk", "1mo", "3mo", "6mo", "ytd", "1y", "3y", "5y", "max"}
        try:
            qs = _uparse.urlparse(self.path).query
            params = _uparse.parse_qs(qs)
            ticker = (params.get("ticker", [""])[0] or "").strip().upper()
            interval = (params.get("interval", ["1d"])[0] or "1d").strip()
            rng = (params.get("range", ["1y"])[0] or "1y").strip()
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return
            if interval not in _VALID_INTERVALS:
                interval = "1d"
            if rng not in _VALID_RANGES:
                rng = "1y"

            # 1h disk cache. Key is path-safe by construction (ticker passed
            # _TICKER_RE; interval/range are whitelisted literals).
            cache_dir = _ARCHIVE_ROOT.parent / "chart_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            safe = ticker.replace(".", "_").replace("-", "_")
            # Cache version — bump when fetch_chart_payload shape changes so
            # stale caches (e.g. pre-Bollinger/MACD payloads) are ignored.
            # v3: added last_price for ~15min-delayed intraday (2026-06-04).
            # v4: last_price now validated vs the close series (bad fast_info
            #     quote → last-close fallback) — drop v3 caches with the glitch.
            # v5: elliott(피보나치·파동 오버레이) + interval_fallback 안내 필드
            #     추가 (2026-07-29) — 옛 캐시엔 없어 배포 직후 오버레이가 안
            #     보이거나 폴백 안내가 빠지는 것 방지.
            # v6: ichimoku(일목균형표 5선 + 자체 확장 시간축 + 신호) · disparity
            #     (이격도 20/60 + 밴드) 필드 추가 (2026-07-31).
            # ⚠️ lite(기본 OFF 오버레이 생략)는 **다른 payload** 라 캐시 파일도
            # 따로. 같은 파일에 섞으면 첫 화면이 lite 를 굽고 그 뒤 5분간
            # 오버레이를 켜도 데이터가 없다.
            lite = (params.get("lite", ["0"])[0] == "1")
            cache_f = cache_dir / chart_cache_name(safe, interval, rng, lite)
            # TTL 5 min — last_price 가 장중 갱신되도록. yfinance 호출은
            # 종목당 5분당 1회 → 단일 채널 audience 면 무료한도 안전 (~2000/h).
            if (cache_f.exists()
                    and (time.time() - cache_f.stat().st_mtime) < _CHART_TTL):
                try:
                    self._reply_json(200, json.loads(cache_f.read_text("utf-8")))
                    return
                except Exception:
                    pass  # corrupt cache → refetch

            from bot.chart_data import (fetch_chart_payload,
                                        last_chart_timing, timing_key)
            from bot.singleflight import once as _once
            # ⚠️ 같은 요청이 **같은 밀리초에 두 번** 들어온다(2026-08-21 실측).
            # 디스크 캐시는 끝난 뒤에만 도와주므로 진행 중인 중복은 못 막는다
            # — 하나만 돌리고 결과를 나눠 준다.
            payload = _once(
                f"chart:{cache_f.name}",
                lambda: fetch_chart_payload(ticker, interval=interval,
                                            period=rng, lite=lite))
            try:                      # 어디서 시간이 나는지 같이 남긴다(#69)
                _st = last_chart_timing(timing_key(ticker, interval, rng,
                                                   lite))
                if _st:
                    log.info("chart-timing %s %s/%s%s %s", ticker, interval,
                             rng, " lite" if lite else "",
                             " ".join(f"{k}={v}s" for k, v in _st.items()))
            except Exception:                                  # noqa: BLE001
                pass
            if not payload:
                # 200 (not 404) so the client can distinguish "endpoint exists
                # but no data" from "endpoint missing (old server) → static 404".
                self._reply_json(200, {"ok": False, "error": "no data"})
                return
            body = {"ok": True, "chart": payload}
            try:
                cache_f.write_text(
                    json.dumps(body, ensure_ascii=False), encoding="utf-8"
                )
            except Exception:
                pass
            self._reply_json(200, body)
        except Exception as exc:
            log.warning("chart_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "internal"})

    def _handle_live_pct(self) -> None:
        """GET /api/live_pct?t=A,B,…[&fx=1][&fresh=초] — `live_pct.lookup` 그대로(요청 경로는 메모리만 읽고, 낡은 티커는
        뒤에서 받는다). `fx=1` 이면 원화 환율 전일대비(`fx_lookup`)도 싣는다. ₩0."""
        import urllib.parse as _uparse
        try:
            qs = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            raw = ",".join(qs.get("t", [])).split(",")
            from bot.live_pct import fx_lookup, fx_pending, lookup
            fr = qs.get("fresh", [""])[0]
            body = {"ok": True, **(lookup(raw, fresh=fr) if fr else lookup(raw))}   # fresh = 화면이 늦춘 간격(초)
            if qs.get("fx"):                       # 보유종목 News 해외 원화 손익 — 원화 환율 전일대비(메모리만)
                body["fx"] = fx_lookup()
                if not body["fx"]:                 # 빈 표 — 받는 중(재시작 직후)인지 못 받은 것인지 화면이 가르게
                    body["fx_pending"] = fx_pending()
            self._reply_json(200, body)
        except Exception as exc:                               # noqa: BLE001
            log.warning("live_pct API failed: %s: %s", type(exc).__name__, exc)
            self._reply_json(500, {"ok": False, "error": type(exc).__name__})

    def _handle_quote_api(self) -> None:
        """Serve a fresh live-quote payload for the detail page. LIGHT
        (default) returns pre-formatted price-derived numbers (yfinance
        .info + KR KIS-first), 5-min disk cache. FULL (?full=1) re-renders
        the heavy filing-/daily-cadence panes via collect_stock_snapshot,
        30-min cache. Read-only GET, gated by _authorize(). ₩0 — no LLM."""
        import time
        import urllib.parse as _uparse

        try:
            qs = _uparse.urlparse(self.path).query
            params = _uparse.parse_qs(qs)
            ticker = (params.get("ticker", [""])[0] or "").strip().upper()
            full = (params.get("full", ["0"])[0] or "0").strip() == "1"
            debug = (params.get("debug", ["0"])[0] or "0").strip() == "1"
            if not _TICKER_RE.match(ticker):
                self._reply_json(400, {"ok": False, "error": "bad ticker"})
                return

            # Diagnostic mode: probe every news/research/consensus source
            # and report per-source reachability. Auth-gated like the rest
            # of the dashboard. Gives a definitive "code vs key vs blocked
            # source" answer from production without ssh. Not cached.
            if debug:
                from bot.dashboard import diagnose_detail_sources
                self._reply_json(200, {"ok": True, "diagnose": diagnose_detail_sources(ticker)})
                return

            cache_dir = _ARCHIVE_ROOT.parent / "quote_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            safe = ticker.replace(".", "_").replace("-", "_")
            kind = "full" if full else "light"
            # ⚠️ 이름은 `_quote_cache_name` 한 곳 — 렌더러 버전과 DART 키 유무가
            # 둘 다 들어간다(아래 함수 설명).
            cache_f = cache_dir / _quote_cache_name(safe, kind)
            # FULL is slow-moving (filings quarterly, 수급 daily) → 4 h.
            # LIGHT is intraday → 5 min (matches the chart API cadence).
            ttl = _QUOTE_TTL[kind]  # FULL=4h, LIGHT=5min — 정리 루틴과 같은 값
            if cache_f.exists() and (time.time() - cache_f.stat().st_mtime) < ttl:
                try:
                    self._reply_json(200, json.loads(cache_f.read_text("utf-8")))
                    return
                except Exception:
                    pass  # corrupt cache → refetch

            # Stale cache for FULL → serve stale instantly + let client
            # background-refresh (stale-while-revalidate pattern).  Avoids
            # the 2-10 s wait on every page load for data that is quarterly.
            stale_body = None
            if full and cache_f.exists():
                try:
                    stale_body = json.loads(cache_f.read_text("utf-8"))
                    stale_body["stale"] = True  # signal to client JS
                except Exception:
                    pass
            force = (params.get("force", ["0"])[0] or "0").strip() == "1"
            if stale_body and not force:
                self._reply_json(200, stale_body)
                return

            from bot.dashboard import build_live_quote
            # force=1(수동 🔄 / stale 백그라운드 갱신)이면 120초 스냅샷 캐시도 우회
            # 해 진짜 신선 수집. 일반 cold 로드는 캐시 재사용(중복 스냅샷 제거).
            quote = build_live_quote(ticker, full=full, force_fresh=force)
            if not quote:
                # 200 (not 404) so an old server (no endpoint → static 404)
                # is distinguishable from "endpoint exists, no live data".
                self._reply_json(200, {"ok": False, "error": "no data"})
                return
            body = {"ok": True, "quote": quote}
            try:
                cache_f.write_text(
                    json.dumps(body, ensure_ascii=False), encoding="utf-8"
                )
            except Exception:
                pass
            self._reply_json(200, body)
        except Exception as exc:
            log.warning("quote_api: failed — %s", exc)
            self._reply_json(500, {"ok": False, "error": "internal"})

    def _handle_earnings(self) -> None:
        """GET /earnings[?month=YYYY-MM] — monthly earnings calendar page."""
        import urllib.parse as _ulp
        from datetime import date as _date
        try:
            qs = _ulp.parse_qs(_ulp.urlparse(self.path).query)
            month_str = (qs.get("month", [""])[0] or "").strip()
            if month_str and re.match(r"^\d{4}-\d{2}$", month_str):
                year, month = int(month_str[:4]), int(month_str[5:7])
                if not (1 <= month <= 12 and 2000 <= year <= 2099):
                    raise ValueError("invalid month")
            else:
                # 기본 달 = KST 오늘의 달 — 서버 로컬(UTC)이면 매달 1일 00~09시에 지난달이 열린다(규칙 10a).
                from datetime import datetime as _dtk, timezone as _tzk, timedelta as _tdk
                today = _dtk.now(_tzk(_tdk(hours=9))).date()
                year, month = today.year, today.month
            market = (qs.get("market", [""])[0] or "kr").strip().lower()
            if market not in ("kr", "us", "jp", "tw", "cn", "hk", "eu"):  # +intl(2026-06-13)
                market = "kr"
            from bot.earnings_calendar import render_page
            html = render_page(year, month, market)
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("earnings: failed — %s", exc)
            self.send_error(500, "internal error")

    def _handle_earnings_week(self) -> None:
        """GET /earnings_week[?week=YYYY-MM-DD] — 주간 어닝 캘린더(미국)."""
        # 연도 범위는 `render_page` 가 막는다(형제 `/earnings` 와 같은 2000~2099) —
        # 밖이면 오늘(ET) 주로 떨어진다.
        import urllib.parse as _ulp
        from datetime import date as _date
        try:
            qs = _ulp.parse_qs(_ulp.urlparse(self.path).query)
            wk = (qs.get("week", [""])[0] or "").strip()
            start = None
            if re.match(r"^\d{4}-\d{2}-\d{2}$", wk):
                try:
                    start = _date.fromisoformat(wk)
                except ValueError:
                    start = None
            from bot.earnings_weekly import render_page as _rw
            encoded = _rw(start).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("earnings_week: failed — %s", exc)
            self.send_error(500, "internal error")

    def _handle_trade_proxy(self) -> None:
        """GET /trade[/...] — 한국 수출입(trade) 대시보드 리버스 프록시.

        같은 VM 의 trade 백엔드(기본 127.0.0.1:8765/dashboard)로 포워드 →
        우리 도메인·인증 아래 통합(외부 IP:port 노출 제거). 인증은 TRADE_
        PROXY_AUTH(user:pass) env, 없으면 브라우저가 보낸 Authorization 전달
        (같은 자격증명 가정). 백엔드 다운 시 502 graceful. 사용자 2026-06-10.

        ⚠️ trade 대시보드 경로/자산/인증 구조 미검증(trade repo 세션 미추가)
        — 절대경로 /dashboard/ → /trade/ rewrite. 깨지면 TRADE_PROXY_BASE/
        AUTH env 또는 rewrite 보정 필요(직접 IP 링크는 폴백으로 동작)."""
        import base64
        import os
        import urllib.error as _ue
        import urllib.request as _ur
        base = os.environ.get("TRADE_PROXY_BASE",
                              "http://127.0.0.1:8765/dashboard")
        sub = self.path[len("/trade"):]
        # trade 페이지의 상대링크(예: href="market.html")가 /trade/ 밑으로
        # 흡수되면 trade 백엔드가 자기 인덱스를 돌려줘 '홈 눌렀는데 수출입'
        # 오작동(사용자 2026-06-11). 우리 루트 페이지명이면 밖으로 redirect.
        _leaf = sub.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
        if _leaf in _OUR_ROOT_PAGES:
            _pfx = f"/{_TOKEN}" if _TOKEN else ""
            self.send_response(302)
            self.send_header("Location", f"{_pfx}/{_leaf}")
            self.end_headers()
            return
        if sub == "":
            sub = "/"
        if not sub.startswith(("/", "?")):
            sub = "/" + sub
        url = _trade_upstream_url(base, sub)
        headers = {"User-Agent": "NOAH-trade-proxy/1.0",
                   "Accept": self.headers.get("Accept", "*/*")}
        ta = os.environ.get("TRADE_PROXY_AUTH")
        if ta:
            headers["Authorization"] = "Basic " + base64.b64encode(
                ta.encode()).decode()
        elif self.headers.get("Authorization"):
            headers["Authorization"] = self.headers["Authorization"]
        try:
            with _ur.urlopen(_ur.Request(url, headers=headers), timeout=25) as resp:
                body = resp.read()
                ctype = resp.headers.get("Content-Type", "text/html; charset=utf-8")
                status = resp.status
        except _ue.HTTPError as e:
            body = e.read() or b""
            ctype = e.headers.get("Content-Type", "text/html; charset=utf-8")
            status = e.code
        except Exception as exc:
            log.warning("trade proxy %s: %s", url, exc)
            self.send_error(502, "trade dashboard unavailable")
            return
        low = (ctype or "").lower()
        if any(t in low for t in ("html", "javascript", "css", "json")):
            body = _rewrite_trade_html(body, _TOKEN)
        # HTML 응답에 우리 nav 배너 주입 — 한국수출입 ↔ 홈·NOAH 연결(사용자
        # 2026-06-10 '메인보드·NOAH 분석대시보드 연결'). 토큰 prefix 포함
        # 절대경로라 trade 하위경로 무관. body 태그 직후 sticky 배너.
        if "html" in low:
            import re as _re
            _pfx = f"/{_TOKEN}" if _TOKEN else ""
            _banner = (
                '<div style="position:sticky;top:0;z-index:2147483647;'
                'background:#0d1117;color:#c9d1d9;padding:8px 14px;font-size:13px;'
                'border-bottom:1px solid #30363d;font-family:system-ui,-apple-system,sans-serif">'
                # onclick 강제 이동 — trade SPA 라우터가 클릭을 가로채
                # 자기 화면을 유지하던 것 차단(사용자 2026-06-11 '홈 눌러도
                # 수출입'). preventDefault 와 무관하게 location 직접 설정.
                f'<a href="{_pfx}/market.html" onclick="window.location.href=this.href;return false" style="color:#58a6ff;text-decoration:none;margin-right:16px">🌍 홈</a>'
                f'<a href="{_pfx}/index.html" onclick="window.location.href=this.href;return false" style="color:#58a6ff;text-decoration:none;margin-right:16px">🦉 종목분석</a>'
                '<span style="color:#8b949e">· 🌏 수출입</span></div>'
            ).encode("utf-8")
            m = _re.search(rb"<body[^>]*>", body, _re.IGNORECASE)
            if m:
                body = table_sort.inject(body[:m.end()] + _banner + body[m.end():])
            # <body> 없는 응답(industry_panel.html 등 lazy 프래그먼트, #455)엔 배너
            # 주입 안 함 — prepend 하면 탭 콘텐츠 안에 nav 가 중복 표시됨(사용자
            # 2026-06-16 '연결 대시보드 두번'). 풀페이지(<body> 보유)만 배너 1회.
        # 프록시 응답도 gzip — trade 페이지가 무압축으로 두 번(백엔드→프록시→브라우저)
        # 내려가던 것 해소(사용자 2026-06-28). 정적 서빙과 동일 기준.
        gz_ok = ("gzip" in self.headers.get("Accept-Encoding", "")
                 and any((ctype or "").lower().startswith(p)
                         for p in _GZIP_MIME_PREFIXES)
                 and len(body) >= _GZIP_MIN_BYTES)
        if gz_ok:
            body = gzip.compress(body)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if gz_ok:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_naver_page(self, raw: str) -> None:
        """GET /theme | /highlow — 테마별 시세 · 신고가/신저가 페이지."""
        try:
            from bot.naver_pages import render_highlow_page, render_theme_page
            html = render_theme_page() if raw == "/theme" else render_highlow_page()
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("naver_page %s: failed — %s", raw, exc)
            self.send_error(500, "internal error")

    def _handle_simple_page(self, module: str, func: str) -> None:
        """GET → module.func() (인자 없는 렌더) → HTML. /nxt 등 단순 페이지 공용."""
        try:
            import importlib
            html = getattr(importlib.import_module(module), func)()
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("simple_page %s.%s: failed — %s", module, func, exc)
            self.send_error(500, "internal error")

    def _handle_us_page(self, raw: str) -> None:
        """GET /usindustry | /ushighlow | /usmovers | /usprepost — 미국 업종별
        시세 · 52주 신고가/신저가 · 급등급락 TOP30 · 장전/장후 (KR 미러)."""
        try:
            from bot.us_pages import (render_us_highlow_page,
                                      render_us_industry_page,
                                      render_us_movers_page,
                                      render_us_prepost_page)
            html = (render_us_industry_page() if raw == "/usindustry"
                    else render_us_movers_page() if raw == "/usmovers"
                    else render_us_prepost_page() if raw == "/usprepost"
                    else render_us_highlow_page())
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("us_page %s: failed — %s", raw, exc)
            self.send_error(500, "internal error")

    def _handle_tw_page(self, raw: str) -> None:
        """GET /twhighlow — 상한가·하한가 (TWSE) · /tw52 — 52주 신고가·신저가."""
        try:
            from bot.tw_pages import (render_tw_highlow_page,
                                      render_tw_highlow52_page)
            html = (render_tw_highlow52_page() if raw == "/tw52"
                    else render_tw_highlow_page())
            encoded = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("tw_page %s: failed — %s", raw, exc)
            self.send_error(500, "internal error")

    def _handle_intl_page(self, raw: str) -> None:
        """GET /jp52 | /hk52 | /kr52 | /cn52 — JP/HK/KR/CN 52주 신고가·신저가."""
        try:
            from bot.intl_pages import render_intl_highlow52_page
            market = {"/jp52": "JP", "/hk52": "HK", "/kr52": "KR",
                      "/cn52": "CN_A", "/eu52": "EU"}[raw]
            encoded = render_intl_highlow52_page(market).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("intl_page %s: failed — %s", raw, exc)
            self.send_error(500, "internal error")

    def _handle_intl_movers(self, market: str) -> None:
        """GET /hkmovers — 홍콩 급등/급락 (무제한 시장, US 미러)."""
        try:
            from bot.intl_pages import render_intl_movers_page
            encoded = render_intl_movers_page(market).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("intl_movers %s: failed — %s", market, exc)
            self.send_error(500, "internal error")

    def _handle_jp_stop(self) -> None:
        """GET /jphighlow — 일본 상한가/하한가(ストップ高/安, TSE 制限値幅)."""
        try:
            from bot.intl_pages import render_jp_stop_page
            encoded = render_jp_stop_page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("jp_stop page: failed — %s", exc)
            self.send_error(500, "internal error")

    def _handle_favorites_get(self) -> None:
        """GET /api/favorites — return saved favorites list with current prices."""
        try:
            from bot.market_favorites import favorites_rows_with_as_of
            # 값 수집 시각을 같이 준다 — 화면이 "이거 최신이야?" 에 답해야 한다
            # (#43·#304). 행과 시각은 **한 함수에서 묶어** 받는다 — 따로 읽으면
            # 그 사이 SWR 백그라운드가 캐시를 갈아 낡은 행에 방금 시각이 붙는다
            # (2026-09-11 독립 리뷰. 순서에 기댄 안전 금지 #102a).
            rows, as_of = favorites_rows_with_as_of()
            self._json_ok({"ok": True, "favorites": rows, "as_of": as_of})
        except Exception as exc:
            log.warning("favorites_get: %s: %s", type(exc).__name__, exc)
            # 사유를 싣는다 — '불러올 수 없다' 한 마디로는 '파일이 깨졌다(고침)' 와
            # '일시 오류(다시 시도)' 가 안 갈린다(#82). 목록 파일을 못 읽은 경우는
            # 사람 문장을 그대로(독립 리뷰 2026-10-06 L5 — 옛 판은 그걸 빈 목록으로
            # 접어 화면이 '저장한 종목이 없다' 고 그렸다, #43). 규칙은 쓰기와 같다.
            self._json_ok({"ok": False, "favorites": [],
                           "error": _fav_error_text(exc)})

    def _handle_favorite_add(self) -> None:
        """POST /api/favorite_add — save a ticker with current price snapshot."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            ticker = (payload.get("ticker") or "").strip()
            if not ticker or not _TICKER_RE.match(ticker):
                self._json_ok({"ok": False, "error": "invalid ticker"})
                return
            from bot.market_favorites import add_favorite
            entry = add_favorite(ticker)
            if entry is None:
                self._json_ok({"ok": False, "error": "duplicate or fetch failed"})
                return
            self._json_ok({"ok": True, "entry": entry})
        except Exception as exc:
            log.warning("favorite_add: %s", exc)
            self._json_ok({"ok": False, "error": _fav_error_text(exc)})

    def _handle_important_get(self) -> None:
        """GET /api/important — 전 표면 중요 마크 + 메모 + 알람. 정적 페이지가 로드 시
        1회 받아 ★/📝/⏰ 상태·필터를 그린다(기기 무관 동기화)."""
        try:
            from bot.important_marks import all_marks
            out = {"ok": True, "marks": all_marks(), "memos": {}, "reminders": {}}
            try:
                from bot.memos import all_memos
                out["memos"] = all_memos()
            except Exception as exc:
                log.warning("important_get memos: %s", exc)
            try:
                from bot.reminders import all_reminders
                out["reminders"] = all_reminders()
            except Exception as exc:
                log.warning("important_get reminders: %s", exc)
            self._json_ok(out)
        except Exception as exc:
            log.warning("important_get: %s", exc)
            self._json_ok({"ok": False, "error": str(exc), "marks": {},
                           "memos": {}, "reminders": {}})

    def _handle_memo_post(self) -> None:
        """POST /api/memo {surface,id,text} — 카드 메모 저장(빈 텍스트=삭제)."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 16384:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            from bot.memos import set_memo
            res = set_memo((payload.get("surface") or "").strip(),
                           (payload.get("id") or "").strip(),
                           payload.get("text") or "")
            self._json_ok(res)
        except Exception as exc:
            log.warning("memo_post: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)})

    # pair → (marketindex 하위 패밀리, reutersCode). usdkrw 는 KRW-base
    # exchange(fetch_kr_fx), 나머지는 exchangeWorld cross-rate(fetch_world_fx,
    # 2026-07-14 유로·파운드·스위스프랑 확장) — reutersCode 표기가 그대로
    # "1 USD = N <통화>"(usdeur/usdgbp 는 반대로 "1 <통화> = N USD", EUR/GBP 는
    # Naver 도 forex 관례상 자국통화를 기준통화로 표기)라 FRED DEXJPUS/DEXCHUS/
    # DEXUSEU/DEXUSUK/DEXSZUS 단위와 그대로 일치(변환 불필요). 대만달러는 FRED
    # 미수록이라 히스토리 없이 추가했으나 사용자 요청으로 제외(2026-07-14).
    _FX_SOURCE = {"usdkrw": ("kr", "FX_USDKRW"),
                  "usdjpy": ("world", "USDJPY"),
                  "usdcny": ("world", "USDCNY"),
                  "usdeur": ("world", "EURUSD"),
                  "usdgbp": ("world", "GBPUSD"),
                  "usdchf": ("world", "USDCHF")}

    def _handle_fx_api(self, pair: str) -> None:
        """GET /api/usdkrw|usdjpy|usdcny|usdeur|usdgbp|usdchf →
        {rate, change, pct, src}. 네이버 marketindex(30초 캐시·graceful)
        재사용 — 실패/무데이터 시 {}(클라는 기존 값 유지)."""
        try:
            kind, code = self._FX_SOURCE[pair]
            if kind == "kr":
                from bot.naver_marketindex import fetch_kr_fx
                rec = (fetch_kr_fx() or {}).get(code) or {}
            else:
                from bot.naver_marketindex import fetch_world_fx
                rec = (fetch_world_fx() or {}).get(code) or {}
            if rec.get("close") is not None:
                self._json_ok({"rate": rec["close"],
                               "change": rec.get("change"),
                               "pct": rec.get("pct"), "src": "네이버 실시간"})
                return
        except Exception as exc:
            log.warning("fx_api(%s): %s", pair, exc)
        self._json_ok({})

    def _handle_gics_decision_post(self) -> None:
        """POST /api/gics_decision {slug, decision, name} — 분기 GICS 후보 결정
        (adopt/reject/hold/clear, 사용자 2026-12-05). 저장 뒤 gics_candidates.html
        을 다시 굽는다 — 굽기 실패면 ok=False 로 말한다(저장은 됐어도 새로고침한
        화면이 옛 상태라 '안 먹었다' 로 보인다, #11)."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 2048:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            from bot.gics_decisions import set_decision
            res = set_decision(payload.get("slug"), payload.get("decision"),
                               str(payload.get("name") or ""))
            if res.get("decision") == "adopt":
                # 채택 = 봇이 스크리너 도메인을 만들어 반영한다(사용자 2026-12-21).
                # 요청이 유실돼도 봇의 1시간 주기 반영이 줍는다 — 그 사실을 응답에 싣는다.
                from bot.dashboard_requests import submit
                sub = submit("gics_build", res["slug"])
                res = {**res, "build_queued": bool(sub.get("ok")),
                       "build_note": sub.get("error") or sub.get("note") or ""}
            try:
                from bot.dashboard import regenerate_gics_candidates_index
                regen_ok = regenerate_gics_candidates_index()
            except Exception as exc:
                log.warning("gics_decision: regen failed — %s", exc)
                regen_ok = False
            if not regen_ok:
                res = {**res, "ok": False,
                       "error": "결정은 저장됐지만 페이지 갱신 실패 — 다음 주기에 반영"}
            self._json_ok(res)
        except Exception as exc:
            log.warning("gics_decision_post: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)})

    def _handle_vc_suppress_post(self) -> None:
        """POST /api/vc_suppress {id:"회사|관계|대상"} — 밸류체인 잘못된 관계 숨김(🗑️).
        영구 suppression 저장 + valuechain.html 재생성(다음 로드부터 제외). 멱등."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 4096:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            edge_id = (payload.get("id") or "").strip()
            from bot.valuechain import add_suppressed
            ok = add_suppressed(edge_id)
            regen = False
            if ok:
                try:
                    from bot.dashboard import regenerate_valuechain_index
                    regenerate_valuechain_index()
                    regen = True
                except Exception as exc:
                    log.warning("vc_suppress: regen failed — %s", exc)
            # regen=false 면 저장은 됐으나 html 갱신 실패 → 다른 탭/리로드는 다음
            # 주기 regen 까지 stale(가시화, 리뷰 finding B · 실수노트 #11).
            self._json_ok({"ok": ok, "regen": regen})
        except Exception as exc:
            log.warning("vc_suppress_post: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)})

    def _handle_important_post(self) -> None:
        """POST /api/important {surface,id,on} — 카드 중요 토글. 반환 state=적용상태."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            surface = (payload.get("surface") or "").strip()
            mark_id = (payload.get("id") or "").strip()
            on = bool(payload.get("on"))
            from bot.important_marks import toggle
            state = toggle(surface, mark_id, on)
            if on and not state:        # 입력 거부(화이트리스트 밖·과대 id 등)
                self._json_ok({"ok": False, "error": "invalid surface/id"})
                return
            self._json_ok({"ok": True, "state": state})
        except Exception as exc:
            log.warning("important_post: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)})

    def _handle_reminder_post(self) -> None:
        """POST /api/reminder {surface,id,time,on,memo,card} — 알람 설정/해제."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 32768:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            from bot.reminders import set_reminder
            res = set_reminder(
                (payload.get("surface") or "").strip(),
                (payload.get("id") or "").strip(),
                (payload.get("time") or "").strip(),
                bool(payload.get("on")),
                memo=payload.get("memo") or "",
                card=payload.get("card") or "")
            self._json_ok(res)
        except Exception as exc:
            log.warning("reminder_post: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)})

    def _handle_favorite_remove(self) -> None:
        """POST /api/favorite_remove — remove a ticker from favorites."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            ticker = (payload.get("ticker") or "").strip()
            if not ticker:
                self._json_ok({"ok": False, "error": "missing ticker"})
                return
            from bot.market_favorites import remove_favorite
            removed = remove_favorite(ticker)
            # ⚠️ 삭제 경로가 로그를 한 줄도 안 남겨 "✕ 가 안 먹는다" 에 무엇이
            # 일어났는지 잴 재료가 없었다(사용자 2026-10-06, 실수 #436 · #82).
            # '목록에 없음' 은 실패가 아니라 **이미 그 상태**다 — 다른 탭·앞선
            # 클릭이 지웠다. `error` 를 안 실어 화면이 다시 읽기만 하게 하고,
            # 다시 읽은 목록에 그 종목이 남아 있으면 그때 화면이 말한다.
            # `%r` — 이 경로는 티커 모양 검사가 없어 줄바꿈이 섞이면 로그 줄을
            # 위조할 수 있다(독립 리뷰 L6). 따옴표가 공백·제어문자를 드러낸다.
            log.info("favorite_remove: %r → %s", ticker,
                     "삭제" if removed else "목록에 없음")
            self._json_ok({"ok": True} if removed
                          else {"ok": False, "reason": "not_found"})
        except Exception as exc:
            log.warning("favorite_remove: %s", exc)
            self._json_ok({"ok": False, "error": _fav_error_text(exc)})

    def _handle_favorite_reorder(self) -> None:
        """POST /api/favorite_reorder — move a ticker up/down in saved order."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            ticker = (payload.get("ticker") or "").strip()
            direction = (payload.get("direction") or "").strip()
            if not ticker:
                self._json_ok({"ok": False, "error": "missing ticker"})
                return
            if direction not in ("up", "down", "top", "bottom"):
                self._json_ok({"ok": False, "error": "invalid direction"})
                return
            from bot.market_favorites import reorder_favorite
            changed = reorder_favorite(ticker, direction)
            self._json_ok({"ok": changed})
        except Exception as exc:
            log.warning("favorite_reorder: %s", exc)
            self._json_ok({"ok": False, "error": _fav_error_text(exc)})

    def _handle_build_api(self) -> None:
        """GET /api/build — 이 프로세스의 코드 신선도. 읽기 전용.

        옛 서버에는 이 라우트가 **없어서 404** 가 난다 — 그 404 자체가
        "서버가 이 기능보다 옛 코드다" 라는 확정 신호다(#25 능력은 이름이
        아니라 실측). 그래서 화면은 404 와 '신선함' 을 구별할 수 있다.
        """
        try:
            from bot import code_freshness as _cf
            d = _cf.drift()
            self._json_ok({
                "ok": True,
                "started": int(d["started"]),
                "newest": int(d["newest"]),
                "stale": bool(d["stale"]),
                # 옛 코드지만 자동 재시작 창 안(실수 #435) — 화면(배너)은 침묵한다. 이 칸은
                # JSON 을 직접 조회하는 사람에게만 말한다(배너·감사는 읽지 않는다, 독립 리뷰 L6)
                "pending": bool(d.get("pending")),
                "measurable": bool(d["measurable"]),
                # 판정 불가의 사유 — 소스를 못 읽음·미래 mtime 은 처방이 다르다(#54·#82)
                "why": d.get("why") or "",
                # 기준점(놓친 첫 변경)과 경과 — `newest` 는 최신 변경이라 pending 이 언제 stale 이
                # 되는지 설명하지 못한다. JSON 만으로 셀 수 있게 싣는다(독립 리뷰 델타 L8)
                "first_new": int(d["first_new"]) if d.get("first_new") else None,
                "first_path": d.get("first_path") or "",
                "age_sec": int(d.get("age_sec") or 0),
                "grace_sec": int(d.get("grace_sec") or 0),
                "note": _cf.note(d, unit="stock-bot-dashboard"),
            })
        except Exception as exc:                               # noqa: BLE001
            log.warning("build_api: %s", exc)
            self._json_ok({"ok": False, "error": str(exc)[:200]})

    def _handle_favorite_star(self) -> None:
        """POST /api/favorite_star — 별표(중요표시) 토글.

        사용자 2026-09-11 "특히 팔로우업해야하는 종목에 대해서 체크하려는
        용도야". 응답의 `starred` 는 **쓰기 뒤 정본 값**이다 — `changed` 만
        돌려주면 이미 그 상태였을 때 화면이 되돌려야 할지 알 수 없다(#43).
        """
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("bad body")
            payload = json.loads(self.rfile.read(length))
            ticker = (payload.get("ticker") or "").strip()
            starred = payload.get("starred")
            if not ticker:
                self._json_ok({"ok": False, "error": "missing ticker"})
                return
            if not isinstance(starred, bool):
                self._json_ok({"ok": False, "error": "starred must be bool"})
                return
            from bot.market_favorites import is_starred, set_favorite_star
            changed = set_favorite_star(ticker, starred)
            # 정본 판정은 덧입히기와 **같은 키**(`_tkey`)로 — 따로 `.upper()` 로
            # 비교하면 공백 붙은 티커에서 디스크는 ★ 인데 응답은 ☆ 다(독립 리뷰 L4).
            now_on = is_starred(ticker)
            # 목록에 없는 티커면 `changed=False` 이고 `starred` 도 False —
            # 화면이 '켜졌다' 고 표시하지 않게 정본을 그대로 돌려준다.
            self._json_ok({"ok": True, "changed": changed, "starred": now_on})
        except Exception as exc:
            log.warning("favorite_star: %s", exc)
            self._json_ok({"ok": False, "error": _fav_error_text(exc)})

    def _handle_search_api(self) -> None:
        """GET /api/search?q=삼성전자 — resolve name → ticker JSON."""
        import urllib.parse as _ulp
        try:
            qs = _ulp.parse_qs(_ulp.urlparse(self.path).query)
            q = (qs.get("q", [""])[0] or "").strip()
            if not q:
                self._json_ok({"ticker": None, "error": "empty query"})
                return
            from bot.dashboard import resolve_name_to_ticker
            resolved = resolve_name_to_ticker(q)
            if resolved:
                self._json_ok({"ticker": resolved})
                return
            upper = q.upper()
            if _TICKER_RE.match(upper):
                self._json_ok({"ticker": upper})
            else:
                self._json_ok({"ticker": None, "error": "not found"})
        except Exception as exc:
            log.warning("search api: %s", exc)
            self._json_ok({"ticker": None, "error": str(exc)})

    def _json_ok(self, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_lookup(self) -> None:
        """Serve a stock overview page for any ticker or company name.
        GET /lookup/<TICKER_OR_NAME> — renders on-demand, 5min cache."""
        import time
        import urllib.parse as _ulp
        try:
            raw = self.path.split("?", 1)[0]
            raw_query = _ulp.unquote(raw.split("/lookup/", 1)[-1]).strip()
            try:
                from bot.dashboard import resolve_name_to_ticker
                resolved = resolve_name_to_ticker(raw_query)
                ticker = resolved if resolved else raw_query.upper()
            except Exception:
                ticker = raw_query.upper()
            if not ticker or not _TICKER_RE.match(ticker):
                self._serve_search_error(raw_query)
                return

            cache_dir = _ARCHIVE_ROOT.parent / "lookup_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            safe = ticker.replace(".", "_").replace("-", "_")
            cache_f = cache_dir / f"{safe}.html"
            # 코드 배포 시 자동 무효화 — 캐시가 렌더 코드보다 오래되면
            # 옛 마크업 서빙 금지(사용자 2026-06-11 stale lookup).
            # ⚠️ 기준은 **패키지 전체**다(#24) — 아래 헬퍼 참조.
            _code_mtime = _render_code_mtime()
            if (cache_f.exists()
                    and (time.time() - cache_f.stat().st_mtime) < 300
                    and cache_f.stat().st_mtime > _code_mtime):
                try:
                    encoded = cache_f.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache, must-revalidate")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.end_headers()
                    self.wfile.write(encoded)
                    return
                except Exception:
                    pass

            from bot.dashboard import render_lookup_page
            html = render_lookup_page(ticker)
            encoded = html.encode("utf-8")
            try:
                cache_f.write_bytes(encoded)
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("lookup: failed — %s", exc)
            self.send_error(500, "internal error")

    def _handle_run(self) -> None:
        """POST /api/run {kind, q} — 대시보드 '분석/실행' 버튼 → 봇 작업 스풀.

        kinds (bot.dashboard_requests.KINDS):
          • analyze  — q = 티커/종목명. 여기서 종목명→티커 resolve(api/search 와
            동일 경로) 후 resolved 티커를 spool. 실패 시 즉시 400(브라우저에
            바로 표시 — 봇까지 가서 조용히 죽지 않게).
          • screener — q = Bottleneck 도메인 ('' = 기본 bottleneck).
          • screen   — q = 조건부 스크리너 조건/프리셋.
        실행 자체는 텔레그램 봇 프로세스가 폴러로 집어 채널 명령과 동일
        경로로 수행 — 결과는 채널 + 아카이브에 게시. Basic Auth 뒤라 호출자
        는 사용자 본인; spool 단 dedupe + 8건 대기 cap 이 폭주 가드."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 1024:
                raise ValueError("missing or oversized request body")
            payload = json.loads(self.rfile.read(length))
            kind = (payload.get("kind") or "").strip().lower()
            q = " ".join((payload.get("q") or "").split())

            from bot.dashboard_requests import KINDS, submit
            if kind not in KINDS:
                raise ValueError(f"invalid kind: {kind!r}")

            if kind == "analyze":
                if not q:
                    raise ValueError("티커/종목명을 입력하세요")
                try:
                    from bot.dashboard import resolve_name_to_ticker
                    resolved = resolve_name_to_ticker(q)
                except Exception:
                    resolved = None
                ticker = (resolved or q).upper()
                if not _TICKER_RE.match(ticker):
                    raise ValueError(
                        f"'{q}' 종목을 찾지 못했습니다 — 티커(예: NVDA·005930.KS) "
                        "또는 정확한 종목명으로 다시 시도"
                    )
                q = ticker

            if kind == "command" and not q.startswith("/"):
                raise ValueError("명령은 '/' 로 시작해야 합니다")

            res = submit(kind, q)
            if not res.get("ok"):
                raise ValueError(res.get("error") or "요청 실패")
            log.info("run request spooled: kind=%s q=%r dup=%s",
                     kind, q, res.get("dup", False))
            self._reply_json(200, {"ok": True, "q": q,
                                   "id": res.get("id", ""),
                                   "dup": bool(res.get("dup")),
                                   "note": res.get("note", "")})
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("run: unexpected failure")
            self._reply_json(500, {"ok": False, "error": str(exc)})

    def _handle_tw_revenue(self) -> None:
        """GET /api/tw_revenue?c=2330 | s=단계 | i=업종 — 🇹🇼 대만 월매출의 긴 추이(저장분만 읽는다)."""
        import urllib.parse as _uparse
        try:
            from bot.tw_revenue_page import api
            q = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            self._reply_json(200, api({k: v[0][:60] for k, v in q.items()}))
        except Exception as exc:                                # noqa: BLE001
            log.exception("tw_revenue: 조회 실패")
            self._reply_json(200, {"ok": False, "why": f"처리 중 오류가 났습니다({type(exc).__name__})."})

    def _handle_quarter_report(self) -> None:
        """GET /api/quarter_report?m=KR | id=KR:005930 — 📑 분기실적분석(저장분만 읽는다)."""
        import urllib.parse as _uparse
        try:
            from bot.quarter_report import api
            q = _uparse.parse_qs(_uparse.urlparse(self.path).query)
            got = api({k: v[0][:40] for k, v in q.items()})
            if "gzip" not in (self.headers.get("Accept-Encoding") or ""):
                return self._reply_json(200, got)
            import gzip                                         # 한국 한 나라가 1MB 안팎이라 줄여 보낸다
            b = gzip.compress(json.dumps(got, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 5)
            self.send_response(200)
            for k, v in (("Content-Type", "application/json; charset=utf-8"), ("Content-Encoding", "gzip"), ("Content-Length", str(len(b)))):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)
        except Exception as exc:                                # noqa: BLE001
            log.exception("quarter_report: 조회 실패")
            self._reply_json(200, {"ok": False, "why": f"처리 중 오류가 났습니다({type(exc).__name__})."})

    def _handle_watch(self, path: str | None) -> None:
        """🔔 조건 알림 — GET 은 목록, POST 는 걸기·지우기·자동 요약 켜고 끄기. 사유는 `why` 에 사람 말로."""
        from bot import alerts_page as _ap
        try:
            if path is None:
                return self._reply_json(200, _ap.api_list())
            n = int(self.headers.get("Content-Length", 0))
            p = json.loads(self.rfile.read(n)) if 0 < n <= 4096 else None
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            self._reply_json(200, _ap.api_post(path, p))
        except ValueError as exc:
            self._reply_json(200, {"ok": False, "why": str(exc)})
        except Exception as exc:                                # noqa: BLE001
            log.exception("watch: 요청 실패")
            self._reply_json(200, {"ok": False, "why": f"처리 중 오류가 났습니다({type(exc).__name__})."})

    def _handle_earn_card(self) -> None:
        """GET /api/earn_card?ticker=&d= — 실적 발표 카드 한 장."""
        import urllib.parse as _uparse
        g = _uparse.parse_qs(_uparse.urlparse(self.path).query)
        ticker, d = ((g.get(k, [""])[0] or "").strip().upper() for k in ("ticker", "d"))
        if not _TICKER_RE.match(ticker):
            return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
        try:
            from bot.earn_results import card
            from bot.singleflight import once
            self._reply_json(200, once(f"earn_card:{ticker}:{d}", lambda: card(ticker, d)))
        except Exception as exc:                                # noqa: BLE001
            log.exception("earn_card: %s 실패", ticker)
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_notes(self, path: str | None) -> None:
        """🗒️ 노트(목록·쓰기·내 자료 찾기), 종목 화면의 일곱 걸음, 홈의 오늘 챙길 것. `path` 가 None 이면 쓰기(POST)."""
        import urllib.parse as _uparse
        from bot import notes_page as _np
        try:
            if path is None:
                n = int(self.headers.get("Content-Length", 0))
                p = json.loads(self.rfile.read(n)) if 0 < n <= 200_000 else None
                return self._reply_json(200, _np.api_post(p) if isinstance(p, dict) else {"ok": False, "error": "글이 너무 길거나 요청 형식이 다릅니다"})
            if path == "/api/my_day":
                from bot.singleflight import once
                from bot.ticker_flow import my_day
                return self._reply_json(200, once("my_day", my_day))
            ticker = (_uparse.parse_qs(_uparse.urlparse(self.path).query).get("ticker", [""])[0] or "").strip().upper()
            if (ticker or path != "/api/notes") and not _TICKER_RE.match(ticker):
                return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
            if path == "/api/ticker_flow":
                from bot.ticker_flow import steps
                return self._reply_json(200, {"ok": True, "steps": steps(ticker)})
            if path == "/api/note_docs":
                from bot.notes import docs
                return self._reply_json(200, docs(ticker))
            self._reply_json(200, _np.api_list(ticker))
        except Exception as exc:                                # noqa: BLE001
            log.exception("notes: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_compare(self) -> None:
        """GET /api/compare?ticker= — 비교 화면의 회사 한 칸(현재가·재무·목표가·발표). 화면이 회사마다 따로 부른다."""
        import urllib.parse as _uparse
        ticker = (_uparse.parse_qs(_uparse.urlparse(self.path).query).get("ticker", [""])[0] or "").strip().upper()
        if not _TICKER_RE.match(ticker):
            return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
        try:
            from bot.compare import one
            from bot.singleflight import once
            self._reply_json(200, once(f"compare:{ticker}", lambda: one(ticker)))
        except Exception as exc:                                # noqa: BLE001
            log.exception("compare: %s 실패", ticker)
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_targets(self) -> None:
        """GET /api/targets?ticker= — 증권사별 목표가 카드(저장분만 읽는다)."""
        import urllib.parse as _uparse
        ticker = (_uparse.parse_qs(_uparse.urlparse(self.path).query).get("ticker", [""])[0] or "").strip().upper()
        if not _TICKER_RE.match(ticker):
            return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
        try:
            from bot.targets import card
            self._reply_json(200, card(ticker))
        except Exception as exc:                                # noqa: BLE001
            log.exception("targets: %s 실패", ticker)
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_calls_get(self) -> None:
        """GET /api/calls?ticker=&q=&src= — 종목의 컨콜 한 장 · ?shelf=1&w= — 모아 둔 컨콜에서 낱말 찾기."""
        import urllib.parse as _uparse
        g = _uparse.parse_qs(_uparse.urlparse(self.path).query)
        one = lambda k: (g.get(k, [""])[0] or "").strip()          # noqa: E731
        try:
            from bot import calls
            if one("shelf"):
                return self._reply_json(200, calls.shelf(one("w")))
            ticker = one("ticker").upper()
            if not _TICKER_RE.match(ticker):
                return self._reply_json(400, {"ok": False, "error": "종목 주소가 올바르지 않습니다"})
            from bot.singleflight import once
            self._reply_json(200, once(f"calls:{ticker}:{one('q')}:{one('src')}", lambda: calls.view(ticker, one("q"), one("src"))))
        except Exception as exc:                                # noqa: BLE001
            log.exception("calls: 조회 실패")
            self._reply_json(500, {"ok": False, "error": f"서버 오류({type(exc).__name__})"})

    def _handle_calls_post(self) -> None:
        """POST /api/calls_do {ticker, q, src, do} — 정리·번역·다시 모으기. Basic Auth 뒤."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 2048:
                raise ValueError("요청 본문이 없거나 너무 깁니다")
            p = json.loads(self.rfile.read(length))
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            from bot.calls import act
            res = act(p)
            self._reply_json(200 if res["ok"] else 400, res)
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:                                # noqa: BLE001
            log.exception("calls: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"처리 중 오류({type(exc).__name__})"})

    def _handle_idea(self) -> None:
        """'넣을까요?' — GET /api/idea_jobs · POST /api/idea {id 또는 kind·uid·key, do: yes|no|undo}. Basic Auth 뒤."""
        try:
            from bot import ideas
            if self.command == "GET":
                return self._reply_json(200, ideas.jobs())
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 2048:
                raise ValueError("요청 본문이 없거나 너무 깁니다")
            p = json.loads(self.rfile.read(length))
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            self._reply_json(200, ideas.decide(p))
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:                                # noqa: BLE001
            log.exception("ideas: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"처리 중 오류({type(exc).__name__})"})

    def _handle_lab(self) -> None:
        """실험실 모형 넣기 — GET /api/lab_jobs · POST /api/lab_make {mk, k} · /api/lab_remove {id}. Basic Auth 뒤."""
        try:
            from bot import lab_custom
            if self.command == "GET":
                return self._reply_json(200, lab_custom.api_list())
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 2048:
                raise ValueError("요청 본문이 없거나 너무 깁니다")
            p = json.loads(self.rfile.read(length))
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            res = lab_custom.make(str(p.get("mk") or ""), str(p.get("k") or "")) if self.path == "/api/lab_make" else lab_custom.remove(str(p.get("id") or ""))
            self._reply_json(200 if res["ok"] else 400, res)
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:                                # noqa: BLE001
            log.exception("lab: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"처리 중 오류({type(exc).__name__})"})

    def _handle_data_qa_get(self) -> None:
        """GET /api/data_qa — 자료 질문·답 목록(HTML 은 서버가 그린다)."""
        try:
            from bot.data_qa import api_list
            self._reply_json(200, api_list())
        except Exception as exc:                                # noqa: BLE001
            log.exception("data_qa: 목록 실패")
            self._reply_json(500, {"ok": False, "error": f"질문 기록을 읽지 못했습니다({type(exc).__name__})"})

    def _handle_data_qa_post(self) -> None:
        """POST /api/data_ask {q} · /api/data_qa_delete {id}. Basic Auth 뒤."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 8192:
                raise ValueError("요청 본문이 없거나 너무 깁니다")
            p = json.loads(self.rfile.read(length))
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            from bot import data_qa
            if self.path == "/api/data_ask":
                res = data_qa.ask(str(p.get("q") or ""))
            else:
                res = {"ok": True} if data_qa.delete(str(p.get("id") or "")) else {"ok": False, "error": "이미 지워진 질문입니다"}
            self._reply_json(200 if res["ok"] else 400, res)
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:                                # noqa: BLE001
            log.exception("data_qa: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"처리 중 오류({type(exc).__name__})"})

    def _handle_expert_qa_get(self) -> None:
        """GET /api/expert_qa?expert=<key> — 전문가뷰 질문·답 목록(HTML 은 서버가 그린다)."""
        import urllib.parse as _uparse
        try:
            from bot.expert_view_qa import api_list
            key = _uparse.parse_qs(_uparse.urlparse(self.path).query).get("expert", [""])[0]
            res = api_list(key)
            self._reply_json(200 if res.get("ok") else 400, res)
        except Exception as exc:
            log.exception("expert_qa: 목록 실패")
            self._reply_json(500, {"ok": False, "error": f"질문 기록을 읽지 못했습니다({type(exc).__name__})"})

    def _handle_expert_post(self) -> None:
        """POST /api/expert_ask {expert, q} — 질문 접수(답은 뒤에서 만든다) ·
        /api/expert_qa_delete {expert, id} — 질문·답 지우기. Basic Auth 뒤."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 8192:
                raise ValueError("요청 본문이 없거나 너무 깁니다")
            p = json.loads(self.rfile.read(length))
            if not isinstance(p, dict):
                raise ValueError("요청 형식이 다릅니다")
            from bot import expert_view_qa as _qa
            if self.path == "/api/expert_ask":
                res = _qa.ask(str(p.get("expert") or ""), str(p.get("q") or ""))
            else:
                ok = _qa.delete(str(p.get("expert") or ""), str(p.get("id") or ""))
                res = {"ok": ok} if ok else {"ok": False, "error": "이미 지워진 질문입니다"}
            self._reply_json(200 if res.get("ok") else 400, res)
        except ValueError as exc:
            self._reply_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log.exception("expert_view: 요청 실패")
            self._reply_json(500, {"ok": False, "error": f"처리 중 오류({type(exc).__name__})"})

    def _handle_command_result(self) -> None:
        """GET /api/command_result?id=<hex> — 봇이 기록한 명령 결과 폴링.

        결과 있으면 {ok, done:true, lines:[...]}, 아직 실행 중이면
        {ok:true, done:false}. 봇 폴러(5초)+실행 시간만큼 지연될 수 있어
        브라우저가 주기 폴링한다. id 는 dashboard_requests 가 검증."""
        import urllib.parse as _uparse
        try:
            qs = _uparse.urlparse(self.path).query
            rid = (_uparse.parse_qs(qs).get("id", [""])[0] or "").strip()
            from bot.dashboard_requests import read_result
            res = read_result(rid)
            if res is None:
                self._reply_json(200, {"ok": True, "done": False})
                return
            self._reply_json(200, {"ok": bool(res.get("ok", True)),
                                   "done": bool(res.get("done")),
                                   "lines": res.get("lines", [])})
        except Exception as exc:
            self._reply_json(200, {"ok": False, "done": True,
                                   "error": str(exc)})

    def _handle_lookup_detail(self) -> None:
        """GET /api/lookup_detail?ticker=X — 지연로딩 detail HTML fragment.

        무거운 snapshot+enrichment+차트. **stale-while-revalidate** 디스크 캐시:
        - 신선(<30분): 즉시 서빙.
        - 만료~24h: stale 캐시 즉시 서빙 + 백그라운드 1회 재렌더(다음 방문 신선).
        - 콜드(캐시 없음): 동기 렌더 후 캐시·서빙(첫 1회만 ~10-30초).
        재렌더는 같은 render_lookup_detail 라 새 데이터-경로 코드 0. 첫 1회 외엔
        항상 즉시(사용자 2026-06-10 '아직도 느린데' — 재방문 즉시화). 슬로우-무빙
        filing/일간 데이터라 30분 신선창은 충분하고, 라이브 현재가/등락은 클라이언트
        _QUOTE_JS 가 별도 갱신하므로 캐시 신선도와 무관."""
        import time
        import urllib.parse as _ulp
        try:
            qs = _ulp.parse_qs(_ulp.urlparse(self.path).query)
            raw_q = (qs.get("ticker", [""])[0] or "").strip()
            try:
                from bot.dashboard import resolve_name_to_ticker
                resolved = resolve_name_to_ticker(raw_q)
                ticker = resolved if resolved else raw_q.upper()
            except Exception:
                ticker = raw_q.upper()
            if not ticker or not _TICKER_RE.match(ticker):
                self.send_error(400, "bad ticker")
                return

            # phase=core(스냅샷만, 빠름 — 앞쪽 탭) | full(enrichment 포함).
            phase = (qs.get("phase", ["full"])[0] or "full").strip().lower()
            enrich = phase != "core"

            cache_dir = _ARCHIVE_ROOT.parent / "lookup_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            safe = ticker.replace(".", "_").replace("-", "_")
            # _v2: data-lk 파트 분할 fragment (구형식 캐시와 격리). core 는 별도 파일.
            _sfx = "_core" if not enrich else ""
            cache_f = cache_dir / f"detail_{safe}{_sfx}_v2.html"

            # 코드 배포 시 자동 무효화 — 캐시가 렌더 코드보다 오래되면 옛
            # 마크업(사라진 탭·옛 정렬·지운 각주)을 최대 24h 서빙하게 됨.
            # ⚠️ 기준은 **패키지 전체**다(#24) — dashboard.py 하나만 보면
            # dashboard_server.py·fin_trend.py 를 고친 배포가 안 걸린다.
            _code_mtime = _render_code_mtime()

            age = None
            if cache_f.exists():
                try:
                    _st = cache_f.stat()
                    age = time.time() - _st.st_mtime
                    if _st.st_mtime <= _code_mtime:
                        age = None  # 배포 이전 캐시 → 무효(동기 재렌더)
                except Exception:
                    age = None

            # 캐시 hit (신선 or stale-but-usable) → 즉시 서빙.
            if age is not None and age < _LOOKUP_DETAIL_STALE_SEC:
                encoded = None
                try:
                    encoded = cache_f.read_bytes()
                except Exception:
                    encoded = None
                if encoded:
                    # 만료(>30분)면 백그라운드 1회 재렌더 → 다음 방문은 신선.
                    if age >= _LOOKUP_DETAIL_FRESH_SEC:
                        _kick_lookup_detail_refresh(ticker, cache_f, enrich)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(encoded)
                    return

            # 콜드(캐시 없음/너무 오래됨/읽기 실패) → 동기 렌더.
            from bot.dashboard import render_lookup_detail
            _t_r = time.time()
            html = render_lookup_detail(ticker, enrich=enrich)
            _t_r = time.time() - _t_r
            # ⚠️ `/api/lookup_detail` 이 60~192초로 관측됐는데(2026-08-22
            # 실측) **어디서** 나는지 로그가 답하지 못했다 — 스냅샷 단계는
            # 이미 재고 있었는데 아무도 읽지 않았다(#43 아는 걸 화면·로그가
            # 말해야 한다). 캐시 히트로 단계가 비면 그 사실도 밝힌다(#54).
            try:
                import bot.stock_snapshot as _ss
                _st = _ss.last_timing(ticker)
                log.info("detail-timing %s phase=%s render=%.3fs %s", ticker,
                         phase, _t_r,
                         " ".join(f"{k}={v}s" for k, v in _st.items())
                         or "(스냅샷 캐시 히트 — 단계 없음)")
            except Exception:                                  # noqa: BLE001
                pass
            encoded = html.encode("utf-8")
            _atomic_write_bytes(cache_f, encoded)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except Exception as exc:
            log.warning("lookup_detail: failed — %s", exc)
            self.send_error(500, "internal error")

    def _serve_search_error(self, query: str) -> None:
        """Render a user-friendly 'not found' page for failed name search."""
        body = render_search_error(query).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_portfolio_send(self) -> None:
        """POST /api/portfolio_send body: {"to":"telegram"|"email",
        "csv":"<built-by-client>", "date":"YYYY-MM-DD"}.

        클라이언트가 렌더된 자산 표(손익변동·NOAH판정 포함)에서 만든 CSV 를
        받아 **본인에게만** 전송(텔레그램 DM / 이메일). 서버는 join 로직을
        재구현하지 않고 relay 만 → 보이는 그대로 전송. Basic-Auth gate 라
        인증된 소유자만 호출 가능. 5MB cap·대상 화이트리스트."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > 5_000_000:
                raise ValueError("missing or oversized body")
            payload = json.loads(self.rfile.read(length))
            to = (payload.get("to") or "").strip()
            csv_text = payload.get("csv") or ""
            date = (payload.get("date") or "").strip()
            if to not in ("telegram", "email"):
                raise ValueError(f"invalid 'to': {to!r}")
            if not isinstance(csv_text, str) or not csv_text.strip():
                raise ValueError("empty csv")
            if len(csv_text) > 5_000_000:
                raise ValueError("oversized csv")
            kind = (payload.get("kind") or "").strip()
            is_budget = kind == "budget"
            prefix = "budget" if is_budget else "portfolio"
            fname = f"{prefix}_{date if _DATE_RE.match(date) else 'snapshot'}.csv"
            caption = "가계부" if is_budget else "자산"
            # UTF-8 BOM → Excel 이 한글을 정상 렌더.
            csv_bytes = ("\ufeff" + csv_text).encode("utf-8")
            from bot.portfolio_send import send as _pf_send
            ok, msg = _pf_send(csv_bytes, fname, to, caption=caption)
            self._reply_json(200 if ok else 502, {"ok": ok, "msg": msg})
        except Exception as exc:
            log.warning("portfolio_send: %s", exc)
            self._reply_json(400, {"ok": False, "msg": "요청 오류"})

    def _reply_json(self, status: int, body: dict) -> None:
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main() -> int:
    logging.basicConfig(
        stream=sys.stderr,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        level=logging.INFO,
    )
    parser = argparse.ArgumentParser(description="NOAH dashboard server")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--bind", default="0.0.0.0")
    args = parser.parse_args()

    log.info("dotenv: %s", _DOTENV_STATUS)
    # lookup_cache 무효화 — 서버 재시작(=배포)마다 비운다. /lookup·/api/lookup_detail 의
    # 렌더 HTML(뉴스·리서치·동종비교 포함)은 SWR(30분 즉시서빙·24h) 디스크 캐시라,
    # 코드를 고쳐도 캐시된 옛 페이지가 계속 서빙돼 변경이 화면에 안 닿던 클래스(실수 #11
    # — 사용자 2026-06-19 ICHR 뉴스 원문링크 3회 재요청, #532 fix 가 stale 캐시에 가려짐).
    # 배포는 dashboard 재시작을 동반(auto-update bot/*.py diff)하므로 startup-clear 가
    # 배포→신선 렌더를 보장. 재시작 빈도라 1회 cold 렌더(SWR 재워밍)는 무해·graceful.
    try:
        _lc = _ARCHIVE_ROOT.parent / "lookup_cache"
        if _lc.is_dir():
            _cleared = 0
            for _f in _lc.glob("*.html"):
                try:
                    _f.unlink()
                    _cleared += 1
                except OSError:
                    pass
            log.info("lookup_cache 무효화: %d HTML 제거 (배포 후 신선 렌더 보장)", _cleared)
    except Exception as _cexc:
        log.debug("lookup_cache clear skipped: %s", _cexc)
    # quote_cache·chart_cache 의 '다시 읽힐 길이 없는' 파일 정리(실수 #430) — 요청을
    # 받기 전에 돈다(쓰는 중인 파일과 겹치지 않는다).
    _startup_cache_purge(_ARCHIVE_ROOT.parent)
    # 검색 워밍업 — api/search(종목명→ticker)는 DART corp_code 맵을 처음 1회
    # 로드할 때 느리다(서버 재시작 직후 첫 검색). 백그라운드로 미리 로드해
    # 첫 검색 '...' 지연 제거. 실패해도 서버 기동에 무영향.
    try:
        import threading as _warm_thr

        def _warm_search():
            try:
                from bot.dart_client import get_dart
                get_dart().find_by_name("삼성전자")  # forces corp_code map load
                log.info("search warmup: DART corp_code map loaded")
            except Exception as _wexc:
                log.debug("search warmup failed: %s", _wexc)

        _warm_thr.Thread(target=_warm_search, daemon=True).start()
    except Exception:
        pass
    server = ThreadingHTTPServer((args.bind, args.port), DashboardHandler)
    log.info(
        "serving %s on %s:%d  token=%s  basic_auth=%s",
        _ARCHIVE_ROOT,
        args.bind,
        args.port,
        "on" if _TOKEN else "off",
        "on" if (_AUTH_USER and _AUTH_PASSWORD) else "off",
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("shutdown requested")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
