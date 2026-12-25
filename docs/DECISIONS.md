# Decisions

Each entry says what was chosen, why, what it costs, and what would change my mind. Where the reason is my reconstruction rather than something I recorded at the time, I say so.

## 1. A simulator with a closed-form truth, not a public dataset

**Chosen:** a seeded simulator of an invented AI support assistant in which every effect has an exact formula (`sim.truth`), and a test that checks the simulator against that formula with 1.5 million units. **Why:** the point is to show that a method *works*, and that needs a known answer to compare with. On real data you never learn whether the estimate was right. **Cost:** the analysis and the simulator share my assumptions (independent contacts unless I break that on purpose, light tails, a stable effect), so the method looks better here than it would on real traffic. **Would change my mind:** access to real experiment logs, in which case the simulator becomes a power-planning tool and the real data the evidence.

## 2. The primary metric is minutes per contact, with deflected contacts counted as zero

**Chosen:** total agent minutes divided by *all* contacts. **Why:** the feature changes two things at once: how many contacts reach an agent (deflection) and how long the remaining ones take. A metric that captures both is the one a budget owner cares about. The popular alternative, *handling time per ticket*, divides by the tickets that were **not** deflected, and the treatment decides which tickets those are. Measured in a world where the assistant deflects many easy contacts: minutes per contact -22.1%, minutes per ticket +3.9% (the assistant "slows agents down"). **Cost:** a zero-inflated, skewed metric (coefficient of variation about 1.05), so it needs more users than a cleaner one. **Would change my mind:** nothing about the principle; I would add the per-ticket figure as a *diagnostic*, never as the headline.

## 3. Randomise by customer contact, with Bernoulli assignment

**Chosen:** each contact is assigned independently with probability 0.5. **Why:** units are independent, which is the assumption every test here makes; and Bernoulli assignment makes the arm sizes random, so the sample-ratio-mismatch test has a distribution to test against (an exactly balanced split would hide a loss of rows only if the loss were even). **Cost:** arms are rarely exactly equal (7,720 vs 7,680 in the example). **Would change my mind:** if the product cannot show different experiences to the same agent (an agent using the assistant on some contacts and not others is confusing), randomise by agent and accept the cost in section 4.

## 4. When rollout is by agent, analyse at the agent level

**Chosen:** a documented alternative (`clustering`): half the agents get the feature, and the test is run on agent means. **Why:** contacts handled by one agent are correlated (intraclass correlation 0.055 here, design effect 11.9, so 8,000 contacts carry the information of about 670). Treating them as independent rejects a true null 57% of the time. **Cost:** with 40 agents the agent-level test has 28% power where the naive test claims 82%: the naive test is not more powerful, it is wrong. **Would change my mind:** more agents (power rises with the number of clusters, not contacts), or a mixed model; I used the simplest correct test and say so.

## 5. Welch and delta-method intervals, not a bootstrap or a regression

**Chosen:** Welch's test for differences, a delta-method interval for the *relative* change, a pooled z-test for proportions. **Why:** a few lines each, they can be checked against `scipy`, and the simulation confirms their error rates (4.8% false positives, 81.9% power at the planned n). **Cost:** the delta method is approximate for ratios; with thousands of units per arm it is fine (a test checks 92%+ coverage), with a few hundred it would not be. **Would change my mind:** small samples or very heavy tails; then a bootstrap.

## 6. CUPED with the customer's own pre-period minutes

**Chosen:** adjust the outcome by `theta * (pre-period minutes - mean)`. **Why:** the pre-period metric is measured before assignment, correlates 0.57 with the outcome in the simulator and removes about a third of the variance (measured 34%; the formula predicts rho^2 = 32%), with no bias. **Cost:** it assumes a pre-period measurement exists for every unit; new customers have none. And **the correlation is an assumption of my simulator**: 0.57 is not a property of real support data. **Would change my mind:** a pre-period metric measured *after* assignment, or one the treatment can influence, would bias the estimate; the code documents the rule rather than enforcing it.

## 7. Size the experiment for the most demanding requirement, not just the headline metric

**Chosen:** `n = max(primary with CUPED, each guardrail) x 1.10`, rounded to 100. **Why:** a decision needs the primary metric *and* the guardrails to be conclusive. Here the primary metric needs 1,813 users per arm, the reopen-rate guardrail 6,955: the guardrail, not the headline, sets the size (7,700 per arm). The 1.10 covers that the pilot's variance is itself an estimate. **Cost:** four times the sample the headline alone would suggest. **What the dev calibration showed:** sized for 80% guardrail power, the rule shipped a truly good feature (-11%) only 74% of the time, because 25% of runs could not rule out harm. At 90% it ships 90%. That is why guardrail power is a separate, higher setting than the primary's 80%.

## 8. Guardrails are non-inferiority checks with a stated margin

**Chosen:** reopen rate and low-CSAT rate may rise by at most 1.5 percentage points. Harm is *confirmed* when the lower end of the 95% interval is above the margin (STOP) and *not ruled out* when the upper end is (ITERATE). **Why:** "no significant difference" is not evidence of safety; it is often a small sample. The margin forces someone to say, in advance, how much harm is acceptable. **Cost:** the margin is a business judgement I made up; a real one needs the cost of a reopen. **Would change my mind:** any real cost data.

## 9. Fixed-horizon decisions; sequential testing only as a documented alternative

**Chosen:** one analysis at the planned size. `analyze` refuses to decide earlier. The mixture sequential test (mSPRT) is implemented and measured (1.3% false positives under repeated looks, against 19.3% for peeking), but not used for the decision. **Why:** the sequential test paid for its safety with power: 57.8% against 86.6% at the same maximum sample, because its prior was set at the planned effect and the sample was not sized for it. It stops early under a real effect (on average at 63% of the sample). **Would change my mind:** a team that cannot stop itself from looking should use the sequential test *and* size the maximum sample for it.

## 10. Pre-registration is a hash, not a ceremony

**Chosen:** `config/prereg.json` plus `config/prereg.lock` (a SHA-256). `load_prereg` refuses to continue if they differ; `freeze` refuses to overwrite an existing lock. **Why:** it makes moving the goalposts after seeing data a *deliberate, visible* act (two files in a commit) instead of a quiet edit. **Cost and honest limit:** someone with write access can change both files. It is a speed bump with a paper trail, not a control. **Would change my mind:** an external registry (a ticket, a signed commit, a wiki page with history).

## 11. The shape of the decision rule: practical bar below the planning bar

**Chosen:** plan to detect -8% (the MDE), ship only when the interval's upper end is below 0 **and** the point estimate is at least -5% (the practical threshold), and stop as futile when even the optimistic end of the interval misses -5%. **Why:** shipping something statistically significant but trivial costs maintenance for nothing; stopping early on a clearly irrelevant effect saves a quarter of work. **What I tried on dev seeds and discarded:** requiring the upper end below -2% instead of 0: no change in the rates that matter at 90% guardrail power, so I kept the simpler rule. **Known weakness, measured:** a true -3% effect is shipped 7.5% of the time in the held-out run, because at this sample size -3% and -5% overlap.

## 12. Dev seeds and held-out seeds are separate ranges, and the held-out run happened once

**Chosen:** pilot, validation and calibration use seeds from 1,000; the final evaluation uses seeds from 900,000, after the plan was frozen. A test checks that the ranges do not overlap. **Why:** I chose the guardrail power by looking at dev operating characteristics; if I had also judged the rule on the same seeds I would have measured my own tuning. **Limit:** held-out *seeds* of the same worlds test overfitting to a seed, not to a different product. **I did not adjust anything after seeing the held-out table**; the numbers in the report are the first and only run.

## 13. The report must reproduce, with a tolerance for the last digit

**Chosen:** `report --check` recomputes everything and compares with the committed JSON: numbers within 2 percentage points or 1% (a couple of flipped simulations), keys and text exactly. **Why:** two platforms may round the last bit differently and move a borderline simulation; exact byte equality would make CI fail for the wrong reason. **Cost:** a real regression of less than 2 points could pass; the tests pin the important rates more tightly.

## 14. The notebook is generated, executed headless, and compared

**Chosen:** `scripts/build_notebook.py` writes the notebook; `scripts/run_notebook.py --write` stores the outputs; CI runs `--check`, which re-executes it and fails on any error or any change in a text output. **Why:** a notebook with stale outputs lies; one generated from a script can be reviewed as code. **Cost:** the notebook is not hand-edited, which is less pleasant for exploration.

## 15. numpy and scipy only

**Chosen:** no pandas, no statsmodels, no plotting library. **Why:** every number in the report is a handful of lines of numpy; fewer dependencies mean CI installs in seconds and nothing hides a computation. **Cost:** no charts. **Would change my mind:** a wider audience that expects plots; they belong in a notebook cell, not in the method.

## 16. Both Holm and Benjamini-Hochberg

**Chosen:** report both. **Why:** Holm controls the chance of *any* false discovery (needed when one false win would ship a bad feature); Benjamini-Hochberg controls the *share* of false discoveries (fine when exploring segments). Sixteen tests on a null world: 47% chance of at least one false positive unadjusted, 3.2% with Holm, 3.9% with BH. The independent-tests formula says 56%; the metrics here are correlated, so the real figure is lower.

## What I did not build

Bayesian analysis, switchback or geo experiments, interference between units (an agent's speed depending on teammates), heterogeneous effects by segment beyond the Simpson demonstration, variance reduction beyond CUPED (CUPAC, stratified sampling), A/A tests on real data, long-run holdouts, ratio metrics with proper clustered standard errors. Each is a real part of an experimentation platform; none is shown here.
