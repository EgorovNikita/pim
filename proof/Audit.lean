-- Appended to Head.lean by check.py. Fix the claims and the emitted program.
open Head

theorem audited (i : List String) (p : Parent) (nd : i.Nodup) (dag : Acyclic i p) :
    (∀ s : Refs, (s.eval i p).Nodup) ∧
    ((∃ h, Covers i p h) ↔ parents i p ⊆ i ∧ (diff i (parents i p)).length = 1) ∧
    (∀ x y, Covers i p x → Covers i p y → x = y) ∧
    (∀ a, program.eval i p = a ↔ Spec i p a) ∧
    (∀ j, i.Perm j → program.eval i p = program.eval j p) :=
  ⟨distinct_values nd, cardinality nd dag, fun _ _ => unique nd, correct nd dag,
   fun _ => order nd dag⟩

-- A gap has one apparent head. Closure is essential even on this DAG.
example : Acyclic ["a/b/1"] (fun _ => some "a/b/0") := by
  apply ranked (fun _ => 0)
  simp

example : program.eval ["a/b/1"] (fun _ => some "a/b/0") = .conflict := by decide

-- Neither a fork nor competing roots are excluded by the domain.
example : Acyclic ["r", "x", "y", "q"]
    (fun s => if s = "x" ∨ s = "y" then some "r" else none) := by
  apply ranked (fun s => if s = "r" then 0 else 1)
  simp

#print axioms audited
#print axioms Head.ranked
#print axioms Head.program
#print axioms Head.Code.eval
#print axioms Head.compile

def main : IO Unit := IO.FS.writeFile "kernel.py" (Head.compile Head.program)
