# NOAH Stock Bot — 범용 에이전트 지침 (Antigravity 등 AGENTS.md 를 읽는 도구용)

> 이 파일은 **포인터**입니다. 규칙의 원본은 `/CLAUDE.md`(항상 지킬 활성 규칙)이고,
> 상세 이력은 `/CLAUDE_REFERENCE.md`, `trade/` 작업은 `/trade/CLAUDE.md` 입니다.
> 작업을 시작하기 전에 `/CLAUDE.md` 를 **전부** 읽으세요. 이 파일과 충돌하면
> `/CLAUDE.md` 가 이깁니다. 이 레포는 Claude Code · GitHub Copilot 과 함께 개발됩니다.

## 반드시 지킬 것 (요약 — 상세는 CLAUDE.md)
- **merge = 즉시 운영 배포.** VM 이 base 브랜치 `claude/stock-trading-automation-xqYf7`
  를 1분마다 받아 봇을 재시작합니다. base 에 직접 push 하지 말고, 자기 dev 브랜치
  → PR → **squash merge** 로만 반영합니다.
- 다른 에이전트의 dev 브랜치(`claude/...`)에 push 하지 마세요. 자기 브랜치는
  `antigravity/<주제>` 처럼 이름을 갈라 씁니다.
- 작업 시작마다 `git fetch origin claude/stock-trading-automation-xqYf7` 후 base 를
  자기 브랜치에 merge 합니다 — 다른 에이전트가 방금 배포했을 수 있습니다.
- 사용자가 "커밋/푸시/배포" 라고 말하기 전에는 merge 하지 않습니다(구현·검증만).
- 커밋 전 `make test PY=<venv 파이썬>` 이 통과해야 합니다. 실패하면 커밋 금지.
- 모든 변경은 전 시장(US/KR/JP/TW/CN_A/HK/EU) 공통으로 만듭니다(`if market==` 게이트 금지).
- 사용자에게 보이는 변경은 같은 커밋에서 `_HELP_TEXT`(bot/telegram_bot.py)·대시보드
  가이드를 같이 고칩니다.
- `.env`·키·토큰은 절대 커밋하거나 출력하지 않습니다. `.mcp.json` 도 커밋 금지.
- 응답은 한국어 합쇼체로 합니다.
