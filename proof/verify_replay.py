"""Exercise executable R1/R2 and require field-specific mutation detection."""

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pim import _lean, core, reader
from proof import replay
from proof.projections import D1, D2, O1, O2, OPEN, day, expected, packet, query


def cases():
    yield packet(10), query(10), OPEN
    yield packet(10), query(10), dict(OPEN, hidden=[O2])
    for effective, known, env, hidden in product(
        (1, 2, 7, 8, 9), (1, 2, 7, 8, 10), ("lab", "prod"), ([], [D2], [O1, O2])
    ):
        h = packet(1)
        h["records"][0].update(until=day(2), end_derived_from=D2)
        h["records"][1].update(qualifiers={"environment": "lab"})
        h["records"][2].update(outcome="mismatch", effective_at=day(9))
        yield h, dict(query(known), as_of=day(effective), environment=env), dict(OPEN, hidden=hidden)

    for value, qualifiers, registration in product(
        (True, 1, False, 0, "", "a|b\n漢"), (None, {}, {"environment": "lab"}), (7, 8, 9)
    ):
        h = packet(1, registration)
        root, head, first, last = h["records"]
        head.update(value=value, body="\n|,☀")
        if qualifiers is None:
            del last["qualifiers"]
        else:
            last["qualifiers"] = qualifiers
        h["records"].extend([
            dict(first), dict(first, ref="a/test/3", verifies=D1, effective_at=day(10)),
            dict(first, ref="a/test/4", qualifiers={"environment": "dev"}, effective_at=day(10)),
            dict(root, ref="a/other/1", topic="other", source=""),
        ])
        yield h, query(10), dict(OPEN, hidden=[O2])
        yield dict(h, records=h["records"][::-1]), query(10), OPEN

    for case in ("unknown", "indeterminate", "expired", "gap", "fork", "empty"):
        h = packet(11 if case in ("gap", "indeterminate") else 1)
        root, head = h["records"][:2]
        if case == "unknown":
            h["records"].clear()
        elif case == "indeterminate":
            del head["qualifiers"]
        elif case == "expired":
            head.update(until=day(10))
        elif case == "fork":
            h["records"].append(dict(head, ref="a/g/3"))
        elif case == "empty":
            del h["records"][2:]
        yield h, query(10), dict(OPEN, hidden=[] if case == "empty" else [D2])


def boundaries():
    def require(h, status, issue=None, local=None):
        answer = reader.replay(h, query(10), local or dict(OPEN, hidden=[D2]))
        if core.dumps(answer) != core.dumps(expected(status, issue)):
            raise AssertionError(f"Unexpected boundary answer for {status} / {issue}")

    broken = dict(packet(10), version="2")
    require(broken, "unreviewed", local=dict(OPEN, reviewed=False))
    require(broken, "unsupported")
    require(dict(broken, imported_at="bad"), "invalid")
    require(packet(10), "source_unavailable")
    require(packet(11), "conflict")
    expired = packet(10)
    expired["records"][1]["until"] = day(10)
    require(expired, "unknown")
    partial = packet(11)
    del partial["records"][1]["qualifiers"]
    require(partial, "indeterminate")
    tie = packet(10, 8)
    require(tie, "confirmed", "ambiguous", dict(OPEN, hidden=[O1, O2]))
    tie["records"][3]["qualifiers"] = {}
    require(tie, "confirmed", "incomplete", dict(OPEN, hidden=[O1, O2]))
    isolated = packet(10)
    isolated["records"].append(dict(isolated["records"][0], topic="other", source=""))
    require(isolated, "confirmed", local=OPEN)
    for h in (partial, tie, isolated):
        try:
            core.validate(h)
        except core.Fault:
            continue
        raise AssertionError("Reader diagnostics admitted for publication")
    malformed = packet(11)
    malformed["records"].append(dict(malformed["records"][0], source=""))
    require(malformed, "invalid")
    malformed["records"][-1].update(topic="")
    require(malformed, "invalid")
    linked = packet(10)
    linked["records"][2].update(verifies="a/unknown/0")
    linked["records"][0].update(until=day(8), end_derived_from=D2)
    require(linked, "conflict")
    linked["records"][2].update(verifies=D2)
    require(linked, "invalid")
    print("PASS review, shape, capability, routing, graph and hidden-head precedence")


def mutations(inputs, model):
    source = Path(reader.__file__).read_text("utf8")
    for label, old, new, n, field in (
        ("cut", ' <= query["known_at"]', ' < query["known_at"]', 0, "visible"),
        ("rank", "max(map(rank, checks))", "min(map(rank, checks))", 0, "leaders"),
        ("access", 'if check["ref"] in hidden:', 'if False:', 1, "implementation"),
        ("payload", 'evidence_source=check["source"]', 'evidence_source="other"', 0, "evidence_source"),
    ):
        if source.count(old) != 1:
            raise AssertionError("Mutation requires review: " + label)
        with TemporaryDirectory() as work:
            path = Path(work) / "reader.py"
            path.write_bytes(source.replace(old, new).encode())
            spec = spec_from_file_location("pim._probe", path)
            module = module_from_spec(spec)
            spec.loader.exec_module(module)
            args = deepcopy(inputs[n])
            result, _ = replay._probe(module, n, replay._fold(*args), *args)
            try:
                replay._compare([result], [model[n]])
            except RuntimeError as err:
                if not str(err).endswith("field " + field):
                    raise
                print(f"PASS rejected {label} mutation at {field}")
            else:
                raise AssertionError("Undetected mutation: " + label)


def missing_execution(case):
    for fake, error in ((["wrong"], "Wrong toolchain"), (None, "Incomplete Lean audit")):
        execute = subprocess.run

        def intercept(cmd, **kwargs):
            if fake is None and "--run" not in cmd:
                return execute(cmd, **kwargs)
            return subprocess.CompletedProcess(cmd, 0, "wrong" if fake else "", "")

        with patch.object(_lean.subprocess, "run", side_effect=intercept):
            try:
                replay.verify([case])
            except RuntimeError as err:
                if error not in str(err):
                    raise
            else:
                raise AssertionError("Accepted invalid Lean invocation")
    print("PASS rejected wrong Lean version and skipped execution")


if __name__ == "__main__":
    boundaries()
    requests = list(cases())
    missing_execution(requests[0])
    receipt, predictions = replay._execute(requests)
    print("PASS checked replay", receipt)
    mutations(requests, predictions)
