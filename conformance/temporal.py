"""A small formal experiment on decision selection. Run with Python 3.10+."""

import ast
import inspect
import json
import sys
from datetime import date
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# t = effective query, k = knowledge cutoff, e = D2 effective start = D1 endpoint,
# r = D2 registration, d = whether the endpoint was derived from D2.
# 0 = unknown, 1 = D1, 2 = D2. D1 is already visible. Neither source is hidden.


def permitted(t, k, e, r, d):
    """Declarative reference. The three conditions are specified separately."""
    return {
        value
        for value, allowed in (
            (0, e <= t and k < r and not d),
            (1, t < e or (d and k < r)),
            (2, e <= t and r <= k),
        )
        if allowed
    }


def reader(t, k, e, r, d):
    if t < e:
        return 1
    if k >= r:
        return 2
    return 1 if d else 0


def faulty(t, k, e, r, d):
    if k >= r:
        return 2
    if t < e:
        return 1
    return 1 if d else 0


def require(condition, message):
    if not condition:
        raise ValueError(message)


def project(row):
    """Select the temporal result only. This experiment is not a full PIM reader."""
    data = row["input"]
    a, b = data["packet"]["records"]
    q = data["query"]
    require(
        a["until"] == b["effective_at"] and b["supersedes"] == a["ref"],
        "invalid endpoints",
    )
    d = "end_derived_from" in a
    require(not d or a["end_derived_from"] == b["ref"], "wrong target")
    require(
        a["effective_at"] <= q["as_of"] and a["recorded_at"] <= q["known_at"],
        "D1 invisible",
    )
    times = (q["as_of"], q["known_at"], a["until"], b["recorded_at"])
    require(
        all(x.endswith("T00:00:00Z") and x.startswith("2026-03-") for x in times),
        "unexpected fixture date",
    )
    params = tuple(date.fromisoformat(x[:10]).day for x in times) + (d,)
    result = {None: 0, a["ref"]: 1, b["ref"]: 2}[row["expected"]["decision"]]
    return params, result


def translate(fn):
    """Reject code outside the comparison-only subset and emit its SMT expression."""
    f = ast.parse(inspect.getsource(fn)).body[0]
    names = ("t", "k", "e", "r", "d")
    args = f.args
    require(
        tuple(x.arg for x in args.args) == names
        and not f.decorator_list
        and not args.defaults
        and not args.kwonlyargs
        and not args.posonlyargs
        and not args.vararg
        and not args.kwarg,
        "unsupported signature",
    )
    ops = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "="}

    def test(x):
        if isinstance(x, ast.Name) and x.id == "d":
            return "d"
        if isinstance(x, ast.Compare) and len(x.ops) == 1 and type(x.ops[0]) in ops:
            a, b = x.left, x.comparators[0]
            if all(isinstance(z, ast.Name) and z.id in names[:4] for z in (a, b)):
                return f"({ops[type(x.ops[0])]} {a.id} {b.id})"
        raise ValueError("unsupported condition")

    def expression(x):
        if (
            isinstance(x, ast.Constant)
            and type(x.value) is int
            and x.value in (0, 1, 2)
        ):
            return str(x.value)
        if isinstance(x, ast.IfExp):
            return f"(ite {test(x.test)} {expression(x.body)} {expression(x.orelse)})"
        raise ValueError("unsupported return value")

    def block(lines):
        if len(lines) == 1 and isinstance(lines[0], ast.Return):
            return expression(lines[0].value)
        if len(lines) > 1 and isinstance(lines[0], ast.If) and not lines[0].orelse:
            return (
                f"(ite {test(lines[0].test)} {block(lines[0].body)} {block(lines[1:])})"
            )
        raise ValueError("unsupported control flow")

    return block(f.body)


def smt():
    """Request counterexamples. A satisfiable mutant query is deliberate."""
    return f"""; PIM temporal selection. All free timestamps are mathematical integers.
(set-logic QF_LIA)
(set-option :produce-models true)
(declare-const t Int)
(declare-const k Int)
(declare-const e Int)
(declare-const r Int)
(declare-const d Bool)
(declare-const a Int)
(declare-const b Int)
(define-fun allowed ((x Int) (derived Bool)) Bool
  (or (and (= x 0) (<= e t) (< k r) (not derived))
      (and (= x 1) (or (< t e) (and derived (< k r))))
      (and (= x 2) (<= e t) (<= r k))))
(define-fun reader () Int {translate(reader)})
(define-fun faulty () Int {translate(faulty)})
(echo "1. Missing result? Expected unsat")
(push 1)
(assert (not (or (allowed 0 d) (allowed 1 d) (allowed 2 d))))
(check-sat)
(pop 1)
(echo "2. Two distinct legal results? Expected unsat")
(push 1)
(assert (and (allowed a d) (allowed b d) (distinct a b)))
(check-sat)
(pop 1)
(echo "3. Reader contradicts the contract? Expected unsat")
(push 1)
(assert (not (allowed reader d)))
(check-sat)
(pop 1)
(echo "4. Faulty reader contradicts the contract? Expected sat")
(push 1)
(assert (not (allowed faulty d)))
(check-sat)
(get-value (t k e r d reader faulty))
(pop 1)
(echo "5. Find the latest pre-start day at the registration cutoff. Expected sat")
(push 1)
(assert (= e 12))
(assert (= r 14))
(assert (= k r))
(assert d)
(assert (and (<= 1 t) (<= t k)))
(assert (not (allowed faulty d)))
(assert (= (+ t 1) e))
(check-sat)
(get-value (t k e r d reader faulty))
(pop 1)
(echo "6. Does the exact ambiguity region ever fail? Expected unsat")
(push 1)
; Within this region exactly one of two equal-looking histories accepts a.
; Outside it explicit and derived histories have identical answers.
(assert (and (allowed a true) (allowed b false)
             (xor (distinct a b) (and (<= e t) (< k r)))))
(check-sat)
(pop 1)
(echo "7. One answer for B13 and B14 after erasing provenance? Expected unsat")
(push 1)
(assert (and (= e 12) (= r 14) (= t 12) (= k 13)))
(assert (and (allowed a true) (allowed a false)))
(check-sat)
(pop 1)
"""


def check():
    translate(reader)
    translate(faulty)
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    require([r["id"] for r in cases] == ["B13", "B14", "B15"], "wrong fixtures")
    for row in cases:
        args, want = project(row)
        actual, broken = reader(*args), faulty(*args)
        require(permitted(*args) == {want} and actual == want == broken, row["id"])
        print(row["id"], "expected", want, "reader", actual, "faulty", broken)

    # Map distinct times to consecutive ranks. Every possible equality and order
    # pattern among four integer times has exactly one such representative.
    orders = [
        v for v in product(range(4), repeat=4) if set(v) == set(range(max(v) + 1))
    ]
    require(len(orders) == 75, "order inventory")
    bad = []
    lost = 0
    for times in orders:
        t, k, e, r = times
        differ = permitted(*times, True) != permitted(*times, False)
        require(differ == (e <= t and k < r), "ambiguous region")
        lost += int(differ)
        for flag in (False, True):
            args = (*times, flag)
            allowed = permitted(*args)
            require(len(allowed) == 1, f"contract gap or overlap {args}")
            require(reader(*args) in allowed, f"reader defect {args}")
            if faulty(*args) not in allowed:
                bad.append(args)
    require(len(bad) == 36 and lost == 18, "temporal mutation inventory")
    print(
        "Order types:",
        len(orders),
        "x two end origins =",
        2 * len(orders),
        "complete cases",
    )
    print(
        "Reference gaps or overlaps: 0. Reader defects: 0. Faulty reader defects:",
        len(bad),
    )
    print(
        "Order types where removing end origin loses the answer:",
        lost,
        "of",
        len(orders),
    )

    # Search all days since D1's start at the March 14 knowledge cutoff.
    disagree = [
        day
        for day in range(1, 15)
        if faulty(day, 14, 12, 14, True) not in permitted(day, 14, 12, 14, True)
    ]
    latest = max(disagree)
    print("Latest failing March date with k=14, e=12, r=14 and derived end:", latest)
    print(
        "Expected",
        reader(latest, 14, 12, 14, True),
        "faulty",
        faulty(latest, 14, 12, 14, True),
    )
    require(latest == 11, "witness changed")
    if (ROOT / "temporal.smt2").exists():
        require(
            (ROOT / "temporal.smt2").read_text(encoding="utf-8") == smt(),
            "stale SMT file",
        )
        print("Temporal SMT-LIB matches Python source.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--smt2"]:
        sys.stdout.write(smt())
    elif not sys.argv[1:]:
        check()
    else:
        sys.exit("Use no arguments for the exhaustive check or --smt2 to emit SMT-LIB.")
