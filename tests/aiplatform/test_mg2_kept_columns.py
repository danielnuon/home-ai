"""Tests for kept columns in render (spec mg2-render-keeps-columns)."""

from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.migrate import KEPT, render
from aiplatform.vault.notes import parse_note


def _all_kept_values(table: str) -> dict[str, object]:
    """Return a dict with every KEPT[table] column set to a unique value."""
    vals: dict[str, object] = {}
    for i, col in enumerate(KEPT[table]):
        vals[col] = f"val_{table}_{col}_{i}"
    return vals


def test_kept_lines_cases() -> None:
    """All KEPT columns for cases appear in order before the Migrated line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    row.update(_all_kept_values("cases"))
    _, text = render("cases", row, asset_slugs={})
    lines = text.split("\n")
    kept = KEPT["cases"]
    # Find the Migrated line
    mig_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Migrated from personal.db cases c1."):
            mig_idx = i
            break
    assert mig_idx is not None
    # Check kept lines appear in order before the Migrated line
    kept_lines = [line for line in lines[:mig_idx] if line.startswith("- ")]
    for i, col in enumerate(kept):
        assert kept_lines[i] == f"- {col}: val_cases_{col}_{i}"


def test_kept_lines_obligations() -> None:
    """All KEPT columns for obligations appear in order before the Migrated line."""
    row = {
        "id": "o1",
        "domain": "home",
        "title": "Service car",
        "next_due": "2026-12-25T00:00",
    }
    row.update(_all_kept_values("obligations"))
    _, text = render("obligations", row, asset_slugs={})
    lines = text.split("\n")
    kept = KEPT["obligations"]
    mig_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Migrated from personal.db obligations o1."):
            mig_idx = i
            break
    assert mig_idx is not None
    kept_lines = [line for line in lines[:mig_idx] if line.startswith("- ")]
    for i, col in enumerate(kept):
        assert kept_lines[i] == f"- {col}: val_obligations_{col}_{i}"


def test_kept_lines_assets() -> None:
    """All KEPT columns for assets appear in order before the Migrated line."""
    row = {
        "id": "a1",
        "domain": "home",
        "name": "Honda CRV",
    }
    row.update(_all_kept_values("assets"))
    _, text = render("assets", row, asset_slugs={})
    lines = text.split("\n")
    kept = KEPT["assets"]
    mig_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Migrated from personal.db assets a1."):
            mig_idx = i
            break
    assert mig_idx is not None
    kept_lines = [line for line in lines[:mig_idx] if line.startswith("- ")]
    for i, col in enumerate(kept):
        assert kept_lines[i] == f"- {col}: val_assets_{col}_{i}"


def test_kept_lines_projects() -> None:
    """All KEPT columns for projects appear in order before the Migrated line."""
    row = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "active",
        "due": "2027-06-01T00:00",
    }
    row.update(_all_kept_values("projects"))
    _, text = render("projects", row, asset_slugs={})
    lines = text.split("\n")
    kept = KEPT["projects"]
    mig_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Migrated from personal.db projects p1."):
            mig_idx = i
            break
    assert mig_idx is not None
    kept_lines = [line for line in lines[:mig_idx] if line.startswith("- ")]
    for i, col in enumerate(kept):
        assert kept_lines[i] == f"- {col}: val_projects_{col}_{i}"


def test_kept_lines_leads() -> None:
    """All KEPT columns for leads appear in order before the Migrated line."""
    row = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "new",
    }
    row.update(_all_kept_values("leads"))
    _, text = render("leads", row, asset_slugs={})
    lines = text.split("\n")
    kept = KEPT["leads"]
    mig_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Migrated from personal.db leads l1."):
            mig_idx = i
            break
    assert mig_idx is not None
    kept_lines = [line for line in lines[:mig_idx] if line.startswith("- ")]
    for i, col in enumerate(kept):
        assert kept_lines[i] == f"- {col}: val_leads_{col}_{i}"


def test_kept_none_values_no_lines() -> None:
    """KEPT columns set to None produce no - column: line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    for col in KEPT["cases"]:
        row[col] = None
    _, text = render("cases", row, asset_slugs={})
    assert "- status:" not in text
    assert "- due:" not in text
    assert "- updated:" not in text


def test_kept_empty_string_no_lines() -> None:
    """KEPT columns set to '' produce no - column: line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    for col in KEPT["cases"]:
        row[col] = ""
    _, text = render("cases", row, asset_slugs={})
    assert "- status:" not in text
    assert "- due:" not in text
    assert "- updated:" not in text


def test_links_json_empty_no_line() -> None:
    """links_json of {} gives no line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
        "links_json": {},
    }
    _, text = render("cases", row, asset_slugs={})
    assert "- links_json:" not in text


def test_links_json_non_empty_has_line() -> None:
    """links_json of {'a': 'b'} gives a line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
        "links_json": {"a": "b"},
    }
    _, text = render("cases", row, asset_slugs={})
    assert "- links_json: {'a': 'b'}" in text


def test_title_newline_collapsed() -> None:
    """A title with a newline and two spaces stays on one line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix\n# roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    _, text = render("cases", row, asset_slugs={})
    lines = text.split("\n")
    heading = [line for line in lines if line.startswith("# ")]
    assert len(heading) == 1
    assert heading[0] == "# Fix # roof"


def test_lead_status_won() -> None:
    """Lead status 'won' gives done."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "won",
        "notes": "Signed contract",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: done" in text


def test_lead_status_lost() -> None:
    """Lead status 'Lost' gives done."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "Lost",
        "notes": "Signed contract",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: done" in text


def test_lead_status_closed_spaced() -> None:
    """Lead status ' CLOSED ' gives done."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": " CLOSED ",
        "notes": "Signed contract",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: done" in text


def test_lead_status_closed() -> None:
    """Lead status 'closed' gives done."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "closed",
        "notes": "Signed contract",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: done" in text


def test_lead_status_new() -> None:
    """Lead status 'new' gives active."""
    lead = {
        "id": "l1",
        "domain": "career",
        "name": "Client X",
        "status": "new",
        "notes": "Initial contact",
    }
    _, text = render("leads", lead, asset_slugs={})
    assert "status: active" in text


def test_project_status_done() -> None:
    """Project status 'Done' gives done."""
    proj = {
        "id": "p1",
        "domain": "career",
        "name": "Learn Rust",
        "status": "Done",
        "due": "2027-06-01T00:00",
    }
    _, text = render("projects", proj, asset_slugs={})
    assert "status: done" in text


def test_asset_detail_newline_collapsed() -> None:
    """An asset detail with a newline and '# x' in its value stays on one line."""
    asset = {
        "id": "a1",
        "domain": "home",
        "name": "Honda CRV",
        "details_json": {"color": "red\n# x", "year": "2020"},
    }
    _, text = render("assets", asset, asset_slugs={})
    lines = text.split("\n")
    detail_lines = [line for line in lines if line.startswith("- color:")]
    assert len(detail_lines) == 1
    assert detail_lines[0] == "- color: red # x"


def test_asset_name_long_stem() -> None:
    """An asset name of 200 letters with a 32-character id: the stem has 64 characters."""
    name = "A" * 200
    row_id = "a" * 32
    asset = {
        "id": row_id,
        "domain": "home",
        "name": name,
    }
    rel, _ = render("assets", asset, asset_slugs={})
    # rel is "notes/assets/<stem>.md"
    stem = rel.replace("notes/assets/", "").replace(".md", "")
    assert len(stem) == 64


def test_next_action_600_chars() -> None:
    """A next_action of 600 characters.

    parse_note accepts the note, its next_action has 500 characters,
    and the body holds all 600.
    """
    long_action = "x" * 600
    case = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": long_action,
        "updated": "2026-12-17T10:00:00",
    }
    rel, text = render("cases", case, asset_slugs={})
    note = parse_note(text, rel=rel, cls=DataClass.INTERNAL)
    assert len(note.next_action) == 500
    # The body should hold all 600 characters
    assert long_action in text


def test_links_json_text_empty_no_line() -> None:
    """links_json as the text '{}' gives no line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
        "links_json": "{}",
    }
    _, text = render("cases", row, asset_slugs={})
    assert "- links_json:" not in text


def test_links_json_text_non_empty_has_line() -> None:
    """links_json as the text '{"a": "b"}' gives one line."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
        "links_json": '{"a": "b"}',
    }
    _, text = render("cases", row, asset_slugs={})
    assert '- links_json: {"a": "b"}' in text


def test_kept_none_values_no_lines_all_tables() -> None:
    """KEPT columns set to None produce no - column: line for every column of KEPT.

    For all five tables.
    """
    for table in KEPT:
        if table == "cases":
            row: dict[str, object] = {
                "id": "c1",
                "domain": "home",
                "title": "Fix roof",
                "status": "open",
                "due": "2026-12-20T00:00",
                "next_action": "Call roofer",
                "updated": "2026-12-17T10:00:00",
            }
        elif table == "obligations":
            row = {
                "id": "o1",
                "domain": "home",
                "title": "Service car",
                "next_due": "2026-12-25T00:00",
            }
        elif table == "assets":
            row = {
                "id": "a1",
                "domain": "home",
                "name": "Honda CRV",
            }
        elif table == "projects":
            row = {
                "id": "p1",
                "domain": "career",
                "name": "Learn Rust",
                "status": "active",
                "due": "2027-06-01T00:00",
            }
        else:  # leads
            row = {
                "id": "l1",
                "domain": "career",
                "name": "Learn Go",
                "status": "active",
            }
        for col in KEPT[table]:
            row[col] = None
        _, text = render(table, row, asset_slugs={})
        for col in KEPT[table]:
            assert f"- {col}:" not in text, f"table={table} col={col}"


def test_kept_empty_string_no_lines_all_tables() -> None:
    """KEPT columns set to '' produce no - column: line for every column of KEPT.

    For all five tables.
    """
    for table in KEPT:
        if table == "cases":
            row: dict[str, object] = {
                "id": "c1",
                "domain": "home",
                "title": "Fix roof",
                "status": "open",
                "due": "2026-12-20T00:00",
                "next_action": "Call roofer",
                "updated": "2026-12-17T10:00:00",
            }
        elif table == "obligations":
            row = {
                "id": "o1",
                "domain": "home",
                "title": "Service car",
                "next_due": "2026-12-25T00:00",
            }
        elif table == "assets":
            row = {
                "id": "a1",
                "domain": "home",
                "name": "Honda CRV",
            }
        elif table == "projects":
            row = {
                "id": "p1",
                "domain": "career",
                "name": "Learn Rust",
                "status": "active",
                "due": "2027-06-01T00:00",
            }
        else:  # leads
            row = {
                "id": "l1",
                "domain": "career",
                "name": "Learn Go",
                "status": "active",
            }
        for col in KEPT[table]:
            row[col] = ""
        _, text = render(table, row, asset_slugs={})
        for col in KEPT[table]:
            assert f"- {col}:" not in text, f"table={table} col={col}"


def test_kept_value_newline_collapsed() -> None:
    """A kept value with a newline and two spaces gives exactly one line with single spaces."""
    row = {
        "id": "c1",
        "domain": "home",
        "title": "Fix roof",
        "status": "open\n  with two spaces",
        "due": "2026-12-20T00:00",
        "next_action": "Call roofer",
        "updated": "2026-12-17T10:00:00",
    }
    _, text = render("cases", row, asset_slugs={})
    lines = text.split("\n")
    status_lines = [line for line in lines if line.startswith("- status:")]
    assert len(status_lines) == 1
    assert status_lines[0] == "- status: open with two spaces"


def test_detail_key_newline_collapsed() -> None:
    """A detail key with a newline gives exactly one line with single spaces."""
    asset = {
        "id": "a1",
        "domain": "home",
        "name": "Honda CRV",
        "details_json": {"color\n  key": "red", "year": "2020"},
    }
    _, text = render("assets", asset, asset_slugs={})
    lines = text.split("\n")
    detail_lines = [line for line in lines if line.startswith("- color")]
    assert len(detail_lines) == 1
    assert detail_lines[0] == "- color key: red"
