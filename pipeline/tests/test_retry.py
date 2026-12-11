from __future__ import annotations

import asyncio

import httpx
import pytest

from pipeline.collector import retry


def scripted(*steps):
    """steps를 차례로 돌려주는 클라이언트. 항목이 예외면 던지고, 숫자면 그 상태 코드로 응답한다."""
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        step = steps[len(calls)]
        calls.append(req.url.path)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, tuple):
            status, headers = step
            return httpx.Response(status, headers=headers)
        return httpx.Response(step, text="ok")

    return httpx.AsyncClient(base_url="https://ex.test", transport=httpx.MockTransport(handler)), calls


def get(client, **kw):
    slept: list[float] = []

    async def fake_sleep(s: float) -> None:
        slept.append(s)

    async def go():
        async with client:
            return await retry.get(client, "/x", sleep=fake_sleep, **kw)

    return asyncio.run(go()), slept


def test_success_first_try_does_not_sleep():
    client, calls = scripted(200)
    resp, slept = get(client)
    assert resp.status_code == 200 and len(calls) == 1 and slept == []


def test_retries_5xx_and_transport_errors_with_backoff():
    client, calls = scripted(503, httpx.ConnectError("down"), 200)
    resp, slept = get(client, base_delay=1.0)
    assert resp.status_code == 200
    assert len(calls) == 3
    assert slept == [1.0, 2.0]  # 1초, 2초로 늘어난다


def test_does_not_retry_other_4xx():
    client, calls = scripted(404, 200)
    with pytest.raises(httpx.HTTPStatusError):
        get(client)
    assert len(calls) == 1


def test_gives_up_after_attempts_with_last_error():
    client, calls = scripted(500, 500, 502)
    with pytest.raises(httpx.HTTPStatusError) as e:
        get(client, attempts=3)
    assert e.value.response.status_code == 502 and len(calls) == 3


def test_transport_error_on_last_attempt_is_raised():
    client, calls = scripted(httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow"))
    with pytest.raises(httpx.ReadTimeout):
        get(client, attempts=2)
    assert len(calls) == 2


def test_429_honors_retry_after_capped():
    client, _ = scripted((429, {"Retry-After": "5"}), (429, {"Retry-After": "999"}), 200)
    resp, slept = get(client)
    assert resp.status_code == 200
    assert slept == [5.0, retry.MAX_DELAY]


def test_retry_after_zero_means_retry_now():
    client, _ = scripted((503, {"Retry-After": "0"}), 200)
    _, slept = get(client, base_delay=1.0)
    assert slept == [0.0]


# b"\xb2"는 httpx가 latin-1로 읽어 "²"가 된다. str.isdigit()은 이를 숫자로 본다
@pytest.mark.parametrize("value", ["Wed, 21 Oct 2026 07:28:00 GMT", b"\xb2", "-1"])
def test_invalid_retry_after_falls_back_to_backoff(value):
    client, _ = scripted((503, {"Retry-After": value}), 200)
    _, slept = get(client, base_delay=0.5)
    assert slept == [0.5]


def test_rejects_zero_attempts():
    client, _ = scripted(200)
    with pytest.raises(ValueError):
        get(client, attempts=0)
