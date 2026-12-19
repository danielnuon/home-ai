# Duplicate Ticker Bug

## Problem

The `parse_holdings_csv` function in `src/aiplatform/personal/finance_holdings.py`
was missing validation to reject duplicate ticker symbols in the CSV input.
Without this check, a CSV containing two rows with the same ticker (e.g., two
rows for AAPL) would silently create duplicate holdings instead of raising an
error.

## How the test catches it

The test `test_duplicate_ticker` in
`tests/aiplatform/test_personal_holdings_refusals.py::TestParseHoldingsCsvRefusals`
sends synthetic CSV data with two rows sharing the same ticker symbol. It
asserts that `parse_holdings_csv` raises a `StatementError` when it encounters
the duplicate, preventing the creation of duplicate positions.
