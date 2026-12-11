"""RSS·Atom 수집: 피드 목록 → 피드별 조회·파싱 → Article.

일시적인 실패(전송 오류, 429, 5xx)는 retry.get이 몇 번 더 시도한다.
피드 하나가 끝내 실패해도(접속 실패, 4xx/5xx, 깨진 XML) 나머지 피드는 계속 수집한다.
"""
from __future__ import annotations

import asyncio
import logging
import re
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from importlib import resources

import feedparser
import httpx

from . import retry
from .models import Article
from .urls import clean_url

log = logging.getLogger(__name__)

DEFAULT_CONCURRENCY = 5
SUMMARY_MAX = 500


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    lang: str | None = None
    source_id: int | None = None


@dataclass
class FeedResult:
    feed: Feed
    articles: list[Article] = field(default_factory=list)
    error: str | None = None


def load_feeds() -> list[Feed]:
    """패키지에 들어 있는 feeds.toml을 읽는다."""
    text = resources.files("pipeline.collector").joinpath("feeds.toml").read_text(encoding="utf-8")
    return [Feed(name=f["name"], url=f["url"], lang=f.get("lang")) for f in tomllib.loads(text)["feeds"]]


class _TextOnly(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(html: str | None, limit: int = SUMMARY_MAX) -> str | None:
    """요약의 HTML 태그를 지우고 공백을 하나로 모은 뒤 limit자로 자른다."""
    if not html:
        return None
    p = _TextOnly()
    p.feed(html)
    p.close()
    text = re.sub(r"\s+", " ", "".join(p.parts)).strip()
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _lang(code: str | None) -> str | None:
    """'en-US' → 'en'. 언어 코드의 첫 부분만 쓴다."""
    if not code:
        return None
    return code.split("-")[0].split("_")[0].strip().lower()[:8] or None


def _published(entry) -> datetime | None:
    # feedparser는 시간대를 UTC로 맞춘 struct_time을 준다.
    # timestamp를 거치지 않고 바로 만든다 (Windows는 1970년 이전 timestamp에서 OSError).
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if not t:
        return None
    try:
        return datetime(*t[:6], tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def parse_feed(content: bytes, feed: Feed) -> list[Article]:
    """피드 본문을 Article 목록으로 바꾼다. 링크나 제목이 없는 항목은 건너뛴다.

    항목이 하나도 없고 XML도 깨졌으면 ValueError (피드 실패로 처리).
    """
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise ValueError(f"피드를 해석할 수 없습니다: {parsed.get('bozo_exception')}")
    lang = _lang(parsed.feed.get("language")) or feed.lang
    articles = []
    for e in parsed.entries:
        link = (e.get("link") or "").strip()
        title = html_to_text(e.get("title"), limit=1000)
        if not link.lower().startswith(("http://", "https://")) or not title:
            continue
        try:
            url = clean_url(link)
        except ValueError:  # 포트가 잘못된 링크 등. 그 항목만 건너뛴다
            log.info("잘못된 링크 건너뜀 %s: %s", feed.name, link)
            continue
        articles.append(Article(
            url=url,
            title=title,
            summary=html_to_text(e.get("summary")),
            lang=lang,
            published_at=_published(e),
        ))
    return articles


async def fetch_feed(client: httpx.AsyncClient, feed: Feed, sleep: retry.Sleep = asyncio.sleep) -> FeedResult:
    try:
        resp = await retry.get(client, feed.url, sleep=sleep)
        return FeedResult(feed, parse_feed(resp.content, feed))
    except Exception as e:  # noqa: BLE001 - 어떤 오류든 이 피드 하나의 실패로 가둔다
        # 시간 초과 같은 일부 예외는 메시지가 비어 있어서 예외 이름을 함께 남긴다
        error = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        log.warning("피드 수집 실패 %s (%s): %s", feed.name, feed.url, error)
        return FeedResult(feed, error=error)


async def collect(client: httpx.AsyncClient, feeds: list[Feed], concurrency: int = DEFAULT_CONCURRENCY,
                  sleep: retry.Sleep = asyncio.sleep) -> list[FeedResult]:
    sem = asyncio.Semaphore(concurrency)

    async def one(feed: Feed) -> FeedResult:
        async with sem:
            return await fetch_feed(client, feed, sleep)

    return list(await asyncio.gather(*(one(f) for f in feeds)))


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(15.0),
        follow_redirects=True,
        headers={"User-Agent": "news-recsys-collector"},
    )
