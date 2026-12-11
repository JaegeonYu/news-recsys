"""수집을 한 번 실행한다. 주기 실행은 PR 04에서 붙인다.

    python -m pipeline.collector hn     # Hacker News
    python -m pipeline.collector rss    # feeds.toml의 RSS·Atom 피드
    python -m pipeline.collector all    # 둘 다
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

import psycopg

from .. import config
from . import hn, rss, store

log = logging.getLogger("pipeline.collector")


async def run_hn(limit: int) -> store.SaveResult:
    async with hn.new_client() as client:
        articles = await hn.collect(client, limit=limit)
    with psycopg.connect(config.database_url()) as conn:
        source_id = store.ensure_source(conn, "hn", "Hacker News", hn.API_BASE)
        result = store.save_articles(conn, source_id, articles)
        store.mark_fetched(conn, source_id)
        # with 블록이 정상 종료되면 커밋된다. 중간에 실패하면 이번 수집 전체가 롤백된다.
    log.info("HN 수집 완료: 조회 %d건, 새 글 %d건, 기존 글 %d건",
             len(articles), result.inserted, result.updated)
    return result


async def run_rss() -> dict[str, store.SaveResult | str]:
    """피드별 결과(키는 피드 URL): 성공하면 SaveResult, 실패하면 오류 메시지."""
    defaults = {f.url: f for f in rss.load_feeds()}
    with psycopg.connect(config.database_url()) as conn:
        store.sync_rss_sources(conn, [(f.name, f.url) for f in defaults.values()])
        rows = store.enabled_sources(conn, "rss")
    feeds = [rss.Feed(name=name, url=url, lang=getattr(defaults.get(url), "lang", None), source_id=sid)
             for sid, name, url in rows]

    async with rss.new_client() as client:
        results = await rss.collect(client, feeds)

    outcome: dict[str, store.SaveResult | str] = {}
    with psycopg.connect(config.database_url()) as conn:
        for r in results:
            if r.error:
                outcome[r.feed.url] = r.error
                continue
            # 피드마다 따로 커밋한다. 한 피드의 저장 오류가 다른 피드의 결과를 되돌리지 않게 한다.
            try:
                with conn.transaction():
                    outcome[r.feed.url] = store.save_articles(conn, r.feed.source_id, r.articles)
                    store.mark_fetched(conn, r.feed.source_id)
            except (psycopg.DataError, psycopg.IntegrityError, ValueError) as e:
                # 이 피드의 데이터 문제는 이 피드만 실패로 처리한다.
                # 연결이 끊기는 등 DB 자체의 문제(OperationalError)는 다음 피드도 실패하므로 그대로 올린다.
                log.error("피드 저장 실패 %s: %s", r.feed.name, e)
                outcome[r.feed.url] = f"저장 실패: {e}"

    ok = [v for v in outcome.values() if isinstance(v, store.SaveResult)]
    log.info("RSS 수집 완료: 피드 %d개 중 성공 %d개, 새 글 %d건, 기존 글 %d건",
             len(outcome), len(ok), sum(v.inserted for v in ok), sum(v.updated for v in ok))
    return outcome


def positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("1 이상이어야 합니다")
    return n


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pipeline.collector")
    parser.add_argument("source", choices=["hn", "rss", "all"])
    parser.add_argument("--limit", type=positive_int, default=None, help="HN 인기글 몇 개까지 (기본: HN_TOP_LIMIT)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    jobs = []
    if args.source in ("hn", "all"):
        jobs.append(("hn", lambda: run_hn(args.limit or config.hn_top_limit())))
    if args.source in ("rss", "all"):
        jobs.append(("rss", run_rss))
    failed = []
    for name, job in jobs:
        # 출처 종류 하나가 실패해도 다음 종류는 실행한다
        try:
            asyncio.run(job())
        except Exception:  # noqa: BLE001
            log.exception("%s 수집 실패", name)
            failed.append(name)
    if failed:
        sys.exit(f"수집 실패: {', '.join(failed)}")


if __name__ == "__main__":
    main()
