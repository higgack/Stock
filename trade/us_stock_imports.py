"""미국 수입 데이터 (나쁜양파, **종목별**) — 레지스트리 어댑터.

`us_imports.py` 는 같은 채널의 **품목(HS) 기준** 미국 수입(마커 `N월 수입
미국`)이고, 이 모듈은 **회사(종목) 기준** 지표판(마커 `미국 수입`)이다.

발견 경위(사용자 2026-12-09 스크린샷 "미국수입종목 이렇게 업데이트되었는데
우리쪽 제대로 업데이트되는거야?"): 26년 10월 Cisco 카드가 채널에 떴는데
`badonion_sources.is_relevant` 가 False — 받는 파서가 없어 관련성 필터에서
조용히 드랍되고 있었다(#83·#261·#330·#332·#370·#441 계열, 열 번째).

캡션 예시(스크린샷 렌더 화면 — 원문 마크다운 미확인, 형제와 같은 관용 파싱):
    Cisco Systems, Inc. (CSCO)
    미국 수입
    26년 10월 Update

    단가 YoY: +37.7%
    수입액 YoY: +146.9%

    동시상관: 0.87
    방향 일치율: 92%

    https://badonion.co.kr/trade/mapping

문법은 대만·중국 종목판과 같은 `cn_stock_flow` 엔진이 갖는다(나라는
`Flow.country`). 이 모듈은 정체성(`FLOW`)과 레지스트리 계약 함수만 갖는다.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from trade import cn_stock_flow as _f

FLOW = _f.Flow(key="import", marker="수입", amount="수입액",
               table="us_stock_imports",
               title="🗽 미국 수입 데이터(종목별)",
               sibling="us.html", sibling_label="미국 수입 데이터(품목)",
               country="미국")


def parse_us_stock_import(caption: str) -> dict | None:
    return _f.parse(caption, FLOW)


def open_us_stock_import_db(path: str | Path) -> sqlite3.Connection:
    return _f.open_db(path, FLOW)


def list_us_stock_import(conn: sqlite3.Connection) -> list[dict]:
    return _f.list_latest(conn, FLOW)


def history(conn: sqlite3.Connection, ticker: str) -> list[dict]:
    return _f.history(conn, FLOW, ticker)


def ingest(conn: sqlite3.Connection, caption: str, *, source_message_id=None,
           posted_at: str = "", media_paths: list[str] | None = None) -> bool:
    return _f.ingest(conn, FLOW, caption, source_message_id=source_message_id,
                     posted_at=posted_at, media_paths=media_paths)


def render_html(conn: sqlite3.Connection, *,
                media_url_prefix: str = "../") -> str:
    return _f.render_html(conn, FLOW, media_url_prefix=media_url_prefix)


def regenerate(db_path: Path | str, out_path: Path | str, *,
               media_url_prefix: str = "../") -> None:
    _f.regenerate(db_path, out_path, FLOW, media_url_prefix=media_url_prefix)
