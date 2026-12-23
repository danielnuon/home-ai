---
id: nd3-extras-client
kind: feature
risk: R2
priority: 8
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/personal/vault_extras.py
  - tests/aiplatform/test_nd3_vault_extras.py
checks:
  - python -m pytest -q tests/aiplatform/test_nd3_vault_extras.py
  - ruff check src/aiplatform/personal/vault_extras.py tests/aiplatform/test_nd3_vault_extras.py
  - ruff format --check src/aiplatform/personal/vault_extras.py tests/aiplatform/test_nd3_vault_extras.py
  - mypy --follow-imports=silent src/aiplatform/personal/vault_extras.py
  - pydoclint src/aiplatform/personal/vault_extras.py
---
# Daily brief: reminders and warranty dates from the vault

## Goal
Create the new file src/aiplatform/personal/vault_extras.py: the brief's side of the vault service's `brief.extras`. Another task connects it. The module docstring says that.

`@dataclass(frozen=True) class Extras` with `nudges: tuple[Item, ...] = ()` and `renewals: tuple[Item, ...] = ()` (`Item` from `aiplatform.personal.brief`). Constant `EXTRAS_DOWN = Item("The vault did not send its reminders and warranty dates", None, "vault-extras")` with a docstring.

1. `fetch(today: dt.date, socket: Path = DEFAULT_SOCKET) -> Extras | None`: `ipc.call(socket, {"op": "brief.extras", "today": today.isoformat()}, timeout=10.0)` (`from aiplatform import ipc`; `DEFAULT_SOCKET` from `aiplatform.aivault.client`). A nudge entry becomes `Item(title, when, f"{cls}/{rel}", area)`; a renewal becomes `Item(f"{title} warranty ends", when, f"{cls}/{rel}", area)`. An entry must be a dict with text `rel`, `title`, `area` and `when`, `when` a real ISO date, `cls` `public` or `internal`, and `rel` and `title` not empty. Return None on `OSError` or `ValueError`, when `ok` is not True, when either list is missing, or when any entry is bad: part of an answer is never used.
2. `add_nudges(brief: Brief, extras: Extras | None, owner: tuple[str, str]) -> Brief`: a new brief. When away (`brief.away`), return the brief unchanged. With None, add `EXTRAS_DOWN` at the end of the approvals, unless an approval with ref `"vault"` is already there. Otherwise add the nudges to `nudges` of the group whose `principal` is `owner[0]`, sorted by `when`, then title; without such a group, put `Group(owner[0], owner[1], nudges=...)` first. No nudges: unchanged. Use `dataclasses.replace`.
3. `with_renewals(review: WeeklyReview, extras: Extras | None) -> WeeklyReview`: with None, the review unchanged. Otherwise leave out the old renewals whose title ends with `" warranty ends"` (they come from the old table), keep the others (document dates), add the vault's, sort by `when`, then title.

## Tests
Create tests/aiplatform/test_nd3_vault_extras.py.
Patch `ipc.call` with a fake.
- `fetch` sends exactly that request and turns one nudge and one renewal into the two `Item`s; empty lists give `Extras()`.
- Parametrized answers that give None: `{"ok": False}`, a missing list, a list that is text, an entry without a title, `when` `"soon"`, `cls` `restricted`, one bad entry beside a good one; and `OSError` and `ValueError` from the call.
- `add_nudges`: into an existing Owner group (its agenda kept, order by `when`); as a new first group; unchanged when away, also with None; None adds one line, but not when the brief already has an approval with ref `vault`.
- `with_renewals`: an old warranty line goes, a document line stays, the vault's is in, in date order; None changes nothing.
- The brief and review passed in are equal to copies made before the call.

## Read only these
- `sed -n 27,94p src/aiplatform/personal/brief.py`
- `sed -n '/^class WeeklyReview/,/^def collect_weekly/p' src/aiplatform/personal/weekly.py`
- `grep -n "^def call" -A22 src/aiplatform/ipc.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
