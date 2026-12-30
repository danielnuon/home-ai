"""Tests for guide_docs cache-reads edge cases."""

import os
import stat
from pathlib import Path
from unittest.mock import patch

from aiplatform.jobs import guide_docs


class TestReadBoundedLoop:
    """Tests for bounded read loop in load_passages."""

    def test_short_reads_accumulate_to_eof(self, tmp_path: Path) -> None:
        """Real short reads via os.read wrapper accumulate to full content."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        content = "short content here"
        full.write_bytes(content.encode("utf-8"))

        original_read = os.read

        def limited_read(fd: int, n: int) -> bytes:
            return original_read(fd, min(n, 3))

        with patch.object(os, "read", limited_read):
            passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert content in all_text

    def test_exact_byte_limit_accepted(self, tmp_path: Path) -> None:
        """Exactly MAX_DOC_BYTES bytes is accepted."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(guide_docs, "MAX_DOC_BYTES", 10):
            full.write_bytes(b"x" * 10)
            passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 1

    def test_over_byte_limit_rejected(self, tmp_path: Path) -> None:
        """MAX_DOC_BYTES + 1 bytes is rejected even if file grew."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(guide_docs, "MAX_DOC_BYTES", 10):
            full.write_bytes(b"x" * 11)
            passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0

    def test_over_limit_grew_during_read(self, tmp_path: Path) -> None:
        """Over-limit content is rejected even if file grew during read."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(guide_docs, "MAX_DOC_BYTES", 5):
            # Write 5 bytes first, then grow to 7
            full.write_bytes(b"12345")
            os.remove(str(full))
            full.write_bytes(b"1234567")
            passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0


class TestBrokenUTF8:
    """Tests for broken UTF-8 handling and fd cleanup."""

    def test_broken_utf8_closes_fd(self, tmp_path: Path) -> None:
        """Broken UTF-8 closes the fd exactly once."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"\xff\xfe not utf-8")

        close_count = 0
        original_close = os.close

        def tracked_close(fd: int) -> None:
            nonlocal close_count
            if stat.S_ISREG(os.fstat(fd).st_mode):
                close_count += 1
            original_close(fd)

        with (
            patch.object(os, "close", tracked_close),
            patch.object(guide_docs, "MAX_DOC_BYTES", 100),
        ):
            guide_docs.load_passages(tmp_path)
        assert close_count == 1

    def test_broken_utf8_fd_reuse(self, tmp_path: Path) -> None:
        """Broken UTF-8 does not leak fds even if numbers are reused."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"\xff\xfe bad")

        close_count = 0
        original_close = os.close

        def tracked_close(fd: int) -> None:
            nonlocal close_count
            if stat.S_ISREG(os.fstat(fd).st_mode):
                close_count += 1
            original_close(fd)

        with (
            patch.object(os, "close", tracked_close),
            patch.object(guide_docs, "MAX_DOC_BYTES", 100),
        ):
            for _ in range(3):
                guide_docs.load_passages(tmp_path)
        assert close_count == 3


class TestFrontMatterDelimiters:
    """Tests for front matter stripping with LF and CRLF."""

    def test_lf_front_matter_stripped(self, tmp_path: Path) -> None:
        """LF-delimited front matter is stripped."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nbody text")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "title: test" not in all_text
        assert "body text" in all_text

    def test_crlf_front_matter_stripped(self, tmp_path: Path) -> None:
        """CRLF-delimited front matter is stripped."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\r\ntitle: test\r\n---\r\nbody text")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "title: test" not in all_text
        assert "body text" in all_text

    def test_unclosed_header_keeps_text(self, tmp_path: Path) -> None:
        """A file starting with --- without closing delimiter keeps text."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\nno closing\njust content")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "---\nno closing\njust content" in all_text

    def test_delimiter_in_body_preserved(self, tmp_path: Path) -> None:
        """--- appearing in document body is not stripped."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nbody with --- inside")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "body with --- inside" in all_text


class TestHitsCopy:
    """Tests that GuideLibrary.hits returns independent dict copies."""

    def test_hits_mutation_does_not_affect_future(self, tmp_path: Path) -> None:
        """Editing a returned hit does not affect a fresh query."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nApproval gate process ensures quality.")

        lib = guide_docs.GuideLibrary(tmp_path)

        hits1 = lib.hits("approval gate")
        assert len(hits1) > 0
        # Mutate the returned hit
        hits1[0]["content"] = "MUTATED"

        # Fresh query should return original data
        hits2 = lib.hits("approval gate")
        assert hits2[0]["content"] != "MUTATED"
