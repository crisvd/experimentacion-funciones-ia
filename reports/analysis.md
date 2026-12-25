# Analysis report

Everything below is produced by `python -m abtest report` from a seeded simulator whose true effects are known exactly. **It demonstrates how the method behaves; it measures no real effect of any real product.** Re-running it reproduces these numbers (CI checks it).

## 1. The simulated worlds (known truth)

| world | true change in minutes/contact | minutes/contact | deflection | adoption | reopen rate | low-CSAT rate |
|---|---|---|---|---|---|---|
| effective | -11.1% | 8.35 -> 7.43 | 10.4% -> 13.0% | 50% | +0.0 pp | +0.0 pp |
| harmful | -11.1% | 8.35 -> 7.43 | 10.4% -> 13.0% | 50% | +3.2 pp | +1.9 pp |
| mde | -8.0% | 8.35 -> 7.68 | 10.4% -> 13.0% | 50% | +0.0 pp | +0.0 pp |
| null | 0.0% | 8.35 -> 8.35 | 10.4% -> 10.4% | 50% | +0.0 pp | +0.0 pp |
| small | -3.0% | 8.35 -> 8.10 | 10.4% -> 11.4% | 50% | +0.0 pp | +0.0 pp |

## 2. Sample size, validated against simulation

Pilot (control-only, DEV seeds, n=40,000): mean 8.70 min/contact, sd 9.14, CUPED correlation 0.57, reopen 8.1%, low-CSAT 5.9%.

| requirement | n per arm |
|---|---|
| primary, raw | 2,707 |
| primary, CUPED | 1,813 |
| guardrail reopen (power 90%) | 6,955 |
| guardrail low-CSAT (power 90%) | 5,198 |
| **planned** (max x 1.1, binding: guardrail) | **7,700** |

Empirical check (1,500 simulated experiments per cell; +- is the 95% simulation error):

| metric | n per arm | false-positive rate (nominal 5%) | power (target 80%) |
|---|---|---|---|
| minutes per contact (raw) | 2,707 | 4.8% +- 1.1% | 81.9% +- 1.9% |
| minutes per contact (CUPED) | 1,813 | 5.2% +- 1.1% | 79.1% +- 2.1% |
| deflection rate | 2,578 | 4.0% +- 1.0% | 81.0% +- 2.0% |

## 3. Classic mistakes, measured

### 3.1 Peeking (stop at the first p < 0.05 out of 10 looks)

| procedure | false positives, no effect | power at the planned MDE |
|---|---|---|
| one pre-planned look | 4.4% | 86.6% |
| peek and stop early | 19.3% | 92.0% |
| mixture sequential test (mSPRT) | 1.3% | 57.8% |

The sequential test stops, when it stops, after 63% of the planned sample on average under a real effect.

### 3.2 Sample ratio mismatch

With a correct randomiser the alarm (alpha = 0.001) fired in 0.10% of 20,000 checks. A logging bug (treated contacts with > 15 min lost with p=0.5) left the treated share at 48.1% instead of 50%. The SRM test caught it in 66% of 300 runs; without it, 100% of runs reported a statistically significant improvement (mean estimate -15.3%, true effect 0%).

### 3.3 Novelty effect

True long-run change -3.0%. Mean estimate by week: -5.3%, -3.3%, -2.8%, -2.8%. Week 1 overstates the long-run effect 1.77x; week 4 0.92x. A single week reached the -5% ship threshold in 58% of experiments, the last week in 10%.

### 3.4 Simpson's paradox (exposure not random)

True effect on deflection +2.5 pp (by segment +3.5, +1.1, +2.5 pp). Pooled comparison: -4.7 pp, wrong sign in 100% of runs. Stratified by segment: +2.6 pp. With randomisation: +2.6 pp.

### 3.5 Self-selection (agents opt in)

| true effect | opt-in comparison | randomised | opt-in 'significant improvement' |
|---|---|---|---|
| 0.0% | -26.0% | -0.0% | 100% |
| -8.0% | -31.9% | -8.0% | 100% |

### 3.6 Many comparisons

16 tests on a world where nothing happened. Probability of at least one p < 0.05: **47%** unadjusted (independent-tests formula 56%; metrics are correlated), 3.2% with Holm, 3.9% with Benjamini-Hochberg. Mean false discoveries unadjusted: 0.76.

### 3.7 Non-independent units (rollout by agent)

40 agents, 8,000 contacts: intraclass correlation 0.055, design effect 11.9, effective sample 672 of 8,000.

| test | false positives, no effect | rejects, real effect |
|---|---|---|
| treat contacts as independent | 57.0% | 81.8% |
| test on agent means | 4.0% | 28.0% |

### 3.8 Variance reduction with CUPED

Correlation with the pre-period metric 0.56 (rho^2 = 32%). Across 400 runs the estimator's variance fell 34%; mean estimate -0.938 vs -0.938 raw vs true -0.923 minutes (no bias).

### 3.9 Conditioning on something the treatment changes

A world where the assistant deflects many easy contacts. True change in minutes per contact -22.1%; 'average handling time per handled ticket' 3.9% (estimated 4.0%): the metric gets worse because the easy tickets left.

## 4. The decision rule

Frozen before running anything (`config/prereg.json`, sha256 `be3cf9c8d3139764...`): n = 7,700 per arm; primary metric relative change in agent minutes per contact, CUPED, 95% CI; SHIP needs the CI upper bound < 0 and a point estimate <= -5%; guardrail margin 1.5 pp.

**Dev calibration** (DEV seeds, used to choose guardrail power and the ship bar; rate of SHIP):

| guardrail power | ship bar | n/arm | effective | mde | small | null | harmful |
|---|---|---|---|---|---|---|---|
| 80% | 0 | 5,800 | 74% | 76% | 6% | 0% | 0% |
| 80% | -0.02 | 5,800 | 74% | 76% | 4% | 0% | 0% |
| 90% | 0 | 7,700 | 90% | 88% | 6% | 0% | 0% |
| 90% | -0.02 | 7,700 | 90% | 88% | 6% | 0% | 0% |

**Held-out evaluation** (200 experiments per world, seeds from 900,000, run once after freezing):

| world | true change | right call | SHIP | ITERATE | STOP | right-call rate | reasons |
|---|---|---|---|---|---|---|---|
| effective | -11.1% | SHIP | 92.0% | 8.0% | 0.0% | 92.0% | EFFECT_CONFIRMED 92.0%, GUARDRAIL_NOT_RULED_OUT 8.0% |
| harmful | -11.1% | NOT_SHIP | 0.0% | 3.0% | 97.0% | 100.0% | GUARDRAIL_HARM 97.0%, GUARDRAIL_NOT_RULED_OUT 3.0% |
| mde | -8.0% | SHIP | 88.5% | 11.5% | 0.0% | 88.5% | EFFECT_CONFIRMED 88.5%, GUARDRAIL_NOT_RULED_OUT 9.0%, INCONCLUSIVE 2.0%, INVALID_SRM 0.5% |
| null | 0.0% | NOT_SHIP | 0.0% | 3.5% | 96.5% | 100.0% | FUTILE 96.5%, INCONCLUSIVE 3.5% |
| small | -3.0% | NOT_SHIP | 7.5% | 62.0% | 30.5% | 92.5% | EFFECT_CONFIRMED 7.5%, FUTILE 30.5%, INCONCLUSIVE 62.0% |

## 5. Limits

* Synthetic data proves the **method**, not a **real effect**: nothing here says an AI assistant saves 11% of agent time anywhere.
* The simulator is built from the same assumptions the analysis makes (independent contacts unless stated, stable effect, light tails); real data break these in ways no simulation here covers: interference between units, seasonality, heavy tails, metric definitions that drift.
* The decision rule was tuned on DEV worlds and evaluated on held-out *seeds* of the same worlds: that checks overfitting to a seed, not generalisation to a different product.
* A small true effect (-3%) is sometimes shipped (see the `small` row above): at this sample size the data cannot separate -3% from the -5% threshold. That is a property of the design, not a bug.

