import subprocess
import sys
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pim import continuation, core, task
from pim.continuation_demo import example
from tests.test_task import linked

MAX = 2**53 - 1
DENIED = dict(rev=None, goal=None, owner=None, sources=[], stage="denied", next="stop")


class Continuation(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "task.json"
        self.history = example()
        self.pin = task.export(self.history, self.path)
        self.query = dict(scope=self.history["scope"], as_of=7, known_at=7)
        self.policy = dict(actor="bob", read=True, act=True, hidden=[], now=8, until=9)

    def ask(self, *, journal=None, **options):
        return continuation.read(self.path, self.pin, self.query, self.policy,
                                 {} if journal is None else journal, **options)

    def test_return_in_new_process(self):
        out = subprocess.check_output([sys.executable, "-B", "-m", "pim.continuation_demo"])
        rows = [core.loads(line) for line in out.splitlines()]
        self.assertEqual([(r["at"], r["actor"]) for r in rows],
                         [(4, "ada"), (5, "bob"), (7, "bob"), (8, "bob")])
        self.assertEqual([r["answer"] for r in rows], [
            dict(rev=1, goal="blue", owner="ada", stage="approved",
                 next="prepare", sources=["permit.blue"]),
            dict(rev=2, goal="blue", owner="ada", stage="cancelled",
                 next="stop", sources=["withdraw.blue"]),
            dict(rev=3, goal="green", owner="bob", stage="approved",
                 next="prepare", sources=["permit.green"]),
            dict(rev=3, goal="green", owner="bob", stage="approved",
                 next="reconcile", sources=["permit.green"]),
        ])

    def test_independent_cuts_and_live_authority(self):
        for at, known, rev, step in [(0, 7, None, "wait"), (2, 4, 1, "stop"),
                                     (2, 5, 2, "stop"), (6, 8, 2, "stop"),
                                     (7, 2, 1, "stop"), (7, 3, 3, "prepare")]:
            self.query.update(as_of=at, known_at=known)
            answer = self.ask()
            self.assertEqual((answer["rev"], answer["next"]), (rev, step))
        self.query["known_at"] = 7
        self.assertEqual(self.ask(detail=2), DENIED)
        self.assertEqual(self.ask(detail=3), {"records": self.history["records"][1:2]})
        for change in (dict(actor="ada"), dict(act=False), dict(until=8), dict(until=7)):
            previous = self.policy.copy()
            self.policy.update(change)
            self.assertEqual(self.ask()["next"], "stop")
            self.policy = previous
        for change in (dict(read=False), dict(hidden=["permit.green"])):
            previous = self.policy.copy()
            self.policy.update(change)
            self.assertEqual(self.ask(journal={"green": "pending"}), DENIED)
            self.assertEqual(self.ask(detail=3), DENIED)
            self.policy = previous
        self.assertEqual(self.ask(journal={"green": "pending"})["next"], "reconcile")
        self.assertEqual(self.ask(journal={"green": "done"})["next"], "stop")
        self.assertEqual(self.ask()["next"], "prepare")
        self.query["scope"] = dict(self.query["scope"], task="other")
        self.assertEqual(self.ask(), DENIED)
        self.assertEqual(self.ask(detail=3), DENIED)

    def test_linked_handover_and_observation(self):
        self.path = self.path.with_name("linked.json")
        h = linked()
        h["records"].pop()  # no execution receipt
        h["records"][-1]["about"] = "d"  # late observation for the prior owner
        self.pin = task.export(h, self.path)
        self.query.update(scope=h["scope"], known_at=6)
        self.assertEqual(self.ask()["next"], "prepare")
        self.assertEqual(self.ask(journal={"ship": "pending"})["next"], "reconcile")
        self.policy["actor"] = "ada"
        self.assertEqual(self.ask()["next"], "stop")
        self.policy["actor"] = "bob"
        self.query["known_at"] = 7
        self.assertEqual(self.ask()["next"], "reconcile")
        self.assertCountEqual(self.ask(detail=6)["records"], h["records"][:7])
        for hidden in ("src.d", "src.o", "src.f"):
            self.policy["hidden"] = [hidden]
            self.assertEqual(self.ask(), DENIED)
            self.assertEqual(self.ask(detail=6), DENIED)

    def test_unassigned_proposal_is_preserved(self):
        h = dict(example(), profile=task.CARDS_11)
        row = h["records"][1]
        row.update(stage="proposed", owner=None)
        self.path = self.path.with_name("proposal.json")
        self.pin = task.export(h, self.path)
        self.assertEqual(core.dumps(task.receive(self.path, self.pin)), core.dumps(h))
        self.assertEqual(self.ask(), dict(rev=3, goal="green", owner=None,
                                          stage="proposed", next="wait", sources=["permit.green"]))
        self.assertEqual(self.ask(detail=3), {"records": [row]})
        self.assertEqual(self.ask(journal={"green": "pending"})["next"], "reconcile")
        self.policy["hidden"] = ["permit.green"]
        self.assertEqual(self.ask(), DENIED)
        self.assertEqual(self.ask(detail=3), DENIED)
        with self.assertRaises(ValueError):
            task.validate(dict(h, profile=task.CARDS))
        for stage in ("approved", "executed", "cancelled"):
            row["stage"] = stage
            with self.assertRaises(ValueError):
                task.validate(h)
        row.update(stage="proposed", owner="ada", rev=0)
        task.validate(dict(h, profile=task.CARDS))
        with self.assertRaises(ValueError):
            task.validate(h)

    def test_current_pin_and_complete_evidence(self):
        self.assertEqual(self.ask()["next"], "prepare")
        doc = core.loads(self.path.read_bytes())
        ext = doc["extensions"][task.EXTENSION]

        def reseal(h):
            pin = sha256(core.dumps(h).encode()).hexdigest()
            ext.update(history=h, sha256=pin)
            self.path.write_bytes(core.dumps(doc).encode())
            return pin

        changed = deepcopy(self.history)
        changed["records"][1]["source"] = "different"
        reseal(changed)  # same action, different evidence
        for detail in (None, 3):
            with self.assertRaises(ValueError):
                self.ask(detail=detail)
        broken = linked()
        del broken["records"][1]  # remove the fact cited by both proposals
        self.query["scope"] = broken["scope"]
        for h in (broken, dict(linked(), profile="task.memory/2"), dict(linked(), read=True)):
            self.pin = reseal(h)
            with self.assertRaises(ValueError):
                self.ask()

    def test_lossless_transfer_in_fresh_receiver(self):
        cards = example()
        cards["records"][1].update(rev=MAX, since=MAX, seen=0)
        cards["records"].append(cards["records"][0].copy())
        unassigned = dict(example(), profile=task.CARDS_11)
        unassigned["records"][0].update(stage="proposed", owner=None)
        graph = linked()
        graph["records"].reverse()
        graph["records"][0].update(rev=MAX, seen=MAX, since=MAX)
        for i, h in enumerate((cards, unassigned, graph)):
            path = self.path.with_name(f"sample{i}")
            pin = task.export(h, path)
            recovered = subprocess.check_output([
                sys.executable, "-B", "-c",
                "import sys; from pathlib import Path; from pim import core, task; "
                "h = task.receive(Path(sys.argv[1]), sys.argv[2]); "
                "sys.stdout.buffer.write(core.dumps(h).encode())", str(path), pin,
            ])
            self.assertEqual(recovered, core.dumps(h).encode())

    def test_bad_file_or_pin_never_falls_back_to_last_answer(self):
        self.assertEqual(self.ask()["next"], "prepare")
        raw = self.path.read_bytes()
        for bad in (b"{", raw.replace(b'"seen":1', b'"seen":1,"seen":1'),
                    raw.replace(b'"seen":1', b'"seen":true')):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                self.ask()
        self.path.write_bytes(raw)
        valid = self.pin
        self.pin = "0" * 64
        with self.assertRaises(ValueError):
            self.ask(detail=3)
        self.pin = valid
        self.path.unlink()
        with self.assertRaises(ValueError):
            self.ask()

    def test_closed_requests(self):
        for field in ("as_of", "known_at", "now", "until"):
            obj = self.query if field in self.query else self.policy
            for bad in (False, 1.0, -1, MAX + 1):
                previous = obj[field]
                obj[field] = bad
                with self.assertRaises(ValueError):
                    self.ask()
                obj[field] = previous
        for key in ("known_at", "as_of"):
            self.query[key] = 9
            with self.assertRaises(ValueError):
                self.ask(detail=3)
            self.query[key] = 7
        with self.assertRaises(ValueError):
            self.ask(journal={"green": "lost"})
        with self.assertRaises(ValueError):
            self.ask(detail=True)
        self.query.update(as_of=MAX, known_at=MAX)
        self.policy.update(now=MAX, until=MAX)
        self.assertEqual(self.ask()["next"], "stop")

    def test_budget_survives_reopen(self):
        local = task.Session(1024)
        self.assertEqual(self.ask(session=local), self.ask())
        exact = task.Session(1024 - local.remaining)
        self.assertEqual(self.ask(session=exact), self.ask())
        self.assertEqual(exact.remaining, 0)
        self.assertEqual(self.ask(session=exact, detail=3), {"missing": ["records"]})
        self.assertEqual(self.ask(session=exact), {"missing": ["support"]})
        self.assertEqual(exact.requests, 3)
