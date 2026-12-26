"""Check the control and SRAM arbitration on the copy path against DefaultConfig RTL."""

import re

import mmu_lec


def assignment(src, lhs, op="="):
    return re.search(rf"\b{lhs}\s*{op}\s*([^;]+);", src)[1]


def drain(name, rtl):
    if name in ("DrainMerge", "IdleDrain"):
        src = (rtl / "MemBlock.sv").read_text()
        expr = assignment(src, "inner_sbuffer_io_flush_valid_REG", "<=")
        expr = (
            expr.replace("io_ooo_to_mem_flushSb", "ordered")
            .replace("_inner_atomicsUnit_io_flush_sbuffer_valid", "direct")
            .replace("_inner_lsq_io_flushSbuffer_valid", "probe")
        )
        # No atomic flush is present on an idle execution port. Leave
        # its decoded direct bit arbitrary, including for an ROB-head load.
        grant = 1
        if name == "IdleDrain":
            grant = 0
            expr = expr.replace("direct", "1'b0")
        # The reference register is unreset. Align initial states by
        # clearing the three input requests on the reset edge.
        ref = f"reg pending;\nalways @(posedge clock) pending <= reset ? 1'b0 : ({expr});\nassign result=pending;"
        return (
            {"ordered": 1, "direct": 1, "probe": 1},
            1,
            10,
            ref,
            f"  result=dr.StoreDrain(clock,reset,ordered,direct,granted={grant},probe).flush",
        )

    src = (rtl / "Sbuffer.sv").read_text()
    if name == "Eviction":
        expr = assignment(src, "do_eviction_last_REG", r"<=\s*(?=ActiveCount)")
        expr = (
            expr.replace("ActiveCount", "active")
            .replace("_io_sbFull_T", "full")
            .replace("io_force_write", "forceNow")
        )
        return (
            {"active": 5, "forceNow": 1, "full": 1},
            1,
            0,
            "assign result=" + expr + ";",
            "  result=dr.pressure(active,force=forceNow,full)",
        )
    cases = assignment(src, "_GEN_770")
    fields = {
        "sbuffer_state": 2,
        "io_flush_valid": 1,
        "io_flush_isCmo": 1,
        "io_sqempty": 1,
        "sbuffer_empty": 1,
        "cmo_empty": 1,
        "do_uarch_drain": 1,
        "do_eviction_last_REG": 1,
    }
    names = ("state", "flush", "cmo", "sqEmpty", "empty", "complete", "internal", "pressureHigh")
    for old, new in zip(fields, names):
        cases = cases.replace(old, new)
    ref = f"wire [7:0] choices={cases};\nassign result=choices[state*2+:2];"
    return dict(zip(names, fields.values())), 2, 0, ref, "  result=dr.transition(" + ",".join(names) + ")"


def index(_name, rtl):
    src = (rtl / "BankedDataArray.sv").read_text()
    expr = assignment(src, "set_addrs_0").replace("io_read_0_bits_addr", "addr")
    return {"addr": 50}, 8, 0, "assign result=" + expr + ";", "  result=l1.index<C=cfg.standard>(va=addr)"


def arbitration(_name, rtl):
    src = (rtl / "BankedDataArray.sv").read_text()
    # Use the actual 3-port oldest selector, including the wrap flags.
    start = src.rindex("wire", 0, src.index("_rr_bank_conflict_T_16 ="))
    stop = src.rindex("wire", 0, src.index("wr_bank_conflict_0 ="))
    logic = src[start:stop]
    for i in range(3):
        suffix = f"_{i}" if i else ""
        line = assignment(src, "real_rrl_bank_conflict_reg" + suffix, "<=")
        rr = assignment(src, "real_rr_bank_conflict_reg" + suffix, "<=")
        logic += f"assign result[{i}]=({line})|{rr};\nassign result[{i + 3}]={rr};\n"
    for i in range(3):
        for k, v in {
            "valid": f"valid[{i}]",
            "bits_bankMask": f"masks[{32 * i}+:32]",
            "bits_lqIdx_value": f"ages[{8 * i}+:7]",
            "bits_lqIdx_flag": f"ages[{8 * i + 7}]",
        }.items():
            logic = logic.replace(f"io_read_{i}_{k}", v)
        logic = logic.replace(f"set_addrs_{i}", f"sets[{8 * i}+:8]")
    fields = {"valid": 3, "masks": 96, "ages": 24, "sets": 24, "lineValid": 1, "lineMask": 32, "lineSet": 8}
    logic = (
        logic.replace("io_readline_bits_rmask", "lineMask")
        .replace("io_readline_valid", "lineValid")
        .replace("line_set_addr", "lineSet")
    )
    return (
        fields,
        6,
        0,
        logic,
        "  const a=banks.arbitrate(" + ",".join(fields) + ")\n  result=(a.conflict<<3)|a.retry",
    )


def force_write(_name, rtl):
    src = (rtl / "DeqModule.sv").read_text()
    expr = assignment(src, "io_sbufferCtrl_req_forceWrite_REG", r"<=\s*(?=io_validCnt)")
    expr = expr.replace("io_validCnt", "used").replace("io_sbufferCtrl_req_forceWrite_REG", "prior")
    return {"used": 8, "prior": 1}, 1, 0, "assign result=" + expr + ";", "  result=dr.forceWrite(used,prior)"


def store_control(_name, rtl):
    # Join the actual eviction and state next-data cones at their two
    # reset registers. Victim identity and entry readiness remain inputs.
    inputs, _, _, transition, _ = drain("DrainControl", rtl)
    counters, _, _, decision, _ = drain("Eviction", rtl)
    for reg in ("state", "pressureHigh"):
        del inputs[reg]
    src = (rtl / "Sbuffer.sv").read_text()
    assert assignment(src, "sbuffer_state", "<=") == "2'h0"
    assert assignment(src, "do_eviction_last_REG", "<=") == "1'h0"
    assert "_GEN_770[sbuffer_state]" in src
    ref = "reg [1:0] state;\nreg pressureHigh;\nwire [1:0] following;\nwire evict;\n"
    ref += transition.replace("assign result", "assign following") + "\n"
    ref += decision.replace("assign result", "assign evict") + "\n"
    ref += """
always @(posedge clock) begin
  state <= reset ? 2'b0 : following;
  pressureHigh <= reset ? 1'b0 : evict;
end
assign result={state,pressureHigh,state[1] | pressureHigh | state==2'h1};"""
    body = (
        "  const d=dr.Control(clock,reset,active,full,force=forceNow,"
        + ",".join(inputs)
        + ")\n  result=(d.mode<<2)|(d.evict<<1)|d.send"
    )
    return inputs | counters, 4, 10, ref, body


CASES = {
    "ForceWrite": force_write,
    "StoreControl": store_control,
    "DrainMerge": drain,
    "IdleDrain": drain,
    "DrainControl": drain,
    "Eviction": drain,
    "BankSet": index,
    "BankConflict": arbitration,
}


def run(args, name):
    imports = {
        "dr": "mem/pyrope2/StoreDrain",
        "banks": "cache/pyrope2/DataBanks",
        "l1": "cache/pyrope2/L1Cache",
        "cfg": "common/pyrope2/XSConfig",
    }
    return mmu_lec.run(args, name, CASES, imports, cut=True)


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
