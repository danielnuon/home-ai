"""Pin the eight TITLES pairs with Gutter, task, January 9, active."""

from aiplatform.aivault.suggested_edits import TITLES

# Expected sentences after .format(note="Gutter", type="task", day="January 9", status="active")
# Curly quotes use \u201c and \u201d escapes.
EXPECTED = {
    "add": ("Add to \u201cGutter\u201d", "Added to \u201cGutter\u201d"),
    "due": ("Move \u201cGutter\u201d to January 9", "Moved \u201cGutter\u201d to January 9"),
    "next_action": ("Give \u201cGutter\u201d a next step", "Gave \u201cGutter\u201d a next step"),
    "note.create": ("Add the task \u201cGutter\u201d", "Added the task \u201cGutter\u201d"),
    "note.done": ("Mark \u201cGutter\u201d done", "Marked \u201cGutter\u201d done"),
    "note.file": ("File \u201cGutter\u201d as a task", "Filed \u201cGutter\u201d as a task"),
    "several": ("Update \u201cGutter\u201d", "Updated \u201cGutter\u201d"),
    "status": ("Set \u201cGutter\u201d to active", "Set \u201cGutter\u201d to active"),
}


def test_titles_keys_match() -> None:
    """The set of TITLES keys is exactly the expected set."""
    assert set(TITLES.keys()) == set(EXPECTED.keys())


def test_titles_format_before_and_after() -> None:
    """Each TITLES pair formats to the expected before/after sentences."""
    for key, (before_tpl, after_tpl) in TITLES.items():
        before = before_tpl.format(note="Gutter", type="task", day="January 9", status="active")
        after = after_tpl.format(note="Gutter", type="task", day="January 9", status="active")
        exp_before, exp_after = EXPECTED[key]
        assert before == exp_before
        assert after == exp_after
