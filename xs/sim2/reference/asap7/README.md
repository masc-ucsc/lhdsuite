# DefaultConfig ASAP7 structural comparison

[Block counts](blocks.csv) compare the elaborated XSTile and WideSystem,
including private L2. [Large subtrees](hotspots.csv) list occurrences
with at least 20,000 cells through six instance levels. All counts include
descendants. The six rows below partition each tile. Other CSV rows
overlap and must not be added to them. Delta means Pyrope minus stock.

| Scope | Stock cells | Pyrope cells | Stock flops | Pyrope flops |
|---|---:|---:|---:|---:|
| Fetch, including instruction buffer | 2,174,543 | 1,194,292 | 175,352 | 102,061 |
| Backend, execution and memory control | 17,867,433 | 2,200,239 | 1,234,902 | 38,273 |
| L1I | 178,601 | 88,845 | 17,907 | 3,837 |
| L1D | 934,085 | 216,208 | 92,212 | 5,887 |
| Private L2 | 1,906,706 | 659,510 | 210,482 | 42,942 |
| Remaining tile logic | 55,538 | 11,889 | 3,769 | 226 |
| **Tile** | **23,116,906** | **4,370,983** | **1,734,624** | **193,226** |

Cells include DFFs, latches (297 stock, zero Pyrope) and combinational
standard cells. Both counts exclude memory macros. The
[LiveHD inventory](../memories/README.md) accounts for 520 stock RAMs
(26,906,206 bits) and 700 Pyrope RAMs (23,456,176 bits). We verify the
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
   hardware. Its subtrees differ by 5,888,676 cells. Before optimization,
   the stock Rob module itself has 298,000 register bits, including 162,720
   with the `robEntryDebug` prefix, 84,000 with `debug` and 24,640 with
   `dt`. These are input RTL counts and cannot be subtracted from mapped
   flops. Pyrope puts 651,520 bits in 24 opaque ROB arrays. Similar storage
   differences apply to FTQ and store queues.
2. Compare issue, operand delivery and writeback by execution region.
   The three stock physical register files alone use 1,836,616 cells.
   Pyrope's integer datapath and scheduler omit parts of the stock region,
   and its vector unit lives under commit. Blank peers indicate no isolated
   counterpart. Compare the combined Execution row first.
3. Trace L2 miss handlers, protocol channels, prefetch and refill occupancy,
   then L1D misses and load replay. Private L2 differs by 1,247,196 cells
   despite similar total memory capacity. In the opposite direction, its
   four Pyrope directories together use 461,612 more cells. Each retains
   an 8,192-bit resettable validity vector beside metadata.
4. Check TAGE initialization and useful-counter clearing. All 128 RAMs
   match in the memory audit, yet Pyrope uses 54,108 extra flops. Its
   per-entry warm and seen vectors total 65,536 bits before optimization.
   Compare with the stock SRAM reset sweep and write-buffer bypass before
   replacing those vectors. IBuffer steering is the next large excess with
   no memory-boundary ambiguity.

## Changes measured here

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

Use the stock DefaultConfig at XiangShan `d42c05513be1`, LiveHD
`556a75495`, and Yosys 0.60+95 (`991e70489`) with slang and ABC.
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
