"""Tests for watch_updates today notification on queue changes.

Verifies that queue changes also refresh the live Today alert list by
including "today" in the changed notification alongside "local-queue".
"""

import asyncio

from control_center.app import watch_updates


class _StopIteration(Exception):
    """Private exception to terminate the watch_updates loop deterministically."""


def _make_backends(releases_fp, queue_fp, bus) -> None:
    """Return a Backends dataclass with stubbed services.

    Args:
        releases_fp: A callable returning the releases fingerprint.
        queue_fp: A callable returning the local_queue fingerprint.
        bus: An EventBus-like object with a ``changed`` method.
    """
    from control_center.backends.protocols import Backends

    _stub = type("_Stub", (), {})

    class _FingerPrinter:
        """A stub that returns a fingerprint from a callable."""

        def __init__(self, fp) -> None:
            self._fp = fp

        def fingerprint(self) -> str:
            return self._fp()

    backends = Backends(
        gate=_stub(),
        engine=_stub(),
        status=_stub(),
        chat=_stub(),
        memory=_stub(),
        releases=_FingerPrinter(releases_fp),
        bus=bus,
        local_queue=_FingerPrinter(queue_fp),
        personas=_stub(),
        vault=_stub(),
        ideas=_stub(),
        requests=_stub(),
        vault_jobs=_stub(),
        media=_stub(),
        finder=_stub(),
        speech=_stub(),
    )
    return backends


def test_queue_change_includes_today_in_notification() -> None:
    """When only the queue marker changes the notification must include both local-queue and today."""
    calls: list[list[str]] = []

    class _Recorder:
        def changed(self, *resources: str) -> None:
            calls.append(list(resources))

    recorder = _Recorder()
    release_seen = False
    queue_counter = [0]

    def releases_fp() -> str:
        nonlocal release_seen
        if not release_seen:
            release_seen = True
            return "v1"
        return "v1"

    def queue_fp() -> str:
        queue_counter[0] += 1
        if queue_counter[0] == 1:
            return "q1"
        return "q2"

    backends = _make_backends(releases_fp, queue_fp, recorder)

    sleep_count = [0]

    async def _patched_sleep(delay: float) -> None:
        sleep_count[0] += 1
        if sleep_count[0] >= 2:
            raise _StopIteration("done")

    original_sleep = asyncio.sleep

    async def _run() -> None:
        asyncio.sleep = _patched_sleep
        try:
            await watch_updates(backends)
        except _StopIteration:
            pass
        finally:
            asyncio.sleep = original_sleep

    asyncio.run(_run())

    # After the first loop: releases fingerprint didn't change.
    # Queue fingerprint changed from q1 to q2.
    # The changed call should include both "local-queue" and "today".
    assert len(calls) >= 1
    last_call = calls[-1]
    assert "local-queue" in last_call
    assert "today" in last_call


def test_unchanged_marker_does_nothing() -> None:
    """An unchanged marker must do nothing."""
    calls: list[list[str]] = []

    class _Recorder:
        def changed(self, *resources: str) -> None:
            calls.append(list(resources))

    recorder = _Recorder()

    def releases_fp() -> str:
        return "v1"

    def queue_fp() -> str:
        return "q1"

    backends = _make_backends(releases_fp, queue_fp, recorder)

    sleep_count = [0]

    async def _patched_sleep(delay: float) -> None:
        sleep_count[0] += 1
        if sleep_count[0] >= 2:
            raise _StopIteration("done")

    original_sleep = asyncio.sleep

    async def _run() -> None:
        asyncio.sleep = _patched_sleep
        try:
            await watch_updates(backends)
        except _StopIteration:
            pass
        finally:
            asyncio.sleep = original_sleep

    asyncio.run(_run())

    assert len(calls) == 0


def test_release_only_uses_updates_not_today() -> None:
    """Release-only events still use updates and not today."""
    calls: list[list[str]] = []

    class _Recorder:
        def changed(self, *resources: str) -> None:
            calls.append(list(resources))

    recorder = _Recorder()
    release_counter = [0]

    def releases_fp() -> str:
        release_counter[0] += 1
        if release_counter[0] == 1:
            return "v1"
        return "v2"

    def queue_fp() -> str:
        return "q1"

    backends = _make_backends(releases_fp, queue_fp, recorder)

    sleep_count = [0]

    async def _patched_sleep(delay: float) -> None:
        sleep_count[0] += 1
        if sleep_count[0] >= 2:
            raise _StopIteration("done")

    original_sleep = asyncio.sleep

    async def _run() -> None:
        asyncio.sleep = _patched_sleep
        try:
            await watch_updates(backends)
        except _StopIteration:
            pass
        finally:
            asyncio.sleep = original_sleep

    asyncio.run(_run())

    # Only the release changed, so only "updates" should be in the call.
    assert len(calls) >= 1
    last_call = calls[-1]
    assert "updates" in last_call
    assert "today" not in last_call
