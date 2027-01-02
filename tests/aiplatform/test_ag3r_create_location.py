"""ag3r: note.create suggestions keep their source class and exact contents."""

import hashlib
from datetime import UTC, datetime

import pytest

import aiplatform.aivault.suggested_edits as se
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import notes
from tests.aiplatform.test_aivault_service import vault as vault

NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


@pytest.mark.parametrize("note,project,task", [("note", "project", "task")])
def test_create_location(vault: VaultService, note: str, project: str, task: str) -> None:
    """Create note suggestions keep source class and exact contents."""
    scenarios = [
        (
            "note.create",
            {
                "type": "note",
                "title": "Winter Plans",
                "area": "home-yard",
                "text": "Line one.\nLine two.",
            },
            note,
            "notes",
        ),
        (
            "note.create",
            {
                "type": "project",
                "title": "Winter Plans",
                "area": "home-yard",
                "due": "2027-02-03",
                "next_action": "Review",
                "text": "Line one.\nLine two.",
            },
            project,
            "projects",
        ),
        (
            "note.create",
            {
                "type": "task",
                "title": "Winter Plans",
                "area": "home-yard",
                "due": "2027-02-03",
                "next_action": "Review",
                "text": "Line one.\nLine two.",
            },
            task,
            "notes",
        ),
    ]
    orig = (vault.root / "internal" / "projects" / "roof.md").read_bytes()
    for _kind, vals, exp_type, exp_dir in scenarios:
        before = {
            str(p.relative_to(vault.root)): p.read_bytes()
            for p in vault.root.rglob("*")
            if p.is_file()
        }
        result = se.build(vault.root, DataClass.INTERNAL, _kind, "projects/roof.md", vals, now=NOW)
        after = {
            str(p.relative_to(vault.root)): p.read_bytes()
            for p in vault.root.rglob("*")
            if p.is_file()
        }
        assert len(result.edits) == 1
        e = result.edits[0]
        assert e.before is None
        assert e.after is not None
        pfx = f"{exp_dir}/2026-12-23-winter-plans-"
        assert e.rel.startswith(pfx)
        assert e.rel.endswith(".md")
        h = e.rel[len(pfx) : -3]
        assert len(h) == 6
        assert all(c in "0123456789abcdef" for c in h)
        t = notes.parse_note(e.after, rel=e.rel, cls=DataClass.INTERNAL)
        assert t.type == exp_type
        assert t.title == "Winter Plans"
        assert t.area == "home-yard"
        if exp_type == "note":
            assert t.status is None
        else:
            assert t.status == "active"
        assert e.after.endswith("# Winter Plans\n\nLine one.\nLine two.\n")
        assert result.digest == hashlib.sha256(orig).hexdigest()
        assert before != after
