"""Scan export file format for Brain.

Line 1 is a JSON header; every other line is one record as produced by
``findings.parse_record`` (without the ``repo`` field).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from aiplatform.maintenance.findings import MAX_LINE, FindingRecord, parse_record

VERSION: int = 1
MAX_BYTES: int = 5_000_000
MAX_RECORDS: int = 2_000

_HEADER_KEYS: frozenset[str] = frozenset(
    {"version", "repo", "commit", "scanned", "incomplete", "count"}
)

_COMMIT_RE: re.Pattern[str] = re.compile(r"^[0-9a-f]{40}$")

_ISO_OFFSET_RE: re.Pattern[str] = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
    r"(?:\.\d+)?(?:[+-](?:[01]\d|2[0-3]):[0-5]\d|Z)$",
    re.ASCII,
)

_INCOMPLETE_RE: re.Pattern[str] = re.compile(r"^[a-z0-9-]{1,40}$")


@dataclass(frozen=True)
class ScanExport:
    """One scan export for Brain."""

    repo: str
    commit: str
    scanned: str
    incomplete: tuple[str, ...]
    records: tuple[FindingRecord, ...]


def to_text(export: ScanExport) -> str:
    """Serialize a scan export to text.

    The first line is a JSON header; every subsequent line is one record
    (fields of ``FindingRecord`` without ``repo``).

    Args:
        export: The export to serialize.

    Returns:
        The text representation.
    """
    header: dict[str, Any] = {
        "version": VERSION,
        "repo": export.repo,
        "commit": export.commit,
        "scanned": export.scanned,
        "incomplete": list(export.incomplete),
        "count": len(export.records),
    }
    lines: list[str] = [json.dumps(header, sort_keys=True, ensure_ascii=False)]
    for rec in export.records:
        rec_dict = asdict(rec)
        rec_dict.pop("repo", None)
        lines.append(json.dumps(rec_dict, sort_keys=True, ensure_ascii=False))
    return "\n".join(lines) + "\n"


def _validate_version(header: dict[str, Any]) -> None:
    """Validate the version field.

    Args:
        header: The parsed JSON header.

    Raises:
        ValueError: If version is invalid.
    """
    version = header["version"]
    if version is True or version is False or not isinstance(version, int):
        raise ValueError("version is not int 1")
    if version != VERSION:
        raise ValueError("version is not 1")


def _validate_repo(header: dict[str, Any], repo: str) -> None:
    """Validate the repo field.

    Args:
        header: The parsed JSON header.
        repo: The expected repository name.

    Raises:
        ValueError: If repo does not match.
    """
    if header["repo"] != repo:
        raise ValueError("repo mismatch")


def _validate_commit(header: dict[str, Any]) -> None:
    """Validate the commit field.

    Args:
        header: The parsed JSON header.

    Raises:
        ValueError: If commit is invalid.
    """
    commit = header["commit"]
    if not isinstance(commit, str) or not _COMMIT_RE.fullmatch(commit):
        raise ValueError("commit is not 40 lowercase hex chars")


def _validate_scanned(header: dict[str, Any]) -> None:
    """Validate the scanned field.

    Args:
        header: The parsed JSON header.

    Raises:
        ValueError: If scanned is invalid.
    """
    scanned = header["scanned"]
    if not isinstance(scanned, str) or not _ISO_OFFSET_RE.fullmatch(scanned):
        raise ValueError("scanned is not ISO time with offset")
    try:
        datetime.fromisoformat(scanned)
    except (ValueError, TypeError) as exc:
        raise ValueError("scanned is not a valid ISO time") from exc


def _validate_incomplete(header: dict[str, Any]) -> None:
    """Validate the incomplete field.

    Args:
        header: The parsed JSON header.

    Raises:
        ValueError: If incomplete is invalid.
    """
    incomplete = header["incomplete"]
    if not isinstance(incomplete, list):
        raise ValueError("incomplete is not a list")
    if len(incomplete) > 20:
        raise ValueError("incomplete has more than 20 entries")
    for item in incomplete:
        if not isinstance(item, str) or not _INCOMPLETE_RE.fullmatch(item):
            raise ValueError("incomplete entry is invalid")


def _validate_count(header: dict[str, Any], record_lines: list[str]) -> None:
    """Validate the count field.

    Args:
        header: The parsed JSON header.
        record_lines: The record lines.

    Raises:
        ValueError: If count is invalid.
    """
    count = header["count"]
    if not isinstance(count, int) or count is True or count is False:
        raise ValueError("count is not an int")
    if count != len(record_lines):
        raise ValueError("count does not match number of record lines")
    if len(record_lines) > MAX_RECORDS:
        raise ValueError("too many records")


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Do not accept a second spelling or value for a key already read."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate scan field")
    return fields


def _read_json(line: str) -> Any:
    """Validate every object before parsing a record through the existing register contract."""
    try:
        value = json.loads(line, object_pairs_hook=_unique_fields)
        # Escaped lone surrogates and non-finite numbers survive the standard decoder.
        json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("invalid scan JSON") from None
    return value


def _parse_records(lines: list[str], repo: str) -> tuple[FindingRecord, ...]:
    """Parse record lines into FindingRecord tuples.

    Args:
        lines: The record lines (without header).
        repo: The repository name.

    Returns:
        A tuple of parsed records.

    Raises:
        ValueError: If any record is invalid.
    """
    records: list[FindingRecord] = []
    for line in lines:
        try:
            if len(line) > MAX_LINE:
                raise ValueError("oversized scan record")
            _read_json(line)
            rec = parse_record(line, repo)
        except ValueError:
            raise ValueError("record parse error") from None
        records.append(rec)
    return tuple(records)


def from_text(text: str, repo: str) -> ScanExport:
    """Parse a scan export from text.

    Args:
        text: The text to parse.
        repo: The repository name; must match the header.

    Returns:
        The parsed export.

    Raises:
        ValueError: If the text is invalid.
    """
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("text exceeds MAX_BYTES")

    lines = text.split("\n", MAX_RECORDS + 2)

    # Remove trailing empty line from final newline
    if lines and lines[-1] == "":
        lines = lines[:-1]

    if not lines:
        raise ValueError("empty text")

    # Parse header
    try:
        header = _read_json(lines[0])
    except (ValueError, RecursionError) as exc:
        raise ValueError("header is not JSON") from exc

    if not isinstance(header, dict):
        raise ValueError("header is not an object")

    if set(header.keys()) != _HEADER_KEYS:
        raise ValueError("header has wrong keys")

    _validate_version(header)
    _validate_repo(header, repo)
    _validate_commit(header)
    _validate_scanned(header)
    _validate_incomplete(header)

    record_lines = lines[1:]
    _validate_count(header, record_lines)

    records = _parse_records(record_lines, repo)

    return ScanExport(
        repo=repo,
        commit=header["commit"],
        scanned=header["scanned"],
        incomplete=tuple(header["incomplete"]),
        records=records,
    )


def _write_data(fd: int, data: bytes) -> None:
    """Write all data to fd with fsync and chmod.

    Args:
        fd: The file descriptor to write to.
        data: The bytes to write.

    Raises:
        OSError: If a write, fsync, or chmod fails.
    """
    offset = 0
    while offset < len(data):
        written = os.write(fd, data[offset:])
        if written <= 0:
            raise OSError("write returned zero or negative")
        offset += written
    os.fsync(fd)
    os.chmod(fd, 0o640)


def write(path: Path, export: ScanExport) -> None:
    """Write a scan export atomically.

    Args:
        path: The destination path.
        export: The export to write.

    Raises:
        ValueError: If the export is invalid.
        OSError: If the file system operation fails.
    """
    text = to_text(export)
    from_text(text, export.repo)
    parent = path.parent
    fd: int | None = None
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=str(parent), prefix=".scan_export_", suffix=".tmp")
        try:
            _write_data(fd, text.encode("utf-8"))
        finally:
            if fd is not None:
                os.close(fd)
        os.replace(str(tmp_path), str(path))
    except (ValueError, OSError):
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)
        raise
