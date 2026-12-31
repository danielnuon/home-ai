"""Brain's list of recent changes to notes (spec uc5a): what it shows, and what it never does."""

import json
from datetime import UTC, datetime

import pytest

from aiplatform.aivault import changes
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401

NOW = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)  # Later than any capture's own time.


def _listed(service: VaultService, **request: object) -> list[dict[str, object]]:
    """The changes Brain gets."""
    answer = service.handle(BRAIN, {"op": "brain.changes", **request})
    assert answer["ok"] is True
    return answer["changes"]


def _capture(service: VaultService, title: str) -> str:
    """A quick note, and its path."""
    asked = {"cls": "internal", "area": "home-yard", "title": title, "text": "Quiet words."}
    return str(service.handle(BRAIN, {"op": "brain.capture", **asked})["rel"])


def _draft(service: VaultService, cls: str, name: str, text: str) -> None:
    """A job's draft."""
    asked = {"op": "job.draft", "cls": cls, "name": name, "text": text}
    assert service.handle(TOOLS, asked)["ok"] is True


def test_newest_first_with_every_field(vault: VaultService) -> None:  # noqa: F811
    """Two changes, newest first; a limit of 1 gives the newest only."""
    first = _capture(vault, "Gutter")
    edits = (changes.Edit("captures/later.md", None, _note("note", "home-yard", "Later")),)
    later = changes.commit(
        vault.root, DataClass.INTERNAL, edits, actor="atlas", kind="note", now=NOW, action="a-1"
    )
    listed = _listed(vault)
    assert listed[0] == {
        "id": later.id,
        "at": "2030-01-02T03:04:05+00:00",
        "actor": "atlas",
        "kind": "note",
        "cls": "internal",
        "state": "done",
        "action": "a-1",
        "undoes": "",
        "notes": [{"rel": "captures/later.md", "change": "added"}],
    }
    assert listed[1]["kind"] == "capture"
    assert listed[1]["actor"] == "owner"
    assert listed[1]["notes"] == [{"rel": first, "change": "added"}]
    assert len(listed) == 2
    assert _listed(vault, limit=1) == listed[:1]
    assert "Quiet words" not in json.dumps(listed)


def test_replaced_removed_and_undone(vault: VaultService) -> None:  # noqa: F811
    """A replaced and a removed note say so, and an undo names the change it took back."""
    old = _note("project", "home-yard", "Roof", status="active", due="2026-12-10")
    new = _note("project", "home-yard", "Roof", status="done")
    site = _note("project", "side-projects", "Site", status="active")
    changed = changes.commit(
        vault.root,
        DataClass.INTERNAL,
        (changes.Edit("projects/roof.md", old, new),),
        actor="owner",
        kind="edit",
        now=NOW,
    )
    changes.commit(
        vault.root,
        DataClass.PUBLIC,
        (changes.Edit("projects/site.md", site, None),),
        actor="owner",
        kind="edit",
        now=NOW.replace(second=6),
    )
    changes.undo(vault.root, changed.id, actor="owner", now=NOW.replace(second=7))
    undo, removed, edited = _listed(vault)
    assert (undo["kind"], undo["undoes"]) == ("undo", changed.id)
    assert removed["cls"] == "public"
    assert removed["notes"] == [{"rel": "projects/site.md", "change": "removed"}]
    assert edited["state"] == "undone"
    assert edited["notes"] == [{"rel": "projects/roof.md", "change": "changed"}]


def test_restricted_changes_stay_out(vault: VaultService) -> None:  # noqa: F811
    """A change to restricted notes is not listed at all."""
    _draft(vault, "restricted", "secret-plan.md", _note("note", "finances", "Plan"))
    assert _listed(vault) == []


@pytest.mark.parametrize("text", [_note("note", "health", "Plan"), "---\narea: [\n---\nPlan\n"])
def test_a_hidden_areas_note_has_no_path(vault: VaultService, text: str) -> None:  # noqa: F811
    """A note of a restricted area, or of one that can't be read, is listed without its path."""
    _draft(vault, "internal", "secret-plan.md", text)
    listed = _listed(vault)
    assert listed[0]["notes"] == [{"rel": "", "change": "added"}]
    assert "secret-plan" not in json.dumps(listed)


def test_a_note_that_was_in_a_hidden_area_has_no_path(vault: VaultService) -> None:  # noqa: F811
    """The text before counts as much as the text after."""
    before, after = _note("note", "health", "Plan"), _note("note", "home-yard", "Plan")
    _draft(vault, "internal", "secret-plan.md", before)
    edit = changes.Edit("drafts/secret-plan.md", before, after)
    changes.commit(vault.root, DataClass.INTERNAL, (edit,), actor="owner", kind="edit", now=NOW)
    assert _listed(vault, limit=1)[0]["notes"] == [{"rel": "", "change": "changed"}]


def _commit(service: VaultService, second: int, *edits: changes.Edit) -> None:
    """An edit of internal notes, at its own second."""
    changes.commit(
        service.root,
        DataClass.INTERNAL,
        edits,
        actor="owner",
        kind="edit",
        now=NOW.replace(second=second),
    )


SEEN, HIDDEN = _note("note", "home-yard", "Plan"), _note("note", "health", "Plan")
OLD, NEW = "captures/secret-plan.md", "notes/secret-plan.md"


def _hows(listed: list[dict[str, object]]) -> list[list[tuple[str, str]]]:
    """Each change's paths and what happened to them."""
    return [[(note["rel"], note["change"]) for note in change["notes"]] for change in listed]


def test_a_later_hidden_area_hides_the_older_change(vault: VaultService) -> None:  # noqa: F811
    """A note put in a restricted area later has no path in its first change, even once gone."""
    _commit(vault, 1, changes.Edit(NEW, None, SEEN))
    assert _hows(_listed(vault)) == [[(NEW, "added")]]
    _commit(vault, 2, changes.Edit(NEW, SEEN, HIDDEN))
    assert _hows(_listed(vault)) == [[("", "changed")], [("", "added")]]
    _commit(vault, 3, changes.Edit(NEW, HIDDEN, None))
    assert _hows(_listed(vault)) == [[("", "removed")], [("", "changed")], [("", "added")]]


def test_a_move_to_a_hidden_area_hides_both_paths(vault: VaultService) -> None:  # noqa: F811
    """Neither the old nor the new path of the move shows, nor the path of the capture before it."""
    _commit(vault, 1, changes.Edit(OLD, None, SEEN))
    _commit(vault, 2, changes.Edit(NEW, None, HIDDEN), changes.Edit(OLD, SEEN, None))
    assert _hows(_listed(vault)) == [[("", "added"), ("", "removed")], [("", "added")]]


def test_hidden_after_a_move(vault: VaultService) -> None:  # noqa: F811
    """Hiding a moved note also hides the path it had before the move; other notes stay named."""
    _commit(vault, 1, changes.Edit(OLD, None, SEEN))
    _commit(vault, 2, changes.Edit(NEW, None, SEEN), changes.Edit(OLD, SEEN, None))
    _commit(vault, 3, changes.Edit("notes/other.md", None, SEEN))
    _commit(vault, 4, changes.Edit(NEW, SEEN, HIDDEN))
    _commit(vault, 5, changes.Edit(NEW, HIDDEN, None))
    listed = _listed(vault)
    assert _hows(listed)[2] == [("notes/other.md", "added")]
    assert "secret-plan" not in json.dumps(listed)


@pytest.mark.parametrize("text", [HIDDEN, "---\narea: [\n---\nPlan\n", "\udcff"])
def test_a_note_hidden_by_hand(vault: VaultService, text: str) -> None:  # noqa: F811
    """What the note holds today counts, though no change recorded it."""
    _commit(vault, 1, changes.Edit(OLD, None, SEEN))
    _commit(vault, 2, changes.Edit(NEW, None, SEEN), changes.Edit(OLD, SEEN, None))
    path = class_dir(vault.root, DataClass.INTERNAL) / NEW
    path.write_bytes(text.encode("utf-8", "surrogateescape"))
    assert "secret-plan" not in json.dumps(_listed(vault))


def test_a_hidden_note_deleted_by_hand(vault: VaultService) -> None:  # noqa: F811
    """What the change left counts too, when the note is gone and no change recorded that."""
    _commit(vault, 1, changes.Edit(NEW, None, HIDDEN))
    (class_dir(vault.root, DataClass.INTERNAL) / NEW).unlink()
    assert _hows(_listed(vault)) == [[("", "added")]]


def test_the_limit_does_not_change_what_is_hidden(vault: VaultService) -> None:  # noqa: F811
    """A shorter list is the start of the longer one."""
    _commit(vault, 1, changes.Edit(NEW, None, SEEN))
    _commit(vault, 2, changes.Edit("notes/other.md", None, SEEN))
    _commit(vault, 3, changes.Edit(NEW, SEEN, HIDDEN))
    listed = _listed(vault)
    for limit in (1, 2, 3):
        assert _listed(vault, limit=limit) == listed[:limit]


def test_only_brain_may_ask(vault: VaultService) -> None:  # noqa: F811
    """The tool server, the queue's jobs and a stranger are refused."""
    vault.jobs_uid = 501
    vault.brief_uid = 77
    for uid in (TOOLS, OTHER, 501, 77):
        assert vault.handle(uid, {"op": "brain.changes"})["error"] == "forbidden"


@pytest.mark.parametrize("limit", [0, 51, True, "5", None, 2.0])
def test_bad_limits(vault: VaultService, limit: object) -> None:  # noqa: F811
    """Only a whole number from 1 to 50."""
    answer = vault.handle(BRAIN, {"op": "brain.changes", "limit": limit})
    assert answer["error"] == "bad_request"
    assert answer["message"] == "limit must be a whole number from 1 to 50"


def test_a_linked_folder_gives_nothing(vault: VaultService) -> None:  # noqa: F811
    """A link in place of the records' folder is not followed, and no path gets out."""
    _capture(vault, "Gutter")
    folder = vault.root / "_system" / "changes"
    folder.rename(vault.root / "_system" / "elsewhere")
    folder.symlink_to(vault.root / "_system" / "elsewhere")
    assert vault.handle(BRAIN, {"op": "brain.changes"}) == {"ok": True, "changes": []}


def test_a_list_is_not_audited(vault: VaultService) -> None:  # noqa: F811
    """Brain's reads leave no audit line."""
    lines: list[object] = []
    vault.audit = lines.append
    _listed(vault, limit=50)
    assert lines == []
