"""Tests for github_client._checks strictness."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)

_checks = ghc._checks
GitHubError = ghc.GitHubError


class TestChecksStrict:
    """Tests that _checks raises GitHubError on invalid input."""

    def test_no_check_runs_key(self) -> None:
        """{"total_count": 0} (no check_runs) raises GitHubError."""
        with pytest.raises(GitHubError):
            _checks({"total_count": 0}, "ci")

    def test_check_runs_none(self) -> None:
        """{"check_runs": None, "total_count": 0} raises GitHubError."""
        with pytest.raises(GitHubError):
            _checks({"check_runs": None, "total_count": 0}, "ci")

    def test_check_runs_not_list(self) -> None:
        """{"check_runs": "x", "total_count": 1} raises GitHubError."""
        with pytest.raises(GitHubError):
            _checks({"check_runs": "x", "total_count": 1}, "ci")

    def test_empty_check_runs(self) -> None:
        """{"check_runs": [], "total_count": 0} returns []."""
        result = _checks({"check_runs": [], "total_count": 0}, "ci")
        assert result == []

    def test_valid_check_run(self) -> None:
        """One valid run named ci with id 5, and total_count 1, returns that run."""
        data = {
            "check_runs": [{"name": "ci", "id": 5}],
            "total_count": 1,
        }
        result = _checks(data, "ci")
        assert result == [{"name": "ci", "id": 5}]
