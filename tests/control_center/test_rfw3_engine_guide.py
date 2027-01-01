"""EngineGuide: Wayfinder answers from the Guide panel (spec 14.8)."""

import json
from typing import Any

import pytest

from aiplatform.inference.arbiter import SwitchRefused
from aiplatform.inference.router import Deferred

# Import the real exception classes from their actual modules
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable, NotLoaded
from aiplatform.jobs.idea_ask import ModelStopped
from aiplatform.pipeline_engine.standin import LEAD_ROLES
from control_center.backends.engine.guide import MAX_ANSWER, MAX_QUESTION, EngineGuide
from control_center.backends.errors import ConflictError
from control_center.contract.shell import GuideQuestion
from control_center.page_sources import defining_class, is_real


class FakeLibrary:
    """A fake GuideLibrary that returns controlled hits."""

    def __init__(self, hits: list[dict[str, str]] | None = None) -> None:
        """Store the hits to return.

        Args:
            hits: The search results, or None for no hits.
        """
        self.hits_calls: list[str] = []
        self._hits = hits

    def hits(self, query: str, k: int = 6) -> list[dict[str, str]]:
        """Return the configured hits.

        Args:
            query: The search query.
            k: Max results (ignored).

        Returns:
            The configured hits list.
        """
        self.hits_calls.append(query)
        return self._hits if self._hits is not None else []


class FakeAsk:
    """A fake ask function that returns controlled answers."""

    def __init__(
        self,
        answer: str = "Here is the answer.",
        raise_exc: type[Exception] | None = None,
    ) -> None:
        """Store the answer or exception.

        Args:
            answer: The text to return.
            raise_exc: Exception class to raise instead of returning.
        """
        self.called = False
        self.messages: list[dict[str, str]] = []
        self._answer = answer
        self._raise_exc = raise_exc

    def __call__(self, messages: list[dict[str, str]]) -> str:
        """Return the answer or raise.

        Args:
            messages: The messages (ignored).

        Returns:
            The configured answer text.
        """
        self.called = True
        self.messages = messages
        if self._raise_exc:
            raise self._raise_exc("model error")
        return self._answer


class FakeInner:
    """A minimal PipelineEngine mock for forwarding tests."""

    def maintenance(self) -> dict[str, Any]:
        """Return a maintenance overview."""
        return {"findings": []}


def _make_engine(
    hits: list[dict[str, str]] | None = None,
    ask_answer: str = "Here is the answer.",
    ask_exc: type[Exception] | None = None,
) -> tuple[EngineGuide, FakeLibrary, FakeAsk]:
    """Build an EngineGuide with fake dependencies.

    Args:
        hits: Search results for the library.
        ask_answer: The text the fake ask returns.
        ask_exc: Exception class the fake ask raises.

    Returns:
        The engine, library, and ask instances.
    """
    library = FakeLibrary(hits)
    ask = FakeAsk(ask_answer, ask_exc)
    inner = FakeInner()
    engine = EngineGuide(inner, library, ask)
    return engine, library, ask


class TestGuideAsk:
    """Tests for EngineGuide.guide_ask."""

    def test_no_hits_fixed_answer(self) -> None:
        """No hits returns the fixed answer without calling ask."""
        engine, _library, _ask = _make_engine(hits=[])
        q = GuideQuestion(question="unknown thing", page="/test", context=None)
        answer = engine.guide_ask(q)
        assert answer.answer == (
            "I couldn't find that in the platform's documents. Try naming the page or feature."
        )
        assert answer.sources == []
        assert answer.id.startswith("GA-")
        assert len(answer.id) == 9  # GA- + 6 hex

    def test_no_hits_ask_not_called(self) -> None:
        """When there are no hits, ask is never invoked."""
        engine, _library, _ask = _make_engine(hits=[])
        q = GuideQuestion(question="what is this", page="/test", context="ctx")
        engine.guide_ask(q)
        assert not _ask.called

    def test_blank_question_raises(self) -> None:
        """A blank question raises ConflictError."""
        engine, _library, _ask = _make_engine(hits=["hit"])
        q = GuideQuestion(question="   ", page="/test", context=None)
        with pytest.raises(ConflictError, match="Type a question first"):
            engine.guide_ask(q)

    def test_long_question_raises(self) -> None:
        """A question over MAX_QUESTION raises ConflictError."""
        engine, _library, _ask = _make_engine(hits=["hit"])
        q = GuideQuestion(question="x" * (MAX_QUESTION + 1), page="/test", context=None)
        with pytest.raises(ConflictError, match="Keep the question under 1,000 characters"):
            engine.guide_ask(q)

    def test_answer_with_two_labels_two_sources(self) -> None:
        """Two labels produce two sources."""
        hits = [
            {"path": "Status", "title": "Status #1", "content": "build info"},
            {"path": "Infrastructure", "title": "Infrastructure #2", "content": "infra info"},
        ]
        engine, _library, _ask = _make_engine(hits=hits)
        q = GuideQuestion(question="how does it work", page="/test", context=None)
        answer = engine.guide_ask(q)
        assert len(answer.sources) == 2
        titles = {s.title for s in answer.sources}
        assert titles == {"Status", "Infrastructure"}

    def test_two_labels_one_href_one_source(self) -> None:
        """Two labels with the same href produce one source."""
        hits = [
            {"path": "Status", "title": "Status #1", "content": "build info"},
            {
                "path": "Build spec",
                "title": "Build spec #2",
                "content": "build spec info",
            },
        ]
        engine, _library, _ask = _make_engine(hits=hits)
        q = GuideQuestion(question="how does it work", page="/test", context=None)
        answer = engine.guide_ask(q)
        assert len(answer.sources) == 1
        assert answer.sources[0].title == "Status"
        assert answer.sources[0].href == "/build-progress"

    def test_label_without_entry_has_no_source(self) -> None:
        """A label without an HREF entry produces no source for it."""
        hits = [
            {"path": "Unknown doc", "title": "Status", "content": "unknown info"},
        ]
        engine, _library, _ask = _make_engine(hits=hits)
        q = GuideQuestion(question="what is this", page="/test", context=None)
        answer = engine.guide_ask(q)
        assert len(answer.sources) == 0

    def test_answer_cut_to_4000_chars(self) -> None:
        """The answer is cut to 4,000 characters."""
        hits = [{"path": "Status", "title": "Status #1", "content": "info"}]
        engine, _library, _ask = _make_engine(hits=hits, ask_answer="x" * 5000)
        q = GuideQuestion(question="what", page="/test", context=None)
        answer = engine.guide_ask(q)
        assert len(answer.answer) == MAX_ANSWER

    def test_model_stopped_becomes_conflict(self) -> None:
        """ModelStopped becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=ModelStopped)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_deferred_becomes_conflict(self) -> None:
        """Deferred becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=Deferred)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_engine_unavailable_becomes_conflict(self) -> None:
        """EngineUnavailable becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=EngineUnavailable)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_engine_failed_becomes_conflict(self) -> None:
        """EngineFailed becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=EngineFailed)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_not_loaded_becomes_conflict(self) -> None:
        """NotLoaded becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=NotLoaded)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_switch_refused_becomes_conflict(self) -> None:
        """SwitchRefused becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=SwitchRefused)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_context_too_long_becomes_conflict(self) -> None:
        """ContextTooLong becomes ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "Status #1", "content": "info"}])
        engine._ask = FakeAsk(raise_exc=ContextTooLong)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(ConflictError, match="Wayfinder isn't available"):
            engine.guide_ask(q)

    def test_hits_query_includes_context(self) -> None:
        """Hits query includes context when present, omits it when None."""
        engine, library, _ask = _make_engine(
            hits=[{"path": "Status", "title": "Status #1", "content": "info"}]
        )
        q = GuideQuestion(question="what is the gate", page="/jobs", context="Status")
        engine.guide_ask(q)
        assert library.hits_calls == ["what is the gate Status"]

        # With context None
        engine2, library2, _ask2 = _make_engine(
            hits=[{"path": "Status", "title": "Status #1", "content": "info"}]
        )
        q2 = GuideQuestion(question="what is the gate", page="/jobs", context=None)
        engine2.guide_ask(q2)
        assert library2.hits_calls == ["what is the gate"]

    def test_runtime_error_passthrough(self) -> None:
        """A RuntimeError is raised as-is, not wrapped in ConflictError."""
        engine, _library, _ask = _make_engine()
        engine._library = FakeLibrary([{"path": "Status", "title": "T", "content": "x"}])
        engine._ask = FakeAsk(raise_exc=RuntimeError)
        q = GuideQuestion(question="what", page="/test", context=None)
        with pytest.raises(RuntimeError):
            engine.guide_ask(q)

    def test_ask_gets_the_question_and_passages(self) -> None:
        """Ask receives the messages with question and passages from hits."""
        engine, _library, _ask = _make_engine(
            hits=[{"path": "Status", "title": "Status #1", "content": "blue lamp"}]
        )
        q = GuideQuestion(question="what is the gate", page="/jobs", context="Status")
        engine.guide_ask(q)
        assert _ask.called
        messages = _ask.messages
        assert len(messages) == 2
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        user_data = json.loads(messages[1]["content"])
        assert "blue lamp" in user_data["passages"]

    def test_maintenance_falls_through(self) -> None:
        """Another method (maintenance) still reaches the inner backend."""
        engine, _library, _ask = _make_engine()
        result = engine.maintenance()
        assert result == {"findings": []}

    def test_role_table_has_wayfinder(self) -> None:
        """The role table has Wayfinder in LEAD_ROLES."""
        assert "Wayfinder" in LEAD_ROLES


class TestDefiningClass:
    """Tests for defining_class and is_real with EngineGuide."""

    def test_defining_class_names_engine_guide(self) -> None:
        """defining_class names EngineGuide for engine.guide_ask."""
        inner = FakeInner()
        library = FakeLibrary()
        ask = FakeAsk()
        engine = EngineGuide(inner, library, ask)

        # Simulate a backends object
        class FakeBackends:
            def __init__(self, eng: EngineGuide) -> None:
                self.engine = eng

        backends = FakeBackends(engine)
        cls = defining_class(backends.engine, "guide_ask")
        assert cls is EngineGuide

    def test_is_real_engine_guide_ask(self) -> None:
        """is_real is True for engine.guide_ask on a composed object."""
        inner = FakeInner()
        library = FakeLibrary()
        ask = FakeAsk()
        engine = EngineGuide(inner, library, ask)

        class FakeBackends:
            def __init__(self, eng: EngineGuide) -> None:
                self.engine = eng

        backends = FakeBackends(engine)
        result = is_real(backends, "engine.guide_ask")
        assert result is True

    def test_is_real_maintenance_false(self) -> None:
        """is_real is False for engine.maintenance (MockPipelineEngine)."""
        from control_center.backends.mock.engine import MockPipelineEngine

        inner = object.__new__(MockPipelineEngine)
        library = FakeLibrary()
        ask = FakeAsk()
        engine = EngineGuide(inner, library, ask)

        class FakeBackends:
            def __init__(self, eng: EngineGuide) -> None:
                self.engine = eng

        backends = FakeBackends(engine)
        result = is_real(backends, "engine.maintenance")
        assert result is False
