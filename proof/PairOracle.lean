-- Small benchmark control only. Keep the same parser, search, output and clock.
open Sufficiency

def oracleRow (line : String) : IO Row :=
  match line.splitOn " " with
  | i :: c :: y :: ys => return ⟨i, c, y :: ys⟩
  | _ => throw (IO.userError "Malformed row")

def main : IO Unit := do
  let start ← IO.monoNanosNow
  let rows ← (← IO.FS.lines "table").toList.mapM oracleRow
  if rows.isEmpty || rows.length > 320 then throw (IO.userError "Small tables only")
  let ready ← IO.monoNanosNow
  let work := rows.flatMap fun a => rows.map fun b => (a, b)
  let verdict := match search work with
    | none => "YES"
    | some (a,b) => s!"NO {a.label} {b.label} {question a.answers b.answers}"
  let count := work.length
  let stop ← IO.monoNanosNow
  IO.println s!"table {rows.length} {count} {ready - start} {stop - ready} {verdict}"

#print axioms main
