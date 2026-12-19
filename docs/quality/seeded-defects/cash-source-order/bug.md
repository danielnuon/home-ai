A regression in the cash flow figure builder caused a FigureError when money-in rows
had identifiers that sorted after money-out row identifiers. The function
`_cash_flow_row` in `src/aiplatform/personal/finance_view.py` wrapped the combined
sources list with `tuple(sorted(...))`, which raised an error when the in-row id
(e.g. "z1") sorted after the out-row id (e.g. "b2"). The fix removes the
`tuple(sorted(...))` wrapper so that sources are returned in their natural
insertion order, preserving the original money-in-then-money-out sequence.
The regression is reproduced by the test
`tests/aiplatform/test_personal_finance_view_d.py::test_cash_rows_when_money_in_ids_sort_after_money_out`.
