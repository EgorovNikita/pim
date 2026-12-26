"""Exercise the public paths and falsify head selection by independent traversal."""

from collections import Counter
from itertools import product
from pathlib import Path
from random import Random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pim import _head
from pim.core import Fault, HEADER, graph, head, validate
from pim.reader import replay


def expect(got, wanted, label):
    if got != wanted:
        raise AssertionError(f"{label}: expected {wanted!r}, got {got!r}")


def traverse(edges):
    # -1 terminates a path, -2 exits the selection. Inspect every component.
    winner = None
    for start in range(len(edges)):
        here, seen = start, set()
        while here >= 0:
            if here in seen:
                return "cycle"
            seen.add(here)
            here = edges[here]
        if here == -1 and len(seen) == len(edges):
            winner = str(start)
    return winner if winner is not None else "conflict" if edges else None


def result(rows):
    try:
        return head(rows)
    except Fault as exc:
        return str(exc)


def enumerate_graphs():
    totals = Counter()
    for n in range(7):
        for edges in product(range(-2, n), repeat=n):
            expected = traverse(edges)
            if expected == "cycle":
                totals["cycle"] += 1
                continue
            rows = [
                {"ref": str(i)} if p == -1 else {"ref": str(i), "supersedes": str(p)}
                for i, p in enumerate(edges)
            ]
            expect(result(rows), expected, edges)
            totals[expected if expected in (None, "conflict") else "chain"] += 1
    expect(totals, {"cycle": 209561, "conflict": 69957, None: 1, "chain": 873}, "inventory")
    print("PASS 280392 assignments, 209561 cyclic, 70831 eligible, "
          "873 chains, 69957 conflicts, 1 empty, 0 mismatches")


def boundaries():
    rows = [{"ref": "a/b/0"}] + [
        {"ref": f"a/b/{i}", "supersedes": f"a/b/{i-1}"} for i in range(1, 4097)
    ]
    expect(head(rows[::-1]), "a/b/4096", "reversed")
    Random(3001).shuffle(rows)
    expect(head(rows), "a/b/4096", "shuffled")
    rows.remove(next(r for r in rows if r["ref"] == "a/b/2051"))
    expect(result(rows), "conflict", "interior gap")
    a = {"ref": "a/b/0"}
    b = {"ref": "a/b/1"}
    c = {"ref": "a/c/1"}
    expect(result([a, b]), "conflict", "roots")
    expect(result([a, dict(b, supersedes=a["ref"]), dict(c, supersedes=a["ref"])]),
           "conflict", "fork")
    expect(result([dict(b, supersedes="a/d/1"), dict(c, supersedes="a/e/1")]),
           "conflict", "distinct external parents")
    expect(result([dict(b, supersedes="a/d/1")]), "conflict", "single external parent")
    print("PASS long chains, gap, fork, roots and external predecessors")


def public_paths():
    expect(Path(_head.__file__).resolve(), ROOT / "pim" / "_head.py", "kernel path")
    stamp = "2026-04-04T00:00:00Z"
    first = dict(ref="o/a/1", scope=["s"], topic="t", kind="decision",
                 effective_at=stamp, recorded_at=stamp, actor="w", source="s1", qualifiers={})
    second = dict(first, ref="o/b/1", supersedes="o/a/1", source="s2")
    packet = dict(HEADER, records=[second, first, dict(first)])
    query = dict(origin="o", scope=["s"], topic="t", as_of=stamp,
                 known_at=stamp, environment="e")
    policy = dict(reviewed=True, hidden=[])
    folded = {"o/b/1": "o/a/1", "o/a/1": None}

    with patch.object(_head, "decide", wraps=_head.decide) as traced:
        validate(packet)
        expect(traced.call_count, 1, "validate kernel calls")
        traced.assert_called_once_with(folded)
        traced.reset_mock()
        expect(replay(packet, query, policy)["decision"], "o/b/1", "replay identity")
        expect(traced.call_count, 1, "replay kernel calls")
        traced.assert_called_once_with(folded)

    # A decorative call that discards the result must fail too.
    with patch.object(_head, "decide", return_value=(False, None)):
        try:
            validate(packet)
        except Fault as exc:
            expect(str(exc), "conflict", "validate response")
        else:
            raise AssertionError("validate ignored kernel conflict")
        expect(replay(packet, query, policy)["status"], "conflict", "replay response")
    with patch.object(_head, "decide", return_value=(True, "o/a/1")):
        expect(replay(packet, query, policy)["decision"], "o/a/1", "replay uses identity")

    # The detached cycle satisfies both set tests but violates the premise.
    cycle = [first, dict(second, supersedes="o/c/1"),
             dict(second, ref="o/c/1", supersedes="o/b/1")]
    expect(head(cycle), "o/a/1", "unguarded cycle counterexample")
    with patch.object(_head, "decide", side_effect=AssertionError("cycle reached kernel")):
        for check in (lambda: graph(cycle), lambda: validate(dict(HEADER, records=cycle))):
            try:
                check()
            except Fault as exc:
                expect(str(exc), "conflict", "cycle at graph")
            else:
                raise AssertionError("detached cycle escaped graph validation")
        expect(replay(dict(HEADER, records=cycle), query, policy)["status"], "conflict",
               "cycle at replay")
    print("PASS validate and replay invoke kernel and consume output, graph rejects cycle")


if __name__ == "__main__":
    public_paths()
    boundaries()
    enumerate_graphs()
