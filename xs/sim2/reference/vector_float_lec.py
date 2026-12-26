"""Compare each packed VectorFloatMisc format, including per-element exception flags."""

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


CASES.update({f"Adder_{w}": add for w in (8, 16, 32, 64)})
CASES.update({f"FloatCompare_{w}": predicate for w in (16, 32, 64)})


def run(args, name):
    return mmu_lec.run(
        args,
        name,
        CASES,
        {"alu": "backend/pyrope2/VectorALU", "vfp": "backend/pyrope2/VectorFloat"},
        name.split("_")[0],
    )


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
