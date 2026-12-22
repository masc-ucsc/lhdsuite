/-
How long a token may take. Pyrope reserves `progress` for this; until it exists
the claims are here. None is proven: `here` and `excused` still have to be written
over the unit that `lhd formal verify --emit-dir lean:DIR` exports.
-/

/-- `here k t`: token `k` is in the unit, or offered to it, in cycle `t`.
`excused k t`: that cycle is not counted, as the other side is the one waiting. -/
def Within {Token : Type} (here excused : Token → Nat → Bool) (bound : Nat) : Prop :=
  ∀ k start len, (∀ i, i < len → here k (start + i)) →
    ((List.range len).filter fun i => !excused k (start + i)).length ≤ bound

section
variable {Token : Type} (here excused : Token → Nat → Bool)

/-- Excused while the consumer retries. -/
def Queue.progress (depth : Nat) : Prop := Within here excused (depth + 2)
def ShiftQueue.progress : Prop := Within here excused 6
def TLBuffer.progress : Prop := Within here excused 3

/-- Normalize, one step more than the digits, negate, present. A request may first
wait for the one ahead of it. -/
def MulDiv.progress (xLen : Nat) : Prop := Within here excused (2 * (xLen + 5))

/-- Excused while memory, fetch, a coprocessor or an interrupt is awaited:
load.late.len() > 0, not dmemResponse.ordered, not dmemResponse.reqReady,
not imemResponse.respValid, roccBusy, vectorBusy, or io_wfi. -/
def Rocket.progress (xLen : Nat) : Prop := Within here excused (2 * (xLen + 5) + 16)

/-- A TileLink request is answered, by a manager alone and through TLXbar_6, where
a whole burst of the other client may go first. -/
def TileLink.progress : Prop := Within here excused 1024
def TLXbar_6.progress : Prop := Within here excused 2048
end

/-- A smaller bound is the stronger claim. -/
theorem Within.mono {Token : Type} {here excused : Token → Nat → Bool} {m n : Nat}
    (h : Within here excused m) (hmn : m ≤ n) : Within here excused n :=
  fun k start len hl => Nat.le_trans (h k start len hl) hmn
