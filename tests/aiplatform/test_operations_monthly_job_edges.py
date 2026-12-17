"""Edge-case tests for the monthly close job (spec 20.9)."""

import datetime as dt
import os
import stat
from pathlib import Path

from aiplatform.operations import monthly_job
from aiplatform.personal.restricted import Caller, open_restricted, restricted_records
from tests.aiplatform.restricted_world import account, txn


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


# 1. previous_month edge cases
def test_previous_month_january(tmp_path: Path) -> None:
    """2027-01-01 -> '2026-12'."""
    assert monthly_job.previous_month(dt.date(2027, 1, 1)) == "2026-12"


def test_previous_month_march(tmp_path: Path) -> None:
    """2026-03-31 -> '2026-02'."""
    assert monthly_job.previous_month(dt.date(2026, 3, 31)) == "2026-02"


def test_previous_month_december_mid(tmp_path: Path) -> None:
    """2026-12-15 -> '2026-11'."""
    assert monthly_job.previous_month(dt.date(2026, 12, 15)) == "2026-11"


# 2. principals returns ids sorted, with display names
def test_principals_sorted(tmp_path: Path) -> None:
    """Principals returns ids sorted, with display names."""
    path = _store(
        tmp_path,
        [
            ("zebra", "Z", "self"),
            ("alpha", "A", "parent"),
            ("beta", "B", "parent"),
        ],
    )
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    result = monthly_job.principals(conn)
    conn.close()
    assert result == [("alpha", "A"), ("beta", "B"), ("zebra", "Z")]


# 3. Unsafe ids are skipped
def test_unsafe_ids_skipped(tmp_path: Path) -> None:
    """Unsafe ids '../x', 'a b' and a 65-char id are skipped; safe id is still filed."""
    long_id = "a" * 65
    path = _store(
        tmp_path,
        [
            ("../x", "Dot", "self"),
            ("a b", "Space", "parent"),
            (long_id, "Long", "parent"),
            ("safe", "Safe", "parent"),
        ],
    )
    folder = tmp_path / "monthly"
    summary = monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    assert summary == "Closed 2026-12: 1 filed, 0 already filed, 3 skipped (unsafe id)."
    files = sorted(p.name for p in folder.iterdir())
    assert files == ["2026-12-safe.md"]


# 4. Folder that already exists with mode 755 ends at 700
def test_folder_mode_chmod(tmp_path: Path) -> None:
    """A folder that already exists with mode 755 ends at 700."""
    path = _store(tmp_path, [("me", "Danny", "self")])
    folder = tmp_path / "monthly"
    folder.mkdir(mode=0o755)
    monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700


# 5. write_private replaces leftover .tmp and leaves mode 600 even with umask(0)
def test_write_private_umask(tmp_path: Path) -> None:
    """write_private replaces a leftover .<name>.tmp and leaves mode 600 with umask(0)."""
    target = tmp_path / "target.txt"
    leftover = tmp_path / ".target.txt.tmp"
    leftover.write_text("old")
    leftover.chmod(0o644)
    old_umask = os.umask(0)
    try:
        monthly_job.write_private(target, "new content")
    finally:
        os.umask(old_umask)
    assert target.read_text() == "new content"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert not leftover.exists()


# 6. write_private over an existing target replaces its content
def test_write_private_overwrites(tmp_path: Path) -> None:
    """write_private over an existing target replaces its content."""
    target = tmp_path / "target.txt"
    target.write_text("old")
    monthly_job.write_private(target, "new")
    assert target.read_text() == "new"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


# 7. Close for a principal with a transaction shows it
def test_close_with_transaction_shows_category_warning(tmp_path: Path) -> None:
    """A close for a principal with a transaction shows a category warning."""
    path = _store(tmp_path, [("me", "Danny", "self")])
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    r = restricted_records(conn)
    account(r, "me", "acct-a")
    txn(r, "acct-a", "2026-12-05", -500)
    conn.close()
    folder = tmp_path / "monthly"
    summary = monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    assert summary == "Closed 2026-12: 1 filed, 0 already filed."
    content = (folder / "2026-12-me.md").read_text()
    assert "1 transaction needs a category." in content


# 8. Running on 2027-02-01 after 2027-01-01 files a second month and keeps the first
def test_second_month_keeps_first(tmp_path: Path) -> None:
    """Running on 2027-02-01 after 2027-01-01 files a second month and keeps the first."""
    path = _store(tmp_path, [("me", "Danny", "self")])
    folder = tmp_path / "monthly"
    monthly_job.run_close(dt.date(2027, 1, 1), path=path, folder=folder)
    summary2 = monthly_job.run_close(dt.date(2027, 2, 1), path=path, folder=folder)
    assert summary2 == "Closed 2027-01: 1 filed, 0 already filed."
    files = sorted(p.name for p in folder.iterdir())
    assert files == ["2026-12-me.md", "2027-01-me.md"]
