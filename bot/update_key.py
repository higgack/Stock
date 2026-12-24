"""'🆕 새 업데이트' 배너가 볼 **내용 열쇠** — 파일 시각이 아니라 새 항목이 생겼는지로 판정한다.

배너는 원래 HEAD 의 Last-Modified 만 봤다. 그런데 홈은 시세가 움직일 때마다, DART·밸류체인은 생성 시각
한 줄 때문에 1분마다 파일이 새로 써져서 **새 내용이 없어도** 배너가 떴다(사용자 2026-12-24 "헛알림 없애고").

페이지마다 옆에 작은 `<이름>.upd.json` 을 두고 같은 열쇠를 페이지에도 심는다. 배너는 파일이 바뀌었을 때만
그 json 을 받아 자기 열쇠와 비교한다. 열쇠는 **처음 보는 항목이 나타났을 때만** 바뀐다 — 항목이 사라지거나
(창 밖으로 밀림·일시 수집 실패) 되돌아와도 그대로다. 30분 자동 반영은 종전대로 파일 시각을 본다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

log = logging.getLogger(__name__)

_KST = timezone(timedelta(hours=9))
_KEEP_DAYS = 30          # 이만큼 안 보인 항목은 '본 적 있음' 목록에서 뺀다
# 생성·점검 시각과 '3시간 전' 류 — 내용이 그대로여도 재생성마다 바뀌는 글자.
_CLOCK_RE = re.compile(r"(?:\d{4}-)?\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?|\d+\s*(?:분|시간|일)\s*(?:째|전)")


def write_text_if_changed(path: Path, body: str) -> bool:
    """내용이 다를 때만 원자적으로 쓴다(임시 파일 + replace). 쓴 경우 True. 지금 파일을 못 읽으면 쓴다."""
    try:
        if path.exists() and path.read_text(encoding="utf-8") == body:
            return False
    except (OSError, UnicodeDecodeError):
        pass
    # 같은 페이지를 봇·수집 유닛·대시보드가 각자 쓴다 — 임시 이름이 같으면 서로의 파일을 옮긴다.
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)
    return True


def content_id(html: str) -> str:
    """시각 표기를 뺀 본문 해시 — 항목 목록을 따로 못 대는 보드용."""
    return hashlib.md5(_CLOCK_RE.sub("", html).encode("utf-8")).hexdigest()


def _h(s: object) -> str:
    return hashlib.md5(str(s).encode("utf-8")).hexdigest()[:12]


def _paths(page: Path) -> tuple[Path, Path]:
    return page.with_name(f"{page.stem}.upd.json"), page.with_name(f".{page.stem}.seen.json")


def _load(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        log.warning("update_key: %s 읽기 실패(새로 만든다): %s", p.name, exc)
        return {}


def next_state(state: dict, ids: Iterable[object], today: str) -> dict:
    """지금 항목으로 다음 상태 `{"k": 열쇠, "seen": {해시: 마지막으로 본 날}}`. 순수.

    열쇠는 앞 열쇠 + 새 항목에서만 나온다 — 두 프로세스가 같은 새 항목을 동시에 봐도 같은 열쇠가 된다."""
    seen = dict(state.get("seen") or {}) if isinstance(state.get("seen"), dict) else {}
    cur = {_h(i) for i in ids}
    new = sorted(cur - seen.keys())
    key = state.get("k") or ""
    if new or not key:
        key = _h(key + "|" + ",".join(new))
    floor = (datetime.fromisoformat(today) - timedelta(days=_KEEP_DAYS)).date().isoformat()
    seen = {h: d for h, d in seen.items() if str(d) >= floor}
    seen.update(dict.fromkeys(cur, today))
    return {"k": key, "seen": seen}


def publish(page: Path, html: str, ids: Iterable[object] | None = None) -> bool:
    """페이지를 쓰고 열쇠를 맞춘다. 파일을 새로 썼으면 True.

    `ids` = 이 페이지에서 '새것' 으로 칠 항목들(빈 목록이면 배너가 뜨지 않는다 — 시세만 있는 화면).
    None 이면 시각을 뺀 본문 전체를 한 항목으로 본다. 열쇠를 못 만들어도 페이지는 나간다(옛 방식 배너)."""
    pub, priv = _paths(page)
    st: dict = {}
    old: dict = {}
    try:
        old = _load(priv)
        st = next_state(old, [content_id(html)] if ids is None else ids,
                        datetime.now(_KST).date().isoformat())
        tag = ("<script>window.__updKey=" + json.dumps(st["k"]) + ";window.__updKeyUrl="
               + json.dumps(pub.name) + ";</script>")
        html = html.replace("</body>", tag + "</body>", 1)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("update_key: %s 열쇠 계산 실패 — 파일 시각 기준 배너로 나간다: %s", page.name, exc)
        st = {}
    wrote = write_text_if_changed(page, html)
    if st:
        try:
            write_text_if_changed(pub, json.dumps({"k": st["k"]}))
            if st != old:
                write_text_if_changed(priv, json.dumps(st, sort_keys=True))
        except OSError as exc:
            log.warning("update_key: %s 열쇠 저장 실패: %s", page.name, exc)
    return wrote
