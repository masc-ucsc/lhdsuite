# Concurrent loads, routed homes and store permissions

Checkpoint 72 uses lhdsuite `2bfe8f18`, LiveHD `1e6c42876` and the
[stock revision](../../README.md) of XiangShan DefaultConfig. It extends
[checkpoint 71](fabric.md). The architectural comparisons run the
single-hart WideSystem. The multi-hart checks use a separate test system.

## Which cycles changed

The `groupForward` program initializes two lines, fences, selects LMUL8,
loads sixteen distinct 64-bit values, doubles them and stores the result.
The table counts cycles since the preceding retirement. The last row
measures the whole interval between first and last retirement.

| Interval | Stock | Checkpoint 71 | Checkpoint 72 |
|---|---:|---:|---:|
| Fence | 54 | 75 | 49 |
| Vector setup | 19 | 21 | 21 |
| LMUL8 load | 8 | 24 | 15 |
| Dependent add | 1 | 2 | 2 |
| Vector store | 2 | 5 | 5 |
| Whole program | 134 | 177 | 142 |

* A full-line store now carries AcquirePerm through the D-cache miss
  file. The outer path answers MakeUnique with a dataless completion.
  The store miss supplies the bytes on installation. A coalesced fetch
  still needs data. The second D refill moved from cycle 8362 to 8336.
  The [cold miss test](../llc.prp) checks whether RAM was accessed.
* The [vector pipeline](../../mem/pyrope2/VectorLoad.prp) retains
  separate check and return tickets. Eight 128-bit sectors returned at
  cycles 8376 through 8383. Setup retired at 8368 in both designs.
  The remaining load gap starts before the first sector returns.
* The [ROB](../../backend/pyrope2/IntRob.prp) can expose an adjacent
  unmasked unit-stride load. A stalled older miss lets a younger load
  borrow the ports. A clean result waits for its ROB slot, address,
  mask and size. Stores, releases and redirects invalidate saved work.
  A second miss can allocate a different line and retry. The
  [rename test](../vectorRename.prp) checks that a forecast for one
  physical destination can coincide with bypass of another.
  This is a two-owner path for aligned full sectors. Broader speculative
  scheduling of indexed, masked, translated and segmented groups is open.

## Two consecutive LMUL2 loads

The [dualGroup kernel](../../programs/ipc/dualGroup.S) loads four
64-bit elements from each of two different lines. A single vector add
uses both groups. The four signature words were 10, 12, 14 and 16 in
QEMU at VLEN 128 and 256 and in the paired stock and Pyrope runs at
VLEN 128. The stock run used Verilator with NEMU enabled and stopped
at cycle 8398, after the first breakpoint at 8397. A longer diagnostic
run continued into an unhandled trap at address zero and was discarded.

The 44 retired PCs, 71 integer observations across 17 stock groups and
six changed vector registers agreed. The full span was 134 stock cycles
and 138 Pyrope cycles. Both retired VSET at 8368. The subsequent
retirement gaps were 6, 3, 1 and 1 in stock and 10, 4, 2 and 2 in
Pyrope. This new program is separate from the seven-program series
and the 18 timing kernels below.

## Coherent cluster

[CoherentSystem](../../core/pyrope2/CoherentSystem.prp) defaults to two
homes. Each contains the configured L2 bank count. Consecutive physical
lines select bank first and then home. A DBID identifies a slot across
both dimensions. Each bank has an independent slave read pipeline with
the configured RAM latency. Dirty snoop data takes precedence over a
late slave result. A single dirty peer can also send the data directly
to the requester. The home waits for the snoop, slave and acknowledgement
before reusing the transaction.

The [network tests](../coherence.prp) check the two-home copyback race
with identical requester-local TxnIDs, poisoned data and backpressure.
Two owners sent four direct data beats while the receiving side or the
home leg stalled. The cluster program exercises a two-hart handoff.

The network models cached transactions with one protocol credit type
per requester and bank-local memory. The slave has a pipelined read
and a write port. Independent external SN links, arbitrary routing,
the full CHI opcode and ordering set and multi-peer direct data paths
remain open. The one-hart reference does not contain this external NoC.

## Checks and limits

All 237 tests in 78 block files passed. All 55 boot images passed at
default size, reduced size and VLEN 256. The six no-wakeup checks and
six banked fetch checks passed. For the same seven programs as the
[previous checkpoint](fabric.md), 1,177 PCs and 1,064 integer observations
at 284 stock group boundaries agreed. The 13 changed FP and 34 changed
vector registers also agreed at the breakpoints. Across the separate
18 timing kernels the 1,018-instruction sample retained 364 matching
execution times, 279 unpaired execution events and 390 matching
retirement times. The counter matched through the 128-instruction limit.

The 14 selected memory families match dimensions and lanes. The complete
memory comparison reports 523 XSTile and 1,575 WideSystem entries with
different groupings. See [structural counts](structural.csv) and
[source reachability](core-inventory.csv).

LiveHD reported full proofs for the store predicate and acquire opcode,
home class decode, response decode, capacity, conflict, dependency and
cancellation checks. The store check connects the two stock expressions
across the pipe register to compare the combinational decision. It does
not prove the queue. Twelve other LiveHD checks were bounded. Both
LiveHD and Yosys proved the reduced slave for 12 cycles with independent
boot writes, read IDs, writebacks and poison. The reference is a separate
two-row model observing one byte per line. Yosys also passed ten cycles
of the large credit queue and induction for reduced WayLookup control.

Both XSCore runs reached their 600-second limits without a proof or
counterexample. Those checks replace 24 children in the default and
minimal stock hierarchies. There is no direct cycle proof of WideSystem
against XSCore. Their boundaries and timing differ.

```sh
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/lec" --case acquire_perm
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/lec" --case slave --bound 12
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/sat" --case slave --bound 12 --yosys "$LIVEHD/tech/rtl"
ARCH=1 sim2/ipc/check.sh groupForward dualGroup
```
