"""Tests for local_review.verdict_text and local_review.read_review (lr2-read-review)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr


def patch(text: str, mode: str = "100644", path: str = "review/verdict.md") -> str:
    """Build a git patch that creates *path* with *text* as its content."""
    lines = text.splitlines()
    n = len(lines)
    hunk = f"@@ -0,0 +1,{n} @@"
    added = "\n".join(f"+{line}" for line in lines)
    if lines:
        added += "\n"
    return (
        f"diff --git a/{path} b/{path}\n"
        f"new file mode {mode}\n"
        f"index 0000000..1111111\n"
        f"--- /dev/null\n"
        f"+++ b/{path}\n"
        f"{hunk}\n"
        f"{added}"
    )


def _verdict_text(verdict: str, findings: list, probes: list) -> str:
    """Return a fenced JSON block with the given verdict data."""
    import json

    data = {"verdict": verdict, "findings": findings, "probes": probes}
    return f"```json\n{json.dumps(data)}\n```"


def _meta(**kw) -> dict:
    """Return a minimal meta dict, filling defaults."""
    return {
        "model": kw.get("model", "qwen3.6-27b"),
        "sha": kw.get("sha", "abcdef1"),
        "time": kw.get("time", "2025-01-01T00:00:00Z"),
        "minutes": kw.get("minutes", 5),
    }


# --- Approving verdict ---


def test_approving_verdict() -> None:
    """An approving verdict gives verdict 'approve', blocks False, findings [], error ''."""
    text = _verdict_text("approve", [], [])
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "approve"
    assert result["blocks"] is False
    assert result["findings"] == []
    assert result["error"] == ""


# --- Changes verdict with one blocking finding ---


def test_changes_verdict_one_blocking() -> None:
    """A 'changes' verdict with one blocking finding gives blocks True and that finding."""
    finding = {"file": "main.py", "line": 10, "severity": "blocking", "why": "bug"}
    text = _verdict_text("changes", [finding], [])
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "changes"
    assert result["blocks"] is True
    assert result["findings"] == [finding]
    assert result["error"] == ""


# --- Meta values copied ---


def test_meta_values_copied() -> None:
    """Meta values are copied; missing ones are None. Record has exactly 10 keys."""
    text = _verdict_text("approve", [], [])
    p = patch(text)
    result = lr.read_review(p, {"model": "x", "sha": "y"})
    assert result["model"] == "x"
    assert result["sha"] == "y"
    assert result["time"] is None
    assert result["minutes"] is None
    assert sorted(result.keys()) == [
        "blocks",
        "error",
        "findings",
        "minutes",
        "model",
        "probes",
        "sha",
        "time",
        "verdict",
        "version",
    ]


# --- Extra file before verdict is ignored ---


def test_extra_file_ignored() -> None:
    """An extra file before the verdict in the patch is ignored."""
    text = _verdict_text("approve", [], [])
    extra = patch("extra content", path="extra.txt")
    p = extra + "\n" + patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "approve"


# --- Parametrized error cases ---


@pytest.mark.parametrize(
    "patch_text,mode,path",
    [
        ("", "100644", "review/verdict.md"),  # empty patch
        ("some text", "120000", "review/verdict.md"),  # symlink mode
        ("some text", "160000", "review/verdict.md"),  # submodule mode
        ("not a verdict", "100644", "review/verdict.md"),  # not a verdict
        ("some text", "100644", "other/path.md"),  # only another path
    ],
)
def test_error_cases(patch_text: str, mode: str, path: str) -> None:
    """Parametrized error cases each give verdict 'none', blocks None, findings [], error."""
    if patch_text == "":
        p = ""
    elif path == "other/path.md":
        p = patch(patch_text, mode=mode, path=path)
    else:
        p = patch(patch_text, mode=mode, path=path)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["blocks"] is None
    assert result["findings"] == []
    assert result["error"] != ""


def test_same_file_twice() -> None:
    """The same file appearing twice in the patch raises an error."""
    text = _verdict_text("approve", [], [])
    p = patch(text) + "\n" + patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] != ""


def test_modifies_existing() -> None:
    """A patch that modifies an existing review/verdict.md gives an error."""
    p = (
        "diff --git a/review/verdict.md b/review/verdict.md\n"
        "new file mode 100644\n"
        "index 1111111..2222222 100644\n"
        "--- a/review/verdict.md\n"
        "+++ b/review/verdict.md\n"
        "@@ -1,0 +1,1 @@\n"
        "+old content\n"
    )
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] != ""


# --- One probe ---


def test_one_probe() -> None:
    """One probe in the verdict gives probes 1."""
    text = _verdict_text(
        "approve",
        [],
        [{"name": "test_check", "code": "def test_check(): pass"}],
    )
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["probes"] == 1


# --- Error longer than 200 chars is cut ---


def test_error_cut_to_200(monkeypatch: pytest.MonkeyPatch) -> None:
    """An error longer than 200 characters is cut to 200."""
    long_error = "x" * 500

    def raise_long(*args, **kwargs):
        raise ValueError(long_error)

    monkeypatch.setattr(lr.verdict, "parse_verdict", raise_long)
    text = _verdict_text("approve", [], [])
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["error"] == long_error[:200]
    assert len(result["error"]) == 200


# --- Exact error texts ---


def test_error_text_empty_patch() -> None:
    """Empty patch gives 'the review wrote no verdict file'."""
    result = lr.read_review("", _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_error_text_other_path() -> None:
    """Another path gives 'the review wrote no verdict file'."""
    p = patch("some text", path="other/path.md")
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_error_text_changed_file() -> None:
    """A changed (not new) file gives 'the review wrote no verdict file'."""
    p = (
        "diff --git a/review/verdict.md b/review/verdict.md\n"
        "index 1111111..2222222 100644\n"
        "--- a/review/verdict.md\n"
        "+++ b/review/verdict.md\n"
        "@@ -1,0 +1,1 @@\n"
        "+content\n"
    )
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_error_text_same_file_twice() -> None:
    """The same file twice gives 'the review wrote no verdict file'."""
    text = _verdict_text("approve", [], [])
    p = patch(text) + "\n" + patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_error_text_file_without_lines() -> None:
    """A file with no added lines gives 'the review wrote no verdict file'."""
    p = (
        "diff --git a/review/verdict.md b/review/verdict.md\n"
        "new file mode 100644\n"
        "index 0000000..1111111\n"
        "--- /dev/null\n"
        "+++ b/review/verdict.md\n"
        "@@ -0,0 +0,0 @@\n"
    )
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_error_text_symlink_mode() -> None:
    """Mode 120000 gives 'the verdict is not a plain file'."""
    p = patch("some text", mode="120000")
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the verdict is not a plain file"


def test_error_text_submodule_mode() -> None:
    """Mode 160000 gives 'the verdict is not a plain file'."""
    p = patch("some text", mode="160000")
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the verdict is not a plain file"


# --- Symlink followed by plain file (and reverse) ---


def test_symlink_then_plain() -> None:
    """A symlink verdict followed by a plain verdict gives the first error."""
    text = _verdict_text("approve", [], [])
    p = patch(text, mode="120000") + "\n" + patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


def test_plain_then_symlink() -> None:
    """A plain verdict followed by a symlink gives the first error."""
    text = _verdict_text("approve", [], [])
    p = patch(text) + "\n" + patch(text, mode="120000")
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the review wrote no verdict file"


# --- Deeply nested JSON ---


def test_deeply_nested_json() -> None:
    """A verdict with 50,000 '[' is no verdict; how Python refuses it depends on its version."""
    result = lr.read_review(patch("[" * 50_000), _meta())
    assert (result["verdict"], result["blocks"]) == ("none", None)
    assert result["error"]


def test_the_recursion_limit_has_its_own_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """A decoder that reaches the recursion limit gives a record, not an error."""

    def too_deep(_text: str) -> None:
        raise RecursionError

    monkeypatch.setattr(lr.verdict, "parse_verdict", too_deep)
    result = lr.read_review(patch(_verdict_text("approve", [], [])), _meta())
    assert (result["verdict"], result["blocks"]) == ("none", None)
    assert result["error"] == "the verdict is nested too deeply"


# --- Approval with blocking finding ---


def test_approval_with_blocking_finding() -> None:
    """An approval with a blocking finding gives verdict 'none', blocks None, findings [], error."""
    finding = {"file": "main.py", "line": 10, "severity": "blocking", "why": "bug"}
    text = _verdict_text("approve", [finding], [])
    p = patch(text)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["blocks"] is None
    assert result["findings"] == []
    assert result["error"] != ""


# --- Mode 100755 ---


def test_mode_100755() -> None:
    """Mode 100755 is read like 100644."""
    text = _verdict_text("approve", [], [])
    p = patch(text, mode="100755")
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "approve"
    assert result["blocks"] is False
    assert result["findings"] == []
    assert result["error"] == ""
