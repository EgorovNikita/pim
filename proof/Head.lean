import Std

/- Decision Memory 0.1, R1.4 and D2. Strings are opaque identities.
   A list with Nodup presents a finite selection in arbitrary order. -/
namespace Head

abbrev Parent := String → Option String

-- Each step names the next ref. The final predecessor must be absent.
def Follows (p : Parent) : List String → Prop
  | [] => True
  | x :: tail => p x = tail.head? ∧ Follows p tail

def Covers (i : List String) (p : Parent) (x : String) : Prop :=
  ∃ tail, (x :: tail).Perm i ∧ Follows p (x :: tail)

inductive Answer where
  | empty
  | head (x : String)
  | conflict
  deriving Repr, DecidableEq

def Spec (i : List String) (p : Parent) : Answer → Prop
  | .empty => i = []
  | .head x => Covers i p x
  | .conflict => i ≠ [] ∧ ¬ ∃ x, Covers i p x

-- Standard finite DAG characterization: each nonempty induced subgraph
-- has a vertex with no incoming edge from that subgraph.
def Acyclic (i : List String) (p : Parent) : Prop :=
  ∀ s : List String, s ⊆ i → s ≠ [] →
    ∃ x ∈ s, ∀ y ∈ s, p y ≠ some x

-- A topological rank on the full graph restricts to every selection.
theorem ranked {i : List String} {p : Parent} (rank : String → Nat)
    (decreases : ∀ y ∈ i, ∀ x ∈ i, p y = some x → rank x < rank y) :
    Acyclic i p := by
  intro s sub nonempty
  cases h : (s.map rank).max? with
  | none => simp [nonempty] at h
  | some n =>
    obtain ⟨mem, upper⟩ := List.max?_eq_some_iff.mp h
    obtain ⟨x, hx, rfl⟩ := List.mem_map.mp mem
    refine ⟨x, hx, ?_⟩
    intro y hy edge
    exact Nat.not_lt_of_ge (upper (rank y) (List.mem_map.mpr ⟨y, hy, rfl⟩))
      (decreases y (sub hy) x (sub hx) edge)

def distinct : List String → List String
  | [] => []
  | x :: xs => if x ∈ xs then distinct xs else x :: distinct xs

@[simp] theorem mem_distinct {x : String} {xs : List String} :
    x ∈ distinct xs ↔ x ∈ xs := by
  induction xs with
  | nil => simp [distinct]
  | cons y ys ih =>
    rw [distinct]
    split
    · rw [ih, List.mem_cons]
      exact ⟨Or.inr, fun h => h.elim (fun eq => eq.symm ▸ ‹y ∈ ys›) id⟩
    · simp [ih]

theorem nodup_distinct (xs : List String) : (distinct xs).Nodup := by
  induction xs with
  | nil => simp [distinct]
  | cons y ys ih =>
    rw [distinct]
    split <;> simp_all

def parents (i : List String) (p : Parent) : List String :=
  distinct (i.filterMap p)

def diff (s t : List String) := s.filter fun x => !(t.contains x)

theorem mem_parents {i : List String} {p : Parent} {x : String} :
    x ∈ parents i p ↔ ∃ y ∈ i, p y = some x := by
  simp [parents]

theorem mem_diff {s t : List String} {x : String} :
    x ∈ diff s t ↔ x ∈ s ∧ x ∉ t := by
  simp [diff]

-- A covering path has exactly its tail as the predecessor list.
theorem follows_tail {p : Parent} {x : String} {t : List String}
    (h : Follows p (x :: t)) : (x :: t).filterMap p = t := by
  induction t generalizing x with
  | nil => simp [Follows] at h; simp [h]
  | cons y ys ih =>
    obtain ⟨step, rest⟩ := h
    simp [step, ih rest]

variable {i : List String} {p : Parent} {x : String}

theorem necessary (nd : i.Nodup) (h : Covers i p x) :
    parents i p ⊆ i ∧ diff i (parents i p) = [x] := by
  obtain ⟨tail, perm, path⟩ := h
  have fromPath := perm.symm.filterMap p
  rw [follows_tail path] at fromPath
  have mem (y : String) : y ∈ parents i p ↔ y ∈ tail := by
    simpa [parents] using fromPath.mem_iff (a := y)
  have fresh := (List.nodup_cons.mp (perm.symm.nodup nd)).1
  constructor
  · intro y hy
    exact perm.mem_iff.mp (List.mem_cons_of_mem _ ((mem y).mp hy))
  · unfold diff
    have dropped : tail.filter (fun y => !(parents i p).contains y) = [] := by
      apply List.eq_nil_iff_forall_not_mem.mpr
      intro y
      simp [mem]
    have kept : x ∉ parents i p := by simpa [mem]
    have e := perm.symm.filter (fun y => !(parents i p).contains y)
    rw [List.filter_cons, dropped] at e
    simpa [kept] using e

-- Remove one source. Every source in the remainder must be the one
-- predecessor named by the removed vertex, so induction gives a path.
theorem build (fuel : Nat) (bound : i.length ≤ fuel) (nd : i.Nodup) (dag : Acyclic i p)
    (closed : parents i p ⊆ i) (hx : x ∈ i) (free : x ∉ parents i p)
    (only : ∀ y ∈ i, y ∉ parents i p → y = x) : Covers i p x := by
  induction fuel generalizing i x with
  | zero =>
    have : i = [] := by simpa using bound
    simp [this] at hx
  | succ n ih =>
    let s := i.erase x
    have perm : i.Perm (x :: s) := List.perm_cons_erase hx
    obtain ⟨outside, smallerNd⟩ := List.nodup_cons.mp (perm.nodup nd)
    have sub : s ⊆ i := List.erase_subset
    have smaller : s.length ≤ n := by
      rw [perm.length_eq, List.length_cons] at bound
      exact Nat.le_of_succ_le_succ bound
    have stay : parents i p ⊆ s := by
      intro y hy
      rcases List.mem_cons.mp (perm.mem_iff.mp (closed hy)) with rfl | m
      · exact False.elim (free hy)
      · exact m
    by_cases empty : s = []
    · refine ⟨[], by simpa [empty] using perm.symm, ?_⟩
      cases h : p x with
      | none => simp [Follows, h]
      | some y =>
        have := stay (mem_parents.mpr ⟨x, hx, h⟩)
        simp [empty] at this
    obtain ⟨z, hz, noEdge⟩ := dag s sub empty
    have source : z ∉ parents s p := by
      rintro h
      obtain ⟨y, hy, edge⟩ := mem_parents.mp h
      exact noEdge y hy edge
    have transfer (y : String) (hy : y ∈ s) (fresh : y ∉ parents s p) :
        p x = some y := by
      have hyi := sub hy
      have incoming : y ∈ parents i p := by
        by_cases present : y ∈ parents i p
        · exact present
        · exact False.elim (outside ((only y hyi present) ▸ hy))
      obtain ⟨w, hw, edge⟩ := mem_parents.mp incoming
      rcases List.mem_cons.mp (perm.mem_iff.mp hw) with rfl | m
      · exact edge
      · exact False.elim (fresh (mem_parents.mpr ⟨w, m, edge⟩))
    have step := transfer z hz source
    have smallerDag : Acyclic s p := fun t ht => dag t (List.Subset.trans ht sub)
    have smallerClosed : parents s p ⊆ s := by
      intro y hy
      obtain ⟨w, hw, edge⟩ := mem_parents.mp hy
      exact stay (mem_parents.mpr ⟨w, sub hw, edge⟩)
    have unique (y : String) (hy : y ∈ s) (fresh : y ∉ parents s p) : y = z :=
      Option.some.inj ((transfer y hy fresh).symm.trans step)
    obtain ⟨tail, hyp, path⟩ := ih smaller smallerNd smallerDag smallerClosed hz source unique
    exact ⟨z :: tail, (hyp.cons x).trans perm.symm, step, path⟩

theorem criterion (nd : i.Nodup) (dag : Acyclic i p) :
    Covers i p x ↔ parents i p ⊆ i ∧ diff i (parents i p) = [x] := by
  refine ⟨necessary nd, ?_⟩
  rintro ⟨closed, singleton⟩
  have member : x ∈ diff i (parents i p) := by simp [singleton]
  obtain ⟨hx, free⟩ := mem_diff.mp member
  apply build i.length (Nat.le_refl _) nd dag closed hx free
  intro y hy source
  have m : y ∈ diff i (parents i p) := mem_diff.mpr ⟨hy, source⟩
  simpa [singleton] using m

theorem cardinality (nd : i.Nodup) (dag : Acyclic i p) :
    (∃ h, Covers i p h) ↔ parents i p ⊆ i ∧ (diff i (parents i p)).length = 1 := by
  constructor
  · rintro ⟨h, path⟩
    obtain ⟨closed, eq⟩ := necessary nd path
    exact ⟨closed, by simp [eq]⟩
  · rintro ⟨closed, one⟩
    obtain ⟨h, eq⟩ := List.length_eq_one_iff.mp one
    exact ⟨h, (criterion nd dag).mpr ⟨closed, eq⟩⟩

theorem unique (nd : i.Nodup) {y : String}
    (a : Covers i p x) (b : Covers i p y) : x = y := by
  have eq := (necessary nd a).2.symm.trans (necessary nd b).2
  simpa using eq

-- Executable language. A finite set is represented by distinct strings.
inductive Refs where
  | selected
  | predecessors
  | difference (s t : Refs)

def Refs.eval (i : List String) (p : Parent) : Refs → List String
  | .selected => i
  | .predecessors => parents i p
  | .difference s t => diff (s.eval i p) (t.eval i p)

theorem distinct_values (nd : i.Nodup) (s : Refs) : (s.eval i p).Nodup := by
  induction s with
  | selected => exact nd
  | predecessors => exact nodup_distinct _
  | difference s t ih _ => exact ih.sublist (List.filter_sublist)

inductive Code where
  | whenEmpty (s : Refs) (yes no : Code)
  | whenSubset (s t : Refs) (yes no : Code)
  | singleton (s : Refs)
  | empty
  | conflict

def pick : List String → Answer
  | [h] => .head h
  | _ => .conflict

def Code.eval (i : List String) (p : Parent) : Code → Answer
  | .whenEmpty s yes no => if s.eval i p = [] then yes.eval i p else no.eval i p
  | .whenSubset s t yes no =>
      if (s.eval i p).all (t.eval i p).contains then yes.eval i p else no.eval i p
  | .singleton s => pick (s.eval i p)
  | .empty => .empty
  | .conflict => .conflict

def program : Code :=
  .whenEmpty .selected .empty
    (.whenSubset .predecessors .selected
      (.singleton (.difference .selected .predecessors))
      .conflict)

theorem picked {s : List String} : pick s = .head x ↔ s = [x] := by
  cases s with
  | nil => simp [pick]
  | cons y ys => cases ys <;> simp [pick]

theorem neverEmpty {s : List String} : pick s ≠ .empty := by
  cases s with
  | nil => simp [pick]
  | cons y ys => cases ys <;> simp [pick]

theorem all_iff_subset (s t : List String) : s.all t.contains = true ↔ s ⊆ t := by
  simp [List.all_eq_true, List.subset_def]

theorem empty_iff : program.eval i p = .empty ↔ i = [] := by
  simp only [program, Code.eval, Refs.eval]
  split <;> simp_all
  split <;> simp [neverEmpty]

theorem head_iff (nd : i.Nodup) (dag : Acyclic i p) :
    program.eval i p = .head x ↔ Covers i p x := by
  rw [criterion nd dag]
  simp only [program, Code.eval, Refs.eval, all_iff_subset]
  by_cases e : i = []
  · simp [e, diff]
  · simp only [if_neg e]
    split <;> simp_all [picked]

theorem correct (nd : i.Nodup) (dag : Acyclic i p) (a : Answer) :
    program.eval i p = a ↔ Spec i p a := by
  cases a with
  | empty => exact empty_iff
  | head h => exact head_iff nd dag
  | conflict =>
    simp only [Spec, ne_eq, ← empty_iff (p := p), ← head_iff nd dag]
    cases program.eval i p <;> simp

theorem order {j : List String} (nd : i.Nodup) (dag : Acyclic i p)
    (perm : i.Perm j) : program.eval i p = program.eval j p := by
  have dj : Acyclic j p := fun s sub => dag s (fun _ m => perm.mem_iff.mpr (sub m))
  have paths (h : String) : Covers i p h ↔ Covers j p h := by
    constructor
    · rintro ⟨t, a, b⟩
      exact ⟨t, a.trans perm, b⟩
    · rintro ⟨t, a, b⟩
      exact ⟨t, a.trans perm.symm, b⟩
  have eq : i = [] ↔ j = [] := by
    rw [← List.length_eq_zero_iff, ← List.length_eq_zero_iff, perm.length_eq]
  have same (a : Answer) : Spec i p a ↔ Spec j p a := by
    cases a <;> simp only [Spec, ne_eq, paths, eq]
  apply (correct nd dag _).mpr
  exact (same _).mpr ((correct (perm.nodup nd) dj _).mp rfl)

-- Trusted syntax-directed translation. No record fields or user text
-- become source code. The only possible data operands are finite sets.
def Refs.python : Refs → String
  | .selected => "refs"
  | .predecessors => "parents"
  | .difference s t => "(" ++ s.python ++ " - " ++ t.python ++ ")"

def Code.python (pad : String) : Code → String
  | .whenEmpty s yes no =>
      pad ++ "if not " ++ s.python ++ ":\n" ++ yes.python (pad ++ "    ") ++ no.python pad
  | .whenSubset s t yes no =>
      pad ++ "if " ++ s.python ++ " <= " ++ t.python ++ ":\n" ++
      yes.python (pad ++ "    ") ++ no.python pad
  | .singleton s =>
      pad ++ "candidates = " ++ s.python ++ "\n" ++
      pad ++ "if len(candidates) == 1:\n" ++
      pad ++ "    return True, next(iter(candidates))\n" ++
      pad ++ "return False, None\n"
  | .empty => pad ++ "return True, None\n"
  | .conflict => pad ++ "return False, None\n"

def compile (code : Code) :=
  "# Generated by proof/Head.lean. See docs/HEAD.md.\n\n\n" ++
  "def decide(predecessor):\n" ++
  "    refs = set(predecessor)\n" ++
  "    parents = {p for p in predecessor.values() if p is not None}\n" ++
  code.python "    "

end Head
