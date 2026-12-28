"""Compare packed vector floating-point results and flags, and integer lane arithmetic."""

import mmu_lec


def misc(name, _rtl):
    w = int(name.split("_")[-1])
    e, f = {16: (5, 10), 32: (8, 23), 64: (11, 52)}[w]
    pins = {"io_in_src0": "a", "io_in_src1": "b", "io_in_op": "op", "io_out_result": "result[63:0]"}
    for fmt in (16, 32, 64):
        pins[f"io_in_isfp{fmt}"] = f"1'b{int(fmt == w)}"
    for i in range(8):
        pins[f"io_out_fflags_{i}"] = f"result[{(64 + 5 * i)}+:5]"
    # Constrain the subopcode to this unit's six vector operations.
    ref = "wire [9:0] op=kind==0?128:kind==1?192:kind==2?320:kind==3?384:kind==4?448:832;\n"
    ref += "VectorFloatMisc dut(" + ",".join(f".{k}({v})" for k, v in pins.items()) + ");"
    body = f"""
  const fn=if kind==0 {{4}} elif kind==1 {{6}} elif kind==2 {{8}} elif kind==3 {{9}} elif kind==4 {{10}} else {{19}}
  const q=vfp.packed<E={e},F={f}>(a,b,fn)
  result=(q.flags<<64)|q.data"""
    return {"a": 64, "b": 64, "kind": 3}, 104, 0, ref, body


CASES = {f"VectorFloatMisc_{w}": misc for w in (16, 32, 64)}


def estimate(name, _rtl):
    root = int(name == "Rsqrt7Table")
    return {"src": 7}, 7, 0, {"src": "src", "out": "result"}, f"  result=vfp.lookup(index=src,root={root})"


CASES.update(Rec7Table=estimate, Rsqrt7Table=estimate)


def add(name, rtl):
    size = int(name.split("_")[-1])
    _, ins, _ = mmu_lec.interface((rtl / "Adder.sv").read_text(), "Adder")
    pins = {k: "1'b0" for k in ins}
    pins.update(in_data_vs2="a", in_data_vs1="b", in_ctrl_isSub="sub", in_ctrl_vm="1'b1", out_res_adder="result")
    pins[f"in_ctrl_sel{size}"] = "1'b1"
    ref = "Adder dut(" + ",".join(f".{k}({v})" for k, v in pins.items()) + ");"
    return (
        {"a": 64, "b": 64, "sub": 1},
        64,
        0,
        ref,
        f"  result=alu.add(a,b,size={size.bit_length() - 4},subtract=sub).data",
    )


def integer_lane(name, rtl):
    """Compare the low element of the generated VIAlu Adder before lane merge."""
    _, op, width = name.split("_")
    width = int(width)
    sew = width.bit_length() - 4
    _, ins, _ = mmu_lec.interface((rtl / "Adder.sv").read_text(), "Adder")
    pins = {k: "1'b0" for k in ins}
    fields = {"a": 64, "b": 64, "sub": 1}
    pins.update(in_ctrl_isSub="sub", out_res_adder="sum")
    pins[f"in_ctrl_sel{width}"] = "1'b1"
    if op in ("packed", "left"):
        # Compare every destination element of the renamed slice, with
        # both halves, both signednesses and both add/subtract choices.
        wide = op == "left"
        fields.update(sign=1, half=1)
        pins.update(in_ctrl_widen="1'b1", in_ctrl_isSigned="sign", in_ctrl_vm="1'b1",
                    in_data_vs1Widen="(b >> (half ? 32 : 0))")
        pins["in_ctrl_widenVs2"] = "1'b0" if wide else "1'b1"
        pins["in_data_vs2" if wide else "in_data_vs2Widen"] = "a" if wide else "(a >> (half ? 32 : 0))"
        ref = "Adder dut(" + ",".join(f".{k}({v})" for k, v in pins.items()) + "); assign result=sum;"
        ref = "wire [63:0] sum; " + ref
        def expand(arg):
            return f"vi.expand<V=64>(data={arg},half,sign,size={sew})"
        left = "a" if wide else expand("a")
        prp = f"  result=alu.add(a={left},b={expand('b')},size={sew + 1},subtract=sub).data"
        return fields, 64, 0, ref, prp
    if op == "carry":
        # In the generated Adder the first lane uses isAddCarry & ~vm.
        fields["cin"] = 1
        pins.update(in_data_vs2="a", in_data_vs1="b", in_ctrl_isAddCarry="1'b1", in_ctrl_vm="~cin")
        fn, carry, form, left = "16 + 2*sub", "cin", 0, sew
    else:
        fields["sign"] = 1
        wide = op == "wide"
        pins.update(in_ctrl_widen="1'b1", in_ctrl_isSigned="sign", in_ctrl_vm="1'b1", in_data_vs1Widen="b")
        pins["in_ctrl_widenVs2"] = "1'b0" if wide else "1'b1"
        pins["in_data_vs2" if wide else "in_data_vs2Widen"] = "a"
        fn, carry, form, left = f"{52 if wide else 48} + 2*sub + sign", "0", 2, sew + int(wide)
        width *= 2
    ref = "wire [63:0] sum; Adder dut(" + ",".join(f".{k}({v})" for k, v in pins.items())
    ref += f"); assign result=sum[{width - 1}:0];"
    prp = f"  const q=vi.execute(a,b,carry={carry},d=0,fn={fn},form={form},leftSize={left},sew={sew},sub=0,vxrm=0)"
    return fields, width, 0, ref, prp + f"\n  result=q.data#[0..+{width}]"


def predicate(name, _rtl):
    w = int(name.split("_")[-1])
    e, f = {16: (5, 10), 32: (8, 23), 64: (11, 52)}[w]
    fmt = w.bit_length() - 4
    # FloatCompare is a scalar reference. Box each narrow element at its input.
    box = (1 << 64) - (1 << w)
    ref = f"""
wire [63:0] box=64'h{box:x},src0=a|box,src1=b|box,answer;
wire [7:0] op=(kind==0||kind==4?8'h08:kind==3||kind==5?8'h68:8'h28)|8'd{fmt * 2};
wire rev=kind==5||kind==7;
FloatCompare dut(.io_src0(rev?src1:src0),.io_src1(rev?src0:src1),.io_opCode(op),.io_result(answer),.io_fflags(result[5:1]));
assign result[0]=answer[0]^(kind==4);
"""
    return (
        {"a": w, "b": w, "kind": 3},
        6,
        0,
        ref,
        f"""  const q=vfp.predicate<E={e},F={f}>(x=a,y=b,fn=kind)
  result=(q.flags<<1)|q.bit""",
    )


for op in ("carry", "widen", "wide", "packed", "left"):
    for w in (8, 16, 32, 64):
        if op == "carry" or w < 64:
            CASES[f"Adder_{op}_{w}"] = integer_lane
CASES.update({f"Adder_{w}": add for w in (8, 16, 32, 64)})
CASES.update({f"FloatCompare_{w}": predicate for w in (16, 32, 64)})


def run(args, name):
    return mmu_lec.run(
        args,
        name,
        CASES,
        {"vi": "backend/pyrope2/VectorInteger", "alu": "backend/pyrope2/VectorALU", "vfp": "backend/pyrope2/VectorFloat"},
        name.split("_")[0],
    )


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
