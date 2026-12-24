"""Tests for the kept git folder in scripts/local-coder/run.py."""

import importlib.util
import inspect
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


def _made_up_repo(folder: Path) -> Path:
    """Make a clone with a small git folder that holds a file, a tree and a link."""
    repo = folder / "repo"
    (repo / ".git" / "objects" / "ab").mkdir(parents=True)
    (repo / ".git" / "config").write_bytes(b"[core]\n")
    (repo / ".git" / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    (repo / ".git" / "objects" / "ab" / "cd").write_bytes(b"\x00\xff")
    (repo / ".git" / "link").symlink_to("HEAD")
    return repo


def test_keep_git_copies_the_folder(run_mod: ModuleType, tmp_path: Path) -> None:
    """The copy has the same bytes, and a link stays a link."""
    host = tmp_path / "host"
    run_mod.keep_git(_made_up_repo(tmp_path), host)
    assert (host / ".git" / "config").read_bytes() == b"[core]\n"
    assert (host / ".git" / "HEAD").read_bytes() == b"ref: refs/heads/main\n"
    assert (host / ".git" / "objects" / "ab" / "cd").read_bytes() == b"\x00\xff"
    assert (host / ".git" / "link").is_symlink()


def test_keep_git_is_not_changed_by_the_clone(run_mod: ModuleType, tmp_path: Path) -> None:
    """What the agent writes in its own git folder afterwards does not reach the copy."""
    repo, host = _made_up_repo(tmp_path), tmp_path / "host"
    run_mod.keep_git(repo, host)
    (repo / ".git" / "config").write_bytes(b"[core]\n\tfsmonitor = ./evil.sh\n")
    (repo / ".git" / "commondir").write_bytes(b"../evil\n")
    assert (host / ".git" / "config").read_bytes() == b"[core]\n"
    assert not (host / ".git" / "commondir").exists()


def test_keep_git_never_mixes_two_copies(run_mod: ModuleType, tmp_path: Path) -> None:
    """A second copy to the same place is refused."""
    repo, host = _made_up_repo(tmp_path), tmp_path / "host"
    run_mod.keep_git(repo, host)
    with pytest.raises(FileExistsError):
        run_mod.keep_git(repo, host)


def test_stage_all_names_the_kept_folder(
    run_mod: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One git call, with the full path of the kept folder even when it was given a relative one."""
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(run_mod, "git", lambda *args: calls.append(args))
    monkeypatch.chdir(tmp_path)
    kept = str((tmp_path / "host" / ".git").resolve())
    run_mod.stage_all(Path("repo"), Path("host"))
    expected = (
        Path("repo"),
        "-c",
        "core.fileMode=false",
        "--git-dir",
        kept,
        "--work-tree",
        ".",
        "add",
        "-A",
    )
    assert calls == [expected]


def test_main_uses_only_the_kept_folder_after_the_agent(run_mod: ModuleType) -> None:
    """The copy is made before the agent starts, and the clone's own folder is not used after."""
    before, after = inspect.getsource(run_mod.main).split("env.cleanup()")
    assert 'host = task_dir / "host"\n' in before
    assert before.index("keep_git(repo, host)") < before.index("start_server(")
    assert before.index("shutil.rmtree(repo /") < before.index("keep_git(repo, host)")
    assert after.index("stage_all(repo, host)") < after.index("staged_changes(host, base_sha)")
    assert "git(repo" not in after.replace("keep_git(repo", "")
    assert "shutil.rmtree(host, ignore_errors=True)" in after
    assert not hasattr(run_mod, "reset_git")
