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


class Sva(unittest.TestCase):
    REGION = '''module m(input clk_i, rst_ni, a, b);
  // pragma translate_off
  `define SIMULATION
  initial begin
    assert (1) else $fatal(1, "x");
  end
  tracer u_trace (.a(top.x.y));
  for (genvar i = 0; i < 2; i++) begin : gen_k
    known_i : assert property (@(posedge clk_i) disable iff (!rst_ni) a |-> b) else $error("k;");
  end
  if (W > 1) begin : g1
    assert property (@(posedge clk_i) a |=> b);
  end else begin : g2
    always @(posedge clk_i) $display("x");
  end
  a2: assert property (@(posedge clk_i) a |-> ##[1:3] b) else begin $error("s;"); $stop(); end
  // pragma translate_on
endmodule
'''

    def test_region_keeps_only_assertions(self):
        import sva_lower
        k = sva_lower.keep_sva(self.REGION)
        for gone in ("initial", "u_trace", "$display", "`define SIMULATION"):
            self.assertNotIn(gone, k)
        for kept in ("gen_k", "known_i", "g1", "a |=> b"):
            self.assertIn(kept, k)
        self.assertEqual(k.count("begin"), k.count("end") - k.count("endmodule"))

    def test_lowering(self):
        import sva_lower
        t, low, drop = sva_lower.lower(sva_lower.keep_sva(self.REGION))
        self.assertEqual((low, drop), (1, 1))
        self.assertIn("|-> (b)", t)
        self.assertNotIn("|=>", t)
        self.assertNotIn("$stop", t)

    def test_next_cycle_condition_stays_out_of_flop(self):
        import sva_lower
        t, _, _ = sva_lower.lower("assert property (@(posedge c) disable iff (!r) x |=> y |-> z);")
        flop = t.split(";")[1]
        self.assertTrue(flop.rstrip().endswith("1'b0 : (x)"), flop)
        self.assertIn("&& (y) |-> (z)", t)

    def test_flop_hoisted_out_of_always(self):
        import sva_lower
        t, _, _ = sva_lower.lower("always_comb begin\n  x = y;\n  k: assert property (@(posedge c) a |=> b);\nend\n")
        self.assertTrue(t.startswith("logic __hwe_nx0_q; always_ff"), t)
        self.assertIn("k: assert property", t)

    def test_chain_isunknown_and_assume(self):
        import sva_lower
        t, _, _ = sva_lower.lower("p: assume property (@(posedge c) a |-> b |-> !$isunknown(d[i].x));")
        self.assertIn("p: assert property", t)
        self.assertIn("((a) && (b)) |-> (!1'b0)", t)


class FlistFlatten(unittest.TestCase):
    def test_vars_includes_and_top(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "inc").mkdir()
            (d / "inc/defs.svh").write_text("`define W 4\n")
            (d / "pkg.sv").write_text("package p; endpackage\n")
            (d / "top.sv").write_text('`include "defs.svh"\nmodule top; sub u(); endmodule\n')
            (d / "sub.sv").write_text("module sub; endmodule\n")
            (d / "example.sv").write_text("module example #(parameter type t = logic) (); endmodule\n")
            (d / "list.f").write_text("+incdir+${R}/inc\n${R}/pkg.sv\n${R}/top.sv\n${R}/sub.sv\n${R}/example.sv\n"
                                      "${R}/missing.sv\n")
            r = subprocess.run([sys.executable, str(HWE / "flist_flatten.py"), str(d / "list.f"), "-o", str(d / "o.sv"),
                                "--var", f"R={d}", "--top", "top"], capture_output=True, text=True, check=True)
            o = (d / "o.sv").read_text()
            self.assertIn("`define W 4", o)
            self.assertIn("package p", o)
            self.assertIn("module sub", o)
            self.assertNotIn("module example", o)
            self.assertIn("1 missing", r.stderr)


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
