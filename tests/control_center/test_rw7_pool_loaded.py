"""Tests that the System page shows the models that are loaded."""

from aiplatform.inference.arbiter import Mode, ModeState
from aiplatform.pipeline_engine.standin import StandInOptions, build_standin
from control_center.backends.engine.status import EngineStatus
from control_center.backends.mock.world import build_world
from control_center.events import EventBus


def test_mode_l_lists_the_loaded_models() -> None:
    """In mode L the list is the loaded set, sorted."""
    engine = build_standin(StandInOptions())
    pool = EngineStatus(build_world(EventBus(), live=True), engine).pool_state()
    assert (pool.mode, pool.label) == ("L", "Mode L")
    assert pool.loaded == sorted(engine.arbiter.state.loaded)
    assert pool.loaded


def test_a_review_window_lists_its_own_models() -> None:
    """In mode S the list is what the window loaded, not what the plan keeps resident."""
    engine = build_standin(StandInOptions())
    engine.arbiter.state = ModeState(Mode.S, {"b-model", "a-model"})
    pool = EngineStatus(build_world(EventBus(), live=True), engine).pool_state()
    assert (pool.mode, pool.label) == ("S", "Mode S")
    assert pool.loaded == ["a-model", "b-model"]
