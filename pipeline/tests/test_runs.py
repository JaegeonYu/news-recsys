"""run_rss·run_hn이 출처별 성공·실패를 sources에 남기는지 (실제 DB, 네트워크는 바꿔 끼움).

run_*는 자기 연결로 커밋하므로 conn 픽스처의 롤백으로 지워지지 않는다. 만든 행은 cleanup이 지운다.
"""
from __future__ import annotations

import asyncio
import os
import uuid

import psycopg
import pytest

from pipeline.collector import __main__ as cli
from pipeline.collector import hn, rss, store
from pipeline.collector.models import Article

pytestmark = pytest.mark.db


@pytest.fixture
def cleanup(conn):
    urls: list[str] = []
    yield urls
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute("DELETE FROM articles WHERE source_id IN (SELECT id FROM sources WHERE url = ANY(%s))", (urls,))
        c.execute("DELETE FROM sources WHERE url = ANY(%s)", (urls,))


def feed_url(tag: str) -> str:
    return f"https://runs.test/{tag}/{uuid.uuid4()}"


def state(conn, url):
    return conn.execute(
        "SELECT consecutive_failures, last_error, last_fetched_at IS NOT NULL FROM sources WHERE url = %s", (url,)
    ).fetchone()


def fake_rss(monkeypatch, feeds: list[rss.Feed], results: dict[str, dict]):
    """feeds.toml 대신 feeds를 쓰고, 네트워크 대신 results(피드 URL → FeedResult 인자)를 돌려준다."""
    monkeypatch.setattr(cli.rss, "load_feeds", lambda: feeds)

    async def collect(client, enabled):
        # 처리 순서는 sources.id가 아니라 feeds에 적은 순서로 고정한다 (테스트가 순서에 기대는 경우가 있다)
        by_url = {f.url: f for f in enabled}
        return [rss.FeedResult(by_url[f.url], **results[f.url]) for f in feeds if f.url in results]

    monkeypatch.setattr(cli.rss, "collect", collect)


def test_run_rss_records_success_and_failures_per_feed(conn, cleanup, monkeypatch):
    ok, down, bad = feed_url("ok"), feed_url("down"), feed_url("bad")
    cleanup += [ok, down, bad]
    article_url = feed_url("article")
    fake_rss(monkeypatch, [rss.Feed("ok", ok), rss.Feed("down", down), rss.Feed("bad", bad)], {
        ok: {"articles": [Article(url=article_url, title="T")]},
        down: {"error": "ConnectError: down"},
        bad: {"articles": [Article(url=feed_url("nul"), title="NUL \x00 문자")]},  # PostgreSQL text에 못 넣는 값
    })

    outcome = asyncio.run(cli.run_rss())

    assert isinstance(outcome[ok], store.SaveResult)
    assert state(conn, ok) == (0, None, True)
    assert state(conn, down) == (1, "ConnectError: down", False)
    failures, error, fetched = state(conn, bad)
    assert (failures, fetched) == (1, False) and error.startswith("저장 실패: DataError")
    assert conn.execute("SELECT count(*) FROM articles WHERE url = %s", (article_url,)).fetchone()[0] == 1

    asyncio.run(cli.run_rss())  # 같은 결과로 한 번 더: 실패는 누적되고, 성공은 0을 유지한다
    assert state(conn, down)[0] == 2 and state(conn, ok)[0] == 0


def test_run_rss_keeps_earlier_feeds_committed_when_db_fails(conn, cleanup, monkeypatch):
    first, second = feed_url("first"), feed_url("second")
    cleanup += [first, second]
    article_url = feed_url("article")
    fake_rss(monkeypatch, [rss.Feed("first", first), rss.Feed("second", second)], {
        first: {"articles": [Article(url=article_url, title="T")]},
        second: {"articles": [Article(url=feed_url("x"), title="X")]},
    })
    real_save = store.save_articles
    second_id = []

    def save(c, source_id, articles):
        if second_id and source_id == second_id[0]:
            raise psycopg.OperationalError("connection lost")
        return real_save(c, source_id, articles)

    monkeypatch.setattr(cli.store, "save_articles", save)
    with psycopg.connect(os.environ["DATABASE_URL"]) as c:
        second_id.append(store.ensure_source(c, "rss", "second", second))

    with pytest.raises(psycopg.OperationalError):  # DB 자체 문제는 그대로 올린다
        asyncio.run(cli.run_rss())
    # 앞 피드는 이미 따로 커밋되어 남아 있다
    assert conn.execute("SELECT count(*) FROM articles WHERE url = %s", (article_url,)).fetchone()[0] == 1
    assert state(conn, first) == (0, None, True)


def test_run_hn_records_failure_and_reraises(conn, cleanup, monkeypatch):
    api = feed_url("hn")
    cleanup.append(api)
    monkeypatch.setattr(cli.hn, "API_BASE", api)

    async def unavailable(client, limit):
        raise hn.HNUnavailable("HN 아이템 3개 조회가 모두 실패했습니다")

    monkeypatch.setattr(cli.hn, "collect", unavailable)
    with pytest.raises(hn.HNUnavailable):
        asyncio.run(cli.run_hn(3))
    failures, error, fetched = state(conn, api)
    assert (failures, fetched) == (1, False) and error.startswith("HNUnavailable: ")
