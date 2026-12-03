"""Phase 3: the Docker API proxy refuses what 10.5 forbids (spec C13, 24.1 exit criteria)."""

import os
import socket
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.docker_api_proxy import rules
from aiplatform.docker_api_proxy.proxy import DockerApiProxy, ProxyServer, Request
from aiplatform.isolation.paths import DataRoot
from aiplatform.tool_server.containers import (
    DockerClient,
    DockerError,
    Mount,
    RunSpec,
    container_body,
)
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import FakeDocker, template_policy

POLICY = template_policy()


@pytest.fixture
def root(tmp_path: Path) -> DataRoot:
    """A data root with work/ and cache/."""
    data = DataRoot(tmp_path / "data")
    data.work.mkdir(parents=True)
    data.cache.mkdir()
    (data.work / "repo").mkdir()
    return data


def good_body(root: DataRoot, **host: Any) -> dict[str, Any]:
    """A body exactly as the tool server builds it, with HostConfig overrides."""
    spec = RunSpec(
        "t1", "python:3.12", ["true"], "test", "development", [Mount(root.work / "repo", "/work")]
    )
    body = container_body(spec, POLICY)
    body["HostConfig"].update(host)
    return body


def test_the_tool_servers_own_body_passes(root: DataRoot) -> None:
    """What the tool server sends is exactly what the proxy accepts."""
    assert rules.check_create(good_body(root), POLICY, root) == []
    spec = RunSpec("t2", "img", ["true"], "build", "development", proxy_token="tok")
    assert rules.check_create(container_body(spec, POLICY), POLICY, root) == []


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"Privileged": True}, "privileged"),
        ({"NetworkMode": "host"}, "NetworkMode host"),
        ({"NetworkMode": "bridge"}, "NetworkMode bridge"),
        ({"PidMode": "host"}, "PidMode=host"),
        ({"Devices": [{"PathOnHost": "/dev/kvm"}]}, "device"),
        ({"CapAdd": ["SYS_ADMIN"]}, "capabilities"),
        ({"SecurityOpt": ["no-new-privileges", "seccomp=unconfined"]}, "custom profiles"),
        (
            {"SecurityOpt": ["no-new-privileges", 'seccomp={"defaultAction":"SCMP_ACT_ALLOW"}']},
            "custom profiles",
        ),
        ({"SecurityOpt": ["no-new-privileges", "apparmor=unconfined"]}, "custom profiles"),
        ({"MaskedPaths": []}, "MaskedPaths"),
        ({"ReadonlyPaths": []}, "ReadonlyPaths"),
        ({"ReadonlyRootfs": False}, "read-only"),
        ({"Memory": 0}, "Memory"),
        ({"CgroupParent": ""}, "CgroupParent"),
        ({"Binds": ["/Users/owner:/home"]}, "outside work/ and cache/"),
        ({"Binds": ["myvolume:/data"]}, "volume"),
        ({"Binds": ["/var/run/docker.sock:/var/run/docker.sock"]}, "Docker socket"),
        ({"Mounts": [{"Type": "volume", "Source": "v", "Target": "/v"}]}, "volume"),
    ],
)
def test_forbidden_settings_are_refused(
    root: DataRoot, override: dict[str, Any], reason: str
) -> None:
    """Privileged, host-namespaced, device and out-of-bounds containers are refused (10.5)."""
    problems = rules.check_create(good_body(root, **override), POLICY, root)
    assert any(reason in p for p in problems), problems


def test_root_user_and_missing_labels_are_refused(root: DataRoot) -> None:
    """A root user or a body without the class and lane labels is refused."""
    body = good_body(root)
    body["User"] = "0:0"
    body["Labels"] = {}
    problems = rules.check_create(body, POLICY, root)
    assert any("non-root" in p for p in problems)
    assert any("class and a lane" in p for p in problems)


@pytest.mark.parametrize("user", ["00", "0", "root", "toor", "1000:0", "", "65532:x"])
def test_user_must_be_a_numeric_non_root_id(root: DataRoot, user: str) -> None:
    """Names (mapped by the image) and zero in any spelling are refused."""
    body = good_body(root)
    body["User"] = user
    assert any("non-root" in p for p in rules.check_create(body, POLICY, root))


@pytest.mark.parametrize(
    "target",
    [
        "/images/x/../../containers/other/json",
        "/containers/./create",
        "//containers/create",
        "/containers/abc%2Fexec/json",
        "http://docker/containers/create",
    ],
)
def test_targets_docker_could_read_differently_are_refused(target: str) -> None:
    """Dot segments, escapes and absolute URLs never reach Docker."""
    assert not rules.plain_target(target)


def test_ordinary_targets_are_plain() -> None:
    """The tool server's own targets pass."""
    for target in ("/v1.43/containers/create?name=aip-t1-abc", "/images/ghcr.io/a/b:1.0/json"):
        assert rules.plain_target(target)


def test_a_symlink_in_work_cannot_mount_the_home_folder(root: DataRoot, tmp_path: Path) -> None:
    """A link planted in work/ that points outside is resolved and refused."""
    home = tmp_path / "home-owner"
    home.mkdir()
    os.symlink(home, root.work / "escape")
    problems = rules.check_create(good_body(root, Binds=[f"{root.work}/escape:/x"]), POLICY, root)
    assert any("outside" in p for p in problems)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1.43/containers/abc/exec"),
        ("POST", "/containers/abc/attach"),
        ("PUT", "/containers/abc/archive"),
        ("POST", "/build"),
        ("POST", "/volumes/create"),
        ("POST", "/plugins/pull"),
        ("POST", "/containers/abc/update"),
    ],
)
def test_unlisted_endpoints_are_refused(method: str, path: str) -> None:
    """Exec, attach, archive, build, volumes, plugins and update are not allowed calls."""
    assert rules.match(method, path) is None


def test_pull_must_be_arm64() -> None:
    """Only arm64 images are pulled (10.5)."""
    assert rules.check_pull({"fromImage": ["python"], "platform": ["linux/arm64"]}) == []
    assert rules.check_pull({"fromImage": ["python"], "platform": ["linux/amd64"]})
    assert rules.check_pull({"fromSrc": ["http://x"]})


@pytest.fixture
def proxied(
    sock_dir: Path, root: DataRoot, audit: RecordingAudit
) -> Iterator[tuple[DockerClient, FakeDocker]]:
    """A fake engine behind a real proxy socket, with this process's user allowed."""
    engine = FakeDocker(sock_dir / "engine.sock")
    proxy = DockerApiProxy(
        upstream=sock_dir / "engine.sock",
        policy=POLICY,
        data_root=root,
        allowed_uids=frozenset({os.getuid()}),
        audit=audit,
    )
    server = ProxyServer(sock_dir / "proxy.sock", proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield DockerClient(sock_dir / "proxy.sock", timeout=5), engine
    server.shutdown()
    engine.shutdown()


def test_proxy_forwards_a_good_container_and_refuses_a_privileged_one(
    proxied: tuple[DockerClient, FakeDocker], root: DataRoot, audit: RecordingAudit
) -> None:
    """Exit criterion: the proxy refuses a privileged container, and audits it (24.1)."""
    client, engine = proxied
    client.call("POST", "/containers/create?name=ok1", good_body(root))
    assert "ok1" in engine.containers
    with pytest.raises(DockerError, match="privileged"):
        client.call("POST", "/containers/create?name=bad", good_body(root, Privileged=True))
    assert "bad" not in engine.containers
    assert any(e["event"] == "docker_proxy.refused" for e in audit.events)
    assert any(e["event"] == "docker_proxy.create" for e in audit.events)


def test_proxy_acts_only_on_containers_it_created(
    proxied: tuple[DockerClient, FakeDocker], root: DataRoot
) -> None:
    """A container the proxy did not create cannot be started, read or removed through it."""
    client, _engine = proxied
    with pytest.raises(DockerError, match="not created through the proxy"):
        client.call("POST", "/containers/colima-internal/start")
    client.call("POST", "/containers/create?name=mine", good_body(root))
    client.call("POST", "/containers/mine/start")
    with pytest.raises(DockerError, match="takes no body"):
        client.call("POST", "/containers/mine/start", {"Privileged": True})


def test_proxy_refuses_users_not_allowed(
    sock_dir: Path, root: DataRoot, audit: RecordingAudit
) -> None:
    """Only the listed users may use the proxy, whatever the socket's mode."""
    proxy = DockerApiProxy(
        upstream=sock_dir / "none.sock",
        policy=POLICY,
        data_root=root,
        allowed_uids=frozenset({os.getuid() + 1}),
        audit=audit,
    )
    reason = proxy.decide(os.getuid(), Request("GET", "/_ping", {}, b""))
    assert reason is not None
    assert "may not use" in reason


def test_only_the_egress_network_can_be_created() -> None:
    """The tool server's egress network passes; any other network is refused."""
    from aiplatform.isolation.colima import EGRESS_SUBNET
    from aiplatform.tool_server.containers import egress_network_body

    assert rules.check_network(egress_network_body(), EGRESS_SUBNET) == []
    other = egress_network_body() | {"Name": "open", "Options": {}}
    assert len(rules.check_network(other, EGRESS_SUBNET)) == 2


def test_a_header_hidden_behind_a_bare_line_feed_is_refused(
    proxied: tuple[DockerClient, FakeDocker], sock_dir: Path
) -> None:
    """A header hidden after a bare line feed would be a second header to Docker: refused."""
    head = (
        b"GET /_ping HTTP/1.1\r\nHost: docker\r\n"
        b"X-Pad: y\nTransfer-Encoding: chunked\r\nContent-Length: 0\r\n\r\n"
    )
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(5)
        sock.connect(str(sock_dir / "proxy.sock"))
        sock.sendall(head)
        reply = sock.recv(65536)
    assert reply.startswith(b"HTTP/1.1 400"), reply
