# WayLookup, load dependencies and CHI transactions

Checkpoint 68 uses lhdsuite `56d63830`, LiveHD `590735d3d` and the
clean `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2` DefaultConfig RTL.
The [structural audit](structural.csv) checks occurrences. The
[formal results](transaction-lec.csv) describe smaller comparisons.

## WayLookup

The 32-entry queue tracks FTQ generation and index, PC, sets, way
masks, translation metadata and the outstanding exception. Two writes
and two reads can move the pointers in one cycle. Refills update
matching entries and interlock reads. In BankedFetch, speculative
lookups use idle metadata cycles. A demand checks the FTQ pointer,
physical tag and set before using the result. The direct metadata
fallback and two recently used ways remain live.

The integrated FTQ supplies one hint at a time. The path skips the
second-line marker, flushes on rewind and suppresses virtual hints.
Dual insertion, dual consumption, precise BPU tail rollback and
translated exception traffic are exercised at the queue boundary only.

The control comparison ties off refills and checks ready, valid,
dual and both exception indications. Yosys prunes the unrelated payload
logic in `way_trim`. An initial counterexample offered a fault, then
combined rollback with a two-slot dequeue when just one slot was
valid. Matching the upstream circular distance and free-space widths
fixed the ready signal even on that unconstrained input. The corrected
cut passed six cycles. At ten LiveHD exhausted its work budget. Yosys SAT completed
the ten-cycle comparison and a separate induction proof. The induction
relation equates the head, tail, last FTQ index, saved exception pointer
and exception-valid bit. The stock exception bit must be one when
valid. The base checks the cycle following reset. The inductive step
starts at arbitrary related states and checks equality after one
transition with reset inactive. This proves control for all such
cycles, excluding refills, payloads and mid-run reset assertion.

Verilator compared all exposed valid fields against ICacheWayLookup
for 32,768 cycles. It counted 10,807 read transfers, including 5,993
pairs, 595 stalls, 265 faults and 31 cycles at full occupancy. The
generated second output omits tag and PBMT. The differential test
drives refill updates as well as redirects and flushes.

## Speculative issue

LoadDependencies merges the two integer source notices and moves each
load-pipe dependency into its second age. The issued destination, ROB
slot and dependency mask stay together. A failed parent or recovery
restores the busy bit and invalidates speculative cache state. A
two-load failure checks the dependent producer in [specWake](../specWake.prp).

The reference cut extracts the full next-state equation for physical
row 1 of BusyTable with six integer wakeups and three load pipes.
The live implementation stores a sparse record for each fixed-latency
integer issue slot. The proof covers the age equation. It does not
prove scheduling, the sparse encoding, or end-to-end FP and vector
wakeups.

## Coherence

* Each L2 slice has request and snoop queues. Grant ownership and
  queued victim addresses interlock conflicting probes. The hierarchy
  rechecks grants when a queued probe reaches SourceB.
* The read path holds the response ID until CompAck. The 256-bit
  receiver checks parity and poison. Copyback holds the victim and
  DBID across stalls. A shared arbiter keeps the data channel with
  its owner through the last beat. Snoop responses outrank CompAck.
* A rejected request waits for both RetryAck and a protocol credit.
  The 78-entry and two-entry queues retain source and type. The live
  home reserves one slot per bank and supplies type zero. The default
  capacity includes the stock 16 MMIO positions, without an MMIO credit
  producer. A matching credit releases one waiter. The
  [contention test](../chi.prp) caught a broadcast clear that erased a
  second waiter. Only the successful entry now consumes its reservation.
* RXRSP is a combinational field mapping. The integrated constant
  opcode and local source wiring eliminate the distinct instance.
  Both Queue rows in the audit report the common module count.
  The specialization checks require one instance of each depth.

The queue comparison exposes the stock S2 ready wire, which CIRCT
removed from the port list. It masks empty payloads on both sides.
A reset between edges at cycle 4,095 exposed synchronous pointer
resets. With asynchronous resets both queues matched 65,536 cycles
each, including 36,079 and 22,068 pops at depths 78 and 2.
Independent SAT comparisons on the emitted RTL passed ten cycles for
both depths. LiveHD proved four cycles for the 78-entry queue and
reached the 600-second limit at ten. The Yosys flow elaborates the parameterized SRAMs before
building the miter. Without elaboration the default memory parameters
caused a spurious difference.

The local RAM and LLC still supply complete lines in issue order.
There is no external multi-node CHI fabric, full snoop forwarding
and ownership-state matrix, interleaved incoming data, or complete
maintenance and MMIO transaction handling. The proofs cover individual
channels and control equations. They do not establish coherent
end-to-end behavior for competing request nodes.

## Reproduction

From xs, set RTL to the stock generated RTL directory and LIVEHD to
the LiveHD source tree. Use a fresh writable W and put lhd, Yosys and
Verilator on PATH. Each LEC invocation has a 600-second process limit.
Inspect each log for the proof depth, timeout or counterexample.

```sh
R=sim2/reference
python3 -B "$R/transaction_lec.py" "$RTL" "$W/bmc" --bound 10
python3 -B "$R/transaction_lec.py" "$RTL" "$W/short" --case way_trim --bound 6
python3 -B "$R/transaction_lec.py" "$RTL" "$W/short" --case stage2 --bound 4
for block in stage2 stage3 way_trim
do
  python3 -B "$R/transaction_lec.py" "$RTL" "$W/sat" --case "$block" --yosys "$LIVEHD/tech/rtl"
done
python3 -B "$R/transaction_lec.py" "$RTL" "$W/induction" --case way_trim --yosys "$LIVEHD/tech/rtl" --induction
python3 -B "$R/way_lookup.py" "$RTL" "$W/way"
python3 -B "$R/credit_queue.py" "$RTL" "$W/credits" --tech "$LIVEHD/tech/rtl"
```

Use [the hierarchy checks](structural.md) for the integrated counts
and [the timing comparison](../ipc/README.md) for the program results.
