from __future__ import annotations

import os

import pytest


@pytest.fixture
def conn():
    """마이그레이션이 적용된 PostgreSQL 연결. 테스트가 끝나면 롤백해서 데이터를 남기지 않는다.

    DATABASE_URL이 없으면 실패한다 (건너뛰지 않는다). DB 없이 돌릴 때는 `-m "not db"`.
    """
    import psycopg

    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.fail("DATABASE_URL이 필요합니다. DB 없이 실행하려면: pytest -m 'not db'")
    with psycopg.connect(url) as c:
        yield c
        c.rollback()
