# Whole-core retirement diagnostics

These tests locate disagreements. The two systems still differ in hardware and timing. Do not use these numbers as evidence of language compactness, design equivalence or relative performance.

## Comparing architectural state

Set `NOOP_HOME` to the pinned stock build and `LHD` to LiveHD
`d295b9da6` or a compatible binary. Run from this directory.

```sh
ARCH=1 bash check.sh counter dependent copy v2v fpissue groupForward vgroup
```

The usual image, PC, NEMU, exception and signature checks run first.
`architectural.csv` additionally reports the number of integer values
checked against stock retirement groups, and the number of changed
floating-point and vector registers checked at the breakpoint.
The extra physical register probes are inserted into a private build.
They do not add read ports to the hardware in the source inventory.

* DiffTest reports one destination per occupied commit slot. A slot can
  represent multiple instructions. Compare the group's visible writes,
  require all changed GPRs and allow at most one extra destination per
  hidden instruction. Replay Pyrope writes in order, checking each
  guest-written register after every stock group. Intermediate writes
  overwritten within the same group are unobservable.
* Stock starts with randomized FP and vector data. Select every register
  that differs from its boot value in at least one stock snapshot.
  Compare all bits of those registers at the breakpoint, including
  ones restored to their original values. Programs with unspecified
  tail bytes need additional care when interpreting a mismatch.
* This check does not cover untouched registers, every memory write,
  intermediate FP/vector values, CSRs or timing. The separate
  `PIPELINE=1` mode checks timing. Privileged tests use the trap driver.

See [checkpoint 71](../reference/fabric.md) for the program results.

## Overlapping transactions, December 27

[Checkpoint 70](../reference/parallel.md) reproduced the checkpoint 69
summary and prefix CSVs. The monitor now uses the retirement tag to
separate iterations dispatched together at the same PC. A repeated or
missing tag still leaves the execution event unpaired.

## Paired speculative fetch and dependency propagation, December 27

The 18 [single-hart programs](multihart-summary.csv) passed on
`93489cce` with LiveHD `7044d77e6`. The comparison reuses the stock
execution and retirement traces for byte-identical programs. Across
1,018 [instruction positions](multihart-prefix.csv), exact execution
matches rose from 354 to 364 and retirement matches from 379 to 390.
There were 279 unpaired execution events. These timing runs exclude
the [multi-hart top](../reference/multihart.md).

Gating warm-bank reads on a demand handshake delayed the seventh
counter instruction by one cycle. Issuing bare-mode preview reads
while retaining queued ways restored all 127 comparable execution
and 128 retirement times. The dependent loop matches 128 retirements
but the first execution mismatch is at instruction 93. Copy diverges
at retirement 6 and execution 13.

## WayLookup, load dependencies and CHI, December 27

The same 18 [programs](way-summary.csv) passed on `56d63830`. We
compared the binaries before reusing the stock traces. Of 1,018
[instruction positions](way-prefix.csv), 354 execute timestamps match
(up one), 279 remain unpaired and 379 retire timestamps match (down
fourteen). The first 128 counter retirements still match.

| Kernel | Stock span | Previous span | Current span | Previous retirement matches | Current matches |
|---|---:|---:|---:|---:|---:|
| hot | 299 | 281 | 280 | 21 | 13 |
| conflict | 1,018 | 1,023 | 1,020 | 13 | 12 |
| replay128 | 299 | 297 | 283 | 22 | 21 |

In the [hot trace](way-hot.csv), instruction 9 at 0x80000020 reaches decode, rename and dispatch
at relative cycles 1, 2 and 3 on both cores. Relative to the first
retirement, it commits at cycle 58 in stock, 55 previously and 54 now.
The first load attempt on 0x80005400 still retries at cycle 12
relative to first decode. The replay moves from cycle 62 to 61, against
64 in stock. Relative to first retirement the data refill moves from
50 to 49. Its dependent ALU attempt is canceled at tick 8253 in both
Pyrope runs. Successful execution moves from tick 8303 to 8302.
The earlier refill precedes the execution shift. The L2 hint already moves from tick 8298 to 8297. Compare instruction
prefetch contention on the response channel next.

The other four lost matches are split
evenly between s2s and warm. The whole-kernel span and the exact
instruction comparisons can move in opposite directions.

In the trace CSV, all stage cycles use first decode as zero except the
explicitly labeled retirement offset and absolute port ticks. The two
refill events refer to the same 64-byte line.

## Banked instruction fetch and grant tracking, December 27

The [same 18 programs](integration-summary.csv) on `eb83e4d8` passed
their program checks. The [prefix comparison](integration-prefix.csv)
covers 1,018 instructions at up to 128 per kernel. Exact execution
timestamps fell from 385 to 353 and retirement matches from 490
to 393. There are 279 unpaired executions. The reference uses saved
stock traces after a byte comparison of the input images.

| Retirement span in cycles | XiangShan | Checkpoint 66 | Checkpoint 67 |
|---|---:|---:|---:|
| counter | 177 | 174 | 174 |
| dependent | 271 | 282 | 282 |
| copy | 78 | 78 | 81 |
| partial | 83 | 83 | 73 |
| conflict | 1,018 | 1,027 | 1,023 |
| replay128 | 299 | 291 | 297 |

* In counter, the first version of the integrated path delayed
  the second group by two cycles. Keeping demand metadata across
  unrelated fills restored all 128 retirement timestamps. The final
  store at instruction 261 still has a 13-cycle gap versus 16 on XS.
* In partial, instruction 5 retires at relative cycle 18 on both
  cores. After the flush, instruction 6 at `0x80000014` reaches decode,
  rename and dispatch at offsets 39 on XS and 41 in Pyrope, measured
  from each stage's first event. It retires at 37 versus 39. The gap
  at instruction 11 then contracts from 39 cycles to 23. A shorter
  total span hides the initial recovery delay.
* In copy, the first retirement gap differs at instruction 6.
  Instruction 13 is the first paired execution mismatch. Decode and
  rename agree at offset 19. Dispatch slips to 20 in Pyrope while
  XiangShan dispatches at 19. Compare dispatch backpressure and load
  replay for that group.

## Load and store issue and replay, December 27

The [same 18 binaries](multireplay-summary.csv) on hardware `c5cd3520`
cover 1,658 retirements. Across the [first 128 instructions per image](multireplay-prefix.csv)
or the entire shorter program, 385 of 1,018 execution times and 490
retirement times match exactly. The previous counts were 387 and 488.
A fused LUI plus ADDI or ADDIW issues once. The stock trace attributes
that execution to the first PC and Pyrope to the second. The comparison
leaves those events unpaired.

| First-to-last retirement span | XiangShan | Previous Pyrope | Pyrope |
|---|---:|---:|---:|
| [Copy](multireplay-copy.execute.csv) | 78 | 83 | 78 |
| [Replay128](multireplay-replay128.execute.csv) | 299 | 297 | 291 |
| [Absolute differences summed across all 18 images](multireplay-summary.csv) | | 84 | 81 |

### Issue and retirement order

* Replay128 instructions 9 through 16 now retire together at cycle 63
  on both cores. The [store transfers](multireplay-replay128.transfers.csv)
  still drain separately. The enqueue flag marks acceptance of a group.
  The first mismatch is earlier. The load at 0x80000400 succeeds in
  [S2](multireplay-replay128.sq.csv) at 58 on stock and 59 on Pyrope.
  Its group retires at 61 and 62 respectively.
* The first two [rollback requests](multireplay-replay128.order.csv)
  still agree at 96 and 112. The [corrected decode](multireplay-replay128.attempts.csv)
  of 0x800000b4 is one cycle early at 122 on Pyrope.
  LUI fusion puts the base producer at 0x80000134 back on ALU3.
  The load at 0x80000174 now beats the stores to 0x80000540, seeing
  no SQ bytes at 136 on Pyrope and 137 on stock. Pyrope requests
  replay at 140 and 141, stock at 141 and 142. Previously Pyrope
  retried locally and missed those requests entirely.
* The cores then diverge. Stock reports two requests at 144 for
  0x800001c0 and 0x80000198. Pyrope next reports 0x80000100 at 145,
  one cycle ahead of that request on stock. The RAW probe shows
  candidates, including those superseded before recovery. STA_IN on
  Pyrope precedes the stock STA_OUT observation point by one register.

### Mixed FP and vector recovery

[MultiReplay](../../programs/multiReplay.S) holds two store addresses
behind divides. Three older cold loads, including FLD, overlap a pair
of speculative loads. An LMUL4 vector destination and an FP destination
are overwritten on the discarded path. With cycle zero at the first
accepted decode, the [RAW request](multireplay-multiReplay.order.csv)
occurs at 141 on Pyrope. The load at 0x80000500 succeeds at 149,
the ROB drops slot 28 and its suffix at 150, and older loads from
0x80000540 and 0x80000580 succeed at 152 and 155. Both replayed loads
read from the SQ at 157.

The final signature agrees with QEMU at VLEN 128 and 256. On the
pinned stock RTL, NEMU DiffTest aborts at `vmv.x.s a1,v8` at 0x80000090.
NEMU expects 21 and the RTL commit trace reports 0x1171308c969676e8.
Replacing both divides with right shifts or inserting a fence before
the move independently reproduces that value. The failed stock run
is excluded from IPC totals.

[MultiStore](../../programs/ipc/multiStore.S) writes all eight elements
using VSE64 instead. Stock reaches the breakpoint with DiffTest enabled
and the [46 guest retirements](multireplay-multiStore.execute.csv) agree
in program order. The [spans](multireplay-multiStore.summary.csv) are
167 and 160 cycles. The [order trace](multireplay-multiStore.order.csv)
and [SQ trace](multireplay-multiStore.sq.csv) show differences in
request timing. Both mixed images are additional diagnostics outside
the 18-image comparison.

### Checks

* 199 block tests in 73 simulation modules, 268 boot cases across
  nine configurations, four VM programs and 49 trace tests passed.
  QEMU checked 63 images at both VLENs.
* LiveHD simulation and Verilator agreed at 17,048 edges and 179
  retirements on MultiReplay and Replay128. This compares two
  simulators running the same Pyrope hardware.
* The [41 component comparisons](multireplay-lec.csv) include 12 full
  proofs, 22 bounded passes and seven unresolved work or time limits.
  The limit was 600 seconds per case. The new LuiPair check compares
  both fused immediate forms with AluDataModule over three cycles.
  Reduced rename-buffer and replay-slot tests also passed 65,536
  randomized cycles each. These checks do not establish core equivalence.


## Rollback dispatch and L2 hit timing, December 27

The [18-image run](replaydispatch-summary.csv) uses hardware `b2e75cd9`
and the same binaries as the preceding checkpoint. Across 1,658
retirements, the sum of absolute program span errors fell from 157
to 84 cycles. In the [1,018-instruction prefixes](replaydispatch-prefix.csv)
387 execution times and 488 retirement times match exactly, previously
385 and 458. Unpaired execution events remain separate in the CSV.

### Overlapping violations

[Replay128](replaydispatch-replay128.execute.csv) spans 299 cycles on
XiangShan and 297 on Pyrope, previously 310 on Pyrope. Cycle zero is
the first accepted decode. The [order trace](replaydispatch-replay128.order.csv)
records requests before arbitration finishes. The two initial rollback
requests agree. The first corrected path [decodes](replaydispatch-replay128.attempts.csv)
at 107 on both cores, before the older violation supersedes it.

| Event | Stock | Previous Pyrope | Current Pyrope |
|---|---:|---:|---:|
| RAW request for 0x800001e4 | 96 | 96 | 96 |
| First corrected decode of 0x800001e4 | 107 | 142 | 107 |
| RAW request for 0x800000b4 | 112 | 112 | 112 |
| Corrected decode of 0x800000b4 | 123 | 133 | 122 |
| Dispatch of 0x800000b4 | 125 | 135 | 124 |
| Retirement of 0x800000b4 | 135 | 142 | 131 |

TRIM marks the Pyrope suffix release at 121. The older load from
0x8000045c succeeds at 126 and retires at 129. The [corrected load
from 0x80000498](replaydispatch-replay128.sq.csv) sees full SQ coverage
at 128, three cycles earlier than on stock. The first retirement
difference precedes either recovery at instruction 7, cycles 61 and 62.

The next requests have different PCs. Stock accepts the load at
0x80000174 from 0x80000540 at 137 with no SQ bytes. Two overlapping
stores report STA_OUT at 139 and 140, followed by RAW requests at
141 and 142. Pyrope sees SQ byte mask 0x8 and cause 0x2 at 141 and
retries locally. The request for 0x80000100 occurs at 146 on stock
and 145 on Pyrope. This points to load and store issue order. The
two probes sample store addresses one register apart.

Use `python3 order_trace.py STOCK_LOG MONITOR_LOG replay128 --image replay128.bin`
to recover PCs from scalar RV64 binaries. A physical stock ROB row can
contain several PCs. The trace assigns a PC only when one integer
load or store of the requested kind appears in the latest enqueue
group. The optional image starts at the reset vector.


### Cache conflict and retries

[Conflict](replaydispatch-conflict.execute.csv) spans 1,018 and 1,027
cycles, previously 955 on Pyrope. The [S2 trace](replaydispatch-conflict.sq.csv)
and [MemBlock hints](replaydispatch-conflict.memory.csv) isolate the
first repeated access to 0x8000a400. Relative to its first attempt at
308 and 304 respectively, both cores retry at +3, accept the miss
at +8, report the hint at +12 and succeed at +16. Cold misses and
later arbitration still differ. [Hot](replaydispatch-hot.sq.csv)
remains at 299 and 281 cycles. [SpecChain](replaydispatch-specChain.sq.csv)
moves from 100 to 96 versus 87 in stock.

### Checks

* All 194 block tests in 73 harnesses, 263 program tests in nine
  profiles, four VM tests and 49 trace unit tests passed.
  [renameReplay](../renameReplay.prp) compares physical tags and
  free-register count with a second RAT given just the surviving
  prefix across 128 combinations. [restoreTiming](../restoreTiming.prp)
  exercises a full lap and commits during recovery.
* LiveHD and Verilator agreed on all 34,931 sampled cycles and 708 retired
  instructions of replay128, specChain, conflict and hot with stalls. The original 4 KiB edge harness faulted at 0x80005400
  on both simulators. `check_edges.sh` now selects the IPC monitor's
  128 KiB memory for hot and conflict and clears it before each boot.
  Run `LHD_SIM_LNAST_CHUNK=120 ../check_edges.sh --program replay128 --program specChain --program conflict --program hot`
  with `LIVEHD` pointing at the tool checkout.
* Of 40 component comparisons, 12 have unbounded proofs and 21 have bounded proofs.
  Seven reached a time or work limit without a proof or counterexample. The [component checks](replaydispatch-lec.csv) cover
  compressed ROB destination counts, rename control, RAW overlap,
  replay and load stages. The integrated rollback path has simulation
  coverage. Whole-core equivalence remains open.


The [transaction fuzzer](../reference/transaction_fuzz.py) drove the
same reduced Chisel RTL and emitted Pyrope wrappers as the rab and
slots checks. Each pair agreed on all outputs for 65,536 seeded cycles
with zero initial state, periodic resets and arbitrary inputs, including
invalid queue traffic. These checks exercise the eight-entry rename
control with snapshots and six-entry replay free list. They exclude the
integrated streaming walk. After generating both cases in the same
LEC sweep, run the following from `xs`.

```sh
python3 -B sim2/reference/transaction_fuzz.py "$SWEEP" --livehd "$LIVEHD"
```

## Memory-order recovery and divider retries, December 27

[All 18 binaries](rawrecovery-summary.csv) match the preceding run
byte for byte. The architectural checks cover 1,658 retirements.
[Prefixes](rawrecovery-prefix.csv) contain 1,018 instructions. Exact
retirement matches rose from 449 to 458. Paired execution matches fell
from 391 to 385. [Conflict](rawrecovery-conflict.execute.csv) shortened
from 1,031 to 955 cycles against 1,018 in stock. The 18 absolute span
differences sum to 157 cycles, previously 141.

[Replay128](rawrecovery-replay128.execute.csv) changed from 252 to 310
retirement cycles against 299 in stock. The [order trace](rawrecovery-replay128.order.csv)
includes speculative work that never commits. Cycle zero is the first
decode. The initial 14 ALU1 divisions execute at the same cycles in
both cores. In particular the divide at 0x800000ac retries while newer
requests win the port, then executes at 102. The next two rows show
the first [forwarded loads](rawrecovery-replay128.sq.csv) that conflict
with a late store. Times are stock / Pyrope.

| Load PC | Address | S2 success | RAW request | Next accepted decode |
|---|---|---|---|---|
| 0x800001e4 | 0x800005c8 | 91 / 92 | 96 / 96 | 107 / 142 |
| 0x800000b4 | 0x80000498 | 82 / 77 | 112 / 112 | 123 / 133 |

The [decode attempts](rawrecovery-replay128.attempts.csv) include
repeated PCs. The 112 redirect supersedes the first recovery. Pyrope
can fetch early and still waits for the poisoned head before accepting
the corrected path. Subsequent RAW requests start at 141 / 150.
There are 13 stock per-port requests and 9 Pyrope selected requests.
Concurrent store ports and subsequent flushes mean neither count
measures the number of architectural restarts.

Rebuild the stock monitor with `pipeline_probe.py` and instrument
the Pyrope copy with `pipeline_monitor.py`. Run
`python3 order_trace.py STOCK_LOG MONITOR_LOG replay128` to reproduce
the order CSV. OG is the registered ALU1 issue attempt on stock and
the scheduler decision on Pyrope. Compare the ALU events at execution.
STA_OUT observes the registered stock S1 output, one edge after the
query. STA_IN observes Pyrope's S1 query. Both use sector byte masks.
The ROB column is local to each design. The stock RAW probe reports
a compressed row and leaves the PC blank.

The small and default store-set training tests now expect two retries.
In the small-core run the second learned pair waits for SQ5, which
resolves at cycle 478. Older SQ2 still aliases and resolves at 532.
The no-speculation control expects zero retries. For wide simulations
we used `LHD_SIM_LNAST_CHUNK=120`. With the default kernel size LLVM
spent over five minutes in x86 instruction selection on this machine.
LiveHD and Verilator matched all 25,381 sampled edges of replay128,
specChain and vgroup.

The scalar RAW CAM check in `../reference/extension_lec.py` extracts
entry zero from LqPAddrModule_1 and LqMaskModule. It compares both
halves of a split store with one scalar load beat. The formal scope
excludes line operations, queue allocation and sequential recovery.
Of [35 checks](rawrecovery-lec.csv), 11 proved fully and 20 within their bounds. The reduced
divider, reduced RAR, connected replay and LoadQueueReplay swap timed
out. No check refuted.

## Speculative vector-store data, concurrent misses and replay, December 27

The [18-image comparison](issuereplay-summary.csv) uses hardware
`0108f6af` and the same stock traces as [the prior run](transfer-summary.csv).
Every binary was checked byte for byte. Expanded retirement PCs and
guest signatures agree through the first breakpoint. [Prefix timing](issuereplay-prefix.csv)
counts exact matches over at most 128 instructions from each image.
Cycle zero is first decode. Spans include both endpoint retirements.
Across 1,658 retired instructions, the 18 prefixes cover 1,018.
Exact retirement matches increased from 427 to 449. Exact observed
execution matches changed from 392 to 391. Some operations have no
paired execution probe. The sum of absolute span differences fell
from 192 to 141 cycles, with 75 cycles of improvement on conflict alone.
`port_dmiss` counts cycles with a demand allocation. Several lines
can now allocate on one cycle.

* [vgroup](issuereplay-vgroup.execute.csv) spans 81 cycles on both cores.
  The final VSE retires at cycle 89 on both, previously 92 on Pyrope.
  [Committed pairs](issuereplay-vgroup.transfers.csv) reach the store
  buffer at cycles 97, 99, 100 and 101. Only 11 of 19 retirement cycles
  match. Stock groups instructions 7–12 at 69. Pyrope retires 7 at 66
  and 8–12 at 67.
* [Conflict](issuereplay-conflict.execute.csv) spans 1,018 and 1,031 cycles,
  previously 930 on Pyrope. Both cores report 40 accepted load misses on this
  dependent chain. Pyrope also allocates for the final store.
  For [line 0x8000a400](issuereplay-conflict.sq.csv),
  attempts at cycles 308 and 311 lead to a miss at 316 and a hit at 324
  on both cores. The physical lanes differ. The first observed stock
  attempt has no recorded S3 cause.
* [SpecChain](issuereplay-specChain.sq.csv) allocates all eight initial
  misses in four cycles. Stock starts at 45 and Pyrope at 43. The first
  two lines return together at 53 on stock. At 51 Pyrope serves one
  and retries the other. The span remains 87 versus 102 cycles.
* [Replay128](issuereplay-replay128.execute.csv) regressed from 274 to
  252 cycles against 299 on stock. The first retirement difference is
  instruction 7 at 61 and 63. [Load attempts](issuereplay-replay128.sq.csv)
  show the initial split at 0x8000057c and 0x80000580 at 36 and 37
  on both. [Repeated decodes](issuereplay-replay128.attempts.csv)
  start at instruction 46. Stock decodes instruction 65 at 23, 126
  and 157, then instruction 103 at 27, 130, 161, 198 and 216. Pyrope
  decodes them once at 23 and 27. These repeated visits account for
  the late stock dispatches. The redirect causes still need tracing.

The new `.attempts.csv` records PCs with more decode handshakes than
matched retirements through their last matched decode. Multiple loop
iterations are counted independently. An unmatched handshake alone
does not identify a memory-order violation. The [stage tracker](pipeline_trace.py)
keeps the final matching path for the normal pipeline comparison.

## Store transfers and mixed LMUL dispatch, December 26

The [span table](transfer-summary.csv) compares hardware `ee7a6c8a`
with the same 18 stock images as the previous checkpoint. The expanded
PC sequences and guest signatures agree through the first breakpoint.
[Prefix timing](transfer-prefix.csv) covers at most 128 instructions
from each image. Cycle zero in the stage traces means first decode.
Spans count first through last retirement, inclusive.

* [warm](transfer-warm.execute.csv) now spans 106 cycles on XiangShan
  and 105 on Pyrope, previously 80 on Pyrope. The fence dispatches
  at 73 and 71, retires at 86 on both and the first following store
  dispatches at 98 on both. That store retires three cycles earlier
  on Pyrope. The scalar load can now compete for cache ports alongside
  an older vector read. See the [load attempts](transfer-warm.sq.csv)
  and [physical transfers](transfer-warm.transfers.csv).
* [vgroup](transfer-vgroup.execute.csv) spans 81 and 84 cycles,
  previously 81 and 87. Instructions 6–12 agree on rename and dispatch.
  All 38 [VFEX events](transfer-vgroup.vfex.csv) agree on cycle per PC,
  including the LMUL4 and LMUL2 consumers after recovery. At cycle 85
  stock uses banks 1 and 2 and Pyrope uses banks 0 and 1. The second
  move retires at 69 and 66. The final vector store retires at 89 and 92.
* [replay128](transfer-replay128.execute.csv) spans 299 and 274 cycles,
  previously 299 and 276. Both cores access 0x8000057c and 0x80000580
  at cycles 36 and 37. The [SQ trace](transfer-replay128.sq.csv) leaves
  the split head cause blank and shows the selected cause at the tail.
  The replay of 0x80000410 still takes 19 cycles between retirements 16
  and 17. The much larger gap at instruction 103 remains unresolved.
  The [handoff trace](transfer-replay128.transfers.csv) records the
  physical store sectors and scalar credits.
* Both cores retire the first 128 instructions of `counter` and
  `dependent` on matching cycles. Only 33 of the first 128 retirements
  align in `copy`. The cache conflict kernel still differs by 88 cycles.

Run `pipeline_monitor.py` on the prepared test tree before simulation.
Then run `sq_trace.py WORK NAME ...` after `pipeline_trace.py`. The
`.transfers.csv` rows record enqueue into the committed queue, the
offer and acceptance at the buffer, and credits returned to the current
scalar SQ. Each output mask is relative to its 16-byte sector.
Vector stores and data surviving a redirect can drain without returning
a scalar credit. The port SQ mask excludes bytes supplied through the
committed queue bypass. Its pointer counts scalar releases since the
most recent flush. Stock pointers and vector traffic use different
accounting, so compare the associated accesses as well as the counts.

## LMUL overlap and partial forwarding, December 26

Hardware `f9c4ebbf` uses LiveHD `ae120c54f`. All 18 images in the
[span table](overlap-summary.csv) agree on expanded guest PCs and
signature bytes through the first breakpoint. The [prefix comparison](overlap-prefix.csv)
checks up to 128 instructions per program. The stage tables count from
first decode. The span table counts first through last retirement, inclusive.

* [vgroup](overlap-vgroup.execute.csv) spans 81 cycles on stock and 87
  on Pyrope, previously 90. Both LMUL8 moves use VFEX0 in cycles 49–64.
  The [dependent add](overlap-vgroup.vfex.csv) starts on VFEX1 at 58
  instead of 69. Both cores issue its final two parts at 65. Three
  parts issue in cycles 62–64 on stock and 61–63 on Pyrope. Stock
  expands the groups before ROB enqueue. Pyrope dispatches one
  instruction and expands it in the vector queue.
* [Replay128](overlap-replay128.execute.csv) spans 299 and 276 cycles,
  previously 299 and 224. The first unequal retirement is instruction
  7 at 61 and 63. At instruction 17 the [load of 0x80000410](overlap-replay128.sq.csv)
  requests mask 0xf. Both queues select 0xc and reject a partial
  youngest match among multiple stores. The reference reaches SQ
  pointer 6 at 75, retries in S2 at 79 and retires at 82. The port
  reaches those points at 77, 81 and 84. Both now take 19 cycles
  after instruction 16. Later recoveries still differ. Instructions
  102–103 dispatch together at 218 on stock and at 186 and 229 on
  the port. Their retirement gap is 2 and 19 cycles respectively.
* [spair](overlap-spair.execute.csv) still spans 54 and 55 cycles.
  Its [pointer history](overlap-spair.sq.csv) separates physical
  dequeue from ROB retirement. The [lowpart](overlap-lowpart.sq.csv)
  and [partial](overlap-partial.execute.csv) images check an older
  halfword store alongside scalar and vector loads.
* [warm](overlap-warm.execute.csv) spans 106 and 80 cycles. Instruction
  11 is a fence. It dispatches at 73 and 41, and retires at 86 and
  72. The following store dispatches at 98 and 41. In the [load trace](overlap-warm.sq.csv)
  the later scalar load takes bytes 0 and 1 from that store on both
  cores, after different retry sequences.

Each `.sq.csv` contains pointer transitions and individual S2 attempts.
The reference includes scalar and vector load units. The port probe
covers scalar loads. The port reports the logical dequeue count since
the last flush. Stock reports the physical pointer index. Epochs can
differ after redirects. Masks are relative to a 16-byte sector. Cause
is the selected replay bit, including 0x2 for an unsafe multiple match.
A missing reference S3 queue write leaves the cause blank. Do not align
attempts by ordinal, or use memory observations as proof of retirement.

Rebuild the probe and run from the xs directory with the pinned clean
checkout. The two invocations use the same hardware.

```sh
python3 -B sim2/ipc/pipeline_probe.py "$NOOP_HOME/build/verilator-compile" "$PROBE"
export EMU="$PROBE/emu" PIPELINE=1
bash sim2/ipc/check.sh vrenameMove copy counter dependent replay128 specChain hot conflict spair vgroup
bash sim2/ipc/check.sh s2s s2v v2s v2v mixed lowpart partial warm
```

## Vector execution, grouped retirement and store pairing, December 26

For hardware `a72deb42`, the [whole-program spans](retire-summary.csv)
run from first through last retirement, inclusive. The [prefix comparison](retire-prefix.csv)
and stage tables use first decode as cycle zero on each core. The counter
and dependent loops still agree on retirement through instruction 128.
Eight paired execute cycles differ in dependent.

* [vrenameMove](retire-vrenameMove.execute.csv) spans 126 cycles on
  XiangShan and 127 on Pyrope, down from 163. The first six
  [vector executions](retire-vrenameMove.vfex.csv) agree in both cycle
  and lane. Both cores retire the initial configuration at cycle 46.
  Instruction 6 executes on VFEX0 at 49 on both, then retires at 54
  and 51. The original `vid.v` image still has no complete stock run.
* [vgroup](retire-vgroup.execute.csv) spans 81 and 90 cycles. All eight
  [parts](retire-vgroup.vfex.csv) of the first LMUL8 move execute on
  VFEX0 in cycles 49 through 56. The second move starts at 57 and 59.
  XiangShan starts the dependent add on another lane at 58. Pyrope
  waits for the complete group and begins at 69. The program also
  branches over a destination write and checks LMUL4 and LMUL2 results.
* [spair](retire-spair.execute.csv) spans 54 and 55 cycles and checks
  32 bytes after overlapping byte, halfword, word and doubleword stores.
  Both cores retire the first six stores in pairs on consecutive cycles.
  The pairs retire at 14–16 and 13–15. The next two loads retire at
  61 and 63. The first breakpoint was at 8317 in a run through 8340.
  The replay command stops one cycle after that breakpoint.
* [Copy](retire-copy.execute.csv) spans 78 and 84 cycles, down from 89
  on Pyrope. Instruction 8 executes at cycle 8 on both and retires at
  23 and 22. [specChain](retire-specChain.execute.csv) spans 87 and 102.
  [Replay128](retire-replay128.execute.csv) moved farther apart, from
  299 and 233 to 299 and 224. The first retirement difference is still
  instruction 7 at cycles 61 and 63. At instruction 17 the partial-overlap
  load takes 19 cycles since the previous retirement on XiangShan and
  10 on Pyrope.

The vector probe records each execution associated with the same ROB
identity through retirement. Multiple enqueue lanes can share one
instruction. The stage table leaves ambiguous executions empty and the
parts table preserves individual events without assuming issue order.
The earlier vrenameMove and specChain probe came from an experimental
build directory. Repeating both with a fresh probe on unmodified
`d42c05513` reproduced their decoded reference traces byte for byte.
The grouped test uses only the unmodified reference.

```sh
python3 -B sim2/ipc/pipeline_probe.py "$NOOP_HOME/build/verilator-compile" "$PROBE"
PIPELINE=1 EMU="$PROBE/emu" bash sim2/ipc/check.sh vrenameMove vgroup spair specChain copy counter dependent replay128 hot conflict
```

## Vector rename and store dequeue, December 26

Hardware `5d70d4fc` and LiveHD `ae120c54f` use the pinned stock traces
for the same seven kernels as the split-load run. The [span table](rename-span.csv)
counts cycles from the first guest retirement through the last, inclusive. The
[prefix table](rename-prefix.csv) and [per-instruction stages](rename-instructions.csv)
use the same origin on each core. Missing execution observations stay
unpaired.

* Counter and dependent agree on relative retirement cycles through
  instruction 128. Eight paired execution cycles differ in dependent.
* In copy, instruction 8 at `0x8000001c` executes on ALU0 at relative
  cycle 8 on both cores. It retires at cycle 23 on stock and cycle 22
  on the port. The whole loop spans 78 and 89 cycles.
* [Replay128](rename-replay128.csv) still differs at instruction 7. The
  first partial-overlap load at instruction 17 has a retirement gap of
  19 cycles on stock and 10 on the port. The span changes from 225 to
  233 cycles on the port. Stock spans 299. [Execution](rename-replay128.execute.csv)
  and [wakeups](rename-replay128.wakeup.csv) show the replay attempts.
* In [pages](rename-pages.csv) the load at event 97 now retires in
  the same cycle as its preceding store on both cores. The preceding
  vector load at event 86 still waits 51 cycles on stock and 27 on the
  port. Of 124 events, 55 gaps differ and the port ends 29 cycles earlier
  relative to the first event.

### Vector dependency chain

The stock trace for [vrename](vrename-cutoff.csv) stops after five guest
instructions. It retires `vsetivli` at cycle 8284. The next instruction
is `vid.v v1` at `0x80000014`. No later guest instruction retires
through cycle 8620. Pyrope retires 55. This is an incomplete comparison
and contributes no IPC measurement.

[The second image](../../programs/ipc/vrenameMove.S) replaces only that
index operation with `vmv.v.i v1, 0` and has its own expected result.
Both systems retire the same [55 guest instructions](vrenameMove.csv)
and produce the expected 64 bytes across four stores. Stock takes 126
cycles and Pyrope takes 163. The first unequal gap is at `vsetivli`,
19 cycles on stock and 20 on Pyrope. The first six instructions after
setup retire together on stock at 8292. They retire between 8295 and
8304 on Pyrope. The four stores retire at 8370, 8371, 8371 and 8372 on
stock and at 8400, 8406, 8409 and 8412 on Pyrope.

The [pipeline trace](vrenameMove.execute.csv) uses first decode as
cycle zero. Both cores decode instructions 5 through 11 at cycle 38,
rename them at 39 and dispatch them at 40. The cycle difference in
that group therefore arises after dispatch. The integer instruction
at position 8 executes on ALU3 at 45 on stock and 44 on Pyrope, then
retires at 54 and 57 respectively. The integer probes leave 32 execution
pairs unobserved, including vector operations.

Run `PIPELINE=1 EMU="$PROBE/emu" bash sim2/ipc/check.sh vrenameMove`
with the pinned stock pipeline probe.
The stop limit is one cycle past the first breakpoint. Running the
same command with `vrename` intentionally reports an incomplete trace.

## Split access and translation timing, December 26

Hardware `8d4741d6` uses the same seven images and archived stock traces
as the [preceding runs](wakeup.csv). The [new comparison](split-wakeup.csv)
toggles `specWake` with speculative translation enabled in both runs.
[Relative timing](split-prefix.csv) compares the first 128 retirements
or all 51 in specChain. The counter and dependent kernels agree on all
128 relative retirement times. In replay128, only seven agree.

* [Retirement and cache events](split-replay128.csv) show the first
  different gap at instruction 7, 46 cycles in stock and 48 in Pyrope.
  Instruction 27 at `0x80000068` waits 25 cycles in stock and nine
  in Pyrope. Instruction 76 is a store crossing a line. Its gap is now
  zero in both cores.
* [Execution](split-replay128.execute.csv) first differs at instruction
  9, 60 cycles from first decode in stock and 61 in Pyrope. The
  [attempt log](split-replay128.wakeup.csv) records a revoked execution
  at 8251 followed by execution at 8301 and retirement at 8303. Five
  of twelve tracked attempts were canceled.
* The [pages trace](split-pages.csv) spans 124 events, including traps.
  The gap at vector load 86 is 51 cycles in stock and 27 in Pyrope.
  Scalar load 97 crosses a page and takes 27 cycles against zero in
  stock. The net drift is three cycles, with 57 unequal gaps.

Use the commands below with this hardware revision to regenerate the
wake comparison. The stock traces come from the pinned emulator.
Native LiveHD and Verilator checking the same Pyrope hardware is a
separate simulator consistency test.

## Load cancellation and replay, December 26

[Wakeup comparisons](wakeup.csv) use the same guest image and stock
DiffTest stream in each pair. The cycle spans exclude boot and run from
the first through the last guest retirement. Counts include only
speculative integer execution attempts tied to a committed dispatch.
FP and memory cancellations have separate event flags.

Run with the instrumented stock emulator described below. Repeat with
`LOAD_WAKE=0` to wait for scalar load writeback. For the privileged
`pages` test use `LOAD_TLB=0` to disable speculative translation.

```sh
PIPELINE=1 EMU="$PROBE/emu" bash sim2/ipc/check.sh specChain copy dependent hot conflict counter replay128
python3 -B sim2/ipc/wakeup.py "$ENABLED_RUN" "$DISABLED_RUN"
```

Each `*.wakeup.csv` records the consumer's PC, physical slot, issue lane
and cycles for dispatch, the attempt at the execution input, successful
execution and retirement. The monitor reports canceled attempts separately
from EXEC. For example, [instruction 12](specChain.wakeup.csv) at
`0x80000024` reached the branch pipe at 8284 and 8288 without a usable
operand. It executed at 8299 and retired at 8301. An attempt with no
matching committed dispatch is excluded. Blank execution fields in the
[comparison](specChain.execute.csv) indicate that no unique execution was
identified. Instruction 9 is the first paired integer execution difference,
55 cycles after first decode in stock and 53 in Pyrope.

On the translated [page test](spec-pages.csv), the scalar load following
the vector store now waits for visibility after starting translation. An
intermediate version canceled 14 redundant attempts during the older
vector load. The final trace has none in that interval. The first
divergence attributable to speculative translation occurs at event 86,
where the gap changes from 71 to 64 cycles against 51 in stock. The
cross-page scalar load at event 97 still passes through the ordered
split-access pipeline. Its gap is 40 cycles against zero in stock.
Across all 124 events, the final drift increases from 79 cycles with
ordered translation to 99 cycles with speculation. The other three
privileged programs have unchanged aggregate timing.

## Privileged and store timing, December 26

The [pages](pages-timing.csv), [nestedvm](nestedvm-timing.csv),
[privilege](privilege-timing.csv) and [softirq](softirq-timing.csv)
streams pair instructions by dynamic ordinal after checking every PC and
cause against the pinned DefaultConfig DiffTest logs. There are 343
commits and 23 traps including interrupts. Fused stock groups expand
to individual rows at the same cycle. An interrupt has no committed
instruction at the interrupted PC. Rows include handler visits through
the final breakpoint. The [earlier runs](pre-store-miss/) used the same
programs before changing PMP restarts and outstanding stores.

The first guest instruction retires at 8246 on stock and 8249 in
Pyrope. Each gap measures cycles since the preceding row. Gap delta
is Pyrope minus stock. Drift is the cumulative gap delta after removing
the first-cycle offset. Event columns summarize observations after the
previous row through this row, counting simultaneous retirements once.
These observations may include younger requests. They do not identify
which instruction owns each event.

The [gap summary](trap-gaps.csv) compares each program before and after the changes. The two error columns count cycles.

| Guest | Differing gaps | Sum of absolute gap errors | Final drift |
|---|---:|---:|---:|
| pages | 56 → 57 | 803 → 471 | 379 → 79 |
| nestedvm | 40 → 39 | 435 → 410 | -121 → -178 |
| privilege | 89 → 88 | 603 → 597 | -193 → -203 |
| softirq | 16 → 16 | 62 → 62 | -28 → -28 |

Across all four streams, the sum of absolute gap errors went from
1903 to 1540 cycles. The number of differing gaps went from
201 to 200. A faster result can increase the distance
from XiangShan. In nestedvm the first disagreement moved from row six
to row eight. The final drift grew in magnitude as the store fence
retired earlier.

* At 0x800000e0 in pages, the fence.i interval was 332 cycles with
  serial drains, 147 with tagged retries and 76 with stores merged at
  refill. The reference interval is 91. All six line fills are still
  required.
* The vector store at 0x40000164 crosses a page boundary. Its interval
  changed from 133 to 69 cycles against seven on stock. The next
  vector load takes 71 cycles against 51. Moving a stall later can
  improve one row while leaving the pair far apart.
* The translated fetch at 0x40000140 and the instruction following
  a write to hstatus at 0x80000078 in nestedvm need closer inspection. The access
  fault at 0x80000018 in privilege takes 17 cycles versus 78 on stock.
  The software interrupt and breakpoint also arrive early.

Regenerate the totals with
`python3 -B sim2/ipc/trap_gaps.py sim2/ipc/pre-store-miss sim2/ipc`.
The script rejects reordered PCs, changed reference cycles and
inconsistent deltas before computing totals.

The separate [drain guest](../../programs/drain.S) has
[29 retirements](drain.csv) and [cycle events](drain.events.csv).
It spans 122 cycles in stock and 111 in the port. The first difference
is at 0x8000000a, five cycles versus four. The fence gap at 0x80000032
is 85 versus 78, followed by the first load at 0x80000036 with 24
versus 11. The emulator stops one cycle after the breakpoint. A longer
run enters the uninitialized trap vector and reports a double trap.
The comparison uses a fresh run stopped at the first breakpoint.

```bash
# Run from xs. Set NOOP_HOME, EMU and LHD as for the other IPC tests.
for guest in privilege nestedvm pages softirq drain; do
  LLVM_MC=llvm-mc-19 bash sim2/ipc/check.sh "$guest"
done
```

The four exception tests write both a probe summary and a timing CSV.
Omit LLVM_MC to retain only raw instruction encodings. To replay the
checks on saved input and output files, use the work path printed by
the driver.

```bash
python3 -B sim2/ipc/trap_trace.py "$work" pages \
  --timeline pages-timing.csv --llvm-mc llvm-mc-19
```

### Independent simulation checks

LiveHD and Verilator agreed on the Pyrope edge traces for vfixed,
vscale, machineReservation, machineTriggers, counter and copy at the
first checkpoint (51,818 edges, 621 retirements). After integrating
store misses, drain and copy agreed over 16,829 edges and 194
retirements. Both comparisons used the same hardware on the two
simulators.

The vector arithmetic guests pass Pyrope and QEMU signatures at VLEN
128 and 256. The stock Verilator/NEMU comparison still stops on
vfixed after six guest instructions through 0x80000014. On vscale,
DiffTest reports a v1 upper-half mismatch at cycle 8318 after the
initial partial-width load. A diagnostic with VL 16 and both halves
initialized advanced past that load and the first two shifts, then
reported a mismatch in both halves of v5 at vssra.vx at 0x8000005a.
The diagnostic changed the input and is excluded from IPC and signature
counts. The reference mismatch remains unresolved.

## Executing the reset stub

On `chaos`, the direct guest reset skips six firmware instructions.
The stock trace shows those six retirements in ROB slots 0 through 5.
The first eight guest instructions compress into entry 6, instructions
9–14 enter slot 7, and 15–16 enter slot 8. The last two groups straddle
an eight-entry commit row. Starting at slot 0 instead lets both groups
retire together. The [three-way comparison](chaos-reset.csv) uses the same
reference, guest image and cycle origin for each run.

| Guest instructions | Stock commit | Direct reset | Empty ROB at 6 | Firmware executed |
|---|---:|---:|---:|---:|
| 1–8 | 10 | 10 | 10 | 10 |
| 9–14 | 20 | 19 | 20 | 20 |
| 15–16 | 21 | 19 | 21 | 21 |

Instruction 9 at `0x80000020` decodes at 1, renames at 2, dispatches at 3
and executes at 9 on both cores in all three runs. Moving the empty ROB
alone reproduces this retirement effect. Executing the firmware from
reset independently reproduces it with unmodified ROB reset values.

To repeat the experiment, replace `--boot-reference "$REF"` below with
`--boot-rom "$REF"`. The [simulation fixture](boot_rom.py) verifies
the six instruction words in each reference trace, serves one uncached
word at a time at `0x10000000`, and checks the retired prefix before
guest comparison. The backend executes the CSR writes and jump.
The stub's first instruction sets NMIE. CSR reads and writes of mnstatus
passed eight cycles of bounded comparison with trap and return inputs
inactive. This check excludes RNMI entry and return. The simulated ROM
does not reproduce SimTop bus latency.

The [firmware run](firmware-execute.csv) matched all 10,332 guest PCs
and checked signatures on 16 programs. In the [128-instruction suite](firmware-prefix.csv),
only `counter` meets both timing goals. See the [individual stages](firmware-instructions.csv).
On `chaos`, the first dispatch difference is at 64. Execute and retire
agree through 79, counting two moves eliminated on both sides. Branch
79 at `0x80000048` reaches the correct next PC on both cores, but the
next decode takes three cycles on stock and two on Pyrope. Instruction
80 executes at 135/134 and retires at 148/147. On `widealu`, the refill
of `0x80000080` arrives 12 cycles later relative to guest entry. The
first execution and retirement differences are both at instruction 33.
These results keep the effect of actually executing firmware separate
from the earlier ROB-only alignment experiment.


## Predictor decisions and the 128-instruction goal

The [firmware-aligned results](boot-prefix.csv) and [normal reset results](timing-prefix.csv)
check the first 128 retirements of each of 14 workloads. The
[per-instruction data](boot-instructions.csv) covers all 1,792 aligned
retirements, including missing execution measurements. Each workload
uses its own first guest decode as cycle zero on each core.

The original `calls` and `replay` stop after 125 and 19 retirements.
`calls128` runs 16 pairs of calls. `replay128` repeats the original
store, divide, load and forwarding sequence seven times before the
breakpoint. They retire 165 and 133 instructions. All four versions
are in the full-run [aligned pipeline](boot-pipeline.csv) and
[execution summary](boot-execute.csv), with [normal reset pipeline](timing-pipeline.csv)
and [execution summary](timing-execute.csv) for comparison.
Both reset modes matched all 10,332 architectural retirement PCs
and the checked signatures across these 16 runs.

Three aligned workloads meet the 128-instruction goal, `widealu`,
`counter` and `chaos`. The first two pass with normal reset.
`dependent` matches all 128 commits but differs on eight execution
cycles starting at instruction 93. Across the aligned suite, 717
commits and 712 integer execution cycles match. Both sides eliminate
38 moves, and 241 instructions have no unambiguous execution pair.

### Tracing chaos

The [predictor trace](chaos-predictor.csv), [branch successors](chaos-branches.csv)
and [instruction timing](chaos-timing.csv) use the aligned run. The
table reports cycles since first guest decode in XiangShan/Pyrope order.

| Instruction | PC | Decode | Execute | Native commit |
|---:|---|---:|---:|---:|
| 32 | 0x80000018 | 65/65 | 71/71 | 80/80 |
| 54 | 0x80000040 | 93/93 | 99/99 | 102/102 |
| 80 | 0x80000018 | 129/129 | 135/135 | 148/148 |
| 148 | 0x80000018 | 222/221 | 228/227 | 241/236 |

* At instruction 32 the S2 prediction changes a fall-through to a jump
  back to 0x80000018. Steering the independent predictor on the queued
  fast result avoids restarting the same lookup again at FTQ correction.
* An accepted FTQ misprediction has priority over micro-BTB fast training.
  Main BTB counter writes now wait behind reads to the same bank.
  Entry updates use separate per-way buffers with arbitration for
  replacement snapshots. Pyrope still uses saved displacement data
  for victim selection. Full victim-buffer behavior is unverified.
* At instruction 80, S2 selects fall-through to 0x80000040. S3 reverses
  it to 0x80000044. The FTQ must wait for the replacement way lookup
  even when it has saved the packet. An IFU repair already has the bytes.
  The [FTQ regression](../ftq.prp) exercises both cases.

Of 480 dynamic branches, 91 have different first decoded successors,
down from 95 before the changes. All 160 observations at 0x80000048
agree. Earlier stages and wrong paths still differ. For example, at instruction
16 Pyrope decodes a speculative 0x80000040 before the correct 0x80000044.
The correct successor appears after 22 cycles in both traces. Aligned
execution and retirement agree through instruction 147. With normal
reset, instruction 9 is the first commit mismatch at 20/19. The stock
firmware places those operations across a commit bank boundary.


### Reproduce the 128-instruction check

Build the probe from the pinned stock DefaultConfig Verilator objects.
Use a fresh directory for each simulation. The shell script compares
normal reset against the reference and keeps the logs in the printed
work directory. Set `CHECK_TIMING=1` to make a timing mismatch, missing
sample or short run return a nonzero status after reporting coverage.

```sh
python3 sim2/ipc/predictor_probe.py "$NOOP_HOME/build/verilator-compile" "$PROBE"
EMU="$PROBE/emu" PREDICTOR=1 bash sim2/ipc/check.sh
```

For the firmware-aligned comparison, point `REF` at those logs. The
two original short workloads can still be run by name.
The monitor checks the contiguous firmware prefix, then starts the
empty ROB at that slot in the simulation copy. Slot 6 is the observed
value. This aligns commit banks only. Firmware predictor state and
other microarchitectural state can still differ.

```sh
set -- widealu chaos poison calls128 nested pattern recurse counter copy dependent hot conflict throughput replay128
python3 sim2/ipc/prepare.py "$WORK" "$@"
python3 sim2/ipc/pipeline_monitor.py "$WORK" --predictor --boot-reference "$REF"
python3 sim2/ipc/cache_monitor.py "$WORK"
lhd sim "$WORK/xs/sim2/ipc/Monitor.prp" --workdir "$WORK/monitor" \
  --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true \
  --diag-fmt pretty >"$WORK/run" 2>&1
python3 sim2/ipc/pipeline_trace.py "$WORK" "$REF" "$@"
python3 sim2/ipc/execution_trace.py "$WORK" "$@"
python3 sim2/ipc/predictor_trace.py "$WORK" "$@"
python3 sim2/ipc/branch_timing.py "$WORK" chaos
python3 sim2/ipc/instruction_timing.py "$WORK/chaos.execute.csv" --start 1 --count 128
python3 sim2/ipc/prefix_timing.py "$WORK" "$@" --check
```

The cycle origin is the first guest decode on each core. Execution
is a transfer to an integer execution unit. The native XiangShan ROB
commit bit is checked at the DiffTest timestamp minus four cycles.
An eliminated move has no execution cycle. It counts as covered only
if both dispatch probes identify the elimination. Unpaired transfers,
including memory operations without an integer execution event, stay
visible and prevent a full match.

Each `*.predictor.csv` runs from the first guest prediction through
the last checked native retirement on that core. Addresses are bytes.
`lookup` is Pyrope prediction production and `s1` is consumption.
RTL `kill` marks a younger transfer canceled by a flush. `train` is
the RTL main BTB T1 lane or a Pyrope FTQ offer, which can be held.
The RTL direction masks index ways and the Pyrope masks index parcel
positions. Compare the selected direction, position and target. A
speculative PC can recur, so these rows are ordered by cycle and kept
separate from the dynamic instruction numbers. The branch CSV uses
unique decode anchors and includes wrong-path successors.


The [dispatch checks](../reference/dispatch-lec.csv) compose the two
combinational ranking stages from MinimalConfig `Dispatch.sv` across
the sort register. Run `python3 sim2/reference/dispatch_lec.py "$OUT"
--small "$MINIMAL_RTL" --budget 120 --timeout 330`. All 36 selection
bits are compared, including ties. The largest check covers each
occupancy from 0 to 20 and all two-bit arrival counts. It leaves the
source of the counts, pipeline handshakes and issue selection outside
the proof.

## Rename snapshots and memory transactions

The [pipeline spans](transactions-pipeline.csv) and
[execution differences](transactions-execute.csv) compare all 14 programs
against the same pinned DefaultConfig retirement traces. All 10,034
retired PCs match. Two records still lack complete stage information.

| Changed first-to-last retirement span in cycles | Stock | Before | After |
|---|---:|---:|---:|
| chaos | 3,882 | 3,850 | 3,790 |
| pattern | 565 | 572 | 573 |
| recurse | 419 | 392 | 395 |
| dependent | 271 | 283 | 284 |
| hot | 299 | 325 | 326 |
| conflict | 1,018 | 990 | 991 |

Separate runs of those six programs and `copy` isolated the changes
to the rename buffer. With the earlier rename logic, the new memory
logic reproduced all seven previous spans. With the earlier memory
logic, the new rename buffer reproduced the new spans. The integrated
system uses single-request store service. These programs do not measure
the throughput of the new tagged interface.

In `chaos` the first changed instruction is 17 at PC 0x80000044.
Relative to first decode, the earlier port matched stock at decode,
execution and retirement (23, 29 and 36). Each moved one cycle later.
The final span is shorter. The difference accumulates in both directions,
with the largest retirement gap changes at instructions 1,760 and
1,785 at 0x80000038. The mismatch with stock grew from 32 to 92 cycles.

The first provisional redirect and flush are unchanged at cycles 5 and
9 relative to first retirement. The next decode pulse after that flush
moves from 13 to 14. The provisional redirect and flush before
retirement 17 then move from 22 and 26 to 23 and 27. Over the full trace,
`provisional` events fall from 197 to 190 and `flush` events from 158
to 154, while `fetchRedirect` events rise from 242 to 283. These event
counts include speculative activity. To trace the changing control flow,
compare predictor updates around retirement 69 where the new trace has
a fetch redirect at cycle 107.

## Connected ROB recovery and load replay

[Pipeline spans](connected-pipeline.csv) and [execution differences](connected-execute.csv)
use the same 14 programs and pinned DefaultConfig traces as the nested
call checkpoint. All 10,034 retirement PCs agree. Stage matching covers
10,032 instructions, with one incomplete record each in `throughput`
and `replay`.

| First-to-last retirement span in cycles | Stock | Before | After |
|---|---:|---:|---:|
| copy | 78 | 91 | 92 |
| dependent | 271 | 284 | 283 |
| chaos | 3,882 | 3,850 | 3,850 |

The other 11 spans are unchanged. In separate runs of these three
programs, changing only the ROB reproduced both shifts. Changing only
replay reproduced the previous spans. Counting both destinations of
a compressed pair after flushing its second half had shortened the
intermediate `chaos` span to 3,782 cycles. Trimming the count restored
the prior span.

Relative to first decode, the first changed retirement in `copy` is
instruction 107 at PC 0x80000018, from cycle 89 to 90 versus stock 85.
In `dependent` the first retirement moved from 14 to 15, matching
stock. The shorter span comes from this later start. The observed
decode, dispatch and integer execution cycles are unchanged in both
programs relative to the preceding port.

## Nested calls and exclusive LLC ownership

[Pipeline spans](coherence-pipeline.csv) and [execution differences](coherence-execute.csv)
compare the same 14 programs to the pinned DefaultConfig Verilator
traces. All 10,034 retirement PCs agree. The first 16 nested instructions
now match at decode and retirement. At instruction 17, PC 0x80000032,
the stock and Pyrope cycles relative to first decode are 106/108 at
decode, 112/114 at execution and 118/120 at retirement. Dispatch already
differs at instruction 5. The next two large jumps in decode skew are
at instructions 33 and 43, on opposite paths out of 0x8000002a.

| First-to-last retirement span in cycles | Stock | Previous Pyrope | Current Pyrope |
|---|---:|---:|---:|
| calls | 181 | 174 | 196 |
| nested | 230 | 283 | 284 |
| recurse | 419 | 411 | 392 |

Whole-loop agreement worsened on these three kernels. The other eleven
spans are unchanged. The main BTB now chooses a victim from the live
LRU state, since two resolutions can share the same stale prediction
snapshot. S3 fast training sees the original taken bit. A repaired
direct jump or return trains only after IFU acceptance and writeback.
The corrected stream waits for that feedback. This keeps a younger
wrong-path return at 0x80000032 from training across a squash.
ROB recovery can finish on the final row with no rename destinations.
Beyond the inspected retirement window the model conservatively assumes
rename work remains.

The private cache monitor includes the training event in the high bits
of the control-flow word. Bits 72 and 73 give valid and misprediction,
74–81 the low address byte, 82–87 the parcel position, 88 the direction
and 89–92 the branch attribute.

### OpenLLC ownership and verification

The single-client path now moves clean and dirty victims from CoupledL2
into the outer cache. A hit returns the dirty bit with the payload and
removes the local copy. A client-directory conflict recalls the old line
through SourceB. A probe between a dirty hit and installation takes the
in-flight data and cancels delivery to the requester. The default four
slices each have 8,192 sets of 16 local ways and 2,048 sets of 10 client
ways. The local response delay is configurable. Its six-cycle default
still needs calibration against a warm stock trace.

Run these checks in `sim2/reference` with the stock RTL and environment
described below.

```sh
python3 frontend_hierarchy.py ownership LruStateGen RobWalkControl LlcLocal LlcClients LlcTransition LlcDispatch LlcLfsrStep MaxPeriodFibonacciLFSR_2 --rtl "$RTL" --jobs 6 --bound 32 --budget 90 --timeout 420
```

The first seven comparisons proved the following functions for all inputs
at each boundary.

- Main BTB four-way LRU selection and update
- ROB walk enable and next state, given the final-row and consumer signals
- Both directory way selections and local PLRU update, given per-way
  tag comparisons and valid bits
- S3 ownership, dirty and stash updates, then S4 data source, client
  replacement, dirty drain and memory request decisions
- The 16-bit client replacement generator's next state

The last comparison checked the clocked generator for 32 cycles from
reset. The cuts leave SRAM contents, queue timing, tag construction and
the end-to-end protocol outside the proof. The integrated core models
one requesting node. Full CHI flow control, multiple clients and DRAM
scheduling remain open.

`../llcDirectory.prp` exercises both clean and dirty releases, reuse,
dirty replacement, snoops before and after installation, and a blocked
client recall with no L2 replacement pressure. `../llc.prp` and the
[cold trace](llc-events.csv) still check the original refill timing.
The [previous checkpoint](llc-pipeline.csv) below documents the initial
cold-read model.

## L2 arbitration, OpenLLC reads and return prediction

[Pipeline spans](llc-pipeline.csv) and [execution differences](llc-execute.csv)
use the same 14 binaries and pinned DefaultConfig as the preceding checkpoint.
All 10,034 retirement PCs matched. Each span runs from the first guest
retirement through the last. The execution file aligns on first decode and
compares uniquely paired integer operations.

- On widealu, the first ten refills agree on order and spacing in the
  integrated cores. The first unequal integer execution time moved from
  instruction 20 to 38 and the first unequal retirement from 17 to 41.
  Instruction 41 retires at +29/+28 (stock/Pyrope). The first decode
  difference is now instruction 152, +70/+51. Spans are 771/761 cycles.
- On calls, IFU repair now cancels speculative misses through the FTQ
  redirect path. The first call target at 0x80000030 decodes at +33/+33,
  executes at +39/+39 and retires at +45/+45. The return destination at
  instruction 8 executes at +55/+55 but retires at +61/+57. The second
  call target decodes at +67/+51. Spans are 181/174, previously 181/141.
- Nested calls regressed from 230/261 to 230/283. The first unequal
  retirement is instruction 9, +62/+58. Replay also regressed from
  75/72 to 75/67. Copy remains 78/91. These differences preclude
  an IPC equivalence claim.

### Reproduce the arbitration checks

The [cold trace](llc-events.csv) records the first ten lines of widealu.
Build the stock emulator with `llc_probe.py` in place of `frontend_probe.py`
and run `python3 llc_trace.py widealu.log`. Pass the pipeline trace file
`widealu.events.csv` as a second argument to check both cores against
the stock order and spacing. The probe requires the stock
four-slice hierarchy. It reads the row of a new transaction from the
allocated buffer slot on the following edge. This decoder assumes distinct
cold sets within the three observed slots per bank. For a Pyrope trace, run
`cache_monitor.py` on the private build directory after `pipeline_monitor.py`
and before simulation. The BUS record carries the kernel, clock, packed
cache signals and packed control-flow signals.

In `../llc.prp`, `llc.cold` replays arrivals at the LLC. The second test
`outerRead.cold` starts with the original ten L2 input transfers. Both use
SimTop tick 50 as the first sweep edge. The L2 chooses slots while its
1,024 rows reset. At tick 1077, slot zero is still eligible on the
dequeue edge. Its duplicate selection is canceled on the following
edge. The two-level arbiter selects slot two ahead of slot one. A
four-credit link carries the shared request stream to OpenLLC.

After the 8,192-row LLC sweep, TXREQ dispatch starts at 8246. The model
uses 28 cycles from dispatch to L2 response, followed by the L2 refill
and I-side grant stages. The observed first ten fills are 0, 5, 6, 7, 4,
1, 2, 3, 8, 9 at ticks 8283 through 8310, every three cycles.
The replay checks every cycle, including gaps. This checkpoint only covered cold reads.

### Reproduce the bounded checks

Run in `sim2/reference` with the same environment as below.

```sh
python3 frontend_hierarchy.py reads TwoLevelRRArbiter_18 TwoLevelRRArbiter_45 FastArbiter_116 FastArbiter_118 FastArbiter_119 RequestBuffer_4 --rtl "$RTL" --jobs 6 --bound 5 --budget 200 --timeout 420
python3 frontend_hierarchy.py micro MicroRas --rtl "$RTL" --bound 6 --budget 200 --timeout 420
python3 frontend_hierarchy.py main RasStack Ras --rtl "$RTL" --bound 2 --budget 120 --timeout 390
python3 frontend_hierarchy.py returns BpuReturns FrontendReturns --rtl "$RTL" --bound 3 --budget 200 --timeout 420
```

All six read-path blocks passed through five cycles. These swaps compare
complete port payloads. They do not prove the entire read path.
MicroRas passed six cycles. Verilator replay reproduced two RasStack
counterexamples involving the forwarded address and near-full flag.
Both replays pass after separating the bypass from the delayed queue
write. RasStack and its Ras wrapper passed two cycles. Longer main
stack checks timed out. The wide adapter saves FTQ checkpoints and
replays the surviving operation on repair. `../returns.prp` exercises
a redirect that keeps the call while undoing a younger pop.

FrontendReturns passed three cycles with MicroRas, FallThroughPredictor,
PrefetchQueue and IfuUncacheUnit replaced simultaneously. The surrounding
frontend is stock RTL. BpuReturns also passed three cycles. Adding Ras
in BpuStack or FrontendStack, or adding the two decode replacements in
FrontendInstructions, exhausted the checking budget. All three outcomes
are inconclusive.


## Cache refill and redirect recovery

[Retirement spans](frontend-pipeline.csv) and [first differences](frontend-execute.csv)
compare 14 identical images with stock DefaultConfig at
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`. All 10,034 dynamic PCs matched.
Timing is relative to first guest decode, in XiangShan/Pyrope order. These
are simulations of the two cores. The LEC experiments below substitute
selected modules in the native frontend and cover a different boundary.

* On counter, the first redirect reaches decode at +17 on both machines.
  Execution and retirement agree through instruction 10. Instruction 11
  decodes at 36/38, executes at 42/44 and retires at 45/47.
* On widealu, instruction 17 at 0x80000040 decodes at 15/3 and retires
  at 23/11. This moved the first retirement on the second line one clock
  closer. The main discrepancy is already visible before I-cache refill.
* On calls, the initial JAL group now retires at 13/13. The first target
  at 0x80000030 still decodes at 33/17. Its fetch spans two cache lines.
  Native repair at +0 and redirects at +1 and +9 precede the second
  line refill at +29. The complete retirement span regressed from
  180 to 141 against 181 native. Branch and refill timing still interact.

### Reproduce the cold-line trace

Build the stock emulator with `frontend_probe.py` using the same two
arguments as `pipeline_probe.py`. Capture the four stderr logs, then run
`python3 frontend_trace.py widealu.log calls.log counter.log copy.log --through 35`.
[Native events](frontend-events.csv) report byte addresses for accepted
prefetch (p0) and demand (m0) stages, the FTQ redirect input (back), and
set numbers for victim selection and refill. AXI ar_present records a
new address presentation. It does not count handshakes.

For widealu the first two prefetches arrive one cycle apart. The outer AXI
port presents lines 0, 5, 6, 7, 4, 1, 2, 3, 8, 9 in that order. I-cache
fills follow the same order, three cycles apart. Line 0 fills at −4 and
line 1 at +11. Responses are at −3 and +12. The isolated Pyrope
`coldFill.ordering` regression in `../cacheTiming.prp` drives the first six
fills and reproduces both response times. Changing only the order to
sequential gives a three-cycle response gap. This isolates the effect of
the memory return order. It does not identify the upstream arbiter or
change the normal Pyrope memory model.

### Native frontend hierarchy

Run from xs with LHD pointing at the LiveHD executable, LIVEHD at its
checkout and RTL at the stock DefaultConfig Verilog directory. Each
command needs a fresh output directory.

```sh
cd sim2/reference
python3 frontend_hierarchy.py leaves FrontendLeaves --rtl "$RTL" --bound 3 --budget 1250 --timeout 640
python3 frontend_hierarchy.py joint Frontend --rtl "$RTL" --bound 4 --budget 90 --timeout 450
python3 frontend_hierarchy.py sample IBuffer ResolveQueue ICacheMainPipe ICachePrefetchPipe ICacheMissUnit --rtl "$RTL" --sample --budget 220
```

The driver retains native top-level pins and unmodified children. The
mixed frontend with FallThroughPredictor, PrefetchQueue and
IfuUncacheUnit replaced is proven through three cycles. LiveHD discharged
222 definitions including 210 by structural matching and eight via cache.
The BPU with the fall-through swap alone passed four cycles. The joint
experiment substitutes Ifu, IBuffer, ResolveQueue, PrefetchQueue,
ICacheMainPipe, ICachePrefetchPipe, ICacheMissUnit, ICacheReplacer and
FallThroughPredictor. Both sides pass Verilator lint. Joint LEC exhausted
the budget after discharging 184 of 196 definitions. Only one was a solver proof. Exit 2 means inconclusive, exit 1 indicates an error or
refutation. A sampled success is a test result only.

`frontend_replay.py sample/IBuffer old/IBuffer/lec/simfail_IBuffer.json replay`
replays an earlier witness with Verilator on every output before and after
each rising edge. Use flat swap cases with distinct reference and
implementation internals. Missing witness inputs default to zero.
Five witnesses were reproduced and corrected. One involved redirect
history over reset in ResolveQueue. Four involved IBuffer payloads on
invalid lanes, sparse bypass validity, wrapped capacity and the bank base
of the saved exception. The raw interface checks can violate the IFU
alignment and occupancy contracts. The directed regressions in
`../resolve.prp` and `../ibuffer.prp` exercise those cases separately
from legal traffic. Fresh LiveHD samples covered at least 2,048 vectors
per block in the sample command.

## Previous checkpoint on first execution and native retirement

[Before](execution-baseline.csv) and [after](execution.csv) use the same 14 images
and stock DefaultConfig at `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`.
The baseline is lhdsuite `d91d0b8b` with the diagnostic probes and a longer
chaos watchdog. Compare [baseline spans](execution-baseline-pipeline.csv)
and [current spans](execution-pipeline.csv) separately from instruction timing.

Each side starts at the first accepted guest decode. The notation
`7@0x80000010(23/24)` means dynamic instruction 7 executed at +23 in XS
and +24 in Pyrope. The initial instruction previously entered the ALU
at +6/+5 on every image. Registering the dispatch transfer to the issue
bank gives +6/+6. Native commit agrees for instruction 1 on ten images.
All 10,034 expanded retirement PCs agree. There are 9,613 comparable
integer execution events. A blank execution cycle covers eliminated moves,
other execution domains and ambiguous matches. It does not establish a
timing match. The first unequal execution is the first **paired** one.

| Image | First unequal execution | First unequal retirement | Earliest observation |
|---|---|---|---|
| [counter](counter.execute.csv) | 7 at 23/24 | 7 at 30/31 | The first target returns to decode at 17/18. |
| [copy](copy.execute.csv) | 13 at 25/31 | 8 at 23/22 | Pyrope retires the following add with the first load/store group. The next iteration reaches decode at 19/25. |
| [calls](calls.execute.csv) | 6 at 39/11 | 1 at 13/9 | The JAL goes to BJU1 in XS and ALU0 in Pyrope. Pyrope repairs the direct target in fetch. Target decode is 33/5. |
| widealu | 20 at 21/8 | 17 at 23/10 | The second line refills 15/3 cycles after the first. Its first instruction decodes at 15/2. |
| [replay](replay.execute.csv) | 9 at 60/66 | 7 at 61/67 | The first dependent load has already diverged at S2. |
| conflict | 16 at 120/121 | 15 at 122/123 | The second load takes one additional cycle to retry. |

The intermediate counter trace was especially diagnostic. XS eliminates
`addi x10,x0,0` at rename. Issuing it to an ALU in Pyrope delayed the
dependent increment and branch by one edge. The misprediction then
reached recovery after the older prefix could commit. With tag aliasing,
the branch executes at +7 and both ROBs release instructions 1–6 at +13.
The remaining one-cycle offset starts before rename. In copy the
eliminated move shares its producer's destination tag and ROB half.
The RTL move bit keeps that producer from being counted twice.

[Copy memory events](copy.memory.csv) show a common first S2 miss at +10.
The stock retry hits at +18. Pyrope sees the hint at +14 and reissues at
+17, putting S2 at +19. For [replay](replay.memory.csv), the stock S2
attempt at +10 also reports a store/load ordering hazard. The successful
attempt is +58. The Pyrope hint arrives at +59, the fill and reissue at
+62, and the forwarded result at +64. Pyrope event flags aggregate the
ports. Avoid assigning concurrent requests to a particular lane from
these flags alone.

[Serial conflict attempts](execution-conflict.csv) isolate the replay
difference. Load 1 retries at +52 in both. Loads 2–5 retry at +48/+49.
On load 6 XS sees two writeback-queue rejections and S2 offsets
0/3/8/16. Pyrope has offsets 0/9. The final successful attempt is
1,010/969 cycles from the first S2. The first difference precedes that
writeback contention. Exact bank arbitration and the earlier hint
schedule still need investigation.

The first-to-last retirement span improves on counter (183 to 178 versus
177), but regresses on copy (79 to 92 versus 78) and chaos (3,823 to
4,076 versus 3,882). Similar aggregate spans can hide large individual
errors, as in calls (181/180).

### Reproduce

Use the stock build and the probe procedure below with these names.

```sh
PIPELINE=1 EMU="$work/probe/emu" sim2/ipc/check.sh chaos poison widealu calls nested pattern recurse counter copy dependent hot conflict throughput replay
python3 -B sim2/ipc/memory_trace.py "$run" copy conflict replay hot
python3 -B sim2/ipc/replay_trace.py "$run" > "$run/attempts.csv"
```

Set `run` to the log directory printed by the first command. The probe
samples execution-unit inputs after the rising edge. It joins ROB index,
wrap and half with the physical destination for ALUs and FTQ index and
offset for BJUs. A divider holding one lane continuously counts once.
Disjoint attempts are ambiguous. Pyrope uses the dispatched operation
slot. The stock commit mask and dequeue pointer must confirm every
expanded DiffTest retirement exactly four edges earlier. A missing bit
fails the run. This offset is specific to this build.

## Recovery, training and translated fetch

[The recovery run](recovery.csv) compares byte-identical images with the
saved stock DefaultConfig Verilator traces. All 10,034 retirement PCs,
signatures and breakpoints match. Four separate trap runs (pages, nestedvm,
softirq and privilege) also match through their final breakpoints. The I-cache
now accepts a preview only if its physical banks cover the requested bytes
through the aligned fetch end. The old window returned stale instructions
in pages and nestedvm.

| Retirement span in cycles | Stock | Store drain checkpoint | Recovery checkpoint |
|---|---:|---:|---:|
| poison | 497 | 640 | 442 |
| calls | 181 | 155 | 180 |
| nested | 230 | 231 | 298 |
| recurse | 419 | 395 | 445 |
| copy | 78 | 79 | 79 |

Freeing committed FTQ entries independently of training removes the long
poison gap at retirement 281 (49 cycles down to one, matching stock).
The overall run now finishes 55 cycles early. On nested, retirements
33, 43 and 50 have gaps of 16, 17 and 16 cycles where stock retires
in the same cycle. These intervals include fetch redirects and training
conflicts. Further work should separate predictor history, queue stalls
and return-stack recovery on the alternating branch at the nested call.

## Copy, store drains and D-cache bank arbitration

[The new run](store-drain.csv) matches all 10,034 retirement PCs across
14 binaries, including the checked signatures and breakpoints. LiveHD
ran the wide core against saved XiangShan DefaultConfig Verilator traces
after a byte-for-byte comparison of the binaries. Spans include both
endpoint retirements and exclude any subsequent store drain.

| Measurement in cycles | XiangShan | Before | After |
|---|---:|---:|---:|
| First load from first retirement | 12 | 12 | 12 |
| Gap before second load (retirement 11) | 9 | 54 | 18 |
| Entire copy (165 retirements) | 78 | 104 | 79 |
| Entire poison (583 retirements) | 497 | 633 | 640 |

At cycle 562 the Pyrope ROB head decoded as a load. The serial port
had no grant, but its direct bit still requested a store-buffer flush.
At 565 a store to 0x80000400 missed and blocked a resident read at
0x80000088. The next load retired at 603. Qualifying just that request
with the grant moved the load to 567. The previous core allocated five
entries for four destination lines. The boot regression now requires
four on the two full-size out-of-order profiles.

The cache also releases banks while an accepted serial miss waits for
refill. The independent resident load in bankTiming failed on the old
cache. The close total for copy hides compensating differences. The
third load (retirement 16) follows a 17-cycle gap in XiangShan and a
two-cycle gap in Pyrope. Poison regressed by seven cycles. Of the nine
programs in the preceding run, the other seven spans were unchanged.

[Eight LEC checks](../reference/copy-lec.csv) use logic extracted from
the generated DeqModule, Sbuffer, MemBlock and BankedDataArray.
Force-write hysteresis, eviction, state transition, set selection and
three-port bank arbitration passed full LEC. The joined pressure/state
controller and the granted and idle flush paths passed through ten
cycles. IdleDrain produced a counterexample with the old ungated merge.
The merge assumes quiet inputs on the reference reset edge and maps
the three flush sources at the register inputs. StoreControl checks
the state and pressure registers with entry status supplied externally.
The selector proof uses circular queue indices. The integrated port
uses ROB distances and one outstanding FIFO store drain. These checks
leave the request producers, victim choice and miss service timing open.

To repeat, set RTL to the generated DefaultConfig directory, WORK to a
scratch directory and LHD to the LiveHD executable.

~~~sh
python3 -B sim2/reference/copy_lec.py "$WORK/lec" --rtl "$RTL" --lhd "$LHD" --budget 40
"$LHD" sim sim2/bankTiming.prp --workdir "$WORK/banks" --set sim.init_zero=true --set compile.unknown_zero=true
sim2/ipc/check.sh chaos poison widealu calls nested pattern recurse counter copy dependent hot conflict throughput replay
~~~

## Full fetch block and predictor checkpoint

[The frontend run](frontend.csv) compares the integrated wide core in
LiveHD simulation with the pinned DefaultConfig retirement traces. The
binaries were checked byte for byte against the images from the reference
runs. All 8,740 retirement PCs, checked signatures and final breakpoints
agree. The table measures cycles from the first retirement through the
last, inclusive. For example, `pattern` spans 565 cycles on XiangShan and
572 on Pyrope. The largest relative gaps are `copy` (78 and 104 cycles)
and `poison` (497 and 633). Both still need pipeline-level diagnosis.

To repeat with a fresh reference run and the emulator described below, run

```sh
sim2/ipc/check.sh chaos poison widealu calls nested pattern recurse counter copy
```

## FTQ demand and predictor startup

[Pipeline results](ftq-start.csv) use the same eleven binaries, pinned
stock traces, LiveHD 7ce2b7eea and 39-cycle outer memory delay as the
integer checkpoint. All 8,535 retirement PCs, signature bytes and
breakpoints agreed. The ALU and issue queue LEC fixes alone reproduced
the preceding summary byte for byte. Only the fetch changes alter these
first-to-last retirement spans.

| Guest | Stock | Pyrope 2e4e224c | Pyrope with FTQ gate |
|---|---:|---:|---:|
| chaos | 3882 | 3735 | 3894 |
| widealu | 771 | 805 | 752 |
| poison | 497 | 441 | 398 |
| counter | 177 | 179 | 182 |
| copy | 78 | 170 | 91 |
| throughput | 143 | 181 | 152 |
| dependent | 271 | 327 | 307 |
| hot | 299 | 339 | 332 |
| conflict | 1018 | 988 | 983 |
| replay | 75 | 76 | 67 |
| integer | 111 | 82 | 86 |

Stock Ftq.scala requires the prediction pointer to lead the fetch
pointer. The previous port issued a demand on the first active edge,
during TAGE initialization. In `copy` the first line refilled 425
cycles before retirement started. The next line missed after prediction
started, behind the first demand. The revised cache may stage a preview
address during a redirect but can use the result only for a queued
prediction with FTQ capacity and no backend flush. Prefetch can still
start on insertion. [The cold-start test](../fetchStart.prp) fails on
the previous port at clock 1.

The first instruction refill in `copy` now precedes retirement by 17
cycles. [The first load](ftq-copy.csv) retires at +12 in both designs,
down from +52 in Pyrope. The following store retires at +13 versus +12
on stock. Instruction 46 dispatches at +56 versus +43 and retires at
+66 versus +53. Stage offsets use each stage's first instruction as zero.
`poison` now finishes 99 cycles early. Its first dispatch difference
is instruction 8 and its first retirement difference is instruction 6.
The larger gaps on `poison`, `counter`, `conflict` and `replay` remain open.

## Earlier integer and ROB checkpoint

The [updated pipeline results](integer-pipeline.csv) and [replay trace](integer-replay.csv)
use the same eleven guest binaries and saved stock DefaultConfig traces.
Both Pyrope revisions used LiveHD `7ce2b7eea` and the same test harness.
The watchdog allows 513 startup cycles for TAGE before the 4,096-cycle
guest budget. Timing spans the first through last guest retirement.
Both runs agree with stock on all 8,535 retirement PCs, signatures and
final breakpoints. Two fused instructions lack individual stock lanes.

| Guest | Stock cycles | Pyrope `ac4f1c7d` | Pyrope with integer and ROB changes |
|---|---:|---:|---:|
| chaos | 3882 | 3681 | 3735 |
| widealu | 771 | 804 | 805 |
| poison | 497 | 440 | 441 |
| counter | 177 | 178 | 179 |
| copy | 78 | 167 | 170 |
| throughput | 143 | 180 | 181 |
| dependent | 271 | 326 | 327 |
| hot | 299 | 337 | 339 |
| conflict | 1018 | 1042 | 988 |
| replay | 75 | 76 | 76 |
| integer | 111 | 82 | 82 |

In `copy` the first load at `0x80000014` dispatches in the initial group
in both cores. Its retirement is 12 cycles after the first retirement
on stock, 51 on the preceding port and 52 now. Instruction 46 at the
same PC retires at +53 on stock and +143 now. Trace the first cache
miss, refill and LSU wakeup before assigning the delay to a specific unit.

## Earlier pipeline checkpoint and reproduction method

[Pipeline results](pipeline.csv) cover eleven stock DefaultConfig guests.
Both monitors agree on all 8,535 retirement PCs, the checked signature
bytes and the final breakpoint. Of these, 8,533 have corresponding
accepted decode, rename and dispatch lanes on both sides. The other two
are fused in stock at `throughput` instruction 13 and `replay` instruction
14. Missing lanes stay blank. [Replay](replay.pipeline.csv) shows all
19 retirements, including the fused instruction.

Use a stock emulator build with its original Verilator objects and headers.
From `lhdsuite/xs`, set NOOP_HOME and LHD as in the reproduction section.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/pipeline_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
PIPELINE=1 EMU="$work/probe/emu" sim2/ipc/check.sh chaos widealu poison counter copy throughput dependent hot conflict replay integer
```

The checker prints the log directory. Each `NAME.pipeline.csv` contains
the raw monitor ticks and cycles relative to the first guest instruction
at **each stage**. The summary reports the first unequal relative cycle as
`instruction@PC(stock/port)`. A dash means all comparable points agree.
The stock dispatch probe observes registered ROB enqueue one edge later,
so the script subtracts that edge. Commit taps are at different distances
from the ROB. The separate execution report checks the native ROB taps.

The last four stage deltas give the relative cycle on the last instruction
in Pyrope minus stock. The final column measures the longest completed
hold from the first provisional redirect until the next Pyrope flush,
through the last retirement. Overlapping redirects share one interval.

The probe relinks a copy of the emulator and the monitor instruments only
the temporary Pyrope tree. Before reporting timings we expand DiffTest
groups by the instruction lengths in the binary and verify the commit
probe against that order and timing. For each retirement we walk backwards
through dispatch, rename and decode in program order. Within a design the
PC and ROB index (Pyrope instruction slot) constrain dispatch and rename.
Decode has only a PC. The most recent eligible lane wins when a redirect
reuses a tag. These are reconstructed associations. They cannot distinguish
all speculative copies of a repeated PC.

* In `conflict` the final PC at `0x80000094` reaches decode 544 cycles
  later in Pyrope, dispatch 530 later, and retirement only 15 later.
  The Pyrope monitor records a provisional redirect at tick 512 and
  a flush at 1088. [WideCore](../../core/pyrope2/WideCore.prp) keeps
  decode clear throughout that interval. Stock dispatches that PC while
  the older loads are outstanding. Matching this overlap requires recovery
  at the branch with the older ROB and queue entries still live.
* In `replay` stock accepts the second store before its paired load
  completes. Pyrope used to retire them at +11 and +59. Holding the
  accepted store in the ROB put both at +59 without a second SQ transfer.
  After registering the cache addresses both retire at +54 against +52
  in stock. Instruction 17 reaches decode at +3 against +15. The guest
  ends eleven cycles early despite the load completing later.
* `widealu` also reaches the second line at +3 versus +15. In `poison`
  the first taken target at the same address reaches decode at +20
  versus +32. The 12-cycle difference is already present at decode.
  The next comparison should follow the FTQ request, tag response,
  miss allocation and returning I-cache beat for that line.
* `counter` matches in total cycles but first diverges at retirement six.
  `copy` takes ten extra cycles. The [22-guest run](results.csv) also
  includes scalar and vector forwarding. In particular `v2s` now takes
  95 cycles against 72. This regression needs a separate LSU trace.
  As before, the reference store masks for `vmove` and `vquot` extend
  past the checked signature. The extra bytes are outside this check.


## Stress loops and privilege exceptions, December 25

These opt-in tests use the pinned stock DefaultConfig, NEMU DiffTest
and the WideCore LiveHD monitor. They leave the earlier guest set unchanged.

| Guest | Retired before EBREAK | Stock cycles | WideCore cycles | Stock loop IPC | WideCore loop IPC |
|---|---:|---:|---:|---:|---:|
| widealu | 4,259 | 771 | 749 | 5.807 | 5.923 |
| chaos | 1,922 | 3,882 | 3,836 | 0.497 | 0.503 |
| poison | 583 | 497 | 403 | 1.218 | 1.508 |

The [stress results](stress.csv) require identical ordered retirement PCs,
signature bytes and final breakpoint. Whole-guest spans include the first
and last retiring cycles. Loop IPC uses the instruction and cycle differences
between the first and last retirement of label 1, excluding the last iteration.
Peak and eight-or-more counts use expanded architectural retirements per
cycle, which can exceed the number of ROB entries committed.

* **widealu** executes 16 independent integer chains. The measured loop
  retires 4,158 instructions in 716 and 702 cycles.
* **chaos** branches on the sign and low bit of a deterministic xorshift
  stream. The 159 complete loop intervals differ by 51 cycles. At the
  loop head alone the stock gaps exceed Pyrope by 454 cycles. Other PCs
  offset much of that difference. The stock FTQ observed 192 redirects
  into the guest after entry. WideCore had 161 flushes and three provisional
  redirects. These signals count different events.
* **poison** places an illegal instruction, a signature overwrite, a load
  from zero and an ECALL behind guards. Both runs reached the breakpoint
  with the sentinel intact. The test checks architectural effects. It does
  not require every wrong-path operation to issue.

[RedirectGenerator](../../backend/pyrope2/RedirectGenerator.prp) chooses
the oldest correction across ROB wrap. A speculative redirect can steer
fetch while older instructions are outstanding. Decode waits for the
confirmed path and an older correction can supersede the pending one.
The full chaos gap changed from 383 cycles at the previous checkpoint
to 179 with saved main BTB and TAGE rows. Including data-bank lookahead
and the register changes gave a gap of 312. Registering the I-cache tag
reads reduced it to 46. At the same time the wrong-path test moved from
seven cycles early to 94 early. The changes affect the order of predictor
updates as well as the delivery of instructions.

The [M/VS test](../../programs/exceptions/privilege.S) takes traps in an
M-mode handler that advances MEPC by four bytes. Its [trace](privilege.csv)
agrees through all 14 exceptions and the successful M-mode HSTATUS read.
The comparator checks every intervening retirement PC, including handlers
and returns, and rejects DiffTest skips. Both cores reach HLV.D and HSV.D
with an invalid Sv39x4 root entry (causes 21 and 23), VS interception of
HSTATUS, SATP, SFENCE.VMA and SRET (cause 22), illegal VS access to MSTATUS,
VS ECALL and EBREAK.

The [nested guest](../../programs/exceptions/nestedvm.S) runs code at
0x40000100 stored at 0x80000100. It exercises guest memory accesses,
then routes illegal instruction, ECALL and breakpoint to VS, HS and M
respectively. See the [three traps](nestedvm.csv). Cycle columns include
different boot and image loading protocols.

The wide path uses a serialized [walker](../../cache/pyrope2/PageWalk.prp)
for scalar data and [one cached translation](../../cache/pyrope2/FetchTranslation.prp)
for instruction fetch. The tests cover selected Sv39/Sv48 and x4 cases.
Concurrent page walks, full TLB capacity, cross-page fetch, translated
vector accesses, PMP enforcement, hardware A/D updates and virtual
interrupts remain outside this checkpoint.
The test derives its targets from [RVA23S64](https://docs.riscv.org/reference/rva23/rva23-profiles.html)
and the [H extension](https://docs.riscv.org/reference/isa/priv/hypervisor).
It covers selected exceptions and cannot establish profile compliance.

The [block test](../reference/check_exceptions.py) compares five CSR
permission modules and TlbAccessCheck in isolation. It runs 21 directed
LiveHD assertions and replays 81,920 deterministic input vectors against
both generated Pyrope Verilog and stock RTL in Verilator. Each CSR
address is tested in U, HS, M, VU and VS with both values of the debug
and write enables. Other pins vary by a fixed pseudorandom sequence,
including raw pin combinations, translation stages, HLVX, SUM, MXR,
walker errors and PTE permissions. All [27 outputs](../reference/exception-coverage.csv)
took both values and agreed across the three implementations. The TLB
test supplies translated permissions directly. The wide-core runs above exercise the integrated path separately.

From `xs/`, set `NOOP_HOME` and `LHD` as in the stock emulator instructions.
Use the generated stock RTL directory containing `TlbAccessCheck.sv`.
The first check prints a temporary trace directory on stderr.

```sh
python3 -B programs/assemble.py --qemu
python3 -B sim2/reference/check_exceptions.py "$rtl"
work=$(mktemp -d)
python3 -B sim2/ipc/fetch_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
EMU="$work/probe/emu" sim2/ipc/check.sh widealu chaos poison
python3 -B sim2/ipc/stress.py "$traces"
sim2/ipc/check.sh privilege
sim2/ipc/check.sh nestedvm
lhd sim sim2/translation.prp --set sim.init_zero=true
lhd sim sim2/redirect.prp --set sim.init_zero=true
```

Run each exception guest separately. To recheck saved traces, use
`python3 -B sim2/ipc/trap_trace.py "$traces" nestedvm` or substitute
`privilege` for its log directory.

## Earlier store visibility, release traffic and fetch lookahead, December 25

The [retirement comparison](results.csv) covers 22 completed unmodified
DefaultConfig guests. The port matched the ordered PC stream, breakpoint
and requested signature bytes across 3,446 retirements. The reference
also enabled 0xff00 outside the requested bytes in vmove and vquot.
Five additional images still lack complete stock traces. The two Pyrope
cores have a separate generated-Verilog check.

[Forwarding](vector-replay.csv) uses cycles relative to the first S2
attempt. Each mask identifies the bytes supplied by older stores. All
six sequences of masks agree. Warm now sees the overlapping store on
retry. The VSET result can wake a speculative load before retirement.

| Guest | Stock attempts | WideCore attempts | Masks in order |
|---|---|---|---|
| s2v, v2v | 0, 30 | 0, 30 | 0000, ffff |
| mixed | 0, 30 | 0, 29 | 0000, ffff |
| partial | 0, 30, 38 | 0, 30, 38 | 0000, 00c0, 00c0 |
| lowpart | 0, 21 | 0, 21 | 0000, 0003 |
| warm | 0, 3 | 0, 3 | 0000, 0003 |

The [stock return probe](return-timing.csv) observes the slice FIFO.
For partial, two instruction beats precede the data grant on slice 1.
The instruction response stalls for four edges between hint and grant.
The [miss trace](miss-timing.csv) shows the same hint at +26 and last
grant at +33 in both systems. Lowpart has no such stall and matches at
+17 and +20. The warm row in the miss trace measures the earlier scalar
load that warms the line. The forwarding table measures its later vector
load. The new observer reproduced the four previous decoded guest traces.

In [conflict](writeback-timing.csv) all 36 clean victim addresses,
two-cycle release delays and eight-cycle lifetimes agree. The start
columns are relative to each design's first enqueue. They differ by
four cycles at the last enqueue. The decoder includes the last guest
acknowledgment even when it follows the final retirement and excludes
later signature traffic. Its port events assume the serial clean chain.
The standalone writeback test covers concurrent channels, stalls and
dirty beats.

Only 19 of 40 [dependent loads](replay-timing.csv) match every S2
attempt, down from 22. The last completes at +1010 in stock and +1024
in WideCore. The retirement span rose from 1032 to 1047 cycles against
1018 in stock. Hot rose from 330 to 340 against 299. Stock misses two
through five took 42 cycles from L2 request S3 to refill S3, so the
host model uses 39 edges plus three in the slice. Contention can add
more. That model still lacks the external cache and fabric scheduling.

The [redirect stages](stages.csv) agree through dispatch for both
redirects in each of counter and copy. Their full retirement spans
are 177 and 78 cycles in stock and 174 and 88 in WideCore. The
[predictor events](fetch-results.csv) still diverge. The lookahead
queue computes all candidates together and uses separate packet
verification. See the [implementation limits](../../README.md).

Run the commands below to reproduce the traces. The following historical
measurements use the previous source revision. CSV links refer to the
current run.

## Cache misses and load replay, December 24 at 5cdf8813

[Retirement spans](results.csv) and [retirement groups](retirement.csv)
use the same 22 completed DefaultConfig runs as the preceding checkpoint.
Ordered guest PCs, breakpoints and requested signature bytes agree across
3,446 retirements. Five additional vector images still lack a complete
unmodified reference. The extra store enables in vmove and vquot remain open.

| Guest | Stock cycles | Before | Now |
|---|---:|---:|---:|
| conflict | 1018 | 1094 | 1032 |
| hot | 299 | 326 | 330 |
| replay | 75 | 64 | 66 |
| s2s | 56 | 54 | 62 |
| s2v | 75 | 90 | 70 |
| v2s | 72 | 92 | 72 |
| v2v | 75 | 90 | 70 |
| mixed | 76 | 92 | 71 |
| partial | 83 | 92 | 72 |
| lowpart | 66 | 92 | 63 |
| warm | 106 | 101 | 76 |

The [first miss trace](miss-timing.csv) follows the first guest load in
11 probes. The new stock observer reproduced the previous decoded guest
traces byte for byte. Stock offsets start at the first S2 attempt. The
instruction and data request columns measure L2 S3 on the same physical
line. A blank instruction column means no preceding matching request was
observed. The hint and both grants must match the D-cache channel and
MSHR. The decoder checks the registered grant flags as well.

WideCore offsets start at the first D-cache miss event. Its instruction
column records the refill, which is later in the pipeline than the stock
request. The port matches hints and fills by line within the test SRAM.
Its model merges requests for a line and cannot distinguish independent
source IDs or reproduce all beat reordering and CHI stalls.

* For s2v the instruction request reaches stock L2 24 cycles before the
  load. Data hits at +24, the hint arrives at +26 and the load retries
  at +30 before the last grant at +33. WideCore refills the instruction
  line at +18, sees a hint at +23 and retries at +27.
* The [vector attempts](vector-replay.csv) match the six final store
  masks. Cold retries moved from +47 to +18 through +27. The partial
  case still lacks the second attempt at +38. Warm sees the store on
  the first lookup and skips the stock retry at +3.
* In the [conflict chain](replay-timing.csv), 22 of 40 loads have
  identical S2 attempt offsets. Stock rejects the sixth load twice while
  WideCore retries once. The last load finishes at +1010 and +1009
  respectively relative to each system's first S2. Entry, retirement
  and individual replay differences remain.

Use the unmodified build and environment below. Run from the xs directory.
Set traces to the log directory printed by check.sh.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/miss_probe.py "$NOOP_HOME/build/verilator-compile" "$work/miss"
EMU="$work/miss/emu" sim2/ipc/check.sh s2v v2v v2s mixed partial lowpart warm s2s conflict hot replay
python3 -B sim2/ipc/miss_trace.py "$traces"
python3 -B sim2/ipc/replay_trace.py "$traces"
python3 -B sim2/ipc/return_trace.py "$traces"
python3 -B sim2/ipc/writeback_trace.py "$traces"
python3 -B sim2/ipc/vector_replay.py "$traces"
```

## Previous speculative vector loads and store forwarding, December 24

The following measurements describe lhdsuite 265366de. The linked CSV
files track the latest checkpoint.


[Retirement spans](results.csv) and [retirement groups](retirement.csv)
compare the new WideCore run with the archived unmodified DefaultConfig
traces. All 22 comparisons agree on ordered PCs, breakpoints and requested
signature bytes. Five other vector images lack complete stock results.
The vmove and vquot store enables outside the requested bytes remain open.

| Program | Stock cycles | Prior WideCore | 265366de |
|---|---:|---:|---:|
| s2s | 56 | 55 | 54 |
| s2v | 75 | 50 | 90 |
| v2s | 72 | 52 | 92 |
| v2v | 75 | 50 | 90 |
| mixed | 76 | 57 | 92 |
| partial | 83 | 100 | 92 |
| lowpart | 66 | 100 | 92 |
| warm | 106 | 109 | 101 |

The [vector replay trace](vector-replay.csv) compares pipe 0 on six
single-beat vector loads. Each offset starts at the first S2 attempt.
Stock combines the SQ and store buffer masks. WideCore samples its
committed buffer one cycle before S2. The final masks match on all six.
A mask says which bytes the stores supply. It does not check the values.

In mixed, WideCore issues at cycle 100 and sees no buffered bytes at 102.
The stores enter at 106 and 107. The retry sees all 16 bytes at 149 and
the ROB consumes them at 150. Stock retries after 30 cycles. For partial,
stock sees mask 00c0 at offsets 30 and 38. WideCore first sees it at 47.
In warm, WideCore samples the store in time for the first lookup. Stock
retries after three cycles. Matching final bytes leaves the miss, wakeup
and store visibility timing unresolved.

Run from the xs directory using the stock setup below. Set traces to the
output directory printed by the first command. The comparison uses the
[archived stock probe](forward-stock.csv) by default. Pass an alternate
probe CSV with the --stock option.

```bash
sim2/ipc/check.sh s2v v2v mixed partial lowpart warm
python3 -B sim2/ipc/vector_replay.py "$traces"
```

The [conflict chain](replay-timing.csv) keeps the previous stock probe
and updates the Pyrope attempts. Early L2 refill hints reduce the
whole-program span from 1,096 to 1,094 cycles against 1,018 in stock.

## Earlier LSU, CSR and vector setup, December 24


This earlier checkpoint covered 22 guest images. Each span includes the first and last guest retirement. All 22 ordered PC
streams, breakpoints and requested signature bytes agree. Only two programs
match at every retirement interval. Both have a store mask discrepancy.

| Program | Stock cycles | Prior WideCore | LSU checkpoint |
|---|---:|---:|---:|
| replay | 75 | 35 | 64 |
| s2s | 56 | 9 | 55 |
| vmove | 44 | 5 | 44 |
| vquot | 55 | 16 | 55 |
| s2v | 75 | 12 | 50 |
| v2s | 72 | 13 | 52 |
| v2v | 75 | 11 | 50 |
| mixed | 76 | 18 | 57 |
| partial | 83 | 62 | 100 |
| lowpart | 66 | 62 | 100 |
| warm | 106 | 70 | 109 |

The two short vector tests request eight bytes. New unmodified stock
traces and the instrumented runs agree on a DiffTest STORE mask of
`0xffff`. The earlier archive recorded `0x00ff`. The comparison now
reports store enables past the last requested byte in `xs_extra_mask`.
The upper eight bytes are outside both signature checks. This observation
does not establish what was written to physical memory. The two runs
cannot establish store equivalence.

Use the stock build and the same program runner as for the forwarding
probe. The relink leaves the original emulator intact.

```bash
python3 -B sim2/ipc/serial_probe.py "$NOOP_HOME/build/verilator-compile" "$work/serial"
EMU="$work/serial/emu" sim2/ipc/check.sh vmove vquot s2v
```

On the stock `vmove` trace, the leading group commits at probe edge
8297. ALU0 issues the CSR at 8303, the CSR responds at 8307, and the ROB
flushes at 8311. The FTQ redirects at 8317. Dispatch accepts VSET at 8328,
ALU3 issues it at 8332, and the ROB commits it at 8334. The vector move
commits at 8339. DiffTest and the internal probe have different cycle
origins. The three successive retirement gaps are 18, 19 and 5 cycles
in both designs. WideCore models these stage latencies at the ordered ROB
head. It does not implement general vector issue or the full privileged
CSR file. These tests guided the timing changes.

The scalar queue now samples the youngest matching store at S1, checks
newly resolved overlaps at S2 and distinguishes a bank retry from an
MSHR rejection. In `replay`, retirement seven still stalls 46 cycles
upstream versus five here. Retirement eight stalls zero versus 41.
In `s2v`, the dependent vector load takes 31 cycles upstream and four
here. The port can forward at the head after older stores have retired.
Conversely, a partial mask can expose the entire cache miss. The next
comparison needs speculative vector memory issue, per-beat store
visibility and replay wakeup before retirement.

The mixed Verilator SimTop used the 13 cache files plus LoadUnitS2 and
LoadUnitS3. Counter, copy, pattern, calls, recurse, conflict and vmove
matched the stock decoded traces through their breakpoints. Raw trace
differences remained in initialization and inactive trap fields. This
run left the stock CSR and vector paths in place. The CSR and VSET swaps
were tested separately.


## Reproduce

Use a clean XiangShan checkout at `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2` with its pinned submodules. Use the standard single-hart DefaultConfig, OpenLLC and the bundled NEMU library. Keep the default unbatched, uncompressed DiffTest trace and the generated headers from that exact build. The run below used Verilator 5.032, Mill 0.12.17, Java 17 and GCC 14. Use the LiveHD revision from the suite's MODULE.bazel and its simulation runtime.

```sh
export NOOP_HOME=/path/to/XiangShan
make -C "$NOOP_HOME" -j48 emu CONFIG=DefaultConfig DISABLE_PERF=1 DISABLE_ALWAYSDB=1 \
  OPT_FAST=-O0 EMU_OPTIMIZE="-O3 -Wno-fatal" MILL_BUILD_ARGS="-j 12"
# In lhdsuite/xs
python3 programs/assemble.py --qemu
sim2/ipc/check.sh dependent hot conflict throughput integer replay vmove vquot
sim2/ipc/check.sh s2s s2v v2s v2v mixed partial lowpart warm
sim2/ipc/check.sh calls nested recurse pattern
sim2/ipc/check.sh counter copy
sim2/ipc/check.sh vindex vector divide vmask vscalar
```

The last command group exercises the outstanding vector issue. With no names the script runs all 27 and returns failure if any are incomplete. Each emulator run starts from reset. The cycle caps end the 22 completed stock runs just after the first breakpoint, before unhandled traps enter the empty machine trap vector. Set CYCLES to investigate changes to those bounds. A timeout, a missing signature byte or an unexpected trap fails the test. The script prints the work directory with binaries, raw DiffTest streams, text events and per-instruction CSVs. The independent QEMU runs use a user-mode exit wrapper and check the same signature at both VLEN settings.

### Experimental vector build

Use a second disposable checkout at the same revision and submodule pins. Keep its build directory separate from stock. In the suite's `xs` directory, set `NOOP_HOME` to that second checkout and run

```sh
git -C "$NOOP_HOME" apply --check "$PWD/sim2/ipc/vector.patch"
git -C "$NOOP_HOME" apply "$PWD/sim2/ipc/vector.patch"
make -C "$NOOP_HOME" -j48 emu CONFIG=DefaultConfig DISABLE_PERF=1 DISABLE_ALWAYSDB=1 \
  OPT_FAST=-O0 EMU_OPTIMIZE="-O3 -Wno-fatal" MILL_BUILD_ARGS="-j 12"
VECTOR_PATCH=1 sim2/ipc/check.sh vmove vindex vquot vscalar vmask vector divide
```

The driver checks the source profile and records the emulator and NEMU hashes in `reference.txt`. Rebuild whenever the sources change. The driver cannot establish which source tree produced an arbitrary prebuilt binary. Keep the experimental output separate from [stock results](results.csv).

The patch attaches the Yunsuan mask unit, routes scalar and vector operands, applies the scalar insert tail policy, and chains integer reductions by register. The first reduction micro-op reads the scalar seed in vs1. Subsequent ones consume the preceding partial result and the next vs2 register. The patch also marks the unit-stride stores as VL readers to capture a same-group configuration change and carries VL to the vector store-data pipes. The store queue intersects the enabled bytes with the address mask on both the forwarding and drain paths. The replicated register reads, reduction unit, mask path and unit-stride byte enables are experimental. Mask renaming still uses a constant tag, and support for arbitrary masked memory operations is incomplete. Keep these diagnostics separate from performance baselines.

### Results with the experimental patch

The original 25 programs, including the [seven original vector programs](vector-results.csv), passed with NEMU enabled. The six original scalar programs produced byte-identical decoded traces and per-instruction CSVs on both reference builds. The initial long runs continued past the expected breakpoint to an unhandled trap. The reported runs stop one cycle after the first breakpoint, at 8,351 cycles for `vector` and 8,353 for `divide`.

The largest gaps initially occurred at the same PC, 0x8000002c, just after a store. The instructions differ.

* In `divide`, `vrem.vv` needs only registers. Waiting for store drain took the interval from ten cycles to 38. Allowing register-only vector operations to proceed restored ten cycles on both cores. The full spans are 88 cycles in the experimental build and 70 in Pyrope. The first configuration instruction alone still takes 19 versus one.
* In `vector`, `vle32.v` reads the 32 bytes just stored. The port previously waited for the store buffer to drain, then loaded each element. Two 16-byte requests now take eight cycles in total, down from 49. The experimental reference takes 21. The full spans are 86 cycles in the experimental build and 71 in Pyrope.

### Checking the IFU in the upstream core

Generate the replacement as described in [the XS guide](../../README.md#swapping-the-ifu-in-defaultconfig). Use separate output directories for the stock and hybrid Verilator builds. Each hybrid uses the same SimTop. The first three builds replace `Ifu.sv` alone, `IBuffer.sv` alone, then `Ftq.sv` and `ICacheMissUnit.sv` together. The FTQ replacement includes both queue children. A fourth build replaces ICacheMainPipe, ICachePrefetchPipe and ICacheMissUnit together. The fifth uses [CachePaths](../../README.md#cache-controllers-and-hierarchies), adding MissEntry, CMOUnit and all four banks of Directory and DataStorage to the fourth build. Keep the generated DiffTest headers, single-hart configuration and NEMU reference identical.

To repeat the event comparison, set `STOCK` and `HYBRID` to absolute paths to the two emulators. Run from `lhdsuite/xs` with the pinned checkout in `NOOP_HOME`.

```bash
set -euo pipefail
out=$(mktemp -d)
python3 sim2/ipc/prepare.py "$out" counter copy pattern calls recurse conflict vmove
g++ -std=c++17 -I"$NOOP_HOME/build/generated-src" sim2/ipc/read_trace.cpp -o "$out/read"
for spec in counter:8445 copy:8353 pattern:8829 calls:8449 recurse:8687 conflict:9284 vmove:8309; do
  name=${spec%:*}
  for run in STOCK HYBRID; do
    path="$out/$run-$name"
    (cd "$NOOP_HOME" && "${!run}" --diff "$NOOP_HOME/ready-to-run/riscv64-nemu-interpreter-so" \
      -i "$out/$name.bin" --dump-difftrace="$path" -C "${spec#*:}" --ram-size=128MB)
    "$out/read" "$path/0.bin" >"$path.txt"
    grep -q '^TRAP .* 3 0$' "$path.txt"
  done
  diff -u "$out/STOCK-$name.txt" "$out/HYBRID-$name.txt"
done
```

All five builds matched all seven programs through the breakpoint on the pinned DefaultConfig. Comparison includes retirement cycle, PC, instruction, fusion flags, stores, refills, traps and final counters. The raw buffers contained different initial floating-point, vector, vector CSR and scratch register values and inactive trap payloads. No differing register byte took a new unequal pair of values during these runs. The all-Pyrope measurements below use WideSystem.

## Regular loops

[Counter](../../programs/ipc/counter.S) increments one register 128 times, then stores the result. [Copy](../../programs/ipc/copy.S) copies 32 distinct 64-bit words across four cache lines. The signature covers every destination byte. Both start from reset with no warm-up and use the [measurement window](#measurement) below.

| Program | Retired | Stock cycles | Pyrope before | Pyrope now | Stock IPC | Pyrope IPC |
|---|---:|---:|---:|---:|---:|---:|
| Counter | 261 | 177 | 156 | 174 | 1.475 | 1.500 |
| Copy | 165 | 78 | 181 | 81 | 2.115 | 2.037 |

The baseline uses the 356fdea0 design with these same two images. With store merging and retirement past a ready store, copy took 114 cycles. Registering the IFU path took it to 122. Fetching subsequent lines during misses brought it to 92. Waking replays by line on an L2 response and forwarding returning data brought it to 79. The 79-cycle checkpoint also included a registered dispatch boundary, redirect restart and pipelined store completion. Bank sharing and the new replay and retirement paths brought it to 82 cycles. Sharing each tag address and releasing the bank during a pending instruction miss brought it to 81. We used these workloads for debugging.

[Stage offsets](stages.csv) count cycles from each design's redirect to its first activity at each stage. In both programs, the first two loop-back redirects reach rename after 9 and 10 cycles and dispatch after 10 and 11 cycles on both designs. Stock uses FTQ redirect, BPU and cache transfers, IFU valid, buffered decode lanes, rename valid and the ROB request. Pyrope uses retirement recovery and the corresponding activity in the wide pipeline. Held valid outputs can count. These samples do not identify a particular instruction or prove equal occupancy.

The last counter increment has a five-cycle gap on stock and one on Pyrope. Copy retirement 96 has an eleven-cycle gap on stock and one on Pyrope. Different grouping, cache responses and speculation can cancel in the total. Recursive calls still show a large difference.

The [retirement groups](retirement.csv) show a structural difference. In XiangShan, `backend/rename/CompressUnit.scala` can group simple operations and pair slots in a ROB entry. In `backend/rob/Rob.scala` the two slots per entry each have a DiffTest record with `nFused` extra instructions. The Pyrope [ROB](../../backend/pyrope2/IntRob.prp) now counts compressed tails and keeps per-instruction completion and recovery state.

| Program | Cycles with retirement, stock / Pyrope | Peak instructions per cycle, stock / Pyrope | Peak stock slots | Largest offset, Pyrope minus stock |
|---|---:|---:|---:|---:|
| Counter | 129 / 130 | 6 / 5 | 3 | −3 cycles at instruction 259 |
| Copy | 20 / 38 | 20 / 6 | 16 | −11 cycles at instruction 96 |

The offset compares the time of the same instruction relative to the first guest retirement on each core. A positive value means Pyrope is behind. The script checks that expanding the occupied DiffTest slots recovers the exact instruction count on each cycle. Pass additional program names to analyze other validated traces in the same directory.

To collect stage data, use the stock build from [Reproduce](#reproduce). The separate probe and uninstrumented emulator produced identical decoded DiffTest traces for both programs.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/stage_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
EMU="$work/probe/emu" sim2/ipc/check.sh counter copy
# Set traces to the directory printed by check.sh.
python3 -B sim2/ipc/stage_trace.py "$traces"
python3 -B sim2/ipc/retirement.py "$traces"
```

The tables below record earlier experiments through 356fdea0. Use [results.csv](results.csv) and [fetch-results.csv](fetch-results.csv) for current stock comparisons.

## Load replay and bank conflicts, December 24

[Results](results.csv) compare the latest Pyrope core with stock. The
earlier Pyrope column uses cdc34511 with the same images. All 22 measured
workloads matched ordered guest PCs and signatures. Five additional vector
workloads passed on Pyrope but still lack successful stock comparisons.

| Program | Stock cycles | Earlier Pyrope | Current Pyrope |
|---|---:|---:|---:|
| Counter | 177 | 175 | 174 |
| Copy | 78 | 79 | 81 |
| Hot line | 299 | 309 | 328 |
| Five conflicting lines | 1,018 | 657 | 1,096 |
| Store dependency replay | 75 | 36 | 35 |

Run the stock probe on the serial chain of 40 loads in conflict.S.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/replay_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
EMU="$work/probe/emu" sim2/ipc/check.sh conflict
# Set traces to the directory printed by check.sh.
python3 -B sim2/ipc/replay_trace.py "$traces"
```

The probe preserved the stock DiffTest trace. We saw 36 releases, each
resident for eight edges, and 62 load attempts blocked by a pending
release. The stock LQ recorded 40 accepted misses, 27 replay requests
without an MSHR and 40 completions. Fast retries can bypass the LQ.
The [per-load comparison](replay-timing.csv) uses every stock S2 attempt
and the corresponding S3 decision. Pyrope uses issue plus two cycles,
skipping issue on a flush edge. This reconstruction requires a single
dependent chain. We align by load ordinal. Addresses come from stock.

The first five successful S2 responses span 268 stock cycles and 264 Pyrope
cycles from the first S2. On the sixth load, stock tried at offsets 0, 3, 8 and
16, while Pyrope tried at 0 and 8. The final success came at 1,010
and 1,073 cycles respectively. The 36-cycle host delay estimates
outer service from a 48-cycle cold retry interval less 12 local cycles.
Both this and the release delay were calibrated on the measured workload.
These are development observations, not an independent validation run.

The hot-line and copy regressions show that port sharing and latency
matter even without repeated evictions. The largest replay discrepancy
is at retirement 7 (PC 0x80000018), where stock pauses for 46 cycles
and Pyrope for five. Compare the [actual memory interfaces](../reference/memories/README.md)
before attributing differences to the ISA or language.

## Call and return prediction

Run identical images on the stock emulator and Pyrope. The RAS switch affects only Pyrope. The columns use the inclusive first-to-last guest retirement span. The two flush counts cover the entire Pyrope monitor run, including the breakpoint.

| Program | Retired | Stock cycles | Pyrope RAS off | Pyrope RAS on | Flushes off / on |
|---|---:|---:|---:|---:|---:|
| Two callers sharing one leaf | 125 | 181 | 214 | 113 | 16 / 3 |
| Mixed-length nested calls with x1 and x5 | 141 | 230 | 198 | 190 | 11 / 9 |
| Twelve recursive levels | 450 | 419 | 359 | 316 | 14 / 8 |
| Dependent loop without calls | 325 | 271 | 275 | 275 | 3 / 3 |
| Repeating branch pattern | 834 | 565 | 436 | 436 | 16 / 16 |

In `calls`, the first two intervals between retirements of the call at 0x80000010 account for 54 of the 68 cycles of difference. They take 83 and 23 cycles on XiangShan and 45 and seven cycles on Pyrope. The last six intervals total 30 cycles on each. The stock S1 probe shows a return in the block starting at 0x8000001c at edges 8348, 8372, 8395 and 8401. At 8407 it selects the earlier loop branch instead.

[`pattern`](../../programs/ipc/pattern.S) rotates 0xd3 through an eight-bit register value for 96 iterations. Both the conditional skip and loop branch fit in the same cache line. The signature is 156. Pyrope reports 139 packets with a tagged provider, 56 S2 overrides, seven S3 corrections and 24 training conflicts. The largest retirement gap difference occurs at instruction 24, PC 0x80000014, with 18 cycles on XiangShan and three on Pyrope. The same gap persists with the return predictors off. A high-priority next comparison is the interval from branch resolution to correct-path fetch and retirement. The current port reads bytes before choosing a packet boundary and resolves redirects at retirement.

### Isolating branch prediction

Keep the RAS enabled and change the Pyrope predictor switches independently. Disabling the ahead BTB leaves the micro BTB at S1. Disabling TAGE leaves the main BTB direction counters in use. All four combinations matched the ordered PC trace and signature on each image.

| Program | Both off | Ahead only | TAGE only | Both on |
|---|---:|---:|---:|---:|
| calls | 114 | 113 | 114 | 113 |
| nested | 275 | 275 | 187 | 190 |
| recurse | 302 | 310 | 309 | 316 |
| dependent | 275 | 275 | 275 | 275 |
| pattern | 768 | 768 | 498 | 436 |

In `pattern`, measure from one retirement of the loop head at 0x80000014 to the next. The first five eight-iteration intervals took 140, 93, 68, 39 and 58 cycles on XiangShan and 90, 60, 42, 33 and 33 with both predictors on in Pyrope. The next six took 23, 25, 24, 23, 25 and 25 cycles on XiangShan and 24, 24, 25, 24, 24 and 24 on Pyrope. From the first through the 41st loop-head retirement the difference is 398 versus 258 cycles. From the 41st through the 96th it is 165 versus 166. The split follows inspection of this trace. It excludes setup before the first loop head and the tail after the last one. It suggests comparing the first allocations, redirects and refills before changing steady-state timing.

### Reproduce fetch observations

Use the stock checkout from [Reproduce](#reproduce). The last four stage deltas give the relative cycle on the last instruction
in Pyrope minus stock. The final column measures the longest completed
hold from the first provisional redirect until the next Pyrope flush,
through the last retirement. Overlapping redirects share one interval.

The probe relinks the generated Verilator model separately. These runs gave identical decoded DiffTest traces with and without the probe.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/fetch_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
EMU="$work/probe/emu" sim2/ipc/check.sh calls nested recurse dependent pattern
# Set traces to the directory printed by the preceding command.
python3 -B sim2/ipc/fetch_trace.py "$traces" calls nested recurse dependent pattern
awk -F, '$2=="0x80000010" {if (a) print $3-a,$4-b; a=$3; b=$4}' "$traces/calls.csv"
RAS=0 sim2/ipc/check.sh calls nested recurse dependent pattern
TAGE=0 sim2/ipc/check.sh pattern
ABTB=0 sim2/ipc/check.sh pattern
ABTB=0 TAGE=0 sim2/ipc/check.sh pattern
awk -F, '$2=="0x80000014" {++i; if (i==1 || i==41 || i==96) print i,$3,$4}' "$traces/pattern.csv"
```

The [prediction counts](fetch-results.csv) include speculative work. Count stock S1 transfers with both start PC and final branch halfword in the image. `xs_ahead` counts taken predictions when the ahead BTB is valid. `xs_micro` counts predicted returns with a usable micro stack and verifies the selected target against that stack. `xs_redirect` counts FTQ redirects into the image independently of S1 acceptance. For the shared leaf, 31 of 37 predicted returns used the micro stack. Its targets were 0x80000014 and 0x8000001c.

Pyrope counts accepted S1 taken predictions, micro stack uses and taken predictions from the ahead BTB. `mainHit` counts accepted windows with any matching main or victim entry. `tageHit` requires a matching conditional with a tagged provider. Both can include candidates after the first taken branch. `s2Override` and `fetchRedirect` count S2 and S3 corrections respectively. `trainConflict` counts cycles held by a TAGE bank conflict. A backend flush can also reflect a memory replay or trap. The sampling windows and stages differ. These counts cannot give a branch misprediction rate. [Paired RTL tests](../../README.md) drive the same inputs to individual blocks.

## Load and store forwarding

The [stock measurements](results.csv) include eight new programs. Each row below gives the retirement interval ending at the first dependent load. The first two columns of cycle counts use different processors. Both use the same instruction image. The last two programs use identical nonzero backing bytes. `warm` reads the line and fences before the halfword store.

| Image | Stores and dependent load | Stock cycles | Pyrope cycles |
|---|---|---:|---:|
| s2s | Two scalar stores, scalar load | 49 | 2 |
| s2v | Two scalar stores, vector load | 31 | 4 |
| v2s | Vector store, scalar load | 27 | 5 |
| v2v | Vector store, vector load | 30 | 4 |
| mixed | Vector store, younger scalar halfword, vector load | 30 | 4 |
| partial | Halfword at offset six, vector load | 39 | 32 |
| lowpart | Halfword at offset zero, vector load | 22 | 29 |
| warm | Same low halfword on a resident line | 5 | 4 |

Retirement intervals include any delay from older instructions and can be zero when instructions retire together. Pyrope reports `vectorFull` or `vectorPartial` at S2, including repeated checks while stalled. `vectorRead` marks S3 completion. In the original `vector` program both register loads find every byte on the first check. In the experimental reference both pipes miss on the first check and replay 26 edges later. Those attempts can begin before the older store retires. The port still starts vector loads at the ROB head. Its shorter interval reflects the lack of speculative issue and replay in this path.

### Reproduce the forwarding traces

Use the checkout and environment from [Reproduce](#reproduce). The probe compiles a separate copy of the pinned Verilator evaluation loop and relinks it with the existing objects. It leaves the RTL and the original emulator intact.

```bash
work=$(mktemp -d)
python3 -B sim2/ipc/forward_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
EMU="$work/probe/emu" sim2/ipc/check.sh s2s s2v v2s v2v mixed partial lowpart warm
# Set traces to the directory printed by check.sh.
python3 -B sim2/ipc/forward_trace.py "$traces"/{s2s,s2v,v2s,v2v,mixed,partial,lowpart,warm}.log
```

For the [experimental vector trace](forward-vector.csv), point `NOOP_HOME` at the experimental checkout, repeat the first two commands with a fresh work directory, then run `VECTOR_PATCH=1 EMU="$work/probe/emu" sim2/ipc/check.sh vector`. Pass the resulting `vector.log` to `forward_trace.py`.

The decoder joins each S2 attempt to the next edge's S3 result on the same pipe and checks the physical address and mask. Compare intervals only. The probe counts rising evaluations independently of the DiffTest cycle counter. Masks show the raw byte enables on each attempt. A retry can request a narrower mask than the original vector load. The `full` signal includes miss responses and grants, so by itself it cannot identify the forwarding source.

* In the [stock trace](forward-stock.csv), `v2v` sees no store bytes at edge 8335 and reports both a cache miss and a memory ordering conflict (`nuke`). At 8365 the store buffer covers all 16 bytes. The retry requests mask `0001` and succeeds.
* On the cold `lowpart` retry both pipes see `0003` from the store buffer and `ffff` from the miss response. With the same backing bytes, `warm` reports a conflict without a miss at 8392. Three edges later both loads see `0003` from the store queue and read the remaining bytes from the cache. Signatures check the nonzero bytes beyond the store.
* In the experimental `vector` run both pipes see a store buffer mask of `ffff` and a valid grant on the retry. The trace cannot attribute completion to the store buffer alone.

## Measurement

* Boot the identical machine image at 0x80000000. XiangShan uses 128 MiB of simulated RAM. The Pyrope standard wide system has 128 KiB of backing SRAM with both external interfaces enabled. The images, signatures and data sets fit in both. The different memory systems remain a major timing difference.
* Keep all 16 upstream DiffTest slots in order. For a compressed ROB group, expand `1 + nFused` sequential PCs at that cycle, stepping by each instruction's encoded length. The Chisel trace reports expanded opcodes for compressed heads. Check the width flag, uncompressed heads, total count, ordered PCs, first breakpoint and masked signature stores. Pyrope checks the breakpoint and memory signature in simulation. NEMU checks XiangShan. This does not compare every register or all intermediate memory effects between cores.
* Measure cycles from the first guest retirement through the last inclusive. Exclude boot, initial cache clearing and the final trap on both systems. This differs from the reset-to-breakpoint window used in the two-Pyrope-system regression. Never divide a partial instruction count by elapsed cycles for a failed program.
* [Results](results.csv) record absolute gaps between consecutive retirements in each design. For example, `9@0x80000020(58/34)` means instruction nine retired 58 cycles after instruction eight in XiangShan and 34 cycles later in Pyrope. A retirement gap can reflect an earlier instruction or resource conflict.

The last two columns of each instruction CSV list events in the interval after the previous retirement through the current one. For several instructions retiring together, only the first receives events. The companion `<program>.events.csv` records the complete event stream, including observations before entry and after the last retirement. The offset is relative to each system's own first guest retirement. A blank retirement number places the event outside the measured window. Chisel reports DiffTest refill addresses and store addresses with byte masks. Pyrope reports the signals from [Monitor](Monitor.prp). Signals can include speculative activity, prefetches and other outstanding requests. Coincident events alone cannot identify the instruction responsible.

## Historical observations on the stock build, December 23, 2026

1. **Vector retirement.** In `vindex`, `vector` and `divide`, both systems reach the configuration instruction at 0x80000010. XiangShan's ROB head remains at 0x80000014 (`vid.v`) until the 15,000-cycle stuck check at cycle 23,285. Its diagnostic advances NEMU one instruction after the timeout. The printed register differences therefore do not establish an arithmetic fault. The otherwise identical `vmove` control writes and stores the expected vector. Initializing v0 or v2 with a move before the index instruction also left it unretired through cycle 8,700. The decoder selects `vmpu`, but none of the configured vector execution units accepts it. The dependent store waits for physical register 47. In `vscalar` a separate `vmv.v.x` reads zero where NEMU expects eight copies of 0x80. The stock backend ties the integer operand bus to zero. Pyrope still serializes vector instructions at the ROB head.
2. **Memory traffic.** The hot and conflict programs have the same 262 dynamic instructions and 40 dependent loads. Cycling through five lines in one four-way set instead of one line adds 719 cycles upstream and 456 in Pyrope. Pyrope records 2 versus 40 demand D-cache allocations including the signature store. Its L1 writes through to L2. The port retries when every replacement way is reserved. XSCache has additional ownership state, MSHR dependencies, grant and release traffic, prefetchers and a 32 MiB outer cache in this system. The miss path into host SRAM cannot reproduce those interactions. Trace request acceptance, grant beats and replay before changing latencies.
3. **Retirement and scheduling.** Instruction two retires with instruction one upstream and a cycle later in Pyrope on the original seven completed images. The Pyrope ROB lacks XiangShan's compression and paired slots. Track readiness, dispatch, bypass and commit separately. The dependent chain has similar total IPC but a gap of 19 versus two cycles at retirement 25.
4. **Division and replay.** At retirement 15 in `throughput` the Pyrope gap fell from 65 to nine cycles with the SRT16 unit. The upstream group has zero gap there. The refill pipeline lengthened the full window from 180 to 192 cycles. The fetch changes brought it to 195 versus 143 upstream. On `replay` a divide by one now takes the special path, so an additional long dependency chain exercises speculative load recovery under stalls. Keep the original program for cross-core measurements.

### Isolating the divider

On `vquot`, both systems spend ten cycles from retirement of the second immediate move at PC 0x80000018 to the signed divide at 0x8000001c. Both retire the store one cycle later. The store event in DiffTest follows four cycles after retirement. Pyrope accepts the write into its buffer at cycle 51 and records a D-cache miss at 54, after the measurement window. The component test also checks the Yunsuan latency report and flush at the divider interface.

These matching intervals leave a large difference earlier in the program. The full retirement spans are 55 and 17 cycles. The three intervals ending at the `mstatus` write, `vsetivli` and the first vector move are 18, 19 and five cycles upstream. Each takes one cycle in the port. These intervals account for 39 cycles. Pyrope also takes one additional cycle to retire the second instruction, giving a net difference of 38. Inspect the pipeline flush and restart after the CSR write before attributing this to vector execution latency.

### Isolating warm-loop and retirement differences

In the per-instruction CSVs for `hot` and `conflict`, the five setup
instructions precede eight 32-instruction laps. Sum the gaps at
retirements 102 through 261 to isolate the last five laps, excluding
the signature store. Run in the output directory of a successful check.

```sh
for image in hot conflict; do
  awk -F, '$1>=102 && $1<=261 {xs+=$5; port+=$6; n++}
    END {if (n!=160) exit 1; print FILENAME, xs, port}' "$image.csv"
done
```

The final five hot laps took 153 and 156 cycles respectively. The
conflict laps took 524 and 404. Thus 123 cycles of the discrepancy in
the conflict penalty remain late in the loop. Instrument L1 misses and
L2 hits through grant completion before attributing this to any one
stage.

For `dependent`, counting distinct values in the two cycle columns
gives 51 upstream cycles with a retirement and 259 in the port. After
expanding compressed groups, the largest batches contain 14 and four
guest instructions respectively. Similar total spans hide a very
different retirement distribution. The expanded count is distinct
from the number of physical commit slots.

## Simulation measurements

Run from `lhdsuite/xs` with `LIVEHD` pointing at the source tree and
`lhd` and Verilator on PATH. Use a fresh work directory for each build.

```bash
WORK=$(mktemp -d) sim2/check_edges.sh
WORK=$(mktemp -d) sim2/check_edges.sh --program counter --no-stalls
```

The first command runs the same 512-word WideSystem on two engines.
Both benches reset, clear all words, load identical images and apply
the same external enables and fault injection. The native monitor
registers the pre-edge signals that the RTL bench samples immediately
before rising clock edges. The comparison checks the full issue mask,
retirement count and ordered PCs, traps, active causes and final signatures.
It includes idle cycles during execution. Both engines use zero initialization.
All 30 programs agreed across 8,078 execution cycles and 3,132 retirements.
The stock comparisons above use a larger host memory and continuous enables.

One local wall-clock sample per stage, in seconds, on December 24, 2026.
Parallel jobs shared this machine. The stock RTL generation sample comes
from the original clean build. The simulator was rebuilt from that RTL.

| Step | DefaultConfig SimTop | Pyrope WideSystem |
|---|---:|---:|
| Generate RTL | 405.28 | 25.55 |
| Verilator C++ generation | 468.43 | included below |
| Build simulator | 158.90 + 1.49 | 155.22 including C++ generation |
| Counter with Verilator | 121.01 | 0.99 |
| Counter with native LiveHD, including compilation | — | 68.54 |
| 30 stalled programs with Verilator, execution only | — | 41.22 |
| 30 stalled programs with native LiveHD, including compilation | — | 72.71 |

Stock used Verilator 5.032, 48 make jobs and OPT_FAST=-O0. Its archived
command needed the DiffTest spikedasm object restored at link time.
The two build figures include the first link attempt and the incremental
relink. Pyrope used Verilator --binary --timing with 12 jobs. The 155.22 s
build contains all 30 programs. The second command above builds a
counter-only bench, which took 242.10 s under concurrent load.

Stock ran 8,451 simulator cycles including boot and DiffTest with NEMU.
Its decoded DiffTest trace matched the archived run byte for byte.
WideSystem starts from a loaded SRAM, executes 287 counter cycles after
setup and has a smaller hardware and verification scope. The measurements
describe development turnaround. They cannot establish a language speedup
or replace the guest retirement spans used to calculate IPC.

## Floating-point load replay

The first FSD and FLD in `floating` access 0x80000400. Both machines now
launch their address operations together. At S2 the load has no SQ bytes,
a cache miss and an overlapping newly resolved store. Stock S3 selects
the miss (0x40). The [trace](fp-load.csv) measures retries and responses
relative to each machine's first S2 attempt. The probes use different
cycle origins from DiffTest.

| Event | DefaultConfig | WideCore |
|---|---:|---:|
| L2 hint | +26 | +34 |
| Last grant or refill | +30 | +37 |
| Next S2 attempt | +30 | +39 |
| Retirement gap from FSD to FLD | 36 | 41 |

The stock instruction request for this line reached L2 S3 at −24,
the instruction refill reached S3 at +18, and the data lookup hit at
+24. The WideCore instruction refill appeared at +32. The two refill
points are at different pipeline boundaries. Comparing the L2 hint and
retry intervals places eight of the nine extra cycles before the hint.

The previous WideCore launched STA while a write to mstatus was pending.
The load encountered a known store address with missing data and retired
five cycles after the store. CSR writes now wait for the ROB to drain,
block younger dispatch and flush on an FS enable transition. An address
match alone cannot cover a D-cache access. The status write retires
after 18 cycles in both cores. The writes to fflags and frm and the
read of fcsr each have a 12-cycle retirement gap in both cores.

Run from xs with a separate probe directory and the pinned stock build.
Use the directory printed by check.sh for `traces`. The probe and monitor
operate on a relinked emulator and an isolated copy of the Pyrope tree.

```bash
python3 -B sim2/ipc/fp_probe.py "$NOOP_HOME/build/verilator-compile" "$work/probe"
FP_TRACE=1 EMU="$work/probe/emu" sim2/ipc/check.sh floating fpissue vmove s2v
python3 -B sim2/ipc/fp_trace.py "$traces"
python3 -B sim2/ipc/miss_trace.py "$traces" floating
```

The FP and pipeline monitors use the same trace output. Run them separately.

## Isolated vector division

Run `sim2/ipc/check.sh vfdivide` with the stock DefaultConfig emulator.
The [summary](vfdivide-summary.csv) and [retirement log](vfdivide.csv)
cover the 14 instructions through the last signature store. The breakpoint
at 0x80000038 terminates the comparison. Both implementations store four
single-precision ones and clear flags.

The largest gap occurs between the first fence and the divide at
0x80000024. The divide retires 27 cycles later in stock RTL and five
cycles later in Pyrope. Each fence also takes 15 cycles between
retirements on the reference and two on the port. The three gaps account
for 48 of the 62 extra cycles. These intervals include scheduling, stalls
and retirement. Isolating execution latency requires issue and writeback
timestamps. See the [module checks](../../README.md#translation-protection-and-vector-fp)
for coverage and the remaining failures in the broader guests.
