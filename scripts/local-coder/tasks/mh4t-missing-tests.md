---
id: mh4t-missing-tests
kind: tests
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - tests/aiplatform/test_mh2_fix_item.py
  - tests/aiplatform/test_mh3_case_file.py
  - tests/aiplatform/test_mh4_watch.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh2_fix_item.py tests/aiplatform/test_mh3_case_file.py tests/aiplatform/test_mh4_watch.py
  - ruff check tests/aiplatform/test_mh2_fix_item.py tests/aiplatform/test_mh3_case_file.py tests/aiplatform/test_mh4_watch.py
  - ruff format --check tests/aiplatform/test_mh2_fix_item.py tests/aiplatform/test_mh3_case_file.py tests/aiplatform/test_mh4_watch.py
---
# Heal main: five missing tests

## Goal
The review of mh2 to mh4 found the code right, but some faults would go unnoticed. These tests catch them. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "tests/aiplatform/test_mh2_fix_item.py",
        r"""    assert not main_heal.drop_item(tmp_path, FIRST)
    assert list(tmp_path.iterdir()) == []
""",
        r'''    assert not main_heal.drop_item(tmp_path, FIRST)
    assert list(tmp_path.iterdir()) == []


def test_a_link_to_a_real_folder_is_no_item(tmp_path: Path) -> None:
    """Neither call writes behind it."""
    other = tmp_path / "other"
    other.mkdir()
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / ITEM).symlink_to(other)
    assert not main_heal.fix_item(tmp_path, FIRST, ["test"])
    assert not main_heal.drop_item(tmp_path, FIRST)
    assert list(other.iterdir()) == []
''',
    ),
    (
        "tests/aiplatform/test_mh3_case_file.py",
        r"""    assert heal.limits_ok(past, "c" * 16, NOW + timedelta(hours=1)) is allowed
""",
        r'''    assert heal.limits_ok(past, "c" * 16, NOW + timedelta(hours=1)) is allowed


def test_a_linked_record_is_refused(tmp_path: Path) -> None:
    """Nothing is written behind the link, and the case stays open."""
    main_heal.save_case(tmp_path, case())
    target = tmp_path / "target"
    target.write_text("other")
    (tmp_path / main_heal.CLOSED).symlink_to(target)
    with pytest.raises(OSError):
        main_heal.close_case(tmp_path, case(), NOW)
    assert target.read_text() == "other"
    assert main_heal.read_case(tmp_path) == case()
''',
    ),
    (
        "tests/aiplatform/test_mh4_watch.py",
        r"""    assert (main.queue / main_heal.CHECKED).stat().st_mtime == before
""",
        r'''    assert (main.queue / main_heal.CHECKED).stat().st_mtime == before


def test_the_item_keeps_the_first_commit_when_main_moves(main: Main) -> None:
    """A commit on top of the red ones doesn't rename the item."""
    main.look((B, "red"), (A, "red"))
    assert main.look((C, "red"), (B, "red"), (A, "red")) == ["main: fix requested"]
    assert [p.name for p in (main.queue / "work").iterdir()] == [f"heal-{A[:12]}"]


def test_a_waiting_case_does_not_choose_the_first_commit(main: Main) -> None:
    """Only the red commit counts, not the one that was waited for."""
    main.look((A, "pending"))
    assert main.look((B, "red"), (A, "pending")) == ["main: checks run again"]
    assert main.case()["first"] == B


def test_a_linked_mark_is_refused(main: Main) -> None:
    """The time of another file never changes."""
    main.look((A, "green"))
    mark = main.queue / main_heal.CHECKED
    target = mark.rename(main.queue / "other")
    mark.symlink_to(target)
    before = target.stat().st_mtime
    assert main.look() == ["main: not checked"]
    assert target.stat().st_mtime == before
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. No code changes.

## Done when
Every check above passes in /work. Then submit.
