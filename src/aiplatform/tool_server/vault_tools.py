"""``notes.*``: how an agent reads and drafts vault notes, through ``aivault`` (spec v2 7.1).

Security-critical. Agents never open vault files; the tool server (user ``aitools``) calls the
vault service's ``job.*`` ops for them. The policy engine has already checked the tool against
the policy ceiling, the profile and the agent's own list. These handlers add the class rules,
all in :func:`class_for`:

- **Reads** (``notes.read``, ``notes.list``, ``notes.search``) may name a class at or below the
  job's workspace class. A public job never reads internal notes, and an internal job never
  reads restricted ones, even when the agent's clearance would allow it.
- **Drafts** (``notes.draft``) go to a class at or above the workspace class (writing up never
  leaks) and at or below the clearance. A caller that has seen restricted data
  (``seen_restricted``) drafts only into restricted.
- Nothing here writes anything but a new file under ``<class>/drafts/``; the service refuses
  everything else anyway.

Queue tasks vt1 (bodies) and vt2 (adversarial tests) fill this in. The docstrings, signatures and
constants are Claude's contract (pinned in ``tests/aiplatform/test_pivot_contracts.py``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NoReturn

from aiplatform.aivault.client import AivaultClient
from aiplatform.tool_server.identity import DataClass, Identity

TOOLS = ("notes.read", "notes.list", "notes.search", "notes.draft")
WRITE_TOOLS = ("notes.draft",)
CLASS_BY_NAME = {"public": DataClass.PUBLIC, "internal": DataClass.INTERNAL,
                 "restricted": DataClass.RESTRICTED}  # fmt: skip
SEARCH_LIMIT = 20
"""``notes.search`` default; the caller may ask for 1 to 50."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class VaultToolError(ValueError):
    """The call breaks a class rule or is malformed; the tool server answers ``error``."""


def class_for(who: Identity, args: dict[str, Any], *, write: bool) -> DataClass:
    """The class this call may use, or :class:`VaultToolError`.

    Steps, in order:

    1. ``args["cls"]`` must be a key of :data:`CLASS_BY_NAME` (a ``str``); otherwise
       ``VaultToolError("cls must be public, internal or restricted")``.
    2. ``cls > who.clearance`` -> ``VaultToolError("<cls> is above the caller's clearance")``.
    3. Reads (``write`` is False): ``cls > who.workspace_class`` ->
       ``VaultToolError("<cls> is above this job's class")``.
    4. Writes: ``cls < who.workspace_class`` ->
       ``VaultToolError("a draft can't go below this job's class")``; then
       ``who.seen_restricted and cls != DataClass.RESTRICTED`` ->
       ``VaultToolError("this job has seen restricted data; drafts go to restricted only")``.

    ``<cls>`` is the lower-case class name.

    Args:
        who: The caller.
        args: The tool arguments.
        write: Whether the tool writes (``notes.draft``).

    Returns:
        The class to pass to the vault service.
    """
    _ = (who, args, write)
    _not_written("vt1-vault-tools")


def _str(args: dict[str, Any], name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value:
        raise VaultToolError(f"{name} must be a non-empty string")
    return value


@dataclass(frozen=True)
class VaultTools:
    """Handlers for ``notes.read``, ``notes.list``, ``notes.search`` and ``notes.draft``.

    Each handler is ``(who, args) -> dict``. It first calls ``class_for(who, args,
    write=<tool in WRITE_TOOLS>)``, then one :class:`AivaultClient` method, and returns that
    method's answer unchanged. A ``VaultCallError`` from the client becomes
    ``VaultToolError(f"{exc.code}: {exc.message}")``.

    - ``notes.read``: ``client.read(cls, _str(args, "rel"))``.
    - ``notes.list``: ``client.list(cls, _str(args, "folder"))``.
    - ``notes.search``: ``client.search(cls, _str(args, "query"), limit)`` where ``limit`` is
      ``args.get("limit", SEARCH_LIMIT)``; it must be an ``int`` (not a ``bool``) from 1 to 50,
      otherwise ``VaultToolError("limit must be a whole number from 1 to 50")``.
    - ``notes.draft``: ``client.draft(cls, _str(args, "name"), _str(args, "text"))``.
    """

    client: AivaultClient

    def handlers(self) -> dict[str, Callable[[Identity, dict[str, Any]], dict[str, Any]]]:
        """The tool name to handler map the tool server merges into its own."""
        return {
            "notes.read": self.read,
            "notes.list": self.list,
            "notes.search": self.search,
            "notes.draft": self.draft,
        }

    def read(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """One note's text."""
        _ = (who, args)
        _not_written("vt1-vault-tools")

    def list(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """Note names in one folder."""
        _ = (who, args)
        _not_written("vt1-vault-tools")

    def search(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """Full-text hits in one class."""
        _ = (who, args)
        _not_written("vt1-vault-tools")

    def draft(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """A new note in ``<cls>/drafts/``."""
        _ = (who, args)
        _not_written("vt1-vault-tools")
