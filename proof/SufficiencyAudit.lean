-- Appended to Sufficiency.lean. Run this same checked program on the table.
open Sufficiency

theorem finite_audit (t : List Row) :
    (scan t = none ↔ ∀ a ∈ t, ∀ b ∈ t, a.code = b.code → a.answers = b.answers) ∧
    (∀ a b, scan t = some (a,b) → a ∈ t ∧ b ∈ t ∧ a.code = b.code ∧
      a.answers[question a.answers b.answers]? ≠ b.answers[question a.answers b.answers]?) :=
  ⟨exact_result t, witness t⟩

def parseRow (line : String) : IO Row :=
  match line.splitOn " " with
  | i :: c :: y :: ys => return ⟨i, c, y :: ys⟩
  | _ => throw (IO.userError "Malformed row")

def runTable (path : String) : IO Unit := do
  let start ← IO.monoNanosNow
  let rows ← (← IO.FS.lines path).toList.mapM parseRow
  if rows.isEmpty then throw (IO.userError "Empty experiment")
  let ready ← IO.monoNanosNow
  let work := workload rows
  let verdict := match search work with
    | none => "YES"
    | some (a,b) => s!"NO {a.label} {b.label} {question a.answers b.answers}"
  let count := work.length
  let stop ← IO.monoNanosNow
  IO.println s!"{path} {rows.length} {count} {ready - start} {stop - ready} {verdict}"

def main (paths : List String) : IO Unit := do
  if paths.isEmpty then throw (IO.userError "Missing experiment")
  paths.forM runTable

#print axioms Sufficiency.work_size
#print axioms Sufficiency.factor
#print axioms Sufficiency.table_factor
#print axioms finite_audit
#print axioms Sufficiency.in_family
#print axioms Sufficiency.relabel
#print axioms Sufficiency.order
#print axioms Sufficiency.duplicate
#print axioms Sufficiency.empty
#print axioms Sufficiency.scan
#print axioms Sufficiency.question
#print axioms main
