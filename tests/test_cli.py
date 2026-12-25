import contextlib
import io
import unittest
from unittest import mock

from abtest import decision
from abtest.__main__ import main


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_power_for_a_mean(self):
        code, out, _ = run("power", "--sd", "1", "--delta", "0.5")
        self.assertEqual(code, 0)
        self.assertIn("n per arm = 63", out)

    def test_power_for_a_proportion(self):
        _, out, _ = run("power", "--p0", "0.5", "--delta", "0.05")
        self.assertIn("1,565", out)

    def test_check_prereg_passes(self):
        code, out, _ = run("check-prereg")
        self.assertEqual(code, 0)
        self.assertIn("matches", out)

    def test_freeze_never_overwrites_a_frozen_plan(self):
        before = decision.PREREG.read_bytes()
        code, _, err = run("freeze")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(decision.PREREG.read_bytes(), before)

    def test_decide_prints_a_decision(self):
        code, out, _ = run("decide", "--world", "null")
        self.assertEqual(code, 0)
        self.assertIn('"decision"', out)

    def test_decide_refuses_when_the_plan_was_tampered_with(self):
        with mock.patch.object(decision, "prereg_hash", return_value="deadbeef"):
            code, _, err = run("decide", "--world", "effective")
        self.assertEqual(code, 2)
        self.assertIn("refused", err)

    def test_heldout_refuses_when_the_plan_was_tampered_with(self):
        with mock.patch.object(decision, "prereg_hash", return_value="deadbeef"):
            code, _, err = run("heldout")
        self.assertEqual(code, 2)
        self.assertIn("frozen", err)


if __name__ == "__main__":
    unittest.main()
