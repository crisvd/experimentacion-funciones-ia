"""Seeded simulator of an AI support assistant, with a KNOWN true effect.

The feature being tested (invented for this repository, no real data):

* **Instant answer.** Before a ticket reaches an agent, the customer is offered an
  AI answer. If it works the contact is *deflected* (no agent minutes at all).
* **Suggested reply.** If the contact is not deflected, the agent gets an AI-drafted
  reply. The agent *adopts* it (or not) and *edits* it; adopting saves handling time
  in proportion to how little was edited.

Every unit is one customer contact. The simulator returns plain numpy arrays so any
analysis in this repository runs on exactly the same data structure.

Because every random factor is multiplicative with mean one and independent of the
others, the TRUE effect has a closed form (`truth`). Tests check the simulator against
it, so "the known effect" is a computed fact and not an assumption.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.special import expit, logit

SEGMENTS = ("billing", "technical", "account")
SEG_W = np.array([0.45, 0.30, 0.25])      # share of contacts per segment
SEG_MIN = np.array([6.0, 14.0, 9.0])      # mean agent minutes per handled contact
SEG_DEFL = np.array([0.15, 0.04, 0.10])   # control deflection probability


@dataclass(frozen=True)
class Scenario:
    """Every knob of the simulated world. Defaults describe a modest, plausible feature."""

    n_agents: int = 40
    sigma_agent: float = 0.25      # log-sd of agent speed (mean-one lognormal)
    sigma_customer: float = 0.5    # log-sd of customer complexity (persists across contacts)
    sigma_noise: float = 0.45      # log-sd of contact-level noise
    sigma_pre: float = 0.35        # log-sd of the noise in the pre-period measurement
    delta_deflect: float = 0.25    # treatment shift on the logit of deflection
    adopt: float = 0.50            # long-run probability an agent adopts the suggestion
    adopt_sd: float = 0.50         # agent-to-agent spread of that probability (logit scale)
    time_saving: float = 0.25      # fraction of handling time saved when adopted unedited
    edit_a: float = 2.0            # Beta(a, b) of the edit ratio among adopted replies
    edit_b: float = 5.0
    reopen_base: float = 0.08      # guardrail 1: reopened within 7 days
    csat_low_base: float = 0.06    # guardrail 2: low satisfaction score
    harm_reopen: float = 0.0       # extra reopen probability on AI-deflected contacts
    harm_csat: float = 0.0         # extra low-CSAT probability on AI-deflected contacts
    novelty_boost: float = 0.0     # extra adoption on day 0, decaying
    novelty_tau: float = 4.0       # days
    run_days: float = 14.0
    assign: str = "customer"       # "customer" | "agent" (cluster) | "optin" (self-selected)
    p_treat: float = 0.5
    treat_prob_by_seg: tuple | None = None   # non-random exposure (Simpson demo)
    optin_strength: float = 2.0    # how strongly fast agents opt in ("optin" only)


def _ln1(rng: np.random.Generator, sigma: float, size) -> np.ndarray:
    """Lognormal with mean exactly 1."""
    return np.exp(rng.normal(0.0, sigma, size) - sigma ** 2 / 2)


def simulate(sc: Scenario, n: int, seed: int) -> dict[str, np.ndarray]:
    """One experiment of `n` units, ordered by arrival time."""
    rng = np.random.default_rng(seed)
    a = sc.n_agents
    z_agent = rng.normal(size=a)
    m_agent = np.exp(sc.sigma_agent * z_agent - sc.sigma_agent ** 2 / 2)
    u_agent = rng.normal(0.0, sc.adopt_sd, a)

    seg = rng.choice(3, size=n, p=SEG_W)
    agent = rng.integers(0, a, n)
    day = np.sort(rng.random(n)) * sc.run_days

    if sc.assign == "customer":
        p = np.full(n, sc.p_treat) if sc.treat_prob_by_seg is None \
            else np.asarray(sc.treat_prob_by_seg)[seg]
        arm = (rng.random(n) < p).astype(np.int8)
    elif sc.assign == "agent":
        treated = np.zeros(a, bool)
        treated[rng.permutation(a)[: int(round(a * sc.p_treat))]] = True
        arm = treated[agent].astype(np.int8)
    elif sc.assign == "optin":
        optin = rng.random(a) < expit(-sc.optin_strength * z_agent)   # fast agents opt in
        arm = optin[agent].astype(np.int8)
    else:
        raise ValueError(f"unknown assign mode {sc.assign!r}")

    complexity = _ln1(rng, sc.sigma_customer, n)
    noise = _ln1(rng, sc.sigma_noise, n)
    pre_noise = _ln1(rng, sc.sigma_pre, n)
    base = SEG_MIN[seg] * complexity * m_agent[agent] * noise
    x_pre = SEG_MIN[seg] * complexity * pre_noise     # customer's pre-period minutes (pre-treatment)

    p_def = expit(logit(SEG_DEFL[seg]) + sc.delta_deflect * arm)
    deflected = rng.random(n) < p_def

    alpha = expit(logit(sc.adopt) + u_agent[agent])
    if sc.novelty_boost:
        alpha = np.minimum(0.97, alpha + sc.novelty_boost * np.exp(-day / sc.novelty_tau))
    adopted = (arm == 1) & ~deflected & (rng.random(n) < alpha)
    edit = np.where(adopted, rng.beta(sc.edit_a, sc.edit_b, n), 0.0)
    minutes = np.where(deflected, 0.0, base * (1.0 - sc.time_saving * (1.0 - edit) * adopted))

    ai_deflected = (arm == 1) & deflected
    reopen = rng.random(n) < sc.reopen_base + sc.harm_reopen * ai_deflected
    csat_low = rng.random(n) < sc.csat_low_base + sc.harm_csat * ai_deflected

    return dict(arm=arm, seg=seg.astype(np.int8), agent=agent.astype(np.int16), day=day,
                x_pre=x_pre, deflected=deflected, adopted=adopted, edit=edit,
                minutes=minutes, reopen=reopen, csat_low=csat_low)


def _gauss_hermite_mean(fn, sd: float) -> float:
    x, w = np.polynomial.hermite_e.hermegauss(60)
    return float(np.sum(w * fn(sd * x)) / np.sqrt(2 * np.pi))


def truth(sc: Scenario) -> dict[str, float]:
    """Exact long-run causal effects of the scenario (novelty ignored: it is transient)."""
    pc = SEG_DEFL
    pt = expit(logit(pc) + sc.delta_deflect)
    alpha_bar = _gauss_hermite_mean(lambda u: expit(logit(sc.adopt) + u), sc.adopt_sd)
    edit_bar = sc.edit_a / (sc.edit_a + sc.edit_b)
    factor = 1.0 - sc.time_saving * (1.0 - edit_bar) * alpha_bar
    ctrl = float(np.sum(SEG_W * (1 - pc) * SEG_MIN))
    treat = float(np.sum(SEG_W * (1 - pt) * SEG_MIN)) * factor
    defl_c, defl_t = float(np.sum(SEG_W * pc)), float(np.sum(SEG_W * pt))
    return dict(minutes_ctrl=ctrl, minutes_treat=treat, minutes_diff=treat - ctrl,
                rel_change=treat / ctrl - 1.0,
                deflect_ctrl=defl_c, deflect_treat=defl_t, deflect_diff=defl_t - defl_c,
                deflect_diff_by_seg=tuple(float(v) for v in pt - pc),
                adoption=alpha_bar, edit_mean=edit_bar,
                reopen_diff=sc.harm_reopen * defl_t, csat_diff=sc.harm_csat * defl_t,
                minutes_per_handled_ctrl=ctrl / (1 - defl_c),
                minutes_per_handled_treat=treat / (1 - defl_t))


def with_rel_effect(sc: Scenario, target_rel: float) -> Scenario:
    """Return `sc` with `time_saving` set so the true relative change in minutes per contact
    equals `target_rel` (e.g. -0.10). Deflection alone must not already exceed the target."""
    t = truth(replace(sc, time_saving=0.0))
    ctrl = t["minutes_ctrl"]
    f = (1.0 + target_rel) * ctrl / t["minutes_treat"]          # needed adoption factor
    saving = (1.0 - f) / ((1.0 - t["edit_mean"]) * t["adoption"])
    if not 0.0 <= saving <= 1.0:
        raise ValueError(f"target {target_rel} unreachable with these deflection settings")
    return replace(sc, time_saving=saving)
