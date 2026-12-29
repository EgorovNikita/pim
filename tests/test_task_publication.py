"""Exercise the native Task Memory writer on the local filesystem."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from pim import core, exchange, task
from pim.continuation_demo import example


class Publication(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "task.json"

    def test_two_writers_one_complete_file(self):
        # Both writers have passed preflight and staged distinct histories.
        # Synchronize only the timing. The real OS must arbitrate the link.
        ready = Barrier(2, timeout=10)
        link = os.link

        def compete(stage, target):
            ready.wait()
            link(stage, target)

        def publish(history):
            try:
                return task.export(history, self.path)
            except FileExistsError:
                return None

        a, b = example(), example()
        b["records"][0]["source"] = "another"
        with patch.object(exchange.os, "link", compete), ThreadPoolExecutor(2) as writers:
            results = list(writers.map(publish, [a, b]))
        self.assertEqual(results.count(None), 1)
        winner = a if results[0] is not None else b
        pin = task.identity(winner)
        self.assertIn(pin, results)
        self.assertEqual(task.receive(self.path, pin), winner)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            task.export(example(), self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_reader_during_staging_and_after_link(self):
        history = example()
        pin = task.identity(history)
        write, link = exchange.write, os.link
        checkpoints = []

        def paused_write(stage, doc):
            stage.write_bytes(b'{"version":')
            self.assertFalse(self.path.exists())
            with self.assertRaises(ValueError):
                task.receive(self.path, pin)
            checkpoints.append("partial")
            write(stage, doc)

        def paused_link(stage, target):
            self.assertFalse(self.path.exists())
            link(stage, target)
            self.assertEqual(self.path.read_bytes(), stage.read_bytes())
            self.assertEqual(self.path.stat().st_nlink, 2)
            with self.assertRaises(ValueError):
                task.receive(self.path, pin)
            checkpoints.append("linked")

        with patch.object(exchange, "write", paused_write), patch.object(exchange.os, "link", paused_link):
            self.assertEqual(task.export(history, self.path), pin)
        self.assertEqual(checkpoints, ["partial", "linked"])
        self.assertEqual(core.dumps(task.receive(self.path, pin)), core.dumps(history))

    def test_errors_and_foreign_file(self):
        with patch.object(exchange, "write", lambda stage, doc: stage.write_bytes(b"{")):
            with self.assertRaises(ValueError):
                task.export(example(), self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [])
        with patch.object(exchange.os, "link", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                task.export(example(), self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [])
        self.path.write_bytes(b"occupied")
        with self.assertRaises(ValueError):
            task.export(example(), self.path)
        self.assertEqual(self.path.read_bytes(), b"occupied")

    def test_error_after_publication_can_be_reconciled(self):
        link = os.link

        def lost_reply(stage, target):
            link(stage, target)
            raise OSError("reply lost")

        history = example()
        pin = task.identity(history)
        with patch.object(exchange.os, "link", lost_reply):
            with self.assertRaisesRegex(OSError, "reply lost"):
                task.export(history, self.path)
        self.assertEqual(task.receive(self.path, pin), history)
