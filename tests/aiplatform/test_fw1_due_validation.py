"""Tests for due_validation in factory_pass."""

import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))


def _load(name: str) -> ModuleType:
    """Load ``scripts/local-coder/<name>.py`` by path (the folder is not a package)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"factory_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _make_git() -> tuple:
    """Return a git callable and a list recording its calls."""
    calls: list[list[str]] = []

    def git(args: list[str]) -> str:
        calls.append(args)
        return ""

    return git, calls


def _make_git_with_output(output: str) -> tuple:
    """Return a git callable that returns *output* and records calls."""
    calls: list[list[str]] = []

    def git(args: list[str]) -> str:
        calls.append(args)
        return output

    return git, calls


def _make_git_raises() -> tuple:
    """Return a git callable that raises OSError and records calls."""
    calls: list[list[str]] = []

    def git(args: list[str]) -> str:
        calls.append(args)
        raise OSError("git failed")

    return git, calls


VALID_SHA = "a" * 40
OTHER_SHA = "b" * 40
MAIN_SHA = "c" * 40


class TestDueValidation:
    """Tests for due_validation."""

    def test_empty_installed_returns_none(self, tmp_path: Path) -> None:
        """Empty string installed gives None and never calls git."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, "", git)
        assert result is None
        assert calls == []

    def test_short_id_returns_none(self, tmp_path: Path) -> None:
        """Short id installed gives None and never calls git."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, "abc123", git)
        assert result is None
        assert calls == []

    def test_uppercase_hex_returns_none(self, tmp_path: Path) -> None:
        """Upper-case hex installed gives None and never calls git."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, "A" * 40, git)
        assert result is None
        assert calls == []

    def test_same_installed_in_validation_json_returns_none(self, tmp_path: Path) -> None:
        """validation.json with the same installed gives None."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": VALID_SHA}))
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result is None
        assert calls == []

    def test_different_installed_in_validation_json_is_due(self, tmp_path: Path) -> None:
        """validation.json with another installed is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]

    def test_missing_validation_json_is_due(self, tmp_path: Path) -> None:
        """Missing validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]

    def test_broken_json_is_due(self, tmp_path: Path) -> None:
        """Broken JSON in validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text("not json{{{")
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]

    def test_list_in_validation_json_is_due(self, tmp_path: Path) -> None:
        """A list in validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps([1, 2, 3]))
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]

    def test_number_in_validation_json_is_due(self, tmp_path: Path) -> None:
        """A number in the installed field of validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": 42}))
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]

    def test_fetch_raises_oserror_propagates(self, tmp_path: Path) -> None:
        """A fetch raising OSError propagates."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git_raises()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        with pytest.raises(OSError):
            due_validation(tmp_path, VALID_SHA, git)
        assert calls == [
            [
                "fetch",
                "-q",
                "origin",
                "+refs/heads/main:refs/remotes/origin/main",
            ]
        ]

    def test_ancestor_succeeds_returns_installed(self, tmp_path: Path) -> None:
        """When the ancestor call succeeds the answer is installed."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == VALID_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]
        # rev-parse should not be called
        assert len(calls) == 2

    def test_ancestor_raises_returns_rev_parse(self, tmp_path: Path) -> None:
        """When ancestor raises OSError the answer is what rev-parse returned."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        calls: list[list[str]] = []

        def git(args: list[str]) -> str:
            calls.append(args)
            if args[0] == "fetch":
                return ""
            if args[0] == "merge-base":
                raise OSError("not an ancestor")
            if args[0] == "rev-parse":
                return MAIN_SHA
            return ""

        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == MAIN_SHA
        assert calls[0] == [
            "fetch",
            "-q",
            "origin",
            "+refs/heads/main:refs/remotes/origin/main",
        ]
        assert calls[1] == [
            "merge-base",
            "--is-ancestor",
            VALID_SHA,
            "origin/main",
        ]
        assert calls[2] == ["rev-parse", "origin/main"]
