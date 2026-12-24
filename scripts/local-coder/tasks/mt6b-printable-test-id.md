---
id: mt6b-printable-test-id
kind: fix
risk: R1
priority: 2
steps: 25
minutes: 20
data_class: public
depends_on: [mt6-failing-requirement]
allowed_paths:
  - src/aiplatform/jobs/finding_request.py
  - tests/aiplatform/test_mt6_failing_requirement.py
checks:
  - python -m pytest -q tests/aiplatform/test_mt6_failing_requirement.py
  - ruff check src/aiplatform/jobs/finding_request.py tests/aiplatform/test_mt6_failing_requirement.py
  - ruff format --check src/aiplatform/jobs/finding_request.py tests/aiplatform/test_mt6_failing_requirement.py
  - mypy --follow-imports=silent src/aiplatform/jobs/finding_request.py
  - pydoclint src/aiplatform/jobs/finding_request.py
---
# Maintenance request: refuse every hidden character in the test's name

## Goal
In src/aiplatform/jobs/finding_request.py, `requirement` accepts a tab, the control characters from U+0080 to U+009F and the line separator U+2028 in `failing_test`, although none may pass. A backtick also passes, and ends the code mark around the name early. Run this script:
```python
from pathlib import Path

path = Path("src/aiplatform/jobs/finding_request.py")
text = path.read_text()
old = """_CONTROL_RE = re.compile(r"[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f]")
"""
new = """"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """import json
import re
"""
new = """import json
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    if _CONTROL_RE.search(failing_test):
        raise ValueError("failing_test must not contain control characters")
"""
new = """    if not failing_test.isprintable():
        raise ValueError("failing_test must not contain control characters")
    if "`" in failing_test:
        raise ValueError("failing_test must not contain a backtick")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            ``failing_test`` is blank, multi-line, missing ``::``, has empty
            parts around ``::``, or contains control characters.
"""
new = """            ``failing_test`` is blank, multi-line, missing ``::``, has empty
            parts around ``::``, or contains control characters or a backtick.
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            has empty parts around ``::``, or contains control characters.
"""
new = """            has empty parts around ``::``, or contains control characters
            or a backtick.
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
Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_mt6_failing_requirement.py")
text = path.read_text()
old = """def test_missing_separator_raises() -> None:
"""
new = """@pytest.mark.parametrize("char", ["\\t", "\\x85", "\\x9b", "\\u2028", "\\u202e"])
def test_hidden_characters_raise(char: str) -> None:
    \"\"\"A tab, a C1 control, a line separator and a direction mark are refused.\"\"\"
    with pytest.raises(ValueError, match="control characters"):
        requirement(_make_finding(), f"tests/test_app.py::test_{char}leak")


def test_a_backtick_raises() -> None:
    \"\"\"A backtick would end the code mark in the Markdown early.\"\"\"
    with pytest.raises(ValueError, match="backtick"):
        requirement(_make_finding(), "tests/test_app.py::test_leak``")


def test_the_request_asks_for_a_failing_then_passing_test() -> None:
    \"\"\"The requirement is the last line, word for word.\"\"\"
    last = requirement(_make_finding(), "tests/test_app.py::test_leak").splitlines()[-1]
    assert last == (
        "Make the test ``tests/test_app.py::test_leak`` fail on the base "
        "and pass unchanged after the fix."
    )


def test_missing_separator_raises() -> None:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n '/^def _validate_failing_test/,$p' src/aiplatform/jobs/finding_request.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py. No network, no new packages, only made-up values.

## Done when
All checks pass.
