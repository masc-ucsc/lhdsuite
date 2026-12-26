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
  result=0
  for i in 0..<{64 // w} {{
    const q=vfp.misc<E={e},F={f}>(a=a#[i*{w}..+{w}],b=b#[i*{w}..+{w}],fn)
    result#[i*{w}..+{w}]=q.data
    for j in 0..<{w // 8} {{
      const pos=64+5*(i*{w // 8}+j)
      result#[pos..+5]=q.flags
    }}
  }}"""
    return {"a": 64, "b": 64, "kind": 3}, 104, 0, ref, body


CASES = {f"VectorFloatMisc_{w}": misc for w in (16, 32, 64)}


def estimate(name, _rtl):
    root = int(name == "Rsqrt7Table")
    return {"src": 7}, 7, 0, {"src": "src", "out": "result"}, f"  result=vfp.lookup(index=src,root={root})"


CASES.update(Rec7Table=estimate, Rsqrt7Table=estimate)


def run(args, name):
    return mmu_lec.run(args, name, CASES, {"vfp": "backend/pyrope2/VectorFloat"}, name.split("_")[0])


if __name__ == "__main__":
    raise SystemExit(mmu_lec.main(CASES, run))
