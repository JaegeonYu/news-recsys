from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Article:
    """출처와 상관없이 저장 직전의 글 한 건."""

    url: str
    title: str
    published_at: datetime | None = None
    summary: str | None = None
    lang: str | None = None
    hn_score: int | None = None
    hn_comments: int | None = None
