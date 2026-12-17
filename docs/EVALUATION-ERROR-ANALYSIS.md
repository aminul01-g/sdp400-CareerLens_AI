# CareerLens Error Analysis — Bootstrap Confidence Intervals

Generated: 2026-12-01  
Weights: skill coverage **0.6** / tf-idf **0.4**, over 100 job roles, 250 skills and 1234 role requirements, on 26 labelled profiles.

Reproduce with:

```bash
cd backend && python -m scripts.evaluate_error_analysis
```

## Method

The point estimates are the committed evaluation's numbers, recomputed from the same label file and knowledge base by `harness.evaluate` — not a second implementation. The intervals come from a nonparametric bootstrap over **profiles**: one resample draws 26 profiles with replacement from the same 26 labelled profiles and recomputes each metric on that draw. The reported interval is the percentile interval — the 0.025 and 0.975 quantiles of the resampled means — at the 95% level, from 10,000 resamples with fixed seed `20261201`. The seed is recorded so the intervals are exactly reproducible; re-running with the same seed gives byte-identical intervals.

The resampling unit matters: profiles are resampled, not roles or skills, because the profile is the unit the metrics are averaged over. A resample that draws the same hard profile three times is the bootstrap's way of asking how much the metric depends on that one profile — and on 26 profiles, the answer is: a lot.

## Headline metrics with intervals

| Metric | Point estimate | 95% CI | CI width |
| --- | --- | --- | --- |
| Top-1 accuracy | 0.692 | [0.500, 0.846] | 0.346 |
| Top-3 hit rate | 1.000 | [1.000, 1.000] | 0.000 |
| Mean reciprocal rank | 0.840 | [0.744, 0.923] | 0.179 |

The top-3 target is 0.75 (the proposal's committed threshold). The top-3 interval sits entirely above it — but read the next section before taking comfort from that, because the top-3 interval is degenerate.

## Reading the intervals

Top-1 accuracy is 0.692 with a 95% interval of [0.500, 0.846]. That interval is 0.346 wide — roughly 9 profiles' worth of top-1 — which is the honest size of the uncertainty on this label set. Any claim that distinguishes two weight settings, two engines or two label sets by less than that width is a claim the data cannot support.

Mean reciprocal rank is 0.840 [0.744, 0.923]. It is narrower than the top-1 interval because a reciprocal rank degrades gracefully — a profile whose expected role falls to rank 2 or 3 still contributes 0.5 or 0.33 instead of 0 — so the metric is less hostage to any single profile.

The top-3 interval is [1.000, 1.000] — degenerate, because all 26 profiles hit the top-3 and every resample therefore averages 1.000. A bootstrap cannot see profiles that do not exist, so this interval says nothing about the true top-3 rate on new profiles. The rule of three gives the missing bound: with 0 misses in 26 trials, the 95% upper bound on the miss rate is approximately 3/26 = 0.115, so the true top-3 rate could plausibly be as low as 0.885. The 1.000 is a property of this label set, not a guarantee about the next profile.

## Per-profile failures (top-1 misses)

8 of 26 profiles miss on top-1. Of those, 3 are a near-tie (score gap below 0.02), where the ordering is noise rather than a real margin. The gap is top-1 compatibility minus expected compatibility; the missing skills are the expected role's heaviest required skills the profile does not declare at all.

| ID | Expected role | Top-1 prediction | Rank | Gap | Pattern | Missing skills (weight) |
| --- | --- | --- | --- | --- | --- | --- |
| P05 | ai-engineer | backend-engineer | 2 | 0.004 | coverage-gap | mlops (0.7), etl (0.58) |
| P06 | data-scientist | pricing-analyst | 3 | 0.046 | coverage-gap | numpy (0.85), technical-writing (0.6) |
| P08 | machine-learning-scientist | machine-learning-engineer | 2 | 0.034 | tfidf-overrides-coverage | bayesian-statistics (0.72), hypothesis-testing (0.7), self-supervised-learning (0.65) |
| P09 | data-analyst | junior-data-analyst | 2 | 0.015 | coverage-gap | none — declares every required skill |
| P12 | senior-data-engineer | data-engineering-manager | 2 | 0.016 | coverage-gap | testing (0.65) |
| P14 | machine-learning-infrastructure-engineer | machine-learning-infrastructure-lead | 2 | 0.025 | outscored-on-both | regularization (0.72), prometheus (0.68) |
| P15 | devops-engineer | kubernetes-administrator | 2 | 0.024 | outscored-on-both | github-actions (0.68), prometheus (0.58) |
| P17 | llm-engineer | generative-ai-engineer | 2 | 0.063 | outscored-on-both | pytorch (0.68), deep-learning (0.65), model-selection (0.62) |

Failure patterns in this run:

- **outscored-on-both** — 3 profile(s).
- **coverage-gap** — 4 profile(s).
- **tfidf-overrides-coverage** — 1 profile(s).

What the patterns say, taken together: the most common failure is **coverage-gap** (4 of 8). The expected role is rank 2 in 7 of 8 failures and never falls below rank 3, and the shortlist itself never misses — which is why the top-3 rate stays at 1.000 while top-1 sits at 0.692. The engine's failure mode on this set is *ordering within a good shortlist*, not *missing the answer*.

## What the confidence intervals do NOT prove

- **They do not prove the true top-1 rate is inside the interval.** A bootstrap interval is a statement about resampling this label set, not about the world. If the label set is unrepresentative, the interval is precisely wrong.
- **They do not fix the label circularity.** Every label was assigned by reading the same required-skill sets the engine scores against (see `docs/evaluation_report.md`, Threats to validity). Resampling circular labels gives a precise interval around a circular number.
- **They do not generalise to real users.** The 26 profiles are synthetic, hand-built and deliberately uneven, not a random sample of real candidates. No interval computed from them describes the next real profile.
- **They do not compare engines.** Overlapping intervals between two systems do not prove the systems are equal, and non-overlapping intervals on the same 26 profiles are not an independent-samples comparison. A paired comparison on the same profiles would be needed for that, and it is not done here.
- **They do not make 1.000 mean 1.000.** The degenerate top-3 interval is the clearest case: zero observed misses produce a zero-width interval, and the rule-of-three bound above is the honest replacement for it.

## Limitations

- **Small sample.** 26 profiles means one profile moves any hit-rate metric by 0.038. The intervals are wide because the sample is small, and no resampling method can narrow them.
- **Per-family intervals are not computed.** Family sizes are 1–5 profiles, so a bootstrap over a family would return intervals wider than the metric's range or degenerate at a single value. The per-family point estimates in `docs/evaluation_report.md` stand as they are, without intervals.
- **Profiles are treated as exchangeable.** The bootstrap assumes the 26 profiles are interchangeable draws. They are not: several were designed as near-boundary cases, so the resample overweights the hard profiles exactly as often as it underweights them, and the interval inherits that design choice.
- **Only the shipped weights are bootstrapped.** The intervals describe the 0.6 / 0.4 default. The weight sweep in the main report is a point-estimate comparison; no interval is claimed for the sweep, and the recommendation to hold the default rests on the noise floor, not on these intervals.
- **No new labels.** Nothing here changes, adds or reorders a label. The label file is the input to every run and is committed unchanged; relabelling to match predictions would make every number in this report meaningless.

## Reproduce

```bash
cd backend && python -m scripts.evaluate_error_analysis
```

The headline numbers are cross-checked by the main evaluation (`python -m app.ml.evaluation --check`), which must still pass and whose committed reports are byte-identical golden artifacts. If the two disagree, the error analysis is wrong, not the evaluation.
