"""The backup script's folders, exclusions, clean-up and two-drive lines can't change unnoticed."""

import os
from itertools import pairwise
from pathlib import Path

import pytest

from tests.aiplatform.test_bk1_vault_backup import SCRIPT, _get_path_args, _run_script

FOLDERS = (
    "etc_aiplatform",
    "var_lib_aiplatform",
    "var_aiplatform_gate",
    "var_log_aiplatform_audit",
    "Vault",
    "var_backups_aiplatform_sqlite",
)
"""The backed-up folders in the script's order, under their test names."""


def make(root: Path, *left_out: str) -> list[str]:
    """Create the folders except ``left_out`` and return their paths in order."""
    made = [root / name for name in FOLDERS if name not in left_out]
    for folder in made:
        folder.mkdir()
    return [str(folder) for folder in made]


def test_all_six_folders_in_order(tmp_path: Path) -> None:
    """Exactly the six folders are backed up."""
    folders = make(tmp_path)
    calls = _run_script(tmp_path, vault_exists=True)["restic_calls"]
    assert _get_path_args(calls[0]) == folders


def test_a_missing_folder_is_left_out_quietly(tmp_path: Path) -> None:
    """Only a missing vault is worth a warning."""
    folders = make(tmp_path, "var_log_aiplatform_audit")
    result = _run_script(tmp_path, vault_exists=True)
    assert _get_path_args(result["restic_calls"][0]) == folders
    assert not any("WARN" in line for line in result["log_lines"])


def test_live_databases_are_excluded(tmp_path: Path) -> None:
    """All four kinds of database file are left out of the raw copy."""
    make(tmp_path)
    call = _run_script(tmp_path, vault_exists=True)["restic_calls"][0]
    pairs = set(pairwise(call))
    for pattern in ("*.db", "*.db-wal", "*.db-shm", "*.db-journal"):
        assert ("--exclude", pattern) in pairs


def test_old_backups_are_kept_as_agreed(tmp_path: Path) -> None:
    """Everything for 7 days, then one a day for 30, and nothing else decides."""
    make(tmp_path)
    call = _run_script(tmp_path, vault_exists=True)["restic_calls"][1]
    assert call[-5:] == ["--keep-within", "7d", "--keep-daily", "30", "--prune"]


def test_a_file_in_the_vaults_place_is_a_failure(tmp_path: Path) -> None:
    """The result is only good when the vault is a folder."""
    make(tmp_path, "Vault")
    (tmp_path / "Vault").write_text("not a folder")
    result = _run_script(tmp_path, vault_exists=True)
    assert result["write_status_calls"] == [("same-disk", "failed")]


@pytest.mark.parametrize(
    "line",
    [
        "data_mounted && mode=two-drive",
        'same-disk "${INTERNAL_SET[@]}"',
        'data_set=("${INTERNAL_SET[@]}"',
        'internal "${INTERNAL_SET[@]}"',
    ],
)
def test_both_modes_back_up_the_same_folders(line: str) -> None:
    """The lines for one drive and for two each stand in ``main`` once."""
    assert SCRIPT.read_text().split("\nmain() {", 1)[1].count(line) == 1


def test_script_can_be_started() -> None:
    """The scheduler starts the file itself."""
    assert os.access(SCRIPT, os.X_OK)
