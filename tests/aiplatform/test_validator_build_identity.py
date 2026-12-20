"""Tests for build identity validation in the validator (task vl5t-commit-binding)."""

import json
from pathlib import Path

from tests.aiplatform.test_factory_validator_main import _load_module, _run_main


def test_wrong_build_commit_fails(tmp_path: Path) -> None:
    """Wrong build commit: exit 1, ok False, nonempty failures."""
    _load_module(
        tmp_path,
        commit="a" * 40,
        build_export=json.dumps(
            {
                "format": 1,
                "live": True,
                "commit": "b" * 40,
                "areas": [{"path": "/jobs", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="a" * 40, pages=["/jobs"])
    assert exit_code == 1

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert validation["ok"] is False
    assert len(validation["failures"]) > 0


def test_missing_build_commit_fails(tmp_path: Path) -> None:
    """Versioned report without commit: exit 1, ok False, nonempty failures."""
    _load_module(
        tmp_path,
        commit="a" * 40,
        build_export=json.dumps(
            {
                "format": 1,
                "live": True,
                "areas": [{"path": "/jobs", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="a" * 40, pages=["/jobs"])
    assert exit_code == 1

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert validation["ok"] is False
    assert len(validation["failures"]) > 0


def test_matching_build_commit_succeeds(tmp_path: Path) -> None:
    """Matching build commit: exit 0, ok True, empty failures."""
    _load_module(
        tmp_path,
        commit="a" * 40,
        build_export=json.dumps(
            {
                "format": 1,
                "live": True,
                "commit": "a" * 40,
                "areas": [{"path": "/jobs", "status": "built"}],
            }
        ),
    )
    exit_code = _run_main(tmp_path, main_sha="a" * 40, pages=["/jobs"])
    assert exit_code == 0

    validation = json.loads((tmp_path / "queue" / "validation.json").read_text())
    assert validation["ok"] is True
    assert validation["failures"] == []
