"""Tests for integrator ledger guard rejecting malformed merge history (ig19t-history-domain).

Verifies that the integrator CLI refuses malformed local merge history before it could
affect the R1 brake or daily allowance, and before any credential lookup or client call.
"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_PATH))

_SPEC = __import__("importlib.util").util.spec_from_file_location(
    "integrator_under_test", _PATH / "integrator.py"
)
assert _SPEC is not None and _SPEC.loader is not None
ig = __import__("importlib.util").util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ig
_SPEC.loader.exec_module(ig)

GOOD_SHA = "a" * 40
GOOD_ROW = {
    "id": "t1",
    "title": "Test",
    "branch": "local/t1",
    "sha": GOOD_SHA,
    "risk": "R0",
    "state": "review",
    "review": "approve",
}


def _make_status_file(tmp_path: Path, data: list | dict) -> Path:
    """Write *data* as JSON to a status file in *tmp_path*."""
    status_file = tmp_path / "status.json"
    status_file.write_text(json.dumps(data))
    return status_file


def _make_patterns_file(tmp_path: Path, content: str) -> Path:
    """Write *content* to a patterns file in *tmp_path*."""
    patterns_file = tmp_path / "patterns.txt"
    patterns_file.write_text(content)
    return patterns_file


def _patch_sentinels(monkeypatch: pytest.MonkeyPatch) -> tuple[MagicMock, MagicMock, MagicMock]:
    """Patch GitHub, token_from_keychain, and urllib_transport with raising sentinels.

    Returns the three sentinel mocks so callers can assert they were never called.
    """
    sentinel_gh = MagicMock(side_effect=RuntimeError("GitHub should not be created"))
    sentinel_token = MagicMock(side_effect=RuntimeError("token_from_keychain should not be called"))
    sentinel_transport = MagicMock(
        side_effect=RuntimeError("urllib_transport should not be called")
    )

    monkeypatch.setattr(ig, "GitHub", sentinel_gh)
    monkeypatch.setattr(sys.modules["github_client"], "token_from_keychain", sentinel_token)
    monkeypatch.setattr(sys.modules["github_client"], "urllib_transport", sentinel_transport)
    return sentinel_gh, sentinel_token, sentinel_transport


def _make_ledger(
    tmp_path: Path,
    merges: list[dict],
    seeded: list | None = None,
    prs: dict | None = None,
) -> Path:
    """Write a synthetic ledger version 1 JSON file to *tmp_path*."""
    ledger = {
        "version": 1,
        "merges": merges,
        "seeded": seeded if seeded is not None else [],
        "prs": prs if prs is not None else {},
    }
    ledger_file = tmp_path / "ledger.json"
    ledger_file.write_text(json.dumps(ledger))
    return ledger_file


VALID_MERGE = {
    "sha": "e" * 40,
    "item": "old-1",
    "risk": "R1",
    "owner_tapped": False,
    "reverted": False,
    "escape": False,
    "date": "2026-12-17",
}


class TestLedgerGuard:
    """Parametrized tests: each test changes one field of the valid merge record."""

    @pytest.mark.parametrize(
        "merge,match",
        [
            pytest.param(
                {**VALID_MERGE, "risk": "R99"},
                "risk",
                id="unrecognized_risk",
            ),
            pytest.param(
                {**VALID_MERGE, "sha": "e" * 39},
                "sha",
                id="short_sha",
            ),
            pytest.param(
                {**VALID_MERGE, "owner_tapped": 0},
                "^invalid merge flags$",
                id="non_bool_owner_tapped_zero",
            ),
            pytest.param(
                {**VALID_MERGE, "owner_tapped": None},
                "^invalid merge flags$",
                id="null_owner_tapped",
            ),
            pytest.param(
                {**VALID_MERGE, "reverted": 0},
                "^invalid merge flags$",
                id="non_bool_reverted_zero",
            ),
            pytest.param(
                {**VALID_MERGE, "reverted": None},
                "^invalid merge flags$",
                id="null_reverted",
            ),
            pytest.param(
                {**VALID_MERGE, "escape": 0},
                "^invalid merge flags$",
                id="non_bool_escape_zero",
            ),
            pytest.param(
                {**VALID_MERGE, "escape": None},
                "^invalid merge flags$",
                id="null_escape",
            ),
            pytest.param(
                {**VALID_MERGE, "date": None},
                "date",
                id="missing_date",
            ),
            pytest.param(
                {**VALID_MERGE, "date": "not-a-date"},
                "date",
                id="invalid_calendar_date",
            ),
            pytest.param(
                {**VALID_MERGE, "item": ""},
                "item",
                id="empty_item",
            ),
            pytest.param(
                [VALID_MERGE, {**VALID_MERGE, "sha": "f" * 40}],
                "item",
                id="duplicate_item",
            ),
        ],
    )
    def test_rejects_malformed_merge(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        merge: list[dict] | dict,
        match: str,
    ) -> None:
        """A malformed merge record raises ValueError before any client call."""
        merges = [merge] if isinstance(merge, dict) else merge

        ledger_file = _make_ledger(tmp_path, merges)
        status_file = _make_status_file(tmp_path, [GOOD_ROW])
        _make_patterns_file(tmp_path, "config/**\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        # Capture original ledger bytes
        original_bytes = ledger_file.read_bytes()

        with pytest.raises(ValueError, match=match):
            ig.main(
                [
                    "--repo",
                    "owner/repo",
                    "--status",
                    str(status_file),
                    "--ledger",
                    str(ledger_file),
                    "--patterns",
                    str(tmp_path / "patterns.txt"),
                ]
            )

        sentinel_gh.assert_not_called()
        sentinel_token.assert_not_called()
        sentinel_transport.assert_not_called()

        # Ledger bytes must be unchanged
        assert ledger_file.read_bytes() == original_bytes
