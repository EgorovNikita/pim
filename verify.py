"""Offline project verification, including protected public cases."""

import subprocess
import sys
from hashlib import sha256
from pathlib import Path

CASES = "A05,A08,A09,B01,B05,B06,B07,B09,B10,B11,B13,B14,B15,B16,B25"
DIGESTS = {
    "check.py": "5b492381fe3292736b5733dd472718a6475a08a28271edaf50f3a4d45008d8bd",
    "vectors.jsonl": "56323cec3b8a9d5953cee6fb540b0e01b7f66d63ba8688c2744f9aeb360db791",
    "README.md": "a70c886ccdb0741570d6bdb644f637cc02927b8de2172c8a0d851bf1caf713ea",
}


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


if __name__ == "__main__":
    gates = Path("tests/gates")
    for name, digest in DIGESTS.items():
        if sha256((gates / name).read_bytes()).hexdigest() != digest:
            sys.exit("Protected file changed: " + name)
    run("-I", "-B", "proof/check.py")
    run("-I", "-B", "proof/runtime.py")
    run("-I", "-B", "proof/verify_replay.py")
    run("-I", "-B", "proof/projections.py")
    check = gates / "check.py"
    bridge = ["--", sys.executable, "-m", "tests.pim_gate"]
    run(check, "selftest")
    run(check, "run", "--shuffle", "20261226", *bridge)
    print("PASS shuffled Atlas 20/20 and Beacon 36/36", flush=True)
    for via in ("json", "omp", "portable"):
        run(check, "run", "--cases", CASES, *bridge, "--via", via)
    run("-m", "unittest", "discover", "-v")
    run("-m", "pim", "demo")
    run("-I", "-B", "conformance/check.py")
