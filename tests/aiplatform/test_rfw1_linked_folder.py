"""RED path-boundary tests for guide_docs.load_passages against symlinked directories.

Ensures the loader refuses to follow directory symlinks to unapproved files
and that approved documents outside symlinks still load correctly.
"""

from pathlib import Path

from aiplatform.jobs import guide_docs


class TestLinkedDirectoryRejection:
    """Tests that directory symlinks are not followed."""

    def test_linked_docs_directory_skipped(self, tmp_path: Path) -> None:
        """A directory symlink under docs/ pointing at an approved file is skipped."""
        # Create a foreign sibling directory with an approved file
        sibling = tmp_path / "sibling"
        sibling.mkdir()
        sibling_spec = sibling / "spec"
        sibling_spec.mkdir()
        sibling_spec.joinpath("build-spec-v2.md").write_text(
            "---\ntitle: Build spec\n---\nRed sentinel: linked-dir-content"
        )

        # Create a symlink from docs/spec under the root pointing to sibling/spec
        docs_root = tmp_path / "docs"
        docs_root.mkdir()
        docs_root.joinpath("STATUS.md").write_text("---\ntitle: Status\n---\nReal status content")
        docs_root.joinpath("INFRASTRUCTURE.md").write_text(
            "---\ntitle: Infrastructure\n---\nReal infra content"
        )

        # Symlink docs/spec -> sibling/spec (foreign sibling)
        docs_root.joinpath("spec").symlink_to(sibling_spec)

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        # "Build spec" should be skipped because docs/spec is a symlink
        assert "Build spec" not in labels
        # Unlinked approved files should still load
        assert "Status" in labels
        assert "Infrastructure" in labels

    def test_linked_docs_spec_skipped(self, tmp_path: Path) -> None:
        """A symlink from docs/spec to a foreign directory skips approved files within."""
        foreign = tmp_path / "foreign"
        foreign.mkdir()
        foreign.joinpath("pivot-plan.md").write_text(
            "---\ntitle: Pivot plan\n---\nForeign sentinel: linked-spec-content"
        )

        docs_root = tmp_path / "docs"
        docs_root.mkdir()
        docs_root.joinpath("spec").symlink_to(foreign)
        docs_root.joinpath("STATUS.md").write_text("---\ntitle: Status\n---\nReal status content")

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        assert "Pivot plan" not in labels
        assert "Status" in labels

    def test_linked_docs_engineering_skipped(self, tmp_path: Path) -> None:
        """A symlink from docs/engineering to a foreign directory skips approved files."""
        foreign = tmp_path / "foreign"
        foreign.mkdir()
        foreign.joinpath("onboarding.md").write_text(
            "---\ntitle: Onboarding\n---\nForeign sentinel: linked-eng-content"
        )

        docs_root = tmp_path / "docs"
        docs_root.mkdir()
        docs_root.joinpath("engineering").symlink_to(foreign)
        docs_root.joinpath("STATUS.md").write_text("---\ntitle: Status\n---\nReal status content")

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        assert "Onboarding" not in labels
        assert "Status" in labels

    def test_unlinked_approved_document_still_loads(self, tmp_path: Path) -> None:
        """When one subdirectory is linked, an unlinked approved document loads with exact label and text."""
        foreign = tmp_path / "foreign"
        foreign.mkdir()
        foreign_spec = foreign / "spec"
        foreign_spec.mkdir()
        foreign_spec.joinpath("build-spec-v2.md").write_text(
            "---\ntitle: Build spec\n---\nForeign sentinel: linked-dir-content"
        )

        docs_root = tmp_path / "docs"
        docs_root.mkdir()
        docs_root.joinpath("spec").symlink_to(foreign_spec)
        # Keep an unlinked approved document in docs/
        docs_root.joinpath("STATUS.md").write_text(
            "---\nid: STATUS-0001\ntitle: Status\n---\nApproved status text here"
        )
        docs_root.joinpath("INFRASTRUCTURE.md").write_text(
            "---\ntitle: Infrastructure\n---\nApproved infra text here"
        )

        passages = guide_docs.load_passages(tmp_path)

        # Find the Status passage
        status_passages = [p for p in passages if p["title"].startswith("Status")]
        assert len(status_passages) == 1
        assert "Approved status text here" in status_passages[0]["content"]
        assert "id: STATUS-0001" not in status_passages[0]["content"]

    def test_unlisted_directory_link_rejected(self, tmp_path: Path) -> None:
        """A symlink to a different unlisted directory inside the root is rejected."""
        docs_root = tmp_path / "docs"
        docs_root.mkdir()

        # Create an unlisted directory with a file
        unlisted = docs_root / "unlisted"
        unlisted.mkdir()
        unlisted.joinpath("secret.md").write_text(
            "---\ntitle: Secret\n---\nUnlisted sentinel: should-not-load"
        )

        # Create a symlink pointing to the unlisted directory
        docs_root.joinpath("unlisted-link").symlink_to(unlisted)

        # Also create an approved file that loads normally
        docs_root.joinpath("STATUS.md").write_text("---\ntitle: Status\n---\nReal status content")

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        # The unlisted file should not appear (it is not in APPROVED)
        assert "Secret" not in labels
        # But the approved file should load
        assert "Status" in labels

    def test_valid_tree_loads_all(self, tmp_path: Path) -> None:
        """A valid tree with no symlinks loads all approved documents."""
        docs_root = tmp_path / "docs"
        docs_root.mkdir()

        for label, rel_path in guide_docs.APPROVED:
            full = docs_root / rel_path
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(f"---\ntitle: {label}\n---\nContent for {label}")

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        expected_labels = [label for label, _ in guide_docs.APPROVED]
        assert labels == expected_labels

    def test_file_symlink_rejected(self, tmp_path: Path) -> None:
        """A symlink to a file directly is rejected by O_NOFOLLOW."""
        docs_root = tmp_path / "docs"
        docs_root.mkdir()

        # Create the actual file in a different location
        real_file = tmp_path / "real_file.md"
        real_file.write_text("---\ntitle: Build spec\n---\nReal sentinel: file-symlink-content")

        # Create a symlink in the approved path pointing to the real file
        approved_path = docs_root / "spec"
        approved_path.mkdir()
        approved_path.joinpath("build-spec-v2.md").symlink_to(real_file)

        docs_root.joinpath("STATUS.md").write_text("---\ntitle: Status\n---\nReal status content")

        passages = guide_docs.load_passages(tmp_path)
        labels = [p["title"].split(" #")[0] for p in passages]

        # Build spec should be skipped because the file is a symlink
        assert "Build spec" not in labels
        assert "Status" in labels
