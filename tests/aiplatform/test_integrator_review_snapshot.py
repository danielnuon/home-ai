"""Synthetic tests for the new Codex-owned status reader in integrator.main.

Verifies that malformed or ambiguous approval data raises ValueError before
any credential lookup, client call, or ledger creation.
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


class TestAmbiguousReviewData:
    """Parametrized tests: each test provides malformed review data and expects ValueError."""

    @pytest.mark.parametrize(
        "status_text,match",
        [
            pytest.param(
                # Duplicate 'risk' key: R2 then R0 (JSON with duplicate keys)
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R2", "risk": "R0", '
                '"state": "review", "review": "approve"}]}',
                "^duplicate integration field$",
                id="duplicate_risk_key",
            ),
            pytest.param(
                # Duplicate 'review' key: reject then approve
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "reject", "review": "approve"}]}',
                "^duplicate integration field$",
                id="duplicate_review_key",
            ),
            pytest.param(
                # Two 'tasks' keys
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}], '
                '"tasks": [{"id": "t2", "title": "Test2", "branch": "local/t2", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}]}',
                "^duplicate integration field$",
                id="duplicate_tasks_key",
            ),
            pytest.param(
                # Fully approved row missing sha
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"risk": "R0", "state": "review", "review": "approve"}]}',
                "^incomplete approved task$",
                id="missing_sha",
            ),
            pytest.param(
                # Approved row with empty title
                '{"tasks": [{"id": "t1", "title": "", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}]}',
                "^incomplete approved task$",
                id="empty_title",
            ),
            pytest.param(
                # Nonstring risk 0
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": 0, '
                '"state": "review", "review": "approve"}]}',
                "^incomplete approved task$",
                id="nonstring_risk",
            ),
            pytest.param(
                # Valid first candidate and a second approved row with null id
                '{"tasks": [{"id": "t1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}, '
                '{"id": null, "title": "Test2", "branch": "local/t2", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}]}',
                "^incomplete approved task$",
                id="null_id_second_row",
            ),
            pytest.param(
                # Approval with a newline in the id
                '{"tasks": [{"id": "t\\n1", "title": "Test", "branch": "local/t1", '
                '"sha": "' + GOOD_SHA + '", "risk": "R0", '
                '"state": "review", "review": "approve"}]}',
                "^invalid approved task id$",
                id="newline_in_id",
            ),
        ],
    )
    def test_rejects_ambiguous_review_data(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        status_text: str,
        match: str,
    ) -> None:
        """Malformed review data raises ValueError before any client call."""
        status_file = tmp_path / "status.json"
        status_file.write_text(status_text)
        _make_patterns_file(tmp_path, "config/**\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match=match):
            ig.main(
                [
                    "--repo",
                    "owner/repo",
                    "--status",
                    str(status_file),
                    "--ledger",
                    str(tmp_path / "ledger.json"),
                    "--patterns",
                    str(tmp_path / "patterns.txt"),
                ]
            )

        sentinel_gh.assert_not_called()
        sentinel_token.assert_not_called()
        sentinel_transport.assert_not_called()

        assert not (tmp_path / "ledger.json").exists()
