from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from pipeline.collector import hn


def story(id_, **kw):
    base = {"id": id_, "type": "story", "title": f"Story {id_}", "url": f"https://ex.com/{id_}",
            "time": 1_700_000_000, "score": 10, "descendants": 3}
    base.update(kw)
    return base


class TestToArticle:
    def test_story(self):
        a = hn.to_article(story(1))
        assert a.url == "https://ex.com/1"
        assert a.title == "Story 1"
        assert a.published_at == datetime.fromtimestamp(1_700_000_000, tz=UTC)
        assert (a.hn_score, a.hn_comments) == (10, 3)

    def test_ask_hn_without_url_uses_item_page(self):
        a = hn.to_article(story(42, url=None))
        assert a.url == "https://news.ycombinator.com/item?id=42"

    def test_excluded(self):
        assert hn.to_article(None) is None  # 존재하지 않는 ID는 API가 null을 준다
        assert hn.to_article(story(1, type="job")) is None
        assert hn.to_article(story(1, dead=True)) is None
        assert hn.to_article(story(1, deleted=True)) is None
        assert hn.to_article(story(1, title="  ")) is None

    def test_missing_counts_stay_none(self):
        item = story(1)
        del item["score"], item["descendants"]
        a = hn.to_article(item)
        assert a.hn_score is None and a.hn_comments is None


def fake_api(items: dict[int, dict | None], top: list[int], fail: set[int] = frozenset()):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.path)
        if req.url.path.endswith("/topstories.json"):
            return httpx.Response(200, json=top)
        item_id = int(req.url.path.rsplit("/", 1)[1].removesuffix(".json"))
        if item_id in fail:
            return httpx.Response(500)
        return httpx.Response(200, json=items.get(item_id))

    client = httpx.AsyncClient(base_url=hn.API_BASE, transport=httpx.MockTransport(handler))
    return client, calls


async def no_sleep(_: float) -> None:
    """재시도 대기를 건너뛴다."""


def run(client: httpx.AsyncClient, limit: int):
    async def go():
        async with client:
            return await hn.collect(client, limit=limit, sleep=no_sleep)
    return asyncio.run(go())


class TestCollect:
    def test_collects_only_valid_stories_and_isolates_failures(self):
        items = {1: story(1), 2: story(2), 3: story(3, type="job"), 4: None}
        client, calls = fake_api(items, top=[1, 2, 3, 4], fail={2})
        articles = run(client, 10)
        assert [a.url for a in articles] == ["https://ex.com/1"]
        assert calls.count("/v0/item/2.json") == 3  # 500은 재시도한 뒤 그 글만 건너뛴다

    def test_respects_limit(self):
        items = {i: story(i) for i in range(1, 6)}
        client, calls = fake_api(items, top=[1, 2, 3, 4, 5])
        articles = run(client, 2)
        assert [a.title for a in articles] == ["Story 1", "Story 2"]
        assert sum("/item/" in c for c in calls) == 2

    def test_all_items_failing_raises(self):
        client, _ = fake_api({1: story(1), 2: story(2)}, top=[1, 2], fail={1, 2})
        with pytest.raises(hn.HNUnavailable):  # 전부 실패하면 성공으로 기록되지 않게 예외로 올린다
            run(client, 10)

    def test_top_list_failure_raises(self):
        calls = []

        def handler(req):
            calls.append(req.url.path)
            return httpx.Response(503)
        client = httpx.AsyncClient(base_url=hn.API_BASE, transport=httpx.MockTransport(handler))
        try:
            run(client, 10)
        except httpx.HTTPStatusError:
            assert len(calls) == 3  # 재시도를 다 쓴 뒤에 실패한다
            return
        raise AssertionError("ID 목록 조회 실패는 예외로 올라와야 한다")
