"""Tests for build_index in src/aiplatform/wayfinder.py."""

from aiplatform.wayfinder import build_index


def test_simple_file(tmp_path):
    """A file under tmp_path containing 'hello world' produces the expected entry."""
    f = tmp_path / "test_a.txt"
    f.write_text("hello world")
    result = build_index([str(f)])
    assert result == [
        {
            "path": str(f),
            "title": "test_a",
            "content": "hello world",
        }
    ]


def test_content_truncated_at_500(tmp_path):
    """A file with 1000 characters produces a content of exactly 500 characters."""
    f = tmp_path / "big.txt"
    f.write_text("x" * 1000)
    result = build_index([str(f)])
    assert len(result) == 1
    assert len(result[0]["content"]) == 500


def test_nonexistent_path_skipped(tmp_path):
    """A non-existent path is silently skipped (no entry in the result)."""
    result = build_index([str(tmp_path / "does_not_exist_xyz.txt")])
    assert result == []


def test_empty_paths():
    """An empty list of paths produces []."""
    result = build_index([])
    assert result == []


def test_two_files_two_entries(tmp_path):
    """Two files produce two entries in the same order as the input."""
    f1 = tmp_path / "file_a.txt"
    f1.write_text("aaa")
    f2 = tmp_path / "file_b.txt"
    f2.write_text("bbb")
    result = build_index([str(f1), str(f2)])
    assert len(result) == 2
    assert result[0]["title"] == "file_a"
    assert result[1]["title"] == "file_b"


def test_directory_skipped(tmp_path):
    """A directory path is silently skipped (OSError)."""
    result = build_index([str(tmp_path)])
    assert result == []


def test_invalid_utf8_then_valid(tmp_path):
    """An invalid UTF-8 file followed by a valid UTF-8 file >500 chars.

    The invalid file is skipped, and only the valid file appears in the result
    with its first 500 characters.
    """
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"\xff\xfe\x00\x00")
    good = tmp_path / "good.txt"
    good.write_text("a" * 1000)
    result = build_index([str(bad), str(good)])
    assert len(result) == 1
    assert result[0]["path"] == str(good)
    assert result[0]["title"] == "good"
    assert len(result[0]["content"]) == 500
    assert result[0]["content"] == "a" * 500


def test_unicode_500_chars(tmp_path):
    """A file with 500 non-ASCII chars and a distinct suffix verifies exactly 500 chars."""
    suffix = "_unicodé_500"
    f = tmp_path / f"unicode{suffix}"
    f.write_text("é" * 500)
    result = build_index([str(f)])
    assert len(result) == 1
    assert result[0]["content"] == "é" * 500
    assert len(result[0]["content"]) == 500
