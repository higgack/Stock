"""Operator's manual ignore list for inbox.jsonl messages that aren't
export/import data (e.g. '[비온 인사이트]' promotional posts that
land on the BeOn channel from time to time).

State lives in plain text at `~/.trade/ignored.txt`, one Telegram
message_id per line. Comments (`#`) and blank lines are skipped, so
the operator can hand-edit if they want.

Also exposes `IGNORED_PREFIXES` — a hard-coded tuple of caption
prefixes that are silently dropped at ingest time without needing
per-msg_id curation. Use this for recurring promo series the operator
has confirmed are off-topic (currently just `[비온 인사이트]`).
New prefixes are added by appending to the tuple; reversal is the
opposite. msg_id-based ignoring still works for one-off posts that
don't fit a prefix.

Used by:
  - trade/scripts/ingest_inbox.py — skips ignored msg_ids AND
    prefix-matched captions so neither reaches store.db
  - trade/scripts/unstored_check.py — skips both so the daily
    00:00 KST integrity alert stays quiet on known off-topic posts
  - bot DM commands /ignore, /unignore, /ignored

Reversal is always safe: `/unignore <msg_id>` (or remove the line
from the file) brings the message back into the next ingest cycle;
removing a prefix from `IGNORED_PREFIXES` does the same for the
series. inbox.jsonl and media files are never touched.
"""

from __future__ import annotations

import os
from pathlib import Path


_DEFAULT_DIR = Path(os.environ.get("TRADE_DATA_DIR") or Path.home() / ".trade")
DEFAULT_PATH = _DEFAULT_DIR / "ignored.txt"

# Recurring promo / commentary series that BeOn occasionally posts on
# the same channel as the export/import data alerts. Captions starting
# with any of these (after stripping) are silently dropped at ingest —
# no store.db row, no daily ⚠️ integrity alert. Append to extend;
# the comparison is exact prefix match on the stripped caption.
IGNORED_PREFIXES: tuple[str, ...] = (
    "[비온 인사이트]",
)

# Substring markers that disqualify a caption regardless of where in
# the message they appear. Use for series whose first line varies
# (e.g. DART 공시 릴레이 — the line 1 ticker / company changes per
# post so prefix matching can't catch them, but `dart.fss.or.kr` in
# the body uniquely identifies the format). Match is plain `in`
# substring, case-sensitive.
IGNORED_CONTAINS: tuple[str, ...] = (
    "dart.fss.or.kr",  # DART 공시 릴레이 (단일판매, 주요사항보고 등 전체)
    # 월간 '주요 기업 수출입 확정치/잠정치 코멘트' 래퍼 (BeOn, msg 9226·9227
    # 2026-06-15 확인). 실데이터는 첨부파일, 캡션은 인트로 narrative 라
    # _FINAL_LINE_RE('YYYY년 M월 확정치 수출데이터') 불일치 → 영구 store.db
    # 미진입 → 매일 미등록 알림. 본문 인트로 substring 은 제목의 연도·월·
    # 확정/잠정 status 에 무관해 시리즈 전체를 한 entry 로 커버.
    "이달의 주요 기업 수출데이터",
    # IPO/투자설명서 분석 릴레이 (BeOn, msg 9249 '세레브라스(Cerebras) 투자설명서
    # 분석' 2026-06-15 확인). 미국 상장 예정 기업의 증권신고서/사업설명 equity
    # 노트 — 한국 수출입 데이터가 아닌 무관 자료. 제목이 'X가 선택한 Y, Z(영문)
    # 투자설명서 분석' 으로 회사마다 달라 prefix 미스 → '투자설명서 분석' 본문
    # 키워드로 시리즈(회사 무관) 전체 skip. 수출입 알림은 이 어구를 안 쓴다.
    "투자설명서 분석",
)


def matches_prefix(caption: str | None) -> bool:
    """True if `caption` starts with any IGNORED_PREFIXES entry.

    Leading whitespace is stripped before matching so a stray space
    or newline doesn't bypass the filter. Empty / None captions
    return False — they're handled by the no-caption path elsewhere.
    """
    if not caption:
        return False
    head = caption.lstrip()
    return any(head.startswith(p) for p in IGNORED_PREFIXES)


def matches_contains(caption: str | None) -> bool:
    """True if `caption` contains any IGNORED_CONTAINS substring
    anywhere in the body. Empty / None return False.

    ⚠️ 나쁜양파 데이터 파서가 받는 캡션은 **무시하지 않는다**(2026-12-18): 나쁜양파
    (Korea) 채널의 수주 공시 카드는 끝에 DART 원문 링크(`dart.fss.or.kr`)를 단다. 이
    본문 표식은 BeOn 의 DART 공시 릴레이를 거르려고 넣은 것인데, 백필은 텔레손의
    마크다운 본문(링크 URL 포함)을 여기 넘기므로 새 보드의 9건이 전부 'skip ignored'
    로 빠졌다(VM `--find "수주 공시"` 실측). 표식은 형식이 아니라 낱말이라 데이터
    카드에도 걸린다 — 형식을 아는 쪽(파서 레지스트리)이 데이터라고 하면 데이터다(#86).
    """
    if not caption:
        return False
    if not any(needle in caption for needle in IGNORED_CONTAINS):
        return False
    try:                                   # 늦은 import — 이 모듈은 가볍게 남는다
        from trade import badonion_sources as _srcs
        return not _srcs.is_relevant(caption)
    except Exception:                      # noqa: BLE001 — 판정 불가면 옛 동작(무시)
        import logging
        logging.getLogger(__name__).warning(
            "matches_contains: 나쁜양파 파서 판정 실패 — 옛 규칙(무시)으로", exc_info=True)
        return True


def _ensure(path: Path | str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.touch()
    return p


def load(path: Path | str = DEFAULT_PATH) -> set[int]:
    """Return the current ignore-set as ints. Bad lines (non-numeric,
    blank, comments) are skipped silently — hand-edit friendly.
    """
    p = _ensure(path)
    out: set[int] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            out.add(int(line))
        except ValueError:
            continue
    return out


def add(msg_id: int, path: Path | str = DEFAULT_PATH) -> bool:
    """Append msg_id to the ignore list. Returns True if newly added,
    False if the id was already present (idempotent).
    """
    current = load(path)
    if msg_id in current:
        return False
    p = _ensure(path)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(f"{msg_id}\n")
    return True


def remove(msg_id: int, path: Path | str = DEFAULT_PATH) -> bool:
    """Remove msg_id from the ignore list. Returns True if it was
    present, False if it was not (idempotent)."""
    current = load(path)
    if msg_id not in current:
        return False
    current.discard(msg_id)
    p = _ensure(path)
    body = "\n".join(str(x) for x in sorted(current))
    p.write_text(body + ("\n" if body else ""), encoding="utf-8")
    return True
