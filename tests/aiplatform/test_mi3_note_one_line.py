"""Tests for image_note model and created validation (mi3)."""

from datetime import UTC, datetime, timedelta, tzinfo

import pytest

from aiplatform.inference.image_jobs import ImageRequest
from aiplatform.inference.image_note import image_note


def _make_request(prompt: str = "a cat") -> ImageRequest:
    return ImageRequest(
        prompt=prompt,
        width=1024,
        height=1024,
        steps=4,
        seed=42,
        workspace="test",
        data_class="public",
        requested_by="dev",
    )


class NoneOffsetTzinfo(tzinfo):
    """A tzinfo subclass whose utcoffset always returns None."""

    def utcoffset(self, dt):
        """Return None."""
        return None

    def tzname(self, dt):
        """Return tz name."""
        return "None"

    def dst(self, dt):
        """Return None."""
        return None


@pytest.mark.parametrize(
    "model",
    ["", "  ", "a\nb", "a\rb", "a\u2028b", "a\u0085b", "a\tb"],
)
def test_model_rejects_invalid(model: str) -> None:
    """Model names that are empty/whitespace or contain non-printable chars raise ValueError."""
    with pytest.raises(ValueError, match="model"):
        image_note(
            _make_request("a cat"),
            model=model,
            created=datetime(2026, 1, 15, 10, 30, 45, tzinfo=UTC),
            seed=7,
        )


def test_created_with_none_utcoffset_raises() -> None:
    """A created datetime whose tzinfo.utcoffset returns None raises ValueError."""
    with pytest.raises(ValueError, match="timezone-aware"):
        image_note(
            _make_request("a cat"),
            model="FLUX.1 schnell",
            created=datetime(2026, 1, 15, 10, 30, 45, tzinfo=NoneOffsetTzinfo()),
            seed=7,
        )


def test_full_note_output() -> None:
    """The whole note, compared as one string, for the given inputs."""

    # Create a proper timezone with +05:30 offset
    class FixedOffset(tzinfo):
        def __init__(self, offset):
            self._offset = offset

        def utcoffset(self, dt):
            return self._offset

        def tzname(self, dt):
            return "+05:30"

        def dst(self, dt):
            return None

    created = datetime(2026, 1, 15, 1, 10, 45, tzinfo=FixedOffset(timedelta(hours=5, minutes=30)))

    expected = (
        "---\n"
        "type: note\n"
        "updated: 2026-01-14T19:40:00+00:00\n"
        "---\n"
        "# Generated image\n"
        "Model: FLUX.1 schnell\n"
        "Seed: 7\n"
        "Created: 2026-01-15T01:10:45+05:30\n"
        "\n"
        "a cat"
    )

    result = image_note(
        _make_request("a cat"),
        model="FLUX.1 schnell",
        created=created,
        seed=7,
    )

    assert result == expected
