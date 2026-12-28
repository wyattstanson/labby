"""The app keeps its free Render instance awake by visiting itself."""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from app import awake
from app.main import app


@pytest.mark.parametrize("environ, expected", [
    ({}, None),
    ({"RENDER_EXTERNAL_URL": ""}, None),
    ({"RENDER_EXTERNAL_URL": "https://labby.onrender.com"}, "https://labby.onrender.com/"),
    ({"RENDER_EXTERNAL_URL": " https://labby.onrender.com/ "}, "https://labby.onrender.com/"),
    # Only ever Render's own https address, never a plain or odd scheme.
    ({"RENDER_EXTERNAL_URL": "http://labby.onrender.com"}, None),
    ({"RENDER_EXTERNAL_URL": "file:///etc/passwd"}, None),
    ({"RENDER_EXTERNAL_URL": "https://labby.onrender.com", "LABBY_KEEP_AWAKE": "0"}, None),
    ({"RENDER_EXTERNAL_URL": "https://labby.onrender.com", "LABBY_KEEP_AWAKE": "1"},
     "https://labby.onrender.com/"),
])
def test_target_only_on_render(environ, expected):
    assert awake.target(environ) == expected


def test_interval_is_inside_render_idle_limit():
    assert 60 <= awake.EVERY < 15 * 60


def test_loop_keeps_going_after_a_failed_visit():
    seen = []

    def flaky(url):
        seen.append(url)
        if len(seen) == 1:
            raise OSError("502 Bad Gateway")
        return 200

    async def run():
        task = asyncio.create_task(awake.keep_awake("https://x.test/", 0.001, flaky))
        while len(seen) < 3:
            await asyncio.sleep(0.001)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(asyncio.wait_for(run(), 5))  # a dead loop fails, not hangs
    assert seen[:3] == ["https://x.test/"] * 3


def test_lifespan_stops_visiting_on_shutdown(monkeypatch):
    seen = []
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://labby.onrender.com")
    monkeypatch.setattr(awake, "EVERY", 0.001)
    monkeypatch.setattr(awake, "visit", lambda url: seen.append(url) or 200)

    async def run():
        async with awake.lifespan(None):
            while not seen:
                await asyncio.sleep(0.001)
            start = time.monotonic()
        took = time.monotonic() - start
        stopped = len(seen)
        await asyncio.sleep(0.02)
        return took, stopped

    took, stopped = asyncio.run(asyncio.wait_for(run(), 5))
    assert took < 1, f"shutdown took {took:.1f}s: the visiting loop was not cancelled"
    assert stopped >= 1
    assert len(seen) == stopped, "still visiting after shutdown"
    assert set(seen) == {"https://labby.onrender.com/"}


def _visits_while_running(monkeypatch):
    seen = []
    monkeypatch.setattr(awake, "EVERY", 0.001)
    monkeypatch.setattr(awake, "visit", lambda url: seen.append(url) or 200)
    with TestClient(app) as client:  # entering runs the app's lifespan
        assert client.get("/").status_code == 200
        for _ in range(200):
            if seen:
                break
            time.sleep(0.005)
    return seen


def test_app_visits_itself_on_render(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://labby.onrender.com")
    seen = _visits_while_running(monkeypatch)
    assert len(seen) >= 1, "the app never visited itself"
    assert set(seen) == {"https://labby.onrender.com/"}


def test_app_does_not_visit_itself_off_render(monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert _visits_while_running(monkeypatch) == []
