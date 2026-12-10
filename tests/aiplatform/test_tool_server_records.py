"""The personal-store tools: scope, store choice, narrow writes and imports (decision 233)."""

from pathlib import Path
from typing import Any

import pytest

from aiplatform.personal.restricted import Caller, open_restricted, restricted_records
from aiplatform.personal.store import open_store
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.records_tools import RecordToolError, RecordTools
from aiplatform.tool_server.server import ToolServer
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.isolation_world import template_policy

OWNER = Caller("setup", owner_command=True)


@pytest.fixture
def tools(tmp_path: Path) -> RecordTools:
    """Both stores with principals me and mom; me's and mom's finance accounts."""
    for conn in (
        open_store(tmp_path / "personal.db"),
        open_restricted(OWNER, tmp_path / "restricted.db"),
    ):
        for pid, rel in (("me", "self"), ("mom", "parent")):
            conn.execute(
                "INSERT INTO principals (id, display_name, relationship) VALUES (?, ?, ?)",
                (pid, pid, rel),
            )
        conn.close()
    r = restricted_records(open_restricted(OWNER, tmp_path / "restricted.db"))
    for pid in ("me", "mom"):
        values = {"id": f"acct-{pid}", "domain": "finance", "principal": pid,
                  "institution": "Bank", "type": "checking"}  # fmt: skip
        r.insert("accounts", values, actor="owner")
    r.conn.close()
    (tmp_path / "ws").mkdir()
    return RecordTools(tmp_path / "personal.db", tmp_path / "restricted.db", clock=lambda: "t")


def ledger(tmp_path: Path, **kw: Any) -> Identity:
    """Ledger (P17) for me only, with restricted clearance."""
    fields: dict[str, Any] = {"agent": "Ledger", "profile": "P17",
                              "workspace": str(tmp_path / "ws"),
                              "clearance": DataClass.RESTRICTED,
                              "workspace_class": DataClass.RESTRICTED,
                              "principals": frozenset({"me"})}  # fmt: skip
    fields.update(kw)
    return Identity(**fields)


def case(domain: str = "finance", principal: str = "me", **values: Any) -> dict[str, Any]:
    """A records.write call adding a case."""
    base = {"title": "Pay water bill", "source": "email", "created": "t", "updated": "t"}
    return {"domain": domain, "principal": principal, "table": "cases", "values": base | values}


def test_restricted_case_goes_to_restricted_store(tools: RecordTools, tmp_path: Path) -> None:
    """A finance case lands in the restricted file only, with history by the agent."""
    cid = tools.write(ledger(tmp_path), case())["id"]
    r = restricted_records(open_restricted(OWNER, tools.restricted))
    assert r.get("cases", cid)["principal"] == "me"  # type: ignore[index]
    assert r.history("cases", cid)[0]["actor"] == "Ledger"
    internal = open_store(tools.internal)
    assert internal.execute("SELECT count(*) FROM cases").fetchone()[0] == 0


def test_internal_domain_goes_to_internal_store(tools: RecordTools, tmp_path: Path) -> None:
    """A home case lands in personal.db."""
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    internal = open_store(tools.internal)
    assert internal.execute("SELECT domain FROM cases WHERE id = ?", (cid,)).fetchone()[0] == "home"


@pytest.mark.parametrize("domain", ["Finance", "finances", "", None, "health "])
def test_unknown_domains_refused(tools: RecordTools, tmp_path: Path, domain: object) -> None:
    """A near-name cannot route restricted records into personal.db."""
    with pytest.raises(RecordToolError, match="domain"):
        tools.write(ledger(tmp_path), case() | {"domain": domain})


def test_restricted_needs_clearance(tools: RecordTools, tmp_path: Path) -> None:
    """An internal-clearance caller is refused restricted domains."""
    who = ledger(tmp_path, clearance=DataClass.INTERNAL, workspace_class=DataClass.INTERNAL)
    with pytest.raises(RecordToolError, match="restricted"):
        tools.read(who, {"domain": "finance", "principal": "me", "table": "cases"})


@pytest.mark.parametrize("principal", [None, "mom", ""])
def test_principal_required_and_in_scope(
    tools: RecordTools, tmp_path: Path, principal: object
) -> None:
    """No principal, or one outside the identity's scope, is refused."""
    with pytest.raises(RecordToolError, match="principal"):
        tools.read(
            ledger(tmp_path), {"domain": "finance", "principal": principal, "table": "cases"}
        )


def test_other_principals_records_look_missing(tools: RecordTools, tmp_path: Path) -> None:
    """Mom's case is invisible to a me-only caller, by id, in lists and in history."""
    both = ledger(tmp_path, principals=frozenset({"me", "mom"}))
    mom_case = tools.write(both, case(principal="mom"))["id"]
    mine = tools.write(both, case())["id"]
    who = ledger(tmp_path)
    args = {"domain": "finance", "principal": "me", "table": "cases"}
    with pytest.raises(RecordToolError, match="no such record"):
        tools.read(who, args | {"id": mom_case})
    with pytest.raises(RecordToolError, match="no such record"):
        tools.history(who, args | {"id": mom_case})
    with pytest.raises(RecordToolError, match="no such record"):
        tools.write(who, args | {"id": mom_case, "values": {"title": "x"}})
    assert [r["id"] for r in tools.read(who, args)["records"]] == [mine]


def test_other_domain_records_look_missing(tools: RecordTools, tmp_path: Path) -> None:
    """A finance case is not readable as a health case in the same file."""
    cid = tools.write(ledger(tmp_path), case())["id"]
    with pytest.raises(RecordToolError, match="no such record"):
        tools.read(
            ledger(tmp_path), {"domain": "health", "principal": "me", "table": "cases", "id": cid}
        )


@pytest.mark.parametrize("column", ["principal", "domain", "id"])
def test_fixed_columns_cannot_be_written(tools: RecordTools, tmp_path: Path, column: str) -> None:
    """Principal, domain and id come from the call, never from values."""
    call = case()
    call["values"][column] = "mom"
    with pytest.raises(RecordToolError, match="not writable"):
        tools.write(ledger(tmp_path), call)
    cid = tools.write(ledger(tmp_path), case())["id"]
    with pytest.raises(RecordToolError, match="not writable"):
        tools.write(
            ledger(tmp_path),
            {"domain": "finance", "principal": "me", "table": "cases", "id": cid,
             "values": {column: "mom"}},
        )  # fmt: skip


@pytest.mark.parametrize("table", ["principals", "accounts", "rules", "spaces", "memories"])
def test_owner_tables_not_writable(tools: RecordTools, tmp_path: Path, table: str) -> None:
    """Accounts, principals, rules, spaces and memories are not agent-writable."""
    with pytest.raises(RecordToolError, match="table must be"):
        tools.write(
            ledger(tmp_path),
            {"domain": "finance", "principal": "me", "table": table, "values": {"x": 1}},
        )


def test_transactions_only_category_and_never_created(tools: RecordTools, tmp_path: Path) -> None:
    """Agents categorize transactions but neither create them nor change amounts."""
    data = "Date,Desc,Amount\n11/02/2026,Grocer,-12.50\n"
    (tmp_path / "ws" / "nov.csv").write_text(data)
    who = ledger(tmp_path)
    tools.finance_import(who, {"domain": "finance", "principal": "me", "account_id": "acct-me",
                               "path": "nov.csv", "format": "csv",
                               "columns": {"date": "Date", "payee": "Desc",
                                           "amount": "Amount"}})  # fmt: skip
    base = {"domain": "finance", "principal": "me", "table": "transactions"}
    tid = tools.read(who, base)["records"][0]["id"]
    tools.write(who, base | {"id": tid, "values": {"category": "Groceries"}})
    assert tools.read(who, base | {"id": tid})["record"]["category"] == "Groceries"
    with pytest.raises(RecordToolError, match="not writable"):
        tools.write(who, base | {"id": tid, "values": {"amount_cents": 1}})
    with pytest.raises(RecordToolError, match="imports only"):
        tools.write(who, base | {"values": {"category": "x"}})


def test_restricted_only_tables_never_in_internal(tools: RecordTools, tmp_path: Path) -> None:
    """Transactions are not a table of an internal domain."""
    with pytest.raises(RecordToolError, match="restricted domains"):
        tools.read(ledger(tmp_path), {"domain": "home", "principal": "me", "table": "transactions"})


def test_references_cannot_cross_principals(tools: RecordTools, tmp_path: Path) -> None:
    """A record of me cannot point at mom's document, asset or lease."""
    both = ledger(tmp_path, principals=frozenset({"me", "mom"}))
    doc = {"path": "/x", "sha256": "a" * 64}
    mom_doc = tools.write(both, {"domain": "finance", "principal": "mom", "table": "documents",
                                 "values": doc})["id"]  # fmt: skip
    with pytest.raises(RecordToolError, match="not a record in scope"):
        tools.write(both, {"domain": "finance", "principal": "me", "table": "obligations",
                           "values": {"title": "t", "rule": "FREQ=YEARLY",
                                      "document_id": mom_doc}})  # fmt: skip
    unit = tools.write(both, {"domain": "rental", "principal": "mom", "table": "units",
                              "values": {"name": "A", "address": "1 St"}})["id"]  # fmt: skip
    with pytest.raises(RecordToolError, match="not a record in scope"):
        tools.write(both, {"domain": "rental", "principal": "me", "table": "leases",
                           "values": {"unit_id": unit, "start": "2026-01-01",
                                      "rent_cents": 100}})  # fmt: skip


def test_lease_parent_required_and_fixed(tools: RecordTools, tmp_path: Path) -> None:
    """A lease needs its unit, and the unit cannot change afterwards."""
    who = ledger(tmp_path)
    base = {"domain": "rental", "principal": "me"}
    unit = tools.write(who, base | {"table": "units",
                                    "values": {"name": "A", "address": "1 St"}})["id"]  # fmt: skip
    with pytest.raises(RecordToolError, match="unit_id is required"):
        tools.write(who, base | {"table": "leases",
                                 "values": {"start": "2026-01-01", "rent_cents": 100}})  # fmt: skip
    lease = tools.write(who, base | {"table": "leases", "values": {
        "unit_id": unit, "start": "2026-01-01", "rent_cents": 100}})["id"]  # fmt: skip
    with pytest.raises(RecordToolError, match="cannot change"):
        tools.write(who, base | {"table": "leases", "id": lease, "values": {"unit_id": unit}})


def test_rental_tables_only_in_rental(tools: RecordTools, tmp_path: Path) -> None:
    """Units are not a finance table."""
    with pytest.raises(RecordToolError, match="rental domain"):
        tools.read(ledger(tmp_path), {"domain": "finance", "principal": "me", "table": "units"})


def import_args(**over: Any) -> dict[str, Any]:
    """A finance.import call for me's account."""
    return {"domain": "finance", "principal": "me", "account_id": "acct-me",
            "path": "s.ofx", "format": "ofx"} | over  # fmt: skip


OFX = "<OFX><STMTTRN><DTPOSTED>20261102<TRNAMT>-4.50<NAME>Cafe</STMTTRN></OFX>"


def test_import_counts_only_and_once(tools: RecordTools, tmp_path: Path) -> None:
    """An import returns counts, never rows; the same file twice is refused."""
    (tmp_path / "ws" / "s.ofx").write_text(OFX)
    out = tools.finance_import(ledger(tmp_path), import_args())
    assert set(out) == {"batch_id", "rows_read", "rows_added", "rows_duplicate"}
    assert (out["rows_read"], out["rows_added"]) == (1, 1)
    with pytest.raises(ValueError, match="already imported"):
        tools.finance_import(ledger(tmp_path), import_args())


@pytest.mark.parametrize(
    ("over", "match"),
    [
        ({"account_id": "acct-mom"}, "account is not in scope"),
        ({"account_id": "nope"}, "account is not in scope"),
        ({"path": "../restricted.db"}, "path refused"),
        ({"path": "/etc/passwd"}, "path refused"),
        ({"format": "pdf"}, "format"),
        ({"domain": "rental"}, "finance domain"),
        ({"format": "csv"}, "columns"),
    ],
)
def test_import_refusals(
    tools: RecordTools, tmp_path: Path, over: dict[str, Any], match: str
) -> None:
    """Another principal's account, paths outside the workspace, odd formats are refused."""
    (tmp_path / "ws" / "s.ofx").write_text(OFX)
    with pytest.raises(RecordToolError, match=match):
        tools.finance_import(ledger(tmp_path), import_args(**over))


def test_import_size_cap(tools: RecordTools, tmp_path: Path) -> None:
    """A file over the cap is refused before it is read."""
    (tmp_path / "ws" / "big.ofx").write_bytes(b"x" * (5 * 1024 * 1024 + 1))
    with pytest.raises(RecordToolError, match="bytes"):
        tools.finance_import(ledger(tmp_path), import_args(path="big.ofx"))


def test_server_reports_database_refusals(
    tools: RecordTools, tmp_path: Path, audit: RecordingAudit
) -> None:
    """A schema refusal comes back as an error, audited, not a crashed handler."""
    server = ToolServer(policy=template_policy(), audit=audit, records=tools)
    args = case() | {"values": {"title": "t", "source": "rumour", "created": "t", "updated": "t"}}
    out = server.call(ledger(tmp_path), "records.write", args)
    assert out["status"] == "error"
    assert audit.events[-1]["status"] == "error"
    assert server.call(ledger(tmp_path), "records.revert", case())["status"] == "not_built"


def test_references_stay_in_domain(tools: RecordTools, tmp_path: Path) -> None:
    """A finance obligation cannot point at the same principal's health document."""
    who = ledger(tmp_path)
    doc = tools.write(who, {"domain": "health", "principal": "me", "table": "documents",
                            "values": {"path": "/x", "sha256": "b" * 64}})["id"]  # fmt: skip
    with pytest.raises(RecordToolError, match="not a record in scope"):
        tools.write(who, {"domain": "finance", "principal": "me", "table": "obligations",
                          "values": {"title": "t", "rule": "FREQ=YEARLY",
                                     "document_id": doc}})  # fmt: skip
