import Std

/-! Executable DALI reference model. True is released on the wire. -/
namespace OpenDALI

inductive Target where
  | short (n : Fin 64)
  | group (n : Fin 32)
  | broadcast
  | unaddressed
  deriving Repr

def Target.address (device : Bool) : Target → Option Nat
  | .short n => some (2 * n.val)
  | .group n => if device || n.val < 16 then some (128 + 2 * n.val) else none
  | .broadcast => some 254
  | .unaddressed => some 252

structure Frame where
  width : Nat
  data : Nat
  valid : width = 8 ∨ width = 16 ∨ width = 24
  bound : data < 2 ^ width
  deriving Repr

def raw (width data : Nat) : Option Frame :=
  if h : width = 8 ∨ width = 16 ∨ width = 24 then
    if b : data < 2 ^ width then some ⟨width, data, h, b⟩ else none
  else none

def Target.level (t : Target) (n : Fin 255) : Option Frame := do
  raw 16 ((← t.address false) * 256 + n.val)

def Target.command (t : Target) (op : Fin 256) : Option Frame := do
  raw 16 (((← t.address false) + 1) * 256 + op.val)

def Target.scene (t : Target) (n : Fin 16) : Option Frame :=
  t.command ⟨16 + n.val, by omega⟩

def Target.device (t : Target) (inst op : Fin 256) : Option Frame := do
  raw 24 (((← t.address true) + 1) * 65536 + inst.val * 256 + op.val)

def special (code param : Fin 256) : Option Frame :=
  let c := code.val
  if c % 2 = 1 ∧ ((161 ≤ c ∧ c ≤ 173) ∨ (177 ≤ c ∧ c ≤ 187) ∨ (193 ≤ c ∧ c ≤ 201))
  then raw 16 (256 * c + param.val) else none

def bits : Nat → Nat → List Bool
  | 0, _ => []
  | n+1, x => bits n (x / 2) ++ [decide (x % 2 = 1)]

def value : List Bool → Nat :=
  List.foldl (fun acc bit => 2 * acc + bit.toNat) 0

theorem value_bits (n x : Nat) (h : x < 2 ^ n) : value (bits n x) = x := by
  induction n generalizing x with
  | zero =>
    simp at h
    simp [bits, value, show x = 0 by omega]
  | succ n ih =>
    rw [Nat.pow_succ] at h
    have step := ih (x / 2) (by omega)
    unfold value at step ⊢
    simp only [bits, List.foldl_append, List.foldl_cons, List.foldl_nil, step]
    by_cases k : x % 2 = 1
    · simp [k]; omega
    · simp [k]; omega

def pairs : List Bool → List Bool
  | [] => []
  | b :: bs => (!b) :: b :: pairs bs

def stop : List Bool := List.replicate 6 true

def encode (f : Frame) : List Bool :=
  [false, true] ++ pairs (bits f.width f.data) ++ stop

def unpairs : Nat → List Bool → Option (List Bool)
  | 0, rest => if rest == stop then some [] else none
  | n+1, a :: b :: rest =>
    if a == b then none else (unpairs n rest).map (b :: ·)
  | _, _ => none

def decode (width : Nat) : List Bool → Option Nat
  | false :: true :: rest =>
    if width = 8 ∨ width = 16 ∨ width = 24 then
      (unpairs width rest).map value
    else none
  | _ => none

theorem unpairs_pairs (bs : List Bool) :
    unpairs bs.length (pairs bs ++ stop) = some bs := by
  induction bs with
  | nil => simp [pairs, unpairs]
  | cons b bs ih => cases b <;> simp [pairs, unpairs, ih]

theorem bits_length (n x : Nat) : (bits n x).length = n := by
  induction n generalizing x with
  | zero => rfl
  | succ n ih => simp [bits, ih]

/-- All valid 8-, 16- and 24-bit frames round-trip, including start and stop. -/
theorem roundTrip (f : Frame) : decode f.width (encode f) = some f.data := by
  have h := unpairs_pairs (bits f.width f.data)
  rw [bits_length] at h
  simp [encode, decode, f.valid, h, value_bits _ _ f.bound]

end OpenDALI
