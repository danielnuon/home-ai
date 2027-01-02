"""Check suggested edit titles and keep source notes unchanged."""

from datetime import UTC, datetime

import pytest

import aiplatform.aivault.suggested_edits as se
from aiplatform.aivault.service import VaultService
from aiplatform.aivault.suggested_edits import EditError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import vault as vault

NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)
REL = "projects/roof.md"
SOURCE = (
    "---\ntype: project\narea: home-yard\nstatus: active\ndue: 2026-12-10\n"
    "---\n\n# Roof\n\nBody of Roof.\n"
)


def _snap(root) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize(
    "kind,values,title,did",
    [
        ("note.edit", {"status": "waiting"}, 'Set "Roof" to waiting', 'Set "Roof" to waiting'),
        (
            "note.edit",
            {"next_action": "call contractor"},
            'Give "Roof" a next step',
            'Gave "Roof" a next step',
        ),
        ("note.edit", {"add": "check shingles"}, 'Add to "Roof"', 'Added to "Roof"'),
        (
            "note.edit",
            {"status": "waiting", "due": "2027-01-09"},
            'Update "Roof"',
            'Updated "Roof"',
        ),
    ],
)
def test_edit_titles(
    vault: VaultService,
    kind: str,
    values: dict[str, str],
    title: str,
    did: str,
) -> None:
    """Snapshot files, build an edit, and verify titles and no writes."""
    before = _snap(vault.root)
    assert (class_dir(vault.root, DataClass.INTERNAL) / REL).read_text() == SOURCE
    result = se.build(vault.root, DataClass.INTERNAL, kind, REL, values, now=NOW)
    assert _snap(vault.root) == before
    assert len(result.edits) == 1
    edit = result.edits[0]
    assert edit.rel == REL and edit.before == SOURCE and edit.after != SOURCE
    assert title in result.title and did in result.did


@pytest.mark.parametrize(
    "kind,values,title",
    [
        ("note.edit", {"status": "waiting"}, 'Set "Roof" to waiting'),
        ("note.edit", {"next_action": "call contractor"}, 'Give "Roof" a next step'),
        ("note.edit", {"add": "check shingles"}, 'Add to "Roof"'),
        ("note.edit", {"status": "waiting", "due": "2027-01-09"}, 'Update "Roof"'),
    ],
)
def test_edit_titles_literal(
    vault: VaultService,
    kind: str,
    values: dict[str, str],
    title: str,
) -> None:
    """Assert TITLES wordings as independent literal expectations."""
    assert title in se.build(vault.root, DataClass.INTERNAL, kind, REL, values, now=NOW).title


def test_edit_due_with_year(vault: VaultService) -> None:
    """A due change to January 9, 2027 includes the year in titles."""
    r = se.build(vault.root, DataClass.INTERNAL, "note.edit", REL, {"due": "2027-01-09"}, now=NOW)
    assert 'Move "Roof" to January 9, 2027' in r.title
    assert 'Moved "Roof" to January 9, 2027' in r.did


def test_edit_due_no_year(vault: VaultService) -> None:
    """A due change to December 30, 2026 omits the year in titles."""
    r = se.build(vault.root, DataClass.INTERNAL, "note.edit", REL, {"due": "2026-12-30"}, now=NOW)
    assert 'Move "Roof" to December 30' in r.title


def test_edit_no_change_raises(vault: VaultService) -> None:
    """A due change to the value already there raises EditError."""
    with pytest.raises(EditError) as exc:
        se.build(vault.root, DataClass.INTERNAL, "note.edit", REL, {"due": "2026-12-10"}, now=NOW)
    assert str(exc.value) == "That changes nothing."
