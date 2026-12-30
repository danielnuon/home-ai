"""Worker setting export: safe display of pinned, reason and timestamp."""

from control_center.backends.local_queue import parse_export
from tests.control_center.test_local_queue import NOW, export

# ── Valid worker settings ──────────────────────────────────────────────────


def test_valid_workers_pinned_reason_since() -> None:
    """workers=4, pinned=True, reason='pinned' and a timestamp map to their values."""
    data = export(
        workers=4,
        workers_pinned=True,
        workers_reason="pinned",
        workers_since=NOW.isoformat(),
    )
    view = parse_export(data, NOW)
    assert view.workers == 4
    assert view.workers_pinned is True
    assert view.workers_reason == "pinned"
    assert view.workers_since == NOW


# ── Old exports without worker settings ────────────────────────────────────


def test_old_export_without_worker_fields() -> None:
    """Unknown old exports without the three fields expose None on all three."""
    data = export()
    data.pop("workers_pinned", None)
    data.pop("workers_reason", None)
    data.pop("workers_since", None)
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None
    assert view.workers_since is None


# ── Valid False and default reason ─────────────────────────────────────────


def test_workers_pinned_false_and_default_reason() -> None:
    """A valid False and 'default' stay False and 'default'."""
    data = export(
        workers=2,
        workers_pinned=False,
        workers_reason="default",
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is False
    assert view.workers_reason == "default"


# ── Invalid reason values ──────────────────────────────────────────────────


def test_invalid_reason_private_sentinel() -> None:
    """An invalid reason like 'PRIVATE SENTINEL' yields None and is absent from JSON."""
    data = export(
        workers=2,
        workers_pinned=True,
        workers_reason="PRIVATE SENTINEL",
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None
    assert "PRIVATE SENTINEL" not in view.model_dump_json()


def test_invalid_reason_list() -> None:
    """A list as workers_reason yields None and is absent from JSON."""
    data = export(
        workers=2,
        workers_pinned=True,
        workers_reason=["LIST_MARKER_OAK", "LIST_MARKER_PINE"],
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None
    assert "LIST_MARKER_OAK" not in view.model_dump_json()
    assert "LIST_MARKER_PINE" not in view.model_dump_json()


def test_invalid_reason_mapping() -> None:
    """A mapping as workers_reason yields None and is absent from JSON."""
    data = export(
        workers=2,
        workers_pinned=True,
        workers_reason={"LIST_MARKER_MAP_KEY": "LIST_MARKER_MAP_VALUE"},
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None
    assert "LIST_MARKER_MAP_KEY" not in view.model_dump_json()
    assert "LIST_MARKER_MAP_VALUE" not in view.model_dump_json()


# ── Invalid pinned types ───────────────────────────────────────────────────


def test_invalid_pinned_int_1() -> None:
    """An int 1 for workers_pinned yields None."""
    data = export(
        workers=2,
        workers_reason="pinned",
        workers_pinned=1,
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None


def test_invalid_pinned_int_0() -> None:
    """An int 0 for workers_pinned yields None."""
    data = export(
        workers=2,
        workers_reason="pinned",
        workers_pinned=0,
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None


def test_invalid_pinned_string_false() -> None:
    """The string 'false' for workers_pinned yields None."""
    data = export(
        workers=2,
        workers_reason="pinned",
        workers_pinned="false",
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None


def test_invalid_pinned_list() -> None:
    """A list for workers_pinned yields None."""
    data = export(
        workers=2,
        workers_reason="pinned",
        workers_pinned=[],
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None


def test_invalid_pinned_dict() -> None:
    """A dict for workers_pinned yields None."""
    data = export(
        workers=2,
        workers_reason="pinned",
        workers_pinned={},
    )
    view = parse_export(data, NOW)
    assert view.workers_pinned is None
    assert view.workers_reason is None


# ── Invalid timestamp ──────────────────────────────────────────────────────


def test_invalid_timestamp() -> None:
    """An invalid timestamp for workers_since yields None."""
    data = export(
        workers=2,
        workers_pinned=True,
        workers_reason="pinned",
        workers_since="not-a-date",
    )
    view = parse_export(data, NOW)
    assert view.workers_since is None


def test_invalid_timestamp_none() -> None:
    """None as workers_since yields None."""
    data = export(
        workers=2,
        workers_pinned=True,
        workers_reason="pinned",
        workers_since=None,
    )
    view = parse_export(data, NOW)
    assert view.workers_since is None


# ── Actual count still follows the usual fallback ──────────────────────────


def test_workers_count_fallback_unchanged() -> None:
    """Actual worker count still follows the usual fallback rules."""
    data = export()
    view = parse_export(data, NOW)
    assert view.workers == 2
    data = export(workers=4)
    view = parse_export(data, NOW)
    assert view.workers == 4
