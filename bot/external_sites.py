"""메인 nav 에 거는 **외부 사이트** 단일 레지스트리.

사용자 2026-08-21: "쩜상리서치 대시보드를 우리 대시보드에 연결해줘 …
부동산 다음에 똑같이 | 줄 그은다음에. 자주 봐야겠어."

⚠️ **여기 등재는 사용자가 그 건을 명시했을 때만** 한다(사용자 2026-08-21
정정: "Sites 로 요청하는건 여전히 텔레그램만 올리고 내가 따로 명시해서
올려달라고 하면 그때만 메인 Nav 에 올려"). "Sites 에 추가" 요청은 `/sites`
(`_SITES_TEXT`)에만 넣는다 — 그래서 `_SITES_TEXT` 30여 개 중 여기 있는 건
다섯뿐이고, 그게 정상이다. 임의로 옮기지 말 것.

⚠️ 왜 레지스트리인가. 같은 사이트가 `/sites`(텔레그램)와 대시보드 nav 두
표면에 실린다. 두 곳에 따로 적으면 한쪽만 갱신돼 갈라진다(CLAUDE.md 규칙
10c '명령 = 텔레그램·대시보드 단일 레지스트리' 의 사이트판). nav 는 여기서
**생성**하고, `_SITES_TEXT` 는 회귀가 이 목록을 전부 담고 있는지 강제한다.

`nav_label` 과 `sites_title` 이 다른 건 의도다 — nav 는 좁아서 짧아야 하고
(`쩜상리서치`), `/sites` 는 설명형이어도 된다(`쩜상리서치 대시보드`).
"""

from __future__ import annotations

import html as _html
from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    nav_label: str      # 대시보드 nav 표시(짧게)
    sites_title: str    # /sites 목록 표시(설명형 허용)
    url: str
    # ⚠️ **nav 전용** 항목. 기본은 두 표면 모두(그게 지금까지의 전부였다).
    # 사용자가 "대시보드에만" 이라고 명시하면 False — 그때 `/sites` 파티
    # 회귀는 이 항목을 요구하지 않는다(사용자 2026-09-16 네이버증권).
    # 축을 안 두고 회귀만 느슨하게 하면 **어느 항목이 의도적 제외인지**
    # 기계가 모른다 = 다음에 진짜 누락이 생겨도 조용하다(#24·#54).
    in_sites: bool = True


# 사용자 2026-08-21 지정 순서·제목 그대로.
SITES: tuple[Site, ...] = (
    Site("쩜상리서치", "쩜상리서치 대시보드",
         "https://upperlimitprice.github.io/dashboards/"),
    Site("Jusikbot", "Jusikbot — Real-time Stock Dashboard",
         "https://jusikbot.com/"),
    Site("국민연금", "국민연금 현황", "https://whale-insight.com/"),
    Site("Funeasy", "funesay board", "https://easyconomics.com/"),
    Site("밸류업", "activeholders", "https://activeholders.com/"),
    # 사용자 2026-08-21: "이것도 대시보드에 넣어주고, Nav 제목은 Stockeasy".
    Site("Stockeasy", "Stockeasy", "https://stockeasy.intellio.kr/"),
    # 사용자 2026-08-22: nav 제목 지정 — "Stockhub" · "싹다분석".
    Site("Stockhub", "Stockhub", "https://stockhub.kr/"),
    Site("싹다분석", "싹다분석", "https://stocks.allreview.kr/"),
    # 사용자 2026-08-26: "Sites 에 추가해주고 대시보드 Nav 도 추가, 둘다
    # 제목은 'Nvidia screener'".
    Site("Nvidia screener", "Nvidia screener",
         "https://nvidiascreener.streamlit.app/"),
    # 사용자 2026-08-31: "Sites 랑 대쉬보드에 추가, 둘다 제목은
    # 'Siliconanalysts'" — 두 표면 명시라 nav 등재.
    Site("Siliconanalysts", "Siliconanalysts", "https://siliconanalysts.com/"),
    # 사용자 2026-09-02: "Sites 랑 대시보드에 제목은 'Quantflow' 로" —
    # 두 표면 명시라 nav 등재.
    Site("Quantflow", "Quantflow", "https://quantflow.io.kr/dashboard"),
    # 사용자 2026-09-12: "이걸 Sites 에 추가, 제목은 '모소밤부', 대시보드에도
    # 추가해주고 제목은 똑같이 '모소밤부'" — 두 표면 명시라 nav 등재.
    Site("모소밤부", "모소밤부", "https://mosobamboocompany.github.io/"),
    # 사용자 2026-09-16: "네이버증권을 메인대시보드에 연결해줘. 제목은
    # '네이버증권'. Sites 는 추가안해줘도 되고 대시보드에만 연결해주면 돼."
    # → nav 전용(in_sites=False).
    Site("네이버증권", "네이버증권", "https://stock.naver.com/", in_sites=False),
    # 사용자 2026-09-28: "Sites 와 메인대시보드에 이 주소추가, 제목은 둘다
    # 'Axis'" — 두 표면 명시라 nav 등재.
    Site("Axis", "Axis", "https://dashboard.camelresearch.com/"),
    # 사용자 2026-10-22: "Sites 랑 메인대시보드에 둘다 추가, 제목은
    # 'Cryptoquant'" — 두 표면 명시라 nav 등재.
    Site("Cryptoquant", "Cryptoquant", "https://consensus.cryptoquant.com/"),
    # 사용자 2026-11-05: "Sites 와 메인대시보드에 Update, 제목은 'Finboard'
    # 로 양쪽 다" — 두 표면 명시라 nav 등재.
    Site("Finboard", "Finboard", "https://www.finboard.co.kr/?view=agent"),
    # 사용자 2026-11-24: "'장르만케미칼' 로 Sites 와 main board 에 모두 등록" —
    # 두 표면 명시라 nav 등재.
    Site("장르만케미칼", "장르만케미칼", "https://jangreuman-chemical.netlify.app/"),
    # 사용자 2026-12-07: 세 곳 모두 "Sites 랑 메인대시보드에 추가" + 제목 지정 — 두 표면 명시라 nav 등재.
    Site("미국기업 스크리너", "미국기업 스크리너", "https://us-screener-two.vercel.app/?v=2"),
    Site("한국기업 스크리너", "한국기업 스크리너", "https://kr-screener-nine.vercel.app/"),
    Site("Learn Quant", "Learn Quant", "https://hft.md/"),
    # 사용자 2026-12-14: "Sites 와 메인대시보드 모두 추가, 제목은 seso report" — 두 표면 명시라 nav 등재.
    Site("seso report", "seso report", "https://seso.kr/report"),
    # 사용자 2026-12-25: "대시보드랑 Sites 에 모두 추가, 제목은 ramp" — 두 표면 명시라 nav 등재.
    Site("ramp", "ramp", "https://ramp.com/"),
)


def nav_html() -> str:
    """우리 화면 메뉴 아래 **따로 한 줄**(사용자 2026-12-26 "내가 만든 대시보드가 아니라 다른 사람꺼 … 헷갈리니까"). 없으면 빈 문자열.

    ⚠️ 외부로 나가는 링크라 `target="_blank"` + `rel="noopener"` — 새 탭이
    우리 대시보드를 `window.opener` 로 건드리지 못하게 한다."""
    if not SITES:
        return ""
    links = " &middot; ".join(
        f'<a href="{_html.escape(s.url, quote=True)}" target="_blank" '
        f'rel="noopener noreferrer">{_html.escape(s.nav_label)}</a>'
        for s in SITES)
    return ('<div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);font-size:13px">'
            '<span style="opacity:.6">다른 사이트</span> &nbsp;' + links + '</div>')
