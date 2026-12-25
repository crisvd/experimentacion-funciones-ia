import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from abtest import decision
from abtest.scenarios import worlds
from abtest.sim import simulate

CFG = decision.load_prereg()
N = 2 * CFG["n_per_arm"]


def run(world, seed, **kw):
    d = simulate(worlds()[world], N, seed)
    return decision.analyze(d, CFG, **kw), d


class FrozenPlanTests(unittest.TestCase):
    def test_committed_plan_matches_its_lock(self):
        self.assertEqual(decision.prereg_hash(), decision.LOCK.read_text().strip())

    def test_changing_a_threshold_after_freezing_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            p, lk = Path(t) / "prereg.json", Path(t) / "prereg.lock"
            shutil.copy(decision.PREREG, p)
            shutil.copy(decision.LOCK, lk)
            decision.load_prereg(p, lk)                                   # untouched: fine
            cfg = json.loads(p.read_text())
            cfg["primary"]["practical_rel"] = -0.01                       # moving the goalposts
            p.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
            with self.assertRaises(decision.PreregError):
                decision.load_prereg(p, lk)

    def test_missing_lock_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(decision.PreregError):
                decision.load_prereg(decision.PREREG, Path(t) / "none.lock")

    def test_hash_ignores_windows_line_endings(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "p.json"
            p.write_bytes(decision.PREREG.read_text().replace("\n", "\r\n").encode())
            self.assertEqual(decision.prereg_hash(p), decision.prereg_hash())

    def test_plan_is_sane(self):
        self.assertEqual(CFG["primary"]["practical_rel"], -0.05)
        self.assertLessEqual(CFG["primary"]["mde_rel"], CFG["primary"]["practical_rel"])
        self.assertGreater(CFG["n_per_arm"], 1000)
        self.assertEqual(CFG["srm_alpha"], 0.001)


class DecisionTests(unittest.TestCase):
    def test_refuses_to_decide_before_the_planned_size(self):
        d = simulate(worlds()["effective"], N // 2, 1)
        with self.assertRaises(decision.PreregError):
            decision.analyze(d, CFG)

    def test_size_check_can_be_disabled_for_diagnostics_only(self):
        d = simulate(worlds()["effective"], N // 2, 1)
        self.assertIn(decision.analyze(d, CFG, enforce_size=False)["decision"], {"SHIP", "ITERATE", "STOP"})

    def test_a_real_effect_ships(self):
        decisions = [run("effective", 700 + i)[0]["decision"] for i in range(12)]
        self.assertGreaterEqual(decisions.count("SHIP"), 9)
        self.assertNotIn("STOP", decisions)

    def test_no_effect_never_ships(self):
        decisions = [run("null", 800 + i)[0]["decision"] for i in range(20)]
        self.assertNotIn("SHIP", decisions)
        self.assertGreaterEqual(decisions.count("STOP"), 15)

    def test_guardrail_harm_stops_the_launch_even_though_minutes_improve(self):
        res, _ = run("harmful", 900)
        self.assertLess(res["primary"]["rel"], -0.05)                    # the headline metric looks great
        self.assertEqual((res["decision"], res["reason"]), ("STOP", "GUARDRAIL_HARM"))

    def test_broken_assignment_is_never_a_result(self):
        _, d = run("effective", 901)
        a = d["arm"] == 1
        drop = a & (np.random.default_rng(0).random(len(a)) < 0.12)       # 12% of treated rows lost
        res = decision.analyze({k: v[~drop] for k, v in d.items()}, CFG)
        self.assertEqual((res["decision"], res["reason"]), ("ITERATE", "INVALID_SRM"))

    def test_srm_check_comes_before_everything_else(self):
        _, d = run("harmful", 902)
        a = d["arm"] == 1
        drop = a & (np.random.default_rng(1).random(len(a)) < 0.15)
        self.assertEqual(decision.analyze({k: v[~drop] for k, v in d.items()}, CFG)["reason"], "INVALID_SRM")

    def test_small_effect_is_not_called_a_win_in_most_runs(self):
        decisions = [run("small", 1000 + i)[0]["decision"] for i in range(20)]
        self.assertLessEqual(decisions.count("SHIP"), 4)

    def test_every_decision_has_a_reason(self):
        for i in range(6):
            res, _ = run("small", 1100 + i)
            self.assertIn(res["reason"], {"EFFECT_CONFIRMED", "FUTILE", "INCONCLUSIVE",
                                          "GUARDRAIL_HARM", "GUARDRAIL_NOT_RULED_OUT", "INVALID_SRM"})

    def test_analysis_is_deterministic(self):
        self.assertEqual(run("effective", 5)[0], run("effective", 5)[0])

    def test_ship_downgrades_when_a_guardrail_cannot_be_ruled_out(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["guardrails"]["reopen"]["margin"] = 0.0           # "no increase at all" cannot be proven
        cfg["guardrails"]["csat_low"]["margin"] = 0.0
        reasons = [decision.analyze(simulate(worlds()["effective"], N, 40 + i), cfg)["reason"] for i in range(10)]
        self.assertGreaterEqual(reasons.count("GUARDRAIL_NOT_RULED_OUT"), 6)
        self.assertLessEqual(reasons.count("EFFECT_CONFIRMED"), 1)

    def test_an_early_srm_alarm_is_allowed_before_the_planned_size(self):
        d = simulate(worlds()["effective"], N // 3, 4)
        a = d["arm"] == 1
        drop = a & (np.random.default_rng(2).random(len(a)) < 0.2)
        res = decision.analyze({k: v[~drop] for k, v in d.items()}, CFG)
        self.assertEqual(res["reason"], "INVALID_SRM")

    def test_cuped_narrows_the_interval(self):
        _, d = run("effective", 7)
        off = json.loads(json.dumps(CFG))
        off["primary"]["cuped"] = False
        a = decision.analyze(d, CFG)["primary"]
        b = decision.analyze(d, off)["primary"]
        self.assertLess(a["hi"] - a["lo"], b["hi"] - b["lo"])


if __name__ == "__main__":
    unittest.main()
