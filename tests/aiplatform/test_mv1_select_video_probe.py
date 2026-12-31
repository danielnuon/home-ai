"""Tests for video_probe.choose — primary video tier selection."""

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/hardware-acceptance"))
video_probe = importlib.import_module("video_probe")

_QUAL = ("model-a", 5, 720, 120.0, ["normal"], "L", True)
_QUAL_480 = ("model-b", 3, 480, 60.0, ["normal"], "L", True)
_QUAL_480_FAST = ("model-c", 3, 480, 30.0, ["normal"], "L", True)
_NOT_QUAL = ("model-d", 5, 720, 120.0, ["normal"], "L", False)
_BLANK = ("", 5, 720, 120.0, ["normal"], "L", True)


def _make_sample(
    model: str = "model-a",
    height: int = 720,
    wall_s: float = 120.0,
) -> tuple[str, int, int, float, list[str], str, bool]:
    """Build a sample tuple with defaults."""
    return (model, 5, height, wall_s, ["normal"], "L", True)


class TestChooseEmpty:
    """Empty input returns None."""

    def test_empty_list(self) -> None:
        """Empty list yields None."""
        assert video_probe.choose([]) is None

    def test_empty_generator(self) -> None:
        """Empty generator yields None."""
        assert video_probe.choose(iter([])) is None


class TestChooseNoQualifier:
    """No qualifying sample returns None."""

    def test_all_fail_qualifies(self) -> None:
        """All samples fail qualifies check."""
        samples = [_NOT_QUAL, _NOT_QUAL]
        assert video_probe.choose(samples) is None


class TestChooseBlankCandidate:
    """Blank model names are ignored."""

    def test_only_blank_model(self) -> None:
        """Only blank model name yields None."""
        assert video_probe.choose([_BLANK]) is None

    def test_blank_with_qualifying(self) -> None:
        """Blank model is skipped, qualifying model is chosen."""
        samples = [_BLANK, _QUAL]
        assert video_probe.choose(samples) == ("model-a", 5, 720)


class TestChoosePrimaryPreference:
    """720p is preferred over 480p."""

    def test_qualifying_720p_wins_over_480p(self) -> None:
        """Qualifying 720p beats faster 480p."""
        samples = [_QUAL_480_FAST, _QUAL]
        assert video_probe.choose(samples) == ("model-a", 5, 720)

    def test_faster_primary(self) -> None:
        """Faster 720p wins over slower 720p."""
        fast = _make_sample(model="fast", wall_s=50.0)
        slow = _make_sample(model="slow", wall_s=200.0)
        assert video_probe.choose([slow, fast]) == ("fast", 5, 720)


class TestChooseLexicalTies:
    """Lexical model id breaks ties."""

    def test_lexical_tiebreaker(self) -> None:
        """Same height and wall_s: lexical model id wins."""
        a = _make_sample(model="alpha", wall_s=100.0)
        b = _make_sample(model="beta", wall_s=100.0)
        assert video_probe.choose([b, a]) == ("alpha", 5, 720)


class TestChooseSingleUseIterator:
    """Single-use iterator is consumed correctly."""

    def test_generator_consumed_once(self) -> None:
        """Generator input is consumed without re-iteration."""

        def gen():
            yield _QUAL
            yield _QUAL_480

        assert video_probe.choose(gen()) == ("model-a", 5, 720)


class TestChooseFastestFallback:
    """Fastest fallback losing to a qualifying primary."""

    def test_faster_fallback_loses(self) -> None:
        """A faster 480p fallback loses to a qualifying 720p primary."""
        fast_480 = _make_sample(model="fast-fallback", height=480, wall_s=10.0)
        slow_720 = _make_sample(model="slow-primary", height=720, wall_s=500.0)
        assert video_probe.choose([fast_480, slow_720]) == ("slow-primary", 5, 720)
