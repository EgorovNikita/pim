"""Recheck the general theorem, audit axiom dependencies and bind the kernel."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
KERNEL = HERE.parent / "pim" / "_head.py"
ALLOWED = {"propext", "Classical.choice", "Quot.sound"}


def audit(lines):
    expected = {"audited", "Head.ranked", "Head.program", "Head.Code.eval", "Head.compile"}
    for line in lines:
        match = re.fullmatch(
            r"'([^']+)' (?:does not depend on any axioms|depends on axioms: \[(.*)\])",
            line,
        )
        if not match or match[1] not in expected:
            raise SystemExit("Unexpected Lean diagnostic: " + line)
        expected.remove(match[1])
        extra = set(match[2].split(", ")) - ALLOWED if match[2] else set()
        if extra:
            raise SystemExit("Unexpected axioms: " + repr(sorted(extra)))
        print(line)
    if expected:
        raise SystemExit("Missing Lean axiom report: " + repr(sorted(expected)))


def check():
    lean = shutil.which("lean")
    if not lean:
        raise SystemExit("PROOF BLOCKED: Lean 4.24.0 required on PATH. See docs/HEAD.md.")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LEAN_")}
    with TemporaryDirectory() as work:
        def run(*args):
            result = subprocess.run(
                [lean, *args], cwd=work, env=env, timeout=120, capture_output=True,
                encoding="utf-8",
            )
            if result.returncode or result.stderr:
                raise SystemExit(f"Lean failed ({result.returncode})\n{result.stdout}{result.stderr}")
            return result.stdout.strip()

        version = run("--version")
        if not re.fullmatch(
            r"Lean \(version 4\.24\.0, [^,]+, commit 797c613eb9b6d4ec95db23e3e00af9ac6657f24b, Release\)",
            version,
        ):
            raise SystemExit("Wrong toolchain: " + version)
        print(version)
        source = b"\n".join((HERE / f).read_bytes() for f in ("Head.lean", "Audit.lean"))
        (Path(work) / "Check.lean").write_bytes(source)
        report = run("-j1", "-DwarningAsError=true", "--run", "Check.lean")
        audit(report.splitlines())
        print("PROOF PASS path criterion, uniqueness, all outcomes and order")
        emitted = (Path(work) / "kernel.py").read_bytes()
        if sys.argv[1:] == ["--write"]:
            KERNEL.write_bytes(emitted)
            print("Generated pim/_head.py")
            return
        if not KERNEL.is_file() or emitted != KERNEL.read_bytes():
            raise SystemExit("BINDING FAIL: generated kernel differs from pim/_head.py")
        print("BINDING PASS generated pim/_head.py byte equality")


if __name__ == "__main__":
    sys.stderr.reconfigure(encoding="utf-8")
    check()
