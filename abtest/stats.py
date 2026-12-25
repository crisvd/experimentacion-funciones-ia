"""Statistics used by the experiments. numpy + scipy only; every formula is short on purpose
so it can be read and checked against the simulation that validates it."""
from __future__ import annotations

import math

import numpy as np
from scipy import stats


# ----------------------------------------------------------------------------- estimation
def mean_diff(y1: np.ndarray, y0: np.ndarray, alpha: float = 0.05) -> dict:
    """Welch difference in means (treatment - control)."""
    n1, n0 = len(y1), len(y0)
    v1, v0 = y1.var(ddof=1) / n1, y0.var(ddof=1) / n0
    se = math.sqrt(v1 + v0)
    diff = float(y1.mean() - y0.mean())
    df = (v1 + v0) ** 2 / (v1 ** 2 / (n1 - 1) + v0 ** 2 / (n0 - 1))
    p = float(2 * stats.t.sf(abs(diff / se), df))
    h = float(stats.t.ppf(1 - alpha / 2, df) * se)
    return dict(diff=diff, se=se, p=p, lo=diff - h, hi=diff + h)


def prop_diff(x1: int, n1: int, x0: int, n0: int, alpha: float = 0.05) -> dict:
    """Difference of two proportions: pooled z-test for p, unpooled interval."""
    p1, p0 = x1 / n1, x0 / n0
    pool = (x1 + x0) / (n1 + n0)
    se0 = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n0))
    p = 1.0 if se0 == 0 else float(2 * stats.norm.sf(abs(p1 - p0) / se0))
    se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    h = float(stats.norm.ppf(1 - alpha / 2) * se)
    return dict(diff=p1 - p0, se=se, p=p, lo=p1 - p0 - h, hi=p1 - p0 + h)


def ratio_change(y1: np.ndarray, y0: np.ndarray, alpha: float = 0.05) -> dict:
    """Relative change mean(y1)/mean(y0) - 1 with a delta-method interval."""
    m1, m0 = float(y1.mean()), float(y0.mean())
    s1, s0 = y1.std(ddof=1) / math.sqrt(len(y1)), y0.std(ddof=1) / math.sqrt(len(y0))
    se = math.sqrt(s1 ** 2 / m0 ** 2 + m1 ** 2 * s0 ** 2 / m0 ** 4)
    r = m1 / m0 - 1.0
    h = float(stats.norm.ppf(1 - alpha / 2) * se)
    z = r / se
    return dict(rel=r, se=se, lo=r - h, hi=r + h, p=float(2 * stats.norm.sf(abs(z))))


def cuped_adjust(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float, float]:
    """CUPED: y - theta (x - mean x), theta = cov(y, x) / var(x) over BOTH arms pooled.
    x must be measured before assignment, otherwise the adjustment biases the effect."""
    theta = float(np.cov(y, x)[0, 1] / x.var(ddof=1))
    rho = float(np.corrcoef(y, x)[0, 1])
    return y - theta * (x - x.mean()), theta, rho


# ----------------------------------------------------------------------------- sample size
def _z(p: float) -> float:
    return float(stats.norm.ppf(p))


def n_per_arm_mean(sd: float, delta: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Two-sided, equal arms: n = 2 (sd (z_{1-a/2} + z_power) / delta)^2."""
    return math.ceil(2 * (sd * (_z(1 - alpha / 2) + _z(power)) / delta) ** 2)


def n_per_arm_prop(p0: float, p1: float, alpha: float = 0.05, power: float = 0.8) -> int:
    pbar = (p0 + p1) / 2
    num = (_z(1 - alpha / 2) * math.sqrt(2 * pbar * (1 - pbar))
           + _z(power) * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2
    return math.ceil(num / (p1 - p0) ** 2)


def n_per_arm_noninferiority(p: float, margin: float, alpha: float = 0.05,
                             power: float = 0.8) -> int:
    """Enough units to rule out an increase larger than `margin` when the true change is 0."""
    return math.ceil(2 * p * (1 - p) * (_z(1 - alpha / 2) + _z(power)) ** 2 / margin ** 2)


def power_mean(n: int, sd: float, delta: float, alpha: float = 0.05) -> float:
    z = abs(delta) / (sd * math.sqrt(2 / n))
    za = _z(1 - alpha / 2)
    return float(stats.norm.cdf(z - za) + stats.norm.cdf(-z - za))


# ----------------------------------------------------------------------------- checks
def srm_pvalue(n1: int, n0: int, p_treat: float = 0.5) -> float:
    """Sample-ratio-mismatch chi-square test against the intended allocation."""
    n = n1 + n0
    e1, e0 = n * p_treat, n * (1 - p_treat)
    return float(stats.chi2.sf((n1 - e1) ** 2 / e1 + (n0 - e0) ** 2 / e0, 1))


def holm(pvals: np.ndarray, alpha: float = 0.05) -> np.ndarray:
    """Holm step-down: returns a boolean array of rejected hypotheses (controls FWER)."""
    p = np.asarray(pvals)
    order = np.argsort(p)
    m = len(p)
    rej = np.zeros(m, bool)
    for rank, i in enumerate(order):
        if p[i] <= alpha / (m - rank):
            rej[i] = True
        else:
            break
    return rej


def benjamini_hochberg(pvals: np.ndarray, alpha: float = 0.05) -> np.ndarray:
    """BH step-up: returns rejected hypotheses (controls the false discovery rate)."""
    p = np.asarray(pvals)
    m = len(p)
    order = np.argsort(p)
    passed = p[order] <= alpha * (np.arange(1, m + 1) / m)
    rej = np.zeros(m, bool)
    if passed.any():
        rej[order[: np.max(np.nonzero(passed)[0]) + 1]] = True
    return rej


# ----------------------------------------------------------------------------- sequential
def msprt_lambda(dbar: np.ndarray, var_dbar: np.ndarray, tau2: float) -> np.ndarray:
    """Mixture-SPRT likelihood ratio for a normal mean difference (prior N(0, tau2)).
    Rejecting when lambda >= 1/alpha keeps the false-positive rate <= alpha at EVERY look,
    however many looks are taken."""
    return np.sqrt(var_dbar / (var_dbar + tau2)) * np.exp(
        tau2 * dbar ** 2 / (2 * var_dbar * (var_dbar + tau2)))


# ----------------------------------------------------------------------------- clustering
def _cluster_means(y: np.ndarray, cluster: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    k = int(cluster.max()) + 1
    sizes = np.bincount(cluster, minlength=k)
    keep = sizes > 0
    return (np.bincount(cluster, weights=y, minlength=k)[keep] / sizes[keep], sizes[keep])


def cluster_mean_test(y: np.ndarray, arm: np.ndarray, cluster: np.ndarray) -> dict:
    """Analyse at the level of the randomisation unit: Welch t-test on cluster means."""
    means, _ = _cluster_means(y, cluster)
    carm = _cluster_means(arm.astype(float), cluster)[0] > 0.5
    return mean_diff(means[carm], means[~carm])


def icc_oneway(y: np.ndarray, cluster: np.ndarray) -> float:
    """One-way ANOVA estimate of the intraclass correlation (average cluster size)."""
    means, sizes = _cluster_means(y, cluster)
    k, n = len(means), len(y)
    m = n / k
    grand = y.mean()
    msb = np.sum(sizes * (means - grand) ** 2) / (k - 1)
    msw = (np.sum((y - means[np.searchsorted(np.unique(cluster), cluster)]) ** 2)) / (n - k)
    return float(max(0.0, (msb - msw) / (msb + (m - 1) * msw)))
