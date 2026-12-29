import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pim import continuation, core, task
from pim.continuation_demo import example


class Facts(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "task.json"
        self.history = dict(example(), profile=task.CARDS_11)
        self.pin = task.export(self.history, self.path)
        self.query = dict(scope=self.history["scope"], as_of=7, known_at=7)
        self.policy = dict(actor="bob", read=True, act=True, hidden=[], now=8, until=9)

    def facts(self, **options):
        return continuation.facts(self.path, self.pin, self.query, self.policy, {}, **options)

    def test_exact_cards_at_independent_cuts(self):
        one, three, two = self.history["records"]
        for at, known, rows in [(0, 7, []), (4, 4, [one]), (4, 5, [one, two]),
                                (7, 3, [one, three]), (7, 7, [one, two, three])]:
            self.query.update(as_of=at, known_at=known)
            self.assertEqual(self.facts(full=True), rows)
            self.assertEqual(self.facts(), rows[-1:])
            if rows:
                packet = continuation.read(self.path, self.pin, self.query,
                                           self.policy, {}, detail=rows[-1]["rev"])
                self.assertEqual(self.facts(), packet["records"])

    def test_reauthorize_before_disclosing_any_card(self):
        one, three, two = self.history["records"]
        self.assertEqual(self.facts(), [three])
        self.policy.update(hidden=[one["source"]])
        self.assertEqual(self.facts(full=True), [two, three])
        self.policy.update(hidden=[one["goal"]])
        self.assertEqual(self.facts(full=True), [three])
        for change in (dict(hidden=[three["source"]]), dict(hidden=[three["owner"]]),
                       dict(hidden=[three["goal"]]), dict(hidden=[], read=False)):
            self.policy.update(change)
            self.assertIsNone(self.facts())
            self.assertIsNone(self.facts(full=True))
        self.policy.update(read=True)
        self.query["scope"] = dict(self.query["scope"], task="other")
        self.assertIsNone(self.facts(full=True))

    def test_fresh_process_keeps_pending_receipt_out_of_cards(self):
        program = """
import sys
from pathlib import Path
from pim import continuation, core
query, policy = core.loads(sys.stdin.buffer.read())
args = Path(sys.argv[1]), sys.argv[2], query, policy, {"green": "pending"}
print(core.dumps([continuation.facts(*args), continuation.read(*args)["next"]]))
"""
        output = subprocess.check_output(
            [sys.executable, "-B", "-c", program, str(self.path), self.pin],
            input=core.dumps([self.query, self.policy]).encode())
        self.assertEqual(core.loads(output), [self.facts(), "reconcile"])
        self.policy.update(actor="ada")
        self.assertEqual(self.facts(), [self.history["records"][1]])
        self.assertEqual(continuation.read(self.path, self.pin, self.query,
                                           self.policy, {})["next"], "stop")

    def test_pin_covers_order_and_source_on_every_call(self):
        expected = self.facts(full=True)
        rows = self.history["records"]
        rows.reverse()
        replacement = self.path.with_name("new.json")
        pin = task.export(self.history, replacement)
        replacement.replace(self.path)
        with self.assertRaises(ValueError):
            self.facts()
        self.pin = pin
        self.assertEqual(self.facts(full=True), expected)
        rows[1]["source"] = "other"
        task.export(self.history, replacement)
        replacement.replace(self.path)
        with self.assertRaises(ValueError):
            self.facts(full=True)
        rows.append(dict(rows[1], source="conflict"))
        with self.assertRaises(ValueError):
            task.export(self.history, replacement)

    def test_closed_inputs(self):
        with self.assertRaises(ValueError):
            self.facts(full=1)
        self.query.update(known_at=9)
        with self.assertRaises(ValueError):
            self.facts()
        self.query.update(known_at=7)
        self.path = self.path.with_name("older.json")
        self.pin = task.export(example(), self.path)
        with self.assertRaises(ValueError):
            self.facts(full=True)
        self.assertEqual(continuation.read(self.path, self.pin, self.query,
                                           self.policy, {})["next"], "prepare")
