"""Tests for changed_lines and score in scripts/local-coder/mutate.py."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "mutate.py"
_SPEC = importlib.util.spec_from_file_location("mutate_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mut = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mut
_SPEC.loader.exec_module(mut)


class TestChangedLines:
    """Tests for the changed_lines function."""

    def test_new_file_three_added_lines(self):
        """A new file src/a.py with 3 added lines gives {"src/a.py": {1, 2, 3}}."""
        diff = (
            "diff --git a/src/a.py b/src/a.py\n"
            "new file mode 100644\n"
            "index 0000000..e69de29\n"
            "--- /dev/null\n"
            "+++ b/src/a.py\n"
            "@@ -0,0 +1,3 @@\n"
            "+line1\n"
            "+line2\n"
            "+line3\n"
        )
        result = mut.changed_lines(diff)
        assert result == {"src/a.py": {1, 2, 3}}

    def test_hunk_with_context_and_removed(self):
        """A hunk @@ -10,3 +10,4 @@ with context, +, context, -, context gives the right numbers."""
        diff = (
            "diff --git a/src/b.py b/src/b.py\n"
            "--- a/src/b.py\n"
            "+++ b/src/b.py\n"
            "@@ -10,3 +10,4 @@\n"
            " context1\n"
            "+added1\n"
            " context2\n"
            "-removed1\n"
            " context3\n"
        )
        result = mut.changed_lines(diff)
        # Line numbers: start at 10, context1=10, +added1=11, context2=12,
        # -removed1 doesn't advance, context3=12
        assert result == {"src/b.py": {11}}

    def test_two_hunks_in_one_file(self):
        """Two hunks in one file: numbering restarts at each header."""
        diff = (
            "diff --git a/src/c.py b/src/c.py\n"
            "--- a/src/c.py\n"
            "+++ b/src/c.py\n"
            "@@ -5,2 +5,3 @@\n"
            " context\n"
            "+added1\n"
            " context\n"
            "@@ -20,2 +21,3 @@\n"
            " context\n"
            "+added2\n"
            " context\n"
        )
        result = mut.changed_lines(diff)
        assert result == {"src/c.py": {6, 22}}

    def test_filtering_non_py_and_tests(self):
        """tests/test_a.py and README.md are left out; scripts/x.py is kept."""
        diff = (
            "diff --git a/tests/test_a.py b/tests/test_a.py\n"
            "--- a/tests/test_a.py\n"
            "+++ b/tests/test_a.py\n"
            "@@ -1,0 +1,1 @@\n"
            "+test_line\n"
            "diff --git a/README.md b/README.md\n"
            "--- a/README.md\n"
            "+++ b/README.md\n"
            "@@ -1,0 +1,1 @@\n"
            "+readme_line\n"
            "diff --git a/scripts/x.py b/scripts/x.py\n"
            "--- a/scripts/x.py\n"
            "+++ b/scripts/x.py\n"
            "@@ -1,0 +1,1 @@\n"
            "+script_line\n"
        )
        result = mut.changed_lines(diff)
        assert result == {"scripts/x.py": {1}}

    def test_deleted_file_left_out(self):
        """A deleted file (+++ /dev/null) is left out."""
        diff = (
            "diff --git a/src/deleted.py b/src/deleted.py\n"
            "--- a/src/deleted.py\n"
            "+++ /dev/null\n"
            "@@ -1,3 +0,0 @@\n"
            "-line1\n"
            "-line2\n"
            "-line3\n"
        )
        result = mut.changed_lines(diff)
        assert result == {}

    def test_no_newline_at_end_of_file(self):
        r"""\\ No newline at end of file doesn't shift numbers."""
        diff = (
            "diff --git a/src/d.py b/src/d.py\n"
            "--- a/src/d.py\n"
            "+++ b/src/d.py\n"
            "@@ -1,2 +1,3 @@\n"
            " context\n"
            "+added1\n"
            " context\n"
            "\\ No newline at end of file\n"
        )
        result = mut.changed_lines(diff)
        assert result == {"src/d.py": {2}}

    def test_only_removed_lines_left_out(self):
        """A file with only removed lines is left out."""
        diff = (
            "diff --git a/src/e.py b/src/e.py\n"
            "--- a/src/e.py\n"
            "+++ b/src/e.py\n"
            "@@ -1,3 +1,1 @@\n"
            "-line1\n"
            "-line2\n"
            " context\n"
        )
        result = mut.changed_lines(diff)
        assert result == {}

    def test_empty_diff(self):
        """An empty diff gives {}."""
        result = mut.changed_lines("")
        assert result == {}


class TestScore:
    """Tests for the score function."""

    def test_score_8_of_10(self):
        """score(8, 10) == 0.8."""
        assert mut.score(8, 10) == 0.8

    def test_score_2_of_3(self):
        """score(2, 3) == 0.667."""
        assert mut.score(2, 3) == 0.667

    def test_score_zero_total(self):
        """score(0, 0) == 1.0."""
        assert mut.score(0, 0) == 1.0

    def test_score_negative_killed(self):
        """score(-1, 3) raises ValueError."""
        try:
            mut.score(-1, 3)
        except ValueError:
            pass
        else:
            raise AssertionError("Should have raised ValueError")

    def test_score_negative_total(self):
        """score(1, -1) raises ValueError."""
        try:
            mut.score(1, -1)
        except ValueError:
            pass
        else:
            raise AssertionError("Should have raised ValueError")

    def test_score_killed_exceeds_total(self):
        """score(4, 3) raises ValueError."""
        try:
            mut.score(4, 3)
        except ValueError:
            pass
        else:
            raise AssertionError("Should have raised ValueError")


def test_text_before_first_diff_git_is_ignored():
    """A commit message above the first diff --git line is not read as a header."""
    diff = (
        "--- a/src/fake.py\n"
        "+++ b/src/fake.py\n"
        "@@ -0,0 +1,1 @@\n"
        "+x\n"
        "diff --git a/src/a.py b/src/a.py\n"
        "--- a/src/a.py\n"
        "+++ b/src/a.py\n"
        "@@ -1,1 +1,2 @@\n"
        " a\n"
        "+b\n"
    )
    assert mut.changed_lines(diff) == {"src/a.py": {2}}


def test_added_line_that_looks_like_a_header_is_counted():
    """An added line whose text starts with '++ ' is a line, not a new file header."""
    diff = (
        "diff --git a/src/a.py b/src/a.py\n"
        "--- a/src/a.py\n"
        "+++ b/src/a.py\n"
        "@@ -1,1 +1,3 @@\n"
        " a\n"
        "+++ b/other.py\n"
        "+c\n"
    )
    assert mut.changed_lines(diff) == {"src/a.py": {2, 3}}


def test_two_header_lookalikes_in_one_hunk_do_not_switch_the_target() -> None:
    """Removing '-- ' before an added '++ ' must not let code redirect the mutation gate."""
    diff = (
        "diff --git a/reader.py b/reader.py\n--- a/reader.py\n+++ b/reader.py\n"
        "@@ -1 +1,2 @@\n--- a/old.py\n+++ b/wrong.py\n+answer = 42\n"
    )
    assert mut.changed_lines(diff) == {"reader.py": {1, 2}}


def test_quoted_unicode_and_embedded_separator_are_one_git_line() -> None:
    """A quoted Git path and a Unicode line separator in a string keep their true line numbers."""
    diff = (
        'diff --git "a/\\303\\251.py" "b/\\303\\251.py"\n'
        '--- "a/\\303\\251.py"\n+++ "b/\\303\\251.py"\n'
        "@@ -1,0 +2,2 @@\n+text = 'a\u2028+b'\n+answer = 1\n"
    )
    assert mut.changed_lines(diff) == {"é.py": {2, 3}}


@pytest.mark.parametrize("path", ("../bad.py", "/a/b.py", "dir/../x.py", ".git/hooks/x.py"))
def test_outside_or_git_paths_refused(path: str) -> None:
    """An unsafe destination cannot be interpreted as an empty set of changes."""
    diff = f"diff --git a/x b/x\n--- a/x\n+++ b/{path}\n@@ -1 +1 @@\n+pass\n"
    with pytest.raises(ValueError, match="unsafe diff path"):
        mut.changed_lines(diff)


@pytest.mark.parametrize(
    "header",
    (
        "index 0000000..aaaaaaa\n+++ b/wrong.py\n",
        "--- a/removed.py\nxxxxb/wrong.py\n",
        "+++ b/wrong.py\n",
    ),
)
def test_incomplete_header_pair_never_names_a_target(header: str) -> None:
    """A hunk is eligible only after a complete old and new file header pair."""
    diff = "diff --git a/x b/x\n" + header + "@@ -0,0 +1 @@\n+answer = 1\n"
    assert mut.changed_lines(diff) == {}


@pytest.mark.parametrize("path", ("a/./b.py", "a//b.py", "a/.git/b.py", "a/../b.py"))
def test_noncanonical_paths_are_not_mutated(path: str) -> None:
    """Aliased locations cannot bypass path selection or write a second copy."""
    diff = f"diff --git a/x b/x\n--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+pass\n"
    with pytest.raises(ValueError, match="unsafe diff path"):
        mut.changed_lines(diff)


def test_quoted_byte_outside_utf8_round_trips() -> None:
    """Byte escapes preserve the actual file rather than a replacement character."""
    diff = (
        'diff --git "a/src/\\377.py" "b/src/\\377.py"\n'
        '--- /dev/null\n+++ "b/src/\\377.py"\n@@ -0,0 +1 @@\n+pass\n'
    )
    (path,) = mut.changed_lines(diff)
    assert path.encode(errors="surrogateescape") == b"src/\xff.py"
