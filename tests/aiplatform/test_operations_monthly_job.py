"""The monthly close job files each principal's close once, root-only (spec 20.9)."""

import datetime as dt
import stat
from pathlib import Path

from aiplatform.operations import monthly_job
from aiplatform.personal.restricted import Caller, open_restricted


def _store(tmp_path: Path, principals: list[tuple[str, str, str]]) -> Path:
    path = tmp_path / "personal-restricted.db"
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    for pid, name, rel in principals:
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
            (pid, name, rel),
        )
    conn.close()
    return path


def test_files_last_month_once_per_principal_with_private_modes(tmp_path: Path) -> None:
    """The 1st of January closes December, mode 600 files in a 700 folder; a re-run keeps them."""
    path = _store(tmp_path, [("me", "Danny", "self"), ("mom", "Mom", "parent")])
    folder = tmp_path / "monthly"
    summary = monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    assert summary == "Closed 2026-12: 2 filed, 0 already filed."
    assert sorted(p.name for p in folder.iterdir()) == ["2026-12-me.md", "2026-12-mom.md"]
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    mine = folder / "2026-12-me.md"
    assert stat.S_IMODE(mine.stat().st_mode) == 0o600
    assert mine.read_text().splitlines()[0] == "# Monthly close, 2026-12, Danny"
    mine.write_text("kept")
    again = monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    assert again == "Closed 2026-12: 0 filed, 2 already filed."
    assert mine.read_text() == "kept"


def test_no_store_files_nothing(tmp_path: Path) -> None:
    """Before the first import there is nothing to close and no folder is made."""
    folder = tmp_path / "monthly"
    summary = monthly_job.run_close(dt.date(2027, 1, 1), path=tmp_path / "x.db", folder=folder)
    assert summary == "No finance store yet; nothing to close."
    assert not folder.exists()
