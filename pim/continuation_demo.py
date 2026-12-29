"""Resume a deployment after a late cancellation and an owner change."""
import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import continuation, core, task

SCOPE = dict(space="lab", project="demo", task="deploy")


def example():
    # Arrival order differs from revision order. The new plan starts at 7.
    return dict(profile=task.CARDS, scope=SCOPE.copy(), records=[
        dict(rev=1, goal="blue", owner="ada", stage="approved",
             source="permit.blue", since=1, seen=1),
        dict(rev=3, goal="green", owner="bob", stage="approved",
             source="permit.green", since=7, seen=3),
        dict(rev=2, goal="blue", owner="ada", stage="cancelled",
             source="withdraw.blue", since=2, seen=5),
    ])


def show(path, pin, tick, actor, allowed, journal):
    query = dict(scope=SCOPE, as_of=tick, known_at=tick)
    policy = dict(actor=actor, read=allowed, act=True, hidden=[], now=tick, until=10)
    result = continuation.read(path, pin, query, policy, journal)
    print(core.dumps(dict(at=tick, actor=actor, answer=result)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", default="bob", help="actor in the receiving process")
    parser.add_argument("--deny", action="store_true", help="withdraw read access on return")
    parser.add_argument("--receive", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.receive is None:
        with TemporaryDirectory() as work:
            history = example()
            early = Path(work) / "early.json"
            prefix = dict(history, records=history["records"][:2])
            show(early, task.export(prefix, early), 4, "ada", True, {})
            path = Path(work) / "later.json"
            pin = task.export(history, path)
            subprocess.run([sys.executable, "-B", "-m", "pim.continuation_demo",
                            *sys.argv[1:], "--receive", str(path), pin], check=True)
        return
    path, pin = args.receive
    for tick, journal in [(5, {}), (7, {}), (8, {"green": "pending"})]:
        show(Path(path), pin, tick, args.actor, not args.deny, journal)


if __name__ == "__main__":
    main()
