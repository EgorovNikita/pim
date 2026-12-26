"""Strict JSON, closed shapes and semantic validation for PIM 0.1."""

import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA = json.loads(Path(__file__).with_name("schema.json").read_bytes())
ROOT = Draft202012Validator(SCHEMA)
SHAPES = {k: ROOT.evolve(schema=v) for k, v in SCHEMA["$defs"].items()}
HEADER = dict(version="0.1", selection="history", requires=[], tombstones=[])
LINKS = {
    "accepts": "proposal",
    "supersedes": "decision",
    "verifies": "decision",
    "end_derived_from": "decision",
}


class Fault(ValueError):
    """A public status with no untrusted data in its message."""


def require(condition, status="invalid"):
    if not condition:
        raise Fault(status)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def dumps(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def data(x):
    if isinstance(x, dict):
        for k, v in x.items():
            require(isinstance(k, str))
            data(k)
            data(v)
    elif isinstance(x, list):
        for v in x:
            data(v)
    elif isinstance(x, str):
        x.encode("utf-8")
    elif type(x) is int:
        require(abs(x) < 2**53)
    else:
        require(x is None or type(x) is bool)


def loads(raw):
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    obj = json.loads(raw, object_pairs_hook=unique)
    data(obj)
    return obj


def shape(name, x):
    require(SHAPES[name].is_valid(x))


def timestamp(t):
    shape("time", t)
    try:
        return datetime.fromisoformat(t)
    except ValueError:
        raise Fault("invalid") from None


def envelope(h):
    require(isinstance(h, dict) and h.keys() >= HEADER.keys() | {"records"})
    require(isinstance(h["records"], list))
    require(isinstance(h["version"], str) and isinstance(h["selection"], str))
    require(isinstance(h["requires"], list) and isinstance(h["tombstones"], list))
    # Check closed shape and timestamps before negotiating semantic features.
    shape("history", {**h, **HEADER, "records": []})
    if "imported_at" in h:
        timestamp(h["imported_at"])
    require(all(h[k] == v for k, v in HEADER.items()), "unsupported")


def partition(r):
    require(isinstance(r, dict))
    shape("ref", r.get("ref"))
    shape("scope", r.get("scope"))
    require(isinstance(r.get("topic"), str) and r["topic"])
    return r["ref"].split("/")[0], frozenset(r["scope"]), r["topic"]


def check_record(r, partial):
    # A missing condition has its own reader semantics. Never fill it in storage.
    view = r
    if partial and (
        "qualifiers" not in r
        or (r.get("kind") == "observation" and r["qualifiers"] == {})
    ):
        view = dict(r, qualifiers={"environment": "shape-only"})
    shape("record", view)
    for k in ("effective_at", "recorded_at", "until"):
        if k in r:
            timestamp(r[k])
    if "until" in r:
        require(r["effective_at"] < r["until"])


def graph(rows, *, partial=False):
    for r in rows:
        check_record(r, partial)
    index = {}
    for r in rows:
        r = dict(r, scope=sorted(r["scope"]))
        previous = index.setdefault(r["ref"], r)
        require(dumps(previous) == dumps(r), "conflict")
    for r in index.values():
        for key, kind in LINKS.items():
            if key in r:
                require(index.get(r[key], {}).get("kind") == kind, "conflict")
    for r in index.values():
        if "end_derived_from" in r:
            next_record = index[r["end_derived_from"]]
            require(
                next_record.get("supersedes") == r["ref"]
                and next_record["effective_at"] == r["until"]
            )
    done = set()
    for ref in index:
        path = set()
        while ref and ref not in done:
            require(ref not in path, "conflict")
            path.add(ref)
            ref = index[ref].get("supersedes")
        done.update(path)
    for r in index.values():
        if "supersedes" in r:
            require(index[r["supersedes"]]["effective_at"] <= r["effective_at"])
    return index


def head(decisions):
    if not decisions:
        return None
    refs = {r["ref"] for r in decisions}
    parents = {r["supersedes"] for r in decisions if "supersedes" in r}
    # Cycles were excluded by graph. One leaf and no gap imply a single chain.
    require(parents <= refs and len(refs - parents) == 1, "conflict")
    return next(iter(refs - parents))


def applies(record, environment):
    return record["qualifiers"].get("environment", environment) == environment


def validate(h):
    data(h)
    envelope(h)
    groups = defaultdict(list)
    partitions = {}
    for r in h["records"]:
        key = partition(r)
        require(partitions.setdefault(r["ref"], key) == key, "conflict")
        groups[key].append(r)
    for rows in groups.values():
        index = graph(rows)
        decisions = [r for r in index.values() if r["kind"] == "decision"]
        for env in {None} | {r["qualifiers"].get("environment") for r in decisions}:
            head([r for r in decisions if applies(r, env)])
    return h
