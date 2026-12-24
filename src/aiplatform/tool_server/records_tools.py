"""``records.*`` and ``finance.import`` on the personal stores (23.5, 20.4, 20.9; decision 233).

Security-critical: this is the only way an agent reaches ``personal.db`` or
``personal-restricted.db``. The policy engine has already checked the tool against the profile,
the employee's list and the principal scope; these handlers add the store rules:

- **Store by domain.** ``domain`` must be a known domain (``restricted.DOMAINS``). A restricted
  one opens the restricted file, and only for an identity whose clearance is restricted; any other
  domain opens ``personal.db``. Restricted-only tables are never read from or written to the
  internal file.
- **Principal on every call.** ``principal`` is required and must be in the caller's scope. A
  record is visible only when it belongs to that principal, directly or through its account or
  lease, and to that domain. A record of another principal or domain answers exactly like a
  missing one, so a caller cannot learn that it exists.
- **Narrow writes.** Agents write cases, obligations, assets, contacts and documents, and in the
  restricted file units, leases, tenants and rent-ledger rows; of a transaction only its
  ``category``. The id, principal and domain of a record are set from the call, never from
  ``values``, and never change. Accounts, principals, rules and spaces are the Owner's (Brain).
- **Moved tables.** When the vault cutover marker exists, tables in ``cutover.MOVED_TABLES``
  are read-only: ``records.write`` refuses them with an error, and ``records.read`` adds a
  ``"moved"`` key to the answer.
- **History.** Every write goes through ``store.Records`` with the agent as actor, tier T1.
- **Imports.** ``finance.import`` reads one file inside the caller's workspace (at most
  ``MAX_IMPORT_BYTES``), parses it with code and imports it for an account of that principal in
  the finance domain. The result carries counts only, never rows.

``records.revert`` stays ``not_built``: ``Records.undo_last`` is store-wide, and an agent's undo
must not reach another principal's change. The Owner undoes from Brain.
"""

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aiplatform.isolation.paths import PathEscapeError, contain
from aiplatform.personal.finance_csv import CsvColumns, parse_csv
from aiplatform.personal.finance_import import ParsedStatement, import_statement
from aiplatform.personal.finance_ofx import parse_ofx
from aiplatform.personal.restricted import (
    DOMAINS,
    RESTRICTED_PATH,
    Caller,
    is_restricted,
    open_restricted,
    restricted_records,
)
from aiplatform.personal.schema import RESTRICTED_ONLY
from aiplatform.personal.store import (
    DEFAULT_PATH,
    Records,
    WrongStoreError,
    open_store,
    utc_now,
)
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.vault import cutover

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_ROWS = 200

DIRECT = frozenset({"cases", "obligations", "assets", "contacts", "documents", "accounts"})
"""Tables with their own ``principal`` and ``domain`` columns."""

VIA_ACCOUNT = frozenset({"transactions", "balances", "holdings"})
VIA_LEASE = frozenset({"tenants", "rent_ledger"})
RENTAL = frozenset({"units", "leases", "tenants", "rent_ledger"})
"""Rental tables: ``units`` and ``leases`` carry a principal; their domain is ``rental``."""

READABLE = DIRECT | VIA_ACCOUNT | RENTAL
WRITABLE = frozenset({"cases", "obligations", "assets", "contacts", "documents"}) | RENTAL
WRITABLE_COLUMNS_OVERRIDE = {"transactions": frozenset({"category"})}
FIXED = frozenset({"id", "principal", "domain"})
PARENT = {"leases": "unit_id", "tenants": "lease_id", "rent_ledger": "lease_id"}
REFS = {
    "asset_id": "assets",
    "document_id": "documents",
    "case_id": "cases",
    "contact_id": "contacts",
    "client_contact_id": "contacts",
    "transaction_id": "transactions",
    "unit_id": "units",
    "lease_id": "leases",
}
"""Columns that point at another record: the target must be visible to the same call, so no
record of one principal can point at another principal's (20.4 no mixing)."""


class RecordToolError(ValueError):
    """A records call was refused; the server returns the message as the error reason."""


_NOT_FOUND = "no such record in scope"


class RecordTools:
    """Handlers for ``records.read``, ``records.write``, ``records.history``, ``finance.import``."""

    def __init__(
        self,
        internal: Path = DEFAULT_PATH,
        restricted: Path = RESTRICTED_PATH,
        *,
        clock: Callable[[], str] = utc_now,
        marker: Path | None = None,
    ) -> None:
        """Serve the two stores at these paths."""
        self.internal = internal
        self.restricted = restricted
        self.clock = clock
        self.marker = marker if marker is not None else internal.parent / cutover.MARKER.name

    def handlers(self) -> dict[str, Callable[[Identity, dict[str, Any]], dict[str, Any]]]:
        """The tool name to handler map the tool server merges into its own."""
        return {
            "records.read": self.read,
            "records.write": self.write,
            "records.history": self.history,
            "finance.import": self.finance_import,
        }

    # --- store and scope -------------------------------------------------------------------

    def _open(self, who: Identity, args: dict[str, Any]) -> tuple[Records, str, str]:
        domain = args.get("domain")
        principal = args.get("principal")
        if domain not in DOMAINS:
            raise RecordToolError(f"domain must be one of {sorted(DOMAINS)}")
        assert isinstance(domain, str)
        if not isinstance(principal, str) or principal not in who.principals:
            raise RecordToolError("principal is required and must be in the caller's scope")
        if is_restricted(domain):
            if who.clearance < DataClass.RESTRICTED:
                raise RecordToolError(f"{domain} is restricted; the caller's clearance is not")
            try:
                conn = open_restricted(Caller(who.agent, restricted_scope=True), self.restricted)
            except WrongStoreError as exc:
                raise RecordToolError(str(exc)) from exc
            return restricted_records(conn, clock=self.clock), domain, principal
        try:
            return Records(open_store(self.internal), clock=self.clock), domain, principal
        except WrongStoreError as exc:
            raise RecordToolError(str(exc)) from exc

    @staticmethod
    def _table(args: dict[str, Any], domain: str, allowed: frozenset[str]) -> str:
        table = args.get("table")
        if not isinstance(table, str) or table not in allowed:
            raise RecordToolError(f"table must be one of {sorted(allowed)}")
        if table in RESTRICTED_ONLY and not is_restricted(domain):
            raise RecordToolError(f"{table} lives only in restricted domains")
        if table in RENTAL and domain != "rental":
            raise RecordToolError(f"{table} belongs to the rental domain")
        return table

    @staticmethod
    def _owner_of(rec: Records, table: str, row: dict[str, Any]) -> tuple[str | None, str | None]:
        """The (principal, domain) a row belongs to, following its account or lease."""
        conn = rec.conn
        if table in DIRECT or table == "units":
            return row.get("principal"), row.get("domain")
        if table == "leases":
            return row.get("principal"), "rental"
        if table in VIA_ACCOUNT:
            acct = conn.execute(
                "SELECT principal, domain FROM accounts WHERE id = ?", (row.get("account_id"),)
            ).fetchone()
            return (acct[0], acct[1]) if acct else (None, None)
        lease = conn.execute(
            "SELECT principal FROM leases WHERE id = ?", (row.get("lease_id"),)
        ).fetchone()
        return (lease[0] if lease else None), "rental"

    def _visible(self, rec: Records, table: str, row: dict[str, Any] | None, domain: str,
                 principal: str) -> bool:  # fmt: skip
        if row is None:
            return False
        return self._owner_of(rec, table, row) == (principal, domain)

    def _check_moved_for_write(self, domain: str, table: str) -> None:
        """Raise RecordToolError when the table has moved to the vault.

        Raises RecordToolError with the table name when the table has moved,
        or with a generic message when the marker check itself fails.
        """
        if not is_restricted(domain) and table in cutover.MOVED_TABLES:
            try:
                if cutover.moved(self.marker):
                    raise RecordToolError(f"{table} moved to the vault; ask for a note instead")
            except OSError as exc:
                raise RecordToolError("can't tell whether this table has moved") from exc

    def _get_moved_info(self, domain: str, table: str) -> str | None:
        """Return moved info when the table has moved to the vault, else None.

        Returns None when the domain is restricted, the table is not in
        MOVED_TABLES, or the marker check itself fails.
        """
        if not is_restricted(domain) and table in cutover.MOVED_TABLES:
            try:
                if cutover.moved(self.marker):
                    return "this table moved to the vault; these rows are a frozen copy"
            except OSError:
                pass
        return None

    # --- handlers --------------------------------------------------------------------------

    def read(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """One record by ``id``, or up to ``limit`` (at most 200) of the principal's records.

        Args:
            who: The caller.
            args: ``domain``, ``principal``, ``table``, optional ``id`` and ``limit``.

        Returns:
            ``{"record": {...}}`` or ``{"records": [...]}``.

        Raises:
            RecordToolError: Out of scope, or no such record.
        """
        rec, domain, principal = self._open(who, args)
        try:
            table = self._table(args, domain, READABLE)
            moved_info = self._get_moved_info(domain, table)
            if "id" in args:
                row = rec.get(table, str(args["id"]))
                if not self._visible(rec, table, row, domain, principal):
                    raise RecordToolError(_NOT_FOUND)
                result: dict[str, Any] = {"record": row}
                if moved_info is not None:
                    result["moved"] = moved_info
                return result
            limit = min(int(args.get("limit", 50)), MAX_ROWS)
            rows = [dict(r) for r in rec.conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]
            mine = [r for r in rows if self._visible(rec, table, r, domain, principal)]
            result = {"records": mine[: max(limit, 0)]}
            if moved_info is not None:
                result["moved"] = moved_info
            return result
        finally:
            rec.conn.close()

    def write(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """Insert (no ``id``) or update (``id``) one record with history.

        Args:
            who: The caller.
            args: ``domain``, ``principal``, ``table``, ``values``, optional ``id``.

        Returns:
            ``{"id": ...}``.

        Raises:
            RecordToolError: Out of scope, a fixed or unknown column, or no such record.
        """
        rec, domain, principal = self._open(who, args)
        try:
            update_only = WRITABLE_COLUMNS_OVERRIDE.keys()
            table = self._table(args, domain, WRITABLE | frozenset(update_only))
            self._check_moved_for_write(domain, table)
            values = args.get("values")
            if not isinstance(values, dict) or not values:
                raise RecordToolError("values must be a non-empty object")
            allowed = WRITABLE_COLUMNS_OVERRIDE.get(table, frozenset(rec.columns(table)) - FIXED)
            bad = set(values) - allowed
            if bad:
                raise RecordToolError(f"columns not writable here: {sorted(bad)}")
            self._check_refs(rec, values, domain, principal)
            if "id" in args:
                row = rec.get(table, str(args["id"]))
                if not self._visible(rec, table, row, domain, principal):
                    raise RecordToolError(_NOT_FOUND)
                if table in PARENT and PARENT[table] in values:
                    raise RecordToolError(f"{PARENT[table]} cannot change")
                rec.update(table, str(args["id"]), values, actor=who.agent)
                return {"id": str(args["id"])}
            if table in WRITABLE_COLUMNS_OVERRIDE:
                raise RecordToolError(f"{table} rows are created by imports only")
            return {"id": self._insert(rec, table, dict(values), domain, principal, who.agent)}
        finally:
            rec.conn.close()

    def _insert(self, rec: Records, table: str, values: dict[str, Any], domain: str,  # noqa: PLR0913, PLR0917 -- one insert's scope
                principal: str, actor: str) -> str:  # fmt: skip
        columns = rec.columns(table)
        if "principal" in columns:
            values["principal"] = principal
        if "domain" in columns:
            values["domain"] = domain
        parent = PARENT.get(table)
        if parent is not None and not values.get(parent):
            raise RecordToolError(f"{parent} is required")
        return rec.insert(table, values, actor=actor)

    def _check_refs(self, rec: Records, values: dict[str, Any], domain: str,
                    principal: str) -> None:  # fmt: skip
        for column, target in REFS.items():
            ref = values.get(column)
            if ref is None:
                continue
            if target in RESTRICTED_ONLY and not is_restricted(domain):
                raise RecordToolError(f"{column} cannot point at {target} here")
            row = rec.get(target, str(ref))
            if row is None:
                raise RecordToolError(f"{column} is not a record in scope")
            owner, owner_domain = self._owner_of(rec, target, row)
            # A rent payment lives on a finance account; the link must still stay with one
            # principal. Every other reference stays inside the call's domain too.
            same_domain = owner_domain == domain or target == "transactions"
            if owner != principal or not same_domain:
                raise RecordToolError(f"{column} is not a record in scope")

    def history(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """The history rows of one record the caller may see.

        Args:
            who: The caller.
            args: ``domain``, ``principal``, ``table``, ``id``.

        Returns:
            ``{"history": [...]}``, oldest first.

        Raises:
            RecordToolError: Out of scope, or no such record.
        """
        rec, domain, principal = self._open(who, args)
        try:
            table = self._table(args, domain, READABLE)
            rows = rec.history(table, str(args.get("id", "")))
            states = [r["after"] or r["before"] for r in rows]
            if not rows or not all(self._visible(rec, table, s, domain, principal) for s in states):
                raise RecordToolError(_NOT_FOUND)
            return {"history": rows}
        finally:
            rec.conn.close()

    def finance_import(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """Parse a statement file in the workspace and import it for one account.

        Args:
            who: The caller.
            args: ``domain`` (``finance``), ``principal``, ``account_id``, ``path`` (inside the
                workspace), ``format`` (``csv``, ``ofx`` or ``qfx``) and, for CSV, ``columns``
                (``date``, ``payee`` and ``amount`` or ``debit``/``credit``, optional
                ``date_format``).

        Returns:
            The batch id and counts.

        Raises:
            RecordToolError: Out of scope, a bad path or size, or an account not in scope.
        """
        if args.get("domain") != "finance":
            raise RecordToolError("finance.import is for the finance domain")
        data, name = self._read_file(who, args)
        fmt = str(args.get("format", ""))
        statement = self._parse(data, fmt, args.get("columns"))
        rec, domain, principal = self._open(who, args)
        try:
            account = rec.get("accounts", str(args.get("account_id", "")))
            if not self._visible(rec, "accounts", account, domain, principal):
                raise RecordToolError("account is not in scope")
            result = import_statement(
                rec, str(args["account_id"]), statement, source_file=name,
                source_sha256=hashlib.sha256(data).hexdigest(), fmt=fmt, actor=who.agent,
                imported=self.clock(),
            )  # fmt: skip
        finally:
            rec.conn.close()
        return {
            "batch_id": result.batch_id,
            "rows_read": result.rows_read,
            "rows_added": result.rows_added,
            "rows_duplicate": result.rows_duplicate,
        }

    @staticmethod
    def _read_file(who: Identity, args: dict[str, Any]) -> tuple[bytes, str]:
        try:
            path = contain(Path(who.workspace), str(args.get("path", "")))
        except (PathEscapeError, FileNotFoundError) as exc:
            raise RecordToolError(f"path refused: {exc}") from exc
        if not path.is_file():
            raise RecordToolError("path is not a file")
        if path.stat().st_size > MAX_IMPORT_BYTES:
            raise RecordToolError(f"statement over {MAX_IMPORT_BYTES} bytes")
        return path.read_bytes(), path.name

    @staticmethod
    def _parse(data: bytes, fmt: str, columns: object) -> ParsedStatement:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        if fmt in ("ofx", "qfx"):
            return parse_ofx(text)
        if fmt != "csv":
            raise RecordToolError("format must be csv, ofx or qfx")
        if not isinstance(columns, dict):
            raise RecordToolError("csv imports need a columns mapping")
        allowed = {"date", "payee", "amount", "debit", "credit", "date_format"}
        if set(columns) - allowed or not all(isinstance(v, str) for v in columns.values()):
            raise RecordToolError(f"columns keys must be among {sorted(allowed)}")
        try:
            return parse_csv(text, CsvColumns(**columns))
        except TypeError as exc:
            raise RecordToolError("columns need date and payee") from exc
