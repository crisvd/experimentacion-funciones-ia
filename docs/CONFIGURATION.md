# Configuration

Three places hold settings: the **world** (`abtest/sim.py` `Scenario`, `abtest/scenarios.py`), the **frozen plan** (`config/prereg.json`) and the **planning constants** (`abtest/validation.py`). Change the world freely; changing the plan is a deliberate act (see below).

## The world: `Scenario`

| Field | Default | What it controls, and what is safe to change |
|---|---|---|
| `n_agents` | 40 | Agents handling contacts. Fewer agents means more clustering damage when rollout is by agent |
| `sigma_agent` | 0.25 | Log-sd of agent speed (mean-one lognormal). Raises the intraclass correlation |
| `sigma_customer` | 0.5 | Log-sd of customer complexity; **persists into the pre-period metric**, so it drives CUPED's correlation |
| `sigma_noise` | 0.45 | Contact-level noise. Lowers the CUPED correlation |
| `sigma_pre` | 0.35 | Noise in the pre-period measurement. Higher means CUPED helps less |
| `delta_deflect` | 0.25 | Shift on the logit of deflection caused by the assistant. 0 means no deflection effect |
| `adopt`, `adopt_sd` | 0.50, 0.50 | Long-run adoption probability and agent-to-agent spread (logit scale) |
| `time_saving` | 0.25 | Fraction of handling time saved by an adopted, unedited draft. `with_rel_effect` solves it for a target |
| `edit_a`, `edit_b` | 2, 5 | Beta shape of the edit ratio among adopted drafts (mean 0.29) |
| `reopen_base`, `csat_low_base` | 0.08, 0.06 | Guardrail base rates |
| `harm_reopen`, `harm_csat` | 0, 0 | Extra probability on **AI-deflected** contacts only. Non-zero builds a "harmful" world |
| `novelty_boost`, `novelty_tau` | 0, 4 | Extra adoption on day 0, decaying with this many days. Transient: `truth` ignores it |
| `run_days` | 14 | Experiment length |
| `assign` | `customer` | `customer` (random per contact), `agent` (cluster rollout), `optin` (agents self-select) |
| `p_treat` | 0.5 | Share assigned to treatment |
| `treat_prob_by_seg` | `None` | Non-random exposure by segment (the Simpson demo) |
| `optin_strength` | 2.0 | How strongly fast agents opt in (`optin` only) |

Segments (`SEG_W`, `SEG_MIN`, `SEG_DEFL` in `sim.py`): billing, technical and account contacts, with their share, mean agent minutes and control deflection rate. They are constants, not fields, because the Simpson demonstration depends on them differing.

`truth(scenario)` returns the exact long-run effect of any scenario. If you change a field, the tests that compare the simulator with `truth` tell you whether the closed form still holds.

## The named worlds (`scenarios.py`)

| World | True change in minutes/contact | Purpose |
|---|---|---|
| `effective` | -11.1% (defaults) | What a successful feature looks like |
| `mde` | exactly -8.0% | Validates the power calculation (the planned MDE) |
| `small` | -3.0% | A real but trivial effect, below the shipping bar |
| `null` | 0% | False-positive rates |
| `harmful` | -11.1%, reopen +3.2 pp, low-CSAT +1.9 pp | A feature that saves minutes and hurts customers |

## The frozen plan: `config/prereg.json`

| Field | Value | Meaning |
|---|---|---|
| `primary.mde_rel` | -0.08 | The effect the experiment is sized to detect |
| `primary.practical_rel` | -0.05 | The smallest effect worth shipping |
| `primary.alpha`, `primary.power` | 0.05, 0.80 | Two-sided significance level; power for the primary metric |
| `primary.cuped` | true | Adjust by pre-period minutes |
| `primary.ship_upper_max` | 0.0 | SHIP also needs the CI upper bound below this |
| `guardrails.<name>.margin` | 0.015 | Largest acceptable rise in the guardrail rate (absolute) |
| `srm_alpha` | 0.001 | Sample-ratio-mismatch alarm threshold |
| `p_treat` | 0.5 | Intended allocation the SRM test compares against |
| `n_per_arm` | 7,700 | Planned sample, from the dev pilot (see `derived_from_dev_pilot`) |
| `heldout.seed_base`, `runs_per_world` | 900,000, 200 | The final evaluation |

`config/prereg.lock` holds the SHA-256 of that file (line endings normalised). **Editing the plan means editing both files in the same commit.** `python -m abtest check-prereg` fails when they differ; `decide` and `heldout` refuse to run. `freeze` will not overwrite an existing lock: to re-plan, delete both files on purpose and say why in the commit message.

## Planning constants (`abtest/validation.py`)

| Constant | Value | Meaning |
|---|---|---|
| `MDE_REL`, `PRACTICAL_REL` | -0.08, -0.05 | As above, before they are written into the plan |
| `GUARDRAIL_MARGIN` | 0.015 | A business judgement, here an invented one |
| `GUARDRAIL_POWER` | 0.90 | Chance to clear a guardrail when the feature is harmless (chosen on dev seeds: 0.80 capped shipping a good feature at 74%) |
| `SAFETY` | 1.10 | Headroom because the pilot's variance is an estimate |
| `SHIP_UPPER_MAX` | 0.0 | `-0.02` was tried on dev seeds and changed nothing that matters |

## Seeds

| Range | Used for |
|---|---|
| 1,000 - | Pilot (1,000), validation (2,000 and 102,000), dev calibration (6,000 and up) |
| 10,000 - 90,000 (+ offsets) | One block per classic-mistake demonstration (`pitfalls.py`) |
| 900,000 - | **Held-out** final evaluation, one block of 10,000 per world |

## Commands

```text
python -m abtest power --sd 9.1 --delta 0.7          # n per arm for a mean
python -m abtest power --p0 0.10 --delta 0.025       # n per arm for a proportion
python -m abtest validate                            # empirical false positives and power at the planned n
python -m abtest pitfalls                            # every classic mistake, measured
python -m abtest calibrate                           # DEV: compare rule settings
python -m abtest freeze                              # write the plan and its lock (once)
python -m abtest check-prereg                        # plan matches lock?
python -m abtest decide --world harmful              # one simulated experiment through the frozen rule
python -m abtest heldout                             # the frozen rule on held-out seeds
python -m abtest report [--check | --render]         # write / verify / re-render reports/analysis.*
python scripts/build_notebook.py && python scripts/run_notebook.py --write
python scripts/run_notebook.py --check               # what CI runs
```

Runtime: `report` about one minute, the test suite about 15 seconds, the notebook about 15 seconds. Nothing needs more than a few hundred MB of memory.
