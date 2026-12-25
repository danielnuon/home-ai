"""Known bugs: reading them and finding their lines (se1)."""

import datetime
import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "local-coder"))
seeded: Any = importlib.import_module("seeded_review")

PATH = "src/pkg/mod.py"
DAY = datetime.date(2026, 1, 2)


def patch(path: str, old: str = "a", new: str = "b") -> str:
    """A diff that changes one line of ``path``."""
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-{old}\n+{new}\n"
    )


def meta(**changes: Any) -> str:
    """The ``meta.json`` of a good seed, with changes."""
    good = {"id": "sum-sign", "path": PATH, "test": "tests/test_mod.py::test_sum", "note": 1}
    return json.dumps(good | changes)


def test_a_good_seed() -> None:
    """Every field; the test's own file is not repeated and the order stays."""
    also = ["tests/z.py", "tests/test_mod.py", "tests/a.py", "tests/z.py"]
    seed = seeded.parse_seed(meta(also_caught_by=also), patch(PATH))
    assert (seed.id, seed.path, seed.diff) == ("sum-sign", PATH, patch(PATH))
    assert seed.hide == ("tests/test_mod.py", "tests/z.py", "tests/a.py")


def test_the_least_a_seed_needs() -> None:
    """No other test files, a test without ``::`` and the longest id."""
    seed = seeded.parse_seed(meta(id="0" * 64, test="tests/t.py"), patch(PATH))
    assert (seed.id, seed.hide) == ("0" * 64, ("tests/t.py",))


@pytest.mark.parametrize("text", ["{", "[]", '"id"', "null"])
def test_meta_that_is_no_object(text: str) -> None:
    """Not JSON, or JSON of another kind."""
    with pytest.raises(ValueError):
        seeded.parse_seed(text, patch(PATH))


@pytest.mark.parametrize(
    "changes",
    [
        *({"id": bad} for bad in (None, 7, "", "Bad", "-a", "a\n", "a_b", "0" * 65)),
        *({"path": bad} for bad in (None, 7, "a/../b.py", "/a.py", "a//b.py", "./a.py", "a.txt")),
        *({"test": bad} for bad in (None, 7, "src/x.py::t", "tests/x.txt::t", "tests/../x.py")),
        *({"also_caught_by": bad} for bad in (None, "tests/x.py", ["src/x.py"], [7])),
    ],
)
def test_a_bad_field(changes: dict[str, Any]) -> None:
    """The diff names the same path, so only the field itself can be the reason."""
    path = changes.get("path")
    with pytest.raises(ValueError, match=r"bad|path"):
        seeded.parse_seed(meta(**changes), patch(path if isinstance(path, str) else PATH))


@pytest.mark.parametrize("key", ["id", "path", "test"])
def test_a_missing_field(key: str) -> None:
    """All three are needed."""
    data = json.loads(meta())
    del data[key]
    with pytest.raises(ValueError):
        seeded.parse_seed(json.dumps(data), patch(PATH))


@pytest.mark.parametrize(
    "diff",
    [
        "",
        patch("src/pkg/other.py"),
        patch(PATH) + patch("src/pkg/other.py"),
        patch(PATH).replace(f"--- a/{PATH}", "--- /dev/null"),
        patch(PATH).replace(f"+++ b/{PATH}", "+++ /dev/null"),
    ],
)
def test_a_diff_that_does_not_change_just_the_file(diff: str) -> None:
    """Nothing, another file, two files, a new file and a deleted one."""
    with pytest.raises(ValueError, match="exactly"):
        seeded.parse_seed(meta(), diff)


def test_the_real_seeds() -> None:
    """Every one parses and names files that exist."""
    seeds = seeded.load_seeds(ROOT)
    names = [seed.id for seed in seeds]
    assert len(names) >= 15
    assert names == sorted(names)
    for seed in seeds:
        assert all((ROOT / file).is_file() for file in (seed.path, *seed.hide)), seed.id


def plant(root: Path, folder: str, text: str) -> None:
    """Write one seed's folder."""
    home = root / seeded.SEEDS_DIR / folder
    home.mkdir(parents=True)
    (home / "meta.json").write_text(text, encoding="utf-8")
    (home / "defect.diff").write_text(patch(PATH, "é", "è"), encoding="utf-8")


def test_load_seeds_by_folder(tmp_path: Path) -> None:
    """Sorted by name; a plain file beside the folders is ignored."""
    plant(tmp_path, "b", meta(id="b"))
    plant(tmp_path, "a", meta(id="a"))
    (tmp_path / seeded.SEEDS_DIR / "README.md").write_text("words")
    seeds = seeded.load_seeds(tmp_path)
    assert [seed.id for seed in seeds] == ["a", "b"]
    assert seeds[0].diff == patch(PATH, "é", "è")


@pytest.mark.parametrize("text", [meta(id="other"), "{", "[]"])
def test_load_seeds_names_the_bad_folder(tmp_path: Path, text: str) -> None:
    """Its id is another name, or it doesn't parse."""
    plant(tmp_path, "one", text)
    with pytest.raises(ValueError, match=r"^one: "):
        seeded.load_seeds(tmp_path)


def test_load_seeds_needs_both_files(tmp_path: Path) -> None:
    """A missing file is an OSError."""
    plant(tmp_path, "one", meta(id="one"))
    (tmp_path / seeded.SEEDS_DIR / "one" / "defect.diff").unlink()
    with pytest.raises(OSError):
        seeded.load_seeds(tmp_path)


@pytest.mark.parametrize(
    ("good", "bad", "lines"),
    [
        ("a\nb\nc\n", "a\nX\nc\n", (2,)),
        ("a\nb\nc\n", "a\nc\n", (1, 2)),
        ("a\nb\n", "b\n", (1,)),
        ("a\nb\n", "a\n", (1,)),
        ("a\n", "a\nb\nc\n", (2, 3)),
        ("a\nb\nc\nd\ne\n", "X\nb\nc\nd\nY\n", (1, 5)),
        ("a\n", "", ()),
        ("", "a\n", (1,)),
        ("a\x0cb\nc\n", "a\x0cb\nX\n", (2,)),
    ],
)
def test_defect_lines(good: str, bad: str, lines: tuple[int, ...]) -> None:
    """Changed, removed and added lines, at the ends too; a form feed is no line end."""
    assert seeded.defect_lines(good, bad) == lines


def test_defect_lines_in_a_long_file() -> None:
    """A line that is common in a long file still counts as the same line."""
    good = "x\n" * 300 + "y\n"
    assert seeded.defect_lines(good, "x\n" * 300 + "z\n") == (301,)


@pytest.mark.parametrize("other", ["a\nb\n", "a\nb"])
def test_defect_lines_need_a_difference(other: str) -> None:
    """The last line's end is no difference."""
    with pytest.raises(ValueError, match="same lines"):
        seeded.defect_lines("a\nb\n", other)


def test_task_id() -> None:
    """One per change of the night, and no other number."""
    assert [seeded.task_id(DAY, number) for number in (1, 3)] == [
        "daily-20260102-1",
        "daily-20260102-3",
    ]
    for number in (0, 4, True):
        with pytest.raises(ValueError):
            seeded.task_id(DAY, number)


def test_review_text() -> None:
    """A review like any other, with no word about what it is for."""
    text = seeded.review_text("daily-20260102-1", "abc1234", PATH)
    assert "id: rv-daily-20260102-1\n" in text
    assert f"# Review daily-20260102-1: Add {PATH}\n" in text
    assert "abc1234" in text
    assert (
        f"## The spec\n\nWrite {PATH}. The docstrings and comments in the file are its "
        "specification: the code must do everything they say.\n" in text
    )
    assert "## Check results\n\nThe checks passed.\n" in text
    for word in ("seed", "bug", "planted", "defect"):
        assert word not in text.lower()
