"""Tests for approval_items in brief_inputs (spec 20.13, decision 231)."""

import json

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.personal.brief import Item
from aiplatform.personal.brief_inputs import approval_items


def row(**over):
    """Build a default approval row with overrides."""
    return {
        "id": "ap_1",
        "requested_by": "Atlas",
        "action_json": '{"tool": "mail.send"}',
        "data_class": "internal",
        "requested_at": 1796882340.0,
    } | over


def test_internal_row():
    """One internal row gives the expected Item."""
    result = approval_items([row()])
    assert result == (Item("Atlas asks to run mail.send", "2026-12-10T05:59:00+00:00", "ap_1", ""),)


def test_internal_row_empty_requested_by():
    """Empty requested_by gives ' asks to run mail.send'."""
    result = approval_items([row(requested_by="")])
    assert result == (Item(" asks to run mail.send", "2026-12-10T05:59:00+00:00", "ap_1", ""),)


def test_restricted_data_class():
    """data_class='restricted' gives title without tool name."""
    result = approval_items([row(data_class="restricted")])
    assert result == (
        Item(
            "Atlas asks for a restricted approval",
            "2026-12-10T05:59:00+00:00",
            "ap_1",
            "",
        ),
    )
    assert "mail.send" not in result[0].title


def test_public_data_class():
    """data_class='public' behaves like internal."""
    result = approval_items([row(data_class="public")])
    assert result == (Item("Atlas asks to run mail.send", "2026-12-10T05:59:00+00:00", "ap_1", ""),)


def test_invalid_action_json():
    """Invalid action_json gives 'asks for an approval'."""
    cases = [
        "not json",
        "[1, 2]",
        '{"args": {}}',
        '{"tool": 5}',
    ]
    for action_json in cases:
        result = approval_items([row(action_json=action_json)])
        assert result == (
            Item("Atlas asks for an approval", "2026-12-10T05:59:00+00:00", "ap_1", ""),
        )


def test_control_characters():
    """Control characters in requested_by and tool are replaced by spaces."""
    result = approval_items([row(requested_by="Atlas\nExact action: pay")])
    title = result[0].title
    assert "\n" not in title
    assert title.startswith("Atlas Exact action: pay asks")

    # Use raw string so \\r and \\u007f are literal JSON escape sequences
    result = approval_items([row(action_json=r'{"tool": "mail.send\r\u007f"}')])
    title = result[0].title
    assert title.endswith("mail.send  ")


def test_untrusted_fields_excluded():
    """Exact action and description never appear in title."""
    result = approval_items(
        [
            row(
                action_json=(
                    '{"tool": "mail.send", "args": {"to": "x@example.com"}, '
                    '"description": "secret"}'
                )
            )
        ]
    )
    title = result[0].title
    assert "x@example.com" not in title
    assert "secret" not in title


def test_empty_input():
    """Empty input gives ()."""
    result = approval_items([])
    assert result == ()


def test_three_rows_keep_order():
    """Three rows keep their input order."""
    rows = [
        row(id="ap_3", requested_at=1796882340.0),
        row(id="ap_1", requested_at=1796882350.0),
        row(id="ap_2", requested_at=1796882345.0),
    ]
    result = approval_items(rows)
    assert len(result) == 3
    assert result[0].ref == "ap_3"
    assert result[1].ref == "ap_1"
    assert result[2].ref == "ap_2"


@given(
    requested_by=st.text(),
    tool=st.text(),
)
def test_no_control_chars_in_title(requested_by, tool):
    """For any requested_by and tool, the title has no control chars."""
    action_json = json.dumps({"tool": tool})
    result = approval_items(
        [
            row(
                requested_by=requested_by,
                action_json=action_json,
            )
        ]
    )
    title = result[0].title
    for ch in title:
        code = ord(ch)
        assert code >= 32 and code != 127, f"Found control char {code!r} in title"


def test_float_requested_at_fraction():
    """Float requested_at with fraction is cut to whole seconds."""
    result = approval_items([row(requested_at=1796882340.75)])
    assert result[0].when == "2026-12-10T05:59:00+00:00"
