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
  val ds = Module(new DataStorage)
  ds.io.en := valid
  ds.io.req.valid := valid
  ds.io.req.bits.wen := write
  ds.io.req.bits.set := set
  ds.io.req.bits.way := way
  ds.io.wdata.data := payload
  value := ds.io.rdata.data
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
}
