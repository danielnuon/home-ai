"""Statement imports from Brain: the daemon's passkey rule and the store-owner child (255)."""

import base64
import datetime as dt
import os
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from aiplatform import ipc
from aiplatform.operations import finance_import_child as child
from aiplatform.operations.service import OpsService
from aiplatform.personal.finance_csv import detect_columns, parse_csv
from aiplatform.personal.finance_import import StatementError

CSV = "Transaction Date,Description,Amount\n12/01/2026,Coffee,-4.50\n12/02/2026,Pay,1000.00\n"
OFX = (
    "<OFX><BANKTRANLIST><STMTTRN><DTPOSTED>20261203<TRNAMT>-12.00<NAME>Gas</STMTTRN>"
    "</BANKTRANLIST></OFX>"
)
NOW = dt.datetime(2026, 12, 17, 12, tzinfo=dt.UTC)


def b64(text: str) -> str:
    """Base64 of the UTF-8 text."""
    return base64.b64encode(text.encode()).decode()


def request(**fields: Any) -> dict[str, Any]:
    """An import request for the Owner's page with a new checking account."""
    base: dict[str, Any] = {
        "principal": "owner",
        "filename": "dec.csv",
        "content_base64": b64(CSV),
        "new_account": {"institution": "Chase", "type": "checking", "last4": "1234"},
    }
    return {**base, **fields}


def rows(path: Path, sql: str, *args: Any) -> list[sqlite3.Row]:
    """Rows from the store at ``path``."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


# The child ---------------------------------------------------------------------------------


def test_first_import_makes_the_principal_account_and_rows(tmp_path: Path) -> None:
    """A missing store is made (mode 600) with the Owner as ``self`` and the new account."""
    path = tmp_path / "r.db"
    result = child.import_for_page(request(), path=path, now=NOW)
    assert result["rows_read"] == 2 and result["rows_added"] == 2
    assert result["rows_duplicate"] == 0
    assert os.stat(path).st_mode & 0o077 == 0
    (owner,) = rows(path, "SELECT id, relationship FROM principals")
    assert (owner["id"], owner["relationship"]) == ("owner", "self")
    (account,) = rows(path, "SELECT * FROM accounts")
    assert account["id"] == result["account_id"]
    assert (account["principal"], account["institution"], account["last4"]) == (
        "owner",
        "Chase",
        "1234",
    )
    amounts = [r["amount_cents"] for r in rows(path, "SELECT * FROM transactions ORDER BY date")]
    assert amounts == [-450, 100000]


def test_same_file_twice_is_refused_and_new_rows_dedupe(tmp_path: Path) -> None:
    """An identical file is refused; an overlapping one adds only its new rows."""
    path = tmp_path / "r.db"
    first = child.import_for_page(request(), path=path, now=NOW)
    again = request(account_id=first["account_id"], new_account=None)
    with pytest.raises(child.ImportRefusedError, match="already imported"):
        child.import_for_page(again, path=path, now=NOW)
    more = CSV + "12/03/2026,Lunch,-12.00\n"
    second = child.import_for_page({**again, "content_base64": b64(more)}, path=path, now=NOW)
    assert (second["rows_added"], second["rows_duplicate"]) == (1, 2)


def test_an_account_from_another_page_is_refused(tmp_path: Path) -> None:
    """Mom's page can't import into the Owner's account, and nothing is written."""
    path = tmp_path / "r.db"
    mine = child.import_for_page(request(), path=path, now=NOW)["account_id"]
    theirs = request(
        principal="mom", account_id=mine, new_account=None, content_base64=b64(OFX),
        filename="x.ofx",
    )  # fmt: skip
    with pytest.raises(child.ImportRefusedError, match="isn't on this page"):
        child.import_for_page(theirs, path=path, now=NOW)
    assert rows(path, "SELECT id FROM principals WHERE id = 'mom'") == []
    assert len(rows(path, "SELECT id FROM transactions")) == 2


def test_an_unreadable_statement_writes_nothing(tmp_path: Path) -> None:
    """A parse error is refused before the store is touched; a bad row rolls back the account."""
    path = tmp_path / "r.db"
    bad = request(content_base64=b64("Date,Description,Amount\n12/01/2026,Coffee,abc\n"))
    with pytest.raises(child.ImportRefusedError, match="couldn't read"):
        child.import_for_page(bad, path=path, now=NOW)
    assert not path.exists()


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"principal": "boss"}, "Unknown principal"),
        ({"filename": "../../etc/passwd.csv"}, "Rename the file"),
        ({"filename": "statement.pdf"}, "CSV, OFX or QFX"),
        ({"filename": ".csv"}, "Rename the file"),
        ({"content_base64": "not base64!"}, "didn't arrive whole"),
        ({"content_base64": ""}, "empty"),
        ({"content_base64": "A" * 2_796_212}, "over 2 MB"),
        ({"new_account": {"institution": "", "type": "checking"}}, "Name the bank"),
        ({"new_account": {"institution": "A\nB", "type": "checking"}}, "Name the bank"),
        ({"new_account": {"institution": "Bank", "type": "boat"}}, "Pick checking"),
        ({"new_account": {"institution": "Bank", "type": "loan", "last4": "12"}}, "four digits"),
        ({"new_account": None}, "Name the bank"),
    ],
)
def test_bad_requests_are_refused_in_words(
    tmp_path: Path, fields: dict[str, Any], words: str
) -> None:
    """Every refusal is an `ImportRefusedError` the Finance page can show."""
    with pytest.raises(child.ImportRefusedError, match=words):
        child.import_for_page(request(**fields), path=tmp_path / "r.db", now=NOW)


def test_a_store_readable_by_others_is_refused(tmp_path: Path) -> None:
    """The child won't write a store whose mode lets others read it."""
    path = tmp_path / "r.db"
    child.import_for_page(request(), path=path, now=NOW)
    path.chmod(0o644)
    with pytest.raises(child.ImportRefusedError, match="opened safely"):
        child.import_for_page(request(content_base64=b64(OFX), filename="a.ofx"), path=path)


def test_run_as_store_owner_refuses_a_store_owned_by_someone_else(tmp_path: Path) -> None:
    """Root never writes a store whose file belongs to another account than the owner."""
    path = tmp_path / "r.db"
    path.write_bytes(b"")
    other = "nobody" if os.getuid() != 65534 else "root"
    with pytest.raises(child.ImportRefusedError, match="wrong account"):
        child.run_as_store_owner(request(), path=path, owner=other)


# CSV headers -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("header", "amount", "debit"),
    [
        ("Date,Description,Amount", "Amount", None),
        ("Posting Date, Payee ,AMOUNT,Memo", "AMOUNT", None),
        ("Transaction Date,Posted Date,Description,Debit,Credit", None, "Debit"),
        ("Date,Name,Withdrawals,Deposits", None, "Withdrawals"),
        ("Date,Description,Amount,Debit,Credit", "Amount", None),
    ],
)
def test_detect_columns_knows_common_bank_headers(
    header: str, amount: str | None, debit: str | None
) -> None:
    """The file's own header text is kept, so `parse_csv` finds the columns."""
    cols = detect_columns(header + "\n")
    assert (cols.amount, cols.debit) == (amount, debit)
    assert cols.date.strip().casefold().endswith("date")


def test_detect_columns_picks_the_date_format_that_reads_every_row() -> None:
    """ISO, two-digit years and day-first dates are found from the rows."""
    for dates, fmt in (
        (["2026-12-01", "2026-12-31"], "%Y-%m-%d"),
        (["12/01/26", "12/31/26"], "%m/%d/%y"),
        (["01/12/2026", "31/12/2026"], "%d/%m/%Y"),
        (["12/01/2026", "12/31/2026"], "%m/%d/%Y"),
    ):
        text = "Date,Description,Amount\n" + "".join(f"{d},X,-1\n" for d in dates)
        cols = detect_columns(text)
        assert cols.date_format == fmt, dates
        assert len(parse_csv(text, cols).rows) == len(dates)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Date,Amount\n",
        "Description,Amount\n",
        "Date,Description,Debit\n",
        "Date,Description,Amount\nDecember 1,X,-1\n",
    ],
)
def test_detect_columns_refuses_what_it_cant_map(text: str) -> None:
    """No header, a missing column, half a debit/credit pair, or an unknown date format."""
    with pytest.raises(StatementError):
        detect_columns(text)


# The daemon --------------------------------------------------------------------------------


@pytest.fixture
def daemon(tmp_path: Path) -> Any:
    """An OpsService whose import runs in-process and whose gate the test controls."""
    state: dict[str, Any] = {
        "kill": {"all": False},
        "settings": {"stepup.restricted_views": "off"},
        "good": set(),
        "imports": [],
    }

    def gate(op: str) -> Any:
        if op == "kill_switch" and isinstance(state["kill"], Exception):
            raise state["kill"]
        return state["settings"] if op == "settings" else state["kill"]

    def redeem(proof: str) -> bool:
        if proof in state["good"]:
            state["good"].discard(proof)
            return True
        return False

    def run(req: dict[str, Any]) -> dict[str, Any]:
        state["imports"].append(req)
        return {"rows_read": 1, "rows_added": 1, "rows_duplicate": 0, "account_id": "a"}

    service = OpsService(
        scheduler=None,  # type: ignore[arg-type]  # imports never touch it
        rules=[],
        watchdog_status=tmp_path / "w.json",
        backup_status=tmp_path / "b.json",
        callers=frozenset({1}),
        gate=gate,
        redeem_view_proof=lambda _p: True,
        redeem_import_proof=redeem,
        import_statement=run,
    )

    def ask(uid: int = 1, **fields: Any) -> dict[str, Any]:
        return service.handle(uid, {"op": "finance.import", **request(), **fields})

    return ask, state, service


def test_each_import_spends_its_own_proof(daemon: Any) -> None:
    """No proof, a bad one or a spent one asks for the passkey; the setting `off` doesn't help."""
    ask, state, _service = daemon
    assert ask()["error"] == "step_up_required"
    assert ask(proof="made-up")["error"] == "step_up_required"
    state["good"].add("p1")
    assert ask(proof="p1")["ok"]
    assert ask(proof="p1")["error"] == "step_up_required"
    assert len(state["imports"]) == 1
    assert "proof" not in state["imports"][0]


def test_a_view_grant_does_not_cover_an_import(daemon: Any) -> None:
    """A live 5-minute view grant opens reads, never writes."""
    ask, _state, service = daemon
    service._view_grant_until = dt.datetime.max.replace(tzinfo=dt.UTC)
    assert ask()["error"] == "step_up_required"


@pytest.mark.parametrize("kill", [{"all": True}, OSError("gate down"), None])
def test_kill_switch_or_unknown_state_refuses_before_spending(daemon: Any, kill: object) -> None:
    """With the kill switch on, or never read from the gate, the proof stays unspent."""
    ask, state, _service = daemon
    state["kill"] = kill
    state["good"].add("p1")
    answer = ask(proof="p1")
    assert answer["error"] == "conflict" and "kill switch" in answer["message"]
    assert state["good"] == {"p1"}


def test_only_brain_and_root_may_import(daemon: Any) -> None:
    """Any other local account is refused before anything runs."""
    ask, state, _service = daemon
    state["good"].add("p1")
    assert ask(uid=4242, proof="p1") == {"ok": False, "error": "refused"}
    assert state["good"] == {"p1"}


def test_one_import_at_a_time(daemon: Any) -> None:
    """A second import while one runs is refused; the lock is released afterwards."""
    ask, state, service = daemon
    state["good"].update({"p1", "p2"})
    service._import_lock.acquire()
    try:
        assert "Another import" in ask(proof="p1")["message"]
    finally:
        service._import_lock.release()
    assert ask(proof="p2")["ok"]


def test_the_child_refusal_reaches_brain_in_words(daemon: Any) -> None:
    """A refusal from the child is a conflict with its message."""
    ask, state, service = daemon

    def refuse(_req: dict[str, Any]) -> dict[str, Any]:
        raise child.ImportRefusedError("Not imported: this file was already imported.")

    service.import_statement = refuse
    state["good"].add("p1")
    answer = ask(proof="p1")
    assert answer == {
        "ok": False,
        "error": "conflict",
        "message": "Not imported: this file was already imported.",
    }


# The socket's line cap ---------------------------------------------------------------------


def test_the_line_cap_is_per_server(tmp_path: Path) -> None:
    """A long line passes the ops cap and is refused by the default one."""
    line = {"op": "x", "pad": "a" * (ipc.MAX_LINE + 10)}
    for cap, ok in ((ipc.MAX_LINE, False), (4 * 1024 * 1024, True)):
        path = tmp_path / f"s{cap}.sock"
        server = ipc.JsonLineServer(path, lambda _uid, _req: {"ok": True}, max_line=cap)
        server.start_in_thread()
        try:
            answer = ipc.call(path, line)
        finally:
            server.shutdown()
            server.server_close()
        assert answer.get("ok", False) is ok, cap


def test_an_account_outside_finance_is_refused(tmp_path: Path) -> None:
    """An Owner's account in another domain (here rental) never takes a statement."""
    path = tmp_path / "r.db"
    child.import_for_page(request(), path=path, now=NOW)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute(
            "INSERT INTO accounts (id, domain, principal, institution, type) "
            "VALUES ('rent1', 'rental', 'owner', 'Bank', 'checking')"
        )
    conn.close()
    ofx = request(account_id="rent1", new_account=None, content_base64=b64(OFX), filename="a.ofx")
    with pytest.raises(child.ImportRefusedError, match="isn't on this page"):
        child.import_for_page(ofx, path=path, now=NOW)
