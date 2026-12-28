# RVV arithmetic, issue and memory access

Checkpoint 74 uses lhdsuite `c8d950ce` and LiveHD `855b9cf2d`.
The reference is the unmodified XiangShan DefaultConfig from
[checkpoint 73](ordered.md). The single-core measurements use WideSystem.

## A load followed by a widening add

[vaddWide](../../programs/ipc/vaddWide.S) loads four signed words,
doubles them with VWADD.VV and stores four doublewords. The inputs
include both signed extremes. The load-to-add gap narrowed from five
cycles to one. The first retirement is three cycles later on Pyrope,
so matching final cycles yield different spans.

| Retirement | Stock | Ordered arithmetic | Split destinations | Enqueue wakeup |
|---|---:|---:|---:|---:|
| Fence | 8338 | 8338 | 8338 | 8338 |
| VSETIVLI | 8357 | 8359 | 8359 | 8359 |
| VLE32 | 8363 | 8363 | 8363 | 8363 |
| VWADD.VV | 8364 | 8368 | 8365 | 8364 |
| VSE64 | 8365 | 8370 | 8366 | 8365 |

[VecRename](../../backend/pyrope2/VecRename.prp) allocates two
physical destinations per narrow source register for eligible
vector-vector widening adds and subtracts. Each destination reads the
corresponding half of each source. The wide VS2 form reads a complete
VS2 register. The halves can consume the same bypass. Equally occupied
banks use the previous grant to continue a partially dispatched group.
Aliasing narrow inputs and fractional LMUL use ordered execution.

When S2 announces a load as its consumers enter the queue, an available
VFEX port can reserve the matching source. S3 still checks owner,
destination tags and successful completion. [Replay tests](../vectorRename.prp)
require both halves to wait on a canceled load. The scalar operand
port can read the next vector base while the preceding vector
instruction retires. Only the head authorizes memory access.

| Program | Instruction sequence | Stock retirements | Pyrope retirements |
|---|---|---|---|
| dualGroup | VSET, VLE, VLE, VADD, VSE | 8368, 8374, 8377, 8378, 8379 | 8368, 8373, 8377, 8378, 8379 |
| groupForward | VSET, VLE, VADD, VSE | 8368, 8376, 8377, 8379 | 8368, 8376, 8377, 8378 |

The consecutive-load test previously finished at 8381. Earlier address
reads also let the LMUL8 store finish one cycle earlier than stock.
The LMUL8 load and add still match. The [spans](../ipc/vectorlane-spans.csv)
include other differences, such as 75 versus 68 cycles for v2v.

## Arithmetic and memory coverage

[VectorInteger](../../backend/pyrope2/VectorInteger.prp) supplies carry
and borrow, widening arithmetic and reductions, sign and zero extension,
mixed-sign multiply-accumulate, narrowing shifts and clips, fractional
multiply and Zvbb operations. Ordered execution also handles whole-register
moves. Immediate shifts use zero extension. The [restart program](../../programs/vrestart.S)
checks scalar inserts below and at VL and in-place width changes.

[VectorAccess](../../mem/pyrope2/VectorAccess.prp) computes byte enables
through two stages that can each occupy two sectors. An inactive first
element, page crossing or tail stops speculative address generation.
A disabled word leaves the scalar read port available. The ordered path
can skip up to 16 inactive elements. The 4 KiB PMP grain and minimum
translation extent let the LSU reuse permission checks within a sector.
A group crossing a page cannot publish the later page with the first
page's permissions. Watched accesses still check individual elements.

A VLEN 256 pair merges into one physical register before wakeup and
forwarding. Dual return requires disjoint banks and two full aligned
sectors in a line with no buffered older stores. Fault-only-first loads
preserve earlier complete elements and update VL at the faulting element.
[machineFirst](../../programs/machineFirst.S) injects a failure at byte
eight. The [translated program](../../programs/exceptions/pages.S)
traverses noncontiguous physical pages. Stock and Pyrope report the
same final trap sequence of 5, 13, 15 and 3, ending at 9148 and 9216.

## Evidence and remaining differences

* [Nine programs](../ipc/vectorlane-state.csv) agree on 1,240 retired
  PCs, 1,167 integer observations across 310 stock groups, 13 changed
  floating-point registers and 43 changed vector registers. The vector
  observations are final register images. Intermediate vector writes
  are not compared after each retirement.
* [The formal sweep](vectorlane-lec.csv) has 38 full proofs and one
  bounded proof. The 16 new cuts use the generated Adder for carry-in
  arithmetic at four widths, plus the three widening widths with
  narrow or wide VS2 in both ordered and packed arithmetic. They
  check arithmetic data. The scoreboard, mask merge, saturation and
  timing are outside those cuts.
* [Independent integer arithmetic](check_vector_integer.py) checked
  8,192 inputs across 77 function/SEW pairs, including rounding,
  saturation and signed extrema. The boot suite passed 61 programs
  each on standard, small and VLEN 256, six without speculative
  wakeup, and six banked fetch checks. All 247 block checks passed.
  QEMU agreed on 148 signature runs over two VLEN settings.
* Before the final grant change, WideSystem at `84a06e92` agreed
  across LiveHD simulation and generated RTL in Verilator on 76,460
  edges covering nine images and 439 retired instructions. The final
  `enqueueWake` test also passed all 20 cycles in both simulators,
  including a canceled prediction and retry.
* The whole memory comparison still differs at 523 XSTile entries
  versus 1,575 in WideSystem. Fourteen selected memory families
  match the checked dimensions and ports. This inventory does not
  establish equivalent issue queues or control state.
* The [18 timing kernels](../ipc/vectorlane-prefix.csv) match 364
  execution and 392 retirement timestamps across 1,018 instructions,
  with 279 unpaired execution events. Remaining differences include
  independent vector address issue, indexed and segmented throughput,
  FP scheduling and unordered reductions. Whole-core equivalence is open.

### Incomplete stock runs

All four images below passed the Pyrope and QEMU signature checks.
The pinned stock emulator with DiffTest could not complete them.
They are excluded from the nine-program comparison. These failures
do not identify which reference component is responsible.

| Image | Stock observation |
|---|---|
| vcarry | No retirement after VSETIVLI before the cycle limit of 8500. The next instruction is VADC. |
| vwide | RTL and NEMU disagree on the upper half of v12. |
| vexpand | The same VWADD as vaddWide retires. RTL and NEMU disagree on v16 at VNSRA.WI, cycle 8366. |
| vstream | RTL and NEMU disagree on v9 during masked loading. |

### Stock diagnostics with reference checking disabled

Repeating the same four binaries with `--no-diff -C 10300` lets
the stock emulator continue after the first NEMU disagreement.
The trace repeats stale commit slots in this mode. The observations
below use the first breakpoint, register snapshots and signature
stores. They are excluded from the timing and equivalence totals.

* vexpand reached its breakpoint at 8385. The 16-byte store at
  cycle 8371 differed from the QEMU-checked image in seven bytes.
  The low half of v16 was `0x00000000ffffffff`. NEMU, QEMU and
  Pyrope agree on `0x800000007fffffff`.
* vstream reached its breakpoint at 8393. The mask in v0 was
  `0x15550000f001ffff`. Both 64-byte results differed exactly at
  its 36 disabled positions. The masked store exposed four full
  16-byte enables. The corresponding Pyrope and QEMU signature
  bytes retain the prior destination data.
* vcarry and vwide did not reach a breakpoint or emit a signature
  store by cycle 10300. The last new guest PCs observed were
  `0x80000054` (VSETIVLI) and `0x8000006a` (VWADDU.VV).

Run from `xs` with the stock RTL in `RTL`, the LiveHD source in
`LIVEHD`, the matching executable on PATH and an empty work directory
in `W`.

```sh
python3 -B programs/assemble.py --qemu
python3 -B sim2/reference/check_vector_integer.py "$W/integer"
python3 -B sim2/reference/vector_float_lec.py "$W/lanes" --rtl "$RTL"
python3 -B sim2/ipc/prepare.py --arch "$W/trace" groupForward dualGroup vaddWide
python3 -B sim2/ipc/vector_monitor.py "$W/trace/xs"
lhd sim "$W/trace/xs/sim2/ipc/Monitor.prp" --workdir "$W/build" --diag-fmt pretty \
  --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true >"$W/trace/run" 2>&1
python3 -B sim2/ipc/vector_monitor.py "$W/trace/run"
WORK="$W/edges" bash sim2/check_edges.sh --program vaddWide --program vexpand \
  --program vcarry --program vwide --program vstream --program vbitmanip \
  --program machineFirst --program dualGroup --program vrestart
```
