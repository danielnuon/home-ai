"""Tests that the agent is gone, and no submodule is there, before git reads its files."""

import importlib.util
import inspect
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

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


class _FakeDocker:
    """Answers `docker rm` and `docker ps`, and keeps a clock that only sleeping moves."""

    def __init__(self, listings: list[tuple[int, str]]) -> None:
        self.listings = listings
        self.calls: list[list[str]] = []
        self.now = 0.0

    def run(self, cmd: list[str], **options: object) -> SimpleNamespace:
        """Record the command; each `ps` gets the next listing and the last one repeats."""
        text = {} if cmd[1] == "rm" else {"text": True}
        assert options == {"capture_output": True, "timeout": 60} | text
        self.calls.append(cmd)
        if cmd[1] == "rm":
            return SimpleNamespace(returncode=1, stdout="")
        code, out = self.listings.pop(0) if len(self.listings) > 1 else self.listings[0]
        return SimpleNamespace(returncode=code, stdout=out)

    def sleep(self, seconds: float) -> None:
        """Move the clock."""
        self.now += seconds


def _docker(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch, listings: list[tuple[int, str]]
) -> _FakeDocker:
    """Put a fake docker and clock into run.py."""
    fake = _FakeDocker(listings)
    monkeypatch.setattr(run_mod, "subprocess", SimpleNamespace(run=fake.run))
    clock = SimpleNamespace(monotonic=lambda: fake.now, sleep=fake.sleep)
    monkeypatch.setattr(run_mod, "time", clock)
    return fake


RM = ["docker", "rm", "-f", "abc"]
PS = ["docker", "ps", "-aq", "--no-trunc", "--filter", "id=abc"]


def test_returns_when_the_container_is_gone(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is removed, then looked for once."""
    fake = _docker(run_mod, monkeypatch, [(0, "\n")])
    run_mod.remove_container("abc")
    assert fake.calls == [RM, PS]
    assert fake.now == 0


def test_waits_while_the_container_is_listed(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A listed container and a failed answer both mean: ask again a second later."""
    fake = _docker(run_mod, monkeypatch, [(0, "abc\n"), (1, ""), (0, "")])
    run_mod.remove_container("abc")
    assert fake.calls == [RM, PS] * 3
    assert fake.now == 2


@pytest.mark.parametrize("answer", [(0, "abc\n"), (1, "")])
def test_ends_the_run_when_it_never_goes(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch, answer: tuple[int, str]
) -> None:
    """After the time limit the run ends without a patch, also when Docker does not answer."""
    fake = _docker(run_mod, monkeypatch, [answer])
    with pytest.raises(SystemExit, match="could not be removed"):
        run_mod.remove_container("abc")
    assert fake.now == run_mod.GONE_TIMEOUT_S == 120


@pytest.mark.parametrize("missing", ["", None])
def test_ends_the_run_without_a_container_id(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch, missing: str | None
) -> None:
    """An unknown container cannot be shown to be gone."""
    fake = _docker(run_mod, monkeypatch, [(0, "")])
    with pytest.raises(SystemExit):
        run_mod.remove_container(missing)
    assert fake.calls == []


def test_submodules_end_the_run(run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every submodule path is named, up to 200 characters."""
    calls: list[tuple[object, ...]] = []
    listing = f"100644 aa 0\ta.txt\x00160000 bb 0\tsub one\x00160000 cc 0\t{'x' * 300}\x00"
    monkeypatch.setattr(run_mod, "git", lambda *args: calls.append(args) or listing)
    with pytest.raises(SystemExit) as stop:
        run_mod.refuse_submodules(Path("host"))
    start = "submodules are not allowed; no patch was made: "
    assert stop.value.code == start + f"sub one, {'x' * 300}"[:200]
    assert calls == [(Path("host"), "ls-files", "--stage", "-z")]


@pytest.mark.parametrize("listing", ["", "100644 aa 0\t160000 b\x00120000 bb 0\tlink\x00"])
def test_other_entries_are_fine(
    run_mod: ModuleType, monkeypatch: pytest.MonkeyPatch, listing: str
) -> None:
    """Files and links pass, whatever their names are."""
    monkeypatch.setattr(run_mod, "git", lambda *_args: listing)
    run_mod.refuse_submodules(Path("host"))


def test_main_checks_in_this_order(run_mod: ModuleType) -> None:
    """Submodules are refused before the agent and after staging; the container goes first."""
    before, after = inspect.getsource(run_mod.main).split("env.cleanup()")
    copied = before.index("keep_git(repo, host)")
    assert copied < before.index("refuse_submodules(host)") < before.index("start_server(")
    order = ["remove_container(env.container_id)", "stage_all(repo, host)"]
    order += ["refuse_submodules(host)", "staged_changes(host, base_sha)"]
    places = [after.index(step) for step in order]
    assert places == sorted(places)
