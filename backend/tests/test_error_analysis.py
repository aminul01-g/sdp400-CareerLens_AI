"""Tests for the bootstrap error analysis.

Two things are guarded here. First, the bootstrap and the failure
classification are pure functions, so they are tested on hand-computed values
where the right answer is known exactly. Second, the committed report is a
golden artifact like the main evaluation report: it must be exactly what the
current engine produces, so a change to the ranker, the labels or the
knowledge base fails here instead of silently publishing stale intervals.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.ml.evaluation import error_analysis, harness
from app.ml.evaluation.error_analysis import (
    DEFAULT_CONFIDENCE,
    DEFAULT_N_RESAMPLES,
    DEFAULT_SEED,
    analyse_errors,
    bootstrap_all_metrics,
    bootstrap_ci,
    classify_failure,
    per_profile_values,
)
from app.ml.taxonomy import load as load_taxonomy

tests_dir = Path(__file__).parent

_ROLES_PATH = harness.DEFAULT_ROLES_PATH
_TAXONOMY_PATH = harness.DEFAULT_TAXONOMY_PATH


@pytest.fixture(scope="module")
def profiles():
    return harness.load_profiles()


@pytest.fixture(scope="module")
def knowledge_base():
    taxonomy = load_taxonomy(str(_TAXONOMY_PATH))
    skill_ids = harness.load_taxonomy_index(_TAXONOMY_PATH)
    role_specs = harness.load_role_specs(_ROLES_PATH, skill_ids=skill_ids)
    return taxonomy, skill_ids, role_specs


@pytest.fixture(scope="module")
def analysis(profiles, knowledge_base):
    taxonomy, skill_ids, role_specs = knowledge_base
    return analyse_errors(
        profiles,
        role_specs,
        taxonomy=taxonomy,
        skill_ids=skill_ids,
        roles_path=_ROLES_PATH,
        taxonomy_path=_TAXONOMY_PATH,
    )


# --------------------------------------------------------------------------- #
# the bootstrap itself, on values where the answer is known
# --------------------------------------------------------------------------- #


def test_bootstrap_is_deterministic_for_a_fixed_seed() -> None:
    values = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0]
    first = bootstrap_ci(values, metric="top1_accuracy", n_resamples=1000, seed=7)
    second = bootstrap_ci(values, metric="top1_accuracy", n_resamples=1000, seed=7)
    assert first == second
    assert first.seed == 7
    assert first.n_resamples == 1000
    assert first.confidence == DEFAULT_CONFIDENCE


def test_bootstrap_on_a_constant_sample_is_degenerate() -> None:
    """All ones in, [1, 1] out: every resample averages 1.0.

    This is the exact situation the real top-3 metric is in, so the
    degenerate case is tested here rather than discovered in the report.
    """
    interval = bootstrap_ci(
        [1.0] * 26, metric="top3_hit_rate", n_resamples=1000, seed=1
    )
    assert interval.point_estimate == 1.0
    assert interval.lower == 1.0
    assert interval.upper == 1.0
    assert interval.width == 0.0


def test_bootstrap_interval_contains_the_point_estimate() -> None:
    values = [1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0]
    interval = bootstrap_ci(values, metric="top1_accuracy", n_resamples=2000, seed=3)
    assert interval.point_estimate == pytest.approx(0.5)
    assert interval.lower <= interval.point_estimate <= interval.upper
    assert 0.0 <= interval.lower < interval.upper <= 1.0


def test_bootstrap_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError, match="empty sample"):
        bootstrap_ci([], metric="top1_accuracy")
    with pytest.raises(ValueError, match="confidence must be between 0 and 1"):
        bootstrap_ci([1.0, 0.0], metric="top1_accuracy", confidence=1.0)
    with pytest.raises(ValueError, match="confidence must be between 0 and 1"):
        bootstrap_ci([1.0, 0.0], metric="top1_accuracy", confidence=0.0)
    with pytest.raises(ValueError, match="at least 100"):
        bootstrap_ci([1.0, 0.0], metric="top1_accuracy", n_resamples=99)


def test_per_profile_values_agree_with_hand_computed_values() -> None:
    expected = ["a", "b", "c", "d"]
    predictions = [
        ("a", "x", "y"),  # rank 1 -> 1.0
        ("x", "b", "y"),  # rank 2 -> 0.5
        ("x", "y", "z"),  # miss   -> 0.0
        ("w", "x", "d"),  # rank 3 -> 1/3
    ]
    values = per_profile_values(expected, predictions)
    assert values["top1_accuracy"] == [1.0, 0.0, 0.0, 0.0]
    assert values["top3_hit_rate"] == [1.0, 1.0, 0.0, 1.0]
    assert values["mean_reciprocal_rank"] == pytest.approx(
        [1.0, 0.5, 0.0, 1.0 / 3]
    )


def test_per_profile_values_reject_mismatched_lengths() -> None:
    with pytest.raises(ValueError, match="length mismatch"):
        per_profile_values(["a"], [("a",), ("b",)])
    with pytest.raises(ValueError, match="empty label set"):
        per_profile_values([], [])


def test_bootstrap_all_metrics_returns_all_three_in_order() -> None:
    expected = ["a", "b", "c", "d"]
    predictions = [("a", "x"), ("x", "b"), ("x", "y"), ("w", "x")]
    intervals = bootstrap_all_metrics(expected, predictions, n_resamples=500, seed=5)
    assert [interval.metric for interval in intervals] == [
        "top1_accuracy",
        "top3_hit_rate",
        "mean_reciprocal_rank",
    ]
    assert intervals[0].point_estimate == pytest.approx(0.25)
    assert intervals[1].point_estimate == pytest.approx(0.5)
    assert intervals[2].point_estimate == pytest.approx((1.0 + 0.5) / 4)


# --------------------------------------------------------------------------- #
# failure classification, on hand-built component pairs
# --------------------------------------------------------------------------- #


def test_classify_failure_covers_each_pattern() -> None:
    assert (
        classify_failure(
            expected_coverage=0.5,
            expected_tfidf=0.1,
            top1_coverage=0.5,
            top1_tfidf=0.1,
            score_gap=0.0,
        )
        == "exact-tie"
    )
    assert (
        classify_failure(
            expected_coverage=0.4,
            expected_tfidf=0.1,
            top1_coverage=0.6,
            top1_tfidf=0.3,
            score_gap=0.2,
        )
        == "outscored-on-both"
    )
    assert (
        classify_failure(
            expected_coverage=0.4,
            expected_tfidf=0.3,
            top1_coverage=0.6,
            top1_tfidf=0.1,
            score_gap=0.04,
        )
        == "coverage-gap"
    )
    assert (
        classify_failure(
            expected_coverage=0.7,
            expected_tfidf=0.1,
            top1_coverage=0.5,
            top1_tfidf=0.4,
            score_gap=0.03,
        )
        == "tfidf-overrides-coverage"
    )


# --------------------------------------------------------------------------- #
# the real run: point estimates, intervals and failures
# --------------------------------------------------------------------------- #


def test_point_estimates_match_the_committed_evaluation(analysis) -> None:
    """The error analysis must not be a second, drifting implementation."""
    assert analysis.n_profiles == 26
    assert analysis.metrics.top1_accuracy == pytest.approx(0.692308)
    assert analysis.metrics.top3_hit_rate == pytest.approx(1.0)
    assert analysis.metrics.mean_reciprocal_rank == pytest.approx(0.839744)
    assert analysis.coverage_weight == pytest.approx(0.6)
    assert analysis.tfidf_weight == pytest.approx(0.4)
    assert analysis.n_roles == 100
    assert analysis.n_skills == 250
    assert analysis.n_requirements == 1234


def test_intervals_use_the_recorded_bootstrap_settings(analysis) -> None:
    assert analysis.n_resamples == DEFAULT_N_RESAMPLES
    assert analysis.seed == DEFAULT_SEED
    assert analysis.confidence == DEFAULT_CONFIDENCE
    assert len(analysis.confidence_intervals) == 3
    for interval in analysis.confidence_intervals:
        assert interval.n_resamples == DEFAULT_N_RESAMPLES
        assert interval.seed == DEFAULT_SEED
        assert interval.lower <= interval.point_estimate <= interval.upper


def test_top1_interval_is_wide_and_top3_is_degenerate(analysis) -> None:
    """The two facts the report is built around, asserted rather than hoped.

    Top-1 on 26 profiles has a wide interval; top-3 is degenerate at 1.000
    because every resample averages 1.0, which the report must state rather
    than present as a precise claim.
    """
    top1 = analysis.ci_for("top1_accuracy")
    assert top1.point_estimate == pytest.approx(0.692308)
    assert top1.lower == pytest.approx(0.5)
    assert top1.upper == pytest.approx(0.846154)
    assert top1.width > 0.3, "a 26-profile top-1 interval narrower than 0.3 is suspect"

    top3 = analysis.ci_for("top3_hit_rate")
    assert top3.lower == 1.0 and top3.upper == 1.0 and top3.width == 0.0

    mrr = analysis.ci_for("mean_reciprocal_rank")
    assert mrr.point_estimate == pytest.approx(0.839744)
    assert mrr.lower == pytest.approx(0.74359)
    assert mrr.upper == pytest.approx(0.923077)


def test_failures_are_the_top1_misses_with_real_gaps(analysis, profiles) -> None:
    assert analysis.n_failures == 8
    assert analysis.n_profiles - analysis.n_failures == 18
    declared_by_id = {
        profile.id: {slug for slug, _ in profile.skills} for profile in profiles
    }
    for failure in analysis.failures:
        assert failure.expected_rank >= 2, f"{failure.profile_id}: rank 1 is not a miss"
        assert failure.score_gap > 0.0, f"{failure.profile_id}: gap must be positive"
        assert failure.pattern in error_analysis.PATTERNS
        assert failure.top1_role != failure.expected_role
        assert failure.top1_compatibility > failure.expected_compatibility
        # Every missing skill must be a real requirement of the expected role
        # that the profile genuinely does not declare.
        assert all(weight > 0.0 for _, weight in failure.missing_skills)
        assert not (
            {slug for slug, _ in failure.missing_skills}
            & declared_by_id[failure.profile_id]
        ), f"{failure.profile_id}: a declared skill is listed as missing"


def test_failure_ranks_and_near_ties(analysis) -> None:
    ranks = sorted(f.expected_rank for f in analysis.failures)
    assert ranks == [2, 2, 2, 2, 2, 2, 2, 3]
    near_ties = [f for f in analysis.failures if f.is_near_tie]
    assert len(near_ties) == 3
    assert all(f.score_gap < error_analysis.NEAR_TIE_GAP for f in near_ties)
    patterns = sorted(f.pattern for f in analysis.failures)
    assert patterns == [
        "coverage-gap",
        "coverage-gap",
        "coverage-gap",
        "coverage-gap",
        "outscored-on-both",
        "outscored-on-both",
        "outscored-on-both",
        "tfidf-overrides-coverage",
    ]


def test_ci_for_rejects_an_unknown_metric(analysis) -> None:
    with pytest.raises(KeyError, match="no bootstrap interval"):
        analysis.ci_for("not-a-metric")


# --------------------------------------------------------------------------- #
# the report artifact
# --------------------------------------------------------------------------- #


def test_markdown_report_contains_the_required_sections(analysis) -> None:
    markdown = error_analysis.render_markdown(analysis)
    assert "# CareerLens Error Analysis" in markdown
    assert "## Method" in markdown
    assert "## Headline metrics with intervals" in markdown
    assert "## Reading the intervals" in markdown
    assert "## Per-profile failures (top-1 misses)" in markdown
    assert "## What the confidence intervals do NOT prove" in markdown
    assert "## Limitations" in markdown
    assert "## Reproduce" in markdown
    assert "20261201" in markdown, "the seed must be recorded in the report"
    assert "10,000 resamples" in markdown
    assert "rule of three" in markdown
    assert "top 1%" not in markdown


def test_the_committed_report_is_a_golden_artifact(analysis, tmp_path) -> None:
    """Regenerate the report and compare byte for byte with the committed one.

    The intervals and the failure table are derived from the engine, the
    labels and the knowledge base. Any change to those inputs changes the
    numbers, and the committed document must be regenerated in the same
    commit rather than left describing a previous engine.
    """
    regenerated = error_analysis.render_markdown(analysis)
    committed = error_analysis.DEFAULT_MARKDOWN_REPORT.read_text(encoding="utf-8")
    assert regenerated == committed, (
        "docs/EVALUATION-ERROR-ANALYSIS.md no longer matches the engine; "
        "regenerate it with `python -m scripts.evaluate_error_analysis`"
    )


def test_script_entry_point_writes_a_report(tmp_path) -> None:
    """The documented command works as a real subprocess, to a temp path."""
    import subprocess
    import sys

    out_path = tmp_path / "error-analysis.md"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.evaluate_error_analysis",
            "--n-resamples",
            "500",
            "--markdown-report",
            str(out_path),
        ],
        capture_output=True,
        text=True,
        timeout=600,
        cwd=str(harness._BACKEND_ROOT),
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    assert "top-1 failures" in completed.stdout
    assert out_path.exists()
    assert "# CareerLens Error Analysis" in out_path.read_text(encoding="utf-8")
