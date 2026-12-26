"""레딧·자산 상시 Telethon 리스너(사용자 2026-12-23 "해보자").

옛 구조는 systemd 타이머 둘이 1분(레딧 `reddit-insider-watch`)·10분(자산 `portfolio-watch`)마다 파이썬을 새로 띄워
같은 유저 세션으로 **매번 접속·인증**하고 끊었다(하루 약 2,200번). 이 프로세스는 한 번 접속한 채로 같은 주기에
두 수집기(`reddit_insider_watch._run_async` · `portfolio_watch._run_async`)를 **그 연결로** 부른다 — 수집 로직
(필터·seen·포워드·아카이브)은 한 글자도 복제하지 않는다(#38).

안전장치:
  · 두 타이머는 끄지 않는다 — 유닛에 `ExecCondition` 을 달아 **이 리스너가 active 면 건너뛰고**, 리스너가 죽거나
    멈추면(아래 생존 감시) 다음 주기부터 저절로 옛 방식으로 돈다. 세션 파일을 두 프로세스가 동시에 잡지 않는다.
  · 세션이 인증 안 됐으면 기다리지 않고 exit 78(유닛 `RestartPreventExitStatus=78`) — 비대화형이라 `client.start()`
    는 전화번호를 물으며 멈춘다. 78 로 끝나면 리스너는 꺼진 채로 남고 타이머가 일을 이어받는다.
  · 생존 감시: 수집 한 번이 `STALL_SEC` 넘게 성공하지 않으면 exit 1 → systemd 재시작(`Restart=on-failure`).
    연결이 끊긴 채 조용히 멈추는 것을 막는다. 수집이 끝날 때마다 `~/.tradingagents/feed_health/tg_listener` 에
    도장을 찍어 `--check` 가 '살아 있다' 를 말할 수 있게 한다.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from pathlib import Path

log = logging.getLogger("bot.tg_poll_listener")

REDDIT_EVERY = 60          # 옛 타이머와 같은 주기(초)
PORTFOLIO_EVERY = 600
STALL_SEC = 15 * 60        # 이만큼 어느 수집도 성공하지 않으면 재시작
EXIT_CONFIG = 78           # 설정·인증 문제 — systemd 가 다시 띄우지 않는다
FALLBACK_UNITS = ("reddit-insider-watch.service", "portfolio-watch.service")
FALLBACK_WAIT_SEC = 150    # 폴백 oneshot 의 TimeoutStartSec 최댓값(portfolio 180 중 실측 수 초) 안쪽에서 기다린다


def _fallback_running() -> list[str]:
    """지금 실행 중인 폴백 oneshot — 리스너가 멈춘 틈(재시작·RestartSec)에 ExecCondition 을 통과해 돈 것.
    판정 불가(systemctl 없음 등)면 빈 목록(기다리지 않는다)."""
    import subprocess
    out = []
    for u in FALLBACK_UNITS:
        try:
            if subprocess.run(["systemctl", "is-active", "--quiet", u], timeout=5).returncode == 0:
                out.append(u)
        except Exception:                                      # noqa: BLE001
            return []
    return out


async def _wait_for_fallback(*, sleep=asyncio.sleep, clock=time.monotonic) -> None:
    """폴백 oneshot 이 끝날 때까지 기다린 뒤 접속한다 — 같은 세션 파일을 두 프로세스가 동시에 잡지 않게, 그리고
    두 프로세스가 같은 seen 을 읽고 같은 새 글을 둘 다 포워드하지 않게(리뷰 2026-12-23). 리스너가 active 가 된 뒤엔
    ExecCondition 이 새 oneshot 을 막으므로 이것으로 겹침이 닫힌다."""
    t0 = clock()
    while True:
        busy = await asyncio.to_thread(_fallback_running)
        if not busy:
            return
        if clock() - t0 > FALLBACK_WAIT_SEC:
            log.warning("tg_listener: 폴백 %s 가 %d초 넘게 돈다 — 기다리지 않고 접속합니다", busy, FALLBACK_WAIT_SEC)
            return
        log.info("tg_listener: 폴백 %s 실행 중 — 끝난 뒤 접속합니다", busy)
        await sleep(3)


def _session_path() -> str:
    from bot.reddit_insider_watch import _DEFAULT_SESSION
    return os.environ.get("TG_USER_SESSION", str(_DEFAULT_SESSION)).strip()


async def _connect():
    """접속 + 인증 확인. 실패하면 (None, 사유코드)."""
    try:
        from telethon import TelegramClient
    except ImportError:
        log.error("telethon 미설치 — 리스너를 쓸 수 없습니다(타이머가 이어받습니다)")
        return None, EXIT_CONFIG
    api_id = os.environ.get("TG_USER_API_ID", "").strip()
    api_hash = os.environ.get("TG_USER_API_HASH", "").strip()
    if not api_id.isdigit() or not api_hash:
        log.error("TG_USER_API_ID / TG_USER_API_HASH 미설정 또는 형식 오류 — 리스너 종료(타이머가 이어받습니다)")
        return None, EXIT_CONFIG
    Path(_session_path()).parent.mkdir(parents=True, exist_ok=True)
    await _wait_for_fallback()
    client = None
    try:
        # 생성자도 세션 SQLite 를 연다(잠겨 있으면 여기서 던진다) — 같은 '접속 실패' 갈래로(리뷰 2026-12-23)
        client = TelegramClient(_session_path(), int(api_id), api_hash)
        await client.connect()
        if not await client.is_user_authorized():
            log.error("텔레그램 세션이 인증되지 않았습니다 — `cd ~/stock && .venv/bin/python -m bot.reddit_insider_watch` "
                      "로 한 번 로그인한 뒤 리스너를 다시 켜십시오(그동안 타이머가 이어받습니다)")
            await client.disconnect()
            return None, EXIT_CONFIG
    except Exception as exc:                                    # noqa: BLE001
        log.warning("텔레그램 접속 실패(재시작으로 다시 시도): %s", exc)
        try:
            if client is not None:
                await client.disconnect()
        except Exception:                                      # noqa: BLE001
            pass
        return None, 1
    return client, 0


async def _one(name: str, coro_fn, client) -> bool:
    """수집기 한 번 — 예외는 로그로 남기고 삼킨다(한쪽 실패가 다른 쪽을 멈추지 않게). 성공(rc 0)이면 True."""
    try:
        rc = await coro_fn(client)
    except Exception:                                          # noqa: BLE001
        log.exception("tg_listener: %s 수집 예외", name)
        return False
    if rc not in (0, None):
        log.warning("tg_listener: %s 수집 rc=%s", name, rc)
    return rc in (0, None)


def _mark() -> None:
    try:
        from bot import feed_health
        feed_health.mark("tg_listener")
    except Exception:                                          # noqa: BLE001
        pass


async def run_forever(*, clock=time.monotonic, sleep=asyncio.sleep, max_ticks: int | None = None) -> int:
    """접속한 채로 두 수집기를 주기마다 부른다. 반환 = 종료 코드(정상 루프에선 돌아오지 않는다)."""
    from bot import portfolio_watch, reddit_insider_watch
    client, why = await _connect()
    if client is None:
        return why
    log.info("tg_listener: 접속 완료 — 레딧 %d초 · 자산 %d초 주기(같은 연결)", REDDIT_EVERY, PORTFOLIO_EVERY)
    last_ok = clock()
    next_reddit = next_pf = clock()
    ticks = 0
    try:
        while max_ticks is None or ticks < max_ticks:
            ticks += 1
            now = clock()
            if not client.is_connected():
                try:
                    await client.connect()
                except Exception as exc:                        # noqa: BLE001
                    log.warning("tg_listener: 재접속 실패: %s", exc)
            if now >= next_reddit:
                next_reddit = now + REDDIT_EVERY
                if await _one("reddit", reddit_insider_watch._run_async, client):
                    last_ok = clock()
                    _mark()
            if now >= next_pf:
                next_pf = now + PORTFOLIO_EVERY
                ok = await _one("portfolio", portfolio_watch._run_async, client)
                await asyncio.to_thread(portfolio_watch._rematch)
                if ok:
                    last_ok = clock()
                    _mark()
            if clock() - last_ok > STALL_SEC:
                log.error("tg_listener: %d분 동안 수집이 한 번도 성공하지 않았습니다 — 재시작합니다", STALL_SEC // 60)
                return 1
            await sleep(max(1.0, min(next_reddit, next_pf) - clock()))
    finally:
        try:
            await client.disconnect()
        except Exception:                                      # noqa: BLE001
            pass
    return 0


def check() -> int:
    """`--check` — 리스너가 지금 일하나(유닛 상태 + 마지막 수집 성공 도장). 읽기 전용, 텔레그램에 접속하지 않는다."""
    import subprocess
    from bot import feed_health
    try:
        st = subprocess.run(["systemctl", "is-active", "tg-poll-listener"], capture_output=True,
                            text=True, timeout=5).stdout.strip() or "?"
    except Exception as exc:                                    # noqa: BLE001
        st = f"판정 불가({exc.__class__.__name__})"
    last = feed_health.last("tg_listener") or "기록 없음"
    print(f"유닛 tg-poll-listener: {st}")
    print(f"마지막 수집 성공: {last} KST")
    if st == "active":
        print("✅ 리스너가 돌고 있습니다 — 레딧·자산 타이머는 ExecCondition 으로 건너뜁니다")
    else:
        print("⚠️ 리스너가 active 가 아닙니다 — 레딧·자산은 타이머(oneshot)가 이어받아 수집합니다. "
              "사유: journalctl -u tg-poll-listener -n 30")
    return 0


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s")
    try:
        from dotenv import load_dotenv
        env = Path(__file__).resolve().parent.parent / ".env"
        if env.exists():
            load_dotenv(env, override=False)
    except ImportError:
        pass
    if "--check" in sys.argv[1:]:
        return check()
    return asyncio.run(run_forever())


if __name__ == "__main__":
    sys.exit(main())
