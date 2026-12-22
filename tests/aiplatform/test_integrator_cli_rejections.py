"""Tests for integrator CLI preflight rejections before client construction (ig15t-cli-interlocks).

Verifies that invalid task rows raise ValueError before any credential lookup,
client call, or ledger creation.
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


class TestPreflightRejections:
    """Parametrized tests: each test changes one field of the good row and expects ValueError."""

    @pytest.mark.parametrize(
        "row,match",
        [
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": "a" * 39,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "sha",
                id="sha_wrong_length",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": "GGGG" + "a" * 36,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "sha",
                id="sha_non_hex",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": GOOD_SHA,
                    "risk": "R5",
                    "state": "review",
                    "review": "approve",
                },
                "risk",
                id="unknown_risk",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t2",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "branch",
                id="branch_for_another_task",
            ),
        ],
    )
    def test_rejects_invalid_row(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        row: dict,
        match: str,
    ) -> None:
        """A single invalid row raises ValueError before any client call."""
        envelope = {"tasks": [row]}
        status_file = _make_status_file(tmp_path, envelope)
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

    def test_rejects_empty_patterns(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty patterns file raises ValueError before any client call."""
        envelope = {"tasks": [GOOD_ROW]}
        status_file = _make_status_file(tmp_path, envelope)
        _make_patterns_file(tmp_path, "")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match="patterns"):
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

    def test_rejects_comments_only_patterns(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A comments-only patterns file raises ValueError before any client call."""
        envelope = {"tasks": [GOOD_ROW]}
        status_file = _make_status_file(tmp_path, envelope)
        _make_patterns_file(tmp_path, "# just a comment\n# another comment\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match="patterns"):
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

    def test_rejects_conflicting_approvals(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Two rows with the same id but conflicting reviews raise ValueError."""
        envelope = {
            "tasks": [
                {**GOOD_ROW, "review": "approve"},
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "reject",
                },
            ]
        }
        status_file = _make_status_file(tmp_path, envelope)
        _make_patterns_file(tmp_path, "config/**\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match="t1"):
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

    def test_rejects_invalid_second_row_after_valid_first(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A valid first row followed by an invalid second row raises ValueError."""
        second_row = {**GOOD_ROW, "id": "t2", "branch": "local/t2", "sha": "b" * 39}
        envelope = {"tasks": [GOOD_ROW, second_row]}
        status_file = _make_status_file(tmp_path, envelope)
        _make_patterns_file(tmp_path, "config/**\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match="sha"):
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

    def test_rejects_root_status_string(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A plain string as the status root raises ValueError even if empty."""
        status_file = _make_status_file(tmp_path, "")
        _make_patterns_file(tmp_path, "config/**\n")

        sentinel_gh, sentinel_token, sentinel_transport = _patch_sentinels(monkeypatch)

        with pytest.raises(ValueError, match="tasks"):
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

    @pytest.mark.parametrize(
        "row,match",
        [
            pytest.param(
                {
                    "id": "x/y",
                    "title": "Test",
                    "branch": "local/x/y",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "id",
                id="id_slash",
            ),
            pytest.param(
                {
                    "id": "t1\n",
                    "title": "Test",
                    "branch": "local/t1\n",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "id",
                id="id_newline",
            ),
            pytest.param(
                {
                    "id": "a" * 65,
                    "title": "Test",
                    "branch": "local/" + "a" * 65,
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "id",
                id="id_too_long",
            ),
            pytest.param(
                {
                    "id": "-t1",
                    "title": "Test",
                    "branch": "local/-t1",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "id",
                id="id_hyphen_start",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "one\ntwo",
                    "branch": "local/t1",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "title",
                id="title_newline",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test\x01",
                    "branch": "local/t1",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "title",
                id="title_control",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": "A" * 40,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "sha",
                id="sha_uppercase",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "local/t1",
                    "sha": "a" * 40 + "\n",
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "sha",
                id="sha_trailing_newline",
            ),
            pytest.param(
                {
                    "id": "t1",
                    "title": "Test",
                    "branch": "main",
                    "sha": GOOD_SHA,
                    "risk": "R0",
                    "state": "review",
                    "review": "approve",
                },
                "branch",
                id="branch_main",
            ),
            pytest.param(
                {
                    "tasks": [GOOD_ROW, {**GOOD_ROW, "id": "t1"}],
                },
                "t1",
                id="duplicate_rows",
            ),
        ],
    )
    def test_rejects_edge_cases(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        row: dict,
        match: str,
    ) -> None:
        """Edge-case fields raise ValueError before any client call."""
        envelope = {"tasks": [row]} if isinstance(row, dict) and "tasks" not in row else row
        status_file = _make_status_file(tmp_path, envelope)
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
