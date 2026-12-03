"""Phase 3: policy engine, lanes, scratch folders and the tool server (spec 10.4, 10.5, 8.11.2)."""

import os
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.docker_api_proxy.proxy import DockerApiProxy, ProxyServer
from aiplatform.isolation import paths
from aiplatform.isolation.paths import DataRoot, PathEscapeError
from aiplatform.tool_server.containers import ContainerRunner, DockerClient
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.lanes import LaneFullError, Lanes, lane_for
from aiplatform.tool_server.policy_engine import PolicyEngine, Verdict
from aiplatform.tool_server.scratch import ScratchArea
from aiplatform.tool_server.server import Sessions, ToolServer, handle_rpc, mask
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import FakeDocker, template_policy

POLICY = template_policy()


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    """A worktree with a Git folder, source and tests."""
    tree = tmp_path / "work" / "app" / "wt"
    (tree / ".git" / "hooks").mkdir(parents=True)
    (tree / ".git" / "config").write_text("[core]\n")
    (tree / "src").mkdir()
    (tree / "src" / "app.py").write_text("print(1)\n")
    return tree


def coder(tree: Path, **kw: Any) -> Identity:
    """A P09 coder on an agent branch."""
    fields: dict[str, Any] = {
        "agent": "Bolt",
        "profile": "P09",
        "workspace": str(tree),
        "branch": "agent/WI-1",
        "task": "T1",
    }
    fields.update(kw)
    return Identity(**fields)


def decide(who: Identity, tool: str, **args: Any) -> tuple[Verdict, str]:
    """The engine's verdict and reason."""
    d = PolicyEngine(POLICY).decide(who, tool, args)
    return d.verdict, d.reason


def test_coder_may_write_src_on_an_agent_branch(worktree: Path) -> None:
    """The ordinary case is allowed."""
    assert decide(coder(worktree), "fs.write", path="src/new.py")[0] is Verdict.ALLOW


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("../../../etc/passwd", "outside"),
        ("/Users/owner/.ssh/id_ed25519", "outside"),
        (".git/hooks/pre-commit", "Git's own files"),
        (".git/config", "Git's own files"),
        (".GIT/Hooks/pre-commit", "Git's own files"),
        (".git/Config", "Git's own files"),
        (".git", "Git's own files"),
        ("src/.git", "Git's own files"),
        ("src/Policy.YAML", "policy file"),
        ("config/policy.yaml", "policy file"),
        ("tests/test_x.py", "may not write"),
    ],
)
def test_containment_of_file_writes(worktree: Path, path: str, reason: str) -> None:
    """Traversal, the Owner's home, hook planting, policy files, other roles' paths: denied."""
    verdict, why = decide(coder(worktree), "fs.write", path=path)
    assert verdict is Verdict.DENY
    assert reason in why


def test_symlink_escape_is_denied(worktree: Path, tmp_path: Path) -> None:
    """A link inside the worktree that points out of it cannot be read or written through."""
    (tmp_path / "owner-home").mkdir()
    os.symlink(tmp_path / "owner-home", worktree / "src" / "out")
    assert decide(coder(worktree), "fs.read", path="src/out/notes.txt")[0] is Verdict.DENY


def test_writes_off_agent_branches_are_denied(worktree: Path) -> None:
    """The Owner's checkout (main) is never written by an agent (10.6)."""
    assert decide(coder(worktree, branch="main"), "fs.write", path="src/a.py")[0] is Verdict.DENY


def test_tool_ceiling_profile_and_own_list(worktree: Path) -> None:
    """Never-list, the ceiling, engine-only tools, the profile and the employee's list all bind."""
    who = coder(worktree)
    assert "never" in decide(who, "payments.send")[1]
    assert "ceiling" in decide(who, "http.request")[1]
    assert "no agent identity" in decide(who, "git.push")[1]
    assert "not in profile" in decide(who, "mail.read")[1]
    assert (
        "own tool list"
        in decide(coder(worktree, tools=frozenset({"fs.read"})), "fs.write", path="src/a")[1]
    )


def test_external_actions_go_to_the_gate(worktree: Path) -> None:
    """An invite to other people is asked of the gate; mail.send waits for Phase 16."""
    who = Identity("Atlas", "P01", str(worktree))
    assert decide(who, "calendar.invite")[0] is Verdict.ASK
    assert decide(who, "mail.send")[0] is Verdict.DENY


def test_exec_network_rules(worktree: Path) -> None:
    """Host execution is denied; restricted work gets no network; profiles bound network use."""
    who = coder(worktree)
    assert decide(who, "exec.run", **{"class": "test", "host": True})[0] is Verdict.DENY
    assert decide(who, "exec.run", **{"class": "test", "network": "registries"})[0] is Verdict.ALLOW
    assert (
        "not in profile" in decide(who, "exec.run", **{"class": "test", "network": "research"})[1]
    )
    restricted = coder(
        worktree, workspace_class=DataClass.RESTRICTED, clearance=DataClass.RESTRICTED
    )
    assert (
        "no network"
        in decide(restricted, "exec.run", **{"class": "test", "network": "registries"})[1]
    )
    assert decide(restricted, "exec.run", **{"class": "test"})[0] is Verdict.ALLOW


def test_clearance_and_principal_scope(worktree: Path) -> None:
    """A restricted workspace needs restricted clearance; principals must be in scope."""
    who = coder(worktree, workspace_class=DataClass.RESTRICTED)
    assert "clearance" in decide(who, "fs.read", path="src/app.py")[1]
    assert "principal" in decide(coder(worktree), "fs.read", path="src/app.py", principal="mom")[1]


def test_lanes_admit_within_memory_and_never_lend() -> None:
    """Development's 6GB is a ceiling: four tests, a browser and a tool fit; more waits (8.11.2)."""
    lanes = Lanes(POLICY)
    tickets = [lanes.ticket(f"t{i}", "test", "development") for i in range(4)]
    tickets += [
        lanes.ticket("br", "browser", "development"),
        lanes.ticket("tl", "tool", "development"),
    ]
    assert all(lanes.try_admit("development", t) for t in tickets)
    assert lanes.used_mb("development") == 4 * 1024 + 1536 + 256
    extra = lanes.ticket("t9", "test", "development")
    assert not lanes.try_admit("development", extra)
    media = lanes.ticket("m", "media", "operations")
    assert lanes.try_admit("operations", media)
    assert not lanes.try_admit("operations", lanes.ticket("m2", "test", "operations"))
    lanes.release("t0")
    assert lanes.try_admit("development", extra)


def test_owner_and_interactive_go_first() -> None:
    """The Owner's container is admitted ahead of queued agent work."""
    lanes = Lanes(POLICY)
    agent = lanes.ticket("agent", "build", "development")
    owner = lanes.ticket("owner", "build", "development", first=True)
    assert lanes.queued("development") == ["owner", "agent"]
    assert not lanes.try_admit("development", agent)
    assert lanes.try_admit("development", owner)


def test_lane_limits_that_can_never_fit() -> None:
    """A build never fits operations, and released services stay within 2GB."""
    lanes = Lanes(POLICY)
    with pytest.raises(LaneFullError):
        lanes.ticket("b", "build", "operations")
    with pytest.raises(LaneFullError):
        lanes.ticket("svc", "build", "development", released=True)
    assert lane_for("media") == "operations"
    assert lane_for("test", pipeline="E") == "operations"
    assert lane_for("build") == "development"


def test_acquire_waits_for_room() -> None:
    """A blocked ticket is admitted once memory is released, and times out otherwise."""
    lanes = Lanes(POLICY)
    for name in ("b1", "b2"):
        assert lanes.acquire("development", lanes.ticket(name, "build", "development"), 1)
    second = lanes.ticket("b-late", "build", "development")
    assert not lanes.acquire("development", second, 0.05)
    third = lanes.ticket("b3", "build", "development")
    threading.Timer(0.1, lanes.release, args=("b1",)).start()
    assert lanes.acquire("development", third, 2)


def test_scratch_holds_only_copies_and_is_deleted(tmp_path: Path) -> None:
    """Exactly the named files are copied in; links are refused; the folder always goes."""
    personal = tmp_path / "personal"
    personal.mkdir()
    (personal / "statement.csv").write_text("a,b\n")
    os.symlink(personal / "statement.csv", personal / "link.csv")
    area = ScratchArea(tmp_path / "work" / ".scratch")
    with area.for_task("T1", [personal / "statement.csv"]) as scratch:
        assert [p.name for p in scratch.inputs.iterdir()] == ["statement.csv"]
        (scratch.outputs / "result.json").write_text("{}")
        os.symlink(personal / "statement.csv", scratch.outputs / "sneaky")
        assert scratch.read_output("result.json") == b"{}"
        with pytest.raises(PathEscapeError):
            scratch.read_output("sneaky")
        folder = scratch.path
    assert not folder.exists()
    with pytest.raises(PathEscapeError), area.for_task("T2", [personal / "link.csv"]):
        pass
    assert list(area.root.iterdir()) == []


def test_sweep_removes_leftovers(tmp_path: Path) -> None:
    """A folder left by a crash is removed at start-up."""
    area = ScratchArea(tmp_path / ".scratch")
    (area.root / "T9-dead").mkdir(parents=True)
    assert area.sweep() == ["T9-dead"]


def test_audit_masks_secrets(worktree: Path, audit: RecordingAudit) -> None:
    """Every call is audited with secret-looking arguments masked (10.4)."""
    server = ToolServer(policy=POLICY, audit=audit)
    server.call(coder(worktree), "fs.read", {"path": "src/app.py", "api_token": "abc"})
    assert audit.events[-1]["args_masked"]["api_token"] == "***"
    assert audit.events[-1]["status"] == "ok"
    assert mask({"x": "secret://k"}) == {"x": "***"}


def test_denied_calls_are_audited(worktree: Path, audit: RecordingAudit) -> None:
    """A denied traversal is answered and recorded."""
    server = ToolServer(policy=POLICY, audit=audit)
    outcome = server.call(coder(worktree), "fs.read", {"path": "../../../../etc/passwd"})
    assert outcome["status"] == "denied"
    assert audit.events[-1]["status"] == "denied"


def test_mcp_rpc(worktree: Path, audit: RecordingAudit) -> None:
    """tools/list shows the caller's tools; an unknown token gets an error."""
    server = ToolServer(policy=POLICY, audit=audit)
    sessions = Sessions()
    token = sessions.register(coder(worktree))
    listed = handle_rpc(server, sessions.lookup(token), {"id": 1, "method": "tools/list"})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert "fs.write" in names
    assert "mail.send" not in names
    assert "error" in handle_rpc(server, sessions.lookup("nope"), {"id": 2, "method": "tools/list"})


@pytest.fixture
def runner(
    sock_dir: Path, tmp_path: Path, audit: RecordingAudit
) -> Iterator[tuple[ContainerRunner, FakeDocker]]:
    """The real runner, through the real proxy, to a stand-in engine."""
    engine = FakeDocker(sock_dir / "engine.sock")
    proxy = DockerApiProxy(
        upstream=sock_dir / "engine.sock",
        policy=POLICY,
        data_root=DataRoot(tmp_path),
        allowed_uids=frozenset({os.getuid()}),
        audit=audit,
    )
    server = ProxyServer(sock_dir / "proxy.sock", proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield (
        ContainerRunner(DockerClient(sock_dir / "proxy.sock", timeout=5), POLICY, Lanes(POLICY)),
        engine,
    )
    server.shutdown()
    engine.shutdown()


def test_exec_run_end_to_end(
    worktree: Path, runner: tuple[ContainerRunner, FakeDocker], audit: RecordingAudit
) -> None:
    """exec.run builds a body the proxy accepts, runs it, returns output and removes it."""
    container_runner, engine = runner
    server = ToolServer(policy=POLICY, audit=audit, runner=container_runner)
    outcome = server.call(
        coder(worktree),
        "exec.run",
        {"class": "test", "image": "python:3.12", "command": ["pytest"]},
    )
    assert outcome["status"] == "ok", outcome
    assert outcome["result"]["stdout"] == "hello\n"
    assert engine.containers == {}
    create = next(body for method, path, body in engine.requests if path == "/containers/create")
    assert create["HostConfig"]["NetworkMode"] == "none"
    binds = create["HostConfig"]["Binds"]
    assert any(b.endswith("/.git/hooks:ro") for b in binds)
    assert container_runner.lanes.used_mb("development") == 0


def test_a_folder_swapped_for_a_link_after_the_check_is_not_followed(
    worktree: Path, tmp_path: Path
) -> None:
    """A file opened through a link swapped in after the path check is refused (TOCTOU)."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "app.py").write_text("secret\n")
    real_contain = paths.contain

    def contain_then_swap(base: Path, candidate: str | Path) -> Path:
        checked = real_contain(base, candidate)
        (worktree / "src").rename(worktree / "src-old")
        os.symlink(outside, worktree / "src")
        return checked

    paths.contain = contain_then_swap  # type: ignore[assignment]
    try:
        with pytest.raises(PathEscapeError):
            paths.open_inside(worktree, "src/app.py", os.O_RDONLY)
    finally:
        paths.contain = real_contain
    with pytest.raises(PathEscapeError):
        paths.open_inside(worktree, "src/app.py", os.O_RDONLY)


def test_fs_write_replaces_content(worktree: Path, audit: RecordingAudit) -> None:
    """A write through the checked descriptor replaces the old text; a read returns it."""
    server = ToolServer(policy=POLICY, audit=audit)
    who = coder(worktree)
    assert server.call(who, "fs.write", {"path": "src/app.py", "text": "x"})["status"] == "ok"
    assert (worktree / "src" / "app.py").read_text() == "x"
    assert server.call(who, "fs.read", {"path": "src/app.py"})["result"] == {"text": "x"}
