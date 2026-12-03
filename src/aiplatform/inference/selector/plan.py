"""The selector's plan: one model per family, the resident set and the token settings.

The rules are those of spec 8.2 steps 2 to 6 and 8.8 to 8.9:

- a candidate passes a family's gates when it has no errors, meets the family's decode speed,
  and fits the 42GB pool with its context target and the prompt-cache budget;
- CONVERSE and EMBED take their best candidate and are always resident;
- another family reuses a resident model whose score is within 5% of the family's best;
  otherwise interactive families take the best score, and batch families (CODE, REVIEW, REASON)
  take, among candidates within 5% of the best score, the highest gate rate per GPU-hour;
- a single-model plan (the CONVERSE model for every family) is preferred when it meets that 5%
  floor everywhere, because it removes nearly every swap (decision 207);
- REVIEW reuses the CODE model unless ``models.review.independent`` is on; the
  different-family plan is computed either way and kept in the record;
- a specialist joins the resident set only when the Phase 0a co-residency check passed and it
  fits beside it;
- per family: the cheapest reasoning level within 2% of the best, a speculative mode only if it
  is at least 10% faster with an unchanged score, the smallest attempt count within 2% of the
  best gate rate, and one plan-wide batch stream count (8.8.5).

The plan is published as a critical decision record (11.9) and becomes ``models.lock`` after its
veto window. Built from stand-in cards, its ``status`` is ``placeholder`` (decision 213).
"""

from dataclasses import dataclass, field
from typing import Any

from aiplatform.inference.families import GB, POOL_BYTES, SPECS, Family
from aiplatform.inference.lock import (
    FALLBACK_MAX_BYTES,
    PROMPT_CACHE_BYTES,
    Assignment,
    CatalogEntry,
    ModelsLock,
    PlanInfo,
    check,
    footprint,
)
from aiplatform.inference.selector.bench import REASONING_LEVELS, Card
from aiplatform.inference.selector.candidates import Candidate

ASSIGNED = (
    Family.CONVERSE,
    Family.EMBED,
    Family.REASON,
    Family.CODE,
    Family.REVIEW,
    Family.EXTRACT,
    Family.WRITE,
    Family.VISION,
)
OPTIONAL = frozenset({Family.VISION})
"""A family the plan may leave unassigned, with a problem noted, rather than fail."""


@dataclass(frozen=True)
class SelectorSettings:
    """The ``selector.*`` and ``models.*`` settings the plan reads.

    Attributes:
        objective: ``gate_rate_per_gpu_hour`` or ``score`` (8.2 step 4).
        review_independent: ``models.review.independent`` (off by default).
        coresidency_passed: The Phase 0a co-residency check result (25.4).
        daily_batches: Expected batch windows a day per specialist family, from task volumes.
        models_dir: Where weights live (5.5).
        measured: True only when every card came from this Mac.
    """

    objective: str = "gate_rate_per_gpu_hour"
    review_independent: bool = False
    coresidency_passed: bool = False
    daily_batches: dict[Family, float] = field(default_factory=dict)
    models_dir: str = "/Volumes/Data/models"
    measured: bool = False


@dataclass
class Plan:
    """A proposed plan: the lock it would write, the reasons, and what failed."""

    lock: ModelsLock | None
    chosen: dict[Family, Card]
    runner_up: dict[Family, Card | None]
    alternatives: dict[str, Any]
    problems: list[str]


def fits(candidate: Candidate, context: int) -> bool:
    """Weights, KV cache at ``context`` and the prompt-cache budget fit the pool alone."""
    need = candidate.size_gb * GB + candidate.kv_bytes_per_token * context + PROMPT_CACHE_BYTES
    return need <= POOL_BYTES


def passes_gates(card: Card, candidate: Candidate) -> bool:
    """The hardware gates of 8.2 step 2 for the card's family."""
    spec = SPECS[card.family]
    return (
        card.errors == 0
        and card.decode_tps >= spec.min_decode_tps
        and fits(candidate, spec.context_target)
    )


def eligible(cards: list[Card], catalog: dict[str, Candidate], family: Family) -> list[Card]:
    """A family's cards that pass the gates, best score first, faster first on ties."""
    passing = [c for c in cards if c.family is family and passes_gates(c, catalog[c.candidate])]
    return sorted(passing, key=lambda c: (-c.score, -c.decode_tps))


def within(card: Card, best: Card, margin: float = 0.05) -> bool:
    """Whether a card scores within ``margin`` of the best."""
    return card.score >= best.score * (1 - margin)


def pick(
    family: Family, options: list[Card], resident: set[str], settings: SelectorSettings
) -> Card:
    """The family's model under 8.2 step 4."""
    best = options[0]
    reuse = [c for c in options if c.candidate in resident and within(c, best)]
    if reuse:
        return reuse[0]
    if family in (Family.CODE, Family.REVIEW, Family.REASON) and (
        settings.objective == "gate_rate_per_gpu_hour"
    ):
        close = [c for c in options if within(c, best)]
        return max(close, key=lambda c: (c.gate_rate_per_gpu_hour(), c.decode_tps))
    return best


def reasoning_level(card: Card) -> str:
    """The cheapest reasoning level within 2% of the best (8.8.2)."""
    if not card.reasoning_score:
        return "off"
    best = max(card.reasoning_score.values())
    for level in REASONING_LEVELS:
        if level in card.reasoning_score and card.reasoning_score[level] >= best * 0.98:
            return level
    return "off"


def speculative_mode(card: Card) -> str:
    """The fastest mode at least 10% over ``off`` with an unchanged score (8.8.4)."""
    base = card.speculative_tps.get("off", card.decode_tps)
    base_score = card.speculative_score.get("off", card.score)
    options = [
        (tps, mode)
        for mode, tps in card.speculative_tps.items()
        if mode != "off"
        and tps >= base * 1.10
        and abs(card.speculative_score.get(mode, -1.0) - base_score) <= 0.01
    ]
    return max(options)[1] if options else "off"


def attempt_count(card: Card) -> int:
    """The smallest attempt count within 2% of the best gate rate (8.9.1); 1 for chat."""
    if card.family not in (Family.CODE, Family.REVIEW, Family.REASON) or not card.pass_at:
        return 1
    best = max(card.pass_at.values())
    return min(k for k, rate in card.pass_at.items() if rate >= best * 0.98)


def batch_streams(cards: list[Card]) -> int:
    """The largest stream count that beats half its count by 15% on every card (8.8.5)."""
    chosen = 2
    measured = [c.aggregate_tps for c in cards if c.aggregate_tps]
    if not measured:
        return chosen
    chosen = 1
    for n in (2, 4, 8):
        if all(n in a and n // 2 in a and a[n] >= 1.15 * a[n // 2] for a in measured):
            chosen = n
        else:
            break
    return chosen


def fallback_model(cards: list[Card], catalog: dict[str, Candidate]) -> str | None:
    """The smallest candidate passing CONVERSE and EXTRACT within about 10GB (8.3)."""
    passing = [
        {c.candidate for c in eligible(cards, catalog, fam)}
        for fam in (Family.CONVERSE, Family.EXTRACT)
    ]
    small = [n for n in passing[0] & passing[1] if catalog[n].size_gb * GB <= FALLBACK_MAX_BYTES]
    return min(small, key=lambda n: catalog[n].size_gb) if small else None


def select(cards: list[Card], catalog: dict[str, Candidate], settings: SelectorSettings) -> Plan:
    """Build the plan from benchmark cards."""
    options = {fam: eligible(cards, catalog, fam) for fam in ASSIGNED}
    problems = [
        f"no candidate meets the {fam} gates"
        for fam in ASSIGNED
        if not options[fam] and fam not in OPTIONAL
    ]
    fallback = fallback_model(cards, catalog)
    if fallback is None:
        problems.append("no fallback candidate passes CONVERSE and EXTRACT within 10GB")
    if problems or fallback is None:
        return Plan(None, {}, {}, {}, problems)
    chosen = _choose(options, settings)
    independent = _independent_review(options, chosen, catalog)
    if settings.review_independent and independent["available"]:
        chosen[Family.REVIEW] = independent["card"]
    lock = _lock(chosen, options, catalog, settings, fallback)
    problems = check(lock, review_independent=settings.review_independent)
    problems += [f"no candidate meets the {fam} gates" for fam in OPTIONAL if not options[fam]]
    runner_up = {fam: _runner_up(options[fam], card) for fam, card in chosen.items()}
    alternatives = {
        "review_independent": {k: v for k, v in independent.items() if k != "card"},
    }
    return Plan(lock, chosen, runner_up, alternatives, problems)


def _choose(options: dict[Family, list[Card]], settings: SelectorSettings) -> dict[Family, Card]:
    """Every family's card, the single-model plan first."""
    conv = options[Family.CONVERSE][0]
    chosen = {Family.CONVERSE: conv, Family.EMBED: options[Family.EMBED][0]}
    rest = [f for f in ASSIGNED if f not in chosen and options[f]]
    single = {f: _card_for(options[f], conv.candidate) for f in rest}
    if all(c is not None and within(c, options[f][0]) for f, c in single.items()):
        chosen.update({f: c for f, c in single.items() if c is not None})
        return chosen
    resident = {conv.candidate}
    for fam in rest:
        chosen[fam] = pick(fam, options[fam], resident, settings)
    if not settings.review_independent:
        code_on_review = _card_for(options[Family.REVIEW], chosen[Family.CODE].candidate)
        if code_on_review is not None:
            chosen[Family.REVIEW] = code_on_review
    return chosen


def _card_for(options: list[Card], name: str) -> Card | None:
    """The card for model ``name`` among a family's options."""
    return next((c for c in options if c.candidate == name), None)


def _runner_up(options: list[Card], chosen: Card) -> Card | None:
    """The best other model for the family."""
    return next((c for c in options if c.candidate != chosen.candidate), None)


def _independent_review(
    options: dict[Family, list[Card]], chosen: dict[Family, Card], catalog: dict[str, Candidate]
) -> dict[str, Any]:
    """The different-family REVIEW choice, benchmarked and recorded either way (24.1)."""
    origins = {catalog[chosen[f].candidate].family_of_origin for f in (Family.CODE, Family.REASON)}
    other = [
        c for c in options[Family.REVIEW] if catalog[c.candidate].family_of_origin not in origins
    ]
    if not other:
        return {"available": False}
    card = other[0]
    return {"available": True, "model": card.candidate, "score": card.score, "card": card}


def _lock(
    chosen: dict[Family, Card],
    options: dict[Family, list[Card]],
    catalog: dict[str, Candidate],
    settings: SelectorSettings,
    fallback: str,
) -> ModelsLock:
    """The ``models.lock`` the plan would write."""
    assignments = {fam: _assignment(card, options[fam]) for fam, card in chosen.items()}
    names = {a.model for a in assignments.values()} | {fallback}
    names |= {a.strong_model for a in assignments.values() if a.strong_model}
    entries = {n: _entry(catalog[n], settings.models_dir) for n in sorted(names)}
    resident = sorted({chosen[Family.CONVERSE].candidate, chosen[Family.EMBED].candidate})
    specialists = sorted({a.model for a in assignments.values()} - set(resident))
    lock = ModelsLock(
        catalog=entries,
        assignments=assignments,
        resident_set=resident,
        specialists=specialists,
        fallback=fallback,
        plan=PlanInfo(
            "<CDR id>",
            "<after veto window>",
            0.0,
            batch_streams(list(chosen.values())),
            "measured" if settings.measured else "placeholder",
        ),
    )
    _co_reside(lock, settings)
    switches = sum(settings.daily_batches.get(f, 1.0) for f in _specialist_families(lock))
    lock.plan = PlanInfo(**{**lock.plan.__dict__, "expected_switches_per_day": switches})
    return lock


def _assignment(card: Card, options: list[Card]) -> Assignment:
    """A family's assignment with its token settings."""
    strong = options[0].candidate if options[0].candidate != card.candidate else ""
    return Assignment(
        model=card.candidate,
        score=card.score,
        decode_tps=card.decode_tps,
        engine=card.engine,
        context_target=max(card.effective_context, SPECS[card.family].context_target),
        reasoning=reasoning_level(card),
        speculative=speculative_mode(card),
        ttc_candidates=attempt_count(card),
        strong_model=strong,
    )


def _entry(candidate: Candidate, models_dir: str) -> CatalogEntry:
    """A catalog entry for a chosen candidate."""
    return CatalogEntry(
        repo=candidate.repo,
        revision=candidate.revision,
        sha256=candidate.checksum(),
        quant=candidate.quant,
        family_of_origin=candidate.family_of_origin,
        license=candidate.license,
        size_gb=candidate.size_gb,
        path=f"{models_dir}/{candidate.name}",
        kv_bytes_per_token=candidate.kv_bytes_per_token,
    )


def _co_reside(lock: ModelsLock, settings: SelectorSettings) -> None:
    """Move specialists into the resident set when co-residency passed and they fit (8.2)."""
    if not settings.coresidency_passed:
        return
    for name in list(lock.specialists):
        if footprint(lock, [*lock.resident_set, name]) <= POOL_BYTES:
            lock.resident_set.append(name)
            lock.specialists.remove(name)


def _specialist_families(lock: ModelsLock) -> set[Family]:
    """Families served only in batch windows."""
    return {f for f, a in lock.assignments.items() if a.model in lock.specialists}


def record(plan: Plan) -> dict[str, Any]:
    """The plan as the body of its critical decision record (8.2 step 6, 11.9)."""
    if plan.lock is None:
        return {"status": "no_plan", "problems": plan.problems}

    def name(card: Card | None) -> str | None:
        return card.candidate if card else None

    per_family = {
        str(fam): {
            "model": card.candidate,
            "runner_up": name(plan.runner_up[fam]),
            "score": card.score,
            "decode_tps": card.decode_tps,
            "engine": card.engine,
            "gate_rate_per_gpu_hour": round(card.gate_rate_per_gpu_hour(), 1),
            "reasoning": plan.lock.assignments[fam].reasoning,
            "speculative": plan.lock.assignments[fam].speculative,
            "ttc_candidates": plan.lock.assignments[fam].ttc_candidates,
        }
        for fam, card in plan.chosen.items()
    }
    return {
        "title": "Model assignment plan",
        "criteria": "model selection (8.2 step 6)",
        "effect": "after_window",
        "window_hours": 24,
        "status": plan.lock.plan.status,
        "families": per_family,
        "resident_set": plan.lock.resident_set,
        "specialists": plan.lock.specialists,
        "expected_switches_per_day": plan.lock.plan.expected_switches_per_day,
        "batch_streams": plan.lock.plan.batch_streams,
        "alternatives": plan.alternatives,
        "gap_baseline": {str(f): c.score for f, c in plan.chosen.items()},
        "problems": plan.problems,
    }
