"""Public acceptance vectors. This tests a local command. It does not implement PIM."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DIGEST = "56323cec3b8a9d5953cee6fb540b0e01b7f66d63ba8688c2744f9aeb360db791"
PAIRS = (
    ("role", "B01", "B02", 0, "kind"),
    ("applicability", "B01", "B03", 0, "qualifiers"),
    ("value type", "B01", "B05", 0, "value"),
    ("verification target", "B09", "B10", 2, "verifies"),
    ("end provenance", "B13", "B14", 0, "end_derived_from"),
    ("rationale", "B01", "B07", 0, "reason"),
)
CORE = {"status", "decision", "implementation", "evidence"}
EXTRA = {"value", "reason", "decision_source", "evidence_source"}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    output = {}
    for key, value in items:
        require(key not in output, "duplicate JSON key")
        output[key] = value
    return output


def invalid_token(token):
    raise ValueError("invalid numeric token: " + token)


def parse(s):
    return json.loads(s, object_pairs_hook=unique, parse_constant=invalid_token)


def encode(x):
    return json.dumps(x, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False)


def verify(rows, text):
    lines = text.splitlines()
    require(len(lines) == len(rows), f"expected {len(rows)} replies, received {len(lines)}")
    errors = []
    for row, line in zip(rows, lines):
        try:
            got = parse(line)
            if encode(got) != encode(row["expected"]):
                errors.append(row["id"] + " mismatched reply")
        except (ValueError, TypeError):
            errors.append(row["id"] + " invalid reply")
    require(not errors, " | ".join(errors))


def load_suite():
    raw = (HERE / "vectors.jsonl").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == DIGEST, "vector digest mismatch")
    rows = [parse(line) for line in raw.decode("utf-8").splitlines()]
    names = [f"A{i:02}" for i in range(1, 21)] + [f"B{i:02}" for i in range(1, 37)]
    require([r["id"] for r in rows] == names, "incomplete inventory")
    for row in rows:
        a = row["id"][0] == "A"
        require(set(row["input"]) == {"fixture", "packet", "local", "query"}, "wrong input keys")
        require(row["input"]["fixture"] == ("atlas-legacy" if a else "decision-view"), "wrong fixture")
        require(set(row["expected"]) == (CORE if a else CORE | EXTRA), "wrong output keys")
    return rows


def selftest(rows):
    index = {r["id"]: r for r in rows}
    for topic, left, right, pos, field in PAIRS:
        def project(key):
            x = deepcopy(index[key]["input"])
            record = x["packet"]["records"][pos]
            if field == "value":
                record[field] = "true" if record[field] is True else record[field]
            else:
                record.pop(field, None)
            return encode(x)
        require(encode(index[left]["input"]) != encode(index[right]["input"]), topic + " unchanged input")
        require(encode(index[left]["expected"]) != encode(index[right]["expected"]), topic + " unchanged answer")
        require(project(left) == project(right), topic + " failed collision")
        print(f"PASS {left}/{right} | erase {topic} | same projection, distinct required outputs")
    replies = [encode(row["expected"]) for row in rows]
    valid = "\n".join(replies)
    verify(rows, valid)
    def replace(name, **changes):
        item = index[name]
        data = replies[:]
        data[rows.index(item)] = encode(dict(item["expected"], **changes))
        return "\n".join(data)
    bad = [valid.split("\n", 1)[1], valid + "\n{}", valid.replace('"status":', '"status":null,"status":', 1),
           replace("B01", value=1), replace("B05", value=True), replace("B11", implementation="observed"),
           replace("B09", evidence_source="trace@0"), replace("B08", reason="guessed"),
           replace("A04", decision="D2"), replace("B10", evidence="west/probe/1"),
           replace("B26", authorize=True), replace("B04", status="confirmed")]
    for n, data in enumerate(bad, 1):
        try:
            verify(rows, data)
        except ValueError:
            continue
        raise ValueError(f"false acceptance of checker control {n}")
    print(f"PASS {len(rows)} vector records, {len(PAIRS)} information losses, {len(bad)} rejected reply mutations")
    print("PIM implementation: NOT_RUN")


def run(rows, args):
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    require(bool(command), "supply a local test command after --")
    if args.group:
        rows = [r for r in rows if r["id"].startswith(args.group)]
    if args.cases:
        names = args.cases.split(",")
        rows = [r for r in rows if r["id"] in names]
        require(len(rows) == len(names) and rows, "unknown or duplicate case ID")
    if args.shuffle is not None:
        random.Random(args.shuffle).shuffle(rows)
    payload = "".join(encode(r["input"]) + "\n" for r in rows).encode("utf-8")
    proc = subprocess.run(command, input=payload, stdout=subprocess.PIPE, timeout=args.timeout, check=False)
    require(proc.returncode == 0, f"candidate exited with {proc.returncode}")
    verify(rows, proc.stdout.decode("utf-8"))
    print(f"PASS {len(rows)}/{len(rows)} exact projected responses ({args.group or 'selected'} set)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("selftest")
    probe = actions.add_parser("run")
    select = probe.add_mutually_exclusive_group()
    select.add_argument("--group", choices=["A", "B"])
    select.add_argument("--cases", help="comma-separated identifiers")
    probe.add_argument("--shuffle", type=int)
    probe.add_argument("--timeout", type=int, default=120, help="seconds for the local test command")
    probe.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    rows = load_suite()
    selftest(rows) if args.action == "selftest" else run(rows, args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as fault:
        print("FAIL", fault, file=sys.stderr)
        sys.exit(1)
