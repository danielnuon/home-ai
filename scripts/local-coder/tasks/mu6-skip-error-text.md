---
id: mu6-skip-error-text
kind: fix
risk: R2
priority: 2
steps: 35
minutes: 30
data_class: public
replaces: [mu5-skip-error-text]
allowed_paths:
  - scripts/local-coder/mutate.py
  - tests/aiplatform/test_mu6_error_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_mu6_error_text.py tests/aiplatform/test_factory_mutants_ops.py tests/aiplatform/test_factory_mutants_values.py tests/aiplatform/test_mutant_nested_arithmetic.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/mutate.py tests/aiplatform/test_mu6_error_text.py
  - ruff format --check scripts/local-coder/mutate.py tests/aiplatform/test_mu6_error_text.py
---
# Stop mutating the message text of raised errors

## Goal
`mutants` in scripts/local-coder/mutate.py blanks the text of error messages. Tests rightly check the exception type, not its wording, so good code scores below the 0.80 floor. The docstring of `mutants` already describes the new rule; make the code follow it with three small edits. There is no git here. Never rewrite the whole file: edit it in place with a short Python or sed command, then look at the changed lines.

## Read only these
- `sed -n 249,268p scripts/local-coder/mutate.py`
- `sed -n 306,323p scripts/local-coder/mutate.py`
- `sed -n 1,20p tests/aiplatform/test_factory_mutants_values.py` (how to load the module)

## Do
1. In `mutants`, replace the line `docs = _docstrings(tree)` with `skip = _docstrings(tree) | _error_text(tree)`.
2. Six lines below, replace `node not in docs` with `node not in skip`.
3. Add this function between `_docstrings` and `_literal_edits`:
```python
def _error_text(tree: ast.Module) -> set[ast.AST]:
    """Find the message text passed directly to a raised call."""
    text: set[ast.AST] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
            continue
        for arg in node.exc.args:
            parts = arg.values if isinstance(arg, ast.JoinedStr) else [arg]
            text |= {p for p in parts if isinstance(p, ast.Constant) and isinstance(p.value, str)}
    return text
```
4. Create tests/aiplatform/test_mu6_error_text.py. Load the module as the file you read does, but name it `mutate_error_text`. Add a helper that returns `[(m.kind, m.before, m.after) for m in mut.mutants("a.py", source, lines)]`, and one parametrized test with these sources, each on line 1 with `lines={1}`:
   - `raise ValueError("bad")` gives `[]`
   - `raise ValueError(f"bad {x}: {y}")` gives `[]`
   - `raise ValueError("a", "b")` gives `[]`
   - `raise ValueError(3)` gives `[("const", "3", "4")]`
   - `x = ValueError("bad")` gives `[("const", "'bad'", "''")]`

## Do not
Change any docstring, signature or constant in mutate.py: tests/aiplatform/test_factory_contracts.py pins them. Do not edit that file.

## Done when
Every check passes in /work.
