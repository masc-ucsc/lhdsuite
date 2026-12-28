# WideSystem structural checkpoints 69 and 70

The checkpoint 69 hardware revision is `93489cce`. The reference is the clean
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2` DefaultConfig RTL.
The final Pyrope runs use LiveHD `7044d77e6`. The reference graphs
were retained from the same RTL compiled with `d973b0974`.

[The comparison](structural.csv) counts occurrences below XSTile,
OpenLLC and WideSystem. OpenLLC supplies only the LLC rows. The
[selection](boundaries.txt) groups specialized names and retains
multiple instances under loop wrappers. The full paths and raw names
are in each generated instances.csv. A row marked review identifies a
candidate for a port or transaction comparison. Several rows can refer
to the same module. Of the 72 rows, 58 have an instantiated candidate.
Thirteen lack a separate peer. The RXRSP mapping has no distinct
instance after specialization. The default build checks the new paths
by instance count. This does not measure the fraction of logic translated.

| Area | Observed in WideSystem | Remaining comparison |
|---|---|---|
| Integer | Six ALU issue queues. Two register caches have 24 and 12 entries, 25 lookups each, and six and three writers. A nine-writer forwarding path serves the 25 read positions ahead of both caches and the register file. | Compare issue, speculative tag wakeup, canceled dependencies, bypass and writeback grants by cycle. Cache data is inserted at writeback and redirects clear cached tags conservatively. |
| LSU | A six-entry training queue feeds the 16-entry stride predictor. L1 hints share the stream queue. | Train from the first qualifying scalar completion per cycle only. Translated training, the full XS filter, SMS, Berti and contested replay remain open. |
| Vector | Signed and unsigned VV extrema now use the renamed LMUL parts and masked merge. | Compare independent split, store issue and partial exception merge with overlapping destinations. |
| L2 and LLC | Four L2 grant trackers feed the four SourceB probe arbiters. Four LLC read slices remain connected. | Match MSHR transactions, CHI channels, snoops, refill queues, grants and backpressure. The [credit queues](transactions.md) now arbitrate retry traffic. |
| MMU and CSR | Load misses share three walkers. Identical VPNs merge and a stalled PTE holds its owner. Fetch and ordered walks are separate. Execution trigger writes update the IFU. | The five walkers share a physical read port. Compare the L2 TLB miss queue, guest and last-level walks, debug entry and trap triggers. |
| Frontend | Main, prefetch, miss, data, tag and replacement paths each have one controller in the default core. | The queue has 32 entries. Compare paired predictions, translation faults and recovery on contested refills. |

## Overlapping transactions, December 27

The default structural check at [checkpoint 70](parallel.md) reproduced
the previous rows and selected memory matches. The multi-hart home
and its response slots are outside the single-hart WideSystem count.

## Checkpoint 69 comparisons

The WideSystem counts still describe the single-core configuration.
[CoherentSystem and the new checks](multihart.md) use a separate
two-hart simulation. The fourteen selected memory groups still match
dimensions and lanes. The full inventories differ. The source
inventory records static imports, including optional features
eliminated during specialization.

## Checkpoint 68 comparisons

See [transactions](transactions.md) for the new integrated paths and
formal scope. Fourteen selected memory groups matched dimensions and
lanes. The full memory inventories differ. All 208 block tests across
76 sim2 files passed, as did the 53 wide, 53 small and four disabled
wakeup boot tests. The [18 timing programs](../ipc/way-summary.csv)
passed their functional checks. Their timing still differs.

## Checkpoint 67 integrated paths

* **Instruction fetch.** The banked path requires two metadata banks,
  at least 64 sets, at least two data banks, 64-byte fetch blocks and
  a one-cycle SRAM read. Other configurations and direct preload tests
  retain the window implementation. Two adjacent 32-byte blocks share
  a page translation. Crossing a page requests a new translation.
  One FTQ hint can use spare metadata bandwidth. Reusing a demand way
  skips the tag read but always reads SRAM data. The two saved ways
  do not implement the full 32-entry XiangShan WayLookup queue.
* **Refills.** The address bridge associates each L2 line with a live
  miss source. It splits the returned line into configured beats.
  A store before the first beat retries the acquire. A store during
  the transfer drains the packet and suppresses installation. A
  [16-position regression](../bankedFetch.prp) overwrites the requested
  line and checks both fresh data and progress.
* **Wakeup.** Slot age is checked on announcement, selection and
  completion in the integer and FP paths. A revoked integer prediction
  restores its busy bit. The [wrap test](../specWake.prp) preserves
  the older lane and forwards two simultaneous results. The full
  XiangShan bypass and wakeup topology remains unverified.
* **Coherence.** Each slice saves the clients still waiting on each
  queued beat. Only a D-cache grant reserves a sink. A same-line probe
  waits until the acknowledgement, even if the MSHR has finished.
  [The overlap test](../grantAck.prp) also stalls the I-cache while
  the D-cache acknowledges. The model returns E one edge after the
  final accepted D beat. It assumes an always-ready E channel. The
  address-based L2 bridge and the LLC do not implement full CHI.

## Checkpoint 67 comparisons

[Eight LEC results](integration-lec.csv) cover individual dependencies.
Cancel, BusyTable and the default ICacheReplacer proved fully. Bounded
proofs reached four cycles for ICacheDataArray, ICacheMetaArray and
RequestBuffer_4, six for ICacheReplacer4 and ten for SourceB. These
proofs exclude the new integration logic.

The five I-cache comparisons below used seeds 42 and 67 and compared
32,764 cycles per module. The grant check drove both designs with
the same accepted tasks and E events. All valid bits and live set/tag
pairs agreed through 4,890 grants, 2,495 Gets and 4,890 returns.
Peak outstanding occupancy was two. This checks the allocation and
release policy only. Queue timing and E generation are outside that
comparison.

```sh
for unit in ICacheMainPipe ICachePrefetchPipe ICacheMissUnit ICacheDataArray ICacheMetaArray
do
  python3 -B sim2/reference/ifu_swap.py "$RTL" "$W/$unit" --block "$unit" \
    --livehd "$LIVEHD" --lhd "$LHD" --cycles 16384 --extra-seeds 67 -j 4
done
python3 -B sim2/reference/grant_status.py "$RTL" "$W/grants" --livehd "$LIVEHD" --lhd "$LHD"
```

All 204 tests in 75 top-level sim2 files passed with zero initialization,
unknowns set to zero and VCD disabled. The default and small boot
profiles passed 53 tests each. Four additional tests ran with speculative
wakeup disabled. The [timing report](../ipc/README.md) records the
retirement regression across the 18 kernels.

## Repeat the hierarchy and storage checks

Run from xs with RTL pointing to the stock build/rtl directory and LIVEHD
pointing to the compiler checkout. Use an empty directory for W.

```sh
export LHD="$LIVEHD/bazel-bin/lhd/lhd"
R=sim2/reference
W=$(mktemp -d)
python3 -B "$R/structural.py" "$W" --rtl "$RTL" --check-default > "$W/report.csv"
diff -u "$R/structural.csv" "$W/report.csv"
python3 -B "$R/top_memory.py" "$W" --reuse
```

Use `--reuse` to regenerate trees from graphs or `--trees` to inspect
saved trees. The optional default check rejects missing instances or
changed cache and stride specializations. Fourteen selected SRAM groups
agree on dimensions and lanes. The full memory diff remains unequal.
XSTile excludes OpenLLC, and WideSystem includes the backing store.
See the generated top-banks.csv and top-summary.csv for the two scopes.

## Checkpoint 66 differential checks

| Boundary | Requested BMC depth | Outcome | Verilator |
|---|---:|---|---|
| RegCacheAgeTimer and RegCacheAgeDetector, 12 entries | 6 | 600 s timeout | 20,000 cycles agree |
| Same pair, 24 entries | 6 | 600 s timeout | 20,000 cycles agree |
| StrideMetaArray | 10 | Solver work limit | 50,000 cycles agree, 3,701 L1 and 3,702 L2 requests |

The cache check compares victim selection. The stride check compares
ready, request valids and valid payloads. None of the three formal runs
established a bound or reported a counterexample. The stride run reported
unpaired state. The wrappers exclude training, writeback and downstream
arbitration. Regenerate the checks with the same environment.

```sh
python3 -B "$R/regcache_lec.py" "$RTL" "$W/rc" --lhd "$LHD"
python3 -B "$R/regcache_fuzz.py" "$W/rc" --lhd "$LHD"
echo '`define SYNTHESIS' > "$W/ref.sv"
cat "$RTL/StrideMetaArray.sv" "$R/stride_ref.sv" >> "$W/ref.sv"
timeout 600 "$LHD" lec --ref "$W/ref.sv" --ref-top Ref \
  --impl "$R/StridePair.prp" --impl-top StridePair.StridePair \
  --workdir "$W/proof" --result-json "$W/result.json" \
  --set formal.engine=bmc --set formal.bound=10 \
  --set formal.solver=cvc5 --set formal.effort=proof
"$LHD" compile mem/pyrope2/Stride.prp --top Stride.Stride \
  --workdir "$W/stride" --emit-dir "verilog:$W/v/"
verilator --binary --timing -j 5 -DSYNTHESIS -Wno-fatal -I"$LIVEHD/tech/rtl" \
  --top-module StrideCheck --Mdir "$W/obj" "$R/stride_check.sv" \
  "$RTL/StrideMetaArray.sv" "$W"/v/*.v
"$W/obj/VStrideCheck"
```

## Checkpoint 66 simulation

All 198 tests across 73 top-level sim2 Pyrope files passed with
`sim.init_zero=true`, `compile.unknown_zero=true` and VCD disabled.
The oooSmall and wide boot profiles passed 53 and 51 tests respectively.
The 18 timing binaries were byte-compared against the previous inputs
before reusing the saved stock execution and retirement traces. The
new Pyrope run reproduced the [previous summaries](../ipc/multireplay-summary.csv)
and [timestamp counts](../ipc/multireplay-prefix.csv) exactly. Among
1,018 checked instructions, 490 retirement and 385 execution timestamps
matched the reference. Some execution events lack a peer. These kernels
do not establish equivalent IPC.
