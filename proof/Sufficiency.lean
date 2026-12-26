import Std
/- L4.3. Histories need no decidable equality. Restrict the decoder's
   domain to actual codes, so even an empty answer type is allowed. -/
namespace Sufficiency

variable {H C Y : Type}

abbrev Image (code : H → C) := {c : C // ∃ h, code h = c}

def encode (code : H → C) (h : H) : Image code := ⟨code h, h, rfl⟩

theorem factor (code : H → C) (answer : H → Y) :
    (∃ d : Image code → Y, ∀ h, d (encode code h) = answer h) ↔
      ∀ a b, code a = code b → answer a = answer b := by
  constructor
  · rintro ⟨d, law⟩ a b same
    exact (law a).symm.trans ((congrArg d (Subtype.ext same)).trans (law b))
  · intro same
    refine ⟨fun c => answer (Classical.choose c.property), fun h => ?_⟩
    exact same _ h (Classical.choose_spec (encode code h).property)

-- The labels identify input positions for the IO adapter. The test
-- itself compares only codes and vectors, even for repeated rows.
structure Row where
  label : String
  code : String
  answers : List String

abbrev Pair := Row × Row

def Constant (t : List Row) : Prop :=
  ∀ a ∈ t, ∀ b ∈ t, a.code = b.code → a.answers = b.answers

theorem table_factor (t : List Row) :
    (∃ d : Image (fun x : {r // r ∈ t} => x.val.code) → List String,
      ∀ x : {r // r ∈ t}, d (encode (fun y => y.val.code) x) = x.val.answers) ↔
      Constant t := by
  rw [factor (fun x : {r // r ∈ t} => x.val.code) (fun x => x.val.answers)]
  exact ⟨fun f a ha b hb => f ⟨a, ha⟩ ⟨b, hb⟩, fun f a b => f _ a.property _ b.property⟩

def before (a b : Row) : Bool := decide (a.code ≤ b.code)

def sorted (t : List Row) := t.mergeSort before

theorem sorted_perm (t : List Row) : (sorted t).Perm t :=
  List.mergeSort_perm _ _

theorem monotone (t : List Row) :
    (sorted t).Pairwise (fun a b => a.code ≤ b.code) := by
  have h := List.sorted_mergeSort (le := before)
    (by intro a b c; simp [before]; exact String.le_trans)
    (by intro a b; simpa [before] using String.le_total a.code b.code) t
  simpa [sorted, before] using h

def adjacent (t : List Row) := t.zip t.tail

def different (p : Pair) : Bool :=
  p.1.code == p.2.code && p.1.answers != p.2.answers

def workload (t : List Row) := adjacent (sorted t)

def search (w : List Pair) := w.find? different

def scan (t : List Row) := search (workload t)

theorem work_size (t : List Row) : (workload t).length = t.length - 1 := by
  simp [workload, adjacent, sorted]

theorem membership (t : List Row) (a b : Row) (h : (a,b) ∈ adjacent (sorted t)) :
    a ∈ t ∧ b ∈ t :=
  ⟨(sorted_perm t).mem_iff.mp ((List.of_mem_zip h).1),
   (sorted_perm t).mem_iff.mp (List.mem_of_mem_tail ((List.of_mem_zip h).2))⟩

theorem test (a b : Row) :
    different (a, b) = true ↔ a.code = b.code ∧ a.answers ≠ b.answers := by
  simp [different]

theorem local_to_global (t : List Row)
    (mono : t.Pairwise (fun a b => a.code ≤ b.code))
    (ok : ∀ p ∈ adjacent t, different p ≠ true) : Constant t := by
  induction t with
  | nil => simp [Constant]
  | cons a t ih =>
    cases t with
    | nil => simp [Constant]
    | cons b t =>
      obtain ⟨first, rest⟩ := List.pairwise_cons.mp mono
      have tailOK := ih rest (fun p hp => ok p (List.mem_cons_of_mem _ hp))
      have step (x : Row) (hx : x ∈ b :: t) (same : a.code = x.code) :
          a.answers = x.answers := by
        have bx : b.code ≤ x.code := by
          rcases List.mem_cons.mp hx with e | hx
          · simp [e]
          · exact (List.pairwise_cons.mp rest).1 _ hx
        have ab := String.le_antisymm (first b (by simp)) (same.symm ▸ bx : b.code ≤ a.code)
        have eq : a.answers = b.answers := by
          apply Classical.byContradiction
          exact fun ne => ok (a,b) (by simp [adjacent]) ((test a b).mpr ⟨ab, ne⟩)
        exact eq.trans (tailOK b (by simp) x hx (ab.symm.trans same))
      intro x hx y hy same
      rcases List.mem_cons.mp hx with rfl | hx' <;>
        rcases List.mem_cons.mp hy with rfl | hy
      · rfl
      · exact step _ hy same
      · exact (step _ hx' same.symm).symm
      · exact tailOK _ hx' _ hy same

theorem exact_result (t : List Row) : scan t = none ↔ Constant t := by
  rw [scan, search, workload, List.find?_eq_none]
  constructor
  · intro h a ha b hb
    exact local_to_global _ (monotone t) h a ((sorted_perm t).mem_iff.mpr ha)
      b ((sorted_perm t).mem_iff.mpr hb)
  · rintro h ⟨a, b⟩ member bad
    obtain ⟨ha, hb⟩ := membership t a b member
    obtain ⟨same, neq⟩ := (test a b).mp bad
    exact neq (h a ha b hb same)


-- For unequal lengths the first missing entry is a distinction too.
-- The public experiment requires a common nonzero vector length.
def question : List String → List String → Nat
  | x :: xs, y :: ys => if x = y then question xs ys + 1 else 0
  | _, _ => 0

theorem separates (xs ys : List String) (ne : xs ≠ ys) :
    xs[question xs ys]? ≠ ys[question xs ys]? := by
  induction xs generalizing ys with
  | nil => cases ys <;> simp_all [question]
  | cons x xs ih =>
    cases ys with
    | nil => simp [question]
    | cons y ys =>
      by_cases h : x = y
      · subst y
        simpa [question] using ih ys (by simpa using ne)
      · simp [question, h]

theorem witness (t : List Row) (a b : Row) (h : scan t = some (a,b)) :
    a ∈ t ∧ b ∈ t ∧ a.code = b.code ∧
    a.answers[question a.answers b.answers]? ≠ b.answers[question a.answers b.answers]? := by
  obtain ⟨ha, hb⟩ := membership t a b (List.mem_of_find?_eq_some h)
  obtain ⟨same, neq⟩ := (test a b).mp (List.find?_some h)
  exact ⟨ha, hb, same, separates _ _ neq⟩

theorem in_family (t : List Row) (a b : Row) (h : scan t = some (a,b))
    (width : a.answers.length = b.answers.length) :
    question a.answers b.answers < a.answers.length := by
  apply Nat.lt_of_not_ge
  intro out
  apply (witness t a b h).2.2.2
  rw [List.getElem?_eq_none out, List.getElem?_eq_none (width ▸ out)]

-- Replacing row labels is harmless even when duplicate occurrences
-- have different labels. Only the support of (code, vector) matters.
def values (t : List Row) := t.map (fun x => (x.code, x.answers))

theorem transfer (s t : List Row) (h : values s ⊆ values t)
    (ok : Constant t) : Constant s := by
  intro a ha b hb same
  obtain ⟨x, hx, ex⟩ := List.mem_map.mp (h (List.mem_map_of_mem ha))
  obtain ⟨y, hy, ey⟩ := List.mem_map.mp (h (List.mem_map_of_mem hb))
  simp only [Prod.mk.injEq] at ex ey
  exact ex.2.symm.trans ((ok x hx y hy (ex.1.trans (same.trans ey.1.symm))).trans ey.2)

theorem relabel (s t : List Row) (h : ∀ a, a ∈ values s ↔ a ∈ values t) :
    scan s = none ↔ scan t = none := by
  rw [exact_result, exact_result]
  exact ⟨transfer t s (fun a ha => (h a).mpr ha), transfer s t (fun a ha => (h a).mp ha)⟩

theorem support (s t : List Row) (h : ∀ a, a ∈ s ↔ a ∈ t) :
    scan s = none ↔ scan t = none := by
  simp only [exact_result, Constant, h]

theorem order (s t : List Row) (h : s.Perm t) :
    scan s = none ↔ scan t = none :=
  support s t (fun _ => h.mem_iff)

theorem duplicate (t : List Row) (a : Row) (ha : a ∈ t) :
    scan (a :: t) = none ↔ scan t = none := by
  apply support
  intro b
  rw [List.mem_cons]
  exact ⟨fun h => h.elim (fun e => e.symm ▸ ha) id, Or.inr⟩

theorem empty : scan [] = none := by simp [scan, search, workload, sorted, adjacent]

end Sufficiency
