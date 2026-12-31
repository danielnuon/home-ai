"""Tests for guide_docs: multi-linked and symlink-root edge cases."""

import os
from pathlib import Path

from aiplatform.jobs.guide_docs import load_passages


def test_status_hardlink_excludes_foreign_content(tmp_path: Path) -> None:
    """Ensure hard-linked STATUS.md does not leak foreign file content."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "INFRASTRUCTURE.md").write_text(
        "---\ntitle: Infrastructure\n---\n\nInfrastructure content here."
    )
    foreign = tmp_path / "foreign.txt"
    foreign.write_text("FOREIGN SECRET DATA")
    os.link(str(foreign), str(tmp_path / "docs" / "STATUS.md"))

    passages = load_passages(tmp_path)
    labels = [p["path"] for p in passages]
    contents = [p["content"] for p in passages]

    assert "Infrastructure" in labels
    assert any("Infrastructure content here" in c for c in contents)
    assert "Status" not in labels
    assert not any("FOREIGN SECRET DATA" in c for c in contents)


def test_status_regular_file_read_after_link(tmp_path: Path) -> None:
    """Show a normal regular file replaces a link and is read."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "INFRASTRUCTURE.md").write_text(
        "---\ntitle: Infrastructure\n---\n\nInfrastructure content here."
    )
    foreign = tmp_path / "foreign.txt"
    foreign.write_text("FOREIGN SECRET DATA")
    os.link(str(foreign), str(tmp_path / "docs" / "STATUS.md"))

    (tmp_path / "docs" / "STATUS.md").unlink()
    (tmp_path / "docs" / "STATUS.md").write_text(
        "---\ntitle: Status\n---\n\nCurrent status: all green."
    )

    passages = load_passages(tmp_path)
    labels = [p["path"] for p in passages]
    contents = [p["content"] for p in passages]

    assert "Status" in labels
    assert any("Current status: all green" in c for c in contents)
    assert "Infrastructure" in labels


def test_symlink_root_gives_no_passages(tmp_path: Path) -> None:
    """A symlink as release root with a valid tree behind it gives no passages."""
    real_root = tmp_path / "real_root"
    real_root.mkdir()
    (real_root / "docs").mkdir()
    (real_root / "docs" / "INFRASTRUCTURE.md").write_text(
        "---\ntitle: Infrastructure\n---\n\nReal infrastructure content."
    )

    symlink_root = tmp_path / "symlink_root"
    os.symlink(str(real_root), str(symlink_root))

    passages = load_passages(symlink_root)
    assert passages == []
