"""Long note titles: cut exactly once inside suggested action sentences."""

from datetime import UTC, datetime
from pathlib import Path

from aiplatform.aivault import suggested_edits as se
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import vault  # noqa: F401

NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def _note(note_type: str, area: str, title: str) -> str:
    lines = [f"type: {note_type}", f"area: {area}"]
    return "---\n" + "\n".join(lines) + f"\n---\n\n# {title}\n\nBody of {title}.\n"


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _title(length: int) -> str:
    emoji = "🏠"
    base = "A" * (length - len(emoji))
    return emoji + base


def test_long_titles_truncated_once(vault: VaultService) -> None:  # noqa: F811
    """Titles at 79, 80, 81 and 100 characters are cut exactly once for the sentence."""
    notes_dir = class_dir(vault.root, DataClass.INTERNAL) / "notes"
    lengths = [79, 80, 81, 100]
    built_results: dict[int, se.Built] = {}
    for length in lengths:
        title = _title(length)
        rel = f"notes/test-{length}.md"
        (notes_dir / f"test-{length}.md").write_text(_note("note", "home-yard", title))

    for length in lengths:
        title = _title(length)
        rel = f"notes/test-{length}.md"
        values = {"add": "A short sentence"}
        before = _snapshot(vault.root)
        built = se.build(vault.root, DataClass.INTERNAL, "note.edit", rel, values, now=NOW)
        after = _snapshot(vault.root)
        assert before == after, "build must not write"

        expected = title if length <= 80 else title[:79] + "…"
        assert built.title == f'Add to "{expected}"', f"length {length}"
        assert built.did == f'Added to "{expected}"', f"length {length}"
        built_results[length] = built

    assert built_results[79].title == f'Add to "{_title(79)}"'
    assert built_results[80].title == f'Add to "{_title(80)}"'
    assert built_results[81].title == f'Add to "{_title(81)[:79]}…"'
    assert built_results[100].title == f'Add to "{_title(100)[:79]}…"'
