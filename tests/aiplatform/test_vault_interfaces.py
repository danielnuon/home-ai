"""Pins the vault interfaces that queued local-agent tasks fill in (spec v2 section 7).

Queue tasks write function bodies in ``vault/notes.py`` only. The docstrings there are the
contract, and ``vault/layout.py`` is security code Claude wrote: both are pinned so a task
that rewrites them fails in the queue. Changing them on purpose is Claude's job: update the
pins in the same change (run ``ruff format`` first; the layout pin is its exact source).
"""

import dataclasses
import hashlib
import importlib
import inspect
import re

import pytest

from aiplatform.vault import index, layout, notes

DOCSTRINGS = {
    "split_front_matter": "e3cb398aa00cfe7d",
    "checklist": "7292d151b8473546",
    "parse_note": "538eac63664e4159",
    "Note": "0cd2dfbb8ffa9f95",
    "Task": "9ad7f67aba8a83fc",
    "NoteError": "427015b9af94b40e",
}
CONSTANTS = {
    "TYPES": "1c65009df19a0467",
    "STATUSES": "1c6d7675614848cc",
    "FIELDS": "98087299a35d0b01",
    "MAX_NOTE_BYTES": "6cce36d9f8a9e151",
    "MAX_VALUE_CHARS": "0604cd3138feed20",
    "MAX_LEAD_DAYS": "600b4cdf20cc06a7",
    "PRIORITIES": "dfd5726d86ed2c8b",
}
LAYOUT_SOURCE = "d7bd279919d500db"


def _digest(value: object) -> str:
    """The pin digest of a value."""
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(DOCSTRINGS))
def test_notes_docstrings_are_unchanged(name: str) -> None:
    """A task writes bodies only; the contract in each docstring stays Claude's."""
    assert _digest(inspect.getdoc(getattr(notes, name)) or "") == DOCSTRINGS[name]


@pytest.mark.parametrize("name", sorted(CONSTANTS))
def test_notes_constants_are_unchanged(name: str) -> None:
    """The front matter vocabulary and limits stay as spec v2 7.2 set them."""
    assert _digest(repr(getattr(notes, name))) == CONSTANTS[name]


def test_note_shapes_are_unchanged() -> None:
    """The indexer relies on these fields, in this order."""
    assert [f.name for f in dataclasses.fields(notes.Task)] == ["text", "done", "line"]
    assert [f.name for f in dataclasses.fields(notes.Note)] == [
        "rel", "cls", "type", "title", "area", "status", "due", "next_action", "repeat",
        "lead_days", "asset", "priority", "updated", "tasks",
    ]  # fmt: skip
    assert issubclass(notes.NoteError, ValueError)


def test_layout_source_is_unchanged() -> None:
    """The safe-path code is Claude's; a queue task must not edit it."""
    assert _digest(inspect.getsource(layout)) == LAYOUT_SOURCE


def test_notes_is_still_a_closed_parser() -> None:
    """The note parser imports no YAML library and runs nothing it reads."""
    source = inspect.getsource(notes)
    assert not re.search(r"\bimport\s+yaml|\byaml\.|ruamel", source)
    for banned in (r"(?<![\w.])eval\(", r"(?<![\w.])exec\(", r"(?<![\w.])compile\(",
                   "importlib", "__import__", "subprocess", "pickle"):  # fmt: skip
        assert not re.search(banned, source), banned


INDEX_DOCSTRINGS = {
    "Index.upsert": "98c83d8e5b284e01",
    "Index.remove": "801d12ed632db3fd",
    "Index.problem": "319ea937bdf2d13f",
    "Index.search": "4c24b10fb867af7a",
    "Hit": "971639a0c1531ec6",
}
INDEX_CONSTANTS = {
    "SCHEMA": "c3cb1eaaa5f97851",
    "MAX_QUERY_TERMS": "2c624232cdd22177",
    "MAX_RESULTS": "1a6562590ef19d10",
}


@pytest.mark.parametrize("name", sorted(INDEX_DOCSTRINGS))
def test_index_docstrings_are_unchanged(name: str) -> None:
    """Queue tasks vi1-vi3 write method bodies only; the contracts stay Claude's."""
    obj: object = index
    for part in name.split("."):
        obj = getattr(obj, part)
    assert _digest(inspect.getdoc(obj) or "") == INDEX_DOCSTRINGS[name]


@pytest.mark.parametrize("name", sorted(INDEX_CONSTANTS))
def test_index_constants_are_unchanged(name: str) -> None:
    """The schema and search limits stay as Claude set them."""
    assert _digest(repr(getattr(index, name))) == INDEX_CONSTANTS[name]


def test_index_migrate_is_unchanged() -> None:
    """migrate() runs SCHEMA, then adds the digest column if missing."""
    source = inspect.getsource(index.Index.migrate)
    assert "self.conn.executescript(SCHEMA)" in source
    assert "PRAGMA table_info(notes)" in source


MODULE_CONTRACTS = {
    "rollup": "750c677844e33626",
    "migrate": "d5efa49309c232aa",
    "scan": "cfe2180183b0e15a",
}
"""Digest of every public docstring, signature and UPPER constant in each module."""


def _contract(module: object) -> str:
    """The module's public contract as one digest."""
    parts = []
    for name, obj in sorted(vars(module).items()):
        if name.startswith("_"):
            continue
        own = getattr(obj, "__module__", None) == getattr(module, "__name__", "")
        if own and (inspect.isfunction(obj) or inspect.isclass(obj)):
            parts.append(name + ":" + (inspect.getdoc(obj) or ""))
            if inspect.isfunction(obj):
                parts.append(",".join(inspect.signature(obj).parameters))  # names only
        elif name.isupper():
            parts.append(name + "=" + repr(obj))
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(MODULE_CONTRACTS))
def test_vault_module_contracts_are_unchanged(name: str) -> None:
    """Queue tasks vr*, vm* and vs1 write bodies only; contracts and constants stay Claude's."""
    module = importlib.import_module(f"aiplatform.vault.{name}")
    assert _contract(module) == MODULE_CONTRACTS[name]


def test_scan_reads_only_through_open_note() -> None:
    """The scanner never opens a path itself: open_note is the only way in."""
    source = inspect.getsource(importlib.import_module("aiplatform.vault.scan"))
    for banned in (r"(?<![\w.])open\(", r"\.read_text\(", r"\.read_bytes\(", r"os\.open\("):
        assert not re.search(banned, source), banned
