"""The pre-registered analysis and the ship / iterate / stop rule.

The thresholds live in `config/prereg.json` and are fixed BEFORE any experiment runs.
`config/prereg.lock` stores the file's hash; `load_prereg` refuses to continue when they
differ, so changing a threshold after seeing data requires a visible, deliberate edit of
both files (which shows up in the git history).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import stats

ROOT = Path(__file__).resolve().parent.parent
PREREG = ROOT / "config" / "prereg.json"
LOCK = ROOT / "config" / "prereg.lock"


class PreregError(RuntimeError):
    pass


def prereg_hash(path: Path = PREREG) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prereg(path: Path = PREREG, lock: Path = LOCK) -> dict:
    if not lock.exists():
        raise PreregError("config/prereg.lock is missing: run `python -m abtest freeze` first")
    if prereg_hash(path) != lock.read_text(encoding="utf-8").strip():
        raise PreregError("config/prereg.json does not match config/prereg.lock: the "
                          "thresholds changed after they were frozen. Refusing to decide.")
    return json.loads(path.read_text(encoding="utf-8"))


def analyze(d: dict[str, np.ndarray], prereg: dict, enforce_size: bool = True) -> dict:
    """Run the pre-registered analysis on one finished experiment and return the decision.

    * Refuses to decide before the planned sample size is reached (no peeking).
    * Invalid assignment (sample ratio mismatch) -> ITERATE, never a result; this alarm is
      raised even before the planned size, because it is a data-quality check.
    * Harm confirmed on a guardrail -> STOP.
    * Primary metric: relative change in agent minutes per contact (CUPED-adjusted).
        SHIP    upper CI bound < `ship_upper_max` and point estimate <= practical threshold
        STOP    even the most optimistic end of the CI misses the practical threshold (futile)
        ITERATE otherwise (inconclusive)
    * A SHIP is downgraded to ITERATE when a guardrail's harm cannot be ruled out.
    """
    arm = d["arm"] == 1
    n1, n0 = int(arm.sum()), int((~arm).sum())
    out: dict = dict(n_treat=n1, n_control=n0)
    srm_p = stats.srm_pvalue(n1, n0, prereg["p_treat"])
    out["srm_p"] = srm_p
    # A broken assignment is reported at any time (it is a data-quality alarm, not a result);
    # everything else waits for the planned size.
    if srm_p >= prereg["srm_alpha"] and enforce_size and len(arm) < 2 * prereg["n_per_arm"]:
        raise PreregError(f"{len(arm)} units < planned {2 * prereg['n_per_arm']}: the experiment "
                          "is not finished, no decision is allowed (peeking)")
    cfg = prereg["primary"]
    y = d["minutes"]
    if cfg["cuped"]:
        y, theta, rho = stats.cuped_adjust(y, d["x_pre"])
        out.update(cuped_theta=theta, cuped_rho=rho)
    prim = stats.ratio_change(y[arm], y[~arm], alpha=cfg["alpha"])
    out["primary"] = prim
    out["deflection"] = stats.prop_diff(int(d["deflected"][arm].sum()), n1,
                                        int(d["deflected"][~arm].sum()), n0)

    guards = {}
    for name, g in prereg["guardrails"].items():
        r = stats.prop_diff(int(d[name][arm].sum()), n1, int(d[name][~arm].sum()), n0)
        r["margin"] = g["margin"]
        r["harm_confirmed"] = r["lo"] > g["margin"]
        r["harm_not_ruled_out"] = r["hi"] > g["margin"]
        guards[name] = r
    out["guardrails"] = guards

    if srm_p < prereg["srm_alpha"]:
        return {**out, "decision": "ITERATE", "reason": "INVALID_SRM"}
    if any(g["harm_confirmed"] for g in guards.values()):
        return {**out, "decision": "STOP", "reason": "GUARDRAIL_HARM"}
    if prim["hi"] < cfg["ship_upper_max"] and prim["rel"] <= cfg["practical_rel"]:
        if any(g["harm_not_ruled_out"] for g in guards.values()):
            return {**out, "decision": "ITERATE", "reason": "GUARDRAIL_NOT_RULED_OUT"}
        return {**out, "decision": "SHIP", "reason": "EFFECT_CONFIRMED"}
    if prim["lo"] > cfg["practical_rel"]:
        return {**out, "decision": "STOP", "reason": "FUTILE"}
    return {**out, "decision": "ITERATE", "reason": "INCONCLUSIVE"}
