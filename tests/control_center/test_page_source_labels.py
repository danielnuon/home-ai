"""Tests for SOURCE_LABELS completeness and format."""

from control_center.page_sources import SOURCE_LABELS, route_sources


def test_all_sources_have_labels() -> None:
    """Every source from route_sources() has a key in SOURCE_LABELS."""
    all_sources = {s for v in route_sources().values() for s in v}
    missing = all_sources - set(SOURCE_LABELS.keys())
    assert not missing, f"Missing labels for: {sorted(missing)}"


def test_no_stale_entries() -> None:
    """Every key in SOURCE_LABELS is a source from route_sources()."""
    all_sources = {s for v in route_sources().values() for s in v}
    stale = set(SOURCE_LABELS.keys()) - all_sources
    assert not stale, f"Stale entries: {sorted(stale)}"


def test_labels_format() -> None:
    """Every label is 1 to 5 words, starts lowercase, and has no '.' or ':'."""
    for source, label in SOURCE_LABELS.items():
        words = label.split()
        assert 1 <= len(words) <= 5, f"{source}: label has {len(words)} words: {label!r}"
        assert label[0].islower(), f"{source}: label does not start lowercase: {label!r}"
        assert "." not in label, f"{source}: label contains '.': {label!r}"
        assert ":" not in label, f"{source}: label contains ':': {label!r}"
