# experimentacion-funciones-ia

**How to run, size and judge an A/B test of an AI feature — a seeded simulator with a known true effect, a sample-size calculation checked against simulation, nine classic mistakes measured with their damage and their fix, a ship / iterate / stop rule frozen before the data, and a measurement PRD — all reproducible offline.**

> Spanish summary: [README.es.md](README.es.md). Analysis report: [reports/analysis.md](reports/analysis.md). Notebook: [notebooks/walkthrough.ipynb](notebooks/walkthrough.ipynb). Decision rule: [docs/decision-rule.md](docs/decision-rule.md). Measurement PRD: [docs/measurement-prd.md](docs/measurement-prd.md). Decisions: [docs/DECISIONS.md](docs/DECISIONS.md). Risks: [docs/risk-matrix.md](docs/risk-matrix.md).

**The data are synthetic and the feature is invented.** A simulator of an AI support assistant (an instant answer that can deflect a contact, plus a drafted reply for the agent) puts a known effect into the data, so every estimate can be compared with the truth. That demonstrates a **method**. It does **not** show that any AI assistant saves anyone any time, and no number here should be quoted as a real-world uplift.

## What is in it

```text
simulator (known truth) ─► plan: pilot -> sample size -> validated against simulation
        │                          │
        │                          ▼
        │                  freeze plan: config/prereg.json + SHA-256 lock
        │                          │
        ├─► nine measured mistakes ─┤   peeking · sample ratio mismatch · novelty · Simpson ·
        │   (damage + fix)          │   self-selection · many tests · clustering · CUPED · metric that conditions on the treatment
        ▼                          ▼
   decision rule: SRM -> guardrail harm -> effect -> futility  ==>  SHIP / ITERATE / STOP + reason
                                   │
                    held-out seeds, evaluated once  ==>  reports/analysis.{md,json}  +  notebook
```

## What was measured (everything in [reports/analysis.md](reports/analysis.md); seeded, reproducible)

**The sample-size formulas hold.** 1,500 simulated experiments per cell at the planned sample sizes:

| Metric | n per arm | False positives (nominal 5%) | Power (target 80%) |
|---|---|---|---|
| minutes per contact, raw | 2,707 | 4.8% | 81.9% |
| minutes per contact, CUPED | 1,813 | 5.2% | 79.1% |
| deflection rate | 2,578 | 4.0% | 81.0% |

(simulation error about +-1 to 2 points). The **planned** sample is larger, 7,700 per arm, because the reopen-rate guardrail needs 6,955 at 90% power: ruling out harm costs more users than finding a benefit.

**The mistakes, with their damage** (true effects known; each has a fix, implemented and measured):

| Mistake | Damage measured | Fix measured |
|---|---|---|
| Peeking 10 times, stop at first p < 0.05 | 19.3% false positives (nominal 5%) | one planned look 4.4%; mixture sequential test 1.3% (power 57.8% vs 86.6%) |
| Sample ratio mismatch (a bug drops long contacts from treatment) | 100% of runs show a "significant improvement" of -15% when the truth is 0 | SRM test catches it in 66% of runs; false alarm rate 0.10% |
| Novelty effect | week 1 overstates the long-run effect 1.77x; one week reaches the -5% bar in 58% of runs vs 10% for the last week | 14-day plan, last-week trend |
| Simpson's paradox (exposure not random) | pooled effect on deflection -4.7 pp, truth +2.5 pp, wrong sign in 100% of runs | stratify by segment: +2.6 pp (randomised: +2.6 pp) |
| Self-selection (agents opt in) | -26% "effect" when the truth is 0, "significant" in 100% of runs | randomisation: -0.0% |
| 16 tests on a null world | 47% chance of at least one false discovery | Holm 3.2%, Benjamini-Hochberg 3.9% |
| Rollout by agent, contacts analysed as independent | design effect 11.9; 57% false positives (8,000 contacts worth ~670) | test on agent means: 4.0% (but power 28%) |
| Handling time *per ticket* as the metric | total minutes -22.1% while minutes per ticket +3.9% | headline is minutes *per contact* |
| Noise | CUPED removes 34% of variance (rho^2 predicts 32%), no bias | |

**The decision rule, run once on held-out seeds** (200 experiments per world; the plan was frozen first):

| World (true change in minutes/contact) | SHIP | ITERATE | STOP | Right call |
|---|---|---|---|---|
| effective (-11.1%) | 92.0% | 8.0% | 0.0% | SHIP |
| exactly the planned MDE (-8.0%) | 88.5% | 11.5% | 0.0% | SHIP |
| small (-3.0%) | **7.5%** | 62.0% | 30.5% | not SHIP |
| null (0%) | 0.0% | 3.5% | 96.5% | not SHIP |
| harmful (-11.1% minutes, reopens +3.2 pp) | 0.0% | 3.0% | 97.0% | not SHIP |

It shipped a harmful or null feature in none of 400 runs, and a trivial -3% effect in 7.5% of 200: at this sample size the data cannot tell -3% from the -5% shipping bar.

## Bugs the tests and the simulation found in my own work

* **The rule's power was capped by its guardrails.** With guardrails sized for 80% power, a truly good feature (-11%) shipped only 74% of the time; a quarter of runs could not rule out harm. Found in dev calibration; guardrail power raised to 90% (sample 5,800 -> 7,700 per arm).
* **A data-loss bug was reported as "experiment not finished".** The decision function checked the planned size before the sample-ratio check, so an experiment that had *lost rows* refused to decide instead of raising `INVALID_SRM`. A test caught it; the SRM alarm now comes first.
* **A "known value" in my own test was wrong.** I wrote that 60/500 vs 40/500 gives p = 0.0488 from memory; the correct pooled z-test gives 0.0350. The test now states the arithmetic.
* **My simulator-versus-truth test failed by 3%**, and the reason was instructive: with 40 agents, the draw of agents is itself a noise source (a clustering effect). The test now uses thousands of agents to check the closed form.
* **Two demonstrations did not demonstrate.** My first novelty world reported "100% of experiments reach the ship threshold in week 1", which was meaningless because even the long-run effect cleared it; my first "post-treatment" world moved the sign by only +0.5%. Both worlds were redesigned until the effect they illustrate was visible.

## What this does NOT do (read before trusting it)

* **Nothing here is a real effect.** The simulator contains the 11% because I put it there.
* The simulator and the analysis share assumptions (independent contacts unless broken on purpose, light tails, a stable effect). Real data add interference between units, seasonality, heavy tails and metric drift.
* The CUPED correlation (0.57), the guardrail margin (1.5 pp), the practical threshold (-5%) and every base rate are inventions of this repository.
* The held-out run tests overfitting to a *seed*, not generalisation to another product.
* The plan lock is a hash: someone who can edit both files can bypass it.
* The SRM check caught the simulated bug in 66% of runs; it is necessary, not sufficient.
* Not built: Bayesian analysis, switchback or geo experiments, interference, heterogeneous effects, CUPAC, an A/A test on real traffic, long-run holdouts, clustered ratio-metric standard errors.
* The decision rule ships a true -3% effect 7.5% of the time; making it stricter costs sample size.
* **Bit-exact reproduction depends on library versions.** `requirements.txt` does not pin numpy/scipy. On Python 3.12 (numpy 2.5.5, scipy 1.18.1) `report --check` and the notebook reproduce; on Python 3.11 pip resolves numpy 2.4.6 / scipy 1.17.1 and one Monte Carlo cell differed by 2.0 points (SRM detection 68.3% vs 66.3%, 600 runs, whose standard error is ~1.9 points). All 101 tests pass on 3.11 and 3.12; only the byte-level report and notebook checks are restricted to 3.12 in CI. Found by adding 3.11 to the CI matrix.

## Run it

```bash
pip install -r requirements.txt                      # numpy, scipy, nbformat, nbclient, ipykernel
python -W ignore -m unittest discover -s tests -t .  # 101 tests, ~15 s
python -m abtest check-prereg                        # the frozen plan matches its lock
python -m abtest power --sd 9.1 --delta 0.7          # n per arm for a mean
python -m abtest validate                            # false positives and power at the planned n
python -m abtest pitfalls                            # the nine mistakes, measured
python -m abtest decide --world harmful              # one experiment through the frozen rule
python -m abtest report                              # rewrite reports/analysis.{json,md} (~1 min)
python -m abtest report --check                      # what CI runs: does the committed report reproduce?
python scripts/run_notebook.py --check               # execute the notebook headless and compare outputs
```

Run on Windows (locally) and Linux (CI), Python 3.12; other platforms and versions untested. No network, no keys, no cost.

## Layout

```text
abtest/sim.py          simulator, closed-form truth, with_rel_effect
abtest/stats.py        Welch, proportions, delta method, CUPED, sample size, SRM, Holm/BH, mSPRT, cluster tests
abtest/pitfalls.py     the nine mistakes, each measured
abtest/validation.py   pilot, plan, validation against simulation, calibration, held-out evaluation
abtest/decision.py     frozen plan (hash lock) and the ship / iterate / stop rule
abtest/report.py       analysis.json / analysis.md and the tolerant reproduction check
config/prereg.json     the frozen plan;  config/prereg.lock its SHA-256
notebooks/             walkthrough.ipynb (generated by scripts/, executed headless in CI)
docs/                  decision-rule, measurement-prd, DECISIONS, CONFIGURATION, enterprise-qa, risk-matrix
tests/                 101 tests (simulator vs closed form, formulas vs simulation, each pitfall, the rule, tampering, CLI, report)
```

About 1,200 lines of package code, 220 of scripts, 710 of tests. Built with an AI assistant; see [AI-USAGE.md](AI-USAGE.md).
