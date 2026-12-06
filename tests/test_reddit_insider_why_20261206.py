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


def test_new_series_title_is_accepted():
    """2026-12-07 VM `--why` 실측 — 원천이 제목을 「미국 레딧 관심도」로 바꿨다(10-03 이후 전부 버려졌다)."""
    assert r._matches_filter("미국 레딧 관심도\n…")
    assert r._matches_filter("미국 레딧 관심도는 엔비디아, 앤트로픽, 비트코인 집중\n본문")
    assert r._matches_filter("2026년 10월 3일 미국 레딧 게시물 분석 (07:46)")
    assert not r._matches_filter("본문 중간\n미국 레딧 관심도")                # 첫 줄만 본다
    assert r.why_verdict([_m(0, "미국 레딧 관심도는 엔비디아")], NOW)[0] == "ok"


def test_backfill_selects_unarchived_matches_in_window_oldest_first(tmp_path, monkeypatch):
    cutoff = NOW - timedelta(days=70)
    msgs = [(30, NOW - timedelta(days=1), "미국 레딧 관심도"),
            (20, NOW - timedelta(days=40), "미국 레딧 관심도는 테슬라"),
            (25, NOW - timedelta(days=2), "미국 레딧 언급 종목 뉴스"),           # 연재 제목 아님
            (10, NOW - timedelta(days=80), "미국 레딧 관심도"),                  # 기간 밖
            (15, NOW - timedelta(days=60), "미국 레딧 게시물 분석")]              # 이미 보관
    monkeypatch.setattr(r, "_ARCHIVE_DIR", tmp_path)
    r._save_archive(15, "", "미국 레딧 게시물 분석", when=NOW - timedelta(days=60))
    have = r.archived_ids()
    assert have == {15}
    assert [m[0] for m in r.select_backfill(msgs, cutoff, have)] == [20, 30]
    # 되찾은 글은 **원래 게시 날짜** 폴더에 들어가 화면이 그날에 묶는다
    when = NOW - timedelta(days=40)
    r._save_archive(20, when.isoformat(), "미국 레딧 관심도는 테슬라", when=when)
    assert (tmp_path / when.date().isoformat()).is_dir()
    assert r.archived_ids() == {15, 20}


def test_backfill_names_what_it_skipped():
    """검색 결과 중 넣지 않은 글은 제목 불일치만 첫 줄과 함께 — 이미 보관한 글·기간 밖은 빼고(사용자 "그 30건")."""
    cutoff = NOW - timedelta(days=70)
    msgs = [(40, NOW - timedelta(days=1), "미국 레딧 관심도"),
            (41, NOW - timedelta(days=2), "주간 미국 레딧 TOP10\n본문"),
            (42, NOW - timedelta(days=3), ""),
            (43, NOW - timedelta(days=4), "미국 레딧 게시물 분석"),
            (44, NOW - timedelta(days=90), "오래된 글")]
    out = r.skipped_heads(msgs, cutoff, {43})
    assert len(out) == 2
    assert "#41 「주간 미국 레딧 TOP10」" in out[0] and "(사진·첨부만)" in out[1]
