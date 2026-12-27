"""Check individual translation and protection blocks against pinned DefaultConfig RTL."""

import argparse
import csv
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import check_exceptions
import check_lec
from ifu_swap import interface

HERE = Path(__file__).resolve().parent
XS = HERE.parents[1]


def permission(name, _rtl):
    # Keep exactly the independent pin assignments used by the simulator.
    pair = (HERE / "ExceptionPair.sv").read_text()
    cell = re.search(rf"  {name} \w+\(.*?\n  \);", pair, re.DOTALL)[0]
    bits = set()
    for hi, lo in re.findall(r"stock\[(\d+)(?::(\d+))?\]", cell):
        bits.update(range(int(lo or hi), int(hi) + 1))
    mask = sum(1 << i for i in bits)
    assert mask
    return (
        {"access": 64, "control": 64, "counters": 64},
        27,
        0,
        f"wire [26:0] stock;\n{cell}\nassign result = stock & 27'h{mask:x};",
        f"  const q=probe(access,control,counters)\n  result=q.votes & {mask}",
    )


def prepare(name, _rtl):
    data = name.endswith("_1")
    fields = {"valid": 1, "va": 50, "address": 64, "satp": 4, "vsatp": 4, "hgatp": 4, "virt": 1, "mode": 2}
    pins = {
        "io_req_valid": "valid",
        "io_req_bits_vaddr": "va",
        "io_req_bits_fullva": "address",
        "io_csr_satp_mode": "satp",
        "io_csr_vsatp_mode": "vsatp",
        "io_csr_hgatp_mode": "hgatp",
        "io_csr_priv_virt": "virt",
        "io_csr_priv_imode": "mode",
    }
    if data:
        fields.update(check=1, hyper=1, hlvx=1, prefetch=1, mxr=1, vmxr=1, spvp=1, dmode=2, pm=10)
        pins.update(
            io_req_bits_checkfullva="check",
            io_req_bits_hyperinst="hyper",
            io_req_bits_hlvx="hlvx",
            io_req_bits_fromHwPrefetch="prefetch",
            io_csr_priv_mxr="mxr",
            io_csr_priv_vmxr="vmxr",
            io_csr_priv_spvp="spvp",
            io_csr_priv_dmode="dmode",
            io_resp_query_fromHwPrefetch="result[107]",
        )
        for i, field in enumerate(("mseccfg", "menvcfg", "henvcfg", "hstatus", "senvcfg")):
            pins["io_csr_pmm_" + field] = f"pm[{2 * i}+:2]"
    pins.update(
        io_resp_effectiveVa="result[63:0]",
        io_resp_query_vpn="result[101:64]",
        io_resp_query_s2xlate="result[103:102]",
        io_resp_preFault_pf="result[104]",
        io_resp_preFault_gpf="result[105]",
        io_resp_preFault_af="result[106]",
    )
    args = ",".join(k for k in fields if k != "prefetch") + ("" if data else ",dmode=mode")
    body = f"""  const q=prep.prepare<P=48>({args})
  result=q.effective|(q.vpn<<64)|(q.stages<<102)|(q.pf<<104)|(q.gpf<<105)|(q.af<<106)"""
    return fields, 107 + data, 0, pins, body + (" | (prefetch<<107)" if data else "")


def pmp(name, rtl):
    if name == "Pmp0cfgModule":
        pins = {"clock": "clock", "reset": "reset", "w_wen": "enable", "w_wdata": "data", "rdata": "result"}
        pins.update({f"regOut_{field}": "" for field in "RWXAL"})
        return (
            {"enable": 1, "data": 64},
            8,
            8,
            pins,
            """
  reg entry:U8:[reset_pin=reset]=0
  result=entry
  if enable!=0 {
    entry=prot.config(data=data#[0..+8],oldW=entry#[1])
  }""",
        )
    inputs = {"address": 48, "mode": 2, "cmd": 3, "cfg": 256, "raw": 1472}
    _, ins, outs = interface((rtl / (name + ".sv")).read_text(), name)
    pins = {k: "'0" for k in ins}
    pins.update({k: "" for k in outs})
    pins.update(
        io_req_bits_addr="address",
        io_req_bits_cmd="cmd",
        io_check_env_mode="mode",
        io_check_env_debug="1'b1",
        io_resp_ld="result[0]",
        io_resp_st="result[1]",
        io_resp_instr="result[2]",
    )
    # Isolate PMP. One permissive PMA entry spans the physical space.
    for key in ("r", "w", "x", "a", "c", "atomic"):
        pins["io_check_env_pma_0_cfg_" + key] = "'1"
    pins["io_check_env_pma_0_mask"] = "'1"
    for i in range(32):
        base = f"io_check_env_pmp_{i}_"
        for offset, key in enumerate(("r", "w", "x", "a", None, None, None, "l")):
            if key:
                pins[base + "cfg_" + key] = f"cfg[{8 * i + offset}+:{2 if key == 'a' else 1}]"
        pins[base + "addr"] = f"raw[{46 * i}+:46]"
        x = f"{{1'b0,raw[{46 * i}+:46],1'b1}}"
        pins[base + "mask"] = f"((({x}|48'h3ff) & ~(({x}|48'h3ff)+48'd1)) << 2) | 48'h3"
    return (
        inputs,
        3,
        0,
        pins,
        """
  const perm=prot.permissions(address,mode,debug=1,table=(addr=raw,cfg=cfg))
  const req=if cmd==7 {5} elif cmd#[0..+2]==0 {1} elif cmd#[0..+2]==1 {2} elif cmd#[0..+2]==2 {4} else {0}
  result=req & (perm^7)""",
    )


def pmp_address(name, rtl):
    # Slice by observed output. All 32 write indices remain symbolic
    # in every run, including unrelated writes and adjacent TOR locks.
    idx = int(name.rsplit("_", 1)[1])
    cell = "PMPEntryHandleModule"
    _, ins, outs = interface((rtl / (cell + ".sv")).read_text(), cell)
    pins = {k: "'0" for k in ins}
    pins.update({k: "" for k in outs})
    pins.update(
        clock="clock",
        reset="reset",
        io_in_wen="enable",
        io_in_ren="1'b1",
        io_in_addr="12'h3b0+{7'b0,indexIn}",
        io_in_wdata="data",
    )
    for i in range(32):
        for field, bit in zip("RWXAL", (0, 1, 2, 3, 7), strict=True):
            pins[f"io_in_pmpCfg_{i}_{field}"] = f"cfg[{8 * i + bit} +: {2 if field == 'A' else 1}]"
    pins[f"io_out_pmpAddrRData_{idx}"] = "result"
    return (
        {"cfg": 256, "indexIn": 5, "enable": 1, "data": 64},
        64,
        8,
        pins,
        f"""
  reg value:U46:[reset_pin=reset]=0
  const raw:U1472=value<<{46 * idx}
  const table:prot.Table=(cfg,addr=raw)
  const id:U12=0x3b0+indexIn
  result=if indexIn=={idx} {{prot.read(table,id={0x3B0 + idx})}} else {{raw#[{46 * idx}..+46]}}
  const change=prot.update(data,id,table)
  if enable!=0 {{value=change.result.addr#[{46 * idx}..+46]}}""",
    )


def timer(_name, _rtl):
    fields = {
        "time": 64,
        "vtime": 64,
        "compare": 64,
        "vcompare": 64,
        "valid": 1,
        "vvalid": 1,
        "write": 1,
        "vwrite": 1,
        "delta": 1,
        "mwrite": 1,
        "hwrite": 1,
        "enable": 1,
        "venable": 1,
    }
    pins = {
        "clock": "clock",
        "reset": "reset",
        "i_stime_bits": "timeIn",
        "i_vstime_bits": "vtime",
        "i_stime_valid": "valid",
        "i_vstime_valid": "vvalid",
        "i_stimecmp_wen": "write",
        "i_vstimecmp_wen": "vwrite",
        "i_stimecmp_rdata": "compare",
        "i_vstimecmp_rdata": "vcompare",
        "i_htimedeltaWen": "delta",
        "i_menvcfg_wen": "mwrite",
        "i_henvcfg_wen": "hwrite",
        "i_menvcfg_STCE": "enable",
        "i_henvcfg_STCE": "venable",
        "o_STIP": "result[0]",
        "o_VSTIP": "result[1]",
    }
    fields["timeIn"] = fields.pop("time")
    return (
        fields,
        2,
        10,
        pins,
        "  const q=irq.Timer(clock,reset,time=timeIn,"
        + ",".join(k for k in fields if k != "timeIn")
        + ")\n  result=q.stip|(q.vstip<<1)",
    )


VMCSR = {
    "MnstatusModule": 0x744,
    "MenvcfgModule": 0x30A,
    "HenvcfgModule": 0x60A,
    "SenvcfgModule": 0x10A,
    "MseccfgModule": 0x747,
    "MtvecModule": 0x305,
    "StvecModule": 0x105,
    "VStvecModule": 0x205,
    "McounterenModule": 0x306,
    "HcounterenModule": 0x606,
    "ScounterenModule": 0x106,
    "VSatpModule": 0x280,
    "SatpModule": 0x180,
    "HgatpModule": 0x680,
}


def vmcsr(name, rtl):
    address = VMCSR[name]
    _, _, outs = interface((rtl / (name + ".sv")).read_text(), name)
    pins = {k: "" for k in outs}
    pins.update(clock="clock", reset="reset", w_wen="enable", w_wdata="data", rdata="result")
    fields = {"enable": 1, "data": 64}
    initial = {0x30A: 0x80000000000000F0, 0x60A: 0x80000000000000F0, 0x10A: 0xF0}.get(address, 0)
    expression = f"vm.env(id={address},data,prior=q)"
    read = "q"
    if address == 0x744:
        _, ins, _ = interface((rtl / (name + ".sv")).read_text(), name)
        pins.update({k: "'0" for k in ins if k.startswith(("trapToMN_", "retFromMN_"))})
        expression = "vm.mnstatus(data,prior=q)"
    if address == 0x280:
        fields.update(virt=1, hmode=4)
        pins.update(v="virt", hgatp_MODE="hmode")
        expression = "vm.vsRoot<P=48>(data,prior=q,virt,hmode)"
    if address in (0x305, 0x105, 0x205):
        expression = "vm.vector(data,prior=q)"
    if address in (0x306, 0x606, 0x106):
        expression = "vm.counterEnable(data)"
    if address == 0x60A:
        fields["host"] = 64
        pins.update(menvcfg_STCE="host[63]", menvcfg_PBMTE="host[62]", menvcfg_DTE="host[59]")
        read = "vm.guestEnv(data=q,host)"
    if address in (0x180, 0x680):
        expression = f"vm.root<P=48>(data,prior=q,guest={str(address == 0x680).lower()})"
    return (
        fields,
        64,
        8,
        pins,
        f"""
  reg q:U64:[reset_pin=reset]={initial}
  result={read}
  if enable!=0 {{q={expression}}}""",
    )


CASES = {
    **dict.fromkeys(VMCSR, vmcsr),
    "SstcInterruptGen": timer,
    "Pmp0cfgModule": pmp,
    "PMPChecker": pmp,
    **{f"PMPEntryHandleModule_{i}": pmp_address for i in range(32)},
    **{k: permission for k in check_exceptions.MODULES},
    "TlbRequestPrepare": prepare,
    "TlbRequestPrepare_1": prepare,
}


def run(args, name, cases=CASES, imports=None, cell=None, *, cut=False, dependencies=()):
    root = args.work / name
    root.mkdir()
    cell = cell or ("PMPEntryHandleModule" if name.startswith("PMPEntryHandleModule_") else name)
    stock = "" if cut else (args.rtl / (cell + ".sv")).read_text()
    stock += "".join("\n" + (args.rtl / (module + ".sv")).read_text() for module in dependencies)
    fields, width, bound, ref, body = cases[name](name, args.rtl)
    if isinstance(ref, dict):
        _, ins, outs = interface(stock, cell)
        if set(ins) | set(outs) != set(ref):
            raise ValueError((set(ins) | set(outs)) ^ set(ref))
        bindings = ",\n".join(f".{k}({v})" for k, v in ref.items())
        ref = f"{cell} dut({bindings});"
    params = [f"input [{w - 1}:0] {k}" for k, w in fields.items()]
    prp = [f"{k}:U{w}" for k, w in fields.items()]
    if bound:
        params += ["input clock", "input reset"]
        prp += ["clock:Clock", "reset:Reset"]
    params.append(f"output [{width - 1}:0] result")
    rtl = root / "reference.sv"
    rtl.write_text(
        chr(96)
        + "define SYNTHESIS\n"
        + stock
        + "\nmodule Check("
        + ",".join(params)
        + ");\n"
        + ref
        + "\nendmodule\n"
    )
    impl = root / "Check.prp"
    imports = imports or {
        "vm": "backend/pyrope2/VmCsr",
        "irq": "backend/pyrope2/Interrupts",
        "prot": "cache/pyrope2/Protection",
        "probe": "sim2/reference/ExceptionProbe.ExceptionProbe",
        "prep": "cache/pyrope2/TlbRequest",
    }
    impl.write_text(
        "".join(f'const {k}=import("../xs/{p}")\n' for k, p in imports.items() if k in body)
        + "pub mod Check("
        + ",".join(prp)
        + f")->(result:U{width}@[]) "
        + "{\n"
        + body
        + "\n}\n"
    )
    if getattr(args, "prepare_only", False):
        return rtl, "Check", impl, "Check.Check"
    result = root / "result.json"
    cmd = [
        args.lhd,
        "lec",
        "--ref",
        rtl,
        "--ref-top",
        "Check",
        "--impl",
        impl,
        "--impl-top",
        "Check.Check",
        "--workdir",
        root / "build",
        "--result-json",
        result,
        "--set",
        "formal.effort=proof",
        "--set",
        "formal.solver=cvc5",
        "--set",
        f"formal.work_budget={args.budget}",
    ]
    if bound:
        cmd += ["--set", "formal.engine=bmc", "--set", f"formal.bound={bound}"]
    with (root / "log").open("w") as log:
        proc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=False)
    return check_lec.assess(name, result, bound or None, proc.returncode)


def main(cases=CASES, worker=run):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("names", nargs="*")
    p.add_argument("--rtl", type=Path, required=True)
    p.add_argument("--lhd", default=os.environ.get("LHD", "lhd"))
    p.add_argument("--jobs", type=int, default=5)
    p.add_argument("--budget", type=int, default=90)
    args = p.parse_intermixed_args()
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    for path in (
        "xs/backend/pyrope2",
        "xs/common/pyrope2",
        "xs/cache/pyrope2",
        "xs/frontend/pyrope2",
        "xs/mem/pyrope2",
        "chipyard/pyrope2",
    ):
        shutil.copytree(XS.parent / path, args.work / path, dirs_exist_ok=True)
    dst = args.work / "xs/sim2/reference"
    dst.mkdir(parents=True)
    shutil.copy(HERE / "ExceptionProbe.prp", dst)
    with (args.work / "summary.csv").open("w") as out, ThreadPoolExecutor(args.jobs) as pool:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["module", "verdict", "cycles"])
        valid = True
        for ok, row in pool.map(lambda name: worker(args, name), args.names or cases):
            writer.writerow(row)
            out.flush()
            valid &= ok
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
