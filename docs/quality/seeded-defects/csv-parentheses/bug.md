A regression in `src/aiplatform/personal/finance_csv.py` removed the validation that
ensures opening and closing parentheses in an amount string appear as a balanced pair.
For example, the string "(100" has an opening parenthesis without a matching closing
parenthesis, and "100)" has a closing parenthesis without an opening one. Both should
be rejected as invalid amounts, but after the regression the parser accepted them.
The test `tests/aiplatform/test_personal_finance_csv_b.py::test_unbalanced_parentheses_refused`
verifies that unbalanced parentheses are refused by raising `StatementError`.
