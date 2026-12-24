import chisel3._
import yunsuan.vector.VectorALU.VMAlu
import yunsuan.vector.v2.MergeUnit

// Drive the actual Yunsuan VID and byte merge datapaths. The test
// supplies the micro-op number, local byte interval and expanded mask.
class IndexReference extends Module {
  val uop = IO(Input(UInt(3.W)))
  val sew = IO(Input(UInt(2.W)))
  val beginByte = IO(Input(UInt(5.W)))
  val endByte = IO(Input(UInt(5.W)))
  val enabled = IO(Input(UInt(16.W)))
  val vma = IO(Input(Bool()))
  val vta = IO(Input(Bool()))
  val old = IO(Input(UInt(128.W)))
  val raw = IO(Output(UInt(128.W)))
  val result = IO(Output(UInt(128.W)))
  val index = Module(new VMAlu)
  index.in.valid := true.B
  index.in.bits := 0.U.asTypeOf(index.in.bits)
  index.in.bits.data.uopIdx := uop
  index.in.bits.ctrl.sel8 := sew === 0.U
  index.in.bits.ctrl.sel16 := sew === 1.U
  index.in.bits.ctrl.sel32 := sew === 2.U
  index.in.bits.ctrl.sel64 := sew === 3.U
  raw := index.out.ex0.vData

  val merge = Module(new MergeUnit)
  merge.in.valid := true.B
  merge.in.ctrl.vma := vma
  merge.in.ctrl.vta := vta
  merge.in.data.mask := enabled
  merge.in.data.begin := beginByte
  merge.in.data.end := endByte
  merge.in.data.oldVd := old.asTypeOf(merge.in.data.oldVd)
  merge.in.data.vd := raw.asTypeOf(merge.in.data.vd)
  result := merge.out.res.asUInt
}
