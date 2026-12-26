"""Direct L4.3 checks, independent replay expectations and disposable faults."""

import shutil
import subprocess
import sys
import unittest
from base64 import b64decode
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pim import reader, sufficiency
from pim.core import HEADER, dumps

D1, D2, O1, O2 = "a/g/1", "a/g/2", "a/test/1", "a/test/2"
OPEN = dict(reviewed=True, hidden=[])


def day(n):
    return f"2026-02-{n:02d}T00:00:00Z"


def query(n):
    return dict(origin="a", scope=["s"], topic="mode", environment="lab",
                as_of=day(10), known_at=day(n))


def packet(registration, first_check=7):
    root = dict(ref=D1, kind="decision", topic="mode", scope=["s"], actor="team",
                source="log1", effective_at=day(1), recorded_at=day(registration),
                qualifiers={})
    head = dict(root, ref=D2, source="log2", supersedes=D1, effective_at=day(2),
                recorded_at=day(2), body="Enable the feature", value=True, reason="Ready")
    first = dict(root, ref=O1, kind="observation", source="test1", verifies=D2,
                 outcome="observed", effective_at=day(8), recorded_at=day(first_check),
                 qualifiers={"environment": "lab"})
    second = dict(first, ref=O2, source="test2", recorded_at=day(8))
    return dict(HEADER, records=[root, head, first, second])


def expected(status="confirmed", issue=None):
    if status != "confirmed":
        return dict(status=status, implementation="unverified", decision=None,
                    evidence=None, body=None, value=None, reason=None,
                    decision_source=None, evidence_source=None,
                    trace=dict(records=[], issue=status))
    return dict(status=status, decision=D2, decision_source="log2", value=True,
                body="Enable the feature", reason="Ready",
                implementation="unverified" if issue else "observed",
                evidence=None if issue else O2, evidence_source=None if issue else "test2",
                trace=dict(records=[D2] if issue else [D2, O2], issue=issue))


def erase(h):
    reduced = deepcopy(h)
    del reduced["records"][0]["recorded_at"]
    return dumps(reduced).encode()


class Projections(unittest.TestCase):
    def test_binding(self):
        # The only incompatible pair is nonadjacent. Even a shortcut that
        # happens to predict this witness must fail the dispatch check.
        family = [(query(11), OPEN), (query(10), OPEN)]
        worlds = [packet(10), packet(10, 8), packet(11)]
        sent = []
        execute = subprocess.run

        def observe(cmd, **kwargs):
            if "--run" in cmd:
                path = Path(kwargs["cwd"]) / "table"
                for line in path.read_bytes().splitlines():
                    label, *words = line.split()
                    self.assertTrue(all(word.startswith(b".") for word in words))
                    c, *answers = [b64decode(w[1:], validate=True) for w in words]
                    sent.append((int(label), c, answers))
            return execute(cmd, **kwargs)

        with (
            patch.object(sufficiency, "_kernel", wraps=sufficiency._kernel) as kernel,
            patch.object(reader, "replay", wraps=reader.replay) as replay,
            patch.object(subprocess, "run", side_effect=observe) as run,
        ):
            report = sufficiency.measure(worlds, family, erase, explain=True)
        self.assertEqual(kernel.call_count, 1, "missing kernel dispatch")
        self.assertEqual(replay.call_count, 6)
        self.assertEqual(sum("--run" in c.args[0] for c in run.call_args_list), 1)
        vectors = [[expected(), expected()], [expected(issue="ambiguous")] * 2,
                   [expected(), expected("conflict")]]
        codes = list(map(erase, worlds))
        kernel.assert_called_once_with(tuple(codes), tuple(
            tuple(dumps(a).encode() for a in v) for v in vectors
        ))
        self.assertEqual(sent, [
            (i, codes[i], [dumps(a).encode() for a in v]) for i, v in enumerate(vectors)
        ])
        self.assertEqual(dumps(report["vectors"]), dumps(vectors))
        self.assertEqual(report["codes"], codes)
        self.assertIs(report["sufficient"], False)
        self.assertEqual([report[k] for k in ("classes", "bad", "best", "n")], [2, 1, 2, 3])
        self.assertEqual(report["witness"], [0, 2, 1])
        example = report["counterexample"]
        self.assertEqual(example.pop("code"), codes[0])
        self.assertEqual(dumps(example), dumps(dict(
            histories=[worlds[0], worlds[2]], query=query(10), local=OPEN,
            replies=[expected(), expected("conflict")],
        )))
        # A different valid witness must reach the caller unchanged.
        with patch.object(sufficiency, "_kernel", return_value=[2, 0, 1]):
            self.assertEqual(sufficiency.check(codes, vectors)["witness"], [2, 0, 1])
        for bogus in (None, [0, 1, 1], [0, 2, 0], [0, -1, 1]):
            with patch.object(sufficiency, "_kernel", return_value=bogus):
                with self.assertRaises(RuntimeError):
                    sufficiency.check(codes, vectors)

    def test_cut_and_history(self):
        family = [(query(11), OPEN)]
        worlds = [packet(10), packet(11)]
        same = sufficiency.measure(worlds, family, erase)
        self.assertIs(same["sufficient"], True)
        self.assertEqual(same["best"], 2)
        lost = sufficiency.measure(worlds, family, erase, history=True, explain=True)
        self.assertEqual(lost["witness"], [0, 1, 0])
        self.assertEqual(lost["counterexample"]["path"], ["records", 0, "recorded_at"])
        exact = sufficiency.measure(worlds, family, lambda h: dumps(h).encode(), history=True)
        self.assertIs(exact["sufficient"], True)
        self.assertEqual(dumps(exact["vectors"]), dumps([[h] for h in worlds]))

    def test_policy_and_tie(self):
        q = query(10)
        family = [(q, OPEN), (q, dict(OPEN, hidden=[O2])),
                  (q, dict(OPEN, hidden=[D2])), (q, dict(OPEN, reviewed=False))]
        result = sufficiency.measure([packet(10), packet(10, 8)], family, lambda _: b"")
        tail = [expected("source_unavailable"), expected("unreviewed")]
        tie = expected(issue="ambiguous")
        self.assertEqual(dumps(result["vectors"]), dumps([
            [expected(), expected(issue="denied"), *tail], [tie, tie, *tail]
        ]))
        # Neither tie breaker is sound, even with unanimous observations.
        for ref, source in ((O1, "test1"), (O2, "test2")):
            arbitrary = dict(expected(), evidence=ref, evidence_source=source,
                             trace=dict(records=[D2, ref], issue=None))
            self.assertNotEqual(dumps(arbitrary), dumps(result["vectors"][1][0]))

    def test_types_order_and_multiplicity(self):
        codes, vectors = [], []
        for i, (a, b) in enumerate((
            (True, 1), ({}, {"x": None}), (None, ""), (["d", "o"], ["o", "d"]),
            ([1], [1, 1]), ("é", "e\u0301"), ({"a": 0, "b": 1}, {"b": 1, "a": 0})
        )):
            codes.extend([bytes([0, i, 10, 255])] * 3)
            vectors.extend([[a], [b], [a]])
        for direction in (1, -1):
            t = sufficiency.check(codes[::direction], vectors[::direction])
            self.assertEqual((t["classes"], t["bad"], t["best"], t["n"]), (7, 6, 15, 21))
            self.assertIs(t["sufficient"], False)
        self.assertIs(sufficiency.check([b"", b"\0"], [[True], [1]])["sufficient"], True)

    def test_small_oracle(self):
        prefix = b"x"*128
        examples = [
            ([b""] * 9, [[True, 1, None]] * 9),
            ([prefix + bytes([i]) for i in range(10)], [[i] for i in range(10)]),
            ([b"A"] * 8, [["x" * 100, i == 7] for i in range(8)]),
            ([b"a", b"b", b"a", b"a", b"b"], [[True], [False], [True], [1], [0]]),
            ([prefix, prefix + b"0", prefix, prefix + b"0"], [[0], [1], [0], [1]]),
            ([b"one"], [["only"]]),
        ]
        examples.extend((c[::-1], v[::-1]) for c, v in examples.copy())
        reports = sufficiency.check_many(examples)
        for (codes, vectors), result in zip(examples, reports, strict=True):
            frozen = [[dumps(x) for x in v] for v in vectors]
            witnesses = {
                (i, j, k)
                for i, ci in enumerate(codes)
                for j, cj in enumerate(codes) if ci == cj
                for k, x in enumerate(frozen[i]) if x != frozen[j][k]
            }
            self.assertIs(result["sufficient"], not witnesses)
            if witnesses:
                self.assertIn(tuple(result["witness"]), witnesses)
            else:
                self.assertIsNone(result["witness"])
            classes = [[v for d, v in zip(codes, frozen, strict=True) if d == c]
                       for c in set(codes)]
            self.assertEqual(
                [result[k] for k in ("classes", "bad", "best", "n")],
                [len(classes), sum(any(x != g[0] for x in g) for g in classes),
                 sum(max(g.count(x) for x in g) for g in classes), len(codes)],
            )

    def test_reject_bad_batch(self):
        with self.assertRaises(ValueError):
            sufficiency.check_many([])
        with self.assertRaises(ValueError):
            sufficiency.check_many([([b"a"], [[0]]), ([b"a", b"b"], [[0], []])])
        for forged in ([], ["table 1 0 0 0 YES"] * 2,
                       ["table1 1 0 0 0 YES", "table 1 0 0 0 YES"]):
            with patch.object(sufficiency._lean, "run", return_value=forged):
                with self.assertRaises(RuntimeError):
                    sufficiency.check_many([([b"a"], [[0]])] * 2)
        with patch.object(sufficiency, "_kernel", return_value=None):
            for wrong in ((2, 0, 1, 1), (1, 1, 1, 1), (1, 0, 2, 1), (1, 0, 1, 2)):
                with patch.object(sufficiency, "_recount", return_value=wrong):
                    with self.assertRaisesRegex(RuntimeError, "Class counts"):
                        sufficiency.check([b"a"], [[True]])

    def test_refusals(self):
        for codes, vectors in (
            ([], []), ([b""], [[]]), ([b""], []), (["text"], [[1]]),
            ([b"", b""], [[1], [1, 2]]), ([b""], [[0.5]]),
        ):
            with self.assertRaises(ValueError):
                sufficiency.check(codes, vectors)
        with self.assertRaises(ValueError):
            sufficiency.measure([packet(10)], [], erase)

        def mutate(h):
            h["records"].pop()
            return b""

        with self.assertRaises(ValueError):
            sufficiency.measure([packet(10)], [(query(10), OPEN)], mutate)
        sequence = iter((b"first", b"second"))
        with self.assertRaises(ValueError):
            sufficiency.measure([packet(10)] * 2, [(query(10), OPEN)], lambda _: next(sequence))
        with patch.object(shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "requires Lean"):
                sufficiency.check([b""], [[True]])


def mutations():
    # Run only the same focused binding probe in each isolated source copy.
    faults = [
        ("forged verdict", "proof/SufficiencyAudit.lean",
         's!"NO {a.label} {b.label} {question a.answers b.answers}"',
         'if a.label == b.label then "NO" else "YES"',
         "Verdict disagrees with counts"),
        ("bypassed kernel", "pim/sufficiency.py",
         "witness = _kernel(tuple(codes), frozen)", "witness = [0, 2, 1]",
         "missing kernel dispatch"),
        ("omitted pair", "proof/SufficiencyAudit.lean",
         "workload rows", "workload rows.dropLast",
         "wrong work size"),
        ("added axiom", "proof/Sufficiency.lean",
         "theorem empty : scan [] = none := by simp [scan, search, workload, sorted, adjacent]",
         "axiom leak : False\ntheorem empty : scan [] = none := leak.elim",
         "Unexpected axioms"),
        ("altered search", "proof/Sufficiency.lean",
         "w.find? different", "w.dropLast.find? different",
         "error"),
    ]
    for name, file, old, new, diagnostic in faults:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("pim", "proof"):
                shutil.copytree(ROOT / folder, root / folder, ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc"
                ))
            target = root / file
            source = target.read_text("utf-8")
            if source.count(old) != 1:
                raise AssertionError("Mutation requires review: " + name)
            target.write_bytes(source.replace(old, new).encode())
            run = subprocess.run(
                [sys.executable, "-I", "-B", "proof/projections.py", "Projections.test_binding"],
                cwd=tmp, timeout=150, capture_output=True,
            )
            if run.returncode != 1 or diagnostic.encode() not in run.stderr:
                raise AssertionError(f"Undetected or unrelated failure: {name} {run.stderr!r}")
            print(f"PASS rejected {name} ({diagnostic})", flush=True)


if __name__ == "__main__":
    if not unittest.main(exit=False, verbosity=2).result.wasSuccessful():
        sys.exit(1)
    if len(sys.argv) == 1:
        mutations()
        print("PASS L4.3 direct Lean execution, replay, history and fault controls")
