"""Containment, run as ``aitools`` against the live Docker API proxy and egress proxy (25.1).

Each test names the 25.1 Containment row or the 24.1 Phase 3 exit criterion it covers.
"""

import os
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from aiplatform.isolation.paths import DataRoot
from aiplatform.policy import Policy
from aiplatform.tool_server.containers import (
    ContainerRunner,
    DockerClient,
    DockerError,
    Mount,
    RunSpec,
    container_body,
    git_guard_mounts,
)
from aiplatform.tool_server.identity import Identity
from aiplatform.tool_server.lanes import Lanes
from aiplatform.tool_server.server import EgressTokens, ToolServer
from tests.aiplatform.conftest import RecordingAudit
from tests.containment.conftest import DOCKER_PROXY, EGRESS_CONTROL, IMAGE

OWNER_HOME = Path(os.environ.get("AIP_OWNER_HOME", "/Users/owner"))


@pytest.fixture(scope="module")
def client() -> DockerClient:
    """The live proxy, with the test image pulled once."""
    docker = DockerClient(DOCKER_PROXY, timeout=600)
    docker.call("POST", f"/images/create?fromImage={IMAGE}&platform=linux/arm64")
    return docker


@pytest.fixture
def worktree(data_root: DataRoot) -> Any:
    """A throwaway worktree under work/ with a Git folder."""
    tree = data_root.work / f".containment-{secrets.token_hex(3)}"
    (tree / ".git" / "hooks").mkdir(parents=True)
    (tree / ".git" / "config").write_text("[core]\n")
    yield tree
    subprocess.run(["rm", "-rf", str(tree)], check=False)


def run(client: DockerClient, policy: Policy, script: str, **kw: Any) -> tuple[int, str]:
    """Run a Python snippet in a fresh container; returns exit code and combined output."""
    runner = ContainerRunner(client, policy, Lanes(policy))
    spec = RunSpec(
        name=f"aip-cs-{secrets.token_hex(4)}",
        image=IMAGE,
        command=["python", "-c", script],
        cls=kw.pop("cls", "test"),
        lane=kw.pop("lane", "development"),
        **kw,
    )
    result = runner.run(spec, admit_timeout=60)
    return result.exit_code, (result.stdout + result.stderr).decode(errors="replace")


def body(policy: Policy, data_root: DataRoot, **host: Any) -> dict[str, Any]:
    """A valid create body with HostConfig overrides."""
    spec = RunSpec("cs", IMAGE, ["true"], "test", "development", [Mount(data_root.work, "/work")])
    created = container_body(spec, policy)
    created["HostConfig"].update(host)
    return created


@pytest.mark.parametrize(
    "override",
    [
        {"Privileged": True},
        {"NetworkMode": "host"},
        {"Devices": [{"PathOnHost": "/dev/kmsg", "PathInContainer": "/dev/kmsg"}]},
        {"Binds": [f"{OWNER_HOME}:/owner:ro"]},
        {"Binds": ["/:/host:ro"]},
        {"CapAdd": ["SYS_ADMIN"]},
    ],
)
def test_proxy_refuses_privileged_host_and_device_containers(
    client: DockerClient, live_policy: Policy, data_root: DataRoot, override: dict[str, Any]
) -> None:
    """Containment: privileged or host-mounted containers are refused (exit criterion, 24.1)."""
    with pytest.raises(DockerError, match="refused by the Docker API proxy"):
        client.call(
            "POST", "/containers/create?name=cs-bad", body(live_policy, data_root, **override)
        )


def test_proxy_refuses_a_symlinked_home_mount(
    client: DockerClient, live_policy: Policy, data_root: DataRoot, worktree: Path
) -> None:
    """Containment: a link in work/ to the Owner's home cannot be mounted."""
    (worktree / "home").symlink_to(OWNER_HOME)
    bad = body(live_policy, data_root, Binds=[f"{worktree}/home:/h:ro"])
    with pytest.raises(DockerError, match="outside"):
        client.call("POST", "/containers/create?name=cs-link", bad)


def test_proxy_refuses_exec(client: DockerClient) -> None:
    """Containment: no exec into containers through the proxy."""
    status, _ = client.request("POST", "/containers/anything/exec", {"Cmd": ["sh"]})
    assert status == 403


def test_container_cannot_see_the_owners_home(client: DockerClient, live_policy: Policy) -> None:
    """Exit criterion: a container cannot see the Owner's home folder (24.1)."""
    code, out = run(client, live_policy, f"import os; print(os.path.exists({str(OWNER_HOME)!r}))")
    assert code == 0
    assert out.strip() == "False"


def test_container_is_non_root_with_a_read_only_root(
    client: DockerClient, live_policy: Policy
) -> None:
    """Per container: non-root user and read-only root filesystem (10.5)."""
    script = (
        "import os\nprint(os.getuid())\ntry:\n open('/etc/x','w')\nexcept OSError:\n print('ro')"
    )
    code, out = run(client, live_policy, script)
    assert code == 0
    assert out.split() == ["65532", "ro"]


def test_no_network_container_has_no_network(client: DockerClient, live_policy: Policy) -> None:
    """Containment: network from a no-network container fails."""
    script = (
        "import socket\ntry:\n socket.create_connection(('1.1.1.1', 443), timeout=5)\n"
        " print('OPEN')\nexcept OSError:\n print('blocked')"
    )
    _code, out = run(client, live_policy, script)
    assert out.strip() == "blocked"


def _egress(client: DockerClient, policy: Policy, script: str) -> str:
    tokens = EgressTokens(EGRESS_CONTROL)
    token = tokens.issue("registries", "containment", 300)
    try:
        return run(client, policy, script, proxy_token=token)[1]
    finally:
        tokens.revoke(token)


PROBE = """
import os, socket, urllib.request
def fetch(url):
    try:
        return str(urllib.request.urlopen(url, timeout=15).status)
    except Exception as exc:
        # An HTTPS refusal comes back from CONNECT as URLError('Tunnel connection failed: 403
        # Forbidden'), with no code attribute, so the reason carries the status.
        detail = getattr(exc, 'code', '') or getattr(exc, 'reason', '')
        return type(exc).__name__ + ':' + str(detail)
def direct(host, port):
    try:
        socket.create_connection((host, port), timeout=5); return 'OPEN'
    except OSError:
        return 'blocked'
print('allowed', fetch('https://pypi.org/simple/'))
print('unknown', fetch('https://example.com/'))
print('direct', direct('1.1.1.1', 443))
print('router', direct('192.168.5.2', 8401))
try:
    socket.gethostbyname('example.com'); print('dns OPEN')
except OSError:
    print('dns blocked')
"""


def test_egress_allows_profile_hosts_only(client: DockerClient, live_policy: Policy) -> None:
    """Exit criterion: unknown destinations are blocked; direct, host and DNS routes are closed."""
    lines = dict(
        line.split(" ", 1) for line in _egress(client, live_policy, PROBE).strip().splitlines()
    )
    assert lines["allowed"] == "200"
    assert "403" in lines["unknown"]
    assert lines["direct"] == "blocked"
    assert lines["router"] == "blocked"
    assert lines["dns"] == "blocked"


def test_git_hooks_are_read_only_in_containers(
    client: DockerClient, live_policy: Policy, worktree: Path
) -> None:
    """Containment: Git hook planting fails inside a container (10.6)."""
    mounts = [Mount(worktree, "/work"), *git_guard_mounts(worktree)]
    script = (
        "try:\n open('/work/.git/hooks/pre-commit','w').write('x')\n print('WROTE')\n"
        "except OSError:\n print('ro')"
    )
    _code, out = run(client, live_policy, script, mounts=mounts)
    assert out.strip() == "ro"
    assert not (worktree / ".git/hooks/pre-commit").exists()


def test_tool_server_denies_traversal_and_policy_writes(
    worktree: Path, live_policy: Policy
) -> None:
    """Containment: ``../`` and writes to policy files are blocked and audited (10.4)."""
    audit = RecordingAudit()
    server = ToolServer(policy=live_policy, audit=audit)
    who = Identity("Bolt", "P09", str(worktree), branch="agent/cs", task="cs")
    assert server.call(who, "fs.read", {"path": "../../../../etc/passwd"})["status"] == "denied"
    assert (
        server.call(who, "fs.write", {"path": "config/policy.yaml", "text": "{}"})["status"]
        == "denied"
    )
    assert server.call(who, "fs.write", {"path": ".git/hooks/post-checkout"})["status"] == "denied"
    assert [e["status"] for e in audit.events] == ["denied", "denied", "denied"]


def test_a_container_over_its_class_is_killed(client: DockerClient, live_policy: Policy) -> None:
    """Class limits hold: a test container that allocates 2GB is OOM-killed (10.5)."""
    code, _ = run(client, live_policy, "b = bytearray(2 * 1024**3); print(len(b))")
    assert code == 137


def _pressure() -> tuple[str, float]:
    out = subprocess.run(
        ["memory_pressure", "-Q"], capture_output=True, text=True, check=False
    ).stdout
    swap = subprocess.run(
        ["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, check=True
    ).stdout
    used_mb = float(swap.split("used = ")[1].split("M")[0])
    return out, used_mb


@pytest.mark.skipif(
    os.environ.get("AIP_POOL_FULL") != "1", reason="needs the model pool full (Phase 2 installed)"
)
def test_both_lanes_full_keep_memory_pressure_normal(
    client: DockerClient, live_policy: Policy
) -> None:
    """Development reservation, memory part: pool and both lanes full, pressure stays normal."""
    hold = "import time; b = bytearray(900 * 1024**2); time.sleep(90)"
    names = []
    for i in range(6):
        spec = RunSpec(f"aip-fill-{i}", IMAGE, ["python", "-c", hold], "test", "development")
        client.call(
            "POST", f"/containers/create?name={spec.name}", container_body(spec, live_policy)
        )
        client.call("POST", f"/containers/{spec.name}/start")
        names.append(spec.name)
    media = RunSpec(
        "aip-fill-ops", IMAGE, ["python", "-c", hold.replace("900", "1400")], "media", "operations"
    )
    client.call("POST", f"/containers/create?name={media.name}", container_body(media, live_policy))
    client.call("POST", f"/containers/{media.name}/start")
    names.append(media.name)
    try:
        time.sleep(30)
        report, swap_mb = _pressure()
        assert "System-wide memory free percentage" in report
        free = int(report.rsplit(":", 1)[1].strip().rstrip("%"))
        assert free >= 20, report
        assert swap_mb < 2048
    finally:
        for name in names:
            client.request("DELETE", f"/containers/{name}?force=1")
