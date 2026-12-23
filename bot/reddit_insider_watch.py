"""미국 레딧 게시물 분석 Watcher — t.me/insidertracking 채널 폴링.

t.me/insidertracking 의 "미국 레딧 게시물 분석" 제목 메시지만 우리 NOAH
채널로 forward + 대시보드 archive. 사용자 요청 2026-06-03.

설계:
  * 수집: Telethon userbot (사용자 본인 계정으로 그 채널을 '구독'). 봇은
    남의 채널 멤버가 될 수 없으므로 봇 API 불가 → user client API 사용.
  * 필터: 메시지 첫 줄(또는 본문 시작) 에 '미국 레딧 게시물 분석' 포함 여부.
  * 중복: seen-set (~/.tradingagents/reddit_insider_seen.json) — 채널
    message_id 저장. 첫 run 은 기존 메시지 seen 처리(폭주 방지) — blog
    watch 와 동일 패턴.
  * forward: 우리 NOAH 채널 (CHANNEL_CHAT_IDS) 에 원본 본문 그대로 push.
    LLM 가공 0, 비용 ₩0.
  * archive: ~/.tradingagents/reddit_insider_archive/YYYY-MM-DD/HHMMSS_
    {msg_id}.json — 본문/타임스탬프/채널 source 저장. 대시보드가 읽음.
  * 통합: regenerate_reddit_insider_index() 호출 → archive/reddit_insider.
    html 갱신 (Daily Byte 패턴).

사전 준비물 (.env):
  TG_USER_API_ID       — my.telegram.org 발급 (숫자)
  TG_USER_API_HASH     — my.telegram.org 발급 (32자 hex)
  TG_INSIDER_CHANNEL   — 'insidertracking' (또는 -100... 숫자 ID)
  TG_USER_SESSION      — 세션 파일 경로, 기본 ~/.tradingagents/reddit_user
  TELEGRAM_BOT_TOKEN   — 우리 NOAH 봇 토큰 (forward 용)
  CHANNEL_CHAT_IDS     — 우리 NOAH 채널 ID (comma-separated)

첫 실행:
  .venv/bin/python -m bot.reddit_insider_watch
  → 본인 전화번호 + Telegram 앱 받은 인증코드 입력 (1회). 이후 .session
    파일로 무인 운영.

systemd timer (deploy/reddit-insider-watch.timer): 5분 간격 폴링.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.reddit_insider_watch")

# ── 경로/상수 ──────────────────────────────────────────────────────────────
_HOME_DIR = Path.home() / ".tradingagents"
_SEEN_PATH = _HOME_DIR / "reddit_insider_seen.json"
_ARCHIVE_DIR = _HOME_DIR / "reddit_insider_archive"
_DEFAULT_SESSION = _HOME_DIR / "reddit_user"

# 필터: 제목/본문 첫 줄에 이 phrase 포함 시만 수집.
# 연재 제목 — 원천이 바꿔 왔다. 2026-12-07 VM `--why` 실측: 12-04 「미국 레딧 관심도」 · 12-05 「미국 레딧 관심도는
# 엔비디아, 앤트로픽, 비트코인 집중」 — 옛 제목만 보던 필터가 10-03 이후 새 글을 전부 버렸다(사용자 "레딧게시물
# 업데이트가 안되는데"). 새 제목이 오면 `--why` 가 'title_drift' 로 예시와 함께 알려 준다.
# 원천이 제목을 바꿔 왔다 — 「…게시물 분석」 → 「…베스트 게시물 분석」(10-04~10-29, 2026-12-07 --backfill 실측 22건)
# → 「…관심도」. 화면 문구도 이 튜플에서 파생한다(#38).
_TITLE_MATCHES = ("미국 레딧 게시물 분석", "미국 레딧 베스트 게시물 분석", "미국 레딧 관심도")
_TITLE_MATCH = _TITLE_MATCHES[0]          # 제목을 못 뽑을 때의 기본 카드 제목

# 1회 폴링 시 최근 N개 메시지만 스캔 (대량 backfill 방지).
_FETCH_LIMIT = 30

_KST = timezone(timedelta(hours=9))


def _now_kst() -> datetime:
    return datetime.now(_KST)


# ── seen-set (중복 차단) ──────────────────────────────────────────────────
def _load_seen() -> dict:
    """{'initialized': bool, 'ids': [int...], 'last_msg_id': int}"""
    if not _SEEN_PATH.exists():
        return {"initialized": False, "ids": [], "last_msg_id": 0}
    try:
        return json.loads(_SEEN_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        log.warning("seen 로드 실패 → 초기화: %s", exc)
        return {"initialized": False, "ids": [], "last_msg_id": 0}


def _save_seen(state: dict) -> None:
    try:
        _HOME_DIR.mkdir(parents=True, exist_ok=True)
        # ids 가 무한 누적되지 않게 최근 500개만 유지 (메시지 ID 가 단조
        # 증가하므로 last_msg_id 가 진짜 중복 차단 기준, ids 는 보조).
        ids = list(state.get("ids") or [])[-500:]
        state["ids"] = ids
        _SEEN_PATH.write_text(
            json.dumps(state, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    except Exception as exc:
        log.warning("seen 저장 실패: %s", exc)


# ── 메시지 필터 ───────────────────────────────────────────────────────────
def _matches_filter(text: str) -> bool:
    """첫 줄에 연재 제목(`_TITLE_MATCHES` 중 하나)이 있으면 True."""
    if not text:
        return False
    head = text.strip().split("\n", 1)[0]
    return any(t in head for t in _TITLE_MATCHES)


def _extract_short_title(text: str) -> str:
    """카드 제목용 — 본문 첫 줄 200자 cap. 원본 그대로."""
    if not text:
        return _TITLE_MATCH
    first = text.strip().split("\n", 1)[0]
    return first[:200]


def _strip_md_bold(text: str) -> str:
    """소스 채널의 '**bold**' 마크다운 마커 제거 (사용자 요청 2026-06-04).
    우리 forward 는 plain text 라 '**' 가 렌더 안 되고 그대로 노출됨 →
    제목/본문에서 '**' 만 제거 (내용·단일 '*'·'·' 불릿은 보존). forward +
    archive 양쪽에 동일 적용해 텔레그램·대시보드 표시 일관성 유지."""
    if not text:
        return text
    return text.replace("**", "")


# ── archive ───────────────────────────────────────────────────────────────
def _image_dir() -> Path:
    """대시보드가 서빙하는 archive/ 아래 — 카드가 `<img src="reddit_insider_img/…">` 로 싣는다(Daily Byte 패턴)."""
    from bot.archive import ARCHIVE_ROOT
    return Path(ARCHIVE_ROOT) / "reddit_insider_img"


def _save_image(msg_id: int, photo: bytes | None) -> str:
    """사진을 저장하고 archive/ 기준 상대경로를 돌려준다. 없거나 실패면 ''(사유는 로그)."""
    if not photo:
        return ""
    try:
        d = _image_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{int(msg_id)}.jpg").write_bytes(photo)
        return f"reddit_insider_img/{int(msg_id)}.jpg"
    except Exception as exc:                                   # noqa: BLE001
        log.warning("image write failed msg=%s: %s", msg_id, exc)
        return ""


def _save_archive(msg_id: int, ts_iso: str, text: str, *, when: datetime | None = None,
                  photo: bytes | None = None) -> None:
    """ingest 저장 — 대시보드 + 향후 재참조용. body 는 원본 그대로 보관. `when` = 기록 날짜(기본 지금) — 되찾기
    (`--backfill`)는 원래 게시 시각을 넘겨 화면이 그 글을 게시한 날에 묶는다."""
    try:
        now = when.astimezone(_KST) if when else _now_kst()
        date_iso = now.date().isoformat()
        day_dir = _ARCHIVE_DIR / date_iso
        day_dir.mkdir(parents=True, exist_ok=True)
        path = day_dir / f"{now:%H%M%S}_{msg_id}.json"
        rec = {
            "ts": now.isoformat(timespec="seconds"),
            "_date": date_iso,
            "msg_id": int(msg_id),
            "source_ts": ts_iso,
            "title": _extract_short_title(text),
            "body": text,
            "source": "t.me/insidertracking",
        }
        img = _save_image(msg_id, photo)
        if img:
            rec["image"] = img
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        log.info("archive saved: %s", path.name)
    except Exception as exc:
        log.warning("archive write failed: %s", exc)


# ── Telegram push (우리 봇 → 우리 채널) ─────────────────────────────────
_CAPTION_CAP = 1024     # 텔레그램 사진 캡션 상한(글자)


def _send_photo(token: str, chat: str, photo: bytes, caption: str) -> bool:
    """sendPhoto multipart — 외부 의존 없이 urllib 로."""
    import uuid
    bnd = uuid.uuid4().hex
    parts = []
    for k, v in (("chat_id", chat), ("caption", caption)):
        if v:
            parts.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    parts.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"reddit.jpg\"\r\n"
                 "Content-Type: image/jpeg\r\n\r\n".encode("utf-8") + photo + b"\r\n")
    parts.append(f"--{bnd}--\r\n".encode("utf-8"))
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendPhoto", data=b"".join(parts),
                                 method="POST", headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status != 200:
                log.warning("sendPhoto HTTP %d chat=%s", resp.status, chat)
                return False
            return True
    except Exception as exc:                                   # noqa: BLE001
        log.warning("sendPhoto 실패 chat=%s: %s", chat, type(exc).__name__)
        return False


def _push_to_noah_channel(text: str, photo: bytes | None = None) -> bool:
    """우리 NOAH 봇으로 우리 채널에 forward. sendMessage HTTP API 직접 호출
    (python-telegram-bot 의존 안 함 — Telethon 과 라이브러리 충돌 회피).

    ⚠️ 2026-12-08: 원천의 「미국 레딧 관심도」 연재는 **제목 한 줄 + 사진**이고 내용이 사진에 있다(`--why` 실측
    3건 모두). 글자만 보내면 제목 한 줄만 간다 — 사진이 있으면 사진에 글을 캡션으로 붙여 보낸다. 캡션이 상한을
    넘으면 사진 뒤에 글을 따로 보낸다. 사진 전송이 실패하면 글이라도 보낸다(전부 잃지 않게)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_ids_raw = os.environ.get("CHANNEL_CHAT_IDS", "")
    chat_ids = [c.strip() for c in chat_ids_raw.split(",") if c.strip()]
    if not token or not chat_ids:
        log.error("TELEGRAM_BOT_TOKEN / CHANNEL_CHAT_IDS 미설정")
        return False
    if photo:
        fits = len(text) <= _CAPTION_CAP
        ok = True
        rest = []
        for chat in chat_ids:
            if _send_photo(token, chat, photo, text if fits else ""):
                if not fits:
                    rest.append(chat)
            else:
                ok = False
                rest.append(chat)          # 사진이 실패한 채널엔 글이라도
        if not rest:
            return ok
        chat_ids = rest
    # Telegram 4096 char cap — split on blank lines.
    chunks: list[str] = []
    cap = 3900  # leave headroom
    cur = ""
    for para in text.split("\n\n"):
        candidate = (cur + "\n\n" + para) if cur else para
        if len(candidate.encode("utf-16-le")) // 2 > cap:
            if cur:
                chunks.append(cur)
            cur = para
        else:
            cur = candidate
    if cur:
        chunks.append(cur)
    if not chunks:
        chunks = [text[:cap]]

    base = f"https://api.telegram.org/bot{token}/sendMessage"
    ok_all = True
    for chat in chat_ids:
        for chunk in chunks:
            data = urllib.parse.urlencode({
                "chat_id": chat,
                "text": chunk,
                "disable_web_page_preview": "true",
            }).encode("utf-8")
            req = urllib.request.Request(base, data=data, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    if resp.status != 200:
                        log.warning("sendMessage HTTP %d chat=%s",
                                    resp.status, chat)
                        ok_all = False
            except Exception as exc:
                log.warning("sendMessage 실패 chat=%s: %s", chat, exc)
                ok_all = False
    return ok_all


# ── 메인 ──────────────────────────────────────────────────────────────────
async def _download_photo(client, m) -> bytes | None:
    """글에 사진이 붙어 있으면 그 바이트. 없거나 받기 실패면 None(실패는 로그 — 글은 그래도 보낸다)."""
    if not getattr(m, "photo", None):
        return None
    try:
        data = await client.download_media(m, file=bytes)
        return data or None
    except Exception as exc:                                   # noqa: BLE001
        log.warning("사진 받기 실패 msg=%s: %s", getattr(m, "id", "?"), type(exc).__name__)
        return None


async def _run_async(client=None) -> int:
    """Telethon 으로 채널 폴링 → 필터 → forward + archive.

    `client` 를 주면(상시 리스너 `bot.tg_poll_listener`, 2026-12-23) 이미 연결된 그 클라이언트로 한 번 훑고
    **끊지 않는다** — 매 분 접속·인증을 되풀이하지 않게. 안 주면 옛 oneshot 그대로(접속 → 훑기 → 끊기)."""
    try:
        from telethon import TelegramClient
        from telethon.errors import (
            SessionPasswordNeededError, FloodWaitError,
        )
    except ImportError:
        log.error("telethon 미설치 — pip install telethon (또는 make install)")
        return 2

    api_id = os.environ.get("TG_USER_API_ID", "").strip()
    api_hash = os.environ.get("TG_USER_API_HASH", "").strip()
    channel = os.environ.get("TG_INSIDER_CHANNEL", "insidertracking").strip()
    session_path = os.environ.get(
        "TG_USER_SESSION", str(_DEFAULT_SESSION)).strip()
    if not api_id or not api_hash:
        log.error("TG_USER_API_ID / TG_USER_API_HASH 미설정 — "
                  "https://my.telegram.org 에서 발급 후 .env 추가")
        return 2
    try:
        api_id_int = int(api_id)
    except ValueError:
        log.error("TG_USER_API_ID 는 정수여야 함")
        return 2

    Path(session_path).parent.mkdir(parents=True, exist_ok=True)

    state = _load_seen()
    seen_ids = set(state.get("ids") or [])
    last_msg_id = int(state.get("last_msg_id") or 0)
    initialized = bool(state.get("initialized"))

    own = client is None
    if own:
        client = TelegramClient(session_path, api_id_int, api_hash)
        try:
            await client.start()  # 첫 실행 시 인증 코드 prompt (CLI)
        except SessionPasswordNeededError:
            log.error("2단계 인증 비밀번호 필요 — 첫 실행 시 직접 prompt 응답")
            return 2
        except Exception as exc:
            log.error("Telethon 클라이언트 시작 실패: %s", exc)
            return 2

    new_pushed = 0
    new_archived = 0
    try:
        # 최근 N개 메시지 (newest first)
        msgs = []
        try:
            async for msg in client.iter_messages(channel, limit=_FETCH_LIMIT):
                msgs.append(msg)
        except FloodWaitError as exc:
            log.warning("FloodWait %ss — 다음 폴링으로 연기", exc.seconds)
            return 0
        except Exception as exc:
            log.error("iter_messages 실패 (채널 %s): %s", channel, exc)
            return 1

        # 채널을 읽는 데 성공 = 수집기 생존(새 포워드 0건인 날에도).
        try:
            from bot import feed_health as _fh
            _fh.mark("reddit")
        except Exception:
            pass

        # 시간순(오래된→최근) 정렬해 순서대로 push (사용자가 시간 순으로
        # 보게 — newest_first 로 push 하면 채널에서 뒤집힘).
        msgs.sort(key=lambda m: m.id)

        # 첫 실행: 모두 seen 처리만 (폭주 방지) — blog_watch 와 동일 정책.
        if not initialized:
            log.info("첫 실행 → 기존 메시지 %d개 seen 처리(push 없음)", len(msgs))
            for m in msgs:
                seen_ids.add(int(m.id))
                if int(m.id) > last_msg_id:
                    last_msg_id = int(m.id)
            state.update({
                "initialized": True, "ids": sorted(seen_ids),
                "last_msg_id": last_msg_id,
            })
            _save_seen(state)
            return 0

        # 통상 폴링: 새 메시지만 필터 → forward + archive
        for m in msgs:
            mid = int(m.id)
            if mid in seen_ids or mid <= last_msg_id:
                continue
            text = _strip_md_bold((m.text or m.message or "").strip())
            # 모든 메시지 ID 를 seen 에 추가 (필터 통과 못한 것도) →
            # 다음 폴링에서 다시 검사 안 함.
            seen_ids.add(mid)
            if mid > last_msg_id:
                last_msg_id = mid
            if not _matches_filter(text):
                continue
            ts_iso = (m.date or _now_kst()).isoformat() if m.date else ""
            photo = await _download_photo(client, m)
            # archive 먼저 (실패해도 push 는 시도)
            _save_archive(mid, ts_iso, text, photo=photo)
            new_archived += 1
            if _push_to_noah_channel(text, photo=photo):
                new_pushed += 1

        state.update({
            "initialized": True, "ids": sorted(seen_ids),
            "last_msg_id": last_msg_id,
        })
        _save_seen(state)
    finally:
        if own:
            await client.disconnect()

    log.info("reddit_insider: 신규 push %d / archive %d",
             new_pushed, new_archived)

    # 대시보드 페이지 갱신 (있을 때만 trigger)
    if new_archived > 0:
        try:
            from bot.dashboard import regenerate_reddit_insider_index
            regenerate_reddit_insider_index()
        except Exception as exc:
            log.warning("reddit_insider dashboard regen 실패: %s", exc)

    return 0


# ── 진단(사용자 2026-12-06 "레딧게시물 업데이트가 안되는데 텔레그램원천채널에서 업데이트를 중단한거야?") ──────
# 수집기는 채널을 읽는 데 성공하면 '점검' 시각을 찍지만(`feed_health.mark`) 제목 필터에 안 맞는 글은 **조용히**
# 버린다 — 그래서 '원천이 연재를 멈췄다' 와 '제목이 바뀌어 필터가 못 잡는다' 가 같은 화면(마지막 포워드만 낡음)이다
# (#52·#82). 같은 채널을 읽기만 해서 갈래를 가른다(seen·아카이브·점검 도장 무변경, #264).
_WHY_SCAN = 200
_STALE_DAYS = 3
_NEAR_WORDS = ("레딧", "reddit", "Reddit", "REDDIT", "게시물 분석")


def why_verdict(msgs: list[tuple[datetime, str]], now: datetime) -> tuple[str, list[str]]:
    """(갈래, 설명 줄) — msgs = 채널 최근 글 [(시각, 본문)] 최신 → 과거. 갈래:
    'no_posts'(못 읽음·0건) · 'channel_quiet'(채널 자체가 `_STALE_DAYS` 일 넘게 조용) · 'title_drift'(레딧 비슷한
    글은 있는데 필터에 안 맞음 — 제목이 바뀜) · 'series_stopped'(채널은 글을 올리는데 레딧 관련 글이 없음) ·
    'ok'(최근에 필터에 맞는 글이 있음)."""
    if not msgs:
        return "no_posts", ["채널에서 글을 하나도 읽지 못했습니다(권한·채널 이름 확인)."]
    last_at = msgs[0][0]
    hits = [(t, x) for t, x in msgs if _matches_filter(x)]
    # 비슷한 제목은 필터와 **같은 범위**(첫 줄)에서만 찾는다 — 본문에 Reddit 이 언급된 뉴스를 '제목 변경' 으로 읽으면
    # 멀쩡한 필터를 고치라고 하게 된다(독립 리뷰 2026-12-06)
    near = [(t, x) for t, x in msgs if not _matches_filter(x)
            and any(w in (x or "").strip().split("\n", 1)[0] for w in _NEAR_WORDS)]
    span = f"최근 {len(msgs)}건({msgs[-1][0]:%m-%d} ~ {last_at:%m-%d %H:%M})"
    lines = [f"채널 마지막 글 {last_at:%Y-%m-%d %H:%M} · {span} 중 필터({' · '.join(_TITLE_MATCHES)}) 일치 {len(hits)}건"
             + (f" · 마지막 일치 {hits[0][0]:%Y-%m-%d %H:%M}" if hits else "")]
    if (now - last_at).days > _STALE_DAYS:
        return "channel_quiet", lines + [f"⏸ 원천 채널이 {(now - last_at).days}일째 아무 글도 올리지 않았습니다 — 우리 쪽 문제가 아닙니다."]
    if near and (not hits or near[0][0] > hits[0][0]):
        ex = " / ".join(f"{t:%m-%d} 「{(x or '').strip().splitlines()[0][:50]}」" for t, x in near[:3])
        return "title_drift", lines + [f"⚠️ 레딧 관련으로 보이는 글 {len(near)}건이 필터에 안 맞습니다(제목이 바뀐 것으로 보임): {ex}",
                                       "→ 필터 목록(`_TITLE_MATCHES`)에 새 제목을 더해야 합니다."]
    if not hits:
        heads = " / ".join(f"{t:%m-%d} 「{(x or '').strip().splitlines()[0][:30] if (x or '').strip() else '(사진·첨부)'}」"
                           for t, x in msgs[:3])
        return "series_stopped", lines + [f"⏸ 채널은 글을 올리지만 {span} 안에 레딧 분석 글이 없습니다 — 원천이 이 연재를 멈춘 것으로 보입니다"
                                          f"(최근 글: {heads})."]
    # 일치 글이 스캔 창 안에 있어도 **오래됐으면** 연재가 멈춘 것이다 — 채널은 계속 글을 올리는데 마지막 일치가
    # `_STALE_DAYS` 일 넘게 지났으면 'ok' 가 아니다(독립 리뷰 2026-12-06: 14일 전 일치 1건이 '✅' 로 읽혔다)
    age = (now - hits[0][0]).days
    if age > _STALE_DAYS:
        return "series_stopped", lines + [f"⏸ 채널은 계속 글을 올리지만 마지막 레딧 분석 글이 {age}일 전입니다 — "
                                          "원천이 이 연재를 멈춘 것으로 보입니다(우리 수집기 문제가 아닙니다)."]
    return "ok", lines + ["✅ 최근 일치 글이 있습니다 — 수집기가 그 글을 받았는지는 아카이브 날짜와 대조하세요."]



def message_shape(m, siblings: list | None = None) -> str:
    """원본 글의 모양 한 줄 — 글자 수·줄 수·첨부 종류·앨범 장수·링크 수. 우리 포워드는 글자만 보내므로
    '본문이 첨부에 있다' 인지 '원본도 한 줄' 인지 가른다."""
    text = (getattr(m, "message", None) or getattr(m, "text", None) or "").strip()
    media = getattr(m, "media", None)
    kind = "없음"
    if media is not None:
        n = type(media).__name__
        kind = {"MessageMediaPhoto": "사진", "MessageMediaDocument": "파일·영상",
                "MessageMediaWebPage": "링크 미리보기"}.get(n, n)
    gid = getattr(m, "grouped_id", None)
    album = sum(1 for x in (siblings or []) if gid and getattr(x, "grouped_id", None) == gid) if gid else 0
    ents = getattr(m, "entities", None) or []
    links = sum(1 for e in ents if type(e).__name__ in ("MessageEntityTextUrl", "MessageEntityUrl"))
    at = getattr(m, "date", None)
    when = at.astimezone(_KST).strftime("%m-%d %H:%M") if at else "?"
    short = len(text) < 120
    verdict = ("→ 본문이 첨부에 있다 — 우리 채널엔 글자만 갔다" if media is not None and short
               else "→ 본문이 링크 너머에 있다" if short and links
               else "→ 원본도 짧은 글이다(빠진 것 없음)" if short
               else "→ 본문 글자가 있다 — 우리 채널에도 그대로 갔어야 한다")
    return (f"{when} id={getattr(m, 'id', '?')} · 글자 {len(text)}자 {text.count(chr(10)) + 1 if text else 0}줄 · "
            f"첨부 {kind}" + (f" · 앨범 {album}장" if album else "") + f" · 링크 {links}개 {verdict}")

async def _why_async() -> int:
    import shutil
    import tempfile
    api_id = os.environ.get("TG_USER_API_ID", "").strip()
    api_hash = os.environ.get("TG_USER_API_HASH", "").strip()
    channel = os.environ.get("TG_INSIDER_CHANNEL", "insidertracking").strip()
    session_path = os.environ.get("TG_USER_SESSION", str(_DEFAULT_SESSION)).strip()
    print(f"# reddit_insider --why · 인터프리터 {sys.executable} · 채널 {channel} · 읽기 전용(seen·아카이브 무변경)")
    try:
        from telethon import TelegramClient
    except ImportError:
        print("❌ telethon 미설치 — 판정 불가(수집기와 같은 venv 로 실행하세요)")
        return 2
    if not api_id or not api_hash:
        print("❌ TG_USER_API_ID / TG_USER_API_HASH 미설정 — 판정 불가")
        return 2
    try:
        api_id_int = int(api_id)
    except ValueError:
        print("❌ TG_USER_API_ID 가 정수가 아닙니다 — 판정 불가")
        return 2
    src = Path(session_path if session_path.endswith(".session") else session_path + ".session")
    if not src.exists():
        print(f"❌ 세션 파일이 없습니다({src}) — 판정 불가(수집기도 같은 이유로 못 읽습니다)")
        return 2
    # 세션 SQLite 를 **사본**으로 연다 — 타이머가 같은 순간 수집기를 띄우면 원본을 둘이 열어 'database is locked'
    # 로 한쪽 폴링이 날아간다(독립 리뷰 2026-12-06 · trade 백필 진단과 같은 처방)
    tmp = tempfile.mkdtemp(prefix="reddit_why_")
    try:
        shutil.copy2(src, Path(tmp) / "s.session")
        client = TelegramClient(str(Path(tmp) / "s"), api_id_int, api_hash)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                print("❌ 세션이 인증되지 않았습니다 — 판정 불가(수집기도 같은 이유로 못 읽습니다)")
                return 2
            raw = [m async for m in client.iter_messages(channel, limit=_WHY_SCAN)]
            msgs = [(m.date.astimezone(_KST) if m.date else _now_kst(),
                     _strip_md_bold((m.text or m.message or "").strip())) for m in raw]
        except Exception as exc:                                   # noqa: BLE001
            print(f"❌ 채널을 읽지 못했습니다({type(exc).__name__}: {str(exc)[:160]}) — 판정 불가"
                  "(채널 이름 TG_INSIDER_CHANNEL · 요청 제한(FloodWait) 확인)")
            return 2
        finally:
            await client.disconnect()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    kind, lines = why_verdict(msgs, _now_kst())
    for ln in lines:
        print(ln)
    # 2026-12-08 사용자: 재개된 「관심도」 글이 우리 채널에 **제목 한 줄**로만 왔다. 수집기는 글자(text)만 보내므로
    # 원본의 내용이 사진·앨범·링크 미리보기에 있으면 그 부분은 빠진다 — 원본 모양을 재서 말한다(#12·#82).
    shapes = [message_shape(m, raw) for m in raw if _matches_filter(_strip_md_bold((m.text or m.message or "").strip()))][:3]
    for sh in shapes:
        print("  원본 모양 " + sh)
    print(f"판정: {kind}")
    return 0 if kind in ("ok", "channel_quiet", "series_stopped") else 1


# ── 되찾기(사용자 2026-12-07 — 제목이 바뀐 동안 버린 글) ────────────────────────────────────────────
# 폴링은 필터에 안 맞은 글도 seen 에 넣어 다시 보지 않으므로, 필터를 고쳐도 지난 글은 돌아오지 않는다(#18·#403).
# 채널을 연재 낱말로 검색해 기간 안에서 **아직 아카이브에 없는** 일치 글만 원래 게시 날짜로 아카이브에 넣는다.
# 우리 채널로는 **보내지 않는다** — 두 달치를 한꺼번에 밀어 넣으면 알림 폭주다(화면에서만 되찾는다).
_BACKFILL_DAYS = 70
_SEARCH_WORD = "미국 레딧"


def archived_ids() -> set[int]:
    """아카이브에 이미 있는 원천 글 번호 — 파일 이름 끝(`HHMMSS_{msg_id}.json`)에서 읽는다."""
    out: set[int] = set()
    if _ARCHIVE_DIR.exists():
        for f in _ARCHIVE_DIR.glob("*/*.json"):
            tail = f.stem.rsplit("_", 1)[-1]
            if tail.isdigit():
                out.add(int(tail))
    return out


def select_backfill(msgs: list[tuple[int, datetime, str]], cutoff: datetime, have: set[int]) -> list:
    """되찾을 글 — 기간 안 · 필터 일치 · 아직 아카이브에 없음 · 오래된 것부터(순수)."""
    pick = [(mid, t, x) for mid, t, x in msgs if t >= cutoff and mid not in have and _matches_filter(x)]
    return sorted(pick, key=lambda m: m[0])


def skipped_heads(msgs: list[tuple[int, datetime, str]], cutoff: datetime, have: set[int]) -> list[str]:
    """검색에 걸렸지만 넣지 않은 글의 갈래별 한 줄 — 「이미 보관」 은 빼고, 제목 불일치만 첫 줄과 함께(순수).
    사용자 2026-12-07 "그 30건 찾아서" — 105건 중 30건이 왜 빠졌는지 출력이 말하지 않았다(#82)."""
    out = []
    for mid, t, x in sorted(msgs, key=lambda m: m[0]):
        if t < cutoff or mid in have or _matches_filter(x):
            continue
        head = (x or "").strip().split("\n", 1)[0][:70] or "(사진·첨부만)"
        out.append(f"  {t:%m-%d %H:%M} #{mid} 「{head}」")
    return out


async def _backfill_async(days: int) -> int:
    import shutil
    import tempfile
    from telethon import TelegramClient
    api_id = os.environ.get("TG_USER_API_ID", "").strip()
    api_hash = os.environ.get("TG_USER_API_HASH", "").strip()
    channel = os.environ.get("TG_INSIDER_CHANNEL", "insidertracking").strip()
    session_path = os.environ.get("TG_USER_SESSION", str(_DEFAULT_SESSION)).strip()
    src = Path(session_path if session_path.endswith(".session") else session_path + ".session")
    print(f"# reddit_insider --backfill {days}일 · 채널 {channel} · 아카이브만(우리 채널로 보내지 않음)")
    if not api_id or not api_hash or not src.exists():
        print("❌ 자격증명 또는 세션 파일이 없습니다 — 되찾기 못 함")
        return 2
    cutoff = _now_kst() - timedelta(days=days)
    tmp = tempfile.mkdtemp(prefix="reddit_backfill_")
    msgs: list[tuple[int, datetime, str]] = []
    raw_by_id: dict = {}
    photos: dict[int, bytes] = {}
    try:
        shutil.copy2(src, Path(tmp) / "s.session")      # 수집기와 세션 잠금이 겹치지 않게(사본)
        client = TelegramClient(str(Path(tmp) / "s"), int(api_id), api_hash)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                print("❌ 세션이 인증되지 않았습니다 — 되찾기 못 함")
                return 2
            async for m in client.iter_messages(channel, search=_SEARCH_WORD):
                at = m.date.astimezone(_KST) if m.date else _now_kst()
                if at < cutoff:
                    break
                msgs.append((int(m.id), at, _strip_md_bold((m.text or m.message or "").strip())))
                raw_by_id[int(m.id)] = m
            # 사진 연재(「관심도」)는 내용이 사진에 있다 — 아카이브에 넣을 글의 사진도 같이 받는다(2026-12-08)
            _have = archived_ids()
            for mid, at, text in select_backfill(msgs, cutoff, _have):
                ph = await _download_photo(client, raw_by_id.get(mid))
                if ph:
                    photos[mid] = ph
        except Exception as exc:                                   # noqa: BLE001
            print(f"❌ 채널 검색 실패({type(exc).__name__}: {str(exc)[:160]})")
            return 2
        finally:
            await client.disconnect()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    have = archived_ids()
    pick = select_backfill(msgs, cutoff, have)
    skipped = skipped_heads(msgs, cutoff, have | {m[0] for m in pick})
    for mid, at, text in pick:
        _save_archive(mid, at.isoformat(), text, when=at, photo=photos.get(mid))
    print(f"검색 결과 {len(msgs)}건('{_SEARCH_WORD}', {cutoff:%Y-%m-%d} 이후) 중 연재 제목 일치·미보관 {len(pick)}건을 아카이브에 넣었습니다"
          + (f" ({pick[0][1]:%m-%d} ~ {pick[-1][1]:%m-%d})" if pick else ""))
    already = sum(1 for mid, t, _ in msgs if t >= cutoff and mid in have)
    print(f"  · 이미 보관 {already}건 · 제목 불일치 {len(skipped)}건"
          + (" — 아래 첫 줄이 연재 글이면 그 제목을 `_TITLE_MATCHES` 에 더해야 합니다:" if skipped else ""))
    for ln in skipped:
        print(ln)
    if pick:
        try:
            from bot.dashboard import regenerate_reddit_insider_index
            regenerate_reddit_insider_index()
            print("✅ 대시보드 페이지를 다시 만들었습니다")
        except Exception as exc:                                   # noqa: BLE001
            print(f"⚠️ 대시보드 재생성 실패({exc}) — 다음 수집 때 다시 만듭니다")
    return 0


def run() -> int:
    """동기 진입점 (systemd / CLI 용)."""
    return asyncio.run(_run_async())


def main() -> int:
    logging.basicConfig(
        stream=sys.stderr,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        level=logging.INFO,
    )
    # .env 로드 (blog_watch / daily_kr_flow 패턴 mirror)
    try:
        from dotenv import load_dotenv
        repo_root = Path(__file__).resolve().parent.parent
        env_path = repo_root / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)
    except ImportError:
        pass
    if "--why" in sys.argv[1:]:
        return asyncio.run(_why_async())
    if "--backfill" in sys.argv[1:]:
        i = sys.argv.index("--backfill")
        nxt = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
        return asyncio.run(_backfill_async(int(nxt) if nxt.isdigit() else _BACKFILL_DAYS))
    return run()


if __name__ == "__main__":
    sys.exit(main())
