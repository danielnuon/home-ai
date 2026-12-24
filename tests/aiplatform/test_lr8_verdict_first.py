# FILE tests/aiplatform/test_lr8_verdict_first.py
"""Tests that a review job names every limit its answer must keep, and asks for it early."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import review_job  # noqa: E402
import task_queue  # noqa: E402
import verdict  # noqa: E402


def section(name: str) -> str:
    """One section of a review job, its lines joined by single spaces."""
    spec = review_job.review_spec("a-task", "ab12", "A title", "The spec body.", "all passed")
    return " ".join(spec.split(f"## {name}\n")[1].split("\n## ")[0].split())


def test_the_answer_comes_early() -> None:
    """The job names its budget and wants the answer file right after the diff."""
    text = section("Your job")
    assert f"{review_job.REVIEW_STEPS} steps and {review_job.REVIEW_MINUTES} minutes" in text
    assert f"write {review_job.VERDICT_PATH} as soon as you have read the whole diff" in text


def test_every_limit_of_the_parser_is_named() -> None:
    """A reviewer can only keep the limits it was told."""
    text = section("Answer format")
    assert "`line` is a number from 1 up" in text
    assert f"`why` has at most {verdict.MAX_WHY} characters" in text
    assert f"At most {verdict.MAX_FINDINGS} findings and {verdict.MAX_PROBES} probes" in text
    assert review_job._PARSE_CHECK in text
    assert f"`code` has at most {verdict.MAX_PROBE_CODE} characters" in text


def run_check(folder: Path, answer: str) -> subprocess.CompletedProcess[str]:
    """Run the job's second check on one answer, with the real parser beside it."""
    (folder / "review").mkdir()
    (folder / "review" / "verdict.md").write_text(answer)
    (folder / "scripts").mkdir()
    (folder / "scripts" / "local-coder").symlink_to(LOCAL_CODER)
    spec = review_job.review_spec("a-task", "ab12", "A title", "The spec body.", "all passed")
    checks = task_queue.parse_front(spec)["checks"]
    assert checks[0] == f"test -s {review_job.VERDICT_PATH}"
    assert len(checks) == 2
    command = [sys.executable, *shlex.split(checks[1])[1:]]
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)


def answer(line: int) -> str:
    """An answer with one finding on the given line."""
    finding = {"file": "a.py", "line": line, "severity": "blocking", "why": "It raises."}
    body = {"verdict": "changes", "findings": [finding], "probes": []}
    fence = "`" * 3
    return f"{fence}json\n{json.dumps(body)}\n{fence}\n"


def test_the_check_accepts_a_good_answer(tmp_path: Path) -> None:
    """An answer the queue can read passes the check."""
    assert run_check(tmp_path, answer(1)).returncode == 0


def test_the_check_names_the_fault(tmp_path: Path) -> None:
    """An answer the queue would lose fails the check, and the reviewer sees why."""
    done = run_check(tmp_path, answer(0))
    assert done.returncode != 0
    assert "line must be >= 1" in done.stderr
