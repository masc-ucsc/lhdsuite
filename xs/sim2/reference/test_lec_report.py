"""A timeout is inconclusive. Missing evidence or a counterexample is an error."""

import json
import tempfile
import unittest
from pathlib import Path

from lec_report import collect, evidence


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.inventory = root / "inventory.csv"
        self.inventory.write_text("suite,case,ports\nblocks,one,match\nblocks,two,match\n")
        self.run_dir = root / "run"
        self.case = self.run_dir / "blocks/one"
        self.case.mkdir(parents=True)
        (self.case / "log").write_text("")
        cmd = ["--set", "formal.effort=proof", "--set", "formal.work_budget=600", "--set", "formal.bound=10"]
        (self.case / "cmd").write_text(json.dumps(cmd))

    def outcome(self, verdict, code=0, seconds=1, **kwargs):
        (self.case / "done").write_text(json.dumps(["blocks", "one", verdict, code, seconds]))
        if kwargs:
            lec = {"verdict": verdict, "trusted_definitions": [], "ignored_memories": []}
            lec.update(kwargs)
            (self.case / "result.json").write_text(json.dumps({"exit_code": code, "lec": lec}))
        return evidence(self.case, ("blocks", "one"), 600)[0]

    def test_bounds(self):
        self.assertEqual(self.outcome("proven-bounded", bound=10), "proven-bounded")
        self.assertEqual(self.outcome("proven-bounded", bound=9), "short-proof")
        self.assertEqual(self.outcome("proven-full", bound=0), "proven-full")
        self.assertEqual(self.outcome("proven-full", ignored_memories=["ram"]), "unverified")
        self.assertEqual(self.outcome("proven-full", trusted_definitions=["foo"]), "unverified")

    def test_timeouts(self):
        self.assertEqual(self.outcome("wall-timeout", -9, 600), "wall-timeout")
        self.assertEqual(self.outcome("wall-timeout", -9, 5), "error")
        self.assertEqual(self.outcome("timeout-budget", bound=0), "timeout-budget")
        self.assertEqual(self.outcome("refuted-cex", 1, bound=3), "refuted-cex")

    def test_recheck_keeps_counterexample(self):
        self.outcome("refuted-cex", 10, bound=3)
        recheck = self.run_dir.parent / "corrected"
        self.case = recheck / "blocks/one"
        self.case.mkdir(parents=True)
        (self.case / "cmd").write_bytes((self.run_dir / "blocks/one/cmd").read_bytes())
        self.outcome("proven-bounded", bound=10)
        row = collect(self.inventory, [self.run_dir], 600, [recheck])[0]
        self.assertEqual((row[2], row[-1]), ("proven-bounded", "refuted-cex"))

    def test_watchdog_and_inconsistent_results(self):
        self.assertEqual(self.outcome("wall-timeout", 1, 605), "error")
        self.outcome("refuted-cex", 1, bound=10)
        self.assertEqual(self.outcome("wall-timeout", -9, 600), "refuted-cex")

    def test_interrupted_counterexample(self):
        (self.case / "log").write_text("lec: 'module' REFUTED-cex")
        self.assertEqual(self.outcome("wall-timeout", -9, 600), "refuted-log")

    def test_inventory(self):
        self.assertEqual(self.outcome("proven-full"), "error")
        rows = collect(self.inventory, [self.run_dir], 600)
        self.assertEqual([row[2] for row in rows], ["error", "missing"])
        with self.assertRaises(ValueError):
            collect(self.inventory, [self.run_dir, self.run_dir], 600)


if __name__ == "__main__":
    unittest.main()
