# XiangShan in Pyrope

This is a manual, partial port of [XiangShan kunminghu-v3](https://github.com/OpenXiangShan/XiangShan/tree/d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2/src/main/scala/xiangshan).
The source revision is `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`.
The older [XiangShan benchmarks](../xiangshan/) remain independent.

## Entry points

| Directory | Chisel reference | Pyrope coverage |
| --- | --- | --- |
| [common](common/pyrope2/) | `Parameters.scala`, tile fabric and speculative A buffer | Shared parameters, TileLink A payloads, per-slice arbitration, ordered commit and cancellation |
| [frontend](frontend/pyrope2/) | `frontend/ifu`, `frontend/ibuffer` | Parcel boundaries, compaction, predecode, prediction correction, PC triggers, compressed expansion, cached S2 to decode |
| [backend](backend/pyrope2/) | `backend/fu`, `backend/decode`, `backend/vector/Decoder`, rename and ROB logic | Integer ALU, branch comparison, vector type and length, snapshots, rename table, standard free list and ROB pointers |
| [cache](cache/pyrope2/) | L1 helpers and DCache speculative miss logic | Address indexing, memory commands, miss tracking, reservation, validation and A-channel issue |
| [mem](mem/pyrope2/) | `mem/mdp/WaitTable.scala` | Folded-PC wait predictor with configurable training and expiry |

Start with [XSConfig](common/pyrope2/XSConfig.prp). The `standard` profile uses eight-wide decode, rename and commit, a 160-entry ROB, a 48-entry instruction buffer, three load pipelines and 16 miss entries. `small` exercises narrower lanes, Sv39, and non-power-of-two queues. Use `params(...)` to vary the supported dimensions. Register class, mapping width, source count and initial mappings are parameters on the rename structures. Integer execution and compressed expansion target RV64.

### Integration boundaries

* [FetchDecode](frontend/pyrope2/FetchDecode.prp) accepts the aligned cached IFU S2 group. The caller supplies a contiguous run of valid instructions starting at `offset`, metadata for two fetch blocks, CSR trigger updates, and the next group's upper bound `prevInstrCount`. Retain the packet during backpressure. The checker reports the first prediction correction one cycle later. Compressed instructions use the [shared Rocket expander](../chipyard/pyrope2/RVCExpander.prp) with XiangShan-specific extensions. The buffer uses a logical circular queue and held decode lanes. It preserves the first buffered exception and disables direct bypass for vector configuration changes. Its storage does not reproduce the physical bank layout.
* [SpecMissPath](cache/pyrope2/SpecMissPath.prp) connects miss tracking, arbitration, speculative reservation and the A buffer for one downstream slice. The caller supplies ordinary miss allocation decisions, tag and error results from the load pipeline, and the ordinary A-channel stream. The speculative buffer uses the pair of source owner and miss ID to resolve an entry.
* The remaining units can be instantiated separately. There is no runnable core top yet. Major remaining work includes the BPU, FTQ and I-cache, uncached fetch, full decode, issue and execution, CSR and privilege logic, retirement, load/store queues, address translation, coherent caches and tile integration. Full debug support, tracing and performance instrumentation are outside this initial port.

## Verification

Run from the suite root with the pinned LiveHD revision.

```sh
bazel test --test_tag_filters= //xs:xs_test --test_output=errors
```

For a local LiveHD checkout add `--override_module=livehd=../livehd`. With an existing build, set `LHD` and `LHD_SIMRT` to absolute binary paths and run `xs/sim2/check.sh`. The script prints its log directory.

The test checks Pyrope style, compiles modules with default parameters and runs the [simulation cases](sim2/). They exercise recovery, stalls, queue wrap, exception priority, branch correction, vector configuration changes, allocation conflicts and cancellation. A deterministic 2,048-cycle stream checks instruction ordering, stalls and flushes at the standard eight-wide decode setting. The ALU test generates deterministic Python reference values. Compressed legality is checked across all 65,536 halfwords with FS enabled and disabled. Expansion bits are checked on selected instructions. Simulation initializes unknown data to zero. The checks do not establish cycle equivalence to the Chisel design.

## Attribution

Derived from XiangShan under [Mulan PSL v2](LICENSE). Upstream copyrights include the Institute of Computing Technology, Chinese Academy of Sciences, Peng Cheng Laboratory and Beijing Institute of Open Source Chip (BOSC). The shared Chipyard code is maintained separately in this repository.
