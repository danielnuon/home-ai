"""This is a planned drill, removed afterwards."""

from pathlib import Path

TOP = Path(__file__).resolve().parents[2]


def drill_note(root: Path) -> bool:
    """Return whether root / 'docs/changes/revert-2.md' is a file."""
    return (root / "docs" / "changes" / "revert-2.md").is_file()


def test_no_drill_note():
    """The repository itself has no drill note."""
    assert drill_note(TOP) is False


def test_empty_tmp_path(tmp_path: Path):
    """An empty tmp_path gives False."""
    assert drill_note(tmp_path) is False


def test_drill_note_present(tmp_path: Path):
    """A tmp_path that holds the file docs/changes/revert-2.md gives True."""
    tmp_path.joinpath("docs", "changes").mkdir(parents=True)
    tmp_path.joinpath("docs", "changes", "revert-2.md").touch()
    assert drill_note(tmp_path) is True
