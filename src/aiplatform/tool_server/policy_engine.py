"""The policy engine: allow, deny or ask the gate, for every tool call (spec 10.4, 6.3, C2).

Deny by default. A call is allowed only when the tool is under the ``policy.yaml`` ceiling, in the
caller's profile and on the employee's own list; its target is inside the caller's workspace;
and the data class and principal scope permit it. Destructive or external actions are sent to
the approval gate. The engine decides only; the server audits and carries out the decision.
"""

import fnmatch
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from aiplatform.isolation.paths import PathEscapeError, contain
from aiplatform.policy import Policy
from aiplatform.tool_server.identity import PROFILES, DataClass, Identity

ASK_GATE = frozenset(
    {
        "git.merge_main",
        "mail.send",
        "calendar.invite",
        "messages.send",
        "shortcut.run",
        "repo.archive",
        "video.generate",
    }
)
"""Destructive or external actions: always decided by the approval gate (section 11)."""

ENGINE_ONLY = frozenset({"git.push", "forge.sync", "repo.create"})
"""No agent identity holds these; the pipeline engine calls them on stage events (6.3)."""

FS_TOOLS = frozenset({"fs.read", "fs.list", "fs.search", "fs.write", "fs.patch"})
FS_WRITES = frozenset({"fs.write", "fs.patch"})
PROTECTED_PARTS = (".git/hooks", ".git/config", ".git/info", ".gitmodules")
"""Executable or configuration surfaces an agent may never write (10.6). Writes refuse any path
through ``.git`` (a folder, or a linked worktree's pointer file), which covers all of these."""
PROTECTED_NAMES = frozenset({"policy.yaml", "workspaces.yaml", "colima.yaml", "models.lock"})
AGENT_BRANCHES = ("agent/", "maint/")


class Verdict(StrEnum):
    """What happens to a call."""

    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"


@dataclass(frozen=True)
class Decision:
    """The verdict and why."""

    verdict: Verdict
    reason: str

    @property
    def allowed(self) -> bool:
        """True only for an outright allow."""
        return self.verdict is Verdict.ALLOW


def _deny(reason: str) -> Decision:
    return Decision(Verdict.DENY, reason)


class PolicyEngine:
    """Decides calls against ``policy.yaml`` and the profile table."""

    def __init__(self, policy: Policy) -> None:
        """Use ``policy`` as the ceiling."""
        self.policy = policy

    def decide(self, who: Identity, tool: str, args: dict[str, Any]) -> Decision:
        """Allow, deny or ask, with the reason.

        Args:
            who: The caller.
            tool: The tool name.
            args: The call's arguments.

        Returns:
            The decision.
        """
        refusal = self._tool_refusal(who, tool)
        if refusal is None:
            refusal = self._scope_refusal(who, args)
        if refusal is None and tool in FS_TOOLS:
            refusal = self._fs_refusal(who, tool, args)
        if refusal is None and tool == "exec.run":
            refusal = self._exec_refusal(who, args)
        if refusal is None and tool in ("web.research", "web.lookup", "browser.task"):
            refusal = self._web_refusal(who)
        if refusal is not None:
            return _deny(refusal)
        if tool in ASK_GATE:
            return Decision(Verdict.ASK, f"{tool} needs the approval gate")
        return Decision(Verdict.ALLOW, "within profile, workspace and scope")

    def _tool_refusal(self, who: Identity, tool: str) -> str | None:
        profile = PROFILES.get(who.profile)
        checks = (
            (
                tool.split(".")[0] in self.policy.never or tool in self.policy.never,
                f"{tool} is on the never list",
            ),
            (tool not in self.policy.tools, f"{tool} is not under the policy.yaml ceiling"),
            (tool in ENGINE_ONLY, f"{tool} is held by no agent identity"),
            (profile is None, f"unknown profile {who.profile}"),
            (
                profile is not None and tool not in profile.tools,
                f"{tool} is not in profile {who.profile}",
            ),
            (
                tool.startswith("notes.") and who.tools is None,
                "vault access needs explicit persona grants",
            ),
            (
                who.tools is not None and tool not in who.tools,
                f"{tool} is not on {who.agent}'s own tool list",
            ),
        )
        return next((reason for failed, reason in checks if failed), None)

    @staticmethod
    def _scope_refusal(who: Identity, args: dict[str, Any]) -> str | None:
        if who.workspace_class > who.clearance:
            return "the workspace's data class is above the caller's clearance"
        principal = args.get("principal")
        if principal is not None and (
            not isinstance(principal, str) or principal not in who.principals
        ):
            return f"principal {principal} is outside the caller's scope"
        return None

    def _fs_refusal(self, who: Identity, tool: str, args: dict[str, Any]) -> str | None:
        try:
            target = contain(Path(who.workspace), str(args.get("path", ".")))
        except PathEscapeError as exc:
            return str(exc)
        except FileNotFoundError:
            return "the workspace does not exist"
        if tool not in FS_WRITES:
            return None
        return self._write_refusal(who, target)

    @staticmethod
    def _write_refusal(who: Identity, target: Path) -> str | None:
        rel = target.relative_to(Path(who.workspace).resolve()).as_posix()
        # Compare case-folded: APFS is case-insensitive, so .GIT/Hooks is .git/hooks on the Mac.
        folded = rel.casefold()
        parts = folded.split("/")
        globs = PROFILES[who.profile].write_globs
        checks = (
            (
                ".git" in parts or ".gitmodules" in parts,
                f"{rel} is inside Git's own files (10.6); Git tools change those",
            ),
            (
                parts[-1] in PROTECTED_NAMES or "org/profiles" in folded,
                f"{rel} is a policy file only the Owner changes (10.4)",
            ),
            (
                not who.branch.startswith(AGENT_BRANCHES),
                "writes are allowed only on agent/* or maint/* branches",
            ),
            (
                not any(fnmatch.fnmatch(rel, glob) for glob in globs),
                f"profile {who.profile} may not write {rel}",
            ),
        )
        return next((reason for failed, reason in checks if failed), None)

    def _exec_refusal(self, who: Identity, args: dict[str, Any]) -> str | None:
        if args.get("host") or self.policy.host_execution != "deny":
            return "host execution is denied (10.4)"
        if args.get("class") not in self.policy.classes:
            return f"unknown container class {args.get('class')}"
        network = str(args.get("network", "none"))
        if network not in self.policy.network_profiles:
            return f"unknown network profile {network}"
        if network not in PROFILES[who.profile].network:
            return f"network profile {network} is not in profile {who.profile}"
        if network != "none" and (
            who.workspace_class is DataClass.RESTRICTED or who.seen_restricted
        ):
            return "restricted work gets no network (14.9 rule 7)"
        return None

    @staticmethod
    def _web_refusal(who: Identity) -> str | None:
        if who.workspace_class is DataClass.RESTRICTED or who.seen_restricted:
            return "web access is refused for restricted work (14.9 rule 7)"
        return None
