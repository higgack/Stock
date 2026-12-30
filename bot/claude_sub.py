"""Claude 구독(Pro)으로 글 한 편을 받는다 — 서버의 Claude Code 를 한 번 부른다(사용자 2026-12-24 "Gemini 요금대신 클로드토큰" · "뷰정리만 옮겨줘" · "질문란도 클로드 가능해?").

`claude -p` 는 구독으로 로그인돼 있으면 구독 사용 한도를 쓴다(support.claude.com 15036540). 준비는 두 가지: Claude Code 설치와, `claude setup-token`
이 준 토큰을 `.env` 의 `CLAUDE_CODE_OAUTH_TOKEN` 에 넣는 것. 둘 중 하나라도 없으면 `ready()` 가 거짓이고 부르는 쪽은 쓰던 AI 를 쓴다.

도구·설정·CLAUDE.md·MCP 를 모두 끈 순수한 글 요청이다(질문란만 웹 검색을 켠다): 재료(남의 글)에 지시가 섞여 있어도 할 수 있는 일이 없고, 레포의 긴 지시서가 한도를 먹지
않는다. `--bare` 는 쓸 수 없다 — 구독 로그인을 읽지 않는다(문서·`--help`). 자식 환경은 필요한 것만 넘긴다: `ANTHROPIC_API_KEY` 가 섞이면
구독보다 먼저 쓰여 API 요금이 나간다.

쓴 토큰은 부를 때마다 `claude_usage.jsonl` 에 적는다(어떤 작업이 한도를 쓰는지) — `python -m bot.claude_sub --usage [일수]`.

토큰 넣기: `python -m bot.claude_sub --set-token`(확인된 것만 저장). 점검: `python -m bot.claude_sub --check`(짧은 요청 한 번 — 구독 한도를 조금 쓴다).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

log = logging.getLogger("bot.claude_sub")

TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"
MODELS = ("opus", "sonnet")        # 앞에서부터. Opus 를 못 쓰거나 Opus 한도만 찼으면 다음 모델로
TIMEOUT = 900
_PASS = ("LANG", "LC_ALL", "TZ", "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE")


def _ledger() -> Path:
    return Path.home() / ".tradingagents" / "claude_usage.jsonl"


def _note(label: str, model: str, d: dict, sec: float) -> None:
    """이번 호출이 쓴 토큰 한 줄. 기록이 안 돼도 글은 나가야 한다."""
    u = d.get("usage") if isinstance(d.get("usage"), dict) else {}
    try:
        n = {k: int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
        row = {"ts": round(time.time()), "label": label or "기타", "model": model, "in": n["input_tokens"] + n["cache_creation_input_tokens"],
               "cached": n["cache_read_input_tokens"], "out": n["output_tokens"], "sec": round(sec), "ok": not d.get("is_error"), "known": bool(u)}
        if d.get("is_error"):
            row["why"] = str(d.get("result") or "")[:160]
        p = _ledger()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, TypeError, ValueError) as exc:
        log.warning("claude_sub: 토큰 기록 실패: %s", exc)


def usage_lines(days: float = 7, prefix: str = "") -> list[str]:
    """작업·모델별 합계 — 많이 쓴 순. 입력은 새로 읽은 것이고, 같은 요청 안에서 다시 읽은 것(캐시)은 따로 적는다."""
    try:
        raw = _ledger().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    lo, tot = time.time() - days * 86400, {}
    for x in raw:
        try:
            r = json.loads(x)
            if r["ts"] < lo or not r["label"].startswith(prefix):
                continue
            t = tot.setdefault((r["label"], r["model"]), [0, 0, 0, 0, 0])
            for i, v in enumerate((1, r["in"], r["cached"], r["out"], not r.get("known", True))):
                t[i] += v
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return [f"{lb} · {m.capitalize()} {n}번 · 입력 {i:,} · 출력 {o:,} · 다시 읽은 입력 {c:,} 토큰" + (f" ({u}번은 토큰을 알 수 없음)" if u else "")
            for (lb, m), (n, i, c, o, u) in sorted(tot.items(), key=lambda kv: -(kv[1][1] + 5 * kv[1][3]))]


def limited(why: str) -> str:
    """구독 한도가 찬 답이면 언제 풀리는지("Dec 30, 5pm (Asia/Seoul)"), 아니면 빈 문자열. 시각을 안 적은 답은 '알 수 없음'."""
    if not re.search(r"hit your .{0,20}limit|usage limit reached", why or "", re.I):
        return ""
    m = re.search(r"resets?\s+(?:at\s+)?([^·(]{2,40}?(?:\s*\([\w/ ]+\))?)\s*(?:$|[·(])", why, re.I)
    return m[1].strip() if m else "알 수 없음"


def binary() -> str | None:
    """설치된 `claude` — systemd 의 PATH 에는 `~/.local/bin`(공식 설치 자리)이 없어 직접 본다."""
    p = Path.home() / ".local" / "bin" / "claude"
    return shutil.which("claude") or (str(p) if os.access(p, os.X_OK) else None)


def token() -> str:
    from bot.env_keys import env_key
    return env_key(TOKEN)


def ready() -> bool:
    return bool(token() and binary())


def _run(prompt: str, system: str, model: str, timeout: int, search: bool = False, label: str = "") -> tuple[str, str]:
    """(글, 실패 사유). `search` 면 웹 검색 도구 하나만 켠다(파일·명령은 여전히 못 쓴다)."""
    exe = binary()
    if not exe:
        return "", "Claude Code 가 설치돼 있지 않음"
    with tempfile.TemporaryDirectory(prefix="claude_sub_") as home:      # 빈 집 — 개인 설정·지시서·기록이 섞이지 않는다
        env = {k: os.environ[k] for k in _PASS if os.environ.get(k)}
        env |= {"HOME": home, "PATH": f"{Path(exe).parent}:/usr/local/bin:/usr/bin:/bin", TOKEN: token(),
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
        cmd = [exe, "-p", "--output-format", "json", "--model", model, "--effort", "medium", "--tools", "WebSearch" if search else "", "--strict-mcp-config",
               "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence", "--system-prompt", system]
        if search:
            cmd += ["--allowedTools", "WebSearch"]
        t0 = time.monotonic()
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=home, timeout=timeout)
        except subprocess.TimeoutExpired:
            return "", f"{timeout // 60}분 안에 답이 없음"
        except OSError as exc:
            return "", f"실행 실패({type(exc).__name__})"
    try:
        d = json.loads(r.stdout)
        if not isinstance(d, dict):
            raise ValueError
    except ValueError:
        return "", f"답을 읽지 못함(종료 코드 {r.returncode}: {(r.stderr or r.stdout).strip()[:160]})"
    _note(label, model, d, time.monotonic() - t0)
    text = str(d.get("result") or "").strip()
    if d.get("is_error") or r.returncode or not text:                    # 실패해도 `subtype` 은 success 다(문서·실측)
        code = d.get("api_error_status")
        return "", (text[:200] or "빈 답") + (f" (HTTP {code})" if code else "")
    return text, ""


def ask(prompt: str, *, system: str, timeout: int = TIMEOUT, search: bool = False, models: tuple[str, ...] = MODELS, label: str = "") -> tuple[str, str, str]:
    """(글, 실패 사유, 쓴 모델). 모델 탓으로 막혔을 때만 다음 모델을 부른다 — 로그인·전체 한도 문제는 바꿔 불러도 같다."""
    from bot.env_keys import remember_secret
    remember_secret(token())
    whys = []
    for m in models:
        text, why = _run(prompt, system, m, timeout, search, label)
        if text:
            return text, "", m
        log.warning("claude_sub: %s 실패: %s", m, why)
        whys.append(f"{m}: {why}")
        if not re.search(rf"\b{m}\b|model", why, re.I):
            break
    return "", " / ".join(whys), ""


def _hidden_lines() -> list[str]:
    """화면에 안 보이게 빈 줄까지 읽는다. `getpass` 는 부를 때마다 남은 입력을 버려(TCSAFLUSH) 두 줄로 붙여 넣은 토큰의 둘째 줄이 사라진다."""
    import termios
    fd, old = sys.stdin.fileno(), None
    if sys.stdin.isatty():
        old = termios.tcgetattr(fd)
        new = termios.tcgetattr(fd)
        new[3] &= ~termios.ECHO
        termios.tcsetattr(fd, termios.TCSANOW, new)
    try:
        out: list[str] = []
        while True:
            line = sys.stdin.readline().strip()
            if not line:
                return out
            out.append(line)
    finally:
        if old is not None:
            termios.tcsetattr(fd, termios.TCSANOW, old)


def set_token(out=print, read=None, env_file: Path | None = None) -> int:
    """토큰을 숨김 입력으로 받아 **실제로 되는지 확인한 뒤에만** `.env` 에 넣는다(있던 줄은 바꾼다). 값은 어디에도 찍지 않는다.

    터미널이 긴 토큰을 두 줄로 나눠 복사하면 한 줄만 읽는 입력은 앞부분만 저장한다 — 빈 줄이 올 때까지 이어 붙인다."""
    from bot.env_keys import remember_secret
    env = (env_file or Path(__file__).resolve().parents[1] / ".env").resolve()
    out(f"# claude_sub --set-token · 저장할 곳 {env}")
    if not binary():
        out("❌ Claude Code 가 설치돼 있지 않습니다 — curl -fsSL https://claude.ai/install.sh | bash")
        return 1
    out("토큰을 붙여 넣고 Enter 를 두 번 누르십시오(화면에는 안 보입니다).")
    tok = re.sub(r"\s+", "", "".join((read or _hidden_lines)()))
    out("확인하는 중입니다(최대 2분).")
    remember_secret(tok)
    if not re.fullmatch(r"sk-ant-oat\d\d-[\w-]{60,}", tok):
        out(f"❌ 토큰 모양이 아닙니다(받은 글자 {len(tok)}개). `sk-ant-oat01-` 로 시작하는 줄을 끝까지 복사해 주십시오. 저장하지 않았습니다.")
        return 1
    old = os.environ.get(TOKEN)
    os.environ[TOKEN] = tok
    text, why, model = ask('다음만 출력하세요: {"ok": true}', system="요청한 JSON 만 출력합니다.", timeout=120)
    if not text:
        os.environ.pop(TOKEN) if old is None else os.environ.__setitem__(TOKEN, old)
        out(f"❌ 이 토큰으로 답을 받지 못했습니다: {why} (받은 글자 {len(tok)}개). 저장하지 않았습니다.")
        return 1
    lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
    keep = [x for x in lines if not re.match(rf"\s*(export\s+)?{TOKEN}\s*=", x)]
    mode = env.stat().st_mode & 0o777 if env.exists() else 0o600
    fd, tmp = tempfile.mkstemp(dir=env.parent, prefix=".env.")        # 0600 으로 만들어진다
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(keep + [f"{TOKEN}={tok}"]) + "\n")
    os.chmod(tmp, mode)
    os.replace(tmp, env)
    out(f"✅ 구독으로 답을 받았고(모델 {model}) 토큰을 저장했습니다. 다음: sudo systemctl restart stock-bot-dashboard")
    return 0


def check(out=print) -> int:
    out(f"# claude_sub --check · {sys.executable}")
    exe, tok = binary(), token()
    out(f"설치: {exe or '❌ 없음 — curl -fsSL https://claude.ai/install.sh | bash'}")
    out(f"토큰({TOKEN}): {'있음' if tok else '❌ 없음 — claude setup-token 으로 받아 --set-token 으로 넣기'}")
    if not (exe and tok):
        return 1
    text, why, model = ask('다음만 출력하세요: {"ok": true}', system="요청한 JSON 만 출력합니다.", timeout=120)
    out(f"✅ 구독으로 답을 받았습니다(모델 {model})" if text else f"❌ {why}")
    if "401" in why:
        out(f"   저장된 토큰이 거절됐습니다(길이 {len(tok)}자) — 잘려서 저장됐거나 취소된 토큰입니다. 새로 받아 --set-token 으로 넣어 주십시오.")
    return 0 if text else 1


def usage(days: float, out=print) -> int:
    rows = usage_lines(days)
    out(f"# claude_sub --usage · 최근 {days:g}일 · 이 봇의 Claude 호출만(텔레그램 봇·직접 쓴 Claude 는 빠집니다)")
    for x in rows or ["기록이 없습니다 — 아직 Claude 를 부르지 않았거나 기록을 시작하기 전입니다."]:
        out("· " + x)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    if sys.argv[1:2] == ["--usage"] and re.fullmatch(r"\d+", (sys.argv[2:] or ["7"])[0]):
        sys.exit(usage(int((sys.argv[2:] or ["7"])[0])))
    if sys.argv[1:] not in (["--check"], ["--set-token"]):
        sys.exit("사용법: python -m bot.claude_sub --check | --set-token | --usage [일수]")
    sys.exit(check() if sys.argv[1] == "--check" else set_token())
