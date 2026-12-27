#!/usr/bin/env bash
set -euo pipefail
if [[ $# == 2 ]]; then
  export LHD="$TEST_SRCDIR/$1" LHD_SIMRT="$TEST_SRCDIR/$2"
  cd "$TEST_SRCDIR/_main/xs"
else
  cd "$(dirname "$0")/.."
fi
tool=$(command -v "${LHD:-lhd}")
work=${WORK:-${TEST_TMPDIR:-$(mktemp -d)}}
mkdir -p "$work/alu"
echo "XiangShan logs in $work"

check() {
  local name=$1
  shift
  echo "$name"
  "$tool" "$@" --workdir "$work/$name" --diag-fmt pretty >"$work/$name.log" 2>&1 || {
    cat "$work/$name.log"
    exit 1
  }
  grep -E 'PASS |^lhd ' "$work/$name.log" || true
}

for src in */pyrope2/*.prp sim2/*.prp sim2/ipc/*.prp sim2/reference/*.prp; do
  "$tool" pyrope style "$src" --diag-fmt pretty
done
for src in */pyrope2/*.prp; do
  if grep -q '^pub mod .*<C=cfg.standard\|^pub mod Alu(' "$src"; then
    check "compile_$(basename "$src" .prp)" compile "$src"
  fi
done

cp backend/pyrope2/{Alu,Branch}.prp "$work/alu/"
python3 sim2/alu_vectors.py >> "$work/alu/Alu.prp"
for src in sim2/*.prp "$work/alu/Alu.prp"; do
  check "sim_$(basename "$src" .prp)" sim "$src" --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true
done

# Keep relative imports intact in an isolated tree for generated test drivers.
mkdir -p "$work/programs/xs/sim2" "$work/programs/chipyard/pyrope2"
cp -RL backend cache common core frontend mem "$work/programs/xs/"
cp ../chipyard/pyrope2/{AMOALU,CSRMap,RVCExpander,Float,FloatExec,FloatMath}.prp "$work/programs/chipyard/pyrope2/"
for profile in standard wide base ooo oooSmall ooo256 oooBase oooWait oooNoWake; do
  src="$work/programs/xs/sim2/Boot.prp"
  python3 sim2/programs.py "$profile" > "$src"
  check "run_$profile" sim "$src" --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true
done

# Ensure the common program images still run and that the comparison
# rejects incomplete traces. The real XiangShan build is a separate test.
python3 -B sim2/ipc/test_compare.py
python3 -B sim2/ipc/prepare.py "$work/ipc"
check sim_ipc sim "$work/ipc/xs/sim2/ipc/Monitor.prp" --set sim.vcd=false --set sim.init_zero=true --set compile.unknown_zero=true
