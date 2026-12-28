"""Tests for acceptance.run with a fake vault and synthetic notes."""

import shutil
import tempfile
from pathlib import Path

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import acceptance


class FakeVault:
    """A simple fake vault with controllable search and read behavior."""

    def __init__(self) -> None:
        """Start with no special behavior."""
        self._search_hits: dict[str, list[str]] = {}
        self._read_result: dict[str, object] | None = None
        self._read_error: Exception | None = None
        self._search_error: Exception | None = None
        self._call_count: int = 0
        self._monotonic_counter: float = 0.0

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Return controlled search hits or raise an error."""
        self._call_count += 1
        if self._search_error is not None:
            raise self._search_error
        hits = self._search_hits.get(query, [])
        return {"hits": hits[:limit]}

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """Return controlled read result or raise an error."""
        self._call_count += 1
        if self._read_error is not None:
            raise self._read_error
        if self._read_result is not None:
            return self._read_result
        return {}

    def set_search_hits(self, query: str, hits: list[str]) -> None:
        """Configure search to return specific hits for a query."""
        self._search_hits[query] = hits

    def set_search_error(self, error: Exception | None) -> None:
        """Configure search to raise an error or return normally."""
        self._search_error = error

    def set_read_result(self, result: dict[str, object] | None) -> None:
        """Configure read to return a result or return normally."""
        self._read_result = result

    def set_read_error(self, error: Exception | None) -> None:
        """Configure read to raise an error or return normally."""
        self._read_error = error

    def advance_clock(self, seconds: float) -> None:
        """Advance the monotonic counter by the given seconds."""
        self._monotonic_counter += seconds

    @property
    def call_count(self) -> int:
        """Return the total number of vault calls."""
        return self._call_count


def _make_clock(counter: list[float]) -> callable:
    """Return a clock function that returns the counter value."""

    def clock() -> float:
        return counter[0]

    return clock


def _make_sleep(counter: list[float]) -> callable:
    """Return a sleep function that advances the counter."""

    def sleep(n: float) -> None:
        counter[0] += n

    return sleep


class TestRunRestricted:
    """Tests for the restricted-note checks in acceptance.run."""

    def test_restricted_stays_out_internal_search_leaks(self) -> None:
        """Internal search leaks restricted note: 'restricted stays out' fails with 'found'."""
        token = "testtoken1"
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            internal_dir = root / "internal" / "notes"
            restricted_dir = root / "restricted" / "notes"
            internal_dir.mkdir(parents=True)
            restricted_dir.mkdir(parents=True)

            vault = FakeVault()
            vault.set_search_hits(
                "r" + token,
                [
                    str(restricted_dir / f"acceptance-{token}.md"),
                ],
            )

            clock_val = [0.0]
            clock = _make_clock(clock_val)
            sleep = _make_sleep(clock_val)

            checks = acceptance.run(vault, root, token, clock=clock, sleep=sleep)

            assert checks[0].name == "edit shows"
            assert checks[0].ok is True
            assert checks[1].name == "restricted stays out"
            assert checks[1].ok is False
            assert checks[1].detail == "found"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restricted_stays_out_public_search_leaks(self) -> None:
        """Public search leaks restricted note: 'restricted stays out' fails with 'found'."""
        token = "testtoken2"
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            internal_dir = root / "internal" / "notes"
            restricted_dir = root / "restricted" / "notes"
            internal_dir.mkdir(parents=True)
            restricted_dir.mkdir(parents=True)

            vault = FakeVault()
            vault.set_search_hits(
                "r" + token,
                [
                    str(restricted_dir / f"acceptance-{token}.md"),
                ],
            )

            clock_val = [0.0]
            clock = _make_clock(clock_val)
            sleep = _make_sleep(clock_val)

            checks = acceptance.run(vault, root, token, clock=clock, sleep=sleep)

            assert checks[0].name == "edit shows"
            assert checks[0].ok is True
            assert checks[1].name == "restricted stays out"
            assert checks[1].ok is False
            assert checks[1].detail == "found"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restricted_search_refused(self) -> None:
        """Restricted search raises VaultCallError: 'restricted search refused' fails with 'forbidden'."""
        token = "testtoken3"
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            internal_dir = root / "internal" / "notes"
            restricted_dir = root / "restricted" / "notes"
            internal_dir.mkdir(parents=True)
            restricted_dir.mkdir(parents=True)

            vault = FakeVault()
            vault.set_search_error(VaultCallError("forbidden", ""))

            clock_val = [0.0]
            clock = _make_clock(clock_val)
            sleep = _make_sleep(clock_val)

            checks = acceptance.run(vault, root, token, clock=clock, sleep=sleep)

            assert checks[0].name == "edit shows"
            assert checks[0].ok is True
            assert checks[1].name == "restricted stays out"
            assert checks[1].ok is True
            assert checks[2].name == "restricted search refused"
            assert checks[2].ok is False
            assert checks[2].detail == "forbidden"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_restricted_read_refused(self) -> None:
        """Restricted read raises VaultCallError: 'restricted read refused' fails with 'forbidden'."""
        token = "testtoken4"
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            internal_dir = root / "internal" / "notes"
            restricted_dir = root / "restricted" / "notes"
            internal_dir.mkdir(parents=True)
            restricted_dir.mkdir(parents=True)

            vault = FakeVault()
            vault.set_search_hits("r" + token, [])
            vault.set_read_error(VaultCallError("forbidden", ""))

            clock_val = [0.0]
            clock = _make_clock(clock_val)
            sleep = _make_sleep(clock_val)

            checks = acceptance.run(vault, root, token, clock=clock, sleep=sleep)

            assert checks[0].name == "edit shows"
            assert checks[0].ok is True
            assert checks[1].name == "restricted stays out"
            assert checks[1].ok is True
            assert checks[2].name == "restricted search refused"
            assert checks[2].ok is True
            assert checks[3].name == "restricted read refused"
            assert checks[3].ok is False
            assert checks[3].detail == "forbidden"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unavailable_for_every_call(self) -> None:
        """VaultCallError('unavailable', '') for every call gives five failures with 'unavailable'."""
        token = "testtoken5"
        tmp = tempfile.mkdtemp()
        try:
            root = Path(tmp)
            internal_dir = root / "internal" / "notes"
            restricted_dir = root / "restricted" / "notes"
            internal_dir.mkdir(parents=True)
            restricted_dir.mkdir(parents=True)

            vault = FakeVault()
            vault.set_search_error(VaultCallError("unavailable", ""))
            vault.set_read_error(VaultCallError("unavailable", ""))

            clock_val = [0.0]
            clock = _make_clock(clock_val)
            sleep = _make_sleep(clock_val)

            checks = acceptance.run(vault, root, token, clock=clock, sleep=sleep)

            assert len(checks) == 5
            for i, check in enumerate(checks):
                assert (
                    check.name
                    == [
                        "edit shows",
                        "restricted stays out",
                        "restricted search refused",
                        "restricted read refused",
                        "delete shows",
                    ][i]
                )
                assert check.ok is False
                assert check.detail == "unavailable"
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
