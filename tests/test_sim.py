import unittest
from dataclasses import replace

import numpy as np

from abtest.scenarios import BASE, worlds
from abtest.sim import SEG_DEFL, SEG_W, simulate, truth, with_rel_effect


def _rel(d):
    a = d["arm"] == 1
    return d["minutes"][a].mean() / d["minutes"][~a].mean() - 1


class SimulatorTests(unittest.TestCase):
    def test_same_seed_same_data(self):
        a, b = simulate(BASE, 2000, 5), simulate(BASE, 2000, 5)
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])

    def test_different_seed_different_data(self):
        self.assertFalse(np.array_equal(simulate(BASE, 2000, 5)["minutes"], simulate(BASE, 2000, 6)["minutes"]))

    def test_units_are_in_arrival_order(self):
        self.assertTrue(np.all(np.diff(simulate(BASE, 3000, 1)["day"]) >= 0))

    def test_truth_matches_a_huge_simulation(self):
        sc = replace(BASE, n_agents=4000)      # many agents: the draw of 40 agents is itself a noise source
        t = truth(sc)
        d = simulate(sc, 1_500_000, 11)
        a = d["arm"] == 1
        self.assertAlmostEqual(_rel(d), t["rel_change"], delta=0.012)
        self.assertAlmostEqual(d["deflected"][a].mean() - d["deflected"][~a].mean(), t["deflect_diff"], delta=0.003)
        self.assertAlmostEqual(d["minutes"][~a].mean(), t["minutes_ctrl"], delta=0.12)

    def test_truth_of_guardrail_harm(self):
        sc = worlds()["harmful"]
        t = truth(sc)
        d = simulate(sc, 1_500_000, 12)
        a = d["arm"] == 1
        self.assertAlmostEqual(d["reopen"][a].mean() - d["reopen"][~a].mean(), t["reopen_diff"], delta=0.004)
        self.assertAlmostEqual(d["csat_low"][a].mean() - d["csat_low"][~a].mean(), t["csat_diff"], delta=0.004)
        self.assertGreater(t["reopen_diff"], 0.03)

    def test_null_world_has_zero_truth(self):
        t = truth(worlds()["null"])
        self.assertEqual(t["rel_change"], 0.0)
        self.assertAlmostEqual(t["deflect_diff"], 0.0, places=12)
        d = simulate(worlds()["null"], 600_000, 13)
        self.assertAlmostEqual(_rel(d), 0.0, delta=0.012)

    def test_with_rel_effect_hits_the_target_exactly(self):
        for target in (-0.03, -0.08, -0.15):
            self.assertAlmostEqual(truth(with_rel_effect(BASE, target))["rel_change"], target, places=9)

    def test_with_rel_effect_rejects_unreachable_targets(self):
        with self.assertRaises(ValueError):
            with_rel_effect(BASE, +0.05)
        with self.assertRaises(ValueError):
            with_rel_effect(replace(BASE, delta_deflect=1.5), -0.01)   # deflection alone already beats it

    def test_control_arm_never_gets_the_assistant(self):
        d = simulate(BASE, 20_000, 3)
        c = d["arm"] == 0
        self.assertFalse(d["adopted"][c].any())
        self.assertEqual(d["edit"][c].sum(), 0.0)

    def test_deflected_contacts_cost_no_agent_minutes(self):
        d = simulate(BASE, 20_000, 3)
        self.assertTrue(np.all(d["minutes"][d["deflected"]] == 0))
        self.assertTrue(np.all(d["minutes"][~d["deflected"]] > 0))

    def test_adoption_only_among_treated_not_deflected(self):
        d = simulate(BASE, 20_000, 4)
        self.assertFalse((d["adopted"] & d["deflected"]).any())
        self.assertFalse((d["adopted"] & (d["arm"] == 0)).any())

    def test_pre_period_metric_is_unaffected_by_treatment(self):
        d = simulate(worlds()["effective"], 400_000, 21)
        a = d["arm"] == 1
        self.assertAlmostEqual(d["x_pre"][a].mean() / d["x_pre"][~a].mean(), 1.0, delta=0.02)

    def test_pre_period_metric_predicts_the_outcome(self):
        d = simulate(BASE, 100_000, 22)
        self.assertGreater(np.corrcoef(d["x_pre"], d["minutes"])[0, 1], 0.45)

    def test_customer_randomisation_is_balanced_by_segment(self):
        d = simulate(BASE, 200_000, 23)
        for s in range(3):
            share = d["arm"][d["seg"] == s].mean()
            self.assertAlmostEqual(share, 0.5, delta=0.01)

    def test_segment_mix(self):
        d = simulate(BASE, 200_000, 24)
        np.testing.assert_allclose(np.bincount(d["seg"]) / len(d["seg"]), SEG_W, atol=0.01)

    def test_agent_assignment_is_constant_within_agent(self):
        d = simulate(replace(BASE, assign="agent"), 20_000, 25)
        for ag in np.unique(d["agent"]):
            self.assertEqual(len(np.unique(d["arm"][d["agent"] == ag])), 1)
        self.assertEqual(len({int(a) for a in np.unique(d["agent"][d["arm"] == 1])}), 20)

    def test_optin_is_constant_within_agent_and_picks_fast_agents(self):
        d = simulate(replace(worlds()["null"], assign="optin", n_agents=400), 200_000, 26)
        for ag in range(0, 400, 40):
            self.assertLessEqual(len(np.unique(d["arm"][d["agent"] == ag])), 1)
        self.assertLess(d["minutes"][d["arm"] == 1].mean(), d["minutes"][d["arm"] == 0].mean())

    def test_nonrandom_exposure_by_segment(self):
        d = simulate(replace(BASE, treat_prob_by_seg=(0.1, 0.9, 0.5)), 200_000, 27)
        got = [d["arm"][d["seg"] == s].mean() for s in range(3)]
        np.testing.assert_allclose(got, (0.1, 0.9, 0.5), atol=0.01)

    def test_novelty_raises_early_adoption_only(self):
        d = simulate(replace(BASE, novelty_boost=0.4, run_days=28.0), 400_000, 28)
        elig = (d["arm"] == 1) & ~d["deflected"]
        early = d["adopted"][elig & (d["day"] < 3)].mean()
        late = d["adopted"][elig & (d["day"] > 21)].mean()
        self.assertGreater(early, late + 0.15)

    def test_unknown_assignment_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            simulate(replace(BASE, assign="magic"), 10, 1)

    def test_control_deflection_matches_the_segment_rates(self):
        d = simulate(BASE, 500_000, 29)
        for s in range(3):
            m = (d["arm"] == 0) & (d["seg"] == s)
            self.assertAlmostEqual(d["deflected"][m].mean(), SEG_DEFL[s], delta=0.006)


if __name__ == "__main__":
    unittest.main()
