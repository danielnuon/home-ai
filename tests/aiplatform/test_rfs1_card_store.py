"""Tests for the card store: serialisation, deserialization, and atomic save."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aiplatform.inference.families import Family
from aiplatform.inference.selector.bench import Card
from aiplatform.inference.selector.store import (
    MAX_BYTES,
    cards_from_json,
    cards_to_json,
    save_cards,
)

# ── Hypothesis strategy ──────────────────────────────────────────────


def _valid_card_strategy() -> st.SearchStrategy[Card]:
    """Build a strategy that always produces valid cards."""
    return st.builds(
        Card,
        candidate=st.text(min_size=1),
        family=st.sampled_from(list(Family)),
        score=st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False),
        decode_tps=st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        prefill_tps=st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        errors=st.integers(min_value=0),
        engine=st.text(min_size=1),
        effective_context=st.integers(min_value=0),
        aggregate_tps=st.dictionaries(
            st.integers(min_value=1, max_value=64),
            st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        ),
        speculative_tps=st.dictionaries(
            st.text(min_size=1),
            st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        ),
        speculative_score=st.dictionaries(
            st.text(min_size=1),
            st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        ),
        reasoning_score=st.dictionaries(
            st.text(min_size=1),
            st.floats(min_value=0, allow_nan=False, allow_infinity=False),
        ),
        pass_at=st.dictionaries(
            st.integers(min_value=1, max_value=64),
            st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False),
        ),
        gpu_seconds_per_item=st.floats(min_value=0, allow_nan=False, allow_infinity=False),
    )


CARDS_STRATEGY = st.lists(_valid_card_strategy(), min_size=1, max_size=5)


# ── Helpers ──────────────────────────────────────────────────────────


def _make_card(**overrides: object) -> Card:
    """Create a Card with default values, overridden by *overrides*."""
    base: dict = {
        "candidate": "test-model",
        "family": Family.CODE,
        "score": 0.85,
        "decode_tps": 100.0,
        "prefill_tps": 50.0,
        "errors": 2,
        "engine": "mlx-lm",
        "effective_context": 8192,
        "aggregate_tps": {1: 100.0, 2: 180.0, 4: 250.0, 8: 300.0},
        "speculative_tps": {"off": 90.0, "prompt_lookup": 95.0},
        "speculative_score": {"off": 0.8, "prompt_lookup": 0.82},
        "reasoning_score": {"off": 0.8, "low": 0.85, "high": 0.9},
        "pass_at": {1: 0.9, 3: 0.95, 5: 0.97},
        "gpu_seconds_per_item": 2.5,
    }
    base.update(overrides)  # type: ignore[arg-type]
    return Card(**base)


def _default_card() -> Card:
    """Return a Card with all default values."""
    return Card(
        candidate="default-model",
        family=Family.EMBED,
        score=0.5,
        decode_tps=10.0,
    )


def _iso_time() -> str:
    """Return a valid ISO-8601 datetime string with offset."""
    return "2024-01-15T10:30:00+00:00"


# ── Round-trip tests ─────────────────────────────────────────────────


class TestRoundTrip:
    """Round-trip of cards through JSON."""

    def test_full_card_round_trip(self) -> None:
        """A card with every field set round-trips correctly."""
        card = _make_card()
        measured = _iso_time()

        json_str = cards_to_json([card], measured)
        loaded_cards, loaded_measured = cards_from_json(json_str)

        assert loaded_measured == measured
        assert len(loaded_cards) == 1
        loaded = loaded_cards[0]
        assert loaded == card
        # Verify int keys came back as ints
        assert all(isinstance(k, int) for k in loaded.aggregate_tps)
        assert all(isinstance(k, int) for k in loaded.pass_at)

    def test_default_card_round_trip(self) -> None:
        """A default card round-trips correctly."""
        card = _default_card()
        measured = _iso_time()

        json_str = cards_to_json([card], measured)
        loaded_cards, loaded_measured = cards_from_json(json_str)

        assert loaded_measured == measured
        assert len(loaded_cards) == 1
        assert loaded_cards[0] == card


# ── Hypothesis property-based test ───────────────────────────────────


@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
@given(cards=CARDS_STRATEGY)
def test_hypothesis_valid_cards_round_trip(cards: list[Card]) -> None:
    """Valid cards survive the round trip."""
    # Deduplicate cards by (candidate, family) to avoid duplicate errors
    seen: set[tuple[str, str]] = set()
    unique_cards: list[Card] = []
    for card in cards:
        key = (card.candidate, card.family.value)
        if key not in seen:
            seen.add(key)
            unique_cards.append(card)
    if not unique_cards:
        return
    measured = _iso_time()
    json_str = cards_to_json(unique_cards, measured)
    loaded_cards, loaded_measured = cards_from_json(json_str)
    assert loaded_measured == measured
    assert len(loaded_cards) == len(unique_cards)
    for orig, loaded in zip(unique_cards, loaded_cards, strict=True):
        assert orig == loaded
        # int keys must remain ints
        assert all(isinstance(k, int) for k in loaded.aggregate_tps)
        assert all(isinstance(k, int) for k in loaded.pass_at)


# ── Refusal tests ────────────────────────────────────────────────────


class TestRefusals:
    """One case per refusal condition."""

    def test_max_bytes_exceeded(self) -> None:
        """Text over MAX_BYTES raises ValueError."""
        large_text = '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": []}'
        # Pad to exceed MAX_BYTES
        padded = large_text + "x" * (MAX_BYTES + 1)
        with pytest.raises(ValueError, match="MAX_BYTES"):
            cards_from_json(padded)

    def test_wrong_version(self) -> None:
        """A different version raises ValueError."""
        text = '{"version": 2, "measured": "2024-01-15T10:30:00+00:00", "cards": []}'
        with pytest.raises(ValueError, match="Unsupported version"):
            cards_from_json(text)

    def test_version_true(self) -> None:
        """Version `true` (boolean) is refused."""
        text = '{"version": true, "measured": "2024-01-15T10:30:00+00:00", "cards": []}'
        with pytest.raises(ValueError, match="Unsupported version"):
            cards_from_json(text)

    def test_measured_no_offset(self) -> None:
        """A measured without timezone offset raises ValueError."""
        text = '{"version": 1, "measured": "2024-01-15T10:30:00", "cards": []}'
        with pytest.raises(ValueError, match="timezone offset"):
            cards_from_json(text)

    def test_measured_invalid(self) -> None:
        """A measured that is not an ISO time raises ValueError."""
        text = '{"version": 1, "measured": "not-a-date", "cards": []}'
        with pytest.raises(ValueError, match="ISO time"):
            cards_from_json(text)

    def test_missing_card_fields(self) -> None:
        """A card missing required fields raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": [{"candidate": "x"}]}'
        )
        with pytest.raises(ValueError, match="Missing card fields"):
            cards_from_json(text)

    def test_unknown_family(self) -> None:
        """An unknown family raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "UNKNOWN_FAMILY", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="Unknown family"):
            cards_from_json(text)

    def test_wrong_type_score_bool(self) -> None:
        """A boolean where a number belongs raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": true, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="must be a number, not bool"):
            cards_from_json(text)

    def test_nan_in_text(self) -> None:
        """NaN in the JSON text raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": NaN, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="NaN"):
            cards_from_json(text)

    def test_infinity_in_text(self) -> None:
        """Infinity in the JSON text raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": Infinity, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="infinite"):
            cards_from_json(text)

    def test_negative_number(self) -> None:
        """A negative number raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": -1.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="must not be negative"):
            cards_from_json(text)

    def test_score_out_of_range(self) -> None:
        """A score outside [0, 1] raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 1.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="between 0 and 1"):
            cards_from_json(text)

    def test_pass_at_out_of_range(self) -> None:
        """A pass_at rate outside [0, 1] raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {"1": 1.5}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="between 0 and 1"):
            cards_from_json(text)

    def test_non_positive_attempt(self) -> None:
        """A non-positive attempt count raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {"0": 0.5}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="must be positive"):
            cards_from_json(text)

    def test_duplicate_card(self) -> None:
        """Two cards for one candidate and family raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "dup", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0},'
            '{"candidate": "dup", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="Duplicate card"):
            cards_from_json(text)

    def test_non_positive_stream_count(self) -> None:
        """A non-positive stream count in aggregate_tps raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {"0": 100.0}, '
            '"speculative_tps": {}, "speculative_score": {}, "reasoning_score": {}, '
            '"pass_at": {}, "gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="must be positive"):
            cards_from_json(text)

    def test_unknown_extra_card_field(self) -> None:
        """A card with an unknown extra field raises ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, "pass_at": {}, '
            '"gpu_seconds_per_item": 1.0, "unknown_field": "bad"}]}'
        )
        with pytest.raises(ValueError, match="Unknown card fields"):
            cards_from_json(text)

    def test_card_not_object(self) -> None:
        """A card that is not an object raises ValueError."""
        text = '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": [5]}'
        with pytest.raises(ValueError, match="Card must be a JSON object"):
            cards_from_json(text)

    def test_huge_int_raises_value_error_decode_tps(self) -> None:
        """A huge integer such as 10**400 raises ValueError, not OverflowError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": ' + str(10**400) + ', "prefill_tps": 0, "errors": 0, '
            '"engine": "x", "effective_context": 0, "aggregate_tps": {}, '
            '"speculative_tps": {}, "speculative_score": {}, "reasoning_score": {}, '
            '"pass_at": {}, "gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="value too large"):
            cards_from_json(text)

    def test_non_canonical_key_pass_at(self) -> None:
        """Duplicate keys like '1' and '01' in pass_at raise ValueError."""
        text = (
            '{"version": 1, "measured": "2024-01-15T10:30:00+00:00", "cards": '
            '[{"candidate": "x", "family": "CODE", "score": 0.5, '
            '"decode_tps": 10.0, "prefill_tps": 0, "errors": 0, "engine": "x", '
            '"effective_context": 0, "aggregate_tps": {}, "speculative_tps": {}, '
            '"speculative_score": {}, "reasoning_score": {}, '
            '"pass_at": {"1": 0.1, "01": 0.9}, '
            '"gpu_seconds_per_item": 1.0}]}'
        )
        with pytest.raises(ValueError, match="not canonical"):
            cards_from_json(text)

    def test_deeply_nested_json_raises_value_error(self) -> None:
        """Deeply nested text raises ValueError; which one differs between Python versions."""
        text = "[" * 100_000
        with pytest.raises(ValueError, match="too deeply nested|Invalid JSON"):
            cards_from_json(text)


# ── save_cards tests ─────────────────────────────────────────────────


class TestSaveCards:
    """Tests for save_cards."""

    def test_save_cards_replaces_older_file(self, tmp_path: Path) -> None:
        """save_cards replaces an older file."""
        path = tmp_path / "cards.json"
        measured = _iso_time()
        card = _make_card()

        # Write initial content
        path.write_text('{"old": true}')

        save_cards(path, [card], measured)

        assert path.exists()
        loaded_cards, loaded_measured = cards_from_json(path.read_text())
        assert len(loaded_cards) == 1
        assert loaded_cards[0] == card
        assert loaded_measured == measured

    def test_os_replace_failure_preserves_old_file(self, tmp_path: Path) -> None:
        """When os.replace raises, the old file stays and no temp file is left."""
        path = tmp_path / "cards.json"
        measured = _iso_time()
        card = _make_card()

        # Write initial content
        old_content = '{"old": true}'
        path.write_text(old_content)

        with patch("aiplatform.inference.selector.store.os.replace") as mock_replace:
            mock_replace.side_effect = OSError("disk full")
            with pytest.raises(OSError, match="disk full"):
                save_cards(path, [card], measured)

        # Old file content must be preserved
        assert path.read_text() == old_content

        # No temporary file should be left
        for f in tmp_path.iterdir():
            assert not f.name.endswith(".tmp")
