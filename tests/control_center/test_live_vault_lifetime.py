"""Tests for the vault listener in the installed Brain lifespan."""

import asyncio
from pathlib import Path
from unittest.mock import patch

from control_center.app import create_app
from control_center.config import Config


def _make_config(*, live: bool = True) -> Config:
    """A config fixture for the lifespan test."""
    return Config(
        backends="mock",
        dev_identity=live,
        owner_login="owner@example.com" if not live else None,
        host="127.0.0.1",
        port=8406,
        web_dist=Path("/nonexistent"),
        data="live" if live else "mock",
    )


def test_live_starts_every_watcher() -> None:
    """The live watchers start independently when data is live."""
    started: list[str] = []
    wired: list[object] = []
    expected: list[object] = []

    async def _collect() -> None:
        async def _track_updates(backends: object) -> None:
            started.append("watch_updates")
            await asyncio.sleep(100)

        async def _track_vault(backends: object) -> None:
            started.append("watch_vault")
            await asyncio.sleep(100)

        async def _track_schedule(read: object, changed: object) -> None:
            started.append("watch_schedule")
            wired.extend([read, changed])
            await asyncio.sleep(100)

        config = _make_config(live=True)
        with (
            patch("control_center.app.watch_updates", _track_updates),
            patch("control_center.app.watch_vault", _track_vault),
            patch("control_center.app.watch_schedule", _track_schedule),
        ):
            app = create_app(config)
            backends = app.state.backends
            expected.extend([backends.engine.schedule, backends.bus.changed])
            ctx = app.router.lifespan_context(app)
            await ctx.__aenter__()
            await asyncio.sleep(0)
            await ctx.__aexit__(None, None, None)

    asyncio.run(_collect())
    assert "watch_updates" in started
    assert "watch_vault" in started
    assert "watch_schedule" in started
    assert wired == expected


def test_mock_starts_only_simulation() -> None:
    """Mock mode starts only simulation, not the watchers."""
    started: list[str] = []

    async def _collect() -> None:
        async def _track_simulate(world: object) -> None:
            started.append("simulate_activity")
            await asyncio.sleep(100)

        async def _track_schedule(read: object, changed: object) -> None:
            started.append("watch_schedule")

        config = _make_config(live=False)
        with (
            patch("control_center.app.simulate_activity", _track_simulate),
            patch("control_center.app.watch_schedule", _track_schedule),
        ):
            app = create_app(config)
            ctx = app.router.lifespan_context(app)
            await ctx.__aenter__()
            await asyncio.sleep(0)
            await ctx.__aexit__(None, None, None)

    asyncio.run(_collect())
    assert "simulate_activity" in started
    assert "watch_updates" not in started
    assert "watch_vault" not in started
    assert "watch_schedule" not in started


def test_both_finalizers_run_on_shutdown() -> None:
    """Both finalizers run at shutdown even when context body raises."""
    finalised: list[str] = []

    async def _collect() -> None:
        async def _track_updates(backends: object) -> None:
            try:
                await asyncio.sleep(100)
            except asyncio.CancelledError:
                finalised.append("watch_updates")
                raise

        async def _track_vault(backends: object) -> None:
            try:
                await asyncio.sleep(100)
            except asyncio.CancelledError:
                finalised.append("watch_vault")
                raise

        config = _make_config(live=True)
        with (
            patch("control_center.app.watch_updates", _track_updates),
            patch("control_center.app.watch_vault", _track_vault),
        ):
            app = create_app(config)
            ctx = app.router.lifespan_context(app)
            await ctx.__aenter__()
            await asyncio.sleep(0)
            try:
                raise RuntimeError("context body failure")
            except RuntimeError:
                await ctx.__aexit__(RuntimeError, RuntimeError("context body failure"), None)

    asyncio.run(_collect())
    assert "watch_updates" in finalised
    assert "watch_vault" in finalised
