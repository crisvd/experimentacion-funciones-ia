"""Builds notebooks/walkthrough.ipynb (source cells only). Run scripts/run_notebook.py --write
afterwards to execute it and store the outputs."""
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent

CELLS = [
("md", """# From "it looks better" to "ship it": an A/B test of an AI assistant, end to end

Everything here runs offline on a **seeded simulator whose true effect is known**, so every
claim can be checked against the truth. The data are synthetic: this notebook demonstrates a
**method**, it does not measure any real product.

**The feature:** an AI support assistant that (1) offers customers an instant answer, which can
*deflect* the contact, and (2) drafts a reply for the agent, who may *adopt* and *edit* it.

**The question a product owner must answer:** does it cut agent time per contact, without making
customers worse off, by enough to be worth shipping?"""),
("code", """import sys, pathlib
sys.path.insert(0, str(pathlib.Path.cwd()))
import numpy as np
from abtest import decision, pitfalls, stats, validation
from abtest.scenarios import BASE, worlds
from abtest.sim import simulate, truth

np.set_printoptions(precision=3, suppress=True)
W = worlds()
t = truth(W["effective"])
print(f"TRUE effect in the 'effective' world: {100*t['rel_change']:.1f}% agent minutes per contact")
print(f"  minutes per contact {t['minutes_ctrl']:.2f} -> {t['minutes_treat']:.2f}")
print(f"  deflection rate     {100*t['deflect_ctrl']:.1f}% -> {100*t['deflect_treat']:.1f}%")"""),
("md", """## 1. Define the metrics before looking at any data

| metric | definition | role |
|---|---|---|
| **minutes per contact** | agent minutes per contact; a deflected contact counts as **0** | primary |
| deflection rate | share of contacts closed with no agent | secondary |
| adoption | share of *treated, non-deflected* contacts where the agent used the draft | diagnostic (exists only in treatment) |
| edit ratio | how much of an adopted draft was rewritten | diagnostic (exists only in treatment) |
| reopen within 7 days | contact reopened | **guardrail** |
| low satisfaction score | customer scored low | **guardrail** |

Why *minutes per contact* and not *handling time per ticket*? Because the second one only counts
tickets that were **not** deflected, and the treatment decides which tickets those are (section 7)."""),
("code", """d = simulate(W["effective"], 15_400, seed=424242)
a = d["arm"] == 1
print(f"units: treated {a.sum()}, control {(~a).sum()}")
r = stats.ratio_change(d["minutes"][a], d["minutes"][~a])
print(f"minutes per contact: change {100*r['rel']:.1f}%  95% CI [{100*r['lo']:.1f}%, {100*r['hi']:.1f}%]")
print(f"adoption among treated, non-deflected: {d['adopted'][a & ~d['deflected']].mean():.2f}")
print(f"mean edit ratio among adopted: {d['edit'][d['adopted']].mean():.2f}")
print(f"truth: {100*t['rel_change']:.1f}%  -> the interval {'covers' if r['lo'] <= t['rel_change'] <= r['hi'] else 'misses'} it")"""),
("md", """## 2. How many users? (and does the formula survive contact with a simulation?)

A pilot on historical **control-only** data gives the variance, the correlation with the pre-period
metric (for CUPED) and the guardrail base rates."""),
("code", """pil = validation.pilot(n=20_000)
pl = validation.plan(pil)
print({k: round(v, 3) if isinstance(v, float) else v for k, v in pil.items()})
for k in ("n_primary_raw", "n_primary_cuped", "n_guardrail_reopen", "n_guardrail_csat", "n_per_arm", "binding"):
    print(f"{k:20s} {pl[k]}")
print()
print("The guardrails, not the headline metric, decide the sample size.")
print(f"(this pilot is smaller than the one behind the frozen plan, which uses {decision.load_prereg()['n_per_arm']} per arm)")"""),
("code", """rows = validation.validate(n_sims=300)["rows"]
for x in rows:
    print(f"{x['metric']:28s} n/arm {x['n_per_arm']:5d}  false-positive {100*x['fpr']:.1f}% (nominal 5%)  power {100*x['power']:.1f}% (target 80%)")"""),
("md", """## 3. Peeking: the dashboard is not innocent

Checking the p-value ten times and stopping at the first p < 0.05, in a world where **nothing happens**:"""),
("code", """pk = pitfalls.peeking(n_sims=400)
print(f"false positives, one planned look      : {100*pk['null']['fixed']:.1f}%")
print(f"false positives, peek and stop early   : {100*pk['null']['peeking']:.1f}%")
print(f"false positives, mixture sequential test: {100*pk['null']['msprt']:.1f}%")
print(f"sequential power under a real effect    : {100*pk['alternative']['msprt']:.1f}%  (the price of being allowed to look)")"""),
("md", """## 4. Sample ratio mismatch: the alarm that protects everything else

A bug silently drops long contacts from the treated arm. Both arms still *look* similar, and the
result is a spectacular, false win."""),
("code", """s = pitfalls.srm(n_sims_false_alarm=5000, n_sims_bug=80)
print(f"alarm with a correct randomiser   : {100*s['false_alarm_rate']:.2f}% (alpha = {s['alpha']})")
print(f"treated share with the bug        : {100*s['treated_share_mean']:.1f}% instead of 50%")
print(f"SRM test catches the bug          : {100*s['srm_detects_bug']:.0f}% of runs")
print(f"'significant improvement' without checking SRM: {100*s['bug_false_win_rate']:.0f}% of runs (true effect 0)")"""),
("md", """## 5. Confounding: Simpson, self-selection and clustering

Three ways the comparison stops being causal."""),
("code", """sp = pitfalls.simpson(n_sims=20, n=20_000)
print("Simpson (assistant switched on mostly for hard contacts):")
print(f"  true effect on deflection   {100*sp['true_diff']:+.1f} pp")
print(f"  pooled comparison           {100*sp['pooled_mean']:+.1f} pp  (wrong sign in {100*sp['pooled_sign_reversed']:.0f}% of runs)")
print(f"  stratified by segment       {100*sp['stratified_mean']:+.1f} pp")
sb = pitfalls.selection_bias(n_sims=30, n=10_000)["null"]
print("Agents opt in, true effect is zero:")
print(f"  users vs non-users          {100*sb['naive_mean_rel']:+.1f}%   randomised {100*sb['randomised_mean_rel']:+.1f}%")
cl = pitfalls.clustering(n_sims=150, n=6_000)
print("Rollout by agent, true effect is zero:")
print(f"  design effect {cl['design_effect']:.1f}; contacts-as-independent test rejects {100*cl['null']['naive_reject']:.0f}%, agent-level test {100*cl['null']['cluster_reject']:.0f}%")"""),
("md", """## 6. Many metrics, many segments

Sixteen looks at a world where nothing happened."""),
("code", """mc = pitfalls.multiple_comparisons(n_sims=250, n=3_000)
print(f"P(at least one 'significant' result): {100*mc['fwer_naive']:.0f}% raw, {100*mc['fwer_holm']:.1f}% Holm, {100*mc['fwer_bh']:.1f}% Benjamini-Hochberg")"""),
("md", """## 7. The metric that lies

Conditioning on 'not deflected' (what *handling time per ticket* does) conditions on something the
treatment changed."""),
("code", """pt = pitfalls.post_treatment(n=100_000)
print(f"minutes per contact  : {100*pt['est_per_contact_rel']:+.1f}%   (truth {100*pt['true_per_contact_rel']:+.1f}%)")
print(f"minutes per ticket   : {100*pt['est_per_handled_rel']:+.1f}%   (truth {100*pt['true_per_handled_rel']:+.1f}%)  <- looks like the assistant slows agents down")"""),
("md", """## 8. Variance reduction without bias: CUPED"""),
("code", """cu = pitfalls.cuped(n_sims=120)
print(f"correlation with the pre-period metric {cu['rho']:.2f}; variance reduced {100*cu['variance_reduction']:.0f}% (rho^2 predicts {100*cu['predicted_by_rho2']:.0f}%)")
print(f"mean estimate {cu['adj_mean']:.3f} adjusted, {cu['raw_mean']:.3f} raw, truth {cu['true_diff']:.3f} minutes")"""),
("md", """## 9. The decision, written down before the experiment

`config/prereg.json` holds the thresholds and `config/prereg.lock` its hash; the decision function
refuses to run if they differ. SHIP / ITERATE / STOP, with a reason code."""),
("code", """cfg = decision.load_prereg()
print({k: cfg[k] for k in ("n_per_arm", "srm_alpha", "p_treat")})
print(cfg["primary"])
print(cfg["guardrails"])
for name, seed in (("effective", 11), ("null", 12), ("harmful", 13)):
    res = decision.analyze(simulate(W[name], 2 * cfg["n_per_arm"], seed), cfg)
    p = res["primary"]
    g = res["guardrails"]
    print(f"{name:10s} minutes {100*p['rel']:+5.1f}% [{100*p['lo']:+5.1f}, {100*p['hi']:+5.1f}]  "
          f"reopen {100*g['reopen']['diff']:+.1f} pp  -> {res['decision']} ({res['reason']})")"""),
("code", """try:
    decision.analyze(simulate(W["effective"], 4_000, 1), cfg)
except decision.PreregError as e:
    print("refused:", e)"""),
("md", """## 10. What the frozen rule did on seeds nobody tuned on

The numbers below come from `reports/analysis.json` (200 experiments per world, evaluated once
after the plan was frozen)."""),
("code", """import json
h = json.load(open("reports/analysis.json"))["heldout"]["worlds"]
print(f"{'world':10s} {'true':>7s} {'SHIP':>6s} {'ITERATE':>8s} {'STOP':>6s}")
for k, w in h.items():
    print(f"{k:10s} {100*w['true_rel']:6.1f}% {100*w['ship']:5.1f}% {100*w['iterate']:7.1f}% {100*w['stop']:5.1f}%")"""),
("md", """### Read this before trusting any of it

* Synthetic data prove the **method**, not an **effect**.
* The analysis and the simulator share assumptions; real data add interference, seasonality,
  heavy tails and metric drift.
* A true -3% effect is sometimes shipped (see the `small` row): at this sample size the data cannot
  tell -3% from the -5% threshold.

**Try it:** change `delta_deflect` or `time_saving` in `abtest/scenarios.py`, re-run section 9,
and see where the decision flips. Then explain *why* it flips."""),
]


def main():
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.cells = [nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src) for kind, src in CELLS]
    out = ROOT / "notebooks" / "walkthrough.ipynb"
    out.parent.mkdir(exist_ok=True)
    nbf.write(nb, out)
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
