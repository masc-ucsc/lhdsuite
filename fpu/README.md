# `fpu` — the mascrtl SCOORE fluid FPU

A pipelined IEEE-754 floating-point unit from the MASC group's
`mascrtl` tree (`code/fpu`, UC Santa Cruz, 2005-2008, BSD-3-Clause — the
license header is kept in every file). It was the FPU of the SCOORE
out-of-order core and is written entirely with the **retry-stage** library
(`code/retry`): every pipeline register is a fluid (elastic) stage with a
valid/retry handshake, so the units can stall, drain and finish out of order
without a global stall signal. That makes it a real-world reference for
Pyrope's fluid pipelines (`todo/pyrope/3f-fluid.html` in livehd).

Operations (`scoore_fpu.h`): FADD/FSUB/FMUL/FDIV/FSQRT/FCMP in single and
double precision, conversions, and SPARC integer UMUL/SMUL/UDIV/SDIV (+CC).
All four IEEE rounding modes. Internally 64-bit mantissas, 11-bit exponents.

## Structure

```
fpu
 ├─ fp_denorm      stage 1: predecode (fp_op_predec), unpack/align, NaN
 │                 propagation, one retry stage per unit (add/mult/div/sqrt)
 ├─ fp_ex          stage 2: the units, each a chain of retry stages
 │   ├─ fp_add64  (+ fp_add64_post_comb: leading-zero normalize, fp_lead0)
 │   ├─ fp_mult64 (+ fp_mult64_post_comb)
 │   ├─ fp_div64  4 x fp_div64_to_64 radix-2 dividers (64 iterations each),
 │   │            fp_divider_selector_comb / fp_divide_result_selector_comb
 │   ├─ fp_sqrt64 (+ fp_sqrt64_post_comb)
 │   └─ fp_result_queue   arbitrates the units into one result stream
 └─ fp_normalize   stage 3: round/pack (fp_normalize_fp), the output stage
```

## The handshake (valid / retry)

* **Input**: `start` is valid; `op`, `src1`, `src2`, `round` and a 10-bit
  `state` tag ride with it. `out_retry` is the stop signal back to the
  producer: it is **combinational in `start`/`op`** — it is the retry of the
  first stage of the unit that op selects — and an operation transfers on a
  posedge with `start && !out_retry`. The producer must hold it otherwise.
* **Output**: `fpu_ready` is valid with `fpu_result`, `fpu_state` (the tag)
  and `fpu_icc`; the consumer stops it with `in_retry`, and a result
  transfers on a posedge with `fpu_ready && !in_retry`. Units have different
  latencies (add and multiply a few cycles, divide ~70), so results come back
  **out of order** and the tag names them.
* `rci`/`rco` are the "re-clocking" command chain of the retry library
  (timing-speculation research); tie `rci` to 0.

The stage (`stage.v` -> `stage_flop_retry.v`) is a two-entry elastic buffer:
`shadowq` captures on the **posedge** while it is free (`dinRetry =
shadowValid | reset`), `q` moves on the **negedge** under `q_enable`, a
negedge flop of `!(qValid & qRetry)`. So a stage samples its `qRetry` at the
negedge and again at the following posedge, and needs it stable across that
half cycle: a consumer that changes `in_retry` right after a posedge (any
posedge-clocked neighbour) is fine; a testbench that changes it just before
the posedge loses and corrupts results. That is why the shared driver below
keeps `in_retry` at 0.

## What is vendored

`verilog/` is a verbatim copy of the files in `fpu`'s cone
(`verilog/filelist.f`): `code/fpu/rtl` plus `retry_common.v`, `stage.v`,
`stage_flop_retry.v` and `register.v` from `code/retry/rtl`.

**`-DDELTA_ERROR_24` is required** (`v_flags`, `verilator_flags`). This
copy of the FPU carries `DELTA_ERROR_<n>` fault-injection hooks (delta-
debugging research); every hook defaults to the correct code except
`fp_add64.v`'s first stage, `\`ifdef DELTA_ERROR_24 .reset(reset) \`else
.reset(~reset)`, whose default holds the adder's input stage in reset and so
retries every add forever. (`scoore_fpu.h` also defines `DELTA_ERROR_0`; it
only affects the `Fast=0` branch of `fp_lead0`, which nothing instantiates.)

## pyrope/ is generated

```bash
lhd compile verilog --top fpu --emit-dir pyrope:fpu/pyrope --workdir w \
    -- -F fpu/verilog/filelist.f -DSYNTHESIS -DDELTA_ERROR_24
```

As of 2026-11-29 livehd cannot read the verbatim tree, so the checked-in
`pyrope/` was produced from a copy with two semantics-preserving edits
(the same emitted Pyrope a fixed reader should produce; regenerate from
`verilog/` with the recipe above once both are fixed):

1. `fp_sqrt64.v:339` — a 76-bit `casez` (`{exp, man, sign}` with `1'b?` /
   `64'b?` items): `lhd` rejects it, "wildcard case items wider than 64
   bits" (`inou/slang/slang_stmt.cpp`, `wide-wildcard-case`). Rewritten as
   the equivalent priority `if`/`else if`.
2. Package-scope `const` variables (`retry_common::Reclock_*`,
   `scoore_fpu::FP_ROUND_*`): the reader drops the initializer and every read
   becomes `?` (`mut FP_ROUND_ZERO:U2 = 0` / `FP_ROUND_ZERO = 0sb?` in the
   emitted Pyrope) — a SILENT miscompile of the rounding-mode decode that LEC
   cannot see (both sides come through the same reader). Spelled
   `localparam` in the copy.

With those, the generated Pyrope re-reads and `lhd lec` proves it against
the Verilog: `PROVEN-full` with `formal.effort=proof` in ~1 s (47/47 defs, 19
by semdiff, 28 by the solver), `TESTED-sampled(2080)` with the suite's default
`effort=test` in ~26 s.

## Simulation

`sim/fpu_tb.prp` (both `lhd sim` modes, `import("lg:fpu")`) and its
Verilator twin `sim/fpu_tb_verilator.cpp` run the same xorshift64 stimulus:
3/4 of the free cycles issue one of FADDD, FSUBD, FMULD, FADDS, FSUBS, FMULS
(FADDD/FADDS twice as often) with a random rounding mode and normal operands,
the producer holds while `out_retry` says so, and a checksum folds every
(tag, result) that comes back. `sim_expect` is pinned from Verilator and
reproduced by `lhd sim` on the Pyrope tree and on the Verilog `lg:`.

The twin also checks every result against host IEEE-754 arithmetic
(`fesetround` + double/float), tracking the exact transfers by tag. Findings
about the design (not the tools):

* FADDD and FMULD round wrong by 1 ulp on ~3e-5 of random operands (86 in 3M
  operations at the benchmark length; never in single precision). The oracle
  counts them as `ulp1=` and fails on anything else.
* Division is left out of the benchmark mix. `fp_div64_to_64`'s busy flag is
  a latch pair (`register.v`, `LATCH_BASED` is defined in the file) feeding
  the stage that loops back into the divider; Verilator schedules the latch
  inside the posedge evaluation and the divider never starts. With the flop
  branch of `register.v` divides complete serially but still lose/duplicate
  results under back-pressure.
* `--high-phase` (twin only) changes the inputs between posedge and negedge,
  the timing the retry stages expect, and adds consumer stalls (`in_retry`
  1/3 of the cycles): 132k operations, every result exact or `ulp1`, no stray
  or lost tag. `lhd sim` cannot drive that schedule (a `step` applies its
  inputs before the posedge), so the shared benchmark keeps `in_retry` at 0;
  with every unit pipelined and no divides, `out_retry` then never fires
  (`stalls=0`).

## Formal and LEC

* `verif/fp_op_predec.verify.prp`: the predecoder's contract (no start, no
  destination; double ops -> FP64, single ops -> FP32; FSTOI/FDTOI -> SINT32).
* `bug1` (generated on `fp_op_predec.prp`): the FP64-destination bit takes the
  FP32 one. `verify_bug` refutes it. `lec_bug` is **known-failing** as of
  2026-11-29: under the suite's `formal.effort=test` the sampler finds no
  vector in 120 s (`TIMEOUT-time`, "0 input vectors over 0 traces"), while
  `effort=proof` refutes the same pair (`REFUTED-cex`, block
  `fp_op_predec`) in ~40 s — a livehd LEC issue, not the suite.
* `lec_trust` is empty: the latch def (`register`) and the negedge stages
  prove without it (`phase_sched: 4-microstep schedule`).
* `synth_lec_synth` is **known-failing**: the reader infers a latch for
  `fp_lead0`'s `data2`/`data2b` (an `always @(*)` `casez` that covers every
  2-state value but has no `default`), synthesis maps real latches, and the
  netlist LEC stops on a word-level cycle through one (`REFUTED-unsupported`).
* `compile_pyrope_parallel` is **known-failing**: `ln:ln_stage_p2` carries its
  imported `stage_flop_retry_p2` too, so `fp_ex`'s compile sees that unit from
  two `ln:` inputs (`import-ambiguous`).
* No `//verif:v2v_fpu`: `verif/v2v.sh` reads `filelist.f` line by line and
  does not skip the `//` comments this filelist starts with.

## Running

```bash
bazel test //bench:fpu                                  # every scenario
bazel test //bench:fpu_compile_pyrope --test_output=all
bazel test //bench:fpu_sim_pyrope --test_output=all
bazel test //bench:fpu_sim_verilator --test_output=all
bazel test //bench:fpu_sim_pyrope2 --test_output=all   # the clean fluid tree
bazel test //verif:genprp_fpu                           # regenerate + LEC
```

Until livehd reads the verbatim tree, every scenario that compiles
`verilog/` with lhd (`compile_verilog`, `sim_verilog`, `lec*`,
`genprp`) fails at the reader with `wide-wildcard-case`.

## pyrope2: the clean fluid tree

`pyrope2/` is a hand-written Pyrope FPU on the fluid API (docs 06d,
livehd `todo/pyrope/3f-fluid.html` S12), with the same `fpu` ports as
`fpu.v`, so `sim/fpu_tb.prp` and the Verilator twin drive it unchanged.
The core is `fluid fpu_core(req:FpuReq) -> (resp:FpuResp)`: `start`/
`out_retry` and `fpu_ready`/`in_retry` are the generated valid/retry of its
two tokens. Every pipeline register of the original is a `fluid stage[1]`
(the fflop the compiler generates), so there are no `stage_*` modules, no
hand-written retry flops, no concatenated `din` buses, no negedge `q`, no
latch `register` and no `rci`/`rco` chain (`rci` is ignored, `rco` is 0).

| file | contents |
|------|----------|
| `fpu.prp` | top `mod fpu`, `fluid fpu_core`, the result queue (a fluid priority merge add > mult > sqrt > div), normalize |
| `fpu_denorm.prp` | predecode, unpack, and a fluid switch to the unit of the op (misc ops are read and dropped, as in the original) |
| `fpu_add.prp`, `fpu_mul.prp` | the add (4 stages) and mult (5 stages) chains; the mult uses four 32x32 partial products |
| `fpu_div.prp` | specials (NaN/inf/zero, overflow, x/x, x/1.0) on a short path; a pool of four dividers as `reg dK:DivSt = nil` empty registers in one fluid lambda (first free divider starts, first finished one leaves; each in its own `try`) |
| `fpu_sqrt.prp` | the bit-serial sqrt as one empty register (its valid is the old busy latch) |
| `fpu_types.prp` | tokens, constants, NaN propagation, leading-zero count, `FIX_ROUNDING` |

865 lines in 7 files, against 2851 in 52 files for the generated `pyrope/`.

* **Same results.** With the default `FIX_ROUNDING = false`, `lhd sim` of
  `sim/fpu_tb.prp` on `pyrope2/` prints the pinned `sim_expect` (4M
  cycles, `issued=2998930 done=2998924 stalls=0 sum=999039697922368205`),
  as do Verilator on `verilog/` and on Verilog emitted from `pyrope2/`
  (`lhd compile pyrope2/fpu.prp --top fpu --emit-dir verilog:DIR`); the
  oracle counts the same 86 FADDD/FMULD `ulp1`. So `bench/defs.bzl` sets
  `pyrope2: True` with the shared gates.
* **Fixed rounding.** `FIX_ROUNDING = true` adds the missing sticky bits
  (FADDD carry, FMULD low product bits, FSQRTD remainder): every result of
  the 4M-cycle mix, of divides and of square roots is exact (`ulp1=0`).
* **Divides and sqrt work.** The divider pool replaces the busy latches, so
  `--divs` and `--only 3|7` (FDIVD/FDIVS) are all exact in Verilator, as are
  `--only 8|9` (FSQRTD/FSQRTS, new debug picks of the twin, positive
  operands; FSQRTD has 10 `ulp1` in 15.6k without the fix).
* **Consumer stalls.** The fluid flops are posedge-only, so the twin's
  `--high-phase` (in_retry 1/3 of the cycles) also runs on the emitted
  Verilog: 1M cycles with divides, no stray or lost tag. `sim/fpu2_stress_tb.prp`
  does the same under `lhd sim`: a harness `mod` drives `fpu_core` through a
  `fluid mut` request (taken = presented and not `req.[retry]`) with random
  valid and random `resp.[retry]`, all op kinds (both precisions, divides,
  square roots, UMUL/SMUL), a tag scoreboard and an order-independent
  checksum; a never-stalled and a stalled harness must agree after a drain
  (`lhd sim pyrope2/fpu.prp sim/fpu2_stress_tb.prp`).
* `fpu_tb_verilator.cpp` sets `rci` through an overload: `verilog/` has a
  packed `rci` port, the emitted Verilog two ports (`rci.clk`, `rci.cmd`).

Not cycle-exact by construction (the original's negedge stages and latches
are gone), but under the shared driver it returns every result in the same
order (the checksum is order-sensitive). Measured 2026-11-29 (frozen livehd 5b8422503, Verilator
5.054, 4M cycles, best of 5): `lhd_simrt` 530 ms on `pyrope2/` vs 728 ms on
`pyrope/`; Verilator (driver with the IEEE oracle) 953 ms on the emitted
pyrope2 Verilog vs 1051 ms on `verilog/`. `lhd synth` (asap7 RVT FF, ABC,
800 ps target): 56,013 gates / area 5769.5 vs 67,523 / 6904.2 for `pyrope/`.
