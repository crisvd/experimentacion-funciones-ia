"""Planning, validation and the operating characteristics of the decision rule.

Three separate uses of simulated data, with separate seed ranges (see `scenarios`):

* DEV pilot      -> estimates the variance, the CUPED correlation and the base rates a team
                    would take from historical data. It sees control-only data.
* DEV validation -> checks the sample-size formulas: at the planned n the empirical
                    false-positive rate must be ~5% and the empirical power ~80%.
* HELD-OUT       -> runs the frozen decision rule once over worlds whose truth is known.
"""
from __future__ import annotations

import json
import math
from dataclasses import replace

import numpy as np

from . import decision, stats
from .scenarios import BASE, DEV_SEED, HELDOUT_SEED, worlds
from .sim import simulate, truth

ALPHA, POWER = 0.05, 0.80
MDE_REL = -0.08          # the effect we want to be able to detect
PRACTICAL_REL = -0.05    # the smallest effect worth shipping for
GUARDRAIL_MARGIN = 0.015  # extra reopen / low-CSAT rate we refuse to accept
GUARDRAIL_POWER = 0.90   # chance of clearing a guardrail when the feature is in fact harmless
SHIP_UPPER_MAX = 0.0    # SHIP also needs the CI upper bound below this; -0.02 tried on DEV, no gain
SAFETY = 1.10            # the pilot's variance estimate is itself noisy
P_TREAT = 0.5


def _wilson_half(p: float, n: int) -> float:
    return 1.96 * math.sqrt(max(p * (1 - p), 1e-12) / n)


# ----------------------------------------------------------------------------- pilot + plan
def pilot(n: int = 40_000, seed: int = DEV_SEED) -> dict:
    """Control-only historical data: what the team would know before the test."""
    d = simulate(replace(BASE, p_treat=0.0), n, seed)
    y = d["minutes"]
    _, _, rho = stats.cuped_adjust(y, d["x_pre"])
    return dict(n=n, mean=float(y.mean()), sd=float(y.std(ddof=1)), rho=float(rho),
                deflect=float(d["deflected"].mean()), reopen=float(d["reopen"].mean()),
                csat_low=float(d["csat_low"].mean()))


def plan(pil: dict, guardrail_power: float = GUARDRAIL_POWER) -> dict:
    mean, sd, rho = pil["mean"], pil["sd"], pil["rho"]
    delta = abs(MDE_REL) * mean
    n_raw = stats.n_per_arm_mean(sd, delta, ALPHA, POWER)
    n_cuped = stats.n_per_arm_mean(sd * math.sqrt(1 - rho ** 2), delta, ALPHA, POWER)
    n_reopen = stats.n_per_arm_noninferiority(pil["reopen"], GUARDRAIL_MARGIN, ALPHA, guardrail_power)
    n_csat = stats.n_per_arm_noninferiority(pil["csat_low"], GUARDRAIL_MARGIN, ALPHA, guardrail_power)
    n = math.ceil(max(n_cuped, n_reopen, n_csat) * SAFETY / 100) * 100
    return dict(delta_minutes=delta, n_primary_raw=n_raw, n_primary_cuped=n_cuped,
                n_guardrail_reopen=n_reopen, n_guardrail_csat=n_csat,
                guardrail_power=guardrail_power, safety_factor=SAFETY, n_per_arm=n,
                binding="primary (CUPED)" if n_cuped >= max(n_reopen, n_csat) else "guardrail")


def build_prereg(ship_upper_max: float = SHIP_UPPER_MAX,
                 guardrail_power: float = GUARDRAIL_POWER) -> dict:
    pil = pilot()
    pl = plan(pil, guardrail_power)
    return dict(
        version=1,
        description="Frozen analysis plan for the suggested-reply / instant-answer experiment. "
                    "Edit only before launch, and update config/prereg.lock in the same commit.",
        primary=dict(metric="minutes", unit="relative change in agent minutes per contact "
                     "(deflected contacts count as 0)", mde_rel=MDE_REL, practical_rel=PRACTICAL_REL,
                     alpha=ALPHA, power=POWER, cuped=True, ship_upper_max=ship_upper_max),
        guardrails={"reopen": {"margin": GUARDRAIL_MARGIN}, "csat_low": {"margin": GUARDRAIL_MARGIN}},
        srm_alpha=0.001, p_treat=P_TREAT, run_days=14,
        n_per_arm=pl["n_per_arm"],
        derived_from_dev_pilot=dict(pilot=pil, plan=pl, dev_seed=DEV_SEED),
        heldout=dict(seed_base=HELDOUT_SEED, runs_per_world=200),
    )


def freeze() -> dict:
    cfg = build_prereg()
    decision.PREREG.parent.mkdir(exist_ok=True)
    decision.PREREG.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    decision.LOCK.write_text(decision.prereg_hash() + "\n", encoding="utf-8")
    return cfg


# ----------------------------------------------------------------------------- validation
def _rates(sc, n_per_arm: int, n_sims: int, seed: int, tests) -> dict[str, float]:
    hits = {k: 0 for k in tests}
    for i in range(n_sims):
        d = simulate(sc, 2 * n_per_arm, seed + i)
        a = d["arm"] == 1
        for k, fn in tests.items():
            hits[k] += fn(d, a) < ALPHA
    return {k: v / n_sims for k, v in hits.items()}


def validate(n_sims: int = 1500, seed: int = DEV_SEED + 1_000) -> dict:
    """Empirical false-positive rate and power at the planned sample sizes."""
    w = worlds()
    pil = pilot()
    pl = plan(pil)
    t_mde = truth(w["mde"])
    n_defl = stats.n_per_arm_prop(t_mde["deflect_ctrl"], t_mde["deflect_treat"], ALPHA, POWER)

    def minutes_raw(d, a):
        return stats.mean_diff(d["minutes"][a], d["minutes"][~a])["p"]

    def minutes_cuped(d, a):
        y, _, _ = stats.cuped_adjust(d["minutes"], d["x_pre"])
        return stats.mean_diff(y[a], y[~a])["p"]

    def deflection(d, a):
        x = d["deflected"]
        return stats.prop_diff(int(x[a].sum()), int(a.sum()), int(x[~a].sum()), int((~a).sum()))["p"]

    rows = []
    for name, n, fn in (("minutes per contact (raw)", pl["n_primary_raw"], minutes_raw),
                        ("minutes per contact (CUPED)", pl["n_primary_cuped"], minutes_cuped),
                        ("deflection rate", n_defl, deflection)):
        fpr = _rates(w["null"], n, n_sims, seed, {"x": fn})["x"]
        pw = _rates(w["mde"], n, n_sims, seed + 100_000, {"x": fn})["x"]
        rows.append(dict(metric=name, n_per_arm=n, fpr=fpr, fpr_halfwidth=_wilson_half(fpr, n_sims),
                         power=pw, power_halfwidth=_wilson_half(pw, n_sims)))
    return dict(n_sims=n_sims, alpha=ALPHA, target_power=POWER, pilot=pil, plan=pl, rows=rows)


# ----------------------------------------------------------------------------- decision rule
# What the rule SHOULD do in each world, written down independently of the results.
EXPECTED = {"effective": "SHIP", "mde": "SHIP", "small": "NOT_SHIP", "null": "NOT_SHIP",
            "harmful": "NOT_SHIP"}


def operating_characteristics(prereg: dict, runs: int, seed_base: int,
                              names: tuple[str, ...] | None = None) -> dict:
    out = {}
    for wi, (name, sc) in enumerate(worlds().items()):
        if names and name not in names:
            continue
        counts = {"SHIP": 0, "ITERATE": 0, "STOP": 0}
        reasons: dict[str, int] = {}
        for i in range(runs):
            d = simulate(sc, 2 * prereg["n_per_arm"], seed_base + wi * 10_000 + i)
            r = decision.analyze(d, prereg)
            counts[r["decision"]] += 1
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        t = truth(sc)
        want = EXPECTED[name]
        correct = counts["SHIP"] / runs if want == "SHIP" else 1 - counts["SHIP"] / runs
        out[name] = dict(true_rel=t["rel_change"], true_reopen_diff=t["reopen_diff"],
                         true_csat_diff=t["csat_diff"], expected=want, runs=runs,
                         **{k.lower(): v / runs for k, v in counts.items()},
                         reasons={k: v / runs for k, v in sorted(reasons.items())},
                         correct_rate=correct)
    return out


def calibrate(candidates=((0.80, 0.0), (0.80, -0.02), (0.90, 0.0), (0.90, -0.02)),
              runs: int = 200, seed_base: int = DEV_SEED + 5_000) -> list:
    """DEV ONLY: how guardrail power and the SHIP bar trade missed wins against wrong ships.
    Used once, before freezing; never on the held-out seeds."""
    res = []
    for gp, c in candidates:
        cfg = build_prereg(c, gp)
        res.append(dict(guardrail_power=gp, ship_upper_max=c, n_per_arm=cfg["n_per_arm"],
                        worlds=operating_characteristics(cfg, runs, seed_base)))
    return res


def heldout(prereg: dict | None = None) -> dict:
    """The final evaluation of the FROZEN rule on seeds nobody tuned on."""
    cfg = prereg or decision.load_prereg()
    h = cfg["heldout"]
    return dict(prereg_sha256=decision.prereg_hash(), n_per_arm=cfg["n_per_arm"],
                runs_per_world=h["runs_per_world"], seed_base=h["seed_base"],
                worlds=operating_characteristics(cfg, h["runs_per_world"], h["seed_base"]))
