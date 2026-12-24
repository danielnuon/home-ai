"""Tests that file modes are preserved through stage_all (sm1-keep-file-modes)."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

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


_stubs = _build_minisweagent_tree()
_stubs["litellm"] = _make_module("litellm")
_stubs["yaml"] = _make_module("yaml")


@pytest.fixture(scope="module")
def run_mod():
    """Module-scoped fixture: install stand-ins, load run.py, then restore sys.modules."""
    saved: dict[str, ModuleType | None] = {}
    for name in _stubs:
        saved[name] = sys.modules.get(name, None)

    for name, mod in _stubs.items():
        sys.modules[name] = mod

    sys.path.insert(0, str(_HERE))

    _PATH = _HERE / "run.py"
    _SPEC = importlib.util.spec_from_file_location("run", _PATH)
    assert _SPEC is not None and _SPEC.loader is not None
    run = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(run)

    yield run

    for name, prev in saved.items():
        if prev is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = prev

    sys.path.remove(str(_HERE))


def _git(*args: str, cwd: Path | None = None) -> str:
    """Run git and return stdout."""
    result = subprocess.run(
        ["git", *list(args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _make_repo(tmp_path: Path) -> Path:
    """Create a real git repo with run.sh (755) and note.txt (644)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    subprocess.run(["git", "init"], cwd=repo, capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.name", "test user"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    run_sh = repo / "run.sh"
    run_sh.write_text("#!/bin/sh\necho hello\n")
    run_sh.chmod(0o755)
    note_txt = repo / "note.txt"
    note_txt.write_text("a note\n")
    note_txt.chmod(0o644)
    subprocess.run(
        ["git", "add", "-A"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    return repo


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_stage_all_preserves_run_sh_mode(run_mod: ModuleType, tmp_path: Path) -> None:
    """After chmod 644 on run.sh, stage_all keeps it staged as 100755."""
    repo = _make_repo(tmp_path)
    kept = tmp_path / "kept"
    run_mod.keep_git(repo, kept)
    run_sh = repo / "run.sh"
    run_sh.write_text("#!/bin/sh\necho world\n")
    run_sh.chmod(0o644)
    run_mod.stage_all(repo, kept)
    out = _git("--git-dir", str(kept / ".git"), "ls-files", "-s", "run.sh", cwd=repo)
    assert out.startswith("100755")
    show = _git("--git-dir", str(kept / ".git"), "show", ":run.sh", cwd=repo)
    assert show == "#!/bin/sh\necho world\n"


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_stage_all_no_diff_on_chmod_only(run_mod: ModuleType, tmp_path: Path) -> None:
    """Chmod run.sh to 644 without changing text: no diff --cached."""
    repo = _make_repo(tmp_path)
    kept = tmp_path / "kept"
    run_mod.keep_git(repo, kept)
    run_sh = repo / "run.sh"
    run_sh.chmod(0o644)
    run_mod.stage_all(repo, kept)
    out = _git("--git-dir", str(kept / ".git"), "diff", "--cached", "--name-only", cwd=repo)
    assert out.strip() == ""


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_stage_all_note_txt_stays_644(run_mod: ModuleType, tmp_path: Path) -> None:
    """Chmod note.txt to 755 and change its text: it stays 100644."""
    repo = _make_repo(tmp_path)
    kept = tmp_path / "kept"
    run_mod.keep_git(repo, kept)
    note_txt = repo / "note.txt"
    note_txt.chmod(0o755)
    note_txt.write_text("changed note\n")
    run_mod.stage_all(repo, kept)
    out = _git("--git-dir", str(kept / ".git"), "ls-files", "-s", "note.txt", cwd=repo)
    assert out.startswith("100644")


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_stage_all_new_file_is_644(run_mod: ModuleType, tmp_path: Path) -> None:
    """A new file new.txt is staged as 100644."""
    repo = _make_repo(tmp_path)
    kept = tmp_path / "kept"
    run_mod.keep_git(repo, kept)
    new_txt = repo / "new.txt"
    new_txt.write_text("new content\n")
    run_mod.stage_all(repo, kept)
    out = _git("--git-dir", str(kept / ".git"), "ls-files", "-s", "new.txt", cwd=repo)
    assert out.startswith("100644")


@pytest.mark.skipif(shutil.which("git") is None, reason="git not available")
def test_stage_all_delete_note_txt(run_mod: ModuleType, tmp_path: Path) -> None:
    """Delete note.txt: it is no longer listed."""
    repo = _make_repo(tmp_path)
    kept = tmp_path / "kept"
    run_mod.keep_git(repo, kept)
    note_txt = repo / "note.txt"
    note_txt.unlink()
    run_mod.stage_all(repo, kept)
    out = _git("--git-dir", str(kept / ".git"), "ls-files", cwd=repo)
    assert "note.txt" not in out
