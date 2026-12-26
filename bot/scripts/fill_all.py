"""새로 만든 화면을 지금 한 번 모두 채운다(사용자 2026-12-26 "우선은 다 돌려서 Update 해놓게 해줘").

  cd ~/stock && .venv/bin/python -m bot.scripts.fill_all          # 지금 채우기(스무 시간 안에 한 곳은 건너뛴다)
  cd ~/stock && .venv/bin/python -m bot.scripts.fill_all --check  # 어디까지 했나(읽기 전용)

배포가 한 번 자동으로 시작한다(`first-fill.service`). 순서: 무료 자료 → 산업분석 18 → AI 5단 5 → 휴머노이드 → 에이전트 → 소비 트렌드 새 후보.
AI 는 Claude 구독만 쓴다 — 한도가 차면 다섯 시간을 기다렸다가 막힌 곳부터 잇고, 유료 Gemini 로 넘어가지 않는다. 03~09시에는 쉰다(아침 브리핑 몫). 알림은 보내지 않는다.
정기 실행과 겹쳐도 같은 곳을 두 번 조사하지 않는다(하루에 한 번만 묻는 표시를 같이 쓴다).
"""
from __future__ import annotations

import argparse
import fcntl
import logging
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("bot.scripts.fill_all")
KST = timezone(timedelta(hours=9))
FRESH = timedelta(hours=20)
WAIT_SEC = 5 * 3600 + 300                                        # 구독 한도는 다섯 시간마다 풀린다
ROUNDS = 5                                                       # 기다려 다시 하는 횟수 — 하루를 넘기면 남은 것은 정기 실행이 한다
FREE = ("bot.tw_revenue", "bot.memory_cycle", "bot.consumer_growth", "bot.earn_results", "bot.targets")
QUIET = (3, 9)                                                   # 03~09시에는 새로 묻지 않는다 — 아침 Daily Byte·월요일 정리가 쓸 한도를 남긴다
LIMIT = re.compile(r"limit|한도|quota|usage", re.I)


def _home() -> Path:
    return Path.home() / ".tradingagents"


def maps() -> list[tuple[str, object, dict]]:
    """(이름, 지도, 더 넘길 것) — 공시를 안 보는 에이전트만 빈 목록을 받는다."""
    from bot import agents, ai_stack, humanoid, industry
    out = [(c.T.title, c, {"num": c.numbers}) for c in industry.ALL.values()]
    out += [(f"AI 5단 {no}층", c, {}) for no, c in ai_stack.CHAINS.items()]
    return out + [("휴머노이드", humanoid.MAP, {}), ("에이전트 겹침", agents.MAP, {"items": []})]


def state(c, now: datetime, within: timedelta = FRESH) -> tuple[str, str]:
    """(done · fail · todo, 마지막 말)."""
    from bot.chain_map import _meta
    if not c.db_path().exists():
        return "todo", ""
    con = c.connect()
    try:
        at, said = _meta(con, "at"), _meta(con, "scan")
    finally:
        con.close()
    if "못했습니다" in said:
        return "fail", said
    return ("done" if at and now - datetime.fromisoformat(at) < within else "todo"), said


def claude_only(prompt: str, **kw):
    from bot.chain_map import ask_ai
    return ask_ai(prompt, **{**kw, "backup": False})


def contracts(days: int = 400) -> list[dict]:
    """공시 보관함에서 공급계약만 — 하루씩 읽고 나머지는 버린다(한도를 기다리는 몇 시간 동안 다 들고 있지 않게)."""
    from bot.dart_feed import load_archive
    today = datetime.now(KST).date()
    return [x for i in range(days) for x in load_archive(today - timedelta(days=i)) or [] if re.search(r"공급계약|단일판매", str(x.get("report_nm") or ""))]


def free(out) -> None:
    for m in FREE:
        t0 = time.time()
        try:
            rc = subprocess.run([sys.executable, "-m", m, "--sync"], timeout=5400, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired:
            rc = "시간 초과"
        out(f"{m} — {'끝' if rc == 0 else f'끝까지 못 함({rc}) — 정기 실행이 잇습니다'} · {time.time() - t0:.0f}초")


def survey(out, items: list, *, redraw, sleep=time.sleep, clock=lambda: datetime.now(KST)) -> list[str]:
    """지도마다 조사 한 번. 한도에 막히면 거기서 멈춰 기다렸다가 막힌 곳부터. 끝내 못 한 이름들."""
    waits = 0
    todo = list(items)
    while todo:
        name, c, kw = todo[0]
        if state(c, clock())[0] == "done":
            out(f"{name} — 이미 했습니다")
            todo.pop(0)
            continue
        now = clock()
        if QUIET[0] <= now.hour < QUIET[1]:
            until = now.replace(hour=QUIET[1], minute=0, second=0, microsecond=0)
            out(f"🌙 아침 브리핑이 쓸 한도를 남기려고 {until:%H:%M}까지 쉽니다(남은 {len(todo)}곳)")
            sleep((until - now).total_seconds() + 1)
            continue
        try:
            c.sync(out=lambda s: out(f"{name} — {s}"), now=clock(), ask=claude_only, **kw)
        except Exception:                                        # noqa: BLE001 — 한 곳의 오류가 나머지를 막지 않게
            log.exception("fill_all: %s 실패", name)
        redraw()
        st, said = state(c, clock())
        if st == "fail" and LIMIT.search(said):
            if waits >= ROUNDS:
                return [n for n, _c, _k in todo]
            waits += 1
            out(f"⏸ Claude 구독 한도가 찼습니다 — {clock() + timedelta(seconds=WAIT_SEC):%m-%d %H:%M}에 {name}부터 잇습니다(남은 {len(todo)}곳)")
            sleep(WAIT_SEC)
            continue
        todo.pop(0)
    return []


def run(out=lambda s: print(f"{datetime.now(KST):%m-%d %H:%M} {s}", flush=True)) -> int:
    from bot import ai_stack, consumer_trends
    from bot.ai_stack_page import regenerate_all
    from bot.env_keys import env_key
    from bot.feed_health import mark
    env_key("DART_API_KEY")
    free(out)
    try:
        items = contracts()
    except Exception:                                            # noqa: BLE001
        log.exception("fill_all: 공시 보관함을 못 읽었습니다")
        items = []
    left = survey(out, [(n, c, {"items": items, **k}) for n, c, k in maps()], redraw=regenerate_all)
    con = ai_stack.CHAINS[1].num_connect()
    try:
        out(f"설비투자 {ai_stack.pull_capex(con, now=datetime.now(KST), get=ai_stack.capex_of)}곳")
    except Exception:                                            # noqa: BLE001
        log.exception("fill_all: 설비투자 실패")
    finally:
        con.close()
    consumer_trends.discover(out=lambda s: out(f"소비 트렌드 새 후보 — {s}"))
    if not left:
        for k in ("industry", "ai_stack", "humanoid", "agents"):
            mark(k)
    from bot.consumer_growth_page import regenerate as consumer_page
    consumer_page()
    regenerate_all()
    out("✅ 모두 채웠습니다" if not left else f"⚠️ {len(left)}곳은 정기 실행이 잇습니다: {', '.join(left)}")
    return 0


def check(out=print) -> int:
    now = datetime.now(KST)
    got = [(n, *state(c, now, timedelta(days=9))) for n, c, _k in maps()]
    for n, st, said in got:
        out(f"{ {'done': '✅', 'fail': '⏸', 'todo': '⏳'}[st]} {n}{' · ' + said if said else ''}")
    n = sum(st == "done" for _n, st, _s in got)
    out(f"이번 주에 조사한 곳 {n}/{len(got)} · {'한 번에 채우기 끝' if (_home() / 'first_fill.done').exists() else '한 번에 채우기 진행 중이거나 아직'}")
    return int(n < len(got))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="새 화면 한 번에 채우기")
    ap.add_argument("--check", action="store_true", help="읽기 전용 점검")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if a.check:
        return check()
    _home().mkdir(parents=True, exist_ok=True)
    with (_home() / "fill_all.lock").open("a+") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("이미 채우는 중입니다 — 진행은 --check 로 봅니다")
            return 0
        rc = run()
        (_home() / "first_fill.done").touch()
        return rc


if __name__ == "__main__":
    raise SystemExit(main())
