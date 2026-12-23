import chisel3._
import circt.stage.ChiselStage
import utility.{PerfCounterOptions, PerfCounterOptionsKey, XSPerfLevel}
import org.chipsalliance.cde.config.Parameters
import xiangshan.{XSCoreParamsKey, XSTileKey}
import xscache.coupledL2.{DataStorage, L2ParamKey, EnableL2ClockGate}
import xscache.common.BankBitsKey

class BankReference(implicit p: Parameters) extends Module {
  val valid = IO(Input(Bool()))
  val write = IO(Input(Bool()))
  val set = IO(Input(UInt(10.W)))
  val way = IO(Input(UInt(3.W)))
  val payload = IO(Input(UInt(512.W)))
  val value = IO(Output(UInt(512.W)))
  val error = IO(Output(Bool()))
  val ds = Module(new DataStorage)
  ds.io.en := valid
  ds.io.req.valid := valid
  ds.io.req.bits.wen := write
  ds.io.req.bits.set := set
  ds.io.req.bits.way := way
  ds.io.wdata.data := payload
  value := ds.io.rdata.data
  error := ds.io.error
}

object EmitBanks extends App {
  val config = new top.DefaultConfig()
  val tile = config(XSTileKey).head
  implicit val p: Parameters = config.alterPartial {
    case XSCoreParamsKey => tile
    case PerfCounterOptionsKey => PerfCounterOptions(false, false, XSPerfLevel.withName(config(xiangshan.DebugOptionsKey).PerfLevel), 0)
    // The standalone payload test has no external SRAM test controls.
    case L2ParamKey => tile.L2CacheParamsOpt.get.copy(hasMbist = false, hasSramCtl = false)
    case BankBitsKey => 2
    case EnableL2ClockGate => false
  }
  val rtl = ChiselStage.emitSystemVerilog(new BankReference, firtoolOpts = Array("--disable-all-randomization", "--strip-debug-info", "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head), rtl)
  val policy = ChiselStage.emitSystemVerilog(new PolicyReference, firtoolOpts = Array("--disable-all-randomization", "--strip-debug-info", "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head + ".policy"), policy)
}

// Use XSCache's own SRRIP and BRRIP transitions. Directory.scala selects
// between them by comparing the two five-bit halves of the local set.
class PolicyReference(implicit p: Parameters) extends Module {
  val tag = IO(Input(UInt(30.W)))
  val fault = IO(Input(UInt(37.W)))
  val code = IO(Output(UInt(37.W)))
  val bad = IO(Output(Bool()))
  code := p(L2ParamKey).dataCode.encode(tag)
  bad := p(L2ParamKey).dataCode.decode(code ^ fault).error
  val state = IO(Input(UInt(16.W)))
  val way = IO(Input(UInt(3.W)))
  val row = IO(Input(UInt(10.W)))
  val hit = IO(Input(Bool()))
  val invalid = IO(Input(Bool()))
  val kind = IO(Input(UInt(4.W)))
  val selector = IO(Input(UInt(10.W)))
  val next = IO(Output(UInt(16.W)))
  val psel = IO(Output(UInt(10.W)))
  val pick = IO(Output(UInt(3.W)))
  val repl = new xscache.coupledL2.utils.DRRIP(8)
  val a = row(9,5) === row(4,0)
  val b = row(9,5) === (~row(4,0))
  val miss = kind(0) && !hit
  psel := Mux(miss && a && selector =/= 1023.U, selector + 1.U,
    Mux(miss && b && selector =/= 0.U, selector - 1.U, selector))
  next := repl.get_next_state(state, chisel3.util.UIntToOH(way), hit, invalid,
    !a && (b || selector(9)), kind)
  pick := repl.get_replace_way(state)
}
