#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: bench_chisel.sh ROUTE --workdir DIR [--chipyard DIR] [-j N] [--cycles N] [--reuse-rtl] [--verify-rtl] [--pyrope-dir DIR]

Routes:
  chisel-livehd         Native Chisel RTL through Slang and LiveHD IR to LiveHD
  chisel-verilator      Native Chisel RTL to Verilator
  pyrope-livehd         NativeMixedSoc.prp source tree directly to LiveHD
  chisel-pyrope-livehd  Native Chisel RTL through generated Pyrope to LiveHD

The Chipyard checkout defaults to ../chipyard next to lhdsuite. LHD can name
a source-built LiveHD binary. The default run is 36,000 cycles with 8 build jobs.
Use the same workdir to retain build caches and compare native traces.
--reuse-rtl starts at RTL already prepared in DIR, skipping Chisel and firtool.
--pyrope-dir supplies an existing native Pyrope tree (default DIR/translated).
--verify-rtl also re-emits Verilog from translated Pyrope and checks its trace
with Verilator. First run chisel-verilator in the same directory.
EOF
}

scripts=$(cd "$(dirname "$0")" && pwd)
suite=$(cd "$scripts/../.." && pwd)
chipyard="$suite/../chipyard"
lhd=${LHD:-"$suite/../livehd/bazel-bin/lhd/lhd"}
jobs=8
cycles=36000
verify=false
reuse=false
pyrope_dir=
work=
route=
while (($#)); do
  case $1 in
    --chipyard|--workdir|--cycles|--pyrope-dir|-j)
      (($# >= 2)) || { usage >&2; exit 2; }
      case $1 in
        --chipyard) chipyard=$2 ;;
        --pyrope-dir) pyrope_dir=$2 ;;
        --workdir) work=$2 ;;
        --cycles) cycles=$2 ;;
        -j) jobs=$2 ;;
      esac
      shift 2 ;;
    --verify-rtl) verify=true; shift ;;
    --reuse-rtl) reuse=true; shift ;;
    -h|--help) usage; exit 0 ;;
    chisel-livehd|chisel-verilator|pyrope-livehd|chisel-pyrope-livehd)
      [[ -z $route ]] || { usage >&2; exit 2; }
      route=$1; shift ;;
    *) usage >&2; exit 2 ;;
  esac
done
[[ -n $route && -n $work && $jobs =~ ^[1-9][0-9]*$ && $cycles =~ ^[1-9][0-9]*$ ]] || { usage >&2; exit 2; }
if "$verify" && [[ $route != chisel-pyrope-livehd ]]; then echo "--verify-rtl requires chisel-pyrope-livehd" >&2; exit 2; fi
if [[ -n $pyrope_dir && $route != pyrope-livehd ]]; then echo "--pyrope-dir requires pyrope-livehd" >&2; exit 2; fi
mkdir -p "$work"
work=$(cd "$work" && pwd)
case $route in
  pyrope-livehd)
    if "$reuse"; then echo "--reuse-rtl applies to Chisel routes" >&2; exit 2; fi
    python3 "$scripts/../native/compare.py" "$work" --leg source --pyrope-dir "${pyrope_dir:-$work/translated}" \
      --lhd "$lhd" -j "$jobs" --cycles "$cycles" 2>&1 |
      tee "$work/$route.time"
    exit ;;
  chisel-verilator) leg=reference ;;
  chisel-livehd) leg=direct ;;
  chisel-pyrope-livehd) leg=translated ;;
esac
args=(--leg "$leg" -j "$jobs" --cycles "$cycles")
if "$verify"; then args+=(--verify-rtl); fi
if "$reuse"; then
  [[ -s "$work/reference.f" && -s "$work/pyrope.f" ]] || {
    echo "No prepared native RTL filelists in $work" >&2; exit 2;
  }
  python3 "$scripts/../native/compare.py" "$work" --lhd "$lhd" "${args[@]}" 2>&1 | tee "$work/$route.time"
else
  if [[ $lhd != /* ]]; then lhd="$PWD/$lhd"; fi
  chipyard=$(cd "$chipyard" && pwd)
  native="$suite/mixed_soc/native"
  configs="$chipyard/sims/mixed-soc/native"
  if [[ ! -f "$configs/MixedLockstepConfig.scala" ]]; then configs="$native/chisel"; fi
  # Capture elapsed wall time for each generator stage separately in the run log.
  TIMEFORMAT='wall %3R s'
  (
    cd "$chipyard"
    echo "Build the shared RV32/RV64 boot ROM"
    clang --target=riscv32 -march=rv32ima_zicsr -mabi=ilp32 -c "$native/boot.S" -o "$work/boot.o"
    riscv64-unknown-elf-ld -m elf32lriscv -Ttext=0x10000 "$work/boot.o" -o "$work/boot.elf"
    llvm-objcopy -O binary --only-section=.text "$work/boot.elf" "$work/boot.img"
    export MIXED_SOC_BOOTROM="$work/boot.img"
    echo "Chisel to FIRRTL (sbt plus elaboration)"
    time sbt -J-Xmx12g -batch \
      "set chipyard / Compile / unmanagedSourceDirectories += file(\"$configs\")" \
      "chipyard/runMain chipyard.Generator --target-dir \"$work/elab\" --name MixedLockstep --top-module chipyard.harness.TestHarness --legacy-configs chipyard:MixedLockstepConfig"
    echo "FIRRTL to Verilog"
    time python3 "$native/prepare.py" "$work/elab/MixedLockstep.fir" "$work"
    python3 "$native/compare.py" "$work" --lhd "$lhd" "${args[@]}"
  ) 2>&1 | tee "$work/$route.time"
fi
