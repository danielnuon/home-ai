"""Suggestions inside aivault: from Atlas's idea to an approved, undoable change (spec v2 15).

The queue's job may look at candidates and offer suggestions. Only Brain's account may list,
approve, dismiss or pause them, and approving takes the approval gate: the desk asks the gate for
a card, Brain sends the Owner's decision to the gate, and :meth:`SuggestDesk.apply_due` makes the
change only with the token the gate hands over after its hold. The token is bound to a hash that
covers every byte of the change. Anything that goes wrong leaves the note as it was.

Every change goes through ``changes.commit`` as actor ``atlas`` with the suggestion's id as its
``action``, so it can be undone from the journal. The service decides which account may call what;
nothing here checks a user. Queue tasks ag8 to ag11 write the bodies; the docstrings and constants
are the contract (pinned in ``test_pivot_contracts.py``).
"""

import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import NoReturn, Protocol

from aiplatform.aivault.candidates import Candidate
from aiplatform.aivault.suggestions import Suggestion
from aiplatform.ipc import Json
from aiplatform.tool_server.identity import DataClass

TOOL = "vault.apply"
"""The gate tool of every approved suggestion; the gate lets only aivault request it."""
CLASSES = (DataClass.PUBLIC, DataClass.INTERNAL)
MAX_NEW = 3
"""Most suggestions in one offer."""
MAX_OPEN = 6
"""Most suggestions waiting for the Owner."""
MAX_EDIT_CHARS = 60_000
"""Most characters in all of a suggestion's texts, before and after together."""
OPEN_DAYS = 14
LATER_DAYS = 7
"""How long Not now hides a note from Atlas."""
KEEP_DAYS = 30
"""How long an answered suggestion is kept, except ``done`` and ``never``."""
ASK_FOR_S = 900.0
"""How long the desk waits for the gate before a suggestion is open again."""
SHOW_ASKED_S = 30.0
"""How long the list says ``asked``; after that the Owner may tap Approve again."""
DID_MAX = 100
PAUSE_FILE = "paused"
"""An empty file in ``_system/suggestions/`` that exists while the Owner has paused Atlas."""


class Approvals(Protocol):
    """The approval gate as aivault may use it: only for :data:`TOOL`."""

    def request(self, action: Json) -> str:
        """Ask for a card.

        Args:
            action: The structured action.

        Returns:
            The approval's id.

        Raises:
            GateRefusedError: The gate refused or didn't answer.
        """  # noqa: DOC502 the implementation raises it
        ...

    def collect(self, approval: str) -> str:
        """The single-use token of an approved card.

        Args:
            approval: The approval's id.

        Returns:
            The token; the gate hands it over once.

        Raises:
            GateRefusedError: Not approved, already collected, or no answer.
        """  # noqa: DOC502 the implementation raises it
        ...

    def redeem(self, approval: str, token: str, action: Json) -> None:
        """Spend the token on the action about to run.

        Args:
            approval: The approval's id.
            token: The token.
            action: The same action that was requested.

        Raises:
            GateRefusedError: ``held`` inside the gate's hold; any other code is final.
        """  # noqa: DOC502 the implementation raises it
        ...


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def action_of(suggestion: Suggestion) -> Json:
    """The gate action for a suggestion, always the same for the same change.

    ``tool`` is :data:`TOOL`, ``workspace`` ``vault``, ``data_class`` the lower-case class name,
    ``class`` ``R``, ``task_id`` the suggestion's id, and ``args`` has ``suggestion`` (its id),
    ``title`` and ``edits``: one object per edit with ``rel``, ``before`` and ``after``, where a
    text is its SHA-256 in hex and a missing one ``""``. So the approval covers every byte and the
    gate's database holds no note text.

    Args:
        suggestion: The suggestion.

    Returns:
        The action.
    """
    _ = suggestion
    _not_written("ag9-desk-approve")


@dataclass
class SuggestDesk:
    """Every suggestion of one vault.

    One lock covers each method, because the service answers on several threads while the indexer
    thread calls :meth:`apply_due`.

    Methods that take a request raise ``suggestions.SuggestionError`` with a fixed sentence for
    anything they refuse, which the service turns into a refusal.
    """

    root: Path
    areas: Mapping[str, tuple[str, DataClass]]
    """The service's ``AREAS``: slug to name and class."""
    approvals: Approvals | None
    """None (tests, no gate) means nothing can be approved."""
    find: Callable[[str, Mapping[DataClass, Collection[str]]], list[Candidate]]
    """``find(watch list text, paths to skip by class)``: ``candidates.find`` and ``pick`` over
    :data:`CLASSES`, with the index locks held by the service."""
    killed: Callable[[], bool]
    now: Callable[[], datetime]
    """The time in UTC."""
    audit: Callable[[Json], object]
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False)
    _tokens: dict[str, str] = field(default_factory=dict, init=False)
    """Collected tokens by suggestion id, in memory only."""

    def tidy(self) -> None:
        """Drop what is out of date. Called first by every other method but :meth:`pause`.

        - An ``open`` suggestion older than :data:`OPEN_DAYS` days, or whose note's text no longer
          has its ``digest``, becomes ``dropped``.
        - A ``later`` or ``dropped`` one whose ``moved`` is older than :data:`KEEP_DAYS` days is
          removed.
        - A ``never`` one is removed once its note's text no longer has its ``digest``.

        A note that is missing or can't be read counts as changed. ``asked`` and ``done`` ones
        stay as they are. A record that can't be saved or removed is left for the next time.
        """
        _not_written("ag8-desk-offer")

    def candidates(self) -> Json:
        """What Atlas may look at now, for the job.

        Nothing (``{"candidates": [], "watch": ""}``) while :attr:`killed` or paused, or while
        :data:`MAX_OPEN` suggestions are ``open`` or ``asked``. Otherwise the watch list
        (``suggested_edits.WATCH_NOTE``, internal; ``""`` when missing or unreadable) and
        :attr:`find`'s candidates as ``{"rule", "cls", "rel", "title", "area", "detail"}`` with
        ``cls`` in lower case. Notes of ``open`` and ``asked`` suggestions are skipped, and those
        of ``later`` ones for :data:`LATER_DAYS` days.

        Returns:
            ``candidates`` and ``watch``.
        """
        _not_written("ag8-desk-offer")

    def offer(self, request: Json) -> Json:
        """Store the job's suggestions; each is checked and built on its own.

        ``items`` is a list of 1 to :data:`MAX_NEW` objects with exactly ``cls`` (``public`` or
        ``internal``), ``kind``, ``rel``, ``values`` and ``why``. ``why`` is one line of 1 to
        ``suggestions.WHY_MAX`` characters under the character rule of
        ``suggested_edits.check_values``.

        An item is left out when it has a bad field; when its kind and note are ``open``,
        ``asked`` or ``never`` already, or its note is ``later`` for less than
        :data:`LATER_DAYS` days; when ``check_values`` or ``build`` refuses it; when its texts
        are over :data:`MAX_EDIT_CHARS`; when a ``done`` suggestion has the same kind, note and
        ``digest`` (the Owner undid it, or it added a note already); or when :data:`MAX_OPEN` are
        waiting. While killed or
        paused all of them are left out. The id comes from :attr:`now` and random digits.

        Args:
            request: The job's request.

        Returns:
            ``{"stored": <count>, "left_out": <count>}``: never which, or why.

        Raises:
            SuggestionError: "That isn't a list of suggestions." for a bad ``items``.
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = request
        _not_written("ag8-desk-offer")

    def listing(self) -> Json:
        """What waits for the Owner, and whether Atlas is paused.

        ``suggestions`` holds the ``open`` and ``asked`` ones, newest first, each with ``id``,
        ``at``, ``kind``, ``cls`` (lower case), ``title``, ``why``, ``state``, ``problem``,
        ``area`` (the area's name from the front matter of the first edit's ``after``, or ``""``)
        and ``notes`` from ``suggested_edits.shown``. ``state`` is ``asked`` only for
        :data:`SHOW_ASKED_S` seconds after the tap and ``open`` after that. ``paused`` is a bool.

        Returns:
            ``suggestions`` and ``paused``.
        """
        _not_written("ag9-desk-approve")

    def approve(self, request: Json) -> Json:
        """Ask the gate for the card the Owner's tap decides. Nothing is changed yet.

        ``suggestion`` is the id. An ``open`` one gets ``approvals.request(action_of(...))`` and
        is saved as ``asked`` with the approval's id, ``moved`` now and no ``problem``. One that
        is ``asked`` already answers the same approval id, so a second tap after a lost
        connection finishes the first.

        Args:
            request: Brain's request.

        Returns:
            ``{"approval": <id>}``.

        Raises:
            SuggestionError: "That suggestion is gone." for an unknown one or any other state;
                "The approval gate said no. Nothing was changed." for a refusal;
                "The approval gate isn't answering. Nothing was changed." for the code
                ``unreachable`` or without :attr:`approvals`.
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = request
        _not_written("ag9-desk-approve")

    def dismiss(self, request: Json) -> Json:
        """Not now, or don't suggest this, for a suggestion that :meth:`listing` says is ``open``.

        That includes one asked more than :data:`SHOW_ASKED_S` seconds ago, which is then never
        applied. Its token, if any, is forgotten.

        ``suggestion`` is the id and ``answer`` is ``later`` or ``never``, which becomes the
        state; ``moved`` is now and ``edits`` becomes empty.

        Args:
            request: Brain's request.

        Returns:
            ``{}``.

        Raises:
            SuggestionError: "That suggestion is gone." or "Pick later or never.".
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = request
        _not_written("ag9-desk-approve")

    def pause(self, request: Json) -> Json:
        """Stop or restart looking for suggestions; open ones stay.

        ``paused`` must be a bool. It makes or removes :data:`PAUSE_FILE` (mode 0o600, the folder
        made like ``suggestions.save`` does; no link followed).

        Args:
            request: Brain's request.

        Returns:
            ``{"paused": <bool>}``.

        Raises:
            SuggestionError: "That can't be paused." for another value or an ``OSError``.
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = request
        _not_written("ag9-desk-approve")

    def apply_due(self) -> int:
        """Make the changes whose approval is ready. The indexer thread calls it every pass.

        For each ``asked`` suggestion, oldest first:

        1. When ``changes.recent`` over :data:`CLASSES` has a change of actor ``atlas`` with this
           id as its ``action``, a crash hid the success: go to step 5 with that change.
        2. Without a token in memory, ``approvals.collect``. The codes ``not_approved``,
           ``unreachable`` and ``stopped`` wait for the next pass, until ``moved`` is
           :data:`ASK_FOR_S` seconds old; then, and for any other code at once, it is ``open``
           again with the problem "It wasn't approved in time. Nothing was changed.".
        3. ``approvals.redeem`` with the token and :func:`action_of` the record as it is now. The
           code ``held`` waits for the next pass. Any other refusal forgets the token and makes it
           ``open`` with the problem "The approval didn't go through. Nothing was changed.".
        4. Forget the token, then ``changes.commit`` with actor ``atlas``, this id as ``action``
           and the kind ``note`` for ``note.create``, ``file`` for ``note.file``, else ``edit``.
           ``ChangeConflictError`` makes it ``dropped``. Any other ``ChangeError`` or an
           ``OSError`` makes it ``open`` with the problem "The Mac couldn't make the change.
           Nothing was changed.".
        5. It becomes ``done`` with the change's id and no edits.

        Every new state sets ``moved``. Steps 4 and 5 leave one audit line: ``event`` and ``tool``
        :data:`TOOL`, ``component`` ``aivault``, ``actor`` ``atlas``, ``target`` the class,
        ``result`` ``ok``, ``conflict`` or ``failed``, and ``detail`` with the ids of the
        suggestion, the approval and the change; never a title, a path or text. One suggestion
        that fails in an unexpected way doesn't stop the others.

        Returns:
            How many changes were made.
        """
        _not_written("ag10-desk-apply")

    def did(self) -> Json:
        """What Atlas changed, newest first, at most :data:`DID_MAX`.

        One object per ``done`` suggestion whose change ``changes.load`` can read: ``id``,
        ``change``, ``at`` (the change's), ``cls`` (lower case), ``title`` (its ``did``), ``area``
        as in :meth:`listing`, ``notes`` (``shown`` of the change's edits), and

        - ``state``: ``done`` for a change that stands (journal state ``done`` or ``started``),
          else ``undone``;
        - ``blocked_by``: for ``done``, the title of the newest later change in this list that
          stands and touches one of the same paths, else ``""``. Undo that one first;
        - ``edited``: for ``done`` without ``blocked_by``, whether a note is not what the change
          left (``changes.read_note``; one that can't be read counts), so undo would be refused;
        - ``redo``: for ``undone``, the newest ``undo`` in ``changes.recent`` over
          :data:`CLASSES` that took it back and stands; undoing that puts the change back. Else
          ``""``.

        Returns:
            ``{"changes": [...]}``.
        """
        _not_written("ag11-desk-did")

    def forget_change(self, action: str) -> None:
        """Remove the ``done`` suggestion of a change whose record the Owner removed.

        Args:
            action: The change's ``action``; one that isn't a suggestion's id does nothing.

        Raises:
            SuggestionError: From ``suggestions.remove``.
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = action
        _not_written("ag11-desk-did")
