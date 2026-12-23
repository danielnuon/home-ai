---
id: mu7t-error-text-edges
kind: tests
risk: R0
priority: 3
steps: 25
minutes: 20
data_class: public
depends_on: [mu6-skip-error-text]
allowed_paths:
  - tests/aiplatform/test_mu7_error_text_edges.py
checks:
  - python -m pytest -q tests/aiplatform/test_mu7_error_text_edges.py
  - ruff check tests/aiplatform/test_mu7_error_text_edges.py
  - ruff format --check tests/aiplatform/test_mu7_error_text_edges.py
---
# Test what still counts as code in a raise statement

## Goal
mu6 stopped mutating error messages. These tests keep it from hiding real code. Create tests/aiplatform/test_mu7_error_text_edges.py; change no other file. There is no git here.

## Read only these
- `cat tests/aiplatform/test_mu6_error_text.py` (short; copy its loader, with the module name `mutate_error_edges`, and its helper)

## Do
One parametrized test of `(source, expected)`, each source on line 1 with `lines={1}`:
- `raise ValueError("")` gives `[]`
- `raise ValueError(True)` gives `[("const", "True", "False")]`
- `raise ValueError(f(x, "key"))` gives `[("const", "'key'", "''")]`: the text is not passed directly
- `raise ValueError(f"bad {d['k']}")` gives `[("const", "'k'", "''")]`
- `raise Bad(code="x")` gives `[("const", "'x'", "''")]`: only positional arguments are messages
- `raise ValueError("bad") from other("cause")` gives `[("const", "'cause'", "''")]`

And one separate test: the two-line source `if a == 1:\n    raise ValueError("bad")\n` with `lines={1, 2}` gives `[("compare", "Eq", "NotEq"), ("const", "1", "2")]`.

## Done when
Every check passes in /work.
