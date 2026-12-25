"""One month of Finance as a story (spec 20.9): the covers on the page and the figures on the cards.

The scheduler daemon works every figure out from the restricted store
(``aiplatform.personal.recap``). Amounts are whole cents, unlike the rest of Finance, because the
sheet behind a card lists payments to the cent. The page adds the words and works out no figure.
"""

from typing import Literal

from control_center.contract.base import ContractModel

RecapTitle = Literal["big", "regular", "quiet", "steady", "full"]


class RecapCover(ContractModel):
    """A month that has a recap; `title` is null while part of it is missing."""

    month: str
    title: RecapTitle | None


class FinanceRecaps(ContractModel):
    """The months with a recap, newest first."""

    recaps: list[RecapCover]


class RecapPayment(ContractModel):
    """One payment out. `place` is the payee without a statement's prefixes and numbers."""

    id: str
    day: int
    payee: str
    place: str
    category: str
    cents: int


class RecapCategory(ContractModel):
    """One category; `previous_*` are null when it can't be compared with the month before."""

    category: str
    cents: int
    previous_cents: int | None
    previous_rank: int | None
    housing: bool


class RecapPlace(ContractModel):
    """The most visited place. `weekday` counts from Monday (0); null without a favorite."""

    name: str
    visits: int
    cents: int
    weekday: int | None


class RecapQuietDays(ContractModel):
    """The days without a payment, and the longest run of them."""

    days: list[int]
    longest: int
    longest_ends: int | None


class RecapBudget(ContractModel):
    """What was planned for a category and what was spent."""

    category: str
    budget_cents: int
    cents: int


class RecapMonthEnd(ContractModel):
    """Net worth at the end of one month."""

    month: str
    cents: int


class FinanceRecap(ContractModel):
    """One month. A part that the statements can't back is null or empty, and its card is left out.

    `waiting` names the accounts whose statements may leave out part of the month; the totals are
    null while there are any. `moves` are payments between own accounts, which don't count.
    `biggest` is the id of the payment that the title "big" is about.
    """

    month: str
    days_in_month: int
    compared: bool
    waiting: list[str]
    money_in_cents: int | None
    money_out_cents: int | None
    payments: list[RecapPayment]
    moves: list[RecapPayment]
    categories: list[RecapCategory]
    place: RecapPlace | None
    quiet: RecapQuietDays | None
    budgets: list[RecapBudget]
    net_worth: list[RecapMonthEnd]
    net_worth_change_cents: int | None
    title: RecapTitle | None
    biggest: str | None
