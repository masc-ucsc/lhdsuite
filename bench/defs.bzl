"""core_benches: one sh_test per (core, scenario), all wired to the from-source
lhd.

Every target gets the same runfiles contract (see bench/common.sh): LHD points
at @livehd//lhd:lhd, CORE_* at the design sources and module names, MODE
selects the scenario inside a shared script family (e.g. synth.sh runs cold vs
incremental). Targets are named `<core>_<scenario>`, so a single core runs
with `bazel test //bench:<core>` and a single scenario with
`bazel test //bench:<core>_<scenario>`.

Adding a full core = one CORES entry + a package exposing the same filegroup
names as //dino. A `synth_only` core needs only verilog, verilog_filelist,
pyrope, and pyrope_top; when it also has a Pyrope sim testbench it emits the
incremental simulation-compile and LEC scenarios as well as synthesis.
"""

load("@rules_shell//shell:sh_test.bzl", "sh_test")

# Per-core knobs:
#   top       whole-design top. It is present in both languages unless the
#             core sets pyrope_only; compile, synthesis, and simulation use it.
#   pyrope_only  the whole `top` exists only in the checked-in Pyrope tree.
#             Such a core has no compile_verilog, sim_verilog, or cross-language
#             lec scenarios; those targets are omitted rather than redirected
#             to a smaller, unrelated Verilog cone.
#   pyrope2   True = <core>/pyrope2 is a maintained (hand-cleaned) tree with the
#             same top; the core's BUILD must carry `pyrope2` + `pyrope2_top`
#             filegroups. Adds `<core>_compile_pyrope2` and (when the core has a
#             sim_tb) `<core>_sim_pyrope2`: MODE=pyrope2 is MODE=pyrope over
#             that tree, held to the SAME gates and cycle counts.
#   pyrope2_lec_map  the core BUILD's filegroup holding a Verilog=pyrope2 state
#             correspondence (formal.lec.match spelling). Adds
#             `<core>_lec_pyrope2` (bench/lec.sh MODE=pyrope2).
#   unit      module carrying the verify sidecar and the bug1/comment1
#             variants; must be inside the top's cone.
#   incremental_edit_unit  synth-only override for the semantic incremental
#             edit. Empty means `top`; use a small, definitely-instantiated
#             stateful leaf when mutating the generated top would make the
#             cache-disabled H5 reference pathologically expensive.
#   incremental_variant  checked-in tests/<name>/ overlay used only by the
#             synth incremental semantic-edit pass. Empty means bug1; use a
#             localized real edit when bug1 deliberately changes every shared
#             occurrence and therefore cannot retain an untouched ABC region.
#   generated_variants  make comment1/bug1 directly on `unit` rather than
#             overlaying tests/<name>. `variant_bug_find` and
#             `variant_bug_replace` are the exact one-line replacement. This
#             keeps a generated whole-core tree from needing a second checked-in
#             copy of a large unit merely to carry one benchmark mutation.
#   verify_bound  `formal.bound` for the COMBINATIONAL sidecar scenarios
#             (verify, verify_bug, verify_incremental). Default 2. Raise it for
#             a core whose reset is longer than the default window: picorv32
#             holds reset 22 cycles, so at bound=2 the only checked cycles are
#             22-23 — before the CPU has issued its first fetch, which makes
#             `verify` weak and leaves `verify_bug` unable to refute a real bug
#             at all (measured: the same bug1 PROVES at bound 2 and REFUTES at
#             8). It is a property of the DESIGN's reset, not a knob for making
#             a target green.
#   verify_sets  extra `--set k=v` flags for this core's `lhd formal verify`
#             invocations, space separated, each already spelled `--set k=v`.
#             The counterpart of sim_sets. picorv32 needs a larger
#             `formal.work_budget` because one of its four properties does not
#             discharge inside the default budget at the deeper bound.
#   seq_unit  module carrying a SEQUENTIAL verify sidecar
#             (<core>/verif/<seq_unit>.verify.prp), i.e. one whose properties
#             relate a cycle to the next with `past`/`stable`/`rose`/... The
#             `unit` sidecars are pure arithmetic and cannot exercise that at
#             all. "" = the core has none and no `<core>_verify_temporal` is
#             generated.
#   history   True = <core>/tests/history/history.jsonl.gz is a checked-in series of
#             the core's flattened versions along its real commit history, and
#             the core's BUILD carries a `history` filegroup with that one file.
#             Adds `<core>_verify_history`: the core's own assertions on every
#             version from scratch, with the cone-hash cache, and with Layered
#             Proof Reuse (formal.reuse=all), which must agree on every verdict.
#             `history_top` is the flattened files' top and `history_sets` their
#             `--set k=v` check settings. Absent = no such target.
#   v_flags   extra slang options for this core's Verilog, appended after the
#             `--` of `lhd compile verilog` (on top of the shared
#             -F filelist.f -DSYNTHESIS).
#   color_algs  which `pass color` algorithms are meaningful for this core.
#             `flat` fuses the whole hierarchy into ONE abc region, so it does
#             not scale past a certain design size; a core that omits it also
#             loses its `synth_lec_flat` target.
#   color_max_ge  optional synth-color region cap. Use it when the default
#             would fuse the whole core into one region, make a localized
#             semantic edit incapable of demonstrating mixed cache hit/miss,
#             or leave one color outside the suite's per-color time envelope.
#   color_max_gate  optional `color.synth.max_gate` (predicted generic-AIG size
#             per color; the soft bound the default coarse synth partition
#             cuts at). Same purposes as color_max_ge; needed where max_ge
#             cannot split the partition (picorv32).
#   synth_partition  optional `synth.partition` (coarse|fine|mapper). The default
#             coarse partition maps picorv32_top as ONE ABC region whatever
#             color.synth.max_* says, so `fine` is what gives its incremental
#             scenarios independent regions.
#   sim_tb    asserted, timed sim benchmark. sim_cycles is its explicit cycle
#             count. sim_top_tb / sim_prog_tb are additional whole-top
#             correctness drivers ("" = none). sim_top_cycles /
#             sim_prog_cycles make their otherwise in-source test defaults
#             explicit in the bench log and report ("" when the corresponding
#             driver is absent).
#   sim_tb_unit / sim_top_tb_unit / sim_prog_tb_unit
#             the module each of those three drivers DRIVES, i.e. the name it
#             spells in its `import("lg:NAME")`. bench/sim.sh supplies that
#             module ahead of the testbench: the unit's own source under
#             MODE=pyrope, an `lg:` library rooted at it under MODE=verilog.
#             It must be a per-driver name rather than just `top`, because
#             `lhd sim` cgen's EVERY graph in the library it is handed — point
#             it at the whole-core library and it refuses over modules the
#             testbench never instantiates (minion's tensor RF benchmark dies
#             on `vpu_ctrl` and `intpipe_csr_file`). Drivers sharing a unit
#             share the one compile. "" where the driver is "".
#   sim_tb_v  MODE=verilog override for sim_tb (optional; "" or absent = drive
#             both modes with the one sim_tb). Needed when the two sides
#             declare a port differently and a driver written for one shape
#             names no field of the other. The former dino StageReg
#             microbenchmark needed this; no current core does.
#   sim_top_assert  whether this core's additional drivers (sim_top_tb and
#             sim_prog_tb) are a GATE rather than a metric. They are always
#             reported as METRIC sim_cpu_top_ok / sim_cpu_prog_ok; with this
#             set, a driver that scores 0 also FAILS the target. Set it once a
#             core's drivers pass in BOTH modes — leaving it off on a core whose
#             top still hits an lhd gap keeps the metric visible without
#             painting the target red. "" = metric only.
#   sim_expect  fixed string the asserted sim's output must contain besides
#             sim_marker — the testbench's known-good data
#             readback. Guards against a sim that runs but computes wrong
#             values (a silently-miscompiled schedule prints data=0 and
#             would otherwise go green). "" = marker gate only.
#   sim_sets  extra `--set k=v` flags for THIS core's `lhd sim` invocations
#             (both the timed benchmark and the correctness drivers), space
#             separated, each already spelled `--set k=v`. "" = none. This includes a driver's required settings,
#             such as xs_rob's compile.unknown_zero=true.
#             Minion needs no override: its architectural state is initialized by
#             its boot ROM and its control bookkeeping resets in hardware, so
#             it runs correctly with randomized startup.
#   lec_trust  comma-separated module-def names the LEC scenarios ASSUME
#             equivalent WITHOUT proving them (`--set formal.lec.trust=…`) —
#             the escape hatch for defs holding a latch or negedge flop the LEC
#             encoder cannot normalize across a module boundary yet ("def `X`
#             holds N latch cell(s) … not supported yet"). A latch in the
#             design's OWN body encodes fine; it is the hierarchy that refuses.
#             The driver skips proving each listed def and
#             black-boxes its instances, so the latch-free majority is still
#             proven bottom-up instead of the whole design refusing. An
#             undecided top is REFUTED-<why> (exit 7), a hard fail (a trust
#             list must not turn a non-answer green). Every
#             trusted def is disclosed
#             ("PROVEN under N trusted def(s)"); include each parameterized
#             `_pN` twin, since a variant is a distinct def. "" = trust
#             nothing (the encoder proves or refuses every def). See the
#             fixme issue 1 roadmap; shrink to "" once latch encoding lands.
#   verilator_tb  C++ testbench under <core>/sim/ that mirrors sim_tb for the
#             Verilator comparison target ("" or absent = this core has no
#             verilator scenario, and no `<core>_sim_verilator` is generated).
#             It is held to the SAME sim_marker / sim_expect gates as `lhd
#             sim`, so it doubles as a cross-simulator oracle: two independent
#             simulators disagreeing about the design fails a target.
#   verilator_flags  extra verilator options for this core, the counterpart of
#             v_flags on the slang side (they are NOT interchangeable —
#             v_flags are slang spellings).
#   verilator_cycles  cycle count for the LONG verilator throughput run.
#             sim_cycles is also run, so the matched-count columns line up with
#             the lhd targets, but at verilator speeds it is over in single-
#             digit milliseconds — mostly process startup — so the cycles/s
#             number comes from this longer run instead.
CORES = {
    "dino": {
        "pkg": "//dino",
        "pyrope2": True,
        "top": "PipelinedDualIssueCPU",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "ALU",
        # The pipeline stage register: load / hold / flush / reset are all
        # "one cycle after", so its whole contract is a `past` property.
        "seq_unit": "StageReg",
        "v_flags": "",
        "color_algs": ["synth"],
        # Time the real program on the whole CPU. This checks architectural
        # state through the program's stores, unlike the old StageReg
        # microbench. The program's two stores land at cycle 521 and it then
        # spins, so every cycle past that is pure throughput and the gates hold
        # at any count.
        #
        # The count has been re-tuned as the simulator improved, always for the
        # same reason:
        # it must keep the measured interval above this box's noise floor (see
        # best_run in common.sh). 2k was 0.22 s. 20k was ~2.2 s — until
        # livehd's sim cgen stopped calling Slop::get_mask_op for constant bit
        # slices (439 call sites -> 3) and dino went from ~9k to ~383k
        # cycles/s, which put 20k back down to 52 ms, i.e. mostly process
        # startup. 4M was ~0.45 s by 2026-11-03; 16M is ~1.85 s of `lhd sim`
        # and ~2.1 s of Verilator.
        # Re-check this number after any large sim speedup — a benchmark that
        # has outrun its own cycle count reports startup, not the simulator.
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_tb": "dino_prog_tb.prp",
        "sim_cycles": 16000000,
        "sim_tb_unit": "PipelinedDualIssueCPU",
        "sim_tb_v": "",
        "sim_marker": "dino program:",
        # The architectural readback plus the per-cycle bus checksum both
        # drivers fold (dino_prog_tb.prp / dino_prog_tb_verilator.cpp).
        "sim_expect": "x2=100 -x3=102, done at cycle 521, IPC=641 milli-instr/cycle sum=2439160879491747994",
        "sim_top_tb": "dino_tb.prp",
        "sim_top_tb_unit": "PipelinedDualIssueCPU",
        "sim_top_cycles": 1000,
        # The program driver above is already asserted and timed, so do not run
        # it a second time as an auxiliary correctness driver.
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        # Both whole-CPU drivers are GATES, in both modes: the timed program
        # driver asserts in-source, while dino_tb scores 1 on the checked-in
        # Pyrope tree and on the re-emitted Verilog one (which needed the sim
        # cgen to stop spelling a child instance's tuple port
        # `io_data_instruction` in the parent and `io_data.instruction` in the
        # child). dino_tb asserts that the PC advanced past reset;
        # dino_prog_tb asserts that the program stored both counters and that
        # x2/x3 hold the architected values.
        "sim_top_assert": True,
        # dino is latch-free — the encoder proves every def, no trust needed.
        "lec_trust": "",
        # The Verilator comparison. dino/sim/dino_prog_tb_verilator.cpp is a
        # line-by-line twin of dino_prog_tb.prp (same ROM, same poke/peek
        # order), and all three simulators print the same
        # `x2=100 -x3=102, done at cycle 521, IPC=641`.
        # Equal to sim_cycles: 16M is ~2.1 s of Verilator (~7.7M cycles/s),
        # well past process startup, so one matched leg measures both.
        "verilator_tb": "dino_prog_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 16000000,
    },
    "cva6": {
        "synth_memory_mb": 196608,
        "pkg": "//cva6",
        # The benchmark is the generated WHOLE CVA6 core. cva6/verilog/ still
        # carries only the tag_cmp cone, so redirecting Verilog/LEC legs there
        # would benchmark a different, trivial design. Omit those legs until a
        # whole-core Verilog tree can be staged.
        "top": "cva6",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # The local Verilog collateral is only the parameter-pinned tag_cmp
        # cone. The generator verification must name that real Verilog top;
        # synthesis/simulation continue to use the whole generated Pyrope core.
        "genprp_top": "tag_cmp_wrap",
        "pyrope_only": True,
        # Formal uses the core's real integer ALU. It is in cva6's cone and its
        # ADD/SUB contract is materially broader than the old all-miss tag_cmp
        # smoke. The full top currently reaches a word-level cycle in the FPU
        # that the formal encoder refuses, so verify stays at this meaningful
        # architectural leaf while synth/sim exercise the complete hierarchy.
        "unit": "alu",
        "generated_variants": True,
        "variant_bug_find": "  const adder_result__w1 = (((operand_a_bitmanip#[0..<0x40] << 1) | 1) + operand_b_neg__w1)#[1..<0x41]",
        "variant_bug_replace": "  const adder_result__w1 = operand_a__w1 - operand_b__w1",
        # No separate temporal sidecar yet.
        "seq_unit": "",
        # CVA6 packages reference identifiers across files, so one compilation
        # unit; the filelist carries the elaboration order.
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        # The default window left a 16.9k-GE multiplier in one ABC color; that
        # color alone took 25 minutes and violated the suite's 15-minute
        # per-color bound. Keep CVA6's regions small enough for bounded,
        # observable progress, as is already done for XS Backend below.
        "color_max_ge": 8000,
        # A real RISC-V program on the full core over its AXI interface. Keep
        # the architectural readback gate live. The regenerated core agrees
        # with external full RTL in LHD and Verilator (see cva6/README).
        "sim_tb": "cva6_prog_tb.prp",
        "sim_tb_unit": "cva6",
        "sim_cycles": 50000,
        "sim_marker": "cva6 program:",
        "sim_expect": "x2=100 -x3=100 marker=1445",
        "sim_top_tb": "",
        # The program is already the asserted/timed driver; do not run it a
        # second time as auxiliary correctness collateral.
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "lec_trust": "",
        "verilator_tb": "",
    },
    "picorv32": {
        "pkg": "//picorv32",
        "pyrope2": True,
        # picorv32_top is the parameter-pinning wrapper; picorv32 is the CPU.
        # Both languages are the SAME design here (unlike cva6), so every
        # cross-language scenario is real.
        "top": "picorv32_top",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # The CPU itself carries the sidecar and the variants. It is the only
        # module in the top's cone besides the wrapper.
        "unit": "picorv32",
        # picorv32's own formal spec is half sequential (upstream registers the
        # look-ahead bus and asserts the next cycle's real bus against it), so
        # one sidecar serves both the combinational and the temporal scenario
        # rather than inventing a second unit for the sake of the knob.
        "seq_unit": "picorv32",
        # picorv32 holds reset for 22 cycles, so the default bound=2 window
        # (cycles 22-23) sits before the CPU's first fetch: `verify` would be
        # near-vacuous and `verify_bug` could not refute at all. Measured: bug1
        # PROVES at bound 2 and REFUTES at 8. The larger formal.work_budget is what
        # la_only_when_settled needs to discharge at that depth.
        "verify_bound": 8,
        "verify_sets": "--set formal.work_budget=600",
        # The generated variants mutate pyrope/picorv32.prp in place: a second
        # checked-in copy of a 1352-line whole CPU would have to be regenerated
        # in lockstep with the tree for one changed line.
        "generated_variants": True,
        # An instruction fetch drives a write strobe — the CPU writes to memory
        # while fetching. Refutes picorv32's own ifetch_is_read_only property
        # (and the look-ahead read contract, which also requires wstrb == 0).
        "variant_bug_find": "          mem_wstrb = 0",
        "variant_bug_replace": "          mem_wstrb = 1",
        # picorv32.v uses a function-like `assert macro that expands to a call
        # to an undefined `empty_statement` outside FORMAL. Defining it away is
        # a PREPROCESSOR fact about the vendored source, not an lhd knob added
        # to make a bench pass: with -DFORMAL slang instead refuses over
        # $initstate, and upstream's own synthesis flows define it away too.
        "v_flags": "-Dassert(assert_expr)=",
        "color_algs": ["synth"],
        # Since livehd's soft color bound (99057b7e5/aca84561f, 2026-11) the
        # default cut leaves picorv32_top as ONE 8131-GE ABC region plus a
        # 20-GE one, so the bug1 edit changes every mapped region and the
        # incremental gate ("real edit keeps a hit") has nothing to show.
        # `color.synth.max_ge` does not split it (the partition also holds the
        # unmapped register file); `max_gate` does: 2000 -> ~30 regions.
        "color_max_gate": 2000,
        "synth_partition": "fine",
        # A real RISC-V program with the testbench acting as the CPU's memory,
        # checked architecturally through the program's own store (`stored=30`).
        # Both sim targets were red for a long time (the missing write strobe,
        # then two livehd defects on the Pyrope side: a doubly specialized
        # default-parameter `picorv32` unit, and three always-open latches the
        # sim color planner could not lower). Green since 2026-09-19; keep the
        # architectural gate live.
        # The program spins after its store and the run continues: every cycle
        # folds the bus transaction into a checksum on both sides (only what the
        # protocol defines, since picorv32's bus registers have no reset).
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_tb": "picorv32_prog_tb.prp",
        "sim_cycles": 6000000,
        "sim_tb_unit": "picorv32_top",
        "sim_marker": "picorv32 prog:",
        "sim_expect": "stored=30 at cycle 124 of 6000000 sum=3034750043386134156",
        "sim_top_tb": "",
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "lec_trust": "",
        # Same ROM and one-cycle memory response as the Pyrope testbench.
        "verilator_tb": "picorv32_prog_tb_verilator.cpp",
        "verilator_flags": "-Dassert(assert_expr)=",
        "verilator_cycles": 6000000,
    },
    "bitcoin": {
        # LogikBench's SHA256d proof-of-work miner (bitcoin/README.md) under
        # the NENGINES-pinning bitcoin_top wrapper (4 lanes, i.e. 4 secworks
        # sha256_core instances). Both languages are the SAME design, so every
        # cross-language scenario is real.
        "pkg": "//bitcoin",
        # bitcoin/pyrope/ is the hand-cleaned, loop-based translation, one
        # file per Verilog module. bitcoin/pyrope2/ is the Pyrope target
        # proper: the same top, reworked to be efficient (bitcoin/README.md).
        "pyrope2": True,
        "top": "bitcoin_top",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # One mining lane. NOT bitcoin_compare: a compare bug reaches the top
        # only when the first double hash completes (~200 cycles), far past
        # the from-reset LEC window, so lec_bug could never catch it (measured:
        # TESTED-sampled). The lane's `busy` is visible within a few cycles.
        "unit": "bitcoin_engine",
        # The core's accept handshake (`past` claims, reachable the first cycle
        # after reset; both prove inductively).
        "seq_unit": "sha256_core",
        # Reset holds 17 cycles and a lane needs 3 (start -> RUN -> WAIT)
        # before bug1 is observable: measured, bug1 PROVES at bound 2 and
        # REFUTES at 3; 4 leaves one cycle of margin (<1 s either way).
        "verify_bound": 4,
        # One changed line, no checked-in tests/ copy needed: `busy` drops in
        # ST_WAIT. Refutes busy_until_found and start_goes_busy, and LEC sees it
        # on bitcoin_top's `busy` (REFUTED-cex).
        "generated_variants": True,
        "variant_bug_find": "  busy         = state == State.Run or state == State.Wait",
        "variant_bug_replace": "  busy         = state == State.Run",
        "v_flags": "",
        "color_algs": ["synth"],
        # Work item 0 is the real genesis block (golden nonce 0x1dac2b7c ==
        # 497822588), then a stream of rolled-ntime headers against an easy
        # target; every cycle folds found/busy/golden_nonce into the checksum.
        # The Verilator twin also recomputes every golden nonce with a software
        # SHA256d. 4M cycles (2026-11-07, this box): lhd sim on pyrope/ 2.5 s,
        # 4349 work items. The sum is identical from lhd sim on pyrope/, lhd sim
        # on the Verilog and Verilator. Do NOT re-pin from one side's output.
        "sim_tb": "bitcoin_mine_tb.prp",
        "sim_cycles": 1000000,
        "sim_tb_unit": "bitcoin_top",
        "sim_marker": "bitcoin mine:",
        "sim_expect": "genesis=497822588 at cycle 412 jobs=3079 longest=1640 nonces=8409215600443998670 of 1000000 sum=1369807120553657179",
        "sim_top_tb": "",
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "lec_trust": "",
        "verilator_tb": "bitcoin_mine_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 1000000,
    },
    "ibex": {
        "pkg": "//ibex",
        # No maintained pyrope2 tree yet.
        "pyrope2": False,
        # ibex_suite_top pins ibex_top's parameters and ties off everything but
        # the instruction and data buses. Both languages are the same design.
        "top": "ibex_suite_top",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # The load-store unit carries Ibex's own IbexDataAddrUnaligned assert.
        "unit": "ibex_load_store_unit",
        # No sequential sidecar: Ibex's sequential bus lemmas (LSUHold in
        # dv/formal/thm/mem.proof) are whole-core facts. See the sidecar header.
        "seq_unit": "",
        # The vendored LSU is one 850-line module; mutate the generated unit in
        # place rather than check in a second copy of it.
        "generated_variants": True,
        # The data address leaves the LSU unaligned. Refutes IbexDataAddrUnaligned.
        "variant_bug_find": "  data_addr_o = data_addr_w_aligned__w1",
        "variant_bug_replace": "  data_addr_o = data_addr__w1#[0..<32]",
        # 153 versions, 2022-01..2026-09 (ibex/tests/history/README.md). ibex_env is
        # ibex_core plus Ibex's own bus assumptions; bound 10 reaches the 4-7
        # cycle counterexamples JasperGold finds on this chain.
        "history": True,
        "history_top": "ibex_env",
        "history_sets": "--set formal.bound=10 --set formal.engine=bmc --set formal.assume_check=false " +
                        "--set formal.abc_mem=true --set formal.abc_conflicts=3000",
        "v_flags": "",
        "color_algs": ["synth"],
        # The picorv32 program (10 x `acc += 3`, stored to 0x100) with the
        # testbench as Ibex's instruction and data memory.
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_tb": "ibex_prog_tb.prp",
        "sim_cycles": 5000000,
        "sim_tb_unit": "ibex_suite_top",
        "sim_marker": "ibex prog:",
        "sim_expect": "stored=30 at cycle 88 of 5000000 sum=2883546350395500131",
        "sim_top_tb": "",
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "lec_trust": "",
        # ibex_prog_tb_verilator.cpp: the Verilator twin of ibex_prog_tb.prp (same
        # stimulus, checks and per-cycle checksum), so `sim_expect` is a
        # cross-simulator oracle here too.
        "verilator_tb": "ibex_prog_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 5000000,
    },
    "minion": {
        "pkg": "//minion",
        # minion/pyrope2 is the hand-cleaned tree (same top). It retires the same
        # instruction stream as minion/pyrope (retired=41321 last_pc=1032 at 100k
        # cycles, 2026-11-28) and its TXFMA lane clock follows the FMA's tokens.
        "pyrope2": True,
        "top": "minion_top",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "txfma_adder",
        # No sequential sidecar yet. vpu_trans or a dcache handshake would be
        # the natural target — both are stateful and already in the top's cone.
        "seq_unit": "",
        # minion's RTL needs both: enums assigned from plain bits, and
        # identifiers referenced above their declaration. The generated
        # intpipe_csr_file_auto_*.svh includes resolve relative to the file
        # that includes them, so no -I is required.
        "v_flags": "--relax-enum-conversions --allow-use-before-declare",
        # Minion is the one benchmark that retains both whole-hierarchy flat
        # mapping and partitioned synth coloring. Every other core reports only
        # `synth`; this keeps `flat` a single deliberate comparison point.
        "color_algs": ["flat", "synth"],
        # THE benchmark is the whole-core program workload, the counterpart of
        # dino_prog — a real RISC-V instruction stream on minion_top, with a C++
        # twin (minion_prog_tb_verilator.cpp) so the Verilator comparison is the
        # same design and the same stimulus. The tensor-RF and vpu_top drivers
        # below are kept as secondary correctness/debug runs.
        "sim_tb": "minion_prog_tb.prp",
        # 100k: the driver's own default, and its instruction stream loops
        # forever so the workload stays ACTIVE for the whole count (it never
        # falls into an idle spin the way a completed program would). This
        # keeps the measured interval comfortably above the noise floor.
        "sim_cycles": 100000,
        # minion_top, the whole core. This USED to be impossible — the comment
        # here recorded that `lhd sim` refused the whole-core library over
        # `vpu_ctrl` (a false combinational loop) and `intpipe_csr_file` (a
        # derived clock). Both are gone: the loop was a false positive the
        # colour planner now orders, and the clock gates fold into flop enables
        # ("`intpipe_csr_file`: inlined 2 clock-gate cell(s)").
        "sim_tb_unit": "minion_top",
        # minion_top's ports are flat on both sides — one driver serves
        # MODE=pyrope and MODE=verilog.
        "sim_tb_v": "",
        # The boot ROM zeros the architectural integer registers. The mul/div
        # phase-pair control state also has an explicit reset, so the whole-core
        # workload is deterministic under fully randomized simulator startup.
        "sim_sets": "",
        "sim_marker": "minion program:",
        # Marker only, deliberately. The driver's own asserts are the real gate
        # (`retired >= 100`, `1024 <= last_pc < 1088`), and they are the RIGHT
        # gate: the two simulators sit at a small phase offset, so an exact retire count
        # is not a valid cross-simulator oracle — and sim_expect is applied to
        # the verilator scenario too.
        "sim_expect": "",
        "sim_top_tb": "vpu_top_tb.prp",
        "sim_top_tb_unit": "vpu_top",
        "sim_top_cycles": 64,
        # Secondary: the tensor-RF microbenchmark that used to be the timed
        # benchmark. Kept as an untimed correctness driver — it is a much
        # smaller cone than the core and exercises the preview/commit latch
        # protocol, which the program workload does not reach.
        "sim_prog_tb": "tensora_rf_tb.prp",
        "sim_prog_tb_unit": "vpu_tensora_rf",
        "sim_prog_cycles": 100000,
        # Informational: `lhd sim` still refuses vpu_top — "module
        # `vpu_trans.vpu_trans`: flop `flop_76:id_insert_en_o` has a derived
        # clock inou.cgen.sim cannot fold into a commit guard", the same
        # gated-clock cone as fixme issue 1, on the sim-cgen side. Flip this to
        # True once that lands.
        "sim_top_assert": False,
        # MEASURED trust list (2026-08-01). It used to hold 32 entries — every
        # latch-bearing module — because the LEC encoder refused a `Latch` cell
        # outright. With the formal phase schedule (livehd todo/livehd/2f-lec
        # "phase-schedule" / 2f-latch M10) the encoder models latches, negedge
        # endpoints and clock gates directly, and 31 of those 32 defs now PROVE
        # standalone; each was re-measured one at a time with
        #   lhd lec --impl lg:impl --ref lg:ref --top <def>
        # ONE entry survives, and it is a real scope limit rather than a missing
        # feature: `prim_rf_1r1w_diff_preview` is the DIFFERENT-preview-clock
        # variant, so `preview_clk_i` and `rf_clk_i` are genuinely unrelated nets
        # (its siblings tie them together at every instantiation site, which is
        # what the design-wide clock-port propagation now proves). It also holds a
        # clock-role latch on `preview_clk_i` and a negedge flop plus a memory on
        # `rf_clk_i`, so scheduling it needs a total order between two unrelated
        # roots — which v1 refuses BY NAME rather than invent. Retire this entry
        # when multi-root scheduling lands.
        "lec_trust": "",  # emptied 2026-08-02: prim_rf_1r1w_diff_preview PROVES now (it was blocked by the comb-memory phase-gating bug, not by clocks)
        # The Verilator comparison, now that the timed benchmark is the program
        # workload: minion_prog_tb_verilator.cpp is a line-by-line twin of
        # minion_prog_tb.prp (same ROM, same poke/observe order, same stimulus
        # schedule). It was written before this entry existed — the previous
        # comment here asked for exactly this file.
        "verilator_tb": "minion_prog_tb_verilator.cpp",
        "verilator_flags": "",
        # Equal to sim_cycles (2026-11-03): 100k is ~1.1 s of `lhd sim`, and the
        # two simulators should run the same amount of work.
        "verilator_cycles": 100000,
    },
    # The two XS blocks that also carry the SIM phase. Their drivers are
    # compile/throughput benchmarks and a cross-language oracle, NOT functional
    # coverage: `lhd sim` refuses to WRITE a hierarchical path more than one
    # level into a DUT port, and a testbench scalar truncates past 64 bits, so
    # Alu's whole datapath (ctrl.*, data.*) and Rob's 4080-bit io_enq_req are
    # left at their defaults. What they DO measure is exactly what this loop
    # optimizes — codegen time, host C++ compile time and cycles/s — and the
    # checksum is cross-validated against the Verilog side rather than blessed
    # from one run.
    "xs_rob": {
        "synth_memory_mb": 49152,
        "pkg": "//xiangshan/Backend",
        "top": "Rob",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/Rob.sdc",
        "unit": "Rob",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
        # SIM DISABLED 2026-11-03 (owner): each xs_rob sim leg spends ~5 min in
        # lhd codegen + host C++ alone, which stalls the sim sweep. Restore
        # "xs_rob_tb.prp" here and "xs_rob_tb_verilator.cpp" below to re-enable;
        # sim_cycles / sim_expect are already re-pinned (4k cycles, Verilator
        # and `lhd sim` agree on the *31 checksum).
        "sim_tb": "",
        # 4k cycles (2026-11-03): ~1.9 s of `lhd sim` (~2.1k cycles/s with the
        # default tune vector) and ~0.26 s of Verilator. 25k had grown to ~12 s
        # of `lhd sim`. The old 1000 was a marker/checksum gate and nothing
        # else (T1).
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run, Verilator at the
        # SAME count, and the checksum recorded from Verilator and reproduced
        # by `lhd sim`.
        "sim_cycles": 4000,
        "sim_tb_unit": "Rob",
        "sim_marker": "xs_rob:",
        # X-FILL, and why this core needs the knob the others do not. `Rob` has
        # reset-free flops (`always @(posedge clock)` on walkPtrVec, walkPtrTrue,
        # lastWalkPtr), and their power-on bits ARE observable on
        # io_enq_isEmpty/canAccept. `lhd sim` draws an unknown bit from the run's
        # seeded PRNG, so the checksum moved with `--seed` (0xC0FFEE ->
        # 4607111980261556205, seed 1 -> …805, seed 2 -> …800) while Verilator,
        # which is 2-state, zero-fills. `compile.unknown_zero=true` makes lhd fill
        # the same way, and the three simulators then agree exactly.
        #
        # It is the FAIR setting for this comparison, not a thumb on the scale:
        # holding X-uncertainty is real work Verilator does not do at all, and
        # comparing a 4-state fill against a 2-state one is comparing two
        # different jobs. It also happens to be what makes the number honest in
        # lhd's favour — the drawn bits defeat constant folding, and lhd goes
        # from 6.1k to 15.2k cycles/s with them zeroed. `sim.init_zero` does NOT
        # help: it covers state with no initializer, and these flops reach the
        # simulator carrying an unknown one.
        "sim_sets": "--set compile.unknown_zero=true",
        # Verified identical from ALL THREE simulators at sim_cycles under that
        # fill: the .prp tree, `lhd compile verilog --top Rob`, and Verilator on
        # the same .sv. Do NOT re-pin this from one side's output.
        "sim_expect": "sum=4364181239840216576",
        # ROB is deliberately partitioned into many bounded ABC colors. Its
        # cache-disabled full/cold aggregates can therefore be long even though
        # every individual color must stay under the shared 15-minute/16-GiB
        # gates; the slow-target backstop below leaves room for those aggregates.
        "slow": True,
        # No sim_perf_cycles: sim_cycles IS the throughput count now.
        "verilator_tb": "",  # disabled with sim_tb above
        "verilator_flags": "",
        # Equal to sim_cycles on purpose — see xs_alu.
        "verilator_cycles": 4000,
    },
    "matched_filter": {
        # Streaming 64-tap signed-8-bit matched filter: x advances every cycle,
        # ref advances only under ref_load, and a 6-level registered tree emits
        # one valid result per operating cycle. The Pyrope and generate-loop
        # Verilog are independent implementations of the same contract.
        "pkg": "//matched_filter",
        "pyrope2": True,
        "top": "matched_filter",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # `tap` sits under the top (64 instances) and its reference load is the
        # bug1 site: tests/bug1/tap.prp corrupts each loaded byte, which the
        # verify sidecar REFUTES and whole-design LEC catches.
        "unit": "tap",
        "incremental_variant": "local_output",
        "seq_unit": "",
        "v_flags": "",
        "color_algs": ["synth"],
        "color_max_ge": 4000,
        # Throughput driver (sim/matched_filter_tb.prp): two reset cycles, a
        # 64-cycle reference load, then a free-running xorshift64 return
        # signal; the checksum folds each valid 10-bit result.
        "sim_tb": "matched_filter_tb.prp",
        # 10M cycles (2026-11-03): ~1.9 s of `lhd sim` and ~1.0 s of Verilator.
        # 5M had dropped to ~0.95 s; 200k was 80 ms / 14 ms — startup.
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_cycles": 10000000,
        "sim_tb_unit": "matched_filter",
        "sim_tb_v": "",
        "sim_sets": "",
        "sim_marker": "matched_filter:",
        # Pinned from ALL THREE simulators at sim_cycles (the .prp tree,
        # `lhd compile verilog --top matched_filter`, and Verilator on the
        # same .sv), which is what makes it safe to gate on.
        "sim_expect": "sum=5658805124359021794",
        "sim_top_tb": "",
        "sim_top_tb_unit": "",
        "sim_top_cycles": "",
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "sim_top_assert": False,
        "lec_trust": "",
        "verilator_tb": "matched_filter_tb_verilator.cpp",
        "verilator_flags": "",
        # Equal to sim_cycles: one matched leg, the same work on both sides.
        "verilator_cycles": 10000000,
    },
    "fpu": {
        # The mascrtl SCOORE FPU (fpu/README.md): a fluid valid/retry pipeline
        # (denorm -> add | mult | 4x div | sqrt -> result queue -> normalize)
        # built from the retry-stage library, IEEE 32/64-bit, out-of-order
        # completion named by a 10-bit tag. verilog/ is the verbatim mascrtl
        # source; pyrope/ is generated from it (README recipe).
        "pkg": "//fpu",
        # fpu/pyrope2 is the clean fluid tree (fluid stage per register, a
        # divider pool on empty registers). With its default FIX_ROUNDING =
        # false it gives the same sim_expect as pyrope/ and Verilator.
        "pyrope2": True,
        # Verilog = pyrope2 state correspondence for //bench:fpu_lec_pyrope2
        # (verif/pyrope2.map: one pair per fluid flop and busy flag).
        "pyrope2_lec_map": "pyrope2_lec_map",
        "top": "fpu",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        # The opcode predecoder: pure combinational, inside denorm (stage 1).
        "unit": "fp_op_predec",
        "seq_unit": "",
        # bug1: the FP64-destination bit takes the FP32 one, so every double
        # op is routed as single. Refutes fp_op_predec.double_ops_write_fp64.
        "generated_variants": True,
        "variant_bug_find": "  op_predec.e5 = t56",
        "variant_bug_replace": "  op_predec.e5 = `op_predec__bpo.e4`",
        # mascrtl's fpu/rtl carries DELTA_ERROR_<n> fault-injection hooks; all
        # but one default to the correct code. fp_add64.v's add_p_s stage is
        # `ifdef DELTA_ERROR_24 .reset(reset) `else .reset(~reset)`, i.e. the
        # default holds the adder's first stage in reset (permanent retry), so
        # the define is what selects the working FPU.
        "v_flags": "-DDELTA_ERROR_24",
        "color_algs": ["synth"],
        # Random-valid driver (sim/fpu_tb.prp): FADDD/FSUBD/FMULD and
        # FADDS/FSUBS/FMULS, four rounding modes, the producer held by
        # out_retry; checksum over every (tag, result). 4M cycles (2026-11-29,
        # this box): lhd_simrt ~1.2 s, Verilator ~2 s with its oracle (86
        # FADDD/FMULD 1-ulp misses in 3M ops, README). Pinned from Verilator
        # and reproduced by lhd sim on the Pyrope tree and on the Verilog lg.
        # The twin also checks every result against host IEEE-754 arithmetic.
        "sim_tb": "fpu_tb.prp",
        "sim_cycles": 4000000,
        "sim_tb_unit": "fpu",
        "sim_tb_v": "",
        "sim_sets": "",
        "sim_marker": "fpu:",
        "sim_expect": "issued=2998930 done=2998924 stalls=0 sum=999039697922368205",
        "sim_top_tb": "",
        "sim_top_tb_unit": "",
        "sim_top_cycles": "",
        "sim_prog_tb": "",
        "sim_prog_tb_unit": "",
        "sim_prog_cycles": "",
        "sim_top_assert": False,
        "lec_trust": "",
        "verilator_tb": "fpu_tb_verilator.cpp",
        # v_flags are slang spellings; the same define for verilator, and
        # -frounding-math for the oracle's fesetround arithmetic.
        "verilator_flags": "-DDELTA_ERROR_24 -CFLAGS -frounding-math",
        "verilator_cycles": 4000000,
    },
    "xs_alu": {
        "pkg": "//xiangshan/Backend",
        "top": "Alu",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/Alu.sdc",
        "unit": "Alu",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
        "sim_tb": "xs_alu_tb.prp",
        # 100M cycles (2026-11-03): ~2.0 s of `lhd sim` (~51M cycles/s) and
        # ~5.6 s of Verilator. 25M had dropped to ~0.4 s of `lhd sim`. The old
        # 1000 was a checksum gate and nothing else (T1).
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_cycles": 100000000,
        "sim_tb_unit": "Alu",
        "sim_marker": "xs_alu:",
        # Verified identical from ALL THREE simulators at sim_cycles, which is
        # what makes it safe to pin: the .prp tree, `lhd compile verilog --top
        # Alu`, and Verilator on the same .sv.
        "sim_expect": "sum=6070709215184354828",
        # No sim_perf_cycles: sim_cycles IS the throughput count now, so the
        # separate perf leg of sim_incremental has nothing left to measure.
        "verilator_tb": "xs_alu_tb_verilator.cpp",
        "verilator_flags": "",
        # Deliberately EQUAL to sim_cycles: the matched run is already a long
        # verilator run, so bench/sim_verilator.sh skips its second (long) leg
        # instead of measuring the same thing twice.
        "verilator_cycles": 100000000,
    },
    "xs_renametable": {
        "pkg": "//xiangshan/Backend",
        "top": "RenameTableWrapper",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/RenameTableWrapper.sdc",
        "unit": "RenameTableWrapper",
        # RenameTableWrapper is pure structure: 87 `io_… = …` lines and NOT ONE
        # of them ends in `& 1`, so the shared top-file anchor finds no site and
        # bug1 fails outright. Edit the instantiated leaf instead (the same
        # escape hatch xs_backend uses for DelayN_6): inverting
        # RenameTable.io_readPorts_0_data is a real hierarchical behaviour
        # change and keeps the H5 comparison runnable.
        "incremental_edit_unit": "RenameTable",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
        "sim_tb": "xs_renametable_tb.prp",
        # 200k cycles (2026-11-03): ~1.6 s of `lhd sim` (~130k cycles/s with
        # the pinned vector below) and ~7.3 s of Verilator (~27k cycles/s).
        # 40k had dropped to ~0.34 s of `lhd sim`.
        # Resized 2026-11-03 (mascm1) to a ~2 s `lhd sim` run with the default
        # tune vector, Verilator at the SAME count (verilator_cycles ==
        # sim_cycles, so bench/sim_verilator.sh runs one matched leg), and the
        # checksum recorded from Verilator and reproduced by `lhd sim`.
        "sim_cycles": 200000,
        "sim_tb_unit": "RenameTableWrapper",
        # sim.init_zero: the fp rename table's read path holds reset-free state that
        # reaches io_fpReadPorts_0_0_data on cycle 0 (inside reset). `lhd sim`
        # powers it on from its seeded PRNG and Verilator zero-fills, so the
        # per-cycle checksum disagreed at cycle 0 only (measured 2026-11-03;
        # identical with --init-zero at 1, 3 and 4000 cycles).
        "sim_sets": "--set sim.init_zero=true",
        "sim_marker": "xs_renametable:",
        # Verified identical from ALL THREE simulators at sim_cycles, which is
        # what makes it safe to pin: the .prp tree, `lhd compile verilog --top
        # RenameTableWrapper`, and Verilator on the same .sv.
        "sim_expect": "sum=827134333427580928",
        # No sim_perf_cycles: sim_cycles IS the throughput count now.
        "verilator_tb": "xs_renametable_tb_verilator.cpp",
        "verilator_flags": "",
        # Equal to sim_cycles on purpose — see xs_alu.
        "verilator_cycles": 200000,
    },
    "xs_div": {
        "pkg": "//xiangshan/Backend",
        "top": "DivUnit",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/DivUnit.sdc",
        "unit": "DivUnit",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
    },
    "xs_exu": {
        "pkg": "//xiangshan/Backend",
        "top": "ExuBlock",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/ExuBlock.sdc",
        "unit": "ExuBlock",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
        "slow": True,
    },
    "xs_backend": {
        "synth_memory_mb": 98304,
        "pkg": "//xiangshan/Backend",
        "top": "Backend",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/Backend.sdc",
        "unit": "Backend",
        "incremental_edit_unit": "DelayN_6",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        # The default ~25k-GE window produced Dispatch color 14 at 21,994 GE,
        # which took 1,371,369 ms by itself. Backend is expected to be slow,
        # but that one color exceeded the shared 15-minute soft limit and made
        # progress highly uneven. Split this core more finely; the knob belongs
        # in CORES rather than as a module special case in bench/synth.sh.
        "color_max_ge": 8000,
        "synth_only": True,
        "slow": True,
    },
    "xs_mini16": {
        # MinimalRob16Config CtrlBlock only: decode, rename, dispatch and ROB.
        # Use the shared synthesis policy (native memories, including RFs).
        # No sim_tb until the documented simulation issues are resolved.
        "pkg": "//xiangshan/Mini16",
        "top": "CtrlBlock",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "CtrlBlock",
        "v_flags": "--single-unit",
        "color_algs": ["synth"],
        "synth_only": True,
        "pyrope2": True,
        "slow": True,
    },
    # rocket-chip TinyConfig, scoped to RocketTile (core + L1 I/D caches + PTW,
    # 37 modules). The whole SoC (ExampleRocketSystem) lowers to lg but its
    # Pyrope emission refuses 5 modules with prp-writer-clock-as-data (clocks
    # routed through child modules as wires), and TestHarness needs SimDTM
    # (DPI). Both trees are the RocketTile cone only, so this is not a smaller
    # cone under the whole-SoC name. Regenerated 2026-11-03 with lhd d088d9039
    # and PROVEN-full vs the Verilog (25/25 defs, 22 s).
    "rocket": {
        "pkg": "//rocket",
        "top": "RocketTile",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "RocketTile",
        # RocketTile has no `io_x = … & 1` line for the generic bug1 anchor;
        # flip the ALU result instead (a real behaviour change in the core).
        "incremental_edit_unit": "ALU",
        "v_flags": "",
        "color_algs": ["synth"],
        "synth_only": True,
        # rocket/pyrope2 is the loop-cleaned RocketTile cone, PROVEN-full vs the
        # Verilog cone after every step.
        "pyrope2": True,
        # Free-running throughput driver + cross-language oracle (like xs_rob):
        # a one-deep TileLink responder answers the master port with LFSR data,
        # so the core fetches and executes LFSR words. Not functional coverage.
        "sim_tb": "rocket_tb.prp",
        # 500k cycles: at 25k the run is ~150 ms of simulation and understated the
        # raw-vs-pyrope2 gap (-13% vs -34% measured at 500k, best of 5).
        "sim_cycles": 500000,
        "sim_tb_unit": "RocketTile",
        "sim_marker": "rocket:",
        # Reset-free flops reach the outputs (as in xs_rob): zero-fill unknowns
        # so lhd sim matches the 2-state Verilator.
        "sim_sets": "--set compile.unknown_zero=true",
        # Identical from lhd sim on the .prp tree, lhd sim on the Verilog and
        # Verilator at 25k and 500k cycles. Do NOT re-pin from one side's output.
        # A register named `_r` (RocketCore.scala:1117) used to collide with the
        # `_r` parameter of the generated dump_state()/load_state() (jose_repro
        # case11); livehd 70b85abfe fixed it, so the raw tree and the Verilog
        # simulate too (rocket/pyrope2 still names it r_).
        "sim_expect": "sum=4760450083537923318",
        "verilator_tb": "rocket_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 500000,
    },
    "boom": {
        # chipyard SmallBoomV4Config BoomTile: the BOOM v4 out-of-order core + L1
        # I/D caches + PTW, the cone of the firtool emit. boom4/ replaced the old
        # boom/ tree (one Pyrope port, no separate pyrope2 directory).
        "pkg": "//boom4",
        "top": "BoomTile",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "BoomTile",
        # BoomTile has no `io_x = ... & 1` line for the generic bug1 anchor;
        # flip an ALU result instead (a real behaviour change in the core).
        "incremental_edit_unit": "ALUUnit",
        "v_flags": "",
        "color_algs": ["synth"],
        "synth_only": True,
        "pyrope2": False,
        # Free-running throughput driver + cross-language oracle (like rocket):
        # a TileLink-C responder serves a fixed RV64 loop on the boot line
        # (0x10000) and LFSR data elsewhere; the loop walks memory one cache
        # line per iteration, so the core keeps refilling (AcquireBlock /
        # GrantData) and, once the cache is full, writing back (ReleaseData).
        # Not functional coverage.
        "sim_tb": "boom_tb.prp",
        # 100k cycles: ~14 s of lhd sim (7k cycles/s), ~2 s of Verilator.
        "sim_cycles": 100000,
        "sim_tb_unit": "BoomTile",
        "sim_marker": "boom:",
        "sim_sets": "--set compile.unknown_zero=true",
        # Identical from lhd sim on the boom4 .prp tree and Verilator at 100k
        # cycles (re-pinned 2026-11-29: the TLBuffer channel queues became fluid
        # stages whose payload is unknown while not valid, so both drivers fold
        # out_a/out_c bits only while that channel is valid; lhd sim, Verilator
        # on Verilog emitted from the Pyrope and Verilator on boom4/verilog all
        # agreed). Do NOT re-pin from one side's output.
        "sim_expect": "sum=3207369430028467968",
        "verilator_tb": "boom_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 100000,
    },
    "gemmini": {
        # ucb-bar Gemmini, standalone TPU-like core (no RoCC front end): 4x4
        # systolic mesh of PEs (8-bit MACs, 32-bit accumulators) +
        # AccumulatorMem. The non-RISC-V, loop-rich design: the emit spells the
        # mesh as 16 Tile instances, which pyrope2 is meant to fold into loops.
        "pkg": "//gemmini",
        "top": "GemminiTPU",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "GemminiTPU",
        # One MAC's output inverted: a real arithmetic change in all 16 PEs.
        "incremental_edit_unit": "MacUnit",
        "sim_edit_sample": ("acc.tpu.mesh.mesh.u_loop_0__li0.u_loop_0__li0.mesh.tile_0_0.c2", 64),
        "v_flags": "",
        "color_algs": ["synth"],
        "synth_only": True,
        "pyrope2": True,
        # The 64x128 accumulator SRAM does not discharge in 30 min (LEC times out
        # on the emitted memory, raw emit included); trusted and disclosed, so the
        # rest (mesh, PEs, transposer, queues, top) is still proven.
        "lec_trust": "mem_64x128",
        # Free-running throughput driver + cross-language oracle (like rocket):
        # xorshift64 stimulus on every input, a checksum of every output. The
        # driver talks to GemminiSimTop (sim/GemminiSimTop.prp,
        # verilog/GemminiSimTop.sv; LEC-proven equal), a flat-port wrapper:
        # GemminiTPU's ports are nested structs with 128-bit fields, and a
        # testbench can neither write a struct-port field nor a scalar past
        # 64 bits. The Verilator twin drives GemminiTPU itself and packs the
        # structs the same way.
        "sim_tb": "gemmini_tb.prp",
        "sim_cycles": 25000,
        "sim_tb_unit": "GemminiSimTop",
        "sim_marker": "gemmini:",
        "sim_sets": "--set compile.unknown_zero=true",
        # Identical from lhd sim on the .prp tree, lhd sim on the Verilog and
        # Verilator at 25k cycles. Do NOT re-pin from one side's output.
        "sim_expect": "sum=6362616511205422611",
        "verilator_tb": "gemmini_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 25000,
    },
    "gemmini8": {
        # The same Gemmini core as `gemmini`, regenerated with an 8x8 mesh
        # (gemmini/Mesh8/README.md): the size point for the loop cleanups. The
        # raw emit grows with the mesh (7945 lines vs 3865), pyrope2's loops
        # do not (3140 lines, -60%).
        "pkg": "//gemmini/Mesh8",
        "top": "GemminiTPU",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "GemminiTPU",
        "incremental_edit_unit": "MacUnit",
        "sim_edit_sample": ("acc.tpu.mesh.mesh.pipe_b_1[0]", 64),
        "v_flags": "",
        "color_algs": ["synth"],
        "synth_only": True,
        "pyrope2": True,
        "lec_trust": "mem_64x256",
        # Same driver shape as `gemmini` (flat-port wrapper GemminiSimTop, 64-bit
        # a/b/d, 4 data words). sim.init_zero is REQUIRED here, not a speed
        # knob: the 8x8 has state with no initializer whose power-on bits reach
        # the outputs, so without it the checksum moves with --seed and does
        # not match Verilator (which zero-fills). sim.sh forwards both keys to
        # its native runtime re-runs.
        "sim_tb": "gemmini_tb.prp",
        "sim_cycles": 25000,
        "sim_tb_unit": "GemminiSimTop",
        "sim_marker": "gemmini8:",
        "sim_sets": "--set compile.unknown_zero=true --set sim.init_zero=true",
        # Identical from lhd sim on pyrope/ and pyrope2/, lhd sim on the Verilog
        # and Verilator at 25k cycles. Do NOT re-pin from one side's output.
        "sim_expect": "sum=3185508839202413007",
        "verilator_tb": "gemmini_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 25000,
    },
    "gemmini16": {
        # The same Gemmini core regenerated with a 16x16 mesh (gemmini/Mesh16/README.md):
        # the third size point. Raw emit 22,819 lines, pyrope2 8,290 (-64%), made by the
        # same generators as the 8x8 (pyro_scratch/gemmini8/gen/).
        "pkg": "//gemmini/Mesh16",
        "top": "GemminiTPU",
        # Timing constraints (clock, IO delays, reset false paths; ps, for the asap7 library in tech/asap7).
        "sdc": "synth/constraint.sdc",
        "unit": "GemminiTPU",
        "incremental_edit_unit": "MacUnit",
        "sim_edit_sample": ("acc.tpu.mesh.mesh.pipe_b_1[0]", 32),
        "v_flags": "",
        "color_algs": ["synth"],
        "synth_only": True,
        "pyrope2": True,
        "lec_trust": "mem_64x512",
        # ~4x the 8x8's gates; synthesis gets the slow-core budget.
        "slow": True,
        # Same driver shape as gemmini8, widened (sim/ is generated by gen_simtop.py:
        # a/b/d rows are two 64-bit words, accumulator rows eight). sim.init_zero is
        # REQUIRED, as at 8x8. 2k cycles, not 25k: pyrope2's Mesh loop runs at
        # ~22-34 cycles/s here (case20), and sim_pyrope2 must fit the gated run plus
        # three timed re-runs in the 15-min `long` timeout (5k measured 378 s for the
        # gated run alone and timed out). At 2k the pyrope/verilog/Verilator timings
        # are startup-dominated (trap T1); read them as a floor, not a rate.
        "sim_tb": "gemmini_tb.prp",
        "sim_cycles": 2000,
        "sim_tb_unit": "GemminiSimTop",
        "sim_marker": "gemmini16:",
        "sim_sets": "--set compile.unknown_zero=true --set sim.init_zero=true",
        # Identical from lhd sim on pyrope/ and pyrope2/, lhd sim on the Verilog and
        # Verilator at 2k cycles (and at 5k: sum=4616705506188618455). Do NOT re-pin
        # from one side's output.
        "sim_expect": "sum=439173468031777837",
        "verilator_tb": "gemmini_tb_verilator.cpp",
        "verilator_flags": "",
        "verilator_cycles": 2000,
    },
}

# Scenario table shared by every core:
# (suffix, script, MODE, timeout, needs_color, needs_cfg). A scenario with
# needs_color set is generated only for cores whose `color_algs` include it; one
# with needs_cfg set only for cores whose CORES entry has that key non-empty.
# Both exist so a core that cannot run a scenario has no target for it at all,
# rather than a target that fails or silently no-ops.
_SCENARIOS = [
    # --- Lgraph creation throughput (LoC/s, words/s) ---
    ("compile_verilog", "compile.sh", "verilog", "long", "", ""),
    ("compile_pyrope", "compile.sh", "pyrope", "long", "", ""),
    ("compile_pyrope2", "compile.sh", "pyrope2", "long", "", ""),
    # Per-file separate compilation driven by a real build system: `lhd scan`
    # dependency discovery -> generated Makefile (one rule per file, deps = its
    # direct imports, pruned to --top's cone) -> `make -j`. Dependencies ride in
    # pre-lowered as positional `lg:DIR` inputs (IR inputs are positional, never
    # a flag), falling back to `ln:DIR` only for packages that emit no lgraph.
    ("compile_pyrope_parallel", "compile.sh", "pyrope_parallel", "eternal", "", ""),
    # The three-pass front-end rebuild over ONE --workdir: cold, comment-only
    # touch, one real edit. Gated on WALL TIME, never on a hit count (I4) —
    # there is no front-end cache yet, so its job on day one is to put the cold
    # numbers in the ledger and make a future L8 lever attributable.
    ("compile_incremental", "compile.sh", "incr", "eternal", "", ""),
    # --- coloring + abc synthesis; cold vs --workdir incremental ---
    ("synth", "synth.sh", "cold", "eternal", "", ""),
    ("synth_incremental", "synth.sh", "incr", "eternal", "", ""),
    # Netlist integrity: LEC the 2nd (incremental) synthesis run's netlist
    # against the design, via the partition twin + Liberty gensim models.
    ("synth_lec_flat", "synth.sh", "lec_flat", "eternal", "flat", ""),
    ("synth_lec_synth", "synth.sh", "lec_synth", "eternal", "synth", ""),
    # --- asserted simulation benchmark, both language sources ---
    # needs_cfg="sim_tb": a core with no driver has no sim target at all, rather
    # than one that fails on `--top ''`. That is also what lets a synth-only
    # core opt IN to simulation just by naming a driver.
    ("sim_verilog", "sim.sh", "verilog", "long", "", "sim_tb"),
    ("sim_pyrope", "sim.sh", "pyrope", "long", "", "sim_tb"),
    # The cleaned tree under the same driver, gates and cycle count. Generated
    # only for cores with the `pyrope2` knob (see core_benches).
    ("sim_pyrope2", "sim.sh", "pyrope2", "long", "", "sim_tb"),
    # Time native setup and compare every incremental image with a fresh build.
    ("sim_incremental", "sim.sh", "incr", "eternal", "", "sim_tb"),
    ("sim_incremental_pyrope2", "sim.sh", "incr", "eternal", "", "sim_edit_sample"),
    # The same benchmark under Verilator, for cores carrying a C++ twin of
    # their sim_tb: how `lhd sim` compares against the reference simulator on
    # compile time AND on cycles/s. Held to the same output gates, so it is
    # also a cross-simulator oracle. Skips (does not fail) where verilator is
    # not installed.
    #
    # `eternal`, not `long`, because verilating a real block is not a small
    # build: measured 2026-08-19, `Rob` takes 117 s to verilate and emits 176 MB
    # of C++ in 65 translation units — three of them 32 MB each — which then
    # costs ~415 s of clang at -j8. That is ~9 min before a single cycle runs,
    # against `long`'s 15 min ceiling; the margin is not worth a flaky target.
    ("sim_verilator", "sim_verilator.sh", "verilator", "eternal", "", "verilator_tb"),
    # --- LEC: proven / injected bug caught / warm re-run ---
    ("lec", "lec.sh", "pass", "eternal", "", ""),
    ("lec_bug", "lec.sh", "bug", "eternal", "", ""),
    # The clean pyrope2 tree vs the Verilog: both libraries' fluid flops become
    # Fflop cells (`lhd pass fflop`), semdiff must pair 100% of the state under
    # the core's explicit correspondence (`pyrope2_lec_map`), and lec (with the
    # same map) must not refute. Only cores that name a map.
    ("lec_pyrope2", "lec.sh", "pyrope2", "eternal", "", "pyrope2_lec_map"),
    ("lec_incremental", "lec.sh", "incr", "eternal", "", ""),
    # --- formal assert/assume on one unit; cold vs bug-caught vs warm ---
    ("verify", "verify.sh", "cold", "eternal", "", ""),
    # The formal twin of lec_bug: proving the sidecar is only half the contract,
    # the other half is that a real bug is CAUGHT. Without this the verify flow
    # could regress to proving nothing and stay green.
    ("verify_bug", "verify.sh", "bug", "eternal", "", ""),
    # The suite's TEMPORAL coverage: properties that relate one cycle to the
    # next (`past`, `stable`), which the combinational `unit` sidecars cannot
    # reach. Deeper bound than the arithmetic scenarios — a sequential claim
    # that only holds for two cycles is not worth much.
    ("verify_temporal", "verify.sh", "temporal", "eternal", "", "seq_unit"),
    ("verify_incremental", "verify.sh", "incr", "eternal", "", ""),
    # Cross-version reuse along the core's real commit history: cold vs the
    # cone-hash cache vs Layered Proof Reuse, which must agree on every verdict.
    ("verify_history", "verify_history.sh", "history", "eternal", "", "history"),
]

def _lhd_bench(name, core, cfg, script, mode, timeout):
    pkg = cfg["pkg"]
    sample = cfg["sim_edit_sample"] if name.endswith("_sim_incremental_pyrope2") else ("", 0)
    synth_only = cfg.get("synth_only", False)
    data = [
        "common.sh",
        # scan.json -> build.mk + BUILD.bazel for MODE=pyrope_parallel.
        "gen_build.py",
        # lhd's own runfiles carry the `lhd sim` runtime headers (slop.hpp
        # & friends) — no extra staging needed here.
        "@livehd//lhd:lhd",
        pkg + ":pyrope",
        pkg + ":pyrope_top",
        pkg + ":verilog",
        pkg + ":verilog_filelist",
    ]
    if cfg.get("pyrope2", False):
        data.extend([pkg + ":pyrope2", pkg + ":pyrope2_top"])
    lec_map = cfg.get("pyrope2_lec_map", "") if script == "lec.sh" else ""
    if lec_map:
        data.append("%s:%s" % (pkg, lec_map))
    # Synthesis maps to and times with asap7 (tech/asap7) under the core's SDC (`sdc`, relative to the package).
    sdc = cfg.get("sdc", "")
    if script == "synth.sh":
        data.append("//tech/asap7:asap7-rvt-ff.lib.gz")
        if sdc:
            data.append("%s:%s" % (pkg, sdc))
    if not synth_only:
        data.extend([
            pkg + ":tests",
            pkg + ":verif",
        ])

    # The drivers are staged for any core that names one, synth-only or not —
    # otherwise a synth-only core's sim scenario would run with an empty tree/.
    if cfg.get("sim_tb", ""):
        data.append(pkg + ":sim")
    if cfg.get("history", False):
        data.extend(["history.py", pkg + ":history"])

    # Whole-process peaks exceed the per-region ABC limit: CVA6 reached
    # 146 GiB and Backend 68 GiB. Reserve measured memory with headroom;
    # these are scheduler estimates, not process limits or exclusions.
    memory_mb = cfg.get("synth_memory_mb", 0) if script == "synth.sh" else 0
    resource_tags = ["resources:memory:%s" % memory_mb] if memory_mb else []

    sh_test(
        name = name,
        size = "medium",
        timeout = timeout,
        srcs = [script],
        data = data,
        env = {
            "LHD": "$(rlocationpath @livehd//lhd:lhd)",
            "TECH_LIB_GZ": "$(rlocationpath //tech/asap7:asap7-rvt-ff.lib.gz)" if script == "synth.sh" else "",
            "CORE_SDC": "$(rlocationpath %s:%s)" % (pkg, sdc) if script == "synth.sh" and sdc else "",
            "CORE": core,
            "CORE_V_FLIST": "$(rlocationpath %s:verilog_filelist)" % pkg,
            # MODE=pyrope2 reads the cleaned tree: the scripts derive every
            # source path from CORE_P_TOP's directory.
            "CORE_P_TOP": "$(rlocationpath %s:%s)" % (pkg, "pyrope2_top" if name.endswith("_pyrope2") else "pyrope_top"),
            # Current generated Pyrope makes the DummyDPICWrapper_* bodies
            # empty, matching the synthesis-side SV without DiffExt stubs.
            "CORE_P_STUB_TOP": "",
            "CORE_TOP": cfg["top"],
            "CORE_V_FLAGS": cfg["v_flags"],
            "CORE_UNIT": cfg["unit"],
            "CORE_INCR_EDIT_UNIT": cfg.get("incremental_edit_unit", ""),
            "CORE_SIM_EDIT_SIGNAL": sample[0],
            "CORE_SIM_EDIT_CYCLE": str(sample[1]),
            "CORE_INCR_VARIANT": cfg.get("incremental_variant", ""),
            "CORE_GENERATED_VARIANTS": "1" if cfg.get("generated_variants", False) else "",
            "CORE_VARIANT_BUG_FIND": cfg.get("variant_bug_find", ""),
            "CORE_VARIANT_BUG_REPLACE": cfg.get("variant_bug_replace", ""),
            "CORE_SEQ_UNIT": cfg.get("seq_unit", ""),
            "CORE_COLOR_ALGS": " ".join(cfg["color_algs"]),
            "BENCH_COLOR_MAX_GE": str(cfg.get("color_max_ge", "")),
            "BENCH_COLOR_MAX_GATE": str(cfg.get("color_max_gate", "")),
            "BENCH_SYNTH_PARTITION": cfg.get("synth_partition", ""),
            "CORE_SYNTH_ONLY": "1" if synth_only else "",
            # Per-color limits are 16 GiB / 15 minutes. A partitioned scenario
            # maps many colors across full/cold/warm/edit, so its six-hour
            # end-to-end backstop is deliberately much larger than the
            # per-color gate. Full/cold can be patient; warm should reuse them.
            "CORE_SYNTH_BUDGET_S": "21600" if cfg.get("slow", False) and script == "synth.sh" else "",
            "CORE_SIM_TB": cfg.get("sim_tb", ""),
            "CORE_SIM_CYCLES": str(cfg.get("sim_cycles", "")),
            # The I3 throughput leg's cycle count, when the gate count is too
            # short to clear the noise floor (T1: 1000 cycles measures process
            # startup). "" = time the gate count itself.
            "CORE_SIM_PERF_CYCLES": str(cfg.get("sim_perf_cycles", "")),
            "CORE_SIM_TB_UNIT": cfg.get("sim_tb_unit", ""),
            "CORE_SIM_TOP_UNIT": cfg.get("sim_top_tb_unit", ""),
            "CORE_SIM_PROG_UNIT": cfg.get("sim_prog_tb_unit", ""),
            "CORE_SIM_TB_V": cfg.get("sim_tb_v", ""),
            "CORE_SIM_SETS": cfg.get("sim_sets", ""),
            "CORE_SIM_MARKER": cfg.get("sim_marker", ""),
            "CORE_SIM_EXPECT": cfg.get("sim_expect", ""),
            "CORE_SIM_TOP_TB": cfg.get("sim_top_tb", ""),
            "CORE_SIM_TOP_CYCLES": str(cfg.get("sim_top_cycles", "")),
            "CORE_SIM_PROG_TB": cfg.get("sim_prog_tb", ""),
            "CORE_SIM_PROG_CYCLES": str(cfg.get("sim_prog_cycles", "")),
            # "1" = the whole-top drivers gate the target; "" = metric only.
            "CORE_SIM_TOP_ASSERT": "1" if cfg.get("sim_top_assert", False) else "",
            "CORE_VERIFY_BOUND": str(cfg.get("verify_bound", "")),
            "CORE_VERIFY_SETS": cfg.get("verify_sets", ""),
            "CORE_HISTORY": "$(rlocationpath %s:history)" % pkg if cfg.get("history", False) else "",
            "CORE_HISTORY_TOP": cfg.get("history_top", ""),
            "CORE_HISTORY_SETS": cfg.get("history_sets", ""),
            "CORE_LEC_TRUST": cfg.get("lec_trust", ""),
            "CORE_LEC_MAP": "$(rlocationpath %s:%s)" % (pkg, lec_map) if lec_map else "",
            "CORE_VERILATOR_TB": cfg.get("verilator_tb", ""),
            "CORE_VERILATOR_FLAGS": cfg.get("verilator_flags", ""),
            "CORE_VERILATOR_CYCLES": str(cfg.get("verilator_cycles", "")),
            "MODE": mode,
        },
        # Parallelism is bounded by --local_test_jobs on large benchmark hosts.
        tags = ["core_" + core] + (["slow"] if cfg.get("slow", False) else []) + resource_tags,
    )

def core_benches(core):
    """Generate every scenario for one core plus a `//bench:<core>` suite."""
    cfg = CORES[core]
    names = []
    for suffix, script, mode, timeout, needs_color, needs_cfg in _SCENARIOS:
        # A pyrope-only whole top has no corresponding Verilog design. Do not
        # silently benchmark a smaller cone under the same core name.
        if cfg.get("pyrope_only", False) and suffix in [
            "compile_verilog",
            "sim_verilog",
            "lec",
            "lec_bug",
            "lec_incremental",
        ]:
            continue
        # `synth_only` says "this core ships no verify sidecar or checked-in
        # edit overlays". A synth-only core with sim_tb still has both source
        # languages, so it can populate every incremental report table:
        # simulation compile, synthesis, and LEC.
        if cfg.get("synth_only", False) and suffix not in [
            "compile_verilog",
            "compile_pyrope",
            "compile_pyrope_parallel",
            "compile_incremental",
            "synth",
            "synth_incremental",
            "sim_verilog",
            "sim_pyrope",
            "compile_pyrope2",
            "sim_pyrope2",
            "sim_incremental",
            "sim_incremental_pyrope2",
            "lec_incremental",
            # ...and the Verilator comparison, for the same reason: it is
            # decided by needs_cfg="verilator_tb" below, so a synth-only core
            # that ships a C++ twin of its driver gets the target and one that
            # does not gets none.
            "sim_verilator",
        ]:
            continue
        if suffix.endswith("_pyrope2") and not cfg.get("pyrope2", False):
            continue  # no maintained pyrope2 tree for this core
        if needs_color and needs_color not in cfg["color_algs"]:
            continue  # e.g. no synth_lec_flat on a core too big to color flat
        if needs_cfg and not cfg.get(needs_cfg, ""):
            continue  # e.g. no sim_verilator on a core with no verilator_tb
        name = "%s_%s" % (core, suffix)
        _lhd_bench(name, core, cfg, script, mode, timeout)
        if suffix == "sim_incremental":
            # Existing commands can still address the original LLVM target.
            native.test_suite(name = name + "_llvm", tests = [":" + name], visibility = ["//visibility:public"])
        names.append(":" + name)

    # `bazel test //bench:<core>` — every scenario for this core only.
    native.test_suite(name = core, tests = names)
