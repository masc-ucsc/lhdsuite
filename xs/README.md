# XiangShan in Pyrope

This is a manual, partial port of [XiangShan kunminghu-v3](https://github.com/OpenXiangShan/XiangShan/tree/d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2/src/main/scala/xiangshan).
The source revision is `d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2`.
The older [XiangShan benchmarks](../xiangshan/) remain independent.

## Entry points

| Directory | Chisel reference | Pyrope coverage |
| --- | --- | --- |
| [core](core/pyrope2/) | `XSCore.scala` and the architectural interfaces | Single-issue RV64 execution, trap and retirement path, bare-metal test system |
| [common](common/pyrope2/) | `Parameters.scala`, tile fabric and speculative A buffer | Shared parameters, TileLink A payloads, per-slice arbitration, ordered commit and cancellation |
| [frontend](frontend/pyrope2/) | `frontend/ifu`, `frontend/ibuffer` | Parcel boundaries, compaction, predecode, prediction correction, PC triggers, compressed expansion, cached S2 to decode |
| [backend](backend/pyrope2/) | `backend/fu`, `backend/decode`, `backend/vector/Decoder`, rename and ROB logic | Scalar execution, iterative division, machine CSRs, integer vector execution, snapshots, rename table, standard free list and ROB pointers |
| [cache](cache/pyrope2/) | L1 helpers and DCache speculative miss logic | Address indexing, memory commands, miss tracking, reservation, validation and A-channel issue |
| [mem](mem/pyrope2/) | `mem/mdp/WaitTable.scala` | Scalar memory and atomic requests, folded-PC wait predictor with configurable training and expiry |

Start with [XSConfig](common/pyrope2/XSConfig.prp). The `standard` profile uses eight-wide decode, rename and commit, a 160-entry ROB, a 48-entry instruction buffer, three load pipelines and 16 miss entries. `small` exercises narrower lanes, Sv39, and non-power-of-two queues. Use `params(...)` to vary the supported dimensions. Register class, mapping width, source count and initial mappings are parameters on the rename structures. Integer execution and compressed expansion target RV64.

### Integration boundaries

* [FetchDecode](frontend/pyrope2/FetchDecode.prp) accepts the aligned cached IFU S2 group. The caller supplies a contiguous run of valid instructions starting at `offset`, metadata for two fetch blocks, CSR trigger updates, and the next group's upper bound `prevInstrCount`. Retain the packet during backpressure. The checker reports the first prediction correction one cycle later. Compressed instructions use the [shared Rocket expander](../chipyard/pyrope2/RVCExpander.prp) with XiangShan-specific extensions. The buffer uses a logical circular queue and held decode lanes. It preserves the first buffered exception and disables direct bypass for vector configuration changes. Its storage does not reproduce the physical bank layout.
* [SpecMissPath](cache/pyrope2/SpecMissPath.prp) connects miss tracking, arbitration, speculative reservation and the A buffer for one downstream slice. The caller supplies ordinary miss allocation decisions, tag and error results from the load pipeline, and the ordinary A-channel stream. The speculative buffer uses the pair of source owner and miss ID to resolve an entry.

### Running programs

[XSCore](core/pyrope2/XSCore.prp) captures a 32-bit instruction window at the current byte PC when both `fetch` and `fetchReady` are high. The data port uses byte addresses, log2 byte sizes and right-justified data. Hold off `memReady` to stall a request. A faulting transaction must have no memory side effect. A vector operation can transfer many elements before a single instruction retires.

[XSSystem](core/pyrope2/XSSystem.prp) supplies the instruction window, atomic operations, a reservation and a power-of-two SRAM of 512 doublewords by default. With `run=0`, load a little-endian program via `load`, `slot` and `word`. Assert `run` and drive `fetchEnable` and `dataEnable`. The [examples](programs/) start at `resetVector` (default 0x80000000), store a signature at byte offset 1024 and stop the test at a breakpoint. Set `mstatus.VS` before vector use.

* Select `hasA`, `hasC`, `hasM`, `hasDiv`, `hasVPU`, `vlen`, `elen` and `resetVector` with `XSConfig.params`. The disabled-extension profile checks that attempted operations trap. The vector tests use VLEN 128 and 256 and ELEN 64.
* Scalar execution includes RV64 integer, multiply/divide, compressed integer expansion, LR/SC, AMOs and machine-mode synchronous traps with direct entry and `mret`. Vector execution includes configuration, integer arithmetic with a shared scalar/vector divider, reductions, masks, permutations, unit-stride, strided and indexed memory operations, mask and whole-register transfers, segmented accesses, fault-only-first loads and restart at `vstart`. Masked and tail lanes remain undisturbed. The V bit in `misa` remains clear pending complete support.
* The running core issues one instruction at a time. The wider frontend, rename, ROB and speculative cache paths above are tested separately. Connecting them, adding prediction, issue queues, a full LSU and coherent cache hierarchy, virtual memory, interrupts, additional privilege levels, floating point and the remaining vector instructions are open work. The current system cannot boot an OS.

## Verification

Run from the suite root with the pinned LiveHD revision.

```sh
bazel test --test_tag_filters= //xs:xs_test --test_output=errors
```

For a local LiveHD checkout add `--override_module=livehd=../livehd`. With an existing build, set `LHD` and `LHD_SIMRT` to absolute binary paths and run `xs/sim2/check.sh`. The script prints its log directory.

The test checks Pyrope style, compiles modules with default parameters and runs the [simulation cases](sim2/). They exercise recovery, stalls, queue wrap, exception priority, branch correction, vector configuration changes, allocation conflicts and cancellation. A deterministic 2,048-cycle stream checks instruction ordering, stalls and flushes at the standard eight-wide decode setting. The ALU test generates deterministic Python reference values. Compressed legality is checked across all 65,536 halfwords with FS enabled and disabled. Expansion bits are checked on selected instructions. Simulation initializes unknown data to zero. The checks do not establish cycle equivalence to the Chisel design.

The test also runs the committed program images under independent instruction and data stalls. Regenerate them with `python3 xs/programs/assemble.py --write`. Omit `--write` to detect stale images. Add `--qemu` to compare user-mode signatures at both widths with qemu-riscv64. This optional step needs Clang, LLD and llvm-objcopy (tested with LLVM 19). The user-mode harness omits machine CSR setup and writes the same signature via a system call. Machine-mode programs use directed expectations.

[kernel.c](programs/kernel.c) is compiled with Clang at `-O3`. The LLVM 19 image processes 19 integers using whole-register loads and stores, vector multiply-accumulate and a scalar tail. Compiler versions may generate different bytes. The assembler links each optional C file to its assembly harness by stem.

For a separate check of the default profile using the exported RTL, run from `lhdsuite/xs` with Icarus Verilog, `lhd` on PATH and `LIVEHD` set to the LiveHD source directory.

```sh
work=$(mktemp -d)
lhd compile core/pyrope2/XSSystem.prp --workdir "$work/build" --emit "$work/XSSystem.v"
python3 sim2/rtl.py > "$work/Bench.sv"
iverilog -g2012 -I"$LIVEHD/tech/rtl" -s Bench -o "$work/dut" "$work/XSSystem.v" "$work/Bench.sv"
vvp "$work/dut"
```

## Attribution

Derived from XiangShan under [Mulan PSL v2](LICENSE). Upstream copyrights include the Institute of Computing Technology, Chinese Academy of Sciences, Peng Cheng Laboratory and Beijing Institute of Open Source Chip (BOSC). The shared Chipyard code is maintained separately in this repository.
