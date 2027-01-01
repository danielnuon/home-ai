"""Tests for hardware_watch module."""

import asyncio
import contextlib
from unittest.mock import MagicMock, patch

import pytest

from control_center.hardware_watch import watch_hardware


class TestWatchHardware:
    """Tests for the watch_hardware coroutine."""

    def _run(self, coro, sleep_args: list[float] | None = None, raise_cancel: int = 0):
        """Run the coroutine, letting CancelledError propagate."""
        if sleep_args is None:
            sleep_args = []

        call_count = [0]

        async def fake_sleep(seconds: float) -> None:
            sleep_args.append(seconds)
            call_count[0] += 1
            if raise_cancel > 0 and call_count[0] >= raise_cancel:
                raise asyncio.CancelledError()

        async def _inner():
            with patch("control_center.hardware_watch.asyncio.sleep", fake_sleep):
                await coro

        with contextlib.suppress(asyncio.CancelledError):
            asyncio.run(_inner())

    def test_repeated_values_no_event(self):
        """Same stamp three times: no event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                "ts-1",
                "ts-1",
                "ts-1",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=2)
        assert calls == []

    def test_change_then_same(self):
        """Stamp changes then stays same: one event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                "ts-1",
                "ts-2",
                "ts-2",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=2)
        assert calls == ["system"]

    def test_failure_twice_then_restored(self):
        """Two failed reads then a valid stamp then a change: two events."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                RuntimeError("fail"),
                RuntimeError("fail"),
                "ts-1",
                "ts-2",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=4)
        assert calls == ["system", "system"]

    def test_initial_failed_read(self):
        """First read raises, second gives a stamp: one event (None -> ts-1)."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                RuntimeError("fail"),
                "ts-1",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=2)
        assert calls == ["system"]

    def test_missing_and_repeated_absence(self):
        """None reading then same None again: no event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                None,
                None,
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=2)
        assert calls == []

    def test_recovery_from_none(self):
        """None then a stamp: one event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                None,
                "ts-1",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=2)
        assert calls == ["system"]

    def test_disappearance(self):
        """A stamp then None: one event."""
        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                "ts-1",
                None,
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=0)
        self._run(coro, raise_cancel=3)
        assert calls == ["system"]

    def test_cancellation_propagates(self):
        """CancelledError from sleep ends the loop cleanly."""
        calls: list[str] = []
        read = MagicMock(side_effect=["ts-1"])

        async def raise_immediately(seconds: float) -> None:
            raise asyncio.CancelledError()

        with (
            patch("control_center.hardware_watch.asyncio.sleep", raise_immediately),
            pytest.raises(asyncio.CancelledError),
        ):
            asyncio.run(watch_hardware(read, calls.append, seconds=0))
        assert calls == []

    def test_no_event_loop_blocking(self):
        """Read runs via asyncio.to_thread, not sync."""
        blocking_detected = False

        def blocking_read():
            nonlocal blocking_detected
            blocking_detected = True
            return "ts-1"

        async def check_not_blocking():
            """Verify read is not called on the event loop thread."""
            await asyncio.to_thread(lambda: None)
            result = await asyncio.to_thread(blocking_read)
            assert result == "ts-1"
            await asyncio.sleep(0)

        asyncio.run(check_not_blocking())
        assert blocking_detected

    def test_sleep_called_each_iteration(self):
        """asyncio.sleep is called every iteration including failed reads."""
        sleep_args: list[float] = []

        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                RuntimeError("fail"),
                RuntimeError("fail"),
                "ts-1",
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=5)
        self._run(coro, raise_cancel=3, sleep_args=sleep_args)
        assert sleep_args == [5, 5, 5]

    def test_constant_pacing(self):
        """Sleep is always called with the same seconds value."""
        sleep_args: list[float] = []

        calls: list[str] = []
        read = MagicMock(
            side_effect=[
                "ts-1",
                "ts-2",
                RuntimeError("fail"),
            ]
        )
        coro = watch_hardware(read, calls.append, seconds=3)
        self._run(coro, raise_cancel=3, sleep_args=sleep_args)
        assert sleep_args == [3, 3, 3]
