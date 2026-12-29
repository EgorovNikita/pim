"""Run a two-clock query after a native transfer to a new process."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from . import core, task


def example():
    return dict(profile=task.CARDS, scope=dict(space="lab", project="demo", task="deploy"),
                records=[
                    dict(rev=1, stage="approved", goal="publish", owner="ada",
                         since=1, seen=1, source="approval"),
                    dict(rev=2, stage="executed", goal="publish", owner="ada",
                         since=2, seen=5, source="receipt"),
                ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--known-at", type=int, default=3)
    parser.add_argument("--actor", default="ada")
    parser.add_argument("--deny", action="store_true")
    parser.add_argument("--budget", type=int, default=4096)
    parser.add_argument("--receive", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.receive is None:
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "memory.json"
            pin = task.export(example(), path)
            subprocess.run([sys.executable, "-B", "-m", "pim.task_demo", *sys.argv[1:],
                            "--receive", str(path), pin], check=True)
        return
    path, pin = args.receive
    history = task.receive(Path(path), pin)
    query = dict(scope=history["scope"], as_of=2, known_at=args.known_at)
    policy = dict(actor=args.actor, read=not args.deny, act=True, now=6, until=7, hidden=[])
    session = task.Session(args.budget)
    view = session.request(history, query, policy, {})
    print(core.dumps(dict(answer=view, requests=session.requests,
                          charged=args.budget - session.remaining)))


if __name__ == "__main__":
    main()
