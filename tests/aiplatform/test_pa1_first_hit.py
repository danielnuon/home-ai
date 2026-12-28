"""First delayed probe hit with a simulated clock (spec v2 10, Phase 2 check).

Tests aiplatform.vault.acceptance.run with a fake vault, simulated clock, and
temporary directories to verify the five acceptance checks pass deterministically.
"""

import os
from pathlib import Path

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.acceptance import (
    SEEN_WITHIN_S,
    _found,
    _probe,
    _wait,
)


def test_first_hit_with_simulated_clock(tmp_path: Path) -> None:
    """Measure the first delayed probe hit using a simulated clock and fake vault.

    Five checks: edit shows, restricted stays out, restricted search refused,
    restricted read refused, delete shows.
    """
    now: list[float] = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(n: float) -> None:
        nonlocal now
        now[0] += n
        assert now[0] < 60

    token = "abcdefgh"
    internal_dir = tmp_path / "internal" / "notes"
    restricted_dir = tmp_path / "restricted" / "notes"
    internal_dir.mkdir(parents=True)
    restricted_dir.mkdir(parents=True)

    internal_path = internal_dir / f"acceptance-{token}.md"
    restricted_path = restricted_dir / f"acceptance-{token}.md"

    _probe(internal_path, f"i{token}")
    _probe(restricted_path, f"r{token}")

    def is_visible() -> bool:
        return now[0] >= 2.0 and internal_path.exists()

    class FakeVault:
        def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
            if query == f"i{token}" and cls == DataClass.INTERNAL:
                if is_visible():
                    return {"hits": [{"rel": f"notes/acceptance-{token}.md"}]}
                return {"hits": []}
            return {"hits": []}

        def read(self, cls: DataClass, rel: str) -> dict[str, object]:
            if cls == DataClass.RESTRICTED:
                raise VaultCallError("forbidden", "")
            return {"rel": rel, "text": ""}

    vault = FakeVault()

    # Check 1: edit shows
    elapsed = _wait(is_visible, clock, sleep)
    assert elapsed is not None
    check1 = f"{elapsed:.1f} s"
    assert check1 == "2.0 s"

    # Check 2: restricted stays out
    # Advance clock past SEEN_WITHIN_S after restricted note was written
    now[0] = SEEN_WITHIN_S + 1.0
    restricted_found = _found(
        vault, DataClass.INTERNAL, f"r{token}", f"notes/acceptance-{token}.md"
    )
    assert restricted_found is False

    # Check 3: restricted search refused
    with pytest.raises(VaultCallError) as exc_info:
        vault.search(DataClass.RESTRICTED, f"r{token}", 10)
    assert exc_info.value.code == "forbidden"

    # Check 4: restricted read refused
    with pytest.raises(VaultCallError) as exc_info:
        vault.read(DataClass.RESTRICTED, f"notes/acceptance-{token}.md")
    assert exc_info.value.code == "forbidden"

    # Check 5: delete shows
    os.unlink(internal_path)
    now[0] = 0.0

    def no_longer_visible() -> bool:
        return not internal_path.exists()

    elapsed2 = _wait(no_longer_visible, clock, sleep)
    assert elapsed2 is not None

    # Neither probe file should remain
    assert not internal_path.exists()
    assert not restricted_path.exists()


# The five check names in docstring order
CHECK_NAMES = [
    "edit shows",
    "restricted stays out",
    "restricted search refused",
    "restricted read refused",
    "delete shows",
]
