---
id: ob1c-json-edges
kind: feature
risk: R2
priority: 7
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob1c_json_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob1c_json_edges.py tests/aiplatform/test_ob1a_read_file.py tests/aiplatform/test_ob1b_checked_json.py tests/aiplatform/test_ob1_read_checked.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob1c_json_edges.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob1c_json_edges.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Outbox: only fixed words in the errors

## Goal
A number with thousands of digits makes Python raise its own error, which `_checked_json` lets through. Every error becomes one of our fixed words, the imports move to the top, and an unreachable line goes. The work below is finished and tested: apply it exactly and change nothing else. Never write outbox.py as a whole: its docstrings are pinned by a test.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/outbox.py",
        r"""from pathlib import Path
from typing import NoReturn
""",
        r"""import json
import os
import re
import stat
from pathlib import Path
from typing import NoReturn
""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""    import os
    import stat

    fd = os.open(""",
        r"""    fd = os.open(""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""def _no_repeats(""",
        r'''class _RepeatedKeyError(ValueError):
    """A JSON object names one key twice."""


def _no_repeats(''',
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""        ValueError: If a key appears more than once.
""",
        r"""        _RepeatedKeyError: If a key appears more than once.
""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""            raise ValueError("repeated key")
""",
        r"""            raise _RepeatedKeyError("repeated key")
""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""    import json
    import re as _re

    try:
""",
        r"""    try:
""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""    except (json.JSONDecodeError, RecursionError):
""",
        r"""    except _RepeatedKeyError:
        raise ValueError("repeated key") from None
    except (ValueError, RecursionError):  # Also Python's own limit on the digits of a number.
""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""not _re.fullmatch(""",
        r"""not re.fullmatch(""",
    ),
    (
        "scripts/local-coder/outbox.py",
        r"""    if kind == "cancelled.json":
        return _checked_json(text, frozenset(["version"]))
    raise ValueError("unknown kind")
""",
        r"""    return _checked_json(text, frozenset(["version"]))
""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_ob1c_json_edges.py with this text.
```python
"""The edges of the check of an approval (ob1c): only our own fixed words, and exact digests."""

import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import outbox  # noqa: E402

BOTH = frozenset({"version", "digest"})
DIGEST = "a" * 64


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ('{"version": ' + "1" * 5_000 + "}", "not valid JSON"),
        ("[" * 50_000, "not valid JSON"),
        ("{", "not valid JSON"),
        ('{"version": 1, "version": 1}', "repeated key"),
    ],
)
def test_only_fixed_words_come_out(text: str, words: str) -> None:
    """The error is a plain ValueError with our words and no trace of Python's own."""
    with pytest.raises(ValueError) as caught:
        outbox._checked_json(text, BOTH)
    assert type(caught.value) is ValueError
    assert str(caught.value) == words
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("digest", [f'"{DIGEST}\\n"', f'"{DIGEST}a"', "5"])
def test_other_digests_are_refused(digest: str) -> None:
    """A line break, a digit too many and a number are no digest."""
    with pytest.raises(ValueError, match=r"^wrong digest$"):
        outbox._checked_json(f'{{"version": 1, "digest": {digest}}}', BOTH)


def test_a_good_approval_is_written_again() -> None:
    """Spacing and order come from us, not from the file."""
    text = f'{{ "version" : 1,  "digest": "{DIGEST}" }}'
    assert outbox._checked_json(text, BOTH) == f'{{"digest":"{DIGEST}","version":1}}\n'
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
