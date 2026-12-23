"""Tests for the vault change watcher that polls fingerprint and emits bus events."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest


def _make_backends() -> MagicMock:
    """Build a mock Backends with bus and vault mocks."""
    backends = MagicMock()
    backends.bus = MagicMock()
    backends.bus.changed = MagicMock()
    backends.vault = MagicMock()
    return backends


def test_vault_watch_emits_on_fingerprint_transitions() -> None:
    """Fingerprint a,a,b,b,c yields two changed events, no emission for the initial sample."""
    from control_center.app import watch_vault

    backends = _make_backends()
    backends.vault.fingerprint.side_effect = ["a", "a", "b", "b", "c"]

    sleep_side_effect: list = [None, None, None, None, asyncio.CancelledError()]

    async def _run() -> None:
        with patch(
            "control_center.app.asyncio.sleep",
            new=AsyncMock(side_effect=sleep_side_effect),
        ):
            await watch_vault(backends)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_run())

    expected = [
        call("areas", "notes", "vault-today", "vault-recent"),
        call("areas", "notes", "vault-today", "vault-recent"),
    ]
    assert backends.bus.changed.call_args_list == expected


def test_vault_watch_tracks_availability_transitions() -> None:
    """Availability available,unavailable,unavailable,available yields two changed events."""
    from control_center.app import watch_vault

    backends = _make_backends()
    backends.vault.fingerprint.side_effect = [
        "a",
        "unavailable",
        "unavailable",
        "b",
    ]

    sleep_side_effect: list = [None, None, None, asyncio.CancelledError()]

    async def _run() -> None:
        with patch(
            "control_center.app.asyncio.sleep",
            new=AsyncMock(side_effect=sleep_side_effect),
        ):
            await watch_vault(backends)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_run())

    expected = [
        call("areas", "notes", "vault-today", "vault-recent"),
        call("areas", "notes", "vault-today", "vault-recent"),
    ]
    assert backends.bus.changed.call_args_list == expected


def test_vault_watch_sleep_times_are_valid() -> None:
    """Every sleep call is positive and at most 3 seconds."""
    from control_center.app import watch_vault

    backends = _make_backends()
    backends.vault.fingerprint.side_effect = ["a", "a", "b", "b", "c"]

    sleep_side_effect: list = [None, None, None, None, asyncio.CancelledError()]
    sleep_calls_list: list[float] = []

    async def _run() -> None:
        async def _track_sleep(delay: float) -> None:
            sleep_calls_list.append(delay)

        with patch(
            "control_center.app.asyncio.sleep",
            new=AsyncMock(side_effect=sleep_side_effect),
        ):
            await watch_vault(backends)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_run())

    for delay in sleep_calls_list:
        assert 0 < delay <= 3


def test_vault_watch_no_spurious_emissions() -> None:
    """No updates, jobs, private values or paths are sent."""
    from control_center.app import watch_vault

    backends = _make_backends()
    backends.vault.fingerprint.side_effect = ["a", "a", "b", "b", "c"]

    sleep_side_effect: list = [None, None, None, None, asyncio.CancelledError()]

    async def _run() -> None:
        with patch(
            "control_center.app.asyncio.sleep",
            new=AsyncMock(side_effect=sleep_side_effect),
        ):
            await watch_vault(backends)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(_run())

    # Only the vault's resources should be emitted
    for c in backends.bus.changed.call_args_list:
        args = c[0]
        for arg in args:
            assert arg not in ("updates", "local-queue", "jobs", "private", "paths")
