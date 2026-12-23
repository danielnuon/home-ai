---
id: mu5-skip-error-text
kind: fix
risk: R2
priority: 4
steps: 45
minutes: 35
data_class: public
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_mu5_error_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_mu5_error_text.py tests/aiplatform/test_factory_mutants_ops.py tests/aiplatform/test_factory_mutants_values.py tests/aiplatform/test_mutant_nested_arithmetic.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_mu5_error_text.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_mu5_error_text.py
---
# Stop mutating the message text of raised errors

## Goal
`mutants` in scripts/local-coder/mutate.py blanks the text of error messages. Tests rightly check
the exception type, not its wording, so these mutants survive and good code scores below the 0.80
floor. The docstring of `mutants` already describes the new rule; make the code follow it.

## Read only these
- `sed -n 219,275p scripts/local-coder/mutate.py` (`mutants`)
- `sed -n 306,325p scripts/local-coder/mutate.py` (`_docstrings`, the pattern to copy)
- `sed -n 1,30p tests/aiplatform/test_factory_mutants_values.py` (how to load the module)

## Do
1. Add a private function `_error_text(tree: ast.Module) -> set[ast.AST]` after `_docstrings`. For
   each `ast.Raise` whose `exc` is an `ast.Call`, look at each node in `exc.args` only:
   - an `ast.Constant` whose value is a `str`: add it;
   - an `ast.JoinedStr`: add each `ast.Constant` directly in its `values`.
   Nothing deeper: do not use `ast.walk` on the arguments.
2. In `mutants`, leave out nodes in that set, the same way nodes in `docs` are left out.
3. Create tests/aiplatform/test_mu5_error_text.py with the cases below. Compare a list of
   `(kind, before, after)` from `mutants("a.py", source, lines)`.

## Edge cases (catalog files in docs/quality/edge-cases/ do not apply: the input is parsed source)
- `raise ValueError("bad")` gives [].
- `raise ValueError(f"bad {x}: {y}")` gives [].
- `raise ValueError("a", "b")` gives [].
- `raise ValueError("")` gives [].
- `raise ValueError(3)` still gives `("const", "3", "4")`.
- `raise ValueError(True)` still gives `("const", "True", "False")`.
- `raise ValueError(f(x, "key"))` still mutates `'key'`: it is not passed directly.
- `raise ValueError(f"bad {d['k']}")` still mutates `'k'`.
- `raise Bad(code="x")` still mutates `'x'`: only positional arguments are messages.
- `raise ValueError("bad") from other("cause")` still mutates `'cause'`.
- `x = ValueError("bad")` still mutates `'bad'`: it is not raised here.
- `if a == 1:` followed by an indented `raise ValueError("bad")`, both lines asked for: the
  compare and the `1` are still mutated, the message is not.

## Do not
Change any docstring, signature or constant in mutate.py: a pin in test_factory_contracts.py checks
them. Do not edit that file.

## Done when
Every check passes in /work.
