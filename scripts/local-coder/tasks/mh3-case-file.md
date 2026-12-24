---
id: mh3-case-file
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [mh2-fix-item]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh3_case_file.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh3_case_file.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_case_file.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_case_file.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: keep the case

## Goal
Write the bodies of `read_case`, `save_case`, `close_case` and `past_cases` in scripts/local-coder/main_heal.py, exactly as the docstrings say. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/main_heal.py")
text = path.read_text()
old = """import shutil
import tempfile
"""
new = """import shutil
import stat
import tempfile
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = queue
    _not_written("mh3-case-file")


def save_case("""
new = """    raw = _read_regular(queue / CASE, _MAX_CASE)
    try:
        found = json.loads(raw or b"null")
    except (ValueError, RecursionError):
        return None
    return found if _is_case(found) else None


_MAX_CASE = 16_384
_KEPT_LINES = 200


def _read_regular(path: Path, most: int | None = None) -> bytes | None:
    \"\"\"A regular file's bytes; None when it is missing, a link, another kind or too large.\"\"\"
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            return None
        with os.fdopen(handle, "rb", closefd=False) as src:
            raw = src.read() if most is None else src.read(most + 1)
    finally:
        os.close(handle)
    return None if most is not None and len(raw) > most else raw


def _time(value: object) -> datetime | None:
    \"\"\"An ISO time with a zone, or None for anything else.\"\"\"
    try:
        found = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return found if found is not None and found.tzinfo is not None else None


def _is_case(found: object) -> bool:
    \"\"\"Whether ``found`` has exactly the keys and types that :data:`CASE` documents.\"\"\"
    keys = {"version", "signature", "first", "head", "jobs", "opened", "step", "since"}
    if not isinstance(found, dict) or set(found) != keys:
        return False
    texts = [found["signature"], found["first"], found["head"], found["step"]]
    jobs = found["jobs"]
    if not isinstance(jobs, list) or not all(isinstance(t, str) for t in [*texts, *jobs]):
        return False
    if type(found["version"]) is not int or found["version"] != 1 or found["step"] not in STEPS:
        return False
    return _time(found["opened"]) is not None and _time(found["since"]) is not None


def _heal_folder(queue: Path) -> Path:
    \"\"\"The queue's ``heal`` folder, made when missing.

    Args:
        queue: The queue folder.

    Returns:
        The folder.

    Raises:
        OSError: It is a symbolic link.
    \"\"\"
    folder = (queue / CASE).parent
    if folder.is_symlink():
        raise OSError("heal is a symbolic link")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_case("""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    \"\"\"  # noqa: DOC502 the queue task writing the body raises it
    _ = queue, case
    _not_written("mh3-case-file")
"""
new = """    \"\"\"  # noqa: DOC502, DOC503 _heal_folder and the writes raise it
    folder = _heal_folder(queue)
    handle, name = tempfile.mkstemp(prefix=".main-", dir=folder)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(json.dumps(dict(case), indent=2) + "\\n")
        os.replace(name, queue / CASE)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = queue, case, now
    _not_written("mh3-case-file")
"""
new = """    if case["step"] != "waiting":
        ends = {"rerun": "flaky", "parked": "parked"}
        state = ends.get(case["step"])
        if state is None:
            state = "healed" if drop_item(queue, case["first"]) else "cleared"
        line = {
            "version": 1,
            "signature": case["signature"],
            "source": "ci",
            "first": case["first"],
            "opened": case["opened"],
            "closed": now.isoformat(),
            "state": state,
        }
        _heal_folder(queue)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
        with os.fdopen(os.open(queue / CLOSED, flags, 0o600), "a", encoding="utf-8") as out:
            out.write(json.dumps(line) + "\\n")
    (queue / CASE).unlink(missing_ok=True)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    _ = queue
    _not_written("mh3-case-file")


def watch("""
new = """    raw = _read_regular(queue / CLOSED) or b""
    out: list[dict[str, Any]] = []
    for line in raw.splitlines()[-_KEPT_LINES:]:
        try:
            found = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(found, dict) or found.get("state") not in ("healed", "cleared", "parked"):
            continue
        opened = _time(found.get("opened"))
        if opened is not None and isinstance(found.get("signature"), str):
            out.append({"signature": found["signature"], "time": opened, "open": False})
    return out


def watch("""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_mh3_case_file.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_mh3_case_file.py
"""Tests for main_heal: the open case and the record of closed ones."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import heal  # noqa: E402
import main_heal  # noqa: E402

NOW = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)


def case(**changes: Any) -> dict[str, Any]:
    """A good case, with changes."""
    return {
        "version": 1,
        "signature": "c" * 16,
        "first": "a" * 40,
        "head": "b" * 40,
        "jobs": ["lint"],
        "opened": NOW.isoformat(),
        "step": "rerun",
        "since": NOW.isoformat(),
    } | changes


def closed(queue: Path) -> list[Any]:
    """Every closed case."""
    path = queue / main_heal.CLOSED
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def row(**changes: Any) -> str:
    """One line of the closed cases, with changes."""
    line = {"version": 1, "signature": "s", "opened": NOW.isoformat(), "state": "cleared"}
    return json.dumps(line | changes)


def store(queue: Path, name: str, text: str) -> None:
    """Write a file in the queue folder."""
    (queue / name).parent.mkdir(exist_ok=True)
    (queue / name).write_text(text)


def test_a_saved_case_reads_back(tmp_path: Path) -> None:
    """The folder is made, a second save replaces the first, and nothing else is left."""
    main_heal.save_case(tmp_path, case())
    main_heal.save_case(tmp_path, case(step="fix"))
    assert main_heal.read_case(tmp_path) == case(step="fix")
    assert [p.name for p in (tmp_path / "heal").iterdir()] == ["main.json"]


def test_a_linked_heal_folder_is_refused(tmp_path: Path) -> None:
    """Nothing is written behind a symbolic link."""
    other = tmp_path / "other"
    other.mkdir()
    (tmp_path / "heal").symlink_to(other)
    with pytest.raises(OSError, match="symbolic link"):
        main_heal.save_case(tmp_path, case())
    assert list(other.iterdir()) == []


def test_a_failed_save_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The error comes out and the folder stays clean."""

    def full(*_args: object) -> None:
        """Fail as a full disk does."""
        raise OSError("disk full")

    monkeypatch.setattr(main_heal.os, "replace", full)
    with pytest.raises(OSError, match="disk full"):
        main_heal.save_case(tmp_path, case())
    assert list((tmp_path / "heal").iterdir()) == []


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[" * 50_000,
        "[]",
        "null",
        json.dumps({k: v for k, v in case().items() if k != "head"}),
        json.dumps(case(extra=1)),
        json.dumps(case(version=2)),
        json.dumps(case(version=True)),
        json.dumps(case(step="other")),
        json.dumps(case(step=1)),
        json.dumps(case(jobs="lint")),
        json.dumps(case(jobs=[1])),
        json.dumps(case(first=None)),
        json.dumps(case(opened="2026-01-02T03:04:00")),
        json.dumps(case(since="2026-01-02T03:04:00")),
        json.dumps(case(since="soon")),
        json.dumps(case(opened=5)),
    ],
)
def test_a_broken_case_is_no_case(tmp_path: Path, text: str) -> None:
    """Anything but the documented object reads as None."""
    store(tmp_path, main_heal.CASE, text)
    assert main_heal.read_case(tmp_path) is None


def test_the_size_limit_is_exact(tmp_path: Path) -> None:
    """16,384 bytes are read and one more is refused."""
    text = json.dumps(case())
    store(tmp_path, main_heal.CASE, text.ljust(16_384))
    assert main_heal.read_case(tmp_path) == case()
    store(tmp_path, main_heal.CASE, text.ljust(16_385))
    assert main_heal.read_case(tmp_path) is None


def test_only_a_regular_file_is_a_case(tmp_path: Path) -> None:
    """No file, a symbolic link and a folder read as None."""
    assert main_heal.read_case(tmp_path) is None
    store(tmp_path, "real.json", json.dumps(case()))
    (tmp_path / "heal").mkdir()
    path = tmp_path / main_heal.CASE
    path.symlink_to(tmp_path / "real.json")
    assert main_heal.read_case(tmp_path) is None
    path.unlink()
    path.mkdir()
    assert main_heal.read_case(tmp_path) is None


@pytest.mark.parametrize(
    ("step", "merged", "state"),
    [
        ("rerun", True, "flaky"),
        ("parked", True, "parked"),
        ("fix", True, "healed"),
        ("fix", False, "cleared"),
    ],
)
def test_closing_records_how_it_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str, merged: bool, state: str
) -> None:
    """One line with exactly the documented keys, and the case is gone."""
    asked: list[str] = []

    def drop(_queue: Path, first: str) -> bool:
        """Remember what was asked."""
        asked.append(first)
        return merged

    monkeypatch.setattr(main_heal, "drop_item", drop)
    main_heal.save_case(tmp_path, case(step=step))
    main_heal.close_case(tmp_path, case(step=step), NOW + timedelta(hours=1))
    assert closed(tmp_path) == [
        {
            "version": 1,
            "signature": "c" * 16,
            "source": "ci",
            "first": "a" * 40,
            "opened": NOW.isoformat(),
            "closed": (NOW + timedelta(hours=1)).isoformat(),
            "state": state,
        }
    ]
    assert asked == (["a" * 40] if step == "fix" else [])
    assert not (tmp_path / main_heal.CASE).exists()


def test_a_waiting_case_leaves_no_line(tmp_path: Path) -> None:
    """Nothing had failed, so there is nothing to record."""
    main_heal.save_case(tmp_path, case(step="waiting"))
    main_heal.close_case(tmp_path, case(step="waiting"), NOW)
    assert closed(tmp_path) == []
    assert not (tmp_path / main_heal.CASE).exists()


def test_a_second_close_adds_a_line(tmp_path: Path) -> None:
    """Closing works without the case file, and earlier lines stay."""
    main_heal.close_case(tmp_path, case(), NOW)
    main_heal.close_case(tmp_path, case(step="parked"), NOW)
    assert [line["state"] for line in closed(tmp_path)] == ["flaky", "parked"]


def test_past_cases_skip_what_does_not_count(tmp_path: Path) -> None:
    """Flaky, broken and incomplete lines are left out."""
    lines = [
        row(),
        row(state="flaky"),
        "{",
        "[]",
        row(opened="2026-01-02T03:04:00"),
        row(signature=1),
        row(state="other"),
        row(signature="t", state="parked"),
    ]
    store(tmp_path, main_heal.CLOSED, "\n".join(lines) + "\n")
    assert main_heal.past_cases(tmp_path) == [
        {"signature": "s", "time": NOW, "open": False},
        {"signature": "t", "time": NOW, "open": False},
    ]


def test_only_the_last_lines_count(tmp_path: Path) -> None:
    """Of 205 lines the first five are left out."""
    store(tmp_path, main_heal.CLOSED, "\n".join(row(signature=str(n)) for n in range(205)))
    found = [one["signature"] for one in main_heal.past_cases(tmp_path)]
    assert found == [str(n) for n in range(5, 205)]


def test_no_record_and_a_link_give_nothing(tmp_path: Path) -> None:
    """Without a regular file there are no past cases."""
    assert main_heal.past_cases(tmp_path) == []
    store(tmp_path, "real.jsonl", row())
    (tmp_path / "heal").mkdir()
    (tmp_path / main_heal.CLOSED).symlink_to(tmp_path / "real.jsonl")
    assert main_heal.past_cases(tmp_path) == []


@pytest.mark.parametrize(("step", "allowed"), [("parked", False), ("rerun", True)])
def test_the_limit_counts_fixes_only(tmp_path: Path, step: str, allowed: bool) -> None:
    """Three real cases of one failure use up its attempts; three flaky ones do not."""
    for _ in range(3):
        main_heal.close_case(tmp_path, case(step=step), NOW)
    past = main_heal.past_cases(tmp_path)
    assert heal.limits_ok(past, "c" * 16, NOW + timedelta(hours=1)) is allowed
```

## Read only these
- `sed -n '/^def read_case(/,/^def watch(/p' scripts/local-coder/main_heal.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
