"""Additional independent predictions, partial histories and carrier attacks."""

import json
import shutil
import sys
import tempfile
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import matrix as lib
from wire import inspect_artifact

from pim.core import Fault, validate
from pim.exchange import export, ingest
from pim.reader import replay


def fen():
    # Predictions fixed from the binding and R1/R2 before implementation review.
    instant = "2032-02-29T00:00:00Z"
    later = "2032-02-29T00:00:01Z"
    scope = ["dock", "west"]
    head = {
        "ref": "fen/rule/c",
        "kind": "decision",
        "scope": scope,
        "topic": "beacon",
        "actor": "Lin",
        "source": "order-c",
        "qualifiers": {},
        "effective_at": "2032-02-28T23:59:58Z",
        "recorded_at": "2032-02-28T23:59:59Z",
        "body": "Disable beacon.",
        "value": False,
        "reason": "Maintenance",
    }
    a = {
        "ref": "fen/lamp/a",
        "kind": "observation",
        "scope": scope,
        "topic": "beacon",
        "actor": "Bo",
        "source": "read-a",
        "qualifiers": {"environment": "fog"},
        "effective_at": instant,
        "recorded_at": instant,
        "verifies": "fen/rule/c",
        "outcome": "observed",
    }
    b = dict(
        a,
        ref="fen/lamp/b",
        scope=scope[::-1],
        source="read-b",
        recorded_at=later,
        outcome="mismatch",
    )
    h = {
        "version": "0.1",
        "selection": "history",
        "requires": [],
        "tombstones": [],
        "records": [b, head, a],
    }
    q = {
        "origin": "fen",
        "topic": "beacon",
        "scope": scope[::-1],
        "environment": "fog",
        "as_of": instant,
        "known_at": instant,
    }
    p = {"reviewed": True, "hidden": ["fen/lamp/b"]}
    expected = {
        "status": "confirmed",
        "decision": "fen/rule/c",
        "implementation": "observed",
        "evidence": "fen/lamp/a",
        "value": False,
        "reason": "Maintenance",
        "decision_source": "order-c",
        "evidence_source": "read-a",
        "body": "Disable beacon.",
        "trace": {"records": ["fen/rule/c", "fen/lamp/a"], "issue": None},
    }
    denied = dict(
        expected,
        implementation="unverified",
        evidence=None,
        evidence_source=None,
        trace={"records": ["fen/rule/c"], "issue": "denied"},
    )
    validate(h)
    lib.expect(replay(h, q, p), expected, "Fen/equality")
    lib.expect(replay(h, dict(q, known_at=later), p), denied, "Fen/denial")


def partial():
    h = deepcopy(lib.BASE["packet"])
    a, b = h["records"]
    a.pop("until")
    q = dict(lib.BASE["query"], known_at=b["recorded_at"])
    missing = dict(a)
    del missing["qualifiers"]
    other = dict(missing, ref="west/other/1")
    root = dict(a, ref="west/root/1")
    conflict = lib.empty("conflict")
    unknown = lib.empty("indeterminate")
    for label, rows, expected in [
        ("foreign", [a, dict(other, scope=["other"])], lib.decision(a)),
        ("future", [a, dict(other, recorded_at=lib.stamp(14))], lib.decision(a)),
        ("not started", [a, dict(other, effective_at=lib.stamp(14))], lib.decision(a)),
        ("predecessor", [missing, b], unknown),
        ("mixed", [a, root, other], unknown),
        ("included", [a, root, dict(other, qualifiers={})], conflict),
        (
            "excluded",
            [a, root, dict(other, qualifiers={"environment": "red"})],
            conflict,
        ),
        ("broken link", [a, dict(other, supersedes="west/missing/1")], conflict),
    ]:
        for order in (rows, rows[::-1]):
            lib.expect(replay(dict(h, records=order), q, lib.POLICY), expected, label)
    for count in (0, 1, 2):
        late = dict(b, recorded_at=lib.stamp(14))
        newest = dict(
            late, ref="west/switch/3", supersedes=b["ref"], recorded_at=lib.stamp(15)
        )
        packet = dict(h, records=[a, late, newest][: count + 1])
        validate(packet)
        lib.expect(replay(packet, q, lib.POLICY), lib.decision(a), "late additions")
    late["supersedes"] = "west/missing/1"
    lib.expect(
        replay(dict(h, records=[a, late]), q, lib.POLICY), conflict, "late invalid"
    )


def calendar(root):
    h = deepcopy(lib.SEED[1]["input"]["packet"])
    a, b = h["records"]
    a.update(
        effective_at="0001-01-01T00:00:00Z",
        recorded_at="0099-12-31T23:59:59Z",
        until="0100-01-01T00:00:01Z",
        accepts="west/plan/v",
    )
    b.update(
        effective_at=a["until"],
        recorded_at="0999-01-01T12:34:56Z",
        until="0999-12-31T23:59:59Z",
    )
    proposal = dict(a, ref="west/plan/v", kind="proposal")
    for key in ("accepts", "until", "end_derived_from"):
        del proposal[key]
    h.update(imported_at="0999-10-10T10:10:10Z", records=[b, proposal, a])
    for route in lib.ROUTES:
        dest = root / route
        original = lib.literal(h)
        export(deepcopy(h), route, dest)
        inspect_artifact(dest, route, h, lib.expect)
        accepted = root / (route + ".json")
        ingest(route, dest, accepted)
        lib.expect(
            lib.literal(json.loads(accepted.read_bytes())), original, "calendar import"
        )
    # Keep every integrity check consistent. Corrupt only explicit expiration.
    bundle = root / "damaged"
    shutil.copytree(root / "portable", bundle)
    name = "items/episode.jsonl"
    before = (bundle / name).read_bytes()
    marker = b'"expirationDate":"0999-12-31T23:59:59Z"'
    lib.expect(before.count(marker), 1, "expiry wire")
    for bad in (
        b"999-12-31T23:59:59Z",
        b"0999-02-29T00:00:00Z",
        b"0999-12-31T23:59:59.0Z",
    ):
        data = before.replace(marker, b'"expirationDate":"' + bad + b'"')
        (bundle / name).write_bytes(data)
        manifest = bundle / "manifest.json"
        m = json.loads(manifest.read_bytes())
        digest = sha256(data).hexdigest()
        m["files"][0].update(bytes=len(data), sha256=digest)
        checks = f"{digest}  {name}\n".encode()
        (bundle / "CHECKSUMS").write_bytes(checks)
        m["bundleDigest"] = sha256(checks).hexdigest()
        manifest.write_bytes((lib.literal(m) + "\n").encode())
        target = root / "refused"
        try:
            ingest("portable", bundle, target)
        except Fault as fault:
            lib.expect(str(fault), "invalid", "calendar refusal")
        else:
            raise AssertionError("malformed expiration accepted")
        lib.expect(target.exists(), False, "partial publication")


if __name__ == "__main__":
    fen()
    partial()
    with tempfile.TemporaryDirectory() as work:
        calendar(Path(work))
    print(
        "PASS Fen, partial precedence, snapshot stability, wire dates and malformed-date refusals"
    )
