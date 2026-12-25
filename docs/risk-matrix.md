# Risk matrix

Likelihood (L) and impact (I) are my judgement, 1-5, for *relying on this repository's method as it is* (not for the simulated product). "Status" says what the repository does about the risk.

| ID | Risk | L | I | What the repository does | Status |
|---|---|---|---|---|---|
| R1 | **The simulator and the analysis share assumptions**, so the method looks better than it would on real data | 5 | 4 | Stated in README, report and Q&A; the held-out run uses seeds, not a different world | **Open** (inherent) |
| R2 | **Someone reads a simulated effect as a real one** ("saves 11%") | 3 | 5 | Every report starts with a warning; the limits sections repeat it; no real-world uplift is claimed anywhere | Mitigated by wording only |
| R3 | **Peeking at results before the planned size** | 4 | 4 | `analyze` refuses to decide early; measured damage (19.3% false positives); sequential test available | Mitigated in code; a human can still read a dashboard |
| R4 | **Sample ratio mismatch goes unnoticed** | 3 | 5 | Checked first, at alpha 0.001; false-alarm rate measured (0.10%) | Mitigated; the check caught the simulated bug only 66% of the time |
| R5 | **Rollout by agent analysed as if contacts were independent** | 3 | 5 | Cluster test and design-effect measurement; the PRD says to randomise by contact | Mitigated if the plan is followed |
| R6 | **Self-selected users compared with non-users** | 4 | 5 | Demonstrated (-26% from nothing); the plan allows randomisation only | Mitigated by process |
| R7 | **The pre-period covariate is not really pre-treatment** (CUPED biases the effect) | 2 | 4 | Documented; the simulator's covariate is pre-treatment by construction; nothing in the code can *check* it on real data | **Open** |
| R8 | **Guardrail margin is a guess** | 4 | 3 | Stated as a business judgement; sized and reported transparently | **Open**: needs real cost of a reopen |
| R9 | **Under-powered guardrails** make a good feature un-shippable | 4 | 3 | Found in dev: 80% guardrail power shipped a good feature only 74% of the time; raised to 90% | Mitigated (cost: larger sample) |
| R10 | **A trivial effect is shipped** | 3 | 2 | Practical threshold separate from significance; measured: a true -3% ships 7.5% of the time | Accepted (property of the sample size) |
| R11 | **The frozen plan is edited after seeing data** | 3 | 4 | Hash lock; `freeze` will not overwrite; tests for tampering | **Partly**: whoever can edit both files can bypass it; needs an external record |
| R12 | **Metric chosen after the fact** (handling time per ticket instead of minutes per contact) | 3 | 4 | Primary metric defined in the plan; the per-ticket pitfall is measured (+3.9% while total falls 22%) | Mitigated by process |
| R13 | **Novelty effect read as the long-run effect** | 3 | 3 | 14-day plan; week-by-week estimates shown (1.77x overstatement in week 1 of the demo world) | Mitigated; the real novelty curve is unknown |
| R14 | **Tolerant report check hides a small regression** | 2 | 2 | Differences under 2 points / 1% pass; the tests pin the important rates tighter | Accepted |
| R15 | **Agent-level performance data is used without the right agreements** | 2 | 4 | Not applicable to synthetic data; flagged in the Q&A as a real-deployment issue | **Open** (out of scope) |
| R16 | **Multiple comparisons on segments produce a "win"** | 4 | 3 | Segment cuts labelled exploratory; Holm on secondary metrics; measured 47% chance of a false discovery in 16 tests | Mitigated by process |
