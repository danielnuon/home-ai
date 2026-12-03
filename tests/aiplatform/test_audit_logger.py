"""Audit logger: the chain verifies and detects a tampered line (spec 10.10; Phase 1 exit)."""

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest

from aiplatform import ipc
from aiplatform.audit_logger.__main__ import main as audit_main
from aiplatform.audit_logger.chain import Anchor, check_event, seal, verify_file
from aiplatform.audit_logger.client import AuditClient, conform
from aiplatform.audit_logger.log import AuditLog, ChainBrokenError
from aiplatform.audit_logger.server import AuditQuery, AuditWriter
from aiplatform.ipc import JsonLineServer


def _log_with(path: Path, count: int) -> AuditLog:
    log = AuditLog(path, clock=lambda: "2026-12-03T21:00:00Z")
    for n in range(count):
        log.append("aitools", {"event": "tool_call", "tool": "exec.run", "result": f"ok-{n}"})
    return log


type Edit = Callable[[list[bytes]], list[bytes]]


def _rewrite(path: Path, edit: Edit) -> None:
    path.write_bytes(b"".join(edit(path.read_bytes().splitlines(keepends=True))))


def test_an_untouched_chain_verifies(tmp_path: Path) -> None:
    """10.10: each record carries the previous one's hash, and the whole log verifies."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 5).close()

    result = verify_file(path)

    assert (result.ok, result.records) == (True, 5)


def _tamper_value(lines: list[bytes]) -> list[bytes]:
    record = json.loads(lines[2])
    record["result"] = "denied"
    return [*lines[:2], json.dumps(record).encode() + b"\n", *lines[3:]]


@pytest.mark.parametrize(
    ("edit", "error", "line"),
    [
        (_tamper_value, "hash_mismatch", 3),
        (lambda lines: [*lines[:2], *lines[3:]], "sequence_gap", 3),
        (lambda lines: [lines[0], lines[2], lines[1], *lines[3:]], "sequence_gap", 2),
        (lambda lines: [*lines[:-1], lines[-1][:-5]], "partial_line", 5),
    ],
    ids=["changed", "deleted", "reordered", "cut-mid-line"],
)
def test_a_tampered_line_is_detected_where_it_is(
    tmp_path: Path, edit: Edit, error: str, line: int
) -> None:
    """Phase 1 exit: changing, deleting, reordering or cutting a line fails at that line."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 5).close()
    _rewrite(path, edit)

    result = verify_file(path)

    assert (result.ok, result.error, result.line) == (False, error, line)


def test_a_recomputed_record_still_breaks_the_next_link(tmp_path: Path) -> None:
    """10.10: re-sealing an edited record does not help; the next record's prev hash differs."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 5).close()
    lines = path.read_bytes().splitlines(keepends=True)
    record = json.loads(lines[1])
    del record["sha256"]
    record["result"] = "rewritten"
    lines[1] = json.dumps(seal(record)).encode() + b"\n"
    path.write_bytes(b"".join(lines))

    result = verify_file(path)

    assert (result.error, result.line) == ("chain_break", 3)


def test_cutting_the_tail_is_caught_by_the_anchor(tmp_path: Path) -> None:
    """10.10: a shorter valid chain fails against an anchor posted off the Mac."""
    path = tmp_path / "audit.jsonl"
    log = _log_with(path, 5)
    anchor = Anchor(**log.anchor())
    log.close()
    _rewrite(path, lambda lines: lines[:3])

    assert verify_file(path).ok
    assert verify_file(path, anchor).error == "truncated"


def test_the_logger_refuses_to_extend_a_broken_chain(tmp_path: Path) -> None:
    """10.10: on start the logger verifies, and will not append after a tampered line."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 3).close()
    _rewrite(path, _tamper_value)

    with pytest.raises(ChainBrokenError):
        AuditLog(path)


def test_a_restart_continues_the_same_chain(tmp_path: Path) -> None:
    """10.10: the logger picks up the sequence and hash where the file ends."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 2).close()
    _log_with(path, 2).close()

    assert verify_file(path).records == 4


def test_events_carry_only_masked_fields() -> None:
    """10.10: unknown fields, long strings and the stamped fields are refused."""
    assert check_event({"event": "tool_call"}) is None
    assert check_event({"event": "x", "prompt": "hello"}) == "unknown_field"
    assert check_event({"event": "x", "seq": 1}) == "unknown_field"
    assert check_event({"event": "x", "detail": {"body": "a" * 600}}) == "string_too_long"
    assert check_event({"tool": "x"}) == "missing_event"


def test_the_service_name_comes_from_the_peer_not_the_caller(sock_dir: Path) -> None:
    """C11: a record's service is the connecting account, so a service cannot write as another."""
    path = sock_dir / "audit.jsonl"
    log = AuditLog(path)
    socket_path = sock_dir / "audit.sock"
    server = JsonLineServer(socket_path, AuditWriter(log, user_of=lambda _uid: "aitools").handle)
    server.start_in_thread()

    assert AuditClient(socket_path).emit({"event": "tool_call", "component": "tool-server"})
    refused = ipc.call(socket_path, {"op": "append", "event": {"event": "x", "service": "aigate"}})

    record = json.loads(path.read_text().splitlines()[0])
    assert record["service"] == "aitools"
    assert refused == {"ok": False, "error": "unknown_field"}


def test_the_query_socket_is_masked_and_only_for_the_control_center(tmp_path: Path) -> None:
    """C11: aiportal and root may query; answers leave out masked fields; others are refused."""
    log = _log_with(tmp_path / "audit.jsonl", 3)
    log.append("aigate", {"event": "approval", "args_masked": {"h": "abc"}})
    accounts = {1: "aiportal", 2: "aitools"}
    query = AuditQuery(log, user_of=lambda uid: accounts[uid])

    answer = query.handle(1, {"op": "query", "event": "approval"})
    refused = query.handle(2, {"op": "query"})

    assert [r["seq"] for r in answer["records"]] == [4]
    assert "args_masked" not in answer["records"][0]
    assert refused == {"ok": False, "error": "denied"}
    assert query.handle(1, {"op": "verify"})["verified"] is True
    assert query.handle(1, {"op": "anchor"})["seq"] == 4


def test_the_verify_command_exits_nonzero_on_a_broken_chain(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """10.10: the daily job's check is ``python -m aiplatform.audit_logger verify``."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 3).close()
    assert audit_main(["verify", str(path)]) == 0
    _rewrite(path, _tamper_value)

    assert audit_main(["verify", str(path)]) == 1
    assert '"hash_mismatch"' in capsys.readouterr().out


def test_the_log_file_is_readable_by_root_only(tmp_path: Path) -> None:
    """5.5: the audit log is root-only (mode 600 inside a 700 directory)."""
    path = tmp_path / "audit.jsonl"
    _log_with(path, 1).close()

    assert os.stat(path).st_mode & 0o777 == 0o600


def test_every_service_event_shape_is_accepted_by_the_logger(tmp_path: Path) -> None:
    """Events with service-specific fields are folded into detail, not refused (and lost)."""
    samples = [
        {"event": "docker_proxy.refused", "uid": 501, "request": "POST /x", "reason": "r" * 900},
        {"event": "docker_proxy.create", "uid": 501, "args": {"image": "img", "class": "test"}},
        {"event": "egress.connection", "profile": "registries", "task": "T1", "bytes_out": 3},
        {"event": "tool.call", "agent": "Bolt", "tool": "fs.read", "args_masked": {"path": "a"}},
        {"event": "scratch.swept", "folder": "f", "detail": "already a string"},
    ]
    for sample in samples:
        assert check_event(sample) is not None
        fitted = conform(sample)
        assert check_event(fitted) is None, (sample, check_event(fitted))
    assert conform(samples[0])["detail"]["uid"] == 501
    log = AuditLog(tmp_path / "audit.jsonl")
    writer = AuditWriter(log, user_of=lambda _uid: "aitools")
    assert writer.handle(0, {"op": "append", "event": conform(samples[2])})["ok"]
