"""data.go.kr(apis.data.go.kr) 서비스 주소의 **버전 후보** — 단일 출처.

2026-12-08: 금융위 주식시세·종목정보·주식발행 3종이 같은 키로 '미등록 서비스키'(403)를
냈는데 사용자는 셋 다 오래전 승인됐다고 확인했다. 같은 키로 이미 `_V2` 주소를 쓰는 권리일정은
정상이었고, 여러 외부 프로젝트가 같은 증상을 'V2 주소로 이전 — 옛 주소는 미등록으로 거부' 로
보고한다(공식 공지는 못 찾음). 주소를 지어내 못박지 않고(#151) 후보를 **실호출**해 정상 응답이
오는 것만 쓴다 — 후보를 만드는 규칙은 수집(`fsc_client`)과 감사(`endpoint_audit`)가 이 한 곳을
쓴다(#38).
"""
from __future__ import annotations

import re

_HOST = "https://apis.data.go.kr"
_URL_RE = re.compile(r"^(https://apis\.data\.go\.kr/\d+)(/service)?/([A-Za-z][A-Za-z0-9_]*)/([A-Za-z][A-Za-z0-9_]*)$")


def split(url: str) -> tuple[str, str, str] | None:
    """`https://apis.data.go.kr/<기관>[/service]/<서비스>/<op>` → (기관 루트, 서비스, op)."""
    m = _URL_RE.match((url or "").split("?", 1)[0].rstrip("/"))
    if not m:
        return None
    return m.group(1), m.group(3), m.group(4)


def candidates(url: str) -> list[str]:
    """옛 주소 → 버전 주소 후보(`_V2` → `_V3`, `/service/` 유무 둘 다). 이미 버전이 붙었거나
    data.go.kr 주소가 아니면 빈 목록."""
    sp = split(url)
    if not sp:
        return []
    root, svc, op = sp
    if re.search(r"_V\d+$", svc):
        return []
    out = []
    for v in ("_V2", "_V3"):
        for pre in ("", "/service"):
            out.append(f"{root}{pre}/{svc}{v}/{op}{v}")
    return out
