"""Hypothesis property tests for render(close, principal_name) -> str."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.personal.figures import BudgetLine, Figure
from aiplatform.personal.monthly import MissingStatement, MonthlyClose, render
from aiplatform.personal.rent import RentStatement


def fig(cents: int, n: int = 1) -> Figure:
    """Build a Figure for testing."""
    sources = tuple(f"transactions:t{i}" for i in range(n)) if cents else ()
    return Figure(label="x", principal="me", cents=cents, formula="f", sources=sources)


def _fig_strategy() -> st.SearchStrategy[Figure]:
    """Strategy that always produces valid Figures."""
    return st.integers(min_value=-(10**9), max_value=10**9).flatmap(
        lambda cents: (
            st.just(fig(cents, 1))
            if cents
            else st.builds(fig, cents=st.just(cents), n=st.integers(min_value=0, max_value=5))
        )
    )


# Strategies
_category_name = st.text(min_size=1, max_size=20) | st.sampled_from(
    ["a|b", "|", "x\n|y", "Rent | Utilities"]
)
_budget_lines = st.lists(
    st.builds(
        BudgetLine,
        category=_category_name,
        budget_cents=st.integers(min_value=-(10**9), max_value=10**9),
        actual=_fig_strategy(),
        remaining_cents=st.integers(min_value=-(10**9), max_value=10**9),
    ),
    min_size=0,
    max_size=5,
)
_missing_statements = st.lists(
    st.builds(
        MissingStatement,
        account_id=st.text(min_size=1, max_size=20),
        institution=st.text(min_size=1, max_size=20),
        last4=st.text(min_size=4, max_size=4) | st.none(),
        last_imported=st.text(min_size=1, max_size=20) | st.none(),
    ),
    min_size=0,
    max_size=3,
)
_lease_ids = st.text(min_size=1, max_size=20)
_rent_statements = st.lists(
    st.builds(
        RentStatement,
        lease_id=_lease_ids,
        through=st.text(min_size=1, max_size=20),
        charged=_fig_strategy(),
        paid=_fig_strategy(),
        balance=_fig_strategy(),
    ),
    min_size=0,
    max_size=3,
)
_uncategorized = st.integers(min_value=0, max_value=100)
_principal_name = st.text(min_size=1, max_size=20)
_month = st.integers(min_value=2020, max_value=2030).flatmap(
    lambda y: st.integers(min_value=1, max_value=12).map(lambda m: f"{y:04d}-{m:02d}")
)


def _one_line(text: str) -> str:
    """Collapse runs of whitespace to a single space."""
    return " ".join(text.split())


@given(
    budget=_budget_lines,
    missing_statements=_missing_statements,
    rent=_rent_statements,
    uncategorized=_uncategorized,
    principal_name=_principal_name,
    month=_month,
)
@settings(max_examples=80, deadline=None)
def test_render_output_ends_with_one_newline_and_no_triple_newline(  # noqa: PLR0913,PLR0917
    budget: tuple[BudgetLine, ...],
    missing_statements: tuple[MissingStatement, ...],
    rent: tuple[RentStatement, ...],
    uncategorized: int,
    principal_name: str,
    month: str,
) -> None:
    """The output ends with exactly one newline and never contains triple newline."""
    close = MonthlyClose(
        principal="me",
        month=month,
        missing_statements=missing_statements,
        uncategorized=uncategorized,
        budget=budget,
        net_worth=fig(100, 2),
        rent=rent,
    )
    result = render(close, principal_name)
    assert result.endswith("\n"), "Output must end with exactly one newline"
    assert "\n\n\n" not in result, "Output must never contain triple newline"


@given(
    budget=_budget_lines,
    missing_statements=_missing_statements,
    rent=_rent_statements,
    uncategorized=_uncategorized,
    principal_name=_principal_name,
    month=_month,
)
@settings(max_examples=80, deadline=None)
def test_render_headings_order_and_first_line(  # noqa: PLR0913,PLR0917
    budget: tuple[BudgetLine, ...],
    missing_statements: tuple[MissingStatement, ...],
    rent: tuple[RentStatement, ...],
    uncategorized: int,
    principal_name: str,
    month: str,
) -> None:
    """The five ## headings appear once each in order, first line starts with # Monthly close, ."""
    close = MonthlyClose(
        principal="me",
        month=month,
        missing_statements=missing_statements,
        uncategorized=uncategorized,
        budget=budget,
        net_worth=fig(100, 2),
        rent=rent,
    )
    result = render(close, principal_name)
    lines = result.split("\n")
    assert lines[0].startswith("# Monthly close, "), (
        f"First line must start with '# Monthly close, ', got: {lines[0]}"
    )

    headings = [line for line in lines if line.startswith("## ")]
    expected = [
        "## Statements",
        "## Categorize",
        "## Budget",
        "## Net worth",
        "## Rent",
    ]
    assert headings == expected, f"Headings must be {expected}, got: {headings}"


@given(
    budget=_budget_lines,
    missing_statements=_missing_statements,
    rent=_rent_statements,
    uncategorized=_uncategorized,
    principal_name=_principal_name,
    month=_month,
)
@settings(max_examples=80, deadline=None)
def test_render_budget_table_structure(  # noqa: PLR0913, PLR0917, C901, PLR0912
    budget: tuple[BudgetLine, ...],
    missing_statements: tuple[MissingStatement, ...],
    rent: tuple[RentStatement, ...],
    uncategorized: int,
    principal_name: str,
    month: str,
) -> None:
    """With at least one budget line: table has len(budget) data rows, each with 5 unescaped |."""
    close = MonthlyClose(
        principal="me",
        month=month,
        missing_statements=missing_statements,
        uncategorized=uncategorized,
        budget=budget,
        net_worth=fig(100, 2),
        rent=rent,
    )
    result = render(close, principal_name)
    lines = result.split("\n")

    # Find the budget section
    budget_start = None
    for i, line in enumerate(lines):
        if line == "## Budget":
            budget_start = i
            break
    assert budget_start is not None

    # Find header and separator
    header_idx = None
    sep_idx = None
    for i in range(budget_start + 1, len(lines)):
        if lines[i] == "| Category | Budget | Actual | Left |":
            header_idx = i
        elif lines[i] == "| --- | --- | --- | --- |":
            sep_idx = i
            break

    # When budget is empty, there is no table
    if not budget:
        return

    assert header_idx is not None, "Budget header not found"
    assert sep_idx is not None, "Budget separator not found"

    # Count data rows after separator
    data_rows = []
    for i in range(sep_idx + 1, len(lines)):
        line = lines[i]
        if line.startswith("|"):
            data_rows.append(line)
        elif line == "":
            break
        else:
            break

    assert len(data_rows) == len(budget), f"Expected {len(budget)} data rows, got {len(data_rows)}"

    # Each row must have exactly 5 unescaped | characters
    for row in data_rows:
        unescaped_pipes = 0
        i = 0
        while i < len(row):
            if row[i] == "|" and (i == 0 or row[i - 1] != "\\"):
                unescaped_pipes += 1
            i += 1
        assert unescaped_pipes == 5, f"Row has {unescaped_pipes} unescaped pipes, expected 5: {row}"


@given(
    budget=_budget_lines,
    missing_statements=_missing_statements,
    rent=_rent_statements,
    uncategorized=_uncategorized,
    principal_name=_principal_name,
    month=_month,
)
@settings(max_examples=80, deadline=None)
def test_render_uncategorized_sentences(  # noqa: PLR0913,PLR0917
    budget: tuple[BudgetLine, ...],
    missing_statements: tuple[MissingStatement, ...],
    rent: tuple[RentStatement, ...],
    uncategorized: int,
    principal_name: str,
    month: str,
) -> None:
    """Uncategorized 0, 1 and n>1 give the three sentences from the docstring."""
    close = MonthlyClose(
        principal="me",
        month=month,
        missing_statements=missing_statements,
        uncategorized=uncategorized,
        budget=budget,
        net_worth=fig(100, 2),
        rent=rent,
    )
    result = render(close, principal_name)
    lines = result.split("\n")

    # Find the Categorize section
    cat_start = None
    for i, line in enumerate(lines):
        if line == "## Categorize":
            cat_start = i
            break
    assert cat_start is not None

    # The next non-empty line is the sentence
    sentence = None
    for i in range(cat_start + 1, len(lines)):
        if lines[i]:
            sentence = lines[i]
            break
    assert sentence is not None

    if uncategorized == 0:
        assert sentence == "Everything is categorized."
    elif uncategorized == 1:
        assert sentence == "1 transaction needs a category."
    else:
        assert sentence == f"{uncategorized} transactions need a category."


@given(
    budget=_budget_lines,
    missing_statements=_missing_statements,
    rent=_rent_statements,
    uncategorized=_uncategorized,
    principal_name=_principal_name,
    month=_month,
)
@settings(max_examples=80, deadline=None)
def test_render_no_category_heading_lines(  # noqa: PLR0913,PLR0917
    budget: tuple[BudgetLine, ...],
    missing_statements: tuple[MissingStatement, ...],
    rent: tuple[RentStatement, ...],
    uncategorized: int,
    principal_name: str,
    month: str,
) -> None:
    """No line starting with # other than the six headings."""
    close = MonthlyClose(
        principal="me",
        month=month,
        missing_statements=missing_statements,
        uncategorized=uncategorized,
        budget=budget,
        net_worth=fig(100, 2),
        rent=rent,
    )
    result = render(close, principal_name)
    lines = result.split("\n")

    expected_headings = {
        f"# Monthly close, {month}, {_one_line(principal_name)}",
        "## Statements",
        "## Categorize",
        "## Budget",
        "## Net worth",
        "## Rent",
    }

    for line in lines:
        if line.startswith("#"):
            assert line in expected_headings, f"Unexpected heading line: {line}"
