import Riscv
/-
The claim: what retires is what the architecture says. Review this file and
Riscv.lean. The proof is not written, and the core is a parameter, `Core`.
`lhd formal verify MulDiv.prp --emit-dir lean:DIR` exports the model and the goals
of a unit. The core itself is still refused: the export has no combinational
arrays.
-/
namespace Rocket
open Riscv

/-- One token of `inst` that finishes at `wb`, as the export gives it. -/
structure Retired where
  pc         : Word           -- wbStage.address
  inst       : Word           -- wbStage.instruction
  compressed : Bool           -- wbStage.raw_inst#[0..<2] != 3
  trap       : Bool           -- wbException
  eret       : Bool           -- csr.io_eret
  handler    : Word           -- csr.io_evec
  rd         : BitVec 5       -- wbRd if wbWrite, else 0
  value      : Word           -- inst.last.data: a late result is the one that arrives
  mem        : Option Memory  -- dmem at `ex`, its data at `mem`

/-- Store data as the core drives it: repeated over the lanes of the word. -/
def lanes (size : BitVec 2) (d : Word) : Word :=
  match size with
  | 0 => d.extractLsb' 0 8 ++ d.extractLsb' 0 8 ++ d.extractLsb' 0 8 ++ d.extractLsb' 0 8
  | 1 => d.extractLsb' 0 16 ++ d.extractLsb' 0 16
  | _ => d

/-- The same request on the wires. Load data and the sign of a store are free. -/
def Memory.same (spec core : Memory) : Prop :=
  core.write = spec.write ∧ core.address = spec.address ∧ core.size = spec.size ∧
  if spec.write then core.data = lanes spec.size spec.data else core.isSigned = spec.isSigned

def sameAccess : Option Memory → Option Memory → Prop
  | none, none => True
  | some s, some c => Memory.same s c
  | _, _ => False

def next (r : Retired) : Word := r.pc + if r.compressed then 2 else 4

/-- What the architecture does with this instruction, if Riscv.lean defines it. -/
def gold (s : Arch) (r : Retired) : Option Effect :=
  rv32im { pc := s.pc, a := s.x (rs1Of r.inst), b := s.x (rs2Of r.inst),
           inst := r.inst, next := next r, loaded := r.value }

/-- A trap writes nothing. An instruction Riscv.lean does not define (CSR, atomic,
system) takes its effect from the core, and only its PC is checked. -/
def effect (s : Arch) (r : Retired) : Effect :=
  if r.trap then { pc := r.handler }
  else (gold s r).getD { pc := if r.eret then r.handler else next r, rd := r.rd, value := r.value }

def Agrees (s : Arch) (r : Retired) : Prop :=
  r.pc = s.pc ∧
  if r.trap then r.rd = 0
  else ∀ e, gold s r = some e →
    r.rd = e.rd ∧ (e.rd ≠ 0 → r.value = e.value) ∧ sameAccess e.mem r.mem

def Follows : Arch → List Retired → Prop
  | _, [] => True
  | s, r :: rs => Agrees s r ∧ Follows (s.apply (effect s r)) rs

/-- What this file needs from the export. `retired i s n` are the instructions
that finished in the first `n` cycles, oldest first, up to the first one whose
late result has not arrived. `contract` is the signature of the core: what the
data cache answers, and the other `requires`. -/
structure Core where
  State    : Type
  Input    : Type
  reset    : State → Prop
  contract : State → (Nat → Input) → Prop
  retired  : (Nat → Input) → State → Nat → List Retired

/-- Goal `Rocket.isa`. It holds for a core that never retires anything, so it is
worth something only together with `Rocket.progress` in Progress.lean. -/
def Isa (c : Core) : Prop :=
  ∀ s i, c.reset s → c.contract s i →
    ∃ a : Arch, a.x 0 = 0 ∧ ∀ n, Follows a (c.retired i s n)

/-- An instruction that writes a wrong value is caught. -/
theorem wrong_value (s : Arch) (r : Retired) (rs : List Retired) (e : Effect)
    (hg : gold s r = some e) (ht : r.trap = false) (hd : e.rd ≠ 0) (hv : r.value ≠ e.value) :
    ¬ Follows s (r :: rs) := by
  intro ⟨⟨_, h⟩, _⟩
  simp only [ht] at h
  exact hv ((h e hg).2.1 hd)

end Rocket
