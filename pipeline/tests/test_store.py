from __future__ import annotations

import uuid

import pytest

from pipeline.collector import store
from pipeline.collector.models import Article
from pipeline.collector.urls import url_hash

pytestmark = pytest.mark.db


def unique_url(tag: str) -> str:
    return f"https://test.example/{tag}/{uuid.uuid4()}"


def count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def test_ensure_source_is_idempotent(conn):
    url = unique_url("src")
    a = store.ensure_source(conn, "hn", "HN", url)
    b = store.ensure_source(conn, "hn", "HN", url)
    assert a == b
    assert count(conn, "select count(*) from sources where url = %s", url) == 1


def test_save_inserts_once_and_updates_scores(conn):
    src = store.ensure_source(conn, "hn", "HN", unique_url("src"))
    url = unique_url("a")

    first = store.save_articles(conn, src, [Article(url=url, title="T", hn_score=5, hn_comments=1)])
    assert (first.inserted, first.updated) == (1, 0)

    second = store.save_articles(conn, src, [Article(url=url, title="T", hn_score=50, hn_comments=9)])
    assert (second.inserted, second.updated) == (0, 1)

    row = conn.execute("select count(*), max(hn_score), max(hn_comments) from articles where url_hash = %s",
                       (url_hash(url),)).fetchone()
    assert row == (1, 50, 9)


def test_missing_score_does_not_erase_existing(conn):
    src = store.ensure_source(conn, "hn", "HN", unique_url("src"))
    url = unique_url("b")
    store.save_articles(conn, src, [Article(url=url, title="T", hn_score=7, hn_comments=2)])
    store.save_articles(conn, src, [Article(url=url, title="T")])
    assert count(conn, "select hn_score from articles where url_hash = %s", url_hash(url)) == 7


def test_mark_fetched(conn):
    src = store.ensure_source(conn, "hn", "HN", unique_url("src"))
    store.mark_fetched(conn, src)
    assert count(conn, "select last_fetched_at is not null from sources where id = %s", src) is True


def test_failures_are_counted_and_reset_on_success(conn):
    src = store.ensure_source(conn, "rss", "Feed", unique_url("src"))
    store.mark_failed(conn, src, "ConnectError: down")
    store.mark_failed(conn, src, "x" * 1000)
    row = conn.execute("select consecutive_failures, length(last_error), last_error_at is not null, last_fetched_at "
                       "from sources where id = %s", (src,)).fetchone()
    assert row == (2, store.ERROR_MAX, True, None)  # 실패는 last_fetched_at을 바꾸지 않는다

    store.mark_fetched(conn, src)
    row = conn.execute("select consecutive_failures, last_error from sources where id = %s", (src,)).fetchone()
    assert row == (0, None)


def test_url_variants_are_one_article(conn):
    src = store.ensure_source(conn, "hn", "HN", unique_url("src"))
    base = unique_url("v")
    variants = [base, base + "/", base + "?utm_source=x", base.replace("https://", "http://www.")]
    result = store.save_articles(conn, src, [Article(url=u, title="T") for u in variants])
    assert (result.inserted, result.updated) == (1, 3)
    assert count(conn, "select count(*) from articles where url_hash = %s", url_hash(base)) == 1


def test_later_source_fills_missing_fields_but_keeps_existing(conn):
    hn_src = store.ensure_source(conn, "hn", "HN", unique_url("src"))
    rss_src = store.ensure_source(conn, "rss", "Blog", unique_url("src"))
    url = unique_url("c")
    store.save_articles(conn, hn_src, [Article(url=url, title="HN title", hn_score=3)])
    store.save_articles(conn, rss_src, [Article(url=url, title="RSS title", summary="요약", lang="ko")])
    store.save_articles(conn, rss_src, [Article(url=url, title="RSS title", summary="다른 요약", lang="en")])
    row = conn.execute(
        "select source_id, title, summary, lang, hn_score from articles where url_hash = %s", (url_hash(url),)
    ).fetchone()
    assert row == (hn_src, "HN title", "요약", "ko", 3)


def test_sync_rss_sources_keeps_disabled(conn):
    url = unique_url("feed")
    store.sync_rss_sources(conn, [("Blog", url)])
    conn.execute("update sources set enabled = false where url = %s", (url,))
    store.sync_rss_sources(conn, [("Blog renamed", url)])
    row = conn.execute("select name, enabled, type from sources where url = %s", (url,)).fetchone()
    assert row == ("Blog renamed", False, "rss")
    assert url not in [u for _, _, u in store.enabled_sources(conn, "rss")]
