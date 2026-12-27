"""Cross-check full-width replacement decisions in Verilator after LEC preparation."""
import argparse
from pathlib import Path
import subprocess


def run(work, n, w, lhd):
    width = w * (n - 1).bit_length()
    out = work / "rtl"
    subprocess.run([lhd, "compile", work / "Replacement.prp", "--top", "Replacement.Replacement",
                    "--workdir", work / "emit", "--emit-dir", f"verilog:{out}/"], check=True)
    top = work / "Check.sv"
    top.write_text(f"""
module Check;
  bit clock, reset;
  bit [{n-1}:0] valid;
  bit [24:0] ren;
  bit [124:0] ra;
  bit [{w-1}:0] wen;
  bit [{5*w-1}:0] wa;
  wire [{width-1}:0] stock, port;
  Ref gold(.choice(stock), .*);
  Replacement dut(.choice(port), .*);
  initial begin
    for (int i = 0; i < 20000; i++) begin
      reset = i % 503 == 0;
      valid = i%4 == 0 ? '1 : i%4 == 1 ? '0 : $urandom;
      ren = $urandom;
      wen = $urandom;
      for (int j = 0; j < 25; j++) ra[j*5+:5] = $urandom_range({n-1}, 0);
      for (int j = 0; j < {w}; j++) wa[j*5+:5] = $urandom_range({n-1}, 0);
      #1 clock = 1;
      #1 clock = 0;
      if (stock !== port) $fatal(1, "edge %0d stock %h port %h", i, stock, port);
    end
    $display("PASS {n} entries, 20000 cycles");
    $finish;
  end
endmodule
""")
    obj = work / "obj"
    subprocess.run(["verilator", "--binary", "--timing", "-j", "4", "-Wno-fatal",
                    "--top-module", "Check", "--Mdir", obj, top, work / "ref.sv",
                    *sorted(out.glob("*.v"))], check=True)
    subprocess.run([obj / "VCheck"], check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--lhd", default="lhd")
    args = p.parse_args()
    for entries, writers in ((12, 3), (24, 6)):
        run(args.work / str(entries), entries, writers, args.lhd)
