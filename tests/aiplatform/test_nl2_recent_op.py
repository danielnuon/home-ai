"""``brain.recent`` (nl2): the newest captures and drafts for Brain, never a restricted one."""

import json
import os
from pathlib import Path

import pytest

from aiplatform.aivault import listings
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, OTHER, TOOLS, _note, vault  # noqa: F401


def _write(root: Path, cls: DataClass, rel: str, text: str, when: int) -> None:
    """A note with a fixed file time."""
    path = class_dir(root, cls) / rel
    path.write_text(text)
    os.utime(path, (when, when))


def _recent(service: VaultService, folder: object) -> list[dict[str, str]]:
    """Brain's list of one folder."""
    answer = service.handle(BRAIN, {"op": "brain.recent", "folder": folder})
    assert answer["ok"], answer
    return answer["notes"]


def test_a_saved_capture_shows(vault: VaultService) -> None:  # noqa: F811
    """What Brain just saved is in the list, with its class and area."""
    saved = {"op": "brain.capture", "cls": "internal", "area": "home-yard", "text": "Fix gutter"}
    assert vault.handle(BRAIN, saved)["ok"]
    vault.refresh()
    (note,) = _recent(vault, "captures")
    assert (note["title"], note["cls"], note["area"]) == ("Fix gutter", "internal", "home-yard")
    assert _recent(vault, "drafts") == []


def test_restricted_notes_never_show(vault: VaultService, tmp_path: Path) -> None:  # noqa: F811
    """Neither the restricted class nor a restricted area in another class shows."""
    internal, restricted = DataClass.INTERNAL, DataClass.RESTRICTED
    _write(tmp_path, restricted, "drafts/a.md", _note("note", "home-yard", "Hidden A"), 50)
    for area in ("finances", "rental", "health"):
        _write(tmp_path, internal, f"drafts/{area}.md", _note("note", area, f"Hidden {area}"), 40)
    _write(tmp_path, internal, "drafts/c.md", _note("note", "boat", "Unknown area"), 30)
    _write(tmp_path, internal, "drafts/d.md", "# No area\n", 20)
    vault.refresh()
    found = _recent(vault, "drafts")
    assert [note["title"] for note in found] == ["Unknown area", "No area"]
    assert "Hidden" not in json.dumps(found)


def test_order_and_limit_across_classes(vault: VaultService, tmp_path: Path) -> None:  # noqa: F811
    """Newest first over both classes, then class and path, cut after the merge."""
    for number in range(listings.RECENT_MAX):
        _write(tmp_path, DataClass.INTERNAL, f"drafts/i{number:02}.md", "# I\n", 1000 + number)
    vault.refresh()
    # The public class has no such folder today, so its rows go straight into the index.
    conn = vault.index(DataClass.PUBLIC).conn
    conn.executemany(
        "INSERT INTO notes (rel, type, title, mtime, body) VALUES (?, 'note', 'P', ?, '')",
        [("drafts/a.md", 1029), ("drafts/new.md", 5000)],
    )
    found = [(note["cls"], note["rel"]) for note in _recent(vault, "drafts")]
    assert found[:4] == [
        ("public", "drafts/new.md"),
        ("internal", "drafts/i29.md"),
        ("public", "drafts/a.md"),
        ("internal", "drafts/i28.md"),
    ]
    assert len(found) == listings.RECENT_MAX


@pytest.mark.parametrize("uid", [TOOLS, OTHER, 467])
def test_only_brain_may_ask(tmp_path: Path, uid: int) -> None:
    """The tool server, root and the job runner are refused."""
    service = VaultService(tmp_path, BRAIN, TOOLS, jobs_uid=467)
    request = {"op": "brain.recent", "folder": "captures"}
    assert service.handle(uid, request)["error"] == "forbidden"


@pytest.mark.parametrize("folder", [None, "notes", "captures/", ["captures"], ""])
def test_other_folders_are_refused(vault: VaultService, folder: object) -> None:  # noqa: F811
    """Only the two folder names."""
    answer = vault.handle(BRAIN, {"op": "brain.recent", "folder": folder})
    assert answer["error"] == "bad_request"


def test_a_missing_folder_is_refused(vault: VaultService) -> None:  # noqa: F811
    """No default folder."""
    assert vault.handle(BRAIN, {"op": "brain.recent"})["error"] == "bad_request"
