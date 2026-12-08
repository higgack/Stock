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


# ── 사진 포워드(2026-12-08 --why 실측: 「관심도」 3건 모두 제목 한 줄 + 사진) ──────────
import asyncio
import json


class _Resp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _capture(monkeypatch):
    sent = []
    monkeypatch.setattr(r.urllib.request, "urlopen", lambda req, timeout=0: sent.append(req) or _Resp())
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T")
    monkeypatch.setenv("CHANNEL_CHAT_IDS", "-100")
    return sent


def test_photo_is_sent_with_caption(monkeypatch):
    sent = _capture(monkeypatch)
    assert r._push_to_noah_channel("미국 레딧 관심도는 엔비디아에 집중", photo=b"\xff\xd8JPEG")
    assert len(sent) == 1 and sent[0].full_url.endswith("/sendPhoto")
    body = sent[0].data
    assert b"\xff\xd8JPEG" in body and "미국 레딧 관심도".encode() in body


def test_long_text_goes_after_photo(monkeypatch):
    sent = _capture(monkeypatch)
    r._push_to_noah_channel("가" * 2000, photo=b"IMG")
    assert [q.full_url.rsplit("/", 1)[-1] for q in sent] == ["sendPhoto", "sendMessage"]


def test_photo_failure_still_sends_text(monkeypatch):
    sent = _capture(monkeypatch)
    monkeypatch.setattr(r, "_send_photo", lambda *a: False)
    r._push_to_noah_channel("미국 레딧 관심도", photo=b"IMG")
    assert [q.full_url.rsplit("/", 1)[-1] for q in sent] == ["sendMessage"]


def test_text_only_unchanged(monkeypatch):
    sent = _capture(monkeypatch)
    r._push_to_noah_channel("미국 레딧 게시물 분석\n본문")
    assert [q.full_url.rsplit("/", 1)[-1] for q in sent] == ["sendMessage"]


def test_archive_saves_image_and_page_shows_it(monkeypatch, tmp_path):
    monkeypatch.setattr(r, "_ARCHIVE_DIR", tmp_path / "arc")
    monkeypatch.setattr(r, "_image_dir", lambda: tmp_path / "img")
    r._save_archive(71212, "", "미국 레딧 관심도는 엔비디아에 집중", photo=b"IMG")
    rec = json.loads(next((tmp_path / "arc").rglob("*.json")).read_text(encoding="utf-8"))
    assert rec["image"] == "reddit_insider_img/71212.jpg" and (tmp_path / "img" / "71212.jpg").read_bytes() == b"IMG"
    from bot import dashboard as d
    rec.update({"_filename": "x.json"})
    html, frags = d._render_reddit_insider_page([rec])
    allh = html + "".join(frags.values())
    assert 'src="reddit_insider_img/71212.jpg"' in allh
    rec["image"] = "../../etc/passwd"
    html2, frags2 = d._render_reddit_insider_page([rec])
    assert "passwd" not in html2 + "".join(frags2.values())


def test_download_photo_only_when_photo(monkeypatch):
    from types import SimpleNamespace as N

    class C:
        async def download_media(self, m, file=None):
            return b"IMG"
    assert asyncio.run(r._download_photo(C(), N(photo=object(), id=1))) == b"IMG"
    assert asyncio.run(r._download_photo(C(), N(photo=None, id=2))) is None

    class Bad:
        async def download_media(self, m, file=None):
            raise OSError("x")
    assert asyncio.run(r._download_photo(Bad(), N(photo=object(), id=3))) is None


def test_poll_loop_wires_photo_into_archive_and_push():
    import ast, inspect
    src = inspect.getsource(r._run_async)
    assert "_download_photo(client, m)" in src
    calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("_save_archive", "_push_to_noah_channel")]
    assert calls and all(any(k.arg == "photo" for k in c.keywords) for c in calls)
