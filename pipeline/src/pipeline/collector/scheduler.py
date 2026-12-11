"""수집 주기 실행 (APScheduler).

출처 종류(hn, rss)마다 작업 하나를 interval로 등록한다.
- 시작하자마자 한 번 실행한다. 재시작 직후 다음 주기까지 기다리지 않는다.
- 작업마다 동시에 하나만 돈다(max_instances=1). 이전 실행이 길어지면 이번 차례는 건너뛴다.
- 밀린 실행은 하나로 합친다(coalesce). 컨테이너가 멈췄다 돌아와도 몰아서 여러 번 돌지 않는다.
- 작업 하나가 실패해도(예외) 로그만 남기고 다음 주기에 다시 실행한다. 다른 작업에는 영향이 없다.

작업은 스케줄러의 스레드 풀에서 돌고, 실행마다 asyncio.run으로 자기 이벤트 루프를 만든다.
그래서 HN과 RSS가 동시에 돌아도 서로의 DB 쓰기나 네트워크 대기에 막히지 않는다.
"""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.schedulers.background import BackgroundScheduler

log = logging.getLogger(__name__)

# 정해진 시각을 이만큼(초) 넘겨서라도 실행할 수 있으면 실행한다. 더 늦었으면 건너뛰고 다음 주기를 기다린다.
MISFIRE_GRACE_SECONDS = 300
# 종료 신호를 받은 뒤 실행 중인 수집을 기다리는 최대 시간(초). docker compose의 stop_grace_period보다 짧아야 한다.
SHUTDOWN_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class Job:
    name: str
    run: Callable[[], Awaitable[object]]
    minutes: int = 0  # 주기 실행 간격. 한 번만 실행할 때는 쓰지 않는다


def run_job(job: Job) -> bool:
    """작업을 한 번 실행한다. 예외는 여기서 잡아 기록하고 False를 돌려준다 (스케줄은 유지된다)."""
    try:
        asyncio.run(job.run())
    except Exception:  # noqa: BLE001 - 한 번의 실패가 스케줄러를 멈추지 않게 한다
        log.exception("%s 수집 실패", job.name)
        return False
    return True


def build(jobs: list[Job], scheduler: BaseScheduler | None = None) -> BaseScheduler:
    scheduler = scheduler or BackgroundScheduler(timezone=UTC)
    now = datetime.now(UTC)
    for job in jobs:
        scheduler.add_job(
            run_job,
            "interval",
            minutes=job.minutes,
            args=[job],
            id=job.name,
            name=f"collect-{job.name}",
            next_run_time=now,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )
    return scheduler


def serve(jobs: list[Job]) -> None:
    """멈출 때까지 주기 실행한다. SIGTERM(docker stop)과 Ctrl+C에 멈춘다.

    신호 처리기는 표시만 남기고, 스케줄러 종료는 메인 루프가 한다. 처리기 안에서 락을 잡는 일을 하면
    메인 스레드가 같은 락을 쥔 순간에 신호가 오면 스스로 막힌다. 두 번째 신호에는 기다리지 않고 바로 끝낸다.
    """
    # APScheduler는 run_job이 잡은 실패도 "executed successfully"로 남겨 헷갈린다. 경고(건너뛴 실행 등)만 남긴다.
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    received: list[int] = []

    def on_signal(signum, _frame):
        if received:
            os._exit(0)
        received.append(signum)

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    scheduler = build(jobs)
    scheduler.start()
    for job in jobs:
        log.info("%s 수집: %d분마다", job.name, job.minutes)
    while not received:
        time.sleep(0.5)  # 짧게 끊어 자야 Windows에서도 Ctrl+C가 바로 반영된다

    log.info("종료 신호(%s)를 받았습니다. 새 수집은 시작하지 않습니다", signal.Signals(received[0]).name)
    scheduler.shutdown(wait=False)
    _wait_for_running_jobs(SHUTDOWN_TIMEOUT_SECONDS)


def _wait_for_running_jobs(timeout: float) -> None:
    """실행 중인 수집 스레드를 timeout초까지 기다린다.

    그 안에 끝나지 않으면 기다리지 않고 프로세스를 끝낸다. 저장 중이던 트랜잭션은 커밋되지 않았으므로
    PostgreSQL이 롤백하고, 저장은 같은 글을 다시 넣어도 한 행이라 다음 실행이 그대로 다시 수집하면 된다.
    """
    deadline = time.monotonic() + timeout

    def workers() -> list[threading.Thread]:
        return [t for t in threading.enumerate()
                if t is not threading.current_thread() and not t.daemon and t.is_alive()]

    for t in workers():
        t.join(max(0.0, deadline - time.monotonic()))
    if workers():
        log.warning("실행 중인 수집이 %d초 안에 끝나지 않아 중단합니다. 다음 실행 때 다시 수집합니다", timeout)
        logging.shutdown()
        os._exit(0)  # 남은 스레드를 기다리지 않는다 (일반 종료는 스레드가 끝날 때까지 막힌다)
    log.info("종료합니다")
