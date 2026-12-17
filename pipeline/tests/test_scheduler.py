from __future__ import annotations

import threading
from datetime import UTC

from apscheduler.schedulers.background import BackgroundScheduler

from pipeline.collector import scheduler


def test_run_job_reports_success_and_swallows_failure():
    async def ok():
        return 1

    async def boom():
        raise RuntimeError("down")

    assert scheduler.run_job(scheduler.Job("ok", ok)) is True
    assert scheduler.run_job(scheduler.Job("boom", boom)) is False  # 예외가 밖으로 나오지 않는다


def test_build_registers_interval_jobs_without_overlap():
    async def noop():
        return None

    s = scheduler.build(
        [scheduler.Job("hn", noop, 15), scheduler.Job("rss", noop, 60)],
        BackgroundScheduler(timezone=UTC),
    )
    jobs = {j.id: j for j in s.get_jobs()}
    assert set(jobs) == {"hn", "rss"}
    assert jobs["hn"].trigger.interval.total_seconds() == 15 * 60
    assert jobs["rss"].trigger.interval.total_seconds() == 60 * 60
    for j in jobs.values():
        assert j.max_instances == 1 and j.coalesce is True
        assert j.misfire_grace_time == scheduler.MISFIRE_GRACE_SECONDS


def test_jobs_run_at_start_and_a_failing_job_does_not_block_others():
    """시작 즉시 두 작업이 모두 돌고, 한 작업의 실패가 다른 작업 실행을 막지 않는다."""
    ran = {"ok": threading.Event(), "boom": threading.Event()}

    async def ok():
        ran["ok"].set()

    async def boom():
        ran["boom"].set()
        raise RuntimeError("down")

    s = scheduler.build(
        [scheduler.Job("boom", boom, 60), scheduler.Job("ok", ok, 60)],
        BackgroundScheduler(timezone=UTC),
    )
    s.start()
    try:
        assert ran["boom"].wait(5) and ran["ok"].wait(5)
        assert {j.id for j in s.get_jobs()} == {"boom", "ok"}  # 실패한 작업도 다음 주기에 다시 돈다
    finally:
        s.shutdown(wait=True)


def test_shutdown_waits_for_running_job_that_finishes(monkeypatch):
    def must_not_exit(code):
        raise AssertionError("시간 안에 끝나는 작업은 기다려야 한다")

    monkeypatch.setattr(scheduler.os, "_exit", must_not_exit)
    done = threading.Event()
    t = threading.Thread(target=done.wait)
    t.start()
    threading.Timer(0.1, done.set).start()  # 대기를 시작한 뒤에 끝나는 작업
    scheduler._wait_for_running_jobs(timeout=5)
    assert not t.is_alive()


def test_shutdown_gives_up_on_job_past_timeout(monkeypatch):
    release = threading.Event()
    exited = []

    def fake_exit(code):
        exited.append(code)
        release.set()  # 테스트 스레드를 정리한다

    monkeypatch.setattr(scheduler.os, "_exit", fake_exit)
    monkeypatch.setattr(scheduler.logging, "shutdown", lambda: None)
    t = threading.Thread(target=release.wait)
    t.start()
    scheduler._wait_for_running_jobs(timeout=0.1)
    t.join(5)
    assert exited == [0]
