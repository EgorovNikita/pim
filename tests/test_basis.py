"""Exercise the detached evidence boundary independently of the demo."""
import json
import subprocess
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pim import basis, continuation, core, task
from pim.continuation_demo import example


def pinned(raw):
    return raw, sha256(raw).hexdigest()


def wire(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


class Basis(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "task.json"
        self.history = dict(example(), profile=task.CARDS_11)
        self.scope = self.history["scope"]
        self.card = self.history["records"][1]  # early announcement of revision 3
        self.pin = task.export(self.history, self.path)
        self.cut = dict(actor="bob", read=True, act=True, hidden=[], as_of=7, known_at=7,
                        now=8, until=10, journal={})
        self.state = dict(project="demo", head="1" * 40, tree="2" * 40, clean=True)
        self.trust = dict(test="ci", review="eva")
        self.test = self.issue("test")
        self.review = self.issue("review")

    def record(self, kind):
        return dict(profile="task.basis/1.0.0", history=self.pin, scope=self.scope,
                    card=self.card, kind=kind, issuer=self.trust[kind], passed=True,
                    head=self.state["head"], tree=self.state["tree"], at=7, until=9)

    def issue(self, kind, **changes):
        return pinned(basis.encode(dict(self.record(kind), **changes)))

    def read(self, **changes):
        args = dict(path=self.path, pin=self.pin, scope=self.scope, cut=self.cut,
                    state=self.state, trust=self.trust, evidence=[self.review, self.test])
        return basis.reopen(**dict(args, **changes))

    def test_exact_answer_and_priority(self):
        result = self.read()
        self.assertEqual(set(result), {"answer", "step", "reason"})
        self.assertTrue(result["reason"])
        self.assertEqual(result["answer"], dict(goal="green", rev=3, owner="bob",
                         stage="approved", sources=["permit.green"], next="prepare"))
        self.assertEqual(result["step"], "stage")
        for state, expected in [(dict(head="3" * 40), "test"), (dict(tree="4" * 40), "test"),
                                (dict(clean=False), "stop")]:
            view = self.read(state=dict(self.state, **state))
            self.assertEqual(view["step"], expected)
            self.assertEqual(view["answer"], result["answer"])
        self.assertEqual(self.read(evidence=[])["step"], "test")
        self.assertEqual(self.read(evidence=[self.review])["step"], "test")
        self.assertEqual(self.read(evidence=[self.test])["step"], "review")

    def test_both_checks_must_be_current_passing_and_trusted(self):
        for kind, other in [("test", self.review), ("review", self.test)]:
            for change in (dict(at=9), dict(until=8), dict(at=8, until=8), dict(passed=False),
                           dict(head="a" * 40), dict(tree="b" * 40), dict(issuer="other")):
                with self.subTest(kind=kind, change=change):
                    result = self.read(evidence=[other, self.issue(kind, **change)])
                    self.assertEqual(result["step"], kind)
            self.assertEqual(self.read(evidence=[other, self.issue(kind, at=8)])["step"], "stage")
            hidden = dict(self.cut, hidden=[self.trust[kind]])
            self.assertEqual(self.read(cut=hidden)["step"], kind)
        result = self.read(trust=dict(self.trust, review="bob"),
                           evidence=[self.test, self.issue("review", issuer="bob")])
        self.assertEqual(result["step"], "review")

    def test_independent_cutoffs_and_policy(self):
        for effective, known, actor, rev, step in [
            (0, 7, "ada", None, "wait"), (4, 4, "ada", 1, "test"),
            (4, 5, "ada", 2, "stop"), (7, 2, "ada", 1, "test"),
            (7, 3, "ada", 3, "stop"), (7, 3, "bob", 3, "test"),
        ]:
            self.cut.update(as_of=effective, known_at=known, actor=actor)
            result = self.read(evidence=[])
            self.assertEqual((result["answer"]["rev"], result["step"]), (rev, step))
            query = dict(scope=self.scope, as_of=effective, known_at=known)
            policy = dict(actor=actor, read=True, act=True, hidden=[], now=8, until=10)
            legacy = continuation.read(self.path, self.pin, query, policy, {})
            self.assertEqual(result["answer"], legacy)
        for change, step in [(dict(act=False), "stop"), (dict(until=8), "stop"),
                             (dict(journal={"green": "pending"}, act=False), "reconcile"),
                             (dict(journal={"green": "done"}), "stop")]:
            # Evidence errors must never mask a receipt or policy refusal.
            result = self.read(cut=dict(self.cut, **change), evidence=[None])
            self.assertEqual((result["step"], result["answer"]["next"]), (step, step))
        self.assertEqual(self.read(cut=dict(self.cut, journal={"blue": "done"}))["step"], "stage")

    def test_denial_never_falls_back_or_exposes_diagnostics(self):
        denied = dict(rev=None, goal=None, owner=None, sources=[], stage="denied", next="stop")
        result = self.read(cut=dict(self.cut, read=False))
        self.assertEqual(result["answer"], denied)
        self.assertEqual(result["step"], "stop")
        for alias in ("permit.green", "bob", "green"):
            hidden = dict(self.cut, hidden=[alias])
            self.assertEqual(self.read(cut=hidden, state=None, trust=None, evidence=None), result)
            self.assertNotIn(alias, core.dumps(result))
        self.assertEqual(self.read(scope=dict(self.scope, project="other")), result)
        self.assertEqual(self.read(cut=dict(self.cut, as_of=0))["answer"],
                         dict(denied, stage="unknown", next="wait"))
        for secret in (self.pin, self.path.name, self.state["head"], self.test[1]):
            self.assertNotIn(secret, core.dumps(result))

    def test_resealed_assertion_with_wrong_subject(self):
        for change in [dict(history="a" * 64), dict(scope=dict(self.scope, space="other")),
                       dict(scope=dict(self.scope, project="other")),
                       dict(scope=dict(self.scope, task="other")),
                       *(dict(card=dict(self.card, **{key: value})) for key, value in
                         dict(rev=4, goal="other", owner="eva", source="other", seen=2,
                              since=3, stage="proposed").items())]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "^invalid$"):
                # Missing test must not mask a forged review, even with its own new pin.
                self.read(evidence=[self.issue("review", **change)])

    def test_history_pin_replay_and_conflict(self):
        rows = self.history["records"]
        rows.append(self.card.copy())
        fresh = self.path.with_name("fresh.json")
        new_pin = task.export(self.history, fresh)
        fresh.replace(self.path)
        with self.assertRaises(ValueError):
            self.read()
        with self.assertRaises(ValueError):
            self.read(pin=new_pin)
        self.pin = new_pin
        self.assertEqual(self.read(evidence=[self.issue("test"), self.issue("review")])["step"],
                         "stage")
        rows[-1]["source"] = "other"
        with self.assertRaises(ValueError):
            task.export(self.history, fresh)
        self.assertFalse(fresh.exists())
        rows.pop()
        self.card["source"] = "other"
        self.pin = task.export(self.history, fresh)
        fresh.replace(self.path)
        with self.assertRaises(ValueError):
            self.read(evidence=[self.issue("test", card=dict(self.card, source="permit.green"))])

    def test_closed_inputs(self):
        for change in (dict(state=dict(self.state, project="other")),
                       dict(state=dict(self.state, clean=1)), dict(state=dict(self.state, extra=0)),
                       dict(state=dict(self.state, head="0" * 40)),
                       dict(trust=dict(test="ci", review="ci")),
                       dict(cut=dict(self.cut, as_of=9)), dict(cut=dict(self.cut, known_at=9)),
                       dict(cut=dict(self.cut, act=1)), dict(cut=dict(self.cut, journal={"green": 1})),
                       dict(cut=dict(self.cut, extra=False)), dict(evidence=[self.test, self.test]),
                       dict(evidence=[self.test, self.review, self.test]),
                       dict(evidence=[list(self.test)]), dict(evidence=[(bytearray(self.test[0]),
                                                                        self.test[1])])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "^invalid$"):
                self.read(**change)

    def test_exact_wire_and_version(self):
        raw, digest = self.test
        record = self.record("test")
        self.assertEqual(raw, wire(record))
        for change in (dict(profile="task.basis/2.0.0"), dict(kind="deploy"), dict(issuer="a b"),
                       dict(extra=None), dict(head="0" * 40), dict(history="0" * 64),
                       dict(tree="A" * 40), dict(head="a" * 39), dict(passed=1),
                       dict(at=-1), dict(at=False), dict(until=2**53), dict(at=7.0),
                       dict(card=dict(self.card, rev=True)), dict(card=dict(self.card, rev=0))):
            bad = dict(record, **change)
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    basis.encode(bad)
                with self.assertRaisesRegex(ValueError, "^invalid$"):
                    self.read(evidence=[pinned(wire(bad))])
        for bad in (raw[:-1], raw + b"\n", b'{"at":7,' + raw[1:], b"\xff", b"[" * 1500,
                    raw.replace(b'"ci"', b'"\\u0063i"'), b"x" * 4097):
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                self.read(evidence=[pinned(bad)])
        with self.assertRaises(ValueError):
            self.read(evidence=[(self.review[0], digest)])
        with self.assertRaises(ValueError):
            task.validate(record)
        older = self.path.with_name("old.json")
        old_pin = task.export(example(), older)
        with self.assertRaises(ValueError):
            self.read(path=older, pin=old_pin)
        proposed = dict(self.card, owner=None, stage="proposed")
        self.assertEqual(self.issue("test", card=proposed)[0], wire(dict(record, card=proposed)))

    def test_fresh_receiver_supplies_local_rights_and_receipt(self):
        program = """
import sys
from pathlib import Path
from pim import basis, core
path, pin, scope, state, trust, pairs = core.loads(sys.stdin.buffer.read())
evidence = [(raw.encode("ascii"), digest) for raw, digest in pairs]
cut = dict(actor="bob", read=True, act=True, hidden=[], as_of=7, known_at=7,
           now=8, until=10, journal={})
for change in [{}, {"act": False}, {"journal": {"green": "pending"}}, {"read": False}]:
    view = basis.reopen(Path(path), pin, scope, dict(cut, **change), state, trust, evidence)
    print(core.dumps(view))
"""
        pairs = [(raw.decode("ascii"), digest) for raw, digest in (self.review, self.test)]
        args = [str(self.path), self.pin, self.scope, self.state, self.trust, pairs]
        output = subprocess.check_output([sys.executable, "-B", "-c", program], input=wire(args))
        views = [core.loads(line) for line in output.splitlines()]
        self.assertEqual([v["step"] for v in views], ["stage", "stop", "reconcile", "stop"])
        self.assertEqual(views[0], self.read())
        self.assertEqual(views[-1]["answer"]["sources"], [])
