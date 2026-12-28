"""Test that a missing first probe does not skip the later acceptance checks.

Verifies that when the internal probe is never found by search, the remaining
four checks still execute and pass.
"""

import os
from pathlib import Path

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.acceptance import run


class FakeVault:
    """A minimal vault client for testing.

    Always returns empty hits for search. Raises VaultCallError for
    any restricted operation.
    """

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Return empty hits for every search."""
        if cls == DataClass.RESTRICTED:
            raise VaultCallError("forbidden", "")
        return {"hits": []}

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """Raise VaultCallError for restricted reads."""
        if cls == DataClass.RESTRICTED:
            raise VaultCallError("forbidden", "")
        return {"content": ""}


def test_missing_first_probe_does_not_skip_later_checks(tmp_path: Path) -> None:
    """A missing first probe must not skip the later acceptance checks.

    Uses a fake vault that never finds the internal probe and refuses all
    restricted calls. Asserts five checks: the first fails, the remaining
    four pass, elapsed time is between 10 and 21 seconds, and no probe
    files remain after the run.
    """
    now: list[float] = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(duration: float) -> None:
        now[0] += duration
        assert now[0] < 60

    root = tmp_path
    os.makedirs(root / "internal" / "notes", exist_ok=True)
    os.makedirs(root / "restricted" / "notes", exist_ok=True)

    vault = FakeVault()
    token = "abcdefgh"

    checks = run(
        vault=vault,
        root=root,
        token=token,
        clock=clock,
        sleep=sleep,
    )

    assert len(checks) == 5

    # First check: edit shows — fails because the probe is never visible
    assert checks[0].name == "edit shows"
    assert checks[0].ok is False
    assert checks[0].detail == "not seen"

    # Remaining four checks all pass
    for check in checks[1:]:
        assert check.ok is True

    # Elapsed time at least 10 seconds and no more than 21
    assert now[0] >= 10.0
    assert now[0] <= 21.0

    # Neither probe file should be left after the run
    internal_probe = root / "internal" / "notes" / f"acceptance-{token}.md"
    restricted_probe = root / "restricted" / "notes" / f"acceptance-{token}.md"
    assert not internal_probe.exists()
    assert not restricted_probe.exists()
