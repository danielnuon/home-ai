"""Statement imports from Brain, written as the restricted store's owner (decision 255).

The scheduler daemon runs as root, but ``personal-restricted.db`` and its WAL files belong to
``aitools`` (the tool server). A root write would leave root-owned ``-wal``/``-shm`` files the
tool server could not open. So the daemon spends the Owner's passkey proof, then runs this module
as a child process as the store's owner: `run_as_store_owner` starts it with a fixed argv,
``-I``, no shell and a minimal environment; the request goes in on stdin as one JSON object and
one JSON object comes back on stdout.

The child (`main`, through `import_for_page`) opens the store as an Owner command (creating and
migrating it when missing), makes the page's principal if the store lacks it, resolves or creates
the account, parses the file with code and imports it in one transaction. The answer carries
counts only, never rows.
"""

import base64
import binascii
import datetime as dt
import hashlib
import json
import os
import pwd
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from aiplatform.personal.finance_csv import detect_columns, parse_csv
from aiplatform.personal.finance_import import ParsedStatement, StatementError, import_statement
from aiplatform.personal.finance_ofx import parse_ofx
from aiplatform.personal.restricted import (
    RESTRICTED_PATH,
    Caller,
    RestrictedAccessError,
    open_restricted,
    restricted_records,
)
from aiplatform.personal.store import RecordError, Records, WrongStoreError

STORE_OWNER = "aitools"
"""The tool server's account, which owns the restricted store."""

MAX_STATEMENT_BYTES = 2 * 1024 * 1024
"""The largest statement Brain imports; a year of a bank's CSV is about 200 KB."""

CHILD_SECONDS = 60
"""How long the child may run."""

FILENAME = re.compile(r"[A-Za-z0-9 ._()-]{1,100}")
FORMATS = {".csv": "csv", ".ofx": "ofx", ".qfx": "qfx"}
ACCOUNT_TYPES = frozenset({"checking", "savings", "credit", "brokerage", "loan"})
INSTITUTION = re.compile(r"[^\x00-\x1f\x7f]{1,60}")
LAST4 = re.compile(r"[0-9]{4}")

_PRINCIPALS = {
    "owner": ("owner", "Me", "self"),
    "mom": ("mom", "Mom", "parent"),
    "dad": ("dad", "Dad", "parent"),
}
"""Brain's principal -> the store row made when the store has none: id, display name, relation."""


class ImportRefusedError(Exception):
    """The import is refused; the message is in words for the Finance page."""


def statement_format(filename: str) -> str:
    """``csv``, ``ofx`` or ``qfx`` for a statement's file name, which is a label only.

    Args:
        filename: The name the browser sent.

    Returns:
        The format from the extension.

    Raises:
        ImportRefusedError: Not 1-100 safe characters, or not a CSV, OFX or QFX file.
    """
    if not FILENAME.fullmatch(filename) or filename.strip(" .") != filename.strip():
        raise ImportRefusedError("Rename the file to letters, digits, spaces, dots or dashes.")
    fmt = FORMATS.get(Path(filename).suffix.lower())
    if fmt is None:
        raise ImportRefusedError("Brain reads CSV, OFX or QFX exports. Export one from your bank.")
    return fmt


def new_account_values(raw: object) -> dict[str, Any]:
    """The checked columns of an account the Owner adds with a statement.

    Args:
        raw: ``{"institution", "type", "last4"}`` from the request.

    Returns:
        ``institution`` (stripped), ``type`` and ``last4`` (None when empty).

    Raises:
        ImportRefusedError: A field is missing or out of range.
    """
    if not isinstance(raw, dict):
        raise ImportRefusedError("Name the bank and the account type.")
    institution = str(raw.get("institution", "")).strip()
    kind = str(raw.get("type", ""))
    last4 = str(raw.get("last4") or "").strip()
    if not INSTITUTION.fullmatch(institution):
        raise ImportRefusedError("Name the bank in 1 to 60 characters.")
    if kind not in ACCOUNT_TYPES:
        raise ImportRefusedError("Pick checking, savings, credit, brokerage or loan.")
    if last4 and not LAST4.fullmatch(last4):
        raise ImportRefusedError("The last four digits are four digits, or leave them empty.")
    return {"institution": institution, "type": kind, "last4": last4 or None}


def _parse(data: bytes, fmt: str) -> ParsedStatement:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    if fmt == "csv":
        return parse_csv(text, detect_columns(text))
    return parse_ofx(text)


def _principal(records: Records, principal: str) -> str:
    """The store id for Brain's ``principal``, made when the store has none."""
    pid, name, relation = _PRINCIPALS[principal]
    conn = records.conn
    if relation == "self":
        rows = conn.execute("SELECT id FROM principals WHERE relationship = 'self'").fetchall()
        if len(rows) == 1:
            return str(rows[0]["id"])
    elif conn.execute("SELECT 1 FROM principals WHERE id = ?", (pid,)).fetchone() is not None:
        return pid
    values = {"id": pid, "display_name": name, "relationship": relation}
    return records.insert("principals", values, actor="owner", tier="T2")


def _account(records: Records, pid: str, account_id: object, new_account: object) -> str:
    """The account to import into: one of ``pid``'s finance accounts, or a new one."""
    if account_id:
        row = records.conn.execute(
            "SELECT principal, domain FROM accounts WHERE id = ?", (str(account_id),)
        ).fetchone()
        if row is None or row["principal"] != pid or row["domain"] != "finance":
            raise ImportRefusedError("That account isn't on this page.")
        return str(account_id)
    values = {"domain": "finance", "principal": pid, **new_account_values(new_account)}
    return records.insert("accounts", values, actor="owner", tier="T2")


def import_for_page(
    request: dict[str, Any], *, path: Path = RESTRICTED_PATH, now: dt.datetime | None = None
) -> dict[str, Any]:
    """Import one statement for a Finance page (the child's work).

    Args:
        request: ``principal`` (``owner``, ``mom`` or ``dad``), ``filename``, ``content_base64``,
            and ``account_id`` or ``new_account``.
        path: The restricted store.
        now: The import time (UTC now by default).

    Returns:
        ``account_id``, ``rows_read``, ``rows_added`` and ``rows_duplicate``.

    Raises:
        ImportRefusedError: Anything the Owner can fix, in words: a bad request, an unreadable
            file, an account not on the page, a file already imported, or a store Brain won't
            open.
    """
    principal = str(request.get("principal", ""))
    if principal not in _PRINCIPALS:
        raise ImportRefusedError("Unknown principal.")
    filename = str(request.get("filename", ""))
    fmt = statement_format(filename)
    encoded = request.get("content_base64")
    if not isinstance(encoded, str) or len(encoded) > (MAX_STATEMENT_BYTES * 4) // 3 + 4:
        raise ImportRefusedError("That file is over 2 MB. Export a shorter date range.")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ImportRefusedError("The file didn't arrive whole. Try again.") from exc
    if not data or len(data) > MAX_STATEMENT_BYTES:
        raise ImportRefusedError("That file is empty or over 2 MB.")
    try:
        statement = _parse(data, fmt)
    except StatementError as exc:
        raise ImportRefusedError(f"Brain couldn't read that statement: {exc}.") from exc
    when = (now or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")
    caller = Caller("brain", owner_command=True, stepped_up=True)
    try:
        conn = open_restricted(caller, path, stepup_restricted_views=True)
    except (RestrictedAccessError, WrongStoreError) as exc:
        msg = "The finance store can't be opened safely. Check the Mac."
        raise ImportRefusedError(msg) from exc
    try:
        records = restricted_records(conn)
        with records.transaction():
            pid = _principal(records, principal)
            account = _account(records, pid, request.get("account_id"), request.get("new_account"))
            result = import_statement(
                records, account, statement, source_file=filename,
                source_sha256=hashlib.sha256(data).hexdigest(), fmt=fmt, actor="owner",
                imported=when,
            )  # fmt: skip
    except StatementError as exc:
        raise ImportRefusedError(f"Not imported: {exc}.") from exc
    except RecordError as exc:
        raise ImportRefusedError("Not imported: the statement broke a store rule.") from exc
    finally:
        conn.close()
    return {
        "account_id": account,
        "rows_read": result.rows_read,
        "rows_added": result.rows_added,
        "rows_duplicate": result.rows_duplicate,
    }


def main() -> int:
    """Read one request on stdin, import it, and write one answer on stdout.

    Returns:
        0; the answer says whether the import worked.

    Raises:
        ImportRefusedError: Never escapes: a request that isn't an object is answered as refused.
    """  # noqa: DOC502 caught below
    try:
        request = json.loads(sys.stdin.buffer.read(MAX_STATEMENT_BYTES * 2))
        if not isinstance(request, dict):
            raise ImportRefusedError("Bad request.")
        answer: dict[str, Any] = {"ok": True, "result": import_for_page(request)}
    except ImportRefusedError as exc:
        answer = {"ok": False, "message": str(exc)}
    except (ValueError, OSError):
        answer = {"ok": False, "message": "The import failed on the Mac. Try again."}
    sys.stdout.write(json.dumps(answer) + "\n")
    return 0


def run_as_store_owner(
    request: dict[str, Any], *, path: Path = RESTRICTED_PATH, owner: str = STORE_OWNER
) -> dict[str, Any]:
    """Run `main` in a child process as the store's owner and return its result (root only).

    Args:
        request: As `import_for_page` takes it.
        path: The restricted store; when it exists it must belong to ``owner``.
        owner: The account to run as.

    Returns:
        The child's result.

    Raises:
        ImportRefusedError: The store belongs to someone else, the child failed or timed out,
            or it refused the import (with its words).
    """
    account = pwd.getpwnam(owner)
    if path.exists() and os.stat(path).st_uid != account.pw_uid:
        raise ImportRefusedError("The finance store belongs to the wrong account. Check the Mac.")
    argv = [sys.executable, "-I", "-m", "aiplatform.operations.finance_import_child"]
    try:
        done = subprocess.run(
            argv,
            input=json.dumps(request).encode(),
            capture_output=True,
            timeout=CHILD_SECONDS,
            check=False,
            user=account.pw_uid,
            group=account.pw_gid,
            extra_groups=[],
            env={"PATH": "/usr/bin:/bin", "HOME": "/var/empty", "LANG": "C.UTF-8"},
            cwd="/",
        )
    except subprocess.TimeoutExpired as exc:
        raise ImportRefusedError("The import took too long. Try a shorter statement.") from exc
    try:
        answer = json.loads(done.stdout.decode().strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise ImportRefusedError("The import failed on the Mac. Try again.") from exc
    if not isinstance(answer, dict) or not answer.get("ok"):
        message = answer.get("message") if isinstance(answer, dict) else None
        raise ImportRefusedError(str(message or "The import failed on the Mac."))
    result = answer.get("result")
    if not isinstance(result, dict):
        raise ImportRefusedError("The import failed on the Mac. Try again.")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
