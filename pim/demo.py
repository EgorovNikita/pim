"""One Atlas export, one new receiver process and six local queries."""

import subprocess
import sys
import tempfile
from pathlib import Path

from .exchange import export, read, receive
from .reader import replay


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "atlas"
        export(read(Path("examples/atlas.json")), "omp", path)
        subprocess.run([sys.executable, "-m", "pim.demo", str(path)], check=True)


def show(path):
    history = receive("omp", path)
    query = read(Path("examples/query.json"))
    latest = next(r["ref"] for r in history["records"] if r["ref"].endswith("/O2"))
    print("Effective   Known       Environment  Access    Decision  Implementation")
    for day, known, env, hidden in [
        (11, 11, "staging", []),
        (11, 16, "staging", []),
        (13, 16, "staging", []),
        (15, 16, "staging", []),
        (15, 16, "production", []),
        (15, 16, "staging", [latest]),
    ]:
        q = dict(
            query,
            as_of=f"2026-10-{day}T12:00:00Z",
            known_at=f"2026-10-{known}T12:00:00Z",
            environment=env,
        )
        result = replay(history, q, dict(reviewed=True, hidden=hidden))
        status = "deny O2" if hidden else "allow"
        label = (result["decision"] or result["status"]).split("/")[-1]
        print(
            f"{q['as_of'][:10]}  {q['known_at'][:10]}  {env:12} {status:9} "
            f"{label:9} {result['implementation']}"
        )


if __name__ == "__main__":
    show(Path(sys.argv[1]))
