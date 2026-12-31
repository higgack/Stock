"""🧪 실험실에 새 분야를 화면에서 넣기 — '3D 모형 만들기'(사용자 2026-12-31 "이거 넣으려면 어떻게해. 대시보드에서 할수 있도록").

주간 조사가 찾은 새 분야(`lab.unseen`)를 누르면 Claude(구독, 못 쓰면 Gemini)가 웹에서 구조를 확인해 물체 목록과 설명을 쓰고, 코드가 검사한 뒤 저장한다.
AI 가 준 것은 자료일 뿐이라 물체 모양·크기·색·분야·회사 이름을 하나씩 대조하고, 어긋나면 이유를 알려 한 번 고쳐 받는다. 저장본은 `~/.tradingagents/lab_custom.json`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

from bot import lab_shape
from bot.expert_view import atomic_write, now_kst

log = logging.getLogger("bot.lab_custom")

SHAPES = ("box", "cyl", "ball", "cone", "frus", "ring", "hoop", "wedge", "trap")
COLORS = {k: v for k, v in vars(lab_shape).items() if isinstance(v, str) and v.startswith("#")}
IDEA = "idea"                          # 조사 분야가 아니라 제안(`bot.ideas`)에서 온 모형
STALE = timedelta(minutes=45)          # 이만큼 지나도 '만드는 중' 이면 서버가 다시 시작된 것
KEEP = 60
_LOCK = threading.Lock()


# ── 저장 ─────────────────────────────────────────────────────────────
def path() -> Path:
    return Path.home() / ".tradingagents" / "lab_custom.json"


def load() -> list[dict]:
    """깨진 파일이면 예외 — 빈 목록으로 보면 다음 저장이 만든 모형을 지운다."""
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(d, list):
        raise ValueError("모형 기록이 목록이 아님")
    return d


def _save(rows: list[dict]) -> None:
    path().parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path(), json.dumps(rows, ensure_ascii=False, indent=1))


def scenes() -> list[dict]:
    """다 만든 모형들. 저장본을 못 읽어도 실험실 화면은 그린다."""
    try:
        return [r["scene"] | {"ai": f"{r['done'][:10]} · {r['engine']}"} for r in load() if r.get("scene")]
    except (OSError, ValueError, KeyError) as exc:
        log.warning("lab_custom: 만든 모형을 못 읽었습니다(%s)", type(exc).__name__)
        return []


def ident(mk: str, k: str) -> str:
    return "c" + hashlib.sha1(f"{mk}|{k}".encode()).hexdigest()[:9]


def running(r: dict) -> bool:
    return r["status"] == "running" and now_kst() - datetime.fromisoformat(r["at"]) < STALE


# ── AI 에게 묻는 말 ──────────────────────────────────────────────────
SYSTEM = ("당신은 산업 부품의 구조를 단순한 3D 도형으로 설명하는 사람입니다. WebSearch 로 구조를 확인하고, 확인하지 못한 사실은 쓰지 않습니다. 요청한 JSON 하나만 출력합니다.")

PROMPT = """'{name}' 을(를) 투자자가 돌려 보며 이해할 3D 모형으로 만들어 주십시오. 조사에서 나온 설명: {why}
이 분야로 이어진 회사: {cos}

먼저 웹에서 실제 구조(층의 차례, 무엇이 무엇 위에 붙는지)를 확인하십시오. 그다음 아래 형식의 JSON 하나만 출력합니다.

좌표: y 가 위, x 가 가로, z 가 앞. 전체가 가로 12~18, 높이 4~12, 깊이 6~12 안에 들어오게 하고 가운데를 (0,0,0) 근처에 둡니다. p 는 물체의 가운데, s 는 크기(가로, 높이, 깊이)입니다. 층은 겹치지 않게 아래층 윗면에 위층 아랫면을 맞춥니다.
물체 하나: {{"k":부품 키,"g":모양,"p":[x,y,z],"s":[가로,높이,깊이],"c":색,"e":[펼칠 때 옮기는 만큼],"rep":[x개수,z개수,x간격,z간격],"r":[도,도,도],"o":투명도 0.1~1}}
- g: box 상자 · cyl 원통(세로) · ball 공 · cone 원뿔 · frus 위가 좁은 원통 · ring 굵은 고리 · hoop 얇은 고리 · wedge +x 로 뾰족한 판 · trap 위가 좁은 상자
- c: {colors} 가운데 이름. 부품마다 다른 색으로 하고, 맨 앞 물체의 색이 부품 단추의 색입니다.
- e: 막대를 밀면 부품이 벌어지는 방향. 층마다 다르게 주어 속이 보이게 합니다. rep·r·o·e 는 필요 없으면 뺍니다. 같은 것이 많이 놓이면 물체를 늘리지 말고 rep 을 씁니다(한 물체 최대 400개).
- 물체 12~50개, 부품 5~10개. 겉을 감싸는 물체는 o 를 0.25 안팎으로 두어 속을 가리지 않게 합니다.

{{"grp":묶음,"lead":"한두 문장 소개","parts":{{"키(영문 소문자)":{{"n":"이름","w":"하는 일 한두 문장","t":"투자자가 지켜볼 것 한 문장","r":["이어 줄 분야"]}}}},"obj":[물체…],"src":[["문서 이름","https://…"]]}}
- grp: {groups} 가운데 하나.
- r: 아래 목록에 있는 분야만 "자료:분야" 또는 그 분야 회사 가운데 만드는 곳만 골라 "자료:분야=회사,회사" 로. 정말 그 부품을 만드는 회사가 있을 때만 적고, 없으면 빈 목록으로 둡니다. {own}
- 모든 글은 쉬운 한국어 존댓말이 아닌 서술체("~한다")로, lead 만 "~합니다"로. 점유율·금액·전망처럼 확인하지 못한 숫자는 쓰지 않습니다.
- src: 구조를 확인한 공개 문서 1~3개.

잘 만든 예(OLED — 형식과 자세함만 참고):
{example}

이어 줄 수 있는 분야:
{fields}
"""


def _example() -> str:
    from bot.lab_more import oled
    s = oled()
    return json.dumps({"grp": s["grp"], "lead": s["lead"], "parts": {k: {"n": p[0], "w": p[1], "t": "(지켜볼 것)", "r": list(p[2])} for k, p in s["parts"].items()}, "obj": s["obj"], "src": s["src"]}, ensure_ascii=False, separators=(",", ":"))


def groups() -> list[str]:
    from bot.lab import SCENES
    return list(dict.fromkeys(f()["grp"] for f in SCENES))


def fields(maps: dict[str, tuple]) -> str:
    out = []
    for mk, (d, _s, _page, T) in maps.items():
        for p in d["parts"]:
            who = [c["n"] for c in d["cos"] if p["k"] in c["p"]]
            if who:
                out.append(f"{mk}:{p['k']} {T.short} {p['n']} — {', '.join(who[:14])}")
    return "\n".join(out)


def prompt_of(x: dict, maps: dict[str, tuple]) -> str:
    return PROMPT.format(name=x["n"], why=x["w"] or "없음", cos=", ".join(x["cos"]) or "없음", colors=", ".join(COLORS), groups=" · ".join(groups()), own="" if x["mk"] == IDEA else f"부품 가운데 이 분야 그 자체인 것 하나에는 \"{x['mk']}:{x['k']}\" 를 꼭 넣습니다.", example=_example(), fields=fields(maps))


# ── 답 검사 ──────────────────────────────────────────────────────────
def read(text: str, need=("obj", "parts")) -> dict:
    """답에서 `need` 가 있는 JSON 하나 — 앞뒤에 말이 붙어도 읽는다."""
    dec = json.JSONDecoder(strict=False)
    for m in re.finditer(r"\{", text or ""):
        try:
            d = dec.raw_decode(text, m.start())[0]
        except ValueError:
            continue
        if isinstance(d, dict) and all(k in d for k in need):
            return d
    raise ValueError("답에서 JSON 을 읽지 못했습니다")


def _nums(v, n: int, lo: float, hi: float, what: str) -> list[float]:
    if not isinstance(v, list) or len(v) != n or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and lo <= x <= hi for x in v):
        raise ValueError(f"{what}: {n}개의 숫자({lo:g}~{hi:g})여야 합니다 — {str(v)[:60]}")
    return v


def _text(v, lo: int, hi: int, what: str) -> str:
    v = " ".join(str(v or "").split())
    if not lo <= len(v) <= hi:
        raise ValueError(f"{what}: 글이 {lo}~{hi}자여야 합니다(지금 {len(v)}자)")
    return v


def ref_ok(ref: str, maps: dict[str, tuple]) -> str:
    """이어 줄 분야·회사가 지금 자료에 있는 것만 남긴 표기. 없으면 ''."""
    from bot.lab import split
    mk, pk, only = split(str(ref))
    if mk not in maps:
        return ""
    d = maps[mk][0]
    if all(p["k"] != pk for p in (*d["parts"], *(d.get("new") or ()))):
        return ""
    who = {c["n"] for c in d["cos"] if pk in c["p"]}
    keep = [n for n in only if n in who]
    return "" if only and not keep else f"{mk}:{pk}" + (f"={','.join(keep)}" if only else "")


def check(d: dict, x: dict, maps: dict[str, tuple]) -> dict:
    """AI 가 준 모형 → 화면이 그릴 수 있는 장면. 어긋나면 고쳐 달라고 할 수 있게 이유를 말하는 ValueError."""
    ps, obj, own = d.get("parts"), d.get("obj"), "" if x["mk"] == IDEA else f"{x['mk']}:{x['k']}"
    if not isinstance(ps, dict) or not 3 <= len(ps) <= 14:
        raise ValueError("parts 는 부품 3~14개여야 합니다")
    if not isinstance(obj, list) or not 6 <= len(obj) <= 90:
        raise ValueError("obj 는 물체 6~90개여야 합니다")
    parts = {}
    for k, p in ps.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,15}", k) or not isinstance(p, dict):
            raise ValueError(f"부품 키 {k!r}: 영문 소문자여야 합니다")
        refs = tuple(dict.fromkeys(r for r in (ref_ok(r, maps) for r in p.get("r") or ()) if r))
        parts[k] = (_text(p.get("n"), 1, 30, f"{k} 이름"), _text(p.get("w"), 8, 220, f"{k} 설명"), refs, _text(p.get("t"), 6, 220, f"{k} 지켜볼 것"))
    if own and all(own not in p[2] for p in parts.values()):
        raise ValueError(f'부품 하나의 r 에 "{own}" 가 있어야 합니다')
    out, many = [], 0
    for i, q in enumerate(obj, 1):
        at = f"물체 {i}"
        if not isinstance(q, dict) or q.get("k") not in parts:
            raise ValueError(f"{at}: k 가 parts 에 없습니다")
        if q.get("g") not in SHAPES:
            raise ValueError(f"{at}: 모르는 모양 {str(q.get('g'))[:20]!r}")
        c = COLORS.get(str(q.get("c")).upper(), str(q.get("c")))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
            raise ValueError(f"{at}: 모르는 색 {c[:20]!r}")
        r = {"k": q["k"], "g": q["g"], "p": _nums(q.get("p"), 3, -30, 30, f"{at} p"), "s": _nums(q.get("s"), 3, .01, 40, f"{at} s"), "c": c}
        if q.get("e"):
            r["e"] = _nums(q["e"], 3, -30, 30, f"{at} e")
        if q.get("r"):
            r["r"] = _nums(q["r"], 3, -360, 360, f"{at} r")
        if q.get("o") is not None and q["o"] != 1:
            r["o"] = _nums([q["o"]], 1, .08, 1, f"{at} o")[0]
        if q.get("rep"):
            a, b, *gap = _nums(q["rep"], 4, 0, 60, f"{at} rep")
            if a != int(a) or b != int(b) or not 1 <= a * b <= 400:
                raise ValueError(f"{at} rep: 개수가 1~400개여야 합니다")
            r["rep"], many = [int(a), int(b), *gap], many + int(a * b)
        out.append(r)
    if many > 4000:
        raise ValueError(f"되풀이한 물체가 모두 {many}개 — 4,000개까지입니다")
    if miss := sorted(set(parts) - {q["k"] for q in out}):
        raise ValueError(f"물체가 없는 부품: {', '.join(miss)}")
    if not any("e" in q for q in out):
        raise ValueError("펼치기(e)가 있는 물체가 없습니다")
    src = [(_text(s[0], 1, 80, "문서 이름"), s[1]) for s in d.get("src") or () if isinstance(s, list) and len(s) == 2 and str(s[1]).startswith("https://")]
    return {"id": ident(x["mk"], x["k"]), "n": x["n"][:24], "grp": d["grp"] if d.get("grp") in groups() else groups()[0], "lead": _text(d.get("lead"), 8, 260, "lead"), "obj": out, "parts": parts, "src": src}


def opened(src: list, get=None) -> list:
    """서버가 실제로 열어 본 문서만 남긴다 — AI 가 지어낸 주소를 근거로 싣지 않는다."""
    from bot.chain_map import Unreadable, fetch, landing
    out = []
    for name, url in src[:4]:
        try:
            url = url if get else landing(url)
            if len((get or fetch)(url)) > 200:
                out.append((name, url))
        except (Unreadable, ValueError, OSError) as exc:
            log.info("lab_custom: 근거 문서를 못 열어 뺐습니다(%s)", type(exc).__name__)
    return out


# ── 만들기 ───────────────────────────────────────────────────────────
def ask(prompt: str, search: bool, system: str = SYSTEM) -> tuple[str, str, str]:
    """(글, 실패 사유, 쓴 AI)."""
    from bot import claude_sub
    from bot.brief_ai import MODELS, ask_in_turn
    why = "Claude 구독 연결이 없음"
    if claude_sub.ready():
        text, why, _m = ask_in_turn(prompt, system=system, timeout=900, search=search, models=MODELS, label="실험실 모형")
        if text:
            return text, "", "Claude"
    from bot.expert_view import MODEL_THINK, call_ai
    text, miss = call_ai(system + "\n\n" + prompt, model=MODEL_THINK, search=search, thinking=4096, retries=(20,), subsystem="chain_scan")
    return text or "", f"Claude: {why[:80]} / Gemini: {str(miss)[:80]}" if not text else "", "Gemini"


def draw(x: dict, maps: dict[str, tuple], ai=ask, get=None) -> tuple[dict, str]:
    """(장면, 쓴 AI). 검사에 걸리면 이유를 붙여 한 번 고쳐 받는다(다시 검색하지 않는다)."""
    prompt = prompt_of(x, maps)
    text, why, who = ai(prompt, True)
    if not text:
        raise ValueError(f"AI 가 답하지 못했습니다 — {why}")
    try:
        s = check(read(text), x, maps)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        log.warning("lab_custom: %s 첫 답을 고쳐 받습니다 — %s", x["n"], exc)
        text, why, who = ai(f"{prompt}\n\n=== 앞서 낸 답 ===\n{text[:40000]}\n\n이 답은 검사에서 걸렸습니다: {exc}\n고친 JSON 전체를 다시 출력하십시오.", False)
        if not text:
            raise ValueError(f"고친 답을 받지 못했습니다 — {why}") from None
        s = check(read(text), x, maps)
    return s | {"src": opened(s["src"], get)}, who


def _put(rid: str, patch: dict) -> None:
    with _LOCK:
        rows = load()
        for r in rows:
            if r["id"] == rid:
                r.update(patch)
        _save(rows)


def _redraw() -> None:
    from bot.lab_page import regenerate
    regenerate()


def work(rid: str, x: dict) -> None:
    """뒤에서 돈다 — 어떤 실패도 화면에 사유로 남긴다. 다시 그리다 실패하면 앞 모형은 그대로 둔다."""
    from bot.lab import maps_of, sources
    try:
        s, who = draw(x, maps_of(sources()))
        patch = {"status": "done", "scene": s, "engine": who, "why": ""}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        log.warning("lab_custom: %s 만들기 실패 — %s", x["n"], exc)
        patch = {"status": "fail", "why": str(exc)[:200]}
    except Exception as exc:                                    # noqa: BLE001 — 뒤에서 도는 스레드라 여기서 안 잡으면 화면이 영영 '만드는 중' 이다
        log.exception("lab_custom: %s 만들기 실패", x["n"])
        patch = {"status": "fail", "why": f"도중 오류({type(exc).__name__})"}
    try:
        _put(rid, patch | ({"done": now_kst().isoformat(timespec="seconds")} if "scene" in patch else {}))
        _redraw()
    except Exception:                                           # noqa: BLE001
        log.exception("lab_custom: %s 저장 실패", x["n"])


def make(mk: str, k: str, *, start: bool = True) -> dict:
    """새 분야 하나를 모형으로. 이미 만든 것이면 다시 그린다."""
    from bot.lab import find_new
    x = find_new(mk, k)
    rid = ident(mk, k)
    with _LOCK:
        rows = load()
        old = next((r for r in rows if r["id"] == rid), None)
        if any(running(r) for r in rows):
            return {"ok": False, "error": "모형을 만드는 중입니다. 끝난 뒤 다시 눌러 주십시오"}
        if not x:
            return {"ok": False, "error": "조사 자료에서 이 분야를 찾지 못했습니다. 화면을 새로 고쳐 주십시오"}
        if not old and len(rows) >= KEEP:
            return {"ok": False, "error": f"만든 모형이 {KEEP}개입니다. 안 보는 것을 지운 뒤 다시 눌러 주십시오"}
        rec = (old or {}) | {"id": rid, "mk": mk, "k": k, "n": x["n"], "status": "running", "at": now_kst().isoformat(timespec="seconds"), "why": ""}
        _save([r for r in rows if r["id"] != rid] + [rec])
    if start:
        threading.Thread(target=work, args=(rid, x), daemon=True, name=f"lab-{rid}").start()
    return {"ok": True, "id": rid}


def remove(rid: str) -> dict:
    with _LOCK:
        rows = load()
        left = [r for r in rows if r["id"] != rid]
        if len(left) == len(rows):
            return {"ok": False, "error": "이미 지운 모형입니다"}
        if any(r["id"] == rid and running(r) for r in rows):
            return {"ok": False, "error": "만드는 중에는 지울 수 없습니다"}
        _save(left)
    _redraw()
    return {"ok": True}


def api_list() -> dict:
    return {"ok": True, "jobs": [{"id": r["id"], "mk": r["mk"], "k": r["k"], "n": r["n"], "has": bool(r.get("scene")),
                                  "st": "stop" if r["status"] == "running" and not running(r) else r["status"], "why": r.get("why") or "", "at": r["at"][5:16].replace("T", " ")} for r in load()]}
