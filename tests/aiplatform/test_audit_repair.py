"""Audit log torn-tail repair (R-47, spec 10.10)."""

import hashlib
import json
import os
import stat
from pathlib import Path

import pytest

from aiplatform.audit_logger.__main__ import main as audit_main
from aiplatform.audit_logger.chain import Anchor, verify_file
from aiplatform.audit_logger.log import (
    AuditLog,
    ChainBrokenError,
    RepairRefusedError,
    repair_torn_tail,
)

TORN = b'{"seq":3,"event":"half'


def clock() -> str:
    """A fixed time, so the kept file's name is known."""
    return "2026-12-04T10:00:00Z"


def two_records(path: Path) -> AuditLog:
    """A log holding two records, closed; returns it for its anchor."""
    log = AuditLog(path, clock=clock)
    log.append("svc", {"event": "one"})
    log.append("svc", {"event": "two"})
    log.close()
    return log


def tear(path: Path) -> None:
    """Append a last line with no newline, as a crash mid-write leaves."""
    with path.open("ab") as f:
        f.write(TORN)


def test_torn_tail_repair(tmp_path: Path) -> None:
    """After tear, repair restores the chain and records the repair."""
    path = tmp_path / "audit.log"
    two_records(path)
    tear(path)

    with pytest.raises(ChainBrokenError):
        AuditLog(path)

    record = repair_torn_tail(path, clock=clock)

    assert verify_file(path).ok
    log2 = AuditLog(path)
    log2.close()
    assert record["seq"] == 3
    assert record["event"] == "audit.repair"
    assert record["result"] == "torn_tail_cut"


def test_torn_bytes_kept(tmp_path: Path) -> None:
    """The torn bytes are kept in a file with mode 0o600."""
    path = tmp_path / "audit.log"
    two_records(path)
    tear(path)

    repair_torn_tail(path, clock=clock)

    kept = tmp_path / "audit.log.torn-2026-12-04T100000Z"
    assert kept.read_bytes() == TORN
    assert stat.S_IMODE(os.stat(kept).st_mode) == 0o600


def test_record_detail_names_byte_count_and_hash(tmp_path: Path) -> None:
    """The record's detail names the byte count and hash."""
    path = tmp_path / "audit.log"
    two_records(path)
    tear(path)

    record = repair_torn_tail(path, clock=clock)

    assert str(len(TORN)) in record["detail"]
    assert hashlib.sha256(TORN).hexdigest() in record["detail"]
    kept = tmp_path / "audit.log.torn-2026-12-04T100000Z"
    assert record["target"] == kept.name


def test_anchor_before_tear_still_checks(tmp_path: Path) -> None:
    """An anchor taken before the tear still checks after the repair."""
    path = tmp_path / "audit.log"
    log = two_records(path)
    a = log.anchor()
    tear(path)
    repair_torn_tail(path, clock=clock)

    result = verify_file(path, Anchor(a["seq"], a["sha256"]))
    assert result.ok


def test_refused_nothing_to_repair(tmp_path: Path) -> None:
    """Refused when there is nothing to repair."""
    path = tmp_path / "audit.log"
    two_records(path)
    before = path.read_bytes()

    with pytest.raises(RepairRefusedError):
        repair_torn_tail(path, clock=clock)

    assert path.read_bytes() == before


def test_refused_missing_file(tmp_path: Path) -> None:
    """Refused when the file is missing."""
    path = tmp_path / "none.log"

    with pytest.raises(RepairRefusedError):
        repair_torn_tail(path, clock=clock)


def test_refused_earlier_line_broken(tmp_path: Path) -> None:
    """Refused when an earlier line is broken."""
    path = tmp_path / "audit.log"
    two_records(path)
    tear(path)

    lines = path.read_bytes().splitlines(keepends=True)
    lines[0] = lines[0].replace(b'"one"', b'"ONE"')
    path.write_bytes(b"".join(lines))

    before = path.read_bytes()
    with pytest.raises(RepairRefusedError):
        repair_torn_tail(path, clock=clock)

    assert path.read_bytes() == before
    assert list(tmp_path.glob("*.torn-*")) == []


def test_command_line(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """The command line: repair returns 0 and prints JSON; second run refuses."""
    path = tmp_path / "audit.log"
    two_records(path)
    tear(path)

    assert audit_main(["repair", str(path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["event"] == "audit.repair"

    assert audit_main(["repair", str(path)]) == 1
    err = capsys.readouterr().err
    assert "repair refused" in err
