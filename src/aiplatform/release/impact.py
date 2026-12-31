"""What a release changes: the services to restart, and the changes that need the desk.

"Restart only the affected services" (decision 225) is worked out from the code, not from a
hand-kept list: each service's entry module is followed through its imports in the new tree,
and a service is affected when a changed file is one of the modules it loads. A few non-Python
files map to services by rule (Brain's web front end, the lockfile, a service's config).

Some changes are never installed from Brain, because they move a boundary rather than ship
code (spec C18, 5.3): `policy.yaml`, `colima.yaml` and the permission profiles change only at
the desk, and so do the LaunchDaemon property lists (they say which account a service runs as),
the Phase 0 scripts and the isolation installer. A release that touches one shows the exact
desk command instead of Install.
"""

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Domain = Literal["system", "gui"]


@dataclass(frozen=True)
class Service:
    """One installed service."""

    label: str
    name: str
    entry: str
    """The module launchd runs with `python -m`."""
    phase: int
    domain: Domain = "system"
    """`system` for a LaunchDaemon, `gui` for a LaunchAgent in the Owner's session."""


SERVICES: tuple[Service, ...] = (
    Service("com.aiplatform.audit-logger", "Audit logger", "aiplatform.audit_logger", 1),
    Service("com.aiplatform.secrets-broker", "Secrets broker", "aiplatform.secrets_broker", 1),
    Service("com.aiplatform.watchdog", "Watchdog", "aiplatform.watchdog", 1),
    Service("com.aiplatform.mlx-worker", "MLX worker", "aiplatform.inference.service", 2, "gui"),
    Service("com.aiplatform.egress-proxy", "Egress proxy", "aiplatform.egress_proxy", 3),
    Service("com.aiplatform.web-lookup", "Web lookups", "aiplatform.web_lookup", 3),
    Service("com.aiplatform.tool-server", "Tool server", "aiplatform.tool_server", 3),
    Service("com.aiplatform.aivault", "Vault service", "aiplatform.aivault", 3),
    Service(
        "com.aiplatform.docker-api-proxy",
        "Docker API proxy",
        "aiplatform.docker_api_proxy",
        3,
        "gui",
    ),
    Service("com.aiplatform.approval-gate", "Approval gate", "aiplatform.approval_gate", 4),
    Service("com.aiplatform.brain", "Brain", "control_center", 4),
    Service("com.aiplatform.scheduler", "Scheduler", "aiplatform.operations", 8),
    Service("com.aiplatform.config-applier", "Config applier", "aiplatform.release", 4),
    Service("com.aiplatform.release-watcher", "Update watcher", "aiplatform.release", 4, "gui"),
)
"""Every service an update may restart. Colima is not here: its VM changes only at the desk."""

BY_LABEL = {s.label: s for s in SERVICES}
ALL_PYTHON = tuple(s.label for s in SERVICES)

DESK_ONLY: tuple[tuple[str, str], ...] = (
    ("config/policy.yaml", "the hard limits in policy.yaml"),
    ("config/colima.yaml", "the container VM's settings"),
    ("org/profiles/", "a permission profile"),
    ("launchd/", "a service's launchd definition (which account it runs as)"),
    ("scripts/phase0/", "the Phase 0 system setup"),
    ("scripts/phase3/", "the isolation layer's installer"),
)
"""Path prefixes a release may not change from Brain, and what each one is, for the Owner."""

DESK_ACCOUNT = "deskadmin with the owner account also logged in"
"""The deskadmin account and that the owner account is also logged in."""

# The start of the desk command, up to and including target=
_DESK_START = (
    "sudo -H -u owner /bin/sh -ec '"
    "cd /Users/owner/home-ai/repo; "
    'test "$(git branch --show-current)" = main; '
    "changes=$(git status --porcelain); "
    'test -z "$changes"; '
    'test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git; '
    "git fetch origin main; "
    "target="
)
# The end of the desk command, starting with the semicolon before git merge-base
_DESK_END = (
    "; git merge-base --is-ancestor "
    '"$target" FETCH_HEAD; '
    'git merge --ff-only "$target"; '
    'test "$(git rev-parse HEAD)" = "$target"; '
    "git log -1 --oneline' "
    "&& sudo /Users/owner/home-ai/repo/scripts/install/install.sh"
)
# The fetched main commit is substituted at use time, not baked in.
DESK_COMMAND = _DESK_START + "$(git rev-parse FETCH_HEAD)" + _DESK_END
"""What the Owner runs from deskadmin when a release needs the desk."""

DESK_RECOVERY = (
    "If the update stops, keep your local work. "
    "Inspect git status as owner and resolve any differences before retrying."
)
"""What to do if the update stops: keep local work and resolve differences."""


def desk_command_for(commit: str) -> str:
    """Return the desk command with the commit pinned, or empty string.

    Args:
        commit: A 40-character hex commit id to pin in the command.

    Returns:
        The desk command with the commit id substituted, or "" if invalid.
    """
    from aiplatform.release.descriptor import COMMIT

    if not COMMIT.fullmatch(commit):
        return ""
    return _DESK_START + commit + _DESK_END


RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("src/control_center/web/", ("com.aiplatform.brain",)),
    ("pyproject.toml", ALL_PYTHON),
    ("uv.lock", ALL_PYTHON),
    ("config/watchdog.json", ("com.aiplatform.watchdog",)),
    ("config/settings.defaults.yaml", ("com.aiplatform.approval-gate",)),
    ("config/channels.yaml", ("com.aiplatform.brain",)),
    ("config/schedule.yaml", ("com.aiplatform.scheduler",)),
    ("config/models.plan.json", ("com.aiplatform.mlx-worker",)),
)
"""Non-Python files and the services that read them."""


@dataclass
class Impact:
    """What installing a release would do."""

    services: list[str] = field(default_factory=list)
    """Labels to restart, in `SERVICES` order."""
    desk_only: list[str] = field(default_factory=list)
    """Why the release needs the desk, one line per reason; empty when Brain may install it."""

    @property
    def phases(self) -> list[int]:
        """The install phases whose services change, ascending."""
        return sorted({BY_LABEL[label].phase for label in self.services})

    def names(self) -> list[str]:
        """The affected services' names, for the Owner."""
        return [BY_LABEL[label].name for label in self.services]


def module_of(path: str) -> str | None:
    """The dotted module a repository path belongs to, or None outside `src/`.

    A Python file is its own module; any other file inside a package belongs to that package.

    Args:
        path: A path relative to the repository root, with forward slashes.

    Returns:
        The module name, or None.
    """
    if not path.startswith("src/"):
        return None
    parts = path[len("src/") :].split("/")
    if parts[-1].endswith(".py"):
        stem = parts[-1][:-3]
        parts = parts[:-1] if stem == "__init__" else [*parts[:-1], stem]
    else:
        parts = parts[:-1]
    return ".".join(parts) or None


def _modules(src: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for file in src.rglob("*.py"):
        name = module_of(f"src/{file.relative_to(src).as_posix()}")
        if name:
            found[name] = file
    return found


def _parents(name: str) -> list[str]:
    parts = name.split(".")
    return [".".join(parts[:i]) for i in range(1, len(parts) + 1)]


def _imports(name: str, file: Path, known: dict[str, Path]) -> set[str]:
    try:
        tree = ast.parse(file.read_bytes(), str(file))
    except SyntaxError:
        return set()
    package = name if file.name == "__init__.py" else name.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join([*anchor, base] if base else anchor)
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return {parent for f in found for parent in _parents(f) if parent in known}


def closure(src: Path, entry: str, known: dict[str, Path] | None = None) -> set[str]:
    """Every first-party module `python -m entry` can load, following imports in `src`.

    Args:
        src: The release's `src/` folder.
        entry: The package or module launchd runs.
        known: The modules in `src`, if already listed.

    Returns:
        The module names.
    """
    known = known if known is not None else _modules(src)
    todo = [m for m in (*_parents(entry), f"{entry}.__main__") if m in known]
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo.extend(_imports(name, known[name], known) - seen)
    return seen


def _desk_reasons(changed: list[str]) -> list[str]:
    reasons = []
    for prefix, what in DESK_ONLY:
        hits = [p for p in changed if p == prefix or p.startswith(prefix)]
        if hits:
            reasons.append(f"It changes {what} ({', '.join(sorted(hits)[:3])}).")
    return reasons


def _changed_modules(changed: list[str], known: dict[str, Path]) -> set[str]:
    modules: set[str] = set()
    for path in changed:
        name = module_of(path)
        # A data file in a folder without __init__.py belongs to the nearest package above it.
        while name and name not in known and "." in name:
            name = name.rpartition(".")[0]
        if name:
            modules.add(name)
    return modules


def assess(src: Path, changed: Iterable[str]) -> Impact:
    """Which services a change affects and whether it needs the desk.

    Args:
        src: The new release's `src/` folder.
        changed: Paths changed between the installed commit and the new one, relative to the
            repository root.

    Returns:
        The impact.
    """
    changed = list(changed)
    affected: set[str] = set()
    for prefix, labels in RULES:
        if any(p == prefix or p.startswith(prefix) for p in changed):
            affected.update(labels)
    known = _modules(src)
    modules = _changed_modules(changed, known)
    if modules:
        for service in SERVICES:
            if service.label not in affected and modules & closure(src, service.entry, known):
                affected.add(service.label)
    return Impact(
        services=[s.label for s in SERVICES if s.label in affected],
        desk_only=_desk_reasons(changed),
    )
