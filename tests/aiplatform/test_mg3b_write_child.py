"""The main entry point reads stdin, validates, and writes notes as the Owner."""

import io
import json
import os
from pathlib import Path

import pytest

from aiplatform.vault import migration_write

ROOF = ("cases", "id-c1", "notes/cases/roof-c1.md", "# Roof\n\nCall the caf\u00e9.\n")
DOOR = ("cases", "id-c2", "notes/cases/door-c2.md", "# Door\r\n")
SHED = ("projects", "id-p1", "projects/shed-p1.md", "# Shed\n")
BATCH = (ROOF, DOOR, SHED)
COUNTS = {"cases": 2, "obligations": 0, "assets": 0, "projects": 1, "leads": 0}


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    """A vault with the two folders that must exist."""
    for name in ("notes", "projects"):
        (tmp_path / "internal" / name).mkdir(parents=True)
    return tmp_path


@pytest.fixture(autouse=True)
def _umask_fixture() -> None:
    """Save and restore the umask for the whole test run."""
    old = os.umask(0o022)
    yield
    os.umask(old)


def _make_input(root: Path, notes: tuple[tuple[str, str, str, str], ...]) -> bytes:
    """Build the JSON input bytes for main."""
    obj = {"root": str(root), "notes": [list(n) for n in notes], "set_aside": False}
    return json.dumps(obj).encode("utf-8")


def test_good_batch_returns_zero_and_prints_counts(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A good batch returns 0 and prints counts; the note exists."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    stdin = _make_input(vault, BATCH)
    stdout = io.StringIO()
    result = migration_write.main(io.BytesIO(stdin), stdout)
    assert result == 0
    line = stdout.getvalue()
    parsed = json.loads(line)
    assert parsed["ok"] is True
    assert parsed["counts"] == COUNTS
    # Verify the note was actually written
    assert (vault / "internal" / "notes/cases/roof-c1.md").exists()
    assert os.umask(0o022) == 0o007


def test_root_euid_returns_one_and_refuses(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """os.geteuid returning 0: returns 1, refuses, and stdin was not read."""
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    stdin = io.BytesIO(_make_input(vault, BATCH))
    stdout = io.StringIO()
    result = migration_write.main(stdin, stdout)
    assert result == 1
    line = stdout.getvalue()
    parsed = json.loads(line)
    assert parsed["ok"] is False
    assert parsed["error"] == "Refusing to run as root."
    # stdin was not read
    assert stdin.tell() == 0


@pytest.mark.parametrize(
    ("data", "description"),
    [
        (b"", "empty"),
        (b"not json", "not JSON"),
        (b"[]", "a list"),
        (b'{"root": "/x"}', "a missing key"),
        (b'{"root": "/x", "notes": []}', "no set_aside"),
        (b'{"set_aside": false, "root": "/x", "notes": [], "extra": 1}', "an extra key"),
        (b'{"set_aside": false, "root": "relative", "notes": []}', "a relative root"),
        (
            b'{"set_aside": false, "root": "/x", "notes": [["cases", "id", "rel"]]}',
            "a note with three items",
        ),
        (
            b'{"set_aside": false, "root": "/x", "notes": [["cases", 1, "rel", "text"]]}',
            "a note with a number in it",
        ),
        (b"\xff\xfe", "bytes that are not UTF-8"),
        (
            json.dumps({"set_aside": False, "root": "/x", "notes": []}).encode("utf-16"),
            "UTF-16 encoded",
        ),
        (
            json.dumps({"set_aside": False, "root": "/x\x00", "notes": []}).encode("utf-8"),
            "root with null byte",
        ),
        (
            json.dumps({"set_aside": False, "root": 42, "notes": []}).encode("utf-8"),
            "root that is a number",
        ),
        (
            json.dumps({"set_aside": False, "root": "/x", "notes": {}}).encode("utf-8"),
            '"notes": {}',
        ),
        (
            json.dumps({"set_aside": False, "root": "/x", "notes": ["abcd"]}).encode("utf-8"),
            '"notes": ["abcd"]',
        ),
        (b"[" * 200000, "RecursionError"),
    ],
)
def test_bad_input_returns_one_and_says_bad_input(
    vault: Path, monkeypatch: pytest.MonkeyPatch, data: bytes, description: str
) -> None:
    """Parametrized bad input gives "Bad input." and 1."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    stdin = io.BytesIO(data)
    stdout = io.StringIO()
    result = migration_write.main(stdin, stdout)
    assert result == 1
    line = stdout.getvalue()
    parsed = json.loads(line)
    assert parsed["ok"] is False
    assert parsed["error"] == "Bad input."


def test_max_input_bytes_exceeded(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MAX_INPUT_BYTES of len(data) returns 0, len(data) - 1 gives "Bad input."."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    with pytest.MonkeyPatch.context() as mp:
        data = _make_input(vault, BATCH)
        mp.setattr(migration_write, "MAX_INPUT_BYTES", len(data))
        # Exactly MAX_INPUT_BYTES: should succeed
        stdin = io.BytesIO(data)
        stdout = io.StringIO()
        result = migration_write.main(stdin, stdout)
        assert result == 0
        # MAX_INPUT_BYTES - 1: should fail (reads len(data) > MAX_INPUT_BYTES)
        mp.setattr(migration_write, "MAX_INPUT_BYTES", len(data) - 1)
        stdin = io.BytesIO(data)
        stdout = io.StringIO()
        result = migration_write.main(stdin, stdout)
        assert result == 1
        line = stdout.getvalue()
        parsed = json.loads(line)
        assert parsed["ok"] is False
        assert parsed["error"] == "Bad input."
        assert stdin.tell() <= len(data)


def test_different_note_already_there(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A different note already there gives the vault sentence and 1."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    # Put a different note at the path first
    note_path = vault / "internal" / "notes/cases/roof-c1.md"
    note_path.parent.mkdir(parents=True, exist_ok=True)
    note_path.write_bytes(b"Someone else's note\n")
    stdin = _make_input(vault, BATCH)
    stdout = io.StringIO()
    result = migration_write.main(io.BytesIO(stdin), stdout)
    assert result == 1
    line = stdout.getvalue()
    parsed = json.loads(line)
    assert parsed["ok"] is False
    assert "The vault already has a different note" in parsed["error"]


def test_oserror_from_write_notes(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """write_notes patched to raise OSError: "The disk refused a write.", no secret."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)

    def fake_write_notes(root: Path, notes: list[tuple[str, str, str, str]]) -> dict[str, int]:
        """Fake that raises OSError."""
        raise OSError("secret /path")

    monkeypatch.setattr(migration_write, "write_notes", fake_write_notes)
    stdin = _make_input(vault, BATCH)
    stdout = io.StringIO()
    result = migration_write.main(io.BytesIO(stdin), stdout)
    assert result == 1
    line = stdout.getvalue()
    parsed = json.loads(line)
    assert parsed["ok"] is False
    assert parsed["error"] == "The disk refused a write."
    assert "secret" not in line


def test_runtime_error_propagates(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """write_notes patched to raise RuntimeError: it propagates."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)

    def fake_write_notes(root: Path, notes: list[tuple[str, str, str, str]]) -> dict[str, int]:
        """Fake that raises RuntimeError."""
        raise RuntimeError("something went wrong")

    monkeypatch.setattr(migration_write, "write_notes", fake_write_notes)
    stdin = _make_input(vault, BATCH)
    stdout = io.StringIO()
    with pytest.raises(RuntimeError, match="something went wrong"):
        migration_write.main(io.BytesIO(stdin), stdout)


def test_no_arguments_reads_stdin_and_prints_line(
    vault: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """main() with no arguments reads sys.stdin.buffer and prints to sys.stdout."""
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    data = _make_input(vault, BATCH)
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(data)))
    result = migration_write.main()
    assert result == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["ok"] is True
    assert parsed["counts"] == COUNTS
