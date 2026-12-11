"""환경 변수 설정. 기본값은 로컬 개발용 docker-compose 설정과 같다."""
from __future__ import annotations

import os

DEFAULT_DATABASE_URL = "postgresql://recsys:recsys@localhost:5432/recsys"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def _positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default))
    if not (raw.isascii() and raw.isdigit()) or int(raw) < 1:
        raise SystemExit(f"{name}은 1 이상의 정수여야 합니다: {raw!r}")
    return int(raw)


def hn_top_limit() -> int:
    """HN 인기글 목록(최대 500개) 중 앞에서 몇 개를 수집할지."""
    return _positive_int("HN_TOP_LIMIT", 100)


def hn_interval_minutes() -> int:
    """schedule 모드에서 HN을 몇 분마다 수집할지. 점수·댓글 수가 자주 바뀌어 RSS보다 짧게 둔다."""
    return _positive_int("HN_INTERVAL_MINUTES", 15)


def rss_interval_minutes() -> int:
    """schedule 모드에서 RSS 피드를 몇 분마다 수집할지."""
    return _positive_int("RSS_INTERVAL_MINUTES", 60)
