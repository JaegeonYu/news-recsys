"""Hacker News 수집: 인기글 ID 목록 → 글별 상세 조회 → Article.

API: https://github.com/HackerNews/API (인증 없음, 글 하나당 요청 하나)
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import httpx

from .models import Article
from .urls import clean_url

log = logging.getLogger(__name__)

API_BASE = "https://hacker-news.firebaseio.com/v0"
ITEM_PAGE = "https://news.ycombinator.com/item?id={id}"
# HN API에 동시에 보내는 요청 수. 너무 높이면 상대 서버에 부담을 준다.
DEFAULT_CONCURRENCY = 10


def to_article(item: dict | None) -> Article | None:
    """HN 아이템 JSON을 Article로 바꾼다. 수집 대상이 아니면 None.

    - story만 수집한다 (job, comment, poll 제외)
    - 삭제·신고(dead)된 글, 제목이 없는 글은 제외한다
    - 외부 링크가 없는 글(Ask HN 등)은 HN 글 페이지 주소를 URL로 쓴다
    """
    if not item or item.get("type") != "story":
        return None
    if item.get("deleted") or item.get("dead"):
        return None
    title = (item.get("title") or "").strip()
    if not title:
        return None
    url = clean_url(item.get("url") or ITEM_PAGE.format(id=item["id"]))
    published_at = datetime.fromtimestamp(item["time"], tz=UTC) if item.get("time") else None
    return Article(
        url=url,
        title=title,
        published_at=published_at,
        hn_score=item.get("score"),
        hn_comments=item.get("descendants"),
    )


async def fetch_top_ids(client: httpx.AsyncClient) -> list[int]:
    resp = await client.get("/topstories.json")
    resp.raise_for_status()
    return resp.json()


async def fetch_item(client: httpx.AsyncClient, item_id: int) -> dict | None:
    resp = await client.get(f"/item/{item_id}.json")
    resp.raise_for_status()
    return resp.json()


async def collect(client: httpx.AsyncClient, limit: int, concurrency: int = DEFAULT_CONCURRENCY) -> list[Article]:
    """인기글 상위 limit개를 조회해 Article 목록을 돌려준다.

    ID 목록 조회가 실패하면 예외를 그대로 올린다 (이번 수집 전체 실패).
    글 하나의 조회가 실패하면 그 글만 건너뛰고 나머지는 계속한다.
    """
    ids = (await fetch_top_ids(client))[:limit]
    sem = asyncio.Semaphore(concurrency)

    async def one(item_id: int) -> Article | None:
        async with sem:
            try:
                return to_article(await fetch_item(client, item_id))
            except (httpx.HTTPError, ValueError) as e:
                log.warning("HN 아이템 %s 조회 실패: %s", item_id, e)
                return None

    results = await asyncio.gather(*(one(i) for i in ids))
    return [a for a in results if a is not None]


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=API_BASE,
        timeout=httpx.Timeout(10.0),
        headers={"User-Agent": "news-recsys-collector"},
    )
