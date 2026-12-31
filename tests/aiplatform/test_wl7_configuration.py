"""Tests for web lookup configuration loading (task wl7)."""

import json
from pathlib import Path

from aiplatform.web_lookup.service import load_config


def test_missing_file_returns_empty_search_off(tmp_path: Path) -> None:
    """A missing config file returns ('', True, False)."""
    path = tmp_path / "missing.json"
    result = load_config(path)
    assert result == ("", True, False)


def test_valid_config_version_1(tmp_path: Path) -> None:
    """A valid version-1 config returns the correct values."""
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": True,
                "town_in_searches": False,
            }
        )
    )
    result = load_config(path)
    assert result == ("Oxford", True, False)


def test_valid_config_without_town_in_searches(tmp_path: Path) -> None:
    """A valid config without town_in_searches defaults to False."""
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("Oxford", True, False)


def test_valid_config_with_town_in_searches_true(tmp_path: Path) -> None:
    """A valid config with town_in_searches true returns it."""
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": False,
                "town_in_searches": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("Oxford", False, True)


def test_empty_home_place(tmp_path: Path) -> None:
    """An empty home_place is accepted."""
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "",
                "search": False,
                "town_in_searches": False,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_home_place_60_characters(tmp_path: Path) -> None:
    """A home_place of exactly 60 characters is accepted."""
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "a" * 60,
                "search": True,
                "town_in_searches": False,
            }
        )
    )
    result = load_config(path)
    assert result == ("a" * 60, True, False)


def test_broken_json_syntax(tmp_path: Path) -> None:
    """Broken JSON syntax gives ('', False, False)."""
    path = tmp_path / "broken.json"
    path.write_text("{invalid json")
    result = load_config(path)
    assert result == ("", False, False)


def test_invalid_utf8(tmp_path: Path) -> None:
    """Invalid UTF-8 gives ('', False, False)."""
    path = tmp_path / "invalid.json"
    path.write_bytes(b"\xff\xfe{invalid}")
    result = load_config(path)
    assert result == ("", False, False)


def test_json_array_instead_of_object(tmp_path: Path) -> None:
    """A JSON array instead of object gives ('', False, False)."""
    path = tmp_path / "array.json"
    path.write_text(json.dumps([1, 2, 3]))
    result = load_config(path)
    assert result == ("", False, False)


def test_missing_version_key(tmp_path: Path) -> None:
    """Missing version key gives ('', False, False)."""
    path = tmp_path / "missing_version.json"
    path.write_text(
        json.dumps(
            {
                "home_place": "Oxford",
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_missing_home_place_key(tmp_path: Path) -> None:
    """Missing home_place key gives ('', False, False)."""
    path = tmp_path / "missing_home.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_missing_search_key(tmp_path: Path) -> None:
    """Missing search key gives ('', False, False)."""
    path = tmp_path / "missing_search.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_version_is_true_not_one(tmp_path: Path) -> None:
    """version as boolean true gives ('', False, False)."""
    path = tmp_path / "bad_version.json"
    path.write_text(
        json.dumps(
            {
                "version": True,
                "home_place": "Oxford",
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_version_is_float_one_point_zero(tmp_path: Path) -> None:
    """version as 1.0 gives ('', False, False)."""
    path = tmp_path / "bad_version.json"
    path.write_text(
        json.dumps(
            {
                "version": 1.0,
                "home_place": "Oxford",
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_version_is_two(tmp_path: Path) -> None:
    """version 2 gives ('', False, False)."""
    path = tmp_path / "bad_version.json"
    path.write_text(
        json.dumps(
            {
                "version": 2,
                "home_place": "Oxford",
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_numeric_home_place(tmp_path: Path) -> None:
    """Numeric home_place gives ('', False, False)."""
    path = tmp_path / "bad_home.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": 42,
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_home_place_61_characters(tmp_path: Path) -> None:
    """A home_place of 61 characters gives ('', False, False)."""
    path = tmp_path / "bad_home.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "a" * 61,
                "search": True,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_string_search_value(tmp_path: Path) -> None:
    """String search value gives ('', False, False)."""
    path = tmp_path / "bad_search.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": "yes",
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_numeric_search_flag(tmp_path: Path) -> None:
    """Numeric search value gives ('', False, False)."""
    path = tmp_path / "bad_search.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": 1,
            }
        )
    )
    result = load_config(path)
    assert result == ("", False, False)


def test_duplicate_search_keys_in_raw_json(tmp_path: Path) -> None:
    """Duplicate search keys in raw JSON gives ('', False, False)."""
    path = tmp_path / "duplicate.json"
    path.write_text('{"version": 1, "home_place": "Oxford", "search": true, "search": false}')
    result = load_config(path)
    assert result == ("", False, False)


def test_symlink_to_good_config(tmp_path: Path) -> None:
    """A symlink to an otherwise good temporary JSON file works."""
    real_file = tmp_path / "real_config.json"
    real_file.write_text(
        json.dumps(
            {
                "version": 1,
                "home_place": "Oxford",
                "search": True,
                "town_in_searches": True,
            }
        )
    )
    link_path = tmp_path / "link_config.json"
    link_path.symlink_to(real_file)
    result = load_config(link_path)
    assert result == ("Oxford", True, True)
