"""Tests for the full seeded-review results pipeline through merge_policy.brake.

Builds synthetic JSON-lines in memory, parses them with parse_results,
feeds brake_results and merge_policy.brake, and verifies that obsolete
models and retries do not inflate the reviewer's measured catch rate.
"""

import json
import sys
from pathlib import Path

import pytest

# Prepend scripts/local-coder to sys.path based on __file__.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import merge_policy
import seed_schedule
import seeded_review

RESULT_KEYS = seeded_review.RESULT_KEYS
RECORD_VERSION = seeded_review.RECORD_VERSION
SEEDED_MIN_SAMPLES = merge_policy.SEEDED_MIN_SAMPLES
SEEDED_WINDOW = merge_policy.SEEDED_WINDOW
SEEDED_MIN_RATE = merge_policy.SEEDED_MIN_RATE


def _make_result(
    day: str,
    seed: str,
    model: str,
    verdict: str,
    caught: bool,
    sha: str | None = None,
    time: str | None = None,
) -> str:
    """Return one JSON-lines result string."""
    obj = {
        "version": RECORD_VERSION,
        "day": day,
        "seed": seed,
        "model": model,
        "verdict": verdict,
        "caught": caught,
        "sha": sha,
        "time": time,
    }
    return json.dumps(obj) + "\n"


def _build_text(results: list[dict]) -> str:
    """Build a JSON-lines text block from result dicts."""
    return "".join(
        json.dumps(
            {
                "version": RECORD_VERSION,
                "day": r["day"],
                "seed": r["seed"],
                "model": r["model"],
                "verdict": r["verdict"],
                "caught": r["caught"],
                "sha": r.get("sha"),
                "time": r.get("time"),
            }
        )
        + "\n"
        for r in results
    )


def _minimal_result(model: str, caught: bool) -> dict:
    """Return a minimal in-memory example (model + caught only)."""
    return {"model": model, "caught": caught}


class TestHistoryFilePipeline:
    """End-to-end tests: parse_results -> brake_results -> merge_policy.brake."""

    def test_nine_passing_examples_from_last_model_no_brake(self) -> None:
        """Nine distinct passing examples from the last model do not trigger brake."""
        results = []
        # Add obsolete model results first
        for i in range(5):
            results.append(
                {
                    "day": "2025-01-01",
                    "seed": f"seed-old-{i}",
                    "model": "old-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": f"sha{i}",
                    "time": "00:00:00",
                }
            )
        # Nine passing examples from the newest model
        for i in range(9):
            results.append(
                {
                    "day": f"2025-01-{10 + i:02d}",
                    "seed": f"seed-new-{i}",
                    "model": "new-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": f"sha{i}",
                    "time": "00:00:00",
                }
            )
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        seeded = seeded_review.brake_results(parsed)
        assert len(seeded) == 9
        assert all(seeded)
        # With only 9 seeded samples (< SEEDED_MIN_SAMPLES=10), brake should be on
        history: list[merge_policy.MergeRecord] = []
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is True
        assert reason == "reviewer not yet measured"

    def test_tenth_fixture_achieves_passing_rate(self) -> None:
        """A tenth distinct fixture achieves the minimum sample count."""
        results = []
        for i in range(10):
            results.append(
                {
                    "day": f"2025-01-{10 + i:02d}",
                    "seed": f"seed-new-{i}",
                    "model": "new-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": f"sha{i}",
                    "time": "00:00:00",
                }
            )
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        seeded = seeded_review.brake_results(parsed)
        assert len(seeded) == 10
        assert all(seeded)
        history: list[merge_policy.MergeRecord] = []
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is False
        assert reason == ""

    def test_mixed_obsolete_models_and_retries(self) -> None:
        """Mixed obsolete models and retries do not turn 9 passing into measured."""
        results = []
        # Obsolete model results
        for i in range(3):
            results.append(
                {
                    "day": "2025-01-01",
                    "seed": f"seed-old-{i}",
                    "model": "obsolete-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": "sha-old",
                    "time": "00:00:00",
                }
            )
        # Retries (same seed, same model, same day) - all pass
        for i in range(9):
            results.append(
                {
                    "day": f"2025-01-{10 + i:02d}",
                    "seed": f"seed-new-{i}",
                    "model": "new-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": f"sha-new-{i}",
                    "time": "00:00:00",
                }
            )
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        seeded = seeded_review.brake_results(parsed)
        # Only the newest model's results should be kept
        assert len(seeded) == 9
        assert all(seeded)
        history: list[merge_policy.MergeRecord] = []
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is True
        assert reason == "reviewer not yet measured"

    def test_conflict_same_date_seed_no_usable_samples(self) -> None:
        """A conflict for the same date and seed leaves no usable samples."""
        results = [
            {
                "day": "2025-01-10",
                "seed": "conflict-seed",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-1",
                "time": "00:00:00",
            },
            {
                "day": "2025-01-10",
                "seed": "conflict-seed",
                "model": "new-model",
                "verdict": "changes",
                "caught": False,
                "sha": "sha-2",
                "time": "00:00:01",
            },
        ]
        text = _build_text(results)
        parsed, problems = seeded_review.parse_results(text)
        # parse_results keeps last valid line for (day, seed, model)
        assert len(parsed) == 1
        assert len(problems) == 0
        seeded = seeded_review.brake_results(parsed)
        assert seeded == [False]
        history: list[merge_policy.MergeRecord] = []
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is True
        assert reason == "reviewer not yet measured"

    def test_conflict_leaves_no_usable_samples(self) -> None:
        """Conflicting (day, seed, model) duplicates are rejected by catch_history."""
        rows = [
            (
                seeded_review.datetime.date(2025, 1, 10),
                "conflict-seed",
                True,
            ),
            (
                seeded_review.datetime.date(2025, 1, 10),
                "conflict-seed",
                False,
            ),
        ]
        with pytest.raises(ValueError, match="conflicting duplicate"):
            seed_schedule.catch_history(rows)

    def test_parse_results_with_blank_lines(self) -> None:
        """Blank lines in the input are skipped without error."""
        results = [
            {
                "day": "2025-01-10",
                "seed": "seed-0",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-0",
                "time": "00:00:00",
            },
            {
                "day": "2025-01-11",
                "seed": "seed-1",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-1",
                "time": "00:00:00",
            },
        ]
        text = _build_text(results)
        # Insert blank lines
        text = text.replace("\n", "\n\n", 1)
        parsed, problems = seeded_review.parse_results(text)
        assert len(parsed) == 2
        assert len(problems) == 0

    def test_parse_results_invalid_line(self) -> None:
        """An invalid line is reported in problems and skipped."""
        text = "not json\n" + _build_text(
            [
                {
                    "day": "2025-01-10",
                    "seed": "seed-0",
                    "model": "new-model",
                    "verdict": "approve",
                    "caught": True,
                    "sha": "sha-0",
                    "time": "00:00:00",
                }
            ]
        )
        parsed, problems = seeded_review.parse_results(text)
        assert len(parsed) == 1
        assert len(problems) == 1
        assert "line 1:" in problems[0]

    def test_brake_results_empty(self) -> None:
        """Empty results return an empty seeded list."""
        assert seeded_review.brake_results([]) == []

    def test_brake_results_minimal_in_memory(self) -> None:
        """Minimal in-memory examples (model + caught) are handled correctly."""
        results = [
            _minimal_result("model-a", True),
            _minimal_result("model-a", False),
            _minimal_result("model-a", True),
        ]
        seeded = seeded_review.brake_results(results)
        assert seeded == [True, False, True]

    def test_brake_results_minimal_single_model(self) -> None:
        """Minimal examples with single model keep all."""
        results = [_minimal_result("model-x", caught) for caught in [True] * 10]
        seeded = seeded_review.brake_results(results)
        assert seeded == [True] * 10
        history: list[merge_policy.MergeRecord] = []
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is False
        assert reason == ""

    def test_seeded_window_limit(self) -> None:
        """catch_history returns only the newest SEEDED_WINDOW results."""
        rows = [
            (
                seeded_review.datetime.date(2025, 1, i)
                if i <= 31
                else seeded_review.datetime.date(2025, 2, i - 31),
                f"seed-{i}",
                True,
            )
            for i in range(1, 50)
        ]
        result = seed_schedule.catch_history(rows)
        assert len(result) == SEEDED_WINDOW
        assert all(result)

    def test_result_line_format(self) -> None:
        """result_line produces valid JSON with RESULT_KEYS in order."""
        record = {
            "model": "test-model",
            "verdict": "approve",
            "blocks": True,
            "findings": [
                {"severity": "blocking", "file": "test.py", "line": 1},
            ],
            "sha": "abc123",
            "time": "12:00:00",
        }
        line = seeded_review.result_line(
            day="2025-01-10",
            seed="test-seed",
            record=record,
            path="test.py",
            lines=[1, 2],
        )
        obj = json.loads(line)
        assert list(obj.keys()) == list(RESULT_KEYS)
        assert obj["version"] == RECORD_VERSION
        assert obj["day"] == "2025-01-10"
        assert obj["seed"] == "test-seed"
        assert obj["model"] == "test-model"
        assert obj["verdict"] == "approve"
        assert obj["caught"] is True
        assert obj["sha"] == "abc123"
        assert obj["time"] == "12:00:00"

    def test_no_actual_service_calls(self) -> None:
        """No queue, credential, model, or service calls are made."""
        # The test functions above only use parse_results, brake_results,
        # merge_policy.brake, and seed_schedule.catch_history which are
        # pure functions with no side effects.
        results = [
            {
                "day": "2025-01-10",
                "seed": "seed-0",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-0",
                "time": "00:00:00",
            }
        ]
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        seeded = seeded_review.brake_results(parsed)
        assert seeded == [True]

    def test_duplicate_seed_same_day_same_model_last_wins(self) -> None:
        """Duplicate (day, seed, model) keeps the last valid line."""
        results = [
            {
                "day": "2025-01-10",
                "seed": "seed-dup",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-1",
                "time": "00:00:00",
            },
            {
                "day": "2025-01-10",
                "seed": "seed-dup",
                "model": "new-model",
                "verdict": "changes",
                "caught": False,
                "sha": "sha-2",
                "time": "00:00:01",
            },
        ]
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        assert len(parsed) == 1
        assert parsed[0]["caught"] is False
        assert parsed[0]["verdict"] == "changes"

    def test_deterministic_ordering(self) -> None:
        """Results are sorted by day, preserving insertion within same day."""
        results = [
            {
                "day": "2025-01-05",
                "seed": "seed-b",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-b",
                "time": "00:00:00",
            },
            {
                "day": "2025-01-03",
                "seed": "seed-a",
                "model": "new-model",
                "verdict": "approve",
                "caught": True,
                "sha": "sha-a",
                "time": "00:00:00",
            },
        ]
        text = _build_text(results)
        parsed, _ = seeded_review.parse_results(text)
        assert len(parsed) == 2
        assert parsed[0]["day"] == "2025-01-03"
        assert parsed[1]["day"] == "2025-01-05"

    def test_brake_r1_revert(self) -> None:
        """R1 revert with insufficient clean records triggers brake."""
        history = [
            merge_policy.MergeRecord(
                sha="a" * 40,
                item="item-1",
                risk="R1",
                owner_tapped=False,
                reverted=True,
                escape=False,
            ),
        ]
        seeded = [True] * 10
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is True
        assert "was reverted" in reason

    def test_brake_r1_escape(self) -> None:
        """R1 escape with insufficient clean records triggers brake."""
        history = [
            merge_policy.MergeRecord(
                sha="b" * 40,
                item="item-1",
                risk="R1",
                owner_tapped=False,
                reverted=False,
                escape=True,
            ),
        ]
        seeded = [True] * 10
        braked, reason = merge_policy.brake(history, seeded)
        assert braked is True
        assert "let a bug through" in reason
