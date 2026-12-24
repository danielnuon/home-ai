---
id: mr1f-closes-checks
kind: fix
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [mr2-closes-ops]
allowed_paths:
  - src/aiplatform/operations/finance_closes.py
  - tests/aiplatform/test_mr1f_closes_checks.py
checks:
  - python -m pytest -q tests/aiplatform/test_mr1f_closes_checks.py tests/aiplatform/test_mr1_read_closes.py tests/aiplatform/test_mr2_closes_ops.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/operations/finance_closes.py tests/aiplatform/test_mr1f_closes_checks.py
  - ruff format --check src/aiplatform/operations/finance_closes.py tests/aiplatform/test_mr1f_closes_checks.py
  - mypy --follow-imports=silent src/aiplatform/operations/finance_closes.py
  - pydoclint src/aiplatform/operations/finance_closes.py
---
# Finance: check the close that was opened

## Goal
The review of mr1 and mr2 found that a close was checked by name and opened afterwards, and that no test read a real close through the daemon. The work below is finished and tested: apply it exactly and change nothing else.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing. Never write the file it names as a whole.
```python
"""Apply the finished edit once: each part between two marks gets its new text."""

from pathlib import Path

PARTS = [
    (
        "def _resolve_principal(",
        "def list_closes(",
        r'''def _resolve_principal(
    principal: str,
    settings: dict[str, str],
    *,
    path: Path,
    stepped_up: bool,
) -> str | None:
    """The store's id of one of Brain's principals, once the store may be read.

    Args:
        principal: ``owner``, ``mom`` or ``dad``.
        settings: The gate's settings.
        path: The restricted store.
        stepped_up: A view grant is live.

    Returns:
        The id; None without a store, without this principal in it, or for an unsafe id.

    Raises:
        finance_ops.FinanceRefusedError: Not one of Brain's principals, or no passkey.
    """
    if principal not in finance_ops.BRAIN_PRINCIPALS:
        raise finance_ops.FinanceRefusedError("Unknown principal.")
    conn = finance_ops._open(settings, path, stepped_up)
    if conn is None:
        return None
    with contextlib.closing(conn):
        pid = finance_ops.store_principal(conn, principal)
    return pid if pid is not None and monthly_job.SAFE_ID.fullmatch(pid) else None


''',
    ),
    (
        '    if pid is None:\n        return {"months": []}\n',
        "def read_close(",
        r'''    if pid is None:
        return {"months": []}

    try:
        entries = os.listdir(folder)
    except OSError:
        return {"months": []}
    form = re.compile(rf"({CLOSE_MONTH})-{re.escape(pid)}\.md")
    found = [match[1] for match in map(form.fullmatch, entries) if match]
    months = [month for month in found if _is_file(folder / f"{month}-{pid}.md")]
    return {"months": sorted(months, reverse=True)[:MAX_CLOSES]}


def _is_file(path: Path) -> bool:
    """Whether ``path`` itself is a regular file; a link is not."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


''',
    ),
    (
        '    if pid is None:\n        return {"text": None}\n',
        "",
        r'''    if pid is None or re.fullmatch(CLOSE_MONTH, month) is None:
        return {"text": None}
    try:
        return {"text": _read_text(folder / f"{month}-{pid}.md")}
    except (OSError, ValueError):
        return {"text": None}


def _read_text(path: Path) -> str | None:
    """The text of a close; None when the opened file isn't one that ``monthly_job`` files."""
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        # The opened file is checked, not its name, which could be another file by now.
        facts = os.fstat(handle)
        if not stat.S_ISREG(facts.st_mode) or facts.st_nlink != 1:
            return None
        data = os.read(handle, MAX_CLOSE_BYTES + 1)
    finally:
        os.close(handle)
    return data.decode("utf-8") if len(data) <= MAX_CLOSE_BYTES else None
''',
    ),
]
path = Path("src/aiplatform/operations/finance_closes.py")
text = path.read_text(encoding="utf-8")
for start, end, new in PARTS:
    assert text.count(start) == 1, start
    first = text.index(start)
    last = text.index(end, first) if end else len(text)
    text = text[:first] + new + text[last:]
text = text.replace("  # noqa: PLR0911,PLR0913,C901 -- the read", "  # noqa: PLR0913 -- the read")
path.write_text(text, encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_mr1f_closes_checks.py with this text.
```python
"""The monthly closes: what is checked before a file is read, and the daemon's real answers."""

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.operations import finance_closes, finance_ops
from aiplatform.operations.service import BRAIN_OPS, OpsService
from aiplatform.personal.restricted import Caller, open_restricted

OFF = {"stepup.restricted_views": "off"}
ON = {"stepup.restricted_views": "on"}


@pytest.fixture
def store(tmp_path: Path) -> Path:
    """A store with the Owner (id ``me``) and mom."""
    path = tmp_path / "personal-restricted.db"
    conn = open_restricted(Caller("tools", restricted_scope=True), path)
    for pid, relationship in (("me", "self"), ("mom", "parent")):
        conn.execute(
            "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
            (pid, pid, relationship),
        )
    conn.close()
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """One close each for the Owner and mom."""
    folder = tmp_path / "monthly"
    folder.mkdir()
    (folder / "2026-01-me.md").write_text("the owner's close", encoding="utf-8")
    (folder / "2026-02-mom.md").write_text("mom's close", encoding="utf-8")
    return folder


def open_files() -> int:
    """How many files this process holds open."""
    return len(os.listdir("/dev/fd"))


@pytest.mark.parametrize("settings", [ON, {}])
def test_a_locked_store_keeps_the_folder_closed(
    store: Path, folder: Path, monkeypatch: pytest.MonkeyPatch, settings: dict[str, str]
) -> None:
    """Not even a file's name is looked at without the passkey."""
    looked: list[object] = []
    monkeypatch.setattr(finance_closes, "_read_text", looked.append)
    monkeypatch.setattr(finance_closes, "_is_file", looked.append)
    monkeypatch.setattr(finance_closes.os, "listdir", looked.append)
    with pytest.raises(finance_ops.FinanceStepUpError):
        finance_closes.list_closes("owner", settings, path=store, folder=folder)
    for month in ("2026-01", "2026-05", "no month"):
        with pytest.raises(finance_ops.FinanceStepUpError):
            finance_closes.read_close("owner", month, settings, path=store, folder=folder)
    assert looked == []


def test_the_newest_two_years(store: Path, folder: Path) -> None:
    """The oldest months are the ones left out."""
    for year in (2023, 2024, 2025):
        for month in range(1, 13):
            (folder / f"{year}-{month:02d}-me.md").touch()
    months = finance_closes.list_closes("owner", OFF, path=store, folder=folder)["months"]
    assert (len(months), months[0], months[-1]) == (24, "2026-01", "2024-02")


def test_each_principal_has_its_own(store: Path, folder: Path) -> None:
    """An id that ends in another one is another principal."""
    (folder / "2026-03-x-me.md").touch()
    (folder / "x2026-03-me.md").touch()
    for principal, month in (("owner", "2026-01"), ("mom", "2026-02")):
        found = finance_closes.list_closes(principal, OFF, path=store, folder=folder)
        assert found == {"months": [month]}
    other = finance_closes.read_close("owner", "2026-02", OFF, path=store, folder=folder)
    assert other == {"text": None}


def test_a_month_never_leads_out_of_the_folder(store: Path, folder: Path) -> None:
    """A file that really is one folder up stays unread."""
    (folder.parent / "2026-01-me.md").write_text("elsewhere", encoding="utf-8")
    answer = finance_closes.read_close("owner", "../2026-01", OFF, path=store, folder=folder)
    assert answer == {"text": None}


def test_an_unsafe_id_has_no_closes(
    store: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also when a file with that very name is there."""
    (folder / "2026-01-not safe.md").touch()
    monkeypatch.setattr(finance_ops, "store_principal", lambda *_arguments: "not safe")
    assert finance_closes.list_closes("owner", OFF, path=store, folder=folder) == {"months": []}
    answer = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
    assert answer == {"text": None}


def test_the_opened_file_is_checked(
    store: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second name that appears just before the file is opened is still noticed."""
    real_open = os.open

    def late(path: Path, flags: int) -> int:
        """Give the file another name, then open it."""
        os.link(path, folder / "other")
        return real_open(path, flags)

    monkeypatch.setattr(finance_closes.os, "open", late)
    answer = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
    assert answer == {"text": None}


def test_the_largest_close(store: Path, folder: Path) -> None:
    """The limit itself is allowed, one byte more is not."""
    size = finance_closes.MAX_CLOSE_BYTES
    for extra, text in ((0, "x" * size), (1, None)):
        (folder / "2026-01-me.md").write_bytes(b"x" * (size + extra))
        answer = finance_closes.read_close("owner", "2026-01", OFF, path=store, folder=folder)
        assert answer == {"text": text}


def test_no_file_stays_open(store: Path, folder: Path) -> None:
    """The daemon runs for months, so a refused file must be closed too."""
    (folder / "2026-03-me.md").mkdir()
    before = open_files()
    for month in ("2026-01", "2026-03", "2026-04"):
        finance_closes.read_close("owner", month, OFF, path=store, folder=folder)
    assert open_files() == before


def daemon(store: Path, folder: Path, settings: dict[str, str], kill: dict[str, bool]) -> Any:
    """Brain's requests to a daemon on this store, whose gate takes the proof ``good``."""
    service = OpsService(
        scheduler=None,  # type: ignore[arg-type]  # finance reads never touch it
        rules=[],
        watchdog_status=folder / "none.json",
        backup_status=folder / "none.json",
        callers=frozenset({1}),
        gate=lambda op: settings if op == "settings" else kill,
        clock=lambda: datetime(2026, 2, 2, 12, tzinfo=UTC),
        redeem_view_proof=lambda proof: proof == "good",
        restricted_path=store,
        monthly_dir=folder,
    )
    return lambda op, **fields: service.handle(1, {"op": op, "principal": "owner", **fields})


def test_the_daemon_reads_the_filed_closes(store: Path, folder: Path) -> None:
    """One proof opens the list and then a close, from the daemon's own folder."""
    ask = daemon(store, folder, ON, {"all": False})
    assert ask("finance.closes")["error"] == "step_up_required"
    assert ask("finance.close", month="2026-01", proof="bad")["error"] == "step_up_required"
    listed = ask("finance.closes", proof="good")
    assert listed == {"ok": True, "result": {"months": ["2026-01"]}}
    read = ask("finance.close", month="2026-01")
    assert read == {"ok": True, "result": {"text": "the owner's close"}}
    for fields in ({}, {"month": None}, {"month": "2026-02"}, {"month": ["2026-01"]}):
        assert ask("finance.close", **fields) == {"ok": True, "result": {"text": None}}


@pytest.mark.parametrize("op", ["finance.closes", "finance.close"])
def test_the_kill_switch_locks_the_closes(store: Path, folder: Path, op: str) -> None:
    """A grant that was live a moment ago is gone."""
    kill = {"all": False}
    ask = daemon(store, folder, ON, kill)
    assert ask(op, month="2026-01", proof="good")["ok"]
    kill["all"] = True
    assert ask(op, month="2026-01", proof="good")["error"] == "step_up_required"


def test_an_operation_without_a_reader_is_refused(
    store: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new name in the list never falls through to a figure's rows."""
    monkeypatch.setattr("aiplatform.operations.service.BRAIN_OPS", BRAIN_OPS | {"finance.new"})
    answer = daemon(store, folder, OFF, {"all": False})("finance.new")
    assert answer == {"ok": False, "error": "conflict", "message": "Unknown request."}
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. An independent reviewer reads every line, because these are private finance files.

## Done when
Every check above passes in /work. Then submit.
