"""articles·sources 저장. 커밋은 호출하는 쪽이 한다 (한 번의 수집 = 한 트랜잭션)."""
from __future__ import annotations

from dataclasses import dataclass

import psycopg

from .models import Article
from .urls import url_hash


@dataclass(frozen=True)
class SaveResult:
    inserted: int
    updated: int


def ensure_source(conn: psycopg.Connection, type_: str, name: str, url: str) -> int:
    """출처 행을 찾거나 만들고 id를 돌려준다. url이 UNIQUE라서 여러 번 실행해도 한 행이다."""
    row = conn.execute(
        """
        INSERT INTO sources (type, name, url) VALUES (%s, %s, %s)
        ON CONFLICT (url) DO UPDATE SET name = EXCLUDED.name
        RETURNING id
        """,
        (type_, name, url),
    ).fetchone()
    return row[0]


def save_articles(conn: psycopg.Connection, source_id: int, articles: list[Article]) -> SaveResult:
    """글을 저장한다. 이미 있는 글(url_hash 같음)은 새로 넣지 않는다.

    이미 있는 글이면:
    - HN 점수·댓글 수는 시간이 지나며 바뀌므로 새 값으로 고친다. 새 값이 없으면(RSS) 기존 값을 둔다.
    - 요약·언어·발행 시각은 먼저 들어온 값을 지키고, 비어 있을 때만 채운다.
      (HN으로 먼저 들어온 글에 나중에 RSS가 요약을 채워 줄 수 있다)
    - url, title, source_id는 처음 값 그대로다.

    새 글인지는 `xmax = 0`으로 판별한다. 문서화된 기능이 아니라 PostgreSQL 내부 동작에 기대는
    관용구이므로, test_save_inserts_once_and_updates_scores가 이 동작을 지킨다.
    """
    inserted = updated = 0
    for a in articles:
        row = conn.execute(
            """
            INSERT INTO articles
                (source_id, url, url_hash, title, summary, lang, published_at, hn_score, hn_comments)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (url_hash) DO UPDATE SET
                hn_score    = COALESCE(EXCLUDED.hn_score, articles.hn_score),
                hn_comments = COALESCE(EXCLUDED.hn_comments, articles.hn_comments),
                summary      = COALESCE(articles.summary, EXCLUDED.summary),
                lang         = COALESCE(articles.lang, EXCLUDED.lang),
                published_at = COALESCE(articles.published_at, EXCLUDED.published_at)
            RETURNING (xmax = 0) AS inserted
            """,
            (source_id, a.url, url_hash(a.url), a.title, a.summary, a.lang,
             a.published_at, a.hn_score, a.hn_comments),
        ).fetchone()
        if row[0]:
            inserted += 1
        else:
            updated += 1
    return SaveResult(inserted=inserted, updated=updated)


def sync_rss_sources(conn: psycopg.Connection, feeds: list[tuple[str, str]]) -> None:
    """feeds.toml의 (name, url)을 sources에 반영한다. 없으면 추가, 있으면 이름만 고친다.

    enabled는 건드리지 않는다. DB에서 끈 출처가 다음 수집 때 다시 켜지지 않게 하기 위해서다.
    """
    for name, url in feeds:
        ensure_source(conn, "rss", name, url)


def enabled_sources(conn: psycopg.Connection, type_: str) -> list[tuple[int, str, str]]:
    """켜져 있는 출처의 (id, name, url) 목록."""
    return conn.execute(
        "SELECT id, name, url FROM sources WHERE type = %s AND enabled ORDER BY id", (type_,)
    ).fetchall()


ERROR_MAX = 500


def mark_fetched(conn: psycopg.Connection, source_id: int) -> None:
    """수집 성공. 연속 실패 횟수와 마지막 오류를 지운다."""
    conn.execute(
        """
        UPDATE sources
        SET last_fetched_at = now(), consecutive_failures = 0, last_error = NULL
        WHERE id = %s
        """,
        (source_id,),
    )


def mark_failed(conn: psycopg.Connection, source_id: int, error: str) -> None:
    """수집 실패. 연속 실패 횟수를 1 늘리고 오류 메시지(앞 ERROR_MAX자)를 남긴다. last_fetched_at은 그대로 둔다."""
    conn.execute(
        """
        UPDATE sources
        SET consecutive_failures = consecutive_failures + 1, last_error = %s, last_error_at = now()
        WHERE id = %s
        """,
        (error[:ERROR_MAX], source_id),
    )
