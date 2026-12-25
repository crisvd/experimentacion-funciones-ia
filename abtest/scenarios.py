"""Named simulated worlds. The true effect of each is known exactly (see `sim.truth`)."""
from __future__ import annotations

from dataclasses import replace

from .sim import Scenario, with_rel_effect

BASE = Scenario()

# Seeds are partitioned so that tuning and final evaluation can never share a world.
DEV_SEED = 1_000          # pilot, calibration of the decision rule, method validation
HELDOUT_SEED = 900_000    # the final operating-characteristics run, after the rule is frozen


def worlds() -> dict[str, Scenario]:
    return {
        # what the feature is expected to do: about -11% agent minutes per contact
        "effective": BASE,
        # exactly the planned minimum detectable effect (-8%): used to validate the power calculation
        "mde": with_rel_effect(BASE, -0.08),
        # a real but trivial effect (-3%), below the -5% a PM would ship for
        "small": with_rel_effect(replace(BASE, delta_deflect=0.10), -0.03),
        # nothing happens
        "null": replace(BASE, delta_deflect=0.0, time_saving=0.0),
        # saves minutes, but AI-deflected contacts reopen / score badly (guardrails should catch it)
        "harmful": replace(BASE, harm_reopen=0.25, harm_csat=0.15),
    }
