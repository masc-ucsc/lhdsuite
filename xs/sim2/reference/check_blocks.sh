#!/usr/bin/env bash
# Compare time-aligned ports with the complete DefaultConfig elaboration.
set -euo pipefail
cd "$(dirname "$0")/../.."
export NOOP_HOME=$(realpath "${NOOP_HOME:?Set NOOP_HOME to the pinned XiangShan checkout}")
export RTL=$(realpath "${RTL:-$NOOP_HOME/build/rtl}")
work=${WORK:-$(mktemp -d)}
mkdir -p "$work"
work=$(realpath "$work")
echo "Block comparisons in $work"
if [[ $(git -C "$NOOP_HOME" rev-parse HEAD) != d42c05513be1dc1dee9e1541bbcc8bbf85ed3dc2 ]]; then
  echo "Expected the pinned XiangShan revision" >&2
  exit 1
fi
if (($# == 0)); then
  set -- Ifu IBuffer PrefetchQueue ResolveQueue Ftq ICache DCache Slice MissQueue MSHR MSHRCtl MainPipe_1 CSR NewCSR VSetFuncUnit VSetUnit LoadUnitS2 LoadUnitS3 NewLoadUnit LoadQueueReplay MSHRSelector SourceB CMOUnit Directory MissEntry ICacheMainPipe ICachePrefetchPipe ICacheMissUnit ICacheDataArray ICacheMetaArray DataStorage DCacheEccDetect DCacheEccDetect_160 DCacheEccCorrect IfuUncacheUnit FrontendTrigger Refill L2Slice VTypeGen RenameTable StdFreeList VectorMove VectorReduce VectorDivide SSIT LFST LoadQueueRAR Forward StoreData MicroRas RasStack PathKeys AheadBtb BranchTables FtqControl FetchBuffer ICacheReplacer CompressUnit IntegerPair RobPointersPair
fi
for top in "$@"; do
  flags=()
  case "$top" in
    IntegerPair|RobPointersPair)
      dest="$work/$top"
      mkdir -p "$dest"
      if [[ $top == IntegerPair ]]; then
        units=(IntRegFile IntRead)
        generator=integer_pair
        sources=("$RTL/IntRegFile.sv" "$RTL/OldestArbiter_42.sv")
      else
        units=(RobPointers)
        generator=rob_pointers_pair
        sources=("$RTL/RobEnqPtrWrapper.sv" "$RTL/RobDeqPtrWrapper.sv")
      fi
      for unit in "${units[@]}"; do
        mod=$unit
        if [[ $unit == IntRead ]]; then mod=Oldest; fi
        "${LHD:-lhd}" compile "$PWD/backend/pyrope2/$unit.prp" --top "$unit.$mod" \
          --workdir "$dest/$unit" --emit "$dest/$unit.v" --diag-fmt pretty
        sources+=("$dest/$unit.v")
      done
      if [[ $top == IntegerPair ]]; then
        sed -i 's/^module IntRegFile(/module PyRegFile(/' "$dest/IntRegFile.v"
      fi
      python3 -B "sim2/reference/$generator.py" >"$dest/$top.sv"
      verilator --binary --timing -j "${JOBS:-8}" -Wno-fatal -Wno-PINMISSING \
        --top-module "$top" --Mdir "$dest/obj" -I"$LIVEHD/tech/rtl" \
        "$dest/$top.sv" "${sources[@]}" >"$dest/build.log" 2>&1 || { tail -20 "$dest/build.log"; exit 1; }
      "$dest/obj/V$top"
      continue ;;
    Ifu|IBuffer|FetchPath|PrefetchQueue|ResolveQueue|Ftq|ICache|DCache|Slice|MissQueue|MSHR|MSHRCtl|MainPipe_1|CSR|NewCSR|VSetFuncUnit|VSetUnit|LoadUnitS2|LoadUnitS3|NewLoadUnit|LoadQueueReplay|MSHRSelector|SourceB|CMOUnit|Directory|MissEntry|ICacheMainPipe|ICachePrefetchPipe|ICacheMissUnit|ICacheDataArray|ICacheMetaArray|DataStorage|DCacheEccDetect|DCacheEccDetect_160|DCacheEccCorrect|FtqQueues|IfuUncacheUnit|FrontendTrigger)
      python3 -B sim2/reference/ifu_swap.py "$RTL" "$work/$top" --block "$top" \
        --livehd "${LIVEHD:?Set LIVEHD to the LiveHD source directory}" \
        --lhd "$(command -v "${LHD:-lhd}")" -j "${JOBS:-8}"
      continue ;;
    VectorReduce)
      if [[ ${VECTOR_PATCH:-0} == 1 ]]; then
        [[ -f "$RTL/IntegerReduction.sv" ]] || { echo "Expected patched integer reduction RTL" >&2; exit 1; }
        flags+=(-DVECTOR_PATCH)
      fi
      area=backend ;;
    BranchTables|PathKeys|Forward|FetchBuffer) area=sim2 ;;
    StoreData)
      if [[ ${VECTOR_PATCH:-0} == 1 ]]; then
        grep -q out_ex_0_bits_data_vstd_activeBytes "$RTL/VStdWrapper.sv" ||
          { echo "Expected patched vector store RTL" >&2; exit 1; }
        flags+=(-DVECTOR_PATCH)
      fi
      area=sim2 ;;
    ICacheReplacer) area=cache ;;
    Refill) WORK="$work/refill" sim2/reference/check_refill.sh; continue ;;
    L2Slice)
      python3 sim2/reference/refill_pair.py "$RTL/Directory.sv" lookup >"$work/lookup_pins.svh"
      python3 sim2/reference/grant_pair.py "$RTL/GrantBuffer.sv" >"$work/grant_pins.svh"
      area=cache ;;
    CompressUnit|VTypeGen|RenameTable|StdFreeList|VectorMove|VectorDivide) area=backend ;;
    SSIT|LFST|LoadQueueRAR) area=mem ;;
    MicroRas|RasStack|AheadBtb|FtqControl) area=frontend ;;
    *) echo "Unknown block $top" >&2; exit 2 ;;
  esac
  src=$area/pyrope2/$top.prp
  if [[ $area == sim2 ]]; then src=sim2/reference/$top.prp; fi
  case "$top" in
    CompressUnit) pins=compress; flags+=(-Wno-PINMISSING) ;;
    VTypeGen) pins=vtype ;;
    RenameTable) pins=rename ;;
    StdFreeList) pins=freelist ;;
    LFST) pins=lfst ;;
    LoadQueueRAR) pins=rar ;;
    BranchTables) pins=; flags+=(-Wno-PINMISSING); python3 -B sim2/reference/branch_tables_pair.py "$RTL" >"$work/branch_table_pins.svh" ;;
    FtqControl|AheadBtb) pins=; flags+=(-Wno-PINMISSING) ;;
    PathKeys) pins=pathkeys; flags+=(-Wno-PINMISSING) ;;
    FetchBuffer) pins=fetchbuffer; flags+=(-Wno-PINMISSING) ;;
    Forward) pins=forward ;;
    *) pins= ;;
  esac
  if [[ -n $pins ]]; then
    python3 -B "sim2/reference/${pins}_pair.py" >"$work/${pins}_pins.svh"
  fi
  unit=${top%Table}
  unit=${unit#Std}
  pair=${unit}Pair
  "${LHD:-lhd}" compile "$src" --workdir "$work/build_$unit" --emit "$work/generated_$top.v" --diag-fmt pretty
  # Give the two elaborations distinct module names in the same simulation.
  sed "s/^module $top(/module Py$unit(/" "$work/generated_$top.v" >"$work/Py$unit.v"
  verilator "${flags[@]}" --binary --timing --top-module "$pair" -j "${JOBS:-8}" -Wno-fatal \
    -I"${LIVEHD:?Set LIVEHD to the LiveHD source directory}/tech/rtl" -I"$work" \
    -y "$RTL" --Mdir "$work/obj_$unit" "$work/Py$unit.v" \
    "sim2/reference/$pair.sv" >"$work/$unit.log" 2>&1 || {
      tail -40 "$work/$unit.log" >&2
      exit 1
    }
  "$work/obj_$unit/V$pair" | tee "$work/$unit.results"
  grep -q '^PASS ' "$work/$unit.results"
  if [[ $top == VTypeGen ]]; then
    "$work/obj_$unit/V$pair" +reserved_chain | tee "$work/$unit-reserved.results"
    grep -q '^PASS ' "$work/$unit-reserved.results"
  fi
done
