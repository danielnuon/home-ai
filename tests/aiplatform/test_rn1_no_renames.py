"""Tests for staged_changes in scripts/local-coder/run.py."""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

# Insert scripts/local-coder on sys.path so run.py finds job_usage and timeline
_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"


def _make_module(name: str) -> ModuleType:
    """Create an empty module with the given dotted name."""
    mod = ModuleType(name)
    return mod


def _build_minisweagent_tree() -> dict[str, ModuleType]:
    """Build the minisweagent package tree with stub classes."""
    root = _make_module("minisweagent")
    agents = _make_module("minisweagent.agents")
    default_mod = _make_module("minisweagent.agents.default")
    envs = _make_module("minisweagent.environments")
    docker_mod = _make_module("minisweagent.environments.docker")
    models = _make_module("minisweagent.models")
    litellm_mod = _make_module("minisweagent.models.litellm_model")

    class DefaultAgent:
        pass

    class DockerEnvironment:
        pass

    class LitellmModel:
        pass

    default_mod.DefaultAgent = DefaultAgent
    docker_mod.DockerEnvironment = DockerEnvironment
    litellm_mod.LitellmModel = LitellmModel

    agents.DefaultAgent = DefaultAgent
    envs.DockerEnvironment = DockerEnvironment
    models.LitellmModel = LitellmModel

    root.agents = agents
    root.environments = envs
    root.models = models

    return {
        "minisweagent": root,
        "minisweagent.agents": agents,
        "minisweagent.agents.default": default_mod,
        "minisweagent.environments": envs,
        "minisweagent.environments.docker": docker_mod,
        "minisweagent.models": models,
        "minisweagent.models.litellm_model": litellm_mod,
    }


# Stub modules BEFORE loading run.py
_stubs = _build_minisweagent_tree()
_stubs["litellm"] = _make_module("litellm")
_stubs["yaml"] = _make_module("yaml")


@pytest.fixture(scope="module")
def run_mod():
    """Module-scoped fixture: install stand-ins, load run.py, then restore sys.modules."""
    # Save previous sys.modules entries
    saved: dict[str, ModuleType | None] = {}
    for name in _stubs:
        saved[name] = sys.modules.get(name, None)

    # Install stand-ins
    for name, mod in _stubs.items():
        sys.modules[name] = mod

    # Insert scripts/local-coder on sys.path
    sys.path.insert(0, str(_HERE))

    # Load run.py via importlib
    _PATH = _HERE / "run.py"
    _SPEC = importlib.util.spec_from_file_location("run", _PATH)
    assert _SPEC is not None and _SPEC.loader is not None
    run = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(run)

    yield run

    # Restore sys.modules to what it was before
    for name, prev in saved.items():
        if prev is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = prev

    # Remove the sys.path entry we added
    sys.path.remove(str(_HERE))


class _FakeGit:
    """Records git arguments and returns canned text per call index."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self._responses: list[str] = []
        self._response_idx = 0

    def __call__(self, repo: Path, *args: str) -> str:
        self.calls.append(list(args))
        if self._response_idx < len(self._responses):
            resp = self._responses[self._response_idx]
            self._response_idx += 1
            return resp
        return ""

    def set_responses(self, responses: list[str]) -> None:
        """Set canned responses for successive calls."""
        self._responses = responses
        self._response_idx = 0


@pytest.fixture
def fake_git() -> _FakeGit:
    """Return a fresh fake git and monkeypatch run.git."""
    fg = _FakeGit()
    return fg


def test_staged_changes_calls_git_three_times_with_no_renames(run_mod, fake_git: _FakeGit) -> None:
    """staged_changes calls git three times and every call contains --no-renames and --cached."""
    run_mod.git = fake_git  # type: ignore[attr-defined]
    run_mod.staged_changes(Path("/tmp"), "abc123")
    assert len(fake_git.calls) == 3
    for call in fake_git.calls:
        assert "--no-renames" in call
        assert "--cached" in call
        assert call[-1] == "abc123"


def test_staged_changes_splits_nul_separated_touched(run_mod, fake_git: _FakeGit) -> None:
    """The touched list splits NUL-separated output into separate entries."""
    fake_git.set_responses(["", "a.py\0dir/b c.py\0\0", ""])
    run_mod.git = fake_git  # type: ignore[attr-defined]
    _, touched, _ = run_mod.staged_changes(Path("/tmp"), "abc123")
    assert touched == ["a.py", "dir/b c.py"]


def test_staged_changes_patch_and_numstat_returned_unchanged(run_mod, fake_git: _FakeGit) -> None:
    """The patch and numstat strings are returned unchanged."""
    fake_git.set_responses(["diff content here", "", "numstat content here"])
    run_mod.git = fake_git  # type: ignore[attr-defined]
    patch, _, numstat = run_mod.staged_changes(Path("/tmp"), "abc123")
    assert patch == "diff content here"
    assert numstat == "numstat content here"


def test_staged_changes_empty_output(run_mod, fake_git: _FakeGit) -> None:
    """Empty output gives ("", [], "")."""
    fake_git.set_responses(["", "", ""])
    run_mod.git = fake_git  # type: ignore[attr-defined]
    patch, touched, numstat = run_mod.staged_changes(Path("/tmp"), "abc123")
    assert patch == ""
    assert touched == []
    assert numstat == ""


def test_stand_ins_removed_after_module(tmp_path: Path) -> None:
    """Verify stand-in modules are removed after the module fixture tears down."""
    check_file = tmp_path / "test_check.py"
    check_file.write_text(
        "import sys\n"
        "def test_yaml_not_present():\n"
        '    assert "yaml" not in sys.modules or getattr(sys.modules["yaml"], "__file__", None)\n'
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-k",
            "not test_stand_ins",
            str(Path(__file__).resolve()),
            str(check_file),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"stdout: {result.stdout}\nstderr: {result.stderr}"


def test_staged_changes_exact_git_args(run_mod, fake_git: _FakeGit) -> None:
    """staged_changes calls git with the exact expected arguments in order."""
    fake_git.set_responses(["", "", ""])
    run_mod.git = fake_git  # type: ignore[attr-defined]
    run_mod.staged_changes(Path("/tmp"), "abc123")
    assert fake_git.calls == [
        ["diff", "--cached", "--no-renames", "--binary", "abc123"],
        ["diff", "--cached", "--no-renames", "--name-only", "-z", "abc123"],
        ["diff", "--cached", "--no-renames", "--numstat", "abc123"],
    ]
