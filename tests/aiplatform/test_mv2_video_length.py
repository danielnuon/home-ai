"""Tests for video_probe.qualifies and choose — video length checks."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/hardware-acceptance"))
video_probe = importlib.import_module("video_probe")


def _qual_sample(
    seconds: int = 5,
    height: int = 720,
    wall_s: float = 120.0,
) -> tuple[str, int, int, float, list[str], str, bool]:
    """Build a sample tuple with defaults."""
    return ("model-a", seconds, height, wall_s, ["normal"], "L", True)


class TestQualifies:
    """Parametrized tests for qualifies with various (seconds, height) combos."""

    @pytest.mark.parametrize(
        ("seconds", "height", "expected"),
        [
            # 720p: only 5 is valid
            (5, 720, True),
            (-1, 720, False),
            (0, 720, False),
            (1, 720, False),
            (4, 720, False),
            (6, 720, False),
            # 480p: 3, 4, 5 are valid
            (3, 480, True),
            (4, 480, True),
            (5, 480, True),
            # 480p: 0, 2, 6 are invalid
            (0, 480, False),
            (2, 480, False),
            (6, 480, False),
        ],
    )
    def test_qualifies(self, seconds: int, height: int, expected: bool) -> None:
        """Validate qualifies for all (seconds, height) combinations."""
        sample = _qual_sample(seconds=seconds, height=height)
        result = video_probe.qualifies(
            sample[1], sample[2], sample[3], sample[4], sample[5], sample[6]
        )
        assert result is expected, (
            f"qualifies(seconds={seconds}, height={height}) expected {expected}, got {result}"
        )


class TestChoose:
    """Tests for choose — primary video tier selection."""

    def test_choose_720p_prefers_valid_length(self) -> None:
        """Choose a 5-second 720p clip over a 1-second 720p clip."""
        sample1 = _qual_sample(seconds=1, height=720, wall_s=1.0)
        sample2 = _qual_sample(seconds=5, height=720, wall_s=9000.0)
        result = video_probe.choose([sample1, sample2])
        assert result == (sample2[0], sample2[1], sample2[2])

    def test_choose_only_blank_model(self) -> None:
        """Choose with only a sample of model '  ' returns None."""
        sample: tuple[str, int, int, float, list[str], str, bool] = (
            "  ",
            5,
            720,
            120.0,
            ["normal"],
            "L",
            True,
        )
        result = video_probe.choose([sample])
        assert result is None

    def test_choose_480p_slower_then_faster(self) -> None:
        """Choose the faster 480p sample when slower comes first."""
        sample_slow = _qual_sample(seconds=3, height=480, wall_s=100.0)
        sample_fast = _qual_sample(seconds=3, height=480, wall_s=10.0)
        result = video_probe.choose([sample_slow, sample_fast])
        assert result == (sample_fast[0], sample_fast[1], sample_fast[2])

    def test_choose_480p_faster_then_slower(self) -> None:
        """Choose the faster 480p sample when faster comes first."""
        sample_slow = _qual_sample(seconds=3, height=480, wall_s=100.0)
        sample_fast = _qual_sample(seconds=3, height=480, wall_s=10.0)
        result = video_probe.choose([sample_fast, sample_slow])
        assert result == (sample_fast[0], sample_fast[1], sample_fast[2])
