"""The scan files the engine refuses, and what it still shows afterwards (rfm8gt)."""

import json
import os
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from aiplatform.jobs import scan_export
from aiplatform.jobs.scan_export import ScanExport
from aiplatform.maintenance.findings import Findings, parse_record
from aiplatform.pipeline_engine import maintenance_ops
from aiplatform.pipeline_engine.maintenance_ops import MaintenanceOps
from tests.aiplatform.test_engine_maintenance_ops import GOOD

FIRST = "2026-12-29T12:00:00+00:00"
LATER = "2026-12-29T18:00:00+00:00"
EMPTY = {"scanned": "", "commit": "", "incomplete": [], "problem": "unreadable"}


def save(path: Path, commit: str, scanned: str, rule: str, repo: str = "home-ai") -> None:
    """Write a complete scan with one finding."""
    record = parse_record(json.dumps(GOOD | {"rule": rule}), repo)
    scan_export.write(path, ScanExport(repo, commit * 40, scanned, (), (record,)))


def engine(path: Path) -> MaintenanceOps:
    """The operations over an empty register whose clock stands at 2026-12-30 08:00 UTC."""
    conn = sqlite3.connect(":memory:", isolation_level=None)
    register = Findings(conn, clock=lambda: datetime(2026, 12, 30, 8, tzinfo=UTC))
    return MaintenanceOps(register, scan_file=path)


def listed(ops: MaintenanceOps) -> dict[str, Any]:
    """What the page gets when it asks for the findings."""
    return ops.ops()["maintenance.findings"]({})


def soft_link(path: Path, good: Path) -> None:
    """A symbolic link to a good scan."""
    path.symlink_to(good)


def hard_link(path: Path, good: Path) -> None:
    """A second name of a good scan."""
    os.link(good, path)


def folder(path: Path, _: Path) -> None:
    """A folder."""
    path.mkdir()


def pipe(path: Path, _: Path) -> None:
    """A named pipe that nobody writes to."""
    os.mkfifo(path)


@pytest.mark.parametrize("make", [soft_link, hard_link, folder, pipe])
def test_only_a_plain_file_is_read(tmp_path: Path, make: Callable[[Path, Path], None]) -> None:
    """Links, folders and pipes are refused, and the page says so on the first list."""
    good, path = tmp_path / "good.jsonl", tmp_path / "scan.jsonl"
    save(good, "a", FIRST, "ruff:F401")
    make(path, good)
    assert listed(engine(path)) == {"findings": [], "scan": EMPTY}


def cut_off(path: Path) -> None:
    """A scan that ends in the middle of its record."""
    save(path, "b", LATER, "ruff:E501")
    path.write_text(path.read_text()[:-40])


def not_text(path: Path) -> None:
    """Bytes that are no UTF-8."""
    path.write_bytes(b"\x80\x81")


def other_repo(path: Path) -> None:
    """A good scan of another repository."""
    save(path, "b", LATER, "ruff:E501", repo="other-repo")


def count_twice(path: Path) -> None:
    """A header that names one field twice."""
    save(path, "b", LATER, "ruff:E501")
    path.write_text(path.read_text().replace('"count": 1', '"count": 1, "count": 1', 1))


def too_big(path: Path) -> None:
    """A good scan followed by blanks, one byte over the limit."""
    save(path, "b", LATER, "ruff:E501")
    path.write_bytes(path.read_bytes().ljust(scan_export.MAX_BYTES + 1))


def from_the_future(path: Path) -> None:
    """A scan dated after the register's clock."""
    save(path, "b", "2026-12-31T12:00:00+00:00", "ruff:E501")


@pytest.mark.parametrize(
    "spoil", [cut_off, not_text, other_repo, count_twice, too_big, from_the_future]
)
def test_a_bad_file_keeps_the_last_good_scan(tmp_path: Path, spoil: Callable[[Path], None]) -> None:
    """The findings and the header stay, with the problem beside them, until a good scan comes."""
    path = tmp_path / "scan.jsonl"
    save(path, "a", FIRST, "ruff:F401")
    ops = engine(path)
    first = listed(ops)
    assert first["scan"] == {"scanned": FIRST, "commit": "a" * 40, "incomplete": [], "problem": ""}
    assert len(first["findings"]) == 1

    spoil(path)
    after = listed(ops)
    assert after["findings"] == first["findings"]
    assert after["scan"] == first["scan"] | {"problem": "unreadable"}

    save(path, "c", LATER, "ruff:E501")
    fixed = listed(ops)
    assert fixed["scan"] == {"scanned": LATER, "commit": "c" * 40, "incomplete": [], "problem": ""}
    assert [f["id"] for f in fixed["findings"]] != [f["id"] for f in first["findings"]]


def test_an_unchanged_bad_file_is_parsed_once(tmp_path: Path) -> None:
    """The second list still says the file can't be read, without reading it again."""
    path = tmp_path / "scan.jsonl"
    path.write_text("no scan\n")
    ops = engine(path)
    with patch.object(maintenance_ops, "from_text", wraps=scan_export.from_text) as parse:
        assert listed(ops)["scan"] == EMPTY
        assert listed(ops)["scan"] == EMPTY
    assert parse.call_count == 1


def test_the_same_file_counts_again_after_a_link_stood_there(tmp_path: Path) -> None:
    """A file that could not be opened for a while is read again, though it did not change."""
    path, aside = tmp_path / "scan.jsonl", tmp_path / "aside.jsonl"
    save(path, "a", FIRST, "ruff:F401")
    ops = engine(path)
    first = listed(ops)
    path.rename(aside)
    path.symlink_to(aside)
    assert listed(ops)["scan"]["problem"] == "unreadable"
    aside.replace(path)
    assert listed(ops) == first


def test_a_new_file_of_the_same_size_and_time_is_noticed(tmp_path: Path) -> None:
    """Size and time alone don't make it the same file."""
    path, new = tmp_path / "scan.jsonl", tmp_path / "new.jsonl"
    save(path, "a", FIRST, "ruff:F401")
    ops = engine(path)
    first = listed(ops)
    before = path.stat()
    save(new, "b", LATER, "ruff:E501")
    os.utime(new, ns=(before.st_atime_ns, before.st_mtime_ns))
    new.replace(path)
    after = path.stat()
    assert (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)
    assert after.st_ino != before.st_ino

    second = listed(ops)
    assert second["scan"]["commit"] == "b" * 40
    assert len(second["findings"]) == 1
    assert second["findings"][0]["id"] != first["findings"][0]["id"]
