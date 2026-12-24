import chisel3._
import chisel3.util.{Cat, Fill, Mux1H, UIntToOH}
import yunsuan.vector.VectorALU.Adder

// Two independent 64-bit adder slices, as in VIAluWrapper. Drive the
// decoded compare controls directly, before the mask writeback mux.
class CompareReference extends Module {
  val a = IO(Input(UInt(128.W)))
  val b = IO(Input(UInt(128.W)))
  val fn = IO(Input(UInt(3.W)))
  val sew = IO(Input(UInt(2.W)))
  val expected = IO(Output(UInt(16.W)))
  val refs = Seq.tabulate(2) { i =>
    val unit = Module(new Adder)
    unit.in := 0.U.asTypeOf(unit.in)
    unit.in.data.vs2 := a(64*i+63, 64*i)
    unit.in.data.vs1 := b(64*i+63, 64*i)
    unit.in.data.mask := Fill(8, true.B)
    val ctrl = unit.in.ctrl
    ctrl.sel8 := sew === 0.U
    ctrl.sel16 := sew === 1.U
    ctrl.sel32 := sew === 2.U
    ctrl.sel64 := sew === 3.U
    ctrl.vm := true.B
    ctrl.isSub := true.B
    ctrl.isSigned := fn(0)
    ctrl.isCmpEq := fn === 0.U
    ctrl.isCmpNe := fn === 1.U
    ctrl.isCmpLt := fn(2,1) === 1.U
    ctrl.isCmpLe := fn(2,1) === 2.U
    ctrl.isCmpGt := fn(2,1) === 3.U
    unit.out.res.adcCmpMask
  }.reverse
  expected := Mux1H(UIntToOH(sew, 4), Seq(
    Cat(refs.map(_.e8)), Cat(refs.map(_.e16)), Cat(refs.map(_.e32)), Cat(refs.map(_.e64))))
}
