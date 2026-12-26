"""Fresh-process composition of the two direct PIM adapters, in both orders."""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matrix as lib
from wire import inspect_artifact


def put(path, data):
    path.write_text(lib.literal(data), encoding="utf-8")


def call(cwd, *args):
    p = subprocess.run(
        [sys.executable, "-E", "-s", "-B", "-m", "pim", *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        timeout=60,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace"))
    return p.stdout


def copy_product(repo, dest):
    shutil.copytree(
        repo / "pim",
        dest / "pim",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )


def move(history, route, repo, save):
    with tempfile.TemporaryDirectory() as work:
        parent = Path(work)
        sender = parent / "sender"
        copy_product(repo, sender)
        put(sender / "source.json", history)
        call(sender, "export", route, "source.json", "artifact")
        receiver = parent / "receiver"
        copy_product(repo, receiver)
        shutil.copytree(sender / "artifact", receiver / "input")
        shutil.rmtree(sender)
        inspect_artifact(receiver / "input", route, history, lib.expect)
        if save:
            shutil.copytree(receiver / "input", save / route)
        call(receiver, "import", route, "input", "restored.json")
        restored = json.loads((receiver / "restored.json").read_bytes())
        if save:
            put(save / (route + ".json"), restored)
        return restored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--save", type=Path, help="retain the synthetic run in a new directory"
    )
    args = parser.parse_args()
    repo = args.repo.resolve()
    if args.save:
        args.save.mkdir()
    data = deepcopy(lib.SEED[1]["input"])
    original = data["packet"]
    a, b = original["records"]
    o = {
        "ref": "west/lab/8",
        "kind": "observation",
        "scope": b["scope"][::-1],
        "topic": b["topic"],
        "actor": "sensor",
        "source": "evidence@8",
        "qualifiers": {"environment": "staging"},
        "outcome": "observed",
        "verifies": b["ref"],
        "effective_at": lib.stamp(14),
        "recorded_at": lib.stamp(15),
    }
    original["records"] = [b, o, a]
    original["extensions"] = {
        "lab.memo": {"reviewed": True, "hint": "Keep the release on hold."}
    }
    q = data["query"]
    later = dict(q, as_of=lib.stamp(16), known_at=lib.stamp(16))
    checks = [
        (q, lib.POLICY, lib.decision(a)),
        (dict(q, known_at=lib.stamp(13)), lib.POLICY, lib.decision(b)),
        (later, lib.POLICY, lib.decision(b, obs=o)),
        (dict(later, environment="production"), lib.POLICY, lib.decision(b)),
        (later, dict(lib.POLICY, hidden=[o["ref"]]), lib.decision(b, "denied")),
        (later, dict(lib.POLICY, reviewed=False), lib.empty("unreviewed")),
    ]
    for routes in (("omp", "portable"), ("portable", "omp")):
        save = args.save / "-".join(routes) if args.save else None
        if save:
            save.mkdir()
            put(save / "original.json", original)
        current = original
        for route in routes:
            current = move(current, route, repo, save)
            lib.expect(current, original, "changed history after " + route)
        with tempfile.TemporaryDirectory() as work:
            scratch = Path(work)
            copy_product(repo, scratch)
            put(scratch / "history.json", current)
            for i, (query, policy, expected) in enumerate(checks):
                put(scratch / "query.json", query)
                put(scratch / "local.json", policy)
                raw = call(
                    scratch, "replay", "history.json", "query.json", "local.json"
                )
                lib.expect(json.loads(raw), expected, f"{routes} query {i}")
                if save:
                    put(
                        save / f"{i}.json",
                        {
                            "query": query,
                            "local": policy,
                            "expected": expected,
                            "answer": json.loads(raw),
                        },
                    )
        lib.expect(len(checks), 6, "chain query inventory")
        print(
            "PASS wire inspection",
            " then ".join(routes),
            "| 2/2 full histories, 6/6 full replies",
        )


if __name__ == "__main__":
    main()
