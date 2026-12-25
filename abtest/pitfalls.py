"""The classic experimentation mistakes, each one MEASURED on the simulator, plus the fix.

Every function returns a plain dict of numbers. Because the true effect of every world is
known, "damage" is not a story: it is estimate - truth, or false-positive rate - 5%.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy.stats import norm

from . import stats
from .scenarios import BASE, worlds
from .sim import simulate, truth, with_rel_effect

ALPHA = 0.05


def _arm(d):
    return d["arm"] == 1


def _welch_p(d, key="minutes") -> float:
    a = _arm(d)
    return stats.mean_diff(d[key][a].astype(float), d[key][~a].astype(float))["p"]


# ----------------------------------------------------------------------------- 1. peeking
def peeking(n_sims: int = 1500, total_n: int = 6000, n_looks: int = 10, seed: int = 10_000,
            tau_abs: float = 0.66) -> dict:
    """Checking the dashboard `n_looks` times and stopping at the first p < 0.05, against a
    single pre-planned look, against a mixture sequential test (mSPRT) built for repeated looks.
    `tau_abs` is the prior scale of the mSPRT: the planned effect in minutes (8% of ~8.4)."""
    w = worlds()
    idx = (np.arange(1, n_looks + 1) * total_n) // n_looks - 1
    out = {}
    for label, sc in (("null", w["null"]), ("alternative", w["mde"])):
        fixed = peek = seq = 0
        stop_frac = []
        for i in range(n_sims):
            d = simulate(sc, total_n, seed + i + (0 if label == "null" else 500_000))
            a, y = _arm(d).astype(float), d["minutes"]
            c1, c0 = np.cumsum(a), np.cumsum(1 - a)
            s1, s0 = np.cumsum(y * a), np.cumsum(y * (1 - a))
            q1, q0 = np.cumsum(y * y * a), np.cumsum(y * y * (1 - a))
            n1, n0 = c1[idx], c0[idx]
            m1, m0 = s1[idx] / n1, s0[idx] / n0
            v1 = (q1[idx] / n1 - m1 ** 2) * n1 / (n1 - 1) / n1
            v0 = (q0[idx] / n0 - m0 ** 2) * n0 / (n0 - 1) / n0
            var = v1 + v0
            z = (m1 - m0) / np.sqrt(var)
            p = 2 * norm.sf(np.abs(z))
            fixed += p[-1] < ALPHA
            peek += (p < ALPHA).any()
            lam = stats.msprt_lambda(m1 - m0, var, tau_abs ** 2)
            hit = lam >= 1 / ALPHA
            seq += hit.any()
            if hit.any():
                stop_frac.append((np.argmax(hit) + 1) / n_looks)
        out[label] = dict(fixed=fixed / n_sims, peeking=peek / n_sims, msprt=seq / n_sims,
                          msprt_mean_stop_fraction=float(np.mean(stop_frac)) if stop_frac else 1.0)
    return dict(n_sims=n_sims, total_n=total_n, n_looks=n_looks, tau_abs=tau_abs, **out)


# ----------------------------------------------------------------------------- 2. SRM
def srm(n_sims_false_alarm: int = 20_000, n_sims_bug: int = 300, n: int = 11_000,
        threshold_min: float = 15.0, loss_prob: float = 0.5, seed: int = 20_000,
        alpha: float = 0.001) -> dict:
    """(a) how often the SRM alarm fires with a correct randomiser; (b) a logging bug that
    silently drops treated contacts with a long handle time: the arms stay balanced to the
    eye, the effect estimate becomes optimistic, and the SRM test is the only thing that sees it."""
    rng = np.random.default_rng(seed)
    pvals = [stats.srm_pvalue(int(k), n - int(k)) for k in rng.binomial(n, 0.5, n_sims_false_alarm)]
    false_alarm = float(np.mean(np.array(pvals) < alpha))

    null = worlds()["null"]
    srm_hit = fake_win = 0
    share, est = [], []
    for i in range(n_sims_bug):
        d = simulate(null, n, seed + 1 + i)
        a = _arm(d)
        lost = a & (d["minutes"] > threshold_min) & (rng.random(n) < loss_prob)
        keep = ~lost
        d = {k: v[keep] for k, v in d.items()}
        a = _arm(d)
        n1, n0 = int(a.sum()), int((~a).sum())
        share.append(n1 / (n1 + n0))
        p_srm = stats.srm_pvalue(n1, n0)
        srm_hit += p_srm < alpha
        r = stats.ratio_change(d["minutes"][a], d["minutes"][~a])
        est.append(r["rel"])
        fake_win += (r["hi"] < 0)
    return dict(alpha=alpha, false_alarm_rate=false_alarm, n_sims_bug=n_sims_bug,
                lost_rule=f"treated contacts with > {threshold_min:g} min lost with p={loss_prob}",
                treated_share_mean=float(np.mean(share)),
                srm_detects_bug=srm_hit / n_sims_bug,
                bug_mean_rel_estimate=float(np.mean(est)), true_rel=0.0,
                bug_false_win_rate=fake_win / n_sims_bug)


# ----------------------------------------------------------------------------- 3. novelty
def novelty(n_sims: int = 120, n: int = 48_000, seed: int = 30_000) -> dict:
    """Agents over-use a new suggestion in the first days (adoption boost that decays), so a
    one-week test overstates the long-run effect."""
    sc = replace(with_rel_effect(replace(BASE, delta_deflect=0.10, adopt=0.30), -0.03),
                 novelty_boost=0.70, novelty_tau=4.0, run_days=28.0)
    t = truth(sc)["rel_change"]
    weeks = np.zeros((n_sims, 4))
    for i in range(n_sims):
        d = simulate(sc, n, seed + i)
        for wk in range(4):
            m = (d["day"] >= 7 * wk) & (d["day"] < 7 * (wk + 1))
            a = d["arm"][m] == 1
            weeks[i, wk] = stats.ratio_change(d["minutes"][m][a], d["minutes"][m][~a])["rel"]
    mean_w = weeks.mean(axis=0)
    ship_w1 = float(np.mean(weeks[:, 0] <= -0.05))
    return dict(n_sims=n_sims, true_long_run_rel=t, weekly_mean_rel=[float(v) for v in mean_w],
                week1_overstatement=float(mean_w[0] / t), last_week_overstatement=float(mean_w[3] / t),
                share_week1_reaches_threshold=ship_w1,
                share_last_week_reaches_threshold=float(np.mean(weeks[:, 3] <= -0.05)))


# ----------------------------------------------------------------------------- 4. Simpson
def simpson(n_sims: int = 200, n: int = 30_000, seed: int = 40_000) -> dict:
    """Exposure is not random: the assistant is switched on mostly for technical contacts
    (which deflect rarely). Pooled, treated looks worse than control although the effect is
    positive inside every segment."""
    conf = replace(BASE, treat_prob_by_seg=(0.1, 0.9, 0.5))
    t = truth(conf)
    pooled, strat, rand_pooled = [], [], []
    seg_est = np.zeros((n_sims, 3))
    for i in range(n_sims):
        for label, sc in (("conf", conf), ("rand", BASE)):
            d = simulate(sc, n, seed + i)
            a = _arm(d)
            defl = d["deflected"].astype(float)
            diff = defl[a].mean() - defl[~a].mean()
            if label == "rand":
                rand_pooled.append(diff)
                continue
            pooled.append(diff)
            per = np.array([defl[a & (d["seg"] == s)].mean() - defl[~a & (d["seg"] == s)].mean()
                            for s in range(3)])
            share = np.bincount(d["seg"], minlength=3) / n
            strat.append(float(per @ share))
            seg_est[i] = per
    pooled = np.array(pooled)
    return dict(n_sims=n_sims, true_diff=t["deflect_diff"], true_by_segment=list(t["deflect_diff_by_seg"]),
                pooled_mean=float(pooled.mean()), pooled_sign_reversed=float(np.mean(pooled < 0)),
                within_segment_mean=[float(v) for v in seg_est.mean(axis=0)],
                stratified_mean=float(np.mean(strat)), randomised_mean=float(np.mean(rand_pooled)))


# ----------------------------------------------------------------------------- 5. self-selection
def selection_bias(n_sims: int = 300, n: int = 20_000, seed: int = 50_000) -> dict:
    """Agents choose whether to use the assistant; faster agents opt in. Comparing users with
    non-users 'finds' an effect even when the true effect is zero."""
    w = worlds()
    out = {}
    for label, base in (("null", w["null"]), ("mde", w["mde"])):
        naive, rand = [], []
        sig = skipped = 0
        for i in range(n_sims):
            d = simulate(replace(base, assign="optin"), n, seed + i)
            a = _arm(d)
            if a.all() or (~a).all():
                skipped += 1
                continue
            r = stats.ratio_change(d["minutes"][a], d["minutes"][~a])
            naive.append(r["rel"])
            sig += r["hi"] < 0
            e = simulate(base, n, seed + 100_000 + i)
            ea = _arm(e)
            rand.append(stats.ratio_change(e["minutes"][ea], e["minutes"][~ea])["rel"])
        out[label] = dict(true_rel=truth(base)["rel_change"], naive_mean_rel=float(np.mean(naive)),
                          randomised_mean_rel=float(np.mean(rand)),
                          naive_significant_improvement=sig / max(1, len(naive)), skipped=skipped)
    return dict(n_sims=n_sims, **out)


# ----------------------------------------------------------------------------- 6. many tests
def multiple_comparisons(n_sims: int = 800, n: int = 4_000, seed: int = 60_000) -> dict:
    """One primary metric, three others and three segments each: 16 tests on a world where
    nothing happened."""
    null = worlds()["null"]
    any_naive = any_holm = any_bh = 0
    false_naive = []
    m = 0
    for i in range(n_sims):
        d = simulate(null, n, seed + i)
        a = _arm(d)
        p = [_welch_p(d)]
        for key in ("deflected", "reopen", "csat_low"):
            x = d[key]
            p.append(stats.prop_diff(int(x[a].sum()), int(a.sum()), int(x[~a].sum()), int((~a).sum()))["p"])
        for s in range(3):
            ms = d["seg"] == s
            sub = {k: v[ms] for k, v in d.items()}
            p.append(_welch_p(sub))
            for key in ("deflected", "reopen", "csat_low"):
                x, asub = sub[key], _arm(sub)
                p.append(stats.prop_diff(int(x[asub].sum()), int(asub.sum()),
                                         int(x[~asub].sum()), int((~asub).sum()))["p"])
        p = np.array(p)
        m = len(p)
        any_naive += (p < ALPHA).any()
        any_holm += stats.holm(p, ALPHA).any()
        any_bh += stats.benjamini_hochberg(p, ALPHA).any()
        false_naive.append(int((p < ALPHA).sum()))
    return dict(n_sims=n_sims, n_tests=m, fwer_naive=any_naive / n_sims,
                fwer_holm=any_holm / n_sims, fwer_bh=any_bh / n_sims,
                mean_false_discoveries_naive=float(np.mean(false_naive)),
                independent_formula=1 - (1 - ALPHA) ** m)


# ----------------------------------------------------------------------------- 7. clustering
def clustering(n_sims: int = 800, n: int = 8_000, seed: int = 70_000) -> dict:
    """The feature is rolled out per agent (half the agents get it). Contacts handled by the
    same agent are not independent, so a test that treats contacts as independent is far too
    confident; the test on agent means is correct (and far less powerful)."""
    w = worlds()
    out = {}
    iccs = []
    for label, base in (("null", w["null"]), ("effective", w["effective"])):
        sc = replace(base, assign="agent")
        naive = clus = 0
        for i in range(n_sims):
            d = simulate(sc, n, seed + i + (0 if label == "null" else 300_000))
            a = _arm(d)
            naive += _welch_p(d) < ALPHA
            clus += stats.cluster_mean_test(d["minutes"], d["arm"], d["agent"])["p"] < ALPHA
            if label == "null" and i < 100:
                iccs.append(stats.icc_oneway(d["minutes"], d["agent"].astype(np.int64)))
        out[label] = dict(naive_reject=naive / n_sims, cluster_reject=clus / n_sims)
    icc = float(np.mean(iccs))
    m = n / BASE.n_agents
    return dict(n_sims=n_sims, n=n, n_agents=BASE.n_agents, icc=icc,
                design_effect=1 + (m - 1) * icc, effective_n=n / (1 + (m - 1) * icc), **out)


# ----------------------------------------------------------------------------- 8. CUPED
def cuped(n_sims: int = 400, n: int = 4_000, seed: int = 80_000) -> dict:
    """Variance reduction from adjusting for the customer's own pre-period minutes."""
    sc = worlds()["effective"]
    raw, adj, rhos = [], [], []
    for i in range(n_sims):
        d = simulate(sc, n, seed + i)
        a = _arm(d)
        y, _, rho = stats.cuped_adjust(d["minutes"], d["x_pre"])
        raw.append(stats.mean_diff(d["minutes"][a], d["minutes"][~a])["diff"])
        adj.append(stats.mean_diff(y[a], y[~a])["diff"])
        rhos.append(rho)
    raw, adj = np.array(raw), np.array(adj)
    rho = float(np.mean(rhos))
    return dict(n_sims=n_sims, n=n, true_diff=truth(sc)["minutes_diff"],
                raw_mean=float(raw.mean()), adj_mean=float(adj.mean()),
                raw_sd=float(raw.std(ddof=1)), adj_sd=float(adj.std(ddof=1)),
                variance_reduction=float(1 - adj.var(ddof=1) / raw.var(ddof=1)),
                predicted_by_rho2=rho ** 2, rho=rho)


# ----------------------------------------------------------------------------- 9. post-treatment
def post_treatment(n: int = 200_000, seed: int = 90_000) -> dict:
    """'Average handling time per ticket' conditions on the contact NOT having been deflected,
    which the treatment itself changes. A feature that removes easy tickets makes the
    remaining ones look slower."""
    sc = replace(BASE, delta_deflect=1.5, time_saving=0.02)
    t = truth(sc)
    d = simulate(sc, n, seed)
    a = _arm(d)
    h = ~d["deflected"]
    per_contact = d["minutes"][a].mean() / d["minutes"][~a].mean() - 1
    per_handled = d["minutes"][a & h].mean() / d["minutes"][~a & h].mean() - 1
    return dict(n=n, true_per_contact_rel=t["rel_change"],
                true_per_handled_rel=t["minutes_per_handled_treat"] / t["minutes_per_handled_ctrl"] - 1,
                est_per_contact_rel=float(per_contact), est_per_handled_rel=float(per_handled))


def run_all() -> dict:
    return dict(peeking=peeking(), srm=srm(), novelty=novelty(), simpson=simpson(),
                selection_bias=selection_bias(), multiple_comparisons=multiple_comparisons(),
                clustering=clustering(), cuped=cuped(), post_treatment=post_treatment())
