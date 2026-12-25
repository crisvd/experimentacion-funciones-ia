"""Each mistake must actually do damage on the simulator, and each fix must actually fix it.
Reduced simulation counts keep the suite fast; the bounds are wide enough for that noise."""
import unittest

from abtest import pitfalls as P


class PitfallTests(unittest.TestCase):
    def test_peeking_inflates_false_positives_and_msprt_does_not(self):
        r = P.peeking(n_sims=400)
        self.assertLess(r["null"]["fixed"], 0.08)
        self.assertGreater(r["null"]["peeking"], 0.12)
        self.assertGreater(r["null"]["peeking"], 2 * r["null"]["fixed"])
        self.assertLess(r["null"]["msprt"], 0.05)
        self.assertGreater(r["alternative"]["fixed"], 0.7)

    def test_msprt_can_stop_early_under_a_real_effect(self):
        r = P.peeking(n_sims=300)
        self.assertLess(r["alternative"]["msprt_mean_stop_fraction"], 0.9)

    def test_srm_alarm_is_quiet_with_a_correct_randomiser(self):
        r = P.srm(n_sims_false_alarm=20_000, n_sims_bug=40)
        self.assertLess(r["false_alarm_rate"], 0.003)

    def test_logging_bug_fakes_a_win_and_srm_sees_it(self):
        r = P.srm(n_sims_false_alarm=100, n_sims_bug=80)
        self.assertLess(r["treated_share_mean"], 0.49)
        self.assertLess(r["bug_mean_rel_estimate"], -0.08)      # true effect is 0
        self.assertGreater(r["bug_false_win_rate"], 0.8)
        self.assertGreater(r["srm_detects_bug"], 0.3)

    def test_novelty_overstates_week_one_and_fades(self):
        r = P.novelty(n_sims=30)
        w = r["weekly_mean_rel"]
        self.assertLess(w[0], w[3])                                # most negative first
        self.assertGreater(r["week1_overstatement"], 1.3)
        self.assertAlmostEqual(r["last_week_overstatement"], 1.0, delta=0.25)

    def test_simpson_pooled_sign_is_wrong_and_stratifying_repairs_it(self):
        r = P.simpson(n_sims=20, n=20_000)
        self.assertLess(r["pooled_mean"], 0)
        self.assertGreater(r["true_diff"], 0)
        self.assertGreater(r["pooled_sign_reversed"], 0.9)
        self.assertAlmostEqual(r["stratified_mean"], r["true_diff"], delta=0.006)
        self.assertAlmostEqual(r["randomised_mean"], r["true_diff"], delta=0.006)
        self.assertTrue(all(x > 0 for x in r["within_segment_mean"]))

    def test_self_selection_invents_an_effect(self):
        r = P.selection_bias(n_sims=30, n=10_000)
        self.assertLess(r["null"]["naive_mean_rel"], -0.15)
        self.assertAlmostEqual(r["null"]["randomised_mean_rel"], 0.0, delta=0.03)
        self.assertGreater(r["null"]["naive_significant_improvement"], 0.9)
        self.assertLess(r["mde"]["naive_mean_rel"], -0.2)

    def test_many_tests_find_false_discoveries_unless_corrected(self):
        r = P.multiple_comparisons(n_sims=250, n=3000)
        self.assertEqual(r["n_tests"], 16)
        self.assertGreater(r["fwer_naive"], 0.3)
        self.assertLess(r["fwer_holm"], 0.09)
        self.assertLess(r["fwer_bh"], 0.09)

    def test_clustering_breaks_the_naive_test_not_the_cluster_test(self):
        r = P.clustering(n_sims=150, n=6000)
        self.assertGreater(r["null"]["naive_reject"], 0.3)
        self.assertLess(r["null"]["cluster_reject"], 0.1)
        self.assertGreater(r["design_effect"], 5)
        self.assertLess(r["effective_n"], r["n"] / 4)
        self.assertLess(r["effective"]["cluster_reject"], r["effective"]["naive_reject"])

    def test_cuped_reduces_variance_without_bias(self):
        r = P.cuped(n_sims=120)
        self.assertGreater(r["variance_reduction"], 0.2)
        self.assertAlmostEqual(r["variance_reduction"], r["predicted_by_rho2"], delta=0.12)
        self.assertAlmostEqual(r["adj_mean"], r["true_diff"], delta=0.12)

    def test_conditioning_on_a_post_treatment_variable_flips_the_sign(self):
        r = P.post_treatment(n=150_000)
        self.assertLess(r["true_per_contact_rel"], -0.15)
        self.assertGreater(r["true_per_handled_rel"], 0.02)
        self.assertGreater(r["est_per_handled_rel"], 0.0)
        self.assertLess(r["est_per_contact_rel"], -0.15)

    def test_results_are_reproducible(self):
        self.assertEqual(P.cuped(n_sims=20), P.cuped(n_sims=20))


if __name__ == "__main__":
    unittest.main()
