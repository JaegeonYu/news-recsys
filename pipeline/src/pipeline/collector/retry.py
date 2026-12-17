"""HTTP GET 재시도: 일시적인 실패만 몇 번 더 시도한다.

재시도하는 것: 접속 실패·시간 초과 같은 전송 오류, 429, 5xx.
재시도하지 않는 것: 그 밖의 4xx(주소가 틀렸거나 막힌 경우라 다시 해도 같다).
대기 시간은 지수적으로 늘리고(base, 2*base, 4*base ...) 서버가 Retry-After를 주면 그 값을 따른다 (최대 MAX_DELAY초).
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

import httpx

log = logging.getLogger(__name__)

DEFAULT_ATTEMPTS = 3
DEFAULT_BASE_DELAY = 1.0
MAX_DELAY = 30.0

Sleep = Callable[[float], Awaitable[None]]


def is_retryable_status(status: int) -> bool:
    return status == 429 or status >= 500


def _retry_after(resp: httpx.Response) -> float | None:
    """Retry-After 헤더의 초 단위 값. HTTP 날짜 형식이나 잘못된 값이면 None."""
    raw = resp.headers.get("Retry-After", "").strip()
    if not (raw.isascii() and raw.isdigit()):
        return None
    return float(raw)


async def get(
    client: httpx.AsyncClient,
    url: str,
    *,
    attempts: int = DEFAULT_ATTEMPTS,
    base_delay: float = DEFAULT_BASE_DELAY,
    sleep: Sleep = asyncio.sleep,
) -> httpx.Response:
    """성공한(2xx) 응답을 돌려준다. 리다이렉트는 클라이언트의 follow_redirects 설정에 따른다. 끝까지 실패하면 마지막 오류를 그대로 올린다.

    재시도하지 않는 4xx는 첫 시도에서 바로 httpx.HTTPStatusError를 올린다.
    """
    if attempts < 1:
        raise ValueError("attempts는 1 이상이어야 합니다")
    for attempt in range(1, attempts + 1):
        delay = base_delay * 2 ** (attempt - 1)
        try:
            resp = await client.get(url)
        except httpx.TransportError as e:
            if attempt == attempts:
                raise
            log.info("재시도 %d/%d %s: %s", attempt, attempts - 1, url, type(e).__name__)
        else:
            if not is_retryable_status(resp.status_code) or attempt == attempts:
                resp.raise_for_status()
                return resp
            after = _retry_after(resp)
            delay = delay if after is None else after
            log.info("재시도 %d/%d %s: HTTP %d", attempt, attempts - 1, url, resp.status_code)
        await sleep(min(delay, MAX_DELAY))
    raise AssertionError("도달하지 않는 코드")  # 마지막 시도는 위에서 반환하거나 예외를 올린다
