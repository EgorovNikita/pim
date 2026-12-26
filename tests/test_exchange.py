import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import portable_memory as pm

from pim.core import dumps, loads
from pim.exchange import export, ingest, read, receive, write
from pim.reader import replay


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "accepted.json"
        self.h = read(Path("examples/beacon.json"))

    def command(self, *args, ok=True):
        proc = subprocess.run([sys.executable, "-m", "pim", *args], capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        return proc.stdout

    def test_quick_start(self):
        path = self.root / "atlas"
        self.command("validate", "examples/atlas.json")
        self.command("export", "omp", "examples/atlas.json", path)
        self.command("import", "omp", path, self.dest)
        out = loads(
            self.command(
                "replay", self.dest, "examples/query.json", "examples/policy.json"
            )
        )
        self.assertEqual(out["implementation"], "observed")
        self.assertIsNone(out["reason"])
        lines = self.command("demo").decode().splitlines()[1:]
        self.assertEqual(
            [line.split()[-2:] for line in lines],
            [
                ["D1", "unverified"],
                ["D2", "unverified"],
                ["D2", "mismatch"],
                ["D2", "observed"],
                ["D2", "unverified"],
                ["D2", "unverified"],
            ],
        )

    def test_unicode_and_extensions(self):
        self.h["extensions"] = {
            "vendor.text": {"message": "\u4f60\u597d \U0001f338", "approved": True}
        }
        self.h["records"][1].update(
            body="caf\u00e9\n\u03b1\u2028\u0301",
            value="",
            extensions={"vendor.misc": [None, False, 1, "true"]},
        )
        self.h["imported_at"] = "2026-04-04T00:00:00Z"
        for via in ("json", "omp", "portable"):
            path = self.root / via
            export(self.h, via, path)
            h = receive(via, path)
            self.assertEqual(dumps(h), dumps(self.h))
            self.assertEqual(replay(h, {}, None)["status"], "unreviewed")

    def test_bad_inventory_then_valid_import(self):
        path = self.root / "omp"
        export(self.h, "omp", path)
        manifest = path / "manifest.json"
        m = read(manifest)
        for files in (
            None,
            [],
            [dict(m["files"][0], count=4)],
            [dict(m["files"][0], path="../other")],
        ):
            bad = dict(m, files=files)
            if files is None:
                del bad["files"]
            write(manifest, bad)
            self.command("import", "omp", path, self.dest, ok=False)
            self.assertFalse(self.dest.exists())
        write(manifest, m)
        self.command("import", "omp", path, self.dest)
        original = self.dest.read_bytes()
        self.command("import", "omp", path, self.dest, ok=False)
        self.assertEqual(self.dest.read_bytes(), original)

    def test_omp_tampering(self):
        path = self.root / "omp"
        export(self.h, "omp", path)
        stream = path / "memories.jsonl"
        before = stream.read_bytes()
        rows = [loads(line) for line in before.splitlines()]
        self.assertEqual(rows[1]["identifier"], rows[0]["identifier"])
        self.assertEqual(rows[2]["links"][1]["rev"], "2")
        self.assertIs(rows[1]["x_pim"]["value"], False)
        for bad in (
            before.replace(b'"rev":"2","target"', b'"rev":"3","target"'),
            before.replace(b'"x_pim"', b'"lost"'),
            before.replace(b'"qualifiers":{},', b""),
            before.replace(b'"kind":', b'"kind":null,"kind":'),
        ):
            self.assertNotEqual(before, bad)
            stream.write_bytes(bad)
            self.command("import", "omp", path, self.dest, ok=False)
            self.assertFalse(self.dest.exists())
        stream.write_bytes(before.replace(b"memo@2", b"changed"))
        self.command("import", "omp", path, self.dest)
        self.assertEqual(read(self.dest)["records"][1]["source"], "changed")

    def test_sdk_structural_loss_even_with_valid_checksums(self):
        path = self.root / "portable"
        export(self.h, "portable", path)
        stream = path / "items/episode.jsonl"
        raw = stream.read_bytes()
        self.assertTrue(pm.BundleValidator().validate(path).ok)
        rows = [loads(line) for line in raw.splitlines()]
        self.assertEqual(rows[0]["x_pim"]["verifies"], "west/switch/2")
        self.assertEqual(rows[2]["sourceID"], "memo@2")
        self.assertEqual(rows[2]["mentionTime"], "2026-03-14T00:00:00Z")
        stream.write_bytes(raw.replace(b"memo@2", b"fake@2"))
        self.command("import", "portable", path, self.dest, ok=False)
        # Recompute carrier integrity after semantic damage.
        del rows[0]["x_pim"]["verifies"]
        data = b"".join((dumps(r) + "\n").encode() for r in rows)
        stream.write_bytes(data)
        m = read(path / "manifest.json")
        entry = m["files"][0]
        entry.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        checksums = (entry["sha256"] + "  " + entry["path"] + "\n").encode()
        (path / "CHECKSUMS").write_bytes(checksums)
        m.update(bundleDigest=hashlib.sha256(checksums).hexdigest())
        write(path / "manifest.json", m)
        self.assertTrue(pm.BundleValidator().validate(path).ok)
        self.command("import", "portable", path, self.dest, ok=False)
        self.assertFalse(self.dest.exists())

    def test_native_bad_then_good(self):
        src = self.root / "incoming"
        for extra in (
            dict(version="1"),
            dict(requires=["future"]),
            dict(selection="snapshot"),
            dict(tombstones=[{}]),
            dict(reviewed=True),
        ):
            write(src, dict(self.h, **extra))
            with self.assertRaises(ValueError):
                ingest("json", src, self.dest)
            self.assertFalse(self.dest.exists())
        write(src, self.h)
        ingest("json", src, self.dest)
        self.assertEqual(read(self.dest), self.h)
        self.assertEqual(replay(read(self.dest), {})["status"], "unreviewed")
