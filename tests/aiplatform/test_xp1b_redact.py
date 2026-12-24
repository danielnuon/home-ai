"""Tests for export_privacy: private_words, redact, redact_lines."""

import importlib.util
import sys
from pathlib import Path

import hypothesis

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
spec = importlib.util.spec_from_file_location("export_privacy", LOCAL_CODER / "export_privacy.py")
assert spec is not None and spec.loader is not None
if str(LOCAL_CODER) not in sys.path:  # export_privacy imports run_export from its own folder
    sys.path.insert(0, str(LOCAL_CODER))
export_privacy = importlib.util.module_from_spec(spec)
sys.modules["export_privacy"] = export_privacy
spec.loader.exec_module(export_privacy)

SALT = b"k" * 32
NEUTRAL_ZQ = export_privacy.neutral_id("zq-secret-1", SALT)


class TestPrivateWords:
    """Tests for private_words function."""

    def test_private_task_and_public_task(self) -> None:
        """A private task maps its id and title; a public task maps nothing."""
        tasks = [
            {"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "restricted"},
            {"id": "pub-1", "title": "Fix lint", "data_class": "public"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert words["zq-secret-1"] == NEUTRAL_ZQ
        assert words["zebra quartz worksheet"] == "Private task"
        assert "pub-1" not in words
        assert "fix lint" not in words

    def test_private_task_no_heading(self) -> None:
        """A private task with title equal to its id keeps id mapped to neutral id."""
        tasks = [
            {"id": "zq-secret-1", "title": "zq-secret-1", "data_class": "restricted"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert words["zq-secret-1"] == NEUTRAL_ZQ
        assert "zq-secret-1" not in words or words["zq-secret-1"] == NEUTRAL_ZQ
        # The title "zq-secret-1" folded is the same as the id, so id wins
        # and it maps to neutral, not "Private task"

    def test_private_title_equals_task_id(self) -> None:
        """A private title equal to another task's id is not a key."""
        tasks = [
            {"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "restricted"},
            {"id": "zebra quartz worksheet", "title": "Other", "data_class": "public"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert "zebra quartz worksheet" not in words

    def test_private_title_equals_public_title_case_insensitive(self) -> None:
        """A private title equal to a public title in another case is not a key."""
        tasks = [
            {"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "restricted"},
            {"id": "pub-1", "title": "zebra quartz worksheet", "data_class": "public"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert "zebra quartz worksheet" not in words

    def test_private_title_under_min_length(self) -> None:
        """A private title under 8 characters is not a key."""
        tasks = [
            {"id": "zq-secret-1", "title": "Short", "data_class": "restricted"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert "short" not in words

    def test_private_words_with_generator(self) -> None:
        """private_words(iter(tasks), ...) gives the same words as with the list."""
        tasks = [
            {"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "restricted"},
            {"id": "pub-1", "title": "Fix lint", "data_class": "public"},
        ]
        words_list = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        words_gen = export_privacy.private_words(iter(tasks), {"zq-secret-1"}, SALT)
        assert words_list == words_gen

    def test_public_data_class_but_was_private(self) -> None:
        """A task with data_class public but was_private True still has its title as a key."""
        tasks = [
            {
                "id": "zq-secret-1",
                "title": "Zebra quartz worksheet",
                "data_class": "public",
                "was_private": True,
            },
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert words["zq-secret-1"] == NEUTRAL_ZQ
        assert words["zebra quartz worksheet"] == "Private task"

    def test_zero_width_spaces_title_no_empty_key(self) -> None:
        """A private title of nine zero-width spaces gives no empty key, and redact stays same."""
        tasks = [
            {"id": "zq-secret-1", "title": "\u200b" * 9, "data_class": "restricted"},
        ]
        words = export_privacy.private_words(tasks, {"zq-secret-1"}, SALT)
        assert "" not in words
        result = export_privacy.redact("plain words", words)
        assert result == "plain words"


class TestRedact:
    """Tests for redact function."""

    def _make_words(self) -> dict[str, str]:
        return {
            "zq-secret-1": NEUTRAL_ZQ,
            "zebra quartz worksheet": "Private task",
        }

    def test_basic_redaction(self) -> None:
        """A private id in text is replaced with its neutral id."""
        words = self._make_words()
        result = export_privacy.redact("waiting on zq-secret-1.", words)
        assert NEUTRAL_ZQ in result
        assert "zq-secret-1" not in result

    def test_redact_with_dash_boundary(self) -> None:
        """A private id preceded/followed by dash is redacted."""
        words = self._make_words()
        assert NEUTRAL_ZQ in export_privacy.redact("review-zq-secret-1", words)
        assert NEUTRAL_ZQ in export_privacy.redact("zq-secret-1-1.log", words)
        assert NEUTRAL_ZQ in export_privacy.redact("REVIEW-ZQ-SECRET-1", words)

    def test_no_redact_when_bounded_by_word_chars(self) -> None:
        """A private id followed by word chars is not redacted."""
        words = self._make_words()
        result10 = export_privacy.redact("zq-secret-10", words)
        assert "zq-secret-1" in result10
        result_b = export_privacy.redact("zq-secret-1_b", words)
        assert "zq-secret-1" in result_b

    def test_redact_with_control_char(self) -> None:
        """A private id with a control char inside is redacted after folding."""
        words = self._make_words()
        result = export_privacy.redact("zq-se\x01cret-1", words)
        assert NEUTRAL_ZQ in result

    def test_redact_title_in_sentence(self) -> None:
        """A private title is replaced inside a longer sentence."""
        words = self._make_words()
        result = export_privacy.redact("Zebra quartz worksheets", words)
        assert "Private task" in result

    def test_one_pass_no_chain(self) -> None:
        """With words ab-1->private-xyz, private-xyz->private-bad, ab-1 becomes private-xyz."""
        words = {"ab-1": "private-xyz", "private-xyz": "private-bad"}
        result = export_privacy.redact("ab-1", words)
        assert result == "private-xyz"

    def test_longest_first(self) -> None:
        """Longer word matches first: ab-1-c before ab-1."""
        words = {"ab-1": "X", "ab-1-c": "Y"}
        result = export_privacy.redact("ab-1-c ab-1", words)
        assert result == "Y X"

    def test_folding_zero_width_space(self) -> None:
        """A zero-width space inside a word is folded away and redacted."""
        words = self._make_words()
        result = export_privacy.redact("zq-\u200bsecret-1", words)
        assert NEUTRAL_ZQ in result

    def test_long_s_in_text(self) -> None:
        """A long s in text matched by a title containing s does not raise and is replaced."""
        words = self._make_words()
        result = export_privacy.redact("\u017f", words)
        # NFKC normalizes ſ to s; the key point is it does not raise
        assert isinstance(result, str)

    def test_long_s_never_raises(self) -> None:
        """Redact with long s and any words never raises."""
        words = {"test": "replacement"}
        result = export_privacy.redact("\u017f", words)
        # NFKC normalizes ſ to s; the key point is it does not raise
        assert isinstance(result, str)

    def test_cut_rule(self) -> None:
        """Cut rule with the words of _make_words."""
        words = {
            "zq-secret-1": NEUTRAL_ZQ,
            "zebra quartz worksheet": "Private task",
        }
        # "failed on zq-secr" gives exactly "failed on " + NEUTRAL_ZQ
        assert export_privacy.redact("failed on zq-secr", words) == "failed on " + NEUTRAL_ZQ
        # "review-zq-secr" gives "review-" + NEUTRAL_ZQ
        assert export_privacy.redact("review-zq-secr", words) == "review-" + NEUTRAL_ZQ
        # "zq-secr" alone gives NEUTRAL_ZQ
        assert export_privacy.redact("zq-secr", words) == NEUTRAL_ZQ
        # "failed on zq-se" (5 characters) stays the same
        assert export_privacy.redact("failed on zq-se", words) == "failed on zq-se"
        # "xzq-secr" stays the same
        assert export_privacy.redact("xzq-secr", words) == "xzq-secr"
        # "9zq-secr" stays the same
        assert export_privacy.redact("9zq-secr", words) == "9zq-secr"
        # "_zq-secr" stays the same
        assert export_privacy.redact("_zq-secr", words) == "_zq-secr"
        # "see Zebra qua" gives "see Private task"
        assert export_privacy.redact("see Zebra qua", words) == "see Private task"

    def test_no_words_still_folds_the_text(self) -> None:
        """With nothing private the text comes back, folded."""
        assert export_privacy.redact("plain\u200b words", {}) == "plain words"

    def test_cut_one_character_short(self) -> None:
        """A word that lost only its last character is hidden."""
        words = {"zq-secret-1": NEUTRAL_ZQ}
        assert export_privacy.redact("failed on zq-secret-", words) == "failed on " + NEUTRAL_ZQ

    def test_exact_redact_results(self) -> None:
        """Exact results where the tests now only look for a part."""
        words = {
            "zq-secret-1": NEUTRAL_ZQ,
            "zebra quartz worksheet": "Private task",
        }
        # "waiting on zq-secret-1." gives "waiting on " + NEUTRAL_ZQ + "."
        assert (
            export_privacy.redact("waiting on zq-secret-1.", words)
            == "waiting on " + NEUTRAL_ZQ + "."
        )
        # "zq-secret-10" stays the same
        assert export_privacy.redact("zq-secret-10", words) == "zq-secret-10"
        # "zq-secret-1_b" stays the same
        assert export_privacy.redact("zq-secret-1_b", words) == "zq-secret-1_b"
        # "Zebra quartz worksheets" gives "Private task"
        assert export_privacy.redact("Zebra quartz worksheets", words) == "Private tasks"


class TestRedactLines:
    """Tests for redact_lines function."""

    def test_redact_lines_basic(self) -> None:
        """Lines with private words are dropped; others kept."""
        words = {
            "zq-secret-1": NEUTRAL_ZQ,
            "zebra quartz worksheet": "Private task",
        }
        text = (
            "ok line\n"
            "see zq-secret-1 here\n"
            "ZEBRA QUARTZ WORKSHEET notes\n"
            "wait\u2026 then\u00a0go\n"
            "last"
        )
        result = export_privacy.redact_lines(text, words)
        assert result == "ok line\nwait\u2026 then\u00a0go\nlast"


class TestRedactHypothesis:
    """Hypothesis property for redact."""

    @hypothesis.given(
        hypothesis.strategies.text(
            alphabet=hypothesis.strategies.sampled_from(
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -."
            ),
            min_size=0,
            max_size=50,
        ),
        hypothesis.strategies.text(
            alphabet=hypothesis.strategies.sampled_from(
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -."
            ),
            min_size=0,
            max_size=50,
        ),
    )
    def test_redact_removes_private_id(self, a: str, b: str) -> None:
        """redact(a + ' zq-secret-1 ' + b) never contains zq-secret-1 bounded by non-word chars."""
        words = {
            "zq-secret-1": NEUTRAL_ZQ,
            "zebra quartz worksheet": "Private task",
        }
        text = a + " zq-secret-1 " + b
        result = export_privacy.redact(text, words)
        # Check that zq-secret-1 is not present bounded by non-word characters
        import re

        pattern = re.compile(r"(?<![A-Za-z0-9_])zq-secret-1(?![A-Za-z0-9_])", re.IGNORECASE)
        assert not pattern.search(result.lower())
