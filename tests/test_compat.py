"""Profile-level checks. Discovered by the existing offline Verify job."""

import subprocess
import sys
import unittest
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pim import compat, core, exchange, reader

ROOT = Path(__file__).resolve().parents[1]
PRESS = (ROOT / "examples/press.json").read_bytes()
BASE = ["check", "compose", "host", "inspect", "lint", "page", "print", "type"]
SCANS = ["manual-A", "manual-B", "manual-C", "manual-D", "scan-1", "scan-2", "scan-3", "scan-4"]


def request(at=12, known=14, hidden=(), reviewed=True, **changes):
    return dict(
        dict(qid="job", project="folio", root="press", as_of=at, known_at=known,
             local=dict(hidden=list(hidden), reviewed=reviewed)),
        **changes,
    )


def chain(size):
    return dict(protocol="depbridge/1.0.0", facts=[
        dict(kind="requires", parent=str(i), child=str(i + 1), minimum=0,
             id=f"r{i}", source=f"s{i}", project="*", since=0, seen=0)
        for i in range(size)
    ])


def line(obj):
    return (core.dumps(obj) + "\n").encode()


class Profile(unittest.TestCase):
    def setUp(self):
        self.history = compat.loads(PRESS)
        self.rows = self.history["facts"]

    def expect(self, query, status, evidence=(), sources=()):
        before = line([self.history, query])
        result = compat.decide(self.history, query)
        self.assertEqual(line(result), line(dict(
            qid=query["qid"], status=status, evidence=sorted(evidence), sources=sorted(sources)
        )))
        self.assertEqual(line([self.history, query]), before)

    def test_two_inclusive_cuts_and_exclusive_end(self):
        for at, known in [(7, 14), (8, 4), (20, 14)]:
            self.expect(request(at, known), "block", BASE, SCANS)
        for at, known in [(8, 5), (9, 14), (10, 13), (19, 13)]:
            self.expect(request(at, known), "allow", BASE + ["permit"], SCANS + ["ticket-8"])
        self.expect(request(10, 14), "block", BASE + ["permit", "cancel"],
                    SCANS + ["ticket-8", "ticket-9"])

    def test_same_query_different_history(self):
        # Dropping registration or keeping only the final state loses a distinction.
        for key, value in [("seen", 15), ("since", 13)]:
            changed = deepcopy(self.history)
            changed["facts"][-1][key] = value
            query = request()
            self.assertEqual(compat.decide(changed, query)["status"], "allow")
            self.assertEqual(compat.decide(self.history, query)["status"], "block")
            self.assertEqual(compat.decide(changed, request(18, 18)),
                             compat.decide(self.history, request(18, 18)))

    def test_policy_is_local_and_denial_is_empty(self):
        for query in [request(hidden=["ticket-9"]), request(hidden=["scan-4"]),
                      request(hidden=["manual-D"]), request(reviewed=False)]:
            self.assertEqual(line(compat.prepare(self.history, query)),
                             b'{"denied":true,"qid":"job"}\n')
            self.expect(query, "denied")
        self.expect(request(), "block", BASE + ["permit", "cancel"],
                    SCANS + ["ticket-8", "ticket-9"])
        self.expect(request(known=13, hidden=["ticket-9"]), "allow",
                    BASE + ["permit"], SCANS + ["ticket-8"])

    def test_packet_minimizes_disclosure_and_has_no_aliases(self):
        self.rows.append(dict(self.rows[0], parent="other", child="node",
                              id="private", source="restricted"))
        self.rows.append(dict(self.rows[7], id="foreign", source="elsewhere", project="book"))
        packet = compat.prepare(self.history, request(hidden=["restricted", "elsewhere"]))
        self.assertEqual(packet, dict(qid="job", root="press", facts=self.rows[:10]))
        packet["facts"][0]["id"] = "changed"
        self.assertEqual(self.rows[0]["id"], "compose")
        for bad in [dict(qid="job", denied=1), dict(qid="job", denied=True, facts=[]),
                    dict(packet, local={}), dict(packet, root="fonts")]:
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.answer(bad)

    def test_conflict_precedes_missing_and_unmet(self):
        self.rows.append(dict(self.rows[7], id="second", source="scan-5"))
        self.rows.pop(4)  # Missing root. Even equal installed copies require both citations.
        base = [x for x in BASE if x != "host"] + ["second"]
        scans = [x for x in SCANS if x != "scan-1"] + ["scan-5"]
        self.expect(request(), "unknown", base + ["permit", "cancel"],
                    scans + ["ticket-8", "ticket-9"])
        self.rows[-1]["version"] = 4
        self.expect(request(hidden=["ticket-8"]), "conflict", base, scans)
        self.expect(request(hidden=["scan-5"]), "denied")

    def test_same_status_requires_different_evidence(self):
        # The same failed minimum before the waiver and after its withdrawal.
        early = compat.decide(self.history, request(at=7))
        later = compat.decide(self.history, request(at=12))
        self.assertEqual(early["status"], later["status"])
        self.assertEqual(set(later["evidence"]) - set(early["evidence"]), {"permit", "cancel"})
        self.assertEqual(set(later["sources"]) - set(early["sources"]), {"ticket-8", "ticket-9"})

    def test_waiver_is_scoped_to_rule_project_and_exact_version(self):
        for field, value in [("accept", 5), ("rule", "check"), ("project", "book")]:
            self.history = compat.loads(PRESS)
            self.history["facts"][8][field] = value
            if field == "project":
                self.history["facts"][9][field] = value
            self.expect(request(known=13, hidden=["ticket-8"]), "block", BASE, SCANS)
        self.history = compat.loads(PRESS)
        self.history["facts"][3]["minimum"] = 7
        self.expect(request(known=13), "block", BASE + ["permit"], SCANS + ["ticket-8"])

    def test_reachability_and_shared_child(self):
        self.expect(request(root="fonts"), "allow", ["type"], ["scan-4"])
        self.expect(request(root="preflight"), "allow", ["lint", "type", "check"],
                    ["scan-3", "scan-4", "manual-D"])
        self.rows[0]["seen"] = 15
        self.expect(request(hidden=["manual-A", "ticket-9"]), "allow",
                    ["host", "inspect", "lint", "check", "type"],
                    ["scan-1", "manual-B", "scan-3", "manual-D", "scan-4"])
        self.rows[1]["since"] = 13
        self.expect(request(), "allow", ["host"], ["scan-1"])
        self.expect(request(project="empty"), "unknown")

    def test_missing_project_and_reversed_order(self):
        self.rows.reverse()
        self.expect(request(project="empty"), "unknown",
                    ["check", "compose", "inspect", "print"], SCANS[:4])
        self.expect(request(), "block", BASE + ["permit", "cancel"],
                    SCANS + ["ticket-8", "ticket-9"])


class Validation(unittest.TestCase):
    def test_lexical(self):
        for raw in [b'{"x":{"name":1,"name":2}}', b'{"x":0,"\\u0078":1}',
                    b'1.0', b'1e0', b'NaN', b'-Infinity', b'null', b'-1',
                    b'9007199254740992', b'"\\ud800"', b'"\xff"', b'\xef\xbb\xbf{}',
                    b'{}{}', b'[' * 5000, '{}']:
            with self.subTest(raw=str(raw)[:40]), self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.loads(raw)
        self.assertEqual(compat.loads(b'[0,9007199254740991]'), [0, 2**53 - 1])

    def test_invalid_facts_before_denial(self):
        for position, field, value in [
            (0, "source", "manual-B"), (1, "id", "compose"), (1, "project", "folio"),
            (3, "minimum", False), (4, "version", 1.0), (5, "component", "absent"),
            (7, "seen", 2**53), (7, "since", -1), (7, "project", "*"),
            (8, "kind", []), (8, "rule", "absent"), (8, "rule", "page"),
            (8, "until", 8), (8, "accept", None), (9, "project", "book"),
            (9, "waiver", "print"), (9, "waiver", "missing"), (0, "child", "press"),
            (4, "source", "x" * 97), (0, "local", {}), (5, "id", "id\n")
        ]:
            history = compat.loads(PRESS)
            history["facts"][position][field] = value
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.decide(history, request(at=0, reviewed=False))

    def test_global_validation(self):
        history = compat.loads(PRESS)
        rows = history["facts"]
        for invalid in [dict(history, protocol="depgraph/2.0.0"), dict(history, hidden=[]),
                        dict(history, facts=[]), dict(history, facts=[rows[4]]),
                        dict(history, protocol="depbridge/1.0.0"), {}, None]:
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.validate(invalid)
        for extra in [rows[0], rows[8], rows[9], dict(rows[0], parent="fonts", child="press")]:
            bad = dict(history, facts=rows + [dict(extra, id="fresh", source="new")])
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.validate(bad)

    def test_topology_limits(self):
        for size in (1, 8):
            h = chain(size)
            h["facts"].reverse()
            compat.validate_batch(h, [request(root="0")])
            with self.assertRaises(ValueError):
                compat.decide(h, request(root="1"))
        split = chain(2)
        split["facts"][1]["parent"] = "other"
        for bad in (chain(0), chain(9), split):
            with self.assertRaises(ValueError):
                compat.validate(bad)
        deep = dict(chain(4096), protocol="depgraph/1.0.0")
        row = compat.decide(deep, request(root="0"))
        self.assertEqual((row["status"], len(row["evidence"])), ("unknown", 4096))
        with self.assertRaises(ValueError):
            compat.validate(dict(chain(4097), protocol=deep["protocol"]))

    def test_unreachable_cycle_is_invalid(self):
        history = compat.loads(PRESS)
        history["facts"] += [
            dict(history["facts"][0], id="a", source="sa", parent="x", child="y", seen=99),
            dict(history["facts"][0], id="b", source="sb", parent="y", child="x", seen=99),
        ]
        with self.assertRaisesRegex(ValueError, "^invalid$"):
            compat.decide(history, request())

    def test_query_and_batch(self):
        history = compat.loads(PRESS)
        for batch in [[], [request(), request()], [request(at=True)], [request(known=None)],
                      [request(qid="")], [request(project="*")], [request(reviewed=1)],
                      [request(hidden=["host"])], [request(hidden=["scan-1"] * 2)],
                      [request(root="absent")], [request(extra=1)], [dict(request(), local={})]]:
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.validate_batch(history, batch)
        many = [request(qid=str(i)) for i in range(4097)]
        compat.validate_batch(history, many[:-1])
        with self.assertRaises(ValueError):
            compat.validate_batch(history, many)


class Transfer(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "transfer.json"
        self.history = compat.loads(PRESS)

    def test_native_mapping_and_legacy_reader(self):
        self.history["facts"][0]["minimum"] = 2**53 - 1
        self.history["facts"].reverse()
        compat.export(self.history, self.path)
        doc = exchange.receive("json", self.path)
        self.assertEqual(self.path.read_bytes(), line(doc))
        self.assertEqual(doc["records"], [])
        self.assertEqual(doc["extensions"], {"compat.history.v1": {
            "history": self.history,
            "sha256": sha256(core.dumps(self.history).encode()).hexdigest(),
        }})
        self.assertEqual(line(compat.receive(self.path)), line(self.history))
        query = dict(origin="test", scope=["folio"], topic="press", environment="test",
                     as_of="2026-01-01T00:00:00Z", known_at="2026-01-01T00:00:00Z")
        self.assertEqual(reader.replay(doc, query, dict(reviewed=True, hidden=[])),
                         reader.empty("unknown"))

    def test_reject_hard_link_until_only_one_name_remains(self):
        compat.export(self.history, self.path)
        alias = self.path.with_name("alias.json")
        alias.hardlink_to(self.path)
        try:
            self.assertEqual(self.path.stat().st_nlink, 2)
            for path in (self.path, alias):
                with self.subTest(path=path.name), self.assertRaisesRegex(ValueError, "^invalid$"):
                    compat.receive(path)
        finally:
            alias.unlink()
        self.assertEqual(self.path.stat().st_nlink, 1)
        self.assertEqual(line(compat.receive(self.path)), line(self.history))

    def test_stage_and_publication_failures(self):
        with patch.object(exchange, "write", lambda path, obj: path.write_bytes(b"{}")):
            with self.assertRaises(ValueError):
                compat.export(self.history, self.path)
        with patch.object(exchange.os, "link", side_effect=OSError):
            with self.assertRaises(ValueError):
                compat.export(self.history, self.path)
        with self.assertRaises(ValueError):
            compat.export(dict(self.history, local={}), self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [])
        self.path.write_bytes(b"occupied")
        with self.assertRaises(ValueError):
            compat.export(self.history, self.path)
        self.assertEqual(self.path.read_bytes(), b"occupied")

    def test_integrity_shape_and_wrong_version(self):
        compat.export(self.history, self.path)
        original = self.path.read_bytes()
        doc = compat.loads(original)
        ext = doc["extensions"]["compat.history.v1"]
        changed = dict(self.history, facts=self.history["facts"][::-1])
        new_version = dict(self.history, protocol="depgraph/2.0.0")
        for raw in [
            b"{", original.replace(b'"seen":0', b'"seen":0,"seen":0', 1),
            line(dict(doc, version="0.2")), line(dict(doc, requires=["optional"])),
            line(dict(doc, imported_at="2026-01-01T00:00:00Z")),
            line(dict(doc, records=[{}])), line(dict(doc, extensions={})),
            line(dict(doc, extensions={"compat.history.v2": ext})),
            line(dict(doc, extensions={**doc["extensions"], "extra.policy": {}})),
        ]:
            self.path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.receive(self.path)
        for replacement in [
            dict(ext, history=changed), dict(ext, sha256="0" * 64), dict(ext, local={}),
            dict(history=new_version, sha256=sha256(core.dumps(new_version).encode()).hexdigest()),
        ]:
            self.path.write_bytes(line(dict(doc, extensions={"compat.history.v1": replacement})))
            with self.assertRaisesRegex(ValueError, "^invalid$"):
                compat.receive(self.path)
        with self.assertRaisesRegex(ValueError, "^invalid$"):
            compat.receive(self.path.parent)

    def _isolated(self, code, payload):
        prelude = (
            "import sys; from pathlib import Path; "
            "sys.path.insert(0, sys.argv[1]); from pim import compat, core; "
        )
        with TemporaryDirectory() as cwd:
            return subprocess.run(
                [sys.executable, "-I", "-B", "-c", prelude + code, str(ROOT)],
                input=line(payload), cwd=cwd, check=True, stdout=subprocess.PIPE,
            ).stdout

    def test_receiver_and_single_packet_readers_in_new_processes(self):
        compat.export(self.history, self.path)
        recovered = self._isolated(
            "h = compat.receive(Path(compat.loads(sys.stdin.buffer.read()))); "
            "print(core.dumps(h), end='')", str(self.path),
        )
        self.assertEqual(recovered, core.dumps(self.history).encode())
        history = compat.loads(recovered)
        for query in [request(), request(hidden=["ticket-9"])]:
            packet = compat.prepare(history, query)
            result = self._isolated(
                "p = compat.loads(sys.stdin.buffer.read()); "
                "print(core.dumps(compat.answer(p)), end='')", packet,
            )
            self.assertEqual(result, core.dumps(compat.decide(self.history, query)).encode())
