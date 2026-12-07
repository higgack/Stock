"""블로그 Watcher — 네이버 블로그(_BLOGS 목록) 새 글 자동 감지 →
NOAH 채널 포워드 + 아카이브(ingest).

흐름: RSS poll → 새 GUID(블로그별 categories 설정이 있으면 그 prefix 만,
None 이면 전체 글) → 원문 전문 fetch(m.blog.naver.com) → 텔레그램 push
(제목 한 줄, 링크 임베드) + JSON 아카이브(대시보드 blog.html — 전문 +
맨 밑 원문 링크 + 🗑️).

**LLM 0 → 비용 ₩0** (요약 제거, 사용자 2026-06-11). RSS 실패 시 graceful
skip.

⛔ **새로 등록되는 블로그는 예외 없이 '새 글부터'가 디폴트다**(사용자
2026-08-24·08-26 확정: "새로운 글만 올라오면 되는거야. 새로 등록되는 것들은
모두. 이건 디폴트야"). 첫 run 은 기존 글을 **seen 처리만** 하고 push 하지
않는다(`state["init"][blog_id]`) — 백필 옵션은 **두지 않는다**. 레지스트리
항목의 필수 키는 `{id, title, categories}` 이고 선택 키는 `channel`(실측
채널 제목 = 정체성 대조 기준) · `title_any`/`title_none`(제목 축 필터)뿐이라
— 어디에도 백필을 여는 자리가 없고,
회귀가 `_BLOGS` **전 항목**에 대해 이 계약을 검사한다(#24 이름 열거는 새
항목을 못 잡는다). 2차 방어로 날짜가드(`_MAX_AGE_DAYS`)가 있어, 초기화를
건너뛰어도 오래된 글은 push 되지 않는다.

systemd: blog-watch.timer (30분) → oneshot.
수동: cd ~/stock && .venv/bin/python -m bot.blog_watch
"""

from __future__ import annotations

import html as _html
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

log = logging.getLogger("bot.blog_watch")

_KST = timezone(timedelta(hours=9))
# 감시 블로그 목록 (멀티 블로그 — 사용자 2026-06-15 teasky0221 추가). 각 블로그:
# id(네이버 blogId) + title(표시명, 비면 런타임 RSS 채널 title 로 보강) +
# categories(수집 카테고리 prefix; None = 전체 글). 새 블로그는 첫 run 에
# **per-blog 초기화**로 기존 글 seen 처리(폭주 방지) → 이후 새 글만 push.
# 선택 키 셋(다음 사람이 있는 줄도 모르면 없는 것과 같다, #55):
#   · channel     — 실측 원천 채널 제목. `--check` 의 정체성 대조 기준이고
#                   표시명(title)과 다를 수 있다(필명 vs 블로그 제목, #362).
#   · title_any   — 제목에 이 중 하나가 있어야 통과(카가: 결산 글만)
#   · title_none  — 제목에 이 중 하나가 있으면 제외(간동: 주별결산 제외)
# 제목 축은 카테고리 축과 **AND** — 카테고리로 못 가르는 요구가 실재한다(#363).
_BLOGS = (
    {"id": "teasky0221", "title": "필승", "categories": None},   # 전체 글 (사용자 2026-06-15)
    {"id": "doctordk", "title": "의교창", "categories": None},   # 전체 글 (사용자 2026-06-15)
    {"id": "jkhan012", "title": "천상천하", "categories": None},  # 전체 글 (사용자 2026-06-18)
    {"id": "ranto28", "title": "메르", "categories": None},      # 전체 글 (사용자 2026-06-18)
    {"id": "richyun0108", "title": "작은 투자자", "categories": None},  # 전체 글 (사용자 2026-06-22)
    {"id": "bboyanaga", "title": "애널리스트 김경민", "categories": None},  # 전체 글 (사용자 2026-06-23)
    {"id": "usforall", "title": "모두의 미국주식", "categories": None},  # 전체 글 (사용자 2026-07-05)
    # 사용자 2026-08-20 (m.blog.naver.com/roe_20, 표시명 사용자 확정).
    # "앞으로 포스팅하는것부터" = per-blog init 기본동작(첫 run 은 기존 글
    # seen 처리만·push 생략) 그대로라 별도 설정 불요 — 백필 없음.
    {"id": "roe_20", "title": "게으른 투자자", "categories": None},  # 전체 글
    # 사용자 2026-08-24 (blog.naver.com/arirangya, 표시명 사용자 확정).
    # 첫 run 은 per-blog init 으로 기존 글 seen 처리만 — 백필 없이 새 글부터.
    {"id": "arirangya", "title": "사색하는 투자자", "categories": None},  # 전체 글
    # 사용자 2026-08-26 (blog.naver.com/intelligent_tiger, 표시명 사용자 확정).
    # "시황만 받아보고 싶어" → 카테고리 필터. VM `--check` 실측 분포(50건 중):
    # 알바트로스님의 초대장 24(푸쉬업 일지) · 국내증시 시황정리 19 · 내돈내산
    # 주식 명서 4 · 끄적끄적 주식낙서 2 · 월별 결산일지 1. 접두어는 **원천이
    # 싣는 이름 그대로** — 추측하면 startswith 가 안 맞아 조용히 0건이 된다.
    {"id": "intelligent_tiger", "title": "영리한 타이거",
     "categories": "국내증시 시황정리"},
    # 사용자 2026-08-27 (blog.naver.com/hwasikyuljeon, 표시명 사용자 확정).
    # 첫 run 은 per-blog init 으로 기존 글 seen 처리만 — 백필 없이 새 글부터.
    {"id": "hwasikyuljeon", "title": "인문학자의 화식열전",
     "categories": None},  # 전체 글
    # 사용자 2026-08-30 (blog.naver.com/jsi4914, 표시명 사용자 확정).
    # 첫 run 은 per-blog init 으로 기존 글 seen 처리만 — 백필 없이 새 글부터.
    {"id": "jsi4914", "title": "지댕", "categories": None},  # 전체 글
    # 사용자 2026-09-13 3건 일괄 추가(표시명 사용자 확정). 첫 run 은 per-blog
    # init 으로 기존 글 seen 처리만 — 백필 없이 새 글부터(위 ⛔ 디폴트).
    # 제거: bvmzzin1023("한라산유기농백수") — 사용자 2026-09-13 "별로 괜찮은
    # 글을 안 올리는 것 같다". 수집만 멈추고 기존 아카이브는 그대로 둔다.
    {"id": "ggbbvv", "title": "간동", "categories": None,
     "channel": "개미의 투자 일상",
     # 사용자 2026-09-13: "주별결산은 주식내용이 아니니 월별결산 그런것만".
     # ⚠️ 1차는 `title_any=("결산",)` 이었는데 **VM 실측이 그걸 반증했다** —
     # 50건 중 32건이 통과했고 거기엔 `운동 & 독서 결산 (2/48)` 처럼 주식과
     # 무관한 결산이 섞였다(주간 결산은 제외어가 잡았지만 이건 못 잡는다).
     # 실측 제목으로 다시 고른 판별어가 **"투자 결산"** 이고, 같은 10건에
     # 10/10 정확하다(`26년 8월/7월 투자 결산` 만 통과).
     #   ✅ 26년 8월 투자 결산 · 26년 7월 투자 결산
     #   ⛔ 주간 결산 (9.6-9.12) · 운동 & 독서 결산 (2/48) · 260708 누구에게나…
     # `title_none` 은 남긴다 — "8월 2주차 투자 결산" 같은 조합이 오면
     # 필수어만으론 못 막는다(관측된 적 없는 백스톱이고, 오면 `--check` 가
     # 보여 준다). 카테고리 축으로는 못 가른다: 월별 결산은 `2026년 투자`
     # 인데 그 카테고리엔 결산이 아닌 글도 함께 있다.
     "title_any": ("투자 결산",), "title_none": ("주차", "주간", "주별")},
    # 사용자 2026-09-13 추가(표시명 사용자 확정). 채널 제목은 `--check` 실측.
    # ⚠️ 여기서 박아도 되는 이유 — blogId 가 **사용자가 준 URL 그대로**라
    # 정체성이 출처로 확정된다(`hempty` 때는 내가 두 후보 중 골랐고 그래서
    # 확인이 필요했다, #362). 박는 값은 정체성 주장이 아니라 **드리프트
    # 기준선**이다: 이 blogId 가 다른 곳을 가리키기 시작하면 기계가 잡는다.
    # 필터 없음 — 사용자가 요청하지 않았다. 실측 50건: 생각들 35(시장정리) ·
    # 투자복기·마인드 1 · 운동 6 · 스타일 4 · 열심히살기 4 = 주식 무관 14건.
    # 보고만 하고 붙이지 않는다(사용자 결정 사항).
    {"id": "chcmg2022", "title": "너쟁이", "categories": None,
     "channel": "성실히 나아가는 작은 발걸음"},
    # ⚠️⚠️ 2026-09-13: 이 줄을 한 번 **잘못 지웠다가 되살렸다**(실수 #362).
    # `--check hempty` 가 채널 제목 "테니스 슈즈" 를 돌려주자 사용자가 말한
    # "카가" 와 달라 '다른 사람의 블로그' 로 단정하고 뺐는데, 사용자가 화면을
    # 캡처해 반증했다 — **"테니스 슈즈" 는 블로그 제목이고 "카가" 는 필명**
    # 이다(프로필 `🧡 카가 / hempty`, 주식 관련 글). 그리고 내가 "아직 안
    # 쟀다" 며 남겨 둔 후보 `hempt` 는 실측에서 RSS 200 이지만 `<item>` 이
    # 없다 = 존재하지 않는다. 즉 **처음 고른 href 가 맞았다**.
    # 교훈: 사람이 부르는 이름과 원천이 싣는 제목은 **다른 축**이라 그 둘의
    # 불일치만으로 정체성을 판정할 수 없다(#165 재지 않은 것을 단정하지 말 것).
    # `channel` = 실측한 원천 채널 제목(대조 기준) · `title` = 화면 표시명.
    {"id": "hempty", "title": "카가", "categories": None,
     "channel": "테니스 슈즈",
     # 사용자 2026-09-13: "결산글만 올라오게". 실측 제목: "2026년 06월 결산"
     # · "2026년 07월 결산" · "2026년 08월 결산"(카테고리는 '일상'이라
     # categories 로는 못 가른다 — 그래서 제목 축이 필요하다).
     "title_any": ("결산",)},
    # 사용자 2026-11-12: "https://blog.naver.com/kk_kontemp 구독" — blogId 는 사용자가 준
    # 주소 그대로라 정체성은 출처로 확정이다(#362). 화면 표시명·채널 제목은 이 환경에서
    # 네이버에 닿지 못해 **재지 못했다**(#165) — 표시명은 blogId 로 두고, `channel` 은
    # 비워 둔다(재지 않은 값을 드리프트 기준선으로 박지 않는다). VM 의 `--check kk_kontemp`
    # 가 채널 제목을 찍는다 — 사용자가 원하는 표시명이 있으면 그때 바꾼다. 필터 없음(전체 글).
    {"id": "kk_kontemp", "title": "kk_kontemp", "categories": None},
    # 사용자 2026-12-07: "https://m.blog.naver.com/PostList.naver?blogId=jiniand1004, 블로그에 추가,
    # 제목은 10년재무재표" — blogId 는 사용자가 준 주소 그대로(#362), 표시명은 사용자 지정 원문 그대로.
    # 채널 제목은 이 환경에서 못 재 비워 둔다(#165 — VM `--check jiniand1004` 가 찍는다). 필터 없음.
    {"id": "jiniand1004", "title": "10년재무재표", "categories": None},
)
# 제거: pillion21("알바트로스의 파생 이야기") — 이웃공개 블로그라 RSS 미노출 +
# 본문 자동추출 불가(로그인 벽). 자동수집 효과 없어 제외(사용자 2026-06-21).
# 제거: beatthemkt("변화하는 기업을 찾아서") — 사용자 2026-08-19 요청으로
# 자동수집 중단(앞으로 새 글 push/아카이브 안 함). 기존 아카이브 글은 그대로
# 유지(blog.html 에서 개별 🗑️ 로 삭제 가능) — 수집만 멈추고 과거 기록은
# 보존. 재개하려면 이 항목을 _BLOGS 로 되돌리면 됨(state 의 init 플래그가
# 남아 있어 재개 시 옛 글 폭주 없이 새 글부터 수집).
_HOME = os.path.expanduser("~")
_STATE = os.path.join(_HOME, ".tradingagents", "blog_watch_state.json")
_ARCHIVE_DIR = os.path.join(_HOME, ".tradingagents", "blog_archive")
# ⚠️ seen 은 전 블로그 공용 리스트 — 캡이 작으면 새 블로그 초기화(수십 GUID
# 일괄 유입)가 옛 GUID 를 밀어내 뜸한 블로그의 옛 글이 '신규'로 재푸시됨
# (2026-07-08 의교창 6/18 글 재푸시 — usforall 초기화가 트리거). 600→5000.
_MAX_SEEN = 5000
# 날짜가드(실수 9): pubDate 가 이 일수보다 오래된 글은 push 없이 seen 만
# 처리 — 캡 축출/RSS 재등장에도 옛 글 재푸시 원천 차단.
_MAX_AGE_DAYS = 14
_MAX_NEW_PER_RUN = 5     # 블로그당


def category_label(categories) -> str:
    """`/blog` 목록에 붙는 카테고리 꼬리표 — `categories` 계약 셋을 전부 받는다.

    ⚠️ 2026-09-13 발각: `telegram_bot._blog_list_text` 가 `'/'.join(cat)` 만
    써서 **str 이면 글자를 쪼갰다** — `intelligent_tiger` 의
    `"국내증시 시황정리"` 가 화면에 `국/내/증/시/ /시/황/정/리 카테고리만`
    으로 떴다. 계약은 `None | str | tuple[str,...]` 인데(회귀가 그렇게
    못박아 뒀다) 렌더는 tuple 만 상정한 것이다(#34 한 자리가 두 형을
    대표하면 한쪽은 반드시 거짓말).

    ⚠️ 판정을 `telegram_bot` 안에 두면 `telegram` 미설치 환경에서 회귀가
    통째로 스킵된다 — 순수 함수로 여기 둬서 어디서나 값으로 잰다(#176).
    """
    if categories is None:
        return ""
    names = (categories,) if isinstance(categories, str) else tuple(categories)
    return " · " + "/".join(names) + " 카테고리만"


def title_gate(title: str, blog: dict) -> tuple[bool, str]:
    """제목 축 필터 — (통과?, 사유). 카테고리 축과 **AND** 로 걸린다.

    왜 축이 둘인가(사용자 2026-09-13): 카가(`hempty`)의 결산 글은 카테고리가
    '일상' 이라 `categories` 로는 못 가른다 — 같은 카테고리 안에서 제목으로만
    갈리는 요구가 실재한다("결산글만 올라오게").

    계약(둘 다 선택 키, 없으면 그 축은 통과):
      · `title_any`  — 이 중 **하나라도** 제목에 있어야 통과
      · `title_none` — 이 중 **하나라도** 있으면 제외(간동의 주별결산)

    ⚠️ 사유를 같이 돌려준다 — 값만 주면 화면·진단이 "왜 안 올라왔나"에 답할
    수 없다(#123·#129·#189·#228 계열). 공백은 지우고 본다(원천 제목은
    `26년 8월 투자 결산` 처럼 띄어쓰기가 일정하지 않다).
    """
    t = (title or "").replace(" ", "")
    none_ = tuple(blog.get("title_none") or ())
    for w in none_:
        if w.replace(" ", "") in t:
            return False, f"제외어 {w!r}"
    any_ = tuple(blog.get("title_any") or ())
    if any_ and not any(w.replace(" ", "") in t for w in any_):
        return False, f"필수어 {'/'.join(any_)} 없음"
    return True, ""


def title_label(blog: dict) -> str:
    """`/blog` 목록 꼬리표의 제목 축 — 화면이 필터를 말해야 한다(#43)."""
    any_ = tuple(blog.get("title_any") or ())
    none_ = tuple(blog.get("title_none") or ())
    if not any_ and not none_:
        return ""
    bits = []
    if any_:
        bits.append("제목 " + "/".join(any_))
    if none_:
        bits.append("제외 " + "/".join(none_))
    return " · " + " · ".join(bits)


def rss_health(state: dict, blogs=None, *, now: float | None = None) -> list[dict]:
    """블로그별 RSS 도달 이력 → [{id, title, ok_at, days, never}] (순수).

    ⚠️ 왜 필요한가(독립 리뷰 2026-09-13): blogId 가 틀리면 `_process_blog` 가
    `-1` 을 돌려주고 **journald 경고 한 줄**이 전부다. `run()` 의
    `feed_health.mark("blog")` 는 **다른 블로그가 성공하면** 그대로 찍히고,
    blog.html 은 아카이브에서 만들어지므로 그 블로그는 그냥 '새 글이 없는'
    것처럼 보인다 — **조용한 것과 죽은 것을 구별하는 surface 가 없었다**
    (#52·#43·#82). 2026-09-13 `hempty` 처럼 확인 못 한 채 등록하는 일이
    실제로 있으므로 그 침묵은 그날 바로 문제가 된다.

    판정을 `check`/`run` 안에 두면 값으로 못 잰다 — 순수 함수로 뺀다(#176).
    """
    now = time.time() if now is None else now
    seen = dict((state or {}).get("rss") or {})
    out = []
    for b in (blogs if blogs is not None else _BLOGS):
        at = seen.get(b["id"], {}).get("ok_at")
        out.append({"id": b["id"], "title": b.get("title") or b["id"],
                    "ok_at": at, "never": at is None,
                    "days": None if at is None else max(0.0, (now - at) / 86400)})
    return out


def _now_kst() -> datetime:
    return datetime.now(_KST)


# ── state (본 GUID) ───────────────────────────────────────────────────────
def _load_state() -> dict:
    try:
        with open(_STATE, encoding="utf-8") as f:
            d = json.load(f)
        d.setdefault("seen", [])
        d.setdefault("init", {})          # per-blog 초기화 {blog_id: True}
        # 옛 단일 블로그 bool 'initialized' → beatthemkt per-blog init 으로 승계
        # (마이그레이션: 기존 VM state 는 초기화 끝난 beatthemkt 만 가짐).
        if d.get("initialized") and not d["init"].get("beatthemkt"):
            d["init"]["beatthemkt"] = True
        return d
    except Exception:
        return {"seen": [], "init": {}}


def _save_state(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_STATE), exist_ok=True)
        state["seen"] = list(state.get("seen", []))[-_MAX_SEEN:]
        with open(_STATE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
    except Exception as exc:
        log.warning("blog_watch: state save failed: %s", exc)


# ── RSS fetch + parse ─────────────────────────────────────────────────────
def _fetch_rss(blog_id: str) -> str | None:
    import httpx
    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
        "Referer": f"https://m.blog.naver.com/{blog_id}",
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    }
    for url in (f"https://rss.blog.naver.com/{blog_id}.xml",
                f"https://rss.blog.naver.com/{blog_id}"):
        try:
            r = httpx.get(url, headers=headers, timeout=20, follow_redirects=True)
            if r.status_code == 200 and "<item" in r.text:
                return r.text
            log.warning("blog_watch[%s]: RSS %s → %d", blog_id, url, r.status_code)
        except Exception as exc:
            log.warning("blog_watch[%s]: RSS fetch %s failed: %s", blog_id, url, exc)
    return None


def _parse_channel_title(xml: str) -> str:
    """RSS 채널 수준 <title>(첫 <item> 이전) = 블로그 표시명. 실패 시 ''."""
    head = xml.split("<item", 1)[0]
    m = re.search(r"<title[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>",
                  head, re.DOTALL)
    return _html.unescape(m.group(1).strip()) if m else ""


def _parse_items(xml: str) -> list[dict]:
    out: list[dict] = []

    def _tag(block: str, t: str) -> str:
        m = re.search(rf"<{t}[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{t}>",
                      block, re.DOTALL)
        return m.group(1).strip() if m else ""

    for block in re.findall(r"<item>(.*?)</item>", xml, re.DOTALL):
        title = _html.unescape(_tag(block, "title"))
        link = _tag(block, "link")
        guid = _tag(block, "guid") or link
        pub = _tag(block, "pubDate")
        category = _html.unescape(_tag(block, "category"))
        desc = _html.unescape(re.sub(r"<[^>]+>", " ", _tag(block, "description")))
        desc = re.sub(r"\s+", " ", desc).strip()[:4000]
        if title and link:
            out.append({"title": title, "link": link, "guid": guid,
                        "pubDate": pub, "desc": desc, "category": category})
    return out


def _fetch_post_text(link: str) -> str | None:
    """원문 페이지(m.blog.naver.com)에서 본문 전문 추출 (₩0, 글당 1 fetch).

    RSS description 은 네이버가 자른 발췌(끝 '...')라 글이 중간에 끊김
    (사용자 2026-06-11). 모바일 페이지의 se-main-container(스마트에디터 ONE,
    폴백 postViewArea=구에디터)를 div depth 카운터로 정확히 잘라 태그 strip.
    실패 시 None → RSS 발췌 유지 (graceful)."""
    try:
        import httpx
        m = re.search(r"blog\.naver\.com/([^/?#]+)/(\d+)", link or "")
        if not m:
            return None
        url = f"https://m.blog.naver.com/{m.group(1)}/{m.group(2)}"
        headers = {
            "User-Agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                           "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
            "Referer": f"https://m.blog.naver.com/{m.group(1)}",
        }
        r = httpx.get(url, headers=headers, timeout=20, follow_redirects=True)
        if r.status_code != 200 or not r.text:
            return None
        html = r.text
        start = None
        for marker in ('class="se-main-container"', 'id="postViewArea"',
                       'class="post_ct"'):
            i = html.find(marker)
            if i >= 0:
                start = html.rfind("<div", 0, i)
                break
        if start is None or start < 0:
            return None
        # div depth 카운터 — 시작 div 의 짝이 닫힐 때까지 (regex 중첩 한계 회피)
        depth = 0
        pos = start
        end = None
        for tag in re.finditer(r"<div\b|</div>", html[start:start + 400_000]):
            if tag.group(0) == "<div":
                depth += 1
            else:
                depth -= 1
                if depth == 0:
                    end = start + tag.end()
                    break
        if end is None:
            return None
        body = html[start:end]
        body = re.sub(r"<(script|style)\b.*?</\1>", " ", body,
                      flags=re.DOTALL | re.IGNORECASE)
        # 블록 경계(문단 </p>·줄바꿈 <br>·헤딩·리스트·컴포넌트 </div>)를 줄바꿈으로
        # 보존한 뒤 잔여 태그만 공백 strip — 전부 공백으로 치환하면 문단이 한
        # 덩어리로 뭉쳐 가독성↓ (사용자 2026-06-16 '문맥단위로 띄어쓰기'). 스마트
        # 에디터 ONE 은 문단=<p class=se-text-paragraph>·컴포넌트=<div class=
        # se-component> 라, 그 닫힘을 줄바꿈으로 만들면 렌더가 문단 간격을 준다.
        body = re.sub(r"(?i)</p\s*>|<br\s*/?>|</h[1-6]\s*>|</li\s*>|</div\s*>",
                      "\n", body)
        text = _html.unescape(re.sub(r"<[^>]+>", " ", body))
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r" *\n *", "\n", text)            # 줄 양끝 공백 제거(개행 보존)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()  # 과도한 빈 줄만 정리
        return text[:15000] if len(text) >= 200 else None
    except Exception as exc:
        log.warning("blog_watch: full text fetch failed (%s): %s", link, exc)
        return None


def _backfill_full(max_n: int = 3) -> int:
    """기존 아카이브의 잘린 발췌(desc<1500자, 전문 미시도)를 원문 전문으로
    교체 — 사이클(30분)당 max_n 건 점진 백필. 실패 3회 캡."""
    done = 0
    try:
        if not os.path.isdir(_ARCHIVE_DIR):
            return 0
        for day in sorted(os.listdir(_ARCHIVE_DIR), reverse=True):
            day_dir = os.path.join(_ARCHIVE_DIR, day)
            if not os.path.isdir(day_dir):
                continue
            for fn in sorted(os.listdir(day_dir), reverse=True):
                if done >= max_n:
                    return done
                if not fn.endswith(".json"):
                    continue
                path = os.path.join(day_dir, fn)
                try:
                    with open(path, encoding="utf-8") as f:
                        rec = json.load(f)
                    if rec.get("full") or int(rec.get("full_try", 0)) >= 3:
                        continue
                    if len(rec.get("desc") or "") >= 1500:
                        continue
                    text = _fetch_post_text(rec.get("link") or "")
                    if text:
                        rec["desc"] = text
                        rec["full"] = True
                    else:
                        rec["full_try"] = int(rec.get("full_try", 0)) + 1
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(rec, f, ensure_ascii=False)
                    done += 1
                except Exception as exc:
                    log.warning("blog_watch: backfill %s failed: %s", fn, exc)
    except Exception as exc:
        log.warning("blog_watch: backfill scan failed: %s", exc)
    return done



# ── 아카이브 + 대시보드 ───────────────────────────────────────────────────
def _save_archive(item: dict) -> None:
    """Ingest 저장 — 봇이 나중에 참조 가능하도록 새 글 raw 를 JSON 보관.
    대시보드 surface 는 사용자 정책(2026-05-31)으로 없음 (채널 자동 포워드
    처럼만 다룸). 검색/분석 재료용 적층."""
    try:
        now = _now_kst()
        date_iso = now.date().isoformat()
        day_dir = os.path.join(_ARCHIVE_DIR, date_iso)
        os.makedirs(day_dir, exist_ok=True)
        import hashlib
        h = hashlib.sha256((item.get("guid") or "").encode()).hexdigest()[:10]
        path = os.path.join(day_dir, f"{now:%H%M%S}_{h}.json")
        rec = {"ts": now.isoformat(timespec="seconds"), "date": date_iso,
               "title": item["title"], "link": item["link"],
               "guid": item["guid"], "pubDate": item.get("pubDate", ""),
               "blog_id": item.get("blog_id", ""),
               "blog_title": item.get("blog_title", ""),
               "desc": item.get("desc", "")[:15000],
               "full": bool(item.get("full"))}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)
    except Exception as exc:
        log.warning("blog_watch: archive(ingest) write failed: %s", exc)


# ── Telegram push ─────────────────────────────────────────────────────────
def _push(item: dict) -> bool:
    """텔레그램 = 글 제목 한 줄만(제목에 원문 링크 임베드) — 사용자 2026-06-11.
    요약 없음 → LLM 0, 비용 ₩0."""
    title = _html.escape(item["title"])
    link = _html.escape(item["link"])
    blog = _html.escape(item.get("blog_title") or item.get("blog_id") or "")
    body = f'📝 <a href="{link}">{title}</a>'
    if blog:
        body += f'\n<i>— {blog}</i>'   # 멀티 블로그 — 출처 표시
    try:
        from bot.daily_kr_flow import push_telegram
        return push_telegram(body)
    except Exception as exc:
        log.warning("blog_watch: push failed: %s", exc)
        return False


def _process_blog(blog: dict, state: dict, seen: set,
                  new_texts: list | None = None) -> int:
    """한 블로그 처리 → push 건수. RSS 미수신 시 -1(실패 신호).
    new_texts 주어지면 새 글 본문을 {text,source} 로 누적(관계후보 자동발굴용)."""
    bid = blog["id"]
    xml = _fetch_rss(bid)
    if not xml:
        log.warning("blog_watch[%s]: RSS 미수신 — skip (VM 네이버 접근 확인)", bid)
        return -1
    # ⚠️ 도달 도장은 **블로그별**이다 — `feed_health.mark("blog")` 는 하나만
    # 성공해도 찍히므로 죽은 blogId 를 가린다(독립 리뷰 2026-09-13 · #45).
    state.setdefault("rss", {})[bid] = {"ok_at": time.time()}
    items = _parse_items(xml)
    if not items:
        log.warning("blog_watch[%s]: RSS 파싱 0건 — skip", bid)
        return 0
    # 표시명: 설정 title(사용자 지정) 우선 → RSS 채널 title → blog id
    ch_title = blog.get("title") or _parse_channel_title(xml) or bid
    for it in items:
        it["blog_id"] = bid
        it["blog_title"] = ch_title

    # 첫 run(이 블로그): 기존 글 seen 처리만(폭주 방지), push 안 함.
    if not state["init"].get(bid):
        for it in items:
            if it["guid"] not in seen:
                seen.add(it["guid"])
                state["seen"].append(it["guid"])
        state["init"][bid] = True
        log.info("blog_watch[%s/%s]: 초기화 — 기존 %d개 글 seen 처리 (push 생략)",
                 bid, ch_title, len(items))
        return 0

    # 새 글 = seen 에 없는 것. RSS 최신순이라 뒤집어 오래된 것부터 push.
    new_items = list(reversed([it for it in items if it["guid"] not in seen]))
    if not new_items:
        log.info("blog_watch[%s]: 새 글 없음", bid)
        return 0

    # 카테고리 필터(per-blog). categories=None → 전체 글(teasky0221). 비대상
    # 새 글도 seen 처리(재검사 방지). category 가 전혀 없으면 전부 허용(놓침 방지).
    cats = blog.get("categories")
    feed_has_cat = any(it.get("category") for it in items)
    allowed: list[dict] = []
    skipped_title = 0
    for it in new_items:
        cat = (it.get("category") or "").strip()
        ok = (cats is None) or (not feed_has_cat) or cat.startswith(cats)
        # 제목 축은 카테고리 축과 **AND** — 한쪽만 통과하면 안 올린다.
        t_ok, t_why = title_gate(it.get("title") or "", blog)
        if ok and not t_ok:
            skipped_title += 1
            log.info("blog_watch[%s]: 제목 필터 제외(%s) — %.60s",
                     bid, t_why, it.get("title") or "")
        if ok and t_ok:
            allowed.append(it)
        else:
            seen.add(it["guid"])
            state["seen"].append(it["guid"])
    if cats and not feed_has_cat:
        log.warning("blog_watch[%s]: RSS 에 category 없음 — 전체 허용(형식 확인)", bid)
    # ⚠️ 두 축을 한 수에 섞지 말 것 — 옛 판은 `len(new_items) - len(allowed)`
    # 였는데 제목 축이 생기면서 그 차이에 제목 제외분까지 들어가, 로그가
    # '카테고리외' 라고 **틀린 라벨**을 달게 된다(#292·#45 소계는 각자 세라).
    skipped_cat = len(new_items) - len(allowed) - skipped_title
    allowed = allowed[:_MAX_NEW_PER_RUN]

    # 날짜가드 — pubDate 파싱 가능하고 _MAX_AGE_DAYS 초과면 push 제외
    # (seen 처리만). 파싱 불가면 허용(놓침 방지).
    fresh: list[dict] = []
    for it in allowed:
        pub_dt = None
        try:
            from email.utils import parsedate_to_datetime
            pub_dt = parsedate_to_datetime(it.get("pubDate") or "")
        except Exception:
            pub_dt = None
        if pub_dt is not None and (
                _now_kst() - pub_dt.astimezone(_KST)
                > timedelta(days=_MAX_AGE_DAYS)):
            seen.add(it["guid"])
            state["seen"].append(it["guid"])
            log.info("blog_watch[%s]: 날짜가드 — %s (%s) 옛 글 push 생략",
                     bid, it.get("title", "")[:30], it.get("pubDate", ""))
            continue
        fresh.append(it)
    allowed = fresh

    pushed = 0
    for it in allowed:
        # 원문 전문 fetch — RSS 발췌는 잘려 옴. 실패 시 RSS 발췌 유지.
        full_text = _fetch_post_text(it.get("link") or "")
        if full_text:
            it["desc"] = full_text
            it["full"] = True
        _save_archive(it)
        if _push(it):
            pushed += 1
        # 관계후보 자동발굴 재료 누적(본문 = 전문 우선) — run() 후 일괄 추출.
        if new_texts is not None:
            txt = (it.get("desc") or "").strip()
            if txt:
                new_texts.append(
                    {"text": txt, "source": f"blog:{it.get('blog_title') or bid}"})
        seen.add(it["guid"])
        state["seen"].append(it["guid"])
    log.info("blog_watch[%s]: 새 글 %d개 수집, %d push,"
             " 카테고리외 %d · 제목외 %d 제외",
             bid, len(allowed), pushed, skipped_cat, skipped_title)
    return pushed


def run() -> int:
    state = _load_state()
    seen = set(state.get("seen", []))
    fetched_any = False
    new_texts: list[dict] = []          # 새 글 본문 — 관계후보 자동발굴 재료
    for blog in _BLOGS:
        r = _process_blog(blog, state, seen, new_texts)
        if r >= 0:
            fetched_any = True
    # ⚠️ 도달한 적 없는 blogId 는 **이름을 대서** 경고한다 — 숫자만 세면
    # 운영자가 짐작한다(#82). 등록 직후 첫 run 전에는 당연히 없으므로,
    # '한 번도 없음' 과 '며칠째 없음' 을 갈라 말한다(#52 조용한 것과 죽은 것).
    _bad = [h for h in rss_health(state) if h["never"] or (h["days"] or 0) >= 2]
    if _bad:
        log.warning("blog_watch: RSS 도달 이력 없음/지연 — %s", ", ".join(
            f"{h['id']}({h['title']}, "
            + ("한 번도 없음" if h["never"] else f"{h['days']:.1f}일 전")
            + ")" for h in _bad))
    _save_state(state)
    if not fetched_any:
        return 1            # 전 블로그 RSS 실패 — 타이머에 실패 신호
    # RSS 를 읽는 데 성공 = 수집기 생존(새 글 0건인 날에도 화면이 말하게).
    try:
        from bot import feed_health as _fh
        _fh.mark("blog")
    except Exception:
        pass

    # 레퍼런스북 관계후보 자동발굴(kg-gen 패턴) — 새 글 본문에서 (회사)-(관계)-
    # (대상) 후보 추출 → 승인 큐 CSV 적재 + 채널 알림. 킬스위치·Gemini 키부재·
    # 실패 전부 graceful(블로그 수집 본류엔 영향 0). 새 글 없으면 no-op.
    if new_texts:
        try:
            from trade import kg_candidates
            got = kg_candidates.run_blog_extraction(new_texts)
            if got:
                log.info("blog_watch: 관계후보 %d건 발굴(승인 큐)", len(got))
        except Exception as exc:
            log.warning("blog_watch: kg_candidates extraction failed: %s", exc)

    # 기존 잘린 글 점진 백필(전 블로그 공통 아카이브, 사이클당 3건) — 새 글 없어도.
    try:
        bf = _backfill_full(max_n=3)
        if bf:
            log.info("blog_watch: 전문 백필 %d건", bf)
    except Exception as exc:
        log.warning("blog_watch: backfill failed: %s", exc)
    # 대시보드 갱신 — blog.html (레딧 워처 패턴 mirror) + valuechain.html(kg 엣지)
    try:
        from bot.dashboard import regenerate_blog_index, regenerate_valuechain_index
        regenerate_blog_index()
        regenerate_valuechain_index()
    except Exception as exc:
        log.warning("blog_watch: dashboard regen failed: %s", exc)
    return 0


def _check_banner() -> str:
    """`--check` 시작 줄 — **어느 코드가 돌았는지** 출력이 스스로 말한다(#21).

    ⚠️ 왜 필요한가(2026-09-13 실측): 판별어를 `결산` → `투자 결산` 으로 좁혀
    배포했는데 사용자가 돌린 `--check ggbbvv` 출력이 **옛 라벨·옛 통과 수**
    였다. VM auto-update 가 아직 안 돌았던 것인데, **출력만 봐선 나도
    사용자도 그걸 알 수 없어** 고친 것이 안 먹은 것처럼 보였다(#11 배포완료
    ≠ 화면에 보임 · #359 사용자가 같은 걸 두 번 묻게 만든 그 사각).
    배포 시각이 아니라 **이 파일의 소스 지문**을 찍는다 — 그래야 체크아웃이
    낡았는지 값으로 갈린다(손으로 올리는 버전은 여섯 번 졌다, #119).

    ⚠️ **못 보는 축**(#274): 지문은 **이 파일 하나**를 잰다. `--check` 가
    읽는 것이 전부 여기 살아서 오늘은 완전하지만, 판정을 순수 모듈로 빼는
    순간(#176 이 상습적으로 그렇게 한다) 배너는 출력을 만든 코드를 안 덮는
    지문을 계속 찍는다 — 그건 침묵보다 나쁜 과대 주장이다. 회귀가 "다른
    `bot.*` 를 import 하지 않는다" 로 그 전제를 못박는다.
    """
    import hashlib
    import pathlib
    try:
        sig = hashlib.sha1(
            pathlib.Path(__file__).read_bytes()).hexdigest()[:10]
    except Exception as exc:                                   # noqa: BLE001
        # 못 구하면 **모른다고 말한다** — 조용히 비우면 낡은 체크아웃이
        # 신선한 것과 구별되지 않는다(#54·#43).
        sig = f"지문불가({type(exc).__name__})"
    return f"# blog_watch --check · 코드 지문 {sig} · 등록 {len(_BLOGS)}개"


def check(blog_id: str) -> int:
    """`python -m bot.blog_watch --check <blogId>` — 한 블로그의 수집 가능
    여부를 **갈래로** 말한다(0=정상, 1=문제).

    ⚠️ 왜 제품에 있나(사용자 2026-08-26): 블로그를 추가할 때마다 "이거
    수집되나?"를 손으로 명령을 조립해 물어봤고, 실제로 **틀린 명령**을
    건넸다 — `_fetch_rss` 는 파싱 결과가 아니라 **원문 XML 문자열**을
    돌려주는데 `r[0]`/`len(r[1])` 로 읽어 `채널: <  · 항목: 1` 이라는
    무의미한 출력이 나왔다(문자열의 첫 글자와 두 번째 글자 길이다).
    반복 진단은 손으로 만들지 말고 제품에 심는다(Automation-first).

    그리고 '안 된다'를 한 단어로 말하지 않는다(#82) — 도달 실패 / 항목 없음
    (이웃공개 등) / 파싱 실패를 **갈라서** 말한다.
    """
    known = {b["id"]: b for b in _BLOGS}
    reg = known.get(blog_id)
    print(f"■ {blog_id} — 레지스트리: "
          + (f"등록됨(표시명 '{reg['title']}', "
             + ("전체 글" if reg["categories"] is None
                else f"카테고리 {reg['categories']}") + ")"
             if reg else "미등록 ⚠️ (_BLOGS 에 없어 자동수집 안 함)"))
    try:
        xml = _fetch_rss(blog_id)
    except ImportError as exc:
        # ⚠️ 의존성 부재는 **도달 실패가 아니다** — 원시 트레이스백을 던지면
        # 운영자가 blogId·차단을 의심하러 간다(#82 갈래는 이름으로 · #12
        # silent/raw 실패 금지). `--check` 는 진단이므로 갈래를 말하고 끝낸다.
        print(f"  ❌ 진단 불가 — 이 인터프리터에 의존성이 없다({exc}). "
              "봇이 도는 venv 로 돌릴 것(#132 진단은 제품과 같은 인터프리터로).")
        return 1
    if not xml:
        print("  ❌ RSS 도달 실패 — 404/차단이거나 <item> 이 없다"
              " (이웃공개 블로그면 RSS 자체가 안 나온다)")
        return 1
    print(f"  ✅ RSS 응답 {len(xml):,}자")
    title = _parse_channel_title(xml)
    items = _parse_items(xml)
    print(f"  채널 제목: {title or '(파싱 실패)'}")
    # ⚠️ **도달성은 정체성이 아니다**(#361a) — 그러나 **표시명과 채널 제목은
    # 다른 축이다**(#362). 2026-09-13 에 이 자리를 두 번 틀렸다:
    #   1차: 채널 제목을 찍기만 하고 아무것도 대조 안 함 → 틀린 blogId 가 rc=0
    #   2차: 등록 **표시명**과 대조 → `hempty`(표시명 "카가" · 채널 "테니스
    #        슈즈")가 ❌ 로 찍혔다. 필명과 블로그 제목이 다른 건 정상이고,
    #        그 불일치로는 정체성을 판정할 수 없다(#165).
    # 그래서 대조 기준은 **우리가 실측해 등록해 둔 채널 제목**(`channel`)이다:
    #   · `channel` 이 있으면 → 다르면 ❌(blogId 가 다른 곳을 가리키기 시작함)
    #   · 없으면 → ✅ 도 ❌ 도 아닌 **판정 불가**(#54). 사람이 한 번 눈으로
    #     확인해 `channel=` 을 박아 넣어야 다음부터 기계가 잡는다(#119).
    # 판정 불가를 조용히 통과시키면 1차 실수가 그대로 재발하므로 **눈에 띄는
    # 줄**로 말한다(#43 침묵이 최악).
    #
    # ⚠️ 여기서 **바로 return 하지 않는다** — 끊으면 아래 카테고리 분포·필터
    # 진단이 통째로 사라진다. 이 도구의 계약은 "아는 것을 갈래로 전부 말한다"
    # 이므로(#82·#43) 결함은 **기록하고 계속 간다**. 종료코드로만 실패시킨다.
    bad = 0
    if reg and title:
        known = (reg.get("channel") or "").strip()
        if not known:
            # ⚠️ "이 값을 박아라" 로만 적으면 **틀린 blogId 를 영구히
            # 축복**한다 — #362 가 정확히 그 시나리오다. 확인이 먼저다.
            print(f"  ❓ 이 채널 제목이 맞는지 대조할 기준이 없다 — 위 제목이"
                  f" 의도한 블로그가 맞는지 **먼저 확인**하고, 맞으면 등록에"
                  f" `\"channel\": {title!r}` 을 박을 것"
                  " (그때부터 기계가 blogId 드리프트를 잡는다)")
        elif title.replace(" ", "") != known.replace(" ", ""):
            # ⚠️ f-string 과 `.format()` 을 한 식에 섞지 말 것 — f-string 이
            # 먼저 채운 값에 `{` 가 들어 있으면 뒤이은 `.format()` 이 그걸
            # 필드로 읽어 KeyError 다(원천 제목은 우리가 못 고르는 문자열이다).
            print(f"  ❌ 채널 제목이 실측 등록분과 다르다 — 지금 {title!r} vs"
                  f" 등록 {known!r}. **blogId 가 다른 블로그를 가리키거나"
                  f" 원천이 제목을 바꿨다**"
                  f"(표시명 {reg['title']!r} 과의 차이는 정상)")
            bad = 1
    print(f"  항목: {len(items)}개")
    if not items:
        # 대조 0건은 통과가 아니라 실패다(#54) — 원문 표본을 같이 찍는다(#109).
        print("  ❌ 항목 0개 — 원문 앞부분:")
        print("     " + xml[:400].replace("\n", " "))
        return 1
    for it in items[:5]:
        _c = it.get("category") or "(없음)"
        print(f"   · {it['pubDate'][:16]:16} [{_c[:12]:12}] {it['title'][:40]}")
    # ⚠️ **카테고리 필터를 걸려면 원천이 뭐라고 싣는지 봐야 한다** — 이름을
    # 추측하면 한 건도 안 맞거나(접두어 불일치) 전부 새어 나간다(#12·#25).
    # `categories="접두어"` 는 이 값에 startswith 로 걸린다.
    counts: dict[str, int] = {}
    for it in items:
        counts[(it.get("category") or "(없음)")] = counts.get(
            it.get("category") or "(없음)", 0) + 1
    print("  카테고리 분포 (categories= 에 쓸 접두어):")
    for c, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"   · {n:3d}건  {c}")
    # ── 제목 축 — 어느 제목이 통과/제외인지 **하나씩** 찍는다. 제외어 목록이
    # 잠정이라(간동 주별 제목 미실측) 이 출력이 곧 다음 라운드의 측정이다(#82).
    if reg and (reg.get("title_any") or reg.get("title_none")):
        _shown = items[:10]
        print(f"  제목 필터{title_label(reg)} → 최근 {len(_shown)}건 판정:")
        _pass = 0
        for it in _shown:
            _ok, _why = title_gate(it.get("title") or "", reg)
            _pass += 1 if _ok else 0
            print(f"   {'✅' if _ok else '⛔'} {it['title'][:46]}"
                  + (f"   ({_why})" if not _ok else ""))
        _all = sum(1 for it in items if title_gate(it.get("title") or "", reg)[0])
        print(f"  → 위 {len(_shown)}건 중 {_pass}건 · "
              f"이 RSS 창 전체 {len(items)}건 중 {_all}건 통과")
        if not _all:
            # ⚠️ **rc=1 로 만들지 않는다**(독립 리뷰 2026-09-13). 0건은 갈래가
            # 둘이고 처방이 정반대다(#82): 필터가 원천 제목과 안 맞거나(우리가
            # 고칠 것), 그 유형 글이 이 창에 없을 뿐이거나(고칠 게 없다 —
            # 간동의 월 1회 결산은 50건 창에서 정상적으로 밀려난다).
            # 우리가 못 가르는 것을 ❌ 로 내면 매일 못 고칠 ❌ 가 되어 진짜
            # ❌ 를 가린다(#260·#25). 사실만 적고 판정은 사람에게 남긴다.
            print("  ⚠️ 이 창에선 한 건도 안 통과 — 필터가 원천 제목과 안 맞거나"
                  " 그 유형 글이 최근에 없다(위 목록으로 가를 것)")
    cats = (reg or {}).get("categories")
    if cats is not None:
        _hit = sum(n for c, n in counts.items() if c.startswith(cats))
        print(f"  현재 필터 categories={cats!r} → {_hit}/{len(items)}건 통과"
              + ("  ⚠️ 0건 — 접두어가 원천 카테고리와 안 맞는다" if not _hit else ""))
    seen = _load_state()
    inited = bool((seen.get("init") or {}).get(blog_id))
    print(f"  초기화: {'완료 — 새 글부터 push' if inited else '미완료 — 다음 run 이 기존 글을 seen 처리(백필 없음)'}")
    return bad


def main(argv: list[str] | None = None) -> int:
    import sys as _sys
    argv = list(_sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--check":
        # ⚠️ 배너는 **두 갈래 모두**에 — 무인자 표도 `_BLOGS` 에서 나오므로
        # 낡은 체크아웃이면 등록 목록부터 옛것이다. 한 갈래에만 달면 그
        # 갈래의 증상만 설명한다(#359 그 사각을 적은 바로 그 커밋에서 또
        # 낼 뻔했다 · #38 한 곳을 고치면 형제를 즉시 grep).
        print(_check_banner())
        if len(argv) < 2:
            # ⚠️ 무인자 = **전 블로그 도달 이력**(읽기 전용·네트워크 0). 옛
            # 판은 사용법만 찍고 끝났는데, 정작 필요한 질문("등록한 blogId 가
            # 실제로 수집되나")에 답하는 surface 가 하나도 없었다(독립 리뷰
            # 2026-09-13 · #52·#43). 개별 진단은 `--check <blogId>`.
            _st = _load_state()
            rows = rss_health(_st)
            print(f"■ 감시 블로그 {len(rows)}개 — RSS 도달 이력"
                  " (마지막 성공 시각 기준 · 네트워크 0)")
            if not (_st.get("rss") or {}):
                # ⚠️ 도장이 **하나도** 없다 = 이 기능 배포 후 아직 run 이 안
                # 돈 것이다. 그걸 전 블로그 실패로 찍으면 늘 뜨는 경보가 되어
                # 아무것도 안 재는 것과 같다(#25·#260). 판정 불가는 실패가
                # 아니다(#54·#165) — rc 도 0.
                print("  ❓ 도달 도장이 하나도 없다 — 이 기능 배포 후 아직"
                      " `blog-watch` 가 안 돈 것이다(30분 타이머).")
                print("     다음 run 뒤에 다시 볼 것. 지금 당장 한 블로그를"
                      " 확인하려면 `--check <blogId>`(RSS 실호출).")
                return 0
            bad = 0
            for h in rows:
                if h["never"]:
                    mark, when, bad = "❌", "한 번도 도달한 적 없음", bad + 1
                elif (h["days"] or 0) >= 2:
                    mark, when, bad = "⚠️", f"{h['days']:.1f}일 전", bad + 1
                else:
                    mark, when = "✅", f"{h['days']:.1f}일 전"
                print(f"  {mark} {h['id']:<20} {h['title']:<16} {when}")
            print("\n  ❌ = blogId 오타이거나 이웃공개(RSS 미노출)일 수 있다 —"
                  " `--check <blogId>` 로 갈래를 본다."
                  if bad else "\n  전 블로그가 최근 도달했다.")
            # ⚠️ 아직 한 번도 안 돈 상태(도장 없음)와 실제 실패는 다르다 —
            # 등록 직후라면 다음 run 이 도장을 찍는다(#165 단정하지 않는다).
            return 1 if bad else 0
        return check(argv[1])
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        from dotenv import load_dotenv
        from pathlib import Path
        load_dotenv(Path.home() / "stock" / ".env")
    except Exception:
        pass
    return run()


if __name__ == "__main__":
    import sys
    sys.exit(main())
