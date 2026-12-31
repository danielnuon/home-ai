"""Tests for left-behind test notes in acceptance (spec pa3)."""

from io import StringIO
from pathlib import Path
from unittest.mock import patch

from aiplatform.tool_server.identity import DataClass


def _make_notes_dir(root: Path, cls: DataClass) -> Path:
    """Create the notes directory for a class under root."""
    dir_path = (
        root
        / {
            DataClass.PUBLIC: "public",
            DataClass.INTERNAL: "internal",
            DataClass.RESTRICTED: "restricted",
        }[cls]
        / "notes"
    )
    dir_path.mkdir(parents=True, exist_ok=True)
    return dir_path


def test_leaves_restricted_note(tmp_path: Path) -> None:
    """It leaves the restricted note and raises PermissionError: returns 1; stderr has restricted and token, not secret."""
    with (
        patch("aiplatform.vault.acceptance.os.geteuid", return_value=1000),
        patch("aiplatform.vault.acceptance.client.AivaultClient"),
        patch("aiplatform.vault.acceptance.run") as mock_run,
        patch("aiplatform.vault.acceptance.secrets.token_hex", return_value="tok123"),
    ):
        mock_run.side_effect = PermissionError("secret")

        from aiplatform.vault import acceptance

        root = tmp_path / "vault_test"
        root.mkdir(parents=True, exist_ok=True)

        notes_dir = _make_notes_dir(root, DataClass.RESTRICTED)
        (notes_dir / "acceptance-tok123.md").write_text("secret note")

        cap = StringIO()
        with patch("sys.stderr", cap):
            result = acceptance.main(["--root", str(root)])

        assert result == 1
        lines = cap.getvalue().strip().split("\n")
        assert lines[0] == "The check stopped: PermissionError"
        assert len(lines) == 2
        assert "restricted/notes/acceptance-tok123.md" in lines[1]
        assert "secret" not in cap.getvalue()


def test_leaves_both_notes(tmp_path: Path) -> None:
    """It leaves both: internal comes first."""
    with (
        patch("aiplatform.vault.acceptance.os.geteuid", return_value=1000),
        patch("aiplatform.vault.acceptance.client.AivaultClient"),
        patch("aiplatform.vault.acceptance.run") as mock_run,
        patch("aiplatform.vault.acceptance.secrets.token_hex", return_value="tok456"),
    ):
        mock_run.side_effect = ValueError("boom")

        from aiplatform.vault import acceptance

        root = tmp_path / "vault_test_both"
        root.mkdir(parents=True, exist_ok=True)

        _make_notes_dir(root, DataClass.INTERNAL)
        _make_notes_dir(root, DataClass.RESTRICTED)

        (root / "internal" / "notes" / "acceptance-tok456.md").write_text("internal note")
        (root / "restricted" / "notes" / "acceptance-tok456.md").write_text("restricted note")

        cap = StringIO()
        with patch("sys.stderr", cap):
            result = acceptance.main(["--root", str(root)])

        assert result == 1
        lines = cap.getvalue().strip().split("\n")
        assert lines[0] == "The check stopped: ValueError"
        assert len(lines) == 3
        assert "internal/notes/acceptance-tok456.md" in lines[1]
        assert "restricted/notes/acceptance-tok456.md" in lines[2]


def test_leaves_none(tmp_path: Path) -> None:
    """It leaves none: stderr is exactly the original message."""
    with (
        patch("aiplatform.vault.acceptance.os.geteuid", return_value=1000),
        patch("aiplatform.vault.acceptance.client.AivaultClient"),
        patch("aiplatform.vault.acceptance.run") as mock_run,
        patch("aiplatform.vault.acceptance.secrets.token_hex", return_value="tok789"),
    ):
        mock_run.side_effect = PermissionError("secret")

        from aiplatform.vault import acceptance

        root = tmp_path / "vault_test_none"
        root.mkdir(parents=True, exist_ok=True)

        cap = StringIO()
        with patch("sys.stderr", cap):
            result = acceptance.main(["--root", str(root)])

        assert result == 1
        assert cap.getvalue().strip() == "Could not make the test notes: PermissionError"


def test_other_file_not_reported(tmp_path: Path) -> None:
    """Another file named acceptance-other.md in a folder is not reported."""
    with (
        patch("aiplatform.vault.acceptance.os.geteuid", return_value=1000),
        patch("aiplatform.vault.acceptance.client.AivaultClient"),
        patch("aiplatform.vault.acceptance.run") as mock_run,
        patch("aiplatform.vault.acceptance.secrets.token_hex", return_value="tok000"),
    ):
        mock_run.side_effect = OSError("disk error")

        from aiplatform.vault import acceptance

        root = tmp_path / "vault_test_other"
        root.mkdir(parents=True, exist_ok=True)

        notes_dir = _make_notes_dir(root, DataClass.INTERNAL)
        (notes_dir / "acceptance-other.md").write_text("other file")

        cap = StringIO()
        with patch("sys.stderr", cap):
            result = acceptance.main(["--root", str(root)])

        assert result == 1
        assert cap.getvalue().strip() == "Could not make the test notes: OSError"
