"""What ``aivault`` answers, by caller (spec v2 section 7.1; design: aivault-design.md).

One handler for the socket. The caller is the peer user ID the kernel reports, never anything in
the request. Brain (``aiportal``) gets public and internal rollups, notes and Capture; restricted
data answers ``step_up_required`` until the step-up slice. The tool server (``aitools``) gets
reads, lists, search and drafts in the one class its request names; the tool server has already
checked the job's class and grant. Root gets two lists for the daily brief, the open notes and the
reminders with warranty dates, and nothing else. Everyone else is ``forbidden``.

Every path goes through :func:`aiplatform.vault.layout.open_note`; the only writes are new
``.md`` files in ``captures/`` (Brain) and ``drafts/`` (jobs). Rollups and indexes are per class
and live in ``_system/`` (aivault only), so restricted text never shares a file with other
classes.
"""

import errno
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from aiplatform.aivault import changes, extras, listings
from aiplatform.ipc import Json
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import layout
from aiplatform.vault.index import Index
from aiplatform.vault.layout import (
    SUBDIRS,
    SYSTEM,
    VaultPathError,
    _walk,
    class_dir,
    open_note,
)
from aiplatform.vault.migrate import front_matter, slug
from aiplatform.vault.notes import MAX_NOTE_BYTES, NoteError, parse_note, split_front_matter
from aiplatform.vault.rollup import rollup, to_json
from aiplatform.vault.scan import scan_class
from aiplatform.vault.watch import Stamp, changed

AREAS: dict[str, tuple[str, DataClass]] = {
    "engineering": ("Engineering", DataClass.PUBLIC),
    "side-projects": ("Side projects", DataClass.PUBLIC),
    "home-yard": ("Home and yard", DataClass.INTERNAL),
    "vehicles": ("Vehicles", DataClass.INTERNAL),
    "family-admin": ("Family admin", DataClass.INTERNAL),
    "career": ("Career", DataClass.INTERNAL),
    "finances": ("Finances", DataClass.RESTRICTED),
    "rental": ("Rental", DataClass.RESTRICTED),
    "health": ("Health", DataClass.RESTRICTED),
}
"""The default areas (spec v2 7.1) and each one's class. An area's class decides who sees it."""
BRAIN_CLASSES = (DataClass.PUBLIC, DataClass.INTERNAL)
"""What Brain may see without a step-up."""
_HIDDEN_AREAS = tuple(sorted(area for area, (_, cls) in AREAS.items() if cls not in BRAIN_CLASSES))
"""Areas whose notes stay out of Brain's lists, whatever folder they are in."""
_NO_AREA = "no-area"
"""The slug Brain gets for notes without an area, so their card has an address of its own."""
CLASS_NAMES = {c.name.lower(): c for c in DataClass}
LISTS = ("open_projects", "overdue", "due_soon", "waiting", "obligations")
TODAY_LISTS = ("overdue", "due_soon", "waiting")
TODAY_LIMIT = 20
TITLE_MAX = 120
CAPTURE_MAX = 10_000
CAPTURES_PER_DAY = 200
VIEW_GRANT_S = 300.0
"""How long one spent proof opens restricted notes to Brain (5 minutes, as for Finance)."""
VIEW_PURPOSE = "restricted_view:vault"
DRAFT_MAX = 200_000
DRAFT_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,80}\.md")
IDEA_NAME = re.compile(r"idea-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}\.md")
"""The note name of a framed idea (``jobs/idea_sessions.py`` makes the id)."""
IDEA_VERSIONS = 20
"""Notes one idea may leave: the vault never replaces a note, so framing again adds one."""
IDEAS_PER_DAY = 50
LIST_MAX = 2_000
SEARCH_LIMIT = 50
QUERY_MAX = 200
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")


class Refusal(Exception):
    """An answer of ``{"ok": false}`` with an error code."""

    def __init__(self, code: str, message: str) -> None:
        """Keep the code and message.

        Args:
            code: ``bad_request``, ``forbidden``, ``not_found``, ``refused``,
                ``step_up_required`` or ``too_large``.
            message: Plain words for the log and the page.
        """
        super().__init__(message)
        self.code = code


def _text(request: Json, key: str, limit: int) -> str:
    value = request.get(key)
    if not isinstance(value, str):
        raise Refusal("bad_request", f"{key} must be text")
    if len(value) > limit:
        raise Refusal("too_large", f"{key} is longer than {limit} characters")
    return value


def _cls(request: Json, allowed: tuple[DataClass, ...]) -> DataClass:
    cls = CLASS_NAMES.get(request.get("cls"))  # type: ignore[arg-type]
    if cls is None:
        raise Refusal("bad_request", "cls must be public, internal or restricted")
    if cls not in allowed:
        raise Refusal("step_up_required", "restricted notes need a passkey step-up")
    return cls


def _read(root: Path, cls: DataClass, rel: str) -> str:
    """A note's text through ``open_note`` (no links, no hard links, no hidden names)."""
    try:
        fd = open_note(root, cls, rel)
    except VaultPathError as exc:
        raise Refusal("refused", str(exc)) from exc
    except OSError as exc:
        raise Refusal("not_found", "No such note.") from exc
    with os.fdopen(fd, "rb") as src:
        data = src.read(MAX_NOTE_BYTES + 1)
    if len(data) > MAX_NOTE_BYTES:
        raise Refusal("too_large", "The note is too large to show.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refusal("refused", "The note is not UTF-8.") from exc


def _create(root: Path, cls: DataClass, rel: str, text: str, actor: str = "owner") -> None:
    """Write a new note as a recorded change that can be undone.

    ``FileExistsError`` when the name is taken.
    """
    try:
        names = layout.parts(rel, cls)
    except VaultPathError as exc:
        raise Refusal("refused", str(exc)) from exc
    if len(names) != 2 or names[0] not in layout.WRITABLE:
        raise Refusal("refused", "new notes go directly inside drafts/ or captures/")
    if not names[1].endswith(layout.NOTE_SUFFIX):
        raise Refusal("refused", "new notes must end in .md")
    kind = {"captures": "capture", "drafts": "draft"}.get(names[0], "note")
    edits = (changes.Edit(rel, None, text),)
    try:
        changes.commit(root, cls, edits, actor=actor, kind=kind, now=datetime.now(UTC))
    except changes.ChangeConflictError:
        raise FileExistsError from None
    except changes.ChangeError as exc:
        raise Refusal("refused", str(exc)) from exc
    except FileNotFoundError:
        raise Refusal("refused", "The folder does not exist yet.") from None
    except OSError:
        raise Refusal("refused", "The Mac couldn't write the note. Try again.") from None


def _hidden_text(cls: DataClass, rel: str, text: str | None) -> bool:
    """Whether a note's text puts it in a hidden area, or in one that can't be read."""
    if text is None:
        return False
    try:
        return parse_note(text, rel=rel, cls=cls).area in _HIDDEN_AREAS
    except NoteError:
        return True


def _hidden_edit(root: Path, cls: DataClass, edit: changes.Edit) -> bool:
    """Whether the note is hidden before or after the edit, or as it is today."""
    try:
        today = changes.read_note(root, cls, edit.rel)
    except (changes.ChangeError, OSError):
        return True
    return any(_hidden_text(cls, edit.rel, text) for text in (edit.before, edit.after, today))


def _changed_notes(root: Path, found: list[changes.Change]) -> list[list[Json]]:
    """For each change, newest first, which notes it touched and how, never their text.

    A path often holds the title's words, so a change that touches a note Brain's lists leave out
    has only empty paths. So have the older changes to those paths: a note may have been moved or
    put in a hidden area later. ``found`` must hold every newer change to notes of its classes.
    """
    hidden: set[tuple[DataClass, str]] = set()
    answer: list[list[Json]] = []
    for change in found:
        paths = {(change.cls, edit.rel) for edit in change.edits}
        hide = bool(paths & hidden) or any(
            _hidden_edit(root, change.cls, edit) for edit in change.edits
        )
        if hide:
            hidden |= paths
        rows: list[Json] = []
        for edit in change.edits:
            how = "added" if edit.before is None else "removed" if edit.after is None else "changed"
            rows.append({"rel": "" if hide else edit.rel, "change": how})
        answer.append(rows)
    return answer


def _add(
    into: dict[str, list[dict[str, Any]]], lists: dict[str, Any], cls: DataClass, area: str
) -> None:
    """Add one class's rollup lists for an area, tagging each item with its class and area."""
    for name in LISTS:
        items = lists.get(name)
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                into[name].append(item | {"cls": cls.name.lower(), "area": area})
    last = lists.get("last_activity")
    if isinstance(last, int | float) and not isinstance(last, bool):
        into["_last"].append({"t": float(last)})


def _clean(text: str) -> str:
    """Text with control characters other than newline removed."""
    return _CONTROL.sub("", text.replace("\r\n", "\n"))


JOBS_CLASSES = (DataClass.PUBLIC, DataClass.INTERNAL)
"""Classes the queue's non-code job runner may read and draft in; restricted jobs are refused."""
JOB_OPS = ("job.read", "job.list", "job.search", "job.draft")
SUGGEST_OPS = ("job.candidates", "job.suggest")
"""Atlas's suggestions (spec v2 section 15), for the queue's account only, never the tool server."""
AUDITED = (
    "job.read",
    "job.list",
    "job.search",
    "job.draft",
    "brain.capture",
    "brain.idea",
    "brain.file",
    "brain.undo",
    "brain.forget",
    "job.suggest",
    "brain.approve_suggestion",
    "brain.dismiss_suggestion",
    "brain.pause_atlas",
)
"""Ops that leave an audit line (design R8); Brain reads are not logged."""


@dataclass
class VaultService:
    """The handler and the indexer state for one vault root.

    Restricted notes reach Brain only after a passkey step-up (spec v2 7.1, decision 252's
    pattern). Brain forwards the Owner's proof as ``proof`` on ``brain.area`` or
    ``brain.note``; :meth:`stepped_up` spends it at the gate (purpose
    ``restricted_view:vault``) and opens a grant of :data:`VIEW_GRANT_S` seconds, held in
    memory only. The gate's kill switch ends the grant. Queue task vs2b makes
    ``brain.area``, ``brain.note`` and ``brain.areas`` use :meth:`stepped_up`.
    """

    root: Path
    brain_uid: int
    tools_uid: int
    jobs_uid: int | None = None
    """The local queue's non-code job runner (the Owner's account); None turns it off. It gets
    the tool server's job ops, but only for :data:`JOBS_CLASSES`, and never if it shares a user
    ID with Brain or the tool server."""
    brief_uid: int | None = None
    """The scheduler that writes the daily brief (root); None turns it off. It gets one op."""
    today: Callable[[], date] = field(default=lambda: datetime.now(UTC).date())
    audit: Callable[[Json], object] = field(default=lambda _event: None)
    redeem_view_proof: Callable[[str], bool] | None = None
    """Spends a proof at the gate; None (tests, no gate) means no proof is ever good."""
    killed: Callable[[], bool] = field(default=lambda: False)
    """True while the gate's kill switch is on."""
    clock: Callable[[], float] = field(default=time.monotonic)
    _grant_until: float | None = field(default=None, init=False)
    _grant_lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    _indexes: dict[DataClass, Index] = field(default_factory=dict, init=False)
    _locks: dict[DataClass, threading.Lock] = field(default_factory=dict, init=False)
    _stamps: dict[DataClass, Stamp] = field(default_factory=dict, init=False)
    _capture_lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    _rolled_on: date | None = field(default=None, init=False)

    # --- indexing ------------------------------------------------------------------------

    def _system(self) -> Path:
        return self.root / SYSTEM

    def index(self, cls: DataClass) -> Index:
        """The class's own index (created and migrated on first use)."""
        if cls not in self._indexes:
            conn = sqlite3.connect(
                self._system() / f"index-{cls.name.lower()}.sqlite",
                isolation_level=None,
                check_same_thread=False,
            )
            index = Index(conn)
            index.migrate()
            self._indexes[cls] = index
            self._locks[cls] = threading.Lock()
        return self._indexes[cls]

    def refresh(self) -> list[DataClass]:
        """Rescan and re-roll the changed classes, and every indexed class on a new day.

        Due and overdue lists move at midnight even when no note changed.

        Returns:
            The classes whose rollup was written.
        """
        today = self.today()
        todo, new_stamps = changed(self.root, self._stamps)
        # Track which classes need scanning (from changed())
        scanned = set(todo)
        # Re-roll classes already indexed if the day changed
        if self._rolled_on is not None and today != self._rolled_on:
            for cls in list(self._indexes):
                if cls not in todo:
                    todo.append(cls)
        for cls in todo:
            index = self.index(cls)
            with self._locks[cls]:
                if cls in scanned:
                    scan_class(self.root, cls, index)
                data = to_json(rollup(index, today))
            path = self._system() / f"rollup-{cls.name.lower()}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, allow_nan=False))
            os.replace(tmp, path)
        self._stamps = new_stamps
        self._rolled_on = today
        return todo

    def _rollup(self, cls: DataClass) -> tuple[dict[str, Any], datetime | None]:
        path = self._system() / f"rollup-{cls.name.lower()}.json"
        try:
            info = os.lstat(path)
            if not stat.S_ISREG(info.st_mode):
                return {}, None
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return {}, None
        areas = data.get("areas") if isinstance(data, dict) else None
        when = datetime.fromtimestamp(info.st_mtime, UTC)
        return (areas if isinstance(areas, dict) else {}), when

    def _problems(self, cls: DataClass) -> int:
        index = self.index(cls)
        with self._locks[cls]:
            row = index.conn.execute("SELECT count(*) FROM problems").fetchone()
        return int(row[0])

    # --- step-up -------------------------------------------------------------------------

    def stepped_up(self, proof: object) -> bool:
        """Whether a restricted Brain read may go ahead now.

        Under ``self._grant_lock``, in order:

        1. ``self.killed()`` is true -> clear the grant (``_grant_until = None``), return False.
        2. A live grant (``_grant_until`` is not None and ``self.clock() < _grant_until``) ->
           True, without spending ``proof``.
        3. Clear any expired grant. ``proof`` that is not a non-empty ``str``, or
           ``redeem_view_proof`` is None -> False.
        4. ``self.redeem_view_proof(proof)`` false -> False. Any exception it raises counts as
           false (catch ``Exception``) and is not re-raised.
        5. Otherwise set ``_grant_until = self.clock() + VIEW_GRANT_S`` and return True.

        Args:
            proof: The ``proof`` field Brain sent, if any.

        Returns:
            True when restricted notes may be served to Brain for this request.
        """
        with self._grant_lock:
            if self.killed():
                self._grant_until = None
                return False
            if self._grant_until is not None and self.clock() < self._grant_until:
                return True
            self._grant_until = None
            if not isinstance(proof, str) or not proof or self.redeem_view_proof is None:
                return False
            try:
                good = self.redeem_view_proof(proof)
            except Exception:  # noqa: BLE001 (a gate failure is a refusal, never a grant)
                return False
            if not good:
                return False
            self._grant_until = self.clock() + VIEW_GRANT_S
            return True

    # --- dispatch ------------------------------------------------------------------------

    def handle(self, uid: int, request: Json) -> Json:
        """Answer one request from the caller with user ID ``uid``."""
        op = request.get("op")
        table: dict[int, dict[str, Callable[[Json], Json]]] = {
            self.brain_uid: {
                "brain.areas": self.brain_areas,
                "brain.area": self.brain_area,
                "brain.note": self.brain_note,
                "brain.today": self.brain_today,
                "brain.search": self.brain_search,
                "brain.recent": self.brain_recent,
                "brain.capture": self.brain_capture,
                "brain.idea": self.brain_idea,
                "brain.changes": self.brain_changes,
                "brain.change": self.brain_change,
                "brain.undo": self.brain_undo,
                "brain.forget": self.brain_forget,
            },
            self.tools_uid: {
                "job.read": self.job_read,
                "job.list": self.job_list,
                "job.search": self.job_search,
                "job.draft": self.job_draft,
            },
        }
        if self.jobs_uid is not None and self.jobs_uid not in table:
            table[self.jobs_uid] = {op: self._jobs_op for op in JOB_OPS}
        if self.brief_uid is not None and self.brief_uid not in table:
            table[self.brief_uid] = {
                "brief.notes": self.brief_notes,
                "brief.extras": self.brief_extras,
            }
        ops = table.get(uid, {})
        if not isinstance(op, str) or op not in ops:
            return {"ok": False, "error": "forbidden", "message": "Not an operation for you."}
        try:
            answer: Json = {"ok": True} | ops[op](request)
        except Refusal as exc:
            answer = {"ok": False, "error": exc.code, "message": str(exc)}
        if op in AUDITED:
            self._audit(uid, op, request, answer)
        return answer

    def _audit(self, uid: int, op: str, request: Json, answer: Json) -> None:
        """One audit line per job op and capture: class and path, never content or queries."""
        path = next(
            (
                v
                for k in ("rel", "name", "folder", "change")
                if isinstance(v := request.get(k), str)
            ),
            "",
        )
        self.audit(
            {
                "event": "aivault.op",
                "component": "aivault",
                "actor": {self.brain_uid: "brain", self.tools_uid: "tools"}.get(uid, "jobs"),
                "tool": op,
                "target": str(request.get("cls", "")),
                "result": "ok" if answer.get("ok") else str(answer.get("error")),
                "detail": {"path": path},
            }
        )

    # --- Brain ---------------------------------------------------------------------------

    def _merged(self) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], datetime | None]:
        """Public and internal rollups merged by area; restricted areas are left out."""
        merged: dict[str, dict[str, list[dict[str, Any]]]] = {}
        newest: datetime | None = None
        for cls in BRAIN_CLASSES:
            areas, when = self._rollup(cls)
            newest = max(filter(None, (newest, when)), default=None)
            for area, lists in areas.items():
                if isinstance(lists, dict) and AREAS.get(area, ("", cls))[1] in BRAIN_CLASSES:
                    empty: dict[str, list[dict[str, Any]]] = {
                        name: [] for name in (*LISTS, "_last")
                    }
                    _add(merged.setdefault(area, empty), lists, cls, area)
        return merged, newest

    @staticmethod
    def _card_class(area: str) -> str:
        return AREAS.get(area, ("", DataClass.INTERNAL))[1].name.lower()

    def brain_areas(self, _request: Json) -> Json:
        """Every area Brain may see, with counts, and areas a capture may go to."""
        merged, newest = self._merged()
        cards = []
        for area, lists in sorted(merged.items(), key=lambda kv: AREAS.get(kv[0], (kv[0],))[0]):
            last = max((t["t"] for t in lists["_last"]), default=None)
            cards.append(
                {
                    "slug": area or _NO_AREA,
                    "name": AREAS.get(area, (area or "No area",))[0],
                    "cls": self._card_class(area),
                    **{name: len(lists[name]) for name in LISTS},
                    "last_activity": (
                        datetime.fromtimestamp(last, UTC).isoformat() if last is not None else None
                    ),
                }
            )
        # Build destinations: areas in BRAIN_CLASSES whose folders include captures
        destinations = []
        for area_slug, (area_name, area_cls) in AREAS.items():
            if area_cls in BRAIN_CLASSES and "captures" in SUBDIRS[area_cls]:
                destinations.append(
                    {
                        "slug": area_slug,
                        "name": area_name,
                        "cls": area_cls.name.lower(),
                    }
                )
        destinations.sort(key=lambda d: d["name"])
        # Add restricted area cards
        granted = self.stepped_up(None)
        if granted:
            areas, _ = self._rollup(DataClass.RESTRICTED)
        else:
            areas = {}
        for area in AREAS:
            if AREAS[area][1] != DataClass.RESTRICTED:
                continue
            if granted:
                area_lists = areas.get(area)
                if isinstance(area_lists, dict):
                    populated: dict[str, list[dict[str, Any]]] = {
                        name: [] for name in (*LISTS, "_last")
                    }
                    _add(populated, areas[area], DataClass.RESTRICTED, area)
                    counts = {name: len(populated[name]) for name in LISTS}
                    last = max((t["t"] for t in populated["_last"]), default=None)
                    last_activity = (
                        datetime.fromtimestamp(last, UTC).isoformat() if last is not None else None
                    )
                else:
                    counts = {name: 0 for name in LISTS}
                    last_activity = None
            else:
                counts = {name: 0 for name in LISTS}
                last_activity = None
            cards.append(
                {
                    "slug": area,
                    "name": AREAS[area][0],
                    "cls": "restricted",
                    **counts,
                    "last_activity": last_activity,
                    "locked": not granted,
                }
            )
        problems = sum(self._problems(cls) for cls in BRAIN_CLASSES)
        updated = newest.isoformat() if newest else None
        return {
            "areas": cards,
            "problems": problems,
            "updated": updated,
            "destinations": destinations,
        }

    def brain_area(self, request: Json) -> Json:
        """One area's lists; a restricted area needs the step-up."""
        area = _text(request, "slug", 64)
        if area in AREAS and AREAS[area][1] not in BRAIN_CLASSES:
            if not self.stepped_up(request.get("proof")):
                raise Refusal("step_up_required", "This area is restricted.")
            areas, _ = self._rollup(DataClass.RESTRICTED)
            if area not in areas or not isinstance(areas[area], dict):
                raise Refusal("not_found", "No such area.")
            lists: dict[str, list[dict[str, Any]]] = {name: [] for name in (*LISTS, "_last")}
            _add(lists, areas[area], DataClass.RESTRICTED, area)
            return {
                "slug": area,
                "name": AREAS.get(area, (area or "No area",))[0],
                "cls": "restricted",
                **{name: lists[name] for name in LISTS},
            }
        merged, _ = self._merged()
        if area == _NO_AREA and area not in merged:
            area = ""
        if area not in merged:
            raise Refusal("not_found", "No such area.")
        lists = merged[area]
        return {
            "slug": area or _NO_AREA,
            "name": AREAS.get(area, (area or "No area",))[0],
            "cls": self._card_class(area),
            **{name: lists[name] for name in LISTS},
        }

    def brain_note(self, request: Json) -> Json:
        """One public or internal note, front matter and body."""
        if request.get("cls") == "restricted":
            if not self.stepped_up(request.get("proof")):
                raise Refusal("step_up_required", "Restricted notes need your passkey.")
            cls = _cls(request, (*BRAIN_CLASSES, DataClass.RESTRICTED))
        else:
            cls = _cls(request, BRAIN_CLASSES)
        rel = _text(request, "rel", 1024).split("#", 1)[0]
        text = _read(self.root, cls, rel)
        try:
            note = parse_note(text, rel=rel, cls=cls)
            front, body, _ = split_front_matter(text)
        except NoteError as exc:
            raise Refusal("refused", f"The note's front matter can't be read: {exc}") from exc
        return {
            "rel": rel,
            "cls": cls.name.lower(),
            "title": note.title,
            "front": front,
            "body": body,
            "editor_url": None,
        }

    def brain_today(self, _request: Json) -> Json:
        """Overdue, due soon and waiting across Brain's areas, at most 20 each."""
        merged, _ = self._merged()
        out: dict[str, list[dict[str, Any]]] = {name: [] for name in TODAY_LISTS}
        for lists in merged.values():
            for name in TODAY_LISTS:
                out[name].extend(lists[name])
        for name in TODAY_LISTS:
            out[name].sort(key=lambda item: (item.get("due") or "9999", str(item.get("rel"))))
            del out[name][TODAY_LIMIT:]
        return out

    def brain_search(self, request: Json) -> Json:
        """Notes that match, public first, without the restricted areas; at most 20 a class."""
        query = _text(request, "query", QUERY_MAX)
        found: list[dict[str, str]] = []
        for cls in BRAIN_CLASSES:
            index = self.index(cls)
            with self._locks[cls]:
                hits = index.search(query, 20, _HIDDEN_AREAS)
            found.extend(
                {"rel": h.rel, "cls": cls.name.lower(), "title": h.title, "snippet": h.snippet}
                for h in hits
            )
        return {"hits": found}

    def brain_recent(self, request: Json) -> Json:
        """The newest captures or drafts across Brain's classes, without the restricted areas."""
        folder = _text(request, "folder", 32)
        if folder not in listings.RECENT_FOLDERS:
            raise Refusal("bad_request", "folder must be captures or drafts")
        found: list[dict[str, Any]] = []
        for cls in BRAIN_CLASSES:
            index = self.index(cls)
            with self._locks[cls]:
                rows = listings.recent_notes(index.conn, folder, _HIDDEN_AREAS)
            found.extend(row | {"cls": cls.name.lower()} for row in rows)
        found.sort(key=lambda row: (row["cls"], row["rel"]))
        found.sort(key=lambda row: row["written"], reverse=True)
        return {"notes": found[: listings.RECENT_MAX]}

    def brain_changes(self, request: Json) -> Json:
        """The newest changes to public and internal notes: which notes and how, never the text."""
        limit = request.get("limit", changes.RECENT_MAX)
        if type(limit) is not int or not 1 <= limit <= changes.RECENT_MAX:
            raise Refusal(
                "bad_request", f"limit must be a whole number from 1 to {changes.RECENT_MAX}"
            )
        found = changes.recent(self.root, BRAIN_CLASSES, limit)
        return {
            "changes": [
                {
                    "id": change.id,
                    "at": change.at,
                    "actor": change.actor,
                    "kind": change.kind,
                    "cls": change.cls.name.lower(),
                    "state": change.state,
                    "action": change.action,
                    "undoes": change.undoes,
                    "notes": touched,
                }
                for change, touched in zip(found, _changed_notes(self.root, found), strict=True)
            ]
        }

    def brain_change(self, request: Json) -> Json:
        """Show one change with its note text."""
        try:
            change = self._load_change(request)
        except changes.ChangeError as exc:
            raise Refusal("refused", str(exc)) from None
        notes = self._change_notes(change)
        return {
            "id": change.id,
            "at": change.at,
            "actor": change.actor,
            "kind": change.kind,
            "cls": change.cls.name.lower(),
            "state": change.state,
            "action": change.action,
            "undoes": change.undoes,
            "notes": notes,
        }

    def _change_notes(self, change: changes.Change) -> list[Json]:
        """Build note dicts with current text for each edit of a change.

        Args:
            change: The change to describe.

        Returns:
            One dict per edit with rel, change, before, after, current, edited.
        """
        notes: list[Json] = []
        for edit in change.edits:
            how = "added" if edit.before is None else "removed" if edit.after is None else "changed"
            current: str | None = None
            edited: bool = False
            try:
                current = changes.read_note(self.root, change.cls, edit.rel)
            except (changes.ChangeError, OSError):
                current = None
                edited = True
            if not edited:
                if change.state == "done":
                    edited = current != edit.after
                elif change.state in ("started", "undone"):
                    edited = current not in (edit.before, edit.after)
            notes.append(
                {
                    "rel": edit.rel,
                    "change": how,
                    "before": edit.before,
                    "after": edit.after,
                    "current": current,
                    "edited": edited,
                }
            )
        return notes

    def _load_change(self, request: Json) -> changes.Change:
        """Load a change record and check the passkey for restricted changes.

        Args:
            request: The request dict with a ``change`` key holding the change id.

        Returns:
            The loaded change.

        Raises:
            Refusal: If the change is restricted and the step-up failed.
        """
        change_id = request.get("change")
        if not isinstance(change_id, str):
            raise Refusal("bad_request", "change must be a string.")
        change = changes.load(self.root, change_id)
        if change.cls == DataClass.RESTRICTED and not self.stepped_up(request.get("proof")):
            raise Refusal("step_up_required", "restricted notes need a passkey step-up")
        return change

    def brain_undo(self, request: Json) -> Json:
        """Take back one change to notes.

        Args:
            request: The request dict with a ``change`` key holding the change id.

        Returns:
            A dict with ``change``, ``cls``, and ``notes``.

        Raises:
            Refusal: If the change is restricted and the step-up failed, or the undo
                is refused because the note was edited.
        """
        try:
            change = self._load_change(request)
        except changes.ChangeError as exc:
            raise Refusal("refused", str(exc)) from None
        try:
            new = changes.undo(self.root, change.id, actor="owner", now=datetime.now(UTC))
        except changes.ChangeError as exc:
            raise Refusal("refused", str(exc)) from None
        except OSError:
            raise Refusal("refused", "The Mac couldn't write the note. Try again.") from None
        return {
            "change": new.id,
            "cls": new.cls.name.lower(),
            "notes": _changed_notes(self.root, [new])[0],
        }

    def brain_forget(self, request: Json) -> Json:
        """Remove one change record and its text.

        Args:
            request: The request dict with a ``change`` key holding the change id.

        Returns:
            A dict with ``change``.

        Raises:
            Refusal: If the change is restricted and the step-up failed, or the
                record can't be found.
        """
        try:
            change = self._load_change(request)
        except changes.ChangeError as exc:
            raise Refusal("refused", str(exc)) from None
        try:
            changes.forget(self.root, change.id)
        except changes.ChangeError as exc:
            raise Refusal("refused", str(exc)) from None
        return {"change": change.id}

    def brief_notes(self, _request: Json) -> Json:
        """Open notes for the daily brief, with restricted areas hidden."""
        found: list[dict[str, Any]] = []
        for cls in BRAIN_CLASSES:
            index = self.index(cls)
            with self._locks[cls]:
                rows = listings.brief_notes(index.conn, _HIDDEN_AREAS)
            found.extend(row | {"cls": cls.name.lower()} for row in rows)
        return {"notes": found}

    def brief_extras(self, request: Json) -> Json:
        """Reminders and warranty dates for the daily brief, with restricted areas hidden."""
        day = _text(request, "today", 10)
        try:
            today = date.fromisoformat(day)
            for days in (-extras.RENEWAL_DAYS, extras.RENEWAL_DAYS):
                _ = today + timedelta(days=days)  # The warranty list needs both dates to exist
        except (ValueError, OverflowError):
            raise Refusal("bad_request", "today must be a date") from None
        found: dict[str, list[dict[str, str]]] = {"nudges": [], "renewals": []}
        for cls in BRAIN_CLASSES:
            index = self.index(cls)
            with self._locks[cls]:
                rows = {
                    "nudges": extras.nudges(index.conn, _HIDDEN_AREAS, today),
                    "renewals": extras.renewals(index.conn, _HIDDEN_AREAS, today),
                }
            for name, entries in rows.items():
                found[name].extend(entry | {"cls": cls.name.lower()} for entry in entries)
        return dict(found)

    def brain_capture(self, request: Json) -> Json:
        """A new note in ``<class>/captures/``, for a known area of that class."""
        cls = _cls(request, BRAIN_CLASSES)
        area = _text(request, "area", 64)
        if AREAS.get(area, ("", None))[1] != cls:
            raise Refusal("refused", "That area is not in that class.")
        title = (
            _clean(_text({"title": ""} | request, "title", TITLE_MAX)).replace("\n", " ").strip()
        )
        text = _clean(_text(request, "text", CAPTURE_MAX)).strip()
        if not text:
            raise Refusal("bad_request", "The note is empty.")
        stamp = datetime.now(UTC)
        day = stamp.date().isoformat()
        heading = title or text.split("\n", 1)[0][:60]
        stem = slug(unicodedata.normalize("NFKC", heading), "c")[:-2] or "capture"
        content = (
            front_matter(
                {"type": "note", "area": area, "updated": stamp.strftime("%Y-%m-%dT%H:%M")}
            )
            + f"\n# {heading}\n\n{text}\n"
        )
        with self._capture_lock:
            if self._captures_on(cls, day) >= CAPTURES_PER_DAY:
                raise Refusal("refused", f"{CAPTURES_PER_DAY} quick notes today is the limit.")
            for _ in range(2):
                rel = f"captures/{day}-{stem[:60].rstrip('-')}-{secrets.token_hex(3)}.md"
                try:
                    _create(self.root, cls, rel, content)
                    return {"rel": rel, "cls": cls.name.lower(), "_content": content}
                except FileExistsError:
                    continue
        raise Refusal("refused", "Could not pick a free name; try again.")

    def _captures_on(self, cls: DataClass, day: str) -> int:
        try:
            names = os.listdir(class_dir(self.root, cls) / "captures")
        except OSError:
            return 0
        return sum(1 for name in names if name.startswith(day))

    def brain_idea(self, request: Json) -> Json:
        """A framed idea as a new internal note in ``drafts/``; framing again adds a version."""
        request["cls"] = "internal"  # never the caller's choice, and what the audit line names
        name = _text(request, "name", 90)
        if not IDEA_NAME.fullmatch(name):
            raise Refusal("bad_request", "That is not an idea note's name.")
        text = _clean(_text(request, "text", DRAFT_MAX))
        try:
            text.encode("utf-8")  # half a character pair: refuse before a file is made
            kind = parse_note(text, rel=f"drafts/{name}", cls=DataClass.INTERNAL).type
        except (UnicodeEncodeError, NoteError) as exc:
            raise Refusal("bad_request", "That is not an idea note.") from exc
        if kind != "idea":
            raise Refusal("bad_request", "That is not an idea note.")
        stem = name.removesuffix(".md")
        with self._capture_lock:
            if self._ideas_today() >= IDEAS_PER_DAY:
                raise Refusal("refused", f"{IDEAS_PER_DAY} idea notes today is the limit.")
            for version in range(1, IDEA_VERSIONS + 1):
                rel = f"drafts/{stem}.md" if version == 1 else f"drafts/{stem}-{version}.md"
                try:
                    _create(self.root, DataClass.INTERNAL, rel, text)
                    return {"rel": rel, "cls": "internal"}
                except FileExistsError:
                    continue
        raise Refusal("refused", "This idea has too many saved versions.")

    def _ideas_today(self) -> int:
        """Idea notes in the internal drafts that were written today (UTC)."""
        folder = class_dir(self.root, DataClass.INTERNAL) / "drafts"
        try:
            with os.scandir(folder) as entries:
                ideas = [entry for entry in entries if entry.name.startswith("idea-")]
            written = [entry.stat(follow_symlinks=False).st_mtime for entry in ideas]
        except OSError:
            return 0
        today = self.today()
        return sum(datetime.fromtimestamp(when, UTC).date() == today for when in written)

    # --- jobs ----------------------------------------------------------------------------

    def _jobs_op(self, request: Json) -> Json:
        """A job op for the queue's runner: refused above internal, then as the tool server's."""
        if _cls(request, tuple(DataClass)) not in JOBS_CLASSES:
            raise Refusal("forbidden", "The job runner never reads or drafts restricted notes.")
        op = {
            "job.read": self.job_read,
            "job.list": self.job_list,
            "job.search": self.job_search,
            "job.draft": self.job_draft,
        }[request["op"]]
        return op(request)

    def job_read(self, request: Json) -> Json:
        """One note's text in the requested class."""
        cls = _cls(request, tuple(DataClass))
        rel = _text(request, "rel", 1024)
        return {"rel": rel, "text": _read(self.root, cls, rel)}

    def job_list(self, request: Json) -> Json:
        """The ``.md`` names directly in one known sub-folder of the class."""
        cls = _cls(request, tuple(DataClass))
        folder = _text(request, "folder", 32)
        if folder not in SUBDIRS[cls]:
            raise Refusal("bad_request", f"folder must be one of {', '.join(SUBDIRS[cls])}")
        try:
            fd = _walk(self.root, cls, (folder,))  # O_NOFOLLOW on every folder, class folder too
        except OSError as exc:
            if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
                raise Refusal("refused", "That folder is a link.") from exc
            return {"names": [], "truncated": False}
        try:
            names = sorted(n for n in os.listdir(fd) if n.endswith(".md") and not n.startswith("."))
        finally:
            os.close(fd)
        return {"names": names[:LIST_MAX], "truncated": len(names) > LIST_MAX}

    def job_search(self, request: Json) -> Json:
        """Full-text search in the requested class's own index only."""
        cls = _cls(request, tuple(DataClass))
        query = _text(request, "query", QUERY_MAX)
        limit = request.get("limit", 20)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= SEARCH_LIMIT:
            raise Refusal("bad_request", f"limit must be 1 to {SEARCH_LIMIT}")
        index = self.index(cls)
        with self._locks[cls]:
            hits = index.search(query, limit)
        return {"hits": [{"rel": h.rel, "title": h.title, "snippet": h.snippet} for h in hits]}

    def job_draft(self, request: Json) -> Json:
        """A new note in ``<class>/drafts/``; never replaces one."""
        cls = _cls(request, tuple(DataClass))
        name = _text(request, "name", 90)
        if not DRAFT_NAME.fullmatch(name):
            raise Refusal("bad_request", "name must be lower-case letters, digits and - ending .md")
        if name.startswith("idea-"):
            raise Refusal("bad_request", "Names starting with idea- are for the Owner's ideas.")
        text = _text(request, "text", DRAFT_MAX)
        rel = f"drafts/{name}"
        try:
            _create(self.root, cls, rel, text, actor="job")
        except FileExistsError as exc:
            raise Refusal("refused", "A draft with that name exists.") from exc
        return {"rel": rel, "cls": cls.name.lower()}
