"""The backup keeps the record of changes to notes (bk2), so undo survives a disk loss."""

import shutil
import subprocess
from itertools import pairwise
from pathlib import Path

import pytest

from tests.aiplatform.test_bk1_vault_backup import SCRIPT, _run_script


def _backup_call(tmp_path: Path) -> list[str]:
    """The arguments of the backup with every path there."""
    folders = ("Vault", "etc_aiplatform", "var_lib_aiplatform", "var_aiplatform_gate")
    for name in (*folders, "var_log_aiplatform_audit", "var_backups_aiplatform_sqlite"):
        (tmp_path / name).mkdir()
    return _run_script(tmp_path, vault_exists=True)["restic_calls"][0]


def _patterns(call: list[str]) -> list[str]:
    """The values of ``--exclude``, in order."""
    return [value for flag, value in pairwise(call) if flag == "--exclude"]


def test_the_exception_comes_last(tmp_path: Path) -> None:
    """The last matching pattern wins in restic, so ``changes`` must come after ``*``."""
    call = _backup_call(tmp_path)
    vault = tmp_path / "Vault"
    assert _patterns(call) == [
        "*.db",
        "*.db-wal",
        "*.db-shm",
        "*.db-journal",
        f"{vault}/_system/*",
        f"!{vault}/_system/changes",
    ]


def test_script_is_valid_bash() -> None:
    """``!`` is safe in double quotes in a script, and nothing else broke."""
    assert SCRIPT.read_text().count("\nEXCLUDES=(") == 1
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)


@pytest.mark.skipif(shutil.which("restic") is None, reason="needs restic")
def test_restic_keeps_only_the_changes(tmp_path: Path) -> None:
    """The real program keeps ``changes/`` and leaves out the rest of ``_system/``."""
    patterns = _patterns(_backup_call(tmp_path))
    vault = tmp_path / "Vault"
    kept = ("internal/notes/a.md", "_system/changes/2026/one.json", "_system/changes/two.json")
    for name in (*kept, "_system/index.db", "_system/rollup.json", "_system/history.git/HEAD"):
        (vault / name).parent.mkdir(parents=True, exist_ok=True)
        (vault / name).write_text("made up")
    env = {"RESTIC_PASSWORD": "made-up", "PATH": "/usr/bin:/bin:/opt/homebrew/bin"}
    env["RESTIC_CACHE_DIR"] = str(tmp_path / "cache")

    def restic(*args: str) -> str:
        command = [str(shutil.which("restic")), "-q", "-r", str(tmp_path / "repo"), *args]
        return subprocess.run(command, env=env, check=True, capture_output=True, text=True).stdout

    restic("init")
    restic("backup", *(arg for pattern in patterns for arg in ("--exclude", pattern)), str(vault))
    listed = restic("ls", "latest").splitlines()
    files = [line for line in listed if Path(line).is_file()]
    assert sorted(files) == sorted(f"{vault}/{name}" for name in kept)
