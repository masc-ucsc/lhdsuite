# HWE-bench pairs: formal reuse on real bug fixes

[HWE-bench](https://github.com/pku-liang/hwe-bench) (Cui et al., arXiv:2604.14709,
Apache-2.0) collects real bug-fix pull requests from six open-source hardware
projects. Each case gives the buggy commit (`base.sha`) and the fix
(`fix_patch`). HWE-bench checks fixes with simulation tests; here we only take
the two commits and check the design's **own assertions** formally, to measure
how much of the buggy version's proofs carry over to the fixed one.

## Layout

| Path | What |
| --- | --- |
| `run.py` | the one script, for every design; it names no design |
| `designs/<name>.toml` | everything design-specific (repo, RTL folders, flattener, top, lhd settings) |
| `designs/<name>.cases.jsonl.gz` | the cases: commit, fix patch, title, link, HWE-bench's fail-to-pass test names |
| `tests/test_run.py` | tests (`HWE_SRC=<clone>` also builds two real pairs) |
| `out/` | generated pairs and results (not checked in) |

## Running

```bash
git clone https://github.com/lowRISC/ibex /tmp/ibex
python3 hwe/run.py prep   ibex --src /tmp/ibex             # out/ibex/<case>/{buggy,fixed}.sv
python3 hwe/run.py verify ibex --lhd /path/to/lhd           # cold and lpr, one lhd run at a time
python3 hwe/run.py judge  ibex                              # exit 1 if reuse changed a verdict
```

`verify` resumes from `out/<name>/results.jsonl`. `--methods cold,hash,lpr`
adds the cone-hash baseline; `--cases 48,104` picks cases; `--sets "..."`
replaces the toml's lhd settings (for an older lhd with other option names).

Methods, as in `bench/verify_history.sh`:
- **cold**: buggy and fixed each from scratch, in a fresh workdir (the reference);
- **hash**: buggy then fixed in one workdir, `formal.reuse=hash`;
- **lpr**: buggy then fixed in one workdir, `formal.reuse=all`.

`judge` fails if a reuse method proves what cold refutes or the reverse.
Proven-full versus proven-bounded is counted as a flip, not a failure (PDR
stops at a wall-clock limit). It also reports the time on the fixed version,
the pairs that did not load, and how many assertions the fix turns from
refuted into proven.

## How a pair is built

1. `git archive` the design's `paths` at `base.sha` (buggy).
2. Again, then `git apply` the fix to those paths only; docs and testbench
   changes in the pull request are dropped. A retry with `-C1` handles fixes
   whose lines moved.
3. Flatten each tree with the design's `flatten` command, then blank the
   `blank_asserts` (assertions that fail in every version).
4. If buggy and fixed are byte-identical, the case is `same design`: the fix
   touched nothing the top reaches.

## Adding a design

Write `designs/<name>.toml` (copy `ibex.toml`), then:

```bash
hf download henryen/hwe-bench --repo-type dataset --local-dir /tmp/hwe   # HWE-bench's jsonl files
python3 hwe/run.py cases <name> --data /tmp/hwe/<org>__<repo>.jsonl
```

The script stays the same. The real work per design is a flattener and an
environment (assumptions) under which its assertions mean something. Chisel
designs (rocket-chip, XiangShan) also need a Verilog build per commit in their
`flatten` command.

## Ibex

35 cases (2019-2024). 34 give a pair; 1229 is `same design`. Two fixes need
`-C1` (83, 1816). 2019 trees keep both a latch and a flip-flop register file
under one module name, so the latch file is dropped (`drop_file`), as later Ibex
does. The flattener and the 4 blanked assertions are the ones of
`ibex/tests/history`.

Assertions are matched across buggy and fixed by name; 2019 Ibex has unnamed
`assert property` blocks, which are matched by their source text (a line
number would pair two different assertions once the fix moves lines).

Pairs that do not load in lhd, reported as `not loaded`:
- 882, 907: unpacked-array writes the slang reader does not support (both sides);
- 282: the fixed side uses an undeclared `NUM_REQS`;
- 1584: the fixed side needs a cast to `nmi_int_cause_e`.

Results, 2026-12-11, all 34 pairs (30 load), one lhd run at a time, one ABC worker:

| Method | fixed version | buggy + fixed | speed-up on fixed |
| --- | --- | --- | --- |
| cold | 880 s | 1766 s | 1.00x |
| hash | 786 s | 1662 s | 1.12x |
| lpr | 517 s | 1494 s | 1.70x |

- 0 wrong answers: no reuse method changed a proven or refuted verdict.
- On the fixed versions lpr settled 672 assertions: 631 straight from stored
  results (core 329, hash 176, invariant 92, counterexample 31, equivalence 3),
  25 by PDR seeded with the stored invariant, 16 solved from scratch.
- Ibex's own assertions do not catch these bugs: no assertion goes from
  refuted to proven.

These numbers come from a local LiveHD build that tries the stored invariant
before the equivalence check (`dsec`). LiveHD master at f154060e7 runs `dsec`
first, which is correct but slow here: on pair 48 its lpr run of the fixed
version took 2166 s against 14 s cold.
