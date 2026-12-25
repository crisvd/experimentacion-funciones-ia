# Questions a product, data or finance team would ask

**Why not just launch it and watch the dashboard?** Because a before/after comparison cannot separate the feature from everything else that changed (season, campaigns, staffing). Randomising contacts makes the two groups equal *on average*, so the difference is the feature. The simulator shows the other failure too: agents who opt in to a new tool are the fast ones, and comparing users with non-users "found" a -26% effect when the true effect was 0, and called it significant in 100% of runs.

**How long should it run, and can we stop when it looks good?** Until the planned sample is reached (7,700 contacts per arm here, 14 days in the example). Stopping at the first p < 0.05 out of ten looks produced 19.3% false positives instead of 5%. If the business needs to monitor, use a sequential test: 1.3% false positives under constant monitoring, at the price of power (57.8% vs 86.6% at the same maximum sample, in this configuration).

**What if it is significant but tiny?** The rule has a *practical* threshold (-5%) separate from significance. A statistically significant -2% is not shipped. And the other way: an effect that is positive but whose interval still reaches the threshold is ITERATE, not STOP.

**Why is the sample so large for such a modest effect?** Two reasons. The metric is noisy (coefficient of variation about 1.05), and the guardrails need more users than the headline: 1,813 per arm are enough for the primary metric with CUPED, 6,955 for the reopen guardrail at 90% power. Ruling out harm is harder than finding a benefit.

**What are guardrails and who owns them?** Metrics that must not get worse (reopens, low satisfaction). Each has a written margin. In the "harmful" world the feature cut minutes by 11% and raised reopens by 3.2 points; the rule stopped it in 97% of runs. Someone has to own the margin: it is a business decision about what a reopen costs, and the one in this repository is invented.

**Our agents handle many contacts each. Does that matter?** Yes. Contacts of one agent are correlated (intraclass correlation 0.055; with 40 agents, 8,000 contacts carry the information of about 670). If the feature is rolled out per agent and you analyse contacts as independent, a true null is "significant" 57% of the time. Analyse at the level you randomised.

**What does "sample ratio mismatch" mean and why is it first?** The arms should have the intended split (50/50); if they do not, something is dropping or misrouting units, and any effect estimate is suspect. In the simulation a bug that lost long contacts from the treated arm moved the split from 50% to 48.1% and produced a "significant improvement" in 100% of runs when there was none. The check caught it 66% of the time: necessary, not sufficient.

**Why did you ignore the "average handling time per ticket" number?** It looks at only the tickets that were not deflected, and the feature changes which ones those are. In a world where the assistant deflects many easy contacts, total minutes per contact fell 22% while minutes per ticket *rose* 3.9%. Reporting the second would have made a good feature look harmful.

**Why not a Bayesian analysis?** Not because it is worse: it answers "what is the probability the effect exceeds 5%?" more directly. It is not here because I wanted every claim checkable against a known truth with frequentist error rates, and because a Bayesian decision rule still needs a pre-agreed threshold and a prior that someone has to defend. `docs/DECISIONS.md` lists it under "What I did not build".

**Can I trust the sample-size formula?** It is validated: at the planned n, the empirical false-positive rate and power from 1,500 simulated experiments are 4.8% / 81.9% (raw), 5.2% / 79.1% (CUPED) and 4.0% / 81.0% (deflection), against targets of 5% / 80%. The simulation error is about +-1 to 2 points. That validates the arithmetic, not the inputs: with a wrong variance estimate the sample is wrong, hence the 10% headroom.

**How do I use this with real data?** Replace `simulate` with a loader that returns the same arrays (`arm`, `minutes`, `deflected`, `reopen`, `csat_low`, `x_pre`, `seg`, `agent`, `day`); `analyze`, the statistics and the report do not change. Keep the plan-freezing step. Use the simulator to plan power and to rehearse the decision rule on worlds you have invented from your own data.

**Does the decision rule generalise?** The thresholds do not (they are invented); the *shape* does: SRM first, harm second, effect third, futility fourth, and everything decided before the data.

**What does it cost to run?** Nothing: numpy and scipy, no network. The full report takes about a minute, the 100+ tests about 15 seconds.

**Is any personal data involved?** No. Everything is synthetic. A real version would need contact-level data about customers and agents; agent-level performance data in particular has labour-law and works-council implications that a measurement plan should address before the experiment, not after.

**What would you not conclude from this repository?** That an AI assistant saves 11% of anyone's time. The simulator contains the effect because I put it there.
