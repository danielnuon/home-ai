---
id: lr8-verdict-first
kind: feature
risk: R2
priority: 3
steps: 25
minutes: 20
data_class: public
gates: [done:lr7-plan-reviews]
allowed_paths:
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_factory_contracts.py
  - tests/aiplatform/test_factory_review_spec.py
  - tests/aiplatform/test_lr8_verdict_first.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr8_verdict_first.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_factory_review_spec.py tests/aiplatform/test_factory_review_outcome.py tests/aiplatform/test_factory_rework_spec.py tests/aiplatform/test_review_job_markdown.py
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_lr8_verdict_first.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_lr8_verdict_first.py
  - mypy --follow-imports=silent scripts/local-coder/review_job.py
---
# Local reviewer: answer early, and know the limits

## Goal
In the first night, three reviews ran out of time or steps before writing their answer file, and two answers were lost because they broke a limit the job never named. In scripts/local-coder/review_job.py, `review_spec` must name the budget and the limits, and ask for the answer file early. It also gets a second check that reads the answer with the real parser, so the reviewer sees a fault while it can still correct it. This changes one pinned docstring on purpose; the script updates its pin and the two tests that list the checks. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/review_job.py")
text = path.read_text()
old = """REVIEW_MINUTES = 30
"""
new = """REVIEW_MINUTES = 30
_PARSE_CHECK = (
    "python -c \\"import sys, pathlib; sys.path.insert(0, 'scripts/local-coder'); import verdict; "
    f"verdict.parse_verdict(pathlib.Path('{VERDICT_PATH}').read_text())\\""
)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """the one item ``  - review/verdict.md``, and ``checks:`` with the one item
    ``  - test -s review/verdict.md``. Then the body:"""
new = """the one item ``  - review/verdict.md``, and ``checks:`` with two items, ``  - test -s
    review/verdict.md`` and a run of ``verdict.parse_verdict`` on that file. Then the body:"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """  - test -s {VERDICT_PATH}
---
"""
new = """  - test -s {VERDICT_PATH}
  - {_PARSE_CHECK}
---
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """forbids. Write probe tests for edge cases the tests leave out.

## Answer format
"""
new = """forbids. Write probe tests for edge cases the tests leave out.

You have {REVIEW_STEPS} steps and {REVIEW_MINUTES} minutes, and a review without its answer file
is lost. So write {VERDICT_PATH} as soon as you have read the whole diff, with what you know by
then. Replace it when you learn more, and submit once your open questions are answered. Do not
follow one question for more than five steps.

## Answer format
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """`test_`, `code` with one test function and its imports). "approve" may carry only minor
findings.

## The spec
"""
new = """`test_`, `code` with one test function and its imports). "approve" may carry only minor
findings.

Limits; an answer that breaks one is lost too: `line` is a number from 1 up, so use 1 for a
finding about a whole file or about something missing. `why` has at most 500 characters, so two
or three sentences. At most 30 findings and 10 probes; `code` has at most 4000 characters.
This command reads the answer the way the queue does and names the first fault. Run it each time
you write the file:

    {_PARSE_CHECK}

## The spec
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_factory_contracts.py")
text = path.read_text()
old = """    "review_job": "d28e14ad52220237",
"""
new = """    "review_job": "3ab6f2d93fe209fe",
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_factory_review_spec.py")
text = path.read_text()
old = 'assert parsed["checks"] == ["test -s review/verdict.md"]'
new = 'assert parsed["checks"][0] == "test -s review/verdict.md"\n        assert len(parsed["checks"]) == 2'
assert text.count(old) == 2
path.write_text(text.replace(old, new))
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_lr8_verdict_first.py with exactly this, without the first line, which only names the file:
```python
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
```

## Read only these
- `sed -n '/^def review_spec(/,/^def outcome(/p' scripts/local-coder/review_job.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Change the two existing test files only as the script does, and no other pinned docstring, signature or constant. No network, no new packages, only made-up values.

## Done when
All checks pass.
