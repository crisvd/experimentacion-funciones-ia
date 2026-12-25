# Measurement PRD: AI assistant for support contacts

A measurement PRD is the document that exists *before* the experiment and says how success will be judged. Each section starts with the question it answers (in italics) and then gives the filled-in example. **Everything below is invented for this repository: the product, the numbers and the thresholds.** Copy the structure, not the values.

| | |
|---|---|
| Feature | AI assistant: instant answer to customers + suggested reply for agents |
| Owner (product) | *the person who decides ship / iterate / stop* |
| Owner (analysis) | *the person who runs `python -m abtest` or its real equivalent* |
| Status | Plan frozen: `config/prereg.json`, hash in `config/prereg.lock` |
| Companion documents | [decision-rule.md](decision-rule.md), [DECISIONS.md](DECISIONS.md), [../reports/analysis.md](../reports/analysis.md) |

## 1. Problem and hypothesis

*What are we trying to change, for whom, and what do we expect?*

Agents spend most of their day on repetitive contacts. **Hypothesis:** offering customers an instant AI answer and giving agents a drafted reply reduces total agent minutes per contact by at least 5% without raising reopens or low satisfaction scores by more than 1.5 percentage points.

**Mechanisms** (so a result can be interpreted, not just reported): (a) *deflection*: some contacts never reach an agent; (b) *adoption*: agents use the draft; (c) *editing*: a lightly edited draft saves more time. Each has a diagnostic metric (section 4).

## 2. Unit, population and assignment

*Who or what is randomised, and how?*

* **Unit:** one customer contact. **Population:** all inbound contacts in billing, technical and account queues during the run.
* **Assignment:** independent, probability 0.5 per contact, by a hash of the contact id (Bernoulli, so a lost-rows bug is detectable).
* **Why not by agent:** contacts of one agent are correlated (design effect about 12 with 40 agents). If the product forces per-agent rollout, the analysis is on agent means and the sample is sized by *agents*, not contacts.
* **Exclusions decided now:** none. Excluding after seeing data is not allowed.

## 3. Duration

*How long, and why that long?*

**14 days** = two full weekly cycles (weekday and weekend behaviour) and time for the novelty effect to fade: in the simulation a one-week test overstated the long-run effect 1.8x. The experiment ends when the *planned sample* is reached, not when the result looks good; the decision uses the final week's trend as a sanity check, not as a second test.

## 4. Metrics

*Exactly how is each number computed, from which source?*

| Metric | Definition | Role |
|---|---|---|
| **Agent minutes per contact** | sum of agent handling minutes in the window / all contacts in the arm; deflected contacts contribute 0 | **Primary** |
| Deflection rate | contacts closed with no agent / all contacts | Secondary |
| Adoption | adopted drafts / non-deflected contacts, **treatment only** | Diagnostic (does not exist in control) |
| Edit ratio | share of an adopted draft rewritten, **treatment only** | Diagnostic |
| Reopen within 7 days | contacts reopened / all contacts | **Guardrail** |
| Low satisfaction score | low scores / all contacts | **Guardrail** |
| Pre-period minutes | the same customer's agent minutes before the run | Covariate (CUPED), measured before assignment |

**Metrics deliberately not used as headline:** *handling time per ticket* (conditions on not being deflected, which the treatment changes: it can rise while total minutes fall) and *adoption* (compares nothing).

## 5. Size

*How many contacts, and what was assumed?*

| Input | Value | Source |
|---|---|---|
| Baseline mean, sd | 8.70 min, 9.14 | pilot on historical control-only data |
| Correlation with pre-period | 0.57 | pilot (an assumption of the simulator) |
| MDE | -8% (0.70 min) | planning choice |
| Alpha / power | 5% two-sided / 80% | convention |
| Guardrail base rates | reopen 8.1%, low-CSAT 5.9% | pilot |
| Guardrail margin / power | +1.5 pp / 90% | business judgement |
| **Needed per arm** | primary 1,813 (CUPED); reopen 6,955; low-CSAT 5,281 | formulas, validated by simulation |
| **Planned per arm** | **7,700** (largest x 1.10, rounded) | the guardrails set the size |

## 6. Analysis plan

*What exactly will be computed?*

Primary: relative change in minutes per contact, CUPED-adjusted, delta-method 95% interval. Guardrails: difference in proportions, 95% interval, compared with the margin. Secondary metrics are reported with Holm correction; they cannot rescue a failed primary result. Segment cuts (billing, technical, account) are **exploratory** and labelled so. No interim looks. No change to this section after the run starts.

## 7. Data-quality checks

*What could silently invalidate the experiment?*

* **Sample ratio mismatch** (alarm at p < 0.001): detected a lost-rows bug in 66% of simulated runs, so it is necessary but not sufficient.
* **Pre-period balance** (the covariate must be equal across arms before assignment).
* **Logging parity:** the same events logged in both arms. An instrumentation difference looks like an effect.
* **A/A test** before the first real run: two identical arms must not differ; not implemented here (needs real traffic).

## 8. Decision rule

*What will we do for each outcome?* Frozen; see [decision-rule.md](decision-rule.md). Summary: SHIP if the interval excludes zero and the estimate is at least -5% and every guardrail's harm is ruled out; STOP if a guardrail is confirmed harmed or the optimistic end of the interval misses -5%; ITERATE otherwise (and always when the assignment is invalid).

## 9. Threats and how each is handled

| Threat | Handling |
|---|---|
| Peeking | no decision before the planned size; sequential test available if monitoring is required |
| Novelty | 14 days, last-week trend checked |
| Non-independent units | randomise by contact; agent-level analysis if rollout is by agent |
| Self-selection | no opt-in arm as the comparison; randomisation only |
| Confounded exposure (Simpson) | randomisation; if exposure ever becomes non-random, stratify by segment |
| Many metrics | one primary; Holm on the rest |
| Metric that conditions on the treatment | headline is per contact, not per ticket |

## 10. Rollout and what happens after

*What changes if it ships?* Ramp 10% -> 50% -> 100% while watching the guardrails; keep a 5% holdout for 30 days to check the effect persists; re-measure reopens in production (the experiment measures what happened in two weeks, not in a year).

## 11. What this experiment will not tell us

* Answer *quality* beyond the two guardrails (a wrong answer that does not get reopened is invisible).
* Effects on agent satisfaction, training of new agents, or customer behaviour over months.
* Whether the result transfers to other queues or languages.

## 12. Sign-off checklist

- [ ] Hypothesis and thresholds written and agreed **before** launch
- [ ] Sample size computed from a pilot, with guardrails included
- [ ] Plan frozen (`config/prereg.json` + lock committed)
- [ ] A/A check and logging parity done
- [ ] Owners for ship, iterate and stop named
- [ ] Rollout and holdout plan written
