// Emit real Chisel roots independently. One invalid size must not hide
// the remaining elaborations. No changes to production sources or requires.
import chisel3._
import freechips.rocketchip.diplomacy.LazyModule
import circt.stage.ChiselStage
import org.chipsalliance.cde.config.Parameters
import utility.{PerfCounterOptions, PerfCounterOptionsKey, XSPerfLevel}
import xiangshan.{XSCoreParamsKey, XSTileKey}
import xiangshan.backend.rob._
import xiangshan.frontend.bpu._
import java.nio.file.{Files, Paths}
import scala.util.control.NonFatal

object EmitReducedReference extends App {
  val config = new top.MinimalConfig()
  val base = config(XSTileKey).head
  val out = Paths.get(args.head)
  val fe = base.frontendParameters
  val bp = fe.bpuParameters
  val core = base.copy(
    RobSize = 8, RabSize = 8, RenameSnapshotNum = 2,
    DecodeWidth = 2, RenameWidth = 2, CommitWidth = 2, RobCommitWidth = 2, RabCommitWidth = 2,
    IssueQueueSize = 4, IssueQueueCompEntrySize = 2,
    VirtualLoadQueueSize = 8, LoadQueueReplaySize = 6, LoadQueueRARSize = 8,
    LoadQueueRAWSize = 8, LoadQueueNWriteBanks = 2, RollbackGroupSize = 2,
    StoreQueuePhysicalSize = 8, StoreQueueMultiple = 2,
    StoreBufferSize = 4, StoreBufferThreshold = 2, VTypeBufferSize = 4,
    prefetcher = Seq(xiangshan.mem.prefetch.StreamStrideParams(), xiangshan.mem.prefetch.BertiParams(ht_way_cnt = 4, ht_list_size = 4, dt_way_cnt = 4)),
    frontendParameters = fe.copy(
      bpuParameters = bp.copy(
        ubtbParameters = bp.ubtbParameters.copy(NumEntries = 4),
        mbtbParameters = bp.mbtbParameters.copy(NumEntries = 16),
        rasParameters = bp.rasParameters.copy(CommitStackSize = 4, SpecQueueSize = 8)),
      icacheParameters = fe.icacheParameters.copy(nSets = 4, nWays = 2)))
  implicit val p: Parameters = config.alterPartial {
    case XSCoreParamsKey => core
    case xiangshan.DFTOptionsKey => xiangshan.DFTOptions(EnableMbist = false)
    case xiangshan.DebugOptionsKey => config(xiangshan.DebugOptionsKey).copy(FPGAPlatform = true, AlwaysBasicDB = false, AlwaysBasicDiff = false, EnablePerfDebug = false, EnableXMR = false)
    case utility.LogUtilsOptionsKey => utility.LogUtilsOptions(false, false, true, false)
    case PerfCounterOptionsKey => PerfCounterOptions(false, false,
      XSPerfLevel.withName(config(xiangshan.DebugOptionsKey).PerfLevel), 0)
  }
  implicit val backend: xiangshan.backend.BackendParams = core.backendParams
  // Match Backend initialization before elaborating any dependent unit.
  for ((exu, i) <- backend.allExuParams.zipWithIndex) {
    exu.bindBackendParam(backend)
    exu.updateIQWakeUpConfigs(backend.iqWakeUpParams)
    exu.updateExuIdx(i)
  }
  backend.allSchdParams.foreach(_.bindBackendParam(backend))
  backend.allIssueParams.foreach { iq =>
    iq.bindBackendParam(backend)
    iq.exuBlockParams.foreach(_.bindIssueBlockParam(iq))
  }
  var rejected = false
  def emit(name: String, design: => RawModule): Unit = if (args.length == 1 || args.tail.contains(name)) {
    try {
      val sv = ChiselStage.emitSystemVerilog(design, firtoolOpts = Array(
        "--disable-all-randomization", "--strip-debug-info",
        "--lowering-options=disallowLocalVariables,disallowPackedArrays,disallowPortDeclSharing"))
      Files.writeString(out.resolve(name + ".sv"), sv.split("// ----- 8< ----- FILE ", 2).head)
      println("EMITTED " + name)
    } catch {
      case NonFatal(e) =>
        rejected = true
        println("REJECTED " + name + " " + e.toString.take(200))
        e.printStackTrace()
    }
  }
  emit("IntRegFile", new xiangshan.backend.regfile.RegfileBank("IntRegFile", 4, 2, 1, 1, true, 64, 2))
  emit("SRT16", new xiangshan.backend.fu.SRT16DividerDataModule(64))
  emit("SRT32", new xiangshan.backend.fu.SRT16DividerDataModule(32))
  emit("NewCSR", new xiangshan.backend.fu.NewCSR.NewCSR)
  emit("FusionDecoder", new xiangshan.backend.decode.FusionDecoder)
  emit("VsetDecoder", new xiangshan.backend.vector.Decoder.DecodeChannel.VsetDecoder)
  emit("VStdWrapper", new xiangshan.backend.fu.wrapper.VStdWrapper(xiangshan.backend.vector.fu.VecFuConfig.VStdCfg))
  emit("VectorIdiv", new yunsuan.vector.VectorIdiv)
  emit("RegionHash", new xiangshan.XSModule with xiangshan.mem.prefetch.HasL1PrefetchHelper {
    override def desiredName = "RegionHash"
    val tag = IO(Input(UInt(54.W)))
    val value = IO(Output(UInt(15.W)))
    value := region_hash_tag(tag)
  })
  emit("Rob", LazyModule(new Rob(backend)).module)
  emit("IntegerIQ", {
    val iq = backend.intSchdParams.get.issueBlockParams.head.copy(numEntries = 4, numEnq = 2, numComp = 2)(xiangshan.backend.issue.IntScheduler())
    iq.bindBackendParam(backend)
    iq.exuBlockParams.foreach(_.bindIssueBlockParam(iq))
    new xiangshan.backend.issue.IssueQueueImp()(p, iq)
  })
  emit("Stream", new xiangshan.mem.prefetch.StreamBitVectorArray)
  emit("StreamTraining", new xiangshan.XSModule {
    override def desiredName = "StreamTraining"
    val valid = IO(Input(Bool()))
    val alloc = IO(Input(Bool()))
    val lane = IO(Input(UInt(4.W)))
    val inherit = IO(Input(Bool()))
    val down = IO(Input(Bool()))
    val seen = IO(Output(UInt(16.W)))
    val count = IO(Output(UInt(5.W)))
    val active = IO(Output(Bool()))
    val reverse = IO(Output(Bool()))
    val entry = Reg(new xiangshan.mem.prefetch.StreamBitVectorBundle)
    val mask = chisel3.util.UIntToOH(lane, 16)
    when(reset.asBool) {
      entry.reset(0)
    }.elsewhen(valid) {
      when(alloc) {
        entry.alloc(0.U, mask, inherit, down, 0.U)
      }.otherwise {
        entry.update(mask, inherit, down)
      }
    }
    seen := entry.bit_vec
    count := entry.cnt
    active := entry.active
    reverse := entry.decr_mode
  })
  emit("Micro", new ReducedMicro)
  emit("RobEnqPtrWrapper", new RobEnqPtrWrapper)
  emit("RobDeqPtrWrapper", new RobDeqPtrWrapper)
  emit("RenameBuffer", new RenameBuffer(8))
  emit("AgeDetector", new xiangshan.backend.issue.AgeDetector(4, 2, 2))
  emit("LoadQueueRAR", new ReducedRAR)
  emit("LoadQueueRAW", new xiangshan.mem.LoadQueueRAW)
  emit("LoadQueueReplay", new xiangshan.mem.LoadQueueReplay)
  emit("StoreQueue", new xiangshan.mem.StoreQueue)
  emit("Sbuffer", new xiangshan.mem.Sbuffer)
  emit("MicroBtb", new ubtb.MicroBtb)
  emit("MainBtb", new mbtb.MainBtb)
  emit("ICacheReplacer", new xiangshan.frontend.icache.ICacheReplacer)
  emit("PTW", new xiangshan.cache.mmu.PTW())
  emit("HPTW", new xiangshan.cache.mmu.HPTW())
  emit("BertiPrefetcher", new xiangshan.mem.prefetch.BertiPrefetcher())
  emit("L2Policy", new Module {
    override def desiredName = "L2Policy"
    val state = IO(Input(UInt(4.W)))
    val mask = IO(Input(UInt(2.W)))
    val hit = IO(Input(Bool()))
    val invalid = IO(Input(Bool()))
    val kind = IO(Input(UInt(4.W)))
    val bimodal = IO(Input(Bool()))
    val next = IO(Output(UInt(4.W)))
    val pick = IO(Output(UInt(1.W)))
    val policy = xscache.coupledL2.utils.ReplacementPolicy.fromString("drrip", 2)
    next := policy.get_next_state(state, mask, hit, invalid, bimodal, kind)
    pick := policy.get_replace_way(state)
  })
  emit("LlcPolicy", new Module {
    override def desiredName = "LlcPolicy"
    val state = IO(Input(UInt(3.W)))
    val way = IO(Input(UInt(2.W)))
    val next = IO(Output(UInt(3.W)))
    val pick = IO(Output(UInt(2.W)))
    val policy = xscache.coupledL2.utils.ReplacementPolicy.fromString("plru", 4)
    next := policy.get_next_state(state, way)
    pick := policy.get_replace_way(state)
  })
  Files.writeString(out.resolve("Constantin.cpp"), utility.Constantin.getInitCpp)
  require(!rejected, "One or more reduced references failed to elaborate")
}
class ReducedMicro(implicit p: Parameters) extends Module {
  val lookup = IO(Input(Bool()))
  val consume = IO(Input(Bool()))
  val start = IO(Input(UInt(64.W)))
  val fast = IO(Input(Bool()))
  val resolve = IO(Input(Bool()))
  val trainPc = IO(Input(UInt(64.W)))
  val dest = IO(Input(UInt(64.W)))
  val taken = IO(Input(Bool()))
  val pos = IO(Input(UInt(4.W)))
  val attr = IO(Input(UInt(4.W)))
  val hit = IO(Output(Bool()))
  val target = IO(Output(UInt(64.W)))
  val position = IO(Output(UInt(4.W)))
  val predAttr = IO(Output(UInt(4.W)))
  val b = Module(new ubtb.MicroBtb {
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
  predAttr := chisel3.util.Cat(pred.bits.attribute.rasAction, pred.bits.attribute.branchType)
}

// Infer the width of the internal validCount before crossing the public boundary.
class ReducedRAR(implicit p: Parameters) extends Module {
  val d = Module(new xiangshan.mem.LoadQueueRAR)
  val redirect = IO(chiselTypeOf(d.io.redirect))
  val query = IO(chiselTypeOf(d.io.query))
  val release = IO(chiselTypeOf(d.io.release))
  val ldWbPtr = IO(chiselTypeOf(d.io.ldWbPtr))
  val full = IO(Output(Bool()))
  d.io.redirect <> redirect
  d.io.query <> query
  d.io.release <> release
  d.io.ldWbPtr <> ldWbPtr
  full := d.io.lqFull
}
