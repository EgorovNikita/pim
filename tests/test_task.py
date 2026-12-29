import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from pim import core, task
from pim.task_demo import example


def linked():
    h = example()
    h["profile"] = task.PROFILE
    h["records"] = []

    def add(kind, key, **extra):
        i = len(h["records"]) + 1
        h["records"].append(dict(id=key, goal="ship", kind=kind, source="src." + key,
                                 rev=i, since=i, seen=i, **extra))

    add("goal", "ship", value="publish")
    add("fact", "f", about="ship", value="ready")
    add("proposal", "p", owner="ada", basis="f", intent="ship", value="blue")
    add("decision", "d", owner="ada", accepts="p")
    add("proposal", "p2", owner="bob", basis="f", intent="ship", value="green")
    add("replacement", "r", owner="bob", accepts="p2", supersedes="d")
    add("observation", "o", about="r", value="observed")
    add("execution", "x", owner="bob", decision="r", proof="o")
    return h


class Tasks(unittest.TestCase):
    def setUp(self):
        self.h = example()
        self.q = dict(scope=self.h["scope"], as_of=2, known_at=3)
        self.p = dict(actor="ada", read=True, act=True, now=6, until=7, hidden=[])
        self.s = task.Session(16384)

    def ask(self, **kw):
        return self.s.request(self.h, self.q, self.p, kw.pop("journal", {}), **kw)

    def test_policy_and_budget(self):
        self.assertEqual(self.ask()["next"], "prepare")
        self.assertEqual(self.ask(detail=1)["records"], self.h["records"][:1])
        self.assertEqual(self.ask(journal={"publish": "pending"})["next"], "reconcile")
        self.assertEqual(self.ask(journal={"publish": "done"})["next"], "stop")
        self.p["now"] = 7
        self.assertEqual(self.ask()["next"], "stop")
        self.p.update(now=6, actor="other")
        self.assertEqual(self.ask()["next"], "stop")
        self.p["read"] = False
        for detail in (None, 1, 99):
            self.assertEqual(self.ask(detail=detail), dict(stage="denied", rev=None, goal=None,
                                                          owner=None, sources=[], next="stop"))
        self.assertEqual(self.s.requests, 9)
        self.p.update(read=True, act=False)
        self.assertEqual(self.ask()["next"], "stop")
        self.s = task.Session(1)
        self.assertEqual(self.ask(), {"missing": ["support"]})
        self.assertEqual(self.ask(detail=1), {"missing": ["records"]})
        # No partial frame fits a one-byte budget.
        self.assertEqual(self.s.remaining, 1)
        small = task.Session(100)
        self.assertEqual(small.request(self.h, self.q, self.p, {}), {"missing": ["support"]})
        self.assertEqual(small.remaining, 100 - len(b'{"missing":["support"]}\n'))
        self.assertEqual(self.s.requests, 2)

    def test_cut_and_mutation(self):
        self.q["known_at"] = 5
        a = self.ask()
        self.assertEqual((a["next"], a["sources"]), ("stop", ["receipt"]))
        self.assertEqual(self.ask(detail=1)["stage"], "denied")
        a["sources"] = ["approval"]
        with self.assertRaises(ValueError):
            task.audit(self.h, self.q, self.p, {}, a)
        self.q["as_of"] = 1
        self.assertEqual(self.ask()["rev"], 1)
        self.q["as_of"] = 0
        self.assertEqual(self.ask()["stage"], "unknown")
        self.q["scope"] = dict(self.q["scope"], project="other")
        self.assertEqual(self.ask()["stage"], "denied")

    def test_graph(self):
        self.h = linked()
        self.q["as_of"] = 9
        for i, stage, owner in [(3, "proposed", "ada"), (5, "approved", "ada"),
                                (6, "approved", "bob"), (8, "executed", "bob")]:
            self.q["known_at"] = i
            a = self.ask()
            self.assertEqual((a["stage"], a["owner"]), (stage, owner))
        self.assertEqual(len(a["sources"]), 8)
        self.p["hidden"] = ["src.f"]
        self.assertEqual(self.ask()["stage"], "denied")
        self.assertEqual(self.ask(detail=8)["sources"], [])
        for change in (dict(proof="d"), dict(owner="ada"), dict(decision="d"), dict(seen=1)):
            h = linked()
            h["records"][-1].update(change)
            with self.assertRaises(ValueError):
                task.validate(h)
        self.h["records"][-1] = dict(id="c", goal="ship", rev=8, source="cancel",
                                    since=8, seen=8, owner="bob", kind="cancellation", withdraws="r")
        self.p["hidden"] = []
        self.assertEqual(self.ask()["stage"], "cancelled")

    def test_evidence_before_receipt(self):
        self.h = linked()
        self.q.update(as_of=8, known_at=7)
        self.p["actor"] = "bob"
        a = self.ask()
        self.assertEqual((a["stage"], a["next"]), ("approved", "reconcile"))
        self.assertIn("src.o", a["sources"])
        self.assertEqual(self.ask(journal={"ship": "done"})["next"], "stop")
        self.p["hidden"] = ["src.o"]
        self.assertEqual(self.ask()["stage"], "denied")
        self.assertEqual(self.ask(detail=6)["sources"], [])
        self.p["hidden"] = []
        self.q["known_at"] = 6
        self.assertEqual(self.ask()["next"], "prepare")
        self.q["known_at"] = 8
        self.assertEqual(self.ask()["next"], "stop")
        # A late observation of an older acceptance still concerns this goal.
        self.h["records"].pop()
        self.h["records"][-1]["about"] = "d"
        self.assertEqual(self.ask()["next"], "reconcile")
        self.h["records"][-1]["about"] = "f"
        self.assertEqual(self.ask()["next"], "prepare")

    def test_closed_intake(self):
        for change in (dict(rev=True), dict(seen=2**53), dict(source=""),
                       dict(extra=False), dict(stage="closed"), dict(since=3.0)):
            h = example()
            h["records"][0].update(change)
            with self.assertRaises(ValueError):
                task.validate(h)
        h = example()
        h["records"].append(deepcopy(h["records"][0]))
        task.validate(h)
        h["records"][-1]["source"] = "changed"
        with self.assertRaises(ValueError):
            task.validate(h)
        with self.assertRaises(ValueError):
            task.validate(dict(self.h, profile="task.memory/2"))
        with self.assertRaises(ValueError):
            task.validate(dict(self.h, policy=self.p))

    def test_transfer(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "history"
            h = linked()
            h["records"].reverse()
            pin = task.export(h, path)
            self.assertEqual(task.receive(path, pin), h)
            with self.assertRaises(ValueError):
                task.export(h, path)
            doc = json.loads(path.read_bytes())
            ext = doc["extensions"][task.EXTENSION]
            ext["history"]["records"][0]["source"] = "another"
            ext["sha256"] = sha256(core.dumps(ext["history"]).encode()).hexdigest()
            path.write_bytes(core.dumps(doc).encode())
            with self.assertRaises(ValueError):
                task.receive(path, pin)

    def test_clean_process(self):
        for tick, step in [(3, "prepare"), (5, "stop")]:
            out = subprocess.check_output([sys.executable, "-B", "-m", "pim.task_demo",
                                           "--known-at", str(tick)])
            self.assertEqual(json.loads(out)["answer"]["next"], step)
