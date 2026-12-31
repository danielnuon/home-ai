---
id: df3i-budget-edge
kind: tests
risk: R2
priority: 2
steps: 25
minutes: 20
data_class: public
depends_on: [df3dt-context-budget]
allowed_paths:
  - tests/aiplatform/test_df3_context_budget.py
checks:
  - python -m pytest -q tests/aiplatform/test_df3_context_budget.py
  - grep -Fq _cap_for tests/aiplatform/test_df3_context_budget.py
  - ruff check tests/aiplatform/test_df3_context_budget.py
  - ruff format --check tests/aiplatform/test_df3_context_budget.py
---
# Make the budget test hold for every prompt length

## Goal
The test rounds its cap up to a multiple of five. The complete prompt then only misses the budget when its length happens to divide by three, so one more letter in the planner's prompt breaks two tests. Round the cap down instead: 60 % of `length * 5 // 3` is never more than `length`, and the budget needs strictly less. The script also tightens one assertion that could not fail, because `line in result` is true for any line of the map. It is R2 because it replaces that assertion with a stricter one. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_df3_context_budget.py")
text = path.read_text()
edits = [
    (
        "# cap must be divisible by 5 for the 60% boundary to be exact.\n"
        "CAP = (COMPLETE_LEN * 100 // 60 + 4) // 5 * 5\n",
        "\n"
        "def _cap_for(length: int) -> int:\n"
        '    """The largest cap whose 60 % is not above *length*, so a text that long just misses."""\n'
        "    return length * 5 // 3\n"
        "\n"
        "\n"
        "CAP = _cap_for(COMPLETE_LEN)\n",
    ),
    (
        "def test_plan_spec_with_all_sections_fits() -> None:\n",
        '@pytest.mark.parametrize("extra", range(5))\n'
        "def test_cap_is_the_edge_for_any_length(extra: int) -> None:\n"
        '    """A text of the chosen length misses the budget, and two letters fewer fit."""\n'
        "    length = COMPLETE_LEN + extra\n"
        '    assert not _fits_with_cap("x" * length, _cap_for(length))\n'
        '    assert _fits_with_cap("x" * (length - 2), _cap_for(length))\n'
        "\n"
        "\n"
        "def test_plan_spec_with_all_sections_fits() -> None:\n",
    ),
    (
        '            assert f"    {line}" in result or line in result\n',
        '            assert f"\\n    {line}\\n" in result\n',
    ),
]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n 52,80p tests/aiplatform/test_df3_context_budget.py`
- `sed -n 169,188p tests/aiplatform/test_df3_context_budget.py`

## Boundaries
Only the listed path. Change nothing else. No network, no new packages.

## Done when
All checks pass.
