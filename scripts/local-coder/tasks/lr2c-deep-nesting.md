---
id: lr2c-deep-nesting
kind: tests
risk: R0
priority: 1
steps: 20
minutes: 15
data_class: public
depends_on: [lr4c-report-real-tasks]
allowed_paths:
  - tests/aiplatform/test_lr2_read_review.py
checks:
  - python -m pytest -q tests/aiplatform/test_lr2_read_review.py
  - sh -c "ruff check tests/aiplatform/test_lr2_read_review.py"
  - sh -c "ruff format --check tests/aiplatform/test_lr2_read_review.py"
---
# Local reviewer: a nesting test that depends on the Python version

## Goal
In tests/aiplatform/test_lr2_read_review.py, `test_deeply_nested_json` fails in CI. Python 3.14 decodes 50,000 nested brackets without reaching its recursion limit and calls the text invalid JSON, while 3.13 and older reach the limit. Both answers are right: there is no usable verdict. Check the real text for that only, and check the message for the limit with a decoder that always reaches it. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_lr2_read_review.py")
text = path.read_text()
old = '''def test_deeply_nested_json() -> None:
    """A verdict with 50,000 '[' gives 'the verdict is nested too deeply'."""
    nested = "[" * 50_000
    p = patch(nested)
    result = lr.read_review(p, _meta())
    assert result["verdict"] == "none"
    assert result["error"] == "the verdict is nested too deeply"
'''
new = '''def test_deeply_nested_json() -> None:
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
'''
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
No other file.
## Read only these
- `sed -n '/^# --- Deeply nested/,/^# --- Approval/p' tests/aiplatform/test_lr2_read_review.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
