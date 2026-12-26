"""Vocabulary translation only. The receiver runs production import and replay."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pim.core import Fault, dumps, loads, shape
from pim.legacy import migrate
from pim.reader import empty, replay


def project(result, legacy):
    shape("response", result)
    if legacy:
        out = {
            k: result[k] for k in ("status", "implementation", "decision", "evidence")
        }
        for key in ("decision", "evidence"):
            if out[key]:
                out[key] = out[key].split("/")[-1]
        return out
    return {k: v for k, v in result.items() if k not in ("trace", "body")}


def request(item, via, root, cache):
    history, q, policy = item["packet"], item["query"], item["local"]
    legacy = item["fixture"] == "atlas-legacy"
    if legacy:
        try:
            q = dict(q, origin=history["origin"])
            history = migrate(history)
            policy = dict(
                policy,
                hidden=[
                    r["ref"]
                    for r in history["records"]
                    if r["ref"].split("/")[-1] in policy["hidden"]
                ],
            )
        except Fault as fault:
            return project(empty(str(fault)), True)
    if via:
        from pim.exchange import export
        from tests.fidelity import compare

        key = dumps(history)
        if key not in cache:
            path = root / str(len(cache))
            export(history, via, path)
            cache[key] = path
        proc = subprocess.run(
            [sys.executable, "-E", "-s", "receive.py", via, str(cache[key])],
            cwd=root / "receiver",
            input=dumps([q, policy]).encode(),
            capture_output=False,
            stdout=subprocess.PIPE,
            check=True,
        )
        recovered, result = loads(proc.stdout)
        compare(item["packet"], recovered, legacy)
    else:
        result = replay(history, q, policy)
    return project(result, legacy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--via", choices=["json", "omp", "portable"])
    via = parser.parse_args().via
    with tempfile.TemporaryDirectory() as tmp:
        if via:
            # Give the receiver only production code and its small entry point.
            receiver = Path(tmp) / "receiver"
            shutil.copytree(
                "pim", receiver / "pim", ignore=shutil.ignore_patterns("__pycache__")
            )
            shutil.copyfile("tests/receive.py", receiver / "receive.py")
        cache = {}
        count = 0
        for line in sys.stdin.buffer:
            answer = request(loads(line), via, Path(tmp), cache)
            sys.stdout.buffer.write((dumps(answer) + "\n").encode())
            count += 1
        if via:
            print(
                f"PASS {via}: {count}/{count} full histories ({len(cache)} unique)",
                file=sys.stderr,
            )
