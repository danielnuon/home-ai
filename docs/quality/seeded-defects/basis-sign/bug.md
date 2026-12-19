# Defect: Missing negative cost basis validation

## Description

The `parse_holdings_csv` function in `src/aiplatform/personal/finance_holdings.py`
was missing a validation check for negative cost basis values. When a CSV row
contained a negative cost basis (e.g., `-$100.00`), the function would silently
accept it and create a `ParsedHolding` with a negative cost, which is semantically
invalid for financial holdings data.

## How the test catches it

The test `test_negative_cost_basis` in `tests/aiplatform/test_personal_holdings_refusals.py`
provides a synthetic CSV with a negative cost basis:

```
Symbol,Quantity,Cost Basis
AAPL,10,-$100.00
```

It asserts that `parse_holdings_csv` raises a `StatementError` containing
"line 2" and "negative cost basis". Without the validation guard
(`if cost is not None and cost < 0: raise StatementError(...)`), the function
would return a holding with a negative cost instead of refusing the input.
