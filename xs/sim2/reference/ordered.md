# Dual vector load returns and OpenLLC transaction ordering

Checkpoint 73 follows [checkpoint 72](routed.md). The benchmark binaries
are byte-identical to the pinned DefaultConfig runs. The extended
eight-program comparison includes [dualGroup](../../programs/ipc/dualGroup.S).
Single-hart results here describe WideSystem. CoherentSystem is a
separate multi-hart test top.

## Where the cycles went

The first LMUL8 trace showed a usable base address for four cycles
while immediate VSET was pending. The ordered issue unit only recognized
the forwarding path for register-sourced VSET. It also held the load
through the entire VFEX wakeup interval. The LSU now uses the immediate
VL and VTYPE result as it crosses from the integer side. A preview still
needs a matching owner, physical address, size and byte mask at the head.

| groupForward | XiangShan cycle | Previous Pyrope | Current Pyrope |
|---|---:|---:|---:|
| Fence | 8349 | 8347 | 8347 |
| VSETIVLI | 8368 | 8368 | 8368 |
| VLE64 | 8376 | 8383 | 8376 |
| VADD | 8377 | 8385 | 8377 |
| VSE64 | 8379 | 8390 | 8379 |
| First to last retirement span | 134 | 142 | 131 |

The initial retirement is three cycles later on Pyrope. Equal final
timestamps therefore give different spans. The consecutive LMUL2 test
has spans of 134 cycles in stock and 133 in Pyrope. Its last five
retirements occur at 8368, 8374, 8377, 8378 and 8379 in stock and at
8368, 8373, 8378, 8379 and 8381 in Pyrope.

* The two vector load pipes can select disjoint data banks for two
  full 128-bit sectors. A bank retry, invalidation or failed load
  cancels speculative work. The extra return requires aligned,
  unmasked unit-stride access in one line, bare memory, VLEN 128,
  empty older store queues and two enabled vector pipes. Set
  `vecLoadPipelineWidth=1` for a single return. This implementation
  cannot issue two arbitrary addresses through independent TLB ports.
* The load wakeup carries both physical destinations. Each source,
  old destination and mask can select either returning register.
  The store collector can take completed parts while the older load
  still owns vstart. The ROB registers the successful S3 writeback
  before retirement, separately from forwarding.
* The [monitor](../ipc/vector_monitor.py) annotates a private copy of
  the design. The low 16 address bits identify sectors in these
  programs. Decode its output with the same script after simulation.

## Coherence

The [home](../../cache/pyrope2/ChiHome.prp) now looks up the bank's
self tags and data separately from the client directory. A shared hit
can skip the peer transfer. A missing line first requests peer data,
including clean data when RetToSrc is set. A final empty snoop
response issues an urgent ReadNoSnp. Replacements use SnpUnique.
MakeUnique uses SnpMakeInvalid. A dirty victim carries its address,
poison and data to the slave. An exclusive dirty transfer sends
PassDirty to the new owner.

The [network](../../cache/pyrope2/ChiNetwork.prp) retains retry
ownership until admission. CompDBIDResp now authorizes the copyback.
The home checks source, address and DBID before accepting data.
A WriteEvictOrEvict self hit needs a CompAck in place of the copy.
Ordinary WriteBackFull and Evict no longer wait for a redundant ack.
The [tests](../coherence.prp) cover stalled returns, wrong DBIDs,
client and self replacement, late retry credit and urgent reads.

The home implements the eleven cached request classes decoded by
OpenLLC. The external fabric is a model with fixed bank interleaving,
one credit type per requester, bank-local slave memory and direct
transfers from a single peer. Independent external slave links,
arbitrary routing, I/O ordering and a complete CHI network proof
remain outside this coverage.

## Verification and limits

Hardware revision `053c7f6b` was checked with LiveHD `74b794fd2`.
There are 243 passing checks in 78 block files, 55 boot checks in
each of the default, small and VLEN 256 configurations, six with
speculative wakeup disabled and six banked fetch checks. VLEN 256
also disables speculative scalar loads. Five of those programs hung
when load retirement moved one cycle after writeback. The load queue
was waiting for a barrier release from an idle operand port. The ROB
now releases the credit on the actual commit edge. The
[regression](../robCompression.prp) also checks a faulting load.

* [Architectural observations](../ipc/ordered-state.csv) agree on
  1,221 retired PCs, 1,135 integer observations across 301 stock
  commit groups, 13 changed floating-point registers and 40 changed
  vector registers. The final register images and retirement groups
  are sampled at different boundaries.
* [Program spans](../ipc/ordered-spans.csv) still show differences
  such as 309 versus 280 cycles for fpissue. Across the separate
  [18 timing kernels](../ipc/ordered-prefix.csv), 364 execution and
  392 retirement timestamps matched in 1,018 instructions. There were
  279 unpaired execution events. Counter and dependent matched all
  128 retirement timestamps. Only ten of the first 128 matched for
  copy, with the first difference at instruction six.
* [Selected memory families](structural.csv) still match the 14
  checked dimensions and lanes. The top memory comparison reports 523
  entries in XSTile and 1,575 in WideSystem, with different groupings.
  The multi-hart network lies outside that single-core comparison.

The two new formal cuts extract generated MainPipe_5 logic and feed
the S3 classes to the S4 expressions. The snoop cut checks opcode,
valid and RetToSrc after replacement selection. The flow cut checks
the slave read leg with the write leg disabled, self refill, CompAck
and completion state. Both are full combinational proofs. The
single-RN stock netlist supplies a single client-valid input for the
one-owner condition. Multi-RN arbitration and the sequential directory
are exercised in simulation.

Across the selected checks, LiveHD reported nine full and twelve
bounded proofs, including the separate two-row slave model at 12
cycles. Yosys passed the credit queue bound and reduced WayLookup
induction. There were no refutations. The previous mixed XSCore
hierarchy timeouts remain inconclusive. No direct full-core proof
exists, and the timing differences rule out a cycle-equivalence claim.

Run from `xs` with the stock RTL directory in `RTL`, the LiveHD
executable on PATH and an empty work directory in `W`.

```sh
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/lec" --case home_snoop
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/lec" --case home_flow
python3 -B sim2/ipc/prepare.py --arch "$W/trace" groupForward dualGroup
python3 -B sim2/ipc/vector_monitor.py "$W/trace/xs"
lhd sim "$W/trace/xs/sim2/ipc/Monitor.prp" --workdir "$W/build" \
  --set sim.init_zero=true --set compile.unknown_zero=true --set sim.vcd=false \
  --diag-fmt pretty >"$W/vector.log" 2>&1
python3 -B sim2/ipc/vector_monitor.py "$W/vector.log"
(cd sim2/ipc && ARCH=1 bash check.sh counter dependent copy v2v fpissue groupForward vgroup dualGroup)
```
