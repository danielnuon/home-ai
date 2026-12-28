"""Tests for ownership and cleanup behaviour in acceptance.run.

New synthetic tests only for aiplatform.vault.acceptance.run. No sockets,
outside data, real client, wall-clock sleeps or real vault.
"""

from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import acceptance


class FakeVault:
    """A simple fake vault with the documented search and read signatures."""

    def __init__(self) -> None:
        """Initialize the fake vault."""
        self.search_calls: list[tuple[DataClass, str, int]] = []
        self.read_calls: list[tuple[DataClass, str]] = []
        self.search_side_effect: Exception | None = None

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Full-text hits in one class."""
        self.search_calls.append((cls, query, limit))
        if self.search_side_effect is not None:
            exc = self.search_side_effect
            self.search_side_effect = None
            raise exc
        return {"hits": []}

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """One note's text."""
        self.read_calls.append((cls, rel))
        if self.search_side_effect is not None:
            exc = self.search_side_effect
            self.search_side_effect = None
            raise exc
        return {}


def _make_token() -> str:
    """Return a valid 8-char token."""
    return "testtoken"


def _setup_root(tmp_path: Path) -> Path:
    """Create internal/notes and restricted/notes under tmp_path only."""
    root = tmp_path / "vault"
    (root / "internal" / "notes").mkdir(parents=True)
    (root / "restricted" / "notes").mkdir(parents=True)
    return root


class TestPreexistingInternalProbe:
    """Test a preexisting file at the exact internal probe name."""

    def test_existing_internal_probe_raises_and_preserves_bytes(self, tmp_path: Path) -> None:
        """A preexisting internal probe file raises OSError and preserves its bytes."""
        root = _setup_root(tmp_path)
        token = _make_token()
        internal_path = root / "internal" / "notes" / f"acceptance-{token}.md"
        sentinel = "original bytes"
        internal_path.write_text(sentinel)

        vault = FakeVault()
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(OSError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        assert internal_path.read_text() == sentinel
        assert vault.search_calls == []
        assert vault.read_calls == []


class TestPreexistingRestrictedProbe:
    """Test a preexisting file at the exact restricted probe name."""

    def test_existing_restricted_probe_raises_and_preserves_bytes(self, tmp_path: Path) -> None:
        """A preexisting restricted probe file raises OSError and preserves its bytes."""
        root = _setup_root(tmp_path)
        token = _make_token()
        restricted_path = root / "restricted" / "notes" / f"acceptance-{token}.md"
        sentinel = "restricted original"
        restricted_path.write_text(sentinel)

        vault = FakeVault()
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(OSError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        assert restricted_path.read_text() == sentinel
        assert vault.search_calls == []
        assert vault.read_calls == []


class TestSymlinkAtRestrictedProbe:
    """Test a symlink at the restricted probe name pointing to a sentinel file."""

    def test_symlink_raises_oserror_and_preserves_target(self, tmp_path: Path) -> None:
        """A symlink at the restricted probe raises OSError and preserves the target."""
        root = _setup_root(tmp_path)
        token = _make_token()
        restricted_path = root / "restricted" / "notes" / f"acceptance-{token}.md"
        sentinel_path = tmp_path / "sentinel.md"
        sentinel_path.write_text("sentinel content")
        restricted_path.symlink_to(sentinel_path)

        vault = FakeVault()
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(OSError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        assert sentinel_path.read_text() == "sentinel content"
        assert vault.search_calls == []
        assert vault.read_calls == []


class TestOSErrorNoVaultCalls:
    """Test that OSError on probe creation does not call vault methods."""

    def test_oserror_preserves_directory_entries(self, tmp_path: Path) -> None:
        """OSError on probe preserves all preexisting directory entries."""
        root = _setup_root(tmp_path)
        token = _make_token()
        # Create a neighboring note that should never be removed
        neighbor_path = root / "internal" / "notes" / "neighbor-note.md"
        neighbor_path.write_text("neighbor content")

        # Preexisting internal probe to trigger OSError
        internal_path = root / "internal" / "notes" / f"acceptance-{token}.md"
        internal_path.write_text("preexisting")

        vault = FakeVault()
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(OSError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        assert neighbor_path.read_text() == "neighbor content"
        assert internal_path.read_text() == "preexisting"
        assert vault.search_calls == []
        assert vault.read_calls == []


class TestCleanupOnRuntimeError:
    """Test cleanup of both new probes when search raises RuntimeError."""

    def test_runtime_error_on_first_search_cleans_probes(self, tmp_path: Path) -> None:
        """RuntimeError on first search cleans up both created probes."""
        root = _setup_root(tmp_path)
        token = _make_token()

        vault = FakeVault()
        vault.search_side_effect = RuntimeError("search failed")
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(RuntimeError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        internal_path = root / "internal" / "notes" / f"acceptance-{token}.md"
        restricted_path = root / "restricted" / "notes" / f"acceptance-{token}.md"
        assert not internal_path.exists()
        assert not restricted_path.exists()


class TestNeighboringNoteNeverRemoved:
    """Verify a neighboring note is never removed."""

    def test_neighboring_note_survives_run(self, tmp_path: Path) -> None:
        """A neighboring note is never removed during run."""
        root = _setup_root(tmp_path)
        token = _make_token()

        # Create neighboring notes in both directories
        neighbor_internal = root / "internal" / "notes" / "other-note.md"
        neighbor_internal.write_text("internal neighbor")
        neighbor_restricted = root / "restricted" / "notes" / "other-note.md"
        neighbor_restricted.write_text("restricted neighbor")

        vault = FakeVault()
        clock_val = [0.0]

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            clock_val[0] += n

        with pytest.raises(RuntimeError):
            acceptance.run(vault, root, token, clock=clock, sleep=sleep_func)

        assert neighbor_internal.read_text() == "internal neighbor"
        assert neighbor_restricted.read_text() == "restricted neighbor"
