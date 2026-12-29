"""Tests for suggestion_times cadence logic."""

from aiplatform.jobs.suggestion_feedback import Feedback, suggestion_times


class TestSuggestionTimes:
    """Offline tests for the suggestion_times function."""

    def test_stopped_returns_empty(self):
        """Stopped returns empty tuple."""
        assert suggestion_times(None, paused=False, stopped=True, reduced=False) == ()

    def test_paused_returns_empty(self):
        """Paused returns empty tuple."""
        assert suggestion_times(None, paused=True, stopped=False, reduced=False) == ()

    def test_paused_and_stopped_returns_empty(self):
        """Both paused and stopped returns empty tuple."""
        assert suggestion_times(None, paused=True, stopped=True, reduced=False) == ()

    def test_reduced_returns_morning_only(self):
        """Reduced returns only the morning slot."""
        assert suggestion_times(None, paused=False, stopped=False, reduced=True) == ((6, 0),)

    def test_slow_feedback_returns_morning_only(self):
        """Slow feedback returns only the morning slot."""
        report = Feedback(shown=100, approved=10, dismissed=50, undone=5, slow=True)
        assert suggestion_times(report, paused=False, stopped=False, reduced=False) == ((6, 0),)

    def test_normal_feedback_returns_three_slots(self):
        """Normal feedback returns all three slots."""
        report = Feedback(shown=100, approved=60, dismissed=30, undone=5, slow=False)
        assert suggestion_times(report, paused=False, stopped=False, reduced=False) == (
            (6, 0),
            (12, 30),
            (17, 30),
        )

    def test_none_report_no_slow_returns_three_slots(self):
        """None report returns three slots when reduced is false."""
        assert suggestion_times(None, paused=False, stopped=False, reduced=False) == (
            (6, 0),
            (12, 30),
            (17, 30),
        )

    def test_none_report_with_reduced_returns_morning_only(self):
        """None report with reduced returns only the morning slot."""
        assert suggestion_times(None, paused=False, stopped=False, reduced=True) == ((6, 0),)

    def test_slow_feedback_with_reduced_returns_morning_only(self):
        """Slow feedback with reduced returns only the morning slot."""
        report = Feedback(shown=100, approved=10, dismissed=50, undone=5, slow=True)
        assert suggestion_times(report, paused=False, stopped=False, reduced=True) == ((6, 0),)

    def test_stopped_overrides_slow(self):
        """Stopped overrides slow feedback."""
        report = Feedback(shown=100, approved=10, dismissed=50, undone=5, slow=True)
        assert suggestion_times(report, paused=False, stopped=True, reduced=False) == ()

    def test_paused_overrides_slow(self):
        """Paused overrides slow feedback."""
        report = Feedback(shown=100, approved=10, dismissed=50, undone=5, slow=True)
        assert suggestion_times(report, paused=True, stopped=False, reduced=False) == ()

    def test_returns_immutable_tuples(self):
        """Returned slots are immutable."""
        result = suggestion_times(None, paused=False, stopped=False, reduced=False)
        assert isinstance(result, tuple)
        assert isinstance(result[0], tuple)
