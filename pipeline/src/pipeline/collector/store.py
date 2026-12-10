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

    HN 점수·댓글 수는 시간이 지나며 바뀌므로, 이미 있는 글이면 이 두 값만 최신으로 고친다.
    새 값이 없으면(RSS 등) 기존 값을 지우지 않는다.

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
                hn_comments = COALESCE(EXCLUDED.hn_comments, articles.hn_comments)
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


def mark_fetched(conn: psycopg.Connection, source_id: int) -> None:
    conn.execute("UPDATE sources SET last_fetched_at = now() WHERE id = %s", (source_id,))
