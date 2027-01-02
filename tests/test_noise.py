"""Telling a real regression from trial-to-trial noise, and trusting a judge only with enough labels."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest

from shipgate import stats
from shipgate.cli import main
from shipgate.runner import compare, gate

REAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "tau_retail")
_spec = importlib.util.spec_from_file_location("self_check", os.path.join(REAL, "self_check.py"))
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def run(label, passes, trials=4):
    return check.as_run(label, {f"c{i}": [t < n for t in range(trials)] for i, n in enumerate(passes)},
                        range(trials))


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = main(list(args))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class NoiseStats(unittest.TestCase):
    def test_fisher_known_values(self):
        self.assertAlmostEqual(stats.fisher_drop(4, 4, 0, 4), 1 / 70)
        self.assertAlmostEqual(stats.fisher_drop(4, 4, 1, 4), 5 / 70)
        self.assertAlmostEqual(stats.fisher_drop(3, 3, 0, 3), 1 / 20)
        self.assertEqual(stats.fisher_drop(4, 4, 4, 4), 1.0)

    def test_excess_regressions(self):
        self.assertAlmostEqual(stats.excess_regressions(5, 0), 1 / 32)
        self.assertEqual(stats.excess_regressions(0, 0), 1.0)
        self.assertGreater(stats.excess_regressions(5, 18), 0.99)


class NoiseGate(unittest.TestCase):
    def blocked(self, before, after, test):
        new = run("new", after)
        return not gate(new, compare(new, run("old", before)), 0.01, regression_test=test)[0]

    def test_a_small_drop_blocks_only_the_strict_test(self):
        self.assertTrue(self.blocked([4, 4, 4], [3, 4, 4], "any"))
        self.assertFalse(self.blocked([4, 4, 4], [3, 4, 4], "noise"))

    def test_a_total_break_blocks_both(self):
        self.assertTrue(self.blocked([4, 4, 4], [0, 4, 4], "noise"))

    def test_many_small_drops_block_together(self):
        self.assertTrue(self.blocked([4] * 6, [3] * 5 + [4], "noise"))

    def test_critical_cases_block_on_any_failure(self):
        new = run("new", [3, 4, 4])
        new["results"][0]["severity"] = "critical"
        new["summary"]["critical_failures"] = 1
        self.assertFalse(gate(new, compare(new, run("old", [4, 4, 4])), 0.01, regression_test="noise")[0])

    def test_too_few_trials_are_refused(self):
        with tempfile.TemporaryDirectory() as out:
            args = ["run", os.path.join(REAL, "suite.json"), "--prompt", os.path.join(REAL, "policy.txt"),
                    "--mock", os.path.join(REAL, "gpt-4o.json"), "--trials", "3", "--out", out]
            cli(*args, "--label", "a")
            code, text = cli(*args, "--label", "b", "--baseline", os.path.join(out, "a.json"),
                             "--regression-test", "noise")
        self.assertEqual(code, 2)
        self.assertIn("at least 4", text)

    def test_real_agent_compared_with_itself(self):
        result = check.self_check()
        self.assertEqual(result["blocked"], {"any": 70, "noise": 9})
        self.assertEqual(check.real_downgrade(), {"any": True, "noise": True})


class EnoughLabels(unittest.TestCase):
    def calibrate(self, bad, *args):
        items = [{"id": str(i), "input": "q", "output": "a", "rubric": "r", "human_pass": i >= bad,
                  "mock_judge": {"pass": i >= bad}} for i in range(bad + 5)]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "labels.json")
            with open(path, "w") as f:
                json.dump({"items": items}, f)
            return cli("calibrate", path, *args)

    def test_min_bad_cannot_allow_unknown_fail_recall(self):
        for minimum in ("0", "-1"):
            with self.subTest(minimum=minimum):
                code, text = self.calibrate(0, "--min-bad", minimum)
                self.assertEqual(code, 2, text)
                self.assertIn("--min-bad", text)
        self.assertEqual(self.calibrate(1, "--min-bad", "1")[0], 0)

    def test_a_perfect_judge_needs_enough_bad_replies(self):
        self.assertEqual(self.calibrate(10)[0], 0)
        code, text = self.calibrate(9)
        self.assertEqual(code, 1)
        self.assertIn("too few", text)
        self.assertEqual(self.calibrate(0)[0], 1)


if __name__ == "__main__":
    unittest.main()
