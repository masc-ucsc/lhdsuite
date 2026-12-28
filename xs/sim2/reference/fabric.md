# CHI transport, vector groups and architectural checks

Checkpoint 71 uses hardware `3c4e6549`, LiveHD `d295b9da6` and the
unmodified XiangShan `d42c05513` DefaultConfig RTL. Architectural
observations agree on the seven programs below. The two cores still
produce different cycle traces.

## Multi-hart system

[ChiNetwork](../../cache/pyrope2/ChiNetwork.prp) connects each hart to
a shared banked home. Every direction has separate request or snoop,
data and response channels. The physical port identifies the requester.
Each channel reserves receiver space during flight and returns credit
on consumption. A full home request queue can issue RetryAck. A protocol
credit reserves space until one rejected MSHR reissues its saved request.
Copyback data waits for home allocation and transfers in beats. A racing
snoop can take the data and leave only an eviction to send.

The [coherence tests](../coherence.prp) include eight transaction IDs
competing for two slots, six retries, simultaneous dirty releases with
different arrival times, poison propagation and independent channel
stalls. Two-way L2 replacement returned two dirty victims before any
other hart read them. In a separate test six lines in one four-way home
set forced dirty recalls. The two-hart program still passes.

This covers a cached subset of CHI. The one-hart reference has no
external routed network. The port has one logical home, one protocol
credit type and a host memory image. It lacks a multi-home router,
independent slave-node transactions, direct cache-to-cache forwarding
and a complete set of CHI opcodes and ordering classes. Membership and
pending release state still scale with the host image. No formal result
covers the whole coherent cluster.

## Vector forwarding

[VecRename](../../backend/pyrope2/VecRename.prp) tracks the physical
tags of up to eight load destinations. Each completing register may
forward to both operands, old VD and the mask. A consumer that also
needs a pending register waits. FP flags accumulate by instruction
across issue ports and parts. The [tests](../vectorRename.prp) exercise
a failed prediction on the low register, a signaling NaN only in the
high register and a segment load whose two fields feed one add.

The load unit samples the next full aligned sector of a bare
unit-stride load while the previous sector returns. The bypass stops
at a cache line, fault or conflict. Protected, masked, short and
fault-only-first accesses retain the ordered path for this optimization.
The core still tracks only one such load group at the head. Arithmetic
speculation is restricted to the operations accepted by VecRename.

## Whole-core observations

[ARCH=1](../ipc/README.md#comparing-architectural-state) compares
the same guest bytes, expanded PCs, breakpoint and signature, plus
integer results at each stock retirement group and changed FP/vector
registers at the breakpoint. Boot state and overwritten values within a
fused group limit observability. The reference uses Verilator and NEMU,
and the port uses LiveHD simulation.

| Program | Retired | Groups | Integer observations | FP | Vector | Stock cycles | Pyrope cycles |
|---|---:|---:|---:|---:|---:|---:|---:|
| counter | 261 | 129 | 387 | 0 | 0 | 177 | 174 |
| dependent | 325 | 51 | 153 | 0 | 0 | 271 | 282 |
| copy | 165 | 20 | 99 | 0 | 0 | 78 | 81 |
| v2v | 12 | 7 | 34 | 0 | 2 | 75 | 68 |
| fpissue | 353 | 52 | 303 | 13 | 0 | 309 | 280 |
| groupForward | 42 | 16 | 60 | 0 | 16 | 134 | 177 |
| vgroup | 19 | 9 | 28 | 0 | 16 | 81 | 85 |

Cycle spans are inclusive from first through last guest retirement.
The LMUL8 program's load at `0x8000009c` followed vector setup by
36 cycles before overlap and 24 cycles after it. Stock took eight.
The preceding fence at `0x80000094` still took 75 cycles in the port
and 54 in stock. These two gaps account for 37 of the remaining 43
cycles. The seven programs are a diagnostic sample. The separate
`vectorGroupLoad` boot image uses `vid.v`, which did not retire by cycle
10,000 in stock. It is excluded from the seven paired runs.

Across the 18 timing kernels, 364 execution and 390 retirement
timestamps agreed among 1,018 aligned instructions. There were 279
unpaired execution events. The prefix counts are unchanged.

All 55 boot programs passed at default size, reduced size and VLEN 256.
Six passed with speculative wakeup disabled. QEMU checked both new
images at VLEN 128 and 256. The 78 block test files now have 233 checks.
Fourteen selected RAM groups matched dimensions and lanes. The full
memory inventories differ. See [source reachability](core-inventory.csv)
and [structural counts](structural.csv).

## Formal checks

LiveHD proved request and response decoding, capacity, snoop conflict,
dependency and cancellation cuts. The link managers, response selector,
retry entry, data receiver, two-entry protocol-credit queue and SourceB
passed ten cycles. RequestBuffer_4 passed four. Reduced WayLookup
control passed Yosys induction.
The 78-entry protocol-credit queue reached the 600-second LiveHD
limit. Yosys SAT proved its outputs for ten cycles from reset.

The reduced three-credit channel passed 16 cycles with LiveHD and
Yosys. The reference uses the four stock CHI link controllers and an
independent shift queue with two cycles of flight. Only the external
queue and its wiring are modeled. The check varies data, offers and
backpressure. Run from xs with a fresh working directory.

```sh
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/livehd" --case channel --bound 16
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/yosys" --case channel --bound 16 --yosys "$LIVEHD/tech/rtl"
```

The default and minimal XSCore jobs each reached the 600-second wall
limit. They compare a stock hierarchy with one containing selected
Pyrope children. Neither produced a counterexample or proof. The
independent WideSystem has different top-level interfaces and visible
timing differences. No direct cycle-equivalence claim follows from
these checks.
