"""🧪 실험실 모형의 물체 하나와 색 이름 — `bot.lab`·`bot.lab_models` 가 같이 쓴다."""
from __future__ import annotations

GOLD, CU, SI, DIE, MEM, GREEN, STEEL, GLASS, HOT, DARK, WHITE, PURPLE = "#c9a227", "#c8743a", "#9fb4c7", "#4f63d2", "#2fa58c", "#2f7d4f", "#a7adb5", "#b9d6e8", "#e2574c", "#3a3f4a", "#dfe3e8", "#9b6bdf"


def o(part: str, g: str, p, s, c: str, **k) -> dict:
    return {"k": part, "g": g, "p": list(p), "s": list(s), "c": c, **k}
