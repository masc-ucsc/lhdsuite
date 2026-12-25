// Elaborate actual XiangShan modules at smaller sizes for block LEC.
import chisel3._
import circt.stage.ChiselStage
import org.chipsalliance.cde.config.Parameters
import utility.{PerfCounterOptions, PerfCounterOptionsKey, XSPerfLevel}
import xiangshan.{XSCoreParamsKey, XSTileKey}
import xiangshan.backend.decode.VTypeGen
import xiangshan.backend.issue.AgeDetector
import xiangshan.frontend.icache.ICacheReplacer

object EmitLecReference extends App {
  val config = new top.DefaultConfig()
  val core = config(XSTileKey).head
  def parameters(sets: Int, width: Int = core.DecodeWidth): Parameters = {
    val fe = core.frontendParameters
    config.alterPartial {
      case XSCoreParamsKey => core.copy(DecodeWidth = width, frontendParameters = fe.copy(
        icacheParameters = fe.icacheParameters.copy(nSets = sets)))
      case utility.LogUtilsOptionsKey => utility.LogUtilsOptions(false, false, true, false)
      case PerfCounterOptionsKey => PerfCounterOptions(false, false,
        XSPerfLevel.withName(config(xiangshan.DebugOptionsKey).PerfLevel), 0)
    }
  }
  def write(name: String, design: => RawModule): Unit = {
    val rtl = ChiselStage.emitSystemVerilog(design, firtoolOpts = Array(
      "--disable-all-randomization", "--strip-debug-info",
      "--lowering-options=disallowLocalVariables,disallowPackedArrays,disallowPortDeclSharing"))
    java.nio.file.Files.writeString(java.nio.file.Paths.get(args.head, name + ".sv"), rtl.split("// ----- 8< ----- FILE ", 2).head)
  }
  for (sets <- Seq(4, 16, 256)) {
    implicit val p: Parameters = parameters(sets)
    write(s"ICacheReplacer$sets", new ICacheReplacer)
  }
  for (width <- Seq(2, 4)) {
    implicit val p: Parameters = parameters(256, width)
    write(s"VTypeGen$width", new VTypeGen)
  }
  for ((rows, ports) <- Seq((3, 2), (4, 1), (4, 2))) {
    implicit val p: Parameters = parameters(256)
    write(s"Age${rows}x$ports", new AgeDetector(rows, ports, 1))
  }
  // SourceB carries four probes. Reduce the payload to its slot number.
  write("ProbeArb", new utility.TwoLevelRRArbiter(UInt(2.W), 4))
  for ((rows, ports) <- Seq((3, 1), (4, 2))) {
    implicit val p: Parameters = parameters(256)
    write(s"ReplayAge${rows}x$ports", new xiangshan.mem.AgeDetector(rows, ports))
  }
  for (width <- Seq(1, 2)) {
    import xiangshan.backend.rename.{Reg_I, RenameTable}
    import xiangshan.backend.rename.freelist.StdFreeList
    val entries = 4 * width
    implicit val p: Parameters = parameters(256, width).alterPartial {
      case XSCoreParamsKey => core.copy(DecodeWidth = width, RenameWidth = width,
        RabCommitWidth = width, RenameSnapshotNum = 2)
    }
    write(s"RenameTable$width", new RenameTable(Reg_I, width))
    write(s"StdFreeList$width", new StdFreeList(2 * entries - 1, 1, Reg_I, width, 32, false))
  }
}
