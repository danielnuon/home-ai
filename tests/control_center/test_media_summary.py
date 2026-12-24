"""Tests for the compact Brain image queue and result views."""

import pytest
from pydantic import ValidationError
from src.control_center.contract.media import MediaItem, MediaOverview, image_overview


def _make_item(
    id: str = "img-1",
    status: str = "queued",
    width: int = 512,
    height: int = 512,
    created: str = "2025-01-01T00:00:00Z",
) -> MediaItem:
    """Build a MediaItem with sensible defaults."""
    return MediaItem(
        id=id,
        status=status,
        width=width,
        height=height,
        created=created,
        started=None,
        finished=None,
    )


class TestMixedStatus:
    """Items with different statuses are split correctly."""

    def test_active_and_history(self):
        """Active queued/running items go to active, rest to history."""
        items = [
            _make_item(id="a", status="queued"),
            _make_item(id="b", status="running"),
            _make_item(id="c", status="done"),
            _make_item(id="d", status="failed"),
            _make_item(id="e", status="cancelled"),
        ]
        overview = image_overview(items)
        assert len(overview.active) == 2
        assert overview.active[0].id == "a"
        assert overview.active[1].id == "b"
        assert len(overview.history) == 3
        assert overview.history[0].id == "c"
        assert overview.history[1].id == "d"
        assert overview.history[2].id == "e"


class TestOrder:
    """Newest-first order is preserved within each group."""

    def test_preserves_relative_order(self):
        """Relative order within active and history groups is preserved."""
        items = [
            _make_item(id="q3", status="queued", created="2025-01-03T00:00:00Z"),
            _make_item(id="d1", status="done", created="2025-01-01T00:00:00Z"),
            _make_item(id="q1", status="queued", created="2025-01-01T00:00:00Z"),
            _make_item(id="d2", status="done", created="2025-01-02T00:00:00Z"),
        ]
        overview = image_overview(items)
        assert [i.id for i in overview.active] == ["q3", "q1"]
        assert [i.id for i in overview.history] == ["d1", "d2"]


class TestOneShotInput:
    """A single item is handled correctly."""

    def test_single_queued(self):
        """A single queued item appears in active."""
        items = [_make_item(id="solo", status="queued")]
        overview = image_overview(items)
        assert len(overview.active) == 1
        assert overview.active[0].id == "solo"
        assert len(overview.history) == 0

    def test_single_done(self):
        """A single done item appears in history."""
        items = [_make_item(id="solo", status="done")]
        overview = image_overview(items)
        assert len(overview.active) == 0
        assert len(overview.history) == 1
        assert overview.history[0].id == "solo"


class TestModelRoundtrip:
    """MediaItem and MediaOverview serialize and deserialize correctly."""

    def test_media_item_roundtrip(self):
        """MediaItem round-trips through model_dump."""
        item = _make_item(id="rt-1", status="running", created="2025-01-01T01:00:00Z")
        data = item.model_dump()
        restored = MediaItem(**data)
        assert restored.id == item.id
        assert restored.status == item.status
        assert restored.started == item.started

    def test_media_overview_roundtrip(self):
        """MediaOverview round-trips through model_dump."""
        items = [
            _make_item(id="a", status="queued"),
            _make_item(id="b", status="done"),
        ]
        overview = image_overview(items)
        data = overview.model_dump()
        restored = MediaOverview(**data)
        assert len(restored.active) == 1
        assert len(restored.history) == 1


class TestExactSerializedKeySet:
    """The serialized dict has exactly the expected keys."""

    def test_media_item_keys(self):
        """MediaItem serializes to exactly the required keys."""
        item = _make_item(id="keys-1")
        data = item.model_dump()
        assert set(data.keys()) == {
            "id",
            "status",
            "width",
            "height",
            "created",
            "started",
            "finished",
        }

    def test_media_overview_keys(self):
        """MediaOverview serializes to exactly active and history."""
        items = [_make_item(id="o-1", status="queued")]
        overview = image_overview(items)
        data = overview.model_dump()
        assert set(data.keys()) == {"active", "history"}


class TestInvalidStatus:
    """Invalid status values are rejected by Pydantic."""

    def test_bad_status(self):
        """Pydantic rejects a status not in the Literal set."""
        with pytest.raises(ValidationError):
            MediaItem(
                id="bad",
                status="invalid",
                width=512,
                height=512,
                created="2025-01-01T00:00:00Z",
            )


class TestDuplicate:
    """Duplicate ids are rejected."""

    def test_duplicate_ids(self):
        """image_overview raises ValueError on duplicate ids."""
        items = [
            _make_item(id="dup", status="queued"),
            _make_item(id="dup", status="done"),
        ]
        with pytest.raises(ValueError, match="duplicate id"):
            image_overview(items)


class TestBlankId:
    """Empty or whitespace-only ids are rejected."""

    def test_empty_id(self):
        """image_overview raises ValueError on an empty id."""
        with pytest.raises(ValueError, match="empty or whitespace-only"):
            image_overview([_make_item(id="")])

    def test_whitespace_id(self):
        """image_overview raises ValueError on a whitespace-only id."""
        with pytest.raises(ValueError, match="empty or whitespace-only"):
            image_overview([_make_item(id="   ")])


class TestZeroDimensions:
    """Dimensions below one are rejected."""

    def test_zero_width(self):
        """image_overview raises ValueError when width is zero."""
        with pytest.raises(ValueError, match="dimensions below one"):
            image_overview([_make_item(id="z", width=0, height=512)])

    def test_zero_height(self):
        """image_overview raises ValueError when height is zero."""
        with pytest.raises(ValueError, match="dimensions below one"):
            image_overview([_make_item(id="z", width=512, height=0)])

    def test_negative_dimensions(self):
        """image_overview raises ValueError when dimensions are negative."""
        with pytest.raises(ValueError, match="dimensions below one"):
            image_overview([_make_item(id="z", width=-1, height=512)])
