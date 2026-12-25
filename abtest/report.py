"""Builds reports/analysis.json and reports/analysis.md from the experiments, and checks that a
fresh run still reproduces the committed numbers."""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import decision, pitfalls, validation
from .scenarios import worlds
from .sim import truth

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"


def _round(o, nd=4):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: _round(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_round(v, nd) for v in o]
    return o


def compute() -> dict:
    cfg = decision.load_prereg()
    return _round(dict(
        worlds={k: {kk: vv for kk, vv in truth(sc).items() if kk != "deflect_diff_by_seg"}
                for k, sc in worlds().items()},
        validation=validation.validate(),
        pitfalls=pitfalls.run_all(),
        calibration_dev=validation.calibrate(),
        prereg=dict(sha256=decision.prereg_hash(), n_per_arm=cfg["n_per_arm"],
                    primary=cfg["primary"], guardrails=cfg["guardrails"]),
        heldout=validation.heldout(cfg),
    ))


# ----------------------------------------------------------------------------- comparison
def _walk(a, b, path, bad, tol):
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            bad.append(f"{path}: keys differ")
            return
        for k in a:
            _walk(a[k], b[k], f"{path}/{k}", bad, tol)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            bad.append(f"{path}: length differs")
            return
        for i, (x, y) in enumerate(zip(a, b)):
            _walk(x, y, f"{path}[{i}]", bad, tol)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) \
            and not isinstance(a, bool) and not isinstance(b, bool):
        if not math.isclose(a, b, rel_tol=0.01, abs_tol=tol):
            bad.append(f"{path}: {a} vs {b}")
    elif a != b:
        bad.append(f"{path}: {a!r} vs {b!r}")


def compare(fresh: dict, committed: dict, tol: float = 0.02) -> list[str]:
    """Differences between two reports. Rates tolerate a couple of flipped simulations (the
    two platforms may round the last digit differently); anything structural must match."""
    bad: list[str] = []
    _walk(fresh, committed, "", bad, tol)
    return bad


# ----------------------------------------------------------------------------- markdown
def _pct(x, nd=1):
    return f"{100 * x:.{nd}f}%"


def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def markdown(r: dict) -> str:
    L: list[str] = []
    A = L.append
    A("# Analysis report\n")
    A("Everything below is produced by `python -m abtest report` from a seeded simulator whose true "
      "effects are known exactly. **It demonstrates how the method behaves; it measures no real "
      "effect of any real product.** Re-running it reproduces these numbers (CI checks it).\n")

    A("## 1. The simulated worlds (known truth)\n")
    rows = [[k, _pct(v["rel_change"]), f"{v['minutes_ctrl']:.2f} -> {v['minutes_treat']:.2f}",
             _pct(v["deflect_ctrl"]) + " -> " + _pct(v["deflect_treat"]), _pct(v["adoption"], 0),
             f"{100 * v['reopen_diff']:+.1f} pp", f"{100 * v['csat_diff']:+.1f} pp"]
            for k, v in r["worlds"].items()]
    A(_table(["world", "true change in minutes/contact", "minutes/contact", "deflection", "adoption",
              "reopen rate", "low-CSAT rate"], rows) + "\n")

    v = r["validation"]
    A("## 2. Sample size, validated against simulation\n")
    pl, pil = v["plan"], v["pilot"]
    A(f"Pilot (control-only, DEV seeds, n={pil['n']:,}): mean {pil['mean']:.2f} min/contact, "
      f"sd {pil['sd']:.2f}, CUPED correlation {pil['rho']:.2f}, reopen {_pct(pil['reopen'])}, "
      f"low-CSAT {_pct(pil['csat_low'])}.\n")
    A(_table(["requirement", "n per arm"],
             [["primary, raw", f"{pl['n_primary_raw']:,}"], ["primary, CUPED", f"{pl['n_primary_cuped']:,}"],
              [f"guardrail reopen (power {_pct(pl['guardrail_power'], 0)})", f"{pl['n_guardrail_reopen']:,}"],
              [f"guardrail low-CSAT (power {_pct(pl['guardrail_power'], 0)})", f"{pl['n_guardrail_csat']:,}"],
              [f"**planned** (max x {pl['safety_factor']}, binding: {pl['binding']})",
               f"**{pl['n_per_arm']:,}**"]]) + "\n")
    A(f"Empirical check ({v['n_sims']:,} simulated experiments per cell; +- is the 95% simulation error):\n")
    A(_table(["metric", "n per arm", "false-positive rate (nominal 5%)", "power (target 80%)"],
             [[x["metric"], f"{x['n_per_arm']:,}",
               f"{_pct(x['fpr'])} +- {_pct(x['fpr_halfwidth'])}",
               f"{_pct(x['power'])} +- {_pct(x['power_halfwidth'])}"] for x in v["rows"]]) + "\n")

    p = r["pitfalls"]
    A("## 3. Classic mistakes, measured\n")
    pk = p["peeking"]
    A(f"### 3.1 Peeking (stop at the first p < 0.05 out of {pk['n_looks']} looks)\n")
    A(_table(["procedure", "false positives, no effect", "power at the planned MDE"],
             [["one pre-planned look", _pct(pk["null"]["fixed"]), _pct(pk["alternative"]["fixed"])],
              ["peek and stop early", _pct(pk["null"]["peeking"]), _pct(pk["alternative"]["peeking"])],
              ["mixture sequential test (mSPRT)", _pct(pk["null"]["msprt"]), _pct(pk["alternative"]["msprt"])]])
      + f"\n\nThe sequential test stops, when it stops, after {_pct(pk['alternative']['msprt_mean_stop_fraction'], 0)} "
        "of the planned sample on average under a real effect.\n")
    s = p["srm"]
    A("### 3.2 Sample ratio mismatch\n")
    A(f"With a correct randomiser the alarm (alpha = {s['alpha']}) fired in {_pct(s['false_alarm_rate'], 2)} "
      f"of {20_000:,} checks. A logging bug ({s['lost_rule']}) left the treated share at "
      f"{_pct(s['treated_share_mean'])} instead of 50%. The SRM test caught it in "
      f"{_pct(s['srm_detects_bug'], 0)} of {s['n_sims_bug']} runs; without it, "
      f"{_pct(s['bug_false_win_rate'], 0)} of runs reported a statistically significant "
      f"improvement (mean estimate {_pct(s['bug_mean_rel_estimate'])}, true effect 0%).\n")
    n = p["novelty"]
    A("### 3.3 Novelty effect\n")
    A(f"True long-run change {_pct(n['true_long_run_rel'])}. Mean estimate by week: "
      + ", ".join(f"{_pct(x)}" for x in n["weekly_mean_rel"])
      + f". Week 1 overstates the long-run effect {n['week1_overstatement']:.2f}x; week 4 "
        f"{n['last_week_overstatement']:.2f}x. A single week reached the -5% ship threshold in "
        f"{_pct(n['share_week1_reaches_threshold'], 0)} of experiments, the last week in "
        f"{_pct(n['share_last_week_reaches_threshold'], 0)}.\n")
    sp = p["simpson"]
    A("### 3.4 Simpson's paradox (exposure not random)\n")
    A(f"True effect on deflection {100 * sp['true_diff']:+.1f} pp (by segment "
      + ", ".join(f"{100 * x:+.1f}" for x in sp["true_by_segment"]) + " pp). Pooled comparison: "
      f"{100 * sp['pooled_mean']:+.1f} pp, wrong sign in {_pct(sp['pooled_sign_reversed'], 0)} of runs. "
      f"Stratified by segment: {100 * sp['stratified_mean']:+.1f} pp. With randomisation: "
      f"{100 * sp['randomised_mean']:+.1f} pp.\n")
    sb = p["selection_bias"]
    A("### 3.5 Self-selection (agents opt in)\n")
    A(_table(["true effect", "opt-in comparison", "randomised", "opt-in 'significant improvement'"],
             [[_pct(sb[k]["true_rel"]), _pct(sb[k]["naive_mean_rel"]), _pct(sb[k]["randomised_mean_rel"]),
               _pct(sb[k]["naive_significant_improvement"], 0)] for k in ("null", "mde")]) + "\n")
    mc = p["multiple_comparisons"]
    A("### 3.6 Many comparisons\n")
    A(f"{mc['n_tests']} tests on a world where nothing happened. Probability of at least one "
      f"p < 0.05: **{_pct(mc['fwer_naive'], 0)}** unadjusted (independent-tests formula "
      f"{_pct(mc['independent_formula'], 0)}; metrics are correlated), {_pct(mc['fwer_holm'])} with "
      f"Holm, {_pct(mc['fwer_bh'])} with Benjamini-Hochberg. Mean false discoveries unadjusted: "
      f"{mc['mean_false_discoveries_naive']:.2f}.\n")
    cl = p["clustering"]
    A("### 3.7 Non-independent units (rollout by agent)\n")
    A(f"{cl['n_agents']} agents, {cl['n']:,} contacts: intraclass correlation {cl['icc']:.3f}, design "
      f"effect {cl['design_effect']:.1f}, effective sample {cl['effective_n']:.0f} of {cl['n']:,}.\n")
    A(_table(["test", "false positives, no effect", "rejects, real effect"],
             [["treat contacts as independent", _pct(cl["null"]["naive_reject"]), _pct(cl["effective"]["naive_reject"])],
              ["test on agent means", _pct(cl["null"]["cluster_reject"]), _pct(cl["effective"]["cluster_reject"])]])
      + "\n")
    cu = p["cuped"]
    A("### 3.8 Variance reduction with CUPED\n")
    A(f"Correlation with the pre-period metric {cu['rho']:.2f} (rho^2 = {_pct(cu['predicted_by_rho2'], 0)}). "
      f"Across {cu['n_sims']} runs the estimator's variance fell {_pct(cu['variance_reduction'], 0)}; mean "
      f"estimate {cu['adj_mean']:.3f} vs {cu['raw_mean']:.3f} raw vs true {cu['true_diff']:.3f} minutes "
      "(no bias).\n")
    pt = p["post_treatment"]
    A("### 3.9 Conditioning on something the treatment changes\n")
    A(f"A world where the assistant deflects many easy contacts. True change in minutes per contact "
      f"{_pct(pt['true_per_contact_rel'])}; 'average handling time per handled ticket' "
      f"{_pct(pt['true_per_handled_rel'])} (estimated {_pct(pt['est_per_handled_rel'])}): the metric "
      "gets worse because the easy tickets left.\n")

    A("## 4. The decision rule\n")
    pr = r["prereg"]
    A(f"Frozen before running anything (`config/prereg.json`, sha256 `{pr['sha256'][:16]}...`): "
      f"n = {pr['n_per_arm']:,} per arm; primary metric relative change in agent minutes per contact, "
      f"CUPED, 95% CI; SHIP needs the CI upper bound < {pr['primary']['ship_upper_max']:g} and a point "
      f"estimate <= {_pct(pr['primary']['practical_rel'], 0)}; guardrail margin "
      f"{100 * pr['guardrails']['reopen']['margin']:.1f} pp.\n")
    A("**Dev calibration** (DEV seeds, used to choose guardrail power and the ship bar; rate of SHIP):\n")
    dev_rows = []
    for c in r["calibration_dev"]:
        w = c["worlds"]
        dev_rows.append([f"{_pct(c['guardrail_power'], 0)}", f"{c['ship_upper_max']:g}", f"{c['n_per_arm']:,}"]
                        + [_pct(w[k]["ship"], 0) for k in ("effective", "mde", "small", "null", "harmful")])
    A(_table(["guardrail power", "ship bar", "n/arm", "effective", "mde", "small", "null", "harmful"],
             dev_rows) + "\n")
    h = r["heldout"]
    A(f"**Held-out evaluation** ({h['runs_per_world']} experiments per world, seeds from {h['seed_base']:,}, "
      "run once after freezing):\n")
    rows = []
    for k, w in h["worlds"].items():
        rows.append([k, _pct(w["true_rel"]), w["expected"], _pct(w["ship"], 1), _pct(w["iterate"], 1),
                     _pct(w["stop"], 1), _pct(w["correct_rate"], 1),
                     ", ".join(f"{a} {_pct(b, 1)}" for a, b in w["reasons"].items())])
    A(_table(["world", "true change", "right call", "SHIP", "ITERATE", "STOP", "right-call rate", "reasons"],
             rows) + "\n")
    A("## 5. Limits\n")
    A("* Synthetic data proves the **method**, not a **real effect**: nothing here says an AI assistant "
      "saves 11% of agent time anywhere.\n"
      "* The simulator is built from the same assumptions the analysis makes (independent contacts "
      "unless stated, stable effect, light tails); real data break these in ways no simulation here "
      "covers: interference between units, seasonality, heavy tails, metric definitions that drift.\n"
      "* The decision rule was tuned on DEV worlds and evaluated on held-out *seeds* of the same "
      "worlds: that checks overfitting to a seed, not generalisation to a different product.\n"
      "* A small true effect (-3%) is sometimes shipped (see the `small` row above): at this sample size the data "
      "cannot separate -3% from the -5% threshold. That is a property of the design, not a bug.\n")
    return "\n".join(L)


def write(r: dict) -> None:
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "analysis.json").write_text(json.dumps(r, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (REPORTS / "analysis.md").write_text(markdown(r) + "\n", encoding="utf-8")
