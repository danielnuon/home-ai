"""Property tests for image.generate argument checks."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from src.aiplatform.inference.image_jobs import (
    ARG_KEYS,
    CONTROL,
    MAX_PROMPT,
    SEED_MAX,
    SIDES,
    STEPS_MAX,
    WORKSPACE,
    ImageError,
    ImageRequest,
    parse_request,
)

BASE_ARGS = {"prompt": "a cat", "workspace": "personal", "data_class": "internal"}


@given(st.integers(), st.integers())
@settings(max_examples=200)
def test_width_height_accepted_exactly_when_in_sides(w: int, h: int) -> None:
    """Width and height are accepted exactly when both are in the sides set."""
    args = {**BASE_ARGS, "width": w, "height": h}
    if w in SIDES and h in SIDES:
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
        assert result.width == w
        assert result.height == h
    else:
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.integers())
@settings(max_examples=200)
def test_steps_accepted_exactly_when_1_to_8(s: int) -> None:
    """Steps are accepted exactly when in the range 1..8."""
    args = {**BASE_ARGS, "steps": s}
    if 1 <= s <= STEPS_MAX:
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
        assert result.steps == s
    else:
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.integers())
@settings(max_examples=200)
def test_seed_accepted_exactly_when_0_to_max(seed: int) -> None:
    """Seed is accepted exactly when in the range 0..SEED_MAX."""
    args = {**BASE_ARGS, "seed": seed}
    if 0 <= seed <= SEED_MAX:
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
        assert result.seed == seed
    else:
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.text(min_size=1))
@settings(max_examples=200)
def test_extra_key_always_raises_image_error(extra_key: str) -> None:
    """Any extra key not in the key set always raises ImageError."""
    if extra_key not in ARG_KEYS:
        args = {**BASE_ARGS, extra_key: "value"}
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.text())
@settings(max_examples=200)
def test_prompt_accepted_only_when_valid(p: str) -> None:
    """Prompt is accepted only when stripped length is 1..1000 and has no control chars."""
    stripped = p.strip()
    has_control = bool(CONTROL.search(stripped))
    valid = 0 < len(stripped) <= MAX_PROMPT and not has_control
    args = {**BASE_ARGS, "prompt": p}
    if valid:
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
        assert result.prompt == stripped
    else:
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.one_of(st.none(), st.booleans(), st.floats(), st.text(), st.lists(st.integers())))
@settings(max_examples=200)
def test_non_int_width_raises_image_error(value) -> None:
    """Any non-integer value for width raises ImageError, never another exception."""
    args = {**BASE_ARGS, "width": value}
    with pytest.raises(ImageError):
        parse_request(args, "test")


@given(st.one_of(st.none(), st.booleans(), st.floats(), st.text(), st.lists(st.integers())))
@settings(max_examples=200)
def test_non_int_steps_raises_image_error(value) -> None:
    """Any non-integer value for steps raises ImageError, never another exception."""
    args = {**BASE_ARGS, "steps": value}
    with pytest.raises(ImageError):
        parse_request(args, "test")


@given(st.one_of(st.none(), st.booleans(), st.floats(), st.text(), st.lists(st.integers())))
@settings(max_examples=200)
def test_non_int_seed_raises_image_error(value) -> None:
    """Any non-integer value for seed raises ImageError, never another exception."""
    args = {**BASE_ARGS, "seed": value}
    with pytest.raises(ImageError):
        parse_request(args, "test")


@given(st.text())
@settings(max_examples=200)
def test_workspace_accepted_exactly_when_regex_matches(ws: str) -> None:
    """Workspace is accepted exactly when it fully matches the workspace regex."""
    args = {**BASE_ARGS, "workspace": ws}
    if WORKSPACE.fullmatch(ws):
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
        assert result.workspace == ws
    else:
        with pytest.raises(ImageError):
            parse_request(args, "test")


@given(st.dictionaries(st.text(), st.integers()))
@settings(max_examples=200)
def test_int_args_dict_raises_or_returns_image_error(args_dict: dict) -> None:
    """Any args dict with integer values raises ImageError or returns, never another exception."""
    args = {**BASE_ARGS, **args_dict}
    try:
        result = parse_request(args, "test")
        assert isinstance(result, ImageRequest)
    except ImageError:
        pass
    except Exception as e:
        raise AssertionError(f"Unexpected exception type: {type(e).__name__}: {e}") from e
