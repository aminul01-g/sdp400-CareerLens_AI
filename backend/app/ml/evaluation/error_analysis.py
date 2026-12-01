"""Error analysis with bootstrap confidence intervals for the matching engine.

The headline evaluation in ``docs/evaluation_report.md`` reports point
estimates — top-1 0.692, top-3 1.000, MRR 0.840 — on 26 labelled profiles.
A point estimate on 26 profiles is a thin claim: one profile is worth 0.038
of any of those numbers, so the intervals around them are the honest version
of the result. This module computes those intervals and lists the individual
failures behind the top-1 number, so a reader can see *which* profiles the
engine gets wrong and *why*, instead of only how many.

Method
------
The bootstrap resamples **profiles**, not roles or skills: one resample draws
26 profiles with replacement from the same 26 labelled profiles and recomputes
each metric on that draw. The interval is the percentile interval (2.5th to
97.5th percentile of the resampled means) for a 95% confidence level. The
resampling is seeded, so two runs with the same seed produce byte-identical
intervals; the seed is recorded in the report and in :class:`ErrorAnalysis`.

What the intervals are, and are not
------------------------------------
A bootstrap interval quantifies the sampling uncertainty *inside this label
set*: how much the metric would move if the same 26-profile population were
re-drawn. It does not quantify the uncertainty about the label set itself —
the labels are not independent of the knowledge base, the profiles are
synthetic and hand-built, and 26 profiles drawn deliberately (including
near-boundary cases) are not a random sample of real users. The top-3
interval is degenerate at [1.000, 1.000] because all 26 profiles hit the
top-3, so the bootstrap sees zero variance; that is a property of the
observed data, not evidence that the true top-3 rate is 1.000. See the
report's "What the confidence intervals do NOT prove" section for the rest.

Failure patterns
----------------
A top-1 failure is classified from the two score components of the expected
role against the role that actually won:

* ``exact-tie`` — the two compatibilities are equal and the ranking was
  decided by the ranker's ``job_role_id`` tie-break, not by score.
* ``outscored-on-both`` — the winner beats the expected role on skill
  coverage *and* on TF-IDF similarity.
* ``coverage-gap`` — the winner's skill coverage is higher while the profile
  text favoured the expected role; the profile covers the winner's required
  skills better than the expected role's.
* ``tfidf-overrides-coverage`` — skill coverage favoured the expected role,
  but the profile text similarity favoured the winner enough to flip the
  ranking.

Each failure also lists the expected role's heaviest required skills the
profile does not declare at all — the concrete "missing skill" behind a
coverage gap, rather than a restatement of the score.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from random import Random
from typing import Any

from app.ml.evaluation import harness, tuning
from app.ml.evaluation.harness import (
    TARGET_TOP3_HIT_RATE,
    EvaluationResult,
    LabelledProfile,
)
from app.ml.evaluation.metrics import Metrics, rank_of
from app.ml.evaluation.signal_study import EVALUATION_TODAY
from app.ml.ranker import DEFAULT_TFIDF_WEIGHT, RoleSpec, rank
from app.ml.taxonomy import Taxonomy
from app.ml.taxonomy import load as load_taxonomy

__all__ = [
    "DEFAULT_CONFIDENCE",
    "DEFAULT_N_RESAMPLES",
    "DEFAULT_SEED",
    "GENERATED_AT",
    "NEAR_TIE_GAP",
    "BootstrapCI",
    "ErrorAnalysis",
    "FailureRecord",
    "analyse_errors",
    "bootstrap_all_metrics",
    "bootstrap_ci",
    "classify_failure",
    "per_profile_values",
    "render_markdown",
    "write_report",
]

#: Fixed so two runs of the committed report are byte-identical.
GENERATED_AT = "2026-12-01"

#: Bootstrap defaults. 10,000 resamples is the floor the task sets; the seed
#: is recorded in the report so the intervals are reproducible exactly.
DEFAULT_N_RESAMPLES = 10_000
DEFAULT_SEED = 20261201
DEFAULT_CONFIDENCE = 0.95

#: A top-1 score gap below this is called a near-tie in the report: the two
#: roles are within 0.02 of each other, less than one profile's worth of
#: top-1 (1/26 = 0.038), so the ordering is noise rather than a real margin.
NEAR_TIE_GAP = 0.02

#: The smallest resample count accepted: below 100 the percentile tails are
#: determined by a handful of draws and the interval is not stable.
MIN_RESAMPLES = 100

#: Patterns a top-1 failure can be classified into; see the module docstring.
PATTERNS = ("exact-tie", "outscored-on-both", "coverage-gap", "tfidf-overrides-coverage")

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MARKDOWN_REPORT = _BACKEND_ROOT.parent / "docs" / "EVALUATION-ERROR-ANALYSIS.md"


# --------------------------------------------------------------------------- #
# bootstrap
# --------------------------------------------------------------------------- #


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolation percentile of an already-sorted sample."""
    if not sorted_values:
        raise ValueError("cannot take a percentile of an empty sample")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = q * (len(sorted_values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = position - lower
    return sorted_values[lower] * (1.0 - fraction) + sorted_values[upper] * fraction


@dataclass(frozen=True, slots=True)
class BootstrapCI:
    """A percentile bootstrap interval for one metric."""

    metric: str
    point_estimate: float
    lower: float
    upper: float
    n_resamples: int
    seed: int
    confidence: float

    @property
    def width(self) -> float:
        return round(self.upper - self.lower, 6)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def bootstrap_ci(
    values: Sequence[float],
    *,
    metric: str,
    n_resamples: int = DEFAULT_N_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
) -> BootstrapCI:
    """Percentile bootstrap interval for the mean of ``values``.

    ``values`` is one number per profile (a 0/1 hit, or a reciprocal rank).
    Each resample draws ``len(values)`` profiles with replacement and takes
    the mean; the interval is the ``(1 - confidence) / 2`` and
    ``1 - (1 - confidence) / 2`` percentiles of the resampled means. The
    random stream is seeded, so the interval is exactly reproducible.
    """
    if not values:
        raise ValueError("cannot bootstrap an empty sample")
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be between 0 and 1, got {confidence}")
    if n_resamples < MIN_RESAMPLES:
        raise ValueError(
            f"n_resamples must be at least {MIN_RESAMPLES}, got {n_resamples}"
        )

    rng = Random(seed)
    n = len(values)
    means = [statistics.fmean(rng.choices(values, k=n)) for _ in range(n_resamples)]
    means.sort()
    alpha = 1.0 - confidence
    return BootstrapCI(
        metric=metric,
        point_estimate=round(statistics.fmean(values), 6),
        lower=round(_percentile(means, alpha / 2.0), 6),
        upper=round(_percentile(means, 1.0 - alpha / 2.0), 6),
        n_resamples=n_resamples,
        seed=seed,
        confidence=confidence,
    )


def per_profile_values(
    expected: Sequence[str],
    predictions: Sequence[Sequence[str]],
    *,
    k: int = 3,
) -> dict[str, list[float]]:
    """One number per profile for each headline metric.

    Top-1 and top-3 contribute 0/1 hits; MRR contributes the reciprocal rank
    (0 for a miss), which is exactly the per-profile value the mean is taken
    over. Keeping the per-profile values explicit is what makes the bootstrap
    a resample over profiles rather than over an opaque aggregate.
    """
    if len(expected) != len(predictions):
        raise ValueError(
            f"labels/predictions length mismatch: {len(expected)} labels, "
            f"{len(predictions)} predictions"
        )
    if not expected:
        raise ValueError("cannot score an empty label set")
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")

    top1: list[float] = []
    topk: list[float] = []
    mrr: list[float] = []
    for want, got in zip(expected, predictions, strict=True):
        top1.append(1.0 if got and got[0] == want else 0.0)
        topk.append(1.0 if want in got[:k] else 0.0)
        position = rank_of(want, got)
        mrr.append(1.0 / position if position else 0.0)
    return {"top1_accuracy": top1, "top3_hit_rate": topk, "mean_reciprocal_rank": mrr}


def bootstrap_all_metrics(
    expected: Sequence[str],
    predictions: Sequence[Sequence[str]],
    *,
    k: int = 3,
    n_resamples: int = DEFAULT_N_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
) -> tuple[BootstrapCI, ...]:
    """Bootstrap intervals for top-1, top-3 and MRR, in that order."""
    values = per_profile_values(expected, predictions, k=k)
    return tuple(
        bootstrap_ci(
            values[name],
            metric=name,
            n_resamples=n_resamples,
            seed=seed,
            confidence=confidence,
        )
        for name in ("top1_accuracy", "top3_hit_rate", "mean_reciprocal_rank")
    )


# --------------------------------------------------------------------------- #
# failure classification
# --------------------------------------------------------------------------- #


def classify_failure(
    *,
    expected_coverage: float,
    expected_tfidf: float,
    top1_coverage: float,
    top1_tfidf: float,
    score_gap: float,
) -> str:
    """Classify one top-1 failure from the two roles' score components.

    The classification is a function of the components only, so the same
    numbers always give the same pattern and the pattern can be checked by
    hand from the failure table.
    """
    if score_gap == 0.0:
        return "exact-tie"
    coverage_favours_expected = expected_coverage >= top1_coverage
    tfidf_favours_expected = expected_tfidf >= top1_tfidf
    if coverage_favours_expected and tfidf_favours_expected:
        # Unreachable when the gap is non-zero: the winner cannot outscore a
        # role that beats it on both components. Kept as a guard so a future
        # weight change cannot silently produce a nonsense pattern.
        return "exact-tie"
    if not coverage_favours_expected and not tfidf_favours_expected:
        return "outscored-on-both"
    if not coverage_favours_expected:
        return "coverage-gap"
    return "tfidf-overrides-coverage"


@dataclass(frozen=True, slots=True)
class FailureRecord:
    """One profile where the top-1 prediction was not the expected role."""

    profile_id: str
    expected_role: str
    expected_family: str
    top1_role: str
    expected_rank: int
    score_gap: float
    top1_compatibility: float
    expected_compatibility: float
    expected_coverage: float
    expected_tfidf: float
    top1_coverage: float
    top1_tfidf: float
    pattern: str
    missing_skills: tuple[tuple[str, float], ...]

    @property
    def is_near_tie(self) -> bool:
        return self.score_gap < NEAR_TIE_GAP

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["is_near_tie"] = self.is_near_tie
        return payload


def _missing_skills(
    profile: LabelledProfile,
    role_spec: RoleSpec,
    skill_ids: Mapping[str, int],
    skill_id_to_slug: Mapping[int, str],
) -> tuple[tuple[str, float], ...]:
    """The expected role's heaviest required skills the profile never declares.

    Sorted by requirement weight, heaviest first, capped at three: the point
    is the concrete gap, not an exhaustive list. A profile that declares every
    required skill returns an empty tuple, which is itself informative — its
    failure is not a missing skill.
    """
    declared = {skill_ids[slug] for slug, _ in profile.skills}
    missing = [
        (skill_id_to_slug[skill_id], weight)
        for skill_id, weight in role_spec.required_skills.items()
        if skill_id not in declared and skill_id in skill_id_to_slug
    ]
    missing.sort(key=lambda item: (-item[1], item[0]))
    return tuple(missing[:3])


# --------------------------------------------------------------------------- #
# full analysis
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class ErrorAnalysis:
    """Bootstrap intervals and per-profile failures for one evaluation run."""

    coverage_weight: float
    tfidf_weight: float
    n_profiles: int
    n_roles: int
    n_skills: int
    n_requirements: int
    threshold: float
    metrics: Metrics
    confidence_intervals: tuple[BootstrapCI, ...]
    failures: tuple[FailureRecord, ...]
    n_resamples: int
    seed: int
    confidence: float
    generated_at: str = GENERATED_AT

    @property
    def n_failures(self) -> int:
        return len(self.failures)

    @property
    def n_near_ties(self) -> int:
        return sum(1 for failure in self.failures if failure.is_near_tie)

    def ci_for(self, metric: str) -> BootstrapCI:
        for interval in self.confidence_intervals:
            if interval.metric == metric:
                return interval
        raise KeyError(f"no bootstrap interval for metric {metric!r}")

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["n_failures"] = self.n_failures
        payload["n_near_ties"] = self.n_near_ties
        return payload


def analyse_errors(
    profiles: Sequence[LabelledProfile],
    role_specs: Sequence[RoleSpec],
    *,
    taxonomy: Taxonomy | None = None,
    skill_ids: Mapping[str, int] | None = None,
    roles_path: Path = harness.DEFAULT_ROLES_PATH,
    taxonomy_path: Path = harness.DEFAULT_TAXONOMY_PATH,
    coverage_weight: float = tuning.DEFAULT_COVERAGE_WEIGHT,
    tfidf_weight: float = DEFAULT_TFIDF_WEIGHT,
    n_resamples: int = DEFAULT_N_RESAMPLES,
    seed: int = DEFAULT_SEED,
    confidence: float = DEFAULT_CONFIDENCE,
    today: date | None = EVALUATION_TODAY,
) -> ErrorAnalysis:
    """Run the headline evaluation, then bootstrap it and dissect its failures.

    The headline metrics come from :func:`harness.evaluate` on the same
    inputs, so the point estimates here are the committed report's numbers by
    construction, not a second implementation that could drift. The failures
    are re-ranked individually to recover the winning role's components, which
    the headline outcome does not carry.
    """
    tax = taxonomy if taxonomy is not None else load_taxonomy(str(taxonomy_path))
    ids = dict(skill_ids) if skill_ids is not None else harness.load_taxonomy_index(taxonomy_path)
    skill_id_to_slug = {skill_id: slug for slug, skill_id in ids.items()}
    specs_by_slug = {spec.slug: spec for spec in role_specs}
    skill_names = {entry.skill_id: (entry.name, entry.category) for entry in tax.skills}
    seniorities = harness.load_seniorities(roles_path)

    result: EvaluationResult = harness.evaluate(
        profiles,
        role_specs,
        coverage_weight=coverage_weight,
        tfidf_weight=tfidf_weight,
        taxonomy=tax,
        skill_ids=ids,
        roles_path=roles_path,
        taxonomy_path=taxonomy_path,
        today=today,
    )

    expected = [outcome.expected_role for outcome in result.outcomes]
    predictions = [outcome.ranked_roles for outcome in result.outcomes]
    intervals = bootstrap_all_metrics(
        expected,
        predictions,
        n_resamples=n_resamples,
        seed=seed,
        confidence=confidence,
    )

    profiles_by_id = {profile.id: profile for profile in profiles}
    failures: list[FailureRecord] = []
    for outcome in result.outcomes:
        if outcome.is_top1_hit:
            continue
        profile = profiles_by_id[outcome.id]
        ranked = rank(
            harness._build_snapshot(profile, ids, tax),
            role_specs,
            coverage_weight=coverage_weight,
            tfidf_weight=tfidf_weight,
            top_n=None,
            skill_names=skill_names,
            role_seniorities=seniorities,
            today=today,
        )
        by_slug = {score.slug: score for score in ranked}
        winner = by_slug[outcome.top1_role]
        gap = round(winner.compatibility - outcome.expected_compatibility, 6)
        failures.append(
            FailureRecord(
                profile_id=outcome.id,
                expected_role=outcome.expected_role,
                expected_family=outcome.expected_family,
                top1_role=outcome.top1_role,
                expected_rank=outcome.expected_rank,
                score_gap=gap,
                top1_compatibility=round(winner.compatibility, 6),
                expected_compatibility=outcome.expected_compatibility,
                expected_coverage=outcome.coverage,
                expected_tfidf=outcome.tfidf_similarity,
                top1_coverage=round(winner.skill_coverage, 6),
                top1_tfidf=round(winner.tfidf_similarity, 6),
                pattern=classify_failure(
                    expected_coverage=outcome.coverage,
                    expected_tfidf=outcome.tfidf_similarity,
                    top1_coverage=winner.skill_coverage,
                    top1_tfidf=winner.tfidf_similarity,
                    score_gap=gap,
                ),
                missing_skills=_missing_skills(
                    profile,
                    specs_by_slug[outcome.expected_role],
                    ids,
                    skill_id_to_slug,
                ),
            )
        )

    return ErrorAnalysis(
        coverage_weight=result.coverage_weight,
        tfidf_weight=result.tfidf_weight,
        n_profiles=result.n_profiles,
        n_roles=len(role_specs),
        n_skills=len(tax.skills),
        n_requirements=sum(len(spec.required_skills) for spec in role_specs),
        threshold=TARGET_TOP3_HIT_RATE,
        metrics=result.metrics,
        confidence_intervals=intervals,
        failures=tuple(failures),
        n_resamples=n_resamples,
        seed=seed,
        confidence=confidence,
    )


# --------------------------------------------------------------------------- #
# reporting
# --------------------------------------------------------------------------- #


def render_markdown(analysis: ErrorAnalysis) -> str:
    """Render ``docs/EVALUATION-ERROR-ANALYSIS.md``.

    The numbers are formatted from the analysis object, never typed by hand,
    so the document cannot disagree with the run that produced it. The
    limitations section is given the same prominence as the intervals: an
    interval that looks precise on 26 synthetic profiles is the easiest way
    this report could mislead.
    """
    lines: list[str] = []
    add = lines.append
    confidence_pct = int(round(analysis.confidence * 100))

    add("# CareerLens Error Analysis — Bootstrap Confidence Intervals")
    add("")
    add(f"Generated: {analysis.generated_at}  ")
    add(
        f"Weights: skill coverage **{analysis.coverage_weight:g}** / "
        f"tf-idf **{analysis.tfidf_weight:g}**, over {analysis.n_roles} job roles, "
        f"{analysis.n_skills} skills and {analysis.n_requirements} role requirements, "
        f"on {analysis.n_profiles} labelled profiles."
    )
    add("")
    add("Reproduce with:")
    add("")
    add("```bash")
    add("cd backend && python -m scripts.evaluate_error_analysis")
    add("```")
    add("")

    add("## Method")
    add("")
    add(
        "The point estimates are the committed evaluation's numbers, recomputed "
        "from the same label file and knowledge base by `harness.evaluate` — "
        "not a second implementation. The intervals come from a nonparametric "
        "bootstrap over **profiles**: one resample draws "
        f"{analysis.n_profiles} profiles with replacement from the same "
        f"{analysis.n_profiles} labelled profiles and recomputes each metric on "
        "that draw. The reported interval is the percentile interval — the "
        f"{(1 - analysis.confidence) / 2:.3f} and "
        f"{1 - (1 - analysis.confidence) / 2:.3f} quantiles of the resampled "
        "means — at the "
        f"{confidence_pct}% level, from {analysis.n_resamples:,} resamples with "
        f"fixed seed `{analysis.seed}`. The seed is recorded so the intervals "
        "are exactly reproducible; re-running with the same seed gives "
        "byte-identical intervals."
    )
    add("")
    add(
        "The resampling unit matters: profiles are resampled, not roles or "
        "skills, because the profile is the unit the metrics are averaged over. "
        "A resample that draws the same hard profile three times is the "
        "bootstrap's way of asking how much the metric depends on that one "
        "profile — and on 26 profiles, the answer is: a lot."
    )
    add("")

    add("## Headline metrics with intervals")
    add("")
    add("| Metric | Point estimate | "
        f"{confidence_pct}% CI | CI width |")
    add("| --- | --- | --- | --- |")
    for name, label in (
        ("top1_accuracy", "Top-1 accuracy"),
        ("top3_hit_rate", "Top-3 hit rate"),
        ("mean_reciprocal_rank", "Mean reciprocal rank"),
    ):
        interval = analysis.ci_for(name)
        add(
            f"| {label} | {interval.point_estimate:.3f} "
            f"| [{interval.lower:.3f}, {interval.upper:.3f}] "
            f"| {interval.width:.3f} |"
        )
    add("")
    add(
        f"The top-3 target is {analysis.threshold:.2f} (the proposal's committed "
        "threshold). The top-3 interval sits entirely above it — but read the "
        "next section before taking comfort from that, because the top-3 "
        "interval is degenerate."
    )
    add("")

    add("## Reading the intervals")
    add("")
    top1 = analysis.ci_for("top1_accuracy")
    top3 = analysis.ci_for("top3_hit_rate")
    mrr = analysis.ci_for("mean_reciprocal_rank")
    add(
        f"Top-1 accuracy is {top1.point_estimate:.3f} with a "
        f"{confidence_pct}% interval of [{top1.lower:.3f}, {top1.upper:.3f}]. "
        f"That interval is {top1.width:.3f} wide — roughly "
        f"{top1.width / (1.0 / analysis.n_profiles):.0f} profiles' worth of "
        "top-1 — which is the honest size of the uncertainty on this label "
        "set. Any claim that distinguishes two weight settings, two engines or "
        "two label sets by less than that width is a claim the data cannot "
        "support."
    )
    add("")
    add(
        f"Mean reciprocal rank is {mrr.point_estimate:.3f} "
        f"[{mrr.lower:.3f}, {mrr.upper:.3f}]. It is narrower than the top-1 "
        "interval because a reciprocal rank degrades gracefully — a profile "
        "whose expected role falls to rank 2 or 3 still contributes 0.5 or "
        "0.33 instead of 0 — so the metric is less hostage to any single "
        "profile."
    )
    add("")
    add(
        f"The top-3 interval is [{top3.lower:.3f}, {top3.upper:.3f}] — "
        "degenerate, because all "
        f"{analysis.n_profiles} profiles hit the top-3 and every resample "
        "therefore averages 1.000. A bootstrap cannot see profiles that do "
        "not exist, so this interval says nothing about the true top-3 rate on "
        "new profiles. The rule of three gives the missing bound: with 0 "
        f"misses in {analysis.n_profiles} trials, the 95% upper bound on the "
        "miss rate is approximately 3/"
        f"{analysis.n_profiles} = {3 / analysis.n_profiles:.3f}, so the true "
        f"top-3 rate could plausibly be as low as "
        f"{1 - 3 / analysis.n_profiles:.3f}. The 1.000 is a property of this "
        "label set, not a guarantee about the next profile."
    )
    add("")

    add("## Per-profile failures (top-1 misses)")
    add("")
    if not analysis.failures:
        add("No top-1 failures on this label set.")
        add("")
    else:
        add(
            f"{analysis.n_failures} of {analysis.n_profiles} profiles miss on "
            f"top-1. Of those, {analysis.n_near_ties} "
            f"{'is' if analysis.n_near_ties == 1 else 'are'} a near-tie "
            f"(score gap below {NEAR_TIE_GAP}), where the ordering is noise rather "
            "than a real margin. The gap is top-1 compatibility minus expected "
            "compatibility; the missing skills are the expected role's heaviest "
            "required skills the profile does not declare at all."
        )
        add("")
        add(
            "| ID | Expected role | Top-1 prediction | Rank | Gap | Pattern | "
            "Missing skills (weight) |"
        )
        add("| --- | --- | --- | --- | --- | --- | --- |")
        for failure in analysis.failures:
            missing = (
                ", ".join(
                    f"{slug} ({weight:g})" for slug, weight in failure.missing_skills
                )
                or "none — declares every required skill"
            )
            add(
                f"| {failure.profile_id} | {failure.expected_role} | "
                f"{failure.top1_role} | {failure.expected_rank} | "
                f"{failure.score_gap:.3f} | {failure.pattern} | {missing} |"
            )
        add("")
        add("Failure patterns in this run:")
        add("")
        pattern_counts = {
            pattern: sum(1 for f in analysis.failures if f.pattern == pattern)
            for pattern in PATTERNS
        }
        for pattern in PATTERNS:
            if pattern_counts[pattern]:
                add(f"- **{pattern}** — {pattern_counts[pattern]} profile(s).")
        add("")
        dominant, dominant_count = max(
            pattern_counts.items(), key=lambda item: item[1]
        )
        worst_rank = max(f.expected_rank for f in analysis.failures)
        n_rank2 = sum(1 for f in analysis.failures if f.expected_rank == 2)
        add(
            "What the patterns say, taken together: the most common failure is "
            f"**{dominant}** ({dominant_count} of {analysis.n_failures}). The "
            f"expected role is rank 2 in {n_rank2} of {analysis.n_failures} "
            f"failures and never falls below rank {worst_rank}, and the shortlist "
            f"itself never misses — which is why the top-3 rate stays at "
            f"{analysis.metrics.top3_hit_rate:.3f} while top-1 sits at "
            f"{analysis.metrics.top1_accuracy:.3f}. The engine's failure mode on "
            "this set is *ordering within a good shortlist*, not *missing the "
            "answer*."
        )
        add("")

    add("## What the confidence intervals do NOT prove")
    add("")
    add(
        "- **They do not prove the true top-1 rate is inside the interval.** A "
        "bootstrap interval is a statement about resampling this label set, "
        "not about the world. If the label set is unrepresentative, the "
        "interval is precisely wrong."
    )
    add(
        "- **They do not fix the label circularity.** Every label was assigned "
        "by reading the same required-skill sets the engine scores against "
        "(see `docs/evaluation_report.md`, Threats to validity). Resampling "
        "circular labels gives a precise interval around a circular number."
    )
    add(
        "- **They do not generalise to real users.** The 26 profiles are "
        "synthetic, hand-built and deliberately uneven, not a random sample of "
        "real candidates. No interval computed from them describes the next "
        "real profile."
    )
    add(
        "- **They do not compare engines.** Overlapping intervals between two "
        "systems do not prove the systems are equal, and non-overlapping "
        "intervals on the same 26 profiles are not an independent-samples "
        "comparison. A paired comparison on the same profiles would be needed "
        "for that, and it is not done here."
    )
    add(
        "- **They do not make 1.000 mean 1.000.** The degenerate top-3 "
        "interval is the clearest case: zero observed misses produce a "
        "zero-width interval, and the rule-of-three bound above is the honest "
        "replacement for it."
    )
    add("")

    add("## Limitations")
    add("")
    add(
        "- **Small sample.** "
        f"{analysis.n_profiles} profiles means one profile moves any hit-rate "
        f"metric by {1 / analysis.n_profiles:.3f}. The intervals are wide "
        "because the sample is small, and no resampling method can narrow them."
    )
    add(
        "- **Per-family intervals are not computed.** Family sizes are 1–5 "
        "profiles, so a bootstrap over a family would return intervals wider "
        "than the metric's range or degenerate at a single value. The per-family "
        "point estimates in `docs/evaluation_report.md` stand as they are, "
        "without intervals."
    )
    add(
        "- **Profiles are treated as exchangeable.** The bootstrap assumes the "
        "26 profiles are interchangeable draws. They are not: several were "
        "designed as near-boundary cases, so the resample overweights the hard "
        "profiles exactly as often as it underweights them, and the interval "
        "inherits that design choice."
    )
    add(
        "- **Only the shipped weights are bootstrapped.** The intervals "
        "describe the 0.6 / 0.4 default. The weight sweep in the main report "
        "is a point-estimate comparison; no interval is claimed for the sweep, "
        "and the recommendation to hold the default rests on the noise floor, "
        "not on these intervals."
    )
    add(
        "- **No new labels.** Nothing here changes, adds or reorders a label. "
        "The label file is the input to every run and is committed unchanged; "
        "relabelling to match predictions would make every number in this "
        "report meaningless."
    )
    add("")

    add("## Reproduce")
    add("")
    add("```bash")
    add("cd backend && python -m scripts.evaluate_error_analysis")
    add("```")
    add("")
    add(
        "The headline numbers are cross-checked by the main evaluation "
        "(`python -m app.ml.evaluation --check`), which must still pass and "
        "whose committed reports are byte-identical golden artifacts. If the "
        "two disagree, the error analysis is wrong, not the evaluation."
    )
    return "\n".join(lines) + "\n"


def write_report(
    analysis: ErrorAnalysis,
    path: Path = DEFAULT_MARKDOWN_REPORT,
) -> None:
    """Write the rendered report, creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(analysis), encoding="utf-8")
