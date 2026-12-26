"""Offline L4.3 experiment. Ordinary replay does not import this module."""

import re
from base64 import b64encode
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from . import _lean, reader
from .core import data, dumps, loads, shape, timestamp, validate

PROOF = Path(__file__).resolve().parents[1] / "proof"
CLAIMS = {
    "Sufficiency.work_size", "Sufficiency.factor", "Sufficiency.table_factor", "finite_audit",
    "Sufficiency.in_family", "Sufficiency.relabel",
    "Sufficiency.order", "Sufficiency.duplicate", "Sufficiency.empty",
    "Sufficiency.scan", "Sufficiency.question", "main",
}


def _field(raw):
    # A nonempty ASCII word even for the empty byte string.
    return b"." + b64encode(raw)


def _kernels(tables):
    """Table order is part of the protocol. Never reuse a previous result."""
    with TemporaryDirectory() as work:
        paths = []
        for n, (codes, vectors) in enumerate(tables):
            paths.append("table" if n == 0 else f"table{n}")
            with (Path(work) / paths[-1]).open("xb") as table:
                for i, (c, ys) in enumerate(zip(codes, vectors, strict=True)):
                    table.write(b" ".join([str(i).encode(), _field(c), *map(_field, ys)]) + b"\n")
        results = _lean.run(work, [PROOF / "Sufficiency.lean", PROOF / "SufficiencyAudit.lean"],
                            CLAIMS, paths)
        if len(results) != len(paths):
            raise RuntimeError("Missing or extra verdict")
        witnesses = []
        for path, (codes, _), result in zip(paths, tables, results, strict=True):
            match = re.fullmatch(
                rf"{path} {len(codes)} {len(codes)-1} [0-9]+ [0-9]+ (YES|NO [0-9]+ [0-9]+ [0-9]+)",
                result,
            )
            if not match:
                raise RuntimeError("Malformed verdict or wrong work size")
            verdict = match[1]
            witnesses.append(None if verdict == "YES" else list(map(int, verdict.split()[1:])))
        return witnesses


def _kernel(codes, vectors):
    return _kernels([(codes, vectors)])[0]


def _freeze(value):
    data(value)
    return dumps(value).encode("utf-8")


def _prepare(codes, vectors):
    codes = list(codes)
    vectors = list(vectors)
    if not codes or len(codes) != len(vectors) or any(type(c) is not bytes for c in codes):
        raise ValueError("Supply one exact byte string per row of a nonempty table")
    if any(type(v) is not list or not v or len(v) != len(vectors[0]) for v in vectors):
        raise ValueError("Supply a list of answers to the same nonempty family for each row")
    frozen = tuple(tuple(map(_freeze, v)) for v in vectors)
    return codes, frozen


def check(codes, vectors):
    """Check a nonempty rectangular C1 table. Witness indices are zero-based."""
    codes, frozen = _prepare(codes, vectors)
    witness = _kernel(tuple(codes), frozen)
    return _report(codes, frozen, witness)


def check_many(tables):
    """Apply check to each (codes, vectors) in one audited Lean invocation."""
    inputs = [_prepare(codes, vectors) for codes, vectors in tables]
    if not inputs:
        raise ValueError("Require at least one experiment")
    witnesses = _kernels(inputs)
    return [_report(*pair, w) for pair, w in zip(inputs, witnesses, strict=True)]


def _recount(codes, frozen):
    classes = bad = best = n = 0
    for _, rows in groupby(sorted(zip(codes, frozen, strict=True)), key=lambda row: row[0]):
        sizes = [sum(1 for _ in run) for _, run in groupby(rows)]
        classes += 1
        bad += len(sizes) > 1
        best += max(sizes)
        n += sum(sizes)
    return classes, bad, best, n


def _report(codes, frozen, witness):
    # Compute auxiliary counts only after Lean returns. Fail closed on disagreement.
    groups = defaultdict(Counter)
    for c, ys in zip(codes, frozen, strict=True):
        groups[c][ys] += 1
    bad = sum(len(counts) > 1 for counts in groups.values())
    best = sum(max(counts.values()) for counts in groups.values())
    if _recount(codes, frozen) != (len(groups), bad, best, len(codes)):
        raise RuntimeError("Class counts disagree with sorted rows")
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
