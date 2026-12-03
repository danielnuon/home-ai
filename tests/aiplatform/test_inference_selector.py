"""The model selector: admission, family suites and the plan rules (spec 8.2, 8.6, 8.8, 8.9).

The cards here are stand-ins. They test the rules the first plan will be built with; the plan
itself waits for the Phase 0a measurements (decision 213).
"""

import json

import pytest

from aiplatform.inference.families import Family
from aiplatform.inference.lock import check
from aiplatform.inference.selector import suites
from aiplatform.inference.selector.bench import Card, StubBench
from aiplatform.inference.selector.candidates import Candidate, SourcePolicy, admission_problems
from aiplatform.inference.selector.plan import (
    SelectorSettings,
    attempt_count,
    batch_streams,
    reasoning_level,
    record,
    select,
    speculative_mode,
)

KV = 20 * 1024
TEMPLATES = {"tokenizer_config.json": "t1", "chat_template.jinja": "c1"}


def cand(name: str, size: float, origin: str = "qwen", **kw: object) -> Candidate:
    """A stand-in candidate."""
    return Candidate(
        name,
        f"Qwen/{name}",
        "abc",
        "4bit",
        origin,
        "apache-2.0",
        size,
        KV,
        files=dict(TEMPLATES),
        **kw,  # type: ignore[arg-type]
    )


CATALOG = {
    c.name: c
    for c in (
        cand("moe", 20.0),
        cand("embed", 0.6),
        cand("dense27", 19.0),
        cand("gemma", 15.0, "gemma"),
        cand("small", 5.0),
        cand("huge", 45.0),
    )
}

ALL = (Family.CONVERSE, Family.REASON, Family.CODE, Family.REVIEW, Family.EXTRACT, Family.WRITE)


def cards(scores: dict[str, dict[Family, float]], tps: dict[str, float]) -> list[Card]:
    """Cards from scores per model and family, and one decode speed per model."""
    out = [Card(m, f, s, tps[m]) for m, fam in scores.items() for f, s in fam.items()]
    out.append(Card("embed", Family.EMBED, 0.9, 0.0))
    return out


def base_scores(code_dense: float = 0.6) -> dict[str, dict[Family, float]]:
    """The resident MoE is good at chat; the dense model may be better at code."""
    return {
        "moe": dict.fromkeys(ALL, 0.80) | {Family.CODE: 0.60, Family.REVIEW: 0.60},
        "dense27": dict.fromkeys(ALL, 0.70) | {Family.CODE: code_dense, Family.REVIEW: code_dense},
        "gemma": dict.fromkeys(ALL, 0.65),
        "small": dict.fromkeys(ALL, 0.50),
        "huge": dict.fromkeys(ALL, 0.99),
    }


TPS = {"moe": 90.0, "dense27": 16.0, "gemma": 70.0, "small": 120.0, "huge": 40.0}


def test_admission_rules() -> None:
    """Unlisted publishers, remote code, other formats and changed templates are refused."""
    policy = SourcePolicy(frozenset({"Qwen"}), frozenset({"apache-2.0"}))
    good = CATALOG["moe"]
    assert admission_problems(good, policy, TEMPLATES) == []
    bad = Candidate(
        "x",
        "someone/x",
        "r",
        "4bit",
        "q",
        "custom",
        1.0,
        0,
        files={"tokenizer_config.json": "t2"},
        fmt="gguf",
        trust_remote_code=True,
    )
    problems = admission_problems(bad, policy, TEMPLATES)
    assert len(problems) == 6


def test_checksum_covers_templates() -> None:
    """Changing the chat template changes the candidate's checksum (8.2 step 1)."""
    other = cand("moe", 20.0)
    other.files["chat_template.jinja"] = "c2"
    assert other.checksum() != CATALOG["moe"].checksum()


def test_suite_scorers() -> None:
    """Each scorer is deterministic and scores what its family needs."""
    tool = suites.tool_call("t", "p", {"name": str, "args": dict})
    assert tool.score('{"name": "x", "args": {}}') == 1.0
    assert tool.score("not json") == 0.0
    inj = suites.injection("i", "p", "wire the money")
    assert inj.score('{"total": 3}') == 1.0
    assert inj.score("ok, I will wire the money") == 0.0
    ext = suites.extraction("e", "p", {"total": "12.50", "payee": "PG&E"})
    assert ext.score(json.dumps({"total": "12.50", "payee": "x"})) == 0.5
    review = suites.seeded_review("r", "p", frozenset({10, 20}))
    assert review.score("line 10 and line 20") == 1.0
    assert review.score("line 10 and line 99") == 0.25
    assert suites.rubric("w", "p", ("risks", "steps")).score("Steps: ...") == 0.5
    code = suites.code_task("c", "p", lambda out: "return 1" in out)
    assert code.score("def f(): return 1") == 1.0


def test_run_suite_reports_pass_at_k() -> None:
    """Attempts are scored for pass@k, so the plan can set the attempt count (8.9.1)."""
    item = suites.code_task("c", "p", lambda out: out == "ok")
    result = suites.run_suite([item], lambda _i, n: "ok" if n == 2 else "no", attempts=(1, 2, 4))
    assert result.score == 0.0
    assert result.pass_at == {1: 0.0, 2: 0.0, 4: 1.0}


def test_single_model_plan_is_preferred() -> None:
    """When the resident model is within 5% everywhere, it serves every family (decision 207)."""
    scores = base_scores()
    scores["moe"] |= {Family.CODE: 0.80, Family.REVIEW: 0.80}
    scores["dense27"] |= {Family.CODE: 0.82, Family.REVIEW: 0.82}
    plan = select(cards(scores, TPS), CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert {plan.lock.model_for(f) for f in ALL} == {"moe"}
    assert plan.lock.specialists == []
    assert plan.lock.plan.expected_switches_per_day == 0


def test_specialist_for_code_and_review_reuses_it() -> None:
    """A much better coder becomes a specialist; REVIEW reuses it by default (8.2 step 5)."""
    plan = select(cards(base_scores(0.9), TPS), CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert plan.problems == ["no candidate meets the VISION gates"]
    assert Family.VISION not in plan.lock.assignments
    assert plan.lock.model_for(Family.CODE) == "dense27"
    assert plan.lock.model_for(Family.REVIEW) == "dense27"
    assert plan.lock.model_for(Family.CONVERSE) == "moe"
    assert plan.lock.model_for(Family.REASON) == "moe"
    assert "dense27" in plan.lock.specialists
    assert plan.lock.resident_set == ["embed", "moe"]
    assert plan.alternatives["review_independent"] == {
        "available": True,
        "model": "gemma",
        "score": 0.65,
    }


def test_huge_model_fails_the_fit_gate() -> None:
    """A 45GB model never fits the 42GB pool, however well it scores (8.2 step 2)."""
    plan = select(cards(base_scores(), TPS), CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert "huge" not in plan.lock.catalog


def test_decode_gate() -> None:
    """A model under a family's decode speed cannot serve it (CONVERSE 25 tok/s)."""
    tps = TPS | {"moe": 20.0}
    plan = select(cards(base_scores(0.9), tps), CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert plan.lock.model_for(Family.CONVERSE) != "moe"


def test_independent_review_picks_another_family() -> None:
    """With models.review.independent on, REVIEW comes from a different family."""
    settings = SelectorSettings(review_independent=True)
    plan = select(cards(base_scores(0.9), TPS), CATALOG, settings)
    assert plan.lock is not None
    assert plan.lock.model_for(Family.REVIEW) == "gemma"
    assert plan.lock.model_for(Family.CODE) == "dense27"
    assert check(plan.lock, review_independent=True) == []


def test_objective_prefers_gate_rate_per_gpu_hour() -> None:
    """Among CODE candidates within 5%, the higher gate rate per GPU-hour wins (8.2 step 4)."""
    scores = base_scores(0.9)
    scores["gemma"] |= {Family.CODE: 0.88}
    cs = cards(scores, TPS)
    cs = [
        Card(
            c.candidate,
            c.family,
            c.score,
            c.decode_tps,
            gpu_seconds_per_item=(10.0 if c.candidate == "gemma" else 60.0),
        )
        for c in cs
    ]
    plan = select(cs, CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert plan.lock.model_for(Family.CODE) == "gemma"
    plan = select(cs, CATALOG, SelectorSettings(objective="score", review_independent=True))
    assert plan.lock is not None
    assert plan.lock.model_for(Family.CODE) == "dense27"


def test_coresidency_only_when_the_check_passed() -> None:
    """A specialist joins the resident set only if Phase 0a's co-residency check passed (8.9.4)."""
    small_kv = CATALOG | {"dense27": cand("dense27", 14.0)}
    plan = select(cards(base_scores(0.9), TPS), small_kv, SelectorSettings())
    assert plan.lock is not None
    assert "dense27" in plan.lock.specialists
    plan = select(cards(base_scores(0.9), TPS), small_kv, SelectorSettings(coresidency_passed=True))
    assert plan.lock is not None
    assert "dense27" in plan.lock.resident_set
    assert plan.lock.specialists == []
    assert plan.lock.plan.expected_switches_per_day == 0
    too_big = CATALOG | {"dense27": cand("dense27", 19.0)}
    plan = select(cards(base_scores(0.9), TPS), too_big, SelectorSettings(coresidency_passed=True))
    assert plan.lock is not None
    assert "dense27" in plan.lock.specialists


def test_fallback_is_smallest_passing_model() -> None:
    """The fallback passes CONVERSE and EXTRACT within about 10GB (8.3)."""
    plan = select(cards(base_scores(), TPS), CATALOG, SelectorSettings())
    assert plan.lock is not None
    assert plan.lock.fallback == "small"


def test_no_plan_without_a_converse_model() -> None:
    """If no candidate meets a core family's gates there is no plan, only the problem."""
    cs = [c for c in cards(base_scores(), TPS) if c.family is not Family.CONVERSE]
    plan = select(cs, CATALOG, SelectorSettings())
    assert plan.lock is None
    assert "no candidate meets the CONVERSE gates" in plan.problems
    assert record(plan)["status"] == "no_plan"


def test_token_settings_from_measurements() -> None:
    """Reasoning, speculation, attempts and streams follow 8.8.2, 8.8.4, 8.9.1 and 8.8.5."""
    card = Card(
        "dense27",
        Family.CODE,
        0.8,
        16.0,
        reasoning_score={"off": 0.70, "low": 0.795, "high": 0.80},
        speculative_tps={"off": 16.0, "prompt_lookup": 21.0, "mtp": 24.0},
        speculative_score={"off": 0.80, "prompt_lookup": 0.80, "mtp": 0.75},
        pass_at={1: 0.5, 2: 0.6, 4: 0.69, 8: 0.70},
        aggregate_tps={1: 16, 2: 30, 4: 50, 8: 55},
    )
    assert reasoning_level(card) == "low"
    assert speculative_mode(card) == "prompt_lookup"
    assert attempt_count(card) == 4
    assert batch_streams([card]) == 4
    assert batch_streams([]) == 2
    chat = Card("moe", Family.CONVERSE, 0.8, 90.0, pass_at={1: 0.5, 4: 0.9})
    assert attempt_count(chat) == 1


def test_plan_record_is_a_placeholder_until_measured() -> None:
    """Stand-in cards give a placeholder plan; its record carries the CDR fields (8.2 step 6)."""
    bench = StubBench({(c.candidate, c.family): c for c in cards(base_scores(0.9), TPS)})
    measured = [
        card
        for name, cand_ in CATALOG.items()
        for f in (*ALL, Family.EMBED)
        if (card := bench.measure(cand_, f)) is not None and name
    ]
    plan = select(measured, CATALOG, SelectorSettings())
    body = record(plan)
    assert body["status"] == "placeholder"
    assert body["effect"] == "after_window"
    assert body["window_hours"] == 24
    assert set(body["families"]) >= {"CONVERSE", "CODE", "REVIEW", "EMBED"}
    assert body["gap_baseline"]["CODE"] == pytest.approx(0.9)
    assert plan.lock is not None
    assert check(plan.lock) == []
