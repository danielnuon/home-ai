"""Tests for review_diff: write_change and run.py integration."""

import ast
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))  # integrator imports its siblings by name

import review_diff  # noqa: E402
import review_job  # noqa: E402


def test_write_change_runs_git(tmp_path, monkeypatch):
    """write_change calls git diff with the expected arguments."""
    repo = tmp_path / "repo"
    repo.mkdir()

    fake = MagicMock(
        return_value=subprocess.CompletedProcess(
            args=[
                "git",
                "-C",
                str(repo),
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--no-color",
                f"--output={repo.resolve() / review_job.DIFF_PATH}",
                "b" * 40,
                "a" * 40,
            ],
            returncode=0,
            stdout=b"",
            stderr=b"",
        )
    )

    monkeypatch.setattr(review_diff.subprocess, "run", fake)
    review_diff.write_change(repo, "b" * 40, "a" * 40)

    # Verify the call was made exactly once with the right arguments
    fake.assert_called_once_with(
        [
            "git",
            "-C",
            str(repo),
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            f"--output={repo.resolve() / review_job.DIFF_PATH}",
            "b" * 40,
            "a" * 40,
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )


def test_write_change_invalid_base():
    """Invalid base raises ValueError and no command runs."""
    for base in ["main", "a" * 39, "A" * 40, "a" * 40 + "\n", ""]:
        with pytest.raises(ValueError, match="a review needs two full commit ids"):
            review_diff.write_change(Path("/tmp"), base, "a" * 40)


def test_write_change_invalid_sha():
    """Invalid sha raises ValueError and no command runs."""
    for sha in ["main", "a" * 39, "A" * 40, "a" * 40 + "\n", ""]:
        with pytest.raises(ValueError, match="a review needs two full commit ids"):
            review_diff.write_change(Path("/tmp"), "a" * 40, sha)


def test_write_change_called_process_error(monkeypatch):
    """CalledProcessError propagates."""
    err = subprocess.CalledProcessError(128, "git")
    monkeypatch.setattr(
        review_diff.subprocess,
        "run",
        lambda *a, **k: (_ for _ in ()).throw(err),
    )
    with pytest.raises(subprocess.CalledProcessError):
        review_diff.write_change(Path("/tmp"), "a" * 40, "b" * 40)


def test_run_py_write_change_call():
    """run.py calls write_change inside an if args.review_model block."""
    run_py = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "run.py"
    text = run_py.read_text()
    tree = ast.parse(text)

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            break
    else:
        raise AssertionError("main function not found")

    calls = [n for n in ast.walk(node) if isinstance(n, ast.Call)]
    wc_calls = [c for c in calls if isinstance(c.func, ast.Name) and c.func.id == "write_change"]
    assert len(wc_calls) == 1

    call = wc_calls[0]
    args_unparsed = [ast.unparse(a) for a in call.args]
    assert args_unparsed == ["repo", "args.review_base", "base_sha"]

    # Find the if statement that contains this call
    for parent in ast.walk(node):
        if isinstance(parent, ast.If) and ast.unparse(parent.test) == "args.review_model":
            # Check that write_change is the only statement in the if body
            body = parent.body
            assert len(body) == 1
            assert isinstance(body[0], ast.Expr)
            assert isinstance(body[0].value, ast.Call)
            assert body[0].value.func.id == "write_change"
            break
    else:
        raise AssertionError("if args.review_model block not found")

    # Verify the call is before make_agent
    ma_calls = [c for c in calls if isinstance(c.func, ast.Name) and c.func.id == "make_agent"]
    assert len(ma_calls) == 1
    assert call.lineno < ma_calls[0].lineno
