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
