# Coherent harts, paired fetch and speculative consumers

Checkpoint 69 uses lhdsuite `93489cce`, LiveHD `7044d77e6` and the
stock XiangShan `d42c05513` DefaultConfig RTL. The translation is partial.

## Coherence

[CoherentSystem](../../core/pyrope2/CoherentSystem.prp) runs N copies of
WideSystem with distinct mhartid values, fetch enables and interrupts.
The default test uses two small cores. Host writes initialize all harts
and the shared backing store before execution. Each request node has
one outstanding acquisition and an independent snoop path. Each home
bank holds a transaction through the matching CompAck. ReadUnique
invalidates other clients. ReadNotSharedDirty can grant a sole copy
when there are no other clients. A downgrade can invalidate a private
tag while leaving the node's backing copy readable.

[The two-hart program](../cluster.prp) reads mhartid, stores 91 on
hart 0 and executes a fence. Hart 1 starts fetching later, skips the
store, then reads 91. This test controls the start time externally.
It does not check software synchronization between concurrent harts.

[The cache tests](../coherence.prp) cover a blocked dirty response,
three simultaneous readers and writers to the same address, and two
banks accepting copyback data. The last test stalls response beats
and sends a wrong key and a wrong DBID before the correct ones.
Under contention a cold ReadUnique could lose ownership to the next
writer before its own fill. The new owner defers same-line probes
until the store uses the grant or withdraws the request.

The home understands the eleven request classes accepted by the
generated MainPipe. Core request nodes currently originate the two
demand reads, using ReadUnique to acquire write permission. The
remaining classes are exposed at the home boundary. Copybacks enter
as whole lines. Stash uses the backing store, without a separate
replacement policy. The directory covers the configured host image.
There is no finite home victim capacity, multi-MSHR home bank or
full CHI flit and credit network between these harts. Timing and
behavior under those conditions remain open.

## Fetch and execution

* [PredictionQueue](../../frontend/pyrope2/PredictionQueue.prp) can
  advance the prefetch pointer by two when an eligible pair of FTQ
  entries is accepted. [BankedFetch](../../cache/pyrope2/BankedFetch.prp)
  checks tags, pointer generations, page and bank compatibility.
  A noncontiguous second packet is buffered with its own PC and FTQ
  pointer. A bank conflict leaves the second request for a later read.
  The IFU still consumes one packet at a time. Translated and
  cross-page fetches use separate lookups.
* A failed FP prediction cancels its dependents while an unrelated
  valid load on the same port still writes its actual destination.
  [The FP test](../fpIssue.prp) retries a fused addend and checks
  both the fused result and its dependent addition.
* The vector rename queue tracks a full-width load at its head.
  A matching cache check reserves a waiting VFEX consumer by physical
  source tag. The following cycle can bypass into VS2, VS1, old VD
  and mask inputs. Replay retains the consumer and blocks its
  destination. [The retry test](../vectorRename.prp) passes the real
  VectorLoad response to a dependent add and reads the result through
  a vector store. Speculative bypass is restricted to unmasked,
  unit-stride LMUL1 loads at VLEN 128 with full VL and matching EEW.
  Split loads, partial registers and other shapes stay ordered.

## Verification

All 218 tests across 78 sim2 files passed. So did 53 wide, 53 small
and four disabled-wakeup boot checks. The single-hart [timing
comparison](../ipc/README.md) still diverges. Fourteen selected
memory groups match dimensions and lanes. The full XSTile and
WideSystem inventories differ.

The [decoder comparison](transaction_lec.py) extracts the five
request-class equations from OpenLLC MainPipe_5.sv, constraining
refillTask to zero and treating peerRNs_hit as an input. LiveHD
proved structural identity. The dependency row, Cancel,
LoadUnitS3Cancel, BusyTableCancel and two FMA cancellation cuts
passed full LEC. RequestBuffer_4 passed four cycles and SourceB
passed ten. The reduced WayLookup control passed the separate
Yosys induction check. These checks leave system coherence,
paired fetch and end-to-end issue behavior to simulation.

From xs, set RTL to the stock generated RTL directory, LIVEHD to the
LiveHD checkout and W to a fresh work directory.

```sh
for name in cluster coherence fdip bankedFetch fpIssue vectorRename
do
  lhd sim "sim2/$name.prp" --workdir "$W/$name" --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true
done
for name in home_decode dependency
do
  python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/lec" --case "$name" --bound 10
done
python3 -B sim2/reference/transaction_lec.py "$RTL" "$W/ind" --case way_trim --yosys "$LIVEHD/tech/rtl" --induction
```

LiveHD `28d28ba95` preserves packed DUT array dimensions in LLVM
tests and nested records assigned to output lanes through inferred
locals. A reduced nested-record example also passed Verilator on
the emitted RTL for all eight selectors. LiveHD `7044d77e6` defers
input default validation when a transitive import is pending.
