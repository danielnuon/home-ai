"""Areas, notes and Capture on mock data: three areas and a few notes, for development and tests.

On the installed Brain this class is never real (it lives in the mock package), so the Areas and
Quick notes pages stay "Not built yet" until the ``aivault`` client replaces it.
"""

import hashlib
import re
import secrets
from datetime import UTC, date, datetime, timedelta

from control_center.backends.errors import NotFoundError, RefusedError, StepUpRequiredError
from control_center.contract.vault import (
    AreaCard,
    AreaDetail,
    AreasOverview,
    CaptureDestination,
    CaptureRequest,
    CaptureResult,
    FileCaptureRequest,
    FileCaptureResult,
    NoteHit,
    NoteHits,
    NoteView,
    RecentFolder,
    RecentNote,
    RecentNotes,
    VaultClass,
    VaultItem,
    VaultToday,
)

TODAY_LIMIT = 20
RECENT_LIMIT = 30
AREAS: dict[str, tuple[str, VaultClass]] = {
    "home-yard": ("Home and yard", "internal"),
    "vehicles": ("Vehicles", "internal"),
    "side-projects": ("Side projects", "public"),
}
"""Slug -> (name, class)."""


def _notes(today: date) -> dict[tuple[str, str], dict[str, str]]:
    """The mock notes by (class, rel): front matter text values plus a body under ``"_body"``."""
    return {
        ("internal", "projects/roof-repair.md"): {
            "type": "project",
            "area": "home-yard",
            "status": "active",
            "due": (today - timedelta(days=3)).isoformat(),
            "next_action": "Call the roofer for a quote",
            "_body": (
                "# Roof repair\n\nThe north side leaks in heavy rain.\n\n- [ ] Get two quotes\n"
            ),
        },
        ("internal", "projects/gutters.md"): {
            "type": "project",
            "area": "home-yard",
            "status": "waiting",
            "next_action": "Waiting on the city about the downspout",
            "_body": "# Clean the gutters\n",
        },
        ("internal", "notes/crv-registration.md"): {
            "type": "obligation",
            "area": "vehicles",
            "due": (today + timedelta(days=5)).isoformat(),
            "lead_days": "14",
            "_body": "# CR-V registration\n",
        },
        ("public", "projects/garden-planner.md"): {
            "type": "project",
            "area": "side-projects",
            "status": "active",
            "due": (today + timedelta(days=4)).isoformat(),
            "_body": "# Garden planner app\n",
        },
    }


class MockVault:
    """An in-memory vault; Capture adds notes until restart."""

    def __init__(self, today: date | None = None) -> None:
        """Start with the fixture notes, dated around `today` (default: the current UTC date)."""
        self._today = today or datetime.now(UTC).date()
        self._notes = _notes(self._today)
        self._updated = datetime.combine(self._today, datetime.min.time(), UTC)

    def _item(self, key: tuple[str, str], detail: str = "") -> VaultItem:
        cls, rel = key
        note = self._notes[key]
        due = note.get("due")
        return VaultItem(
            rel=rel,
            cls=cls,  # type: ignore[arg-type]
            title=_title(note, rel),
            due=date.fromisoformat(due) if due else None,
            detail=detail,
            area=note.get("area", ""),
        )

    def _lists(self, slug: str | None) -> dict[str, list[VaultItem]]:
        lists: dict[str, list[VaultItem]] = {
            k: [] for k in ("open_projects", "overdue", "due_soon", "waiting", "obligations")
        }
        for key, note in sorted(self._notes.items()):
            if slug is not None and note.get("area") != slug:
                continue
            due = date.fromisoformat(note["due"]) if note.get("due") else None
            status, kind = note.get("status"), note.get("type")
            if kind == "project" and status in ("active", "waiting"):
                lists["open_projects"].append(self._item(key, note.get("next_action", "")))
            if status == "waiting":
                lists["waiting"].append(self._item(key, note.get("next_action", "")))
            if kind == "obligation" and due is not None:
                days = (due - self._today).days
                if days <= int(note.get("lead_days", "0")):
                    lists["obligations"].append(self._item(key, _due_words(days)))
            if (
                due is not None
                and kind in ("project", "task")
                and status not in ("done", "dropped")
            ):
                if due < self._today:
                    lists["overdue"].append(self._item(key))
                elif (due - self._today).days <= 7:
                    lists["due_soon"].append(self._item(key))
        return lists

    def areas(self) -> AreasOverview:
        """Every area with notes, by name."""
        cards = []
        for slug, (name, cls) in AREAS.items():
            lists = self._lists(slug)
            counts = {k: len(v) for k, v in lists.items()}
            card = {"slug": slug, "name": name, "cls": cls, "last_activity": self._updated}
            cards.append(AreaCard.model_validate(card | counts))
        cards.sort(key=lambda c: c.name)
        destinations = [
            CaptureDestination(slug=slug, name=name, cls=cls)
            for slug, (name, cls) in AREAS.items()
            if cls == "internal"
        ]
        destinations.sort(key=lambda d: d.name)
        return AreasOverview(
            areas=cards, problems=0, updated=self._updated, destinations=destinations
        )

    def area(self, slug: str, proof: str | None = None) -> AreaDetail:
        """One area's lists (the mock has no restricted areas, so `proof` is unused)."""
        _ = proof
        if slug not in AREAS:
            raise NotFoundError(f"No area {slug!r}.")
        name, cls = AREAS[slug]
        return AreaDetail(slug=slug, name=name, cls=cls, **self._lists(slug))

    def note(self, cls: VaultClass, rel: str, proof: str | None = None) -> NoteView:
        """One note; restricted always needs the step-up here (the mock grants none)."""
        _ = proof
        if cls == "restricted":
            raise StepUpRequiredError("Restricted notes need your passkey.")
        note = self._notes.get((cls, rel))
        if note is None:
            raise NotFoundError("That note doesn't exist.")
        front = {k: v for k, v in note.items() if not k.startswith("_")}
        return NoteView(
            rel=rel,
            cls=cls,
            title=_title(note, rel),
            front=front,
            body=note.get("_body", ""),
            editor_url=None,
        )

    def search(self, query: str) -> NoteHits:
        """Search notes matching the query."""
        words = query.lower().split()
        if not words:
            return NoteHits(hits=[])
        hits: list[NoteHit] = []
        for (cls, rel), note in self._notes.items():
            body = note.get("_body", "")
            title = _title(note, rel)
            combined = (title + " " + body).lower()
            if all(w in combined for w in words):
                snippet = body[:80]
                hits.append(NoteHit(rel=rel, cls=cls, title=title, snippet=snippet))  # type: ignore[arg-type]
        return NoteHits(hits=hits)

    def today(self) -> VaultToday:
        """Overdue, due soon and waiting across every area."""
        lists = self._lists(None)
        return VaultToday(
            overdue=lists["overdue"][:TODAY_LIMIT],
            due_soon=lists["due_soon"][:TODAY_LIMIT],
            waiting=lists["waiting"][:TODAY_LIMIT],
        )

    def capture(self, request: CaptureRequest) -> CaptureResult:
        """Add a capture note."""
        if request.area not in AREAS:
            raise RefusedError(f"No area {request.area!r}.")
        if request.cls != "internal" or AREAS[request.area][1] != request.cls:
            raise RefusedError("That area is not in that class.")
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        words = re.sub(r"[^a-z0-9]+", "-", (request.title or request.text[:40]).lower())
        rel = f"captures/{stamp}-{words.strip('-') or 'capture'}.md"
        title = request.title or request.text.splitlines()[0][:60]
        self._notes[(request.cls, rel)] = {
            "type": "note",
            "area": request.area,
            "_body": f"# {title}\n\n{request.text}\n",
        }
        return CaptureResult(rel=rel, cls=request.cls)

    def recent(self, folder: RecentFolder) -> RecentNotes:
        """The notes in `folder`, newest first: their names start with the time."""
        keys = [key for key in self._notes if key[1].startswith(folder + "/")]
        notes = [
            RecentNote(
                rel=rel,
                cls=cls,  # type: ignore[arg-type]
                title=_title(self._notes[cls, rel], rel),
                area=self._notes[cls, rel].get("area", ""),
                written=self._updated,
            )
            for cls, rel in sorted(keys, key=lambda key: key[1], reverse=True)
        ]
        return RecentNotes(notes=notes[:RECENT_LIMIT])

    def file_capture(self, request: FileCaptureRequest) -> FileCaptureResult:
        """Move a capture to ``notes/`` or ``projects/``, with the refusals of the real service."""
        folder, _, name = request.rel.partition("/")
        if folder != "captures" or "/" in name or request.cls == "public":
            raise RefusedError("Only a quick note can be filed.")
        if request.area not in AREAS or AREAS[request.area][1] != request.cls:
            raise RefusedError("That area is not in that class.")
        if request.kind == "note" and request.due:
            raise RefusedError("A note has no due date; make it a task.")
        old = (request.cls, request.rel)
        if old not in self._notes:
            raise NotFoundError("That note isn't there any more.")
        rel = f"{'projects' if request.kind == 'project' else 'notes'}/{name}"
        if (request.cls, rel) in self._notes:
            raise RefusedError("A note with that name is already there.")
        note = self._notes.pop(old) | {"type": request.kind, "area": request.area}
        if request.kind != "note":
            note["status"] = "active"
        if request.due:
            note["due"] = request.due.isoformat()
        self._notes[request.cls, rel] = note
        change = f"chg-20260102-030405-{secrets.token_hex(3)}"
        return FileCaptureResult(rel=rel, cls=request.cls, change=change)

    def fingerprint(self) -> str:
        """Changes when a capture is added."""
        return hashlib.sha256(repr(sorted(self._notes)).encode()).hexdigest()[:16]


def _title(note: dict[str, str], rel: str) -> str:
    for line in note.get("_body", "").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return rel.rsplit("/", 1)[-1].removesuffix(".md")


def _due_words(days: int) -> str:
    if days < 0:
        return "overdue"
    if days == 0:
        return "due today"
    return f"due in {days} days"
