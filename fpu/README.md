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

The stage (`stage.v`) is the fluid flop `fflop.v` (livehd
`ware/fluid/fflop.v`, the LGraph `Fflop` cell): a two-entry elastic buffer
whose `shadowq` captures while it is free (`dinRetry = shadowValid |
reset`) and whose `q`, `qValid` and `shadowValid` all move on the
posedge. A consumer may change `in_retry` any time before the posedge.

## What is vendored (and fixed)

`verilog/` is a copy of the files in `fpu`'s cone (`verilog/filelist.f`):
`code/fpu/rtl` plus `retry_common.v`, `stage.v` and `register.v` from
`code/retry/rtl`, with three fixes (2026-11-30, owner request: every
pipeline stage a real fluid flop) and a fourth (2026-12-01):

* `stage.v` instantiates `fflop` (`verilog/fflop.v` = livehd
  `ware/fluid/fflop.v`) instead of `stage_flop_retry.v`, and ties `rco` to 0.
  `stage_flop_retry` moved `q` and `q_enable` on the negedge, so it only
  behaved as a fluid flop when `qRetry` held from the posedge through the
  negedge; `fp_div64`'s `retry_div` reads the denorm stage's own payload,
  so the divide path did not (iverilog: the original lost the X-free state and
  diverged from a fluid-flop copy at the first divide under back-pressure).
* `register.v` takes its flop branch (`LATCH_BASED` off): the busy flags of
  the dividers and of the square root are posedge flops.
* `stage_flop_retry.v` is no longer in the cone.
* `fp_result_queue.v` puts `add_ready & sub_rnd_flag_ready` in the result
  stage, not `sub_rnd_flag_ready`: only an add result has a subtract-rounding
  flag, and the original gave a multiply, divide or square-root result
  whatever the adder's flag was that cycle (the clean `pyrope2/` tree sends 0,
  and this was the one output difference `lhd lec` found between them).

An iverilog scoreboard of the fixed tree (20000 cycles per mix, random
`in_retry`, divides and square roots included, special operands included)
answers every accepted tag exactly once, with no X on the outputs.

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

The checked-in `pyrope/` is that command's output on the fixed
`verilog/` (regenerated 2026-11-30: `fflop_pN` + `stage_pN` wrappers; earlier the verbatim one, (regenerated 2026-11-29 with livehd 2ca96bcd3, which reads the
76-bit `casez` in `fp_sqrt64.v`, keeps the initializers of the
package-scope `const` variables `retry_common::Reclock_*` and
`scoore_fpu::FP_ROUND_*`, and no longer infers a latch for `fp_lead0`'s
complete `casez`). Registers use the explicit raw spelling
(`reg q:U96:[...] = 0sb?` or `= nil`), since a bare `reg x:T` is an error.

The generated Pyrope re-reads and `lhd lec` checks it against the Verilog:
`TESTED-sampled(2080)` with the suite's default `formal.effort=test` in
~45 s (`//bench:fpu_lec`, and the native leg of `//verif:genprp_fpu`; its
lgyosys leg ends `TIMEOUT-time`).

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
* Division is left out of the benchmark mix (kept so the pinned checksum
  stays comparable). In the mascrtl original `fp_div64_to_64`'s busy flag was
  a latch pair (`register.v`, `LATCH_BASED`) that Verilator scheduled inside
  the posedge, and with its flop branch divides still lost/duplicated results
  under back-pressure (negedge stages); the fixed tree's divides and square
  roots answer every tag once under random `in_retry` (iverilog scoreboard).
* `--high-phase` (twin only; written for the negedge stages of the original)
  changes the inputs between posedge and negedge and adds consumer stalls (`in_retry`
  1/3 of the cycles): 132k operations, every result exact or `ulp1`, no stray
  or lost tag. `lhd sim` cannot drive that schedule (a `step` applies its
  inputs before the posedge), so the shared benchmark keeps `in_retry` at 0;
  with every unit pipelined and no divides, `out_retry` then never fires
  (`stalls=0`).

## Formal and LEC

* `verif/fp_op_predec.verify.prp`: the predecoder's contract (no start, no
  destination; double ops -> FP64, single ops -> FP32; FSTOI/FDTOI -> SINT32).
* `bug1` (generated on `fp_op_predec.prp`): the FP64-destination bit takes the
  FP32 one. `verify_bug` refutes it, and `lec_bug` refutes it under the
  suite's `formal.effort=test` (`REFUTED-cex`, ~100 s).
* `lec_trust` is empty. Since the fix there is no latch and no negedge
  state: every stage is `fflop`, `register` a posedge flop.
* `synth_lec_synth`: the pass-2 netlist LEC ends `TIMEOUT-time` at the
  120 s budget, which the bench accepts (neither proved nor refuted).
* No `//verif:v2v_fpu`: `verif/v2v.sh` now reads this filelist (it skips the
  `//` comments, stages the `.h` headers and carries `-DDELTA_ERROR_24` into
  the reference), but its independent oracle, the yosys-slang frontend
  (livehd's `sv_elab`), cannot elaborate the reference: "wire for symbol
  retry_common::Reclock_Clear is missing" (an internal frontend error at
  `slang_frontend.cc:3563`) on the package-scope `const` variables. Repro:
  concatenate `filelist.f` after `` `define SYNTHESIS `` and `` `define DELTA_ERROR_24 ``
  and run `yosys2 -p 'read_slang ref_all.sv --top fpu'`.

## Running

```bash
bazel test //bench:fpu                                  # every scenario
bazel test //bench:fpu_compile_pyrope --test_output=all
bazel test //bench:fpu_sim_pyrope --test_output=all
bazel test //bench:fpu_sim_verilator --test_output=all
bazel test //bench:fpu_sim_pyrope2 --test_output=all   # the clean fluid tree
bazel test //verif:genprp_fpu                           # regenerate + LEC
```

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
| `fpu_add.prp`, `fpu_mul.prp` | the add (4 stages) and mult (5 stages) chains; the mult has the Verilog's stage layout (sixteen 16x16 partial products, then three partial sums, then the 128-bit product), so `lhd lec` can relate every stage |
| `fpu_div.prp` | a raw fluid block (`fluidcheck=false`) with the structure of the fixed `fp_div64`: the denorm stage, specials (NaN/inf/zero, overflow, x/x, x/1.0) through `prop_div_out_s`/`div_out_nan_s`, four `mod divider` instances (a busy register plus one fluid stage the divide loops through, as `fp_div64_to_64`), the free divider with the lowest index starts and the finished one with the lowest index leaves first into `div_out_s` |
| `fpu_sqrt.prp` | a raw fluid block with the structure of the fixed `fp_sqrt64`: `phase0`, the root loop stage beside a busy register, the special stage (not blocked by a root in flight), `f_phase2` (root first) |
| `fpu_types.prp` | tokens, constants, NaN propagation, leading-zero count, `FIX_ROUNDING` |

931 lines in 7 files, against 2762 in 52 files for the generated `pyrope/`.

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

Every fluid stage is one fluid flop (livehd default since 2026-11-30: an instance
of a generated exact-`fflop.v` mod, an `Fflop` cell after `lhd pass fflop`), so
pyrope2's 24 pipeline registers are the same fluid flop as the Verilog's 24
`stage` instances. `verif/pyrope2.map` pairs them (and the 5 busy flags) one to one:
`//bench:fpu_lec_pyrope2` collapses both libraries, requires `lhd pass semdiff`
to pair 100% of the state under that map (29/29) and runs `lhd lec` with it
(no refutation). At `formal.effort=proof` with `--set formal.lec.valid_qualified=true
--set formal.lec.valid_outputs=fpu_result:fpu_ready,fpu_state:fpu_ready,fpu_icc:fpu_ready`
the proof is PROVEN-full (unbounded, ~35 s, 2026-12-01: the payload of an
empty fluid flop and an output whose valid is low are don't-care); without
those options it is PROVEN-bounded(6).

Cycle-exact with the fixed `verilog/` (2026-11-30): an iverilog lockstep of
`verilog/` against the Verilog emitted from `pyrope2/` (same stimulus, outputs
compared before every posedge: `out_retry`, `fpu_ready`, result/tag/icc)
shows 0 differences in 20000-cycle runs of every mix (add/mul, sqrt, div, div
only), with `in_retry` 0 and random, normal and special operands. (Before the
fix the divider pool and the square root's special path were not.) Measured 2026-11-29 (frozen livehd 5b8422503, Verilator
5.054, 4M cycles, best of 5): `lhd_simrt` 530 ms on `pyrope2/` vs 728 ms on
`pyrope/`; Verilator (driver with the IEEE oracle) 953 ms on the emitted
pyrope2 Verilog vs 1051 ms on `verilog/`. `lhd synth` (asap7 RVT FF, ABC,
800 ps target): 56,013 gates / area 5769.5 vs 67,523 / 6904.2 for `pyrope/`.
