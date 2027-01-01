"""Tests for runs_fingerprint."""

import os
from pathlib import Path

from control_center.backends.local_queue_runs import runs_fingerprint


def test_no_runs_folder(tmp_path: Path) -> None:
    """A folder without runs gives empty string."""
    assert runs_fingerprint(tmp_path) == ""


def test_empty_runs_folder(tmp_path: Path) -> None:
    """An empty runs folder gives empty string."""
    (tmp_path / "runs").mkdir()
    assert runs_fingerprint(tmp_path) == ""


def test_runs_is_symlink(tmp_path: Path) -> None:
    """runs that is a symbolic link to a real folder gives empty string."""
    real_folder = tmp_path / "real_runs"
    real_folder.mkdir()
    (tmp_path / "runs").symlink_to(real_folder)
    assert runs_fingerprint(tmp_path) == ""


def test_one_file_in_runs(tmp_path: Path) -> None:
    """One file a in runs, its time set with os.utime(path, ns=(5, 5)), gives a:5."""
    runs = tmp_path / "runs"
    runs.mkdir()
    file_a = runs / "a"
    file_a.write_text("data")
    os.utime(file_a, ns=(5, 5))
    assert runs_fingerprint(tmp_path) == "a:5"


def test_two_files_in_runs(tmp_path: Path) -> None:
    """Files b and a, both with time 5, give a:5|b:5."""
    runs = tmp_path / "runs"
    runs.mkdir()
    file_a = runs / "a"
    file_a.write_text("data")
    file_b = runs / "b"
    file_b.write_text("data")
    os.utime(file_a, ns=(5, 5))
    os.utime(file_b, ns=(5, 5))
    assert runs_fingerprint(tmp_path) == "a:5|b:5"
