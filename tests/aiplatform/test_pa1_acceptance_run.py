"""The Phase 2 acceptance run (pa1): five checks against a made-up vault service."""

from pathlib import Path

import pytest

from aiplatform.aivault.client import VaultCallError
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault import acceptance

TOKEN = "abcd1234"
REL = f"notes/acceptance-{TOKEN}.md"
NAMES = [
    "edit shows",
    "restricted stays out",
    "restricted search refused",
    "restricted read refused",
    "delete shows",
]
PUBLIC, INTERNAL, RESTRICTED = DataClass.PUBLIC, DataClass.INTERNAL, DataClass.RESTRICTED


class FakeVault:
    """Sees the notes in the folder as they were ``lag`` seconds ago, on a clock it moves."""

    def __init__(self, root: Path, lag: float = 0.0) -> None:
        """An empty vault that refuses restricted calls."""
        self.root = root
        self.now = 100.0
        self.lag = lag
        self.forgets = True
        self.leaks: tuple[DataClass, ...] = ()
        self.leak_rel = REL
        self.refuses = {"search": "forbidden", "read": "forbidden"}
        self.error: Exception | None = None
        self.past: list[tuple[float, dict[str, str]]] = [(0.0, {})]
        for name in ("internal", "restricted"):
            (root / name / "notes").mkdir(parents=True)

    def clock(self) -> float:
        """The time now; it also notes what the folder holds."""
        files = {
            f"{path.parent.parent.name}/{path.name}": path.read_text()
            for path in self.root.glob("*/notes/*.md")
        }
        if files != self.past[-1][1]:
            self.past.append((self.now, files))
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the clock."""
        self.clock()
        self.now += seconds

    def search(self, cls: DataClass, query: str, limit: int) -> dict[str, object]:
        """Hits in one class, late by ``lag``."""
        assert limit == 10
        self.clock()
        if self.error is not None:
            raise self.error
        if cls is RESTRICTED:
            if self.refuses["search"]:
                raise VaultCallError(self.refuses["search"], "")
            return {"hits": []}
        if cls in self.leaks and query.startswith("r"):
            return {"hits": [{"rel": self.leak_rel}]}
        files = [files for when, files in self.past if when <= self.now - self.lag][-1]
        if not self.forgets:
            files = max((files for _, files in self.past), key=len)
        words = [text for name, text in files.items() if name.startswith(cls.name.lower())]
        return {"hits": [{"rel": REL} for text in words if query in text.split()]}

    def read(self, cls: DataClass, rel: str) -> dict[str, object]:
        """Refused for restricted notes."""
        assert (cls, rel) == (RESTRICTED, REL)
        if self.error is not None:
            raise self.error
        if self.refuses["read"]:
            raise VaultCallError(self.refuses["read"], "")
        return {"rel": rel, "text": ""}


def _run(vault: FakeVault, token: str = TOKEN) -> list[acceptance.Check]:
    """The five checks; no probe is left behind."""
    try:
        return acceptance.run(vault, vault.root, token, clock=vault.clock, sleep=vault.sleep)
    finally:
        assert list(vault.root.glob("*/notes/*")) == []


def _failed(checks: list[acceptance.Check]) -> dict[str, str]:
    """The failed checks and why; the order is always the same."""
    assert [check.name for check in checks] == NAMES
    return {check.name: check.detail for check in checks if not check.ok}


def test_a_good_vault_passes(tmp_path: Path) -> None:
    """All five pass, and the two timed ones say how long they took."""
    checks = _run(FakeVault(tmp_path, lag=2.0))
    assert _failed(checks) == {}
    assert [check.detail for check in checks] == ["2.0 s", "", "", "", "2.0 s"]


def test_a_slow_edit(tmp_path: Path) -> None:
    """A note that shows after 11 s is too late."""
    assert _failed(_run(FakeVault(tmp_path, lag=11.0))) == {"edit shows": "not seen"}


def test_a_deleted_note_that_is_still_found(tmp_path: Path) -> None:
    """The index must forget the note too."""
    vault = FakeVault(tmp_path)
    vault.forgets = False
    checks = _run(vault)
    assert _failed(checks) == {"delete shows": "still there"}


@pytest.mark.parametrize("cls", [INTERNAL, PUBLIC])
@pytest.mark.parametrize("rel", [REL, f"restricted/{REL}"])
def test_a_leak_is_found(tmp_path: Path, cls: DataClass, rel: str) -> None:
    """Any hit on the restricted word is a leak, whatever path it names."""
    vault = FakeVault(tmp_path)
    vault.leaks, vault.leak_rel = (cls,), rel
    assert _failed(_run(vault)) == {"restricted stays out": "found"}


def test_a_late_leak_is_found(tmp_path: Path) -> None:
    """The search waits until a leak had time to show."""
    vault = FakeVault(tmp_path)
    asked: list[float] = []
    search = vault.search

    def spy(cls: DataClass, query: str, limit: int) -> dict[str, object]:
        if query.startswith("r"):
            asked.append(vault.now)
        return search(cls, query, limit)

    vault.search = spy  # type: ignore[method-assign]
    _run(vault)
    assert min(asked) == 100.0 + acceptance.SEEN_WITHIN_S


@pytest.mark.parametrize("op", ["search", "read"])
@pytest.mark.parametrize(("code", "detail"), [("", "not refused"), ("busy", "busy")])
def test_restricted_must_be_refused(tmp_path: Path, op: str, code: str, detail: str) -> None:
    """An answer fails the check, and so does any error but ``forbidden``."""
    vault = FakeVault(tmp_path)
    vault.refuses[op] = code
    assert _failed(_run(vault)) == {f"restricted {op} refused": detail}


def test_a_vault_that_is_down(tmp_path: Path) -> None:
    """Every check fails with the error's code, and none is skipped."""
    vault = FakeVault(tmp_path)
    vault.error = VaultCallError("unavailable", "")
    assert _failed(_run(vault)) == dict.fromkeys(NAMES, "unavailable")


def test_an_unknown_error_leaves_no_probe(tmp_path: Path) -> None:
    """The probes go away whatever happened."""
    vault = FakeVault(tmp_path)
    vault.error = RuntimeError("made up")
    with pytest.raises(RuntimeError, match="made up"):
        _run(vault)


@pytest.mark.parametrize("folder", ["internal", "restricted"])
def test_a_note_that_was_there_stays(tmp_path: Path, folder: str) -> None:
    """Only files this run made are removed."""
    vault = FakeVault(tmp_path)
    mine = tmp_path / folder / REL
    mine.write_text("mine")
    with pytest.raises(FileExistsError):
        acceptance.run(vault, tmp_path, TOKEN, clock=vault.clock, sleep=vault.sleep)
    assert [path.read_text() for path in tmp_path.glob("*/notes/*")] == ["mine"]


@pytest.mark.parametrize(
    "token", ["short", "UPPERCASE1", "../../../x", "abcdefgh\n", "a" * 33, "abcd efgh"]
)
def test_bad_tokens(tmp_path: Path, token: str) -> None:
    """Nothing is written for a token that isn't plain."""
    with pytest.raises(ValueError, match="bad token"):
        _run(FakeVault(tmp_path), token)


def test_one_probe_that_stays_does_not_keep_the_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each probe is tried, and the failure is still raised."""
    unlink = Path.unlink

    def refuse_internal(path: Path, missing_ok: bool = False) -> None:
        if "internal" in path.parts:
            raise PermissionError("no")
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse_internal)
    vault = FakeVault(tmp_path)
    vault.error = RuntimeError("down")
    with pytest.raises(PermissionError):
        acceptance.run(vault, tmp_path, TOKEN, clock=vault.clock, sleep=vault.sleep)
    assert [path.parts[-3] for path in tmp_path.glob("*/notes/*.md")] == ["internal"]
