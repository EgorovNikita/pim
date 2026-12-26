-- Appended to Head.lean. R1.3–5 after routing, folding and graph checks.
namespace Replay

abbrev Refs := List String

-- Tags and strings preserve exact typed values as opaque tokens.
inductive Kind where
  | decision | proposal | observation (target : String)
  deriving DecidableEq

structure Record where
  kind : Kind
  effective : Nat
  recorded : Nat
  qualified : Bool
  env : Option String
  parent : Option String
  untilTime : Option Nat
  derived : Bool
  source : String
  body : Option String
  value : Option String
  reason : Option String
  outcome : String

structure View where
  get : String → Record
  asOf : Nat
  knownAt : Nat
  env : String

variable (v : View) (xs : Refs)

def visible := xs.filter fun i =>
  decide ((v.get i).effective ≤ v.asOf ∧ (v.get i).recorded ≤ v.knownAt)

def missing := (visible v xs).any fun i =>
  decide ((v.get i).kind = .decision) && !(v.get i).qualified

theorem missing_exact : missing v xs = true ↔
    ∃ i ∈ xs, (v.get i).effective ≤ v.asOf ∧ (v.get i).recorded ≤ v.knownAt ∧
      (v.get i).kind = .decision ∧ (v.get i).qualified = false := by
  simp [missing, visible, List.any_eq_true, and_assoc, and_left_comm, and_comm]

def eligible := (visible v xs).filter fun i =>
  decide ((v.get i).kind = .decision ∧ (v.get i).qualified = true ∧
          ((v.get i).env = none ∨ (v.get i).env = some v.env))

def parent : Head.Parent := fun i => (v.get i).parent

def candidates (h : String) := (visible v xs).filter fun i =>
  decide ((v.get i).kind = .observation h ∧
          ((v.get i).env = none ∨ (v.get i).env = some v.env))

theorem eligible_exact (i : String) : i ∈ eligible v xs ↔
    i ∈ xs ∧ (v.get i).effective ≤ v.asOf ∧ (v.get i).recorded ≤ v.knownAt ∧
    (v.get i).kind = .decision ∧ (v.get i).qualified = true ∧
    ((v.get i).env = none ∨ (v.get i).env = some v.env) := by
  simp [eligible, visible, and_assoc, and_left_comm, and_comm]

theorem candidate_exact (h i : String) : i ∈ candidates v xs h ↔
    i ∈ xs ∧ (v.get i).kind = .observation h ∧
    (v.get i).effective ≤ v.asOf ∧ (v.get i).recorded ≤ v.knownAt ∧
    ((v.get i).env = none ∨ (v.get i).env = some v.env) := by
  simp [candidates, visible, and_assoc, and_left_comm, and_comm]

def top (f : String → Nat) (s : Refs) : Refs :=
  let m := (s.map f).max?
  s.filter fun i => m == some (f i)

theorem top_exact (f : String → Nat) (s : Refs) (i : String) :
    i ∈ top f s ↔ i ∈ s ∧ ∀ j ∈ s, f j ≤ f i := by
  simp only [top, List.mem_filter, beq_iff_eq, List.max?_eq_some_iff]
  constructor
  · exact fun ⟨hi, _, bound⟩ => ⟨hi, fun _ hj => bound _ (List.mem_map_of_mem hj)⟩
  · rintro ⟨hi, bound⟩
    refine ⟨hi, List.mem_map_of_mem hi, ?_⟩
    intro x hx
    obtain ⟨j, hj, rfl⟩ := List.mem_map.mp hx
    exact bound j hj

theorem top_empty (f : String → Nat) (s : Refs) :
    top f s = [] ↔ s = [] := by
  constructor
  · intro empty
    cases e : (s.map f).max? with
    | none => simpa using List.max?_eq_none_iff.mp e
    | some m =>
      obtain ⟨j, hj, he⟩ := List.mem_map.mp (List.max?_eq_some_iff.mp e).1
      have h : j ∈ top f s := by simp [top, hj, he, e]
      simp [empty] at h
  · rintro rfl; simp [top]

def leaders (h : String) :=
  top (fun i => (v.get i).recorded)
    (top (fun i => (v.get i).effective) (candidates v xs h))

def Maximal (h i : String) :=
  i ∈ candidates v xs h ∧ ∀ j ∈ candidates v xs h,
    (v.get j).effective < (v.get i).effective ∨
    ((v.get j).effective = (v.get i).effective ∧ (v.get j).recorded ≤ (v.get i).recorded)

theorem leaders_exact (h i : String) : i ∈ leaders v xs h ↔ Maximal v xs h i := by
  simp only [leaders, top_exact, Maximal]
  constructor
  · rintro ⟨⟨hi, eff⟩, recd⟩
    refine ⟨hi, fun j hj => ?_⟩
    rcases Nat.lt_or_eq_of_le (eff j hj) with lt | eq
    · exact .inl lt
    · exact .inr ⟨eq, recd j ⟨hj, fun k hk => eq.symm ▸ eff k hk⟩⟩
  · rintro ⟨hi, bound⟩
    refine ⟨⟨hi, fun j hj => ?_⟩, ?_⟩
    · rcases bound j hj with lt | ⟨eq, _⟩ <;> omega
    · rintro j ⟨hj, eff⟩
      have := eff i hi
      rcases bound j hj with lt | ⟨_, le⟩ <;> omega

theorem absent (h : String) : leaders v xs h = [] ↔ candidates v xs h = [] := by
  simp only [leaders, top_empty]

theorem top_perm (f : String → Nat) {s t : Refs} (p : s.Perm t) :
    (top f s).Perm (top f t) := by
  have eq : (s.map f).max? = (t.map f).max? := by
    cases e : (s.map f).max? with
    | none =>
      have hs : s = [] := by simpa using List.max?_eq_none_iff.mp e
      subst s
      simp [p.symm.eq_nil]
    | some m =>
      obtain ⟨hm, le⟩ := List.max?_eq_some_iff.mp e
      exact (List.max?_eq_some_iff.mpr ⟨(p.map f).mem_iff.mp hm,
        fun _ h => le _ ((p.map f).mem_iff.mpr h)⟩).symm
  unfold top
  rw [eq]
  exact p.filter _


inductive Finding where
  | absent | incomplete | ambiguous | denied | use (i : String)
  deriving DecidableEq

def one : Refs → Option String
  | [i] => some i
  | _ => none

theorem one_iff (s : Refs) (i : String) : one s = some i ↔ s = [i] := by
  match s with
  | [] | [_] | _ :: _ :: _ => simp [one]

theorem one_perm {s t : Refs} (p : s.Perm t) : one s = one t := by
  cases hs : one s with
  | some i =>
    rw [← (one_iff t i).mpr (p.symm.trans (List.Perm.of_eq ((one_iff s i).mp hs))).eq_singleton]
  | none =>
    cases ht : one t with
    | none => rfl
    | some i =>
      have e := (p.trans (List.Perm.of_eq ((one_iff t i).mp ht))).eq_singleton
      simp [e, one] at hs

theorem any_perm {s t : Refs} (p : s.Perm t) (f : String → Bool) : s.any f = t.any f := by
  rw [Bool.eq_iff_iff]
  simp only [List.any_eq_true, p.mem_iff]

variable (hidden : String → Bool)

def uncertain (i : String) := (v.get i).env.isNone

def classify (s : Refs) : Finding :=
  if s.isEmpty then .absent
  else if s.any (uncertain v) then .incomplete
  else match one s with
    | none => .ambiguous
    | some i => if hidden i then .denied else .use i

def finding (h : String) := classify v hidden (leaders v xs h)

theorem selected (h i : String) : finding v xs hidden h = .use i ↔
    leaders v xs h = [i] ∧ (v.get i).env ≠ none ∧ hidden i = false := by
  unfold finding classify
  constructor
  · split
    · simp
    · split
      · simp
      · cases he : one (leaders v xs h) with
        | none => simp
        | some j =>
          have eq := (one_iff _ _).mp he
          by_cases access : hidden j = true
          · simp [access]
          · simp [access]
            intro e
            subst j
            simp_all [uncertain]
  · rintro ⟨eq, known, access⟩
    simp [eq, one, uncertain, known, access]

theorem no_promotion (h i : String) (used : finding v xs hidden h = .use i) :
    Maximal v xs h i ∧ ∀ j, Maximal v xs h j → j = i := by
  have eq := ((selected v xs hidden h i).mp used).1
  simp only [← leaders_exact, eq, List.mem_singleton, forall_eq, and_self]

theorem tie (h i j : String) (mi : Maximal v xs h i) (mj : Maximal v xs h j)
    (ne : i ≠ j) (known : ∀ k, Maximal v xs h k → (v.get k).env ≠ none) :
    finding v xs hidden h = .ambiguous := by
  have ai := (leaders_exact v xs h i).mpr mi
  have aj := (leaders_exact v xs h j).mpr mj
  have n : leaders v xs h ≠ [] := by intro e; simp [e] at ai
  have u : (leaders v xs h).any (uncertain v) = false := by
    apply List.any_eq_false.mpr
    intro k hk
    simpa [uncertain] using known k ((leaders_exact v xs h k).mp hk)
  have many : one (leaders v xs h) = none := by
    cases e : one (leaders v xs h) with
    | none => rfl
    | some x =>
      have eq := (one_iff _ _).mp e
      simp [eq] at ai aj
      exact False.elim (ne (ai.trans aj.symm))
  simp [finding, classify, n, u, many]

theorem finding_perm (h : String) {ys : Refs} (p : xs.Perm ys) :
    finding v xs hidden h = finding v ys hidden h := by
  have pc : (candidates v xs h).Perm (candidates v ys h) := (p.filter _).filter _
  have pl : (leaders v xs h).Perm (leaders v ys h) := top_perm _ (top_perm _ pc)
  have empty : leaders v xs h = [] ↔ leaders v ys h = [] := by
    rw [← List.length_eq_zero_iff, ← List.length_eq_zero_iff, pl.length_eq]
  simp only [finding, classify, List.isEmpty_iff, empty, any_perm pl, one_perm pl]


theorem refusal_order (h : String) :
    (finding v xs hidden h = .absent ↔ candidates v xs h = []) ∧
    (finding v xs hidden h = .incomplete ↔
      ∃ i, Maximal v xs h i ∧ (v.get i).env = none) ∧
    (finding v xs hidden h = .denied ↔
      ∃ i, leaders v xs h = [i] ∧ (v.get i).env ≠ none ∧ hidden i = true) ∧
    (finding v xs hidden h = .ambiguous ↔
      leaders v xs h ≠ [] ∧ (∀ i, Maximal v xs h i → (v.get i).env ≠ none) ∧
      ¬ ∃ i, leaders v xs h = [i]) := by
  simp only [← absent, ← leaders_exact, finding]
  match leaders v xs h with
  | [] => simp [classify]
  | [i] =>
    cases env : (v.get i).env <;> cases a : hidden i <;>
      simp [classify, one, uncertain, env, a]
  | i :: j :: t =>
    simp [classify, one, uncertain, List.any_eq_true]
    split <;> simp_all [Classical.or_iff_not_imp_left]

-- Nullability and trace are explicit parts of the public value.
structure Reply where
  status : String
  decision : Option String
  decisionSource : Option String
  body : Option String
  value : Option String
  reason : Option String
  implementation : String
  evidence : Option String
  evidenceSource : Option String
  trace : Refs
  issue : Option String

def blank (s : String) : Reply :=
  ⟨s, none, none, none, none, none, "unverified", none, none, [], some s⟩

def issue : Finding → Option String
  | .absent => some "absent"
  | .incomplete => some "incomplete"
  | .ambiguous => some "ambiguous"
  | .denied => some "denied"
  | .use _ => none

def base (h : String) (reason : Option String) : Reply :=
  let r := v.get h
  ⟨"confirmed", some h, some r.source, r.body, r.value, r.reason,
    "unverified", none, none, [h], reason⟩

def attach (h i : String) : Reply :=
  { base v h none with implementation := (v.get i).outcome,
                       evidence := some i, evidenceSource := some (v.get i).source,
                       trace := [h, i] }

def publish (h : String) (f : Finding) : Reply :=
  match f with
  | .use i => attach v h i
  | other => base v h (issue other)

def expired (h : String) : Bool :=
  !(v.get h).derived && (v.get h).untilTime.any fun t => decide (t ≤ v.asOf)

theorem expired_exact (h : String) : expired v h = true ↔
    (v.get h).derived = false ∧ ∃ t, (v.get h).untilTime = some t ∧ t ≤ v.asOf := by
  cases e : (v.get h).untilTime <;> simp [expired, e]

def finish : Head.Answer → Reply
  | .empty => blank "unknown"
  | .conflict => blank "conflict"
  | .head h =>
    if expired v h then blank "unknown"
    else if hidden h then blank "source_unavailable"
    else publish v h (finding v xs hidden h)

def choose := Head.program.eval (eligible v xs) (parent v)

def replay :=
  if missing v xs then blank "indeterminate"
  else finish v xs hidden (choose v xs)

def EvidenceSpec (h : String) : Finding → Prop
  | .absent => candidates v xs h = []
  | .incomplete => ∃ i, Maximal v xs h i ∧ (v.get i).env = none
  | .ambiguous => leaders v xs h ≠ [] ∧
      (∀ i, Maximal v xs h i → (v.get i).env ≠ none) ∧ ¬ ∃ i, leaders v xs h = [i]
  | .denied => ∃ i, leaders v xs h = [i] ∧ (v.get i).env ≠ none ∧ hidden i = true
  | .use i => leaders v xs h = [i] ∧ (v.get i).env ≠ none ∧ hidden i = false

theorem evidence_correct (h : String) (f : Finding) :
    finding v xs hidden h = f ↔ EvidenceSpec v xs hidden h f := by
  obtain ⟨a, b, d, c⟩ := refusal_order v xs hidden h
  cases f with
  | absent => exact a
  | incomplete => exact b
  | ambiguous => exact c
  | denied => exact d
  | use i => exact selected v xs hidden h i

def ResultSpec (r : Reply) : Head.Answer → Prop
  | .empty => r = blank "unknown"
  | .conflict => r = blank "conflict"
  | .head h =>
    if expired v h then r = blank "unknown"
    else if hidden h then r = blank "source_unavailable"
    else ∃ f, EvidenceSpec v xs hidden h f ∧ r = publish v h f

theorem finish_correct (a : Head.Answer) (r : Reply) :
    finish v xs hidden a = r ↔ ResultSpec v xs hidden r a := by
  cases a with
  | empty | conflict => exact eq_comm
  | head h =>
    simp only [finish, ResultSpec, ← evidence_correct]
    split
    · exact eq_comm
    · split
      · exact eq_comm
      · simp [eq_comm]

def Correct (r : Reply) : Prop :=
  if missing v xs then r = blank "indeterminate"
  else ∃ a, Head.Spec (eligible v xs) (parent v) a ∧ ResultSpec v xs hidden r a

variable (nd : (eligible v xs).Nodup) (dag : Head.Acyclic (eligible v xs) (parent v))
include nd dag

theorem correct (r : Reply) : replay v xs hidden = r ↔ Correct v xs hidden r := by
  unfold Correct replay
  split
  · exact eq_comm
  · simp [← Head.correct nd dag, ← finish_correct, choose]

theorem order {ys : Refs} (p : xs.Perm ys) : replay v xs hidden = replay v ys hidden := by
  have vis : (visible v xs).Perm (visible v ys) := p.filter _
  have elig : (eligible v xs).Perm (eligible v ys) := vis.filter _
  have m : missing v xs = missing v ys := any_perm vis _
  have head : choose v xs = choose v ys := Head.order nd dag elig
  unfold replay
  rw [m, head]
  cases choose v ys <;> simp only [finish, finding_perm v xs hidden _ p]

-- A public result is either completely blank or made only from the accessible
-- covering head and, if present, the sole accessible, fully qualified maximum.
def Authorized (r : Reply) : Prop :=
  (∃ s, r = ⟨s, none, none, none, none, none, "unverified", none, none, [], some s⟩ ∧
    s ∈ ["unknown", "conflict", "source_unavailable", "indeterminate"]) ∨ ∃ h,
    Head.Covers (eligible v xs) (parent v) h ∧ expired v h = false ∧ hidden h = false ∧
    ((∃ s, r = ⟨"confirmed", some h, some (v.get h).source, (v.get h).body,
      (v.get h).value, (v.get h).reason, "unverified", none, none, [h], some s⟩ ∧
      s ∈ ["absent", "incomplete", "ambiguous", "denied"]) ∨
     ∃ i, Maximal v xs h i ∧ (∀ j, Maximal v xs h j → j = i) ∧
       (v.get i).env ≠ none ∧ hidden i = false ∧
       r = ⟨"confirmed", some h, some (v.get h).source, (v.get h).body,
          (v.get h).value, (v.get h).reason, (v.get i).outcome, some i,
          some (v.get i).source, [h, i], none⟩)

theorem redaction : Authorized v xs hidden (replay v xs hidden) := by
  unfold replay
  split
  · exact .inl ⟨_, rfl, by decide⟩
  · cases e : choose v xs with
    | empty | conflict => exact .inl ⟨_, rfl, by decide⟩
    | head h =>
      have path := (Head.correct nd dag _).mp e
      simp only [finish]
      split
      · exact .inl ⟨_, rfl, by decide⟩
      · split
        · exact .inl ⟨_, rfl, by decide⟩
        · refine .inr ⟨h, path, by simp_all, by simp_all, ?_⟩
          cases f : finding v xs hidden h with
          | use i =>
            obtain ⟨m, unique⟩ := no_promotion v xs hidden h i f
            obtain ⟨_, known, access⟩ := (selected v xs hidden h i).mp f
            exact .inr ⟨i, m, unique, known, access, rfl⟩
          | _ => exact .inl ⟨_, rfl, by decide⟩

end Replay
