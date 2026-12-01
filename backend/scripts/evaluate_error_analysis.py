"""Run the CareerLens error analysis and write docs/EVALUATION-ERROR-ANALYSIS.md.

The headline evaluation reports point estimates on 26 labelled profiles; this
script adds what the point estimates leave out — percentile bootstrap
confidence intervals over profiles, and the per-profile top-1 failures with
their score gaps and failure patterns.

Run from the backend directory:

    python -m scripts.evaluate_error_analysis

With ``--check``, regenerate the report in memory and exit non-zero if the
committed document differs, so a stale report fails loudly instead of
quietly disagreeing with the engine.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.ml.evaluation import error_analysis, harness
from app.ml.evaluation.error_analysis import DEFAULT_MARKDOWN_REPORT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.evaluate_error_analysis",
        description=(
            "Bootstrap confidence intervals and per-profile failures for the "
            "CareerLens matching-engine evaluation."
        ),
    )
    parser.add_argument(
        "--n-resamples",
        type=int,
        default=error_analysis.DEFAULT_N_RESAMPLES,
        help="bootstrap resamples (default %(default)s)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=error_analysis.DEFAULT_SEED,
        help="fixed seed, recorded in the report (default %(default)s)",
    )
    parser.add_argument(
        "--markdown-report",
        type=Path,
        default=DEFAULT_MARKDOWN_REPORT,
        help="where to write the report (default %(default)s)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero unless the committed report matches a fresh run",
    )
    args = parser.parse_args(argv)

    profiles = harness.load_profiles()
    taxonomy = harness.load_taxonomy(str(harness.DEFAULT_TAXONOMY_PATH))
    skill_ids = harness.load_taxonomy_index(harness.DEFAULT_TAXONOMY_PATH)
    role_specs = harness.load_role_specs(harness.DEFAULT_ROLES_PATH, skill_ids=skill_ids)
    analysis = error_analysis.analyse_errors(
        profiles,
        role_specs,
        taxonomy=taxonomy,
        skill_ids=skill_ids,
        n_resamples=args.n_resamples,
        seed=args.seed,
    )

    rendered = error_analysis.render_markdown(analysis)

    if args.check:
        committed = (
            args.markdown_report.read_text(encoding="utf-8")
            if args.markdown_report.exists()
            else ""
        )
        if rendered != committed:
            print(
                f"docs report is stale: {args.markdown_report} does not match a "
                "fresh run — regenerate with "
                "`python -m scripts.evaluate_error_analysis`"
            )
            return 1
        print(f"report is current: {args.markdown_report}")
        return 0

    error_analysis.write_report(analysis, args.markdown_report)

    for interval in analysis.confidence_intervals:
        print(
            f"{interval.metric:<22} {interval.point_estimate:.3f}  "
            f"95% CI [{interval.lower:.3f}, {interval.upper:.3f}]"
        )
    print(f"top-1 failures        : {analysis.n_failures}/{analysis.n_profiles}")
    print(f"near-ties (gap < 0.02): {analysis.n_near_ties}")
    print(
        f"bootstrap             : {analysis.n_resamples:,} resamples, "
        f"seed {analysis.seed}"
    )
    print(f"report                : {args.markdown_report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
