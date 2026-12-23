#!/usr/bin/env python3
"""KRX 애프터마켓 · 거래량 상위 보드를 **배선하기 전에 재는** 프로브 — 읽기 전용·₩0.

사용자 2026-09-16: "이제 장후에 NXT 뿐만 아니라 KRX 도 장이 열려 … KRX 도
'장후' 가장 많이 오른 30/떨어진 30 … 네이버와 같은 형식으로 거래량상위 …"
(근거: 네이버증권 공지 153 — KRX 애프터마켓 16:00~20:00 신설).

⚠️ **엔드포인트·필드 이름을 추측해 배선하면 죽은 경로를 배포한다**(#151·#345).
샌드박스는 네이버에 못 닿으므로(ProxyError 실측) 여기서는 **재기만** 하고
배선은 이 출력을 보고 한다.

무엇을 재나
  ① **대조군** — 지금 **화면에서 동작이 증명된** 호출. 같은 주소·같은 함수로
     `/kr52`(52주 신고가·신저가)가 `sortType=high52week` 를 쓰고 있다
     (`naver_ranking_client.fetch_kr_highlow` → `_domestic_paged`). 이게 죽으면
     아래 0건은 '없다' 가 아니라 '이 VM 이 못 닿는다' 이다(#143).
     ⚠️ 옛 판은 대조군을 `sortType=up` 으로 뒀는데 그건 2026-09-18 에 **죽은
     바로 그 값**이다 — 대조군이 시험 대상과 같으면 '못 닿는다' 와 '이 값만
     거절당한다' 가 같은 화면이 되고(#91b 재는 대상이 맞나), 실제로 ①-b 가
     "이 주소의 sortType 이 배당 한 갈래로 좁혀졌다(새 주소를 찾아라)" 를
     냈는데 같은 주소가 52주 값으로는 행을 주고 있다는 사실이 출력 어디에도
     없었다. 시험 대상(`up`)은 대조군 **옆에** 나란히 찍는다(#51).
  ② **거래량 상위의 정렬 키** — 목록을 우리가 적지 않는다. 미끼 값을 보내
     원천이 스스로 적어 보내는 **허용값 목록**을 읽는다(#350·#353 에서
     테마 보드가 같은 방식으로 상한 200 을 알아냈다). 그다음 거래량계로
     보이는 후보를 **실호출**해 행 수·표본을 찍는다.
  ③ **행이 네이버 화면의 칼럼을 다 들고 오나** — 종목명·현재가·전일대비·
     거래량·거래대금·고가·저가·시총. 키를 **자르지 않고 전부** 찍는다
     (자르는 자리가 다음 결정을 가린다, #156·#338).
  ⑤ **NXT 거래 종목을 창으로 가를 수 있나**(2026-09-17 추가) — 사용자가
     "NXT 에 등록안된 기업들도 많다" 고 짚었다. 응답 **필드**로는 못 가르지만
     (④ 실측) KRX 는 체결 창이 애프터마켓뿐이라 **NXT 전용 창**(프리
     08:00–09:00 · 15:40–16:00)의 시간외 체결은 정의상 NXT 다 — 그 하한을 잰다.
     ⚠️ 이 프로브 한 방은 **그 창에 사람이 맞춰 쳐야** 답한다(4종목 표본).
     그래서 같은 날 `bot.venue_universe` 를 심어 시간외 보드 스캔(이미 그
     창에서 2분 주기로 ~200종목을 돈다)이 자동 누적하게 했고, 여기서는 그
     누적분을 **읽어서** 같이 찍는다 — 지금이 전용 창이 아니어도 하한이
     보인다.
  ④ **KRX 애프터마켓이 NXT 와 구별되나** — 이게 이번 라운드의 급소다.
     `overMarketPriceInfo` 는 2026-06 에 'KR 시간외 = NXT' 이던 시절 측정한
     것이고, KRX 애프터마켓이 생긴 지금 그 블록이 어느 거래소인지는 **재지
     않았다**(#165). 그래서 폴링 응답의 **전 키**와 over/nxt/market 이 든
     하위 블록을 통째로 찍어 venue 축이 있는지 본다.
  ⑥ **거래소 축 파라미터가 스키마에 있나**(2026-09-17 추가) — NXT 거래
     종목 **목록**을 주는 파라미터가 있는지. 이름을 지어내 배선하면 죽은
     경로를 배포하므로(#151·#345) 일부러 틀린 값을 넣어 zod 가 스스로
     말하게 한다(#64·#86). '있음' 이어도 그것만으로 배선하지 않는다 —
     그 키로 목록이 실제로 줄어드는지가 그다음 측정이다.

⚠️ 운영 캐시에 **쓰지 않는다**(진단이 자기가 읽을 신호를 오염시키면 안 된다,
#30·#264·#283·#321). 네이버는 직접 친다. ⑤ 는 2026-09-17 부터 시간외 보드
스캔이 쌓아 둔 하한 기록을 **읽는다** — 읽기는 신호를 오염시키지 않고, 그
기록이 없으면 이 프로브는 그 창에 사람이 맞춰 쳐야만 답할 수 있다(옛 판이
그랬다, §Automation-first·#252). 옛 독스트링은 "읽지도 쓰지도 않는다" 였는데
이제 거짓이므로 같은 커밋에서 고쳤다(#55·#286).

실행:
    cd ~/stock && .venv/bin/python -m bot.scripts.kr_board_probe

  ⑦ **새 주소 탐색**(2026-12-23) — 옛 주소가 404(주소 없음)·400 이면 옛 급등·거래량 화면의 SPA 청크에서
     종목 랭킹 주소를 읽고 실호출로 행이 오는지 잰다. 찾아도 배선은 사람이 본 뒤에 한다.

⚠️ 반드시 `cd ~/stock` + `.venv/bin/python` — 홈에서 돌리면 `python -m` 이
패키지를 못 찾고(#278), 시스템 python3 은 의존성이 없다.
"""
from __future__ import annotations

import json
import sys

_PROBE_VER = 6       # 6 = ⑦ 주소가 404 면 SPA 청크에서 새 종목 목록 주소를 찾아 실호출(2026-12-23)

_H = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/125.0.0.0 Safari/537.36"),
      "Accept": "application/json", "Referer": "https://m.stock.naver.com/"}
_LIST = "https://m.stock.naver.com/front-api/domestic/stock/list"
_POLL = "https://polling.finance.naver.com/api/realtime/domestic/stock/{code}"
# 표본 종목 — 대형(코스피)·중형(코스닥). 애프터마켓 체결이 실제로 붙는지
# 보려면 유동성이 있는 종목이어야 한다.
_CODES = ("005930", "000660", "247540")


def _get(url, **params):
    from bot import naver_diag as nd
    import logging
    return nd.get_json(url, headers=_H, log=logging.getLogger("kr_board_probe"),
                       tag="probe", params=params or None)


def _rows(payload):
    """front-api 응답에서 종목 배열 — 모양이 갈리므로 둘 다 본다."""
    if isinstance(payload, dict):
        r = payload.get("result")
        if isinstance(r, dict):
            for k in ("stocks", "list", "items"):
                if isinstance(r.get(k), list):
                    return r[k]
        if isinstance(r, list):
            return r
        for k in ("stocks", "list", "items"):
            if isinstance(payload.get(k), list):
                return payload[k]
    return []


def _banner():
    print(f"kr_board_probe v{_PROBE_VER} · 인터프리터 {sys.executable}")
    try:
        import requests  # noqa: F401
    except Exception as exc:                                # noqa: BLE001
        print(f"❌ 의존성 없음: {type(exc).__name__}: {exc} — "
              "`.venv/bin/python` 으로 다시 돌려 주세요.")
        return False
    return True


# 대조군 = 지금 동작이 **화면으로** 증명된 값(/kr52). 시험 대상 = 죽은 값.
# ⚠️ 값은 `naver_ranking_client` 가 단일 출처지만 여기서는 **리터럴로** 둔다 —
# 모듈 레벨에서 bot 패키지를 import 하면 의존성이 없는 인터프리터에서 배너
# (`_banner`)보다 먼저 죽어 "도달 실패" 와 구별이 안 된다(#132). 대신 회귀가
# 제품 상수와의 동일성 + `fetch_kr_highlow` 의 실제 URL 을 둘 다 못박는다(#38).
_CONTROL_SORT = "high52week"      # `fetch_kr_highlow` 가 쓰는 값
_SUBJECT_SORT = "up"              # `fetch_kr_movers` 가 쓰는 값(2026-09-18~ 400)
_LBL_CONTROL = "52주 갈래(대조군)"
_LBL_SUBJECT = "현행(급등·급락)"

# ① 에서 잰다. True=행 · False=**원천이 요청 모양을 거절했다** · None=판정
# 불가(일시정지·타임아웃·429·네트워크·파싱). 셋은 처방이 전부 다르므로 한
# 값으로 뭉치지 않는다(#54·#82·#279 일시정지는 실패가 아니다).
_SUBJECT_OK: bool | None = None
_PAUSED = False


def subject_state(rows: int, why: str) -> bool | None:
    """시험 대상 관측 → 3-상태(순수). `bool` 로 접으면 타임아웃·429·일시정지가
    "이 값만 거절당한다" 로 찍혀 운영자가 갈 곳이 반대가 된다(#82·#165·#292).

    거절은 원천이 **4xx 로 그렇게 말했을 때만**이다(#352 `REQUEST_SHAPE_4XX`
    단일 출처 — 429·403·404 는 요청 모양 문제가 아니다).
    """
    from bot import naver_diag as nd
    if rows:
        return True
    w = why or ""
    if nd.PAUSED in w:
        return None
    return False if nd.status_from(w) in nd.REQUEST_SHAPE_4XX else None


def control_verdict(*, control_ok: bool, subject: bool | None,
                    control_why: str = "", subject_why: str = "") -> str:
    """관측 → 한 줄(순수 — 배선과 따로 값으로 재려고 뺀다, #176).

    갈래 여섯이고 처방이 전부 다르다(#82):
      - 일시정지      → **우리가 껐다**(결함 아님, 판정 보류 #279·#345)
      - 둘 다 행      → 이 호출은 정상(화면이 비면 원인은 여기 밖)
      - 대조군만 행   → **주소는 살아 있고 값만** 거절당한다(새 주소 아님)
      - 대상 판정불가 → 타임아웃·429·네트워크 — 다시 재야 한다
      - 대상만 행     → 대조군 쪽이 바뀌었다(/kr52 가 폴백인지 같이 볼 것)
      - 둘 다 0행     → 이 VM 이 못 닿는다 = 아래는 전부 판정 불가(#143)
    """
    from bot import naver_diag as nd
    if nd.PAUSED in ((control_why or "") + (subject_why or "")):
        return ("⏸ 네이버 호출을 **우리가 꺼 뒀습니다**(결함 아님) — "
                "이번 실행은 판정 보류입니다")
    if control_ok and subject is True:
        return ("✅ 둘 다 행을 줍니다 — 이 호출은 정상입니다"
                "(화면이 비면 원인은 이 호출 밖입니다)")
    if control_ok and subject is False:
        return ("⚠️ 주소는 **살아 있습니다**(52주 값은 행을 줍니다) — 급등·급락이 "
                "쓰는 값만 거절당합니다. 고칠 자리는 새 주소가 아니라 "
                "`sortType` 의 **값**입니다(#143 대조군이 그 둘을 가릅니다)")
    if control_ok:
        return ("❓ 대조군은 행을 주는데 시험 대상은 **거절도 행도 아닙니다** — "
                "원천이 요청 모양을 거절한 적이 없으니(타임아웃·한도·네트워크일 "
                f"수 있습니다) 판정 불가입니다. 사유: {nd.mask_secrets(subject_why) or '없음'}")
    if subject is True:
        return ("❓ 대조군만 0행입니다 — 52주 값이 바뀌었을 수 있습니다"
                "(/kr52 가 폴백으로 살아 있는 것은 아닌지 같이 볼 것)")
    return ("❌ 둘 다 0행 — 아래 0건은 '원천에 없다' 가 아니라 **판정 불가**"
            "입니다(#143). ①-b 가 무엇이 거절되는지 원문으로 잽니다")


def _section_control():
    """반환 = **대조군**이 행을 줬나(= 이 VM 이 네이버에 닿나).

    시험 대상 결과는 `_SUBJECT_OK` 로 나간다 — 둘을 한 bool 로 뭉치면
    '못 닿는다' 와 '이 값만 거절당한다' 가 같은 화면이 된다(#82·#45).
    """
    global _PAUSED, _SUBJECT_OK
    from bot import naver_diag as nd
    print("\n① 대조군 — 지금 화면에서 동작이 증명된 호출")
    cd, cw = _get(_LIST, sortType=_CONTROL_SORT, category="all",
                  page=1, pageSize=5)
    crows = _rows(cd)
    sd, sw = _get(_LIST, sortType=_SUBJECT_SORT, category="all",
                  page=1, pageSize=5)
    srows = _rows(sd)
    _SUBJECT_OK = subject_state(len(srows), sw)
    _PAUSED = nd.PAUSED in ((cw or "") + (sw or ""))
    print(f"   {'✅' if crows else '❌'} sortType={_CONTROL_SORT} "
          f"(/kr52 가 쓰는 값) → {len(crows)}행"
          + (f" · {nd.mask_secrets(cw)}" if cw else ""))
    print(f"   {'✅' if srows else '❌'} sortType={_SUBJECT_SORT} "
          f"(급등·급락이 쓰는 값) → {len(srows)}행"
          + (f" · {nd.mask_secrets(sw)}" if sw else ""))
    print("   " + control_verdict(control_ok=bool(crows),
                                   subject=_SUBJECT_OK,
                                   control_why=cw, subject_why=sw))
    return bool(crows)



# ── ①-b 요청 모양 ──────────────────────────────────────────────────────────
# 2026-09-18 두 보드가 동시에 빈 화면이 됐다. 화면이 적은 사유는 `sortType=up`
# (하드코딩)과 `__probe__`(미끼) **양쪽에 동일**했다 —
#   `sortType: Invalid input: expected "dividend" ·
#    dividendSortType: Invalid option: expected one of "rate"|"value"`
# 값마다 다른 사유가 오지 않는다는 것은 거절 대상이 그 **값**이 아니라는 뜻이고,
# 그러면 허용값을 묻는 ② 도 영원히 목록을 못 배운다. 무엇이 바뀌었는지는
# **재야** 안다(#12·#165) — 여기서는 판정하지 않고 요청 모양별 원문을 나란히
# 찍는다(#51 나란히 놔야 보인다 · #109 원문 표본을 같이 찍을 것).
# ⚠️ 본문을 짧게 자르지 않는다 — 결정적 필드가 잘리는 자리에서 한 라운드를
# 더 쓴 전례가 있다(#156·#350 자르는 자리가 다음 결정을 가리지 않는가).
_SHAPES = (
    # ⚠️ 대조군 갈래가 **이 목록에 없어서** ①-b 가 "주소가 죽었다" 와 "값만
    # 좁혀졌다" 를 한 번도 가르지 못했다(#143·#51 나란히 놔야 보인다).
    (_LBL_CONTROL, {"sortType": _CONTROL_SORT, "category": "all",
                    "page": 1, "pageSize": 5}),
    (_LBL_SUBJECT, {"sortType": _SUBJECT_SORT, "category": "all",
                    "page": 1, "pageSize": 5}),
    ("sortType 없음", {"category": "all", "page": 1, "pageSize": 5}),
    ("파라미터 없음", {}),
    ("dividend 갈래", {"sortType": "dividend", "dividendSortType": "rate",
                       "category": "all", "page": 1, "pageSize": 5}),
    ("category 없음", {"sortType": _SUBJECT_SORT, "page": 1, "pageSize": 5}),
)


def usable_labels() -> tuple:
    """급등·급락/거래량 상위가 **쓸 수 있는** 모양 = 시험 대상 값을 보내는 것.

    이름 열거가 아니라 `_SHAPES` 에서 파생한다(#24) — 모양을 더할 때마다
    손으로 목록을 고치는 것을 잊으면 "행이 온다" 가 "배선하면 됩니다" 로
    샌다(독립 리뷰 2026-09-19 · #34).
    """
    return tuple(lab for lab, p in _SHAPES
                 if p.get("sortType") == _SUBJECT_SORT)


def shape_verdict(results: list) -> str:
    """관측 → 한 줄 판정(순수). `results` = [(라벨, 행수, 사유)].

    갈래는 셋이고 처방이 전부 다르다(#82):
      - 어느 모양이든 행이 온다      → 그 모양으로 배선하면 된다
      - dividend 갈래만 행이 온다    → 이 주소는 배당 랭킹 전용이 됐다
      - 전부 0행                     → 주소 자체가 바뀌었다(SPA 청크를 읽어야 한다)
    ⚠️ 한 모양도 못 쟀으면 ✅ 도 ❌ 도 아니다(#54)."""
    if not results:
        return "❓ 아무 모양도 못 쟀습니다 — 판정 불가"
    from bot import naver_diag as _nd2
    ok = [lab for lab, n, _w in results if n]
    if not ok:
        # ⚠️ **사유를 봐야** 한다 — 일시정지(우리가 껐다)·타임아웃·429 는
        # "주소가 죽었다" 와 처방이 정반대인데, 옛 판은 그 셋에도 확신에 찬
        # ❌ 를 냈다(독립 리뷰 2026-09-18 · #82·#165·#279·#345). 원천이
        # **요청 모양을 거절**했다고 말한 것(4xx)만 구조 변경의 증거다.
        #
        # ⚠️ 그리고 **거절당한 것과 받아들여졌는데 빈 것은 다른 사실이다**
        # (#82·#45). 2026-09-19 VM 실측에서 넷은 400 인데 `dividend` 갈래만
        # 거절당하지 않고 0행이었다 — 옛 판은 그걸 "다섯 모양 전부 … 거절"
        # 이라고 뭉쳐 적었다(한 모양에 대해 거짓, #292 틀린 라벨은 라벨이
        # 없는 것보다 나쁘다). 그 하나가 오히려 결정적 증거다: 거절 문구가
        # `expected "dividend"` 이고 바로 그 갈래만 통과한다 = 이 주소의
        # `sortType` 이 **배당 한 갈래로 좁혀졌다**.
        rejected = [lab for lab, _n, w in results
                    if _nd2.status_from(w or "") in _nd2.REQUEST_SHAPE_4XX]
        # 사유가 비었다 = 응답은 받았는데 우리가 아는 행이 0 (거절이 아니다)
        served_empty = [lab for lab, n, w in results if not n and not w]
        if not rejected:
            return (f"❓ {len(results)}개 모양 전부 0행인데 **원천이 요청 "
                    "모양을 거절한 적은 없습니다**(일시정지·타임아웃·차단일 "
                    "수 있습니다) — 판정 불가. 사유 원문을 보고 다시 재 주세요.")
        # ⚠️ 위 `if not rejected: return` 이 비지 않음을 이미 보장한다 —
        # 조건부로 두면 **도달 불가한 분기**가 된다(#291, 독립 리뷰 L1).
        head = (f"❌ {len(rejected)}개 모양을 원천이 거절했습니다"
                f"(거절: {', '.join(rejected)})")
        if "dividend 갈래" in served_empty:
            return (head + f" · 거절당하지 않은 것은 {', '.join(served_empty)} "
                    "뿐입니다 — 거절 문구가 `expected \"dividend\"` 인 것과 "
                    "맞물려, 이 주소의 `sortType` 이 **배당 한 갈래로 좁혀진** "
                    "것으로 읽힙니다. 급등·급락/거래량 상위는 이 주소로는 "
                    "다시 안 옵니다 — KRX 벌크 폴백이 임시가 아니라 **이 두 "
                    "보드의 경로**입니다. 다음 측정은 모바일 페이지 청크에서 "
                    "새 주소를 읽는 것입니다(#338 의 그 방법). ⚠️ 그 갈래가 "
                    "0행인 것이 '배당 데이터가 없다' 는 뜻인지 '우리 파서가 "
                    "그 payload 를 모른다' 는 뜻인지는 **안 쟀습니다**(#165).")
        # ⚠️ 거절당하지 **않은** 모양이 있으면 그 사실을 빼먹지 말 것 —
        # 바로 위 주석이 "거절당한 것과 받아들여졌는데 빈 것은 다른 사실이다"
        # 라고 적어 놓고, 이 일반 분기만 `served_empty` 를 버려 같은 뭉뚱그림을
        # 반복하고 있었다(독립 리뷰 2026-09-19 L2 · #82·#292·#286).
        tail = ("" if not served_empty else
                f" ⚠️ 단 {', '.join(served_empty)} 은(는) **거절당하지 "
                "않았습니다**(200 인데 우리가 아는 행이 0) — 그 갈래는 주소가 "
                "죽은 증거가 아닙니다.")
        return (head + " — 이 주소(`domestic/stock/list`)가 더는 종목 랭킹을 "
                "주지 않는 것으로 보입니다. 다음 측정은 모바일 페이지 청크에서 "
                "새 주소를 읽는 것입니다(#338 의 그 방법)." + tail)
    # ⚠️ **"행이 온다" 와 "이 두 보드가 쓸 수 있다" 는 다른 사실이다**(#34).
    # 52주·배당 갈래는 행을 줘도 급등·급락/거래량 상위를 못 만들고, 정렬을
    # **안 지정한** 모양은 어떤 순서인지 우리가 안 쟀다(#165). 옛 판은 그
    # 넷을 `ok` 에 담아 "그 모양으로 배선하면 됩니다" 를 낼 수 있었다.
    usable = [lab for lab in ok if lab in usable_labels()]
    if usable:
        return ("✅ 행을 주는 모양: " + ", ".join(usable)
                + " — 그 모양으로 배선하면 됩니다")
    if _LBL_CONTROL in ok:
        # ⚠️ "나머지는 거절당했습니다" 를 **재지 않고** 적으면 타임아웃·한도가
        # 거절로 둔갑한다(#82·#165·#292). 사실만 갈래로 적는다.
        rej = [lab for lab, _n, w in results if lab != _LBL_CONTROL
               and _nd2.status_from(w or "") in _nd2.REQUEST_SHAPE_4XX]
        others = [lab for lab in ok if lab != _LBL_CONTROL]
        unknown = [lab for lab, n, _w in results
                   if lab != _LBL_CONTROL and not n and lab not in rej]
        facts = []
        if rej:
            facts.append(f"거절당한 것: {', '.join(rej)}")
        if others:
            facts.append(f"행을 준 것: {', '.join(others)}")
        if unknown:
            facts.append(f"거절도 행도 아닌 것: {', '.join(unknown)}")
        return (f"⚠️ `{_LBL_CONTROL}` 가 행을 줍니다 — "
                "주소(`domestic/stock/list`)는 **살아 있고** `sortType` 의 허용 "
                "값 집합만 좁혀진 것으로 읽힙니다. 새 주소를 찾을 자리가 "
                "아닙니다(#143 대조군이 그 둘을 가릅니다) · " + " · ".join(facts)
                + " · 다음 측정은 이 주소가 **아직 받는 값**이 무엇인지 — 미끼는 "
                "판별 유니온의 한 갈래만 답하므로(② 가 목록을 못 배운다) 네이버 "
                "모바일 화면이 실제로 보내는 요청을 청크에서 읽습니다(#338).")
    unmeasured = [lab for lab in ok if lab != "dividend 갈래"]
    if unmeasured:
        return ("⚠️ 행을 주는 것은 " + ", ".join(unmeasured) + " 뿐입니다 — "
                "정렬을 지정하지 않은 응답이라 **어떤 순서인지 안 쟀습니다**"
                "(#165). 거래량 상위로 쓰려면 그 순서를 먼저 재야 합니다"
                "(`kr_volume_client.is_volume_desc`).")
    return ("❌ `dividend` 갈래만 행을 줍니다 — 이 주소가 배당 랭킹 전용이 "
            "됐습니다. 급등·급락/거래량 상위는 다른 주소를 찾아야 합니다.")


def _section_shape() -> None:
    from bot import naver_diag as nd
    print("\n①-b 요청 모양 — 무엇이 거절되는지 원문으로")
    results: list = []
    for label, params in _SHAPES:
        d, why = _get(_LIST, **params)
        rows = _rows(d)
        results.append((label, len(rows), why or ""))
        q = "&".join(f"{k}={v}" for k, v in params.items()) or "(없음)"
        mark = "✅" if rows else "❌"
        print(f"   {mark} {label}: {q}")
        print(f"      → {len(rows)}행" + (f" · {nd.mask_secrets(why)}" if why else ""))
    print("   " + shape_verdict(results))

def _section_sorts():
    print("\n② 거래량 상위의 정렬 키 — 허용값을 원천에게 묻는다")
    from bot.naver_sector_client import allowed_values
    _d, why = _get(_LIST, sortType="__probe__", category="all", page=1, pageSize=5)
    # ⚠️ 제품(`kr_volume_client._learn_sort_type`)과 **같은 귀속**으로 읽는다 —
    # 감사가 화면과 다른 것을 배우면 통계가 갈린다(#35·#38). 그리고 사유 갈래도
    # 제품의 술어를 그대로 부른다(리터럴 기대 / 잘림 / 남의 키 / 거절 없음, #82).
    vals = allowed_values(why, key="sortType")
    if not vals:
        from bot.kr_volume_client import learn_fail_reason
        from bot.naver_sector_client import list_truncated
        print(f"   ❌ 허용값을 못 읽었습니다 — {learn_fail_reason(why)}")
        if list_truncated(why):
            # 갈래마다 **처방**이 다르고, 이 자리의 독자는 프로브를 돌리는
            # 사람이다 — 제품 문구는 '무엇이' 까지만 말한다(#82).
            print("   ⇒ `naver_diag._sanitize` 한도를 올려 다시 재야 합니다.")
        return ()
    print(f"   ✅ 원천이 밝힌 허용값 {len(vals)}종: {', '.join(vals)}")
    return vals


def _section_rows(vals):
    print("\n③ 후보 정렬 키 실호출 — 제품과 **같은 선택기·같은 판정**")
    # ⚠️ v1 은 여기서 `("volume","trade","amount","value")` 이름 필터를 자체로
    # 갖고 있었다. 실측 허용값에서 그건 `marketValue`(='value' 포함) **하나만**
    # 고르고 — 정작 `quantTop` 은 한 번도 안 불렀다. 제품에서 #46·#291 을 이유로
    # 걷어낸 바로 그 이름 판정이 계측에만 남아 있었고, 그래서 감사와 화면이
    # 다른 선택기를 쓰고 있었다(#35 감사는 화면이 쓰는 그 선택기를 부를 것).
    # 이제 제품 함수를 그대로 부르고 판정도 제품의 `is_volume_desc` 가 한다.
    import bot.kr_volume_client as kv
    cands = list(kv.volume_sort_candidates(tuple(vals)))[:kv._TRIAL_BUDGET]
    print(f"   시험 순서(제품 volume_sort_candidates, 예산 {kv._TRIAL_BUDGET}): "
          f"{', '.join(cands)}")
    for v in cands:
        d, why = _get(_LIST, sortType=v, category="all", page=1,
                      pageSize=kv._TRIAL_ROWS)
        rows = _rows(d)
        if not rows:
            print(f"   · {v:<22} 0행 — {why or '사유 없음'}")
            continue
        # 판정을 여기서 재구현하면 제품과 갈라진다(#35·#169).
        verdict = kv.is_volume_desc(rows)
        mark = "✅ 거래량 내림차순" if verdict else "❌ 거래량 내림차순 아님"
        print(f"   · {v:<22} {len(rows)}행 — {mark}")
        first = rows[0] if isinstance(rows[0], dict) else {}
        print(f"       전 키: {', '.join(sorted(first))}")
        print(f"       표본: {json.dumps(first, ensure_ascii=False)[:600]}")


def _walk(obj, path=""):
    """venue 축으로 보이는 키를 전부 모은다 — 이름을 우리가 고르지 않는다.

    ⚠️ v1 은 dict·list 값을 `type(v).__name__` 으로 접어 찍었다. 2026-09-16
    VM 실측에서 그게 정확히 **다음 결정을 가렸다** — `stockExchangeType =
    dict` · `integratedPriceInfo`(이름 필터에도 안 걸림)가 접혀, venue 축이
    거기 있는지 없는지 판정할 수 없었는데 출력만 보면 '없다'로 읽혔다
    (#156·#338·#350 자르는 자리가 다음 결정을 가리지 않는가 · #165 재지 않은
    것을 단정하지 말 것). 이제 **접지 않고 통째로** 찍는다.
    """
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            lk = k.lower()
            if any(w in lk for w in ("nxt", "over", "market", "session", "venue",
                                     "exchange", "integrated", "krx")):
                hits.append((p, v if not isinstance(v, (dict, list))
                             else json.dumps(v, ensure_ascii=False)))
            hits += _walk(v, p)
    elif isinstance(obj, list):
        # ⚠️ v2 는 dict 만 재귀해 **리스트 안**을 못 봤다(독립 리뷰 2026-09-17
        # 실측: `{"overMarketPriceInfoList":[{"nxtVenue":"NXT"}]}` → 경로 0건).
        # 이름으로 가르는 필드가 실제로 있는데 '없음'이라 찍으면 그게 바로
        # #165(재지 않은 것을 단정)이고, 같은 출력의 위쪽 덤프와도 모순된다.
        for i, v in enumerate(obj):
            hits += _walk(v, f"{path}[{i}]")
    return hits


def _n(v):
    """'16,386,371' · 16386371 → float | None (순수)."""
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def venue_axis_paths(item: dict) -> list:
    """응답 안에서 **거래소를 이름으로 가르는** 경로(순수). 없으면 [].

    ⚠️ 이건 '거래소 축이 없다' 의 **필요조건**일 뿐이다 — 이름 없이 **값으로만**
    가르는 필드(`marketSessionType: "NXT_AFTER"` 류)가 있을 수 있고, 다른
    엔드포인트는 재지 않았다(#165·#274 이 검사가 못 보는 축). 그래서 호출부는
    "이 응답엔 **이름으로** 가르는 필드가 없다" 까지만 말한다.
    리스트 안 중첩은 `_walk` 가 재귀하므로 본다(독립 리뷰 2026-09-17).
    """
    return [(p, v) for p, v in _walk(item)
            if "nxt" in p.lower() or "krx" in p.lower()]


def composition_check(item: dict) -> tuple[str, str]:
    """(판정키, 사람이 읽는 줄) — `통합 = 본체 + 시간외` 인가(순수).

    2026-09-17 VM 실측에서 삼성전자·SK하이닉스의 **거래량·거래대금 네 쌍이
    원 단위까지** 이 항등식을 만족했다(11,438,019 + 4,948,352 = 16,386,371 등).
    즉 `integratedPriceInfo` 는 '거래소 통합' 이 아니라 **본체 + 시간외 합산**
    으로 읽힌다.

    ⚠️ 그렇다고 거래소를 주장하지는 않는다 — '본체' 가 KRX 정규장인지 KRX
    전체인지 이 산수로는 못 가른다(두 가설이 같은 수치를 낸다, #255). 이
    함수는 **항등식 성립 여부**만 말한다.
    """
    reg = _n(item.get("accumulatedTradingVolumeRaw")
             or item.get("accumulatedTradingVolume"))
    om = item.get("overMarketPriceInfo")
    ip = item.get("integratedPriceInfo")
    if not isinstance(om, dict) or not isinstance(ip, dict):
        return ("unmeasurable", "시간외·통합 블록이 없어 구성 검산 불가(판정 불가)")
    over = _n(om.get("accumulatedTradingVolumeRaw")
              or om.get("accumulatedTradingVolume"))
    integ = _n(ip.get("accumulatedTradingVolumeRaw")
               or ip.get("accumulatedTradingVolume"))
    if reg is None or over is None or integ is None:
        return ("unmeasurable", "거래량 셋 중 하나를 못 읽어 구성 검산 불가(판정 불가)")
    got = reg + over
    mark = "✅" if abs(got - integ) < 1 else "❌"
    return (("ok" if mark == "✅" else "mismatch"),
            f"{mark} 구성 검산 본체 {reg:,.0f} + 시간외 {over:,.0f} = {got:,.0f}"
            f" vs 통합 {integ:,.0f}")


_VENUE_MISMATCH: list = []   # ④ 구성 검산이 어긋난 종목 — 마지막 줄이 말한다


def _section_venue():
    print("\n④ KRX 애프터마켓이 NXT 와 구별되나 — 폴링 응답 전수")
    for code in _CODES:
        d, why = _get(_POLL.format(code=code))
        datas = (d or {}).get("datas") if isinstance(d, dict) else None
        if not datas:
            print(f"   · {code} 0행 — {why or '사유 없음'}")
            continue
        it = datas[0]
        print(f"   · {code} 전 키: {', '.join(sorted(it))}")
        for p, v in _walk(it):
            print(f"       {p} = {v}")
        vp = venue_axis_paths(it)
        om = it.get("overMarketPriceInfo")
        if vp:
            print("       거래소를 이름으로 가르는 경로: "
                  + ", ".join(p for p, _v in vp))
        elif isinstance(om, dict):
            print("       거래소를 이름으로 가르는 경로: **없음**"
                  "(이 응답 기준 — 다른 엔드포인트는 안 쟀다)")
        else:
            # ⚠️ 시간외 블록이 안 붙은 응답에서 '없음' 을 같은 확신으로 찍으면
            # 대표성 없는 관측이 확인으로 읽힌다(#41 여유·우연으로 사실을 덮지
            # 말 것 · #54 대조 0건은 통과가 아니다).
            print("       거래소 축: 판정 불가 — 시간외 블록이 안 붙었다(창 밖)")
        key, line = composition_check(it)
        if key == "mismatch":
            _VENUE_MISMATCH.append(code)
        print("       " + line)
        if isinstance(om, dict):
            print(f"       overMarketPriceInfo 원문: "
                  f"{json.dumps(om, ensure_ascii=False)}")
        else:
            print("       overMarketPriceInfo 없음 — 이 시각엔 시간외 블록이 "
                  "안 붙습니다(장중/장 완전 종료).")


def nxt_lower_bound(codes_with_over: list, venue: str, branch: str) -> str:
    """⑤ 판정(순수) — 지금 창에서 NXT 거래 종목을 **확정**할 수 있나.

    사용자 2026-09-17: "이 NXT 랑 KRX 애프터랑 안겹치는것도 많을텐데. NXT 에
    등록안된 기업들도 많기 때문에." 맞는 지적이고, 보드가 거래소로 거르지 못하는
    것은 **응답에 거래소 필드가 없기 때문**이다(#373b 실측). 그래서 같은 날
    거래소별 두 보드를 한 장으로 합쳤다(#378). 필드로는 못 가르지만 **창으로는** 갈린다 — KRX 는 체결
    창이 애프터마켓뿐이라 NXT 전용 창(프리 08:00–09:00 · 15:40–16:00)에 붙는
    시간외 체결은 정의상 NXT 다. 그 구간의 종목이 'NXT 거래 종목' 의 하한이다.

    ⚠️ 하한이지 목록이 아니다 — 그 창에 체결이 없었을 뿐인 NXT 종목이 있다
    (#54·#165 잰 범위를 빼고 말하지 말 것). 그리고 이 연역은 **원천이 밝힌
    창**(공지 153) 위에 선다(#165).
    """
    if branch == "closed":
        # ⚠️ 창을 리터럴로 적으면 `kr_session` 표와 갈라진다(#38·#55, 독립 리뷰
        # 2026-09-17 M1 — 같은 커밋에서 파생 헬퍼를 만들어 놓고 여기만 옛
        # 리터럴이었다).
        from bot.kr_session import exclusive_window_label
        return (f"⏭ 지금은 체결 창 밖 — 잴 것이 없습니다(전용 창 "
                f"{exclusive_window_label()} 에 돌리면 확정됩니다).")
    if branch == "overlap":
        # ⚠️ 2026-09-17 보드 합침(#378): 옛 문구는 "두 보드가 같은 목록을 낸다"
        # 였는데 보드가 하나라 그 문장이 없는 것을 가리킨다(#55). 남는 사실은
        # "이 보드는 거래소로 거르지 않는다" 이고 그게 운영자가 알 것이다.
        return ("❓ 지금은 KRX·NXT 체결 창이 **겹치는** 구간이라 이 블록의 "
                "거래소를 못 가릅니다 — 이 보드는 거래소로 거르지 않으므로 "
                "이 목록의 귀속도 못 가립니다(시장이 같아서가 아니라).")
    if not codes_with_over:
        return (f"❓ 지금은 {venue} 전용 창인데 표본에 시간외 체결이 하나도 "
                "안 붙었습니다 — 표본이 그 창에 거래가 없었을 뿐일 수 있습니다.")
    return (f"✅ 지금은 {venue} 전용 창이라 아래 종목의 시간외 체결은 정의상 "
            f"{venue} 입니다(하한): " + ", ".join(codes_with_over))


def _section_nxt_universe() -> None:
    print("\n⑤ NXT 거래 종목을 창으로 가를 수 있나 — 전용 창 하한")
    from bot.kr_session import exclusive_venue, now_kst
    venue, branch = exclusive_venue(now_kst())
    hit = []
    if branch != "closed":
        for code in _CODES:
            d, why = _get(_POLL.format(code=code))
            datas = (d or {}).get("datas") if isinstance(d, dict) else None
            if not datas:
                print(f"   · {code} 0행 — {why or '사유 없음'}")
                continue
            om = datas[0].get("overMarketPriceInfo")
            vol = _n((om or {}).get("accumulatedTradingVolume")) if isinstance(om, dict) else None
            print(f"   · {code} 시간외 누적거래량 = "
                  f"{'없음' if vol is None else int(vol)}")
            if vol:
                hit.append(code)
    print("   " + nxt_lower_bound(hit, venue, branch))
    print("   — 누적(보드 스캔이 자동으로 쌓은 것, 네트워크 콜 0):")
    try:
        from bot.venue_universe import format_lines
        for line in format_lines():
            print("   " + line)
    except Exception as exc:                                  # noqa: BLE001
        print(f"   ❌ 누적 기록을 못 읽었습니다: {type(exc).__name__}: {exc}")
    print("   ⚠️ NXT 거래 종목 **목록**을 주는 원천은 아직 안 쟀습니다 — "
          "이름을 추측해 배선하면 죽은 경로를 배포합니다(#151·#345).")


_VENUE_PARAMS = ("stockExchangeType", "exchange", "exchangeType", "market",
                 "marketType", "venue", "tradingVenue", "nxt",
                 "alternativeExchange")


def _section_venue_params() -> None:
    """⑥ 거래소 축 파라미터 후보 — **재기만** 한다(읽기 전용).

    사용자 결정 대기 사항이었다: 보드를 NXT 거래 종목만으로 거르려면 그
    **목록 원천**이 필요한데, 샌드박스는 네이버에 못 닿아 후보를 실호출로
    못 쟀다. 이름을 지어내 배선하면 죽은 경로를 배포한다(#151·#345) —
    zod 는 **모르는 키를 조용히 버리고**(200) 아는 키에 잘못된 값이 오면
    그 키를 이름으로 지목해 4xx 를 준다. 그래서 일부러 틀린 값을 넣으면
    원천이 스스로 스키마를 말해 준다(#64·#86·#351·#353).

    ⚠️ 이 섹션이 '있음'을 찍어도 **그것만으로 배선하지 않는다** — 그다음
    측정(그 키로 받은 목록이 실제로 줄어드나)이 답한다. 그리고 여기 쓰는
    후보 목록은 우리가 적은 것이라 **원천이 쓰는 이름이 그 밖일 수 있다**
    (#24 열거는 목록 밖을 못 잡는다) — ④ 의 전 키 덤프가 짝이다.
    """
    print("\n⑥ 거래소 축 파라미터가 스키마에 있나 — 원천에게 묻는다")
    from bot.naver_sector_client import (SKIPPED_VERDICT,
                                         abort_param_sweep,
                                         classify_param_probe,
                                         demote_shared_status, allowed_values)
    from bot import naver_diag as _nd
    base, base_why = _get(_LIST, sortType="up", category="all", page=1,
                          pageSize=20)
    # ⚠️ 200 판정은 **응답(payload)이 왔는가**로 한다 — 추출된 행의
    # truthiness 로 보면 "원천이 200 인데 0행" 이 '도달 실패' 로 찍힌다
    # (독립 리뷰 실측). 처방이 정반대인 갈래이고(#82), 무엇보다
    # `base_status` 가 None 이 되면 #352 의 '이 키에만 4xx' 분기가 통째로
    # 죽어 **이 섹션이 찾으려는 그 성공 케이스**(키가 먹혀 0행으로 걸러짐)를
    # '판정 불가' 로 닫아 버린다. 형제 `probe_params` 와 같은 규약이다(#38).
    base_ok = base is not None
    base_n = len(_rows(base)) if base_ok else None
    base_status = 200 if base_ok else _nd.status_from(base_why)
    print(f"   기준선: sortType=up · pageSize=20 → "
          + (f"{base_n}행" if base_ok else f"실패({base_why})"))
    if not base_ok:
        # 대조군이 죽으면 아래 판정은 '있음/없음' 이 아니라 **판정 불가**다
        # (#143) — 그 사실을 먼저 적는다.
        print("   ⚠️ 대조군이 실패했습니다 — 아래 결과는 판정 불가로 읽을 것")
    rows: list = []
    # ⚠️ 이어진 판정 불가가 3개면 멈춘다 — 한도·차단이 걸린 뒤 남은 후보를 더
    # 치는 것은 순손실이고 한도만 더 태운다(#279·#346·#354). 요청 모양 4xx 는
    # 우리가 찾는 신호라 여기 안 걸린다. 형제 `probe_params` 와 **같은 함수**를
    # 쓴다 — 복제하면 한쪽만 고쳐진다(#38).
    stop = ""
    for i, key in enumerate(_VENUE_PARAMS):
        if stop:
            rows.append([key, None, "", None, SKIPPED_VERDICT])
            continue
        d, why = _get(_LIST, sortType="up", category="all", page=1,
                      pageSize=20, **{key: "__probe__"})
        ok = d is not None
        status = 200 if ok else _nd.status_from(why)
        n = len(_rows(d)) if ok else None
        rows.append([key, status, why, n,
                     classify_param_probe(status, why, key, n, base_n,
                                          base_status)])
        stop = abort_param_sweep(rows)
        if i + 1 >= len(_VENUE_PARAMS):
            stop = ""
    demote_shared_status(rows)
    measured = 0
    for key, status, why, n, verdict in rows:
        if not verdict.startswith("판정 불가"):
            measured += 1
        extra = f" · {n}행(기준선 {base_n})" if (
            n is not None and base_n is not None) else ""
        print(f"   {key:<20} {verdict}{extra}"
              + (f" — {why}" if why and status != 200 else ""))
        # 후보마다 **그 키의** 목록만 — 옛 판은 같은 응답의 남의 목록을
        # 이 후보의 허용값으로 적었다(#352 의 재발, #46).
        vals = allowed_values(why, key=key) if status and status != 200 else ()
        if vals:
            print(f"       원천이 밝힌 허용값 {len(vals)}종: {', '.join(vals)}")
    if stop:
        print(f"   ⚠️ {stop}")
    if not measured:
        # 한 건도 못 쟀다 — 성공으로 집계하면 "후보에 아무것도 없다"로
        # 읽힌다(#54 대조 0건은 통과가 아니다).
        print("   ❌ 한 건도 재지 못했습니다 — 위 사유를 볼 것")
    elif not any(v.startswith("있음") for *_x, v in rows):
        # 총계(물은 수)와 소계(잰 수)는 다른 모집단이다 — 둘 다 적는다(#45).
        print(f"   ⚠️ 후보 {len(rows)}종 중 {measured}종을 쟀고 스키마에 있는 "
              "것이 없습니다 — 이 엔드포인트로는 거래소를 못 거릅니다. 우리가 "
              "적은 후보 밖의 이름일 수 있으니 ④ 의 전 키 덤프를 같이 볼 것(#24).")


# ── ⑦ 주소가 옮겨 갔을 때(2026-12-23 VM 로그 `Route GET:/front-api/domestic/stock/list … not found`) ──
# 404 는 '막혔다' 가 아니라 '그 주소가 없다' 는 원천의 답이다(업종 #460 과 같은 날의 모양). 새 주소를
# **지어내지 않고**(#151·#338) 옛 화면(급등·거래량 페이지)이 지금 부르는 주소를 그 화면의 SPA 청크에서
# 읽고, 종목 행이 실제로 오는지 **실호출로** 잰다. 배선은 이 출력을 보고 한다(#25·#345 '찾음' ≠ '동작함').
_DISCOVER_PAGES = (
    "https://finance.naver.com/sise/sise_rise.naver",       # 옛 급등 화면(업종 sise_group 이 SPA 가 된 자리의 형제)
    "https://finance.naver.com/sise/sise_quant.naver",      # 옛 거래량 상위 화면
    "https://m.stock.naver.com/",
)
_STOCK_WORDS = ("rank", "stock", "rise", "fall", "quant", "trad", "volume", "up", "down", "top")
_TRY_CAP = 24          # 실호출 상한(읽기 전용 프로브라도 원천을 두드리는 수는 유계로, #116)
_TRY_PARAMS = ({"sortType": _SUBJECT_SORT, "page": 1, "pageSize": 5}, {"size": 5}, {})


def stock_route_candidates(paths) -> list:
    """청크에서 읽은 API 경로 → 종목 랭킹 후보(순수). 국내만 · 템플릿 조각(`{`·`$`) 제외 ·
    옛 주소 제외. 이름 열거로 자르지 않고 낱말 후보로 거른다(#24) — 무엇이든 실호출로 재므로
    넓혀도 틀린 주소가 채택되지는 않는다."""
    out = []
    for p in paths or []:
        q = str(p)
        low = q.lower()
        if "{" in q or "$" in q or "domestic" not in low or "front-api/domestic/stock/list" in low:
            continue
        if any(w in low for w in _STOCK_WORDS) and q not in out:
            out.append(q)
    return out


def route_verdict(tried: list) -> str:
    """[(주소, 행수, 사유)] → 한 줄(순수). 한 건도 못 쟀으면 판정 불가(#54)."""
    if not tried:
        return "❓ 시험한 후보가 없습니다 — 청크에서 종목 랭킹으로 보이는 경로를 못 찾았습니다(위 원문 경로를 봐 주세요)"
    ok = [u for u, n, _w in tried if n]
    if ok:
        return "✅ 종목 행을 주는 주소: " + ", ".join(ok[:3]) + " — 이 출력을 붙여 주시면 그 주소로 배선합니다"
    return (f"❌ 후보 {len(tried)}개 전부 행이 없습니다 — 사유 원문(특히 400 이 적어 보낸 허용값)을 "
            "보고 다음 후보를 정합니다")


def _section_discover() -> None:
    from bot import naver_diag as nd
    from bot import naver_spa_discover as disc
    import requests
    print("\n⑦ 새 주소 탐색 — 옛 화면의 SPA 청크에서 종목 랭킹 주소를 읽고 실호출")

    def _fetch(u: str) -> tuple:
        try:
            r = requests.get(u, headers={**_H, "Accept": "*/*"}, timeout=8)
            if r.status_code != 200:
                return None, nd.http_reason(r.status_code, len(r.content or b""))
            return r.text, ""
        except Exception as exc:                            # noqa: BLE001
            return None, nd.http_reason(None, exc=exc)

    tried: list = []
    for page in _DISCOVER_PAGES:
        host = "/".join(page.split("/")[:3])
        paths, why = disc.discover(page, must_contain="", fetch=_fetch, prefer="page",
                                   chunk_cap=40, byte_cap=9_000_000)
        cands = stock_route_candidates(paths)
        print(f"   {page}: 경로 {len(paths)}개 · 후보 {len(cands)}개" + (f" · {why}" if why else ""))
        dom = [p for p in paths if "domestic" in str(p).lower()]
        if dom:
            print("      국내 경로 원문: " + ", ".join(map(str, dom[:20])))
        for c in cands:
            if len(tried) >= _TRY_CAP:
                break
            url = disc.absolute(c, host=host)
            if any(u == url for u, _n, _w in tried):
                continue
            n, last = 0, ""
            for params in _TRY_PARAMS:
                d, w = _get(url, **params)
                n = len(_rows(d))
                last = w or ("" if n else nd.body_sample(d, 160))
                if n or nd.status_from(w or "") == 404:
                    break
            tried.append((url, n, last))
            print(f"      {'✅' if n else '❌'} {url} → {n}행" + (f" · {nd.mask_secrets(last)}" if last else ""))
    print("   " + route_verdict(tried))


def main() -> int:
    if not _banner():
        return 2
    from bot.kr_session import now_kst, phase, window_label
    t = now_kst()
    print(f"\n지금 {t:%Y-%m-%d %H:%M} KST · KRX {phase('KRX', t)[1]} · "
          f"NXT {phase('NXT', t)[1]}")
    print(f"   KRX 체결 창 {window_label('KRX')}")
    print(f"   NXT 체결 창 {window_label('NXT')}")
    print("   ⚠️ ④ 는 **애프터마켓 창 안**(16:00~20:00 KST)에서 돌려야 "
          "의미가 있습니다 — 창 밖이면 시간외 블록이 안 붙습니다.")
    global _PAUSED, _SUBJECT_OK
    _SUBJECT_OK = None          # 실행마다 초기화 — 남은 값이 다음 판정을 정하면
    _PAUSED = False             # 안 된다(#114 루프 잔여 상태 · #30).
    ok = _section_control()
    if _PAUSED:
        # ⚠️ 우리가 끈 것은 장애가 아니다 — 안 물어본 원천을 여섯 번 더
        # 두드리면 일시정지의 뜻이 깨진다(#279·#345). 건너뛴 사실은 적는다(#54).
        print("\n①-b 요청 모양 — ⏭ 건너뜀(네이버 호출을 우리가 꺼 뒀습니다)")
    elif not ok or _SUBJECT_OK is False:
        # 대조군이 죽었으면 ② 이후는 전부 '판정 불가' 다. 대조군이 살아 있어도
        # **시험 대상이 거절당했으면** 무엇이 거절되는지가 이 라운드의 질문이다
        # — 옛 판은 그때 ①-b 를 건너뛰어 원문이 한 줄도 안 남았다(#143·#109).
        _section_shape()
    vals = _section_sorts()
    if vals:
        _section_rows(vals)
    else:
        # ⚠️ 조용히 건너뛰면 마지막 줄이 **안 한 일을 했다고** 말한다
        # (#54 대조 0건은 통과가 아니다 · #286 도구가 자기 자신에 대해 사실
        # 아닌 것을 말하지 말 것). 건너뛴 사실을 그 자리에 적는다.
        print("\n③ 후보 정렬 키 실호출 — ⏭ 건너뜀(② 가 허용값을 못 읽어 "
              "시험할 후보가 없습니다)")
    if not _PAUSED and _SUBJECT_OK is not True:
        # 옛 주소가 시험 대상을 못 주면(400·404) 새 주소를 찾는다 — 살아 있으면 두드리지 않는다
        _section_discover()
    _section_venue()
    _section_nxt_universe()
    _section_venue_params()
    done = "②③" if vals else "②"
    print(f"\n판정은 사람이 합니다 — 위 {done} 이(가) 거래량 보드의 정렬 키를, "
          "④⑤⑥ 이 KRX/NXT 구별 가능 여부를 정합니다(⑥ 이 '있음' 을 찍어도 "
          "그것만으로 배선하지 않습니다 — 목록이 실제로 줄어드는지가 다음 "
          "측정입니다).")
    if _VENUE_MISMATCH:
        # ⚠️ 판정키를 계산해 놓고 마지막 줄에 안 실으면 없는 것과 같다
        # (#123 계열) — ❌ 는 rc 에도 실린다(#54).
        print("   ❌ ④ 구성 검산 불일치: "
              + ", ".join(_VENUE_MISMATCH)
              + " — `통합 = 본체 + 시간외` 가 깨졌습니다(원천 구조 변경 의심).")
    # ⚠️ 시험 대상이 거절당한 실행에 rc=0 을 내면 "이상 없음" 으로 읽힌다 —
    # 화면 두 장이 폴백으로 서빙 중인 사실이 종료코드에서 사라진다(#54·#41).
    # 단 **일시정지는 결함이 아니다**(#279·#345) — 그때는 rc=0.
    if _PAUSED:
        return 0
    return 0 if (ok and _SUBJECT_OK is not False and not _VENUE_MISMATCH) else 1


if __name__ == "__main__":
    raise SystemExit(main())
