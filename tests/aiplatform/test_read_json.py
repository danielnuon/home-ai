"""Tests for read_json."""

from aiplatform.operations.service import read_json


def test_missing_file(tmp_path):
    """A file that isn't there gives {}."""
    result = read_json(tmp_path / "nonexistent.json")
    assert result == {}


def test_valid_object(tmp_path):
    """A file with {"a": 1} gives {"a": 1}."""
    path = tmp_path / "valid.json"
    path.write_text('{"a": 1}')
    result = read_json(path)
    assert result == {"a": 1}


def test_json_array(tmp_path):
    """A file with [1] (JSON, but no object) gives {}."""
    path = tmp_path / "array.json"
    path.write_text("[1]")
    result = read_json(path)
    assert result == {}


def test_broken_json(tmp_path):
    """A file with { (broken JSON) gives {}."""
    path = tmp_path / "broken.json"
    path.write_text("{")
    result = read_json(path)
    assert result == {}


def test_empty_file(tmp_path):
    """An empty file gives {}."""
    path = tmp_path / "empty.json"
    path.write_text("")
    result = read_json(path)
    assert result == {}
