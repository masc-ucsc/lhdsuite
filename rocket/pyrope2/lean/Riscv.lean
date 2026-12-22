/-
RV32IM as the architecture sees it, one instruction per step. Written from the
ISA manual. It shares nothing with the decoder or the ALU of the core.
Check with: lean -o Riscv.olean Riscv.lean
-/
namespace Riscv

abbrev Word := BitVec 32

structure Memory where
  write    : Bool
  address  : Word
  size     : BitVec 2
  isSigned : Bool
  data     : Word
  deriving DecidableEq, Repr

/-- What one instruction does: the next PC, one register write (`rd = 0` for
none) and at most one memory access. -/
structure Effect where
  pc    : Word
  rd    : BitVec 5 := 0
  value : Word := 0
  mem   : Option Memory := none
  deriving DecidableEq, Repr

structure Arch where
  pc : Word
  x  : BitVec 5 → Word

/-- What an instruction finds when it starts. `loaded` is the extended value the
memory returns. -/
structure Operands where
  pc     : Word
  a      : Word
  b      : Word
  inst   : Word
  next   : Word
  loaded : Word

def opcode (i : Word) : BitVec 7 := i.extractLsb' 0 7
def funct3 (i : Word) : BitVec 3 := i.extractLsb' 12 3
def funct7 (i : Word) : BitVec 7 := i.extractLsb' 25 7
def rdOf   (i : Word) : BitVec 5 := i.extractLsb' 7 5
def rs1Of  (i : Word) : BitVec 5 := i.extractLsb' 15 5
def rs2Of  (i : Word) : BitVec 5 := i.extractLsb' 20 5

def immI (i : Word) : Word := (i.extractLsb' 20 12).signExtend 32
def immS (i : Word) : Word := (funct7 i ++ rdOf i).signExtend 32
def immU (i : Word) : Word := i &&& 0xfffff000
def immB (i : Word) : Word :=
  (i.extractLsb' 31 1 ++ i.extractLsb' 7 1 ++ i.extractLsb' 25 6 ++ i.extractLsb' 8 4 ++ 0#1).signExtend 32
def immJ (i : Word) : Word :=
  (i.extractLsb' 31 1 ++ i.extractLsb' 12 8 ++ i.extractLsb' 20 1 ++ i.extractLsb' 21 10 ++ 0#1).signExtend 32

def arith (fn : BitVec 3) (alt : Bool) (a b : Word) : Word :=
  let n := (b.extractLsb' 0 5).toNat
  match fn with
  | 0 => if alt then a - b else a + b
  | 1 => a <<< n
  | 2 => if a.slt b then 1 else 0
  | 3 => if a.ult b then 1 else 0
  | 4 => a ^^^ b
  | 5 => if alt then a.sshiftRight n else a >>> n
  | 6 => a ||| b
  | 7 => a &&& b

def taken (fn : BitVec 3) (a b : Word) : Bool :=
  match fn with
  | 0 => a == b
  | 1 => a != b
  | 4 => a.slt b
  | 5 => !a.slt b
  | 6 => a.ult b
  | 7 => !a.ult b
  | _ => false

/-- `none` for an encoding that is not in the base set. -/
def rv32i (o : Operands) : Option Effect :=
  let i := o.inst
  let fn := funct3 i
  let f7 := funct7 i
  let rd := rdOf i
  match opcode i with
  | 0x37 => some { pc := o.next, rd, value := immU i }                          -- LUI
  | 0x17 => some { pc := o.next, rd, value := o.pc + immU i }                   -- AUIPC
  | 0x6f => some { pc := o.pc + immJ i, rd, value := o.next }                   -- JAL
  | 0x67 =>                                                                     -- JALR
    if fn = 0 then some { pc := (o.a + immI i) &&& ~~~1, rd, value := o.next } else none
  | 0x63 =>                                                                     -- branches
    if fn = 2 ∨ fn = 3 then none
    else some { pc := if taken fn o.a o.b then o.pc + immB i else o.next }
  | 0x03 =>                                                                     -- loads
    if fn = 3 ∨ fn = 6 ∨ fn = 7 then none
    else some { pc := o.next, rd, value := o.loaded,
                mem := some { write := false, address := o.a + immI i, size := fn.extractLsb' 0 2,
                              isSigned := !fn.getLsbD 2, data := 0 } }
  | 0x23 =>                                                                     -- stores
    if fn = 0 ∨ fn = 1 ∨ fn = 2 then
      some { pc := o.next,
             mem := some { write := true, address := o.a + immS i, size := fn.extractLsb' 0 2,
                           isSigned := false, data := o.b } }
    else none
  | 0x13 =>                                                                     -- immediates
    if (fn = 1 ∧ f7 ≠ 0) ∨ (fn = 5 ∧ f7 ≠ 0 ∧ f7 ≠ 0x20) then none
    else some { pc := o.next, rd, value := arith fn (fn == 5 && f7 == 0x20) o.a (immI i) }
  | 0x33 =>                                                                     -- registers
    if f7 = 0 ∨ (f7 = 0x20 ∧ (fn = 0 ∨ fn = 5)) then
      some { pc := o.next, rd, value := arith fn (f7 == 0x20) o.a o.b }
    else none
  | _ => none

def mulDiv (fn : BitVec 3) (a b : Word) : Word :=
  let high (x y : BitVec 64) : Word := (x * y).extractLsb' 32 32
  match fn with
  | 0 => a * b
  | 1 => high (a.signExtend 64) (b.signExtend 64)
  | 2 => high (a.signExtend 64) (b.zeroExtend 64)
  | 3 => high (a.zeroExtend 64) (b.zeroExtend 64)
  | 4 => if b = 0 then -1 else a.sdiv b
  | 5 => if b = 0 then -1 else a.udiv b
  | 6 => if b = 0 then a else a.srem b
  | 7 => if b = 0 then a else a.umod b

def extM (o : Operands) : Option Effect :=
  if opcode o.inst = 0x33 ∧ funct7 o.inst = 1 then
    some { pc := o.next, rd := rdOf o.inst, value := mulDiv (funct3 o.inst) o.a o.b }
  else none

def rv32im (o : Operands) : Option Effect := (rv32i o).or (extM o)

def Arch.apply (s : Arch) (e : Effect) : Arch :=
  { pc := e.pc, x := fun r => if r = e.rd ∧ r ≠ 0 then e.value else s.x r }

/-- No encoding belongs to both sets, so the order in `rv32im` does not matter. -/
theorem disjoint (o : Operands) : rv32i o = none ∨ extM o = none := by
  by_cases h : opcode o.inst = 0x33 ∧ funct7 o.inst = 1
  · left; simp [rv32i, h.1, h.2]
  · right; unfold extM; split
    · contradiction
    · rfl

/-- x0 reads as zero for ever. -/
theorem x0 (s : Arch) (e : Effect) (h : s.x 0 = 0) : (s.apply e).x 0 = 0 := by
  simp [Arch.apply]; exact h

-- inst, rs1, rs2, value written, next pc, address; pc = 0x1000, loaded = 0xabcd
def vectors : List (Word × Word × Word × Option Word × Word × Option Word) := [
  (0x002081b3, 0x5, 0x7, some 0xc, 0x1004, none),
  (0x402081b3, 0x5, 0x7, some 0xfffffffe, 0x1004, none),
  (0x4020d1b3, 0x80000000, 0x4, some 0xf8000000, 0x1004, none),
  (0x0020d1b3, 0x80000000, 0x4, some 0x8000000, 0x1004, none),
  (0x0020a1b3, 0xffffffff, 0x1, some 0x1, 0x1004, none),
  (0x0020b1b3, 0xffffffff, 0x1, some 0x0, 0x1004, none),
  (0x002091b3, 0x1, 0x21, some 0x2, 0x1004, none),
  (0xfff08193, 0x5, 0x0, some 0x4, 0x1004, none),
  (0x4040d193, 0x80000000, 0x0, some 0xf8000000, 0x1004, none),
  (0xfff0b193, 0x5, 0x0, some 0x1, 0x1004, none),
  (0xfe208ce3, 0x3, 0x3, none, 0xff8, none),
  (0xfe208ce3, 0x3, 0x4, none, 0x1004, none),
  (0x0020c0e3, 0xffffffff, 0x0, none, 0x1800, none),
  (0x0020e863, 0xffffffff, 0x0, none, 0x1004, none),
  (0x801ff0ef, 0x0, 0x0, some 0x1004, 0x800, none),
  (0x344120ef, 0x0, 0x0, some 0x1004, 0x13344, none),
  (0xffd080e7, 0x2000, 0x0, some 0x1004, 0x1ffc, none),
  (0xfffff0b7, 0x0, 0x0, some 0xfffff000, 0x1004, none),
  (0xfffff097, 0x0, 0x0, some 0x0, 0x1004, none),
  (0xfe20ae23, 0x100, 0x9, none, 0x1004, some 0xfc),
  (0xffc0a183, 0x100, 0x0, some 0xabcd, 0x1004, some 0xfc),
  (0x022081b3, 0xffffffff, 0xffffffff, some 0x1, 0x1004, none),
  (0x022091b3, 0xffffffff, 0xffffffff, some 0x0, 0x1004, none),
  (0x022091b3, 0x80000000, 0x2, some 0xffffffff, 0x1004, none),
  (0x0220a1b3, 0xffffffff, 0xffffffff, some 0xffffffff, 0x1004, none),
  (0x0220b1b3, 0xffffffff, 0xffffffff, some 0xfffffffe, 0x1004, none),
  (0x0220c1b3, 0x80000000, 0xffffffff, some 0x80000000, 0x1004, none),
  (0x0220c1b3, 0xfffffff9, 0x2, some 0xfffffffd, 0x1004, none),
  (0x0220c1b3, 0x5, 0x0, some 0xffffffff, 0x1004, none),
  (0x0220d1b3, 0xffffffff, 0x2, some 0x7fffffff, 0x1004, none),
  (0x0220d1b3, 0x5, 0x0, some 0xffffffff, 0x1004, none),
  (0x0220e1b3, 0xfffffff9, 0x2, some 0xffffffff, 0x1004, none),
  (0x0220e1b3, 0x80000000, 0xffffffff, some 0x0, 0x1004, none),
  (0x0220e1b3, 0x5, 0x0, some 0x5, 0x1004, none),
  (0x0220f1b3, 0xffffffff, 0x10, some 0xf, 0x1004, none),
  (0x0220f1b3, 0x5, 0x0, some 0x5, 0x1004, none)
]

#guard vectors.length = 36
#guard vectors.all fun (inst, a, b, value, pc, address) =>
  match rv32im { pc := 0x1000, a, b, inst, next := 0x1004, loaded := 0xabcd } with
  | some e => (value.all (· == e.value)) && e.pc == pc && (address.all fun x => e.mem.any (·.address == x))
  | none   => false

end Riscv
