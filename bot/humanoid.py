"""🤖 휴머노이드 공급망 — 누가 어느 부위를 맡고, 납품이 어느 단계까지 왔나(목록은 `bot.humanoid_catalog`, 규칙은 `bot.chain_map`).

공시에 '휴머노이드' 라고 적힌 계약만 단계를 올리고, 로봇이라고만 적혀 있으면 '로봇 계약' 으로 따로 적는다.
매주 월요일 07:30 에 한 번 돈다(`deploy/humanoid.timer` — AI 5단과 같은 실행).

  cd ~/stock && .venv/bin/python -m bot.humanoid --check
"""
from __future__ import annotations

import argparse
import logging
import re

from bot.chain_map import Chain, Topic
from bot.humanoid_catalog import CLAIMS, COS, PARTS

log = logging.getLogger("bot.humanoid")
MAP = Chain(Topic(
    key="humanoid", emoji="🤖", title="휴머노이드 공급망", short="휴머노이드", unit="부위", db="humanoid/humanoid.db", parts=PARTS, cos=COS, claims=CLAIMS,
    about=re.compile(r"휴머노이드|로봇|humanoid|robot|人形|機器人|机器人|ヒューマノイド|ヒト型|ロボット|optimus|digit", re.I), about_word="로봇",
    core=re.compile(r"휴머노이드|humanoid|人形|ヒューマノイド|ヒト型|optimus|옵티머스|아틀라스|\batlas\b|\bdigit\b|\bfigure\b", re.I),
    strong=re.compile(r"휴머노이드|humanoid|인간형\s*로봇", re.I),
    weak=re.compile(r"로봇|robot|액추에이터|엑추에이터|actuator|감속기|boston dynamics|보스턴\s*다이나믹스", re.I),
    kinds=(("red", r"감속기|reducer"), ("act", r"액추에이터|엑추에이터|actuator|구동"), ("hand", r"로봇\s*손|핸드|hand|그리퍼"), ("eye", r"카메라|라이다|비전|lidar|camera"),
           ("sense", r"센서|sensor"), ("batt", r"배터리|이차전지|battery"), ("screw", r"스크류|스크루|screw"), ("brg", r"베어링|bearing"), ("motor", r"모터|motor|자석")),
    what="**휴머노이드 로봇** 부품 납품·수주·시제품·생산", skip="협동로봇·물류로봇만의 소식은 빼십시오.", weak_word="로봇 계약"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="휴머노이드 공급망")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not a.sync:
        return MAP.check()
    from bot.env_keys import env_key
    env_key("DART_API_KEY")
    from bot.humanoid_page import regenerate
    regenerate()
    MAP.sync(out=lambda s: print(s, flush=True))
    from bot.feed_health import mark
    mark("humanoid")
    try:
        from bot.data_digest import deliver
        con = MAP.connect()
        try:
            deliver("hm", lambda done: MAP.digest(con, done))
        finally:
            con.close()
    except Exception:                                            # noqa: BLE001 — 알림이 막혀도 화면은 그린다
        log.exception("humanoid: 알림 실패")
    print("화면:", "다시 그렸습니다" if regenerate() else "바뀐 것이 없습니다", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
