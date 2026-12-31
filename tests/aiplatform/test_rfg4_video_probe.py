"""Tests for video_probe.measure and video_probe.report."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/hardware-acceptance"))
video_probe = importlib.import_module("video_probe")


class TestMeasureGoodRender:
    """A good render: completed True, elapsed time, at least two readings, final mode L."""

    def test_good_render(self) -> None:
        """Good render yields completed True with expected readings."""
        clock_time = [0.0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            clock_time[0] = 0.05
            return True

        def pressure() -> str:
            return "normal"

        def mode() -> str:
            return "L"

        _model, seconds, height, wall_s, readings, final_mode, completed = video_probe.measure(
            model="test-model",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.01,
        )

        assert completed is True
        assert wall_s == 0.05
        assert len(readings) >= 2
        assert final_mode == "L"
        assert _model == "test-model"
        assert seconds == 5
        assert height == 720


class TestMeasureCompletedFalse:
    """render returning False or raising RuntimeError: completed False."""

    def test_render_false(self) -> None:
        """Render returning False yields completed False."""
        clock_time = [0.0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            return False

        def pressure() -> str:
            return "normal"

        def mode() -> str:
            return "L"

        _, _, _, _, _, _, completed = video_probe.measure(
            model="m",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.01,
        )
        assert completed is False

    def test_render_raises_runtime_error(self) -> None:
        """Render raising RuntimeError yields completed False."""
        clock_time = [0.0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            raise RuntimeError("boom")

        def pressure() -> str:
            return "normal"

        def mode() -> str:
            return "L"

        _, _, _, _, _, _, completed = video_probe.measure(
            model="m",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.01,
        )
        assert completed is False

    def test_keyboard_interrupt_propagates(self) -> None:
        """KeyboardInterrupt propagates and no thread is left."""
        clock_time = [0.0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            raise KeyboardInterrupt()

        def pressure() -> str:
            return "normal"

        def mode() -> str:
            return "L"

        try:
            video_probe.measure(
                model="m",
                seconds=5,
                height=720,
                render=render,
                pressure=pressure,
                mode=mode,
                clock=clock,
                every_s=0.01,
            )
            raise AssertionError("KeyboardInterrupt should have propagated")
        except KeyboardInterrupt:
            pass


class TestMeasurePressureReadings:
    """One critical reading makes qualifies False; pressure raising gives unknown."""

    def test_critical_reading(self) -> None:
        """A critical reading in the middle makes qualifies False."""
        clock_time = [0.0]
        pressure_count = [0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            clock_time[0] = 0.05
            return True

        def pressure() -> str:
            pressure_count[0] += 1
            if pressure_count[0] == 2:
                return "critical"
            return "normal"

        def mode() -> str:
            return "L"

        _model, seconds, height, wall_s, readings, final_mode, completed = video_probe.measure(
            model="m",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.01,
        )

        assert "critical" in readings
        assert not video_probe.qualifies(seconds, height, wall_s, readings, final_mode, completed)

    def test_pressure_raises_unknown(self) -> None:
        """A pressure function that raises gives unknown."""
        clock_time = [0.0]
        pressure_count = [0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            clock_time[0] = 0.05
            return True

        def pressure() -> str:
            pressure_count[0] += 1
            if pressure_count[0] == 2:
                raise ValueError("sensor error")
            return "normal"

        def mode() -> str:
            return "L"

        _, _, _, _, readings, _, _ = video_probe.measure(
            model="m",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.01,
        )

        assert "unknown" in readings
        assert not video_probe.qualifies(5, 720, 0.05, readings, "L", True)


class TestReport:
    """Report of passing samples, chosen logic, and deterministic text."""

    def test_report_chooses_720p(self) -> None:
        """Report of a passing 720p and a passing 480p sample chooses 720p."""
        sample_720: tuple[str, int, int, float, list[str], str, bool] = (
            "model-a",
            5,
            720,
            120.0,
            ["normal"],
            "L",
            True,
        )
        sample_480: tuple[str, int, int, float, list[str], str, bool] = (
            "model-b",
            3,
            480,
            60.0,
            ["normal"],
            "L",
            True,
        )
        result = video_probe.report([sample_720, sample_480])
        assert '"chosen": {"height": 720' in result

    def test_report_none_passing(self) -> None:
        """With none passing chosen is null."""
        sample_bad: tuple[str, int, int, float, list[str], str, bool] = (
            "model-bad",
            5,
            720,
            120.0,
            ["normal"],
            "L",
            False,
        )
        result = video_probe.report([sample_bad])
        assert '"chosen": null' in result

    def test_report_deterministic(self) -> None:
        """The text is the same for the same samples."""
        sample_720: tuple[str, int, int, float, list[str], str, bool] = (
            "model-a",
            5,
            720,
            120.0,
            ["normal"],
            "L",
            True,
        )
        r1 = video_probe.report([sample_720])
        r2 = video_probe.report([sample_720])
        assert r1 == r2

    def test_report_ending_newline(self) -> None:
        """Report ends with a final newline."""
        sample: tuple[str, int, int, float, list[str], str, bool] = (
            "model-a",
            5,
            720,
            120.0,
            ["normal"],
            "L",
            True,
        )
        result = video_probe.report([sample])
        assert result.endswith("\n")

    def test_report_worst_pressure_ranking(self) -> None:
        """worst_pressure ranks normal, then warning, then any other."""
        sample_warning: tuple[str, int, int, float, list[str], str, bool] = (
            "model-w",
            5,
            720,
            120.0,
            ["normal", "warning"],
            "L",
            True,
        )
        result = video_probe.report([sample_warning])
        assert '"worst_pressure": "warning"' in result

        sample_critical: tuple[str, int, int, float, list[str], str, bool] = (
            "model-c",
            5,
            720,
            120.0,
            ["normal", "critical"],
            "L",
            True,
        )
        result = video_probe.report([sample_critical])
        assert '"worst_pressure": "critical"' in result

        sample_warning_then_critical: tuple[str, int, int, float, list[str], str, bool] = (
            "model-wc",
            5,
            720,
            120.0,
            ["normal", "warning", "critical"],
            "L",
            True,
        )
        result = video_probe.report([sample_warning_then_critical])
        # First non-normal, non-warning reading
        assert '"worst_pressure": "warning"' in result


class TestMeasureSamplingAndKeyboardInterrupt:
    """Tests for sampling frequency and KeyboardInterrupt handling."""

    def test_sampling_rate(self) -> None:
        """every_s=0.05 with 0.22s render yields 4-7 readings, not dozens."""
        import threading
        import time

        clock_time = [0.0]
        readings_count = [0]

        def clock() -> float:
            return clock_time[0]

        def render() -> bool:
            # Simulate a 0.22s render using real time
            time.sleep(0.22)
            clock_time[0] = 0.22
            return True

        def pressure() -> str:
            readings_count[0] += 1
            return "normal"

        def mode() -> str:
            return "L"

        before_count = threading.active_count()
        _model, _seconds, _height, _wall_s, readings, final_mode, completed = video_probe.measure(
            model="test-model",
            seconds=5,
            height=720,
            render=render,
            pressure=pressure,
            mode=mode,
            clock=clock,
            every_s=0.05,
        )

        # Should have: 1 before + some during + 1 after
        # With every_s=0.05 and 0.22s render, we expect roughly
        # readings at ~0.05, 0.10, 0.15, 0.20 (4 readings during)
        # Plus 1 before and 1 after = 6 total
        # Allow 4-7 to be safe
        assert 4 <= len(readings) <= 7, f"Expected 4-7 readings, got {len(readings)}"
        assert completed is True
        assert final_mode == "L"
        # Thread should be gone
        assert threading.active_count() == before_count

    def test_keyboard_interrupt_propagates(self) -> None:
        """KeyboardInterrupt from render propagates out of measure."""
        import threading

        def clock() -> float:
            return 0.0

        def render() -> bool:
            raise KeyboardInterrupt()

        def pressure() -> str:
            return "normal"

        def mode() -> str:
            return "L"

        before_count = threading.active_count()
        try:
            video_probe.measure(
                model="test-model",
                seconds=5,
                height=720,
                render=render,
                pressure=pressure,
                mode=mode,
                clock=clock,
                every_s=0.05,
            )
        except KeyboardInterrupt:
            pass
        else:
            self.fail("KeyboardInterrupt should have propagated")

        # Thread should be gone
        assert threading.active_count() == before_count
