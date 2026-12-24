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

# Expected git calls used by multiple tests
_EXPECTED_FETCH = [
    "fetch",
    "-q",
    "origin",
    "+refs/heads/main:refs/remotes/origin/main",
]
_EXPECTED_MERGE_BASE = [
    "merge-base",
    "--is-ancestor",
    VALID_SHA,
    "origin/main",
]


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

    def test_41_digit_id_returns_none(self, tmp_path: Path) -> None:
        """A 41-digit id gives None and never calls git."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, "a" * 41, git)
        assert result is None
        assert calls == []

    def test_40_digits_with_line_break_returns_none(self, tmp_path: Path) -> None:
        """40 digits followed by a line break gives None and never calls git."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, "a" * 40 + "\n", git)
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
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_missing_validation_json_is_due(self, tmp_path: Path) -> None:
        """Missing validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_broken_json_is_due(self, tmp_path: Path) -> None:
        """Broken JSON in validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text("not json{{{")
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_list_in_validation_json_is_due(self, tmp_path: Path) -> None:
        """A list in validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps([1, 2, 3]))
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_number_in_validation_json_is_due(self, tmp_path: Path) -> None:
        """A number in the installed field of validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": 42}))
        result = due_validation(tmp_path, VALID_SHA, git)
        # merge-base succeeds, so answer is installed
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_deeply_nested_json_is_due(self, tmp_path: Path) -> None:
        """A validation.json of 50,000 '[' chars causes RecursionError and is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text("[" * 50_000)
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_object_without_installed_is_due(self, tmp_path: Path) -> None:
        """An object without 'installed' in validation.json is due."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"other": "value"}))
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE

    def test_fetch_raises_oserror_propagates(self, tmp_path: Path) -> None:
        """A fetch raising OSError propagates."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, _calls = _make_git_raises()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        with pytest.raises(OSError):
            due_validation(tmp_path, VALID_SHA, git)

    def test_ancestor_succeeds_returns_installed(self, tmp_path: Path) -> None:
        """When the ancestor call succeeds the answer is installed."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        (tmp_path / "validation.json").write_text(json.dumps({"installed": OTHER_SHA}))
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE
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
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE
        assert calls[2] == ["rev-parse", "origin/main"]

    @pytest.mark.parametrize(
        "json_content",
        [
            pytest.param(json.dumps({"installed": OTHER_SHA}), id="different_installed"),
            pytest.param("", id="missing_file"),
            pytest.param("not json{{{", id="broken_json"),
            pytest.param(json.dumps([1, 2, 3]), id="list_value"),
            pytest.param(json.dumps({"installed": 42}), id="number_installed"),
            pytest.param("[" * 50_000, id="deeply_nested"),
            pytest.param(json.dumps({"other": "value"}), id="no_installed_field"),
        ],
    )
    def test_due_scenarios_call_git(self, tmp_path: Path, json_content: str) -> None:
        """All due scenarios call fetch and merge-base with the expected arguments."""
        module = _load("factory_pass")
        due_validation = module.due_validation
        git, calls = _make_git()
        if json_content:
            (tmp_path / "validation.json").write_text(json_content)
        result = due_validation(tmp_path, VALID_SHA, git)
        assert result == VALID_SHA
        assert calls[0] == _EXPECTED_FETCH
        assert calls[1] == _EXPECTED_MERGE_BASE
