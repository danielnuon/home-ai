"""Tests for PLATFORM_FACTS in src/aiplatform/pipeline_engine/tools.py."""

from aiplatform.pipeline_engine.tools import PLATFORM_FACTS


def test_no_discord_mentions():
    """No fact mentions Discord."""
    for value in PLATFORM_FACTS.values():
        assert "discord" not in value.lower()


def test_no_phase_numbers():
    """No fact mentions a phase number."""
    for value in PLATFORM_FACTS.values():
        assert "phase " not in value.lower() and "phase." not in value.lower()
        assert "phase 1" not in value.lower() and "phase 5" not in value.lower()


def test_no_prices_other_than_zero():
    """No fact mentions a price other than $0."""
    for value in PLATFORM_FACTS.values():
        import re

        prices = re.findall(r"\$\d+", value)
        for p in prices:
            assert p == "$0"


def test_topics_return_documented_facts():
    """The topics 'pool', 'front end', 'front' and '' return the documented facts."""
    from aiplatform.pipeline_engine.tools import PlatformTools

    def fake_status():
        return {}

    pt = PlatformTools(None, fake_status)

    # Empty topic returns all facts
    result = pt._describe(None, {"topic": ""})
    assert result == {"facts": list(PLATFORM_FACTS.values())}

    # "pool" matches the "pool" key
    result = pt._describe(None, {"topic": "pool"})
    assert result["facts"] == [PLATFORM_FACTS["pool"]]

    # "front end" matches the "front_end" key (underscore as space)
    result = pt._describe(None, {"topic": "front end"})
    assert result["facts"] == [PLATFORM_FACTS["front_end"]]

    # "front" is 5 chars and is in "front_end"
    result = pt._describe(None, {"topic": "front"})
    assert result["facts"] == [PLATFORM_FACTS["front_end"]]


def test_unknown_topic_returns_all_facts():
    """An unknown topic returns all of them."""
    from aiplatform.pipeline_engine.tools import PlatformTools

    def fake_status():
        return {}

    pt = PlatformTools(None, fake_status)

    result = pt._describe(None, {"topic": "nonexistent"})
    assert result == {"facts": list(PLATFORM_FACTS.values())}


def test_one_letter_topic_returns_all_facts():
    """The one-letter topic 'o' returns all of them."""
    from aiplatform.pipeline_engine.tools import PlatformTools

    def fake_status():
        return {}

    pt = PlatformTools(None, fake_status)

    result = pt._describe(None, {"topic": "o"})
    assert result == {"facts": list(PLATFORM_FACTS.values())}


def test_result_format():
    """The result is still {'facts': [...]} of strings."""
    from aiplatform.pipeline_engine.tools import PlatformTools

    def fake_status():
        return {}

    pt = PlatformTools(None, fake_status)

    result = pt._describe(None, {"topic": ""})
    assert isinstance(result, dict)
    assert "facts" in result
    assert isinstance(result["facts"], list)
    for fact in result["facts"]:
        assert isinstance(fact, str)


def test_jobs_few_not_one_or_two():
    """The jobs fact says 'a few' not 'one or two'."""
    jobs_fact = PLATFORM_FACTS["jobs"]
    assert "one or two" not in jobs_fact, f"jobs fact should not say 'one or two': {jobs_fact}"
    assert "a few" in jobs_fact, f"jobs fact should say 'a few': {jobs_fact}"
