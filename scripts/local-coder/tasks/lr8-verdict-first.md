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
  - tests/aiplatform/test_lr8_verdict_first.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr8_verdict_first.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_factory_review_spec.py tests/aiplatform/test_factory_review_outcome.py tests/aiplatform/test_factory_rework_spec.py tests/aiplatform/test_review_job_markdown.py
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_lr8_verdict_first.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_lr8_verdict_first.py
  - mypy --follow-imports=silent scripts/local-coder/review_job.py
  - pydoclint scripts/local-coder/review_job.py
---
# Local reviewer: answer early, and know the limits

## Goal
In the first night, three reviews ran out of time or steps before writing their answer file, and two answers were lost because they broke a limit the job never named. In scripts/local-coder/review_job.py, `review_spec` must name the budget and the limits, and ask for the answer file early. Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/review_job.py")
text = path.read_text()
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
finding about a whole file or about something missing. `why` has at most 500
characters, so two or three sentences. At most 30 findings and
10 probes; `code` has at most 4000 characters.

## The spec
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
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

import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import review_job  # noqa: E402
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
    assert f"`code` has at most {verdict.MAX_PROBE_CODE} characters" in text
```

## Read only these
- `sed -n '/^def review_spec(/,/^def outcome(/p' scripts/local-coder/review_job.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
