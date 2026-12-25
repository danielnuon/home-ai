"""The Finance page from the scheduler daemon's figures (spec 7.2; decision 240).

The daemon answers in integer cents (``aiplatform.operations.finance_ops``). Brain's contract is
whole dollars, so every amount is rounded here, half away from zero, and nowhere else. A total
is rounded from its exact cents, not summed from rounded rows, so it can differ from the sum of
the rows shown by a dollar or so; the formula line says the rows are rounded.

Bills are not built on the installed Brain yet; that section is empty.
"""

import calendar
import datetime as dt
from typing import Any

from pydantic import ValidationError

from aiplatform.personal.finance_view import budget_figure_id
from control_center.backends.errors import ConflictError
from control_center.contract.base import ContractModel
from control_center.contract.common import Metric, Principal, StatusLabel
from control_center.contract.personal import BudgetLine, FinanceOverview, StatementImport
from control_center.contract.records import CashFlowMonth, FigureSources, SourceRow

_STATUS = {
    "current": StatusLabel(status="healthy", label="Current"),
    "due": StatusLabel(status="attention", label="Statement due"),
    "waiting": StatusLabel(status="in_progress", label="Waiting"),
}


def dollars(cents: int) -> int:
    """Whole dollars from cents, half away from zero: 150 is 2, -150 is -2, 149 is 1."""
    whole, rest = divmod(abs(cents), 100)
    rounded = whole + (1 if rest >= 50 else 0)
    return -rounded if cents < 0 else rounded


def money(cents: int) -> str:
    """``$1,234`` or ``-$1,234`` from cents."""
    value = dollars(cents)
    return f"-${-value:,}" if value < 0 else f"${value:,}"


def recap_answer[Answer: ContractModel](model: type[Answer], found: object) -> Answer:
    """The daemon's recap figures in Brain's shape.

    Args:
        model: The contract model.
        found: The daemon's answer.

    Returns:
        The model.

    Raises:
        ConflictError: The daemon is of another version than Brain. The message never repeats
            what it sent, which is private.
    """
    try:
        return model.model_validate(found)
    except ValidationError:
        msg = "The recap came back in a form this Brain doesn't know. Install the update."
        raise ConflictError(msg) from None


def _month_name(month: str, fmt: str) -> str:
    return dt.date(int(month[:4]), int(month[5:7]), 1).strftime(fmt)


def _account(institution: str, last4: str | None) -> str:
    return f"{institution} ••{last4}" if last4 else institution


def _import(state: dict[str, Any]) -> StatementImport:
    last = state.get("last_imported")
    meta = (
        f"Last import {str(last)[:10]} · {state.get('last_file')}"
        if last
        else "No statement imported yet"
    )
    return StatementImport(
        id=f"IM-{state['account_id']}",
        account=_account(str(state["institution"]), state.get("last4")),
        meta=meta,
        status=_STATUS.get(str(state["status"]), _STATUS["waiting"]),
    )


def overview(principal: Principal, view: dict[str, Any] | None, today: dt.date) -> FinanceOverview:
    """The contract's page from the daemon's ``FinanceView`` dict (None: nothing imported yet).

    Args:
        principal: Whose page.
        view: ``finance_ops.overview``'s ``view``.
        today: For the month and day when ``view`` is None.

    Returns:
        The page, in whole dollars.
    """
    if view is None:
        return FinanceOverview(
            principal=principal,
            month=today.strftime("%B"),
            days_elapsed=f"{today.day} of {calendar.monthrange(today.year, today.month)[1]} days",
            budget=[],
            net_worth=Metric(name="Net worth", value=money(0)),
            cash_flow=[],
            bills=[],
            imports=[],
        )
    return FinanceOverview(
        principal=principal,
        month=_month_name(view["month"], "%B"),
        days_elapsed=f"{view['day']} of {view['days_in_month']} days",
        budget=[
            BudgetLine(
                id=budget_figure_id(line["category"]),
                name=line["category"],
                spent=dollars(line["actual"]["cents"]),
                budget=dollars(line["budget_cents"]),
            )
            for line in view["budget"]
        ],
        net_worth=Metric(
            name="Net worth",
            value=money(view["net_worth"]["cents"]),
            spark=[float(dollars(c)) for c in view["net_worth_spark"]],
        ),
        cash_flow=[
            CashFlowMonth(
                id=f"cash-{flow['month']}",
                month=_month_name(flow["month"], "%b"),
                money_in=dollars(flow["money_in"]["cents"]),
                money_out=dollars(flow["money_out"]["cents"]),
            )
            for flow in view["cash_flow"]
        ],
        bills=[],
        imports=[_import(state) for state in view["imports"]],
    )


def figure(rows: dict[str, Any]) -> FigureSources:
    """The contract's sources sheet from the daemon's ``FigureRows`` dict.

    Args:
        rows: ``finance_ops.sources``'s ``figure``.

    Returns:
        The figure and its rows, in whole dollars.
    """
    return FigureSources(
        figure_id=rows["figure_id"],
        title=rows["title"],
        formula=f"{rows['formula']} (each row rounded to whole dollars)",
        total=dollars(rows["cents"]),
        rows=[
            SourceRow(
                id=row["id"],
                day=row["day"],
                text=row["text"],
                account=row["account"],
                amount=dollars(row["cents"]),
                category=row["category"],
            )
            for row in rows["rows"]
        ],
        categories=list(rows["categories"]),
    )
