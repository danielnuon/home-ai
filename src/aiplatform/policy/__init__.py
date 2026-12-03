"""``policy.yaml``, the platform's hard limits (spec 22.2, 10.4).

The file is written in JSON, which is valid YAML 1.2, so the standard library reads it with no
parser dependency (decision 215, following ``models.lock`` in decision 213). It is root-owned at
``/etc/aiplatform/policy.yaml`` and changed only by the Owner at the desk; nothing in the platform
writes it. Every section is kept as loaded in ``raw``; the sections Phase 3 enforces have typed
accessors, and the loader refuses a file whose sections are inconsistent, because a policy that
cannot be read cleanly must stop the services that depend on it rather than be guessed at.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_PATH = Path("/etc/aiplatform/policy.yaml")

LANES = ("development", "operations")
"""The two lanes inside the container VM (8.11.2)."""


class PolicyError(ValueError):
    """The policy file is missing a section, or its sections contradict each other."""


@dataclass(frozen=True)
class ContainerClass:
    """A container class: its CPU and memory limits (10.5)."""

    name: str
    cpus: int
    mem_mb: int


@dataclass(frozen=True)
class Lane:
    """A lane inside the VM: its memory, CPU weight and optional caps (8.11.2)."""

    name: str
    mem_mb: int
    cpu_weight: int
    cpus_max: int | None = None
    released_services_max_mb: int = 0


@dataclass(frozen=True)
class Policy:
    """The parts of ``policy.yaml`` the isolation layer enforces, plus every section as loaded."""

    tools: frozenset[str]
    never: frozenset[str]
    host_execution: str
    network_profiles: dict[str, tuple[str, ...]]
    research_exclude: tuple[str, ...]
    classes: dict[str, ContainerClass]
    lanes: dict[str, Lane]
    vm_cpus: int
    vm_mem_mb: int
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def profile_hosts(self, profile: str) -> tuple[str, ...]:
        """The host patterns a network profile allows; an unknown profile is an error."""
        if profile not in self.network_profiles:
            msg = f"unknown network profile {profile!r}"
            raise PolicyError(msg)
        return self.network_profiles[profile]


def _section(raw: dict[str, Any], *keys: str) -> Any:
    node: Any = raw
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            msg = f"policy.yaml has no {'.'.join(keys)}"
            raise PolicyError(msg)
        node = node[key]
    return node


def _classes(raw: dict[str, Any]) -> dict[str, ContainerClass]:
    return {
        name: ContainerClass(name, int(spec["cpus"]), int(spec["mem_mb"]))
        for name, spec in _section(raw, "containers", "classes").items()
    }


def _lanes(raw: dict[str, Any]) -> dict[str, Lane]:
    lanes = _section(raw, "containers", "lanes")
    if sorted(lanes) != sorted(LANES):
        msg = f"policy.yaml must define exactly the lanes {LANES}"
        raise PolicyError(msg)
    return {
        name: Lane(
            name,
            int(spec["mem_mb"]),
            int(spec["cpu_weight"]),
            int(spec["cpus_max"]) if "cpus_max" in spec else None,
            int(spec.get("released_services_max_mb", 0)),
        )
        for name, spec in lanes.items()
    }


def _check(policy: Policy) -> None:
    lane_total = sum(lane.mem_mb for lane in policy.lanes.values())
    if lane_total > policy.vm_mem_mb:
        msg = f"lanes hold {lane_total}MB but the VM has {policy.vm_mem_mb}MB"
        raise PolicyError(msg)
    for cls in policy.classes.values():
        if cls.cpus > policy.vm_cpus:
            msg = f"class {cls.name} asks for more CPUs than the VM has"
            raise PolicyError(msg)
    if policy.host_execution != "deny":
        msg = "ceiling.host_execution must be deny (10.4)"
        raise PolicyError(msg)
    if policy.network_profiles.get("none") != ():
        msg = "network profile none must allow nothing"
        raise PolicyError(msg)


def parse_policy(raw: dict[str, Any]) -> Policy:
    """Build a checked ``Policy`` from the loaded document.

    Args:
        raw: The document as loaded.

    Returns:
        The policy.

    Raises:
        PolicyError: A section is missing or the sections contradict each other.
    """  # noqa: DOC502 PolicyError is raised by _section, _lanes and _check
    profiles = dict(_section(raw, "network_profiles"))
    exclude = tuple(profiles.pop("research_exclude", ()))
    vm = _section(raw, "containers", "vm")
    policy = Policy(
        tools=frozenset(_section(raw, "ceiling", "tools")),
        never=frozenset(_section(raw, "ceiling", "never")),
        host_execution=str(_section(raw, "ceiling", "host_execution")),
        network_profiles={name: tuple(hosts) for name, hosts in profiles.items()},
        research_exclude=exclude,
        classes=_classes(raw),
        lanes=_lanes(raw),
        vm_cpus=int(vm["cpus"]),
        vm_mem_mb=int(vm["mem_gb"]) * 1024,
        raw=raw,
    )
    _check(policy)
    return policy


def load_policy(path: Path = DEFAULT_PATH) -> Policy:
    """Read and check ``policy.yaml``.

    Args:
        path: The file; ``/etc/aiplatform/policy.yaml`` on the Mac.

    Returns:
        The policy.

    Raises:
        PolicyError: The file is not a JSON object, or fails a check in ``parse_policy``.
    """
    try:
        raw = json.loads(path.read_text())
    except ValueError as exc:
        msg = f"{path} is not valid JSON-syntax YAML: {exc}"
        raise PolicyError(msg) from exc
    if not isinstance(raw, dict):
        msg = f"{path} must hold an object"
        raise PolicyError(msg)
    return parse_policy(raw)
