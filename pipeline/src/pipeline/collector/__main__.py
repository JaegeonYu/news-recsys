"""수집을 한 번 실행한다. 주기 실행은 PR 04에서 붙인다.

    python -m pipeline.collector hn
"""
from __future__ import annotations

import argparse
import asyncio
import logging

import psycopg

from .. import config
from . import hn, store

log = logging.getLogger("pipeline.collector")


async def run_hn(limit: int) -> store.SaveResult:
    async with hn.new_client() as client:
        articles = await hn.collect(client, limit=limit)
    with psycopg.connect(config.database_url()) as conn:
        source_id = store.ensure_source(conn, "hn", "Hacker News", hn.API_BASE)
        result = store.save_articles(conn, source_id, articles)
        store.mark_fetched(conn, source_id)
        # with 블록이 정상 종료되면 커밋된다. 중간에 실패하면 이번 수집 전체가 롤백된다.
    log.info("HN 수집 완료: 조회 %d건, 새 글 %d건, 점수 갱신 %d건",
             len(articles), result.inserted, result.updated)
    return result


def positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("1 이상이어야 합니다")
    return n


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pipeline.collector")
    parser.add_argument("source", choices=["hn"])
    parser.add_argument("--limit", type=positive_int, default=config.hn_top_limit())
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(run_hn(args.limit))


if __name__ == "__main__":
    main()
