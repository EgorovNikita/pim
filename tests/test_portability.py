"""Synthetic portability cases v1. Expectations are fixed independently of the reader."""
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pim import continuation, core, exchange, task
from pim.continuation_demo import example
from tests.fidelity import compare
from tests.test_task import linked

DENIED = dict(rev=None, goal=None, owner=None, sources=[], stage="denied", next="stop")


class Portability(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.policy = dict(actor="bob", read=True, act=True, now=8, until=9, hidden=[])

    def test_hidden_alias_blocks_answer_and_detail(self):
        for profile in (task.CARDS, task.CARDS_11, task.PROFILE):
            history = linked() if profile == task.PROFILE else example()
            history["profile"] = profile
            path = self.root / profile.replace("/", "-")
            pin = task.export(history, path)
            query = dict(scope=history["scope"], as_of=7, known_at=6)
            args = path, pin, query, dict(self.policy, hidden=["bob"]), {}
            rev = 6 if profile == task.PROFILE else 3
            for detail in (None, rev):
                with self.subTest(profile=profile, detail=detail):
                    self.assertEqual(continuation.read(*args, detail=detail), DENIED)
                    self.assertEqual(continuation.read(*args, detail=detail,
                                                       session=task.Session()), DENIED)

    def test_hidden_source_reused_as_goal(self):
        h = example()
        h["records"][0]["source"] = "green"
        q = dict(scope=h["scope"], as_of=7, known_at=7)
        session = task.Session()
        self.assertEqual(session.request(h, q, self.policy, {})["next"], "prepare")
        self.policy["hidden"] = ["green"]
        self.assertEqual(session.request(h, q, self.policy, {}), DENIED)
        self.assertEqual(session.request(h, q, self.policy, {}, detail=3), DENIED)

    def test_linked_support_alias_after_replacement(self):
        h = linked()
        q = dict(scope=h["scope"], as_of=6, known_at=6)
        self.assertEqual(task.answer(task.prepare(h, q, self.policy, {}))["next"], "prepare")
        # A previous owner's name is still part of the required support.
        self.policy["hidden"] = ["ada"]
        self.assertEqual(task.prepare(h, q, self.policy, {}, detail=6), {"stage": "denied"})

    def test_round_trip_and_fresh_policy(self):
        old = example()
        old["records"].append(old["records"][0].copy())
        source, target = self.root / "source", self.root / "target"
        old_pin = task.export(old, source)
        new = task.migrate_cards(source, old_pin, task.CARDS_11)
        self.assertEqual(core.dumps(new), core.dumps(dict(old, profile=task.CARDS_11)))
        new_pin = task.export(new, target)
        self.assertNotEqual(old_pin, new_pin)
        back = task.migrate_cards(target, new_pin, task.CARDS)
        self.assertEqual(core.dumps(back), core.dumps(old))
        with self.assertRaises(ValueError):
            task.receive(target, old_pin)

        def ask(path, pin, at, known, actor, **changes):
            query = dict(scope=old["scope"], as_of=at, known_at=known)
            policy = dict(self.policy, actor=actor, **changes)
            return continuation.read(path, pin, query, policy, {})

        for path, pin in [(source, old_pin), (target, new_pin)]:
            for at, known, actor, rev, stage, step in [
                (0, 7, "ada", None, "unknown", "wait"),
                (4, 4, "ada", 1, "approved", "prepare"),
                (4, 5, "ada", 2, "cancelled", "stop"),
                (7, 5, "ada", 3, "approved", "stop"),
                (7, 5, "bob", 3, "approved", "prepare"),
            ]:
                reply = ask(path, pin, at, known, actor)
                self.assertEqual((reply["rev"], reply["stage"], reply["next"]),
                                 (rev, stage, step))
            args = path, pin, 7, 5, "bob"
            for change in (dict(act=False), dict(until=8)):
                self.assertEqual(ask(*args, **change)["next"], "stop")
            for change in (dict(read=False), dict(hidden=["permit.green"])):
                self.assertEqual(ask(*args, **change), DENIED)

    def test_refuse_loss_conflict_and_resealed_substitution(self):
        old = example()
        path = self.root / "old"
        pin = task.export(old, path)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            task.migrate_cards(path, pin, "taskstate/9")
        with self.assertRaisesRegex(ValueError, "conflict"):
            task.export(dict(old, records=old["records"] + [
                dict(old["records"][0], owner="other")]), self.root / "conflict")
        for i, changed in enumerate([
            dict(old, scope=dict(old["scope"], task="other")),
            dict(old, records=old["records"][:-1]),
            dict(old, records=list(reversed(old["records"]))),
        ]):
            altered = self.root / str(i)
            task.export(changed, altered)
            with self.assertRaises(ValueError):
                task.migrate_cards(altered, pin, task.CARDS_11)

        card = old["records"][0]
        for src, dst, row in [
            (task.CARDS, task.CARDS_11, dict(card, rev=0)),
            (task.CARDS_11, task.CARDS, dict(card, owner=None, stage="proposed")),
        ]:
            path = self.root / dst.replace("/", "-")
            pin = task.export(dict(old, profile=src, records=[row]), path)
            with self.assertRaises(ValueError):
                task.migrate_cards(path, pin, dst)

    def test_atlas_inline_migration(self):
        vectors = Path(__file__).parent / "gates" / "vectors.jsonl"
        cases = map(core.loads, vectors.read_bytes().splitlines())
        packet = next(row["input"]["packet"] for row in cases if row["id"] == "A05")
        source, target = self.root / "inline", self.root / "core"

        def run(sample):
            source.write_bytes(core.dumps(sample).encode())
            return subprocess.run([sys.executable, "-B", "-m", "pim", "migrate",
                                   source, target], capture_output=True)

        self.assertEqual(run(packet).returncode, 0)
        compare(packet, exchange.receive("json", target), legacy=True)
        target = self.root / "refused"
        for sample, error in [
            (dict(packet, protocol_version="9"), b"unsupported"),
            (dict(packet, extra="would-be-lost"), b"invalid"),
        ]:
            result = run(sample)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stderr.strip(), error)
            self.assertFalse(target.exists())
