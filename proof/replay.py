"""Differential replay verification for admitted, reviewed synthetic requests.

Run in an isolated single-threaded verifier. The probe temporarily wraps the
reader's real selection functions and checks their full rows against the fold.
"""

from base64 import b64encode
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pim import _lean, core, reader

HERE = Path(__file__).resolve().parent
CLAIMS = {
    "Replay.eligible_exact", "Replay.missing_exact", "Replay.candidate_exact",
    "Replay.leaders_exact", "Replay.absent", "Replay.refusal_order", "Replay.selected",
    "Replay.no_promotion", "Replay.tie", "Replay.expired_exact", "Replay.correct",
    "Replay.order", "Replay.redaction", "Replay.replay", "main",
}
FIELDS = (
    "case", "visible", "eligible", "head", "candidates", "leaders", "status",
    "decision", "decision_source", "body", "value", "reason", "implementation",
    "evidence", "evidence_source", "trace.records", "trace.issue",
)


def _token(x):
    return "-" if x is None else "." + b64encode(core.dumps(x).encode()).decode("ascii")


def _stamp(s):
    # Fixed-width validated UTC grammar, interpreted as chronological digits.
    return "-" if s is None else "".join(c for c in s if c.isdigit())


def _row(r):
    return " ".join([
        r["ref"], r.get("verifies", r["kind"]), _stamp(r["effective_at"]),
        _stamp(r["recorded_at"]), str(int("qualifiers" in r)),
        _token(r.get("qualifiers", {}).get("environment")), r.get("supersedes", "-"),
        _stamp(r.get("until")), str(int("end_derived_from" in r)), _token(r["source"]),
        _token(r.get("body")), _token(r.get("value")), _token(r.get("reason")),
        r.get("outcome", "-"),
    ])


def _request(n, index, q, local):
    query = " ".join([str(n), _stamp(q["as_of"]), _stamp(q["known_at"]),
                      _token(q["environment"]), ",".join(local["hidden"]) or "-"])
    return "|".join([query, *map(_row, index.values())])


def _answer(a):
    core.shape("response", a)
    return [
        a["status"], a["decision"] or "-", _token(a["decision_source"]),
        _token(a["body"]), _token(a["value"]), _token(a["reason"]), a["implementation"],
        a["evidence"] or "-", _token(a["evidence_source"]),
        ",".join(a["trace"]["records"]), a["trace"]["issue"] or "-",
    ]


def _fold(h, q, local):
    core.data([q, local])
    core.shape("query", q)
    core.shape("local", local)
    core.timestamp(q["as_of"])
    core.timestamp(q["known_at"])
    if local["reviewed"] is not True:
        raise ValueError("The model starts after review")
    core.envelope(h)
    key = q["origin"], frozenset(q["scope"]), q["topic"]
    rows = [r for r in h["records"] if core.partition(r) == key]
    core.data(rows)
    return core.graph(rows, partial=True)


def _probe(module, n, index, h, q, local):
    stages = {}
    frozen = {i: core.dumps(r) for i, r in index.items()}

    def refs(rows):
        result = []
        for r in rows:
            if frozen.get(r["ref"]) != core.dumps(r):
                raise RuntimeError("Selection changed a folded row")
            result.append(r["ref"])
        return ",".join(result)

    def put(stage, value):
        if stage in stages:
            raise RuntimeError("Repeated stage: " + stage)
        stages[stage] = value

    def wrap(fn, source, target):
        def observe(rows, *args):
            if refs(rows) != (stages[source] if source else ",".join(index)):
                raise RuntimeError("Wrong selection input: " + target)
            selected = fn(rows, *args)
            put(target, refs(selected))
            if target == "candidates" and not selected:
                put("leaders", "")
            return selected
        return observe

    head = module.head

    def choose(rows):
        put("eligible", refs(rows))
        try:
            result = head(rows)
        except core.Fault as exc:
            put("head", str(exc))
            raise
        put("head", result or "unknown")
        return result

    with patch.multiple(
        module, _visible=wrap(module._visible, None, "visible"), head=choose,
        _checks=wrap(module._checks, "visible", "candidates"),
        _latest=wrap(module._latest, "candidates", "leaders"),
    ):
        answer = module.replay(h, q, local)
    fields = [str(n), *(stages.get(k, "-") for k in FIELDS[1:6]), *_answer(answer)]
    return "|".join(fields), answer


def _compare(actual, model):
    if len(actual) != len(model):
        raise RuntimeError("Missing or extra Lean replay result")
    for n, (got, expected) in enumerate(zip(actual, model, strict=True)):
        if got == expected:
            continue
        a, b = got.split("|"), expected.split("|")
        if len(a) != len(FIELDS) or len(b) != len(FIELDS):
            raise RuntimeError("Malformed replay result")
        key = next(k for k, x, y in zip(FIELDS, a, b, strict=True) if x != y)
        raise RuntimeError(f"Replay mismatch at case {n}, field {key}")


def _execute(cases):
    inputs, outputs = sha256(), sha256()
    actual = []
    with TemporaryDirectory() as work:
        with (Path(work) / "requests").open("xb") as f:
            for n, (h, q, local) in enumerate(cases):
                inputs.update((core.dumps([h, q, local]) + "\n").encode())
                index = _fold(h, q, local)
                f.write((_request(n, index, q, local) + "\n").encode("ascii"))
                result, answer = _probe(reader, n, index, h, q, local)
                outputs.update((core.dumps(answer) + "\n").encode())
                actual.append(result)
        if not actual:
            raise ValueError("No replay cases")
        sources = [HERE / p for p in ("Head.lean", "Replay.lean", "ReplayAudit.lean")]
        model = _lean.run(work, sources, CLAIMS)
        _compare(actual, model)
    return dict(checked=len(actual), input_sha256=inputs.hexdigest(),
                output_sha256=outputs.hexdigest()), model


def verify(cases):
    """Check (history, query, local) triples and bind the actual typed responses."""
    return _execute(cases)[0]
