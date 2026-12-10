"""환경 변수 설정. 기본값은 로컬 개발용 docker-compose 설정과 같다."""
from __future__ import annotations

import os

DEFAULT_DATABASE_URL = "postgresql://recsys:recsys@localhost:5432/recsys"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def hn_top_limit() -> int:
    """HN 인기글 목록(최대 500개) 중 앞에서 몇 개를 수집할지."""
    raw = os.environ.get("HN_TOP_LIMIT", "100")
    if not raw.isdigit() or int(raw) < 1:
        raise SystemExit(f"HN_TOP_LIMIT은 1 이상의 정수여야 합니다: {raw!r}")
    return int(raw)
