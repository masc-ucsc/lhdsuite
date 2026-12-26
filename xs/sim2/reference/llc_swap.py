"""Check complete CHI payloads on the OpenLLC cold read path."""

import shutil

import hierarchy_lec as hier
import ifu_swap
import lec_blocks

BLOCKS = (
    "TwoLevelRRArbiter_18",
    "TwoLevelRRArbiter_45",
    "RequestBuffer_4",
    "FastArbiter_116",
    "FastArbiter_118",
    "FastArbiter_119",
)


def emit(args, work, name):
    stock = (args.rtl / f"{name}.sv").read_text()
    _, inputs, outputs = ifu_swap.interface(stock, name)
    fields = [port for port in outputs if port.startswith("io_out_bits_")]
    width = sum(outputs[p].width for p in fields)
    pins = {"clock": "clock", "reset": "reset", "out": fields, "present": "io_out_valid"}
    src = work / "LlcCheck.prp"
    shutil.copyfile(lec_blocks.CACHE / "LlcRequestBuffer.prp", work / "LlcRequestBuffer.prp")
    if name == "RequestBuffer_4":
        pins.update(
            data=[p.replace("io_out_", "io_in_") for p in fields],
            enq="io_in_valid",
            accept="io_out_ready",
            ready="io_in_ready",
        )
        body = f"""pub mod LlcCheck(clock:Clock,reset:Reset,enq:U1,data:U{width},accept:U1) -> (ready:U1@[],present:U1@[],out:U{width}@[]) {{
  const q = arb.LlcRequestBuffer<N=8,W={width}>(clock,reset,enq,data,accept)
  ready=q.ready
  present=q.valid
  out=q.out
}}"""
    else:
        n = sum(f"io_in_{i}_valid" in inputs for i in range(len(inputs)))
        pins.update(
            valid=[f"io_in_{i}_valid" for i in range(n)],
            data=[p.replace("io_out_", f"io_in_{i}_") for i in range(n) for p in fields],
        )
        # The first four ports have fixed CHI target and cache-line
        # size. Stash omits unsupported attributes. Keep every actual
        # input symbolic and compare the complete expanded payload.
        lanes = []
        offset = 0
        pins["data"] = []
        for i in range(n):
            pos = 0
            for field in fields:
                k = outputs[field].width
                port = field.replace("io_out_", f"io_in_{i}_")
                if port in inputs:
                    pins["data"].append(port)
                    assert inputs[port].width == k
                    value = f"data#[{offset}..+{k}]"
                    offset += k
                elif name == "TwoLevelRRArbiter_45":
                    value = 6 if field == "io_out_bits_size" else 0
                else:
                    raise ValueError(port)
                lanes.append(f"  payload#[{i * width + pos}..+{k}]={value}")
                pos += k
        packing = (
            f"mut payload:U{width * n}=0\n" + "\n".join(lanes) if offset != n * width else "const payload=data"
        )
        extra = ""
        advance = "1"
        if "io_out_ready" in inputs:
            pins["advance"] = "io_out_ready"
            extra = ",advance:U1"
            advance = "advance"
        pick = f"arb.select<{n}>(clock,reset,valid,advance={advance})"
        if name.startswith("TwoLevel"):
            pick = f"arb.choose<{n}>(clock,reset,valid,accept={advance})"
        if "io_chosenOH" in outputs:
            pins["chosen"] = "io_chosenOH"
            result = f"U{n}"
            index = "a.grant"
        else:
            pins["chosen"] = "io_chosen"
            result = f"U{outputs['io_chosen'].width}"
            index = "i"
        ready = assign = ""
        if "io_in_0_ready" in outputs:
            pins["ready"] = [f"io_in_{i}_ready" for i in range(n)]
            ready = f",ready:U{n}@[]"
            assign = "ready=if advance!=0 {a.grant} else {0}"
        body = f"""pub mod LlcCheck(clock:Clock,reset:Reset,valid:U{n},data:U{offset}{extra}) -> (chosen:{result}@[],present:U1@[],out:U{width}@[]{ready}) {{
  {packing}
  const a={pick}
  {assign}
  chosen=0
  present=U1(valid!=0)
  out=0
  for i in 0..<{n} {{
    if a.grant#[i]!=0 {{
      chosen={index}
      out=payload#[i*{width}..+{width}]
    }}
  }}
}}"""
    src.write_text('const arb=import("LlcRequestBuffer")\n' + body + "\n")
    return hier.compiled_adapter(work, name, args.lhd, stock, src, pins)
