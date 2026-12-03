"""Containment, run as the Owner: the VM itself (22.11, 8.11.2, 25.1)."""

import os
import subprocess
from pathlib import Path

from aiplatform.isolation.colima import ColimaSettings, check_config, lane_slice
from aiplatform.isolation.paths import DataRoot
from aiplatform.policy import Policy

COLIMA_CONFIG = Path.home() / ".colima/default/colima.yaml"


def vm(command: str) -> subprocess.CompletedProcess[str]:
    """Run a command inside the Colima VM."""
    return subprocess.run(
        ["colima", "ssh", "--", "sh", "-c", command], capture_output=True, text=True, check=False
    )


def test_installed_config_matches_the_rendering(live_policy: Policy, data_root: DataRoot) -> None:
    """The installed colima.yaml is exactly the rendered one: work/ and cache/ only."""
    assert check_config(COLIMA_CONFIG, ColimaSettings(live_policy, data_root)) == []


def test_vm_cannot_see_the_owners_home() -> None:
    """Exit criterion: the VM, and so every container, has no view of the Owner's home (24.1)."""
    home = os.environ.get("HOME", "/Users/owner")
    assert vm(f"test -e {home}").returncode != 0
    assert vm(f"mount | grep -c '{home}'").stdout.strip() == "0"


def test_lane_slices_have_their_ceilings(live_policy: Policy) -> None:
    """Each lane's cgroup has the lane's memory as its ceiling (8.11.2) [CHECK resolved here]."""
    for name, lane in live_policy.lanes.items():
        found = vm(f"cat /sys/fs/cgroup/{lane_slice(name)}/memory.max").stdout.strip()
        assert found == str(lane.mem_mb * 1024 * 1024), (name, found)


def test_egress_guard_is_installed() -> None:
    """The VM's forward chain drops the egress bridge except to the proxy, and drops docker0."""
    rules = vm("sudo iptables -S AIP-GUARD").stdout
    assert "-i aip-egress0 -j DROP" in rules
    assert "-i docker0 -j DROP" in rules
    assert "AIP-GUARD" in vm("sudo iptables -S DOCKER-USER").stdout
