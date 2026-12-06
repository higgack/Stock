"""레딧 수집기 `--why` 갈래(사용자 2026-12-06 "레딧게시물 업데이트가 안되는데 텔레그램원천채널에서 업데이트를
중단한거야?") — 수집기는 필터 불일치를 조용히 버려 '원천 중단' 과 '제목 변경' 이 같은 화면이었다."""
from datetime import datetime, timedelta, timezone

from bot import reddit_insider_watch as r

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 7, 5, 0, tzinfo=KST)


def _m(days_ago, text):
    return (NOW - timedelta(days=days_ago), text)


def test_branches():
    hit = "2026년 10월 3일 미국 레딧 게시물 분석 (07:46)\n본문"
    assert r.why_verdict([], NOW)[0] == "no_posts"
    assert r.why_verdict([_m(10, "아무 글"), _m(20, hit)], NOW)[0] == "channel_quiet"
    k, lines = r.why_verdict([_m(0, "오늘의 Reddit 인기글 정리\n…"), _m(65, hit)], NOW)
    assert k == "title_drift" and "Reddit 인기글" in lines[1]
    k, lines = r.why_verdict([_m(0, "내부자 매수 알림"), _m(1, "")], NOW)
    assert k == "series_stopped" and "(사진·첨부)" in lines[1]
    k, lines = r.why_verdict([_m(0, hit), _m(1, "다른 글")], NOW)
    assert k == "ok" and "마지막 일치" in lines[0]


def test_near_word_older_than_latest_hit_is_not_drift():
    """레딧 단어가 든 글이 마지막 일치보다 **앞**이면 제목 변경이 아니다(지금도 일치 글이 온다)."""
    hit = "미국 레딧 게시물 분석 (08:00)"
    assert r.why_verdict([_m(0, hit), _m(2, "레딧 공지")], NOW)[0] == "ok"


def test_old_match_with_active_channel_is_stopped_not_ok():
    """마지막 일치가 14일 전이고 채널은 매일 글을 올리면 '연재 멈춤' 이다(독립 리뷰 2026-12-06)."""
    hit = "미국 레딧 게시물 분석 (08:00)"
    k, lines = r.why_verdict([_m(0, "내부자 매수"), _m(1, "공시"), _m(14, hit)], NOW)
    assert k == "series_stopped" and "14일 전" in lines[1]
    assert r.why_verdict([_m(0, "내부자 매수"), _m(2, hit)], NOW)[0] == "ok"      # 경계 안쪽은 ok


def test_reddit_mentioned_only_in_body_is_not_title_drift():
    """본문에만 Reddit 이 나오는 뉴스는 제목 변경이 아니다 — 필터와 같은 범위(첫 줄)만 본다."""
    hit = "미국 레딧 게시물 분석 (08:00)"
    msgs = [_m(0, "오늘의 미국 증시\n…\nReddit 에서 화제"), _m(1, hit)]
    assert r.why_verdict(msgs, NOW)[0] == "ok"
