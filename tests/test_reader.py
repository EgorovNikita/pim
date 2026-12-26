import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

from pim.core import HEADER, ROOT, SCHEMA, Fault, dumps, loads, shape, validate
from pim.exchange import read
from pim.legacy import migrate
from pim.reader import replay


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.h = read(Path("examples/beacon.json"))
        self.q = dict(
            scope=["project:beacon", "space:lab"],
            origin="west",
            topic="feature.enabled",
            environment="staging",
            as_of="2026-03-16T00:00:00Z",
            known_at="2026-03-16T00:00:00Z",
        )
        self.local = dict(reviewed=True, hidden=[])

    def test_schema(self):
        Draft202012Validator.check_schema(SCHEMA)
        for file in ("atlas", "beacon"):
            ROOT.validate(validate(read(Path(f"examples/{file}.json"))))
        shape("query", self.q)
        shape("local", self.local)
        shape("response", replay(self.h, self.q, self.local))

    def test_json_boundary(self):
        for bad in (
            b'{"v":1,"v":true}',
            b"{",
            b"NaN",
            b"1.0",
            b"1e0",
            b"9007199254740992",
            b'"\\udfff"',
            b'"\xff"',
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                loads(bad)

    def test_envelope_precedence(self):
        for attrs in [
            dict(version="2", imported_at="bad"),
            dict(selection="snapshot", extra=True),
        ]:
            packet = dict(self.h, **attrs)
            self.assertEqual(replay(packet, self.q, self.local)["status"], "invalid")
            self.assertEqual(replay(packet, self.q)["status"], "unreviewed")
        self.assertEqual(
            replay(dict(self.h, version="2"), self.q, self.local)["status"],
            "unsupported",
        )

    def test_legacy_rejects_lost_origin_and_non_arrays(self):
        packet = loads(Path("tests/gates/vectors.jsonl").read_bytes().splitlines()[0])[
            "input"
        ]["packet"]
        for updates in (
            dict(memories={}),
            dict(memories=""),
            dict(memories=[]),
            dict(origin="bad/store"),
        ):
            with self.subTest(updates=updates), self.assertRaises(Fault):
                migrate(dict(packet, **updates))

    def test_record_errors(self):
        for fields in [
            dict(value=None),
            dict(value=1.0),
            dict(value=2**53),
            dict(extensions={"source": "forged"}),
            dict(extensions={"pim.scope": 1}),
            dict(effective_at="2026-02-29T00:00:00Z"),
            dict(until="2026-03-01T00:00:00Z"),
            dict(ref="west/x"),
            dict(ref="west/x/1\n"),
            dict(ref="west/x/1/2"),
            dict(accepts="west/switch/2"),
            dict(scope=["s", "s"]),
            dict(source=""),
        ]:
            h = deepcopy(self.h)
            h["records"][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate(h)

    def test_missing_conditions_never_export(self):
        for i in range(3):
            h = deepcopy(self.h)
            del h["records"][i]["qualifiers"]
            self.assertFalse(ROOT.is_valid(h))
            with self.assertRaises(Fault):
                validate(h)
            answer = replay(h, self.q, self.local)
            self.assertEqual(
                answer["status"], "confirmed" if i == 2 else "indeterminate"
            )
            self.assertEqual(answer["implementation"], "unverified")

    def test_distinct_scalars_conflict(self):
        first = self.h["records"][0]
        self.h["records"].append(dict(first, value=1))
        self.assertEqual(replay(self.h, self.q, self.local)["status"], "conflict")

    def test_diagnostics_isolated(self):
        before = replay(self.h, self.q, self.local)
        other = dict(
            self.h["records"][0], scope=["private"], source="secret", value=None
        )
        self.h["records"].append(other)
        self.assertEqual(before, replay(self.h, self.q, self.local))
        with self.assertRaises(ValueError):
            validate(self.h)
        self.assertEqual(replay(self.h, self.q)["status"], "unreviewed")

    def test_denial_redacts_trace(self):
        self.local["hidden"] = ["west/probe/1"]
        out = replay(self.h, self.q, self.local)
        self.assertEqual(out["trace"], dict(records=["west/switch/2"], issue="denied"))
        for token in ("trace@1", "west/probe/1", "observed"):
            self.assertNotIn(token, dumps(out))
        self.local["hidden"].append("west/switch/2")
        out = replay(self.h, self.q, self.local)
        self.assertEqual(out["status"], "source_unavailable")
        self.assertEqual(out["trace"]["records"], [])
        self.assertNotIn("west/", dumps(out))

    def test_effective_then_registration(self):
        check = self.h["records"][-1]
        self.h["records"].append(
            dict(
                check,
                ref="west/probe/2",
                outcome="mismatch",
                recorded_at=self.q["as_of"],
            )
        )
        self.assertEqual(
            replay(self.h, self.q, self.local)["implementation"], "mismatch"
        )
        self.h["records"][-1]["effective_at"] = "2026-03-14T00:00:00Z"
        self.assertEqual(
            replay(self.h, self.q, self.local)["implementation"], "observed"
        )


def stamp(date):
    return date + "T00:00:00Z"


class PredictedCases(unittest.TestCase):
    """Predictions specified independently before access to reader or outputs."""

    policy = dict(reviewed=True, hidden=[])

    def test_cove(self):
        oak = dict(
            topic="pump",
            actor="Lin",
            scope=["delta"],
            kind="decision",
            qualifiers={},
            ref="cove/pump/oak",
            source="ledger7",
            value=False,
            effective_at=stamp("2031-07-01"),
            recorded_at=stamp("2031-07-01"),
            until=stamp("2031-07-09"),
            end_derived_from="cove/pump/elm",
        )
        elm = dict(
            oak,
            ref="cove/pump/elm",
            value=0,
            source="ledger8",
            supersedes=oak["ref"],
            effective_at=oak["until"],
            recorded_at=stamp("2031-07-15"),
            qualifiers={"environment": "blue"},
        )
        del elm["until"], elm["end_derived_from"]
        h = validate(dict(HEADER, records=[elm, oak]))
        for env, date, chosen in [
            ("blue", "14", oak),
            ("blue", "15", elm),
            ("red", "15", oak),
        ]:
            q = dict(
                topic="pump",
                origin="cove",
                scope=["delta"],
                environment=env,
                as_of=oak["until"],
                known_at=stamp("2031-07-" + date),
            )
            answer = replay(h, q, self.policy)
            self.assertEqual(answer["status"], "confirmed")
            self.assertEqual(
                answer["trace"], dict(records=[chosen["ref"]], issue="absent")
            )
            self.assertEqual(answer["decision_source"], chosen["source"])
            self.assertEqual(dumps(answer["value"]), dumps(chosen["value"]))
            self.assertEqual(answer["implementation"], "unverified")

    def test_dune(self):
        def row(ref, day, source, kind="decision", **kw):
            instant = stamp(f"2034-11-{day:02}")
            return dict(
                ref="dune/" + ref,
                topic="bell",
                actor="Lin",
                scope=["jetty", "reef"],
                effective_at=instant,
                recorded_at=instant,
                source=source,
                kind=kind,
                qualifiers={} if kind == "decision" else {"environment": "west"},
                **kw,
            )

        ash = row("bell/ash", 1, "logA", value="A")
        fir = row("bell/fir", 2, "logB", value="B", supersedes=ash["ref"])
        pine = dict(row("bell/pine", 12, "logC"), scope=["reef"])
        early = row(
            "test/early",
            5,
            "meter5",
            "observation",
            outcome="mismatch",
            verifies=fir["ref"],
        )
        late = row(
            "test/late",
            10,
            "meter10",
            "observation",
            outcome="observed",
            verifies=ash["ref"],
        )
        h = validate(dict(HEADER, records=[pine, early, fir, late, ash]))
        q = dict(
            origin="dune",
            topic="bell",
            environment="west",
            scope=["reef", "jetty"],
            as_of=stamp("2034-11-20"),
            known_at=stamp("2034-11-20"),
        )
        out = replay(h, q, self.policy)
        self.assertEqual(
            out,
            dict(
                status="confirmed",
                decision=fir["ref"],
                value="B",
                body=None,
                reason=None,
                decision_source="logB",
                evidence=early["ref"],
                evidence_source="meter5",
                implementation="mismatch",
                trace=dict(records=[fir["ref"], early["ref"]], issue=None),
            ),
        )
        early["verifies"] = pine["ref"]
        out = replay(h, q, self.policy)
        self.assertEqual(out["status"], "conflict")
        self.assertEqual(out["trace"], dict(records=[], issue="conflict"))
        self.assertEqual(out["implementation"], "unverified")
        self.assertIsNone(out["decision"])
        with self.assertRaises(Fault):
            validate(h)
