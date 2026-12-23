---
id: wp6a-parser-properties
kind: tests
risk: R0
priority: 7
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_wp6a_parser_properties.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp6a_parser_properties.py
  - ruff check tests/aiplatform/test_wp6a_parser_properties.py
  - ruff format --check tests/aiplatform/test_wp6a_parser_properties.py
---
# Property tests: the parsers of planner answers never crash

## Goal
scripts/local-coder/work_plan.py turns a model's answer into queue tasks. Create tests/aiplatform/test_wp6a_parser_properties.py with four Hypothesis tests, each with `@settings(max_examples=100, deadline=None)`. Start with a one-line module docstring and exactly these imports:
```python
import json
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import work_plan as wp
from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, plan
```
A helper `_returns_or_refuses(call)` runs `call()` and passes when it returns or raises `ValueError`; any other error comes out.

1. For any text `t`, each of these returns or refuses: `wp.read_object(t, ("version",))`, `wp.parse_requirements(t, lambda _: True)` and `wp.parse_plan(t, [], lambda _: True)`.
2. For any JSON value `v` and any key of `REQUIREMENTS` (`st.sampled_from(sorted(REQUIREMENTS))`): `wp.parse_requirements(json.dumps({**REQUIREMENTS, key: v}), lambda _: True)` returns or refuses. The same for `CODE` through `plan({**CODE, key: v})`. The JSON values are:
```python
VALUES = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=5,
)
```
3. For any list of up to 5 texts: when `wp.lines(value, "x", 0, 20)` returns, every line is printable (`str.isprintable`), not empty, at most 300 characters long, and starts with none of `#`, `---` and three backticks.
4. For any text as path, and for each of the made-up paths "src/a/b.py", "src/../b.py", "src/a b.py", "src/a/b.py\n" and "/src/a.py" as well (`st.text() | st.sampled_from([...])`): when `wp.check_path(p, "code")` returns, `p` starts with "src/", ends with ".py" and holds no "..", no space and no line break.

## How to work
- Write the file once, run the checks, then fix it with small `python3` replace scripts. Every docstring is one sentence on one line.
- `st.text()` alone is right for "any text". Do not build your own alphabets or filters.
- Do not read more of work_plan.py than is listed. If a test shows a real bug in it, leave the test failing, change no source file, and say so when you submit.

## Read only these
- `sed -n 1,50p tests/aiplatform/test_work_plan.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
