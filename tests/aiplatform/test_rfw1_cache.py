"""Tests for guide_docs cache-reads edge cases."""

import os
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
        """Every fd opened during broken-UTF-8 load is closed exactly once."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"\xff\xfe not utf-8")

        original_open = os.open
        original_close = os.close
        opened: list[int] = []
        closed: list[int] = []

        def tracked_open(*args: object, **kwargs: object) -> int:
            fd = original_open(*args, **kwargs)  # type: ignore[arg-type]
            opened.append(fd)
            return fd

        def tracked_close(fd: int) -> None:
            closed.append(fd)
            original_close(fd)

        with (
            patch.object(os, "open", tracked_open),
            patch.object(os, "close", tracked_close),
            patch.object(guide_docs, "MAX_DOC_BYTES", 100),
        ):
            guide_docs.load_passages(tmp_path)
        assert sorted(opened) == sorted(closed)

    def test_broken_utf8_fd_reuse(self, tmp_path: Path) -> None:
        """Broken UTF-8 does not leak fds across three load_passages calls."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"\xff\xfe bad")

        original_open = os.open
        original_close = os.close
        opened: list[int] = []
        closed: list[int] = []

        def tracked_open(*args: object, **kwargs: object) -> int:
            fd = original_open(*args, **kwargs)  # type: ignore[arg-type]
            opened.append(fd)
            return fd

        def tracked_close(fd: int) -> None:
            closed.append(fd)
            original_close(fd)

        with (
            patch.object(os, "open", tracked_open),
            patch.object(os, "close", tracked_close),
            patch.object(guide_docs, "MAX_DOC_BYTES", 100),
        ):
            for _ in range(3):
                guide_docs.load_passages(tmp_path)
        assert sorted(opened) == sorted(closed)

    def test_all_approved_docs_closes_fds(self, tmp_path: Path) -> None:
        """Every fd opened when all APPROVED docs exist is closed exactly once."""
        # Create all APPROVED documents with valid content
        for label, rel_path in guide_docs.APPROVED:
            full = tmp_path / rel_path
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(f"---\ntitle: {label}\n---\n{label} content here")

        original_open = os.open
        original_close = os.close
        opened: list[int] = []
        closed: list[int] = []

        def tracked_open(*args: object, **kwargs: object) -> int:
            fd = original_open(*args, **kwargs)  # type: ignore[arg-type]
            opened.append(fd)
            return fd

        def tracked_close(fd: int) -> None:
            closed.append(fd)
            original_close(fd)

        with (
            patch.object(os, "open", tracked_open),
            patch.object(os, "close", tracked_close),
        ):
            guide_docs.load_passages(tmp_path)
        assert sorted(opened) == sorted(closed)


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


class TestSymlinkSecurity:
    """Tests for symlink security in load_passages."""

    def test_linked_parent_folder_skipped(self, tmp_path: Path) -> None:
        """A linked parent folder blocks access to the file."""
        # Create a real directory with a valid document
        real_dir = tmp_path / "real_docs" / "spec"
        real_dir.mkdir(parents=True)
        real_file = real_dir / "build-spec-v2.md"
        real_file.write_text("---\ntitle: real\n---\nreal content here")

        # Create the expected path with a symlink in the parent
        # The APPROVED path is "docs/spec/build-spec-v2.md"
        # Create docs/ as a real dir, spec as a symlink to real_docs/spec
        docs_dir = tmp_path / "docs"
        docs_dir.mkdir(parents=True)
        spec_dir = docs_dir / "spec"
        spec_dir.mkdir(parents=True)
        # Remove the real spec dir and replace with symlink
        spec_dir.rmdir()
        os.symlink(real_dir, spec_dir)

        # Opening "docs/spec" with O_NOFOLLOW should fail because it's a symlink
        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "real content here" not in all_text

    def test_linked_root_skipped(self, tmp_path: Path) -> None:
        """A root that is itself a symlink is rejected."""
        # Create a real root with a valid document
        real_root = tmp_path / "real_root"
        real_doc = real_root / "docs" / "spec" / "build-spec-v2.md"
        real_doc.parent.mkdir(parents=True)
        real_doc.write_text("---\ntitle: real\n---\nreal content here")

        # Create a symlink root pointing to real_root
        linked_root = tmp_path / "linked_root"
        os.symlink(real_root, linked_root)

        # Opening the symlink root with O_NOFOLLOW should fail
        passages = guide_docs.load_passages(linked_root)
        assert len(passages) == 0

    def test_hard_linked_file_skipped(self, tmp_path: Path) -> None:
        """A hard-linked file is rejected (st_nlink > 1)."""
        # Create a file at the approved path
        real_file = tmp_path / "docs" / "spec" / "build-spec-v2.md"
        real_file.parent.mkdir(parents=True)
        real_file.write_text("---\ntitle: real\n---\nreal content here")

        # Create a hard link to the same file at another path
        # os.link creates a new name pointing to the same inode
        other_file = tmp_path / "other.md"
        os.link(str(real_file), str(other_file))

        # Now build-spec-v2.md has st_nlink == 2
        # It should be rejected
        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "real content here" not in all_text
