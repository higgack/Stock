"""피드 수집기 생존 도장 — 대시보드의 '마지막 점검'.

대시보드가 보여주는 '마지막 새 글 / 기록 / 피드'는 **항목이 도착한** 시각이다.
며칠 조용하면 "수집기가 죽었나, 진짜 새 게 없나"를 화면이 구별해 주지 못한다
(실수 #43: 침묵이 최악). 2026-08-20 부동산 대시보드가 정확히 그 상태였다 —
'마지막 기록 08-17' 인데 그게 정상인지 장애인지 알 길이 없었다.

그래서 수집기가 **원천을 성공적으로 읽을 때마다**(새 항목이 0건이어도) 여기
도장을 찍고, 화면이 그 시각을 같이 보여준다. 새 항목 시각과 점검 시각이 함께
있으면 '조용한 것'과 '죽은 것'이 구별된다.

파일 = ~/.tradingagents/feed_health/<feed>.txt (KST ISO 문자열 1줄).
mtime 이 아니라 **내용**으로 저장한다 — 백업·복사가 mtime 을 갈아버려도 거짓말을
하지 않게(실수 #30 의 이웃: 부수적 파일조작이 진실을 바꾸면 안 된다).
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.feed_health")

_KST = timezone(timedelta(hours=9))
_DIR = Path(os.environ.get("HOME") or str(Path.home())) / ".tradingagents" / "feed_health"

# 피드별 '이 정도 지나면 이상' 상한(시간). 수집 주기의 여유 배수 —
# 정확도가 아니라 **경보가 울릴 자격**을 정하는 값이라 넉넉하게(실수 #27).
#   blog 30분 폴링 / reddit 1분 폴링 / cheongyak 평일 10·14시 / realestate 금 09:00
_MAX_GAP_H: dict[str, float] = {
    "blog": 3.0,
    "reddit": 2.0,
    "cheongyak": 36.0,      # 금→월 주말을 건너도 안 울리게
    "realestate": 200.0,    # 주 1회(금) + 월 1회 → 8일 여유
    # Daily Byte — 평일 19:00(KR)·08:00(US). 금요일 밤부터 월요일 저녁까지
    # 주말을 통째로 건너도 안 울리게 넉넉히(#27 경계는 넉넉하게).
    "daily_byte_kr": 80.0,
    "daily_byte_us": 80.0,
    "expert_view": 200.0,   # 매주 월 07:00 = 168시간 간격
    "calls": 50.0,          # 매일 14:20
    "earn_results": 26.0,   # 매일 07:20·18:40
    "targets": 26.0,        # 매일 07:40·12:10·18:50
    "humanoid": 200.0,      # 매주 월 07:30
    "ai_stack": 200.0,
    "agents": 200.0,
    "industry": 26.0,       # 매일 07:45(조사는 화~금)
    "supply_chain": 110.0,  # 화·금 08:30 — 가장 긴 간격 96시간
}


def _path(feed: str) -> Path:
    return _DIR / f"{feed}.txt"


def mark(feed: str) -> None:
    """원천을 성공적으로 읽었다 — 지금 시각을 도장. 실패해도 조용히 넘어간다
    (수집 본류를 절대 막지 않는다)."""
    try:
        _DIR.mkdir(parents=True, exist_ok=True)
        _path(feed).write_text(
            datetime.now(_KST).isoformat(timespec="seconds"), encoding="utf-8")
    except Exception as exc:
        log.warning("feed_health mark(%s) failed: %s", feed, exc)


def last(feed: str) -> str:
    """마지막 점검 시각 'YYYY-MM-DD HH:MM' (기록 없으면 '')."""
    try:
        return _path(feed).read_text(encoding="utf-8").strip()[:16].replace("T", " ")
    except Exception:
        return ""


def overdue(feed: str) -> "bool | None":
    """도장이 `_MAX_GAP_H` 를 넘겼나. 기록 없음·미등록·형식이상이면 None
    (판정 불가 — 단정하지 않는다, #54).

    ⚠️ 도장은 **실행 시작**에 찍히므로 `last()` 는 '마지막으로 돌았을 때'다.
    '지금 돌고 있다'가 아니므로, 도장 하나로 현재 상태를 말하려면 반드시
    나이를 같이 재야 한다(#281 독립 리뷰 실측 — 옛 도장이 '타이머는 돌았다'
    를 현재형으로 주장해 systemd 조회를 통째로 건너뛰었다).
    """
    ts = last(feed)
    cap = _MAX_GAP_H.get(feed)
    if not ts or cap is None:
        return None
    try:
        gap = (datetime.now(_KST)
               - datetime.strptime(ts, "%Y-%m-%d %H:%M").replace(tzinfo=_KST))
    except ValueError:
        return None
    return gap > timedelta(hours=cap)


def note(feed: str) -> str:
    """화면에 붙일 한 줄 — '점검 08-20 12:40' / '점검 … ⚠️ 지연' / '점검 기록 없음'.

    ⚠️ 는 `_MAX_GAP_H` 를 넘겼을 때만. 등록 안 된 피드는 지연 판정을 못 하므로
    그 사실을 밝힌다(조용히 ✅ 처럼 보이면 안 된다 — 실수 #41)."""
    ts = last(feed)
    if not ts:
        return "점검 기록 없음"
    out = f"점검 {ts[5:]}"
    cap = _MAX_GAP_H.get(feed)
    if cap is None:
        return out + " (지연 기준 미등록)"
    try:
        gap = (datetime.now(_KST)
               - datetime.strptime(ts, "%Y-%m-%d %H:%M").replace(tzinfo=_KST))
        if gap > timedelta(hours=cap):
            return f"{out} ⚠️ {gap.total_seconds() / 3600:.0f}시간째 점검 없음"
        # 상한 안이면 **왜 며칠 전이어도 정상인지**를 화면이 말한다. 실측
        # 2026-09-08: 부동산이 `점검 09-04`(96h) 인데 청약은 `09-08` 이라
        # 사용자가 "죽은 거냐"고 물어야 했다 — 주 1회 피드에선 96h 가 정상인데
        # 화면엔 그 규약이 없었다(#52 조용한 것과 죽은 것 · #43 침묵이 최악).
        # 자주 도는 피드(하루 안)는 종전대로 조용하다 — 늘 뜨는 배지는
        # 아무것도 안 재는 것과 같다(#25·#260).
        if gap >= timedelta(hours=24):
            return f"{out} ({_ago(gap)} · 상한 {_cap_label(cap)})"
    except ValueError:
        return out + " (형식 이상)"
    return out


def _ago(gap: timedelta) -> str:
    """경과 시간 한 마디. ⚠️ **내림**이다 — 반올림하면 35시간이 '1일 전'이
    아니라 '1일 전'인데 상한 36시간은 '2일'로 올라가 여유가 넉넉해 보인다
    (독립 리뷰 2026-09-08: 인접 두 칸이 서로 다른 방향으로 반올림했다).
    같은 줄에 나란히 놓이는 값은 **같은 방향으로** 자른다(#33)."""
    h = gap.total_seconds() / 3600
    return f"{int(h // 24)}일 전" if h >= 24 else f"{int(h)}시간 전"


def _cap_label(cap: float) -> str:
    """상한 표기 — 경과와 **같은 방향(내림)** 으로 자른다.

    이 두 값은 `(4일 전 · 상한 8일)` 처럼 한 줄에 나란히 놓여 'N/M 만큼 지났다'
    로 읽히므로, 서로 다른 방향으로 반올림하면 비교 자체가 거짓이 된다
    (독립 리뷰 2026-09-08: 36시간 상한이 '2일'로 올라가 35시간 경과가 여유
    있어 보였다 — 실제로는 1시간 남았다, #33 나란히 놓인 칸은 산수가 맞아야).
    내림은 상한을 실제보다 **빡빡하게** 보이게 하므로 안전한 방향이다.
    """
    return f"{int(cap // 24)}일" if cap >= 24 else f"{int(cap)}시간"
