"""Run a checked Lean program in a fresh directory, with no project imports."""

import os
import re
import shutil
import subprocess
from pathlib import Path


def run(work, sources, claims, args=()):
    lean = shutil.which("lean")
    if lean is None:
        raise RuntimeError("Verification requires Lean 4.24.0 on PATH")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LEAN_")}

    def call(*options):
        result = subprocess.run(
            [lean, *options], cwd=work, env=env, capture_output=True,
            timeout=120, encoding="utf-8",
        )
        if result.returncode or result.stderr:
            raise RuntimeError(f"Lean failed ({result.returncode})\n{result.stdout}{result.stderr}")
        return result.stdout.splitlines()

    versions = call("--version")
    if len(versions) != 1 or not re.fullmatch(
        r"Lean \(version 4\.24\.0, [^,]+, commit 797c613eb9b6d4ec95db23e3e00af9ac6657f24b, Release\)",
        versions[0],
    ):
        raise RuntimeError("Wrong toolchain: " + repr(versions))
    (Path(work) / "Check.lean").write_bytes(b"\n".join(p.read_bytes() for p in sources))
    output = call("-j1", "-DwarningAsError=true", "--run", "Check.lean", *args)
    pending = set(claims)
    for line in output[:len(claims)]:
        match = re.fullmatch(
            r"'([^']+)' (?:does not depend on any axioms|depends on axioms: \[(.*)\])",
            line,
        )
        if not match or match[1] not in pending:
            raise RuntimeError("Unexpected Lean diagnostic: " + line)
        pending.remove(match[1])
        used = set(match[2].split(", ")) if match[2] else set()
        if used - {"propext", "Classical.choice", "Quot.sound"}:
            raise RuntimeError("Unexpected axioms: " + line)
    if pending:
        raise RuntimeError("Incomplete Lean audit")
    return output[len(claims):]
