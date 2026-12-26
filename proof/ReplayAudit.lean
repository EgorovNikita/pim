-- Fixed ASCII transport for differential verification only.
open Replay

def optToken (s : String) : Option String := if s = "-" then none else some s

def natural (s : String) : IO Nat := do
  let some n := s.toNat? | throw (IO.userError "Malformed date")
  return n

def row (line : String) : IO (String × Record) := do
  let [i, k, e, r, qualified, env, prev, u, derived, src, body, value, reason, outcome] :=
    line.splitOn " " | throw (IO.userError "Malformed record")
  let kind := if k = "decision" then Kind.decision else if k = "proposal" then
    Kind.proposal else Kind.observation k
  let endTime ← (optToken u).mapM natural
  return (i, ⟨kind, ← natural e, ← natural r, qualified == "1", optToken env,
    optToken prev, endTime, derived == "1", src, optToken body, optToken value,
    optToken reason, outcome⟩)

def refs (s : Refs) := String.intercalate "," s

def render (r : Reply) : String :=
  String.intercalate "|" [r.status, r.decision.getD "-", r.decisionSource.getD "-",
    r.body.getD "-", r.value.getD "-", r.reason.getD "-", r.implementation,
    r.evidence.getD "-", r.evidenceSource.getD "-", refs r.trace, r.issue.getD "-"]

def inspectView (v : View) (xs : Refs) (hidden : String → Bool) : String :=
  let stages := if missing v xs then ["-", "-", "-", "-"]
    else
      let es := refs (eligible v xs)
      match choose v xs with
      | .empty => [es, "unknown", "-", "-"]
      | .conflict => [es, "conflict", "-", "-"]
      | .head h =>
        if expired v h || hidden h then [es, h, "-", "-"]
        else [es, h, refs (candidates v xs h), refs (leaders v xs h)]
  String.intercalate "|" ([refs (visible v xs)] ++ stages ++ [render (replay v xs hidden)])

def main : IO Unit := do
  let lines ← IO.FS.lines "requests"
  if lines.isEmpty then throw (IO.userError "No cases")
  for line in lines do
    let query :: records := line.splitOn "|" | throw (IO.userError "Missing query")
    let [label, asOf, knownAt, env, denied] := query.splitOn " " |
      throw (IO.userError "Malformed query")
    let rows ← records.mapM row
    let get := fun i => (rows.lookup i).getD
      ⟨.proposal, 0, 0, false, none, none, none, false, "-", none, none, none, "-"⟩
    let v : View := ⟨get, ← natural asOf, ← natural knownAt, env⟩
    let hidden := (denied.splitOn ",").contains
    IO.println (label ++ "|" ++ inspectView v (rows.map Prod.fst) hidden)

#print axioms Replay.eligible_exact
#print axioms Replay.missing_exact
#print axioms Replay.candidate_exact
#print axioms Replay.leaders_exact
#print axioms Replay.absent
#print axioms Replay.refusal_order
#print axioms Replay.selected
#print axioms Replay.no_promotion
#print axioms Replay.tie
#print axioms Replay.expired_exact
#print axioms Replay.correct
#print axioms Replay.order
#print axioms Replay.redaction
#print axioms Replay.replay
#print axioms main
