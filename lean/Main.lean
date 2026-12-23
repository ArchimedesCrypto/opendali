import OpenDALI
open OpenDALI

def bounded (n bound : Nat) : Option (Fin bound) :=
  if h : n < bound then some ⟨n, h⟩ else none

def parseTarget (kind : String) (n : Nat) : Option Target := do
  match kind with
  | "short" => return .short (← bounded n 64)
  | "group" => return .group (← bounded n 32)
  | "broadcast" => return .broadcast
  | "unaddressed" => return .unaddressed
  | _ => none

def make (op kind : String) (n a b : Nat) : Option Frame := do
  match op with
  | "special" => special (← bounded a 256) (← bounded b 256)
  | "reply" => raw 8 a
  | "level" => (← parseTarget kind n).level (← bounded a 255)
  | "command" => (← parseTarget kind n).command (← bounded a 256)
  | "scene" => (← parseTarget kind n).scene (← bounded a 16)
  | "device" => (← parseTarget kind n).device (← bounded a 256) (← bounded b 256)
  | _ => none

def hex (f : Frame) : String :=
  String.mk (((List.range (f.width / 4)).reverse).map fun i =>
    "0123456789ABCDEF".toList[(f.data / 16^i) % 16]!)

def checkLine (line : String) : Option Bool := do
  let [op, kind, n, a, b, word, wave] := line.trim.splitOn " " | none
  let f ← make op kind (← n.toNat?) (← a.toNat?) (← b.toNat?)
  let samples := encode f
  return hex f == word && String.mk (samples.map (fun x => if x then '1' else '0')) == wave
    && decode f.width samples == some f.data

def main (args : List String) : IO Unit := do
  let path := args.headD "../tests/vectors.txt"
  let lines ← IO.FS.lines path
  if lines.isEmpty then throw (IO.userError "missing test vectors")
  for line in lines do
    if checkLine line != some true then throw (IO.userError s!"failed {line}")
  IO.println s!"Checked {lines.size} DALI vectors"
