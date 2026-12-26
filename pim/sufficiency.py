"""Offline L4.3 experiment. Ordinary replay does not import this module."""

import os
import re
import shutil
import subprocess
from base64 import b64encode
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import reader
from .core import data, dumps, loads, shape, timestamp, validate

PROOF = Path(__file__).resolve().parents[1] / "proof"
CLAIMS = {
    "Sufficiency.factor", "Sufficiency.table_factor", "finite_audit",
    "Sufficiency.in_family", "Sufficiency.relabel",
    "Sufficiency.order", "Sufficiency.duplicate", "Sufficiency.empty",
    "Sufficiency.scan", "Sufficiency.question", "main",
}


def _audit(lines):
    pending = CLAIMS.copy()
    for line in lines:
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


def _field(raw):
    # A nonempty ASCII word even for the empty byte string.
    return b"." + b64encode(raw)


def _kernel(codes, vectors):
    """Run the proof-checked function directly, with no imported object files."""
    lean = shutil.which("lean")
    if lean is None:
        raise RuntimeError("L4.3 requires Lean 4.24.0 on PATH")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LEAN_")}
    with TemporaryDirectory() as work:
        def run(*args):
            result = subprocess.run(
                [lean, *args], cwd=work, env=env, capture_output=True,
                timeout=120, encoding="utf-8",
            )
            if result.returncode or result.stderr:
                raise RuntimeError(f"Lean failed ({result.returncode})\n{result.stdout}{result.stderr}")
            return result.stdout.splitlines()

        version, = run("--version")
        if not re.fullmatch(
            r"Lean \(version 4\.24\.0, [^,]+, commit 797c613eb9b6d4ec95db23e3e00af9ac6657f24b, Release\)",
            version,
        ):
            raise RuntimeError("Wrong toolchain: " + version)
        source = b"\n".join((PROOF / name).read_bytes() for name in (
            "Sufficiency.lean", "SufficiencyAudit.lean"
        ))
        (Path(work) / "Check.lean").write_bytes(source)
        with (Path(work) / "table").open("xb") as table:
            for i, (c, ys) in enumerate(zip(codes, vectors, strict=True)):
                table.write(b" ".join([str(i).encode(), _field(c), *map(_field, ys)]) + b"\n")
        *audit, result = run("-DwarningAsError=true", "--run", "Check.lean")
        _audit(audit)
        if result == "YES":
            return None
        if not re.fullmatch(r"NO [0-9]+ [0-9]+ [0-9]+", result):
            raise RuntimeError("Malformed verdict")
        return [int(x) for x in result.split()[1:]]


def _freeze(value):
    data(value)
    return dumps(value).encode("utf-8")


def check(codes, vectors):
    """Check a nonempty rectangular C1 table. Witness indices are zero-based."""
    codes = list(codes)
    vectors = list(vectors)
    if not codes or len(codes) != len(vectors) or any(type(c) is not bytes for c in codes):
        raise ValueError("Supply one exact byte string per row of a nonempty table")
    if any(type(v) is not list or not v or len(v) != len(vectors[0]) for v in vectors):
        raise ValueError("Supply a list of answers to the same nonempty family for each row")
    frozen = tuple(tuple(map(_freeze, v)) for v in vectors)
    witness = _kernel(tuple(codes), frozen)

    # Compute auxiliary counts only after Lean returns. Fail closed on disagreement.
    groups = defaultdict(Counter)
    for c, ys in zip(codes, frozen, strict=True):
        groups[c][ys] += 1
    bad = sum(len(counts) > 1 for counts in groups.values())
    best = sum(max(counts.values()) for counts in groups.values())
    if (witness is None) != (bad == 0):
        raise RuntimeError("Verdict disagrees with counts")
    if witness is not None:
        i, j, k = witness
        if not (all(type(x) is int and x >= 0 for x in witness)
                and max(i, j) < len(codes) and k < len(frozen[i])
                and codes[i] == codes[j] and frozen[i][k] != frozen[j][k]):
            raise RuntimeError("Invalid distinguishing witness")
    return dict(codes=codes, vectors=[list(map(loads, v)) for v in frozen],
                classes=len(groups), bad=bad, best=best, n=len(codes),
                sufficient=witness is None, witness=witness)


def _difference(a, b):
    """First differing key/index path in two unequal, decoded C1 values."""
    if type(a) is type(b) is dict:
        for key in sorted(a.keys() | b.keys()):
            if key not in a or key not in b:
                return [key]
            if _freeze(a[key]) != _freeze(b[key]):
                return [key, *_difference(a[key], b[key])]
    if type(a) is type(b) is list:
        for i, (x, y) in enumerate(zip(a, b)):
            if _freeze(x) != _freeze(y):
                return [i, *_difference(x, y)]
        return [min(len(a), len(b))]
    return []


def _explain(report, originals, questions, history):
    if report["witness"] is None:
        return None
    i, j, k = report["witness"]
    a, b = loads(originals[i]), loads(originals[j])
    example = dict(histories=[a, b], code=report["codes"][i])
    if history:
        example.update(path=_difference(a, b))
    else:
        query, local = questions[k]
        example.update(query=query, local=local,
                       replies=[report["vectors"][r][k] for r in (i, j)])
    return example


def measure(histories, family, encode, *, history=False, explain=False):
    """Measure one pure projection against replay or typed history equality."""
    questions = []
    for query, local in family:
        q, p = loads(_freeze([query, local]))
        shape("query", q)
        timestamp(q["as_of"])
        timestamp(q["known_at"])
        shape("local", p)
        questions.append((q, p))
    if not questions or type(history) is not bool or type(explain) is not bool:
        raise ValueError("Require a nonempty family and Boolean switches")

    frozen_questions = [_freeze([q, p]) for q, p in questions]
    originals = [_freeze(validate(h)) for h in histories]
    codes = []
    seen = {}
    for raw in originals:
        copy = loads(raw)
        code = encode(copy)
        if _freeze(copy) != raw or type(code) is not bytes:
            raise ValueError("Encoder must preserve its input and return bytes")
        if seen.setdefault(raw, code) != code:
            raise ValueError("Encoder changed code for the same history")
        codes.append(code)

    vectors = []
    for raw in originals:
        if history:
            vectors.append([loads(raw)])
            continue
        vector = []
        for pair in frozen_questions:
            answer = reader.replay(loads(raw), *loads(pair))
            shape("response", answer)
            vector.append(loads(_freeze(answer)))
        vectors.append(vector)
    report = check(codes, vectors)
    if explain:
        report["counterexample"] = _explain(report, originals, questions, history)
    return report
