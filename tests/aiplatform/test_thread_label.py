"""Tests for thread_label."""

from aiplatform.pipeline_engine.detail import thread_label

THREAD = {"id": 214, "kind": "case", "title": "T", "data_class": "restricted"}


def test_restricted_thread_at_full_gives_title():
    """A restricted thread at full gives its title."""
    assert thread_label(THREAD, "full") == "T"


def test_restricted_thread_at_summary_gives_case_number():
    """The same thread at summary gives 'Case 214'."""
    assert thread_label(THREAD, "summary") == "Case 214"


def test_restricted_tax_case_at_summary_gives_tax_case_number():
    """With kind 'tax_case' it gives 'Tax case 214'."""
    thread = {**THREAD, "kind": "tax_case"}
    assert thread_label(thread, "summary") == "Tax case 214"


def test_restricted_thread_at_counts_gives_description():
    """The same thread at counts gives 'a restricted thread'."""
    assert thread_label(THREAD, "counts") == "a restricted thread"


def test_public_thread_at_counts_gives_title():
    """A public thread at counts gives its title."""
    thread = {**THREAD, "data_class": "public"}
    assert thread_label(thread, "counts") == "T"


def test_empty_title_at_full_gives_id():
    """An empty title at full gives the id."""
    thread = {**THREAD, "title": ""}
    assert thread_label(thread, "full") == "214"
