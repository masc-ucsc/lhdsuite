// Emit the two upstream blocks with the same packed interfaces as the RTL bench.
import chisel3._
import chisel3.util.Cat
import circt.stage.ChiselStage
import utility.{PerfCounterOptions, PerfCounterOptionsKey, XSPerfLevel}
import org.chipsalliance.cde.config.Parameters
import xiangshan.{XSCoreParamsKey, XSTileKey}
import xiangshan.backend.issue.AgeDetector
import xiangshan.frontend.bpu.ubtb.MicroBtb

class ComponentReference(implicit p: Parameters) extends Module {
  val eligible = IO(Input(UInt(36.W)))
  val enq = IO(Input(UInt(36.W)))
  val oldest = IO(Output(UInt(36.W)))
  val age = Module(new AgeDetector(18, 2, 2) {
    override def desiredName = "ReferenceAge"
  })
  age.io.canIssue := eligible.asTypeOf(age.io.canIssue)
  age.io.enq := enq.asTypeOf(age.io.enq)
  oldest := age.io.out.asUInt

  val lookup = IO(Input(Bool()))
  val consume = IO(Input(Bool()))
  val start = IO(Input(UInt(64.W)))
  val fast = IO(Input(Bool()))
  val resolve = IO(Input(Bool()))
  val trainPc = IO(Input(UInt(64.W)))
  val dest = IO(Input(UInt(64.W)))
  val taken = IO(Input(Bool()))
  val pos = IO(Input(UInt(5.W)))
  val attr = IO(Input(UInt(4.W)))
  val hit = IO(Output(Bool()))
  val target = IO(Output(UInt(64.W)))
  val position = IO(Output(UInt(5.W)))
  val predAttr = IO(Output(UInt(4.W)))
  val b = Module(new MicroBtb {
    override def desiredName = "ReferenceMicroBtb"
  })
  b.io.enable := true.B
  b.io.stageCtrl := 0.U.asTypeOf(b.io.stageCtrl)
  b.io.stageCtrl.s0_fire := lookup
  b.io.stageCtrl.s1_fire := consume
  b.io.stageCtrl.t0_fire := resolve
  b.io.startPc.addr := start >> 1
  b.io.train := 0.U.asTypeOf(b.io.train)
  b.io.train.startPcVec.dup(0)(0).addr := trainPc >> 1
  val update = b.io.train.branches(0)
  update.valid := resolve
  update.bits.mispredict := true.B
  update.bits.taken := taken
  update.bits.target.addr := dest >> 1
  update.bits.cfiPosition := pos
  update.bits.attribute.branchType := attr(1, 0)
  update.bits.attribute.rasAction := attr(3, 2)
  val early = b.io.fastTrain.get
  early := 0.U.asTypeOf(early)
  early.valid := fast
  early.bits.startPc.addr := trainPc >> 1
  early.bits.branch := update.bits
  val pred = b.io.prediction
  hit := pred.valid
  target := pred.bits.target.toUInt
  position := pred.bits.cfiPosition
  predAttr := Cat(pred.bits.attribute.rasAction, pred.bits.attribute.branchType)
}

object EmitComponents extends App {
  val config = new top.DefaultConfig()
  implicit val p: Parameters = config.alterPartial {
    case XSCoreParamsKey => config(XSTileKey).head
    case PerfCounterOptionsKey => PerfCounterOptions(false, false, XSPerfLevel.withName(config(xiangshan.DebugOptionsKey).PerfLevel), 0)
  }
  val rtl = ChiselStage.emitSystemVerilog(new ComponentReference, firtoolOpts = Array(
    "--disable-all-randomization", "--strip-debug-info",
    "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head), rtl)
  val divider = ChiselStage.emitSystemVerilog(new xiangshan.backend.fu.SRT16DividerDataModule(64), firtoolOpts = Array(
    "--disable-all-randomization", "--strip-debug-info",
    "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head + ".divider"), divider)
  val compare = ChiselStage.emitSystemVerilog(new CompareReference, firtoolOpts = Array(
    "--disable-all-randomization", "--strip-debug-info",
    "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head + ".compare"), compare)
  val index = ChiselStage.emitSystemVerilog(new IndexReference, firtoolOpts = Array(
    "--disable-all-randomization", "--strip-debug-info",
    "--lowering-options=disallowLocalVariables,disallowPackedArrays"))
  java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head + ".index"), index)
}
