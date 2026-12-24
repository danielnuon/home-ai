"""Moved tables: vault cutover makes MOVED_TABLES read-only (spec mg6)."""

from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from aiplatform.personal.restricted import Caller, open_restricted, restricted_records
from aiplatform.personal.store import open_store
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.records_tools import RecordToolError, RecordTools
from aiplatform.vault import cutover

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


def _make_marker(tmp_path: Path) -> Path:
    """Create the cutover marker file and return its path."""
    marker_path = tmp_path / cutover.MARKER.name
    marker_path.write_text("{}")
    return marker_path


def test_no_marker_internal_case_written(tools: RecordTools, tmp_path: Path) -> None:
    """Without a marker, an internal case is written as before."""
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    internal = open_store(tools.internal)
    row = internal.execute("SELECT id FROM cases WHERE id = ?", (cid,)).fetchone()
    assert row is not None


def test_marker_refuses_insert_home_case(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, an insert of a home case is refused."""
    _make_marker(tmp_path)
    with pytest.raises(RecordToolError, match="cases moved to the vault"):
        tools.write(ledger(tmp_path), case("home"))
    internal = open_store(tools.internal)
    assert internal.execute("SELECT count(*) FROM cases").fetchone()[0] == 0


def test_marker_refuses_update_home_case(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, an update by id of a home case is refused."""
    # First write without marker to have a row
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    # Now set marker and try to update
    _make_marker(tmp_path)
    update_args = case("home", id=cid, title="Updated title")
    with pytest.raises(RecordToolError, match="cases moved to the vault"):
        tools.write(ledger(tmp_path), update_args)
    internal = open_store(tools.internal)
    row = internal.execute("SELECT title FROM cases WHERE id = ?", (cid,)).fetchone()
    assert row[0] == "Pay water bill"


def test_marker_refuses_obligations(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, obligations are refused."""
    _make_marker(tmp_path)
    base = {"title": "Pay rent", "source": "email", "created": "t", "updated": "t"}
    args = {"domain": "home", "principal": "me", "table": "obligations", "values": base}
    with pytest.raises(RecordToolError, match="obligations moved to the vault"):
        tools.write(ledger(tmp_path), args)


def test_marker_refuses_assets(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, assets are refused."""
    _make_marker(tmp_path)
    base = {"title": "My car", "source": "email", "created": "t", "updated": "t"}
    args = {"domain": "home", "principal": "me", "table": "assets", "values": base}
    with pytest.raises(RecordToolError, match="assets moved to the vault"):
        tools.write(ledger(tmp_path), args)


def test_marker_allows_finance_case(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, a finance case (restricted store) is still written."""
    _make_marker(tmp_path)
    cid = tools.write(ledger(tmp_path), case())["id"]
    r = restricted_records(open_restricted(OWNER, tools.restricted))
    assert r.get("cases", cid)["principal"] == "me"  # type: ignore[index]


def test_marker_allows_home_contact(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, a home contact is still written."""
    _make_marker(tmp_path)
    base = {"name": "Alice", "kind": "client", "emails": "[]", "phones": "[]"}
    args = {"domain": "home", "principal": "me", "table": "contacts", "values": base}
    cid = tools.write(ledger(tmp_path), args)["id"]
    internal = open_store(tools.internal)
    row = internal.execute("SELECT name FROM contacts WHERE id = ?", (cid,)).fetchone()
    assert row[0] == "Alice"


def test_marker_read_internal_case_has_moved(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, records.read of an internal case answers with rows and moved."""
    # Write a home case without marker
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    # Now set marker and read
    _make_marker(tmp_path)
    read_args = {"domain": "home", "principal": "me", "table": "cases", "id": cid}
    result = tools.read(ledger(tmp_path), read_args)
    assert "record" in result
    assert "moved" in result
    assert "this table moved to the vault" in result["moved"]


def test_marker_read_finance_case_no_moved(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, records.read of a finance case has no moved key."""
    _make_marker(tmp_path)
    cid = tools.write(ledger(tmp_path), case())["id"]
    read_args = {"domain": "finance", "principal": "me", "table": "cases", "id": cid}
    result = tools.read(ledger(tmp_path), read_args)
    assert "record" in result
    assert "moved" not in result


def test_no_marker_read_no_moved(tools: RecordTools, tmp_path: Path) -> None:
    """Without a marker, records.read has no moved key."""
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    read_args = {"domain": "home", "principal": "me", "table": "cases", "id": cid}
    result = tools.read(ledger(tmp_path), read_args)
    assert "record" in result
    assert "moved" not in result


def test_marker_moved_raises_permission_error(tools: RecordTools, tmp_path: Path) -> None:
    """When cutover.moved raises PermissionError, write is refused and nothing written."""
    _make_marker(tmp_path)
    with (
        patch.object(cutover, "moved", side_effect=PermissionError("denied")),
        pytest.raises(RecordToolError, match="can't tell whether this table has moved"),
    ):
        tools.write(ledger(tmp_path), case("home"))
    internal = open_store(tools.internal)
    assert internal.execute("SELECT count(*) FROM cases").fetchone()[0] == 0


def test_default_marker_path() -> None:
    """RecordTools().marker == cutover.MARKER, the path the installed tool server uses."""
    tools = RecordTools()
    assert tools.marker == cutover.MARKER


def test_marker_read_list_has_moved(tools: RecordTools, tmp_path: Path) -> None:
    """With a marker, records.read without an id has records with the row and moved."""
    # Write a home case without marker
    tools.write(ledger(tmp_path), case("home"))
    # Now set marker and read without id
    _make_marker(tmp_path)
    read_args = {"domain": "home", "principal": "me", "table": "cases"}
    result = tools.read(ledger(tmp_path), read_args)
    assert "records" in result
    assert len(result["records"]) == 1
    assert "moved" in result
    assert "this table moved to the vault" in result["moved"]


def test_marker_moved_raises_permission_error_read(tools: RecordTools, tmp_path: Path) -> None:
    """When cutover.moved raises PermissionError during read, the row comes back without moved."""
    # Write a home case without marker
    cid = tools.write(ledger(tmp_path), case("home"))["id"]
    _make_marker(tmp_path)
    with patch.object(cutover, "moved", side_effect=PermissionError("denied")):
        read_args = {"domain": "home", "principal": "me", "table": "cases", "id": cid}
        result = tools.read(ledger(tmp_path), read_args)
    assert "record" in result
    assert "moved" not in result
