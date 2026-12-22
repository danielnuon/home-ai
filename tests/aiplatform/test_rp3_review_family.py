"""Tests for review_choice: independent REVIEW candidate selection.

Covers ranking, tie speed, a failed hardware gate, a non-REVIEW card,
blank origin, missing entry, matching origin differing only by case,
fallback to qwen3.6-27b, and no eligible model.
"""

import importlib
import sys
from pathlib import Path

import pytest

from aiplatform.inference.families import Family
from aiplatform.inference.selector.bench import Card
from aiplatform.inference.selector.candidates import Candidate

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
replay = importlib.import_module("replay")


def _candidate(name: str, family_of_origin: str) -> Candidate:
    return Candidate(
        name=name,
        repo=f"pub/{name}",
        revision="abc123",
        quant="4bit",
        family_of_origin=family_of_origin,
        license="MIT",
        size_gb=10.0,
        kv_bytes_per_token=1024,
    )


def _review_card(candidate: str, score: float, decode_tps: float, errors: int = 0) -> Card:
    return Card(
        candidate=candidate,
        family=Family.REVIEW,
        score=score,
        decode_tps=decode_tps,
        errors=errors,
    )


def _non_review_card(candidate: str) -> Card:
    return Card(
        candidate=candidate,
        family=Family.CODE,
        score=0.9,
        decode_tps=50.0,
        errors=0,
    )


class TestReviewChoiceRanking:
    """Best score card is chosen first."""

    def test_best_score_wins(self) -> None:
        """The highest-scored eligible REVIEW card is returned."""
        catalog = {
            "model-a": _candidate("model-a", "gpt"),
            "model-b": _candidate("model-b", "claude"),
        }
        cards = [
            _review_card("model-b", score=0.8, decode_tps=30.0),
            _review_card("model-a", score=0.9, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "model-b"


class TestReviewChoiceTieSpeed:
    """Ties in score are broken by decode_tps (faster first)."""

    def test_tie_speed_breaks(self) -> None:
        """Equal scores: higher decode_tps wins."""
        catalog = {
            "fast": _candidate("fast", "gpt"),
            "slow": _candidate("slow", "claude"),
        }
        cards = [
            _review_card("slow", score=0.9, decode_tps=20.0),
            _review_card("fast", score=0.9, decode_tps=40.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "slow"


class TestReviewChoiceFailedGate:
    """Cards with errors fail the hardware gate."""

    def test_errors_fail_gate(self) -> None:
        """A card with errors is excluded from eligible."""
        catalog = {
            "bad": _candidate("bad", "gpt"),
            "good": _candidate("good", "claude"),
        }
        cards = [
            _review_card("bad", score=0.99, decode_tps=100.0, errors=1),
            _review_card("good", score=0.5, decode_tps=15.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "good"


class TestReviewChoiceNonReviewCard:
    """Non-REVIEW cards are excluded from eligible."""

    def test_non_review_excluded(self) -> None:
        """A CODE card is not considered for REVIEW selection."""
        catalog = {
            "code-card": _candidate("code-card", "gpt"),
            "review-card": _candidate("review-card", "claude"),
        }
        cards = [
            _non_review_card("code-card"),
            _review_card("review-card", score=0.7, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "review-card"


class TestReviewChoiceBlankOrigin:
    """Blank coder_origin raises ValueError."""

    def test_blank_origin_raises(self) -> None:
        """Empty string coder_origin raises ValueError."""
        catalog = {"m": _candidate("m", "gpt")}
        cards = [_review_card("m", score=0.7, decode_tps=20.0)]
        with pytest.raises(ValueError, match="blank"):
            replay.review_choice(cards, catalog, "")

    def test_whitespace_origin_raises(self) -> None:
        """Whitespace-only coder_origin raises ValueError."""
        catalog = {"m": _candidate("m", "gpt")}
        cards = [_review_card("m", score=0.7, decode_tps=20.0)]
        with pytest.raises(ValueError, match="blank"):
            replay.review_choice(cards, catalog, "   ")


class TestReviewChoiceMissingEntry:
    """Missing catalog entry for a REVIEW card raises ValueError."""

    def test_missing_catalog_entry_raises(self) -> None:
        """A card referencing a missing catalog entry raises ValueError."""
        catalog = {}
        cards = [_review_card("missing", score=0.7, decode_tps=20.0)]
        with pytest.raises(ValueError, match="missing catalog entry"):
            replay.review_choice(cards, catalog, "gpt")


class TestReviewChoiceMatchingOrigin:
    """Matching origin (case-insensitive) is skipped."""

    def test_matching_origin_skipped(self) -> None:
        """Cards with matching origin are skipped."""
        catalog = {
            "same": _candidate("same", "gpt"),
            "other": _candidate("other", "claude"),
        }
        cards = [
            _review_card("same", score=0.9, decode_tps=30.0),
            _review_card("other", score=0.8, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "other"

    def test_case_insensitive_match(self) -> None:
        """Origin differing only by case is treated as matching."""
        catalog = {
            "upper": _candidate("upper", "GPT"),
            "lower": _candidate("lower", "claude"),
        }
        cards = [
            _review_card("upper", score=0.9, decode_tps=30.0),
            _review_card("lower", score=0.8, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "lower"


class TestReviewChoiceFallback:
    """Fallback to qwen3.6-27b when no independent candidate qualifies."""

    def test_fallback_qwen(self) -> None:
        """Returns qwen3.6-27b when it is the only eligible candidate."""
        catalog = {
            "qwen3.6-27b": _candidate("qwen3.6-27b", "gpt"),
        }
        cards = [_review_card("qwen3.6-27b", score=0.7, decode_tps=20.0)]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "qwen3.6-27b"

    def test_no_fallback_when_not_eligible(self) -> None:
        """Does not return qwen3.6-27b if it is not in the qualified list."""
        catalog = {
            "qwen3.6-27b": _candidate("qwen3.6-27b", "gpt"),
            "other": _candidate("other", "claude"),
        }
        cards = [
            _review_card("other", score=0.9, decode_tps=30.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "other"

    def test_no_fallback_when_not_in_catalog(self) -> None:
        """Does not return qwen3.6-27b if it is not in the catalog."""
        catalog = {
            "other": _candidate("other", "claude"),
        }
        cards = [
            _review_card("other", score=0.9, decode_tps=30.0),
        ]
        result = replay.review_choice(cards, catalog, "claude")
        assert result is None


class TestReviewChoiceNoEligible:
    """No eligible model returns None."""

    def test_no_eligible_returns_none(self) -> None:
        """Empty cards list returns None."""
        catalog = {"m": _candidate("m", "gpt")}
        result = replay.review_choice([], catalog, "gpt")
        assert result is None

    def test_all_fail_gate_returns_none(self) -> None:
        """All cards fail the gate returns None."""
        catalog = {"m": _candidate("m", "gpt")}
        cards = [_review_card("m", score=0.7, decode_tps=20.0, errors=1)]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result is None


class TestReviewChoiceEmptyOrigin:
    """Cards with empty family_of_origin are skipped."""

    def test_empty_family_of_origin_skipped(self) -> None:
        """A card with empty family_of_origin is skipped."""
        catalog = {
            "empty": _candidate("empty", ""),
            "other": _candidate("other", "claude"),
        }
        cards = [
            _review_card("empty", score=0.9, decode_tps=30.0),
            _review_card("other", score=0.8, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "other"


class TestReviewChoiceMissingNonReview:
    """Missing non-REVIEW cards are silently ignored."""

    def test_missing_non_review_alone_returns_none(self) -> None:
        """A missing non-REVIEW card alone returns None."""
        catalog = {}
        cards = [_non_review_card("missing")]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result is None

    def test_mixture_with_eligible_review_returns_reviewer(self) -> None:
        """A mixture with an eligible REVIEW card returns that reviewer."""
        catalog = {
            "reviewer": _candidate("reviewer", "claude"),
        }
        cards = [
            _non_review_card("missing"),
            _review_card("reviewer", score=0.7, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "reviewer"

    def test_missing_review_later_raises(self) -> None:
        """A missing REVIEW card later in the input still raises ValueError."""
        catalog = {
            "ok": _candidate("ok", "claude"),
        }
        cards = [
            _review_card("ok", score=0.7, decode_tps=20.0),
            _review_card("missing", score=0.9, decode_tps=30.0),
        ]
        with pytest.raises(ValueError, match="missing catalog entry"):
            replay.review_choice(cards, catalog, "gpt")


class TestReviewChoiceStripCasefold:
    """Strip and casefold of both origins in one input."""

    def test_strip_and_casefold_both_origins(self) -> None:
        """Higher ranked variant skipped when origin matches after strip+casefold."""
        catalog = {
            "high": _candidate("high", "  GPT  "),
            "low": _candidate("low", "gpt"),
            "other": _candidate("other", "claude"),
        }
        cards = [
            _review_card("high", score=0.9, decode_tps=30.0),
            _review_card("low", score=0.8, decode_tps=20.0),
            _review_card("other", score=0.7, decode_tps=15.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result == "other"

    def test_qwen_in_catalog_no_card_returns_none(self) -> None:
        """qwen3.6-27b in catalog but no card; other eligible card shares coder_origin -> None."""
        catalog = {
            "qwen3.6-27b": _candidate("qwen3.6-27b", "gpt"),
            "other": _candidate("other", "gpt"),
        }
        cards = [
            _review_card("other", score=0.7, decode_tps=20.0),
        ]
        result = replay.review_choice(cards, catalog, "gpt")
        assert result is None
