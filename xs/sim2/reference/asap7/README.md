# DefaultConfig ASAP7 structural comparison

## Recovery checkpoint

[Current WideSystem counts](recovery.csv) reuse the saved XSTile columns
from blocks.csv. Run with LIVEHD and LHD set as below.

```sh
python3 -B sweep.py "$work" default --jobs 16
python3 -B recovery.py "$work/default" > "$work/recovery.csv"
```

Tile totals include every instance. Detail rows overlap. CoupledL2 includes
the four probe queues in the parent hierarchy. FPRegion counts the scalar
FP backend. Translation counts both private paths. CommitUnit also contains
vector execution and data translation. Empty stock columns indicate no
isolated stock boundary here. The default port maps to 5,924,194 cells
including 215,214 flops, with 924 opaque arrays holding 23,801,333 bits.
The structural gaps include differences in array inference and incomplete
execution and control paths. These counts cannot establish IPC or area parity.

## Earlier mapping


[Block counts](blocks.csv) compare the elaborated XSTile and WideSystem,
including private L2. [Large subtrees](hotspots.csv) list occurrences
with at least 20,000 cells through six instance levels. All counts include
descendants. The six rows below partition each tile. Other CSV rows
overlap and must not be added to them. Delta means Pyrope minus stock.

| Scope | Stock cells | Pyrope cells | Stock flops | Pyrope flops |
|---|---:|---:|---:|---:|
| Fetch, including instruction buffer | 2,174,543 | 597,697 | 175,352 | 32,953 |
| Backend, execution and memory control | 17,867,433 | 2,163,661 | 1,234,902 | 42,376 |
| L1I | 178,601 | 88,789 | 17,907 | 3,837 |
| L1D | 934,085 | 216,222 | 92,212 | 5,887 |
| Private L2 | 1,906,706 | 654,736 | 210,482 | 42,942 |
| Remaining tile logic | 55,538 | 11,956 | 3,769 | 226 |
| **Tile** | **23,116,906** | **3,733,061** | **1,734,624** | **128,221** |

Cells include DFFs, latches (297 stock, zero Pyrope) and combinational
standard cells. Both counts exclude memory macros. The
[LiveHD inventory](../memories/README.md) accounts for 520 stock RAMs
(26,906,206 bits) and 702 Pyrope RAMs (23,463,344 bits). We verify the
multiset of depth and width at every owner path. This includes small
multiport arrays that may require replication or registers in silicon.
Combinational array views remain logic. Debug and performance hardware
present in the RTL remains in the totals.

These are diagnostic cell counts for a partial port. Neither source size
nor a smaller implementation demonstrates matching IPC, function or area.
Holding module interfaces fixed retains logic that flattening might remove.
The emulator build also exposes instrumentation that a production tile
might omit. The Pyrope host has 512 words.

## Where to investigate

1. Separate instrumentation and storage choices in the ROB before adding
   hardware. Its subtrees differ by 5,837,213 cells. Before optimization,
   the stock Rob module itself has 298,000 register bits, including 162,720
   with the `robEntryDebug` prefix, 84,000 with `debug` and 24,640 with
   `dt`. These are input RTL counts and cannot be subtracted from mapped
   flops. Pyrope uses 24 opaque arrays for 651,520 payload bits and one more
   for 11,520 ownership bits. Similar storage
   differences apply to FTQ and store queues.
2. Compare issue, operand delivery and writeback by execution region.
   The three stock physical register files alone use 1,836,616 cells.
   Pyrope's integer datapath and scheduler omit parts of the stock region,
   and its vector unit lives under commit. Blank peers indicate no isolated
   counterpart. Compare the combined Execution row first.
3. Trace L2 miss handlers, protocol channels, prefetch and refill occupancy,
   then L1D misses and load replay. Private L2 differs by 1,251,970 cells
   despite similar total memory capacity. In the opposite direction, its
   four Pyrope directories together use 457,284 more cells. Each retains
   an 8,192-bit resettable validity vector beside metadata.
4. Compare TAGE training buffers and response staging. Replacing the
   per-row warm and seen bits with a shared reset walk reduced the
   subtree from 70,894 flops to 5,370. Stock has 16,786. All 128 RAMs
   still match. The registered start matches the stock reset indication
   cycle by cycle. The training test covers 4,096 lookups.
5. Compare IBuffer bank steering and FTQ read arbitration. Decode now
   gets each predicted target from the live FTQ entry. Removing the
   duplicated targets from the 48 slots and eight output lanes saved
   3,584 flops. IBuffer now uses 6,503 vs 6,599 stock. Its cells fell
   from 361,352 to 224,919 vs 103,070 stock. Eight decode lanes can
   still read target metadata independently, a cost hidden by opaque
   memories. The 16,380-cycle IBuffer test checks the stock interface.

## Sizing experiments

[The sweep](sweep.csv) maps nine complete Pyrope elaborations. Only
`default` is paired with the pinned stock tile. All keep eight-wide
decode and retirement. These are structural experiments. They do not
measure IPC or validate the nondefault profiles against Chisel.

| Setting | shallow | default | deep |
|---|---:|---:|---:|
| ROB entries | 128 | 160 | 192 |
| Integer registers / banks | 192 / 2 | 224 / 4 | 256 / 8 |
| ALUs / branch units | 4 / 2 | 6 / 3 | 8 / 4 |
| Integer / branch queue entries | 16 / 14 | 20 / 18 | 24 / 20 |
| Vector length | 128 | 128 | 256 |
| DCache and per-slice L2 miss slots | 8 | 16 | 32 |
| TAGE entries per table | 2,048 | 4,096 | 8,192 |
| IBuffer slots / write banks | 40 / 2 | 48 / 4 | 64 / 8 |

* ROB cells span 262,181 to 370,150 with full compression. At 160
  entries, the separate `pairs` and `no_compression` runs cut the
  array capacity to 164,480 and 81,920 bits from 663,040. Compare the stock
  per-entry fields and instrumentation before interpreting these gaps.
* The integer region spans 393,947 to 701,356 cells. At fixed capacity
  `single` uses 504,675 cells vs 527,349 with four interleaved banks.
  The default now matches the four banks of 56 registers. The stock
  register file maps to logic. Each Pyrope bank now has 12 registered
  read addresses and nine writes, down from 28 and 13. The summary checks
  the port counts and address staging for every configuration. Even at
  VLEN 256 the vector unit reaches only 357,238 cells. There is no standalone FP
  issue region to resize.
* Eight to 32 miss slots move the DCache miss queue from 9,060 to
  35,933 cells, but L2 only moves from 634,202 to 702,210. The
  `halfsets` profile halves L1D and L2 sets. The `twice` profile
  doubles L1D ways and L2 sets. L2 then uses 1,114,164 cells, still
  below the 1,906,706 stock cells at normal capacity.
* TAGE doubles its RAM bits at each step but its flops only rise
  from 5,241 to 5,499. The `steering` run changes just IBuffer write
  banks from four to eight. Cells drop to 146,662 with identical
  storage. The stock configuration keeps four.

## Integer and ROB changes

The baseline is lhdsuite `ac4f1c7d`. The comparison holds the stock RTL
and opaque-memory mapping policy fixed. Counts include compiler changes.

| Scope | Previous cells | Current cells | Stock cells | Previous flops | Current flops | Stock flops |
|---|---:|---:|---:|---:|---:|---:|
| Integer region | 507,424 | 527,349 | 2,814,239 | 2,815 | 5,343 | 271,923 |
| ROB | 263,238 | 314,701 | 6,151,914 | 2,864 | 4,318 | 290,420 |

Arbitration now controls which instructions leave the issue queues. Link
writes still share ALUs. The stock register cache and full bypass network
remain to be matched. Eight ROB banks track the two halves of each entry.
Expanded instruction records still dominate the Pyrope ROB arrays. The
pointer test checks the wrappers separately. Selective recovery of younger
entries in the integrated pipeline remains open.

See the [retirement comparison](../../ipc/README.md) for the timing impact.

## Earlier queue and directory checkpoint

The baseline is lhdsuite `7df91b6f`, the updated design is `dc5c9b67`.
Both use the same flow. The load queues merge violations by entry before
decoding into the 1,280-bit poison vector. Directory validity uses the
set index within each way, with refill priority over invalidation.

| Pyrope scope | Before cells | After cells | Before and after flops |
|---|---:|---:|---:|
| LoadQueueRAR | 993,503 | 264,980 | 4,434 |
| LoadQueueRAW | 561,022 | 199,259 | 9,400 |
| Four L2 directories | 608,092 | 523,700 | 36,904 |

Tile cells fell from 5,546,016 to 4,370,983. Mapping order can cause small
changes outside the edited blocks. The RAM inventory is unchanged.
The native tests in `sim2/releaseOrder.prp` and `sim2/cacheSwap.prp`
exercise simultaneous violations and a same-way invalidation and refill.

## Reproduce

The Pyrope mapping checkpoint is lhdsuite `2e4e224c`, before the ALU,
queue-age and fetch startup changes. Use the stock DefaultConfig at XiangShan `d42c05513be1`, LiveHD
`7ce2b7eea`, and Yosys 0.60+95 (`991e70489`) with slang and ABC.
Run from `lhdsuite/xs` with the stock split RTL directory in `RTL`,
the LiveHD checkout in `LIVEHD` and `lhd` on PATH. Use scratch space
with several GB free. The ROB mapping dominates runtime.

```bash
work=$(mktemp -d)
python3 -B sim2/reference/top_memory.py "$work/audit" --rtl "$RTL"
lhd compile "$PWD/core/pyrope2/WideSystem.prp" --workdir "$work/build" --emit "$work/WideSystem.v"
python3 -B sim2/reference/asap7/synth.py "$work/map" --rtl "$RTL" \
  --wide "$work/WideSystem.v" --audit "$work/audit" --jobs 20
diff -u sim2/reference/asap7/blocks.csv "$work/map/results/blocks.csv"
```

The flow elaborates both tops with SYNTHESIS defined and inlines the
compiler's loop helpers so iteration indices remain constants. It maps
each distinct implementation once, then counts it at every occurrence.
Slang memory leaves stay opaque via `memory_collect` without memory
mapping. The report excludes the whole single-array leaf, including
internal read staging. LiveHD RAM instances and packed clocked arrays
get interface-only replacements. Logic outside these boundaries stays
visible. The mapper uses the suite's ASAP7 RVT fast-corner Liberty,
`dfflibmap` and `abc -fast`, without placement or a timing constraint.
Use `--report-only` with the same work and audit directories to rerun
the checks without synthesis.


To rerun the sizing experiments use a fresh directory. The summary
rechecks each mapped memory inventory against the same elaboration.

```bash
sweep=$(mktemp -d)
for config in default shallow deep single pairs steering halfsets twice no_compression; do
  python3 -B sim2/reference/asap7/sweep.py "$sweep" "$config" --livehd "$LIVEHD"
done
python3 -B sim2/reference/asap7/sweep.py "$sweep" summary > "$sweep/sweep.csv"
diff -u sim2/reference/asap7/sweep.csv "$sweep/sweep.csv"
```
