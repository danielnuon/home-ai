"""Tests for guide_docs: load_passages and GuideLibrary."""

import os
import threading
import time
from pathlib import Path
from unittest.mock import patch

from aiplatform.jobs import guide_docs


class TestLoadPassages:
    """Tests for the load_passages function."""

    def test_passages_order_and_labels(self, tmp_path: Path) -> None:
        """Passages come in APPROVED order with the right labels."""
        for _label, rel_path in guide_docs.APPROVED:
            full = tmp_path / rel_path
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text("---\ntitle: test\n---\nHello world content")

        passages = guide_docs.load_passages(tmp_path)

        seen_labels: list[str] = []
        for p in passages:
            lbl = p["title"].split(" #")[0]
            if lbl not in seen_labels:
                seen_labels.append(lbl)
        expected_labels = [label for label, _ in guide_docs.APPROVED]
        assert seen_labels == expected_labels

    def test_front_matter_stripped(self, tmp_path: Path) -> None:
        """Front matter is gone from loaded passages."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\nid: DESIGN-0004\ntitle: Build spec\n---\nActual content here")

        passages = guide_docs.load_passages(tmp_path)
        for p in passages:
            assert "id: DESIGN-0004" not in p["content"]
            assert "title: Build spec" not in p["content"]
            assert "Actual content here" in p["content"]

    def test_unclosed_front_matter_keeps_text(self, tmp_path: Path) -> None:
        """A file that starts with --- and never closes it keeps its text."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\nno closing delimiter\njust content")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "no closing delimiter" in all_text

    def test_missing_file_skipped(self, tmp_path: Path) -> None:
        """A missing file is skipped."""
        passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0

    def test_symlink_skipped(self, tmp_path: Path) -> None:
        """A symlink is skipped."""
        real_file = tmp_path / "real.md"
        real_file.write_text("real content")
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.symlink_to(real_file)

        passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0

    def test_fifo_skipped_no_hang(self, tmp_path: Path) -> None:
        """A FIFO is skipped and does not hang."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        os.mkfifo(str(full))

        start = time.monotonic()
        passages = guide_docs.load_passages(tmp_path)
        elapsed = time.monotonic() - start
        assert elapsed < 5.0
        assert len(passages) == 0

    def test_over_size_file_skipped(self, tmp_path: Path) -> None:
        """An over-size file is skipped."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"x" * (guide_docs.MAX_DOC_BYTES + 1))

        passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0

    def test_broken_utf8_skipped(self, tmp_path: Path) -> None:
        """Broken UTF-8 is skipped."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(b"---\ntitle: test\n---\xff\xfe broken utf8")

        passages = guide_docs.load_passages(tmp_path)
        assert len(passages) == 0

    def test_unlisted_file_not_in_passages(self, tmp_path: Path) -> None:
        """An unlisted file in docs/ never appears."""
        unlisted = tmp_path / "docs" / "other.md"
        unlisted.parent.mkdir(parents=True, exist_ok=True)
        unlisted.write_text("secret content")

        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\napproved content")

        passages = guide_docs.load_passages(tmp_path)
        all_text = "".join(p["content"] for p in passages)
        assert "secret content" not in all_text

    def test_some_files_load_others_skip(self, tmp_path: Path) -> None:
        """A missing file among valid ones is skipped; others load."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nfirst file content")

        passages = guide_docs.load_passages(tmp_path)
        assert len(passages) > 0
        all_text = "".join(p["content"] for p in passages)
        assert "first file content" in all_text


class TestGuideLibrary:
    """Tests for the GuideLibrary class."""

    def test_hits_ranking_approval_gate(self, tmp_path: Path) -> None:
        """'How does the approval gate work?' ranks a passage with 'approval gate' first."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(
            "---\ntitle: test\n---\nThis document covers the approval gate process. The gate ensures quality."
        )

        lib = guide_docs.GuideLibrary(tmp_path)
        hits = lib.hits("How does the approval gate work?")
        assert len(hits) > 0
        first_content = hits[0]["content"].lower()
        assert "approval gate" in first_content

    def test_hits_stop_words_give_none(self, tmp_path: Path) -> None:
        """'how does this' gives none."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nsome content here")

        lib = guide_docs.GuideLibrary(tmp_path)
        hits = lib.hits("how does this")
        assert len(hits) == 0

    def test_hits_empty_query(self, tmp_path: Path) -> None:
        """An empty query gives no hits."""
        lib = guide_docs.GuideLibrary(tmp_path)
        hits = lib.hits("")
        assert len(hits) == 0

    def test_hits_with_custom_k(self, tmp_path: Path) -> None:
        """Hits respects the k parameter."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(
            "---\ntitle: test\n---\ncontent with many words like approval and gate and process"
        )

        lib = guide_docs.GuideLibrary(tmp_path)
        hits = lib.hits("approval gate process", k=1)
        assert len(hits) == 1

    def test_concurrent_loads_once(self, tmp_path: Path) -> None:
        """Two threads that ask at once load the files once (count the opens)."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nconcurrent test content")

        call_count = 0
        call_lock = threading.Lock()
        original_open = os.open

        def counting_open(path: str, flags: int, *args, **kwargs) -> int:
            nonlocal call_count
            if "build-spec-v2.md" in path:
                with call_lock:
                    call_count += 1
            return original_open(path, flags, *args, **kwargs)

        with patch.object(guide_docs.os, "open", counting_open):
            lib = guide_docs.GuideLibrary(tmp_path)
            results: list[list[dict[str, str]]] = []
            errors: list[Exception] = []

            def worker() -> None:
                try:
                    hits = lib.hits("concurrent test")
                    results.append(hits)
                except (OSError, ValueError) as e:
                    errors.append(e)

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        assert not errors
        assert len(results) == 4
        for r in results:
            assert len(r) > 0
        assert call_count == 1

    def test_hits_with_numbers(self, tmp_path: Path) -> None:
        """Query with numbers is handled correctly."""
        rel_path = "docs/spec/build-spec-v2.md"
        full = tmp_path / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text("---\ntitle: test\n---\nBuild version two point zero is the latest version")

        lib = guide_docs.GuideLibrary(tmp_path)
        hits = lib.hits("build version two")
        assert len(hits) > 0


class TestApprovedPathsExist:
    """Verify every APPROVED path exists in the repository."""

    def test_all_approved_paths_exist(self) -> None:
        """Every APPROVED path exists in the repository."""
        repo_root = Path(__file__).parent.parent.parent
        for label, rel_path in guide_docs.APPROVED:
            full_path = repo_root / rel_path
            assert full_path.exists(), f"Approved path '{rel_path}' for '{label}' does not exist"
            assert full_path.is_file(), f"Approved path '{rel_path}' for '{label}' is not a file"
