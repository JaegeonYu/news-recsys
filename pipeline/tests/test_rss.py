from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from pipeline.collector import rss

FEED = rss.Feed(name="Ex", url="https://ex.com/feed", lang="ko")

RSS2 = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Ex</title><language>en-US</language>
<item><title>First &amp; best</title><link>https://ex.com/1?utm_source=rss</link>
  <description>&lt;p&gt;Hello   &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description>
  <pubDate>Tue, 08 Dec 2026 10:00:00 +0900</pubDate></item>
<item><title>No link</title></item>
<item><title></title><link>https://ex.com/2</link></item>
<item><title>Relative</title><link>/3</link></item>
<item><title>Bad port</title><link>http://ex.com:abc/4</link></item>
<item><title>Old</title><link>HTTPS://ex.com/5</link><pubDate>Mon, 01 Jan 1900 00:00:00 GMT</pubDate></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Ex</title>
<entry><title>Atom post</title><link href="https://ex.com/atom"/>
  <updated>2026-12-01T00:00:00Z</updated><summary>plain</summary></entry>
</feed>"""


def test_parse_rss2():
    a, old = rss.parse_feed(RSS2, FEED)  # 링크 없음·제목 없음·상대 경로·잘못된 포트는 건너뛴다
    assert a.url == "https://ex.com/1"                     # 추적 파라미터 제거
    assert a.title == "First & best"
    assert a.summary == "Hello world"                      # 태그 제거, 공백 정리
    assert a.lang == "en"                                  # 피드의 language가 기본값보다 우선
    assert a.published_at == datetime(2026, 12, 8, 1, 0, tzinfo=UTC)
    # 대문자 스킴도 받고, 1970년 이전 날짜도 오류 없이 변환한다
    assert old.url == "https://ex.com/5"
    assert old.published_at == datetime(1900, 1, 1, tzinfo=UTC)


def test_parse_atom_uses_updated_and_default_lang():
    [a] = rss.parse_feed(ATOM, FEED)
    assert (a.url, a.summary, a.lang) == ("https://ex.com/atom", "plain", "ko")
    assert a.published_at == datetime(2026, 12, 1, tzinfo=UTC)


def test_broken_feed_without_entries_is_error():
    with pytest.raises(ValueError):
        rss.parse_feed(b"<html>not a feed", FEED)


def test_html_to_text_truncates():
    assert rss.html_to_text("<p>" + "a" * 600 + "</p>", limit=10) == "a" * 9 + "…"
    assert rss.html_to_text("<p> </p>") is None
    assert rss.html_to_text(None) is None


def test_bundled_feed_list_is_valid():
    feeds = rss.load_feeds()
    assert feeds and len({f.url for f in feeds}) == len(feeds)
    assert all(f.url.startswith("https://") and f.lang in ("ko", "en") for f in feeds)


async def no_sleep(_: float) -> None:
    """재시도 대기를 건너뛴다."""


def test_collect_isolates_failing_feeds():
    good = rss.Feed("good", "https://good.test/feed")
    down = rss.Feed("down", "https://down.test/feed")
    junk = rss.Feed("junk", "https://junk.test/feed")

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "good.test":
            return httpx.Response(200, content=ATOM)
        if req.url.host == "down.test":
            return httpx.Response(503)
        return httpx.Response(200, content=b"<html>oops")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await rss.collect(client, [good, down, junk], sleep=no_sleep)

    results = {r.feed.name: r for r in asyncio.run(go())}
    assert results["good"].error is None and len(results["good"].articles) == 1
    assert results["down"].error and results["down"].articles == []
    assert results["junk"].error and results["junk"].articles == []
