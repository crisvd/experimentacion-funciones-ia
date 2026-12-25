import unittest

from abtest import decision, validation as V
from abtest.scenarios import DEV_SEED, HELDOUT_SEED, worlds


class PlanTests(unittest.TestCase):
    def test_pilot_sees_control_data_only(self):
        p = V.pilot(n=20_000)
        self.assertAlmostEqual(p["deflect"], 0.1045, delta=0.012)        # control deflection
        self.assertAlmostEqual(p["reopen"], 0.08, delta=0.01)            # no treatment harm in the pilot
        self.assertGreater(p["rho"], 0.4)

    def test_plan_takes_the_most_demanding_requirement(self):
        pl = V.plan(V.pilot(n=20_000))
        need = max(pl["n_primary_cuped"], pl["n_guardrail_reopen"], pl["n_guardrail_csat"])
        self.assertGreaterEqual(pl["n_per_arm"], need)
        self.assertLess(pl["n_primary_cuped"], pl["n_primary_raw"])
        self.assertEqual(pl["n_per_arm"] % 100, 0)

    def test_more_guardrail_power_needs_more_users(self):
        pil = V.pilot(n=20_000)
        self.assertGreater(V.plan(pil, 0.95)["n_per_arm"], V.plan(pil, 0.80)["n_per_arm"])

    def test_the_frozen_plan_is_what_the_code_would_derive_today(self):
        fresh = V.build_prereg()
        frozen = decision.load_prereg()
        self.assertEqual(fresh["n_per_arm"], frozen["n_per_arm"])
        self.assertEqual(fresh["primary"], frozen["primary"])
        self.assertEqual(fresh["guardrails"], frozen["guardrails"])


class ValidationTests(unittest.TestCase):
    def test_formulas_give_nominal_error_rates_at_the_planned_n(self):
        v = V.validate(n_sims=400)
        for row in v["rows"]:
            self.assertTrue(0.02 <= row["fpr"] <= 0.09, row)
            self.assertTrue(0.70 <= row["power"] <= 0.90, row)

    def test_cuped_needs_fewer_users_for_the_same_power(self):
        rows = {r["metric"]: r for r in V.validate(n_sims=300)["rows"]}
        self.assertLess(rows["minutes per contact (CUPED)"]["n_per_arm"],
                        rows["minutes per contact (raw)"]["n_per_arm"])


class SeedDisciplineTests(unittest.TestCase):
    def test_dev_and_heldout_seed_ranges_do_not_overlap(self):
        # largest DEV seed used anywhere: calibration/validation sit below 10_000 + a few thousand
        self.assertLess(DEV_SEED + 5_000 + 4 * 10_000 + 1_000, HELDOUT_SEED)

    def test_heldout_seeds_are_recorded_in_the_frozen_plan(self):
        self.assertEqual(decision.load_prereg()["heldout"]["seed_base"], HELDOUT_SEED)

    def test_expected_calls_cover_every_world(self):
        self.assertEqual(set(V.EXPECTED), set(worlds()))
        self.assertEqual(V.EXPECTED["null"], "NOT_SHIP")
        self.assertEqual(V.EXPECTED["harmful"], "NOT_SHIP")
        self.assertEqual(V.EXPECTED["mde"], "SHIP")


class OperatingCharacteristicsTests(unittest.TestCase):
    def test_rates_sum_to_one_and_nothing_ships_without_an_effect(self):
        cfg = decision.load_prereg()
        oc = V.operating_characteristics(cfg, 25, 777_000, names=("null", "harmful"))
        for name, r in oc.items():
            self.assertAlmostEqual(r["ship"] + r["iterate"] + r["stop"], 1.0)
            self.assertEqual(r["ship"], 0.0, name)
            self.assertAlmostEqual(sum(r["reasons"].values()), 1.0)
        self.assertGreater(oc["harmful"]["stop"], 0.8)

    def test_correct_rate_follows_the_written_expectation(self):
        cfg = decision.load_prereg()
        oc = V.operating_characteristics(cfg, 20, 778_000, names=("effective", "null"))
        self.assertAlmostEqual(oc["effective"]["correct_rate"], oc["effective"]["ship"])
        self.assertAlmostEqual(oc["null"]["correct_rate"], 1 - oc["null"]["ship"])


if __name__ == "__main__":
    unittest.main()
