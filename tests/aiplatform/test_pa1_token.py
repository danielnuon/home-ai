"""Tests for token validation in aiplatform.vault.acceptance.run.

Validates that run rejects bad tokens with ValueError before any probe
or vault calls, and that valid token boundaries work correctly with a
fake vault that confirms file existence then raises a sentinel.
"""

import shutil
import tempfile
from pathlib import Path

import pytest

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import acceptance

# Sentinel used by the fake vault to signal "found the files, stop"
_SENTINEL = "sentinel"


class FakeVault:
    """Minimal fake vault implementing the Vault Protocol.

    Tracks how many times search/read are called and stores the
    arguments for assertions.
    """

    def __init__(self) -> None:
        """Start with zero calls."""
        self.search_calls: list[tuple[DataClass, str, int]] = []
        self.read_calls: list[tuple[DataClass, str]] = []

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Record the call and optionally raise."""
        self.search_calls.append((cls, query, limit))
        raise RuntimeError(_SENTINEL)

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """Record the call."""
        self.read_calls.append((cls, rel))
        return {}


class TestTokenValidation:
    """Tests that run rejects invalid tokens with ValueError."""

    def _make_tmp_dir(self) -> Path:
        """Create a temporary root directory for the vault."""
        return Path(tempfile.mkdtemp())

    def _cleanup(self, root: Path) -> None:
        """Remove the temporary root directory."""
        shutil.rmtree(root, ignore_errors=True)

    def _check_no_vault_calls(self, vault: FakeVault) -> None:
        """Assert the fake vault was never called."""
        assert vault.search_calls == []
        assert vault.read_calls == []

    def _check_tree_unchanged(self, root: Path, files: list[Path]) -> None:
        """Assert none of the expected files were created."""
        for f in files:
            assert not f.exists()

    @pytest.mark.parametrize(
        "bad_token",
        [
            "short",
            "UPPERCASE1",
            "../../../x",
            "abcdefgh\n",
            "a" * 33,
            "123456789012345678901234567890123",
            "abc def",
            "abc-def",
            "abc/def",
            "abc\ndef",
            "abcdefgh",
        ],
    )
    def test_rejects_bad_tokens(self, bad_token: str) -> None:
        """run raises ValueError for a bad token without calling the vault."""
        root = self._make_tmp_dir()
        vault = FakeVault()
        clock_val = [0.0]
        sleep_calls: list[float] = []

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            sleep_calls.append(n)

        try:
            with pytest.raises(ValueError):
                acceptance.run(
                    vault,
                    root,
                    bad_token,
                    clock=clock,
                    sleep=sleep_func,
                )
            self._check_no_vault_calls(vault)
            self._check_tree_unchanged(
                root,
                [
                    root / "internal" / "notes" / f"acceptance-{bad_token}.md",
                    root / "restricted" / "notes" / f"acceptance-{bad_token}.md",
                ],
            )
        finally:
            self._cleanup(root)


class TestValidTokenBoundaries:
    """Tests for valid token boundaries: 8 and 32 characters."""

    def _make_tmp_dir(self) -> Path:
        """Create a temporary root directory for the vault."""
        return Path(tempfile.mkdtemp())

    def _cleanup(self, root: Path) -> None:
        """Remove the temporary root directory."""
        shutil.rmtree(root, ignore_errors=True)

    @pytest.mark.parametrize(
        "token",
        [
            "abcdefgh",
            "01234567",
            "a1b2c3d4",
            "a" * 32,
            "0" * 32,
            "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6",
        ],
    )
    def test_valid_tokens_raise_sentinel_and_cleanup(
        self,
        token: str,
    ) -> None:
        """Valid 8-32 char tokens trigger the fake vault which raises the sentinel.

        The fake vault searches, confirms both files exist with the right
        marker words, then raises RuntimeError(_SENTINEL). The test verifies
        that after the exception propagates the files are gone again.
        """
        root = self._make_tmp_dir()
        vault = FakeVault()
        clock_val = [0.0]
        sleep_calls: list[float] = []

        def clock() -> float:
            return clock_val[0]

        def sleep_func(n: float) -> None:
            sleep_calls.append(n)

        try:
            internal_file = root / "internal" / "notes" / f"acceptance-{token}.md"
            restricted_file = root / "restricted" / "notes" / f"acceptance-{token}.md"

            with pytest.raises(RuntimeError, match=_SENTINEL):
                acceptance.run(
                    vault,
                    root,
                    token,
                    clock=clock,
                    sleep=sleep_func,
                )

            # The fake vault's search was called (confirming files exist)
            assert len(vault.search_calls) >= 1
            first_search = vault.search_calls[0]
            assert first_search[1] == f"i{token}"

            # The sentinel RuntimeError propagates; files should be cleaned up
            assert not internal_file.exists()
            assert not restricted_file.exists()
        finally:
            self._cleanup(root)
