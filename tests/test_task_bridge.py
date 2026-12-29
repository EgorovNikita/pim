import tempfile
import unittest
from pathlib import Path

from pim import compat, core, task_bridge


class Chain(unittest.TestCase):
    def test_limit_exception_and_current_policy(self):
        def row(kind, key, **extra):
            return dict(id=key, source="ref." + key, since=0, seen=0, kind=kind,
                        project="*" if kind == "requires" else "demo", **extra)

        history = dict(protocol="depbridge/1.0.0", facts=[
            row("requires", "edge", parent="root", child="leaf", minimum=7),
            row("version", "app", component="root", version=2**53-1),
            row("version", "lib", component="leaf", version=6),
            row("waiver", "permit", rule="edge", accept=6, until=12),
        ])
        queries = [dict(project="demo", root="root", qid=str(i), as_of=1, known_at=1,
                        local=dict(reviewed=True, hidden=hidden))
                   for i, hidden in enumerate([[], ["ref.permit"], []])]

        def run():
            h, q = task_bridge.intake(core.dumps(history).encode(), core.dumps(queries).encode())
            with tempfile.TemporaryDirectory() as work:
                path = Path(work) / "store"
                compat.export(h, path)
                self.assertNotIn(b"reviewed", path.read_bytes())
                return task_bridge.read(compat.receive(path), q)

        a, b, c = run()
        self.assertEqual([a["status"], b["status"], c["status"]], ["allow", "denied", "allow"])
        self.assertEqual(b["sources"], [])
        history["facts"][2]["version"] = 8
        history["facts"][3]["accept"] = 8
        self.assertEqual(run()[1]["status"], "allow")
        history["facts"][2]["source"] = "new"
        self.assertIn("new", run()[1]["sources"])
        history["facts"][1]["version"] += 1
        with self.assertRaises(ValueError):
            run()
        with self.assertRaises(ValueError):
            task_bridge.decode(b'{"x":0,"x":1}')
