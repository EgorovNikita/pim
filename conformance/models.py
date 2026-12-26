"""Symbolic fragments of the five contracts. Independent of production code."""

import importlib.metadata
import io
import json
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

import z3 as z

sys.path.insert(0, str(Path(__file__).resolve().parent))
import temporal

ROOT = Path(__file__).resolve().parent
IDs = ("L1.identity", "L2.evidence", "L3.lifetime", "L4.presence", "L5.publication")
TIME = ("unsat", "unsat", "unsat", "sat", "sat", "unsat", "unsat")


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def qsolve(name, pred, want, terms, export):
    s = z.Solver()
    s.set(timeout=10000)
    s.add(pred)
    if export is not None:
        export.write(f'(echo "{name} expects {want}")\n' + s.to_smt2() + "\n(reset)\n")
    value = s.check()
    if value == z.unknown:
        raise RuntimeError(name + " unknown: " + s.reason_unknown())
    need(str(value) == want, name + " expected " + want + " got " + str(value))
    receipt = {"id": name, "result": str(value)}
    if value == z.sat:
        model = s.model()
        need(
            z.is_true(model.eval(pred, model_completion=True)),
            name + " failed model check",
        )
        receipt["witness"] = {
            key: str(model.eval(term, model_completion=True))
            for key, term in terms.items()
        }
    return receipt


def obligation(name, domain, example, violation, mutant, terms, export):
    # A nontrivial live instance, a request to refute the law, and a distinct
    # faulty rule that must have a witness on that same admissible domain.
    return [
        qsolve(name + ".live", z.And(domain, example), "sat", terms, export),
        qsolve(name + ".refute", z.And(domain, violation), "unsat", terms, export),
        qsolve(name + ".mutant", z.And(domain, mutant), "sat", terms, export),
    ]


def l1(export):
    # Three copies of one key. Only the tag and payload may differ.
    # Integer tokens for strings preserve equality. Tags: 0 Bool, 1 Int, 2 Text.
    a, b, c = z.Ints("tagA tagB tagC")
    x, y, v = z.Ints("payloadA payloadB payloadC")
    rows = [(a, x), (b, y), (c, v)]
    domain = z.And(
        *[
            z.And(
                i >= 0,
                i <= 2,
                z.Implies(i == 0, z.Or(j == 0, j == 1)),
                j >= -9007199254740991,
                j <= 9007199254740991,
            )
            for i, j in rows
        ]
    )

    def same(i, j):
        return z.And(rows[i][0] == rows[j][0], rows[i][1] == rows[j][1])

    conflict = z.Or(*[z.Not(same(i, j)) for i, j in [(0, 1), (1, 2), (2, 0)]])
    forward = z.Not(z.And(same(0, 1), same(0, 2)))
    reverse = z.Not(z.And(same(2, 1), same(2, 0)))
    # Untagged comparison makes Boolean true equal integer 1.
    naive = z.Or(x != y, x != v)
    return obligation(
        IDs[0],
        domain,
        z.And(z.Not(conflict), a == 1, x == 1),
        z.Or(
            forward != conflict,
            reverse != conflict,
            z.And(z.Not(forward), z.Not(same(0, 2))),
        ),
        z.And(a == 0, b == 1, c == 1, x == 1, naive != conflict),
        {
            "tagA": a,
            "tagB": b,
            "tagC": c,
            "x": x,
            "y": y,
            "v": v,
            "conflict": conflict,
            "untyped_conflict": naive,
        },
        export,
    )


def l2(export):
    # Two distinct observations of a fixed head. env 0 other, 1 exact, 2 missing.
    # Result 0 absent, 1 incomplete, 2 ambiguous, 3 denied, 4 use A, 5 use B.
    t, k, ea, ra, eb, rb, ca, cb = z.Ints("t k Aevent Areg Bevent Breg Aenv Benv")
    ma, mb, ha, hb = z.Bools("Atarget Btarget Ahidden Bhidden")
    domain = z.And(0 <= ca, ca <= 2, 0 <= cb, cb <= 2)
    a = z.And(ma, ea <= t, ra <= k, ca != 0)
    b = z.And(mb, eb <= t, rb <= k, cb != 0)
    gt = z.Or(ea > eb, z.And(ea == eb, ra > rb))
    lt = z.Or(ea < eb, z.And(ea == eb, ra < rb))
    topa = z.And(a, z.Or(z.Not(b), z.Not(lt)))
    topb = z.And(b, z.Or(z.Not(a), z.Not(gt)))
    incomplete = z.Or(z.And(topa, ca == 2), z.And(topb, cb == 2))
    denied = z.Or(z.And(topa, ha), z.And(topb, hb))
    spec = z.If(
        z.Not(z.Or(topa, topb)),
        0,
        z.If(
            incomplete, 1, z.If(z.And(topa, topb), 2, z.If(denied, 3, z.If(topa, 4, 5)))
        ),
    )

    def select(x, y):
        only_a = z.If(ca == 2, 1, z.If(ha, 3, 4))
        only_b = z.If(cb == 2, 1, z.If(hb, 3, 5))
        tie = z.If(z.Or(ca == 2, cb == 2), 1, 2)
        return z.If(
            x,
            z.If(y, z.If(gt, only_a, z.If(lt, only_b, tie)), only_a),
            z.If(y, only_b, 0),
        )

    reader = select(a, b)
    early_filter = select(z.And(a, z.Not(ha)), z.And(b, z.Not(hb)))
    return obligation(
        IDs[1],
        domain,
        z.And(a, b, spec == 5),
        z.Or(reader != spec, z.And(reader == 4, ha), z.And(reader == 5, hb)),
        z.And(a, b, ca == 1, cb == 1, lt, hb, z.Not(ha), spec == 3, early_filter == 4),
        {
            "t": t,
            "k": k,
            "a": ea,
            "a_reg": ra,
            "b": eb,
            "b_reg": rb,
            "A_target": ma,
            "B_target": mb,
            "A_env": ca,
            "B_env": cb,
            "A_hidden": ha,
            "B_hidden": hb,
            "expected": spec,
            "filter_first": early_filter,
        },
        export,
    )


def l3(export):
    # D1 visible. D2 has a scope, an original registration and optional end.
    t, k, e, r, u = z.Ints("t k start registration successorEnd")
    d, scope, end = z.Bools("derived applies hasEnd")
    domain = z.Implies(end, e < u)
    visible = z.And(t >= e, k >= r, scope)
    expired = z.And(end, t >= u)
    a = z.Or(t < e, z.And(d, z.Or(k < r, z.Not(scope))))
    b = z.And(visible, z.Not(expired))
    none = z.Or(z.And(visible, expired), z.And(z.Not(visible), t >= e, z.Not(d)))
    earlier = z.If(z.And(z.Not(d), e <= t), 0, 1)
    reader = z.If(visible, z.If(expired, 0, 2), earlier)
    mutant = z.If(z.And(visible, z.Not(expired)), 2, earlier)
    valid = z.And(
        z.PbEq([(a, 1), (b, 1), (none, 1)], 1),
        a == (reader == 1),
        b == (reader == 2),
        none == (reader == 0),
    )
    return obligation(
        IDs[2],
        domain,
        z.And(t >= e, k < r, scope, d, a),
        z.Not(valid),
        z.And(visible, expired, d, reader == 0, mutant == 1),
        {
            "t": t,
            "k": k,
            "e": e,
            "r": r,
            "u": u,
            "derived": d,
            "applies": scope,
            "hasEnd": end,
            "expected": reader,
            "filter_first": mutant,
        },
        export,
    )


def l4(export):
    # Abstract body and generated display strings by equality-preserving tokens.
    # Presence carries semantic information even when the displayed text agrees.
    p, q = z.Bools("hasBodyA hasBodyB")
    x, y, default = z.Ints("bodyA bodyB display")
    left = z.If(p, x, default)
    right = z.If(q, y, default)
    same = z.And(p == q, z.Implies(p, x == y))
    tagged = z.And(left == right, p == q)
    naive = left == right
    ambiguous = z.And(z.Not(p), q, y == default)
    return obligation(
        IDs[3],
        z.BoolVal(True),
        z.And(ambiguous, z.Not(tagged)),
        same != tagged,
        z.And(ambiguous, naive, z.Not(same)),
        {
            "hasA": p,
            "hasB": q,
            "bodyA": x,
            "bodyB": y,
            "default": default,
            "same_text": naive,
            "same_record": same,
        },
        export,
    )


def l5(export):
    # One stable destination, one writer, two attempts, atomic commit.
    # accepted includes decoding, validation, eligibility and readback.
    exists, valid1, valid2, local, claimed = z.Bools(
        "exists valid1 valid2 local claimed"
    )
    old, x, y = z.Ints("old payload1 payload2")

    def step(state, ok, v, override=False):
        occupied, stored, review = state
        commit = ok if override else z.And(ok, z.Not(occupied))
        return (z.Or(occupied, commit), z.If(commit, v, stored), review)

    initial = (exists, old, local)
    first = step(initial, valid1, x)
    last = step(first, valid2, y)
    wrong = step(first, valid2, y, True)
    correct = z.If(exists, old, z.If(valid1, x, z.If(valid2, y, old)))
    # The local review bit must remain independent of imported metadata.
    invalid = z.Or(
        last[0] != z.Or(exists, valid1, valid2),
        last[1] != correct,
        last[2] != local,
        z.And(z.Not(valid1), z.Or(first[0] != exists, first[1] != old)),
    )
    return obligation(
        IDs[4],
        z.BoolVal(True),
        z.And(
            z.Not(exists),
            z.Not(valid1),
            valid2,
            old != y,
            claimed != local,
            last[1] == y,
        ),
        invalid,
        z.And(z.Not(exists), valid1, valid2, x != y, wrong[1] != correct),
        {
            "exists": exists,
            "ok1": valid1,
            "ok2": valid2,
            "original": old,
            "first": x,
            "retry": y,
            "review": local,
            "metadata": claimed,
            "expected": correct,
            "overwrite": wrong[1],
        },
        export,
    )


def standalone(binary, file, generated, digest):
    data = (ROOT / file).read_bytes()
    need(sha256(data).hexdigest() == digest, file + " digest mismatch")
    need(data == generated.encode(), file + " stale translation")
    proc = subprocess.run(
        [str(binary), "-in", "-t:10000"],
        input=data,
        capture_output=True,
        timeout=60,
        check=True,
    )
    need(not proc.stderr and b"(error" not in proc.stdout, "SMT replay failed")
    return proc.stdout.decode().splitlines()


def check_time(lines):
    need(
        re.findall(r"^(\d+)\.", "\n".join(lines), re.MULTILINE) == list("1234567"),
        "time IDs",
    )
    need(
        tuple(x for x in lines if x in ("sat", "unsat", "unknown")) == TIME,
        "time verdicts",
    )
    # SMT-LIB prints negative integers as (- n).
    text = re.sub(r"\(- (\d+)\)", r"-\1", " ".join(lines))
    values = re.findall(r"\((t|k|e|r|d|reader|faulty) (-?\d+|true|false)\)", text)
    need(
        [key for key, _ in values] == ["t", "k", "e", "r", "d", "reader", "faulty"] * 2,
        "time models",
    )
    for start in (0, 7):
        row = dict(values[start : start + 7])
        args = (*(int(row[x]) for x in "tker"), row["d"] == "true")
        good, bad = int(row["reader"]), int(row["faulty"])
        need(
            good == temporal.reader(*args) and bad == temporal.faulty(*args),
            "translation",
        )
        need(
            temporal.permitted(*args) == {good} and good != bad, "invalid time witness"
        )
        if start:
            need(args == (11, 14, 12, 14, True), "March boundary")
    return values


def main():
    need(
        importlib.metadata.version("z3-solver") == "4.13.3.0",
        "unexpected solver distribution",
    )
    name = "z3.exe" if sys.platform == "win32" else "z3"
    paths = (
        Path(sys.executable).parent,
        Path(sys.prefix) / "bin",
        Path(sys.prefix) / "Scripts",
    )
    binary = next(p / name for p in paths if (p / name).is_file())
    stream = io.StringIO()
    results = [entry for fn in (l1, l2, l3, l4, l5) for entry in fn(stream)]
    expected = [
        key + "." + task for key in IDs for task in ("live", "refute", "mutant")
    ]
    need([r["id"] for r in results] == expected, "coverage mismatch")
    time = standalone(
        binary,
        "temporal.smt2",
        temporal.smt(),
        "db273af5d16d6974b4e666249da75bb7abd9bde532513e8322845b1dda4a49df",
    )
    layers = standalone(
        binary,
        "layers.smt2",
        stream.getvalue(),
        "cf893c73607192e87fe9f6a6f04fd8b1ab0f8052d6636d488088557bd36fcaf1",
    )
    need(
        layers
        == [
            line
            for r in results
            for line in (r["id"] + " expects " + r["result"], r["result"])
        ],
        "layer replay",
    )
    print(
        json.dumps(
            {
                "solver": z.get_full_version(),
                "time_checks": TIME,
                "time_values": check_time(time),
                "layer_checks": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
