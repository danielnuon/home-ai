"""Tests for parse_diff in scripts/local-coder/diffcheck.py."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

parse_diff = dc.parse_diff


def test_one_modified_file():
    """One modified file: path, created=False, deleted=False, added with correct line numbers.

    removed texts without -.
    """
    diff = (
        "diff --git a/src/example.py b/src/example.py\n"
        "--- a/src/example.py\n"
        "+++ b/src/example.py\n"
        "@@ -1,3 +1,4 @@\n"
        " line1\n"
        "-old line\n"
        "+new line\n"
        " line3\n"
    )
    result = parse_diff(diff)
    assert len(result) == 1
    f = result[0]
    assert f.path == "src/example.py"
    assert f.created is False
    assert f.deleted is False
    assert f.added == ((2, "new line"),)
    assert f.removed == ("old line",)


def test_created_and_deleted_files():
    """A created file (--- /dev/null) has created=True; a deleted one (+++ /dev/null) has.

    deleted=True and its old path.
    """
    diff = (
        "diff --git a/src/new.py b/src/new.py\n"
        "--- /dev/null\n"
        "+++ b/src/new.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+line1\n"
        "+line2\n"
        "\n"
        "diff --git a/src/old.py b/src/old.py\n"
        "--- a/src/old.py\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "-old1\n"
        "-old2\n"
    )
    result = parse_diff(diff)
    assert len(result) == 2
    created = result[0]
    assert created.path == "src/new.py"
    assert created.created is True
    assert created.deleted is False
    deleted = result[1]
    assert deleted.path == "src/old.py"
    assert deleted.created is False
    assert deleted.deleted is True


def test_two_files_keep_diff_order():
    """Two files keep diff order."""
    diff = (
        "diff --git a/src/first.py b/src/first.py\n"
        "--- a/src/first.py\n"
        "+++ b/src/first.py\n"
        "@@ -1 +1,2 @@\n"
        " old\n"
        "+added\n"
        "\n"
        "diff --git a/src/second.py b/src/second.py\n"
        "--- a/src/second.py\n"
        "+++ b/src/second.py\n"
        "@@ -1 +1,2 @@\n"
        " old\n"
        "+added2\n"
    )
    result = parse_diff(diff)
    assert len(result) == 2
    assert result[0].path == "src/first.py"
    assert result[1].path == "src/second.py"


def test_mode_change_only():
    """A mode-change-only file (headers, no hunks) appears with empty tuples."""
    diff = "diff --git a/src/mode.py b/src/mode.py\n--- a/src/mode.py\n+++ b/src/mode.py\n"
    result = parse_diff(diff)
    assert len(result) == 1
    f = result[0]
    assert f.path == "src/mode.py"
    assert f.created is False
    assert f.deleted is False
    assert f.added == ()
    assert f.removed == ()


def test_no_newline_and_ignored_text():
    r"""\ No newline at end of file is ignored; text before the first diff --git is ignored.

    "" gives [].
    """
    diff = (
        "some preamble text\n"
        "\n"
        "diff --git a/src/example.py b/src/example.py\n"
        "--- a/src/example.py\n"
        "+++ b/src/example.py\n"
        "@@ -1,2 +1,2 @@\n"
        " line1\n"
        "-old\n"
        "+new\n"
        r"\ No newline at end of file\n"
    )
    result = parse_diff(diff)
    assert len(result) == 1
    f = result[0]
    assert f.path == "src/example.py"
    assert f.added == ((2, "new"),)
    assert f.removed == ("old",)

    # Empty diff gives empty list
    assert parse_diff("") == []


def test_header_lookalikes_inside_a_hunk_are_content():
    """A removed '-- x' and an added '++ y' inside a hunk are lines, not file headers."""
    diff = (
        "diff --git a/doc.md b/doc.md\n"
        "--- a/doc.md\n"
        "+++ b/doc.md\n"
        "@@ -1,2 +1,2 @@\n"
        " keep\n"
        "--- x\n"
        "+++ y\n"
    )
    (f,) = dc.parse_diff(diff)
    assert f.path == "doc.md"
    assert f.added == ((2, "++ y"),)
    assert f.removed == ("-- x",)


def test_second_file_without_index_line_starts_fresh():
    """A new diff --git line ends the previous file's hunk, even with no index line after it."""
    diff = (
        "diff --git a/a.py b/a.py\n"
        "--- a/a.py\n"
        "+++ b/a.py\n"
        "@@ -1,1 +1,1 @@\n"
        "+x\n"
        "diff --git a/b.py b/b.py\n"
        "--- a/b.py\n"
        "+++ b/b.py\n"
        "@@ -1,1 +5,1 @@\n"
        "+y\n"
    )
    a, b = dc.parse_diff(diff)
    assert (a.path, a.added, a.removed) == ("a.py", ((1, "x"),), ())
    assert (b.path, b.added, b.removed) == ("b.py", ((5, "y"),), ())


def test_metadata_only_git_diff_keeps_protected_paths() -> None:
    """Real mode and binary diffs omit the pair of text headers."""
    diff = (
        "diff --git a/scripts/run job b/scripts/run job\nold mode 100644\nnew mode 100755\n"
        "diff --git a/tests/a.bin b/tests/a.bin\ndeleted file mode 100644\n"
        "Binary files a/tests/a.bin and /dev/null differ\n"
        "diff --git a/scripts/pic b/scripts/pic\nnew file mode 100644\nGIT binary patch\n"
    )
    files = parse_diff(diff)
    assert files == [
        dc.FileDiff("scripts/run job", False, False, (), ()),
        dc.FileDiff("tests/a.bin", False, True, (), ()),
        dc.FileDiff("scripts/pic", True, False, (), ()),
    ]
    assert dc.protected_hits((f.path for f in files), iter(["scripts/"])) == [
        "scripts/pic",
        "scripts/run job",
    ]
    assert dc.weakened_tests(files) == ["deletes test file tests/a.bin"]


def test_git_quoted_path_and_space_terminator() -> None:
    """Quoted UTF-8 bytes and a header's tab delimiter are not part of the file name."""
    diff = (
        'diff --git "a/scripts/\\303\\251.py" "b/scripts/\\303\\251.py"\n'
        '--- "a/scripts/\\303\\251.py"\n+++ "b/scripts/\\303\\251.py"\n'
        "diff --git a/scripts/a b.py b/scripts/a b.py\n"
        "--- a/scripts/a b.py\t\n+++ b/scripts/a b.py\t\n"
    )
    assert [f.path for f in parse_diff(diff)] == ["scripts/é.py", "scripts/a b.py"]


def test_rename_and_copy_use_destination_even_without_hunks() -> None:
    """Git names the destination in extended headers on a pure rename or copy."""
    diff = (
        "diff --git a/x b/scripts/new.py\nsimilarity index 100%\n"
        "rename from x\nrename to scripts/new.py\n"
        "diff --git a/x b/scripts/a b.py\nsimilarity index 100%\n"
        "copy from x\ncopy to scripts/a b.py\n"
    )
    assert [f.path for f in parse_diff(diff)] == ["scripts/new.py", "scripts/a b.py"]


def test_git_preserves_non_utf8_paths() -> None:
    """An undecodable byte in a git path cannot hide a protected directory."""
    diff = (
        'diff --git "a/scripts/\\377.py" "b/scripts/\\377.py"\n'
        '--- "a/scripts/\\377.py"\n+++ "b/scripts/\\377.py"\n'
    )
    (file,) = parse_diff(diff)
    assert file.path.encode(errors="surrogateescape") == b"scripts/\xff.py"
    assert dc.protected_hits([file.path], ["scripts/"]) == [file.path]


def test_old_and_new_headers_override_metadata() -> None:
    """Even with different prefixes for a rename, use the non-null header for each file."""
    diff = (
        "diff --git a/x b/y\n--- a/scripts/removed.py\n+++ /dev/null\n"
        "diff --git a/c b/d\n--- /dev/null\n+++ b/scripts/added.py\n"
    )
    assert [f.path for f in parse_diff(diff)] == ["scripts/removed.py", "scripts/added.py"]
