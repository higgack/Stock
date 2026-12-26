"""Korea import/export dashboard bot — ingestion (phase 1.5).

Built for BeOn's burst pattern: ~50 publication events/year, each dumping
100-300 messages (text + 2 images per item) within ~10 minutes. Design
keeps the Telegram update loop unblocked so polling never lags far enough
to false-trigger the watchdog.

Per-message flow:
  1. fast-path: serialize to dict, append one line to inbox.jsonl (<1ms)
  2. fire-and-forget asyncio task to download photo(s) to disk, throttled
     by a global semaphore to stay under Telegram's ~30 req/sec API cap

Media-group handling (BeOn posts text + graph + table as one album):
  Telegram delivers each album member as a separate Update with the same
  media_group_id. We write one JSONL row per member, tagged with
  media_group_id so phase 2's parser can join siblings without state in
  memory (no quiet-window race, survives restarts).

Forwarder fallback:
  Some forwarder tools strip forward_origin and prepend a "BeOn - 비온"
  header into the text body (copy mode). When TRADE_SOURCE_ORIGIN is set we
  accept both true forwards (from any of its comma-separated sources — a
  second Telethon relay, 나쁜양파/Badonions, joined 2026-07-11) and
  copy-style forwards by checking for the header pattern.

Out of scope (intentionally, never):
  - OCR / LLM analysis of images. BeOn's own graph is the deliverable;
    re-extracting numbers would multiply cost and not improve readability.
  - Chart re-rendering. Same reason.
  - Parsing / SQLite / dashboard. Those land in phases 2a / 2b.
"""

import asyncio
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import html as _html

from dotenv import load_dotenv
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import RetryAfter, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from trade import cost, hs_lookup, hs_map, ignored, operator, watchlist
from trade import relay_origins as _relay
from trade.parser import parse_caption
from bot.krx_code import krx_code  # KRX 단축코드(영문 혼합 0015G0 포함)

load_dotenv()

# 로그 한 줄의 틀. ⚠️ `trade.bot_health` 는 판정을 **메시지 본문**(`ingested msg=`
# · `dropped msg=` · `handler error update=` · `trade-bot starting —`)으로 한다 — 그
# 계약은 본문 쪽이고 회귀(test_bot_drop_log)가 그 본문을 bot_health 파서로 태워 본다.
# 틀에서 읽는 것은 오류 **표본**을 고르는 레벨 표식(`[ERROR]`·`[CRITICAL]`, `_ERR_RE`)
# 하나다 — 레벨 칸의 모양을 바꾸면 표본이 빈다(3차 독립 리뷰 L5).
# watchdog(deploy/trade-watchdog.sh)는 본문('trade-bot starting' · 'getUpdates')만 센다.
_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s — %(message)s"


class _TokenRedactFormatter(logging.Formatter):
    """봇 토큰을 출력 직전에 `BOT_TOKEN` 으로 바꾼다 — 메시지·인자·트레이스백 전부.

    ⚠️ 왜 있나(실수 #406 독립 리뷰 M3d). httpx 는 요청마다 URL 을 INFO 로 찍는데
    그 경로에 `bot<TOKEN>` 이 평문으로 든다 — trade-bot 저널의 getUpdates 줄마다 토큰이
    남았고, `systemctl status`·`journalctl` 출력을 붙여 넣는 순간 샜다. NOAH 봇
    (`bot/telegram_bot.py` `_TokenRedactFilter`)과 같은 규약(#38)이되 **포매터**에
    둔다: 필터는 레코드를 제자리에서 고쳐 같은 레코드를 받는 다른 핸들러까지 바꾸고,
    트레이스백(exc_info)은 못 가린다. 레벨은 INFO 그대로 — watchdog
    (deploy/trade-watchdog.sh)가 'getUpdates' 줄을 세므로 억제하면 오탐 재시작이다.
    토큰은 서식 시각에 모듈 전역에서 읽는다(이 클래스가 TOKEN 보다 먼저 정의된다).
    """

    def format(self, record: logging.LogRecord) -> str:
        out = super().format(record)
        tok = globals().get("TOKEN") or ""
        return out.replace(tok, "BOT_TOKEN") if tok else out


# 봇 자신의 핸들러에만 붙인다 — 루트에 이미 핸들러가 있으면(테스트 러너) basicConfig 는
# 아무것도 안 하고, 그 핸들러들은 건드리지 않는다. 운영(`python -m trade.bot`)에선
# 루트에 이것 하나다 — 회귀가 별도 프로세스로 그걸 잰다.
_LOG_HANDLER = logging.StreamHandler()
_LOG_HANDLER.setFormatter(_TokenRedactFormatter(_LOG_FORMAT))
logging.basicConfig(level=logging.INFO, handlers=[_LOG_HANDLER])
log = logging.getLogger("trade-bot")

def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if value:
        return value
    raise RuntimeError(
        f"Missing required environment variable: {name}. "
        "Set it in .env before starting the trade bot."
    )


TOKEN = _require_env("TRADE_BOT_TOKEN")

_raw_ids = os.environ.get("TRADE_CHANNEL_CHAT_IDS", "")
CHANNEL_CHAT_IDS: set[int] = {int(x) for x in _raw_ids.split(",") if x.strip()}

def _parse_source_origins(raw: str) -> set[str]:
    """Comma-separated usernames (without @) or numeric -100... IDs —
    e.g. "BeOn_BeClear, @Badonions" once a second Telethon relay (나쁜양파,
    사용자 2026-07-11) forwards into the same private channel. .strip()
    BEFORE .lstrip("@") — an operator hand-editing the list naturally
    writes a space after the comma, and stripping '@' first would leave
    a literal " @badonions" → "@badonions" (leading @ survives), which
    then matches neither the numeric nor username branch in
    _origin_matches and silently never matches (independent review
    2026-07-11 — the exact silent-drop failure mode this whole fix
    exists to close, just triggered by list formatting instead)."""
    return {s.strip().lstrip("@").lower() for s in raw.split(",") if s.strip()}


# Optional source-channel filter — see _parse_source_origins() above.
# When unset, every channel post is accepted — useful while discovering the
# destination channel's chat ID on first run. A single value still works
# (backward compatible with the pre-multi-source .env).
SOURCE_ORIGINS: set[str] = _parse_source_origins(
    os.environ.get("TRADE_SOURCE_ORIGIN", ""))

INBOX_DIR = Path(os.environ.get("TRADE_DATA_DIR") or str(Path.home() / ".trade"))
INBOX_PATH = INBOX_DIR / "inbox.jsonl"
MEDIA_ROOT = INBOX_DIR / "media"

# Cap concurrent Telegram file downloads. Telegram tolerates ~30 req/sec
# bot API-wide; with bursts of 200+ photo messages an unbounded fan-out
# trips 429s. 8 keeps us well under with margin for getUpdates traffic.
DOWNLOAD_CONCURRENCY = int(os.environ.get("TRADE_DOWNLOAD_CONCURRENCY") or "8")
_download_sem: asyncio.Semaphore | None = None  # built once the loop is up

# Copy-style forwarder detection: header pattern injected into the body.
_BEON_HEADER_RE = re.compile(r"^\s*BeOn\s*-\s*비온", re.MULTILINE)

# Cached at startup via Application.post_init. Used to build the
# 'open bot DM' inline keyboard buttons we attach to channel /help
# and /watch hint messages so the operator can tap straight from
# the channel into a 1:1 chat with the bot.
_BOT_USERNAME: str | None = None


def _dm_keyboard() -> InlineKeyboardMarkup | None:
    """Inline keyboard with a single 'open bot chat' URL button.

    Returns None when the bot username hasn't been cached yet (e.g.
    if Application.post_init failed); the caller drops the keyboard
    and sends a plain text message.
    """
    if not _BOT_USERNAME:
        return None
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "🤖 봇과 1:1 채팅 열기 (/watch 등록)",
            url=f"https://t.me/{_BOT_USERNAME}",
        )
    ]])


# ---------------------------------------------------------------------
# /help text
# ---------------------------------------------------------------------
# Pinned-as-spec convention (see CLAUDE.md): every user-visible change
# in trade-bot or its dashboard must update this string in the same
# commit so the operator can /help and see what's actually live. The
# trailing '최종 갱신' line records the last commit's date.
_HELP_TEXT = """🌏 <b>수출입 데이터 대쉬보드 봇</b>

BeOn(<code>t.me/BeOn_BeClear</code>) 수출입 알림 자동 수집·정리 — 원본 이미지 보존, 메타(품목·지역·국가·종목·기간·잠정/확정)만 regex 파싱(OCR·가공 0).

<b>📊 대쉬보드</b> <a href="http://136.115.27.77:8765/dashboard/">http://136.115.27.77:8765/dashboard/</a>
모바일·데이터 10분 갱신+새 업데이트 하단알림(1분 체크·30분 자동반영)·BasicAuth·다크모드(19~07 KST). 📡플로우노트 + 잠정/확정 D-N·미파싱백로그·비용 + 📦관세청(📌핀·📈급등률·💵급증액 TOP30·🗄아카이브).

<b>발표 사이클(KST)</b> 11일경 1-10일 잠정 · 21일경 1-20일 잠정(누적·주요만) · 익월1일경 전월 잠정(주요 요약) · 잠정 세부는 익월 상순 API 적재(수일 지연) · 익월15일경 확정=세부 정제(관세청 공식)

<b>⚙️ 자동화 플로우</b> (방문 없이 서버가 자동 갱신 · 비용 ₩0)
• 관세청 <b>customs-probe</b> 10분 → 산업트렌드·히트맵·월별표·관련기업
• DART 매출구성 <b>dart-revenue 매월18일</b> 전수(변경분만) + <b>dart-reparse 매일04:30</b> 파서개선 소급 재파싱(비제품 회계라인 오매핑 차단)
• 관련기업: BeOn 채널 매트릭스 실시간 → 보고서·검색·레퍼런스북 공통소스

<b>📂 뷰</b>
• <b>품목별 / 회사별 / 매트릭스</b>(품목×국가 heatmap)
• <b>📈산업트렌드</b> — 20산업+MTI6: 분류보드(초고성장/턴어라운드/부진·수입모멘텀)·품목카드(수출·MA·YoY·TTM·8지표·해석·원자료)·하위TOP·🔍추가신호·🟢잠정속보·🗄아카이브 (HSK-MTI)
• <b>🏢기업/🗂️전체 보고서</b> — 회사·품목·HS코드 검색 → 월별 수출입(YoY·MoM)+DART 제품구성 AI 종합
• <b>🌏한국 수출</b> — 품목마다 월 추이(금액·물량·단가)·나라별 증감·공장 지역 지도(사업보고서 공장 위치로 회사 추정) · 목록 밖은 HS코드·품명 검색
• <b>📖레퍼런스북</b> — 품목(MTI)↔구성HS10↔산업↔관련상장사(CSV)
• <b>🏷️큐레이션 후보</b> — 갱신일 18:00 미매핑 고수출 품목 DM(0이면 무음)
• <b>🧅나쁜양파 나라별 보드</b> — 수출·수입 품목·종목·회사별·📰한국 수출 카드뉴스(nav 에서 선택) · 채널 캡션 자동 적재 · 새 보드가 생기면 지난 40일 자동 회수

<b>🔎 검색·부가</b> 품목/회사/국가 부분일치(회사 정확일치→회사뷰) · 칩 수출입·잠정/확정·🆕신규 · 📥CSV 탭별 풀데이터 · 모달 과거비교·🔗딥링크·관련종목 시세(네이버 실시간)
<b>🏷️ 배지</b> 🟢수출 🟠수입 · 잠정/확정/합산 · 🟡확정 D-N · 🔴지연 D+N · 🆕7일내 신규

<b>💬 명령어</b> (워치·ignore는 봇 <b>DM</b>에서만)
/help·/start — 이 안내
/watch &lt;검색어&gt; — 품목+관련종목 부분일치 DM · /unwatch item|company &lt;검색어&gt; · /unwatch all
/ignore·/unignore·/ignored &lt;msg_id&gt; — 일일 미등록 검사 제외
/hs &lt;검색어&gt; — HS검색→클릭 핀 · /hs &lt;품목&gt; &lt;코드&gt; 직접 · /unhs · /hslist
/map &lt;표기&gt; &lt;코드&gt; — 시세코드 등록 · /unmap
/customs — 관세청 수출입 · /cost — 비용 · /export — 산업트렌드 스냅샷+🔗링크
※ <b>[비온 인사이트]</b>·<b>DART 공시 릴레이</b>는 자동 skip

<i>최종 갱신 2026-12-25 — 🌏한국 수출(나라·공장 지역) 신설</i>
"""


# 거절한 채널은 프로세스당 한 번만 적는다 — 봇이 관리자인 다른 채널이
# 바쁘면 저널이 그 채널 줄로 덮여 watchdog·진단이 읽을 줄을 밀어낸다.
_DROPPED_CHANNELS: set[int] = set()


def _allowed_channel(chat_id: int) -> bool:
    if not CHANNEL_CHAT_IDS:
        log.info("TRADE_CHANNEL_CHAT_IDS not set — channel chat ID is %s", chat_id)
        return True
    if chat_id in CHANNEL_CHAT_IDS:
        return True
    # ⚠️ 조용히 버리면 릴레이는 '포워드 N/N 성공' 을 찍는데 inbox 는 한 줄도
    # 안 늘고, 그 둘을 가를 흔적이 저널에 없다(2026-09-25 40일 회수 27건 ·
    # 실수 #406 · #12 silent-fail 금지). `trade.bot_health` 가 이 줄을 센다.
    if chat_id not in _DROPPED_CHANNELS:
        _DROPPED_CHANNELS.add(chat_id)
        log.info("dropped channel=%s reason=channel allowed=%s "
                 "(이 채널의 글은 계속 버린다 — 프로세스당 1회만 기록)",
                 chat_id, sorted(CHANNEL_CHAT_IDS))
    return False


def _origin_chat(post):
    """포워드의 원래 채널 — 새 필드(`forward_origin.chat`) 우선, 옛 필드 폴백. 게이트·
    버림 줄·보증 대조가 같은 규칙으로 읽는다(#38)."""
    origin = getattr(post, "forward_origin", None)
    chat = getattr(origin, "chat", None) if origin else None
    if chat is None:
        chat = getattr(post, "forward_from_chat", None)
    return chat


def _origin_msg_id(post):
    """원래 채널의 글 번호 — `_serialize` 의 `forward_origin_message_id` 와 같은 규칙이다.
    릴레이의 중복 제거 키(원래 채널, 원래 글번호)와 보증(`relay_origins`)이 이 짝을 쓴다."""
    origin = getattr(post, "forward_origin", None)
    return (getattr(origin, "message_id", None)
            or getattr(post, "forward_from_message_id", None))


def _origin_matches(post: Message) -> bool:
    """출처 게이트가 이 글을 받나 — 판정은 `_origin_gate`(갈래까지 돌려준다)."""
    return _origin_gate(post)[0]


def _origin_gate(post: Message) -> tuple[bool, str]:
    """Accept a post if it's a real forward from any configured source
    OR a copy-style forward whose body starts with the BeOn header
    OR a repost the Badonions relay vouched for (실수 #411) → (받나, 갈래).

    갈래: 받으면 `any`(목록 없음) · `allowlist` · `beon_header` · `relay_vouch`,
    버리면 보증 대조 결과 `n/a`(채널 글 포워드가 아니다) · `miss`(보증 없음) ·
    `unreadable`(보증 기록을 못 읽었다) — 버림 줄의 `vouch=` 칸이 이걸 적는다.

    Discovery mode (SOURCE_ORIGINS unset) accepts everything. Multiple
    sources (comma-separated in TRADE_SOURCE_ORIGIN) match OR — needed
    since 2026-07-11 when a second Telethon relay (나쁜양파/Badonions)
    started forwarding into the same private channel; without this a
    non-BeOn origin silently fails here and never reaches inbox.jsonl
    (no log line — this is exactly how the Badonion pipeline's forwards
    disappeared despite Telethon reporting them forwarded successfully).
    A False here is logged by the caller (`_log_origin_drop`, #406).
    보증 기록 파일은 **목록·머리글로 못 받은 글에만** 읽는다 — 평소 수신은 그 전에
    끝난다.
    """
    if not SOURCE_ORIGINS:
        return True, "any"

    chat = _origin_chat(post)
    if chat is not None:
        chat_username = (chat.username or "").lower()
        for src in SOURCE_ORIGINS:
            if src.lstrip("-").isdigit():
                if chat.id == int(src):
                    return True, "allowlist"
            elif chat_username == src:
                return True, "allowlist"

    body = post.text or post.caption or ""
    if _BEON_HEADER_RE.search(body):
        return True, "beon_header"

    return _vouch_lookup(post, chat)


# 보증 기록을 못 읽은 사유는 프로세스당 사유마다 한 번만 적는다 — 건마다는 버림 줄의
# `vouch=unreadable` 이 말한다(`_DROPPED_CHANNELS` 와 같은 규약).
_VOUCH_WARNED: set[str] = set()


def _vouch_lookup(post, chat) -> tuple[bool, str]:
    """릴레이가 **이 글**(원래 채널, 원래 글번호)을 보증했나 — 실수 #411.

    나쁜양파가 다른 채널에서 퍼 온 글은 텔레그램이 원래 출처를 달아 보내 위 목록에
    안 걸린다(2026-09-25 27건을 여기서 버렸다). 릴레이가 포워드 **전에** 적어 둔 짝만
    받는다 — 채널을 통째로 허용하지 않는 이유(BeOn 이 같은 채널의 무관 글을 되포워드
    한다)는 `trade.relay_origins` 독스트링. 기록을 못 읽으면 받지 않는다 — 확인 못 한
    글을 받으면 게이트가 없는 것과 같다."""
    cid = getattr(chat, "id", None)
    mid = _origin_msg_id(post)
    if cid is None or mid is None:
        return False, "n/a"
    pairs, err = _relay.load(_relay.path_in(INBOX_DIR))
    if err and err not in _VOUCH_WARNED:
        _VOUCH_WARNED.add(err)
        log.warning("relay_origins 를 못 읽었다(%s) — 보증된 재게시 글도 출처 게이트가 "
                    "버린다(프로세스당 사유마다 1회만 기록)", err)
    if _relay.is_vouched(pairs, cid, mid):
        return True, "relay_vouch"
    return False, ("unreadable" if err else "miss")


def _origin_fields(post) -> tuple:
    """포워드 출처 → (종류, 채널 ID, 사용자명, 원래 글번호) — 버림 줄과 예외 줄이 같은
    규약으로 적는다(#38). 종류는 텔레그램 `forward_origin.type` · 옛 필드만 있으면
    'legacy' · 포워드가 아니면(운영자가 직접 쓴 글·명령) 'none'. `trade.bot_health` 가
    이 넷으로 릴레이 원천의 글인지 가른다 — 원래 글번호는 릴레이가 보증한 재게시
    글인지(`relay_origins`) 대조하는 열쇠다(실수 #411)."""
    origin = getattr(post, "forward_origin", None)
    chat = _origin_chat(post)
    return (getattr(origin, "type", None) or ("legacy" if chat is not None else "none"),
            getattr(chat, "id", None), getattr(chat, "username", None), _origin_msg_id(post))


def _origin_title(post) -> str | None:
    """원래 채널의 제목 — 사용자명이 없는 채널(비공개·ID 뿐)을 사람이 알아보게."""
    return getattr(_origin_chat(post), "title", None)


def _log_origin_drop(post: Message, vouch: str = "?") -> None:
    """출처 게이트가 버린 글을 **사유와 함께** 한 줄 남긴다.

    ⚠️ 왜 있나. 이 게이트는 2026-07-11 에 한 번 나쁜양파 포워드 68건을
    조용히 버렸고(test_bot_origin 독스트링), 그때 출처 목록만 넓히고 **버림
    자체는 계속 조용히** 뒀다. 2026-09-25 40일 회수 27건이 inbox 에 안 들어
    갔을 때 저널에 'ingested' 가 0 이었는데, 그 0 은 '못 받았다' 와 '받고
    여기서 버렸다' 를 가르지 못했다(실수 #406). 드물게만 일어나는 일이라
    건마다 적는다 — 운영자가 채널에 직접 쓴 글 정도다.

    `vouch=` 는 릴레이 보증 대조 결과(`_origin_gate` 갈래), `origin_title` 은 원래
    채널 제목이다 — 이 한 줄만 보고 '어느 채널의 어느 글이고 왜 못 받았나' 가 갈려야
    한다(#356·#82). 제목은 사람이 붙인 자유 문자열이라 **줄 끝**에 repr 로 둔다.
    """
    log.info(
        "dropped msg=%s reason=origin origin_type=%s origin_chat=%s "
        "origin_username=%s origin_msg=%s allowed_origins=%s vouch=%s origin_title=%r",
        getattr(post, "message_id", None), *_origin_fields(post), sorted(SOURCE_ORIGINS),
        vouch, _origin_title(post),
    )


def _log_vouch_accept(post: Message) -> None:
    """보증으로 받은 재게시 글 — 이 경로가 실제로 일했다는 **긍정 증거**다(#79).
    `trade.bot_health` 가 센다."""
    log.info("accepted msg=%s reason=relay_vouch origin_chat=%s origin_msg=%s "
             "origin_title=%r", getattr(post, "message_id", None),
             getattr(_origin_chat(post), "id", None), _origin_msg_id(post),
             _origin_title(post))


def _serialize(post: Message) -> dict:
    """One JSONL row per Telegram message.

    media_group_id ties album siblings together; phase 2's parser joins
    them at read time so we don't need an in-memory buffer here.

    photo_file_unique_id deterministically points at the on-disk media
    path: media/<YYYY-MM-DD>/<file_unique_id>.jpg. The file may or may
    not exist by the time the parser looks (background download could
    still be in flight, or have failed); the parser checks exists().
    """
    origin = getattr(post, "forward_origin", None)
    origin_chat = getattr(origin, "chat", None) if origin else None
    legacy_chat = getattr(post, "forward_from_chat", None)

    photo_uid = None
    photo_fid = None
    if post.photo:
        # Telegram returns multiple sizes; the last is the largest.
        largest = post.photo[-1]
        photo_uid = largest.file_unique_id
        photo_fid = largest.file_id

    return {
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "chat_id": post.chat.id,
        "chat_title": post.chat.title,
        "message_id": post.message_id,
        "media_group_id": post.media_group_id,
        "date": post.date.isoformat() if post.date else None,
        "text": post.text,
        "caption": post.caption,
        "caption_present": bool(post.text or post.caption),
        "forward_origin_type": getattr(origin, "type", None),
        "forward_origin_chat_id": getattr(origin_chat, "id", None)
        or getattr(legacy_chat, "id", None),
        "forward_origin_chat_username": getattr(origin_chat, "username", None)
        or getattr(legacy_chat, "username", None),
        "forward_origin_chat_title": getattr(origin_chat, "title", None)
        or getattr(legacy_chat, "title", None),
        "forward_origin_message_id": getattr(origin, "message_id", None)
        or getattr(post, "forward_from_message_id", None),
        "forward_origin_date": (
            origin.date.isoformat()
            if origin and getattr(origin, "date", None)
            else None
        ),
        "photo_file_unique_id": photo_uid,
        "photo_file_id": photo_fid,
        "has_document": bool(post.document),
    }


def _append_jsonl(record: dict) -> None:
    """Synchronous append. Finishes in <1ms even during a 300-msg burst,
    so the update handler returns to the event loop immediately.
    """
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    with INBOX_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _photo_path(post: Message) -> Path | None:
    """Deterministic on-disk path for a post's photo, keyed by file_unique_id
    so duplicate downloads (Telegram retry, bot restart re-receiving) just
    overwrite the same file instead of creating dupes.
    """
    if not post.photo:
        return None
    largest = post.photo[-1]
    day = (post.date or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    out_dir = MEDIA_ROOT / day
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / f"{largest.file_unique_id}.jpg"


# 백그라운드 태스크의 **강한 참조** — 이벤트 루프는 태스크를 약한 참조로만 들고
# 있어, `create_task` 반환값을 버리면 실행 도중 GC 로 사라질 수 있다(파이썬 문서
# asyncio.create_task 의 'Important'). 사진 다운로드·워치 DM 이 조용히 빠지는 길이었다
# (2026-12-01 리뷰, ruff RUF006). 끝나면 스스로 빠진다.
_BG_TASKS: set = set()


def _spawn_bg(coro) -> "asyncio.Task":
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(_BG_TASKS.discard)
    return task


async def _download_photo_bg(post: Message, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Save the post's largest photo to disk. Runs as a fire-and-forget
    asyncio task so the on_channel_post handler returns immediately.

    Idempotent: skips if the deterministic path already exists. Honors
    Telegram's 429 RetryAfter once, then gives up (BeOn won't re-send;
    the parser handles missing files gracefully).
    """
    global _download_sem
    if _download_sem is None:
        _download_sem = asyncio.Semaphore(DOWNLOAD_CONCURRENCY)

    out_path = _photo_path(post)
    if out_path is None or out_path.exists():
        return

    largest = post.photo[-1]

    async with _download_sem:
        try:
            tg_file = await ctx.bot.get_file(largest.file_id)
            await tg_file.download_to_drive(custom_path=str(out_path))
            log.info("downloaded msg=%s file=%s", post.message_id, out_path.name)
            return
        except RetryAfter as e:
            log.warning(
                "download throttled msg=%s retry_after=%s", post.message_id, e.retry_after
            )
            await asyncio.sleep(e.retry_after + 1)
        except TelegramError as e:
            log.error("download failed msg=%s err=%s", post.message_id, e)
            return

        try:
            tg_file = await ctx.bot.get_file(largest.file_id)
            await tg_file.download_to_drive(custom_path=str(out_path))
            log.info("downloaded (retry) msg=%s file=%s", post.message_id, out_path.name)
        except TelegramError as e:
            log.error("download retry failed msg=%s err=%s", post.message_id, e)


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """/help and /start in a private chat with the bot — replies with
    the pinned-as-spec _HELP_TEXT.
    """
    if update.message is None:
        return
    await update.message.reply_text(
        _HELP_TEXT, parse_mode=ParseMode.HTML, disable_web_page_preview=True
    )


async def on_channel_post(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Fast-path handler. Returns to the event loop within ~1ms so PTB's
    update queue keeps draining at full speed during a 300-message burst.

    Also intercepts /help and /start typed directly in the channel
    (BeOn forwards are filtered later) so the operator can pull up
    the spec from inside Telegram without DM'ing the bot.
    """
    post = update.channel_post
    if not post:
        return
    if not _allowed_channel(post.chat.id):
        return

    text = (post.text or post.caption or "").strip()
    first_word = text.split()[0].lower() if text else ""
    if first_word in ("/help", "/start"):
        await ctx.bot.send_message(
            chat_id=post.chat.id,
            text=_HELP_TEXT,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
            reply_markup=_dm_keyboard(),
        )
        return
    if first_word in (
        "/watch", "/unwatch",
        "/ignore", "/unignore", "/ignored",
        "/hs", "/unhs", "/hslist", "/customs", "/cost",
    ):
        # Per-user / per-operator state has no place in a channel post.
        # Reply once with the DM-only hint and a one-tap keyboard
        # button into the bot DM.
        await ctx.bot.send_message(
            chat_id=post.chat.id,
            text=(
                "⚠️ <b>워치 · ignore 명령은 봇과 1:1 채팅(DM)에서만 동작</b>합니다.\n"
                "아래 버튼을 누르면 봇과의 채팅이 열립니다 → <b>[START]</b> 누르고 "
                "<code>/watch 이오테크닉스</code> 또는 "
                "<code>/ignore 677</code> 같이 입력."
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=_dm_keyboard(),
        )
        return

    accepted, why = _origin_gate(post)
    if not accepted:
        _log_origin_drop(post, why)
        return
    if why == "relay_vouch":
        _log_vouch_accept(post)

    record = _serialize(post)
    _append_jsonl(record)

    log.info(
        "ingested msg=%s mg=%s caption=%s photo=%s",
        post.message_id,
        post.media_group_id or "-",
        len(post.text or post.caption or ""),
        record["photo_file_unique_id"] or "-",
    )

    if post.photo:
        _spawn_bg(_download_photo_bg(post, ctx))

    # Best-effort watchlist DM notify on the captioned (primary) member
    # of an album. Photo-only siblings carry no text so parse_caption
    # returns None and we skip them.
    caption_text = post.text or post.caption or ""
    if caption_text.strip():
        _spawn_bg(_notify_watchers(ctx, caption_text))


# ---------------------------------------------------------------------
# Watchlist commands + DM notify
# ---------------------------------------------------------------------

_WATCH_USAGE = (
    "사용법:\n"
    "/watch &lt;검색어&gt; — 품목+관련종목 둘 다 매칭 (가장 편함)\n"
    "/watch item &lt;검색어&gt; — 품목명만\n"
    "/watch company &lt;검색어&gt; — 관련종목만\n"
    "/watch list — 현재 워치 목록\n"
    "/unwatch item|company &lt;검색어&gt; — 워치 1건 제거\n"
    "/unwatch all — 내 워치 전체 해제 (알림 끄기)\n"
    "검색은 부분일치 (대소문자 무시). 예: '라면'은 '라면 (전국)'·'라면 + 기타 소스'에 모두 매칭."
)


def _format_watch_list(watches: list[dict]) -> str:
    if not watches:
        return "📋 현재 워치 없음.\n\n" + _WATCH_USAGE
    by_kind: dict[str, list[str]] = {}
    for w in watches:
        by_kind.setdefault(w["kind"], []).append(w["pattern"])
    lines = ["📋 <b>현재 워치</b>"]
    for kind in ("item", "company"):
        if kind in by_kind:
            label = "품목" if kind == "item" else "회사"
            for p in by_kind[kind]:
                lines.append(f"• {label}: <code>{_html.escape(p)}</code>")
    lines.append("")
    lines.append(_WATCH_USAGE)
    return "\n".join(lines)


async def cmd_watch(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    user_id = update.effective_user.id
    args = list(ctx.args or [])
    if not args or args[0].lower() == "list":
        with watchlist.session() as conn:
            watches = watchlist.list_for(conn, user_id)
        await update.message.reply_text(
            _format_watch_list(watches), parse_mode=ParseMode.HTML
        )
        return
    sub = args[0].lower()
    if sub in ("item", "company"):
        if len(args) < 2:
            await update.message.reply_text(_WATCH_USAGE, parse_mode=ParseMode.HTML)
            return
        pattern = " ".join(args[1:]).strip()
        with watchlist.session() as conn:
            added = watchlist.add(conn, user_id, sub, pattern)
        label = "품목" if sub == "item" else "회사"
        if added:
            msg = f"✅ <b>{label}</b> 워치 추가: <code>{_html.escape(pattern)}</code>"
        else:
            msg = f"이미 등록됨: {label} <code>{_html.escape(pattern)}</code>"
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
        return
    # No 'item' / 'company' keyword — treat the whole input as a
    # pattern and register it under BOTH kinds so '/watch 이오테크닉스'
    # matches whether 이오테크닉스 shows up as the item name or in
    # 관련종목. /unwatch can still narrow to one side later.
    pattern = " ".join(args).strip()
    with watchlist.session() as conn:
        added_item = watchlist.add(conn, user_id, "item", pattern)
        added_co = watchlist.add(conn, user_id, "company", pattern)
    flavors = []
    if added_item:
        flavors.append("품목")
    if added_co:
        flavors.append("회사")
    if not flavors:
        msg = f"이미 등록됨: <code>{_html.escape(pattern)}</code> (품목+회사 둘 다)"
    else:
        msg = (
            f"✅ 워치 추가: <code>{_html.escape(pattern)}</code> "
            f"({' · '.join(flavors)})\n"
            f"<i>품목 또는 관련종목 중 어디든 들어가면 DM</i>"
        )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_unwatch(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    user_id = update.effective_user.id
    args = list(ctx.args or [])
    # /unwatch all — 내 워치 전체 해제 (사용자 2026-06-12 '다 지워줘').
    if args and args[0].lower() == "all":
        with watchlist.session() as conn:
            n = watchlist.remove_all(conn, user_id)
        msg = (f"🗑 워치 <b>{n}</b>건 전체 해제 — 이제 알림이 오지 않습니다."
               if n else "해제할 워치가 없습니다 (이미 0건).")
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
        return
    if len(args) < 2 or args[0].lower() not in ("item", "company"):
        await update.message.reply_text(
            "사용법: /unwatch item &lt;검색어&gt; · /unwatch company &lt;검색어&gt; · "
            "/unwatch all (전체 해제)",
            parse_mode=ParseMode.HTML,
        )
        return
    sub = args[0].lower()
    pattern = " ".join(args[1:]).strip()
    with watchlist.session() as conn:
        removed = watchlist.remove(conn, user_id, sub, pattern)
    label = "품목" if sub == "item" else "회사"
    if removed:
        msg = f"🗑 <b>{label}</b> 워치 제거: <code>{_html.escape(pattern)}</code>"
    else:
        msg = f"못 찾음: {label} <code>{_html.escape(pattern)}</code>"
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


# ---------------------------------------------------------------------
# Ignore-list commands (`/ignore`, `/unignore`, `/ignored`)
# Operator marks msg_ids that aren't export/import data (BeOn 인사이트
# promos etc.) so the daily 00:00 KST unstored-check stops listing
# them. inbox.jsonl and media files are never touched — reversal via
# /unignore is always safe.
# ---------------------------------------------------------------------

_IGNORE_USAGE = (
    "사용법:\n"
    "/ignore &lt;msg_id&gt; — 무관 자료(BeOn 인사이트 등) 일일 검사에서 제외\n"
    "/unignore &lt;msg_id&gt; — 복구\n"
    "/ignored — 현재 ignore 목록\n"
    "예: 일일 검사 알림에서 'msg=677' 보이면 /ignore 677"
)


def _format_ignored_list() -> str:
    ids = sorted(ignored.load())
    if not ids:
        return "📋 현재 ignore 목록: 0건\n\n" + _IGNORE_USAGE
    header = f"📋 현재 ignore 목록: <b>{len(ids)}</b>건"
    recent = ids[-10:]
    lines = [
        header,
        "최근 10건: " + ", ".join(f"<code>{x}</code>" for x in recent),
        "",
        _IGNORE_USAGE,
    ]
    return "\n".join(lines)


async def cmd_ignore(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    args = list(ctx.args or [])
    if not args or args[0].lower() == "list":
        await update.message.reply_text(
            _format_ignored_list(), parse_mode=ParseMode.HTML
        )
        return
    try:
        mid = int(args[0])
    except ValueError:
        await update.message.reply_text(
            f"<code>{_html.escape(args[0])}</code>는 숫자가 아님. "
            f"msg_id (정수) 형식으로 입력하세요.",
            parse_mode=ParseMode.HTML,
        )
        return
    added = ignored.add(mid)
    if added:
        msg = (
            f"✅ msg <code>{mid}</code> ignore — "
            f"다음 일일 검사부터 알림에서 제외"
        )
    else:
        msg = f"이미 ignore 됨: <code>{mid}</code>"
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_unignore(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    args = list(ctx.args or [])
    if not args:
        await update.message.reply_text(
            _IGNORE_USAGE, parse_mode=ParseMode.HTML
        )
        return
    try:
        mid = int(args[0])
    except ValueError:
        await update.message.reply_text(
            f"<code>{_html.escape(args[0])}</code>는 숫자가 아님. "
            f"msg_id (정수) 형식으로 입력하세요.",
            parse_mode=ParseMode.HTML,
        )
        return
    removed = ignored.remove(mid)
    if removed:
        msg = f"🗑 msg <code>{mid}</code> ignore 해제 — 다음 ingest 사이클에 다시 처리"
    else:
        msg = f"ignore 목록에 없음: <code>{mid}</code>"
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_ignored(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    await update.message.reply_text(
        _format_ignored_list(), parse_mode=ParseMode.HTML
    )


# ---------------------------------------------------------------------
# HS-code pin commands (`/hs`, `/unhs`, `/hslist`)
# Operator maps a BeOn 품목명 → 관세청 HS코드 so trade-bot-customs-fetch
# can pull official monthly figures for it. Opt-in: only pinned items are
# fetched. Mirrors the /ignore family (plain-file state, DM-only). See
# trade/hs_map.py.
# ---------------------------------------------------------------------

_HS_USAGE = (
    "사용법:\n"
    "/hs &lt;검색어&gt; — 한글 또는 숫자(prefix)로 HS코드 검색 → 버튼 클릭으로 핀\n"
    "  예: <code>/hs 반도체</code>, <code>/hs 메모리</code>, <code>/hs 8542</code>\n"
    "/hs &lt;품목&gt; &lt;HS코드&gt; — 직접 핀 (검색 없이)\n"
    "  예: <code>/hs 라면 1902301010</code>\n"
    "/unhs &lt;품목&gt; — 핀 해제\n"
    "/hslist — 현재 핀 목록\n"
    "HS코드는 2·4·6·10자리 숫자. 정확한 10자리가 가장 깔끔."
)

_HS_SEARCH_LIMIT = 20
_HS_CODES_DOWNLOAD_HINT = (
    "🔎 HS코드 검색 데이터가 없습니다.\n"
    "관세청 HS부호 파일(<a href=\"https://www.data.go.kr/data/15049722/fileData.do\">"
    "dataset 15049722</a>, .xlsx)을 받아 호스트의 "
    "<code>~/.trade/hs_codes.xlsx</code> 경로에 저장 후 다시 시도. "
    "(개정 시 같은 경로에 덮어쓰면 자동 반영)\n"
    "검색 없이 직접 등록은 가능: <code>/hs 라면 1902301010</code>"
)


def _hs_search_keyboard(hits, pinned_codes: set[str]):
    """Inline keyboard for a search-result message.

    Each row is one HS-code button; clicking it toggles the pin (즉시
    등록/해제) and the keyboard is rebuilt by the callback. A trailing
    '완료' row closes the picker. Pinned codes get a ✅ prefix so the
    operator can see what's already in at a glance — the source of
    truth is hs_map.tsv, re-read each time the keyboard rebuilds, so
    pins/unpins made elsewhere stay consistent.
    """
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    rows = []
    for h in hits:
        # h.label puts the most specific material first — a non-generic
        # ancestor (황산/인산/포토레지스트), else HS chapter, else nature —
        # so '반도체 제조용' rows become e.g. '황산 · 반도체 제조용'.
        label = h.label
        if len(label) > 38:
            label = label[:37] + "…"
        prefix = "✅ " if h.hs_code in pinned_codes else ""
        rows.append([InlineKeyboardButton(
            f"{prefix}{label} · {h.hs_code}",
            callback_data=f"hs_pin:{h.hs_code}",
        )])
    # Trailing 'done' row — closes the picker without un-doing anything
    # (toggling already wrote to hs_map). callback_data 'hs_done' has its
    # own handler / pattern so it doesn't collide with 'hs_pin:'. The
    # counter is informational, NOT a cap — the operator can keep
    # selecting; phrasing avoids '… 6개 핀' wording that mis-reads as a
    # 6-item limit.
    pin_n = sum(1 for h in hits if h.hs_code in pinned_codes)
    rows.append([InlineKeyboardButton(
        f"✓ 완료  ·  ✅ {pin_n}개 선택 (제한 없음)",
        callback_data="hs_done",
    )])
    return InlineKeyboardMarkup(rows)


def _format_hs_search(hits, total: int, query: str):
    """Build the search-result message + inline keyboard.

    Returns (text, InlineKeyboardMarkup). callback_data = 'hs_pin:<code>'
    so it fits Telegram's 64-byte cap with margin (item name is
    re-looked-up at click time from the same authoritative CSV)."""
    head = f"🔎 <b>'{_html.escape(query)}'</b> 검색 결과 {total}건"
    if total > len(hits):
        head += f" — 상위 {len(hits)}개만 표시 (더 좁혀보세요)"
    head += (
        "\n버튼을 누를 때마다 즉시 핀 등록/해제 (✅ = 핀됨). "
        "<b>선택 개수 제한 없음</b> — 원하는 만큼 누르고 맨 아래 <b>완료</b>."
    )
    pinned = {code for _item, code in hs_map.entries()}
    return head, _hs_search_keyboard(hits, pinned)


def _format_hs_list() -> str:
    pins = hs_map.entries()
    if not pins:
        return "📋 현재 HS 핀: 0건\n\n" + _HS_USAGE
    lines = [f"📋 <b>현재 HS 핀: {len(pins)}건</b>"]
    for item, code in pins:
        lines.append(f"• <code>{_html.escape(item)}</code> → <code>{code}</code>")
    lines.append("")
    lines.append(_HS_USAGE)
    return "\n".join(lines)


async def cmd_hs(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    args = list(ctx.args or [])
    if not args or args[0].lower() == "list":
        await update.message.reply_text(
            _format_hs_list(), parse_mode=ParseMode.HTML
        )
        return

    # Two modes:
    #   1) /hs <품목> <HS코드>   — direct pin (last token is digits AND is a
    #      valid 2/4/6/10-digit HS code). Preserves the original UX so
    #      muscle memory keeps working.
    #   2) /hs <검색어>           — anything else: 한글 keyword, mixed text,
    #      or a numeric prefix (e.g. '8542'). Searches the reference CSV
    #      and returns inline buttons; clicking one pins via the callback.
    if len(args) >= 2 and hs_map.is_valid_hs(args[-1]):
        code = args[-1]
        item = " ".join(args[:-1]).strip()
        try:
            changed = hs_map.add(item, code)
        except ValueError:
            await update.message.reply_text(
                f"<code>{_html.escape(code)}</code>는 올바른 HS코드가 아님 "
                f"(2·4·6·10자리 숫자만). 예: <code>1902301010</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        if changed:
            msg = (
                f"✅ 핀: <code>{_html.escape(item)}</code> → <code>{code}</code>\n"
                f"<i>다음 customs-fetch(매일 01:30 KST)부터 관세청 월 금액 수집</i>"
            )
        else:
            msg = f"이미 동일 핀: <code>{_html.escape(item)}</code> → <code>{code}</code>"
        await update.message.reply_text(msg, parse_mode=ParseMode.HTML)
        return

    # Search mode.
    query = " ".join(args).strip()
    try:
        hits, total = hs_lookup.search(query, limit=_HS_SEARCH_LIMIT)
    except hs_lookup.HsCodeFileMissing:
        await update.message.reply_text(
            _HS_CODES_DOWNLOAD_HINT,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return
    if not hits:
        await update.message.reply_text(
            f"🔎 '<b>{_html.escape(query)}</b>' 검색 결과 0건.\n"
            "다른 키워드(예: 메모리·DRAM·8542) 또는 직접 등록: "
            "<code>/hs 라면 1902301010</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    text, keyboard = _format_hs_search(hits, total, query)
    await update.message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=keyboard,
    )


def _codes_from_keyboard(reply_markup) -> list[str]:
    """Recover the search hits' HS codes from a message's keyboard so we
    can rebuild it after a toggle WITHOUT re-running the search.
    `callback_data` carries the code as 'hs_pin:<code>' for every hit
    row; the trailing 'hs_done' row is skipped."""
    codes: list[str] = []
    if reply_markup is None:
        return codes
    for row in reply_markup.inline_keyboard:
        for btn in row:
            data = btn.callback_data or ""
            if data.startswith("hs_pin:"):
                c = "".join(ch for ch in data.split(":", 1)[1].strip() if ch.isdigit())
                if c:
                    codes.append(c)
    return codes


async def on_hs_pin_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Inline-keyboard click handler for hs_pin:<code> buttons.

    Toggles the pin (즉시 핀 등록/해제) and rebuilds the keyboard so the
    operator can keep selecting more items from the same message. The
    pin name uses hs_lookup's authoritative label (예: '황산 · 반도체
    제조용'), never the truncated button label.
    """
    q = update.callback_query
    if q is None or q.data is None:
        return
    await q.answer()
    if not q.data.startswith("hs_pin:"):
        return
    # Defensive parse: strip + digits-only. Belt-and-braces against any
    # stray character that ever sneaks into callback_data; the real fix
    # was widening is_valid_hs to 2~10 digits (02539b0).
    raw = q.data.split(":", 1)[1]
    code = "".join(ch for ch in raw.strip() if ch.isdigit())
    if not hs_map.is_valid_hs(code):
        log.warning("hs_pin callback rejected: raw=%r parsed=%r", q.data, code)
        await q.answer("잘못된 코드", show_alert=True)
        return
    if update.effective_user is not None:
        operator.remember(update.effective_user.id)

    # Resolve the rich label. Fall back to the bare code if the CSV
    # vanished between search and click (a pin still lands).
    name = code
    try:
        for r in hs_lookup.load():
            if r.hs_code == code:
                name = r.label
                break
    except hs_lookup.HsCodeFileMissing:
        pass

    # TOGGLE: if already pinned at this code, unpin; else pin. Find the
    # existing entry by code (not name) so the toggle is symmetric even
    # if labels differ between two release years.
    pinned_by_code = {c: it for it, c in hs_map.entries()}
    already = code in pinned_by_code
    try:
        if already:
            hs_map.remove(pinned_by_code[code])
            toast = f"해제: {code}"
        else:
            hs_map.add(name, code)
            toast = f"핀: {code}"
    except ValueError:
        await q.answer("핀 실패", show_alert=True)
        return

    # Toast on the spinner button so the operator gets confirmation
    # without losing the picker.
    try:
        await q.answer(toast)
    except Exception:
        pass

    # Rebuild the keyboard against the same hits + the now-updated pin
    # set so the toggled row visibly flips its ✅ marker.
    codes = _codes_from_keyboard(q.message.reply_markup if q.message else None)
    hits: list = []
    try:
        ref = hs_lookup.load()
        by_code = {r.hs_code: r for r in ref}
        hits = [by_code[c] for c in codes if c in by_code]
    except hs_lookup.HsCodeFileMissing:
        pass
    pinned_now = {c for _it, c in hs_map.entries()}
    try:
        await q.edit_message_reply_markup(
            reply_markup=_hs_search_keyboard(hits, pinned_now)
        )
    except Exception as exc:
        # 'Message is not modified' from Telegram when nothing visible
        # changed (e.g. the keyboard ended up identical) — ignore.
        log.debug("hs_pin keyboard edit skipped: %s", exc)


async def on_hs_done_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """'완료' button handler — closes the picker by replacing the message
    body with a summary of what landed in hs_map during this session.
    Pins themselves are already written (toggle handler did it), so this
    is purely a UI close + recap."""
    q = update.callback_query
    if q is None:
        return
    await q.answer()
    codes = _codes_from_keyboard(q.message.reply_markup if q.message else None)
    pinned_codes = {c for _it, c in hs_map.entries()}
    selected = [c for c in codes if c in pinned_codes]
    if not selected:
        body = (
            "✓ 완료 — 이번 화면에서 새로 핀한 항목 없음.\n"
            "<code>/hslist</code>로 전체 핀 목록 확인."
        )
    else:
        # Re-look-up labels for a tidy summary.
        labels: dict[str, str] = {}
        try:
            for r in hs_lookup.load():
                if r.hs_code in selected:
                    labels[r.hs_code] = r.label
        except hs_lookup.HsCodeFileMissing:
            pass
        lines = [f"✅ <b>핀 등록: {len(selected)}건</b>"]
        for c in selected:
            lab = labels.get(c, c)
            lines.append(f"• <code>{_html.escape(lab)}</code> → <code>{c}</code>")
        lines.append("")
        lines.append("<i>다음 customs-fetch(매일 01:30 KST)부터 관세청 월 금액 수집</i>")
        body = "\n".join(lines)
    try:
        await q.edit_message_text(body, parse_mode=ParseMode.HTML)
    except Exception as exc:
        log.debug("hs_done edit skipped: %s", exc)


async def on_beon_skip_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Inline 'beon_skip:<id,id,...>' 버튼 — 반복 재포워드되는 BeOn 메시지를
    탭 한 번으로 영구 차단(사용자 2026-06-15 '형식 안 맞는 거 두 시간마다 계속
    옴'). callback 의 BeOn 소스 msg_id 들을 beon_skip set 에 추가 → backfill_beon
    이 다음 동기화 틱부터 후보에서 제외 → 재포워드 루프 종료. 버튼 제거로 확인."""
    q = update.callback_query
    if q is None or q.data is None or not q.data.startswith("beon_skip:"):
        return
    raw = q.data.split(":", 1)[1]
    ids = [x.strip() for x in raw.split(",") if x.strip().isdigit()]
    if not ids:
        await q.answer("차단할 메시지가 없습니다", show_alert=True)
        return
    try:
        from trade import beon_skip
        total = beon_skip.add(ids)
        await q.answer(f"🚫 {len(ids)}건 차단 — 다시 받지 않습니다 (총 {total})")
        try:                                  # 버튼 제거 + 차단 표시
            await q.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
    except Exception as exc:
        log.warning("beon_skip callback failed: %s", exc)
        try:
            await q.answer("차단 실패 — 다시 시도", show_alert=True)
        except Exception:
            pass


async def cmd_unhs(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    args = list(ctx.args or [])
    if not args:
        await update.message.reply_text(_HS_USAGE, parse_mode=ParseMode.HTML)
        return
    item = " ".join(args).strip()
    removed = hs_map.remove(item)
    if removed:
        msg = f"🗑 핀 해제: <code>{_html.escape(item)}</code>"
    else:
        msg = f"핀 목록에 없음: <code>{_html.escape(item)}</code>"
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def cmd_hslist(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    await update.message.reply_text(
        _format_hs_list(), parse_mode=ParseMode.HTML
    )


_MAP_USAGE = (
    "사용법: <code>/map &lt;관련종목 표기&gt; &lt;6자리코드&gt;</code>\n"
    "예: <code>/map 하나코스 226340</code> · 목록 <code>/map</code> · "
    "해제 <code>/unmap &lt;표기&gt;</code>"
)


async def cmd_map(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """관련종목 시세 코드 즉석 등록 — 대시보드에 안 뜨는 회사를 ssh·커밋 없이
    텔레그램에서 코드 매핑. KIS로 코드를 확인한 뒤 ~/.trade/stock_overrides.json에
    저장(resolve_codes가 _DIRECT_CODES보다 먼저 조회) → 다음 워밍부터 표시.
    인자 없거나 'list'면 현재 등록 목록."""
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    from trade import price_provider as pp
    args = list(ctx.args or [])
    if not args or args[0].lower() == "list":
        ov = pp.list_overrides()
        if not ov:
            await update.message.reply_text(
                "등록된 시세 오버라이드 없음.\n" + _MAP_USAGE,
                parse_mode=ParseMode.HTML)
            return
        lines = "\n".join(
            f"• <code>{_html.escape(k)}</code> → <code>{_html.escape(v)}</code>"
            for k, v in sorted(ov.items()))
        await update.message.reply_text(
            f"📌 <b>시세 코드 오버라이드 {len(ov)}개</b>\n{lines}\n"
            f"<i>해제: /unmap &lt;표기&gt;</i>", parse_mode=ParseMode.HTML)
        return
    if len(args) < 2:
        await update.message.reply_text(_MAP_USAGE, parse_mode=ParseMode.HTML)
        return
    name = " ".join(args[:-1]).strip()
    code = krx_code(args[-1], pad=False)      # 5자리는 오타 — 0 을 채우지 않는다
    if not code:
        await update.message.reply_text(
            f"<code>{_html.escape(args[-1])}</code>는 6자리 종목코드가 아님 "
            f"(예: <code>226340</code> · 영문 혼합 <code>0015G0</code>).",
            parse_mode=ParseMode.HTML)
        return
    # KIS로 실제 시세 확인 — 오등록(틀린 코드) 방지. 블로킹 HTTP(urllib)라
    # to_thread로 — 이벤트루프를 막으면 BeOn 채널 실시간 수신까지 정지함.
    try:
        q = await asyncio.to_thread(pp.get_quote, code)
    except Exception:
        q = None
    if q is None:
        await update.message.reply_text(
            f"⚠️ <code>{code}</code> KIS 시세 없음 — 저장 안 함. "
            f"코드가 맞는지(상장·거래중) 확인해줘.", parse_mode=ParseMode.HTML)
        return
    pp.set_override(name, code)
    # 종목명: KIS가 이름을 안 주면(name==code) KRX 로컬 마스터 역조회 — 운영자가
    # '맞는 회사인지' 응답에서 바로 확인(오등록 방지의 핵심).
    nm = q.name if (q.name and q.name != code) else pp.krx_name_for(code)
    suffix = f" {_html.escape(nm)}" if nm else ""
    await update.message.reply_text(
        f"✅ 등록: <code>{_html.escape(name)}</code> → <code>{code}</code>"
        f"{suffix} · {q.price:,.0f}원\n"
        f"<i>다음 시세 워밍(≤10분)부터 대시보드 표시 · 해제 /unmap "
        f"{_html.escape(name)}</i>", parse_mode=ParseMode.HTML)


async def cmd_unmap(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    from trade import price_provider as pp
    args = list(ctx.args or [])
    if not args:
        await update.message.reply_text(_MAP_USAGE, parse_mode=ParseMode.HTML)
        return
    name = " ".join(args).strip()
    if pp.remove_override(name):
        msg = f"🗑 시세 오버라이드 해제: <code>{_html.escape(name)}</code>"
    else:
        msg = f"오버라이드에 없음: <code>{_html.escape(name)}</code>"
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


def _format_customs() -> str:
    """Body for the /customs DM — DM twin of the dashboard 관세청 패널.
    📌 내 핀(수동, 영구) + 📈 급등률 / 💵 급증액 (자동 발굴, 매일 갱신). Reads
    the same customs.db the dashboard panel uses so the two never drift."""
    from trade import customs, customs_scan

    db = customs.DEFAULT_DB
    parts: list[str] = []

    pins = hs_map.entries()
    if pins and db.exists():
        rows: list[dict] = []
        try:
            with customs.session(db) as conn:
                rows = customs.summary_rows(conn, pins)
        except Exception:
            rows = []
        pin_lines = []
        for r in rows:
            if not r.get("has_data"):
                pin_lines.append(f"• <b>{r['item']}</b>: 수집 대기")
                continue
            pin_lines.append(
                f"• <b>{r['item']}</b>  수출 {customs.fmt_usd(r.get('exp_dlr'))} "
                f"({customs.fmt_pct(r.get('exp_mom'))})  "
                f"· 수입 {customs.fmt_usd(r.get('imp_dlr'))} "
                f"· 무역수지 {customs.fmt_usd(r.get('bal_payments'))}"
            )
        if pin_lines:
            parts.append("📌 <b>내 핀</b> (%d개)" % len(rows))
            parts.extend(pin_lines)

    try:
        surge = customs_scan.render_surge_text(db)
    except Exception:
        surge = ""
    if surge:
        if parts:
            parts.append("")
        parts.append(surge)

    if not parts:
        return (
            "📦 관세청 수출입\n\n아직 수집된 데이터가 없습니다.\n"
            "매일 01:30 KST 전체 스캔 후 +30% 급변 품목이 자동 등록됩니다 "
            "(첫 스캔은 baseline 무음). 수동 추적은 /hs 로 품목을 핀하세요."
        )
    return "📦 <b>관세청 수출입</b>\n" + "\n".join(parts)


async def cmd_customs(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    await update.message.reply_text(
        _format_customs(), parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_cost(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """/cost — honest cost/resource view. Every external dep is free;
    shows that plus disk growth + customs API-quota headroom (the real
    things to watch). No dollar figures because there are none."""
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    await update.message.reply_text(
        cost.format_telegram(), parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def cmd_export(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """/export — 산업트렌드 공유용 단일 HTML을 문서 파일로 전송. 받은 파일을
    지인에게 전달(forward)하거나 공유 시트로 카톡/메일로 넘기면 됨(랩탑 불필요).
    내용은 산업트렌드 데이터뿐이라 외부 공유 안전. LLM 0콜(저장 카드 재사용)."""
    if update.message is None or update.effective_user is None:
        return
    operator.remember(update.effective_user.id)
    from io import BytesIO

    html = None
    purl = None
    try:
        from trade import customs, industry_archive, insights
        with customs.session() as conn:
            try:
                cards = json.loads(insights.get_state(conn, "llm_insight_cards") or "[]")
            except Exception:
                cards = []
            cards = cards if isinstance(cards, list) else []
            html = industry_archive.render_export(conn, cards)
            ym = industry_archive.write_export(conn, cards)   # 월별 스냅샷 동결
            purl = industry_archive.public_share_url(ym)
    except Exception as exc:
        log.warning("/export failed: %s", exc)
    if not html:
        await update.message.reply_text(
            "아직 산업트렌드 데이터가 없습니다 — 다음 확정월(매월 ~15일) 유입 후 다시 시도하세요.")
        return
    bio = BytesIO(html.encode("utf-8"))
    bio.name = "한국수출_산업트렌드.html"
    # 공개 스냅샷 URL(인증 없음·그 시점 동결)이 있으면 같이 안내.
    extra = (f"\n\n🔗 또는 이 공개 링크(그 시점 스냅샷·인증 없음):\n{purl}"
             if purl else "")
    await update.message.reply_document(
        document=bio, filename="한국수출_산업트렌드.html",
        caption="📈 산업트렌드 공유용 — 이 파일을 지인에게 전달하면 그대로 열립니다"
                "(서버·인터넷·로그인 불필요)." + extra,
    )


async def _notify_watchers(ctx: ContextTypes.DEFAULT_TYPE, caption_text: str) -> None:
    """Parse the caption with the live trade parser and DM every user
    whose watch pattern matches the resulting item/stocks. Failures
    swallowed so DM hiccups can't break the ingest hot path.
    """
    try:
        parsed = parse_caption(caption_text)
    except Exception as e:
        log.warning("watchlist parse failed: %s", e)
        return
    if parsed is None:
        return
    try:
        with watchlist.session() as conn:
            users = watchlist.matching_users(conn, parsed.item, parsed.stocks)
    except Exception as e:
        log.warning("watchlist lookup failed: %s", e)
        return
    if not users:
        return

    where = []
    if parsed.region:
        where.append(parsed.region)
    if parsed.country:
        where.append(parsed.country)
    where_str = " → ".join(where)
    dir_label = "수출" if parsed.direction == "export" else "수입"
    status_label = "잠정" if parsed.status == "preliminary" else "확정"
    title = _html.escape(parsed.item)
    if where_str:
        title += f" ({_html.escape(where_str)})"
    lines = [f"🔔 <b>{title}</b>", f"{dir_label} · {status_label}"]
    if parsed.stocks:
        lines.append(
            "관련종목: "
            + " · ".join(_html.escape(s) for s in parsed.stocks[:6])
            + (" 등" if parsed.has_etc or len(parsed.stocks) > 6 else "")
        )
    msg = "\n".join(lines)

    for uid in users:
        try:
            await ctx.bot.send_message(
                chat_id=uid, text=msg, parse_mode=ParseMode.HTML
            )
        except Exception as e:
            log.warning("watch DM failed user=%s err=%s", uid, e)


async def _post_init(app: Application) -> None:
    """Cache the bot's username once at startup so the inline-keyboard
    button on channel /help / /watch hints can point at
    https://t.me/<bot_username> without a getMe round-trip per reply.
    """
    global _BOT_USERNAME
    try:
        me = await app.bot.get_me()
        _BOT_USERNAME = me.username
        log.info("bot username cached: @%s", _BOT_USERNAME)
    except Exception as e:
        log.warning("could not fetch bot username at startup: %s", e)
    # 히트맵 첫 스냅샷 즉시 kick (사용자 2026-06-12 '반영 너무 느려') —
    # 스냅샷이 비어 있을 때만 전 품목 스캔을 백그라운드 subprocess 로 1회
    # 실행해, 배포 직후 '다음 타이머(하루 4회, 최대 ~6h)' 대기를 제거.
    # 스냅샷이 한 번 채워지면 영구 no-op (평소 재시작 영향 0). 스캔은
    # 자체 분당-호흡/콜버짓 가드 보유 — bot 폴링과 무관한 별도 프로세스.
    try:
        from trade import customs, customs_scan
        with customs.session(customs.DEFAULT_DB) as conn:
            customs_scan.init_db(conn)
            empty = not customs_scan.load_heatmap(conn)
        if empty:
            # 중복 킥 가드 (사용자 2026-06-12 '아직 안된듯') — 13개월×97챕터
            # 자가스로틀 스윕은 수 분~수십 분. auto-update 가 잦으면 스캔이
            # 끝나기 전 재시작마다 heatmap 이 여전히 empty → 경쟁 스캔이 중복
            # 기동, API 분당한도/FloodWait 로 둘 다 coverage 미달 → 저장 0 →
            # heatmap 영원히 empty 로 고착. 마커 30분 가드로 단일 스캔 보장
            # (정상 완료분보다 길게; 실패 시 30분 후 자연 재시도).
            import time as _t
            mk = customs.DEFAULT_DB.parent / ".heatmap_kick.ts"
            recent = False
            try:
                recent = mk.exists() and (_t.time() - mk.stat().st_mtime) < 1800
            except Exception:
                recent = False
            if recent:
                log.info("heatmap empty but a scan was kicked <30m ago — "
                         "skip duplicate (in-flight 스윕 보호)")
            else:
                import subprocess
                import sys as _sys
                try:
                    mk.parent.mkdir(parents=True, exist_ok=True)
                    mk.write_text(str(_t.time()), encoding="utf-8")
                except Exception:
                    pass
                # 출력을 파일로 — DEVNULL 이면 스캔이 죽어도 흔적 0 이라
                # 'heatmap 영원히 empty' 원인 추적 불가 (사용자 2026-06-12
                # '하루종일 안 나옴'). tail ~/.trade/scan_customs_kick.log
                _klog_path = customs.DEFAULT_DB.parent / "scan_customs_kick.log"
                try:
                    _klog = open(_klog_path, "ab")
                except Exception:
                    _klog = subprocess.DEVNULL
                subprocess.Popen(
                    [_sys.executable, "-m", "trade.scripts.scan_customs"],
                    stdout=_klog, stderr=subprocess.STDOUT)
                log.info("heatmap snapshot empty — kicked one-off customs "
                         "scan (log: %s)", _klog_path)
    except Exception as e:
        log.warning("heatmap startup kick failed (timer will cover): %s", e)


async def _on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """PTB 가 넘기는 예외를 **한 줄 표식**으로 남긴다 — 트레이스백은 그대로(exc_info).

    ⚠️ 왜 있나(실수 #406 독립 리뷰 M2). 에러 핸들러가 없으면 PTB 는 'No error handlers
    are registered, logging exception.' 만 찍는데, 그 줄은 **어느 업데이트였는지** 말하지
    않는다. 채널 글을 처리하다 예외가 나면(디스크 가득 · inbox 권한) 그 글은 수신 줄도
    버림 줄도 없이 사라지고, `trade.bot_health` 는 그 누락을 '텔레그램이 안 줬다' 로
    읽었다. 이 줄이 메시지 번호까지 적어 '받았는데 처리하다 죽었다' 를 가른다.
    `run_polling` 은 getUpdates 실패(409·네트워크)도 `update=None` 으로 여기 넘긴다 —
    그건 '폴링 오류' 로 따로 적는다(처방이 다르다, #82). 형식은 bot_health `_EXC_RE` 와
    짝이다(회귀가 이 함수를 태워 그 파서로 읽는다).
    채널 글이면 **포워드 출처**도 버림 줄과 같은 규약으로 적는다(2차 독립 리뷰 H1) — 그래야
    bot_health 가 '릴레이 포워드를 놓쳤다(❌)' 와 '채널에 직접 쓴 명령의 답장이 실패했다'
    를 가른다. 수 대조(보냄 vs 받음)는 다른 글의 수신이 이 손실을 덮을 수 있어 이 줄이
    손실의 직접 증거다.
    """
    err = getattr(ctx, "error", None)
    if update is None:
        log.error("polling error exc=%s: %s", type(err).__name__, err, exc_info=err)
        return
    post = getattr(update, "channel_post", None)
    if post is not None:
        log.error("handler error update=channel_post msg=%s origin_type=%s origin_chat=%s "
                  "origin_username=%s origin_msg=%s exc=%s: %s",
                  getattr(post, "message_id", None), *_origin_fields(post),
                  type(err).__name__, err, exc_info=err)
        return
    log.error("handler error update=%s msg=%s exc=%s: %s", type(update).__name__,
              getattr(getattr(update, "effective_message", None), "message_id", None),
              type(err).__name__, err, exc_info=err)


def main() -> None:
    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(_post_init)
        .build()
    )
    app.add_error_handler(_on_error)
    # Commands fire in private chats (DM the bot directly).
    app.add_handler(CommandHandler(["help", "start"], cmd_help))
    app.add_handler(CommandHandler("watch", cmd_watch))
    app.add_handler(CommandHandler("unwatch", cmd_unwatch))
    app.add_handler(CommandHandler("ignore", cmd_ignore))
    app.add_handler(CommandHandler("unignore", cmd_unignore))
    app.add_handler(CommandHandler("ignored", cmd_ignored))
    app.add_handler(CommandHandler("hs", cmd_hs))
    app.add_handler(CommandHandler("unhs", cmd_unhs))
    app.add_handler(CommandHandler("hslist", cmd_hslist))
    app.add_handler(CommandHandler("map", cmd_map))
    app.add_handler(CommandHandler("unmap", cmd_unmap))
    app.add_handler(CommandHandler("customs", cmd_customs))
    app.add_handler(CommandHandler("cost", cmd_cost))
    app.add_handler(CommandHandler("export", cmd_export))
    app.add_handler(CallbackQueryHandler(on_hs_pin_callback, pattern=r"^hs_pin:"))
    app.add_handler(CallbackQueryHandler(on_hs_done_callback, pattern=r"^hs_done$"))
    app.add_handler(CallbackQueryHandler(on_beon_skip_callback, pattern=r"^beon_skip:"))
    # Channel posts (BeOn forwards plus in-channel /help / /start).
    app.add_handler(MessageHandler(filters.ChatType.CHANNEL, on_channel_post))
    # `drop_log=on` 은 이 프로세스가 게이트 버림을 저널에 적는 판이라는 표식이다
    # — `trade.bot_health` 는 이게 없으면 '버림 0건' 을 증거로 쓰지 않는다(옛 판은
    # 버려도 아무것도 안 적었다, 실수 #406). `relay_vouch=on` 은 릴레이가 보증한
    # 재게시 글을 받는 판이라는 표식이다 — 없으면 `trade.bot_health` 가 ❓(rc 2)라
    # 배포 직후 `bot_health && 다시 포워드` 가 봇 재시작 전에 흘러가지 않는다(실수
    # #411·#409). 앞부분 "trade-bot starting" 은 watchdog 가 grep 하므로 바꾸지 말 것
    # (deploy/trade-watchdog.sh).
    log.info(
        "trade-bot starting — inbox=%s media=%s allowed=%s origin=%s concurrency=%d "
        "drop_log=on relay_vouch=on",
        INBOX_PATH,
        MEDIA_ROOT,
        CHANNEL_CHAT_IDS or "<discovery>",
        SOURCE_ORIGINS or "<any>",
        DOWNLOAD_CONCURRENCY,
    )
    # ⚠️ allowed_updates 를 비워 두면 텔레그램은 **마지막으로 누군가 설정한 값**을
    # 계속 쓴다(Bot API getUpdates 문서). 어느 클라이언트든 같은 토큰으로
    # channel_post 를 뺀 목록을 한 번 보내면 이 봇은 재시작해도 채널 글을 영영
    # 못 받는다 — 폴링은 200 이라 watchdog 도 못 잡는다. 매 시작에 명시해
    # 재시작이 그 상태를 풀게 한다(NOAH `bot/telegram_bot.py` 와 같은 규약, #38).
    app.run_polling(allowed_updates=Update.ALL_TYPES)


def _run() -> int:
    """진입점 — 잡히지 않은 예외도 **가림 포매터를 거쳐** 찍는다.

    ⚠️ 인터프리터가 직접 찍는 트레이스백은 로깅을 안 거친다. python-telegram-bot 은
    시작 때 토큰이 거절되면 예외 문구에 토큰을 그대로 싣는다(21.6 `_bot.py`
    'The token `…` was rejected by the server.') — 그 줄이 저널에 평문으로 남는다.
    종료 코드는 전과 같다(1 — systemd 가 실패로 본다)."""
    try:
        main()
    except Exception:                                          # noqa: BLE001
        log.exception("trade-bot crashed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_run())
