"""Tests for build_index in src/aiplatform/wayfinder.py."""

from aiplatform.wayfinder import build_index


def test_simple_file(tmp_path):
    """A file /tmp/test_a.txt containing 'hello world' produces the expected entry."""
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


def test_nonexistent_path_skipped():
    """A non-existent path is silently skipped (no entry in the result)."""
    result = build_index(["/tmp/does_not_exist_xyz.txt"])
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
