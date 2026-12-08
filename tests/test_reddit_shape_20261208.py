"""레딧 「관심도」 글이 제목 한 줄로만 왔다(2026-12-08) — --why 가 원본 모양을 잰다."""
from types import SimpleNamespace as N

import bot.reddit_insider_watch as r


class MessageMediaPhoto:
    pass


class MessageEntityTextUrl:
    pass


def test_photo_album_with_short_caption():
    m = N(message="미국 레딧 관심도는 엔비디아에 집중", media=MessageMediaPhoto(), grouped_id=7, entities=[], date=None, id=1)
    sib = N(message="", media=MessageMediaPhoto(), grouped_id=7, entities=[], date=None, id=2)
    out = r.message_shape(m, [m, sib])
    assert "첨부 사진" in out and "앨범 2장" in out and "본문이 첨부에 있다" in out


def test_short_text_only_is_complete():
    out = r.message_shape(N(message="미국 레딧 관심도는 x", media=None, grouped_id=None, entities=[], date=None, id=3))
    assert "첨부 없음" in out and "빠진 것 없음" in out


def test_short_text_with_link():
    out = r.message_shape(N(message="미국 레딧 관심도", media=None, grouped_id=None,
                            entities=[MessageEntityTextUrl()], date=None, id=4))
    assert "링크 1개" in out and "링크 너머" in out


def test_long_text_should_have_been_forwarded():
    out = r.message_shape(N(message="미국 레딧 관심도\n" + "가" * 300, media=None, grouped_id=None, entities=[], date=None, id=5))
    assert "그대로 갔어야 한다" in out
