"""Offline tests for trial_evidence.snapshot receipt snapshot function."""

import importlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
trial_evidence = importlib.import_module("trial_evidence")


def _make_ledger(merges=None, prs=None, seeded=None, version=1):
    """Return a valid ledger dict."""
    return {
        "version": version,
        "merges": merges or [],
        "prs": prs or {},
        "seeded": seeded or [],
    }


def _json(obj):
    """Serialize obj to JSON string."""
    return json.dumps(obj)


class TestSnapshotValidInputs:
    """Tests for valid snapshot inputs."""

    def test_empty_ledger_no_checks(self):
        """Zero when checks absent and ledger is empty."""
        ledger = _make_ledger()
        result = trial_evidence.snapshot(_json(ledger))
        assert result == {"candidates": 0, "confirmed": 0, "remaining": 10}

    def test_empty_ledger_with_checks(self):
        """Zero when checks absent and ledger is empty with checks."""
        ledger = _make_ledger()
        checks = _json([])
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result == {"candidates": 0, "confirmed": 0, "remaining": 10}

    def test_valid_ledger_with_checks(self):
        """Show matching SHA with checks."""
        sha = "a" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-15",
                }
            ],
            prs={"trial-01": 1},
            seeded=[True, False, True],
        )
        checks = _json(
            [
                {
                    "pr": 1,
                    "sha": sha,
                    "ci": True,
                    "unassisted": True,
                }
            ]
        )
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result["candidates"] == 1
        assert result["confirmed"] == 1
        assert result["remaining"] == 9

    def test_mismatching_sha(self):
        """Mismatching SHA does not count as confirmed."""
        sha = "a" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-15",
                }
            ],
            prs={"trial-01": 1},
            seeded=[True, False, True],
        )
        checks = _json(
            [
                {
                    "pr": 1,
                    "sha": "b" * 40,
                    "ci": True,
                    "unassisted": False,
                }
            ]
        )
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result["candidates"] == 1
        assert result["confirmed"] == 0
        assert result["remaining"] == 10

    def test_all_three_bools(self):
        """Valid checks with all three bools set."""
        sha = "c" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-02",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-02-01",
                }
            ],
            prs={"trial-02": 2},
            seeded=[True, True, True],
        )
        checks = _json(
            [
                {
                    "pr": 2,
                    "sha": sha,
                    "ci": True,
                    "unassisted": True,
                }
            ]
        )
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result["candidates"] == 1
        assert result["confirmed"] == 1

    def test_item_trial_01_note(self):
        """Valid item trial-01-note is included."""
        sha = "d" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01-note",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-03-01",
                }
            ],
            prs={"trial-01-note": 3},
            seeded=[False],
        )
        checks = _json(
            [
                {
                    "pr": 3,
                    "sha": sha,
                    "ci": False,
                    "unassisted": True,
                }
            ]
        )
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result["candidates"] == 1
        assert result["confirmed"] == 0

    def test_seed_list(self):
        """Ledger with seed list."""
        ledger = _make_ledger(
            merges=[],
            prs={},
            seeded=[True, False, True, False],
        )
        result = trial_evidence.snapshot(_json(ledger))
        assert result == {"candidates": 0, "confirmed": 0, "remaining": 10}

    def test_with_one_real_progress_result(self):
        """Test with one real progress result, not mocks."""
        sha = "e" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-03",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-04-01",
                }
            ],
            prs={"trial-03": 10},
            seeded=[],
        )
        checks = _json(
            [
                {
                    "pr": 10,
                    "sha": sha,
                    "ci": True,
                    "unassisted": True,
                }
            ]
        )
        result = trial_evidence.snapshot(_json(ledger), checks)
        assert result == {"candidates": 1, "confirmed": 1, "remaining": 9}


class TestSnapshotInvalidInputs:
    """Tests for invalid snapshot inputs."""

    def test_invalid_ledger_version_true(self):
        """Invalid ledger version=True raises ValueError."""
        ledger = _make_ledger(version=True)
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_broken_date(self):
        """Broken date in merge raises ValueError."""
        sha = "f" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "not-a-date",
                }
            ],
            prs={"trial-01": 1},
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_duplicate_fields_in_nested_merge(self):
        """Duplicate fields in nested merge raises ValueError."""
        ledger_text = (
            '{"version":1,"merges":['
            '{"item":"trial-01","item":"trial-02","sha":"'
            + "f"
            * 40
            + '","risk":"R0","owner_tapped":false,"reverted":false,"escape":false,"date":"2025-01-01"}'
            "],"
            '"prs":{"trial-01":1},"seeded":[]}'
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(ledger_text)

    def test_repeated_pr_in_checks(self):
        """Repeated PR in checks raises ValueError."""
        sha = "g" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-01",
                }
            ],
            prs={"trial-01": 1},
        )
        checks = _json(
            [
                {"pr": 1, "sha": sha, "ci": True, "unassisted": False},
                {"pr": 1, "sha": sha, "ci": False, "unassisted": True},
            ]
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_repeated_check(self):
        """Repeated check entry raises ValueError."""
        sha = "h" * 40
        ledger = _make_ledger(
            merges=[
                {
                    "item": "trial-01",
                    "sha": sha,
                    "risk": "R0",
                    "owner_tapped": False,
                    "reverted": False,
                    "escape": False,
                    "date": "2025-01-01",
                }
            ],
            prs={"trial-01": 1},
        )
        checks = _json(
            [
                {"pr": 1, "sha": sha, "ci": True, "unassisted": False},
                {"pr": 2, "sha": sha, "ci": True, "unassisted": False},
            ]
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_nan_in_ledger(self):
        """NaN in ledger raises ValueError."""
        ledger = _make_ledger()
        ledger["merges"].append({"item": "trial-01", "value": float("nan")})
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_nan_in_checks(self):
        """NaN in checks raises ValueError."""
        sha = "i" * 40
        ledger = _make_ledger(
            merges=[],
            prs={},
        )
        checks = _json([{"pr": 1, "sha": sha, "ci": float("nan"), "unassisted": False}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_leaked_marker(self):
        """Leaked marker in input raises ValueError."""
        ledger = _make_ledger()
        ledger["merges"].append({"item": "trial-01", "sha": "6" * 40})
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_non_json_input(self):
        """Non-JSON input raises ValueError."""
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot("not json")

    def test_non_json_checks(self):
        """Non-JSON checks raises ValueError."""
        ledger = _make_ledger()
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), "not json")

    def test_missing_checks_field(self):
        """Missing field in check raises ValueError."""
        sha = "k" * 40
        ledger = _make_ledger()
        checks = _json([{"pr": 1, "sha": sha, "ci": True}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_extra_checks_field(self):
        """Extra field in check raises ValueError."""
        sha = "l" * 40
        ledger = _make_ledger()
        checks = _json(
            [
                {
                    "pr": 1,
                    "sha": sha,
                    "ci": True,
                    "unassisted": False,
                    "extra": 1,
                }
            ]
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_bool_pr(self):
        """Bool as PR number raises ValueError."""
        sha = "m" * 40
        ledger = _make_ledger()
        checks = _json([{"pr": True, "sha": sha, "ci": True, "unassisted": False}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_negative_pr(self):
        """Negative PR raises ValueError."""
        sha = "n" * 40
        ledger = _make_ledger()
        checks = _json([{"pr": -1, "sha": sha, "ci": True, "unassisted": False}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_zero_pr(self):
        """Zero PR raises ValueError."""
        sha = "o" * 40
        ledger = _make_ledger()
        checks = _json([{"pr": 0, "sha": sha, "ci": True, "unassisted": False}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_wrong_checks_type(self):
        """Checks as dict instead of list raises ValueError."""
        ledger = _make_ledger()
        checks = _json({"pr": 1, "sha": "6" * 40, "ci": True, "unassisted": False})
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_deeply_nested_json(self):
        """Too deeply nested JSON raises ValueError."""
        ledger = _make_ledger()
        ledger["merges"].append(
            {
                "item": "trial-01",
                "nested": {
                    "nested": {
                        "nested": {
                            "nested": {
                                "nested": {
                                    "nested": {
                                        "nested": {
                                            "nested": {"nested": {"nested": {"nested": "x"}}}
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
            }
        )
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_invalid_type_for_ledger(self):
        """Invalid type for ledger raises ValueError."""
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json([1, 2, 3]))

    def test_invalid_type_for_checks(self):
        """Invalid type for checks raises ValueError."""
        ledger = _make_ledger()
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), _json(123))

    def test_missing_prs_value(self):
        """Missing prs value raises ValueError."""
        ledger = _make_ledger(prs={"trial-01": "not_int"})
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_checks_not_list_of_dicts(self):
        """Checks with non-dict items raises ValueError."""
        ledger = _make_ledger()
        checks = _json([1, 2, 3])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)

    def test_inf_in_ledger(self):
        """Inf in ledger raises ValueError."""
        ledger = _make_ledger()
        ledger["merges"].append({"item": "trial-01", "value": float("inf")})
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger))

    def test_inf_in_checks(self):
        """Inf in checks raises ValueError."""
        sha = "q" * 40
        ledger = _make_ledger()
        checks = _json([{"pr": 1, "sha": sha, "ci": float("inf"), "unassisted": False}])
        with pytest.raises(ValueError, match="invalid trial snapshot"):
            trial_evidence.snapshot(_json(ledger), checks)
