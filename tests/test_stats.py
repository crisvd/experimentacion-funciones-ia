import unittest

import numpy as np
from scipy import stats as sps

from abtest import stats as S


class EstimationTests(unittest.TestCase):
    def test_mean_diff_matches_scipy_welch(self):
        rng = np.random.default_rng(1)
        y1, y0 = rng.normal(1.1, 2, 400), rng.normal(1.0, 3, 500)
        ours = S.mean_diff(y1, y0)
        ref = sps.ttest_ind(y1, y0, equal_var=False)
        self.assertAlmostEqual(ours["p"], ref.pvalue, places=10)
        self.assertAlmostEqual(ours["diff"], y1.mean() - y0.mean(), places=12)

    def test_prop_diff_known_example(self):
        r = S.prop_diff(60, 500, 40, 500)
        self.assertAlmostEqual(r["diff"], 0.04)
        # pooled p = 0.10, se = sqrt(0.1 * 0.9 * 2 / 500) = 0.01897, z = 2.108, two-sided p = 0.0350
        self.assertAlmostEqual(r["p"], 0.0350, delta=0.0005)
        self.assertTrue(r["lo"] < 0.04 < r["hi"])

    def test_prop_diff_with_no_events(self):
        self.assertEqual(S.prop_diff(0, 100, 0, 100)["p"], 1.0)

    def test_ratio_change_interval_covers_the_truth(self):
        rng = np.random.default_rng(2)
        cover = 0
        for _ in range(400):
            y0 = rng.exponential(10, 800)
            y1 = rng.exponential(9, 800)      # true relative change -10%
            r = S.ratio_change(y1, y0)
            cover += r["lo"] <= -0.10 <= r["hi"]
        self.assertGreater(cover / 400, 0.92)

    def test_cuped_is_unbiased_and_reduces_variance(self):
        rng = np.random.default_rng(3)
        raw, adj = [], []
        for _ in range(600):
            x = rng.normal(0, 1, 2000)
            arm = rng.random(2000) < 0.5
            y = 2 * x + rng.normal(0, 1, 2000) + 0.3 * arm
            ya, _, rho = S.cuped_adjust(y, x)
            raw.append(y[arm].mean() - y[~arm].mean())
            adj.append(ya[arm].mean() - ya[~arm].mean())
        self.assertAlmostEqual(np.mean(adj), 0.3, delta=0.02)
        self.assertAlmostEqual(np.mean(raw), 0.3, delta=0.03)
        self.assertAlmostEqual(1 - np.var(adj) / np.var(raw), 0.8, delta=0.06)   # rho^2 = 4/5

    def test_cuped_with_an_irrelevant_covariate_changes_nothing(self):
        rng = np.random.default_rng(4)
        x, y = rng.normal(size=5000), rng.normal(size=5000)
        ya, theta, rho = S.cuped_adjust(y, x)
        self.assertLess(abs(rho), 0.05)
        self.assertAlmostEqual(ya.std(), y.std(), delta=0.01)


class SampleSizeTests(unittest.TestCase):
    def test_textbook_values(self):
        self.assertEqual(S.n_per_arm_mean(1, 0.5), 63)
        self.assertEqual(S.n_per_arm_prop(0.5, 0.55), 1565)

    def test_power_round_trip(self):
        n = S.n_per_arm_mean(2.0, 0.5)
        self.assertGreaterEqual(S.power_mean(n, 2.0, 0.5), 0.80)
        self.assertLess(S.power_mean(n - 3, 2.0, 0.5), 0.80)

    def test_smaller_effects_need_more_users(self):
        self.assertGreater(S.n_per_arm_mean(1, 0.1), 20 * S.n_per_arm_mean(1, 0.5))   # ~ 1 / delta^2

    def test_noninferiority_size_and_power_monotone(self):
        a = S.n_per_arm_noninferiority(0.08, 0.015, power=0.8)
        b = S.n_per_arm_noninferiority(0.08, 0.015, power=0.9)
        self.assertGreater(b, a)
        self.assertGreater(S.n_per_arm_noninferiority(0.08, 0.01), a)

    def test_formula_agrees_with_simulation(self):
        rng = np.random.default_rng(5)
        n, rej = S.n_per_arm_mean(1, 0.3), 0
        for _ in range(1500):
            rej += S.mean_diff(rng.normal(0.3, 1, n), rng.normal(0, 1, n))["p"] < 0.05
        self.assertAlmostEqual(rej / 1500, 0.8, delta=0.04)


class CheckTests(unittest.TestCase):
    def test_srm_pvalue(self):
        self.assertAlmostEqual(S.srm_pvalue(5000, 5000), 1.0)
        self.assertAlmostEqual(S.srm_pvalue(5200, 4800), 6.3e-5, delta=1e-5)
        self.assertGreater(S.srm_pvalue(5040, 4960), 0.05)

    def test_srm_respects_a_non_even_split(self):
        self.assertGreater(S.srm_pvalue(2000, 8000, 0.2), 0.9)

    def test_srm_false_alarm_rate_is_nominal(self):
        rng = np.random.default_rng(6)
        p = np.array([S.srm_pvalue(int(k), 10000 - int(k)) for k in rng.binomial(10000, 0.5, 8000)])
        self.assertAlmostEqual(np.mean(p < 0.05), 0.05, delta=0.012)

    def test_holm_and_bh_textbook(self):
        p = np.array([0.01, 0.04, 0.03, 0.005])
        self.assertEqual(S.holm(p).tolist(), [True, False, False, True])
        self.assertEqual(S.benjamini_hochberg(p).tolist(), [True, True, True, True])

    def test_corrections_reject_nothing_when_nothing_is_small(self):
        p = np.array([0.2, 0.5, 0.9])
        self.assertFalse(S.holm(p).any())
        self.assertFalse(S.benjamini_hochberg(p).any())

    def test_holm_controls_fwer_under_the_global_null(self):
        rng = np.random.default_rng(7)
        hits = sum(S.holm(rng.random(16)).any() for _ in range(4000))
        self.assertLess(hits / 4000, 0.065)


class SequentialTests(unittest.TestCase):
    def test_lambda_is_below_one_at_zero_and_grows_with_the_effect(self):
        v = np.array([0.01, 0.01, 0.01])
        lam = S.msprt_lambda(np.array([0.0, 0.1, 0.3]), v, 0.04)
        self.assertLess(lam[0], 1)
        self.assertTrue(lam[0] < lam[1] < lam[2])

    def test_msprt_keeps_the_false_positive_rate_under_continuous_monitoring(self):
        rng = np.random.default_rng(8)
        n_paths, steps, hit = 3000, 400, 0
        x = rng.normal(size=(n_paths, steps))
        k = np.arange(1, steps + 1)
        dbar = np.cumsum(x, axis=1) / k
        lam = S.msprt_lambda(dbar, 1.0 / k, 0.25)
        hit = (lam >= 20).any(axis=1).mean()
        self.assertLess(hit, 0.05 + 0.012)

    def test_repeated_fixed_tests_do_not(self):
        rng = np.random.default_rng(9)
        x = rng.normal(size=(3000, 400))
        k = np.arange(1, 401)
        z = np.cumsum(x, axis=1) / np.sqrt(k)
        self.assertGreater((np.abs(z) > 1.96).any(axis=1).mean(), 0.3)


class ClusterTests(unittest.TestCase):
    def test_icc_of_independent_data_is_near_zero(self):
        rng = np.random.default_rng(10)
        self.assertLess(S.icc_oneway(rng.normal(size=8000), rng.integers(0, 40, 8000)), 0.02)

    def test_icc_of_clustered_data_is_recovered(self):
        rng = np.random.default_rng(11)
        cl = rng.integers(0, 50, 20_000)
        y = rng.normal(0, 1, 50)[cl] + rng.normal(0, 1, 20_000)   # true ICC 0.5
        self.assertAlmostEqual(S.icc_oneway(y, cl), 0.5, delta=0.12)

    def test_cluster_test_equals_a_manual_test_on_means(self):
        rng = np.random.default_rng(12)
        cl = rng.integers(0, 20, 4000)
        arm = (cl < 10).astype(np.int8)
        y = rng.normal(size=4000) + 0.2 * arm
        means = np.array([y[cl == i].mean() for i in range(20)])
        ref = sps.ttest_ind(means[:10], means[10:], equal_var=False)
        self.assertAlmostEqual(S.cluster_mean_test(y, arm, cl)["p"], ref.pvalue, places=8)


if __name__ == "__main__":
    unittest.main()
