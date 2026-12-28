# XiangShan in Pyrope

This is a manual, partial port of [XiangShan kunminghu-v3](https://github.com/OpenXiangShan/XiangShan/tree/d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2/src/main/scala/xiangshan).
The source revision is `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`.
The older [XiangShan benchmarks](../xiangshan/) remain independent.

See the [ASAP7 comparison](sim2/reference/asap7/README.md) for per-block flop and cell counts with all inferred RAMs opaque.

## Vector arithmetic and memory issue, December 28

[Checkpoint 74](sim2/reference/vectorlane.md) adds widening, narrowing,
carry, borrow, multiply-accumulate, clipping and Zvbb operations.
A widening add can reserve two destinations on the load wakeup edge.
The load, add and store in vaddWide retire on the stock cycles.
The first load of dualGroup and the store of groupForward still retire
one cycle early. Nine programs match the checked architectural state.
Four further stock runs are incomplete and excluded.

## Dual vector load returns and coherence ordering, December 27

[Checkpoint 73](sim2/reference/ordered.md) adds paired load returns,
a registered vector load completion, dirty LLC replacement and
same-line retry ordering. The last four LMUL8 instructions now retire
on the stock cycles. Across the broader timing suite, 392 of 1,018
retirement timestamps match. The port remains partial.

## Concurrent loads and coherent homes, December 27

[Checkpoint 72](sim2/reference/routed.md) adds interleaved homes,
pipelined slave reads, single-owner direct transfers, concurrent
vector load tickets and permission-only full stores. All 237 block
checks passed. The LMUL8 program improved from 177 to 142 cycles
against 134 in XiangShan. Whole-core timing and memory inventories
still differ. The selected-child hierarchy checks were inconclusive.

## CHI channels and multi-register vector forwarding, December 27

[Checkpoint 71](sim2/reference/fabric.md) covers dirty L2 releases,
home recalls, credit retries, grouped vector forwarding and
[architectural comparisons](sim2/ipc/README.md#comparing-architectural-state).
All seven paired programs agreed on the checked results. The LMUL8
load still took 24 cycles from setup versus eight in stock.

## Overlapping transactions, December 27

[Checkpoint 70](sim2/reference/parallel.md) adds simultaneous same-bank
requests, paired transfers into the IFU and merged vector load forwarding.
The report covers the new tests and the remaining protocol limits.

## Coherent harts, paired fetch and load forwarding, December 27

[CoherentSystem](core/pyrope2/CoherentSystem.prp) connects multiple
WideSystem cores to a banked CHI home. The single-core frontend now
issues paired speculative lookups. The backend handles late FP returns
and full-register vector load speculation. The [verification report](sim2/reference/multihart.md)
describes the protocol boundaries, directed tests and remaining gaps.

## FTQ way lookup, load dependencies and CHI, December 27

The [default core](sim2/reference/transactions.md) now uses a 32-entry
WayLookup queue, tracks speculative load dependencies through integer
issue, and models request, snoop, data, copyback and retry transactions.
The component comparisons include Verilator against stock RTL and
[bounded and full proofs](sim2/reference/transaction-lec.csv).
The CHI fabric, speculative issue and paired fetch paths are partial.
See [per-instruction timing](sim2/ipc/README.md) for remaining differences.

## Integrated instruction fetch and grant tracking, December 27

The default wide core connects the prefetch, main, data and miss
controllers to the instruction SRAMs. Integer and FP load wakeups
respect the ROB redirect cut. Each L2 slice tracks outstanding grants
through acknowledgement. The [integration report](sim2/reference/structural.md)
records the tests, configurations and remaining protocol differences.
[Instruction timing](sim2/ipc/README.md) still diverges on several kernels.

## Structural integration, December 27

The [hierarchy comparison](sim2/reference/structural.md) tracks 67
selected resources under XSTile, OpenLLC and WideSystem. It includes
the register cache, stride prefetcher, pooled load walks, renamed
vector extrema and the fetch trigger and metadata paths. The
[instance counts](sim2/reference/structural.csv) are an integration
check. The timing comparison still has divergent instruction events.

## Load and store issue and replay, December 27

[Timing traces and test coverage](sim2/ipc/README.md) for `c5cd3520`
include both mixed vector and FP replay tests. This remains a partial
port. Agreement on a program's total cycles can hide different retirement
groups and issue times.

* [MemoryDispatch](mem/pyrope2/MemoryDispatch.prp) uses the registered
  queue occupancy and incoming operations to choose a bank. Loads and
  stores select their oldest ready operands within each bank. A queued
  load retry uses the port that won replay arbitration.
* [IntRename](backend/pyrope2/IntRename.prp) folds eligible same-register
  LUI and ADDI or ADDIW pairs in one compressed run. The pair uses one
  destination and one ALU operation. Both instructions remain in the trace.
* [IntRob](backend/pyrope2/IntRob.prp) can retire an aligned group of
  integer stores across sectors and lines, up to the commit width and
  available buffer space. Translation, protection checks, split stores and
  FP stores still use the ordered port. [StoreTransfer](mem/pyrope2/StoreTransfer.prp)
  preserves the retired group across redirects and drains up to two
  sectors per cycle. Vector load invalidation covers every member.
* A load rollback retains older outstanding loads, unresolved stores,
  ordering checks, integer and FP issue state and renamed vector parts.
  [StoreSet](mem/pyrope2/StoreSet.prp) rewinds the extended SQ pointer.
  [FpBackend](backend/pyrope2/FpBackend.prp) rebuilds the speculative map in
  ROB order. [VecRename](backend/pyrope2/VecRename.prp) restores surviving
  row and destination counts independently, including partial groups.
  Early reclamation still requires a stable store-set redirect inside the
  retirement window and an idle ordered port. A deeper prefix, an older
  fault or a serial operation can require precise recovery at the head.


## Rollback dispatch and L2 hit timing, December 27

[Program traces](sim2/ipc/README.md) for hardware `b2e75cd9` cover
1,658 retirements. The first two RAW requests occur at cycles 96 and
112 on both cores. Pyrope can now dispatch the corrected path while
older loads and stores finish. Replay128 spans 297 cycles against 299
in stock XiangShan. The cores still disagree on individual requests
and retirement groups.

* [RenameBuffer](backend/pyrope2/RenameBuffer.prp) drains committed
  mappings and walks the surviving destinations up to the violating
  load. The RAT replays aliases without spending free registers. An
  older redirect can supersede the walk.
* [IntRob](backend/pyrope2/IntRob.prp) and
  [RobEntries](backend/pyrope2/RobEntries.prp) release the suffix at
  a physical entry or half-entry boundary. The load restores the
  allocation counters it sampled at dispatch. The SQ preserves
  committed stores and older speculative stores with resolved addresses.
  At that checkpoint early release required store sets, a stable cut, a surviving
  prefix within the retire window, at most one older integer load and
  no outstanding non-memory execution. Other paths retain precise
  retirement recovery, including FP and vector work in the prefix.
* [L2Slice](cache/pyrope2/L2Slice.prp) registers directory-hit hints
  while refills retain their earlier path. After a second fast-retry
  rejection, [LoadQueueReplay](mem/pyrope2/LoadQueueReplay.prp) waits
  for S3 before selecting another request. Conflict spans 1,027
  cycles against 1,018 in stock.

## Memory-order recovery, December 27

The [trace comparison](sim2/ipc/README.md) covers hardware
`451a1bb3`. XiangShan and Pyrope execute the first 14 Replay128
divisions at identical PCs and cycles. Both first request load rollback
at cycles 96 and 112. Fetch recovery and subsequent retries still diverge.

* [Integer issue](backend/pyrope2/IntIssueQueue.prp) retains the age of
  a divide rejected during operand gather. Other divides can try while
  the rejected entry awaits feedback. The divider holds its own control
  and reserves the shared write port before completion.
* The [miss file](cache/pyrope2/MissFile.prp) records which requests
  L2 accepted per channel. Unsent acquires take priority over polling.
  A [queued load](mem/pyrope2/LoadQueue.prp) retries from its saved
  virtual address, including when the original access crossed a word.
* [LoadQueueRAW](mem/pyrope2/LoadQueueRAW.prp) marks affected loads
  immediately. The registered selector chooses the oldest by circular
  ROB age. A 24-bit sector alias can trigger a conservative replay.
  Store forwarding still checks the full address.
* [RedirectGenerator](backend/pyrope2/RedirectGenerator.prp) arbitrates
  load replay against branch recovery. A replay discards the load and
  later parcels from the fetch packet and suppresses branch training.
  Older work drains before the precise ROB flush. The port still lacks
  independent dispatch of the corrected memory path during this drain.

## Speculative store data, cache conflicts and replay, December 27

Hardware `0108f6af` uses LiveHD `ae120c54f`.
[Cycle comparisons](sim2/ipc/README.md) cover 18 images against stock
XiangShan. All signatures and expanded PC streams agree through the
first breakpoint. Timing still differs.

* [VecRename](backend/pyrope2/VecRename.prp) supplies physical source
  tags and readiness for the oldest waiting unit-stride vector store.
  [Vector](backend/pyrope2/Vector.prp) collects two independent 16-byte
  sectors per cycle and kills speculative ownership on recovery.
  [StoreTransfer](mem/pyrope2/StoreTransfer.prp) can retire a complete
  group at the ROB head, drain two sectors at a time across redirects
  and forward the remaining bytes to younger loads. This path requires
  full, unmasked, naturally grouped stores of four or eight sectors,
  matching EEW and SEW, two store pipes and a 32-byte aligned range
  in unprotected bare memory. Address execution remains ordered.
  Other cases retain the restartable path.
* [DCache](cache/pyrope2/DCache.prp) keeps tag lookup active on data
  bank contention. [MissFile](cache/pyrope2/MissFile.prp) allocates
  distinct demand lines concurrently and merges same-cycle followers.
  Acquires still arbitrate per channel. [L2Slice](cache/pyrope2/L2Slice.prp)
  holds conflicting hints by MSHR and reserves the hint port for the
  configured number of data beats. This does not reproduce all of the
  stock hint queue or speculative reservation behavior.
* [LoadQueue](mem/pyrope2/LoadQueue.prp) sends a fast retry straight
  from S3 to S0 with its saved address, gives a split tail precedence
  and reschedules displaced reads. Repeated rejections enter replay.
  A queued replay wins over ordinary ready loads on its port.
* [IntRob](backend/pyrope2/IntRob.prp) can publish ready vector results
  and accept a following scalar store in one row. A known fetch or
  writeback fault limits retirement to one physical entry and also
  constrains store selection. Full stock precommit, vector grouping
  and replay recovery timing remain open.

LiveHD and Verilator agreed on 58,831 sampled edges and 312 retired
instructions across seven images of the Pyrope core. The regression
suite passed 263 boot tests across nine profiles, four privileged
comparisons, 184 block tests and 45 trace-analysis tests.

The [59 component checks](sim2/reference/issuereplay-lec.csv) returned 31 full proofs, 25 bounded proofs and
3 inconclusive timeouts with no refutations. The inconclusive cases
were `swap/LoadQueueReplay`, `reduced_lec/rar` and `connected_lec/replay`. The new four-cycle
`MissDemand4x2` check compares four demand lanes with generated
MissQueue leader, rank and acceptance equations. A two-entry set
models ownership of four possible lines. The check assumes one
alias, mergeable owners and no cancellations, prefetches, atomics
or speculative reservations. Integrated queues and whole-core
equivalence remain unproven.

## Store transfers, fences and mixed vector groups, December 26

Hardware `ee7a6c8a` uses LiveHD `ae120c54f`. The
[cycle traces](sim2/ipc/README.md) include 18 stock programs.

* [Fence](backend/pyrope2/Fence.prp) holds the store drain request
  until the committed queue and buffer are empty. Dispatch waits for
  older instructions and blocks younger work through recovery. FENCE.I
  invalidates instruction tags and saved way hits. It also discards
  late fills from pre-fence requests.
* [StoreTransfer](mem/pyrope2/StoreTransfer.prp) captures scalar and
  vector sectors before buffer admission. Two sectors on the same line
  can transfer together. A rejected transfer holds both payloads.
  Forwarding selects the youngest owner per byte across ring wrap and
  redirects preserve committed data. The scalar queue receives credits
  after acceptance. Different lines still share a single buffer write
  path. Stock precommit and speculative vector store timing remain open.
* [LoadQueue](mem/pyrope2/LoadQueue.prp) issues the second word even
  when the first needs replay. The joined request selects the head
  cause and corresponding cache line or store dependency on a head
  retry. A head exception can still terminate the access immediately.
  Older vector loads compete for ports without introducing a store
  dependency.
* [VecRename](backend/pyrope2/VecRename.prp) retains the configuration
  of each physical result and releases the exact number of destination
  tags for each retiring group. Legal full-length integer LMUL settings
  from VSETIVLI with rd=x0 can overlap older groups. Other settings use
  the ordered path. Scalar rename accounts for expanded destinations
  and VFEX0 capacity. The ROB still allocates one architectural slot
  per group.

All 263 boot tests, four privileged comparisons, 178 block tests and
44 trace-analysis tests passed. The [37 component checks](sim2/reference/transfer-lec.csv)
produced 20 full proofs, 15 bounded proofs and two inconclusive timeouts.
The 12-cycle Fence check compares ready, done, drain and invalidation
signals against generated RTL with arbitrary input requests and buffer
stalls. It assumes writeback is always ready. The integrated queues
and full core remain unproven.
LiveHD and Verilator agreed on 58,875 sampled edges and 312 retired
instructions across seven images of the Pyrope design.

## Overlapping vector groups and store queue replay, December 26

Hardware `f9c4ebbf` uses LiveHD `ae120c54f`.

* [VecRename](backend/pyrope2/VecRename.prp) tracks a separate entry for
  each physical destination. Ready parts of an LMUL2, LMUL4 or LMUL8
  integer instruction can issue alongside older groups. Each instruction
  becomes ready after all its parts have completed writeback. The
  speculative map can forward an individual result earlier. The tests
  check overlapping move and add, partial retirement, recovery and
  repeated recycling in the narrow configuration.
* [StoreQueue](mem/pyrope2/StoreQueue.prp) checks the whole requested
  byte range within a 16-byte sector when choosing the youngest
  matching store. Multiple matches replay unless the youngest covers
  every requested byte. Retired entries continue to participate in
  forwarding until the physical queue releases their credits. Two
  transfers can share a cycle. A crossing store uses both ports.
  The port reserves buffer space at retirement and models the release
  stages separately. It still lacks XiangShan's complete virtual store
  queue, precommit path and independent transfer FIFO.

The [diagnostics](sim2/ipc/README.md) compare 18 images. LiveHD and
Verilator agreed across six Pyrope images on 50,474 edges and 296
retirements. All 263 program tests, four privilege tests and 171 block
tests passed. The [36 LEC cases](sim2/reference/overlap-lec.csv)
yielded 20 full proofs, 14 bounded proofs and two inconclusive timeouts.
The new sector comparison uses the lane-zero S1 expression extracted
from stock ForwardModule. The integrated queues have simulation
coverage only.

## Vector execution and retirement, December 26

Hardware `a72deb42` uses LiveHD `ae120c54f`.

* [VecRename](backend/pyrope2/VecRename.prp) assigns eligible operations
  to four issue banks with 16 reservations per bank in the wide configuration.
  The banks select independently. Moves use VFEX0. Register reads, bypass
  and writeback are staged. Immediate vector configuration can execute
  while older work drains. [IntRob](backend/pyrope2/IntRob.prp) can retire
  a ready prefix containing multiple vector writes. Register maps, dirty
  state and floating-point flags follow the retiring prefix.
* Selected aligned LMUL2, LMUL4 and LMUL8 integer operations execute in
  parts and publish their registers together. Only one such group can be
  active. Vector memory, divide and other ordered instructions still have
  a different schedule from XiangShan. The port lacks separate speculative
  VL and mask rename files.
* A matching branch redirect can restart rename and buffer corrected
  instructions before confirmation. ROB and load/store insertion still
  wait for confirmation. Older redirects discard the buffered work.
* Two eligible aligned integer stores to one 16-byte sector can transfer
  together. Overlapping bytes use the younger data. Both stores can
  forward through the registered dequeue acknowledgment. Adjacent vector
  store fragments can share one transfer within a cache line. Protected
  accesses retain their individual checks.

The [timing traces](sim2/ipc/README.md) show where execution and
retirement first diverge. The [component LEC results](sim2/reference/vector-retire-lec.csv)
include 42 full proofs, 16 bounded proofs and five inconclusive timeouts
with no refutations. The combined queue and retirement changes have
simulation coverage only. Tests include 256 groups of six vector instructions
with partial retirement and rollback, and backpressure, replay and faults
between adjacent stores. All 166 block tests, 263 program tests across nine
configurations and four privileged programs passed.

Native LiveHD and Verilator agreed on 67,033 edges and 248 retirements
across eight Pyrope programs.

## Vector rename and early recovery, December 26

Hardware `5d70d4fc` uses LiveHD `ae120c54f`. LiveHD now preserves writes
to dynamically selected output records and drops an old tuple alias
when a sibling scope declares a scalar with the same name.

* [VecRename](backend/pyrope2/VecRename.prp) takes ROB slots from dispatch.
  It renames VS2, VS1, the prior destination and v0, including dependencies
  within a group. Ready instructions can issue past a blocked older one.
  [Vector](backend/pyrope2/Vector.prp) writes physical results before
  retirement. Only retirement publishes a tag and its FP flags. A branch
  cancels younger issue by ROB age. A flush restores the speculative map
  and releases uncommitted tags.
* [XSConfig](common/pyrope2/XSConfig.prp) sets `vfPregs`, `vecEntries`
  and `vecLanes` to 128, 16 and 4 in the wide core and 48, 6 and 2 in
  the small core. These are port parameters. The shared issue queue
  does not reproduce XiangShan's split execution clusters, v0 or VL
  physical register files. The independent prefix covers single-register
  add, subtract, logic, moves, indices, comparisons, FP min/max, sign
  injection and classification. Scalar operands, grouped destinations,
  other FP operations, memory and configuration changes still serialize.
* [IntRename](backend/pyrope2/IntRename.prp) starts a saved RAT, free-list
  and rename-buffer restore on a matching execution redirect. Confirmation
  skips the second restore. An older redirect or trap can supersede it.
  Correct-path dispatch still waits for the retiring redirect.
* [SplitAccess](mem/pyrope2/SplitAccess.prp) checks both translations before
  a protected store can write bytes. It forwards the second physical line
  separately for noncontiguous pages. [StoreQueue](mem/pyrope2/StoreQueue.prp)
  retains the store through the registered buffer credit, including
  backpressure on a second line. Multi-match replay uses the extended
  dequeue pointer. This path still transfers one scalar store per cycle.

[Directed and randomized tests](sim2/vectorRename.prp) compare the renamed
path with serial execution using the same arithmetic. Across 256 groups
of six operations the test varies which prefix survives, compares flags
at retirement and reads all eight targeted 128-bit registers after each
flush. [vrename](programs/vrename.S) checks a dependency chain and a taken
branch over wrong-path writes. The [stock timing comparison](sim2/ipc/README.md#vector-dependency-chain)
stops before the first index operation retires. A second image using a
uniform initial vector matches all 55 guest PCs and the 64-byte result
but takes 37 more cycles in Pyrope. [Store tests](sim2/buffered.prp) include a
second-page fault, an invalid physical suffix and a stalled suffix.

The nine program profiles passed 253 tests. Four privileged programs
also passed. The 71 block simulation inputs passed 163 tests including
the generated ALU harness. Reassembly checked 69 images. QEMU matched
118 user-mode signatures across VLEN 128 and 256. See the
[instruction timing report](sim2/ipc/README.md) and
[formal results](sim2/reference/vector-rename-lec.csv).


The six-image native and Verilator comparison on the same Pyrope
hardware matched all 50,433 clock edges and 213 retirements. The 63 LEC
cases compare selected expressions, reduced modules and interfaces
against generated XiangShan RTL. There were 42 full proofs, 16 bounded
proofs and no counterexamples. RAT recovery, the two-port rename
table and both Rename interfaces reached the 600-second limit.
LoadQueueReplay exhausted its solver work budget. These results leave
the integrated queue and complete core unproved.

## Speculative memory execution, December 26

Hardware `8d4741d6` uses LiveHD `1834603db`. The compiler preserves
the source argument name when a register read follows a conditional
write. The [timing report](sim2/ipc/README.md) includes the differences
against pinned XiangShan at individual instructions.

* [LoadQueue](mem/pyrope2/LoadQueue.prp) reserves the next address cycle
  when a load spans two words. It checks each translation and store
  overlap separately, joins before sign extension and announces only
  the last beat. A failed first beat discards its tail. Either beat can
  force a replay. Store data waits name the SQ producer. Multiple partial
  forwards wait for dequeue past the load's older stores.
* [StoreBuffer](mem/pyrope2/StoreBuffer.prp) holds a committed second
  line across backpressure and redirects. Its pending bytes participate
  in forwarding. The late store checks include both words.
* [LoadTranslation](cache/pyrope2/LoadTranslation.prp) has one walk
  context per scalar load lane. It merges duplicate VPNs, broadcasts
  matching PTE responses and arbitrates a single TLB refill. Masked
  pointers and data triggers are checked before the lookup. A guest
  page fault is rechecked at the ROB head for the faulting GPA.
* [Vector preview](mem/pyrope2/VectorAccess.prp) can use an idle VS2
  port for indices, v0 for active bytes and an idle scalar TLB port.
  A pending vector producer blocks register-dependent preview.
  A mapped preview covers one element. The matching physical address,
  slot and mask are checked at the head before any result is consumed.

The final regression passed 155 module tests and 248 program runs
across nine configurations. Native LiveHD and Verilator agreed on
33,645 edges for vload, vstore, vector and unaligned. Before the masked
and indexed preview changes, the same comparison agreed on 50,330
edges for specChain, replay, unaligned, floating, fpports and copy.
These are simulator comparisons of the Pyrope design.

[Formal evidence](sim2/reference/split-load-lec.csv) covers 38 checks
during this interval. The new ForwardModule comparison uses the actual
S2 byte endpoints from the generated RTL and the same predicate as
StoreQueue. The sweep includes interface substitutions and individual
expressions. There were 28 full proofs, six bounded proofs and four
timeouts without a counterexample. The connected DCache and NewLoadUnit
hit the wall deadline. LoadQueueReplay and the reduced FP queue exhausted
their work budgets.

At that checkpoint the differences included the retirement boundary for branch repair,
vector register renaming and independent issue, protected split stores
and replay timing. A vector preview still covers only the first beat
at zero vstart. The scalar load datapath uses eight-byte words where
the reference detects splits at a 16-byte boundary. These differences
preclude treating the two cores as interchangeable.

## Speculative load execution, December 26

Hardware `d5ee6450` adds [load wakeup](backend/pyrope2/LoadWake.prp)
and [speculative translation](cache/pyrope2/LoadTranslation.prp).
Both are active in the default wide core. Set `specWake=false` to wait for
load writeback or `specTlb=false` to send protected loads to the ordered
path. The existing `loadSpeculation` setting controls store ordering and
vector overlap independently.

* S1 reports the load pipe, ROB slot and destination. S2 selects dependent
  instructions and bypasses their register reads. In S3 a matching
  response supplies the data. Replay, fault or missing data cancels only
  the affected consumers. The integer queue keeps each canceled row and
  its age. A canceled branch cannot redirect fetch. The load and store
  queues retry a failed base or data read independently.
* FP physical zero is a valid destination. FP issue tracks both the
  normal bypass and an earlier fused addend. A cancellation clears the
  corresponding issue stage and port reservation even during a stall.
* Each load pipe probes the existing configurable load TLB. A separate
  walker uses the shared page cache after ordered requests and fetch.
  A mapped load can start translation before older stores retire. It waits
  for their physical addresses to reach the store buffer before sampling
  data. PMP is checked again on a hit. Translation faults retain the
  virtual address until the ROB handles the exception.

[Timing and retry traces](sim2/ipc/README.md) describe the two switches.
The [67 formal checks](sim2/reference/speculation-lec.csv) include
four new cancellation expressions extracted from the pinned RTL.
There are 26 full proofs, 38 bounded proofs and three inconclusive
timeouts. NewLoadUnit reached the 600-second wall deadline. The load
replay substitution and reduced FP queue exhausted their work budgets.
The hierarchy checks retain surrounding Chisel logic. They do not prove
the full issue queues or core equivalent.

## Core integration and verification, December 26

The hardware checkpoint is `ad417bc3` with LiveHD `ca408b3e6`. The
[import inventory](sim2/reference/core-inventory.csv) follows both systems
through relative imports. WideSystem reaches 147 of 177 XS source files
and six shared Chipyard files. A file may contribute only a type or a
helper. The counts give an upper bound on integration. For example, the
core shares address comparison with FrontendTrigger, while its instruction
breakpoints use the decode PC and ordered trap path.

| Area | WideSystem imports | XS source files |
|---|---:|---:|
| Common | 2 | 5 |
| Core | 3 | 6 |
| Frontend | 28 | 37 |
| Backend | 53 | 55 |
| Cache | 36 | 49 |
| Memory | 25 | 25 |

* The integer datapath now uses BusyTable's update function and the L2
  slice uses MSHRSelector. The vector path adds signed and unsigned
  extrema, saturating add/subtract, averaging add/subtract and scaling
  right shifts. Saturation is qualified by active bytes and committed to
  the sticky CSR. Aligned translated vector stores enter the store
  buffer after address, privilege and watchpoint checks. The four rounding modes use the current VXRM.
* A shared cache backs both page walkers. The default upper levels
  each have 16 fully associative entries. L1 has four sets and two ways,
  L0 has 64 sets and four ways. The lower levels use eight independently
  valid words per line. Refills install only the returned word. PMP and
  nested permissions are still checked by the walker. Concurrent requests
  to the same physical PTE can consume one response. Page-cache hits can overlap store drains.
  At this checkpoint walk misses used the commit port and translated loads waited at the ROB head.
* A physical LR/SC reservation follows the MainPipe 64-cycle counter
  with eight cycles of backoff. The cache holds probes to the locked
  block, and a subsequent LR observes the registered backoff. WRS.NTO
  and WRS.STO can wait on this reservation. The configurable short
  timeout defaults to 16 cycles, a port assumption.
* Software can program M-mode mcontrol6 address triggers for execution,
  scalar memory and vector memory. A data watch forces element-level
  vector accesses so a breakpoint can resume at vstart. TINFO advertises
  only the implemented format. Debug entry, icount and trap triggers
  still need their own paths.

Gaps at this checkpoint included speculative translated issue and replay, the independent
two-block IFU and FTQ, cache refill concurrency and coherence, and the
vector physical register, issue and bypass networks. The standalone IFU,
FTQ and I-cache pipeline files still sit outside the WideSystem import
tree. No whole-core equivalence or OS boot is claimed.

### Verification of the integration

* The 69 unit and component inputs ran 146 tests. Eight simulation
  profiles passed 234 guest runs. QEMU matched 112 signatures across
  the two vector lengths. The new programs exercise fixed point,
  rounding, reservations and machine-mode triggers.
* [Retirement diagnostics](sim2/ipc/README.md) include the independent
  LiveHD and Verilator runs on the Pyrope core and four comparisons
  against the pinned XiangShan simulation. The stock vector programs
  remain open. The two simulators agreeing on Pyrope does not establish
  IPC parity with the original core.
* The [supplementary cases](sim2/reference/lec-extensions.csv) add
  symbolic fixed-point lane comparisons at 8, 16, 32 and 64 bits,
  memory trigger comparisons, trigger CSRs and the reservation counter.
  The twelve datapath checks and both memory trigger checks proved in
  full at their boundaries. The CSR pair and reservation proved ten
  cycles. The 68-cycle reservation run timed out at 600 seconds. A
  separate 80-cycle simulation exercises expiry and backoff.

To run the supplementary cases from this directory, reuse the RTL
and build paths described below with a fresh work directory.

```bash
python3 -B sim2/reference/lec_sweep.py "$WORK/extra" --extensions \
  --livehd "$LIVEHD" --rtl "$DEFAULT_RTL" --minimal "$MINIMAL_RTL" \
  --small "$WORK/small" --reduced "$WORK/reduced" --jobs 6 --timeout 600
python3 -B sim2/reference/lec_report.py --extensions "$WORK/extra" \
  --output "$WORK/extra.csv"
```

### Formal results

The [558 matched pairs](sim2/reference/lec-rerun.csv) and the
[20 supplementary cases](sim2/reference/lec-extensions.csv) use a
600-second deadline per case. The 578 results comprise 198 full
proofs, 243 bounded proofs, 137 timeouts and zero refutations. Timeouts
include 125 wall deadlines and 12 work-budget limits. They remain open.
The automatic default and minimal RenameTable_3 cases now prove six
cycles. Both XSCore and Backend hierarchy cuts timed out in both
configurations. The matching Frontend and MemBlock cuts proved in full.
These are substitutions within a common parent, as described below.

The runs span the compiler and hardware revisions during integration.
After the store changes we repeated 66 translation and store control
checks, with 12 full and 54 bounded proofs. They are already counted
in the inventory. The two new full-width comparisons cut the stock
MissEntry at its 32 byte-mux pairs for store merges and for the two
accepted refill beats. Those proofs cover the masked data operations.
Outstanding slot allocation, wakeup, forwarding and completion are
exercised by simulation.

### Store traffic

A committed store that misses can transfer its mask and data into
a pending entry keyed by physical line. The store buffer can then
drain another line. Loads overlay pending, draining and newer active
bytes in age order. A fence waits through the final merged write.
Rejected allocations use the tagged replay timer. The new drain
guest writes six cold lines, overlays one byte, fences and checks all
six values. An inactive PMP address write no longer restarts the
pipeline unless it supplies a writable TOR lower bound.

The [memory audit](sim2/reference/memories/README.md) reports the
extra LLC capacity separately. L2 banking and backend storage remain
open. Source size, passing signatures and individual proofs cannot
be used as evidence of matched microarchitectures.

## Ten-minute LEC sweep

[The per-case report](sim2/reference/lec-sweep.csv) uses the same 558
matched interfaces as the lint report. It includes different operations
on one datapath, sizes, configurations, connected modules, and hierarchy
cuts. In each cut the common RTL parent keeps its original logic. Unrelated
siblings can be external ports driven by the same symbolic inputs on
both sides. The result applies to this boundary and its substitutions.
The whole Pyrope WideSystem still lacks a pin-compatible XSCore interface.

* Default and minimal Frontend cuts substitute IfuUncacheUnit,
  ICacheReplacer, RvcExpander and VTypeGen. The focused comparison
  substitutes only IfuUncacheUnit and RvcExpander. The separate
  frontend suite also checks the full parent with Ifu, IBuffer, I-cache pipes and replacement, prediction
  fall-through, FTQ prefetch and resolution queues.
* Backend covers the integer ALU and branch logic, busy table, floating
  literals, vector configuration, rename tables and free lists. The focused
  comparison retains the original ALU data module.
* MemBlock covers CMOUnit, two ECC paths and load stages S2/S3.
  XSCore combines the paths through all three parents. The L2 and OpenLLC
  comparisons are separate.

After correcting the three failing cases, the sweep returned **182 full
proofs, 238 bounded proofs, 138 timeouts and zero outstanding refutations**.
Of the timeouts, 127 hit the wall deadline and 11 exhausted the solver
budget. The prior verdict column retains the original counterexamples
and the other reruns after the two hardware fixes. The automatic VL
rechecks timed out. The dedicated one- and six-cycle proofs cover the previously
failing step. The load-order prefix proved three cycles, while the longer
ten-cycle comparison timed out.

The source is lhdsuite `6906e5c2` with LiveHD `5b09bbd6a`. The sweep
reused the lint adapters for unchanged hierarchies and FP operations.
It regenerated the affected cases, including their enclosing parents,
after correcting the hardware. The CSV counts each case once.

For both DefaultConfig and MinimalConfig the automatic comparisons
returned the same results at the following boundaries.

| Hierarchy | Substitutions in the sweep | With Rename exposed |
|---|---|---|
| XSCore | Timeout | Timeout |
| Backend | Timeout | Full proof |
| CtrlBlock | Timeout | Full proof |
| Frontend | Full proof | — |
| MemBlock | Full proof | — |
| Region, ExuBlock, Dispatch | Full proof | — |
| Ifu, IBuffer, ICache, DCache, NewLoadUnit | Full proof | — |

The broader four-cycle frontend comparison timed out. The frontend
BPU comparison proved four cycles. The full L2 Slice substitutions
timed out, while the focused Slice cases proved ten cycles. All six
snapshot-generator specializations proved ten cycles. The 57 MMU
cases gave nine full and 48 bounded proofs. Of the 112 scalar FP
operation cases, 87 proved the requested bound and 25 timed out.

The runner gives each LiveHD process 600 seconds of wall time, including
elaboration and solving. It also sets the independent solver work budget
to 600. Wall time is measured under concurrent execution and includes
scheduling delays. The solver uses CVC5 in proof mode. The hierarchy
driver uses automatic engine selection except for explicit bounded cases.
A blank requested depth means automatic selection. A bounded result only
covers the recorded depth after initialization. Timeouts remain open.
The report checks that successful proofs have no trusted definitions or
ignored memories. A deliberately inverted prediction input on a separate
BranchUnit control produced a counterexample on both misprediction outputs.
The control is excluded from the counts.

Use the four reference directories from the lint instructions below and
a fresh output directory. Choose the job count to fit available memory.

```sh
python3 -B sim2/reference/lec_sweep.py "$WORK/lec" --livehd "$LIVEHD" \
  --rtl "$DEFAULT_RTL" --minimal "$MINIMAL_RTL" --small "$WORK/small" \
  --reduced "$WORK/reduced" --jobs 6 --timeout 600
python3 -B sim2/reference/lec_report.py "$WORK/lec" --output "$WORK/lec.csv"
```

A subset such as `--select '^reduced_lec/rar(_prefix)?$'` can run by itself.
The report checks the complete inventory and accepts multiple disjoint
run directories. Save each case's command, log and result together.
A wall timeout can leave a log without a solver JSON result.

[The hierarchy supplement](sim2/reference/lec-top.csv) records 26 checks outside
the sweep. It has 12 full proofs, four bounded proofs and ten timeouts.

* The four-cycle retries of XSCore, Frontend, Backend and CtrlBlock all
  reached the wall deadline. Automatic mode can prove a hierarchy by
  reducing matched children before comparing the parent. The explicit
  four-cycle runs impose a different workload.
* The `_cut` runs keep Dispatch and its busy table in CtrlBlock and
  expose Rename as a symbolic child interface. The two XSCore cases
  still compare 16 translated module types across Frontend, Backend
  and MemBlock.
* The `_reset` checks compare all outputs of the VL table on the first
  cycle after reset. The `_six` runs extend this to six cycles. All four
  proved their requested bounds.
* The eight `_wiring` proofs check the LiveHD Verilog to Pyrope round trip
  of the parent with all children exposed, including XSCore itself.
  They exercise generated interconnect separately from the manual port.
  For parents with edge-sensitive logic, the writer cannot use a clock
  as output data. The test gives directly forwarded child clocks their
  own shared symbolic input on both sides. This includes the case where
  that input equals the parent's clock.

```sh
LIVEHD="$LIVEHD" python3 -B sim2/reference/lec_top.py "$WORK/top" \
  --rtl "$DEFAULT_RTL" --minimal "$MINIMAL_RTL" --jobs 4 --timeout 600
```

### Load ordering on reset exit

The initial three-cycle RAR comparison refuted load-order replay.
The final edge of reset carried a valid cache-line release. The first
load after reset entered at age 7 with oldest 1. The next cycle an older
load at age 2 matched its folded tag. Although the two lines differ, the
CAM considers them aliases. Stock asserted the lane-zero replay bit
on the third checked step. Pyrope lost the prior release on reset and
returned zero.

The bypass now registers valid every cycle and captures the address
only on a valid release, matching the stock RegNext and RegEnable.
No assumptions were added to filter reset traffic. Verilator replay of
the saved solver inputs returned 1 on stock, 0 before the fix and 1
after. The full-size comparison passed 28,674 queries in 13,831 cycles.
Run `lhd sim sim2/releaseOrder.prp` for the directed reset test and
`bash sim2/reference/check_blocks.sh LoadQueueRAR` for the dual RTL test.
The three-cycle recheck proved and the ten-cycle run timed out.

### Held VL read on reset exit

The initial default and minimal `RenameTable_3` runs both refuted
at the first checked step. The one-row VL table has no address pins
in Chisel. Its Pyrope port type reserves one bit. Holding the read
through all nine reset cycles left that bit uninitialized. If it
started high, the pending write to row zero missed the bypass.
A zero-initialized simulation masked the error.

Replaying each witness with Verilator and setting the seven affected
held addresses to one gave a reference tag of 121 and an implementation
tag of zero. The fixed version selects zero for the one-row address,
omits that register and uses one held register per port on multirow
tables. The same traces now read 121 in both implementations.
`lhd sim sim2/rename.prp` includes a regression that drives the
otherwise unused bit high. It fails on the old code and passes on the fix.

## Linting matched interfaces

[The per-case report](sim2/reference/lint-pairs.csv) covers 558 comparisons.
Each row identifies a suite and a case. These include multiple configurations,
operations on the same datapath, reduced designs, direct replacements and mixed
hierarchies with common RTL on both sides. For example, the default XSCore
cut exposes 48,627 ports including cut wires. Its implementation retains stock
parents and replaces selected children. This does not establish whole-core
equivalence.

[The runner](sim2/reference/lint_pairs.py) builds each pair using the same
adapters as the LEC and swap tests. It compares names, directions and widths
in LiveHD's normalized Verilog, compiles both sides and runs Verilator lint.
For SV adapters Verilator sees the adapter source. For direct Pyrope cases
it sees emitted Verilog. The IFU's internal SimTop performance probes are
excluded as in the hierarchy tests. Source lint directives still apply.

All 558 interfaces matched, all graph checks completed, and neither compiler
reported errors in the final runs. 143 pairs had no recorded findings on
either side. The report distinguishes LiveHD graph suggestions, front-end
diagnostics (`compiler-warning`) and Verilator warnings (`v-`). Verilator
reported warnings on 149 reference cases and 209 implementation cases.
The most frequent implementation categories are UNOPTFLAT (181 cases),
PINMISSING (157) and CASEOVERLAP (72). Some overlap reports involve repeated
constant-false choices after specialization. Missing-pin reports include
unobserved outputs in wrappers. Feedback paths still need inspection,
especially around free-list and memory bypass logic. Counts overlap and
recur in parent modules.

Use a fresh work directory and the pinned split DefaultConfig and MinimalConfig
RTL. Build the two smaller reference sets with the pinned checkout in NOOP_HOME.

```sh
python3 -B sim2/reference/emit_lec.py "$WORK/small"
python3 -B sim2/reference/emit_lec.py --reduced "$WORK/reduced"
python3 -B sim2/reference/lint_pairs.py "$WORK/lint" --livehd "$LIVEHD" \
  --rtl "$DEFAULT_RTL" --minimal "$MINIMAL_RTL" --small "$WORK/small" \
  --reduced "$WORK/reduced" --jobs 10
```

Use `--select '^(default|swap)/ICache$'` for a subset. The runner writes
`summary.csv`, individual compile and lint logs, and `delta.json` for a port
difference. A tool error or interface difference makes the run fail.
Warnings are retained for review. LiveHD 5b09bbd6a fixed one-entry memory
address widths after the initial run at 3979cec17. The affected RatRecovery,
RenameTable1 and WritebackWithRedirectDelayQueue cases were rerun. The
writeback test now defines the stock queue outside its checking module.
The queue passed 10 cycles of bounded LEC and the Grant check passed six.


## Snapshot and memory transaction checks

[New results](sim2/reference/transactions-lec.csv) extend the reduced
comparisons below. Generate the reduced RTL once, then use fresh output
directories. The second command exercises harder bounds with a separate
work budget. A timeout leaves the requested depth open.

```sh
python3 -B sim2/reference/transactions_lec.py "$WORK/transactions" \
  prefix saved drain launch advance stores flight wake allocate \
  --small "$WORK/refs" --jobs 6 --budget 130 --timeout 490
python3 -B sim2/reference/transactions_lec.py "$WORK/deeper" pool slots rab \
  --small "$WORK/refs" --jobs 6 --budget 17 --timeout 350
```

* **Rename.** The eight-entry RenameBuffer and two-slot snapshot
  generator drive the reference pointers, commit and walk masks,
  completion and enqueue permissions. Arbitrary control inputs pass
  six cycles. Two 14-cycle cases capture two pointers, redirect on
  cycle three and supply new walk work on cycle five. One restores
  a selected pointer. The other drains pending commits first.
  The comparison omits destination payloads, RAT contents and free
  list data. The integrated integer RAT still selects checkpoints at
  retirement.
* **Stores.** Four entries track two allocation masks, the selected
  victim, indexed hit and replay responses, same-address dependencies
  and the five-bit retry timer. The 21-cycle run spans expiration.
  Address comparators and victim choice are outside this check.
  `StoreBuffer` supports independently tagged completions with
  `tagged=true`. The wide system still uses its single held cache
  request. The tagged interface has directed overlap, backpressure,
  out-of-order completion and retry simulations in `sim2/buffered.prp`.
* **Load replay.** The combinational allocation check compares all
  six window entries, both pointers, count, reserved mask and three
  candidate indices across one transition with legal index encodings.
  The five-cycle check connects the registered allocator to port
  ranking and the three arrival masks. The miss check covers delayed
  fill history, forwarding and keyword order for ten cycles. It uses
  the emitted four-bit MSHR identifiers. The integrated load queue
  matches physical line keys and gets first-beat-first hints.
  The slot exhaustion regression in `sim2/releaseOrder.prp` needs
  the LiveHD fix for loop-carried bit indices.

## Connected recovery and replay checks

Use the same reduced RTL and environment as below. Run the following
in a fresh directory after generating `$WORK/refs`.

```sh
python3 -B sim2/reference/connected_lec.py "$WORK/connected" \
  trim walk recovery wrapped initial stores tuned prefix sustained burst deep0 deep1 deep2 \
  --small "$WORK/refs" --jobs 6 --budget 180 --timeout 420
python3 -B sim2/reference/connected_lec.py "$WORK/short" bank0 bank1 bank2 replay \
  --small "$WORK/refs" --jobs 4 --budget 90 --timeout 300
```

[Results by case](sim2/reference/connected-lec.csv) use three interfaces.

* **ROB recovery.** A walk of entries 1 through 0 in an eight-entry ROB
  visits the same physical row twice with different masks. Comparing
  only row addresses ended the walk early. The corrected walk retains
  the wrap bit. The connected check drives both generated RenameBuffer
  and VTypeBuffer instances from the ROB walk logic. Row destination
  counts and type changes are symbolic. Snapshots and pending commits
  are disabled. A separate combinational check covers the surviving
  destination count when a redirect splits a pair.
* **Load replay.** Six entries feed three age detectors. The comparison
  observes each selection, held request, valid bit, advance and cooldown
  counter. It starts at the arrival, eligibility, priority, slot and
  cancellation inputs. Per-bank checks project these same signals with
  independent ready and kill inputs. The 21-cycle tests place all slots
  at the frontier with ready high. One varies the eligible mask, the
  other requires one candidate per bank per cycle.
* **Store pressure.** The eight-entry store queue drives the four-entry
  store buffer through the registered force and pressure decisions,
  eviction state machine and S0 issue check. Victim index, timeout and
  conflict are input boundaries. The integrated Pyrope buffer still
  drains in FIFO order with a single outstanding request.

The combinational check proved fully. Fifteen sequential cases reached
their bounds. The combined 18-cycle replay query exhausted its budget.
Splitting by output bank proved all three projections through cycle 18
with the full set of inputs. Each bank has independent state and reads
the same frontier. The combined query remains in the suite as a check
of the interleaving. LiveHD initializes unmatched state for these reset
runs. The results do not cover arbitrary initial state or deeper cycles.

See the [kernel traces](sim2/ipc/README.md) for the timing impact on
the wide core. The checks above cover control paths within each block.

## Reduced equivalence checks

[The results](sim2/reference/reduced-lec.csv) cover 14 areas at specific
interfaces. Each row names the logic compared. Some checks use a whole
unit such as the micro-BTB. Others extract a transition or output from
the generated RTL, for example the walk control in the ROB. Elaboration
of a parent module does not establish equivalence of the parent.

Use a populated, clean checkout at the revision above with its Mill
and firtool environment. Set `NOOP_HOME` to that checkout, `LIVEHD` to
the LiveHD checkout and `LHD` to its executable. Choose fresh directories.

```sh
python3 -B sim2/reference/emit_lec.py --reduced "$WORK/refs"
python3 -B sim2/reference/reduced_lec.py "$WORK/checks" --small "$WORK/refs" --jobs 7
python3 -B sim2/reference/reduced_lec.py "$WORK/recheck" trap cause force --small "$WORK/refs"
```

The [elaborator](sim2/reference/ReducedReference.scala) starts from
`MinimalConfig` and emits separate roots. Decode, rename and commit
are two-wide with eight ROB and rename-buffer entries. The issue check
has four slots and two selections. Three load ports need eight entries
for the read-after-read queue and six for replay. The scalar SRT divider
requires 32 or 64 bits. The vector unit retains the 128-bit interface.
The harness takes the actual store thresholds from the emitted
Constantin defaults, including values that wrap on narrow ports.

`proven-full` applies to the named comparison. `proven-bounded` covers
the reported cycles from reset. A solver timeout is inconclusive and
does not count as a completed bound. The runner saves each miter, log
and result under the case name and writes `summary.csv`. A counterexample,
unverified proof, build error or external wall timeout returns nonzero.


The reduced checks exposed two implementation errors. With two stores
in use and force-write previously asserted, the eight-entry queue kept
the request high. Chisel truncates the lower threshold of −1 to four
bits, so the request clears. The store buffer also uses its runtime
threshold of nine, even when the structural parameter is two.
For a delegated guest interrupt with ID 48 the vector was four bytes
early. Only IDs 2, 6 and 10 are renumbered. Both the PC and VS cause
checks exclude injected interrupts.

A separate micro-BTB witness at step four used address bits absent from
the Chisel port. The corrected test supplies both sides a 51-bit byte
address and compares the full target on a hit. It exercises fast and
misprediction training. The read-after-read test holds redirects low,
uses a fixed ROB head and supplies data-valid queries. The VSTD check
covers aligned full-register stores with masking disabled. End-to-end
issue selection, translation, vector memory and cache coherence require
additional checks before making a core-level equivalence claim.

## Execution and recovery checkpoint

The [native pipeline comparison](sim2/ipc/README.md#first-execution-and-native-retirement)
traces the first differing integer execution and ROB retirement in each
of 14 kernels. The [LEC inventory](sim2/reference/execution-lec.csv)
records the scope and bound for each result. The latest
[ASAP7 counts](sim2/reference/asap7/execution.csv) include the architectural
value trace registers. Array macros are opaque. These are diagnostic
checkpoints for the partial core.

* **Recovery.** The rename map and free list share branch checkpoints.
  A saved prefix includes a link destination, with separate bookkeeping
  for tag aliases. The ROB walks compressed rows after a redirect. Its
  RAB and vector-type completion inputs currently default to ready.
  Reduced snapshots passed through 10 edges, both free lists through
  six and the single-port rename table through four. RatRecovery and
  RenameTable2 exhausted their budgets.
* **Execution and fetch.** The integer scheduler registers transfers,
  the ROB sees registered completions, and a correcting branch uses a
  writeback delay queue. FTQ and RAS can begin recovery before commit.
  Dispatch still waits for commit confirmation. The ADDI alias detector
  passed with non-ADDI may-be-operations tied off. The 10-cycle
  writeback harness covers one port, one delay edge and same-slot
  cancellation. Dispatch LEC cuts 495 pins. Whole-pipeline behavior
  remains unproven.
* **Memory.** Younger entries leave replay selection on a redirect.
  The S3 writeback gate filters both integer and FP results. Reduced
  replay age and probe arbitration passed through 10 edges, and the
  load datapath passed through six. The serial conflict chain exposes
  distinct warm misses and writeback rejections.
* **Vector, FP and translation.** Four packed adder widths and the
  three floating predicate widths passed their operator checks. The
  scalar FloatCompare reference requires NaN-boxed narrow inputs.
  A vector-to-vector FP mask operation now reads its second vector.
  Four FP scheduler checks timed out. Comparative simulation matched
  4,160 cycles per queue. The TLB now uses registered pseudo-LRU touches.
  The 48-way check covers victim selection and all 47 next-state bits,
  with the state reordered by tree split. The interrupt gate passed
  through 10 cycles. These checks exclude the full walks, exception
  pipeline, predictor arrays and outstanding cache transactions.

Of 134 harness results, 63 are full proofs within their interfaces,
65 are bounded proofs and six are inconclusive. The two rename and
four FP timeouts produced no counterexamples. The directed
[recovery tests](sim2/redirect.prp) cover a second redirect across
wrap, a delayed write collision, link recovery and chained moves.
[Replay tests](sim2/releaseOrder.prp) cover cancellation while blocked.

## Entry points

| Directory | Chisel reference | Pyrope coverage |
| --- | --- | --- |
| [core](core/pyrope2/) | `XSCore.scala` and the architectural interfaces | Wide and single-issue RV64 cores, shared commit unit and bare-metal test systems |
| [common](common/pyrope2/) | `Parameters.scala`, tile fabric and speculative A buffer | Shared parameters, TileLink A payloads, per-slice arbitration, ordered commit and cancellation |
| [frontend](frontend/pyrope2/) | `frontend/bpu`, `frontend/ftq`, `frontend/ifu`, `frontend/ibuffer` | Three-stage fetch, FTQ, micro, ahead and main BTBs, TAGE, speculative return prediction, parcel boundaries, compaction, predecode, prediction correction, PC triggers, compressed expansion, registered fetch responses through decode |
| [backend](backend/pyrope2/) | `backend/fu`, `backend/decode`, `backend/vector/Decoder`, rename and ROB logic | Scalar execution, iterative division, machine CSRs, integer vector execution, snapshots, rename table, standard free list, integer scheduling, physical register file and ROB |
| [cache](cache/pyrope2/) | L1I, L1D and XSCache coupledL2 | Banked caches, replacement, coalesced misses, refill, invalidation, dirty eviction and probes |
| [mem](mem/pyrope2/) | `mem/lsqueue`, store buffer, `mem/mdp` | Speculative scalar loads, forwarding, dependency prediction, ordering checks, replay and atomic requests |

Start with [XSConfig](common/pyrope2/XSConfig.prp). The `standard` profile uses eight-wide decode, rename and commit, a 160-entry ROB, a 48-entry instruction buffer, three load pipelines and 16 miss entries. `small` exercises narrower lanes, Sv39, and non-power-of-two queues. Use `params(...)` to vary the supported dimensions. Register class, mapping width, source count and initial mappings are parameters on the rename structures. Integer execution and compressed expansion target RV64.

### Integration boundaries

* [FetchDecode](frontend/pyrope2/FetchDecode.prp) accepts the aligned cached IFU S2 group. The caller supplies a contiguous run of valid instructions starting at `offset`, metadata for two fetch blocks, CSR trigger updates, and the next group's upper bound `prevInstrCount`. Retain the packet during backpressure. The checker reports the first prediction correction one cycle later. Compressed instructions use the [shared Rocket expander](../chipyard/pyrope2/RVCExpander.prp) with XiangShan-specific extensions. The buffer uses a logical circular queue and held decode lanes. It preserves the first buffered exception and disables direct bypass for vector configuration changes. Its storage does not reproduce the physical bank layout.
* [SpecMissPath](cache/pyrope2/SpecMissPath.prp) connects miss tracking, arbitration, speculative reservation and the A buffer for one downstream slice. The caller supplies ordinary miss allocation decisions, tag and error results from the load pipeline, and the ordinary A-channel stream. The speculative buffer uses the pair of source owner and miss ID to resolve an entry.

### Wide core

[WideSystem](core/pyrope2/WideSystem.prp) connects [WideCore](core/pyrope2/WideCore.prp) to the program SRAM through split L1s and a banked inclusive L2. The wide path scans an entire fetch block for 16/32-bit instruction boundaries independently of decode width. The FTQ can deliver two buffered responses to the instruction buffer on one edge. [FetchPipeline](frontend/pyrope2/FetchPipeline.prp) steers the next PC in three stages. The stages below indicate when a decision can redirect the stream. The Pyrope implementation computes candidate cuts together before registering them.

* S1 uses the previous PC and four path bits to index [AheadBtb](frontend/pyrope2/AheadBtb.prp). A matching successor tag takes priority over [MicroBtb](frontend/pyrope2/MicroBtb.prp), including when all matching branches predict fall-through. The default has four banks, four ways, 1,024 entries and a four-slot write buffer per bank.
* S2 checks both half-blocks in [MainBtb](frontend/pyrope2/MainBtb.prp) and applies the longest matching TAGE history to each conditional. The default has 8,192 entries, four ways, four internal banks per alignment bank and 32 victim entries. The address includes the internal bank. The storage uses logical rows with independent update access. S2 can change the selected branch or direction.
* S3 checks the final direction and target, including the alternate provider, direct jumps and return stack. [Tage](frontend/pyrope2/Tage.prp) defaults to eight two-way tables with 4,096 entries each and 4, 9, 17, 29, 56, 109, 211 and 397 bits of path history. Training requires a conditional main BTB hit. A conflicting prediction read holds misprediction training. [XSConfig](common/pyrope2/XSConfig.prp) exposes table geometry, tag and target widths, history lengths, counter widths, replacement and enable settings. Each enabled TAGE table uses the same geometry.

[FtqControl](frontend/pyrope2/FtqControl.prp) reserves S1 slots and rewinds younger reservations on S2 and S3 overrides. The defaults allow 64 slots, 32 ahead of fetch and eight consecutive training stalls. [Ftq](frontend/pyrope2/WideFtq.prp) retains packet responses during backpressure and saves prediction-time history and branch positions. The IBuffer and ROB carry a wrapping tag. At retirement a redirect repairs the last packet, drops its unretired suffix and restores history. Branch execution and direct-jump repair feed [ResolveTrain](frontend/pyrope2/ResolveTrain.prp). It groups simultaneous resolutions by FTQ tag, removes positions younger than the first miss and drains the row in position order. The train port snapshots the prediction metadata before slot reuse. Commit frees the slot independently of training. A redirect suppresses younger rows and preserves older stalled updates. [The directed test](sim2/ftq.prp) exercises backpressure, full capacity, recovery following partial retirement, and an earlier taken branch.

[PredictionQueue](frontend/pyrope2/PredictionQueue.prp) advances the branch predictor and the prefetch pointer independently of demand bytes. It saves the early and late candidates, including the TAGE decisions. The next lookup uses the final candidate or a page-clipped fall-through. Each decode window consumes only its portion of the saved prediction. An empty queue bypasses a new prediction directly to the IFU. Corrections restore the path and discard younger predictions. The model computes the three candidates together and verifies them over three stages. It still lacks independent cycle-by-cycle BPU overrides ahead of the IFU and a speculative return stack for those requests.

[IfuPipe](frontend/pyrope2/IfuPipe.prp) holds confirmed blocks and tags through the request and three I-cache stages, then feeds the IBuffer. A redirect invalidates younger packets. [The stage probe](sim2/ipc/README.md#regular-loops) tracks recovery up to dispatch.

[MicroRas](frontend/pyrope2/MicroRas.prp) accounts for calls and returns in flight before [RasStack](frontend/pyrope2/RasStack.prp) updates its top. The default stack has 16 committed entries, 32 speculative entries and three-bit repetition counters. Configure `ras`, `rasDepth`, `rasQueue` and `rasCounter` in XSConfig. [Ras](frontend/pyrope2/Ras.prp) tracks the first discarded checkpoint after a retiring prefix and drains one committed stack operation per cycle. It stalls S3 before the ring can overwrite an outstanding checkpoint. This adapter relies on WideCore resolving redirects at retirement. XiangShan carries recovery state through its FTQ.

[IntBackend](backend/pyrope2/IntBackend.prp) renames each group with intra-group bypass, allocates physical destinations, and registers the group before dispatch to two-enqueue issue queues. Age matrices select ready ALU and branch operations. Writebacks wake dependent instructions for register read after the edge. Multiplication reserves the following writeback slot. Scalar division blocks its ALU until the [SRT16](backend/pyrope2/SRT16.prp) result is available. Both scalar paths use the two-digit carry-save iteration, speculative quotient selection and special-case timing. [VectorDivide](backend/pyrope2/VectorDivide.prp) processes 128-bit groups in parallel. Each group drives eight byte lanes with non-restoring radix-four division and eight SRT lanes for the remaining bytes and for wider elements. The SRT lanes share the scalar arithmetic with four 16-bit, two 32-bit and two 64-bit instances per group, as in the pinned Yunsuan block. The ROB retires a ready prefix of the current line, restores the committed map on a redirect and discards younger operations. Scalar loads issue out of order. Stores resolve address and data independently and enter the store buffer at retirement. Atomics, system operations and vector state updates wait for the ROB head. Eligible vector loads can start earlier. Unit-stride vector stores can join older buffered stores. Vector loads and register-only operations can execute while older stores drain. Other serial memory accesses wait for the buffer to drain.

[VectorAccess](mem/pyrope2/VectorAccess.prp) packs aligned, non-segmented unit-stride transfers up to the next 16-byte memory or register boundary. A one-port configuration splits at eight bytes. Fault-only-first loads still check each element. Each byte carries its enable. The [store buffer](mem/pyrope2/StoreBuffer.prp) combines writes to a line and forwards enabled bytes. A fault leaves the first unaccepted element in `vstart`. [vstore.S](programs/vstore.S) checks preserved bytes across register and cache-line boundaries against the element-serial system. [fragment.prp](sim2/fragment.prp) checks a fault followed by a stall and retry.

| Test profile | Decode / rename / commit | ROB | Integer registers | ALUs / branches / multipliers | Queue depth, branch / other | VLEN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ooo | 8 | 160 | 224 | 6 / 3 / 2 | 18 / 20 | 128 |
| ooo256 | 4 | 40 | 80 | 4 / 2 / 1 | 6 / 8 | 256 |
| oooSmall | 2 | 12 | 48 | 2 / 1 / 1 | 4 / 5 | 128 |

Use `cfg.params` with equal `decodeWidth`, `renameWidth`, `rabWidth` and `commitWidth`. Set `robSize` to a multiple of that power-of-two width. Configure `intPregs`, `alus`, `branches`, `muls`, `branchEntries` and `issueEntries` independently within the constraints in XSConfig. Branch units share the first queues and multipliers use the last queues. The divider uses ALU1, or ALU0 on a one-ALU build. The predictor defaults to 32 entries, 22-bit tags and targets, and two-bit counters. Set `ubtb=false` to disable it or `ubtbFix=true` for target carry and borrow.

### Fetch and branch prediction checks

[PredictionQueue](frontend/pyrope2/PredictionQueue.prp) advances predictions
and prefetch hints while the IFU waits. Bank conflicts eventually pause new
predictions while older queued requests drain. [TwoFetch](frontend/pyrope2/TwoFetch.prp)
checks the combined parcel count, virtual page, way, set and bank overlap.
The integrated cache still accepts one contiguous demand window per cycle.
The FTQ pairs confirmed responses and preserves both PCs, tags and branch
boundaries through backpressure. The standalone stock-interface tests also
exercise two independent request addresses.

* [MicroTage](frontend/pyrope2/MicroTage.prp) uses two ahead-indexed
  tables and forwards pending writes to the ahead BTB direction lookup.
* [Corrector](frontend/pyrope2/Corrector.prp) combines path, global,
  backward-branch, loop iteration and bias scores. S2/S3 corrections and
  backend redirects restore the associated history.
* [Ittage](frontend/pyrope2/Ittage.prp) selects a provider or alternate
  for indirect transfers and tracks high target bits in a 16-way region
  table. The return stack handles returns.

Use `twoFetch`, `utage`, `sc` and `ittage` to switch these features
independently. Predictor metadata follows each FTQ entry. The integrated
predictor trains one resolved branch per cycle. XiangShan can update several
in one group. Predictor SRAM port contention, replacement and write-buffer
timing remain open comparisons.

From `xs` with the pinned DefaultConfig RTL in `$RTL`, LiveHD in
`$LIVEHD`, `LHD` set to the executable and a fresh `$WORK` directory, run

```sh
python3 -B sim2/reference/frontend_lec.py "$WORK/lec" --rtl "$RTL" --budget 40
python3 -B sim2/reference/check_regions.py "$RTL" "$WORK/regions"
for unit in Ftq ResolveQueue PrefetchQueue ICacheMainPipe Ifu IBuffer FetchPath
do
  python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/$unit" --livehd "$LIVEHD" --lhd "$LHD" \
    --block "$unit" --cycles 16385 --seed 441 --extra-seeds 442 443 444
done
for unit in ftq predictors fdip fetch ubtb cacheTiming
do
  "$LHD" sim "sim2/$unit.prp" --workdir "$WORK/test-$unit"
done
```

[LEC results](sim2/reference/frontend-lec.csv) cover 24 combinational
cuts from the generated RTL, plus three cycles of the complete region table.
Pairing cuts assume the upstream pointer and exception decisions. Hash
checks fold the raw history independently. [Region simulation](sim2/reference/regions-sim.csv)
compares 32,768 transactions with Verilator. [Block replays](sim2/reference/frontend-sim.csv)
compare 65,536 post-reset cycles per stock interface across four seeds. These
checks leave the integrated predictor and core outside the proof boundary.

### Integer operand reads

[IntDatapath](backend/pyrope2/IntDatapath.prp) shares 12 read ports
across six ALUs, three branch units, three load pipes and two store
address and data pipes. Each port arbitrates independently in each
of four [register banks](backend/pyrope2/IntRegFile.prp). A contested
bank uses the ages of requests from two cycles earlier. A failed read
keeps the operation queued. A granted read sees writes on the same edge.
The nine write ports serve ALUs and loads. Port counts scale with the
configured execution units.

### Retirement groups

[CompressUnit](backend/pyrope2/CompressUnit.prp) groups simple operations
and pairs eligible slots. The stock RTL comparison covers 131,072 rename
groups, 283,129 entries and 151,589 pairs. It checks grouping masks and
boundaries with shared eligibility inputs. The integrated decoder still
has its own eligibility logic and does not implement every fusion rule.

[The ROB](backend/pyrope2/IntRob.prp) allocates one physical entry
per group. [RobEntries](backend/pyrope2/RobEntries.prp) tracks independent
completion counts for the former and latter halves in eight banks of
20 entries each by default. Retirement stays within the current bank row.
The head handles ordered operations, poison and redirects separately.
One scalar store can retire per
cycle. The [rename buffer](backend/pyrope2/RenameBuffer.prp) queues
destination writes and drains at most `rabWidth` before restoring the
committed map. The defaults enable `robCompression` and
`highDensityRobCompression` with `rabSize=352`. Disabling high density
limits groups to pairs. Disabling compression gives one entry per op.
The default retains up to eight payloads for each logical ROB entry.
This is costly and still differs from the stock two-slot representation.

To check the integer file, arbiter, ROB pointers and compression against
the pinned stock RTL, set `NOOP_HOME`, `RTL`, `LHD` and `LIVEHD` and run

```bash
bash sim2/reference/check_blocks.sh IntegerPair RobPointersPair CompressUnit RenameTable StdFreeList
```

The [mapping report](sim2/reference/asap7/README.md) lists remaining
differences between these isolated comparisons and the complete core.

### Scalar floating point and RVA23 coverage

[FpBackend](backend/pyrope2/FpBackend.prp) renames scalar H, S and D
destinations including f0. A recovering ROB restores the committed map
and rewinds the allocation ring after retiring the surviving prefix.
Each entry waits for older CSR operations. Only retiring instructions
contribute flags and FS updates. The single-issue harness keeps a private
architectural file in [CommitUnit](core/pyrope2/CommitUnit.prp).

The default profile has four [issue blocks](backend/pyrope2/FpLane.prp),
each with 20 entries, two enqueues and one oldest-ready select. Set
`fpLanes`, `fpEntries` and `fpPregs` in XSConfig to resize them.
The small profile uses two blocks of six and 64 physical registers.
The register count must be a power of two with space for 32 architectural
names and one rename group. The default file has 256 rows of 64 bits,
14 registered read addresses and seven write ports. Twelve reads feed
the execution blocks and two serve store data. Three load pipelines write
the file alongside the four FP results. ALU2 supplies I2F, which shares
the first FP write port. FEX0 sends integer results to integer port 3.

| Operation | Default lane | Cycles from EX0 |
|---|---|---:|
| Add, subtract, sign and min/max | FEX0–3 | 1 |
| Multiply | FEX0–3 | 2 |
| Fused multiply-add with late addend bypass | FEX0–3 | 3 |
| Compare, classify and convert | FEX0 | 3 |
| Integer to FP | ALU2 | 3 |
| Divide, ordinary H/S/D operands | FEX1–2 | 4 / 6 / 11 |
| Square root, ordinary H/S/D operands | FEX1–2 | 4 / 7 / 14 |

[Timing](backend/pyrope2/FpTiming.prp) also decodes short and subnormal
paths. A busy iterative unit leaves the other operations selectable.
The arithmetic uses combinational functions with scheduled result stages.
The internal multiplier and divider stages, wakeup cancellation and
cross-domain stalls still need cycle-by-cycle comparison. FP stores
use the SQ and remain head-only at retirement. Eligible FP loads share the
speculative scalar translation ports. [Floating](backend/pyrope2/Floating.prp)
adds Zfa to the shared Rocket arithmetic. Select `fLen`, `minFLen`,
`divSqrt` and `hasZfa` in XSConfig.

From xs, set `rtl` to the split DefaultConfig RTL and `work` to a fresh
output directory. The [arithmetic matrix](sim2/reference/fp-lec.csv)
covers one transaction after reset per case with symbolic operands.
Rounding uses RNE where selectable. The comparison includes flags and
valid timing. Fixed pipelines receive their staged control inputs from
the harness. FMA connects FMulFlt to FAluFlt. The scheduler, arbitration,
flushes and back-to-back operations are outside this LEC boundary.

```sh
python3 -B sim2/reference/fp_lec.py "$work/lec" --rtl "$rtl" --check-rf --budget 25 --jobs 10
python3 -B sim2/reference/fp_lec.py "$work/sim" --rtl "$rtl" --sim 2048 --jobs 10
lhd sim sim2/fpIssue.prp --set sim.init_zero=true --set compile.unknown_zero=true
```

Of 112 cases, 87 passed bounded LEC through four to six cycles.
The other 25 exhausted the budget, including all six 18-cycle
divide/square-root checks. Verilator matched 229,376 transactions.
Adding `--mutate` flips a result bit. LEC refuted `eq.h min.d fromw.s`
with that control enabled. The register-file check compares the LiveHD
memory inventory with the generated interface and debug row count.

The [FP control checks](sim2/reference/fp-control.csv) use the same split
RTL and the queue and [writeback modules](backend/pyrope2/FpPorts.prp)
instantiated in WideCore. The bypass data mux passed combinational LEC
for symbolic selects and data. Generating those selects is outside this
check. The two-producer arbiter and port reservations passed 16 cycles,
and all seven writeback ports passed six. The test compares current data,
registered enables and enabled registered data and tags. Replacing the
arbiter with fixed FEX0 priority produced a counterexample.

All four full-size issue queues exhausted the five-cycle LEC budget.
A three-cycle retry with six Pyrope entries against the same stock
RTL also timed out. No more than six operations can arrive in that window.
[Verilator](sim2/reference/fp-control-sim.csv) compared the valid bit,
destination, latency, occupancy, ability to accept another pair and
writeback reservation each cycle. Each queue accepted and issued 8,274
operations over 32,832 cycles. The 1,024 randomized bursts each allow
eight enqueue cycles and 24 drain cycles. A final 64-cycle test fills all
20 entries and continues offering pairs as EX0 releases them.
Each burst starts empty and covers two enqueue ports,
ADD/MUL, two independently timed source wakeups and writeback conflicts.
Execution always succeeds. Issue cancellation, redirects and specialized
operations remain outside this comparison.

```sh
python3 -B sim2/reference/fp_control.py "$work/control" --rtl "$rtl" --budget 90
python3 -B sim2/reference/fp_control.py "$work/small" --rtl "$rtl" --small --budget 90
python3 -B sim2/reference/fp_control.py "$work/queues" --rtl "$rtl" --sim 1024
# Negative control, expect refuted-cex and a nonzero exit.
python3 -B sim2/reference/fp_control.py "$work/static" --rtl "$rtl" --mutate
```

[BitManip](backend/pyrope2/BitManip.prp) decodes Zba, Zbb and Zbs
with `hasB`. Separate switches select Zicond, Zimop, carryless multiplication,
packing and permutation. `hasSvinval` enables the invalidation encodings on
the existing fence path. `hasZabha` enables byte and halfword AMOs.
`hasZacas` enables compare-and-swap through 64 bits. The wide core
renames the old destination and reuses the serial B port for a third read.
The memory owner compares only the addressed lanes before writing.

The target is the extension set in the pinned XiangShan decoder. This is
partial coverage. Vector FP, AMOCAS.Q, reservation waits, full cache-block
operations, privileged behavior and other extensions remain open.

`python3 -B programs/assemble.py --qemu` checks the signatures. The
`fpports` image mixes integer and FP loads and stores. `fpissue` exercises
repeated renaming, speculative recovery and dependent operations.
The [retirement measurements](sim2/ipc/fp-issue.csv) compare stock
DefaultConfig with WideCore. The two FP images matched retirement PCs,
signatures and breakpoints. The interval includes both endpoint cycles.

| Program | Instructions | Stock cycles | WideCore cycles |
|---|---:|---:|---:|
| floating | 30 | 165 | 173 |
| fpissue | 353 | 309 | 317 |
| vmove | 7 | 44 | 47 |
| s2v | 13 | 75 | 91 |

The vector regressions cover the same status change and store path.
The reference still asserts an extra 0xff00 outside the eight checked
bytes in `vmove`. See the [load trace](sim2/ipc/README.md#floating-point-load-replay)
for the remaining retry discrepancy. On `fpissue`, operation 218 at
0x80000042 retires after an 18-cycle gap in stock RTL and in the same
cycle as its predecessor in WideCore. Total spans hide that difference.
[Earlier measurements](sim2/ipc/scalar-extensions.csv) used the serialized FP path.

For the emitted RTL test, run from xs with the LiveHD source path in LIVEHD.
This checks arithmetic and flags with 4,096 input triples per operation,
precision and native rounding mode. The Pyrope tests also exercise RMM,
half precision, invalid formats and Zfa.

```sh
work=$(mktemp -d)
lhd compile sim2/floating.prp --top floating.floating --workdir "$work/compile" --emit "$work/floating.v"
verilator --cc --exe --build -j 6 -Wno-fatal --top-module floating \
  -I"$LIVEHD/tech/rtl" --Mdir "$work/obj" "$work/floating.v" \
  "$PWD/sim2/reference/floating.cpp" -CFLAGS '-frounding-math -ffp-contract=off'
"$work/obj/Vfloating"
```

### Complete register-map and free-list substitutions

Use a fresh directory for each split RTL build. The wrappers check
port names, widths and directions and retain performance and debug outputs.
The Verilator comparison drives eight reset cycles before random stimulus.
It compares every output bit, including unused vector address encodings.
The parent modules still contain Chisel logic and explicit child interfaces.

```sh
runner=sim2/reference/hierarchy_lec.py
work=$(mktemp -d)
python3 -B "$runner" "$work/rename" --rtl "$rtl" --full-rename --bound 3 --budget 130 --jobs 8 \
  RenameTable RenameTable_1 RenameTable_2 RenameTable_3 RenameTableWrapper \
  StdFreeList StdFreeList_1 StdFreeList_2 StdFreeList_3 Rename
python3 -B sim2/reference/rename_compare.py "$work/rename" --rtl "$rtl" \
  --livehd "$LIVEHD" --parents --seed 713 --cycles 8192
python3 -B "$runner" "$work/literals" --rtl "$rtl" --bound 3 --budget 200 FliHTable FliSTable FliDTable I2F
python3 -B "$runner" "$work/core" --rtl "$rtl" --extended --full-rename --fp-literals --bound 3 --budget 40 XSCore ExeUnitImp_4
```

The ten rename comparisons matched for both presets in Verilator. Their
formal runs exhausted the work budget. Each immediate table proved fully,
and I2F with those tables substituted matched through three cycles.
Its conversion unit remains a cut boundary. The expanded XSCore harness
uses 24 Pyrope module definitions. Its results concern those substitutions
inside Chisel and cannot establish equivalence of WideCore.


### Block equivalence

[The LEC regression](sim2/reference/check_lec.py) compares Pyrope with split
DefaultConfig RTL and reduced Chisel elaborations using LiveHD 7ce2b7eea and cvc5. From lhdsuite/xs
set NOOP_HOME to the pinned XiangShan checkout, RTL to its split RTL folder
and LHD to the LiveHD executable. Use a fresh work directory on each run.

```bash
work=$(mktemp -d)
python3 -B sim2/reference/emit_lec.py "$work/small"
python3 -B sim2/reference/check_lec.py "$work" --small "$work/small" --jobs 4
diff -u sim2/reference/block-lec.csv "$work/summary.csv"
```

The optional emitter requires a clean, populated XiangShan source tree,
Mill and the matching firtool. It elaborates the original Chisel modules
at reduced sizes. The runner specializes the Pyrope parameters in private
copies. Omit the emitter and `--small` for the 31 cases using stock RTL. When
selecting a stock age detector, vector type generator, SourceB or cache replacer,
`--small` also runs the matching variants, keeping each verdict separate.
Use `--cache-bound N` to vary the stock replacement check depth.

Append block names such as `RobPointers Grant` to select cases. Each
directory contains the solver log, result JSON and any generated adapters.
The runner reports budget or memory timeouts as inconclusive. Counterexamples,
interface errors, unsupported designs, unrequested proof downgrades and
ignored memories fail the run. The optional CSV diff highlights every
changed verdict, including a timeout that later becomes a proof.

[Results](sim2/reference/block-lec.csv) include 11 full proofs,
31 bounded passes and five budget timeouts. The bounds count cycles after
reset. The checks cover the following interfaces.

* Full proofs cover the branch decision and misprediction, all 128 ALU
  function codes with unrestricted operands, and all five compression
  outputs. Compression compares single-uop lanes with shared valid, actual,
  simple, solo and force-single inputs. Solo uses debug serialization.
  Instruction classification and fusion remain outside this comparison.
* The two-entry age detector has a full proof. The six other issue queue
  variants cover four cycles after reset, including arbitrary enqueue masks.
  Each copy specializes only the generic entry and dequeue counts.
* The three-way arbiter compares granted requests for six cycles. Offsets
  from a common head cover wraparound. Entry, half and channel order define
  age. This isolates selection from data routing and the register file.
* The ROB wrappers compare every enqueue, dequeue and next-dequeue pointer
  and all nine commit priority bits for four cycles after reset. Redirect
  indices range over 0 through 159. A separate six-cycle run also passed.
  Neither check includes the integrated ROB payloads or recovery walk.
* Full proofs also cover RVC expansion, all 32 instruction boundary slots,
  both cache ECC detectors, MSHR selection, vector length/type calculation
  and the move/merge datapath. The vector adapter expands predicates into
  Yunsuan byte enables and checks the unmasked operand separately.
* The uncached fetch unit covers eight cycles, including flush and retry.
  Cache management and ECC correction cover six cycles each. Vector type
  propagation covers four cycles across eight lanes and six across two
  or four lanes. The additional three- and four-entry age checks cover
  six cycles with one dequeue port and one or two enqueue ports.
* The stock 256-set instruction-cache replacer exhausted its four-cycle
  budget. Four sets passed six cycles and sixteen sets passed four.
  Smaller instances cannot establish equivalence of the full array.

The four-set comparison originally refuted replacement at cycle three.
Verilator replay selected way 1 in Chisel and way 0 in Pyrope. Both now
use the first address to route both touches in a pair, even when the
second address has the same parity. The delayed victim update also
samples requests on the last reset edge. The directed cases in
`ICacheReplacerPair.sv` exercise both behaviors. The integrated fetch
path supplies consecutive addresses and the eleven guest pipeline
summaries in [ftq-start.csv](sim2/ipc/ftq-start.csv) were unchanged.

The original ALU returned zero for function 8 where stock selected a rotate.
The original two-entry age detector selected the opposite winner after
one enqueue port wrote both rows. Stock asserts one-hot-or-zero for each
enqueue port. Both cases now match without excluding those inputs.


### Hierarchical equivalence

[The hierarchy runner](sim2/reference/hierarchy_lec.py) tests whether
handwritten Pyrope blocks can replace logic inside the generated XiangShan
parents. It compiles the replacements with LHD, then compares two split-RTL
assemblies with LHD LEC and cvc5. Shared Chisel parents still implement
the rest of the pipeline. These results apply to the substitutions in
[the original matrix](sim2/reference/hierarchy-lec.csv) and
[the expanded matrix](sim2/reference/hierarchy-expanded.csv). They leave the independent
WideCore implementation and whole-core timing open.

Build from the same clean XiangShan revision as the block tests
(`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`) with its submodules, Mill
and matching firtool available. From `lhdsuite/xs` run

```bash
work=$(mktemp -d)
for config in MinimalConfig DefaultConfig; do
  make -C "$NOOP_HOME" sim-verilog CONFIG="$config" BUILD_DIR="$work/$config"
  python3 -B sim2/reference/hierarchy_lec.py "$work/$config-check" \
    --rtl "$work/$config/rtl" --jobs 4 --focused --wiring
done
```

Pass an existing split RTL directory with `--rtl` to skip elaboration.
Append module names to run selected cases. By default LHD chooses its
engine per cone. Mixed paths require at least four cycles after reset.
Use `--bound N` to force BMC and `--budget N` to change the solver work
budget. L2 paths default to ten cycles. Combinational checks require a
full proof in automatic mode. As in the block runner, timeouts are
inconclusive. An unexpected counterexample, a tool error, a weaker bound,
a trusted definition or an ignored memory fails the check. In a fresh
work directory `--mutations` adds six negative controls, each requiring a
counterexample. They separately invert FS-off, predicted-taken, fast-replay
ready, tag ECC valid, snapshot enqueue and probe ready. All six produced
counterexamples in both presets. Naming `Dispatch` with `--mutations` adds
a seventh control that inverts the first scoreboard response. The
exhaustive search exhausted its budget on DefaultConfig. LHD's
`quick-check` found concrete differences at issue queue inputs on step
one in MinimalConfig and step three in DefaultConfig. In that matrix only this injected
fault uses sampling. A timeout cannot satisfy a negative control.
These controls are excluded from the matrix.

Both presets have eight decode lanes. MinimalConfig reduces the ROB from
160 to 48 entries and the physical store queue from 64 to 16. The runner
specializes the replay logic in a private copy. It checks the following paths.

* Frontend retains the IFU and instruction buffer. It replaces all 21
  compressed expanders in MinimalConfig or 37 in DefaultConfig, the
  uncached fetch unit and the eight-lane vector type generator.
* Backend retains the integer region and execution block on the paths to
  six ALUs, three branch units and vector setup. The Chisel side sees
  the entire 12-bit function field. Only the Pyrope adapter slices it.
* MemBlock keeps all three NewLoadUnit instances with their pipeline
  stages, data paths, arbiters and triggers. The Pyrope decisions drive
  S2 replay classification and S3 routing, including internal consumers.
* XSCore connects all three parents. Outside these paths a cut child's
  connected outputs become independent primary inputs shared between
  the two designs. Each input to that child becomes an observed output.
  A separate pin per instance prevents accidental sharing across lanes.
  `pins.csv` maps these pins to instance paths. `replacements.json`
  names the translated modules or stages. A zero cut count means all
  descendants were included, some still implemented in Chisel.

The optional `--focused` cases cut the instruction buffer and leave the
ALU data path in Chisel. They retain IFU, branch, vector setup and load
replay substitutions at the applicable interfaces. Results overlap
across hierarchy levels and should not be added to leaf coverage.

The separate `--wiring` check exposes the three immediate children of
XSCore, emits just the interconnect as Pyrope with LHD, and reads it back
for a combinational proof. This round-trip check covers 3,398 connected
child pins in MinimalConfig and 3,563 in DefaultConfig. It exercises the
compiler and the port map independently of the handwritten substitutions.


### Register correspondence through XSCore

The [register correspondence results](sim2/reference/state-lec.csv)
cover 20 inductive comparisons and three injected faults per preset.
Every positive comparison returned `proven-full` without trusted
definitions or ignored memories. The checks overlap by design.

| Extended root | MinimalConfig definitions proved | DefaultConfig definitions proved |
|---|---:|---:|
| Frontend | 14/14 | 12/12 |
| Backend | 26/26 | 26/26 |
| MemBlock | 17/17 | 17/17 |
| XSCore | 58/58 | 56/56 |

The XSCore harness substitutes 16 module definitions in the stock
Chisel hierarchy. Each work directory contains the exact substitutions
in `replacements.json`, boundary signals in `pins.csv` and explicit
register pairs in `state.map`. Unchanged logic can pass by structural
comparison. Induction covers the changed logic and the corresponding
state transitions. The top has 46,011 cut pins in MinimalConfig and
48,420 in DefaultConfig. Logic beyond those pins, including private
L2, is outside this check. The result does not establish independent
WideSystem equivalence or equal IPC.

* Each free list uses the same 16 register pairs for snapshot validity,
  wrap flags, indices and payloads. Three differently specialized
  SnapshotGenerator definitions serve four lists. Map entries count
  relative names once, even across multiple definitions or instances.
  The surrounding free-list and rename logic is Chisel.
* The IFU maps the eight registers of its uncached fetch state machine.
  IBuffer maps the speculative and architectural vector-type fields.
  Frontend also includes the earlier ICache replacement substitution.
* MainPipe matches both tag and correction mask per way. MissQueue
  matches the cache management state, including the drain signal used
  for sleep. Only DefaultConfig exposes a channel selector. The upper
  sixteen address bits have no observable effect.

Set `rtl` to each preset's split RTL and export `LHD` as above. Use a
fresh directory per run. The following commands reproduce the matrix.

```bash
work=$(mktemp -d)
runner=sim2/reference/hierarchy_lec.py
python3 -B "$runner" "$work/state" --rtl "$rtl" --induction --budget 180 --jobs 8 \
  StdFreeList StdFreeList_1 StdFreeList_2 StdFreeList_3 Rename CtrlBlock \
  DCacheEccCorrect MainPipe IfuUncacheUnit Ifu --state-mutations
python3 -B "$runner" "$work/cache" --rtl "$rtl" --induction --budget 240 --jobs 6 \
  VTypeGen CMOUnit IBuffer DCache MissQueue DCacheWrapper
python3 -B "$runner" "$work/front-mem" --rtl "$rtl" --induction --extended \
  --budget 480 --jobs 2 Frontend MemBlock
python3 -B "$runner" "$work/back-core" --rtl "$rtl" --induction --extended \
  --budget 800 --jobs 2 Backend XSCore
```

The negative controls invert the MMIO classification, ECC tag enable
and snapshot dequeue. Each requires a counterexample. Three cycles
sufficed for the first two. A three-cycle check missed the dequeue
fault, so the runner requests ten cycles for it. In LHD simulation,
`sim2/snapshot.prp` checks successive partial flushes and the full,
dequeue and wrap cases of a three-entry ring.


### Extended hierarchy

The earlier expanded matrix has 46 checks across two presets. Four have full
proofs and 26 have bounded proofs. The remaining 16 are inconclusive.
The `cycles` column reports the established depth. The `bmc_bound`
column gives the requested depth when forcing bounded model checking.

Use separate work directories for each comparison. Set `rtl` to either
preset's unmodified split RTL directory. For example, run

```bash
run_lec() {
  out=$1
  shift
  python3 -B sim2/reference/hierarchy_lec.py "$work/$out" --rtl "$rtl" --jobs 3 "$@"
}
run_lec vtype --budget 360 VTypeGen
run_lec fetch IBuffer Frontend
run_lec core --budget 600 XSCore
run_lec narrow --focused-only --bound 4 --budget 600 XSCore
run_lec replacement --bound 4 ICache
run_lec short --bound 2 ICache
run_lec frontend --extended --budget 24 Frontend
run_lec dispatch --budget 360 BusyTable Dispatch CtrlBlock DCache
run_lec recovery --budget 360 --bound 10 StdFreeList Rename
run_lec parents --extended --budget 600 Backend MemBlock XSCore
run_lec combined --extended --cut-icache --budget 360 XSCore
run_lec larger --extended --cut-icache --budget 900 XSCore
run_lec arb --focused-only MSHRCtl Slice
run_lec queue --budget 60 MSHRCtl Slice
run_lec controls --budget 360 --mutations BusyTable
run_lec scoreboard --budget 360 --mutations Dispatch
```

* The standalone eight-lane VTypeGen passed six cycles after reset.
  The reference and implementation files each matched byte for byte
  across presets. Each run checked them independently. The instruction
  buffer and Frontend passed independently at the same depth.
* The integer BusyTable replacement computes every busy-bit update and
  all 16 read responses, including same-cycle allocation bypass. The
  Chisel register enables, masks and load dependency pipeline remain.
  Both sizes (64 and 224 physical registers) passed full proofs at
  BusyTable and Dispatch.
* Rename includes four free lists and replaces their entire snapshot
  rings. Two successive partial flushes exposed a difference on cycle eight.
  After the head, an empty interior slot could incorrectly win the new
  enqueue pointer. The fix matches the Chisel priority and fallback.
  Verilator reproduced the mismatch before the fix and agreement after it.
  The directed regression is in [snapshot.prp](sim2/snapshot.prp).
  Both Rename checks then passed ten cycles. CtrlBlock combines these
  rings with dispatch and passes six cycles inside Backend.
* The DCache paths replace tag ECC detection, correction and the cache
  management unit. MemBlock also includes the three load replay paths.
  Both DCache and extended MemBlock passed six cycles. The ICache path
  replaces the paired-bank replacement policy at 64 or 256 sets.
  Even a two-cycle bound exhausted the budget on both presets.
* The original XSCore substitutions passed six cycles in both presets.
  The extended run includes CtrlBlock, ICache and DCache under the
  three parent interfaces. Use `--cut-icache` with `--extended` to keep
  IBuffer and IFU together while exposing ICache at the original boundary.
  The combined path exhausted the budget in both presets with ICache
  included. Keeping ICache outside the boundary also exhausted the
  360-unit budget. DefaultConfig reached 26 of 54 definitions at 900
  units. The corresponding MinimalConfig run was stopped after 30
  minutes without a solver verdict. This is the one `wall-timeout` in
  the expanded matrix. The parent checks overlap with these runs.
* In CoupledL2 the focused MSHRCtl and Slice cases replace MSHR selection
  and probe arbitration, including payload, valid and backpressure. They
  retain the Chisel probe queue and pass ten cycles. The broader checks
  replace SourceB including the queue. Missing cycle counts on timeout
  indicate that no proof depth was established.

### Cache register correspondence

The [cache checks](sim2/reference/cache-lec.csv) revisit the earlier
hierarchy runs with explicit register matches. Each substitution uses
the original Chisel parent and the same cut pins on both sides. The
five inductive comparisons in each preset passed without ignored
memories or trusted definitions.

| Root | Pyrope logic under test | State matched in MinimalConfig / DefaultConfig |
|---|---|---|
| ICacheReplacer, ICache | PLRU updates and delayed allocation | 67 / 259 registers |
| SourceB, MSHRCtl, Slice | Four probe slots, grant conflicts and two-level round robin, plus MSHR selection in the parents | 37 / 37 registers |

The runner writes `state.map` relative to the replacement definitions.
It matches each logical set to the proper bank and row by reading
the generated row parameter. Probe slots are matched field by field.
Induction checks the next state and outputs given corresponding current
state. The high bits of the saved GrantAck IDs are unobservable, as are
four reference-only counters in the small configuration.

For each preset set `rtl` to the stock split RTL and `LHD` to the
rebuilt executable, then run the following from `lhdsuite/xs`.

```bash
work=$(mktemp -d)
runner=sim2/reference/hierarchy_lec.py
python3 -B "$runner" "$work/cache" --rtl "$rtl" --induction --budget 180 \
  --jobs 4 ICacheReplacer ICache SourceB MSHRCtl Slice --cache-mutations
python3 -B "$runner" "$work/front" --rtl "$rtl" --extended --budget 360 Frontend
python3 -B "$runner" "$work/core" --rtl "$rtl" --extended --budget 800 XSCore
python3 -B "$runner" "$work/arb" --rtl "$rtl" --focused-only --bound 10 --budget 120 MSHRCtl Slice
python3 -B "$runner" "$work/probe" --rtl "$rtl" --bound 10 --budget 120 SourceB
"$LHD" sim sim2/replacement.prp
"$LHD" sim sim2/cachePipelines.prp
```

Both extended Frontend checks passed six cycles after reset. The focused
MSHRCtl and Slice checks passed ten cycles with the stock queue. Direct
ten-cycle unrolling of SourceB used its budget in both sizes despite
the successful inductive proofs. Both extended XSCore checks also reached
their budgets. These timeouts are inconclusive.

The two fault injections require concrete counterexamples. Inverting
allocation changed the victim way seen by ICacheMissUnit in sampled
search. Inverting probe enqueue diverged at the SourceB boundary under
Slice. Both faults were detected in each preset. The DefaultConfig
Verilator comparisons covered 32,768 replacement cycles and 16,380
probe cycles. LHD simulation checks two, four and eight ways and
probe blocking behind a grant.

These proofs cover the substitutions listed above. WideSystem now routes external probes through one SourceB queue per
slice, blocking probes behind a matching grant. The queues share an
L1 port with fixed bank priority and wait for the store buffer to drain.
The integrated path still uses write-through stores. Dirty ownership,
complete coherence traffic and end-to-end timing remain open.


### L2 arbitration, replay and recovery

The L2 cases request **ten cycles**. `SourceB` compares task acceptance,
probe issue and the complete B-channel payload. `SourceB2` uses two
GrantAck slots and one-bit set and tag inputs. The unused Chisel grants
are tied idle and addresses are zero extended. Both runs exhausted their
budgets. The following smaller checks passed.

* `ProbeArb` compares the four-way winner against XiangShan's
  `TwoLevelRRArbiter` carrying two-bit slot IDs. All request masks
  and downstream stalls vary independently.
* `ProbeBurst` fills four entries behind two grants. The grants clear
  at cycles four and six counting from zero. Downstream readiness and
  aliases remain symbolic. This checks delayed issue, arbitration and
  payload routing within SourceB. The full L2 miss path is outside it.

The cacheable forwarding check compares the two registered metadata
stages, store queue precedence over buffered bytes, and all 128 shifted
bits on valid responses. MSHR, uncached, split-tail and TileLink
forwarding are disabled. The adapter uses the port's byte overlay
function with masks supplied directly. The separate Verilator bench
includes the store buffer and vector load pipeline. S2 and S3 LEC
compare every stage output for six cycles before and after substituting
the emitted Pyrope replay decisions into the original stage RTL.

The 12-entry, three-enqueue replay age detector passed six cycles.
Three entries with one port and four with two passed ten. The integrated
queue now grants one retry per bank. A load at the head or in the next
three positions has priority over miss-first age selection.
`releaseOrder.prp` checks same-bank contention, including a younger
allocation at the head. These checks leave full queue equivalence open.

Rename checks retain all 32 logical integer registers and use two
snapshots. Each lane has two read ports. The one-lane table passed four
cycles, while two lanes exhausted the budget. Both timed out at six.
`RatRecovery` drives a ten-cycle capture, overwrite, redirect and restore
sequence with symbolic tags and recovery source. It timed out. Verilator
matched all 128 directed recovery traces. The separate two-slot
snapshot ring passed ten cycles. Comparisons omit differential debug
outputs and performance counters.

With one and two lanes, the seven- and fifteen-entry free lists initially
diverged at cycles three and two. Chisel delays redirects by two edges,
including reset. Verilator reproduced both failures and both fixes.
The corrected lists passed six cycles. The full-size Verilator bench
also covers the reset-edge redirect.

### Memory subsystem

| Resource | Standard | Small |
| --- | --- | --- |
| L1I sets × ways, bytes per line | 256 × 4 × 64 | 64 × 4 × 64 |
| Instruction data / metadata banks | 8 / 2 | 8 / 2 |
| Fetch / prefetch MSHRs | 4 / 10 | 2 / 2 |
| L1D sets × ways, bytes per line | 256 × 4 × 64 | 64 × 4 × 64 |
| Data banks / memory channels | 32 / 2 | 32 / 1 |
| D-cache MSHRs / prefetch limit | 16 / 6 | 4 / 1 |
| L2 banks × sets per bank × ways × bytes | 4 × 1024 × 8 × 64 | 1 × 256 × 8 × 64 |
| L2 MSHRs per bank / beat bytes | 16 / 32 | 4 / 32 |
| L2 directory banks / data set banks / payload lanes | 2 / 2 / 4 | 2 / 2 / 4 |
| Rows per L2 data SRAM / stored bits | 4096 / 137 | 1024 / 137 |
| Load / store pipelines | 3 / 2 | 2 / 2 |
| Virtual load / physical store queue | 120 / 64 | 8 / 8 |
| RAW / RAR / replay entries | 56 / 96 / 36 | 4 / 4 / 4 |
| Committed store buffer lines | 16 | 4 |
| Store-set ID table / last-store table / stores per set | 1024 / 64 / 2 | 1024 / 64 / 2 |

The standard geometry follows DefaultConfig in `top/Configs.scala`, core parameters in `xiangshan/Parameters.scala`, ICacheParameters and the [pinned XSCache sources](https://github.com/OpenXiangShan/XSCache/tree/823359466494eb56dce7d8ce1496d9f58c0c1da3/src/main/scala/coupledL2). The small configuration exercises narrower interfaces and queue wrap. The host SRAM defaults to 4 KiB per test. Increase `words` independently of the cache capacities.

A retiring prefix can include one ready scalar store. Store addresses become available for forwarding before writeback. The writeback delay includes the rollback selector depth from `rawEntries` and `rollbackGroupSize`. The store buffer merges writes until pressure, timeout or a drain request. Replay entries can wake on a matching L2 response, and a returning line can bypass the data array to a waiting load.

### Cache timing

Count rising edges from request acceptance. These are uncontended paths. The Pyrope tests sample grants at the edge that consumes them.

| Stage | Default | XiangShan reference |
| --- | --- | --- |
| Fetch response | S0 to S1, `iCycles=1` | `ICacheMainPipe.scala` returns data before the S2 error check |
| Scalar load data | S0 to S2, `dCycles=2` | `LoadPipe.scala` |
| Scalar load writeback | S3, one more edge | `NewLoadUnit.scala` |
| L2 slice hit | S1 request, S3 tag and SRAM read, S5 payload | XSCache `RequestArb.scala`, `Directory.scala` and `DataStorage.scala` |
| L2 grant | S6 first beat, S7 last beat | Grant buffer model, `l2Cycles=5` to first beat plus `64/beatBytes - 1` additional beats |

[L1Data](cache/pyrope2/L1Data.prp) banks the payload by byte offset. The standard I-cache uses eight 256 × 64-bit banks per way. D-cache banks each hold 256 rows with four 16-bit ways. Loads to the same set share a bank. When different sets need overlapping banks the oldest conflicting load wins. A main-pipe line read blocks overlapping banks in other sets. An accepted store miss releases the banks while waiting for refill. The store queue and committed store buffer can cover a request together, bypassing a cache miss.

[L2Slice](cache/pyrope2/L2Slice.prp) interleaves local sets within each slice using `dirSetSplit` and `dataSetSplit`. Requests on consecutive cycles must use distinct data banks. A directory update blocks its bank. [DataStorage](cache/pyrope2/DataStorage.prp) splits each payload into `dataSRAMSplit` lanes. Only the lookup port has the two-cycle SRAM path. Combinational victim and debug reads and L1 read-modify-write ports add logical ports compared with physical macros. Each of the four 128-bit data lanes carries nine SECDED bits. A standard 30-bit L2 tag carries seven. Set `enableDataECC` and `enableTagECC` independently. The read path reports corruption and returns the uncorrected payload. SRAM test controls and the physical tag and metadata port organization remain open.

The instruction cache accepts one speculative line per cycle. A two-line prediction holds the prefetch pointer until both lines are accepted or demand passes it. A redirect cancels unsent prefetches and drains outstanding responses without installing them. The integrated path retries a canceled line after the old response drains. [fdip](sim2/fdip.prp) checks these cases, redirects, backpressure and page boundaries. On a repeated fetch the directory can reuse the previous way if no intervening change invalidates it. The data still comes from the array.

A speculative S1 data lookup can issue on confirmed S2 miss allocation when the link is free. Otherwise the MSHR holds the request. The [miss scheduling test](sim2/missSchedule.prp) checks arbitration and a stalled bypass. L2 sends a hint on S5 hits and S3 refills. SharedL2 queues two return beats per slice, arbitrates instruction and data clients independently in descending round-robin order and holds each winner through the last beat. The instruction path has two more buffer stages and a refill register. With the core stopped, host readback preempts speculative accesses to the same physical SRAM banks. [Replay selection](sim2/releaseOrder.prp) waits one edge on a matching hint for the first beat and two for the second beat or a refill without a hint. Scalar and vector retries check the line again.

The host refill delay `ramCycles` is 39 in the standard profile and 6 in the small profile. The slice adds three edges to an uncontended refill. Stock L2 S3 requests for the second through fifth dependent conflict misses reached refill S3 after 42 edges. The host setting `ramTurnaround=1` leaves one edge between lines. The pinned emulator returned a two-beat line every three edges during a saturated cold fetch burst. This is a measurement of the simulation memory interface. Miss service, arbitration, backpressure, probes and external stalls add cycles. [cacheTiming](sim2/cacheTiming.prp), [bankTiming](sim2/bankTiming.prp), [sliceTiming](sim2/sliceTiming.prp) and [memory](sim2/memory.prp) check pipeline stages, sharing, contention, grant stalls and reloads. The slice test also uses a seven-cycle setting with four 16-byte beats.

With `loadSpeculation` enabled, [IntRob](backend/pyrope2/IntRob.prp) scans the retirement window for the oldest vector load with a ready renamed base. A VSET at the head can forward its computed length and type from ALU3 before retirement. A second configuration change, a vector load, a fence or a CSR operation blocks the scan. One unmasked, non-segmented unit-stride first beat can issue early with zero `vstart`. Further beats, indexed and masked transfers, and fault-only-first loads take the ordered path. Speculation does not update vector registers or report faults before retirement.

[StoreDrain](mem/pyrope2/StoreDrain.prp) registers the ordered, granted direct and probe requests. Store-queue pressure lowers the eviction threshold by one line. See the [copy diagnosis and LEC scope](sim2/ipc/README.md#copy-store-drains-and-d-cache-bank-arbitration) for the regression and remaining timing gaps.

[StoreBuffer](mem/pyrope2/StoreBuffer.prp) registers the matching word and byte enables at S1. If an older store launches alongside a vector load, the overlapping bytes are unavailable to that attempt and force replay. When a draining line stalls, a younger store can allocate another entry for the same line. Newer bytes take precedence. [vectorIssue](sim2/vectorIssue.prp) checks wakeups, overlapping writes, redirects and address mismatches. [buffered](sim2/buffered.prp) checks a partial overwrite during a stalled drain.

[VectorLoad](mem/pyrope2/VectorLoad.prp) borrows the load ports for the active eight-byte halves at S2. A scalar load can share a returned aligned word if the vector read covers the requested bytes. Displaced loads retry. A late overlapping store or a release invalidates speculative data held for the ROB. Consumption checks the ROB slot, address, transfer size, mask and packed mode. At S3 it shifts the captured payload, so a simultaneous store-buffer drain cannot change the value. WideSystem accepts a 16-bit `injectFault` mask relative to a vector load address. Bit zero retains the single-transfer fault behavior. On a fault within a beat, only complete enabled elements before the first bad byte are written. The trap records the faulting byte address and `vstart` identifies the element to resume. [vload.S](programs/vload.S) combines masked stores and loads with a nonzero start across two lines.

[LoadQueue](mem/pyrope2/LoadQueue.prp) selects the oldest ready entry per pipe. A load merges matching bytes from the store buffer and then the youngest matching older stores. The RAW tracker watches unresolved stores. [LoadQueueRAR](mem/pyrope2/LoadQueueRAR.prp) tracks loads that finish ahead of the oldest unfinished load. It folds physical line addresses into 16 bits and checks releases with the same enqueue bypass and registered CAM timing as the pinned RTL. A [bitmap free list](mem/pyrope2/BitMapFreeList.prp) caches two groups of slots. A rejected request waits for two groups of free entries or for older loads to finish. The ROB restarts at a violating load before it or its dependents can retire. [StoreSet](mem/pyrope2/StoreSet.prp) learns load and store PC pairs. It tracks the newest unresolved stores in each set, including stores renamed in the same group. [SSIT](mem/pyrope2/SSIT.prp) registers the decode reads, borrows two ports on a violation and forwards pending writes. [LFST](mem/pyrope2/LFST.prp) checks the previous slots and earlier stores in the group. A strict wait requires a repeated violation, a predicted wait and more than one pending store. Configure `waitTableSize`, `lfstSize`, `lfstWidth`, `storeQueueMultiple`, `lvpredTimeout` and `strictPeriod`. The two flag fields distinguish SQ laps. The core still flushes the full speculative SQ on recovery. Set `storeSets=false` to select the folded-PC wait table or `loadSpeculation=false` to prevent loads from completing past unresolved older stores. [replay.S](programs/replay.S) checks partial forwarding and recovery. The training variant repeats the same delayed store and load four times. It chains four divisions by two to keep the store address unresolved even on a hot fetch. The regular IPC image retains its divide by one. It expects one replay with store sets, two with the two-hit wait table and zero with speculation disabled.

[Hierarchy](cache/pyrope2/Hierarchy.prp) uses tree PLRU in L1 and [DRRIP](cache/pyrope2/RRIP.prp) in L2. Set `l2DynamicRRIP=false` to use SRRIP. The slice tracks prefetch, reuse and release status for policy updates. L1D writes through to a dirty L2 line. A probe on `probeKey` returns the resident line on `snoop` and invalidates local copies. Sample the response before the active edge. Dirty victims update backing memory. [Stream](cache/pyrope2/Stream.prp) trains on distinct 64-byte lines in 1 KiB regions. Its entry count, threshold and distance in lines default to 16, 12 and 64. It issues up to two lines without crossing a region boundary. The implementation models a single coherent client and a probe source. The RTL host holds probes inactive during program runs. Directed cache tests exercise probes separately. Full TileLink or CHI transactions, dirty L1 ownership transfers, the remaining upstream prefetch engines, L1 error protection, transport parity, split unaligned accesses and independent vector load pipelines remain open.

[Load replay](mem/pyrope2/LoadQueueReplay.prp) waits on the matching
line after an accepted miss. A rejected access can retry immediately
once before queue selection. Loads count preceding serial operations
so two members of a compressed group can both issue once the barrier
retires. The [writeback queue](cache/pyrope2/WritebackQueue.prp) holds
each victim until the matching channel and source receive ReleaseAck.
Each channel sends the lowest ready entry and locks through the final
dirty beat. The default queue has 18 entries. A clean release takes
`releaseCycles=8` edges without contention. Data grants can delay
acknowledgment. L1D still writes through, so the release path models
ownership and channel occupancy. The outer delay models aggregate miss service. The port
still lacks the complete coherence protocol and outer cache.

See the [compiled memory inventory](sim2/reference/memories/README.md)
for the XSTile and WideSystem hierarchy diff, including read address
registration, write masks and remaining port differences. The stock/Pyrope DataStorage bench passed
8,448 S3 to S5 comparisons and 1,096 injected ECC faults.

### Running programs

[XSCore](core/pyrope2/XSCore.prp) captures a 32-bit instruction window at the current byte PC when both `fetch` and `fetchReady` are high. The data port uses byte addresses, log2 byte sizes and right-justified data. Hold off `memReady` to stall a request. A faulting transaction must have no memory side effect. A vector operation can transfer many elements before a single instruction retires.

[XSSystem](core/pyrope2/XSSystem.prp) supplies the instruction window, atomic operations, a reservation and a power-of-two SRAM of 512 doublewords by default. With `run=0`, load a little-endian program via `load`, `slot` and `word`. Assert `run` and drive `fetchEnable` and `dataEnable`. The [examples](programs/) start at `resetVector` (default 0x80000000), store a signature at byte offset 1024 and stop the test at a breakpoint. Set `mstatus.VS` before vector use.

* Select `hasA`, `hasC`, `hasM`, `hasDiv`, `hasVPU`, `vlen`, `elen` and `resetVector` with `XSConfig.params`. The disabled-extension profile checks that attempted operations trap. The vector tests use VLEN 128 and 256 and ELEN 64.
* Scalar execution includes RV64 integer, multiply/divide, compressed integer expansion, LR/SC, AMOs and machine-mode synchronous traps with direct entry and `mret`. Vector execution includes configuration, integer arithmetic with a separate vector divider, reductions, masks, permutations, unit-stride, strided and indexed memory operations, mask and whole-register transfers, segmented accesses, fault-only-first loads and restart at `vstart`. Moves, merges, index, same-width integer reductions and divide operations apply the mask and tail policies at register writeback. Comparison masks retain earlier results across group boundaries and set tail bits to one. Element-serial operations preserve undisturbed lanes. The V bit in `misa` remains clear pending complete support.
* The wide core still needs concurrent noncontiguous I-cache demands, grouped updates to the predictor SRAMs, cycle-accurate redirect and ROB walk, physical ROB packing, register port arbitration, multi-agent coherence and broader privileged, translation and vector coverage. OS boot remains unverified. See the [frontend kernel results](sim2/ipc/frontend.csv) for the remaining timing differences.

## Verification

See [stress loops and privilege exceptions](sim2/ipc/README.md#stress-loops-and-privilege-exceptions-december-25) for high-IPC, branch recovery, wrong-path and M/VS tests, including nested translation, M/HS/VS trap delegation and isolated CSR and TLB differential checks.

Run from the suite root with the pinned LiveHD revision.

```sh
bazel test --test_tag_filters= //xs:xs_test --test_output=errors
```

For a local LiveHD checkout add `--override_module=livehd=../livehd`. With an existing build, set `LHD` and `LHD_SIMRT` to absolute binary paths and run `xs/sim2/check.sh`. The script prints its log directory.

The test checks Pyrope style, compiles modules with default parameters and runs the [simulation cases](sim2/). They exercise recovery, stalls, queue wrap, exception priority, branch correction, vector configuration changes, allocation conflicts and cancellation. A deterministic 2,048-cycle stream checks instruction ordering, stalls and flushes at the standard eight-wide decode setting. The ALU test generates deterministic Python reference values. Compressed legality is checked across all 65,536 halfwords with FS enabled and disabled. Expansion bits are checked on selected instructions. Simulation initializes unknown data to zero. The checks do not establish cycle equivalence to the Chisel design.

The test also runs the committed program images under independent instruction and data stalls. Regenerate them with `python3 xs/programs/assemble.py --write`. Omit `--write` to detect stale images. Add `--qemu` to compare user-mode signatures at both widths with qemu-riscv64. This optional step needs Clang, LLD and llvm-objcopy (tested with LLVM 19). The user-mode harness omits machine CSR setup and writes the same signature via a system call. Machine-mode programs use directed expectations.

[kernel.c](programs/kernel.c) is compiled with Clang at `-O3`. The LLVM 19 image processes 19 integers using whole-register loads and stores, vector multiply-accumulate and a scalar tail. Compiler versions may generate different bytes. The assembler links each optional C file to its assembly harness by stem.

### Swapping the IFU in DefaultConfig

[Ifu](frontend/pyrope2/Ifu.prp) takes the paired ICache response, FTQ redirects and CSR updates and drives IBuffer, FTQ writeback, the guest address memory and the uncached bus. [IfuAlign](frontend/pyrope2/IfuAlign.prp) carries split instructions across packets and aligns the compacted lanes to the enqueue pointer. [IfuUncacheUnit](frontend/pyrope2/IfuUncacheUnit.prp) waits for older instructions when required and handles retries. This path has its own pipeline registers. The all-Pyrope WideSystem still uses its earlier fetch path.

Run these commands from `xs` with the pinned Chisel checkout in `NOOP_HOME`, its generated DefaultConfig directory in `RTL` and the LiveHD checkout in `LIVEHD`. The compiler and Verilator must be on PATH.

```bash
export WORK=$(mktemp -d)
sim2/reference/check_blocks.sh Ifu IfuUncacheUnit FrontendTrigger
mkdir "$WORK/hybrid"
for f in "$RTL"/*; do
  if [[ ${f##*/} != Ifu.sv ]]; then ln -s "$(realpath "$f")" "$WORK/hybrid/"; fi
done
cp "$WORK/Ifu/Ifu.sv" "$WORK/hybrid/Ifu.sv"
```

Use the hybrid directory in place of the stock RTL directory for the existing Verilator build. Keep the original SimTop and compile exactly one definition of `Ifu`. The replacement contains the LiveHD memory primitives and private module names. The `instrBoundary` hierarchy preserves the simulation logger's checks by comparing the Pyrope boundary bits with a separate parcel walk. To replace just one child, keep the stock parent and substitute that child's file instead.

[The adapter and replay driver](sim2/reference/ifu_swap.py) check the pinned flattened ports. They map 65 inputs and 368 outputs for the IFU. The second block size is retained in the upstream registers without driving an output. Slot 35 is padding. Other core configurations need a matching port map. The [native test](sim2/ifu.prp) exercises the smaller Pyrope configuration with two alignment banks.

```bash
python3 sim2/reference/ifu_swap.py "$RTL" "$WORK/long" --livehd "$LIVEHD" --seed 1729 --cycles 65536
```

Use `--emit-only` to generate just the replacement. The stock module paces the input trace. Both Verilator models sample before the active edge. The comparison starts after four reset cycles. It checks control signals, counters and logger probes every cycle. It compares payloads when the corresponding transfer is valid, including stalled packets and all valid or enabled instruction lanes. The two child tests check all output bits. The work directory retains the input records, expected and observed outputs, and build logs.


### Swapping the instruction buffer and FTQ queues

[IBuffer](frontend/pyrope2/IBuffer.prp) accepts the native IFU lane mask, corrected enqueue mask and pointer. Its 48 entries use four write banks and eight read banks. The read window advances on a bypass and can fill spare decode lanes during a stall. The queue tracks the first pending exception and runs [VTypeGen](backend/pyrope2/VTypeGen.prp) on fresh decode lanes. The configuration controls `ibufSize`, `ibufReadBanks`, `writeBanks`, `fetchBlockSize` and `decodeWidth`. Existing dense-packet clients call `Packed` for bank alignment.

[PrefetchQueue](frontend/pyrope2/PrefetchQueue.prp) arbitrates predicted and software requests. The defaults give it eight entries, one empty slot, three load ports and a preference distance of two. [ResolveQueue](frontend/pyrope2/ResolveQueue.prp) combines the three branch units and the IFU into 16 rows of eight branch slots. Simultaneous resolutions of the same FTQ pointer share a row. Redirects suppress younger rows for three cycles, and BPU slot reuse invalidates a row regardless of its wrap bit. The parameters are `softPrefetchEntries`, `preferFdipDistance`, `loadPipelineWidth`, `resolveEntries`, `resolveSlots` and `branches`.

Run from the same environment as the IFU example. Each single-block target produces a replacement with the stock module name. To test one in SimTop, substitute just that file in a fresh RTL directory. The [emulator comparison](sim2/ipc/README.md#checking-the-ifu-in-the-upstream-core) records which substitutions have run in the full system.

```bash
sim2/reference/check_blocks.sh IBuffer FetchPath PrefetchQueue ResolveQueue FtqQueues
```

`FetchPath` wires IFU outputs to IBuffer and returns ready to the IFU. It models the pipeline-empty gate using the current and previous queue-empty signals and the backend input. The test drives the FTQ redirect and queue flush together. `FtqQueues` keeps the upstream FTQ parent, replaces both queue children and compares all 427 parent outputs and three child logger probes. The stimuli stress ports independently and can include combinations a running core would never produce. Counts of valid signals include stalled cycles.

To reproduce each 114,676-cycle result below, use the default 16,384-cycle run above and these additional seeds. Each run excludes four reset cycles.

```bash
for block in IBuffer FetchPath PrefetchQueue ResolveQueue FtqQueues; do
  for spec in 32768:137 65536:104729; do
    python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/$block-${spec#*:}" \
      --block "$block" --livehd "$LIVEHD" --cycles "${spec%:*}" --seed "${spec#*:}"
  done
done
```


### FTQ and cache substitutions

[Ftq](frontend/pyrope2/Ftq.prp) replaces the whole DefaultConfig queue including both children. It keeps the speculative tail, fetch, prefetch, commit and confirmed pointers separate. It selects the backend lookahead or delayed redirect, carries the IFU return address and exception state, and holds training data under backpressure. [FtqPerf](frontend/pyrope2/FtqPerf.prp) supplies the predictor checks consumed by SimTop. The adapter pairs metadata by field name. The default metadata widths describe this RTL revision and the parent assumes one prediction block and up to two fetches. [WideFtq](frontend/pyrope2/WideFtq.prp) still serves the separate WideSystem model.

[ICacheMissUnit](cache/pyrope2/ICacheMissUnit.prp) has four demand slots and ten prefetch slots by default. Issue follows index priority for demand and FIFO order for prefetch. An outstanding slot killed by a fence retains its ID through the final refill. The test responder accepts overlapping requests, returns complete lines out of order across sources, and injects denied and corrupt beats.

[ICacheDataArray](cache/pyrope2/ICacheDataArray.prp) and [ICacheMetaArray](cache/pyrope2/ICacheMetaArray.prp) control the eight data banks and two interleaved tag banks. [L2DataPipe](cache/pyrope2/L2DataPipe.prp) controls the two multicycle set banks of the coupled L2 DataStorage. These three tests instantiate the same Chisel SRAM banks and memory-test wiring on both sides and compare internal commands in addition to public outputs. Memory-test pins are idle. The D-cache tests cover both SECDED detectors and the registered tag and combinational data correction paths.

#### Cache controllers and hierarchies

The hand-written controllers in [cache/pyrope2](cache/pyrope2) use the XS configuration. The pin adapters target the pinned DefaultConfig elaboration. The separate WideSystem still uses its earlier cache models.

| Replay target | Hand-written logic in the candidate |
|---|---|
| ICache | ICacheMainPipe and ICachePrefetchPipe, the miss unit and both array controllers |
| MissQueue | All 16 MissEntry instances and CMOUnit |
| DCache | MissQueue substitutions plus both ECC detectors and correction |
| MSHRCtl | MSHRSelector and the four-entry SourceB probe queue |
| Slice | L2DirectoryPipe, L2DataPipe and the MSHRCtl substitutions |
| MSHR and MainPipe_1 | Generated Pyrope only, to check the coherence state machine and main pipeline separately |

The ICache demand path aligns two fetch blocks, each spanning up to two lines. It handles refill bypass, RVC alignment, PMP faults and ECC reporting. The prefetch path retries translation, checks tags and tracks fills while waiting for the way queue. MissEntry merges pending stores byte by byte with two grant beats. It tracks forwarding, retries, probes and victim blocking. The two-stage directory checks tags, reservations and RRIP state. Its tag code requires ECC with 26 to 57 tag bits. SourceB delays probes behind conflicting grants and arbitrates ready probes in two levels.

[cache_hierarchy.py](sim2/reference/cache_hierarchy.py) translates the remaining hierarchy from the reference SystemVerilog to Pyrope in the work directory, compiles that Pyrope, and substitutes the manual modules. The generated parent retains the reference parameters. ICache and Slice retain physical arrays and test wiring. The Slice wrapper reconnects DataStorage across the memory clock boundary. The standalone Directory replay compares 20 internal memory signals as well as the public interface. Slice also runs a directed 12,336-cycle replay with 128 exclusive acquires. It checks the CHI request, two grant beats, a snoop, the probe address and the response cycle for each set. This checks integration with the generated logic and does not establish an independent translation of every controller.

Use the environment above and a separate scratch directory. Each run compares every output bit after four reset cycles, including inactive payloads. The first seed uses 16,384 total cycles and the other six each use 16,384 post-reset cycles. The selector test enumerates all 15 exposed input bits. Its last choice is implicit. ICache receives held requests and two-beat fills. SourceB receives deliberate grant conflicts. The remaining cache tests include independent pin stress and can exercise combinations outside the protocol.

```bash
targets=(Ftq ICacheMissUnit ICacheDataArray ICacheMetaArray DataStorage DCacheEccDetect DCacheEccDetect_160 DCacheEccCorrect
         ICacheMainPipe ICachePrefetchPipe ICache MissEntry CMOUnit MissQueue DCache Directory SourceB MSHR MSHRCtl MainPipe_1 Slice)
for block in "${targets[@]}"; do
  python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/$block" --block "$block" \
    --livehd "$LIVEHD" --lhd "$(command -v "${LHD:-lhd}")" --extra-seeds 1 7 123 987 12345 98765
done
python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/MSHRSelector" --block MSHRSelector \
  --livehd "$LIVEHD" --lhd "$(command -v "${LHD:-lhd}")" --cycles 32772
```

The LiveHD simulation in [cachePipelines.prp](sim2/cachePipelines.prp) uses four ways, four L2 miss slots, eight L1 data miss slots and two load pipelines. It checks a fully reserved set, a grant conflict, a masked store across a refill, a cache management request and the two fetch paths.

For the [mixed emulator](sim2/ipc/README.md#checking-the-ifu-in-the-upstream-core), generate the following files in a fresh directory. Use the 13 `.sv` files in place of their namesakes in a separate SimTop build. The four Directory wrappers share one implementation, as do the four DataStorage wrappers. The `.v` files are intermediate results. This build leaves the other upstream modules, including MSHRCtl, intact.

```bash
python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/paths" --block CachePaths \
  --livehd "$LIVEHD" --lhd "$(command -v "${LHD:-lhd}")" --emit-only
```

### Load replay, CSR and vector configuration

Use the same DefaultConfig RTL and compiler as above. To replay the
seven seeds per top, run

```bash
for block in LoadUnitS2 LoadUnitS3 NewLoadUnit LoadQueueReplay NewCSR CSR VSetFuncUnit VSetUnit; do
  python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/$block" --block "$block" \
    --livehd "$LIVEHD" --lhd "$(command -v "${LHD:-lhd}")" -j 12 --extra-seeds 1 7 123 987 12345 98765
done
```

The scoreboard compares every output bit, including inactive payloads,
for 114,684 cycles per top after initial reset. Randomized inputs exercise
control combinations outside regular program execution. They do not
guarantee legal transaction sequences or exhaustive coverage.

| Top | What runs in Pyrope |
|---|---|
| LoadUnitS2 | Forwarding, store address overlap and age, cause bits and fast replay eligibility in [LoadReplay](mem/pyrope2/LoadReplay.prp) |
| LoadUnitS3 | Fast retry, queue fallback, joined head selection and late ECC in [ReplaySelect](mem/pyrope2/ReplaySelect.prp) |
| NewLoadUnit | Generated parent and both replacements above |
| LoadQueueReplay | Generated replay queue, independent of the smaller manual queue in WideCore |
| NewCSR | Request and response state machine, including asynchronous IMSIC replies |
| CSR | NewCSR replacement and three-stage writeback with redirect filtering |
| VSetFuncUnit | VL, VLMAX and VTYPE computation for all three forms and saved VL |
| VSetUnit | Stock wrapper around the replacement VSetFuncUnit |

The stage and CSR adapters preserve the remaining Chisel logic, including
the CSR register file and privilege checks. To reproduce the mixed cache
and LSU SimTop, add the two stage files to the 13 cache files above.
Replace each matching original once in a fresh RTL build.

```bash
for block in LoadUnitS2 LoadUnitS3; do
  python3 -B sim2/reference/ifu_swap.py "$RTL" "$WORK/paths" --block "$block" \
    --livehd "$LIVEHD" --lhd "$(command -v "${LHD:-lhd}")" --emit-only
done
```

WideCore uses the S2 classification, S3 selection, CSR access and
writeback, and vector configuration logic directly. Its head-only CSR
path has no speculative redirects during writeback. Vector memory shares scalar cache ports and validates speculative data at the ROB head. See the
[retirement diagnostics](sim2/ipc/README.md) for the remaining differences.


### Comparing individual blocks to XiangShan

Run [sim2/reference/check.sh](sim2/reference/check.sh) with NOOP_HOME set to a disposable checkout of the pinned revision with its submodules, LIVEHD set to the compiler source tree and Mill 0.12.17, Java 17, lhd and Icarus Verilog on PATH. The script adds temporary Scala wrappers during the Mill build and removes them on exit. It uses DefaultConfig, with performance logging disabled. Only the design portion of the emitted Chisel RTL enters Icarus because it lacks support for the separate verification layer bindings.

The bench compares both 18-entry age-selector outputs and the micro BTB hit on each of 8,192 cycles. A hit also checks the target, position and branch attributes. The first cycle always requests a lookup because the Chisel predictor leaves the stage-one hit register uninitialized until then. The stimulus includes held lookups, two enqueue ports, simultaneous training and replacement pressure from 64 distinct PCs. The separate [bank test](sim2/reference/BankPair.sv) writes all 8,192 rows of a standard slice and checks 8,448 two-cycle reads in both RTL implementations against the expected payload. It alternates banks and inserts bubbles for repeated reads of a single bank. It also compares the stored encodings and injects 1,096 single and adjacent double faults at the S5 decoder inputs. The [policy test](sim2/reference/PolicyPair.sv) compares all 65,536 eight-way age vectors with varied operation types and tag fault masks. The [divider test](sim2/reference/DividerPair.sv) compares data, completion, input availability and advance notice over 2,048 cases including 107 cancellations.

The [refill pipeline](cache/pyrope2/Refill.prp) snapshots busy ways at S1, flags a full set at S2 and selects or retries the victim at S3. The MSHR keeps returned data while it waits for a way. Three unsuccessful attempts trigger 20 pending cycles of backoff. This slice still services a release locally and holds hit ways through acknowledgement. The full coherence state machine, release queue and downstream protocol can change the lifetime of those reservations.

[VectorIndex](backend/pyrope2/VectorIndex.prp) produces a full destination register per step for `vid.v`. The component bench compares 25,360 cases with Yunsuan VMAlu and MergeUnit, varying element width, register position, restart, length, mask and agnostic policies. The bench checks raw index values, merged data and the next register boundary. [VectorCompare](backend/pyrope2/VectorCompare.prp) checks its raw predicates against the two upstream Yunsuan adder slices and its packed mask against an independent writeback check in 32,768 cases. Vector register updates still serialize at the ROB head.

After building the DefaultConfig emulator below, run `sim2/reference/check_blocks.sh` with the same environment and Verilator on PATH. Set `RTL` to use a saved baseline in place of `$NOOP_HOME/build/rtl`. The runner prints the first mismatching cycle and exits on failure. Each pair drives identical inputs into both modules on the same clock.

| Block | Compared behavior | Extent |
|---|---|---|
| IFU | Paired responses, all active lanes, exceptions, uncached requests, pointers, redirects, triggers, counters and boundary probes | 114,676 cycles across seeds 42, 137 and 1729, with 37,738 valid packet cycles and 18,272 redirects |
| Uncached fetch and frontend trigger | Separate replacements in the stock IFU interface hierarchy | 16,380 cycles per child |
| Micro return predictor | Held and usable targets, stalls, S2 and S3 overrides, redirects | 32,768 cycles with 1,473 redirects |
| Ahead BTB | Prediction, target and position with one tag per row and separated updates | 4,096 lookups with 3,328 hits |
| Path history and TAGE keys | Path hashing, index and raw tag for all eight tables against Phr and Tage | 32,768 cycles |
| Main BTB and TAGE | Base direction, target, provider and fast and late directions at zero history with separated training | 4,096 lookups with 4,032 providers and 161 fast/late differences across all eight tables |
| FTQ control | BPU, IFU and prefetch pointers, ready, valid, commit, prefetch addresses and line pairing | 32,768 cycles with 3,167 overrides, 1,127 stalls and 2,616 prefetch pairs |
| Instruction buffer | 358 inputs, 242 outputs, 55 logger probes, all valid lanes including exceptions and vector types, nine performance outputs | 114,676 cycles and 847,272 valid lane observations |
| IFU and instruction buffer | Coupled backpressure, active fetch packets and valid decode lanes | 114,676 cycles, 18,794 redirects and 404,549 valid lane observations |
| FTQ prefetch queue | All request fields, pairing, arbitration and pointer check | 114,676 cycles, 30,218 paired and 2,184 mixed request cycles |
| FTQ resolve queue | All slot payloads including inactive data, training valid and two logger probes | 114,676 cycles and 74,871 valid training cycles |
| Stock FTQ with both queues replaced | All external outputs and queue probes | 114,676 cycles and 82,555 valid training cycles |
| Dense instruction buffer adapter | PC, instruction bits, FTQ tag, valid lanes, readiness and empty state against IBuffer | 32,768 cycles with 199,380 instructions, 4,302 stalls and 338 flushes |
| L1 instruction replacement | Victim selection with concurrent demand touches and allocations | 32,768 cycles with 16,569 allocations and 1,050 three-way overlaps |
| Return stack | Top, pointer snapshots, counter, overflow, speculative writes, commits and repairs | 32,768 cycles with 1,646 recoveries |
| Vector integer divider | Input ready, latency pulse and count, output valid, quotient, remainder and flush | 3,661 completions and 435 cancellations |
| Vector type decoder | Type before and after each slot, holds, commits, walk and recovery | 524,288 slots over two 32,768-cycle sweeps |
| Vector moves | One-register moves, masked merges and scalar broadcasts at every element width | 32,768 cases |
| Integer free list | All eight candidate tags, available count and allocation readiness | 23,296 cycles with 558 blocked cycles and 256 redirects |
| Integer rename table | Read holds, write collisions, bypass, old mappings, frees, redirects and saved snapshots | 16,384 cycles with 512 redirects |
| Store set ID table | Eight registered reads, labels on valid hits, strict state, violation updates and timeout sweeps | 311,776 port samples after reset |
| Last fetched store table | All eight wait decisions, strict flags and SQ pointers, two issue ports, CSR controls and recovery | 32,764 cycles with 574 redirects |
| Load data path | S3 cacheable data from the D-cache, store buffer and younger SQ bytes | 32,768 cases including 10,132 overlapping masks |
| Load ordering (RAR) | All three ready and replay ports, full threshold, release bypass, ROB wrap and address aliases | 13,824 cycles with 28,672 queries, 2,304 blocked and 7,445 replay responses |
| L2 slice hit path | S1 acceptance, S3 hit or miss, bank hazards, final grant cycle, source and data | 8,192 hits, 16 misses, 4,096 stalls and 8,192 grants |
| L2 directory | Refill selections, conflicts and retry timing | 4,075 responses with 31 retries |

Pass module names to rerun individual tests. For example, from this directory run

```sh
sim2/reference/check_blocks.sh MicroRas RasStack
sim2/reference/check_blocks.sh AheadBtb BranchTables PathKeys FtqControl FetchBuffer ICacheReplacer
sim2/reference/check_blocks.sh VTypeGen VectorMove VectorReduce VectorDivide
sim2/reference/check_blocks.sh RenameTable StdFreeList
sim2/reference/check_blocks.sh SSIT LFST LoadQueueRAR Forward StoreData
sim2/reference/check_blocks.sh Refill L2Slice
```

The [forwarding test](sim2/reference/ForwardPair.sv) drives the stock `LoadUnitDataPath` and Pyrope on the same S2 bytes. The bench constructs two successive masked writes, supplies a younger SQ overlay and drains at acceptance. It compares active S3 bytes against Chisel. Separate assertions check port ownership, stall timing and the earliest injected fault. The bench supplies the masks directly, so it does not establish equivalence of queue lookup or scheduling.

The [load ordering test](sim2/reference/LoadQueueRARPair.sv) compares the cacheable, data-valid path with one ROB slot per load. It includes 256 intentional aliases and checks backpressure through drain and refill. The port still lacks per-lane cancellation, noncacheable allocation and the split-access path. It restarts at the younger load through the ROB. The test stops at the query response and does not check recovery.

[VectorReduce](backend/pyrope2/VectorReduce.prp) combines one source register with the accumulator per step and writes the destination only after all source registers have been read. The [test](sim2/reference/VectorReducePair.sv) checks 32,768 cases against a sequential loop. With the experimental RTL, `VECTOR_PATCH=1 sim2/reference/check_blocks.sh VectorReduce` also compares all cases with the added Chisel reduction unit. This extra check is specific to the patch.

The [store-data test](sim2/reference/StoreDataPair.sv) checks 302,240 combinations of source position, vector length, element width and aligned address offset against a byte loop. Point RTL at the [experimental build](sim2/ipc/README.md) and run `VECTOR_PATCH=1 sim2/reference/check_blocks.sh StoreData` for an additional 1,952 unmasked register-aligned comparisons against VStdWrapper. The stock wrapper has no VL input.

The [slice test](sim2/reference/L2SlicePair.sv) fills all eight ways of 1,024 sets. It connects the upstream Directory to GrantBuffer through a test adapter that constructs an uncontended S5 GrantData from each S3 hit. It checks the cycle and payload of the completed two-beat transfer against the Pyrope slice. It leaves MainPipe, competing tasks, D backpressure and the outer miss response untested. The [bank test](sim2/reference/BankPair.sv) checks the data array separately.

The vector decoder test runs both a legal-predecessor sweep and a reserved-immediate chain. The latter includes LMUL 4 followed by a keep-VL instruction. Chisel leaves the intermediate capacity unspecified. The pinned decoder ignores SEW bit 2 in this path and sets several mask bits for LMUL 4. The DefaultConfig translation preserves that behavior for the next lane while keeping the architectural legality check separate. A different minimization of the upstream decoder could change these cases.

The block tests isolate these interfaces. They leave the timing of the surrounding queues and pipelines to the whole-core diagnostic. Use `sim2/reference/check_refill.sh` to run just the L2 directory check. This compares the two stages of retry signaling, occupied masks and selected ways against the generated Directory RTL. It exercises all 16 MSHR inputs and concurrent S3 decisions with invalid metadata. The test isolates directory behavior from the sources of MSHR status and from replacement history.

### Whole-core diagnostics

[Run identical machine images on the upstream emulator and WideSystem](sim2/ipc/README.md). The comparison checks retirement order, breakpoints and signatures before reporting gaps and IPC. Twenty-two of 27 images complete on stock XiangShan and Pyrope. Four stall at the vector index instruction and the scalar broadcast disagrees with NEMU. The original 25 passed with the [experimental patch](sim2/ipc/vector.patch) in a separate reference build. See the [regular loops](sim2/ipc/README.md#regular-loops), [fetch diagnostics](sim2/ipc/README.md#call-and-return-prediction), [forwarding probes](sim2/ipc/README.md#load-and-store-forwarding) and [vector results](sim2/ipc/vector-results.csv) for the remaining timing gaps.

### Retirement timing within Pyrope

Run `sim2/check_edges.sh` with LiveHD and Verilator to compare the wide system on both engines at every execution edge. Set `LIVEHD` to the source tree. Use `--program counter --no-stalls` for a single regular loop. See [simulation measurements](sim2/ipc/README.md#simulation-measurements).

Run `sim2/check_rtl.sh` from this directory with Icarus Verilog and lhd on PATH and LIVEHD set to its source directory. Set WORK to keep the generated RTL, logs and traces in a chosen directory. The script checks signatures and compares ordered retired PCs and trap causes before printing one CSV row per program. Its reference is XSSystem. The throughput program spans multiple ROB revolutions and includes a wrong-path store. Its expected count is 426 retired instructions.

A trace includes one `TRACE,program,cycle,count,pcs,issued,trap,cause` row per cycle and a `PASS program` marker after signature verification. Cycle zero starts with run enabled, after loading SRAM. The window includes the final breakpoint cycle. Traps do not count as retired instructions. PCs are hex in retirement order separated by `|`. The issue mask and trap cause are hex. The single-issue reference uses commit as a proxy for issue. Fetch stalls on cycle 0 modulo 4 and data stalls on cycles 0 through 2 modulo 8.

For a matched configuration, run `python3 sim2/compare_trace.py reference.trace candidate.trace --exact` to check the retirement and trap cycle of every instruction. Use `--max-delta-pct P` for an explicit per-program IPC tolerance in percent. A timing comparison needs identical images, memory behavior, starting state and measurement boundaries. PC agreement and signatures alone cannot establish full ISA correctness.

## Attribution

Derived from XiangShan under [Mulan PSL v2](LICENSE). Upstream copyrights include the Institute of Computing Technology, Chinese Academy of Sciences, Peng Cheng Laboratory and Beijing Institute of Open Source Chip (BOSC). The shared Chipyard code is maintained separately in this repository.

## Translation, protection and vector FP

The default core follows XiangShan d42c05513b. Its Parameters.scala
advertises Svade and NewCSR fixes ADUE at zero. Access to a page with
A clear faults, as does a store with D clear. The software handler can
set the missing bit and retry. The [pages guest](programs/exceptions/pages.S)
checks these faults, locked PMP, a split instruction and translated data
on noncontiguous pages. The [software interrupt guest](programs/exceptions/softirq.S)
checks pending, vectored entry, clearing and return. Compare the retirement
stream and exception probes with the pinned emulator.

~~~sh
sim2/ipc/check.sh pages
sim2/ipc/check.sh softirq
sim2/ipc/check.sh nestedvm
sim2/ipc/check.sh privilege
~~~

Run these module checks from xs, with RTL pointing at the DefaultConfig
Verilog directory, LHD pointing at an optimized build, and work pointing
at a new temporary directory.

~~~sh
python3 -B sim2/reference/mmu_lec.py "$work/mmu" --rtl "$RTL" --budget 25
python3 -B sim2/reference/check_exceptions.py "$RTL" --work "$work/permissions"
python3 -B sim2/reference/check_pmp.py "$RTL" "$work/pmp"
python3 -B sim2/reference/vector_float_lec.py "$work/vfp" --rtl "$RTL"
python3 -B sim2/reference/check_vector_float.py "$RTL" "$work/lanes"
python3 -B programs/assemble.py --qemu
~~~

* [MMU and CSR checks](sim2/reference/mmu-lec.csv) include separate
  eight-cycle checks of the 32 PMP address outputs. Each tracks the state
  of the observed address with arbitrary write index, data and external
  configuration. This is sufficient for each address because another
  address cannot supply its data. The adjacent TOR lock remains symbolic.
  The PMP permission proof isolates PMP using permissive PMA and debug
  enabled. The [replay](sim2/reference/pmp-bank-sim.csv) also checks
  the assembled bank under changing lock and addressing modes.
* [FP checks](sim2/reference/vector-float-lec.csv) cover the supported
  packed miscellaneous operations, flag replication and both estimate
  tables. [Replay](sim2/reference/vector-float-sim.csv) compares the low
  active element and its five exception bits on the generated arithmetic,
  divider and conversion units. Inputs are stable across each transaction.
  Each row groups a funct6, unary subopcode and SEW in bits.

The core has separate instruction and data walkers sharing a memory port.
The instruction, load and store TLBs cache the leaf extent from 4 KiB
through 512 GiB, including 64 KiB NAPOT. Nested lookups use the smaller
extent. Each hit rechecks physical protection. Invalidation is conservative. Work remains on the shared L2 TLB, concurrent
walks, page memory types, full interrupt routing and OS bring-up.
Vector FP min/max, sign injection and classification operate in parallel
on 64-bit slices. Other arithmetic and reductions execute by element. Issue timing,
unordered reduction order and back-to-back vector dependencies still
need comparison. The block checks do not establish whole-core equivalence.

The isolated vfdivide program uses fences to separate conversion and
division. Two additional programs reproduce failures with the pinned
DefaultConfig emulator. Run sim2/ipc/check.sh with vfloat for the VFEX1
multiple-output assertion at cycle 8296 or vfmask for the vector register
v2 mismatch with NEMU at cycle 8289. Both pass the Pyrope signature
checks and the QEMU user-mode signature checks at VLEN 128 and 256.
Neither is counted as a successful stock run.

## Recovery and execution checks

[Retirement traces](sim2/ipc/recovery.csv) and [opaque-memory synthesis](sim2/reference/asap7/recovery.csv)
cover the integrated partial core. After an EXU redirect the integer,
floating-point and memory queues suppress younger issue by circular ROB
age. The oldest redirect remains in force through the retirement flush.
Already executing FP operations and the full rename recovery walk still
need comparison. Link-producing jumps share a resolution port with the
branch unit.

Run the [RTL comparisons](sim2/reference/recovery-lec.csv) with the
unmodified DefaultConfig split RTL and a fresh work directory.

```sh
python3 -B sim2/reference/recovery_lec.py "$work/recovery" --rtl "$rtl"
python3 -B sim2/reference/vector_float_lec.py "$work/vfloat" --rtl "$rtl"
```

* Release and TrainGate compare FTQ commit and training handshakes.
* Cancel checks LoadUnitS1 age ordering with head-relative wrap,
  an exclusive cut and delayed redirects disabled.
* Leaf checks isolated TLBFA tag and PPN selection. It excludes refill
  arbitration, address-space permissions and invalidation.
* InterruptGate checks the registered M, HS and VS gates through ten
  cycles with symbolic candidate IDs. Interrupt ranking and AIA remain
  separate issues.
* VectorFloatMisc compares the actual packed slices and byte flags
  for 16, 32 and 64-bit elements. [packedFloat](sim2/packedFloat.prp)
  checks exception masking across vstart, mask bits and the tail.

[cacheTiming](sim2/cacheTiming.prp) exercises an I-cache redirect while
the read banks still contain a partial next line. [memory](sim2/memory.prp)
fills a blocked SourceB queue, sends a request to another slice and
checks all five transfers on the shared port.
