"""Tests for export_privacy: is_private, private_ids, neutral_id, export_id."""

import hashlib
import hmac
import importlib.util
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
spec = importlib.util.spec_from_file_location("export_privacy", LOCAL_CODER / "export_privacy.py")
assert spec is not None and spec.loader is not None
export_privacy = importlib.util.module_from_spec(spec)
sys.modules["export_privacy"] = export_privacy
spec.loader.exec_module(export_privacy)


class TestIsPrivate:
    """Tests for is_private function."""

    def test_public_is_not_private(self) -> None:
        """A task with data_class 'public' is not private."""
        assert export_privacy.is_private({"data_class": "public"}) is False

    def test_empty_dict_is_private(self) -> None:
        """A task with no data_class key is private."""
        assert export_privacy.is_private({}) is True

    def test_none_data_class_is_private(self) -> None:
        """A task with data_class None is private."""
        assert export_privacy.is_private({"data_class": None}) is True

    def test_public_capitalized_is_private(self) -> None:
        """A task with data_class 'Public' (capitalized) is private."""
        assert export_privacy.is_private({"data_class": "Public"}) is True

    def test_internal_is_private(self) -> None:
        """A task with data_class 'internal' is private."""
        assert export_privacy.is_private({"data_class": "internal"}) is True

    def test_restricted_is_private(self) -> None:
        """A task with data_class 'restricted' is private."""
        assert export_privacy.is_private({"data_class": "restricted"}) is True

    def test_unknown_is_private(self) -> None:
        """A task with data_class 'unknown' is private."""
        assert export_privacy.is_private({"data_class": "unknown"}) is True

    def test_was_private_makes_public_private(self) -> None:
        """A public task with was_private True is private."""
        assert export_privacy.is_private({"data_class": "public", "was_private": True}) is True


class TestPrivateIds:
    """Tests for private_ids function."""

    def test_public_depends_on_restricted(self) -> None:
        """A public task depending on a restricted one is private."""
        tasks = [
            {"id": "public-1", "data_class": "public", "depends_on": ["restricted-1"]},
            {"id": "restricted-1", "data_class": "restricted"},
        ]
        private = export_privacy.private_ids(tasks)
        assert "restricted-1" in private
        assert "public-1" in private

    def test_chain_public_public_restricted(self) -> None:
        """A chain public -> public -> restricted makes both public tasks private."""
        tasks = [
            {"id": "pub-1", "data_class": "public", "depends_on": ["pub-2"]},
            {"id": "pub-2", "data_class": "public", "depends_on": ["rest-1"]},
            {"id": "rest-1", "data_class": "restricted"},
        ]
        private = export_privacy.private_ids(tasks)
        assert "rest-1" in private
        assert "pub-2" in private
        assert "pub-1" in private

    def test_depends_on_unknown_id(self) -> None:
        """A public task depending on an id with no record is private."""
        tasks = [
            {"id": "pub-1", "data_class": "public", "depends_on": ["unknown-1"]},
        ]
        private = export_privacy.private_ids(tasks)
        assert "pub-1" in private

    def test_unrelated_public_not_private(self) -> None:
        """An unrelated public task is not private."""
        tasks = [
            {"id": "pub-1", "data_class": "public"},
            {"id": "pub-2", "data_class": "public"},
        ]
        private = export_privacy.private_ids(tasks)
        assert "pub-1" not in private
        assert "pub-2" not in private

    def test_cycle_between_public_tasks(self) -> None:
        """A cycle between two public tasks terminates and adds neither."""
        tasks = [
            {"id": "pub-1", "data_class": "public", "depends_on": ["pub-2"]},
            {"id": "pub-2", "data_class": "public", "depends_on": ["pub-1"]},
        ]
        private = export_privacy.private_ids(tasks)
        assert "pub-1" not in private
        assert "pub-2" not in private

    def test_replaced_by_private_task(self) -> None:
        """A public task named in a private task's replaced_by is private."""
        tasks = [
            {"id": "pub-1", "data_class": "public"},
            {"id": "rest-1", "data_class": "restricted", "replaced_by": ["pub-1"]},
        ]
        private = export_privacy.private_ids(tasks)
        assert "rest-1" in private
        assert "pub-1" in private

    def test_replaced_by_then_depends_on(self) -> None:
        """A public task that depends on a replaced_by task is private."""
        tasks = [
            {"id": "pub-1", "data_class": "public"},
            {"id": "pub-2", "data_class": "public", "depends_on": ["pub-1"]},
            {"id": "rest-1", "data_class": "restricted", "replaced_by": ["pub-1"]},
        ]
        private = export_privacy.private_ids(tasks)
        assert "rest-1" in private
        assert "pub-1" in private
        assert "pub-2" in private

    def test_generator_tasks_private_ids(self) -> None:
        """Three tasks as a generator give the same private ids as a list."""
        tasks = [
            {"id": "p", "data_class": "public", "depends_on": ["r"]},
            {"id": "r", "data_class": "restricted", "replaced_by": ["q"]},
            {"id": "q", "data_class": "public"},
        ]
        private_gen = export_privacy.private_ids(t for t in tasks)
        private_list = export_privacy.private_ids(tasks)
        assert private_gen == {"p", "q", "r"}
        assert private_list == {"p", "q", "r"}

    def test_none_depends_on_replaced_by(self) -> None:
        """Restricted task with None deps/replaced_by is the only private one."""
        tasks = [
            {"id": "pub", "data_class": "public", "depends_on": None, "replaced_by": None},
            {"id": "rest", "data_class": "restricted", "depends_on": None, "replaced_by": None},
        ]
        private = export_privacy.private_ids(tasks)
        assert private == {"rest"}


class TestNeutralId:
    """Tests for neutral_id function."""

    def test_neutral_id_matches_hmac_expression(self) -> None:
        """neutral_id equals the documented hmac expression."""
        task_id = "zq-1"
        salt = b"k" * 32
        expected = (
            export_privacy.PRIVATE_PREFIX
            + hmac.new(salt, task_id.encode(), hashlib.sha256).hexdigest()[
                : export_privacy.NEUTRAL_HEX
            ]
        )
        assert export_privacy.neutral_id(task_id, salt) == expected

    def test_neutral_id_starts_with_private_prefix(self) -> None:
        """neutral_id starts with 'private-'."""
        assert export_privacy.neutral_id("zq-1", b"k" * 32).startswith(
            export_privacy.PRIVATE_PREFIX
        )

    def test_neutral_id_has_12_hex_chars(self) -> None:
        """neutral_id has 12 lowercase hex characters after the prefix."""
        nid = export_privacy.neutral_id("zq-1", b"k" * 32)
        suffix = nid[len(export_privacy.PRIVATE_PREFIX) :]
        assert len(suffix) == 12
        assert all(c in "0123456789abcdef" for c in suffix)

    def test_neutral_id_is_stable(self) -> None:
        """neutral_id is stable across calls with the same inputs."""
        salt = b"k" * 32
        assert export_privacy.neutral_id("zq-1", salt) == export_privacy.neutral_id("zq-1", salt)

    def test_neutral_id_differs_for_different_key(self) -> None:
        """neutral_id differs for another key."""
        nid1 = export_privacy.neutral_id("zq-1", b"k" * 32)
        nid2 = export_privacy.neutral_id("zq-1", b"x" * 32)
        assert nid1 != nid2

    def test_neutral_id_differs_for_different_id(self) -> None:
        """neutral_id differs for another id."""
        salt = b"k" * 32
        nid1 = export_privacy.neutral_id("zq-1", salt)
        nid2 = export_privacy.neutral_id("zq-2", salt)
        assert nid1 != nid2


class TestExportId:
    """Tests for export_id function."""

    def test_known_public_id_stays(self) -> None:
        """A known public id stays unchanged."""
        known = {"pub-1": {"id": "pub-1", "data_class": "public"}}
        assert export_privacy.export_id("pub-1", known, set(), b"s" * 32) == "pub-1"

    def test_known_private_id_becomes_neutral(self) -> None:
        """A known private id becomes its neutral id."""
        known = {"rest-1": {"id": "rest-1", "data_class": "restricted"}}
        salt = b"s" * 32
        result = export_privacy.export_id("rest-1", known, {"rest-1"}, salt)
        assert result == export_privacy.neutral_id("rest-1", salt)

    def test_unknown_id_becomes_neutral(self) -> None:
        """An unknown id becomes its neutral id."""
        known: dict[str, dict] = {}
        salt = b"s" * 32
        result = export_privacy.export_id("unknown-1", known, set(), salt)
        assert result == export_privacy.neutral_id("unknown-1", salt)
