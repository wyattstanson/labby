"""Keep the free Render instance from going to sleep.

Render's free plan stops a web service after 15 minutes without an inbound
request, and the next visitor then waits about a minute. While the app is up it
asks for its own front page every ten minutes, through Render's public address,
so that wait never comes. Render sets RENDER_EXTERNAL_URL only on Render, so
nothing runs on a laptop or in CI. The request carries nothing about any
visitor, and it goes to this app, not a third party.
"""

from __future__ import annotations

import asyncio
import logging
import os
import urllib.request
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import asynccontextmanager, suppress

EVERY = 10 * 60  # seconds: well inside Render's 15-minute idle limit
log = logging.getLogger("labby.awake")


def target(environ: Mapping[str, str] = os.environ) -> str | None:
    """The address to visit, or None when not on Render or switched off."""
    if environ.get("LABBY_KEEP_AWAKE", "").strip() == "0":
        return None
    url = environ.get("RENDER_EXTERNAL_URL", "").strip()
    if not url.startswith("https://"):
        return None
    return url.rstrip("/") + "/"


def visit(url: str, timeout: float = 30) -> int:
    request = urllib.request.Request(url, headers={"User-Agent": "labby-keep-awake"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.status


async def keep_awake(url: str, every: float, visit: Callable[[str], int]) -> None:
    """Visit url every `every` seconds until cancelled. A failed visit is
    logged and the loop goes on: a network blip must not end it."""
    while True:
        await asyncio.sleep(every)
        try:
            await asyncio.to_thread(visit, url)
        except Exception as error:  # noqa: BLE001 - any failure, keep going
            log.warning("keep-awake visit to %s failed: %s", url, error)


@asynccontextmanager
async def lifespan(_app: object) -> AsyncGenerator[None]:
    url = target()
    task = asyncio.create_task(keep_awake(url, EVERY, visit)) if url else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
