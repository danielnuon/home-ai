"""Phase 3: policy.yaml, the Colima config and held paths (spec 22.2, 22.11, 10.4, 10.5)."""

import json
import os
from pathlib import Path

import pytest

from aiplatform.isolation.colima import (
    ColimaSettings,
    check_config,
    provision_script,
    render_config,
)
from aiplatform.isolation.paths import DataRoot, PathEscapeError, choose_data_root, contain
from aiplatform.policy import PolicyError, load_policy, parse_policy
from tests.aiplatform.isolation_world import POLICY_TEMPLATE, template_policy


def test_template_policy_loads_with_the_22_2_values() -> None:
    """The template carries the lanes, classes and profiles of 22.2."""
    policy = template_policy()
    assert policy.lanes["development"].mem_mb == 6144
    assert policy.lanes["operations"].cpus_max == 2
    assert policy.classes["build"].mem_mb == 3072
    assert policy.network_profiles["none"] == ()
    assert policy.research_exclude == ("linkedin.com",)
    assert "exec.run" in policy.tools


def test_policy_refuses_lanes_larger_than_the_vm() -> None:
    """Lanes that add up to more than the VM's memory are an error, not a guess."""
    raw = json.loads(POLICY_TEMPLATE.read_text())
    raw["containers"]["lanes"]["development"]["mem_mb"] = 8000
    with pytest.raises(PolicyError, match="lanes hold"):
        parse_policy(raw)


def test_policy_refuses_host_execution_and_a_networked_none(tmp_path: Path) -> None:
    """host_execution must be deny and the none profile must allow nothing."""
    raw = json.loads(POLICY_TEMPLATE.read_text())
    raw["ceiling"]["host_execution"] = "allow"
    with pytest.raises(PolicyError, match="host_execution"):
        parse_policy(raw)
    raw = json.loads(POLICY_TEMPLATE.read_text())
    raw["network_profiles"]["none"] = ["example.com"]
    bad = tmp_path / "policy.yaml"
    bad.write_text(json.dumps(raw))
    with pytest.raises(PolicyError, match="none"):
        load_policy(bad)


def test_colima_mounts_only_work_and_cache(tmp_path: Path) -> None:
    """The rendered config mounts work/ and cache/ only, never the home folder (10.5)."""
    root = DataRoot(Path("/var/aiplatform/data"))
    text = render_config(ColimaSettings(template_policy(), root))
    locations = [ln.split(":", 1)[1].strip() for ln in text.splitlines() if "location:" in ln]
    assert locations == ["/var/aiplatform/data/work", "/var/aiplatform/data/cache"]
    assert "/Users" not in text
    assert "cpu: 8" in text
    assert "memory: 8" in text


def test_colima_check_catches_a_home_mount(tmp_path: Path) -> None:
    """An edited config that mounts the home folder is reported."""
    settings = ColimaSettings(template_policy(), DataRoot(tmp_path))
    path = tmp_path / "colima.yaml"
    path.write_text(render_config(settings))
    assert check_config(path, settings) == []
    path.write_text(render_config(settings) + "  - location: /Users/owner\n")
    problems = check_config(path, settings)
    assert any("/Users/owner" in p for p in problems)


def test_colima_check_accepts_colimas_rewrite_and_catches_a_lost_setting(tmp_path: Path) -> None:
    """Colima rewrites the file on start, reordered and reindented; only lost settings count."""
    settings = ColimaSettings(template_policy(), DataRoot(tmp_path))
    rendered = render_config(settings).splitlines()
    head = [line for line in rendered if not line.startswith(("#", " ", "mounts:", "docker:"))]
    rest = [line for line in rendered if line not in head and not line.startswith("#")]
    rewrite = ["# Number of CPUs (Colima's template comment)", "hostname: colima", *rest, *head]
    path = tmp_path / "colima.yaml"
    path.write_text("\n".join(line.replace("        ", "      ", 1) for line in rewrite) + "\n")
    assert check_config(path, settings) == []
    path.write_text(path.read_text().replace("  icc: false\n", "  icc: true\n"))
    assert any("icc: false" in p for p in check_config(path, settings))


def test_provision_sets_lane_ceilings_and_the_egress_guard() -> None:
    """The VM gets both lane slices with their memory and the guard on the bridges (8.11.2)."""
    script = provision_script(ColimaSettings(template_policy(), DataRoot(Path("/d"))))
    assert "MemoryMax=6144M" in script
    assert "MemoryMax=1536M" in script
    assert "CPUQuota=200%" in script
    assert "-i aip-egress0 -j DROP" in script
    assert "-i docker0 -j DROP" in script


def test_data_root_falls_back_to_the_internal_ssd(tmp_path: Path) -> None:
    """Without the working drive the internal folder is used (decision 210, 215)."""
    drive, internal = tmp_path / "Data", tmp_path / "internal"
    assert choose_data_root(drive=drive, internal=internal).root == internal
    (drive / "work").mkdir(parents=True)
    assert choose_data_root(drive=drive, internal=internal).root == drive


def test_contain_blocks_traversal_absolute_paths_and_symlinks(tmp_path: Path) -> None:
    """``..``, an outside absolute path and a link out of the folder are all refused."""
    base = tmp_path / "ws"
    base.mkdir()
    (tmp_path / "secret.txt").write_text("x")
    os.symlink(tmp_path / "secret.txt", base / "link")
    assert contain(base, "a/b.txt") == base.resolve() / "a/b.txt"
    for bad in ("../secret.txt", str(tmp_path / "secret.txt"), "link", "a/../../secret.txt"):
        with pytest.raises(PathEscapeError):
            contain(base, bad)


def test_shipped_colima_config_matches_the_template_policy() -> None:
    """config/colima.yaml is the rendering of config/policy.yaml for the no-drive data root."""
    shipped = POLICY_TEMPLATE.parent / "colima.yaml"
    settings = ColimaSettings(template_policy(), DataRoot(Path("/var/aiplatform/data")))
    assert check_config(shipped, settings) == []
