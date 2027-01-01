"""Who is calling the tool server, and what their profile lets them do (spec 14.2, 10.4).

The pipeline engine starts every agent with an identity: the employee, its profile, the tools
on its own list, its workspace, data class and principals, and its branch. The profile table
below is the starting template for the 17 profiles in 14.2. It is read-only here; role files
(``org/profiles/*``) replace it in Phase 11, and only the Owner can widen it (10.4).
"""

from dataclasses import dataclass, field
from enum import IntEnum


class DataClass(IntEnum):
    """Data classes in order of sensitivity (section 9)."""

    PUBLIC = 0
    INTERNAL = 1
    RESTRICTED = 2


@dataclass(frozen=True)
class Profile:
    """A permission profile: the most a role with it may do."""

    code: str
    tools: frozenset[str]
    network: frozenset[str] = frozenset({"none"})
    write_globs: tuple[str, ...] = ()
    """Paths, relative to the worktree, that ``fs.write`` and ``fs.patch`` may change."""


_READ = frozenset({"fs.read", "fs.list", "fs.search", "git.status", "git.diff", "git.log"})
_PLATFORM = frozenset(
    {"platform.describe", "platform.status", "directory.search", "directory.profile", "calc.run"}
)
_PERSONAL = frozenset(
    {
        "records.read",
        "records.write",
        "records.history",
        "records.revert",
        "mail.draft",
        "calendar.list",
        "calendar.freebusy",
        "calendar.upsert_own",
        "contacts.read",
        "docs.intake",
        "reminder.schedule",
        "knowledge.search",
        "notes.draft",
        "notes.list",
        "notes.read",
        "notes.search",
    }
)
_WRITE = frozenset({"fs.write", "fs.patch", "git.worktree_create", "git.commit"})
_LEAD = frozenset(
    {
        "pipeline.start",
        "pipeline.status",
        "pipeline.submit_artifact",
        "pipeline.request_gate",
        "notify.owner",
        "gate.request",
        "cost.status",
        "calc.run",
        "work.route",
        "work.handoff",
        "work.propose_resolution",
        "work.status",
    }
)

PROFILES: dict[str, Profile] = {
    "P01": Profile(
        "P01", _PERSONAL | _LEAD | _PLATFORM | {"calendar.invite", "web.lookup", "chats.search"}
    ),
    "P02": Profile(
        "P02",
        _READ | _WRITE | _LEAD | {"web.research", "web.lookup", "docs.create"},
        frozenset({"none", "research"}),
        ("**",),
    ),
    "P03": Profile("P03", _READ | _LEAD | {"git.merge_integration"}),
    "P04": Profile(
        "P04", _READ | _WRITE | _LEAD | {"exec.run"}, frozenset({"none", "registries"}), ("**",)
    ),
    "P05": Profile(
        "P05", _PLATFORM | {"settings.propose", "work.route", "work.status", "transcript.read"}
    ),
    "P06": Profile("P06", frozenset({"records.read", "records.write", "docs.intake"})),
    "P07": Profile(
        "P07", _READ | _WRITE | {"docs.create", "docs.validate"}, write_globs=("docs/**",)
    ),
    "P08": Profile(
        "P08",
        _READ | {"web.research", "knowledge.search", "docs.create", "cost.status"},
        frozenset({"none", "research", "docs"}),
        ("docs/**",),
    ),
    "P09": Profile(
        "P09", _READ | _WRITE | {"exec.run"}, frozenset({"none", "registries", "docs"}), ("src/**",)
    ),
    "P10": Profile(
        "P10",
        _READ | _WRITE | {"exec.run"},
        frozenset({"none", "registries"}),
        ("ci/**", ".github/**", "deploy/**", "docker/**", "monitoring/**"),
    ),
    "P11": Profile(
        "P11", _READ | _WRITE | {"exec.run"}, frozenset({"none", "registries"}), ("tests/**",)
    ),
    "P12": Profile("P12", _READ | {"fs.write", "docs.create"}, write_globs=("reviews/**",)),
    "P13": Profile(
        "P13",
        _READ | _WRITE | {"exec.run", "browser.task"},
        frozenset({"none", "registries"}),
        ("validation/**",),
    ),
    "P14": Profile(
        "P14", _READ | _WRITE | {"docs.create", "docs.validate"}, write_globs=("docs/**",)
    ),
    "P15": Profile("P15", _READ | {"transcript.read", "cost.status", "exec.run"}),
    "P16": Profile("P16", _PERSONAL | {"web.research"}, frozenset({"none", "research"})),
    "P17": Profile("P17", _PERSONAL | {"finance.import", "analysis.run"}),
}


@dataclass(frozen=True)
class Identity:
    """A caller as the pipeline engine registered it."""

    agent: str
    profile: str
    workspace: str
    """The workspace's folder: a worktree, idea workspace or domain folder."""
    workspace_class: DataClass = DataClass.INTERNAL
    clearance: DataClass = DataClass.INTERNAL
    """The highest data class the identity may touch."""
    principals: frozenset[str] = frozenset()
    tools: frozenset[str] | None = None
    """Persona grants. Legacy identities without a list have no vault access."""
    branch: str = ""
    task: str = ""
    lane: str = "development"
    owner: bool = False
    """True for containers the Owner starts; they go first in the development lane (8.11.2)."""
    interactive: bool = False
    """True for interactive captures (voice notes, photos); they go first in operations."""
    seen_restricted: bool = False
    """The session has seen restricted data, so it may not reach the web (14.9 rule 7)."""
    extra: dict[str, str] = field(default_factory=dict)
