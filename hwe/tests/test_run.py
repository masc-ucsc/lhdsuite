#!/usr/bin/env python3
"""Tests for hwe/run.py. Fast ones need nothing; set HWE_SRC=<ibex clone> to also build two real pairs."""
import gzip, json, os, pathlib, subprocess, sys, tempfile, tomllib, unittest

HWE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HWE))
import run  # noqa: E402


def row(case, m, v, s, props):
    return {"case": case, "method": m, "version": v, "rc": 0, "s": s,
            "props": None if props is None else {n: {"v": x, "by": ""} for n, x in props.items()}}


class Config(unittest.TestCase):
    def test_every_design_has_the_keys(self):
        for f in (HWE / "designs").glob("*.toml"):
            cfg = tomllib.loads(f.read_text())
            for k in ("repo", "cases", "paths", "flatten", "top"):
                self.assertIn(k, cfg, f"{f.name}: {k}")
            self.assertTrue((HWE / "designs" / cfg["cases"]).exists(), f"{f.name}: run.py cases first")

    def test_script_names_no_design(self):
        txt = (HWE / "run.py").read_text().lower()
        for d in ("ibex", "cva6", "opentitan", "caliptra", "rocket", "xiangshan"):
            self.assertNotIn(d, txt.split('"""', 2)[2], d)  # the docstring may show examples

    def test_ibex_cases(self):
        with gzip.open(HWE / "designs/ibex.cases.jsonl.gz", "rt") as f:
            cs = [json.loads(l) for l in f]
        self.assertEqual(len(cs), 35)
        self.assertTrue(all(len(c["sha"]) == 40 and c["fix_patch"].startswith("diff --git") for c in cs))


class Blank(unittest.TestCase):
    def test_blanks_only_named_and_keeps_lines(self):
        src = "a\n`ASSERT(Foo, x |-> (y\n && z))\n`ASSERT(Bar, q)\n"
        out, n = run.blank_asserts(src, ["ASSERT"], ["Foo"])
        self.assertEqual(n, 1)
        self.assertEqual(out.count("\n"), src.count("\n"))
        self.assertNotIn("Foo", out)
        self.assertIn("`ASSERT(Bar, q)", out)


class SourceKey(unittest.TestCase):
    def test_unnamed_key_follows_text_not_line(self):
        a = ["x", "  assert property (", "  @(posedge c) (p == 0) ) else", "  $error(\"m\");"]
        b = ["new line"] + a
        ka = run.source_key(a, {"line": 2, "instance": "u"})
        self.assertEqual(ka, run.source_key(b, {"line": 3, "instance": "u"}))
        self.assertIn("(p == 0)", ka)
        self.assertNotEqual(ka, run.source_key(a, {"line": 2, "instance": "v"}))


class Judge(unittest.TestCase):
    def test_same_verdicts_pass_and_speed(self):
        rows = [row(1, "cold", "buggy", 10, {"A": "refuted-cex", "B": "proven-full"}),
                row(1, "cold", "fixed", 10, {"A": "proven-full", "B": "proven-full"}),
                row(1, "lpr", "buggy", 10, {"A": "refuted-cex", "B": "proven-full"}),
                row(1, "lpr", "fixed", 2, {"A": "proven-full", "B": "proven-full"})]
        lines, wrong = run.judge(rows)
        self.assertEqual(wrong, 0)
        self.assertIn("refuted->proven by the fix 1", lines[0])
        self.assertTrue(any("fixed 5.00x" in l for l in lines))

    def test_changed_verdict_is_wrong(self):
        rows = [row(1, "cold", "buggy", 1, {"A": "proven-full"}), row(1, "cold", "fixed", 1, {"A": "refuted-cex"}),
                row(1, "lpr", "buggy", 1, {"A": "proven-full"}), row(1, "lpr", "fixed", 1, {"A": "proven-full"})]
        lines, wrong = run.judge(rows)
        self.assertEqual(wrong, 1)
        self.assertTrue(lines[0].startswith("WRONG 1 lpr fixed"))

    def test_full_vs_bounded_is_a_flip_not_wrong(self):
        rows = [row(1, "cold", "buggy", 1, {"A": "proven-full"}), row(1, "cold", "fixed", 1, {"A": "proven-full"}),
                row(1, "lpr", "buggy", 1, {"A": "proven-bounded"}), row(1, "lpr", "fixed", 1, {"A": "proven-full"})]
        lines, wrong = run.judge(rows)
        self.assertEqual(wrong, 0)
        self.assertIn("flips 1", lines[-1])

    def test_unloaded_pair_is_reported_and_skipped(self):
        rows = [row(2, "cold", "buggy", 5, {"A": "proven-full"}), row(2, "cold", "fixed", 0, None),
                row(2, "lpr", "buggy", 5, {"A": "proven-full"}), row(2, "lpr", "fixed", 0, None)]
        lines, wrong = run.judge(rows)
        self.assertEqual(wrong, 0)
        self.assertIn("not loaded 1 [2]", lines[0])


@unittest.skipUnless(os.environ.get("HWE_SRC"), "set HWE_SRC to an Ibex clone")
class Prep(unittest.TestCase):
    def test_two_pairs(self):
        """1229: the fix is outside the flattened design; 48: a real RTL change."""
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, str(HWE / "run.py"), "prep", "ibex", "--src", os.environ["HWE_SRC"],
                            "--out", out, "--cases", "48,1229"], check=True, capture_output=True)
            st = {r["case"]: r["status"] for r in json.loads((pathlib.Path(out) / "ibex/cases.json").read_text())}
            self.assertEqual(st, {48: "ok", 1229: "same design"})
            b, f = (pathlib.Path(out) / f"ibex/48/{n}.sv" for n in ("buggy", "fixed"))
            self.assertNotEqual(b.read_text(), f.read_text())
            self.assertNotIn("IbexBootAddrUnaligned,", b.read_text())


if __name__ == "__main__":
    unittest.main()
