# The decision rule: ship, iterate or stop

**Written and frozen before any experiment runs.** The thresholds are in `config/prereg.json`; this page explains them in words. If someone asks "why did we ship?" the answer is a row of the table below, not a discussion.

## Inputs

* **Primary metric:** relative change in agent minutes per contact (deflected contacts count as 0), CUPED-adjusted, 95% confidence interval `[lo, hi]`. Negative is good.
* **Guardrails:** reopen within 7 days, low satisfaction score. Each has a margin: the largest rise we accept (1.5 percentage points).
* **Planned size:** 7,700 contacts per arm. No decision before it is reached.

## The rule, in order

| Step | Condition | Decision | Reason code |
|---|---|---|---|
| 0 | Fewer contacts than planned | **No decision allowed** (an error, not a verdict) | - |
| 1 | Sample ratio mismatch: p < 0.001 against the intended 50/50 split | **ITERATE** (fix the assignment or the logging, rerun) | `INVALID_SRM` |
| 2 | A guardrail's interval lies entirely above its margin | **STOP** | `GUARDRAIL_HARM` |
| 3 | `hi` < 0 and the point estimate <= -5% | go to 3a | - |
| 3a | ...and every guardrail's upper bound is below its margin | **SHIP** | `EFFECT_CONFIRMED` |
| 3b | ...but some guardrail's harm cannot be ruled out | **ITERATE** (more data, or fix the harm) | `GUARDRAIL_NOT_RULED_OUT` |
| 4 | `lo` > -5%: even the most optimistic end of the interval misses the practical threshold | **STOP** | `FUTILE` |
| 5 | Anything else | **ITERATE** | `INCONCLUSIVE` |

Step 1 may be raised at any time, even before the planned size: it is a data-quality alarm, not a result. Nothing else may be looked at early.

## Why these numbers

* **-8%** is the effect the experiment is *sized* to detect (80% power). It is a planning number: small enough to be realistic, large enough to be affordable.
* **-5%** is the smallest effect worth the maintenance of shipping. It is a business judgement, not a statistic; here it is invented.
* **1.5 pp** is the most extra reopens or bad scores we would tolerate. Invented as well; a real value needs the cost of a reopen.
* **0.001** for the sample-ratio alarm: SRM should almost never fire by chance (0.10% measured on 20,000 correct randomisations).
* **90% power for the guardrails** (the primary metric uses 80%): with 80% the rule shipped a truly good feature only 74% of the time, because a quarter of runs could not rule out harm. Chosen on dev seeds.

## What the rule does (held-out seeds, 200 experiments per world, one run)

| World (truth) | SHIP | ITERATE | STOP | The right call is |
|---|---|---|---|---|
| effective (-11.1%) | 92.0% | 8.0% | 0.0% | SHIP |
| exactly the MDE (-8.0%) | 88.5% | 11.5% | 0.0% | SHIP |
| small (-3.0%) | **7.5%** | 62.0% | 30.5% | not SHIP |
| null (0%) | 0.0% | 3.5% | 96.5% | not SHIP |
| harmful (-11.1% minutes, reopens +3.2 pp) | 0.0% | 3.0% | 97.0% | not SHIP |

The honest reading: the rule never shipped a null or a harmful feature in 400 runs, and shipped a good one about nine times in ten. It also shipped a trivial -3% effect 7.5% of the time: at 7,700 per arm the data cannot tell -3% from the -5% bar. Raising the bar means more users.

## What each outcome asks you to do

* **SHIP:** roll out, keep the holdout described in the measurement PRD, and re-measure the guardrails in production.
* **ITERATE / `GUARDRAIL_NOT_RULED_OUT`:** the effect is there but safety is unproven. Extend only if the plan said how (it does not by default: a second test with a new frozen plan is cleaner than extending).
* **ITERATE / `INVALID_SRM`:** nothing in the data can be trusted. Find the bug first. Do not look at the effect.
* **ITERATE / `INCONCLUSIVE`:** the interval spans the shipping bar. Decide whether the question is worth a larger test.
* **STOP / `FUTILE`:** the feature does not reach the bar. Do not ship it "because it is positive".
* **STOP / `GUARDRAIL_HARM`:** the headline looks good and customers are worse off. Do not ship; understand why (here: AI-deflected contacts reopen more).

## What this rule deliberately does not do

It does not average several looks, does not stop early, does not let a favourable segment rescue a null primary result, and does not "ship with monitoring" a result that failed a guardrail. Each exception is a decision that belongs in a new, frozen plan.
