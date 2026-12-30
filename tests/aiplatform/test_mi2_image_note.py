"""Tests for aiplatform.inference.image_note.image_note."""

from datetime import UTC, datetime

import pytest

from aiplatform.inference.image_jobs import ImageRequest
from aiplatform.inference.image_note import image_note
from aiplatform.vault.notes import split_front_matter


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


def _make_dt(offset_hours: int = 0) -> datetime:
    return datetime(2026, 1, 15, 10, 30, 45, tzinfo=UTC).replace(hour=10 + offset_hours)


# --- Happy path ---


def test_basic_note() -> None:
    """A valid request produces a note with front matter and body."""
    req = _make_request()
    dt = _make_dt()
    result = image_note(req, "FLUX.1-schnell", dt, 42)

    fm_values, body, _ = split_front_matter(result)
    assert fm_values["type"] == "note"
    assert "updated" in fm_values
    assert body.startswith("# Generated image")
    assert "Model: FLUX.1-schnell" in body
    assert "Seed: 42" in body
    assert "Created:" in body
    assert "a cat" in body


def test_front_matter_updated_is_utc_minute() -> None:
    """The updated field is truncated to the UTC minute."""
    req = _make_request()
    dt = datetime(2026, 1, 15, 10, 30, 45, tzinfo=UTC)
    result = image_note(req, "model", dt, 1)
    fm_values, _, _ = split_front_matter(result)
    updated = fm_values["updated"]
    assert ":30:00" in updated
    assert ":45" not in updated


def test_prompt_with_front_matter_tokens_stays_in_body() -> None:
    """Prompt containing --- or key: value stays in body, not metadata."""
    req = _make_request(prompt="---\ntype: hidden\n---")
    dt = _make_dt()
    result = image_note(req, "model", dt, 1)
    fm_values, body, _ = split_front_matter(result)
    assert "type" not in fm_values or fm_values["type"] == "note"
    assert "---" in body
    assert "type: hidden" in body


# --- Validation errors ---


def test_naive_created_raises() -> None:
    """A naive datetime raises ValueError."""
    req = _make_request()
    naive = datetime(2026, 1, 15, 10, 30)
    with pytest.raises(ValueError, match="timezone-aware"):
        image_note(req, "model", naive, 1)


def test_blank_model_raises() -> None:
    """A blank model raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="model"):
        image_note(req, "", dt, 1)


def test_multiline_model_raises() -> None:
    """A multiline model raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="model"):
        image_note(req, "model\nline2", dt, 1)


def test_non_int_seed_raises() -> None:
    """A non-integer seed raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="seed"):
        image_note(req, "model", dt, 1.5)  # type: ignore[arg-type]


def test_bool_seed_raises() -> None:
    """A boolean seed raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="seed"):
        image_note(req, "model", dt, True)  # type: ignore[arg-type]


def test_seed_out_of_range_low_raises() -> None:
    """A negative seed raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="seed"):
        image_note(req, "model", dt, -1)


def test_seed_out_of_range_high_raises() -> None:
    """A seed above SEED_MAX raises ValueError."""
    req = _make_request()
    dt = _make_dt()
    with pytest.raises(ValueError, match="seed"):
        image_note(req, "model", dt, 2**32)


def test_seed_zero_is_valid() -> None:
    """Seed 0 is accepted."""
    req = _make_request()
    dt = _make_dt()
    result = image_note(req, "model", dt, 0)
    _fm_values, body, _ = split_front_matter(result)
    assert "Seed: 0" in body


def test_seed_max_is_valid() -> None:
    """Seed at SEED_MAX is accepted."""
    from aiplatform.inference.image_jobs import SEED_MAX

    req = _make_request()
    dt = _make_dt()
    result = image_note(req, "model", dt, SEED_MAX)
    _fm_values, body, _ = split_front_matter(result)
    assert f"Seed: {SEED_MAX}" in body


def test_offset_aware_timestamp_in_body() -> None:
    """The body contains an offset-aware ISO timestamp."""
    req = _make_request()
    dt = datetime(2026, 1, 15, 10, 30, 45, tzinfo=UTC)
    result = image_note(req, "model", dt, 1)
    _, body, _ = split_front_matter(result)
    assert "+00:00" in body or "Z" in body or "+" in body.split("Created:")[1].split("\n")[0]


def test_no_filenames_or_links() -> None:
    """The output contains no filenames, links, or file writes."""
    req = _make_request()
    dt = _make_dt()
    result = image_note(req, "model", dt, 1)
    assert "http://" not in result
    assert "https://" not in result
    assert ".png" not in result
    assert ".jpg" not in result
