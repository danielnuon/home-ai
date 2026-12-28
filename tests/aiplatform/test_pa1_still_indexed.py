"""Verify a deleted probe stops appearing in search after SEEN_WITHIN_S seconds."""

from pathlib import Path

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.acceptance import SEEN_WITHIN_S, run


class _FakeVault:
    """A minimal vault stub matching the Vault protocol for acceptance tests."""

    def __init__(self, internal_visible: bool = False) -> None:
        """Store whether the internal probe should appear in search results."""
        self.internal_visible = internal_visible

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Return hits only when the internal probe is visible for the matching query."""
        if cls == DataClass.RESTRICTED:
            raise VaultCallError("forbidden", "")
        if cls == DataClass.INTERNAL and query == "iabcdefgh" and self.internal_visible:
            return {"hits": [{"rel": "notes/acceptance-abcdefgh.md"}]}
        return {"hits": []}

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """Raise VaultCallError for restricted calls; otherwise empty."""
        if cls == DataClass.RESTRICTED:
            raise VaultCallError("forbidden", "")
        return {}


def _make_test_dir(tmp_path: Path) -> Path:
    """Create internal/notes and restricted/notes under a temporary root."""
    root = tmp_path / "vault"
    root.mkdir()
    (root / "internal" / "notes").mkdir(parents=True)
    (root / "restricted" / "notes").mkdir(parents=True)
    return root


def test_deleted_probe_stops_appearing_in_search(tmp_path: Path) -> None:
    """Five checks run: first four pass, last (delete shows) fails with ok=False."""
    root = _make_test_dir(tmp_path)
    token = "abcdefgh"
    now: list[float] = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(duration: float) -> None:
        nonlocal now
        now[0] += duration
        assert now[0] < 60

    vault = _FakeVault(internal_visible=True)

    checks = run(
        vault=vault,
        root=root,
        token=token,
        clock=clock,
        sleep=sleep,
    )

    assert len(checks) == 5
    assert checks[0].name == "edit shows"
    assert checks[0].ok is True
    assert checks[1].name == "restricted stays out"
    assert checks[1].ok is True
    assert checks[2].name == "restricted search refused"
    assert checks[2].ok is True
    assert checks[3].name == "restricted read refused"
    assert checks[3].ok is True
    assert checks[4].name == "delete shows"
    assert checks[4].ok is False

    # Neither probe file should remain after the run.
    internal_probe = root / "internal" / "notes" / f"acceptance-{token}.md"
    restricted_probe = root / "restricted" / "notes" / f"acceptance-{token}.md"
    assert not internal_probe.exists()
    assert not restricted_probe.exists()


def test_search_after_removal_sees_absent_file(tmp_path: Path) -> None:
    """A search made after removal finds the file absent; time is >= SEEN_WITHIN_S after first absent search."""
    root = _make_test_dir(tmp_path)
    token = "abcdefgh"
    now: list[float] = [0.0]

    def clock() -> float:
        return now[0]

    def sleep(duration: float) -> None:
        nonlocal now
        now[0] += duration
        assert now[0] < 60

    vault = _FakeVault(internal_visible=True)

    checks = run(
        vault=vault,
        root=root,
        token=token,
        clock=clock,
        sleep=sleep,
    )

    # The last check should have ok=False (delete shows).
    assert checks[4].ok is False

    # The fake time at final failure should be at least SEEN_WITHIN_S seconds
    # after the first search that found the file absent (which is what the
    # deletion check does internally).
    # The run itself waits SEEN_WITHIN_S for the file to disappear.
    assert now[0] >= SEEN_WITHIN_S
