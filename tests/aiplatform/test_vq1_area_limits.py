"""Brain's note search leaves restricted areas out before it counts to its limit (vq1)."""

from pathlib import Path

from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import class_dir
from tests.aiplatform.test_aivault_service import BRAIN, _note, vault  # noqa: F401


def _add(service: VaultService, name: str, text: str) -> None:
    folder: Path = class_dir(service.root, DataClass.INTERNAL) / "notes"
    (folder / f"{name}.md").write_text(text)


def _found(service: VaultService, query: str = "zebrafish") -> list[str]:
    service.refresh()
    answer = service.handle(BRAIN, {"op": "brain.search", "query": query})
    assert answer["ok"], answer
    return [hit["rel"] for hit in answer["hits"]]


def test_only_restricted_areas_are_hidden(vault: VaultService) -> None:  # noqa: F811
    """An unknown area and no area stay in; health does not, though a job still finds it."""
    _add(vault, "health", _note("note", "health", "Zebrafish one"))
    _add(vault, "odd", _note("note", "odd-area", "Zebrafish two"))
    _add(vault, "none", "---\ntype: note\n---\n\n# Zebrafish three\n")
    assert sorted(_found(vault)) == ["notes/none.md", "notes/odd.md"]
    index = vault.index(DataClass.INTERNAL)
    assert "notes/health.md" in [hit.rel for hit in index.search("zebrafish", 20)]


def test_hidden_notes_do_not_push_out_allowed_ones(vault: VaultService) -> None:  # noqa: F811
    """Sixty better matches in a restricted area leave the three allowed ones in the answer."""
    for number in range(60):
        text = _note("note", "health", "Zebrafish") + "zebrafish " * 30
        _add(vault, f"h{number}", text)
    for number in range(3):
        _add(vault, f"ok{number}", _note("note", "home-yard", "Long") + "word " * 400 + "zebrafish")
    assert sorted(_found(vault)) == ["notes/ok0.md", "notes/ok1.md", "notes/ok2.md"]


def test_at_most_twenty_a_class(vault: VaultService) -> None:  # noqa: F811
    """Twenty-five matches give twenty."""
    for number in range(25):
        _add(vault, f"n{number}", _note("note", "home-yard", "Zebrafish"))
    assert len(_found(vault)) == 20


def test_a_hit_without_a_row_is_left_out(vault: VaultService) -> None:  # noqa: F811
    """The area of a hit that ``notes`` doesn't have is unknown, so it isn't shown."""
    _add(vault, "gone", _note("note", "home-yard", "Zebrafish"))
    assert _found(vault) == ["notes/gone.md"]
    vault.index(DataClass.INTERNAL).conn.execute("DELETE FROM notes WHERE rel = 'notes/gone.md'")
    assert vault.handle(BRAIN, {"op": "brain.search", "query": "zebrafish"})["hits"] == []
