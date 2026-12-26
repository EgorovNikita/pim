"""Offline commands for the PIM working draft."""

import argparse
import sys
from pathlib import Path

from .core import Fault, dumps, validate
from .exchange import export, ingest, read
from .reader import replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "replay", "export", "import", "migrate"):
        p = action.add_parser(name)
        if name in ("export", "import"):
            p.add_argument("via", choices=["json", "omp", "portable"])
        p.add_argument("source", type=Path)
        if name in ("export", "import", "migrate"):
            p.add_argument("destination", type=Path)
        if name == "replay":
            p.add_argument("query", type=Path)
            p.add_argument("local", type=Path)
    action.add_parser("demo")
    a = parser.parse_args()
    if a.command == "demo":
        from .demo import demo

        demo()
        return
    if a.command == "replay":
        from .reader import empty

        try:
            answer = replay(read(a.source), read(a.query), read(a.local))
        except (ValueError, RecursionError):
            answer = empty("invalid")
        sys.stdout.buffer.write((dumps(answer) + "\n").encode())
        return
    if a.command == "validate":
        validate(read(a.source))
    elif a.command == "export":
        export(read(a.source), a.via, a.destination)
    elif a.command == "import":
        ingest(a.via, a.source, a.destination)
    else:
        from .legacy import migrate

        export(migrate(read(a.source)), "json", a.destination)
    print("OK")


if __name__ == "__main__":
    try:
        main()
    except Fault as fault:
        sys.exit(str(fault))
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        RecursionError,
    ):
        sys.exit("invalid")
    except OSError:
        sys.exit("I/O failure")
