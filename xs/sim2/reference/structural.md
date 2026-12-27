# WideSystem structural checkpoint 66

The hardware revision is `b52fd509`. The reference is the clean
`d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2` DefaultConfig RTL.
The final Pyrope runs use LiveHD `590735d3d`. The reference graphs
were retained from the same RTL compiled with `d973b0974`.

[The comparison](structural.csv) counts occurrences below XSTile,
OpenLLC and WideSystem. OpenLLC supplies only the LLC rows. The
[selection](boundaries.txt) groups specialized names and retains
multiple instances under loop wrappers. The full paths and raw names
are in each generated instances.csv. A row marked review identifies a
candidate for a port or transaction comparison. Several rows can refer
to the same module. Seventeen rows lack a separate peer. Four more name
existing Pyrope modules absent from the integrated design. A missing
module can have logic inlined elsewhere.

| Area | Observed in WideSystem | Remaining comparison |
|---|---|---|
| Integer | Six ALU issue queues. Two register caches have 24 and 12 entries, 25 lookups each, and six and three writers. Hits avoid RF arbitration. | Compare issue, speculative tag wakeup, canceled dependencies, bypass and writeback grants by cycle. Cache data is inserted at writeback and redirects clear cached tags conservatively. |
| LSU | A six-entry training queue feeds the 16-entry stride predictor. L1 hints share the stream queue. | Train from the first qualifying scalar completion per cycle only. Translated training, the full XS filter, SMS, Berti and contested replay remain open. |
| Vector | Signed and unsigned VV extrema now use the renamed LMUL parts and masked merge. | Compare independent split, store issue and partial exception merge with overlapping destinations. |
| L2 and LLC | Four L2 slices and four LLC read slices. An unowned stride hint can warm an idle L2 slice without an I/D grant. | Match MSHR transactions, CHI channels, snoops, refill queues, grants and backpressure. The LLC path itself did not change. |
| MMU and CSR | Load misses share three walkers. Identical VPNs merge and a stalled PTE holds its owner. Fetch and ordered walks are separate. Execution trigger writes update the IFU. | The five walkers share a physical read port. Compare the L2 TLB miss queue, guest and last-level walks, debug entry and trap triggers. |
| Frontend | Fetch triggers feed the instruction buffer. The two-bank metadata controller addresses and routes the tag SRAMs for 64 or more sets. | The main, prefetch, miss and data-array standalone cuts still use different integrated logic. Smaller or differently banked configurations retain the generic directory. |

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

## Differential checks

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

## Simulation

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
